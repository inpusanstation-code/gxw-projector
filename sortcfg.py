"""분류 기준 — 창고만이 아니라 분류에 쓰이는 설비 모두.

사용자(2026-11-24): "분류는 창고만 하는 게 아니잖아. pusher나 blade, turn table, pickandplace, wheel sorter, arm sorter, positioner 등 여러 설비들이 전부 분류를 위해서 쓰이니까
그 설비들이 맵에 있으면 그 설비와 센서들의 연관관계를 구성해서 유저가 분류 기준을 설정할 수 있게 만들어"

`points(layout, spec, names)` = 장면의 분류 설비마다:
  outs(그 설비의 출력) · sensors(기준으로 쓸 수 있는 센서 — 곁 SENSOR_R 안의 것, 가까운 순; 무엇인지 알려 주는 센서(비전·저울·RFID)가 먼저)
  · used(설계에서 이 설비를 움직이는 곳: 병렬 줄의 시작 조건 / '늘 보는 분류' 규칙 / 본 흐름의 시작 지점) · cond(지금 기준) · simple(화면의 칸에 채울 모양)
`cond_of(simple, sensors)` = 화면에서 고른 것 {dev, op, values} → 설계의 조건.   `ops(point, cond)` = 그 조건을 설계에 넣는 고침(없으면 None — AI에게 맡길 것).
`ask_text(point, simple)` = 설계로 바로 못 넣을 때(이 설비를 쓰는 줄이 없다 · 본 흐름인데 값 비교) AI에게 시킬 글.

설비 종류는 prefab 이름으로 가린다(Factory IO 2.5의 이름 — 장면 파일에서 본 것과 설명서의 설비 이름).
"""
from __future__ import annotations

import math
import re

import flowgen

SORTERS = [(r"Pusher", "푸셔"), (r"PopUpWheelSorter|WheelSorter", "휠 분류기"), (r"PivotArmSorter|ArmSorter", "암 분류기"), (r"StopBlade|RollerStop", "멈춤 날"),
           (r"Turntable", "턴테이블"), (r"PickAndPlace|PickNPlace|TwoAxis|ThreeAxis|Palletizer", "집게"), (r"Positioning", "위치 결정기"), (r"ChainTransfer", "체인 이송")]
KNOWING = re.compile(r"VisionSensor|ConveyorScale|RFID|Scale", re.I)       # 부품이 '무엇인지' 알려 주는 센서 — 기준으로 먼저 권한다
SKIP = re.compile(r"Button|Switch|Emitter|Remover|Potentiometer|Selector|FACTORY", re.I)
SENSOR_R = 5.0
# 비전 센서(숫자로 알려 주는 방식)의 값 — Factory IO 설명서의 표, test 장면에서 1·3·4·6을 확인(2026-11-24)
VISION = {1: "파랑 원료", 2: "파랑 뚜껑", 3: "파랑 베이스", 4: "초록 원료", 5: "초록 뚜껑", 6: "초록 베이스", 7: "금속 원료", 8: "금속 뚜껑", 9: "금속 베이스"}


def kind_of(prefab: str) -> str:
    return next((ko for rx, ko in SORTERS if re.search(rx, prefab or "", re.I)), "")


def _tags(p, tables):
    return [t for t in p.get("tags") or [] if t.get("device") and t.get("table") in tables]


def _steps_use(steps, outs) -> bool:
    return any(str(d).upper() in outs for s in steps or [] if isinstance(s, dict) for d in s.get("outs") or [])


def simple_of(cond):
    """조건 → 화면의 칸 {dev, op, values} (그 모양으로 못 옮기는 복합 조건은 None)"""
    if not isinstance(cond, dict):
        return None
    t = cond.get("type")
    if t in ("on", "off"):
        return {"dev": cond.get("dev"), "op": t, "values": []}
    if t == "cmp":
        return {"dev": cond.get("dev"), "op": cond.get("op") or "=", "values": [cond.get("value")]}
    if t == "any":
        cs = cond.get("conds") or []
        if cs and all(isinstance(c, dict) and c.get("type") == "cmp" and (c.get("op") or "=") == "=" and c.get("dev") == cs[0].get("dev") for c in cs):
            return {"dev": cs[0].get("dev"), "op": "=", "values": [c.get("value") for c in cs]}
    return None


