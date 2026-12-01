"""공정 템플릿 — 잘 도는 줄에서 배우고, 사용자가 정한 개수만큼 다른 설비에 입히고, 고친 것을 다시 배워 키운다.

사용자: "재료 투여 > 가공 > 적재(입고) > 출고 … 템플릿과 사용되는 센서와 설비들을 미리 앱 내에서 구성해 놓고",
"절대적 warehouse 개수가 중요하기보다, 유저가 지정한 개수에 맞는 템플릿을 앱이 앱 내에서 학습할 수 있도록",
"같은 라인에서 입고와 출고가 동시에 일어나는 경우가 태반이니까 … 컨베이어 돌리는 방향이나 센서 추가 설정, 턴테이블 방향 등 별개의 설정 … 템플릿 형식을 만들고 발전시켜 나가는".

템플릿(data/templates/<id>.json):
  {id, name, kind, version, anchor{prefab}, equipment[{id 'E0', prefab, rel[앞, 옆](m — 기준 설비의 앞(Forward)·오른쪽 축으로), tags[{key, role, tail, idx}]}],
   lines[설계의 줄 그대로 — 장치는 '@E3:키', 같은 템플릿의 줄 레지스터는 '@L1:step|done', 창고 칸 표는 '@S:store_lock' …, 밖의 레지스터는 '@X:D580'],
   stacker{store{line(템플릿 줄 번호), lock, put, code…}, retrieve{…}, zones…} | None, shared[{a, b, equipment[…]}](같은 설비를 쓰는 줄 — 서로 쉬는 동안만 시작), history[], stats{applied}}
배우기(learn): 설계의 줄 몇 개 → 거기 쓰인 장치마다 설비(배치의 part)와 태그의 원래 뜻(role — 사용자가 이름을 바꿔도 남는다)으로 바꾼다.
  기준 설비(anchor) = 스태커 크레인이 있으면 그것, 없으면 가장 많이 쓰인 설비. 설비의 자리는 기준 설비의 앞·옆 축으로 잰다(돌려 놓인 공장에서도 같게).
  같은 설비(도크·턴테이블·크레인)를 쓰는 줄이 둘 이상이면 **공유 가드**를 넣는다: 각 줄은 다른 줄이 쉬는(0단계) 동안만 시작 — 한 줄에서 입고와 출고가 같이 일어나는 공장.
  컨베이어 방향(Into/From) · 턴테이블(Turn/Load/Unload)은 태그의 원래 뜻으로 남으므로 그대로 따라온다.
입히기(plan/apply): 사용자가 정한 개수(또는 고른 기준 설비들)마다 같은 종류의 설비를 찾아 → 템플릿의 설비를 기준 설비에서 같은 자리(좌우 뒤집힌 배치도 시험)에 있는 같은 종류의 설비에 묶고 →
  줄을 새로 붙이고(장치 · 줄 레지스터 · 창고 칸 표를 그 인스턴스의 것으로) → 창고면 칸 표 설정도. 못 묶은 설비(센서가 없음 등)는 예상 자리와 함께 알린다(추가할 곳).
키우기: 입힌 인스턴스는 설계의 ui.templates에 적어 두고, 그 줄을 고친 뒤 다시 배우면(learn update) 템플릿의 버전이 올라간다(이전 판은 history).
"""
from __future__ import annotations

import copy
import json
import math
import re
import time
from pathlib import Path

DEV_RE = re.compile(r"^(?:X|Y|M|L|B|D|W|T|C|SM|SD)[0-9A-F]+$", re.I)
DEV_KEYS = ("dev", "ref", "from", "start", "end")
LIST_KEYS = ("outs", "start_outs", "idle_outs")
TOL = 2.2                                 # 같은 자리로 볼 거리(m) — 설비 크기만큼


# ---------------------------------------------------------------- 설비 · 축
def _frame(p):
    fx, fz = float(p.get("fx") or 1), float(p.get("fz") or 0)
    n = math.hypot(fx, fz) or 1.0
    fx, fz = fx / n, fz / n
    return (fx, fz), (fz, -fx)                                # 앞, 오른쪽(Unity 왼손 — 화면의 오른쪽 = (fz, −fx))


def _rel(anchor, p):
    (fx, fz), (rx, rz) = _frame(anchor)
    dx, dz = p["x"] - anchor["x"], p["z"] - anchor["z"]
    return [round(dx * fx + dz * fz, 3), round(dx * rx + dz * rz, 3)]


