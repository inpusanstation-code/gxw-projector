"""탱크 배출 밸브를 잠깐 강제로 열어 수위가 바뀌는지 = OPC로 값이 오가는지. python tanktest.py <앱 폴더>"""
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
        res = json.loads(r.read())
    t = res["result"]["content"][0]["text"]
    try:
        return json.loads(t)
    except ValueError:
        return t


lv = lambda: call("gxw_read_devices", {"devices": ["D1012"]})["D1012"]  # noqa: E731
call("gxw_force", {"device": "D1010", "value": 0, "on": True})
a = lv()
b = a
call("gxw_force", {"device": "D1010", "value": 1000, "on": True})      # 다시 채움
time.sleep(5)
c = lv()
call("gxw_force", {"device": "D1010", "on": False})
call("gxw_force", {"device": "D1011", "on": False})
print(f"수위 {a} → 배출 5초 {b} → 채움 5초 {c} :", "값이 오감" if (a != b or b != c) else "값이 안 오감")
