"""설비 창 — 설비 하나의 옵션(입출력·장면 설정·설계) + 이어진 센서·설비, 그리고 화면에서 고친 것을 넣기"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import flowgen  # noqa: E402
from test_factoryio import K, scene_xml  # noqa: E402

# 시험 장면에 자리(1/8 m 단위)·동작 방식·묶음 이름·Emitter를 넣는다: 컨베이어(Y21) 곁 0.5 m에 센서, 20 m 밖에 버튼
SPEC = {"auto_start": True, "start": "", "end": "", "repeat": True, "always_on": ["Y20"], "rules": [{"when": {"type": "on", "dev": "X0"}, "outs": ["Y21"]}], "lines": [],
        "steps": [{"name": "이송", "outs": ["Y21"], "sets": [], "sort": [], "until": {"type": "on", "dev": "X3"}},
                  {"name": "대기", "outs": [], "sets": [], "sort": [], "until": {"type": "time", "sec": 1}}]}


def _scene(tmp_path):
    x = scene_xml(extra_input=True)
    pos = lambda n, at: x.replace(f'<Proxy PrefabName="{n}" />', f'<Proxy PrefabName="{n}" Key="{K}p{at}"><Position X="{at}" Y="0" Z="0" /></Proxy>')  # noqa: E731
    for n, at in (("StartPushButton", 160), ("StopPushButton", 168), ("BeltConveyor2M", 8), ("DiffusePhotoelectricSensor", 12)):
        x = pos(n, at)
    x = x.replace(f'<BinaryOutput Name="컨베이어" Key="{K}5" />', f'<OperatingMode Description="$C_BeltConveyor_OM_DoubleBinary_NAME" /><GroupIO Description="Roll"><BinaryOutput Name="컨베이어" Key="{K}5" /></GroupIO>')
    x = x.replace(f'<BinaryInput Name="끝 감지" Key="{K}7" />', f'<BinaryInput Name="끝 감지" Key="{K}7" /><Sensor Range="0.7" />')
    p = tmp_path / "P.factoryio"
    p.write_text(x, encoding="utf-8")
    return p


def test_layout_has_mode_role_and_key(tmp_path):
    from gxw_ladder import factoryio
    lay = factoryio.read_layout(_scene(tmp_path))
    conv = next(q for q in lay["parts"] if q["prefab"] == "BeltConveyor2M")
    assert conv["mode"] == "BeltConveyor_OM_DoubleBinary" and conv["key"] == f"{K}p8"
    assert [t["role"] for t in conv["tags"]] == ["Roll"]


@pytest.fixture
def api(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    a = app.Api()
    a._mcp.file = tmp_path / "mcp.json"
    from gxw_ladder import factoryio
    path = _scene(tmp_path)
    sc = factoryio.read_scene(path)
    built = flowgen.build_il(flowgen.normalize(SPEC, sc), sc)
    assert a.new_project("Line", built["il"], str(path), built["names"])["ok"]
    a.scene_spec_save(str(path), SPEC)
    a._scene_path = path
    yield a
    a.close() if hasattr(a, "close") else None


def test_part_info_shows_options_and_linked(api):
    lay = api.project_layout()["layout"] if "layout" in api.project_layout() else None
    parts = (lay or api._part_ctx()["layout"])["parts"]
    conv = next(q["i"] for q in parts if q["prefab"] == "BeltConveyor2M")
    sens = next(q["i"] for q in parts if q["prefab"] == "DiffusePhotoelectricSensor")
    r = api.part_info(conv)
    assert r["ok"] and r["part"]["mode"] == "BeltConveyor_OM_DoubleBinary" and r["manual"]["title"].startswith("Conveyors")
    t = r["tags"][0]
    assert t["device"] == "Y21" and t["role"] == "Roll" and t["out"] and t["bit"] and t["used"] and not t["always"]
    assert [s["k"] for s in r["design"]["steps"]] == [1] and r["design"]["steps"][0]["path"] == "steps.0"
    rules = r["design"]["rules"]                           # 설계의 분류 규칙 하나 + 저장할 때 앱이 넣은 '흐름의 벨트' 규칙(scenegen.enforce: 서야 할 센서 X3이 비면 Y21이 돈다)
    assert len(rules) == 2 and any(x["when"] == {"type": "off", "dev": "X3"} for x in rules)
    link = {e["part"]: e for e in r["linked"]}
    assert sens in link and any("다음 단계로" in w for w in link[sens]["why"]) and any("곁에" in w for w in link[sens]["why"])      # 기다리는 센서 + 곁에 있음
    assert any("늘 보는 분류" in w for e in r["linked"] for w in e["why"])                                                      # 분류 규칙의 조건(Start 버튼)
    s = api.part_info(sens)
    assert [x["field"] for x in s["settings"]] == ["Range"] and s["settings"][0]["max"] == 1.6 and s["design"]["steps"][0]["role"] == "이 신호로 다음 단계로 넘어간다"
    assert not api.part_info(999)["ok"]


def test_design_edit_from_the_part_window(api):
    parts = api._part_ctx()["layout"]["parts"]
    conv = next(q["i"] for q in parts if q["prefab"] == "BeltConveyor2M")
    before = "\n".join(str(i) for i in api._loaded.instructions)
    assert not api.part_design_apply(conv, {})["ok"]
    assert not api.part_design_apply(conv, {"until": {"steps.0": {"type": "on", "dev": "X99"}}})["ok"]          # 장면에 없는 센서
    r = api.part_design_apply(conv, {"always": {"Y21": True, "Y20": True}, "until": {"steps.0": {"type": "time", "sec": 3}}})
    assert r["ok"] and r["can_undo"]
    spec = api._spec_load(str(api._scene_path))
    assert spec["always_on"] == ["Y20", "Y21"] and spec["steps"][0]["until"] == {"type": "time", "sec": 3}       # Y20은 이 설비 것이 아니라 손대지 않음
    assert "\n".join(str(i) for i in api._loaded.instructions) != before
    assert api.part_info(conv)["tags"][0]["always"]
    assert api.fix_undo()["ok"] and api._spec_load(str(api._scene_path))["steps"][0]["until"]["type"] == "on"


def test_scene_settings_from_the_part_window(api):
    parts = api._part_ctx()["layout"]["parts"]
    sens = next(q["i"] for q in parts if q["prefab"] == "DiffusePhotoelectricSensor")
    sid = api.part_info(sens)["settings"][0]["id"]
    assert not api.part_settings_apply([{"id": sid, "field": "Range", "value": 9}])["ok"]                       # 한계(1.6 m) 밖
    r = api.part_settings_apply([{"id": sid, "field": "Range", "value": 1.2}])
    assert r["ok"] and r["scene"]["changed"] == 1 and Path(r["scene"]["backup"]).is_file()
    assert api.part_info(sens)["settings"][0]["value"] == "1.2"
