"""AI 팀 모드 — 앱 안의 AI 여러 명이 사용자의 요청 여러 개를 **동시에**, 서로 부딪치지 않게 처리한다.

사용자(2026-11-30): "앱ai로 연결해서 하는 것도 에이전트팀 시스템으로 되게 해서 동시에 여러 업무를, 유저의 요구를 처리할 수 있도록 만들어.
조작도 전부 다 되게 만들고, 상황에 맞춰서 업무의 분담을 너무 칼같이 나누지 말고 한꺼번에 충돌 없이 일을 처리할 수 있도록 만들어."
(예전 판: 지휘 1 + 작업 팀원, 공장 조작은 '조작 권한' 한 명만, 설계 넣기는 잠금 하나 — 너무 딱딱하다는 말을 들었다.)

- **일판(tasks)**: 사용자의 말 하나 = 일 하나. 받는 사람을 안 고르면 '누구나' — 쉬는 팀원 가운데 범위가 가장 잘 맞는 사람이 맡고,
  모두 바쁘면 `max_parallel`까지 도우미('팀원 N')를 더 띄운다. 일마다 상태(기다림 · 하는 중 · 나눠 맡긴 결과 기다림 · 끝 · 실패 · 멈춤)와 결과를 화면에 따로 보인다.
  팀원은 제 일을 쪼개 맡길 수 있고(gxw_team_task — 그 결과가 모두 오면 앱이 맡긴 팀원을 다시 부른다), 일판의 일을 가져가거나(gxw_team_claim) 끝냈다고 적는다(gxw_team_done).
- **누구나 조작**: 조작 권한을 한 명에게 두지 않는다. 대신 도구마다 **쓰는 자리를 잠근다(lease)** — 공장 전체(처음부터 다시·리셋·STOP 시험·새로 고침) ·
  장치 하나(강제·쓰기·켜 보기) · 설계 줄 하나(gxw_design_apply의 path) · 설계 전체 · 장면 파일 · 카메라. 다른 팀원이 잡은 자리는 잠깐 기다렸다가
  누가 왜 잡았는지 알려 주며 거절한다(그 팀원에게 말하라고). 도구를 부르는 동안만 잡는 것(call)과 팀원이 일부러 잡아 두는 것(hold — gxw_team_lock, 저절로 풀림)이 있다.
- **설계를 덮어쓰지 않기**: 팀원마다 마지막으로 읽은 설계의 줄별 지문(hash)을 적어 두고, 그 뒤 다른 쪽이 같은 줄을 바꿨으면 넣기를 거절한다(다시 읽고 그 위에) —
  compare-and-set. 실제 넣기는 한 번에 하나씩(짧은 잠금). 줄 통째 set 거절 · `tools/must_keep.py` 점검표 비교는 예전 그대로.
- 역할(범위)은 '잘 맞는 일'일 뿐 벽이 아니다. '조율' 팀원은 큰 요청을 나누는 것을 잘 하는 사람일 뿐 반드시 거쳐야 하는 곳이 아니다.
- 말하기: 메시지 함(`msgs`). 도는 중인 팀원에게 온 말은 그 팀원이 다음에 부르는 도구의 답 끝에 붙는다. 쉬는 팀원에게 보낸 말은 그 팀원의 일이 된다(notify면 알림만).
- 누가 부르는지: MCP 주소의 `?member=이름`(구독 Claude Code — qaagent) 또는 apiagent가 직접 넘긴다.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import threading
import time
from pathlib import Path

USER = "사용자"
APP = "앱"
ANY = "누구나"
COORD, WORKER = "coord", "worker"
LEAD = COORD                                                  # 예전 이름(설정에 'lead'로 남아 있을 수 있다)
MAX_MSGS = 800
MAX_TASKS = 300
DEFAULT_MAX = 4                                               # 동시에 일하는 AI 최대 수(설정 ai_team_max)
HOLD_DEFAULT, HOLD_MAX = 300.0, 1200.0                        # 일부러 잡아 두는 자리(초) — 기본 5분, 많아야 20분
CALL_MAX = 900.0                                              # 도구 하나가 자리를 잡는 최대 시간(그보다 길면 저절로 풀린다)

# 사용자(2026-12-01): "지휘 세션 말고는 다른건 굳이 저렇게 업무를 분할할 필요 없이 그냥 일이 몰리면 한꺼번에 다 일하는 구조로" —
# 팀원을 범위로 나누지 않는다. 지휘 한 명 + 일이 몰리면 앱이 '작업 N'을 max_parallel까지 띄운다(모두 같은 일을 할 수 있다).
DEFAULT_MEMBERS = [
    {"name": "지휘", "role": COORD, "scope": ""},
]
HELPER = "작업"

# ---- 도구 → 쓰는 자리 -----------------------------------------------------------------
FACTORY_TOOLS = {"gxw_pick_probe", "gxw_fio_button", "gxw_start", "gxw_run", "gxw_reset", "gxw_repeat", "gxw_transfer_test", "gxw_try", "gxw_selfcheck", "gxw_fio_speed",
                 "gxw_connect", "gxw_disconnect", "gxw_open_project", "gxw_new_project"}
DEVICE_TOOLS = {"gxw_force", "gxw_write_device", "gxw_pulse"}
BROADCAST_WHAT = {"gxw_start": "공장을 처음부터 다시 돌립니다(리셋 → RUN → 시작)", "gxw_reset": "모든 장치를 0으로 돌립니다(리셋)",
                  "gxw_run": "PLC를 RUN/STOP 합니다", "gxw_force": "장치를 강제합니다", "gxw_write_device": "장치 값을 씁니다",
                  "gxw_fio_refresh": "Factory IO를 닫고 다시 엽니다(새로 고침)", "gxw_repeat": "공장을 여러 번 처음부터 돌려 봅니다",
                  "gxw_transfer_test": "넘겨주기 시험으로 공장을 돌립니다", "gxw_failover": "고장 대체 공정을 바꿉니다",
                  "gxw_try": "PLC를 STOP에 두고 설비를 하나씩 켜 봅니다", "gxw_pick_probe": "PLC를 STOP에 두고 집게를 강제로 움직여 집는 자리를 찾습니다", "gxw_selfcheck": "PLC를 STOP에 두고 설비를 점검합니다",
                  "gxw_disconnect": "연결을 끊습니다", "gxw_open_project": "다른 프로젝트를 엽니다", "gxw_new_project": "새 프로젝트를 엽니다"}
DESIGN_ALWAYS = {"gxw_design_apply", "gxw_apply_program", "gxw_ladder_edit", "gxw_revert_program", "gxw_split_line", "gxw_flow_rebuild", "gxw_ladder_opt"}
DESIGN_IF = {"gxw_proven", "gxw_routine", "gxw_sort", "gxw_sort_rules", "gxw_triggers", "gxw_units", "gxw_unit_setup", "gxw_crane",
             "gxw_block_sensors", "gxw_shared", "gxw_route", "gxw_station", "gxw_continuity", "gxw_stacker", "gxw_template",
             "gxw_pace", "gxw_takt", "gxw_failover", "gxw_ladder_diff"}
APPLY_KEYS = ("apply", "opts", "cfg", "changes", "simple", "path", "auto", "set", "fix", "restore", "build", "ops", "rules", "remove", "revert")
READ_ONLY_ACTIONS = ("survey", "dry", "list", "show", "get", "info")
MAIN_KEYS = ("steps", "start", "end", "repeat")               # 본 흐름(설계의 맨 위 줄)


def is_design_write(name: str, args: dict | None) -> bool:
    a = args or {}
    if name in DESIGN_ALWAYS:
        return True
    if name in DESIGN_IF:
        if name == "gxw_failover":
            return str(a.get("action") or "survey") not in READ_ONLY_ACTIONS
        return any(a.get(k) for k in APPLY_KEYS)
    return False


def is_scene_edit(name: str, args: dict | None) -> bool:
    a = args or {}
    if name == "gxw_scene_settings":
        return bool(a.get("changes"))
    if name == "gxw_scene_history":                          # 보기만이면 장면을 잠그지 않는다
        return bool(a.get("revert"))
    if name.startswith("gxw_scene_") or name == "gxw_align_entry":
        return True
    return name in ("gxw_align", "gxw_fit_part") and bool(a.get("apply"))


def _dev(x) -> str:
    return re.sub(r"\s+", "", str(x or "")).upper()


def design_keys(ops) -> list[str]:
    """gxw_design_apply의 ops → 설계의 어느 자리를 쓰는가. line:N(병렬 줄 N) · line:main(본 흐름) · top:키 · lines+(줄 덧붙이기) · design(전체)"""
    keys = set()
    for op in ops if isinstance(ops, list) else []:
        if not isinstance(op, dict):
            continue
        kind, parts = str(op.get("op") or "set"), [p for p in str(op.get("path") or "").strip().split(".") if p != ""]
        if not parts:
            keys.add("design")
        elif parts[0] == "lines":
            if len(parts) == 1:
                keys.add("lines+" if kind == "append" else "design")          # 줄 끼우기·빼기·통째 = 번호가 밀린다 → 전체
            elif not parts[1].isdigit():
                keys.add("design")
            elif len(parts) == 2 and kind == "remove":
                keys.add("design")
            else:
                keys.add(f"line:{int(parts[1])}")
        elif parts[0] in MAIN_KEYS:
            keys.add("line:main")
        else:
            keys.add("top:" + (".".join(parts[:2]) if parts[0] == "ui" and len(parts) > 1 else parts[0]))
    return sorted(keys) or ["design"]


def resources(name: str, args: dict | None) -> list[str]:
    """그 도구가 쓰는 자리(잠글 것). 보기만 하는 도구는 []"""
    a, out = args or {}, []
    if is_design_write(name, a):
        out += design_keys(a.get("ops")) if name == "gxw_design_apply" else ["design"]
    if name == "gxw_fio_refresh":
        out += ["factory", "scene"]
    elif is_scene_edit(name, a):
        out.append("scene")
    if name in DEVICE_TOOLS:
        d = _dev(a.get("device"))
        out.append(f"dev:{d}" if d else "factory")             # 장치 없이 강제 풀기 = 모두 풂 → 공장 전체
    if name in FACTORY_TOOLS or (name == "gxw_failover" and is_design_write(name, a)) \
            or (name == "gxw_watch" and a.get("stop_plc")) or (name == "gxw_app_view" and str(a.get("open") or "") == "reload"):
        out.append("factory")
    if name == "gxw_camera_mouse":
        out.append("camera")
    return sorted(set(out))


def conflicts(a: str, b: str) -> bool:
    if a == b:
        return True
    for x, y in ((a, b), (b, a)):
        if x == "design" and (y.startswith("line:") or y.startswith("top:") or y == "lines+"):
            return True
        if x == "factory" and y.startswith("dev:"):
            return True
    return False


def norm_resource(r) -> str:
    """사람·AI가 적은 자리 이름 → 열쇠. 'factory'·'공장' · 'scene'·'장면' · 'design'·'설계' · 'line:3'·'lines.3'·'줄 3' · 'main'·'본 흐름' · 'Y20'·'dev:Y20'"""
    s = str(r or "").strip()
    low = s.lower()
    if not s:
        return ""
    if low in ("factory", "공장", "공장 전체"):
        return "factory"
    if low in ("scene", "장면", "장면 파일"):
        return "scene"
    if low in ("camera", "카메라"):
        return "camera"
    if low in ("design", "설계", "설계 전체"):
        return "design"
    if low in ("main", "line:main", "본 흐름", "steps"):
        return "line:main"
    m = re.match(r"^(?:line:|lines\.|줄\s*)(\d+)", low)
    if m:
        return f"line:{int(m.group(1))}"
    if low.startswith(("top:", "dev:")):
        return low[:4] + (s[4:].strip() if low.startswith("top:") else _dev(s[4:]))
    if re.match(r"^[A-Za-z]{1,3}\d", s):
        return "dev:" + _dev(s)
    return ""


def resource_label(k: str, spec: dict | None = None) -> str:
    if k == "factory":
        return "공장 전체(처음부터 다시 · 리셋 · STOP 시험 · 새로 고침)"
    if k == "scene":
        return "장면 파일 · Factory IO 새로 고침"
    if k == "camera":
        return "Factory IO 카메라"
    if k == "design":
        return "설계 전체"
    if k == "lines+":
        return "설계 — 줄 덧붙이기"
    if k == "line:main":
        return "설계 본 흐름"
    if k.startswith("line:"):
        n = int(k[5:])
        nm = ""
        try:
            nm = str(((spec or {}).get("lines") or [])[n].get("name") or "")
        except (IndexError, AttributeError, TypeError):
            pass
        return f"설계 줄 {n}" + (f" '{nm}'" if nm else "")
    if k.startswith("top:"):
        return f"설계 {k[4:]}"
    if k.startswith("dev:"):
        return f"장치 {k[4:]}"
    return k


def whole_line_sets(args: dict | None) -> list[str]:
    """gxw_design_apply의 ops 가운데 줄·단계 목록을 **통째로** set하는 것(바꿀 자리만이 아닌 것)"""
    out = []
    for op in (args or {}).get("ops") or []:
        if isinstance(op, dict) and str(op.get("op") or "") == "set" and WHOLE.match(str(op.get("path") or "").strip()):
            out.append(str(op.get("path") or "(설계 전체)"))
    return out


WHOLE = re.compile(r"^(lines|steps|rules|always_on|lines\.\d+|lines\.\d+\.steps|steps\.\d+)?$")


def spec_hashes(spec: dict | None) -> dict:
    """설계 자리마다의 지문 — 누가 그 사이에 바꿨는지 보려고"""
    h = lambda v: hashlib.sha1(json.dumps(v, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]  # noqa: E731
    spec = spec if isinstance(spec, dict) else {}
    out = {"line:main": h({k: spec.get(k) for k in MAIN_KEYS})}
    for i, ln in enumerate(spec.get("lines") or []):
        out[f"line:{i}"] = h(ln)
    for k, v in spec.items():
        if k in MAIN_KEYS or k == "lines":
            continue
        if k == "ui" and isinstance(v, dict):
            for uk, uv in v.items():
                out[f"top:ui.{uk}"] = h(uv)
        else:
            out[f"top:{k}"] = h(v)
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
        if not name or name in seen or name in (USER, APP, ANY):
            continue
        seen.add(name)
        out.append({"name": name, "role": COORD if m.get("role") in (COORD, "lead") else WORKER,
                    "scope": str(m.get("scope") or "").strip()[:600]})
    if not out:
        return json.loads(json.dumps(DEFAULT_MEMBERS))
    return out


def clean_max(v, n_members: int = 0) -> int:
    try:
        v = int(v)
    except (TypeError, ValueError):
        v = DEFAULT_MAX
    return max(1, min(8, v or DEFAULT_MAX))


def check_members(members: list[dict]) -> str:
    """팀을 돌릴 수 없는 이유(없으면 '')"""
    return "" if members else "팀원이 한 명도 없습니다 — 한 명 이상 두세요"


# ---- 지침(팀원마다 AI의 지침 끝에 붙는다) ------------------------------------------------
def role_text(m: dict, members: list[dict]) -> str:
    team = " · ".join(f"{x['name']}{'(지휘)' if x['role'] == COORD else ''}" + (f" — {x['scope']}" if x.get("scope") else "") for x in members)
    txt = (f"\n\n[AI 팀 모드] 이 앱에서는 AI 여러 명이 한 공장에서 사용자의 요청·피드백 여러 개를 **동시에** 처리한다. 너는 '{m['name']}'이다. 지금 팀: {team}\n"
           "업무를 나눠 맡지 않는다 — 누구나 무슨 일이든 하고 모두 같은 도구를 쓴다(공장 조작 · 강제 · 처음부터 다시 · 장면 고치기 · 설계·래더 넣기 포함). "
           "사용자는 **빠른 반영**을 바란다: 맡은 말 하나를 바로 고치고 → 돌려 확인하고 → 짧게 보고한다. 시간을 채워 지켜보지 말고 일어나야 할 사건을 gxw_watch {expect}로 기다린다 — missed · hopeless(길이 막힘)면 그 공장에서 더 시험하지 말고 고친 뒤 gxw_start부터.\n"
           "1) 일판: gxw_team_board로 지금 누가 무슨 일을 하는지, 누가 무슨 자리를 잡고 있는지 본다. 같은 일을 이미 다른 팀원이 하고 있으면 하지 말고 묻거나 돕는다.\n"
           "   네 일의 일부를 맡기려면 gxw_team_task {text, to?}(to를 안 주면 누구나) — 맡긴 결과가 모두 올 때까지 네 일은 '기다림'이 되고, 결과가 오면 앱이 너를 다시 부른다(그러니 맡겼으면 기다리지 말고 끝내도 된다).\n"
           "   일판에 남은 일을 네가 같이 처리하겠으면 gxw_team_claim {task}, 끝나면 gxw_team_done {task, result}.\n"
           "2) 부딪치지 않기(자리 잠금): 앱이 도구마다 쓰는 자리를 잠깐 잡는다 — 공장 전체(gxw_start · 리셋 · gxw_try/selfcheck처럼 PLC를 세우는 시험 · Factory IO 새로 고침) · "
           "장치 하나(gxw_force · gxw_write_device · gxw_pulse) · 설계 줄 하나(gxw_design_apply의 path) · 설계 전체 · 장면 파일. "
           "다른 팀원이 잡은 자리는 잠깐 기다렸다가 **누가 왜 잡았는지** 알려 주며 거절된다 — 그 팀원에게 gxw_team_send로 말하거나 다른 일부터 할 것.\n"
           "   남이 그동안 공장을 다시 돌리면 안 되는 시험(지켜보기)은 gxw_team_lock {resources: ['factory'], minutes: 3, why}로 잡아 두고 끝나면 gxw_team_unlock. "
           "줄 하나를 한동안 고칠 거면 ['line:12']처럼. 오래 잡지 말 것(저절로 풀린다).\n"
           "3) 설계는 **바꿀 자리만**(ops의 path — 예: lines.12.steps.3.until). 줄을 통째로 set하면 거절된다. "
           "네가 설계를 읽은 뒤 다른 팀원이 같은 줄을 바꿨으면 넣기가 거절된다 → gxw_design_get으로 다시 읽고 그 위에 넣을 것.\n"
           "4) 공장 전체를 건드리는 조작(처음부터 다시 등) 전에는 앱이 일하는 팀원들에게 알린다. [팀 메시지]로 그런 알림이 오면 지켜보던 것은 그 뒤에 다시 본다.\n"
           "5) 다른 팀원에게는 gxw_team_send {to, text}(쉬는 팀원에게 보내면 그 팀원의 일이 되고 답이 네게 온다 · 알리기만 하려면 notify: true), 받은 말은 gxw_team_inbox. "
           "다른 팀원·사용자가 보낸 말은 도구 답 끝에 [팀 메시지]로도 붙어 온다 — 읽고 반영할 것.\n"
           "6) 끝나면 **마지막 답이 그 일을 시킨 쪽(사용자 또는 팀원)에게 보고로 간다**: 한 일 · 숫자로 결과(끝까지 간 수 · 서 있는 줄 수 · 바꾼 자리 수) · 남은 것. 한국어로 짧게.")
    if m["role"] == COORD:
        txt += ("\n[너는 지휘다] 요청이 크면(여러 구역 · 여러 일) gxw_team_task로 나눠 맡기고(같은 자리를 둘에게 주지 않음), 결과가 오면 모아 사용자에게 보고한다. "
                "작은 일·물어본 것은 직접 바로 한다. 네가 일하는 동안 사용자가 새로 보낸 말은 앱이 다른 팀원에게 바로 맡긴다 — 일판에서 보고 겹치지 않게 할 것.")
    return txt


# ---- 팀 ---------------------------------------------------------------------------
class Team:
    """make_agent(team, member, task_text, role_text) → .start() · .halt() · .state · .summary · .error · .log · .t0 · .calls · .model"""

    def __init__(self, api, members, make_agent, budget: int = 30, auto: bool = True, base: Path | None = None, max_parallel: int = DEFAULT_MAX):
        self.api, self.make = api, make_agent
        self.members = clean_members(members)
        self.max_parallel = clean_max(max_parallel)
        self.base = Path(base) if base else Path(__file__).resolve().parent
        self.msgs: list[dict] = []
        self.tasks: list[dict] = []
        self.agents: dict[str, object] = {}
        self.cur: dict[str, int] = {}                             # 팀원 → 지금 하는 일 번호
        self.claimed: dict[str, list] = {}                        # 팀원 → 일판에서 가져가 같이 하는 일 번호
        self.helpers: list[dict] = []                             # 모자라서 더 띄운 도우미
        self._handled: set[int] = set()
        self.budget, self.on = int(budget), True
        self._lock = threading.RLock()
        self._cv = threading.Condition(self._lock)
        self.leases: list[dict] = []
        self._lease_n = 0
        self.lock_wait = 20.0                                     # 잡힌 자리를 기다리는 초(그 뒤 거절)
        self.write_wait = 120.0                                   # 설계 넣기 차례를 기다리는 초
        self._write_mx = threading.Lock()                         # 실제 설계 넣기는 한 번에 하나(짧다)
        self.seen: dict[str, dict] = {}                           # 팀원 → 마지막으로 읽은 설계의 지문
        self.changed: dict[str, dict] = {}                        # 설계 자리 → {who, at} 마지막으로 바꾼 쪽
        self._notice_at: dict[tuple, float] = {}
        self.t0 = time.time()
        self.auto, self._thread = auto, None
        self.ensure_loop()

    def ensure_loop(self):
        if self.auto and not (self._thread and self._thread.is_alive()):
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()

    # ---- 누구
    @property
    def everyone(self) -> list[dict]:
        return self.members + self.helpers

    def member(self, name) -> dict | None:
        n = str(name or "").strip()
        return next((m for m in self.everyone if m["name"] == n), None) or next((m for m in self.everyone if m["name"].lower() == n.lower()), None)

    @property
    def lead(self) -> str:                                        # 예전 이름 — 조율 팀원(없으면 첫 팀원)
        return next((m["name"] for m in self.members if m["role"] == COORD), self.members[0]["name"])

    def running(self, name) -> bool:
        a = self.agents.get(name)
        return bool(a) and getattr(a, "state", "") in ("starting", "running")

    def n_running(self) -> int:
        return sum(1 for m in self.everyone if self.running(m["name"]))

    def any_running(self) -> bool:
        return self.n_running() > 0

    # ---- 일판
    def task(self, tid) -> dict | None:
        try:
            tid = int(str(tid).lstrip("#"))
        except (TypeError, ValueError):
            return None
        return next((t for t in self.tasks if t["id"] == tid), None)

    def new_task(self, text: str, frm: str, to: str = "", parent: int | None = None, kind: str = "user") -> dict:
        with self._cv:
            par = self.task(parent) if parent else None
            t = {"id": (self.tasks[-1]["id"] + 1) if self.tasks else 1, "text": str(text or "").strip()[:6000], "frm": frm,
                 "to": (self.member(to) or {}).get("name", "") if to and to != ANY else "", "parent": par["id"] if par else None,
                 "root": par["root"] if par else None, "kind": kind, "state": "queued", "owner": "", "at": time.time(),
                 "t0": 0.0, "t1": 0.0, "result": "", "runs": 0, "resume": False, "notes": [], "fixes": 0}
            if t["root"] is None:
                t["root"] = t["id"]
            self.tasks.append(t)
            del self.tasks[:-MAX_TASKS]
            self._cv.notify_all()
            return t

    def children(self, t: dict) -> list[dict]:
        return [x for x in self.tasks if x["parent"] == t["id"]]

    @staticmethod
    def open_state(t: dict) -> bool:
        return t["state"] in ("queued", "running", "waiting")

    # ---- 메시지
    def post(self, frm: str, to: str, text: str, kind: str = "msg", task: int | None = None, show: str = "") -> dict:
        """kind: user(사용자의 말) · msg(팀원끼리) · report(보고) · notice(알림)"""
        with self._cv:
            m = {"id": (self.msgs[-1]["id"] + 1) if self.msgs else 1, "at": time.time(), "frm": frm, "to": to,
                 "text": str(text or "").strip()[:4000], "kind": kind, "read": to == USER, "task": task,
                 "show": str(show or "").strip()[:2000]}                # 화면에 보일 글(사용자가 적은 그대로 — text에는 앱이 붙인 설비·흐름 내용이 더 있다)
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
        def one(m):
            on = f" · 일 #{m['task']}" if m.get("task") else ""
            return f"- #{m['id']} [{m['frm']} → {m['to']} · {tag.get(m['kind'], m['kind'])}{on}] {m['text']}"
        return "\n".join(one(m) for m in msgs)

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
        for m in self.everyone:
            if m["name"] == frm or not self.running(m["name"]):
                continue
            k = (frm, m["name"], key)
            if now - self._notice_at.get(k, 0) < every:
                continue
            self._notice_at[k] = now
            self.post(frm, m["name"], text, "notice")

    # ---- 자리 잠금(lease)
    def _prune(self):
        now = time.time()
        keep = [x for x in self.leases if x["until"] > now]
        if len(keep) != len(self.leases):
            self.leases = keep
            self._cv.notify_all()

    def _blocker(self, who: str, keys: list[str]) -> dict | None:
        self._prune()
        for x in self.leases:
            if x["who"] != who and any(conflicts(k, x["key"]) for k in keys):
                return x
        return None

    def _spec(self) -> dict | None:
        try:
            scene, spec = self.api._design()
            return spec if scene and isinstance(spec, dict) else None
        except Exception:  # noqa: BLE001
            return None

    def busy_text(self, x: dict, spec: dict | None = None) -> str:
        left = max(0, int(x["until"] - time.time()))
        t = self.task(self.cur.get(x["who"])) if x["who"] in self.cur else None
        on = f" · 일 #{t['id']}" if t else ""
        return (f"지금 '{x['who']}'이(가) {resource_label(x['key'], spec)}을(를) 쓰는 중이다"
                f"({x['why'] or x['tool'] or '잡아 둠'}{on} · 길어야 {left}초 뒤 풀림)")

    def acquire(self, who: str, keys: list[str], kind: str = "call", sec: float | None = None, why: str = "", tool: str = "",
                wait: float | None = None) -> list[int]:
        """자리를 잡는다 — 남이 잡고 있으면 wait초 기다린 뒤 PermissionError(누가 왜)"""
        keys = [k for k in keys if k]
        if not keys:
            return []
        end = time.time() + (self.lock_wait if wait is None else max(0.0, float(wait)))
        with self._cv:
            while True:
                b = self._blocker(who, keys)
                if not b:
                    break
                left = end - time.time()
                if left <= 0 or not self.on:
                    spec = self._spec()
                    raise PermissionError(self.busy_text(b, spec) + f" — 기다려도 안 풀렸다. gxw_team_send {{to: '{b['who']}', text: 무엇을 왜}}로 말해 순서를 맞추거나 "
                                          "다른 일부터 하고 나중에 다시 부를 것(gxw_team_board로 누가 무엇을 잡았는지 본다).")
                self._cv.wait(min(left, 0.5))
            ids, now = [], time.time()
            dur = CALL_MAX if kind == "call" else max(1.0, min(float(sec or HOLD_DEFAULT), HOLD_MAX))
            for k in keys:
                if kind == "hold":                                    # 같은 자리를 다시 잡으면 늘린다
                    old = next((x for x in self.leases if x["who"] == who and x["key"] == k and x["kind"] == "hold"), None)
                    if old:
                        old.update(until=now + dur, why=why or old["why"])
                        ids.append(old["id"])
                        continue
                self._lease_n += 1
                self.leases.append({"id": self._lease_n, "key": k, "who": who, "kind": kind, "why": str(why or "")[:120], "tool": tool,
                                    "at": now, "until": now + dur})
                ids.append(self._lease_n)
            return ids

    def release(self, ids=None, who: str = "", keys=None, kind: str | None = None) -> int:
        with self._cv:
            n0 = len(self.leases)
            keep = []
            for x in self.leases:
                hit = (ids is not None and x["id"] in ids) or (ids is None and x["who"] == who and (keys is None or x["key"] in keys)
                                                               and (kind is None or x["kind"] == kind))
                if not hit:
                    keep.append(x)
            self.leases = keep
            self._cv.notify_all()
            return n0 - len(keep)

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

    def _pick(self, t: dict, taken: set) -> dict | None:
        """그 일을 맡을 팀원 — 범위로 고르지 않는다: 쉬는 팀원 가운데 앞사람(지휘가 쉬면 지휘), 모두 바쁘면 '작업 N'을 더 띄운다(max_parallel까지)"""
        if self.n_running() >= self.max_parallel:                  # 이번 틱에 고른 팀원도 이미 '켜는 중'으로 센다
            return None
        if t["to"]:
            m = self.member(t["to"])
            return m if m and not self.running(m["name"]) and m["name"] not in taken else None
        free = [m for m in self.everyone if not self.running(m["name"]) and m["name"] not in taken
                and not (t["kind"] == "sub" and m["name"] == t["frm"])                               # 나눠 맡긴 일을 맡긴 사람이 도로 받지 않는다
                and not any(x["to"] == m["name"] and x["state"] == "queued" for x in self.tasks)]   # 그 팀원에게 온 일이 먼저
        if free:
            return free[0]
        n = len(self.helpers) + 1
        h = {"name": f"{HELPER} {n}", "role": WORKER, "scope": "", "helper": True}
        while self.member(h["name"]):
            n += 1
            h["name"] = f"{HELPER} {n}"
        self.helpers.append(h)
        return h

    LIMIT_RE = re.compile(r"hit your .{0,20}limit|usage limit|rate limit|limit reached|credit balance|not logged in|invalid api key", re.I)

    def tick(self):
        starts = []
        with self._lock:
            self._reap()
            if self.on and time.time() < getattr(self, "limit_until", 0):      # AI 연결이 막힌 동안은 새로 띄우지 않는다(띄우자마자 실패하고 또 띄웠다)
                for t in [x for x in self.tasks if x["state"] == "queued"]:
                    self._close(t, "failed", "AI 연결이 막혀(사용 한도 등) 시작하지 않았습니다 — 풀린 뒤 다시 말하세요.")
            elif self.on:
                taken: set = set()
                for t in [x for x in self.tasks if x["state"] == "queued"]:
                    root = self.task(t["root"]) or t
                    if root["runs"] >= self.budget:
                        self._close(t, "failed", f"이 요청에 AI를 {root['runs']}번 돌려 더 깨우지 않습니다(서로 끝없이 주고받지 않게) — 이어서 하려면 다시 말하세요.")
                        continue
                    m = self._pick(t, taken)
                    if m is None:
                        continue
                    taken.add(m["name"])
                    starts.append(self._prepare(m, t))
        for a in starts:
            a.start()

    def _board_text(self, me: str) -> str:
        rows = []
        for t in self.tasks[-30:]:
            if t["state"] in ("running", "waiting", "queued"):
                rows.append(f"- 일 #{t['id']} [{STATE_KO.get(t['state'], t['state'])}{' · ' + t['owner'] if t['owner'] else ''}{' · ' + t['to'] + ' 앞' if t['to'] and not t['owner'] else ''}] {t['text'][:140]}")
        self._prune()
        locks = [f"- {x['who']}: {resource_label(x['key'])} ({x['why'] or x['tool']})" for x in self.leases if x["who"] != me]
        return ("\n[지금 일판 — 같은 일을 두 번 하지 말 것]\n" + "\n".join(rows) if rows else "") + \
               ("\n[지금 다른 팀원이 잡은 자리]\n" + "\n".join(locks) if locks else "")

    def _recent_text(self, t: dict) -> str:
        """앞서 끝난 사용자 요청과 그 보고(많아야 3개) — "그거 말고 반대로" 같은 이어지는 말이 통하게"""
        done = [x for x in self.tasks if x is not t and x["kind"] == "user" and not self.open_state(x) and x["result"]][-3:]
        if not done:
            return ""
        return "\n[앞서 끝난 요청 — 이어지는 말일 수 있다]\n" + "\n".join(f"- 일 #{x['id']} ({x['owner'] or '-'}) 요청: {x['text'][:300]}\n  보고: {x['result'][:700]}" for x in done) + "\n"

    def waiting_note(self, name: str) -> bool:
        """그 팀원에게 아직 안 읽힌 사용자의 말이 있는가 — 지켜보는 도구(gxw_watch 등)가 일찍 돌아와 읽게"""
        return any(m["to"] == name and not m["read"] and m["kind"] == "user" for m in self.msgs[-60:])

    def _prepare(self, m: dict, t: dict):
        name = m["name"]
        t.update(state="running", owner=name, t0=time.time())
        t["runs"] += 1
        root = self.task(t["root"])
        if root is not None and root is not t:
            root["runs"] += 1
        self.cur[name] = t["id"]
        new = self.take(name)
        notices = [x for x in new if x["kind"] == "notice"]
        said = [x for x in new if x["kind"] != "notice"]
        kids = [x for x in self.children(t) if not self.open_state(x)]
        who = {"user": f"사용자", "sub": f"팀원 '{t['frm']}'이 나눠 맡긴 일", "ask": f"팀원 '{t['frm']}'의 말"}.get(t["kind"], t["frm"])
        text = (f"[AI 팀] 너는 '{name}'이다. 맡은 일: 일 #{t['id']} ({who})\n{t['text']}\n"
                + (f"\n[이 일을 하는 동안 사용자가 덧붙인 말]\n" + "\n".join(f"- {n}" for n in t["notes"]) + "\n" if t["notes"] else "")
                + (("\n[네가 나눠 맡긴 일의 결과가 모두 왔다 — 이것을 모아 이 일을 마무리할 것]\n"
                    + "\n".join(f"- 일 #{k['id']} ({k['owner'] or '-'} · {STATE_KO.get(k['state'], k['state'])}): {k['text'][:120]}\n  → {k['result'][:1500]}" for k in kids) + "\n")
                   if t["resume"] and kids else "")
                + (f"\n[너에게 온 말]\n{self.fmt(said)}\n" if said else "")
                + self._recent_text(t)
                + (f"\n[그 사이 온 알림]\n{self.fmt(notices)}\n" if notices else "")
                + self._board_text(name)
                + "\n\n하는 말과 마지막 보고는 한국어로. 먼저 gxw_flow_state로 지금 상태를 읽을 것(설계를 고칠 거면 gxw_design_get부터).")
        spec = self._spec()
        if spec is not None:
            self.seen[name] = spec_hashes(spec)
        a = self.make(self, m, text, role_text(m, self.everyone))
        self.agents[name] = a
        return a

    def _reap(self):
        for m in self.everyone:
            name = m["name"]
            a = self.agents.get(name)
            if a is None or self.running(name) or id(a) in self._handled:
                continue
            self._handled.add(id(a))
            self.release(who=name, kind="hold")                     # 일이 끝나면 잡아 둔 자리는 푼다
            tid = self.cur.pop(name, None)
            t = self.task(tid)
            st = getattr(a, "state", "")
            text = (getattr(a, "summary", "") or "").strip() or (getattr(a, "error", "") or "").strip() or "(보고 글 없음)"
            if self.LIMIT_RE.search(text):
                self.limit_until = time.time() + 20 * 60           # 다시 확인은 20분 뒤(사용자가 다시 말하면 그때 한 번은 띄워 본다 — user_says가 푼다)
            for x in [self.task(i) for i in self.claimed.pop(name, [])]:   # 같이 가져가(claim) 처리한 일 — 끝냈다고 안 적었으면 끝 보고가 결과
                if x and x["state"] == "running" and x["owner"] == name:
                    self._close(x, "done" if st == "done" else "failed", text)
            if t is None or t["state"] != "running":
                continue
            if st == "stopped" and not self.on:
                t.update(state="stopped", t1=time.time())
                continue
            if st == "done" and any(self.open_state(k) for k in self.children(t)):
                t.update(state="waiting", result=text)                  # 나눠 맡긴 일의 결과를 기다린다
                continue
            self._close(t, {"done": "done", "stopped": "stopped"}.get(st, "failed"), text)

    def _close(self, t: dict, state: str, text: str):
        t.update(state=state, result=(f"({STATE_KO.get(state)}) " if state in ("failed", "stopped") else "") + text, t1=time.time())
        to = USER if t["kind"] == "user" else t["frm"]
        if to != USER and not self.member(to):
            to = USER
        self.post(t["owner"] or APP, to, t["result"], "report", task=t["id"])
        par = self.task(t["parent"])
        if par is not None and par["state"] == "waiting" and not any(self.open_state(k) for k in self.children(par)):
            par.update(state="queued", to=par["owner"], resume=True)    # 모든 결과가 왔다 → 맡긴 팀원이 마무리

    def user_says(self, text: str, to: str = "", shown: str = "") -> dict:
        """사용자의 말. 받는 사람이 일하는 중이면 그 팀원에게 바로(다음 도구 답에), 아니면 새 일(누구나 / 그 팀원)."""
        m = self.member(to) if to and to != ANY else None
        with self._lock:
            self.on = True
            if not str(text or "").startswith("[앱이"):           # 사용자가 직접 말했으면 한도 쉼을 풀고 한 번 해 본다(앱이 시킨 것은 그대로 쉰다)
                self.limit_until = 0
            if m is None and self.n_running() >= self.max_parallel:   # 모두 바쁘고 더 띄울 수 없다 — 줄 세워 기다리게 하지 않고, 일하는 팀원에게 바로 읽힌다(덧붙인 말이 적은 쪽 · 같으면 지휘)
                run = [x for x in self.everyone if self.running(x["name"])]
                if run:
                    m = min(run, key=lambda x: (len((self.task(self.cur.get(x["name"])) or {}).get("notes") or []), x["role"] != COORD))
            if m and self.running(m["name"]):
                t = self.task(self.cur.get(m["name"]))
                if t is not None:
                    t["notes"].append(str(text or "").strip()[:2000])
                msg = self.post(USER, m["name"], text, "user", task=t["id"] if t else None, show=shown)
                self.ensure_loop()
                return msg
            t = self.new_task(text, USER, m["name"] if m else "", kind="user")
            msg = self.post(USER, m["name"] if m else ANY, text, "user", task=t["id"], show=shown)
        self.ensure_loop()
        return msg

    def stop(self):
        self.on = False
        for a in list(self.agents.values()):
            try:
                a.halt()
            except Exception:  # noqa: BLE001
                pass
        with self._cv:
            for t in self.tasks:
                if t["state"] in ("queued", "waiting"):
                    t.update(state="stopped", t1=time.time())
            self.leases = [x for x in self.leases if x["kind"] == "call"]
            self._cv.notify_all()

    def stop_one(self, what: str) -> bool:
        """'#12'·'12' = 그 일 / 이름 = 그 팀원"""
        s = str(what or "").strip()
        t = self.task(s) if re.match(r"^#?\d+$", s) else None
        if t is not None:
            with self._lock:
                if t["state"] in ("queued", "waiting"):
                    t.update(state="stopped", t1=time.time())
                    return True
            if t["state"] == "running" and t["owner"]:
                a = self.agents.get(t["owner"])
                if a:
                    a.halt()
                return True
            return False
        a = self.agents.get(s)
        if a:
            a.halt()
            return True
        return False

    # ---- MCP가 부르는 것
    def guard(self, member: str, name: str, args: dict) -> dict:
        """도구를 부르기 전 — 자리를 잡고(남이 잡았으면 기다렸다 거절), 설계 넣기면 차례·덮어쓰기를 본다. 그 뒤(after)에 넘길 것"""
        m = self.member(member)
        ctx = {"member": member, "leases": [], "write": False, "before": None, "hashes": None, "keys": [], "read": name == "gxw_design_get"}
        if not m:
            return ctx
        a = args or {}
        keys = resources(name, a)
        ctx["keys"] = keys
        if name == "gxw_design_apply" and not a.get("whole_line"):
            whole = whole_line_sets(a)
            if whole:
                self.post(APP, USER, f"'{m['name']}'이 줄·단계를 통째로 바꾸려 해서 막았습니다: {', '.join(whole[:4])}", "notice")
                raise PermissionError("넣지 않았다 — 줄·단계 목록을 통째로 set하면 다른 팀원이 그 줄에 넣은 고침이 지워진다: " + ", ".join(whole[:4])
                                      + ". 바꿀 자리만(예: lines.N.steps.K.until · lines.N.steps.K.outs) 넣을 것. 정말 통째로 바꿔야 하면 whole_line: true를 붙일 것.")
        why = BROADCAST_WHAT.get(name) or name
        ctx["leases"] = self.acquire(m["name"], keys, "call", why=why, tool=name)
        try:
            if is_design_write(name, a):
                if not self._write_mx.acquire(timeout=self.write_wait):
                    raise PermissionError("설계 넣기 차례를 기다리다 시간이 지났다 — 잠시 뒤 다시 부를 것")
                ctx["write"] = True
                spec = self._spec()
                ctx["hashes"] = spec_hashes(spec) if spec is not None else None
                if spec is not None and name == "gxw_design_apply":
                    self._cas(m["name"], keys, ctx["hashes"], spec)
                ctx["before"] = keep_check(self.base, spec) if spec is not None else None
            if "factory" in keys or name in BROADCAST_WHAT:
                dev = a.get("device")
                self.notify_others(m["name"], f"'{m['name']}'이 지금 {BROADCAST_WHAT.get(name) or f'공장을 바꾸는 조작을 합니다({name})'}"
                                              f"{f' — {dev}' if dev else ''}. 지켜보던 것·시험 중이던 것은 그 뒤에 다시 볼 것.", name)
        except BaseException:
            self._unguard(ctx)
            raise
        return ctx

    def _cas(self, who: str, keys: list[str], now: dict, spec: dict):
        """그 팀원이 읽은 뒤 다른 쪽이 같은 자리를 바꿨으면 거절(compare-and-set)"""
        seen = self.seen.get(who)
        if seen is None:
            return
        check = [k for k in now if k in seen] if "design" in keys else [k for k in keys if k in seen and k in now]
        bad = [k for k in check if now[k] != seen[k] and (self.changed.get(k) or {}).get("who") != who]
        if bad:
            by = sorted({(self.changed.get(k) or {}).get("who") or "다른 곳(앱·사용자)" for k in bad})
            raise PermissionError("넣지 않았다 — 네가 설계를 읽은 뒤 " + ", ".join(f"'{b}'" for b in by) + "이(가) 같은 자리를 바꿨다: "
                                  + ", ".join(resource_label(k, spec) for k in bad[:5])
                                  + ". 덮어쓰면 그 고침이 사라진다 → gxw_design_get으로 다시 읽고, 바뀐 것 위에 바꿀 자리만 다시 넣을 것.")

    def _unguard(self, ctx: dict):
        if ctx.get("write"):
            ctx["write"] = False
            self._write_mx.release()
        if ctx.get("leases"):
            self.release(ids=ctx["leases"])
            ctx["leases"] = []

    def after(self, member: str, name: str, ctx: dict, ok: bool) -> str:
        """도구를 부른 뒤 — 자리를 풀고, 설계를 넣었으면 누가 무엇을 바꿨는지 적고 점검표로 견준다. 그 팀원의 답 끝에 붙일 글"""
        if ok and (name in DESIGN_ALWAYS or name.startswith("gxw_scene_") or (ctx or {}).get("write")):
            t = self._my_task(member)                                  # 이 일이 무언가를 고쳤다(화면이 '진단만 하고 끝냄'을 가린다)
            if t is not None:
                t["fixes"] = t.get("fixes", 0) + 1
        if not ctx:
            return ""
        note = ""
        try:
            if ok and (ctx.get("write") or ctx.get("read")):
                spec = self._spec()
                if spec is not None:
                    now = spec_hashes(spec)
                    if ctx.get("read"):
                        self.seen[member] = now
                    elif ctx.get("hashes") is not None:
                        diff = [k for k in set(now) | set(ctx["hashes"]) if now.get(k) != ctx["hashes"].get(k)]
                        t = time.time()
                        for k in diff:
                            self.changed[k] = {"who": member, "at": t}
                        mine = self.seen.setdefault(member, {})
                        for k in set(diff) | {k for k in ctx.get("keys") or [] if k in now}:
                            if k in now:
                                mine[k] = now[k]
                            else:
                                mine.pop(k, None)
                    if ctx.get("write") and ctx.get("before"):
                        lost = keep_lost(ctx["before"], keep_check(self.base, spec))
                        if lost:
                            txt = f"'{member}'이 설계를 넣은 뒤 꼭 남아야 할 고침이 빠졌습니다({len(lost)}개): " + " / ".join(lost[:6])
                            self.post(APP, USER, txt, "notice")
                            for o in self.everyone:
                                if o["name"] != member and self.running(o["name"]):
                                    self.post(APP, o["name"], txt, "notice")
                            note = ("\n\n[앱의 점검 — 꼭 남아야 할 고침이 빠졌다] " + " / ".join(lost[:6])
                                    + " — 방금 넣은 고침이 다른 고침을 지웠다. 바로 그 자리만 되살릴 것(사용자에게도 알렸다).")
        finally:
            self._unguard(ctx)
        return note

    def _my_task(self, name: str) -> dict | None:
        return self.task(self.cur.get(name))

    def tool(self, member: str, name: str, args: dict):
        a = args or {}
        me = self.member(member)
        if not me:
            raise PermissionError("AI 팀의 팀원만 쓰는 도구다")
        who = me["name"]
        if name in ("gxw_team_status", "gxw_team_board"):
            return self.board(who)
        if name == "gxw_team_inbox":
            new = self.wait_new(who, a.get("wait") or 0) if a.get("wait") else self.take(who)
            return {"new": [{k: x[k] for k in ("id", "frm", "kind", "text", "task")} for x in new], "count": len(new)}
        if name == "gxw_team_report":
            t = self._my_task(who)
            to = USER if not t or t["kind"] == "user" or not self.member(t["frm"]) else t["frm"]
            m = self.post(who, to, a.get("text") or "", "report", task=t["id"] if t else None)
            return {"sent": m["id"], "to": to}
        if name == "gxw_team_send":
            to = str(a.get("to") or "").strip()
            text = str(a.get("text") or "").strip()
            if not text:
                raise PermissionError("text가 비었다")
            if to in (USER, "user", "사용자에게"):
                m = self.post(who, USER, text, "msg")
                return {"sent": m["id"], "to": USER, "note": "사용자의 기록 창에 보인다"}
            if to == ANY:
                return self.tool(member, "gxw_team_task", {"text": text})
            tm = self.member(to)
            if not tm:
                raise PermissionError(f"그런 팀원이 없다: '{to}' — 팀원: {', '.join(x['name'] for x in self.everyone)}, 또는 '{USER}' · '{ANY}'")
            if tm["name"] == who:
                raise PermissionError("자기에게는 보낼 수 없다")
            mine = self._my_task(who)
            if self.running(tm["name"]) or a.get("notify"):
                m = self.post(who, tm["name"], text, "notice" if a.get("notify") else "msg", task=mine["id"] if mine else None)
                return {"sent": m["id"], "to": tm["name"], "note": "그 팀원이 일하는 중이라 다음 도구 답에 붙어 바로 읽힌다" if self.running(tm["name"])
                        else "알림으로 남겼다 — 그 팀원이 다음에 일을 시작할 때 읽는다"}
            with self._lock:
                t = self.new_task(text, who, tm["name"], parent=mine["id"] if mine else None, kind="ask")
                m = self.post(who, tm["name"], text, "msg", task=t["id"])
            return {"sent": m["id"], "to": tm["name"], "task": t["id"],
                    "note": f"그 팀원이 쉬고 있어 이 말이 그 팀원의 일 #{t['id']}이 됐다 — 답은 네게 보고로 온다(네 일은 그 답이 올 때까지 기다림)."}
        if name == "gxw_team_task":
            text = str(a.get("text") or "").strip()
            if not text:
                raise PermissionError("text가 비었다 — 무엇을 · 어디까지 · 끝나면 무엇을 숫자로 보고할지")
            to = str(a.get("to") or "").strip()
            if to and to != ANY and not self.member(to):
                raise PermissionError(f"그런 팀원이 없다: '{to}' — 비우면 누구나")
            if to and self.member(to) and self.member(to)["name"] == who:
                raise PermissionError("자기에게는 맡길 수 없다 — 직접 할 것")
            mine = self._my_task(who)
            with self._lock:
                t = self.new_task(text, who, to, parent=mine["id"] if mine else None, kind="sub")
                self.post(who, t["to"] or ANY, text, "msg", task=t["id"])
            return {"task": t["id"], "to": t["to"] or ANY,
                    "note": "일판에 올렸다. 맡긴 일이 모두 끝나면 결과가 네게 온다 — 네 일을 끝내도 되고(그러면 결과가 왔을 때 앱이 너를 다시 부른다), 그 사이 다른 것을 해도 된다."}
        if name == "gxw_team_claim":
            t = self.task(a.get("task"))
            with self._lock:
                if t is None:
                    raise PermissionError("그런 일이 없다 — gxw_team_board로 번호를 볼 것")
                if t["state"] != "queued":
                    raise PermissionError(f"일 #{t['id']}은 이미 {STATE_KO.get(t['state'])}" + (f" — '{t['owner']}'이 맡았다" if t["owner"] else ""))
                if t["to"] and t["to"] != who:
                    raise PermissionError(f"일 #{t['id']}은 '{t['to']}' 앞으로 온 일이다 — 그 팀원에게 말할 것")
                t.update(state="running", owner=who, t0=time.time())
                self.claimed.setdefault(who, []).append(t["id"])
            return {"claimed": t["id"], "text": t["text"], "note": "네가 맡았다 — 끝나면 gxw_team_done {task, result}(안 하면 네 끝 보고가 결과가 된다)."}
        if name == "gxw_team_done":
            t = self.task(a.get("task"))
            with self._lock:
                if t is None or t["owner"] != who or t["state"] != "running":
                    raise PermissionError("네가 맡아 하는 중인 일이 아니다")
                if t["id"] == self.cur.get(who):
                    raise PermissionError("지금 맡은 일은 마지막 답이 곧 결과다 — 그냥 끝내면 된다")
                self._close(t, "failed" if a.get("failed") else "done", str(a.get("result") or "").strip() or "(결과 글 없음)")
                if t["id"] in self.claimed.get(who, []):
                    self.claimed[who].remove(t["id"])
            return {"done": t["id"]}
        if name == "gxw_team_lock":
            keys = [norm_resource(r) for r in (a.get("resources") or [])]
            bad = [r for r, k in zip(a.get("resources") or [], keys) if not k]
            if bad or not keys:
                raise PermissionError("모르는 자리: " + ", ".join(map(str, bad or ["(없음)"]))
                                      + " — factory · scene · design · line:N · main · 장치 이름(Y20)")
            sec = float(a.get("seconds") or 0) or float(a.get("minutes") or HOLD_DEFAULT / 60) * 60
            ids = self.acquire(who, keys, "hold", sec=sec, why=str(a.get("why") or ""), tool="gxw_team_lock", wait=min(float(a.get("wait") or 5), 60))
            return {"locked": [resource_label(k) for k in keys], "ids": ids, "seconds": int(max(1.0, min(sec, HOLD_MAX))),
                    "note": "끝나면 gxw_team_unlock — 안 풀어도 시간이 지나거나 네 일이 끝나면 풀린다."}
        if name == "gxw_team_unlock":
            keys = [norm_resource(r) for r in (a.get("resources") or [])] or None
            return {"released": self.release(who=who, keys=keys, kind="hold")}
        raise PermissionError(f"없는 팀 도구: {name}")

    # ---- 화면
    def _lease_view(self, spec=None) -> list[dict]:
        self._prune()
        now = time.time()
        return [{"id": x["id"], "key": x["key"], "label": resource_label(x["key"], spec), "who": x["who"], "kind": x["kind"],
                 "why": x["why"] or x["tool"], "left": max(0, int(x["until"] - now)), "sec": int(now - x["at"])} for x in self.leases]

    def _task_view(self, t: dict) -> dict:
        now = time.time()
        return {k: t[k] for k in ("id", "text", "frm", "to", "parent", "root", "kind", "state", "owner", "result", "runs")} | {"fixes": t.get("fixes", 0),
            "sec": int((t["t1"] or now) - t["t0"]) if t["t0"] else 0, "at": t["at"], "kids": [k["id"] for k in self.children(t)]}

    def board(self, me: str = "") -> dict:
        with self._lock:
            open_ = [self._task_view(t) for t in self.tasks if self.open_state(t)]
            done = [self._task_view(t) for t in self.tasks if not self.open_state(t)][-8:]
            for t in done:
                t["result"] = t["result"][:300]
            return {"me": me, "tasks": open_, "recent": done,
                    "members": [{"name": m["name"], "role": m["role"], "scope": m["scope"], "helper": bool(m.get("helper")),
                                 "state": getattr(self.agents.get(m["name"]), "state", "idle") if self.agents.get(m["name"]) else "idle",
                                 "task": self.cur.get(m["name"]) if self.running(m["name"]) else None} for m in self.everyone],
                    "leases": self._lease_view(self._spec()), "max_parallel": self.max_parallel}

    def view(self, since: int = 0, short: bool = False) -> dict:
        if short:
            return self.board()
        with self._lock:
            mem = []
            for m in self.everyone:
                a = self.agents.get(m["name"])
                log = getattr(a, "log", None) or []
                last = next((x for x in reversed(log) if x.get("kind") in ("tool", "say")), None)
                run = self.running(m["name"])
                mem.append({**m, "helper": bool(m.get("helper")), "state": getattr(a, "state", "idle") if a else "idle",
                            "sec": round(time.time() - a.t0) if a and getattr(a, "t0", None) else 0, "task": self.cur.get(m["name"]) if run else None,
                            "doing": ({"kind": last["kind"], "text": last["text"][:1500 if last["kind"] == "tool" else 200]} if last and run else None),
                            "calls": getattr(a, "calls", 0) if a else 0, "model": getattr(a, "model", "") if a else ""})
            since = int(since or 0)
            tasks = [self._task_view(t) for t in self.tasks[-40:]]
            for t in tasks:
                t["result"] = t["result"][:1500]
            return {"on": self.on, "members": mem, "tasks": tasks, "leases": self._lease_view(),
                    "msgs": [{**{k: x[k] for k in ("id", "at", "frm", "to", "kind", "task")}, "text": x.get("show") or x["text"]} for x in self.msgs if x["id"] > since],
                    "last": self.msgs[-1]["id"] if self.msgs else 0, "budget": self.budget, "max_parallel": self.max_parallel,
                    "running": self.n_running(), "busy": self.any_running() or any(t["state"] in ("queued", "waiting") for t in self.tasks)}


STATE_KO = {"queued": "기다림", "running": "하는 중", "waiting": "맡긴 결과 기다림", "done": "끝", "failed": "실패", "stopped": "멈춤"}

# MCP 도구(mcp_server.TOOLS에 붙는다) — (이름, 수준, 설명, props, required)
_S = {"type": "string"}
TEAM_TOOLS = [
    ("gxw_team_board", "read", "[AI 팀] 일판: 지금 열린 일(번호 · 상태 · 맡은 팀원 · 글) · 최근에 끝난 일 · 팀원마다 하는 일 · **누가 어떤 자리(공장 전체 · 장치 · 설계 줄 · 장면)를 잡고 있는지**. "
     "같은 일을 두 번 하지 않게 일을 시작할 때 먼저 본다.", {}, ()),
    ("gxw_team_status", "read", "[AI 팀] gxw_team_board와 같다(예전 이름).", {}, ()),
    ("gxw_team_task", "read", "[AI 팀] 일을 나눠 맡긴다 — 일판에 새 일을 올린다(to = 팀원 이름, 비우면 누구나: 쉬는 팀원이나 새 도우미가 맡는다). "
     "맡긴 일이 모두 끝나면 결과가 네게 오고, 네 일이 끝나 있었으면 앱이 너를 다시 불러 마무리하게 한다.",
     {"text": {"type": "string", "description": "무엇을 · 어디까지 · 끝나면 무엇을 숫자로 보고할지"}, "to": {"type": "string", "description": "팀원 이름 또는 비움(누구나)"}}, ("text",)),
    ("gxw_team_claim", "read", "[AI 팀] 일판에서 '기다림'인 일을 네가 맡는다(지금 하는 일과 같이 처리할 때). 다른 팀원이 먼저 맡았으면 거절된다.",
     {"task": {"type": "integer"}}, ("task",)),
    ("gxw_team_done", "read", "[AI 팀] gxw_team_claim으로 맡은 일을 끝냈다고 적는다(result = 결과 글 — 그 일을 시킨 쪽에게 보고로 간다).",
     {"task": {"type": "integer"}, "result": _S, "failed": {"type": "boolean", "default": False}}, ("task", "result")),
    ("gxw_team_lock", "read", "[AI 팀] 자리를 잠시 잡아 둔다(다른 팀원이 그 자리를 쓰는 도구를 부르면 기다렸다가 거절된다). resources: "
     "'factory'(공장 전체 — 지켜보는 시험 중 남이 처음부터 다시 돌리지 않게) · 'scene' · 'design' · 'line:12' · 'main'(본 흐름) · 장치 이름('Y20'). "
     "minutes(기본 5, 많아야 20) 지나거나 네 일이 끝나면 저절로 풀린다. 남이 잡고 있으면 wait초(기본 5) 기다린 뒤 누가 잡았는지 알려 준다.",
     {"resources": {"type": "array", "items": _S}, "minutes": {"type": "number", "default": 5}, "why": _S, "wait": {"type": "number", "default": 5}}, ("resources",)),
    ("gxw_team_unlock", "read", "[AI 팀] 잡아 둔 자리를 푼다(resources를 안 주면 모두).", {"resources": {"type": "array", "items": _S}}, ()),
    ("gxw_team_send", "read", "[AI 팀] 다른 팀원(또는 '사용자')에게 말을 보낸다. 그 팀원이 일하는 중이면 다음 도구 답 끝에 붙어 바로 읽히고, 쉬고 있으면 그 팀원의 일이 된다"
     "(답이 네게 보고로 옴 · 네 일은 그 답을 기다림). 알리기만 하려면 notify: true. to = '누구나'면 gxw_team_task와 같다.",
     {"to": {"type": "string", "description": "팀원 이름 · '사용자' · '누구나'"}, "text": _S, "notify": {"type": "boolean", "default": False}}, ("to", "text")),
    ("gxw_team_inbox", "read", "[AI 팀] 나에게 온 새 말(읽음으로 표시). wait = 새 말이 올 때까지 기다릴 초(최대 180).",
     {"wait": {"type": "number", "minimum": 0, "maximum": 180}}, ()),
    ("gxw_team_report", "read", "[AI 팀] 지금 하는 일을 시킨 쪽(사용자 또는 맡긴 팀원)에게 중간 보고. 끝 보고는 앱이 자동으로 보내니, 이것은 막혔을 때·중간 결과를 바로 알릴 때.",
     {"text": _S}, ("text",)),
]
