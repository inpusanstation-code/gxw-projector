"""AI 해설 — 학생이 화면을 보며 이해하도록, 지금 앱의 상황을 글로 모아 AI에게 준다.

사용자: "해당 래더의 공정이나 특정 부분, Modbus·OPC 연결 원리, Factory IO 유닛이 작동하는 원리·조건을 연결된 AI가 설명".
- 앱 안(API AI): `Api.tutor_start` → `context()` + `prompts.tutor_system/tutor_task` → 스트리밍.
- 앱 밖(구독 AI — MCP로 붙은 Claude 등): 도구 gxw_explain_context가 같은 글을 주고, gxw_show_explanation이 해설을 앱 화면에 띄운다.

AI가 지어내지 않게 **실제 값만** 준다: 프로그램(스텝 번호), 장치 이름, 지금 값, 연결 상태, 매핑, 장면 파일의 태그.
없는 것은 "없음"이라고 적는다(예: Factory IO 장면을 못 찾음).
"""
from __future__ import annotations

import re

from gxw_ladder.ladder import build_ladder, step_numbers

# 주제: id → (화면 이름, 무엇이 필요한가: rung = 고른 회로, device = 장치 이름)
TOPICS = [
    ("process", "이 래더의 공정 전체", ""),
    ("rung", "고른 회로 설명", "rung"),
    ("detail", "고른 회로 자세히 설명", "rung"),      # 래더 우클릭 → [이 부분 자세히 설명] — 명령 하나하나 · 앞뒤 회로 · 이 장치를 쓰는 다른 곳까지
    ("why", "지금 왜 켜졌나 / 안 켜지나", "rung"),
    ("device", "이 장치는 어디에 쓰이나", "device"),
    ("modbus", "Modbus 연결 원리", ""),
    ("opc", "OPC UA 연결 원리", ""),
    ("factoryio", "Factory IO 부품이 움직이는 원리·조건", ""),
    ("quiz", "이해 확인 문제", ""),
    ("ask", "질문", "question"),          # 주제 단추 없이 바로 묻기 — 상황을 다 모아 준다(화면에 단추로는 안 나온다)
]
TOPIC_IDS = [t[0] for t in TOPICS]
MAX_PROGRAM = 16000          # 프로그램 글이 이보다 길면 가운데를 줄인다(글자 수)

ROLE_KO = {"tcp_client": "Modbus TCP 클라이언트(앱이 Factory IO 같은 서버에 붙는다)", "tcp_server": "Modbus TCP 서버(다른 쪽이 앱에 붙는다)",
           "rtu_master": "Modbus RTU 마스터(직렬 포트)", "rtu_slave": "Modbus RTU 슬레이브(직렬 포트)"}
TABLE_KO = {"inputs": "inputs — 상대의 Discrete Input(센서)을 읽어 PLC 비트로 (FC 02)",
            "outputs": "outputs — PLC 비트를 상대의 Coil(액추에이터)로 쓴다 (FC 15)",
            "input_registers": "input_registers — 상대의 Input Register(아날로그 센서)를 읽어 PLC 워드로 (FC 04)",
            "holding_registers": "holding_registers — PLC 워드를 상대의 Holding Register로 쓴다 (FC 16)"}


def _names(api) -> dict:
    return (api._rt.mapping.get("names") or {}) if api._rt else {}


def _rung_spans(ins) -> list[tuple[int, int]]:
    rungs = build_ladder(ins)
    return [(r.first, rungs[k + 1].first if k + 1 < len(rungs) else len(ins)) for k, r in enumerate(rungs)]


def _span_of(ins, first) -> tuple[int, int] | None:
    for a, b in _rung_spans(ins):
        if a <= int(first) < b:
            return a, b
    return None


def _listing(ins, steps, a, b) -> str:
    return "\n".join(f"{steps[n]:5d}  {ins[n]}" for n in range(a, b))


def _devices(ins, a, b) -> list[str]:
    seen = []
    for n in range(a, b):
        for o in ins[n].operands:
            t = o.text
            if re.fullmatch(r"[XYMLBFSTCDWRZ][0-9A-F]+", t) and t not in seen:      # 상수(K·H·E)·자리 지정·인덱스는 뺀다
                seen.append(t)
    return seen


