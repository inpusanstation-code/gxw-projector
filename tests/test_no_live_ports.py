"""시험이 켜져 있는 진짜 앱(8770 MCP · 4840 OPC UA)·Factory IO(502/504)를 건드리지 않는지 — 지킴이 시험

- app.Api()를 만들기만 해서는 아무 포트도 열지 않는다(AI 조작 창구는 main()의 _mcp_apply가, OPC는 opc_start가 연다)
- mcp_port 0 = 빈 포트(예전엔 `or 8770` 때문에 0이 8770이 되어 진짜 앱의 포트를 같이 열었다)
- conftest의 막기가 실제로 동작한다
"""
import socket
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from conftest import LIVE_PORTS  # noqa: E402


@pytest.fixture
def binds(monkeypatch):
    seen = []
    inner = socket.socket.bind                     # conftest가 이미 감싼 것 — 그 위에 한 겹 더

    def bind(self, address):
        seen.append(address)
        return inner(self, address)

    monkeypatch.setattr(socket.socket, "bind", bind)
    return seen


@pytest.fixture
def app_mod(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    return app


def test_constructing_api_opens_no_listener(app_mod, binds, tmp_path):
    a = app_mod.Api()
    try:
        a._mcp.file = tmp_path / "mcp.json"
        assert binds == [] and a._mcp.httpd is None and a._opc is None
        a._mcp_apply()                                # 기본 설정(mcp_level off)이면 그대로 꺼져 있다
        assert a._mcp.httpd is None and binds == []
    finally:
        a.shutdown()


def test_mcp_port_zero_means_free_port_not_8770(app_mod, binds, tmp_path):
    import mcp_server
    assert mcp_server.want_port({"mcp_port": 0}) == 0
    assert mcp_server.want_port({}) == mcp_server.DEFAULT_PORT == 8770
    a = app_mod.Api()
    try:
        a._mcp.file = tmp_path / "mcp.json"
        a.save_settings({"mcp_level": "read", "mcp_port": 0})
        port = a._mcp.port
        assert a._mcp.httpd and port not in LIVE_PORTS and port != 0
        a._mcp_apply()                                # 0이면 이미 열린 빈 포트를 다시 열지 않는다
        assert a._mcp.port == port
        assert all(int(p) not in LIVE_PORTS for _, p in [x[:2] for x in binds])
    finally:
        a.shutdown()


@pytest.mark.parametrize("port", sorted(LIVE_PORTS))
def test_guard_blocks_live_ports(port):
    with socket.socket() as s:
        with pytest.raises(ConnectionRefusedError):
            s.connect(("127.0.0.1", port))
    with socket.socket() as s:
        with pytest.raises(OSError):
            s.bind(("127.0.0.1", port))
    with socket.socket() as s:
        assert s.connect_ex(("127.0.0.1", port)) != 0


def test_guard_blocks_outside_network():
    with pytest.raises(socket.gaierror):
        socket.getaddrinfo("api.github.com", 443)
    with socket.socket() as s:
        with pytest.raises(ConnectionRefusedError):
            s.connect(("140.82.112.6", 443))


def test_windows_mcp_server_does_not_share_ports():
    import os
    import mcp_server
    assert mcp_server._Server.allow_reuse_address == (os.name != "nt")
