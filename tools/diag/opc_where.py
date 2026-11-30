"""OPC 항목 이름 → 장면의 태그(Key) → 그 태그를 가진 설비의 자리. python opcwhere.py <앱> <장면> 이름,이름"""
import re
import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, sys.argv[1])
from gxw_ladder import factoryio

t = open(sys.argv[2], encoding="utf-8-sig").read()
L = factoryio.read_layout(sys.argv[2])
items = {m.group(3): (m.group(1), m.group(2)) for m in re.finditer(r'InputPointIOKey="([^"]+)" OutputPointIOKey="([^"]+)" ItemName="ns=2;s=([^"]+)"', t)}
for name in sys.argv[3].split(","):
    ik, ok = items.get(name, (None, None))
    key = ik if ik and not ik.startswith("00000000") else ok
    tag = re.search(r'<(\w+) Key="' + re.escape(key or "x") + r'"[^>]*Name="([^"]*)"', t) if key else None
    hit = None
    for p in L["parts"]:
        for tg in p.get("tags", []):
            if tg.get("key") == key:
                hit = p
    print(name, "->", tag.group(2) if tag else key, "@", (hit["prefab"], round(hit["x"], 3), round(hit.get("y", 0), 3), round(hit["z"], 3), hit.get("forward"), hit.get("len")) if hit else "?")
