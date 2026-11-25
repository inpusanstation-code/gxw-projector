"""스태커 크레인(창고) 칸 번호 · 칸 표 (사용자: "stacker(warehouse)는 기본적으로 적재 slot마다 번호가 부여되는 것을 기본으로 해서,
AI가 적재·출하를 좀 더 수월하게 하고, 유저도 조건 부여를 좀 더 수월하고 자세하게").

Factory IO 설명서(Stations — Stacker Crane and Rack): Target Position = 칸 1~54, 0 = 그 자리에 멈춤, 54보다 크면 쉬는 자리(55).
랙은 한 칸 깊이(single-deep), 양쪽에서 넣을 수 있다. **칸 번호가 실제로 어느 자리인지(가로 먼저/세로 먼저)는 설명서에 없다** —
기본 = 9열 × 6단, 1 = 입고 쪽 첫 열 맨 아래, 가로(같은 단) 먼저(Twin-Cell에서 1번 칸·차례로 채워지는 것을 본 것에 맞춤). 장면마다 cols·rows·order로 바꾼다.

설계(spec)의 stackers[{name, target(Target Position 레지스터 D…), cols, rows, order 'row'|'col',
    zones[{name, slots '1-27', when(조건 — 없으면 기본 구역)}](넣을 칸 고르기: 위에서부터 조건이 맞고 빈 칸이 있는 구역의 가장 낮은 빈 칸),
    store{line(줄 번호 — 0 = 본 흐름, n = lines[n-1]), lock(칸을 정하는 단계), put(놓은 뒤 — 이 단계에 들어서면 칸을 '참'으로), code(넣을 값) | code_from(레지스터 — RFID 번호 등)},
    retrieve{line, lock, take(들어 올린 뒤 — 칸을 비움), order 'oldest'|'first'|'last', match{op, value}(칸에 적힌 값으로 고르기 — 개수가 아님), min_count(찬 칸이 N개 이상일 때만 꺼냄)}}]
PLC 안의 표(크레인 s마다 base = D1000 + 200·s):
  base+1 … base+54 = 칸마다 넣은 값(0 = 빔) · base+101 … base+154 = 넣은 차례(오래된 것 먼저 꺼내기)
  base+60 = 넣을 칸(매 스캔 고름, 0 = 가득) · base+61 = 넣는 중인 칸(잠금) · base+62 = 꺼낼 칸(0 = 없음) · base+63 = 꺼내는 중인 칸 · base+64 = 찬 칸 수 · base+65 = 넣은 차례 세기
  base+70+z = 구역 z의 가장 낮은 빈 칸 · base+66 = 꺼낼 칸 고를 때 쓰는 가장 작은 차례
줄의 단계는 sets[{dev: target, from: base+61(또는 63)}]로 크레인을 그 칸에 보낸다. 래더는 색인(Z) 없이 칸마다 비교 회로를 펼친다(시뮬레이터 · .gxw · pymodbus 코드가 모두 읽게).
"""
from __future__ import annotations

D_BASE, STRIDE, STACKER_MAX, ZONE_MAX, CELLS = 1000, 200, 4, 8, 54
REST = 55


def regs(s: int) -> dict:
    b = D_BASE + STRIDE * s
    return {"base": b, "occ": lambda n: f"D{b + n}", "stamp": lambda n: f"D{b + 100 + n}", "store": f"D{b + 60}", "store_lock": f"D{b + 61}",
            "pick": f"D{b + 62}", "pick_lock": f"D{b + 63}", "count": f"D{b + 64}", "seq": f"D{b + 65}", "minseq": f"D{b + 66}", "zone": lambda z: f"D{b + 70 + z}"}


def internal() -> set[str]:
    """설계의 조건(cmp)·sets.from이 쓸 수 있는 칸 표 레지스터"""
    return {f"D{n}" for n in range(D_BASE, D_BASE + STRIDE * STACKER_MAX)}


