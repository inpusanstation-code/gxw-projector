"""AI 팀 모드 — 지휘 1명 + 작업 팀원 여럿이 한 공장을 나눠 맡는다(앱 안의 여러 AI 세션).

사용자: "앱에서도 유저가 AI연결해서 쓸때 지금처럼 여러개의 세션을 여러개로 연결해서 쓸수 있게 만들어줘. 지휘감독 보고 하는 세션이랑, 밑에서 작업하고 속한 세션에 보고하는 세션으로 나눠서".
Claude Code 세션 여럿(공장 조작·고장 우회 / 창고 / 조립·QC)으로 나눠 일했을 때 겪은 일이 그대로 규칙이 됐다:
 ① 여러 세션이 같은 공장을 동시에 리셋·강제해 서로의 시험을 깨뜨렸다 → **공장 조작은 '조작 권한' 팀원 한 명만**(다른 팀원이 부르면 거절 + 그 팀원에게 부탁하라고 안내),
    공장 전체에 영향을 주는 조작(처음부터 다시 · 리셋 · 강제 · 새로 고침 · 장면 고치기)은 하기 전에 다른 팀원들에게 자동으로 알린다.
 ② 줄을 통째로 예전 판으로 되돌려 다른 세션의 고침이 지워졌다 → 설계 넣기는 **한 번에 하나(잠금)**, 줄을 통째로 set하면 거절(whole_line=true로만),
    넣은 뒤 `tools/must_keep.py`(꼭 남아야 할 고침 점검표)를 넣기 전·뒤로 견주어 **새로 빠진 것**이 있으면 그 팀원과 지휘에게 알림.
- 말하기: 앱 안의 메시지 함(`Team.msgs`). MCP 도구 gxw_team_send · gxw_team_inbox · gxw_team_report · gxw_team_status.
  누가 부르는지는 MCP 주소의 `?member=이름`(구독 Claude Code) 또는 apiagent가 직접 넘긴다.
  **도는 중인 팀원에게 온 메시지는 그 팀원이 다음에 부르는 도구의 답 끝에 붙는다**(사용자 피드백과 같은 길) — 쉬고 있으면 그 메시지를 할 일로 새로 돌린다.
- 끝 보고: 작업 팀원이 끝나면 그 마지막 답이 지휘 함으로(→ 지휘가 쉬고 있으면 '보고가 왔다'로 다시 돌린다), 지휘가 끝나면 그 답이 사용자에게.
- 팀이 한 요청에 돌릴 수 있는 횟수(`budget`)를 넘으면 더 깨우지 않고 사용자에게 알린다(서로 끝없이 주고받지 않게).
"""
from __future__ import annotations

import importlib.util
import json
import re
import threading
import time
from pathlib import Path

USER = "사용자"
LEAD, WORKER = "lead", "worker"
MAX_MSGS = 800

DEFAULT_MEMBERS = [
    {"name": "지휘", "role": LEAD, "control": False,
     "scope": "사용자의 말을 받아 일을 나누고, 팀원들의 보고를 모아 사용자에게 보고한다. 직접 고치지 않는다."},
    {"name": "조작", "role": WORKER, "control": True,
     "scope": "고장 우회 · 원료 투입 · 공장 조작(처음부터 다시 돌리기 · 강제 · Factory IO 새로 고침 · 장면 고치기)"},
    {"name": "창고", "role": WORKER, "control": False, "scope": "창고 — 스태커 크레인 · RFID 분류 · 입고·출하 길"},
    {"name": "조립·QC", "role": WORKER, "control": False, "scope": "조립 스테이션 · QC(비전·푸셔) · 팔레트 싣기"},
]

# ---- 도구 나누기 -------------------------------------------------------------------
# 공장을 움직이는(다른 팀원의 시험을 깨뜨릴 수 있는) 조작 — 조작 권한 팀원만
CONTROL_TOOLS = {"gxw_start", "gxw_run", "gxw_reset", "gxw_force", "gxw_write_device", "gxw_fio_refresh", "gxw_try", "gxw_pulse",
                 "gxw_selfcheck", "gxw_repeat", "gxw_transfer_test", "gxw_fio_speed", "gxw_connect", "gxw_disconnect",
                 "gxw_open_project", "gxw_new_project", "gxw_camera_mouse"}
