"""AI 팀 모드(aiteam.py): 가짜 AI로 — 메시지 오가기(지휘 → 팀원 → 보고 → 지휘 → 사용자) · 조작 권한 거절 · 설계 잠금 · 줄 통째 set 거절 ·
점검표로 새로 빠진 고침 알리기 · 도는 중인 팀원에게 온 말이 도구 답 끝에 붙기 · 공장 조작 전 다른 팀원에게 알림."""
import json
import threading
import time
from types import SimpleNamespace

import aiteam
import mcp_server


class FakeAgent:
    """start()에서 script(self)를 바로 돌리고 끝낸다(도는 중을 보려면 script가 hold를 기다린다)"""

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


def _setup(tmp_path, scripts, members=None, spec=None):
    state = {"spec": spec or {"lines": [{"name": "A", "steps": [{"name": "s1"}]}]}, "agents": []}
    api = SimpleNamespace(_settings=SimpleNamespace(get=lambda: {"mcp_level": "off"}), _agent=None,
                          _design=lambda: ("scene.factoryio", state["spec"]), agent_guide_text=lambda *a, **k: "", agent_note_text=lambda: "")
    mcp = mcp_server.McpServer(api, tmp_path, tmp_path)
    mcp.override_on("control")
    api._mcp = mcp

    def make(team, m, task, role):
        a = FakeAgent(team, m, task, role, scripts[m["name"]])
        state["agents"].append(a)
        return a

    team = aiteam.Team(api, members or aiteam.DEFAULT_MEMBERS, make, auto=False, base=tmp_path)
    api._team = team
    return api, mcp, team, state


def _text(r):
    return " ".join(c.get("text", "") for c in r["content"] if c.get("type") == "text")


def test_messages_go_lead_to_worker_and_reports_come_back(tmp_path):
    seen = {}

    def lead(a):
        if "보고" in a.task and "창고 →" in a.task:
            seen["lead2"] = a.task
            return "창고: 3팔레트 입고 확인"
        r = a.team.api._mcp.call("gxw_team_send", {"to": "창고", "text": "크레인 1 칸 번호를 확인해 줘"}, "지휘")
        assert not r["isError"], _text(r)
        return "창고에게 맡겼습니다"

    def wh(a):
        seen["wh"] = a.task
        assert "맡은 범위만" in a.role and "공장 조작 권한이 없다" in a.role
        return "크레인 1: 3팔레트 넣음, 서 있는 줄 0"

    api, mcp, team, st = _setup(tmp_path, {"지휘": lead, "창고": wh, "조작": lambda a: "", "조립·QC": lambda a: ""})
    team.user_says("창고 쪽 봐 줘")
    team.tick()                                                     # 지휘가 깨어 창고에게 보낸다 → 쉬던 창고가 그 말로 깨어난다
    assert [a.m["name"] for a in st["agents"]] == ["지휘", "창고"] and "창고 쪽 봐 줘" in st["agents"][0].task
    assert "크레인 1 칸 번호" in seen["wh"]
    team.tick()                                                     # 지휘 끝 → 사용자에게 · 창고 끝 → 지휘 함에 보고 → 지휘가 '보고가 왔다'로 다시 깨어난다
    assert "크레인 1: 3팔레트" in seen["lead2"]
    team.tick()
    to_user = [m for m in team.msgs if m["to"] == aiteam.USER]
    assert [m["text"] for m in to_user] == ["창고에게 맡겼습니다", "창고: 3팔레트 입고 확인"]
    kinds = [(m["frm"], m["to"], m["kind"]) for m in team.msgs]
    assert ("지휘", "창고", "msg") in kinds and ("창고", "지휘", "report") in kinds
    v = team.view(0)
    assert v["runs"] == 3 and {m["name"]: m["state"] for m in v["members"]}["창고"] == "done"


