"""공정 설계의 첫 안을 앱이 먼저 잡는다 — emitter가 있는 쪽이 시작(사용자: "기본적으로 emitter가 있는 쪽이 시작인 경우가 대부분이니까, 앱이 자동적으로
emitter가 있는 지점을 시작점으로 잡고 그걸 기준으로 컨베이어 방향이나 흐름을 알아서 먼저 잡아주는 게 좋을 것 같다. 그다음에 유저가 피드백을 주면 AI가 수정").

`suggest(scene, layout, emitter)` — 장면 파일의 배치(factoryio.read_layout: 위치·Forward·길이·태그)만으로, AI 없이:
  1. 시작 = Emitter. 그 자리의 컨베이어에서 출발한다.
  2. 컨베이어는 Forward 쪽으로 물건을 보낸다(장면 파일의 Forward — 사용자 장면에서 'Run' 태그 컨베이어들이 이 방향으로 이어져 있다). 나가는 끝에서 가장 가까운 다음 설비로 이어 간다 —
     곧게 가는 쪽을 먼저(꺾는 쪽은 감점). 길이를 모르는 것(곡선 컨베이어·분류기·턴테이블·저울·가공기)은 '지나가는 설비'로 보고 그 근처에서 들어가는 끝이 가까운 컨베이어로 넘어간다.
  3. Remover에 닿거나 더 이을 것이 없으면 끝.
  4. 경로 위의 센서를 지나가는 순서로 세워: 첫 센서 = 시작 지점, 마지막 센서 = 끝 지점, 센서 사이마다 한 단계(그 구간의 컨베이어를 켜고 다음 센서가 켜지면 넘어감).
     첫 센서 앞의 컨베이어와 Emitter는 '늘 켜 둘 설비'.
  **어림이다** — 설비의 폭·분류기가 보내는 방향·가공기·집게는 배치만으로 알 수 없다. 그래서 경로와 못 정한 설비를 `why`·`loose`로 같이 돌려주고, 화면이 배치도에 경로를 그려 사용자가 보고 고치게 한다.
`revise(llm, …, feedback)` — 그 첫 안(또는 지금 설계)을 사용자의 말대로 AI가 고친다(`prompts.FLOW_REVISE_SYSTEM`, 결과는 flowgen.normalize로 검사 — 걸리면 한 번 되묻는다).
"""
from __future__ import annotations

import json
import math
import re

import flowgen

REVERSE = re.compile(r"reverse|backward|back\b|−|\s-\s*$|from asrs|역|후진", re.I)
DRIVE = re.compile(r"drive|rollers|\brun\b|\bload\b", re.I)
PASS = {"PopUpWheelSorter": 1.7, "Turntable": 2.2, "MachiningCenter": 3.6, "ChainTransfer": 1.7, "RollerStop": 1.2}     # 지나가는 설비: 이 반지름 안의 컨베이어로 넘어간다
STEP_MAX = 40
PRESENCE = re.compile(r"Sensor|LightArray", re.I)        # Diffuse·Retroreflective·Capacitive·Inductive·Vision … (설비 이름에 Sensor가 들어간 것)


def _is_conv(p: dict) -> bool:
    return p["kind"] == "conveyor"


def _ends(p: dict):
    """곧은 컨베이어의 (들어가는 끝, 나가는 끝) — 길이를 모르면 None"""
    if not _is_conv(p) or not p.get("len"):
        return None
    h = p["len"] / 2
    return (p["x"] - p["fx"] * h, p["z"] - p["fz"] * h), (p["x"] + p["fx"] * h, p["z"] + p["fz"] * h)


def _seg_dist(pt, p: dict) -> float:
    """점에서 설비까지(곧은 컨베이어는 그 선분까지)"""
    e = _ends(p)
    if not e:
        return math.hypot(pt[0] - p["x"], pt[1] - p["z"])
    (ax, az), (bx, bz) = e
    L2 = (bx - ax) ** 2 + (bz - az) ** 2
    t = max(0.0, min(1.0, ((pt[0] - ax) * (bx - ax) + (pt[1] - az) * (bz - az)) / L2)) if L2 else 0.0
    return math.hypot(pt[0] - (ax + (bx - ax) * t), pt[1] - (az + (bz - az) * t))


def _run_tag(p: dict) -> dict | None:
    """그 설비를 '가는 쪽으로' 돌리는 태그(액추에이터) — 이름에 Reverse 같은 말이 없는 첫 번째"""
    outs = [t for t in p["tags"] if t["table"] == "outputs" and t.get("device") and not t["name"].startswith("FACTORY I/O")]
    if not _is_conv(p) and p["prefab"] not in ("Emitter", "Remover"):         # 분류기·턴테이블·가공기: 곧게 보내는 태그만(방향·가공 시작은 앱이 정하지 않는다)
        return next((t for t in outs if DRIVE.search(t["name"])), None)
    return next((t for t in outs if not REVERSE.search(t["name"])), outs[0] if outs else None)


def _sensor_tag(p: dict) -> dict | None:
    ins = [t for t in p["tags"] if t["table"] == "inputs" and t.get("device") and not t["name"].startswith("FACTORY I/O")]
    return next((t for t in ins if re.search(r"detect|sensor|at |감지", t["name"], re.I)), ins[0] if ins else None)


def _walk(layout: dict, start: dict, d0, main: set | None = None) -> dict:
    """start 설비에서 흐름을 따라간다 → {parts, end(Remover), stop, joins(본 흐름에 합류한 설비 번호), alts[(갈라지는 설비, 그쪽 첫 설비)]}.
    main = 이미 잡은 본 흐름의 설비들 — 거기에 닿으면 '합류'로 끝낸다(분기를 따라갈 때)."""
    parts = layout["parts"]
    nodes = [p for p in parts if _is_conv(p) or p["prefab"] in PASS]
    removers = [p for p in parts if p["prefab"] == "Remover"]
    route, seen, alts, d = [start], {start["i"]}, [], d0

    def done(stop, end=None, joins=None):
        return {"parts": [p["i"] for p in route], "end": end, "stop": stop, "joins": joins, "alts": alts}

    while len(route) < 80:
        cur = route[-1]
        e = _ends(cur)
        out = e[1] if e else (cur["x"], cur["z"])
        if e:
            d = (cur["fx"], cur["fz"])
        # 곡선 롤러 컨베이어는 가운데에서 나가는 끝까지가 멀다 — 그 끝에 붙은 턴테이블이 2.4 m쯤 떨어져 있어 길이 거기서 끊겼다(사용자: "턴테이블 부분에서 흐름도가 끊기는 이유가 뭔데")
        reach = 1.7 if e else PASS.get(cur["prefab"], 2.7 if "CurvedRoller" in cur["prefab"] else 2.2)
        if main:                           # 본 흐름의 설비 옆구리로 들어가는 것도 합류다(들어가는 끝이 아니어도) — Remover보다 먼저 본다
            near = min(main, key=lambda i: _seg_dist(out, parts[i]))
            if _seg_dist(out, parts[near]) < 1.3:
                return done("본 흐름에 합류합니다", joins=near)
        end = next((r for r in removers if math.hypot(r["x"] - out[0], r["z"] - out[1]) < 1.6), None)
        if end:
            return done("Remover에 닿았습니다", end["i"])
        cands = []
        for c in nodes:
            if c["i"] in seen:
                continue
            ce = _ends(c)
            into = ce[0] if ce else (c["x"], c["z"])
            dist = math.hypot(into[0] - out[0], into[1] - out[1])
            if dist > max(reach, PASS.get(c["prefab"], 0.0)):               # 가공기처럼 큰 설비는 그 설비의 반지름으로
                continue
            cd = (c["fx"], c["fz"]) if ce else (into[0] - out[0], into[1] - out[1])
            n = math.hypot(*cd) or 1.0
            turn = 1 - (cd[0] * d[0] + cd[1] * d[1]) / n                      # 0 = 곧게, 1 = 직각, 2 = 되돌아감
            if ce and turn > 1.6:
                continue                                                      # 마주 오는 컨베이어로는 안 넘어간다
            cands.append((dist + 0.8 * turn + (0.0 if ce else 0.15), c))
        if not cands:
            return done("더 이어지는 컨베이어를 찾지 못했습니다")
        cands.sort(key=lambda x: x[0])
        best = cands[0][1]
        if main and best["i"] in main:
            return done("본 흐름에 합류합니다", joins=best["i"])
        # 갈림: 고르지 않은 쪽 가운데 곧은 컨베이어로 바로 들어가는 것(가까운 것만 — 멀리 스친 것은 뺀다)
        if best["prefab"] not in PASS:                        # 분류기 앞에서는 적지 않는다 — 다음 번에 그 분류기에서 갈라지는 것으로 적힌다
            alts += [(cur["i"], c["i"]) for sc, c in cands[1:] if _ends(c) and math.hypot(_ends(c)[0][0] - out[0], _ends(c)[0][1] - out[1]) <= 1.3 and (not main or c["i"] not in main)]
        route.append(best)
        seen.add(best["i"])
    return done("경로가 너무 깁니다")