# 공장 전체에 영향 — 하기 전에 다른 팀원들에게 알린다
BROADCAST_TOOLS = {"gxw_start", "gxw_run", "gxw_reset", "gxw_force", "gxw_write_device", "gxw_fio_refresh", "gxw_repeat",
                   "gxw_transfer_test", "gxw_failover", "gxw_disconnect", "gxw_open_project", "gxw_new_project"}
BROADCAST_WHAT = {"gxw_start": "공장을 처음부터 다시 돌립니다(리셋 → RUN → 시작)", "gxw_reset": "모든 장치를 0으로 돌립니다(리셋)",
                  "gxw_run": "PLC를 RUN/STOP 합니다", "gxw_force": "장치를 강제합니다", "gxw_write_device": "장치 값을 씁니다",
                  "gxw_fio_refresh": "Factory IO를 닫고 다시 엽니다(새로 고침)", "gxw_repeat": "공장을 여러 번 처음부터 돌려 봅니다",
                  "gxw_transfer_test": "넘겨주기 시험으로 공장을 돌립니다", "gxw_failover": "고장 대체 공정을 바꿉니다",
                  "gxw_disconnect": "연결을 끊습니다", "gxw_open_project": "다른 프로젝트를 엽니다", "gxw_new_project": "새 프로젝트를 엽니다"}
# 설계·래더를 바꾸는 도구 — 한 번에 하나(잠금). 늘 바꾸는 것 / 인자에 따라 바꾸는 것
DESIGN_ALWAYS = {"gxw_design_apply", "gxw_apply_program", "gxw_revert_program", "gxw_split_line", "gxw_flow_rebuild", "gxw_ladder_opt"}
DESIGN_IF = {"gxw_proven", "gxw_routine", "gxw_sort", "gxw_sort_rules", "gxw_triggers", "gxw_units", "gxw_unit_setup", "gxw_crane",
             "gxw_block_sensors", "gxw_shared", "gxw_route", "gxw_station", "gxw_continuity", "gxw_stacker", "gxw_template",
             "gxw_pace", "gxw_takt", "gxw_failover"}
APPLY_KEYS = ("apply", "opts", "cfg", "changes", "simple", "path", "auto", "set", "fix", "restore", "build", "ops", "rules", "remove")
READ_ONLY_ACTIONS = ("survey", "dry", "list", "show", "get", "info")


def needs_control(name: str, args: dict | None) -> bool:
    a = args or {}
    if name in CONTROL_TOOLS:
        return True
    if name == "gxw_scene_settings":                               # 읽기만이면 누구나, 바꾸면 조작
        return bool(a.get("changes"))
    if name.startswith("gxw_scene_") or name == "gxw_align_entry":  # 장면 파일 고치기 → 다시 열어야 한다
        return True
    if name in ("gxw_align", "gxw_fit_part"):
        return bool(a.get("apply"))
    if name == "gxw_watch" and a.get("stop_plc"):
        return True
    if name == "gxw_app_view" and str(a.get("open") or "") == "reload":      # 앱 화면 다시 읽기 = 앱 다시 시작과 같다
        return True
    if name == "gxw_failover" and str(a.get("action") or "survey") not in READ_ONLY_ACTIONS:
        return True
    return False


def is_design_write(name: str, args: dict | None) -> bool:
    a = args or {}
    if name in DESIGN_ALWAYS:
        return True
    if name in DESIGN_IF:
        if name == "gxw_failover":
            return str(a.get("action") or "survey") not in READ_ONLY_ACTIONS
        return any(a.get(k) for k in APPLY_KEYS)
    return False


WHOLE = re.compile(r"^(lines|steps|rules|always_on|lines\.\d+|lines\.\d+\.steps|steps\.\d+)?$")


def whole_line_sets(args: dict | None) -> list[str]:
    """gxw_design_apply의 ops 가운데 줄·단계 목록을 **통째로** set하는 것(바꿀 자리만이 아닌 것)"""
    out = []
    for op in (args or {}).get("ops") or []:
        if isinstance(op, dict) and str(op.get("op") or "") == "set" and WHOLE.match(str(op.get("path") or "").strip()):
            out.append(str(op.get("path") or "(설계 전체)"))
    return out


# ---- 꼭 남아야 할 고침 점검표(tools/must_keep.py) ---------------------------------------
_KEEP = {"mtime": None, "mod": None}


