"""자동 세팅: 이 PC의 상황을 조사해 연결 방식·설정·I/O 매핑 안을 만든다 (사용자가 보고 [적용]을 눌러야 바뀐다).

순서: survey(조사) → rule_plan(규칙으로 만든 기본 안 — AI 없이도 됨) → ai_plan(AI 연결이 되면 다듬은 안) → clean(검사) → 화면에서 확인 → app.Api.auto_setup_apply.
Factory IO는 gxw_ladder.factoryio가 조사한다: 프로세스가 연 포트(502가 아닐 수 있다), 장면 파일의 태그 이름·주소. 어느 장면이 열려 있는지는 추정이라
후보가 여럿이면 plan["choices"]로 사용자가 고르게 한다(매핑 방식도). 고른 값은 chosen으로 다시 survey·rule_plan에 들어온다.
AI에게는 조사 결과·프로그램·장면의 태그·사용자가 적어 준 상황만 보낸다. API 키 같은 비밀은 보내지 않는다.
AI가 지어낸 주소가 들어가지 않게: 태그는 장면 파일에서 읽은 것만 주고, 장면에 없는 주소로 이은 칸은 clean이 questions에 적는다.
"""
from __future__ import annotations

import json

import prompts
from mcp_server import SETTING_KEYS

ROLES = ("tcp_client", "tcp_server", "rtu_master", "rtu_slave", "opc", "none")
TABLES = ("inputs", "outputs", "input_registers", "holding_registers")
ROLE_KO = {"tcp_client": "Modbus TCP 클라이언트 (Factory IO에 붙기)", "tcp_server": "Modbus TCP 서버 (상대가 이 앱에 붙음)",
           "rtu_master": "Modbus RTU 마스터", "rtu_slave": "Modbus RTU 슬레이브", "opc": "OPC UA 서버", "none": "연결 안 함"}


MAP_MODES = {"keep": "지금 매핑 그대로", "address": "장치 번호 = Factory IO 주소 (X n → 센서 n, Y(20+n) → 액추에이터 n)",
             "order": "프로그램이 쓰는 장치 순서대로 0번부터"}


def survey(control, chosen: dict | None = None) -> dict:
    """조사: 프로젝트·지금 매핑·자동 매핑·PC 상황(열린 포트, Modbus 응답, 직렬 포트)·Factory IO(포트, 장면 후보, 고른 장면의 태그)·연결 설정.
    control = mcp_server.Control, chosen = 사용자가 고른 선택지({"scene": 경로, "mapping": 방식})"""
    from gxw_ladder import factoryio
    api = control.api
    st = control.gxw_status({})
    m = control.gxw_get_mapping({})
    settings = control.gxw_get_settings({})
    return {"project": st["project"], "connections": {k: st.get(k) for k in ("modbus_master", "modbus_server", "opc")},
            "mapping": {k: m[k] for k in (*TABLES, "names")}, "mapping_saved": m["saved"], "auto_mapping": m["auto"],
            "probe": control.gxw_probe({}), "settings": settings,
            "factoryio": factoryio.survey(settings, (chosen or {}).get("scene") or None),
            "program": control.gxw_program({"format": "il"}).splitlines()[:400], "cpu": api._loaded.cpu}


def _address_mapping(s: dict, scene: dict) -> tuple[dict, list[str]]:
    """'장치 번호 = 주소' 방식: 장면의 태그를 모두 옮기고, 프로그램이 쓰는데 장면에 없는 장치를 알려 준다"""
    from gxw_ladder import factoryio
    mapping = factoryio.scene_mapping(scene)
    missing = sorted(d for t in ("inputs", "outputs") for d in s["auto_mapping"].get(t, {}) if d[0] in "XY" and d not in mapping[t])
    return mapping, missing


def _tag_names(mapping: dict, scene: dict) -> dict:
    """매핑된 주소에 장면의 어느 태그가 있는지 → 장치 이름(메모). 사용자가 이미 적은 이름은 건드리지 않는다"""
    at = {t: {x["addr"]: x["name"] for x in scene["tags"][t]} for t in TABLES}
    return {dev: at[t][addr] for t in TABLES for dev, addr in mapping[t].items() if addr in at[t]}


