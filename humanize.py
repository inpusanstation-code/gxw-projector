"""래더의 장치 번호를 사람이 붙인 것처럼 — GX Works2가 레이블·FB 안쪽 변수에 자동으로 매긴 큰 번호(D13305 · M9203 · T2030: 범위 끝에서 거꾸로)를
그 구역이 쓰는 번호대(zone3 → D300대 · M300대 · T300대)의 빈 자리로, 프로그램에 나오는 차례대로 옮긴다.
(사용자 2026-12-07: "d 레지스터 번호사용이 너무 비인간적임, 저렇게 큰 번호를 먼저 사용하는건 너무 부자연스러움")

plan(명령들, names, 밖에서 쓰는 장치) → {ren{옛: 새}, names{새: 이름}, groups, skipped} · rename(명령 글, ren) · same(명령들, ren) = 시뮬레이터로 같은 동작인지.
odd(장치) = 사람이 안 쓸 큰 번호 — AI가 새로 쓰려 하면 gxw_ladder_edit가 free(…)의 빈 번호를 알려 주며 거절한다.
"""
import random
import re

LIMIT = {"D": 10000, "M": 8192, "T": 1500, "C": 1000}        # 이 번호부터는 사람이 먼저 쓰지 않는 큰 번호
_DEV = re.compile(r"^(?:K\d)?([A-Z]+?)(\d+)(?:[.Z].*)?$")
_TOK = re.compile(r"(?<![A-Z0-9])((?:K\d)?)([DMTC])(\d+)(?![0-9A-F])")
_WIDE = re.compile(r"^(LD|AND|OR)?(D|E|ED)(=|<>|>=|<=|>|<|\+|-|\*|/|MOV|INC|DEC|FLT|INT|CML|XCH|AND|OR|XOR)")


# AI가 래더를 쓰거나 고칠 때의 규칙 — 프롬프트(scenegen · fix)와 자율 AI의 지침(qaagent)이 같이 쓴다
STYLE_EN = """LADDER STYLE - write it the way an experienced field engineer does, so a student can read it, learn from it and use it on a real machine:
- Order of sections, each opened by NOTE "===== 1. 공통 - 운전·정지 =====": 1 common (start/stop self-hold, mode, emergency stop first) -> 2 automatic sequence, one section per machine or zone -> 3 fault detection -> 4 outputs.
- Sequence: one step register per zone (zone 1 = D100, zone 2 = D200 ...), steps in tens (K10, K20, K30) so a step can be inserted later. One rung = one transition: LD running / AND= step / condition / MOV next step. Rungs in the order the part travels, never in reverse.
- Outputs: every Y is driven in ONE place, in the output section, from the steps in which it is on (LD= D100 K20 / OR= D100 K30 / AND interlock / OUT Y20). Do not scatter SET/RST of the same device over the program; use OUT or a self-hold unless the state must really be latched.
- Device numbers: small and grouped by zone - zone 3 uses M300s, T300s, D300s, in order from a multiple of ten. Never D10000+, M8192+, T1500+ or other numbers at the end of the range, and never M999-style leftovers. Always-on is SM400, first scan is SM402.
- NEW PROJECT register map (an existing program keeps its own map): D100-D1999 process steps and data by zone, D2000-D2999 warehouse/stock and anything kept through power-off, D3000-D3999 commands and data exchanged with HMI/SCADA/web (contiguous inside the block). Leave the gaps for later growth. Never D4000 and above: FX uses D8000s and the old A series D9000s as system registers. D registers given by the scene's I/O list are taken - skip them.
- Every movement that can fail has a watchdog timer that sets an alarm bit; moves wait for the limit switch or sensor, not for a guessed time.
- Interlocks (forward/reverse, up/down, two machines on one belt) are visible contacts in the output rung.
- NOTE above each rung says what it does and why in plain Korean; every internal device gets a short Korean name (Z3 푸셔 전진 완료)."""
STYLE_KO = """[래더는 사람이 짠 것처럼 — 보고 배워서 현장에서 쓸 수 있게] (사용자: "기계적인 느낌이 강하다 … 사람이 보고 배워서 실전에서 진짜 써먹을 수 있는 구조로")
- 번호는 작게, 그 구역의 번호대로: 3구역이면 M300 · T300 · D300대의 빈 자리를 10의 배수부터 차례로. D10000 이상 · M8192 이상 · T1500 이상은 쓰지 않는다(앱이 거절하고 빈 번호를 알려 준다).
- **새 프로젝트의 D 번호 구역**(사용자가 정함 2026-12-07): D100~D1999 = 구역별 공정 단계·데이터 / D2000번대 = 창고·재고처럼 정전 뒤에도 남길 값 / D3000번대 = HMI·SCADA·웹과 주고받는 명령·값(구역 안에서는 붙여 쓴다).
  D4000 이상은 쓰지 않는다(FX의 D8000번대 · 옛 A 시리즈의 D9000번대는 시스템 전용이라 다른 PLC로 옮기면 부딪친다). 장면의 입출력에 이미 준 D 번호는 비켜 간다. **이미 있는 프로젝트는 그 프로젝트의 구역을 그대로** 따른다(예: SCADA가 D9000번대면 새 명령도 거기).
- 회로의 차례 = 물건이 가는 차례: 공통(운전·정지·비상) → 구역마다 순서(단계는 10씩 K10 · K20 · K30, 한 회로 = 넘어가기 하나) → 이상 감지 → 출력. 새 회로는 그 구역의 같은 종류 회로 옆에 넣는다 — 프로그램 끝에 몰아 붙이지 않는다.
- 출력(Y)은 한 곳에서만 OUT(켜지는 단계들을 OR로, 서로 부딪치는 동작은 그 회로에 인터록 접점으로). SET/RST를 여기저기 흩지 않는다. 꼭 기억해야 하는 상태만 SET/RST.
- 움직임은 시간이 아니라 리밋·센서를 기다리고, 안 올 수 있는 것에는 감시 타이머 → 이상 비트. 늘 켜짐은 SM400.
- 기존 사람이 쓴 방식(번호대 · 단계 값 · 이름 붙이는 법)이 있으면 그것을 따른다. 회로마다 NOTE로 '무엇을 · 왜'를 한국어 한 줄."""


