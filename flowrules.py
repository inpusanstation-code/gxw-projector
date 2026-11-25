"""공장은 끊임없이 돈다 — 앱이 늘 지키는 기본 원칙과 그 검사·고침.

사용자(2026-11-25): "흐름까지 다 그려놨는데 뜬금없이 컨베이어가 멈추거나 하는 일은 기본적으로 없게", "기본적으로 공장은 끊임없이 계속 공정이 이어져야 공장이라는 뻔한 사실을 앱에게 기본적으로 주입".
순서 회로는 줄마다 부품 하나만 따라가고, 컨베이어는 그 단계에서만 켜진다 — 그래서 부품이 지나간 뒤 컨베이어가 서고, 다음 부품은 벨트 한가운데서 멈춘다.

`PRINCIPLE` = 모든 AI 지시문(설계 채우기·고치기·흐름 고치기·자율 QA)에 붙는 원칙 글.
`transport(layout)` = 흐르기만 하는 컨베이어(그 위·바로 끝에 멈춰 세울 설비가 없다) → 멈출 이유가 없다.
`check(spec, layout)` = 이 설계에서 끊기는 곳 {issues[{kind, text, devs}], stops[장치], text(AI에게 줄 글)}.
`continuous_ops(spec, layout)` = AI 없이 고칠 수 있는 것: 연속 투입(feed_cont) 켜기 + 흐르기만 하는 컨베이어를 cont_outs에(연속 투입이면 단계와 상관없이 늘 돈다)."""
from __future__ import annotations

import math
import re

LONG = 12                                                   # 한 줄의 단계가 이보다 많으면 '부품 하나만 따라가는 긴 줄'
STATION = re.compile(r"Pusher|PickNPlace|PickAndPlace|Palletizer|Gantry|Position|StopBlade|RollerStop|Stopper|MachiningCenter|Assembl|Turntable|Sorter|"
                     r"Elevator|Lift|Crane|Stacker|Robot|Clamp|Transfer|Weigh|Scale", re.I)
FEEDS = re.compile(r"MachiningCenter|Assembl|Turntable|Elevator|Lift|Crane|Stacker|Transfer", re.I)   # 끝에 이것이 붙은 컨베이어는 들여보낼 때만 켠다(앞에서 줄 세움)
REVERSE = re.compile(r"reverse|backward|back\b|−|\s-\s*$|역|후진", re.I)

PRINCIPLE = """A FACTORY KEEPS FLOWING — this is the default, not an option.
Every stop must have a reason. Only two reasons are allowed:
  (1) PROCESS: a part must stand still for work — clamp, pick-and-place, machine entry, stopper, pusher, turntable, lift, crane, scale reading.
  (2) BOTTLENECK: the next station/zone is still busy, so the part waits (queues) until it is free and then moves on by itself.
Anything else is a bug: a conveyor that stands still with a part on it while the next place is free, a conveyor that is only on in one step so it stops as soon as the part passes, a line that waits on a sensor nothing will trigger.
How to build that:
- Continuous feed is ON ("feed_cont": true); the emitter interval matches the slowest station, so parts neither pile up nor starve.
- A conveyor that only carries parts (no station on it) runs whenever the line runs — "cont_outs" — not only inside one step. Parts then queue at the end of it when the next station is busy (that is the allowed bottleneck stop) and move on as soon as it is free.
- One sequence follows ONE part. A long line (many steps) handles one part at a time and everything else in it waits for nothing — split it into modules, one per station/zone, each starting when a part reaches it and handing over when the next module is free (start_when on the next module's step register = 0).
- When a line goes back to step 0, nothing that still carries other parts may stop.
- When you keep a stop, name its reason (process or bottleneck) in "summary".

BASIC FLOW CONNECTIONS — every factory follows these; check them before anything else:
- PARTS MEET, THEY ARE NOT TIMED. Where two flows join (product onto a pallet, lid onto a base, box into a lift), the carrier is called by the station that needs it:
  the line that has the product releases ONE pallet/base (emitter on only while the place sensor is still empty — a step "sort": [{"when": {"type": "off", "dev": place sensor}, "outs": [carrier emitter]}]),
  moves it until the place sensor is ON, and only then transfers the product. A carrier emitter (pallets, bases) NEVER goes in "always_on", "cont_outs" or "start_outs" — with continuous feed those are always on and pallets come with no product.
- A STATION WAITS FOR WHAT IT HANDLES. Grab/clamp/place steps end on the unit's feedback (Item detected, Clamped, at limit, the place sensor), not on time alone; before putting something down, the receiving place must already be occupied/ready (pallet in place sensor ON).
- A MOVE ENDS ON THE SENSOR WHERE THE PART ARRIVES. Time-only steps are for fixed short motions (a 0.3 s lift), never for "the part has probably arrived".
- A BELT IN THE FLOW RUNS UNTIL A PART REACHES ITS END SENSOR. Steps decide when the part leaves that sensor; the belt never stops just because its line is busy with another part (add a "rules" entry: when the end sensor is free → belt on).
- UNIT WIRING IS THE APP'S STANDARD. Assembly stations, transfers (clamp/positioner + pick-and-place), belts and continuous feed are wired by the app from each unit's purpose — keep that order; your job is to fine-tune timing, angles and positions, not to rewrite the unit sequence.
- TURNTABLES TURN ONLY WHEN THE ITEM IS CENTRED AND STILL. Roll the item in until the table's centre (or end) sensor, stop rolling, settle ~0.5 s, then turn; never roll while turning. Turning a moving item skews or tips it.
- PUT IT IN THE MIDDLE. When something is placed on a pallet or box, the carrier first stops with its CENTER under the gripper's drop point (a sensor sees the front edge — move on by the extra distance), then the part is put down. Never place on an edge.
- NOTHING IS SENT AHEAD. A line may release a part only when the next station is free and the part it will meet is there or on its way."""


def _conveyors(layout: dict) -> list[dict]:
    return [p for p in layout.get("parts") or [] if p.get("kind") == "conveyor" and p.get("len")]


def _near_belt(q: dict, p: dict, side: float = 1.1, extra: float = 0.35) -> bool:
    dx, dz = p["x"] - q["x"], p["z"] - q["z"]
    al = dx * q["fx"] + dz * q["fz"]
    perp = abs(-dx * q["fz"] + dz * q["fx"])
    return abs(al) <= q["len"] / 2 + extra and perp <= side and abs((p.get("y") or 0) - (q.get("y") or 0)) <= 2.5


def _drive(q: dict) -> str:
    outs = [t for t in q.get("tags") or [] if t.get("device") and str(t.get("device")).upper().startswith("Y")]
    fw = [t for t in outs if not REVERSE.search(str(t.get("name") or ""))]
    return str((fw or outs or [{}])[0].get("device") or "").upper()


def transport(layout: dict) -> dict:
    """흐르기만 하는 컨베이어 {장치: 이름} — 그 위(벨트 둘레)에 멈춰 세울 설비가 없고, 나가는 끝에 가공기·턴테이블·리프트·크레인이 붙어 있지 않은 것"""
    parts = layout.get("parts") or []
    out = {}
    for q in _conveyors(layout):
        dev = _drive(q)
        if not dev:
            continue
        if any(p is not q and STATION.search(str(p.get("prefab") or "")) and _near_belt(q, p) for p in parts):
            continue
        h = q["len"] / 2
        ex, ez = q["x"] + q["fx"] * h, q["z"] + q["fz"] * h
        if any(p is not q and FEEDS.search(str(p.get("prefab") or "")) and math.hypot(p["x"] - ex, p["z"] - ez) <= 1.6 for p in parts):
            continue
        nm = next((t["name"] for t in q.get("tags") or [] if str(t.get("device") or "").upper() == dev), q.get("prefab") or dev)
        out[dev] = nm
    return out


def _seqs(spec: dict):
    yield "본 흐름", spec.get("steps") or []
    for n, ln in enumerate(spec.get("lines") or [], 1):
        yield (ln.get("name") or f"병렬 줄 {n}"), ln.get("steps") or []


CARRIER = re.compile(r"pallet|팔레트|\bbase\b|베이스|받침|\bbox\b|박스|상자|tray|트레이", re.I)
CARRIER_LEN = {"pallet": 1.0, "box": 0.5}                 # 받침의 길이(진행 방향, m) — 어림. 가운데 맞추기는 이것으로 시작하고 화면으로 미세 조정한다
BELT_V, ROLLER_V = 0.6, 0.45                              # Factory IO 설명서의 컨베이어 속도(m/s, 장면 시간) — pace.py와 같은 값
FEEDBACK = re.compile(r"item detected|detected|clamped|limit|집힌|감지", re.I)
HANDLE = re.compile(r"grab|clamp|집기|클램프", re.I)


def carriers(layout: dict) -> dict:
    """받침(팔레트·베이스)을 내는 Emitter {장치: 이름} — 이름으로 가린다(Emitter 설비의 태그·설비 이름에 pallet·팔레트·base)"""
    out = {}
    for p in layout.get("parts") or []:
        if "Emitter" not in str(p.get("prefab") or ""):
            continue
        for t in p.get("tags") or []:
            d = str(t.get("device") or "").upper()
            if d.startswith("Y") and CARRIER.search(str(t.get("name") or "")):
                out[d] = t.get("name") or d
    return out


def _unit_of(layout: dict, dev: str):
    for p in layout.get("parts") or []:
        if any(str(t.get("device") or "").upper() == dev for t in p.get("tags") or []):
            return p
    return None


def blind_steps(spec: dict, layout: dict) -> list[dict]:
    """집기·클램프를 **시작하는** 단계가 그 설비의 되돌림 신호(Item detected·Clamped …)가 있는데도 시간으로만 넘어가는 곳(잡은 채 옮기는 단계는 괜찮다)"""
    out = []
    for name, sts in _seqs(spec):
        for k, st in enumerate(sts, 1):
            u = st.get("until") or {}
            if u.get("type") != "time":
                continue
            prev = {str(x).upper() for x in (sts[k - 2].get("outs") or [])} if k > 1 else set()
            for d in st.get("outs") or []:
                d = str(d).upper()
                if d in prev:
                    continue
                p = _unit_of(layout, d)
                if not p:
                    continue
                t = next((t for t in p.get("tags") or [] if str(t.get("device") or "").upper() == d), {})
                if not HANDLE.search(str(t.get("name") or "")):
                    continue
                fb = [x for x in p.get("tags") or [] if str(x.get("device") or "").upper().startswith("X") and FEEDBACK.search(str(x.get("name") or ""))]
                if fb:
                    out.append({"line": name, "k": k, "dev": d, "name": str(t.get("name") or ""), "sec": u.get("sec"), "feedback": [f"{str(x['device']).upper()} {x.get('name')}" for x in fb]})
                    break
    return out


def check(spec: dict, layout: dict) -> dict:
    """끊기는 곳: 연속 투입이 꺼져 있음 · 흐르기만 하는 컨베이어가 단계에서만 켜짐(부품이 지나간 뒤 선다) · 단계가 긴 줄(부품 하나만 따라감)"""
    spec = spec or {}
    tr = transport(layout or {})
    steady = {str(d).upper() for d in (spec.get("always_on") or []) + (spec.get("cont_outs") or [])}
    stepped = {str(d).upper() for _, sts in _seqs(spec) for st in sts for d in st.get("outs") or []}
    issues, stops = [], []
    if not spec.get("feed_cont"):
        issues.append({"kind": "feed", "text": "연속 투입이 꺼져 있습니다 — 부품이 하나씩만 나와 한 바퀴를 다 돌 때까지 다음 것이 안 나옵니다", "devs": []})
    stops = sorted(d for d in stepped if d in tr and d not in steady)
    if stops:
        issues.append({"kind": "stop", "text": f"흐르기만 하는 컨베이어 {len(stops)}개가 단계에서만 켜집니다 — 부품이 지나가면 서고, 다음 부품이 벨트 위에서 멈춥니다: "
                       + ", ".join(f"{d} {tr[d].split(' | ')[-1]}" for d in stops[:12]) + (" …" if len(stops) > 12 else ""), "devs": stops})
    car = carriers(layout or {})
    pre = {str(d).upper() for d in (spec.get("always_on") or []) + (spec.get("cont_outs") or []) + (spec.get("start_outs") or [])}
    pre |= {str(d).upper() for ln in spec.get("lines") or [] for d in (ln.get("start_outs") or [])}
    early = sorted(d for d in car if d in pre)
    if early:
        issues.append({"kind": "carrier", "text": f"받침(팔레트·베이스) Emitter {len(early)}개가 늘·대기 중에 켜져 제품이 없어도 팔레트가 나옵니다: "
                       + ", ".join(f"{d} {car[d].split(' | ')[0]}" for d in early)
                       + " — 그 받침을 쓰는 줄이 제품이 왔을 때 한 장만 부르게(그 자리 센서가 꺼져 있는 동안만 켜고, 센서가 켜질 때까지 옮긴 뒤 싣기)", "devs": early})
    for b in blind_steps(spec, layout or {}):
        issues.append({"kind": "blind", "text": f"'{b['line']}' {b['k']}단계가 {b['dev']} {b['name'].split(' | ')[-1]}를 {b['sec']}초로만 넘어갑니다 — 집힌 것을 확인하지 않음"
                       f"(되돌림 신호: {', '.join(b['feedback'][:3])}로 넘어가게)", "devs": [b["dev"]]})
    br = belt_rules(spec, layout or {})
    if br:
        issues.append({"kind": "belt", "text": f"흐름에 있는 벨트 {len(br)}개가 그 부품을 옮기는 단계에서만 돕니다 — 다음 부품을 실은 채 이유 없이 섭니다: "
                       + ", ".join(f"{b['dev']} {str(b['name']).split(' | ')[0]}" for b in br[:10]) + (" …" if len(br) > 10 else "")
                       + " → 끝 센서에 부품이 닿을 때까지는 늘 돌게(늘 보는 규칙)", "devs": [b["dev"] for b in br]})
    for ti in transfer_issues(spec, layout or {}):
        issues.append({"kind": "station", "text": ti["text"], "devs": []})
    for nm in transfer_unused(spec, layout or {}):
        issues.append({"kind": "station", "text": f"집게 '{nm}'을 설계가 쓰지 않습니다 — 표준 옮겨 싣기 줄을 넣으면 됩니다", "devs": []})
    for ci in crane_issues(spec, layout or {}):
        issues.append({"kind": "station", "text": ci["text"], "devs": []})
    for d in turntable_guard(spec, layout or {})[1]:
        issues.append({"kind": "station", "text": "턴테이블 — " + d + " (돌리기 전에 가운데에서 멈춰야 각도가 안 틀어지고 안 엎어진다)", "devs": []})
    used_o = {str(x).upper() for _, sts in _seqs(spec) for s in sts for x in s.get("outs") or []} | {str(x).upper() for r in spec.get("rules") or [] for x in r.get("outs") or []}
    for m in machines(layout or {}):
        if m["start"] not in used_o and m["entry"]:
            issues.append({"kind": "station", "text": f"가공기 '{m['name']}'을 설계가 쓰지 않습니다 — 표준 가공(입구에 원료 → Start를 가공이 끝날 때까지)을 넣으면 됩니다", "devs": []})
    for dv in diverters(layout or {}):
        if not any(d in used_o for d in dv["outs"]) and dv["trigger"] and (dv["crit"] or dv.get("high")):
            how = f"비전 {dv['crit']}로 색에 따라" if dv["crit"] else f"높이({dv['high']})에 따라"
            issues.append({"kind": "station", "text": f"분류 설비 '{dv['name']}'을 설계가 쓰지 않습니다 — {how} 나누는 규칙을 넣으면 됩니다(임의 기준)", "devs": []})
    for nm in crane_unused(spec, layout or {}):
        issues.append({"kind": "station", "text": f"창고 '{nm}'을 설계가 쓰지 않습니다 — 표준 창고(넣는 줄 + 꺼내는 줄 · 칸 표)를 넣으면 됩니다", "devs": []})
    for si in station_issues(spec, layout or {}):
        issues.append({"kind": "station", "text": si["text"], "devs": []})
    for name, sts in _seqs(spec):
        if len(sts) > LONG:
            issues.append({"kind": "long", "text": f"'{name}'은 단계가 {len(sts)}개인 한 줄이라 부품을 하나씩만 따라갑니다 — 설비·구역마다 모듈로 나눠야 여러 부품이 동시에 흐릅니다", "devs": []})
    text = ""
    if issues:
        text = "[끊김 점검 — 공장은 끊임없이 돌아야 한다. 아래를 고칠 것]\n" + "\n".join("- " + i["text"] for i in issues)
    return {"issues": issues, "stops": stops, "transport": tr, "text": text}


