"""타이밍 점검 — 헛도는 설비 찾기 (사용자: "clamper, movingz, pallet 배출 타이밍이 안 맞아서 헛돌거나 멈추는 경우도 AI가 탐지해서 고칠 수 있도록").

줄이 멈추지 않아도 생기는 결함: 집게가 아무것도 없는데 내려가 집는다 · 고정 장치가 부품 없이 닫힌다 · 멈춤 날·푸셔·팔레트 내보내기가 부품과 어긋난다.
앱은 아이템을 볼 수 없으므로 **기록(장치가 바뀐 순간)에서** 찾는다 — 옮기는 설비의 출력이 켜진 순간마다:
  · empty      그 앞뒤 몇 초 동안 그 설비와 곁의 센서가 **하나도 바뀌지 않았다** = 다룰 부품이 없었다(헛동작).
                집게(Gripper)는 더 정확히: 집은 뒤 '집힌 것이 있음' 입력이 켜지지 않았다.
  · nofeedback 켰는데 그 출력의 되돌림 신호(같은 묶음의 입력 — Clamped·Moving Z …)가 끝내 바뀌지 않았다.
  · churn      여러 번 되풀이해 움직였는데 그동안 끝까지 간 아이템이 없다(헛돎).
센서의 극성(평소 켜짐/꺼짐)을 몰라도 되게 '바뀌었는가'만 본다. **어림이다** — AI에게 근거로 주고, 고칠지는 AI가 기록 전체를 보고 정한다.
"""
from __future__ import annotations

import math
import re

ACTORS = re.compile(r"PickNPlace|Palletizer|Position|Clamp|Pusher|StopBlade|RollerStop|Sorter|Turntable", re.I)
NEAR = 1.6            # 이 거리(m) 안의 센서를 '곁의 센서'로 본다
WIN = 4.0             # 켜진 순간 앞뒤로 이만큼(초) 안에 센서가 바뀌었는가
KO = {"empty": "헛동작", "nofeedback": "반응 없음", "churn": "헛돎"}


