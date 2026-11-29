"""고장 대체 공정 — 한 라인의 설비가 고장 나면 그 라인의 원료를 상대 라인의 설비로 번갈아 보내 같은 제품을 계속 만든다.

2026-11-27에 Twin-Cell 공장에서 손으로 끝까지 맞춘 과정을 앱의 기능으로 옮긴 것(사용자: "지금 여기서 한 대체 라인 구성 과정을 앱이 자체적으로 앱ai와 수행할수 있도록
앱에 기능들과 ai도구들 추가할거 추가해줘"). 길(어느 컨베이어를 거꾸로 돌리고 어느 분류기를 어떻게 지나는가)은 공장마다 달라 **AI가 조사·시험으로 정하고**,
그 결과를 '계획(plan)'으로 주면 래더(차례 줄 · 규칙 · 기존 줄의 가드 · 알람 · 시연 스위치)는 **앱이 한꺼번에 만든다**.

  survey(layout)            = 가공기(고장·Busy 신호) · Emitter · 휠 분류기(네 방향에 무엇이 붙어 있나 · 그 틈에 멈춤 날이 있나) · 벨트(양방향인가) · 경고등·스위치·표시
  build_ops(spec, plan)     = 계획 → 설계 고침(ops) + 알림. 다시 부르면 앞서 만든 것을 걷어 내고 새로 만든다(strip)
  strip(spec)               = 대체 공정으로 만든 줄·규칙·가드를 걷어 낸 설계
  panel_items(layout, x, z) = 시연 패널(배전함 · 스위치 둘 · 초록등 둘 · 숫자 표시)을 놓을 목록(장면에 있는 패널 부품을 본뜸)

실제 공장에서 확인한 사실(지침의 근거 — 고칠 때는 확인한 것만):
  · 휠 분류기는 제 앞 말고는 45°로만 민다. 옆에서 들어온 원료를 **지나가게** 하려면 꺾이는 쪽 출구 틈에 멈춤 날을 세우고 Left/Right+구동(날에 기대어 미끄러져 지나감 — 6/6).
    옆에서 들어온 원료를 분류기 앞쪽 컨베이어로 **꺾으려면** 들어오는 방향 쪽 Left/Right+구동(끌어들이며 꺾기). 구동만으로는 반쯤 걸쳐 선다. 출구 컨베이어를 거꾸로 돌려 벽으로 쓰면 끼어 쌓인다.
  · 한 방향 벨트는 그 자리에서 양방향으로 바꿀 수 있다(gxw_scene_reversible). 정·역 출력이 같이 켜지면 벨트가 선다 → 정방향은 '늘 켜기'에서 빼고 차례 줄이 거꾸로 쓰는 단계에서는 끈다.
  · 한 벌(뚜껑용 + 베이스용)을 같이 내보내면 1초 간격이라 길 위에서 가를 수 없다 → **Emitter를 하나씩** 켜서 하나가 제자리에 간 뒤 다음 것을 낸다.
  · 완제품의 구성이 바뀌면 안 된다: 넘어간 원료는 상대 라인의 **두 가공기 모두**에 닿아 같은 조립 자리에서 제 짝끼리 만나야 한다(뚜껑만 넘기면 색 있는 베이스 + 금속 뚜껑이 된다).
  · 고장이 풀리면 차례 줄이 곧바로 0단계로 돌아가야 한다 → 모든 단계의 넘어가는 조건에 '또는 고장 없음'.
"""
from __future__ import annotations

import copy
import json
import math

PREFIX = "고장 대체 · "
CARRIER = ("BeltConveyor", "RollerConveyor", "CurvedBeltConveyor", "ConveyorScale", "PopUpWheelSorter", "LoadingConveyor")


def _role(p: dict, *keys) -> str | None:
    """설비의 태그 가운데 원래 뜻(role)·이름에 keys가 든 첫 장치"""
    for t in p.get("tags") or []:
        r, n = str(t.get("role") or "").lower(), str(t.get("name") or "").lower()
        if any(k in r for k in keys) or any(n.endswith(k) or f"| {k}" in n for k in keys):
            return t.get("device")
    return None


def _name(p: dict) -> str:
    for t in p.get("tags") or []:
        n = str(t.get("name") or "")
        if n:
            return n.split("|")[0].strip() if "|" in n else n
    return p.get("prefab") or ""


def _seg(p: dict) -> tuple:
    """컨베이어의 축 선분((x0, z0), (x1, z1)) — 길이를 모르면 한 점"""
    h = float(p.get("len") or 0) / 2
    fx, fz = float(p.get("fx") or 0), float(p.get("fz") or 0)
    return (p["x"] - fx * h, p["z"] - fz * h), (p["x"] + fx * h, p["z"] + fz * h)


def _dist_seg(pt, seg) -> float:
    (ax, az), (bx, bz) = seg
    dx, dz = bx - ax, bz - az
    L = dx * dx + dz * dz
    t = 0 if L == 0 else max(0, min(1, ((pt[0] - ax) * dx + (pt[1] - az) * dz) / L))
    return math.hypot(pt[0] - ax - dx * t, pt[1] - az - dz * t)


