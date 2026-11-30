"""PLC 시간 배율: Factory IO를 4배속으로 돌릴 때 타이머도 4배 빨리(공장의 시간으로) 간다."""
import time

from gxw_ladder.ilcsv import parse_il_text
from gxw_ladder.plc import PLC


def _run(scale: float) -> float:
    plc = PLC(parse_il_text("LD X0\nOUT T0 K10\nLD T0\nOUT Y0\nEND\n"))      # 1초 타이머
    plc.time_scale = scale
    plc.write("X0", 1)
    plc.scan()
    t0 = time.monotonic()
    while not plc.read("Y0") and time.monotonic() - t0 < 3:
        time.sleep(0.005)
        plc.scan()
    return time.monotonic() - t0


def test_timer_follows_time_scale():
    assert 0.9 <= _run(1.0) < 1.3
    assert 0.2 <= _run(4.0) < 0.4
