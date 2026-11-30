"""인쇄본(쪽마다 뽑은 글) ↔ 앱이 .gxw에서 읽은 프로그램: 프로그램 순서 · 회로 번호(스텝) · 낱말(장치·레이블·상수·명령) 수.
  python pdf_cmp.py <앱 폴더> <gxw> <pdf 글 폴더> [프로그램 이름 — 자세히]
"""
import re
import sys
from collections import Counter
from pathlib import Path

ROOT, GXW, PDF = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
DETAIL = sys.argv[4] if len(sys.argv) > 4 else None
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
from gxw_ladder.decoder import decode_program  # noqa: E402
from gxw_ladder.gxw import load_gxw  # noqa: E402
from gxw_ladder.ladder import split_rungs, step_numbers  # noqa: E402

proj = load_gxw(GXW)
raw = {p.name: p for p in proj.programs}

# ---- 인쇄본: 쪽 → 데이터명, 글
pages = []
for f in sorted(PDF.glob("p*.txt")):
    t = f.read_text(encoding="utf-8")
    m = re.search(r"데이터명\s*:\s*(\S+)", t)
    head = t.strip().split("\n")[0].split()[0] if t.strip() else ""
    pages.append((f.stem, head, m.group(1) if m else None, t))
order, kinds = [], Counter()
for _, head, nm, _t in pages:
    kinds[head] += 1
    if nm and (not order or order[-1] != nm):
        order.append(nm)
print("쪽 종류:", dict(kinds))
print("인쇄본의 프로그램 순서:", order)
print("앱이 이은 순서        :", [p for p in proj.programs and [x.name for x in proj.programs]])

WORD = re.compile(r"K-\d+|[A-Za-z_][A-Za-z0-9_.]*|[<>=]+|[+\-*/](?=\s)")
ONLY = set(sys.argv[5].split(",")) if len(sys.argv) > 5 else None
SKIP = {"END"}


def pdf_side(name):
    text = "\n".join(t for _, head, nm, t in pages if nm == name and head in ("래더", "FB/FUN"))
    body = "\n".join(l for l in text.split("\n") if "데이터명" not in l and not l.strip().startswith(("래더", "FB/FUN")))
    steps = [int(x) for x in re.findall(r"\(\s*(\d+)\)", body)]
    body2 = re.sub(r"\(\s*\d+\)", " ", body)
    notes = []
    toks = Counter()
    for line in body2.split("\n"):
        s = line.strip()
        if not s:
            continue
        if re.search(r"[가-힣]", s) or s.startswith(";"):          # 설명문 줄
            notes.append(s)
            continue
        for w in WORD.findall(s):
            toks[w] += 1
    return steps, toks, notes


def gxw_side(name):
    p = raw[name]
    ins = decode_program(p.raw, proj.cpu) if p.raw else p.instructions
    nums = step_numbers(ins)
    starts = []
    prev_note = None
    for a, b in split_rungs(ins):
        if ins[a].op == "NOTE":                                    # 설명문만 있는 토막 — 다음 회로의 번호가 이 스텝
            prev_note = nums[a] if prev_note is None else prev_note
            continue
        if ins[a].op == "END":
            continue
        starts.append(prev_note if prev_note is not None else nums[a])
        prev_note = None
    toks = Counter()
    notes = []
    for i in ins:
        if i.op == "NOTE":
            notes.append(i.operands[0].text.strip('"'))
            continue
        if i.op in SKIP:
            continue
        op = i.op
        m = re.fullmatch(r"(LD|AND|OR)([<>=]+)", op)
        if m:
            toks[m.group(2)] += 1
        elif op in ("LD", "LDI", "AND", "ANI", "OR", "ORI", "OUT", "ANB", "ORB", "MPS", "MRD", "MPP", "LDP", "LDF", "ANDP", "ANDF", "ORP", "ORF"):
            pass                                                   # 그림(접점·코일)으로 찍힌다
        else:
            toks[op] += 1
        for o in i.operands:
            if o.label and o.text == "_TRUE":                      # FB 핀에 값을 넣는 줄(LD _TRUE / MOV 값 _핀)은 인쇄본에서 FB 상자의 핀으로 찍힌다
                toks["MOV"] -= 1
                continue
            toks[o.text[1:] if o.label and o.text.startswith("_") else o.text] += 1
    toks = +toks
    return starts, toks, notes, ins, nums


def norm_pdf(toks, name):
    out = Counter()
    inst = set(re.findall(r"FB BLK START \w+\((\w+)\)", " ".join(str(i) for i in raw[name].instructions))) if name in raw else set()
    insts = {m.group(2) for i in (decode_program(raw[name].raw, proj.cpu) if raw[name].raw else []) if i.op == "NOTE"
             for m in [re.search(r";FB BLK START (\w+)\((\w+)\)", i.operands[0].text)] if m} | inst
    for w, n in toks.items():
        if w in ("B", "W", "END") or w in insts:
            continue
        m = re.fullmatch(r"([A-Z]+P?)(K-?\d+)", w)                 # 붙어 찍힌 것: WXORPK48
        if m and m.group(1) not in ("K",):
            out[m.group(1)] += n
            out[m.group(2)] += n
            continue
        m = re.fullmatch(r"([XY])0([0-9A-F]+)", w)                 # 16진 번호 앞의 0: Y0A8 = YA8
        out[m.group(1) + m.group(2) if m else w] += n
    return out


tot_bad = 0
for name in list(dict.fromkeys(order)):
    if ONLY and name not in ONLY:
        continue
    if name not in raw:
        print(f"\n[{name}] 앱이 읽은 프로그램에 없음")
        continue
    ps, pt, pn = pdf_side(name)
    gs, gt, gn, ins, nums = gxw_side(name)
    pt = norm_pdf(pt, name)
    only_pdf = pt - gt
    only_gxw = gt - pt
    allstarts = set(nums)
    step_ok = set(ps) <= set(gs) | ({nums[-1] - 2, nums[-1] - 1} if nums else set()) and (len(ps) == len(gs) + 1 or len(ps) == len(gs) or any(o.label for i in ins for o in i.operands))
    if not step_ok and set(ps) <= allstarts:
        print(f"   (인쇄본의 회로 번호 {len(ps)}개는 모두 앱이 센 명령의 시작 스텝과 맞음 — 회로를 나누는 자리만 다름)")
    print(f"\n[{name}] 회로 {len(ps)}(인쇄본) / {len(gs)}(앱) · 회로 번호 {'같음' if step_ok else '다름'} · 끝 스텝 앱 {nums[-1] if nums else 0}"
          f" · 설명문 {len(pn)}/{len(gn)} · 낱말 {sum(pt.values())}/{sum(gt.values())}")
    if not step_ok:
        tot_bad += 1
        a, b = set(ps), set(gs)
        print("   인쇄본에만 있는 회로 번호:", sorted(a - b)[:25], "· 앱에만:", sorted(b - a)[:25])
        for k, (x, y) in enumerate(zip(ps, gs)):
            if x != y:
                print(f"   처음 어긋나는 곳: {k}번째 회로 — 인쇄본 {x} · 앱 {y}")
                break
    if only_pdf or only_gxw:
        tot_bad += 1
        print("   인쇄본에만:", dict(only_pdf.most_common(30)))
        print("   앱에만    :", dict(only_gxw.most_common(30)))
    if DETAIL == name:
        for n, i in zip(nums, ins):
            print(f"      {n:5} {i}")
print("\n어긋난 곳이 있는 프로그램 수:", tot_bad)
