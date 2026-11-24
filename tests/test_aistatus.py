"""AI 연결 상태(설정 창 맨 위): 구독 플랜인지 API 키인지 · 연결됐는지 · 무엇이 빠졌는지 — AI를 부르지 않고."""
import aicli
import app
import keystore


def _api(monkeypatch, **settings):
    api = app.Api()
    api._settings.data.update(settings)
    return api


def test_subscription_states(monkeypatch):
    aicli.LAST_MODEL.clear()
    api = _api(monkeypatch, provider="cli", cli_tool="claude", cli_model="")
    tool = {"claude": {"name": "Claude Code", "plan": "Claude Pro · Max", "path": None, "install": "npm i", "login_note": ""}}
    monkeypatch.setattr(aicli, "status", lambda: tool)
    st = api.ai_status()["status"]
    assert st["kind"] == "sub" and st["state"] == "no" and "설치" in st["todo"] and "구독 플랜" in st["how"]
    tool["claude"]["path"] = "C:/x/claude.exe"
    monkeypatch.setattr(aicli, "login_state", lambda t: {"known": True, "logged_in": False, "plan": "", "method": ""})
    st = api.ai_status()["status"]
    assert st["state"] == "no" and "로그인" in st["todo"]
    monkeypatch.setattr(aicli, "login_state", lambda t: {"known": True, "logged_in": True, "plan": "max", "method": "claude.ai"})
    st = api.ai_status()["status"]
    assert st["state"] == "ok" and st["title"] == "연결됨" and "Max 플랜" in st["detail"] and st["model"].startswith("도구의 기본 모델")
    monkeypatch.setattr(aicli, "login_state", lambda t: {"known": False, "logged_in": None, "plan": "", "method": ""})
    st = api.ai_status()["status"]
    assert st["state"] == "ready" and "연결 시험" in st["todo"]      # 로그인 여부를 미리 알 수 없는 도구


def test_api_key_states_and_test_result(monkeypatch):
    api = _api(monkeypatch, provider="gemini", gemini_model="gemini-2.5-flash")
    keys = {"gemini_key": {"set": False, "source": "", "masked": ""}}
    monkeypatch.setattr(keystore, "status", lambda: keys)
    st = api.ai_status()["status"]
    assert st["kind"] == "api" and st["state"] == "no" and "API 키" in st["todo"] and "요금" in st["how"]
    keys["gemini_key"] = {"set": True, "source": "keyring", "masked": "…abcd"}
    st = api.ai_status()["status"]
    assert st["state"] == "ready" and "…abcd" in st["detail"] and "tested" not in st

    class Ok:
        label = "Gemini"

        def chat(self, *a, **k):
            return "OK"

    monkeypatch.setattr(api, "_llm", lambda: Ok())
    r = api.ai_test()
    assert r["ok"] and r["status"]["state"] == "ok" and r["status"]["tested"]["ok"]
    api._settings.data["gemini_model"] = "gemini-2.5-pro"          # 연결을 바꾸면 지난 시험은 이 연결의 것이 아니다
    st = api.ai_status()["status"]
    assert st["state"] == "ready" and "tested" not in st


def test_real_model_name_from_cli_and_reset_on_change(monkeypatch):
    out, err = aicli._claude_json('{"type": "result", "result": "OK", "is_error": false, "modelUsage": {'
                                  '"claude-haiku-5-5": {"inputTokens": 30, "outputTokens": 40}, '
                                  '"claude-fable-5-2": {"inputTokens": 2, "outputTokens": 4, "cacheReadInputTokens": 9000}}}', "")
    assert out == "OK" and aicli.LAST_MODEL["claude"] == "claude-fable-5-2"      # 곁일을 한 작은 모델이 아니라 대화를 맡은 모델
    assert aicli._claude_json("그냥 글", "e") == ("그냥 글", "e")               # JSON이 아니면 그대로
    assert aicli._claude_json('{"type": "result", "result": "한도 초과", "is_error": true}', "")[0] == ""
    api = app.Api()
    monkeypatch.setattr(api._settings, "_write", lambda: None)      # 이 PC의 진짜 설정 파일은 건드리지 않는다
    api._settings.data.update(provider="cli", cli_tool="claude", cli_model="")
    monkeypatch.setattr(aicli, "status", lambda: {"claude": {"name": "Claude Code", "path": "x"}})
    monkeypatch.setattr(aicli, "login_state", lambda t: {"known": True, "logged_in": True, "plan": "max", "method": "claude.ai"})
    assert api.ai_status()["status"]["model"].startswith("claude-fable-5-2") and "Claude Code · claude-fable-5-2" in api._llm().label
    api.save_settings({"cli_model": "sonnet"})                     # 모델을 바꾸면 지난 이름은 버린다
    st = api.ai_status()["status"]
    assert "claude" not in aicli.LAST_MODEL and st["model"].startswith("sonnet") and "연결 시험" in st["model"]
    api.save_settings({"cli_model": ""})
