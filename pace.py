"""투입 속도 맞추기 — 컨베이어 위에서 아이템이 뭉치지 않게 Emitter의 간격을 공정에 맞춘다.

사용자: "cnc 작동시간이나 컨베이어 길이·속도 등을 고려해서 컨베이어 위에 여러 아이템이 뭉쳐 있지 않는 타이밍을 알아서 찾아서 emitter의 배출 주기와 빈도를 알아서 정하게",
"컨베이어 위에서 아이템끼리 뭉치거나 부딪히면 뭔가 잘못됐으니 컨베이어가 이유 없이 멈추지 않는지 확인해서 고치라고".

원리: 줄(구간)마다 부품 하나를 처리하는 '일한 시간'이 있다. 원료가 그 가운데 가장 느린 구간(병목)보다 빨리 나오면, 그 앞 구간들은 '다음 구간이 빌 때까지' 서서 기다리고
그 위에 아이템이 줄지어 쌓인다(컨베이어가 이유 없이 서 있는 것처럼 보인다). → Emitter 간격(장면 초) = 병목의 일한 시간(실제 초) × 배속(Time Scale) × 여유.

두 가지로 구한다:
  `estimate(norm, layout)`  돌려 보기 전의 어림 — 시간 단계는 그 초, 센서 단계는 두 센서 사이 거리 ÷ (컨베이어 속도 × 배속), 모르면 `STEP_GUESS`초. 가공기를 지나는 줄은 가공 시간을 더한다.
  `Meter`                   돌리는 동안 잰 값 — 줄마다 0단계를 떠나 다시 0단계로 올 때까지의 실제 시간에서 '다른 구간을 기다린 시간'(D 레지스터 비교로 기다린 단계)을 뺀 것.
                            기다린 시간의 비율(`gate`)이 크면 그 줄 위에 아이템이 서 있다는 뜻 = 뭉침.
`plan(...)` → {neck, work_s, interval(장면 초), real_s, now(지금 Emitter 간격), need(바꿔야 하는가), why, lines[...], changes[{id, field, value}]}.
컨베이어 속도는 Factory IO 설명서의 값(벨트 0.6 m/s · 롤러 0.45 m/s — 장면 시간 기준)이다.
"""
from __future__ import annotations

import math
import statistics
import time

BELT, ROLLER = 0.6, 0.45            # m/s (장면 시간) — docs.factoryio.com/manual/parts/heavy-load · light-load
STEP_GUESS = 2.0                    # 거리도 시간도 모르는 센서 단계 하나(실제 초)
MACHINING = 6.0                     # 가공기 한 번(장면 초 — 설명서: base 3초 · lid 6초, 넉넉한 쪽)
MARGIN = 1.15
MIN_CYCLES = 2


def _gate(cond: dict | None) -> bool:
    """다른 구간이 비기를 기다리는 조건인가(순서 회로의 단계 레지스터 D200~ 비교)"""
    if not cond:
        return False
    if cond.get("type") in ("all", "any"):
        return any(_gate(c) for c in cond.get("conds") or [])
    d = str(cond.get("dev") or "")
    return cond.get("type") == "cmp" and d[:1] == "D" and d[1:].isdigit() and int(d[1:]) >= 200


def _cond_dev(cond: dict | None) -> str:
    if not cond:
        return ""
    if cond.get("type") in ("on", "off"):
        return str(cond.get("dev") or "")
    if cond.get("type") in ("all", "any"):
        for c in cond.get("conds") or []:
            d = _cond_dev(c)
            if d:
                return d
    return ""


def estimate(norm: dict, layout: dict, ts: float = 1.0) -> list[dict]:
    """줄마다 부품 하나에 걸리는 시간의 어림(실제 초) — 돌려 보기 전에 쓴다"""
    parts = layout.get("parts") or []
    at = {t["device"]: p for p in parts for t in p.get("tags") or [] if t.get("device")}
    ts = max(0.1, float(ts or 1))
    rows = []
    seqs = [("본 흐름", norm)] + [(l.get("name") or f"병렬 줄 {q + 1}", l) for q, l in enumerate(norm.get("lines") or [])]
    for name, sq in seqs:
        steps = sq.get("steps") or []
        if not steps:
            continue
        total, prev, known = 0.0, at.get(sq.get("start") or _cond_dev(sq.get("start_when"))), 0
        for s in steps:
            u = s.get("until") or {}
            if u.get("type") == "time":
                total += float(u.get("sec") or 0)
                known += 1
                continue
            if _gate(u):
                continue
            cur = at.get(_cond_dev(u))
            if prev and cur and prev is not cur:
                d = math.hypot(cur["x"] - prev["x"], cur["z"] - prev["z"])
                roller = any("roller" in (at.get(o, {}).get("prefab") or "").lower() for o in s.get("outs") or [])
                total += max(0.3, d / ((ROLLER if roller else BELT) * ts))
                known += 1
            else:
                total += STEP_GUESS
            prev = cur or prev
        devs = {o for s in steps for o in s.get("outs") or []}
        if any("machining" in (at.get(o, {}).get("prefab") or "").lower() for o in devs):
            total += MACHINING / ts
        rows.append({"line": name, "work_s": round(total, 1), "steps": len(steps), "sure": known >= len(steps) * 0.6})
    return rows


