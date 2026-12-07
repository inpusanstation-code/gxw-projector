"""공정 설계 → 래더. 사용자가 정한 시작·끝 지점과 흐름(단계마다 켤 설비·넘어가는 조건·분류 기준)에서 래더를 만든다.

사용자: "유저가 정한 시작과 끝지점, 유저가 정한 흐름을 바탕으로 컨베이어벨트 이동 방향이나 분류 기준 등을 세부 설정할 수 있게 만들고
그걸 바탕으로 레더를 자동으로 짜게 하는 과정이 선행되어야" — 장면 파일만으로는 AI가 어디가 시작이고 끝인지 모른다.

설계(spec, 화면의 [공정 설계] 칸 · data/specs/<장면>.json):
  start_btn · stop_btn(stop_nc = 평소 ON인 B접점) · auto_start(시작 버튼 없이 바로 운전)
  start(부품이 도착하는 센서 — 여기서 한 사이클이 시작) · end(공정이 끝나는 센서 — 완료 횟수를 센다) · repeat(끝나면 처음부터)
  always_on(운전 중 늘 켜 둘 설비)
  steps[{name, outs(이 단계 동안 켤 설비 — 양방향 컨베이어는 +/− 태그 가운데 가는 방향의 것), sets[{dev, value}](아날로그 출력 값),
         until{type on|off|time|cmp, dev, sec, op, value}(다음 단계로 넘어가는 조건),
         sort[{when{…}, outs}](분류 기준: 이 단계에서 조건이 맞으면 켤 설비)}]
  rules[{when{on|off|cmp}, outs}](운전 중 **어느 단계에서나** 조건이 맞으면 켤 설비 — 분기점의 분류기처럼 순서와 상관없이 보는 것. 병렬로 도는 줄의 분기에 쓴다)
  lines[{name, start, end, repeat, steps[…]}](**병렬로 따로 도는 줄** — Emitter가 여럿인 공장. 줄마다 제 단계 번호로 돈다. 위의 start·end·steps는 본 흐름(0번 줄))
  note(자유 설명 — AI로 만들 때만 쓴다)

`build_il` = 규칙으로(AI 없이): 단계 번호 D200 하나로 도는 순서 회로. 스캔 처음에 D201로 복사해 두고 넘어가는 조건은 D201로 본다(한 스캔에 한 단계만).
  M0 운전 중 · D200 지금 단계(0 = 시작 지점 대기) · D201 복사 · D210 완료 횟수 · T(100+k) k단계 시간 · M999 늘 꺼진 비트(늘 켜짐을 만드는 데)
  출력은 장치마다 OUT 하나: 그 장치를 켜는 단계들을 OR로 묶는다. 같은 설계면 늘 같은 래더 — tests/test_flowgen.py가 시뮬레이터로 돌려 본다.
`spec_text` = 같은 설계를 글로(AI로 만들 때 [사용자가 정한 공정]으로 준다).
"""
from __future__ import annotations

import re

OPS = ("=", "<>", ">", ">=", "<", "<=")
RUN_TAG = "FACTORY I/O (Run)"
M_RUN, D_STEP, D_COPY, D_DONE, M_OFF, T_BASE = "M0", "D200", "D201", "D210", "M999", 100
M_CONT = "M998"            # 연속 투입: 켜면 start_outs의 설비(Emitter)를 운전 중 늘 켠다 — QA가 '하나씩' → '연속'으로 넘어갈 때 앱이 이 비트만 바꾼다(래더를 다시 만들지 않는다)
LINE_MAX, STEP_MAX = 48, 90       # 병렬 줄(모듈) 48개(32에서 또 찼다 — 고장 우회 줄을 못 넣음; 25~48번 = D1800~D2279) — 24번 줄까지 D200~D680, 그 뒤는 D1800~(D700~은 분류 · D1000~D1799는 창고 칸 표) · 타이머 T100+100n
LINE_OLD, D_SEQ2 = 24, 1800       # 25번 줄부터의 레지스터 자리(사용자: 탱크를 따로 채우려는데 "병렬 줄이 이미 최대 24개" — 한도를 넓힘)
SORT_MAX, D_SORT = 16, 700        # 분류 결과 레지스터 D700~D715 (sorts — 아래 sort_reg)


STALL_SEC = 60                                               # 한 단계에 이만큼(초) 머물면 이상
M_STALL, M_ALARM, T_STALL = 930, "M929", 95                  # 줄마다 이상 비트 M930+줄 · 모음 M929 · 감시 타이머 = 그 줄의 타이머 바닥 + 95(단계는 90까지)


def sort_reg(s: int) -> str:
    """s번(0부터) 분류 지점의 결과 레지스터 — 값 = 보낼 곳 번호(0, 1, 2 …). 줄의 시작 조건·늘 보는 분류가 `cmp D700 = 1`처럼 본다."""
    return f"D{D_SORT + s}"


def seq_devs(n: int) -> dict:
    """n번 줄(0 = 본 흐름)의 안쪽 장치: 단계 D(200+20n) · 복사 D(201+20n) · 완료 횟수 D(210+20n) · 단계 시간 T(100+100n+k).
    본 흐름은 예전 그대로 D200·D201·D210·T101~ 이다."""
    base = 200 + 20 * n if n <= LINE_OLD else D_SEQ2 + 20 * (n - LINE_OLD - 1)
    return {"step": f"D{base}", "copy": f"D{base + 1}", "done": f"D{base + 10}", "t": T_BASE + 100 * n}



class SpecError(ValueError):
    pass


def devices(scene: dict) -> dict:
    """{표: {장치: 이름}}"""
    return {t: {x["device"]: x["name"] for x in scene["tags"].get(t) or []} for t in ("inputs", "outputs", "input_registers", "holding_registers")}