def continuous_ops(spec: dict, layout: dict) -> tuple[list[dict], list[str]]:
    """AI 없이 바로 고칠 수 있는 것 → (ops, 한 일 글들): 연속 투입 켜기 + 흐르기만 하는 컨베이어를 cont_outs에. 긴 줄 나누기는 AI(또는 split_line)의 몫."""
    c = check(spec, layout)
    ops, did = [], []
    if not (spec or {}).get("feed_cont"):
        ops.append({"op": "set", "path": "feed_cont", "value": True})
        did.append("연속 투입을 켰습니다")
    if c["stops"]:
        ops.append({"op": "set", "path": "cont_outs", "value": list(dict.fromkeys([str(d).upper() for d in (spec or {}).get("cont_outs") or []] + c["stops"]))})
        did.append(f"흐르기만 하는 컨베이어 {len(c['stops'])}개를 늘 돌게 했습니다")
    br = belt_rules(spec or {}, layout)
    if br:
        ops.append({"op": "set", "path": "rules", "value": list((spec or {}).get("rules") or []) + [{"when": b["when"], "outs": b["outs"]} for b in br]})
        did.append(f"흐름의 벨트 {len(br)}개를 끝 센서까지는 늘 돌게 했습니다(끝에서만 섬 — 공정·병목)")
    return ops, did


# ---------------------------------------------------------------- 설비마다 하는 일(목적) — 그 목적대로 흐름을 잇는다
# 사용자: "pallet gantry나 clamper, positioner는 설비 자체가 목적성이 뚜렷한데 그거에 맞춰서 흐름을 이어주는 역할을 하게 해야 할 거 아니냐"
ROLES = [
    ("picker", re.compile(r"PickNPlace|PickAndPlace|Gantry|Palletizer", re.I), "집게(옮겨 싣기)",
     "부품을 집는 자리 → 놓는 자리(팔레트·다른 컨베이어)로 옮긴다. 두 흐름(부품 · 받침)이 여기서 만난다.",
     ["집는 자리 센서 ON (부품이 왔다) 그리고 놓는 자리 센서 ON (팔레트·받침이 와 있다) — 둘 다 올 때까지 시작하지 않는다",
      "Z 내림 + 잡기 → '집힌 것 있음(Item detected)' ON까지", "Z 올림(잡은 채) → Moving Z 꺼짐까지", "X 옮김(잡은 채) → Moving X 꺼짐까지",
      "Z 내림(잡은 채) → Moving Z 꺼짐까지", "놓기(잡기 끔) → 'Item detected' OFF까지", "Z 올림 · X 복귀", "다 실은 받침을 내보내고, 다음 받침을 한 장 부른다"]),
    ("positioner", re.compile(r"Position|Clamp", re.I), "위치 결정기·클램프",
     "지나가는 부품을 그 자리에 바르게 세워 다음 설비(집게·가공기·조립)가 일할 수 있게 붙잡는다.",
     ["부품이 그 자리 센서에 닿음 → 그 컨베이어 멈춤", "클램프 → 'Clamped'(또는 at limit) ON까지", "다음 설비가 일하는 동안 붙잡음",
      "다음 설비의 일이 끝나면(집힌 것 있음·가공 끝) 풀기 → 풀림 확인 → 컨베이어 다시"]),
    ("pusher", re.compile(r"Pusher", re.I), "푸셔(밀어내기)",
     "조건(무게·색·종류)에 맞는 부품만 옆 줄로 밀어낸다. 나머지는 그대로 지나간다.",
     ["판정 센서 값 확인 → 부품이 푸셔 앞 센서에 닿음", "(밀 동안 벨트 멈춤) 밀기 → Front Limit ON까지", "되돌리기 → Back Limit ON까지 → 벨트 다시"]),
    ("stopper", re.compile(r"StopBlade|RollerStop|Stopper", re.I), "멈춤 날",
     "부품을 그 자리에 잠깐 세워 줄을 세우거나 다음 자리가 빌 때까지 기다리게 한다(병목 대기).",
     ["평소에는 올려 둠(막음) → 다음 자리가 비면 내림 → 부품이 지나간 센서 확인 → 다시 올림"]),
    ("turntable", re.compile(r"Turntable|TurnTable", re.I), "턴테이블(방향 바꾸기)",
     "들어오는 쪽에서 받아 돌려서 나가는 쪽 줄로 보낸다 — 흐름이 꺾이는 곳.",
     ["들어오는 쪽을 향함(돌림 끔 · Limit 0/90 확인) → 받기(롤러) → 가운데 센서 ON 뒤 잠깐 더(자리 잡기) → 멈춤",
      "돌림 → 반대쪽 Limit ON까지", "내보내기(롤러) → 다음 줄의 첫 센서 ON까지(받은 줄이 비어 있을 때만)", "돌림 끔 → 처음 Limit ON까지(다음 것 받을 준비)"]),
    ("lift", re.compile(r"Elevator|Lift", re.I), "리프트·엘리베이터",
     "층 사이로 부품·팔레트를 올리고 내린다.",
     ["실림 센서 ON → 목표 층으로 → 그 층의 위치 센서(위·아래 모두) ON → 내보냄 → 실림 센서 OFF → 돌아감"]),
]


def roles(layout: dict) -> list[dict]:
    """장면의 목적이 뚜렷한 설비마다: 종류 · 제 장치(출력·되돌림 신호) · 곁의 센서(가까운 순) · 하는 일 · 표준 순서"""
    parts = layout.get("parts") or []
    sensors = [p for p in parts if re.search(r"Sensor|LightArray", str(p.get("prefab") or ""), re.I)]
    out = []
    for p in parts:
        pf = str(p.get("prefab") or "")
        r = next((r for r in ROLES if r[1].search(pf)), None)
        tags = [t for t in p.get("tags") or [] if t.get("device")]
        if not r or not tags or "Emitter" in pf or "Sensor" in pf:
            continue
        near = sorted(((math.hypot(q["x"] - p["x"], q["z"] - p["z"]), q) for q in sensors if q is not p), key=lambda x: x[0])
        near = [(d, q) for d, q in near if d <= 2.6][:6]
        out.append({"kind": r[0], "title": r[2], "job": r[3], "seq": r[4], "name": str(tags[0].get("name") or pf).split(" | ")[0], "prefab": pf,
                    "outs": [f"{str(t['device']).upper()} {str(t.get('name') or '').split(' | ')[-1]}" for t in tags if str(t["device"]).upper().startswith("Y")],
                    "ins": [f"{str(t['device']).upper()} {str(t.get('name') or '').split(' | ')[-1]}" for t in tags if not str(t["device"]).upper().startswith("Y")],
                    "near": [f"{str(t['device']).upper()} {t.get('name')} ({d:.1f} m)" for d, q in near for t in q.get("tags") or [] if t.get("device")]})
    return out


def roles_text(layout: dict) -> str:
    """AI에게 주는 글: 설비마다 목적·표준 순서를 이 장면의 장치 이름으로 — 설계가 이 순서를 따르게"""
    rs = roles(layout or {})
    stx = stations_text(layout or {})                        # 조립 스테이션(앱이 알아본 것)과 그 표준 순서
    if not rs:
        return stx
    rows = ["[설비의 목적 — 이 설비들은 하는 일이 정해져 있다. 흐름은 이 목적대로 잇는다(설계의 단계가 아래 순서와 신호를 따를 것)]"]
    for r in rs:
        rows.append(f"- {r['name']} — {r['title']}: {r['job']}")
        rows.append(f"    제 출력: {', '.join(r['outs']) or '없음'} / 되돌림 신호: {', '.join(r['ins']) or '없음'}")
        if r["near"]:
            rows.append(f"    곁의 센서(가까운 순 — 집는 자리·놓는 자리·도착 확인 후보): {', '.join(r['near'])}")
        rows.append("    순서: " + " → ".join(r["seq"]))
    return "\n".join(rows) + ("\n\n" + stx if stx else "")


# ---------------------------------------------------------------- 조립 스테이션 — 앱이 스스로 알아보고 표준 순서로 잇는다
# 사용자: "조립 설비는 조립을 하기 위해 위치를 맞추고, 필요한 부품들을 기다리고, 위치가 틀어지지 않게 맞추는 게 기본이잖아. 그걸 앱 자체적으로 의식하게 하고 흐름 잇기에 활용되게"
# 한 스테이션 = 같은 이름(태그의 "이름 |" 앞)의 집게 + 위치 결정기(클램프) + 자리 센서. 받는 쪽(베이스·몸통) 위에 집는 쪽(뚜껑·위 부품)을 얹는다.
TOPW = re.compile(r"lid|top|cover|cap|뚜껑|포탑", re.I)
BOTW = re.compile(r"base|bottom|body|베이스|차체|몸통", re.I)


def _short(t: dict) -> str:
    return str(t.get("name") or "").split(" | ")[-1]


def stations(layout: dict) -> list[dict]:
    """조립 스테이션: {name, pick{place, clamp, clamped, raise, conv}, recv{…}, z, x, grab, det, mz, mx, leave} — 장치가 다 있어야 한 스테이션"""
    groups = {}
    for p in layout.get("parts") or []:
        for t in p.get("tags") or []:
            d = str(t.get("device") or "").upper()
            nm = str(t.get("name") or "")
            if d and " | " in nm:
                groups.setdefault(nm.split(" | ")[0].strip(), []).append((d, t))
    out = []
    for g, items in groups.items():
        Y = [(d, t) for d, t in items if d.startswith("Y")]
        X = [(d, t) for d, t in items if d.startswith("X")]

        def find(lst, rx, side=None):
            return next((d for d, t in lst if re.search(rx, _short(t), re.I) and (side is None or side.search(_short(t)))), "")
        z, x, grab = find(Y, r"move z"), find(Y, r"move x"), find(Y, r"grab|grip")
        det, mz, mx = find(X, r"item detected"), find(X, r"moving z"), find(X, r"moving x")
        if not (z and x and grab and det):
            continue

        def side(rx):
            return {"place": find(X, r"at place", rx), "clamp": find(Y, r"clamp", rx), "clamped": find(X, r"clamped", rx),
                    "raise": find(Y, r"raise", rx), "conv": find(Y, r"conveyor|rollers|\brun\b", rx)}
        pick, recv = side(TOPW), side(BOTW)
        if not (pick["place"] and recv["place"]):
            continue
        out.append({"name": g, "pick": pick, "recv": recv, "z": z, "x": x, "grab": grab, "det": det, "mz": mz, "mx": mx,
                    "leave": find(X, r"leaving|exit")})
    return out


def _wait(*conds):
    cs = [c for c in conds if c]
    return cs[0] if len(cs) == 1 else {"type": "all", "conds": cs}


def station_line(st: dict) -> dict:
    """표준 조립 순서(한 줄): 받는 부품을 바에 붙여 붙잡고 → 얹을 부품이 올 때까지 기다려 붙잡고 → 집힌 것을 확인하고 얹고 → 풀어 내보낸다.
    모든 단계가 그 설비의 되돌림 신호로 넘어간다(시간만으로 넘어가는 것은 바에 붙이는 0.5초뿐)."""
    P, R = st["pick"], st["recv"]

    def off(d):
        return {"type": "off", "dev": d} if d else None

    def t(s):
        return {"type": "time", "sec": s}
    hold = [d for d in (R["clamp"],) if d]
    hold2 = hold + [d for d in (P["clamp"],) if d]
    S = []

    def add(name, outs, until):
        S.append({"name": f"{st['name']}: {name}", "outs": list(dict.fromkeys(d for d in outs if d)), "sets": [], "sort": [], "until": until})
    add("받는 부품을 바에 붙이기", [R["conv"]], t(0.5))
    add("받는 부품 붙잡기(틀어지지 않게)", hold, {"type": "on", "dev": R["clamped"]} if R["clamped"] else t(0.6))
    add("얹을 부품이 올 때까지 기다림", hold + [P["conv"]], {"type": "on", "dev": P["place"]})
    add("얹을 부품을 바에 붙이기", hold + [P["conv"]], t(0.5))
    add("얹을 부품 붙잡기", hold2, {"type": "on", "dev": P["clamped"]} if P["clamped"] else t(0.6))
    add("내려가 집기", hold2 + [st["z"], st["grab"]], {"type": "on", "dev": st["det"]})
    add("풀고 들어 올림", hold + [st["grab"], P["raise"]], _wait(t(0.3), off(st["mz"])))
    add("받는 부품 위로", hold + [st["grab"], st["x"]], _wait(t(0.3), off(st["mx"])))
    add("내려 얹기", hold + [st["grab"], st["x"], st["z"]], _wait(t(0.3), off(st["mz"])))
    add("놓기", hold + [st["x"], st["z"]], {"type": "off", "dev": st["det"]})
    add("올리고 제자리로", hold, _wait(t(0.5), off(st["mz"]), off(st["mx"])))
    add("풀어서 내보내기", [R["conv"], R["raise"]], {"type": "on", "dev": st["leave"]} if st["leave"] else {"type": "off", "dev": R["place"]})
    return {"name": f"조립 · {st['name']}", "start": R["place"], "end": "", "repeat": True, "steps": S}


def station_devs(st: dict) -> set:
    return {d for d in [st["z"], st["x"], st["grab"]] + [st[s][k] for s in ("pick", "recv") for k in ("clamp", "raise")] if d}


def _conds(c):
    if not isinstance(c, dict):
        return []
    if c.get("type") in ("all", "any"):
        return [x for y in c.get("conds") or [] for x in _conds(y)]
    return [c]