def analyze(events, layout: dict, now: float, span: float = 120.0, done_delta: int | None = None) -> list[dict]:
    """events = [(시각, 장치, 값)] · layout = 설비 배치(태그에 이 프로젝트의 장치 `device`) → 찾은 것 [{dev, name, part, kind, acts, bad, text}]"""
    parts = (layout or {}).get("parts") or []
    ev = [e for e in events if now - span <= e[0] <= now]
    if not ev or not parts:
        return []
    by_dev: dict[str, list] = {}
    for t, d, v in ev:
        by_dev.setdefault(d, []).append((t, v))
    first = min(e[0] for e in ev)
    sensors = [(p, t["device"]) for p in parts if "sensor" in (p.get("prefab") or "").lower() for t in p["tags"] if t.get("table") == "inputs" and t.get("device")]
    out = []
    for p in parts:
        if not ACTORS.search(p.get("prefab") or ""):
            continue
        ins = [t for t in p["tags"] if t.get("table") == "inputs" and t.get("device")]
        near = [d for q, d in sensors if math.hypot(q["x"] - p["x"], q["z"] - p["z"]) <= NEAR + (p.get("len") or 0) / 2]
        for a in [t for t in p["tags"] if t.get("table") == "outputs" and t.get("device")]:
            rises = [t for t, v in by_dev.get(a["device"], []) if v and t - first > 1.0 and now - t > WIN]      # 창의 맨 처음·맨 끝은 앞뒤를 못 본다
            if len(rises) < 2:
                continue
            role = a.get("role") or ""
            fb = [t["device"] for t in ins if role and (t.get("role") or "") == role]          # 이 출력의 되돌림 신호
            others = [t["device"] for t in ins if t["device"] not in fb] + near                 # 부품을 보는 쪽

            def changed(devs, t0, t1, on_only=False):
                return any(t0 <= t <= t1 and (v or not on_only) for d in devs for t, v in by_dev.get(d, []))

            if role == "Gripper" and fb:                      # 집게: 집은 뒤 '집힌 것이 있음'이 켜졌는가
                bad = [t for t in rises if not changed(fb, t - 0.5, t + 3.0, on_only=True)]
                kind, why = "empty", f"집었는데 '{_nm(p, fb[0])}'이 켜지지 않았다(집을 것이 없었다)"
            elif others:
                bad = [t for t in rises if not changed(others, t - WIN, t + WIN)]
                kind, why = "empty", "그 앞뒤로 이 설비와 곁의 센서가 하나도 바뀌지 않았다(다룰 부품이 없었다)"
            else:
                bad = []
                kind, why = "empty", ""
            nofb = [t for t in rises if fb and role != "Gripper" and not changed(fb, t, t + 5.0)]
            name = a.get("name") or a["device"]
            if len(bad) >= 2 and len(bad) * 2 >= len(rises):
                out.append({"dev": a["device"], "name": name, "part": p["i"], "kind": kind, "acts": len(rises), "bad": len(bad),
                            "text": f"{a['device']}({name}) — 최근 {int(span)}초에 {len(rises)}번 켰는데 {len(bad)}번은 {why}"})
            elif len(nofb) >= 2 and len(nofb) * 2 >= len(rises):
                out.append({"dev": a["device"], "name": name, "part": p["i"], "kind": "nofeedback", "acts": len(rises), "bad": len(nofb),
                            "text": f"{a['device']}({name}) — {len(rises)}번 켰는데 {len(nofb)}번은 되돌림 신호 {', '.join(fb)}가 5초 안에 바뀌지 않았다(움직이지 못했거나 잡을 것이 없었다)"})
            elif done_delta == 0 and len(rises) >= 6:
                out.append({"dev": a["device"], "name": name, "part": p["i"], "kind": "churn", "acts": len(rises), "bad": len(rises),
                            "text": f"{a['device']}({name}) — {len(rises)}번이나 되풀이해 움직였는데 그동안 끝까지 간 아이템이 없다(헛돌고 있다)"})
    return sorted(out, key=lambda x: -x["bad"])[:8]


def _nm(part: dict, dev: str) -> str:
    return next((t.get("name") or dev for t in part["tags"] if t.get("device") == dev), dev)


def text(found: list[dict]) -> str:
    if not found:
        return ""
    return ("[타이밍 점검 — 앱이 기록에서 찾은 헛도는 설비(부품과 어긋나게 움직인다)]\n" + "\n".join(f"- ({KO[f['kind']]}) {f['text']}" for f in found)
            + "\n→ 그 설비가 움직이는 조건을 부품이 실제로 와 있을 때로 고칠 것(그 단계의 until을 부품을 보는 센서로, 또는 그 앞에 기다리는 단계를 넣기). 기록에서 그 센서가 언제 켜지는지 확인하고 고칠 것.")


# ---------------------------------------------------------------- 아이템의 층 (bottom / middle / top)
TOP = re.compile(r"lid|뚜껑|포탑|turret|cover|cap\b|상판", re.I)
BOTTOM = re.compile(r"pallet|팔레트|받침|tray|트레이", re.I)
MIDDLE = re.compile(r"base|차체|몸통|body|하판|raw|원자재", re.I)


def missing_bottom(settings: dict | None, layout: dict | None) -> bool:
    """팔레트(아래 층)를 다루는 설비는 있는데 팔레트를 내보내는 Emitter가 없는가"""
    from gxw_ladder import factoryio
    has_line = bool(factoryio.pallet_spot(layout or {}))      # 롤러 컨베이어·엘리베이터 = 팔레트가 타는 줄(이름과 상관없이)
    has_station = has_line or any(BOTTOM.search(t.get("name") or "") for p in (layout or {}).get("parts") or [] if "emitter" not in (p.get("prefab") or "").lower() for t in p["tags"])
    has_emitter = any(it.get("kind") == "emitter" and (BOTTOM.search(it.get("name") or "") or any(b != "None" for b in it.get("bases") or []))
                      for it in (settings or {}).get("items") or [])
    return has_station and not has_emitter


