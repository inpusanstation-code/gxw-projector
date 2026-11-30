"""AI 팀 모드(aiteam.py) — 가짜 AI로: 요청 여럿이 동시에 · 누구나 조작 · 자리 잠금(공장 전체 · 장치 · 설계 줄) · 저절로 풀림 ·
설계 덮어쓰기 막기(compare-and-set) · 일판(가져가기 · 나눠 맡기기 → 결과 모아 마무리) · 줄 통째 set 거절 · 점검표 · 횟수 한도."""
import copy
import json
import threading
import time
from types import SimpleNamespace

import aiteam
import flowauto
import mcp_server


class FakeAgent:
    """start()에서 script(self)를 바로(같은 스레드) 돌리고 끝낸다"""

    def __init__(self, team, m, task, role, script):
        self.team, self.m, self.task, self.role, self.script = team, m, task, role, script
        self.state, self.summary, self.error, self.log, self.t0, self.calls, self.model = "starting", "", "", [], time.time(), 0, "fake"

    def start(self):
        self.state = "running"
        self.summary = self.script(self) or ""
        if self.state == "running":
            self.state = "done"

    def halt(self):
        self.state = "stopped"


class ThreadAgent(FakeAgent):
    """진짜 AI처럼 따로 도는 가짜"""

    def start(self):
        self.state = "running"

        def run():
            try:
                self.summary = self.script(self) or ""
                if self.state == "running":
                    self.state = "done"
            except Exception as e:  # noqa: BLE001
                self.state, self.error = "failed", str(e)
        self.th = threading.Thread(target=run, daemon=True)
        self.th.start()


SPEC = {"steps": [{"name": "본 1"}], "lines": [{"name": "A", "steps": [{"name": "a1"}]}, {"name": "B", "steps": [{"name": "b1"}]}]}


def _setup(tmp_path, scripts=None, members=None, spec=None, threaded=False, max_parallel=4):
    state = {"spec": copy.deepcopy(spec or SPEC), "agents": []}
    api = SimpleNamespace(_settings=SimpleNamespace(get=lambda: {"mcp_level": "off"}), _agent=None,
                          _design=lambda: ("scene.factoryio", state["spec"]), agent_guide_text=lambda *a, **k: "", agent_note_text=lambda: "")
    mcp = mcp_server.McpServer(api, tmp_path, tmp_path)
    mcp.override_on("control")
    api._mcp = mcp
    scripts = scripts or {}

    def make(team, m, task, role):
        cls = ThreadAgent if threaded else FakeAgent
        a = cls(team, m, task, role, scripts.get(m["name"]) or scripts.get("*") or (lambda a: "ok"))
        state["agents"].append(a)
        return a

    team = aiteam.Team(api, members or aiteam.DEFAULT_MEMBERS, make, auto=False, base=tmp_path, max_parallel=max_parallel)
    team.lock_wait = 0.3
    api._team = team

    def apply(a):
        state["spec"] = flowauto.apply_ops(state["spec"], a["ops"])
        if state.get("slow"):
            state["inside"].set()
            state["go"].wait(3)
        return {"applied": len(a["ops"])}

    mcp.control.gxw_design_apply = apply
    mcp.control.gxw_design_get = lambda a: copy.deepcopy(state["spec"])
    calls = state["calls"] = []
    mcp.control.gxw_start = lambda a: calls.append("start") or {"ok": True}
    mcp.control.gxw_force = lambda a: calls.append(("force", a.get("device"))) or {"ok": True}
    return api, mcp, team, state


def _text(r):
    return " ".join(c.get("text", "") for c in r["content"] if c.get("type") == "text")


def _set(path, value):
    return {"ops": [{"op": "set", "path": path, "value": value}]}


def _busy(team, name):                                             # 잠금 시험용 — 그 팀원이 일하는 중인 것처럼
    team.agents[name] = SimpleNamespace(state="running", log=[], t0=time.time(), calls=0, model="", halt=lambda: None)