def trace(layout: dict, emitter: dict) -> dict:
    """Emitter에서 흐름을 따라간다 → {parts[설비 번호 순서], end(Remover 번호 또는 None), stop(멈춘 이유), alts[(갈라지는 설비, 그쪽 첫 설비)]}"""
    convs = [p for p in layout["parts"] if _is_conv(p)]
    start = min(convs, key=lambda p: _seg_dist((emitter["x"], emitter["z"]), p), default=None)
    if not start or _seg_dist((emitter["x"], emitter["z"]), start) > 2.0:
        return {"parts": [], "end": None, "stop": "Emitter 근처에 컨베이어가 없습니다", "alts": [], "joins": None}
    return _walk(layout, start, (start["fx"], start["fz"]) if start.get("len") else (emitter["fx"], emitter["fz"]))


def branch(layout: dict, main: list[int], first: int, junction: int | None = None, loose: bool = False) -> dict | None:
    """이미 잡은 줄들(main — 본 흐름·병렬 줄·다른 분기의 설비)에서 갈라지는 분기 하나: first = 그쪽 첫 설비 →
    {from(갈라지는 설비), parts, joins, end, stop, text, tags(갈라지는 설비의 태그 — 보내는 방향을 고를 것), guess(이름이 닮은 태그), runs(분기 컨베이어의 장치), alts(이 분기에서 또 갈라지는 곳)}.
    junction을 안 주면(사용자가 배치도에서 짚은 경우) 그 설비로 들어가는 끝에서 가장 가까운 줄의 설비(3 m 안). loose면 그런 설비가 없어도 받아 준다(from None — 사용자가 짚은 것은 믿는다)."""
    parts = layout["parts"]
    if first in main or not (0 <= first < len(parts)) or not (_is_conv(parts[first]) or parts[first]["prefab"] in PASS):
        return None
    f = parts[first]
    e = _ends(f)
    into = e[0] if e else (f["x"], f["z"])
    if junction is None:
        junction = min(main, key=lambda i: _seg_dist(into, parts[i]), default=None)
        if junction is None or _seg_dist(into, parts[junction]) > 3.0:
            if not loose:
                return None
            junction = None
    w = _walk(layout, f, (f["fx"], f["fz"]), set(main))
    name = lambda i: (parts[i]["tags"][0]["name"].split(" | ")[0] if parts[i]["tags"] else parts[i]["prefab"])  # noqa: E731
    words = {x.lower() for i in w["parts"][:3] for t in parts[i]["tags"] for x in re.findall(r"[A-Za-z가-힣]{3,}", t["name"].split(" | ")[0])}
    tags = [{"device": t["device"], "name": t["name"]} for t in (parts[junction]["tags"] if junction is not None else [])
            if t["table"] == "outputs" and t.get("device") and not DRIVE.search(t["name"])]
    guess = next((t["device"] for t in tags if any(x in t["name"].split(" | ")[-1].lower() for x in words)), "")
    runs = [t["device"] for i in w["parts"] for t in (_run_tag(parts[i]),) if t]
    return {"from": junction, "from_name": name(junction) if junction is not None else "", "first": first, "parts": w["parts"], "joins": w["joins"], "end": w["end"], "stop": w["stop"],
            "text": " → ".join(dict.fromkeys(name(i) for i in w["parts"])), "tags": tags, "guess": guess, "runs": list(dict.fromkeys(runs)), "alts": w["alts"]}


def branches(layout: dict, lines: list[tuple[str, list[int], list]]) -> list[dict]:
    """알아서 찾은 분기들 — lines = [(줄 이름, 그 줄의 설비들, 갈림 alts)] (본 흐름과 병렬 줄 모두). 분기에서 또 갈라지는 것도 따라간다(많아야 24개)."""
    taken = {i for _n, ps, _a in lines for i in ps}
    queue = [(name, j, f) for name, _ps, alts in lines for j, f in alts]
    out = []
    while queue and len(out) < 24:
        line, junction, first = queue.pop(0)
        if first in taken:
            continue
        b = branch(layout, sorted(taken), first, junction)
        if not b:
            continue
        b["line"] = line
        out.append(b)
        taken.update(b["parts"])
        queue += [(f"분기 {len(out)}", j, f) for j, f in b["alts"]]
    return out


# 흐름 위에서 물건을 옮기거나 막는 설비(사용자: "pickNplace, pusher 등과 같은 분류기(불량 제거 등)는 흐름도에 포함은 시키되, 별도의 색과 방향으로 표기").
# 종류는 설비 이름(prefab)으로: 푸셔 = 줄 밖으로 밀어낸다 · 집게 = 집어서 옮긴다 · 분류기 = 갈라 보낸다 · 멈춤 = 막아 세운다.
HANDLERS = [("pusher", "푸셔", re.compile(r"Pusher", re.I), 2.4), ("picker", "집게", re.compile(r"PickNPlace|PickAndPlace|Palletizer|Gantry", re.I), 3.2),
            ("sorter", "분류기", re.compile(r"Sorter|Turntable|ChainTransfer|Diverter", re.I), 1.2), ("stop", "멈춤", re.compile(r"StopBlade|RollerStop|Stopper", re.I), 1.5)]


def handlers(layout: dict, lines: list[tuple[str, list[int]]]) -> list[dict]:
    """줄(lines = [(이름, 설비들)]) 곁의 옮기는 설비 → [{part, kind, label, name, x, z, to[x, z] 또는 None(방향 없음), line, at(그 줄의 설비), devices[{device, name}]}].
    방향은 **어림**: 설비 자리에서 가장 가까운 줄의 점 쪽으로 — 푸셔는 줄을 가로질러 더 나아가고(밀어내는 쪽), 집게는 그 점까지(줄과 설비 사이를 오간다).
    줄 위에 놓인 것(분류기·멈춤)은 방향이 없다(분류기가 보내는 쪽은 분기 점선이 보여 준다)."""
    parts, out = layout["parts"], []
    for q in parts:
        hit = next((h for h in HANDLERS if h[2].search(q["prefab"])), None)
        if not hit:
            continue
        kind, label, _rx, reach = hit
        best = None
        for name, ps in lines:
            for i in ps:
                d = _seg_dist((q["x"], q["z"]), parts[i])
                if d <= reach and (best is None or d < best[0]):
                    best = (d, name, i)
        if not best:
            continue
        d, line, at = best
        c = parts[at]
        e = _ends(c)
        if e:                                                 # 그 줄(곧은 컨베이어) 위에서 가장 가까운 점
            (ax, az), (bx, bz) = e
            L2 = (bx - ax) ** 2 + (bz - az) ** 2
            t = max(0.0, min(1.0, ((q["x"] - ax) * (bx - ax) + (q["z"] - az) * (bz - az)) / L2)) if L2 else 0.0
            px, pz = ax + (bx - ax) * t, az + (bz - az) * t
        else:
            px, pz = c["x"], c["z"]
        to = None
        if d > 0.35 and kind in ("pusher", "picker"):
            ux, uz = (px - q["x"]) / d, (pz - q["z"]) / d
            ext = 1.6 if kind == "pusher" else 0.0            # 푸셔는 줄 너머까지(밀어내는 쪽), 집게는 줄까지
            to = [round(px + ux * ext, 2), round(pz + uz * ext, 2)]
        devs = [{"device": t["device"], "name": t["name"]} for t in q["tags"] if t["table"] == "outputs" and t.get("device")]
        out.append({"part": q["i"], "kind": kind, "label": label, "name": (q["tags"][0]["name"].split(" | ")[0] if q["tags"] else q["prefab"]), "prefab": q["prefab"],
                    "x": q["x"], "z": q["z"], "to": to, "line": line, "at": at, "devices": devs})
    order = {k: n for n, (k, *_r) in enumerate(HANDLERS)}
    return sorted(out, key=lambda h: (order[h["kind"]], h["part"]))


