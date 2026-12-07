"""AI 조작 창구 — 이 PC 안에서만 열리는 MCP 서버.

이 PC에서 도는 AI 도구(Claude Code, Claude 데스크톱 …)가 붙어 앱의 상태를 보고 세팅한다:
Factory IO가 응답하는지 확인 → I/O 매핑 → 연결 → (허락했으면) RUN·장치 쓰기.

- 주소는 127.0.0.1만, 요청마다 `Authorization: Bearer <토큰>`(data/mcp.json)이 있어야 한다. 브라우저에서 온 요청(Origin 머리말)은 거절.
- 전송: MCP Streamable HTTP의 가장 작은 꼴 — POST /mcp 에 JSON-RPC, 답은 application/json. (stdio만 되는 도구는 tools/mcp_stdio.py가 이어 준다)
- 허용 수준(설정 mcp_level): off < read(보기만) < setup(파일 열기·매핑·연결·설정) < control(RUN·장치 쓰기·강제·프로그램 고치기).
  수준이 모자란 도구를 부르면 거절하고, 사용자가 앱 설정에서 올려야 한다고 알려 준다.
- 부른 기록은 `log`(최근 60개) — 화면의 설정 창에 그대로 보인다.
"""
from __future__ import annotations

import collections
import json
import os
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LEVELS = ["off", "read", "setup", "control"]
HOLD_FREE = {"gxw_app_view", "gxw_screenshot", "gxw_burst", "gxw_views", "gxw_flow_state", "gxw_cameras"}   # 보기만 하는 조작 도구 — 앱 QA를 멈추게 하지 않는다
LEVEL_KO = {"read": "보기", "setup": "세팅", "control": "조작"}
PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"]
SETTING_KEYS = {"fio_host", "fio_port", "fio_unit", "scan_ms", "mb_master", "mb_slave", "mb_srv_host", "mb_srv_port", "mb_srv_unit",
                "mb_serial", "mb_serial_slave", "mb_baud", "mb_parity", "mb_stopbits", "opc_host", "opc_port",
                "open_autorun", "open_autoconnect", "reopen_last"}

INSTRUCTIONS = """GXW Projector: GX Works2 프로젝트(.gxw)의 래더를 소프트 PLC로 돌려 Factory IO(Modbus·OPC UA)나 다른 장비에 잇는 앱.
세팅 순서: gxw_status로 지금 상태 → gxw_factoryio로 이 PC의 Factory IO(Modbus 포트, 장면 후보, 태그 이름·주소·지금 값) →
gxw_probe(다른 포트·직렬 포트) → 필요하면 gxw_open_project → gxw_get_mapping을 보고 gxw_set_mapping(장치 ↔ Modbus 주소, 0부터) → gxw_connect → gxw_status로 연결 확인.
래더가 없으면: gxw_factoryio의 tags(장치 이름 X…/Y…/D… 포함)로 명령 목록을 써서 gxw_new_project로 올린다(매핑·이름이 장면대로 채워지고 화면에 바로 보인다).
그다음 gxw_connect → gxw_run → gxw_read_devices로 공장이 실제로 움직이는지 보고 gxw_apply_program으로 고친다.
RUN·장치 쓰기·프로그램 고치기는 사용자가 앱 설정에서 '조작'까지 허락했을 때만 된다. 거절되면 사용자에게 그렇게 알려 줄 것.
태그 이름은 Modbus가 아니라 장면 파일(.factoryio)에서 읽는다. 어느 장면이 열려 있는지는 추정이다(gxw_factoryio의 scene_guess) —
후보가 여럿이면 사용자에게 어느 장면인지 고르게 하고 scene에 그 경로를 줄 것. 장면 파일에 없는 것을 지어내지 말 것.
해설(학생이 물을 때): gxw_explain_context(topic)로 실제 상황 글과 설명할 것을 받아 한국어로 풀어 주고, gxw_show_explanation으로 앱의 [AI 해설] 패널에도 띄운다. '보기' 수준이면 된다."""


def _obj(props=None, required=()):
    return {"type": "object", "properties": props or {}, "required": list(required), "additionalProperties": False}


_ADDR = {"type": "object", "additionalProperties": {"type": "integer", "minimum": 0, "maximum": 65535},
         "description": "{장치 이름: Modbus 주소(0부터)} 예: {\"X0\": 0, \"X1\": 1}"}

