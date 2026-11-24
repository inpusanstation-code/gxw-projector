"""설비 창 — 배치도에서 설비 하나를 누르면 **그 설비에 대해 앱에서 정할 수 있는 것 전부**와 **이어진 센서·설비**를 한곳에.

사용자: "설비 하나를 누르면 직접 정할 수 있는 옵션들을 앱에서 전부 보여주고 연결된 센서나 설비들도 연계해서 볼 수 있도록".

`info(api, i)` → {
  part{i, name, prefab, title(설명서 이름), mode(장면 파일의 동작 방식 — 읽기만), x, z},
  tags[{device, name, short, role(원래 태그 뜻), table, addr, out(bool), bit(bool), value, forced, used(설계가 쓰는가), always(늘 켜 둠)}],
  settings[{id, field, label, type num|int|bool|names, value, min, max, choices, hint}]  ← Factory IO 장면 설정(Emitter·센서 감지 거리) — 고치면 장면 파일에,
  design{has, why, steps[{line, li, k, name, path, outs[{dev, name, mine}], until{…}, wait(글), role(이 설비가 그 단계에서 하는 일)}], rules[{j, text, when, outs}], always[dev]},
  linked[{part, name, prefab, why[], dist}]   ← 같은 단계에서 같이 쓰이는 것 · 이 설비를 기다리는/이 설비가 기다리는 것 · 같은 분류 규칙 · 곁(NEAR m)에 있는 것,
  manual{title, text}                         ← fioparts(설명서)
}
`design_ops(edits)` = 화면에서 고친 것을 설계 고침(ops)으로: {always: {dev: bool}, until: {path: 조건}, rule: {j: when}}.
"""
from __future__ import annotations

import math

NEAR = 1.6
LABELS = {"MinTimeToEmit": ("내보내는 간격 — 최소(초)", "둘 다 0이면 자리가 비는 대로 바로"), "MaxTimeToEmit": ("내보내는 간격 — 최대(초)", "최소와 같으면 일정한 간격"),
          "UpTo": ("내보낼 총 개수", "0 = 제한 없음(장면 한도 500까지). 1이면 하나만 내고 끝난다"), "RandomPartPosition": ("부품 위치 무작위", ""),
          "RandomPartOrientation": ("부품 방향 무작위", ""), "Parts": ("내보낼 부품", "여럿 고르면 무작위로 하나씩"), "Bases": ("받침(팔레트·상자)", "여럿 고르면 무작위"),
          "Range": ("감지 거리(m)", "")}
LABELS_RM = {"Parts": ("지울 부품", "고른 종류만 지운다 — 안 고른 것은 그대로 지나간다"), "Bases": ("지울 받침(팔레트·상자)", "")}


def setting_rows(it: dict, settings: dict) -> list[dict]:
    """장면 설정 한 설비(read_settings의 items 하나) → 화면의 칸들[{id, field, label, hint, type, value, min, max, choices}]"""
    from gxw_ladder import factoryio
    rows = []
    for f, spec in factoryio.SETTING_FIELDS[it["kind"]].items():
        label, hint = (LABELS_RM if it["kind"] == "remover" else LABELS).get(f, (f, ""))
        row = {"id": it["id"], "field": f, "label": label, "hint": hint, "type": spec[0]}
        if spec[0] in ("num", "int"):
            row.update(value=it["values"].get(f, ""), min=spec[1], max=factoryio.RANGE_MAX.get(it["prefab"], spec[2]) if f == "Range" else spec[2])
        elif spec[0] == "bool":
            row["value"] = it["values"].get(f) == "True"
        else:
            row.update(value=it["parts"] if f == "Parts" else it["bases"], choices=settings["part_names"] if f == "Parts" else settings["base_names"])
        rows.append(row)
    return rows


def _name(p: dict) -> str:
    return p.get("group") or (p["tags"][0]["name"].split(" | ")[0] if p.get("tags") else "") or p.get("prefab", "")


def _seqs(norm: dict):
    yield 0, "본 흐름", "steps", norm
    for n, ln in enumerate(norm.get("lines") or []):
        yield n + 1, ln.get("name") or f"병렬 줄 {n + 1}", f"lines.{n}.steps", ln