def _sensors(layout: dict, route: list[int]) -> list[dict]:
    """경로 위의 센서를 지나가는 순서로 → [{part, dev, name, at(경로에서 몇 번째 설비), t}]"""
    parts = layout["parts"]
    out = []
    in_route = set(route)
    carriers = [q for q in parts if _is_conv(q) or q["prefab"] in PASS]       # 센서가 달릴 수 있는 설비 전부(이 줄 것이 아니어도)
    for p in parts:
        if _is_conv(p) or p["prefab"] in PASS or p["prefab"] in ("Emitter", "Remover"):
            continue
        # 센서는 **가장 가까운 컨베이어의 것**이다 — 그 컨베이어가 이 줄에 없으면 옆줄의 센서다. (실제 AI가 짚어 줌: 베이스 컨베이어 줄이 1.1 m 옆 뚜껑 컨베이어의
        # 'Lid at place'를 기다려 멈춘다 — 예전엔 줄에서 1 m 안이면 누구 것이든 끌어왔다.)
        home = min(carriers, key=lambda q: _seg_dist((p["x"], p["z"]), q), default=None)
        if home is None or home["i"] not in in_route:
            continue
        if not PRESENCE.search(p["prefab"]):                  # 부품을 보는 센서만 — 푸셔의 Extended·집게의 Item detected·위치 결정기의 at limit 같은 설비 상태는 부품이 지나가도 안 켜진다
            continue                                          # (사용자의 Twin-Cell: 16단계가 'QC pusher | Extended'를 기다려 거기서 영영 멈추는 설계가 나왔다)
        tag = _sensor_tag(p)
        if not tag:
            continue
        best = None
        for k, i in enumerate(route):
            c = parts[i]
            dist = _seg_dist((p["x"], p["z"]), c)
            if dist > (1.0 if _ends(c) else 1.4) or (best and dist >= best[0]):
                continue
            t = ((p["x"] - c["x"]) * c["fx"] + (p["z"] - c["z"]) * c["fz"]) if _ends(c) else 0.0
            best = (dist, k, t)
        if best:
            out.append({"part": p["i"], "dev": tag["device"], "name": tag["name"], "at": best[1], "t": round(best[2], 2)})
    out.sort(key=lambda s: (s["at"], s["t"]))
    seen, uniq = set(), []
    for s in out:
        if s["dev"] not in seen:
            seen.add(s["dev"])
            uniq.append(s)
    return uniq


def _one_button(scene: dict, kind: str) -> str:
    """그 종류의 버튼이 장면에 하나뿐이면 그 장치(여럿이면 엉뚱한 것을 고르지 않게 빈 글)"""
    hits = [x["device"] for x in scene["tags"].get("inputs") or [] if kind.lower() in (x.get("part") or "").lower()]
    return hits[0] if len(hits) == 1 else ""


def _line_steps(layout: dict, route: list[int], always: list[str]) -> dict:
    """한 줄(route = 설비 번호 순서)을 센서로 나눠 단계로 → {steps, spans, start, end, sensors}. 첫 센서 앞의 컨베이어는 always에 넣는다(always는 여기서 늘어난다).
    센서가 둘보다 적으면 steps는 빈 목록(단계로 나눌 수 없다 — 부르는 쪽이 정한다)."""
    parts = layout["parts"]
    sens = _sensors(layout, route)
    run = {k: _run_tag(parts[i]) for k, i in enumerate(route)}
    steps, spans = [], []
    if len(sens) < 2:
        return {"steps": [], "spans": [], "start": sens[0]["dev"] if sens else "", "end": "", "sensors": sens, "run": run}
    first = sens[0]
    always += [run[k]["device"] for k in range(first["at"] + 1) if run[k] and run[k]["device"] not in always]
    for a, b in zip(sens, sens[1:]):
        outs = []
        for k in range(a["at"], b["at"] + 1):
            if run[k] and run[k]["device"] not in outs and run[k]["device"] not in always:
                outs.append(run[k]["device"])
        if not outs and not steps:
            first = b                                                         # 켤 것이 없는 첫 구간: 시작 지점을 다음 센서로 옮긴다
            continue
        if not outs and steps:
            steps[-1]["until"] = {"type": "on", "dev": b["dev"]}              # 켤 것이 없는 구간은 앞 단계에 붙인다
            steps[-1]["name"] = steps[-1]["name"].split(" → ")[0] + " → " + b["name"].split(" | ")[0]
            spans[-1] = (spans[-1][0], b["at"])
            continue
        steps.append({"name": f"{a['name'].split(' | ')[0]} → {b['name'].split(' | ')[0]}"[:40], "outs": outs, "sets": [], "sort": [], "until": {"type": "on", "dev": b["dev"]}})
        spans.append((a["at"], b["at"]))
    steps, spans = steps[:STEP_MAX], spans[:STEP_MAX]
    return {"steps": steps, "spans": spans, "start": first["dev"] if steps else "", "end": steps[-1]["until"]["dev"] if steps else "", "sensors": sens, "run": run}