def rule_plan(s: dict, chosen: dict | None = None) -> dict:
    """AI 없이: 응답하는 Modbus 서버(Factory IO가 연 포트부터)가 있으면 거기에 클라이언트로, 장면 파일이 있으면 그 태그로 매핑·이름.
    없으면 연결은 그대로 두고 무엇을 켜야 하는지 알려 준다. 정할 수 없는 것은 choices(사용자가 고르는 선택지)로 낸다."""
    chosen = dict(chosen or {})
    fio = s.get("factoryio") or {}
    scene, scenes = fio.get("scene"), fio.get("scenes") or []
    live = [t for t in s["probe"]["tcp"] if isinstance(t.get("modbus"), dict)]
    reasons, questions, settings, role, choices = [], [], {}, "none", []
    if live:
        t = next((x for x in live if fio.get("server") and (x["host"], x["port"]) == (fio["server"]["host"], fio["server"]["port"])), live[0])
        role = "tcp_client"
        settings = {"mb_master": "tcp", "fio_host": t["host"], "fio_port": t["port"]}
        own = any(p["port"] == t["port"] for p in (fio.get("process") or {}).get("ports", []))
        reasons.append(f"{t['host']}:{t['port']}에서 Modbus 서버가 응답합니다" + (" (Factory IO 프로세스가 연 포트)" if own else "")
                       + " → 이 앱이 클라이언트로 붙습니다 (Factory IO의 'Modbus TCP/IP Server' 드라이버).")
        on = [i for i, v in enumerate(t["modbus"]["discrete_inputs_0_15"]) if v]
        if on:
            reasons.append(f"그 서버의 센서(Discrete Input) 중 지금 켜져 있는 칸: {on}")
    else:
        opened = [f"{t['host']}:{t['port']}" for t in s["probe"]["tcp"] if t["open"]]
        reasons.append("응답하는 Modbus 서버를 찾지 못했습니다" + (f" (열려 있는 포트: {', '.join(opened)})" if opened else "") + ".")
        questions.append(("Factory IO는 켜져 있지만 Modbus 서버가 열려 있지 않습니다 — " if (fio.get("process") or {}).get("running") else "")
                         + "Factory IO에서 FILE → DRIVERS → 'Modbus TCP/IP Server'를 고르고 CONNECT 한 뒤 다시 조사하세요. "
                         "Factory IO를 'Modbus TCP/IP Client'로 쓰려면 이 앱의 Modbus 역할을 'TCP 서버'로 켜면 됩니다.")
        if s["probe"]["serial_ports"]:
            questions.append("직렬 포트가 있습니다(" + ", ".join(p["port"] for p in s["probe"]["serial_ports"]) + ") — RTU 장비를 쓰려면 어느 포트·속도인지 적어 주세요.")

    mapping = {k: dict(s["mapping"].get(k) or {}) for k in (*TABLES, "names")}
    if not scene:
        reasons.append("I/O 매핑은 " + ("저장해 둔 것을 그대로 둡니다." if s["mapping_saved"] else "프로그램이 쓰는 장치 순서대로 0번부터 채운 것입니다(X → 센서 칸, Y → 액추에이터 칸)."))
        questions.append("Factory IO 장면 파일(문서\\Factory IO\\My Scenes)을 찾지 못해 태그 이름을 알 수 없습니다 — Factory IO의 드라이버 화면에서 태그를 같은 번호 칸에 끌어다 놓거나, 태그 목록을 위 칸에 적고 다시 조사하세요.")
    else:
        fits = [x for x in scenes if x["modbus_server"] and x["fits"] is not False]
        opts = [{"value": x["path"], "label": x["name"],
                 "hint": f"센서 {x['counts']['inputs']} · 액추에이터 {x['counts']['outputs']}" + ("" if x["fits"] is not False else " · 지금 값과 안 맞음")}
                for x in scenes if x["modbus_server"]][:12]
        if len(opts) > 1:
            choices.append({"id": "scene", "label": "Factory IO에 열려 있는 장면", "value": scene["path"], "options": opts})
        reasons.append(f"장면 파일 '{scene['name']}'에서 태그 이름과 주소를 읽었습니다 (센서 {scene['counts']['inputs']}, 액추에이터 {scene['counts']['outputs']}, "
                       f"아날로그 {scene['counts']['input_registers']}+{scene['counts']['holding_registers']}).")
        if fio.get("scene_guess") and len(fits) > 1:
            questions.append(f"어느 장면이 열려 있는지는 Factory IO가 알려 주지 않습니다 — 지금 값과 맞는 장면이 {len(fits)}개라 가장 그럴듯한 '{scene['name']}'으로 골랐습니다. 다르면 위에서 고르세요.")
        addr_map, missing = _address_mapping(s, scene)
        mode = chosen.get("mapping")
        if mode not in MAP_MODES:
            mode = "keep" if s["mapping_saved"] else ("address" if not missing else "order")
        choices.append({"id": "mapping", "label": "I/O 매핑 방식", "value": mode,
                        "options": [{"value": k, "label": v, "hint": (f"프로그램의 {', '.join(missing[:6])}이(가) 장면에 없음" if k == "address" and missing else "")}
                                    for k, v in MAP_MODES.items() if k != "keep" or s["mapping_saved"]]})
        if mode == "address":
            mapping = {**addr_map, "names": {**addr_map["names"], **mapping["names"]}}
            reasons.append("I/O 매핑: 장치 번호를 Factory IO 주소로 봅니다 (X n → 센서 n번, Y(20+n) → 액추에이터 n번, D n → 아날로그 센서 n번, D(100+n) → 아날로그 출력 n번)."
                           + (f" 프로그램이 쓰는 {', '.join(missing[:8])}은(는) 장면에 없어 연결되지 않습니다." if missing else ""))
        else:
            if mode == "order":
                mapping = {**{t: dict(s["auto_mapping"].get(t) or {}) for t in TABLES}, "names": mapping["names"]}
            mapping["names"] = {**_tag_names(mapping, scene), **mapping["names"]}
            reasons.append("I/O 매핑: " + ("저장해 둔 것을 그대로 둡니다" if mode == "keep" else "프로그램이 쓰는 장치 순서대로 0번부터 채웁니다")
                           + " — 각 장치의 이름은 그 주소에 있는 장면의 태그로 채웠습니다.")
            questions.append("프로그램의 장치가 이름에 적힌 태그와 맞는지 보세요 — 다르면 매핑 방식을 바꾸거나 I/O 화면에서 주소를 고치세요.")
        for n in scene.get("notes") or []:
            questions.append(n)
    return {"source": "rule", "summary": "규칙으로 만든 안: " + ROLE_KO[role] + (f" · 장면 '{scene['name']}'" if scene else ""), "role": role,
            "settings": settings, "mapping": mapping, "reasons": reasons, "questions": questions, "choices": choices,
            "chosen": {c["id"]: c["value"] for c in choices}}


