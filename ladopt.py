"""래더 최적화 — 최종 저장할 때만 쓰는, 동작이 같은 더 짧은 래더.

사용자: "지금 짜놓은 래더가 사람이 짠다고 치면 훨씬 더 간소하게 짤 수 있다고 하던데" → "지금처럼 하고 최종 저장할 때만 래더 최적화를 … 기존에 하던 건 그대로 두고,
최적화 옵션만 줘서. 최적화 버전만 따로 돌려 볼 수 있도록" · "지금이나 최적화 버전에나 회로 설명문이나 주석은 꼭 필요함".
앱이 일하는 래더(설계에서 규칙으로 만든 것 — 모양이 일정해 AI·설비 설정이 고친다)는 그대로 두고, 그 명령 목록을 받아 **같은 동작**의 짧은 목록을 낸다.
회로 설명문은 남긴다(합친 회로는 설명문도 합친다). 장치 주석은 건드리지 않는다.

하는 일(회로 = 설명문 하나 + 그 아래 명령들):
  R1 늘 켜짐: `LD M999 / ORI M999` → `LD SM400`(Q 시리즈의 늘 ON 특수 릴레이 — sm400=False면 안 한다: .gxw로 못 쓰는 본 파일일 때)
  R2 조건이 같은 이웃 회로 합치기: 조건 한 번 + 출력 여럿(앞 회로의 출력이 그 조건의 장치를 건드리면 합치지 않는다)
  R3 줄마다 있는 '정지하면 처음 단계로'(`LDI M0 / MOV K0 D2xx`)·'단계 복사'(`늘 / MOV D2xx D2xy`)를 처음 것 하나로 모으기
     (그 사이의 다른 회로가 그 레지스터를 쓰거나 — 복사는 읽기만 해도 — 건드리면 모으지 않는다)
  R5 군더더기 '운전 중(M0)' 빼기: 단계 레지스터는 정지하면 0이 되므로(리셋 회로가 앞에 있다) `LD M0 / AND= D2xx Kk`(k ≥ 1)의 `LD M0`와,
     단계 1 이상만 모은 출력 회로 끝의 `AND M0`는 없어도 같다 → 뺀다(0단계·연속 투입(M998)이 섞인 회로는 그대로)
  R4 출력 회로의 단계 나열 `LD= D K1 / OR= D K2 / OR= D K3` → 범위 `LD>= D K1 / AND<= D K3`(이어진 단계 셋 이상)
같은 동작인지는 `same(a, b)`로 본다: 두 래더를 같은 무작위 입력으로 시뮬레이터에서 돌려 스캔마다 모든 비트·워드가 같은지(SM·SD와 M999는 뺀다).
`optimize`가 낸 것이 다르면 `safe`가 규칙을 하나씩 빼 가며 같은 것만 남긴다 — 다른 사람이 손으로 고친 래더가 섞여 있어도 틀린 래더를 내지 않게.
"""
from __future__ import annotations

import random
import re

CONTACT = re.compile(r"^(LD|LDI|LDP|LDF|AND|ANI|ANDP|ANDF|OR|ORI|ORP|ORF|ANB|ORB|(LD|AND|OR)D?(=|<>|<=|>=|<|>))$")
NOTE_MAX = 60                     # 설명문 한 줄(바이트가 아니라 글자 수 — GX Works2의 한 줄은 64자까지)
ALWAYS = ["LD M999", "ORI M999"]
RULES = ("sm400", "m0", "hoist", "merge", "range")


def _rungs(lines: list[str]) -> list[dict]:
    """[{note, body[줄]}] — 설명문이 없는 앞머리 명령은 note None인 덩이로"""
    out, cur = [], {"note": None, "body": []}
    for ln in lines:
        ln = ln.strip()
        if not ln:
            continue
        if ln.startswith("NOTE "):
            if cur["note"] is not None or cur["body"]:
                out.append(cur)
            cur = {"note": ln, "body": []}
        else:
            cur["body"].append(ln)
    if cur["note"] is not None or cur["body"]:
        out.append(cur)
    return out


