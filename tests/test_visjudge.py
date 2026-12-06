"""공장 재가동은 시간이 아니라 화면 판단(visjudge)으로."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_worksave import api  # noqa: E402,F401

import visjudge  # noqa: E402


def test_parse():
    v = visjudge.parse('blah {"restart": true, "confidence": 0.8, "problems": [{"kind": "pallet_tipped", "where": "창고 입구", "what": "팔레트가 엎어짐"}], "summary": "엎어짐"}')
    assert v["restart"] and v["problems"][0]["kind"] == "pallet_tipped"
    assert not visjudge.parse('{"restart": true, "confidence": 0.9, "problems": []}')["restart"]     # 무엇이 잘못인지 못 대면 아니다
    assert not visjudge.parse('{"restart": true, "confidence": 0.3, "problems": [{"kind": "x"}]}')["restart"]
    assert not visjudge.parse("모르겠다")["restart"]


class FakeLLM:
    vision_error = ""

    def __init__(self, ans):
        self.ans, self.got = ans, None

    def chat(self, system, user, **kw):
        self.got = kw.get("images")
        return self.ans


def test_judge_needs_images():
    assert not visjudge.judge(FakeLLM('{"restart": true}'), [], "x")["restart"]
    llm = FakeLLM('{"restart": true, "confidence": 0.9, "problems": [{"kind": "conveyor_jam", "where": "A", "what": "막힘"}]}')
    assert visjudge.judge(llm, [(b"x", "image/jpeg")], "x")["restart"] and llm.got


def test_auto_reset_waits_for_screen(api, monkeypatch):
    assert api.new_project("P", "LD X0\nOUT Y20\n")["ok"]
    api.plc_run(True)
    monkeypatch.setattr(api, "assess", lambda look=False, now=None: {"verdict": "stalled", "why": "구역 2가 오래 섬", "key": "stall:D200"})
    monkeypatch.setattr(api, "_bunch_reset_sec", lambda: 0)
    api.JAM_RESTART_SEC = 0
    restarted = []
    monkeypatch.setattr(api, "restart_verified", lambda: restarted.append(1) or {})
    monkeypatch.setattr(api, "team_send", lambda req: {"ok": False})
    api._vis_test = lambda key, reason: {"restart": False, "problems": [], "summary": "정상 대기"}
    api._auto_reset_tick()
    r = api._auto_reset_tick()
    assert r["action"] == "visual_ok" and not restarted and api._rt.running       # 화면이 정상이면 아무것도 안 한다
    api._vis_cache = {}
    api._vis_test = lambda key, reason: {"restart": True, "confidence": 0.9, "problems": [{"kind": "pallet_tipped", "where": "A", "what": "엎어짐"}], "summary": "엎어짐"}
    sent = []
    monkeypatch.setattr(api, "team_send", lambda req: sent.append(req) or {"ok": True})
    r = api._auto_reset_tick()
    assert r["action"] == "ai_fix" and sent and "고치고 다시 시작" in sent[0]["text"] and not restarted


def test_claude_cli_gets_image_files(tmp_path):
    import base64
    import aicli
    msgs = [{"role": "user", "content": "봐", "images": [{"data": base64.b64encode(b"jpg").decode(), "mime": "image/jpeg"}]}]
    names = aicli._write_images(msgs, str(tmp_path))
    assert names == ["shot1.jpg"] and (tmp_path / "shot1.jpg").read_bytes() == b"jpg"
    a = aicli._args("claude", "claude", "", "", True)
    assert a[a.index("--tools") + 1] == "Read" and "--allowedTools" in a
    assert aicli._args("claude", "claude", "", "", False)[a.index("--tools") + 1] == ""