def suggest(scene: dict, layout: dict, emitter: int | None = None, ts: float = 1.0) -> dict:
    """첫 안 → {ok, spec(flowgen의 모양 — 화면에서 고칠 수 있게 검사 전), route{parts, sensors, end, emitter}, starts[고를 수 있는 시작점], why[글], loose[못 정한 설비]}"""
    parts = layout["parts"]
    emitters = [p for p in parts if p["prefab"] == "Emitter"]
    if not emitters:
        return {"ok": False, "error": "이 장면에는 Emitter가 없어 시작점을 자동으로 잡지 못했습니다 — 시작 지점 센서를 직접 고르세요"}
    traced = {e["i"]: trace(layout, e) for e in emitters}
    starts = sorted(({"emitter": e["i"], "name": (e["tags"][0]["name"] if e["tags"] else "Emitter"), "conveyors": sum(1 for i in traced[e["i"]]["parts"] if _is_conv(parts[i])),
                     "reaches_remover": traced[e["i"]]["end"] is not None} for e in emitters), key=lambda s: (-s["conveyors"], s["emitter"]))
    em = next((e for e in emitters if e["i"] == emitter), None) or next(e for e in emitters if e["i"] == starts[0]["emitter"])
    tr = traced[em["i"]]
    if not tr["parts"]:
        return {"ok": False, "error": tr["stop"], "starts": starts}
    sens = _sensors(layout, tr["parts"])
    names = {t["device"]: t["name"] for p in parts for t in p["tags"] if t.get("device")}
    run = {k: _run_tag(parts[i]) for k, i in enumerate(tr["parts"])}                          # 경로 순번 → 그 설비를 돌리는 태그
    always = [t["device"] for t in (_run_tag(em),) if t]
    # 같은 컨베이어에 놓인 다른 Emitter도 같이 켠다(같은 줄에 원료를 내는 것)
    always += [t["device"] for e in emitters if e["i"] != em["i"] and traced[e["i"]]["parts"][:1] == tr["parts"][:1] for t in (_run_tag(e),) if t and t["device"] not in always]
    if tr["end"] is not None and (t := _run_tag(parts[tr["end"]])):
        always.append(t["device"])
    # Emitter가 여럿 = 시작점이 여럿인(병렬로 도는) 공장. 고른 시작점의 줄이 본 흐름이고, 나머지 Emitter의 줄은 '공급 라인'으로 같이 잡는다:
    # 본 흐름과 만나는 데까지가 그 줄의 몫(만나면 합류, 안 만나면 따로 끝까지 가는 줄). 공정 설계는 순서 하나라서 공급 라인의 Emitter·컨베이어는 '늘 켜 둘 설비'에 넣는다.
    feeders, main_set, taken = [], set(tr["parts"]), {tr["parts"][0]}
    line_of = {i: "본 흐름" for i in tr["parts"]}             # 설비 → 그 설비가 속한 줄 (병렬 줄이 다른 병렬 줄에 닿으면 거기서 합류 — 남의 줄을 끝까지 따라가지 않게)
    for e in sorted(emitters, key=lambda e: [x["emitter"] for x in starts].index(e["i"])):     # 길게 이어지는 줄부터
        main_set = set(line_of)
        t2 = traced[e["i"]]
        if e["i"] == em["i"] or not t2["parts"] or t2["parts"][0] in taken:
            continue
        taken.add(t2["parts"][0])
        falts = []
        if t2["parts"][0] in main_set:                        # 본 흐름의 설비 위에 바로 놓인 Emitter
            own, joins, fend = [], t2["parts"][0], None
        else:                                                 # 본 흐름과 만나는 데까지 따라간다(옆구리로 들어가는 것도 합류)
            f0 = parts[t2["parts"][0]]
            w = _walk(layout, f0, (f0["fx"], f0["fz"]) if f0.get("len") else (e["fx"], e["fz"]), main_set)
            own, joins, fend, falts = w["parts"], w["joins"], w["end"], w["alts"]
        runs = [x["device"] for x in [_run_tag(o) for o in emitters if traced[o["i"]]["parts"][:1] == t2["parts"][:1]] + [_run_tag(parts[i]) for i in own] if x]
        if fend is not None and (x := _run_tag(parts[fend])):
            runs.append(x["device"])
        feeders.append({"emitter": e["i"], "name": (e["tags"][0]["name"] if e["tags"] else "Emitter"), "parts": own, "joins": joins, "joins_line": line_of.get(joins, "") if joins is not None else "", "end": fend, "runs": list(dict.fromkeys(runs)), "alts": falts,
                        "text": " → ".join(dict.fromkeys((parts[i]["tags"][0]["name"].split(" | ")[0] if parts[i]["tags"] else parts[i]["prefab"]) for i in own)) or "(바로 합류)"})
        always += [d for d in feeders[-1]["runs"] if d not in always]
        for i in own:
            line_of.setdefault(i, f"시작 {len(feeders) + 1}")
    for e in emitters:                                        # 줄을 못 찾은 Emitter(곁에 컨베이어가 없거나 다른 Emitter와 같은 컨베이어)도 운전 중에는 낸다 —
        if (t := _run_tag(e)) and t["device"] not in always:  # 사용자: "돌리니까 emitter에서 아이템들이 한꺼번에 나오질 않는다"
            always.append(t["device"])
    ls = _line_steps(layout, tr["parts"], always)             # 본 흐름을 센서로 나눈 단계 (spans[k] = k번째 단계가 맡는 경로 구간)
    steps, spans, start_dev, end_dev = ls["steps"], ls["spans"], ls["start"], ls["end"]
    if not steps:
        outs = [run[k]["device"] for k in run if run[k] and run[k]["device"] not in always]
        steps = [{"name": "이송", "outs": outs, "sets": [], "sort": [], "until": {"type": "time", "sec": 10}}]
        spans = [(0, len(tr["parts"]) - 1)]
    # 병렬 줄마다 따로 도는 단계(사용자: "병렬 줄마다 따로 단계로 도는 순서 회로도 만들어줘"): 그 줄의 센서가 둘 이상이면 제 순서로, 아니면 예전처럼 늘 돌린다
    lines = []
    for n, fd in enumerate(feeders, 2):
        fd["line"] = None
        if len(lines) >= flowgen.LINE_MAX or not fd["parts"]:
            continue
        mine = [parts[fd["emitter"]]] + [o for o in emitters if traced[o["i"]]["parts"][:1] == fd["parts"][:1]]
        keep = [x["device"] for x in [_run_tag(o) for o in mine] + ([_run_tag(parts[fd["end"]])] if fd["end"] is not None else []) if x]     # Emitter·Remover는 늘
        la = list(dict.fromkeys(keep))
        ln = _line_steps(layout, fd["parts"], la)
        if not ln["steps"]:
            continue                                                          # 센서가 모자라 단계로 못 나눈다 → 늘 켜 둘 설비에 그대로
        stepped = {d for st in ln["steps"] for d in st["outs"]}
        always[:] = [d for d in always if d not in stepped]                   # 단계가 맡는 컨베이어는 '늘'에서 뺀다(둘 다에 있으면 늘 도는 쪽이 이긴다)
        always += [d for d in la if d not in always]
        fd["line"] = len(lines)
        fd["steps"] = len(ln["steps"])
        feed = list(dict.fromkeys(x["device"] for x in [_run_tag(o) for o in mine] if x)) if ln["start"] else []      # 이 줄의 Emitter: 시작 지점을 기다리는 동안만(한 번에 하나씩)
        always[:] = [d for d in always if d not in feed]
        lines.append({"name": f"시작 {n} · {fd['name'].split(' | ')[0]}"[:60], "start": ln["start"], "end": ln["end"], "repeat": True, "steps": ln["steps"], "start_outs": feed})
    used = set(always) | {d for s in steps for d in s["outs"]} | {d for ln in lines for st in ln["steps"] for d in st["outs"]}
    loose = [{"part": i, "prefab": parts[i]["prefab"], "devices": [t["device"] for t in parts[i]["tags"] if t["table"] == "outputs" and t.get("device") and t["device"] not in used]}
             for i in tr["parts"]]
    loose = [x for x in loose if x["devices"]]
    sb, pb = _one_button(scene, "StartPushButton"), _one_button(scene, "StopPushButton")
    path_names = " → ".join((run[k]["name"].split(" | ")[0] if run[k] else parts[i]["prefab"]) for k, i in enumerate(tr["parts"]))
    why = [f"시작: {names.get(always[0], 'Emitter') if always else 'Emitter'} — Emitter가 있는 쪽을 시작으로 잡았습니다.",
           f"흐름({len(tr['parts'])}개 설비): {path_names}",
           f"끝: {tr['stop']}" + (f" ({parts[tr['end']]['tags'][0]['name']})" if tr["end"] is not None and parts[tr["end"]]["tags"] else ""),
           f"경로 위의 센서 {len(sens)}개를 지나가는 순서로 단계 {len(steps)}개로 나눴습니다." if len(sens) >= 2 else "경로 위에 센서가 부족해 한 단계(10초)로 두었습니다 — 넘어가는 조건을 고치세요."]
    for n, fd in enumerate(feeders, 2):
        tail = (f"{(parts[fd['joins']]['tags'][0]['name'].split(' | ')[0] if parts[fd['joins']]['tags'] else parts[fd['joins']]['prefab'])}에서 {fd.get('joins_line') or '본 흐름'}에 합류" if fd["joins"] is not None
                else "본 흐름과 만나지 않고 따로 갑니다" + (" (Remover까지)" if fd["end"] is not None else ""))
        how = (f"이 줄은 따로 도는 단계 {fd['steps']}개로 나눴습니다(병렬 줄 {fd['line'] + 1})." if fd.get("line") is not None
               else "이 줄에는 센서가 모자라 단계로 나누지 못하고 Emitter·컨베이어를 '늘 켜 둘 설비'에 넣었습니다.")
        why.append(f"시작점 {n}(병렬): {fd['name']} → {fd['text']} — {tail}. {how}")
    brs = branches(layout, [("본 흐름", tr["parts"], tr["alts"])] + [(f"시작 {n}", fd["parts"], fd["alts"]) for n, fd in enumerate(feeders, 2)])
    if brs:
        why.append(f"분기점 {len(brs)}곳을 찾았습니다(줄마다 곧게 가는 쪽을 그 줄로 잡았습니다): " + " / ".join(f"[{b['line']}] {b['from_name']}에서 {b['text'].split(' → ')[0]} 쪽" for b in brs)
                   + " — 아래 [분기점]에서 보내는 조건을 정해 넣으세요. 못 찾은 곳은 배치도에서 우클릭으로 짚을 수 있습니다.")
    hs = handlers(layout, [("본 흐름", tr["parts"])] + [(f"시작 {n}", fd["parts"]) for n, fd in enumerate(feeders, 2)] + [(f"분기 {n}", b["parts"]) for n, b in enumerate(brs, 1)])
    if hs:
        kinds = {}
        for h in hs:
            kinds.setdefault(h["label"], []).append(h["name"])
        why.append("흐름 곁의 옮기는 설비: " + " / ".join(f"{k} {len(v)}개({', '.join(dict.fromkeys(v))})" for k, v in kinds.items())
                   + " — 배치도에 자주색으로, 옮기는 방향은 화살표로 그렸습니다(방향은 자리로 어림한 것). 언제 움직일지는 단계나 '늘 보는 분류'에 넣어 정하세요.")
    if loose:
        why.append("자동으로 정하지 못한 설비(분류 방향·가공 시작·되돌리기 등): " + ", ".join(f"{d} {names.get(d, '')}".strip() for x in loose for d in x["devices"]))
    if len(starts) > 1:
        why.append(f"이 장면에는 Emitter가 {len(starts)}개 있습니다 — 가장 길게 이어지는 쪽을 본 흐름(단계로 나눈 줄)으로 골랐고 [시작점]에서 바꿀 수 있습니다. "
                   "나머지는 병렬 줄입니다 — 센서가 있는 줄은 제 단계 번호로 따로 돌고(공정 설계의 '병렬 줄'), 센서가 모자란 줄은 늘 돕니다.")
    note = "앱이 배치에서 자동으로 잡은 흐름:\n" + "\n".join("- " + w for w in why)
    main_feed = []                                            # 본 흐름의 Emitter(같은 컨베이어에 놓인 것 포함): 시작 지점을 기다리는 동안만 켠다 —
    if start_dev:                                             # 순서 회로는 부품 하나만 따라가므로, 늘 내보내면 입구에 부품이 쌓여 선다
        main_feed = list(dict.fromkeys(x["device"] for x in [_run_tag(o) for o in emitters if traced[o["i"]]["parts"][:1] == tr["parts"][:1]] if x))
        always = [d for d in always if d not in main_feed]
    spec = {"start_btn": sb, "stop_btn": pb, "stop_nc": True, "auto_start": not sb, "start": start_dev, "end": end_dev, "repeat": True,
            "always_on": always, "start_outs": main_feed, "rules": [], "steps": steps, "lines": lines, "note": note, "feed_cont": True}
    import flowrules                                          # 공장은 끊임없이 돈다 — 처음부터 연속 투입, 흐르기만 하는 컨베이어는 늘 돌게(서는 것은 설비 앞·병목 때만)
    spec["cont_outs"] = flowrules.check(spec, layout)["stops"]
    try:                                                      # 설비의 목적대로가 기본: 조립 스테이션 · 옮겨 싣기 · 흐름의 벨트 · 연속 투입(flowrules.unit_setup)
        spec, _did = flowrules.unit_setup(spec, layout, ts)
    except ValueError:
        pass
    return {"ok": True, "spec": spec, "route": {"parts": tr["parts"], "sensors": [s["part"] for s in sens], "end": tr["end"], "emitter": em["i"]},
            "starts": starts, "why": why, "loose": loose, "branches": brs, "spans": spans, "feeders": feeders, "handlers": hs}