def survey(layout: dict) -> dict:
    """대체 공정을 짜는 데 필요한 설비를 한 번에 → {machines, emitters, sorters, belts, blades, lights, selectors, displays, text}"""
    P = layout.get("parts") or []
    carriers = [p for p in P if any(str(p.get("prefab") or "").startswith(c) for c in CARRIER)]
    out = {"machines": [], "emitters": [], "sorters": [], "belts": [], "blades": [], "lights": [], "selectors": [], "displays": [], "removers": []}
    for i, p in enumerate(P):
        pf = str(p.get("prefab") or "")
        base = {"part": i, "name": _name(p), "x": round(p["x"], 3), "z": round(p["z"], 3)}
        if pf.startswith("MachiningCenter"):
            out["machines"].append({**base, "error": _role(p, "haserror", "error"), "busy": _role(p, "isbusy", "busy"), "start": _role(p, "start")})
        elif pf == "Emitter":
            out["emitters"].append({**base, "emit": (p.get("tags") or [{}])[0].get("device")})
        elif pf.startswith("Remover"):
            out["removers"].append({**base, "remove": (p.get("tags") or [{}])[0].get("device")})
        elif pf.startswith("StopBlade"):
            out["blades"].append({**base, "raise": (p.get("tags") or [{}])[0].get("device")})
        elif pf.startswith("WarningLight"):
            out["lights"].append({**base, "on": (p.get("tags") or [{}])[0].get("device")})
        elif pf.startswith("Selector"):
            tg = p.get("tags") or []
            out["selectors"].append({**base, "turned": tg[0].get("device") if tg else None, "rest": tg[1].get("device") if len(tg) > 1 else None})
        elif pf.startswith("DigitalDisplay"):
            out["displays"].append({**base, "value": (p.get("tags") or [{}])[0].get("device")})
        elif pf.startswith("BeltConveyor") or pf.startswith("ConveyorScale") or pf.startswith("RollerConveyor"):
            rev = _role(p, "reverse")
            run = next((t.get("device") for t in p.get("tags") or [] if t.get("device") and t.get("device") != rev and str(t.get("table")) == "outputs"), None)
            out["belts"].append({**base, "prefab": pf, "forward": [int(p.get("fx") or 0), int(p.get("fz") or 0)], "run": run, "reverse": rev, "reversible": bool(rev), "len": p.get("len")})
        elif pf.startswith("PopUpWheelSorter"):
            fx, fz = float(p.get("fx") or 0), float(p.get("fz") or 0)
            sides = {}
            for side, (dx, dz) in {"front": (fx, fz), "back": (-fx, -fz), "left": (-fz, fx), "right": (fz, -fx)}.items():
                pt = (p["x"] + dx * 0.95, p["z"] + dz * 0.95)
                near = sorted(((_dist_seg(pt, _seg(c)), c) for c in carriers if c is not p), key=lambda x: x[0])
                if near and near[0][0] <= 0.6:
                    c = near[0][1]
                    gap = (p["x"] + dx * 0.5, p["z"] + dz * 0.5)
                    bl = [b for b in P if str(b.get("prefab") or "").startswith("StopBlade") and math.hypot(b["x"] - gap[0], b["z"] - gap[1]) <= 0.3]
                    cf = (float(c.get("fx") or 0), float(c.get("fz") or 0))
                    flow = "away" if cf[0] * dx + cf[1] * dz > 0.5 else "toward" if cf[0] * dx + cf[1] * dz < -0.5 else "across"
                    sides[side] = {"name": _name(c), "prefab": c.get("prefab"), "run": next((t.get("device") for t in c.get("tags") or [] if str(t.get("table")) == "outputs"), None),
                                   "reverse": _role(c, "reverse"), "flows": flow, "blade": (bl[0].get("tags") or [{}])[0].get("device") if bl else None,
                                   "gap_at": [round(gap[0] * 8) / 8, round(gap[1] * 8) / 8]}
            # 바깥으로 빼는 자리 — 옆(left·right)에 컨베이어가 없는 쪽: 앞 틈에 멈춤 날을 세우고 그쪽으로 꺾으면 날에 기대어 분류기 밖 바닥으로 떨어진다
            exits = []
            for side, (dx, dz) in {"left": (-fz, fx), "right": (fz, -fx)}.items():
                if side in sides:
                    continue
                fl = (p["x"] + dx * 1.0, p["z"] + dz * 1.0)
                gap = (p["x"] + fx * 0.5, p["z"] + fz * 0.5)
                rm = [r for r in P if str(r.get("prefab") or "").startswith("Remover") and math.hypot(r["x"] - fl[0], r["z"] - fl[1]) <= 0.8]
                bl = [b for b in P if str(b.get("prefab") or "").startswith("StopBlade") and math.hypot(b["x"] - gap[0], b["z"] - gap[1]) <= 0.3]
                exits.append({"side": side, "turn": _role(p, side), "floor_at": [round(fl[0] * 8) / 8, round(fl[1] * 8) / 8],
                              "remover": (rm[0].get("tags") or [{}])[0].get("device") if rm else None,
                              "blade_at": [round(gap[0] * 8) / 8, round(gap[1] * 8) / 8], "blade": (bl[0].get("tags") or [{}])[0].get("device") if bl else None})
            out["sorters"].append({**base, "forward": [int(fx), int(fz)], "left": _role(p, "left"), "right": _role(p, "right"), "drive": _role(p, "forward", "drive", "(+)"),
                                   "sides": sides, "exits": exits})
    for l in out["lights"]:
        m = sorted(out["machines"], key=lambda m: math.hypot(m["x"] - l["x"], m["z"] - l["z"]))
        l["near_machine"] = m[0]["name"] if m and math.hypot(m[0]["x"] - l["x"], m[0]["z"] - l["z"]) <= 3.5 else None
    lines = []
    for s in out["sorters"]:
        ln = [f"· 분류기 '{s['name']}' ({s['x']}, {s['z']}) 앞 {s['forward']} — Left {s['left']} · Right {s['right']} · 구동 {s['drive']}"]
        for side, c in s["sides"].items():
            ln.append(f"    {side}: {c['name']}({c['run']}{' · 역 ' + c['reverse'] if c['reverse'] else ' · 한 방향'}, 흐름 {c['flows']})" + (f" · 틈의 멈춤 날 {c['blade']}" if c["blade"] else f" · 틈 {c['gap_at']}에 날 없음"))
        for e in s["exits"]:
            ln.append(f"    {e['side']}: 비어 있음 = 바깥으로 빼는 자리({e['turn']} + 구동 + 앞 틈의 멈춤 날) — 바닥 Remover {e['remover'] or '없음 → ' + str(e['floor_at']) + '에 놓을 것'} · 앞 틈의 날 {e['blade'] or '없음 → ' + str(e['blade_at']) + '에 놓을 것'}")
        lines += ln
    out["text"] = ("가공기: " + ", ".join(f"{m['name']}(고장 {m['error']})" for m in out["machines"]) + "\nEmitter: " + ", ".join(f"{e['name']}({e['emit']})" for e in out["emitters"])
                   + "\n" + "\n".join(lines))
    return out


