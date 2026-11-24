"""설비 자리 점검 · 자동 맞추기 — 배치(read_layout)만 보고 어긋난 자리를 찾아, 옮길 값을 낸다. AI 없이.

사용자: "설비의 위치가 안 맞거나 할 때 자동으로 맞춰 주고", "컨베이어에서 아이템을 밀어내야 하는데 공중에서 헛움직임만 반복하는 거면 위치가 잘못된 거니까 위치 조정도 앱이 자동으로".

찾는 것(`issues`):
  gap  — 곧게 이어지는 두 컨베이어 사이의 틈(부품이 아래로 빠진다)
  side — 곧게 이어지는데 중심 줄이 옆으로 어긋남(부품이 가장자리에 걸린다)
  fit  — 컨베이어에 붙어 일하는 설비(푸셔·멈춤 날·위치 결정기·피벗 암 분류기)가 **Factory IO 기본 장면의 같은 설비가 놓인 자리**와 다름
         (옆 거리·높이·방향 — `REF`. 기본 장면에서 읽은 값: Separating Station의 푸셔, Assembler의 위치 결정기, Sorting Station의 피벗 암 · 멈춤 날)
         푸셔가 허공을 미는 것은 대개 이것이다: 컨베이어 중심에서 0.875 m 옆 · 벨트보다 0.375 m 위 · 미는 쪽(Right)이 컨베이어를 향해야 한다.
옮기는 법(`moves`):
  틈·어긋남은 한쪽 묶음을 통째로 옮긴다 — 틈의 앞쪽(보내는 쪽)으로 이어진 컨베이어들과 거기 붙은 작은 설비(센서·가이드·Emitter …)가 다른 설비에 닿아 있지 않으면 그 묶음을,
  아니면 뒤쪽 묶음을. 둘 다 다른 설비에 이어져 있으면 자동으로 못 옮긴다(fixable False — 직접 옮기거나 틈에 FreeRoller).
  자리는 1/8 m 칸(Factory IO의 Position은 정수 칸이다 — 소수면 장면이 안 열린다).
쓰는 곳: Api.align_plan/align_apply(화면 [설비 설정 → 자리 맞추기]) · AI 도구 gxw_align · gxw_fit_part.
"""
from __future__ import annotations

import math
import re

GRID = 0.125
# 기본 장면에서 읽은 '컨베이어에 대한 자리': lat = 컨베이어 중심 줄에서 옆으로(m) · dy = 벨트 컨베이어의 Position보다 위로(m) · face = push(미는 쪽 Right가 컨베이어를 향함) | fwd(컨베이어와 같은 방향)
REF = {"Pusher": {"lat": 0.875, "dy": 0.375, "face": "push", "ko": "푸셔"},
       "StopBlade": {"lat": 0.0, "dy": 0.375, "face": "fwd", "ko": "멈춤 날"},
       "PositioningRightBar": {"lat": 0.0, "dy": 0.375, "face": "fwd", "ko": "위치 결정기"},
       "PivotArmSorter": {"lat": 0.5, "dy": 0.375, "face": "fwd", "ko": "피벗 암 분류기"}}
BIG = re.compile(r"Conveyor|Turntable|Elevator|Sorter|Transfer|MachiningCenter|Scale|StackerCrane|Rack|Palletizer|PickNPlace", re.I)
PUSH_LEAD = 0.25          # 푸셔는 신호를 주는 센서보다 이만큼 뒤(가는 쪽) — Separating Station: 센서 z 20.125 · 푸셔 z 19.875


def extent(p: dict):
    """(뒤로, 앞으로) 미터 — 설비 원점에서 Forward 반대쪽·Forward 쪽으로 부품이 타는 면의 길이. 모르는 설비는 None"""
    pf = p["prefab"]
    if pf == "ConveyorScale":
        return 0.625, 0.5
    if pf == "PopUpWheelSorter":
        return 0.375, 0.5        # Twin-Cell 화면에서 잰 값(2026-11-24)
    m = re.search(r"(\d+)M$", pf)
    if m and "Conveyor" in pf:
        h = int(m.group(1)) / 2
        return h, h
    return None