def points(layout: dict, spec: dict | None, names: dict | None = None) -> list[dict]:
    names, spec = names or {}, spec or {}
    parts = layout.get("parts") or []
    lines = [q for q in spec.get("lines") or []]
    out = []
    for i, p in enumerate(parts):
        kind = kind_of(p.get("prefab"))
        if not kind:
            continue
        outs = _tags(p, ("outputs", "holding_registers"))
        me = {"part": i, "kind": kind, "prefab": p.get("prefab"), "name": (outs[0]["name"] if outs else "") or next((t.get("name") for t in p.get("tags") or []), "") or p.get("prefab"),
              "x": p.get("x"), "z": p.get("z"), "mode": p.get("mode") or "",
              "outs": [{"dev": t["device"], "name": t.get("name") or "", "role": t.get("role") or ""} for t in outs],
              "own": [{"dev": t["device"], "name": t.get("name") or ""} for t in _tags(p, ("inputs", "input_registers"))]}
        if not outs:
            me["unwired"] = True         # 설비는 있는데 출력 태그가 드라이버에 안 이어져 있다 — AI가 gxw_scene_wire로 이을 수 있다
        sens = []
        for j, q in enumerate(parts):
            if j == i or kind_of(q.get("prefab")) or SKIP.search(q.get("prefab") or ""):
                continue
            d = math.hypot((q.get("x") or 0) - (p.get("x") or 0), (q.get("z") or 0) - (p.get("z") or 0))
            if d > SENSOR_R:
                continue
            for t in _tags(q, ("inputs", "input_registers")):
                if SKIP.search(t.get("name") or ""):
                    continue
                word = t["table"] == "input_registers"
                s = {"dev": t["device"], "name": t.get("name") or "", "part": j, "prefab": q.get("prefab"), "word": word, "dist": round(d, 2),
                     "knows": bool(KNOWING.search(q.get("prefab") or "")), "mode": q.get("mode") or ""}
                if word and re.search(r"VisionSensor", q.get("prefab") or "", re.I):
                    s["values"] = {str(k): v for k, v in VISION.items()}
                sens.append(s)
        sens.sort(key=lambda s: (not s["knows"], s["dist"]))
        me["sensors"] = sens[:12]
        devs = {o["dev"] for o in me["outs"]}
        used = None
        for n, ln in enumerate(lines):
            if isinstance(ln, dict) and _steps_use(ln.get("steps"), devs):
                cond = ln.get("start_when") or ({"type": "on", "dev": str(ln["start"]).upper()} if ln.get("start") else None)
                used = {"where": "line", "n": n, "label": f"병렬 줄 {n + 1} · {ln.get('name') or ''}".strip(" ·"), "cond": cond}
                break
        if not used:
            for j, r in enumerate(spec.get("rules") or []):
                if isinstance(r, dict) and devs & {str(d).upper() for d in r.get("outs") or []}:
                    used = {"where": "rule", "n": j, "label": f"늘 보는 분류 {j + 1}", "cond": r.get("when")}
                    break
        if not used and _steps_use(spec.get("steps"), devs):
            used = {"where": "main", "n": 0, "label": "본 흐름", "cond": {"type": "on", "dev": str(spec["start"]).upper()} if spec.get("start") else None}
        me["used"] = used
        if used and used.get("cond"):
            try:
                me["text"] = flowgen._cond_text(used["cond"], names)
            except (KeyError, TypeError):
                me["text"] = ""
            me["simple"] = simple_of(used["cond"])
        out.append(me)
    return out


def cond_of(simple: dict, sensors: list[dict]) -> dict:
    """화면에서 고른 것 → 설계의 조건. 틀리면 ValueError."""
    dev = str((simple or {}).get("dev") or "").upper()
    s = next((x for x in sensors if x["dev"] == dev), None)
    if not s:
        raise ValueError("기준으로 쓸 센서를 고르세요")
    op = str(simple.get("op") or "")
    if not s["word"]:
        return {"type": "off" if op == "off" else "on", "dev": dev}
    try:
        vals = [int(v) for v in simple.get("values") or [] if str(v).strip() != ""]
    except (TypeError, ValueError):
        raise ValueError("값은 숫자로 적으세요") from None
    if not vals:
        raise ValueError("값을 하나 이상 고르세요")
    if op in ("on", "off", ""):
        op = "="
    if op not in flowgen.OPS:
        raise ValueError("비교는 " + " ".join(flowgen.OPS) + " 가운데 하나")
    if len(vals) == 1 or op != "=":
        return {"type": "cmp", "dev": dev, "op": op, "value": vals[0]}
    return {"type": "any", "conds": [{"type": "cmp", "dev": dev, "op": "=", "value": v} for v in sorted(set(vals))]}


def ops(point: dict, cond: dict):
    """그 조건을 설계에 넣는 고침 — 설계로 바로 못 넣으면 None(AI에게 맡긴다)"""
    u = point.get("used")
    if not u:
        return None
    if u["where"] == "line":
        return [{"op": "set", "path": f"lines.{u['n']}.start_when", "value": cond}, {"op": "set", "path": f"lines.{u['n']}.start", "value": ""}]
    if u["where"] == "rule":
        return [{"op": "set", "path": f"rules.{u['n']}.when", "value": cond}]
    if u["where"] == "main" and cond["type"] == "on":       # 본 흐름의 시작은 센서 하나만(켜지면)
        return [{"op": "set", "path": "start", "value": cond["dev"]}]
    return None


def ask_text(point: dict, cond_text: str) -> str:
    outs = ", ".join(f"{o['dev']}({o['name']})" for o in point.get("outs") or []) or "출력 태그가 드라이버에 안 이어져 있음 — gxw_scene_wire로 먼저 이을 것"
    return (f"분류 기준을 정했다: {point['kind']} '{point['name']}'(설비 {point['part']} · 출력 {outs})를 **{cond_text}** 움직여 그 부품을 분류해 줘. "
            "그 조건에 맞는 부품이 이 설비 앞에 왔을 때만 움직이게(센서에서 설비까지의 시간·순서는 돌려 보며 맞출 것), 다른 부품은 그대로 지나가게. "
            "다른 분류 설비의 기준은 건드리지 말 것.")
