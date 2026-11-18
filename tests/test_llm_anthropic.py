"""Claude API 요청 모양: temperature를 보내지 않고(새 모델이 400), 출력 한도는 넉넉히, 거절·키 오류는 알아듣게."""
import pytest

import llm


class Resp:
    def __init__(self, status, data):
        self.status_code, self._data, self.text, self.headers = status, data, str(data), {}

    def json(self):
        return self._data


@pytest.fixture
def sent(monkeypatch):
    box = {}

    def post(url, headers=None, json=None, timeout=None, stream=False):
        box.update(url=url, headers=headers, body=json)
        return box.get("resp") or Resp(200, {"content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": "OK"}], "stop_reason": "end_turn"})

    monkeypatch.setattr(llm.requests, "post", post)
    return box


def m():
    return llm.LLM({"provider": "anthropic", "anthropic_key": "sk-ant-x", "anthropic_model": "claude-sonnet-5-5"})


def test_body_has_no_temperature_and_room_for_thinking(sent):
    assert m().chat("시스템", "질문", max_tokens=20, temperature=0) == "OK"   # 생각 블록은 건너뛰고 글만
    b = sent["body"]
    assert "temperature" not in b and b["max_tokens"] >= 8000
    assert b["system"] == "시스템" and b["messages"] == [{"role": "user", "content": "질문"}]
    assert sent["headers"]["anthropic-version"] == "2023-06-01" and sent["url"].endswith("/v1/messages")


def test_refusal_and_bad_key_explained(sent):
    sent["resp"] = Resp(200, {"content": [], "stop_reason": "refusal"})
    with pytest.raises(llm.LLMError, match="거절"):
        m().chat("s", "q")
    sent["resp"] = Resp(401, {"error": {}})
    with pytest.raises(llm.LLMError, match="키"):
        m().chat("s", "q")
