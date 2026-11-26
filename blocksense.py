"""구간 센서 — 입고·출고가 같은 길을 더 촘촘히(빠릿빠릿하게) 나눠 쓰도록 **센서를 더 놓고 · 옮기고 · 감지 거리를 맞춘다**.

사용자: "좀 더 빠릿빠릿한 출고 입고 동시 진행을 위해 추가적인 센서가 필요하거나 기존 센서의 위치나 설정 조정이 필요하면
앱이 알아서 센서 추가나, 센서 위치 조정, 설정값 조정 등을 수행하도록 하는 기능도 앱에 가이드로 박아 넣어(AI 도구 추가)".

구간 잠금(flowrules.shared_zones)은 '도착을 알 수 있는 곳'마다 구간을 나눈다. 그래서
  · add   — 두 줄이 같이 쓰는 컨베이어·턴테이블인데 도착 센서가 없어 옆 설비와 한 단계로 묶여 굴리는 곳 → 센서를 놓으면 구간이 하나 더 생겨 뒤 줄이 한 칸 더 가까이 따라온다.
  · move  — 물체가 서는(기다리는) 컨베이어의 도착 센서가 들어오는 끝에 너무 가깝다 → 선 물체의 꼬리가 앞 설비에 걸쳐 있어 앞 구간이 실제로는 안 빈다 → 나가는 쪽으로 옮긴다.
  · range — 같이 쓰는 길의 확산형 센서 감지 거리가 컨베이어 가운데에 못 미치거나(못 봄), 옆 컨베이어까지 닿는다(헛 감지) → 맞춘다.
plan = 찾기만(AI 없이, 배치와 설계로) · scene_ops = 장면 파일에 넣을 것 · use_sensors = 새 센서로 단계를 나눔(그 뒤 flowrules.shared_lock이 구간을 다시 잡는다).
자리·거리는 배치에서 어림한 것이다(설비의 폭·센서가 보는 방향은 장면 파일에 없다) — 넣은 뒤 돌려 확인한다."""
from __future__ import annotations

import math

PIECE = 1.0               # 물체(팔레트)의 길이 어림(m) — flowrules.CARRIER_LEN["pallet"]
CLEAR = 0.15              # 선 물체의 꼬리가 앞 설비에서 이만큼은 떨어져야 한다
END_GAP = 0.2             # 센서는 나가는 끝에서 이만큼 안쪽까지만


def _ride(p) -> bool:
    import flowrules
    return (p.get("kind") == "conveyor" and (p.get("len") or 0) > 0) or flowrules._is_tt(p)


def _sensors(layout) -> dict:
    """부품이 타는 설비 번호 → 그 위의 부품 센서들"""
    import flowrules
    out = {}
    for s in flowrules._presence(layout):
        c = flowrules._carrier_of_sensor(layout, s)
        if c is not None:
            out.setdefault(c, []).append(s)
    return out


def _template(layout, C) -> dict | None:
    """C와 **같은 종류의 컨베이어**(롤러 · 벨트 …)에 놓인 확산형 센서 가운데 가장 흔한 놓임새를 본뜬다 → {key, lat, dy, turn0}.
    종류마다 센서 높이가 다르다 — 이 PC에서 확인: 벨트 위 센서(컨베이어보다 0.625 m 위)를 롤러 컨베이어에 그대로 본떠 놓았더니 팔레트(낮다) 위로 지나가 한 번도 못 봤다. 롤러 위의 센서는 0.375 m 위다."""
    import collections
    import combos
    import flowrules
    P = layout.get("parts") or []
    fam = lambda p: str(p.get("prefab") or "")[:6]      # noqa: E731
    rows = collections.defaultdict(list)
    for s in P:
        if s.get("prefab") != combos.SENSOR or not s.get("key") or not s.get("tags"):
            continue
        c = flowrules._carrier_of_sensor(layout, s)
        if c is None or P[c].get("kind") != "conveyor" or not (P[c].get("len") or 0):
            continue
        Q = P[c]
        lat = (s["x"] - Q["x"]) * Q["fz"] - (s["z"] - Q["z"]) * Q["fx"]
        if 0.2 <= abs(lat) <= 1.1:
            rows[(fam(Q) == fam(C), round(lat, 3), round(s["y"] - Q["y"], 3))].append((s, Q))
    if not rows:
        return None
    (same, lat, dy), lst = max(rows.items(), key=lambda kv: (kv[0][0], len(kv[1])))
    s, Q = lst[0]
    return {"key": s["key"], "lat": lat, "dy": dy, "turn0": math.degrees(math.atan2(Q["fx"], Q["fz"])), "same": same}


def _along(c, x, z) -> float:
    return (x - c["x"]) * (c.get("fx") or 0) + (z - c["z"]) * (c.get("fz") or 0)


