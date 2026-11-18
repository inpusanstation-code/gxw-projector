"""자동 세팅: 조사 → 규칙 안 / AI 안(가짜 AI) → 검사 → 적용"""
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIO5 = ROOT / "examples" / "factoryIO5.gxw"


@pytest.fixture
def api(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    for name, sub in (("DATA", ""), ("SETTINGS_FILE", "settings.json"), ("MAPS", "maps"), ("EDITS", "edits")):
        monkeypatch.setattr(app, name, tmp_path / sub if sub else tmp_path)
    a = app.Api()
    a._mcp.file = tmp_path / "mcp.json"
    assert a.open_project(str(FIO5))["ok"]
    yield a
    a.shutdown()


@pytest.fixture
def fake_fio():
    """Factory IO 흉내: Modbus TCP 서버 (센서 3번이 켜져 있다)"""
    from gxw_ladder.modbus import ModbusDataStore, ModbusServer
    store = ModbusDataStore()
    store.discrete[3] = True
    srv = ModbusServer("127.0.0.1", 0, store)
    srv.start()
    yield srv
    srv.shutdown()
    srv.server_close()


class FakeLLM:
    label = "가짜 AI"

    def __init__(self, reply):
        self.reply, self.asked = reply, None

    def chat_json(self, system, user, **kw):
        self.asked = (system, user)
        return self.reply


def test_rule_plan_without_server_changes_nothing_and_says_what_to_do(api):
    r = api.auto_setup_plan("", False)
    assert r["ok"] and r["plan"]["source"] == "rule" and r["plan"]["role"] == "none"
    assert not r["diff"]["settings"] and not r["diff"]["mapping"]
    assert any("Modbus TCP/IP Server" in q for q in r["plan"]["questions"])


def test_rule_plan_finds_live_modbus_server_and_applies(api, fake_fio):
    port = fake_fio.server_address[1]
    api.save_settings({"fio_port": port})                       # 조사 대상에 들어가게(실제로는 502를 본다)
    r = api.auto_setup_plan("", False)
    assert r["plan"]["role"] == "tcp_client" and r["plan"]["settings"]["fio_port"] == port
    assert any("켜져 있는 칸: [3]" in x for x in r["plan"]["reasons"])
    done = api.auto_setup_apply(r["plan"], True, True)
    assert done["ok"] and done["connected"] and done["running"] and not done["connect_error"]
    time.sleep(0.3)
    st = api.plc_state()["state"]
    assert st["link"]["connected"] and st["running"] and st["bits"]["X4"] is True     # 센서 3번 칸 = X4 (X0 X1 X3 X4 순서)
    assert fake_fio.store.requests > 3


def test_ai_plan_is_validated_and_never_touches_unknown_keys(api, monkeypatch):
    reply = {"summary": "태그 목록대로 맞췄습니다", "role": "tcp_server",
             "settings": {"mb_srv_port": 1502, "gemini_model": "x", "theme": "dark"},          # 허용되지 않은 키는 버려야 한다
             "mapping": {"inputs": {"x0": 7, "X1": "8", "NOPE!": 3, "X3": 99999}, "names": {"x0": "시작 버튼"}},
             "reasons": ["사용자가 적은 태그 번호를 따랐습니다"], "questions": []}
    fake = FakeLLM(reply)
    monkeypatch.setattr(api, "_llm", lambda: fake)
    r = api.auto_setup_plan("Inputs 7 Start, 8 Stop", True)
    p = r["plan"]
    assert p["source"] == "ai" and p["role"] == "tcp_server" and p["settings"] == {"mb_srv_port": 1502}
    assert p["mapping"]["inputs"] == {"X0": 7, "X1": 8} and p["mapping"]["names"] == {"X0": "시작 버튼"}
    assert p["mapping"]["outputs"] == api._rt.mapping["outputs"]                    # AI가 안 준 표는 그대로
    assert any("NOPE!" in x for x in p["reasons"])
    assert "Inputs 7 Start" in fake.asked[1] and "api_key" not in fake.asked[1].lower() and "token" not in fake.asked[1].lower()
    assert {(d["dev"], d["new"]) for d in r["diff"]["mapping"] if d["table"] == "inputs"} >= {("X0", 7), ("X1", 8), ("X3", None)}
    api.save_settings({"mb_srv_port": 0})
    p["settings"] = {}
    done = api.auto_setup_apply(p, True, False)
    assert done["ok"] and done["connected"] and api._rt.server and api._rt.server.role == "tcp_server"
    assert api._rt.mapping["inputs"] == {"X0": 7, "X1": 8} and api._map_file(api._loaded).exists()


def test_ai_failure_falls_back_to_rule_plan(api, monkeypatch):
    import llm

    class Broken:
        label = "고장"

        def chat_json(self, *a, **k):
            raise llm.LLMError("키가 없습니다")
    monkeypatch.setattr(api, "_llm", lambda: Broken())
    r = api.auto_setup_plan("", True)
    assert r["ok"] and r["plan"]["source"] == "rule" and "키가 없습니다" in r["ai_error"]