# ---------------------------------------------------------------- 사용자의 말대로 AI가 고친다
def layout_brief(layout: dict, route: dict | None = None) -> str:
    """AI에게 줄 배치: 태그가 있는 설비마다 위치·방향·장치 (경로 순서가 있으면 그것도)"""
    rows = []
    for p in layout["parts"]:
        devs = [f"{t['device']}={t['name']}" for t in p["tags"] if t.get("device")]
        if devs:
            rows.append(f"  #{p['i']} {p['prefab']} ({p['x']:.1f}, {p['z']:.1f})" + (f" 방향({p['fx']:+.0f}, {p['fz']:+.0f}) 길이 {p['len']:g}m" if _is_conv(p) and p.get("len") else "") + " : " + ", ".join(devs))
    out = "[설비 배치 — 위에서 본 좌표(m). 컨베이어는 '방향'쪽으로 물건을 보낸다]\n" + "\n".join(rows)
    if route and route.get("parts"):
        out += "\n[앱이 따라간 흐름(설비 번호 순서)] " + " → ".join(f"#{i}" for i in route["parts"])
    return out


def revise(llm, scene: dict, layout: dict, spec: dict, feedback: str, route: dict | None = None) -> dict:
    """지금 설계를 사용자의 말대로 고친다 → {spec, summary, asked_again}. AI가 낸 설계는 flowgen.normalize로 검사한다(걸리면 그 오류를 주고 한 번 되묻는다)."""
    import prompts
    import scenegen
    if not str(feedback or "").strip():
        raise ValueError("어떻게 고칠지 적어 주세요")
    import flowrules
    user = "\n\n".join(x for x in [scenegen.brief(scene), layout_brief(layout, route), "[지금 공정 설계(JSON)]\n" + json.dumps(spec, ensure_ascii=False, indent=1),
                                   flowrules.check(spec, layout)["text"],          # 끊김 점검(이유 없이 서는 컨베이어 · 연속 투입 · 긴 줄)
                                   flowrules.roles_text(layout),                   # 설비의 목적(집게·클램프·위치 결정기 …) — 흐름을 그 목적대로 잇게
                                   "[사용자가 고쳐 달라는 것]\n" + str(feedback).strip()[:3000]] if x)

    def take(raw):
        if not isinstance(raw, dict) or not isinstance(raw.get("spec"), dict):
            raise flowgen.SpecError("AI가 설계를 내지 않았습니다")
        s = raw["spec"]
        for st in s.get("steps") or []:
            st.setdefault("outs", []), st.setdefault("sets", []), st.setdefault("sort", [])
        s.setdefault("rules", [])
        for ln in s.setdefault("lines", []) or []:
            for st in ln.get("steps") or []:
                st.setdefault("outs", []), st.setdefault("sets", []), st.setdefault("sort", [])
        for k in ("ui", "stackers", "hold_sets", "cont_outs", "feed_cont"):        # AI가 빠뜨린 열쇠는 원래 설계의 것 그대로(화면 설정·창고 칸 표가 사라지지 않게)
            if k in spec and k not in s:
                s[k] = spec[k]
        flowgen.normalize(s, scene)                                           # 장면에 없는 장치·빠진 값이면 SpecError
        import routines                                                     # AI가 바로 넣은 분류 지점 → ui.sorts(나중에 [설비 설정 → 여러 곳으로 나누기]에서 기준을 바꾼다)
        s = routines.with_sort_ui(s, {t["device"]: t["name"] for tb in scene["tags"].values() for t in tb or [] if isinstance(t, dict) and t.get("device")})
        return s, str(raw.get("summary") or "")[:1500]

    raw = llm.chat_json(prompts.FLOW_REVISE_SYSTEM, user, max_tokens=8000, temperature=0.2, timeout=240)
    try:
        s, summary = take(raw)
        return {"spec": s, "summary": summary, "asked_again": False}
    except flowgen.SpecError as e:
        hist = [{"role": "user", "content": user}, {"role": "assistant", "content": json.dumps(raw, ensure_ascii=False)[:20000]}]
        again = f"그 설계는 검사에 걸렸습니다: {e}\n이 장면에 있는 장치만 써서, 같은 JSON 모양으로 고쳐서 다시 내 주세요."
        s, summary = take(llm.chat_json(prompts.FLOW_REVISE_SYSTEM, again, max_tokens=8000, temperature=0.1, timeout=240, history=hist))
        return {"spec": s, "summary": summary, "asked_again": True}


# ---------------------------------------------------------------- 돌려 본 뒤 설계 고치기
# 사용자: "AI로 흐름 고치기는 래더를 다 만들고 작동을 하고 나서 QA하는 느낌으로 하는 부분 아닌가?" → 돌려 본 뒤에 **설계**를 고치는 길.
# 래더를 직접 고치면([문제 고치기]) 설계에서 다시 만들 때 사라지고, AI가 래더를 통째로 다시 쓰면 틀린다(OUT 중복). 그래서 AI는 설계의 **고칠 곳만**(ops) 내고,
# 앱이 그것을 설계에 입혀 검사한 뒤 규칙으로 래더를 다시 만든다. 큰 설계(단계 30개 + 병렬 줄)를 통째로 다시 쓰게 하지 않으니 답이 짧고 잘리지 않는다.
def split_line(spec: dict, line: int, starts: list[int], names: list[str] | None = None) -> tuple[dict, list[str]]:
    """한 줄(0 = 본 흐름, n = 병렬 줄 n)을 구간으로 나눠 구간마다 따로 도는 순서 회로로 — 연속 투입용.
    (순서 회로는 줄마다 부품 하나만 따라간다 — 줄이 길면 그 줄 앞의 롤러·컨베이어가 첫 부품만 보내고 한 바퀴 내내 서 있다. 사용자: "첫 번째 것만 하고 멈춰 버린다")
    starts = 새 구간이 시작하는 단계 번호(1부터, 오름차순). 새 구간의 시작 지점 = 바로 앞 단계가 기다리던 센서(켜짐), 앞 구간은 부품을 넘기는 그 단계 앞에서
    '다음 구간이 빌 때까지'(다음 구간 단계 = 0) 기다린다. 끝 지점(완료 세기)과 add_done 값은 마지막 구간으로. 새 구간은 병렬 줄 맨 뒤에 붙는다.
    돌려주는 것: (새 설계, 알림 — 이 줄의 단계 레지스터를 비교하던 조건처럼 사람이 다시 봐야 할 것)"""
    import copy
    out = copy.deepcopy(spec)
    lines = out.setdefault("lines", [])
    seq = out if line == 0 else lines[line - 1]
    steps = seq.get("steps") or []
    starts = sorted({int(b) for b in starts})
    if not starts or starts[0] < 2 or starts[-1] > len(steps):
        raise flowgen.SpecError(f"나눌 자리는 2~{len(steps)}단계 사이여야 합니다")
    if len(lines) + len(starts) > flowgen.LINE_MAX:
        raise flowgen.SpecError(f"병렬 줄은 {flowgen.LINE_MAX}개까지입니다")
    cuts = [1] + starts + [len(steps) + 1]
    segs = [steps[cuts[i] - 1:cuts[i + 1] - 1] for i in range(len(cuts) - 1)]
    sens = []
    for b in starts:
        u = steps[b - 2].get("until") or {}
        u = flowgen.main_cond(u) or {}
        if u.get("type") != "on" or not u.get("dev"):
            raise flowgen.SpecError(f"{b}단계 앞({b - 1}단계)이 센서가 켜지기를 기다리지 않습니다 — 그 센서가 다음 구간의 시작 지점이 됩니다")
        sens.append(u["dev"])
    base = len(lines) + 1                                   # 새 구간의 줄 번호(병렬 줄 n → seq_devs(n))
    own = flowgen.seq_devs(line)["step"]
    title = seq.get("name") or ("본 흐름" if line == 0 else f"병렬 줄 {line}")
    new_lines = []
    for i, seg in enumerate(segs):
        seg = copy.deepcopy(seg)
        if i < len(segs) - 1:                               # 넘기는 단계(마지막) 앞에서 다음 구간이 빌 때까지
            nxt = flowgen.seq_devs(base + i)["step"]
            nm = (names[i + 1] if names and i + 1 < len(names) else f"{title} 구간 {i + 2}")
            seg.insert(len(seg) - 1, {"name": f"다음 구간({nm})이 빌 때까지 기다리기", "outs": [], "sets": [],
                                      "until": {"type": "cmp", "dev": nxt, "op": "<", "value": 1}})
        if i == 0:
            seq["steps"] = seg
            continue
        nm = names[i] if names and i < len(names) else f"{title} 구간 {i + 1}"
        new_lines.append({"name": nm[:60], "start": sens[i - 1], "end": "", "repeat": True, "steps": seg})
    if new_lines:
        new_lines[-1]["end"] = seq.get("end") or ""
        seq["end"] = ""
    lines += new_lines
    notes = []
    import json as _j
    for q, sq in enumerate([out] + lines):
        for k, st in enumerate(sq.get("steps") or [], 1):
            if own in _j.dumps(st.get("until") or {}):
                notes.append(f"{'본 흐름' if q == 0 else sq.get('name')} {k}단계 '{st.get('name')}'이 {own}(나누기 전 단계 번호)를 비교합니다 — 다시 맞출 것")
    return out, notes