def station_issues(spec: dict, layout: dict) -> list[dict]:
    """조립 스테이션의 기본(받는 부품 붙잡기 · 얹을 부품 도착 · 붙잡기 · 집힌 것 확인)을 설계가 지키는지 — 안 지키면 그 스테이션의 표준 줄 하나로"""
    out = []
    for st in stations(layout):
        devs = station_devs(st)
        owners = [(name, sts) for name, sts in _seqs(spec) if any(str(d).upper() in devs for s in sts for d in s.get("outs") or [])]
        if not owners:
            out.append({"station": st["name"], "text": f"조립 스테이션 '{st['name']}'을 설계가 쓰지 않습니다 — 표준 조립 줄을 넣으면 됩니다"})
            continue
        waits = {str(c.get("dev") or "").upper() for _, sts in owners for s in sts for c in _conds(s.get("until"))}
        waits |= {str(ln.get("start") or "").upper() for ln in spec.get("lines") or [] if ln.get("name") in {n for n, _ in owners}}
        if any(n == "본 흐름" for n, _ in owners):
            waits.add(str(spec.get("start") or "").upper())
        need = [st["recv"]["place"], st["pick"]["place"], st["det"]] + [st[s]["clamped"] for s in ("recv", "pick") if st[s]["clamped"]]
        miss = [d for d in need if d and d not in waits]
        if miss or len(owners) > 1:
            why = []
            if len(owners) > 1:
                why.append(f"한 스테이션의 일을 줄 {len(owners)}개({', '.join(n for n, _ in owners)})가 나눠 맡아 서로를 기다립니다")
            if miss:
                why.append("기다리지 않는 신호: " + ", ".join(miss))
            out.append({"station": st["name"], "text": f"조립 스테이션 '{st['name']}' — " + " · ".join(why)
                        + " → 표준 조립 줄(받는 부품 붙잡기 → 얹을 부품 도착·붙잡기 → 집기(Item detected) → 얹기 → 풀고 내보내기) 하나로"})
    return out


def stations_text(layout: dict) -> str:
    sts = stations(layout or {})
    if not sts:
        return ""
    rows = ["[조립 스테이션 — 앱이 알아본 것. 조립은 ① 받는 부품을 바에 붙여 붙잡고 ② 얹을 부품이 올 때까지 기다려 붙잡고 ③ 집힌 것을 확인하고 얹은 뒤 ④ 풀어서 내보낸다.",
            " 한 스테이션은 한 줄이 맡는다(두 줄이 나눠 맡아 서로의 단계 번호를 기다리게 하지 않는다). 얹을 부품을 나르는 줄은 그 자리 센서까지만 데려다 놓는다.]"]
    for st in sts:
        ln = station_line(st)
        rows.append(f"- {st['name']}: 받는 자리 {st['recv']['place']} · 얹을 자리 {st['pick']['place']} · 붙잡기 {st['recv']['clamp']}→{st['recv']['clamped']}, {st['pick']['clamp']}→{st['pick']['clamped']}"
                    f" · 집게 Z {st['z']} X {st['x']} 잡기 {st['grab']} 집힘 {st['det']}" + (f" · 나감 {st['leave']}" if st["leave"] else ""))
        rows.append("    표준 순서: " + " → ".join(s["name"].split(": ", 1)[1] for s in ln["steps"]))
    return "\n".join(rows)


def apply_station(spec: dict, layout: dict, name: str) -> tuple[dict, list[str]]:
    """설계에서 그 조립 스테이션을 표준 조립 줄 하나로 바꾼다(AI 없이) → (새 설계, 한 일).
    · 받는 쪽 줄(받는 자리 센서에서 시작하거나 받는 부품을 붙잡는 줄): 스테이션 부분(처음 ~ 나감 센서를 기다리는 단계)을 표준 순서로 바꾸고, 그 뒤(검사·운반 …)는 그대로 잇는다.
    · 얹을 부품을 나르는 줄: 스테이션 장치를 쓰기 시작하는 단계부터 잘라 낸다 — 얹을 자리 센서까지만 데려다 놓는다.
    · 어느 줄도 안 쓰면 표준 조립 줄을 병렬 줄로 넣는다."""
    import copy
    st = next((s for s in stations(layout) if s["name"] == name), None)
    if not st:
        raise ValueError(f"조립 스테이션 '{name}'을 찾지 못했습니다")
    new, did = copy.deepcopy(spec), []
    devs = station_devs(st)
    std = station_line(st)
    uses = lambda s: any(str(d).upper() in devs for d in s.get("outs") or [])   # noqa: E731
    seqs = [("본 흐름", new)] + [(ln.get("name") or f"병렬 줄 {i}", ln) for i, ln in enumerate(new.get("lines") or [], 1)]
    recv_done = False
    for nm, q in seqs:
        sts = q.get("steps") or []
        idx = [k for k, s in enumerate(sts) if uses(s)]
        if not idx:
            continue
        is_recv = str(q.get("start") or "").upper() == st["recv"]["place"] or any(st["recv"]["clamp"] in [str(d).upper() for d in sts[k].get("outs") or []] for k in idx)
        if is_recv and not recv_done:
            leave = st["leave"] or st["recv"]["place"]
            end = next((k for k, s in enumerate(sts) if any(str(c.get("dev") or "").upper() == leave for c in _conds(s.get("until")))), idx[-1])
            q["steps"] = std["steps"] + sts[end + 1:]
            q["start"], recv_done = st["recv"]["place"], True
            q.pop("start_when", None)
            did.append(f"'{nm}': {end + 1}단계(조립 부분)를 표준 조립 순서 {len(std['steps'])}단계로 바꿈, 뒤 {len(sts) - end - 1}단계는 그대로")
        else:
            keep = sts[:idx[0]]
            pp = st["pick"]["place"]
            at = next((k for k, s in enumerate(keep) if any(str(c.get("dev") or "").upper() == pp and c.get("type") == "on" for c in _conds(s.get("until")))), None)
            if at is not None and not (at > 0 and (keep[at - 1].get("until") or {}).get("type") == "off" and str((keep[at - 1].get("until") or {}).get("dev")).upper() == pp):
                keep.insert(at, {"name": f"{name}: 얹을 자리가 빌 때까지(앞 부품을 아직 쓰는 중)", "outs": [], "sets": [], "sort": [], "until": {"type": "off", "dev": pp}})
            q["steps"] = keep
            did.append(f"'{nm}': {idx[0] + 1}단계부터 잘라 냄 — 얹을 부품을 자리({pp})가 비었을 때 거기까지만 데려다 놓는다")
    if not recv_done:
        new.setdefault("lines", []).append(std)
        did.append(f"표준 조립 줄 '{std['name']}'을 병렬 줄로 넣음")
    new["lines"] = [ln for ln in new.get("lines") or [] if ln.get("steps")]
    return new, did


# ---------------------------------------------------------------- 흐름에 있는 벨트는 끝 센서까지 늘 돈다
# 사용자: "흐름에 명확히 있는 컨베이어는 대체 왜 아무 이유 없이 멈추는 게 생기는 건데" — 줄은 부품 하나만 따라가고, 벨트는 그 부품을 옮기는 단계에서만 켜졌다.
# 그 부품이 다음 단계로 가거나 줄이 기다리면(대기·다음 구간 빌 때까지) 다음 부품을 실은 채 벨트가 섰다.
# → 벨트마다 끝 센서(벨트 위, 나가는 끝에 가장 가까운 센서)를 찾아 '끝 센서에 부품이 없으면 돈다'를 늘 보는 규칙(rules)으로 넣는다.
#   부품은 끝 센서까지 와서 선다(공정이면 설비가 받고, 병목이면 다음 자리가 빌 때까지) — 거기서 넘기는 것은 단계가 한다.
POSN = re.compile(r"\b(low|high)\b|limit|position|moving|busy|open|closed", re.I)   # 설비의 위치·상태 센서(부품을 보는 센서가 아님)
RETRO = re.compile(r"Retroreflective|Reflect", re.I)      # 반사형 = 평소 켜짐, 부품이 가리면 꺼짐


def _belt_dist(q: dict, p: dict):
    """센서 p가 벨트 q 위에 있으면 (옆 거리, 들어가는 끝에서의 거리), 아니면 None"""
    h = (q.get("len") or 0) / 2
    dx, dz = p["x"] - q["x"], p["z"] - q["z"]
    if not h:                                                # 길이를 모르는 벨트(저울·곡선): 가운데에서 1 m 안이면 그것의 센서
        d = math.hypot(dx, dz)
        return (d, 0.0) if d <= 1.0 and abs((p.get("y") or 0) - (q.get("y") or 0)) <= 2.0 else None
    al = dx * q["fx"] + dz * q["fz"]
    perp = abs(-dx * q["fz"] + dz * q["fx"])
    if perp > 0.9 or al < -h - 0.2 or al > h + 0.35 or abs((p.get("y") or 0) - (q.get("y") or 0)) > 2.0:
        return None
    return perp + max(0.0, abs(al) - h), al + h


def belt_sensors(layout: dict, q: dict) -> list[tuple]:
    """벨트 q 위의 센서들 [(들어가는 끝에서의 거리, 장치, 부품이 있을 때의 값 'on'|'off')] — 들어가는 쪽부터. 센서는 가장 가까운 벨트 하나에만 속한다(옆 벨트의 센서로 서지 않게)."""
    out = []
    belts = [p for p in layout.get("parts") or [] if p.get("kind") == "conveyor"]       # 길이 없는 저울·곡선도 '가장 가까운 벨트' 견주기에 넣는다
    for p in layout.get("parts") or []:
        if p is q or not re.search(r"Sensor|LightArray", str(p.get("prefab") or ""), re.I) or "Vision" in str(p.get("prefab") or ""):
            continue
        mine = _belt_dist(q, p)
        if not mine or any(o is not q and (od := _belt_dist(o, p)) and od[0] < mine[0] - 1e-6 for o in belts):
            continue
        al = mine[1] - (q.get("len") or 0) / 2
        x = next((str(t["device"]).upper() for t in p.get("tags") or [] if str(t.get("device") or "").upper().startswith("X")), "")
        tn = next((str(t.get("name") or "") for t in p.get("tags") or [] if str(t.get("device") or "").upper() == x), "")
        if x and mine[1] >= 0.3 and not POSN.search(tn.split(" | ")[-1]):   # 들어가는 끝(앞 설비가 넘겨주는 자리)·설비의 위치 센서는 빼기
            out.append((mine[1], x, "off" if RETRO.search(str(p.get("prefab") or "")) else "on"))
    return sorted(out)


def _waited(spec: dict) -> set:
    """흐름이 부품을 세워 기다리는 센서들(단계의 넘어가는 조건 · 줄의 시작 지점·시작 조건)"""
    w = {str(spec.get("start") or "").upper()}
    for ln in spec.get("lines") or []:
        w.add(str(ln.get("start") or "").upper())
        w |= {str(c.get("dev") or "").upper() for c in _conds(ln.get("start_when"))}
    for _, sts in _seqs(spec):
        for st in sts:
            w |= {str(c.get("dev") or "").upper() for c in _conds(st.get("until")) if c.get("type") in ("on", "off")}
    w.discard("")
    return w


def belt_rules(spec: dict, layout: dict) -> list[dict]:
    """흐름(단계)에서 쓰는데 늘 돌지 않는 벨트마다 {dev, name, sensors, when, outs}: 그 벨트 위에서 흐름이 부품을 세우는 센서(없으면 끝 센서)가
    모두 비어 있으면 돈다 → 부품은 서야 할 자리마다 서고(공정·병목), 그 사이에서는 서지 않는다. 이미 같은 규칙이 있으면 뺀다."""
    steady = {str(d).upper() for d in (spec.get("always_on") or []) + (spec.get("cont_outs") or [])}
    stepped = {str(d).upper() for _, sts in _seqs(spec) for st in sts for d in st.get("outs") or []}
    have = {(json_key(r.get("when")), tuple(sorted(str(d).upper() for d in r.get("outs") or []))) for r in spec.get("rules") or []}
    waited = _waited(spec)
    out = []
    for q in _conveyors(layout):
        outs = [t for t in q.get("tags") or [] if str(t.get("device") or "").upper().startswith("Y")]
        if any(REVERSE.search(str(t.get("name") or "")) and str(t["device"]).upper() in stepped for t in outs):
            continue                                         # 거꾸로도 돌리는 벨트는 단계에 맡긴다
        dev = _drive(q)
        if not dev or dev not in stepped or dev in steady:
            continue
        ss = belt_sensors(layout, q)
        stop = [x for x in ss if x[1] in waited] or ss[-1:]
        if not stop:
            continue
        free = [{"type": "off" if pol == "on" else "on", "dev": d} for _, d, pol in stop]
        when = free[0] if len(free) == 1 else {"type": "all", "conds": free}
        if (json_key(when), (dev,)) in have:
            continue
        out.append({"dev": dev, "name": next((t.get("name") for t in outs if str(t["device"]).upper() == dev), dev), "sensors": [d for _, d, _ in stop], "when": when, "outs": [dev]})
    return out


def json_key(x) -> str:
    import json
    return json.dumps(x, sort_keys=True, ensure_ascii=False)


# ---------------------------------------------------------------- 옮겨 싣기(집게 + 위치 결정기) — 앱이 알아보고 표준 순서로
# 사용자: "clamper, positioner, pickandplace는 아이템 고정시키고 정렬해서 잡아서 옮기고 합치는 용도인 거 뻔히 알면서 왜 앱 자체에서 미리 설정해서 알아서 맞추도록 하지를 않고 있냐"
# 조립 스테이션이 아닌 집게마다: 곁의 위치 결정기(붙잡는 곳) · 그 곁의 부품 센서(집는 자리) · 집게 곁 다른 벨트의 부품 센서(놓는 자리) · 그 벨트를 채우는 받침 Emitter.
PRESENCE = re.compile(r"Sensor|LightArray", re.I)


def _dev(p: dict, rx: str, x: bool) -> str:
    return next((str(t["device"]).upper() for t in p.get("tags") or [] if str(t.get("device") or "").upper().startswith("X" if x else "Y") and re.search(rx, _short(t), re.I)), "")


def _presence(layout: dict) -> list[dict]:
    return [p for p in layout.get("parts") or [] if PRESENCE.search(str(p.get("prefab") or "")) and "Vision" not in str(p.get("prefab") or "")
            and any(str(t.get("device") or "").upper().startswith("X") and not POSN.search(_short(t)) for t in p.get("tags") or [])]


def _x(p: dict) -> str:
    return next((str(t["device"]).upper() for t in p.get("tags") or [] if str(t.get("device") or "").upper().startswith("X")), "")


def _belt_of(layout: dict, p: dict):
    best = None
    for q in layout.get("parts") or []:
        if q.get("kind") != "conveyor":
            continue
        d = _belt_dist(q, p)
        if d and (best is None or d[0] < best[0]):
            best = (d[0], q)
    return best[1] if best else None