def _snap(v: float) -> float:
    return round(v / GRID) * GRID


def _carriers(lay):
    return [(i, p, extent(p)) for i, p in enumerate(lay["parts"]) if extent(p) and p.get("fx") is not None]


def gaps(lay: dict, lo: float = 0.1, hi: float = 1.0) -> list[dict]:
    """같은 방향으로(또는 옆으로) 이어지는 설비 사이의 틈 — agenttools.gxw_gaps가 쓰던 계산 그대로"""
    carriers = _carriers(lay)
    fillers = [(i, p) for i, p in enumerate(lay["parts"]) if p["prefab"] in ("FreeRoller",) or p["prefab"].startswith("Aligner")]
    W, out = 0.5, []
    for i, p, (_b1, f1) in carriers:
        fx, fz = p["fx"], p["fz"]
        end = (p["x"] + fx * f1, p["z"] + fz * f1)
        best = None
        for j, q, (b2, f2) in carriers:
            if j == i:
                continue
            gx, gz = q["fx"], q["fz"]
            rx, rz = gz, -gx
            ex, ez = end[0] - q["x"], end[1] - q["z"]
            along_q, lat_q = ex * gx + ez * gz, ex * rx + ez * rz
            if (gx, gz) == (fx, fz):
                gap, ok = -b2 - along_q, abs(lat_q) <= 0.3
                straight = True
            elif abs(gx * fx + gz * fz) < 0.1:
                dirn = fx * rx + fz * rz
                gap, ok = (-lat_q * dirn) - W, -b2 - 0.05 <= along_q <= f2 + 0.05
                straight = False
            else:
                continue
            if ok and lo <= gap <= hi and (best is None or gap < best[0]):
                best = (gap, j, q, straight)
        if best:
            gap, j, q, straight = best
            mid = (end[0] + fx * gap / 2, end[1] + fz * gap / 2)
            if any(k not in (i, j) and math.hypot(c["x"] - mid[0], c["z"] - mid[1]) <= gap / 2 + 0.05 for k, c, _ in carriers):
                continue
            fill = [f"{fp['prefab']}({fp['x']},{fp['z']})" for _, fp in fillers if math.hypot(fp["x"] - mid[0], fp["z"] - mid[1]) <= gap / 2 + 0.15]
            out.append({"from": f"{p['prefab']} #{i} " + ",".join(t["name"] for t in p["tags"][:1]),
                        "to": f"{q['prefab']} #{j} " + ",".join(t["name"] for t in q["tags"][:1]),
                        "gap_m": round(gap, 3), "at": [round(mid[0], 3), round(mid[1], 3)], "from_part": i, "to_part": j,
                        "dir": [fx, fz], "fillers": fill, "straight": straight})
    out.sort(key=lambda r: -r["gap_m"])
    return out


def _seg(p, ext):
    b, f = ext
    return (p["x"] - p["fx"] * b, p["z"] - p["fz"] * b, p["x"] + p["fx"] * f, p["z"] + p["fz"] * f)


def _pt_seg(px, pz, s):
    ax, az, bx, bz = s
    dx, dz = bx - ax, bz - az
    L = dx * dx + dz * dz
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / L))
    return math.hypot(px - (ax + dx * t), pz - (az + dz * t))


def _seg_dist(s, q):
    """두 선분 사이의 가장 가까운 거리(끝점 넷으로 어림 — 곧고 직각인 설비뿐이라 충분하다)"""
    return min(_pt_seg(s[0], s[1], q), _pt_seg(s[2], s[3], q), _pt_seg(q[0], q[1], s), _pt_seg(q[2], q[3], s))


def _name(p):
    return (p["tags"][0]["name"] if p.get("tags") else (p.get("names") or [p["prefab"]])[0]) or p["prefab"]