def test_two_user_requests_run_at_the_same_time_on_two_members(tmp_path):
    go, seen, together = threading.Event(), {}, threading.Event()

    def work(a):
        seen[a.m["name"]] = a.task
        if len(seen) >= 2:
            together.set()
        assert together.wait(3)                                     # 둘이 동시에 돌고 있어야 지나간다
        go.wait(3)
        return f"{a.m['name']}: 끝 — 서 있는 줄 0"

    api, mcp, team, st = _setup(tmp_path, {"*": work}, threaded=True)
    team.user_says("창고 크레인 2가 칸에 못 넣는다, 고쳐 줘")
    team.user_says("조립 스테이션 뚜껑이 비뚤게 놓인다")
    team.tick()
    assert team.n_running() == 2
    assert set(seen) == {"창고", "조립·QC"}                         # 범위가 맞는 팀원에게(역할은 '잘 맞는 일')
    assert "일 #1" in seen["창고"] and "일 #2" in seen["조립·QC"]
    team.user_says("Factory IO 원료 투입 간격 봐 줘")                  # 둘이 일하는 중에도 더 보낼 수 있다
    team.tick()
    assert team.n_running() == 3
    go.set()
    for a in st["agents"]:
        a.th.join(3)
    team.tick()
    v = team.view(0)
    assert [t["state"] for t in v["tasks"]] == ["done", "done", "done"]
    rep = [m for m in team.msgs if m["to"] == aiteam.USER and m["kind"] == "report"]
    assert {m["task"] for m in rep} == {1, 2, 3} and all(m["text"].endswith("서 있는 줄 0") for m in rep)


def test_max_parallel_caps_and_spawns_helpers(tmp_path):
    go = threading.Event()
    api, mcp, team, st = _setup(tmp_path, {"*": lambda a: (go.wait(3), "ok")[1]}, members=[{"name": "혼자", "scope": ""}], threaded=True, max_parallel=2)
    for i in range(3):
        team.user_says(f"일 {i}")
    team.tick()
    assert team.n_running() == 2 and [h["name"] for h in team.helpers] == ["팀원 1"]   # 모자라면 도우미 · 최대 2
    assert [t["state"] for t in team.tasks] == ["running", "running", "queued"]
    go.set()
    for a in st["agents"]:
        a.th.join(3)
    team.tick()
    assert team.tasks[2]["state"] == "running"
    team.tasks[2]["state"] and st["agents"][-1].th.join(3)
    team.tick()
    assert [t["state"] for t in team.tasks] == ["done"] * 3


def test_any_member_can_operate_the_factory_and_others_are_told(tmp_path):
    api, mcp, team, st = _setup(tmp_path)
    _busy(team, "조립·QC")
    r = mcp.call("gxw_start", {}, "창고")                             # 조작 권한 없이도 누구나
    assert not r["isError"] and st["calls"] == ["start"]
    r = mcp.call("gxw_force", {"device": "M900", "value": True}, "조율")
    assert not r["isError"] and ("force", "M900") in st["calls"]
    notes = [m for m in team.msgs if m["kind"] == "notice" and m["to"] == "조립·QC"]
    assert notes and "처음부터 다시" in notes[0]["text"]               # 일하는 팀원에게 미리 알림
    assert team.leases == []                                         # 도구를 부르는 동안만 잡고 푼다
    assert not mcp.call("gxw_start", {})["isError"]                  # 팀원이 아닌 호출(밖의 AI)은 예전 그대로


def test_whole_factory_restart_waits_for_and_names_the_holder(tmp_path):
    api, mcp, team, st = _setup(tmp_path)
    r = json.loads(_text(mcp.call("gxw_team_lock", {"resources": ["factory"], "minutes": 3, "why": "크레인 2 지켜보는 중"}, "창고")))
    assert r["locked"]
    t0 = time.time()
    r = mcp.call("gxw_start", {}, "조작")
    t = _text(r)
    assert r["isError"] and "'창고'" in t and "공장 전체" in t and "크레인 2 지켜보는 중" in t and "gxw_team_send" in t
    assert time.time() - t0 >= 0.25 and st["calls"] == []            # 잠깐 기다렸다가 거절
    r = mcp.call("gxw_force", {"device": "Y20", "value": True}, "조립·QC")
    assert r["isError"] and "'창고'" in _text(r)                     # 공장 전체를 잡으면 장치 하나도 기다린다
    assert not mcp.call("gxw_start", {}, "창고")["isError"]          # 잡은 본인은 된다
    mcp.call("gxw_team_unlock", {}, "창고")
    assert not mcp.call("gxw_start", {}, "조작")["isError"]