def transfers(layout: dict) -> list[dict]:
    """옮겨 싣는 집게: {name, z, x, grab, det, mz, mx, pick{place, clamp, clamped, raise, conv}, drop{place, conv, carrier}}"""
    parts = layout.get("parts") or []
    in_station = {d for st in stations(layout) for d in station_devs(st)}
    sens = _presence(layout)
    car = carriers(layout)
    out = []
    for p in parts:
        if not re.search(r"PickNPlace|PickAndPlace|Gantry", str(p.get("prefab") or ""), re.I):
            continue
        z, x, grab = _dev(p, r"move z", False), _dev(p, r"move x", False), _dev(p, r"grab|grip", False)
        det = _dev(p, r"item detected", True)
        if not (z and x and grab and det) or z in in_station:
            continue
        nm0 = str((p.get("tags") or [{}])[0].get("name") or "")
        name = nm0.split(" | ")[0] if " | " in nm0 else f"집게 {len(out) + 1}"     # 기본 장면은 태그가 신호 이름뿐("Moving Z") — 설비 종류 + 번호로
        pos = sorted(((math.hypot(q["x"] - p["x"], q["z"] - p["z"]), q) for q in parts if re.search(r"Position|Clamp", str(q.get("prefab") or ""), re.I)
                      and _dev(q, r"clamp", False)), key=lambda v: v[0])
        pos = pos[0][1] if pos and pos[0][0] <= 3.0 else None
        anchor = pos or p
        near_a = sorted(((math.hypot(s["x"] - anchor["x"], s["z"] - anchor["z"]), s) for s in sens), key=lambda v: v[0])
        pick_s = near_a[0][1] if near_a and near_a[0][0] <= 1.3 else None
        if not pick_s:
            continue
        pb = _belt_of(layout, pick_s)
        near_p = sorted(((math.hypot(s["x"] - p["x"], s["z"] - p["z"]), s) for s in sens if s is not pick_s), key=lambda v: v[0])
        drop_s = next((s for d, s in near_p if d <= 3.0 and _belt_of(layout, s) is not pb), None)     # 집게가 닿는 거리(Twin-Cell 갠트리 2.4 m)
        if not drop_s:
            continue
        db = _belt_of(layout, drop_s)
        carrier = ""
        if db is not None:                                   # 놓는 벨트를 채우는 받침 Emitter(가장 가까운 것, 8 m 안)
            cands = sorted(((math.hypot(q["x"] - db["x"], q["z"] - db["z"]), _dev(q, r"emit", False)) for q in parts if "Emitter" in str(q.get("prefab") or "")
                            and _dev(q, r"emit", False) in car), key=lambda v: v[0])
            carrier = cands[0][1] if cands and cands[0][0] <= 8.0 else ""
        center, speed = 0.0, BELT_V                          # 받침을 집게 아래 가운데로: 센서는 받침의 앞 끝에서 켜진다 → 가운데가 집게가 놓는 줄(집게 자리를 벨트 축에 내린 점)에 오기까지 더 갈 거리
        kind = "box" if re.search(r"box|박스|상자|tray", str(car.get(carrier, "")), re.I) else "pallet"
        if db is not None and db.get("len"):
            def al(o, db=db):
                return (o["x"] - db["x"]) * db["fx"] + (o["z"] - db["z"]) * db["fz"]
            center = round(al(p) - (al(drop_s) - CARRIER_LEN[kind] / 2), 3)
            speed = ROLLER_V if "Roller" in str(db.get("prefab") or "") else BELT_V
        out.append({"name": name, "z": z, "x": x, "grab": grab, "det": det, "mz": _dev(p, r"moving z", True), "mx": _dev(p, r"moving x", True),
                    "center_m": center, "speed": speed, "carrier_kind": kind,
                    # 쉬는 자리 = 집게 몸체에 가까운 쪽(Move X를 끈 자리). 놓는 자리가 더 멀면 X를 켜서 놓으러 가고, 가까우면 X를 켜서 집으러 간다
                    # (Twin-Cell의 Pallet gantry는 쉬는 자리가 팔레트 위 — X 내밀기 = 제품 쪽, 공장에서 확인한 것과 같다)
                    "x_to_drop": math.hypot(drop_s["x"] - p["x"], drop_s["z"] - p["z"]) > math.hypot(pick_s["x"] - p["x"], pick_s["z"] - p["z"]),
                    "pick": {"place": _x(pick_s), "clamp": _dev(pos, r"clamp", False) if pos else "", "clamped": (_dev(pos, r"clamped", True) or _dev(pos, r"at limit", True)) if pos else "",
                             "raise": _dev(pos, r"raise", False) if pos else "", "conv": _drive(pb) if pb else ""},
                    "drop": {"place": _x(drop_s), "conv": _drive(db) if db else "", "carrier": carrier}})
    return out


def center_sec(t: dict, ts: float = 1.0) -> float:
    """받침을 가운데로 더 보내는 시간(실제 초) = 더 갈 거리 ÷ (컨베이어 속도 × Factory IO 배속). 0이면 넣지 않는다."""
    m = float(t.get("center_m") or 0)
    return round(max(0.1, m / (float(t.get("speed") or BELT_V) * max(0.1, float(ts or 1)))), 2) if m > 0.03 else 0.0


def transfer_steps(t: dict, ts: float = 1.0) -> list[dict]:
    """표준 옮겨 싣기: (받침이면 한 장 불러) 놓을 자리 준비 → 옮길 부품 붙잡기 → 내려 집기(Item detected) → 풀고 올림 → 놓을 자리 위로 → 내려 놓기 → 놓기(Item detected 꺼짐) → 제자리로"""
    P, D = t["pick"], t["drop"]
    S = []

    def off(d):
        return {"type": "off", "dev": d} if d else None

    def tm(s):
        return {"type": "time", "sec": s}

    def add(name, outs, until, sort=None):
        S.append({"name": f"{t['name']}: {name}", "outs": list(dict.fromkeys(d for d in outs if d)), "sets": [], "sort": sort or [], "until": until})
    if D["carrier"]:
        add("받침 한 장 부르기 → 놓을 자리", [D["conv"]], {"type": "on", "dev": D["place"]}, [{"when": {"type": "off", "dev": D["place"]}, "outs": [D["carrier"]]}])
    else:
        add("놓을 자리가 준비될 때까지", [], {"type": "on", "dev": D["place"]})
    cs = center_sec(t, ts)
    if cs and D["conv"]:                                     # 기본: 받침(팔레트·박스)의 가운데에 놓는다 — 센서가 앞 끝을 보는 만큼 더 보낸다
        add(f"받침을 집게 아래 가운데로({t['center_m']:.2f} m)", [D["conv"]], tm(cs))
    hold = [P["clamp"]] if P["clamp"] else []
    if hold:
        add("옮길 부품 붙잡기(정렬)", hold, {"type": "on", "dev": P["clamped"]} if P["clamped"] else tm(0.6))
    if t.get("x_to_drop", True):                             # 쉬는 자리 = 집는 쪽: 집고 → X 켜서 놓으러 감
        add("내려가 집기", hold + [t["z"], t["grab"]], {"type": "on", "dev": t["det"]})
        add("풀고 들어 올림", [t["grab"], P["raise"]], _wait(tm(0.3), off(t["mz"])))
        add("놓을 자리 위로", [t["grab"], t["x"]], _wait(tm(0.3), off(t["mx"])))
        add("내려 놓기", [t["grab"], t["x"], t["z"]], _wait(tm(0.3), off(t["mz"])))
        add("놓기", [t["x"], t["z"]], {"type": "off", "dev": t["det"]})
        add("올리고 제자리로", [], _wait(tm(0.5), off(t["mz"]), off(t["mx"])))
    else:                                                    # 쉬는 자리 = 놓는 쪽: X 켜서 집으러 갔다가 → X 끄고 돌아와 놓는다
        add("집는 자리 위로", hold + [t["x"]], _wait(tm(0.3), off(t["mx"])))
        add("내려가 집기", hold + [t["x"], t["z"], t["grab"]], {"type": "on", "dev": t["det"]})
        add("풀고 들어 올림", [t["x"], t["grab"], P["raise"]], _wait(tm(0.3), off(t["mz"])))
        add("놓을 자리 위로(제자리)", [t["grab"]], _wait(tm(0.3), off(t["mx"])))
        add("내려 놓기", [t["grab"], t["z"]], _wait(tm(0.3), off(t["mz"])))
        add("놓기", [t["z"]], {"type": "off", "dev": t["det"]})
        add("올리기", [], _wait(tm(0.3), off(t["mz"])))
    return S


def transfer_issues(spec: dict, layout: dict) -> list[dict]:
    out = []
    for t in transfers(layout):
        devs = {t["z"], t["x"], t["grab"], t["pick"]["clamp"]} - {""}
        owners = [(n, sts) for n, sts in _seqs(spec) if any(str(d).upper() in devs for s in sts for d in s.get("outs") or [])]
        if not owners:
            continue
        waits = {str(c.get("dev") or "").upper() for _, sts in owners for s in sts for c in _conds(s.get("until"))}
        need = [t["drop"]["place"], t["det"]] + ([t["pick"]["clamped"]] if t["pick"]["clamped"] else [])
        miss = [d for d in need if d not in waits]
        centered = any("가운데" in str(s.get("name") or "") for _, sts in owners for s in sts)
        if t.get("center_m", 0) > 0.03 and not centered:
            miss.append("받침 가운데 맞추기")
        if miss:
            out.append({"transfer": t["name"], "text": f"옮겨 싣기 '{t['name']}' — 빠진 것: {', '.join(miss)} → 표준 옮겨 싣기(놓을 자리 준비 → 가운데 맞추기 → 붙잡기 → 집힘 확인 → 놓기)로"})
    return out


def apply_transfer(spec: dict, layout: dict, name: str, ts: float = 1.0) -> tuple[dict, list[str]]:
    """설계에서 그 집게를 쓰는 줄의 '옮겨 싣기' 부분(받침 부르기 ~ 집게·클램프를 마지막으로 쓰는 단계와 그 뒤 빈 시간 단계)을 표준 순서로 바꾼다 → (새 설계, 한 일)"""
    import copy
    t = next((x for x in transfers(layout) if x["name"] == name), None)
    if not t:
        raise ValueError(f"옮겨 싣기 '{name}'을 찾지 못했습니다")
    new, did = copy.deepcopy(spec), []
    devs = {t["z"], t["x"], t["grab"], t["pick"]["clamp"]} - {""}
    std = transfer_steps(t, ts)
    for nm, q in [("본 흐름", new)] + [(ln.get("name") or f"병렬 줄 {i}", ln) for i, ln in enumerate(new.get("lines") or [], 1)]:
        sts = q.get("steps") or []
        idx = [k for k, s in enumerate(sts) if any(str(d).upper() in devs for d in s.get("outs") or [])]
        if not idx:
            continue
        a, b = idx[0], idx[-1]
        while a > 0 and t["drop"]["conv"] in [str(d).upper() for d in sts[a - 1].get("outs") or []] and (
                any(str(c.get("dev") or "").upper() == t["drop"]["place"] for c in _conds(sts[a - 1].get("until"))) or "가운데" in str(sts[a - 1].get("name") or "")):
            a -= 1                                           # 앞에 붙은 '받침 부르기'·'가운데로'도 같이 바꾼다
        while b + 1 < len(sts) and not sts[b + 1].get("outs") and (sts[b + 1].get("until") or {}).get("type") == "time":
            b += 1                                           # 뒤의 빈 시간 단계(복귀 기다림)도
        q["steps"] = sts[:a] + std + sts[b + 1:]
        did.append(f"'{nm}': {a + 1}~{b + 1}단계를 표준 옮겨 싣기 {len(std)}단계로")
        break
    return new, did


def unit_setup(spec: dict, layout: dict, ts: float = 1.0) -> tuple[dict, list[str]]:
    """설비의 목적대로 한 번에: 조립 스테이션 → 옮겨 싣기 → 흐름의 벨트 · 연속 투입(continuous_ops) → (새 설계, 한 일)"""
    new, did = spec, []
    for st in stations(layout):
        if any(i["station"] == st["name"] for i in station_issues(new, layout)):
            new, d = apply_station(new, layout, st["name"])
            did += d
    for t in transfers(layout):
        if any(i["transfer"] == t["name"] for i in transfer_issues(new, layout)):
            new, d = apply_transfer(new, layout, t["name"], ts)
            did += d
    for nm in transfer_unused(new, layout):                  # 안 쓰던 집게도 표준 옮겨 싣기로
        new, d = add_transfer_line(new, layout, nm, ts)
        did += d
    import stacker
    for c in stacker.cranes(layout):                         # 창고: 넣는 줄 + 꺼내는 줄(크레인을 번갈아) · 칸 표 — 쓰던 줄이 있으면 거기서 도크·출하 길을, 없으면 배치에서
        if any(i["crane"] == c["name"] for i in crane_issues(new, layout)) or c["name"] in crane_unused(new, layout):
            try:
                new, d = apply_crane(new, layout, c["name"])
                did += d
            except ValueError as e:
                did.append(f"'{c['name']}': 표준 창고로 못 바꿈 — {e}")
    import copy
    used = {str(x).upper() for _, sts in _seqs(new) for s in sts for x in s.get("outs") or []}
    for m in machines(layout):                               # 가공기: 원료가 입구에 오면 Start를 가공이 끝날 때까지 · 입구로 보내는 벨트는 입구가 빌 때 돈다
        if m["start"] in used or not m["entry"]:
            continue
        new = copy.deepcopy(new)
        new.setdefault("lines", []).append(machine_line(m))
        if m["feed"]:
            new["rules"] = list(new.get("rules") or []) + [{"when": {"type": "off" if m["entry"]["type"] == "on" else "on", "dev": m["entry"]["dev"]}, "outs": [m["feed"]]}]
        did.append(f"가공기 '{m['name']}': 입구 {m['entry']['dev']}에 원료가 오면 Start(Busy가 꺼질 때까지 붙잡음)" + (" · 뚜껑 만들기" if m["make_lids"] and m["lids"] else "")
                   + (f" · 입구로 보내는 벨트 {m['feed']}는 입구가 빌 때" if m["feed"] else ""))
    new, d = rfid_setup(new, layout)                         # RFID 리더: 물품이 서면 일련번호를 읽는다(분류·확인 기준)
    did += d
    dr, d = diverter_rules(new, layout)                      # 분류 설비: 비전이 있으면 색으로 · 높이 · RFID 짝/홀(임의 기준)
    if dr:
        new = copy.deepcopy(new)
        new["rules"] = list(new.get("rules") or []) + dr
    did += d
    new, d = turntable_guard(new, layout)                    # 턴테이블은 물건이 가운데에 와서 멈춘 뒤에만 돌린다(돌리는 동안 굴리지 않음)
    did += d
    ops, d = continuous_ops(new, layout)
    if ops:
        import flowauto
        new = flowauto.apply_ops(new, ops)
        did += d
    return new, did


# ---------------------------------------------------------------- 스태커 크레인(창고) — 들어오면 빈 칸에 넣고, 조건이 되면 꺼내 내보낸다
# 사용자: "stacker는 당연히 센서랑 컨베이어 벨트랑 연계해서 신호가 오면 적재하고 특정 조건에서 출하를 하는 움직임을 해야 하는 거잖아. 앱 자체적으로 그렇게 움직이게"
# 예전 모양: 한 줄이 넣고 → 주문 단추를 기다리며 크레인을 붙잡고 → 같은 팔레트를 꺼냈다(그동안 다음 팔레트를 못 넣음, 칸은 늘 1번).
# 표준: 넣는 줄(도크에 팔레트가 오면 → 칸 표가 고른 빈 칸에) + 꺼내는 줄(조건이 되면 → 가장 오래된 칸 → 도크 → 원래 줄의 출하 길) — 둘은 크레인을 번갈아 쓴다.
ORDER = re.compile(r"order|request|주문|출고|출하 요청", re.I)


def _crane_devs(c: dict) -> set:
    return {c.get(k) for k in ("left", "right", "lift")} - {None, ""}


def _sets_target(st: dict, target: str):
    return next((x for x in st.get("sets") or [] if str(x.get("dev") or "").upper() == target), None)