def _abs(anchor, rel, side=1):
    (fx, fz), (rx, rz) = _frame(anchor)
    return anchor["x"] + rel[0] * fx + side * rel[1] * rx, anchor["z"] + rel[0] * fz + side * rel[1] * rz


def _tag_key(p, t):
    tail = str(t.get("name") or "").split(" | ")[-1].strip().lower()
    return {"key": f"{(t.get('role') or tail)}", "role": t.get("role") or "", "tail": tail, "idx": (p.get("tags") or []).index(t)}


def _bind_tag(p, spec):
    """템플릿의 태그(원래 뜻 · 이름 끝 · 차례) → 이 설비의 태그"""
    tags = p.get("tags") or []
    if spec.get("role"):
        same = [t for t in tags if t.get("role") == spec["role"]]
        if len(same) == 1:
            return same[0]
        if same:
            return next((t for t in same if str(t.get("name") or "").split(" | ")[-1].strip().lower() == spec["tail"]), same[0])
    same = [t for t in tags if str(t.get("name") or "").split(" | ")[-1].strip().lower() == spec["tail"]]
    if same:
        return same[0]
    i = spec.get("idx")
    return tags[i] if i is not None and i < len(tags) else None


# ---------------------------------------------------------------- 설계 안의 장치 바꾸기
def _walk(obj, fn):
    """줄 dict 안의 장치 자리(dev·ref·from·start·end · outs 목록)에 fn을 입힌 사본"""
    if isinstance(obj, list):
        return [_walk(x, fn) for x in obj]
    if not isinstance(obj, dict):
        return obj
    out = {}
    for k, v in obj.items():
        if k in DEV_KEYS and isinstance(v, str) and v:
            out[k] = fn(v)
        elif k in LIST_KEYS and isinstance(v, list):
            out[k] = [fn(x) if isinstance(x, str) else x for x in v]
        else:
            out[k] = _walk(v, fn)
    return out


def _devs(obj) -> set[str]:
    found = set()
    _walk(obj, lambda d: found.add(d.upper()) or d)
    return found


# ---------------------------------------------------------------- 배우기
def parse_pick(p, lines: list) -> tuple[int, int, int]:
    """배울 자리 하나: 줄 번호(정수) 또는 '23:1-12'(그 줄의 1~12단계만) → (줄 q, 첫 단계 a, 끝 단계 b) — 공장의 줄은 나누지 않는다"""
    s = str(p).strip()
    q, _, rng = s.partition(":")
    q = int(q)
    if not 1 <= q <= len(lines):
        raise ValueError(f"줄 {q}이 없습니다(병렬 줄 1~{len(lines)})")
    n = len(lines[q - 1].get("steps") or [])
    a, b = 1, n
    if rng:
        lo, _, hi = rng.partition("-")
        a, b = int(lo), int(hi or lo)
    if not 1 <= a <= b <= n:
        raise ValueError(f"줄 {q}에는 1~{n}단계가 있습니다")
    return q, a, b


def _slice(line: dict, a: int, b: int) -> dict:
    """줄의 a~b단계만 떼어 낸 사본 — 중간부터면 시작 = 그 앞 단계가 기다리던 센서(켜짐)"""
    import flowgen
    out = copy.deepcopy(line)
    steps = line.get("steps") or []
    out["steps"] = copy.deepcopy(steps[a - 1:b])
    if a > 1:
        u = flowgen.main_cond(steps[a - 2].get("until")) or {}
        out.pop("start_when", None)
        out["start"] = u.get("dev") if u.get("type") == "on" else ""
        out["start_outs"], out["idle_outs"] = [], []
        out["name"] = f"{line.get('name') or ''} ({a}~{b}단계)"[:60]
    if b < len(steps):
        out["end"] = ""
    return out