def _cond(c, dv, where: str, allow_time: bool) -> dict | None:
    """넘어가는 조건·분류 조건 하나를 검사해 정리 (없으면 None)"""
    if not isinstance(c, dict) or not c.get("type"):
        return None
    t = c["type"]
    if t == "all":                       # 여러 조건이 모두 맞을 때 — 두 줄이 같은 길을 나눠 쓸 때(상대 줄의 단계 번호 비교 + 센서) 등
        conds = [_cond(x, dv, f"{where} (모두 {i})", allow_time) for i, x in enumerate(c.get("conds") or [], 1)]
        conds = [x for x in conds if x]
        if not conds:
            raise SpecError(f"{where}: '모두' 조건이 비어 있습니다")
        if sum(1 for x in conds if x["type"] == "time") > 1:
            raise SpecError(f"{where}: '모두' 조건에 시간은 하나만")
        if any(x["type"] == "all" for x in conds):
            raise SpecError(f"{where}: '모두' 안에 '모두'는 넣지 않는다")
        return {"type": "all", "conds": conds}
    if t == "any":                       # 하나라도 맞으면(또는) — 안에는 센서·비교·비트·'모두'(시간은 안 됨). RFID 리더 둘 가운데 읽힌 쪽의 번호로 나누기 등
        # 시간은 '또는'의 낱 갈래로 하나까지("센서가 켜지거나 N초가 지나면" — 센서를 이미 지나친 부품을 영영 기다리지 않게). 갈래 안의 '모두'에는 시간을 넣지 않는다
        conds = [_cond(x, dv, f"{where} (또는 {i})", allow_time and isinstance(x, dict) and x.get("type") == "time")
                 for i, x in enumerate(c.get("conds") or [], 1)]
        conds = [x for x in conds if x]
        if len(conds) < 2:
            raise SpecError(f"{where}: '또는' 조건에는 둘 이상")
        if sum(1 for x in conds if x["type"] == "time") > 1:
            raise SpecError(f"{where}: '또는' 조건에 시간은 하나만")
        if any(x["type"] == "any" for x in conds):
            raise SpecError(f"{where}: '또는' 안에 '또는'은 넣지 않는다")
        return {"type": "any", "conds": conds}
    if t in ("on", "off"):
        d = str(c.get("dev") or "").upper()
        if d not in dv["inputs"]:
            raise SpecError(f"{where}: 센서 '{d or '없음'}'는 이 장면에 없습니다")
        return {"type": t, "dev": d}
    if t == "time" and allow_time:
        try:
            sec = float(c.get("sec"))
        except (TypeError, ValueError):
            raise SpecError(f"{where}: 시간(초)을 적으세요") from None
        if not 0.1 <= sec <= 3000:
            raise SpecError(f"{where}: 시간은 0.1~3000초")
        return {"type": "time", "sec": round(sec, 1)}
    if t == "cmp":
        d, op = str(c.get("dev") or "").upper(), str(c.get("op") or "=")
        internal = _INTERNAL
        if d not in dv["input_registers"] and d not in internal:       # 줄의 '지금 단계'·'완료 횟수'·분류 결과 레지스터도 비교할 수 있다(다른 줄과 차례 맞추기)
            raise SpecError(f"{where}: 아날로그 센서 '{d or '없음'}'는 이 장면에 없습니다")
        if op not in OPS:
            raise SpecError(f"{where}: 비교는 {' '.join(OPS)} 가운데 하나")
        if c.get("ref"):                 # 값 대신 다른 레지스터와 비교(두 줄의 완료 횟수 — 덜 보낸 쪽으로 보내기)
            r = str(c["ref"]).upper()
            if r not in dv["input_registers"] and r not in internal:
                raise SpecError(f"{where}: 비교할 레지스터 '{r}'는 이 장면에 없습니다")
            return {"type": "cmp", "dev": d, "op": op, "ref": r}
        try:
            v = int(c.get("value"))
        except (TypeError, ValueError):
            raise SpecError(f"{where}: 비교할 값을 적으세요") from None
        if not -32768 <= v <= 32767:
            raise SpecError(f"{where}: 값은 -32768~32767")
        return {"type": "cmp", "dev": d, "op": op, "value": v}
    if t == "bit":                       # 아날로그 센서 값의 한 비트(D16.0 = 짝수/홀수 — RFID 일련번호로 나누기)
        d = str(c.get("dev") or "").upper()
        if d not in dv["input_registers"]:
            raise SpecError(f"{where}: 아날로그 센서 '{d or '없음'}'는 이 장면에 없습니다")
        try:
            b, v = int(c.get("bit") or 0), int(c.get("value") or 0)
        except (TypeError, ValueError):
            raise SpecError(f"{where}: 비트 번호(0~15)와 값(0/1)을 적으세요") from None
        if not 0 <= b <= 15 or v not in (0, 1):
            raise SpecError(f"{where}: 비트 번호는 0~15, 값은 0 또는 1")
        return {"type": "bit", "dev": d, "bit": b, "value": v}
    raise SpecError(f"{where}: 조건 종류 '{t}'를 모릅니다")


def _outs(lst, dv, where: str) -> list[str]:
    out = []
    for d in lst or []:
        d = str(d).upper()
        if d not in dv["outputs"]:
            raise SpecError(f"{where}: 설비 '{d}'는 이 장면에 없습니다")
        if d not in out:
            out.append(d)
    return out