def test_message_to_running_member_is_appended_to_its_next_tool_answer(tmp_path):
    got = {}

    def ctl(a):
        a.team.post("지휘", "조작", "지금 원료 투입은 멈춰 둬", "msg")       # 도는 중에 온 말
        got["r"] = _text(a.team.api._mcp.call("gxw_team_status", {}, "조작"))
        return "ok"

    api, mcp, team, st = _setup(tmp_path, {"조작": ctl, "지휘": lambda a: "", "창고": lambda a: "", "조립·QC": lambda a: ""})
    team.post(aiteam.USER, "조작", "투입 봐 줘", "user")
    team.tick()
    assert "[팀 메시지" in got["r"] and "지금 원료 투입은 멈춰 둬" in got["r"]
    team.tick()
    assert not [a for a in st["agents"] if a.m["name"] == "조작"][1:]          # 이미 읽은 말로는 다시 깨우지 않는다


def test_control_tools_only_for_the_control_member_and_lead_does_not_fix(tmp_path):
    api, mcp, team, st = _setup(tmp_path, {})
    calls = []
    mcp.control.gxw_start = lambda a: calls.append("start") or {"ok": True}
    r = mcp.call("gxw_start", {}, "창고")
    assert r["isError"] and "공장 조작 권한" in _text(r) and "'조작'" in _text(r) and not calls
    r = mcp.call("gxw_force", {"device": "M900", "value": True}, "조립·QC")
    assert r["isError"] and not calls
    r = mcp.call("gxw_design_apply", {"ops": []}, "지휘")
    assert r["isError"] and "지휘는 직접 고치거나" in _text(r)
    team.agents["창고"] = SimpleNamespace(state="running", log=[], t0=time.time(), calls=0, model="", halt=lambda: None)
    r = mcp.call("gxw_start", {}, "조작")
    assert not r["isError"] and calls == ["start"]
    notes = [m for m in team.msgs if m["kind"] == "notice"]
    assert {m["to"] for m in notes} == {"창고", "지휘"} and "처음부터 다시" in notes[0]["text"]     # 도는 팀원 + 지휘에게 미리 알림
    assert not mcp.call("gxw_screenshot", {}, "창고")["content"][0]["text"].startswith("이 조작")   # 보기 도구는 거절하지 않는다(실패해도 권한 때문은 아님)
    r = mcp.call("gxw_start", {})                                    # 팀원이 아닌 호출(밖의 AI)은 예전 그대로
    assert not r["isError"] and calls == ["start", "start"]


def test_design_apply_is_locked_one_at_a_time(tmp_path):
    api, mcp, team, st = _setup(tmp_path, {})
    team.lock_wait = 0.3
    inside, go = threading.Event(), threading.Event()

    def slow(a):
        inside.set()
        go.wait(3)
        return {"applied": 1}

    mcp.control.gxw_design_apply = slow
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("a", mcp.call("gxw_design_apply", {"ops": [{"op": "set", "path": "lines.0.steps.0.name", "value": "x"}]}, "창고")))
    t.start()
    assert inside.wait(2)
    r = mcp.call("gxw_design_apply", {"ops": [{"op": "set", "path": "lines.0.steps.0.until", "value": {}}]}, "조립·QC")
    assert r["isError"] and "'창고'이 설계를 넣는 중" in _text(r)
    go.set()
    t.join(3)
    assert not out["a"]["isError"] and team.design_by == ""
    r = mcp.call("gxw_design_apply", {"ops": [{"op": "set", "path": "lines.0.steps.0.until", "value": {}}]}, "조립·QC")
    assert not r["isError"]                                          # 풀린 뒤에는 된다


def test_whole_line_set_is_refused_unless_asked(tmp_path):
    api, mcp, team, st = _setup(tmp_path, {})
    mcp.control.gxw_design_apply = lambda a: {"applied": len(a["ops"])}
    r = mcp.call("gxw_design_apply", {"ops": [{"op": "set", "path": "lines.3", "value": {"name": "예전 판"}}]}, "창고")
    assert r["isError"] and "통째로" in _text(r) and "lines.3" in _text(r)
    assert any(m["to"] == "지휘" and "통째로" in m["text"] for m in team.msgs)
    r = mcp.call("gxw_design_apply", {"ops": [{"op": "set", "path": "lines.3", "value": {}}], "whole_line": True}, "창고")
    assert not r["isError"]
    assert aiteam.whole_line_sets({"ops": [{"op": "set", "path": "lines.3.steps.2.until"}, {"op": "append", "path": "lines"}]}) == []


