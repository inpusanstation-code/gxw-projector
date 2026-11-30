"""문제 고치기: 기록, 회로 단위 수정안 만들기·검사, 적용·되돌리기·확인 (가짜 AI)"""
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIO5 = ROOT / "examples" / "factoryIO5.gxw"


class FakeLLM:
    label = "가짜"

    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def chat_json(self, system, user, max_tokens=0, temperature=0, timeout=0, history=None, images=None, **kw):
        self.calls.append((user, history))
        return self.answers.pop(0)


@pytest.fixture
def api(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    a = app.Api()
    a._mcp.file = tmp_path / "mcp.json"
    assert a.open_project(str(FIO5))["ok"]
    yield a
    a.shutdown()


def wait(api, fid):
    for _ in range(750):                                 # 최대 15초 — 빨리 끝나면 바로 나온다
        r = api.fix_poll(fid)
        if r["state"] != "working":
            return r
        time.sleep(0.02)
    raise AssertionError("끝나지 않음")


def il(api):
    return [str(i) for i in api._loaded.instructions]


def test_recorder_notes_the_moment_a_device_changes(api):
    rec = api._rec
    rec.sample()
    api.plc_write("X0", True)
    rec.sample()
    api.plc_write("X0", False)
    rec.sample()
    text = rec.text()
    assert "X0 → ON" in text and "X0 → OFF" in text and text.index("X0 → ON") < text.index("X0 → OFF")
    assert "X0" in api.recent_events()["now"]


def test_build_applies_rung_edits_and_checks_them(api):
    import fixer
    before = il(api)
    plan = fixer.build(api, {"cause": "원인", "summary": "고침", "edits": [
        {"step": 10, "action": "replace", "il": "LD X11\nANI X1\nOUT M20", "why": "정지 조건"},
        {"step": 175, "action": "insert_before", "il": "LD M20\nOUT M999"},
        {"step": 99999, "action": "replace", "il": "LD X0\nOUT Y20"}, {"action": "explode"}],
        "writes": {"D4": 0, "nope!": 1}})
    new = plan["il"].split("\n")
    assert plan["can_apply"] and len(plan["edits"]) == 2 and len(plan["problems"]) == 3
    assert "ANI X1" in new and new[-3:] == ["LD M20", "OUT M999", "END"] and len(new) == len(before) + 3
    assert plan["diff"][0]["before"] == "LD X11\nOUT M20" and plan["writes"] == {"D4": 0}
    bad = fixer.build(api, {"edits": [{"step": 10, "action": "replace", "il": "LD X11\nOUT ZZ9Q"}]})
    assert bad["errors"] and not bad["can_apply"]
    assert not fixer.build(api, {"cause": "모르겠다", "edits": []})["can_apply"]


def test_fix_apply_undo_and_verify_round(api, monkeypatch):
    first = {"cause": "스텝 10에 정지 조건이 없다", "summary": "X1을 넣음", "writes": {"D4": 7},
             "edits": [{"step": 10, "action": "replace", "il": "LD X11\nANI X1\nOUT M20"}]}
    fake = FakeLLM([first, {"cause": "기록에서 멈춘 것이 보인다", "fixed": True, "edits": []}])
    monkeypatch.setattr(api, "_llm", lambda: fake)
    before = il(api)
    assert not api.fix_start({"problem": " "})["ok"]
    fid = api.fix_start({"problem": "상자가 안 멈춘다"})["id"]
    r = wait(api, fid)
    assert r["state"] == "ready" and r["plan"]["can_apply"] and "il" not in r["plan"]
    assert "[학생이 Factory IO에서 본 문제]" in fake.calls[0][0] and "최근 기록" in fake.calls[0][0]
    assert api.fix_apply(fid)["ok"] and "ANI X1" in il(api) and api._rt.plc.read("D4") == 7
    v = wait(api, api.fix_start({"verify_of": fid})["id"])
    assert v["plan"]["fixed"] is True and not v["plan"]["can_apply"] and v["round"] == 1
    assert "[확인]" in fake.calls[1][0] and "고친 뒤부터" in fake.calls[1][0] and fake.calls[1][1]       # 앞 대화가 이어진다
    u = api.fix_undo()
    assert u["ok"] and il(api) == before and api._rt.plc.read("D4") == 0 and not api.fix_undo()["ok"]


def test_failed_check_is_sent_back_once_and_stale_plan_is_refused(api, monkeypatch):
    bad = {"edits": [{"step": 10, "action": "replace", "il": "LD X11\nOUT ZZ9Q"}]}
    good = {"edits": [{"step": 10, "action": "replace", "il": "LD X11\nOUT M21"}], "summary": "ok"}
    fake = FakeLLM([bad, good])
    monkeypatch.setattr(api, "_llm", lambda: fake)
    fid = api.fix_start({"problem": "문제"})["id"]
    r = wait(api, fid)
    assert r["plan"]["can_apply"] and "do not pass the program check" in fake.calls[1][0]
    api.apply_il("LD X0\nOUT Y20\nEND")                 # 그 사이 프로그램이 바뀌었다
    assert "바뀌었습니다" in api.fix_apply(fid)["error"]
