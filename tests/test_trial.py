"""자동 시운전: 돌려 보고 시작→끝을 확인, 안 되면 AI(가짜)가 고쳐 다시 — 공장은 PLC의 입력을 써 주는 작은 흉내로 대신한다"""
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 고장 난 래더: 컨베이어(Y20)를 켜는 조건이 틀렸다(M5는 아무도 안 켠다) → 부품이 끝까지 못 간다
BROKEN = "LD X0\nOR M0\nOUT M0\nLD M0\nAND M5\nOUT Y20\nEND"
FIX = {"cause": "스텝 3의 M5는 아무 데서도 켜지지 않아 컨베이어가 돌지 않는다", "summary": "컨베이어를 운전 릴레이로만 돌림",
       "edits": [{"step": 3, "action": "replace", "il": "LD M0\nOUT Y20"}]}


class FakeLLM:
    label, vision_error = "가짜", ""

    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def chat_json(self, system, user, **k):
        self.calls.append(user)
        return self.answers.pop(0)


class Plant(threading.Thread):
    """공장 흉내: 운전(M0)이 켜지면 0.2초 뒤 시작 지점(X1), 컨베이어(Y20)가 0.4초 돌면 끝 지점(X2). PLC를 리셋하면 처음부터."""

    def __init__(self, api):
        super().__init__(daemon=True)
        self.api, self.stop = api, threading.Event()

    def run(self):
        run_t = conv_t = 0.0
        while not self.stop.wait(0.02):
            plc = self.api._rt.plc
            m0, y = plc.read("M0"), plc.read("Y20")
            run_t = run_t + 0.02 if m0 else 0.0
            conv_t = conv_t + 0.02 if (m0 and y) else (conv_t if m0 else 0.0)
            plc.write("X1", run_t > 0.2)
            plc.write("X2", conv_t > 0.4)