def learn(spec: dict, layout: dict, line_qs: list, name: str, kind: str = "", stacker_regs=None, base: dict | None = None) -> dict:
    """설계의 줄들 → 템플릿. line_qs = 줄 번호(1… — 병렬 줄) 또는 '줄:첫-끝'(그 줄의 단계 범위만 — 공장의 줄은 그대로 둔다).
    base = 같은 템플릿의 예전 판(버전을 올리고 history에)"""
    import flowgen
    lines = spec.get("lines") or []
    picks = [parse_pick(p, lines) for p in line_qs or []]
    if not picks:
        raise ValueError("배울 줄을 고르세요(병렬 줄 — 본 흐름은 안 됨)")
    qs = [q for q, _a, _b in picks]
    raw = [_slice(lines[q - 1], a, b) for q, a, b in picks]
    parts = layout.get("parts") or []
    by_dev = {}
    for p in parts:
        for t in p.get("tags") or []:
            if t.get("device"):
                by_dev[t["device"].upper()] = (p, t)
    used = set().union(*[_devs(r) for r in raw])
    hit = [by_dev[d] for d in used if d in by_dev]
    if not hit:
        raise ValueError("그 줄들에서 장면의 설비를 찾지 못했습니다")
    count = {}
    for p, _t in hit:
        count[p["i"]] = count.get(p["i"], 0) + 1
    cranes = [p for p, _t in hit if str(p.get("prefab", "")).startswith("StackerCrane")]
    anchor = cranes[0] if cranes else parts[max(count, key=count.get)]
    eq, eid = [], {}
    for p in sorted({p["i"]: p for p, _t in hit}.values(), key=lambda p: (p["i"] != anchor["i"], math.hypot(p["x"] - anchor["x"], p["z"] - anchor["z"]))):
        eid[p["i"]] = f"E{len(eq)}"
        eq.append({"id": eid[p["i"]], "prefab": p.get("prefab", ""), "rel": _rel(anchor, p), "name": str((p.get("tags") or [{}])[0].get("name") or p.get("prefab", "")).split(" | ")[0], "tags": []})
    tagspec = {}
    for d in used:
        if d in by_dev:
            p, t = by_dev[d]
            s = _tag_key(p, t)
            e = next(x for x in eq if x["id"] == eid[p["i"]])
            if s["key"] not in [x["key"] for x in e["tags"]]:
                e["tags"].append(s)
            tagspec[d] = f"@{eid[p['i']]}:{s['key']}"
    # 줄 레지스터(같은 템플릿 안 — 1단계부터 배운 것만: 중간부터 뗀 줄의 단계 번호는 원래 줄과 다르다) · 창고 칸 표 · 밖의 레지스터
    for j, (q, a, b) in enumerate(picks):
        if a == 1 and qs.count(q) == 1:
            sd = flowgen.seq_devs(q)
            tagspec[sd["step"]] = f"@L{j}:step"
            tagspec[sd["done"]] = f"@L{j}:done"
    sreg = {}
    if stacker_regs:
        for k, v in stacker_regs.items():
            if isinstance(v, str):
                sreg[v.upper()] = f"@S:{k}"
    external = set()

    def gen(d):
        u = d.upper()
        if u in tagspec:
            return tagspec[u]
        if u in sreg:
            return sreg[u]
        if DEV_RE.match(u):
            external.add(u)
            return f"@X:{u}"
        return d
    tl = [_walk(r, gen) for r in raw]
    # 공유 가드: 같은 설비를 쓰는 줄끼리는 서로 쉬는 동안만 시작
    usage = [{x.split(":")[0] for x in _devs(r) if x.startswith("@E")} for r in tl]
    shared = []
    for a in range(len(tl)):
        for b in range(a + 1, len(tl)):
            common = sorted(usage[a] & usage[b])
            if common:
                shared.append({"a": a, "b": b, "equipment": [c[1:] for c in common]})
    for s in shared:
        for me, other in ((s["a"], s["b"]), (s["b"], s["a"])):
            _guard(tl[me], other)
    tpl = {"id": (base or {}).get("id") or re.sub(r"[^0-9A-Za-z가-힣_-]+", "_", name).strip("_")[:40] or f"tpl{int(time.time())}",
           "name": name, "kind": kind or ("창고 입출고" if cranes else "모듈"), "version": int((base or {}).get("version") or 0) + 1,
           "source": [f"{q}:{a}-{b}" for q, a, b in picks],
           "anchor": {"prefab": anchor.get("prefab", ""), "name": eq[0]["name"]}, "equipment": eq, "lines": tl, "shared": shared,
           "external": sorted(external), "updated": time.strftime("%Y-%m-%d %H:%M"), "stats": dict((base or {}).get("stats") or {"applied": 0}),
           "history": list((base or {}).get("history") or [])}
    if base:
        tpl["history"].append({k: base[k] for k in ("version", "updated", "lines", "equipment", "shared", "stacker") if k in base})
        del tpl["history"][:-10]
    return tpl


