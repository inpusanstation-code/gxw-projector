"""작업 세이브 파일(.gxwsave): 래더 · 매핑 · 장면 · 설계 · 흐름도 · 연결 설정을 파일 하나로 저장하고, 다른 작업을 하다가 불러오면 모두 되돌아온다.
설계가 없는 장면(다른 이름으로 저장한 장면)에서는 비슷한 장면의 설계를 가져온다."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))

from test_designfix import SPEC  # noqa: E402
from test_factoryio import scene_xml  # noqa: E402


@pytest.fixture
def api(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    a = app.Api()
    a._mcp.file = tmp_path / "mcp.json"
    a._settings.update(open_autoconnect="none")
    yield a
    a.shutdown()


def test_save_then_load_brings_everything_back(api, tmp_path):
    import matflow
    import worksave
    scene = tmp_path / "S.factoryio"
    scene.write_text(scene_xml(), encoding="utf-8")
    assert api.new_project("Line", "LD X0\nOUT Y20\n", str(scene), {"Y20": "벨트"})["ok"]
    assert api.apply_il("LD X0\nAND X1\nOUT Y20\n")["ok"]                       # 고친 래더
    assert api.scene_spec_save(str(scene), SPEC)["ok"]                          # 공정 설계
    matflow.save_cfg(tmp_path, str(scene), {"ops": {"k": "sort"}})              # 흐름도
    api._settings.update(open_autoconnect="opc", fio_port=504, opc_port=4999)   # 이 작업의 연결 방식
    r = api.work_save({"gx_flow_x": "1"})
    assert r["ok"] and r["has"]["design"] and r["has"]["flow"] and r["has"]["scene"]
    save = Path(r["path"])
    spec_file, flow_file, map_file, src = api._spec_file(str(scene)), matflow.cfg_path(tmp_path, str(scene)), api._map_file(api._loaded), Path(api._loaded.path)
    row = api.work_list()["saves"][0]
    assert row["name"] == "Line" and row["connect"] == "opc" and row["current"] and row["has"]["design"]

    # 다른 작업으로 넘어가 설정을 바꾸고, 예전 것들을 지운다(다른 PC로 옮긴 것처럼)
    assert api.new_project("Other", "LD X5\nOUT Y21\n")["ok"]
    api._settings.update(open_autoconnect="none", fio_port=502, opc_port=4840, provider="openrouter")
    api._edit_file(type("L", (), {"path": str(src), "title": "Line"})()).unlink()
    for f in (spec_file, flow_file, map_file, src):
        f.unlink()

    api._settings.update(open_autoconnect="none")
    r = api.work_load(str(save))
    assert r["ok"] and r["work"]["name"] == "Line" and {"공정 설계", "흐름도"} <= set(r["work"]["restored"])
    assert [str(i) for i in api._loaded.instructions if not str(i).startswith("NOTE")] == ["LD X0", "AND X1", "OUT Y20"]   # 고친 래더 그대로
    assert api._rt.mapping["names"]["Y20"] == "벨트" and api._rt.mapping["scene"] == str(scene)
    assert json.loads(spec_file.read_text(encoding="utf-8"))["steps"][0]["name"] == "이송" and flow_file.exists()
    s = api._settings.get()
    assert s["fio_port"] == 504 and s["opc_port"] == 4999 and s["open_autoconnect"] == "opc"     # 연결 설정도
    assert r["work"]["ui"] == {"gx_flow_x": "1"}
    api.opc_stop()
    assert list((worksave.saves_dir(tmp_path) / "이전").glob("Other-*.gxwsave"))                  # 불러오기 직전의 작업은 남는다


def test_export_writes_each_file_separately(api, tmp_path):
    import matflow
    scene = tmp_path / "S.factoryio"
    scene.write_text(scene_xml(), encoding="utf-8")
    assert api.new_project("Line", "LD X0\nOUT Y20\n", str(scene), {"Y20": "벨트"})["ok"]
    assert api.scene_spec_save(str(scene), SPEC)["ok"]
    info = api.work_export_info()
    can = {k["kind"]: k["can"] for k in info["kinds"]}
    assert can["scene"] and can["design"] and not can["flow"]                    # 흐름도는 고친 적이 없다
    matflow.save_cfg(tmp_path, str(scene), {"ops": {"k": "sort"}})
    dest = tmp_path / "out"
    dest.mkdir()
    r = api.work_export(None, str(dest))
    assert r["ok"] and r["failed"] == 0, r["files"]
    folder = Path(r["folder"])
    names = {p.name for p in folder.iterdir()}
    assert {"S.factoryio", "Line.gxw", "Line.csv", "Line.txt", "Line_pymodbus.py", "Line_연결설정.json", "Line_IO.csv", "Line_공정설계.json", "Line_흐름도.json", "Line.gxwsave"} <= names
    conn = json.loads((folder / "Line_연결설정.json").read_text(encoding="utf-8"))
    assert conn["settings"]["fio_port"] == api._settings.get()["fio_port"] and conn["mapping"]["names"]["Y20"] == "벨트" and "Y20" in conn["mapping"]["outputs"]
    assert "Y20" in (folder / "Line_IO.csv").read_text(encoding="utf-8-sig")
    import gxw_ladder
    assert [str(i) for i in gxw_ladder.load_any(folder / "Line.gxw").instructions if not str(i).startswith("NOTE")][:2] == ["LD X0", "OUT Y20"]
    one = api.work_export(["conn"], str(dest))                                   # 고른 것만
    assert [f["kind"] for f in one["files"]] == ["conn"]


def test_changed_scene_file_is_asked_about_not_overwritten(api, tmp_path):
    scene = tmp_path / "S.factoryio"
    scene.write_text(scene_xml(), encoding="utf-8")
    assert api.new_project("Line", "LD X0\nOUT Y20\n", str(scene))["ok"]
    save = api.work_save()["path"]
    old = scene.read_bytes()
    scene.write_bytes(old + b"\n<!-- edited -->")                                # 사용자가 그 뒤 장면을 고쳤다
    r = api.work_load(save)
    assert r["ok"] and r.get("need_scene") and scene.read_bytes() != old         # 묻기만 하고 건드리지 않는다
    assert api.work_load(save, "keep")["ok"] and scene.read_bytes() != old
    assert api.work_load(save, "restore")["ok"] and scene.read_bytes() == old
    assert list(tmp_path.glob("S.factoryio.bak-gxwsave-*"))                      # 지금 것은 백업


def test_scene_without_design_borrows_the_closest_one(api, tmp_path):
    a, b = tmp_path / "A.factoryio", tmp_path / "A_copy.factoryio"
    a.write_text(scene_xml(), encoding="utf-8")
    b.write_text(scene_xml(), encoding="utf-8")
    assert api.new_project("LineA", "LD X0\nOUT Y20\n", str(a))["ok"]
    assert api.scene_spec_save(str(a), SPEC)["ok"]
    assert api.new_project("LineB", 'NOTE "단계 복사"\nLD X0\nOUT Y20\n', str(b))["ok"]   # 설계(flowgen)에서 나온 래더 — 래더 그대로 프로젝트는 가져오지 않는다             # 같은 공장을 다른 이름으로 저장한 장면 — 설계가 없다
    assert not api._spec_file(str(b)).exists()
    info = api.design_info()
    assert info["has"] and api._spec_file(str(b)).exists() and "A" in api._repair_note


def test_ladder_only_project_does_not_borrow(api, tmp_path):
    """래더를 그대로 돌리는 프로젝트(.gxw·CSV — intel_twin 등)는 다른 장면의 설계를 끌어오지 않는다."""
    a, b = tmp_path / "A.factoryio", tmp_path / "A_copy.factoryio"
    a.write_text(scene_xml(), encoding="utf-8")
    b.write_text(scene_xml(), encoding="utf-8")
    assert api.new_project("LineA", "LD X0\nOUT Y20\n", str(a))["ok"]
    assert api.scene_spec_save(str(a), SPEC)["ok"]
    assert api.new_project("Plain", "LD X0\nOUT Y20\n", str(b))["ok"]
    assert not api.design_info().get("has") and not api._spec_file(str(b)).exists()