# ---------------------------------------------------------------- 계획 → 래더
def _fault(line: dict) -> dict:
    cs = [{"type": "on", "dev": d} for d in list(line.get("faults") or []) + ([line["switch"]] if line.get("switch") else [])]
    return cs[0] if len(cs) == 1 else {"type": "any", "conds": cs}


def _ok_conds(line: dict) -> list:
    return [{"type": "off", "dev": d} for d in list(line.get("faults") or []) + ([line["switch"]] if line.get("switch") else [])]


def strip(spec: dict) -> dict:
    """앞서 build_ops가 만든 것을 걷어 낸 설계(줄 · 규칙 · 가드 · 늘 켜기 되돌림) — ui.failover에 적어 둔 것으로"""
    s = copy.deepcopy(spec)
    fo = (s.get("ui") or {}).get("failover") or {}
    rules = {json.dumps(r, sort_keys=True, ensure_ascii=False) for r in fo.get("rules") or []}
    s["rules"] = [r for r in s.get("rules") or [] if json.dumps(r, sort_keys=True, ensure_ascii=False) not in rules]
    for name, orig in (fo.get("guards") or {}).items():
        for l in s.get("lines") or []:
            if l.get("name") == name:
                for k in ("start", "start_when"):
                    if orig.get(k) is None:
                        l.pop(k, None)
                    else:
                        l[k] = orig[k]
    for key, vals in (fo.get("moved") or {}).items():           # 늘 켜기에서 뺐던 것 되돌림
        if key in ("cont_outs", "start_outs", "always_on"):
            s[key] = list(s.get(key) or []) + [d for d in vals if d not in (s.get(key) or [])]
        else:
            for l in s.get("lines") or []:
                if l.get("name") == key:
                    l["start_outs"] = list(l.get("start_outs") or []) + [d for d in vals if d not in (l.get("start_outs") or [])]
    s["lines"] = [l for l in s.get("lines") or [] if not str(l.get("name") or "").startswith(PREFIX)]
    if s.get("ui"):
        s["ui"].pop("failover", None)
        gone = set(fo.get("step_only") or [])
        if gone and s["ui"].get("step_only"):
            s["ui"]["step_only"] = [d for d in s["ui"]["step_only"] if d not in gone]
    return s