def normalize(spec, scene: dict) -> dict:
    """화면에서 온 설계를 검사해 정리 — 장면에 없는 장치·빠진 값은 SpecError(사용자에게 보일 글)"""
    if not isinstance(spec, dict):
        raise SpecError("공정 설계가 비어 있습니다")
    dv = devices(scene)
    # modes = 모드 비트(M900~M909) — 조건 하나를 비트 하나로 묶어(예: '1라인 고장' = XA 또는 X5 또는 XBC) 줄·규칙의 조건에서 센서처럼 쓴다.
    # 래더 맨 앞(운전 회로 바로 뒤)에서 계산하므로 같은 스캔의 입력으로 정해진다 — 같은 조건을 곳곳에 펼쳐 쓴 것과 동작이 같다.
    modes = []
    for j, m in enumerate(spec.get("modes") or [], 1):
        d = str((m or {}).get("dev") or "").upper()
        if not re.fullmatch(r"M90\d", d):
            raise SpecError(f"모드 {j}: 비트는 M900~M909")
        if any(x["dev"] == d for x in modes):
            raise SpecError(f"모드 {j}: {d}를 두 번 씁니다")
        mdv = {**dv, "inputs": {**dv["inputs"], **{x["dev"]: x["name"] for x in modes}}}   # 앞서 정한 모드 비트는 뒤 모드의 조건에 쓸 수 있다(차례대로 계산)
        when = _cond(m.get("when"), mdv, f"모드 {j}", False)
        if not when:
            raise SpecError(f"모드 {j}: 조건을 정하세요")
        modes.append({"dev": d, "name": str(m.get("name") or d)[:40], "when": when})
    if modes:
        dv = {**dv, "inputs": {**dv["inputs"], **{m["dev"]: m["name"] for m in modes}}}

    def sensor(key, label, need=False):
        d = str(spec.get(key) or "").upper()
        if not d:
            if need:
                raise SpecError(f"{label}을(를) 고르세요")
            return ""
        if d not in dv["inputs"]:
            raise SpecError(f"{label} '{d}'는 이 장면의 센서가 아닙니다")
        return d

    out = {"start_btn": sensor("start_btn", "시작 버튼"), "stop_btn": sensor("stop_btn", "정지 버튼"), "stop_nc": bool(spec.get("stop_nc", True)),
           "auto_start": bool(spec.get("auto_start")), "start": sensor("start", "시작 지점"), "end": sensor("end", "끝 지점"),
           "repeat": bool(spec.get("repeat", True)), "always_on": _outs(spec.get("always_on"), dv, "늘 켜 둘 설비"),
           "note": str(spec.get("note") or "")[:3000], "steps": [],
           # feed_cont = 연속 투입을 래더가 늘 켠다(M998을 스캔마다 SET) — 앱이 다시 켜지거나 QA가 '하나씩'으로 돌려도 공장이 끊기지 않게(사용자: "연속으로 계속 끊임없이")
           "feed_cont": bool(spec.get("feed_cont")),
           # time_factor = 모든 시간(단계의 N초 · 시간 한도)에 곱할 배수. 시간은 Factory IO가 '실제로 도는 빠르기'에서 맞춘 것이라
           # 더 느린 PC에서는 같은 시간 동안 덜 움직인다(2026-11-28: 실제 2.4배에서 맞춘 설계를 1.7배로 도는 PC에서 돌리니 제품이 바에 덜 붙고 팔레트가 턴테이블에 덜 올라가 섰다)
           # → 맞춘 때의 배속 ÷ 지금 배속(ui.tuned_scale에 맞춘 때의 값을 적어 둔다)
           "time_factor": max(0.25, min(4.0, float(spec.get("time_factor") or 1.0))),
           # hold_sets = 아날로그 출력 가운데 '단계가 값을 안 줄 때 0으로 돌리지 않고 마지막 값을 지키는' 장치 — 리프트 Setpoint처럼 0이 '맨 아래로 가기'인 것
           # (사용자: "엘리베이터가 불필요하게 아래위로 움직인다" — 줄이 0단계로 돌아갈 때마다 0이 들어가 리프트가 내려갔다가 1단계에서 다시 올라갔다)
           "hold_sets": sorted({str(d).upper() for d in spec.get("hold_sets") or [] if str(d).upper() in dv["holding_registers"]})}
    # start_outs = 이 줄이 시작 지점을 기다리는 동안(0단계)만 켜는 설비 — Emitter를 여기에 두면 앞선 부품이 줄을 다 지나간 뒤에야 다음 부품이 나온다.
    # (순서 회로는 줄마다 부품 하나만 따라간다 — Emitter를 늘 켜 두면 입구에 부품이 쌓여 서 있다: 사용자가 본 "잔뜩 멈춰 있는" 것)
    out["start_outs"] = _outs(spec.get("start_outs"), dv, "시작 지점 대기 중에 켤 설비") if out["start"] else []
    # idle_outs = 0단계(다음 부품을 기다리는 동안)에만 켜는 컨베이어 — start_outs와 달리 연속 투입(M998)이어도 늘 켜지지 않는다.
    # 줄이 부품을 처리하는 동안 그 앞 컨베이어가 서서 다음 부품들이 곧은 벨트 위에 줄지어 기다린다(곡선에서 쌓여 엉키지 않게 — 2026-11-23 Lid bend).
    out["idle_outs"] = _outs(spec.get("idle_outs"), dv, "다음 부품 기다리는 동안만 켤 컨베이어") if out["start"] else []
    # cont_outs = 연속 투입(M998)이면 단계와 상관없이 늘 돌리는 컨베이어·롤러(사용자: "연속으로 보냈으면 컨베이어랑 롤러도 계속 돌게") — 하나씩 보낼 때는 단계대로
    out["cont_outs"] = _outs(spec.get("cont_outs"), dv, "연속 투입 때 늘 돌릴 컨베이어")
    out["rules"] = []
    for j, r in enumerate(spec.get("rules") or [], 1):
        when = _cond(r.get("when"), dv, f"늘 보는 분류 {j}", False)
        ro = _outs(r.get("outs"), dv, f"늘 보는 분류 {j}")
        if when and ro:
            out["rules"].append({"when": when, "outs": ro})
        elif when or ro:
            raise SpecError(f"늘 보는 분류 {j}: 조건과 켤 설비를 둘 다 정하세요")
    if not out["start_btn"] and not out["auto_start"]:
        raise SpecError("시작 버튼을 고르거나 '시작 버튼 없이 바로 운전'을 체크하세요")
    out["steps"] = _steps(spec.get("steps"), dv, "")
    out["lines"] = []
    lines = spec.get("lines") or []
    if len(lines) > LINE_MAX:
        raise SpecError(f"병렬 줄은 {LINE_MAX}개까지")
    for n, ln in enumerate(lines, 1):
        if not isinstance(ln, dict):
            continue
        tag = f"병렬 줄 {n}"

        def lsensor(key, label, ln=ln, tag=tag):
            d = str(ln.get(key) or "").upper()
            if d and d not in dv["inputs"]:
                raise SpecError(f"{tag} {label} '{d}'는 이 장면의 센서가 아닙니다")
            return d
        out["lines"].append({"name": str(ln.get("name") or "")[:60], "start": lsensor("start", "시작 지점"), "end": lsensor("end", "끝 지점"),
                             "repeat": bool(ln.get("repeat", True)), "steps": _steps(ln.get("steps"), dv, tag + " ")})
        out["lines"][-1]["start_outs"] = _outs(ln.get("start_outs"), dv, tag + " 시작 지점 대기 중에 켤 설비") if out["lines"][-1]["start"] else []
        # start_when = 센서 하나 대신 조건으로 시작(값 비교 — 비전이 초록을 보면 이 모듈을 시작해 분류기를 정해진 시간 동안 꺾어 둔다)
        sw = _cond(ln.get("start_when"), dv, tag + " 시작 조건", False) if ln.get("start_when") else None
        if sw:
            out["lines"][-1]["start_when"] = sw
        out["lines"][-1]["idle_outs"] = _outs(ln.get("idle_outs"), dv, tag + " 다음 부품 기다리는 동안만 켤 컨베이어") if (out["lines"][-1]["start"] or sw) else []
    # sorts = 분류 지점: 규칙을 위에서부터 보고 처음 맞는 것의 '보낼 곳 번호'를 결과 레지스터(D700+s)에 넣는다(아무것도 안 맞으면 default).
    # 보낼 곳마다 그 줄의 시작 조건이 `cmp D700 = 번호`를 본다 — 사용자가 규칙을 몇 개든 차례로 쌓을 수 있게(짝/홀·범위·종류·덜 보낸 쪽 …)
    out["sorts"] = []
    for s, so in enumerate((spec.get("sorts") or [])[:SORT_MAX]):
        rules = []
        for j, r in enumerate(so.get("rules") or [], 1):
            when = _cond(r.get("when"), dv, f"분류 지점 {s + 1} 규칙 {j}", False)
            if when:
                rules.append({"when": when, "to": max(0, min(31, int(r.get("to") or 0)))})
        out["sorts"].append({"name": str(so.get("name") or "")[:60], "default": max(0, min(31, int(so.get("default") or 0))), "rules": rules})
    waiting = {d for q in [out] + out["lines"] for d in q["start_outs"] + q["idle_outs"]}
    out["always_on"] = [d for d in out["always_on"] if d not in waiting]      # 둘 다에 있으면 '늘'이 이겨 버린다
    import stacker                                        # 창고 칸 번호 · 칸 표(stacker.py)
    out["stackers"] = stacker.normalize(spec.get("stackers"), dv, 1 + len(out["lines"]), _cond)
    for st in out["stackers"]:
        for h, k2 in ((st.get("store"), "put"), (st.get("retrieve"), "take")):
            if h:
                n = len(([out] + out["lines"])[h["line"]]["steps"])
                if h["lock"] > n or h[k2] > n + 1:
                    raise SpecError(f"{st['name']}: 줄 {h['line']}에는 {n}단계까지 있습니다")
    out["modes"] = modes
    return out


