"""Factory IO처럼 TCP가 끊긴 뒤 새 채널에서 예전 세션 열쇠로 읽기만 보내도 다시 붙는지(opcua_server.patch_reconnect)."""
import asyncio
import socket

import pytest

asyncua = pytest.importorskip("asyncua")

from gxw_ladder.opcua_server import OpcUaBridge  # noqa: E402
from gxw_ladder.plc import PLC  # noqa: E402
from gxw_ladder.ilcsv import parse_il_text  # noqa: E402


def _port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


async def _raw_read(url: str, token, node: str):
    """세션을 만들지 않고 채널만 열어 그 열쇠로 읽는다(Factory IO가 다시 붙을 때 하는 일)."""
    from asyncua import Client, ua
    c = Client(url)
    await c.connect_socket()
    try:
        await c.send_hello()
        await c.open_secure_channel()
        c.uaclient.protocol.authentication_token = token
        rv = ua.ReadValueId(); rv.NodeId = ua.NodeId.from_string(node); rv.AttributeId = ua.AttributeIds.Value
        p = ua.ReadParameters(); p.NodesToRead = [rv]
        res = await c.uaclient.read(p)
        return res[0].Value.Value
    finally:
        c.disconnect_socket()


def test_reconnect_with_old_token():
    plc = PLC(parse_il_text("LD X40\nOUT Y0\nEND\n"))
    plc.write("Y0", 1)
    port = _port()
    tags = [{"name": "Z1_RUN", "dev": "Y0", "type": "bit"}]
    br = OpcUaBridge(lambda: plc, "127.0.0.1", port, period_ms=20, tags=lambda: tags)
    assert br.start(), br.error
    url = f"opc.tcp://127.0.0.1:{port}/gxw-ladder/"

    async def first():
        from asyncua import Client
        c = Client(url)
        await c.connect()
        tok = c.uaclient.protocol.authentication_token
        v = await c.get_node("ns=2;s=Z1_RUN").read_value()
        c.uaclient.protocol.transport.close()      # 끊김(세션은 닫지 않음)
        return tok, v
    try:
        tok, v = asyncio.run(first())
        assert v is True
        assert asyncio.run(_raw_read(url, tok, "ns=2;s=Z1_RUN")) is True        # 남은 세션에 다시 잇기
    finally:
        br.stop()
    # 앱을 다시 켜 서버가 새로 뜬 경우: 모르는 열쇠도 받아 준다
    br2 = OpcUaBridge(lambda: plc, "127.0.0.1", port, period_ms=20, tags=lambda: tags)
    assert br2.start(), br2.error
    try:
        assert asyncio.run(_raw_read(url, tok, "ns=2;s=Z1_RUN")) is True
    finally:
        br2.stop()


def test_activate_unknown_session_token():
    """다른 서버(팀 브리지 등)에서 받은 세션 열쇠로 ActivateSession을 보내도 받아 준다 — Factory IO의 CONNECT가 그렇게 한다."""
    plc = PLC(parse_il_text("LD X40\nOUT Y0\nEND\n"))
    plc.write("Y0", 1)
    port = _port()
    tags = [{"name": "Z1_RUN", "dev": "Y0", "type": "bit"}]
    br = OpcUaBridge(lambda: plc, "127.0.0.1", port, period_ms=20, tags=lambda: tags)
    assert br.start(), br.error
    url = f"opc.tcp://127.0.0.1:{port}/gxw-ladder/"

    async def run():
        from asyncua import Client, ua
        c = Client(url)
        await c.connect_socket()
        try:
            await c.send_hello()
            await c.open_secure_channel()
            c.uaclient.protocol.authentication_token = ua.NodeId(987654, 0)     # 이 서버가 만든 적 없는 열쇠
            p = ua.ActivateSessionParameters()
            p.LocaleIds = ["en"]
            tok = ua.AnonymousIdentityToken()
            tok.PolicyId = "anonymous"
            p.UserIdentityToken = tok
            await c.uaclient.activate_session(p)
            rv = ua.ReadValueId(); rv.NodeId = ua.NodeId.from_string("ns=2;s=Z1_RUN"); rv.AttributeId = ua.AttributeIds.Value
            rp = ua.ReadParameters(); rp.NodesToRead = [rv]
            return (await c.uaclient.read(rp))[0].Value.Value
        finally:
            c.disconnect_socket()

    try:
        assert asyncio.run(run()) is True
    finally:
        br.stop()
