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