def crane_issues(spec: dict, layout: dict) -> list[dict]:
    """크레인을 쓰는 줄이 '한 줄이 넣고 꺼내기까지'(크레인을 붙잡고 기다림) · 칸 번호를 고정 값으로 · 칸 표 없음이면 표준으로 바꾸라고"""
    import stacker
    out = []
    targets = {str(s.get("target") or "").upper() for s in spec.get("stackers") or []}
    for c in stacker.cranes(layout):
        tg = str(c.get("target") or "").upper()
        if not tg:
            continue
        owners = [(n, sts) for n, sts in _seqs(spec) if any(_sets_target(s, tg) for s in sts)]
        if not owners:
            continue
        why = []
        if tg not in targets:
            why.append("칸 표(창고 칸 번호)가 없어 칸을 고정 값으로 씁니다")
        for n, sts in owners:
            if any(ORDER.search(str(s.get("name") or "")) for s in sts) and any((_sets_target(s, tg) or {}).get("value") == stacker.REST for s in sts):
                if sum(1 for s in sts if _sets_target(s, tg)) > 12:
                    why.append(f"'{n}' 한 줄이 넣고 꺼내기까지 해서, 출하를 기다리는 동안 크레인을 붙잡습니다")
        if why:
            out.append({"crane": c["name"], "text": f"창고 '{c['name']}' — " + " · ".join(dict.fromkeys(why)) + " → 표준 창고(넣는 줄: 도크에 오면 빈 칸에 / 꺼내는 줄: 조건이 되면 오래된 칸부터 → 출하)로"})
    return out


def apply_crane(spec: dict, layout: dict, name: str, inputs: dict | None = None) -> tuple[dict, list[str]]:
    """그 크레인을 쓰는 줄을 표준 창고로 → (새 설계, 한 일). 도크·준비 신호·출하 길은 지금 줄에서 읽는다:
    앞부분(크레인을 쓰기 전 — 팔레트를 도크까지) = 넣는 줄의 앞, 그 마지막 단계의 넘어가는 조건 = '도크에 팔레트 있음',
    도크 쪽 포크 = 쉬는 자리(55)에서 쓰는 포크, 뒷부분(크레인을 마지막으로 쓴 뒤) = 꺼내는 줄의 출하 길.
    꺼내는 조건: 그 줄이 주문 단추(이름에 order·주문·출고)를 기다렸으면 그 단추, 아니면 찬 칸 3개 이상(임의로 정한 기준 — [창고 칸]에서 바꾼다)."""
    import copy

    import stacker
    c = next((x for x in stacker.cranes(layout) if x["name"] == name), None)
    if not c or not c.get("target"):
        raise ValueError(f"크레인 '{name}'을 찾지 못했습니다")
    tg = str(c["target"]).upper()
    new, did = copy.deepcopy(spec), []
    seqs = [new] + list(new.get("lines") or [])
    q = next((i for i, sq in enumerate(seqs) if any(_sets_target(s, tg) for s in sq.get("steps") or [])), None)
    if q is None:                                            # 아직 어느 줄도 이 크레인을 안 쓴다 → 배치만으로 도크·포크 방향을 찾아 넣는 줄 + 꺼내는 줄을 새로
        g = crane_geom(layout, c)
        if not g:
            raise ValueError(f"'{name}'의 도크(로딩 컨베이어)와 도크 센서를 배치에서 찾지 못했습니다")
        lines = new.setdefault("lines", [])
        ap = dock_approach(layout, g["dock_part"]) if g.get("dock_part") is not None else None
        if ap:                                               # 도크에 턴테이블이 붙어 있다 → 들어오는 길(받기 → 도크 쪽으로 돌려 → 도크로) · 나가는 길(도크에서 받기 → 출하 쪽으로 돌려 → 내보내기)
            pre, approach_tail, start = approach_steps(c["name"], ap, g)
        else:
            pre, approach_tail, start = [{"name": f"{c['name']}: 도크에 팔레트 있음", "outs": [], "sets": [], "sort": [], "until": g["ready"]}], None, None
        lines.append({"name": f"{c['name']} 넣기", "start": (start or {}).get("dev", ""), "end": "", "repeat": True, "steps": pre})
        q = len(lines)
        seqs = [new] + list(lines)
        did.append(f"'{c['name']}': 배치에서 찾은 도크 {g['dock']}(들이기 {g['into']} · 내보내기 {g['out']}) · 도크 센서 {g['ready']['dev']} · 도크 쪽 포크 {g['fork']}"
                   + (f" · 도크 앞 {ap['table']}(들어오는 길 {(ap.get('inbound') or {}).get('drive') or '없음'} · 나가는 길 {(ap.get('outbound') or {}).get('name') or '없음'})" if ap else ""))
    else:
        approach_tail = None
    owner = seqs[q]
    sts = owner.get("steps") or []
    devs = _crane_devs(c)
    use = [k for k, s in enumerate(sts) if _sets_target(s, tg) or any(str(d).upper() in devs for d in s.get("outs") or [])]
    a, b = (use[0], use[-1]) if use else (len(sts), len(sts) - 1)
    if q == 0:
        raise ValueError(f"'{name}'을 본 흐름이 맡고 있습니다 — 본 흐름은 시작 조건을 둘 수 없어 표준 창고로 나누지 못합니다(병렬 줄로 옮긴 뒤 다시)")
    prefix, tail = sts[:a], sts[b + 1:]
    ready = next((s.get("until") for s in reversed(prefix) if (s.get("until") or {}).get("type") in ("on", "off")), None) \
        or ({"type": "on", "dev": owner.get("start")} if owner.get("start") else None)      # 도크에 팔레트가 왔다는 마지막 센서 신호
    if not ready or ready.get("type") not in ("on", "off"):
        raise ValueError(f"'{name}': 도크에 팔레트가 왔다는 신호를 지금 줄에서 찾지 못했습니다")
    free = {"type": "on" if ready["type"] == "off" else "off", "dev": ready["dev"]}
    geo = crane_geom(layout, c) or {}
    dock_fork = next((d for s in sts[a:b + 1] if int((_sets_target(s, tg) or {}).get("value") or 0) == stacker.REST
                      for d in (str(x).upper() for x in s.get("outs") or []) if d in (c.get("left"), c.get("right"))), geo.get("fork") or c.get("right"))
    if not tail and approach_tail:                           # 새로 넣은 창고: 도크 앞 턴테이블로 받아 출하 쪽으로
        tail = approach_tail
    elif not tail and geo.get("out"):                        # 출하 길을 모르면(새로 넣은 창고) 도크에서 내보내기까지만 — 그 뒤는 흐름의 벨트가 잇는다
        tail = [{"name": f"{c['name']}: 도크에서 내보내기", "outs": [geo["out"]], "sets": [], "sort": [], "until": _wait({"type": "time", "sec": 0.5}, geo["free"])}]
    rack_fork = c["left"] if dock_fork == c.get("right") else c.get("right")
    at = {c.get("left"): c.get("at_left"), c.get("right"): c.get("at_right")}
    names = inputs or {str(t.get("device") or "").upper(): str(t.get("name") or "") for p in layout.get("parts") or [] for t in p.get("tags") or []}
    order = next((str(cd.get("dev")).upper() for s in sts for cd in _conds(s.get("until"))
                  if cd.get("type") == "on" and ORDER.search(names.get(str(cd.get("dev")).upper(), "") + " " + str(s.get("name") or ""))), "")
    # 칸 표
    stl = new.setdefault("stackers", [])
    si = next((i for i, x in enumerate(stl) if str(x.get("target") or "").upper() == tg), None)
    if si is None:
        stl.append({"name": c["name"], "target": tg, "cols": rack_cols(layout, c), "rows": 6, "order": "row", "zones": []})     # 열 = 곁의 랙 모듈 × 3
        si = len(stl) - 1
    R = stacker.regs(si)
    settle = lambda: _wait({"type": "time", "sec": 0.3}, {"type": "off", "dev": c["moving_x"]} if c.get("moving_x") else None,   # noqa: E731
                           {"type": "off", "dev": c["moving_z"]} if c.get("moving_z") else None)
    fk = lambda f: {"type": "on", "dev": at[f]} if at.get(f) else {"type": "time", "sec": 1.0}                                     # noqa: E731
    mid = {"type": "on", "dev": c["at_middle"]} if c.get("at_middle") else {"type": "time", "sec": 1.0}

    def step(nm, outs, until, target=None):
        s = {"name": f"{c['name']}: {nm}", "outs": [d for d in outs if d], "sets": [], "sort": [], "until": until}
        if target is not None:
            s["sets"] = [{"dev": tg, "value": target} if isinstance(target, int) else {"dev": tg, "value": 0, "from": target}]
        return s
    L = c.get("lift")
    store = [step("쉬는 자리(도크 앞)로", [], settle(), stacker.REST),
             step("포크 도크 쪽", [dock_fork], fk(dock_fork), stacker.REST),
             step("들어 올림", [dock_fork, L], {"type": "time", "sec": 1.0}, stacker.REST),
             step("포크 거두기(실은 채)", [L], mid, stacker.REST),
             step("칸 표가 고른 빈 칸으로", [L], settle(), R["store_lock"]),
             step("포크 랙 쪽", [rack_fork, L], fk(rack_fork), R["store_lock"]),
             step("내려놓기", [rack_fork], {"type": "time", "sec": 1.0}, R["store_lock"]),
             step("포크 거두기(넣음)", [], mid, R["store_lock"]),
             step("쉬는 자리로", [], settle(), stacker.REST)]
    retr = [step("꺼낼 칸으로(가장 오래된 것)", [], settle(), R["pick_lock"]),
            step("포크 랙 쪽", [rack_fork], fk(rack_fork), R["pick_lock"]),
            step("들어 올림", [rack_fork, L], {"type": "time", "sec": 1.0}, R["pick_lock"]),
            step("포크 거두기(꺼냄)", [L], mid, R["pick_lock"]),
            step("쉬는 자리(도크 앞)로", [L], settle(), stacker.REST),
            step("포크 도크 쪽", [dock_fork, L], fk(dock_fork), stacker.REST),
            step("도크에 내려놓기", [dock_fork], {"type": "time", "sec": 1.0}, stacker.REST),
            step("포크 거두기", [], mid, stacker.REST)]
    od = geo.get("out_dock") if approach_tail is None and not sts[b + 1:] else None   # 나가는 도크가 따로 있고 출하 길을 모르면(배치에서 만든 창고): 쉬는 자리에서 랙 쪽 포크로 그 도크에
    if od:
        retr = retr[:5] + [step(f"포크 출고 도크({od['name']}) 쪽", [rack_fork, L], fk(rack_fork), stacker.REST),
                           step("출고 도크에 내려놓기", [rack_fork], {"type": "time", "sec": 1.0}, stacker.REST),
                           step("포크 거두기", [], mid, stacker.REST)]
        tail = [{"name": f"{c['name']}: 출고 도크에서 내보내기", "outs": [d for d in (od["drive"], od["exit"]) if d], "sets": [], "sort": [],
                 "until": _wait({"type": "time", "sec": 1.0}, od["free"]) if od.get("free") else {"type": "time", "sec": 3.0}}]
    owner["steps"] = prefix + store
    lines = new.setdefault("lines", [])
    store_q = q
    lines.append({"name": f"{c['name']} 꺼내기·출하", "start": "", "end": owner.get("end") or "", "repeat": True, "steps": retr + tail})
    ret_q = len(lines)                                       # 줄 번호(0 = 본 흐름, n = lines[n-1])
    import flowgen
    st_reg, rt_reg = flowgen.seq_devs(store_q)["step"], flowgen.seq_devs(ret_q)["step"]
    base_sw = owner.get("start_when") or ({"type": "on", "dev": owner["start"]} if owner.get("start") else None)
    base_cs = (base_sw.get("conds") if base_sw and base_sw.get("type") == "all" else [base_sw] if base_sw else [])      # '모두' 안에 '모두'는 안 된다 — 펼쳐 넣는다
    owner["start_when"] = _wait(*base_cs, {"type": "cmp", "dev": rt_reg, "op": "=", "value": 0},
                                {"type": "cmp", "dev": R["store"], "op": "<>", "value": 0})          # 꺼내는 줄이 크레인을 안 쓰고 · 빈 칸이 있을 때
    if geo.get("into") and not any(geo["into"] in [str(d).upper() for d in s.get("outs") or []] for s in prefix):
        # 도크로 들이는 벨트를 설계가 안 돌리면: 도크가 비어 있고 꺼내는 줄이 안 쓸 때 돈다(팔레트가 도크 센서까지 오게)
        new["rules"] = list(new.get("rules") or []) + [{"when": _wait(free, {"type": "cmp", "dev": rt_reg, "op": "=", "value": 0}),
                                                        "outs": [d for d in (geo["into"], geo.get("entry") if od else "") if d]}]     # 들어오는 컨베이어도 같이
    retr_when = [{"type": "cmp", "dev": R["pick"], "op": "<>", "value": 0}, {"type": "cmp", "dev": st_reg, "op": "=", "value": 0}, (od.get("free") or None) if od else free]
    if order:
        retr_when.insert(0, {"type": "on", "dev": order})
    lines[-1]["start_when"] = _wait(*[c2 for c2 in retr_when if c2])
    k_lock_s = len(prefix) + 5
    stl[si]["store"] = {"line": store_q, "lock": k_lock_s, "put": k_lock_s + 3, "code": 1}
    stl[si]["retrieve"] = {"line": ret_q, "lock": 1, "take": 4, "order": "oldest", **({} if order else {"min_count": 3})}
    did.append(f"'{c['name']}': 넣는 줄(도크 신호 {ready['dev']} → 빈 칸) + 꺼내는 줄('{lines[-1]['name']}' — "
               + (f"주문 {order}가 켜지면" if order else "임의로 정한 기준: 찬 칸 3개 이상이면") + " 오래된 칸부터 → 출하 길 " + f"{len(tail)}단계)로 나눔 · 둘은 크레인을 번갈아 씀")
    return new, did