def test_must_keep_regression_is_reported_to_member_and_lead(tmp_path):
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "must_keep.py").write_text(
        "import json\n"
        "def check(spec):\n"
        "    t = json.dumps(spec, ensure_ascii=False)\n"
        "    return [('D1061' in t, '크레인 1 칸 번호 0 막기'), ('XA0' in t, 'Table 2 끝까지'), ('없는것' in t, '원래 없던 것')]\n", encoding="utf-8")
    api, mcp, team, st = _setup(tmp_path, {}, spec={"lines": [{"name": "A", "steps": [{"until": {"dev": "D1061"}}, {"until": {"dev": "XA0"}}]}]})

    def apply(a):                                                    # 다른 팀원의 고침(D1061)을 지워 버리는 고침
        st["spec"] = {"lines": [{"name": "A", "steps": [{"until": {"dev": "X1"}}, {"until": {"dev": "XA0"}}]}]}
        return {"applied": 1}

    mcp.control.gxw_design_apply = apply
    r = mcp.call("gxw_design_apply", {"ops": [{"op": "set", "path": "lines.0.steps.0.until", "value": {"dev": "X1"}}]}, "창고")
    t = _text(r)
    assert not r["isError"] and "꼭 남아야 할 고침이 빠졌다" in t and "크레인 1 칸 번호 0 막기" in t
    assert "원래 없던 것" not in t                                   # 넣기 전에도 없던 것은 알리지 않는다
    assert any(m["to"] == "지휘" and "크레인 1 칸 번호 0 막기" in m["text"] for m in team.msgs)


def test_budget_stops_endless_ping_pong(tmp_path):
    def bounce(to):
        return lambda a: (a.team.api._mcp.call("gxw_team_send", {"to": to, "text": "다시"}, a.m["name"]), "")[1]

    api, mcp, team, st = _setup(tmp_path, {"지휘": bounce("창고"), "창고": bounce("지휘"), "조작": lambda a: "", "조립·QC": lambda a: ""})
    team.budget = 5
    team.user_says("시작")
    for _ in range(30):
        team.tick()
    assert team.runs == 5 and any(m["frm"] == "앱" and m["to"] == aiteam.USER for m in team.msgs)


def test_members_are_cleaned_one_lead_one_controller():
    out = aiteam.clean_members([{"name": "A", "role": "worker", "control": True}, {"name": "B", "role": "lead", "control": True},
                                {"name": "C", "role": "lead", "control": True}, {"name": "A"}, {"name": ""}])
    assert [(m["name"], m["role"], m["control"]) for m in out] == [("A", "worker", True), ("B", "lead", False), ("C", "worker", False)]
    assert aiteam.check_members([{"name": "B", "role": "lead", "control": False, "scope": ""}])
    assert aiteam.clean_members([]) == aiteam.DEFAULT_MEMBERS


def test_team_tools_registered_and_refused_outside_team(tmp_path):
    names = {n for n, *_ in mcp_server.TOOLS}
    assert {"gxw_team_send", "gxw_team_inbox", "gxw_team_report", "gxw_team_status"} <= names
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
    api, mcp, team, st = _setup(tmp_path, {})
    threading.Timer(0.2, lambda: team.post("조작", "창고", "다시 돌렸어", "msg")).start()
    t0 = time.time()
    r = json.loads(_text(mcp.call("gxw_team_inbox", {"wait": 5}, "창고")))
    assert r["count"] == 1 and r["new"][0]["text"] == "다시 돌렸어" and time.time() - t0 < 3