def _guard(line: dict, other: int):
    """줄의 시작에 '다른 줄(템플릿 줄 other)이 0단계'를 더한다 — 이미 있으면 그대로"""
    g = {"type": "cmp", "dev": f"@L{other}:step", "op": "=", "value": 0}
    sw = line.get("start_when")
    if sw and json.dumps(g) in json.dumps(sw):
        return
    if line.get("start"):
        base = {"type": "on", "dev": line["start"]}
        line["start_when"] = {"type": "all", "conds": [base, g]} if not sw else {"type": "all", "conds": (sw["conds"] if sw.get("type") == "all" else [sw]) + [g]}
    elif sw:
        line["start_when"] = {"type": "all", "conds": (sw["conds"] if sw.get("type") == "all" else [sw]) + [g]}
    else:
        line["start_when"] = g


def attach_stacker(tpl: dict, stk_raw: dict | None, line_qs: list, lines: list | None = None):
    """창고 칸 설정(설계의 stackers 한 개 — 줄 번호·단계는 설계 기준)을 템플릿 줄 번호·단계로 바꿔 붙인다(단계 범위만 배운 줄이면 그만큼 당김)"""
    if not stk_raw:
        tpl["stacker"] = None
        return tpl
    picks = [parse_pick(p, lines) if lines is not None else (int(p), 1, 10 ** 6) for p in line_qs]
    s = copy.deepcopy({k: v for k, v in stk_raw.items() if k in ("cols", "rows", "order", "zones", "store", "retrieve")})
    for k, k2 in (("store", "put"), ("retrieve", "take")):
        h = s.get(k)
        if isinstance(h, dict) and h.get("line") not in (None, ""):
            q = int(h["line"])
            j = next((j for j, (qq, a, b) in enumerate(picks) if qq == q and a <= int(h["lock"]) and int(h[k2]) <= b + 1), None)
            if j is not None:
                off = picks[j][1] - 1
                h["line"], h["lock"], h[k2] = f"@L{j}", int(h["lock"]) - off, int(h[k2]) - off
            else:
                s[k] = None
    tpl["stacker"] = s
    return tpl


# ---------------------------------------------------------------- 입히기
def anchors(tpl: dict, layout: dict) -> list[dict]:
    return [p for p in layout.get("parts") or [] if p.get("prefab") == tpl["anchor"]["prefab"]]


def bind(tpl: dict, layout: dict, anchor: dict) -> dict:
    """기준 설비 하나에 템플릿의 설비들을 묶는다 — 좌우를 뒤집은 배치도 시험해 더 잘 맞는 쪽. → {side, parts{E: part i}, devices{'@E:키': 장치}, missing[…], err}"""
    parts = layout.get("parts") or []
    best = None
    by_i = {q["i"]: q for q in parts}
    for side in (1, -1):
        # 가까운 짝부터 묶는다(설비 차례대로 하나씩 고르면, 빠진 센서 자리를 옆 센서가 먼저 차지해 엉뚱한 것이 '없다'로 나온다)
        want = {e["id"]: _abs(anchor, e["rel"], side) for e in tpl["equipment"] if e["id"] != "E0"}
        pairs = []
        for e in tpl["equipment"]:
            if e["id"] == "E0":
                continue
            x, z = want[e["id"]]
            tol = max(TOL, 0.15 * math.hypot(*e["rel"]))
            for q in parts:
                if q.get("prefab") == e["prefab"] and q["i"] != anchor["i"]:
                    d = math.hypot(q["x"] - x, q["z"] - z)
                    if d <= tol:
                        pairs.append((d, e["id"], q["i"]))
        pick, used = {"E0": anchor["i"]}, {anchor["i"]}
        for d, eid_, qi in sorted(pairs):
            if eid_ not in pick and qi not in used:
                pick[eid_] = qi
                used.add(qi)
        pmap, dmap, miss, err = {}, {}, [], 0.0
        for e in tpl["equipment"]:
            if e["id"] not in pick:
                x, z = want[e["id"]]
                near = sorted(((math.hypot(q["x"] - x, q["z"] - z), q) for q in parts if q.get("prefab") == e["prefab"] and q["i"] not in used), key=lambda c: c[0])
                miss.append({"id": e["id"], "prefab": e["prefab"], "name": e["name"], "at": [round(x, 2), round(z, 2)],
                             "near": (near[0][1].get("tags") or [{}])[0].get("name", "") if near else ""})
                continue
            p = by_i[pick[e["id"]]]
            if e["id"] != "E0":
                err += math.hypot(p["x"] - want[e["id"]][0], p["z"] - want[e["id"]][1])
            pmap[e["id"]] = p["i"]
            for ts in e["tags"]:
                t = _bind_tag(p, ts)
                if t and t.get("device"):
                    dmap[f"@{e['id']}:{ts['key']}"] = t["device"]
                else:
                    miss.append({"id": e["id"], "prefab": e["prefab"], "name": e["name"], "tag": ts["tail"] or ts["role"], "why": "태그가 없거나 I/O에 이어져 있지 않음"})
        score = (len(miss), err)
        if best is None or score < best[0]:
            best = (score, {"side": side, "parts": pmap, "devices": dmap, "missing": miss, "err": round(err, 2)})
    return best[1]