def layers(settings: dict | None, layout: dict | None) -> str:
    """이 장면의 아이템이 어느 층인지(아래·가운데·위)와 층마다의 설비 — Emitter가 내는 부품과 태그 이름에서 어림한다 → AI에게 줄 글('' = 알 수 없음)"""
    rows = {"bottom": [], "middle": [], "top": []}

    def which(s: str):
        return "top" if TOP.search(s) else "bottom" if BOTTOM.search(s) else "middle" if MIDDLE.search(s) else None

    for it in (settings or {}).get("items") or []:
        if it.get("kind") != "emitter":
            continue
        k = which(it.get("name") or "") or which(" ".join((it.get("parts") or []) + [b for b in it.get("bases") or [] if b != "None"]))
        if k:
            rows[k].append(f"{it.get('name')} (내는 것: {', '.join(it.get('parts') or []) or '?'}" + (f", 받침 {', '.join(b for b in it['bases'] if b != 'None')}" if any(b != "None" for b in it.get("bases") or []) else "") + ")")
    station = {"bottom": [], "middle": [], "top": []}
    for p in (layout or {}).get("parts") or []:
        if "emitter" in (p.get("prefab") or "").lower():
            continue
        for t in p["tags"]:
            k = which(t.get("name") or "")
            if k and t.get("device") and len(station[k]) < 14:
                station[k].append(f"{t['device']}({t['name']})")
    if sum(bool(v) for v in rows.values()) + sum(bool(v) for v in station.values()) < 2:
        return ""
    if not rows["bottom"] and not station["bottom"]:          # 팔레트가 없는 장면: 몸통이 아래, 뚜껑이 위
        rows["bottom"], rows["middle"], station["bottom"], station["middle"] = rows["middle"], [], station["middle"], []
    ko = {"bottom": "아래(bottom)", "middle": "가운데(middle)", "top": "위(top)"}
    out = ["[아이템의 층 — 아래·가운데·위를 구분해 맞춘다 (이름에서 어림한 것)]"]
    for k in ("bottom", "middle", "top"):
        if rows[k] or station[k]:
            out.append(f"{ko[k]}: " + ("; ".join(rows[k]) or "**이 층을 내보내는 Emitter가 이 장면에 없다** — 이 층이 필요한 단계는 영영 기다린다(사용자에게 Emitter를 놓아 달라고 알릴 것)")
                       + (f" / 이 층을 다루는 태그: {', '.join(station[k])}" if station[k] else ""))
    try:                                                      # 팔레트 줄을 구조로(롤러·엘리베이터) — 어디서 팔레트가 나와야 하고 어디서 싣는지
        from gxw_ladder import factoryio
        sp = factoryio.pallet_spot(layout or {})
        if sp:
            out.append("팔레트 줄: " + sp["why"] + (" **그런데 팔레트를 내보내는 Emitter가 없다.**" if missing_bottom(settings, layout) else ""))
    except Exception:  # noqa: BLE001
        pass
    out.append("기본 규칙: ① 아래 층이 제자리에 와서 고정된 뒤에만 그 위 층을 올린다(위 층이 먼저 오면 아래 층이 올 때까지 붙잡아 둔다). "
               "② 한 조립에 층마다 정확히 하나씩 — 층을 내는 줄들을 한 번에 하나씩(start_outs) 내보내 수를 맞춘다. "
               "③ 층마다 제 고정 장치·위치 결정기·센서를 쓴다(다른 층의 것을 대신 쓰지 않는다). ④ 올린 뒤 고정을 풀고 나서 내보낸다.")
    return "\n".join(out)
