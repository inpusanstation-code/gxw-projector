"""돌려 본 뒤 설계 고치기 — 고침 목록 입히기, 가짜 AI로 고친 설계 → 래더 다시 만들기 → 적용 → 되돌리기"""
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import flowauto  # noqa: E402
import flowgen  # noqa: E402
from test_factoryio import scene_xml  # noqa: E402

# 시험 장면: X0 Start · X1 Stop · X2 Running / Y20 Start light · Y21 컨베이어 · Y22 FACTORY I/O (Run) / D0 비전 / D100 카운터
SPEC = {"auto_start": True, "start": "", "end": "", "repeat": True, "always_on": ["Y20"], "rules": [], "lines": [],
        "steps": [{"name": "이송", "outs": [], "sets": [], "sort": [], "until": {"type": "on", "dev": "X2"}},
                  {"name": "대기", "outs": [], "sets": [], "sort": [], "until": {"type": "time", "sec": 1}}]}


def test_ops_are_applied_in_order_and_bad_ones_are_refused():
    new = flowauto.apply_ops(SPEC, [{"op": "append", "path": "steps.0.outs", "value": "Y21"}, {"op": "set", "path": "steps.1.until", "value": {"type": "off", "dev": "X2"}},
                                    {"op": "insert", "path": "steps", "index": 1, "value": {"name": "새", "outs": ["Y21"], "until": {"type": "time", "sec": 2}}},
                                    {"op": "remove", "path": "always_on.0"}, {"op": "append", "path": "rules", "value": {"when": {"type": "on", "dev": "X0"}, "outs": ["Y20"]}}])
    assert SPEC["steps"][0]["outs"] == [] and len(SPEC["steps"]) == 2                    # 원래 설계는 그대로
    assert new["steps"][0]["outs"] == ["Y21"] and [s["name"] for s in new["steps"]] == ["이송", "새", "대기"] and new["steps"][2]["until"] == {"type": "off", "dev": "X2"}
    assert new["always_on"] == [] and new["rules"][0]["outs"] == ["Y20"]
    for bad in ([{"op": "set", "path": "steps.9.until", "value": 1}], [{"op": "append", "path": "steps.0.name", "value": 1}], [{"op": "zap", "path": "steps"}],
                [{"op": "remove", "path": "always_on.5"}], [{"op": "set", "path": ""}], "x", [{"op": "insert", "path": "nope", "value": 1}]):
        with pytest.raises(flowgen.SpecError):
            flowauto.apply_ops(SPEC, bad)


class FakeLLM:
    label = "가짜"

    def __init__(self, answers):
        self.answers, self.asked = list(answers), []

    def chat_json(self, system, user, **kw):
        self.asked.append((user, kw.get("history"), bool(kw.get("images"))))
        return self.answers.pop(0)


@pytest.fixture
def scene_path(tmp_path):
    p = tmp_path / "S.factoryio"
    p.write_text(scene_xml(), encoding="utf-8")
    return p


def test_fix_design_applies_ops_and_asks_again_on_a_device_the_scene_lacks(scene_path):
    from gxw_ladder import factoryio
    sc = factoryio.read_scene(scene_path)
    lay = factoryio.read_layout(scene_path, sc)
    good = {"cause": "1단계가 컨베이어를 안 켭니다", "summary": "1단계에 Y21을 넣었습니다", "ops": [{"op": "append", "path": "steps.0.outs", "value": "Y21"}], "cannot": ""}
    bad = {**good, "ops": [{"op": "append", "path": "steps.0.outs", "value": "Y99"}]}
    ai = FakeLLM([bad, good])
    r = flowauto.fix_design(ai, sc, lay, SPEC, "상자가 안 움직인다", "본 흐름 (steps): 지금 1단계 → JSON 자리 0")
    assert r["asked_again"] and r["spec"]["steps"][0]["outs"] == ["Y21"] and r["cause"].startswith("1단계") and len(r["ops"]) == 1
    assert "상자가 안 움직인다" in ai.asked[0][0] and "JSON 자리 0" in ai.asked[0][0] and '"ui"' not in ai.asked[0][0] and "Y99" in ai.asked[1][0] and ai.asked[1][1]
    none = flowauto.fix_design(FakeLLM([{"cause": "설계는 맞습니다", "ops": [], "cannot": "센서 위치"}]), sc, lay, SPEC, "x")
    assert none["ops"] == [] and none["spec"]["steps"] == flowauto._fill({**SPEC})["steps"] and none["cannot"] == "센서 위치"
    with pytest.raises(ValueError, match="적어"):
        flowauto.fix_design(FakeLLM([]), sc, lay, SPEC, " ")


