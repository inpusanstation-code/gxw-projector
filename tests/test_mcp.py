"""AI 조작 창구(MCP): 실제 HTTP 요청으로 — 토큰·허용 수준·세팅 흐름·stdio 다리"""
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIO5 = ROOT / "examples" / "factoryIO5.gxw"


@pytest.fixture
def api(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    a = app.Api()
    a._mcp.file = tmp_path / "mcp.json"
    yield a
    a.shutdown()


def rpc(api, method, params=None, token=None, headers=None, mid=1):
    body = json.dumps({"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}}).encode()
    req = urllib.request.Request(api._mcp.url, data=body, method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {token or api._mcp.token}", **(headers or {})})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read() or b"null")


def tool(api, name, **args):
    r = rpc(api, "tools/call", {"name": name, "arguments": args})["result"]
    text = r["content"][0]["text"]
    try:
        return r["isError"], json.loads(text)
    except ValueError:
        return r["isError"], text


def test_off_by_default_and_token_required(api):
    api._mcp_apply()
    assert api._mcp.httpd is None                                   # 기본은 꺼짐
    api.save_settings({"mcp_level": "read", "mcp_port": 0})
    assert api._mcp.httpd and api._mcp.url.startswith("http://127.0.0.1:")
    with pytest.raises(urllib.error.HTTPError) as e:
        rpc(api, "ping", token="wrong")
    assert e.value.code == 401
    with pytest.raises(urllib.error.HTTPError) as e:
        rpc(api, "ping", headers={"Origin": "http://evil.example"})  # 웹 페이지에서 온 요청은 거절
    assert e.value.code == 403
    init = rpc(api, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}})["result"]
    assert init["protocolVersion"] == "2025-06-18" and "tools" in init["capabilities"] and init["serverInfo"]["name"] == "gxw-ladder"
    names = [t["name"] for t in rpc(api, "tools/list")["result"]["tools"]]
    assert "gxw_status" in names and "gxw_set_mapping" in names and "gxw_run" in names
    api.save_settings({"mcp_level": "off"})
    assert api._mcp.httpd is None


def test_levels_gate_tools(api):
    api.save_settings({"mcp_level": "read", "mcp_port": 0})
    err, st = tool(api, "gxw_status")
    assert not err and st["project"] is None and st["ai_level"] == "read"
    err, msg = tool(api, "gxw_open_project", path=str(FIO5))
    assert err and "세팅" in msg                                     # 보기만 허락 → 거절하고 무엇을 올려야 하는지 알려 준다
    api.save_settings({"mcp_level": "setup"})
    err, r = tool(api, "gxw_open_project", path=str(FIO5))
    assert not err and r["steps"] == 176
    err, msg = tool(api, "gxw_run", run=True)
    assert err and "조작" in msg and api._rt.running is False
    assert [l["tool"] for l in api._mcp.log][:2] == ["gxw_run", "gxw_open_project"] and api._mcp.log[0]["ok"] is False


def test_setup_flow_like_an_agent(api):
    """AI가 하는 순서 그대로: 조사 → 열기 → 매핑 → 서버 켜기 → RUN → 값 쓰고 읽기"""
    api.save_settings({"mcp_level": "control", "mcp_port": 0})
    rev = api.plc_state()["rev"]
    err, probe = tool(api, "gxw_probe")
    assert not err and str(FIO5) in probe["example_files"] and isinstance(probe["serial_ports"], list)
    assert not tool(api, "gxw_open_project", path=str(FIO5))[0]
    err, m = tool(api, "gxw_get_mapping")
    assert not err and m["inputs"]["X0"] == 0 and m["saved"] is False
    m["inputs"] = {"X0": 5, "X1": 6}
    m["names"] = {"X0": "시작 버튼"}
    err, saved = tool(api, "gxw_set_mapping", **{k: m[k] for k in ("inputs", "outputs", "input_registers", "holding_registers", "names")})
    assert not err and saved["mapping"]["inputs"] == {"X0": 5, "X1": 6}
    err, c = tool(api, "gxw_connect", role="tcp_server", host="127.0.0.1", port=0)
    assert not err and c["modbus_server"]["role"] == "tcp_server"
    assert not tool(api, "gxw_run", run=True)[0]
    err, w = tool(api, "gxw_write_device", device="x0", value=True)
    assert not err and w == {"X0": True}
    import time
    time.sleep(0.2)
    err, v = tool(api, "gxw_read_devices", devices=["M0", "Y20", "D4"])
    assert not err and v == {"M0": True, "Y20": True, "D4": 0}
    err, prog = tool(api, "gxw_program")
    assert not err and "    0  LD X0" in prog and "  175  END" in prog
    err, r = tool(api, "gxw_apply_program", il="LD X0\nOUT Y20\nEND")
    assert not err and r["steps"] == 3 and api._edited
    assert not tool(api, "gxw_revert_program")[0] and not api._edited
    assert not tool(api, "gxw_disconnect", what="all")[0] and api._rt.server is None
    assert api.plc_state()["rev"] > rev                              # 화면이 다시 읽도록 번호가 올라간다


def test_stdio_bridge(api, tmp_path):
    api.save_settings({"mcp_level": "read", "mcp_port": 0})
    lines = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
             {"jsonrpc": "2.0", "method": "notifications/initialized"},
             {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "gxw_status", "arguments": {}}}]
    out = subprocess.run([sys.executable, str(ROOT / "tools" / "mcp_stdio.py")], input="\n".join(json.dumps(x) for x in lines) + "\n",
                         capture_output=True, text=True, encoding="utf-8", timeout=30, env={**__import__("os").environ, "GXW_MCP_CONF": str(tmp_path / "mcp.json")})
    got = [json.loads(x) for x in out.stdout.splitlines()]
    assert [g["id"] for g in got] == [1, 2]                         # 알림에는 답이 없다
    assert got[0]["result"]["serverInfo"]["name"] == "gxw-ladder" and got[1]["result"]["isError"] is False
    api.save_settings({"mcp_level": "off"})
    out = subprocess.run([sys.executable, str(ROOT / "tools" / "mcp_stdio.py")], input=json.dumps(lines[2]) + "\n",
                         capture_output=True, text=True, encoding="utf-8", timeout=30, env={**__import__("os").environ, "GXW_MCP_CONF": str(tmp_path / "mcp.json")})
    assert "앱" in json.loads(out.stdout)["error"]["message"]          # 꺼져 있으면 이유를 알려 준다
