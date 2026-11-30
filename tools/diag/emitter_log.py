"""존 1 투입: 리셋·가동 뒤 Y40(이미터)·D1000(품종)·X40(입구 센서)·C1을 기록. Factory IO가 보낸 X40은 저장소에서 20 ms로."""
import json
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
root, secs = Path(sys.argv[1]), float(sys.argv[2])
cfg = json.loads((root / "data" / "mcp.json").read_text(encoding="utf-8"))
t0 = time.time()
stop = threading.Event()


def call(name, args):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}).encode()
    req = urllib.request.Request(cfg["url"], data=body, method="POST", headers={"Content-Type": "application/json", "Authorization": "Bearer " + cfg["token"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        t = json.loads(r.read())["result"]["content"][0]["text"]
    try:
        return json.loads(t)
    except ValueError:
        return t


def store():
    c = socket.create_connection(("127.0.0.1", 4849)); f = c.makefile("rwb")
    f.write(b'{"since": 0}\n'); f.flush(); since = json.loads(f.readline())["seq"]
    last = {}
    while not stop.is_set():
        f.write((json.dumps({"since": since}) + "\n").encode()); f.flush()
        r = json.loads(f.readline()); since = r["seq"]
        for d, v in r["ext"].items():
            if d in ("X40", "X50", "X52") and last.get(d) != v:
                last[d] = v
                print(f"{time.time()-t0:7.2f}s FIO→ {d}={v}", flush=True)
        time.sleep(0.02)


for d, v in (("D9052", 1), ("D9052", 0), ("D9050", 1), ("D9050", 0), ("D9063", 1)):
    call("gxw_write_device", {"device": d, "value": v}); time.sleep(1)
t0 = time.time()
threading.Thread(target=store, daemon=True).start()
DEVS = ["D100", "M100", "Y40", "D1000", "T1", "C1", "X40", "M101", "M110", "M111"]
prev = {}
while time.time() - t0 < secs:
    v = call("gxw_read_devices", {"devices": DEVS})
    ch = {k: v[k] for k in DEVS if prev.get(k) != v[k]}
    if ch:
        print(f"{time.time()-t0:7.2f}s PLC  " + " ".join(f"{k}={x}" for k, x in ch.items()), flush=True)
        prev.update(ch)
    time.sleep(0.1)
stop.set()