def _steps(steps, dv, tag: str) -> list[dict]:
    """한 줄의 단계들을 검사해 정리 (tag = 오류 글 앞에 붙일 말: '' 또는 '병렬 줄 2 ')"""
    steps = steps or []
    if not steps:
        raise SpecError(f"{tag}흐름에 단계를 하나 이상 넣으세요")
    if len(steps) > STEP_MAX:
        raise SpecError(f"{tag}단계는 {STEP_MAX}개까지")
    out = []
    for k, s in enumerate(steps, 1):
        where = f"{tag}{k}단계"
        st = {"name": str(s.get("name") or "")[:40], "outs": _outs(s.get("outs"), dv, where), "sets": [], "sort": []}
        for x in s.get("sets") or []:
            d = str(x.get("dev") or "").upper()
            if not d:
                continue
            if d not in dv["holding_registers"]:
                raise SpecError(f"{where}: 아날로그 출력 '{d}'는 이 장면에 없습니다")
            if x.get("from"):                # 값 대신 레지스터 — 창고 칸 표가 고른 칸(stacker.py: 넣는 중인 칸 · 꺼내는 중인 칸)으로 크레인을 보낸다
                src = str(x["from"]).upper()
                if src not in _INTERNAL and src not in dv["input_registers"]:
                    raise SpecError(f"{where}: {d}에 넣을 레지스터 '{src}'를 모릅니다")
                st["sets"].append({"dev": d, "from": src, "value": 0})
                continue
            try:
                v = int(x.get("value"))
            except (TypeError, ValueError):
                raise SpecError(f"{where}: {d}에 넣을 값을 적으세요") from None
            if not -32768 <= v <= 32767:
                raise SpecError(f"{where}: {d}의 값은 -32768~32767")
            # add_done = 값에 그 줄의 완료 횟수를 더한다 — 스태커 크레인의 칸 번호처럼 한 바퀴마다 하나씩 늘어야 하는 값(1번째 팔레트 → 1번 칸, 2번째 → 2번 칸 …)
            st["sets"].append({"dev": d, "value": v, **({"add_done": True} if x.get("add_done") else {})})
        st["until"] = _cond(s.get("until"), dv, f"{where} 넘어가는 조건", True)
        if st["until"] is None:
            raise SpecError(f"{where}: 다음 단계로 넘어가는 조건을 정하세요")
        # limit = 시간 한도(초): 이만큼 지나도 넘어가는 조건이 안 맞으면 **그 줄을 처음(0단계)으로** — 부품이 안 오는 단계에서 줄이 영영 서서
        # 그 줄을 기다리는 다른 줄까지 막는 것을 끊는다(2026-11-25 Twin-Cell: 창고 구역 A가 오지 않는 팔레트를 466초 기다리고 셀 2 창고가 그것을 기다림).
        # 그 단계의 시간 타이머 자리를 쓰므로 넘어가는 조건에 시간이 든 단계에는 못 쓴다(시간이 이미 한도다).
        if s.get("limit") not in (None, "", 0):
            try:
                lim = float(s["limit"])
            except (TypeError, ValueError):
                raise SpecError(f"{where}: 시간 한도는 초(숫자)로") from None
            if not 0.5 <= lim <= 3000:
                raise SpecError(f"{where}: 시간 한도는 0.5~3000초")
            if _has_time(st["until"]) is not None or st["until"]["type"] == "any" and any(x["type"] == "time" for x in st["until"]["conds"]):
                raise SpecError(f"{where}: 넘어가는 조건에 시간이 있는 단계에는 시간 한도를 둘 수 없습니다(시간이 이미 한도입니다)")
            st["limit"] = round(lim, 1)
        for j, r in enumerate(s.get("sort") or [], 1):
            when = _cond(r.get("when"), dv, f"{where} 분류 {j}", False)
            ro = _outs(r.get("outs"), dv, f"{where} 분류 {j}")
            if when and ro:
                st["sort"].append({"when": when, "outs": ro})
            elif when or ro:
                raise SpecError(f"{where} 분류 {j}: 조건과 켤 설비를 둘 다 정하세요")
        out.append(st)
    return out


