"""토큰 줄이기(agent_lean) — 도구 설명 줄이기 · 답 길이 한도 · 지침 나누기 · API 캐시 · 오래된 도구 답 줄이기"""
import json

import apiagent
import mcp_server
import qaagent


def test_short_desc_cuts_long_and_keeps_short():
    assert mcp_server.short_desc("짧은 설명") == "짧은 설명"
    long = "첫 문장이다. " + "가" * 600
    s = mcp_server.short_desc(long)
    assert len(s) < 360 and s.endswith("(자세히: gxw_guide)") and s.startswith("첫 문장이다")


def test_tools_list_is_much_smaller_when_lean():
    full = sum(len(d) for _, _, d, _ in mcp_server.TOOLS)
    lean = sum(len(mcp_server.short_desc(d)) for _, _, d, _ in mcp_server.TOOLS)
    assert lean < full * 0.8
    assert any(t[0] == "gxw_guide" for t in mcp_server.TOOLS)


def test_fit_result():
    assert mcp_server.fit_result("abc") == "abc"
    t = mcp_server.fit_result("x" * 20000, 1000)
    assert len(t) < 1200 and "잘랐다" in t


def test_lean_playbook_keeps_core_and_guide_has_full_sections():
    lean = qaagent.lean_playbook()
    assert len(lean) < len(qaagent.PLAYBOOK) * 0.8
    for core in ("[기본 원칙", "[일하는 순서]", "[보고 쓰는 법", "[지킬 것]", "[시간이 아니라 사건을 기다린다"):
        assert core in lean
    topics = qaagent.guide()["topics"]
    assert set(topics) == set(qaagent.GUIDE_FULL)
    for k in topics:
        assert f'gxw_guide {{topic: "{k}"}}' in lean
        full = qaagent.guide(k)["text"]
        assert full.split("\n")[0][:20] in qaagent.PLAYBOOK and len(full) > 300
    assert "PositioningRightBar" in lean                        # 확인된 사실의 차례는 남는다


def test_guide_tool_through_server(tmp_path):
    class S:
        def get(self):
            return {"agent_lean": True, "mcp_level": "read"}
    class A:
        _settings = S()
    srv = mcp_server.McpServer(A(), tmp_path, tmp_path)
    r = srv.call("gxw_guide", {"tool": "gxw_watch"})
    t = r["content"][0]["text"]
    assert not r["isError"], t
    body = json.JSONDecoder().raw_decode(t)[0]
    assert body["tool"] == "gxw_watch" and len(body["description"]) > 400
    r = srv.call("gxw_guide", {"topic": "failover"})
    assert not r["isError"] and "고장" in r["content"][0]["text"]


def test_thin_results_and_cache_tail():
    msgs = [{"role": "user", "content": "할 일"}]
    for i in range(10):
        msgs.append({"role": "assistant", "content": [{"type": "tool_use", "id": f"t{i}", "name": "x", "input": {}}]})
        msgs.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": [{"type": "text", "text": "가" * 5000}]}]})
    apiagent.Wire.thin_results(msgs, keep=6, cap=100)
    lens = [len(m["content"][0]["content"][0]["text"]) for m in msgs if m["role"] == "user" and isinstance(m["content"], list)]
    assert lens[-6:] == [5000] * 6 and all(n < 200 for n in lens[:4])
    tail = apiagent.Wire._cache_tail(msgs)
    assert tail[-1]["content"][-1].get("cache_control") and "cache_control" not in msgs[-1]["content"][-1]
    o = [{"role": "tool", "tool_call_id": str(i), "content": "나" * 3000} for i in range(8)]
    apiagent.Wire.thin_results(o, keep=6, cap=100)
    assert len(o[0]["content"]) < 200 and len(o[-1]["content"]) == 3000


def test_anthropic_body_has_cache_control(monkeypatch):
    sent = {}

    class R:
        status_code = 200
        text = ""
        def json(self):
            return {"content": [{"type": "text", "text": "끝"}], "usage": {"input_tokens": 10, "cache_read_input_tokens": 900, "output_tokens": 5}}

    def post(url, json=None, headers=None, timeout=None):
        sent["body"] = json
        return R()
    monkeypatch.setattr(apiagent.requests, "post", post)
    monkeypatch.setattr(apiagent.llm, "_busy", lambda *a, **k: None)
    w = apiagent.Wire({"provider": "anthropic", "anthropic_key": "k", "anthropic_model": "m"})
    w.send("지침", [{"role": "user", "content": "안녕"}], apiagent.tool_specs(mcp_server.TOOLS[:3], lean=True))
    b = sent["body"]
    assert b["system"][0]["cache_control"] and b["tools"][-1]["cache_control"]
    assert b["messages"][-1]["content"][-1]["cache_control"]
    assert w.usage == {"in": 10, "cache_read": 900, "cache_write": 0, "out": 5}
    assert "900" in qaagent.usage_text(w.usage)