def _straight_links(lay):
    """곧게 이어지는 짝: nxt[i] = j (같은 방향 · 중심 줄 0.45 m 안 · 끝에서 다음 설비의 뒤 끝까지 -0.05~1.0 m 가운데 가장 가까운 것)"""
    car = _carriers(lay)
    nxt = {}
    for i, p, (_b1, f1) in car:
        end = (p["x"] + p["fx"] * f1, p["z"] + p["fz"] * f1)
        best = None
        for j, q, (b2, _f2) in car:
            if j == i or (q["fx"], q["fz"]) != (p["fx"], p["fz"]) or abs(q["y"] - p["y"]) > 0.3:
                continue
            ex, ez = q["x"] - q["fx"] * b2 - end[0], q["z"] - q["fz"] * b2 - end[1]
            al, lat = ex * p["fx"] + ez * p["fz"], ex * p["fz"] - ez * p["fx"]
            if -0.05 <= al <= 1.0 and abs(lat) <= 0.45 and (best is None or al < best[0]):
                best = (al, lat, j)
        if best:
            nxt[i] = best
    return car, nxt


def _group(lay, car, nxt, start: int, forward: bool, other: int):
    """start에서 forward(가는 쪽) 또는 반대쪽으로 곧게 이어진 컨베이어 묶음 + 거기 붙은 작은 설비 → (설비 번호들, 다른 설비에 닿아 있는가)"""
    ext = {i: e for i, _p, e in car}
    prev: dict[int, list[int]] = {}
    for a, (_al, _lat, b) in nxt.items():
        prev.setdefault(b, []).append(a)
    chain, cur = [start], start
    while True:
        step = [nxt[cur][2]] if forward and cur in nxt else ([] if forward else prev.get(cur, []))
        step = [s for s in step if s not in chain and s != other]
        if len(step) != 1:
            break
        cur = step[0]
        chain.append(cur)
    parts = lay["parts"]
    segs = {i: _seg(parts[i], ext[i]) for i in chain}
    touching = False
    for k, q in enumerate(parts):
        if k in chain or k == other or not BIG.search(q["prefab"]) or abs(q["y"] - parts[start]["y"]) > 1.0:
            continue
        qs = _seg(q, ext[k]) if k in ext else (q["x"], q["z"], q["x"], q["z"])
        reach = 0.7 if k in ext else 1.3          # 길이를 모르는 큰 설비(곡선·턴테이블·가공기)는 넉넉히
        if any(_seg_dist(s, qs) <= reach for s in segs.values()):
            touching = True
            break
    allsegs = {i: _seg(p, e) for i, p, e in car}
    small = []
    for k, q in enumerate(parts):
        if k in ext or BIG.search(q["prefab"]):
            continue
        near = min(allsegs, key=lambda i: _pt_seg(q["x"], q["z"], allsegs[i]), default=None)
        if near in chain and _pt_seg(q["x"], q["z"], allsegs[near]) <= 1.0 and abs(q["y"] - parts[near]["y"]) <= 2.0:
            small.append(k)
    return chain + small, touching


def _moves(lay, idxs, dx, dz):
    return [{"part": i, "key": lay["parts"][i]["key"], "x": round(lay["parts"][i]["x"] + dx, 3), "z": round(lay["parts"][i]["z"] + dz, 3)} for i in idxs]


