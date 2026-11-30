"""팀 브리지의 OPC 노드로 구역 단계·수량을 0.2초마다 — 바뀐 것만."""
import asyncio
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
NAMES = ["SC_STEP_Z3", "SC_STEP_Z4", "SC_STEP_Z5", "SC_STEP_Z6", "SC_STEP_Z7", "SC_CNT_OK_L", "SC_CNT_OK_R", "SC_CNT_IN", "Z1_PICK_SEN", "Z3_PP0_DET", "Z3_PP0_X_POS", "Z3_PP0_Y_POS", "Z3_PP0_Z_POS"]


async def main(secs):
    from asyncua import Client
    async with Client("opc.tcp://127.0.0.1:4840") as c:
        nodes = {n: c.get_node(f"ns=2;s={n}") for n in NAMES}
        prev, t0 = {}, time.time()
        while time.time() - t0 < secs:
            cur = {}
            for n, nd in nodes.items():
                try:
                    v = await nd.read_value()
                    cur[n] = round(v, 2) if isinstance(v, float) else v
                except Exception:  # noqa: BLE001
                    cur[n] = "?"
            ch = {k: v for k, v in cur.items() if prev.get(k) != v}
            if ch:
                print(f"{time.time()-t0:6.1f}s " + " ".join(f"{k}={v}" for k, v in ch.items()), flush=True)
                prev.update(ch)
            await asyncio.sleep(0.2)

asyncio.run(main(float(sys.argv[1])))