def test_design_fix_rebuilds_the_ladder_saves_the_design_and_can_be_undone(scene_path, tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    ai = FakeLLM([{"cause": "1단계가 컨베이어를 안 켭니다", "summary": "1단계에 Y21", "ops": [{"op": "append", "path": "steps.0.outs", "value": "Y21"}], "cannot": ""}])
    monkeypatch.setattr(app.Api, "_llm", lambda self: ai)
    monkeypatch.setattr(app.Api, "_fio_shot", lambda self: None)
    try:
        assert api.design_info() == {"ok": True, "has": False, "why": "먼저 프로젝트를 여세요"}
        from gxw_ladder import factoryio
        sc = factoryio.read_scene(scene_path)
        built = flowgen.build_il(flowgen.normalize(SPEC, sc), sc)
        assert api.new_project("Line", built["il"], str(scene_path), built["names"])["ok"]
        info = api.design_info()
        assert not info["has"] and "공정 설계가 없습니다" in info["why"] and not api.design_fix_start({"problem": "x"})["ok"]      # 설계를 저장해 둔 적이 없다
        api.scene_spec_save(str(scene_path), SPEC)
        assert api.design_info()["has"] and api.design_info()["steps"] == 2 and not api.design_fix_start({"problem": ""})["ok"]
        api._rt.plc.write("D200", 1)                                                    # 1단계에서 멈춰 있다
        # 실행(Run) 태그가 래더가 늘 켜는 PLC 장치에 매핑돼 있어도 [처음부터 다시]가 Factory IO를 멈출 수 있게: 끌 때는 강제 OFF, 켤 때 풀기
        from gxw_ladder import factoryio as _f
        sent = []
        monkeypatch.setattr(_f, "write_control", lambda *a2: sent.append(a2))
        monkeypatch.setattr(app.Api, "fio_controls", lambda self: {"ok": True})
        dev0, addr0 = next(iter(api._rt.mapping["outputs"].items()))
        api._fio_ctl = {"server": {"host": "127.0.0.1", "port": 1}, "ctl": {"run": {"table": "outputs", "addr": addr0}}}
        assert api.fio_control("run", False)["ok"] and dev0 in api._rt.plc.forced and not api._rt.plc.read(dev0)
        api._rt.plc.write(dev0, True)
        assert not api._rt.plc.read(dev0)                                               # 래더가 켜려 해도 강제가 붙잡는다
        assert api.fio_control("run", True)["ok"] and dev0 not in api._rt.plc.forced and api._rt.plc.read(dev0)
        r0 = api.qa_restart()
        assert r0 == {"ok": True, "reset": True} and dev0 not in api._rt.plc.forced and api._rt.plc.read(dev0)
        api._fio_ctl = None
        api._rt.running = False
        api._rt.plc.write("D200", 1)
        q = api.qa_state()                                                              # QA 상황판: 줄마다 지금 단계·기다리는 것
        # 처음부터 다시(Factory IO 없음 → 단계만): 단계·완료 횟수를 0으로. 이 설계는 시작 지점 센서가 없어(start "") 다시 돌자마자 1단계로 넘어가므로
        # 단계가 0에 머무는 것은 보지 않고, 끝 지점이 없어 다시 늘지 않는 완료 횟수(D210)로 비웠는지 본다
        api._rt.plc.write("D210", 7)
        assert api.qa_restart() == {"ok": True, "reset": False} and api._rt.plc.read("D210") == 0 and api.qa_state()["lines"][0]["k"] in (0, 1)
        api._rt.running = False
        api._rt.plc.write("D200", 1)
        assert q["ok"] and q["design"] and len(q["lines"]) == 1 and q["lines"][0]["k"] == 1 and q["lines"][0]["n"] == 2 and q["lines"][0]["step"] == "이송"
        assert q["lines"][0]["wait"]["type"] in ("on", "off", "time", "cmp") and q["lines"][0]["secs"] >= 0 and isinstance(q["emitters"], list)
        it = [i for i in q["items"] if i["id"] == 900]                                   # 줄이 단계 안에 있으면 추적된 아이템이 없어도 그 줄의 아이템을 보인다
        assert it and it[0]["line"] == 0 and it[0]["synthetic"] and it[0]["next"]["dev"] == "X2" and it[0]["short"] == "본" and not it[0]["done"]
        zs = q["lines"][0]["zones"]                                                     # 구역: 단계들을 구역 이름으로 묶고, 지금 있는 구역은 now
        assert sum(len(z["steps"]) for z in zs) == 2 and zs[0]["steps"][0]["k"] == 1 and isinstance(zs[0]["devs"], list) and zs[0]["steps"][0]["wait"]
        assert isinstance(zs[0]["steps"][0]["devs"], list) and q["rules"] == [] and isinstance(q["always"], list)      # 설비 → 그 설비를 쓰는 단계를 찾는 데 쓴다
        assert zs and zs[0]["from"] == 1 and zs[-1]["to"] == 2 and [z["state"] for z in zs if z["from"] <= 1 <= z["to"]] == ["now"] and all(z["state"] in ("now", "done", "todo") for z in zs)
        lad = api.qa_ladder(0, 1)                                                      # 카드의 '래더 정보': 단계 레지스터 · 그 단계의 출력·조건 장치
        assert [r["dev"] for r in lad["regs"]][:2] == ["D200", "D210"] and lad["k"] == 1 and lad["step"] == "이송" and lad["n"] == 2
        assert all("dev" in o and "name" in o for o in lad["outs"] + lad["conds"]) and lad["cond"]
        qi = api.qa_item(900)
        assert qi["ok"] and qi["ladder"]["regs"][0]["dev"] == "D200" and isinstance(qi["equip"], list)
        assert api.qa_devs(["D200", "X2"]) == {"D200": 1, "X2": 0}
        s = api.design_fix_start({"problem": "상자가 안 움직인다"})
        assert s["ok"]
        for _ in range(750):
            r = api.design_fix_poll(s["id"])
            if r["state"] != "working":
                break
            time.sleep(0.02)
        p = r["plan"]
        assert r["state"] == "ready" and p["can_apply"] and p["ops"] == 1 and not p["hand_edits"] and not p["errors"]
        assert any(ln.startswith("+") and "Y21" in ln for ln in p["diff"]) and "본 흐름 (steps): 지금 1단계 [이송]" in ai.asked[0][0] and "JSON 자리 0" in ai.asked[0][0]
        before = "\n".join(str(i) for i in api._loaded.instructions)
        assert "OUT Y21" not in before
        a = api.design_fix_apply(s["id"])
        assert a["ok"] and "OUT Y21" in "\n".join(str(i) for i in api._loaded.instructions) and api._spec_load(str(scene_path))["steps"][0]["outs"] == ["Y21"]
        assert api._rt.plc.read("D200") == 1                                            # 장치 값은 이어진다
        assert not api.design_fix_apply(s["id"])["ok"]                                  # 프로그램이 바뀌었으니 같은 수정안은 다시 못 넣는다
        u = api.fix_undo()
        assert u["ok"] and u["design"] and "\n".join(str(i) for i in api._loaded.instructions) == before and api._spec_load(str(scene_path))["steps"][0]["outs"] == []
        assert not api.design_fix_poll("nope")["ok"]
        # ---- 자동 저장: 적용한 수정은 편집본으로 바로 저장되고(다시 열면 그대로), 되돌려 원래대로면 편집본이 지워진다
        ef = api._edit_file(api._loaded)
        assert not ef.exists()                                                          # 위에서 되돌려 원래 프로그램이다
        assert api.apply_il(before + "\nLD M999\nOUT M998")["ok"] and ef.exists() and "OUT M998" in ef.read_text(encoding="utf-8")
        proj_path = api._loaded.path
        assert api.open_project(proj_path)["ok"] and "OUT M998" in "\n".join(str(i) for i in api._loaded.instructions) and api._project_json()["edited"]
        assert api.revert_il()["ok"] and not ef.exists()
        # ---- 같은 래더인 다른 파일을 열면(예: .gxw로 저장해 둔 것) 장면에서 만든 프로젝트의 매핑·장면 연결을 물려받는다
        other = tmp_path / "copy_of_line.txt"
        other.write_text(before + "\n", encoding="utf-8")
        assert api.open_project(str(other))["ok"] and api._rt.mapping.get("scene") == str(scene_path) and api.design_info()["has"]
        diff = tmp_path / "different.txt"
        diff.write_text("LD X0\nOUT Y20\n", encoding="utf-8")
        assert api.open_project(str(diff))["ok"] and not api._rt.mapping.get("scene")                  # 다른 래더는 물려받지 않는다
        r2 = api.project_set_scene(str(scene_path))
        assert r2["ok"] and api._rt.mapping.get("scene") == str(scene_path) and r2["has_design"]       # 손으로 잇기
        assert api.open_project(proj_path)["ok"]
        # ---- QA에서 정하는 설정: AI가 임의로 정했던 것(ui.assumed)을 답으로 바꾼다 — 문제 글 없이 답만으로도
        api.scene_spec_save(str(scene_path), {**SPEC, "ui": {"hd": {}, "assumed": [{"q": "무게가 얼마 미만이면 불량?", "kind": "number", "default": "10"}, {"q": "뚜껑 라인도?", "kind": "choice", "default": "아니오"}]}})
        assert [a["default"] for a in api.design_info()["assumed"]] == ["10", "아니오"]
        ai.answers.append({"cause": "", "summary": "기준을 25로", "ops": [{"op": "append", "path": "steps.0.outs", "value": "Y21"}], "cannot": ""})
        s = api.design_fix_start({"problem": "", "answers": [{"i": 0, "value": 25}, {"i": 9, "value": "x"}, {"i": 1, "value": ""}]})
        assert s["ok"]
        for _ in range(750):
            r = api.design_fix_poll(s["id"])
            if r["state"] != "working":
                break
            time.sleep(0.02)
        assert r["state"] == "ready" and "답: 무게가 얼마 미만이면 불량? → 25" in ai.asked[-1][0] and "뚜껑" not in ai.asked[-1][0].split("답:")[1].split("\n")[0]
        assert api.design_fix_apply(s["id"])["ok"]
        ui = api._spec_load(str(scene_path))["ui"]
        assert ui["assumed"][0]["default"] == "25" and ui["assumed"][0]["answered"] and "answered" not in ui["assumed"][1] and ui["hd"] == {}
    finally:
        api.shutdown()


def test_no_fix_while_a_line_is_stalled_is_asked_again(scene_path):
    """줄이 멈춰 있는데 '고칠 것 없음'으로 끝내면 받아들이지 않고 한 번 더 묻는다 — 멈춘 곳을 풀 고침이 오면 그것을 쓴다"""
    from gxw_ladder import factoryio
    sc = factoryio.read_scene(scene_path)
    lay = factoryio.read_layout(scene_path, sc)
    stalled = "- 본 흐름: 1/2단계 '이송'에서 40초째 — 기다리는 것: X2"
    ai = FakeLLM([{"cause": "이 컨베이어는 정상입니다", "ops": [], "cannot": "다른 곳을 QA할 때 보세요"},
                  {"cause": "이송 단계가 컨베이어를 켜지 않는다", "summary": "켰다", "ops": [{"op": "append", "path": "steps.0.outs", "value": "Y21"}]}])
    r = flowauto.fix_design(ai, sc, lay, SPEC, "컨베이어가 이상하다", "기록", stalled=stalled)
    assert r["asked_again"] and r["spec"]["steps"][0]["outs"] == ["Y21"]
    assert len(ai.asked) == 2 and "받아들이지 않았다" in ai.asked[1][0] and stalled in ai.asked[1][0]
    ai = FakeLLM([{"cause": "정상", "ops": []}])                                          # 멈춘 줄이 없으면 되묻지 않는다
    assert flowauto.fix_design(ai, sc, lay, SPEC, "x")["ops"] == [] and len(ai.asked) == 1
    ai = FakeLLM([{"cause": "정상", "ops": []}, {"cause": "그래도 모름", "ops": []}])       # 되물어도 없으면 첫 답을 보여 준다
    assert flowauto.fix_design(ai, sc, lay, SPEC, "x", stalled=stalled)["cause"] == "정상"


def test_start_outs_run_only_while_the_line_waits_for_a_part(scene_path):
    """start_outs(Emitter를 한 번에 하나씩): 그 줄이 시작 지점을 기다리는 0단계에서만 켜진다 — '늘 켜 둘 설비'에도 있으면 거기서 뺀다"""
    from gxw_ladder import factoryio
    sc = factoryio.read_scene(scene_path)
    spec = {**SPEC, "start": "X2", "always_on": ["Y20", "Y21"], "start_outs": ["Y20"]}
    norm = flowgen.normalize(spec, sc)
    assert norm["start_outs"] == ["Y20"] and norm["always_on"] == ["Y21"]
    il = flowgen.build_il(norm, sc)["il"].splitlines()
    at = il.index("OUT Y20")
    assert il[at - 3:at] == ["LD= D200 K0", "OR M998", "AND M0"]                       # 0단계(시작 지점 대기) 또는 연속 투입(M998), 그리고 운전 중
    assert "기다리는 동안만" in flowgen.spec_text(norm, sc)
    assert flowgen.normalize({**SPEC, "start": "", "start_outs": ["Y20"]}, sc)["start_outs"] == []   # 시작 지점 센서가 없으면 쓰지 않는다(0단계가 바로 지나간다)


def test_saved_design_with_a_removed_device_is_repaired_on_load(scene_path, tmp_path, monkeypatch):
    import json
    """설비를 빼서 저장된 설계에 없는 장치가 남아도 '읽지 못했습니다'로 멈추지 않고 앱이 그 자리에서 고친다(치우기 → 안 되면 처음부터)"""
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    try:
        from gxw_ladder import factoryio
        sc = factoryio.read_scene(scene_path)
        built = flowgen.build_il(flowgen.normalize(SPEC, sc), sc)
        assert api.new_project("Line", built["il"], str(scene_path), built["names"])["ok"]
        api.scene_spec_save(str(scene_path), SPEC)
        bad = json.loads(json.dumps(api._spec_load(str(scene_path))))
        bad["always_on"] = list(bad.get("always_on") or []) + ["Y7F"]              # 장면에 없는 장치(빼 버린 설비)
        api._spec_file(str(scene_path)).write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        scene, spec = api._design()
        assert scene and "Y7F" not in json.dumps(spec)                                   # 그 자리에서 고쳐졌다
        flowgen.normalize(spec, sc)                                                      # 이제 맞는 설계
        assert api.qa_state().get("repair_note")                                         # 화면에 한 번 알린다
    finally:
        api.shutdown()