def instantiate(tpl: dict, binding: dict, q0: int, stk_index: int | None, stacker_regs_fn) -> dict:
    """묶은 대로 줄을 만든다 — q0 = 새 줄이 붙을 첫 줄 번호(설계의 lines 길이 + 1). → {lines, stacker(설계의 stackers 한 개) | None}"""
    import flowgen
    R = stacker_regs_fn(stk_index) if stk_index is not None else {}

    def conv(d):
        if not isinstance(d, str) or not d.startswith("@"):
            return d
        if d.startswith("@E"):
            return binding["devices"].get(d, d)
        if d.startswith("@L"):
            j, what = d[2:].split(":")
            return flowgen.seq_devs(q0 + int(j))[what]
        if d.startswith("@S:"):
            v = R.get(d[3:])
            return v if isinstance(v, str) else d
        if d.startswith("@X:"):
            return d[3:]
        return d
    lines = [_walk(copy.deepcopy(ln), conv) for ln in tpl["lines"]]
    left = sorted({x for ln in lines for x in _devs(ln) if x.startswith("@")})
    stk = None
    if tpl.get("stacker") is not None and stk_index is not None:
        s = copy.deepcopy(tpl["stacker"])
        for k in ("store", "retrieve"):
            h = s.get(k)
            if isinstance(h, dict) and isinstance(h.get("line"), str) and h["line"].startswith("@L"):
                h["line"] = q0 + int(h["line"][2:])
        tgt = next((v for kk, v in binding["devices"].items() if kk.lower().endswith(":targetposition") or "target" in kk.lower()), None)
        stk = {**s, "target": tgt}
    return {"lines": lines, "stacker": stk, "unbound": left}


# ---------------------------------------------------------------- 보관
def lib_dir(data: Path) -> Path:
    d = Path(data) / "templates"
    d.mkdir(parents=True, exist_ok=True)
    return d


def lib_list(data: Path) -> list[dict]:
    out = []
    for f in sorted(lib_dir(data).glob("*.json")):
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return out


def lib_get(data: Path, tid: str) -> dict | None:
    f = lib_dir(data) / f"{tid}.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
    except (OSError, ValueError):
        return None


def lib_save(data: Path, tpl: dict):
    (lib_dir(data) / f"{tpl['id']}.json").write_text(json.dumps(tpl, ensure_ascii=False, indent=1), encoding="utf-8")


def summary(tpl: dict) -> dict:
    """목록·AI에게 보일 요약"""
    return {"id": tpl["id"], "name": tpl["name"], "kind": tpl.get("kind"), "version": tpl.get("version"), "updated": tpl.get("updated"),
            "anchor": tpl["anchor"], "equipment": [{"id": e["id"], "prefab": e["prefab"], "name": e["name"], "rel": e["rel"], "tags": [t["tail"] or t["role"] for t in e["tags"]]} for e in tpl["equipment"]],
            "lines": [{"name": ln.get("name"), "steps": len(ln.get("steps") or []), "start": ln.get("start"), "start_when": ln.get("start_when")} for ln in tpl["lines"]],
            "shared": tpl.get("shared") or [], "external": tpl.get("external") or [], "stacker": bool(tpl.get("stacker")), "applied": (tpl.get("stats") or {}).get("applied", 0),
            "history": [h.get("version") for h in tpl.get("history") or []]}
