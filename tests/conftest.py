"""시험은 이 PC에 켜져 있는 진짜 Factory IO·장면 폴더·켜져 있는 앱을 보지 않는다 (필요한 시험은 가짜를 넣는다)

- Factory IO 프로세스·장면 폴더 → 가짜(없음)
- 켜져 있는 앱·Factory IO가 쓰는 고정 포트(LIVE_PORTS)에는 접속도, 열기도 못 하게 막는다
  (Windows는 SO_REUSEADDR로 이미 쓰는 포트를 또 열 수 있어서, 막지 않으면 시험 서버가 진짜 앱의 포트를 가로채거나
  시험의 요청이 진짜 앱으로 간다 — test_mcp가 401로 실패하던 원인). 시험의 서버는 늘 포트 0(빈 포트)으로.
"""
import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 502·503·504 = Factory IO Modbus 서버(이 PC는 504) · 4840 = 앱의 OPC UA 서버 · 8770 = 앱의 AI 조작 창구(MCP)
LIVE_PORTS = frozenset({502, 503, 504, 4840, 8770})
_LOCAL = {"127.0.0.1", "localhost", "::1", "0.0.0.0", "", "::"}


def _addr(address):
    if isinstance(address, tuple) and len(address) >= 2:
        return str(address[0]), address[1]
    return None, None


def _blocked(address) -> bool:
    host, port = _addr(address)
    try:
        return host is not None and host.lower() in _LOCAL and int(port) in LIVE_PORTS
    except (TypeError, ValueError):
        return False


def _remote(address) -> bool:
    """이 PC 밖(인터넷·다른 PC)으로 나가는 접속 — 시험에서는 쓰지 않는다(GitHub 업데이트 확인·AI 공급자 등은 가짜로)"""
    host, _ = _addr(address)
    if host is None:
        return False                                  # AF_UNIX 등
    h = host.lower()
    return not (h in _LOCAL or h.startswith("127.") or h.startswith("::ffff:127."))


@pytest.fixture(autouse=True)
def no_live_ports(monkeypatch):
    real_connect, real_connect_ex, real_bind = socket.socket.connect, socket.socket.connect_ex, socket.socket.bind

    def connect(self, address):
        if _blocked(address):
            raise ConnectionRefusedError(10061, f"시험 중에는 {address}에 붙지 않는다 (conftest LIVE_PORTS)")
        if _remote(address):
            raise ConnectionRefusedError(10061, f"시험 중에는 바깥({address})으로 나가지 않는다 (conftest)")
        return real_connect(self, address)

    def connect_ex(self, address):
        if _blocked(address) or _remote(address):
            return 10061
        return real_connect_ex(self, address)

    def bind(self, address):
        if _blocked(address):
            raise OSError(10048, f"시험 중에는 {address}를 열지 않는다 (conftest LIVE_PORTS) — 포트 0을 쓸 것")
        return real_bind(self, address)

    real_gai = socket.getaddrinfo

    def getaddrinfo(host, *a, **k):                   # 이름 풀기(DNS)도 바깥으로 나가지 않게
        h = (host.decode() if isinstance(host, bytes) else str(host or "")).lower()
        if h and h not in _LOCAL and not h.startswith("127.") and not h.replace(".", "").isdigit():
            raise socket.gaierror(11001, f"시험 중에는 바깥 이름({h})을 풀지 않는다 (conftest)")
        return real_gai(host, *a, **k)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket.socket, "bind", bind)


@pytest.fixture(autouse=True)
def no_real_factoryio(tmp_path, monkeypatch):
    from gxw_ladder import factoryio
    monkeypatch.setattr(factoryio, "find_process", lambda: {"running": False, "pid": None, "ports": []})
    monkeypatch.setattr(factoryio, "scene_dir", lambda: tmp_path / "no-scenes")


def free_port() -> int:
    """지금 비어 있는 포트 하나 (OPC·Modbus 시험 서버용 — 고정 번호를 쓰지 않는다)"""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def free_tcp_port():
    return free_port()
