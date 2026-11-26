"""[멈추기]가 진짜로 멈춘다 — .cmd 중계 밑의 진짜 프로세스까지(프로세스 나무째), 상태는 곧바로 '멈춤'"""
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import qaagent  # noqa: E402


@pytest.mark.skipif(os.name != "nt", reason="Windows의 .cmd 중계 경우")
def test_halt_kills_the_whole_tree_and_stops_at_once(tmp_path):
    marker = tmp_path / "alive.txt"
    child = f'import time,pathlib\np=pathlib.Path(r"{marker}")\nfor i in range(600):\n    p.write_text(str(i)); print(i, flush=True); time.sleep(0.1)'
    script = tmp_path / "child.py"
    script.write_text(child, encoding="utf-8")
    a = qaagent.Agent(None, "x", 1)
    a.proc = subprocess.Popen(["cmd", "/c", sys.executable, str(script)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)   # 중계(cmd) 밑에 진짜 일꾼
    a.state = "running"
    time.sleep(1.5)
    assert marker.exists()
    a.halt()
    assert a.state == "stopped"                                     # 화면·위치 보정이 곧바로 풀린다
    time.sleep(1.0)
    before = marker.read_text()
    time.sleep(1.0)
    assert marker.read_text() == before                             # 밑의 일꾼도 멈췄다(예전 p.kill()은 cmd만 죽여 계속 돌았다)
    assert a.proc.poll() is not None


def test_manual_fix_halts_the_running_agent_itself():
    """직접 위치 보정·설비 옮기기는 하던 AI를 앱이 멈춘다(사용자가 [멈추기]를 따로 누르지 않게)"""
    import types
    import app

    class Fake:
        state = "running"
        halted = 0

        def halt(self):
            self.halted += 1

    a = Fake()
    me = types.SimpleNamespace(_agent=a)
    assert app.Api._halt_agent(me) is True
    assert a.halted == 1 and a.state == "stopped"
    assert app.Api._halt_agent(me) is False and a.halted == 1
    assert app.Api._halt_agent(types.SimpleNamespace()) is False