def _split(body: list[str]):
    """(조건 줄들, 출력 줄들) — 접점 뒤에 출력만 이어지는 단순한 회로가 아니면 None"""
    k = next((i for i, ln in enumerate(body) if not CONTACT.match(ln.split()[0])), len(body))
    cond, outs = body[:k], body[k:]
    if not cond or not outs or any(CONTACT.match(ln.split()[0]) for ln in outs) or any(ln.split()[0] in ("END", "MPS", "MRD", "MPP") or ln.split()[0].startswith(("P", "CJ", "CALL", "FOR", "NEXT", "MC")) for ln in outs):
        return None
    return cond, outs


def _devs(lines: list[str]) -> set[str]:
    return {t.split(".")[0] for ln in lines for t in ln.split()[1:] if not re.match(r"^[KHE]-?[0-9A-F.]+$", t) and not t.startswith('"')}


def _note_text(n: str | None) -> str:
    return n.split('"', 1)[1].rsplit('"', 1)[0] if n and '"' in n else ""


def _note_join(a: str | None, b: str | None, more: int = 0) -> str:
    ta, tb = _note_text(a), _note_text(b)
    t = ta if not tb or tb in ta else f"{ta} · {tb}"
    if len(t) > NOTE_MAX:
        t = (ta[:NOTE_MAX - 6] if len(ta) > NOTE_MAX - 6 else ta) + " 외"
    return f'NOTE "{t}"'