def crane_geom(layout: dict, c: dict) -> dict | None:
    """배치만으로 크레인의 도크: 랙이 있는 쪽의 반대편, 크레인 줄에서 옆으로 0.5~2 m(기본 장면 1.125 m)에 놓인 컨베이어(로딩 컨베이어 먼저) →
    {dock, into, out, ready(도크에 팔레트 있음), free, fork(도크 쪽 포크)}. 포크: 랙의 반대쪽을 향하는 포크가 도크 쪽(Twin-Cell 두 크레인에서 확인 — Forks Right)."""
    parts = layout.get("parts") or []
    q = next((p for p in parts if p.get("i") == c.get("part")), None)
    if q is None or q.get("fx") is None:
        return None
    rx, rz = q["fz"], -q["fx"]

    def side(o):
        return (o["x"] - q["x"]) * rx + (o["z"] - q["z"]) * rz

    def fwd(o):
        return (o["x"] - q["x"]) * q["fx"] + (o["z"] - q["z"]) * q["fz"]
    racks = [side(o) for o in parts if "Rack" in str(o.get("prefab") or "") and abs(side(o)) <= 1.6 and abs(fwd(o)) < 8]     # 제 랙(옆으로 1.25 m) — 옆 크레인의 랙은 빼기
    rack_sign = 1 if sum(racks) >= 0 else -1
    cands = [o for o in parts if o.get("kind") == "conveyor" and 0.5 <= -rack_sign * side(o) <= 2.0 and abs(fwd(o)) <= 15
             and any(str(t.get("device") or "").upper().startswith("Y") for t in o.get("tags") or [])]
    if not cands:
        return None
    dock = sorted(cands, key=lambda o: (0 if "Loading" in str(o.get("prefab") or "") else 1, abs(fwd(o))))[0]
    outs = [t for t in dock.get("tags") or [] if str(t.get("device") or "").upper().startswith("Y")]
    into = next((str(t["device"]).upper() for t in outs if re.search(r"into|in$|입고|들", _short(t), re.I)), str(outs[0]["device"]).upper())
    out = next((str(t["device"]).upper() for t in outs if re.search(r"from|out|출고|내보", _short(t), re.I) and str(t["device"]).upper() != into), "")
    ss = belt_sensors(layout, dock) if dock.get("len") else []
    sen = ss[-1] if ss else None
    if not sen:                                              # 길이를 모르는 로딩 컨베이어: 가운데 1 m 안의 부품 센서
        near = sorted(((math.hypot(s["x"] - dock["x"], s["z"] - dock["z"]), s) for s in _presence(layout)), key=lambda v: v[0])
        if near and near[0][0] <= 1.0:
            s = near[0][1]
            sen = (0, _x(s), "off" if RETRO.search(str(s.get("prefab") or "")) else "on")
    if not sen and c.get("part") is not None:                # 도크에 센서가 없으면 크레인의 'At Load'(짐이 도크 자리에 있음) — Twin-Cell의 Warehouse
        crane_part = next((p for p in parts if p.get("i") == c["part"]), {})
        at_load = next((str(t["device"]).upper() for t in crane_part.get("tags") or [] if re.search(r"at load|load", _short(t), re.I)
                        and str(t.get("device") or "").upper().startswith("X")), "")
        if at_load:
            sen = (0, at_load, "on")
    if not sen:
        return None
    ready = {"type": sen[2], "dev": sen[1]}
    free = {"type": "off" if sen[2] == "on" else "on", "dev": sen[1]}
    fork = c.get("right") if rack_sign > 0 else c.get("left")
    # 나가는 도크(기본 장면 Automated Warehouse · 탱크 공장): 같은 자리(앞뒤 0.6 m 안)에서 랙 쪽으로 0.5~2 m인 로딩 컨베이어 — 꺼낸 팔레트는 쉬는 자리에서 랙 쪽 포크로 여기에 놓는다
    out_dock = None
    od = next((o for o in parts if o is not dock and "Loading" in str(o.get("prefab") or "") and 0.5 <= rack_sign * side(o) <= 2.0 and abs(fwd(o) - fwd(dock)) <= 0.6), None)
    if od is not None:
        osen = sorted(((math.hypot(s["x"] - od["x"], s["z"] - od["z"]), s) for s in _presence(layout)), key=lambda v: v[0])
        s0 = osen[0][1] if osen and osen[0][0] <= 1.0 else None     # 나가는 도크에 센서가 없으면(탱크 공장) 시간으로 내보낸다
        pol = "off" if s0 is not None and RETRO.search(str(s0.get("prefab") or "")) else "on"
        exit_c = next((o for o in parts if o.get("kind") == "conveyor" and "Loading" not in str(o.get("prefab") or "") and abs(fwd(o) - fwd(od)) <= 0.6
                       and 0.8 <= rack_sign * (side(o) - side(od)) <= 2.5), None)
        out_dock = {"name": str((od.get("tags") or [{}])[0].get("name") or "").split(" | ")[0], "drive": _drive(od) or next((str(t["device"]).upper() for t in od.get("tags") or [] if str(t.get("device") or "").upper().startswith("Y")), ""),
                    "ready": {"type": pol, "dev": _x(s0)} if s0 is not None else None,
                    "free": {"type": "off" if pol == "on" else "on", "dev": _x(s0)} if s0 is not None else None, "exit": _drive(exit_c) if exit_c is not None else ""}
    entry_c = next((o for o in parts if o.get("kind") == "conveyor" and "Loading" not in str(o.get("prefab") or "") and abs(fwd(o) - fwd(dock)) <= 0.6
                    and 0.8 <= -rack_sign * (side(o) - side(dock)) <= 2.5), None)
    return {"dock": str((dock.get("tags") or [{}])[0].get("name") or dock.get("prefab")).split(" | ")[0], "into": into, "out": out, "dock_part": dock,
            "out_dock": out_dock, "entry": _drive(entry_c) if entry_c is not None else "",
            "ready": ready, "free": free, "fork": fork}


def crane_unused(spec: dict, layout: dict) -> list[str]:
    """설계가 안 쓰는 크레인 가운데 배치로 도크를 찾을 수 있는 것"""
    import stacker
    used = {str(x.get("dev") or "").upper() for _, sts in _seqs(spec) for s in sts for x in s.get("sets") or []}
    return [c["name"] for c in stacker.cranes(layout) if c.get("target") and str(c["target"]).upper() not in used and crane_geom(layout, c)]


def transfer_unused(spec: dict, layout: dict) -> list[str]:
    """설계가 안 쓰는 옮겨 싣기 집게"""
    out = []
    for t in transfers(layout):
        devs = {t["z"], t["x"], t["grab"], t["pick"]["clamp"]} - {""}
        if not any(str(d).upper() in devs for _, sts in _seqs(spec) for s in sts for d in s.get("outs") or []):
            out.append(t["name"])
    return out


def add_transfer_line(spec: dict, layout: dict, name: str, ts: float = 1.0) -> tuple[dict, list[str]]:
    """안 쓰는 집게에 표준 옮겨 싣기 줄을 새로 넣는다(집는 자리 센서에 부품이 오면 시작)"""
    import copy
    t = next((x for x in transfers(layout) if x["name"] == name), None)
    if not t:
        raise ValueError(f"옮겨 싣기 '{name}'을 찾지 못했습니다")
    new = copy.deepcopy(spec)
    new.setdefault("lines", []).append({"name": f"옮겨 싣기 · {name}", "start": t["pick"]["place"], "end": "", "repeat": True, "steps": transfer_steps(t, ts)})
    return new, [f"안 쓰던 집게 '{name}'에 표준 옮겨 싣기 줄(집는 자리 {t['pick']['place']} → 놓는 자리 {t['drop']['place']})을 넣음"]


# ---------------------------------------------------------------- 설비·센서마다 '할 일'과 '쓰는 센서·컨베이어' — AI가 여기서부터 설정한다
# 사용자: "설비마다 센서마다 AI 도구 붙여서 자기가 해야 할 역할이 뭔지, 연계된 센서와 컨베이어들을 어떻게 이용해야 하는지부터 AI와 설정하게"
def unit_map(spec: dict, layout: dict) -> dict:
    """{units[{name, kind, role, own{출력·되돌림}, sensors{뜻: 장치}, conveyors{뜻: 장치}, standard[순서], status ok|fix|unused, issue}],
        sensors[{dev, name, belt, unit, stop(흐름이 여기서 부품을 세우는가)}]}"""
    import stacker
    spec = spec or {}
    waited = _waited(spec)
    used = {str(d).upper() for _, sts in _seqs(spec) for s in sts for d in s.get("outs") or []} | {str(x.get("dev") or "").upper() for _, sts in _seqs(spec) for s in sts for x in s.get("sets") or []}
    issues = {}
    for i in station_issues(spec, layout):
        issues[i["station"]] = i["text"]
    for i in transfer_issues(spec, layout):
        issues[i["transfer"]] = i["text"]
    for i in crane_issues(spec, layout):
        issues[i["crane"]] = i["text"]
    units, owner_of = [], {}

    def add(name, kind, role, own, sensors, conveyors, standard, devs):
        on = bool(devs & used)
        units.append({"name": name, "kind": kind, "role": role, "own": own, "sensors": sensors, "conveyors": conveyors, "standard": standard,
                      "status": "unused" if not on else ("fix" if name in issues else "ok"), "issue": "설계가 이 설비를 쓰지 않는다" if not on else issues.get(name, "")})
        for d in sensors.values():
            if d:
                owner_of.setdefault(d, name)
    for st in stations(layout):
        add(st["name"], "assembly", "조립: 받는 부품을 맞춰 붙잡고 → 얹을 부품이 다 오면 붙잡고 → 집어 얹고 → 풀어 내보낸다",
            {"Z": st["z"], "X": st["x"], "잡기": st["grab"], "집힘": st["det"], "받는 쪽 클램프": st["recv"]["clamp"], "얹을 쪽 클램프": st["pick"]["clamp"]},
            {"받는 자리": st["recv"]["place"], "얹을 자리": st["pick"]["place"], "받는 쪽 붙잡힘": st["recv"]["clamped"], "얹을 쪽 붙잡힘": st["pick"]["clamped"], "나감": st["leave"]},
            {"받는 쪽 벨트": st["recv"]["conv"], "얹을 쪽 벨트": st["pick"]["conv"]}, [s["name"].split(": ", 1)[1] for s in station_line(st)["steps"]], station_devs(st))
    for t in transfers(layout):
        add(t["name"], "transfer", "옮겨 싣기: 받침(팔레트·박스)을 한 장 불러 가운데에 세우고 → 옮길 부품을 붙잡아 정렬 → 집어서 받침 가운데에 놓는다",
            {"Z": t["z"], "X": t["x"], "잡기": t["grab"], "집힘": t["det"], "클램프": t["pick"]["clamp"], "X 켜면": "놓는 자리 쪽" if t["x_to_drop"] else "집는 자리 쪽"},
            {"집는 자리": t["pick"]["place"], "붙잡힘": t["pick"]["clamped"], "놓는 자리(받침)": t["drop"]["place"]},
            {"집는 쪽 벨트": t["pick"]["conv"], "받침 벨트": t["drop"]["conv"], "받침 Emitter": t["drop"]["carrier"]},
            [s["name"].split(": ", 1)[1] for s in transfer_steps(t)], {t["z"], t["x"], t["grab"]})
    for c in stacker.cranes(layout):
        g = crane_geom(layout, c) or {}
        add(c["name"], "stacker", "창고: 도크에 팔레트가 오면 빈 칸에 넣고, 조건(주문 단추·찬 칸 수)이 되면 오래된 칸부터 꺼내 도크로 내보낸다 — 넣기와 꺼내기가 크레인을 번갈아 쓴다",
            {"칸 번호": c.get("target"), "포크(도크 쪽)": g.get("fork"), "포크(랙 쪽)": c["left"] if g.get("fork") == c.get("right") else c.get("right"), "들기": c.get("lift")},
            {"도크에 팔레트": (g.get("ready") or {}).get("dev", ""), "가운데": c.get("at_middle"), "왼쪽 끝": c.get("at_left"), "오른쪽 끝": c.get("at_right")},
            {"도크 들이기": g.get("into", ""), "도크 내보내기": g.get("out", "")},
            ["넣기: 쉬는 자리 → 포크 도크 쪽 → 들기 → 거두기 → 빈 칸 → 포크 랙 쪽 → 내려놓기 → 거두기", "꺼내기: 오래된 칸 → 포크 랙 쪽 → 들기 → 거두기 → 쉬는 자리 → 포크 도크 쪽 → 내려놓기 → 거두기 → 출하"],
            {str(c.get("target") or "").upper()})
    used |= {str(d).upper() for r in spec.get("rules") or [] for d in r.get("outs") or []}
    for m in machines(layout):
        add(m["name"], "machine", "가공: 원료가 입구에 오면 Start를 누르고 가공이 끝날 때(Busy 꺼짐)까지 붙잡는다 — 로봇이 스스로 싣고 내린다",
            {"Start": m["start"], "가공 중": m["busy"], "뚜껑 만들기": m["lids"] if m["make_lids"] else ""},
            {"입구(원료)": (m["entry"] or {}).get("dev", ""), "나감": (m["exit"] or {}).get("dev", "")}, {"입구로 보내는 벨트": m["feed"]},
            [s["name"].split(": ", 1)[1] for s in machine_line(m)["steps"]] if m["entry"] else [], {m["start"]})
    for dv in diverters(layout):
        add(dv["name"], "diverter", f"분류({DIVERT[dv['kind']]}): 앞에 부품이 오면 기준에 맞는 것만 옆으로 — 기준이 없으면 비전 색으로(임의)",
            {"옮기는 출력": ", ".join(dv["outs"]), "굴림": dv["drive"]}, {"부품 옴": (dv["trigger"] or {}).get("dev", ""), "기준(비전)": dv["crit"]}, {},
            ["부품이 앞에 옴 + 기준 맞음 → 옆으로", "아니면 그대로 지나감"], set(dv["outs"]))
    for n in nostd_units(layout):
        units.append({"name": n["name"], "kind": "nostd", "role": f"{n['title']}: {n['job']}", "own": {"장치": ", ".join(n["devs"])}, "sensors": {}, "conveyors": {},
                      "standard": [], "status": "ai", "issue": "앱 표준 순서가 아직 없다 — 이 할 일과 설명서(fioparts)대로 AI가 짠다"})
    for r in roles(layout):
        if r["kind"] in ("pusher", "stopper", "lift") and not any(u["name"] == r["name"] and u["kind"] == r["kind"] for u in units) \
                and not (r["kind"] == "pusher" and any(u["kind"] == "diverter" for u in units)) \
                and not (r["kind"] == "lift" and any(u["kind"] == "nostd" for u in units)):
            devs = {x.split()[0] for x in r["outs"]}
            add(r["name"], r["kind"], f"{r['title']}: {r['job']}", {"출력": ", ".join(r["outs"]), "되돌림": ", ".join(r["ins"])},
                {"곁의 센서": ", ".join(r["near"][:4])}, {}, r["seq"], devs)
    sensors = []
    for p in _presence(layout):
        d = _x(p)
        b = _belt_of(layout, p)
        sensors.append({"dev": d, "name": next((str(t.get("name") or "") for t in p.get("tags") or [] if str(t.get("device") or "").upper() == d), ""),
                        "belt": _drive(b) if b is not None else "", "unit": owner_of.get(d, ""), "stop": d in waited})
    return {"units": units, "sensors": sensors}


def apply_unit(spec: dict, layout: dict, name: str, ts: float = 1.0) -> tuple[dict, list[str]]:
    """설비 하나만 표준대로 잇는다(조립 스테이션 · 옮겨 싣기 · 창고)"""
    import stacker
    if any(s["name"] == name for s in stations(layout)):
        return apply_station(spec, layout, name)
    if any(t["name"] == name for t in transfers(layout)):
        return add_transfer_line(spec, layout, name, ts) if name in transfer_unused(spec, layout) else apply_transfer(spec, layout, name, ts)
    if any(c["name"] == name for c in stacker.cranes(layout)):
        return apply_crane(spec, layout, name)
    raise ValueError(f"'{name}'은 앱이 표준으로 잇는 설비(조립 스테이션 · 옮겨 싣기 · 창고)가 아닙니다 — 푸셔·멈춤 날·리프트는 [설비 설정 → 움직이는 조건]·gxw_routine으로")


# ---------------------------------------------------------------- 창고 둘레: 도크로 들어오고 나가는 길(턴테이블·컨베이어) · 랙 크기
# 사용자: "stacker도 주변 컨베이어랑 센서랑 warehouse 위치랑 기본적으로 연계해서 움직임을 완성하도록 기본 세팅을 앱 자체에"
# Factory IO 턴테이블(Twin-Cell의 WH Table에서 확인): 0°이면 굴림 축 = 앞(f), 돌림(Turn)을 켜면 90° — 굴림 축 = (−fz, fx).
#   Load(roll) = 그 축의 + 방향, Unload(reverse) = − 방향. 쓰던 줄: 90°에서 Unload = 도크 쪽, Load = 도크에서 받아 반대쪽으로.
def _tdev(p: dict, role: str, rx: str) -> str:
    return next((str(t["device"]).upper() for t in p.get("tags") or [] if str(t.get("role") or "").lower() == role.lower()), "") or _dev(p, rx, rx.startswith("at"))


