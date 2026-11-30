import asyncio, time, sys
sys.stdout.reconfigure(encoding="utf-8")
async def main():
    from asyncua import Client
    t0 = time.time()
    async with Client("opc.tcp://127.0.0.1:4840/gxw-ladder/", timeout=10) as c:
        t1 = time.time()
        objs = await c.nodes.objects.get_children()
        t2 = time.time()
        v = await c.get_node("ns=2;s=Z1_SEN0").read_value()
        t3 = time.time()
        print(f"connect {t1-t0:.2f}s browse {len(objs)} nodes {t2-t1:.2f}s read {t3-t2:.3f}s value {v}")
asyncio.run(main())
