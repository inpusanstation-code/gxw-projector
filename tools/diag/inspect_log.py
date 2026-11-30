"""왼쪽 조립 판정 한 번을 기록: Factory IO가 보낸 저울·비전 값(OPC 저장소, 20 ms) + 래더가 담은 값(앱, 100 ms).
python vislog.py <앱> <초> — zone 3이 70(양품) 또는 100(불량)이 되면 2초 더 보고 끝."""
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
WATCH = {"D1020", "D1021", "D1022", "X43", "X41", "X42"}


def store():
    c = socket.create_connection(("127.0.0.1", 4849)); f = c.makefile("rwb")
    f.write(b'{"since": 0}\n'); f.flush(); since = json.loads(f.readline())["seq"]
    last = {}
    while not stop.is_set():
        f.write((json.dumps({"since": since}) + "\n").encode()); f.flush()
        r = json.loads(f.readline()); since = r["seq"]
        for d, v in r["ext"].items():
            if d in WATCH and last.get(d) != v:
                last[d] = v
                print(f"{time.time()-t0:7.2f}s FIO→ {d}={v}", flush=True)
        time.sleep(0.02)


def call(devs):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "gxw_read_devices", "arguments": {"devices": devs}}}).encode()
    req = urllib.request.Request(cfg["url"], data=body, method="POST", headers={"Content-Type": "application/json", "Authorization": "Bearer " + cfg["token"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(json.loads(r.read())["result"]["content"][0]["text"])


threading.Thread(target=store, daemon=True).start()
DEVS = ["D300", "D10", "D20", "D50", "D60", "D70", "M351", "M352", "M353", "M354", "T350", "D1020", "D1021", "D1022"]
prev, end_at = {}, None
while time.time() - t0 < secs:
    v = call(DEVS)
    ch = {k: v[k] for k in DEVS if prev.get(k) != v[k]}
    if ch:
        print(f"{time.time()-t0:7.2f}s PLC  " + " ".join(f"{k}={x}" for k, x in ch.items()), flush=True)
        prev.update(ch)
    if v["D300"] in (70, 100) and end_at is None:
        end_at = time.time() + 2
    if end_at and time.time() > end_at:
        break
    time.sleep(0.1)
stop.set()
