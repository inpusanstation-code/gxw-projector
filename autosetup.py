"""자동 세팅: 이 PC의 상황을 조사해 연결 방식·설정·I/O 매핑 안을 만든다 (사용자가 보고 [적용]을 눌러야 바뀐다).

순서: survey(조사) → rule_plan(규칙으로 만든 기본 안 — AI 없이도 됨) → ai_plan(AI 연결이 되면 다듬은 안) → clean(검사) → 화면에서 확인 → app.Api.auto_setup_apply.
AI에게는 조사 결과·프로그램·사용자가 적어 준 상황(Factory IO 태그 목록 등)만 보낸다. API 키 같은 비밀은 보내지 않는다.
AI가 지어낸 주소가 들어가지 않게: Factory IO의 태그 이름·번호는 Modbus로 알 수 없으므로, 사용자가 적어 주지 않은 것은 자동 순서를 그대로 두고 questions에 적게 한다.
"""
from __future__ import annotations

import json

import prompts
from mcp_server import SETTING_KEYS

ROLES = ("tcp_client", "tcp_server", "rtu_master", "rtu_slave", "opc", "none")
TABLES = ("inputs", "outputs", "input_registers", "holding_registers")
ROLE_KO = {"tcp_client": "Modbus TCP 클라이언트 (Factory IO에 붙기)", "tcp_server": "Modbus TCP 서버 (상대가 이 앱에 붙음)",
           "rtu_master": "Modbus RTU 마스터", "rtu_slave": "Modbus RTU 슬레이브", "opc": "OPC UA 서버", "none": "연결 안 함"}


def survey(control) -> dict:
    """조사: 프로젝트·지금 매핑·자동 매핑·PC 상황(열린 포트, Modbus 응답, 직렬 포트)·연결 설정. control = mcp_server.Control"""
    api = control.api
    st = control.gxw_status({})
    m = control.gxw_get_mapping({})
    return {"project": st["project"], "connections": {k: st.get(k) for k in ("modbus_master", "modbus_server", "opc")},
            "mapping": {k: m[k] for k in (*TABLES, "names")}, "mapping_saved": m["saved"], "auto_mapping": m["auto"],
            "probe": control.gxw_probe({}), "settings": control.gxw_get_settings({}),
            "program": control.gxw_program({"format": "il"}).splitlines()[:400], "cpu": api._loaded.cpu}


def rule_plan(s: dict) -> dict:
    """AI 없이: 응답하는 Modbus 서버가 있으면 거기에 클라이언트로, 없으면 연결은 그대로 두고 무엇을 켜야 하는지 알려 준다"""
    live = [t for t in s["probe"]["tcp"] if isinstance(t.get("modbus"), dict)]
    reasons, questions, settings, role = [], [], {}, "none"
    if live:
        t = live[0]
        role = "tcp_client"
        settings = {"mb_master": "tcp", "fio_host": t["host"], "fio_port": t["port"]}
        reasons.append(f"{t['host']}:{t['port']}에서 Modbus 서버가 응답합니다 → 이 앱이 클라이언트로 붙습니다 (Factory IO의 'Modbus TCP/IP Server' 드라이버).")
        on = [i for i, v in enumerate(t["modbus"]["discrete_inputs_0_15"]) if v]
        if on:
            reasons.append(f"그 서버의 센서(Discrete Input) 중 지금 켜져 있는 칸: {on}")
    else:
        opened = [f"{t['host']}:{t['port']}" for t in s["probe"]["tcp"] if t["open"]]
        reasons.append("응답하는 Modbus 서버를 찾지 못했습니다" + (f" (열려 있는 포트: {', '.join(opened)})" if opened else "") + ".")
        questions.append("Factory IO에서 FILE → DRIVERS → 'Modbus TCP/IP Server'를 고르고 ▶ 한 뒤 다시 조사하세요. "
                         "Factory IO를 'Modbus TCP/IP Client'로 쓰려면 이 앱의 Modbus 역할을 'TCP 서버'로 켜면 됩니다.")
        if s["probe"]["serial_ports"]:
            questions.append("직렬 포트가 있습니다(" + ", ".join(p["port"] for p in s["probe"]["serial_ports"]) + ") — RTU 장비를 쓰려면 어느 포트·속도인지 적어 주세요.")
    mapping = {k: dict(s["mapping"].get(k) or {}) for k in (*TABLES, "names")}
    reasons.append("I/O 매핑은 " + ("저장해 둔 것을 그대로 둡니다." if s["mapping_saved"] else "프로그램이 쓰는 장치 순서대로 0번부터 채운 것입니다(X → 센서 칸, Y → 액추에이터 칸)."))
    questions.append("Factory IO의 어느 태그가 몇 번 칸인지는 Modbus로 알 수 없습니다 — Factory IO의 드라이버 화면에서 태그를 같은 번호 칸에 끌어다 놓거나, 태그 목록을 위 칸에 적고 다시 조사하세요.")
    return {"source": "rule", "summary": "규칙으로 만든 안: " + ROLE_KO[role], "role": role, "settings": settings, "mapping": mapping,
            "reasons": reasons, "questions": questions}