def _lat(c, s) -> float:
    return abs((s["x"] - c["x"]) * (c.get("fz") or 0) - (s["z"] - c["z"]) * (c.get("fx") or 0))


def _shared_parts(spec, layout) -> dict:
    """같이 쓰는 설비 번호 → 그 설비를 같이 쓰는 줄 이름들"""
    import flowrules
    use = flowrules.line_use(spec, layout)
    out = {}
    for i, A in enumerate(use):
        pa = set().union(*A["steps"]) if A["steps"] else set()
        for B in use[i + 1:]:
            pb = set().union(*B["steps"]) if B["steps"] else set()
            for p in pa & pb:
                out.setdefault(p, set()).update((A["name"], B["name"]))
    return out


def _step_rides(spec, layout):
    """줄마다 단계가 **출력으로 굴리는** 타는 설비 → [(q, 줄 이름, [집합…])]"""
    import flowrules
    P = layout.get("parts") or []
    dp = flowrules._dev_part(layout)
    out = []
    for q, sq in enumerate([spec] + list(spec.get("lines") or [])):
        rows = [{dp[str(d).upper()] for d in s.get("outs") or [] if str(d).upper() in dp and _ride(P[dp[str(d).upper()]])} for s in sq.get("steps") or []]
        out.append((q, "본 흐름" if q == 0 else (sq.get("name") or f"병렬 줄 {q}"), rows))
    return out


def _on_dev(c) -> list:
    import flowrules
    return [str(x.get("dev") or "").upper() for x in flowrules._conds(c) if x.get("type") in ("on", "off") and x.get("dev")]