def split(text: str):
    m = _DEV.match(str(text or "").upper())
    return (m.group(1), int(m.group(2))) if m and m.group(1) in LIMIT else None


def odd(dev: str) -> bool:
    d = split(dev)
    return bool(d and d[1] >= LIMIT[d[0]])


NEW_D_MAX = 4000                                             # 새 프로젝트에서 AI가 쓸 D는 이 밑으로(D100~ 공정 · D2000~ 재고 · D3000~ HMI·SCADA)


def odd_new(ins, taken=()) -> list[str]:
    """새 프로젝트의 래더에서 번호 구역을 벗어난 장치들 — taken = 장면의 입출력에 준 장치(그대로 둔다)"""
    t, out = {str(x).upper() for x in taken}, set()
    for i in ins:
        if str(i).startswith("NOTE"):
            continue
        for o in i.operands:
            d = split(o.text)
            if d and f"{d[0]}{d[1]}" not in t and (d[1] >= LIMIT[d[0]] or (d[0] == "D" and d[1] >= NEW_D_MAX)):
                out.add(f"{d[0]}{d[1]}")
    return sorted(out)


NEW_MAP_TEXT = "번호 구역에 맞게 쓸 것 — D100~D1999 공정 단계·데이터 · D2000번대 창고·재고 · D3000번대 HMI·SCADA, M·T는 구역마다 100 단위(M300 · T300대)"


def _const(t: str):
    m = re.match(r"^K(\d+)$", t)
    return int(m.group(1)) if m else None


def used(ins, extra=()) -> set:
    """이미 쓰는(또는 묶음 명령이 건드리는) 장치 {(종류, 번호)} — 여기에는 새 번호를 주지 않는다. 1000개 넘게 지우는 초기화(FMOV K0 D0 K4200)는 세지 않는다."""
    out = {d for d in map(split, extra) if d}
    for i in ins:
        if str(i).startswith("NOTE"):
            continue
        ops = [o.text.upper() for o in i.operands]
        for t in ops:
            d = split(t)
            if not d:
                continue
            k, n = d
            span = 2 if _WIDE.match(i.op) and k == "D" else 1
            m = re.match(r"^K(\d)[MXYLB]", t)
            if m:
                span = 4 * int(m.group(1))
            if "Z" in t:
                span = 64
            out.update((k, n + j) for j in range(span))
        if i.op.rstrip("P") in ("FMOV", "BMOV", "BKRST") and ops and (c := _const(ops[-1])) and c < 1000:
            for t in ops[:-1]:
                d = split(t)
                if d:
                    out.update((d[0], d[1] + j) for j in range(c))
    return out