# (이름, 수준, 설명, 입력 틀)
TOOLS = [
    ("gxw_status", "read", "지금 상태: 열린 프로젝트(경로·CPU·스텝 수·모르는 명령 코드), PLC RUN/STOP·스캔, Modbus·OPC 연결, 강제 중인 장치, 알림, AI 허용 수준.", _obj()),
    ("gxw_program", "read", "열린 프로그램(래더)을 글로 — 왼쪽 = 스텝 번호, 빈 줄 = 회로 경계. **큰 프로그램은 통째로 받지 말고 필요한 곳만**: "
     "find = 찾을 말(장치 'X40' · 'D500' — 정확히 그 장치 / 장치 이름·설명문의 일부 'zone5' '팔레트' / 명령 'RND'; 띄어 쓰면 모두 든 회로) → 그 회로들, "
     "from·to = 스텝 범위 → 그 구간의 회로들. 아무것도 안 주면 작은 프로그램은 전부, 큰 프로그램은 차례(설명문과 스텝 번호)만 준다. "
     "고칠 때는 이것으로 그 회로를 읽고 gxw_ladder_edit로 회로 단위로 고친다 — 사용자에게 CSV·파일을 달라고 하지 말 것(래더는 이미 여기 있다).",
     _obj({"format": {"type": "string", "enum": ["il", "ladder"], "default": "il"}, "find": {"type": "string"},
           "from": {"type": "integer"}, "to": {"type": "integer"}, "limit": {"type": "integer", "default": 40}})),
    ("gxw_read_devices", "read", "장치 값 읽기. devices를 주면 그것만(X0, Y20, D100, T1 …), 안 주면 프로그램이 쓰는 모든 비트·워드.",
     _obj({"devices": {"type": "array", "items": {"type": "string"}}})),
    ("gxw_get_mapping", "read", "I/O 매핑: inputs(센서→PLC 비트, Discrete Input 주소) · outputs(PLC 비트→코일) · input_registers · holding_registers · names(메모), "
     "그리고 프로그램에서 자동으로 뽑은 안(auto). 서버·슬레이브 역할에서는 같은 표를 거울로 쓴다(inputs=코일, outputs=Discrete Input).", _obj()),
    ("gxw_get_settings", "read", "연결·실행 관련 설정(주소·포트·역할·직렬 포트·자동 실행). API 키 같은 비밀은 들어 있지 않다.", _obj()),
    ("gxw_probe", "read", "이 PC의 상황 조사: TCP 포트가 열려 있는지(기본 127.0.0.1의 502 Modbus, 4840 OPC UA, 그리고 설정된 Factory IO 주소), "
     "열려 있는 Modbus 서버에 실제로 읽기 요청, 직렬 포트 목록, 최근에 연 파일, 예제 파일.",
     _obj({"targets": {"type": "array", "items": _obj({"host": {"type": "string"}, "port": {"type": "integer"}}, ["host", "port"]),
                       "description": "더 확인할 주소들"}})),
    ("gxw_factoryio", "read", "이 PC의 Factory IO: 켜져 있는지, Modbus 서버 포트(프로세스가 연 포트 — 502가 아닐 수 있다), 장면 파일 후보(scenes: 지금 값과 맞는 순서), "
     "고른 장면(scene)의 태그 — 표마다 [{addr, name, part(설비 종류), device(새 래더에서 쓸 장치 이름), value(지금 값)}]. "
     "scene을 안 주면 가장 그럴듯한 장면을 고른다(scene_guess=true면 추정 — 사용자에게 확인).",
     _obj({"scene": {"type": "string", "description": "장면 파일(.factoryio)의 절대 경로"}})),
    ("gxw_recent_events", "read", "최근 기록: 센서·출력·프로그램의 장치가 바뀐 순간(몇 초 전에 무엇이 무엇으로). 공장이 어떻게 움직였는지 보는 눈 — "
     "사용자가 'Factory IO에서 이게 잘못된다'고 하면 이것과 gxw_program·gxw_factoryio로 원인을 찾고, gxw_apply_program으로 고친 뒤 다시 이것으로 확인한다.",
     _obj({"seconds": {"type": "number", "minimum": 1, "maximum": 300}})),
    ("gxw_explain_context", "read", "학생에게 해설할 때 쓸 상황 글(실제 프로그램·스텝 번호·장치 이름·지금 값·연결 상태·매핑·Factory IO 태그)과 무엇을 설명할지(task). "
     "topic: process(공정 전체) · rung(회로 하나) · why(지금 왜 켜졌나/안 켜지나) · device(장치 하나) · modbus · opc · factoryio(부품 원리·조건) · quiz. "
     "rung·why는 step(그 회로 안의 스텝 번호), device는 device가 필요하다. 이 글에 없는 장치·주소·태그를 지어내지 말 것.",
     _obj({"topic": {"type": "string", "enum": ["process", "rung", "why", "device", "modbus", "opc", "factoryio", "quiz"]},
           "step": {"type": "integer"}, "device": {"type": "string"}}, ["topic"])),
    ("gxw_show_explanation", "read", "해설 글을 앱의 [AI 해설] 패널에 띄운다(학생이 래더를 보며 읽는다). 글만 보여 줄 뿐 설정·프로그램은 바뀌지 않는다. "
     "text는 한국어 보통 글(짧은 문단·'-' 목록), 자리는 '스텝 N'으로.",
     _obj({"title": {"type": "string"}, "text": {"type": "string"}}, ["title", "text"])),
    ("gxw_new_project", "setup", "명령 목록(한 줄에 명령 하나, NOTE \"글\"은 회로 설명문)을 새 프로젝트로 올리고 화면에 연다. scene(장면 파일 경로)을 주면 "
     "매핑·이름을 그 장면의 태그로 채운다: 센서 n → X(16진 n), 액추에이터 n → Y(20+n), 아날로그 센서 n → D n, 아날로그 출력 n → D(100+n). "
     "names = 안쪽 장치 메모({\"M0\": \"운전 중\"}). host·port = Factory IO의 Modbus 주소(gxw_factoryio의 server).",
     _obj({"name": {"type": "string"}, "il": {"type": "string"}, "scene": {"type": "string"},
           "names": {"type": "object", "additionalProperties": {"type": "string"}}, "host": {"type": "string"}, "port": {"type": "integer"}}, ["name", "il"])),
    ("gxw_open_project", "setup", ".gxw 프로젝트나 명령 목록(.csv/.txt)을 연다. path는 이 PC의 절대 경로. program은 프로그램(POU) 이름(없으면 첫 번째).",
     _obj({"path": {"type": "string"}, "program": {"type": "string"}}, ["path"])),
    ("gxw_work_load", "setup", "작업 세이브 파일(.gxwsave)을 불러온다 — 래더 · 매핑 · 연결 설정을 되돌리고 그 프로젝트를 연다. 지금 붙어 있는 Factory IO는 일시정지하고 연결을 끊는다(다른 장면의 주소로 쓰지 않게). "
     "**Factory IO를 다시 열지는 않는다**(열려 있는 장면의 저장 안 한 편집이 사라질 수 있다) — 그 장면으로 열려면 사용자에게 저장했는지 묻고 gxw_fio_refresh. scene: 장면 파일이 세이브 때와 다를 때 restore | keep.",
     _obj({"path": {"type": "string"}, "scene": {"type": "string", "enum": ["restore", "keep"]}}, ["path"])),
    ("gxw_set_mapping", "setup", "I/O 매핑을 통째로 바꿔 저장하고 바로 적용한다(주지 않은 표는 빈 표가 된다 — 먼저 gxw_get_mapping으로 받아 고칠 것).",
     _obj({"inputs": _ADDR, "outputs": _ADDR, "input_registers": _ADDR, "holding_registers": _ADDR,
           "names": {"type": "object", "additionalProperties": {"type": "string"}, "description": "{장치: 메모} 예: {\"X0\": \"시작 버튼\"}"}})),
    ("gxw_auto_mapping", "setup", "저장한 매핑을 지우고 프로그램이 쓰는 장치로 다시 채운다(X→입력 0번부터, Y→출력 0번부터 …).", _obj()),
    ("gxw_set_settings", "setup", "연결·실행 설정을 바꾼다. 쓸 수 있는 키: " + ", ".join(sorted(SETTING_KEYS)) + ".",
     _obj({"settings": {"type": "object"}}, ["settings"])),
    ("gxw_connect", "setup", "연결을 켠다. role: tcp_client(Factory IO 같은 Modbus TCP 서버에 붙기) · rtu_master(직렬 포트의 슬레이브) · "
     "tcp_server(PLC가 Modbus TCP 서버) · rtu_slave · opc(OPC UA 서버 켜기). 주소·포트 등은 주면 설정에 저장하고, 안 주면 저장된 값.",
     _obj({"role": {"type": "string", "enum": ["tcp_client", "rtu_master", "tcp_server", "rtu_slave", "opc"]},
           "host": {"type": "string"}, "port": {"type": "integer"}, "unit": {"type": "integer"}, "serial": {"type": "string"},
           "baud": {"type": "integer"}, "parity": {"type": "string", "enum": ["N", "E", "O"]}, "stopbits": {"type": "number"}}, ["role"])),
    ("gxw_disconnect", "setup", "연결을 끈다. what: master(TCP 클라이언트·RTU 마스터) · server(TCP 서버·RTU 슬레이브) · opc · all.",
     _obj({"what": {"type": "string", "enum": ["master", "server", "opc", "all"], "default": "all"}})),
    ("gxw_run", "control", "PLC RUN(true) / STOP(false). RUN이면 프로그램이 돌아 연결된 장비의 출력이 실제로 움직인다.",
     _obj({"run": {"type": "boolean"}}, ["run"])),
    ("gxw_write_device", "control", "장치에 값 쓰기(비트는 true/false, 워드는 정수). 프로그램이 다음 스캔에 덮어쓸 수 있다 — 붙잡아 두려면 gxw_force.",
     _obj({"device": {"type": "string"}, "value": {"type": ["boolean", "integer"]}}, ["device", "value"])),
    ("gxw_force", "control", "강제: on=true면 그 값으로 고정(프로그램·Factory IO도 못 바꿈), on=false면 풀기. device를 안 주고 on=false면 모두 풀기.",
     _obj({"device": {"type": "string"}, "value": {"type": ["boolean", "integer"]}, "on": {"type": "boolean", "default": True}})),
    ("gxw_reset", "control", "PLC의 모든 장치를 0으로(강제도 풀림). Factory IO 장면은 되돌리지 않는다 — 붙어 도는 공장이면 거절(처음부터 다시는 gxw_start), 정말 PLC만이면 plc_only: true.", _obj({"plc_only": {"type": "boolean"}})),
    ("gxw_apply_program", "control", "명령 목록(한 줄에 명령 하나: 'LD X0', 'OUT Y20', 'MOV K1 D0')으로 프로그램을 통째로 바꿔 바로 시뮬레이터에 적용한다. "
     "원본 .gxw는 건드리지 않는다. save=true면 편집본으로 저장(다음에 열 때도 유지). 먼저 gxw_program으로 지금 것을 받을 것.",
     _obj({"il": {"type": "string"}, "save": {"type": "boolean", "default": False}}, ["il"])),
    ("gxw_ladder_edit", "control", "래더를 **회로 단위로 고친다**(프로그램 전체를 다시 보내지 않는다 — 수천 스텝 래더도 그 회로만). "
     "edits[{step, action, il}] — step = 그 회로 안의 아무 스텝 번호(gxw_program으로 읽은 것), action = replace(그 회로를 il로 바꿈) · insert_before(그 회로 앞에 끼움) · "
     "insert_after(뒤에 끼움) · delete(그 회로를 지움), il = 한 줄에 명령 하나('LD X0' / 'OUT Y20' / 'MOV K2 D500' / 'NOTE \"설명\"'). "
     "한 번에 12곳까지, 모두 **지금 스텝 번호 기준**(앱이 뒤에서부터 넣는다). 검사에 걸리면 하나도 넣지 않는다. 넣으면 바로 실행 중인 PLC에 적용되고(장치 값·RUN 그대로) "
     "편집본으로 저장되며 앱의 [되돌리기]로 되돌릴 수 있다. 넣은 뒤에는 스텝 번호가 밀리니 다시 읽고(gxw_program) 고칠 것. "
     "설계(gxw_design_apply)에서 만든 래더가 아닌 프로젝트(.gxw·CSV를 그대로 돌리는 것)는 이 도구로 고친다.",
     _obj({"edits": {"type": "array", "items": _obj({"step": {"type": "integer"}, "action": {"type": "string", "enum": ["replace", "insert_before", "insert_after", "delete"]},
                                                      "il": {"type": "string"}, "why": {"type": "string"}}, ["step", "action"])},
           "note": {"type": "string", "description": "무엇을 왜 고쳤는지 한 줄(기록·되돌리기에 보인다)"}}, ["edits"])),
    ("gxw_ladder_tidy", "control", "래더의 장치 번호를 사람이 붙인 것처럼 정리한다 — GX Works2가 FB 안쪽 변수에 자동으로 매긴 큰 번호(D13305 · T2030)를 그 구역의 번호대(D300대 · T300대)로. "
     "apply 없이 부르면 무엇을 무엇으로 바꿀지만 보여 준다. 시뮬레이터로 같은 동작인 것을 확인한 뒤에만 넣고(지금 값도 옮김), 앱의 [되돌리기]로 되돌릴 수 있다. 사용자가 원할 때만.",
     _obj({"apply": {"type": "boolean", "default": False}})),
    ("gxw_renumber", "control", "D 레지스터를 **구역째** 옮긴다(사용자가 번호대를 바꿔 달라고 했을 때만) — 래더 · I/O 매핑 · OPC 태그 · HMI 화면 · 지금 값(재고)을 한꺼번에. "
     "ranges[[처음, 끝, 더할 값]] 예 [[9000, 9099, -6000]], il_fix[[옮긴 뒤의 줄, 바꿀 줄]] = FMOV 개수처럼 범위가 달라지는 명령. apply 없이 부르면 같은 동작인지와 옮길 목록만. "
     "FMOV/BMOV로 넓게 지우는 명령이 있으면 지우는 범위·남기는 범위가 그대로인지 꼭 따질 것.",
     _obj({"ranges": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}}, "il_fix": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
           "apply": {"type": "boolean", "default": False}}, ["ranges"])),
    ("gxw_revert_program", "control", "파일에서 읽은 원래 프로그램으로 되돌린다(저장한 편집본도 지움).", _obj()),
    ("gxw_fio_refresh", "control", "Factory IO 새로 고침: Factory IO를 닫고(저장 안 함) 이 프로젝트의 장면을 다시 열어 Modbus 연결 → 실행까지(앱의 [Factory IO 새로 고침]과 같다). "
     "장면 파일을 고친 뒤에 쓴다. 끝날 때까지 기다려 차례마다 된 것·안 된 것을 돌려준다(1~3분).",
     _obj({"path": {"type": "string", "description": "장면 파일(.factoryio) — 안 주면 이 프로젝트에 이어진 장면"}})),
]
import agenttools      # noqa: E402 — AI가 공장을 직접 붙잡고 고칠 때의 도구(설비 켜 보기 · 점검 · 화면 · 설계 · 장면)
TOOLS += [(n, lvl, d, _obj(props, req)) for n, lvl, d, props, req in agenttools.AGENT_TOOLS]
# AI 팀 모드(aiteam.py) — 일판 · 자리 잠금 · 팀원끼리 말하기. 팀이 꺼져 있으면 거절된다. 누가 부르는지는 MCP 주소의 ?member=이름
import aiteam          # noqa: E402
TOOLS += [(n, lvl, d, _obj(props, req)) for n, lvl, d, props, req in aiteam.TEAM_TOOLS]
TOOLS += [("gxw_guide", "read", "줄여 보낸 것의 전문: tool = 도구 이름 → 그 도구의 설명 전부와 입력 틀 / topic = 지침 주제(이름 없이 부르면 목록) → 그 절 전문. "
            "도구 설명 끝에 '(자세히: gxw_guide)'가 붙어 있으면 처음 쓰기 전에 한 번 볼 것.",
            _obj({"tool": {"type": "string"}, "topic": {"type": "string"}}))]