def optimize(lines: list[str], rules=RULES) -> list[str]:
    rungs = _rungs(lines)
    if "sm400" in rules:
        for r in rungs:
            if r["body"][:2] == ALWAYS:
                r["body"][:2] = ["LD SM400"]
    always = ["LD SM400"] if "sm400" in rules else ALWAYS

    if "hoist" in rules:                                    # R3: 줄마다의 리셋·복사를 처음 것으로
        for kind in ("reset", "copy"):
            first = None
            k = 0
            while k < len(rungs):
                r = rungs[k]
                b = r["body"]
                is_it = (kind == "reset" and len(b) == 2 and b[0] == "LDI M0" and re.match(r"^MOV K0 D\d+$", b[1])) or \
                        (kind == "copy" and b[:len(always)] == always and len(b) == len(always) + 1 and re.match(r"^MOV D\d+ D\d+$", b[-1]))
                if not is_it:
                    k += 1
                    continue
                if first is None:
                    first = k
                    k += 1
                    continue
                mov = b[-1].split()
                dst, src = mov[2], mov[1]
                between = [x for x in rungs[first + 1:k]]
                ok = True
                for x in between:
                    ds = _devs(x["body"])
                    if kind == "reset":                      # 사이의 회로가 그 단계 레지스터를 보더라도 운전 중(M0)일 때만 움직이는 회로면 괜찮다(리셋은 운전이 꺼졌을 때만 일어난다)
                        if dst in ds and not (x["body"][0] == "LD M0" or (x["body"][-1].startswith("MOV ") and x["body"][-1].split()[1] == dst)):
                            ok = False
                    else:                                    # 복사: 복사본을 아무도 안 보고, 원본을 아무도 안 써야
                        if dst in ds or any(not CONTACT.match(ln.split()[0]) and ln.split()[-1] == src for ln in x["body"]):
                            ok = False
                    if not ok:
                        break
                if not ok:
                    first = k                                # 여기서부터 새 묶음
                    k += 1
                    continue
                f = rungs[first]
                f["body"].append(b[-1])
                f["n"] = f.get("n", 1) + 1
                del rungs[k]
            for r in rungs:
                if r.get("n", 1) > 1:
                    r["note"] = f'NOTE "{("모든 줄: 정지하면 처음 단계로" if kind == "reset" else "모든 줄: 단계 복사 - 한 스캔에 한 단계만")} ({r["n"]}줄)"'
                    r.pop("n")

    if "m0" in rules:                                       # R5: 단계 ≥ 1을 보는 회로의 군더더기 M0
        reset_at, copy_of = {}, {}                           # 리셋 회로가 있는 단계 레지스터 → 그 회로의 자리 · 복사본 → 원본
        for k, r in enumerate(rungs):
            b = r["body"]
            if b and b[0] == "LDI M0":
                for ln in b[1:]:
                    m = re.match(r"^MOV K0 (D\d+)$", ln)
                    if m:
                        reset_at.setdefault(m.group(1), k)
            if b[:len(always)] == always:
                for ln in b[len(always):]:
                    m = re.match(r"^MOV (D\d+) (D\d+)$", ln)
                    if m and m.group(1) in reset_at:
                        copy_of[m.group(2)] = (m.group(1), k)
        def zero_when_off(d, k):                             # k번째 회로에서 볼 때: 운전이 꺼져 있으면 d는 반드시 0인가
            if d in reset_at:
                return reset_at[d] < k
            return d in copy_of and copy_of[d][1] < k and reset_at[copy_of[d][0]] < copy_of[d][1]
        step_cmp = re.compile(r"^(LD|AND|OR)(=|>=) (D\d+) K([1-9]\d*)$")
        for k, r in enumerate(rungs):
            b = r["body"]
            if len(b) >= 3 and b[0] == "LD M0":              # LD M0 / AND= D K(≥1) / … → LD= D K / …
                m = step_cmp.match(b[1])
                if m and m.group(1) == "AND" and m.group(2) == "=" and zero_when_off(m.group(3), k):
                    b[:2] = ["LD" + b[1][3:]]
                continue
            sp = _split(b)                                   # 출력 회로: 단계(≥1) 비교만 OR로 모은 뒤 AND M0
            if sp and len(sp[0]) >= 2 and sp[0][-1] == "AND M0":
                terms = sp[0][:-1]
                if all((m := step_cmp.match(ln)) and m.group(1) in ("LD", "OR") and m.group(2) == "=" and zero_when_off(m.group(3), k) for ln in terms) and terms[0].startswith("LD"):
                    r["body"] = terms + sp[1]

    if "merge" in rules:                                    # R2: 조건이 같은 이웃 회로
        out = []
        for r in rungs:
            p = out[-1] if out else None
            a, b = (_split(p["body"]) if p else None), _split(r["body"])
            if a and b and a[0] == b[0] and not (_devs(a[1]) & _devs(a[0])) and not any(ln.split()[0] in ("OUT", "OUTH") and re.match(r"^[TC]", ln.split()[1]) for ln in a[1] + b[1]):
                p["body"] = a[0] + a[1] + b[1]
                p["note"] = _note_join(p["note"], r["note"])
            else:
                out.append(r)
        rungs = out

    if "range" in rules:                                    # R4: 이어진 단계의 나열 → 범위
        for r in rungs:
            b = r["body"]
            m0 = re.match(r"^LD= (D\d+) K(\d+)$", b[0]) if b else None
            if not m0:
                continue
            k = 1
            while k < len(b) and re.match(r"^OR= D\d+ K\d+$", b[k]):
                k += 1
            if k < 3:
                continue
            terms: dict[str, list[int]] = {}
            for ln in b[:k]:
                _op, d, v = ln.split()
                terms.setdefault(d, []).append(int(v[1:]))
            ranges, singles = [], []
            for d, vs in terms.items():
                vs = sorted(set(vs))
                run = [vs[0]]
                for v in vs[1:] + [None]:
                    if v is not None and v == run[-1] + 1:
                        run.append(v)
                        continue
                    if len(run) >= 3:
                        ranges.append((d, run[0], run[-1]))
                    else:
                        singles += [(d, x) for x in run]
                    run = [v]
            if not ranges:
                continue
            new = []
            d, lo, hi = ranges[0]
            new += [f"LD>= {d} K{lo}", f"AND<= {d} K{hi}"]
            for d, lo, hi in ranges[1:]:
                new += [f"LD>= {d} K{lo}", f"AND<= {d} K{hi}", "ORB"]
            new += [f"OR= {d} K{v}" for d, v in singles]
            r["body"] = new + b[k:]

    out = []
    for r in rungs:
        if r["note"]:
            out.append(r["note"])
        out += r["body"]
    return out


