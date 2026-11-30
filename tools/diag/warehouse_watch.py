"""창고 입고 한 번: 팔레트가 X100(적재 입구 센서)에 닿고 크레인이 가져가는 동안 기록 + 화면 두 장."""
import base64
import json
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
root, out, secs = Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3])
sys.path.insert(0, str(root))
from gxw_ladder import fioview  # noqa: E402

cfg = json.loads((root / "data" / "mcp.json").read_text(encoding="utf-8"))
t0 = time.time()
stop = threading.Event()


def call(devs):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "gxw_read_devices", "arguments": {"devices": devs}}}).encode()
    req = urllib.request.Request(cfg["url"], data=body, method="POST", headers={"Content-Type": "application/json", "Authorization": "Bearer " + cfg["token"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(json.loads(r.read())["result"]["content"][0]["text"])


def store():
    c = socket.create_connection(("127.0.0.1", 4849)); f = c.makefile("rwb")
    f.write(b'{"since": 0}\n'); f.flush(); since = json.loads(f.readline())["seq"]
    last = {}
    while not stop.is_set():
        f.write((json.dumps({"since": since}) + "\n").encode()); f.flush()
        r = json.loads(f.readline()); since = r["seq"]
        for d, v in r["ext"].items():
            if d == "X100" and last.get(d) != v:
                last[d] = v
                print(f"{time.time()-t0:7.2f}s FIO→ {d}={v}", flush=True)
        time.sleep(0.02)


def shot(tag):
    try:
        g = fioview.grab(1600); d = g["data"]
        (out / f"wh_{tag}.jpg").write_bytes(base64.b64decode(d.split(",", 1)[-1]) if isinstance(d, str) else d)
    except Exception as e:  # noqa: BLE001
        print("찍기 실패", e)


threading.Thread(target=store, daemon=True).start()
DEVS = ["D550", "D700", "X100", "Y100", "YCB", "YCA", "D4103", "D4104", "D4132", "D4131"]
prev, n, end_at = {}, 0, None
while time.time() - t0 < secs:
    v = call(DEVS)
    ch = {k: v[k] for k in DEVS if prev.get(k) != v[k]}
    if ch:
        print(f"{time.time()-t0:7.2f}s PLC  " + " ".join(f"{k}={x}" for k, x in ch.items()), flush=True)
        if ch.get("X100") is True:
            n += 1; shot(f"{n}_x100"); time.sleep(2); shot(f"{n}_x100_2s")
        if ch.get("D700") == 900:
            shot(f"{n}_d700_900")
        prev.update(ch)
    if v["D700"] == 0 and n >= 1 and end_at is None and prev.get("D550") == 0:
        end_at = time.time() + 20
    if end_at and time.time() > end_at:
        break
    time.sleep(0.1)
stop.set()
