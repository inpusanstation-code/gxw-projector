"""설비마다 '무엇이 켜고 무엇이 끄는가' — 설계(flowgen)에서 뽑아 사람이 읽게 정리한다.

사용자: "기본적으로 컨베이어든 어떤 설비든 센서나 스위치와의 연계가 기본이잖아 … 어떤 센서, 어떤 스위치, 어떤 트리거에 의해 움직일지 자동으로 판단해서 공장을 돌아가게 만드는 게 기본이고,
유저에게도 어떤 트리거나 분류 기준으로 해당 설비가 움직이고 있는지 직관적으로 알게 해 주고, 유저가 수정할 수도 있게."

설계에서 출력 하나가 켜지는 길은 여섯 가지다 — 이것을 설비(배치의 part)별로 모은다:
  always  운전 중 늘                    (always_on)
  feed    그 줄이 다음 부품을 기다리는 동안   (start_outs — 0단계에서만, 연속 투입이면 늘)
  cont    연속 투입이면 늘                (cont_outs)
  idle    그 줄이 쉬는 동안(0단계)         (idle_outs)
  run     줄의 단계 k1~k2 동안            (steps[].outs — 이어진 단계는 한 덩이로): **켜는 것 = 앞 단계가 기다리던 조건**(첫 단계면 줄의 시작), **끄는 것 = 마지막 단계의 until**
  rule    조건이 맞는 동안                 (rules[].when)

`table(norm, layout)` → [{part, key, name, prefab, kind, x, z, outs[{dev, name, ways[...]}], sensors[...], unused}] (출력이 있는 설비만, 배치 순).
way = {kind, line(줄 이름), on{text, devs, path, cond} | None, off{…} | None, note}.  path = 화면이 그 조건을 고칠 때 쓰는 설계의 자리("steps.4.until" · "lines.2.start" · "rules.0.when").
`cond_from(simple)` = 화면의 {type on|off|time, dev, sec} → 설계 조건.  `edit_ops(path, cond)` = 그 자리만 바꾸는 ops(자리가 until·when·start가 아니면 ValueError).
"""
from __future__ import annotations

import re

import flowgen

EDITABLE = re.compile(r"^(lines\.\d+\.)?(steps\.\d+\.until|start_when|start)$|^rules\.\d+\.when$")


def _short(name: str) -> str:
    return (name or "").split(" | ")[-1]


def _c(cond: dict | None, names: dict, path: str = "", lead: str = "") -> dict | None:
    """설계 조건 → 화면에 줄 모양 {text, devs, path, cond}"""
    if not cond:
        return None
    short = {d: _short(n) for d, n in names.items()}
    try:
        text = flowgen._cond_text(cond, short)
    except (KeyError, TypeError):
        text = "(조건)"
    return {"text": lead + text, "devs": flowgen.cond_devs(cond), "path": path, "cond": cond}


def _start(sq: dict, base: str, names: dict):
    """줄의 시작(0단계 → 1단계) 조건"""
    if sq.get("start_when"):
        return _c(sq["start_when"], names, base + "start_when")
    if sq.get("start"):
        return _c({"type": "on", "dev": sq["start"]}, names, base + "start")
    return {"text": "운전을 시작하면 바로", "devs": [], "path": "", "cond": None}


def ways(norm: dict, names: dict) -> dict:
    """장치(출력) → 그 장치가 켜지는 길들"""
    out: dict = {}
    add = lambda d, w: out.setdefault(d, []).append(w)      # noqa: E731
    run_on = {"text": "운전 중(M0)이면", "devs": [], "path": "", "cond": None}
    for d in norm.get("always_on") or []:
        add(d, {"kind": "always", "line": "", "on": run_on, "off": None, "note": "운전 중 늘 켜 둔다"})
    for d in norm.get("cont_outs") or []:
        add(d, {"kind": "cont", "line": "", "on": {"text": "연속 투입(M998)이면", "devs": [], "path": "", "cond": None}, "off": None, "note": "연속 투입 때 늘 돌린다"})
    for j, r in enumerate(norm.get("rules") or []):
        for d in r.get("outs") or []:
            add(d, {"kind": "rule", "line": "", "on": _c(r.get("when"), names, f"rules.{j}.when"), "off": {"text": "그 조건이 풀리면", "devs": [], "path": "", "cond": None},
                    "note": "어느 단계에서나 조건이 맞는 동안"})
    seqs = [("", norm, "본 흐름")] + [(f"lines.{q}.", l, l.get("name") or f"병렬 줄 {q + 1}") for q, l in enumerate(norm.get("lines") or [])]
    for base, sq, lname in seqs:
        st0 = _start(sq, base, names)
        for d in sq.get("start_outs") or []:
            add(d, {"kind": "feed", "line": lname, "on": {"text": "이 줄이 다음 부품을 기다리는 동안", "devs": [], "path": "", "cond": None},
                    "off": {**st0, "text": "부품이 들어오면(" + st0["text"] + ") 멈춤"}, "note": "한 번에 하나씩 내보낸다(연속 투입이면 늘)"})
        for d in sq.get("idle_outs") or []:
            add(d, {"kind": "idle", "line": lname, "on": {"text": "이 줄이 쉬는 동안(부품을 기다림)", "devs": [], "path": "", "cond": None},
                    "off": {**st0, "text": "부품이 들어오면(" + st0["text"] + ") 멈춤"}, "note": ""})
        steps = sq.get("steps") or []
        devs = {d for s in steps for d in s.get("outs") or []}
        for d in sorted(devs):
            k = 0
            while k < len(steps):
                if d not in (steps[k].get("outs") or []):
                    k += 1
                    continue
                k2 = k
                while k2 + 1 < len(steps) and d in (steps[k2 + 1].get("outs") or []):
                    k2 += 1
                on = st0 if k == 0 else _c(steps[k - 1].get("until"), names, f"{base}steps.{k - 1}.until")
                off = _c(steps[k2].get("until"), names, f"{base}steps.{k2}.until")
                add(d, {"kind": "run", "line": lname, "on": on, "off": off, "k1": k + 1, "k2": k2 + 1, "n": len(steps),
                        "note": steps[k].get("name", "") if k == k2 else f"{steps[k].get('name', '')} … {steps[k2].get('name', '')}"})
                k = k2 + 1
    return out