def plan(spec: dict, layout: dict, settings: dict | None = None) -> list[dict]:
    """→ [{id, kind add|move|range, part(설비 번호), name, why, fixable, …}] — add: prefab·like·x·z·y·turn·name(넣을 센서) · move: key·x·z(옮길 자리)·from[x, z] · range: sid(설정 id)·old·new"""
    import combos
    import flowrules
    from gxw_ladder import factoryio
    P = layout.get("parts") or []
    sens = _sensors(layout)
    shared = _shared_parts(spec, layout)
    dp = flowrules._dev_part(layout)
    nm = flowrules._pname
    tmpl = None
    out, seen = [], set()
    rows = _step_rides(spec, layout)
    seqs = [spec] + list(spec.get("lines") or [])
    # ── add: 같이 쓰는 길에서, 한 단계가 둘 이상을 같이 굴려 지나가는데 그 사이 설비에 도착 센서가 없다
    for q, lname, steps in rows:
        sts = seqs[q].get("steps") or []
        for k, R in enumerate(steps):
            if len(R) < 2:
                continue
            arrive = {flowrules._carrier_of_sensor(layout, P[dp[d]]) for d in _on_dev(sts[k].get("until")) if d in dp}
            for c in sorted(R - arrive):
                if c in seen or c not in shared or sens.get(c):
                    continue
                C = P[c]
                if any("Positioning" in str(p.get("prefab") or "") and math.hypot(p["x"] - C["x"], p["z"] - C["z"]) <= 1.0 for p in P):
                    continue                                 # 위치 결정기 곁에는 센서를 놓지 않는다(클램프를 막는다 — 실제로 겪음)
                seen.add(c)
                tmpl = _template(layout, C)
                o = {"kind": "add", "part": c, "name": nm(C), "fixable": bool(tmpl),
                     "why": f"'{nm(C)}'는 {' · '.join(sorted(shared[c])[:3])}이 같이 쓰는데 도착을 알 센서가 없어 옆 설비와 한 구간으로 묶여 있습니다('{lname}' {k + 1}단계가 같이 굴림) — "
                            "센서를 놓으면 구간이 하나 더 나뉘어 뒤따르는 줄이 한 칸 더 가까이 붙어 움직입니다."}
                if tmpl:
                    fx, fz = (C.get("fx") or 0), (C.get("fz") or 0)
                    a = 0.0 if (flowrules._is_tt(C) or (C.get("len") or 0) <= 2.2) else (C["len"] / 2 - END_GAP - 0.15)      # 짧은 설비는 가운데(어느 쪽에서 와도 물체가 다 올라온 자리)
                    rx, rz = fz, -fx
                    o.update({"prefab": combos.SENSOR, "like": tmpl["key"], "x": round(C["x"] + fx * a + rx * tmpl["lat"], 3), "z": round(C["z"] + fz * a + rz * tmpl["lat"], 3),
                              "y": round((C.get("y") or 0) + tmpl["dy"], 3), "turn": round(math.degrees(math.atan2(fx, fz)) - tmpl["turn0"], 2), "sensor_name": f"{nm(C)} | Block detected"[:50]})
                else:
                    o["why"] += " (이 장면에 본뜰 확산형 센서가 없어 앱이 넣지 못합니다 — Factory IO에서 직접 놓고 저장하세요.)"
                out.append(o)
    # ── move: 물체가 서는 컨베이어의 도착 센서가 들어오는 끝에 너무 가깝다(선 물체가 앞 설비에 걸친다)
    for q, lname, steps in rows:
        sts = seqs[q].get("steps") or []
        for k in range(1, len(sts) - 1):
            R, nxt = steps[k], steps[k + 1]
            for d in _on_dev(sts[k].get("until")):
                if d not in dp:
                    continue
                S = P[dp[d]]
                c = flowrules._carrier_of_sensor(layout, S)
                if c is None or c not in R or c not in shared or flowrules._is_tt(P[c]) or (c, "mv") in seen:
                    continue
                if nxt & R - {c} or (c in nxt and len(nxt) > 1 and flowrules.LOCK_MARK not in str(sts[k + 1].get("name") or "")):
                    continue                                 # 서지 않고 그대로 지나간다
                C = P[c]
                prev = [p for p in (steps[k - 1] | R) - {c}]
                if not prev:
                    continue
                src = min(prev, key=lambda p: math.hypot(P[p]["x"] - C["x"], P[p]["z"] - C["z"]))
                sgn = -1.0 if _along(C, P[src]["x"], P[src]["z"]) > 0 else 1.0      # 가는 방향(들어온 쪽의 반대)
                L = C.get("len") or 0
                into = sgn * _along(C, S["x"], S["z"]) + L / 2               # 들어오는 끝에서 센서까지
                need = PIECE + CLEAR
                if into >= need - 0.01:
                    continue
                seen.add((c, "mv"))
                to = min(need, L - END_GAP)
                ok = bool(S.get("key")) and to > into + 0.1 and not S.get("tags")[1:]
                da = (to - into) * sgn
                out.append({"kind": "move", "part": S["i"], "name": nm(S), "key": S.get("key"), "from": [S["x"], S["z"]],
                            "x": round(S["x"] + (C.get("fx") or 0) * da, 3), "z": round(S["z"] + (C.get("fz") or 0) * da, 3), "fixable": ok,
                            "why": f"'{lname}' {k + 1}단계가 '{nm(C)}' 위에 물체를 세우는데, 그 센서({d})가 들어오는 끝에서 {into:.2f} m에 있어 선 물체(길이 약 {PIECE:g} m)의 꼬리가 앞 설비 '{nm(P[src])}'에 걸칩니다 — "
                                   f"앞 구간이 실제로는 비지 않습니다. 센서를 가는 쪽으로 {to - into:.2f} m 옮기면 물체가 다 넘어와 서고, 앞 구간이 바로 풀립니다."
                                   + ("" if ok else f" ('{nm(C)}'가 {L:g} m라 더 옮길 자리가 없습니다 — 그 단계 뒤에 '마저 넘기기' 시간을 두거나 컨베이어를 긴 것으로.)")})
    # ── range: 같이 쓰는 길의 확산형 센서 감지 거리
    st = {it.get("key"): it for it in (settings or {}).get("items") or [] if it.get("kind") == "sensor"}
    for c, ss in sens.items():
        if c not in shared or flowrules._is_tt(P[c]):
            continue
        C = P[c]
        for S in ss:
            it = st.get(S.get("key"))
            if not it or S.get("prefab") != combos.SENSOR:
                continue
            try:
                rng = float(it["values"].get("Range"))
            except (TypeError, ValueError):
                continue
            lat = _lat(C, S)
            mx = factoryio.RANGE_MAX.get(S["prefab"], 1.6)
            other = min((_lat(Q, S) for Q in P if Q is not C and Q.get("kind") == "conveyor" and (Q.get("len") or 0) > 0 and abs(_along(Q, S["x"], S["z"])) <= Q["len"] / 2
                         and abs(Q.get("y", 0) - C.get("y", 0)) < 0.3 and _lat(Q, S) > lat + 0.5), default=None)
            new = why = None
            if rng < lat - 0.3:
                new, why = min(mx, round(lat + 0.15, 2)), f"감지 거리 {rng:g} m가 컨베이어 가운데까지의 거리 {lat:.2f} m에 못 미쳐 물체를 못 볼 수 있습니다"
            elif other is not None and rng >= other - 0.45:
                new, why = round(min(mx, max(lat + 0.2, other - 0.7)), 2), f"감지 거리 {rng:g} m가 옆 컨베이어({other:.2f} m)까지 닿아 옆줄의 물체에 헛 감지할 수 있습니다"
            if new is not None and abs(new - rng) >= 0.05:
                out.append({"kind": "range", "part": S["i"], "name": nm(S), "sid": it["id"], "old": rng, "new": new, "fixable": True,
                            "why": f"'{nm(S)}'({nm(C)} 위): {why} → {new:g} m로."})
    for n, o in enumerate(out, 1):
        o["id"] = n
    return out


