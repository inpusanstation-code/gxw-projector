"""apiagent: API로 연결한 AI가 도구를 부르는 고리 — 가짜 공급자 답으로 형식·고리만 본다."""
import apiagent
import mcp_server


class FakeMcp:
    def __init__(self):
        self.override, self.calls = None, []

    def call(self, name, args):
        self.calls.append((name, args))
        if name == "gxw_screenshot":
            return {"content": [{"type": "image", "data": "QUJD", "mimeType": "image/jpeg"}, {"type": "text", "text": "화면"}], "isError": False}
        return {"content": [{"type": "text", "text": '{"ok": true}'}], "isError": False}


class FakeApi:
    def __init__(self):
        self._mcp, self._rt = FakeMcp(), None


class FakeWire(apiagent.Wire):
    def __init__(self, p, script):
        self.cfg, self.p, self.script, self.sent = {"provider": p}, p, list(script), []

    def send(self, system, msgs, tools, timeout=300):
        self.sent.append([dict(m) if isinstance(m, dict) else m for m in msgs])
        return self.script.pop(0)


def test_tool_specs_cover_all_tools():
    specs = apiagent.tool_specs(mcp_server.TOOLS)
    names = {s["name"] for s in specs}
    assert {"gxw_burst", "gxw_try", "gxw_screenshot", "gxw_design_apply", "gxw_scene_add"} <= names
    assert all(s["schema"]["type"] == "object" for s in specs)


def _run(p):
    api = FakeApi()
    script = [("찍어 본다", [{"id": "c1", "name": "gxw_screenshot", "args": {"camera": 3}}], {"role": "assistant", "content": "x"}, False),
              ("상태", [{"id": "c2", "name": "gxw_status", "args": {}}], {"role": "assistant", "content": "y"}, False),
              ("보고: 끝까지 2번", [], {"role": "assistant", "content": "z"}, True)]
    w = FakeWire(p, script)
    a = apiagent.Agent(api, "떨어진다", 5, wire=w)
    a.run()
    return a, api, w


def test_loop_openai_shape_and_images():
    a, api, w = _run("openai")
    assert a.state == "done" and a.summary.startswith("보고") and a.calls == 2
    assert [c[0] for c in api._mcp.calls] == ["gxw_screenshot", "gxw_status"]
    assert api._mcp.override is None                         # 끝나면 창구 수준을 되돌린다
    second = w.sent[1]
    assert any(m.get("role") == "tool" for m in second)
    pic = [m for m in second if m.get("role") == "user" and isinstance(m.get("content"), list)]
    assert pic and pic[0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_loop_anthropic_shape():
    a, api, w = _run("anthropic")
    blk = w.sent[1][-1]["content"][0]
    assert blk["type"] == "tool_result" and blk["tool_use_id"] == "c1"
    assert any(x["type"] == "image" for x in blk["content"])


def test_thin_images_keeps_last_two():
    msgs = [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "u"}}]} for _ in range(4)]
    apiagent.Wire.thin_images(msgs)
    kinds = [m["content"][0]["type"] for m in msgs]
    assert kinds == ["text", "text", "image_url", "image_url"]


def test_squash_analog_runs():
    import agenttools
    ch = [{"t": 0.1, "dev": "X58", "name": "high 1", "a": 1, "b": 0},
          {"t": 0.2, "dev": "D29", "name": "Position", "a": 444, "b": 400},
          {"t": 0.3, "dev": "D29", "name": "Position", "a": 400, "b": 200},
          {"t": 0.4, "dev": "X56", "name": "high 0", "a": 0, "b": 1},
          {"t": 0.5, "dev": "D29", "name": "Position", "a": 200, "b": 0}]
    assert agenttools.squash(ch) == ["0.1s X58 high 1 1→0", "0.2s D29 Position 444→0 (0.2~0.5s)", "0.4s X56 high 0 0→1"]


def test_remove_part_keeps_rest(tmp_path):
    import agenttools
    import pytest
    f = tmp_path / "s.factoryio"
    f.write_bytes(("﻿<FactoryIO>\r\n<Object><Proxy PrefabName=\"Aligner2\" Key=\"a\"><Position X=\"1\" Y=\"8\" Z=\"2\" /></Proxy></Object>\r\n"
                   "<Object><Proxy PrefabName=\"Sensor\" Key=\"b\"><Position X=\"1\" Y=\"8\" Z=\"2\" /></Proxy><BinaryInput Key=\"k\" /></Object>\r\n</FactoryIO>").encode("utf-8"))
    r = agenttools.remove_part(f, "a")
    t = f.read_bytes()
    assert r["removed"] and t.startswith(b"\xef\xbb\xbf") and b'Key="a"' not in t and b'Key="b"' in t and b"\r\n" in t
    with pytest.raises(ValueError):
        agenttools.remove_part(f, "b")                       # 태그 있는 설비는 안 뺀다


def test_unknown_provider_rejected():
    import llm
    import pytest
    with pytest.raises(llm.LLMError):
        apiagent.Wire({"provider": "cli"})
