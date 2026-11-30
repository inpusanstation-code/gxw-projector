"""OPC 저장소(opcstore): 앱 쪽 잇기를 끊었다 새로 붙여도(앱 재시작) 클라이언트(Factory IO)의 연결은 그대로고 값이 양쪽으로 오간다."""
import asyncio
import socket
import threading
import time

import pytest

pytest.importorskip("asyncua")

from gxw_ladder import opcstore  # noqa: E402
from gxw_ladder.ilcsv import parse_il_text  # noqa: E402
from gxw_ladder.plc import PLC  # noqa: E402


def _port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def test_store_survives_app_restart():
    port, ctl = _port(), _port()
    threading.Thread(target=opcstore.serve, args=("127.0.0.1", port, ctl), daemon=True).start()
    tags = [{"name": "SEN", "dev": "X40", "type": "bit", "dir": "to_plc"},
            {"name": "MOTOR", "dev": "Y40", "type": "bit", "dir": "from_plc"},
            {"name": "LEVEL", "dev": "D1012", "type": "float", "scale": 100.0, "dir": "to_plc"}]
    plc = PLC(parse_il_text("LD X40\nOUT Y40\nEND\n"))
    link = opcstore.OpcStoreLink(lambda: plc, "127.0.0.1", port, ctl, tags=lambda: tags)
    assert link.start(), link.error
    url = f"opc.tcp://127.0.0.1:{port}/gxw-ladder/"

    async def client():
        from asyncua import Client, ua
        async with Client(url) as c:
            for _ in range(50):                                   # 태그가 생길 때까지
                try:
                    sen = c.get_node("ns=2;s=SEN"); await sen.read_value(); break
                except Exception:  # noqa: BLE001
                    await asyncio.sleep(0.1)
            mot, lev = c.get_node("ns=2;s=MOTOR"), c.get_node("ns=2;s=LEVEL")
            await sen.write_value(ua.Variant(True, ua.VariantType.Boolean))
            await lev.write_value(ua.Variant(7.25, ua.VariantType.Float))
            for _ in range(40):
                plc.scan()
                await asyncio.sleep(0.1)
                if await mot.read_value():
                    break
            first = (plc.read("X40"), plc.read("D1012"), await mot.read_value())
            link.stop()                                           # 앱이 꺼짐 — 클라이언트 연결은 그대로
            plc2 = PLC(parse_il_text("LD X40\nOUT Y40\nEND\n"))
            link2 = opcstore.OpcStoreLink(lambda: plc2, "127.0.0.1", port, ctl, tags=lambda: tags)
            assert link2.start(), link2.error                     # 앱이 다시 켜짐
            for _ in range(40):
                plc2.scan()
                await asyncio.sleep(0.1)
                if plc2.read("X40"):
                    break
            await sen.write_value(ua.Variant(False, ua.VariantType.Boolean))
            for _ in range(40):
                plc2.scan()
                await asyncio.sleep(0.1)
                if not await mot.read_value():
                    break
            second = (plc2.read("D1012"), await mot.read_value())
            link2.stop(quit_store=True)
            return first, second

    first, second = asyncio.run(client())
    assert first == (True, 725, True)
    assert second == (725, False)          # 새 앱도 Factory IO가 전에 쓴 값을 받았고, 그 뒤의 쓰기도 오간다


def test_link_delay_holds_signals():
    """신호 지연: Factory IO가 쓴 값이 PLC에 지연만큼 늦게 들어간다."""
    port, ctl = _port(), _port()
    threading.Thread(target=opcstore.serve, args=("127.0.0.1", port, ctl), daemon=True).start()
    tags = [{"name": "SEN", "dev": "X40", "type": "bit", "dir": "to_plc"}]
    plc = PLC(parse_il_text("LD X40\nOUT Y40\nEND\n"))
    link = opcstore.OpcStoreLink(lambda: plc, "127.0.0.1", port, ctl, tags=lambda: tags, delay=lambda: 400)
    assert link.start(), link.error

    async def client():
        from asyncua import Client, ua
        async with Client(f"opc.tcp://127.0.0.1:{port}/gxw-ladder/") as c:
            for _ in range(50):
                try:
                    sen = c.get_node("ns=2;s=SEN"); await sen.read_value(); break
                except Exception:  # noqa: BLE001
                    await asyncio.sleep(0.1)
            await asyncio.sleep(0.6)
            t0 = time.monotonic()
            await sen.write_value(ua.Variant(True, ua.VariantType.Boolean))
            while not plc.read("X40") and time.monotonic() - t0 < 5:
                await asyncio.sleep(0.01)
            return time.monotonic() - t0

    try:
        dt = asyncio.run(client())
    finally:
        link.stop(quit_store=True)
    assert 0.38 <= dt < 1.5, dt
