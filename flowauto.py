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


def trace(layout: dict, emitter: dict) -> dict:
    """Emitter에서 흐름을 따라간다 → {parts[설비 번호 순서], end(Remover 번호 또는 None), stop(멈춘 이유)}"""
    parts = layout["parts"]
    nodes = [p for p in parts if _is_conv(p) or p["prefab"] in PASS]
    removers = [p for p in parts if p["prefab"] == "Remover"]
    start = min((p for p in nodes if _is_conv(p)), key=lambda p: _seg_dist((emitter["x"], emitter["z"]), p), default=None)
    if not start or _seg_dist((emitter["x"], emitter["z"]), start) > 2.0:
        return {"parts": [], "end": None, "stop": "Emitter 근처에 컨베이어가 없습니다"}
    route, seen = [start], {start["i"]}
    d = (start["fx"], start["fz"]) if start.get("len") else (emitter["fx"], emitter["fz"])
    while len(route) < 80:
        cur = route[-1]
        e = _ends(cur)
        out = e[1] if e else (cur["x"], cur["z"])
        if e:
            d = (cur["fx"], cur["fz"])
        reach = 1.7 if e else PASS.get(cur["prefab"], 2.2)
        end = next((r for r in removers if math.hypot(r["x"] - out[0], r["z"] - out[1]) < 1.6), None)
        if end:
            return {"parts": [p["i"] for p in route], "end": end["i"], "stop": "Remover에 닿았습니다"}
        best, score = None, 1e9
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
            s = dist + 0.8 * turn + (0.0 if ce else 0.15)
            if s < score:
                best, score = c, s
        if not best:
            return {"parts": [p["i"] for p in route], "end": None, "stop": "더 이어지는 컨베이어를 찾지 못했습니다"}
        route.append(best)
        seen.add(best["i"])
    return {"parts": [p["i"] for p in route], "end": None, "stop": "경로가 너무 깁니다"}


def _sensors(layout: dict, route: list[int]) -> list[dict]:
    """경로 위의 센서를 지나가는 순서로 → [{part, dev, name, at(경로에서 몇 번째 설비), t}]"""
    parts = layout["parts"]
    out = []
    for p in parts:
        if _is_conv(p) or p["prefab"] in PASS or p["prefab"] in ("Emitter", "Remover"):
            continue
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


def suggest(scene: dict, layout: dict, emitter: int | None = None) -> dict:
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
    steps = []
    if len(sens) >= 2:
        first = sens[0]
        always += [run[k]["device"] for k in range(first["at"] + 1) if run[k] and run[k]["device"] not in always]
        for a, b in zip(sens, sens[1:]):
            outs = []
            for k in range(a["at"], b["at"] + 1):
                if run[k] and run[k]["device"] not in outs and run[k]["device"] not in always:
                    outs.append(run[k]["device"])
            if not outs and not steps:
                first = b                                                     # 켤 것이 없는 첫 구간: 시작 지점을 다음 센서로 옮긴다
                continue
            if not outs and steps:
                steps[-1]["until"] = {"type": "on", "dev": b["dev"]}          # 켤 것이 없는 구간은 앞 단계에 붙인다
                steps[-1]["name"] = steps[-1]["name"].split(" → ")[0] + " → " + b["name"].split(" | ")[0]
                continue
            steps.append({"name": f"{a['name'].split(' | ')[0]} → {b['name'].split(' | ')[0]}"[:40], "outs": outs, "sets": [], "sort": [], "until": {"type": "on", "dev": b["dev"]}})
        steps = steps[:STEP_MAX]
        start_dev, end_dev = first["dev"], steps[-1]["until"]["dev"] if steps else sens[-1]["dev"]
    else:
        outs = [run[k]["device"] for k in run if run[k] and run[k]["device"] not in always]
        steps = [{"name": "이송", "outs": outs, "sets": [], "sort": [], "until": {"type": "time", "sec": 10}}]
        start_dev, end_dev = (sens[0]["dev"] if sens else ""), ""
    used = set(always) | {d for s in steps for d in s["outs"]}
    loose = [{"part": i, "prefab": parts[i]["prefab"], "devices": [t["device"] for t in parts[i]["tags"] if t["table"] == "outputs" and t.get("device") and t["device"] not in used]}
             for i in tr["parts"]]
    loose = [x for x in loose if x["devices"]]
    sb, pb = _one_button(scene, "StartPushButton"), _one_button(scene, "StopPushButton")
    path_names = " → ".join((run[k]["name"].split(" | ")[0] if run[k] else parts[i]["prefab"]) for k, i in enumerate(tr["parts"]))
    why = [f"시작: {names.get(always[0], 'Emitter') if always else 'Emitter'} — Emitter가 있는 쪽을 시작으로 잡았습니다.",
           f"흐름({len(tr['parts'])}개 설비): {path_names}",
           f"끝: {tr['stop']}" + (f" ({parts[tr['end']]['tags'][0]['name']})" if tr["end"] is not None and parts[tr["end"]]["tags"] else ""),
           f"경로 위의 센서 {len(sens)}개를 지나가는 순서로 단계 {len(steps)}개로 나눴습니다." if len(sens) >= 2 else "경로 위에 센서가 부족해 한 단계(10초)로 두었습니다 — 넘어가는 조건을 고치세요."]
    if loose:
        why.append("자동으로 정하지 못한 설비(분류 방향·가공 시작·되돌리기 등): " + ", ".join(f"{d} {names.get(d, '')}".strip() for x in loose for d in x["devices"]))
    if len(starts) > 1:
        why.append(f"이 장면에는 Emitter가 {len(starts)}개 있습니다 — 가장 길게 이어지는 쪽을 골랐고, [시작점]에서 바꿀 수 있습니다.")
    note = "앱이 배치에서 자동으로 잡은 흐름:\n" + "\n".join("- " + w for w in why)
    spec = {"start_btn": sb, "stop_btn": pb, "stop_nc": True, "auto_start": not sb, "start": start_dev, "end": end_dev, "repeat": True,
            "always_on": always, "steps": steps, "note": note}
    return {"ok": True, "spec": spec, "route": {"parts": tr["parts"], "sensors": [s["part"] for s in sens], "end": tr["end"], "emitter": em["i"]},
            "starts": starts, "why": why, "loose": loose}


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
    user = "\n\n".join([scenegen.brief(scene), layout_brief(layout, route), "[지금 공정 설계(JSON)]\n" + json.dumps(spec, ensure_ascii=False, indent=1),
                        "[사용자가 고쳐 달라는 것]\n" + str(feedback).strip()[:3000]])

    def take(raw):
        if not isinstance(raw, dict) or not isinstance(raw.get("spec"), dict):
            raise flowgen.SpecError("AI가 설계를 내지 않았습니다")
        s = raw["spec"]
        for st in s.get("steps") or []:
            st.setdefault("outs", []), st.setdefault("sets", []), st.setdefault("sort", [])
        flowgen.normalize(s, scene)                                           # 장면에 없는 장치·빠진 값이면 SpecError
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