def keep_check(base: Path, spec: dict | None) -> list | None:
    """[(ok, 설명)] — 점검표가 없거나 읽지 못하면 None"""
    f = Path(base) / "tools" / "must_keep.py"
    try:
        mt = f.stat().st_mtime
    except OSError:
        return None
    try:
        if _KEEP["mtime"] != mt:
            sp = importlib.util.spec_from_file_location("gxw_must_keep", f)
            mod = importlib.util.module_from_spec(sp)
            sp.loader.exec_module(mod)
            _KEEP.update(mtime=mt, mod=mod)
        return list(_KEEP["mod"].check(spec or {}))
    except Exception:  # noqa: BLE001 — 점검표가 깨져도 설계 넣기는 막지 않는다
        return None


def keep_lost(before: list | None, after: list | None) -> list[str]:
    """넣기 전에는 있었는데 넣은 뒤에 빠진 것 — 원래 없던 것(다른 장면)은 알리지 않는다"""
    if not before or not after:
        return []
    was = {what for ok, what in before if ok}
    return [what for ok, what in after if not ok and what in was]


# ---- 팀원 설정 ---------------------------------------------------------------------
def clean_members(members) -> list[dict]:
    out, seen = [], set()
    for m in members if isinstance(members, list) else []:
        if not isinstance(m, dict):
            continue
        name = re.sub(r"\s+", " ", str(m.get("name") or "")).strip()[:20]
        if not name or name in seen or name == USER:
            continue
        seen.add(name)
        out.append({"name": name, "role": LEAD if m.get("role") == LEAD else WORKER,
                    "scope": str(m.get("scope") or "").strip()[:600], "control": bool(m.get("control"))})
    if not out:
        return json.loads(json.dumps(DEFAULT_MEMBERS))
    leads = [m for m in out if m["role"] == LEAD]
    if not leads:
        out[0]["role"] = LEAD
    for m in [m for m in out if m["role"] == LEAD][1:]:            # 지휘는 하나
        m["role"] = WORKER
    for m in out:
        if m["role"] == LEAD:
            m["control"] = False                                  # 지휘는 직접 공장을 만지지 않는다
    ctl = [m for m in out if m["control"]]
    for m in ctl[1:]:                                             # 조작 권한은 한 명
        m["control"] = False
    return out


def check_members(members: list[dict]) -> str:
    """팀을 돌릴 수 없는 이유(없으면 '')"""
    if not any(m["role"] == WORKER for m in members):
        return "작업 팀원이 한 명도 없습니다 — 지휘 말고 팀원을 한 명 이상 두세요"
    return ""


