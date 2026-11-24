"""설비 루틴 · 분류 규칙 — 사용자가 고르는 옵션을 공정 설계(flowgen)의 조각으로 바꾼다. AI 없이.

사용자: "설비의 분류 기준을 선택할 수 있는 옵션이 너무 제한적이라 유저가 원하는 설정을 할 수가 없다 … 설정 옵션들을 쉽게 정리해서 유저가 설정할 수 있도록",
"pusher의 기능은 아이템을 센서의 기준을 바탕으로 신호를 받아서 밀어내는 게 기본이니까, 그런 기본적인 세팅 루틴을 고려해서 옵션을 제공".

① 조건 줄(term) — 화면의 한 줄: {dev, test, value, value2}
     비트 센서: test on(켜지면) · off(꺼지면)
     값 센서(비전·저울·RFID·높이 …): = <> < <= > >= · range(value~value2) · even(짝수) · odd(홀수)
   `conds(terms, alts)` → flowgen 조건 리스트(모두 맞아야 함). alts[dev] = {status, data} = 그 리더가 못 읽으면(status ≠ 0) data 레지스터로 본다(RFID 리더 둘).
② 설비 루틴 — "조건이 맞으면 → (잠깐 기다리고) → 이 출력을 켠다(시간 또는 되돌림 센서까지) → (돌아오기를 기다리고) → 조건이 풀리면 다시 대기"
     푸셔: 센서가 부품을 보면 민다 · 휠 분류기·피벗 암: 값이 맞으면 꺾는다 · 멈춤 날: 조건이 맞으면 세운다 — 모두 같은 틀.
   `defaults(part, layout)` = 설비 종류에 맞는 첫 값(가까운 센서·그 설비의 출력·앞/뒤 한계 센서), `line(name, opts)` = 병렬 줄(모듈) 하나,
   `ops(spec, key, name, opts)` = 설계에 넣는 ops(같은 설비의 루틴 줄이 있으면 바꾸고, 없으면 맨 뒤에 붙인다 — 줄 번호가 밀리면 다른 줄이 보는 단계 레지스터가 어긋나므로 가운데 줄은 지우지 않는다).
   설정은 설계의 ui.routines[설비 key]에 남는다.
③ 분류 규칙 — 보낼 곳이 여럿인 분류 지점: 규칙을 위에서부터 보고 처음 맞는 곳으로, 아무것도 안 맞으면 기본 보낼 곳.
     규칙: {terms[…], to} · {kind: "fewer", to}(덜 보낸 쪽이 이곳이면) · {kind: "idle", to}(이곳의 줄이 비어 있으면)
   `sort_ops(spec, s, cfg)` = flowgen의 sorts[s](결과 레지스터 D700+s) + 보낼 곳마다 그 줄의 시작 조건(base + `D700 = 번호`). 설정은 ui.sorts[s].
"""
from __future__ import annotations

import math
import re

import flowgen

TESTS_BIT = ("on", "off")
TESTS_NUM = ("=", "<>", "<", "<=", ">", ">=", "range", "even", "odd")
TEST_KO = {"on": "켜지면", "off": "꺼지면", "=": "=", "<>": "≠", "<": "<", "<=": "≤", ">": ">", ">=": "≥", "range": "범위", "even": "짝수", "odd": "홀수"}
# 비전 센서 'All Numerical' 값(Factory IO 설명서 — fioparts.py의 Vision Sensor 항목)
VISION_VALUES = [[1, "파랑 원료"], [2, "파랑 뚜껑"], [3, "파랑 베이스"], [4, "초록 원료"], [5, "초록 뚜껑"], [6, "초록 베이스"], [7, "금속 원료"], [8, "금속 뚜껑"], [9, "금속 베이스"]]
ROUTINE_PREFIX = "루틴 · "
NEVER = {"type": "cmp", "dev": "D200", "op": "<", "value": -1}       # 결코 맞지 않는 조건(단계 번호는 0 이상) — 끈 루틴·안 쓰는 보낼 곳