def _values(api, devs) -> str:
    plc, names, out = api._rt.plc, _names(api), []
    for d in devs:
        try:
            v = plc.read(d)
        except Exception:  # noqa: BLE001 — K4M0·D0Z1 같은 것은 건너뛴다
            continue
        v = ("ON" if v else "OFF") if isinstance(v, bool) else v
        out.append(f"{d} = {v}" + (f"   ({names[d]})" if d in names else ""))
    return "\n".join(out) or "(읽을 수 있는 장치 없음)"


def _program(api) -> str:
    L = api._loaded
    ins = L.instructions
    steps = step_numbers(ins, L.cpu)
    text = _listing(ins, steps, 0, len(ins))
    if len(text) > MAX_PROGRAM:                               # 너무 길면 앞·뒤만 — 줄였다고 적는다
        half = MAX_PROGRAM // 2
        head, tail = text[:half].rsplit("\n", 1)[0], text[-half:].split("\n", 1)[-1]
        text = f"{head}\n   …… (가운데 {len(text) - len(head) - len(tail)}글자 줄임 — 이 부분은 보지 못했다고 말할 것) ……\n{tail}"
    return f"CPU {L.cpu or '모름'}, {steps[-1]}스텝. 왼쪽 숫자는 GX Works2 스텝 번호. NOTE는 회로 설명문.\n{text}"


def _name_table(api, only=None) -> str:
    names = _names(api)
    rows = [f"{d} = {n}" for d, n in names.items() if n and (only is None or d in only)]
    return "\n".join(rows) or "(이름 붙인 장치 없음)"


def _mapping(api) -> str:
    m, names, out = api._rt.mapping, _names(api), []
    for t, label in TABLE_KO.items():
        rows = m.get(t) or {}
        out.append(f"[{label}] {len(rows)}개")
        out += [f"  {d} ↔ 주소 {a}" + (f"   ({names[d]})" if d in names else "") for d, a in list(rows.items())[:60]]
        if len(rows) > 60:
            out.append(f"  … 외 {len(rows) - 60}개")
    return "\n".join(out)


def _plc_state(api) -> str:
    st = api.plc_state()["state"] or {}
    return (f"PLC {'RUN' if st.get('running') else 'STOP'}, 스캔 {st.get('scan')}회, 스캔 시간 {st.get('scan_ms')}ms"
            + (f", 강제 중: {', '.join(st.get('forced') or [])}" if st.get("forced") else ""))


def _modbus(api) -> str:
    s, st = api._settings.get(), api.plc_state()["state"] or {}
    link, srv = st.get("link"), st.get("mbserver")
    out = [f"화면에서 고른 역할: {ROLE_KO.get(s.get('mb_role'), s.get('mb_role'))}",
           f"설정: 상대 주소 {s['fio_host']}:{s['fio_port']}, 유닛 {s['fio_unit']}, 스캔 주기 {s.get('scan_ms')}ms / 서버로 열 주소 {s['mb_srv_host']}:{s['mb_srv_port']}"]
    out.append("마스터 쪽 연결: " + ("꺼짐" if not link else f"{ROLE_KO.get(link['role'], link['role'])} → {link['host']}:{link['port']}, "
                                 f"{'연결됨' if link['connected'] else '연결 안 됨'}" + (f", 오류: {link['error']}" if link.get("error") else "")))
    out.append("서버·슬레이브 쪽: " + ("꺼짐" if not srv else f"{ROLE_KO.get(srv['role'], srv['role'])}, {srv.get('info')}, 받은 요청 {srv.get('requests')}건"
                                + (f", 오류: {srv['error']}" if srv.get("error") else "")))
    return "\n".join(out) + "\n\n[I/O 매핑 — 주소는 0부터]\n" + _mapping(api)


def _opc(api) -> str:
    s, st = api._settings.get(), api.plc_state()["state"] or {}
    o = st.get("opc")
    plc = api._rt.plc.snapshot()
    tags = list(plc["bits"])[:40] + list(plc["words"])[:20]
    return (f"설정: opc.tcp://{s['opc_host']}:{s['opc_port']}\n서버 상태: " + ("꺼짐" if not o else str(o))
            + "\n이 앱이 서버이고 Factory IO(OPC Client DA/UA 드라이버)·SCADA가 클라이언트다. 태그 하나 = PLC 장치 하나. "
              "클라이언트가 쓴 값은 PLC 장치로, PLC 값은 태그로 간다.\n태그가 되는 장치(일부): " + ", ".join(tags))