def turntable_move(tt: dict, d: tuple) -> tuple[bool, str] | None:
    """턴테이블에서 방향 d(단위 벡터)로 보내려면 (돌림을 켜는가, 굴릴 출력) — 축이 맞지 않으면 None"""
    fx, fz = tt.get("fx") or 0, tt.get("fz") or 0
    for turned, (ax, az) in ((False, (fx, fz)), (True, (-fz, fx))):
        dot = ax * d[0] + az * d[1]
        if abs(dot) > 0.7:
            return turned, (_tdev(tt, "roll", "load") if dot > 0 else _tdev(tt, "reverse", "unload"))
    return None


def dock_approach(layout: dict, dock: dict) -> dict | None:
    """도크의 열린 쪽(도크 축 위 2.2 m 안)에 붙은 턴테이블 → {table, center(받침 있음 센서), turn, l0, l90, to_dock, from_dock, inbound{drive, sensor, move}, outbound{drive, move}}"""
    parts = layout.get("parts") or []
    tt = next((p for p in parts if "Turntable" in str(p.get("prefab") or "") and math.hypot(p["x"] - dock["x"], p["z"] - dock["z"]) <= 2.2), None)
    if tt is None:
        return None
    vx, vz = dock["x"] - tt["x"], dock["z"] - tt["z"]
    n = math.hypot(vx, vz) or 1
    to_dock = turntable_move(tt, (vx / n, vz / n))
    from_dock = turntable_move(tt, (-vx / n, -vz / n))
    center = next((_x(s) for s in _presence(layout) if math.hypot(s["x"] - tt["x"], s["z"] - tt["z"]) <= 0.4), "")
    out = {"table": str((tt.get("tags") or [{}])[0].get("name") or "Turntable").split(" | ")[0], "center": center, "turn": _tdev(tt, "turn", "turn"),
           "l0": _tdev(tt, "limitSwitch0", "at load position"), "l90": _tdev(tt, "limitSwitch90", "at unload position"), "to_dock": to_dock, "from_dock": from_dock}
    nb = []
    for p in parts:                                          # 턴테이블에 붙은 다른 길(컨베이어·턴테이블) — 도크는 빼고
        if p is tt or p is dock or not (p.get("kind") == "conveyor" or "Turntable" in str(p.get("prefab") or "")):
            continue
        dd = math.hypot(p["x"] - tt["x"], p["z"] - tt["z"])
        if dd <= 2.4 and any(str(t.get("device") or "").upper().startswith("Y") for t in p.get("tags") or []):
            nb.append((dd, p))
    for _, p in sorted(nb, key=lambda v: v[0]):
        ux, uz = (p["x"] - tt["x"]), (p["z"] - tt["z"])
        m = math.hypot(ux, uz) or 1
        ux, uz = ux / m, uz / m
        toward = p.get("kind") == "conveyor" and (p.get("fx") or 0) * -ux + (p.get("fz") or 0) * -uz > 0.7     # 그 컨베이어가 턴테이블 쪽으로 보낸다 = 들어오는 길
        drive = _drive(p) if p.get("kind") == "conveyor" else _tdev(p, "roll", "load")
        if toward and "inbound" not in out:
            ss = belt_sensors(layout, p) if p.get("len") else []
            out["inbound"] = {"drive": drive, "sensor": ss[-1][1] if ss else "", "move": turntable_move(tt, (-ux, -uz))}
        elif not toward and "outbound" not in out:
            out["outbound"] = {"drive": drive, "move": turntable_move(tt, (ux, uz)), "name": str((p.get("tags") or [{}])[0].get("name") or "").split(" | ")[0]}
    return out if to_dock and from_dock and center else None


def rack_cols(layout: dict, c: dict) -> int:
    """크레인 곁(옆으로 1.6 m 안) 랙 모듈 수 × 3열(Factory IO 랙 한 모듈 = 3열 · 6단) — 9열이 넘으면 9"""
    parts = layout.get("parts") or []
    q = next((p for p in parts if p.get("i") == c.get("part")), None)
    if q is None:
        return 9
    rx, rz = q["fz"], -q["fx"]
    n = sum(1 for o in parts if "Rack" in str(o.get("prefab") or "") and abs((o["x"] - q["x"]) * rx + (o["z"] - q["z"]) * rz) <= 1.6
            and abs((o["x"] - q["x"]) * q["fx"] + (o["z"] - q["z"]) * q["fz"]) < 8)
    return max(1, min(9, n * 3)) if n else 9


def approach_steps(name: str, ap: dict, g: dict) -> tuple[list, list, dict | None]:
    """턴테이블이 붙은 도크의 들어오기(넣는 줄 앞) · 나가기(꺼내는 줄 뒤) 단계 → (앞, 뒤, 넣는 줄의 시작 조건)"""
    def s(nm, outs, until):
        return {"name": f"{name}: {nm}", "outs": [d for d in outs if d], "sets": [], "sort": [], "until": until}
    T = ap["turn"]

    def face(turned):
        return {"type": "on", "dev": ap["l90"] if turned else ap["l0"]} if (ap["l90"] if turned else ap["l0"]) else {"type": "time", "sec": 1.0}
    pre, post, start = [], [], None
    ib = ap.get("inbound")
    if ib and ib.get("move"):
        t_in, roll_in = ib["move"]
        pre += [s(f"{ap['table']}가 들어오는 쪽을 향함", [T] if t_in else [], face(t_in)),
                s(f"{ap['table']}로 받기", ([T] if t_in else []) + [roll_in, ib["drive"]], {"type": "on", "dev": ap["center"]}),
                s(f"{ap['table']} 위 자리 잡기(가운데에서 멈춤)", [T] if t_in else [], {"type": "time", "sec": SETTLE})]
        if ib.get("sensor"):
            start = {"type": "on", "dev": ib["sensor"]}
    t_d, roll_d = ap["to_dock"]
    pre += [s(f"{ap['table']}를 도크 쪽으로", [T] if t_d else [], face(t_d)),
            s("도크로 보내기", ([T] if t_d else []) + [roll_d, g.get("into")], g["ready"])]
    t_f, roll_f = ap["from_dock"]
    post += [s(f"{ap['table']}를 도크 쪽으로(꺼낸 팔레트 받기)", [T] if t_f else [], face(t_f)),
             s(f"도크에서 {ap['table']}로", ([T] if t_f else []) + [roll_f, g.get("out")], {"type": "on", "dev": ap["center"]}),
             s(f"{ap['table']} 위 자리 잡기(가운데에서 멈춤)", [T] if t_f else [], {"type": "time", "sec": SETTLE})]
    ob = ap.get("outbound")
    if ob and ob.get("move"):
        t_o, roll_o = ob["move"]
        post += [s(f"{ap['table']}를 출하 쪽({ob['name']})으로", [T] if t_o else [], face(t_o)),
                 s(f"{ob['name']}로 내보내기", ([T] if t_o else []) + [roll_o, ob["drive"]], _wait({"type": "time", "sec": 1.0}, {"type": "off", "dev": ap["center"]}))]
    return pre, post, start


# ---------------------------------------------------------------- 가공기 셀 · 분류 설비 · (표준 없는) 엘리베이터·팔레타이저·3축 집게 — 태그의 원래 뜻(role)으로 알아본다
# 사용자: "아직 앱이 알아보지 못하는 설비(Palletizer · 3축 · 로봇 셀 · 분류 · 엘리베이터)도" — 기본 장면 21개의 태그 role을 읽어 맞춤.
COLORS = [("파랑", [1, 2, 3]), ("초록", [4, 5, 6]), ("금속", [7, 8, 9])]     # Factory IO 비전 'All Numerical': 1~3 파랑 · 4~6 초록 · 7~9 금속(fioparts)


def _role(p: dict, role: str, io: str = "") -> str:
    for t in p.get("tags") or []:
        d = str(t.get("device") or "").upper()
        if str(t.get("role") or "").lower() == role.lower() and (not io or d.startswith(io)):
            return d
    return ""


def _pres(p: dict) -> dict | None:
    d = _x(p)
    return {"type": "off" if RETRO.search(str(p.get("prefab") or "")) else "on", "dev": d} if d else None


def _near_pres(layout: dict, at: dict, r: float, rx: str = "") -> list:
    out = []
    for s in _presence(layout):
        dd = math.hypot(s["x"] - at["x"], s["z"] - at["z"])
        nm = next((str(t.get("name") or "") for t in s.get("tags") or [] if str(t.get("device") or "").upper() == _x(s)), "")
        if dd <= r and (not rx or re.search(rx, nm, re.I)):
            out.append((dd, s, nm))
    return sorted(out, key=lambda v: v[0])


def machines(layout: dict) -> list[dict]:
    """가공기(MachiningCenter): {name, start, busy, lids(Produce Lids 출력 · 켤지), entry(받침 센서 조건), feed(입구로 보내는 벨트), exit(나감 센서 조건)}"""
    out = []
    for p in layout.get("parts") or []:
        if "MachiningCenter" not in str(p.get("prefab") or ""):
            continue
        start, busy = _role(p, "start", "Y"), _role(p, "isBusy", "X")
        if not (start and busy):
            continue
        nm0 = str((p.get("tags") or [{}])[0].get("name") or "")
        name = nm0.split(" | ")[0] if " | " in nm0 else re.sub(r"\s*\(.*$", "", nm0) or f"가공기 {len(out) + 1}"
        ent = _near_pres(layout, p, 4.5, r"entry|입구|approach") or _near_pres(layout, p, 2.5)
        ext = _near_pres(layout, p, 4.5, r"exit|출구|나감")
        es = ent[0][1] if ent else None
        fb = _belt_of(layout, es) if es is not None else None
        out.append({"name": name, "start": start, "busy": busy, "lids": _role(p, "produceLids", "Y"),
                    "make_lids": not re.search(r"base|베이스|차체", name, re.I), "entry": _pres(es) if es is not None else None,
                    "feed": _drive(fb) if fb is not None else "", "exit": _pres(ext[0][1]) if ext else None})
    return out


def machine_line(m: dict) -> dict:
    """표준 가공: 원료가 입구에 오면 → Start를 Busy가 켜질 때까지 → 가공이 끝날 때(Busy 꺼짐)까지 붙잡는다(떼면 문이 열린 채 선다 — Twin-Cell에서 확인) → 나감 센서까지"""
    mk = [m["lids"]] if m["lids"] and m["make_lids"] else []
    S = [{"name": f"{m['name']}: 가공 시작", "outs": [m["start"]] + mk, "sets": [], "sort": [], "until": {"type": "on", "dev": m["busy"]}},
         {"name": f"{m['name']}: 가공 중(Start 붙잡음)", "outs": [m["start"]] + mk, "sets": [], "sort": [], "until": {"type": "off", "dev": m["busy"]}}]
    if m["exit"]:
        S.append({"name": f"{m['name']}: 나감 확인", "outs": mk, "sets": [], "sort": [], "until": _wait({"type": "time", "sec": 0.5}, m["exit"])})
    return {"name": f"가공 · {m['name']}", "start": m["entry"]["dev"] if m["entry"] and m["entry"]["type"] == "on" else "",
            **({"start_when": m["entry"]} if m["entry"] and m["entry"]["type"] == "off" else {}), "end": "", "repeat": True, "steps": S}


DIVERT = {"Pusher": "푸셔", "PopUpWheelSorter": "팝업 휠", "ChainTransfer": "체인 트랜스퍼", "PivotArmSorter": "피벗 암"}


def diverters(layout: dict) -> list[dict]:
    """분류 설비: {name, kind, outs(옮길 때 켤 출력), drive(늘 돌릴 출력 — 휠·체인의 굴림), trigger(부품이 그 앞에 왔다), crit(비전 레지스터 — 없으면 '')}"""
    parts = layout.get("parts") or []
    vis = [p for p in parts if "Vision" in str(p.get("prefab") or "")]
    out = []
    for p in parts:
        pf = str(p.get("prefab") or "")
        kind = next((k for k in DIVERT if k in pf), "")
        if not kind or not p.get("tags"):
            continue
        nm0 = str(p["tags"][0].get("name") or "")
        name = nm0.split(" | ")[0] if " | " in nm0 else f"{DIVERT[kind]} {sum(1 for x in out if x['kind'] == kind) + 1}"
        if kind == "Pusher":
            act = [next((str(t["device"]).upper() for t in p["tags"] if str(t.get("device") or "").upper().startswith("Y")), "")]
            drive = ""
        elif kind == "PopUpWheelSorter":
            act = [d for d in (_role(p, "Left", "Y") or _role(p, "Right", "Y"),) if d]
            drive = _role(p, "Forward", "Y")
        elif kind == "ChainTransfer":
            act = [d for d in (_role(p, "group2_divertleft", "Y") or _role(p, "group3_divertright", "Y"),) if d]
            drive = _role(p, "group_roll", "Y")
        else:
            act = [d for d in (_role(p, "Turn", "Y"), _role(p, "Rotate", "Y")) if d]
            drive = ""
        act = [d for d in act if d]
        if not act:
            continue
        trg = _near_pres(layout, p, 1.8)                     # 푸셔는 벨트 옆 0.9 m에 있다 — 그 앞 벨트의 센서까지
        v = sorted(((math.hypot(q["x"] - p["x"], q["z"] - p["z"]), q) for q in vis), key=lambda t: t[0])
        crit = next((str(t["device"]).upper() for t in v[0][1].get("tags") or [] if str(t.get("device") or "").upper().startswith("D")), "") if v and v[0][0] <= 3.5 else ""
        high = ""                                            # 비전이 없으면: 라이트 커튼의 '높음' 빔(높이로 나누기 — Sorting by Height)
        if not crit:
            high = next((str(t["device"]).upper() for q in parts if "LightCurtain" in str(q.get("prefab") or "") and math.hypot(q["x"] - p["x"], q["z"] - p["z"]) <= 3.5
                         for t in q.get("tags") or [] if re.search(r"high|높", str(t.get("name") or ""), re.I) and str(t.get("device") or "").upper().startswith("X")), "")
        rfid = ""                                            # 비전·높이가 없으면: 6 m 안의 RFID 리더가 읽은 번호(팔레트·상자 — 짝/홀로 나누기)
        if not crit and not high:
            rr = sorted(((math.hypot(r["x"] - p["x"], r["z"] - p["z"]), r) for r in rfid_readers(layout)), key=lambda t: t[0])
            rfid = rr[0][1]["data"] if rr and rr[0][0] <= 6.0 else ""
        out.append({"name": name, "kind": kind, "outs": act, "drive": drive, "trigger": _pres(trg[0][1]) if trg else None, "crit": crit, "high": high, "rfid": rfid,
                    "x": p["x"], "z": p["z"]})
    return out