# ---------------------------------------------------------------- 글로 (AI에게 · 화면의 요약)
def _cond_text(c: dict, names: dict) -> str:
    nm = lambda d: f"{d}({names.get(d, '')})"  # noqa: E731
    if c["type"] == "on":
        return f"{nm(c['dev'])}가 켜지면"
    if c["type"] == "off":
        return f"{nm(c['dev'])}가 꺼지면"
    if c["type"] == "time":
        return f"{c['sec']:g}초가 지나면"
    if c["type"] == "all":
        return " 그리고 ".join(_cond_text(x, names).removesuffix("이면").removesuffix("면").strip() for x in c["conds"]) + " 이면"
    if c["type"] == "any":
        return "(" + " 또는 ".join(_cond_text(x, names).removesuffix("이면").removesuffix("면").strip() for x in c["conds"]) + ") 이면"
    if c["type"] == "bit":
        return f"{nm(c['dev'])}의 비트 {c['bit']}가 {c['value']}" + (" (홀수)" if c["bit"] == 0 and c["value"] else " (짝수)" if c["bit"] == 0 else "") + "이면"
    if c.get("ref"):
        return f"{nm(c['dev'])} {c['op']} {nm(c['ref'])} 이면"
    return f"{nm(c['dev'])} {c['op']} {c['value']} 이면"


def spec_text(spec: dict, scene: dict) -> str:
    """정리된 설계 → 사람이 읽는 글(순서대로). AI에게 그대로 준다."""
    dv = devices(scene)
    names = {**dv["inputs"], **dv["outputs"], **dv["input_registers"], **dv["holding_registers"]}
    nm = lambda d: f"{d}({names.get(d, '')})"  # noqa: E731
    out = []
    if spec["auto_start"]:
        out.append("운전: 시작 버튼 없이 바로 운전한다" + (f" — 정지 버튼 {nm(spec['stop_btn'])}{'(평소 ON인 B접점)' if spec['stop_nc'] else ''}으로 멈춘다" if spec["stop_btn"] else ""))
    else:
        out.append(f"운전: 시작 버튼 {nm(spec['start_btn'])}을 누르면 운전(자기유지)"
                   + (f", 정지 버튼 {nm(spec['stop_btn'])}{'(평소 ON인 B접점)' if spec['stop_nc'] else ''}으로 멈춘다" if spec["stop_btn"] else ""))
    if spec["always_on"]:
        out.append("운전 중 늘 켜 둘 설비: " + ", ".join(nm(d) for d in spec["always_on"]))
    for q, sq in enumerate([spec] + list(spec.get("lines") or [])):
        if sq.get("start_outs"):
            out.append(("본 흐름" if q == 0 else f"병렬 줄 {q}") + "이 시작 지점을 기다리는 동안만 켤 설비(부품을 한 번에 하나씩 내보낸다): " + ", ".join(nm(d) for d in sq["start_outs"]))
        if sq.get("idle_outs"):
            out.append(("본 흐름" if q == 0 else f"병렬 줄 {q}") + "이 다음 부품을 기다리는 동안만 켤 컨베이어(연속 투입이어도 줄이 바쁘면 서서 부품이 그 위에 줄지어 기다린다): " + ", ".join(nm(d) for d in sq["idle_outs"]))
    for s, so in enumerate(spec.get("sorts") or []):
        out.append(f"분류 지점 {s + 1}{' ' + so['name'] if so['name'] else ''} — 결과는 {sort_reg(s)}(보낼 곳 번호): "
                   + " / ".join(f"{_cond_text(r['when'], names)} {r['to']}" for r in so["rules"]) + f" / 그 밖에는 {so['default']}")
    for r in spec.get("rules") or []:
        out.append(f"운전 중 늘 보는 분류: {_cond_text(r['when'], names)} {', '.join(nm(d) for d in r['outs'])}을 켠다(어느 단계에서나)")
    def seq(q, head):
        out.append(head + "시작 지점: " + (f"{_cond_text(q['start_when'], names)} 한 사이클을 시작한다" if q.get("start_when") else
                                         f"{nm(q['start'])}에 부품이 오면 한 사이클을 시작한다(그때까지 0단계에서 기다린다)" if q["start"] else "따로 없음 — 운전하면 바로 1단계"))
        for k, st in enumerate(q["steps"], 1):
            line = f"{k}단계" + (f" [{st['name']}]" if st["name"] else "") + ": "
            acts = [nm(d) for d in st["outs"]] + [f"{nm(x['dev'])} = {x['from'] + '(창고 칸 표가 고른 칸)' if x.get('from') else x['value']}{' + 완료 횟수' if x.get('add_done') else ''}" for x in st["sets"]]
            line += ("켜는 것 " + ", ".join(acts) if acts else "아무것도 켜지 않고 기다림")
            line += f" → {_cond_text(st['until'], names)} 다음 단계"
            if st.get("limit"):
                line += f" (시간 한도 {st['limit']:g}초 — 넘으면 이 줄을 처음 0단계로)"
            out.append(line)
            for r in st["sort"]:
                out.append(f"    분류: {_cond_text(r['when'], names)} {', '.join(nm(d) for d in r['outs'])}을 켠다")
        out.append("끝 지점: " + (f"{nm(q['end'])}가 켜질 때마다 완료 횟수를 센다" if q["end"] else "따로 없음"))
        out.append("마지막 단계 뒤: " + ("처음(시작 지점 대기)으로 돌아가 되풀이한다" if q["repeat"] else "거기서 멈춘다(다시 시작 버튼을 눌러도 그대로)"))

    lines = spec.get("lines") or []
    seq(spec, "[본 흐름] " if lines else "")
    for n, ln in enumerate(lines, 1):
        out.append(f"[병렬 줄 {n}{': ' + ln['name'] if ln['name'] else ''}] — 본 흐름과 따로, 제 단계 번호로 동시에 돈다")
        seq(ln, "")
    if spec.get("stackers"):
        import stacker
        out += stacker.text(spec["stackers"], names)
    if spec["note"]:
        out.append("추가 설명: " + spec["note"])
    return "\n".join(out)


