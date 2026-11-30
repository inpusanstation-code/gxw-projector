import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, sys.argv[1])
import gxw_ladder as g
L = g.load_any(sys.argv[2], sys.argv[3])
for k, i in enumerate(L.instructions):
    print(k, i)