def fit(lay: dict, i: int, sensor: int | None = None, lead: float = PUSH_LEAD) -> dict | None:
    """컨베이어에 붙어 일하는 설비 i가 기본 장면의 자리와 맞는가 → {ok, why[], move{…}, conveyor(번호)} (REF에 없는 종류면 None).
    sensor(설비 번호)를 주면 푸셔를 그 센서보다 lead만큼 뒤(가는 쪽)에 둔다."""
    p = lay["parts"][i]
    ref = REF.get(p["prefab"])
    if not ref:
        return None
    best = None
    for j, c, (b, f) in _carriers(lay):
        if not re.search(r"(Belt|Roller)Conveyor\d+M$", c["prefab"]) or abs(c["y"] - p["y"]) > 1.5:
            continue
        dx, dz = p["x"] - c["x"], p["z"] - c["z"]
        al, lat = dx * c["fx"] + dz * c["fz"], dx * c["fz"] - dz * c["fx"]
        over = max(0.0, al - f, -b - al)
        if over <= 0.6 and abs(lat) <= 2.0:
            score = abs(abs(lat) - ref["lat"]) + over
            if best is None or score < best[0]:
                best = (score, j, c, al, lat)
    if not best:
        return {"ok": False, "fixable": False, "why": [f"{ref['ko']} 곁 2 m 안에 컨베이어가 없습니다 — 컨베이어 옆으로 직접 옮기세요"], "move": None, "conveyor": None}
    _s, j, c, al, lat = best
    rx, rz = c["fz"], -c["fx"]                    # 컨베이어의 옆(Right) 방향
    side = 0 if ref["lat"] == 0 else (1 if lat >= 0 else -1)
    why = []
    if sensor is not None and ref["face"] == "push":
        s = lay["parts"][sensor]
        al_s = (s["x"] - c["x"]) * c["fx"] + (s["z"] - c["z"]) * c["fz"]
        if abs(al - (al_s + lead)) >= 0.06:
            why.append(f"신호를 주는 센서보다 {lead:g} m 뒤에 있어야 하는데 {al - al_s:+.2f} m에 있습니다")
        al = al_s + lead
    tx, tz = _snap(c["x"] + c["fx"] * al + rx * side * ref["lat"]), _snap(c["z"] + c["fz"] * al + rz * side * ref["lat"])
    move = {"part": i, "key": p["key"]}
    if abs(tx - p["x"]) >= 0.06 or abs(tz - p["z"]) >= 0.06:
        move.update(x=tx, z=tz)
        if abs(abs(lat) - ref["lat"]) >= 0.06:
            why.append(f"컨베이어 중심에서 옆으로 {abs(lat):.3f} m — 기본 장면은 {ref['lat']:g} m")
    if c["prefab"].startswith("Belt"):            # 높이 기준은 벨트 컨베이어에서만 읽었다
        ty = round(c["y"] + ref["dy"], 3)
        if abs(ty - p["y"]) >= 0.06:
            move["y"] = ty
            why.append(f"높이 {p['y']:g} m — 벨트({c['y']:g} m)보다 {ref['dy']:g} m 위({ty:g} m)여야 합니다" + (" (지금은 허공·바닥을 밉니다)" if ref["face"] == "push" else ""))
    want = (int(round(side * rz)), int(round(-side * rx))) if ref["face"] == "push" else (int(c["fx"]), int(c["fz"]))
    if (int(round(p["fx"])), int(round(p["fz"]))) != want:
        move["forward"] = list(want)
        why.append("미는 쪽이 컨베이어를 향하지 않습니다" if ref["face"] == "push" else "컨베이어와 방향이 다릅니다")
    ok = len(move) == 2
    return {"ok": ok, "fixable": not ok, "why": why, "move": None if ok else move, "conveyor": j}