# ---------------------------------------------------------------- 규칙으로 래더 만들기
def _cond_il(c: dict, k: int, tb: int = T_BASE) -> str:
    """조건 하나를 직렬 접점으로 (앞에 이미 LD가 있다)"""
    if c["type"] == "on":
        return f"AND {c['dev']}"
    if c["type"] == "off":
        return f"ANI {c['dev']}"
    if c["type"] == "time":
        return f"AND T{tb + k}"
    if c["type"] == "all":
        return "\n".join(_cond_il(x, k, tb) for x in c["conds"])
    if c["type"] == "bit":
        return f"{'AND' if c['value'] else 'ANI'} {c['dev']}.{c['bit']:X}"
    if c["type"] == "any":               # 갈래마다 LD로 새 덩이 → ORB로 묶고 → ANB로 앞 조건에 잇는다
        blocks = [_cond_ld(x, k, tb) for x in c["conds"]]
        return "\n".join([blocks[0]] + [b + "\nORB" for b in blocks[1:]] + ["ANB"])
    return f"AND{c['op']} {c['dev']} " + (c["ref"] if c.get("ref") else f"K{c['value']}")


def _cond_ld(c: dict, k: int, tb: int = T_BASE) -> str:
    """조건 하나를 LD로 시작하는 덩이로('또는'의 갈래)"""
    if c["type"] == "any":               # 덩이 맨 앞의 '또는' — 갈래를 ORB로만 묶는다(뒤에 ANB를 붙이면 앞에 이을 덩이가 없어 스택이 모자란다:
        bl = [_cond_ld(x, k, tb) for x in c["conds"]]          #  '또는' 안의 '모두'가 '또는'으로 시작할 때 래더가 깨졌다)
        return "\n".join([bl[0]] + [b + "\nORB" for b in bl[1:]])
    if c["type"] == "all":
        first, rest = c["conds"][0], c["conds"][1:]
        return "\n".join([_cond_ld(first, k, tb)] + [_cond_il(x, k, tb) for x in rest])
    s = _cond_il(c, k, tb)
    head, _, tail = s.partition(" ")
    return {"AND": "LD", "ANI": "LDI"}.get(head, head.replace("AND", "LD", 1)) + " " + tail


def _has_time(c: dict) -> float | None:
    if c["type"] == "time":
        return c["sec"]
    if c["type"] in ("all", "any"):
        return next((x["sec"] for x in c["conds"] if x["type"] == "time"), None)
    return None


def main_cond(c: dict | None) -> dict | None:
    """'모두(all)' 조건의 대표 하나 — 센서 하나를 기다린다고 보는 곳(아이템 추적·구역·상황판)이 쓴다: 켜짐/꺼짐 → 값 비교 → 시간 순."""
    if not c or c.get("type") not in ("all", "any"):
        return c

    def flat(x):                                             # '또는'·그 안의 '모두'까지 펼친 낱 조건들 — 대표는 늘 장치(또는 시간)가 있는 낱 조건이다
        return [y for s in x.get("conds") or [] for y in flat(s)] if x.get("type") in ("all", "any") else [x]
    subs = flat(c)                                           # (예전엔 '모두'만 풀어, 넘어가는 조건이 '또는'이면 dev가 없는 조건을 돌려줘 상황판이 KeyError로 죽었다)
    for kinds in (("on", "off"), ("cmp",), ("time",)):
        for x in subs:
            if x.get("type") in kinds and not (x.get("type") == "cmp" and str(x.get("dev", "")).upper() in _INTERNAL):
                return x
    return subs[0] if subs else None


_INTERNAL = ({seq_devs(q)["step"] for q in range(LINE_MAX + 1)} | {seq_devs(q)["done"] for q in range(LINE_MAX + 1)}
             | {f"D{D_SORT + s}" for s in range(SORT_MAX)} | __import__("stacker").internal())      # 창고 칸 표(D1000~ — 넣을 칸 · 꺼낼 칸 · 찬 칸 수 …)


def cond_devs(c: dict | None) -> list[str]:
    """조건이 보는 장치들(모두 조건이면 그 안의 것 전부)"""
    if not c:
        return []
    if c.get("type") in ("all", "any"):
        return [d for x in c.get("conds") or [] for d in cond_devs(x)]
    return [c["dev"]] if c.get("dev") else []