def _link_line(api) -> str:
    """앱 ↔ Factory IO 연결이 지금 어떤지 한 줄"""
    st = api.plc_state()["state"] or {}
    link, srv, opc = st.get("link"), st.get("mbserver"), st.get("opc")
    parts = []
    if link:
        parts.append(f"Modbus {ROLE_KO.get(link['role'], link['role'])} → {link['host']}:{link['port']} "
                     + ("연결됨" if link["connected"] else "연결 안 됨") + (f" (오류: {link['error']})" if link.get("error") else ""))
    if srv:
        parts.append(f"{ROLE_KO.get(srv['role'], srv['role'])} 켜짐, 받은 요청 {srv.get('requests')}건")
    if opc:
        parts.append(f"OPC UA 서버: {opc}")
    return "앱의 연결: " + ("; ".join(parts) if parts else "꺼짐 — 지금은 Factory IO와 값을 주고받지 않는다(값은 앱 안의 시뮬레이터 값)")


def _factoryio(api) -> str:
    """이 파일에 이어 둔 Factory IO 장면(자동 세팅·새 프로젝트 때 기록) — 없으면 지금 값으로 추정한 장면. 태그마다 PLC 장치와 지금 값"""
    from gxw_ladder import factoryio
    saved = (api._rt.mapping.get("scene") or "") if api._rt else ""
    try:
        sv = factoryio.survey(api._settings.get(), saved or None)
    except Exception as e:  # noqa: BLE001 — 조사가 안 돼도 해설은 한다
        return f"(Factory IO 조사 실패: {type(e).__name__}: {e})\n{_link_line(api)}"
    out = ["Factory IO 프로세스: " + ("켜져 있음" if sv["process"].get("running") else "안 보임"),
           "응답하는 Modbus 서버: " + (f"{sv['server']['host']}:{sv['server']['port']}" if sv.get("server") else "없음"),
           _link_line(api)]
    sc = sv.get("scene")
    if not sc:
        lay = layout_text(api)                                # 장면 폴더에서 못 찾았어도 이 파일에 이어 둔 장면이 읽히면 배치는 준다
        return "\n".join(out) + "\n장면 파일: 찾지 못함 — 부품 이름은 아래 I/O 매핑의 이름만 안다.\n\n" + _mapping(api) + ("\n" + lay if lay else "")
    how = ("이 파일에 이어 둔 장면" if saved and not sv.get("scene_guess")
           else "추정 — 어느 장면이 열려 있는지 Factory IO는 알려 주지 않는다. 자동 세팅에서 장면을 고르면 이 파일에 기록된다")
    out.append(f"장면 파일: {sc.get('name') or sc.get('path')} ({how})")
    if sc.get("description"):
        out.append(f"장면 설명: {sc['description'][:300]}")
    kind = {"inputs": "센서(Discrete Input)", "outputs": "액추에이터(Coil)", "input_registers": "아날로그 센서(Input Register)", "holding_registers": "아날로그 출력(Holding Register)"}
    back = {t: {a: d for d, a in (api._rt.mapping.get(t) or {}).items()} for t in kind}
    for t, label in kind.items():
        rows = sc["tags"].get(t) or []
        out.append(f"[{label}] {len(rows)}개")
        for x in rows[:80]:
            dev = back[t].get(x["addr"])
            out.append(f"  주소 {x['addr']}: {x.get('name')}" + (f" · 부품 {x['part']}" if x.get("part") else "")
                       + (f" · 지금 값 {x['value']}" if x.get("value") is not None else "") + (f" · PLC {dev}" if dev else " · PLC에 안 이어짐"))
    lay = layout_text(api, sc.get("path"))
    if lay:
        out.append(lay)
    return "\n".join(out)