# 프롬프트는 prompts.AUTOSETUP_SYSTEM


def ai_plan(llm, s: dict, hint: str, base: dict) -> dict:
    scene = (s.get("factoryio") or {}).get("scene")
    tags = {t: [{"addr": x["addr"], "name": x["name"], "part": x["part"]} for x in scene["tags"][t]] for t in TABLES} if scene else None
    slim = {k: v for k, v in s.items() if k != "factoryio"}                     # 장면 후보 목록·경로는 보내지 않는다(태그만)
    user = json.dumps({"ALLOWED_SETTINGS": sorted(SETTING_KEYS), "SURVEY": slim, "FACTORYIO_TAGS": tags or "(장면 파일을 찾지 못함)",
                       "BASE_PLAN": {k: base[k] for k in ("role", "settings", "mapping")}, "USER_NOTES": hint or "(없음)"}, ensure_ascii=False)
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
    scene = (s.get("factoryio") or {}).get("scene")
    if scene:                                                # 장면에 없는 주소로 보낸 칸은 알려 준다(지어낸 주소일 수 있다)
        have = {t: {x["addr"] for x in scene["tags"][t]} for t in TABLES}
        off = [f"{dev}→{addr}" for t in TABLES for dev, addr in mapping[t].items() if addr not in have[t]]
        if off:
            questions.append(f"장면 '{scene['name']}'에 태그가 없는 주소로 이어진 칸이 있습니다: {', '.join(off[:8])}")
    return {"source": "rule", "summary": str(get("summary") or base["summary"])[:200], "role": role, "settings": settings, "mapping": mapping,
            "reasons": reasons, "questions": questions[:10], "choices": base.get("choices", []), "chosen": base.get("chosen", {})}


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