def prune_missing(spec: dict, scene: dict) -> tuple[dict, list[str]]:
    """설계에서 **이 장면에 없는 장치**만 걷어 낸다 — 나머지(단계·시간·분류·잠금·칸 표)는 그대로 → (새 설계, 걷어 낸 것의 글).
    장면만 바꿨거나(다른 곳에서 설비를 뺀 장면) 설비를 뺀 뒤, 설계 전체가 "설비 'YA0'는 이 장면에 없습니다"로 못 읽히는 일을 막는다.
    출력 목록(늘 켬 · 연속 · 시작 · 대기 · 단계 · 분류 · 규칙)에서는 빼고, 조건(넘어가는 때 · 시작 조건 · 규칙)이 그 장치만 보면: 넘어가는 때 = 1초, 시작 = 결코 안 맞음(그 줄은 쉰다), 규칙 = 뺌.
    X·Y 말고 다른 것이 걸리면 검사 오류에 나온 장치 이름으로 더 걷어 낸다(30번까지)."""
    import copy
    import routines
    new, did = copy.deepcopy(spec), []
    dv = flowgen.devices(scene)
    ok_out, ok_in = {str(d).upper() for d in dv["outputs"]}, {str(d).upper() for d in dv["inputs"]}
    ok_reg = {str(d).upper() for d in dv["input_registers"]} | {str(d).upper() for d in dv["holding_registers"]}
    extra = set()                                              # 검사 오류로 알게 된 없는 장치

    def gone(d) -> bool:
        d = str(d or "").upper().split(".")[0]
        if not d:
            return False
        if d in extra:
            return True
        if re.fullmatch(r"X[0-9A-F]+", d):
            return d not in ok_in
        if re.fullmatch(r"Y[0-9A-F]+", d):
            return d not in ok_out
        return False

    def outs(lst, where):
        if not isinstance(lst, list):
            return lst
        bad = [d for d in lst if gone(d)]
        for d in bad:
            did.append(f"{where}: {d}")
        return [d for d in lst if not gone(d)]

    def cond(c):
        """조건에서 없는 장치를 보는 가지를 뺀다 → 남은 조건(None = 다 빠짐)"""
        if not isinstance(c, dict):
            return c
        if c.get("type") in ("all", "any"):
            kept = [x for x in (cond(y) for y in c.get("conds") or []) if x is not None]
            return None if not kept else kept[0] if len(kept) == 1 else {**c, "conds": kept}
        return None if (gone(c.get("dev")) or gone(c.get("ref"))) else c

    def sweep():
        for key in ("always_on", "cont_outs", "hold_sets"):
            if key in new:
                new[key] = outs(new[key], {"always_on": "늘 켜 둘 설비", "cont_outs": "연속 투입 때 늘 돌릴 것", "hold_sets": "값을 지키는 출력"}[key])
        rules = []
        for r in new.get("rules") or []:
            if not isinstance(r, dict):
                continue
            o, w = outs(r.get("outs"), "늘 보는 규칙"), cond(r.get("when"))
            if o and w is not None:
                rules.append({**r, "outs": o, "when": w})
            elif o:
                did.append("늘 보는 규칙(조건의 센서가 없음): " + ", ".join(map(str, o)))
        if "rules" in new:
            new["rules"] = rules
        for qi, q in enumerate([new] + [ln for ln in new.get("lines") or [] if isinstance(ln, dict)]):
            nm = "본 흐름" if qi == 0 else str(q.get("name") or f"병렬 줄 {qi}")
            for key in ("start_outs", "idle_outs"):
                if key in q:
                    q[key] = outs(q[key], f"'{nm}' 대기 출력")
            for key in ("start", "end", "start_btn", "stop_btn"):
                if q.get(key) and gone(q[key]):
                    did.append(f"'{nm}' {key}: {q[key]}")
                    q[key] = ""
                    if key == "start" and qi and not q.get("start_when"):
                        q["start_when"] = dict(routines.NEVER)      # 시작 센서가 없어진 줄은 쉰다(사용자·AI가 다시 정할 때까지)
            if qi and q.get("start_when") is not None:
                w = cond(q["start_when"])
                if w is None:
                    did.append(f"'{nm}' 시작 조건의 센서가 없음 — 이 줄은 쉽니다")
                    w = dict(routines.NEVER)
                q["start_when"] = w
            for k, st in enumerate(q.get("steps") or [], 1):
                if not isinstance(st, dict):
                    continue
                st["outs"] = outs(st.get("outs"), f"'{nm}' {k}단계")
                if isinstance(st.get("sets"), list):
                    st["sets"] = [x for x in st["sets"] if not (isinstance(x, dict) and gone(x.get("dev")))]
                if isinstance(st.get("sort"), list):
                    st["sort"] = [{**x, "outs": outs(x.get("outs"), f"'{nm}' {k}단계 분류")} for x in st["sort"] if isinstance(x, dict) and cond(x.get("when")) is not None]
                u = cond(st.get("until"))
                if u is None and st.get("until"):
                    did.append(f"'{nm}' {k}단계가 기다리던 센서가 없음 → 1초로")
                    u = {"type": "time", "sec": 1.0}
                st["until"] = u
    sweep()
    for _ in range(30):
        try:
            flowgen.normalize(new, scene)
            break
        except ValueError as e:
            names = [m.upper() for m in re.findall(r"'([A-Za-z]{1,3}[0-9A-Fa-f]{1,5})'", str(e)) if m.upper() not in extra]
            if not names:
                break
            extra.update(names)
            sweep()
    return (new, did) if did else (spec, [])

def apply_ops(spec: dict, ops) -> dict:
    """고침 목록을 설계에 차례로 입힌 새 설계 → 잘못된 고침이면 flowgen.SpecError.
    op: set(path, value) · insert(path = 목록, index, value) · append(path = 목록, value) · remove(path = 목록의 한 칸).  path = "steps.3.until" · "lines.0.steps.2.outs" · "always_on" …(번호는 0부터)"""
    import copy
    out = copy.deepcopy(spec)
    if not isinstance(ops, list):
        raise flowgen.SpecError("고칠 곳(ops)이 목록이 아닙니다")

    def walk(path):
        keys = [int(k) if k.lstrip("-").isdigit() else k for k in str(path or "").split(".") if k != ""]
        if not keys:
            raise flowgen.SpecError("고칠 자리(path)가 비었습니다")
        cur = out
        for k in keys[:-1]:
            try:
                cur = cur[k]
            except (KeyError, IndexError, TypeError):
                raise flowgen.SpecError(f"설계에 '{path}' 자리가 없습니다") from None
        return cur, keys[-1]

    for n, op in enumerate(ops[:60], 1):
        if not isinstance(op, dict):
            raise flowgen.SpecError(f"고침 {n}: 모양이 틀렸습니다")
        kind, path = str(op.get("op") or ""), op.get("path")
        try:
            if kind == "set":
                box, key = walk(path)
                if isinstance(box, list) and not (isinstance(key, int) and -len(box) <= key < len(box)):
                    raise IndexError
                box[key] = op.get("value")
            elif kind == "remove":
                box, key = walk(path)
                del box[key]
            elif kind in ("insert", "append"):
                box, key = walk(path)
                lst = box[key] if not isinstance(box, list) or isinstance(key, int) else None
                if not isinstance(lst, list):
                    raise TypeError
                if kind == "append":
                    lst.append(op.get("value"))
                else:
                    lst.insert(max(0, min(len(lst), int(op.get("index", len(lst))))), op.get("value"))
            else:
                raise flowgen.SpecError(f"고침 {n}: 모르는 종류 '{kind}' (set · insert · append · remove)")
        except flowgen.SpecError:
            raise
        except (KeyError, IndexError, TypeError, ValueError):
            raise flowgen.SpecError(f"고침 {n}({kind} {path}): 설계의 그 자리에 할 수 없는 고침입니다") from None
    return out


def _fill(sp: dict) -> dict:
    for q in [sp] + [ln for ln in (sp.get("lines") or []) if isinstance(ln, dict)]:
        for st in q.get("steps") or []:
            if isinstance(st, dict):
                st.setdefault("outs", []), st.setdefault("sets", []), st.setdefault("sort", [])
    sp.setdefault("rules", []), sp.setdefault("lines", []), sp.setdefault("always_on", [])
    for q in [sp] + [ln for ln in sp["lines"] if isinstance(ln, dict)]:
        q.setdefault("start_outs", [])
    return sp