def build(spec: dict, plan: dict, seq_devs) -> tuple[dict, list[str]]:
    """계획 → 새 설계 + 알림. seq_devs(n) = n번 줄의 레지스터(flowgen.seq_devs).

    plan = {
      lines: [{key, name, faults[X…], switch?, alarm?, ok_light?, emitters[Y…](제 한 벌을 내는 Emitter 전부), vision(투입 비전 D — 원료가 나왔는지),
               gate(제 원료가 투입부를 지나는 센서 X), busy[제 줄 이름…](제 한 벌이 끝났는지 볼 줄 — 첫째는 '시작했다가 끝남'을 기다림)}, …]   # 먼저 적은 라인의 고장이 이긴다
      moves: {고장 난 라인 key: [{name, emit(그 원료를 내는 Emitter 하나), wait[줄 이름…](보내기 전에 비어야 할 줄),
                                  legs[{name, tag?, outs[…], until{조건}, limit?}]}, …]}          # 하나씩: 내보내고 → legs를 차례로
      settle: {key: [줄 이름…]}       # 넘긴 것이 다 끝난 뒤(그 줄들이 0단계) 살아 있는 라인 차례로
      hold:   {key: [출력…]}          # 그 라인이 고장인 동안 늘 켜 둘 출력(그 라인 분류기를 우회 쪽으로 등)
      hold_after: {key: [출력…]}      # 같지만 '이미 나온 원료 치우기'가 끝난 뒤부터(치우는 동안 그 분류기를 바깥쪽으로 써야 할 때)
      purge:  {key: {outs[…], sec} | {steps: [{name, outs[…], sec} | {name, wait[줄 이름…], until_step?, limit?}]}}
              # 고장이 난 순간 이미 나와 있던 그 라인의 원료를 치우는 줄(차례 줄은 이것이 끝난 뒤 시작). **컨베이어 위에 Remover를 올려 지우지 말 것** —
              # 분류기가 멈춤 날에 기대어 바깥 바닥의 Remover로 던지게 한다(survey의 sorters[].exits · action purge_exit).
              # 치우는 길이 다른 줄과 설비를 같이 쓰면 wait 걸음으로 그 줄이 빌 때까지 기다린 뒤 던진다.
      guards: [{line(줄 이름), ok[key…](그 라인들이 멀쩡할 때만 시작), not_legs?{turn: key, tags[…]}(그 차례 줄이 그 단계들에 있지 않을 때만)}]
      gated:  [{out(출력), turn: key, off_tags[…]}]   # 양방향으로 만든 벨트의 정방향처럼 평소엔 늘 켜고 그 단계들에서만 끌 출력(늘 켜기에서 빼고 규칙으로)
      extra_lines: [줄 설계…]         # 넘어온 것을 받는 쪽에서 따로 돌릴 줄(이름은 앱이 '고장 대체 · '를 붙임). 조건에 {"type": "@fault"|"@ok", "line": key} ·
                                       값에 "@turn:key"(차례 줄의 단계 레지스터) · "@leg:key:tag"(그 단계 번호)를 쓸 수 있다
      display?: D(숫자 표시 — 고장 난 라인의 차례 번호 1, 2 …), step_only[…]
    }"""
    notes: list[str] = []
    s = strip(spec)
    L = {str(l["key"]): l for l in plan.get("lines") or []}
    keys = [str(l["key"]) for l in plan.get("lines") or []]
    if len(keys) < 2:
        raise ValueError("lines에 라인 둘(이상)을 줄 것")
    name_ix = {l.get("name"): i for i, l in enumerate(s.get("lines") or [])}

    def reg(line_name: str) -> str:
        if line_name in ("본 흐름", "main", ""):
            return seq_devs(0)["step"]
        if line_name not in name_ix:
            raise ValueError(f"설계에 없는 줄: {line_name}")
        return seq_devs(name_ix[line_name] + 1)["step"]

    cmp = lambda d, op, v: {"type": "cmp", "dev": d, "op": op, "value": v}      # noqa: E731
    base_n = len(s.get("lines") or [])
    extra = [copy.deepcopy(x) for x in plan.get("extra_lines") or []]
    # 정리 줄 — 고장이 난 순간 이미 나와 있던 그 라인의 원료를 치운다(사용자: "고장 시연할때 이미 배출된 아이템들을 정리하는 과정도 필요").
    # 고장 한 번에 한 번만 돌게: ① 치우기(sec초 — Remover·불량 배출 쪽 출력을 켠다. 그동안 Emitter는 규칙으로 꺼져 있고 차례 줄은 기다린다) ② 고장이 풀릴 때까지 머묾 ③ (풀린 뒤) 길 위에 남은 것 치우기.
    purge_name, purge_done = {}, {}
    for k in keys:
        pg = (plan.get("purge") or {}).get(k)
        if not pg or not (pg.get("outs") or pg.get("steps")):
            continue
        me = L[k]
        if pg.get("steps"):
            # 여러 걸음 — [{name, outs, sec} | {name, wait: [줄 이름 …], until_step?: n, limit?}]: 치우는 길이 다른 줄과 설비를 같이 쓰면 그 줄이 빌 때까지 기다린 뒤 던진다.
            # wait의 줄은 0단계(또는 until_step보다 뒤 단계 — 그 설비를 다 쓴 뒤)일 때 넘어간다.
            st = []
            for j, q in enumerate(pg["steps"]):
                nm_q = str(q.get("name") or f"이미 나온 원료 치우기 {j + 1}")
                if q.get("wait"):
                    cs = []
                    for w in q["wait"]:
                        free = cmp(reg(w), "=", 0)
                        cs.append({"type": "any", "conds": [free, cmp(reg(w), ">", int(q["until_step"]))]} if q.get("until_step") else free)
                    st.append({"name": nm_q, "outs": list(q.get("outs") or []), "until": cs[0] if len(cs) == 1 else {"type": "all", "conds": cs}, "limit": float(q.get("limit") or 60)})
                else:
                    st.append({"name": nm_q, "outs": list(q.get("outs") or []), "until": {"type": "time", "sec": float(q.get("sec") or 10)}})
        else:
            st = [{"name": "이미 나온 원료 치우기", "outs": list(pg["outs"]), "until": {"type": "time", "sec": float(pg.get("sec") or 12)}}]
        purge_done[k] = len(st) + 1                           # '고장이 풀릴 때까지' 단계 = 치우기가 끝났다는 표시
        st.append({"name": "고장이 풀릴 때까지", "outs": [], "until": {"type": "all", "conds": _ok_conds(me)}})
        if pg.get("clear_outs"):
            st.append({"name": "풀린 뒤 길 위에 남은 것 치우기", "outs": list(pg["clear_outs"]), "until": {"type": "time", "sec": float(pg.get("clear_sec") or 8)}})
        nm = f"{me.get('name', k)} 고장 — 처음에 이미 나온 원료 치우기"
        extra.append({"name": nm, "start_when": {"type": "@fault", "line": k}, "steps": st})
        purge_name[k] = PREFIX + nm
    turn_ix = {k: base_n + len(extra) + i for i, k in enumerate(k for k in keys if (plan.get("moves") or {}).get(k))}
    turn_reg = {k: seq_devs(i + 1)["step"] for k, i in turn_ix.items()}
    for i, x in enumerate(extra):
        x["name"] = PREFIX + str(x.get("name") or f"받는 줄 {i + 1}")
        name_ix[x["name"]] = base_n + i
    leg_no: dict[str, dict[str, int]] = {}
    lines_new = []
    for n_turn, k in enumerate(k for k in keys if (plan.get("moves") or {}).get(k)):
        me, others = L[k], [L[o] for o in keys if o != k]
        if len(others) != 1:
            raise ValueError("지금은 두 라인 사이의 대체만 만든다")
        mate = others[0]
        steps, tags = [], {}
        def add(name, outs, until, limit=None, tag=None):
            steps.append({"name": name[:40], "outs": list(outs or []), "until": until, **({"limit": limit} if limit else {})})
            if tag:
                tags.setdefault(tag, []).append(len(steps))
        if k in purge_name:                                   # 치우기가 끝난 뒤(정리 줄이 2단계 '고장이 풀릴 때까지'에 머무는 동안)에만 넘기기 시작
            add("이미 나온 원료를 다 치울 때까지", [], cmp(reg(purge_name[k]), "=", purge_done[k]), 120)
        for mv in plan["moves"][k]:
            for w in mv.get("wait") or []:
                add(f"{w[:24]} 줄이 빌 때까지", [], cmp(reg(w), "=", 0), 150)
            legs = mv.get("legs") or []
            add(f"{me.get('name', k)} 차례 — {mv.get('name', '원료')} 하나 내보내기", [mv["emit"]] + list((legs[0].get("outs") if legs and mv.get("emit_with_first") else []) or []),
                cmp(me["vision"], ">", 0), 240)
            for lg in legs:
                add(str(lg.get("name") or "옮기기"), lg.get("outs"), copy.deepcopy(lg["until"]), lg.get("limit") or 60, lg.get("tag"))
        for w in (plan.get("settle") or {}).get(k) or []:
            add(f"{w[:24]} 줄이 끝날 때까지", [], cmp(reg(w), "=", 0), 150)
        em = list(mate.get("emitters") or [])
        for i in range(len(em)):
            add(f"{mate.get('name', mate['key'])} 차례 — 제 원료 {i + 1}", em, cmp(mate["vision"], ">", 0), 240 if i == 0 else 90)
            add("지나감" + (" — Emitter 끔" if i == len(em) - 1 else ""), em if i < len(em) - 1 else [], cmp(mate["vision"], "=", 0), 30)
        for i in range(len(em)):
            add(f"제 원료 {i + 1}이 투입부에", [], {"type": "on", "dev": mate["gate"]}, 90)
            add("지나감", [], {"type": "off", "dev": mate["gate"]}, 30)
        for i, b in enumerate(mate.get("busy") or []):
            if i == 0:
                add(f"제 것이 {b[:20]} 줄에 들어갈 때까지", [], cmp(reg(b), ">", 0), 30)
            add(f"{b[:24]} 줄이 끝날 때까지", [], cmp(reg(b), "=", 0), 150)
        ok_me = {"type": "all", "conds": _ok_conds(me)}
        for st in steps:                                      # 고장이 풀리면 곧바로 끝까지 넘어가 0단계로 · 숫자 표시
            st["until"] = {"type": "any", "conds": [st["until"], ok_me]}
            if plan.get("display"):
                st["sets"] = [{"dev": plan["display"], "value": n_turn + 1}]
        when = _fault(me) if n_turn == 0 else {"type": "all", "conds": [_fault(me)] + [c for o in keys[:keys.index(k)] for c in _ok_conds(L[o])]}
        lines_new.append({"name": PREFIX + f"{me.get('name', k)} 고장 → {mate.get('name', mate['key'])} 설비로(하나씩 넘기고 · 그다음 제 한 벌)", "start_when": when, "steps": steps})
        leg_no[k] = {t: v for t, v in tags.items()}

    def expand(o):
        if isinstance(o, dict):
            if o.get("type") == "@fault":
                return _fault(L[str(o["line"])])
            if o.get("type") == "@ok":
                return {"type": "all", "conds": _ok_conds(L[str(o["line"])])}
            return {k: expand(v) for k, v in o.items()}
        if isinstance(o, list):
            return [expand(v) for v in o]
        if isinstance(o, str) and o.startswith("@turn:"):
            return turn_reg[o[6:]]
        if isinstance(o, str) and o.startswith("@leg:"):
            _, k, t = o.split(":", 2)
            return leg_no[k][t][0]
        if isinstance(o, str) and o.startswith("@reg:"):
            return reg(o[5:])
        return o
    extra = [expand(x) for x in extra]
    lines_new = [expand(x) for x in lines_new]

    def not_in(turn: str, tags: list) -> list:
        nums = sorted(n for t in tags for n in leg_no[turn].get(t, []))
        if not nums:
            return []
        return [{"type": "any", "conds": [cmp(turn_reg[turn], "<", nums[0]), cmp(turn_reg[turn], ">", nums[-1])]}]

    rules = [{"when": {"type": "all", "conds": [c for k in keys for c in _ok_conds(L[k])]}, "outs": [e for k in keys for e in L[k].get("emitters") or []]}]
    for k in keys:
        if (plan.get("hold") or {}).get(k):
            rules.append({"when": _fault(L[k]), "outs": list(plan["hold"][k])})
        if (plan.get("hold_after") or {}).get(k):             # 치우기가 끝난 뒤부터 켤 출력(치우는 동안 분류기를 다른 쪽으로 써야 할 때)
            w = _fault(L[k])
            if k in purge_name:
                w = {"type": "all", "conds": [w, cmp(reg(purge_name[k]), "=", purge_done[k])]}
            rules.append({"when": w, "outs": list(plan["hold_after"][k])})
        if L[k].get("alarm"):
            rules.append({"when": _fault(L[k]), "outs": [L[k]["alarm"]]})
        if L[k].get("ok_light"):
            rules.append({"when": {"type": "all", "conds": _ok_conds(L[k])}, "outs": [L[k]["ok_light"]]})
    moved: dict[str, list] = {}
    for g in plan.get("gated") or []:
        d, t = g["out"], str(g["turn"])
        nums = sorted(n for tg in g.get("off_tags") or [] for n in leg_no[t].get(tg, []))
        if not nums:
            continue
        rules += [{"when": cmp(turn_reg[t], "<", nums[0]), "outs": [d]}, {"when": cmp(turn_reg[t], ">", nums[-1]), "outs": [d]}]
        for key in ("cont_outs", "start_outs", "always_on"):
            if d in (s.get(key) or []):
                s[key] = [x for x in s[key] if x != d]
                moved.setdefault(key, []).append(d)
        for l in s.get("lines") or []:
            if d in (l.get("start_outs") or []):
                l["start_outs"] = [x for x in l["start_outs"] if x != d]
                moved.setdefault(l["name"], []).append(d)
        s["rules"] = [r for r in s.get("rules") or [] if r.get("outs") != [d]]          # 그 출력만 켜던 예전 규칙(벨트 규칙)은 위 둘로 바뀐다
    all_em = {e for k in keys for e in L[k].get("emitters") or []}
    for key in ("start_outs", "always_on", "cont_outs"):          # Emitter는 규칙 하나로만(차례 줄이 번갈아 켜야 한다)
        hit = [d for d in s.get(key) or [] if d in all_em]
        if hit:
            s[key] = [d for d in s[key] if d not in all_em]
            moved.setdefault(key, []).extend(hit)
    for l in s.get("lines") or []:
        hit = [d for d in l.get("start_outs") or [] if d in all_em]
        if hit:
            l["start_outs"] = [d for d in l["start_outs"] if d not in all_em]
            moved.setdefault(l["name"], []).extend(hit)
    guards: dict[str, dict] = {}
    for g in plan.get("guards") or []:
        hit = [l for l in s.get("lines") or [] if l.get("name") == g["line"]]
        if not hit:
            notes.append(f"가드를 걸 줄이 설계에 없다: {g['line']}")
            continue
        l = hit[0]
        guards[l["name"]] = {"start": l.get("start"), "start_when": copy.deepcopy(l.get("start_when"))}
        conds = []
        if l.get("start"):
            conds.append({"type": "on", "dev": l["start"]})
        w = l.get("start_when")
        if isinstance(w, dict):
            conds += w["conds"] if w.get("type") == "all" else [w]
        for k in g.get("ok") or []:
            conds += _ok_conds(L[str(k)])
        nl = g.get("not_legs") or {}
        if nl:
            conds += not_in(str(nl["turn"]), nl.get("tags") or [])
        l["start"] = None
        l["start_when"] = conds[0] if len(conds) == 1 else {"type": "all", "conds": conds}
    s["rules"] = list(s.get("rules") or []) + rules
    s["lines"] = list(s.get("lines") or []) + extra + lines_new
    ui = s.setdefault("ui", {})
    so = list(plan.get("step_only") or [])
    ui["step_only"] = list(ui.get("step_only") or []) + [d for d in so if d not in (ui.get("step_only") or [])]
    ui["failover"] = {"plan": plan, "rules": rules, "guards": guards, "moved": moved, "step_only": so, "turn_regs": turn_reg, "legs": leg_no}
    notes.append(f"줄 {len(extra) + len(lines_new)}개 · 규칙 {len(rules)}개 · 가드 {len(guards)}곳을 만들었다. 차례 줄의 단계 레지스터: " + ", ".join(f"{L[k].get('name', k)} 고장 = {r}" for k, r in turn_reg.items()))
    return s, notes