class Meter:
    """돌리는 동안 줄마다 한 바퀴·일한 시간·기다린 시간을 잰다 — `feed(lines)`에 qa_state의 lines를 넣는다"""

    def __init__(self):
        self.t: dict[str, dict] = {}
        self.since = time.time()

    def reset(self):
        self.__init__()

    def feed(self, lines, now: float | None = None):
        now = now or time.time()
        for l in lines or []:
            tr = self.t.setdefault(l["name"], {"k": l["k"], "t0": None, "gate": 0.0, "last": now, "cycles": [], "work": [], "gates": []})
            dt = min(5.0, max(0.0, now - tr["last"]))
            w = l.get("wait") or {}
            if tr["t0"] is not None and _gate({"type": w.get("type"), "dev": w.get("dev")}):
                tr["gate"] += dt
            if tr["k"] == 0 and l["k"] >= 1:
                tr["t0"], tr["gate"] = now, 0.0
            elif tr["k"] >= 1 and l["k"] == 0 and tr["t0"] is not None:
                c = now - tr["t0"]
                tr["cycles"].append(c)
                tr["work"].append(c - tr["gate"])
                tr["gates"].append(tr["gate"])
                for key in ("cycles", "work", "gates"):
                    del tr[key][:-12]
                tr["t0"] = None
            tr["k"], tr["last"] = l["k"], now

    def rows(self) -> list[dict]:
        out = []
        for n, t in self.t.items():
            cyc = statistics.median(t["cycles"]) if t["cycles"] else None
            out.append({"line": n, "cycles": len(t["cycles"]), "cycle_s": round(cyc, 1) if cyc else None,
                        "work_s": round(statistics.median(t["work"]), 1) if t["work"] else None,
                        "gate_s": round(statistics.median(t["gates"]), 1) if t["gates"] else None,
                        "gate": round(statistics.median(t["gates"]) / cyc, 2) if cyc else None})
        return out


def raw_emitters(settings: dict) -> list[dict]:
    """원료를 내는 Emitter(부품이 있고 개수 제한이 없는 것) — 빈 팔레트만 내는 것은 뺀다(그것은 공정이 필요할 때 켠다)"""
    out = []
    for it in settings.get("items") or []:
        if it.get("kind") != "emitter" or it.get("locked"):        # 사용자가 간격을 직접 정한 Emitter는 건드리지 않는다(matflow.mark_locked)
            continue
        parts = [p for p in it.get("parts") or [] if p and p != "None"]
        if parts and str((it.get("values") or {}).get("UpTo", "0")) == "0":
            out.append(it)
    return out


def _f(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def plan(measured: list[dict], est: list[dict], settings: dict, ts: float, margin: float = MARGIN) -> dict:
    """잰 값(없으면 어림)으로 원료 Emitter의 간격을 정한다"""
    ts = max(0.1, float(ts or 1))
    sure = [r for r in measured or [] if r.get("work_s") and r["cycles"] >= MIN_CYCLES]
    src = "measured" if sure else "estimate"
    pick = sure or [r for r in est or [] if r.get("work_s")]
    ems = raw_emitters(settings)
    out = {"ok": True, "source": src, "time_scale": ts, "lines": measured or [], "estimate": est or [],
           "emitters": [{"id": e["id"], "name": e.get("name"), "min": _f(e["values"].get("MinTimeToEmit")), "max": _f(e["values"].get("MaxTimeToEmit"))} for e in ems],
           "need": False, "changes": []}
    if not pick or not ems:
        out["why"] = "원료를 내는 Emitter가 없습니다" if not ems else "아직 한 바퀴를 다 돈 구간이 없습니다 — 공장을 돌리면 잽니다"
        return out
    neck = max(pick, key=lambda r: r["work_s"])
    interval = int(math.ceil(neck["work_s"] * ts * margin))
    now = min(e["min"] for e in out["emitters"])
    jam = [r["line"] for r in sure if (r.get("gate") or 0) >= 0.25]          # 한 바퀴의 1/4 넘게 다음 구간을 기다린 줄 = 그 위에 아이템이 서 있다
    out.update({"neck": neck["line"], "work_s": neck["work_s"], "interval": interval, "real_s": round(interval / ts, 1), "now": now, "now_real_s": round(now / ts, 1), "jam": jam})
    fast = now < interval * 0.9
    slow = src == "measured" and now > interval * 1.6 and not jam
    out["need"] = fast or slow
    if fast:
        out["why"] = (f"원료가 실제 {out['now_real_s']}초마다 나오는데 가장 느린 구간 '{neck['line']}'은 하나에 {neck['work_s']}초 걸립니다"
                      + (" — 앞 구간(" + ", ".join(jam[:3]) + ")이 기다리느라 서서 아이템이 쌓입니다" if jam else " — 그 앞에 아이템이 쌓입니다")
                      + f". 간격을 {interval}(장면 초 = 실제 {out['real_s']}초)로 맞춥니다.")
    elif slow:
        out["why"] = f"원료가 실제 {out['now_real_s']}초마다 나오는데 공정은 {neck['work_s']}초면 하나를 끝냅니다 — 간격을 {interval}(실제 {out['real_s']}초)로 줄여도 뭉치지 않습니다."
    else:
        out["why"] = f"지금 간격(실제 {out['now_real_s']}초)이 가장 느린 구간 '{neck['line']}'({neck['work_s']}초)에 맞습니다."
    if out["need"]:
        out["changes"] = [{"id": e["id"], "field": f, "value": interval, "why": "투입 속도를 병목에 맞춤"} for e in ems for f in ("MinTimeToEmit", "MaxTimeToEmit")]
    return out