def _cond_devs(c: dict | None) -> list[str]:
    import flowgen
    return flowgen.cond_devs(c)


def info(api, i: int, layout: dict, norm: dict | None, why: str = "", settings: dict | None = None) -> dict:
    import fioparts
    import flowauto
    import flowgen
    from gxw_ladder import factoryio
    parts = layout["parts"]
    if not 0 <= int(i) < len(parts):
        return {"ok": False, "error": "그 설비가 없습니다"}
    p = parts[int(i)]
    rt = api._rt
    plc = rt.plc if rt else None
    owner = {t["device"]: q for q in parts for t in q["tags"] if t.get("device")}
    names = {t["device"]: t["name"] for q in parts for t in q["tags"] if t.get("device")}
    mine = {t["device"] for t in p["tags"] if t.get("device")}
    forced = set(getattr(plc, "forced", ()) or ())

    def val(d):
        try:
            v = plc.read(d)
            return int(v)
        except Exception:  # noqa: BLE001
            return None

    # ----- 설계에서 이 설비가 하는 일 -----
    design = {"has": bool(norm), "why": why, "steps": [], "rules": [], "always": []}
    linked: dict[int, dict] = {}

    def link(dev, reason):
        q = owner.get(dev)
        if q is None or q is p:
            return
        e = linked.setdefault(q["i"], {"part": q["i"], "name": _name(q), "prefab": q["prefab"], "why": [], "devs": [],
                                       "dist": round(math.hypot(q["x"] - p["x"], q["z"] - p["z"]), 1)})
        if reason not in e["why"]:
            e["why"].append(reason)
        if dev not in e["devs"]:
            e["devs"].append(dev)

    used = set()
    if norm:
        design["always"] = [d for d in norm.get("always_on") or [] if d in mine]
        used |= set(design["always"])
        for li, lname, base, sq in _seqs(norm):
            for k, st in enumerate(sq["steps"], 1):
                u = st.get("until") or {}
                outs = list(st.get("outs") or []) + [s["dev"] for s in st.get("sets") or []]
                sort_devs = [d for s in st.get("sort") or [] for d in list(s.get("outs") or []) + _cond_devs(s.get("when"))]
                touched = (set(outs) | set(_cond_devs(u)) | set(sort_devs)) & mine
                if not touched:
                    continue
                used |= touched
                role = []
                if set(outs) & mine:
                    role.append("이 단계 동안 켠다")
                if set(_cond_devs(u)) & mine:
                    role.append("이 신호로 다음 단계로 넘어간다")
                if set(sort_devs) & mine:
                    role.append("분류 기준에 쓰인다")
                design["steps"].append({"line": lname, "li": li, "k": k, "n": len(sq["steps"]), "name": st.get("name", ""), "path": f"{base}.{k - 1}",
                                        "outs": [{"dev": d, "name": names.get(d, ""), "mine": d in mine} for d in outs],
                                        "until": u, "wait": flowgen._cond_text(u, names) if u else "", "role": " · ".join(role)})
                tag = f"{lname} {k}단계"
                for d in outs:
                    link(d, f"{tag}에서 같이 켜짐" if set(outs) & mine else f"{tag}: 이 설비의 신호를 기다리는 동안 켜짐")
                for d in _cond_devs(u):
                    link(d, f"{tag}: 이 센서가 바뀌면 다음 단계로")
                for d in sort_devs:
                    link(d, f"{tag}의 분류 기준")
        for j, r in enumerate(norm.get("rules") or []):
            devs = list(r.get("outs") or []) + _cond_devs(r.get("when"))
            if not set(devs) & mine:
                continue
            used |= set(devs) & mine
            design["rules"].append({"j": j, "when": r.get("when") or {}, "outs": [{"dev": d, "name": names.get(d, ""), "mine": d in mine} for d in r.get("outs") or []],
                                    "text": (flowgen._cond_text(r["when"], names) if r.get("when") else "조건 없음") + " → " + ", ".join(r.get("outs") or [])})
            for d in devs:
                link(d, f"늘 보는 분류 {j + 1}")
        for key, label in (("start_btn", "시작 버튼"), ("stop_btn", "정지 버튼"), ("start", "본 흐름의 시작 지점"), ("end", "본 흐름의 끝 지점")):
            if norm.get(key) in mine:
                design.setdefault("marks", []).append(label)
                used.add(norm[key])
    for q in parts:                                           # 곁에 있는 것(입출력이 있는 것만)
        if q is p or not q["tags"]:
            continue
        d = math.hypot(q["x"] - p["x"], q["z"] - p["z"])
        reach = max(NEAR, flowauto.PASS.get(p["prefab"], 0), flowauto.PASS.get(q["prefab"], 0)) + (p.get("len") or 0) / 2 + (q.get("len") or 0) / 2   # 가공기·턴테이블 같은 큰 설비는 그 반지름으로
        if d <= reach:
            e = linked.setdefault(q["i"], {"part": q["i"], "name": _name(q), "prefab": q["prefab"], "why": [], "devs": [], "dist": round(d, 1)})
            e["why"].append(f"곁에 있음 ({d:.1f} m)")
            e["near"] = True
    for e in linked.values():
        q = parts[e["part"]]
        e["tags"] = [{"device": t["device"], "short": t["name"].split(" | ")[-1], "out": t["table"] in ("outputs", "holding_registers"), "value": val(t["device"]) if t.get("device") else None}
                     for t in q["tags"][:6]]
        e["sensor"] = all(t["table"] in ("inputs", "input_registers") for t in q["tags"])
    order = sorted(linked.values(), key=lambda e: (bool(e.get("near")) and len(e["why"]) == 1, e["dist"]))

    # ----- 입출력 -----
    tags = []
    for t in p["tags"]:
        d = t.get("device") or ""
        tags.append({"device": d, "name": t["name"], "short": t["name"].split(" | ")[-1], "role": t.get("role", ""), "table": t["table"], "addr": t["addr"],
                     "out": t["table"] in ("outputs", "holding_registers"), "bit": t["table"] in ("inputs", "outputs"),
                     "value": val(d) if d else None, "forced": d in forced, "used": d in used, "always": d in design["always"]})

    # ----- Factory IO 장면 설정 -----
    sets, sid = [], ""
    it = next((x for x in (settings or {}).get("items", []) if x["key"] == p.get("key")), None)
    if it:
        sid = it["id"]
        sets = setting_rows(it, settings)
    man = fioparts.lookup(p["prefab"])
    return {"ok": True, "part": {"i": p["i"], "name": _name(p), "prefab": p["prefab"], "title": man[0] if man else "", "mode": p.get("mode", ""), "x": p["x"], "z": p["z"]},
            "tags": tags, "settings": sets, "settings_id": sid, "design": design, "linked": order[:24],
            "manual": {"title": man[0], "text": man[1]} if man else None,
            "run": bool(rt and rt.running), "linked_fio": bool(rt and rt.link and rt.link.connected)}


def design_ops(norm: dict, edits: dict, mine: set) -> tuple[list[dict], list[str]]:
    """화면에서 고친 것 → (ops, 요약 줄). edits = {always: {dev: bool}, until: {path: {type, dev|sec|op|value}}, rule: {j: when}}"""
    ops, notes = [], []
    always = list(norm.get("always_on") or [])
    new = list(always)
    for d, on in (edits.get("always") or {}).items():
        if d not in mine:
            continue
        if on and d not in new:
            new.append(d)
            notes.append(f"{d}: 늘 켜 둠")
        if not on and d in new:
            new.remove(d)
            notes.append(f"{d}: 늘 켜 두지 않음")
    if new != always:
        ops.append({"op": "set", "path": "always_on", "value": new})
    for path, c in (edits.get("until") or {}).items():
        ops.append({"op": "set", "path": f"{path}.until", "value": c})
        notes.append(f"{path}: 넘어가는 때를 바꿈")
    for j, c in (edits.get("rule") or {}).items():
        ops.append({"op": "set", "path": f"rules.{int(j)}.when", "value": c})
        notes.append(f"늘 보는 분류 {int(j) + 1}: 조건을 바꿈")
    return ops, notes
