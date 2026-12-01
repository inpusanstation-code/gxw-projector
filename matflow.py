"""재료 흐름 — Emitter가 내는 재료마다 그 재료가 타고 가는 길(배치도의 흐름 선).

사용자(2026-11-25): "배치도 흐름선을 emit에서 나오는 재료를 기준으로 그리게. pickandplace 장비가 있는 곳에서는 결합이나 이동(pallete, box등)을
선택해서 표시되게, pusher나 blade 등의 분류기기에서는 선택적으로 분류여부를 선택할수 있게, stacker에서는 적재가 되는것을 표시되도록,
결합된 상태가 될경우는 결합된 재료의 흐름선과 같이 흐름선을 이어서 그려가게" + "흐름만들기를 … 선으로 그어서 이을수 있게".

배치만으로(AI 없이) 잡는다 — flowauto의 따라가기(_walk) 그대로, 사용자가 그은 선(links: 설비 a → 설비 b)이 있으면 그 자리에서 b로 넘어간다.
설정(cfg)은 장면마다 data/mflow/<장면 이름>.json: {links[{a, b}](설비 key), ops{설비 key: "combine"|"move"|"none" (집게) · "sort"|"pass" (분류) · "store"|"pass" (창고)}}.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import flowauto
from flowauto import _ends, _is_conv, _seg_dist, _walk, PASS

KO = {"Box": "상자", "PalletizingBox": "적재 상자", "RawMaterial": "원료", "ProductBase": "베이스", "ProductLid": "뚜껑", "StackableBox": "쌓는 상자",
      "SquarePallet": "정사각 팔레트", "Pallet": "팔레트"}
COLOR = {"Blue": "파랑", "Green": "초록", "Metal": "금속", "S": "소", "M": "중", "L": "대"}
CARRIER = re.compile(r"Pallet|Box", re.I)                     # 위에 다른 재료를 싣는 것(팔레트·상자)
PICKER = re.compile(r"PickNPlace|PickAndPlace|Palletizer|Gantry|TwoAxis|ThreeAxis", re.I)
SORTER = re.compile(r"Pusher|StopBlade|PopUpWheelSorter|PivotArmSorter|ChainTransfer|Diverter|Turntable", re.I)
CRANE = re.compile(r"StackerCrane|Stacker|Crane", re.I)
POSITIONER = re.compile(r"Positioning|Positioner|Clamp", re.I)          # 위치 결정기 — 집게와 같이 결합하는 자리
OPS = {"picker": ("combine", "move", "none"), "sorter": ("sort", "pass"), "store": ("store", "pass"), "machine": ("base", "lid")}


def _ko(n: str) -> str:
    for k in sorted(KO, key=len, reverse=True):
        if n.startswith(k):
            rest = n[len(k):]
            return KO[k] + (" " + COLOR.get(rest, rest) if rest else "")
    return n


# Factory IO 화면에 나오는 아이템 이름 그대로(Emitter의 Part to Emit · Base to Emit 메뉴) — 사용자: "이렇게 이름이 다 있는데. 자꾸 뭉뚱그려서 쳐 써놓냐고"
FIO_NAME = {"None": "None", "BoxS": "Box (S)", "BoxM": "Box (M)", "BoxL": "Box (L)", "PalletizingBox": "Palletizing Box",
            "RawMaterialBlue": "Blue Raw Material", "RawMaterialGreen": "Green Raw Material", "RawMaterialMetal": "Metal Raw Material",
            "ProductBaseBlue": "Blue Product Base", "ProductBaseGreen": "Green Product Base", "ProductBaseMetal": "Metal Product Base",
            "ProductLidBlue": "Blue Product Lid", "ProductLidGreen": "Green Product Lid", "ProductLidMetal": "Metal Product Lid",
            "StackableBox": "Stackable Box", "Pallet": "Pallet", "SquarePallet": "Square Pallet"}


def fio(n: str) -> str:
    return FIO_NAME.get(n, re.sub(r"(?<=[a-z])(?=[A-Z])", " ", n))


def _items_name(names: list[str]) -> str:
    """아이템 코드들 → 'Blue Raw Material · Green Raw Material · Metal Raw Material' (하나씩, 묶지 않는다)"""
    return " · ".join(fio(n) for n in names)


def material_of(em: dict, settings: dict | None, plan: dict | None = None) -> dict:
    """Emitter 하나가 내는 것 → {name(Factory IO 이름 그대로 하나씩), items(그 이름 목록), parts[], bases[], carrier …}"""
    it = next((x for x in (settings or {}).get("items") or [] if x.get("kind") == "emitter" and x.get("key") and x["key"] == em.get("key")), None)
    parts = [p for p in (it or {}).get("parts") or [] if p != "None"]
    bases = [b for b in (it or {}).get("bases") or [] if b != "None"]
    scene_items = {"parts": parts, "bases": bases}
    if plan and (plan.get("parts") is not None or plan.get("bases") is not None):   # 흐름도에서 바꿔 둔 재료(아직 장면에 안 넣었을 수 있다)
        parts = [p for p in plan.get("parts") or [] if p != "None"]
        bases = [b for b in plan.get("bases") or [] if b != "None"]
    if bases and parts:                                       # 받침 위에 부품을 얹어 내보냄
        names = [f"{fio(b)} + {fio(p)}" for b in bases for p in parts]
    else:
        names = [fio(n) for n in (parts or bases)]
    name = " · ".join(names)
    if not name:                                              # 설정을 못 읽으면 태그 이름
        name = (em["tags"][0]["name"].split(" | ")[0] if em.get("tags") else "재료")
        names = [name]
    return {"name": name, "kind": name.split(" ")[0], "colors": [], "items": names, "codes": parts or bases, "parts": parts, "bases": bases, "scene_items": scene_items,
            "planned": sorted(parts) != sorted(scene_items["parts"]) or sorted(bases) != sorted(scene_items["bases"]),
            "carrier": bool(bases) and not parts or bool(parts) and all(CARRIER.search(p) for p in parts)}


def _mkind(q: dict) -> str:
    """가공기가 만드는 것: 설비 이름(구역)에 Lid → lid · Base → base (Factory IO 가공기는 Raw Material을 같은 색의 Product Base나 Product Lid로 깎는다)"""
    g = _pname(q)
    if re.search(r"lid|뚜껑", g, re.I):
        return "lid"
    return "base"


def _stage_at(m: dict, k: int) -> dict:
    cur = m["stages"][0]
    for st in m["stages"]:
        if st["at"] <= k:
            cur = st
    return cur


def short_name(items: list[str]) -> str:
    """재료 이름 하나(사용자: "재료 이름하나만 쓰고 … 뭔 글을 저렇게 주저리주저리") — 색만 다른 것은 Factory IO 이름에서 색을 뗀 하나로:
    Blue/Green/Metal Raw Material → 'Raw Material', … Base + … Lid → 'Product Base + Product Lid', Pallet + (…) → 'Pallet + Product Base + Product Lid'"""
    out = []
    for x in items:
        y = re.sub(r"\b(Blue|Green|Metal) ", "", x).replace("(", "").replace(")", "")
        if y not in out:
            out.append(y)
    return " · ".join(out)


def _st(at: int, items: list[str]) -> dict:
    return {"at": at, "items": list(items), "name": " · ".join(items)}


def _machine(items: list[str], kind: str) -> list[str]:
    word = "Product Lid" if kind == "lid" else "Product Base"
    return [re.sub(r"Raw Material", word, x) for x in items]


def _color(x: str) -> str:
    m = re.match(r"(Blue|Green|Metal)\b", x)
    return m.group(1) if m else ""


def _combine(onto: list[str], pick: list[str]) -> list[str]:
    """결합: 같은 색끼리 짝(Blue Product Base + Blue Product Lid) — 색이 없으면 차례로 '+'"""
    out, used = [], set()
    for o in onto:
        p = next((x for x in pick if x not in used and _color(x) and _color(x) == _color(o)), None)
        if p:
            used.add(p)
            out.append(f"{p} + {o}" if "Base" in p and "Lid" in o else f"{o} + {p}")      # 아래(Base)가 먼저
        else:
            out.append(o)
    rest = [x for x in pick if x not in used]
    if rest and len(out) == len(onto) and not used:
        return [f"{' · '.join(onto)} + {' · '.join(rest)}"]
    return out + [f"+ {x}" for x in rest] if rest and used else out


def _stages(parts: list, mats: list, nodes: list) -> None:
    """재료마다 길을 따라 아이템 이름이 바뀌는 곳 stages[{at, items, name}] + 한 일 story — 가공기(Raw Material → 같은 색 Product Base/Lid)
    · 결합(Blue Product Base + Blue Product Lid) · 싣기(Pallet + …) · 창고 · 끝. 이름은 Factory IO 이름 그대로."""
    by = {m["id"]: m for m in mats}
    for m in mats:
        items = list(m.get("items") or [m["name"]])
        if m.get("parent") and m["parent"] in by:               # 갈래 = 갈라진 자리의 부모 아이템 그대로
            par = by[m["parent"]]
            nd = next((n for n in nodes if n["part"] == m.get("branch_of")), None)
            t = next((t for t in (nd or {}).get("mats") or [] if t["mat"] == par["id"]), None)
            items = list((_stage_at(par, t["at"]) if t else par["stages"][0])["items"])
        m["stages"] = [_st(0, items)]
        m["story"] = []
        for k, i in enumerate(m["parts"]):
            q = parts[i]
            if re.search(r"MachiningCenter", q["prefab"]):
                nd = next((n for n in nodes if n["part"] == i and n["kind"] == "machine"), None)
                kd = (nd or {}).get("op") or _mkind(q)
                new = _machine(m["stages"][-1]["items"], kd)
                m["stages"].append(_st(k, new))
                m["story"].append(f"{_pname(q)}: → {' · '.join(new)}")
    pk = sorted((n for n in nodes if n["kind"] == "picker" and n["op"] in ("combine", "move") and n.get("pick") and n.get("onto")),
                key=lambda n: 0 if n["op"] == "combine" else 1)
    for n in pk:
        mp, mo = by[n["pick"]], by[n["onto"]]
        a, b = _stage_at(mp, n["pick_at"])["items"], _stage_at(mo, n["onto_at"])["items"]
        if n["op"] == "combine":
            new = _combine(b, a)
            mp["story"].append(f"{n['name']}: {' · '.join(b)} 위에 결합")
            mo["story"].append(f"{n['name']}: 결합 → {' · '.join(new)}")
        else:
            new = [f"{x} + ({' · '.join(a)})" for x in b]
            mp["story"].append(f"{n['name']}: {' · '.join(b)}에 실림")
            mo["story"].append(f"{n['name']}: → {' · '.join(new)}")
        mo["stages"] = sorted([s_ for s_ in mo["stages"] if s_["at"] != n["onto_at"]] + [_st(n["onto_at"], new)], key=lambda s_: s_["at"])
        for k, i in enumerate(mo["parts"]):                    # 받는 줄에서 결합 뒤의 가공기는 바뀐 아이템으로 다시
            if k > n["onto_at"] and re.search(r"MachiningCenter", parts[i]["prefab"]):
                pass
    for m in mats:                                            # 결합·싣기로 부모가 바뀐 뒤 갈래의 처음 아이템을 다시
        if m.get("parent") and m["parent"] in by:
            par = by[m["parent"]]
            nd = next((n for n in nodes if n["part"] == m.get("branch_of")), None)
            t = next((t for t in (nd or {}).get("mats") or [] if t["mat"] == par["id"]), None)
            if t:
                m["stages"][0] = _st(0, _stage_at(par, t["at"])["items"])
    for n in nodes:
        if n["kind"] == "store" and n["op"] == "store":
            for t in n["mats"]:
                m = by.get(t["mat"])
                if m and (m["cut"] is None or t["at"] <= m["cut"]):
                    m["story"].append(f"{n['name']}에 적재")
    for m in mats:
        if m.get("ship"):                                       # 출하 = 그 창고에 넣은 것
            nd = next((n for n in nodes if n["part"] == m["ship_from"]), None)
            got = [_stage_at(by[t["mat"]], t["at"])["items"] for t in (nd or {}).get("mats") or [] if t["mat"] in by and not by[t["mat"]].get("ship")]
            what = max(got, key=lambda g: len(" ".join(g))) if got else ["적재품"]
            m["stages"] = [_st(0, what)]
            m["name"] = f"출하: {' · '.join(what)}"
        if m["end"] is not None:
            m["story"].append(f"{_pname(parts[m['end']])}(Remover)로")
        for st in m["stages"]:
            st["short"] = short_name(st["items"])
        m["short"] = m["stages"][-1]["short"]
        m["final"] = m["stages"][-1]["name"]
        first = m["stages"][0]["name"]
        m["title"] = m["name"] if m.get("ship") else first if m["final"] == first else f"{first} → {m['final']}"


def _pname(p: dict) -> str:
    return p["tags"][0]["name"].split(" | ")[0] if p.get("tags") else p["prefab"]


STATION = re.compile(r"MachiningCenter|StackerCrane|Elevator|Palletizer", re.I)


def _dest(parts: list, path: list[int], end) -> str:
    """갈래 줄이 가는 곳을 한마디로: 지나가는 가공기·창고 → 끝의 Remover → 마지막 설비 (사용자: "어떤재료의 흐름인지 알수가 없잖아")"""
    st = next((parts[i] for i in path if STATION.search(parts[i]["prefab"])), None)
    if st:
        return _pname(st)
    if end is not None:
        return _pname(parts[end])
    if not path:
        return "?"
    q = parts[path[-1]]
    return q["tags"][0]["name"].replace(" | ", " ") if q.get("tags") else q["prefab"]


def _manual(m: dict, idx: list[int], parts: list) -> dict:
    """사용자가 직접 그린 길(설비 번호 차례)로 재료 줄을 바꾼다 — 첫 설비가 Emitter면 거기서 시작, 마지막이 Remover면 거기서 끝"""
    idx = [i for i in idx if 0 <= i < len(parts)]
    if idx and parts[idx[0]]["prefab"] == "Emitter":
        m["emitter"], m["emitters"] = idx[0], [idx[0]]
        idx = idx[1:]
    end = idx.pop() if idx and parts[idx[-1]]["prefab"] == "Remover" else None
    m.update({"parts": idx, "end": end, "stop": "직접 그린 흐름", "alts": [], "manual": True})
    return m


def _first_conv(layout: dict, em: dict):
    convs = [p for p in layout["parts"] if _is_conv(p) or p["prefab"] in PASS]
    st = min(convs, key=lambda p: _seg_dist((em["x"], em["z"]), p), default=None)
    return st if st and _seg_dist((em["x"], em["z"]), st) <= 2.0 else None


def walk(layout: dict, start: dict, d0, links: dict) -> dict:
    """start에서 따라간다. links = {설비 번호 a: 설비 번호 b} — 길이 a에 닿으면 b로 넘어간다(사용자가 그은 선).
    b가 컨베이어·지나가는 설비가 아니면(창고·가공기·집게 …) 거기서 끝(그 설비로 들어감) → {parts, end, stop, alts, used[a…]}"""
    parts = layout["parts"]
    route, used, alts, stop, end = [], [], [], "", None
    cur, d = start, d0
    for _ in range(12):
        w = _walk(layout, cur, d, None)
        seq = w["parts"]
        k = next((n for n, i in enumerate(seq) if i in links and links[i] not in route and links[i] not in seq[:n + 1]), None)
        if k is None:
            route += [i for i in seq if i not in route]
            alts += w["alts"]
            stop, end = w["stop"], w["end"]
            break
        a, b = seq[k], links[seq[k]]
        route += [i for i in seq[:k + 1] if i not in route]
        alts += [x for x in w["alts"] if x[0] in seq[:k + 1]]
        used.append(a)
        nb = parts[b]
        if not (_is_conv(nb) or nb["prefab"] in PASS):
            route.append(b)
            stop, end = f"{_pname(nb)}(으)로 들어갑니다 — 그은 선", None
            break
        cur = nb
        d = (nb["fx"], nb["fz"]) if nb.get("len") else (nb["x"] - parts[a]["x"], nb["z"] - parts[a]["z"])
    else:
        stop = "그은 선이 너무 많이 이어집니다"
    return {"parts": route, "end": end, "stop": stop, "alts": alts, "used": used}


CARRIER_PT = re.compile(r"Turntable|Sorter|Transfer|Elevator|RollerStop|Scale", re.I)      # 길이 없는 '부품이 타는 설비'


def carrier_graph(layout: dict) -> dict:
    """부품이 타는 설비(컨베이어 · 턴테이블 · 분류기 …)끼리 **맞닿아 있는가** → {설비 번호(글): [이웃 번호 …]} — 방향은 따지지 않는다.
    사용자가 길에서 떨어진 창고를 골랐을 때 흐름도가 그 도크까지 실제 설비를 따라가는 길을 찾는 데 쓴다(사용자: "저렇게 그냥 선만 이어놓으면 알아서 되나?").
    맞닿음 = 두 설비의 축 선분(길이 없는 것은 점) 사이 거리 ≤ 반지름 합 + 0.6 m. 반지름: 곧은 컨베이어 0 · 턴테이블·곡선 1.35 · 그 밖의 점 설비 0.9. **어림이다.**"""
    parts = layout.get("parts") or []
    cs = [p for p in parts if _is_conv(p) or p.get("prefab") in PASS or CARRIER_PT.search(p.get("prefab") or "")]
    cs = [p for p in cs if "MachiningCenter" not in (p.get("prefab") or "")]

    def seg(p):
        h = (p.get("len") or 0) / 2
        return (p["x"] - p.get("fx", 0) * h, p["z"] - p.get("fz", 0) * h), (p["x"] + p.get("fx", 0) * h, p["z"] + p.get("fz", 0) * h)

    def rad(p):
        if p.get("len"):
            return 0.0
        return 1.35 if re.search(r"Turntable|Curved", p.get("prefab") or "", re.I) else 0.9

    def pt_seg(q, a, b):
        dx, dz = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dz * dz
        t = 0 if not L2 else max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dz) / L2))
        return math.hypot(q[0] - (a[0] + t * dx), q[1] - (a[1] + t * dz))

    out: dict = {}
    segs = [(p, seg(p), rad(p)) for p in cs]
    for n, (p, (a, b), r) in enumerate(segs):
        for q, (c, d), r2 in segs[n + 1:]:
            if abs((p.get("y") or 0) - (q.get("y") or 0)) > 0.6:                 # 다른 층
                continue
            dist = min(pt_seg(a, c, d), pt_seg(b, c, d), pt_seg(c, a, b), pt_seg(d, a, b))
            if dist <= r + r2 + 0.6:
                out.setdefault(str(p["i"]), []).append(q["i"])
                out.setdefault(str(q["i"]), []).append(p["i"])
    return out


def ship_start(layout: dict, crane: dict):
    """창고에서 나가는 첫 컨베이어(그은 선이 없을 때): 크레인 곁의 로딩 컨베이어(도크 — 양쪽으로 도는 것) → 없으면 flowrules.crane_geom의 도크 →
    없으면 4 m 안의 길이 있는 컨베이어. 나가는 끝이 크레인 쪽이면 방향을 뒤집은 사본을 준다(도크는 들일 때·내보낼 때 거꾸로 돈다)."""
    parts = layout["parts"]
    docks = [c for c in parts if "Loading" in c["prefab"] and math.hypot(c["x"] - crane["x"], c["z"] - crane["z"]) <= 3.0]
    st = min(docks, key=lambda c: math.hypot(c["x"] - crane["x"], c["z"] - crane["z"])) if docks else None
    if st is None:
        try:
            import flowrules
            g = flowrules.crane_geom(layout, {"part": crane["i"]})
            st = g and g["dock_part"]
        except Exception:  # noqa: BLE001
            st = None
    if st is None:
        cs = [c for c in parts if _is_conv(c) and c.get("len") and _seg_dist((crane["x"], crane["z"]), c) <= 4.0]
        st = min(cs, key=lambda c: _seg_dist((crane["x"], crane["z"]), c)) if cs else None
    if st is None:
        return None
    e = _ends(st)
    if e and math.hypot(e[1][0] - crane["x"], e[1][1] - crane["z"]) < math.hypot(e[0][0] - crane["x"], e[0][1] - crane["z"]):
        st = {**st, "fx": -st["fx"], "fz": -st["fz"]}
    elif not e:                                               # 길이를 모르는 도크: 크레인 반대쪽을 앞으로
        dx, dz = st["x"] - crane["x"], st["z"] - crane["z"]
        n = math.hypot(dx, dz) or 1.0
        if dx * st["fx"] + dz * st["fz"] < 0:
            st = {**st, "fx": -st["fx"], "fz": -st["fz"]}
        st = {**st, "_away": (dx / n, dz / n)}
    return st


def ship_line(layout: dict, a: int, b: int | None, links: dict, n: int, name: str = "") -> dict:
    parts = layout["parts"]
    cr = parts[a]
    st = parts[links[a]] if a in links else ship_start(layout, cr)
    nm = name or f"출하 · {_pname(cr)}"
    base = {"id": f"ship{n}", "ship": True, "ship_from": a, "ship_to": b, "emitter": a, "emitters": [a], "name": nm, "carrier": True, "bases": ["Pallet"]}
    if st is None:
        return {**base, "parts": [], "end": None, "stop": "창고에서 나가는 컨베이어를 못 찾았습니다 — [✏ 선 긋기]로 창고에서 첫 컨베이어로 선을 그으세요", "alts": [], "used": []}
    w = walk(layout, st, (st["fx"], st["fz"]) if st.get("len") else st.get("_away") or (st["x"] - cr["x"], st["z"] - cr["z"]), links)
    route, end, stop = [i for i in w["parts"] if i != a], w["end"], w["stop"]
    if b is not None:
        if b in route:                                         # 도착지가 길 위(컨베이어·창고) → 거기서 끊는다
            route = route[: route.index(b) + 1]
            end, stop = None, f"도착: {_pname(parts[b])}"
        elif parts[b]["prefab"] == "Remover" and end == b:
            stop = f"도착: {_pname(parts[b])}"
        else:                                                  # 길 끝 곁의 창고·Remover면 거기로 들어간다
            last = parts[route[-1]] if route else st
            le = _ends(last)
            lx, lz = le[1] if le else (last["x"], last["z"])
            if math.hypot(parts[b]["x"] - lx, parts[b]["z"] - lz) <= 3.0:
                if parts[b]["prefab"] == "Remover":
                    end = b
                else:
                    route.append(b)
                    end = None
                stop = f"도착: {_pname(parts[b])}"
            else:
                stop = f"도착지 {_pname(parts[b])}까지 길이 이어지지 않습니다 — [✏ 선 긋기]로 경유할 컨베이어를 이으세요 ({w['stop']})"
    return {**base, "parts": route, "end": end, "stop": stop, "alts": w["alts"], "used": w["used"]}


def _near_on(layout: dict, path: list[int], pt, reach: float):
    """path의 설비 가운데 pt에서 reach 안의 가장 가까운 것 → (거리, 순번) 또는 None"""
    parts = layout["parts"]
    best = None
    for n, i in enumerate(path):
        p = parts[i]
        if not (_is_conv(p) or p["prefab"] in PASS):
            continue
        dd = _seg_dist(pt, p)
        if dd <= reach and (best is None or dd < best[0]):
            best = (dd, n)
    return best


def build(layout: dict, settings: dict | None = None, cfg: dict | None = None) -> dict:
    """→ {materials[{id, emitter, name, carrier, parts, end, stop, color, merge(결합돼 이어가는 재료 id), cut(결합·싣기로 끝난 순번)}],
         nodes[{part, key, kind picker|sorter|store, label, name, op, options, mats[{mat, at}], to[x, z], branch{parts}|None, auto}],
         links[{a, b, ai, bi, used}], text}"""
    cfg = cfg or {}
    parts = layout["parts"]
    by_key = {p["key"]: p["i"] for p in parts if p.get("key")}
    links = {}
    for ln in cfg.get("links") or []:
        a, b = by_key.get(ln.get("a")), by_key.get(ln.get("b"))
        if a is not None and b is not None and a != b:
            links[a] = b
    ops = dict(cfg.get("ops") or {})
    mats = []
    used = set()
    for em in [p for p in parts if p["prefab"] == "Emitter"]:
        m = material_of(em, settings, (cfg.get("items") or {}).get(em.get("key") or ""))
        if em["i"] in links:                                   # Emitter에서 그은 선 = 거기서 시작
            st = parts[links[em["i"]]]
            used.add(em["i"])
        else:
            st = _first_conv(layout, em)
        if not st:
            mats.append({"id": f"m{em['i']}", "emitter": em["i"], **m, "parts": [], "end": None, "stop": "Emitter 곁에 컨베이어가 없습니다 — 선을 그어 이으세요", "alts": []})
            continue
        w = walk(layout, st, (st["fx"], st["fz"]) if st.get("len") else (em["fx"], em["fz"]), links)
        used.update(w["used"])
        mats.append({"id": f"m{em['i']}", "emitter": em["i"], **m, "parts": w["parts"], "end": w["end"], "stop": w["stop"], "alts": w["alts"]})
    # 같은 컨베이어에서 나오는 같은 재료는 한 줄로(Emitter 여럿)
    seen, uniq = {}, []
    for m in mats:
        k = (tuple(m["parts"][:2]), m["name"])
        if m["parts"] and k in seen:
            seen[k]["emitters"].append(m["emitter"])
            continue
        m["emitters"] = [m["emitter"]]
        seen[k] = m
        uniq.append(m)
    mats = uniq
    # 사용자가 직접 그린 길(사용자: "유저가 임의로 선을 긋거나 이을수 있게 … 시스템이 멋대로 그려놓은거 말고 편집을 입맛대로"):
    # cfg.routes{재료 id: [설비 key …]} = 그 줄을 이 차례로 · cfg.custom[{name, items{parts, bases}, parts[key …]}] = 새로 그린 흐름(id u0, u1 …)
    routes = {k: [by_key[x] for x in v if x in by_key] for k, v in (cfg.get("routes") or {}).items()}
    for m in mats:
        if m["id"] in routes:
            _manual(m, routes[m["id"]], parts)
    for n, c in enumerate(cfg.get("custom") or []):
        its = (c.get("items") or {})
        nm = c.get("name") or _items_name((its.get("parts") or []) or (its.get("bases") or [])) or f"새 흐름 {n + 1}"
        pl = its.get("parts") or []
        m = {"id": f"u{n}", "custom": n, "emitter": None, "emitters": [], "name": nm, "kind": nm.split(" ")[0], "colors": [], "items": pl or its.get("bases") or [],
             "parts": [], "bases": its.get("bases") or [], "carrier": bool(its.get("bases")) and not pl or bool(pl) and all(CARRIER.search(x) for x in pl), "end": None, "stop": "", "alts": []}
        _manual(m, [by_key[x] for x in c.get("parts") or [] if x in by_key], parts)
        if m["emitter"] is not None and not (its.get("parts") or its.get("bases")):     # Emitter에서 시작했고 재료를 안 골랐으면 그 Emitter의 재료
            mt = material_of(parts[m["emitter"]], settings, (cfg.get("items") or {}).get(parts[m["emitter"]].get("key") or ""))
            m.update({k: mt[k] for k in ("kind", "colors", "items", "codes", "bases", "carrier")})
            if not c.get("name"):
                m["name"] = mt["name"]
        mats.append(m)
    # 출하 라인(사용자: "출하라인은 적재소(warehouse, stacker 등)를 시작점으로 경유 장비·시설(컨베이어)를 걸쳐서 도착지를 또다른 적재소나, remover, 또다른 컨베이어 밸트 같은곳으로"):
    # cfg.ships[{from: 창고 key, to: 도착 설비 key, name}] — 길 = 창고에서 그은 선(없으면 창고 곁에서 창고 반대쪽으로 나가는 컨베이어)부터 따라가기(그은 선을 거침) → 도착지에서 끊는다.
    for n, sh in enumerate(cfg.get("ships") or []):
        a, b = by_key.get(sh.get("from")), by_key.get(sh.get("to"))
        if a is None:
            continue
        mats.append(ship_line(layout, a, b, links, n, sh.get("name") or ""))
        used.update(mats[-1].pop("used", []))
    for n, m in enumerate(mats):
        m["color"] = n % 6
        m["merge"], m["cut"] = None, None

    nodes, done = [], set()
    # 분류 설비: 길 위·곁 → 분류함 / 그냥 지나감. 분류해 보낸 갈래 줄 위의 분류 설비도 차례로(세 겹까지)
    for _round in range(3):
      extra = []
      for q in parts:
        if q["i"] in done or not SORTER.search(q["prefab"]) or PICKER.search(q["prefab"]):
            continue
        reach = 2.4 if re.search(r"Pusher", q["prefab"]) else 1.5
        touch = []
        for m in mats:
            hit = _near_on(layout, m["parts"], (q["x"], q["z"]), reach)
            if hit:
                touch.append({"mat": m["id"], "at": hit[1], "d": hit[0]})
        if not touch:
            continue
        done.add(q["i"])
        touch.sort(key=lambda t: t["d"])
        m = next(x for x in mats if x["id"] == touch[0]["mat"])
        at = m["parts"][touch[0]["at"]]
        auto = "sort" if re.search(r"Pusher|Sorter|ChainTransfer|Diverter", q["prefab"]) else "pass"
        op = ops.get(q.get("key") or "", auto)
        if op not in OPS["sorter"]:
            op = auto
        # 분류해 보낼 곳: 푸셔는 밀어내는 쪽(줄 너머), 줄 위 분류기는 거기서 갈라지는 컨베이어
        c = parts[at]
        e = _ends(c)
        if e:
            (ax, az), (bx, bz) = e
            L2 = (bx - ax) ** 2 + (bz - az) ** 2
            t = max(0.0, min(1.0, ((q["x"] - ax) * (bx - ax) + (q["z"] - az) * (bz - az)) / L2)) if L2 else 0.0
            px, pz = ax + (bx - ax) * t, az + (bz - az) * t
        else:
            px, pz = c["x"], c["z"]
        dd = math.hypot(px - q["x"], pz - q["z"])
        if dd > 0.35:
            ux, uz = (px - q["x"]) / dd, (pz - q["z"]) / dd
        else:                                                  # 줄 위: 흐름의 옆쪽(오른쪽)으로 어림
            fx, fz = (c["fx"], c["fz"])
            ux, uz = fz, -fx
        to = [round(px + ux * 1.6, 2), round(pz + uz * 1.6, 2)]
        br = None
        main = sorted({i for x in mats for i in x["parts"]})
        taken = {i for x in extra for i in x["parts"]}
        cands = [j for (jn, j) in m["alts"] if jn in (at, q["i"])]
        if not cands:                                          # 보내는 쪽 끝 가까이에서 들어가는 컨베이어
            cands = [p["i"] for p in parts if _is_conv(p) and p["i"] not in main and _ends(p) and math.hypot(_ends(p)[0][0] - to[0], _ends(p)[0][1] - to[1]) <= 1.8]
        for j in cands:
            b = flowauto.branch(layout, main, j, at, loose=True)
            if b and (b["end"] is not None or sum(parts[i].get("len") or 0 for i in b["parts"] if i != q["i"] and i not in main and i not in taken) >= 1.0):
                br = {"parts": b["parts"], "end": b["end"], "joins": b["joins"], "text": b["text"]}
                break
        if op == "sort" and br:                                # 분류해 보낸 쪽 = 같은 재료의 갈래 줄(그 뒤의 집게·창고가 이 줄도 본다)
            extra.append({"id": f"{m['id']}s{q['i']}", "emitter": m["emitter"], "emitters": m["emitters"], "name": m.get("root", m["name"]), "dest": _dest(parts, br["parts"], br["end"]), "root": m.get("root", m["name"]), "parts": [i for i in br["parts"]], "carrier": m["carrier"],
                          "bases": m["bases"], "end": br["end"], "stop": "", "alts": [], "color": m["color"], "branch_of": q["i"], "parent": m["id"], "merge": None, "cut": None})
        nodes.append({"part": q["i"], "key": q.get("key"), "kind": "sorter", "label": "분류" if "Pusher" not in q["prefab"] else "푸셔", "name": _pname(q), "prefab": q["prefab"],
                      "op": op, "auto": auto, "options": list(OPS["sorter"]), "mats": touch[:3], "at": [round(px, 2), round(pz, 2)], "to": to, "branch": br})
      mats += extra
      if not extra:
          break
    for m in mats:                                            # 직접 그린 갈래 줄
        if m["id"] in routes and not m.get("manual"):
            _manual(m, routes[m["id"]], parts)
    for m in mats:
        m["hidden"] = m["id"] in set(cfg.get("hidden") or [])
    # 집게: 두 재료의 길에 닿으면 결합(부품 + 부품) / 이동(부품 → 팔레트·상자), 하나뿐이면 옮기기만
    for q in parts:
        if not PICKER.search(q["prefab"]):
            continue
        touch = []
        for m in mats:
            if m.get("custom") is not None and not m.get("codes") and not (m.get("items") and m["items"] != [m["name"]]):
                continue                                       # 재료를 안 고른 직접 그린 흐름은 결합·싣기에 끼우지 않는다
            hit = _near_on(layout, m["parts"], (q["x"], q["z"]), 3.2)
            if hit:
                touch.append({"mat": m["id"], "at": hit[1], "d": hit[0]})
        if not touch:
            continue
        touch.sort(key=lambda t: t["d"])
        by = {m["id"]: m for m in mats}
        touch = [t for n, t in enumerate(touch) if all(by[t["mat"]].get("parent") != by[u["mat"]]["id"] or t["at"] > 0 for u in touch[:n])]
        # 두 재료가 닿으면: 받침(팔레트·상자)이거나 길이 더 긴 쪽이 받는 쪽(onto) — 놓는 재료(pick)는 거기서 끝나 받는 쪽에 실려 간다
        onto = pick = None
        rem = lambda t: len(by[t["mat"]]["parts"]) - 1 - t["at"]          # noqa: E731  닿은 자리 뒤로 남은 길
        if len({t["mat"] for t in touch}) >= 2:
            car = [t for t in touch if by[t["mat"]]["carrier"]]
            non = [t for t in touch if not by[t["mat"]]["carrier"]]
            if car and non:                                    # 부품 → 팔레트·상자 위로(싣기)
                onto, pick = max(car, key=rem), min(non, key=lambda t: (t["d"], rem(t)))
            else:                                              # 부품 + 부품: 더 멀리 가는 줄이 받는 쪽, 거기서 끝나는 줄이 놓는 쪽
                onto = max(touch, key=lambda t: (rem(t), -t["d"]))
                pick = min((t for t in touch if t["mat"] != onto["mat"]), key=lambda t: (rem(t), t["d"]))
        auto = ("move" if by[onto["mat"]]["carrier"] else "combine") if onto else "none"
        op = ops.get(q.get("key") or "", auto)
        if op not in OPS["picker"]:
            op = auto
        nodes.append({"part": q["i"], "key": q.get("key"), "kind": "picker", "label": "집게", "name": _pname(q), "op": op, "auto": auto, "options": list(OPS["picker"]) if onto else ["none"],
                      "mats": touch[:4], "onto": onto and onto["mat"], "pick": pick and pick["mat"], "onto_at": onto and onto["at"], "pick_at": pick and pick["at"]})
    # 창고(스태커 크레인): 길이 닿는 곳 → 적재
    for q in parts:
        if not CRANE.search(q["prefab"]):
            continue
        g = None
        try:
            import flowrules
            g = flowrules.crane_geom(layout, {"part": q["i"]})
        except Exception:  # noqa: BLE001
            g = None
        dock = g["dock_part"]["i"] if g else None
        touch = []
        dp = parts[dock] if dock is not None else None
        for m in mats:
            if dock is not None and dock in m["parts"]:
                touch.append({"mat": m["id"], "at": m["parts"].index(dock), "d": 0.0})
                continue
            hd = dp and _near_on(layout, m["parts"], (dp["x"], dp["z"]), 2.5)
            if hd:
                touch.append({"mat": m["id"], "at": hd[1], "d": hd[0]})
                continue
            hit = _near_on(layout, m["parts"], (q["x"], q["z"]), 3.0)
            if hit or q["i"] in m["parts"]:
                touch.append({"mat": m["id"], "at": hit[1] if hit else m["parts"].index(q["i"]), "d": hit[0] if hit else 0.0})
        if not touch:
            continue
        touch.sort(key=lambda t: t["d"])
        op = ops.get(q.get("key") or "", "store")
        if op not in OPS["store"]:
            op = "store"
        nodes.append({"part": q["i"], "key": q.get("key"), "kind": "store", "label": "창고", "name": _pname(q), "op": op, "auto": "store", "options": list(OPS["store"]), "mats": touch[:12], "dock": dock})      # 예전엔 4줄까지 — 셀 2의 팔레트 줄이 잘려 그 길에 '적재'가 안 떴다

    # 결합·싣기 → 놓는 재료는 그 자리에서 끝(cut)나고 받는 재료의 줄에 '실려' 이어진다(merge)
    by = {m["id"]: m for m in mats}
    for nd in nodes:
        if nd["kind"] == "picker" and nd["op"] in ("combine", "move") and nd["onto"] and nd["pick"]:
            mp, mo = by[nd["pick"]], by[nd["onto"]]
            mp["cut"] = nd["pick_at"] if mp["cut"] is None else min(mp["cut"], nd["pick_at"])
            mp["merge"] = {"into": mo["id"], "from": nd["onto_at"], "at": nd["part"], "op": nd["op"]}
    for m in mats:
        m.pop("alts", None)
    out_links = [{"a": parts[a].get("key"), "b": parts[b].get("key"), "ai": a, "bi": b, "used": a in used} for a, b in links.items()]
    for q in parts:                                           # 가공기: 원료를 무엇으로 깎는지(베이스·뚜껑) — 흐름도에서 바꾼다
        if not re.search(r"MachiningCenter", q["prefab"]):
            continue
        touch = [{"mat": m["id"], "at": m["parts"].index(q["i"]), "d": 0.0} for m in mats if q["i"] in m["parts"]]
        if not touch:
            continue
        auto = _mkind(q)
        op = ops.get(q.get("key") or "", auto)
        if op not in OPS["machine"]:
            op = auto
        nodes.append({"part": q["i"], "key": q.get("key"), "kind": "machine", "label": "가공", "name": _pname(q), "op": op, "auto": auto, "options": list(OPS["machine"]), "mats": touch})
    _stages(parts, mats, nodes)
    for n, m in enumerate(mats):                              # 재료·갈래·출하 줄마다 다른 색(10가지)
        m["color"] = n % 10
        if m["parts"] and not m.get("dest"):
            m["dest"] = _dest(parts, m["parts"][: (m["cut"] + 1) if m["cut"] is not None else None], m["end"])
    places = [{"i": p["i"], "key": p.get("key"), "name": _pname(p), "kind": "store" if CRANE.search(p["prefab"]) else "remover"}
              for p in parts if p.get("key") and (CRANE.search(p["prefab"]) or p["prefab"] == "Remover")]
    for pl in places:                                         # 창고마다 도크(팔레트를 받는 컨베이어) — 흐름도가 그 창고까지 **실제 설비를 따라** 가는 길을 찾는다(carrier_graph)
        if pl["kind"] != "store":
            continue
        try:
            import flowrules
            g = flowrules.crane_geom(layout, {"part": pl["i"]})
            pl["dock"] = g["dock_part"]["i"] if g and g.get("dock_part") is not None else None
        except Exception:  # noqa: BLE001
            pl["dock"] = None
    ems = []
    for em in [p for p in parts if p["prefab"] == "Emitter"]:
        mt = material_of(em, settings, (cfg.get("items") or {}).get(em.get("key") or ""))
        ems.append({"i": em["i"], "key": em.get("key"), "name": _pname(em), "title": mt["name"], "parts": mt["parts"], "bases": mt["bases"],
                    "scene": mt["scene_items"], "planned": mt["planned"], "values": next((dict(x.get("values") or {}) for x in (settings or {}).get("items") or [] if x.get("kind") == "emitter" and x.get("key") == em.get("key")), {}), "mats": [m["id"] for m in mats if em["i"] in (m.get("emitters") or [m.get("emitter")])]})
    equip = [{"i": p["i"], "key": p.get("key"), "name": _pname(p), "kind": "machine" if re.search(r"MachiningCenter", p["prefab"]) else "picker" if PICKER.search(p["prefab"]) else "positioner" if POSITIONER.search(p["prefab"]) else "store" if CRANE.search(p["prefab"])
              else "sorter" if SORTER.search(p["prefab"]) else "end"} for p in parts
             if re.search(r"MachiningCenter|Remover", p["prefab"]) or PICKER.search(p["prefab"]) or POSITIONER.search(p["prefab"]) or CRANE.search(p["prefab"]) or SORTER.search(p["prefab"])]
    res = {"materials": mats, "nodes": nodes, "links": out_links, "places": places, "emitters": ems, "equip": equip, "adj": carrier_graph(layout),
           "item_names": {k: fio(k) for k in list((settings or {}).get("part_names") or []) + list((settings or {}).get("base_names") or [])},
           "part_names": list((settings or {}).get("part_names") or []), "base_names": list((settings or {}).get("base_names") or [])}
    res["cfg"] = cfg
    res["text"] = text(layout, res)
    return res


OP_KO = {"combine": "결합", "move": "싣기(이동)", "none": "쓰지 않음", "sort": "분류함", "pass": "그냥 지나감", "store": "적재", "base": "Product Base로 가공", "lid": "Product Lid로 가공"}


def text(layout: dict, r: dict) -> str:
    """AI에게 줄 글 — 재료마다 지나가는 설비와 집게·분류·창고에서 할 일"""
    parts = layout["parts"]
    by = {m["id"]: m for m in r["materials"]}
    rows = ["[재료 흐름 — 사용자가 배치도에서 정한 것(Emitter의 재료가 지나가는 차례)]"]
    for m in r["materials"]:
        path = m["parts"][: (m["cut"] + 1) if m["cut"] is not None else None]
        src = f"출하 라인 — 창고 {_pname(parts[m['ship_from']])}에서 시작" + (f", 도착지 {_pname(parts[m['ship_to']])}" if m.get("ship_to") is not None else "") if m.get("ship") else f"Emitter {', '.join(_pname(parts[e]) for e in m['emitters'])}"
        rows.append(f"- {m['title']} ({src}" + (f"; 한 일: {' → '.join(m['story'])}" if m.get("story") else "") + "): " + " → ".join(dict.fromkeys(_pname(parts[i]) for i in path))
                    + (f" ⇒ {OP_KO[m['merge']['op']]}되어 '{by[m['merge']['into']]['name']}'와 함께 감" if m["merge"] else "")
                    + (f" → {_pname(parts[m['end']])}(Remover)" if m["end"] is not None else ""))
    for nd in r["nodes"]:
        ms = ", ".join(by[t["mat"]]["name"] for t in nd["mats"])
        if nd["kind"] == "picker":
            what = (f"'{by[nd['pick']]['name']}'를 집어 '{by[nd['onto']]['name']}' 위에 {OP_KO[nd['op']]}" if nd["op"] in ("combine", "move") and nd["pick"] else OP_KO[nd["op"]])
        elif nd["kind"] == "sorter":
            what = OP_KO[nd["op"]] + (f" — 보내는 곳: {nd['branch']['text']}" if nd["op"] == "sort" and nd.get("branch") else "")
        else:
            what = OP_KO[nd["op"]]
        rows.append(f"- {nd['label']} {nd['name']} (재료: {ms}): {what}")
    for k, j in (r.get("cfg") or {}).get("joins", {}).items():
        q = next((p for p in parts if p.get("key") == k), None)
        if q and j.get("with"):
            rows.append(f"- 결합 지점 {_pname(q)} ({q['prefab']}): {OP_KO.get(j.get('op'), j.get('op'))} — 함께 할 재료: {j['with'].split('|', 1)[-1]}")
    for ln in r["links"]:
        rows.append(f"- 사용자가 그은 선: {_pname(parts[ln['ai']])} → {_pname(parts[ln['bi']])}" + ("" if ln["used"] else " (어느 재료의 길에도 닿지 않음)"))
    return "\n".join(rows)


DRIVE_T = re.compile(r"drive|rollers|\(\+\)|\brun\b|forward|sorter$", re.I)


def flow_parts(layout: dict, settings: dict | None, cfg: dict) -> set:
    """흐름도에 걸친 설비 번호 모두 — 재료 줄(자동·고친 길·새로 그린 흐름) + 재료마다 직접 그린 길(@path)"""
    r = build(layout, settings, cfg)
    ids = {i for m in r["materials"] if not m.get("hidden") for i in m["parts"]}
    by_key = {p["key"]: p["i"] for p in layout["parts"] if p.get("key")}
    for iv in (cfg.get("item_routes") or {}).values():
        for ch in (iv or {}).values():
            ids.update(by_key[k] for k in (ch or {}).get("@path") or [] if k in by_key)
    return ids


def keep_running_ops(spec: dict, layout: dict, ids: set) -> tuple[list[dict], list[str]]:
    """흐름도의 컨베이어·분류기 구동이 이유 없이 서지 않게(사용자: "흐름도에 걸쳐있는 컨베이어나 분류기류들은 이유없이 멈추게 하지 말라고 천번은 이야기 했는데"):
    흐름도 위의 벨트 구동과 분류기의 구동(롤러·(+))이 늘 켜 둠·연속 투입에도, 단계에도, 규칙에도 없으면(= 아무 데서도 켜지 않음) cont_outs에 넣는다.
    단계·규칙에서 켜는 벨트는 서는 이유(공정·병목)가 있으니 그대로(그런 벨트는 flowrules.belt_rules가 따로 맡는다). → (ops, 넣은 장치 글)"""
    import flowrules
    parts = layout.get("parts") or []
    steady = {str(d).upper() for d in (spec.get("always_on") or []) + (spec.get("cont_outs") or []) + (spec.get("start_outs") or [])
              + list((spec.get("ui") or {}).get("step_only") or [])}      # 단계에서만 켜는 출력(고장 때만 쓰는 연결 컨베이어 등)은 늘 돌리기에 넣지 않는다
    stepped = {str(d).upper() for _, sts in flowrules._seqs(spec) for st in sts for d in st.get("outs") or []}
    ruled = {str(d).upper() for r in spec.get("rules") or [] for d in r.get("outs") or []}
    add = []
    for i in sorted(ids):
        q = parts[i] if 0 <= i < len(parts) else None
        if not q:
            continue
        if q.get("kind") == "conveyor":
            devs = [flowrules._drive(q)]
        elif re.search(r"WheelSorter|ChainTransfer|PivotArm", q.get("prefab") or ""):
            devs = [str(t["device"]).upper() for t in q.get("tags") or [] if t.get("table") == "outputs" and t.get("device") and DRIVE_T.search(str(t.get("name") or "").split(" | ")[-1])]
        else:
            continue
        for d in devs:
            if d and d.startswith("Y") and d not in steady and d not in stepped and d not in ruled and d not in [a for a, _ in add]:
                add.append((d, _pname(q)))
    if not add:
        return [], []
    ops = [{"op": "set", "path": "cont_outs", "value": list(dict.fromkeys([str(d).upper() for d in spec.get("cont_outs") or []] + [d for d, _ in add]))}]
    if not spec.get("feed_cont"):
        ops.append({"op": "set", "path": "feed_cont", "value": True})
    return ops, [f"{d} {n}" for d, n in add]


def mark_locked(settings: dict, data_dir, scene: str) -> dict:
    """사용자가 흐름도 판에서 간격을 직접 정한 Emitter(cfg.locked) → settings 항목에 locked=True — 자동 투입 속도 맞추기(pace)·AI 도구(gxw_takt)가 건너뛴다
    (사용자: "여기 간격은 수정했는대 매번 재시작할때마다 ㅈ대로 바꿔놓는거 왜이러냐")"""
    keys = set(load_cfg(data_dir, scene).get("locked") or [])
    for it in (settings or {}).get("items") or []:
        if it.get("kind") == "emitter" and it.get("key") in keys:
            it["locked"] = True
    return settings


def cfg_path(data_dir: Path, scene: str) -> Path:
    return Path(data_dir) / "mflow" / (Path(scene).stem + ".json")


def load_cfg(data_dir: Path, scene: str) -> dict:
    try:
        return json.loads(cfg_path(data_dir, scene).read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return {"links": [], "ops": {}, "ships": [], "items": {}, "routes": {}, "custom": [], "hidden": [], "item_routes": {}, "joins": {}, "locked": []}


def save_cfg(data_dir: Path, scene: str, cfg: dict) -> None:
    p = cfg_path(data_dir, scene)
    p.parent.mkdir(parents=True, exist_ok=True)
    clean = {"links": [{"a": str(x["a"]), "b": str(x["b"])} for x in cfg.get("links") or [] if x.get("a") and x.get("b") and x["a"] != x["b"]],
             "ships": [{"from": str(x["from"]), "to": str(x.get("to") or ""), "name": str(x.get("name") or "")[:40]} for x in cfg.get("ships") or [] if x.get("from")],
             "routes": {str(k): [str(x) for x in v] for k, v in (cfg.get("routes") or {}).items() if isinstance(v, list) and v},
             "custom": [{"name": str(c.get("name") or "")[:40], "items": {"parts": [str(x) for x in ((c.get("items") or {}).get("parts") or [])], "bases": [str(x) for x in ((c.get("items") or {}).get("bases") or [])]},
                         "parts": [str(x) for x in c.get("parts") or []]} for c in cfg.get("custom") or [] if isinstance(c, dict)],
             "hidden": [str(x) for x in cfg.get("hidden") or []],
             "joins": {str(k): {"op": str((v or {}).get("op") or "combine"), "with": str((v or {}).get("with") or "")} for k, v in (cfg.get("joins") or {}).items() if isinstance(v, dict)},
             "locked": [str(x) for x in cfg.get("locked") or []],
             # "@path" = 그린 길(설비 key 차례) · "@store" = 이 재료를 적재할 창고 key | "none" — 그 밖의 열쇠는 분류기 key → 곧게/갈래
             # (예전엔 "@" 열쇠를 "@path"만 알아 "@store"를 "main"으로 바꿔 저장했다 → 창고를 골라도 저장되지 않았다 — 사용자: "warehouse2를 선택하고 공정에 적용 눌러도 변화가 없다")
             "item_routes": {str(ek): {str(it): {str(k): ([str(x) for x in v] if k == "@path" and isinstance(v, list) else str(v) if str(k).startswith("@") else "branch" if v == "branch" else "main")
                                                 for k, v in (ch or {}).items() if not (str(k).startswith("@") and k != "@path" and v in ("main", "", None))}
                                       for it, ch in (iv or {}).items() if isinstance(ch, dict)}
                             for ek, iv in (cfg.get("item_routes") or {}).items() if isinstance(iv, dict)},
             "items": {str(k): {"parts": [str(x) for x in (v or {}).get("parts") or []], "bases": [str(x) for x in (v or {}).get("bases") or []]}
                       for k, v in (cfg.get("items") or {}).items() if isinstance(v, dict)},
             "ops": {str(k): str(v) for k, v in (cfg.get("ops") or {}).items() if v in {o for os_ in OPS.values() for o in os_}}}
    p.write_text(json.dumps(clean, ensure_ascii=False, indent=1), "utf-8")