def project_layout(api, path: str | None = None):
    """이 프로젝트에 이어진 장면의 배치(factoryio.read_layout) — 태그의 device를 **이 프로젝트의 매핑에 있는 PLC 장치**로 바꾼다(매핑에 없으면 device = "").
    장면을 못 찾거나 못 읽으면 None."""
    from gxw_ladder import factoryio
    path = path or ((api._rt.mapping.get("scene") or "") if api._rt else "")
    if not path:
        return None
    try:
        lay = factoryio.read_layout(path)
    except Exception:  # noqa: BLE001
        return None
    back = {t: {a: d for d, a in (api._rt.mapping.get(t) or {}).items()} for t in ("inputs", "outputs", "input_registers", "holding_registers")} if api._rt else {}
    opc = {t["name"]: t["dev"] for t in (api._rt.mapping.get("opc_tags") or [])} if api._rt else {}
    for part in lay["parts"]:
        for t in part["tags"]:
            t["device"] = back.get(t["table"], {}).get(t["addr"], "")
        # 이 설비에 달린 PLC 장치 — OPC로 붙는 장면은 Modbus 칸이 없어 태그 이름(opc_tags)으로 찾는다(래더 우클릭 → Factory IO에서 보기)
        part["devs"] = sorted({t["device"] for t in part["tags"] if t["device"]} | {opc[n] for n in part.get("opc") or [] if n in opc})
    lay["path"] = str(path)
    return lay


def layout_text(api, path: str | None = None, limit: int = 170) -> str:
    """설비 배치를 글로 — AI가 '무엇이 무엇 옆에 있는지'를 알게. 위에서 본 좌표(m), 태그가 있는 설비만, 왼쪽에서 오른쪽 순."""
    lay = project_layout(api, path)
    if not lay:
        return ""
    rows = [q for q in lay["parts"] if q["tags"] or q.get("devs")]
    if not rows:
        return ""
    nm = _names(api)
    rows.sort(key=lambda q: (round(q["x"]), q["z"]))
    out = [f"[설비 배치 — 위에서 본 좌표(m): x 오른쪽, z 위쪽. 컨베이어는 '길이·방향'. 가까운 좌표끼리 이웃한 설비다] {len(rows)}개"]
    for q in rows[:limit]:
        tags = ", ".join((t["device"] or f"주소{t['addr']}") + "=" + t["name"].split("|")[-1].strip() for t in q["tags"][:6])
        if not q["tags"]:                                    # OPC로 붙는 장면 — 태그 칸 대신 OPC 항목으로 찾은 장치
            tags = ", ".join(f"{d}={nm.get(d) or '-'}" for d in q["devs"][:8])
        conv = f" 길이 {q['len']:g}m 방향({q['fx']:g},{q['fz']:g})" if q["kind"] == "conveyor" and q["len"] else ""
        out.append(f"  ({q['x']:.1f}, {q['z']:.1f}) {q['group'] or '-'} · {q['prefab']}{conv}: {tags}")
    if len(rows) > limit:
        out.append(f"  … 외 {len(rows) - limit}개")
    return "\n".join(out)