def test_device_lease_is_per_device(tmp_path):
    api, mcp, team, st = _setup(tmp_path)
    mcp.call("gxw_team_lock", {"resources": ["Y20"], "why": "푸셔 시험"}, "조립·QC")
    r = mcp.call("gxw_force", {"device": "y20", "value": False}, "창고")
    assert r["isError"] and "장치 Y20" in _text(r) and "'조립·QC'" in _text(r)
    assert not mcp.call("gxw_force", {"device": "Y21", "value": True}, "창고")["isError"]
    r = mcp.call("gxw_start", {}, "창고")                             # 남이 장치를 잡고 있으면 공장 전체 조작도 기다린다
    assert r["isError"] and "푸셔 시험" in _text(r)


def test_leases_expire_by_themselves(tmp_path):
    api, mcp, team, st = _setup(tmp_path)
    r = json.loads(_text(mcp.call("gxw_team_lock", {"resources": ["factory"], "minutes": 0.01}, "창고")))
    assert r["seconds"] == 1
    assert mcp.call("gxw_start", {}, "조작")["isError"]
    time.sleep(1.1)
    assert not mcp.call("gxw_start", {}, "조작")["isError"]
    assert team.view(0)["leases"] == []


def test_holds_are_released_when_the_members_run_ends(tmp_path):
    def wh(a):
        a.team.api._mcp.call("gxw_team_lock", {"resources": ["line:1"]}, "창고")
        assert a.team.view(0)["leases"][0]["who"] == "창고"
        return "끝"

    api, mcp, team, st = _setup(tmp_path, {"창고": wh})
    team.user_says("창고 봐 줘", "창고")
    team.tick()
    team.tick()
    assert team.leases == []


def test_two_members_writing_different_design_lines_both_succeed(tmp_path):
    api, mcp, team, st = _setup(tmp_path)
    st.update(slow=True, inside=threading.Event(), go=threading.Event())
    out = {}
    th = threading.Thread(target=lambda: out.setdefault("a", mcp.call("gxw_design_apply", _set("lines.0.steps.0.name", "창고가 고침"), "창고")))
    th.start()
    assert st["inside"].wait(2)
    st["slow"] = False
    res = {}
    th2 = threading.Thread(target=lambda: res.setdefault("b", mcp.call("gxw_design_apply", _set("lines.1.steps.0.name", "QC가 고침"), "조립·QC")))
    th2.start()                                                     # 다른 줄 — 넣기 차례만 기다렸다가 된다
    time.sleep(0.5)
    st["go"].set()
    th.join(3)
    th2.join(5)
    assert not out["a"]["isError"] and not res["b"]["isError"], (_text(out["a"]), _text(res["b"]))
    assert [ln["steps"][0]["name"] for ln in st["spec"]["lines"]] == ["창고가 고침", "QC가 고침"]


def test_same_design_line_waits_then_refuses_naming_the_holder(tmp_path):
    api, mcp, team, st = _setup(tmp_path)
    st.update(slow=True, inside=threading.Event(), go=threading.Event())
    out = {}
    th = threading.Thread(target=lambda: out.setdefault("a", mcp.call("gxw_design_apply", _set("lines.0.steps.0.name", "x"), "창고")))
    th.start()
    assert st["inside"].wait(2)
    r = mcp.call("gxw_design_apply", _set("lines.0.steps.0.until", {"time": 1}), "조립·QC")
    assert r["isError"] and "'창고'" in _text(r) and "설계 줄 0 'A'" in _text(r)
    st["go"].set()
    th.join(3)
    assert not out["a"]["isError"]
    mcp.call("gxw_team_lock", {"resources": ["줄 1"], "why": "B 줄 다시 짜는 중"}, "창고")
    r = mcp.call("gxw_design_apply", _set("lines.1.steps.0.name", "y"), "조립·QC")
    assert r["isError"] and "B 줄 다시 짜는 중" in _text(r)
    r = mcp.call("gxw_design_apply", {"ops": [{"op": "set", "path": "always_on", "value": []}], "whole_line": True}, "조립·QC")
    assert not r["isError"]                                          # 다른 자리는 된다