def _one(t: dict, dev: str) -> list[dict]:
    test = str(t.get("test") or "on")
    if test in TESTS_BIT:
        return [{"type": test, "dev": dev}]
    if test in ("even", "odd"):
        return [{"type": "bit", "dev": dev, "bit": 0, "value": 1 if test == "odd" else 0}]
    try:
        v = int(float(t.get("value") or 0))
    except (TypeError, ValueError):
        raise ValueError(f"{dev}: 비교할 값을 숫자로 적으세요") from None
    if test == "range":
        try:
            v2 = int(float(t.get("value2") if t.get("value2") not in (None, "") else v))
        except (TypeError, ValueError):
            raise ValueError(f"{dev}: 범위의 끝 값을 숫자로 적으세요") from None
        lo, hi = min(v, v2), max(v, v2)
        return [{"type": "cmp", "dev": dev, "op": ">=", "value": lo}, {"type": "cmp", "dev": dev, "op": "<=", "value": hi}]
    if test not in TESTS_NUM:
        raise ValueError(f"{dev}: 비교 방법 '{test}'를 모릅니다")
    return [{"type": "cmp", "dev": dev, "op": test, "value": v}]


def conds(terms, alts: dict | None = None) -> list[dict]:
    """조건 줄들 → flowgen 조건 리스트(모두 맞아야 한다)"""
    out = []
    for t in terms or []:
        dev = str((t or {}).get("dev") or "").upper()
        if not dev:
            continue
        alt = (alts or {}).get(dev)
        if alt and str(t.get("test")) not in TESTS_BIT:      # 리더가 둘: 첫째가 읽었으면 첫째 값, 못 읽었으면 둘째 값
            a, b = _one(t, dev), _one(t, str(alt["data"]).upper())
            st = str(alt["status"]).upper()
            out.append({"type": "any", "conds": [{"type": "all", "conds": [{"type": "cmp", "dev": st, "op": "=", "value": 0}] + a},
                                                 {"type": "all", "conds": [{"type": "cmp", "dev": st, "op": "<>", "value": 0}] + b}]})
        else:
            out += _one(t, dev)
    return out


def _all(cs: list[dict]) -> dict:
    return cs[0] if len(cs) == 1 and cs[0]["type"] != "any" else {"type": "all", "conds": cs}


def term_text(t: dict, names: dict) -> str:
    dev, test = str(t.get("dev") or "").upper(), str(t.get("test") or "on")
    nm = (names.get(dev) or dev).split(" | ")[-1]
    if test in TESTS_BIT:
        return f"{nm} {TEST_KO[test]}"
    if test in ("even", "odd"):
        return f"{nm} {TEST_KO[test]}"
    if test == "range":
        return f"{nm} {t.get('value')}~{t.get('value2')}"
    return f"{nm} {TEST_KO.get(test, test)} {t.get('value')}"


# ---------------------------------------------------------------- 고를 수 있는 센서 목록
def sensors(layout: dict, part: dict | None = None) -> list[dict]:
    """조건에 고를 수 있는 센서: [{dev, name, kind bit|num, prefab, dist, values(비전이면 값 이름)}] — 설비를 주면 가까운 순"""
    out, seen = [], set()
    for p in layout["parts"]:
        d = math.hypot(p["x"] - part["x"], p["z"] - part["z"]) if part else 0.0
        for t in p.get("tags") or []:
            dev = t.get("device")
            if not dev or dev in seen or t.get("table") not in ("inputs", "input_registers"):
                continue
            seen.add(dev)
            row = {"dev": dev, "name": t["name"], "kind": "bit" if t["table"] == "inputs" else "num", "prefab": p["prefab"], "dist": round(d, 2), "part": p["i"]}
            if row["kind"] == "num" and p["prefab"].startswith("VisionSensor") and "Numerical" in (p.get("mode") or ""):
                row["values"] = VISION_VALUES
            out.append(row)
    me = part["i"] if part else -1
    out.sort(key=lambda r: (r["part"] == me, r["dist"], r["dev"]))      # 그 설비 자신의 센서(앞·뒤 한계)는 맨 뒤 — '언제'의 기준은 대개 곁의 센서다
    return out


