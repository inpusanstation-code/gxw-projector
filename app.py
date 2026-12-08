"""GXW Projector — GX Works2 프로젝트(.gxw)를 읽어 래더로 보여 주고, 소프트 PLC로 돌리며 Factory IO와 연결하는 데스크톱 앱
(스타터 키트에서 시작)

이 앱의 기능(gxw_ladder 패키지):
- .gxw 읽기(OLE 안의 MELSEC 중간 코드 해석) 또는 명령어 목록 CSV/텍스트 읽기
- 래더 그리기 + 실시간 모니터(통전 표시), 접점 눌러 강제 ON/OFF, D 값 바꾸기
- Factory IO 'Modbus TCP/IP Server' 드라이버에 연결: 센서 → X, Y/M → 액추에이터, D ↔ 레지스터
- AI 질문 창에서 고른 회로(렁) 설명

뼈대에 이미 들어 있는 것:
- 설정 저장(data/settings.json, 키는 넣지 않음) + API 키는 keystore(자격 증명 관리자)
- AI 연결(llm.py): 공급자 4종, 서버 붐빔 재시도 안내·취소, 모델 목록, 연결 시험
- 질문 창: 스트리밍 답변 + 이어 묻기(앞 질문·답변을 함께 보냄) + 멈춤
- 화면 호출 줄(_js): AI 스레드가 화면을 기다리지 않게 전용 스레드가 순서대로 보낸다
- 시작할 때 WebView2 확인

새 기능은 Api에 메서드를 더하고 web/app.js에서 api("이름", ...)로 부른다.
무거운 작업(큰 라이브러리 import, 오래 도는 분석)은 창과 같은 프로세스에서 하지 말고 별도 프로세스로 돌린다
(같은 프로세스에서 하면 창까지 '응답 없음'이 된다).
"""
import collections
import json
import math
import os
import re
import shutil
import sys
import threading
import time
import uuid
from pathlib import Path

import webview

import gxw_ladder
from gxw_ladder.decoder import LAST_FORMS, learn_from_listing, load_opcode_file, norm_code, save_opcode
from gxw_ladder.ilcsv import gxw2_csv_bytes, load_il, parse_il_text, to_il_text
from gxw_ladder.opcua_server import OpcUaBridge
from gxw_ladder.plc import unsupported
from gxw_ladder.ladder import build_ladder, kind, layout_rung, render_ascii, split_rungs, step_numbers
from gxw_ladder.ladedit import ConvertError, compile_segments, grid_from_layout
from gxw_ladder.runtime import FactoryIOLink, Runtime, ServerLink, auto_mapping, load_mapping
from gxw_ladder import sceneguard

import aicli
import keystore
import mcp_server
import updater
import llm
import prompts
import tutor
import fiorefresh
import flowauto
import fixer
import scenegen
import trial
import worksave
from webview2 import require_webview2

APP_NAME = "GXW Projector"
_FD = getattr(webview, "FileDialog", None)                       # pywebview 5.3+ (예전 이름 OPEN_DIALOG는 경고가 뜸)
OPEN_DLG = _FD.OPEN if _FD else webview.OPEN_DIALOG
SAVE_DLG = _FD.SAVE if _FD else webview.SAVE_DIALOG
FOLDER_DLG = _FD.FOLDER if _FD else webview.FOLDER_DIALOG
BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
SETTINGS_FILE = DATA / "settings.json"
MAPS = DATA / "maps"                            # 프로젝트별 I/O 매핑(Factory IO 주소)
INSTALL_BLOCKED = ("원본 장면에 설비를 넣는 것은 막아 두었습니다 — 처음 판이 넣은 장면을 Factory IO가 열지 못했습니다(백업으로 되돌림). "
                   "[사본 장면에 넣어 시험]으로 만든 사본이 Factory IO에서 제대로 열리는 것을 확인한 뒤에 풀 수 있습니다.")
LESSONS = DATA / "lessons"                      # 완성 뒤 학생용 구현 방법 설명(프로젝트마다)
EDITS = DATA / "edits"                          # 고친 명령어 목록(원본 .gxw는 건드리지 않는다)
OPCODE_FILE = DATA / "opcodes.json"             # 사용자가 가르친 명령 코드
GRID_COLS = 9                                   # 래더 격자의 접점 칸 수(가장 넓은 회로가 더 넓으면 그만큼)

DEFAULTS = {
    "auto_reset": True,                         # 막힌 공장(걸림·쌓임·선 단계)이 오래 그대로면 앱이 스스로 확인되는 리셋(같은 막힘에 3번까지)
    "bunch_sec": 10,                            # 뭉침 판정 — 컨베이어·가공기 앞에 물건이 붙어 이만큼(1배속 실제 초) 서 있으면 시험이 의미 없음
    "bunch_reset_sec": 30,                      # 걸림·뭉침이 이만큼 그대로면 앱이 자동 리셋(같은 막힘 3번까지)
    "bunch_ok": [],                             # 뭉침으로 보지 않는 센서(일부러 버퍼로 쓰는 자리 — 장치 목록 · 매핑의 bunch_ok도)
    "auto_reset_hold_sec": 90,                  # 밖의 AI가 잡아 둔 동안: 막힘이 이만큼 그대로이고 잡아 둔 쪽이 고치지·리셋하지 않았으면 앱이 리셋
    # AI
    "provider": "gemini",                       # gemini | ollama | anthropic | openrouter | openai | cli(구독 플랜)
    "cli_tool": "claude",                       # 구독 플랜 도구: claude(Claude Code) | codex(ChatGPT) | gemini(Gemini CLI)
    "cli_model": "",                            # 비우면 도구의 기본 모델
    "gemini_model": "gemini-2.5-flash",
    "ollama_url": "http://127.0.0.1:11434",
    "ollama_urls": [],                          # 저장한 다른 주소들 [{"name", "url"}] — 연결이 안 되면 차례로 시도
    "ollama_model": "",
    "ollama_ctx": 8192,
    "anthropic_model": "claude-sonnet-5-5",
    "openai_url": "https://api.openai.com/v1",
    "openai_model": "gpt-4o-mini",
    "openrouter_model": "",                     # OpenRouter 모델 id (…:free는 무료)
    # 화면
    "level": "beginner",                        # beginner | intermediate | advanced
    "ai_scroll": "follow",                      # AI가 쓰는 동안: follow(끝을 따라감) | hold(첫 부분에 멈춰 둠)
    "drag_scroll": "grab",                      # 오른쪽 버튼 끌기: grab(종이를 잡아 끌듯) | follow(마우스 방향) | off
    "drag_scroll_speed": 3,
    "font_scale": 1,
    "theme": "light",                           # 화면 색: light | dark | system(Windows 설정 따라) — web/dark.css는 tools/make_dark.py가 만든다
    "dark_style": "warm",                       # 다크 모드 색: warm(따뜻한 숯) | gray(부드러운 회색) | navy(깊은 밤) | forest(숲) | contrast(고대비)
    "start_view": "home",                       # 앱을 켰을 때 첫 화면 (home | last)
    "last_view": "home",
    # PLC / Factory IO
    "recent": [],                               # 최근 연 파일 [{"path", "title", "at"}]
    "saves": [],                                # 앱의 세이브 폴더 밖에 저장한 작업 세이브 파일(.gxwsave) 경로들 — 불러오기 목록에 같이 보인다
    "reopen_last": True,                       # 켤 때 마지막 파일 다시 열기
    "autosave": True,                           # 고친 프로그램(편집본)을 고칠 때마다 앱 데이터에 저장 — 다시 켜도 이어진다
    "fio_host": "127.0.0.1",
    "fio_port": 502,
    "fio_unit": 1,
    "scan_ms": 20,
    "fio_exe": "",                              # Factory IO 실행 파일(새로 고침이 닫기 전에 알아내 적어 둔다 — 꺼져 있을 때 다시 켜려고)
    "ai_vision": True,                          # 해설·문제 고치기에 Factory IO 화면 캡처를 함께 보낸다(그림을 읽는 모델만 — 못 받으면 그림 없이)
    "scene_install_ok": True,                   # 장면 파일에 설비를 넣는 것을 원본에도 허용 — 사본을 Factory IO 2.5.10에서 열어 확인했다(자리는 정수). 넣은 뒤 못 열면 scene_open_check가 백업으로 되돌린다
    "fio_audio": False,                         # Factory IO 소리 — 기본 끔(사용자: "audio는 끔 상태를 기본으로"), 새로 고침할 때마다 auto.cfg에 적는다
    "fio_speed": 4,                             # Factory IO 재생 배속(1~4) — 사용자: "기본은 4배속으로"
    "scene_edit": "ask",                        # 앱이 스스로 장면 파일을 고치는 일(위 카메라·제어 태그 잇기·드라이버 바꾸기): ask(장면마다 한 번 묻기) | auto(묻지 않고) | never(안 함)
    "scene_edit_ok": {},                        # ask일 때 장면마다의 대답 {정규화한 경로: true|false}
    "fio_cam_first": 0,                         # 저장된 카메라의 첫 번호 — 0이 맞다(사용자 PC의 두 화면으로 확인: 5를 보내면 파일의 여섯째 카메라). 예전 열쇠 fio_cam_base(1로 잘못 맞춰 둔 값)는 버린다
    "fix_auto": False,                          # 문제 고치기: AI의 수정안을 확인 없이 바로 적용(기본은 확인 후 적용)
    "ai_enabled": False,                        # AI 도우미(질문 창) — 이 앱은 조작·제어 도구라 기본은 숨김
    "open_autorun": False,                      # 파일을 열면 바로 RUN
    "resume_mode": "reset",                     # 앱을 다시 켤 때: reset = 앱이 꺼진 동안 공장이 계속 돌았으면(일시정지 못 함 · OPC 저장소가 출력을 붙잡음) PLC 메모리를 되살리지 않고 확인되는 리셋으로 처음부터 / resume = 늘 되살림
    "open_autoconnect": "none",                 # 파일을 열면 연결: none | modbus | opc | both
    # Modbus 역할 (ModbusHD처럼 네 가지): 마스터 쪽 = TCP 클라이언트(tcp) | RTU 마스터(rtu), 슬레이브 쪽 = TCP 서버(tcp) | RTU 슬레이브(rtu)
    "mb_role": "tcp_client",                    # 화면에서 마지막으로 고른 역할 (tcp_client | tcp_server | rtu_master | rtu_slave)
    "mb_master": "tcp",
    "mb_slave": "tcp",
    "mb_srv_host": "127.0.0.1",                 # TCP 서버가 열 주소 — 다른 PC의 마스터가 붙으려면 0.0.0.0
    "mb_srv_port": 502,
    "mb_srv_unit": 1,                           # RTU 슬레이브 번호
    "mb_serial": "",                            # RTU 마스터 직렬 포트 (COM3)
    "mb_serial_slave": "",                      # RTU 슬레이브 직렬 포트
    "mb_baud": 9600,
    "mb_parity": "N",                           # N | E | O
    "mb_stopbits": 1,
    "opc_host": "127.0.0.1",                    # 다른 PC의 Factory IO·SCADA가 붙으려면 0.0.0.0
    "opc_port": 4840,
    # AI 조작 창구 (이 PC 안에서만 열리는 MCP 서버 — mcp_server.py)
    "mcp_level": "off",                         # off | read(보기만) | setup(파일·매핑·연결·설정) | control(RUN·장치 쓰기·프로그램 고치기까지)
    "mcp_port": 8770,
    "ai_team": [],                              # AI 팀 모드의 팀원 [{name, role coord|worker, scope(잘 맞는 범위)}] — 비면 aiteam.DEFAULT_MEMBERS
    "ai_team_max": 4,                           # AI 팀이 동시에 돌리는 AI 최대 수(모자라면 도우미를 더 띄운다)
    # 업데이트 (GitHub inpusanstation-code/gxw-projector main)
    "update_auto": True,                        # 켤 때·창으로 돌아올 때·30분마다 확인
    "update_interval_min": 30,
}


class Settings:
    """설정 파일 읽기·쓰기. 키는 여기 넣지 않는다(keystore)."""
    def __init__(self):
        self._lock = threading.Lock()
        DATA.mkdir(exist_ok=True)
        try:
            saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        moved = keystore.migrate_plain(saved)
        self.data = {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS}}
        if moved:
            self._write()

    def _write(self):
        tmp = SETTINGS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(SETTINGS_FILE)

    def update(self, **patch):
        with self._lock:
            self.data.update({k: v for k, v in patch.items() if k in DEFAULTS})
            self._write()
            return dict(self.data)

    def get(self):
        with self._lock:
            return dict(self.data)


def _il_text(ins) -> str:
    """명령 목록을 flowgen.build_il이 내는 글과 견줄 수 있게(END 포함, 한 줄에 하나)"""
    return "\n".join(str(i) for i in ins)


LADDER_KEEP = "이 프로젝트는 열어 둔 래더를 그대로 돌립니다 — 공정 설계로 다시 만들면 래더가 통째로 바뀌어 막아 두었습니다"


_BRIEF_LOCK = threading.RLock()                              # 발표 브리핑의 파일·그림을 고치는 동안


class Api:
    def __init__(self):
        self._window = None
        self._settings = Settings()
        sceneguard.configure(DATA)                   # 앱이 장면 파일을 고친 기록(data/scene_edits.log)
        self._stops = {}         # 질문 id → threading.Event (멈춤)
        self._jsq, self._jsq_cv, self._jsq_thread = collections.deque(), threading.Condition(), None   # 화면 호출 줄 (_js)
        llm.OLLAMA_SWITCHED = lambda url: self._settings.update(ollama_url=url)
        self._rt = None          # Runtime (소프트 PLC + Factory IO 연결)
        self._loaded = None      # gxw_ladder.Loaded
        self._rt_lock = threading.Lock()
        self._opc = None         # OpcUaBridge
        self._auto = {}          # 열 때 자동으로 한 것(RUN·연결)
        self._upd = updater.Updater(BASE, DATA, lambda: keystore.get("github_token")[0])
        self._upd_info = None    # 마지막 확인 결과
        self._upd_ready = None   # 받아 둔 업데이트(다시 시작 대기)
        self._rec = fixer.Recorder(self)             # 장치가 바뀐 순간의 기록 — 문제 고치기에서 AI의 눈
        self._fio_pid_at, self._fio_pid_val, self._fio_view_logged = 0.0, None, False
        self._stream = None                          # Factory IO 화면의 연속 영상 서버(fiostream.Stream) — 처음 쓸 때 켠다
        self._embed = None                           # Factory IO의 진짜 창을 앱의 화면 자리에 붙이기(fioembed.Embed) — 화면이 켜면
        self._trial = None                           # 자동 시운전(trial.Trial) — 한 번에 하나
        self._refresh = None                         # Factory IO 새로 고침(fiorefresh.Refresh) — 한 번에 하나
        self._scene_jobs = {}                        # 장면에서 래더 만들기 작업(scene_generate)
        self._fio_srv, self._fio_srv_at = None, 0.0   # 응답하는 Factory IO Modbus 서버(15초 기억)
        self._fio_ctl = None                         # 제어 태그 주소(fio_controls가 채움)
        self._ctl_scene = ""                         # 공정 설계 창에서 마지막으로 고른 장면 파일
        self._fixes, self._fix_undo = {}, []         # 수정안 id → {state, plan, …} / 되돌리기 더미
        self._tutor_notes, self._tutor_rev = [], 0   # 앱 밖 AI가 보낸 해설 (tutor_note)
        self._ui_rev = 0         # AI(조작 창구)가 뭔가 바꾸면 올린다 → 화면이 plc_state에서 보고 다시 읽는다
        self._mcp = mcp_server.McpServer(self, BASE, DATA)
        self._mcp.changed = self._bump_ui
        self._original = None    # 파일에서 읽은 그대로의 명령 목록 (편집 되돌리기용)
        self._edited = False
        try:
            load_opcode_file(OPCODE_FILE)
        except (OSError, ValueError):
            pass
        self._proven_start()                         # 끝까지 돈 줄의 모양을 적어 두는 스레드(proven.py)
        self._ship_start()                           # 자동 출고(shiprule.py) — 설정이 있을 때만 일한다

    # ---------- 화면 호출 ----------
    def _js(self, fn, *args):
        """화면 함수 호출을 줄 세워 전용 스레드가 순서대로 보낸다 — 부른 쪽(AI 스트리밍 등)은 화면을 기다리지 않음.
        evaluate_js는 화면(UI 스레드)이 처리할 때까지 기다리므로, 화면이 바쁠 때 직접 부르면 AI 스레드와 창 전환이 같이 묶여 멈출 수 있다.
        같은 답변의 onChunk가 밀려 있으면 하나로 합친다."""
        if self._window is None:
            return
        with self._jsq_cv:
            q = self._jsq
            if fn == "onChunk" and q and q[-1][0] == "onChunk" and q[-1][1][0] == args[0]:
                q[-1] = ("onChunk", (args[0], q[-1][1][1] + args[1]))
            else:
                q.append((fn, args))
            if not self._jsq_thread:
                self._jsq_thread = threading.Thread(target=self._js_pump, daemon=True)
                self._jsq_thread.start()
            self._jsq_cv.notify()

    def _js_pump(self):
        while True:
            with self._jsq_cv:
                while not self._jsq:
                    self._jsq_cv.wait()
                fn, args = self._jsq.popleft()
            w = self._window
            if w is None:
                continue
            a = ",".join(json.dumps(x, ensure_ascii=False) for x in args)
            try:
                w.evaluate_js(f"window.{fn}&&window.{fn}({a})")
            except Exception:
                pass

    # ---------- 시작·설정 ----------
    def _llm(self):
        """설정 + 키(자격 증명 관리자)로 LLM을 만든다. 키는 설정 파일에 저장되지 않는다"""
        return llm.LLM({**self._settings.get(), **keystore.all_keys()})

    def init(self):
        s = self._settings.get()
        return {"ok": True, "app_name": APP_NAME, "settings": s, "ai_label": self._llm().label,
                "project": self._project_json() if self._loaded else None,
                "ai_local": llm.is_local(s), "keys": keystore.status(), "keyring": keystore.available()}

    # ---------- 자동 세팅 (autosetup.py) ----------
    def auto_setup_plan(self, hint="", use_ai=True, chosen=None):
        """이 PC의 상황을 조사해 연결·매핑 안을 만든다(바꾸지는 않는다). AI 연결이 되면 다듬고, 안 되면 규칙으로 만든 안.
        chosen = 사용자가 고른 선택지({"scene": 장면 경로, "mapping": 방식}) — 안의 choices에서 고른 것"""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        import autosetup
        chosen = chosen if isinstance(chosen, dict) else {}
        s = autosetup.survey(self._mcp.control, chosen)
        plan, ai_error = autosetup.rule_plan(s, chosen), ""
        if use_ai:
            try:
                plan = autosetup.ai_plan(self._llm(), s, str(hint or "")[:6000], plan)
            except llm.LLMError as e:
                ai_error = str(e)
            except Exception as e:  # noqa: BLE001 — AI가 엉뚱한 것을 줘도 규칙 안으로 계속한다
                ai_error = f"{type(e).__name__}: {e}"
        return {"ok": True, "plan": plan, "diff": autosetup.diff(s, plan), "ai_error": ai_error, "ai_label": self._llm().label,
                "role_label": autosetup.ROLE_KO[plan["role"]],
                "found": {"tcp": s["probe"]["tcp"], "serial": [p["port"] for p in s["probe"]["serial_ports"]], "connections": s["connections"],
                          "factoryio": {"running": s["factoryio"]["process"]["running"], "server": s["factoryio"]["server"],
                                        "scene": s["factoryio"]["scene"]["name"] if s["factoryio"]["scene"] else "",
                                        "guess": s["factoryio"]["scene_guess"]}}}

    def auto_setup_apply(self, plan, connect=True, run=False):
        """사용자가 확인한 안을 적용: 설정 → 매핑 저장 → (고르면) 연결 → (고르면) RUN"""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        import autosetup
        chosen = (plan or {}).get("chosen") if isinstance((plan or {}).get("chosen"), dict) else {}
        s = autosetup.survey(self._mcp.control, chosen)
        source = (plan or {}).get("source")
        plan = autosetup.clean(plan or {}, s, autosetup.rule_plan(s, chosen))  # 화면을 거쳐 온 것도 한 번 더 검사
        if (s.get("factoryio") or {}).get("scene"):                            # 고른(또는 추정한) 장면을 이 파일에 기록
            plan["mapping"] = {**plan["mapping"], "scene": s["factoryio"]["scene"]["path"]}
        if plan["settings"]:
            self._settings.update(**plan["settings"])
        r = self.save_mapping(plan["mapping"])
        if not r.get("ok"):
            return r
        conn_error = ""
        if connect and plan["role"] != "none":
            try:
                self._mcp.control.gxw_connect({"role": plan["role"]})
            except mcp_server.ToolError as e:
                conn_error = str(e)
        if run and not conn_error:
            self.plc_run(True)
        return {"ok": True, "project": self._project_json(), "settings": self._settings.get(), "role": plan["role"], "source": source,
                "connected": bool(connect and plan["role"] != "none" and not conn_error), "connect_error": conn_error, "running": bool(run and not conn_error)}

    def link_auto(self, mode="modbus"):
        """공장 연결을 한 번에(단계 막대의 ③): Factory IO 찾기 → I/O 자동 할당(규칙 안) → Modbus 연결 / OPC UA 서버 → PLC RUN → Factory IO 실행.
        mode = modbus | opc | both. 된 것·안 된 것을 steps[{what, ok, note}]로 — 안 된 것이 있어도 끝까지 간다."""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        mode = mode if mode in ("modbus", "opc", "both") else "modbus"
        steps = []

        def step(what, ok, note=""):
            steps.append({"what": what, "ok": bool(ok), "note": str(note or "")})

        try:
            r = self.auto_setup_plan("", False, {})
        except Exception as e:  # noqa: BLE001
            r = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        if not r.get("ok"):
            return {"ok": False, "error": r.get("error") or "조사하지 못했습니다"}
        plan, fio, d = r["plan"], r["found"]["factoryio"], r["diff"]
        srv = fio.get("server")
        step("Factory IO 찾기", fio.get("running") or srv,
             (f"Modbus 서버 {srv['host']}:{srv['port']}" if srv and mode != "opc" else "켜져 있습니다" if fio.get("running") and mode == "opc" else "켜져 있지만 Modbus 서버가 응답하지 않습니다" if fio.get("running") else "Factory IO가 꺼져 있습니다")
             + (f" · 장면 {fio['scene']}" + (" (추정)" if fio.get("guess") else "") if fio.get("scene") else ""))
        want_mb = mode in ("modbus", "both")
        had_scene = bool(self._rt.mapping.get("scene"))
        try:
            a = self.auto_setup_apply(plan, connect=False, run=False)
        except Exception as e:  # noqa: BLE001
            a = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        n = len(d["mapping"]) + len(d["names"])
        m = self._rt.mapping
        total = sum(len(m.get(t) or {}) for t in ("inputs", "outputs", "input_registers", "holding_registers"))
        step("I/O 자동 할당", a.get("ok") and total, (f"장치 {total}개가 이어져 있습니다" + (f" (이번에 {n}곳 고침)" if n else "")) if a.get("ok") and total
             else a.get("error") or "이을 입출력을 찾지 못했습니다 — Factory IO에서 장면을 열어 두면 태그대로 잇습니다")
        # 제어 태그(실행·일시정지·리셋·카메라)가 장면의 드라이버에 안 이어져 있으면 여기서 이어 준다 — 사용자: "이 부분까지 한번에 해주도록"
        scene = self._rt.mapping.get("scene") or ""
        if want_mb and scene and Path(scene).is_file():
            if had_scene or not fio.get("guess"):
                w = self.scene_wire_controls(scene, auto=True)
                added = w.get("added") or []
                step("제어 태그 잇기 (실행 · 카메라)", w.get("ok"),
                     (f"{len(added)}개를 장면 파일에 이었습니다 — Factory IO가 장면을 다시 열어야 적용됩니다" if added else
                      "장면 파일은 고치지 않았습니다(설정 → Factory IO 장면 파일에서 허락하면 이어 줍니다)" if w.get("skipped") else "이미 이어져 있습니다") if w.get("ok") else w.get("error"))
                if w.get("ok") and added:                    # 장면을 다시 열어야 한다 → 화면이 이어서 [Factory IO 새로 고침](다시 열기 → 연결 → 실행)을 돌린다
                    self.plc_run(True)
                    self._settings.update(open_autoconnect=mode)
                    return {"ok": True, "steps": steps, "all": False, "need_reopen": True, "scene": scene,
                            "project": self._project_json(), "settings": self._settings.get()}
            else:
                step("제어 태그 잇기 (실행 · 카메라)", True, "어느 장면인지 추정뿐이라 장면 파일은 건드리지 않았습니다 — 카메라 전환이 필요하면 Factory IO 화면 창에서 장면을 이으세요")
        if want_mb:
            conn_error = ""
            if plan["role"] == "none":
                conn_error = "응답하는 Modbus 서버를 찾지 못했습니다"
            else:
                try:
                    self._mcp.control.gxw_connect({"role": plan["role"]})
                except Exception as e:  # noqa: BLE001
                    conn_error = str(e)
            ok = not conn_error and bool(self._rt.link and self._rt.link.connected)
            step("Modbus 연결", ok, "" if ok else (conn_error + " — " if conn_error else "") +
                 "Factory IO에서 장면을 열고 DRIVERS → Modbus TCP/IP Server → CONNECT 한 뒤 다시 누르세요 (아래 [Factory IO 다시 열어 연결]이 대신 해 줍니다)")
        if mode in ("opc", "both"):
            try:
                o = self.opc_start()
            except Exception as e:  # noqa: BLE001
                o = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            step("OPC UA 서버", o.get("ok"), (o.get("opc") or {}).get("endpoint", "") if o.get("ok") else o.get("error"))
        self.plc_run(True)
        step("PLC RUN", True)
        if want_mb:
            try:
                self.fio_controls()
                c = self.fio_control("run", True)
            except Exception as e:  # noqa: BLE001
                c = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            step("Factory IO 실행(▶)", c.get("ok"), "" if c.get("ok") else (c.get("error") or "") + " — Factory IO에서 ▶를 직접 눌러도 됩니다")
            if c.get("ok"):
                note = self._speed_auto()
                if note:
                    step(f"재생 배속 ({self._settings.get().get('fio_speed', 4)}배)", note.startswith("배속 "), note)
        self._settings.update(open_autoconnect=mode)        # 다음에 이 파일을 열면 같은 방식으로 바로 연결
        return {"ok": True, "steps": steps, "all": all(x["ok"] for x in steps), "project": self._project_json(), "settings": self._settings.get(),
                "scene_ask": self._scene_ask_payload(scene)}

    def _bump_ui(self):
        self._ui_rev += 1

    def _mcp_apply(self):
        """설정(mcp_level·mcp_port)에 맞춰 AI 조작 창구를 켜거나 끈다"""
        s = self._settings.get()
        if s.get("mcp_level", "off") == "off":
            self._mcp.stop()
            self._mcp.error = ""
        elif not self._mcp.httpd or mcp_server.want_port(s) not in (0, self._mcp.port):
            self._mcp.start(mcp_server.want_port(s))

    def mcp_info(self, new_token=False):
        """설정 창에 보여 줄 것: 켜졌는지·주소·토큰·등록 명령·최근에 AI가 부른 기록"""
        if new_token:
            self._mcp.new_token()
        i = self._mcp.info()
        py = BASE / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if i["running"]:
            i["claude_code"] = f'claude mcp add --transport http gxw-ladder {i["url"]} --header "Authorization: Bearer {i["token"]}"'
            i["stdio"] = json.dumps({"mcpServers": {"gxw-ladder": {"command": str(py), "args": [i["bridge"]]}}}, ensure_ascii=False, indent=2)
        return {"ok": True, "mcp": i}

    def save_settings(self, patch):
        s = self._settings.update(**(patch or {}))
        if patch and ("cli_model" in patch or "cli_tool" in patch):      # 모델·도구를 바꿨다 — 지난번에 답한 모델 이름은 이제 이 연결의 것이 아니다
            aicli.LAST_MODEL.clear()
        if patch and ("mcp_level" in patch or "mcp_port" in patch):
            self._mcp_apply()
        return {"ok": True, "settings": s, "ai_label": self._llm().label, "ai_local": llm.is_local(s)}

    def set_key(self, name, value):
        try:
            if (value or "").strip():
                keystore.put(name, value)
            else:
                keystore.delete(name)
        except keystore.KeyStoreError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True, "keys": keystore.status()}

    # ---------- AI ----------
    def list_models(self, provider):
        s, keys = self._settings.get(), keystore.all_keys()
        if provider == "gemini":
            models = llm.gemini_models(keys["gemini_key"])
        elif provider == "ollama":
            models = llm.ollama_models(s["ollama_url"])
        elif provider == "openai":
            models = llm.openai_models(s["openai_url"], keys["openai_key"])
        elif provider == "openrouter":
            models = llm.openrouter_models()
        elif provider == "anthropic":
            models = llm.anthropic_models(keys["anthropic_key"])
        else:
            models = []
        return {"ok": True, "models": models}

    def cli_status(self):
        """구독 플랜 도구들이 이 PC에 있는지 (설정 창)"""
        return {"ok": True, "tools": aicli.status()}

    def cli_login(self, tool):
        """그 도구의 로그인 창을 연다 — 사용자가 브라우저로 구독 계정에 로그인"""
        try:
            return {"ok": True, "note": aicli.open_login(tool)}
        except aicli.CliError as e:
            return {"ok": False, "error": str(e)}
        except OSError as e:
            return {"ok": False, "error": f"창을 열지 못했습니다: {e}"}

    def ai_test(self):
        """지금 고른 공급자로만 짧게 시험한다(다른 공급자의 설정은 보지 않는다). 결과는 기억해 ai_status가 보여 준다."""
        sig = self._ai_sig()
        try:
            out = self._llm().chat("Reply with exactly: OK", "ping", max_tokens=20, temperature=0,
                                   timeout=180 if self._settings.get().get("provider") == "cli" else 30)
        except llm.LLMError as e:
            self._ai_tested = {"sig": sig, "ok": False, "at": time.time(), "note": str(e)[:300]}
            return {"ok": False, "error": str(e), "status": self.ai_status()["status"]}
        self._ai_tested = {"sig": sig, "ok": True, "at": time.time(), "note": out.strip()[:80]}
        return {"ok": True, "reply": out.strip()[:80], "status": self.ai_status()["status"], "ai_label": self._llm().label}

    def _ai_sig(self):
        """지금 고른 연결(공급자 · 도구 · 모델 · 주소) — 바뀌면 지난 시험 결과는 이 연결의 것이 아니다"""
        s = self._settings.get()
        p = s.get("provider")
        return "|".join(str(x) for x in ((p, s.get("cli_tool"), s.get("cli_model")) if p == "cli" else
                                         (p, s.get(f"{p}_model"), s.get(f"{p}_url", ""))))

    def ai_status(self):
        """AI 연결이 지금 어떤 상태인가(설정 창 맨 위 · 상태 막대) — AI를 부르지 않고 알 수 있는 것만:
        방식(구독 플랜 | API 키 | 내 PC) · 공급자·모델 · 준비됐는가(ok 연결됨 | ready 준비됨·시험 전 | no 안 됨) · 무엇이 빠졌는지 · 마지막 연결 시험.
        (사용자: "구독 플랜인지 api 연결인지 연결됐다는 건지 안 됐다는 건지 알 수가 없으니")"""
        s = self._settings.get()
        p = s.get("provider") or ""
        names = {"cli": "구독 플랜", "gemini": "Gemini", "ollama": "Ollama", "anthropic": "Claude API", "openrouter": "OpenRouter", "openai": "OpenAI API · 호환 서버"}
        st = {"provider": p, "kind": "sub" if p == "cli" else ("local" if llm.is_local(s) else "api"), "state": "ready", "title": "", "detail": "", "todo": "",
              "name": names.get(p, p), "model": ""}
        if p == "cli":
            tool = s.get("cli_tool") or "claude"
            t = aicli.status().get(tool) or {}
            pick = (s.get("cli_model") or "").strip()
            used = aicli.LAST_MODEL.get(tool, "")
            st["name"] = t.get("name") or tool
            st["model_pick"], st["model_used"] = pick, used
            # 고른 것(별명) + 실제로 답한 모델(도구가 알려 준 정식 이름 — 한 번 써 본 뒤에만 안다)
            st["model"] = (used + (f" (고른 것: {pick})" if pick and pick != used else " (도구의 기본)" if not pick else "")) if used else \
                ((pick + " — 정식 이름은 [연결 시험]을 하면 표시") if pick else "도구의 기본 모델 — 이름은 [연결 시험]을 하면 표시")
            if not t.get("path"):
                st["state"], st["todo"] = "no", f"{st['name']}이(가) 이 PC에 설치돼 있지 않습니다 — 아래 설치 명령을 실행하고 [다시 확인]"
            else:
                lg = aicli.login_state(tool)
                if lg["known"] and not lg["logged_in"]:
                    st["state"], st["todo"] = "no", "설치는 됐지만 로그인돼 있지 않습니다 — [로그인 창 열기]로 구독 계정에 로그인하세요"
                elif lg["known"]:
                    st["state"] = "ok"
                    st["detail"] = "로그인됨" + (f" · {lg['plan'].capitalize()} 플랜" if lg["plan"] else "") + (" · API 키로 로그인(구독 아님)" if lg["method"] and lg["method"] != "claude.ai" else "")
                else:
                    st["todo"] = "설치됨 — 로그인 여부는 이 도구에서 미리 알 수 없습니다. [연결 시험]으로 확인하세요"
        elif p == "ollama":
            st["model"] = s.get("ollama_model") or ""
            if not st["model"]:
                st["state"], st["todo"] = "no", "모델을 고르지 않았습니다 — [목록]을 눌러 고르세요"
        else:
            key = keystore.status().get(f"{p}_key") or {}
            st["model"] = s.get(f"{p}_model") or ""
            local = st["kind"] == "local"
            if not key.get("set") and not local:
                st["state"], st["todo"] = "no", "API 키가 없습니다 — 아래 칸에 키를 넣으세요"
            elif not st["model"]:
                st["state"], st["todo"] = "no", "모델을 고르지 않았습니다 — [목록]을 눌러 고르세요"
            else:
                st["detail"] = "내 PC·내부망 서버" if local else f"API 키 저장됨 {key.get('masked') or ''}".strip()
        tested = getattr(self, "_ai_tested", None)
        if tested and tested.get("sig") == self._ai_sig():
            st["tested"] = {"ok": tested["ok"], "ago": int(time.time() - tested["at"]), "note": tested["note"]}
            if st["state"] != "no":
                st["state"] = "ok" if tested["ok"] else "no"
                if not tested["ok"]:
                    st["todo"] = "연결 시험 실패: " + tested["note"]
        how = {"sub": "구독 플랜 (API 키 안 씀 · 플랜 한도에서 빠짐)", "api": "API 키 (쓴 만큼 요금)", "local": "내 PC (요금 없음)"}[st["kind"]]
        st["how"] = how
        st["title"] = {"ok": "연결됨", "ready": "준비됨 · 아직 시험 안 함", "no": "연결 안 됨"}[st["state"]]
        return {"ok": True, "status": st}

    def ai_wait(self):
        """서버 붐빔으로 다시 연결을 기다리는 요청들 (화면이 주기적으로 물어 안내를 띄운다)"""
        return {"ok": True, "waits": llm.wait_state()}

    def ai_wait_cancel(self, key=None):
        llm.wait_cancel(key)
        return {"ok": True}

    def ask_start(self, req):
        """질문 창: 답을 조각으로 보내고(onChunk) 끝나면 onDone. req = {question, context, history}"""
        qid = uuid.uuid4().hex[:10]
        stop = self._stops[qid] = threading.Event()
        lv = self._settings.get()["level"]

        def run():
            try:
                for piece in self._llm().stream(prompts.ask_system(lv), prompts.ask_user(req.get("question", ""), req.get("context", "")),
                                                history=req.get("history"), stop=stop):
                    self._js("onChunk", qid, piece)
                self._js("onDone", qid, {"ok": True, "stopped": stop.is_set()})
            except llm.LLMError as e:
                self._js("onDone", qid, {"ok": False, "error": str(e)})
            except Exception as e:  # 예상 못 한 오류도 화면이 기다리지 않게 알린다
                self._js("onDone", qid, {"ok": False, "error": f"오류: {e}"})
            finally:
                self._stops.pop(qid, None)

        threading.Thread(target=run, daemon=True).start()
        return {"ok": True, "id": qid}

    # ---------- AI 해설 (tutor.py) ----------
    def tutor_topics(self):
        return {"ok": True, "topics": [{"id": t, "title": n, "needs": need} for t, n, need in tutor.TOPICS],
                "ai_label": self._llm().label, "notes": self._tutor_notes[-20:], "rev": self._tutor_rev}

    def tutor_start(self, req):
        """해설: req = {topic, rung(회로의 첫 명령 번호), device, question, history}. 답은 onChunk/onDone (질문 창과 같은 길).
        history가 있으면 이어 묻기 — 상황 글은 첫 질문에 들어 있으므로 다시 붙이지 않는다."""
        req = req or {}
        history = req.get("history") or None
        try:
            if history:
                user = str(req.get("question") or "")
            else:
                ctx = tutor.context(self, str(req.get("topic") or "process"), req.get("rung"), str(req.get("device") or ""), req.get("rung_to"))
                user = prompts.tutor_user(req.get("topic"), ctx, str(req.get("question") or "")[:2000])
            if req.get("focus"):                             # 배치도에서 가리킨 설비
                user += prompts.focus_note(str(req["focus"])[:600])
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        qid = uuid.uuid4().hex[:10]
        stop = self._stops[qid] = threading.Event()
        lv = self._settings.get()["level"]
        shots = [] if str(req.get("topic")) in ("modbus", "opc", "quiz", "device") else self._fio_shot()   # 원리·문제 주제에는 화면이 필요 없다
        mine = self._decode_images(req.get("images"))        # 사용자가 입력칸에 붙여 넣은 그림(화면의 paste.js)
        if mine:
            user += f"\n\n[사용자가 그림 {len(mine)}장을 붙였다 — 첨부한 그림의 처음 {len(mine)}장이 그것이다(그 뒤가 있으면 지금 Factory IO 화면). 사용자의 그림에 보이는 것은 사실로 보고 답할 것]"
            shots = mine + list(shots or [])

        def run():
            try:
                ai = self._llm()
                if shots:
                    gen = ai.stream(prompts.tutor_system(lv), user + prompts.SHOT_NOTE, history=history, stop=stop, images=shots)
                else:
                    gen = ai.stream(prompts.tutor_system(lv), user, history=history, stop=stop)
                for piece in gen:
                    self._js("onChunk", qid, piece)
                self._js("onDone", qid, {"ok": True, "stopped": stop.is_set(),
                                         "vision": {"sent": bool(shots), "error": getattr(ai, "vision_error", "") if shots else ""}})
            except llm.LLMError as e:
                self._js("onDone", qid, {"ok": False, "error": str(e)})
            except Exception as e:  # 예상 못 한 오류도 화면이 기다리지 않게 알린다
                self._js("onDone", qid, {"ok": False, "error": f"오류: {e}"})
            finally:
                self._stops.pop(qid, None)

        threading.Thread(target=run, daemon=True).start()
        return {"ok": True, "id": qid, "first": user}          # first = 이어 물을 때 history의 첫 user 글

    # ---------- 회로 설명 (rungnote.py) — 래더 오른쪽의 '어떤 장비의 어떤 기능' ----------
    def _rungnote_ctx(self):
        m = self._rt.mapping or {}
        names = {t["dev"]: t["name"] for t in m.get("opc_tags") or [] if t.get("dev") and t.get("name")}
        names.update({d: n for d, n in (m.get("names") or {}).items() if n})
        lay = tutor.project_layout(self) if m.get("scene") else None
        parts = {d: p["prefab"] for p in (lay or {}).get("parts", []) for d in p.get("devs") or []}
        f = DATA / "rungnotes" / self._map_file(self._loaded).name
        return list(self._loaded.instructions), names, parts, f

    def rung_notes(self):
        """회로마다 {unit 장비, func 하는 일, by rule|ai} — AI를 부르지 않는다. 열쇠는 회로의 첫 명령 번호."""
        import rungnote
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        ins, names, parts, f = self._rungnote_ctx()
        saved = rungnote.load(f)
        notes = rungnote.all_notes(ins, names, parts, saved)
        return {"ok": True, "notes": notes, "devs": rungnote.all_devs(ins, names, parts, saved), "total": len(notes), "ai": sum(1 for v in notes.values() if v["by"] == "ai"), "batch": rungnote.BATCH}

    def rung_notes_ai(self, firsts=None):
        """AI로 다듬기(사용자가 시켰을 때만): firsts = 회로의 첫 명령 번호들(없으면 전체). 이미 AI가 쓴 것은 건너뛴다. 스레드에서 — rung_notes_poll로 본다."""
        import rungnote
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        job = getattr(self, "_rn_job", None)
        if job and job["state"] == "working":
            return {"ok": False, "error": "회로 설명을 만드는 중입니다"}
        ins, names, parts, f = self._rungnote_ctx()
        have = rungnote.load(f)
        want = None if firsts is None else {int(x) for x in firsts}
        todo = [r for r in rungnote.rungs(ins) if (want is None or r[0] in want) and rungnote.key(ins, r[0], r[1], names) not in have]
        dtodo = rungnote.devs_todo(ins, names, have, None if want is None else [r for r in rungnote.rungs(ins) if r[0] in want])      # 그 회로들의 M·D·C 뜻도
        job = self._rn_job = {"state": "working", "done": 0, "total": len(todo) + len(dtodo), "error": "", "stop": False, "fresh": {}}

        def run():
            try:
                ai = self._llm()
                for k in range(0, len(todo), rungnote.BATCH):
                    if job["stop"]:
                        break
                    part = todo[k:k + rungnote.BATCH]
                    got = rungnote.clean(ai.chat_json(rungnote.SYSTEM, rungnote.prompt(ins, part, names, parts, str(have.get("_guide") or "")), max_tokens=6000, temperature=0.2, timeout=300), {r[0] for r in part})
                    have.update({rungnote.key(ins, r[0], r[1], names): got[r[0]] for r in part if r[0] in got})
                    rungnote.save(f, have)
                    job["fresh"].update({a: {**v, "by": "ai"} for a, v in got.items()})
                    job["done"] += len(part)
                for k in range(0, len(dtodo), rungnote.BATCH):
                    if job["stop"]:
                        break
                    part = dtodo[k:k + rungnote.BATCH]
                    got = rungnote.clean_devs(ai.chat_json(rungnote.SYSTEM_D, rungnote.prompt_devs(ins, part, names, parts, have), max_tokens=6000, temperature=0.2, timeout=300), part, names)
                    have.setdefault("_devs", {}).update(got)
                    rungnote.save(f, have)
                    job["done"] += len(part)
                job["state"] = "stopped" if job["stop"] else "done"
            except Exception as e:  # noqa: BLE001 — 화면이 기다리지 않게 까닭을 알린다(그때까지 만든 것은 저장돼 있다)
                job.update(state="error", error=str(e) or type(e).__name__)

        threading.Thread(target=run, daemon=True).start()
        return {"ok": True, "total": len(todo) + len(dtodo)}

    def rung_notes_poll(self, stop=False):
        job = getattr(self, "_rn_job", None)
        if not job:
            return {"ok": True, "state": "none", "fresh": {}}
        if stop:
            job["stop"] = True
        fresh, job["fresh"] = job["fresh"], {}
        return {"ok": True, "state": job["state"], "done": job["done"], "total": job["total"], "error": job["error"], "fresh": fresh}

    def tutor_note(self, title, text, who="AI"):
        """앱 밖의 AI(MCP)가 쓴 해설을 해설 패널에 띄운다 — 화면은 plc_state의 tutor_rev를 보고 가져간다"""
        self._tutor_notes.append({"title": str(title or "해설")[:120], "text": str(text or "")[:20000], "who": str(who)[:40],
                                  "at": time.strftime("%H:%M")})
        del self._tutor_notes[:-20]
        self._tutor_rev += 1
        return {"ok": True, "rev": self._tutor_rev}

    # ---------- Factory IO 화면 보기 (gxw_ladder/fioview.py) ----------
    def _fio_pid(self):
        """Factory IO 프로세스 번호 — 찾는 데 tasklist·netstat을 쓰므로 10초 동안 기억한다"""
        now = time.time()
        if now - self._fio_pid_at > 10:
            from gxw_ladder import factoryio
            try:
                self._fio_pid_val = (factoryio.find_process() or {}).get("pid")
            except Exception:  # noqa: BLE001
                self._fio_pid_val = None
            self._fio_pid_at = now
        return self._fio_pid_val

    def fio_view(self, max_w=960):
        """Factory IO 창을 한 장 찍어 data URL로 (화면 속 작은 창이 주기적으로 부른다)"""
        from gxw_ladder import fioview
        try:
            g = fioview.grab(max(240, min(1920, int(max_w or 960))), self._fio_pid())
        except fioview.ViewError as e:
            return {"ok": False, "error": str(e)}
        except Exception as e:  # noqa: BLE001 — 찍기는 곁다리: 화면에 이유만
            if not self._fio_view_logged:                    # 어디서 났는지는 data/app.log에 한 번만(0.6초마다 불린다)
                self._fio_view_logged = True
                import traceback
                traceback.print_exc()
            return {"ok": False, "error": f"화면을 찍지 못했습니다 ({type(e).__name__}: {e}) — 자세한 것은 data\\app.log"}
        import base64
        return {"ok": True, "src": f"data:{g['mime']};base64,{base64.b64encode(g['data']).decode('ascii')}", "w": g["w"], "h": g["h"], "title": g["title"], "cw": g["cw"], "ch": g["ch"]}

    def fio_stream(self, max_w=960):
        """Factory IO 화면의 연속 영상 주소(<img src>로 쓴다) — 못 쓰면(Windows가 아님·Pillow 없음) ok False → 화면은 한 장씩 받는다(fio_view)"""
        from gxw_ladder import fioview
        if not fioview.streaming_ok():
            return {"ok": False}
        if self._stream is None:
            import fiostream
            self._stream = fiostream.Stream(self._fio_pid)
        return {"ok": True, "url": self._stream.url(max(240, min(1920, int(max_w or 960))))}

    def fio_embed(self, rect=None):
        """Factory IO의 진짜 창을 앱의 화면 자리에 붙인다(fioembed.py) — rect = 앱 화면 안의 네모 [x, y, w, h](장치 픽셀), None이면 잠깐 앱 뒤로 숨김.
        찍어 보내는 영상과 달리 프레임이 Factory IO 그대로고, 마우스·키보드도 Factory IO가 직접 받는다(카메라를 Factory IO에서 하듯이)."""
        from gxw_ladder import fioview
        if not fioview.WINDOWS:
            return {"ok": False, "error": "Windows에서만 됩니다"}
        if time.time() < getattr(self, "_embed_hold", 0):    # 앱이 Factory IO의 실행 단추를 누르는 중(_restart_by_screen) — 잠깐 붙이지 않는다
            return {"ok": True, "held": True}
        try:
            why = getattr(self._embed, "stuck", lambda: "")() if self._embed is not None else ""
            if why:
                # 붙이는 고리를 쓸 수 없다(응답 없는 Factory IO 창을 기다리다 멈춤 · 스레드가 끝남 · 꺼짐) — 버리고 새로 띄운다(예전엔 [진짜 화면]을 껐다 켜야 붙었다).
                # 화면(embed.js)이 붙어 있는 동안에도 2초마다 부른다 — 그래서 고리가 죽어도 여기서 살아난다
                import fioembed
                fioembed._log(f"새 Embed로 바꾼다 — {why}")
                self._embed.abandon()
                self._embed = None
            if self._embed is None:
                import fioembed
                self._embed = fioembed.Embed(DATA / "fio_embed.json", self._fio_pid)
            self._embed.set_rect(rect if isinstance(rect, (list, tuple)) and len(rect) == 4 else None)
            return {"ok": True, **self._embed.view()}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    def fio_embed_off(self):
        """붙이기를 끈다 — Factory IO 창을 원래 모양(테두리·크기·최대화)으로 되돌린다"""
        e, self._embed = self._embed, None
        if e:
            try:
                e.stop()
            except Exception as x:  # noqa: BLE001
                return {"ok": False, "error": str(x)}
        return {"ok": True}

    def fio_view_info(self):
        """Factory IO 창이 있는지·크기(영상을 받는 동안 화면이 가끔 묻는다 — 창이 없거나 최소화면 이유를 보여 주려고, 마우스 좌표도 이 크기로 맞춘다)"""
        from gxw_ladder import fioview
        try:
            win = fioview.window(self._fio_pid(), ttl=1.0)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}
        if not fioview.WINDOWS:
            return {"ok": False, "error": "Factory IO 화면 보기는 Windows에서만 됩니다"}
        if not win:
            return {"ok": False, "error": "Factory IO 창을 찾지 못했습니다 — Factory IO를 켜 두세요"}
        if win["min"]:                                       # 스스로 되살린다(앞으로 가져오지는 않는다)
            try:
                win = fioview.unminimize(win, self._fio_pid())
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "error": str(e)}
        return {"fps": round(self._stream.fps(), 1) if self._stream else 0, "ok": True, "cw": win["w"], "ch": win["h"], "title": win["title"]}

    def fio_input(self, events):
        """작은 창에서 한 마우스 조작을 Factory IO 창에 전달(실험 — 먹히는지는 Factory IO에 달렸다)"""
        from gxw_ladder import fioview
        try:
            return {"ok": True, "sent": fioview.send_input(events, self._fio_pid())}
        except fioview.ViewError as e:
            return {"ok": False, "error": str(e)}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    def fio_controls(self):
        """Factory IO 제어 태그(Run·Pause·Reset·카메라)가 이 장면에서 어느 주소에 이어져 있는지 + 지금 상태.
        장면 조사(프로세스·포트·장면 파일)는 느리므로 화면 창을 열 때와 [↻]에서만 부른다 — 결과는 기억해 두고 fio_control이 쓴다."""
        from gxw_ladder import factoryio
        # 어느 장면의 태그 주소를 쓸지: 이 프로젝트에 이어 둔 장면 → 방금 공정 설계 창에서 고른 장면 → 그래도 없으면 추측
        saved = ((self._rt.mapping.get("scene") or "") if self._rt else "") or self._ctl_scene
        try:
            sv = factoryio.survey(self._settings.get(), saved or None)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"Factory IO를 조사하지 못했습니다 ({type(e).__name__}: {e})"}
        sc, server = sv.get("scene"), sv.get("server")
        ctl = factoryio.controls(sc)
        self._fio_ctl = {"server": server, "ctl": ctl, "scene": (sc or {}).get("path") or ""}
        # OPC UA로 붙는 프로젝트(매핑의 opc_tags — 장면의 드라이버가 OPC Client DA/UA): 이 단추들은 Modbus 제어 태그로만 움직여서 여기서는 못 쓴다.
        # 예전엔 'Modbus 서버가 응답하지 않습니다 — CONNECT'만 보여 연결이 끊긴 것처럼 보였다(사용자: "이건 왜 이런 건가 연결된 거 같은데")
        if not server and self._rt and self._rt.mapping.get("opc_tags"):
            st = self._opc.status() if self._opc else {}
            n = st.get("clients")
            conn = (f"Factory IO가 OPC UA로 붙어 있습니다(클라이언트 {n})" if n else "OPC UA 서버는 켜져 있지만 Factory IO가 아직 붙지 않았습니다") if st.get("running") else "OPC UA 서버가 꺼져 있습니다"
            why = (f"{conn}. 이 장면은 OPC로 연결하는 장면이라 실행·일시정지·카메라 단추(Modbus 제어 태그)는 쓸 수 없습니다 — "
                   "Factory IO 창에서 직접 ▶ · ⏸를 누르세요(래더·설비 값은 OPC로 정상으로 오갑니다)")
            return {"ok": True, "controls": [], "why": why, "opc": True, "scene": (sc or {}).get("name"), "scene_path": (sc or {}).get("path"),
                    "scene_guess": bool(sv.get("scene_guess")), "state": None}
        why = ("" if server else "Factory IO의 Modbus 서버가 응답하지 않습니다 — FILE → DRIVERS → Modbus TCP/IP Server → CONNECT") or \
              ("" if sc else "장면 파일을 찾지 못했습니다") or \
              ("" if any(k in ctl for k in ("run", "pause", "reset", "camera")) else
               "이 장면의 드라이버에 FACTORY I/O (Run)·(Pause)·(Reset) 태그가 주소에 이어져 있지 않습니다 — Factory IO의 DRIVERS 화면에서 Coils 칸에 끌어 놓으세요")
        return {"ok": True, "controls": sorted(ctl), "why": why, "scene": (sc or {}).get("name"), "scene_path": (sc or {}).get("path"), "scene_guess": bool(sv.get("scene_guess")),
                "state": self.fio_ctl_state().get("state")}

    def fio_ctl_state(self):
        c = self._fio_ctl
        if not c or not c["server"] or not c["ctl"]:
            return {"ok": True, "state": None}
        from gxw_ladder import factoryio
        s = self._settings.get()
        try:
            st = factoryio.read_control_state(c["server"]["host"], c["server"]["port"], int(s["fio_unit"]), c["ctl"])
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"{type(e).__name__}: {e}", "state": None}
        self._speed_watch(st)
        return {"ok": True, "state": st}

    def _speed_watch(self, st):
        """실행 중인데 배속이 1배로 읽히면(설정은 2~4배) 앱이 스스로 B 키로 적용한다 — 어떤 길로 실행했든(손으로 ▶ · 다시 붙이기 · 다른 파일을 연 뒤).
        예전엔 [자동으로 연결하기]·새 로 고침 뒤에만 맞춰서, 그 밖의 길로 돌리면 "배속 적용도 안 된다"(사용자). 실행 한 번에 3번까지, 15초 간격.
        사용자가 [배속 켜기/끄기]로 끈 것은 다시 켜지 않는다(_speed_user_off — 배속을 다시 고르면 풀린다)."""
        try:
            ts, run = (st or {}).get("time_scale"), (st or {}).get("running", (st or {}).get("run"))
            if ts is None or not run or ts == 0:
                self._speed_tries = 0
                return
            if ts > 100:
                self._speed_tries = 0
                return
            if int(s_ := self._settings.get().get("fio_speed", 4)) <= 1 or getattr(self, "_speed_user_off", False):
                return
            now = time.time()
            if getattr(self, "_speed_busy", False) or getattr(self, "_speed_tries", 0) >= 3 or now - getattr(self, "_speed_at", 0) < 15:
                return
            if self._refresh and self._refresh.state == "running":
                return
            self._speed_busy, self._speed_at, self._speed_tries = True, now, getattr(self, "_speed_tries", 0) + 1

            def go():
                try:
                    self.fio_speed(None, True)
                finally:
                    self._speed_busy = False
            threading.Thread(target=go, daemon=True).start()
        except Exception:  # noqa: BLE001
            pass

    # ---------- Factory IO 재생 배속 ----------
    # Factory IO에는 배속을 쓰는 태그가 없다(FACTORY I/O (Time Scale)은 읽기만: 정지 0 · 슬로 0.1 · 보통 1 · 빨리 2/3/4 — 설명서 /manual/tags).
    # 밖에서 할 수 있는 것: ① B 키 = '배속 적용' 켜기/끄기(이 PC에서 확인 — fioview.send_key) ② 시작할 때 읽는 auto.cfg의 scene.time_scale(확인 전).
    def _fio_time_scale(self):
        """지금 배속(Time Scale 태그가 이어져 있고 읽히면 숫자, 아니면 None)"""
        try:
            if not self._fio_ctl:
                self.fio_controls()
            if "time_scale" not in ((self._fio_ctl or {}).get("ctl") or {}):
                return None
            st = self.fio_ctl_state().get("state") or {}
            v = st.get("time_scale")
            return None if v is None else round(v / 100, 2)   # Modbus 레지스터에는 100배로 온다(사용자 화면: 4배속일 때 400) — 0.1배 = 10, 보통 = 100
        except Exception:  # noqa: BLE001
            return None

    def fio_speed(self, value=None, apply=True):
        """배속을 정하고(value 1~4 — 설정에 저장, 다음에 Factory IO를 열 때 쓰도록 auto.cfg에도) 지금 Factory IO에 맞춘다.
        맞추기 = 지금 배속을 읽어 '빨리'여야 하는데 보통이면(또는 그 반대면) B 키를 한 번 누른다. 읽을 수 없으면 누르지 않는다(켜져 있던 것을 끌 수 있어서) — fio_speed_toggle로."""
        import fiorefresh
        from gxw_ladder import fioview
        if value is not None:
            try:
                v = max(1, min(4, int(float(value))))
            except (TypeError, ValueError):
                return {"ok": False, "error": "배속은 1~4입니다"}
            self._settings.update(fio_speed=v)
            self._speed_user_off = False
            try:
                fiorefresh.set_time_scale(fiorefresh.Ops().auto_cfg(), v)
            except OSError:
                pass
        want = int(self._settings.get().get("fio_speed", 4))
        now = self._fio_time_scale()
        out = {"ok": True, "want": want, "now": now, "pressed": False, "note": ""}
        if not apply:
            return out
        if now is None:                                      # 태그로 못 읽는다 → 화면의 도구 막대를 보고(스톱워치 단추가 초록이면 적용 중)
            pid = self._fio_pid()
            on = fioview.speed_applied(pid)
            if on is None:
                out["note"] = "Factory IO가 실행 중이 아니거나 화면에서 배속 단추를 알아보지 못해 누르지 않았습니다 — 실행(▶)한 뒤 다시 하거나 [배속 켜기/끄기]로 직접 바꾸세요"
                return out
            if on != (want > 1):
                try:
                    fioview.send_key(0x42, pid=pid)
                except fioview.ViewError as e:
                    return {**out, "ok": False, "error": str(e)}
                out["pressed"] = True
                time.sleep(0.8)
                on = fioview.speed_applied(pid)
            out["applied"] = on
            if on != (want > 1):
                out["note"] = "B 키를 눌렀지만 배속 적용이 바뀌지 않았습니다 — Factory IO 창을 한 번 누른 뒤 다시 하세요"
            return out
        if now == 0:
            out["note"] = "Factory IO가 실행 중이 아니라 배속을 바꾸지 않았습니다 — 실행(▶)한 뒤 다시 하세요"
            return out
        if (want > 1) != (now > 1):
            try:
                fioview.send_key(0x42)                       # B = 배속 적용 켜기/끄기
            except fioview.ViewError as e:
                return {**out, "ok": False, "error": str(e)}
            out["pressed"] = True
            time.sleep(0.8)
            out["now"] = now = self._fio_time_scale()
        if want > 1 and now and now > 1 and now != want:
            out["note"] = (f"Factory IO가 지금 {now}배로 돕니다 — 몇 배인지는 Factory IO가 정합니다(위쪽 스톱워치 단추에서 {want}x를 고르세요). "
                           f"다음에 앱이 Factory IO를 열 때는 {want}배로 열도록 적어 두었습니다")
        elif want > 1 and (not now or now <= 1):
            out["note"] = "B 키를 눌렀지만 배속이 바뀌지 않았습니다 — Factory IO 창을 한 번 누른 뒤 다시 하세요"
        return out

    def fio_speed_toggle(self):
        """배속 적용을 켜거나 끈다(B 키 한 번) — 지금 값을 읽을 수 없어도 누른다"""
        from gxw_ladder import fioview
        try:
            fioview.send_key(0x42)
        except fioview.ViewError as e:
            return {"ok": False, "error": str(e)}
        time.sleep(0.8)
        now = self._fio_time_scale()
        self._speed_user_off = bool(now is not None and 0 < now <= 1)       # 사용자가 배속을 껐다 — 앱이 도로 켜지 않는다
        return {"ok": True, "now": now, "want": int(self._settings.get().get("fio_speed", 4))}

    def _speed_auto(self):
        """연결·실행 뒤에 설정한 배속으로 맞춘다 — 읽을 수 있을 때만, 조용히"""
        try:
            self._fio_ctl = None
            time.sleep(0.6)                                  # 실행(▶) 직후엔 아직 0으로 읽힌다
            r = self.fio_speed(None, True)
            return r.get("note") or (f"배속 {r['now']}배" if r.get("now") else "배속 적용함" if r.get("applied") else "")
        except Exception:  # noqa: BLE001
            return ""

    def fio_control(self, action, value=None):
        """action: run(True/False) · pause(True/False) · reset(잠깐 켰다 끔) · camera(번호).
        그 주소가 PLC 장치에 매핑돼 있으면 그 장치에 쓰고(프로그램이 덮어쓸 수 있다), 아니면 Factory IO에 직접 쓴다 —
        연결이 켜져 있으면 스캔마다 같이 쓰도록 FactoryIOLink.extra에도 둔다(안 그러면 매핑 사이에 낀 주소는 다음 스캔에 꺼진다)."""
        from gxw_ladder import factoryio
        c = self._fio_ctl
        x = (c or {}).get("ctl", {}).get(action) if action in ("run", "pause", "reset", "camera") else None
        if c and not c.get("server") and self._rt and self._rt.mapping.get("opc_tags"):
            # OPC로 붙는 장면 — 제어 태그는 Modbus에만 있어 못 쓴다. 실패로 띄우지 않는다(QA 머리의 빨간 '응답하지 않습니다'가 연결이 끊긴 것처럼 보였다)
            return {"ok": True, "skipped": True, "note": "OPC로 붙는 장면이라 앱이 ▶·⏸를 누를 수 없습니다 — Factory IO에서 직접"}
        if c and not c.get("server"):
            return {"ok": False, "error": "Factory IO가 아직 응답하지 않습니다 (켜지는 중이거나 Modbus 서버가 꺼져 있음) — 붙으면 앱이 다시 합니다"}
        if not x or not c["server"]:
            return {"ok": False, "error": "이 장면에서는 쓸 수 없는 조작입니다 (제어 태그가 이어져 있지 않음)"}
        unit, host, port = int(self._settings.get()["fio_unit"]), c["server"]["host"], c["server"]["port"]
        bit = x["table"] == "outputs"
        val = (True if action == "reset" else bool(value)) if bit else int(value or 0)
        back = {a: d for d, a in ((self._rt.mapping.get(x["table"]) or {}) if self._rt else {}).items()}
        dev = back.get(x["addr"])
        kind = "coils" if bit else "registers"

        def put(v):
            if dev and action == "run":
                # 실행(Run) 태그가 PLC 장치에 매핑돼 있고 래더가 그 장치를 늘 켠다(flowgen·scenegen이 만든 래더: `LD M999 / ORI M999 / OUT …`) — 그냥 쓰면 다음 스캔에 래더가 도로 켜서
                # Factory IO가 멈추지 않는다(사용자: "처음부터 다시를 누르면 재시작되게 해야 하는 거 아니냐"). 끌 때는 **강제 OFF**로 붙잡고, 켤 때 강제를 푼다.
                if v:
                    self._rt.plc.unforce(dev)
                    self._rt.plc.write(dev, True)
                else:
                    self._rt.plc.force(dev, False)
            elif dev:
                self._rt.plc.write(dev, v)
            else:
                FactoryIOLink.extra[kind][x["addr"]] = v
            if not dev or not (self._rt and self._rt.link and self._rt.link.connected and self._rt.running):
                factoryio.write_control(host, port, unit, x["table"], x["addr"], v)

        try:
            put(val)
            if action == "reset":                            # 누름 단추처럼: 잠깐 뒤에 뗀다
                threading.Timer(0.4, lambda: self._quiet(put, False)).start()
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"Factory IO에 쓰지 못했습니다 ({type(e).__name__}: {e})"}
        return {"ok": True, "device": dev, "value": val}

    @staticmethod
    def _quiet(fn, *a):
        try:
            fn(*a)
        except Exception:  # noqa: BLE001
            pass

    def _fio_shot(self):
        """AI에게 줄 Factory IO 화면 한 장 [(바이트, MIME)] — 설정이 꺼져 있거나 못 찍으면 빈 목록"""
        if not self._settings.get().get("ai_vision", True):
            return []
        from gxw_ladder import fioview
        try:
            g = fioview.grab(1024, self._fio_pid(), quality=70)
            return [(g["data"], g["mime"])]
        except Exception:  # noqa: BLE001
            return []

    def _fio_shot_crop(self, click):
        """사용자가 화면에서 누른 자리 주변(화면의 1/3쯤)을 크게 자른 그림 [(바이트, MIME)] — 못 하면 빈 목록"""
        if not click or not self._settings.get().get("ai_vision", True):
            return []
        try:
            import io as _io
            from PIL import Image
            from gxw_ladder import fioview
            g = fioview.grab(1900, self._fio_pid(), quality=80)
            im = Image.open(_io.BytesIO(g["data"]))
            w, h = im.size
            cw, ch = w / 3, h / 3
            x = max(0, min(w - cw, float(click.get("u", 0.5)) * w - cw / 2))
            y = max(0, min(h - ch, float(click.get("v", 0.5)) * h - ch / 2))
            buf = _io.BytesIO()
            im.crop((int(x), int(y), int(x + cw), int(y + ch))).convert("RGB").save(buf, "JPEG", quality=82)
            return [(buf.getvalue(), "image/jpeg")]
        except Exception:  # noqa: BLE001
            return []

    # ---------- 문제 고치기 (fixer.py) ----------
    def fix_start(self, req):
        """req = {problem, verify_of(앞 수정안 id — 고친 뒤 확인)}. 오래 걸리므로 스레드에서 — 화면은 fix_poll로 묻는다."""
        req = req or {}
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        prev = self._fixes.get(req.get("verify_of") or "")
        problem = str((prev or {}).get("problem") or req.get("problem") or "").strip()[:3000]
        if not problem:
            return {"ok": False, "error": "어떤 문제가 있는지 적으세요 (예: 상자가 푸셔 앞에서 안 멈추고 지나간다)"}
        if req.get("focus") and not prev:                    # 배치도에서 가리킨 설비 — 문제 글에 붙여 둔다(확인 때도 따라간다)
            problem += prompts.focus_note(str(req["focus"])[:600])
        fid = uuid.uuid4().hex[:10]
        job = self._fixes[fid] = {"state": "working", "problem": problem, "round": (prev or {}).get("round", 0) + (1 if prev else 0)}
        for k in list(self._fixes)[:-12]:
            self._fixes.pop(k, None)
        history, since = (prev or {}).get("history"), (prev or {}).get("applied_at")

        def run():
            try:
                plan, hist = fixer.propose(self, self._llm(), self._rec, problem, history, since, images=self._fio_shot())
                job.update(state="ready", plan=plan, history=hist, base="\n".join(str(i) for i in self._loaded.instructions))
            except llm.LLMError as e:
                job.update(state="error", error=str(e))
            except Exception as e:  # noqa: BLE001 — 화면이 기다리지 않게
                job.update(state="error", error=f"{type(e).__name__}: {e}")

        threading.Thread(target=run, daemon=True).start()
        return {"ok": True, "id": fid, "round": job["round"]}

    def fix_poll(self, fid):
        job = self._fixes.get(fid)
        if not job:
            return {"ok": False, "error": "그 수정안이 없습니다"}
        plan = job.get("plan")
        return {"ok": True, "state": job["state"], "error": job.get("error"), "round": job["round"], "applied": bool(job.get("applied_at")),
                "plan": {k: v for k, v in plan.items() if k != "il"} if plan else None, "can_undo": bool(self._fix_undo)}

    def fix_apply(self, fid):
        """수정안을 실행 중인 프로그램에 바로 적용한다(장치 값·RUN·연결은 그대로). 되돌리기에 지금 프로그램을 쌓는다."""
        job = self._fixes.get(fid)
        if not job or job.get("state") != "ready":
            return {"ok": False, "error": "적용할 수정안이 없습니다"}
        plan = job["plan"]
        if not plan["can_apply"]:
            return {"ok": False, "error": "이 수정안은 적용할 수 없습니다: " + "; ".join(plan["errors"][:3] or ["고칠 것이 없음"])}
        now = "\n".join(str(i) for i in self._loaded.instructions)
        if now != job["base"]:
            return {"ok": False, "error": "수정안을 만든 뒤 프로그램이 바뀌었습니다 — 다시 물어 보세요"}
        old_vals, was_edited = {}, self._edited
        for d in plan["writes"]:
            try:
                old_vals[d] = self._rt.plc.read(d)
            except Exception:  # noqa: BLE001
                pass
        if plan["edits"]:
            r = self.apply_il(plan["il"])
            if not r.get("ok"):
                return r
        for d, v in plan["writes"].items():
            self.plc_write(d, v)
        self._fix_undo.append({"il": now, "edited": was_edited, "values": old_vals, "summary": plan["summary"]})
        del self._fix_undo[:-10]
        job["applied_at"] = time.time()
        return {"ok": True, "steps": self._project_json()["step_total"], "can_undo": True}

    def fix_undo(self):
        """마지막으로 적용한 수정을 되돌린다(프로그램과, 써 넣은 값)"""
        if not self._fix_undo or not self._loaded:
            return {"ok": False, "error": "되돌릴 수정이 없습니다"}
        u = self._fix_undo.pop()
        if u["il"] != "\n".join(str(i) for i in self._loaded.instructions):
            r = self.apply_il(u["il"])
            if not r.get("ok"):
                return r
            self._edited = u["edited"]
            self._autosave_edit()
        for d, v in u["values"].items():
            self.plc_write(d, v)
        if u.get("spec") is not None and u.get("scene"):        # 설계 고치기를 되돌릴 때는 설계도 예전 것으로
            self.scene_spec_save(u["scene"], u["spec"])
        return {"ok": True, "summary": u["summary"], "can_undo": bool(self._fix_undo), "design": u.get("spec") is not None}

    # ---------- 돌려 본 뒤 설계 고치기 (flowauto.fix_design) ----------
    def _heal_scene(self):
        """장면 파일이 예전 것으로 되돌아갔을 때(백업 복구): I/O 매핑과 설계에 남은 **장면에 없는 주소·장치**를 치우고 래더를 다시 만든다 → 치운 것 목록.
        (설비를 넣었다가 장면을 백업으로 되돌리면 매핑에는 새 장치가, 설계의 '늘 켜 둘 설비'에는 없는 장치가 남아 설계 검사에 걸린다.)"""
        import copy
        import flowgen
        from gxw_ladder import factoryio
        if not self._loaded or not self._rt:
            return []
        scene = self._rt.mapping.get("scene") or ""
        if not scene or not Path(scene).is_file():
            return []
        if self._rt.mapping.get("opc_tags"):
            # OPC로 붙는 장면: 태그는 Modbus 칸이 아니라 OPC 항목에 이어져 있어 read_scene은 주소를 하나도 못 본다 → 이 검사는 Modbus 표를 통째로 지웠다(2026-11-30 intel_twin)
            return []
        try:
            sc = factoryio.read_scene(scene)
        except Exception:  # noqa: BLE001
            return []
        gone = []
        m = {k: v for k, v in self._rt.mapping.items() if k != "factoryio"}
        changed = False
        for t in ("inputs", "outputs", "input_registers", "holding_registers"):
            have = {x["addr"] for x in sc["tags"].get(t) or []}
            bad = [d for d, a in (m.get(t) or {}).items() if a not in have]
            if bad:
                m[t] = {d: a for d, a in m[t].items() if d not in bad}
                gone += bad
                changed = True
        if changed:
            self.save_mapping(m)
        spec = self._spec_load(scene)
        if spec and isinstance(spec.get("steps"), list):
            import flowauto
            new, dropped = flowauto.prune_missing(spec, sc)   # 늘 켬·연속·대기·단계·규칙·조건 어디에 있든 없는 장치만 걷어 낸다(예전엔 늘 켬·단계 출력만 봐서 cont_outs의 장치 하나로 설계 전체가 안 읽혔다)
            if dropped:
                try:
                    built = scenegen.from_spec(self, scene, new)
                    if not built["check"]["errors"] and self.apply_il(built["il"]).get("ok"):
                        self.scene_spec_save(scene, new)
                        gone += [d for d in dropped if d not in gone]
                except ValueError:
                    pass
        if gone:
            self._qa_cache = self._part_cache = self._need_cache = self._missing_cache = None
        return gone

    def _design(self):
        """이 프로젝트가 나온 공정 설계 → (장면 경로, 저장된 설계) 또는 (None, 이유)"""
        scene = ((self._rt.mapping.get("scene") or "") if self._rt else "")
        if not scene or not Path(scene).is_file():
            return None, "이 프로젝트에 이어진 Factory IO 장면이 없습니다 — [Factory IO 장면에서 래더 만들기]로 만든 프로젝트에서 쓸 수 있습니다"
        spec = self._spec_load(scene)
        if (not spec or not isinstance(spec.get("steps"), list)) and not self._rt.mapping.get("opc_tags") and not self._ladder_only():
            # 래더를 그대로 돌리는 프로젝트(intel_twin 등 — OPC 이름 태그 · flowgen 래더가 아님)에는 다른 장면의 설계를 가져오지 않는다
            # (2026-12-06: intel_twin이 Twin-Cell 장면에 잘못 이어져 Twin-Cell 설계를 끌어왔다)
            spec = self._design_bootstrap(scene)             # 설계가 없는 장면(장면을 다른 이름으로 저장해 이은 것 등) → 비슷한 장면의 설계를 가져오거나 배치에서 잡는다
        if not spec or not isinstance(spec.get("steps"), list):
            return None, "이 장면에 저장해 둔 공정 설계가 없습니다 — 공정 설계 창에서 설계를 만들어 [설계대로 래더 만들기]로 연 프로젝트에서 쓸 수 있습니다"
        spec = self._design_repair(scene, spec)
        return scene, spec

    def _design_bootstrap(self, scene):
        """이 장면에 공정 설계가 없을 때 — AI·QA·설비 설정이 모두 "설계가 없습니다"로 멈추지 않게 앱이 스스로 마련한다(장면마다 한 세션에 한 번).
        (사용자: 장면을 다른 이름으로 저장해 이은 프로젝트에서 "다른 ai연결해봤더니 아예 작동을 안하잖아 레더도 수동으로 로드까지 시켰는데도")
        ① 다른 장면의 설계 가운데 그 장치(X·Y)가 이 장면에 가장 많이 있는 것(60% 넘게)을 가져온다 — 흐름도 설정도 같이(없을 때만). 안 맞는 장치는 _design_repair가 치우고 AI가 그 부분만 고친다.
        ② 그런 것이 없으면 배치에서 흐름을 잡는다(flowauto.suggest). 이미 설계가 있는 장면은 건드리지 않는다."""
        import matflow
        from gxw_ladder import factoryio
        tried = self.__dict__.setdefault("_boot_tried", set())
        key = os.path.normcase(os.path.abspath(str(scene)))
        if key in tried:
            return None
        tried.add(key)
        if self._spec_file(scene).exists():                  # 설계 파일이 있는데 못 읽은 것(쓰는 중 · 깨짐) — 다른 장면의 설계로 덮어쓰지 않는다(2026-11-27: 그렇게 공장 설계 하나를 날렸다)
            return None
        try:
            sc = factoryio.read_scene(scene)
            have = {str(t.get("device") or "").upper() for ts in (sc.get("tags") or {}).values() for t in ts}
            best = None
            seen = set()
            for mf in sorted(MAPS.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:80]:
                try:
                    other = str(json.loads(mf.read_text(encoding="utf-8")).get("scene") or "")
                except (OSError, ValueError):
                    continue
                ok_ = os.path.normcase(os.path.abspath(other)) if other else ""
                if not other or ok_ == key or ok_ in seen:
                    continue
                seen.add(ok_)
                f = self._spec_file(other)
                if not f.exists():
                    continue
                txt = f.read_text(encoding="utf-8")
                devs = set(re.findall(r'"([XY][0-9A-F]{1,4})"', txt))
                if len(devs) < 2:
                    continue
                score = len(devs & have) / len(devs)
                if not best or score > best[0]:
                    best = (score, other, txt, len(devs), len(devs & have))
            if best and best[0] >= 0.6:
                score, other, txt, n, hit = best
                f = self._spec_file(scene)
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(txt, encoding="utf-8")
                src, dst = matflow.cfg_path(DATA, other), matflow.cfg_path(DATA, scene)
                flow = False
                if src.exists() and not dst.exists():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, dst)
                    flow = True
                self._repair_note = (f"이 장면({Path(scene).stem})에는 공정 설계가 없어 '{Path(other).stem}'의 설계" + ("·흐름도" if flow else "") +
                                     f"를 가져왔습니다(장치 {n}개 가운데 {hit}개가 이 장면에 있음) — 안 맞는 곳은 AI가 그 부분만 고칩니다")
                self._qa_cache = self._part_cache = None
                return self._spec_load(scene)
            r = self.scene_spec_suggest(scene)
            if r.get("ok") and isinstance(r.get("spec"), dict) and self.scene_spec_save(scene, r["spec"]).get("ok"):
                self._repair_note = f"이 장면({Path(scene).stem})에는 공정 설계가 없어 배치에서 흐름을 자동으로 잡았습니다 — QA에서 AI와 다듬으세요"
                self._qa_cache = self._part_cache = None
                return self._spec_load(scene)
        except Exception:  # noqa: BLE001 — 못 마련하면 예전처럼 '설계 없음'
            pass
        return None

    def _design_repair(self, scene, spec):
        """저장된 설계가 지금 장면과 맞지 않으면(설비를 빼서 없는 장치가 남음) 그 자리에서 고친다 — ① 없는 장치를 매핑·설계에서 치우고(_heal_scene)
        ② 그래도 안 맞으면 설계는 그대로 두고 AI에게 그 부분만 고치게(처음부터 다시 짜지 않는다). 같은 장면 시각·설계에는 한 번만 시도한다.
        (사용자: 'Y20을 뺐더니 "저장된 설계를 읽지 못했습니다: 늘 켜 둘 설비 Y20이 이 장면에 없습니다"' — "알아서 하는 거 맞냐?")"""
        import flowgen
        from gxw_ladder import factoryio
        if getattr(self, "_repairing", False):
            return spec
        key = (str(scene), Path(scene).stat().st_mtime, hash(json.dumps(spec, sort_keys=True, ensure_ascii=False)))
        if getattr(self, "_repair_key", None) == key:
            return spec
        try:
            flowgen.normalize(spec, factoryio.read_scene(scene))
            self._repair_key = key
            return spec
        except ValueError:
            pass
        self._repairing = True
        try:
            healed = self._heal_scene()
            spec2 = self._spec_load(scene) or spec
            try:
                flowgen.normalize(spec2, factoryio.read_scene(scene))
                self._repair_note = "장면에 없어진 장치를 설계에서 치웠습니다: " + ", ".join(healed[:10])
                spec = spec2
            except ValueError as e:
                # 치워도 안 맞는다 — 그래도 **처음부터 다시 짜지는 않는다**(사용자가 다듬은 설계 — 분류·시간·손본 단계 — 를 버리면 첫 분류도 못 했다:
                # "지금 구조 바꾸고 제대로 첫 번째 분류도 못 하고 있는데"). 설계는 그대로 두고 AI에게 맞추게 한다(QA의 구조 바뀜 알림 → 앱 AI).
                self._repair_note = f"구조가 바뀌어 설계가 맞지 않는 곳이 있습니다({e}) — 다듬은 설계는 그대로 두고 AI가 그 부분만 고칩니다"
                self._struct_pending = {"id": f"repair-{int(time.time())}", "n": 1,
                                        "text": f"저장된 설계가 바뀐 장면과 맞지 않는다: {e}\n설계를 처음부터 다시 짜지 말고(사용자가 다듬은 설계다) 맞지 않는 그 부분만 고칠 것 — "
                                                "gxw_design_get · gxw_units로 보고 gxw_design_apply로 그 단계·장치만 바꾼 뒤 gxw_start로 확인."}
            self._part_cache = self._qa_cache = None
        finally:
            self._repairing = False
        self._repair_key = (str(scene), Path(scene).stat().st_mtime, hash(json.dumps(spec, sort_keys=True, ensure_ascii=False)))
        return spec

    def design_info(self):
        """[설계 고치기]를 쓸 수 있는가 — 이 프로젝트의 장면에 공정 설계가 저장돼 있어야 한다"""
        if not self._loaded or not self._rt:
            return {"ok": True, "has": False, "why": "먼저 프로젝트를 여세요"}
        scene, spec = self._design()
        return {"ok": True, "has": bool(scene), "why": "" if scene else spec, "scene": Path(scene).stem if scene else "",
                "steps": len(spec["steps"]) if scene else 0, "lines": len(spec.get("lines") or []) if scene else 0,
                "assumed": [a for a in ((spec.get("ui") or {}).get("assumed") or []) if isinstance(a, dict)] if scene else []}

    def _design_observed(self, norm) -> str:
        """돌려 본 기록: 줄마다 지금 몇 단계인지 + 지금 값 + 최근에 바뀐 순간들"""
        import flowgen
        rows = []
        for q, sq in enumerate([norm] + list(norm.get("lines") or [])):
            d = flowgen.seq_devs(q)
            try:
                k = int(self._rt.plc.read(d["step"]))
            except Exception:  # noqa: BLE001
                continue
            n = len(sq["steps"])
            where = "0단계(시작 지점을 기다리는 중)" if k == 0 else (f"{k}단계 [{sq['steps'][k - 1]['name']}] — 넘어가는 조건: {flowgen._cond_text(sq['steps'][k - 1]['until'], {})}" if 1 <= k <= n else f"{k}(끝남)")
            rows.append(f"{'본 흐름' if q == 0 else f'병렬 줄 {q}'} ({'steps' if q == 0 else f'lines.{q - 1}.steps'}): 지금 {where}" + (f" → JSON 자리 {k - 1}" if 1 <= k <= n else ""))
        try:
            run = "운전 중" if self._rt.plc.read(flowgen.M_RUN) else "운전 중이 아님(M0 꺼짐)"
        except Exception:  # noqa: BLE001
            run = ""
        return "\n".join([f"PLC: {'RUN' if self._rt.running else 'STOP'} · {run}"] + rows + ["", "[지금 값]", self._rec.now_values(), "", "[최근에 바뀐 순간]", self._rec.text(seconds=60)])

    def design_fix_start(self, req):
        """돌려 본 뒤 설계 고치기 — req = {problem, focus}. AI가 설계의 고칠 곳을 내면 그것을 입혀 래더를 다시 만든다(적용은 design_fix_apply). 화면은 design_fix_poll로 묻는다."""
        import flowgen
        from gxw_ladder import factoryio
        req = req or {}
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        hold = getattr(self, "_agent_hold", 0) - time.time()
        if hold > 0 and not req.get("force"):
            return {"ok": False, "error": f"밖의 AI가 조작 창구로 공장을 맞추는 중입니다 — {int(hold // 60) + 1}분 동안 설계 자동 고치기를 쉽니다(서로 덮어쓰지 않게)"}
        scene, spec = self._design()
        if not scene:
            return {"ok": False, "error": spec}
        problem = str(req.get("problem") or "").strip()[:9000]         # 실험 결과 글이 뒤에 붙는다
        click = req.get("click") if isinstance(req.get("click"), dict) else None   # 사용자가 Factory IO 화면에서 누른 자리(u, v) → 그 주변을 크게 자른 그림도 보낸다
        answers = []                                         # QA에서 정하는 설정: AI가 임의로 정했던 것(ui.assumed)의 몇 번째를 어떤 값으로 → 문제 글에 "답: 질문 → 값" 줄로
        assumed = (spec.get("ui") or {}).get("assumed") or []
        for a in req.get("answers") or []:
            try:
                i, v = int(a["i"]), str(a["value"]).strip()[:80]
            except (KeyError, TypeError, ValueError):
                continue
            if 0 <= i < len(assumed) and v:
                answers.append((i, v))
        if answers:
            problem = "\n".join(f"답: {assumed[i]['q']} → {v}" for i, v in answers) + ("\n" + problem if problem else "")
        if not problem:
            return {"ok": False, "error": "Factory IO에서 본 문제를 적으세요 (예: 부품이 가공기 앞에서 멈춰서 안 들어간다)"}
        if req.get("focus"):
            problem += prompts.focus_note(str(req["focus"])[:600])
        fid = uuid.uuid4().hex[:10]
        job = self._fixes[fid] = {"state": "working", "problem": problem, "round": 0, "design": True, "answers": answers}
        for k in list(self._fixes)[:-12]:
            self._fixes.pop(k, None)

        def run():
            try:
                sc = factoryio.read_scene(scene)
                norm = flowgen.normalize(spec, sc)
                now = "\n".join(str(i) for i in self._loaded.instructions)
                try:                                         # 장면 설정(Emitter·센서 감지 거리) — AI가 값을 정하면 앱이 장면 파일에 넣는다
                    st = factoryio.read_settings(scene)
                except (OSError, ValueError):
                    st = {"items": [], "part_names": [], "base_names": []}
                r = flowauto.fix_design(self._llm(), sc, factoryio.read_layout(scene, sc), spec, problem, self._design_observed(norm), images=(self._fio_shot() or []) + self._fio_shot_crop(click),
                                        settings=factoryio.settings_text(st) + self._layers_text(st, scene, sc), stalled=self._qa_stalled_text())
                scene_changes = factoryio.clean_setting_changes(st, r.get("scene"))
                built = scenegen.from_spec(self, scene, r["spec"])
                before, after = flowgen.spec_text(norm, sc).splitlines(), flowgen.spec_text(built["spec"], sc).splitlines()
                import difflib
                diff = [ln for ln in difflib.unified_diff(before, after, lineterm="", n=0) if ln[:1] in "+-" and ln[:3] not in ("+++", "---")][:60]
                try:                                         # 지금 래더가 설계에서 나온 그대로인가(아니면 손으로·[문제 고치기]로 고친 것이 있다 → 적용하면 사라진다)
                    hand = flowgen.build_il(norm, sc)["il"].strip() != _il_text(self._loaded.instructions).strip()
                except Exception:  # noqa: BLE001
                    hand = False
                errors = built["check"]["errors"]
                job.update(state="ready", base=now, scene=scene, spec_old=spec, spec_new=r["spec"], il=built["il"], names=built["names"], scene_changes=scene_changes,
                           plan={"cause": r["cause"], "summary": r["summary"], "cannot": r["cannot"], "ops": len(r["ops"]), "diff": diff, "errors": errors, "hand_edits": hand,
                                 "scene": [{k: v for k, v in c.items() if k != "key"} for c in scene_changes],
                                 "can_apply": (bool(r["ops"]) or bool(scene_changes)) and not errors, "steps": built["check"]["steps"], "asked_again": r["asked_again"], "vision": r["vision"]})
            except (ValueError, llm.LLMError) as e:
                job.update(state="error", error=str(e))
            except Exception as e:  # noqa: BLE001
                job.update(state="error", error=f"{type(e).__name__}: {e}")

        threading.Thread(target=run, daemon=True).start()
        return {"ok": True, "id": fid}

    def design_fix_poll(self, fid):
        job = self._fixes.get(fid)
        if not job or not job.get("design"):
            return {"ok": False, "error": "그 수정안이 없습니다"}
        return {"ok": True, "state": job["state"], "error": job.get("error"), "plan": job.get("plan"), "applied": bool(job.get("applied_at")), "can_undo": bool(self._fix_undo)}

    def design_fix_apply(self, fid):
        """고친 설계를 저장하고, 그 설계로 만든 래더를 실행 중인 프로그램에 바꿔 넣는다(장치 값·RUN·연결은 그대로). 되돌리기에 지금 프로그램과 예전 설계를 쌓는다."""
        job = self._fixes.get(fid)
        if not job or not job.get("design") or job.get("state") != "ready":
            return {"ok": False, "error": "적용할 수정안이 없습니다"}
        if not job["plan"]["can_apply"]:
            return {"ok": False, "error": "이 수정안은 적용할 수 없습니다: " + "; ".join(job["plan"]["errors"][:3] or ["설계에서 고칠 것이 없음"])}
        now = "\n".join(str(i) for i in self._loaded.instructions)
        if now != job["base"]:
            return {"ok": False, "error": "수정안을 만든 뒤 프로그램이 바뀌었습니다 — 다시 물어 보세요"}
        was_edited = self._edited
        r = self.apply_il(job["il"])
        if not r.get("ok"):
            return r
        if job.get("answers"):                               # 정한 값을 '임의로 정한 설정'에 적어 둔다(다음에 물을 때 그 값이 나오게, 정한 것은 answered)
            ui = dict(job["spec_old"].get("ui") or {})
            ui["assumed"] = [dict(a) for a in ui.get("assumed") or []]
            for i, v in job["answers"]:
                ui["assumed"][i].update(default=v, answered=True)
            job["spec_new"] = {**job["spec_new"], "ui": ui}
        self.scene_spec_save(job["scene"], job["spec_new"])
        self._clamp_line_steps(job["spec_new"])
        try:
            self._rt.mapping.setdefault("names", {}).update({k: v for k, v in (job.get("names") or {}).items() if k not in self._rt.mapping.get("names", {})})
        except Exception:  # noqa: BLE001
            pass
        self._fix_undo.append({"il": now, "edited": was_edited, "values": {}, "summary": job["plan"]["summary"], "spec": job["spec_old"], "scene": job["scene"]})
        del self._fix_undo[:-10]
        job["applied_at"] = time.time()
        out = {"ok": True, "steps": self._project_json()["step_total"], "can_undo": True, "scene": None}
        if job.get("scene_changes"):                         # 장면 설정도 넣는다 — Factory IO가 다시 열어야 먹는다(화면이 새로 고침을 건다). 되돌리기는 백업 파일로
            from gxw_ladder import factoryio
            try:
                w = factoryio.write_settings(job["scene"], job["scene_changes"])
                out["scene"] = {"changed": w["changed"], "backup": w["backup"], "path": w["path"]}
                self._qa_cache = None
            except (OSError, ValueError) as e:
                out["scene"] = {"changed": 0, "error": str(e)}
        return out

    # ---------- QA 세션: 붙여 돌리면서 줄마다 지금 단계를 본다 ----------
    def qa_start(self):
        """QA 세션 준비를 한 번에: Factory IO 연결 → PLC RUN → Factory IO 실행. 된 것·안 된 것을 steps[{what, ok, note}]로(안 된 것이 있어도 세션은 연다)."""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        steps = []
        healed = self._heal_scene()                          # 장면을 백업으로 되돌렸으면 매핑·설계에 남은 없는 장치를 치운다
        if healed:
            steps.append({"what": "장면에 없는 장치 치우기", "ok": True, "note": ", ".join(healed[:8]) + " — 장면 파일이 예전 것으로 돌아가 매핑·설계에서 뺐습니다"})
        # 따로 말이 없으면 마지막으로 하던 그대로 이어 간다(사용자 2026-11-30: "별 이야기 없으면 앱은 마지막으로 하던 거 이어서 되게") —
        # QA를 켤 때 설계를 고치거나(표준 맞추기 · Emitter 하나씩) 투입 방식을 '하나씩 시험'으로 되돌리는 것은 설정 qa_auto_setup을 켰을 때만.
        auto = bool(self._settings.get().get("qa_auto_setup", False))
        try:                                                 # 설비의 목적대로 표준 맞추기 — qa_auto_setup일 때만
            if not auto:
                raise StopIteration
            _sc, _sp = self._design()
            if isinstance(_sp, dict) and (_sp.get("ui") or {}).get("keep_units"):   # 손으로 다듬어 검증한 설계 — 앱을 다시 켜 QA를 켤 때마다 표준으로 덮어쓰지 않는다(2026-11-30: 조립 21단계가 16단계 표준으로 바뀌어 두 셀이 '놓기'에서 섰다)
                raise StopIteration
            us = self.design_units_apply()
            if us.get("ok") and us.get("did"):
                steps.append({"what": "설비의 목적대로 맞추기", "ok": True, "note": " · ".join(us["did"])[:600]})
        except Exception:  # noqa: BLE001
            pass
        try:                                                 # 하나씩 보내는 설계인데 늘 켜 두는 Emitter가 남아 있다(나중에 넣은 팔레트 Emitter 등) → 그것도 한 번에 하나씩으로(qa_auto_setup일 때만)
            if not auto:
                raise StopIteration
            st0 = self.qa_state()
            if (st0.get("feed") or {}).get("can") and (st0.get("feed") or {}).get("always"):
                fs = self.qa_feed_setup()
                if fs.get("ok"):
                    steps.append({"what": "Emitter를 한 번에 하나씩", "ok": True, "note": ", ".join(fs["notes"]) + " — 늘 켜 두면 자리가 빌 때마다 또 나옵니다"})
        except Exception:  # noqa: BLE001
            pass
        need_reopen, wscene = False, (self._rt.mapping.get("scene") or "")
        opc = bool(self._rt.mapping.get("opc_tags"))
        if opc:
            # OPC로 붙는 프로젝트(다른 브리지에 맞춘 장면): Modbus로 붙지 않고, 남의 장면 파일에 카메라·제어 태그를 넣지 않는다.
            # 예전엔 여기서 Modbus 연결을 시도해 2초마다 다시 붙는 링크가 남았고, QA 머리에 'DRIVERS → Modbus … CONNECT … 연결이 끊겼습니다'가 떴다(Factory IO는 OPC로 잘 붙어 있었다)
            if self._rt.link:
                self.fio_disconnect()
            st = self._opc.status() if self._opc else {}
            if not st.get("running"):
                st = (self.opc_start().get("opc") or {})
            n = st.get("clients")
            steps.append({"what": "Factory IO 연결 (OPC UA)", "ok": bool(st.get("running") and n),
                          "note": f"{st.get('endpoint', '')} · 붙은 클라이언트 {n}" if n else
                          "OPC UA 서버는 켜져 있습니다 — Factory IO에서 DRIVERS → OPC Client DA/UA → CONNECT" if st.get("running") else "OPC UA 서버를 켜지 못했습니다"})
            self._rt.running = True
            steps.append({"what": "PLC RUN", "ok": True, "note": ""})
            steps.append({"what": "Factory IO 실행(▶)", "ok": True, "note": "OPC로 붙는 장면이라 앱이 ▶를 누를 수 없습니다 — Factory IO에서 직접"})
            self._qa_run_bad, self._qa_run_try = False, time.time()
            self._qa_seen, self._qa_far = {}, {}
            self._track_on, self._tracker = True, None
            scene, why = self._design()
            return {"ok": True, "steps": steps, "design": bool(scene), "why": "" if scene else why, "need_reopen": False, "scene": wscene}
        if wscene and Path(wscene).is_file():
            made = self._ensure_top_cams(wscene)              # 위 카메라가 없는 장면이면 QA를 켜는 김에 만든다 — 설정 scene_edit이 허락할 때만(ask면 화면이 물은 뒤)
            if made:
                need_reopen = True
                steps.append({"what": "설비 위 카메라 만들기", "ok": True, "note": f"{made}대를 장면 파일에 넣었습니다 — Factory IO가 장면을 다시 엽니다"})
        if wscene and Path(wscene).is_file():                # 제어 태그(실행·카메라·배속)가 안 이어져 있으면 여기서도 이어 준다 — QA를 바로 켜도 카메라가 따라가게
            w = self.scene_wire_controls(wscene, auto=True)
            if w.get("ok") and w.get("added"):
                need_reopen = True
                steps.append({"what": "제어 태그 잇기 (실행 · 카메라)", "ok": True, "note": f"{len(w['added'])}개를 장면 파일에 이었습니다 — Factory IO가 장면을 다시 엽니다"})
        linked = bool(self._rt.link and self._rt.link.connected)
        note = "이미 연결돼 있습니다"
        if not linked:
            try:
                srv = self._fio_server()
                r = self.fio_connect({"fio_host": srv["host"], "fio_port": srv["port"], "mb_master": "tcp"} if srv else None)
            except Exception as e:  # noqa: BLE001
                r = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            linked = bool(r.get("ok"))
            note = (f"{srv['host']}:{srv['port']}" if srv else "") if linked else "Factory IO에서 장면을 열고 DRIVERS → Modbus TCP/IP Server → CONNECT 한 뒤 다시 누르세요" + (f" ({r.get('error')})" if r.get("error") else "")
        steps.append({"what": "Factory IO 연결", "ok": linked, "note": note})
        self._rt.running = True
        steps.append({"what": "PLC RUN", "ok": True, "note": ""})
        try:
            self.fio_controls()
            r = self.fio_control("run", True)
        except Exception as e:  # noqa: BLE001
            r = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        steps.append({"what": "Factory IO 실행(▶)", "ok": bool(r.get("ok")), "note": r.get("note") or "" if r.get("ok") else (r.get("error") or "") + " — Factory IO에서 ▶를 직접 누르세요"})
        self._qa_run_bad, self._qa_run_try = not r.get("ok"), time.time()
        self._qa_seen, self._qa_far = {}, {}
        self._track_on, self._tracker = True, None            # 아이템 추적(itemtrack) — qa_state가 설계에 맞춰 만든다
        if auto and getattr(self, "_agent_hold", 0) <= time.time():  # qa_auto_setup일 때만 — 아니면 투입 방식(M998)도 하던 그대로. 밖의 AI가 조작 중이면 투입 방식(M998)은 그대로 — 새로 고침 뒤 QA가 다시 켜지며 연속 투입을 꺼 공장이 섰다(2026-11-23)
            self.qa_feed(False)                              # QA는 '한 번에 하나씩 보내는 시험'부터 (성공하면 화면이 연속 투입으로 넘긴다)
        scene, why = self._design()
        return {"ok": True, "steps": steps, "design": bool(scene), "why": "" if scene else why, "need_reopen": need_reopen, "scene": wscene,
                "scene_ask": self._scene_ask_payload(wscene)}

    # ---------- 설비 창: 설비 하나의 옵션 전부 + 이어진 센서·설비 ----------
    def _part_ctx(self):
        """(배치(장치는 이 프로젝트의 매핑대로), 정리된 설계 또는 None, 설계가 없는 이유, 장면 설정, 장면 경로, 저장된 설계) — 장면 파일·매핑·설계가 그대로면 기억한 것을 쓴다"""
        import flowgen
        from gxw_ladder import factoryio
        scene = (self._rt.mapping.get("scene") or "") if self._rt else ""
        if not scene or not Path(scene).is_file():
            return None
        m = self._rt.mapping
        spec = self._spec_load(scene)
        if spec and isinstance(spec.get("steps"), list):
            spec = self._design_repair(scene, spec)           # 없어진 장치 → 치우거나 흐름을 다시(읽지 못했다고만 하지 않는다)
        key = (scene, Path(scene).stat().st_mtime, json.dumps([m.get(t) for t in ("inputs", "outputs", "input_registers", "holding_registers")], sort_keys=True),
               json.dumps(spec, sort_keys=True, ensure_ascii=False))
        c = getattr(self, "_part_cache", None)
        if c and c[0] == key:
            return c[1]
        lay = tutor.project_layout(self, scene)
        if not lay:
            return None
        norm, why = None, ""
        if spec and isinstance(spec.get("steps"), list):
            try:
                norm = flowgen.normalize(spec, factoryio.read_scene(scene))
            except ValueError as e:
                why = f"저장된 설계를 읽지 못했습니다: {e}"
        else:
            why = "이 장면에 저장해 둔 공정 설계가 없습니다"
        try:
            st = factoryio.read_settings(scene)
        except (OSError, ValueError):
            st = {"items": [], "part_names": [], "base_names": []}
        ctx = {"layout": lay, "norm": norm, "why": why, "settings": st, "scene": scene, "spec": spec}
        self._part_cache = (key, ctx)
        return ctx

    def part_info(self, i):
        """설비 창의 내용(partinfo.info) — 화면이 열려 있는 동안 1초마다 다시 묻는다(지금 값)"""
        import partinfo
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        try:
            ctx = self._part_ctx()
            if not ctx:
                return {"ok": False, "error": "이 프로젝트에 이어진 Factory IO 장면이 없습니다"}
            return partinfo.info(self, int(i), ctx["layout"], ctx["norm"], ctx["why"], ctx["settings"])
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    def part_settings_apply(self, changes):
        """설비 창에서 고친 Factory IO 장면 설정을 장면 파일에 넣는다 — changes[{id, field, value}]. Factory IO는 장면을 다시 열어야 먹는다(화면이 새로 고침을 건다)."""
        from gxw_ladder import factoryio
        ctx = self._part_ctx() if self._rt else None
        if not ctx:
            return {"ok": False, "error": "이 프로젝트에 이어진 Factory IO 장면이 없습니다"}
        try:
            st = factoryio.read_settings(ctx["scene"])
            clean = factoryio.clean_setting_changes(st, [{**c, "why": "사용자가 설비 창에서 고침"} for c in changes or [] if isinstance(c, dict)])
            if not clean:
                return {"ok": False, "error": "바꿀 값이 없습니다 (지금 값과 같거나 범위를 벗어남)"}
            w = factoryio.write_settings(ctx["scene"], clean)
        except (OSError, ValueError) as e:
            return {"ok": False, "error": str(e)}
        self._part_cache = self._qa_cache = None
        return {"ok": True, "scene": {"changed": w["changed"], "backup": w["backup"], "path": w["path"]},
                "changes": [{k: v for k, v in c.items() if k != "key"} for c in clean]}

    def part_design_apply(self, i, edits):
        """설비 창에서 고친 설계(늘 켜 두기 · 단계의 넘어가는 때 · 분류 조건)를 설계에 입히고 래더를 다시 만들어 넣는다(되돌리기에 쌓는다) — AI 없이."""
        import partinfo
        if self._ladder_only():
            return {"ok": False, "error": LADDER_KEEP}      # 설계에서 래더를 다시 만들면 사용자의 래더가 통째로 바뀐다
        ctx = self._part_ctx() if self._rt else None
        if not ctx or not ctx["norm"]:
            return {"ok": False, "error": (ctx or {}).get("why") or "이 프로젝트에 이어진 공정 설계가 없습니다"}
        parts = ctx["layout"]["parts"]
        if not 0 <= int(i) < len(parts):
            return {"ok": False, "error": "그 설비가 없습니다"}
        mine = {t["device"] for t in parts[int(i)]["tags"] if t.get("device")}
        ops, notes = partinfo.design_ops(ctx["norm"], edits or {}, mine)
        if not ops:
            return {"ok": False, "error": "바뀐 것이 없습니다"}
        try:
            new = flowauto.apply_ops(ctx["spec"], ops)
            built = scenegen.from_spec(self, ctx["scene"], new)
        except ValueError as e:
            return {"ok": False, "error": f"그 값으로는 설계가 되지 않습니다: {e}"}
        if built["check"]["errors"]:
            return {"ok": False, "error": "그 값으로 만든 래더가 검사에 걸립니다: " + "; ".join(built["check"]["errors"][:3])}
        now, was_edited = "\n".join(str(x) for x in self._loaded.instructions), self._edited
        r = self.apply_il(built["il"])
        if not r.get("ok"):
            return r
        self.scene_spec_save(ctx["scene"], new)
        self._fix_undo.append({"il": now, "edited": was_edited, "values": {}, "summary": "설비 창: " + " / ".join(notes), "spec": ctx["spec"], "scene": ctx["scene"]})
        del self._fix_undo[:-10]
        self._part_cache = self._qa_cache = None
        return {"ok": True, "notes": notes, "steps": self._project_json()["step_total"], "can_undo": True}

    def qa_probe_start(self, req=None):
        """QA 실험: 멈춘 자리(req = {line, k})나 고른 설비(req = {part})에 관련된 액추에이터를 하나씩 잠깐 뒤집어 보고 바뀐 센서를 적는다 → qa_probe_poll. 결과 글은 AI에게 줄 문제 글에 붙인다."""
        import flowgen
        import probe
        import tutor
        from gxw_ladder import factoryio
        req = req or {}
        rt = self._rt
        if not self._loaded or not rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        if not (rt.running and rt.link and rt.link.connected):
            return {"ok": False, "error": "실험은 Factory IO에 연결돼 RUN 중일 때만 할 수 있습니다"}
        old = getattr(self, "_probe", None)
        if old and old.state == "working":
            return {"ok": False, "error": "실험이 이미 진행 중입니다"}
        scene, spec = self._design()
        if not scene:
            return {"ok": False, "error": spec}
        try:
            sc = factoryio.read_scene(scene)
            norm = flowgen.normalize(spec, sc)
        except (OSError, ValueError) as e:
            return {"ok": False, "error": f"설계를 읽지 못했습니다: {e}"}
        lay = tutor.project_layout(self, scene)
        names = {t["device"]: t["name"] for p in (lay or {}).get("parts", []) for t in p["tags"] if t.get("device")}
        devs = probe.candidates(norm, lay, req.get("line"), req.get("k"), req.get("part"))
        if not devs:
            return {"ok": False, "error": "실험해 볼 액추에이터를 찾지 못했습니다 (이 범위에 매핑된 출력이 없습니다)"}
        self._probe = probe.Probe(self, devs, names).start()
        return {"ok": True, "devices": [{"dev": d, "name": names.get(d, "")} for d in devs], "seconds": round(len(devs) * (probe.HOLD + probe.SETTLE), 1)}

    def qa_probe_poll(self):
        import probe
        p = getattr(self, "_probe", None)
        if not p:
            return {"ok": False, "error": "실험이 없습니다"}
        return {"ok": True, "state": p.state, "error": p.error, "progress": p.progress, "results": p.results, "text": probe.text(p.results) if p.state != "working" else ""}

    # ---- AI 자율 QA: 연결된 AI가 조작 창구를 직접 쥐고 끝까지 돌 때까지 스스로 실험·수정·확인(qaagent.py)
    @staticmethod
    def _decode_images(urls) -> list:
        """화면이 보낸 data URL들 → [(바이트, MIME)] (4장까지 · 한 장 8 MB까지 · 그림이 아닌 것은 버린다)"""
        import base64
        out = []
        for u in (urls if isinstance(urls, list) else [])[:4]:
            m = re.match(r"data:(image/(?:png|jpeg|webp|gif));base64,(.+)$", str(u or ""), re.S)
            if not m:
                continue
            try:
                data = base64.b64decode(m.group(2), validate=False)
            except Exception:  # noqa: BLE001
                continue
            if 0 < len(data) <= 8_000_000:
                out.append((data, m.group(1)))
        return out

    def qa_agent_start(self, req=None):
        """req = {goal(사용자가 본 것·바라는 것), minutes}. 화면은 qa_agent_poll(since)로 진행 기록을 묻는다."""
        import qaagent
        req = req if isinstance(req, dict) else {}
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        old = getattr(self, "_agent", None)
        if old and old.state in ("starting", "running"):
            return {"ok": False, "error": "AI가 이미 공장을 붙잡고 있습니다"}
        team = getattr(self, "_team", None)
        if team is not None and team.any_running():
            return {"ok": False, "error": "AI 팀이 일하는 중입니다 — 팀에게 말하거나, 팀을 멈춘 뒤 시키세요"}
        left = getattr(self, "_outside_until", 0) - time.time()
        if left > 0:                                         # 밖의 AI가 '내가 작업 중'이라고 잡아 둠(gxw_agent_hold) — 둘이 같은 설계·장면을 서로 덮어쓰지 않게
            return {"ok": False, "error": f"밖에서 다른 AI가 이 공장을 고치는 중입니다(약 {int(left // 60) + 1}분 남음) — 끝난 뒤 다시 시키세요. 적어 둔 말은 그대로 남습니다"}
        s = self._settings.get()
        use_cli = s.get("provider") == "cli"
        if use_cli and s.get("cli_tool", "claude") != "claude":
            return {"ok": False, "error": "구독 CLI 가운데 자율 QA는 Claude Code로만 됩니다(Codex·Gemini CLI는 도구 연결 옵션을 확인하지 못함) — "
                                          "API 키로 연결한 AI(Claude API·OpenAI 호환·Gemini·OpenRouter·Ollama)는 앱이 직접 도구를 쥐여 줍니다"}
        scene, why = self._design()
        if not scene and not self._ladder_only():             # 래더를 그대로 돌리는 프로젝트(intel_twin 등)는 공정 설계 없이 AI가 래더를 직접 고친다
            return {"ok": False, "error": why}
        # mode ask = QA 칸에 적은 요청 하나(피드백 · 래더 수정 · 조건 추가)를 도구를 쥔 AI가 직접 한다 — 예전의 '수정안만 내는 AI'는 태그 잇기·실험을 못 해
        # "아무리 해달라고 해도 안 됐다"(사용자). full = 공장 전체를 끝까지.
        mode = "ask" if req.get("mode") == "ask" else "full"
        goal = str(req.get("goal") or "")[:9000]
        if mode == "ask" and not goal.strip():
            return {"ok": False, "error": "무엇을 할지 적으세요"}
        self._agent_notes = []                                # AI가 하는 중에 사용자가 보낸 피드백(qa_agent_note) — 새 요청마다 비운다
        self._user_imgs = self._decode_images(req.get("images"))      # 입력칸에 붙여 넣은 그림 — AI가 gxw_user_images로 본다(요청마다 새로)
        if self._user_imgs:
            goal += (f"\n\n[사용자가 그림 {len(self._user_imgs)}장을 붙였다 — 다른 일보다 먼저 gxw_user_images(n=1…{len(self._user_imgs)})로 볼 것. "
                     "그림에 보이는 것은 사실이다(어느 설비·어느 자리인지 gxw_layout·gxw_cameras로 맞춰 볼 것)]")
        try:
            minutes = max(5.0, min(120.0, float(req.get("minutes") or (25 if mode == "ask" else 40))))
        except (TypeError, ValueError):
            minutes = 40.0
        hist = getattr(self, "_agent_hist", None)
        if hist is None or getattr(self, "_agent_hist_scene", None) != scene:
            hist, self._agent_hist_scene = [], scene
        if old and old.goal and (old.summary or old.error):       # 앞 요청과 그 보고를 다음 요청에 붙인다(이어서 "그거 말고 반대로" 같은 말이 통하게)
            hist.append(f"- 요청: {old.goal[:400]}\n  보고: {(old.summary or old.error)[:900]}")
        self._agent_hist = hist[-4:]
        history = "\n".join(self._agent_hist) if mode == "ask" else ""
        if use_cli:
            self._agent = qaagent.Agent(self, goal, minutes, mode=mode, history=history)
        else:
            import apiagent                                  # API 키로 연결한 AI — 앱이 도구 호출 고리를 직접 돌린다
            self._agent = apiagent.Agent(self, goal, minutes, mode=mode, history=history)
        self._agent.start()
        return {"ok": True, "agent": self._agent.view()}

    def qa_agent_poll(self, since=0):
        a = getattr(self, "_agent", None)
        return {"ok": True, "agent": a.view(since) if a else None,
                "notes_read": [n["id"] for n in getattr(self, "_agent_notes", []) if n["read"]]}

    def qa_agent_note(self, text, images=None):
        """AI가 하는 중에 사용자가 보낸 피드백 — 끊지 않고, **AI가 다음에 부르는 도구의 답 끝에 붙여** 바로 읽게 한다(agent_note_text — mcp_server.call이 붙인다).
        (사용자: "유저 피드백을 곧바로 읽게" → 하던 일을 끊으면 래더·장면이 어중간하게 남으므로 다음 동작 사이에 끼워 읽힌다.) 지켜보는 도구(gxw_watch·gxw_takt)는 피드백이 오면 바로 돌아온다.
        → {ok, id} — AI가 하는 중이 아니면 ok False(화면이 예전처럼 대기에 둔다). 읽힌 것은 qa_agent_poll의 notes_read."""
        a = getattr(self, "_agent", None)
        text = str(text or "").strip()[:1500]
        if not a or a.state not in ("starting", "running") or not text:
            return {"ok": False}
        imgs = self._decode_images(images)
        first = len(getattr(self, "_user_imgs", None) or []) + 1
        if imgs:
            self._user_imgs = list(getattr(self, "_user_imgs", None) or []) + imgs
        notes = self.__dict__.setdefault("_agent_notes", [])
        nid = (notes[-1]["id"] + 1) if notes else 1
        notes.append({"id": nid, "text": text, "read": False, "imgs": [first, first + len(imgs) - 1] if imgs else None})
        return {"ok": True, "id": nid}

    # ---------- 앱의 안내: 수습하지 말고 다시 시작 ----------
    # (사용자: "공장이 수습할 수 없을 정도가 되고, 수정안을 시험해 보다가 수습이 힘들어지면 앱 AI가 쓸데없이 시간 지체하지 말고 공장 재시작해서 수정 사항 검증·재수정·개선을 신속하게")
    # 지침(PLAYBOOK의 [수습하지 말고 다시 시작])만으로는 AI가 엉킨 공장을 붙들고 있을 수 있다 → 도구를 부를 때마다 앱이 상태를 보고, 때가 되면 그 도구의 답 끝에 붙여 준다.
    GUIDE_CHANGE = ("gxw_design_apply", "gxw_apply_program", "gxw_ladder_edit", "gxw_routine", "gxw_sort", "gxw_sort_rules", "gxw_split_line", "gxw_triggers", "gxw_scene_settings",
                    "gxw_scene_move", "gxw_scene_add", "gxw_scene_remove", "gxw_align", "gxw_fit_part", "gxw_pace", "gxw_takt")
    GUIDE_MESS = ("gxw_try", "gxw_pulse", "gxw_force", "gxw_write_device", "gxw_selfcheck")
    GUIDE_LOOK = ("gxw_watch", "gxw_repeat", "gxw_burst", "gxw_screenshot", "gxw_views", "gxw_flow_state", "gxw_lost", "gxw_read_devices", "gxw_recent_events", "gxw_app_view")

    def agent_guide_text(self, name: str, args=None, now: float | None = None, state: dict | None = None) -> str:
        """방금 부른 도구(name)를 적어 두고, 다시 시작할 때가 됐으면 AI에게 줄 글을 돌려준다(아니면 '').
        때: ① 수정을 넣고 2분 넘게 gxw_start 없이 다른 일을 함 ② 멈춘 줄이 셋 이상(60초 넘게)이고 마지막 시작에서 3분 넘음 ③ 손으로 건드린 것(강제·실험)이 여섯 번을 넘음
        ④ 마지막 시작에서 8분이 넘었는데 그동안 끝까지 간 것이 하나도 안 늘음. 안내는 3분에 한 번, gxw_start를 부르면 모두 처음으로."""
        a = getattr(self, "_agent", None)
        if not a or a.state not in ("starting", "running"):
            # AI 팀(지금은 이것이 기본 길)의 팀원이 부른 것 — 예전엔 _agent만 봐서 팀 AI에게는 앱의 안내가 하나도 안 갔다
            tl = getattr(self, "_tl", None)
            team, me = getattr(self, "_team", None), getattr(tl, "member", "") if tl is not None else ""
            a = team.agents.get(me) if team is not None and me else None
            if not a or getattr(a, "state", "") not in ("starting", "running"):
                if not (team is not None and team.any_running()):
                    self._guide = None
                return ""
        now = time.time() if now is None else now
        stall = self._ladder_guide(a, name, now) if hasattr(self, "_ladder_guide") else ""            # 래더를 그대로 돌리는 프로젝트: 단계 레지스터가 한참 그대로인 구역
        if stall:
            return stall
        g = getattr(self, "_guide", None)
        if not g or g.get("agent") is not a:
            g = self._guide = {"agent": a, "start": now, "change": 0.0, "mess": 0, "hint": 0.0, "chk": 0.0, "done0": None, "done": None, "stalled": []}
        if name in ("gxw_start", "gxw_fio_refresh"):
            g.update(start=now, change=0.0, mess=0, done0=None)
            return ""
        changed = name in self.GUIDE_CHANGE and not (name in ("gxw_align", "gxw_fit_part", "gxw_pace", "gxw_takt", "gxw_scene_settings", "gxw_triggers", "gxw_routine", "gxw_sort", "gxw_sort_rules")
                                                     and not any((args or {}).get(k) for k in ("apply", "opts", "cfg", "changes", "simple", "path", "auto", "set")))
        if changed:
            g["change"] = now
        if name in self.GUIDE_MESS:
            g["mess"] += 1
        if now - g["chk"] >= 45 or state is not None:        # 멈춘 줄·끝까지 간 수는 45초에 한 번만 다시 본다
            g["chk"] = now
            try:
                st = state if state is not None else self.qa_state()
                lines = st.get("lines") or [] if isinstance(st, dict) else []
                g["stalled"] = [l.get("name") or "" for l in lines if (l.get("k") or 0) > 0 and (l.get("secs") or 0) >= 60 and (l.get("wait") or {}).get("type") != "time"]
                g["done"] = sum(l.get("done") or 0 for l in lines)
                if g["done0"] is None:
                    g["done0"] = g["done"]
            except Exception:  # noqa: BLE001
                pass
        # 같은 막힘을 보기만 되풀이한다(사용자: "이미 다 걸려서 개선의 여지가 없는 상황에서 그냥 계속 넋놓고 지켜 보는데 … 빨리빨리 끝내고 수정작업이나 개선 작업을")
        # — 고치는 도구 없이 '보는 도구'만 잇달아 부르는데 서 있는 줄·단계가 그대로면, 네 번째부터 1분에 한 번 그만 보라고 일러 준다.
        if changed or name in self.GUIDE_MESS:
            g["same"], g["sig"] = 0, None
        elif name in Api.GUIDE_LOOK:
            try:
                if state is not None or now - g.get("sigt", 0.0) >= 8:
                    st = state if state is not None else self.qa_state()
                    g["sigt"] = now
                    sig = tuple(sorted((l.get("name") or "", l.get("k") or 0) for l in (st.get("lines") or [] if isinstance(st, dict) else [])
                                       if (l.get("k") or 0) > 0 and (l.get("secs") or 0) >= 20 and (l.get("wait") or {}).get("type") != "time"))
                    g["same"] = g.get("same", 0) + 1 if sig and sig == g.get("sig") else (1 if sig else 0)
                    g["sig"] = sig
                elif g.get("sig"):
                    g["same"] = g.get("same", 0) + 1
            except Exception:  # noqa: BLE001
                pass
            if g.get("same", 0) >= 4 and now - g.get("hint2", 0.0) >= 60:
                g["hint2"] = now
                where = ", ".join(f"'{n}' {k}단계" for n, k in (g.get("sig") or ())[:3])
                try:
                    a._add("info", f"앱의 안내: 같은 막힘({where})을 {g['same']}번째 보기만 하고 있어 — 그만 보고 고치라고 AI에게 알렸습니다")
                except Exception:  # noqa: BLE001
                    pass
                return (f"\n\n[앱의 안내 — 그만 보고 고칠 것] 고친 것 없이 같은 막힘({where})을 {g['same']}번째 보고 있다. 더 보거나 기다려도 달라지지 않는다. "
                        "지금까지 본 것으로 원인을 **하나** 정해 바로 고치고(gxw_design_apply · 장면 도구) **gxw_start**로 처음부터 돌려 그 구간만 확인할 것. "
                        "원인이 확실하지 않아도 가장 그럴듯한 고침을 넣고 돌려서 가려낸다 — 보기·기다리기·사진을 더 하지 말 것.")
        if now - g["hint"] < 180:
            return ""
        why = ""
        if g["change"] and now - g["change"] >= 120:
            why = f"수정을 넣은 지 {int((now - g['change']) // 60)}분이 지났는데 처음부터 다시 돌려 확인하지 않았다"
        elif len(g["stalled"]) >= 3 and now - g["start"] >= 180:
            why = f"줄 {len(g['stalled'])}개가 1분 넘게 서 있다({', '.join(n for n in g['stalled'][:3] if n)}{' …' if len(g['stalled']) > 3 else ''}) — 공장이 엉켰다"
        elif g["mess"] >= 6:
            why = f"설비를 손으로 건드린 것(강제·실험)이 {g['mess']}번이다 — 부품과 설비가 제자리가 아닐 수 있다"
        elif now - g["start"] >= 480 and g["done0"] is not None and g["done"] is not None and g["done"] <= g["done0"]:
            why = f"마지막으로 다시 시작한 지 {int((now - g['start']) // 60)}분인데 그동안 끝까지 간 것이 하나도 늘지 않았다"
        if not why:
            return ""
        g["hint"] = now
        try:
            a._add("info", "앱의 안내: " + why + " — 다시 시작해 확인하라고 AI에게 알렸습니다")
        except Exception:  # noqa: BLE001
            pass
        return ("\n\n[앱의 안내 — 다시 시작] " + why + ". 제자리에서 수습하려고 시간을 쓰지 말 것: 지금까지 알아낸 원인을 한 줄로 정리하고(고칠 것이 있으면 먼저 넣고) "
                "**바로 gxw_start**로 처음부터 돌려, gxw_watch {expect}로 그 구간의 사건만 기다린다(시간을 채우지 말 것) → missed면 고쳐서 다시 gxw_start. 길이 막힌 공장에서는 더 시험하지 않는다. (지침의 [수습하지 말고 다시 시작] · [시간이 아니라 사건을 기다린다])")

    def agent_note_text(self) -> str:
        """아직 안 읽힌 피드백을 AI에게 줄 글로(읽음으로 표시) — 없으면 ''"""
        a = getattr(self, "_agent", None)
        new = [n for n in getattr(self, "_agent_notes", []) if not n["read"]]
        if a and a.state in ("starting", "running") and not new:
            due = getattr(self, "_note_due", None)           # 읽은 피드백에 아직 "[답]"으로 답하지 않았으면 다음 도구의 답에 한 번 더 일러 준다(세 번까지)
            if due:
                answered = any(l["kind"] == "say" and re.match(r"\s*\**\[답", l["text"]) and a.t0 + l["t"] >= due["at"] - 1 for l in a.log[-60:])
                if answered or due["nag"] >= 3:
                    self._note_due = None
                else:
                    due["nag"] += 1
                    return ("\n\n[아직 사용자의 피드백에 답하지 않았다 — 다른 도구를 부르기 전에 **`[답 #번호]`로 시작하는 한두 문장**으로 그 말에 직접 답할 것: "
                            f"{due['text'][:300]}]")
        if not new or not a or a.state not in ("starting", "running"):
            return ""
        self._note_due = {"at": time.time(), "text": " / ".join(f"#{n['id']} \"{n['text'][:150]}\"" for n in new), "nag": 0}
        for n in new:
            n["read"] = True
        # 번호를 붙여 준다 — AI가 "[답 #n]"으로 답하면 화면이 그 말과 짝짓는다(사용자: "요구사항과 전혀 맞지 않는 답변을 서로 매칭" — 예전엔 화면이 가장 최근 말에 붙였다)
        rows = [f"- #{n['id']} {n['text']}" + (f" (그림 {n['imgs'][1] - n['imgs'][0] + 1}장 — gxw_user_images n={n['imgs'][0]}…{n['imgs'][1]}로 먼저 볼 것)" if n.get("imgs") else "") for n in new]
        try:
            a._add("info", "AI가 방금 보낸 피드백을 읽었습니다 — 다음 동작부터 반영합니다")
        except Exception:  # noqa: BLE001
            pass
        return ("\n\n[사용자가 방금 보낸 피드백 — 이 도구의 결과가 아니라 **지금 일하는 중에 사용자가 직접 한 말**이다. 지침의 [일하는 중에 온 피드백]대로 바로 반영할 것]\n" + "\n".join(rows)
                + "\n→ **다음에 하는 말은 반드시 `[답 #번호]`로 시작해 그 번호의 말에 직접 답한다**(여럿이면 말마다 따로 — `[답 #3] …` 줄, `[답 #4] …` 줄): 무엇으로 알아들었는지 · (사용자가 원인을 짚었으면) 그것이 맞는지 — 모르면 '확인해 보겠습니다' · 지금부터 무엇을 할지. "
                  "화면은 그 번호로 사용자의 말과 답을 짝지어 보인다 — 번호를 틀리거나 빼면 엉뚱한 말에 붙거나 짝이 안 보인다. "
                  "하던 일의 진행 상황(다른 것을 찍어 본다 등)을 이 말에 대한 답처럼 쓰지 말 것. 그 답을 하기 전에는 다른 말을 하지 않는다.")

    def qa_agent_stop(self):
        a = getattr(self, "_agent", None)
        if a:
            a.halt()
        return {"ok": True}

    # ---------- 래더를 그대로 돌리는 프로젝트(설계에서 만든 래더가 아님) ----------
    @property
    def _tl(self):
        tl = self.__dict__.get("_tl_obj")
        if tl is None:
            tl = self.__dict__["_tl_obj"] = threading.local()
        return tl

    def _ladder_only(self) -> bool:
        """지금 래더가 공정 설계(flowgen)에서 나온 것이 아닌가 — 사용자의 .gxw·CSV를 그대로 돌리는 프로젝트.
        (설계에서 만든 래더에는 줄마다 '단계 복사' 설명문이 있다 — 최적화해도 남는다.) 그런 프로젝트에 설계 넣기를 하면 래더가 통째로 바뀐다 → AI는 래더를 직접 고친다."""
        L = self._loaded
        if not L:
            return False
        ins = L.instructions
        key = (id(ins), len(ins))
        c = self.__dict__.get("_lo_cache")
        if c and c[0] == key:
            return c[1]
        v = not any("단계 복사" in str(i) for i in ins if str(i).startswith("NOTE"))
        self.__dict__["_lo_cache"] = (key, v)
        return v

    # ---------- 래더를 그대로 돌리는 프로젝트의 '선 구역' ----------
    # (사용자 2026-12-01: 원료가 가공기 앞에 쌓여 겹친 화면 — "이거 공장 난장판인데 계속 돌리는데 이거 일부러 이러는거냐?" →
    #  "앱ai가 공정을 제대로 돌게 만들어야 하는 건데 자꾸 외부ai가 들어가게 만들면 어떻하냐")
    # 설계 프로젝트는 줄마다 단계·기다리는 센서를 앱이 알아 막힘을 잡는데, .gxw를 그대로 돌리면 그 표가 없어 앱이 공장이 선 것을 몰랐다 → 앱 AI가 엉킨 공장에서 계속 일했다.
    # 래더에서 '단계 레지스터'(MOV 상수로 여러 값이 들어가고 = 비교로 쓰이는 D)를 찾아 그 값이 바뀐 때를 적는다.
    STALL_SEC = 90.0                                         # 0이 아닌 단계가 이만큼 그대로면 '섰다'(1배속 기준 — 가공·크레인 한 바퀴보다 길게)

    def _ladder_steps(self) -> list:
        """단계 레지스터로 보이는 D 장치들 [(장치, 이름)] — 래더가 바뀌면 다시 찾는다"""
        L = self._loaded
        if not L:
            return []
        ins = L.instructions
        key = (id(ins), len(ins))
        c = self.__dict__.get("_lsteps_cache")
        if c and c[0] == key:
            return c[1]
        movs, cmps = {}, set()
        for i in ins:
            op, ops = str(i.op).upper(), [o.text.upper() for o in i.operands]
            if op in ("MOV", "MOVP") and len(ops) == 2 and re.match(r"^K\d+$", ops[0]) and re.match(r"^D\d+$", ops[1]):
                movs.setdefault(ops[1], set()).add(int(ops[0][1:]))
            elif re.match(r"^(LD|AND|OR)(=|<>|>=|<=|>|<)$", op):
                cmps.update(o for o in ops if re.match(r"^D\d+$", o))
        names = {}
        try:
            names = {str(k).upper(): str(v) for k, v in (self._rt.mapping.get("names") or {}).items()} if self._rt else {}
        except Exception:  # noqa: BLE001
            pass
        out = [(d, names.get(d, "")) for d, vals in movs.items() if len(vals) >= 3 and d in cmps and not d.startswith("D9")]
        out.sort(key=lambda x: int(x[0][1:]))
        out = out[:40]
        self.__dict__["_lsteps_cache"] = (key, out)
        return out

    def _ladder_stalls(self, now: float | None = None) -> list:
        """단계 레지스터마다 지금 값과 그 값이 된 뒤 지난 초 → 0이 아니고 STALL_SEC 넘게 그대로인 것 [{dev, name, value, secs}]"""
        if not self._ladder_only() or not self._rt or not self._rt.running:
            return []
        now = time.time() if now is None else now
        seen = self.__dict__.setdefault("_lsteps_seen", {})
        plc, out = self._rt.plc, []
        grace = self._in_reset_grace()
        # 공장이 실제로 얼어 있나 — 어느 센서(X)든 최근에 바뀌었으면 다른 구역은 돌고 있다: 한 구역이 오래 같은 단계인 것은 대개 정상 대기다
        # (사용자 2026-12-06: 구역 2(제작 요청 대기)·구역 3(부품 대기)을 '섰다'로 보고 앱이 공장을 계속 다시 시작해 PLC가 자꾸 STOP이었다)
        # → 센서가 하나라도 바뀌는 동안은 STALL_SEC의 3배를 넘어야 '섰다'로 본다
        ev = list(getattr(getattr(self, "_rec", None), "events", None) or [])[-800:]
        lastx = max((t for t, d, _v in ev if str(d)[:1] == "X"), default=0.0)
        moving = bool(lastx) and now - lastx < 30.0
        limit = self.STALL_SEC * (3.0 if moving else 1.0)
        for d, nm in self._ladder_steps():
            try:
                v = int(plc.read(d))
            except Exception:  # noqa: BLE001
                continue
            old = seen.get(d)
            if grace or not old or old[0] != v:               # 리셋 직후 — 시계를 지금부터
                seen[d] = (v, now)
                continue
            if v != 0 and now - old[1] >= limit:
                out.append({"dev": d, "name": nm, "value": v, "secs": int(now - old[1])})
        return out

    # ---------- 시험이 의미 없어짐(쌓임·걸림 · 단계가 섬 · 사건이 안 옴) → AI에게 고치고 다시 시작하게 ----------
    # (사용자 2026-12-01: "test 돌리다가 공정이 막히거나 컨베이어에 여러 아이템이 걸려서 더 이상 test가 의미가 없어지면 알아서 관련 사항 수정하고 공장 재가동하도록")
    # 걸림 = 부품을 보는 센서가 그 센서가 놓인 컨베이어의 구동이 켜진 채 JAM_SEC 넘게 '있음' — 벨트는 도는데 물건이 안 나간다(밀림·끼임).
    # 쌓임 = 한 컨베이어 위 센서 둘 넘게가 구동이 켜진 채 함께 오래 '있음'.
    # 뭉침(bunch, 2026-12-01 — 사용자: "컨베이어나 CNC에 material이 뭉쳐도 reset 안 하고 있다") = 구동이 꺼져 있어도 물건이 붙어 서 있다:
    #   ① 한 벨트 위 부품 센서 둘 넘게가 함께 BUNCH_SEC 넘게 '있음'(한 벨트에 하나 — 사용자 규칙 위반)
    #   ② 바로 이어진 두 벨트의 끝 센서·입구 센서가 함께 '있음'(붙어 섬)
    #   ③ 가공기가 바쁜(Busy) 동안 입구 센서와 그 앞 벨트 센서가 함께 '있음'(다음 원료가 너무 일찍 옴)
    #   일부러 버퍼로 쓰는 자리는 설정·매핑의 bunch_ok(장치 목록)로 뺀다.
    JAM_SEC = 20.0                                           # 1배속 기준 실제 초 — PLC 시간 배율(plc_time_scale)만큼 짧게 본다(빨리 돌면 물건도 빨리 지나가야 한다)
    JAM_RESTART_SEC = 90.0                                   # 고치는 도구 없이 걸림이 이만큼 그대로면 화면에 '앱 AI를 시켜 고치고 다시 시작'을 알린다(restart_by_app)
    BUNCH_SEC = 10.0                                         # 뭉침 — 1배속 기준 실제 초(배율만큼 짧게)
    BUNCH_RESET_SEC = 30.0                                   # 걸림·뭉침이 이만큼 그대로면 앱이 자동 리셋(설정 bunch_reset_sec)
    BUNCH_JOIN = 0.9                                         # 두 벨트의 끝과 입구가 이만큼 안이면 '바로 이어진' 벨트
    BUNCH_END = 1.3                                          # 끝·입구 센서 = 벨트 끝에서 이만큼 안
    JAM_SENSOR = re.compile(r"Photoelectric|Capacitive|Inductive|LightArray", re.I)

    def _time_scale(self) -> float:
        try:
            return max(1.0, float((self._rt.mapping.get("plc_time_scale") if self._rt else 1) or 1))
        except (TypeError, ValueError):
            return 1.0

    def _jam_sec(self) -> float:
        return max(8.0, self.JAM_SEC / self._time_scale())

    def _bunch_sec(self) -> float:
        try:
            b = float(self._settings.get().get("bunch_sec", self.BUNCH_SEC) or self.BUNCH_SEC)
        except (TypeError, ValueError):
            b = self.BUNCH_SEC
        return max(4.0, b / self._time_scale())

    def _bunch_reset_sec(self) -> float:
        try:
            return max(5.0, float(self._settings.get().get("bunch_reset_sec", self.BUNCH_RESET_SEC) or self.BUNCH_RESET_SEC))
        except (TypeError, ValueError):
            return self.BUNCH_RESET_SEC

    def _bunch_ok(self) -> set:
        """뭉침으로 안 보는 장치(일부러 버퍼로 쓰는 자리) — 설정 bunch_ok + 매핑 bunch_ok"""
        out = set()
        for src in (self._settings.get().get("bunch_ok"), (self._rt.mapping.get("bunch_ok") if self._rt else None)):
            if isinstance(src, str):
                src = re.split(r"[\s,]+", src)
            for d in src or []:
                if str(d).strip():
                    out.add(str(d).strip().upper())
        return out

    def _jam_map(self) -> list:
        """[{carrier(설비 번호), cname, drives[Y…], sensors[{dev, name, inv, x, z}], geo{x, z, fx, fz, len, tt}}] — 부품을 보는 2진 센서와 그 센서가 놓인 컨베이어·턴테이블의 구동 출력(장면·매핑이 그대로면 기억)"""
        import flowrules
        try:
            ctx = self._part_ctx()
        except Exception:  # noqa: BLE001
            ctx = None
        lay = (ctx or {}).get("layout") if isinstance(ctx, dict) else None
        if not lay:
            return []
        c = self.__dict__.get("_jam_map_cache")
        if c and c[0] is lay:
            return c[1]
        P = lay.get("parts") or []
        by = {}
        for sp in P:
            pf = str(sp.get("prefab") or "")
            if not self.JAM_SENSOR.search(pf):
                continue
            xs = [t for t in sp.get("tags") or [] if t.get("table") == "inputs" and str(t.get("device") or "").startswith("X")]
            if not xs:
                continue
            try:
                ci = flowrules._carrier_of_sensor(lay, sp)
            except Exception:  # noqa: BLE001
                ci = None
            if ci is None:
                continue
            q = next((p for p in P if p.get("i") == ci), None)
            if q is None:
                continue
            ent = by.get(ci)
            if ent is None:
                drives = [t["device"] for t in q.get("tags") or [] if t.get("table") == "outputs" and str(t.get("device") or "").startswith("Y")
                          and not re.search(r"turn|limit|rotat", (t.get("role") or "") + " " + str(t.get("name") or ""), re.I)]
                nm = str((q.get("tags") or [{}])[0].get("name") or "").split("|")[0].strip() or str(q.get("group") or q.get("prefab") or f"설비 {ci}")
                try:
                    tt = bool(flowrules._is_tt(q))
                except Exception:  # noqa: BLE001
                    tt = False
                geo = {"x": float(q.get("x") or 0), "z": float(q.get("z") or 0), "fx": float(q.get("fx") or 0), "fz": float(q.get("fz") or 0),
                       "len": float(q.get("len") or 0), "tt": tt}
                ent = by[ci] = {"carrier": ci, "cname": nm, "drives": drives, "sensors": [], "geo": geo}   # 구동이 없는 설비도 둔다(뭉침은 구동과 상관없다)
            inv = bool(re.search(r"Retroreflective", pf, re.I))           # 반사형은 물건이 빛을 가리면 꺼진다(평소 켜짐)
            for t in xs[:1] if not re.search(r"LightArray", pf, re.I) else xs:
                ent["sensors"].append({"dev": t["device"], "name": str(t.get("name") or ""), "inv": inv,
                                       "x": float(sp.get("x") or 0), "z": float(sp.get("z") or 0)})
        out = list(by.values())
        try:
            mach = flowrules.machines(lay)
        except Exception:  # noqa: BLE001
            mach = []
        self.__dict__["_jam_map_cache"] = (lay, out)
        self.__dict__["_jam_mach_cache"] = (lay, mach)
        return out

    def _jam_machines(self) -> list:
        c = self.__dict__.get("_jam_mach_cache")
        return c[1] if c else []

    @staticmethod
    def _belt_ends(g: dict):
        """(입구 끝, 나가는 끝) 점 — 턴테이블·길이 없는 것은 가운데 하나"""
        h = (g.get("len") or 0) / 2
        if g.get("tt") or h <= 0:
            p = (g["x"], g["z"])
            return p, p
        return (g["x"] - g["fx"] * h, g["z"] - g["fz"] * h), (g["x"] + g["fx"] * h, g["z"] + g["fz"] * h)

    def _jam_check(self, now: float | None = None) -> list:
        """걸림·쌓임·뭉침 [{kind jam|pile|bunch, where(뭉침: belt|join|machine), carrier, cname, sensors[장치], names, drives, secs, since}] — 래더 그대로 · 설계 프로젝트 모두(배치가 있으면)"""
        seen = self.__dict__.setdefault("_jam_seen", {})
        if not self._loaded or not self._rt or not self._rt.running or self._in_reset_grace():
            seen.clear()
            return []
        now = time.time() if now is None else now
        plc = self._rt.plc
        ev = list(getattr(getattr(self, "_rec", None), "events", None) or [])[-1500:]
        lastev = {}
        for t, d, _v in ev:
            lastev[d] = t

        def held(key, state, devs):
            """state가 지금까지 그대로인 때부터 지난 초(state가 거짓이면 0) — 기록(_rec)에 그 사이 변화가 있으면 그때부터"""
            old = seen.get(key)
            if not old or old[0] != state:
                seen[key] = (state, now)
                return 0.0
            since = max([old[1]] + [lastev[d] for d in devs if d in lastev and lastev[d] > old[1]])
            return (now - since) if state else 0.0

        lim, out = self._jam_sec(), []
        blim, ok_devs = self._bunch_sec(), self._bunch_ok()
        ents = self._jam_map()
        occ_at = {}                                            # 장치 → (그대로 '있음'인 초, 센서, 벨트)
        reported = set()
        for ent in ents:
            busy = []
            for s in ent["sensors"]:
                try:
                    v = bool(plc.read(s["dev"]))
                except Exception:  # noqa: BLE001
                    continue
                occ = (not v) if s["inv"] else v
                ssec = held("sen:" + s["dev"], occ, [s["dev"]])
                if occ:
                    occ_at[s["dev"]] = (ssec, s, ent)
                if occ and ssec >= lim:
                    busy.append((s, ssec))
            if not ent["drives"]:
                continue
            try:
                dv = [bool(plc.read(d)) for d in ent["drives"]]
            except Exception:  # noqa: BLE001
                continue
            run = any(dv) and not (len(dv) >= 2 and all(dv))             # 정·역이 같이 켜지면 벨트는 선다
            dsec = held("drv:" + str(ent["carrier"]), run, ent["drives"])
            if not busy or dsec < lim:
                continue
            secs = min(dsec, min(x[1] for x in busy))
            reported.add(ent["carrier"])
            out.append({"kind": "pile" if len(busy) >= 2 else "jam", "carrier": ent["carrier"], "cname": ent["cname"],
                        "sensors": [s["dev"] for s, _ in busy], "names": [s["name"].split("|")[-1].strip() for s, _ in busy],
                        "drives": ent["drives"], "secs": int(secs), "since": now - secs})

        def nm(s):
            return s["name"].split("|")[-1].strip()

        def add_bunch(where, cars, items, why):
            secs = min(x[0] for x in items)
            out.append({"kind": "bunch", "where": where, "carrier": cars[0]["carrier"], "cname": " → ".join(dict.fromkeys(c["cname"] for c in cars)),
                        "sensors": [x[1]["dev"] for x in items], "names": [nm(x[1]) for x in items],
                        "drives": [d for c in cars for d in c["drives"]], "secs": int(secs), "since": now - secs, "why": why})
            for c in cars:
                reported.add(c["carrier"])

        held_b = {d: x for d, x in occ_at.items() if x[0] >= blim and d.upper() not in ok_devs}
        # ① 한 벨트 위에 둘 넘게
        for ent in ents:
            if ent["carrier"] in reported:
                continue
            its = [held_b[s["dev"]] for s in ent["sensors"] if s["dev"] in held_b]
            if len(its) >= 2:
                add_bunch("belt", [ent], its, "한 벨트에 물건이 둘 넘게 붙어 서 있다")

        def near(s, p):
            return math.hypot(s["x"] - p[0], s["z"] - p[1]) <= self.BUNCH_END

        # ② 바로 이어진 두 벨트의 끝 · 입구에 함께
        for A in ents:
            if A["carrier"] in reported:
                continue
            _ain, aout = self._belt_ends(A["geo"])
            for B in ents:
                if B is A or B["carrier"] in reported or A["carrier"] in reported:
                    continue
                bin_, _bout = self._belt_ends(B["geo"])
                if math.hypot(aout[0] - bin_[0], aout[1] - bin_[1]) > self.BUNCH_JOIN + (0.6 if B["geo"].get("tt") or A["geo"].get("tt") else 0):
                    continue
                sa = [held_b[s["dev"]] for s in A["sensors"] if s["dev"] in held_b and near(s, aout)]
                sb = [held_b[s["dev"]] for s in B["sensors"] if s["dev"] in held_b and (B["geo"].get("tt") or near(s, bin_))]
                if sa and sb:
                    add_bunch("join", [A, B], [sa[0], sb[0]], "이어진 벨트의 끝과 입구에 물건이 붙어 서 있다")
        # ③ 가공기가 바쁜 동안 입구와 그 앞 벨트에 함께
        car_of = {s["dev"]: e for e in ents for s in e["sensors"]}
        for m in self._jam_machines():
            ent_c = (m.get("entry") or {})
            edev = ent_c.get("dev")
            if not edev or not m.get("busy"):
                continue
            try:
                bv = bool(plc.read(m["busy"]))
                ev_ = bool(plc.read(edev))
            except Exception:  # noqa: BLE001
                continue
            bsec = held("busy:" + m["busy"], bv, [m["busy"]])
            eocc = ev_ if ent_c.get("type", "on") == "on" else not ev_
            esec = held("ent:" + edev, eocc, [edev])
            if not (bv and eocc) or min(bsec, esec) < blim or edev.upper() in ok_devs:
                continue
            E = car_of.get(edev)
            if E is None:
                continue
            feeders = [E]
            ein, _eo = self._belt_ends(E["geo"])
            for B in ents:
                if B is E:
                    continue
                _bi, bo = self._belt_ends(B["geo"])
                if math.hypot(bo[0] - ein[0], bo[1] - ein[1]) <= self.BUNCH_JOIN + 0.6:
                    feeders.append(B)
            prev = [held_b[s["dev"]] for f in feeders for s in f["sensors"] if s["dev"] in held_b and s["dev"] != edev]
            if prev:
                ent_item = (min(bsec, esec), {"dev": edev, "name": str(m.get("name") or "") + " | 입구"}, E)
                add_bunch("machine", feeders[:2], [ent_item, prev[0]], f"가공기 '{m.get('name')}'가 바쁜 동안 다음 원료가 입구 앞에 와 붙었다(투입이 너무 이르다)")
        out.sort(key=lambda j: ({"pile": 0, "jam": 1, "bunch": 2}.get(j["kind"], 3), -j["secs"]))
        return out

    def _meaningless(self, now: float | None = None, state: dict | None = None) -> dict | None:
        """시험이 의미 없어졌나 — {reason stall|jam|missed, key, text, devs, restart_by_app} 또는 None (2초 기억)"""
        now = time.time() if now is None else now
        c = self.__dict__.get("_mless_cache")
        if c and state is None and now - c[0] < 2.0:
            return c[1]
        res = None
        try:
            jams = self._jam_check(now)
        except Exception:  # noqa: BLE001
            jams = []
        if jams and jams[0]["kind"] == "bunch":
            j = jams[0]
            sens = ", ".join(f"{d}({n})" if n else d for d, n in zip(j["sensors"], j["names"]))
            more = f" 외 {len(jams) - 1}곳" if len(jams) > 1 else ""
            fix_at = getattr(self, "_fix_at", 0) or 0
            res = {"reason": "bunch", "key": "bunch:" + str(j["cname"]) + ":" + ",".join(sorted(j["sensors"])),
                   "text": f"뭉침 — {j['cname']}: {j.get('why') or '물건이 붙어 서 있다'} — 센서 {sens}가 {j['secs']}초째 함께 '있음'{more}",
                   "devs": j["sensors"] + j["drives"], "where": j.get("where"),
                   "restart_by_app": j["secs"] >= self._bunch_reset_sec() and fix_at < j["since"]}
        elif jams:
            j = jams[0]
            sens = ", ".join(f"{d}({n})" if n else d for d, n in zip(j["sensors"], j["names"]))
            what = "여러 물건이 밀려 쌓였다" if j["kind"] == "pile" else "물건이 걸려 안 나간다"
            more = f" 외 {len(jams) - 1}곳" if len(jams) > 1 else ""
            fix_at = getattr(self, "_fix_at", 0) or 0
            res = {"reason": "jam", "key": "jam:" + str(j["cname"]) + ":" + ",".join(sorted(j["sensors"])),
                   "text": f"{j['cname']} 컨베이어에 {what} — 구동({', '.join(j['drives'])})이 켜진 채 센서 {sens}가 {j['secs']}초째 그대로{more}",
                   "devs": j["sensors"] + j["drives"],
                   "restart_by_app": j["secs"] >= self.JAM_RESTART_SEC and fix_at < j["since"]}
        if res is None:
            try:
                st = self._ladder_stalls(now)
            except Exception:  # noqa: BLE001
                st = []
            if st:
                where = ", ".join(f"{x['dev']}{('(' + x['name'] + ')') if x['name'] else ''} = {x['value']}단계 {x['secs']}초" for x in st[:5])
                res = {"reason": "stall", "key": "stall:" + ",".join(f"{x['dev']}={x['value']}" for x in st[:5]),
                       "text": "공정이 섰다 — 래더의 단계 레지스터가 한참 그대로: " + where, "devs": [x["dev"] for x in st[:5]], "restart_by_app": False}
        if res is None and self._loaded and self._rt and self._rt.running and not self._in_reset_grace():
            try:                                              # 설계 프로젝트: 센서를 기다리며 한참 선 줄 · 사라진 아이템
                if not self._ladder_only():
                    qs = state if state is not None else self.qa_state()
                    if isinstance(qs, dict) and qs.get("ok"):
                        ls = [l for l in qs.get("lines") or [] if 1 <= (l.get("k") or 0) <= (l.get("n") or 0)
                              and (l.get("wait") or {}).get("type") not in (None, "time", "cmp") and (l.get("secs") or 0) >= 60]
                        if ls:
                            where = ", ".join(f"'{l.get('name')}' {l.get('k')}/{l.get('n')}단계 {(l.get('wait') or {}).get('dev') or ''} {int(l.get('secs') or 0)}초" for l in ls[:4])
                            res = {"reason": "stall", "key": "stall:" + ",".join(f"{l.get('name')}={l.get('k')}" for l in ls[:4]),
                                   "text": "공정이 섰다 — 센서를 기다리며 선 줄: " + where,
                                   "devs": [str((l.get("wait") or {}).get("dev") or "") for l in ls[:4] if (l.get("wait") or {}).get("dev")], "restart_by_app": False}
            except Exception:  # noqa: BLE001
                pass
        if res is None and not self._in_reset_grace():
            blk = getattr(self, "_blocked", None)
            if blk and now - blk.get("at", 0) <= 900:
                w = str(blk.get("what") or "")
                res = {"reason": "missed", "key": "missed:" + w[:80], "text": "기다리던 사건이 안 일어났다 — " + w[:160], "devs": [], "restart_by_app": False}
        if state is None:
            self.__dict__["_mless_cache"] = (now, res)
        return res

    RESET_GRACE_SEC = 20.0                                   # 확인된 리셋 뒤 이만큼은 멈춤·걸림 판정을 하지 않는다

    def _meaningless_reset(self, ok: bool = True):
        """공장을 다시 시작했다 — 걸림·단계 기록을 처음부터. ok(확인된 리셋)면 막힘 표시도 풀고 RESET_GRACE_SEC 동안 멈춤 판정을 쉰다
        (2026-12-01: 리셋 전후 단계 값이 같으면(D100 = 10 → 10) 리셋 직후인데도 '90초 넘게 서 있음'으로 보고 gxw_watch expect를 막았다)"""
        self.__dict__["_lsteps_seen"] = {}
        self.__dict__["_jam_seen"] = {}
        self.__dict__["_mless_cache"] = None
        if ok:
            self.__dict__["_ar_seen"] = {}
            self._blocked = None
            self._ar_hold_note = ""
            self._reset_grace_until = time.time() + self.RESET_GRACE_SEC

    def _in_reset_grace(self) -> bool:
        return time.time() < getattr(self, "_reset_grace_until", 0)

    # ---------- 화면으로 판단(visjudge) — 시간·센서 신호는 '볼 까닭'일 뿐, 고장인지는 Factory IO 화면을 AI가 보고 정한다 ----------
    # (사용자 2026-12-06: "시간을 기준으로 하지 말고 … 컨베이어가 막히거나 pallet이 엎어지거나 item들이 삐뚤어져서 길을 막거나 … 시각적인 정보를 기준으로 공장 재가동을 판단")
    VIS_TTL = 180.0                                          # 같은 의심에 대한 판단을 이만큼 기억(정상 대기로 본 것은 그동안 다시 묻지 않는다)

    def _vis_for(self, key: str, reason: str):
        """그 의심(key)에 대한 화면 판단 → dict | None(아직 — 뒤에서 묻는 중). AI 연결이 없거나 화면을 못 찍으면 restart False."""
        import visjudge
        if not key:
            return None
        cache = self.__dict__.setdefault("_vis_cache", {})
        c = cache.get(key)
        now = time.time()
        if c and c.get("done") and now - c["at"] < self.VIS_TTL:
            return c["v"]
        if c and not c.get("done") and now - c["at"] < 300:
            return None
        cache[key] = {"at": now, "done": False}
        if os.environ.get("PYTEST_CURRENT_TEST") and not getattr(self, "_vis_test", None):
            cache[key] = {"at": now, "done": True, "v": {"restart": False, "problems": [], "summary": "시험 중 — 화면 판단 안 함"}}
            return cache[key]["v"]

        def run():
            v = None
            try:
                if getattr(self, "_vis_test", None):
                    v = self._vis_test(key, reason)
                else:
                    shots = self._fio_shot()
                    time.sleep(1.2)
                    shots += self._fio_shot()
                    v = visjudge.judge(self._llm(), shots, reason)
                    v["images"] = shots
            except Exception as e:  # noqa: BLE001
                v = {"restart": False, "problems": [], "summary": f"화면 판단 실패: {e}"[:200]}
            cache[key] = {"at": time.time(), "done": True, "v": v}
            self._vis_last = {"at": time.time(), "key": key, "reason": reason[:200], "restart": bool(v.get("restart")),
                              "summary": v.get("summary") or "", "problems": v.get("problems") or []}
        if getattr(self, "_vis_test", None):
            run()
            return cache[key]["v"]
        threading.Thread(target=run, daemon=True).start()
        return None

    def _vis_images(self, v) -> list:
        """화면 판단에 쓴 그림을 team_send의 images 모양(data URL)으로"""
        import base64
        out = []
        for b, mime in (v.get("images") or [])[-2:]:
            try:
                out.append(f"data:{mime};base64," + base64.b64encode(b).decode("ascii"))
            except Exception:  # noqa: BLE001
                pass
        return out

    def _ladder_guide(self, a, name: str, now: float, state: dict | None = None) -> str:
        """시험이 의미 없어졌으면(걸림·쌓임 · 단계가 섬 · 사건이 안 옴) 같은 막힘은 1분에 한 번 '고치고 다시 시작'을 일러 주고 시험 도구를 막는다"""
        if name in ("gxw_start", "gxw_fio_button", "gxw_fio_refresh"):
            self._meaningless_reset(ok=False)                 # 성공한 리셋이면 그 도구가 이미 ok=True로 비웠다(유예 시간 그대로)
            return ""
        try:
            m = self._meaningless(now, state)
        except Exception:  # noqa: BLE001
            return ""
        if not m or m["reason"] == "missed":                 # 사건이 안 온 것은 gxw_watch의 답(missed)이 이미 말했다
            return ""
        v = self._vis_for(m["key"], m["text"])                # 신호는 의심일 뿐 — 화면에서 고장의 모습이 보일 때만 막고 일러 준다
        if not v or not v.get("restart"):
            return ""
        h = self.__dict__.setdefault("_mless_hint", {})
        if now - h.get(m["key"], 0.0) < 60:
            return ""
        h[m["key"]] = now
        self._lsteps_hint = now
        self._blocked = {"at": now, "what": m["text"][:160], "reason": m["reason"]}
        try:
            a._add("info", {"stall": "앱의 안내: 공정이 섰습니다", "bunch": "앱의 안내: 컨베이어·가공기 앞에 물건이 뭉쳤습니다"}.get(m["reason"], "앱의 안내: 컨베이어에 물건이 걸렸습니다")
                   + f"({m['text']}) — 원인을 고치고 공장을 다시 시작하라고 AI에게 알렸습니다")
        except Exception:  # noqa: BLE001
            pass
        reg = (" 그 단계가 무엇을 기다리는지 그 레지스터로 회로를 찾아(gxw_program {find: 'D…'})" if m["reason"] == "stall" and self._ladder_only()
               else " 그 컨베이어·센서를 움직이는 회로·단계를 찾아(래더 그대로면 gxw_program {find: '그 장치'} · 설계면 gxw_design_get · gxw_units)")
        if m["reason"] == "bunch":
            reg += (" — 뭉침이다: 투입 간격(Emitter 간격 · gxw_pace)과 '앞 벨트(가공기 입구)가 비어야 보낸다'(한 벨트에 하나 · 가공기가 바쁘면 입구 앞에서 세움) 조건을 고칠 것."
                    " 일부러 버퍼로 쓰는 자리면 설정 bunch_ok에 그 센서를 넣는다.")
        seen_txt = "; ".join(f"{p['where']}: {p['what']}" for p in (v.get("problems") or [])[:4])
        return (f"\n\n[앱의 안내 — 화면에서 고장이 보임] {v.get('summary') or ''} ({seen_txt}) · 신호: {m['text']}. 이 공장에서는 더 시험해도 뜻이 없다(막힌 물건 뒤로는 무엇을 해도 같다). "
                "→ 더 지켜보지 말고: ① 그 자리를 한 번만 본다(gxw_screenshot · gxw_read_devices)" + reg + " 원인 하나를 정해 고친다"
                "(gxw_ladder_edit · gxw_design_apply · 장면 도구) — 고치면 앱이 그 자리에서 공장을 다시 시작한다(답에 붙음) "
                "② 고칠 것이 없으면(떨어진·엎어진 물건만 치우면 되면) **gxw_fio_button {button: reset}** 또는 gxw_start로 재가동 "
                "③ 다시 시작한 뒤 gxw_watch {expect: [...]}로 그 구간의 사건이 차례로 일어나는지 확인한다. 그 전까지 앱은 지켜보기·시험 도구를 받지 않는다.")

    def ladder_stall_poll(self):
        """화면이 몇 초마다 — 선 구역 · 걸린 컨베이어 · 시험이 의미 없어졌나(앱 AI가 쉬고 있으면 화면이 이것으로 AI를 깨워 고치고 다시 시작하게 한다)"""
        try:
            st = self._ladder_stalls()
        except Exception:  # noqa: BLE001
            st = []
        try:
            jams = self._jam_check()
        except Exception:  # noqa: BLE001
            jams = []
        try:
            m = self._meaningless()
        except Exception:  # noqa: BLE001
            m = None
        return {"ok": True, "ladder_only": bool(self._loaded and self._ladder_only()), "stalls": st, "auto_reset": getattr(self, "_ar_last", None),
                "jams": [{k: v for k, v in j.items() if k != "since"} for j in jams], "meaningless": m}

    def auto_restart_after_fix(self) -> dict:
        """막힌 공장에서 고치는 도구가 성공한 직후 — gxw_start와 같은 길로 다시 시작(장면 되돌리기 + 저장된 시작 신호). mcp_server.call이 부른다."""
        r = self._mcp.control.gxw_start({})
        self._meaningless_reset(ok=not (isinstance(r, dict) and r.get("scene_not_reset")))
        return r if isinstance(r, dict) else {"result": r}

    # ---------- 확인되는 리셋 (2026-12-01) ----------
    # Reset(↺) 단추를 누르고 '실행 단추가 그대로 초록'이면 되돌렸다고 했던 것이 거짓말이 됐다(라이브: 답은 'Reset을 눌렀다', 화면은 Time elapsed 678초 그대로 · 벨트에 물건 그대로).
    # 누르기 전 두 장(그사이 움직임 = 보통의 변화) · 누른 뒤 한 장을 찍어, 누른 뒤의 변화가 보통보다 뚜렷이 크면(물건이 사라지고 설비가 제자리로) 리셋된 것으로 본다.
    # 확인이 안 되면 한 번 더 → 정지(■) → 실행(▶)(실행 단추가 꺼졌다 켜지는 것을 보므로 확인된다) → 그래도 안 되면 장면을 다시 연다(fiorefresh).
    RESET_MIN_DIFF = 5.0                                     # 0~255 회색의 평균 차 — 이보다 작은 변화는 리셋으로 보지 않는다

    def _fio_frame(self, pid=None):
        """비교용 작은 회색 그림(96×54, 위 도구 막대 8%는 뺌) → list | None. 시험 중에는 찍지 않는다(시험이 이것을 바꿔 끼운다)"""
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return None
        try:
            import io as _io
            from PIL import Image
            from gxw_ladder import fioview
            g = fioview.grab(480, pid, quality=80)
            im = Image.open(_io.BytesIO(g["data"])).convert("L")
            w, h = im.size
            return list(im.crop((0, int(h * 0.08), w, h)).resize((96, 54)).getdata())
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _frame_diff(a, b):
        if not a or not b or len(a) != len(b):
            return None
        return sum(abs(x - y) for x, y in zip(a, b)) / len(a)

    def _reset_seen(self, f0, f1, f2, dt: float) -> tuple:
        """누르기 전 두 장(0.4초 간격) · 누른 뒤 한 장 → (리셋이 보였나, 근거 글)"""
        noise, jump = self._frame_diff(f0, f1), self._frame_diff(f1, f2)
        if noise is None or jump is None:
            return False, "화면을 찍지 못해 리셋됐는지 확인하지 못했다"
        need = max(self.RESET_MIN_DIFF, 2.0 * noise * max(1.0, dt / 0.4) + 2.0)
        ok = jump >= need
        return ok, f"화면 변화 {jump:.1f}(보통 {noise:.1f}/0.4초 · 리셋으로 볼 기준 {need:.1f}) — " + ("처음 상태로 바뀐 것이 보였다" if ok else "리셋된 흔적이 없다")

    def _fio_reset_by_refresh(self) -> dict:
        """마지막 수단 — Factory IO를 닫고 장면을 다시 연다(새로 고침이 끝날 때까지 기다림, 많아야 5분 반)"""
        if os.environ.get("PYTEST_CURRENT_TEST") and not getattr(self, "_reset_refresh_test", False):
            return {"ok": False, "why": "시험 중 — 장면 다시 열기는 하지 않는다"}
        try:
            r = self.fio_refresh_start({"reopen": True})
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "why": f"장면 다시 열기 실패 ({type(e).__name__}: {e})"}
        if not r.get("ok"):
            return {"ok": False, "why": "장면 다시 열기를 시작하지 못했다: " + str(r.get("error") or r.get("scene_ask") and "장면 파일을 고쳐도 되는지 사용자에게 물어야 한다" or "")}
        end = time.time() + 330
        while time.time() < end:
            v = (self.fio_refresh_poll() or {}).get("refresh") or {}
            if v.get("state") != "running":
                return {"ok": v.get("state") == "done", "why": "" if v.get("state") == "done" else "장면 다시 열기: " + str(v.get("summary") or v.get("state"))}
            time.sleep(1.0)
        return {"ok": False, "why": "장면 다시 열기가 5분 안에 끝나지 않았다"}

    def _fio_scene_reset(self, pid=None, button: str = "reset", refresh: bool = True, force: bool = False) -> dict:
        """Factory IO 장면을 **확인된** 처음 상태로 → {ok, by reset|stop-run|refresh, why, tries[…]}.
        button reset = Reset(↺) 한 번(화면으로 확인) / stop_run = ■ → ▶ 한 번 → 확인이 안 되면 그때만 장면 다시 열기 한 번.
        45초 안에 확인된 리셋이 있었으면 누르지 않고 skipped — force면(AI가 일부러 다른 단추를 고름) 그 쿨다운을 건너뛴다."""
        from gxw_ladder import fioview
        shot = str(DATA / "fio_toolbar.png")

        def press(kind):
            f = fioview.sim_reset if kind == "reset" else fioview.run_toggle_reset
            r = f(pid, shot=shot)
            if not r.get("ok") and not r.get("stopped") and getattr(self, "_embed", None) is not None:
                # 앱의 화면 자리에 붙여 줄여 놓은 Factory IO 창에는 실행·정지 단추가 안 보인다 → 잠깐 떼어 누른다(다시 붙이기는 화면이 스스로)
                self._embed_hold = time.time() + 12
                with self._embed.lock:
                    rect = self._embed.rect
                try:
                    self.fio_embed_off()
                    time.sleep(1.5)
                    r = f(pid, shot=shot)
                finally:
                    self._embed_hold = 0
                    # 다시 붙이기를 화면에 맡기면 안 된다 — embed.js는 화면 칸 네모가 바뀔 때만 fio_embed를 다시 불러,
                    # 파이썬 쪽에서 뗀 뒤로는 영영 안 붙었다(2026-12-01, 사용자: "factory io 화면 또 안 붙었다"). 뗀 쪽이 같은 자리로 다시 붙인다.
                    try:
                        self.fio_embed(rect)
                    except Exception:  # noqa: BLE001
                        pass
            return r
        tries = []
        # 리셋은 한 번만(2026-12-01, 사용자: "reset해야 하면 한 번만 해라 뭔 3-4번을 연달아서 하냐") — 예전엔 Reset ↺ 두 번 → ■▶ → 장면 다시 열기를
        # 잇달아 눌러 공장이 서너 번 처음으로 돌아갔다. 이제 단추 한 번 → 확인이 안 되면 그때만 장면 다시 열기 한 번.
        # 다른 길(앱의 자동 리셋 · AI의 gxw_start · gxw_fio_button)이 방금(45초 안) 확인된 리셋을 했으면 또 누르지 않는다.
        lr = getattr(self, "_last_scene_reset", None)
        if not force and lr and lr.get("ok") and time.time() - lr.get("at", 0) < 45:
            return {"ok": True, "by": lr.get("by"), "why": f"{int(time.time() - lr['at'])}초 전에 이미 처음으로 돌렸다 — 다시 누르지 않음", "tries": [], "skipped": True}
        # Reset(↺)은 눌렸는지를 화면 변화로만 어림할 수 있다 — 넓게 본 화면에서는 리셋돼도 변화 0.4(기준 5)라 "안 됐다"고 해 PLC를 안 비웠다(2026-12-07).
        # ■ → ▶는 같은 일(장면 처음 상태)이고 단추 색으로 확실히 확인된다 → 늘 이것 한 번.
        order = ["stop-run"]
        for kind in order:
            if kind == "reset":
                f0 = self._fio_frame(pid)
                time.sleep(0.4)
                f1 = self._fio_frame(pid)
                t1 = time.time()
                r = press("reset")
                if not r.get("ok"):
                    tries.append({"button": "reset", "pressed": False, "why": r.get("why") or "누르지 못했다"})
                    if r.get("stopped"):                      # 누르다 멈춰 버렸다 — 다음은 ■ → ▶가 아니라 ▶가 필요하다(stop-run이 못 하면 다시 열기)
                        continue
                    continue
                if r.get("fresh"):                            # 멈춰 있던 장면(= 처음 상태)을 실행시켰다 — 화면 변화로 볼 것이 없다
                    tries.append({"button": "run", "pressed": True, "verified": True, "why": "멈춰 있던 Factory IO를 실행(▶)했다 — 장면은 처음 상태"})
                    self._last_scene_reset = {"ok": True, "by": "run", "at": time.time()}
                    return {"ok": True, "by": "run", "why": tries[-1]["why"], "tries": tries}
                time.sleep(0.6)
                f2 = self._fio_frame(pid)
                ok, why = self._reset_seen(f0, f1, f2, time.time() - t1)
                tries.append({"button": "reset", "pressed": True, "verified": ok, "why": why})
                if ok:
                    self._last_scene_reset = {"ok": True, "by": "reset", "at": time.time()}
                    return {"ok": True, "by": "reset", "why": why, "tries": tries}
            else:
                r = press("stop-run")
                tries.append({"button": "stop-run", "ok": bool(r.get("ok")), "why": r.get("why") or ("정지 → 실행이 확인됐다" if r.get("ok") else "")})
                if r.get("ok"):
                    self._last_scene_reset = {"ok": True, "by": "stop-run", "at": time.time()}
                    return {"ok": True, "by": "stop-run", "why": "정지(■) → 실행(▶)을 눌러 실행 단추가 꺼졌다 켜지는 것을 확인했다", "tries": tries}
        if refresh:
            rr = self._fio_reset_by_refresh()
            tries.append({"button": "refresh", "ok": bool(rr.get("ok")), "why": rr.get("why") or "장면을 다시 열었다"})
            if rr.get("ok"):
                self._last_scene_reset = {"ok": True, "by": "refresh", "at": time.time()}
                return {"ok": True, "by": "refresh", "why": "Factory IO를 닫고 장면을 다시 열었다", "tries": tries}
        whys = [t["why"] for t in tries if t.get("why")]
        return {"ok": False, "why": " → ".join(whys[-3:]) or "Factory IO 장면을 되돌리지 못했다", "tries": tries}

    # ---------- 공장 판정 · 앱의 자동 리셋 ----------
    BAD_VERDICTS = ("jammed", "bunch", "stalled", "floor", "not_reset")
    AUTO_RESET_MAX = 3                                       # 같은 막힘에 잇달아 하는 자동 리셋 — 그 뒤엔 알리기만(고치지 않고 리셋만 되풀이하지 않게)

    def assess(self, look: bool = True, now: float | None = None) -> dict:
        """지금 공장이 시험할 만한가 → {verdict ok|jammed|bunch|stalled|floor|not_reset|unknown, why, evidence{…}, next, key}"""
        now = time.time() if now is None else now
        ev = {}
        if not self._loaded or not self._rt:
            return {"verdict": "unknown", "why": "프로젝트가 열려 있지 않다", "evidence": ev, "next": "프로젝트를 연다", "key": ""}
        lr = getattr(self, "_last_reset", None)
        if lr:
            ev["last_reset"] = {"secs_ago": int(now - lr.get("at", now)), "ok": bool(lr.get("ok")), "by": lr.get("by") or "", "why": str(lr.get("why") or "")[:160]}
        if not self._rt.running:
            return {"verdict": "unknown", "why": "PLC가 STOP이다 — 공장이 돌지 않는다", "evidence": ev, "next": "gxw_start로 처음부터", "key": ""}
        try:
            jams = self._jam_check(now)
        except Exception:  # noqa: BLE001
            jams = []
        if jams:
            ev["jams"] = [{k: v for k, v in j.items() if k != "since"} for j in jams[:4]]
        try:
            st = self._ladder_stalls(now) if self._ladder_only() else []
        except Exception:  # noqa: BLE001
            st = []
        if st:
            ev["stalls"] = st[:5]
        try:
            m = self._meaningless(now)
        except Exception:  # noqa: BLE001
            m = None
        blk = getattr(self, "_blocked", None)
        if blk and now - blk.get("at", 0) <= 900:
            ev["blocked"] = {"what": blk.get("what"), "secs": int(now - blk.get("at", now))}
        if look:
            f0 = self._fio_frame()
            if f0 is not None:
                time.sleep(1.5)
                d = self._frame_diff(f0, self._fio_frame())
                if d is not None:
                    ev["screen"] = {"motion": round(d, 2), "moving": d >= 1.0}
        nxt = "고칠 것을 고친 뒤(또는 떨어진 물건만이면 바로) gxw_assess {act: true} 또는 gxw_start로 확인된 리셋 → gxw_watch {expect}로 그 구간 확인"
        if lr and not lr.get("ok") and now - lr.get("at", 0) < 900:
            return {"verdict": "not_reset", "why": "마지막 다시 시작에서 Factory IO 장면이 처음으로 돌아가지 않았다 — " + str(lr.get("why") or "")[:120],
                    "evidence": ev, "next": "gxw_assess {act: true}(확인되는 리셋 — 안 되면 장면 다시 열기). 그것도 안 되면 사용자에게 ■ → ▶를 부탁", "key": "not_reset"}
        if m and m.get("reason") == "jam":
            return {"verdict": "jammed", "why": m["text"], "evidence": ev, "next": nxt, "key": m["key"], "restart_by_app": bool(m.get("restart_by_app"))}
        if m and m.get("reason") == "bunch":
            return {"verdict": "bunch", "why": m["text"], "evidence": ev, "key": m["key"], "restart_by_app": bool(m.get("restart_by_app")),
                    "next": "그 시험은 끝 — 곧바로 gxw_assess {act: true}(확인되는 리셋) 뒤 원인을 고칠 것: 투입 간격(Emitter 간격 · gxw_pace) · "
                            "'앞 벨트(가공기 입구)가 비어야 보냄'(한 벨트에 하나) 조건 → gxw_watch {expect}로 그 구간 확인"}
        if m and m.get("reason") == "stall":
            return {"verdict": "stalled", "why": m["text"], "evidence": ev, "next": nxt, "key": m["key"]}
        if m and m.get("reason") == "missed":
            return {"verdict": "stalled", "why": m["text"], "evidence": ev, "next": nxt, "key": m["key"]}
        sc = ev.get("screen")
        sig = self._signal_motion(now)
        ev["signals"] = sig
        # 화면 변화만으로 unknown을 내지 않는다(2026-12-01: 위에서 넓게 찍은 화면은 물건이 작아 잘 도는 공장도 변화 0.25로 나왔다) —
        # 신호(최근 X 입력 변화 · 단계 레지스터)가 움직이면 ok, 신호도 화면도 안 움직일 때만 unknown
        if sc and not sc["moving"] and not sig["moving"]:
            try:
                ys = [k for k, v in self._rt.plc.bits.items() if k.startswith("Y") and v]
            except Exception:  # noqa: BLE001
                ys = []
            if ys:
                return {"verdict": "unknown", "why": f"출력이 {len(ys)}개 켜져 있는데 화면에 움직임이 거의 없다(변화 {sc['motion']}) — Factory IO가 멈췄거나(일시정지·편집) 화면이 가려졌을 수 있다",
                        "evidence": ev, "next": "gxw_screenshot으로 한 번 볼 것", "key": ""}
        return {"verdict": "ok", "why": "걸림·쌓임·뭉침·선 단계가 없다" + (" · 화면도 움직인다" if sc and sc["moving"] else "")
                + (f" · 신호가 움직인다(최근 {sig['window']}초 X 변화 {sig['x_changes']}번" + (" · 단계 레지스터 움직임" if sig["steps_moving"] else "") + ")" if sig["moving"] else ""), "evidence": ev,
                "next": "시험해도 된다 — gxw_watch {expect}로", "key": ""}

    SIGNAL_WINDOW = 10.0

    def _signal_motion(self, now: float | None = None) -> dict:
        """최근 SIGNAL_WINDOW초 동안 X 입력이 바뀌었나 · 단계 레지스터가 바뀌었나 → {moving, x_changes, steps_moving, window}"""
        now = time.time() if now is None else now
        w = self.SIGNAL_WINDOW
        ev = list(getattr(getattr(self, "_rec", None), "events", None) or [])[-3000:]
        xs = sum(1 for t, d, _v in ev if str(d)[:1] == "X" and now - t <= w)
        steps = False
        try:
            regs = {d for d, _ in self._ladder_steps()} if self._ladder_only() else set()
        except Exception:  # noqa: BLE001
            regs = set()
        if regs:
            steps = any(now - t <= w for t, d, _v in ev if d in regs)      # 기록(_rec)은 D 레지스터의 바뀐 순간도 적는다
        return {"moving": xs > 0 or steps, "x_changes": xs, "steps_moving": steps, "window": int(w)}

    def restart_verified(self) -> dict:
        """확인되는 리셋으로 처음부터 + 저장된 시작 신호(gxw_start와 같은 길) → gxw_start의 답"""
        r = self._mcp.control.gxw_start({})
        self._meaningless_reset(ok=not (isinstance(r, dict) and r.get("scene_not_reset")))
        return r if isinstance(r, dict) else {"result": r}

    def _auto_reset_tick(self, now: float | None = None) -> dict:
        """앱이 몇 초마다 — 막힘·쌓임이 오래 그대로면 AI가 없어도 확인되는 리셋. 밖의 AI가 잡아 둔 동안(_outside_until)은 알리기만.
        → {action none|wait|held|limit|busy|reset, …}"""
        now = time.time() if now is None else now
        if not bool(self._settings.get().get("auto_reset", True)):
            return {"action": "none", "why": "설정 auto_reset 꺼짐"}
        if not self._loaded or not self._rt or not self._rt.running:
            return {"action": "none"}
        a = self.assess(look=False, now=now)
        seen = self.__dict__.setdefault("_ar_seen", {})
        if a["verdict"] not in ("jammed", "bunch", "stalled") or a.get("key", "").startswith("missed:"):
            seen.clear()
            self._ar_hold_note = ""
            return {"action": "none", "verdict": a["verdict"]}
        key = a["key"]
        t0 = seen.setdefault(key, now)
        # 걸림·뭉침은 BUNCH_RESET_SEC(기본 30초) 뒤 — 90초는 길었다(2026-12-01, 사용자: "material이 뭉쳐도 reset 안 하고 있다") · 선 단계는 JAM_RESTART_SEC / 3
        wait = self._bunch_reset_sec() if a["verdict"] in ("jammed", "bunch") else self.JAM_RESTART_SEC / 3
        if now - t0 < wait:
            return {"action": "wait", "key": key, "left": int(wait - (now - t0))}
        held = getattr(self, "_outside_until", 0) > now
        if held:
            # 잡아 둔 쪽이 기록만 하는 동안 막힌 공장이 몇 분씩 방치됐다(2026-12-01, 사용자가 또 화냄) — 막힘이 auto_reset_hold_sec(기본 90초) 넘게
            # 그대로이고 그동안 잡아 둔 쪽이 고치는 도구·리셋을 안 불렀으면 앱이 확인되는 리셋을 한다(같은 막힘 3번 한도는 그대로)
            try:
                hold_sec = float(self._settings.get().get("auto_reset_hold_sec", 90) or 90)
            except (TypeError, ValueError):
                hold_sec = 90.0
            touched = (getattr(self, "_fix_at", 0) or 0) > t0
            if now - t0 < max(wait, hold_sec) or touched:
                self._ar_hold_note = f"[앱의 안내 — 공장이 막혔다 → reset] {a['why'][:200]} — 밖에서 잡아 둔 중이라 앱이 아직 리셋하지 않았다. 고치고 gxw_assess {{act: true}} 또는 gxw_start로 확인된 리셋을 할 것" \
                    + ("." if touched else f"(고치거나 리셋하지 않고 {int(max(wait, hold_sec))}초 넘게 그대로면 앱이 리셋한다).")
                return {"action": "held", "key": key, "left": max(0, int(max(wait, hold_sec) - (now - t0))), "touched": touched}
        team = getattr(self, "_team", None)
        ag = getattr(self, "_agent", None)
        if not held and ((team is not None and team.any_running()) or (ag and ag.state in ("starting", "running")) or getattr(self, "_manual", None)):
            if getattr(self, "_manual", None):
                return {"action": "busy", "key": key}
            v = self._vis_for(key, a["why"])                  # AI가 일하는 중이어도 화면에서 고장이 보이면 그 AI에게 바로 알린다(한 번)
            told = self.__dict__.setdefault("_vis_told", set())
            if v and v.get("restart") and key not in told:
                told.add(key)
                import visjudge
                try:
                    self.team_send({"text": visjudge.task_text(v, a["why"]), "images": self._vis_images(v), "shown": "앱이 화면에서 찾은 고장"})
                except Exception:  # noqa: BLE001
                    pass
            return {"action": "busy", "key": key}
        if held and getattr(self, "_manual", None):
            return {"action": "busy", "key": key}             # 사용자가 직접 위치 보정 중이면 잡아 둔 동안에도 건드리지 않는다             # AI가 일하는 중(그 AI에게는 _ladder_guide가 '고치고 다시 시작'을 일러 준다) · 직접 위치 보정 중
        cnt = self.__dict__.setdefault("_ar_count", {})
        last_fix = getattr(self, "_fix_at", 0) or 0
        c = cnt.get(key)
        if c and last_fix > c["at"]:
            c = None                                          # 그사이 무엇을 고쳤다 — 다시 셀 수 있다
        n = (c or {}).get("n", 0)
        if n >= self.AUTO_RESET_MAX:
            msg = f"같은 막힘에 앱이 {n}번 리셋했는데 또 막혔다 — 고치지 않고 리셋만 되풀이하지 않는다: {a['why'][:160]}"
            self._ar_last = {"at": now, "ok": False, "limit": True, "text": msg}
            self._ar_tell(msg, key)
            return {"action": "limit", "key": key, "n": n}
        # 다시 시작은 화면을 보고 정한다 — 고장의 모습이 안 보이면(정상 대기) 아무것도 하지 않는다(PLC도 안 세운다)
        v = self._vis_for(key, a["why"])
        if v is None:
            return {"action": "looking", "key": key}
        if not v.get("restart"):
            return {"action": "visual_ok", "key": key, "summary": v.get("summary") or ""}
        # 보였다 → 앱 AI에게 '고치고(래더·설비 자리) 다시 시작'을 시킨다. AI를 못 쓰면 그때만 앱이 리셋한다.
        import visjudge
        task = visjudge.task_text(v, a["why"])
        try:
            sent = self.team_send({"text": task, "images": self._vis_images(v), "shown": "앱이 화면에서 찾은 고장 — 고치고 다시 시작"})
        except Exception as e:  # noqa: BLE001
            sent = {"ok": False, "error": str(e)}
        if isinstance(sent, dict) and sent.get("ok"):
            cnt[key] = {"n": n + 1, "at": now}
            seen.pop(key, None)
            msg = f"앱이 화면에서 고장을 보고 AI에게 고치고 다시 시작하게 했다({n + 1}/{self.AUTO_RESET_MAX}) — {v.get('summary') or a['why'][:120]}"
            self._ar_last = {"at": now, "ok": True, "text": msg, "n": n + 1, "visual": True}
            self._ar_tell(msg, key)
            return {"action": "ai_fix", "key": key, "n": n + 1, "visual": v}
        r = self.restart_verified()
        ok = not (isinstance(r, dict) and r.get("scene_not_reset"))
        cnt[key] = {"n": n + 1, "at": now}
        seen.pop(key, None)
        msg = (f"앱이 막힌 공장을 다시 시작했다({n + 1}/{self.AUTO_RESET_MAX}) — {a['why'][:160]}" + (f" · {r.get('reset_by')}" if isinstance(r, dict) and r.get("reset_by") else "")
               if ok else f"앱이 막힌 공장을 다시 시작하려 했지만 장면을 처음으로 못 돌렸다 — {str(r.get('scene_not_reset'))[:200]}")
        self._ar_last = {"at": now, "ok": ok, "text": msg, "n": n + 1}
        self._ar_tell(msg, key)
        if held:                                              # 잡아 둔 쪽의 다음 도구 답에 꼭 한 번(1분 제한 없이)
            self._ar_hold_reset_note = ("[앱이 막힌 공장을 리셋했다 — 시험을 처음부터] " + msg[:260]
                                        + " — 하던 기록·시험은 리셋 전의 것이다. 원인을 고친 뒤 gxw_watch {expect}로 그 구간을 다시 볼 것.")
            self._ar_hold_note = ""
        return {"action": "reset", "key": key, "ok": ok, "n": n + 1, "result": r, "held": held}

    def _ar_tell(self, msg: str, key: str):
        last = self.__dict__.setdefault("_ar_told", {})
        if last.get(key) == msg:
            return
        last[key] = msg
        team = getattr(self, "_team", None)
        if team is not None:
            try:
                import aiteam
                team.post(aiteam.APP, aiteam.USER, msg, "notice")
            except Exception:  # noqa: BLE001
                pass

    def auto_reset_hold_note(self) -> str:
        """밖에서 잡아 둔 AI의 도구 답에 붙일 '공장이 막혔다' 안내(1분에 한 번)"""
        r = getattr(self, "_ar_hold_reset_note", "")
        if r:
            self._ar_hold_reset_note = ""
            return "\n\n" + r
        t = getattr(self, "_ar_hold_note", "")
        if not t or time.time() - getattr(self, "_ar_hold_told", 0) < 60:
            return ""
        self._ar_hold_told = time.time()
        return "\n\n" + t

    def _auto_reset_loop(self):
        while True:
            time.sleep(5.0)
            try:
                self._auto_reset_tick()
            except Exception:  # noqa: BLE001
                pass

    # ---------- 밖의 AI가 잡아 두기(gxw_agent_hold) ----------
    def outside_hold(self, minutes: float) -> dict:
        """앱 AI(팀 · 한 명)를 멈추고 minutes 동안 새로 못 뜨게 — 끊긴 일은 ai_pending에 남겨 나중에 이어 하기. 0 = 풀기. 다시 부르면 그 시점부터 연장."""
        mins = max(0.0, min(120.0, float(minutes)))
        stopped = False
        if mins > 0:
            team = getattr(self, "_team", None)
            if team is not None and (team.any_running() or any(team.open_state(t) for t in team.tasks)):
                self._pending_key = None
                self._team_pending_save()                     # 멈추기 전에 하던 일을 적어 둔다
                try:
                    d = json.loads(self._team_pending_file().read_text(encoding="utf-8"))
                    self._hold_items = [i for i in d.get("items") or [] if isinstance(i, dict)]
                except (OSError, ValueError):
                    self._hold_items = []
            if not getattr(self, "_mcp_inner", False):
                if team is not None and any(team.open_state(t) for t in team.tasks) and not team.any_running():
                    try:
                        team.stop()                           # 기다리던 일도 — 잡아 둔 동안 뜨지 않게
                        stopped = True
                    except Exception:  # noqa: BLE001
                        pass
                stopped = bool(self._halt_agent()) or stopped
        self._outside_until = time.time() + mins * 60 if mins else 0
        self._agent_hold = max(getattr(self, "_agent_hold", 0), self._outside_until)
        if not mins:
            self._ar_hold_note = ""
        until = time.strftime("%H:%M:%S", time.localtime(self._outside_until)) if mins else ""
        return {"hold_minutes": mins, "stopped_app_ai": stopped, "until": until,
                "kept_for_resume": len(getattr(self, "_hold_items", None) or []),
                "note": (f"{until}까지 앱의 AI는 새로 시작하지 않고(사용자가 시켜도 '밖에서 작업 중'으로 답함) 앱의 자동 리셋도 쉰다. "
                         "더 필요하면 끝나기 전에 gxw_agent_hold를 다시 불러 연장할 것(그 시점부터 minutes). 끝나면 minutes: 0으로 풀 것"
                         + (" · 멈춘 앱 AI의 일은 ai_pending에 남겨 두었다(다음에 이어서 할지 묻는다)" if getattr(self, "_hold_items", None) else ""))
                if mins else "풀었다 — 앱의 AI·자동 리셋이 다시 움직인다"}

    def agent_project_note(self) -> str:
        """AI의 할 일 글 끝에 붙일, 이 프로젝트의 특이 사항"""
        try:
            if not self._ladder_only():
                return ""
            total = self._project_json()["step_total"]
        except Exception:  # noqa: BLE001
            return ""
        return ("\n\n[이 프로젝트는 래더를 그대로 돌린다 — 공정 설계에서 만든 래더가 아니다] 사용자의 래더(" + str(total) + "스텝)가 그대로 PLC에서 돈다. "
                "고칠 것은 **래더 그 자체**다: gxw_program {find: '장치 번호 · 장치 이름 · 설명문의 말'}(또는 {from, to})로 그 회로만 읽고 → "
                "gxw_ladder_edit {edits: [{step, action, il}], note}로 회로 단위로 고친다 → 돌려서 확인. 인자 없는 gxw_program은 차례(설명문)를 준다. "
                "설계 도구(gxw_design_apply · gxw_units apply · gxw_unit_setup …)는 이 래더를 통째로 바꾸므로 앱이 막는다 — gxw_design_get의 설계는 배치에서 어림한 참고일 뿐. "
                "**사용자에게 CSV·파일을 내보내 달라고 하지 말 것**(래더는 이미 앱에 있고, 위 두 도구로 어느 구간이든 읽고 고칠 수 있다). "
                "단계·흐름은 gxw_flow_state가 아니라 래더의 단계 레지스터(설명문·장치 이름에서 찾는다)를 gxw_read_devices·gxw_watch로 본다."
                + (("\n앱이 찾은 단계 레지스터(구역마다 지금 몇 단계인지 — 이것이 " + str(int(self.STALL_SEC)) + "초 넘게 0이 아닌 값에 머물면 앱이 '공정이 섰다'고 알리고 시험 도구를 막는다): "
                    + ", ".join(f"{d}{('(' + n + ')') if n else ''}" for d, n in self._ladder_steps()[:24])) if self._ladder_steps() else ""))

    # ---------- AI 팀(aiteam.py): 보낸 말마다 일 하나 · 지휘 + 일이 몰리면 '작업 N'을 더 띄워 동시에 · 자리 잠금으로 부딪치지 않게 ----------
    def team_info(self):
        import aiteam
        s = self._settings.get()
        return {"ok": True, "members": aiteam.clean_members(None), "default": aiteam.DEFAULT_MEMBERS, "user": aiteam.USER, "any": aiteam.ANY,
                "max": aiteam.clean_max(s.get("ai_team_max"))}

    def team_save(self, req):
        """req = 팀원 목록 또는 {members, max}"""
        import aiteam
        mx = req.get("max") if isinstance(req, dict) else None
        cur = aiteam.clean_members(None)                      # 팀원을 범위로 나누지 않는다(지휘 + 일이 몰리면 띄우는 '작업 N') — 정하는 것은 동시 수뿐
        why = aiteam.check_members(cur)
        if why:
            return {"ok": False, "error": why}
        mx = aiteam.clean_max(mx if mx is not None else self._settings.get().get("ai_team_max"))
        team = getattr(self, "_team", None)
        self._settings.update(ai_team_max=mx)
        if team is not None:
            team.max_parallel = mx                            # 일하는 중에도 바로(다음에 띄울 때부터)
        return {"ok": True, "members": cur, "max": mx}

    def _team_agent(self, team, m, task, role):
        """팀원 한 명의 AI — 구독 Claude Code(qaagent) 또는 API 키 AI(apiagent). 둘 다 팀원 이름으로 창구를 부른다"""
        import qaagent
        if self._settings.get().get("provider") == "cli":
            return qaagent.Agent(self, task, 30, mode="team", member=m["name"], role=role)
        import apiagent
        return apiagent.Agent(self, task, 30, mode="team", member=m["name"], role=role)

    def _team_ensure(self):
        """팀을 만든다(없으면). 창구를 먼저 켜 둔다 — 팀원 여럿이 동시에 켜면 서로의 서버를 다시 시작해 끊는다"""
        import aiteam
        team = getattr(self, "_team", None)
        members = aiteam.clean_members(None)
        why = aiteam.check_members(members)
        if why:
            return None, why
        mx = aiteam.clean_max(self._settings.get().get("ai_team_max"))
        if team is None:
            team = self._team = aiteam.Team(self, members, self._team_agent, base=Path(__file__).resolve().parent, max_parallel=mx)
        else:
            team.max_parallel = mx
        mcp = getattr(self, "_mcp", None)
        if mcp is not None and not mcp.httpd:
            if not mcp.start(mcp_server.want_port(self._settings.get())):
                return None, mcp.error or "AI 조작 창구를 열지 못했습니다"
        return team, ""

    def team_send(self, req=None):
        """사용자의 말 → 팀(기본 지휘에게, to로 특정 팀원에게). req = {text, to, images}"""
        req = req if isinstance(req, dict) else {}
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        s = self._settings.get()
        if s.get("provider") == "cli" and s.get("cli_tool", "claude") != "claude":
            return {"ok": False, "error": "구독 CLI 가운데 도구를 쥔 AI는 Claude Code로만 됩니다 — API 키로 연결한 AI도 됩니다"}
        left = getattr(self, "_outside_until", 0) - time.time()
        if left > 0:
            return {"ok": False, "error": f"밖에서 다른 AI가 이 공장을 고치는 중입니다(약 {int(left // 60) + 1}분 남음) — 끝난 뒤 다시 시키세요"}
        scene, why = self._design()
        if not scene and not self._ladder_only():             # 래더를 그대로 돌리는 프로젝트(intel_twin 등)는 공정 설계 없이 AI가 래더를 직접 고친다
            return {"ok": False, "error": why}
        text = str(req.get("text") or "").strip()[:6000]
        if not text:
            return {"ok": False, "error": "무엇을 할지 적으세요"}
        team, why = self._team_ensure()
        if team is None:
            return {"ok": False, "error": why}
        imgs = self._decode_images(req.get("images"))
        if imgs:
            first = len(getattr(self, "_user_imgs", None) or []) + 1
            self._user_imgs = list(getattr(self, "_user_imgs", None) or []) + imgs
            text += "\n\n" + f"[사용자가 그림 {len(imgs)}장을 붙였다 — gxw_user_images(n={first}…{first + len(imgs) - 1})로 먼저 볼 것]"
        a = getattr(self, "_agent", None)
        if a and a.state in ("starting", "running"):          # 예전 방식으로 돌던 AI 한 명이 아직 일하는 중 — 그 AI에게 피드백으로
            return self.qa_agent_note(text)
        m = team.user_says(text, str(req.get("to") or ""), str(req.get("shown") or ""))
        self._team_pending_save()
        return {"ok": True, "id": m["id"], "to": m["to"], "team": team.view(int(req.get("since") or 0))}

    def team_poll(self, since=0):
        team = getattr(self, "_team", None)
        if team is not None:
            self._team_pending_save()
        self._ai_plc_restore()
        return {"ok": True, "team": team.view(since) if team is not None else None}

    # ---------- 끊긴 AI 일 이어 하기 ----------
    # (사용자 2026-12-01: "ai에게 지시했던일이 있었는데 앱이 꺼졌으면 다음에 다시 켰을때 끊어진 작업을 이어서 하게 할거냐고 물어보게 … 이어서 하겠다고 하면 다시 ai에게 이어서 하도록 지시")
    # 아직 안 끝난 사용자의 요청(기다림·하는 중·맡긴 결과 기다림)을 data/ai_pending.json에 적어 둔다 — 끝나거나 사용자가 멈추면 빠진다.
    # 앱이 꺼지면(끄기·죽음) 파일이 남고, 다음에 켰을 때 화면이 team_pending으로 물어본다.
    def _team_pending_file(self):
        return DATA / "ai_pending.json"

    # 이어 하기 화면에 '무엇을 이어서 하는지'를 보이려고 — 사용자가 처음 시킨 요청(origin) · 앱이 이어서 시킨 까닭(why) · 종류(kind_label)
    # (사용자 2026-12-01: "뭘 이어서 하는지 자세한 내용을 설명하게 해" — '일 #20' 같은 번호는 앱을 다시 켜면 사라진다)
    _APP_HEAD = re.compile(r"^(?:\s*(?:\(이어서(?:\s*\d+번째)?\)|\(앱이 이어서(?:\s*\d+/\d+)?\)|\[앱이[^\]]*\]))+\s*")

    @staticmethod
    def _quoted(text, label):
        m = re.search(label + r': "([\s\S]*?)"\.?(?=\s|$)', str(text or ""))
        return m.group(1).strip() if m else ""

    def _pending_origin(self, team, t, shown, text, depth=0):
        """(origin, why, kind_label)"""
        raw_show = str(shown or "")
        raw_text = re.sub(r"^(?:\s*\[앱이 꺼지면서 끊긴 일을 이어서 한다[^\]]*\]\s*)+", "", str(text or ""))
        head = raw_show + " " + raw_text[:40]
        kind = ("앱이 이어서 다시 시험" if re.search(r"[\(\[]앱이 이어서\s*\d+/\d+[\)\]]", head)
                else "앱이 이어서 고치게 함" if re.search(r"[\(\[]앱이 이어서[\)\]]", head) else "")
        why = (self._quoted(raw_text, "찾은 것") or self._quoted(raw_text, "방금 보고"))
        if not why:
            m = re.search(r"—\s*(?:찾은 것|아직 안 됨):\s*(.+?)\s*→", raw_show)
            why = m.group(1).strip() if m else ""
        origin = ""
        m = re.search(r"「([\s\S]+?)」", raw_show)
        if m:
            origin = m.group(1)
        if not origin:
            m = re.search(r"일 #(\d+)", raw_show) if kind else None
            pt = team.task(int(m.group(1))) if (m and team is not None and depth < 6) else None
            if pt is not None and pt is not t:
                pm = next((x for x in team.msgs if x.get("task") == pt["id"] and x["kind"] == "user"), None)
                origin = self._pending_origin(team, pt, (pm or {}).get("show") or pt["text"], pt["text"], depth + 1)[0]
        if not origin and kind:
            origin = self._quoted(raw_text, "처음 요청")
        if not origin and not kind:
            origin = re.sub(r"\s+—\s+끊기기 직전:[\s\S]*$", "", self._APP_HEAD.sub("", raw_show or raw_text))
        origin = re.sub(r"\n\n\[[\s\S]*$", "", self._APP_HEAD.sub("", origin)).strip()
        return origin[:600], why.replace("\n", " ")[:300], kind

    def _team_pending_save(self):
        team = getattr(self, "_team", None)
        if team is None or getattr(self, "_closing", False):
            return
        try:
            proj = self._loaded.path if self._loaded else ""
            items = []
            for t in team.tasks:
                if t["kind"] != "user" or not team.open_state(t):
                    continue
                msg = next((m for m in team.msgs if m.get("task") == t["id"] and m["kind"] == "user"), None)
                notes = [str(n)[:1500] for n in t.get("notes") or []]
                # 이어 하기를 거듭하면 "(이어서) (이어서) …"와 이어 하기 머리말이 겹겹이 쌓였다(사용자: "앱 껐다 켰을 때 뭘 이어서 하는지를 제대로 보여줘야 할 거 아니냐")
                # → 겹친 것을 떼어 처음 요청만 남기고, 몇 번째인지(resumed)와 끊기기 직전 AI가 하던 말(last)을 같이 적는다
                shown, n_shown = re.subn(r"^(?:\s*\(이어서(?:\s*\d+번째)?\)\s*)+", "", ((msg or {}).get("show") or t["text"]))
                shown = re.sub(r"\s+—\s+끊기기 직전:[\s\S]*$", "", shown)
                text = re.sub(r"^(?:\s*\[앱이 꺼지면서 끊긴 일을 이어서 한다[^\]]*\]\s*)+", "", t["text"])
                text = re.sub(r"\n\[끊기기 직전[^\]]*\][\s\S]*$", "", text)
                prev = next((x for x in getattr(self, "_pending_prev", []) if x.get("shown") == shown), {})
                a = team.agents.get(t.get("owner") or "")
                says = [str(l.get("text") or "").strip() for l in (getattr(a, "log", None) or []) if l.get("kind") == "say"][-3:]
                says = [re.sub(r"^\s*\**\[답[^\]]*\]\**\s*", "", x).replace("\n", " ")[:240] for x in says if x]
                origin, why, kind_label = self._pending_origin(team, t, (msg or {}).get("show") or t["text"], t["text"])
                origin, why, kind_label = prev.get("origin") or origin, why or prev.get("why") or "", kind_label or prev.get("kind_label") or ""
                items.append({"origin": origin, "why": why, "kind_label": kind_label,
                              "text": text[:6000], "shown": shown.strip()[:600], "notes": notes[-6:], "at": t["at"], "owner": t.get("owner") or "",
                              "resumed": max(prev.get("resumed", 0), (re.search(r"\(이어서 (\d+)번째\)", ((msg or {}).get("show") or "")) and int(re.search(r"\(이어서 (\d+)번째\)", (msg or {}).get("show") or "").group(1))) or n_shown),
                              "last": says or prev.get("last") or [], "sec": int(time.time() - (t.get("t0") or time.time())) if t.get("t0") else 0})
            have = {i.get("shown") for i in items}
            for h in getattr(self, "_hold_items", None) or []:   # 밖의 AI가 잡아 두며(gxw_agent_hold) 멈춘 일 — 멈춰서 일판에서 빠졌어도 이어 하기에 남긴다
                if h.get("shown") not in have:
                    items.append(h)
            key = json.dumps([proj, [(i["at"], len(i.get("notes") or [])) for i in items]])
            if key == getattr(self, "_pending_key", None):
                return
            self._pending_key = key
            f = self._team_pending_file()
            if not items:
                if f.exists():
                    f.unlink()
                return
            tmp = f.with_suffix(".tmp")
            tmp.write_text(json.dumps({"project": proj, "saved": time.time(), "items": items}, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, f)
        except Exception:  # noqa: BLE001 — 적어 두지 못해도 일은 계속
            pass

    def _team_pending_save_now(self):
        """끄기 직전 한 번 더 적는다(마지막 poll 뒤에 온 말까지)"""
        self._closing, self._pending_key = False, None
        try:
            self._team_pending_save()
        finally:
            self._closing = True

    def team_pending(self):
        """앱이 꺼지며 끊긴 AI 일(이 프로젝트의 것 · 지금 팀이 하고 있지 않은 것) → {ok, items[{text, shown, notes, at}], saved}"""
        team = getattr(self, "_team", None)
        if team is not None and (team.any_running() or any(team.open_state(t) for t in team.tasks)):
            return {"ok": True, "items": []}
        try:
            d = json.loads(self._team_pending_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"ok": True, "items": []}
        proj = self._loaded.path if self._loaded else ""
        if not proj or os.path.normcase(str(d.get("project") or "")) != os.path.normcase(proj):
            return {"ok": True, "items": []}                  # 다른 프로젝트의 일 — 그 프로젝트를 열었을 때 묻는다
        self._pending_prev = [i for i in d.get("items") or [] if isinstance(i, dict)]
        return {"ok": True, "items": [i for i in d.get("items") or [] if isinstance(i, dict) and i.get("text")], "saved": d.get("saved")}

    def team_pending_clear(self):
        self._hold_items = []
        try:
            self._team_pending_file().unlink()
        except OSError:
            pass
        self._pending_key = None
        return {"ok": True}

    def team_stop(self, name=""):
        """팀 전체(이름 없음) · 그 팀원 한 명(이름) · 그 일 하나('#12')를 멈춘다"""
        team = getattr(self, "_team", None)
        if team is None:
            return {"ok": True}
        if name:
            team.stop_one(str(name))
        else:
            team.stop()
        return {"ok": True}

    def qa_probe_stop(self):
        p = getattr(self, "_probe", None)
        if p:
            p.stop()
        return {"ok": True}

    def _qa_stalled_text(self, sec=15):
        """지금 한 단계에 오래 머문 줄(시간 대기는 빼고) — 설계 고치기가 '고칠 것 없음'으로 끝내지 못하게 근거로 준다"""
        try:
            st = self.qa_state()
            if not st.get("design") or not st.get("run") or not st.get("m0"):
                return ""
            out = []
            halted = [l for l in st.get("lines") or [] if 1 <= l.get("k", 0) <= l.get("n", 0) and (l.get("wait") or {}).get("type") != "time" and l.get("secs", 0) >= sec]
            if halted:
                out.append(f"**공장은 지금 멈춰 있다 — 앱이 잰 사실이다: 줄 {len(halted)}개가 {int(max(l['secs'] for l in halted))}초째 같은 단계에 서 있다.** "
                           "'정상', '기다리는 중', '멈춘 줄 없음'이라고 답하지 말 것. 아래 단계가 넘어가지 못하는 이유를 찾아 고칠 것.")
            for l in st.get("lines") or []:
                w = l.get("wait") or {}
                if 1 <= l.get("k", 0) <= l.get("n", 0) and w.get("type") != "time" and l.get("secs", 0) >= sec:
                    outs = l.get("outs") or []
                    drive = ", ".join(f"{o['dev']}({(o.get('name') or '').split(' | ')[-1]})={'ON' if o.get('on') else 'OFF'}" for o in outs)
                    out.append(f"- {l.get('name')}: {l['k']}/{l['n']}단계 '{l.get('step', '')}'에서 {int(l['secs'])}초째 — 기다리는 것: {w.get('name') or ''} {w.get('dev') or ''} ({w.get('type')})"
                               + (f" / 이 단계가 켜는 설비의 지금 값: {drive}" if outs else " / **이 단계는 아무 설비도 켜지 않는다 — 부품을 옮길 컨베이어가 꺼져 있다**"))
            import timing
            tt = timing.text(st.get("timing") or [])          # 헛도는 설비(집게·고정 장치·멈춤 날이 부품과 어긋남) — 줄이 멈추지 않아도 고칠 것
            return "\n".join(out + ([tt] if tt else []))
        except Exception:  # noqa: BLE001
            return ""

    def _layers_text(self, st, scene, sc):
        """아이템의 층(아래·가운데·위) 글 — 설계 고치기에 붙인다"""
        import combos
        import timing
        from gxw_ladder import factoryio
        try:
            lay = tutor.project_layout(self) or factoryio.read_layout(scene, sc)      # 장치 이름은 이 프로젝트의 매핑대로
            return "".join("\n\n" + t for t in (timing.layers(st, lay), combos.sets_text(lay)) if t)
        except Exception:  # noqa: BLE001
            return ""

    def qa_feed(self, cont=False):
        """투입 방식: cont False = 한 번에 하나씩(앞선 아이템이 줄을 다 지나간 뒤 다음 것), True = 연속 — 래더의 M998만 바꾼다"""
        import flowgen
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        try:
            self._rt.plc.write(flowgen.M_CONT, 1 if cont else 0)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}
        return {"ok": True, "cont": bool(cont)}

    def qa_feed_setup(self):
        """'하나씩 보내는 시험'을 할 수 있게 설계를 바꾼다(AI 없이): 늘 켜 두던 Emitter를 가장 가까운 줄의 start_outs(시작 지점을 기다리는 동안만)로 옮기고 래더를 다시 만든다."""
        import copy
        import math
        ctx = self._part_ctx() if self._rt else None
        if not ctx or not ctx["norm"]:
            return {"ok": False, "error": (ctx or {}).get("why") or "이 프로젝트에 이어진 공정 설계가 없습니다"}
        norm, parts = ctx["norm"], ctx["layout"]["parts"]
        of = lambda d: next((p for p in parts if any(t.get("device") == d for t in p["tags"])), None)      # noqa: E731
        lines = [(q, sq) for q, sq in enumerate([norm] + list(norm.get("lines") or [])) if sq.get("start") and of(sq["start"])]
        if not lines:
            return {"ok": False, "error": "시작 지점 센서가 정해진 줄이 없어 한 번에 하나씩 보낼 수 없습니다 — 공정 설계에서 시작 지점을 정하세요"}
        new, notes = copy.deepcopy(ctx["spec"]), []
        try:                                                 # 받침(팔레트)을 내는 Emitter — 본 흐름의 박자에 맞춘다(제품 하나에 팔레트 하나)
            from gxw_ladder import factoryio as _f
            pallets = {i["key"] for i in _f.read_settings(ctx["scene"])["items"] if i.get("kind") == "emitter" and any(b != "None" for b in i.get("bases") or [])}
        except Exception:  # noqa: BLE001
            pallets = set()
        for d in list(norm.get("always_on") or []):
            p = of(d)
            if not p or "emitter" not in (p.get("prefab") or "").lower():
                continue
            q, sq = min(lines, key=lambda x: math.hypot(of(x[1]["start"])["x"] - p["x"], of(x[1]["start"])["z"] - p["z"]))
            if p.get("key") in pallets and lines[0][0] == 0:
                q, sq = lines[0]
            box = new if q == 0 else new["lines"][q - 1]
            box.setdefault("start_outs", [])
            if d not in box["start_outs"]:
                box["start_outs"].append(d)
            new["always_on"] = [x for x in new.get("always_on") or [] if str(x).upper() != d]
            notes.append(f"{d} → {'본 흐름' if q == 0 else '병렬 줄 ' + str(q)}")
        if not notes:
            return {"ok": False, "error": "늘 켜 두는 Emitter를 찾지 못했습니다"}
        try:
            built = scenegen.from_spec(self, ctx["scene"], new)
        except ValueError as e:
            return {"ok": False, "error": f"설계를 바꾸지 못했습니다: {e}"}
        if built["check"]["errors"]:
            return {"ok": False, "error": "바꾼 설계로 만든 래더가 검사에 걸립니다: " + "; ".join(built["check"]["errors"][:3])}
        now, was_edited = "\n".join(str(x) for x in self._loaded.instructions), self._edited
        r = self.apply_il(built["il"])
        if not r.get("ok"):
            return r
        self.scene_spec_save(ctx["scene"], new)
        self._fix_undo.append({"il": now, "edited": was_edited, "values": {}, "summary": "Emitter를 한 번에 하나씩: " + " / ".join(notes), "spec": ctx["spec"], "scene": ctx["scene"]})
        del self._fix_undo[:-10]
        self._part_cache = self._qa_cache = None
        self.qa_feed(False)
        return {"ok": True, "notes": notes, "can_undo": True}

    def qa_press_start(self):
        """설계의 시작 버튼을 0.6초 대신 눌러 준다(PLC의 그 입력을 잠깐 강제) — 운전(M0)은 시작 버튼을 눌러야 켜진다."""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        st = self.qa_state()
        b = st.get("start_btn")
        if not b:
            return {"ok": False, "error": "이 공정 설계에는 시작 버튼이 없습니다" + (" (바로 운전하는 설계)" if st.get("auto_start") else "")}
        plc, d = self._rt.plc, b["dev"]
        self._rt.running = True
        plc.force(d, True)
        threading.Timer(0.6, lambda: plc.unforce(d)).start()
        return {"ok": True, "dev": d, "name": b["name"], "stop_block": st.get("stop_block")}

    def qa_restart(self):
        """처음부터 다시 — 하는 동안은 _resetting(감시가 PLC를 RUN으로 되돌리지 않게)"""
        self._resetting = time.time()
        try:
            return self._qa_restart_impl()
        except Exception as e:  # noqa: BLE001 — 되돌리다 오류가 나도 PLC를 STOP으로 남기지 않는다(사용자 2026-12-06: 오류로 끊겨 공장이 20초 서 있었다)
            import traceback
            print("[qa_restart 오류] " + traceback.format_exc(), flush=True)
            self._last_reset = {"at": time.time(), "ok": False, "by": "error", "why": f"{type(e).__name__}: {e}"}
            return {"ok": True, "reset": False, "reset_error": f"되돌리다 오류: {type(e).__name__}: {e}"}
        finally:
            self._resetting = 0.0
            if self._rt and not self._rt.running and not getattr(self, "_user_stop", False):
                self._rt.running = True                        # 되돌리기가 어떻게 끝났든 PLC는 RUN(사람이 세운 것만 그대로)

    def _qa_restart_impl(self):
        """처음부터 다시: 줄마다 단계·복사를 0으로, Factory IO의 Run을 껐다 켠다(끄면 장면이 처음 상태로 돌아간다). Run 태그가 없으면 단계만 — reset False."""
        import flowgen
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        scene, spec = self._design()
        n = 1 + len(spec.get("lines") or []) if scene else 1
        reset = False
        # 리셋하는 동안 래더를 세우고 출력을 끈다(2026-11-28). 예전엔 래더가 도는 채로 장면을 리셋하고 3초 뒤 단계를 한 번 더 0으로 돌렸다 —
        # 그 3초 사이에 '투입 차례' 줄이 원료 한 벌을 내고, 0으로 돌아가 곧바로 또 한 벌을 내서 같은 색 원료 둘이 3초 간격으로 나왔다.
        # 뒤따라온 것은 받아 줄 줄이 없어(앞의 것이 그 줄을 쓰는 중) 분류기에 걸리거나 바닥에 떨어졌다(사용자: "아이템이 가운데 걸려서 있는데").
        # 차례: 먼저 Factory IO를 세우고(가공기가 Start를 쥔 채 멈추게 — Start부터 떼면 가공기가 Busy인 채 남는 일이 있었다) 그다음 래더를 세워 출력을 끈다.
        plc = self._rt.plc
        screen = False                                       # 제어 태그로 못 되돌리는 장면(OPC로 붙는 장면 등) → 화면의 실행 단추로
        r0 = {}
        try:
            self.fio_controls()
            r0 = self.fio_control("run", False)
            reset = bool(r0.get("ok")) and not r0.get("skipped")
            screen = bool(r0.get("ok")) and bool(r0.get("skipped"))      # 제어 태그가 없는 장면만 — Factory IO가 없거나 못 붙었으면 화면을 누르지 않는다
        except Exception:  # noqa: BLE001
            reset = False
        if not reset and not screen and self._rt.mapping.get("opc_tags"):
            screen = True                                     # OPC로 붙는 장면인데 제어 태그 조사가 실패했다(_fio_ctl 없음) — 그래도 화면 단추로(예전엔 아래로 빠져 단계만 0이 됐다)
        lk = self._rt.link
        fio_on = bool(lk and getattr(lk, "connected", False)) or bool(self._rt.mapping.get("opc_tags"))
        if not reset and not screen and fio_on:
            # Factory IO에 붙어 있는데 장면을 되돌리지 못했다 — PLC 메모리·단계를 건드리지 않는다(예전엔 여기서도 줄의 단계를 0으로 만들어, 물건이 벨트에 남은 채 래더만 처음으로 돌았다)
            self._last_reset = {"at": time.time(), "ok": False, "by": "tag"}
            return {"ok": True, "reset": False,
                    "reset_error": (r0.get("error") if isinstance(r0, dict) else "") or "Factory IO의 실행(Run) 태그로 장면을 되돌리지 못했다 — PLC 메모리는 그대로 두었다"}
        if screen:
            # 예전엔 여기서 '되돌렸다'고만 하고 장면은 그대로였다 — 막힌 팔레트가 남은 공장에서 AI가 계속 시험했다
            # (사용자 2026-12-01: "ai가 길이 막혔는데 왜 자꾸 되지도 않는 환경에서 테스트를 하게 하니"). 래더를 세우고 → 화면의 ■ → ▶ → PLC 메모리를 비우고 다시 돌린다.
            return self._restart_by_screen(scene, n)
        if reset:
            time.sleep(0.4)                                  # Factory IO가 멈출 시간
            self._rt.running = False
            time.sleep(0.15)                                 # 돌던 스캔이 끝나게
            try:
                with plc.lock:
                    for nm in list(plc.bits):
                        if nm.startswith("Y") and nm not in plc.forced:
                            plc.bits[nm] = False
            except Exception:  # noqa: BLE001
                pass
        def zero(done):
            for q in range(n):
                sd = flowgen.seq_devs(q)
                for d in (sd["step"], sd["copy"]) + ((sd["done"],) if done else ()):
                    try:
                        self._rt.plc.write(d, 0)
                    except Exception:  # noqa: BLE001
                        pass
        zero(True)                                           # 완료 횟수도 0 — 장면이 처음 상태(랙이 빔)라 크레인 칸 번호(add_done)도 1부터
        if reset:
            self._stacker_clear()                            # 랙이 비었다 — 창고 칸 표도
            time.sleep(1.5)                                  # Factory IO가 멈추고 장면을 처음 상태로 되돌릴 시간
            reset = bool(self.fio_control("run", True).get("ok"))
            # 장면이 처음으로 돌아가는 몇 초 동안 센서가 깜빡인다(구간이 부품 없이 시작해 서로 막힌 적이 있다 — 2026-11-23)
            # → 래더를 세운 채 그 시간을 기다렸다가 한 번 더 비우고 돌린다(돌리면서 비우면 그사이 나온 원료가 겹친다 — 위)
            time.sleep(2.5)
            zero(False)
        self._rt.running = True
        if getattr(self, "_tracker", None):
            self._tracker.reset(quiet=3.0)                   # 장면이 처음 상태로 돌아갔다 — 아이템도 처음부터(리셋되는 몇 초의 센서 변화는 세지 않는다)
        self._qa_seen = {}                                   # 통과한 구역(_qa_far)은 그대로 둔다 — 다시 돌려도 앞에서 풀어 놓은 구역은 '통과'로 남는다
        if reset:
            self._last_reset = {"at": time.time(), "ok": True, "by": "tag"}
        return {"ok": True, "reset": reset}

    def _restart_by_screen(self, scene, n):
        """제어 태그가 없는 장면의 '처음부터 다시' — Factory IO 화면의 정지(■)·실행(▶) 단추를 진짜 마우스로 눌러 장면을 처음 상태로, 그동안 래더를 세우고 PLC 메모리를 비운다.
        래더를 그대로 돌리는 프로젝트(_ladder_only)는 모든 장치를 0으로(강제는 그대로) — 래더의 단계 레지스터가 어디인지 앱은 모른다. 설계 프로젝트는 줄의 단계·완료만."""
        import flowgen
        from gxw_ladder import fioview
        plc = self._rt.plc
        self._rt.running = False
        time.sleep(0.15)
        try:
            pid = self._fio_pid()
        except Exception:  # noqa: BLE001
            pid = None
        # Reset(↺) → 정말 처음으로 돌아갔는지 화면으로 확인 → 안 됐으면 한 번 더 → 정지(■) → 실행(▶) → 그래도 안 되면 장면 다시 열기(_fio_scene_reset).
        # 예전엔 Reset을 누르고 실행 단추가 그대로 초록이면 '되돌렸다'고 했다 — 실제로는 안 먹어(Time elapsed 678초 그대로, 벨트에 물건 그대로)
        # PLC 메모리만 0이 된 채 막힌 공장에서 래더가 처음부터 돌았다(2026-12-01). **확인된 리셋일 때만** 메모리를 비운다.
        # OPC로 붙는 장면은 Factory IO를 닫고 다시 열면 OPC 연결이 끊기고 그동안(최대 5분) PLC가 STOP으로 서 있었다 — 단추로만 되돌린다
        r = self._fio_scene_reset(pid, refresh=not self._rt.mapping.get("opc_tags"))
        ladder_only = self._ladder_only()
        try:
            if r.get("ok"):
                if ladder_only:
                    with plc.lock:
                        forced = set(plc.forced)
                        for nm in list(plc.bits):
                            if nm not in forced:
                                plc.bits[nm] = False
                        for nm in list(plc.words):
                            if nm not in forced:
                                plc.words[nm] = 0
                        plc.timer_acc_ms.clear()
                        plc.contact_state.clear()
                        plc.power.clear()
                        plc.stopped_by_program = False
                    plc.quiet_edges = True                   # 비운 직후 켜져 있던 입력이 헛 펄스를 내지 않게
                else:
                    with plc.lock:
                        for nm in list(plc.bits):
                            if nm.startswith("Y") and nm not in plc.forced:
                                plc.bits[nm] = False
                    for q in range(n):
                        sd = flowgen.seq_devs(q)
                        for d in (sd["step"], sd["copy"], sd["done"]):
                            try:
                                plc.write(d, 0)
                            except Exception:  # noqa: BLE001
                                pass
                    self._stacker_clear()
                time.sleep(1.5)                              # 장면이 처음 상태로 돌아가는 동안의 센서 깜빡임을 넘긴다
        except Exception:  # noqa: BLE001
            pass
        # 리셋이 끝나면 PLC는 RUN — 사용자가 손으로 세워 둔 것만 STOP으로 둔다
        # (사용자 2026-12-06: "계속 공장리셋하니까 plc가 끊긴다" — 앞서 AI 시험이 세워 둔 채 리셋하면 was가 False라 STOP으로 남았고, 장면 다시 열기가 실패해도 그랬다)
        self._rt.running = not getattr(self, "_user_stop", False)
        if getattr(self, "_tracker", None):
            self._tracker.reset(quiet=3.0)
        self._qa_seen = {}
        if r.get("ok"):                                      # 장면을 실제로 되돌렸을 때만 막힘을 푼다(못 되돌렸으면 막힌 부품이 그대로다)
            self._blocked = None
        out = {"ok": True, "reset": bool(r.get("ok")), "by": "screen", "button": r.get("by") or "stop-run", "tries": r.get("tries") or []}
        if not r.get("ok"):
            out["reset_error"] = r.get("why") or "화면의 실행 단추로 되돌리지 못했습니다"
        if ladder_only and r.get("ok"):
            out["memory_cleared"] = True
        self._last_reset = {"at": time.time(), "ok": bool(r.get("ok")), "by": r.get("by") or "", "why": r.get("why") or ""}
        return out

    def qa_state(self):
        """QA 상황판: 줄마다 지금 몇 단계인지 · 무엇을 기다리는지(그 장치의 지금 값) · 그 단계에 머문 시간 · 완료 횟수, Emitter가 켜져 있는지. 화면이 0.7초마다 묻는다."""
        import flowgen
        from gxw_ladder import factoryio
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        plc = self._rt.plc

        def rd(d, default=0):
            try:
                return plc.read(d)
            except Exception:  # noqa: BLE001
                return default

        linked = bool(self._rt.link and self._rt.link.connected)
        if not linked and self._rt.mapping.get("opc_tags") and self._opc:      # OPC로 붙는 프로젝트: Factory IO가 OPC 서버에 붙어 있으면 연결됨
            linked = bool((self._opc.status() or {}).get("clients"))
        self._ai_plc_restore()
        self._plc_watchdog()
        out = {"ok": True, "run": bool(self._rt.running), "linked": linked, "design": False, "why": "", "lines": [], "emitters": [], "m0": False,
               "ai_stop": bool(getattr(self, "_ai_plc_stop", 0.0)), "user_stop": bool(getattr(self, "_user_stop", False)),
               "stop_reason": self.stop_reason(),
               "resetting": bool(getattr(self, "_resetting", 0.0)), "stop_who": (getattr(self._rt, "stop_info", None) or {}).get("who", "") if not self._rt.running else ""}
        # QA를 켤 때 Factory IO가 아직 안 떠 있어 ▶를 못 눌렀으면(그 순간의 결과) — 붙은 뒤 5초에 한 번 다시 해 보고, 되면 그 알림을 거둔다
        # (사용자: "연결된거 같은데 이러는데" — 앱을 다시 켠 직후 QA가 먼저 켜져 '제어 태그가 이어져 있지 않음'이 남아 있었다)
        if getattr(self, "_qa_run_bad", False) and out["linked"] and time.time() - getattr(self, "_qa_run_try", 0.0) >= 5:
            self._qa_run_try = time.time()
            try:
                self.fio_controls()
                if self.fio_control("run", True).get("ok"):
                    self._qa_run_bad = False
            except Exception:  # noqa: BLE001
                pass
        out["run_ok"] = not getattr(self, "_qa_run_bad", False)
        scene, spec = self._design()
        if not scene:
            out["why"] = spec
            return out
        try:
            key = (scene, Path(scene).stat().st_mtime, json.dumps(spec, sort_keys=True, ensure_ascii=False))
            c = getattr(self, "_qa_cache", None)
            if not c or c[0] != key:
                sc = factoryio.read_scene(scene)
                c = self._qa_cache = (key, sc, flowgen.normalize(spec, sc))
            sc, norm = c[1], c[2]
        except (OSError, ValueError) as e:
            out["why"] = f"설계를 읽지 못했습니다: {e}"
            return out
        names = {x["device"]: x["name"] for t in sc["tags"].values() for x in t if x.get("device")}
        seen, now = getattr(self, "_qa_seen", None), time.time()
        if seen is None:
            seen = self._qa_seen = {}
        dev = lambda d: {"dev": d, "name": names.get(d, ""), "on": bool(rd(d))}      # noqa: E731
        sb, st = norm.get("start_btn"), norm.get("stop_btn")                         # 운전(M0)이 왜 꺼져 있는지 화면이 말해 줄 수 있게
        out["start_btn"] = dev(sb) if sb else None
        out["auto_start"] = bool(norm.get("auto_start"))
        out["stop_block"] = dev(st) if st and bool(rd(st)) != bool(norm.get("stop_nc")) else None   # 정지 버튼이 눌린 것으로 읽힌다(B접점인데 0 = 연결이 안 됐거나 눌림)
        for q, sq in enumerate([norm] + list(norm.get("lines") or [])):
            sd = flowgen.seq_devs(q)
            k, n = int(rd(sd["step"]) or 0), len(sq["steps"])
            if q not in seen or seen[q][0] != k:
                seen[q] = (k, now)
            st = sq["steps"][k - 1] if 1 <= k <= n else None
            u = flowgen.main_cond(st["until"]) if st else ({"type": "on", "dev": sq.get("start")} if k == 0 and sq.get("start") else None)
            wait = None
            if u:
                wait = {"type": u["type"], "sec": u.get("sec"), "op": u.get("op"), "value": u.get("value")}
                if u.get("dev"):
                    wait.update(dev=u["dev"], name=names.get(u["dev"], ""), now=rd(u["dev"]))
            # 구역(사용자: "구역별로 차근차근 풀어나가도록 하자"): 이어진 단계들을 그 단계가 다루는 설비의 구역 이름(태그의 "구역 |")으로 묶는다 — 기다리는 센서의 구역, 없으면 켜는 첫 설비의 구역.
            # 줄이 한 번이라도 그 구역을 지나갔으면(가장 멀리 간 단계 `_qa_far`) 통과.
            far = getattr(self, "_qa_far", None)
            if far is None:
                far = self._qa_far = {}
            far[q] = max(far.get(q, 0), k if k <= n else n + 1, n + 1 if int(rd(sd["done"]) or 0) > 0 else 0)
            zones = []
            nice = lambda d: names.get(d, d).replace(" | ", " · ")              # noqa: E731

            def wait_text(u):
                if u["type"] == "all":
                    return " 그리고 ".join(wait_text(x) for x in u.get("conds") or [])
                if u["type"] == "any":                           # 또는 — 구역 잠금의 '길이 빌 때까지'(상대 줄이 구역 앞이거나 뒤)
                    return "(" + " 또는 ".join(wait_text(x) for x in u.get("conds") or []) + ")"
                if u["type"] == "bit":
                    return f"{nice(u['dev'])}.{u.get('bit', 0)} = {u.get('value', 1)}"
                if u["type"] == "time":
                    return f"{u['sec']}초 뒤"
                if u["type"] == "cmp":
                    return f"{nice(u['dev'])} {u['op']} {u['value']}"
                return f"{nice(u['dev'])} {'켜지면' if u['type'] == 'on' else '꺼지면'}"

            for j, s2 in enumerate(sq["steps"], 1):
                u2 = flowgen.main_cond(s2["until"]) or {}
                d2 = (u2.get("dev") if u2.get("type") != "time" else None) or (s2["outs"][0] if s2["outs"] else None)
                area = names.get(d2, "").split(" | ")[0].strip() if d2 else ""
                area = area or (zones[-1]["name"] if zones else s2["name"][:24])
                if not (zones and zones[-1]["name"] == area):
                    zones.append({"name": area, "from": j, "to": j, "dev": d2 or "", "devs": [], "steps": []})
                z = zones[-1]
                z["to"] = j
                z["devs"] += [d for d in s2["outs"] + flowgen.cond_devs(s2["until"]) if d not in z["devs"]]
                z["steps"].append({"k": j, "name": s2["name"], "outs": [nice(d) for d in s2["outs"]], "wait": wait_text(s2["until"]),
                                   "devs": s2["outs"] + flowgen.cond_devs(s2["until"]) + [x["dev"] for x in s2.get("sets") or []]
                                   + [d for so in s2.get("sort") or [] for d in so["outs"] + ([so["when"]["dev"]] if so["when"].get("dev") else [])]})
            for z in zones:
                z["state"] = "now" if z["from"] <= k <= z["to"] else ("done" if far[q] > z["to"] else "todo")
            out["lines"].append({"name": "본 흐름" if q == 0 else (sq.get("name") or f"병렬 줄 {q}"), "k": k, "n": n, "zones": zones, "step": st["name"] if st else ("부품을 기다리는 중" if k == 0 else "끝남"),
                                 "wait": wait, "outs": [dev(d) for d in (st["outs"] if st else [])], "secs": round(now - seen[q][1], 1), "done": int(rd(sd["done"]) or 0)})
        out["emitters"] = [dev(x["device"]) for x in sc["tags"].get("outputs") or [] if x.get("device") and x.get("part") == "Emitter"]
        # Emitter가 '꺼져 있어도 정상'인 때를 가린다: 한 번에 하나씩 내보내는(start_outs) Emitter는 줄이 아이템을 처리하는 동안 꺼져 있는 것이 맞다.
        # (예전엔 꺼져 있기만 하면 "Emitter N대가 꺼져 있습니다 — AI에게 모두 켜게"가 떴다 — 사용자: "emitter 꺼졌다는 소리는 아무리 고쳐도 매번 저렇게 뜸")
        cont = bool(rd(flowgen.M_CONT))
        used = set(norm.get("always_on") or [])
        feed = {}
        for q2, sq2 in enumerate([norm] + list(norm.get("lines") or [])):
            for d in (sq2.get("start_outs") or []) + (sq2.get("idle_outs") or []):      # idle_outs = 그 줄이 쉬는 동안에만 켬 → 줄이 바쁘면 꺼져 있는 것이 정상
                feed[d] = q2
            used |= {d for st2 in sq2.get("steps") or [] for d in st2.get("outs") or []} | {d for st2 in sq2.get("steps") or [] for so in st2.get("sort") or [] for d in so.get("outs") or []}
        used |= {d for r2 in norm.get("rules") or [] for d in r2.get("outs") or []}
        for e in out["emitters"]:
            d = e["dev"]
            if d in feed:
                waiting = out["lines"][feed[d]]["k"] == 0 if feed[d] < len(out["lines"]) else True
                e["feed"] = True
                e["bad"] = (waiting or cont) and not e["on"] and out["m0"] is not False and bool(rd(flowgen.M_RUN))      # 켜져야 할 때(대기 중 · 연속 투입)인데 꺼져 있다
            else:
                e["unused"] = d not in used and d not in (norm.get("always_on") or []) and d not in (norm.get("cont_outs") or [])
                e["bad"] = not e["on"] and d in (norm.get("always_on") or [])                                             # 늘 켜야 하는데 꺼짐(설계가 안 쓰는 Emitter는 고장이 아니다 — unused로만 알림)
        nice2 = lambda d: names.get(d, d).replace(" | ", " · ")                 # noqa: E731
        def rule_text(w):                       # '모두'·'또는' 조건에는 dev가 없다(예전엔 여기서 KeyError로 상황판 전체가 멈췄다)
            if w.get("dev"):
                return f"{nice2(w['dev'])} " + ({"on": "켜지면", "off": "꺼지면"}.get(w["type"]) or f"{w.get('op')} {w.get('value')}이면")
            return flowgen._cond_text(w, names)

        def rule_devs(w):
            return [w["dev"]] if w.get("dev") else [d for x in w.get("conds") or [] for d in rule_devs(x)]
        out["rules"] = [{"text": rule_text(r2["when"]) + " → " + ", ".join(nice2(d) for d in r2["outs"]),
                         "devs": r2["outs"] + rule_devs(r2["when"])} for r2 in norm.get("rules") or []]
        out["always"] = list(norm.get("always_on") or [])
        out.update(design=True, m0=bool(rd(flowgen.M_RUN)), scene=Path(scene).stem)
        out["items"] = self._track(key, norm, names, [l["name"] for l in out["lines"]], [l.get("done", 0) for l in out["lines"]],
                                   {x["device"]: x.get("part", "") for t2 in sc["tags"].values() for x in t2 if x.get("device")})
        # **줄이 단계 안에 있으면 그 줄에는 아이템이 있다**: 순서 회로가 k단계(≥1)에 있는데 추적된 아이템이 없으면, 순서 회로가 따라가는 그 아이템을 만들어 보인다
        # (사용자: 줄 2개가 115초째 멈췄는데 아이템 목록이 비어 있음 — "아직도 멈춘 거 인정도 안 함"). 자리는 그 단계가 기다리는 센서의 바로 앞 구간.
        import itemtrack
        cps_all = itemtrack.checkpoints(norm)
        for q, l in enumerate(out["lines"]):
            if not (1 <= l.get("k", 0) <= l.get("n", 0)) or any(it["line"] == q and not it["done"] for it in out["items"]):
                continue
            cps = cps_all[q] if q < len(cps_all) else []
            j = next((n for n, c in enumerate(cps) if c["k"] >= l["k"]), None)      # 지금 단계(또는 그 뒤 첫 단계)가 기다리는 센서
            if j is None:
                j = len(cps)
            a = cps[j - 1] if j >= 1 else (cps[0] if cps else None)
            b = cps[j] if j < len(cps) else None
            if not a and not b:
                continue
            a = a or b
            wait_time = (l.get("wait") or {}).get("type") == "time"
            nm = lambda c: {"dev": c["dev"], "name": names.get(c["dev"], "")}      # noqa: E731
            out["items"].append({"id": 900 + q, "short": "본" if q == 0 else f"병{q}", "label": f"{l['name']}의 아이템(순서 회로가 따라가는 것)", "line": q, "line_name": l["name"],
                                 "idx": max(0, j - 1), "at": nm(a), "next": nm(b) if b else None, "next_k": b["k"] if b else None, "next_edge": b["edge"] if b else None,
                                 "secs": l.get("secs", 0), "typical": None, "frac": 0.6, "stuck": bool(b) and not wait_time and l.get("secs", 0) >= 15,
                                 "done": False, "merged": False, "origin": False, "age": l.get("secs", 0), "hist": [], "synthetic": True})
        self._mark_lost(out["items"], out["lines"])
        if norm.get("stackers"):
            self._stacker_save(norm)                         # 창고 칸 표를 파일로(바뀌었을 때만) — 앱을 다시 켜면 되살린다
        out["timing"] = self._timing(sum(l.get("done", 0) for l in out["lines"])) if out["run"] and out["m0"] else []
        try:                                                     # 투입 속도(pace.py): 줄마다 한 바퀴를 재 두고, 원료가 병목보다 빨리 나오면 알린다
            if out["run"] and out["m0"]:
                self._pace_meter().feed(out["lines"])
            if time.time() - getattr(self, "_pace_at", 0) > 5:
                self._pace_at, self._pace_last = time.time(), None
                pi = self.pace_info()
                if pi.get("ok") and pi.get("interval"):
                    self._pace_last = {k: pi.get(k) for k in ("source", "neck", "work_s", "interval", "real_s", "now", "now_real_s", "need", "why", "jam")}
            out["pace"] = getattr(self, "_pace_last", None)
        except Exception:  # noqa: BLE001
            out["pace"] = None
        out["agent_hold"] = max(0, round(getattr(self, "_agent_hold", 0) - time.time()))   # 밖의 AI가 조작 중 — 화면의 자동 고치기·단계 넘기기가 쉰다
        if time.time() - getattr(self, "_struct_at", 0) > 3:       # 구조가 바뀌었는가(3초에 한 번 장면 파일 시각만 본다) — 바뀌면 화면이 AI에게 흐름을 다시 짜게 한다
            self._struct_at = time.time()
            try:
                self._struct_last = self._struct_check()
            except Exception:  # noqa: BLE001
                self._struct_last = None
        if getattr(self, "_struct_last", None) and not getattr(self, "_manual", None):
            out["structure_changed"] = self._struct_last
        if getattr(self, "_repair_note", ""):                    # 저장된 설계를 앱이 스스로 고쳤다 — 화면에 한 번 알린다
            out["repair_note"], self._repair_note = self._repair_note, ""
        out["need_emitter"] = self._need_emitter(key, scene)   # 팔레트를 다루는 설비는 있는데 팔레트 Emitter가 없다 → 앱이 만들어 넣을 수 있다
        out["missing"] = self._missing(key, scene)             # 빠진 것으로 보이는 설비(센서·Emitter·Remover — combos.py) → 앱이 본떠 넣을 수 있다
        feed = [d for q2 in [norm] + list(norm.get("lines") or []) for d in q2.get("start_outs") or []]
        out["feed"] = {"can": bool(feed), "cont": bool(rd(flowgen.M_CONT)) if feed else True,          # 하나씩 보낼 수 있는 설계인가 · 지금 연속 투입인가
                       "always": [{"dev": d, "name": names.get(d, "")} for d in norm.get("always_on") or [] if "emit" in names.get(d, "").lower()]}
        ws = (spec.get("ui") or {}).get("wh_sort")
        if ws:                                                   # 창고 분류 기준(whsort.py) — 단계 띠에 보이고 [기준 바꾸기]로 고친다
            import whsort
            lns = [l.get("name") for l in spec.get("lines") or []]
            # 크레인마다 보낸 수 = 그 내보내기 줄의 완료 횟수(줄의 끝 지점 = 도크 센서 — 래더가 센다, 앱을 켠 뒤부터)
            cnt = [rd(flowgen.seq_devs(lns.index(tg["line"]) + 1)["done"]) if tg.get("line") in lns else 0 for tg in ws.get("targets") or []]
            us0 = ((spec.get("ui") or {}).get("sorts") or [None])[0]
            if us0:
                import routines
                wtext = routines.sort_text(us0, names)
            else:
                wtext = whsort.describe(ws)
            out["wh_sort"] = {**ws, "text": wtext, "modes": whsort.MODES, "rfid": rd((ws.get("alt") or {}).get("data")) if ws.get("alt") and rd(ws["alt"]["status"]) else rd(ws.get("reader") or "D16"), "sent": cnt}
        return out

    def wh_sort_set(self, mode, value=0):
        """창고 분류 기준 바꾸기(사용자) → 두 내보내기 줄의 시작 조건을 다시 쓰고 래더를 다시 만든다(되돌리기 가능)"""
        import flowauto
        import scenegen
        import whsort
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        scene, spec = self._design()
        if not scene:
            return {"ok": False, "error": spec}
        cfg = dict((spec.get("ui") or {}).get("wh_sort") or {})
        if not cfg:
            return {"ok": False, "error": "이 설계에는 창고 분류 설정이 없습니다"}
        if mode not in whsort.MODES:
            return {"ok": False, "error": "분류 방식을 모릅니다"}
        cfg.update({"mode": mode, "value": int(value or 0)})
        r = self._design_commit(scene, spec, whsort.ops(spec, cfg), "창고 분류 기준: " + whsort.describe(cfg))
        return {**r, "text": whsort.describe(cfg)} if r.get("ok") else r

    # ---------- 설비 설정 창: 장면 설정 · 설비 루틴 · 분류 규칙 · 자리 맞추기 (routines.py · align.py) ----------
    def _clamp_line_steps(self, spec):
        """래더를 다시 만든 뒤: 줄의 지금 단계(D200+20n)가 새 설계의 단계 수보다 크면 0(처음)으로 — 안 그러면 그 줄은 없는 단계에서 영영 선다.
        (2026-11-25 Twin-Cell: 32단계 줄을 12단계로 바꿨더니 'Warehouse 1 적재'가 14/12에서 섰다)"""
        import flowgen
        try:
            plc = self._rt.plc
            for q, sq in enumerate([spec] + list(spec.get("lines") or [])):
                sd = flowgen.seq_devs(q)
                if int(plc.read(sd["step"]) or 0) > len(sq.get("steps") or []):
                    plc.write(sd["step"], 0)
                    plc.write(sd["copy"], 0)
        except Exception:  # noqa: BLE001 — 연결·PLC가 없으면 할 것 없음
            pass

    def _design_commit(self, scene, spec, ops, summary):
        """설계 ops를 입혀 래더를 다시 만들어 넣고 설계를 저장한다(되돌리기에 쌓음) — AI 없이. → {ok} | {ok False, error}"""
        import flowauto
        import scenegen
        if self._ladder_only():
            return {"ok": False, "error": LADDER_KEEP}      # 설계에서 래더를 다시 만들면 사용자의 래더가 통째로 바뀐다
        try:
            new = flowauto.apply_ops(spec, ops)
            built = scenegen.from_spec(self, scene, new)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        if built["check"]["errors"]:
            return {"ok": False, "error": "; ".join(built["check"]["errors"][:3])}
        now, was_edited = "\n".join(str(x) for x in self._loaded.instructions), self._edited
        r = self.apply_il(built["il"])
        if isinstance(r, dict) and r.get("ok") is False:
            return r
        self.save_edit()
        self.scene_spec_save(scene, new)
        self._clamp_line_steps(new)
        self._fix_undo.append({"il": now, "edited": was_edited, "values": {}, "summary": summary, "spec": spec, "scene": scene})
        del self._fix_undo[:-10]
        self._part_cache = self._qa_cache = None
        return {"ok": True}

    def _sort_cfgs(self, spec):
        """분류 지점 설정들 — ui.sorts, 없으면 예전 창고 분류(ui.wh_sort)를 규칙 목록으로 옮긴 것"""
        import routines
        ui = (routines.with_sort_ui(spec).get("ui") or {})            # AI가 설계에 바로 넣은 분류 지점도 고칠 수 있게
        cfgs = [c for c in ui.get("sorts") or []]
        if not cfgs and ui.get("wh_sort") and len(ui["wh_sort"].get("targets") or []) == 2:
            cfgs = [routines.sort_from_wh(ui["wh_sort"])]
        return cfgs

    # ---- 창고 칸 번호 · 칸 표(stacker.py) — 사용자: "stacker는 적재 slot마다 번호가 부여되는 것을 기본으로 … AI가 적재 출하를 수월하게, 유저도 조건 부여를 자세하게"
    def _stacker_live(self, s, cells):
        import stacker
        R, plc = stacker.regs(s), self._rt.plc

        def rd(d):
            try:
                return int(plc.read(d) or 0)
            except Exception:  # noqa: BLE001
                return 0
        return {"occ": [rd(R["occ"](n)) for n in range(1, cells + 1)], "stamp": [rd(R["stamp"](n)) for n in range(1, cells + 1)],
                "store": rd(R["store"]), "store_lock": rd(R["store_lock"]), "pick": rd(R["pick"]), "pick_lock": rd(R["pick_lock"]), "count": rd(R["count"]), "seq": rd(R["seq"])}

    def stacker_info(self):
        """창고(스태커 크레인)마다: 장치 · 칸 설정(구역·넣기/꺼내기 줄) · 지금 칸 표(넣은 값) · 어림한 넣기/꺼내기 자리 · 고를 수 있는 줄·레지스터"""
        import stacker
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        ctx = self._part_ctx()
        if not ctx:
            return {"ok": False, "error": "이 프로젝트에 이어진 Factory IO 장면이 없습니다"}
        norm, spec = ctx["norm"], ctx["spec"] or {}
        raw = list(spec.get("stackers") or [])
        names = {t["device"]: t["name"] for q in ctx["layout"]["parts"] for t in q.get("tags") or [] if t.get("device")}
        out = []
        for c in stacker.cranes(ctx["layout"]):
            s = next((i for i, x in enumerate(raw) if str(x.get("target") or "").upper() == (c.get("target") or "").upper()), None)
            cfg = norm["stackers"][s] if (norm and s is not None and s < len(norm.get("stackers") or [])) else None
            cells = cfg["cells"] if cfg else 54
            out.append({**c, "index": s, "raw": raw[s] if s is not None else None, "cfg": cfg, "regs": {k: v for k, v in stacker.regs(s if s is not None else len(raw)).items() if isinstance(v, str)},
                        "live": self._stacker_live(s, cells) if s is not None else None, "guess": stacker.guess_hooks(norm, c["target"]) if norm and c.get("target") else {}})
        lines = [{"q": q, "name": sq.get("name") or ("본 흐름" if q == 0 else f"병렬 줄 {q}"), "steps": [st.get("name") or f"{k}단계" for k, st in enumerate(sq["steps"], 1)]}
                 for q, sq in enumerate([norm] + list(norm.get("lines") or []))] if norm else []
        regs = [{"dev": d, "name": names.get(d, "")} for d in sorted((self._rt.mapping.get("input_registers") or {}), key=lambda x: int(x[1:]) if x[1:].isdigit() else 0)]
        return {"ok": True, "cranes": out, "lines": lines, "regs": regs, "why": ctx.get("why") or ""}

    def stacker_set(self, target, cfg, convert=True):
        """창고 하나의 칸 설정을 설계에 — cfg {name, cols, rows, order, zones, store, retrieve}. convert면 넣기/꺼내기 줄에서 크레인을 칸으로 보내던 값(완료 횟수 · 고정 칸)을
        칸 표가 고른 칸(넣는 중인 칸 · 꺼내는 중인 칸)으로 바꾼다. → 래더 다시(되돌리기에 쌓임)"""
        import copy as _copy
        import stacker
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            return {"ok": False, "error": spec}
        target = str(target or "").upper()
        raw = _copy.deepcopy(list(spec.get("stackers") or []))
        s = next((i for i, x in enumerate(raw) if str(x.get("target") or "").upper() == target), None)
        entry = {"target": target, **{k: v for k, v in (cfg or {}).items() if k in ("name", "cols", "rows", "order", "zones", "store", "retrieve")}}
        if s is None:
            if len(raw) >= stacker.STACKER_MAX:
                return {"ok": False, "error": f"창고는 {stacker.STACKER_MAX}개까지"}
            raw.append(entry)
            s = len(raw) - 1
        else:
            raw[s] = {**raw[s], **entry}
        R = stacker.regs(s)
        ops, conv = [{"op": "set", "path": "stackers", "value": raw}], []
        if convert:
            for hk, k2, src in (("store", "put", R["store_lock"]), ("retrieve", "take", R["pick_lock"])):
                h = raw[s].get(hk)
                if not isinstance(h, dict) or h.get("line") in (None, ""):
                    continue
                q = int(h["line"])
                seq = spec if q == 0 else (spec.get("lines") or [])[q - 1]
                for k in range(int(h["lock"]), int(h[k2])):
                    st = (seq.get("steps") or [])[k - 1] if k - 1 < len(seq.get("steps") or []) else None
                    if not st:
                        continue
                    sets = _copy.deepcopy(st.get("sets") or [])
                    hit = False
                    for x in sets:
                        if str(x.get("dev") or "").upper() == target and not x.get("from") and (x.get("add_done") or 0 < int(x.get("value") or 0) <= stacker.CELLS):
                            x.clear()
                            x.update({"dev": target, "from": src})
                            hit = True
                    if hit:
                        ops.append({"op": "set", "path": (f"steps.{k - 1}.sets" if q == 0 else f"lines.{q - 1}.steps.{k - 1}.sets"), "value": sets})
                        conv.append(f"{seq.get('name') or ('본 흐름' if q == 0 else f'줄 {q}')} {k}단계 → {src}")
        r = self._design_commit(scene, spec, ops, f"창고 칸 설정: {entry.get('name') or target}")
        return {**r, "converted": conv, "index": s} if r.get("ok") else r

    def stacker_slots(self, target, op, slots=None, code=1):
        """칸 표를 손으로 — op occupy(그 칸들을 '참'으로, 값 code) · clear(비움) · clear_all. 장면에 이미 놓인 팔레트를 알려 주거나 어긋난 표를 바로잡을 때"""
        import stacker
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        info = self.stacker_info()
        c = next((x for x in info.get("cranes") or [] if (x.get("target") or "").upper() == str(target or "").upper()), None)
        if not c or c["index"] is None or not c["cfg"]:
            return {"ok": False, "error": "그 크레인에는 아직 칸 설정이 없습니다 — 먼저 칸 설정을 적용하세요"}
        s, cells, R, plc = c["index"], c["cfg"]["cells"], stacker.regs(c["index"]), self._rt.plc
        ns = list(range(1, cells + 1)) if op == "clear_all" else [n for n in stacker.parse_slots(",".join(str(x) for x in (slots or [])) if isinstance(slots, list) else slots, cells)]
        if not ns:
            return {"ok": False, "error": "칸 번호를 적으세요"}
        for n in ns:
            if op == "occupy":
                if not int(plc.read(R["occ"](n)) or 0):
                    seq = int(plc.read(R["seq"]) or 0) + 1
                    plc.write(R["seq"], seq)
                    plc.write(R["stamp"](n), seq)
                plc.write(R["occ"](n), max(1, min(32767, int(code or 1))))
            else:
                plc.write(R["occ"](n), 0)
                plc.write(R["stamp"](n), 0)
        plc.write(R["count"], sum(1 for n in range(1, cells + 1) if int(plc.read(R["occ"](n)) or 0)))
        self._stacker_save(force=True)
        return {"ok": True, "live": self._stacker_live(s, cells)}

    # ---- 공정 템플릿(templates.py) — 잘 도는 줄에서 배우고 · 정한 개수만큼 입히고 · 고친 것을 다시 배워 키운다
    def _tpl_ctx(self):
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            raise ValueError(spec)
        ctx = self._part_ctx()
        if not ctx:
            raise ValueError("이 프로젝트에 이어진 Factory IO 장면이 없습니다")
        return scene, spec, ctx

    def _tpl_busy(self, spec, layout, part_i):
        """그 설비의 장치를 이미 설계의 줄이 쓰는가"""
        import templates
        p = next((q for q in layout["parts"] if q["i"] == part_i), None)
        devs = {t["device"].upper() for t in (p or {}).get("tags") or [] if t.get("device")}
        return any(devs & templates._devs(ln) for ln in [spec] + list(spec.get("lines") or []))

    def template_list(self):
        """템플릿 목록(요약) + 이 설계에 입힌 인스턴스와 그 뒤 고쳐졌는지·도는지"""
        import templates
        out = {"ok": True, "templates": [templates.summary(t) for t in templates.lib_list(DATA)], "instances": [], "lines": []}
        try:
            out["instances"] = self.template_status().get("instances") or []
            _scene, spec = self._design()
            out["lines"] = [{"q": q, "name": ln.get("name") or f"병렬 줄 {q}", "steps": len(ln.get("steps") or [])} for q, ln in enumerate(spec.get("lines") or [], 1)] if _scene else []
        except Exception:  # noqa: BLE001
            pass
        return out

    def template_learn(self, line_qs, name, kind="", update_id=""):
        """설계의 줄들(병렬 줄 번호 1…)을 템플릿으로 — update_id면 그 템플릿의 새 판(예전 판은 history)"""
        import stacker
        import templates
        try:
            scene, spec, ctx = self._tpl_ctx()
            qs = list(line_qs or [])                         # 줄 번호 또는 '23:1-12'(그 줄의 단계 범위만 — 공장의 줄은 그대로)
            lines = spec.get("lines") or []
            used = set().union(*[templates._devs(templates._slice(lines[q - 1], a, b)) for q, a, b in (templates.parse_pick(p, lines) for p in qs)])
            stk = next(((i, s) for i, s in enumerate(spec.get("stackers") or []) if str(s.get("target") or "").upper() in used), None)
            base = templates.lib_get(DATA, update_id) if update_id else None
            if update_id and not base:
                return {"ok": False, "error": f"템플릿 '{update_id}'이 없습니다"}
            tpl = templates.learn(spec, ctx["layout"], qs, name or (base or {}).get("name") or "템플릿", kind, stacker.regs(stk[0]) if stk else None, base)
            templates.attach_stacker(tpl, stk[1] if stk else None, qs, lines)
            templates.lib_save(DATA, tpl)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True, "template": templates.summary(tpl)}

    def template_plan(self, tid, count=None, anchors=None):
        """그 템플릿을 입힐 수 있는 기준 설비(같은 종류)마다 묶어 본다 — 이미 설계가 쓰는 것은 busy. count면 쓰지 않는 것부터 그만큼, anchors면 그것들"""
        import templates
        tpl = templates.lib_get(DATA, tid)
        if not tpl:
            return {"ok": False, "error": f"템플릿 '{tid}'이 없습니다"}
        try:
            _scene, spec, ctx = self._tpl_ctx()
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        lay = ctx["layout"]
        rows = []
        for a in templates.anchors(tpl, lay):
            b = templates.bind(tpl, lay, a)
            rows.append({"part": a["i"], "name": str((a.get("tags") or [{}])[0].get("name") or a.get("prefab")).split(" | ")[0], "x": a["x"], "z": a["z"],
                         "busy": self._tpl_busy(spec, lay, a["i"]), "side": b["side"], "missing": b["missing"], "bound": len(b["parts"]), "of": len(tpl["equipment"])})
        pick = [r for r in rows if r["part"] in set(anchors or [])] if anchors else sorted(rows, key=lambda r: (r["busy"], len(r["missing"])))[: int(count)] if count else rows
        return {"ok": True, "template": templates.summary(tpl), "anchors": rows, "pick": [r["part"] for r in pick],
                "note": "" if not count or len(pick) >= int(count) else f"이 장면에서 맞는 설비는 {len(pick)}개뿐입니다"}

    def template_apply(self, tid, anchors):
        """템플릿을 고른 기준 설비들에 입힌다 — 줄을 새로 붙이고(장치 · 줄 레지스터 · 창고 칸 표는 그 설비의 것) 창고면 칸 설정도. 이미 설계가 쓰는 설비 · 못 묶은 설비가 있으면 그 설비는 건너뛴다."""
        import copy as _copy
        import stacker
        import templates
        tpl = templates.lib_get(DATA, tid)
        if not tpl:
            return {"ok": False, "error": f"템플릿 '{tid}'이 없습니다"}
        try:
            scene, spec, ctx = self._tpl_ctx()
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        lay = ctx["layout"]
        lines = _copy.deepcopy(list(spec.get("lines") or []))
        stks = _copy.deepcopy(list(spec.get("stackers") or []))
        ui = _copy.deepcopy(dict(spec.get("ui") or {}))
        inst = list(ui.get("templates") or [])
        done, skipped = [], []
        for ai in anchors or []:
            a = next((p for p in lay["parts"] if p["i"] == int(ai)), None)
            if not a or a.get("prefab") != tpl["anchor"]["prefab"]:
                skipped.append({"part": ai, "why": "템플릿의 기준 설비와 종류가 다릅니다"})
                continue
            if self._tpl_busy({**spec, "lines": lines}, lay, a["i"]):
                skipped.append({"part": ai, "why": "이미 설계의 줄이 이 설비를 씁니다 — 그 줄을 먼저 빼야 합니다"})
                continue
            b = templates.bind(tpl, lay, a)
            if b["missing"]:
                skipped.append({"part": ai, "why": "못 묶은 설비 · 태그가 있습니다", "missing": b["missing"]})
                continue
            q0 = len(lines) + 1
            s_idx = len(stks) if tpl.get("stacker") is not None else None
            r = templates.instantiate(tpl, b, q0, s_idx, stacker.regs)
            if r["unbound"]:
                skipped.append({"part": ai, "why": "바꾸지 못한 자리: " + ", ".join(r["unbound"][:5])})
                continue
            tag = str((a.get("tags") or [{}])[0].get("name") or a.get("prefab")).split(" | ")[0]
            for ln in r["lines"]:
                ln["name"] = f"{tag} · {ln.get('name') or tpl['name']}"[:60]
            lines += r["lines"]
            if r["stacker"]:
                stks.append({**r["stacker"], "name": tag})
            inst.append({"template": tpl["id"], "version": tpl["version"], "anchor": a["i"], "anchor_key": a.get("key", ""), "name": tag,
                         "lines": list(range(q0, q0 + len(r["lines"]))), "base": r["lines"], "applied": time.strftime("%Y-%m-%d %H:%M")})
            done.append({"part": a["i"], "name": tag, "lines": len(r["lines"]), "side": b["side"]})
        if not done:
            return {"ok": False, "error": "입힌 것이 없습니다", "skipped": skipped}
        ui["templates"] = inst
        res = self._design_commit(scene, spec, [{"op": "set", "path": "lines", "value": lines}, {"op": "set", "path": "stackers", "value": stks},
                                                {"op": "set", "path": "ui", "value": ui}], f"템플릿 '{tpl['name']}'을(를) {len(done)}곳에")
        if not res.get("ok"):
            return {**res, "skipped": skipped}
        tpl["stats"] = {**(tpl.get("stats") or {}), "applied": int((tpl.get("stats") or {}).get("applied") or 0) + len(done)}
        templates.lib_save(DATA, tpl)
        return {"ok": True, "applied": done, "skipped": skipped}

    def template_status(self):
        """입힌 인스턴스마다: 입힌 뒤 줄이 고쳐졌는가(changed) · 그 줄들이 끝까지 간 횟수(done) — 고친 것이 돌고 있으면 템플릿에 반영할 만하다(learn update_id)"""
        import flowgen
        _scene, spec, _ctx = self._tpl_ctx()
        lines = spec.get("lines") or []
        out = []
        for it in (spec.get("ui") or {}).get("templates") or []:
            cur = [lines[q - 1] for q in it.get("lines") or [] if 1 <= q <= len(lines)]
            changed = json.dumps(cur, sort_keys=True, ensure_ascii=False) != json.dumps(it.get("base"), sort_keys=True, ensure_ascii=False)
            done = 0
            for q in it.get("lines") or []:
                try:
                    done += int(self._rt.plc.read(flowgen.seq_devs(q)["done"]) or 0)
                except Exception:  # noqa: BLE001
                    pass
            out.append({"template": it["template"], "version": it.get("version"), "name": it.get("name"), "lines": it.get("lines"), "changed": changed, "done": done,
                        "suggest": changed and done > 0})
        return {"ok": True, "instances": out}

    def _stacker_file(self):
        scene = (self._rt.mapping.get("scene") or "") if self._rt else ""
        return (DATA / "stackers" / (Path(scene).stem + ".json")) if scene else None

    def _stacker_save(self, norm=None, force=False):
        """칸 표를 파일로(앱을 다시 켜도 랙에 놓인 팔레트를 잊지 않게) — 바뀌었을 때만, 3초에 한 번. 처음 부를 때 PLC가 비어 있으면 파일에서 되살린다."""
        import stacker
        try:
            f = self._stacker_file()
            if not f:
                return
            if norm is None:
                ctx = self._part_ctx()
                norm = (ctx or {}).get("norm")
            sts = (norm or {}).get("stackers") or []
            if not sts:
                return
            now = time.time()
            if not force and now - getattr(self, "_stk_at", 0) < 3:
                return
            self._stk_at = now
            snap = {str(s): self._stacker_live(s, st["cells"]) for s, st in enumerate(sts)}
            if getattr(self, "_stk_restored", None) != str(f):        # 이 장면에서 처음: PLC가 비었으면 저장해 둔 칸 표를 되살린다
                self._stk_restored = str(f)
                if f.is_file() and all(not any(v["occ"]) for v in snap.values()):
                    old = json.loads(f.read_text(encoding="utf-8"))
                    for s, v in old.items():
                        s = int(s)
                        if s >= len(sts):
                            continue
                        R = stacker.regs(s)
                        for n, (o, t) in enumerate(zip(v.get("occ") or [], v.get("stamp") or []), 1):
                            if n <= sts[s]["cells"]:
                                self._rt.plc.write(R["occ"](n), int(o))
                                self._rt.plc.write(R["stamp"](n), int(t))
                        self._rt.plc.write(R["count"], int(v.get("count") or 0))
                        self._rt.plc.write(R["seq"], int(v.get("seq") or 0))
                    return
            keep = {s: {k: v[k] for k in ("occ", "stamp", "count", "seq")} for s, v in snap.items()}
            if keep != getattr(self, "_stk_last", None):
                self._stk_last = keep
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(json.dumps(keep, ensure_ascii=False), encoding="utf-8")
        except Exception:  # noqa: BLE001 — 칸 표 저장이 상황판을 멈추게 하지 않는다
            pass

    def _stacker_clear(self):
        """Factory IO가 장면을 처음 상태로 되돌렸다(랙이 빔) → 칸 표도 비운다"""
        import stacker
        try:
            ctx = self._part_ctx()
            for s, st in enumerate(((ctx or {}).get("norm") or {}).get("stackers") or []):
                R = stacker.regs(s)
                for n in range(1, st["cells"] + 1):
                    self._rt.plc.write(R["occ"](n), 0)
                    self._rt.plc.write(R["stamp"](n), 0)
                # 래더가 스캔마다 다시 계산하는 값(넣을 칸 store · 꺼낼 칸 pick · minseq)도 같이 비운다 — '처음부터 다시'는 래더를 세운 채 비우므로
                # 예전 꺼낼 칸이 남아 있으면 다시 도는 첫 스캔에 꺼내기 줄이 빈 랙에서 꺼내려고 시작해 영영 선다(2026-11-28)
                for k in ("count", "seq", "store_lock", "pick_lock", "store", "pick", "minseq"):
                    self._rt.plc.write(R[k], 0)
            # 일부러 비운 것이다 — 파일에서 되살리지 않는다(앱을 켠 뒤 처음 비우면 '_stacker_save'가 PLC가 빈 것을 보고 예전 칸 표를 되살렸다:
            # 랙은 비었는데 칸 표에는 팔레트가 있어, 크레인이 빈 칸에서 '꺼내' 도크에 아무것도 없는 채 출고 줄이 영영 기다렸다 — 2026-11-26)
            f = self._stacker_file()
            if f:
                self._stk_restored = str(f)
            self._stk_last = None
            self._stacker_save(force=True)
        except Exception:  # noqa: BLE001
            pass

    def equip_info(self):
        """설비 설정 창의 내용: 장면 설정(Emitter·Remover·센서) · 설비 루틴(푸셔·분류기·멈춤) · 분류 규칙(보낼 곳이 여럿) · 고를 수 있는 센서"""
        import flowgen
        import partinfo
        import routines
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        try:
            ctx = self._part_ctx()
            if not ctx:
                return {"ok": False, "error": "이 프로젝트에 이어진 Factory IO 장면이 없습니다 — Factory IO 화면 창의 [장면 파일 잇기]로 이어 주세요"}
            lay, st, spec = ctx["layout"], ctx["settings"], ctx["spec"] or {}
            parts = lay["parts"]
            by_key = {q["key"]: q for q in parts}
            names = {t["device"]: t["name"] for q in parts for t in q.get("tags") or [] if t.get("device")}
            plc = self._rt.plc

            def rd(d):
                try:
                    return plc.read(d)
                except Exception:  # noqa: BLE001
                    return 0
            sets = []
            for it in st["items"]:
                q = by_key.get(it["key"])
                sets.append({"id": it["id"], "kind": it["kind"], "name": it["name"], "prefab": it["prefab"], "part": q["i"] if q else None,
                             "group": (q or {}).get("group") or it["name"].split(" | ")[0], "rows": partinfo.setting_rows(it, st)})
            design = bool(ctx["norm"])
            saved = (spec.get("ui") or {}).get("routines") or {}
            rts = []
            for q in parts:
                k = routines.kind_of(q["prefab"])
                d = routines.defaults(q, lay) if k else None
                if not d:
                    continue
                opts = saved.get(q["key"]) or d
                live = False
                if q["key"] in saved:                         # 설계에 지금 들어 있는 그 줄을 읽는다 — AI·사용자가 줄을 직접 고쳤으면 기억해 둔 옵션과 다르다
                    ln = next((l for l in spec.get("lines") or [] if isinstance(l, dict) and l.get("name") == saved[q["key"]].get("line")), None)
                    try:
                        got = routines.opts_from_line(ln, saved[q["key"]], [s2["dev"] for s2 in routines.sensors(lay, q)]) if ln else None
                    except Exception:  # noqa: BLE001
                        got = None
                    if got:
                        live = any(got.get(k2) != saved[q["key"]].get(k2) for k2 in ("terms", "delay", "outs", "hold", "back", "rearm")) or bool(got.get("keep"))
                        opts = got
                keep_text = []
                for c in opts.get("keep") or []:
                    import sortcfg
                    keep_text.append(sortcfg.nice_text(c, names, spec))
                io = lambda tb: [{"dev": t["device"], "name": t["name"].split(" | ")[-1], "role": t.get("role") or ""} for t in q["tags"] if t.get("device") and t.get("table") == tb]      # noqa: E731,B023
                rts.append({"part": q["i"], "key": q["key"], "name": (q["tags"][0]["name"].split(" | ")[0] if q["tags"] else q["prefab"]), "prefab": q["prefab"], "kind": k[0], "kind_ko": k[1], "why": k[2],
                            "outs": io("outputs"), "ins": io("inputs"), "opts": opts, "saved": q["key"] in saved, "text": routines.describe(opts, names) if q["key"] in saved else "", "edited": live, "keep_text": keep_text,
                            "sens": [{k2: s2[k2] for k2 in ("dev", "name", "kind", "dist", "values") if k2 in s2} for s2 in routines.sensors(lay, q)[:60]]})
            lines = [l.get("name") or f"줄 {n}" for n, l in enumerate(spec.get("lines") or [], 1)]
            sorts = []
            for s, c in enumerate(self._sort_cfgs(spec)):
                if not c:
                    continue
                idx = [lines.index(tg["line"]) if tg.get("line") in lines else -1 for tg in c.get("targets") or []]
                rdr = str(c.get("reader") or "")
                alt = (c.get("alts") or {}).get(rdr)
                sorts.append({**{k2: c.get(k2) for k2 in ("name", "targets", "rules", "default", "alts", "reader")}, "s": s, "text": routines.sort_text(c, names),
                              "sent": [rd(flowgen.seq_devs(q2 + 1)["done"]) if q2 >= 0 else 0 for q2 in idx],
                              "last": (rd(alt["data"]) if alt and rd(alt["status"]) else rd(rdr)) if rdr else None, "now": rd(flowgen.sort_reg(s)),
                              "applied": True})
            nums = [s2 for s2 in routines.sensors(lay) if s2["kind"] == "num"]
            return {"ok": True, "scene": ctx["scene"], "design": design, "why": ctx["why"], "settings": sets, "routines": rts, "sorts": sorts, "lines": lines,
                    "nums": [{k2: s2[k2] for k2 in ("dev", "name", "values") if k2 in s2} for s2 in nums], "names": names}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    # ---------- 직접 위치 보정: 사용자가 Factory IO에서 설비를 손으로 옮기고, 앱(AI)이 무엇이 바뀌었는지 알아본다 ----------
    @staticmethod
    def _layout_snap(lay) -> dict:
        def nm(p):
            t = next((t["name"] for t in p.get("tags") or [] if t.get("name")), "")
            return p.get("group") or (t.split(" | ")[0] if " | " in t else t) or p.get("prefab") or "설비"
        return {p.get("key") or f"#{p['i']}": {"name": nm(p), "prefab": p.get("prefab"), "x": p["x"], "z": p["z"], "y": p.get("y") or 0,
                                              "fx": round(p.get("fx") or 0, 2), "fz": round(p.get("fz") or 0, 2), "i": p["i"]} for p in lay.get("parts") or []}

    @staticmethod
    def layout_diff(before: dict, after: dict) -> list[dict]:
        """두 배치(_layout_snap) → 바뀐 설비 [{kind moved|turned|added|removed, name, prefab, text, part}]"""
        compass = lambda fx, fz: "+x" if fx > 0.7 else "-x" if fx < -0.7 else "+z" if fz > 0.7 else "-z" if fz < -0.7 else "비스듬히"  # noqa: E731
        out = []
        for k, a in after.items():
            b = before.get(k)
            if not b:
                out.append({"kind": "added", "name": a["name"], "prefab": a["prefab"], "part": a["i"], "text": f"새로 놓음 — 자리 (x {a['x']}, z {a['z']})"})
                continue
            dx, dz, dy = round(a["x"] - b["x"], 3), round(a["z"] - b["z"], 3), round(a["y"] - b["y"], 3)
            turned = abs(a["fx"] - b["fx"]) > 0.3 or abs(a["fz"] - b["fz"]) > 0.3
            if abs(dx) < 0.05 and abs(dz) < 0.05 and abs(dy) < 0.05 and not turned:
                continue
            bits = []
            if abs(dx) >= 0.05 or abs(dz) >= 0.05:
                bits.append(f"(x {b['x']}, z {b['z']}) → (x {a['x']}, z {a['z']}) — x {dx:+.2f} m, z {dz:+.2f} m")
            if abs(dy) >= 0.05:
                bits.append(f"높이 {dy:+.2f} m")
            if turned:
                bits.append(f"방향 {compass(b['fx'], b['fz'])} → {compass(a['fx'], a['fz'])}")
            out.append({"kind": "turned" if turned and len(bits) == 1 else "moved", "name": a["name"], "prefab": a["prefab"], "part": a["i"], "text": " · ".join(bits)})
        for k, b in before.items():
            if k not in after:
                out.append({"kind": "removed", "name": b["name"], "prefab": b["prefab"], "part": None, "text": f"뺌 — 있던 자리 (x {b['x']}, z {b['z']})"})
        return out

    def manual_fix_begin(self):
        """[직접 위치 보정] — Factory IO를 멈추고(편집할 수 있게) 그 창을 앞으로 가져온다. 지금 배치를 기억해 두었다가 manual_fix_end가 견준다.
        그동안 앱의 자동 고치기·AI는 쉰다(_agent_hold). 사용자는 Factory IO에서 설비를 옮긴 뒤 **Ctrl+S로 저장**하고 앱으로 돌아와 같은 단추를 다시 누른다."""
        from gxw_ladder import factoryio, fioview
        scene = (self._rt.mapping.get("scene") or "") if self._loaded and self._rt else ""
        if not scene or not Path(scene).is_file():
            return {"ok": False, "error": "이 프로젝트에 이어진 Factory IO 장면이 없습니다"}
        halted = self._halt_agent()                           # 하는 중인 AI는 앱이 멈춘다(사용자: "직접 위치 보정 하면 알아서 멈추게 — 일일이 두 번 누르게 만들지 말고")
        try:
            snap = self._layout_snap(factoryio.read_layout(scene))
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"장면 파일을 읽지 못했습니다 ({type(e).__name__}: {e})"}
        self._manual = {"scene": scene, "mtime": Path(scene).stat().st_mtime, "snap": snap, "at": time.time()}
        self._agent_hold = time.time() + 3600
        stopped = focused = False
        try:
            r = self.fio_control("run", False)                # 실행을 멈춘다 = 편집 모드(장면이 처음 상태로 돌아간다)
            stopped = bool(isinstance(r, dict) and r.get("ok"))
        except Exception:  # noqa: BLE001
            pass
        try:
            w = fioview.find_window()
            focused = bool(w and fioview.focus(w["hwnd"]))
        except Exception:  # noqa: BLE001
            pass
        return {"ok": True, "stopped": stopped, "focused": focused, "scene": Path(scene).name, "halted": halted}

    def _halt_agent(self):
        """도구를 쥔 AI가 하는 중이면 멈춘다 → 멈췄으면 True(사용자가 공장을 직접 만지려 할 때 [멈추기]를 따로 누르지 않게)"""
        team, hit = getattr(self, "_team", None), False
        if team is not None and team.any_running():
            try:
                team.stop()
                hit = True
            except Exception:  # noqa: BLE001
                pass
        a = getattr(self, "_agent", None)
        if not a or a.state not in ("starting", "running"):
            return hit
        try:
            a.halt()
        except Exception:  # noqa: BLE001
            pass
        if a.state in ("starting", "running"):
            a.state = "stopped"
        return True

    def manual_fix_end(self, force=False):
        """보정 끝 — 장면 파일을 다시 읽어 바뀐 설비를 알아낸다 → {ok, changes[...], text(AI에게 줄 글)} | {ok False, need_save}(Factory IO에서 저장을 안 했다).
        Factory IO를 다시 실행시키고 앱의 쉼을 푼다. force = 저장하지 않았어도 끝낸다(바뀐 것 없음으로)."""
        from gxw_ladder import factoryio
        m = getattr(self, "_manual", None)
        if not m:
            return {"ok": False, "error": "보정을 시작하지 않았습니다"}
        scene = m["scene"]
        saved = Path(scene).is_file() and Path(scene).stat().st_mtime != m["mtime"]
        if not saved and not force:
            return {"ok": False, "need_save": True,
                    "error": "장면 파일이 그대로입니다 — Factory IO에서 Ctrl+S로 저장한 뒤 다시 누르세요(저장해야 앱이 바뀐 자리를 읽습니다)"}
        try:
            after = self._layout_snap(factoryio.read_layout(scene))
            changes = self.layout_diff(m["snap"], after)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"장면 파일을 읽지 못했습니다 ({type(e).__name__}: {e})"}
        self._manual = None
        self._agent_hold = 0
        self._part_cache = self._qa_cache = None
        self._struct_seen(scene)                              # 이 변화는 아래 글로 AI에게 간다 — 구조 바뀜 알림을 또 내지 않게
        self._struct_pending = None
        ran = False
        try:
            r = self.fio_control("run", True)
            ran = bool(isinstance(r, dict) and r.get("ok"))
        except Exception:  # noqa: BLE001
            pass
        text = ""
        if changes:
            text = ("사용자가 방금 Factory IO에서 설비를 **직접 손으로 고치고 저장했다**. 앱이 장면 파일을 앞뒤로 견줘 찾은 바뀐 것(좌표는 m):\n"
                    + "\n".join(f"- {c['name']} ({c['prefab']}): {c['text']}" for c in changes[:30])
                    + "\n\n할 일: ⓪ **지금 설계를 바뀐 배치에 맞춘다** — 사용자가 다듬은 설계(분류·시간·손본 단계)를 버리지 말 것. 처음부터 다시(gxw_flow_rebuild)는 사용자가 원하거나 예전 흐름이 거의 안 맞을 때만 "
                      "① 이 변화가 흐름·센서·타이밍에 무엇을 바꾸는지 본다(gxw_layout으로 곁의 설비, 필요하면 gxw_views·gxw_gaps·gxw_align) "
                      "② 설계가 그대로 맞는지 처음부터 돌려 확인한다(센서를 옮겼으면 그 센서를 기다리는 단계, 설비를 옮겼으면 그 설비의 시간 값) "
                      "③ 맞춰야 할 것만 고친다. **사용자가 옮긴 자리는 되돌리지 않는다** — 문제가 보이면 고치지 말고 왜 그런지와 어디로 얼마나 옮기면 좋은지를 보고에 적어 사용자와 의논한다. "
                      "보고에는 사용자의 보정이 무엇을 낫게 했는지·아직 걸리는 것이 무엇인지를 적는다.")
        return {"ok": True, "changes": changes, "text": text, "ran": ran, "saved": saved}

    # ---------- QA 배치도: 공정 흐름 선 · 설비를 끌어 옮겨 흐름 바꾸기 (web/moveflow.js) ----------
    @staticmethod
    def _carrier_of(parts, i):
        """센서·작은 설비 i가 놓인 컨베이어(가장 가까운 것, 1.1 m 안) — 없으면 None. 컨베이어·큰 설비 자신이면 그대로."""
        import math
        p = parts[i]
        if p["kind"] == "conveyor" or re.search(r"Turntable|Sorter|Transfer|Elevator|MachiningCenter|Crane", p["prefab"]):
            return i
        best = None
        for q in parts:
            if q["kind"] != "conveyor" or abs((q.get("y") or 0) - (p.get("y") or 0)) > 2.0:
                continue
            dx, dz = p["x"] - q["x"], p["z"] - q["z"]
            h = (q.get("len") or 0) / 2
            al = max(-h, min(h, dx * q["fx"] + dz * q["fz"]))
            d = math.hypot(dx - al * q["fx"], dz - al * q["fz"])
            if d <= 1.1 and (best is None or d < best[0]):
                best = (d, q["i"])
        return best[1] if best else None

    def flow_lines(self):
        """설계의 줄마다 부품이 타고 가는 설비의 차례 → {lines[{name, line, parts[설비 번호 …], user}]} — 배치도가 그 컨베이어들의 축을 따라 흐름 선을 그린다(설비를 옮기면 따라간다).
        차례 = 단계마다 (그 단계가 켜는 컨베이어·턴테이블·분류기 → 기다리는 센서가 놓인 컨베이어), 같은 설비는 한 번만. 센서 자리로 꺾지 않는다(사용자: "흐름이 너무 난잡한데").
        사용자가 흐름을 고쳐 두었으면(설계의 ui.flows[줄 이름] = 설비 key들 — flow_edit_apply) 그것이 먼저다."""
        import flowgen
        ctx = self._part_ctx() if self._loaded and self._rt else None
        if not ctx or not ctx["norm"]:
            return {"ok": False, "error": (ctx or {}).get("why") or "이 프로젝트에 이어진 공정 설계가 없습니다"}
        return {"ok": True, "lines": self._design_flow(ctx["layout"]["parts"], ctx["norm"], ((ctx["spec"] or {}).get("ui") or {}).get("flows") or {})}

    # ---------- 재료 흐름(matflow.py) — Emitter가 내는 재료마다의 길 · 집게(결합/싣기) · 분류 · 창고 적재 · 사용자가 그은 선 ----------
    def _mat_path(self, path=None):
        return path or ((self._rt.mapping.get("scene") or "") if self._rt else "")

    def mat_flow(self, path=None):
        """→ {ok, path, materials, nodes, links, text} — QA 배치도와 래더 만들기 창 배치도가 같이 쓴다(장면 파일 + data/mflow/<장면>.json)"""
        import matflow
        from gxw_ladder import factoryio
        path = self._mat_path(path)
        if not path:
            return {"ok": False, "error": "어느 장면인지 모릅니다 — 장면을 먼저 이으세요"}
        try:
            lay = factoryio.read_layout(path)
            st = factoryio.read_settings(path)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"장면을 읽지 못했습니다: {e}"}
        cfg = matflow.load_cfg(DATA, path)
        res = matflow.build(lay, st, cfg)
        wh = self._mat_wh(path, res)
        return {"ok": True, "path": str(path), **res, "cfg": cfg, "stamp": self.mat_flow_stamp(path), "wh": wh and {k: v for k, v in wh.items() if k != "cfg"}}

    def _mat_wh(self, path, res):
        """설계의 창고 분류 지점(RFID 등으로 크레인을 나누는 곳 — whstore.info) — 열린 프로젝트의 장면일 때만. 없으면 None"""
        import whstore
        try:
            if not (self._loaded and self._rt) or str(self._rt.mapping.get("scene") or "") != str(path):
                return None
            scene, spec = self._design()
            ctx = self._part_ctx() if scene else None
            if not scene or not ctx:
                return None
            parts = ctx["layout"]["parts"]
            by = {p.get("key"): p for p in parts if p.get("key")}
            cranes = [{"key": pl["key"], "name": pl["name"], "devs": {t.get("device") for t in (by.get(pl["key"]) or {}).get("tags") or [] if t.get("device")}}
                      for pl in res.get("places") or [] if pl.get("kind") == "store"]
            names = {t["device"]: t["name"] for x in parts for t in x.get("tags") or [] if t.get("device")}
            return whstore.info(spec, cranes, names)
        except Exception:  # noqa: BLE001 — 흐름도는 이것 없이도 그린다
            return None

    def mat_store_sync(self, path=None):
        """흐름도에서 고른 '적재할 창고'를 설계의 창고 분류 지점(RFID로 크레인을 나누는 곳)에 앱이 바로 넣는다(whstore.plan — 래더 다시 · 되돌리기 가능).
        (사용자: "중간에 rfid로 warehouse 적재위치를 다르게 하는 부분도 있는데 그것도 앱이 자동으로 처리하게")
        → {ok, kind: "none"|"direct"|"ai", text | why·ask, flow(다시 읽은 흐름)}"""
        import matflow
        import whstore
        from gxw_ladder import factoryio
        path = self._mat_path(path)
        if not (self._loaded and self._rt) or str(self._rt.mapping.get("scene") or "") != str(path):
            return {"ok": False, "error": "이 장면의 프로젝트를 열어야 공정에 넣을 수 있습니다"}
        a = getattr(self, "_agent", None)
        if a and a.state in ("starting", "running"):
            return {"ok": True, "kind": "ai", "why": "AI가 공장을 고치는 중이라 앱이 설계를 바로 바꾸지 않았습니다", "ask": "", "busy": True}
        scene, spec = self._design()
        if not scene:
            return {"ok": False, "error": spec}
        try:
            res = matflow.build(factoryio.read_layout(path), factoryio.read_settings(path), matflow.load_cfg(DATA, path))
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"장면을 읽지 못했습니다: {e}"}
        inf = self._mat_wh(path, res)
        keys = {pl["key"] for pl in res.get("places") or [] if pl.get("kind") == "store"} | {"none"}
        cfg = matflow.load_cfg(DATA, path)
        wants = [{"color": (re.match(r"(Blue|Green|Metal) ", str(it)) or [None, None])[1], "want": ch["@store"]}      # 재료 이름의 색(비전 값 1~3 · 4~6 · 7~9) — 색 없는 재료(팔레트)는 None
                 for iv in (cfg.get("item_routes") or {}).values() for it, ch in (iv or {}).items() if isinstance(ch, dict) and ch.get("@store") in keys]
        try:
            p = whstore.plan(spec, inf, wants)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        if p["kind"] != "direct":
            return {"ok": True, **p}
        r = self._design_commit(scene, spec, p["ops"], p["text"])
        if not r.get("ok"):
            return r
        return {"ok": True, "kind": "direct", "text": p["text"], "flow": self.mat_flow(path)}

    def mat_keep_running(self, path=None):
        """흐름도에 걸친 컨베이어·분류기 구동 가운데 아무 데서도 켜지 않는 것을 늘 돌게(cont_outs) — 래더를 다시 만들어 넣는다(되돌리기 가능).
        래더를 만드는 모든 길(scenegen.enforce)도 같은 것을 지킨다. → {ok, added[글]}"""
        import matflow
        from gxw_ladder import factoryio
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            return {"ok": False, "error": spec}
        path = self._mat_path(path)
        try:
            lay = (self._part_ctx() or {}).get("layout") or factoryio.read_layout(path)
            ids = matflow.flow_parts(factoryio.read_layout(path), factoryio.read_settings(path), matflow.load_cfg(DATA, path))
            ops, added = matflow.keep_running_ops(spec, lay, ids)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}
        if not ops:
            return {"ok": True, "added": []}
        r = self._design_commit(scene, spec, ops, "흐름도의 컨베이어·분류기를 늘 돌게: " + ", ".join(added[:8]))
        return {**r, "added": added}

    def mat_flow_stamp(self, path=None):
        """재료 흐름 설정 파일의 시각 — 화면이 다른 곳(다른 배치도·다른 창)에서 바뀐 것을 알아채 다시 읽는다"""
        import matflow
        try:
            return matflow.cfg_path(DATA, self._mat_path(path)).stat().st_mtime
        except OSError:
            return 0

    def mat_flow_set(self, path, cfg):
        """사용자가 그은 선·고른 동작을 저장하고 다시 계산 — cfg {links[{a, b}](설비 key), ops{key: 동작}}"""
        import matflow
        path = self._mat_path(path)
        if not path:
            return {"ok": False, "error": "어느 장면인지 모릅니다"}
        matflow.save_cfg(DATA, path, cfg or {})
        return self.mat_flow(path)

    def mat_emitter_apply(self, path, key, values=None):
        """흐름도에서 고른 Emitter 하나를 세부 조정해 장면 파일에 넣는다(백업) — 바꿔 둔 재료(cfg.items[key]) + values{MinTimeToEmit, MaxTimeToEmit, UpTo,
        RandomPartPosition, RandomPartOrientation}. Factory IO는 다시 열어야 먹는다(화면이 새로 고침)."""
        import matflow
        from gxw_ladder import factoryio
        path = self._mat_path(path)
        if not path:
            return {"ok": False, "error": "어느 장면인지 모릅니다"}
        cfg = matflow.load_cfg(DATA, path)
        plan = (cfg.get("items") or {}).get(key)
        try:
            st = factoryio.read_settings(path)
            it = next((x for x in st["items"] if x["kind"] == "emitter" and x.get("key") == key), None)
            if not it:
                return {"ok": False, "error": "장면에서 이 Emitter를 찾지 못했습니다"}
            why = "흐름도에서 Emitter를 세부 조정"
            ch = [{"id": it["id"], "field": f, "value": v, "why": why} for f, v in (values or {}).items()
                  if f in ("MinTimeToEmit", "MaxTimeToEmit", "UpTo", "RandomPartPosition", "RandomPartOrientation")]
            if plan:
                ch += [{"id": it["id"], "field": "Parts", "value": plan.get("parts") or ["None"], "why": why},
                       {"id": it["id"], "field": "Bases", "value": plan.get("bases") or ["None"], "why": why}]
            clean = factoryio.clean_setting_changes(st, ch)
            if not clean and not plan:
                return {"ok": False, "error": "바꿀 값이 없습니다 (지금 장면과 같거나 범위를 벗어남)"}
            w = factoryio.write_settings(path, clean) if clean else {"changed": 0, "backup": None, "path": str(path)}
        except (OSError, ValueError) as e:
            return {"ok": False, "error": str(e)}
        if any(f in (values or {}) for f in ("MinTimeToEmit", "MaxTimeToEmit")):     # 사용자가 간격을 정함 → 자동 맞추기가 덮지 않게 잠금
            cfg["locked"] = list(dict.fromkeys(list(cfg.get("locked") or []) + [key]))
            matflow.save_cfg(DATA, path, cfg)
        if plan:
            cfg["items"].pop(key, None)
            matflow.save_cfg(DATA, path, cfg)
        self._part_cache = self._qa_cache = None
        return {**self.mat_flow(path), "scene": {"changed": w.get("changed"), "backup": w.get("backup"), "path": w.get("path")}, "wrote": bool(clean),
                "changes": [{k: v for k, v in c.items() if k != "key"} for c in clean]}

    def scene_spec_flow(self, path, spec):
        """공정 설계 창: 지금 설계(화면의 SC.spec — AI가 고친 것 포함)를 줄마다 타고 가는 설비의 차례로 → 배치도의 색 선(flow_lines와 같은 규칙)"""
        import flowgen
        from gxw_ladder import factoryio
        import flowrules
        try:
            sc = factoryio.read_scene(path)
            lay = factoryio.read_layout(path, sc)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}
        c = flowrules.check(spec or {}, lay)                  # 끊김 점검은 설계 검사에 걸려도 한다
        cont = {"issues": c["issues"], "can_fix": bool(flowrules.continuous_ops(spec or {}, lay)[0])}
        try:
            norm = flowgen.normalize(spec or {}, sc)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e), "cont": cont}
        return {"ok": True, "lines": self._design_flow(lay["parts"], norm, ((spec or {}).get("ui") or {}).get("flows") or {}), "cont": cont}

    def scene_spec_continuous(self, path, spec):
        """래더 만들기 창의 [끊김 없이 돌게 고치기] — AI 없이: 연속 투입 켜기 + 흐르기만 하는 컨베이어를 늘 돌게(flowrules). → {ok, spec, did}"""
        import flowauto
        import flowrules
        from gxw_ladder import factoryio
        try:
            sc = factoryio.read_scene(path)
            ops, did = flowrules.continuous_ops(spec or {}, factoryio.read_layout(path, sc))
            return {"ok": True, "spec": flowauto.apply_ops(spec or {}, ops), "did": did}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def scene_spec_station(self, path, spec, name=None):
        """래더 만들기 창: 조립 스테이션을 표준 조립 줄로(AI 없이 — flowrules.apply_station). name이 없으면 기본을 안 지키는 스테이션 모두 → {ok, spec, did}"""
        import flowrules
        from gxw_ladder import factoryio
        try:
            sc = factoryio.read_scene(path)
            lay = factoryio.read_layout(path, sc)
            if not name:                                     # 설비의 목적대로 한 번에(조립 스테이션 · 옮겨 싣기 · 흐름의 벨트 · 연속 투입)
                new, did = flowrules.unit_setup(spec or {}, lay, float(self._settings.get().get("fio_speed", 4) or 1))
                return {"ok": True, "spec": new, "did": did}
            new, did = flowrules.apply_station(spec or {}, lay, name)
            return {"ok": True, "spec": new, "did": did}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def design_station_apply(self, name=None):
        """열린 프로젝트의 설계에서 조립 스테이션을 표준 조립 줄로 바꾸고 래더를 다시 만든다(되돌리기에 쌓임) — AI 도구 gxw_station"""
        import flowrules
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            return {"ok": False, "error": spec}
        lay = (self._part_ctx() or {}).get("layout") or {"parts": []}
        names = [name] if name else [i["station"] for i in flowrules.station_issues(spec, lay)]
        if not names:
            return {"ok": True, "did": [], "note": "조립 스테이션이 이미 기본 순서를 지킵니다"}
        new, did = spec, []
        try:
            for n in names:
                new, d = flowrules.apply_station(new, lay, n)
                did += d
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        ops = [{"op": "set", "path": k, "value": new.get(k)} for k in ("start", "steps", "lines") if new.get(k) != spec.get(k)]
        r = self._design_commit(scene, spec, ops, "조립 스테이션을 표준 순서로: " + " · ".join(did))
        return {**r, "did": did}

    def design_rebuild(self):
        """구조가 바뀌었다(설비를 옮김·넣음·뺌) → 바뀐 배치에서 흐름을 처음부터 다시 잡아 래더까지(flowauto.rebuild — 앱 표준, AI 없이). 되돌리기에 쌓인다.
        먼저 장면에 없어진 장치를 매핑·설계에서 치운다(_heal_scene)."""
        import flowauto
        from gxw_ladder import factoryio
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            scene = (self._rt.mapping.get("scene") or "") if self._rt else ""
            spec = self._spec_load(scene) if scene else None
            if not scene:
                return {"ok": False, "error": "이 프로젝트에 이어진 장면이 없습니다"}
        healed = self._heal_scene()
        try:
            sc = factoryio.read_scene(scene)
            new, did = flowauto.rebuild(sc, factoryio.read_layout(scene, sc), spec or {}, float(self._settings.get().get("fio_speed", 4) or 1))
        except (ValueError, OSError) as e:
            return {"ok": False, "error": str(e)}
        old = spec or {}
        ops = [{"op": "set", "path": k, "value": v} for k, v in new.items()]
        for k, v in old.items():                              # 새 설계에 없는 열쇠는 비운다(예전 줄·규칙이 남지 않게)
            if k not in new and k != "ui":
                ops.append({"op": "set", "path": k, "value": [] if isinstance(v, list) else ({} if isinstance(v, dict) else ("" if isinstance(v, str) else False))})
        r = self._design_commit(scene, old, ops, "구조가 바뀌어 흐름을 처음부터 다시: " + " · ".join(did))
        if healed:
            did.insert(0, "장면에 없어진 장치를 치움: " + ", ".join(healed[:10]))
        self._struct_seen(scene)
        return {**r, "did": did}

    def _struct_seen(self, scene):
        """지금 장면 파일의 배치를 '본 것'으로 적어 둔다 — 그 뒤에 바뀌면 qa_state가 알린다"""
        from gxw_ladder import factoryio
        try:
            self._struct = {"scene": str(scene), "mtime": Path(scene).stat().st_mtime, "snap": self._layout_snap(factoryio.read_layout(scene))}
        except Exception:  # noqa: BLE001
            self._struct = None

    def _struct_check(self):
        """QA 중 장면 파일의 배치가 바뀌었는가(Factory IO에서 저장 · 직접 보정 · 설비 옮기기 · 넣기) → {id, n, text(AI에게)} | None. 한 번 바뀐 것은 한 번만 알린다."""
        from gxw_ladder import factoryio
        scene = (self._rt.mapping.get("scene") or "") if self._rt else ""
        if not scene or not Path(scene).is_file():
            return None
        st = getattr(self, "_struct", None)
        if not st or st.get("scene") != scene:
            self._struct_seen(scene)
            return None
        mt = Path(scene).stat().st_mtime
        if mt == st["mtime"]:
            return getattr(self, "_struct_pending", None)
        try:
            after = self._layout_snap(factoryio.read_layout(scene))
            changes = self.layout_diff(st["snap"], after)
        except Exception:  # noqa: BLE001
            return None
        self._struct = {"scene": scene, "mtime": mt, "snap": after}
        if not changes:
            return getattr(self, "_struct_pending", None)
        text = ("공장의 **구조가 바뀌었다**(장면 파일의 설비 배치 — 사용자가 옮기거나 넣거나 뺐다). 바뀐 것(좌표 m):\n"
                + "\n".join(f"- {c['name']} ({c['prefab']}): {c['text']}" for c in changes[:30])
                + "\n\n할 일: ① **지금 설계를 바뀐 배치에 맞춘다**(gxw_design_get · gxw_units로 바뀐 설비·센서가 걸린 단계만 찾아 gxw_design_apply) — 사용자가 다듬은 설계(분류 기준·시간·손본 단계)는 버리지 않는다. 처음부터 다시(gxw_flow_rebuild)는 사용자가 원하거나 예전 흐름이 거의 안 맞을 때만 "
                  "② gxw_units로 설비마다 할 일이 맞는지 보고 unused·fix인 것을 잇는다 ③ gxw_start로 처음부터 돌려 끝까지 가는지 확인하고, 문제가 보이면 그 자리부터 고친다(지켜보기만 하지 않는다) "
                  "④ 사용자가 옮긴 설비는 되돌리지 않는다 ⑤ 보고: 다시 잡은 흐름 · 고친 것 · 아직 걸리는 것.")
        self._struct_pending = {"id": f"{int(mt)}", "n": len(changes), "text": text}
        return self._struct_pending

    def design_crane_apply(self, name):
        """스태커 크레인의 넣기·꺼내기 줄에서 크레인을 쓰는 단계만 표준 순서로(flowrules.crane_restep — 앞·뒤·시작 조건은 그대로, 래더 다시 · 되돌리기) — AI 도구 gxw_crane"""
        import flowrules
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            return {"ok": False, "error": spec}
        lay = (self._part_ctx() or {}).get("layout") or {"parts": []}
        try:
            new, did = flowrules.crane_restep(spec, lay, str(name))
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        ops = [{"op": "set", "path": k, "value": new.get(k)} for k in ("start", "steps", "lines", "rules", "stackers", "sorts") if new.get(k) != spec.get(k)]
        if not ops:
            return {"ok": True, "did": [], "note": "이미 표준 순서입니다"}
        r = self._design_commit(scene, spec, ops, f"크레인 '{name}'의 넣기·꺼내기를 표준 순서로")
        return {**r, "did": did}

    def design_crane_ship_apply(self, name, dest=""):
        """크레인 꺼내기 줄의 출하 길(크레인 동작 뒤)을 앱의 표준 단계로(flowrules.ship_apply — 도크에서 맞닿은 컨베이어·턴테이블을 따라 Remover까지) — AI 도구 gxw_crane ship"""
        import flowrules
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            return {"ok": False, "error": spec}
        lay = (self._part_ctx() or {}).get("layout") or {"parts": []}
        try:
            new, did = flowrules.ship_apply(spec, lay, str(name), str(dest or ""))
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        ops = [{"op": "set", "path": "lines", "value": new.get("lines")}] if new.get("lines") != spec.get("lines") else []
        if not ops:
            return {"ok": True, "did": [], "note": "이미 표준 단계입니다"}
        r = self._design_commit(scene, spec, ops, f"크레인 '{name}'의 출하 길을 표준 단계로")
        return {**r, "did": did}

    def design_shared_lock(self, pairs=None, unlock=False):
        """같은 설비를 쓰는데 서로를 보지 않는 줄 쌍에 구역 잠금을 넣고 래더를 다시 만든다(flowrules.shared_lock — 되돌리기 가능) — AI 도구 gxw_shared"""
        import flowrules
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            return {"ok": False, "error": spec}
        lay = (self._part_ctx() or {}).get("layout") or {"parts": []}
        try:
            ps = [tuple(int(v) for v in p[:2]) for p in pairs] if pairs else None
            new, did = (flowrules.shared_refine(spec, lay, ps) if unlock == "refine" else flowrules.shared_unlock(spec, lay, ps or []) if unlock else flowrules.shared_lock(spec, lay, ps))
        except (ValueError, TypeError) as e:
            return {"ok": False, "error": str(e)}
        ops = [{"op": "set", "path": k, "value": new.get(k)} for k in ("lines", "rules", "sorts", "stackers", "ui") if new.get(k) != spec.get(k)]
        if not ops:
            return {"ok": True, "did": [], "note": "넣을 잠금이 없습니다(같은 설비를 쓰는 줄은 이미 서로를 보거나, 설비 하나만 겹쳐 앱이 넣지 않았습니다 — pairs로 짚으세요)"}
        r = self._design_commit(scene, spec, ops, ("통째 잠금을 구간 잠금으로: " if unlock == "refine" else "구간 잠금을 뺌: " if unlock else "같은 설비를 쓰는 줄 사이에 구간 잠금: ") + " / ".join(d.split(":")[0] for d in did))
        return {**r, "did": did}

    def design_block_sensors(self, req=None):
        """구간 센서(blocksense — AI 도구 gxw_block_sensors): 입고·출고가 같은 길을 더 촘촘히 나눠 쓰게 센서를 더 놓고 · 옮기고 · 감지 거리를 맞춘다.
        req = {} 찾기만 | {apply: true, ids?, test?}(장면 파일에 — test면 '(센서 조정 시험)' 사본에만; 원본이면 백업 + I/O 매핑에 새 장치 → need_reopen)
        | {use: true}(이미 있는 센서로 단계를 나누고 구간 잠금을 다시 맞춤 — 래더 다시 · 되돌리기)."""
        import shutil
        import agenttools
        import blocksense
        import flowrules
        from gxw_ladder import factoryio
        req = req if isinstance(req, dict) else {}
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            return {"ok": False, "error": spec}
        try:
            lay = (self._part_ctx() or {}).get("layout") or factoryio.read_layout(scene)

            found = blocksense.plan(spec, lay, factoryio.read_settings(scene))
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"센서를 살피지 못했습니다 ({type(e).__name__}: {e})"}
        out = {"ok": True, "found": found, "text": blocksense.text(found)}
        if req.get("apply"):
            ops = blocksense.scene_ops(found, req.get("ids"))
            if not (ops["add"] or ops["move"] or ops["range"]):
                return {**out, "note": "앱이 넣을 수 있는 것이 없습니다", "skipped": ops["skipped"]}
            if not req.get("test") and not self._settings.get().get("scene_install_ok", True):
                return {"ok": False, "error": INSTALL_BLOCKED}
            try:
                path = scene
                if req.get("test"):
                    path = str(Path(scene).with_name(Path(scene).stem + " (센서 조정 시험).factoryio"))
                    shutil.copyfile(scene, path)
                done = {"added": [], "moved": 0, "ranged": 0, "path": path}
                if ops["add"]:
                    r = factoryio.add_parts(path, ops["add"])
                    done["added"] = [{"name": (a.get("names") or [""])[0], "x": a.get("x"), "z": a.get("z"), "devices": [t.get("device") for t in a.get("tags") or []]} for a in r.get("added") or []]
                    done["backup"] = r.get("backup")
                if ops["move"]:
                    done["moved"] = agenttools.move_parts(path, ops["move"]).get("changed", 0)
                if ops["range"]:
                    ch = factoryio.clean_setting_changes(factoryio.read_settings(path), ops["range"])
                    done["ranged"] = len(factoryio.write_settings(path, ch).get("changed") or ch) if ch else 0
            except (ValueError, OSError) as e:
                return {"ok": False, "error": f"장면 파일을 고치지 못했습니다 ({e})"}
            out["scene"] = done
            out["skipped"] = ops["skipped"]
            if req.get("test"):
                out["note"] = "사본 장면에만 넣었습니다 — Factory IO에서 그 사본이 열리는지 본 뒤 test 없이 다시."
                return out
            m = self.project_set_scene(scene, True) if ops["add"] else {"ok": True}      # 새 센서를 이 프로젝트의 I/O에
            self._qa_cache = self._part_cache = self._need_cache = self._missing_cache = None
            out["need_reopen"] = True
            out["note"] = ("장면 파일에 넣었습니다 — Factory IO를 다시 열어야 보입니다(gxw_fio_refresh). 그다음 use: true로 새 센서에서 단계를 나누고 구간 잠금을 다시 맞춥니다."
                           + ("" if m.get("ok") else " I/O 매핑을 고치지 못했습니다: " + str(m.get("error") or "")))
            return out
        if req.get("use"):
            lay = factoryio.read_layout(scene)
            ctx = (self._part_ctx() or {}).get("layout")
            lay = ctx or lay
            new, did = blocksense.use_sensors(spec, lay)
            new, d2 = flowrules.shared_lock(new, lay)
            ops = [{"op": "set", "path": k, "value": new.get(k)} for k in ("steps", "lines", "rules", "sorts", "stackers", "ui") if new.get(k) != spec.get(k)]
            if not ops:
                return {**out, "did": [], "note": "나눌 단계가 없습니다(같이 쓰는 길의 센서를 이미 다 쓰고 있습니다)"}
            r = self._design_commit(scene, spec, ops, "구간 센서로 단계를 나눔: " + " / ".join(d.split(" — ")[0] for d in did)[:160])
            return {**out, **r, "did": did + d2}
        return out
    def design_unit_apply(self, name):
        """설비 하나만 표준대로 잇고 래더를 다시 만든다(flowrules.apply_unit) — AI 도구 gxw_units"""
        import flowrules
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            return {"ok": False, "error": spec}
        lay = (self._part_ctx() or {}).get("layout") or {"parts": []}
        try:
            new, did = flowrules.apply_unit(spec, lay, str(name), float(self._settings.get().get("fio_speed", 4) or 1))
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        ops = [{"op": "set", "path": k, "value": new.get(k)} for k in ("start", "steps", "lines", "rules", "stackers") if new.get(k) != spec.get(k)]
        if not ops:
            return {"ok": True, "did": [], "note": "이미 표준대로입니다"}
        r = self._design_commit(scene, spec, ops, f"설비 '{name}'을 표준대로: " + " · ".join(did))
        return {**r, "did": did}

    def design_units_apply(self):
        """열린 프로젝트의 설계를 설비의 목적대로 한 번에 맞춘다(flowrules.unit_setup — 조립 스테이션 · 옮겨 싣기 · 흐름의 벨트 · 연속 투입) → 래더 다시(되돌리기에 쌓임)"""
        import flowrules
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            return {"ok": False, "error": spec}
        lay = (self._part_ctx() or {}).get("layout") or {"parts": []}
        try:
            new, did = flowrules.unit_setup(spec, lay, float(self._settings.get().get("fio_speed", 4) or 1))
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        if not did:
            return {"ok": True, "did": [], "note": "설비가 이미 목적대로 이어져 있습니다"}
        ops = [{"op": "set", "path": k, "value": new.get(k)} for k in ("start", "steps", "lines", "rules", "cont_outs", "feed_cont", "stackers") if new.get(k) != spec.get(k)]
        r = self._design_commit(scene, spec, ops, "설비의 목적대로: " + " · ".join(did))
        return {**r, "did": did}

    def design_continuous_apply(self):
        """열린 프로젝트의 설계에 같은 고침을 넣고 래더를 다시 만든다(되돌리기에 쌓임) — 화면·AI 도구 gxw_continuity가 부른다"""
        import flowrules
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            return {"ok": False, "error": spec}
        ctx = self._part_ctx()
        ops, did = flowrules.continuous_ops(spec, (ctx or {}).get("layout") or {"parts": []})
        if not ops:
            return {"ok": True, "did": [], "note": "AI 없이 고칠 것이 없습니다"}
        r = self._design_commit(scene, spec, ops, "끊김 없이 돌게: " + " · ".join(did))
        return {**r, "did": did}

    @classmethod
    def _design_flow(cls, parts, norm, saved):
        import flowgen
        by_dev = {t["device"]: q["i"] for q in parts for t in q.get("tags") or [] if t.get("device")}
        by_key = {q["key"]: q["i"] for q in parts if q.get("key")}
        out = []
        for n, sq in enumerate([norm] + list(norm.get("lines") or [])):
            name = "본 흐름" if n == 0 else (sq.get("name") or f"병렬 줄 {n}")
            seq = []

            def add(i):
                c = cls._carrier_of(parts, i) if i is not None else None
                if c is not None and c not in seq:
                    seq.append(c)
            start = sq.get("start") or next(iter(flowgen.cond_devs(sq.get("start_when"))), "")
            add(by_dev.get(start))
            for st in sq["steps"]:
                conv = [by_dev[d] for d in st["outs"] if d in by_dev and cls._carrier_of(parts, by_dev[d]) == by_dev[d] and by_dev[d] not in seq]
                if conv and seq:                             # 지금 자리에서 가까운 것부터
                    conv.sort(key=lambda i: (parts[i]["x"] - parts[seq[-1]]["x"]) ** 2 + (parts[i]["z"] - parts[seq[-1]]["z"]) ** 2)
                for i in conv[:3]:
                    add(i)
                c = flowgen.main_cond(st["until"]) or {}
                if c.get("type") in ("on", "off"):
                    add(by_dev.get(c.get("dev")))
            user = [by_key[k] for k in saved.get(name) or [] if k in by_key]
            fo = str(name).startswith("고장 대체 · ")              # 고장 때만 도는 줄(failover.py) — 화면이 따로 묶어 점선으로 그린다
            if len(user) >= 2:
                out.append({"name": name, "line": n, "parts": user, "user": True, "auto": seq, "failover": fo})
            elif seq:
                out.append({"name": name, "line": n, "parts": seq, "user": False, "failover": fo})
        return out

    def flow_edit_apply(self, line, keys, note=""):
        """사용자가 배치도에서 고친 한 줄의 흐름(타고 갈 설비의 차례 — 설비 key들)을 설계의 ui.flows에 적어 두고, AI에게 줄 글을 만든다
        → {ok, text(그 줄의 단계를 새 차례대로 다시 짜라), shown}. keys가 비면 사용자가 고친 것을 지운다(자동으로 잡은 차례로)."""
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            return {"ok": False, "error": spec}
        cur = self.flow_lines()
        if not cur.get("ok"):
            return cur
        ln = next((x for x in cur["lines"] if x["line"] == int(line)), None)
        parts = self._part_ctx()["layout"]["parts"]
        by_key = {q["key"]: q for q in parts if q.get("key")}
        new = [by_key[k] for k in keys or [] if k in by_key]
        if not ln or (keys and len(new) < 2):
            return {"ok": False, "error": "흐름에는 설비가 둘 이상 있어야 합니다"}
        nm = lambda q: (q["tags"][0]["name"] if q.get("tags") else q["prefab"])       # noqa: E731
        desc = lambda q: f"{nm(q)} ({q['prefab']} · x {q['x']}, z {q['z']}" + (" · 장치 " + ", ".join(t["device"] for t in q["tags"] if t.get("device")) if q.get("tags") else "") + ")"   # noqa: E731
        old = [parts[i] for i in ln["parts"]]
        ui = dict(spec.get("ui") or {})
        flows = dict(ui.get("flows") or {})
        if new:
            flows[ln["name"]] = [q["key"] for q in new]
        else:
            flows.pop(ln["name"], None)
        ui["flows"] = flows
        spec2 = {**spec, "ui": ui}
        self.scene_spec_save(scene, spec2)
        self._part_cache = self._qa_cache = None
        if not new:
            return {"ok": True, "text": "", "shown": f"'{ln['name']}'의 흐름을 자동으로 잡은 차례로 되돌렸습니다"}
        gone = [nm(q) for q in old if q not in new]
        came = [nm(q) for q in new if q not in old]
        text = (f"사용자가 QA 배치도에서 **'{ln['name']}' 줄의 흐름을 직접 고쳤다**(부품이 타고 갈 설비의 차례). 설비 자리는 그대로다 — 래더(설계의 단계)를 이 차례에 맞춰야 한다.\n"
                f"예전 차례: " + " → ".join(nm(q) for q in old) + "\n"
                f"새 차례:\n" + "\n".join(f"  {k}. {desc(q)}" for k, q in enumerate(new, 1))
                + (f"\n빠진 설비: {', '.join(gone)}" if gone else "") + (f"\n새로 들어온 설비: {', '.join(came)}" if came else "")
                + (f"\n\n사용자가 적은 뜻: {str(note)[:600]}" if str(note or "").strip() else "")
                + f"\n\n할 일: ① gxw_design_get으로 이 줄(설계의 줄 번호 {ln['line']} — 0 = 본 흐름)의 단계를 읽고, gxw_layout으로 새 차례의 설비 곁 센서·이어짐을 본다. "
                  "② 이 줄의 단계(켜는 설비 · 넘어가는 센서 · 시간)를 **새 차례대로** 다시 짠다(gxw_design_apply): 빠진 설비는 이 줄에서 켜지 않고, 새로 들어온 설비는 차례에 맞는 단계에서 켜며, "
                  "컨베이어 사이에 분류기·턴테이블·푸셔가 있어야 넘어갈 수 있으면 그것도 넣는다. 다른 줄과 만나는 곳(넘겨받는 센서·차례 맞추기)이 달라지면 그 줄도 맞춘다. "
                  "③ 설비가 이어져 있지 않아 부품이 그 차례로 갈 수 없으면(틈·방향) 억지로 짜지 말고 무엇을 어디로 옮겨야 하는지 보고한다(gxw_align·gxw_gaps로 확인). "
                  "④ gxw_start로 처음부터 돌려 부품이 새 차례대로 끝까지 가는지 확인하고(gxw_watch·gxw_burst), 안 되면 고쳐서 다시. ⑤ 보고: 고친 단계 · 확인한 것 · 남은 것.")
        return {"ok": True, "text": text, "shown": f"'{ln['name']}'의 흐름을 고쳤습니다 — " + " → ".join(nm(q).split(" | ")[0] for q in new)[:200]}

    def layout_move_apply(self, moves, note=""):
        """배치도에서 끌어 옮긴 설비를 장면 파일에 넣는다(자리는 1/8 m 칸, 백업 하나) — moves[{key, x, z, forward[fx, fz]}].
        → {changes(무엇이 어디로), text(AI에게: 바뀐 배치에 맞춰 흐름·래더를 다시 완성하라), path, backup}. Factory IO는 장면을 다시 열어야 한다(화면이 새로 고침 → AI에게)."""
        import agenttools
        from gxw_ladder import factoryio
        scene = (self._rt.mapping.get("scene") or "") if self._loaded and self._rt else ""
        if not scene or not Path(scene).is_file():
            return {"ok": False, "error": "이 프로젝트에 이어진 Factory IO 장면이 없습니다"}
        self._halt_agent()                                    # 하는 중인 AI는 앱이 멈춘다(끝나면 화면이 바뀐 배치로 다시 시킨다)
        mv = []
        for m in moves if isinstance(moves, list) else []:
            if not isinstance(m, dict) or not m.get("key"):
                continue
            x = {"key": str(m["key"])}
            if m.get("x") is not None and m.get("z") is not None:
                x.update(x=float(m["x"]), z=float(m["z"]))
            if isinstance(m.get("forward"), list) and len(m["forward"]) == 2:
                x["forward"] = [int(round(float(v))) for v in m["forward"]]
            if len(x) > 1:
                mv.append(x)
        if not mv:
            return {"ok": False, "error": "옮긴 설비가 없습니다"}
        try:
            before = self._layout_snap(factoryio.read_layout(scene))
            r = agenttools.move_parts(scene, mv)
            changes = self.layout_diff(before, self._layout_snap(factoryio.read_layout(scene)))
        except (OSError, ValueError) as e:
            return {"ok": False, "error": str(e)}
        self._part_cache = self._qa_cache = self._missing_cache = None
        if not changes:
            return {"ok": False, "error": "자리가 그대로입니다(1/8 m 칸으로 맞추면 같은 자리)"}
        self._struct_seen(scene)
        self._struct_pending = None
        text = ("사용자가 QA 중에 배치도에서 설비를 직접 옮겨 **공정 흐름을 바꿨다**(앱이 장면 파일에 넣고 Factory IO를 다시 열었다). 바뀐 것(좌표는 m):\n"
                + "\n".join(f"- {c['name']} ({c['prefab']}): {c['text']}" for c in changes[:30])
                + (f"\n\n사용자가 적은 뜻: {str(note)[:600]}" if str(note or "").strip() else "")
                + "\n\n할 일 — 바뀐 배치에 맞춰 흐름·래더를 **끝까지 다시 완성**한다:\n"
                  "⓪ 지금 설계를 바뀐 흐름에 맞춘다 — 다듬어 둔 설계는 버리지 않는다(처음부터 다시 gxw_flow_rebuild는 사용자가 원할 때만).\n"
                  "① gxw_layout(옮긴 설비 곁) · gxw_design_get · gxw_flow_state로, 바뀐 배치에서 부품이 실제로 지나갈 길을 다시 읽는다(컨베이어가 어디로 이어지는지 · 센서가 어느 컨베이어 위에 있는지 · 푸셔·분류기가 어디를 향하는지).\n"
                  "② 센서의 순서나 줄의 이어짐이 달라졌으면 그 줄의 단계(켜는 설비 · 넘어가는 센서 · 시간)를 바뀐 흐름대로 다시 짠다(gxw_design_apply — 필요하면 줄을 나누거나 새 줄·gxw_routine·gxw_sort_rules). 옮긴 센서를 기다리던 단계, 옮긴 설비의 시간 값을 먼저 본다.\n"
                  "③ 틈·어긋남은 gxw_align · gxw_fit_part로 본다. **사용자가 옮긴 설비는 되돌리지 않는다** — 곁의 다른 설비를 그에 맞추는 것은 된다(무엇을 옮겼는지 보고에 적는다).\n"
                  "④ gxw_start로 처음부터 돌려 바뀐 흐름으로 끝까지 가는지 확인한다(gxw_watch · gxw_burst). 안 되면 고쳐서 다시.\n"
                  "⑤ 보고: 흐름이 어떻게 바뀌었는지 · 고친 단계 · 아직 걸리는 것(사용자가 더 옮겨야 할 것이 있으면 무엇을 어디로 얼마나).")
        return {"ok": True, "changes": changes, "text": text, "path": r["path"], "backup": r.get("backup") or "", "n": r["changed"]}

    def manual_fix_state(self):
        m = getattr(self, "_manual", None)
        return {"ok": True, "on": bool(m), "secs": round(time.time() - m["at"]) if m else 0}

    # ---------- 래더로 본 설비 (ladequip.py) — 설계 없이 래더를 그대로 돌리는 프로젝트의 설비 설정 창 ----------
    def _ladequip(self):
        """ladequip.Book — 래더·장면·매핑이 그대로면 기억한 것. 장면이 없으면 None"""
        import ladequip
        import rungnote
        ctx = self._part_ctx()
        if not ctx:
            return None
        ins = self._loaded.instructions
        m = self._rt.mapping or {}
        _i, names, _p, f = self._rungnote_ctx()
        key = (id(ins), len(ins), id(ctx["layout"]), f.stat().st_mtime if f.exists() else 0, hash(json.dumps([names, m.get("opc_tags")], ensure_ascii=False, sort_keys=True)))
        c = self.__dict__.get("_le_cache")
        if c and c[0] == key:
            return c[1]
        tags = list(m.get("opc_tags") or []) + [{"dev": d, "dir": w} for t, w in (("outputs", "from_plc"), ("holding_registers", "from_plc"), ("inputs", "to_plc"), ("input_registers", "to_plc"))
                                                for d in (m.get(t) or {}) if d not in {x.get("dev") for x in m.get("opc_tags") or []}]
        b = ladequip.Book(ins, names, ctx["layout"], rungnote.load(f), tags, self._loaded.cpu, [d for d, _n in self._ladder_steps()])
        self.__dict__["_le_cache"] = (key, b)
        return b

    def equip_ladder(self, part=None):
        """설비 하나가 래더에서 어떻게 움직이는지(지금 값까지) + 모든 설비 장치의 지금 값 — 창이 열려 있는 동안 화면이 1초마다 묻는다"""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        b = self._ladequip()
        if not b:
            return {"ok": False, "error": "이 프로젝트에 이어진 Factory IO 장면이 없습니다"}
        vals = {}
        for d in b.parts:
            try:
                vals[d] = self._rt.plc.read(d)
            except Exception:  # noqa: BLE001
                pass
        return {"ok": True, "values": vals, "running": bool(self._rt.running), "detail": b.detail(int(part), self._rt.plc) if part is not None else None}

    def equip_warehouse(self):
        """창고마다: 재고표(HMI의 창고 칸) · 지금 하는 일(단계와 다음으로 넘어가는 조건) · 알람 · 수량 — 칸의 값은 화면이 장치에서 읽는다"""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        b = self._ladequip()
        if not b:
            return {"ok": False, "error": "이 프로젝트에 이어진 Factory IO 장면이 없습니다"}
        d = self._hmi_def() or {}
        pages = sorted(d.get("pages") or [], key=lambda p: p.get("kind") != "hmi")      # 단추는 HMI 것을 먼저
        return {"ok": True, "list": b.warehouses(pages, self._rt.plc)}

    # ---------- 자동 출고 (shiprule.py) — 품목이 정한 개수 이상이면: 래더에 넣기 | 앱이 단추를 대신 누르기 ----------
    def _ship_file(self):
        return DATA / "autoship" / self._map_file(self._loaded).name

    def _ship_targets(self):
        import shiprule
        b = self._ladequip() if self._ladder_only() else None
        if not b:
            return []
        ins = self._loaded.instructions
        key = (id(b), id(ins))
        c = self.__dict__.get("_ship_cache")
        if not c or c[0] != key:
            c = self._ship_cache = (key, shiprule.targets(b.warehouses((self._hmi_def() or {}).get("pages") or [], self._rt.plc), b.names))
        return c[1]

    def _ship_cfg(self, tgts):
        import shiprule
        try:
            d = json.loads(self._ship_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        return shiprule.clean(d, tgts)

    def ship_get(self):
        """자동 출고 설정 + 걸 수 있는 창고 + 래더에 들어 있는가 + 앱이 요청한 기록"""
        import shiprule
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        t = self._ship_targets()
        app = self.__dict__.get("_ship_app")
        return {"ok": True, "targets": t, "cfg": self._ship_cfg(t), "in_ladder": bool(shiprule.blocks(self._loaded.instructions)), "log": list(app.log) if app else []}

    def ship_set(self, cfg):
        """자동 출고 설정 저장. ladder면 회로를 (아직 없을 때만) 덧붙이고, app이면 넣어 둔 회로를 뺀다 — 개수만 바꾸면 래더는 그대로"""
        import shiprule
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        t = self._ship_targets()
        if not t:
            return {"ok": False, "error": "자동 출고를 걸 수 있는 창고가 없습니다"}
        c, ins, changed = shiprule.clean(cfg, t), self._loaded.instructions, ""
        have = shiprule.regs(ins)
        lines = None
        if c["mode"] == "app" and shiprule.blocks(ins):
            lines, changed = shiprule.strip(ins), "removed"
        elif c["mode"] == "ladder" and any(n for r in c["rules"].values() for n in r.values()) and any(set(x["items"]) - set(have.get(x["rack"]) or {}) for x in t):
            m = self._rt.mapping or {}
            taken = [*(m.get("names") or {}), *(x.get("dev") or "" for x in m.get("opc_tags") or []), *re.findall(r'"([DMTCW][0-9A-F]+)"', json.dumps(self._hmi_def() or {}))]
            lines, names = shiprule.insert(ins, t, taken)
            changed = "added"
        if lines is not None:
            off = [d for d in shiprule.flags(ins)]
            now, was_edited = "\n".join(str(i) for i in ins), self._edited
            r = self.apply_il("\n".join(lines))
            if not r.get("ok"):
                return r
            self._fix_undo.append({"il": now, "edited": was_edited, "values": {}, "summary": "자동 출고 회로를 " + ("넣음" if changed == "added" else "뺌")})
            del self._fix_undo[:-10]
            if changed == "added":
                mm = json.loads(json.dumps(self._rt.mapping))
                mm["names"] = {**names, **(mm.get("names") or {})}
                self.save_mapping(mm)
            for d in off:                                    # 켜 둔 채 회로만 빠지지 않게
                self._rt.plc.write(d, False)
        f = self._ship_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
        self._ship_once(time.time())
        return {"ok": True, "changed": changed, **{k: v for k, v in self.ship_get().items() if k != "ok"}}

    def _ship_once(self, now):
        import hmiscada
        import shiprule
        rt = self._rt
        if not rt or not self._loaded or not self._ship_file().exists():
            return
        t = self._ship_targets()
        c = self._ship_cfg(t)
        have = shiprule.regs(self._loaded.instructions)
        if have:                                             # 래더에 들어 있으면 기준 개수만 지켜 준다(되돌리기로 방식과 어긋나도 둘이 같이 요청하지 않게 래더가 먼저)
            for rack, ws in have.items():
                for k, w in ws.items():
                    n = c["rules"].get(rack, {}).get(k, 0) if c["mode"] == "ladder" else 0
                    if rt.plc.rw(w) != n:
                        rt.plc.write(w, n)
        elif c["mode"] == "app" and rt.running:
            a = self.__dict__.get("_ship_app")
            if not a:
                a = self._ship_app = shiprule.App(lambda d: hmiscada.press(self._rt.plc, {"mode": "pulse", "ms": 500}, d))
            a.tick(rt.plc, t, c["rules"], now)

    def _ship_start(self):
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return

        def loop():
            while True:
                time.sleep(1)
                try:
                    self._ship_once(time.time())
                except Exception as e:  # noqa: BLE001
                    if str(e) != self.__dict__.get("_ship_err"):
                        self._ship_err = str(e)
                        print("자동 출고:", type(e).__name__, e, flush=True)
        threading.Thread(target=loop, daemon=True).start()

    def equip_values(self):
        """래더에서 고칠 수 있는 시간·값 모두"""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        b = self._ladequip()
        return {"ok": True, "values": b.values()} if b else {"ok": False, "error": "이 프로젝트에 이어진 Factory IO 장면이 없습니다"}

    def equip_values_set(self, edits):
        """시간·값 바꾸기 — edits[{i, was, raw}]. 그 숫자만 바꿔 바로 PLC에(장치 값·RUN 그대로, [되돌리기] 가능)"""
        import ladequip
        b = self._ladequip() if self._loaded and self._rt else None
        if not b:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        try:
            lines = ladequip.set_values(b.ins, edits or [], b.values())
        except (ValueError, KeyError, TypeError) as e:
            return {"ok": False, "error": str(e)}
        now, was_edited = "\n".join(str(i) for i in b.ins), self._edited
        r = self.apply_il("\n".join(lines))
        if not r.get("ok"):
            return r
        self._fix_undo.append({"il": now, "edited": was_edited, "values": {}, "summary": f"설비 설정: 시간·값 {len(edits)}개 바꿈"})
        del self._fix_undo[:-10]
        return {"ok": True, "n": len(edits), "project": r["project"]}

    def equip_pulse(self, dev, sec=2):
        """출력 하나를 잠깐 켜 보기 — 파이썬이 시간을 재어 반드시 푼다(창을 닫아도)"""
        b = self._ladequip() if self._loaded and self._rt else None
        if not b or not re.match(r"^Y[0-9A-F]+$", str(dev)) or dev not in b.parts:
            return {"ok": False, "error": "설비에 이어진 출력이 아닙니다"}
        plc = self._rt.plc
        if dev in plc.forced:
            return {"ok": False, "error": "이미 켜 두거나 꺼 둔 출력입니다 — 먼저 풀어 주세요"}
        was = plc.read(dev)
        plc.force(dev, True)

        def off():
            p = self._rt.plc if self._rt else plc             # 그사이 래더를 고쳐 PLC가 새로 만들어졌으면 강제도 넘어가 있다
            for q in {id(plc): plc, id(p): p}.values():
                q.unforce(dev)
            if self._rt and not self._rt.running:             # 멈춰 있으면 래더가 다시 쓰지 않는다 — 켜기 전 값으로
                p.write(dev, was)
        t = threading.Timer(min(5.0, max(0.3, float(sec or 2))), off)
        t.daemon = True
        t.start()
        return {"ok": True}

    # ---------- 움직이는 조건(triggers.py) · 투입 속도 맞추기(pace.py) ----------
    def trigger_info(self):
        """설비마다 무엇이 켜고 무엇이 끄는가(설계에서) + 고를 수 있는 센서 + 지금 값"""
        import routines
        import triggers
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        ctx = self._part_ctx()
        if not ctx:
            return {"ok": False, "error": "이 프로젝트에 이어진 Factory IO 장면이 없습니다 — Factory IO 화면 창의 [장면 파일 잇기]로 이어 주세요"}
        if self._ladder_only():                               # 래더를 그대로 돌린다 — 저장돼 있는 설계는 이 래더와 상관없다
            rows = self._ladequip().rows()
            r = self.equip_ladder()
            return {"ok": True, "ladder": True, "rows": [x for x in rows if not x["sensor"]], "sensors": [x for x in rows if x["sensor"]], "values": r["values"], "has_design": True, "why": "",
                    "unused": sum(1 for x in rows if x["unused"])}
        lay = ctx["layout"]
        rows = triggers.table(ctx.get("norm"), lay)
        for r in rows:
            p = lay["parts"][r["part"]]
            try:
                r["near"] = [{"dev": s["dev"], "name": s["name"].split(" | ")[-1], "kind": s.get("kind", "bit")} for s in routines.sensors(lay, p) if s.get("kind", "bit") == "bit"][:14]
            except Exception:  # noqa: BLE001
                r["near"] = []
        devs = sorted({d for r in rows for o in r["outs"] for d in [o["dev"]] + [x for w in o["ways"] for sd in ("on", "off") if w.get(sd) for x in w[sd]["devs"]]})
        vals = {}
        for d in devs:
            try:
                vals[d] = self._rt.plc.read(d)
            except Exception:  # noqa: BLE001
                pass
        return {"ok": True, "rows": rows, "values": vals, "has_design": bool(ctx.get("norm")), "why": ctx.get("why") or "",
                "unused": sum(1 for r in rows if r["unused"])}

    def trigger_set(self, path, simple):
        """한 조건(단계의 넘어가는 때 · 줄의 시작 · 분류 규칙)을 사용자가 고른 것으로 바꾸고 래더를 다시 만든다 — simple{type on|off|time, dev, sec}"""
        import triggers
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            return {"ok": False, "error": spec}
        try:
            cond = triggers.cond_from(simple or {})
            ops = triggers.edit_ops(str(path or ""), cond)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        return self._design_commit(scene, spec, ops, f"움직이는 조건 바꿈: {path}")

    def trigger_auto(self, parts=None):
        """설계가 안 쓰는 설비에 기본 루틴(곁의 센서 → 출력)을 잡아 넣는다(routines.defaults) — 종류를 아는 설비만. 못 잡은 것은 ask(AI에게 줄 글)로."""
        import flowauto
        import routines
        import triggers
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            return {"ok": False, "error": spec}
        ctx = self._part_ctx()
        lay = ctx["layout"]
        rows = [r for r in triggers.table(ctx.get("norm"), lay) if r["unused"] and (not parts or r["part"] in parts)]
        cur, done, skip = spec, [], []
        for r in rows:
            p = lay["parts"][r["part"]]
            try:
                opts = routines.defaults(p, lay) if r["can_auto"] else None
                if not opts or not opts.get("terms") or not opts.get("outs"):
                    raise ValueError("곁에 기준으로 삼을 센서가 없음")
                cur = flowauto.apply_ops(cur, routines.ops(cur, p["key"], r["name"], {**opts, "on": True}))
                done.append(r["name"])
            except (ValueError, KeyError, TypeError) as e:
                skip.append({"part": r["part"], "name": r["name"], "why": str(e)})
        ask = ""
        if skip:
            ask = ("설계가 쓰지 않는 설비가 있다. 저마다 곁의 센서·스위치 가운데 무엇으로 움직일지 정해 설계에 넣고(gxw_routine 또는 gxw_design_apply), 처음부터 돌려 확인할 것. "
                   "쓸 곳이 정말 없으면 그 이유를 보고할 것:\n" + "\n".join(f"- {s['name']} (설비 {s['part']})" for s in skip))
        if not done:
            return {"ok": True, "done": [], "skip": skip, "ask": ask}
        r = self._design_commit(scene, spec, [{"op": "set", "path": k, "value": cur[k]} for k in cur if cur[k] != spec.get(k)], "안 쓰는 설비에 기본 조건: " + ", ".join(done))
        return {**r, "done": done, "skip": skip, "ask": ask} if r.get("ok") else r

    def _pace_meter(self):
        import pace
        m = getattr(self, "_pace", None)
        if m is None:
            m = self._pace = pace.Meter()
        return m

    def pace_info(self):
        """투입 속도: 줄마다 잰 한 바퀴·일한 시간·기다린 비율, 병목, 원료 Emitter의 지금 간격과 맞는 간격(pace.plan)"""
        import pace
        from gxw_ladder import factoryio
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        ctx = self._part_ctx()
        if not ctx:
            return {"ok": False, "error": "이 프로젝트에 이어진 Factory IO 장면이 없습니다"}
        ts = self._fio_time_scale() or float(self._settings.get().get("fio_speed") or 1)
        try:
            est = pace.estimate(ctx["norm"], ctx["layout"], ts) if ctx.get("norm") else []
            import matflow as _mf
            st = _mf.mark_locked(factoryio.read_settings(ctx["scene"]), DATA, ctx["scene"])      # 사용자가 간격을 정한 Emitter는 자동 맞추기에서 뺀다
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}
        return pace.plan(self._pace_meter().rows(), est, st, ts)

    def pace_apply(self, interval=None, auto=False):
        """원료 Emitter의 간격을 병목에 맞춰(또는 준 값으로) 장면 파일에 넣는다 — Factory IO는 다시 열어야 먹는다(화면이 새로 고침).
        auto = QA가 스스로 맞추는 것(qaPaceAuto) → 설정 scene_edit을 따른다(ask면 고치지 않고 묻는다)."""
        import pace
        from gxw_ladder import factoryio
        p = self.pace_info()
        if not p.get("ok"):
            return p
        ctx = self._part_ctx()
        if auto and ctx:
            allow = self._scene_auto(ctx["scene"], "pace")
            if allow != "yes":
                if allow == "ask":
                    self._scene_ask_add(ctx["scene"], "pace")
                return {"ok": False, "skipped": allow, "scene_ask": self._scene_ask_payload(ctx["scene"])}
        import matflow as _mf
        st = _mf.mark_locked(factoryio.read_settings(ctx["scene"]), DATA, ctx["scene"])
        if interval:
            v = int(max(1, min(3600, float(interval))))
            ch = [{"id": e["id"], "field": f, "value": v, "why": "투입 간격(사용자)"} for e in pace.raw_emitters(st) for f in ("MinTimeToEmit", "MaxTimeToEmit")]
        else:
            ch = p.get("changes") or []
        try:
            clean = factoryio.clean_setting_changes(st, ch)
            if not clean:
                return {"ok": False, "error": "바꿀 것이 없습니다 — 지금 간격이 이미 맞습니다", "plan": p}
            w = factoryio.write_settings(ctx["scene"], clean)
        except (OSError, ValueError) as e:
            return {"ok": False, "error": str(e)}
        # 간격으로 맞추는 Emitter는 늘 켜 두어야 한다: 줄이 기다리는 동안만 켜면(start_outs) 줄마다 켜져 있는 시간이 달라 한쪽 원료만 쌓인다
        # (탱크 공장: 포탑 줄은 금방 0단계로 돌아와 28초마다 냈고, 차체 줄은 0단계가 짧아 덜 냈다 → 포탑이 쌓임) → 연속 투입을 래더가 늘 켜게(feed_cont)
        spec = ctx.get("spec") or {}
        if spec and not spec.get("feed_cont") and any(q.get("start_outs") for q in [spec] + list(spec.get("lines") or [])):
            self._design_commit(ctx["scene"], spec, [{"op": "set", "path": "feed_cont", "value": True}], "연속 투입을 늘 켜기(투입 간격으로 맞춤)")
        self._part_cache = self._qa_cache = None
        self._pace_meter().reset()
        self._pace_done = time.time()
        return {"ok": True, "interval": clean[0]["new"], "plan": p, "scene": {"changed": w["changed"], "backup": w["backup"], "path": w["path"]}}

    def equip_routine_set(self, key, opts):
        """설비 루틴(조건 → 출력 켜기)을 설계에 넣고 래더를 다시 만든다 — opts{terms, delay, outs, hold, back, rearm, on}"""
        import routines
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            return {"ok": False, "error": spec}
        ctx = self._part_ctx()
        q = next((x for x in (ctx or {}).get("layout", {}).get("parts", []) if x["key"] == key), None)
        if not q:
            return {"ok": False, "error": "그 설비가 장면에 없습니다"}
        name = q["tags"][0]["name"].split(" | ")[0] if q["tags"] else q["prefab"]
        names = {t["device"]: t["name"] for x in ctx["layout"]["parts"] for t in x.get("tags") or [] if t.get("device")}
        try:
            ops = routines.ops(spec, key, name, opts or {})
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        rr = (opts or {}).get("replace_rule")                 # 이 설비를 켜던 '늘 보는 분류'는 빼고 루틴으로 바꾸기
        if isinstance(rr, int) and 0 <= rr < len(spec.get("rules") or []):
            mine = {t["device"] for t in q["tags"] if t.get("device")}
            if mine & {str(d).upper() for d in spec["rules"][rr].get("outs") or []}:
                ops.append({"op": "remove", "path": f"rules.{rr}"})
        r = self._design_commit(scene, spec, ops, f"설비 루틴: {name} — {routines.describe(opts or {}, names)}")
        return {**r, "text": routines.describe(opts or {}, names)} if r.get("ok") else r

    def equip_sort_set(self, s, cfg):
        """분류 지점 s의 규칙을 설계에 넣고 래더를 다시 만든다 — cfg{name, targets[{line, label}], rules[{terms|kind, to}], default}"""
        import routines
        scene, spec = self._design() if self._loaded and self._rt else (None, "먼저 프로젝트를 여세요")
        if not scene:
            return {"ok": False, "error": spec}
        s, cfg = int(s), dict(cfg or {})
        old = {c2["line"]: c2 for c in self._sort_cfgs(spec)[s:s + 1] if c for c2 in c.get("targets") or []}
        cur = (self._sort_cfgs(spec)[s:s + 1] or [None])[0] or {}
        lines = {l.get("name"): l for l in spec.get("lines") or []}
        tg = []
        for x in cfg.get("targets") or []:
            ln = lines.get(x.get("line"))
            if not ln:
                return {"ok": False, "error": f"설계에 '{x.get('line')}' 줄이 없습니다"}
            if x["line"] in old:
                base = old[x["line"]].get("base") or []
            else:                                 # 새 보낼 곳: 그 줄이 지금 시작하는 조건을 그대로 바탕으로
                sw = ln.get("start_when")
                base = (sw.get("conds") if sw.get("type") == "all" else [sw]) if sw else ([{"type": "on", "dev": ln["start"]}] if ln.get("start") else [])
            tg.append({"line": x["line"], "label": str(x.get("label") or x["line"])[:30], "base": base})
        cfg.update(targets=tg, alts=cfg.get("alts") or cur.get("alts") or {}, reader=cfg.get("reader") or cur.get("reader") or "")
        ctx = self._part_ctx()
        names = {t["device"]: t["name"] for x in (ctx or {}).get("layout", {}).get("parts", []) for t in x.get("tags") or [] if t.get("device")}
        try:
            ops = routines.sort_ops(spec, s, cfg)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        text = routines.sort_text(cfg, names)
        r = self._design_commit(scene, spec, ops, f"분류 규칙: {cfg.get('name') or ''} — {text}")
        return {**r, "text": text} if r.get("ok") else r

    def _routine_sensors(self, ctx):
        """{설비 번호: 그 루틴의 신호 센서가 달린 설비 번호} — 푸셔를 센서에 맞춰 놓는 데 쓴다"""
        by_dev = {t["device"]: q["i"] for q in ctx["layout"]["parts"] for t in q.get("tags") or [] if t.get("device")}
        by_key = {q["key"]: q["i"] for q in ctx["layout"]["parts"]}
        out = {}
        for key, o in (((ctx["spec"] or {}).get("ui") or {}).get("routines") or {}).items():
            t0 = next((t for t in o.get("terms") or [] if t.get("test") in ("on", "off")), None)
            if key in by_key and t0 and str(t0.get("dev")).upper() in by_dev:
                out[by_key[key]] = by_dev[str(t0["dev"]).upper()]
        return out

    def align_plan(self):
        """설비 자리 점검(align.issues): 컨베이어 사이 틈 · 중심 줄 어긋남 · 푸셔·멈춤 날 같은 설비가 기본 장면의 자리와 다른 것 → 자동으로 옮길 값"""
        import align
        ctx = self._part_ctx() if self._loaded and self._rt else None
        if not ctx:
            return {"ok": False, "error": "이 프로젝트에 이어진 Factory IO 장면이 없습니다"}
        try:
            found = align.issues(ctx["layout"], self._routine_sensors(ctx))
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}
        return {"ok": True, "scene": ctx["scene"], "issues": found}

    def align_apply(self, ids=None, test=False):
        """고른 자리 문제를 장면 파일에서 고친다(설비 옮기기 — 백업 하나). test면 '<이름> (자리 맞춤 시험).factoryio' 사본에만. Factory IO는 장면을 다시 열어야 한다(화면이 새로 고침)."""
        import agenttools
        import align
        ctx = self._part_ctx() if self._loaded and self._rt else None
        if not ctx:
            return {"ok": False, "error": "이 프로젝트에 이어진 Factory IO 장면이 없습니다"}
        try:
            found = align.issues(ctx["layout"], self._routine_sensors(ctx))
            mv = align.moves_of(found, set(ids) if ids else None)
            if not mv:
                return {"ok": False, "error": "자동으로 옮길 수 있는 것이 없습니다"}
            src = Path(ctx["scene"])
            out = src.with_name(f"{src.stem} (자리 맞춤 시험).factoryio") if test else None
            r = agenttools.move_parts(src, mv, out)
        except (OSError, ValueError) as e:
            return {"ok": False, "error": str(e)}
        if not test:
            self._part_cache = self._qa_cache = self._missing_cache = None
        return {"ok": True, "n": r["changed"], "path": r["path"], "backup": r.get("backup") or "", "test": bool(test)}

    # ---------- 분류 기준 (sortcfg.py): 분류에 쓰이는 설비마다 곁의 센서로 기준을 정한다 — 창고만이 아니라 푸셔·멈춤 날·턴테이블·집게·분류기·위치 결정기 ----------
    def sort_info(self):
        """→ {ok, points[{part, kind, name, outs, sensors, used, text, simple, now}], wh(창고 분류 설정이 있는가)}"""
        import sortcfg
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        ctx = self._part_ctx()
        if not ctx:
            return {"ok": False, "error": "이 프로젝트에 이어진 Factory IO 장면이 없습니다"}
        names = dict(self._rt.mapping.get("names") or {})
        pts = sortcfg.points(ctx["layout"], ctx["spec"], names)
        plc = self._rt.plc
        for p in pts:
            for s in p["sensors"]:
                try:
                    s["now"] = int(plc.rw(s["dev"])) if s["word"] else int(bool(plc.rbit(s["dev"])))
                except Exception:  # noqa: BLE001
                    s["now"] = None
        return {"ok": True, "points": pts, "design": bool(ctx["spec"]), "ladder": self._ladder_only(), "wh": bool(((ctx["spec"] or {}).get("ui") or {}).get("wh_sort"))}

    def sort_set(self, part, simple):
        """분류 설비 하나의 기준 바꾸기: simple = {dev(센서), op(on|off|=|<>|>|>=|<|<=), values[]}.
        설계가 그 설비를 이미 움직이고 있으면 그 조건만 바꿔 래더를 다시 만든다(되돌리기 가능).
        아니면 {ok: False, ask: AI에게 시킬 글} — 화면이 도구를 쥔 AI에게 넘긴다(태그 잇기·순서·시간까지 AI가)."""
        import flowauto
        import flowgen
        import scenegen
        import sortcfg
        info = self.sort_info()
        if not info.get("ok"):
            return info
        pt = next((p for p in info["points"] if p["part"] == int(part)), None)
        if not pt:
            return {"ok": False, "error": "그 설비를 찾지 못했습니다"}
        names = dict(self._rt.mapping.get("names") or {})
        try:
            cond = sortcfg.cond_of(simple if isinstance(simple, dict) else {}, pt["sensors"])
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        import routines
        extras = [c for c in pt.get("extra_conds") or [] if isinstance(c, dict)]
        if extras and cond != routines.NEVER:                 # 함께 걸려 있던 조건(AI가 넣은 것 등)은 그대로 두고 센서 기준만 바꾼다
            cond = {"type": "all", "conds": [cond] + extras}
        text = "움직이지 않음(고른 값 없음)" if cond == routines.NEVER else flowgen._cond_text(cond, names)
        scene, spec = self._design()
        fix = sortcfg.ops(pt, cond) if scene and not self._ladder_only() else None
        if not fix:
            return {"ok": False, "ask": sortcfg.ask_text(pt, text), "text": text}
        try:
            new = flowauto.apply_ops(spec, fix)
            built = scenegen.from_spec(self, scene, new)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        if built["check"]["errors"]:
            return {"ok": False, "error": "; ".join(built["check"]["errors"][:3])}
        now, was_edited = "\n".join(str(x) for x in self._loaded.instructions), self._edited
        r = self.apply_il(built["il"])
        if isinstance(r, dict) and r.get("ok") is False:
            return r
        self.save_edit()
        self.scene_spec_save(scene, new)
        self._fix_undo.append({"il": now, "edited": was_edited, "values": {}, "summary": f"분류 기준: {pt['name']} — {text}", "spec": spec, "scene": scene})
        del self._fix_undo[:-10]
        self._part_cache = self._qa_cache = None
        return {"ok": True, "text": text, "name": pt["name"]}

    # ---------- 아이템 추적 (itemtrack.py): 센서가 바뀐 순간으로 아이템이 어디쯤인지 추정 ----------
    def _need_emitter(self, key, scene):
        """{layer, spot{x, z, name}} 또는 None — 장면·설계가 그대로면 기억한 것"""
        import timing
        from gxw_ladder import factoryio
        c = getattr(self, "_need_cache", None)
        if c and c[0] == key:
            return c[1]
        out = None
        try:
            st, lay = factoryio.read_settings(scene), factoryio.read_layout(scene)
            if timing.missing_bottom(st, lay):
                out = {"layer": "bottom", "spot": factoryio.pallet_spot(lay)}
        except Exception:  # noqa: BLE001
            out = None
        self._need_cache = (key, out)
        return out

    def scene_open_check(self, path=None, backup=None):
        """Factory IO가 방금 그 장면을 여는 데 실패했는가(Factory IO의 Player.log에 'Failed to open <장면 이름>') — 실패했고 backup이 그 장면의 백업이면 **되돌린다**.
        앱의 검사(XML 다시 읽기)로는 Factory IO가 실제로 여는지 알 수 없다 → 설비를 넣고 다시 연 뒤 이것으로 확인한다. → {failed, restored, error(Factory IO가 남긴 글)}"""
        path = str(path or ((self._rt.mapping.get("scene") or "") if self._rt else ""))
        if not path:
            return {"ok": False, "error": "어느 장면인지 알 수 없습니다"}
        log = Path(os.path.expandvars(r"%USERPROFILE%\AppData\LocalLow\Real Games\Factory IO\Player.log"))
        try:
            txt = log.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return {"ok": True, "failed": False, "restored": False, "unknown": True}
        mark = "Failed to open " + Path(path).stem
        at = txt.rfind(mark)
        if at < 0:
            return {"ok": True, "failed": False, "restored": False}
        err = txt[at:at + 300].splitlines()[0]
        restored = False
        b = Path(str(backup or ""))
        if backup and b.is_file() and b.name.startswith(Path(path).name + ".bak-"):
            try:
                sceneguard.write_bytes(path, b.read_bytes(), "restore", "Factory IO가 열지 못해 백업으로")
                restored = True
                self._qa_cache = self._part_cache = self._need_cache = self._missing_cache = None
                self._heal_scene()                           # 매핑·설계에 남은 새 장치를 치운다
            except OSError:
                restored = False
        return {"ok": True, "failed": True, "restored": restored, "error": err}

    def _missing(self, key, scene):
        import combos
        from gxw_ladder import factoryio
        c = getattr(self, "_missing_cache", None)
        if c and c[0] == key:
            return c[1]
        try:
            found = combos.suggest(factoryio.read_layout(scene), factoryio.read_settings(scene))
        except Exception:  # noqa: BLE001
            found = []
        self._missing_cache = (key, found)
        return found

    def scene_combo_apply(self, req=None):
        """빠진 설비를 장면에 넣는다(combos.suggest가 찾은 것 — req = {ids(없으면 전부), test}). 그 장면에 있는 같은 종류의 설비를 본뜬다.
        test = 원본은 그대로 두고 '<이름> (설비 추가 시험).factoryio' 사본에. 아니면 장면에 넣고(백업) → I/O 매핑에 새 장치 → 새 Emitter·Remover는 설계의 '늘 켜 둘 설비'에 넣어 래더를 다시 만든다."""
        import copy
        import combos
        from gxw_ladder import factoryio
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        req = req if isinstance(req, dict) else {}
        scene = self._rt.mapping.get("scene") or ""
        if not scene or not Path(scene).is_file():
            return {"ok": False, "error": "이 프로젝트에 이어진 장면 파일이 없습니다"}
        try:
            found = combos.suggest(factoryio.read_layout(scene), factoryio.read_settings(scene))
            ids = set(req.get("ids") or [o["id"] for o in found])
            items = [o for o in found if o["id"] in ids]
            if not items:
                return {"ok": False, "error": "넣을 설비가 없습니다"}
            if req.get("test"):
                r = factoryio.add_parts(scene, items, out=Path(scene).with_name(Path(scene).stem + " (설비 추가 시험).factoryio"))
                return {"ok": True, "test": True, "n": len(items), **r}
            if not self._settings.get().get("scene_install_ok"):
                return {"ok": False, "error": INSTALL_BLOCKED}
            r = factoryio.add_parts(scene, items)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        except OSError as e:
            return {"ok": False, "error": f"장면 파일을 고치지 못했습니다 ({e})"}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"장면 파일을 고치지 못했습니다 ({type(e).__name__}: {e})"}
        note = ""
        m = self.project_set_scene(scene, True)              # 새 태그를 이 프로젝트의 I/O에
        if not m.get("ok"):
            return {"ok": True, "n": len(items), **r, "note": "장면에는 넣었지만 I/O 매핑을 고치지 못했습니다: " + str(m.get("error") or "")}
        self._qa_cache = self._part_cache = self._need_cache = self._missing_cache = None
        run = [t["device"] for a in r["added"] if a["prefab"] in ("Emitter", "Remover") for t in a["tags"] if t["table"] == "outputs"]
        spec = self._spec_load(scene)
        if spec and run:                                     # 내보내는·치우는 설비는 운전 중 늘 켠다(언제 낼지는 QA에서 다듬는다)
            new = copy.deepcopy(spec)
            have = [str(d).upper() for d in new.get("always_on") or []]
            emits = [t["device"] for a in r["added"] if a["prefab"] == "Emitter" for t in a["tags"] if t["table"] == "outputs"]
            if new.get("start"):                             # 새 Emitter는 본 흐름이 부품을 기다리는 동안만(한 번에 하나씩 — 제품 하나에 팔레트 하나)
                new.setdefault("start_outs", []).extend(d for d in emits if d not in new.get("start_outs", []))
                run = [d for d in run if d not in emits]
            new.setdefault("always_on", []).extend(d for d in run if d not in have)
            try:
                built = scenegen.from_spec(self, scene, new)
                if built["check"]["errors"]:
                    raise ValueError("; ".join(built["check"]["errors"][:3]))
                now, was_edited = "\n".join(str(i) for i in self._loaded.instructions), self._edited
                a = self.apply_il(built["il"])
                if not a.get("ok"):
                    raise ValueError(a.get("error") or "래더를 넣지 못했습니다")
                self.scene_spec_save(scene, new)
                self._fix_undo.append({"il": now, "edited": was_edited, "values": {}, "summary": f"설비 {len(items)}대 추가", "spec": spec, "scene": scene})
                del self._fix_undo[:-10]
            except ValueError as e:
                note = f"장면과 I/O에는 넣었지만 설계·래더에는 넣지 못했습니다({e})"
        self._qa_cache = self._part_cache = None
        return {"ok": True, "n": len(items), **r, "note": note, "can_undo": bool(spec and run and not note)}

    def scene_add_emitter(self, req=None):
        """장면에 Emitter를 만들어 넣는다(있는 Emitter를 복제) — req = {x, z(없으면 팔레트 컨베이어의 들어오는 끝), name, base, test}.
        test = 원본은 그대로 두고 '<이름> (emitter test).factoryio' 사본에 넣는다(Factory IO에서 열어 확인용).
        아니면 이 프로젝트의 장면에 넣고(백업) → I/O 매핑에 새 장치 → 설계의 '늘 켜 둘 설비'에 넣어 래더를 다시 만든다(되돌리기에 쌓는다). Factory IO는 장면을 다시 열어야 한다."""
        import copy
        from gxw_ladder import factoryio
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        req = req if isinstance(req, dict) else {}
        scene = self._rt.mapping.get("scene") or ""
        if not scene or not Path(scene).is_file():
            return {"ok": False, "error": "이 프로젝트에 이어진 장면 파일이 없습니다"}
        try:
            x, z = req.get("x"), req.get("z")
            if x is None or z is None:
                spot = factoryio.pallet_spot(factoryio.read_layout(scene))
                if not spot:
                    return {"ok": False, "error": "놓을 자리를 정하지 못했습니다(이름에 '팔레트'가 든 컨베이어가 없음) — 배치도에서 놓을 자리를 우클릭해 [여기에 팔레트 Emitter 넣기]를 고르세요"}
                x, z = spot["x"], spot["z"]
            name, base = str(req.get("name") or "팔레트 투입 (Emit)")[:60], str(req.get("base") or "Pallet")
            if req.get("test"):
                copy_path = Path(scene).with_name(Path(scene).stem + " (emitter test).factoryio")
                r = factoryio.add_emitter(scene, float(x), float(z), name, base, out=copy_path)      # 원본은 그대로
                return {"ok": True, "test": True, **r}
            if not self._settings.get().get("scene_install_ok"):
                return {"ok": False, "error": INSTALL_BLOCKED}
            r = factoryio.add_emitter(scene, float(x), float(z), name, base)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        except OSError as e:
            return {"ok": False, "error": f"장면 파일을 고치지 못했습니다 ({e})"}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"장면 파일을 고치지 못했습니다 ({type(e).__name__}: {e})"}
        dev, note = r["device"], ""
        m = self.project_set_scene(scene, True)              # 새 태그를 이 프로젝트의 I/O에(장면의 태그대로)
        if not m.get("ok"):
            return {"ok": True, **r, "note": "장면에는 넣었지만 I/O 매핑을 고치지 못했습니다 — I/O 화면의 자동 세팅을 다시 하세요: " + str(m.get("error") or "")}
        self._qa_cache = self._part_cache = self._need_cache = None
        spec = self._spec_load(scene)
        if spec:                                             # 설계에도: 운전 중 늘 켠다(언제 낼지는 QA에서 AI·사용자가 다듬는다)
            new = copy.deepcopy(spec)
            if new.get("start"):                             # 본 흐름이 부품을 기다리는 동안만(한 번에 하나씩)
                if dev not in new.setdefault("start_outs", []):
                    new["start_outs"].append(dev)
            elif dev not in [str(d).upper() for d in new.get("always_on") or []]:
                new.setdefault("always_on", []).append(dev)
            try:
                built = scenegen.from_spec(self, scene, new)
                if built["check"]["errors"]:
                    raise ValueError("; ".join(built["check"]["errors"][:3]))
                now, was_edited = "\n".join(str(i) for i in self._loaded.instructions), self._edited
                a = self.apply_il(built["il"])
                if not a.get("ok"):
                    raise ValueError(a.get("error") or "래더를 넣지 못했습니다")
                self.scene_spec_save(scene, new)
                self._fix_undo.append({"il": now, "edited": was_edited, "values": {}, "summary": f"Emitter 추가: {dev} {name}", "spec": spec, "scene": scene})
                del self._fix_undo[:-10]
            except ValueError as e:
                note = f"장면과 I/O에는 넣었지만 설계·래더에는 넣지 못했습니다({e}) — QA에서 AI에게 {dev}를 쓰게 하세요"
        self._qa_cache = self._part_cache = None
        return {"ok": True, **r, "note": note, "can_undo": bool(spec and not note)}

    def _timing(self, done_total=0):
        """타이밍 점검(timing.py): 기록에서 헛도는 설비를 찾는다 — 3초에 한 번만 다시 센다"""
        import timing
        now = time.time()
        c = getattr(self, "_timing_cache", None)
        if c and now - c[0] < 3:
            return c[1]
        found = []
        try:
            ctx = self._part_ctx()
            base = getattr(self, "_timing_done", None)
            if base is None or base[1] > done_total or now - base[0] > 120:      # 두 분 창마다 '그동안 끝까지 간 수'를 다시 잰다
                base = self._timing_done = (now, done_total)
            if ctx and self._rec:
                found = timing.analyze(list(self._rec.events), ctx["layout"], now, 120.0, done_total - base[1] if now - base[0] > 60 else None)
        except Exception:  # noqa: BLE001
            found = []
        self._timing_cache = (now, found)
        return found

    LOST_SEC = 45.0             # 옮기는 설비가 이만큼(그리고 보통 걸리던 시간의 4배 넘게) 돌았는데 다음 센서에 안 닿으면 '보이지 않을 수 있음'

    @staticmethod
    def _mark_lost(items, lines):
        """'있는 것처럼 나오는데 화면에 없는' 아이템을 가린다(사용자: "13번 아이템은 화면에 보이지도 않는데 있는 것처럼 나온다").
        Factory IO는 아이템 자리를 알려 주지 않아 추적은 센서와 순서 회로의 믿음이다 — 순서 회로가 그 구간의 단계에서 컨베이어를 계속 돌리는데도 다음 센서가 안 켜지면
        부품은 그 길 위에 없다(떨어졌거나 · 끼었거나 · 시작 센서가 부품 없이 켜져 줄이 헛 시작했다). 2026-11-25 Twin-Cell: 창고 구역 A가 X92로 시작해 컨베이어 넷을 466초 돌렸는데
        X21에 아무것도 안 왔고, 셀 2 창고가 구역 A를 기다려 창고 전체가 섰다. → state 'lost' + 이유(lost_why) — 화면이 [목록에서 지우기]·[이 줄 처음으로]를 낸다."""
        for it in items:
            if it.get("done") or not it.get("next") or not it.get("stuck"):
                continue
            q = it.get("line", -1)
            l = lines[q] if 0 <= q < len(lines) else None
            if not l:
                continue
            secs, typ = float(it.get("secs") or 0), it.get("typical")
            if secs < max(Api.LOST_SEC, 4 * typ if typ else 0):
                continue
            nm = lambda d: (d.get("name") or "").split(" | ")[-1] or d.get("dev", "")      # noqa: E731
            if l.get("k") == it.get("next_k"):
                on = [o for o in l.get("outs") or [] if o.get("on")]
                if not on:
                    continue                                  # 단계가 아무것도 안 돌리고 기다린다 — 진짜로 서 있는 것(보이는 아이템)
                it["lost_why"] = (f"순서 회로가 {it['next_k']}단계에서 {', '.join(o['dev'] + ' ' + nm(o) for o in on[:4])}를 {int(secs)}초째 돌리는데 "
                                  f"{nm(it['next'])}({it['next']['dev']})에 아무것도 안 닿았습니다 — 부품이 떨어졌거나 끼었거나, 처음부터 없었을 수 있습니다(시작 센서가 부품 없이 켜짐)")
            elif l.get("k") == 0 and not it.get("synthetic"):
                it["lost_why"] = f"{l.get('name', '')} 줄은 쉬고 있는데(0단계) 이 아이템만 {int(secs)}초째 남아 있습니다 — 추적이 어긋난 것으로 보입니다"
            else:
                continue
            it["lost"], it["state"] = True, "lost"

    def qa_item_drop(self, item_id, reset_line=False):
        """보이지 않는 아이템 정리: 추적 목록에서 지우고, reset_line이면 그 줄의 순서 회로를 0단계로(단계·복사 레지스터) — 헛 시작한 줄이 다른 줄을 막고 있을 때"""
        import flowgen
        st = self.qa_state()
        it = next((x for x in st.get("items") or [] if x["id"] == item_id), None)
        if not it:
            return {"ok": False, "error": "그 아이템은 이미 목록에서 사라졌습니다"}
        t = getattr(self, "_tracker", None)
        if t and not it.get("synthetic"):
            with t.lock:
                t.items = [x for x in t.items if x["id"] != item_id]
        note = ""
        if reset_line:
            sd = flowgen.seq_devs(it["line"])
            for d in (sd["step"], sd["copy"]):
                self._rt.plc.write(d, 0)
            seen = getattr(self, "_qa_seen", None)
            if seen:
                seen.pop(it["line"], None)
            note = f"{it.get('line_name', '')} 줄을 처음(0단계)으로 되돌렸습니다({sd['step']} = 0)"
        return {"ok": True, "note": note}

    def _track(self, key, norm, names, line_names, done_counts=None, prefabs=None):
        """QA 중이면 추적기를 (설계가 바뀌면 새로) 만들고 지금 아이템들을 돌려준다"""
        import itemtrack
        if not getattr(self, "_track_on", False):
            return []
        t = getattr(self, "_tracker", None)
        if t is None or getattr(t, "key", None) != key or t.stop.is_set():
            if t:
                t.stop.set()
            t = self._tracker = itemtrack.Tracker(itemtrack.checkpoints(norm), names, line_names,
                                                  counted=[bool(sq.get("end")) for sq in [norm] + list(norm.get("lines") or [])], prefabs=prefabs)
            t.key = key
            rt = self._rt
            t.start(rt.plc.read, alive=lambda: self._rt is rt and self._tracker is t)
        if done_counts is not None:
            t.note_done(done_counts)
        return t.view()

    def qa_item(self, item_id):
        """사용자가 짚은 아이템 → AI에게 줄 글(지나온 길 · 멈춘 구간 · 그 구간의 단계 · 곁 설비의 지금 값)과 배치도에 표시할 설비"""
        import itemtrack
        st = self.qa_state()
        it = next((x for x in st.get("items") or [] if x["id"] == item_id), None)
        if not it:
            return {"ok": False, "error": "그 아이템은 이미 끝 지점에 닿았거나 기록에서 사라졌습니다 — 배치도에서 다시 고르세요"}
        line = (st.get("lines") or [None])[it["line"]] if it["line"] < len(st.get("lines") or []) else None
        near, parts, equip = [], [], []
        try:
            lay = tutor.project_layout(self)
            ps = (lay or {}).get("parts") or []
            of = lambda d: next((p for p in ps if any(t.get("device") == d for t in p["tags"])), None)      # noqa: E731
            a, b = of(it["at"]["dev"]), of(it["next"]["dev"]) if it.get("next") else None
            a = a or b
            b = b or a
            if a and b:
                ax, az, bx, bz = a["x"], a["z"], b["x"], b["z"]
                L2 = (bx - ax) ** 2 + (bz - az) ** 2

                def dist(p):
                    t = 0 if not L2 else max(0.0, min(1.0, ((p["x"] - ax) * (bx - ax) + (p["z"] - az) * (bz - az)) / L2))
                    return ((p["x"] - ax - t * (bx - ax)) ** 2 + (p["z"] - az - t * (bz - az)) ** 2) ** 0.5

                for p in sorted(ps, key=dist):
                    outs = [t for t in p["tags"] if t.get("table") == "outputs" and t.get("device")]
                    reach = 1.6 + (p.get("len") or 0) / 2
                    if not outs or dist(p) > reach or len(near) >= 14:
                        continue
                    parts.append(p["i"])
                    equip.append(self._qa_equip(p, round(dist(p), 1)))
                    for t in outs:
                        try:
                            v = "ON" if self._rt.plc.read(t["device"]) else "OFF"
                        except Exception:  # noqa: BLE001
                            v = "?"
                        near.append(f"{t['device']} = {v}   {t.get('name', '')} ({p.get('prefab', '')}, {dist(p):.1f} m)")
                parts = [a["i"], b["i"]] + [i for i in parts if i not in (a["i"], b["i"])]
                sens = [self._qa_equip(a, 0, "지난 센서")] + ([self._qa_equip(b, 0, "다음 센서")] if b is not a else [])
                equip = sens + [e for e in equip if e["i"] not in (a["i"], b["i"])]
        except Exception:  # noqa: BLE001 — 배치를 못 읽어도 글은 준다
            pass
        nm = lambda x: (x.get("name") or "").split(" | ")[-1] or x["dev"]      # noqa: E731
        shown = f"아이템 #{it['id']} · {it['line_name']} · {nm(it['at'])}" + (f" → {nm(it['next'])} 구간 {int(it['secs'])}초째" if it.get("next") else "")
        return {"ok": True, "item": it, "text": itemtrack.item_text(it, line, near), "shown": shown, "parts": parts[:12],
                "ladder": self._qa_ladder(it["line"], it.get("next_k")), "equip": equip[:10]}

    def _qa_equip(self, p, dist, role=""):
        """설비 하나 → 화면에 보일 이름·종류·래더 장치(매핑된 것만) — 아이템·설비 카드의 '래더 정보'"""
        tags = [{"dev": t["device"], "name": (t.get("name") or "").split(" | ")[-1], "table": t.get("table", ""), "role": t.get("role", "")}
                for t in p.get("tags") or [] if t.get("device")]
        nm = next((t["name"] for t in p.get("tags") or [] if t.get("name")), "")
        return {"i": p["i"], "name": (p.get("names") or [nm.split(" | ")[-1] if nm else ""])[0] or p.get("prefab", ""), "group": p.get("group", ""),
                "prefab": p.get("prefab", ""), "dist": dist, "role": role, "tags": tags}

    def _qa_ladder(self, q, k=None):
        """줄 q의 래더 안쪽 장치(flowgen.seq_devs): 단계 레지스터 · 복사 · 완료 횟수 + 단계 k(없으면 지금 단계)의 켜는 출력 · 넘어가는 조건의 장치 · 단계 타이머"""
        import flowgen
        c = getattr(self, "_qa_cache", None)
        if not c:
            return None
        sc, norm = c[1], c[2]
        seqs = [norm] + list(norm.get("lines") or [])
        if not (0 <= q < len(seqs)):
            return None
        sq, sd = seqs[q], flowgen.seq_devs(q)
        names = {x["device"]: x["name"] for t in sc["tags"].values() for x in t if x.get("device")}
        nm = lambda d: {"dev": d, "name": names.get(d, "").split(" | ")[-1]}      # noqa: E731
        try:
            cur = int(self._rt.plc.read(sd["step"]) or 0)
        except Exception:  # noqa: BLE001
            cur = 0
        k = k or cur
        st = sq["steps"][k - 1] if 1 <= (k or 0) <= len(sq["steps"]) else None

        def timed(u):
            return bool(u) and (u.get("type") == "time" or any(timed(x) for x in u.get("conds") or []))

        out = {"line": q, "n": len(sq["steps"]), "regs": [{"dev": sd["step"], "what": "지금 단계(0 = 시작 지점 대기)"}, {"dev": sd["done"], "what": "완료 횟수"},
                                                          {"dev": sd["copy"], "what": "스캔 처음의 단계(복사)"}],
               "k": k if st else None, "step": st["name"] if st else "", "outs": [], "conds": [], "sets": [], "timer": None}
        if st:
            out["outs"] = [nm(d) for d in st["outs"]]
            out["conds"] = [nm(d) for d in flowgen.cond_devs(st["until"])]
            out["sets"] = [{**nm(x["dev"]), "value": x.get("value")} for x in st.get("sets") or []]
            if timed(st["until"]):
                out["timer"] = {"dev": f"T{sd['t'] + k}", "cur": f"TN{sd['t'] + k}", "what": f"{k}단계 시간(현재값 ×0.1초)"}
            try:
                out["cond"] = flowgen._cond_text(st["until"], {d: n.split(" | ")[-1] for d, n in names.items()})
            except Exception:  # noqa: BLE001
                out["cond"] = ""
        return out

    def qa_ladder(self, q, k=None):
        """화면용: 줄 q의 단계 레지스터·단계 k의 장치(설비 카드가 부른다)"""
        try:
            return self._qa_ladder(int(q), int(k) if k else None)
        except Exception:  # noqa: BLE001
            return None

    def qa_devs(self, devs):
        """화면이 보여 주는 장치들의 지금 값(아이템·설비 카드의 래더 정보를 1초마다 새로) — {장치: 값}"""
        out = {}
        if not self._rt:
            return out
        for d in list(devs or [])[:80]:
            try:
                v = self._rt.plc.read(str(d))
                out[d] = int(v) if isinstance(v, bool) or isinstance(v, int) else v
            except Exception:  # noqa: BLE001
                out[d] = None
        return out

    def qa_click(self, u, v, cam=None, aspect=None):
        """Factory IO 화면에서 누른 자리(u, v = 0~1, 왼쪽 위가 0) → 바닥의 자리(m) → 가장 가까운 추적 아이템, 없으면 가장 가까운 설비.
        지금 화면이 저장된 카메라 cam(번호)의 구도일 때만 맞는다(카메라의 자리·보는 점은 장면 파일에서). **화각은 60°로 어림** — PC에서 맞는지 확인 전."""
        import math
        lay = tutor.project_layout(self)
        cams = (lay or {}).get("cameras") or []
        try:
            c = cams[int(cam)]
        except (TypeError, ValueError, IndexError):
            return {"ok": False, "quiet": True, "error": "지금 화면이 어느 카메라인지 몰라 누른 자리를 알 수 없습니다 — 배치도에서 아이템(주황 점)을 누르세요"}
        if "cy" not in c:
            return {"ok": False, "quiet": True, "error": "이 카메라의 자리를 장면 파일에서 읽지 못했습니다 — 배치도에서 아이템을 누르세요"}
        C, P = (c["cx"], c["cy"], c["cz"]), (c["x"], c["py"], c["z"])
        f = [P[i] - C[i] for i in range(3)]
        n = math.sqrt(sum(x * x for x in f)) or 1.0
        f = [x / n for x in f]
        r = [f[2], 0.0, -f[0]]                               # 오른쪽 = up × forward (Unity 왼손 좌표)
        rn = math.hypot(r[0], r[2])
        if rn < 1e-6:                                         # 바로 위에서 내려다봄
            r, rn = [1.0, 0.0, 0.0], 1.0
        r = [x / rn for x in r]
        up = [f[1] * r[2] - f[2] * r[1], f[2] * r[0] - f[0] * r[2], f[0] * r[1] - f[1] * r[0]]
        th = math.tan(math.radians(60) / 2)
        asp = float(aspect or 16 / 9)
        sx, sy = (2 * float(u) - 1) * th * asp, (1 - 2 * float(v)) * th
        d = [f[i] + r[i] * sx + up[i] * sy for i in range(3)]
        h = P[1] if abs(P[1]) > 0.2 else 1.0                  # 부품이 놓이는 높이쯤
        if abs(d[1]) < 1e-6 or (h - C[1]) / d[1] <= 0:
            return {"ok": False, "quiet": True, "error": "누른 자리가 바닥에 닿지 않습니다(하늘 쪽) — 설비 위를 누르세요"}
        t = (h - C[1]) / d[1]
        x, z = C[0] + d[0] * t, C[2] + d[2] * t
        ps = lay["parts"]
        of = lambda dv: next((p for p in ps if any(tg.get("device") == dv for tg in p["tags"])), None)      # noqa: E731
        best = None
        for it in self.qa_state().get("items") or []:
            a, b = of(it["at"]["dev"]), of(it["next"]["dev"]) if it.get("next") else None
            a = a or b
            b = b or a
            if not a or it.get("done"):
                continue
            ix, iz = a["x"] + (b["x"] - a["x"]) * it["frac"], a["z"] + (b["z"] - a["z"]) * it["frac"]
            dd = math.hypot(ix - x, iz - z)
            if dd <= 3.0 and (best is None or dd < best[0]):
                best = (dd, it["id"])
        tagged = [p for p in ps if p["tags"]]
        part = min(tagged, key=lambda p: math.hypot(p["x"] - x, p["z"] - z))["i"] if tagged else None
        return {"ok": True, "x": round(x, 2), "z": round(z, 2), "item": best[1] if best else None, "part": part}

    # ---------- 자동 시운전 (trial.py) ----------
    def trial_info(self):
        """시운전 설정 창에 채울 것: 고를 수 있는 센서, 이 프로젝트의 장면에 저장해 둔 공정 설계의 시작·끝 지점·시작 버튼, 리셋할 수 있는지, 연결 상태"""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        m = self._rt.mapping
        names = m.get("names") or {}
        inputs = [{"dev": d, "name": names.get(d, "")} for d, _a in sorted((m.get("inputs") or {}).items(), key=lambda kv: kv[1])]
        scene = m.get("scene") or ""
        spec = self._spec_load(scene) if scene else None
        spec_text = ""
        if spec:
            try:
                import flowgen
                from gxw_ladder import factoryio
                sc = factoryio.read_scene(scene)
                spec_text = flowgen.spec_text(flowgen.normalize(spec, sc), sc)
            except Exception:  # noqa: BLE001 — 설계가 덜 채워졌으면 글 없이
                spec_text = ""
        known = {x["dev"] for x in inputs}
        pick = lambda k: str((spec or {}).get(k) or "").upper() if str((spec or {}).get(k) or "").upper() in known else ""  # noqa: E731
        if self._fio_ctl is None:
            try:
                self.fio_controls()                          # Run 태그가 이어져 있는지(장면을 리셋할 수 있는지)
            except Exception:  # noqa: BLE001
                pass
        link = self._rt.link
        return {"ok": True, "inputs": inputs, "start": pick("start"), "end": pick("end"), "start_btn": pick("start_btn"), "spec_text": spec_text,
                "can_reset": bool(self._fio_ctl and "run" in self._fio_ctl.get("ctl", {})), "connected": bool(link and link.connected),
                "ai_label": self._llm().label, "running": bool(self._trial and self._trial.state == "running")}

    def trial_start(self, cfg):
        """자동 시운전을 시작한다 — cfg = {start, end, start_btn, timeout, rounds, reset, spec_text, connect}. 화면은 trial_poll로 묻는다."""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        if self._trial and self._trial.state == "running":
            return {"ok": False, "error": "시운전이 이미 돌고 있습니다"}
        try:
            c = trial.normalize(cfg, set(self._rt.mapping.get("inputs") or {}))
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        if (cfg or {}).get("connect", True) and not (self._rt.link and self._rt.link.connected):
            srv = self._fio_server()                         # Factory IO가 연 포트로 붙는다(502가 아닐 수 있다)
            r = self.fio_connect({"fio_host": srv["host"], "fio_port": srv["port"], "mb_master": "tcp"} if srv else None)
            if not r.get("ok"):                             # fio_connect가 먼저 한 번 붙여 보고 결과를 준다
                return {"ok": False, "error": "Factory IO에 연결하지 못했습니다 — Factory IO에서 장면을 열고 FILE → DRIVERS → Modbus TCP/IP Server → CONNECT 한 뒤 다시 하세요"
                                              + (f" ({r.get('error')})" if r.get("error") else "")}
        self._trial = trial.Trial(self, c).start()
        return {"ok": True, "cfg": {k: v for k, v in c.items() if k != "spec_text"}}

    def fio_refresh_start(self, req=None):
        """Factory IO 새로 고침: 장면 다시 열기 → Modbus 서버 → 앱 연결 → 실행 → 확인(fiorefresh.py). req = {path, reopen}. 화면은 fio_refresh_poll로 묻는다."""
        if self._refresh and self._refresh.state == "running":
            return {"ok": False, "error": "새로 고침이 이미 돌고 있습니다"}
        req = req if isinstance(req, dict) else {}
        path = str(req.get("path") or ((self._rt.mapping.get("scene") or "") if self._rt else "") or self._ctl_scene or "")
        if req.get("reopen", True) is not False and path and self._scene_auto(path, "driver") == "ask":
            from gxw_ladder import factoryio
            try:
                drv = factoryio.read_scene(path)["modbus_server"]
            except Exception:  # noqa: BLE001
                drv = True
            if not drv:                                      # 드라이버를 바꿔야 하는데 아직 물어보지 않았다 → 화면이 묻고(sceneedit.js) 다시 부른다
                self._scene_ask_add(path, "driver")
                return {"ok": False, "scene_ask": self._scene_ask_payload(path), "retry": {"reopen": req.get("reopen", True), "path": path}}
        self._refresh = fiorefresh.Refresh(self, req)
        self._refresh.start()
        return {"ok": True, "refresh": self._refresh.view()}

    def fio_refresh_poll(self):
        return {"ok": True, "refresh": self._refresh.view() if self._refresh else None}

    def fio_refresh_stop(self):
        if self._refresh:
            self._refresh.stop.set()
        return {"ok": True}

    def trial_poll(self):
        if not self._trial:
            return {"ok": True, "trial": None}
        return {"ok": True, "trial": self._trial.view(), "can_undo": bool(self._fix_undo)}

    def trial_stop(self):
        if self._trial:
            self._trial.stop.set()
        return {"ok": True}

    def trial_revert(self):
        """이 시운전이 적용한 수정을 모두 되돌려 처음 래더로"""
        t = self._trial
        if not t or t.state == "running":
            return {"ok": False, "error": "되돌릴 시운전이 없거나 아직 돌고 있습니다"}
        n = 0
        while t.applied > 0 and self._fix_undo:
            r = self.fix_undo()
            if not r.get("ok"):
                return r
            t.applied -= 1
            n += 1
        return {"ok": True, "undone": n}

    def recent_events(self, seconds=40):
        """장치가 바뀐 순간의 기록(글) — 화면의 [기록 보기]와 MCP gxw_recent_events"""
        if not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        return {"ok": True, "text": self._rec.text(seconds=float(seconds or 40)), "now": self._rec.now_values()}

    def ask_stop(self, qid):
        ev = self._stops.get(qid)
        if ev:
            ev.set()
        return {"ok": True}

    # ---------- 프로젝트 열기 ----------
    def open_dialog(self, kind=None):
        """파일 고르기 — 대화상자는 이 창에서 연다. kind(시작 화면의 길): "csv" | "gxw" | "scene" → 그 종류를 먼저 보인다"""
        types = ("GX Works2 프로젝트 (*.gxw)", "명령어 목록 (*.csv;*.txt;*.il)", "Factory IO 장면 (*.factoryio)", "모든 파일 (*.*)")
        first = {"gxw": 0, "csv": 1, "scene": 2}.get(str(kind or ""))
        if first:
            types = (types[first],) + tuple(t for n, t in enumerate(types) if n != first)
        try:
            r = self._window.create_file_dialog(OPEN_DLG, file_types=types)
        except Exception as e:
            return {"ok": False, "error": f"파일 창을 열지 못했습니다: {e}"}
        if not r:
            return {"ok": True, "cancel": True}
        path = r[0] if isinstance(r, (list, tuple)) else r
        if str(path).lower().endswith(".factoryio"):         # 장면 파일 → 래더 만들기 창으로 (화면이 scene을 보고 연다)
            return {"ok": True, "scene": str(path)}
        return self.open_project(path)

    # ---------- 장면에서 래더 만들기 (scenegen.py) ----------
    def scene_pick(self):
        try:
            r = self._window.create_file_dialog(OPEN_DLG, file_types=("Factory IO 장면 (*.factoryio)", "모든 파일 (*.*)"))
        except Exception as e:
            return {"ok": False, "error": f"파일 창을 열지 못했습니다: {e}"}
        if not r:
            return {"ok": True, "cancel": True}
        return self.scene_info(r[0] if isinstance(r, (list, tuple)) else r, True)

    # ---------- 앱이 스스로 장면 파일을 고치는 일 — 허락(설정 scene_edit)과 기록(gxw_ladder.sceneguard) ----------
    # (2026-11-30: 다른 사람의 OPC 장면을 열어 QA를 켜자 앱이 묻지 않고 위 카메라 110대 · Modbus 제어 태그를 넣었다)
    SCENE_KINDS = {"cams": "설비 위 카메라(TOP …)를 장면에 넣기", "wire": "Factory IO 제어 태그(실행·일시정지·리셋·카메라·배속)를 Modbus 서버 칸에 잇기",
                   "driver": "장면의 드라이버를 Modbus TCP/IP Server로 바꾸기", "pace": "QA 중 원료 Emitter의 내보내는 간격을 병목에 맞추기"}

    def _scene_auto(self, path, kind="") -> str:
        """앱이 묻지 않고 이 장면 파일을 고쳐도 되는가 → 'yes' | 'no' | 'ask'(설정이 ask이고 이 장면에는 아직 대답이 없음).
        OPC로 붙는 프로젝트의 장면 · 지금 드라이버가 Modbus 서버도 '없음'도 아닌 장면(다른 드라이버로 저장된 장면) · Factory IO 기본 장면은 늘 'no'."""
        from gxw_ladder import factoryio
        p = str(path or "")
        if not p or not Path(p).is_file() or sceneguard.is_stock(p):
            return "no"
        m = (self._rt.mapping if getattr(self, "_rt", None) else None) or {}
        if m.get("opc_tags") and fiorefresh.same_file(m.get("scene") or "", p):
            return "no"
        try:
            sc = factoryio.read_scene(p)
        except Exception:  # noqa: BLE001
            return "no"
        if not sc.get("modbus_server") and sc.get("driver") not in ("", "없음"):
            return "no"
        st = self._settings.get()
        mode = str(st.get("scene_edit") or "ask")
        if mode == "never":
            return "no"
        if mode == "auto":
            return "yes"
        ok = (st.get("scene_edit_ok") or {}).get(sceneguard._key(p))
        return "yes" if ok is True else "no" if ok is False else "ask"

    def _scene_ask_add(self, path, kind):
        self.__dict__.setdefault("_scene_pending", {}).setdefault(sceneguard._key(path), {"path": str(path), "kinds": set()})["kinds"].add(kind)

    def _scene_ask_payload(self, path):
        """화면이 물을 글(설정이 ask이고 앱이 하려던 고침이 있을 때만) → {path, name, kinds, items[]} | None"""
        if not path:
            return None
        e = (self.__dict__.get("_scene_pending") or {}).get(sceneguard._key(path))
        if not e or not e["kinds"] or self._scene_auto(path) != "ask":
            return None
        ks = [k for k in ("driver", "wire", "cams", "pace") if k in e["kinds"]]
        return {"path": e["path"], "name": Path(e["path"]).name, "kinds": ks, "items": [self.SCENE_KINDS[k] for k in ks]}

    def scene_edit_answer(self, path, yes=True):
        """ask 설정에서 그 장면에 대한 대답을 기억한다(장면마다 한 번)"""
        st = self._settings.get()
        d = dict(st.get("scene_edit_ok") or {})
        d[sceneguard._key(path)] = bool(yes)
        self._settings.update(scene_edit_ok=d)
        if not yes:
            (self.__dict__.get("_scene_pending") or {}).pop(sceneguard._key(path), None)
        return {"ok": True, "yes": bool(yes)}

    def scene_edit_forget(self):
        """장면마다 한 대답을 모두 지운다 — 다음에 다시 묻는다"""
        self._settings.update(scene_edit_ok={})
        return {"ok": True}

    def scene_auto_apply(self, path=None):
        """허락을 받은 뒤 앱이 미뤄 둔 고침(제어 태그 잇기 · 위 카메라)을 한다 → {ok, done[], need_reopen}. 드라이버 바꾸기는 다음 새로 고침이 한다."""
        path = str(path or ((self._rt.mapping.get("scene") or "") if self._rt else ""))
        if self._scene_auto(path) != "yes":
            return {"ok": False, "error": "이 장면은 앱이 고치지 않게 되어 있습니다(설정 → Factory IO 장면 파일)"}
        e = (self.__dict__.get("_scene_pending") or {}).pop(sceneguard._key(path), None) or {"kinds": {"wire", "cams"}}
        done = []
        if "wire" in e["kinds"]:
            w = self.scene_wire_controls(path, auto=True)
            if w.get("added"):
                done.append(f"제어 태그 {len(w['added'])}개")
        if "cams" in e["kinds"]:
            self.__dict__.setdefault("_top_tried", set()).discard(path)
            n = self._ensure_top_cams(path)
            if n:
                done.append(f"설비 위 카메라 {n}대")
        return {"ok": True, "done": done, "need_reopen": bool(done), "path": path}

    def scene_edits(self, path=None, limit=60):
        """앱이 장면 파일을 고친 기록(최근 것 먼저) — 설정 창의 목록"""
        return {"ok": True, "edits": sceneguard.recent(int(limit or 60), path or None)}

    def scene_edit_undo(self, entry_id):
        """그 고침 전(그 세션의 첫 고침 전)으로 장면 파일을 되돌린다 — 지금 모습도 백업으로 남긴다. Factory IO는 다시 열어야 본다."""
        try:
            r = sceneguard.restore(str(entry_id))
        except (ValueError, OSError) as e:
            return {"ok": False, "error": str(e)}
        self._qa_cache = self._part_cache = None
        self._fio_ctl = None
        return {"ok": True, **r}

    def _ensure_top_cams(self, path) -> int:
        """장면 파일에 '설비 위 카메라'(TOP …)가 하나도 없으면 묻지 않고 만들어 넣는다(제어 태그도 같이 잇는다) → 넣은 수(있었거나 못 넣었으면 0).
        (사용자: "factoryio 파일 로드할 때 설비 위에 카메라부터 생성하고 시작해 그냥") 백업은 add_top_cameras가 남긴다. 같은 파일을 한 세션에 두 번 시도하지 않는다.
        Factory IO가 이미 그 장면을 열어 두었으면 다시 열어야 보인다(부르는 쪽이 알림·새로 고침)."""
        from gxw_ladder import factoryio
        p = str(path or "")
        tried = self.__dict__.setdefault("_top_tried", set())
        if not p or not p.lower().endswith(".factoryio") or not Path(p).is_file() or p in tried:
            return 0
        try:
            cams = [str(c.get("name") or "") for c in factoryio.read_layout(p).get("cameras") or []]
        except Exception:  # noqa: BLE001
            return 0
        if any(n.startswith(factoryio.TOP_PREFIX) for n in cams):                # 이미 있다(촘촘한 흐름 카메라 TOP F…는 배치도 줄의 [카메라 촘촘히]로 — 묻지 않고 다시 만들지는 않는다)
            tried.add(p)
            return 0
        allow = self._scene_auto(p, "cams")                  # 설정 scene_edit: ask면 화면이 물은 뒤(scene_auto_apply), never·OPC 장면이면 안 넣는다
        if allow != "yes":
            if allow == "ask":
                self._scene_ask_add(p, "cams")
            return 0
        tried.add(p)
        try:
            with sceneguard.actor("auto"):
                try:
                    factoryio.wire_controls(p)                # 카메라 태그가 안 이어져 있으면 같이(카메라를 바꾸려면 이 태그가 있어야 한다)
                except Exception:  # noqa: BLE001
                    pass
                try:
                    seg = self._item_segments(p)              # 설계가 이미 있으면 아이템이 지나는 구간 카메라도
                except Exception:  # noqa: BLE001
                    seg = None
                return int(factoryio.add_top_cameras(p, segments=seg).get("added") or 0)
        except Exception:  # noqa: BLE001 — 못 넣어도 장면을 여는 일은 계속한다
            return 0

    def scene_info(self, path, cams=False):
        """장면 파일의 태그(센서·액추에이터와 래더에서 쓸 장치 이름) — 만들기 전에 보여 준다. cams = 사용자가 이 파일을 골라 열었다 → 위 카메라가 없으면 먼저 만든다."""
        from gxw_ladder import factoryio
        top_made = self._ensure_top_cams(path) if cams else 0
        try:
            sc = factoryio.read_scene(path)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"장면 파일을 읽지 못했습니다 ({type(e).__name__}: {e})"}
        self._ctl_scene = str(path)                          # 공정 설계 창에서 고른 장면 — 실행·리셋·카메라 태그 주소는 이 파일에서
        if (self._fio_ctl or {}).get("scene") != str(path):
            self._fio_ctl = None
        try:
            layout = factoryio.read_layout(path, sc)         # 위에서 본 배치(설비 위치·저장된 카메라) — 못 읽어도 나머지는 된다
        except Exception:  # noqa: BLE001
            layout = None
        return {"ok": True, "scene": {**factoryio.scene_summary(sc), "tags": sc["tags"], "notes": sc["notes"]}, "spec": self._spec_load(path), "layout": layout,
                "cam_base": int(self._settings.get().get("fio_cam_first", 0)), "cam_tag": "camera" in factoryio.controls(sc),
                "ai_label": self._llm().label, "template": str(scenegen.DEFAULT_TEMPLATE) if scenegen.DEFAULT_TEMPLATE.exists() else "",
                "project": self._scene_project(path), "top_made": top_made, "scene_ask": self._scene_ask_payload(path) if cams else None}

    def scene_spec_suggest(self, path, emitter=None):
        """공정 설계의 첫 안: Emitter가 있는 쪽을 시작으로, 컨베이어 방향을 따라 흐름을 잡는다(flowauto.suggest — AI 없이, 장면 파일의 배치만으로)"""
        from gxw_ladder import factoryio
        try:
            sc = factoryio.read_scene(path)
            r = flowauto.suggest(sc, factoryio.read_layout(path, sc), None if emitter in (None, "") else int(emitter))
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"흐름을 잡지 못했습니다 ({type(e).__name__}: {e})"}
        return r

    def scene_spec_branch(self, path, route, part):
        """사용자가 배치도에서 짚은 설비에서 시작하는 분기(본 흐름 route = {parts, …}에서 갈라지는 것) — 앱이 못 찾은 분기점을 알려 줄 때"""
        from gxw_ladder import factoryio
        try:
            sc = factoryio.read_scene(path)
            lay = factoryio.read_layout(path, sc)
            r = route or {}                                  # 이미 잡은 줄 전부: 본 흐름 + 병렬 줄 + 다른 분기
            main = [int(i) for i in r.get("parts") or []] + [int(i) for x in (r.get("feeders") or []) + (r.get("branches") or []) for i in x.get("parts") or []]
            b = flowauto.branch(lay, main, int(part), None, loose=True)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"분기를 따라가지 못했습니다 ({type(e).__name__}: {e})"}
        if not b:
            return {"ok": False, "error": "그 설비는 분기로 넣을 수 없습니다 — 이미 어느 줄에 들어 있거나, 컨베이어·분류기가 아닙니다"}
        return {"ok": True, "branch": b}

    def scene_spec_revise(self, req):
        """지금 공정 설계를 사용자의 말대로 AI가 고친다 — req = {path, spec, feedback, route}. 오래 걸려 스레드에서, 화면은 scene_spec_poll로 묻는다."""
        from gxw_ladder import factoryio
        req = req or {}
        path, spec, fb = str(req.get("path") or ""), req.get("spec"), str(req.get("feedback") or "").strip()
        if not path or not isinstance(spec, dict):
            return {"ok": False, "error": "장면과 공정 설계가 있어야 합니다 — 먼저 [흐름 자동으로 잡기]를 누르거나 설계를 채우세요"}
        if not fb:
            return {"ok": False, "error": "어떻게 고칠지 적어 주세요"}
        jid = uuid.uuid4().hex[:10]
        job = self._scene_jobs[jid] = {"state": "working", "path": path}

        def run():
            try:
                sc = factoryio.read_scene(path)
                r = flowauto.revise(self._llm(), sc, factoryio.read_layout(path, sc), spec, fb, req.get("route"))
                job.update(state="ready", result=r)
            except (ValueError, llm.LLMError) as e:
                job.update(state="error", error=str(e))
            except Exception as e:  # noqa: BLE001
                job.update(state="error", error=f"{type(e).__name__}: {e}")

        threading.Thread(target=run, daemon=True).start()
        return {"ok": True, "id": jid}

    def scene_spec_poll(self, jid):
        job = self._scene_jobs.get(jid)
        if not job:
            return {"ok": False, "error": "그 작업이 없습니다"}
        return {"ok": True, "state": job["state"], "error": job.get("error"), "result": job.get("result")}

    def _spec_file(self, scene_path):
        import hashlib
        p = Path(str(scene_path))
        return DATA / "specs" / f"{re.sub(r'[^0-9A-Za-z가-힣_-]', '_', p.stem)[:40]}_{hashlib.md5(str(p).lower().encode()).hexdigest()[:8]}.json"

    # ---- 검증된 판(proven.py): 실제로 끝까지 돈 줄의 모양을 적어 둔다 → 고치기 전에 '잘 돌던 것을 건드리는가'를 가린다
    def _proven_file(self, scene_path):
        f = self._spec_file(scene_path)
        return f.with_name(f.stem + ".proven.json")

    def _proven_start(self):
        """줄마다 단계 레지스터를 0.1초마다 읽어 끝까지 돈 바퀴를 센다(PLC가 RUN이고 장면에 설계가 있을 때만). 시험 중에는 안 돈다."""
        import os
        if getattr(self, "_proven_thread", None) or os.environ.get("PYTEST_CURRENT_TEST"):
            return
        import flowgen
        import proven

        def loop():
            scene = spec = watch = None
            t_spec = 0.0
            while True:
                time.sleep(0.1)
                try:
                    rt = self._rt
                    if not rt or not rt.running or not self._loaded:
                        continue
                    now = time.time()
                    if now - t_spec >= 10:                   # 설계는 10초에 한 번 파일에서(고친 것이 곧 반영된다)
                        t_spec = now
                        sc = rt.mapping.get("scene") or ""
                        sp = self._spec_load(sc) if sc else None
                        if sc != scene:
                            scene, watch = sc, (proven.Watch(proven.load(self._proven_file(sc))) if sc else None)
                        spec = sp if isinstance(sp, dict) and sp.get("steps") else None
                    if not watch or not spec:
                        continue
                    ks = {}
                    for name, q, _n, _o in proven.units(spec):
                        try:
                            ks[name] = int(rt.plc.read(flowgen.seq_devs(q)["step"]) or 0)
                        except Exception:  # noqa: BLE001
                            pass
                    if watch.feed(spec, ks, now):
                        proven.save(self._proven_file(scene), watch.proven)
                except Exception:  # noqa: BLE001
                    time.sleep(1)

        self._proven_thread = threading.Thread(target=loop, daemon=True)
        self._proven_thread.start()

    def proven_info(self):
        """지금 설계가 검증된 판(끝까지 돈 것을 본 모양)과 어디가 다른가 — AI 도구 gxw_proven · 고치기 전 판단"""
        import proven
        scene, spec = self._design()
        if not scene:
            return {"ok": False, "error": spec}
        p = proven.load(self._proven_file(scene))
        return {"ok": True, "scene": scene, "proven": p, "spec": spec, **proven.diff(spec, p)}

    def _spec_load(self, scene_path):
        """이 장면에 저장해 둔 공정 설계(없으면 None) — 화면에서 고친 그대로(검사 전)"""
        f = self._spec_file(scene_path)
        for _try in range(4):                                # 쓰는 도중에 읽으면 반쪽 글이다 — 잠깐 뒤 다시(예전엔 그 한 번의 실패가 '설계 없음'이 돼 다른 장면의 설계로 덮어썼다)
            try:
                return json.loads(f.read_text(encoding="utf-8"))
            except FileNotFoundError:
                return None
            except (OSError, ValueError):
                time.sleep(0.15)
        return None

    def scene_spec_save(self, path, spec):
        """공정 설계를 장면별로 저장(data/specs) — 다음에 그 장면을 고르면 그대로 나온다"""
        if not path or not isinstance(spec, dict):
            return {"ok": False, "error": "저장할 설계가 없습니다"}
        spec = scenegen.enforce(self, path, None, spec)     # 저장하는 설계에도 같은 것(벨트는 이유 없이 서지 않게 · 턴테이블은 가운데에서) — 래더와 설계가 같게
        f = self._spec_file(path)
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_name(f.name + ".tmp")                  # 통째로 바꿔치기 — 읽는 쪽이 반쪽 파일을 보지 않게
        tmp.write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
        try:                                                 # 줄 수가 크게 줄어드는 저장(설계를 통째로 바꿈)은 예전 것을 남긴다
            old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
            if isinstance(old, dict) and len(old.get("lines") or []) - len(spec.get("lines") or []) >= 3:
                shutil.copyfile(f, f.with_name(f.name + time.strftime(".bak-%Y%m%d-%H%M%S")))
        except Exception:  # noqa: BLE001
            pass
        os.replace(tmp, f)
        return {"ok": True}

    # ---- 공정 설계할 때 실물로 알아보기: 지금 값(센서 불)·액추에이터 잠깐 켜기
    def _fio_server(self):
        """응답하는 Factory IO Modbus 서버 — 찾는 데 tasklist·netstat을 쓰므로 15초 동안 기억한다(읽다가 실패하면 버린다)"""
        from gxw_ladder import factoryio
        now = time.time()
        if not self._fio_srv or now - self._fio_srv_at > 15:
            _proc, self._fio_srv, _live = factoryio.find_server(self._settings.get())
            self._fio_srv_at = now
        return self._fio_srv

    def scene_live(self):
        """Factory IO의 지금 값(표마다 주소 순 목록) — 공정 설계 창이 열려 있는 동안 주기적으로 부른다"""
        from gxw_ladder import factoryio
        srv = self._fio_server()
        if not srv:
            return {"ok": False, "error": "Factory IO의 Modbus 서버가 응답하지 않습니다 — Factory IO에서 장면을 열고 FILE → DRIVERS → Modbus TCP/IP Server → CONNECT"}
        try:
            return {"ok": True, "server": srv, "live": factoryio.read_live(srv["host"], srv["port"], int(self._settings.get()["fio_unit"]))}
        except Exception as e:  # noqa: BLE001
            self._fio_srv = None
            return {"ok": False, "error": f"Factory IO에서 값을 읽지 못했습니다 ({type(e).__name__}: {e})"}

    def scene_pulse(self, addr, sec=1.5):
        """액추에이터(코일)를 잠깐 켰다 끈다 — 어느 설비인지 Factory IO 화면에서 알아보려고.
        앱이 연결돼 RUN 중이고 그 주소가 PLC 장치에 매핑돼 있으면 그 장치를 잠깐 강제하고(프로그램이 덮어쓰지 못하게), 아니면 Factory IO에 직접 쓴다."""
        from gxw_ladder import factoryio
        try:
            addr, sec = int(addr), min(5.0, max(0.3, float(sec or 1.5)))
        except (TypeError, ValueError):
            return {"ok": False, "error": "주소가 잘못됐습니다"}
        if not 0 <= addr <= 65535:
            return {"ok": False, "error": "주소가 잘못됐습니다"}
        rt = self._rt
        dev = {a: d for d, a in ((rt.mapping.get("outputs") or {}) if rt else {}).items()}.get(addr)
        through_plc = bool(dev and rt.link and rt.link.connected and rt.running)
        srv = None if through_plc else self._fio_server()
        if not through_plc and not srv:
            return {"ok": False, "error": "Factory IO의 Modbus 서버가 응답하지 않습니다 — 드라이버를 CONNECT 하세요"}
        unit = int(self._settings.get()["fio_unit"])

        def put(v):
            if through_plc:
                (rt.plc.force(dev, True) if v else rt.plc.unforce(dev))
                if not v:
                    rt.plc.write(dev, False)
            else:
                FactoryIOLink.extra["coils"][addr] = v
                factoryio.write_control(srv["host"], srv["port"], unit, "outputs", addr, v)
                if not v:
                    FactoryIOLink.extra["coils"].pop(addr, None)

        try:
            put(True)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"Factory IO에 쓰지 못했습니다 ({type(e).__name__}: {e})"}
        threading.Timer(sec, lambda: self._quiet(put, False)).start()
        return {"ok": True, "device": dev if through_plc else None, "sec": sec}

    def project_layout(self):
        """지금 프로젝트에 이어진 장면의 배치도(Factory IO 화면 창의 배치도용) — 태그의 장치는 이 프로젝트의 매핑대로.
        이어진 장면이 없으면 이유를 돌려준다(자동 세팅이나 장면에서 래더 만들기로 이어진다)."""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        lay = tutor.project_layout(self)
        if not lay:
            return {"ok": False, "quiet": True, "error": "이 프로젝트에 이어진 Factory IO 장면이 없습니다 — [연결 대상 · I/O]의 자동 세팅에서 장면을 고르거나, 장면에서 래더를 만들면 이어집니다"}
        from gxw_ladder import factoryio
        try:
            cam_tag = "camera" in factoryio.controls(factoryio.read_scene(lay["path"]))
        except Exception:  # noqa: BLE001
            cam_tag = False
        cam_tag = cam_tag or bool(self._opc_camera())
        lay["top_h"] = factoryio.TOP_VIEW[1]                 # 위 카메라의 지금 기준 높이 — 장면에 든 것이 예전 높이면 화면이 다시 만들지 묻는다
        return {"ok": True, "layout": lay, "name": Path(lay["path"]).stem, "cam_base": int(self._settings.get().get("fio_cam_first", 0)), "cam_tag": cam_tag,
                "stamp": self.scene_stamp().get("stamp", 0)}

    def scene_stamp(self):
        """이어진 장면 파일의 저장 시각 — 화면이 3초마다 물어, 바뀌었으면(사용자가 Factory IO에서 구조를 바꿔 저장) 배치도·흐름을 다시 읽는다."""
        scene = (self._rt.mapping.get("scene") or "") if self._rt else ""
        try:
            return {"ok": True, "stamp": Path(scene).stat().st_mtime if scene else 0}
        except OSError:
            return {"ok": True, "stamp": 0}

    def scene_wire_controls(self, path=None, auto=False):
        """장면 파일에 Factory IO 제어 태그(Run·Pause·Reset·Camera Position·Running·Paused)를 빈 주소에 이어 준다 — 백업을 남기고 그 줄들만 고친다.
        path를 안 주면 이 프로젝트에 이어진 장면. Factory IO는 장면을 다시 열어야 바뀐 것을 본다(열려 있는 장면을 저장하면 도로 덮인다).
        auto = 앱이 스스로 하는 것(자동 연결·QA 시작) → 설정 scene_edit을 따른다(ask면 고치지 않고 skipped 'ask' — 화면이 묻는다). 화면의 단추(확인 창)는 auto=False."""
        from gxw_ladder import factoryio
        path = path or ((self._rt.mapping.get("scene") or "") if self._rt else "")
        if not path:
            return {"ok": False, "error": "어느 장면 파일인지 알 수 없습니다 — [Factory IO 장면에서 래더 만들기] 창에서 장면을 고른 뒤 하세요"}
        if auto:
            allow = self._scene_auto(path, "wire")
            if allow != "yes":
                try:
                    need = bool(factoryio.wire_plan(factoryio._scene_text(path)[2])[1])
                except Exception:  # noqa: BLE001
                    need = False
                if allow == "ask" and need:
                    self._scene_ask_add(path, "wire")
                return {"ok": True, "added": [], "skipped": allow if need else "", "path": str(path)}
        try:
            with sceneguard.actor("auto" if auto else sceneguard.who()):
                r = factoryio.wire_controls(path)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        except OSError as e:
            return {"ok": False, "error": f"장면 파일을 고치지 못했습니다 — Factory IO가 그 파일을 잡고 있으면 장면을 닫고 다시 하세요 ({e})"}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"장면 파일을 고치지 못했습니다 ({type(e).__name__}: {e})"}
        self._fio_ctl, self._ctl_scene = None, str(path)     # 제어 태그 주소를 이 장면에서 다시 읽게
        return {"ok": True, **r}

    def scene_add_cameras(self, path=None, opts=None):
        """장면 파일에 구역마다 저장 카메라를 만들어 넣는다(배치도에서 설비를 누르면 그 구역으로 가게) — 백업을 남긴다. Factory IO는 장면을 다시 열어야 본다."""
        from gxw_ladder import factoryio
        path = path or ((self._rt.mapping.get("scene") or "") if self._rt else "")
        if not path:
            return {"ok": False, "error": "어느 장면 파일인지 알 수 없습니다 — [Factory IO 장면에서 래더 만들기] 창에서 장면을 고른 뒤 하세요"}
        try:
            o = opts if isinstance(opts, dict) else {}             # {radius 구역 크기(m), dist 거리 배율, views 방향 여럿}
            return {"ok": True, **factoryio.add_area_cameras(path, float(o.get("radius") or 5.0), float(o.get("dist") or 1.0), o.get("views"))}
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        except OSError as e:
            return {"ok": False, "error": f"장면 파일을 고치지 못했습니다 — Factory IO가 그 파일을 잡고 있으면 장면을 닫고 다시 하세요 ({e})"}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"장면 파일을 고치지 못했습니다 ({type(e).__name__}: {e})"}

    def _item_segments(self, path):
        """아이템이 지나는 구간들(설계의 줄마다 지나가는 센서의 이웃한 둘) → [{name 'S줄-번호 - A→B', x, z(가운데), span(길이 m)}] — 구간마다 위 카메라를 만든다.
        이름의 번호 = 아이템 추적의 idx(지난 센서의 차례) → 화면이 아이템의 (줄, idx)로 그 카메라를 찾는다."""
        import itemtrack
        try:
            ctx = self._part_ctx() if self._rt else None
            if not ctx or not ctx["norm"] or os.path.normcase(str(ctx["scene"])) != os.path.normcase(str(path)):
                return []
            parts = ctx["layout"]["parts"]
            of = lambda d: next((p for p in parts if any(t.get("device") == d for t in p["tags"])), None)      # noqa: E731
            out = []
            for q, cps in enumerate(itemtrack.checkpoints(ctx["norm"])):
                for i in range(len(cps)):
                    a = of(cps[i]["dev"])
                    b = of(cps[i + 1]["dev"]) if i + 1 < len(cps) else a
                    a, b = a or b, b or a
                    if not a:
                        continue
                    nm = lambda p: (next((t["name"] for t in p["tags"] if t.get("name")), p["prefab"])).split(" | ")[-1][:14]      # noqa: E731
                    out.append({"name": f"S{q}-{i:02d} - {nm(a)}→{nm(b)}", "x": (a["x"] + b["x"]) / 2, "z": (a["z"] + b["z"]) / 2,
                                "span": ((a["x"] - b["x"]) ** 2 + (a["z"] - b["z"]) ** 2) ** 0.5})
            return out[:80]
        except Exception:  # noqa: BLE001
            return []

    def scene_top_cameras(self, path=None, auto=False):
        """설비마다 바로 위에서 보는 카메라를 장면 파일에 넣는다(설비를 누르면 곧바로 그 구도로 가게) — 백업을 남긴다. Factory IO는 장면을 다시 열어야 본다.
        auto = 사용자가 단추로 시킨 것이 아니라 화면이 알아서 부른 것(설비를 눌렀는데 위 카메라가 없음) → 설정 scene_edit을 따른다."""
        from gxw_ladder import factoryio
        path = path or ((self._rt.mapping.get("scene") or "") if self._rt else "")
        if not path:
            return {"ok": False, "error": "어느 장면 파일인지 알 수 없습니다 — [Factory IO 장면에서 래더 만들기] 창에서 장면을 고른 뒤 하세요"}
        if auto:
            allow = self._scene_auto(path, "cams")
            if allow != "yes":
                if allow == "ask":
                    self._scene_ask_add(path, "cams")
                return {"ok": False, "skipped": allow, "scene_ask": self._scene_ask_payload(path)}
        try:
            return self._scene_top_cameras(path, auto)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        except OSError as e:
            return {"ok": False, "error": f"장면 파일을 고치지 못했습니다 — Factory IO가 그 파일을 잡고 있거나 쓸 수 없는 파일입니다 ({e})"}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"장면 파일을 고치지 못했습니다 ({type(e).__name__}: {e})"}

    def _scene_top_cameras(self, path, auto=False):
        from gxw_ladder import factoryio
        with sceneguard.actor("auto" if auto else sceneguard.who()):
            factoryio.wire_controls(path)                    # 카메라 태그가 안 이어져 있으면 같이(다시 여는 김에)
            return {"ok": True, **factoryio.add_top_cameras(path, segments=self._item_segments(path))}

    def scene_camera_edit(self, path=None, req=None):
        """배치도에서 우클릭: 고른 자리에 카메라를 넣거나({op "add", x, z, label, dist, views}) 넣은 것을 지운다({op "remove", name}) — 장면 파일을 고친다(백업)."""
        from gxw_ladder import factoryio
        path = path or ((self._rt.mapping.get("scene") or "") if self._rt else "")
        o = req if isinstance(req, dict) else {}
        if not path:
            return {"ok": False, "error": "어느 장면 파일인지 알 수 없습니다 — [Factory IO 장면에서 래더 만들기] 창에서 장면을 고른 뒤 하세요"}
        try:
            if o.get("op") == "remove":
                return {"ok": True, **factoryio.remove_camera(path, o.get("name"))}
            if o.get("op") == "move":                        # 배치도에서 카메라 자리(검은 점)를 끌어 옮김
                return {"ok": True, **factoryio.move_camera(path, o.get("name"), float(o["cx"]), float(o["cz"]))}
            return {"ok": True, **factoryio.add_camera(path, float(o["x"]), float(o["z"]), o.get("label") or "", float(o.get("dist") or 1.0), o.get("views"))}
        except (ValueError, KeyError, TypeError) as e:
            return {"ok": False, "error": str(e) if isinstance(e, ValueError) else "카메라를 둘 자리를 알 수 없습니다"}
        except OSError as e:
            return {"ok": False, "error": f"장면 파일을 고치지 못했습니다 — Factory IO가 그 파일을 잡고 있으면 장면을 닫고 다시 하세요 ({e})"}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"장면 파일을 고치지 못했습니다 ({type(e).__name__}: {e})"}

    def _ctl_use(self, path):
        """제어 태그 주소를 이 장면 파일에서 읽어 둔다(추측하지 않는다) — 이미 그 장면이면 그대로"""
        import os
        from gxw_ladder import factoryio
        path = str(path)
        cur = self._fio_ctl or {}
        if cur.get("scene") and os.path.normcase(cur["scene"]) == os.path.normcase(path) and cur.get("server"):
            return
        self._ctl_scene = path
        self._fio_ctl = {"server": self._fio_server(), "ctl": factoryio.controls(factoryio.read_scene(path)), "scene": path}

    OPC_CAM = "GXW_CAMERA"                                   # OPC 장면에서 FACTORY I/O (Camera Position)에 이은 항목의 이름

    def _opc_camera(self, path=None):
        """지금 프로젝트가 OPC로 붙고 카메라 항목이 매핑에 있으면 그 PLC 장치, 아니면 None. path가 다른 장면이면 None."""
        m = self._rt.mapping if self._rt else {}
        if path and m.get("scene") and not fiorefresh.same_file(m["scene"], path):
            return None
        return next((t["dev"] for t in m.get("opc_tags") or [] if t.get("name") == self.OPC_CAM), None)

    def scene_camera(self, index, path=None):
        """Factory IO를 저장된 카메라로 전환(FACTORY I/O (Camera Position) 태그) — index = 장면 파일의 카메라 순서(0부터) + 설정 fio_cam_first.
        path = 지금 보고 있는 장면 파일(공정 설계 창·배치도) — 주면 그 파일의 태그 주소를 쓴다. 안 주면 fio_controls가 정한 장면."""
        cam = self._opc_camera(path)
        if cam:                                              # OPC로 붙는 장면: 카메라에 이은 OPC 항목(이름 OPC_CAM)의 장치에 번호를 쓴다
            try:
                n = int(index) + int(self._settings.get().get("fio_cam_first", 0))
            except (TypeError, ValueError):
                return {"ok": False, "error": "카메라 번호가 잘못됐습니다"}
            plc = self._rt.plc
            if plc.read(cam) == n:                           # 같은 번호를 다시 쓰면 Factory IO는 가만히 있다(사용자가 마우스로 돌려 놓았을 때) — 옆 번호를 거쳐 다시
                plc.write(cam, n - 1 if n else n + 1)
                time.sleep(0.35)
            plc.write(cam, n)
            return {"ok": True, "wrote": n, "addr": cam, "running": True, "can_run": False}
        if path:
            try:
                self._ctl_use(path)
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "error": f"장면 파일을 읽지 못했습니다 ({type(e).__name__}: {e})"}
            if not self._fio_ctl["server"]:
                return {"ok": False, "error": "Factory IO의 Modbus 서버가 응답하지 않습니다 — DRIVERS 화면에서 Modbus TCP/IP Server를 CONNECT 하세요"}
        if self._fio_ctl is None:
            r = self.fio_controls()
            if not r.get("ok"):
                return r
        if "camera" not in (self._fio_ctl or {}).get("ctl", {}):
            return {"ok": False, "quiet": True, "need_wire": True, "error": "이 장면의 드라이버에 FACTORY I/O (Camera Position) 태그가 주소에 이어져 있지 않아 카메라를 바꿀 수 없습니다 — "
                                                         "Factory IO의 DRIVERS 화면에서 Holding Registers 칸에 끌어 놓으세요"}
        try:
            n = int(index) + int(self._settings.get().get("fio_cam_first", 0))
        except (TypeError, ValueError):
            return {"ok": False, "error": "카메라 번호가 잘못됐습니다"}
        r = self.fio_control("camera", n)
        if r.get("ok"):                                      # 무엇을 어디에 썼는지, Factory IO가 실행 중인지 — 화면이 안 바뀔 때 이유를 알 수 있게
            st = self.fio_ctl_state().get("state") or {}
            run = st.get("running", st.get("run"))
            r.update(wrote=n, addr=self._fio_ctl["ctl"]["camera"]["addr"], running=None if run is None else bool(run),
                     readback=st.get("camera"), can_run="run" in self._fio_ctl["ctl"])
        return r

    def scene_scenes(self):
        """이 PC의 장면 파일 목록(최근 저장 순) — 고르기 쉽게"""
        from gxw_ladder import factoryio
        try:
            return {"ok": True, "scenes": [{"path": x["path"], "name": x["name"]} for x in factoryio.rank_scenes(None)[:40]]}
        except Exception:  # noqa: BLE001
            return {"ok": True, "scenes": []}

    def scene_generate(self, req):
        """req = {path, goal, spec(공정 설계), mode rule|ai}. rule = 설계대로 규칙으로(AI 없이), ai = AI가 쓴다(설계가 있으면 그것을 따르게).
        AI가 래더를 쓰는 데 오래 걸리므로 스레드에서 — 화면은 scene_generate_poll로 묻는다."""
        req = req or {}
        path = str(req.get("path") or "")
        if not path:
            return {"ok": False, "error": "장면 파일을 고르세요"}
        jid = uuid.uuid4().hex[:10]
        job = self._scene_jobs[jid] = {"state": "working", "path": path}
        for k in list(self._scene_jobs)[:-6]:
            self._scene_jobs.pop(k, None)

        spec, mode = req.get("spec") or None, str(req.get("mode") or "ai")
        if spec:
            self.scene_spec_save(path, spec)

        def run():
            try:
                if mode == "rule":                           # 공정 설계대로 규칙으로 (AI 없이)
                    job.update(state="ready", plan=scenegen.from_spec(self, path, spec))
                else:
                    plan = scenegen.generate(self, self._llm(), path, str(req.get("goal") or "")[:3000], spec, progress=lambda t: job.update(progress=t))
                    if plan.get("design"):                   # AI가 채운 설계 — 이 장면의 설계로 저장(나중에 [설계 고치기]가 이 설계에서 이어 간다). 화면에서 고친 방향 같은 것은 그대로
                        if isinstance(spec, dict) and spec.get("ui"):
                            plan["design"]["ui"] = spec["ui"]
                        if plan.get("ai"):                   # AI가 임의로 정한 것(분류 기준·시간…) — 설계와 같이 두었다가 돌려 본 뒤 QA에서 묻는다(design_info의 assumed)
                            plan["design"].setdefault("ui", {})["assumed"] = plan["ai"].get("questions") or []
                        self.scene_spec_save(path, plan["design"])
                    job.update(state="ready", plan=plan)
            except (ValueError, llm.LLMError) as e:
                job.update(state="error", error=str(e))
            except Exception as e:  # noqa: BLE001
                job.update(state="error", error=f"{type(e).__name__}: {e}")

        threading.Thread(target=run, daemon=True).start()
        return {"ok": True, "id": jid}

    def scene_generate_poll(self, jid):
        job = self._scene_jobs.get(jid)
        if not job:
            return {"ok": False, "error": "그 작업이 없습니다"}
        plan = job.get("plan")
        return {"ok": True, "state": job["state"], "error": job.get("error"), "progress": job.get("progress") or "",
                "plan": {k: v for k, v in plan.items() if k not in ("scene", "spec")} if plan else None}

    def scene_open(self, jid, name=""):
        """만든 래더를 새 프로젝트로 연다(매핑·이름은 장면대로, Factory IO가 켜져 있으면 그 Modbus 주소도)"""
        job = self._scene_jobs.get(jid)
        if not job or job.get("state") != "ready":
            return {"ok": False, "error": "열 래더가 없습니다"}
        plan = job["plan"]
        if not plan["il"]:
            return {"ok": False, "error": "AI가 래더를 내지 않았습니다"}
        stem = re.sub(r"[^0-9A-Za-z가-힣_\- ]", "", str(name or plan["scene"]["name"] or "scene")).strip() or "scene"
        r = self.new_project(stem, plan["il"], job["path"], plan["names"])
        if r.get("ok"):
            r["template"] = plan["template"]
        return r

    def open_project(self, path, program=None):
        path = os.path.abspath(str(path))               # 최근 파일·매핑 파일 이름이 어디서 켰는지에 따라 달라지지 않게
        if path.lower().endswith(".factoryio"):         # 장면 파일 → 래더 만들기 창으로 (명령 목록으로 읽으면 래더가 XML 줄로 깨진다)
            self._drop_recent(path)
            return {"ok": True, "scene": path}
        try:
            loaded = gxw_ladder.load_any(path, program)
        except FileNotFoundError:
            self._drop_recent(path)
            return {"ok": False, "error": f"파일이 없습니다: {path}"}
        except ValueError as e:
            if "장면(XML)" in str(e):
                self._drop_recent(path)                 # 예전 판이 최근 목록에 넣어 둔 것 — 다시 켤 때 또 열지 않게
            return {"ok": False, "error": str(e)}
        except Exception as e:
            return {"ok": False, "error": f"읽지 못했습니다 ({type(e).__name__}: {e})"}
        if not loaded.instructions:
            return {"ok": False, "error": "프로그램(명령어)을 찾지 못했습니다"}
        if not getattr(self, "_work_busy", False):
            self._work_auto()                               # 떠나는 작업을 세이브 파일로(돌아올 수 있게)
            self._work_conn(loaded)                         # 이 작업의 연결 방식(Modbus·OPC·주소)을 세이브에서 되살린다 — 설정은 앱에 하나라 다른 작업에서 바꾸면 달라져 있었다
        self._original = loaded.instructions
        self._edited = False
        ef = self._edit_file(loaded)
        if ef.exists():                                 # 저장해 둔 편집본이 있으면 그것으로
            try:
                loaded.instructions = self._with_raw(load_il(ef))
                self._edited = True
            except (OSError, ValueError):
                pass
        self._adopt_mapping(loaded)
        self.mb_server_stop()                           # 매핑이 프로젝트마다 달라 서버·슬레이브는 끈다
        with self._rt_lock:
            if self._rt:
                self._rt.stop()
            self._loaded = loaded
            self._rt = Runtime(loaded.instructions, self._mapping_for(loaded))
            self._rt.running = False                    # 처음엔 정지 상태로 연다
            self._rt.start()
        resumed = self._plc_resume(loaded)                  # 앱을 다시 켜도 하던 그대로: Factory IO가 그대로 돌고 있으면 PLC 메모리(단계·칸 표·카운터)와 RUN을 되살린다
        s = self._settings.get()
        auto = {}
        if resumed:
            auto["resumed"] = resumed
        if s.get("open_autoconnect") in ("modbus", "both"):
            r = self.fio_connect()
            auto["modbus"] = r.get("ok", False) or r.get("error", "")
        if s.get("open_autoconnect") in ("opc", "both"):
            r = self.opc_start()
            auto["opc"] = r.get("ok", False) or r.get("error", "")
        if resumed and resumed.get("reset"):                # 앱이 꺼진 동안 공장이 돌았다 — 메모리를 되살리지 않았다 → 연결이 붙으면 확인되는 리셋으로 처음부터(그 전에는 RUN하지 않는다)
            auto["reset"] = resumed.get("why")
            threading.Thread(target=self._resume_reset, args=(resumed,), daemon=True).start()
        elif s.get("open_autorun") or (resumed and resumed.get("running")):
            self._rt.running = True
            auto["run"] = True
        if resumed and resumed.get("running") and self._rt.mapping.get("opc_tags") and not resumed.get("reset"):
            # OPC 장면: 앱이 꺼지며 화면의 ‖로 멈춰 두었다 — 실제로 일시정지인지 막대를 보고 푼다(안 풀리면 공장이 멈춘 채 남는다 — 2026-12-07).
            # 켠 직후에는 창을 붙이느라 자리가 움직여 누르지 못할 수 있다 → 1분 동안 되풀이
            def unpause_screen():
                time.sleep(4)
                for k in range(10):
                    r = self._fio_pause_screen(False, [-1, 0])
                    print(f"[일시정지 풀기] {time.strftime('%H:%M:%S')} {k + 1}번째: {r}", flush=True)
                    if r.get("ok"):
                        return
                    time.sleep(4)
            threading.Thread(target=unpause_screen, daemon=True).start()
        elif resumed and resumed.get("paused"):              # 앱이 꺼지며 멈춰 둔 공장을 이어서 — 연결이 붙고 PLC가 돈 뒤 일시정지를 푼다
            def unpause():
                for _ in range(20):
                    time.sleep(1)
                    if self._rt and self._rt.link and self._rt.link.connected and self._fio_pause_direct(False):
                        return
                self._fio_pause_direct(False)
            threading.Thread(target=unpause, daemon=True).start()
        self._auto = auto
        self._plc_keep_start()
        rec = [r for r in s["recent"] if r.get("path") != str(path)]
        rec.insert(0, {"path": str(path), "title": loaded.title, "at": time.strftime("%Y-%m-%d %H:%M")})
        self._settings.update(recent=rec[:10])
        return {"ok": True, "project": self._project_json(), "settings": self._settings.get(), "auto": self._auto}

    # ---------- 하던 그대로 이어 가기: PLC 메모리를 파일로 두었다가 앱을 다시 켜면 되살린다 ----------
    # 사용자 2026-11-30: "앱에 멋대로 돌리는 거 없애고 세이브 파일 불러오거나 앱 껐다 키면 마지막에 하던 거 그대로 이어서 되도록".
    # 예전엔 앱을 다시 켜면 PLC가 0에서 시작해, 계속 돌던 Factory IO의 팔레트·부품과 래더 단계가 어긋나 줄들이 엉뚱하게 굴렀다.
    # Factory IO가 같은 프로세스(pid)로 그대로 떠 있을 때만 되살린다 — 다시 열렸으면 장면이 처음 상태라 PLC도 처음부터가 맞다.
    def _plc_state_file(self, loaded=None):
        loaded = loaded or self._loaded
        if not loaded:
            return None
        try:
            return DATA / "plc_state" / (self._map_file(loaded).stem + ".json")
        except Exception:  # noqa: BLE001
            return None

    def _fio_pause_direct(self, on):
        """Factory IO 일시정지 태그(Pause)에 바로 쓴다(PLC 스캔을 거치지 않고) — 앱을 끄는 동안 공장을 멈춰 두었다가 다시 켜면 푼다.
        앱이 꺼진 사이에 부품이 센서를 지나가 버리면 되살린 줄이 이미 지나간 신호를 영영 기다렸다(2026-11-30, 셀1 Lid 줄 XE)."""
        try:
            from gxw_ladder import factoryio
            c = self._fio_ctl
            if not c or not c.get("server"):
                self.fio_controls()
                c = self._fio_ctl
            x = (c or {}).get("ctl", {}).get("pause")
            if not x or not c.get("server"):
                return False
            factoryio.write_control(c["server"]["host"], c["server"]["port"], int(self._settings.get()["fio_unit"]), x["table"], x["addr"], bool(on))
            return True
        except Exception:  # noqa: BLE001
            return False

    def _fio_pause_screen(self, on, at=None) -> dict:
        """OPC 장면(제어 태그 없음)의 일시정지 — Factory IO 화면의 ‖ 단추를 누른다(fioview.sim_pause). 풀 때는 앞서 누른 자리(at)."""
        try:
            from gxw_ladder import fioview
            return fioview.sim_pause(self._fio_pid(), at=at if not on else None)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "why": str(e)}

    def _opc_store_peek(self) -> dict | None:
        """떠 있는 OPC 저장소의 상태(앱이 안 온 동안 출력을 몇 초 붙잡았나 · 안전 정지했나) — 저장소가 없으면 None"""
        try:
            from gxw_ladder import opcstore
            s = self._settings.get()
            return opcstore.peek(s["opc_host"], int(s["opc_port"]) + 9)
        except Exception:  # noqa: BLE001
            return None

    def _safe_shutdown(self) -> dict:
        """앱이 꺼진다: Factory IO를 멈추고(Modbus면 Pause 태그 · OPC 장면이면 화면의 ‖) → 이름 붙은 태그 프로젝트면 OPC 저장소에 '안전 정지'
        (PLC → Factory IO 비트 출력을 모두 0 — 저장소는 앱이 꺼져도 출력을 마지막 값으로 붙잡아, 앱이 꺼진 동안 Emitter가 원료를 계속 내 컨베이어에 뭉쳤다
        — 2026-12-01) → PLC 메모리 저장(멈췄는지 · 안전 정지했는지도). → {pause_by, safe}"""
        rt = self._rt
        named = bool(rt and rt.mapping.get("opc_tags"))
        running = bool(rt and rt.running)
        pause_by, pause_at = "", None
        if running and rt.link and getattr(rt.link, "connected", False) and self._fio_pause_direct(True):
            pause_by = "tag"
        elif running and named and self._opc is not None:
            r = self._fio_pause_screen(True)
            if r.get("ok"):
                pause_by, pause_at = "screen", r.get("at")
        safe = None
        if named and self._opc is not None and hasattr(self._opc, "safe_stop"):
            try:
                safe = self._opc.safe_stop()
            except Exception:  # noqa: BLE001
                safe = None
        self._keep_final = True
        self._plc_keep_now(paused=pause_by, pause_at=pause_at, safe=bool(safe))
        return {"pause_by": pause_by, "safe": safe}

    def _plc_keep_now(self, paused=False, pause_at=None, safe=False):
        rt, f = self._rt, self._plc_state_file()
        if not rt or not f:
            return
        p = rt.plc
        with p.lock:
            d = {"t": time.time(), "running": bool(rt.running), "paused_by_app": bool(paused),
                 "pause_by": paused if isinstance(paused, str) else ("tag" if paused else ""), "pause_at": pause_at, "safe_stopped": bool(safe),
                 "fio_pid": getattr(self, "_fio_pid_cache", None),
                 "bits": {k: v for k, v in p.bits.items() if v}, "words": {k: v for k, v in p.words.items() if v},
                 "timers": dict(p.timer_acc_ms), "forced": sorted(p.forced)}
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_suffix(".tmp")
            tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, f)
        except OSError:
            pass

    def _plc_keep_start(self):
        if getattr(self, "_plc_keep_thread", None):
            return

        def loop():
            n = 0
            while True:
                time.sleep(2)
                try:
                    if n % 15 == 0:                              # Factory IO pid는 30초마다(tasklist가 느리다)
                        self._fio_pid_cache = self._fio_pid()
                    n += 1
                    if self._rt and self._rt.running and not getattr(self, "_keep_final", False):   # 끌 때 쓴 마지막 판(일시정지·안전 정지)을 덮지 않게
                        self._plc_keep_now()
                except Exception:  # noqa: BLE001
                    pass
        self._plc_keep_thread = threading.Thread(target=loop, daemon=True)
        self._plc_keep_thread.start()

    def _plc_resume(self, loaded):
        """저장해 둔 PLC 메모리가 있고 Factory IO가 그때 그 프로세스로 아직 돌고 있으면 되살린다 → {running, age} 또는 None"""
        f = self._plc_state_file(loaded)
        if not f or not f.is_file() or not self._rt or getattr(self, "_work_busy", False):   # 세이브 불러오기는 Factory IO를 다시 열어 장면이 처음 상태 — PLC도 처음부터
            return None
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        pid = self._fio_pid()
        self._fio_pid_cache = pid
        if not pid or d.get("fio_pid") != pid:
            return None
        age = round(time.time() - float(d.get("t") or 0))
        pause_by = d.get("pause_by") or ("tag" if d.get("paused_by_app") else "")
        if str(self._settings.get().get("resume_mode") or "reset") != "resume":
            why = self._ran_meanwhile(d)
            if why:                                              # 공장이 앱 없이 돌았다 — 되살린 메모리는 실물과 어긋난다 → 처음부터(확인되는 리셋)
                return {"reset": True, "why": why, "age": age, "pause_by": pause_by, "pause_at": d.get("pause_at")}
        p = self._rt.plc
        with p.lock:
            for k in p.bits:
                p.bits[k] = bool(d.get("bits", {}).get(k, False))
            for k in p.words:
                p.words[k] = int(d.get("words", {}).get(k, 0) or 0)
            for k, v in (d.get("bits") or {}).items():
                p.bits.setdefault(k, bool(v))
            for k, v in (d.get("words") or {}).items():
                p.words.setdefault(k, int(v or 0))
            p.timer_acc_ms.update({k: float(v) for k, v in (d.get("timers") or {}).items()})
            p.forced = set(d.get("forced") or [])
            p.quiet_edges = True                                 # 되살린 순간 켜져 있던 조건이 헛 펄스를 내지 않게
        return {"running": bool(d.get("running")), "paused": bool(d.get("paused_by_app")), "pause_by": pause_by, "pause_at": d.get("pause_at"), "age": age}

    def _ran_meanwhile(self, d) -> str:
        """앱이 꺼진 동안 공장이 계속 돌았나 → 이유 글('' = 아님). PLC가 STOP이었으면 돌 것이 없다."""
        if not d.get("running"):
            return ""
        if not d.get("paused_by_app"):
            return "앱이 꺼지는 동안 Factory IO를 일시정지하지 못했다(갑자기 꺼졌거나 일시정지 단추·태그가 없음) — 그사이 공장이 계속 돌았다"
        if self._rt is not None and self._rt.mapping.get("opc_tags"):
            pk = self._opc_store_peek()
            held = float((pk or {}).get("held") or 0)
            if held > 0.5:
                return f"OPC 저장소가 앱 없이 출력을 {held:.1f}초 마지막 값으로 붙잡고 있었다 — 그사이 원료가 나왔을 수 있다"
        return ""

    def _resume_reset(self, resumed) -> dict:
        """앱을 다시 켰는데 공장이 그사이 돌았다 → 연결을 기다려 일시정지를 풀고 확인되는 리셋(restart_verified) → 결과(_resume_reset_last)"""
        rt = self._rt
        for _ in range(40):
            if rt is not self._rt:
                return {}
            o, lk = self._opc, (rt.link if rt else None)
            if (o is not None and o.status().get("running")) or (lk and getattr(lk, "connected", False)):
                break
            if o is None and lk is None and not (rt and rt.mapping.get("opc_tags")):
                break
            time.sleep(0.5)
        if resumed.get("pause_by") == "screen":
            self._fio_pause_screen(False, resumed.get("pause_at"))
        elif resumed.get("pause_by") == "tag":
            self._fio_pause_direct(False)
        try:
            r = self.restart_verified()
        except Exception as e:  # noqa: BLE001
            r = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        self._resume_reset_last = {"at": time.time(), "why": resumed.get("why"), "result": r}
        return r

    # ---------- 작업 세이브 파일 (worksave.py): 래더 · I/O 매핑 · 장면 · 설계 · 흐름도 · 연결 설정을 파일 하나로 ----------
    def _work_auto(self):
        """지금 작업을 앱의 세이브 폴더에 조용히 저장(바뀐 것이 있을 때만)"""
        if not self._loaded or not self._rt or not self._settings.get().get("autosave", True):
            return
        if os.environ.get("PYTEST_CURRENT_TEST") and not getattr(self, "_work_test", False):   # 시험이 사용자의 세이브 폴더에 쓰지 않게
            return
        try:
            worksave.save(self, None, getattr(self, "_work_ui", None), auto=True)
        except Exception:  # noqa: BLE001 — 자동 저장이 실패해도 하던 일은 계속
            pass

    def _work_conn(self, loaded):
        try:
            f = worksave.default_path(DATA, loaded)
            if not f.exists():
                return
            meta, _ = worksave.read(f)
            if os.path.normcase(os.path.abspath(str(meta.get("source") or ""))) != os.path.normcase(os.path.abspath(str(loaded.path))):
                return
            s = self._settings.get()
            patch = {k: v for k, v in (meta.get("conn") or {}).items() if k in worksave.CONN_KEYS and s.get(k) != v}
            if patch:
                self._settings.update(**patch)
            self._work_ui = dict(meta.get("ui") or {})
        except Exception:  # noqa: BLE001
            pass

    def work_autosave(self, ui=None):
        """화면이 1분마다 부른다 — 화면 상태(localStorage의 이 작업 몫)를 받아 두고 자동 저장"""
        if isinstance(ui, dict):
            self._work_ui = {str(k): str(v) for k, v in ui.items()}
        self._work_auto()
        return {"ok": True}

    def work_save(self, ui=None, ask=False):
        """작업 저장. ask = 저장 창을 띄워 다른 곳·다른 이름으로(USB·다른 PC로 옮길 때)."""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        if isinstance(ui, dict):
            self._work_ui = {str(k): str(v) for k, v in ui.items()}
        out = None
        if ask:
            d = worksave.default_path(DATA, self._loaded)
            d.parent.mkdir(parents=True, exist_ok=True)
            try:
                r = self._window.create_file_dialog(SAVE_DLG, directory=str(d.parent), save_filename=d.name, file_types=(f"GXW Projector 작업 세이브 (*{worksave.EXT})",))
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "error": f"저장 창을 열지 못했습니다: {e}"}
            if not r:
                return {"ok": True, "cancel": True}
            out = Path(r[0] if isinstance(r, (list, tuple)) else r)
        try:
            self._autosave_edit()
            res = worksave.save(self, out, getattr(self, "_work_ui", None))
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"저장하지 못했습니다 ({type(e).__name__}: {e})"}
        if res.get("ok") and out and Path(res["path"]).parent != worksave.saves_dir(DATA):
            keep = [p for p in (self._settings.get().get("saves") or []) if p != res["path"]]
            self._settings.update(saves=[res["path"]] + keep[:19])
        return res

    # 개별 파일로 내보내기 — 불러오기는 세이브 파일로 하더라도, 이 작업의 장면·래더·연결 설정을 따로따로 꺼내 쓸 수 있게
    # (사용자: "해당 작업에 대해서 .factoryio gxw csv modbus opc 설정 저장 파일등 개별로 export 할수 있도록")
    EXPORT_KINDS = (("scene", "Factory IO 장면 (.factoryio)"), ("gxw", "GX Works2 프로젝트 (.gxw)"), ("csv", "래더 CSV (GX Works2 '파일에서 읽기'용)"),
                    ("il", "명령 목록 (.txt)"), ("ladder", "글자 래더 (.ladder.txt)"), ("py", "pymodbus 파이썬 코드 (.py)"),
                    ("conn", "Modbus · OPC UA 연결 설정 + I/O 매핑 (.json)"), ("io", "I/O 표 (.csv — 장치 · 주소 · 이름)"),
                    ("design", "공정 설계 (.json)"), ("flow", "흐름도 설정 (.json)"), ("save", "작업 세이브 (.gxwsave — 전부)"))

    def work_export_info(self):
        """내보낼 수 있는 것 [{kind, label, can, why}]"""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 작업을 여세요"}
        import matflow
        scene = str(self._rt.mapping.get("scene") or "")
        has_scene = bool(scene and Path(scene).is_file())
        tpl = self._export_template()
        can = {"scene": (has_scene, "이 작업에 이어진 장면 파일이 없습니다"), "gxw": (bool(tpl), "본으로 쓸 .gxw가 없습니다"),
               "design": (has_scene and self._spec_file(scene).exists(), "저장된 공정 설계가 없습니다"),
               "flow": (has_scene and matflow.cfg_path(DATA, scene).exists(), "흐름도를 고친 적이 없습니다(자동 흐름 그대로)")}
        return {"ok": True, "name": Path(self._loaded.path).stem, "scene": scene,
                "kinds": [{"kind": k, "label": lb, "can": can.get(k, (True, ""))[0], "why": "" if can.get(k, (True, ""))[0] else can[k][1]} for k, lb in self.EXPORT_KINDS]}

    def _export_template(self):
        """.gxw를 쓸 때의 본 파일: 연 파일이 .gxw면 그것, 아니면 기본 본 파일(Q02/Q02H)"""
        if self._loaded and self._loaded.path.lower().endswith(".gxw") and Path(self._loaded.path).exists():
            return self._loaded.path
        return str(scenegen.DEFAULT_TEMPLATE) if scenegen.DEFAULT_TEMPLATE.exists() else ""

    def work_export(self, kinds=None, folder=None):
        """고른 것들을 한 폴더에 개별 파일로 쓴다 → {folder, files[{kind, label, ok, path, note}]}. folder가 없으면 폴더 고르기 창.
        고른 폴더 안에 '<이름>_export_월일-시분' 폴더를 새로 만들어 넣는다(있던 파일을 덮어쓰지 않는다). 하나가 실패해도 나머지는 쓴다."""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 작업을 여세요"}
        import csv as _csv
        import io as _io
        import matflow
        if not folder:
            try:
                r = self._window.create_file_dialog(FOLDER_DLG)
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "error": f"폴더 창을 열지 못했습니다: {e}"}
            if not r:
                return {"ok": True, "cancel": True}
            folder = r[0] if isinstance(r, (list, tuple)) else r
        L, rt, s = self._loaded, self._rt, self._settings.get()
        stem = Path(L.path).stem
        astem = stem if stem.isascii() else "project"       # .gxw는 한글 이름을 GX Works2가 못 연 일이 있었다
        out = Path(folder) / f"{worksave.safe(stem)}_export_{time.strftime('%m%d-%H%M')}"
        try:
            out.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return {"ok": False, "error": f"폴더를 만들지 못했습니다: {e}"}
        want = [k for k, _ in self.EXPORT_KINDS if not kinds or k in kinds]
        labels = dict(self.EXPORT_KINDS)
        scene = str(rt.mapping.get("scene") or "")
        ins = self._opt_base_ins()
        files = []

        def put(kind, fn):
            try:
                p, note = fn()
                files.append({"kind": kind, "label": labels[kind], "ok": True, "path": str(p), "note": note or ""})
            except Exception as e:  # noqa: BLE001 — 하나가 안 돼도 나머지는
                files.append({"kind": kind, "label": labels[kind], "ok": False, "path": "", "note": str(e) or type(e).__name__})

        def w(name, data):
            p = out / name
            p.write_bytes(data) if isinstance(data, bytes) else p.write_text(data, encoding="utf-8", newline="")
            return p

        def f_scene():
            if not scene or not Path(scene).is_file():
                raise ValueError("이 작업에 이어진 장면 파일이 없습니다")
            return shutil.copy2(scene, out / Path(scene).name), "Factory IO에서 저장한 마지막 상태(열려 있는 장면의 저장 안 한 변경은 없음)"

        def f_gxw():
            tpl = self._export_template()
            if not tpl:
                raise ValueError("본으로 쓸 .gxw가 없습니다")
            r = self.export_gxw(tpl, self._program_name(), str(out / f"{astem}.gxw"))
            if not r.get("ok"):
                raise ValueError(r.get("error") or "쓰지 못했습니다")
            return out / f"{astem}.gxw", f"본 파일 {Path(tpl).name}" + ("" if stem.isascii() else " · 한글 이름은 GX Works2가 못 열 수 있어 project.gxw로")

        def f_conn():
            import connio
            d = connio.dump(rt.mapping, s, stem)             # 연결 화면의 [설정 가져오기]로 그대로 되돌릴 수 있다
            return w(f"{stem}_연결설정.json", json.dumps(d, ensure_ascii=False, indent=2)), "Modbus 주소·역할 · OPC UA 끝점 · 장치 ↔ 주소 표"

        def f_io():
            m = rt.mapping or {}
            buf = _io.StringIO()
            wr = _csv.writer(buf, lineterminator="\r\n")
            wr.writerow(["장치", "종류", "Modbus 표", "주소", "이름"])
            kind = {"inputs": ("센서", "Discrete Input"), "outputs": ("액추에이터", "Coil"), "input_registers": ("아날로그 센서", "Input Register"), "holding_registers": ("아날로그 출력", "Holding Register")}
            names = m.get("names") or {}
            for t, (k, tb) in kind.items():
                for dev, addr in sorted((m.get(t) or {}).items(), key=lambda x: x[1]):
                    wr.writerow([dev, k, tb, addr, names.get(dev, "")])
            return w(f"{stem}_IO.csv", ("﻿" + buf.getvalue()).encode("utf-8")), "엑셀에서 바로 열립니다"

        def f_copy(src, name, why):
            def go():
                if not src or not Path(src).is_file():
                    raise ValueError(why)
                return shutil.copy2(src, out / name), ""
            return go

        todo = {"scene": f_scene, "gxw": f_gxw,
                "csv": lambda: (w(f"{astem}.csv", gxw2_csv_bytes(ins, self._program_name(), L.cpu)), "GX Works2: 프로젝트 → 파일에서 읽기"),
                "il": lambda: (w(f"{stem}.txt", to_il_text(ins)), ""), "ladder": lambda: (w(f"{stem}.ladder.txt", render_ascii(ins)), ""),
                "py": lambda: (w(f"{astem}_pymodbus.py", self._pycode()["code"]), "이 래더와 똑같이 도는 독립 실행 코드"),
                "conn": f_conn, "io": f_io,
                "design": f_copy(self._spec_file(scene) if scene else None, f"{stem}_공정설계.json", "저장된 공정 설계가 없습니다"),
                "flow": f_copy(matflow.cfg_path(DATA, scene) if scene else None, f"{stem}_흐름도.json", "흐름도를 고친 적이 없습니다"),
                "save": lambda: (Path(worksave.save(self, out / f"{worksave.safe(stem)}{worksave.EXT}", getattr(self, "_work_ui", None))["path"]), "다른 PC의 GXW Projector에서 이것 하나로 전부 불러옵니다")}
        sig = getattr(self, "_work_sig", None)
        for k in want:
            put(k, todo[k])
        self._work_sig = sig                                 # 내보낸 세이브는 자동 저장의 '마지막 저장'으로 치지 않는다
        return {"ok": True, "folder": str(out), "files": files, "done": sum(1 for f in files if f["ok"]), "failed": sum(1 for f in files if not f["ok"])}

    def open_folder(self, path):
        """탐색기에서 그 폴더를 연다(앱이 만든 내보내기 폴더)"""
        try:
            p = Path(str(path))
            if p.is_dir() and os.name == "nt":
                os.startfile(str(p))  # noqa: S606
                return {"ok": True}
        except OSError as e:
            return {"ok": False, "error": str(e)}
        return {"ok": False, "error": "폴더가 없습니다"}

    def work_list(self):
        try:
            return {"ok": True, "saves": worksave.listing(self), "folder": str(worksave.saves_dir(DATA)), "open": bool(self._loaded)}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    def work_load(self, path=None, scene_mode=None):
        """세이브 파일 불러오기 — 모두 되돌리고 그 프로젝트를 연다(Factory IO 다시 열기·연결·실행은 화면이 이어서). path가 없으면 파일 창."""
        if not path:
            d = worksave.saves_dir(DATA)
            d.mkdir(parents=True, exist_ok=True)
            try:
                r = self._window.create_file_dialog(OPEN_DLG, directory=str(d), file_types=(f"GXW Projector 작업 세이브 (*{worksave.EXT})", "모든 파일 (*.*)"))
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "error": f"파일 창을 열지 못했습니다: {e}"}
            if not r:
                return {"ok": True, "cancel": True}
            path = r[0] if isinstance(r, (list, tuple)) else r
        try:
            res = worksave.restore(self, path, scene_mode)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"불러오지 못했습니다 ({type(e).__name__}: {e})"}
        if res.get("ok") and res.get("work") and Path(str(path)).parent != worksave.saves_dir(DATA) and Path(str(path)).parent.parent != worksave.saves_dir(DATA):
            keep = [p for p in (self._settings.get().get("saves") or []) if p != str(path)]
            self._settings.update(saves=[str(path)] + keep[:19])
            res["settings"] = self._settings.get()
        return res

    def work_forget(self, path, delete=False):
        """목록에서 빼기. delete = 앱 세이브 폴더의 파일이면 휴지통 폴더(data/saves/지움)로 옮긴다(바로 지우지 않는다)."""
        p = Path(str(path))
        self._settings.update(saves=[x for x in (self._settings.get().get("saves") or []) if x != str(path)])
        if delete and p.is_file() and p.parent == worksave.saves_dir(DATA):
            t = p.parent / "지움"
            t.mkdir(parents=True, exist_ok=True)
            os.replace(p, t / f"{p.stem}-{time.strftime('%Y%m%d-%H%M%S')}{p.suffix}")
        return self.work_list()

    def _scene_project(self, scene_path):
        """이 장면에서 만들어 둔 프로젝트(가장 최근 것) → {path, name, edited} 또는 None — 공정 설계 창이 "하던 프로젝트 이어서 열기"를 보여 준다(매번 처음부터 만들지 않게)."""
        try:
            want = os.path.normcase(os.path.abspath(str(scene_path)))
            for mf in sorted(MAPS.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:80]:
                try:
                    m = json.loads(mf.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if not m.get("scene") or os.path.normcase(os.path.abspath(str(m["scene"]))) != want:
                    continue
                proj = DATA / "projects" / (mf.stem.split("__")[0] + ".txt")
                if proj.exists():
                    return {"path": str(proj), "name": proj.stem, "edited": (EDITS / (mf.stem + ".il.txt")).exists()}
        except Exception:  # noqa: BLE001
            pass
        return None

    def _adopt_mapping(self, loaded):
        """매핑을 저장한 적 없는 파일(예: 앱에서 .gxw로 저장해 둔 것을 다시 연 것)이 **장면에서 만든 프로젝트와 같은 래더**면 그 프로젝트의 매핑(I/O·이름·장면 연결)을 물려받는다 —
        사용자: "배치도를 매번 인식시켜서 처음부터 계속 해야 하잖아. gxw로 저장을 해도". 설명문(NOTE)은 빼고 명령이 모두 같을 때만(추측하지 않는다)."""
        try:
            f = self._map_file(loaded)
            if f.exists():
                return False
            mine = [str(i) for i in loaded.instructions if not str(i).startswith("NOTE")]
            for mf in sorted(MAPS.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:60]:
                try:
                    m = json.loads(mf.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if not m.get("scene"):
                    continue
                src = EDITS / (mf.stem + ".il.txt")
                if not src.exists():
                    src = DATA / "projects" / (mf.stem.split("__")[0] + ".txt")
                if not src.exists():
                    continue
                try:
                    theirs = [str(i) for i in parse_il_text(src.read_text(encoding="utf-8")) if not str(i).startswith("NOTE")]
                except (OSError, ValueError):
                    continue
                if theirs == mine:
                    MAPS.mkdir(parents=True, exist_ok=True)
                    f.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
                    return True
        except Exception:  # noqa: BLE001 — 못 찾으면 예전처럼 자동 매핑
            pass
        return False

    def project_set_scene(self, path=None, remap=False):
        """지금 프로젝트에 Factory IO 장면을 잇는다(배치도·설계·QA가 그 장면을 쓴다). path가 없으면 파일 창. remap이면 I/O 매핑도 그 장면의 태그대로 바꾼다."""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        from gxw_ladder import factoryio
        if not path:
            try:
                r = self._window.create_file_dialog(OPEN_DLG, file_types=("Factory IO 장면 (*.factoryio)", "모든 파일 (*.*)"))
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "error": f"파일 창을 열지 못했습니다: {e}"}
            if not r:
                return {"ok": True, "cancel": True}
            path = r[0] if isinstance(r, (list, tuple)) else r
        try:
            sc = factoryio.read_scene(path)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"장면 파일을 읽지 못했습니다 ({type(e).__name__}: {e})"}
        m = {k: v for k, v in self._rt.mapping.items() if k != "factoryio"}
        if remap:
            sm = factoryio.scene_mapping(sc)
            m = {**m, **{k: sm[k] for k in ("inputs", "outputs", "input_registers", "holding_registers") if k in sm}, "names": {**(sm.get("names") or {}), **(m.get("names") or {})}}
        m["scene"] = str(path)
        r = self.save_mapping(m)
        self._qa_cache = None
        return r | {"scene": str(path), "has_design": bool(self._spec_load(str(path)))} if r.get("ok") else r

    def scene_swap(self, path=None, mode=None):
        """**하던 작업은 그대로 두고 Factory IO 장면만 다른 파일로**(사용자: "기존에 하던 작업에서 factoryio만 다른 걸로 로드 … 래더나 흐름도 등 설정은 일단 유지한 채로 시작하고 싶어서").
        설계·흐름도·창고 칸 표는 장면 파일의 경로·이름으로 저장돼 있어, 장면만 이으면(project_set_scene) 새 장면에는 '설계 없음'으로 보였다 → 그것들을 **새 장면 몫으로 복사**하고(새 장면에 이미 있던 것은 .bak-swap-시각으로),
        I/O 매핑·래더는 그대로 둔 채 매핑의 scene만 바꾼다. 새 장면에만 있는 태그는 빈 주소에 한해 매핑에 더한다(있던 것은 안 건드림).
        설계를 바뀐 구조에 맞추는 일은 하지 않는다(일단 유지) — 설계가 쓰는 장치 가운데 새 장면에 태그가 없는 것(missing)만 알려 준다. path가 없으면 파일 창.
        → {ok, scene, old, copied[무엇을], kept[새 장면 것을 백업], missing[{dev, name}], added(매핑에 더한 수), parts{old, new}}"""
        import time as _t
        import matflow
        from gxw_ladder import factoryio
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 하던 작업(프로젝트)을 여세요"}
        old = str(self._rt.mapping.get("scene") or "")
        if not path:
            try:
                r = self._window.create_file_dialog(OPEN_DLG, directory=str(Path(old).parent) if old else "", file_types=("Factory IO 장면 (*.factoryio)", "모든 파일 (*.*)"))
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "error": f"파일 창을 열지 못했습니다: {e}"}
            if not r:
                return {"ok": True, "cancel": True}
            path = r[0] if isinstance(r, (list, tuple)) else r
        path = str(path)
        if old and os.path.normcase(os.path.abspath(old)) == os.path.normcase(os.path.abspath(path)):
            return {"ok": False, "error": "지금 이어져 있는 장면과 같은 파일입니다"}
        try:
            sc = factoryio.read_scene(path)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"장면 파일을 읽지 못했습니다 ({type(e).__name__}: {e})"}
        # 같은 설비(태그의 Key)인데 주소가 달라진 것 — 있으면 한 번 묻는다: 설비를 따라가기("follow") | 주소 그대로("keep")
        import sceneswap
        mv, ren, ren_notes = {"moved": [], "gone": [], "same": 0}, {}, []
        if old and Path(old).is_file():
            try:
                mv = sceneswap.moves(factoryio.read_scene(old), sc, self._rt.mapping)
            except Exception:  # noqa: BLE001
                pass
        if mv["moved"] and mode not in ("follow", "keep"):
            return {"ok": True, "need_choice": True, "scene": path, "old": old, "moved": mv["moved"][:200], "n_moved": len(mv["moved"]), "n_same": mv["same"],
                    "gone": mv["gone"][:60], "text": sceneswap.text(mv)}
        if mv["moved"] and mode == "follow":
            ren, ren_notes = sceneswap.rename_map(mv, self._rt.mapping)
        try:
            self._halt_agent()                                # 앱 AI가 예전 장면으로 일하는 중이면 멈춘다
        except Exception:  # noqa: BLE001
            pass
        stamp = _t.strftime("%Y%m%d-%H%M%S")
        copied, kept = [], []

        def carry(src, dst, what):
            if not src or not src.exists() or src == dst:
                return
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                if dst.read_bytes() == src.read_bytes():
                    return
                shutil.copyfile(dst, dst.with_name(dst.name + f".bak-swap-{stamp}"))
                kept.append(what)
            shutil.copyfile(src, dst)
            copied.append(what)
        # 래더를 그대로 돌리는 프로젝트(intel_twin 등 OPC 이름 태그 프로젝트)는 예전 장면의 설계·흐름도를 옮기지 않는다(엉뚱한 장면에 잘못 이어졌던 것을 바로잡을 때 그 장면의 설계가 따라오지 않게)
        if old and not self._rt.mapping.get("opc_tags"):
            try:
                self._stacker_save(force=True)                # 지금 랙의 칸 표를 먼저 파일로
            except Exception:  # noqa: BLE001
                pass
            carry(self._spec_file(old), self._spec_file(path), "공정 설계")
            carry(matflow.cfg_path(DATA, old), matflow.cfg_path(DATA, path), "흐름도")
            carry(DATA / "stackers" / (Path(old).stem + ".json"), DATA / "stackers" / (Path(path).stem + ".json"), "창고 칸 표")
        il_before = "\n".join(str(i) for i in self._loaded.instructions)
        if mode == "follow" and mv["moved"]:                  # 설비를 따라간다: 새 장면 몫의 설계 · 칸 표에서 장치를 옮겨 적는다(예전 장면 것은 그대로)
            for f in (self._spec_file(path), DATA / "stackers" / (Path(path).stem + ".json")):
                try:
                    if f.exists() and ren:
                        f.write_text(json.dumps(sceneswap.rename_obj(json.loads(f.read_text(encoding="utf-8")), ren), ensure_ascii=False, indent=1), encoding="utf-8")
                except (OSError, ValueError):
                    pass
        # 매핑: 그대로 + 새 장면에만 있는 태그(아직 안 이어진 주소 · 안 쓰는 장치 이름)만 더한다
        m = {k: v for k, v in self._rt.mapping.items() if k != "factoryio"}
        if mode == "follow" and mv["moved"]:
            m = sceneswap.rename_mapping(m, mv, ren)
        added = 0
        try:
            sm = factoryio.scene_mapping(sc)
            used = {str(d).upper() for tb in ("inputs", "outputs", "input_registers", "holding_registers") for d in (m.get(tb) or {})}
            for tb in ("inputs", "outputs", "input_registers", "holding_registers"):
                cur = dict(m.get(tb) or {})
                have = {int(a) for a in cur.values()}
                for d, a in (sm.get(tb) or {}).items():
                    if int(a) not in have and str(d).upper() not in used:
                        cur[d] = a
                        used.add(str(d).upper())
                        nm = (sm.get("names") or {}).get(d)
                        if nm:
                            m.setdefault("names", {}).setdefault(d, nm)
                        added += 1
                m[tb] = cur
        except Exception:  # noqa: BLE001 — 더하지 못해도 바꾸기는 한다
            pass
        m["scene"] = path
        r = self.save_mapping(m)
        if not r.get("ok"):
            return r
        if ren:                                               # 래더의 장치도 같이 옮겨 적는다(같은 설비를 계속 움직이게)
            try:
                il2 = sceneswap.rename_il(il_before, ren)
                if il2.strip() != il_before.strip():
                    self.apply_il(il2)
            except Exception as e:  # noqa: BLE001
                ren_notes.append(f"래더의 장치를 옮겨 적지 못했습니다({type(e).__name__}: {e})")
        # (아래 missing을 센 뒤) 없는 장치는 설계에서 그것만 걷어 낸다 — 안 그러면 설계 전체가 '설계 없음'이 된다. 설계가 쓰는 장치 가운데 새 장면에 태그가 없는 것(주소로 본다 — 매핑은 그대로이므로)
        missing = []
        try:
            addr = {tb: {int(t.get("addr")) for t in (sc.get("tags") or {}).get(tb) or [] if t.get("addr") is not None} for tb in ("inputs", "outputs", "input_registers", "holding_registers")}
            spec = self._spec_load(path)
            txt = json.dumps(spec, ensure_ascii=False) if spec else ""
            names = m.get("names") or {}
            for tb in ("inputs", "outputs", "input_registers", "holding_registers"):
                for d, a in (m.get(tb) or {}).items():
                    if int(a) not in addr[tb] and f'"{str(d).upper()}"' in txt.upper():
                        missing.append({"dev": str(d).upper(), "name": str(names.get(d) or names.get(str(d).upper()) or "")})
        except Exception:  # noqa: BLE001
            pass
        parts = {}
        try:
            parts["new"] = len(factoryio.read_layout(path).get("parts") or [])
            parts["old"] = len(factoryio.read_layout(old).get("parts") or []) if old and Path(old).is_file() else None
        except Exception:  # noqa: BLE001
            pass
        pruned = []
        try:
            pruned = self._heal_scene()                       # 새 장면에 없는 장치를 매핑·설계에서 걷어 내고 래더를 다시 만든다(그 장치만 — 나머지는 그대로)
        except Exception:  # noqa: BLE001
            pass
        design_ok = True
        try:
            import flowgen
            sp2 = self._spec_load(path)
            if sp2:
                flowgen.normalize(sp2, factoryio.read_scene(path))
        except ValueError as e:
            design_ok = str(e)
        self._qa_cache = self._part_cache = self._need_cache = self._missing_cache = None
        self._stk_restored = None                             # 새 장면 몫의 칸 표를 다시 읽게
        self.__dict__.setdefault("_boot_tried", set()).add(os.path.normcase(os.path.abspath(path)))      # 방금 가져왔으니 '다른 장면에서 설계 가져오기'는 건너뛴다
        try:
            self._struct_seen(path)                           # 장면이 바뀐 것을 '구조가 바뀜 → AI에게'로 넘기지 않는다(일단 유지한 채로 시작)
            self._struct_pending = None
        except Exception:  # noqa: BLE001
            pass
        self._ui_rev = getattr(self, "_ui_rev", 0) + 1
        return {"ok": True, "scene": path, "old": old, "copied": copied, "kept": kept, "missing": missing[:60], "added": added, "parts": parts, "pruned": [str(x) for x in pruned][:40], "design_ok": design_ok, "mode": mode if mv["moved"] else None, "n_moved": len(mv["moved"]), "renamed": len(ren), "notes": ren_notes[:10]}
    def new_project(self, name, il, scene_path=None, names=None, server=None):
        """AI가 만든 명령 목록을 새 프로젝트로 올리고 연다(data/projects). scene_path를 주면 그 Factory IO 장면의 태그로 매핑·이름을 채운다
        (센서 n → X n, 액추에이터 n → Y(20+n) …). names = 안쪽 장치 메모, server = {"host", "port"}면 Factory IO 주소로 저장."""
        import newproject
        ins = parse_il_text(il or "")
        if not ins:
            return {"ok": False, "error": "명령이 하나도 없습니다"}
        mapping = None
        if scene_path:
            from gxw_ladder import factoryio
            try:
                mapping = {**factoryio.scene_mapping(factoryio.read_scene(scene_path)), "scene": str(scene_path)}
            except Exception as e:  # noqa: BLE001 — 장면 파일이 없거나 깨졌으면 이유를 그대로
                return {"ok": False, "error": f"장면 파일을 읽지 못했습니다 ({type(e).__name__}: {e})"}
        if names:
            mapping = mapping or {**auto_mapping(ins)}
            mapping["names"] = {**(mapping.get("names") or {}), **{str(k).upper(): str(v)[:40] for k, v in names.items()}}
        path = newproject.write_files(DATA, name, il, mapping)
        if server and server.get("host") and server.get("port"):
            self._settings.update(fio_host=str(server["host"]), fio_port=int(server["port"]))
        r = self.open_project(str(path))
        if r.get("ok"):
            r["check"] = self.check_il(il)
        return r

    def fio_survey(self, scene_path=None):
        """이 PC의 Factory IO: 켜져 있는지·Modbus 포트·장면 후보·고른 장면의 태그(이름·주소·지금 값)"""
        from gxw_ladder import factoryio
        return {"ok": True, "factoryio": factoryio.survey(self._settings.get(), scene_path)}

    def _drop_recent(self, path):
        s = self._settings.get()
        self._settings.update(recent=[r for r in s["recent"] if r.get("path") != str(path)])

    def forget_recent(self, path):
        self._drop_recent(path)
        return {"ok": True, "settings": self._settings.get()}

    def _project_json(self):
        L = self._loaded
        ins = L.instructions
        rungs = [layout_rung(r) for r in build_ladder(ins)]
        cols = max([GRID_COLS] + [r["cols"] for r in rungs])
        steps = step_numbers(ins, L.cpu)
        blocks = [self._block(ins, a, b, lay, cols) for (a, b), lay in zip(split_rungs(ins), rungs)]
        note_at = None                                  # 회로 번호 = 그 회로에 딸린 설명문·포인터의 스텝(GX Works2: P1이 5스텝이면 그 회로가 5)
        src = getattr(L, "src_steps", None)              # 레이블·FB를 펼친 프로그램: 인쇄본(소스)의 스텝(펼쳐 넣은 명령은 None)
        src = src if src and len(src) == len(ins) else None
        src_note = None
        for blk in blocks:
            if blk["kind"] in ("note", "label"):
                note_at = steps[blk["first"]] if note_at is None else note_at
                src_note = (src[blk["first"]] if src else None) if src_note is None else src_note
            else:
                blk["step"] = steps[blk["first"]] if note_at is None else note_at
                s = src_note if src_note is not None else (src[blk["first"]] if src else None)
                if s is not None:
                    blk["src_step"] = s                  # 인쇄본의 회로 번호(GX Works2 화면과 같은 번호) — 펼쳐 넣은 회로에는 없다
                note_at = src_note = None
        return {
            "path": L.path, "title": L.title, "cpu": L.cpu, "programs": L.programs,
            "scene": (self._rt.mapping.get("scene") or "") if self._rt else "",   # 이어진 Factory IO 장면(단계 막대가 시작한 길을 안다)
            "program": L.title.split("/")[-1].strip(), "edited": self._edited,
            "edit_saved": self._edit_file(L).exists(),
            "unknown": sorted({i.op for i in ins if not i.known}),
            "common_codes": sum(1 for i in ins if getattr(i, "common", False)),      # 공통 표로 읽은 명령 수(이 CPU의 표가 없거나 표에 없는 코드)
            "unsupported": [{"i": i, "op": op} for i, op in unsupported(ins)],
            "instructions": [{"op": i.op, "args": [o.text for o in i.operands], "kind": kind(i.op), "known": i.known}
                             for i in ins],
            "rungs": rungs, "grid_cols": cols,
            "fbcalls": self._fbcalls(L),          # FB 인스턴스 → 입출력 핀 연결(래더의 FB 상자 — ladedit.js)
            "blocks": blocks, "steps": steps, "step_total": steps[-1],
            "mapping": self._rt.mapping if self._rt else {},
            "auto_mapping": auto_mapping(ins),
        }

    def _fbcalls(self, L):
        """FB 상자의 핀 연결 — D 번호를 옮겼으면(dev_ren) 옮긴 번호로"""
        fc = getattr(L, "fbcalls", None) or {}
        for t in ((self._rt.mapping or {}).get("dev_ren") or []) if getattr(self, "_rt", None) else []:
            import humanize
            fc = humanize.rename_any(fc, humanize.shift([t])) if len(t) == 3 else fc
        return fc

    @staticmethod
    def _block(ins, a, b, lay, cols):
        """래더 화면의 한 블록: 설명문·포인터는 글 한 줄, 나머지는 격자(칸마다 접점·선, 줄마다 출력)"""
        k = kind(ins[a].op)
        if k in ("note", "label"):
            return {"kind": k, "first": a, "n": b - a, "text": str(ins[a])}
        return {"kind": "end" if k == "end" else "rung", "first": a, "n": b - a, "errors": lay["errors"],
                # 모르는 명령 코드·스택 오류가 있는 회로는 구조를 믿을 수 없다 → 래더에서 고치지 못하게(통째로 지우기만)
                "locked": bool(lay["errors"]) or any(not i.known for i in ins[a:b]),
                "grid": grid_from_layout(lay, ins, cols)}

    # ---------- 편집 ----------
    def apply_ladder(self, segments, count=None):
        """래더 화면에서 고친 것을 변환(F4)해 바로 시뮬레이터에 적용한다.
        segments = 블록 목록({"keep": [a, b]} · {"il": 글} · {"grid": 격자}), count = 화면이 알고 있는 스텝 수(어긋나면 거절)."""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        cur = self._loaded.instructions
        if count is not None and count != len(cur):
            return {"ok": False, "error": "프로그램이 그사이 바뀌었습니다 — 다시 시도하세요", "stale": True, "project": self._project_json()}
        try:
            ins, firsts = compile_segments(segments or [], cur)
            ins = self._with_raw(ins)
        except ConvertError as e:
            return {"ok": False, "error": f"변환하지 못했습니다 — {e}", "seg": getattr(e, "seg", None)}
        except (KeyError, TypeError, ValueError, IndexError) as e:
            return {"ok": False, "error": f"변환하지 못했습니다 ({type(e).__name__}: {e})"}
        if not ins:
            return {"ok": False, "error": "명령이 하나도 없습니다"}
        self._swap_program(ins)
        self._edited = True
        self._autosave_edit()
        if not self._map_file(self._loaded).exists():
            self._apply_mapping(self._mapping_for(self._loaded))
        return {"ok": True, "project": self._project_json(), "firsts": firsts,
                "check": self.check_il("\n".join(str(i) for i in ins))}

    def _edit_file(self, loaded):
        return EDITS / (self._map_file(loaded).stem + ".il.txt")

    def il_text(self):
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        lines = []
        rungs = {r.first for r in build_ladder(self._loaded.instructions)}
        for n, ins in enumerate(self._loaded.instructions):
            if n in rungs and n:
                lines.append("")
            lines.append(str(ins))
        return {"ok": True, "text": "\n".join(lines) + "\n"}

    def check_il(self, text):
        """적용하기 전에 검사만: 문법·스택 오류, 시뮬레이터가 모르는 명령"""
        ins = parse_il_text(text or "")
        errs = []
        for r in build_ladder(ins):
            errs += r.errors
        if ins and ins[-1].op != "END":
            errs.append("마지막에 END가 없습니다 (없어도 돌지만 GX Works2에서는 필요)")
        from gxw_ladder.plc import valid_operand
        labels = {i.op.rstrip(":") for i in ins if kind(i.op) == "label"}
        steps = step_numbers(ins, self._loaded.cpu if self._loaded else "")
        for n, i in enumerate(ins):
            for o in i.operands:
                if not valid_operand(o.text):
                    errs.append(f"스텝 {steps[n]}: 장치 '{o.text}'를 읽을 수 없습니다")
                elif o.text.upper().startswith("P") and o.text[1:].isdigit() and o.text.upper() not in labels \
                        and i.op.rstrip("P") in ("CJ", "SCJ", "JMP", "CALL", "FCALL", "BREAK"):
                    errs.append(f"스텝 {steps[n]}: 포인터 {o.text}가 프로그램에 없습니다")
        return {"ok": True, "steps": steps[-1], "errors": errs[:30],
                "unsupported": [f"스텝 {steps[n]}: {op}" for n, op in unsupported(ins)][:30]}

    def instruction_list(self):
        """시뮬레이터가 아는 명령 이름 (편집기 도움말·자동 완성용)"""
        from gxw_ladder.plc import NOOP, supported_list
        return {"ok": True, "supported": supported_list(), "noop": sorted(NOOP)}

    def apply_il(self, text):
        """고친 명령어 목록을 바로 시뮬레이터에 적용한다(장치 값·실행 상태·Factory IO 연결은 그대로)"""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        ins = self._with_raw(parse_il_text(text or ""))
        if not ins:
            return {"ok": False, "error": "명령이 하나도 없습니다"}
        self._swap_program(ins)
        self._edited = True
        self._autosave_edit()
        if not self._map_file(self._loaded).exists():   # 매핑을 저장한 적 없으면 새 프로그램에 맞춰 자동으로
            self._apply_mapping(self._mapping_for(self._loaded))
        return {"ok": True, "project": self._project_json(), "check": self.check_il(text)}

    def _tidy_plan(self):
        import humanize
        import hmiscada  # noqa: F401 — HMI 정의를 읽는 길
        m = self._rt.mapping or {}
        names = dict(getattr(self._loaded, "names", None) or {})
        names.update(m.get("names") or {})
        out = [d for t in ("inputs", "outputs", "input_registers", "holding_registers") for d in (m.get(t) or {})]
        out += [str(t.get("dev") or "") for t in m.get("opc_tags") or []]
        out += re.findall(r'"([DMTC]\d+)"', json.dumps(self._hmi_def() or {}))
        out += [d for d in names if not humanize.odd(d)]                  # 이름(GX 코멘트)이 붙은 번호는 임자가 있다
        ins = self._loaded.instructions
        return ins, humanize.plan(ins, names, out)

    def ladder_tidy(self, apply=False):
        """장치 번호 정리 — GX Works2가 자동으로 매긴 큰 번호(D13305 …)를 구역의 번호대로(humanize.py). 시뮬레이터로 같은 동작일 때만 넣는다."""
        import humanize
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        ins, p = self._tidy_plan()
        ren = p["ren"]
        out = {"ok": True, "n": len(ren), "groups": p["groups"], "skipped": p["skipped"], "cleared": p["cleared"], "resets": p["resets"], "applied": False}
        if not ren:
            return out
        same, why = humanize.same(ins, ren, 400, still=p["resets"])
        out.update(same=same, checked=why)
        if not same:
            return dict(out, ok=False, error=f"번호를 바꾼 래더가 다르게 움직여 넣지 않았습니다 ({why})")
        if not apply:
            return out
        now, was, values = "\n".join(str(i) for i in ins), self._edited, {}
        rt = self._rt
        run = rt.running
        rt.running = False                                   # 옮기는 동안 잠깐 세운다 — 단계 값이 그사이 바뀌지 않게
        try:
            time.sleep(0.1)
            plc = rt.plc
            with plc.lock:
                for a, b in ren.items():
                    for x, y in [(a, b)] + ([(a[0] + c + a[1:], b[0] + c + b[1:]) for c in "NS"] if a[0] in "TC" else []):
                        for box in (plc.bits, plc.words):
                            if x in box:
                                box[y] = box[x]
                    if a in plc.forced:
                        plc.forced.discard(a)
                        plc.forced.add(b)
            r = self.apply_il(humanize.rename(now, ren))
            if not r.get("ok"):
                return r
            m = dict(self._rt.mapping)
            m["names"] = {**(m.get("names") or {}), **p["names"]}
            self.save_mapping(m)
        finally:
            self._rt.running = run
        self._fix_undo.append({"il": now, "edited": was, "values": values, "summary": f"장치 번호 정리 {len(ren)}개"})
        del self._fix_undo[:-10]
        return dict(out, applied=True, project=self._project_json())

    def ladder_renumber(self, ranges, il_fix=None, apply=False):
        """D 레지스터를 구역째 옮긴다 — ranges [[처음, 끝, 더할 값]…], il_fix [[옮긴 뒤의 줄, 바꿀 줄]…](FMOV 개수처럼 범위가 달라지는 명령).
        래더 · I/O 매핑 · OPC 태그 · HMI 화면 · 시작 신호 · 지금 값(재고)을 한꺼번에. 시뮬레이터로 같은 동작일 때만. Factory IO는 잠깐 멈춘다."""
        import shutil
        import humanize
        import hmiscada
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        ren = humanize.shift(ranges)
        if len(set(ren.values())) != len(ren):
            return {"ok": False, "error": "옮긴 자리가 서로 겹칩니다"}
        ins = self._loaded.instructions
        now = "\n".join(str(i) for i in ins)
        hmi = self._hmi_def() or {}
        m = self._rt.mapping or {}
        busy = {f"{k}{n}" for k, n in humanize.used(ins)} | set(re.findall(r"\bD\d+\b", json.dumps([hmi, m], ensure_ascii=False)))
        hit = sorted((set(ren.values()) & busy) - set(ren), key=lambda d: int(d[1:]))
        if hit:
            return {"ok": False, "error": "옮길 자리를 이미 쓰고 있습니다: " + ", ".join(hit[:12])}
        text = humanize.rename(now, ren)
        for a, b in il_fix or []:
            if text.split("\n").count(a) != 1:
                return {"ok": False, "error": f"바꿀 줄 '{a}'이(가) 한 곳이 아닙니다({text.split(chr(10)).count(a)}곳)"}
            text = "\n".join(b if x == a else x for x in text.split("\n"))
        for seed in (3, 4):
            same, why = humanize.same(ins, ren, 400, seed, text=text, words=(0, 1, 2, 5, 20, 54))
            if not same:
                return {"ok": False, "error": f"옮긴 래더가 다르게 움직여 넣지 않았습니다 ({why})"}
        moved = {a: b for a, b in ren.items() if a in busy}
        out = {"ok": True, "n": len(moved), "checked": why, "applied": False}
        if not apply:
            return dict(out, moved=moved)
        tag = time.strftime("%Y%m%d-%H%M%S")
        mf, hf = self._map_file(self._loaded), DATA / "hmi" / (self._map_file(self._loaded).stem + ".json")
        for f in (mf, hf, self._edit_file(self._loaded), DATA / "start_signals.json"):
            if f.exists():
                shutil.copyfile(f, f.with_name(f.name + f".bak-renumber-{tag}"))
        paused = bool(m.get("opc_tags")) and self._fio_pause_screen(True).get("ok")      # 옮기는 동안 컨베이어가 센서를 지나가지 않게
        opc = bool(self._opc and self._opc.status().get("running"))
        run = self._rt.running
        self._rt.running = False
        try:
            if opc:
                self.opc_stop()                              # 옛 태그로 새 자리의 값을 주고받지 않게(저장소는 Factory IO를 계속 붙잡는다)
            time.sleep(0.2)
            r = self.apply_il(text)
            if not r.get("ok"):
                return r
            plc = self._rt.plc
            with plc.lock:
                snap = {a: plc.words.get(a, 0) for a in ren}
                for a in ren:
                    plc.words[a] = 0
                for a, b in ren.items():
                    plc.words[b] = snap[a]
                plc.forced = {ren.get(d, d) for d in plc.forced}
            m2 = humanize.rename_any({k: v for k, v in m.items() if k != "dev_ren"}, ren)
            m2["dev_ren"] = list(m.get("dev_ren") or []) + [[int(x) for x in t] for t in ranges]
            self.save_mapping(m2)
            if hf.exists():
                t = hf.with_name(hf.name + ".tmp")                  # 쓰는 도중 앱이 꺼져도 빈 파일이 남지 않게(2026-12-07에 실제로 비었다)
                t.write_text(json.dumps(humanize.rename_any(json.loads(hf.read_text(encoding="utf-8")), ren), ensure_ascii=False, indent=1), encoding="utf-8")
                os.replace(t, hf)
            sf = DATA / "start_signals.json"
            if sf.exists():
                al = json.loads(sf.read_text(encoding="utf-8"))
                name = Path(self._loaded.path).name.lower()
                sf.write_text(json.dumps({k: humanize.rename_any(v, ren) if k.replace("\\", "/").rsplit("/", 1)[-1] == name else v for k, v in al.items()}, ensure_ascii=False), encoding="utf-8")
            self.__dict__.pop("_runsig_cache", None)
        finally:
            if opc:
                self.opc_start()
                time.sleep(1.5)                              # Factory IO의 값이 새 자리로 들어온 뒤에 래더를
            self._rt.running = run
            if paused:
                self._fio_pause_screen(False, [-1, 0])
        try:
            self._work_auto()
        except Exception:  # noqa: BLE001
            pass
        return dict(out, applied=True, backup=tag, moved=moved)

    def revert_il(self):
        """파일에서 읽은 원래 프로그램으로 (저장한 편집본도 지운다)"""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        ef = self._edit_file(self._loaded)
        if ef.exists():
            ef.unlink()
        self._swap_program(self._original)
        self._edited = False
        if not self._map_file(self._loaded).exists():
            self._apply_mapping(self._mapping_for(self._loaded))
        return {"ok": True, "project": self._project_json()}

    def _autosave_edit(self):
        """고친 프로그램을 바로 앱 데이터에 저장한다(설정 autosave) — 사용자: "중간에 하던 작업이 저장이 안 되잖아. 굳이 gxw로 만들지 않아도 자동저장이 되도록".
        앱이 업데이트로 다시 켜져도, 다음에 이 파일을 열어도 고친 그대로 이어진다. 원래 프로그램으로 돌아왔으면(되돌리기) 편집본을 지운다. 원본 .gxw는 건드리지 않는다."""
        if not self._loaded or not self._settings.get().get("autosave", True):
            return
        try:
            ef = self._edit_file(self._loaded)
            if self._edited:
                ef.parent.mkdir(parents=True, exist_ok=True)
                ef.write_text("\n".join(str(i) for i in self._loaded.instructions) + "\n", encoding="utf-8")
            elif ef.exists():
                ef.unlink()
        except OSError:
            pass

    def save_edit(self):
        """편집본을 앱 데이터에 저장 — 다음에 이 파일을 열면 편집본으로 열린다. 원본 .gxw는 그대로."""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        ef = self._edit_file(self._loaded)
        ef.parent.mkdir(parents=True, exist_ok=True)
        ef.write_text("\n".join(str(i) for i in self._loaded.instructions) + "\n", encoding="utf-8")
        return {"ok": True, "project": self._project_json(), "path": str(ef)}

    def save_as(self):
        """다른 이름으로 저장 — 지금 프로그램(편집본 포함)을 고른 자리에 명령 목록 프로젝트(.txt)로 쓰고,
        I/O 매핑·이름·이어진 Factory IO 장면(그래서 공정 설계·QA도)을 같이 옮긴 뒤 그 파일로 다시 연다. 원래 파일은 그대로."""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        import newproject
        stem = Path(self._loaded.path).stem
        try:
            r = self._window.create_file_dialog(SAVE_DLG, directory=str(DATA / "projects"), save_filename=f"{stem}_사본.txt",
                                                file_types=("명령 목록 프로젝트 (*.txt)",))
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"저장 창을 열지 못했습니다: {e}"}
        if not r:
            return {"ok": True, "cancel": True}
        out = Path(r[0] if isinstance(r, (list, tuple)) else r)
        if out.suffix.lower() != ".txt":
            out = out.with_suffix(".txt")
        if out.resolve() == Path(self._loaded.path).resolve():
            return self.save_edit()                       # 같은 파일 = 그냥 저장
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(str(i) for i in self._loaded.instructions) + "\n", encoding="utf-8")
        old_map = self._map_file(self._loaded)
        new_map = MAPS / newproject.map_file_name(str(out), out.stem)
        new_edit = EDITS / (new_map.stem + ".il.txt")
        if new_edit.exists():                             # 같은 이름의 예전 편집본이 새것을 가리지 않게
            new_edit.unlink()
        if old_map.exists():
            new_map.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(old_map, new_map)
        res = self.open_project(str(out))
        if res.get("ok"):
            res["saved_as"] = str(out)
        return res

    def _with_raw(self, ins):
        """글자로 다시 읽은 명령(편집본·편집기) 가운데 원래 파일에 똑같이 있던 것은 그 명령으로 바꾼다 —
        파일의 바이트가 붙어 있어 스텝 수가 정확하고 .gxw로 쓸 때 그대로 옮겨진다(설명문 포함)."""
        seen = {}
        for i in self._original or []:
            if i.raw:
                seen.setdefault(str(i), i)
        return [seen.get(str(i), i) for i in ins]

    # ---------- 래더 최적화 (ladopt.py): 최종 저장할 때만 쓰는, 동작이 같은 더 짧은 래더 — 일하는 래더는 그대로 둔다 ----------
    def _opt_base_ins(self):
        """최적화의 바탕 = 일하는 래더(최적화 판을 돌려 보는 중이면 그 전의 것)"""
        b = getattr(self, "_opt_base", None)
        return b["ins"] if getattr(self, "_opt_on", False) and b else self._loaded.instructions

    def _opt_compute(self, sm400=True):
        """{lines, rules, dropped, checked, ok, before, after, logic_before, logic_after, notes} — 같은 래더면 기억한 것"""
        import hashlib
        import ladopt
        from gxw_ladder.ladder import step_size
        lines = [str(i) for i in self._opt_base_ins()]
        key = (hashlib.sha1("\n".join(lines).encode("utf-8")).hexdigest(), bool(sm400))
        c = getattr(self, "_opt_cache", None)
        if c and c[0] == key:
            return c[1]
        r = ladopt.safe(lines, sm400=sm400)
        count = lambda ls: (lambda ins: (sum(step_size(i) for i in ins), sum(step_size(i) for i in ins if i.op == "NOTE"), sum(1 for i in ins if i.op == "NOTE")))(parse_il_text("\n".join(ls)))      # noqa: E731
        (b, bn, bc), (a, an, ac) = count(lines), count(r["lines"])
        r.update(before=b, after=a, logic_before=b - bn, logic_after=a - an, notes_before=bc, notes_after=ac)
        self._opt_cache = (key, r)
        return r

    def opt_info(self):
        """최적화 판의 크기·검사 결과(계산은 뒤에서 — 큰 래더는 10초쯤) + 지금 어느 판이 돌고 있는가"""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        job = getattr(self, "_opt_job", None)
        if job is None or (job["state"] != "running" and job.get("n") != len(self._opt_base_ins())):
            job = self._opt_job = {"state": "running", "n": len(self._opt_base_ins())}

            def run(job=job):
                try:
                    r = self._opt_compute()
                    job.update(state="done", result={k: r[k] for k in ("rules", "dropped", "checked", "ok", "before", "after", "logic_before", "logic_after", "notes_before", "notes_after")})
                except Exception as e:  # noqa: BLE001
                    job.update(state="error", error=f"{type(e).__name__}: {e}")
            threading.Thread(target=run, daemon=True).start()
        return {"ok": True, "state": job["state"], "result": job.get("result"), "error": job.get("error", ""), "trying": bool(getattr(self, "_opt_on", False))}

    def opt_try(self, on=True):
        """최적화 판만 따로 돌려 본다(on) / 원래 판으로 돌아간다(off) — 장치 값·RUN·연결은 그대로, 편집본·설계는 건드리지 않는다(앱을 다시 켜면 원래 판)"""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        try:
            if on and not getattr(self, "_opt_on", False):
                r = self._opt_compute()
                if not r["ok"] or not r["rules"]:
                    return {"ok": False, "error": "이 래더는 같은 동작으로 줄일 곳을 찾지 못했습니다"}
                base = {"ins": self._loaded.instructions, "edited": self._edited}
                self._opt_swapping = True
                try:
                    self._swap_program(self._with_raw(parse_il_text("\n".join(r["lines"]))))
                finally:
                    self._opt_swapping = False
                self._opt_base, self._opt_on = base, True
            elif not on and getattr(self, "_opt_on", False):
                base = self._opt_base
                self._opt_swapping = True
                try:
                    self._swap_program(base["ins"])
                finally:
                    self._opt_swapping = False
                self._edited, self._opt_on, self._opt_base = base["edited"], False, None
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}
        return {"ok": True, "trying": bool(self._opt_on), "project": self._project_json()}

    def _export_ins(self, opt=False, template=None):
        """저장할 명령들 — opt면 최적화 판(.gxw로 못 쓰는 SM400이면 그것만 빼고 다시), 아니면 일하는 래더 그대로 → (명령들, 최적화 정보 또는 None)"""
        base = self._opt_base_ins()
        if not opt:
            return base, None
        r = self._opt_compute()
        ins = self._with_raw(parse_il_text("\n".join(r["lines"])))
        if template:
            from gxw_ladder.gxwwrite import plan, template_cpu
            if not plan(ins, template_cpu(template), template, self._raw_source())["ok"] and plan(base, template_cpu(template), template, self._raw_source())["ok"]:
                r = self._opt_compute(sm400=False)           # 본 파일에 SM400이 없어 못 쓰는 경우 — 늘 켜짐은 예전 모양 그대로
                ins = self._with_raw(parse_il_text("\n".join(r["lines"])))
        return ins, {k: r[k] for k in ("before", "after", "rules")}

    def _swap_program(self, ins):
        if not getattr(self, "_opt_swapping", False):       # 다른 길로 프로그램이 바뀌었다(설계 고침·되돌리기 …) — 돌려 보던 최적화 판은 끝
            self._opt_on, self._opt_base = False, None
        with self._rt_lock:
            old = self._rt
            old.stop()
            rt = Runtime(ins, old.mapping)
            rt.running = old.running
            rt.link, old.link = old.link, None         # 연결(마스터·슬레이브 역할)은 그대로 넘긴다
            rt.server, old.server = old.server, None
            if rt.link:
                rt.link.close()                         # 다음 스캔에 다시 붙는다
            for k, v in old.plc.bits.items():          # 장치 값은 이어서
                rt.plc.bits[k] = v
            for k, v in old.plc.words.items():
                rt.plc.words[k] = v
            rt.plc.quiet_edges = True                  # 펄스(LDP·PLS …)의 이전 값은 명령 자리로 매겨져 못 넘긴다 — 바꿔 끼운 순간 켜져 있던 조건이 헛 펄스를 내지 않게(예: 끝 지점 LDP → 완료 횟수 INC)
            rt.plc.forced = set(old.plc.forced)        # 강제도 이어서 — 예전엔 설계를 넣을 때마다 강제가 풀려 고장 시험 스위치(XBE)가 도중에 꺼졌다
            self._loaded.instructions = ins
            self._rt = rt
            rt.start()

    # ---------- 모르는 명령 코드 ----------
    def teach_opcode(self, code, mnemonic):
        """해석 못 한 코드(?xx-yy)가 어떤 명령인지 알려 주면 기억하고 다시 읽는다"""
        mnemonic = (mnemonic or "").strip().upper()
        if not mnemonic or " " in mnemonic:
            return {"ok": False, "error": "명령 이름 하나만 넣으세요 (예: SET, ANI, MOVP)"}
        try:
            n_ops = next((len(i.operands) for i in self._loaded.instructions
                          if not i.known and i.op.lstrip("?") == norm_code(code)), None) if self._loaded else None
            from gxw_ladder.decoder import family_of
            save_opcode(OPCODE_FILE, code, mnemonic, n_ops, family_of(self._loaded.cpu if self._loaded else ""))
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        return self._reopen() | {"learned": {norm_code(code): mnemonic}}

    def suggest_opcodes(self):
        """모르는 명령 코드마다 추정(근거·확신) — 화면에서 보고 고른다"""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        from gxw_ladder.suggest import suggest
        src = self._original or self._loaded.instructions
        steps = step_numbers(src, self._loaded.cpu)
        items = suggest(src, self._loaded.cpu)
        for it in items:
            it["step"] = steps[it["step"]]              # 화면에는 GX Works2 스텝 번호로
        return {"ok": True, "cpu": self._loaded.cpu, "items": items}

    def apply_opcodes(self, items):
        """[{code, op}] — 사용자가 확인한 것만 배운다(이 CPU 계열로)"""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        from gxw_ladder.decoder import family_of
        fam = family_of(self._loaded.cpu)
        done = {}
        for it in items or []:
            code, op = str(it.get("code", "")), str(it.get("op", "")).strip().upper()
            if not code or not op or " " in op:
                continue
            try:
                n_ops = next((len(i.operands) for i in (self._original or [])
                              if not i.known and i.op.lstrip("?") == norm_code(code)), None)
                save_opcode(OPCODE_FILE, code, op, n_ops, fam)
                done[norm_code(code)] = op
            except ValueError as e:
                return {"ok": False, "error": str(e)}
        return self._reopen() | {"learned": done}

    def learn_from_csv(self):
        """GX Works2에서 같은 프로그램을 CSV로 내보낸 파일과 맞춰 모르는 코드를 한꺼번에 배운다"""
        if not self._loaded or not self._loaded.path.lower().endswith(".gxw"):
            return {"ok": False, "error": "먼저 .gxw 프로젝트를 여세요"}
        try:
            r = self._window.create_file_dialog(OPEN_DLG, file_types=("GX Works2 CSV (*.csv)", "모든 파일 (*.*)"))
        except Exception as e:
            return {"ok": False, "error": f"파일 창을 열지 못했습니다: {e}"}
        if not r:
            return {"ok": True, "cancel": True}
        return self.learn_from_csv_path(r[0] if isinstance(r, (list, tuple)) else r)

    def learn_from_csv_path(self, path):
        try:
            listing = load_il(path)
            fresh = gxw_ladder.load_any(self._loaded.path, self._loaded.title.split("/")[-1].strip())
        except Exception as e:
            return {"ok": False, "error": f"읽지 못했습니다: {e}"}
        LAST_FORMS.clear()
        learned, problems = learn_from_listing(fresh.instructions, listing)
        for code, mn in learned.items():
            save_opcode(OPCODE_FILE, code, mn)
        from gxw_ladder.decoder import family_of
        for key, code in LAST_FORMS.items():
            mn, n = key.rsplit("/", 1)
            save_opcode(OPCODE_FILE, code, mn, int(n), family_of(self._loaded.cpu))
        res = self._reopen()
        res.update({"learned": learned, "problems": problems})
        return res

    def _reopen(self):
        L = self._loaded
        if not L:
            return {"ok": True}
        running = self._rt.running if self._rt else False
        r = self.open_project(L.path, L.title.split("/")[-1].strip())
        if r.get("ok") and self._rt:
            self._rt.running = running
        return r

    def open_program(self, name):
        """같은 프로젝트의 다른 프로그램(POU)으로"""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        return self.open_project(self._loaded.path, name)

    # ---------- I/O 매핑 ----------
    def _map_file(self, loaded):
        import newproject
        return MAPS / newproject.map_file_name(loaded.path, loaded.title)

    def _mapping_for(self, loaded):
        s = self._settings.get()
        f = self._map_file(loaded)
        m = load_mapping(f) if f.exists() else auto_mapping(loaded.instructions)
        for d, nm in (getattr(loaded, "names", None) or {}).items():     # 레이블·FB를 푼 .gxw: 레이블에 준 장치의 이름(매핑에 적힌 이름이 먼저)
            m.setdefault("names", {}).setdefault(d, nm)
        m["factoryio"] ={"host": s["fio_host"], "port": int(s["fio_port"]), "unit": int(s["fio_unit"])}
        m["scan_ms"] = int(s["scan_ms"])
        return m

    def save_mapping(self, mapping):
        """화면에서 고친 매핑을 검사해 저장하고 바로 적용한다"""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        from gxw_ladder.plc import parse_dev
        clean = {}
        for sect in ("inputs", "outputs", "input_registers", "holding_registers"):
            clean[sect] = {}
            for dev, addr in (mapping.get(sect) or {}).items():
                dev = str(dev).strip().upper()
                try:
                    parse_dev(dev)
                    addr = int(addr)
                except (ValueError, TypeError):
                    return {"ok": False, "error": f"잘못된 칸: {dev} → {addr}"}
                if not 0 <= addr <= 65535:
                    return {"ok": False, "error": f"주소는 0~65535: {dev} → {addr}"}
                clean[sect][dev] = addr
        clean["names"] = {str(k).upper(): str(v) for k, v in (mapping.get("names") or {}).items() if str(v).strip()}
        scene = mapping.get("scene", (self._rt.mapping.get("scene") if self._rt else "") or "")   # 이 파일에 이어 둔 Factory IO 장면(해설·AI가 본다)
        if scene:
            clean["scene"] = str(scene)
        opc_tags = mapping.get("opc_tags", (self._rt.mapping.get("opc_tags") if self._rt else None) or None)   # 이름 붙은 OPC 태그(다른 브리지에 맞춘 장면용) — 화면이 안 보내도 지킨다
        if opc_tags:
            clean["opc_tags"] = [dict(t) for t in opc_tags if isinstance(t, dict) and t.get("name") and t.get("dev")]
        dr = mapping.get("dev_ren", (self._rt.mapping.get("dev_ren") if self._rt else None))   # D 번호를 구역째 옮긴 것(FB 상자의 핀 번호를 맞춘다)
        if dr:
            clean["dev_ren"] = dr
        for k in ("scan_ms", "opc_delay_ms", "plc_time_scale"):     # 스캔 주기 · OPC 신호 지연 · PLC 시간 배율 — 화면이 안 보내도 지킨다
            v = mapping.get(k, (self._rt.mapping.get(k) if self._rt else None))
            if v is not None:
                clean[k] = float(v) if k == "plc_time_scale" else int(v)
        MAPS.mkdir(parents=True, exist_ok=True)
        f = self._map_file(self._loaded)
        f.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
        self._apply_mapping(self._mapping_for(self._loaded))
        return {"ok": True, "mapping": self._rt.mapping}

    # ----- Modbus · OPC UA 설정 내보내기 · 가져오기 (connio.py)
    def conn_export(self, kind):
        """kind json(전체) | io(Modbus 주소표 CSV) | opc(OPC UA 태그표 CSV) | mdb(MX OPC Server 설정)"""
        import connio
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        stem, m = Path(self._loaded.path).stem, self._rt.mapping or {}
        what = {"json": ("_connection.json", "연결 설정"), "io": ("_modbus.csv", "Modbus 주소표"), "opc": ("_opcua.csv", "OPC UA 태그표"), "mdb": ("_MXOPC.mdb", "MX OPC Server 설정")}.get(kind)
        if not what:
            return {"ok": False, "error": "모르는 형식입니다"}
        ext = what[0].rsplit(".", 1)[-1]
        try:
            tpl = None
            if kind == "mdb":
                tpl = connio.find_mdb()
                if not tpl:                                  # MX OPC Server가 없는 PC: 본으로 쓸 설정 파일을 고른다
                    r = self._window.create_file_dialog(OPEN_DLG, file_types=("본으로 쓸 MX OPC 설정 (*.mdb)",))
                    if not r:
                        return {"ok": True, "cancel": True}
                    tpl = Path(r[0] if isinstance(r, (list, tuple)) else r)
            f = self._window.create_file_dialog(SAVE_DLG, save_filename=stem + what[0], file_types=(f"{what[1]} (*.{ext})",))
            if not f:
                return {"ok": True, "cancel": True}
            out = Path(f[0] if isinstance(f, (list, tuple)) else f)
            if out.suffix.lower() != f".{ext}":
                out = out.with_name(f"{out.name}.{ext}")
            note = ""
            if kind == "mdb":
                r = connio.write_mdb(tpl, out, m, self._settings.get())
                note = f"태그 {r['tags']}개 · 장치 {r['device']} (본: {tpl.name})" + (f" · Modbus 장치 {connio.MB_NAME} 태그 {r['modbus']}개" + ("" if r["modbus_on"] else "(OPC로 붙는 프로젝트라 꺼 둠)") if r["modbus"] else "") + (f" · 실수 태그 {r['scaled']}개는 정수 그대로(배율은 MX OPC에서)" if r["scaled"] else "") + (f" · 못 넣은 것 {len(r['skipped'])}개" if r["skipped"] else "")
            else:
                out.write_bytes({"json": lambda: json.dumps(connio.dump(m, self._settings.get(), stem), ensure_ascii=False, indent=2).encode("utf-8"), "io": lambda: connio.io_csv(m), "opc": lambda: connio.opc_csv(m)}[kind]())
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"내보내지 못했습니다: {e}"}
        return {"ok": True, "path": str(out), "note": note}

    def conn_import_pick(self):
        """가져올 파일 고르기 → 바뀌는 것(diff)만 알려 준다(아직 안 바꿈)"""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        try:
            r = self._window.create_file_dialog(OPEN_DLG, file_types=("연결 설정 (*.json;*.csv;*.mdb)", "모든 파일 (*.*)"))
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"파일 창을 열지 못했습니다: {e}"}
        if not r:
            return {"ok": True, "cancel": True}
        return self.conn_import_check(r[0] if isinstance(r, (list, tuple)) else r)

    def conn_import_check(self, path):
        import connio
        try:
            got = connio.load(path, DEFAULTS, self._rt.mapping)
            return {"ok": True, "path": str(path), "kind": got["kind"], "diff": connio.diff(self._rt.mapping or {}, self._settings.get(), got), "notes": got["notes"]}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"가져오지 못했습니다: {e}"}

    def conn_import_apply(self, path):
        """가져온 설정을 넣는다 — 예전 매핑은 .bak-conn-시각으로"""
        import shutil
        import connio
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        try:
            got = connio.load(path, DEFAULTS, self._rt.mapping)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"가져오지 못했습니다: {e}"}
        cur = json.loads(json.dumps(self._rt.mapping or {}))
        was_tags, was = cur.get("opc_tags") or [], self._settings.get()
        f = self._map_file(self._loaded)
        if f.exists():
            shutil.copyfile(f, f.with_name(f"{f.name}.bak-conn-{time.strftime('%Y%m%d-%H%M%S')}"))
        r = self.save_mapping(connio.merge(cur, got["mapping"]))
        if not r.get("ok"):
            return r
        ch = {k: v for k, v in got["settings"].items() if was.get(k) != v}
        if ch:
            self._settings.update(**ch)
        note = []
        if self._opc and ((self._rt.mapping.get("opc_tags") or []) != was_tags or {"opc_host", "opc_port"} & set(ch)):
            o = self.opc_start()                             # 켜져 있던 OPC UA 서버는 새 태그로 다시
            note.append("OPC UA 서버를 새 설정으로 다시 켰습니다" if o.get("ok") else f"OPC UA 서버를 다시 켜지 못했습니다: {o.get('error')}")
        if any(k.startswith(("fio_", "mb_")) and k != "fio_speed" for k in ch):
            note.append("Modbus는 [연결]을 다시 눌러야 새 설정으로 붙습니다")
        try:
            self._work_auto()
        except Exception:  # noqa: BLE001
            pass
        return {"ok": True, "project": self._project_json(), "settings": self._settings.get(), "note": " · ".join(note)}

    def reset_mapping(self):
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        f = self._map_file(self._loaded)
        if f.exists():
            f.unlink()
        self._apply_mapping(self._mapping_for(self._loaded))
        return {"ok": True, "mapping": self._rt.mapping}

    def _apply_mapping(self, m):
        with self._rt_lock:
            rt = self._rt
            rt.mapping = m
            if rt.server:
                rt.server.map = m
            if rt.link and rt.link.role != "tcp_client":
                rt.link.map = m
            elif rt.link:
                was = rt.link
                rt.link = FactoryIOLink(m)
                was.close()

    # ---------- 소프트 PLC ----------
    def plc_state(self):
        if not self._rt:
            return {"ok": True, "state": None, "rev": self._ui_rev, "tutor_rev": self._tutor_rev}
        st = self._rt.status()
        if self._loaded and time.time() - getattr(self, "_stk_poll", 0) > 3:      # 창고 칸 표: QA를 안 켜도 앱을 다시 켜면 되살리고 바뀌면 저장(예전엔 QA 상황판만 불러 앱 재시작 뒤 칸 표가 비었다)
            self._stk_poll = time.time()
            self._stacker_save()
        st["opc"] = self._opc.status() if self._opc else None
        st["ai"] = self._mcp.level if self._mcp.httpd else None
        st["stop_reason"] = self.stop_reason()
        return {"ok": True, "state": st, "rev": self._ui_rev, "tutor_rev": self._tutor_rev}

    # ---------- OPC UA 서버 ----------
    def opc_start(self, cfg=None):
        """PLC 장치를 OPC UA 태그로 내보내는 서버를 켠다 (Factory IO 'OPC Client DA/UA' 드라이버가 여기에 붙는다)"""
        if not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        cfg = cfg or {}
        patch = {k: cfg[k] for k in ("opc_host", "opc_port") if k in cfg}
        if patch:
            self._settings.update(**patch)
        s = self._settings.get()
        self.opc_stop()
        # 이름 붙은 태그로 붙는 프로젝트(Factory IO OPC 장면)는 OPC 서버를 앱과 따로 도는 프로세스(gxw_ladder/opcstore.py)에 둔다:
        # 앱을 다시 켜는 동안 서버가 꺼지면 Factory IO의 OPC 드라이버가 오류로 멈춰 손으로 CONNECT를 눌러야 했다(거부든 끊긴 채널이든).
        # 앱은 로컬 소켓(port + 9)으로 바뀐 값만 주고받는다. 끄기 = 설정 opc_store False(예전처럼 앱 안의 서버).
        port = int(s["opc_port"])
        named = bool(self._rt.mapping.get("opc_tags"))
        ident_changed = self._opc_identity()
        if named and s.get("opc_store", True) and not os.environ.get("PYTEST_CURRENT_TEST"):
            from gxw_ladder.opcstore import OpcStoreLink
            if ident_changed:                          # 인증서·이름이 바뀌었다 → 떠 있는 저장소를 끄고 새로(그 저장소에 붙어 있던 Factory IO는 다시 CONNECT)
                OpcStoreLink(lambda: None, s["opc_host"], port, port + 9, tags=lambda: []).stop(quit_store=True)
                time.sleep(6)
            b = OpcStoreLink(lambda: self._rt.plc if self._rt else None, s["opc_host"], port, port + 9,
                             tags=lambda: (self._rt.mapping.get("opc_tags") or []) if self._rt else [], cert_dir=str(DATA / "certs"),
                             delay=lambda: self._opc_delay_now())
        else:
            b = OpcUaBridge(lambda: self._rt.plc if self._rt else None, s["opc_host"], port,
                            names=lambda: (self._rt.mapping.get("names") or {}) if self._rt else {},
                            tags=lambda: (self._rt.mapping.get("opc_tags") or []) if self._rt else [],
                            cert_dir=str(DATA / "certs"))            # Factory IO의 OPC 클라이언트는 서버 인증서가 있어야 붙는다(개인 키 — data/는 저장소에 안 올라간다)
        if not b.start():
            err = b.error or "서버를 켜지 못했습니다"
            b.stop()
            return {"ok": False, "error": err}
        self._opc = b
        # (예전엔 여기서 Factory IO auto.cfg에 ua_reconnect_timeout = 1시간을 적었다 — 그러면 Factory IO가 다른 서버(팀 브리지)에도
        #  예전 세션으로만 다시 붙으려 해 CONNECT가 안 먹었다. OPC 저장소가 있어 필요 없어 뺐다.)
        return {"ok": True, "opc": b.status(), "settings": self._settings.get()}

    def _opc_identity(self):
        """프로젝트 곁에 팀 OPC 브리지의 인증서(bridge/certs/server_cert.der · server_key.pem)가 있으면 앱의 OPC 서버도 그 인증서·이름으로 열게
        data/certs/opc_identity.json을 적는다(없으면 지운다). Factory IO는 붙었던 서버의 인증서를 기억해, 브리지 ↔ 앱을 바꿀 때 CONNECT가 안 됐다.
        → 바뀌었으면 True(OPC 저장소를 다시 띄워야 적용)."""
        import re
        f = DATA / "certs" / "opc_identity.json"
        want = None
        try:
            if self._loaded and self._loaded.path:
                b = Path(self._loaded.path).parent / "bridge"
                cert, key = b / "certs" / "server_cert.der", b / "certs" / "server_key.pem"
                if cert.exists() and key.exists():
                    uri = "urn:factory-bridge:server"
                    try:
                        m = re.search(r'uri\s*=\s*"(urn:[^"]+)"', (b / "bridge.py").read_text(encoding="utf-8", errors="replace"))
                        uri = m.group(1) if m else uri
                    except OSError:
                        pass
                    want = {"cert": str(cert), "key": str(key), "uri": uri}
        except Exception:  # noqa: BLE001
            want = None
        try:
            old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
        except ValueError:
            old = None
        if want == old:
            return False
        f.parent.mkdir(parents=True, exist_ok=True)
        if want:
            f.write_text(json.dumps(want, ensure_ascii=False, indent=1), encoding="utf-8")
        elif f.exists():
            f.unlink()
        return True

    def _opc_delay_now(self):
        """지금 쓸 OPC 신호 지연(ms) = 정한 지연 ÷ PLC 시간 배율 — 지연은 '1배속에서의 실제 시간'으로 정하고, 4배속이면 공장의 시간으로 같은 만큼(¼)만 늦춘다"""
        if not self._rt:
            return 0
        try:
            ms = float(self._rt.mapping.get("opc_delay_ms") or 0)
            sc = max(0.1, float(self._rt.mapping.get("plc_time_scale") or 1))
        except (TypeError, ValueError):
            return 0
        return ms / sc

    def plc_time_scale_set(self, v):
        """PLC 시간 배율 — Factory IO의 배속(1·2·3·4…)과 같게 두면 타이머·시계 릴레이가 '공장의 시간'으로 가고, OPC 신호 지연도 그만큼 줄어든다.
        사용자: "지연시간 조절해서 4배속으로 작업해도 1배속에서 같은 결과". 이 프로젝트의 매핑에 저장, 바로 적용."""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        try:
            v = round(max(0.1, min(10.0, float(v))), 2)
        except (TypeError, ValueError):
            return {"ok": False, "error": "숫자(배)를 넣으세요"}
        self._map_put("plc_time_scale", v if v != 1 else None)
        return {"ok": True, "plc_time_scale": v}

    def _map_put(self, key, value):
        """매핑 파일의 한 칸만 바꾼다(None = 지움) + 돌고 있는 매핑에도"""
        f = self._map_file(self._loaded)
        try:
            data = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        except ValueError:
            data = {}
        if value is None:
            data.pop(key, None)
            self._rt.mapping.pop(key, None)
        else:
            data[key] = value
            self._rt.mapping[key] = value
        MAPS.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def opc_delay_set(self, ms):
        """OPC 신호 지연(ms, 한 방향) — 이 프로젝트의 매핑에 저장, 다음 주고받기부터 바로 적용.
        GX Works2 + 팀 브리지(주기 ~220 ms)에 맞춰 짠 래더가 앱의 빠른 응답에서 다르게 도는 것을 맞춘다(intel_twin 왼쪽 집기)."""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        try:
            ms = max(0, min(2000, int(ms)))
        except (TypeError, ValueError):
            return {"ok": False, "error": "숫자(ms)를 넣으세요"}
        f = self._map_file(self._loaded)
        try:
            data = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        except ValueError:
            data = {}
        if ms:
            data["opc_delay_ms"] = ms
        else:
            data.pop("opc_delay_ms", None)
        MAPS.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        if ms:
            self._rt.mapping["opc_delay_ms"] = ms
        else:
            self._rt.mapping.pop("opc_delay_ms", None)
        return {"ok": True, "opc_delay_ms": ms, "store": bool(self._opc and getattr(self._opc, "status", lambda: {})().get("store"))}

    def opc_stop(self):
        if self._opc:
            self._opc.stop()
            self._opc = None
        return {"ok": True}

    def plc_run(self, run=True):
        if not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        self._rt.running = bool(run)
        self._user_stop = not run                             # 사람이 세운 STOP인가(AI 도구가 세우면 _ai_plc_mark가 풂) — 리셋 뒤 RUN으로 되돌릴지 정한다
        if run:
            self._ai_plc_stop = 0.0
        return {"ok": True}

    # AI가 시험하느라 PLC를 세운 채 일을 끝내거나 멈추면(한도 · 사용자가 멈춤 · 앱 AI가 죽음) PLC가 STOP으로 남았다
    # (사용자 2026-12-06: "자꾸 plc stop이 되는데") → AI 도구가 세웠으면 적어 두고, 도는 AI가 하나도 없어지면 앱이 다시 RUN에 둔다.
    AI_STOP_MAX = 90.0                                        # AI 도구가 세운 STOP을 AI가 일하는 동안에도 이만큼 넘게 두지 않는다(이어서 시험하면 그때마다 다시 셈)

    def _ai_plc_mark(self, why: str = ""):
        self._ai_plc_stop = time.time()
        self._ai_plc_why = why or "AI가 시험하느라 PLC를 세움"
        self._user_stop = False

    def stop_reason(self) -> dict | None:
        """PLC가 STOP이면 왜인가 → {kind need|fix|user|unknown, title, detail, eta} (RUN이면 None)
        (사용자 2026-12-06: "꼭 필요해서 멈춘 거면 필요해서 멈춘 거다, 수정 중이라 멈춘 거다 라는 걸 좀 확실하게 보이게")"""
        rt = self._rt
        if not rt or rt.running:
            return None
        now = time.time()
        info = getattr(rt, "stop_info", None) or {}
        since = int(now - float(info.get("at") or now))
        if getattr(self, "_manual", None):
            return {"kind": "user", "title": "직접 위치 보정 중이라 멈춤", "detail": "Factory IO에서 설비를 옮기는 동안 세워 둡니다 — [보정 끝]을 누르면 다시 돕니다", "since": since, "eta": None}
        if getattr(self, "_resetting", 0.0) and now - self._resetting < 300:
            return {"kind": "fix", "title": "수정 중이라 멈춤 — 공장을 처음 상태로 되돌리는 중", "detail": "Factory IO 장면을 되돌리고 PLC를 비운 뒤 곧바로 다시 RUN에 둡니다", "since": since, "eta": None}
        if getattr(self, "_ai_plc_stop", 0.0):
            left = max(0, int(self.AI_STOP_MAX - (now - self._ai_plc_stop)))
            return {"kind": "need", "title": "필요해서 멈춤 — " + str(getattr(self, "_ai_plc_why", "") or "AI의 시험 중"),
                    "detail": f"고장이 아닙니다. 시험이 끝나면 RUN으로 돌아갑니다(늦어도 {left}초 안에 앱이 되돌림). 그동안 [다시 붙이기]는 누르지 마세요.", "since": since, "eta": left}
        if getattr(self, "_user_stop", False):
            return {"kind": "user", "title": "직접 세움", "detail": "F5 · RUN/STOP 단추로 세운 STOP입니다 — 앱은 건드리지 않습니다", "since": since, "eta": None}
        left = max(0, int(self.PLC_STOP_MAX - since))
        return {"kind": "unknown", "title": "까닭 없이 멈춤 — 곧 다시 RUN", "detail": f"앱이 {left}초 안에 다시 RUN에 둡니다" + (f" · 세운 곳: {info.get('who')}" if info.get("who") else ""), "since": since, "eta": left}

    PLC_STOP_MAX = 20.0                                       # QA 중에 누가 세웠든(사람이 세운 것 · 리셋 중 빼고) STOP이 이만큼 넘으면 RUN으로 되돌린다

    def _plc_watchdog(self):
        """QA 상황판이 물을 때마다 — 사람이 세운 것도, 리셋 중도, AI 시험 중(_ai_plc_stop)도 아닌 STOP이 PLC_STOP_MAX 넘게 이어지면 RUN.
        (사용자 2026-12-06: "아직도 앱이 자꾸 plc를 멈추는데" — 어디서 세우든 공장이 가만히 서 있지 않게, 누가 세웠는지는 stop_info로 보인다)"""
        rt = self._rt
        if not rt or rt.running or getattr(self, "_user_stop", False) or getattr(self, "_ai_plc_stop", 0.0) or getattr(self, "_manual", None):
            return False
        if getattr(self, "_resetting", 0.0) and time.time() - self._resetting < 300:
            return False
        info = getattr(rt, "stop_info", None) or {}
        if time.time() - float(info.get("at") or 0) < self.PLC_STOP_MAX:
            return False
        rt.running = True
        if "restart" in str(info.get("who") or "") and self._ladder_only():   # 되돌리다 멈춘 것 — 메모리가 비었을 수 있다: 래더의 운전 신호도 다시
            def give():
                try:
                    self.run_signals(auto=True, saved=self._mcp.control._start_signals(None))
                except Exception:  # noqa: BLE001
                    pass
            threading.Thread(target=give, daemon=True).start()
        self._repair_note = f"PLC가 까닭 없이 STOP으로 {int(time.time() - float(info.get('at') or 0))}초 서 있어 다시 RUN에 두었습니다 (세운 곳: {info.get('who') or '모름'})"
        return True

    def _ai_plc_restore(self):
        if not getattr(self, "_ai_plc_stop", 0.0) or not self._rt or self._rt.running:
            self._ai_plc_stop = 0.0
            return False
        if getattr(self, "_manual", None):                   # 직접 위치 보정 중 — 사용자가 세워 둔 것
            return False
        team = getattr(self, "_team", None)
        ag = getattr(self, "_agent", None)
        busy = (team is not None and team.any_running()) or (ag is not None and getattr(ag, "state", "") in ("starting", "running"))
        if busy and time.time() - self._ai_plc_stop < self.AI_STOP_MAX:   # AI가 일하는 중이어도 세운 지 오래면(시험을 잊음) 되돌린다
            return False
        if time.time() - self._ai_plc_stop < 3.0:
            return False
        self._ai_plc_stop = 0.0
        self._rt.running = True
        self._repair_note = "AI가 시험하느라 세워 둔 PLC를 AI 일이 끝나 다시 RUN에 두었습니다"
        return True

    def plc_force(self, dev, value=None, on=True):
        """강제 ON/OFF·강제 값 (on=False면 풀기, dev=None이면 모두 풀기)"""
        if not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        try:
            if not on:
                self._rt.plc.unforce(dev)
            else:
                self._rt.plc.force(dev, value)
        except ValueError as e:
            return {"ok": False, "error": f"장치 이름이 잘못됐습니다: {e}"}
        return {"ok": True, "forced": sorted(self._rt.plc.forced)}

    def plc_write(self, dev, value):
        if not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        try:
            self._rt.plc.write(dev, value)
        except ValueError as e:
            return {"ok": False, "error": f"장치 이름이 잘못됐습니다: {e}"}
        return {"ok": True}

    def plc_reset(self):
        if not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        self._rt.plc.reset()
        return {"ok": True}

    # ---------- HMI · SCADA 화면 (hmiscada.py · web/hmi.js) ----------
    # 정의는 프로젝트마다 data/hmi/<매핑 파일 이름>.json — 세이브(.gxwsave)에는 hmi.json으로 들어간다.
    def _hmi_file(self):
        import hmiscada
        return hmiscada.file_for(DATA, self._map_file(self._loaded))

    def _hmi_make(self, taglist=None):
        import hmiscada
        m = (self._rt.mapping if self._rt else None) or {}
        scene = str(m.get("scene") or "")
        spec = None
        if scene and Path(scene).is_file():
            try:
                spec = self._spec_load(scene)
            except Exception:  # noqa: BLE001
                spec = None
        tl = Path(taglist) if taglist else hmiscada.find_taglist(self._loaded.path, scene)
        rows, note = None, ""
        if tl and Path(tl).is_file():
            try:
                rows = hmiscada.load_taglist(tl)
            except (OSError, ValueError) as e:
                note = f"태그 표를 읽지 못해 이름으로 짐작했습니다: {e}"
        d = hmiscada.generate(m, rows, spec, Path(self._loaded.path).stem)
        if rows:
            d["taglist"] = str(tl)
            d["notes"].append(f"태그 표: {tl}")
        if note:
            d["notes"].insert(0, note)
        return d

    def hmi_get(self):
        """이 프로젝트의 HMI·SCADA 화면 정의(없으면 래더·I/O로 만들어 저장)"""
        import hmiscada
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        f = self._hmi_file()
        d = hmiscada.load(f) if f.exists() else None
        made = False
        if not isinstance(d, dict) or not isinstance(d.get("pages"), list):
            d, made = self._hmi_make(), True
            hmiscada.save(f, d)
        try:
            hmiscada.annotate_live(d, self.run_signals_table())   # 스위치에 '실제로 공정을 돌리는 비트'(저장하지 않음 — 볼 때마다)
        except Exception:  # noqa: BLE001
            pass
        return {"ok": True, "def": d, "file": str(f), "made": made}

    def hmi_generate(self, taglist=None):
        """[자동으로 다시 만들기] — 예전 정의는 .bak으로 남긴다"""
        import hmiscada
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        f = self._hmi_file()
        old = hmiscada.load(f) if f.exists() else None
        if not taglist and isinstance(old, dict) and old.get("taglist") and Path(old["taglist"]).is_file():
            taglist = old["taglist"]
        if f.exists():
            try:
                shutil.copyfile(f, f.with_name(f.name + ".bak"))
            except OSError:
                pass
        d = self._hmi_make(taglist)
        hmiscada.save(f, d)
        return {"ok": True, "def": d, "file": str(f), "made": True}

    def hmi_pick_taglist(self):
        """팀 태그 표(tag_list.csv — hmi·scada 열)를 골라 그것으로 다시 만든다"""
        try:
            r = self._window.create_file_dialog(OPEN_DLG, file_types=("태그 표 (*.csv)", "모든 파일 (*.*)"))
        except Exception as e:
            return {"ok": False, "error": f"파일 창을 열지 못했습니다: {e}"}
        if not r:
            return {"ok": True, "cancel": True}
        return self.hmi_generate(r[0] if isinstance(r, (list, tuple)) else r)

    def hmi_save(self, defn):
        import hmiscada
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        try:
            d = hmiscada.clean(defn)
        except (ValueError, TypeError) as e:
            return {"ok": False, "error": str(e)}
        if isinstance(defn, dict) and defn.get("taglist"):
            d["taglist"] = str(defn["taglist"])
        d["edited"] = True
        hmiscada.save(self._hmi_file(), d)
        try:
            d = json.loads(json.dumps(d))                     # 저장본에는 live를 넣지 않는다 — 돌려주는 것에만
            hmiscada.annotate_live(d, self.run_signals_table())
        except Exception:  # noqa: BLE001
            pass
        return {"ok": True, "def": d}

    def hmi_press(self, w):
        """화면의 버튼·스위치·숫자 넣기 → 소프트 PLC에 쓴다(누르기는 잠깐 뒤 스스로 풀린다 — hmiscada.press)"""
        import hmiscada
        if not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        w = w if isinstance(w, dict) else {}
        try:
            r = hmiscada.press(self._rt.plc, w.get("action") or {}, w.get("dev"), scale=float(w.get("scale") or 0), value=w.get("value"))
        except (ValueError, TypeError) as e:
            return {"ok": False, "error": str(e)}
        return r


    # ---------- 운전 신호(래더가 공장을 돌리는 비트) — HMI·SCADA 단추 길로 켠다 ----------
    # (사용자 2026-12-01: "공장 안 돈다고 reset만 할 게 아니라 래더상에서 공장을 돌리는 신호를 주는 게 뭔지 보고 HMI·SCADA 버튼을 활성화하는 식으로")
    def _hmi_def(self) -> dict | None:
        """HMI 정의 — 파일이 있으면 그것, 없으면 만들되 저장하지 않는다"""
        import hmiscada
        try:
            f = self._hmi_file()
            d = hmiscada.load(f) if f.exists() else None
            if isinstance(d, dict) and isinstance(d.get("pages"), list):
                return d
            return self._hmi_make()
        except Exception:  # noqa: BLE001
            return None

    def run_signals_table(self) -> list:
        """래더에서 찾은 운전 신호 표(값 없이) — 래더·HMI 정의가 바뀌면 다시"""
        import hmiscada
        L = self._loaded
        if not L or not self._rt:
            return []
        ins = L.instructions
        defn = self._hmi_def()
        key = (id(ins), len(ins), json.dumps(defn, ensure_ascii=False, sort_keys=True)[:200000] if defn else "")
        c = self.__dict__.get("_runsig_cache")
        if c and c[0] == key:
            return c[1]
        names = dict((self._rt.mapping or {}).get("names") or {}) if self._rt else {}
        for k, v in (getattr(L, "names", None) or {}).items():
            names.setdefault(k, v)
        t = hmiscada.run_signals(ins, names, defn)
        self.__dict__["_runsig_cache"] = (key, t)
        return t

    def _runsig_read(self, dev):
        try:
            return self._rt.plc.read(dev)
        except Exception:  # noqa: BLE001
            return 0

    def run_start(self):
        """세이브를 불러온 뒤 · [다시 붙이기] — 래더를 그대로 돌리는 프로젝트의 운전 신호(가동 · 자동 생산)를 준다. 이미 켜진 것 · 정지 조건이 걸린 것은 그대로.
        (2026-12-07: 불러오면 PLC 메모리가 비어 M0이 꺼진 채인데 연결 · RUN만 하고 끝나 '운전 중이 아닙니다'에 머물렀고, [다시 붙이기]를 눌러도 그대로였다)"""
        if not self._loaded or not self._rt or not self._ladder_only() or getattr(self, "_manual", None):
            return {"ok": True, "skipped": True}
        try:
            saved = self._mcp.control._start_signals(None)
        except Exception:  # noqa: BLE001
            saved = None
        self._rt.running = True
        time.sleep(0.5)                                      # Factory IO의 센서 값이 먼저 들어오게
        r = self.run_signals(auto=True, saved=saved)
        return {k: r[k] for k in ("ok", "error", "pressed", "saved_signals", "still_off", "skipped", "note") if k in r}

    def run_signals(self, press=None, auto: bool = False, saved=None, wait: float = 2.5) -> dict:
        """운전 신호 표 + 지금 값. press = [비트 · 이름 · 입력 장치 · 단추 글자] 또는 auto(운전 유지·자동 생산 가운데 꺼진 것)면
        그 비트를 켜는 HMI/SCADA 단추를 눌러 켠다(hmiscada.press — 펄스·토글 규칙 그대로) → 켜졌는지 다시 읽어 표로.
        saved = 예전 저장 신호([{device, value, pulse}]) — 표에서 누를 것을 못 찾았거나 누른 뒤에도 운전 비트가 꺼져 있으면 그것을 같은 장치의 단추 길로(없으면 직접 씀)."""
        import hmiscada
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        plc = self._rt.plc
        table = self.run_signals_table()
        rd = self._runsig_read
        pressed, skipped = [], []
        want = [str(x).strip() for x in (press or []) if str(x).strip()]

        def match(r):
            if not want:
                return False
            keys = {r["bit"].upper(), (r.get("name") or "").upper()}
            for x in r["inputs"]:
                keys |= {x["dev"].upper(), ((x.get("widget") or {}).get("label") or "").upper(), (x.get("name") or "").upper()}
            return any(w.upper() in keys or (len(w) >= 2 and any(w.upper() in k for k in keys if k)) for w in want)

        targets = [r for r in table if match(r)] if want else ([r for r in table if r.get("auto")] if auto else [])
        for r in targets:
            st = hmiscada.run_state([r], rd)[0]
            if st["on"]:
                skipped.append({"bit": r["bit"], "why": "이미 켜짐"})
                continue
            if st["blocked"]:
                skipped.append({"bit": r["bit"], "why": "끊는 조건이 걸려 있음: " + "; ".join(st["why_off"])})
                continue
            x = hmiscada.best_input(r)
            if not x:
                skipped.append({"bit": r["bit"], "why": "켜는 입력을 못 찾음"})
                continue
            act = dict(x.get("action") or {})
            if not hmiscada.press_target(act, x["dev"], rd):
                skipped.append({"bit": r["bit"], "why": f"{x['dev']}는 이미 켜져 있는데 {r['bit']}이(가) 꺼짐 — 다른 조건(래더)을 볼 것"})
                continue
            try:
                hmiscada.press(plc, act, x["dev"], value=x.get("value") if act.get("mode") == "cmd" else None)
            except Exception as e:  # noqa: BLE001
                skipped.append({"bit": r["bit"], "why": f"누르지 못함: {e}"})
                continue
            w = x.get("widget") or {}
            pressed.append({"bit": r["bit"], "dev": x["dev"], "mode": act.get("mode"),
                            "button": (f"{w.get('panel', '').upper()} '{w.get('label')}' ({w.get('page')})" if w else f"{x['dev']} (단추 없음 — 같은 방식으로 직접)")})
            t0 = time.time()
            while time.time() - t0 < wait and self._rt.running:   # 앞 신호가 들어간 뒤 다음 것(뒤 비트가 앞 비트에 걸리기도 한다)
                if rd(r["bit"]):
                    break
                time.sleep(0.05)
        used_saved = []
        rows = hmiscada.run_state(table, rd)
        core_off = [r for r in rows if r.get("auto") and not r["on"]]
        if saved and (auto or want) and (not targets or core_off):
            widx = hmiscada._widget_index(self._hmi_def())
            for s in saved:
                dev, val = str(s.get("device") or "").upper(), s.get("value", 1)
                c = hmiscada._pick_widget(widx.get(dev, []), int(val) if hmiscada.is_word(dev) else None)
                try:
                    if c:
                        act = dict(c[2].get("action") or {})
                        if act.get("mode") == "toggle" and not hmiscada.press_target(act, dev, rd):
                            continue
                        hmiscada.press(plc, act, dev)
                        used_saved.append(f"{c[0].upper()} '{c[2].get('label')}' ({dev})")
                    else:
                        plc.write(dev, val)
                        if s.get("pulse"):
                            def _off(d=dev, sec=float(s["pulse"])):
                                time.sleep(sec)
                                try:
                                    plc.write(d, 0)
                                except Exception:  # noqa: BLE001
                                    pass
                            threading.Thread(target=_off, daemon=True).start()
                        used_saved.append(f"{dev} = {val}" + (f" ({s['pulse']}초 뒤 0)" if s.get("pulse") else ""))
                except Exception as e:  # noqa: BLE001
                    used_saved.append(f"{dev}: {e}")
            if used_saved:
                time.sleep(min(wait, 1.5))
            rows = hmiscada.run_state(table, rd)
        out = {"ok": True, "running": bool(self._rt.running), "table": rows, "text": hmiscada.run_table_text(rows)}
        if pressed:
            out["pressed"] = pressed
        if skipped:
            out["skipped"] = skipped
        if used_saved:
            out["saved_signals"] = used_saved
        if (auto or want) and not self._rt.running:
            out["note"] = "PLC가 STOP이라 래더가 신호를 받지 않는다 — gxw_run {run: true} 뒤 다시"
        off = [r for r in rows if r.get("auto") and not r["on"]]
        if off:
            out["still_off"] = [{"bit": r["bit"], "name": r.get("name"), "why": r.get("why_off")} for r in off]
        if not table:
            out["note"] = (out.get("note", "") + " " if out.get("note") else "") + "래더에서 HMI·SCADA·버튼으로 켜는 운전 비트를 찾지 못했다(설계로 만든 래더면 시작 버튼 · gxw_start)."
        return out

    # ---------- Factory IO ----------
    def _serial_opener(self, port):
        from gxw_ladder.modbus import open_serial
        st = self._settings.get()
        return lambda: open_serial(port, int(st["mb_baud"]), st["mb_parity"], float(st["mb_stopbits"]))

    def serial_ports(self):
        from gxw_ladder.modbus import list_serial_ports
        return {"ok": True, "ports": list_serial_ports()}

    def fio_connect(self, cfg=None):
        """마스터 쪽 연결: Modbus TCP 클라이언트(Factory IO) 또는 RTU 마스터(직렬 포트의 슬레이브 장치)"""
        if not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        cfg = cfg or {}
        patch = {k: cfg[k] for k in ("fio_host", "fio_port", "fio_unit", "scan_ms", "mb_master", "mb_serial", "mb_baud", "mb_parity", "mb_stopbits") if k in cfg}
        if patch:
            self._settings.update(**patch)
        st = self._settings.get()
        m = self._mapping_for(self._loaded)
        if st["mb_master"] == "rtu":
            from gxw_ladder.modbus import ModbusError, ModbusRtuClient
            port = str(st["mb_serial"]).strip()
            if not port:
                return {"ok": False, "error": "직렬 포트를 고르세요 (예: COM3)"}
            link = FactoryIOLink(m, ModbusRtuClient(unit=int(st["fio_unit"]), opener=self._serial_opener(port), label=port), "rtu_master")
            try:
                link.client.connect()
            except (OSError, ModbusError, ValueError) as e:
                link.close()
                return {"ok": False, "error": f"직렬 포트 {port}를 열지 못했습니다 — 다른 프로그램이 쓰고 있지 않은지, 포트 이름이 맞는지 확인하세요. ({e})"}
        else:
            link = FactoryIOLink(m)
            try:                                   # 먼저 한 번 붙여 보고 결과를 바로 알려 준다
                link.client.connect()
            except OSError as e:
                # 실패해도 링크는 남긴다 — 스캔이 2초마다 다시 붙는다(사용자: Factory IO가 다시 열리는 중에 한 번 실패하고 영영 안 붙어,
                # DRIVERS가 초록인데도 앱은 '연결 안 됨'이었다)
                link.close()
                link.error = f"{type(e).__name__}: {e}"
                with self._rt_lock:
                    self._rt.mapping = m
                    if self._rt.link:
                        self._rt.link.close()
                    self._rt._next_retry = time.monotonic() + 2.0
                    self._rt.link = link
                return {"ok": False, "retrying": True,
                        "error": f"Factory IO({m['factoryio']['host']}:{m['factoryio']['port']})에 아직 붙지 못했습니다 — 2초마다 다시 붙어 봅니다. "
                                 f"Factory IO에서 드라이버가 'Modbus TCP/IP Server'로 CONNECT돼 있는지 확인하세요. ({e})"}
        with self._rt_lock:
            self._rt.mapping = m
            if self._rt.link:
                self._rt.link.close()
            self._rt._next_retry = 0.0
            self._rt.link = link
        return {"ok": True, "settings": self._settings.get()}

    def mb_server_start(self, cfg=None):
        """슬레이브 쪽: PLC를 Modbus TCP 서버 또는 RTU 슬레이브로 — 마스터(SCADA·HMI·다른 PLC·ModbusHD)가 읽고 쓴다"""
        if not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        cfg = cfg or {}
        patch = {k: cfg[k] for k in ("mb_slave", "mb_srv_host", "mb_srv_port", "mb_srv_unit", "mb_serial_slave", "mb_baud", "mb_parity", "mb_stopbits") if k in cfg}
        if patch:
            self._settings.update(**patch)
        st = self._settings.get()
        self.mb_server_stop()
        from gxw_ladder.modbus import ModbusError, ModbusRtuSlave, ModbusServer
        if st["mb_slave"] == "rtu":
            port = str(st["mb_serial_slave"]).strip()
            if not port:
                return {"ok": False, "error": "직렬 포트를 고르세요 (예: COM3)"}
            try:
                stream = self._serial_opener(port)()
                stream.timeout = 0.2
            except (OSError, ModbusError, ValueError) as e:
                return {"ok": False, "error": f"직렬 포트 {port}를 열지 못했습니다 — 다른 프로그램이 쓰고 있지 않은지 확인하세요. ({e})"}
            link = ServerLink(self._rt.mapping, "rtu_slave", f"{port} · {st['mb_baud']}bps · 슬레이브 {st['mb_srv_unit']}")
            slave = ModbusRtuSlave(stream, link.store, int(st["mb_srv_unit"]))
            slave.start()
            link.closer = slave.stop
        else:
            host, port = st["mb_srv_host"], int(st["mb_srv_port"])
            link = ServerLink(self._rt.mapping, "tcp_server", f"{host}:{port}")
            try:
                srv = ModbusServer(host, port, link.store)
            except OSError as e:
                return {"ok": False, "error": f"{host}:{port}에 서버를 열지 못했습니다 — 그 포트를 다른 프로그램(Factory IO 서버 등)이 쓰고 있을 수 있습니다. ({e})"}
            srv.start()
            link.closer = lambda: (srv.shutdown(), srv.server_close())
        with self._rt_lock:
            self._rt.server = link
        return {"ok": True, "settings": self._settings.get(), "mbserver": link.status()}

    def mb_server_stop(self):
        if self._rt and self._rt.server:
            with self._rt_lock:
                link, self._rt.server = self._rt.server, None
            link.close()
        return {"ok": True}

    def fio_disconnect(self):
        if self._rt and self._rt.link:
            with self._rt_lock:
                link, self._rt.link = self._rt.link, None
            link.close()
        return {"ok": True}

    # ---------- 래더 → pymodbus 코드 (gxw_ladder/pycode.py) ----------
    def _pycode(self):
        from gxw_ladder.pycode import generate
        s, L = self._settings.get(), self._loaded
        stem = Path(L.path).stem
        r = generate(L.instructions, L.cpu, self._rt.mapping if self._rt else {}, title=stem, program=self._program_name(),
                     host=s.get("fio_host") or "127.0.0.1", port=int(s.get("fio_port") or 502), unit=int(s.get("fio_unit") or 1),
                     scan_ms=int(s.get("scan_ms") or 20), file=f"{stem}_pymodbus.py")
        r["name"] = f"{stem}_pymodbus.py"
        return r

    def pycode(self):
        """래더 옆 코드 창: 지금 래더와 똑같이 동작하는 pymodbus 파이썬 코드 + 회로·명령 ↔ 줄 대응"""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        try:
            return {"ok": True, **self._pycode()}
        except Exception as e:  # noqa: BLE001 — 코드 창이 앱을 멈추게 하지 않게
            return {"ok": False, "error": f"코드로 옮기지 못했습니다: {type(e).__name__}: {e}"}

    # ---------- 내보내기 ----------
    def export_file(self, fmt, opt=False):
        """fmt: 'csv'(GX Works2 '파일에서 읽기'용) | 'txt'(명령어 목록) | 'ladder'(글자 래더) | 'py'(pymodbus 코드). opt = 최적화 판으로(csv·txt·ladder)"""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        try:
            ins, optinfo = self._export_ins(bool(opt) and fmt != "py")
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"최적화하지 못했습니다 ({type(e).__name__}: {e})"}
        stem = Path(self._loaded.path).stem
        prog, cpu = self._program_name(), self._loaded.cpu
        body, ext = {"csv": (lambda: gxw2_csv_bytes(ins, prog, cpu), "csv"), "txt": (lambda: to_il_text(ins), "txt"),
                     "ladder": (lambda: render_ascii(ins), "ladder.txt"), "py": (lambda: self._pycode()["code"], "py")}[fmt]
        try:
            r = self._window.create_file_dialog(SAVE_DLG, save_filename=f"{stem}_pymodbus.py" if fmt == "py" else f"{stem}.{ext}")
        except Exception as e:
            return {"ok": False, "error": f"저장 창을 열지 못했습니다: {e}"}
        if not r:
            return {"ok": True, "cancel": True}
        out = Path(r[0] if isinstance(r, (list, tuple)) else r)
        data = body()
        if isinstance(data, bytes):
            out.write_bytes(data)
        else:
            out.write_text(data, encoding="utf-8", newline="")
        return {"ok": True, "path": str(out), "opt": optinfo}

    # ---------- 완성 뒤 학생용 구현 방법 설명 (lesson.py) ----------
    def _lesson_file(self):
        return LESSONS / (self._map_file(self._loaded).stem + ".json")

    def lesson_info(self):
        """저장해 둔 설명서(없으면 빈 틀 — I/O 표는 지금 매핑으로)와 만드는 중인지"""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        import lesson
        job = getattr(self, "_lesson", None)
        if job and job.state == "running":
            return {"ok": True, "job": job.view(), "ai_label": self._llm().label}
        doc = None
        try:
            doc = json.loads(self._lesson_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        if not doc or doc.get("path") != self._loaded.path:
            doc = lesson.blank(self)
        for s in doc["sections"]:
            if s["kind"] == "table":
                s["rows"] = lesson.io_rows(self)
        return {"ok": True, "doc": doc, "ai_label": self._llm().label, "stale": doc.get("prompt_version") != prompts.VERSION and bool(doc.get("at"))}

    def lesson_start(self, only=None):
        """설명서 만들기(스레드). only = 그 절만 다시"""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        import lesson
        job = getattr(self, "_lesson", None)
        if job and job.state == "running":
            return {"ok": False, "error": "이미 만드는 중입니다"}
        base = self.lesson_info().get("doc") if only else None
        self._lesson = lesson.Lesson(self, base, str(only) if only else None).start()
        return {"ok": True, "job": self._lesson.view()}

    def lesson_poll(self):
        job = getattr(self, "_lesson", None)
        if not job:
            return {"ok": True, "job": None}
        v = job.view()
        if job.state in ("done", "stopped") and not getattr(job, "saved", False):
            job.saved = True
            try:
                LESSONS.mkdir(parents=True, exist_ok=True)
                self._lesson_file().write_text(json.dumps(job.doc, ensure_ascii=False, indent=1), encoding="utf-8")
            except OSError:
                pass
        return {"ok": True, "job": v}

    def lesson_stop(self):
        job = getattr(self, "_lesson", None)
        if job:
            job.stop.set()
        return {"ok": True}

    # ---------- 발표 브리핑 (briefing.py) ----------
    def _briefing_file(self):
        return DATA / "briefings" / (self._map_file(self._loaded).stem + ".json")

    def briefing_info(self):
        """저장해 둔 발표 브리핑(없으면 빈 틀)과 만드는 중인지"""
        if not self._loaded or not self._rt:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        import briefing
        job = getattr(self, "_briefing", None)
        if job and job.state == "running" and job.doc.get("path") == self._loaded.path:
            return {"ok": True, "job": job.view(), "ai_label": self._llm().label}
        doc, f = None, self._briefing_file()
        for _ in range(10):                                  # 저장하는 순간과 겹치면 잠깐 뒤 다시 — 못 읽었다고 빈 문서로 덮어쓰지 않게
            try:
                with _BRIEF_LOCK:
                    raw = f.read_text(encoding="utf-8")
                doc = json.loads(raw)
                break
            except FileNotFoundError:
                break
            except (OSError, ValueError):
                time.sleep(0.1)
        else:
            return {"ok": False, "error": "브리핑 파일을 읽지 못했습니다 — 잠시 뒤 다시 하세요"}
        if not isinstance(doc, dict) or doc.get("path") != self._loaded.path:
            doc = briefing.blank(self)
        return {"ok": True, "doc": doc, "ai_label": self._llm().label}

    def briefing_start(self, req=None):
        """발표 브리핑 만들기(스레드). req {only(그 부분만), minutes(5·10·15), notes(실제로 겪은 어려움)}"""
        import briefing
        req = req if isinstance(req, dict) else {}
        r = self.briefing_info()
        if not r.get("ok"):
            return r
        if r.get("job"):
            return {"ok": False, "error": "이미 만드는 중입니다"}
        doc = r["doc"]
        doc["minutes"] = req.get("minutes") if req.get("minutes") in briefing.MINUTES else 10
        doc["notes"] = str(req.get("notes") or "")[:3000]
        only = req.get("only") if req.get("only") in dict(briefing.PARTS) else None
        self._briefing = briefing.Briefing(self, doc, only)
        self._briefing.file = self._briefing_file()
        self._briefing.start()
        return {"ok": True, "job": self._briefing.view()}

    def briefing_poll(self):
        job = getattr(self, "_briefing", None)
        if not job:
            return {"ok": True, "job": None}
        v = job.view()
        if job.state in ("done", "stopped") and not getattr(job, "saved", False):
            job.saved = True
            try:
                self._briefing_save(job.doc, job.file)
            except OSError:
                pass
        return {"ok": True, "job": v}

    def briefing_stop(self):
        job = getattr(self, "_briefing", None)
        if job:
            job.stop.set()
        return {"ok": True}

    # ----- 문서에 넣는 그림 (docshots.py)
    def _pics_dir(self):
        return DATA / "briefings" / (self._map_file(self._loaded).stem + "_pics")

    def _doc_figs(self):
        import docshots
        return docshots.load(self.briefing_info().get("doc") or {}, self._pics_dir())

    def briefing_pics(self):
        """문서 그림의 미리보기 {그림 id: data URL} + 자리 이름. 아직 못 고른 사진은 네 방향 모두."""
        import base64
        import io as _io
        import docshots
        from PIL import Image
        r = self.briefing_info()
        doc = r.get("doc") or (r.get("job") or {}).get("doc")
        if not r.get("ok"):
            return r
        out, folder = {}, self._pics_dir()

        def thumb(f, w):
            with _BRIEF_LOCK:
                im = Image.open(_io.BytesIO(f.read_bytes())).convert("RGB")
            im.thumbnail((w, w))
            b = _io.BytesIO()
            im.save(b, "JPEG", quality=82)
            return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
        for it in ((doc.get("parts") or {}).get("shots") or {}).get("items") or []:
            try:
                out[it["id"]] = {"src": thumb(folder / it["file"], 720) if it.get("file") else "", "views": [thumb(folder / f"{it['id']}_{k}.jpg", 260) for k in range(1, int(it.get("views") or 0) + 1)]}
            except OSError:
                out[it["id"]] = {"src": "", "views": []}
        return {"ok": True, "pics": out, "slots": docshots.slots(doc)}

    def _briefing_save(self, doc, f=None):
        """브리핑 파일 저장 — 읽는 쪽(화면 · 백신)이 파일을 쥔 순간에는 Windows가 바꿔치기를 거절한다(WinError 5) → 조금 기다려 다시"""
        f = f or self._briefing_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        t = f.with_name(f"{f.name}.{os.urandom(3).hex()}.tmp")
        t.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        try:
            for k in range(30):
                try:
                    with _BRIEF_LOCK:
                        t.replace(f)
                    return
                except PermissionError:
                    if k == 29:
                        raise
                    time.sleep(0.1)
        finally:
            t.unlink(missing_ok=True)

    def briefing_pic(self, req):
        """그림 고치기 — 빨리 여러 번 눌러도 차례로 하나씩"""
        with _BRIEF_LOCK:
            return self._briefing_pic(req)

    def _briefing_pic(self, req):
        """그림 고치기 — op: remove | edit(caption·slot) | view(n = 다른 방향) | now(지금 Factory IO 화면으로 바꾸기) | add_now(지금 화면 넣기) | add_ladder(step 회로 넣기)"""
        import docshots
        req = req if isinstance(req, dict) else {}
        r = self.briefing_info()
        if not r.get("ok"):
            return r
        if r.get("job"):
            return {"ok": False, "error": "만드는 중입니다 — 끝난 뒤에 고치세요"}
        doc, folder, op = r["doc"], self._pics_dir(), req.get("op")
        sh = doc.setdefault("parts", {}).setdefault("shots", {"items": [], "dropped": []})
        it = next((x for x in sh["items"] if x["id"] == req.get("id")), None)
        slots = docshots.slots(doc)
        try:
            if op in ("add_now", "add_ladder"):
                it = {"id": os.urandom(4).hex(), "slot": req.get("slot") if req.get("slot") in slots else "equipment", "kind": "fio" if op == "add_now" else "ladder", "caption": str(req.get("caption") or "")[:120]}
                if op == "add_ladder":
                    it["step"] = int(req["step"])
                    docshots.make_ladder(self, folder, it)
                    it["slot"] = req.get("slot") if req.get("slot") in slots else "tech"
                    n = (self.rung_notes().get("notes") or {})
                    b = next((b for b in self._project_json()["blocks"] if b.get("grid") and b.get("step") == it["step"]), {})
                    n = n.get(b.get("first")) or {}
                    it["caption"] = it["caption"] or " — ".join(x for x in (n.get("unit"), n.get("func")) if x)[:120]
                else:
                    docshots.save_photo(folder, it, [docshots._shot(self)], 1)
                sh["items"].append(it)
            elif not it:
                return {"ok": False, "error": "그 그림이 없습니다"}
            elif op == "remove":
                sh["items"].remove(it)
            elif op == "edit":
                if req.get("slot") in slots:
                    it["slot"] = req["slot"]
                if "caption" in req:
                    it["caption"] = str(req["caption"] or "").strip()[:120]
            elif op == "view":
                n = max(1, min(int(it.get("views") or 1), int(req.get("n") or 1)))
                docshots.use_view(folder, it, n, it.get("box") or (0, 0, 1, 1)) if n == it.get("best") else docshots.use_view(folder, it, n)
                it.pop("choose", None)
            elif op == "now":
                docshots.save_photo(folder, it, [docshots._shot(self)], 1)
                it.pop("choose", None)
            else:
                return {"ok": False, "error": "모르는 일입니다"}
            self._briefing_save(doc)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"그림을 고치지 못했습니다: {e}"}
        return {"ok": True, "doc": doc, "id": it["id"]}

    def doc_export(self, kind, fmt):
        """보고서 · 발표 자료 · 구현 방법 설명을 고른 형식(Word · PDF · HTML · PowerPoint)으로 — docexport.py"""
        import docexport
        if kind not in docexport.KINDS:
            return {"ok": False, "error": "모르는 문서입니다"}
        r = self.lesson_info() if kind == "lesson" else self.briefing_info()
        if not r.get("ok"):
            return r
        doc = r.get("doc") or (r.get("job") or {}).get("doc")
        if kind != "lesson" and not doc.get("parts"):
            return {"ok": False, "error": "먼저 [브리핑 만들기]를 누르세요"}
        name, tail, _ = docexport.KINDS[kind]
        try:
            f = self._window.create_file_dialog(SAVE_DLG, save_filename=f"{Path(self._loaded.path).stem}_{tail}.{fmt}", file_types=(f"{docexport.FMT.get(fmt, fmt)} (*.{fmt})",))
        except Exception as e:
            return {"ok": False, "error": f"저장 창을 열지 못했습니다: {e}"}
        if not f:
            return {"ok": True, "cancel": True}
        out = Path(f[0] if isinstance(f, (list, tuple)) else f)
        if out.suffix.lower() != f".{fmt}":
            out = out.with_name(f"{out.name}.{fmt}")
        try:
            data = self._doc_bytes(kind, fmt, doc)
        except Exception as e:
            return {"ok": False, "error": f"문서를 만들지 못했습니다: {e}"}
        try:
            out.write_bytes(data)
        except OSError as e:
            return {"ok": False, "error": f"저장하지 못했습니다 — 같은 이름의 문서가 열려 있으면 닫으세요 ({e})"}
        return {"ok": True, "path": str(out), "name": name}

    def _doc_bytes(self, kind, fmt, doc):
        import docexport
        import lesson
        if kind != "report":
            return docexport.make(kind, fmt, doc, figs=self._doc_figs())
        m = self._rt.mapping or {}
        n = {k: len(m.get(k) or {}) for k in ("inputs", "outputs", "input_registers", "holding_registers")}
        facts = [("PLC", f"미쓰비시 MELSEC {self._loaded.cpu or ''} (소프트 PLC로 실행)".replace("  ", " ")), ("가상 공장", "Factory IO"),
                 ("통신", "OPC UA" if m.get("opc_tags") else "Modbus TCP"), ("프로그램 크기", f"{self._project_json()['step_total']:,}스텝"),
                 ("입출력", f"센서 입력 {n['inputs']}점 · 출력 {n['outputs']}점 · 아날로그 입력 {n['input_registers']}점 · 아날로그 출력 {n['holding_registers']}점")]
        return docexport.make(kind, fmt, doc, lesson.io_rows(self), facts, self._doc_figs())

    # ---------- .gxw로 내보내기 (실험) ----------
    def gxw_plan(self):
        """쓰기 전 검사: 아는 코드만으로 쓸 수 있는지, 확인 안 된 점은 무엇인지"""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        from gxw_ladder.gxwwrite import plan
        tmpl = self._loaded.path if self._loaded.path.lower().endswith(".gxw") else self._last_gxw()
        from gxw_ladder.gxwwrite import template_cpu
        r = plan(self._loaded.instructions, template_cpu(tmpl) if tmpl else self._loaded.cpu, tmpl, self._raw_source())
        return {"ok": True, "plan": r, "template": tmpl, "program": self._program_name()}

    def gxw_plan_for(self, template):
        """본 파일을 바꿔 골랐을 때 다시 검사 (그 파일에 있는 명령·피연산자는 그 바이트를 그대로 쓴다)"""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        if not template or not Path(template).exists():
            return self.gxw_plan()
        from gxw_ladder.gxwwrite import plan, template_cpu
        r = plan(self._loaded.instructions, template_cpu(template), template, self._raw_source())
        return {"ok": True, "plan": r, "template": template, "program": self._program_name()}

    def _raw_source(self):
        """지금 연 파일에서 읽은 그대로의 명령(바이트가 붙어 있음)과 그 CPU — .gxw를 쓸 때 그대로 옮길 것"""
        if self._loaded and self._loaded.path.lower().endswith(".gxw") and self._original:
            return (self._original, self._loaded.cpu)
        return None

    def _program_name(self):
        if self._loaded and self._loaded.path.lower().endswith(".gxw"):
            return self._loaded.title.split("/")[-1].strip()
        return "MAIN"

    def _last_gxw(self):
        for r in self._settings.get()["recent"]:
            if r["path"].lower().endswith(".gxw") and Path(r["path"]).exists():
                return r["path"]
        return ""

    def pick_template(self):
        try:
            r = self._window.create_file_dialog(OPEN_DLG, file_types=("GX Works2 프로젝트 (*.gxw)",))
        except Exception as e:
            return {"ok": False, "error": f"파일 창을 열지 못했습니다: {e}"}
        if not r:
            return {"ok": True, "cancel": True}
        return {"ok": True, "template": r[0] if isinstance(r, (list, tuple)) else r}

    def export_gxw(self, template, program="MAIN", out=None, opt=False):
        """본 .gxw(같은 CPU)의 프로그램 코드만 바꾼 새 .gxw를 만든다. 원본·본 파일은 덮어쓰지 않는다."""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        if not template or not Path(template).exists():
            return {"ok": False, "error": "본(템플릿)으로 쓸 .gxw 파일을 고르세요"}
        from gxw_ladder.gxwwrite import GxwWriteError, write_gxw
        if out is None:
            stem = Path(self._loaded.path).stem
            if not stem.isascii():                      # GX Works2가 한글 이름의 파일을 못 연 일이 있었다(사용자: 영문으로 바꾸니 열림) → 본 파일 이름으로
                stem = Path(template).stem if Path(template).stem.isascii() else "project"
            try:
                r = self._window.create_file_dialog(SAVE_DLG, save_filename=f"{stem}_export.gxw",
                                                    file_types=("GX Works2 프로젝트 (*.gxw)",))
            except Exception as e:
                return {"ok": False, "error": f"저장 창을 열지 못했습니다: {e}"}
            if not r:
                return {"ok": True, "cancel": True}
            out = r[0] if isinstance(r, (list, tuple)) else r
        if not str(out).lower().endswith(".gxw"):
            out = str(out) + ".gxw"
        try:
            ins, optinfo = self._export_ins(bool(opt), template)
            res = write_gxw(template, out, ins, program or "MAIN", self._raw_source())
            if optinfo:
                res["opt"] = optinfo
        except GxwWriteError as e:
            return {"ok": False, "error": str(e)}
        except Exception as e:
            return {"ok": False, "error": f"쓰지 못했습니다 ({type(e).__name__}: {e})"}
        if not Path(str(out)).stem.isascii():
            res["notes"] = list(res.get("notes", [])) + ["파일 이름에 한글이 있습니다 — GX Works2에서 안 열리면 영문 이름으로 바꿔 보세요"]
        try:                                                # 저장한 .gxw를 나중에 열어도 I/O 매핑·장면 연결(배치도·설계·QA)이 이어지게: 이 프로젝트의 매핑을 그 파일 몫으로도 둔다
            src = self._map_file(self._loaded)
            l2 = gxw_ladder.load_any(os.path.abspath(str(out)), program or None)
            dst = self._map_file(l2)
            if src.exists() and src != dst:
                dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
                res["linked"] = True
        except Exception:  # noqa: BLE001 — 못 붙여도 저장은 됐다(열 때 같은 래더면 _adopt_mapping이 잇는다)
            pass
        return {"ok": True, **res}

    def training_csv(self):
        """명령 코드 학습용 CSV 저장 (GX Works2에서 읽어 .gxw로 저장 → 앱에서 [CSV로 코드 배우기])"""
        from gxw_ladder.training import training_program
        ins = parse_il_text(training_program())
        try:
            r = self._window.create_file_dialog(SAVE_DLG, save_filename="opcode_training.csv")
        except Exception as e:
            return {"ok": False, "error": f"저장 창을 열지 못했습니다: {e}"}
        if not r:
            return {"ok": True, "cancel": True}
        out = Path(r[0] if isinstance(r, (list, tuple)) else r)
        cpu = self._loaded.cpu if self._loaded and self._loaded.cpu else "Q03UDV"
        out.write_bytes(gxw2_csv_bytes(ins, "MAIN", cpu))
        return {"ok": True, "path": str(out), "steps": len(ins)}

    def rung_text(self, first):
        """질문 창에 보낼 회로(렁) 하나의 명령어 목록"""
        if not self._loaded:
            return {"ok": False, "error": "먼저 프로젝트를 여세요"}
        ins = self._loaded.instructions
        rungs = build_ladder(ins)
        spans = [(r.first, (rungs[k + 1].first if k + 1 < len(rungs) else len(ins))) for k, r in enumerate(rungs)]
        for a, b in spans:
            if a == int(first):
                names = (self._rt.mapping.get("names") or {}) if self._rt else {}
                lines = [f"{n:4d}  {ins[n]}" for n in range(a, b)]
                used = sorted({o.text for n in range(a, b) for o in ins[n].operands if o.text in names})
                if used:
                    lines.append("")
                    lines += [f"{d} = {names[d]}" for d in used]
                return {"ok": True, "text": "\n".join(lines)}
        return {"ok": False, "error": "그 회로를 찾지 못했습니다"}

    # ---------- 업데이트 (GitHub) ----------
    def update_check(self, force=False):
        """새 버전 확인. force가 아니면 5분 안에 다시 묻지 않는다(창으로 돌아올 때마다 부르므로)"""
        info = self._upd_info
        if not force and info and time.time() - info.get("checked", 0) < 300:
            return {"ok": True, "info": info, "ready": self._upd_ready}
        info = self._upd.check()
        self._upd_info = info
        return {"ok": True, "info": info, "ready": self._upd_ready}

    def update_state(self):
        return {"ok": True, "info": self._upd_info, "ready": self._upd_ready, "busy": self._upd.busy,
                "mode": "git" if self._upd.is_git() else "zip", "current": self._upd.current()[:7]}

    def update_apply(self):
        """받아서 앱 폴더에 넣는다(뒤에서). 진행은 onUpdateProgress, 끝나면 onUpdateDone"""
        if self._upd.busy:
            return {"ok": False, "error": "이미 업데이트하는 중입니다"}

        def run():
            try:
                res = self._upd.apply(lambda m: self._js("onUpdateProgress", m))
                if not res.get("nothing"):
                    self._upd_ready = res
                self._upd_info = None
                self._js("onUpdateDone", res)
            except updater.UpdateError as e:
                self._js("onUpdateDone", {"ok": False, "error": str(e)})
            except Exception as e:  # 예상 못 한 오류도 화면이 기다리지 않게
                self._js("onUpdateDone", {"ok": False, "error": f"업데이트 오류: {type(e).__name__}: {e}"})

        threading.Thread(target=run, daemon=True).start()
        return {"ok": True}

    def update_restart(self):
        """새 판으로 다시 시작 (run.bat이 있으면 의존성도 맞춘다)"""
        deps = bool((self._upd_ready or {}).get("deps", True))
        try:
            self._upd.relaunch(deps)
        except OSError as e:
            return {"ok": False, "error": f"다시 시작하지 못했습니다 — 앱을 닫고 직접 켜 주세요 ({e})"}
        threading.Timer(0.5, lambda: self._window and self._window.destroy()).start()
        return {"ok": True}

    def _update_loop(self):
        """켤 때(잠깐 뒤)와 정해진 간격마다 확인 — 새 버전이면 화면에 알림"""
        time.sleep(6)
        while True:
            s = self._settings.get()
            if s.get("update_auto", True) and keystore.get("github_token")[0] and not self._upd.busy:
                try:
                    r = self.update_check(force=True)
                    self._js("onUpdateInfo", r)
                except Exception:
                    pass
            time.sleep(max(int(s.get("update_interval_min", 30)), 5) * 60)

    def set_title(self, text):
        """창 제목 (GX Works2처럼 파일 경로·프로그램)"""
        try:
            if self._window:
                self._window.set_title(str(text)[:300])
        except Exception:
            pass
        return {"ok": True}

    def shutdown(self):
        self._work_auto()                            # 끄기 전에 하던 작업을 세이브 파일로
        try:                                         # 끄기 직전: Factory IO를 일시정지로 멈춰 두고(그동안 부품이 센서를 지나가 버리지 않게) PLC 메모리를 저장 — 다시 켜면 되살리고 일시정지를 푼다
            self._safe_shutdown()
        except Exception:  # noqa: BLE001
            pass
        self._closing = True                         # 끊긴 AI 일(ai_pending.json)은 지우지 않는다 — 다음에 켤 때 이어서 할지 묻는다
        if getattr(self, "_agent", None):
            self._agent.halt()
        try:
            if getattr(self, "_team", None) is not None:
                self._team_pending_save_now()
                self._team.stop()                    # 팀의 AI 프로세스가 앱 없이 남지 않게
        except Exception:  # noqa: BLE001
            pass
        if self._trial:
            self._trial.stop.set()
        if self._stream:
            self._stream.stop()
        if getattr(self, "_embed", None):            # 붙여 둔 Factory IO 창을 원래 모양으로
            try:
                self._embed.stop()
            except Exception:  # noqa: BLE001
                pass
            self._embed = None
        if self._refresh:
            self._refresh.stop.set()
        self._rec.stop()
        self._mcp.stop()
        self.opc_stop()
        self.mb_server_stop()
        if self._rt:
            self._rt.stop()


def _detach_console():
    """Windows: 붙어 있는 콘솔 창을 떼어 낸다.
    uv 가상환경의 pythonw.exe(실행 중계 파일)가 콘솔 프로그램처럼 떠서 검은 창이 남는 일이 있었다(사용자 스크린샷 — 창 제목이
    '.venv\\Scripts\\pythonw.exe'). 어떻게 켜든 앱이 스스로 콘솔을 놓으면 그 창은 닫힌다. 출력·오류는 data/app.log로."""
    if sys.platform != "win32":
        return
    import ctypes
    k32 = ctypes.windll.kernel32
    if not k32.GetConsoleWindow():
        return
    try:
        DATA.mkdir(exist_ok=True)
        log = open(DATA / "app.log", "a", encoding="utf-8", buffering=1)
        log.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} 시작 ---\n")
        sys.stdout = sys.stderr = log
    except OSError:
        sys.stdout = sys.stderr = open(os.devnull, "w")
    k32.FreeConsole()


def _single_instance():
    """앱은 하나만 돈다 — 먼저 켜져 있던 것이 남아 있으면(창을 닫았는데 프로세스가 안 끝났거나, 닫지 않고 또 켰거나) 그것을 끝내고 시작한다.
    (2026-11-24, 사용자: "카메라 미친듯이 움직이고 … 컨베이어 멈췄다가 갔다가" — 앱 둘이 같은 Factory IO에 붙어 PLC 둘이 출력을 쓰고 카메라를 서로 바꿨다.)
    data/app.pid에 적힌 번호가 살아 있고 python(w)이면 끝낸다(taskkill /T). 못 끝내도 앱은 켠다."""
    import subprocess
    f = DATA / "app.pid"
    try:
        old = int(f.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        old = 0
    if old and old != os.getpid() and os.name == "nt":
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            out = subprocess.run(["tasklist", "/FI", f"PID eq {old}", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=8, creationflags=flags).stdout.lower()
            if "python" in out:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(old)], capture_output=True, timeout=8, creationflags=flags)
                time.sleep(0.8)                               # Factory IO와의 연결·조작 창구 포트가 풀릴 때까지
        except Exception:  # noqa: BLE001
            pass
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        f.write_text(str(os.getpid()), encoding="ascii")
    except OSError:
        pass


def main():
    _detach_console()
    require_webview2(APP_NAME)
    _single_instance()
    api = Api()
    win = webview.create_window(APP_NAME, str(BASE / "web" / "index.html"), js_api=api,
                                width=1280, height=860, min_size=(900, 600), text_select=True)
    api._window = win
    win.events.closed += api.shutdown
    try:                                                      # 지난번에 Factory IO 창을 붙여 둔 채 앱이 꺼졌으면 원래 모양으로 되돌린다
        import fioembed
        fioembed.recover(DATA / "fio_embed.json")
    except Exception:  # noqa: BLE001
        pass
    threading.Thread(target=api._update_loop, daemon=True).start()
    threading.Thread(target=api._auto_reset_loop, daemon=True).start()     # 막힌 공장을 앱이 스스로 확인되는 리셋(설정 auto_reset)
    api._mcp_apply()
    s = api._settings.get()
    if s["reopen_last"] and s["recent"]:
        last = s["recent"][0]["path"]
        if Path(last).exists() and not last.lower().endswith(".factoryio"):
            api.open_project(last)
    # 화면의 localStorage(칸 나눔 비율 · 창 자리 · 펼친 칸 · QA 차례 …)가 앱을 다시 켜도 남게 — pywebview는 기본이 private_mode=True라
    # "세션 사이에 아무것도 저장하지 않는다"(설명서). 사용자: "앱 껐다 키니까 화면 분할 배율 정해 놓은 게 계속 초기화된다"
    store = DATA / "webview"
    store.mkdir(parents=True, exist_ok=True)
    # 그 대신 HTTP 캐시도 남아 **고친 화면 파일(js·css·html) 대신 예전 것을 띄웠다**(사용자: 없앤 [전문가 모드 끄기] 단추가 다시 켠 뒤에도 보임) →
    # 화면 파일은 캐시하지 않고(WebView2 실행 인자), 켤 때 남은 캐시 폴더도 지운다. localStorage(Local Storage 폴더)는 그대로.
    flags = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "")
    if "--disable-http-cache" not in flags:
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (flags + " --disable-http-cache").strip()
    for sub in ("Cache", "Code Cache"):
        shutil.rmtree(store / "EBWebView" / "Default" / sub, ignore_errors=True)
    webview.start(private_mode=False, storage_path=str(store))
    try:                                                      # 창이 닫혔다 — 남은 스레드(스캔·영상·조작 창구)가 프로세스를 붙잡아 Factory IO에 계속 붙어 있지 않게 확실히 끝낸다
        api.shutdown()
    except Exception:  # noqa: BLE001
        pass
    try:
        (DATA / "app.pid").unlink()
    except OSError:
        pass
    os._exit(0)


if __name__ == "__main__":
    main()