def parse_slots(text, cells: int = CELLS) -> list[int]:
    """'1-9, 12, 20~27' → [1..9, 12, 20..27] (칸 범위 밖은 버린다)"""
    out = []
    for part in str(text or "").replace("~", "-").replace("–", "-").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            try:
                lo, hi = sorted((int(a), int(b)))
            except ValueError:
                continue
            out += range(lo, hi + 1)
        else:
            try:
                out.append(int(part))
            except ValueError:
                continue
    seen, res = set(), []
    for n in out:
        if 1 <= n <= cells and n not in seen:
            seen.add(n)
            res.append(n)
    return res


def slots_text(ns: list[int]) -> str:
    ns, out = sorted(set(ns)), []
    i = 0
    while i < len(ns):
        j = i
        while j + 1 < len(ns) and ns[j + 1] == ns[j] + 1:
            j += 1
        out.append(f"{ns[i]}-{ns[j]}" if j > i else str(ns[i]))
        i = j + 1
    return ", ".join(out)


def cell_pos(n: int, cols: int = 9, rows: int = 6, order: str = "row") -> tuple[int, int]:
    """칸 번호 → (열 1…, 단 1… — 1 = 맨 아래). 기본은 가로(같은 단) 먼저."""
    k = n - 1
    return ((k % cols) + 1, (k // cols) + 1) if order != "col" else ((k // rows) + 1, (k % rows) + 1)


def cranes(layout: dict) -> list[dict]:
    """배치의 스태커 크레인 → [{part, name, target, left, right, lift, moving_x, moving_z, at_left, at_middle, at_right}] — 태그의 원래 뜻(role)으로, 없으면 이름으로"""
    out = []
    keys = {"target": ("targetposition", "target position"), "left": ("forkstoleft", "forks left", "(left)"), "right": ("forkstoright", "forks right", "(right)"),
            "lift": ("lift",), "moving_x": ("movingx", "moving x", "moving-x"), "moving_z": ("movingz", "moving z", "moving-z"),
            "at_left": ("atleft", "at left", "left limit"), "at_middle": ("atmiddle", "at middle", "middle limit"), "at_right": ("atright", "at right", "right limit")}
    for p in layout.get("parts") or []:
        if not str(p.get("prefab", "")).startswith("StackerCrane"):
            continue
        nm0 = str((p.get("tags") or [{}])[0].get("name") or "")
        # 태그 이름이 "설비 | 신호" 꼴이면 그 설비 이름, 아니면(기본 장면: "Target Position"처럼 신호 이름뿐) '스태커 크레인 N'
        c = {"part": p["i"], "name": nm0.split(" | ")[0] if " | " in nm0 else (p.get("group") or f"스태커 크레인 {sum(1 for x in out) + 1}")}
        for t in p.get("tags") or []:
            role = str(t.get("role") or "").lower().replace(" ", "")
            nm = str(t.get("name") or "").split(" | ")[-1].lower()
            for k, words in keys.items():
                if k in c:
                    continue
                if any(w.replace(" ", "") == role for w in words) or any(nm == w or nm.endswith(w) for w in words):
                    c[k] = t.get("device") or ""
                    break
        out.append(c)
    return out


def guess_hooks(norm: dict, target: str) -> dict:
    """설계에서 그 크레인(target)을 움직이는 줄을 찾아 넣기·꺼내기 자리를 어림 — 넣기 = 쉬는 자리(55)에서 받은 뒤 칸으로 가는 줄, 꺼내기 = 먼저 칸으로 가는 줄.
    lock = 처음 칸으로 가는 단계, put/take = 그 뒤 처음으로 다시 55(또는 값 없음)가 되는 단계."""
    out = {}
    for q, sq in enumerate([norm] + list(norm.get("lines") or [])):
        vals = []
        for k, st in enumerate(sq.get("steps") or [], 1):
            v = next((x for x in st.get("sets") or [] if x["dev"] == target), None)
            vals.append(None if v is None else ("slot" if (v.get("from") or v.get("add_done") or 0 < int(v.get("value") or 0) <= CELLS) else int(v.get("value") or 0)))
        if "slot" not in vals:
            continue
        lock = vals.index("slot") + 1
        after = next((k for k in range(lock, len(vals)) if vals[k] != "slot"), None)
        end = (after + 1) if after is not None else len(vals)
        kind = "store" if REST in vals[:lock - 1] else "retrieve"
        if kind not in out:
            out[kind] = {"line": q, "lock": lock, ("put" if kind == "store" else "take"): end, "name": sq.get("name") or ("본 흐름" if q == 0 else f"병렬 줄 {q}")}
    return out


def normalize(lst, dv: dict, n_seqs: int, cond) -> list[dict]:
    """설계의 stackers를 검사해 정리 — cond = flowgen._cond(조건 검사), n_seqs = 줄 수(본 흐름 포함)"""
    from flowgen import SpecError
    out = []
    for s, st in enumerate((lst or [])[:STACKER_MAX]):
        if not isinstance(st, dict):
            continue
        where = f"창고 {s + 1}"
        tgt = str(st.get("target") or "").upper()
        if tgt not in dv["holding_registers"]:
            raise SpecError(f"{where}: 크레인의 Target Position '{tgt or '없음'}'는 이 장면의 아날로그 출력이 아닙니다")
        cols, rows = max(1, min(30, int(st.get("cols") or 9))), max(1, min(20, int(st.get("rows") or 6)))
        cells = min(CELLS, cols * rows)
        zones = []
        for z, zn in enumerate((st.get("zones") or [])[:ZONE_MAX]):
            sl = parse_slots(zn.get("slots"), cells)
            if not sl:
                raise SpecError(f"{where} 구역 {z + 1}: 칸 번호를 적으세요(예: 1-27)")
            w = cond(zn.get("when"), dv, f"{where} 구역 {z + 1} 조건", False) if zn.get("when") else None
            zones.append({"name": str(zn.get("name") or f"구역 {z + 1}")[:40], "slots": sl, **({"when": w} if w else {})})
        if not zones:
            zones = [{"name": "전체", "slots": list(range(1, cells + 1))}]

        def hook(h, keys, label):
            if not isinstance(h, dict) or h.get("line") in (None, ""):
                return None
            q = int(h["line"])
            if not 0 <= q < n_seqs:
                raise SpecError(f"{where} {label}: 줄 {q}이 없습니다")
            r = {"line": q}
            for k in keys:
                try:
                    r[k] = int(h.get(k))
                except (TypeError, ValueError):
                    raise SpecError(f"{where} {label}: '{k}' 단계 번호를 적으세요") from None
                if r[k] < 1:
                    raise SpecError(f"{where} {label}: 단계 번호는 1부터")
            return r
        store = hook(st.get("store"), ("lock", "put"), "넣기")
        if store:
            cf = str((st.get("store") or {}).get("code_from") or "").upper()
            if cf and cf not in dv["input_registers"] and cf not in internal():
                raise SpecError(f"{where} 넣기: 넣을 값을 가져올 레지스터 '{cf}'가 이 장면에 없습니다")
            store["code_from"] = cf
            store["code"] = max(1, min(32767, int((st.get("store") or {}).get("code") or 1)))
        ret = hook(st.get("retrieve"), ("lock", "take"), "꺼내기")
        if ret:
            r0 = st.get("retrieve") or {}
            ret["order"] = r0.get("order") if r0.get("order") in ("oldest", "first", "last") else "oldest"
            m = r0.get("match")
            if isinstance(m, dict) and m.get("op") in ("=", "<>", ">", ">=", "<", "<=") and str(m.get("value", "")).lstrip("-").isdigit():
                ret["match"] = {"op": m["op"], "value": int(m["value"])}
            mc = str(r0.get("min_count") or "").strip()
            if mc.isdigit() and int(mc) > 1:
                ret["min_count"] = min(int(mc), cells)          # 찬 칸이 이만큼 되기 전에는 꺼낼 칸 = 0(꺼내기 줄이 시작하지 않음)
        out.append({"name": str(st.get("name") or f"창고 {s + 1}")[:40], "target": tgt, "cols": cols, "rows": rows, "cells": cells,
                    "order": "col" if st.get("order") == "col" else "row", "zones": zones, "store": store, "retrieve": ret})
    return out


def build_il(stackers: list[dict], seq_step, cond_il, m_run: str, m_off: str) -> tuple[list[str], dict]:
    """칸 표 래더 — seq_step(q) = 그 줄의 단계 레지스터, cond_il(조건) = 직렬 접점 글(flowgen._cond_il). → (명령 줄들, 장치 이름)"""
    L, names = [], {}
    always = [f"LD {m_off}", f"ORI {m_off}"]
    for s, st in enumerate(stackers):
        R, tag = regs(s), f"창고{s + 1} "
        names.update({R["store"]: f"{st['name']} 넣을 칸", R["store_lock"]: f"{st['name']} 넣는 중인 칸", R["pick"]: f"{st['name']} 꺼낼 칸",
                      R["pick_lock"]: f"{st['name']} 꺼내는 중인 칸", R["count"]: f"{st['name']} 찬 칸 수", R["seq"]: f"{st['name']} 넣은 차례 세기"})
        for n in range(1, st["cells"] + 1):
            c, r = cell_pos(n, st["cols"], st["rows"], st["order"])
            names[R["occ"](n)] = f"{st['name']} {n}번 칸({c}열 {r}단) 넣은 값"
        # ① 구역마다 가장 낮은 빈 칸 → ② 위에서부터 조건이 맞고 빈 칸이 있는 구역의 것 = 넣을 칸
        L.append(f'NOTE "{tag}{st["name"]}: 구역마다 빈 칸 찾기"')
        for z, zn in enumerate(st["zones"]):
            L += always + [f"MOV K0 {R['zone'](z)}"]
            for n in reversed(zn["slots"]):
                L += [f"LD= {R['occ'](n)} K0", f"MOV K{n} {R['zone'](z)}"]
        L.append(f'NOTE "{tag}넣을 칸 고르기(위 구역이 이긴다)"')
        L += always + [f"MOV K0 {R['store']}"]
        for z in reversed(range(len(st["zones"]))):
            zn = st["zones"][z]
            L += [f"LD {m_run}"] + ([cond_il(zn["when"])] if zn.get("when") else []) + [f"AND<> {R['zone'](z)} K0", f"MOV {R['zone'](z)} {R['store']}"]
        # ③ 꺼낼 칸: 찬 칸 가운데(넣은 값 조건) 오래된 것 / 번호 작은 것 / 큰 것
        ret = st.get("retrieve") or {"order": "oldest"}
        L.append(f'NOTE "{tag}꺼낼 칸 고르기({ {"oldest": "오래된 것", "first": "번호 작은 것", "last": "번호 큰 것"}[ret.get("order", "oldest")] })"')
        L += always + [f"MOV K0 {R['pick']}", f"MOV K32767 {R['minseq']}"]
        order = ret.get("order", "oldest")
        rng = range(st["cells"], 0, -1) if order == "first" else range(1, st["cells"] + 1)
        m = ret.get("match")
        for n in rng:
            body = [f"LD<> {R['occ'](n)} K0"] + ([f"AND{m['op']} {R['occ'](n)} K{m['value']}"] if m else [])
            if order == "oldest":
                L += body + [f"AND< {R['stamp'](n)} {R['minseq']}", f"MOV {R['stamp'](n)} {R['minseq']}", f"MOV K{n} {R['pick']}"]
            else:
                L += body + [f"MOV K{n} {R['pick']}"]
        if ret.get("min_count"):
            L.append(f'NOTE "{tag}꺼내기: 찬 칸이 {ret["min_count"]}개 이상일 때만"')
            L += [f"LD< {R['count']} K{ret['min_count']}", f"MOV K0 {R['pick']}"]
        # ④ 넣기: lock 단계에 들어서면 넣을 칸을 잠그고, put 단계에 들어서면 그 칸에 값을 적고 잠금을 푼다
        sto = st.get("store")
        if sto:
            sd = seq_step(sto["line"])
            L.append(f'NOTE "{tag}넣기: {sto["lock"]}단계에서 칸 잠그기"')
            L += [f"LD= {sd} K{sto['lock']}", f"AND= {R['store_lock']} K0", f"MOV {R['store']} {R['store_lock']}"]
            L.append(f'NOTE "{tag}넣기: {sto["put"]}단계에서 칸에 적기"')
            L += [f"LD= {sd} K{sto['put']}", f"AND<> {R['store_lock']} K0", "INC " + R["seq"], "INC " + R["count"]]
            val = sto["code_from"] or f"K{sto['code']}"
            for n in range(1, st["cells"] + 1):
                L += [f"LD= {sd} K{sto['put']}", f"AND= {R['store_lock']} K{n}", f"MOV {val} {R['occ'](n)}", f"MOV {R['seq']} {R['stamp'](n)}"]
            L += [f"LD= {sd} K{sto['put']}", f"MOV K0 {R['store_lock']}"]
        rt = st.get("retrieve")
        if rt:
            sd = seq_step(rt["line"])
            L.append(f'NOTE "{tag}꺼내기: {rt["lock"]}단계에서 칸 잠그기"')
            L += [f"LD= {sd} K{rt['lock']}", f"AND= {R['pick_lock']} K0", f"MOV {R['pick']} {R['pick_lock']}"]
            L.append(f'NOTE "{tag}꺼내기: {rt["take"]}단계에서 칸 비우기"')
            L += [f"LD= {sd} K{rt['take']}", f"AND<> {R['pick_lock']} K0", f"AND> {R['count']} K0", "DEC " + R["count"]]
            for n in range(1, st["cells"] + 1):
                L += [f"LD= {sd} K{rt['take']}", f"AND= {R['pick_lock']} K{n}", f"MOV K0 {R['occ'](n)}", f"MOV K0 {R['stamp'](n)}"]
            L += [f"LD= {sd} K{rt['take']}", f"MOV K0 {R['pick_lock']}"]
    return L, names


def text(stackers: list[dict], names: dict) -> list[str]:
    """설계 글(AI에게)"""
    out = []
    nm = lambda d: f"{d}({names.get(d, '')})"  # noqa: E731
    for s, st in enumerate(stackers):
        R = regs(s)
        out.append(f"창고 {s + 1} [{st['name']}] — Target Position {nm(st['target'])} · 칸 {st['cells']}개({st['cols']}열 × {st['rows']}단, {'가로' if st['order'] == 'row' else '세로'} 먼저) · "
                   f"칸 표 {R['occ'](1)}~{R['occ'](st['cells'])}(0 = 빔) · 넣을 칸 {R['store']} · 꺼낼 칸 {R['pick']} · 찬 칸 수 {R['count']}")
        for z, zn in enumerate(st["zones"]):
            out.append(f"    구역 {z + 1} {zn['name']}: 칸 {slots_text(zn['slots'])}" + (" (조건이 맞을 때)" if zn.get("when") else " (기본)"))
        if st.get("store"):
            h = st["store"]
            out.append(f"    넣기: 줄 {h['line']}의 {h['lock']}단계에서 칸을 잠그고({R['store_lock']}) {h['put']}단계에서 그 칸에 {h['code_from'] or h['code']}을(를) 적는다 — 크레인을 칸으로 보내는 단계는 sets from {R['store_lock']}")
        if st.get("retrieve"):
            h = st["retrieve"]
            out.append(f"    꺼내기: 줄 {h['line']}의 {h['lock']}단계에서 칸을 잠그고({R['pick_lock']}) {h['take']}단계에서 비운다 — {h['order']}"
                       + (f", 칸에 적힌 값(RFID 번호 등) {h['match']['op']} {h['match']['value']}인 칸만" if h.get("match") else "")
                       + (f", 찬 칸이 {h['min_count']}개 이상일 때만(그 전엔 {R['pick']} = 0)" if h.get("min_count") else "") + f" — sets from {R['pick_lock']}")
    return out