def fix_design(llm, scene: dict, layout: dict, spec: dict, problem: str, observed: str = "", images=None, settings: str = "", stalled: str = "") -> dict:
    """돌려 본 뒤: 사용자가 본 문제 + 그때의 기록(observed)으로 설계를 고친다 → {spec(고친 설계), ops, cause, summary, cannot, asked_again, vision}.
    AI는 고칠 곳만 낸다(ops). 입힌 설계가 검사(flowgen.normalize)에 걸리면 그 오류를 주고 한 번 되묻는다. 고칠 것이 없으면 ops는 빈 목록."""
    import prompts
    import scenegen
    if not str(problem or "").strip():
        raise ValueError("어떤 문제가 있는지 적어 주세요")
    shown = {k: v for k, v in spec.items() if k not in ("ui", "note")}
    import fioparts
    user = "\n\n".join(x for x in [scenegen.brief(scene), layout_brief(layout), fioparts.notes(layout), "[지금 공정 설계(JSON) — path의 번호는 이 JSON의 자리(0부터)]\n" + json.dumps(shown, ensure_ascii=False, indent=1),
                                     settings, ("[돌려 본 기록]\n" + observed) if observed else "",
                                     ("[지금 멈춘 줄 — 부품이 여기서 서 있다. 이것이 풀려야 끝난다]\n" + stalled) if stalled else "",
                                     __import__("flowrules").check(spec, layout)["text"],          # 끊김 점검 — 공정·병목 말고 이유 없이 서는 곳
                                     __import__("flowrules").roles_text(layout),                   # 설비의 목적대로 흐름 잇기
                                     "[사용자가 본 문제 — 사용자가 눈으로 본 것은 사실이다]\n" + str(problem).strip()[:9000]] if x)

    r = _ask_ops(llm, prompts.DESIGN_FIX_SYSTEM, user, spec, scene, images)
    # 줄이 멈춰 있는데 "고칠 것 없음"으로 끝냈다(사용자: "아이템이 흐름도대로 끝까지 가지 않으면 '난 할 일 다 했다'는 식의 액션은 취하지 않도록") → 한 번 더, 멈춘 곳을 풀게
    if stalled and not r["ops"] and not r.get("scene"):
        again = (user + "\n\n[앞선 답은 받아들이지 않았다]\n앞선 답은 고침 없이 끝났다: " + (r["cause"] or "")[:600]
                 + "\n그러나 공장은 아직 멈춰 있다:\n" + stalled
                 + "\n사용자가 가리킨 곳이 정상이라면, 위에 적힌 멈춘 줄을 실제로 막고 있는 곳(다른 단계·구역·병렬 줄)을 찾아 그곳을 고쳐라. "
                   "ops(또는 scene)는 비어 있으면 안 된다 — 근거가 모자라면 그 단계의 until을 넉넉한 시간으로 바꿔서라도 흐름이 이어지게 하라.")
        try:
            r2 = _ask_ops(llm, prompts.DESIGN_FIX_SYSTEM, again, spec, scene, None)
            if r2["ops"] or r2.get("scene"):
                r = {**r2, "asked_again": True, "vision": r.get("vision", "")}
        except Exception:  # noqa: BLE001 — 되묻기가 안 돼도 첫 답은 보여 준다
            pass
    return r


def _ask_ops(llm, system: str, user: str, spec: dict, scene: dict, images=None, timeout: int = 900) -> dict:
    """AI에게 고침 목록을 묻고 설계에 입힌다 → {spec, ops, cause, summary, cannot, asked_again, vision}. 입힌 설계가 검사에 걸리면 그 오류를 주고 한 번 되묻는다."""
    import prompts

    def take(raw):
        if not isinstance(raw, dict):
            raise flowgen.SpecError("AI가 답을 내지 않았습니다")
        ops = raw.get("ops") or []
        new = _fill(apply_ops(spec, ops))
        flowgen.normalize(new, scene)                                         # 장면에 없는 장치·빠진 값이면 SpecError
        return {"spec": new, "ops": ops[:60], "cause": str(raw.get("cause") or "")[:1500], "summary": str(raw.get("summary") or "")[:2000], "cannot": str(raw.get("cannot") or "")[:3000],
                "questions": _questions(raw.get("questions"), scene), "scene": raw.get("scene") if isinstance(raw.get("scene"), list) else []}

    vision = ""
    # 설비를 최대한 쓰게 한 뒤로 답이 길어졌다(큰 장면에서 구독 CLI가 4분을 넘겨 "응답 시간이 초과됐습니다" — 사용자 화면) → 15분까지 기다린다
    kw = {"max_tokens": 12000, "temperature": 0.2, "timeout": timeout}
    try:
        raw = llm.chat_json(system, user + (prompts.SHOT_NOTE if images else ""), images=images, **kw) if images else llm.chat_json(system, user, **kw)
        vision = (getattr(llm, "vision_error", "") or "") if images else ""
    except TypeError:                                                         # 그림을 못 받는 연결
        raw, vision = llm.chat_json(system, user, **kw), "이 AI 연결은 화면 그림을 받지 않아 글만 보냈습니다"
    try:
        return {**take(raw), "asked_again": False, "vision": vision}
    except flowgen.SpecError as e:
        hist = [{"role": "user", "content": user}, {"role": "assistant", "content": json.dumps(raw, ensure_ascii=False)[:20000]}]
        again = f"그 고침은 설계에 입힐 수 없거나 검사에 걸렸습니다: {e}\n이 장면에 있는 장치만 쓰고, path는 위 JSON의 자리 그대로, 같은 JSON 모양으로 다시 내 주세요."
        return {**take(llm.chat_json(system, again, max_tokens=12000, temperature=0.1, timeout=timeout, history=hist)), "asked_again": True, "vision": vision}


def _questions(qs, scene: dict | None = None) -> list[dict]:
    """AI가 사용자에게 묻는 것(답 하나로 그 설비를 채울 수 있는 것) → [{q, kind number|choice|text, choices, default, hint, devs, areas}] 많아야 8개.
    devs·areas = 그 질문이 말하는 장치·구역(화면이 배치도에서 짚어 준다): AI가 적은 devs + 질문·힌트 글에 나오는 장치 이름(Y43, D3)과 구역 이름('QC 2', 'WH Table') — **이 장면에 있는 것만**."""
    known, groups = {}, set()
    for rows in ((scene or {}).get("tags") or {}).values():
        for t in rows:
            if t.get("device"):
                known[str(t["device"]).upper()] = t["device"]
            if " | " in str(t.get("name") or ""):
                groups.add(t["name"].split(" | ")[0].strip())
    out = []
    for x in qs if isinstance(qs, list) else []:
        if not isinstance(x, dict) or not str(x.get("q") or "").strip():
            continue
        kind = x.get("kind") if x.get("kind") in ("number", "choice", "text") else "text"
        choices = [str(c)[:80] for c in (x.get("choices") or []) if str(c).strip()][:6] if kind == "choice" else []
        if kind == "choice" and len(choices) < 2:
            kind, choices = "text", []
        q, hint = str(x["q"]).strip()[:240], str(x.get("hint") or "")[:240]
        text = q + " \n " + hint
        devs = []
        for d in [str(d) for d in (x.get("devs") if isinstance(x.get("devs"), list) else [])] + re.findall(r"(?<![A-Za-z0-9])[XYDxyd][0-9A-Fa-f]{1,4}(?![A-Za-z0-9])", text):
            d = known.get(d.strip().upper())
            if d and d not in devs:
                devs.append(d)
        areas, rest = [], text
        for g in sorted((g for g in groups if g), key=len, reverse=True):     # 긴 이름부터('QC 2'가 'QC'보다 먼저) — 찾은 자리는 지워 짧은 이름이 또 걸리지 않게
            m = re.search(r"(?<![A-Za-z0-9])" + re.escape(g) + r"(?![A-Za-z0-9])", rest)
            if m:
                areas.append((text.find(g), g))
                rest = re.sub(r"(?<![A-Za-z0-9])" + re.escape(g) + r"(?![A-Za-z0-9])", lambda mm: " " * len(mm.group()), rest)
        out.append({"q": q, "kind": kind, "choices": choices, "default": "" if x.get("default") is None else str(x["default"])[:80], "hint": hint,
                    "devs": devs[:12], "areas": [g for _, g in sorted(areas)][:8]})
    return out[:8]


def handlers_text(hs: list[dict], layout: dict) -> str:
    """AI에게 줄 '옮기는 설비' 글: 종류 · 이름 · 어느 줄의 어디 곁 · 액추에이터 · 그 설비의 센서"""
    rows = []
    for h in hs or []:
        ins = [f"{t['device']}={t['name'].split(' | ')[-1]}" for t in layout["parts"][h["part"]]["tags"] if t["table"] in ("inputs", "input_registers") and t.get("device")]
        rows.append(f"  {h['label']} {h['name']} ({h['line']} 곁) — 액추에이터 " + (", ".join(f"{d['device']}={d['name'].split(' | ')[-1]}" for d in h["devices"]) or "없음") + (" · 센서 " + ", ".join(ins) if ins else ""))
    return "[흐름 곁의 옮기는 설비 — 지금 설계에는 대부분 빠져 있다]\n" + "\n".join(rows) if rows else ""