# ---- 지침(역할마다 AI의 지침 끝에 붙는다) --------------------------------------------------
def role_text(m: dict, members: list[dict]) -> str:
    ctl = next((x["name"] for x in members if x["control"]), "")
    team = "\n".join(f"- {x['name']} ({'지휘' if x['role'] == LEAD else '작업'}{' · 공장 조작 권한' if x['control'] else ''}): {x['scope'] or '(범위 안 적음)'}"
                     for x in members)
    head = f"\n\n[AI 팀 모드] 이 앱에서는 AI 여러 명이 한 공장을 나눠 맡는다. 팀:\n{team}\n" \
           "팀원끼리는 gxw_team_send {to, text}로 말하고, 받은 말은 gxw_team_inbox로 본다. 다른 팀원이 보낸 말은 도구 답 끝에 [팀 메시지]로도 붙어 온다 — 읽고 반영할 것.\n" \
           "모든 말·보고는 한국어로 짧게, 결과는 숫자로(끝까지 간 수 · 서 있는 줄 수 · 바꾼 자리 수).\n"
    if m["role"] == LEAD:
        return head + (
            "[너는 지휘다]\n"
            "1) 사용자의 말을 읽고 일을 나눈다 — gxw_team_send {to: 팀원 이름, text: 할 일(무엇을 · 어디까지 · 끝나면 무엇을 숫자로 보고할지)}. 같은 범위를 두 팀원에게 동시에 맡기지 않는다.\n"
            "2) 직접 고치지 않는다: 설계 넣기·공장 조작 도구는 거절된다. 보기 도구(gxw_flow_state · gxw_design_get · gxw_screenshot …)로 확인만 한다.\n"
            "3) 일을 맡겼으면 기다리지 말고 끝낸다 — 팀원의 보고가 오면 앱이 너를 다시 부른다(받은 보고가 할 일로 온다).\n"
            "4) 보고를 받으면: 더 맡길 것이 있으면 맡기고, 다 됐으면 사용자에게 할 보고를 쓴다. **네 마지막 답이 그대로 사용자에게 간다** — "
            "누가 무엇을 했고 결과가 숫자로 어떤지 · 남은 것.\n"
            f"5) 공장을 처음부터 다시 돌리는 일·강제·Factory IO 새로 고침은 '{ctl or '조작 권한 팀원'}'만 한다. 시험 순서가 겹치지 않게 정해 준다.\n"
            "6) 물어본 것이면 팀원에게 맡기지 않고 아는 만큼 바로 답해도 된다.")
    if m["control"]:
        perm = ("너는 **공장 조작 권한**이 있다 — 처음부터 다시 돌리기(gxw_start)·강제·장치 쓰기·Factory IO 새로 고침·장면 고치기는 팀에서 너만 한다. "
                "하기 전에 앱이 다른 팀원들에게 자동으로 알린다. 다른 팀원이 부탁하면 들어주고 결과를 그 팀원에게 gxw_team_send로 알려 준다.")
    else:
        perm = (f"너는 공장 조작 권한이 없다 — gxw_start · gxw_force · gxw_write_device · gxw_fio_refresh · 장면 고치기는 거절된다. "
                f"필요하면 gxw_team_send로 '{ctl or '지휘'}'에게 부탁하고(무엇을 왜), gxw_team_inbox {{wait: 초}}로 답을 기다린다. 지켜보기(gxw_watch)·화면 보기는 해도 된다.")
    return head + (
        f"[너는 작업 팀원 '{m['name']}'이다] 맡은 범위만 한다: {m['scope'] or '(지휘가 정해 준 것)'}\n"
        "1) 범위 밖의 줄·설비는 바꾸지 않는다 — 필요하면 그 범위의 팀원에게 gxw_team_send로 부탁한다.\n"
        "2) 설계는 **바꿀 자리만** 넣는다(ops의 path를 단계·조건 하나까지 — 예: lines.12.steps.3.until). 줄을 통째로 set하지 않는다 — "
        "다른 팀원의 고침이 지워진다(앱이 거절한다). 설계 넣기는 앱이 한 번에 한 팀원만 하게 잠근다.\n"
        f"3) {perm}\n"
        "4) 끝나면 **마지막 답이 자동으로 지휘에게 보고된다**: 한 일 · 숫자로 결과 · 남은 것. 막히거나 다른 팀원의 도움이 필요하면 바로 gxw_team_report로 지휘에게 알린다.\n"
        "5) [팀 메시지]로 '공장을 처음부터 다시 돌린다' 같은 알림이 오면, 지켜보던 것은 그 뒤에 다시 본다(앞의 관찰은 깨졌다).")


