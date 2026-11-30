"""장치 값을 0.3초마다 읽어 바뀐 것만 시각과 함께 찍는다. python watch.py <앱 폴더> <초> <장치,장치,...>"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
root, secs, devs = Path(sys.argv[1]), float(sys.argv[2]), sys.argv[3].split(",")
cfg = json.loads((root / "data" / "mcp.json").read_text(encoding="utf-8"))


def call(name, args):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}).encode()
    req = urllib.request.Request(cfg["url"], data=body, method="POST", headers={"Content-Type": "application/json", "Authorization": "Bearer " + cfg["token"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.loads(r.read())
    return json.loads(res["result"]["content"][0]["text"])


t0, prev, last_change = time.time(), {}, time.time()
while time.time() - t0 < secs:
    try:
        v = call("gxw_read_devices", {"devices": devs})
    except Exception as e:  # noqa: BLE001
        print(f"{time.time()-t0:6.1f}s 읽기 실패 {e}", flush=True); time.sleep(2); continue
    ch = {k: v.get(k) for k in devs if prev.get(k) != v.get(k)}
    if ch:
        print(f"{time.time()-t0:6.1f}s " + " ".join(f"{k}={x}" for k, x in ch.items()), flush=True)
        prev.update(ch)
        last_change = time.time()
    time.sleep(0.3)
print("끝", " ".join(f"{k}={prev.get(k)}" for k in devs), f"(마지막 변화 {time.time()-last_change:.0f}초 전)")
