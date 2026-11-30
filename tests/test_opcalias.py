"""OPC UA 서버의 이름 붙은 태그(매핑의 opc_tags): 다른 브리지에 맞춘 Factory IO 장면이 쓰는 이름·형식 그대로 붙는다."""
import asyncio
import socket
import time

import pytest

from gxw_ladder.ilcsv import parse_il_text
from gxw_ladder.opcua_server import OpcUaBridge
from gxw_ladder.plc import PLC


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def test_named_tags_follow_the_plc_both_ways():
    ua = pytest.importorskip("asyncua").ua
    from asyncua import Client
    plc = PLC(parse_il_text("LD X40\nOUT Y40\nEND\n"))
    plc.write("D1000", 32)
    tags = [{"name": "Z1_SEN0", "dev": "X40", "type": "bit"}, {"name": "Z1_EMIT_PART", "dev": "D1000", "type": "word"},
            {"name": "Z1_TANK_LEVEL", "dev": "D1012", "type": "float", "scale": 100}, {"name": "깨진 줄"}]
    port = free_port()
    b = OpcUaBridge(lambda: plc, "127.0.0.1", port, period_ms=20, tags=lambda: tags)
    assert b.start(), b.error
    try:
        async def go():
            async with Client(f"opc.tcp://localhost:{port}/") as c:
                for _ in range(100):
                    if b.aliases == 3:
                        break
                    await asyncio.sleep(0.05)
                part = c.get_node("ns=2;s=Z1_EMIT_PART")
                assert await part.read_value() == 32
                assert (await part.read_data_type_as_variant_type()) == ua.VariantType.Int32      # 워드는 Int32(브리지와 같게)
                await c.get_node("ns=2;s=Z1_SEN0").write_value(ua.DataValue(ua.Variant(True, ua.VariantType.Boolean)))
                await c.get_node("ns=2;s=Z1_TANK_LEVEL").write_value(ua.DataValue(ua.Variant(7.25, ua.VariantType.Float)))
                await asyncio.sleep(0.3)
                assert plc.read("X40") and plc.read("D1012") == 725                               # 실수 태그 = 장치 값 ÷ scale
                plc.write("D1000", 64)
                await asyncio.sleep(0.3)
                assert await part.read_value() == 64                                              # PLC가 바꾸면 태그로
        asyncio.run(go())
        assert b.status()["aliases"] == 3
    finally:
        b.stop()
        time.sleep(0.1)