# 프롬프트는 prompts.AUTOSETUP_SYSTEM


def ai_plan(llm, s: dict, hint: str, base: dict) -> dict:
    user = json.dumps({"ALLOWED_SETTINGS": sorted(SETTING_KEYS), "SURVEY": s, "BASE_PLAN": {k: base[k] for k in ("role", "settings", "mapping")},
                       "USER_NOTES": hint or "(없음)"}, ensure_ascii=False)
    out = llm.chat_json(prompts.AUTOSETUP_SYSTEM, user, max_tokens=2500, temperature=0.2, timeout=120)
    plan = clean(out, s, base)
    plan["source"] = "ai"
    return plan


def clean(p: dict, s: dict, base: dict) -> dict:
    """AI가 준 안을 검사: 모르는 설정 키·잘못된 장치·주소는 빼고, 빠진 표는 기본 안으로 채운다"""
    from gxw_ladder.plc import parse_dev
    get = p.get if hasattr(p, "get") else (lambda k, d=None: d)
    role = get("role") if get("role") in ROLES else base["role"]
    settings = {k: v for k, v in (get("settings") or {}).items() if k in SETTING_KEYS and isinstance(v, (str, int, float, bool))}
    dropped = []
    src = get("mapping") if isinstance(get("mapping"), dict) else {}
    mapping = {}
    for t in TABLES:
        table = src.get(t)
        if not isinstance(table, dict):
            mapping[t] = dict(base["mapping"][t])
            continue
        mapping[t] = {}
        for dev, addr in table.items():
            dev = str(dev).strip().upper()
            try:
                parse_dev(dev)
                addr = int(addr)
                if not 0 <= addr <= 65535:
                    raise ValueError
            except (ValueError, TypeError):
                dropped.append(f"{t}: {dev} → {addr}")
                continue
            mapping[t][dev] = addr
    names = src.get("names") if isinstance(src.get("names"), dict) else {}
    mapping["names"] = {**base["mapping"]["names"], **{str(k).upper(): str(v)[:40] for k, v in names.items() if str(v).strip()}}
    reasons = [str(x) for x in (get("reasons") or []) if str(x).strip()][:12]
    questions = [str(x) for x in (get("questions") or []) if str(x).strip()][:8]
    if dropped:
        reasons.append("읽을 수 없어 뺀 칸: " + ", ".join(dropped[:8]))
    if role == "tcp_client" and not any(isinstance(t.get("modbus"), dict) for t in s["probe"]["tcp"]) and "fio_host" not in settings:
        questions.append("조사에서는 응답하는 Modbus 서버가 없었습니다 — 적용 후 연결이 안 되면 Factory IO의 드라이버가 켜져 있는지 확인하세요.")
    return {"source": "rule", "summary": str(get("summary") or base["summary"])[:200], "role": role, "settings": settings, "mapping": mapping,
            "reasons": reasons, "questions": questions}


def diff(s: dict, plan: dict) -> dict:
    """화면에 보여 줄 '무엇이 바뀌나': 설정과 매핑 칸마다 지금 값 → 새 값"""
    cur_s = s["settings"]
    settings = [{"key": k, "old": cur_s.get(k), "new": v} for k, v in plan["settings"].items() if cur_s.get(k) != v]
    rows = []
    for t in TABLES:
        old, new = s["mapping"].get(t) or {}, plan["mapping"][t]
        for dev in sorted(set(old) | set(new)):
            if old.get(dev) != new.get(dev):
                rows.append({"table": t, "dev": dev, "old": old.get(dev), "new": new.get(dev)})
    old_n, new_n = s["mapping"].get("names") or {}, plan["mapping"]["names"]
    names = [{"dev": d, "old": old_n.get(d, ""), "new": new_n.get(d, "")} for d in sorted(set(old_n) | set(new_n)) if old_n.get(d, "") != new_n.get(d, "")]
    return {"settings": settings, "mapping": rows, "names": names}
