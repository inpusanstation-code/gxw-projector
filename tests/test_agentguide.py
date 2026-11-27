"""앱의 안내: 공장이 엉켰거나 수정을 넣고 다시 돌리지 않으면 AI에게 '다시 시작하라'를 붙여 준다"""
from types import SimpleNamespace

import app
import qaagent


def _api():
    log = []
    agent = SimpleNamespace(state="running", log=log, _add=lambda k, t: log.append((k, t)))
    return SimpleNamespace(_agent=agent, _guide=None, GUIDE_CHANGE=app.Api.GUIDE_CHANGE, GUIDE_MESS=app.Api.GUIDE_MESS, qa_state=lambda: {"lines": []}), log


def guide(api, name, now, args=None, state=None):
    return app.Api.agent_guide_text(api, name, args, now=now, state=state)


def test_unverified_fix_gets_a_restart_hint_and_start_clears_it():
    api, log = _api()
    assert guide(api, "gxw_flow_state", 1000) == ""
    assert guide(api, "gxw_design_apply", 1010, {"ops": [1]}) == ""
    assert guide(api, "gxw_screenshot", 1100) == ""                               # 아직 2분이 안 됐다
    h = guide(api, "gxw_screenshot", 1200)
    assert "[앱의 안내 — 다시 시작]" in h and "처음부터 다시 돌려 확인하지 않았다" in h and "gxw_start" in h and log
    assert guide(api, "gxw_burst", 1260) == ""                                    # 3분에 한 번만
    assert guide(api, "gxw_start", 1300) == "" and guide(api, "gxw_watch", 1700) == ""      # 다시 시작했으면 처음으로


def test_tangled_factory_and_too_much_poking():
    api, _ = _api()
    st = {"lines": [{"name": f"줄{n}", "k": 2, "secs": 90, "wait": {"type": "on"}, "done": 0} for n in range(3)] + [{"name": "시간 대기", "k": 1, "secs": 300, "wait": {"type": "time"}}]}
    assert guide(api, "gxw_flow_state", 2000, state=st) == ""                      # 시작한 지 3분이 안 됐다
    h = guide(api, "gxw_flow_state", 2200, state=st)
    assert "줄 3개가 1분 넘게 서 있다" in h and "엉켰다" in h
    api2, _ = _api()
    for k in range(6):
        out = guide(api2, "gxw_pulse", 3000 + k, state={"lines": []})
    assert "손으로 건드린 것" in out
    api3, _ = _api()
    assert guide(api3, "gxw_align", 4000, {}) == "" and api3._guide["change"] == 0.0         # 보기만 한 것은 수정이 아니다
    assert guide(api3, "gxw_align", 4001, {"apply": True}) == "" and api3._guide["change"] == 4001
    assert guide(SimpleNamespace(_agent=None, _guide=None), "gxw_start", 1) == ""            # AI가 일하는 중이 아니면 아무것도 안 한다
    assert "[수습하지 말고 다시 시작" in qaagent.PLAYBOOK


def test_looking_at_the_same_jam_again_and_again_is_told_to_fix():
    """고친 것 없이 같은 막힘을 보기만 되풀이하면 네 번째에 '그만 보고 고칠 것'(사용자: "개선의 여지가 없는 상황에서 그냥 계속 넋놓고 지켜 보는데")"""
    api, log = _api()
    jam = {"lines": [{"name": "Lid line 2", "k": 6, "n": 16, "secs": 80, "wait": {"type": "on", "dev": "X6C"}}]}
    out = [guide(api, n, 100 + 10 * i, state=jam) for i, n in enumerate(["gxw_watch", "gxw_burst", "gxw_watch", "gxw_screenshot"])]
    assert out[:3] == ["", "", ""] and "그만 보고 고칠 것" in out[3] and "Lid line 2" in out[3]
    assert any("같은 막힘" in t for _k, t in log)
    assert guide(api, "gxw_watch", 150, state=jam) == ""                                     # 1분에 한 번만
    assert guide(api, "gxw_design_apply", 160, {"ops": [1]}, state=jam) == ""                # 고치면 처음부터 다시 센다
    assert [guide(api, "gxw_watch", 170 + i, state=jam) for i in range(3)] == ["", "", ""]


def test_hopeless_watch_returns_at_once():
    """움직이는 줄이 하나도 없으면(모두 센서를 기다리며 서 있고 센서도 조용) 지켜보는 도구가 곧바로 돌아온다 · 기다리는 센서에 부품이 못 닿을 때도"""
    import time
    import agenttools
    T = getattr(agenttools, "AgentTools", None) or next(v for v in vars(agenttools).values() if isinstance(v, type) and hasattr(v, "_hopeless"))
    me = SimpleNamespace(api=SimpleNamespace(_rec=SimpleNamespace(events=[(time.time() - 40, "X3", 1)])))
    stuck = {"ok": True, "lines": [{"name": "A", "k": 2, "n": 5, "secs": 50, "step": "s", "wait": {"type": "on", "dev": "X9"}}, {"name": "쉼", "k": 0, "n": 3}]}
    assert "움직이는 줄이 하나도 없다" in T._hopeless(me, stuck, 15.0)
    assert "닿지 못하고" in T._hopeless(me, stuck, 15.0, "X9")
    moving = {"ok": True, "lines": stuck["lines"] + [{"name": "B", "k": 1, "n": 4, "secs": 2, "wait": {"type": "on", "dev": "X1"}}]}
    assert T._hopeless(me, moving, 15.0) == ""
    me.api._rec.events.append((time.time() - 3, "X7", 1))                                    # 방금 센서가 바뀌었다 = 아직 움직인다
    assert T._hopeless(me, stuck, 15.0) == ""