def scene_ops(found: list[dict], ids=None) -> dict:
    """고를 수 있는 것만 장면 파일에 넣을 모양으로 → {add[add_parts items], move[move_parts moves], range[설정 변경 {id, field, value}], skipped[이유]}"""
    pick = [o for o in found if o.get("fixable") and (not ids or o["id"] in set(ids))]
    return {"add": [{"prefab": o["prefab"], "like": o["like"], "x": o["x"], "z": o["z"], "y": o["y"], "turn": o["turn"], "name": o["sensor_name"]} for o in pick if o["kind"] == "add"],
            "move": [{"key": o["key"], "x": o["x"], "z": o["z"]} for o in pick if o["kind"] == "move"],
            "range": [{"id": o["sid"], "field": "Range", "value": o["new"], "why": o["why"]} for o in pick if o["kind"] == "range"],
            "skipped": [o["why"] for o in found if not o.get("fixable") and (not ids or o["id"] in set(ids))]}


def use_sensors(spec: dict, layout: dict) -> tuple[dict, list[str]]:
    """같이 쓰는 길에서 한 단계가 둘 이상을 같이 굴려 지나가는데 **사이 설비에 (설계가 아직 안 쓰는) 도착 센서가 있으면** 그 단계를 둘로 나눈다:
    '그 센서까지'(그 설비까지만 굴림) → 원래 단계. 단계가 나뉘면 구간 잠금(shared_lock)이 그 사이에 기다림을 둘 수 있다. → (새 설계, 한 일)"""
    import copy
    import flowrules
    P = layout.get("parts") or []
    dp = flowrules._dev_part(layout)
    sens = _sensors(layout)
    new, did = copy.deepcopy(spec), []
    for _ in range(40):
        shared = _shared_parts(new, layout)
        hit = None
        for q, lname, steps in _step_rides(new, layout):
            sq = ([new] + list(new.get("lines") or []))[q]
            sts = sq.get("steps") or []
            used = {d for s in sts for d in _on_dev(s.get("until"))} | set(_on_dev(sq.get("start_when"))) | {str(sq.get("start") or "").upper()}
            for k in range(1, len(sts)):
                R = steps[k]
                if len(R) < 2 or flowrules.LOCK_MARK in str(sts[k].get("name") or ""):
                    continue
                arr = [dp[d] for d in _on_dev(sts[k].get("until")) if d in dp]
                dest = next((flowrules._carrier_of_sensor(layout, P[a]) for a in arr), None)
                back = next((steps[j] for j in range(k - 1, -1, -1) if steps[j]), set())      # 바로 앞이 기다림 단계(굴리는 것 없음)면 그 앞의 굴리던 단계
                src = [p for p in back & R]
                if dest is None or dest not in R or not src:
                    continue
                far = lambda p: math.hypot(P[p]["x"] - P[src[0]]["x"], P[p]["z"] - P[src[0]]["z"])      # noqa: E731
                for c in sorted(R - {dest} - set(src), key=far):
                    if c not in shared or far(c) >= far(dest):
                        continue
                    cond = next((flowrules._pres(s) for s in sens.get(c) or [] if flowrules._pres(s) and flowrules._pres(s)["dev"].upper() not in used), None)
                    if cond:
                        beyond = {p for p in R if far(p) > far(c)}
                        hit = (q, lname, k, c, cond, beyond)
                        break
                if hit:
                    break
            if hit:
                break
        if not hit:
            break
        q, lname, k, c, cond, beyond = hit
        sq = ([new] + list(new.get("lines") or []))[q]
        s = sq["steps"][k]
        outs = [d for d in s.get("outs") or [] if dp.get(str(d).upper()) not in beyond]
        sq["steps"].insert(k, {"name": f"{str(s.get('name') or '').split(' → ')[0]} → {flowrules._pname(P[c])}"[:60], "outs": outs, "sets": copy.deepcopy(s.get("sets") or []), "sort": [], "until": cond})
        flowrules.shift_steps(new, q, k, 1)
        did.append(f"'{lname}' {k + 1}단계를 '{flowrules._pname(P[c])}'의 센서({cond['dev']})에서 나눴습니다 — 그 설비까지 먼저 가고, 그다음 구간은 비었을 때 들어갑니다")
    return (new, did) if did else (spec, [])


def text(found: list[dict]) -> str:
    ko = {"add": "센서 추가", "move": "센서 옮기기", "range": "감지 거리"}
    return "\n".join(f"{o['id']}. [{ko[o['kind']]}{'' if o.get('fixable') else ' — 직접'}] {o['why']}" for o in found) or "더 놓거나 고칠 센서가 없습니다."