TOOL_LEVEL = {name: lvl for name, lvl, _, _ in TOOLS}

# ---- 토큰 줄이기(설정 agent_lean, 기본 켬) — 2026-12-06 사용자: "앱이 토큰을 너무 무식하게 많이 먹는다"
# 도구 98개의 설명·입력 틀만 약 6만 자(한국어는 거의 글자당 1토큰)였고, AI가 부르는 대화마다 통째로 다시 들어갔다.
# 목록에는 설명의 앞부분만 보내고 전문은 gxw_guide로. 도구 답은 들여쓰기 없는 JSON + 길이 한도.
DESC_CAP = 300
RESULT_MAX = 16000


def short_desc(d: str, cap: int = DESC_CAP) -> str:
    d = str(d or "")
    if len(d) <= cap:
        return d
    cut = max(d.rfind(m, 0, cap) for m in (". ", " — ", "다. ", ". \n", " · "))
    cut = cut if cut > cap // 3 else cap
    return d[:cut].rstrip(" —·.") + " … (자세히: gxw_guide)"


def fit_result(text: str, limit: int = RESULT_MAX) -> str:
    if len(text) <= limit:
        return text
    return (text[:limit] + f"\n…[답이 길어 {len(text) - limit}자를 잘랐다 — 필요한 부분만 다시 물을 것"
            "(find · near · at · path · line 같은 좁히는 인자를 쓰면 된다)]")


class ToolError(Exception):
    pass


def _member_of(path: str) -> str:
    from urllib.parse import parse_qs, urlsplit
    try:
        return (parse_qs(urlsplit(path).query).get("member") or [""])[0].strip()
    except ValueError:
        return ""


def _port_open(host: str, port: int, timeout: float = 0.6) -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def _il_text(text):
    from gxw_ladder.ilcsv import parse_il_text
    return parse_il_text(text or "")


