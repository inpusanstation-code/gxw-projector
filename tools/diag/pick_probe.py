"""3축 집게를 손으로 움직여 제품이 있는 자리를 찾는다(강제 → 끝나면 모두 풂). python probe_pick.py <앱>"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
cfg = json.loads((Path(sys.argv[1]) / "data" / "mcp.json").read_text(encoding="utf-8"))


def call(name, args):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}).encode()
    req = urllib.request.Request(cfg["url"], data=body, method="POST", headers={"Content-Type": "application/json", "Authorization": "Bearer " + cfg["token"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        t = json.loads(r.read())["result"]["content"][0]["text"]
    try:
        return json.loads(t)
    except ValueError:
        return t


def f(dev, v):
    call("gxw_force", {"device": dev, "value": v, "on": True})


def rd():
    return call("gxw_read_devices", {"devices": ["D5013", "D5014", "D5015", "XC2"]})


def go(x, y, z, wait=6.0):
    f("D5010", x); f("D5011", y); f("D5012", z)
    t0 = time.time()
    while time.time() - t0 < wait:
        v = rd()
        if abs(v["D5013"] - x) <= 5 and abs(v["D5014"] - y) <= 5 and abs(v["D5015"] - z) <= 5:
            return v
        time.sleep(0.15)
    return rd()


hits = []
try:
    go(1000, 550, 0)
    for y in (450, 500, 550, 600, 650):
        for x in (850, 900, 950, 1000):
            go(x, y, 0, 5)
            v = go(x, y, 1000, 5)
            time.sleep(0.4)
            v = rd()
            print(f"X {x/100:.2f}  Y {y/100:.2f}  Z {v['D5015']/100:.2f}  감지 {v['XC2']}", flush=True)
            if v["XC2"]:
                hits.append((x, y))
            go(x, y, 0, 5)
finally:
    for d in ("D5010", "D5011", "D5012"):
        call("gxw_force", {"device": d, "on": False})
print("감지된 자리:", hits)
