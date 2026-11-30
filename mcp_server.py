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
    ("gxw_program", "read", "열린 프로그램을 글로: format=il(스텝 번호가 붙은 명령 목록) 또는 ladder(글자 래더).",
     _obj({"format": {"type": "string", "enum": ["il", "ladder"], "default": "il"}})),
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
    ("gxw_reset", "control", "모든 장치를 0으로(강제도 풀림).", _obj()),
    ("gxw_apply_program", "control", "명령 목록(한 줄에 명령 하나: 'LD X0', 'OUT Y20', 'MOV K1 D0')으로 프로그램을 통째로 바꿔 바로 시뮬레이터에 적용한다. "
     "원본 .gxw는 건드리지 않는다. save=true면 편집본으로 저장(다음에 열 때도 유지). 먼저 gxw_program으로 지금 것을 받을 것.",
     _obj({"il": {"type": "string"}, "save": {"type": "boolean", "default": False}}, ["il"])),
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
TOOL_LEVEL = {name: lvl for name, lvl, _, _ in TOOLS}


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

    def gxw_program(self, a):
        self._need_project()
        from gxw_ladder.ladder import render_ascii, step_numbers
        ins = self.api._loaded.instructions
        if a.get("format") == "ladder":
            return render_ascii(ins)
        steps = step_numbers(ins, self.api._loaded.cpu)
        return "\n".join(f"{steps[n]:5d}  {i}" for n, i in enumerate(ins))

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
        self._ok(self.api.plc_reset())
        return {"reset": True}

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
            return ok({"tools": [{"name": n, "description": f"[{LEVEL_KO[lvl]}] {d}", "inputSchema": schema} for n, lvl, d, schema in TOOLS]})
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
            if need == "control" and not own and name not in HOLD_FREE:
                # **밖의** AI가 공장을 직접 맞추는 동안(조작 도구를 쓴 뒤 10분) 앱 QA의 자동 고치기·자동 다시 시작은 쉰다 —
                # 둘이 같이 고치면 서로 설계를 덮어쓰고 공장을 다시 시작해 실험이 깨진다(2026-11-23: QA가 합류 순서 단계를 바꿔 두 줄이 한 길에 같이 들어감).
                # 앱의 **자기** AI(qaagent·apiagent)가 부른 것은 멈추게 하지 않는다 — 예전엔 그 AI가 끝난 뒤에도 10분 동안 QA가 넋 놓고 있었다
                # (사용자: "QA에서도 넋 놓고 있다는 거잖아"). 앱 창 보기·화면 찍기는 공장을 바꾸지 않으니 멈추지 않는다.
                self.api._agent_hold = time.time() + 600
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
            if need != "read" and self.changed:
                self.changed()
            note = tm.after(member, name, ctx, True) if ctx else ""
            # AI가 하는 중에 사용자가 보낸 피드백 → 이 답 끝에 붙여 바로 읽힌다(팀원이면 그 팀원에게 온 팀 메시지)
            note += tm.note_text(member) if tm is not None else self._user_note()
            try:                                              # 공장이 엉켰거나 수정을 넣고 다시 돌리지 않았으면 '다시 시작하라'를 붙인다(Api.agent_guide_text)
                note += self.api.agent_guide_text(name, args)
            except Exception:  # noqa: BLE001
                pass
            if isinstance(result, dict) and "_image" in result:      # 그림을 돌려주는 도구(gxw_screenshot)
                import base64
                data, mime = result["_image"]
                return {"content": [{"type": "image", "data": base64.b64encode(data).decode(), "mimeType": mime},
                                    {"type": "text", "text": str(result.get("text") or "") + note}], "isError": False}
            text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=1)
            return {"content": [{"type": "text", "text": text + note}], "isError": False}
        except ToolError as e:
            entry["error"] = str(e)
            return {"content": [{"type": "text", "text": str(e) + (tm.note_text(member) if tm is not None else self._user_note())}], "isError": True}
        except Exception as e:  # noqa: BLE001 — 도구 오류는 AI에게 그대로 알려 준다
            entry["error"] = f"{type(e).__name__}: {e}"
            return {"content": [{"type": "text", "text": f"오류: {type(e).__name__}: {e}"}], "isError": True}

    def _user_note(self) -> str:
        try:
            return self.api.agent_note_text()
        except Exception:  # noqa: BLE001 — 피드백을 못 붙여도 도구의 답은 간다
            return ""

    def info(self) -> dict:
        return {"level": self.level, "running": bool(self.httpd), "url": self.url if self.httpd else "", "token": self.token if self.httpd else "",
                "error": self.error, "log": list(self.log), "bridge": str(self.base / "tools" / "mcp_stdio.py")}
