"""왼쪽 집기 한 바퀴를 0.1초마다 지켜보고, 집게가 내려가는 순간(FB 스텝 20) Factory IO 화면을 찍는다. python pickwatch.py <앱 폴더> <출력 폴더> <초>"""
import base64
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
root, out, secs = Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3])
sys.path.insert(0, str(root))
from gxw_ladder import fioview  # noqa: E402

cfg = json.loads((root / "data" / "mcp.json").read_text(encoding="utf-8"))
DEVS = ["D300", "D500", "X47", "Y52", "Y51", "Y4F", "X48", "XC2", "YD6", "D13302", "D5013", "D5014", "D5015", "D5010", "D5011", "D5012"]


def call(name, args):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}).encode()
    req = urllib.request.Request(cfg["url"], data=body, method="POST", headers={"Content-Type": "application/json", "Authorization": "Bearer " + cfg["token"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(json.loads(r.read())["result"]["content"][0]["text"])


def shot(tag):
    try:
        g = fioview.grab(1600)
        d = g["data"]
        (out / f"pick_{tag}.jpg").write_bytes(base64.b64decode(d.split(",", 1)[-1]) if isinstance(d, str) else d)
    except Exception as e:  # noqa: BLE001
        print("찍기 실패", e)


t0, prev, shots = time.time(), {}, set()
while time.time() - t0 < secs:
    v = call("gxw_read_devices", {"devices": DEVS})
    ch = {k: v[k] for k in DEVS if prev.get(k) != v[k]}
    if ch:
        print(f"{time.time()-t0:6.2f}s " + " ".join(f"{k}={x}" for k, x in ch.items()), flush=True)
        prev.update(ch)
    if v["X47"] and "x47" not in shots:
        shots.add("x47"); shot("x47_on")
    if v["D13302"] == 20 and "s20" not in shots:
        shots.add("s20"); time.sleep(1.0); shot("fb20")
    if v["D13302"] == 900 or v["D13302"] == 100:
        print("FB 끝:", v["D13302"]); break
    time.sleep(0.1)