# ---------------------------------------------------------------- 설비 루틴
KINDS = [("pusher", "푸셔", re.compile(r"Pusher", re.I), "센서가 부품을 보면 밀어낸다"),
         ("sorter", "분류기", re.compile(r"PopUpWheelSorter|PivotArmSorter|ChainTransfer", re.I), "값이 맞는 부품이 오면 옆으로 꺾어 보낸다"),
         ("stop", "멈춤", re.compile(r"StopBlade|RollerStop", re.I), "조건이 맞으면 세워 둔다"),
         ("clamp", "위치 결정기", re.compile(r"Positioning", re.I), "부품이 오면 잡아 바로 세운다")]
_FRONT, _BACK = re.compile(r"front|extend|forward limit|at limit|clamped|raised", re.I), re.compile(r"back|retract|home", re.I)


def kind_of(prefab: str):
    return next(((k, ko, why) for k, ko, rx, why in KINDS if rx.search(prefab)), None)


def defaults(part: dict, layout: dict) -> dict | None:
    """그 설비의 루틴 첫 값(화면이 처음 보일 때) — 2진 출력이 없는 설비는 None"""
    outs = [t for t in part.get("tags") or [] if t.get("device") and t.get("table") == "outputs"]
    if not outs:
        return None
    ins = [t for t in part.get("tags") or [] if t.get("device") and t.get("table") == "inputs"]
    word = lambda t: f"{t.get('role') or ''} {t['name'].split(' | ')[-1]}"      # noqa: E731
    front = next((t["device"] for t in ins if _FRONT.search(word(t)) and not _BACK.search(word(t))), "")
    back = next((t["device"] for t in ins if _BACK.search(word(t))), "")
    k = kind_of(part["prefab"])
    kind = k[0] if k else "other"
    near = [s for s in sensors(layout, part) if s["part"] != part["i"] and s["kind"] == "bit" and s["dist"] <= 3.0
            and re.search(r"Photoelectric|Capacitive|Inductive|LightArray|VisionSensor", s["prefab"])]
    terms = [{"dev": near[0]["dev"], "test": "on"}] if near else []
    if kind == "sorter":                         # 구동(+) + 한쪽 방향을 같이 켜야 꺾인다(휠 분류기 — CLAUDE.md ⑪)
        drive = [t["device"] for t in outs if re.search(r"\+|drive|run", word(t), re.I)][:1]
        side = [t["device"] for t in outs if re.search(r"right|turn|left", word(t), re.I)][:1]
        use = (drive + side) or [outs[0]["device"]]
        return {"kind": kind, "terms": terms, "delay": 0, "outs": use, "hold": {"type": "time", "sec": 1.5}, "back": None, "rearm": False}
    push = next((t["device"] for t in outs if not _BACK.search(word(t))), outs[0]["device"])
    return {"kind": kind, "terms": terms, "delay": 0, "outs": [push],
            "hold": {"type": "on", "dev": front} if front else {"type": "time", "sec": 1.0 if kind == "pusher" else 2.0},
            "back": ({"type": "on", "dev": back} if back else {"type": "time", "sec": 1.0}) if kind == "pusher" else None, "rearm": kind == "pusher"}


def _wait(c, what: str) -> dict:
    if not isinstance(c, dict):
        raise ValueError(f"{what}: 시간이나 센서를 정하세요")
    if c.get("type") == "time":
        sec = float(c.get("sec") or 0)
        if not 0.1 <= sec <= 600:
            raise ValueError(f"{what}: 시간은 0.1~600초")
        return {"type": "time", "sec": round(sec, 1)}
    if c.get("type") in ("on", "off") and c.get("dev"):
        return {"type": c["type"], "dev": str(c["dev"]).upper()}
    raise ValueError(f"{what}: 시간이나 센서를 정하세요")