def test_stale_write_over_another_members_change_is_refused(tmp_path):
    api, mcp, team, st = _setup(tmp_path)
    for who in ("창고", "조립·QC"):
        mcp.call("gxw_design_get", {}, who)                          # 둘 다 같은 설계를 읽음
    assert not mcp.call("gxw_design_apply", _set("lines.0.steps.0.name", "창고 판"), "창고")["isError"]
    r = mcp.call("gxw_design_apply", _set("lines.0.steps.0.name", "QC 판"), "조립·QC")
    assert r["isError"] and "'창고'" in _text(r) and "gxw_design_get으로 다시 읽고" in _text(r)
    assert st["spec"]["lines"][0]["steps"][0]["name"] == "창고 판"   # 덮어쓰지 않았다
    assert not mcp.call("gxw_design_apply", _set("lines.1.steps.0.name", "QC 판"), "조립·QC")["isError"]   # 안 바뀐 줄은 된다
    assert not mcp.call("gxw_design_apply", _set("lines.0.steps.0.until", {"time": 2}), "창고")["isError"]   # 제가 바꾼 줄은 이어서
    mcp.call("gxw_design_get", {}, "조립·QC")
    assert not mcp.call("gxw_design_apply", _set("lines.0.steps.0.name", "QC 판"), "조립·QC")["isError"]  # 다시 읽은 뒤에는 된다


def test_task_board_claim_prevents_double_pickup(tmp_path):
    api, mcp, team, st = _setup(tmp_path)
    t = team.new_task("Table 2 비틀림 원인", aiteam.USER)
    _busy(team, "창고")
    _busy(team, "조작")
    b = json.loads(_text(mcp.call("gxw_team_board", {}, "창고")))
    assert [x["id"] for x in b["tasks"]] == [t["id"]] and b["tasks"][0]["state"] == "queued"
    assert not mcp.call("gxw_team_claim", {"task": t["id"]}, "창고")["isError"]
    r = mcp.call("gxw_team_claim", {"task": t["id"]}, "조작")
    assert r["isError"] and "'창고'" in _text(r)
    team.tick()
    assert all(a.m["name"] != "조립·QC" or "Table 2" not in a.task for a in st["agents"])    # 가져간 일은 다시 나눠 주지 않는다
    r = mcp.call("gxw_team_done", {"task": t["id"], "result": "Table 2 쉬는 자세 대기 넣음"}, "창고")
    assert not r["isError"] and team.task(t["id"])["state"] == "done"
    assert any(m["to"] == aiteam.USER and m["task"] == t["id"] and "쉬는 자세" in m["text"] for m in team.msgs)


def test_split_request_runs_in_parallel_and_comes_back_to_finish(tmp_path):
    done = {}

    def coord(a):
        if "결과가 모두 왔다" in a.task:
            done["resume"] = a.task
            return "모두 끝: 창고 3팔레트 · QC 0 불량"
        for txt, to in (("창고 입고 확인 — 팔레트 수로 보고", "창고"), ("QC 불량 수 세기", "")):
            r = a.team.api._mcp.call("gxw_team_task", {"text": txt, "to": to}, "조율")
            assert not r["isError"], _text(r)
        return "나눠 맡겼다"

    scripts = {"조율": coord, "창고": lambda a: "창고: 3팔레트", "조립·QC": lambda a: "QC: 불량 0", "조작": lambda a: "?"}
    api, mcp, team, st = _setup(tmp_path, scripts)
    team.user_says("창고와 QC를 같이 점검하고 결과를 숫자로 모아 줘.\n창고는 입고 수.\nQC는 불량 수.")
    team.tick()                                                      # 큰 요청 → 조율이 나눠 맡김 → 자기 일은 '기다림'
    assert team.task(1)["owner"] == "조율"
    team.tick()
    assert team.task(1)["state"] == "waiting" and {t["owner"] for t in team.tasks[1:]} == {"창고", "조립·QC"}
    team.tick()
    team.tick()
    assert "창고: 3팔레트" in done["resume"] and "QC: 불량 0" in done["resume"]
    assert team.task(1)["state"] == "done"
    final = [m for m in team.msgs if m["to"] == aiteam.USER and m["kind"] == "report"]
    assert [m["text"] for m in final] == ["모두 끝: 창고 3팔레트 · QC 0 불량"]   # 팀원 결과는 맡긴 조율에게 — 사용자에게는 마무리 하나
    assert {(m["frm"], m["to"]) for m in team.msgs if m["kind"] == "report"} >= {("창고", "조율"), ("조립·QC", "조율")}


