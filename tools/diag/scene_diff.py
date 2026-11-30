import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, sys.argv[1])
from gxw_ladder import factoryio

a = factoryio.read_layout(sys.argv[2])
b = factoryio.read_layout(sys.argv[3])


def idx(L):
    out = {}
    for p in L["parts"]:
        out[p.get("key") or (p["prefab"], round(p["x"], 2), round(p["z"], 2))] = p
    return out


A, B = idx(a), idx(b)
print("parts", len(A), len(B))
moved, only_a, only_b = [], [k for k in A if k not in B], [k for k in B if k not in A]
for k in A:
    if k in B:
        p, q = A[k], B[k]
        if abs(p["x"] - q["x"]) > 0.01 or abs(p["z"] - q["z"]) > 0.01 or abs(p.get("y", 0) - q.get("y", 0)) > 0.01:
            moved.append((p["prefab"], p.get("name") or [t.get("name") for t in p.get("tags", [])][:2], (p["x"], p.get("y"), p["z"]), (q["x"], q.get("y"), q["z"])))
print("moved", len(moved))
for m in moved[:40]:
    print(" ", m)
print("only old", [(A[k]["prefab"], [t.get("name") for t in A[k].get("tags", [])][:2], A[k]["x"], A[k]["z"]) for k in only_a][:30])
print("only new", [(B[k]["prefab"], [t.get("name") for t in B[k].get("tags", [])][:2], B[k]["x"], B[k]["z"]) for k in only_b][:30])