# ---- 팀 ---------------------------------------------------------------------------
class Team:
    """make_agent(team, member, task, role_text) → .start() · .halt() · .state · .summary · .error · .log · .t0 · .calls · .model"""

    def __init__(self, api, members, make_agent, budget: int = 30, auto: bool = True, base: Path | None = None):
        self.api, self.make = api, make_agent
        self.members = clean_members(members)
        self.base = Path(base) if base else Path(__file__).resolve().parent
        self.msgs: list[dict] = []
        self.agents: dict[str, object] = {}
        self._handled: set[int] = set()
        self.runs, self.budget, self.on = 0, int(budget), True
        self._lock = threading.RLock()
        self._cv = threading.Condition(self._lock)
        self.design_lock = threading.Lock()
        self.design_by = ""
        self.lock_wait = 90.0                                     # 설계 잠금을 기다리는 초
        self._notice_at: dict[tuple, float] = {}
        self._over_told = False
        self.t0 = time.time()
        self.auto, self._thread = auto, None
        self.ensure_loop()

    def ensure_loop(self):
        if self.auto and not (self._thread and self._thread.is_alive()):
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()

    # ---- 누구
    def member(self, name) -> dict | None:
        n = str(name or "").strip()
        return next((m for m in self.members if m["name"] == n), None) or next((m for m in self.members if m["name"].lower() == n.lower()), None)

    @property
    def lead(self) -> str:
        return next(m["name"] for m in self.members if m["role"] == LEAD)

    @property
    def controller(self) -> str:
        return next((m["name"] for m in self.members if m["control"]), "")

    def running(self, name) -> bool:
        a = self.agents.get(name)
        return bool(a) and getattr(a, "state", "") in ("starting", "running")

    def any_running(self) -> bool:
        return any(self.running(m["name"]) for m in self.members)

    # ---- 메시지
    def post(self, frm: str, to: str, text: str, kind: str = "msg") -> dict:
        """kind: user(사용자 → 팀원, 깨움) · msg(팀원끼리, 깨움) · report(보고, 깨움) · notice(알림, 깨우지 않음 — 도는 중이면 도구 답에 붙음)"""
        with self._cv:
            m = {"id": (self.msgs[-1]["id"] + 1) if self.msgs else 1, "at": time.time(), "frm": frm, "to": to,
                 "text": str(text or "").strip()[:4000], "kind": kind, "read": to == USER}
            self.msgs.append(m)
            del self.msgs[:-MAX_MSGS]
            self._cv.notify_all()
            return m

    def take(self, name: str) -> list[dict]:
        with self._lock:
            new = [m for m in self.msgs if m["to"] == name and not m["read"]]
            for m in new:
                m["read"] = True
            return new

    @staticmethod
    def fmt(msgs: list[dict]) -> str:
        tag = {"user": "사용자의 말", "report": "보고", "notice": "알림", "msg": "메시지"}
        return "\n".join(f"- #{m['id']} [{m['frm']} → {m['to']} · {tag.get(m['kind'], m['kind'])}] {m['text']}" for m in msgs)

    def note_text(self, name: str) -> str:
        """도는 중인 팀원에게 온 새 메시지 → 그 팀원의 다음 도구 답 끝에 붙일 글"""
        new = self.take(name)
        if not new:
            return ""
        return "\n\n[팀 메시지 — 도구의 결과가 아니라 다른 팀원·사용자가 지금 보낸 말이다. 읽고 반영할 것]\n" + self.fmt(new)

    def wait_new(self, name: str, sec: float) -> list[dict]:
        end = time.time() + max(0.0, min(float(sec or 0), 180.0))
        with self._cv:
            while True:
                new = [m for m in self.msgs if m["to"] == name and not m["read"]]
                left = end - time.time()
                if new or left <= 0 or not self.on:
                    break
                self._cv.wait(min(left, 1.0))
        return self.take(name)

    def notify_others(self, frm: str, text: str, key: str, every: float = 20.0):
        now = time.time()
        for m in self.members:
            if m["name"] == frm or not (self.running(m["name"]) or m["role"] == LEAD):
                continue
            k = (frm, m["name"], key)
            if now - self._notice_at.get(k, 0) < every:
                continue
            self._notice_at[k] = now
            self.post(frm, m["name"], text, "notice")

    # ---- 돌리기
    def _loop(self):
        while True:
            time.sleep(0.5)
            try:
                self.tick()
            except Exception:  # noqa: BLE001 — 한 번 실패해도 다음 틱에
                pass
            if not self.on and not self.any_running():
                return

    def tick(self):
        with self._lock:
            for m in self.members:
                name = m["name"]
                a = self.agents.get(name)
                if a is not None and not self.running(name) and id(a) not in self._handled:
                    self._handled.add(id(a))
                    self._finished(m, a)
            for m in self.members:
                name = m["name"]
                if self.running(name) or not self.on:
                    continue
                pend = [x for x in self.msgs if x["to"] == name and not x["read"] and x["kind"] != "notice"]
                if not pend:
                    continue
                if self.runs >= self.budget:
                    if not self._over_told:
                        self._over_told = True
                        self.post("앱", USER, f"팀이 이번 일에 AI를 {self.runs}번 돌렸습니다 — 서로 끝없이 주고받지 않게 여기서 더 깨우지 않습니다. "
                                              "이어서 하려면 지휘에게 다시 말하세요.", "notice")
                    continue
                self._start(m, self.take(name))

    def _start(self, m: dict, msgs: list[dict]):
        notices = [x for x in self.msgs if x["to"] == m["name"] and x["kind"] == "notice" and not x["read"]]
        for x in notices:
            x["read"] = True
        hist = [x for x in self.msgs[-14:] if x not in msgs and x["kind"] != "notice"][-8:]
        task = (f"[AI 팀] 너는 '{m['name']}'이다. 받은 말:\n{self.fmt(msgs)}\n"
                + (f"\n[그 사이 온 알림]\n{self.fmt(notices)}\n" if notices else "")
                + (f"\n[팀에서 앞서 오간 말 — 이어지는 일일 수 있다]\n{self.fmt(hist)}\n" if hist else "")
                + "\n하는 말과 마지막 보고는 한국어로. 먼저 gxw_flow_state로 지금 상태를 읽을 것.")
        a = self.make(self, m, task, role_text(m, self.members))
        self.agents[m["name"]] = a
        self.runs += 1
        a.start()

    def _finished(self, m: dict, a):
        st = getattr(a, "state", "")
        text = (getattr(a, "summary", "") or "").strip() or (getattr(a, "error", "") or "").strip() or "(보고 글 없음)"
        if st == "stopped" and not self.on:
            return                                               # 사용자가 팀을 멈췄다 — 보고를 돌리지 않는다
        if st in ("failed", "stopped"):
            text = f"({'실패' if st == 'failed' else '멈춤'}) {text}"
        if m["role"] == LEAD:
            self.post(m["name"], USER, text, "report")
        else:
            self.post(m["name"], self.lead, text, "report")

    def user_says(self, text: str, to: str = "") -> dict:
        """사용자의 말 — 기본은 지휘에게. 새 요청이면 깨우는 횟수를 다시 센다."""
        target = self.member(to)["name"] if self.member(to) else self.lead
        with self._lock:
            self.on = True
            if not self.any_running():
                self.runs, self._over_told = 0, False
        m = self.post(USER, target, text, "user")
        self.ensure_loop()
        return m

    def stop(self):
        self.on = False
        for a in list(self.agents.values()):
            try:
                a.halt()
            except Exception:  # noqa: BLE001
                pass
        with self._cv:
            self._cv.notify_all()

    # ---- MCP가 부르는 것
    def guard(self, member: str, name: str, args: dict) -> dict:
        """도구를 부르기 전 — 막아야 하면 PermissionError(글), 아니면 그 뒤(after)에 넘길 것"""
        m = self.member(member)
        ctx = {"locked": False, "before": None, "scene": None}
        if not m:
            return ctx
        design = is_design_write(name, args)
        control = needs_control(name, args)
        if m["role"] == LEAD and (design or control):
            raise PermissionError("지휘는 직접 고치거나 공장을 만지지 않는다 — gxw_team_send로 그 범위의 팀원에게 맡길 것"
                                  + (f"(공장 조작은 '{self.controller}')" if self.controller else ""))
        if control and not m["control"]:
            who = self.controller
            raise PermissionError(f"이 조작({name})은 공장 조작 권한이 있는 팀원만 한다 — "
                                  + (f"gxw_team_send {{to: '{who}', text: 무엇을 왜}}로 부탁하고 gxw_team_inbox {{wait: 60}}로 답을 기다릴 것."
                                     if who else "팀에 조작 권한 팀원이 없다 — 지휘에게 gxw_team_report로 알릴 것."))
        if name == "gxw_design_apply" and not (args or {}).get("whole_line"):
            whole = whole_line_sets(args)
            if whole:
                self.post("앱", self.lead, f"'{m['name']}'이 줄·단계를 통째로 바꾸려 해서 막았습니다: {', '.join(whole[:4])}", "notice")
                raise PermissionError("넣지 않았다 — 줄·단계 목록을 통째로 set하면 다른 팀원이 그 줄에 넣은 고침이 지워진다: " + ", ".join(whole[:4])
                                      + ". 바꿀 자리만(예: lines.N.steps.K.until · lines.N.steps.K.outs) 넣을 것. 정말 통째로 바꿔야 하면 지휘에게 알리고 whole_line: true를 붙일 것.")
        if name in BROADCAST_TOOLS or (control and name not in ("gxw_try", "gxw_pulse", "gxw_selfcheck", "gxw_camera_mouse")):
            what = BROADCAST_WHAT.get(name) or f"공장을 바꾸는 조작을 합니다({name})"
            dev = (args or {}).get("device")
            self.notify_others(m["name"], f"'{m['name']}'이 지금 {what}{f' — {dev}' if dev else ''}. 지켜보던 것·시험 중이던 것은 그 뒤에 다시 볼 것.", name)
        if design:
            if not self.design_lock.acquire(timeout=self.lock_wait):
                raise PermissionError(f"지금 '{self.design_by}'이 설계를 넣는 중이다 — 잠시 뒤 다시 부를 것(그 사이 바뀐 설계를 gxw_design_get으로 다시 읽고 바꿀 자리만).")
            self.design_by, ctx["locked"] = m["name"], True
            try:
                scene, spec = self.api._design()
                ctx["scene"] = scene
                ctx["before"] = keep_check(self.base, spec) if scene else None
            except Exception:  # noqa: BLE001
                ctx["before"] = None
        return ctx

    def after(self, member: str, name: str, ctx: dict, ok: bool) -> str:
        """도구를 부른 뒤 — 잠금을 풀고, 설계를 넣었으면 점검표로 견준다. 그 팀원의 답 끝에 붙일 글"""
        if not ctx or not ctx.get("locked"):
            return ""
        note = ""
        try:
            if ok and ctx.get("before"):
                _scene, spec = self.api._design()
                lost = keep_lost(ctx["before"], keep_check(self.base, spec))
                if lost:
                    txt = f"'{member}'이 설계를 넣은 뒤 꼭 남아야 할 고침이 빠졌습니다({len(lost)}개): " + " / ".join(lost[:6])
                    self.post("앱", self.lead, txt, "notice")
                    note = ("\n\n[앱의 점검 — 꼭 남아야 할 고침이 빠졌다] " + " / ".join(lost[:6])
                            + " — 방금 넣은 고침이 다른 팀원의 고침을 지웠다. 바로 그 자리만 되살릴 것(지휘에게도 알렸다).")
        finally:
            self.design_by = ""
            self.design_lock.release()
        return note

    def tool(self, member: str, name: str, args: dict):
        a = args or {}
        me = self.member(member)
        if not me:
            raise PermissionError("AI 팀의 팀원만 쓰는 도구다")
        if name == "gxw_team_status":
            return self.view(0, short=True)
        if name == "gxw_team_inbox":
            new = self.wait_new(me["name"], a.get("wait") or 0) if a.get("wait") else self.take(me["name"])
            return {"new": [{k: x[k] for k in ("id", "frm", "kind", "text")} for x in new], "count": len(new)}
        if name == "gxw_team_report":
            m = self.post(me["name"], self.lead if me["role"] != LEAD else USER, a.get("text") or "", "report")
            return {"sent": m["id"], "to": m["to"]}
        if name == "gxw_team_send":
            to = str(a.get("to") or "").strip()
            text = str(a.get("text") or "").strip()
            if not text:
                raise PermissionError("text가 비었다")
            if to in (USER, "user", "사용자에게"):
                to = USER
            elif not self.member(to):
                raise PermissionError(f"그런 팀원이 없다: '{to}' — 팀원: {', '.join(x['name'] for x in self.members)}, 또는 '{USER}'")
            else:
                to = self.member(to)["name"]
            if to == me["name"]:
                raise PermissionError("자기에게는 보낼 수 없다")
            m = self.post(me["name"], to, text, "msg")
            return {"sent": m["id"], "to": to, "note": ("그 팀원이 도는 중이라 다음 도구 답에 붙어 바로 읽힌다" if self.running(to)
                                                       else "그 팀원이 쉬고 있어 이 말을 할 일로 새로 돌린다" if to != USER else "사용자의 기록 창에 보인다")}
        raise PermissionError(f"없는 팀 도구: {name}")

    # ---- 화면
    def view(self, since: int = 0, short: bool = False) -> dict:
        mem = []
        for m in self.members:
            a = self.agents.get(m["name"])
            log = getattr(a, "log", None) or []
            last = next((x for x in reversed(log) if x.get("kind") in ("tool", "say")), None)
            mem.append({**m, "state": getattr(a, "state", "idle") if a else "idle",
                        "sec": round(time.time() - a.t0) if a and getattr(a, "t0", None) else 0,
                        "doing": ({"kind": last["kind"], "text": last["text"][:200]} if last else None),
                        "calls": getattr(a, "calls", 0) if a else 0, "model": getattr(a, "model", "") if a else ""})
        if short:
            return {"members": [{k: x[k] for k in ("name", "role", "scope", "control", "state")} for x in mem], "design_by": self.design_by}
        since = int(since or 0)
        return {"on": self.on, "members": mem, "msgs": [{k: x[k] for k in ("id", "at", "frm", "to", "text", "kind")} for x in self.msgs if x["id"] > since],
                "last": self.msgs[-1]["id"] if self.msgs else 0, "runs": self.runs, "budget": self.budget, "design_by": self.design_by,
                "busy": self.any_running()}