def free(ins, kind: str, near: int, n: int = 1, extra=(), taken: set | None = None) -> list[int]:
    """near의 100 단위 안(모자라면 다음 100 단위들)에서 이어진 빈 번호 n개 — 10의 배수에서 시작하는 것 먼저"""
    u = used(ins, extra) if taken is None else taken
    lo0 = near // 100 * 100
    top = min(LIMIT[kind], 10 ** 6)
    for lo in [x for x in (lo0, *range(lo0 + 100, top, 100), *range(0, lo0, 100)) if x < top]:
        for step in (10, 1):
            for s in range(lo + (step if lo == 0 else 0), lo + 101 - n, step):
                if all((kind, s + j) not in u for j in range(n)):
                    return list(range(s, s + n))
    return []


def check_new(old, new, names: dict | None = None, extra=()) -> list[str]:
    """고친 래더에 새로 생긴 '사람이 안 쓸 큰 번호' → 안내 글들(쓸 만한 빈 번호까지). 원래 있던 것은 세지 않는다."""
    def devs(ins):
        return {f"{d[0]}{d[1]}" for i in ins if not str(i).startswith("NOTE") for o in i.operands if (d := split(o.text))}
    was, out = devs(old), []
    for d in sorted(devs(new) - was):
        if odd(d):
            k = split(d)[0]
            near = next((x[1] for i in new if any(split(o.text) == split(d) for o in i.operands) for o in i.operands
                         if (x := split(o.text)) and x[1] < LIMIT[x[0]]), 100)
            spot = free(new, k, near, 1, extra)
            out.append(f"{d}는 너무 큰 번호다 — 그 구역의 번호대에서 빈 {k}{spot[0] if spot else '…'}을(를) 쓸 것")
    return out


def _wide_or_block(ins) -> set:
    """옮기면 안 되는 것: 32비트·묶음·색인·자리 지정으로 쓰이는 큰 번호(이웃 번호까지 같이 움직인다)"""
    out = set()
    for i in ins:
        if str(i).startswith("NOTE"):
            continue
        blk = i.op.rstrip("P") in ("FMOV", "BMOV", "BKRST", "FIFW", "FIFR") or bool(_WIDE.match(i.op))
        for o in i.operands:
            t = o.text.upper()
            d = split(t)
            if d and (blk or "Z" in t or re.match(r"^K\d[MXYLB]", t)):
                out.add(f"{d[0]}{d[1]}")
    return out