def context(api, topic: str, rung=None, device: str = "", rung_to=None) -> str:
    """주제에 맞는 상황 글. 프로젝트가 없으면 ValueError."""
    if topic not in TOPIC_IDS:
        raise ValueError(f"모르는 주제: {topic} (가능: {', '.join(TOPIC_IDS)})")
    if not api._loaded or not api._rt:
        raise ValueError("먼저 프로젝트를 여세요")
    L = api._loaded
    ins = L.instructions
    steps = step_numbers(ins, L.cpu)
    parts = [("프로젝트", f"{getattr(L, 'path', '') or ''} · CPU {L.cpu or '모름'} · {steps[-1]}스텝 · {_plc_state(api)}")]
    fio = topic not in ("modbus", "opc")                     # 이 파일과 이어진 Factory IO 장면을 바탕으로 답하게 — 원리 주제 말고는 다 붙인다
    if topic in ("rung", "why", "detail"):
        span = _span_of(ins, rung) if rung is not None else None
        if not span:
            raise ValueError("회로를 먼저 눌러 고르세요")
        a, b = span
        last = _span_of(ins, rung_to) if rung_to is not None else None      # 래더에서 여러 회로를 골랐다
        if last:
            a, b = min(a, last[0]), max(b, last[1])
        devs = _devices(ins, a, b)
        parts.append(("고른 회로 (스텝 번호 · 명령)", _listing(ins, steps, a, b)))
        parts.append(("이 회로의 장치 이름", _name_table(api, set(devs))))
        parts.append(("지금 값 (시뮬레이터)", _values(api, devs)))
        wr = ("OUT", "SET", "RST", "PLS", "PLF", "MOV", "INC", "DEC", "INCP", "DECP", "MOVP")
        if topic in ("why", "detail"):                       # 조건을 만드는 다른 회로도 봐야 한다
            writers = [f"{steps[n]:5d}  {ins[n]}" for n in range(len(ins)) if not a <= n < b and ins[n].operands
                       and ins[n].op in wr and ins[n].operands[-1].text in devs][:40]
            parts.append(("이 회로의 장치를 바꾸는 다른 곳", "\n".join(writers) or "(없음 — 입력이거나 이 회로에서만 쓴다)"))
        if topic == "detail":                                # 자세히: 이 회로의 결과를 쓰는 곳 · 앞뒤 회로(흐름 속의 자리)
            rows = []                                        # 장치마다 12곳까지 — 흔한 장치(운전 비트)가 목록을 다 차지하지 않게
            for d in devs:
                uses = [f"{steps[n]} {ins[n]}" for n in range(len(ins)) if not a <= n < b and any(o.text == d for o in ins[n].operands)]
                rows.append(f"{d}: " + ((" / ".join(uses[:12]) + (f" … 외 {len(uses) - 12}곳" if len(uses) > 12 else "")) or "(다른 곳에 없음)"))
            parts.append(("이 회로의 장치가 나오는 다른 곳 (스텝 명령)", "\n".join(rows)))
            pa, nb = _span_of(ins, a - 1) if a > 0 else None, _span_of(ins, b) if b < len(ins) else None
            if pa:
                parts.append(("바로 앞 회로", _listing(ins, steps, *pa)))
            if nb:
                parts.append(("바로 뒤 회로", _listing(ins, steps, *nb)))
    elif topic == "device":
        d = str(device or "").strip().upper()
        if not d:
            raise ValueError("장치 이름을 적으세요 (예: X0, Y20, D100)")
        uses = [f"{steps[n]:5d}  {ins[n]}" for n in range(len(ins)) if any(o.text == d for o in ins[n].operands)]
        parts.append(("장치", f"{d}" + (f" = {_names(api)[d]}" if d in _names(api) else "")))
        parts.append(("지금 값", _values(api, [d])))
        parts.append((f"{d}가 나오는 명령 ({len(uses)}곳)", "\n".join(uses[:80]) or "(프로그램에 없음)"))
        for t, label in TABLE_KO.items():
            if d in (api._rt.mapping.get(t) or {}):
                parts.append(("I/O 매핑", f"{label}: {d} ↔ 주소 {api._rt.mapping[t][d]}"))
    elif topic == "modbus":
        parts.append(("Modbus 연결 (지금 상태)", _modbus(api)))
    elif topic == "opc":
        parts.append(("OPC UA (지금 상태)", _opc(api)))
    elif topic == "factoryio":
        parts.append(("Factory IO (이 PC에서 조사한 것)", _factoryio(api)))
        parts.append(("프로그램", _program(api)))
        parts.append(("장치 이름", _name_table(api)))
        fio = False
    else:                                                    # process · quiz · ask
        parts.append(("프로그램", _program(api)))
        parts.append(("장치 이름", _name_table(api)))
        parts.append(("I/O 매핑", _mapping(api)))
    if fio:
        parts.append(("Factory IO — 이 파일과 이어진 장면 (태그 · PLC 장치 · 지금 값)", _factoryio(api)))
    rec = getattr(api, "_rec", None)
    if rec is not None and topic in ("why", "ask", "process", "rung", "detail"):    # 실제로 일어난 일 — 공장이 돌고 있으면 그 흐름을 짚어 설명할 수 있다
        parts.append(("최근 기록 — 장치가 바뀐 순간 (40초)", rec.text(seconds=40, limit=120)))
    return "\n\n".join(f"[{k}]\n{v}" for k, v in parts)