def issues(lay: dict, sensors: dict | None = None) -> list[dict]:
    """어긋난 자리 목록 → [{id, kind gap|side|fit, title, why, parts[], at[x, z], fixable, moves[{part, key, x, z, y, forward}], note}]
    sensors{설비 번호: 센서 설비 번호} = 푸셔의 신호 센서(루틴에서 — 있으면 그 센서에 맞춘다)"""
    out = []
    parts = lay["parts"]
    car, nxt = _straight_links(lay)
    for i, (al, lat, j) in sorted(nxt.items()):
        p, q = parts[i], parts[j]
        fx, fz = p["fx"], p["fz"]
        gap, side = _snap(al), _snap(lat)
        plain = all(re.search(r"Conveyor\d+M$", x["prefab"]) for x in (p, q))
        if gap < (0.25 if plain else GRID):       # 벨트 사이 0.125 m는 기본 장면에도 있는 보통 간격이다(Buffer Station · Separating Station · Assembler)
            gap = 0.0
        if "ConveyorScale" in (p["prefab"], q["prefab"]) and abs(lat) <= 0.13:
            side = 0.0                            # 저울은 원점이 중심 줄에서 0.125 m 비켜 있다(Sorting by Weight)
        if gap == 0 and side == 0:
            continue
        mid0 = (p["x"] + fx * (extent(p)[1] + al / 2), p["z"] + fz * (extent(p)[1] + al / 2))
        if any(k not in (i, j) and BIG.search(c["prefab"]) and abs(c["y"] - p["y"]) <= 1.0 and math.hypot(c["x"] - mid0[0], c["z"] - mid0[1]) <= al / 2 + 0.3 for k, c in enumerate(parts)):
            continue                              # 사이에 다른 설비(분류기·턴테이블 …)가 있다 — 틈이 아니다
        if gap and any(c["prefab"] == "FreeRoller" and math.hypot(c["x"] - mid0[0], c["z"] - mid0[1]) <= al / 2 + 0.15 for c in parts):
            gap = 0.0                             # 틈에 FreeRoller를 넣어 메운 곳
            if side == 0:
                continue
        # 옮길 값: 앞 묶음(i 쪽)을 가는 쪽으로 gap, 옆으로 side — lat = (뒤 설비 − 앞 설비)의 옆 차이(옆 방향 = (fz, −fx))
        dx, dz = fx * gap + fz * side, fz * gap - fx * side
        up, up_touch = _group(lay, car, nxt, i, False, j)
        dn, dn_touch = _group(lay, car, nxt, j, True, i)
        if not up_touch:
            mv, who = _moves(lay, up, dx, dz), f"앞쪽 묶음 {len(up)}개"
        elif not dn_touch:
            mv, who = _moves(lay, dn, -dx, -dz), f"뒤쪽 묶음 {len(dn)}개"
        else:
            mv, who = [], ""
        kind = "gap" if gap else "side"
        why = (f"{_name(p)} → {_name(q)} 사이가 {al:.3f} m 떨어져 있습니다(부품이 빠질 수 있음)" if gap else "") + (
            (" · " if gap else f"{_name(p)} → {_name(q)}: ") + f"중심 줄이 옆으로 {abs(lat):.3f} m 어긋나 있습니다" if side else "")
        mid = (p["x"] + fx * (extent(p)[1] + al / 2), p["z"] + fz * (extent(p)[1] + al / 2))
        out.append({"id": f"{kind}:{i}:{j}", "kind": kind, "title": "컨베이어 사이 틈" if gap else "중심 줄 어긋남", "why": why, "parts": [i, j],
                    "at": [round(mid[0], 3), round(mid[1], 3)], "fixable": bool(mv), "moves": mv,
                    "note": f"{who}을 옮깁니다" if mv else "양쪽 모두 다른 설비에 이어져 있어 자동으로 못 옮깁니다 — 직접 옮기거나 틈에 FreeRoller를 넣으세요"})
    for i, p in enumerate(parts):
        if p["prefab"] not in REF:
            continue
        r = fit(lay, i, (sensors or {}).get(i))
        if r and not r["ok"]:
            out.append({"id": f"fit:{i}", "kind": "fit", "title": f"{REF[p['prefab']]['ko']} 자리", "why": f"{_name(p)}: " + " · ".join(r["why"]), "parts": [i] + ([r["conveyor"]] if r["conveyor"] is not None else []),
                        "at": [p["x"], p["z"]], "fixable": bool(r["move"]), "moves": [r["move"]] if r["move"] else [],
                        "note": "Factory IO 기본 장면의 같은 설비가 놓인 자리로 옮깁니다" if r["move"] else ""})
    return out


def moves_of(found: list[dict], ids=None) -> list[dict]:
    """고른 문제들의 옮기기를 하나로(같은 설비가 두 번 나오면 옮길 양을 더한다)"""
    by: dict[str, dict] = {}
    for it in found:
        if (ids is not None and it["id"] not in ids) or not it["fixable"]:
            continue
        for m in it["moves"]:
            if m["key"] in by and "x" in m and "x" in by[m["key"]]:
                continue                          # 같은 설비를 두 문제가 옮기려 하면 첫 것만(다시 점검하면 나머지가 나온다)
            by[m["key"]] = {**by.get(m["key"], {}), **m}
    return list(by.values())