@pytest.fixture
def api(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    a = app.Api()
    a._mcp.file = tmp_path / "mcp.json"
    assert a.new_project("Trial", BROKEN, None, {"X1": "입구 센서", "X2": "출구 센서"})["ok"]
    a._rt.mapping["inputs"] = {"X0": 0, "X1": 1, "X2": 2}
    a._fio_ctl = {"server": None, "ctl": {}}                  # Run 태그 없음 → 장면 리셋은 못 한다
    plant = Plant(a)
    plant.start()
    yield a
    plant.stop.set()
    a.shutdown()


def wait(api, timeout=20):
    t0 = time.time()
    while time.time() - t0 < timeout:
        v = api.trial_poll()["trial"]
        if v and v["state"] != "running":
            return v
        time.sleep(0.05)
    raise AssertionError("시운전이 끝나지 않음: " + str(api.trial_poll()))


CFG = {"start": "x1", "end": "X2", "start_btn": "X0", "timeout": 3, "rounds": 3, "connect": False}


def test_settings_are_checked(api):
    import trial
    ins = {"X0", "X1", "X2"}
    c = trial.normalize(CFG, ins)
    assert (c["start"], c["end"], c["start_btn"], c["timeout"], c["rounds"], c["reset"]) == ("X1", "X2", "X0", 3.0, 3, True)
    for bad, word in (({**CFG, "end": ""}, "끝 지점"), ({**CFG, "end": "X9"}, "X9"), ({**CFG, "start": "X2"}, "같습니다"), ({**CFG, "timeout": "abc"}, "숫자")):
        with pytest.raises(ValueError, match=word):
            trial.normalize(bad, ins)
    assert trial.normalize({"end": "X2", "timeout": 99999, "rounds": 99}, ins)["timeout"] == 900 and trial.normalize({"end": "X2", "rounds": 99}, ins)["rounds"] == 10
    info = api.trial_info()
    assert info["ok"] and [x["dev"] for x in info["inputs"]] == ["X0", "X1", "X2"] and info["inputs"][1]["name"] == "입구 센서" and info["can_reset"] is False
    assert not api.trial_start({**CFG, "end": "X9"})["ok"]


def test_fails_first_then_ai_fix_makes_the_part_reach_the_end(api, monkeypatch):
    fake = FakeLLM([FIX])
    monkeypatch.setattr(api, "_llm", lambda: fake)
    before = [str(i) for i in api._loaded.instructions]
    assert api.trial_start(CFG)["ok"] and not api.trial_start(CFG)["ok"]            # 한 번에 하나
    v = wait(api)
    assert v["state"] == "success" and v["applied"] == 1 and len(v["rounds"]) == 2
    r1, r2 = v["rounds"]
    assert r1["state"] == "failed" and r1["start_seen"] and r1["applied"] and r1["diff"][0]["after"] == "LD M0\nOUT Y20" and r1["reset"] is False
    assert r2["state"] == "ok" and r2["sec"] > 0 and "il" not in r1
    ask = fake.calls[0]
    assert "[자동 시운전 1번째 — 실패]" in ask and "X1(입구 센서)" in ask and "끝 지점 X2(출구 센서): 제한 시간 안에 켜지지 않음" in ask and "시작 지점 X1(입구 센서): 켜짐" in ask
    assert "0.5초 눌러 주었다" in ask and "[확인]" not in ask and "X1 → ON" in ask               # 기록은 이번 시운전부터, '고친 뒤 확인'으로 묻지 않는다
    assert "AND M5" not in [str(i) for i in api._loaded.instructions]
    assert api.trial_revert() == {"ok": True, "undone": 1}
    assert [str(i) for i in api._loaded.instructions] == before


def test_gives_up_after_the_rounds_and_reports_when_ai_has_no_fix(api, monkeypatch):
    same = {"cause": "모르겠다", "summary": "그대로", "edits": [{"step": 3, "action": "replace", "il": "LD M0\nAND M5\nOUT Y20"}]}
    fake = FakeLLM([same, same])
    monkeypatch.setattr(api, "_llm", lambda: fake)
    assert api.trial_start({**CFG, "timeout": 3, "rounds": 2})["ok"]
    v = wait(api)
    assert v["state"] == "gave_up" and len(v["rounds"]) == 2 and len(fake.calls) == 1 and "2번 돌렸지만" in v["message"]      # 마지막 번에는 AI를 부르지 않는다
    fake2 = FakeLLM([{"cause": "센서가 컨베이어에서 너무 멀다", "edits": [], "scene_advice": "센서를 옮기세요"}])
    monkeypatch.setattr(api, "_llm", lambda: fake2)
    assert api.trial_start({**CFG, "rounds": 3})["ok"]
    v = wait(api)
    assert v["state"] == "need_user" and v["rounds"][0]["cause"].startswith("센서가") and v["rounds"][0]["scene_advice"] == "센서를 옮기세요"


def test_stop_ends_the_trial_and_start_sensor_never_seen_is_said(api, monkeypatch):
    fake = FakeLLM([FIX])
    monkeypatch.setattr(api, "_llm", lambda: fake)
    assert api.trial_start({**CFG, "start_btn": "", "timeout": 30})["ok"]             # 시작 버튼을 안 눌러 주면 운전이 안 켜진다
    time.sleep(0.6)
    assert api.trial_poll()["trial"]["state"] == "running" and api.trial_info()["running"]
    api.trial_stop()
    v = wait(api)
    assert v["state"] == "stopped" and v["rounds"][0]["state"] == "stopped" and not fake.calls
    assert api.trial_start({**CFG, "start_btn": "", "timeout": 3, "rounds": 2})["ok"]
    v = wait(api)
    assert "한 번도 켜지지 않음" in fake.calls[0] and "시작 지점도 켜지지 않음" in v["rounds"][0]["fail"] and "이번 시운전을 시작한 때부터" in fake.calls[0]