def remover_lift(conveyor: dict) -> float:
    """컨베이어 위에 놓는 Remover가 그 컨베이어보다 얼마나 위인가(미터) — Factory IO 기본 장면에서 읽은 값:
    벨트 컨베이어 + 0.75(Sorting by Weight 3곳) · 롤러 컨베이어 + 0.5(Automated Warehouse 등 8곳). 이보다 낮으면 원료에 닿지 않는다."""
    return 0.75 if "Belt" in str(conveyor.get("prefab") or "") else 0.5


def purge_spots(layout: dict, belts: list[str]) -> tuple[list[dict], list[str]]:
    """이미 나온 원료를 치울 Remover 자리 — belts(컨베이어의 출력 장치)마다 **가는 쪽 끝 0.4 m 앞, 벨트 위**. 그 벨트 끝 0.9 m 안에 Remover가 이미 있으면 그것을 쓴다.
    Remover는 켜져 있는 동안 제 자리의 물체를 지운다(평소엔 꺼 둔다) — 불량 배출 길(분류기 → 배출 컨베이어 → Remover)이 없는 자리에서도 벨트만 돌리면 그리로 흘러와 사라진다.
    → ([{belt, name, have(이미 있는 Remover의 장치) | install{prefab, x, z, y, like}}], 알림)"""
    P = layout.get("parts") or []
    removers = [(i, p) for i, p in enumerate(P) if str(p.get("prefab") or "").startswith("Remover")]
    out, notes = [], []
    for d in belts or []:
        d = str(d).upper()
        hit = [p for p in P if any(t.get("device") == d for t in p.get("tags") or [])]
        if not hit or not hit[0].get("len"):
            notes.append(f"{d}: 길이를 아는 컨베이어가 아니다")
            continue
        b = hit[0]
        fx, fz = float(b.get("fx") or 0), float(b.get("fz") or 0)
        h = float(b["len"]) / 2
        ex, ez = b["x"] + fx * (h - 0.4), b["z"] + fz * (h - 0.4)
        near = [(math.hypot(p["x"] - ex, p["z"] - ez), p) for _i, p in removers]
        near = sorted((x for x in near if x[0] <= 0.9), key=lambda x: x[0])
        row = {"belt": d, "name": _name(b), "at": [round(ex * 8) / 8, round(ez * 8) / 8]}
        y = round((float(b.get("y") or 0.375) + remover_lift(b)) * 8) / 8
        if near:
            row["have"] = (near[0][1].get("tags") or [{}])[0].get("device")
            on_belt = _dist_seg((near[0][1]["x"], near[0][1]["z"]), _seg(b)) <= 0.2      # 벨트 끝 너머 바닥에 놓인 것(보관함)은 낮은 것이 맞다
            if on_belt and float(near[0][1].get("y") or 0) < y - 0.01:
                # 벨트 면보다 아래에 놓인 Remover는 원료에 닿지 않아 켜도 아무것도 안 지운다(2026-11-28 Twin-Cell에서 화면으로 확인)
                row["low"] = {"y": near[0][1].get("y"), "need_y": y}
                notes.append(f"{row['have']}: Remover가 너무 낮다(높이 {near[0][1].get('y')} — 벨트 면보다 아래라 원료에 닿지 않는다). gxw_scene_move로 y {y}까지 올릴 것")
        elif removers:
            row["install"] = {"prefab": "Remover", "x": round(ex * 8) / 8, "z": round(ez * 8) / 8, "y": y,
                              "like": removers[0][0], "name": f"Purge | {_name(b)}"}
        else:
            row["install"] = {"prefab": "Remover", "x": round(ex * 8) / 8, "z": round(ez * 8) / 8, "y": y, "name": f"Purge | {_name(b)}"}
        out.append(row)
    return out, notes