def plan(ins, names: dict | None = None, extra=()) -> dict:
    names = names or {}
    fixed = _wide_or_block(ins) | {str(e).upper() for e in extra}
    order, skipped, hint = [], [], {}
    for i in ins:
        if str(i).startswith("NOTE"):
            continue
        ds = [d for d in (split(o.text) for o in i.operands) if d]
        for k, n in ds:
            dev = f"{k}{n}"
            if n >= LIMIT[k] and dev not in order and dev not in skipped:
                (skipped if dev in fixed else order).append(dev)
    last = 0                                                 # 이름이 없으면: 바로 앞에 나온 보통 번호의 100 단위
    for i in ins:
        for k, n in [d for d in (split(o.text) for o in i.operands) if d]:
            if n < LIMIT[k] and k in "DM":
                last = n
            elif n >= LIMIT[k]:
                hint.setdefault(f"{k}{n}", last)
    taken, groups = used(ins, extra), {}
    for dev in order:
        nm = str(names.get(dev) or "")
        g = nm.rsplit(".", 1)[0] if "." in nm else nm
        z = re.search(r"zone\s*(\d+)", g, re.I)
        groups.setdefault((g or f"~{hint.get(dev, 0) // 100}", int(z.group(1)) * 100 if z else hint.get(dev, 0)), []).append(dev)
    ren, out_names, shown = {}, {}, []
    for (g, near), devs in groups.items():
        for k in "DMTC":
            mine = [d for d in devs if d[0] == k]
            if not mine:
                continue
            spot = free(ins, k, near, len(mine), taken=taken)
            if not spot:
                skipped += mine
                continue
            for d, n in zip(mine, spot):
                ren[d] = f"{k}{n}"
                taken.add((k, n))
                nm = str(names.get(d) or "")
                if nm:
                    z = re.match(r"zone(\d+)\s*\|\s*(.+)\.(\w+)$", nm)
                    out_names[ren[d]] = f"Z{z.group(1)} {z.group(2)} {z.group(3)}" if z else nm
        shown.append({"group": g, "devices": {d: ren[d] for d in devs if d in ren}})
    rs = resets(ins)
    cleared = [v for o, v in ren.items() if (d := split(v)) and any(k == d[0] and a <= d[1] <= b for k, a, b in rs["ranges"])
               and not any(k == split(o)[0] and a <= split(o)[1] <= b for k, a, b in rs["ranges"])]
    return {"ren": ren, "names": out_names, "groups": shown, "skipped": skipped, "cleared": cleared, "resets": sorted(rs["triggers"])}


def rename(text: str, ren: dict) -> str:
    """명령 목록 글의 피연산자만(명령 이름 · 설명문은 그대로)"""
    out = []
    for line in str(text or "").splitlines():
        s = line.strip()
        head, sep, rest = s.partition(" ")
        if not sep or s.upper().startswith("NOTE") or s.startswith((";", "#")):
            out.append(line)
            continue
        out.append(head + " " + _TOK.sub(lambda m: m.group(1) + ren.get(m.group(2) + m.group(3), m.group(2) + m.group(3)), rest))
    return "\n".join(out)


def shift(ranges) -> dict:
    """[[처음, 끝, 더할 값]…] (D 레지스터) → {옛 장치: 새 장치}"""
    return {f"D{n}": f"D{n + int(o)}" for lo, hi, o in ranges for n in range(int(lo), int(hi) + 1)}


def rename_any(x, ren: dict):
    """JSON 덩이(매핑 · HMI 화면)의 글 · 열쇠에 든 장치를 한꺼번에 — 낱말째로만"""
    if isinstance(x, dict):
        return {rename_any(k, ren): rename_any(v, ren) for k, v in x.items()}
    if isinstance(x, list):
        return [rename_any(v, ren) for v in x]
    if isinstance(x, str):
        return re.sub(r"(?<![A-Za-z0-9_])D\d+(?![0-9A-Za-z])", lambda m: ren.get(m.group(0), m.group(0)), x)
    return x


def resets(ins) -> dict:
    """큰 초기화(FMOV/BMOV로 1000개 넘게 지움) → {ranges[(D, 처음, 끝)], triggers{그것을 켜는 입력}} — 옮긴 장치가 그 범위에 들면 초기화할 때 같이 지워진다"""
    ranges, trig, cond = [], set(), []
    out_of: dict = {}
    for i in ins:
        if str(i).startswith("NOTE"):
            continue
        if re.match(r"^LD", i.op):
            cond = []
        ops = [o.text.upper() for o in i.operands]
        if re.match(r"^(LD|AND|OR|ANI|ORI)", i.op):
            cond += [t for t in ops if not t.startswith("K")]
        elif i.op == "OUT" and ops:
            out_of.setdefault(ops[0], []).extend(cond)
        elif i.op.rstrip("P") == "FMOV" and len(ops) == 3 and (c := _const(ops[2])) and c >= 1000 and (d := split(ops[1])):
            ranges.append((d[0], d[1], d[1] + c - 1))
            trig |= set(cond)
    for t in list(trig):
        trig |= set(out_of.get(t, []))
    return {"ranges": ranges, "triggers": trig}