class Control(agenttools.AgentTools):
    """도구 하나하나를 Api 호출로 옮긴다. api = app.Api"""

    def __init__(self, api, base: Path):
        self.api, self.base = api, base

    def _ok(self, r, what=""):
        if not r or r.get("ok") is False:
            raise ToolError((r or {}).get("error") or f"{what} 실패")
        return r

    def _need_project(self):
        if not self.api._loaded:
            raise ToolError("열린 프로젝트가 없습니다 — gxw_open_project로 먼저 여세요 (gxw_probe가 최근 파일을 알려 줍니다)")

    # ---- 보기
    def gxw_guide(self, a):
        import qaagent
        name, topic = str(a.get("tool") or "").strip(), str(a.get("topic") or "").strip()
        if name:
            t = next((t for t in TOOLS if t[0] == name), None)
            if not t:
                raise ToolError(f"없는 도구: {name}")
            return {"tool": name, "level": t[1], "description": t[2], "input": t[3]}
        return qaagent.guide(topic)

    def gxw_status(self, a):
        api = self.api
        out = {"ai_level": api._settings.get().get("mcp_level", "off"), "project": None}
        if api._loaded:
            p = api._project_json()
            out["project"] = {"path": p["path"], "title": p["title"], "cpu": p["cpu"], "programs": p["programs"], "program": p["program"],
                              "steps": p["step_total"], "rungs": len(p["rungs"]), "unknown_codes": p["unknown"],
                              "read_with_common_table": p["common_codes"], "edited": p["edited"], "edit_saved": p["edit_saved"],
                              "unsupported": [u["op"] for u in p["unsupported"]]}
            st = api.plc_state()["state"] or {}
            out["plc"] = {"running": st.get("running"), "stopped_by_program": st.get("stopped"), "scan": st.get("scan"), "scan_ms": st.get("scan_ms"),
                          "forced": st.get("forced"), "warnings": st.get("warnings")}
            out["modbus_master"], out["modbus_server"], out["opc"] = st.get("link"), st.get("mbserver"), st.get("opc")
        return out

    BIG_PROGRAM = 1500                                           # 명령이 이보다 많으면 통째로 주지 않는다(AI가 끝까지 못 읽고 "CSV를 달라"고 했다)

    def gxw_program(self, a):
        """find / from·to = 그 회로들만. 큰 프로그램을 통째로 달라면 차례(설명문)만 — 사용자: '레더 고치는데 왜 굳이 csv를 찾는거임?'"""
        self._need_project()
        import re as _re
        import tutor
        from gxw_ladder.ladder import render_ascii, step_numbers
        ins = self.api._loaded.instructions
        find, lo, hi = str(a.get("find") or "").strip(), a.get("from"), a.get("to")
        part = bool(find) or lo is not None or hi is not None
        if a.get("format") == "ladder" and not part and len(ins) <= self.BIG_PROGRAM:
            return render_ascii(ins)
        steps = step_numbers(ins, self.api._loaded.cpu)
        if not part and len(ins) <= self.BIG_PROGRAM:
            return "\n".join(f"{steps[n]:5d}  {i}" for n, i in enumerate(ins))
        spans = tutor._rung_spans(ins)
        try:
            names = {str(d).upper(): str(n) for d, n in (tutor._names(self.api) or {}).items() if n}
        except Exception:  # noqa: BLE001
            names = {}
        total = steps[-1] if steps else 0
        if not part:                                             # 큰 프로그램 — 차례만
            toc = [f"{steps[n]:5d}  {i}" for n, i in enumerate(ins) if str(i).startswith("NOTE")][:500]
            return (f"프로그램이 크다({total}스텝 · 회로 {len(spans)}개) — 통째로 주지 않는다. 아래는 차례(회로 설명문과 그 스텝 번호)다. "
                    "필요한 곳만 다시 부를 것: gxw_program {find: '장치·장치 이름·설명문의 말'} 또는 {from: 스텝, to: 스텝}. 고칠 때는 gxw_ladder_edit(회로 단위).\n\n"
                    + ("\n".join(toc) if toc else "(설명문이 없다 — find로 장치·명령을 찾을 것)"))
        # 장치처럼 생긴 낱말만 정확히 맞춘다 — 예전 [A-Z]{1,3}[0-9A-F]+는 'LID'·'BED' 같은 이름 낱말도 장치로 봐 이름으로 못 찾았다
        dev_re = _re.compile(r"^(?:X|Y|B|W|SB|SW|DX|DY)[0-9A-F]+$|^(?:M|L|F|V|S|D|T|C|R|Z|TN|TS|TC|CN|CS|CC|SM|SD|ZR|ST|STN|STS)\d+$")

        def toks(s, e):
            out = set()
            for n in range(s, e):
                for w in str(ins[n]).upper().split():
                    out.add(w)
                    w2 = _re.sub(r"^K\d+(?=[A-Z])", "", w).split(".")[0]          # K4M0 · D16.0 → M0 · D16
                    w2 = _re.sub(r"Z\d+$", "", w2) if _re.match(r"^[A-Z]+[0-9A-F]+Z\d+$", w2) else w2
                    out.add(w2)
            return out

        hits = []
        if find:
            words = find.upper().split()
            every = toks(0, len(ins)) if any(dev_re.match(w) for w in words) else set()
            for s, e in spans:
                tk = toks(s, e)
                ntext = " ".join(names.get(t, "") for t in tk).upper()
                text = " ".join(str(ins[n]) for n in range(s, e)).upper() + " " + ntext
                # 장치 모양 낱말: 프로그램에 그 장치가 있으면 정확히 · 없으면 이름 글에서만(명령 글에서 찾으면 X4가 X40에 걸린다)
                if all(((w in tk) if w in every else (w in ntext)) if dev_re.match(w) else (w in text) for w in words):
                    hits.append((s, e))
        else:
            a0 = int(lo) if lo is not None else 0
            b0 = int(hi) if hi is not None else a0 + 200
            hits = [(s, e) for s, e in spans if steps[s] <= b0 and (steps[e] if e < len(ins) else total + 1) > a0]
        if find:                                                 # 설명문만 든 회로가 걸리면 그 설명이 가리키는 바로 아래 회로도 같이
            more = []
            for s, e in hits:
                more.append((s, e))
                if all(str(ins[n]).startswith("NOTE") for n in range(s, e)):
                    nx = next(((s2, e2) for s2, e2 in spans if s2 == e), None)
                    if nx and nx not in hits:
                        more.append(nx)
            hits = list(dict.fromkeys(more))
        if lo is not None and find:
            hits = [(s, e) for s, e in hits if steps[s] >= int(lo) and (hi is None or steps[s] <= int(hi))]
        if not hits:
            return (f"'{find}'이(가) 든 회로가 없다 — 장치는 번호 그대로(X40 · D500), 이름·설명문은 그 일부로 찾는다. 인자 없이 부르면 차례(설명문)를 준다." if find
                    else f"스텝 {lo}~{hi}에 회로가 없다(프로그램은 {total}스텝까지).")
        limit = max(1, min(int(a.get("limit") or 40), 120))
        out, size, used = [], 0, set()
        for s, e in hits[:limit]:
            t = tutor._listing(ins, steps, s, e)
            if size + len(t) > 28000:
                break
            out.append(t)
            size += len(t)
            used |= toks(s, e)
        legend = [f"{d} = {names[d]}" for d in sorted(used) if d in names][:120]
        head = f"회로 {len(hits)}개 가운데 {len(out)}개" + (f" (find: {find})" if find else f" (스텝 {lo if lo is not None else 0}~)") + f" · 프로그램 전체 {total}스텝"
        if len(out) < len(hits):
            more = hits[len(out)]
            head += f" — 다 싣지 못했다. 이어서: from {steps[more[0]]}" + (f" + 같은 find" if find else "")
        return head + "\n(왼쪽 = 스텝 번호 · 빈 줄 = 회로 경계 · 고치기 = gxw_ladder_edit {edits: [{step, action, il}]})\n\n" + "\n\n".join(out) \
            + ("\n\n[장치 이름]\n" + "\n".join(legend) if legend else "")

    def gxw_renumber(self, a):
        self._need_project()
        return self._ok(self.api.ladder_renumber(a["ranges"], a.get("il_fix"), bool(a.get("apply"))), "번호 옮기기")

    def gxw_ladder_tidy(self, a):
        self._need_project()
        r = self._ok(self.api.ladder_tidy(bool(a.get("apply"))), "장치 번호 정리")
        r.pop("project", None)
        return r

    def gxw_ladder_edit(self, a):
        """회로 단위 고침 — fixer.build(문제 고치기와 같은 길)로 입혀 검사하고 넣는다"""
        self._need_project()
        import fixer
        import tutor
        from gxw_ladder.ladder import step_numbers
        api = self.api
        ins = api._loaded.instructions
        steps = step_numbers(ins, api._loaded.cpu)
        spans = tutor._rung_spans(ins)
        edits = []
        for e in a.get("edits") or []:
            if isinstance(e, dict) and e.get("action") == "insert_after":       # 뒤에 끼우기 = 다음 회로 앞에 끼우기
                try:
                    st = int(e.get("step"))
                except (TypeError, ValueError):
                    raise ToolError("edits의 step은 스텝 번호(정수)다") from None
                k = next((i for i, (s, t) in enumerate(spans) if steps[s] <= st < steps[t]), None)
                if k is None:
                    raise ToolError(f"스텝 {st}에 회로가 없다 — gxw_program으로 다시 읽을 것")
                nxt = steps[spans[k + 1][0]] if k + 1 < len(spans) else (steps[-1] + 1000)
                e = {**e, "action": "insert_before", "step": nxt}
            edits.append(e)
        # 같은 자리에 끼우는 것이 여럿이면 적은 차례대로 한 덩이로(fixer.build는 뒤에서부터 입혀 차례가 뒤집혔다)
        merged = []
        for e in edits:
            same = next((m for m in merged if isinstance(e, dict) and e.get("action") == "insert_before" and m.get("action") == "insert_before"
                         and str(m.get("step")) == str(e.get("step"))), None)
            if same is not None:
                same["il"] = str(same.get("il") or "").rstrip() + chr(10) + str(e.get("il") or "")
            else:
                merged.append(dict(e) if isinstance(e, dict) else e)
        edits = merged
        if not edits:
            raise ToolError("edits가 비어 있다 — [{step, action: replace|insert_before|insert_after|delete, il}]")
        if len(edits) > fixer.MAX_EDITS:
            raise ToolError(f"한 번에 {fixer.MAX_EDITS}곳까지다 — 나눠서 넣을 것(넣을 때마다 스텝 번호가 밀리니 다시 읽고)")
        plan = fixer.build(api, {"edits": edits, "summary": a.get("note") or ""})
        if plan["problems"]:
            raise ToolError("넣지 않았다 — 읽지 못한 고침이 있다: " + "; ".join(plan["problems"][:5]))
        if plan["errors"]:
            raise ToolError("넣지 않았다 — 고친 래더가 검사에 걸린다: " + "; ".join(plan["errors"][:5]))
        if not plan["edits"]:
            raise ToolError("넣을 고침이 없다")
        import humanize
        odd = humanize.check_new(ins, api._with_raw(_il_text(plan["il"])), None, list((api._rt.mapping or {}).get("names") or {}))
        if odd:
            raise ToolError("넣지 않았다 — 사람이 짠 래더처럼 번호를 쓸 것: " + "; ".join(odd[:6]))
        base_un = set(api.check_il(chr(10).join(str(i) for i in ins)).get("unsupported") or [])
        new_un = [u.split(":", 1)[-1].strip() for u in plan.get("unsupported") or []]
        old_un = {u.split(":", 1)[-1].strip() for u in base_un}
        bad = [u for u in new_un if u not in old_un]
        if bad:
            raise ToolError("넣지 않았다 — 이 PLC가 모르는 명령이 들어 있다: " + ", ".join(dict.fromkeys(bad)) + " (GX Works2 명령 이름 그대로 쓸 것)")
        now, was_edited = "\n".join(str(i) for i in ins), api._edited
        r = self._ok(api.apply_il(plan["il"]), "적용")
        try:
            api.save_edit()
        except Exception:  # noqa: BLE001 — 자동 저장은 apply_il이 이미 했다
            pass
        api._fix_undo.append({"il": now, "edited": was_edited, "values": {}, "summary": "AI: " + str(a.get("note") or "래더 회로 고침")[:80]})
        del api._fix_undo[:-10]
        api._part_cache = api._qa_cache = None
        return {"applied": [{"step": d["step"], "action": d["action"], "before": d["before"][:400], "after": d["after"][:400]} for d in plan["diff"]],
                "ladder_steps": r["project"]["step_total"], "skipped_instructions": plan.get("unsupported") or [],
                "next": "바로 PLC에 적용됐다(장치 값·RUN 그대로). 스텝 번호가 밀렸으니 더 고치려면 gxw_program {find 또는 from}으로 다시 읽을 것. "
                        "고친 것이 실제로 되는지 돌려서 확인하고, 안 되면 앱의 [되돌리기] 또는 같은 도구로 되돌린다."}

    def gxw_read_devices(self, a):
        self._need_project()
        plc = self.api._rt.plc
        devs = a.get("devices")
        if not devs:
            s = plc.snapshot()
            return {"bits": s["bits"], "words": s["words"], "forced": s["forced"]}
        out = {}
        for d in devs:
            try:
                out[str(d).upper()] = plc.read(str(d).upper())
            except (ValueError, KeyError) as e:
                out[str(d)] = f"읽을 수 없음: {e}"
        return out

    def gxw_get_mapping(self, a):
        self._need_project()
        m = self.api._rt.mapping
        keys = ("inputs", "outputs", "input_registers", "holding_registers", "names")
        auto = self.api._project_json()["auto_mapping"]
        return {**{k: m.get(k, {}) for k in keys}, "scene": m.get("scene", ""), "saved": self.api._map_file(self.api._loaded).exists(),
                "auto": {k: auto.get(k, {}) for k in keys[:4]}}

    def gxw_get_settings(self, a):
        s = self.api._settings.get()
        return {k: s.get(k) for k in sorted(SETTING_KEYS)}

    def gxw_probe(self, a):
        from gxw_ladder import factoryio
        from gxw_ladder.modbus import ModbusClient, list_serial_ports
        s = self.api._settings.get()
        proc = factoryio.find_process()
        targets = [(p["host"], p["port"]) for p in proc["ports"]]            # Factory IO가 실제로 연 포트부터 (502가 아닐 수 있다)
        targets += [("127.0.0.1", 502), ("127.0.0.1", 4840), (s["fio_host"], int(s["fio_port"]))]
        targets += [(t["host"], int(t["port"])) for t in a.get("targets") or []]
        seen, ports = set(), []
        for host, port in targets:
            if (host, port) in seen:
                continue
            seen.add((host, port))
            item = {"host": host, "port": port, "open": _port_open(host, port)}
            if item["open"] and port != 4840:                 # Modbus 서버인지 실제로 물어본다
                c = ModbusClient(host, port, int(s["fio_unit"]), timeout=1.0)
                try:
                    item["modbus"] = {"discrete_inputs_0_15": c.read_discrete_inputs(0, 16), "coils_0_15": c.read_coils(0, 16)}
                except Exception as e:  # noqa: BLE001 — 조사일 뿐이라 이유만 적는다
                    item["modbus"] = f"Modbus 응답 없음 ({type(e).__name__}: {e})"
                finally:
                    c.close()
            ports.append(item)
        ex = self.base / "examples"
        return {"tcp": ports, "serial_ports": list_serial_ports(), "factoryio_process": proc,
                "recent_files": [{"path": r["path"], "exists": Path(r["path"]).exists(), "at": r.get("at")} for r in s.get("recent", [])],
                "example_files": sorted(str(p) for p in ex.glob("*.gxw")) if ex.is_dir() else [],
                "note": "Factory IO는 FILE → DRIVERS에서 'Modbus TCP/IP Server'를 고르고 CONNECT 해야 포트가 열린다(기본 502, 드라이버 설정에 따라 다름). "
                        "태그 이름·주소는 gxw_factoryio가 장면 파일에서 읽는다."}

    def gxw_factoryio(self, a):
        from gxw_ladder import factoryio
        return factoryio.survey(self.api._settings.get(), a.get("scene"))

    def gxw_recent_events(self, a):
        self._need_project()
        r = self._ok(self.api.recent_events(a.get("seconds") or 40))
        return {"record": r["text"], "values_now": r["now"]}

    def gxw_explain_context(self, a):
        import prompts
        import tutor
        from gxw_ladder.ladder import step_numbers
        self._need_project()
        rung = None
        if a.get("step") is not None:                        # 스텝 번호 → 그 스텝이 든 명령
            L = self.api._loaded
            steps = step_numbers(L.instructions, L.cpu)
            rung = max((n for n in range(len(L.instructions)) if steps[n] <= int(a["step"])), default=0)
        try:
            ctx = tutor.context(self.api, a["topic"], rung, a.get("device") or "")
        except ValueError as e:
            raise ToolError(str(e)) from None
        return {"task": prompts.TUTOR_TASKS[a["topic"]], "level": self.api._settings.get().get("level"), "context": ctx,
                "then": "설명을 한국어로 쓰고, 학생이 앱에서 보도록 gxw_show_explanation으로도 보낼 수 있다."}

    def gxw_show_explanation(self, a):
        self._ok(self.api.tutor_note(a["title"], a["text"], "연결된 AI"))
        return {"shown": True}

    # ---- 세팅
    def gxw_new_project(self, a):
        import humanize                                      # 새 프로젝트의 번호 구역(D100~ 공정 · D2000~ 재고 · D3000~ HMI·SCADA) — 장면의 입출력에 준 장치는 그대로
        taken = []
        if a.get("scene"):
            try:
                from gxw_ladder import factoryio
                taken = [x.get("device") for t in factoryio.read_scene(a["scene"])["tags"].values() for x in t]
            except Exception:  # noqa: BLE001 — 장면을 못 읽으면 new_project가 알린다
                pass
        bad = [] if "단계 복사" in a["il"] else humanize.odd_new(_il_text(a["il"]), taken)
        if bad:
            raise ToolError("만들지 않았다 — " + humanize.NEW_MAP_TEXT + ". 벗어난 것: " + ", ".join(bad[:12]))
        server = {"host": a["host"], "port": a["port"]} if a.get("host") and a.get("port") else None
        r = self._ok(self.api.new_project(a["name"], a["il"], a.get("scene"), a.get("names"), server), "새 프로젝트")
        m = r["project"]["mapping"]
        return {"opened": r["project"]["title"], "path": r["project"]["path"], "steps": r["project"]["step_total"],
                "problems": r["check"]["errors"], "skipped_instructions": r["check"]["unsupported"],
                "mapped": {k: len(m.get(k) or {}) for k in ("inputs", "outputs", "input_registers", "holding_registers")}}

    def gxw_open_project(self, a):
        r = self._ok(self.api.open_project(a["path"], a.get("program")), "열기")
        return {"opened": r["project"]["title"], "steps": r["project"]["step_total"], "unknown_codes": r["project"]["unknown"], "auto": r.get("auto")}

    def gxw_work_load(self, a):
        api = self.api
        paused = False
        rt = getattr(api, "_rt", None)
        if rt and getattr(rt, "link", None) and getattr(rt.link, "connected", False):
            try:                                             # 떠나는 작업의 공장이 제어기 없이 계속 돌지 않게
                paused = bool(api.fio_control("pause", True).get("ok"))
            except Exception:  # noqa: BLE001
                paused = False
        r = api.work_load(a["path"], a.get("scene"))
        if r.get("need_scene"):
            raise ToolError(f"장면 파일({r.get('scene')})이 세이브 때와 다릅니다 — scene: restore(세이브의 것으로, 지금 것은 백업) 또는 keep(지금 것 그대로)을 정해 다시 부르세요")
        r = self._ok(r, "세이브 불러오기")
        w = r.get("work") or {}
        try:
            api.fio_disconnect()
        except Exception:  # noqa: BLE001
            pass
        if api._window is not None:                          # 화면도 그 프로젝트로(다시 읽으면 마지막 프로젝트가 열린다)
            try:
                api._window.evaluate_js("setTimeout(() => location.reload(), 50); 'ok'")
            except Exception:  # noqa: BLE001
                pass
        return {"loaded": w.get("name"), "title": r["project"]["title"], "steps": r["project"]["step_total"], "unknown_codes": r["project"]["unknown"],
                "restored": w.get("restored"), "scene": w.get("scene"), "connect": w.get("connect"), "opc": api._opc.status() if api._opc else None,
                "factoryio_paused": paused, "note": "Factory IO는 다시 열지 않았습니다 — 이 장면으로 열려면 gxw_fio_refresh(열려 있던 장면의 저장 안 한 편집은 사라진다)"}

    def gxw_set_mapping(self, a):
        self._need_project()
        r = self._ok(self.api.save_mapping({k: a.get(k) or {} for k in ("inputs", "outputs", "input_registers", "holding_registers", "names")}), "매핑 저장")
        return {"saved": True, "mapping": {k: r["mapping"].get(k, {}) for k in ("inputs", "outputs", "input_registers", "holding_registers", "names")}}

    def gxw_auto_mapping(self, a):
        self._need_project()
        self._ok(self.api.reset_mapping())
        return self.gxw_get_mapping({})

    def gxw_set_settings(self, a):
        patch = a.get("settings") or {}
        bad = sorted(set(patch) - SETTING_KEYS)
        if bad:
            raise ToolError(f"바꿀 수 없는 설정: {', '.join(bad)} — 쓸 수 있는 키는 gxw_get_settings가 보여 주는 것뿐입니다")
        self.api._settings.update(**patch)
        return self.gxw_get_settings({})

    def gxw_connect(self, a):
        self._need_project()
        role, api = a["role"], self.api
        g = lambda k, name: ({name: a[k]} if a.get(k) is not None else {})   # noqa: E731
        serial = {**g("baud", "mb_baud"), **g("parity", "mb_parity"), **g("stopbits", "mb_stopbits")}
        if role == "tcp_client":
            self._ok(api.fio_connect({"mb_master": "tcp", **g("host", "fio_host"), **g("port", "fio_port"), **g("unit", "fio_unit")}))
        elif role == "rtu_master":
            self._ok(api.fio_connect({"mb_master": "rtu", **g("serial", "mb_serial"), **g("unit", "fio_unit"), **serial}))
        elif role == "tcp_server":
            self._ok(api.mb_server_start({"mb_slave": "tcp", **g("host", "mb_srv_host"), **g("port", "mb_srv_port")}))
        elif role == "rtu_slave":
            self._ok(api.mb_server_start({"mb_slave": "rtu", **g("serial", "mb_serial_slave"), **g("unit", "mb_srv_unit"), **serial}))
        else:
            self._ok(api.opc_start({**g("host", "opc_host"), **g("port", "opc_port")}))
        time.sleep(0.3)                                       # 한두 스캔 돌게 해서 연결 상태를 같이 돌려준다
        st = self.gxw_status({})
        return {"modbus_master": st.get("modbus_master"), "modbus_server": st.get("modbus_server"), "opc": st.get("opc")}

    def gxw_disconnect(self, a):
        what = a.get("what") or "all"
        if what in ("master", "all"):
            self.api.fio_disconnect()
        if what in ("server", "all"):
            self.api.mb_server_stop()
        if what in ("opc", "all"):
            self.api.opc_stop()
        return {"disconnected": what}

    # ---- 조작
    def gxw_run(self, a):
        self._ok(self.api.plc_run(bool(a["run"])))
        if not a["run"]:
            self.api._ai_plc_mark("AI가 시험하려고 PLC를 세움(gxw_run)")   # AI 일이 끝나면 앱이 다시 RUN에 둔다(_ai_plc_restore)
        return {"running": bool(a["run"])}

    def gxw_write_device(self, a):
        self._ok(self.api.plc_write(str(a["device"]).upper(), a["value"]))
        return {str(a["device"]).upper(): self.api._rt.plc.read(str(a["device"]).upper())}

    def gxw_force(self, a):
        dev = str(a["device"]).upper() if a.get("device") else None
        on = a.get("on", True)
        if on and (dev is None or a.get("value") is None):
            raise ToolError("강제로 고정하려면 device와 value가 필요합니다")
        return {"forced": self._ok(self.api.plc_force(dev, a.get("value"), on))["forced"]}

    def gxw_reset(self, a):
        rt = getattr(self.api, "_rt", None)
        lk = getattr(rt, "link", None) if rt else None
        fio = bool(lk and getattr(lk, "connected", False)) or bool(rt and rt.mapping.get("opc_tags"))
        if fio and rt.running and not a.get("plc_only"):
            # Factory IO에 붙어 도는 공장에서 PLC 메모리만 0으로 만들면 물건은 벨트에 남은 채 래더만 처음으로 돈다(2026-12-01) — 다시 시작은 gxw_start(확인되는 리셋)로
            raise ToolError("받지 않았다 — Factory IO에 붙어 도는 공장에서 PLC 메모리만 비우면 장면(물건)은 그대로라 래더와 공장이 어긋난다. "
                            "처음부터 다시는 gxw_start(장면을 확인된 처음 상태로 되돌린 뒤에만 메모리를 비운다). 정말 PLC만 비우려면 plc_only: true")
        self._ok(self.api.plc_reset())
        return {"reset": True, "note": "PLC 메모리만 0으로 — Factory IO 장면은 그대로다"}

    def gxw_apply_program(self, a):
        self._need_project()
        check = self._ok(self.api.check_il(a["il"]))
        r = self._ok(self.api.apply_il(a["il"]), "적용")
        if a.get("save"):
            self._ok(self.api.save_edit())
        return {"steps": r["project"]["step_total"], "problems": check["errors"], "skipped_instructions": check["unsupported"], "saved": bool(a.get("save"))}

    def gxw_fio_refresh(self, a):
        req = {"reopen": True}
        if a.get("path"):
            req["path"] = a["path"]
        self._ok(self.api.fio_refresh_start(req), "새로 고침")
        end = time.time() + 330
        while time.time() < end:
            v = (self.api.fio_refresh_poll() or {}).get("refresh") or {}
            if v.get("state") != "running":
                out = {"state": v.get("state"), "summary": v.get("summary"), "steps": [{k: s.get(k) for k in ("title", "state", "note")} for s in v.get("steps") or []]}
                ed = getattr(self.api, "_scene_edit", None)   # 방금 AI가 장면에 설비를 놓았다 → Factory IO가 그 장면을 실제로 열었는지 본다(못 열었으면 백업으로 되돌림)
                if ed:
                    self.api._scene_edit = None
                    try:
                        time.sleep(2.0)
                        ck = self.api.scene_open_check(ed.get("scene"), ed.get("backup"))
                        if ck.get("failed"):
                            out["open_failed"] = {"error": ck.get("error"), "restored": ck.get("restored"),
                                                  "next": "Factory IO가 고친 장면을 열지 못해 백업으로 되돌렸다 — 놓은 설비는 없던 일이 됐다. gxw_fio_refresh를 다시 부르고, 같은 방법으로 다시 놓지 말 것(사용자에게 그 설비를 Factory IO에서 놓아 달라고 보고)."}
                    except Exception:  # noqa: BLE001
                        pass
                return out
            time.sleep(1.0)
        raise ToolError("새로 고침이 5분 안에 끝나지 않았습니다")

    def gxw_revert_program(self, a):
        self._need_project()
        r = self._ok(self.api.revert_il())
        return {"steps": r["project"]["step_total"]}


