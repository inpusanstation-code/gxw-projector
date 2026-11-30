"""팀 브리지(OPC 4840)에 SCADA처럼 지령: 가동 펄스 + 자동 생산 켜기, 그 뒤 상태 읽기."""
import asyncio
import sys

sys.stdout.reconfigure(encoding="utf-8")


async def main():
    from asyncua import Client, ua
    async with Client("opc.tcp://127.0.0.1:4840") as c:
        async def w(name, v, vt):
            n = c.get_node(f"ns=2;s={name}")
            await n.write_value(ua.DataValue(ua.Variant(v, vt)))

        async def r(name):
            try:
                return await c.get_node(f"ns=2;s={name}").read_value()
            except Exception as e:  # noqa: BLE001
                return f"? {type(e).__name__}"

        print("전:", {k: await r(k) for k in ("SC_RUN_HOLD", "SC_STEP_Z1", "SC_STEP_Z2", "CMD_AUTO")})
        vt = (await c.get_node("ns=2;s=CMD_RUN").read_data_type_as_variant_type())
        await w("CMD_RUN", 1, vt); await asyncio.sleep(2.0); await w("CMD_RUN", 0, vt)
        vt2 = (await c.get_node("ns=2;s=CMD_AUTO").read_data_type_as_variant_type())
        await w("CMD_AUTO", 1, vt2)
        await asyncio.sleep(4)
        print("후:", {k: await r(k) for k in ("SC_RUN_HOLD", "SC_STEP_Z1", "SC_STEP_Z2", "CMD_AUTO")})

asyncio.run(main())