def diverter_rules(spec: dict, layout: dict) -> tuple[list[dict], list[str]]:
    """설계가 안 쓰는 분류 설비에 '늘 보는 규칙'(rules) — 비전이 있으면 색으로(임의 기준: 분류 설비마다 다른 색, 나머지는 그대로 지나감), 없으면 넣지 않고 알린다"""
    used = {str(d).upper() for _, sts in _seqs(spec) for s in sts for d in s.get("outs") or []} | \
           {str(d).upper() for r in spec.get("rules") or [] for d in r.get("outs") or []}
    rules, did, k = [], [], 0
    for dv in diverters(layout):
        if any(d in used for d in dv["outs"]):
            continue
        if not dv["trigger"]:
            did.append(f"분류 설비 '{dv['name']}': 앞에 부품 센서가 없어 규칙을 못 넣음 — AI·[설비 설정]에서")
            continue
        if not dv["crit"] and dv.get("high"):                # 높이로: 높은 것(라이트 커튼 '높음' 빔)이면 옆으로
            rules.append({"when": {"type": "all", "conds": [dv["trigger"], {"type": "on", "dev": dv["high"]}]}, "outs": dv["outs"] + ([dv["drive"]] if dv["drive"] else [])})
            if dv["drive"]:
                rules.append({"when": dv["trigger"], "outs": [dv["drive"]]})
            did.append(f"분류 설비 '{dv['name']}': 높은 것(라이트 커튼 {dv['high']})이면 옆으로 — 임의로 정한 기준, 나머지는 그대로")
            continue
        if not dv["crit"] and dv.get("rfid"):                # RFID 번호로: 짝수면 옆으로(임의 기준 — [설비 설정]에서 바꾼다)
            rules.append({"when": {"type": "all", "conds": [dv["trigger"], {"type": "bit", "dev": dv["rfid"], "bit": 0, "value": 0}]}, "outs": dv["outs"] + ([dv["drive"]] if dv["drive"] else [])})
            if dv["drive"]:
                rules.append({"when": dv["trigger"], "outs": [dv["drive"]]})
            did.append(f"분류 설비 '{dv['name']}': RFID 번호({dv['rfid']})가 짝수면 옆으로 — 임의로 정한 기준, 홀수는 그대로")
            continue
        if not dv["crit"]:
            did.append(f"분류 설비 '{dv['name']}': 무엇을 나눌지 볼 센서(비전·높이·RFID)가 곁에 없음 — 기준을 AI·[설비 설정]에서 정할 것")
            continue
        col, vals = COLORS[k % len(COLORS)]
        k += 1
        when = {"type": "all", "conds": [dv["trigger"], {"type": "any", "conds": [{"type": "cmp", "dev": dv["crit"], "op": "=", "value": v} for v in vals]}]}
        rules.append({"when": when, "outs": dv["outs"] + ([dv["drive"]] if dv["drive"] else [])})
        if dv["drive"]:                                      # 휠·체인은 굴림이 돌아야 부품이 지나간다 — 부품이 오면 늘
            rules.append({"when": dv["trigger"], "outs": [dv["drive"]]})
        did.append(f"분류 설비 '{dv['name']}': {col}({','.join(map(str, vals))})이면 옆으로 — 임의로 정한 기준(비전 {dv['crit']}), 나머지는 그대로")
    return rules, did


NOSTD = [("Elevator", "엘리베이터", "층 사이로 올리고 내린다 — 실림 센서 → 목표 층(위·아래 센서 모두) → 내보냄 → 돌아감"),
         ("Palletizer", "팔레타이저", "상자를 층층이 팔레트에 쌓는다 — 상자 들이기 → 밀기 → 층 다 차면 판 열고 엘리베이터 내림 → 다 쌓으면 내보냄"),
         ("PickNPlace", "3축 집게(아날로그)", "X·Y·Z 목표 전압으로 옮긴다 — 집는 자리 위 → 내림 → 잡기(Detected) → 올림 → 놓는 자리 위 → 내림 → 놓기")]


def nostd_units(layout: dict) -> list[dict]:
    """앱에 표준 순서가 아직 없는 설비 — AI가 설명서(fioparts)와 이 할 일대로 짠다"""
    out = []
    in_tr = {t["z"] for t in transfers(layout)}
    for p in layout.get("parts") or []:
        pf = str(p.get("prefab") or "")
        for key, title, job in NOSTD:
            if key in pf and p.get("tags") and not (key == "PickNPlace" and any(str(t.get("device") or "").upper() in in_tr for t in p["tags"])):
                if key == "PickNPlace" and not any(str(t.get("device") or "").upper().startswith("D") for t in p["tags"]):
                    continue                                 # 디지털 집게는 옮겨 싣기 표준이 맡는다
                nm0 = str(p["tags"][0].get("name") or "")
                out.append({"name": nm0.split(" | ")[0] if " | " in nm0 else f"{title} {sum(1 for x in out if x['title'] == title) + 1}", "title": title, "job": job,
                            "devs": [f"{t['device']} {str(t.get('name') or '').split(' | ')[-1]}" for t in p["tags"] if t.get("device")][:14]})
                break
    return out


# ---------------------------------------------------------------- RFID 리더 — 물품 확인·분류 기준(사용자: "rfid도 엄연히 분류나 물품 확인을 위해 넣은 거니까 임의로 AI가 기준을 정해서 분배하고, 나중에 유저가 분배 기준을 정하게")
# 설명서(fioparts): Command 1 = 일련번호 읽기 → Execute를 올리면 Read data에 번호, Status 0 = 성공 · 1 = 태그 없음. 태그는 팔레트·상자에만 있다.
def rfid_readers(layout: dict) -> list[dict]:
    out = []
    for p in layout.get("parts") or []:
        if "RFID" not in str(p.get("prefab") or "") or not p.get("tags"):
            continue

        def dv(rx):
            return next((str(t["device"]).upper() for t in p["tags"] if re.search(rx, _short(t), re.I)), "")
        ex, cmd, data, st = dv(r"^execute"), dv(r"^command$"), dv(r"read data"), dv(r"^status")
        if not (ex and cmd and data):
            continue
        nm0 = str(p["tags"][0].get("name") or "")
        pres = _near_pres(layout, p, 1.2)
        out.append({"name": nm0.split(" | ")[0] if " | " in nm0 else f"RFID {len(out) + 1}", "execute": ex, "command": cmd, "data": data, "status": st,
                    "at": _pres(pres[0][1]) if pres else None, "x": p["x"], "z": p["z"]})
    return out


def rfid_line(r: dict) -> dict:
    """표준 읽기: 물품이 리더 앞에 서면 → Command = 1(일련번호) → Execute를 올려 읽기 → (Status가 성공이면) 번호가 Read data에"""
    S = [{"name": f"{r['name']}: 명령 = 일련번호 읽기", "outs": [], "sets": [{"dev": r["command"], "value": 1}], "sort": [], "until": {"type": "time", "sec": 0.2}},
         {"name": f"{r['name']}: 읽기 실행", "outs": [r["execute"]], "sets": [{"dev": r["command"], "value": 1}], "sort": [], "until": {"type": "time", "sec": 0.3}},
         {"name": f"{r['name']}: 물품이 떠날 때까지", "outs": [], "sets": [], "sort": [], "until": {"type": "off" if r["at"]["type"] == "on" else "on", "dev": r["at"]["dev"]}}]
    return {"name": f"RFID 읽기 · {r['name']}", "start": r["at"]["dev"] if r["at"]["type"] == "on" else "",
            **({"start_when": r["at"]} if r["at"]["type"] == "off" else {}), "end": "", "repeat": True, "steps": S}


def rfid_setup(spec: dict, layout: dict) -> tuple[dict, list[str]]:
    """설계가 안 쓰는 RFID 리더마다 읽기 줄 · 명령 값은 지킨다(hold_sets — 0이면 '태그 있나?'라 번호를 안 읽는다)"""
    import copy
    used = {str(x).upper() for _, sts in _seqs(spec) for s in sts for x in s.get("outs") or []}
    new, did = spec, []
    for r in rfid_readers(layout):
        if r["execute"] in used or not r["at"]:
            continue
        new = copy.deepcopy(new)
        new.setdefault("lines", []).append(rfid_line(r))
        new["hold_sets"] = sorted(set(new.get("hold_sets") or []) | {r["command"]})
        did.append(f"RFID '{r['name']}': 물품이 {r['at']['dev']}에 서면 일련번호를 읽어 {r['data']}에 — 분류·확인 기준으로 쓴다")
    return new, did


# ---------------------------------------------------------------- 턴테이블: 물건이 가운데에 와서 멈춘 뒤에만 돌린다 — 어떤 설계에도 앱이 지킨다
# 사용자: "턴테이블은 물체가 중앙에 올 때까지 기다렸다가 돌리게 해라. 안 그러면 자꾸 각도가 어그러지고 엎어지잖아 — 앱 자체적으로 기본으로"
# (Twin-Cell에서도 들어오는 도중에 돌려 레일을 벗어난 적이 있다.)
SETTLE = 0.5                                                 # 가운데에 온 뒤 멈춰 자리 잡는 시간(초)


def turntables(layout: dict) -> list[dict]:
    """{name, turn, rolls(굴림 출력들), center(가운데 센서 조건 — 없으면 앞/뒤 끝 센서), l0, l90}"""
    out = []
    for p in layout.get("parts") or []:
        if "Turntable" not in str(p.get("prefab") or "") or not p.get("tags"):
            continue
        turn = _role(p, "turn", "Y")
        rolls = [d for d in (_role(p, "roll", "Y"), _role(p, "reverse", "Y")) if d]
        if not turn or not rolls:
            continue
        cen = [s for d, s, _ in _near_pres(layout, p, 0.45)]
        ends = [d for d in (_role(p, "frontLimit", "X"), _role(p, "backLimit", "X")) if d]
        nm0 = str(p["tags"][0].get("name") or "")
        out.append({"name": nm0.split(" | ")[0] if " | " in nm0 else f"턴테이블 {len(out) + 1}", "turn": turn, "rolls": rolls,
                    "center": _pres(cen[0]) if cen else None, "ends": ends,
                    "l0": _role(p, "limitSwitch0", "X"), "l90": _role(p, "limitSwitch90", "X")})
    return out


def _arrived(tt: dict, roll: str):
    """가운데에 왔다는 조건: 가운데 센서 → 없으면 굴리는 방향의 끝 센서(Load = 앞 · Unload = 뒤 — 어림)"""
    if tt["center"]:
        return tt["center"]
    if tt["ends"]:
        d = tt["ends"][0] if roll == tt["rolls"][0] or len(tt["ends"]) < 2 else tt["ends"][1]
        return {"type": "on", "dev": d}
    return None


def turntable_guard(spec: dict, layout: dict) -> tuple[dict, list[str]]:
    """설계의 모든 줄에서: 턴테이블을 돌리기 시작하는(돌림 출력이 바뀌는) 단계 바로 앞 단계가 그 턴테이블로 물건을 받고 있었으면
    → '가운데에 올 때까지 받기' + '멈춰 자리 잡기'를 끼워 넣고, 돌리는 단계에서는 굴림을 끈다. 이미 그렇게 돼 있으면 그대로(다시 해도 같다)."""
    import copy
    new, did = copy.deepcopy(spec), []
    tts = turntables(layout)
    if not tts:
        return spec, []
    for qi, (nm, q) in enumerate([("본 흐름", new)] + [(ln.get("name") or f"병렬 줄 {i}", ln) for i, ln in enumerate(new.get("lines") or [], 1)]):
        sts = q.get("steps") or []
        k = 1
        while k < len(sts):
            prev, cur = sts[k - 1], sts[k]
            po = [str(d).upper() for d in prev.get("outs") or []]
            co = [str(d).upper() for d in cur.get("outs") or []]
            for tt in tts:
                if (tt["turn"] in po) == (tt["turn"] in co):
                    continue                                 # 이 단계에서 돌림이 바뀌지 않는다
                roll = next((r for r in tt["rolls"] if r in po), "")
                if roll and any(r in co for r in tt["rolls"]):
                    cur["outs"] = [d for d in cur.get("outs") or [] if str(d).upper() not in tt["rolls"]]     # 돌리는 동안은 굴리지 않는다
                    did.append(f"'{nm}' {k + 1}단계: {tt['name']}를 돌리는 동안 굴림을 끔")
                if not roll:
                    continue                                 # 앞 단계가 이 턴테이블을 굴리지 않았다(빈 채로 돌거나 이미 멈춰 있다)
                mine = {d for d in ([tt["center"]["dev"]] if tt["center"] else []) + list(tt["ends"])}
                waits = {str(c.get("dev") or "").upper() for c in _conds(prev.get("until"))}
                if not (waits & mine) and not ((prev.get("until") or {}).get("type") == "time" and k >= 2
                                                 and {str(c.get("dev") or "").upper() for c in _conds(sts[k - 2].get("until"))} & mine):
                    continue                                 # 앞 단계는 물건을 '내보내는' 중이었다(다른 센서를 기다림) — 턴테이블은 비어 있다
                if "자리 잡" in str(prev.get("name") or "") and not any(str(d).upper() in tt["rolls"] for d in prev.get("outs") or []):
                    continue                                 # 이미 굴림 없이 자리 잡는 단계가 있다
                keep_turn = [tt["turn"]] if tt["turn"] in po else []
                # 받는 중이었다(가운데·끝 센서까지 굴림) → 굴림을 끄고 잠깐 멈춰 자리 잡은 뒤 돌린다
                ins = [{"name": f"{tt['name']}: 멈춰 자리 잡기(가운데)", "outs": keep_turn, "sets": [], "sort": [], "until": {"type": "time", "sec": SETTLE}}]
                arr = tt["center"] or {"type": "on", "dev": next(iter(mine))}
                sts[k:k] = ins
                shift_steps(new, qi, k, len(ins))            # 이 줄의 단계 번호를 보는 다른 곳(다른 줄의 조건 · 창고 칸 표의 단계)도 밀어 준다
                did.append(f"'{nm}' {k + 1}단계 앞: {tt['name']}를 돌리기 전에 물건이 가운데({arr['dev']})에 와서 멈출 때까지 기다림")
                k += len(ins)
                break
            k += 1
    return (new, did) if did else (spec, [])


def shift_steps(spec: dict, q: int, k: int, n: int) -> None:
    """줄 q의 0부터 센 k 자리에 단계 n개를 끼웠다 → 그 줄의 단계 번호(1부터)가 k보다 큰 것을 가리키는 곳을 n만큼 민다:
    모든 조건의 `cmp 단계 레지스터 값` · 창고 칸 표(stackers)의 store/retrieve lock·put·take"""
    import flowgen
    sd = {flowgen.seq_devs(q)["step"], flowgen.seq_devs(q)["copy"]}

    def fix(c):
        if not isinstance(c, dict):
            return
        if c.get("type") in ("all", "any"):
            for x in c.get("conds") or []:
                fix(x)
        elif c.get("type") == "cmp" and str(c.get("dev") or "").upper() in sd and isinstance(c.get("value"), int) and c["value"] > k:
            c["value"] += n
    for sq in [spec] + list(spec.get("lines") or []):
        fix(sq.get("start_when"))
        for st in sq.get("steps") or []:
            fix(st.get("until"))
            for so in st.get("sort") or []:
                fix(so.get("when"))
    for r in spec.get("rules") or []:
        fix(r.get("when"))
    for so in spec.get("sorts") or []:
        for r in so.get("rules") or []:
            fix(r.get("when"))
    for st in spec.get("stackers") or []:
        for h, keys in ((st.get("store"), ("lock", "put")), (st.get("retrieve"), ("lock", "take"))):
            if isinstance(h, dict) and int(h.get("line", -1)) == q:
                for kk in keys:
                    if isinstance(h.get(kk), int) and h[kk] > k:
                        h[kk] += n