def purge_exit_items(layout: dict, sorter: str, side: str | None = None) -> tuple[dict, list[dict], list[str]]:
    """분류기가 원료를 **바깥 바닥의 Remover로 던지는 자리**를 만든다(사용자: "remover를 컨베이어에 설치하는건 반칙" · "롤러랑 컨베이어 연계해서 바닥에 있는 remover(없으면 설치)").
    sorter = 그 휠 분류기의 출력 장치 가운데 하나. 옆(left·right) 가운데 컨베이어가 없는 쪽이 바깥이다(side로 고를 수 있다).
    2026-11-28 Twin-Cell에서 확인: 앞 틈에 멈춤 날을 세우고 그쪽 Left/Right + 구동이면, 뒤에서 온 원료도(2/2) 옆에서 온 원료도(4/4 — 반대쪽 옆 컨베이어를 거꾸로 돌려 들여보냄)
    날에 기대어 분류기 밖으로 미끄러져 바닥 Remover에서 사라진다. 휠 분류기는 **거꾸로는 못 지나간다**(되돌린 원료가 앞 가장자리에 걸린다) — 치우는 길은 늘 앞으로 흐르게 짤 것.
    → (exit{side, turn, drive, blade, remover, floor_at, blade_at}, gxw_scene_install에 줄 항목들, 알림)"""
    P = layout.get("parts") or []
    sv = survey(layout)
    d = str(sorter or "").upper()
    hit = next((s for s in sv["sorters"] if d in (s["left"], s["right"], s["drive"])), None)
    if not hit:
        return {}, [], [f"{d}: 휠 분류기의 출력이 아니다 — survey의 sorters에서 left·right·drive 가운데 하나를 줄 것"]
    ex = [e for e in hit["exits"] if not side or e["side"] == side]
    if not ex:
        return {}, [], [f"분류기 '{hit['name']}'의 옆은 양쪽 다 컨베이어다 — 바깥으로 뺄 자리가 없다. 옆이 빈 다른 분류기까지 앞으로 흘려보내 거기서 던질 것(survey의 exits)"]
    e = ex[0]
    items, notes = [], []
    me = P[hit["part"]]
    if not e["blade"]:
        blades = [(i, p) for i, p in enumerate(P) if str(p.get("prefab") or "").startswith("StopBlade")]
        it = {"prefab": "StopBlade", "x": e["blade_at"][0], "z": e["blade_at"][1], "name": f"Purge blade | {hit['name']}"}
        if blades:
            i, b = blades[0]
            a0 = math.degrees(math.atan2(float(b.get("fz") or 0), float(b.get("fx") or 0)))
            a1 = math.degrees(math.atan2(float(me.get("fz") or 0), float(me.get("fx") or 0)))
            it.update({"like": i, "y": b.get("y"), "turn": round((a1 - a0) % 360)})
        else:
            it["y"] = round((float(me.get("y") or 0.625) + 0.125) * 8) / 8
            notes.append("장면에 본뜰 멈춤 날이 없다 — 기본 장면에서 빌려 온다. 놓은 뒤 gxw_try로 켬/끔에 따라 실제로 오르내리는지 볼 것")
        items.append(it)
    if not e["remover"]:
        floor = sorted(((float(p.get("y") or 9), i) for i, p in enumerate(P) if str(p.get("prefab") or "").startswith("Remover")))
        it = {"prefab": "Remover", "x": e["floor_at"][0], "z": e["floor_at"][1], "y": 0.5, "name": f"Purge floor | {hit['name']}"}
        if floor and floor[0][0] <= 0.6:
            it.update({"like": floor[0][1], "y": floor[0][0]})
        items.append(it)
    return {**e, "drive": hit["drive"], "sorter": hit["name"]}, items, notes