# 설계에서 만든 래더가 아닌 프로젝트(.gxw·CSV를 그대로 돌리는 것)에 설계 넣기를 하면 그 래더가 통째로 설계의 래더로 바뀐다 — 막는다
FIX_TOOLS = {"gxw_ladder_edit", "gxw_design_apply", "gxw_apply_program", "gxw_align", "gxw_fit_part", "gxw_routine", "gxw_sort", "gxw_sort_rules", "gxw_split_line"}
BLOCKED_TOOLS = {"gxw_watch", "gxw_takt", "gxw_transfer_test", "gxw_cycle_times"}   # 길이 막힌 뒤(gxw_watch의 missed · hopeless) gxw_start 전에는 거절
LADDER_OK = {"gxw_ladder_tidy", "gxw_renumber", "gxw_apply_program", "gxw_revert_program", "gxw_ladder_edit", "gxw_ladder_opt", "gxw_ladder_diff"}
LADDER_ONLY = ("이 프로젝트의 래더는 **공정 설계에서 만든 것이 아니다**(사용자의 .gxw·CSV 래더를 그대로 돌린다). 설계를 고치는 도구(gxw_design_apply · gxw_units apply · "
               "gxw_unit_setup · gxw_routine · gxw_sort …)를 쓰면 그 래더가 통째로 설계의 래더로 바뀌므로 넣지 않는다. 래더를 직접 고칠 것: "
               "gxw_program {find: '장치·이름·설명문의 말'} 또는 {from, to}로 그 회로만 읽고 → gxw_ladder_edit {edits: [{step, action, il}]}로 회로 단위로 고친다. "
               "gxw_design_get의 설계는 앱이 배치에서 어림한 참고일 뿐이다(래더와 다르다). 사용자에게 CSV·파일을 달라고 하지 말 것 — 래더는 이미 앱에 있다. "
               "(사용자가 정말 설계의 래더로 바꾸라고 했을 때만 ladder_overwrite: true)")

