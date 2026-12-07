"""OPC 서버가 떠 있는 채로 태그의 장치 번호가 바뀌면(래더 번호 옮기기) 새 장치로 값을 주고받는다"""
import asyncio
import socket
import time

from gxw_ladder.opcua_server import OpcUaBridge


class P:
    def __init__(self):
        self.v = {}

    def read(self, d):
        return self.v.get(d, 0)

    def write(self, d, x):
        self.v[d] = x

    def snapshot(self):
        return {"bits": {}, "words": {}, "forced": []}


def test_tag_follows_renumbered_device():
    from asyncua import Client, ua
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p, tags = P(), [{"name": "LEVEL", "dev": "D2012", "type": "word", "dir": "to_plc"}, {"name": "TARGET", "dev": "D4000", "type": "word", "dir": "from_plc"}]
    br = OpcUaBridge(lambda: p, "127.0.0.1", port, period_ms=10, tags=lambda: tags)
    assert br.start()

    async def go():
        async with Client(f"opc.tcp://127.0.0.1:{port}/gxw-ladder/") as c:
            lv, tg = c.get_node("ns=2;s=LEVEL"), c.get_node("ns=2;s=TARGET")
            await lv.write_value(ua.Variant(426, ua.VariantType.Int32))
            await asyncio.sleep(0.3)
            assert p.v.get("D2012") == 426
            p.v["D4000"] = 55
            tags[0]["dev"], tags[1]["dev"] = "D1062", "D2000"
            p.v["D2000"] = 12
            await asyncio.sleep(1.5)
            assert p.v.get("D1062") == 426 and await lv.read_value() == 426      # Factory IO가 준 값이 새 자리로
            assert await tg.read_value() == 12
            await lv.write_value(ua.Variant(500, ua.VariantType.Int32))
            await asyncio.sleep(0.3)
            assert p.v["D1062"] == 500 and p.v["D2012"] == 426                    # 옛 자리는 더 안 건드린다
    try:
        time.sleep(0.5)
        asyncio.run(go())
    finally:
        br.stop()