# ---------------------------------------------------------------- 같은 동작인가
def same(a: list[str], b: list[str], scans: int = 1500, seed: int = 7, inputs: dict | None = None) -> tuple[bool, str]:
    """두 명령 목록을 같은 무작위 입력으로 돌려 스캔마다 모든 장치 값이 같은가 → (같은가, 다르면 어디서)
    inputs = {bits[입력 비트], words[입력 워드]} — 없으면 프로그램에 나오는 X와, 프로그램이 쓰지 않는 D를 입력으로 본다."""
    from gxw_ladder.ilcsv import parse_il_text
    from gxw_ladder.plc import PLC
    ia, ib = parse_il_text("\n".join(a)), parse_il_text("\n".join(b))
    pa, pb = PLC(ia), PLC(ib)
    if inputs is None:
        xs = sorted({o.text for i in ia for o in i.operands if re.match(r"^X[0-9A-F]+$", o.text)})
        written = {i.operands[-1].text.split(".")[0] for i in ia if i.operands and not CONTACT.match(i.op)}
        ds = sorted({o.text.split(".")[0] for i in ia for o in i.operands if re.match(r"^D\d+", o.text)} - written)
    else:
        xs, ds = list(inputs.get("bits") or []), list(inputs.get("words") or [])
    rnd = random.Random(seed)
    skip = lambda k: k.startswith(("SM", "SD")) or k == "M999"      # noqa: E731
    for n in range(scans):
        for x in xs:
            if rnd.random() < 0.06:
                v = not pa.bits.get(x, False)
                pa.bits[x] = pb.bits[x] = v
        for d in ds:
            if rnd.random() < 0.03:
                v = rnd.choice([0, 1, 2, 3, 4, 5, 6, 9, 60, 440, 445, 934, rnd.randrange(0, 9999)])
                pa.words[d] = pb.words[d] = v
        pa.scan(50.0)
        pb.scan(50.0)
        for k in set(pa.bits) | set(pb.bits):
            if not skip(k) and bool(pa.bits.get(k, False)) != bool(pb.bits.get(k, False)):
                return False, f"스캔 {n}: {k} 원래 {int(bool(pa.bits.get(k)))} · 최적화 {int(bool(pb.bits.get(k)))}"
        for k in set(pa.words) | set(pb.words):
            if not skip(k) and pa.words.get(k, 0) != pb.words.get(k, 0):
                return False, f"스캔 {n}: {k} 원래 {pa.words.get(k, 0)} · 최적화 {pb.words.get(k, 0)}"
    return True, ""


def safe(lines: list[str], sm400: bool = True, scans: int = 1500, inputs: dict | None = None) -> dict:
    """같은 동작이 확인된 가장 짧은 판 → {lines, rules(쓴 규칙), dropped{규칙: 뺀 이유}, checked(스캔 수)}"""
    rules = [r for r in RULES if sm400 or r != "sm400"]
    dropped = {}
    while True:
        out = optimize(lines, rules)
        ok, why = same(lines, out, scans, inputs=inputs)
        if ok or not rules:
            return {"lines": out if ok else list(lines), "rules": rules if ok else [], "dropped": dropped, "checked": scans, "ok": ok}
        bad = None                                           # 어느 규칙이 틀렸는지: 하나씩 빼 보고 처음 같아지는 것
        for r in reversed(rules):
            rest = [x for x in rules if x != r]
            if same(lines, optimize(lines, rest), min(scans, 600), inputs=inputs)[0]:
                bad = r
                break
        bad = bad or rules[-1]
        dropped[bad] = why
        rules = [x for x in rules if x != bad]