def build_il(spec: dict, scene: dict) -> dict:
    """정리된 설계 → {il, names(안쪽 장치 이름), summary}. 순서 회로 — 모듈 설명 참조."""
    dv = devices(scene)
    L, names = [], {M_RUN: "운전 중", D_STEP: "지금 단계 (0 = 시작 지점 대기)", D_COPY: "단계 복사 (스캔 처음 값)", D_DONE: "완료 횟수", M_OFF: "늘 꺼짐 (쓰지 않는 비트)"}
    add = L.append

    # 현장에서 짜는 차례(사용자 2026-12-07: "사람이 … 보고 배워서 실전에서 진짜 써먹을 수 있는 구조"): 공통 → 자동 순서 → 이상 감지 → 출력. 큰 제목을 설명문으로
    def head(t):
        add('NOTE "===== ' + t.replace('"', "'") + ' ====="')
    head("1. 공통 - 운전·정지·모드")
    add('NOTE "운전 시작·정지"')
    if spec["auto_start"]:
        L += [f"LD {M_OFF}", f"ORI {M_OFF}"]
    else:
        L += [f"LD {spec['start_btn']}", f"OR {M_RUN}"]
    if spec["stop_btn"]:
        add(f"{'AND' if spec['stop_nc'] else 'ANI'} {spec['stop_btn']}")
    add(f"OUT {M_RUN}")
    for m in spec.get("modes") or []:                        # 모드 비트 — 줄·규칙보다 먼저(같은 스캔의 입력으로)
        names[m["dev"]] = m["name"]
        add(f'NOTE "모드: {m["name"]}"'.replace('""', '"'))
        w = m["when"]
        if w["type"] == "any":                               # 맨 앞의 '또는'은 갈래를 ORB로만 묶는다(앞에 이을 덩이가 없다)
            bl = [_cond_ld(x, 0) for x in w["conds"]]
            L += [bl[0]] + [b + "\nORB" for b in bl[1:]]
        else:
            L.append(_cond_ld(w, 0))
        add(f"OUT {m['dev']}")

    for s, so in enumerate(spec.get("sorts") or []):          # 분류 지점: 기본값을 넣고, 규칙을 뒤에서부터 덮어쓴다 → 위의 규칙이 이긴다
        reg = sort_reg(s)
        names[reg] = f"분류 결과 {s + 1}" + (f" ({so['name']})" if so["name"] else "") + " — 보낼 곳 번호"
        add(f'NOTE "분류 지점 {s + 1}: {(so["name"] or "").replace(chr(34), chr(39))}"')
        L += [f"LD {M_OFF}", f"ORI {M_OFF}", f"MOV K{so['default']} {reg}"]
        for r in reversed(so["rules"]):
            L += [f"LD {M_RUN}", _cond_il(r["when"], 0), f"MOV K{r['to']} {reg}"]

    tf = float(spec.get("time_factor") or 1.0)
    seqs = [("", spec)] + [(f"줄{n} ", ln) for n, ln in enumerate(spec.get("lines") or [], 1)]     # (설명문 앞에 붙일 말, 그 줄) — 0번이 본 흐름
    plain: dict[str, list[tuple[str, int]]] = {}                                                # 장치 → [(단계 장치, 단계)]
    sorted_terms: dict[str, list[tuple[str, int, dict, int]]] = {}                              # 장치 → [(단계 장치, 단계, 조건, 그 줄의 시간 타이머 바닥)]
    sets_all: list[tuple[str, str, int, dict]] = []
    for q, (tag, sq) in enumerate(seqs):
        dvs = seq_devs(q)
        st_d, cp_d, tb = dvs["step"], dvs["copy"], dvs["t"]
        n = len(sq["steps"])
        if q:
            names.update({st_d: f"병렬 줄 {q} 지금 단계" + (f" ({sq['name']})" if sq.get("name") else ""), cp_d: f"병렬 줄 {q} 단계 복사", dvs["done"]: f"병렬 줄 {q} 완료 횟수"})
        head(f"2. 자동 순서 - {sq.get('name') or f'병렬 줄 {q}'} (단계 {st_d})" if q else f"2. 자동 순서 - 본 흐름 (단계 {st_d})")
        add(f'NOTE "{tag}정지하면 처음 단계로"')
        L += [f"LDI {M_RUN}", f"MOV K0 {st_d}"]
        add(f'NOTE "{tag}단계 복사 - 한 스캔에 한 단계만 넘어가게"')
        L += [f"LD {M_OFF}", f"ORI {M_OFF}", f"MOV {st_d} {cp_d}"]
        for d in (sq.get("start_outs") or []) + (sq.get("idle_outs") or []):   # 시작 지점을 기다리는 동안만 켠다(다음 부품 내보내기 · 앞 컨베이어)
            plain.setdefault(d, []).append((st_d, 0))
        add(f'NOTE "{tag}0단계: 시작 지점 대기"')
        start_il = _cond_il(sq["start_when"], 0).splitlines() if sq.get("start_when") else ([f"AND {sq['start']}"] if sq["start"] else [])
        L += [f"LD {M_RUN}", f"AND= {cp_d} K0"] + start_il + [f"MOV K1 {st_d}"]
        for k, s in enumerate(sq["steps"], 1):
            nxt = k + 1 if k < n else (0 if sq["repeat"] else n + 1)
            title = (s["name"] or f"{k}단계").replace('"', "'")
            sec = _has_time(s["until"])
            if sec is not None:
                add(f'NOTE "{tag}{k}단계 시간: {title}"')
                L += [f"LD {M_RUN}", f"AND= {st_d} K{k}", f"OUT T{tb + k} K{max(1, round(sec * tf * 10))}"]
                names[f"T{tb + k}"] = f"{tag}{k}단계 시간 {sec:g}초" + (f" × {tf:g}" if tf != 1 else "")
            elif s.get("limit"):                                  # 시간 한도: 그 단계 타이머 자리로 재고, 다 되면 이 줄을 0단계로(아래 넘어가기 회로가 같은 스캔이면 그쪽이 이긴다)
                add(f'NOTE "{tag}{k}단계 시간 한도 {s["limit"]:g}초 - 넘으면 처음으로: {title}"')
                L += [f"LD {M_RUN}", f"AND= {st_d} K{k}", f"OUT T{tb + k} K{max(1, round(s['limit'] * tf * 10))}"]
                # 타이머도 같이 푼다(RST) — 안 풀면 시작 조건이 그대로 켜져 있을 때 줄이 곧바로 다시 이 단계로 들어와 다 찬 타이머에 또 걸려
                # 매 스캔 0 ↔ k로 깜빡였다(2026-11-25 Twin-Cell 창고 구역 A: 컨베이어가 30 ms마다 켜졌다 꺼져 팔레트가 곡선 입구에서 비뚤게 끼었다)
                L += [f"LD {M_RUN}", f"AND= {cp_d} K{k}", f"AND T{tb + k}", f"MOV K0 {st_d}", f"RST T{tb + k}"]
                names[f"T{tb + k}"] = f"{tag}{k}단계 시간 한도 {s['limit']:g}초"
            add(f'NOTE "{tag}{k}단계 -> {nxt if nxt <= n else "끝"}: {title}"')
            L += [f"LD {M_RUN}", f"AND= {cp_d} K{k}", _cond_il(s["until"], k, tb), f"MOV K{nxt} {st_d}"]
            for d in s["outs"]:
                plain.setdefault(d, []).append((st_d, k))
            for r in s["sort"]:
                for d in r["outs"]:
                    sorted_terms.setdefault(d, []).append((st_d, k, r["when"], tb))
            sets_all += [(tag, st_d, k, {**x, "_done": dvs["done"]}) for x in s["sets"]]
        if sq["end"]:
            add(f'NOTE "{tag}끝 지점: 완료 횟수"')
            L += [f"LDP {sq['end']}", f"AND {M_RUN}", f"INC {dvs['done']}"]

    # 이상 감지: 한 단계에 STALL_SEC 넘게 머물면 그 줄의 이상 비트 → 모아서 M_ALARM. 설비를 세우지는 않는다(경고등·HMI에 쓴다).
    # 단계가 바뀐 스캔에는 단계 ≠ 단계 복사라 타이머가 풀린다 — 넘어가기 회로들보다 뒤에 있어야 한다.
    head("3. 이상 감지 - 한 단계에 너무 오래 머무름")
    for q, (tag, sq) in enumerate(seqs):
        dvs = seq_devs(q)
        al, t = f"M{M_STALL + q}", f"T{dvs['t'] + T_STALL}"
        who = (sq.get("name") or f"병렬 줄 {q}") if q else "본 흐름"
        names[al], names[t] = f"이상: {who} 멈춤", f"{tag}단계 감시 {STALL_SEC}초"
        add('NOTE "' + f"이상 감지: {who}".replace('"', "'") + '"')
        L += [f"LD {M_RUN}", f"AND<> {dvs['step']} K0", f"AND= {dvs['step']} {dvs['copy']}", f"OUT {t} K{STALL_SEC * 10}", f"LD {t}", f"OUT {al}"]
    names[M_ALARM] = "이상 있음 (어느 줄이든)"
    add('NOTE "이상 모음 - 경고등·HMI용"')
    L += [f"LD M{M_STALL}"] + [f"OR M{M_STALL + q}" for q in range(1, len(seqs))] + [f"OUT {M_ALARM}"]

    # 창고 칸 표(stacker.py): 넣을 칸·꺼낼 칸 고르기 · 잠그기 · 칸에 적기/비우기 — 아날로그 출력(크레인 Target = 잠근 칸)보다 앞에
    if spec.get("stackers"):
        import stacker
        sl, sn = stacker.build_il(spec["stackers"], lambda q: seq_devs(q)["step"], lambda c: _cond_il(c, 0), M_RUN, M_OFF)
        L += sl
        names.update(sn)

    head("4. 출력 - 장치마다 한 곳")
    # 아날로그 출력: 먼저 0, 그 단계에서 값 (같은 스캔에서는 뒤의 MOV가 이긴다)
    set_devs = sorted({x["dev"] for _t, _d, _k, x in sets_all})
    if set_devs:
        zero = [d for d in set_devs if d not in (spec.get("hold_sets") or [])]
        if zero:
            add('NOTE "아날로그 출력: 기본 0"')
            L += [f"LD {M_OFF}", f"ORI {M_OFF}"] + [f"MOV K0 {d}" for d in zero]
        for tag, st_d, k, x in sets_all:
            add(f'NOTE "{tag}{k}단계: {dv["holding_registers"][x["dev"]]} = {x.get("from") or x["value"]}"'.replace('""', '"'))
            L += [f"LD {M_RUN}", f"AND= {st_d} K{k}", (f"MOV {x['from']} {x['dev']}" if x.get("from") else f"+ K{x['value']} {x['_done']} {x['dev']}" if x.get("add_done") else f"MOV K{x['value']} {x['dev']}")]

    # 비트 출력: 장치마다 OUT 하나 — 그 장치를 켜는 모든 줄의 단계를 OR
    run_tags = [d for d, nm in dv["outputs"].items() if nm == RUN_TAG]
    rule_terms: dict[str, list[dict]] = {}
    for r in spec.get("rules") or []:
        for d in r["outs"]:
            rule_terms.setdefault(d, []).append(r["when"])
    feed_devs = {d for q in [spec] + list(spec.get("lines") or []) for d in q.get("start_outs") or []}
    cont = [d for d in spec.get("cont_outs") or [] if d not in spec["always_on"]]
    for d in cont:
        feed_devs.add(d)
        if d not in plain and d not in sorted_terms and d not in rule_terms:
            plain[d] = []                                     # 단계에서 안 쓰는 것도 연속 투입이면 돈다
    if feed_devs:
        names[M_CONT] = "연속 투입 (끄면 한 번에 하나씩)"
        if spec.get("feed_cont"):
            add('NOTE "연속 투입을 늘 켠다"')
            L += [f"LD {M_OFF}", f"ORI {M_OFF}", f"SET {M_CONT}"]
    for d in dv["outputs"]:                                   # 장면의 주소 순
        nm = dv["outputs"][d].replace('"', "'")
        if d in run_tags:
            add(f'NOTE "{nm}: 늘 켜 둔다"')
            L += [f"LD {M_OFF}", f"ORI {M_OFF}", f"OUT {d}"]
            continue
        if d in spec["always_on"]:
            add(f'NOTE "출력 {nm}: 운전 중 늘"')
            L += [f"LD {M_RUN}", f"OUT {d}"]
            continue
        if d not in plain and d not in sorted_terms and d not in rule_terms:
            continue
        add(f'NOTE "출력 {nm}"')
        first = True
        for st_d, k in plain.get(d, []):
            add(f"{'LD' if first else 'OR'}= {st_d} K{k}")
            first = False
        if d in feed_devs:                                    # 연속 투입(M998)이면 단계와 상관없이
            add(f"{'LD' if first else 'OR'} {M_CONT}")
            first = False
        for st_d, k, when, tb in sorted_terms.get(d, []):
            L += [f"LD= {st_d} K{k}", _cond_il(when, k, tb)] + ([] if first else ["ORB"])
            first = False
        for when in rule_terms.get(d, []):                    # 어느 단계에서나: 운전 중 AND 조건
            L += [f"LD {M_RUN}", _cond_il(when, 0)] + ([] if first else ["ORB"])
            first = False
        L += [f"AND {M_RUN}", f"OUT {d}"]
    add("END")
    used = set(spec["always_on"]) | set(plain) | set(sorted_terms) | set(rule_terms) | set(run_tags)
    idle = [f"{d}({dv['outputs'][d]})" for d in dv["outputs"] if d not in used]
    # 늘 켜짐은 특수 릴레이 SM400(현장에서 쓰는 방식) — 안쪽에서는 `LD M999 / ORI M999`로 만들고 여기서 바꾼다
    L = "\n".join(L).replace(f"LD {M_OFF}\nORI {M_OFF}", "LD SM400").split("\n")
    names.pop(M_OFF, None)
    return {"il": "\n".join(L), "names": names, "idle": idle,
            "summary": "공정 설계대로 규칙으로 만든 순서 회로입니다 (AI를 쓰지 않음).\n" + spec_text(spec, scene)
                       + f"\n\n안쪽 장치: {M_RUN} 운전 중 · {D_STEP} 지금 단계 · {D_DONE} 완료 횟수 · T{T_BASE + 1}~ 단계 시간"
                       + ("".join(f"\n병렬 줄 {q}: {seq_devs(q)['step']} 지금 단계 · {seq_devs(q)['done']} 완료 횟수 · T{seq_devs(q)['t'] + 1}~" for q in range(1, len(seqs))))}