def table(norm: dict | None, layout: dict) -> list[dict]:
    """설비별 표 — 설계가 없으면 모든 출력이 '조건 없음'"""
    import routines
    parts = layout.get("parts") or []
    names = {t["device"]: t["name"] for p in parts for t in p.get("tags") or [] if t.get("device")}
    by_dev = ways(norm, names) if norm else {}
    owner = {t["device"]: p["i"] for p in parts for t in p.get("tags") or [] if t.get("device")}
    rows = []
    for p in parts:
        outs = [t for t in p.get("tags") or [] if t.get("device") and t.get("table") == "outputs" and "FACTORY I/O" not in t["name"]]
        if not outs:
            continue
        o_rows = [{"dev": t["device"], "name": _short(t["name"]), "ways": by_dev.get(t["device"], [])} for t in outs]
        trig = sorted({d for o in o_rows for w in o["ways"] for side in ("on", "off") if w.get(side) for d in w[side]["devs"]})
        k = routines.kind_of(p["prefab"])
        rows.append({"part": p["i"], "key": p.get("key"), "prefab": p["prefab"], "x": p["x"], "z": p["z"],
                     "name": p.get("group") or (outs[0]["name"].split(" | ")[0] if " | " in outs[0]["name"]
                                                else _short(outs[0]["name"]) if len(outs) == 1 else f"{k[1] if k else p['prefab']} ({_short(outs[0]['name'])} …)"),
                     "kind": k[1] if k else ("컨베이어" if p.get("kind") == "conveyor" else ""),
                     "outs": o_rows, "unused": not any(o["ways"] for o in o_rows), "can_auto": bool(k),
                     "trig_parts": sorted({owner[d] for d in trig if d in owner and owner[d] != p["i"]}),
                     "sensors": [{"dev": t["device"], "name": _short(t["name"])} for t in p.get("tags") or [] if t.get("device") and t.get("table") == "inputs"]})
    return rows


def cond_from(simple: dict) -> dict:
    """화면의 {type on|off|time, dev, sec} → 설계 조건(모자라면 ValueError)"""
    t = (simple or {}).get("type")
    if t == "time":
        try:
            sec = float(simple.get("sec"))
        except (TypeError, ValueError):
            raise ValueError("몇 초인지 적으세요") from None
        if not 0.05 <= sec <= 600:
            raise ValueError("시간은 0.05~600초")
        return {"type": "time", "sec": sec}
    if t in ("on", "off") and simple.get("dev"):
        return {"type": t, "dev": str(simple["dev"]).upper()}
    raise ValueError("센서를 고르세요")


def edit_ops(path: str, cond: dict) -> list[dict]:
    """그 자리(until · when · start)의 조건만 바꾸는 ops"""
    if not EDITABLE.match(path or ""):
        raise ValueError("이 조건은 여기서 고칠 수 없습니다")
    if path.endswith("start"):                                # 줄의 시작 지점 = 센서 하나(켜지면) — 다른 모양이면 start_when으로
        if cond.get("type") == "on":
            return [{"op": "set", "path": path, "value": cond["dev"]}]
        raise ValueError("줄의 시작 지점은 '센서가 켜지면'만 됩니다 — 다른 조건은 AI에게 시키세요")
    return [{"op": "set", "path": path, "value": cond}]