def same(ins, ren: dict, scans: int = 1500, seed: int = 7, hold=(), still=(), text: str | None = None, words=(0, 1, 2, 5, 60, 550, 1000)) -> tuple[bool, str]:
    """번호를 바꾼 래더가 같은 입력에서 같은 값을 내는가(바꾼 장치끼리 견줌). hold = 늘 켜 둘 비트(운전 유지 같은) · still = 흔들지 않을 입력(resets)"""
    from gxw_ladder.ilcsv import parse_il_text
    from gxw_ladder.plc import PLC
    a = "\n".join(str(i) for i in ins)
    ia, ib = parse_il_text(a), parse_il_text(rename(a, ren) if text is None else text)
    pa, pb = PLC(ia), PLC(ib)
    xs = sorted({o.text for i in ia for o in i.operands if re.match(r"^X[0-9A-F]+$", o.text)} - set(hold) - set(still))
    # 프로그램이 쓰지 않는 M·D(HMI·SCADA가 쓰는 명령) — 이것도 입력처럼 흔든다
    wrote = {o.text for i in ia for o in i.operands[-1:] if not re.match(r"^(LD|AND|OR|ANI|ORI)", i.op)} | {o.text for i in ia if i.op == "OUT" for o in i.operands[:1]}
    free_m = sorted({o.text for i in ia for o in i.operands if re.match(r"^M\d+$", o.text)} - wrote - set(ren))
    free_d = sorted({o.text for i in ia for o in i.operands if re.match(r"^D\d+$", o.text)} - wrote - set(ren))
    free_m, free_d = [m for m in free_m if m not in still], [d for d in free_d if d not in still]
    rnd = random.Random(seed)
    new = {k for v in ren.values() for k in (v, *(v[0] + c + v[1:] for c in ("NS" if v[0] in "TC" else "")))}

    def to(k):                                               # 타이머·카운터의 현재값·접점(TN2030 · TS2030)도 같이
        if len(k) > 2 and k[0] in "TC" and k[1] in "NS":
            v = ren.get(k[0] + k[2:])
            return v[0] + k[1] + v[1:] if v else k
        return ren.get(k, k)
    # 단계 레지스터를 비교 상수 가운데 하나로 밀어 넣어 FB 안쪽 · 드문 단계까지 돌게 한다(입력만 흔들면 첫 단계를 못 벗어나 견준 것이 없다)
    steps = sorted({(o[k].text, int(o[1 - k].text[1:])) for i in ia if re.search(r"=$", i.op) and len(o := i.operands) == 2 for k in (0, 1)
                    if re.match(r"^D\d+$", o[k].text) and re.match(r"^K\d+$", o[1 - k].text)})
    steps = [x for x in steps if x[0] not in still]
    seen: set = set()
    for n in range(scans):
        for x in xs:
            if rnd.random() < 0.06:
                pa.bits[x] = pb.bits[x] = not pa.bits.get(x, False)
        for x in free_m:
            if rnd.random() < 0.02:
                pa.bits[x] = pb.bits[x] = not pa.bits.get(x, False)
        for d in free_d:
            if rnd.random() < 0.02:
                pa.words[d] = pb.words[ren.get(d, d)] = rnd.choice(words)
        for h in hold:
            pa.bits[h] = pb.bits[h] = True
        if steps and rnd.random() < 0.3:
            d, v = rnd.choice(steps)
            pa.words[d], pb.words[ren.get(d, d)] = v, v
        st = rnd.random()
        pa.rng, pb.rng = random.Random(st), random.Random(st)   # 래더의 RND 명령이 두 판에서 같은 값을(전역 난수는 앱의 다른 스레드도 쓴다)
        pa.scan(50.0)
        pb.scan(50.0)
        for da, db in ((pa.bits, pb.bits), (pa.words, pb.words)):
            for k in da:
                if k.startswith(("SM", "SD")) or (k in new and k not in ren):
                    continue
                va, vb = da.get(k) or 0, db.get(to(k)) or 0
                if va and k in ren or va and to(k) != k:
                    seen.add(k)
                if va != vb:
                    return False, f"스캔 {n}: {k}{' → ' + ren[k] if k in ren else ''} 원래 {va} · 바꾼 뒤 {vb}"
    return True, f"바꾼 {len(ren)}개 가운데 {len({k[0] + k[2:] if k[1] in 'NS' else k for k in seen})}개가 실제로 움직이는 것까지 견줌"
