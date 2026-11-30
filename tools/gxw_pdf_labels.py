"""인쇄본의 '라벨' 쪽(클래스 · 라벨명 · 데이터형) ↔ 앱이 레이블에 준 장치 종류."""
import re
import sys
from pathlib import Path

ROOT, GXW, PDF = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
from gxw_ladder import fbflat  # noqa: E402
from gxw_ladder.gxw import load_gxw  # noqa: E402

proj = load_gxw(GXW)
WANT = {"Bit": "M", "Word[Signed]": "D", "Word[Unsigned]/Bit String[16-bit]": "D", "Timer": "T", "Counter": "C", "Double Word[Signed]": "D"}
by_fb = {}
for d, nm in proj.names.items():
    prog, rest = nm.split(" | ")
    if "." in rest:
        inst, lab = rest.split(".", 1)
        by_fb.setdefault((prog, inst), {})[lab] = d
inst_fb = {}
bad = tot = 0
for f in sorted(PDF.glob("p*.txt")):
    t = f.read_text(encoding="utf-8")
    if not t.strip().startswith("라벨"):
        continue
    name = re.search(r"데이터명\s*:\s*(\S+)", t).group(1)
    rows = re.findall(r"^\s*\d+\s+(VAR\w*)\s+(\w+)\s+(\S.*?)\s*$", t, re.M)
    if not rows:
        continue
    if name in proj.fbs:
        insts = [(k, v) for k, v in by_fb.items() if True]
        mine = [v for (prog, inst), v in by_fb.items() if set(v) >= {r[1] for r in rows}]
        print(f"[{name}] 인쇄본 레이블 {len(rows)}개 · 이 FB의 인스턴스 {len(mine)}개")
        for cls, lab, typ in rows:
            tot += 1
            typ = re.split(r"\s{2,}", typ)[0]
            want = WANT.get(typ)
            got = {m[lab][0] for m in mine if lab in m}
            if not mine or got != {want}:
                bad += 1
                print(f"   !! {cls} {lab}: 인쇄본 {typ} → {want} · 앱 {sorted(got)}")
    else:
        print(f"[{name}] 인스턴스:", [(r[1], re.split(r'\s{2,}', r[2])[0]) for r in rows])
print("레이블", tot, "· 종류가 다른 것", bad)
