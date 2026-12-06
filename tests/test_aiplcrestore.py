"""AI가 시험하느라 세운 PLC는 AI 일이 끝나면 앱이 다시 RUN에 둔다."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_worksave import api  # noqa: E402,F401


class _Busy:
    def __init__(self):
        self.on = True

    def any_running(self):
        return self.on


def test_restore_after_ai(api):
    assert api.new_project("P", "LD X0\nOUT Y20\n")["ok"]
    api.plc_run(True)
    api.plc_run(False); api._ai_plc_mark()
    team = _Busy()
    api._team = team
    api._ai_plc_stop = time.time() - 10
    assert not api._ai_plc_restore() and not api._rt.running        # AI가 아직 일하는 중
    team.on = False
    api._manual = {"at": 1}
    assert not api._ai_plc_restore()                                 # 직접 위치 보정 중이면 그대로
    api._manual = None
    assert api._ai_plc_restore() and api._rt.running
    api.plc_run(False)                                               # 사용자가 세운 것은 건드리지 않는다
    assert not api._ai_plc_restore() and not api._rt.running


def test_reset_leaves_plc_running_unless_user_stopped(api, monkeypatch):
    assert api.new_project("P", "LD X0\nOUT Y20\n")["ok"]
    monkeypatch.setattr(api, "_fio_pid", lambda: None)
    monkeypatch.setattr(api, "_fio_scene_reset", lambda pid, **k: {"ok": False, "why": "시험"})
    api.plc_run(False); api._ai_plc_mark()                           # AI 시험이 세워 둔 채 리셋
    api._restart_by_screen(None, 0)
    assert api._rt.running
    api.plc_run(False)                                               # 사람이 세운 것은 그대로
    api._restart_by_screen(None, 0)
    assert not api._rt.running


def test_one_zone_waiting_while_factory_moves_is_not_a_stall(api, monkeypatch):
    assert api.new_project("P", "LD X0\nOUT Y20\n")["ok"]
    api.plc_run(True)
    monkeypatch.setattr(api, "_ladder_only", lambda: True)
    monkeypatch.setattr(api, "_ladder_steps", lambda: [("D200", "구역 2")])
    api._rt.plc.write("D200", 10)
    t0 = time.time()
    api._ladder_stalls(now=t0)

    class Rec:
        events = [(t0 + 100, "X10", True)]

        def stop(self):
            pass
    monkeypatch.setattr(api, "_rec", Rec())
    assert api._ladder_stalls(now=t0 + 120) == []                    # 다른 센서가 바뀌는 중 — 90초로는 '섰다'가 아니다
    Rec.events = [(t0 + 1, "X10", True)]
    assert api._ladder_stalls(now=t0 + 120)                           # 공장이 얼었다 — 섰다


def test_stop_reason_and_watchdog(api):
    assert api.new_project("P", "LD X0\nOUT Y20\n")["ok"]
    api.plc_run(True)
    assert api.stop_reason() is None
    api.plc_run(False); api._ai_plc_mark("AI가 설비를 하나씩 켜 보는 시험 중")
    w = api.stop_reason()
    assert w["kind"] == "need" and "필요해서" in w["title"] and "시험" in w["title"]
    api._ai_plc_stop = 0.0
    api._resetting = time.time()
    assert api.stop_reason()["kind"] == "fix"
    api._resetting = 0.0
    api._rt.stop_info = {"at": time.time() - 30, "who": "app.py:1 x"}
    w = api.stop_reason()
    assert w["kind"] == "unknown" and "app.py" in w["detail"]
    assert api._plc_watchdog() and api._rt.running                  # 까닭 없는 STOP은 20초 넘으면 RUN
    api.plc_run(False)
    assert api.stop_reason()["kind"] == "user"
    api._rt.stop_info = {"at": time.time() - 99}
    assert not api._plc_watchdog() and not api._rt.running           # 사람이 세운 것은 그대로


def test_restart_error_leaves_plc_running(api, monkeypatch):
    assert api.new_project("P", "LD X0\nOUT Y20\n")["ok"]
    api.plc_run(True)

    def boom():
        api._rt.running = False
        raise RuntimeError("화면 단추 오류")
    monkeypatch.setattr(api, "_qa_restart_impl", boom)
    r = api.qa_restart()
    assert r["ok"] and r["reset"] is False and "화면 단추 오류" in r["reset_error"] and api._rt.running


def test_scene_link_tool_finds_by_name(api, tmp_path):
    from test_factoryio import scene_xml
    a = tmp_path / "Wrong.factoryio"; a.write_text(scene_xml(), encoding="utf-8")
    proj = tmp_path / "proj"; proj.mkdir()
    b = proj / "twin_pj_2.factoryio"; b.write_text(scene_xml(), encoding="utf-8")
    assert api.new_project("P", "LD X0\nOUT Y20\n", str(a))["ok"]
    api._loaded.path = str(proj / "intel_twin.gxw")
    r = api._mcp.control.gxw_scene_link({"name": "twin_pj_2"})
    assert r["linked"] == str(b) and api._rt.mapping["scene"] == str(b)