def fill_rounds(spec: dict) -> list[tuple[str, str]]:
    """큰 설계를 AI에게 한 번에 맡기면 답이 길어 시간 안에 못 온다(사용자: Twin-Cell에서 "Claude Code 응답 시간이 초과됐습니다" → "레더를 성공하게 만들어야지") →
    **줄마다 한 차례씩** 나눠 묻는다: [(차례 이름, 그 차례의 범위 글)]. 작은 설계(병렬 줄이 없고 단계 25개 이하)는 한 차례(범위 글 없음)."""
    lines = [ln for ln in spec.get("lines") or [] if isinstance(ln, dict)]
    if not lines and len(spec.get("steps") or []) <= 25:
        return [("전체", "")]
    common = ("\n이 범위에 필요한 rules·always_on은 더해도 된다. 다른 범위의 단계는 건드리지 말 것(뒤 차례에서 따로 한다). "
              "답은 짧게: ops는 이 범위 것만, summary는 이 범위에서 한 일만 설비마다 한 줄, questions는 이 범위에서 정한 것만 많아야 4개.")
    out = [("본 흐름", "이번 차례에는 **본 흐름(맨 위의 steps)** 과 그 줄 곁의 설비(가공기·멈춤·클램프·푸셔·분류기·집게·턴테이블)만 채운다. lines.* 는 고치지 않는다." + common)]
    for n, ln in enumerate(lines):
        out.append((str(ln.get("name") or f"병렬 줄 {n + 1}")[:40],
                    f"이번 차례에는 **병렬 줄 lines.{n} ({ln.get('name') or ''})** 의 단계와 그 줄 곁의 설비만 채운다. 맨 위의 steps와 다른 lines는 고치지 않는다." + common))
    out.append(("나머지 설비", "이번 차례에는 **아직 어느 줄도 쓰지 않는 설비**만 본다: 옆으로 갈라지는 줄(분기 — 조립용 부품 줄 같은 것)을 새 병렬 줄(lines 끝에 append)로 만들기, "
                           "리젝트·보조 컨베이어, 표시등, 창고·출하 쪽. 이미 있는 줄의 단계는 그 설비를 쓰는 데 꼭 필요할 때만 고친다. 앞 차례에서 이미 넣은 것은 그대로 둔다." + common))
    return out


def fill_design(llm, scene: dict, layout: dict, spec: dict, request: str = "", hs: list | None = None, progress=None, verify=None) -> dict:
    """[AI로 래더 만들기]: 앱이 잡은 설계(컨베이어를 센서 순서로 켜는 것뿐)에 **빠진 동작을 AI가 채운다** — 가공기 시작·집게·분류기·푸셔·멈춤, 그리고 사용자가 적은 추가 설명.
    AI는 래더를 쓰지 않고 설계의 고칠 곳(ops)만 낸다 → 앱이 입혀 검사 → 래더는 규칙으로(부르는 쪽: scenegen.generate).
    큰 설계는 `fill_rounds`의 차례대로: 차례마다 그때까지 채운 설계를 주고, 답을 입혀 `verify(설계)`(걸린 것 목록 — 래더로 만들어 검사)까지 통과한 것만 받아들인다.
    한 차례가 실패(시간 초과·검사에 걸림)해도 그 차례만 버리고 계속한다 — 모두 실패했을 때만 오류. progress(글) = 지금 몇 번째 차례인지.
    → {spec, ops, summary, cannot, questions, asked_again, failed[차례: 이유], rounds}"""
    import prompts
    import scenegen
    from llm import LLMError
    rounds = fill_rounds(spec)
    import fioparts
    head = [scenegen.brief(scene), layout_brief(layout), handlers_text(hs or [], layout), fioparts.notes(layout)]   # 설비가 실제로 움직이는 방식(설명서)
    try:                                                      # 아이템의 층(아래·가운데·위) — 조립은 층을 구분해 맞추는 것을 기본으로
        import timing
        from gxw_ladder import factoryio
        lt = timing.layers(factoryio.read_settings(scene["path"]), layout) if scene.get("path") else ""
        if lt:
            head.append(lt)
        import combos
        stx = combos.sets_text(layout)                        # 설비 세트(푸셔 ↔ 센서 ↔ 받는 쪽 …) — 분류 기준을 임의로라도 정해 모든 아이템이 목적지에 닿게
        if stx:
            head.append(stx)
        import flowrules
        ct = flowrules.check(spec, layout)["text"]            # 끊김 점검 — 공장은 끊임없이 돈다(공정·병목 말고는 서지 않는다)
        if ct:
            head.append(ct)
        rt = flowrules.roles_text(layout)                     # 설비의 목적 — 집게·클램프·위치 결정기가 하는 일대로 흐름을 잇는다
        if rt:
            head.append(rt)
    except Exception:  # noqa: BLE001
        pass
    want = "[사용자가 바라는 것]\n" + (str(request).strip()[:3000] or "따로 없음 — 이 공장이 시작에서 끝까지 돌아가도록 빠진 동작을 채워 줄 것")
    cur, ops, summary, cannot, questions, failed, asked = spec, [], [], [], [], [], False
    for n, (title, scope) in enumerate(rounds):
        if progress:
            progress(f"{n + 1}/{len(rounds)} 차례 · {title}" + (f" (앞에서 {len(ops)}군데 채움)" if ops else ""))
        shown = {k: v for k, v in cur.items() if k not in ("ui", "note")}
        user = "\n\n".join(x for x in head + ["[지금 공정 설계(JSON) — path의 번호는 이 JSON의 자리(0부터)]\n" + json.dumps(shown, ensure_ascii=False, indent=1), want,
                                               ("[이번 차례의 범위]\n" + scope) if scope else ""] if x)
        try:
            r = _ask_ops(llm, prompts.DESIGN_FILL_SYSTEM, user, cur, scene, timeout=900 if len(rounds) == 1 else 480)
            bad = verify(r["spec"]) if verify and r["ops"] else []
            if bad:
                raise ValueError("채운 설계로 만든 래더가 검사에 걸렸습니다: " + " / ".join(bad[:3]))
        except (ValueError, LLMError) as e:                   # SpecError도 ValueError
            failed.append(f"{title}: {e}")
            continue
        cur, asked = r["spec"], asked or r["asked_again"]
        ops += r["ops"]
        summary += [r["summary"].strip()] if r["summary"].strip() else []
        cannot += [r["cannot"].strip()] if r["cannot"].strip() else []
        questions += [q for q in r.get("questions") or [] if q["q"] not in {x["q"] for x in questions}]
    if len(failed) == len(rounds):
        raise ValueError(" / ".join(failed)[:1500])
    return {"spec": cur, "ops": ops, "cause": "", "summary": "\n".join(summary), "cannot": "\n".join(cannot), "questions": questions[:12], "asked_again": asked, "vision": "",
            "failed": failed, "rounds": len(rounds)}


# ---------------------------------------------------------------- 구조가 바뀌면 흐름을 처음부터 다시
# 사용자: "구조를 조금 바꾸니까 흐름도가 완전히 망가졌다 — QA에서 구조를 바꾸면 다시 흐름도를 AI가 짜도록"
def rebuild(scene: dict, layout: dict, old: dict | None = None, ts: float = 1.0) -> tuple[dict, list[str]]:
    """바뀐 배치에서 흐름을 처음부터: suggest(앱이 잡은 흐름 + 설비 표준 — 조립·옮겨 싣기·창고·가공기·분류·RFID·턴테이블·벨트) →
    예전 설계에서 아직 장면에 있는 것만 물려받는다(시작/정지 단추 · 시작 버튼 없이 운전 · 화면 설정(ui — 흐름 고친 차례는 빼고)).
    → (새 설계, 한 일). 예전 단계·줄은 버린다 — 구조가 바뀌면 예전 순서는 맞지 않는다(필요한 것은 AI가 다시 다듬는다)."""
    old = old or {}
    r = suggest(scene, layout, None, ts)
    if not r.get("ok"):
        raise ValueError(r.get("error") or "바뀐 배치에서 흐름을 잡지 못했습니다")
    new = r["spec"]
    dv = flowgen.devices(scene)
    for k in ("start_btn", "stop_btn"):
        if str(old.get(k) or "").upper() in dv["inputs"]:
            new[k] = str(old[k]).upper()
            new["auto_start"] = False if k == "start_btn" else new.get("auto_start")
    if "stop_nc" in old:
        new["stop_nc"] = bool(old["stop_nc"])
    ui = {k: v for k, v in (old.get("ui") or {}).items() if k not in ("flows", "sorts", "routines", "templates")}
    if ui:
        new["ui"] = ui
    lines = [ln.get("name") for ln in new.get("lines") or []]
    did = [f"바뀐 배치에서 흐름을 다시 잡음 — 본 흐름 {len(new.get('steps') or [])}단계 · 병렬 줄 {len(lines)}개"
           + (f"({', '.join(n for n in lines[:8] if n)}{' …' if len(lines) > 8 else ''})" if lines else "")]
    return new, did
