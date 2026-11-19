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
  note(자유 설명 — AI로 만들 때만 쓴다)

`build_il` = 규칙으로(AI 없이): 단계 번호 D200 하나로 도는 순서 회로. 스캔 처음에 D201로 복사해 두고 넘어가는 조건은 D201로 본다(한 스캔에 한 단계만).
  M0 운전 중 · D200 지금 단계(0 = 시작 지점 대기) · D201 복사 · D210 완료 횟수 · T(100+k) k단계 시간 · M999 늘 꺼진 비트(늘 켜짐을 만드는 데)
  출력은 장치마다 OUT 하나: 그 장치를 켜는 단계들을 OR로 묶는다. 같은 설계면 늘 같은 래더 — tests/test_flowgen.py가 시뮬레이터로 돌려 본다.
`spec_text` = 같은 설계를 글로(AI로 만들 때 [사용자가 정한 공정]으로 준다).
"""
from __future__ import annotations

OPS = ("=", "<>", ">", ">=", "<", "<=")
RUN_TAG = "FACTORY I/O (Run)"
M_RUN, D_STEP, D_COPY, D_DONE, M_OFF, T_BASE = "M0", "D200", "D201", "D210", "M999", 100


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
        if d not in dv["input_registers"]:
            raise SpecError(f"{where}: 아날로그 센서 '{d or '없음'}'는 이 장면에 없습니다")
        if op not in OPS:
            raise SpecError(f"{where}: 비교는 {' '.join(OPS)} 가운데 하나")
        try:
            v = int(c.get("value"))
        except (TypeError, ValueError):
            raise SpecError(f"{where}: 비교할 값을 적으세요") from None
        if not -32768 <= v <= 32767:
            raise SpecError(f"{where}: 값은 -32768~32767")
        return {"type": "cmp", "dev": d, "op": op, "value": v}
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
           "note": str(spec.get("note") or "")[:3000], "steps": []}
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
    steps = spec.get("steps") or []
    if not steps:
        raise SpecError("흐름에 단계를 하나 이상 넣으세요")
    if len(steps) > 60:
        raise SpecError("단계는 60개까지")
    for k, s in enumerate(steps, 1):
        where = f"{k}단계"
        st = {"name": str(s.get("name") or "")[:40], "outs": _outs(s.get("outs"), dv, where), "sets": [], "sort": []}
        for x in s.get("sets") or []:
            d = str(x.get("dev") or "").upper()
            if not d:
                continue
            if d not in dv["holding_registers"]:
                raise SpecError(f"{where}: 아날로그 출력 '{d}'는 이 장면에 없습니다")
            try:
                v = int(x.get("value"))
            except (TypeError, ValueError):
                raise SpecError(f"{where}: {d}에 넣을 값을 적으세요") from None
            if not -32768 <= v <= 32767:
                raise SpecError(f"{where}: {d}의 값은 -32768~32767")
            st["sets"].append({"dev": d, "value": v})
        st["until"] = _cond(s.get("until"), dv, f"{where} 넘어가는 조건", True)
        if st["until"] is None:
            raise SpecError(f"{where}: 다음 단계로 넘어가는 조건을 정하세요")
        for j, r in enumerate(s.get("sort") or [], 1):
            when = _cond(r.get("when"), dv, f"{where} 분류 {j}", False)
            ro = _outs(r.get("outs"), dv, f"{where} 분류 {j}")
            if when and ro:
                st["sort"].append({"when": when, "outs": ro})
            elif when or ro:
                raise SpecError(f"{where} 분류 {j}: 조건과 켤 설비를 둘 다 정하세요")
        out["steps"].append(st)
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
    for r in spec.get("rules") or []:
        out.append(f"운전 중 늘 보는 분류: {_cond_text(r['when'], names)} {', '.join(nm(d) for d in r['outs'])}을 켠다(어느 단계에서나)")
    out.append("시작 지점: " + (f"{nm(spec['start'])}에 부품이 오면 한 사이클을 시작한다(그때까지 0단계에서 기다린다)" if spec["start"] else "따로 없음 — 운전하면 바로 1단계"))
    for k, s in enumerate(spec["steps"], 1):
        line = f"{k}단계" + (f" [{s['name']}]" if s["name"] else "") + ": "
        acts = [nm(d) for d in s["outs"]] + [f"{nm(x['dev'])} = {x['value']}" for x in s["sets"]]
        line += ("켜는 것 " + ", ".join(acts) if acts else "아무것도 켜지 않고 기다림")
        line += f" → {_cond_text(s['until'], names)} 다음 단계"
        out.append(line)
        for r in s["sort"]:
            out.append(f"    분류: {_cond_text(r['when'], names)} {', '.join(nm(d) for d in r['outs'])}을 켠다")
    out.append("끝 지점: " + (f"{nm(spec['end'])}가 켜질 때마다 완료 횟수를 센다" if spec["end"] else "따로 없음"))
    out.append("마지막 단계 뒤: " + ("처음(시작 지점 대기)으로 돌아가 되풀이한다" if spec["repeat"] else "거기서 멈춘다(다시 시작 버튼을 눌러야 한다)"))
    if spec["note"]:
        out.append("추가 설명: " + spec["note"])
    return "\n".join(out)


# ---------------------------------------------------------------- 규칙으로 래더 만들기
def _cond_il(c: dict, k: int) -> str:
    """조건 하나를 직렬 접점으로 (앞에 이미 LD가 있다)"""
    if c["type"] == "on":
        return f"AND {c['dev']}"
    if c["type"] == "off":
        return f"ANI {c['dev']}"
    if c["type"] == "time":
        return f"AND T{T_BASE + k}"
    return f"AND{c['op']} {c['dev']} K{c['value']}"


def build_il(spec: dict, scene: dict) -> dict:
    """정리된 설계 → {il, names(안쪽 장치 이름), summary}. 순서 회로 — 모듈 설명 참조."""
    dv = devices(scene)
    n = len(spec["steps"])
    L, names = [], {M_RUN: "운전 중", D_STEP: "지금 단계 (0 = 시작 지점 대기)", D_COPY: "단계 복사 (스캔 처음 값)", D_DONE: "완료 횟수", M_OFF: "늘 꺼짐 (쓰지 않는 비트)"}
    add = L.append

    add('NOTE "운전 시작·정지"')
    if spec["auto_start"]:
        L += [f"LD {M_OFF}", f"ORI {M_OFF}"]
    else:
        L += [f"LD {spec['start_btn']}", f"OR {M_RUN}"]
    if spec["stop_btn"]:
        add(f"{'AND' if spec['stop_nc'] else 'ANI'} {spec['stop_btn']}")
    add(f"OUT {M_RUN}")

    add('NOTE "정지하면 처음 단계로"')
    L += [f"LDI {M_RUN}", f"MOV K0 {D_STEP}"]
    add('NOTE "단계 복사 - 한 스캔에 한 단계만 넘어가게"')
    L += [f"LD {M_OFF}", f"ORI {M_OFF}", f"MOV {D_STEP} {D_COPY}"]

    add('NOTE "0단계: 시작 지점 대기"')
    L += [f"LD {M_RUN}", f"AND= {D_COPY} K0"] + ([f"AND {spec['start']}"] if spec["start"] else []) + [f"MOV K1 {D_STEP}"]

    for k, s in enumerate(spec["steps"], 1):
        nxt = k + 1 if k < n else (0 if spec["repeat"] else n + 1)
        title = (s["name"] or f"{k}단계").replace('"', "'")
        if s["until"]["type"] == "time":
            add(f'NOTE "{k}단계 시간: {title}"')
            L += [f"LD {M_RUN}", f"AND= {D_STEP} K{k}", f"OUT T{T_BASE + k} K{max(1, round(s['until']['sec'] * 10))}"]
            names[f"T{T_BASE + k}"] = f"{k}단계 시간 {s['until']['sec']:g}초"
        add(f'NOTE "{k}단계 -> {nxt if nxt <= n else "끝"}: {title}"')
        L += [f"LD {M_RUN}", f"AND= {D_COPY} K{k}", _cond_il(s["until"], k), f"MOV K{nxt} {D_STEP}"]

    if spec["end"]:
        add('NOTE "끝 지점: 완료 횟수"')
        L += [f"LDP {spec['end']}", f"AND {M_RUN}", f"INC {D_DONE}"]

    # 아날로그 출력: 먼저 0, 그 단계에서 값 (같은 스캔에서는 뒤의 MOV가 이긴다)
    set_devs = sorted({x["dev"] for s in spec["steps"] for x in s["sets"]})
    if set_devs:
        add('NOTE "아날로그 출력: 기본 0"')
        L += [f"LD {M_OFF}", f"ORI {M_OFF}"] + [f"MOV K0 {d}" for d in set_devs]
        for k, s in enumerate(spec["steps"], 1):
            for x in s["sets"]:
                add(f'NOTE "{k}단계: {dv["holding_registers"][x["dev"]]} = {x["value"]}"'.replace('""', '"'))
                L += [f"LD {M_RUN}", f"AND= {D_STEP} K{k}", f"MOV K{x['value']} {x['dev']}"]

    # 비트 출력: 장치마다 OUT 하나
    run_tags = [d for d, nm in dv["outputs"].items() if nm == RUN_TAG]
    plain: dict[str, list[int]] = {}
    sorted_terms: dict[str, list[tuple[int, dict]]] = {}
    for k, s in enumerate(spec["steps"], 1):
        for d in s["outs"]:
            plain.setdefault(d, []).append(k)
        for r in s["sort"]:
            for d in r["outs"]:
                sorted_terms.setdefault(d, []).append((k, r["when"]))
    rule_terms: dict[str, list[dict]] = {}
    for r in spec.get("rules") or []:
        for d in r["outs"]:
            rule_terms.setdefault(d, []).append(r["when"])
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
        for k in plain.get(d, []):
            add(f"{'LD' if first else 'OR'}= {D_STEP} K{k}")
            first = False
        for k, when in sorted_terms.get(d, []):
            L += [f"LD= {D_STEP} K{k}", _cond_il(when, k)] + ([] if first else ["ORB"])
            first = False
        for when in rule_terms.get(d, []):                    # 어느 단계에서나: 운전 중 AND 조건
            L += [f"LD {M_RUN}", _cond_il(when, 0)] + ([] if first else ["ORB"])
            first = False
        L += [f"AND {M_RUN}", f"OUT {d}"]
    add("END")
    used = set(spec["always_on"]) | set(plain) | set(sorted_terms) | set(rule_terms) | set(run_tags)
    idle = [f"{d}({dv['outputs'][d]})" for d in dv["outputs"] if d not in used]
    return {"il": "\n".join(L), "names": names, "idle": idle,
            "summary": "공정 설계대로 규칙으로 만든 순서 회로입니다 (AI를 쓰지 않음).\n" + spec_text(spec, scene)
                       + f"\n\n안쪽 장치: {M_RUN} 운전 중 · {D_STEP} 지금 단계 · {D_DONE} 완료 횟수 · T{T_BASE + 1}~ 단계 시간"}
