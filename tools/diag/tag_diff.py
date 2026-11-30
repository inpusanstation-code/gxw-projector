import json
import sys

import yaml

sys.stdout.reconfigure(encoding="utf-8")
y = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
m = json.load(open(sys.argv[2], encoding="utf-8"))


def walk(o, out):
    if isinstance(o, dict):
        if "name" in o and ("address" in o or "device" in o or "dev" in o):
            out[str(o["name"])] = str(o.get("address") or o.get("device") or o.get("dev")).upper()
        else:
            for k, v in o.items():
                if isinstance(v, (str, int)) and isinstance(k, str) and k.isupper() and not isinstance(v, bool):
                    pass
                walk(v, out)
    elif isinstance(o, list):
        for v in o:
            walk(v, out)


new = {}
walk(y, new)
if not new:
    print("yaml keys:", list(y)[:10] if isinstance(y, dict) else type(y))
    print(json.dumps(y, ensure_ascii=False, default=str)[:800])
cur = {t["name"]: t["dev"].upper() for t in m["opc_tags"]}
print("new tags", len(new), "current", len(cur))
diff = [(n, cur.get(n), new.get(n)) for n in sorted(set(cur) | set(new)) if cur.get(n) != new.get(n)]
print("different:", len(diff))
for d in diff[:60]:
    print(d)