def panel_items(layout: dict, x: float, z: float, name: str = "Failover panel") -> tuple[list[dict], list[str]]:
    """시연 패널을 놓을 목록 — 장면에 있는 배전함 패널의 부품(배전함 · StartPushButton · Selector · DigitalDisplay)을 본뜬다(앞면 0.25 m · 좌우 ±0.125 · 높이 1.375/1.5/1.625).
    → (gxw_scene_install에 줄 항목들[{prefab, x, z, y, like(설비 번호), name}], 없는 부품 알림)"""
    P = layout.get("parts") or []
    def first(prefab):
        return next((i for i, p in enumerate(P) if str(p.get("prefab") or "") == prefab), None)
    board = first("ElectricSwitchboard")
    miss = [pf for pf in ("ElectricSwitchboard", "Selector") if first(pf) is None]
    if board is None:
        return [], [f"장면에 본뜰 패널 부품이 없다: {', '.join(miss)} — gxw_scene_install로 기본 장면에서 빌려 올 것"]
    b = P[board]
    fx, fz = float(b.get("fx") or 1), float(b.get("fz") or 0)
    # 그 패널의 버튼들이 배전함에서 어느 쪽으로 0.25 떨어져 있는지 보고 같은 쪽으로
    btn = [p for p in P if str(p.get("prefab") or "").endswith("PushButton") and math.hypot(p["x"] - b["x"], p["z"] - b["z"]) <= 0.45]
    ox, oz = ((btn[0]["x"] - b["x"]), (btn[0]["z"] - b["z"])) if btn else (-fz * 0.25, -fx * 0.25)
    front = (0.25 * (1 if oz > 0.1 else -1 if oz < -0.1 else 0) if abs(oz) > abs(ox) else 0.0)
    fxo = (0.25 * (1 if ox > 0.1 else -1) if abs(ox) >= abs(oz) else 0.0)
    side = (0.125, 0.0) if front else (0.0, 0.125)             # 버튼이 늘어선 방향
    at = lambda s_, y: {"x": x + fxo + side[0] * s_, "z": z + front + side[1] * s_, "y": y}      # noqa: E731
    items = [{"prefab": "ElectricSwitchboard", "x": x, "z": z, "y": b.get("y") or 1.5, "like": board}]
    for pf, s_, y, nm in (("StartPushButton", -1, 1.625, "Line 1 OK"), ("StartPushButton", 1, 1.625, "Line 2 OK"),
                          ("Selector", -1, 1.5, "Line 1 fault demo"), ("Selector", 1, 1.5, "Line 2 fault demo"), ("DigitalDisplay", 0, 1.375, "Mode")):
        i = first(pf)
        if i is None:
            miss.append(pf)
            continue
        items.append({"prefab": pf, **at(s_, y), "like": i, "name": f"{name} | {nm}"})
    return items, ([f"장면에 없어 빼고 놓는다: {', '.join(sorted(set(miss)))}"] if miss else [])