def line(name: str, opts: dict, alts: dict | None = None) -> dict:
    """루틴 하나 → 병렬 줄(모듈). opts{terms, delay, outs, hold{time|on|off}, back, rearm, on(False면 끔)}"""
    if opts.get("on") is False:
        return {"name": name, "start": "", "end": "", "repeat": True, "start_when": dict(NEVER), "steps": [{"name": "꺼 둠", "outs": [], "until": {"type": "time", "sec": 1}}]}
    cs = conds(opts.get("terms"), alts)
    if not cs:
        raise ValueError("언제 움직일지 조건을 하나 이상 정하세요")
    outs = [str(d).upper() for d in opts.get("outs") or [] if d]
    if not outs:
        raise ValueError("켤 출력을 하나 이상 고르세요")
    steps = []
    delay = float(opts.get("delay") or 0)
    if delay >= 0.1:
        steps.append({"name": "자리까지 기다림", "outs": [], "until": {"type": "time", "sec": round(min(delay, 600), 1)}})
    steps.append({"name": "움직임", "outs": outs, "until": _wait(opts.get("hold"), "얼마나 켜 둘지")})
    if opts.get("back"):
        steps.append({"name": "돌아오기", "outs": [], "until": _wait(opts["back"], "돌아오기")})
    first = next((t for t in opts.get("terms") or [] if str(t.get("test")) in TESTS_BIT and t.get("dev")), None)
    if opts.get("rearm") and first:              # 같은 부품에 두 번 움직이지 않게: 조건의 센서가 풀릴 때까지
        steps.append({"name": "부품이 떠날 때까지", "outs": [], "until": {"type": "off" if first["test"] == "on" else "on", "dev": str(first["dev"]).upper()}})
    return {"name": name, "start": "", "end": "", "repeat": True, "start_when": _all(cs), "steps": steps}


def ops(spec: dict, key: str, name: str, opts: dict) -> list[dict]:
    """설비 key의 루틴을 설계에 넣는 ops (+ ui.routines에 기억)"""
    ui = dict(spec.get("ui") or {})
    rts = dict(ui.get("routines") or {})
    lname = (rts.get(key) or {}).get("line") or (ROUTINE_PREFIX + name)[:60]
    ln = line(lname, opts)
    lines = spec.get("lines") or []
    at = next((i for i, l in enumerate(lines) if l.get("name") == lname), None)
    if at is None and len(lines) >= flowgen.LINE_MAX:
        raise ValueError(f"병렬 줄이 이미 {flowgen.LINE_MAX}개라 루틴을 더 넣을 수 없습니다")
    rts[key] = {**{k: opts.get(k) for k in ("kind", "terms", "delay", "outs", "hold", "back", "rearm")}, "on": opts.get("on") is not False, "line": lname, "name": name}
    ui["routines"] = rts
    put = ({"op": "set", "path": f"lines.{at}", "value": ln} if at is not None else
           {"op": "append", "path": "lines", "value": ln} if isinstance(spec.get("lines"), list) else {"op": "set", "path": "lines", "value": [ln]})
    return [put,
            {"op": "set", "path": "ui", "value": ui}]


def describe(opts: dict, names: dict) -> str:
    if not opts or opts.get("on") is False:
        return "꺼 둠"
    nm = lambda d: (names.get(d) or d).split(" | ")[-1]      # noqa: E731
    h = opts.get("hold") or {}
    s = " 그리고 ".join(term_text(t, names) for t in opts.get("terms") or []) + " → "
    if float(opts.get("delay") or 0) >= 0.1:
        s += f"{float(opts['delay']):g}초 뒤 "
    s += ", ".join(nm(d) for d in opts.get("outs") or []) + " 켬 "
    s += f"({h.get('sec'):g}초)" if h.get("type") == "time" else f"({nm(h.get('dev', ''))} {TEST_KO.get(h.get('type'), '')}까지)"
    return s


# ---------------------------------------------------------------- 분류 규칙(보낼 곳이 여럿)
def sort_from_wh(ws: dict) -> dict:
    """예전 창고 분류 설정(ui.wh_sort — whsort.py의 방식 여섯)을 규칙 목록으로"""
    rd, mode, v = str(ws.get("reader") or "D16").upper(), ws.get("mode") or "parity", int(ws.get("value") or 0)
    t = ws.get("targets") or []
    rules, default = [], 1
    if mode == "parity":
        rules = [{"terms": [{"dev": rd, "test": "even"}], "to": 0}]
    elif mode == "parity_swap":
        rules = [{"terms": [{"dev": rd, "test": "odd"}], "to": 0}]
    elif mode == "below":
        rules = [{"terms": [{"dev": rd, "test": "<", "value": v}], "to": 0}]
    elif mode == "free":
        rules = [{"kind": "idle", "to": 1}]
        default = 0
    elif mode == "only0":
        default = 0
    return {"name": "창고 분류", "targets": [{"line": x.get("line"), "label": x.get("label"), "base": x.get("base") or []} for x in t],
            "alts": {rd: ws["alt"]} if ws.get("alt") else {}, "rules": rules, "default": default, "reader": rd}