DEFAULT_PORT = 8770


def want_port(settings: dict) -> int:
    """설정의 mcp_port — 0은 '빈 포트 아무거나'(시험용). 예전 `int(x or 8770)`은 0을 8770으로 바꿔
    시험이 켜져 있는 앱의 포트를 같이 붙잡았다(Windows는 SO_REUSEADDR로 두 번 열린다 → 요청이 진짜 앱으로 가 401)."""
    v = (settings or {}).get("mcp_port")
    try:
        return DEFAULT_PORT if v is None or v == "" else int(v)
    except (TypeError, ValueError):
        return DEFAULT_PORT


class _Server(ThreadingHTTPServer):
    # Windows의 SO_REUSEADDR은 이미 다른 프로그램이 듣는 포트도 또 열게 해 준다 → 포트를 '가로챈' 채 조용히 뜬다. 거기서는 끈다.
    allow_reuse_address = os.name != "nt"


class McpServer:
    def __init__(self, api, base: Path, data: Path):
        self.api, self.base, self.file = api, base, data / "mcp.json"
        self.control = Control(api, base)
        self.log: collections.deque = collections.deque(maxlen=60)
        self.httpd: ThreadingHTTPServer | None = None
        self.error = ""
        self.port = 0
        self.token = ""
        self.changed = None                      # 세팅·조작 도구가 성공하면 부르는 함수(화면 새로 고침)
        self.override = None
        self._ov_n, self._ov_lock = 0, threading.Lock()

    # ---- 켜고 끄기
    def _load_token(self) -> str:
        try:
            tok = json.loads(self.file.read_text(encoding="utf-8")).get("token", "")
        except (OSError, ValueError):
            tok = ""
        return tok or secrets.token_urlsafe(24)

    def _save(self):
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps({"url": self.url, "token": self.token}, indent=2), encoding="utf-8")

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/mcp"

    @property
    def level(self) -> str:
        lvl = self.api._settings.get().get("mcp_level", "off")
        lvl = lvl if lvl in LEVELS else "off"
        # 앱이 스스로 띄운 AI(자율 QA)가 도는 동안은 사용자의 설정과 상관없이 그 수준으로 — 끝나면 원래대로(qaagent가 override를 넣고 뺀다)
        ov = getattr(self, "override", None)
        return ov if ov in LEVELS and LEVELS.index(ov) > LEVELS.index(lvl) else lvl

    def new_token(self):
        self.token = secrets.token_urlsafe(24)
        if self.httpd:
            self._save()

    def start(self, port: int) -> bool:
        self.stop()
        self.token = self.token or self._load_token()
        srv = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *x):
                pass

            def _send(self, code, obj=None):
                body = b"" if obj is None else json.dumps(obj, ensure_ascii=False).encode()
                self.send_response(code)
                if body:
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                try:
                    self.end_headers()
                    self.wfile.write(body)
                except OSError:                               # 답을 기다리지 않고 끊은 연결(AI 도구가 시간 초과로 닫음) — 조용히 넘어간다
                    pass

            def do_GET(self):                    # 서버가 먼저 보내는 흐름(SSE)은 없다
                self._send(405)

            def do_DELETE(self):
                self._send(405)

            def do_POST(self):
                if self.path.split("?")[0].rstrip("/") != "/mcp":
                    return self._send(404)
                if self.headers.get("Origin"):                # 브라우저(웹 페이지)에서 온 요청은 받지 않는다
                    return self._send(403, {"error": "browser origin not allowed"})
                if not secrets.compare_digest(self.headers.get("Authorization", ""), f"Bearer {srv.token}"):
                    return self._send(401, {"error": "토큰이 맞지 않습니다 — 앱 설정의 'AI 조작'에서 주소와 토큰을 다시 복사하세요"})
                try:
                    msg = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"null")
                except ValueError:
                    return self._send(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}})
                member = _member_of(self.path)               # AI 팀: 누가 부르는지(?member=이름)
                if isinstance(msg, list):
                    out = [r for r in (srv.handle(m, member) for m in msg) if r is not None]
                    return self._send(200, out) if out else self._send(202)
                r = srv.handle(msg, member)
                return self._send(200, r) if r is not None else self._send(202)

        try:
            self.httpd = _Server(("127.0.0.1", int(port)), H)
        except OSError as e:
            self.httpd, self.error = None, f"{port}번 포트를 열지 못했습니다 ({e}) — 설정에서 다른 포트로 바꾸세요"
            return False
        self.httpd.daemon_threads = True
        self.port, self.error = self.httpd.server_address[1], ""
        self._save()
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return True

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None

    # ---- JSON-RPC
    def override_on(self, lvl: str = "control"):
        """앱이 스스로 띄운 AI가 도는 동안 허용 수준을 잠깐 올린다 — AI 팀처럼 여럿이 같이 돌면 **마지막 AI가 끝날 때** 치운다"""
        with self._ov_lock:
            self._ov_n += 1
            self.override = lvl

    def override_off(self):
        with self._ov_lock:
            self._ov_n = max(0, self._ov_n - 1)
            if not self._ov_n:
                self.override = None

    @property
    def override_users(self) -> int:
        return self._ov_n

    def lean(self) -> bool:
        try:
            return bool(self.api._settings.get().get("agent_lean", True))
        except Exception:  # noqa: BLE001
            return True

    def handle(self, msg, member: str = ""):
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if method is None or mid is None:                     # 응답·알림에는 답하지 않는다
            return None
        ok = lambda result: {"jsonrpc": "2.0", "id": mid, "result": result}   # noqa: E731
        if method == "initialize":
            want = params.get("protocolVersion")
            return ok({"protocolVersion": want if want in PROTOCOLS else PROTOCOLS[0], "capabilities": {"tools": {}},
                       "serverInfo": {"name": "gxw-ladder", "title": "GXW Projector", "version": "1"}, "instructions": INSTRUCTIONS})
        if method == "ping":
            return ok({})
        if method == "tools/list":
            lean = self.lean()
            return ok({"tools": [{"name": n, "description": f"[{LEVEL_KO[lvl]}] {short_desc(d) if lean else d}", "inputSchema": schema}
                                 for n, lvl, d, schema in TOOLS]})
        if method == "tools/call":
            return ok(self.call(params.get("name"), params.get("arguments") or {}, member))
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}

    def call(self, name, args, member: str = ""):
        entry = {"at": time.strftime("%H:%M:%S"), "tool": name, "args": json.dumps(args, ensure_ascii=False)[:200], "ok": False}
        if member:
            entry["member"] = member
        self.log.appendleft(entry)
        need = TOOL_LEVEL.get(name)
        team = getattr(self.api, "_team", None)
        tm = team if team is not None and member and team.member(member) else None    # AI 팀의 팀원이 부른 것
        ctx = None
        try:
            if need is None:
                raise ToolError(f"없는 도구: {name}")
            if LEVELS.index(self.level) < LEVELS.index(need):
                raise ToolError(f"사용자가 이 작업을 허락하지 않았습니다 (지금 허용: {LEVEL_KO.get(self.level, '꺼짐')}, 필요: {LEVEL_KO[need]}). "
                                f"사용자에게 앱의 설정 → AI 조작에서 허용 수준을 '{LEVEL_KO[need]}'(으)로 올려 달라고 하세요.")
            own = getattr(getattr(self.api, "_agent", None), "state", "") in ("starting", "running") or bool(tm)
            if tm is not None and need != "read" and getattr(self.api, "_outside_until", 0) > time.time():
                # 밖의 AI가 잡아 둠(gxw_agent_hold) — 멈추라고 한 뒤에도 끝나지 않은 앱 AI의 조작은 받지 않는다(밖의 시험을 깨지 않게)
                raise ToolError("받지 않았다 — 밖에서 다른 AI가 이 공장을 잡아 두었다(gxw_agent_hold). 지금 하던 일을 여기서 멈추고 짧게 보고할 것 — 앱이 그 일을 남겨 두었다가 나중에 이어서 하게 한다.")
            if need == "control" and not own and name not in HOLD_FREE:
                # **밖의** AI가 공장을 직접 맞추는 동안(조작 도구를 쓴 뒤 10분) 앱 QA의 자동 고치기·자동 다시 시작은 쉰다 —
                # 둘이 같이 고치면 서로 설계를 덮어쓰고 공장을 다시 시작해 실험이 깨진다(2026-11-23: QA가 합류 순서 단계를 바꿔 두 줄이 한 길에 같이 들어감).
                # 앱의 **자기** AI(qaagent·apiagent)가 부른 것은 멈추게 하지 않는다 — 예전엔 그 AI가 끝난 뒤에도 10분 동안 QA가 넋 놓고 있었다
                # (사용자: "QA에서도 넋 놓고 있다는 거잖아"). 앱 창 보기·화면 찍기는 공장을 바꾸지 않으니 멈추지 않는다.
                self.api._agent_hold = time.time() + 600
            try:
                self.api._tl.member = member if tm is not None else ""      # 지켜보는 도구가 '이 팀원에게 온 말'을 보고 일찍 돌아오게
            except Exception:  # noqa: BLE001
                pass
            # 고친 뒤의 확인은 사건으로(사용자: "테스트 동작할 때 아이템이 또 떨어지면 원인 분석, 재가동 프로세스로 곧바로" — 시간만 채우는 지켜보기로는 실패를 못 잡고 넋놓고 있었다)
            if name == "gxw_watch" and getattr(self.api, "_fix_at", 0) and not (args or {}).get("expect") and not (args or {}).get("until"):
                raise ToolError("받지 않았다 — 방금 래더·설계·장면을 고쳤다. 고친 것은 **사건으로** 확인한다: gxw_watch {expect: [{device, value, within, what}, …]} = "
                                "이 고침이 맞았으면 물건이 지나야 할 센서·넘어가야 할 단계의 차례(예: 떨어지던 자리 다음 센서가 켜짐). 안 일어나면 앱이 그 자리에서 missed를 준다 → 원인 분석 → 고치기 → reset → 다시.")
            blk = getattr(self.api, "_blocked", None)        # 길이 막힌 공장 — 다시 시작하기 전에는 지켜보기·시험을 받지 않는다
            stuck = None                                      # 고치는 도구 — 막힌 공장이었으면 고친 뒤 앱이 곧바로 다시 시작한다(아래 _auto_restart)
            scene_fix = name.startswith("gxw_scene_") and not (name == "gxw_scene_history" and not (args or {}).get("revert"))
            if name in FIX_TOOLS or scene_fix:
                try:
                    stuck = (blk if blk and time.time() - blk.get("at", 0) <= 900 else None) or self.api._meaningless()
                except Exception:  # noqa: BLE001
                    stuck = blk
            if blk and (name in BLOCKED_TOOLS or (name == "gxw_burst" and (args or {}).get("until"))):
                if time.time() - blk.get("at", 0) > 900:
                    self.api._blocked = None
                else:
                    raise ToolError(f"받지 않았다 — 공장의 길이 막혀 있다(안 일어난 것: {blk.get('what')}). 막힌 공장에서는 무엇을 시험해도 뜻이 없다. "
                                    "원인을 고쳤든 아직 못 찾았든 **먼저 gxw_start로 처음부터 다시 돌린 뒤** 다시 부를 것(그 자리를 한 번 보는 것 — gxw_screenshot · gxw_read_devices · gxw_program — 은 된다).")
            if name == "gxw_fio_refresh":                     # gxw_fio_button은 확인된 리셋일 때만 스스로 푼다 · gxw_reset은 장면을 안 되돌리니 안 푼다
                self.api._blocked = None
            if name not in LADDER_OK and not (args or {}).get("ladder_overwrite"):
                import aiteam
                lo = getattr(self.api, "_ladder_only", None)
                if lo and aiteam.is_design_write(name, args or {}) and lo():
                    raise ToolError(LADDER_ONLY)
            if name.startswith("gxw_team_"):
                if tm is None:
                    raise ToolError("AI 팀 모드가 켜져 있지 않거나 팀원이 아니다 — 이 도구는 앱의 AI 팀 안에서만 쓴다")
                try:
                    result = tm.tool(member, name, args)
                except PermissionError as e:
                    raise ToolError(str(e)) from None
            else:
                if tm is not None:                            # 조작 권한 · 지휘는 고치지 않음 · 줄 통째 set · 설계 잠금 · 다른 팀원에게 알림
                    try:
                        ctx = tm.guard(member, name, args)
                    except PermissionError as e:
                        raise ToolError(str(e)) from None
                try:
                    from gxw_ladder import sceneguard
                    with sceneguard.actor("ai"):                   # AI가 장면 파일을 고치면 기록에 'AI'로(백업·기록은 sceneguard가)
                        result = getattr(self.control, name)(args)
                except BaseException:
                    if ctx:
                        tm.after(member, name, ctx, False)
                    ctx = None
                    raise
            entry["ok"] = True
            try:                                              # 고친 때를 적고, 사건으로 확인하면 지운다(위의 '사건으로 확인' 규칙)
                if name in FIX_TOOLS or (scene_fix and name not in ("gxw_scene_settings",)):
                    self.api._fix_at = time.time()
                elif name == "gxw_watch" and ((args or {}).get("expect") or (args or {}).get("until")):
                    self.api._fix_at = 0
            except Exception:  # noqa: BLE001
                pass
            if need != "read" and self.changed:
                self.changed()
            note = tm.after(member, name, ctx, True) if ctx else ""
            ctx = None
            if stuck and not (isinstance(result, dict) and (result.get("ok") is False or result.get("error"))):
                if name in FIX_TOOLS:
                    note += self._auto_restart(member, tm)
                elif name not in ("gxw_scene_settings",):
                    note += ("\n\n[앱의 안내 — 시험이 의미 없어진 공장의 장면을 고쳤다] 고친 장면은 Factory IO가 다시 열어야 먹는다 → gxw_fio_refresh로 다시 열고 "
                             "gxw_start로 재가동한 뒤 gxw_watch {expect: [...]}로 그 구간을 확인할 것.")
            if name == "gxw_start" and isinstance(result, dict) and result.get("scene_not_reset") and tm is not None:
                try:                                          # 장면을 못 되돌렸다 — 사용자가 기록에서 바로 보게(AI는 시험을 멈추고 ■ → ▶를 부탁한다)
                    import aiteam
                    tm.post(aiteam.APP, aiteam.USER, "Factory IO 장면을 처음 상태로 되돌리지 못했습니다 — Factory IO에서 정지(■) 뒤 실행(▶)을 눌러 주세요. (" + str(result["scene_not_reset"])[:160] + ")", "notice")
                except Exception:  # noqa: BLE001
                    pass
            if name == "gxw_design_get" and isinstance(result, dict) and getattr(self.api, "_ladder_only", lambda: False)():
                result = {"ladder_only": LADDER_ONLY, **result}
            # AI가 하는 중에 사용자가 보낸 피드백 → 이 답 끝에 붙여 바로 읽힌다(팀원이면 그 팀원에게 온 팀 메시지)
            note += tm.note_text(member) if tm is not None else self._user_note()
            if not own:
                try:                                          # 밖에서 잡아 둔 동안 공장이 막혔다 — 앱은 리셋하지 않고 잡아 둔 쪽에 알린다
                    note += self.api.auto_reset_hold_note()
                except Exception:  # noqa: BLE001
                    pass
            try:                                              # 공장이 엉켰거나 수정을 넣고 다시 돌리지 않았으면 '다시 시작하라'를 붙인다(Api.agent_guide_text)
                note += self.api.agent_guide_text(name, args)
            except Exception:  # noqa: BLE001
                pass
            if isinstance(result, dict) and "_image" in result:      # 그림을 돌려주는 도구(gxw_screenshot)
                import base64
                data, mime = result["_image"]
                return {"content": [{"type": "image", "data": base64.b64encode(data).decode(), "mimeType": mime},
                                    {"type": "text", "text": str(result.get("text") or "") + note}], "isError": False}
            if self.lean():
                text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, separators=(",", ":"))
                text = fit_result(text)
            else:
                text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=1)
            return {"content": [{"type": "text", "text": text + note}], "isError": False}
        except ToolError as e:
            entry["error"] = str(e)
            return {"content": [{"type": "text", "text": str(e) + (tm.note_text(member) if tm is not None else self._user_note())}], "isError": True}
        except Exception as e:  # noqa: BLE001 — 도구 오류는 AI에게 그대로 알려 준다
            entry["error"] = f"{type(e).__name__}: {e}"
            return {"content": [{"type": "text", "text": f"오류: {type(e).__name__}: {e}"}], "isError": True}

    def _auto_restart(self, member: str, tm) -> str:
        """막힌 공장(시험이 의미 없어짐)에서 고치는 도구가 성공한 직후 — gxw_start와 같은 길로 공장을 다시 시작하고 그 결과를 한 줄로.
        (사용자 2026-12-01: "공정이 막히거나 컨베이어에 여러 아이템이 걸려서 더 이상 test가 의미가 없어지면 알아서 관련 사항 수정하고 공장 재가동하도록")"""
        ctx2 = None
        if tm is not None:
            try:
                ctx2 = tm.guard(member, "gxw_start", {})       # 공장 전체 잠금 — 다른 팀원이 쥐고 있으면 다시 시작하지 않는다
            except PermissionError as e:
                return f"\n\n[앱: 고쳤지만 공장을 다시 시작하지 못했다 — {e}] 잠금이 풀리면 gxw_start로 직접 다시 시작할 것."
        ok, r = False, {}
        try:
            r = self.api.auto_restart_after_fix() or {}
            ok = True
        except Exception as e:  # noqa: BLE001
            r = {"error": f"{type(e).__name__}: {e}"}
        finally:
            if ctx2:
                try:
                    tm.after(member, "gxw_start", ctx2, ok)
                except Exception:  # noqa: BLE001
                    pass
        try:
            self.api.agent_guide_text("gxw_start", {})        # 다시 시작했다 — 앱의 안내 시계도 처음부터
        except Exception:  # noqa: BLE001
            pass
        if not ok:
            return f"\n\n[앱: 고친 뒤 공장을 다시 시작하려다 실패했다 — {r.get('error')}] gxw_start로 직접 다시 시작할 것."
        if r.get("scene_not_reset"):
            return "\n\n[앱: 고친 뒤 공장을 다시 시작하려 했지만 " + str(r["scene_not_reset"])[:300] + "]"
        bits = [str(r.get("reset_by") or ("장면을 처음 상태로" if r.get("reset") else "장면은 그대로(제어 태그로 못 되돌림)"))]
        if r.get("signals"):
            bits.append("시작 신호 " + ", ".join(r["signals"]))
        if r.get("memory_cleared"):
            bits.append("PLC 메모리를 비움 — 저장된 시작 신호가 없다: gxw_start {signals: [...]}로 한 번 알려 줄 것")
        return ("\n\n[앱이 공장을 다시 시작했다 — 이제 같은 expect로 확인] 막힌 공장이라 고친 직후 앱이 gxw_start와 같은 길로 재가동했다(" + " · ".join(bits) + "). "
                "→ gxw_watch {expect: [...]}로 막혔던 구간의 사건(그 다음 센서·다음 단계)이 차례로 일어나는지 본다. 또 막히면(missed · 앱의 안내) 다음 원인을 고친다 — 같은 고침을 되풀이하지 말 것.")

    def _user_note(self) -> str:
        try:
            return self.api.agent_note_text()
        except Exception:  # noqa: BLE001 — 피드백을 못 붙여도 도구의 답은 간다
            return ""

    def info(self) -> dict:
        return {"level": self.level, "running": bool(self.httpd), "url": self.url if self.httpd else "", "token": self.token if self.httpd else "",
                "error": self.error, "log": list(self.log), "bridge": str(self.base / "tools" / "mcp_stdio.py")}