def test_user_message_to_working_member_is_appended_and_idle_member_gets_a_task(tmp_path):
    got = {}

    def ctl(a):
        a.team.user_says("원료 투입은 멈춰 둬", "조작")                  # 일하는 중에 사용자가 그 팀원에게
        got["r"] = _text(a.team.api._mcp.call("gxw_team_board", {}, "조작"))
        return "ok"

    api, mcp, team, st = _setup(tmp_path, {"조작": ctl})
    team.user_says("투입 봐 줘", "조작")
    team.tick()
    assert "[팀 메시지" in got["r"] and "원료 투입은 멈춰 둬" in got["r"]
    assert team.task(1)["notes"] == ["원료 투입은 멈춰 둬"] and len(team.tasks) == 1
    team.user_says("창고 봐 줘", "창고")
    assert team.tasks[-1]["to"] == "창고"


def test_message_to_idle_member_becomes_its_task_and_the_answer_returns(tmp_path):
    seen = {}

    def a1(a):
        if "결과가 모두 왔다" in a.task:
            seen["back"] = a.task
            return "확인함"
        r = json.loads(_text(a.team.api._mcp.call("gxw_team_send", {"to": "창고", "text": "크레인 1 칸 번호 알려 줘"}, "조작")))
        assert r["task"]
        return "물어봄"

    api, mcp, team, st = _setup(tmp_path, {"조작": a1, "창고": lambda a: "칸 7번"})
    team.user_says("투입 봐 줘", "조작")
    for _ in range(4):
        team.tick()
    assert "칸 7번" in seen["back"] and team.task(1)["state"] == "done"


def test_whole_line_set_is_refused_unless_asked(tmp_path):
    api, mcp, team, st = _setup(tmp_path)
    r = mcp.call("gxw_design_apply", _set("lines.1", {"name": "예전 판", "steps": []}), "창고")
    assert r["isError"] and "통째로" in _text(r) and "lines.1" in _text(r)
    assert any(m["to"] == aiteam.USER and "통째로" in m["text"] for m in team.msgs)
    r = mcp.call("gxw_design_apply", {**_set("lines.1", {"name": "B", "steps": []}), "whole_line": True}, "창고")
    assert not r["isError"]
    assert aiteam.whole_line_sets({"ops": [{"op": "set", "path": "lines.3.steps.2.until"}, {"op": "append", "path": "lines"}]}) == []


def test_resource_keys():
    k = aiteam.design_keys
    assert k([{"op": "set", "path": "lines.12.steps.3.until"}]) == ["line:12"]
    assert k([{"op": "set", "path": "steps.0.outs"}]) == ["line:main"]
    assert k([{"op": "append", "path": "lines", "value": {}}]) == ["lines+"]
    assert k([{"op": "insert", "path": "lines", "index": 2}]) == ["design"] and k([{"op": "remove", "path": "lines.2"}]) == ["design"]
    assert k([{"op": "set", "path": "ui.step_only"}]) == ["top:ui.step_only"]
    r = aiteam.resources
    assert r("gxw_fio_refresh", {}) == ["factory", "scene"] and r("gxw_force", {}) == ["factory"] and r("gxw_pulse", {"device": "y20"}) == ["dev:Y20"]
    assert r("gxw_screenshot", {}) == [] and r("gxw_watch", {}) == [] and r("gxw_watch", {"stop_plc": True}) == ["factory"]
    assert r("gxw_shared", {"apply": True}) == ["design"] and r("gxw_shared", {}) == []
    assert aiteam.conflicts("design", "line:3") and aiteam.conflicts("factory", "dev:Y1") and not aiteam.conflicts("line:1", "line:2")
    assert [aiteam.norm_resource(x) for x in ("공장", "lines.4", "줄 5", "본 흐름", "Y20", "dev:x3", "???")] == \
        ["factory", "line:4", "line:5", "line:main", "dev:Y20", "dev:X3", ""]


def test_must_keep_regression_is_reported(tmp_path):
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "must_keep.py").write_text(
        "import json\n"
        "def check(spec):\n"
        "    t = json.dumps(spec, ensure_ascii=False)\n"
        "    return [('D1061' in t, '크레인 1 칸 번호 0 막기'), ('XA0' in t, 'Table 2 끝까지'), ('없는것' in t, '원래 없던 것')]\n", encoding="utf-8")
    spec = {"lines": [{"name": "A", "steps": [{"until": {"dev": "D1061"}}, {"until": {"dev": "XA0"}}]}]}
    api, mcp, team, st = _setup(tmp_path, spec=spec)
    r = mcp.call("gxw_design_apply", _set("lines.0.steps.0.until", {"dev": "X1"}), "창고")
    t = _text(r)
    assert not r["isError"] and "꼭 남아야 할 고침이 빠졌다" in t and "크레인 1 칸 번호 0 막기" in t
    assert "원래 없던 것" not in t
    assert any(m["to"] == aiteam.USER and "크레인 1 칸 번호 0 막기" in m["text"] for m in team.msgs)