def _line_index(spec: dict, name: str) -> int:
    names = [l.get("name") for l in spec.get("lines") or []]
    if name not in names:
        raise ValueError(f"설계에 '{name}' 줄이 없습니다")
    return names.index(name)


def sort_ops(spec: dict, s: int, cfg: dict) -> list[dict]:
    """분류 지점 s의 설정 → 설계 ops: sorts[s] + 보낼 곳마다 줄의 시작 조건 + ui.sorts[s]"""
    tg = cfg.get("targets") or []
    if len(tg) < 2:
        raise ValueError("보낼 곳은 둘 이상이어야 합니다")
    idx = [_line_index(spec, t.get("line")) for t in tg]
    reg, alts = flowgen.sort_reg(s), cfg.get("alts") or {}
    rules = []
    for j, r in enumerate(cfg.get("rules") or [], 1):
        to = int(r.get("to") or 0)
        if not 0 <= to < len(tg):
            raise ValueError(f"규칙 {j}: 보낼 곳이 없습니다")
        if r.get("kind") == "fewer":             # 이곳이 가장 덜 보냈으면(같으면 포함) — 번갈아 보내기
            cs = [{"type": "cmp", "dev": flowgen.seq_devs(idx[to] + 1)["done"], "op": "<=", "ref": flowgen.seq_devs(q + 1)["done"]} for k, q in enumerate(idx) if k != to]
        elif r.get("kind") == "idle":            # 이곳의 줄이 비어 있으면(0단계)
            cs = [{"type": "cmp", "dev": flowgen.seq_devs(idx[to] + 1)["step"], "op": "=", "value": 0}]
        else:
            cs = conds(r.get("terms"), alts)
        if not cs:
            raise ValueError(f"규칙 {j}: 조건을 정하세요")
        rules.append({"when": _all(cs), "to": to})
    default = int(cfg.get("default") or 0)
    if not 0 <= default < len(tg):
        raise ValueError("기본 보낼 곳이 없습니다")
    sorts = list(spec.get("sorts") or [])
    while len(sorts) <= s:
        sorts.append({"name": "", "default": 0, "rules": []})
    sorts[s] = {"name": str(cfg.get("name") or "")[:60], "default": default, "rules": rules}
    out = [{"op": "set", "path": "sorts", "value": sorts}]
    for i, q in enumerate(idx):
        base = [c for c in (tg[i].get("base") or []) if not (c.get("type") == "cmp" and str(c.get("dev")).upper() == reg)]
        out.append({"op": "set", "path": f"lines.{q}.start_when", "value": {"type": "all", "conds": base + [{"type": "cmp", "dev": reg, "op": "=", "value": i}]}})
    ui = dict(spec.get("ui") or {})
    us = list(ui.get("sorts") or [])
    while len(us) <= s:
        us.append(None)
    us[s] = {k: cfg.get(k) for k in ("name", "targets", "alts", "rules", "default", "reader")}
    ui["sorts"] = us
    if s == 0 and ui.get("wh_sort"):             # 예전 설정은 규칙 목록으로 옮겨 갔다
        ui["wh_sort"] = {**ui["wh_sort"], "mode": "rules"}
    out.append({"op": "set", "path": "ui", "value": ui})
    return out


def sort_text(cfg: dict, names: dict) -> str:
    tg = cfg.get("targets") or []
    lab = lambda i: (tg[i].get("label") or tg[i].get("line") or f"{i + 1}번") if 0 <= i < len(tg) else "?"      # noqa: E731
    rows = []
    for r in cfg.get("rules") or []:
        to = int(r.get("to") or 0)
        if r.get("kind") == "fewer":
            rows.append(f"덜 보낸 쪽이면 → {lab(to)}")
        elif r.get("kind") == "idle":
            rows.append(f"{lab(to)}의 길이 비어 있으면 → {lab(to)}")
        else:
            rows.append(" 그리고 ".join(term_text(t, names) for t in r.get("terms") or []) + f" → {lab(to)}")
    rows.append(f"그 밖에는 → {lab(int(cfg.get('default') or 0))}")
    return " / ".join(rows)
