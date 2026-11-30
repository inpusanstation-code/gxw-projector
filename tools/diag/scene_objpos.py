import re
import sys
sys.stdout.reconfigure(encoding="utf-8")
t = open(sys.argv[1], encoding="utf-8-sig").read()
for key in sys.argv[2].split(","):
    i = t.find(f'Key="{key}"')
    a = t.rfind("<Object", 0, i)
    blk = t[a:i]
    pref = re.search(r'PrefabName="([^"]+)"', blk)
    pos = re.search(r'<Position X="([^"]+)" Y="([^"]+)" Z="([^"]+)"', blk)
    fw = re.search(r'<Forward X="([^"]+)" Y="([^"]+)" Z="([^"]+)"', blk)
    nm = re.search(r'Name="([^"]+)" Address="\d+" Key="' + key, t[a:i + 200])
    print(nm.group(1) if nm else key, pref.group(1) if pref else "?", tuple(round(float(v) / 8, 3) for v in pos.groups()) if pos else "?", fw.groups() if fw else "")
