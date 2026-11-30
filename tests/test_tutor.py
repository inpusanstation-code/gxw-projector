"""AI 해설: 상황 글이 실제 값으로 만들어지는지, 가짜 AI로 스트리밍·이어 묻기, MCP 도구"""
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIO5 = ROOT / "examples" / "factoryIO5.gxw"


class FakeLLM:
    label = "가짜"

    def __init__(self):
        self.calls = []

    def stream(self, system, user, history=None, stop=None, images=None, **kw):
        self.calls.append((system, user, history))
        yield "해설 "
        yield "끝"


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


def test_every_topic_builds_a_context_from_real_data(api):
    import tutor
    ins = api._loaded.instructions
    for topic, _title, need in tutor.TOPICS:
        ctx = tutor.context(api, topic, rung=0 if need == "rung" else None, device="X0" if need == "device" else "")
        assert "[프로젝트]" in ctx and "스텝" in ctx, topic
    rung = tutor.context(api, "rung", rung=0)
    assert str(ins[0]) in rung and "지금 값" in rung and str(ins[-1]) not in rung.split("[지금 값")[0].split("고른 회로")[1][:200]
    assert "FC 02" in tutor.context(api, "modbus") and "꺼짐" in tutor.context(api, "modbus")
    assert "opc.tcp://" in tutor.context(api, "opc")
    assert "X0가 나오는 명령" in tutor.context(api, "device", device="x0")
    with pytest.raises(ValueError):
        tutor.context(api, "rung")                         # 회로를 안 골랐다
    with pytest.raises(ValueError):
        tutor.context(api, "nope")


def test_tutor_start_streams_and_follow_up_keeps_the_first_context(api, monkeypatch):
    fake, sent = FakeLLM(), []
    monkeypatch.setattr(api, "_llm", lambda: fake)
    monkeypatch.setattr(api, "_js", lambda fn, *a: sent.append((fn, a)))
    monkeypatch.setattr(api, "_fio_shot", lambda: [])        # 이 PC에 Factory IO가 떠 있어도 화면 캡처를 붙이지 않게
    r = api.tutor_start({"topic": "process"})
    assert r["ok"] and "[할 일]" in r["first"] and "[프로그램]" in r["first"]
    for _ in range(750):                                 # 스레드 기다림 — 빨리 끝나면 바로 나온다(느린 PC에서 2초는 모자랐다)
        if any(f == "onDone" for f, _a in sent):
            break
        time.sleep(0.02)
    assert [a[1] for f, a in sent if f == "onChunk"] == ["해설 ", "끝"]
    hist = [{"role": "user", "content": r["first"]}, {"role": "assistant", "content": "해설 끝"}]
    assert api.tutor_start({"topic": "process", "question": "타이머는?", "history": hist})["ok"]
    for _ in range(750):
        if len(fake.calls) == 2:
            break
        time.sleep(0.02)
    assert fake.calls[1][1] == "타이머는?" and fake.calls[1][2] == hist     # 이어 묻기: 상황 글은 history에
    assert not api.tutor_start({"topic": "rung"})["ok"]                      # 회로 없이 → 오류 글


def test_outside_ai_gets_context_and_can_show_a_note(api):
    import mcp_server
    c = mcp_server.Control(api, ROOT)
    r = c.gxw_explain_context({"topic": "why", "step": 1})
    assert "task" in r and "고른 회로" in r["context"]
    before = api.plc_state()["tutor_rev"]
    assert c.gxw_show_explanation({"title": "공정", "text": "스텝 0에서 시작"})["shown"]
    assert api.plc_state()["tutor_rev"] == before + 1
    assert api.tutor_topics()["notes"][-1]["text"] == "스텝 0에서 시작"
    assert {t[0]: t[1] for t in mcp_server.TOOLS}["gxw_show_explanation"] == "read"


def test_ask_without_topic_uses_the_scene_linked_to_this_file(api, tmp_path, monkeypatch):
    """주제 단추 없이 묻기(ask): 질문 + 프로그램 + 이 파일에 기록된 Factory IO 장면 + 최근 기록. 장면은 매핑을 다시 저장해도 남는다."""
    import tutor
    from gxw_ladder import factoryio
    seen = {}

    def fake_survey(settings, scene_path=None, folder=None):
        seen["scene_path"] = scene_path
        scene = {"path": scene_path, "name": "Sorting", "description": "", "tags": {
            "inputs": [{"addr": 0, "name": "At entry", "part": "Diffuse Sensor", "value": True}],
            "outputs": [{"addr": 0, "name": "Entry conveyor", "part": "Belt Conveyor", "value": False}],
            "input_registers": [], "holding_registers": []}}
        return {"process": {"running": True}, "server": {"host": "127.0.0.1", "port": 504}, "scene": scene, "scene_guess": False}

    monkeypatch.setattr(factoryio, "survey", fake_survey)
    m = dict(api._rt.mapping, scene=str(tmp_path / "Sorting.factoryio"))
    assert api.save_mapping(m)["ok"]
    assert api.save_mapping({k: m[k] for k in ("inputs", "outputs", "input_registers", "holding_registers", "names")})["ok"]
    assert api._rt.mapping["scene"].endswith("Sorting.factoryio")            # 장면 없이 다시 저장해도 그대로

    ctx = tutor.context(api, "ask")
    assert seen["scene_path"].endswith("Sorting.factoryio")
    assert "이 파일에 이어 둔 장면" in ctx and "At entry" in ctx and "Entry conveyor" in ctx
    assert "[프로그램]" in ctx and "최근 기록" in ctx and "앱의 연결" in ctx
    assert "Factory IO" in tutor.context(api, "rung", rung=0)                 # 회로 해설에도 장면이 붙는다
    assert "이 파일과 이어진 장면" not in tutor.context(api, "modbus")        # 원리 주제에는 안 붙인다

    fake, sent = FakeLLM(), []
    monkeypatch.setattr(api, "_llm", lambda: fake)
    monkeypatch.setattr(api, "_js", lambda fn, *a: sent.append((fn, a)))
    r = api.tutor_start({"topic": "ask", "question": "입구 센서가 왜 켜져 있어?"})
    assert r["ok"] and "입구 센서가 왜 켜져 있어?" in r["first"] and "At entry" in r["first"]
    assert "ask" in [t["id"] for t in api.tutor_topics()["topics"]]