def test_budget_stops_endless_ping_pong(tmp_path):
    def bounce(to):
        return lambda a: (a.team.api._mcp.call("gxw_team_send", {"to": to, "text": "다시"}, a.m["name"]), "")[1]

    api, mcp, team, st = _setup(tmp_path, {"조율": bounce("창고"), "창고": bounce("조율")})
    team.budget = 5
    team.user_says("시작", "조율")
    for _ in range(30):
        team.tick()
    assert team.task(1)["runs"] <= 5 and any(m["to"] == aiteam.USER and "더 깨우지 않습니다" in m["text"] for m in team.msgs)


def test_stop_one_task_and_whole_team(tmp_path):
    api, mcp, team, st = _setup(tmp_path, max_parallel=1)
    team.user_says("하나")
    team.user_says("둘")
    assert team.stop_one("#2") and team.task(2)["state"] == "stopped"
    team.stop()
    assert team.task(1)["state"] == "stopped" and not team.on


def test_members_are_cleaned():
    out = aiteam.clean_members([{"name": "A", "role": "worker", "control": True}, {"name": "B", "role": "lead"},
                                {"name": "C", "role": "coord"}, {"name": "A"}, {"name": ""}, {"name": aiteam.ANY}])
    assert [(m["name"], m["role"]) for m in out] == [("A", "worker"), ("B", "coord"), ("C", "coord")]
    assert aiteam.check_members([]) and not aiteam.check_members(out)
    assert aiteam.clean_members([]) == aiteam.DEFAULT_MEMBERS
    assert aiteam.clean_max("x") == aiteam.DEFAULT_MAX and aiteam.clean_max(99) == 8 and aiteam.clean_max(0) == aiteam.DEFAULT_MAX


def test_role_text_says_everyone_can_operate():
    m = aiteam.DEFAULT_MEMBERS
    t = aiteam.role_text(m[1], m)
    assert "공장 조작" in t and "gxw_team_lock" in t and "gxw_team_board" in t and "벽이 아니다" in t
    assert "조율도" in aiteam.role_text(m[0], m) and "조율도" not in t


def test_team_tools_registered_and_refused_outside_team(tmp_path):
    names = {n for n, *_ in mcp_server.TOOLS}
    assert {"gxw_team_send", "gxw_team_inbox", "gxw_team_report", "gxw_team_status", "gxw_team_board", "gxw_team_task",
            "gxw_team_claim", "gxw_team_done", "gxw_team_lock", "gxw_team_unlock"} <= names
    api = SimpleNamespace(_settings=SimpleNamespace(get=lambda: {"mcp_level": "read"}), _agent=None, _team=None, agent_note_text=lambda: "", agent_guide_text=lambda *a: "")
    r = mcp_server.McpServer(api, tmp_path, tmp_path).call("gxw_team_send", {"to": "x", "text": "y"}, "창고")
    assert r["isError"] and "AI 팀" in _text(r)
    assert mcp_server._member_of("/mcp?member=%EC%B0%BD%EA%B3%A0") == "창고" and mcp_server._member_of("/mcp") == ""


def test_override_is_kept_until_last_agent_ends(tmp_path):
    api = SimpleNamespace(_settings=SimpleNamespace(get=lambda: {"mcp_level": "off"}))
    mcp = mcp_server.McpServer(api, tmp_path, tmp_path)
    mcp.override_on("control")
    mcp.override_on("control")
    mcp.override_off()
    assert mcp.level == "control"
    mcp.override_off()
    assert mcp.level == "off"


def test_inbox_wait_returns_when_message_arrives(tmp_path):
    api, mcp, team, st = _setup(tmp_path)
    threading.Timer(0.2, lambda: team.post("조작", "창고", "다시 돌렸어", "msg")).start()
    t0 = time.time()
    r = json.loads(_text(mcp.call("gxw_team_inbox", {"wait": 5}, "창고")))
    assert r["count"] == 1 and r["new"][0]["text"] == "다시 돌렸어" and time.time() - t0 < 3
