"""프로그램을 바꿔 끼운 직후 헛 펄스가 나지 않는지 (Api._swap_program → plc.quiet_edges)."""
from gxw_ladder.ilcsv import parse_il_text
from gxw_ladder.plc import PLC


def _plc(quiet):
    p = PLC(parse_il_text("LDP X0\nINC D0"))
    p.quiet_edges = quiet
    p.wbit("X0", True)      # 바꿔 끼운 순간 이미 켜져 있던 센서
    p.scan()
    return p


def test_swap_does_not_fire_pulse_for_already_on_condition():
    assert _plc(True).rw("D0") == 0
    assert _plc(False).rw("D0") == 1      # 처음 켜는 PLC는 예전처럼


def test_quiet_still_fires_on_real_rise():
    p = _plc(True)
    p.wbit("X0", False); p.scan()
    p.wbit("X0", True); p.scan()
    assert p.rw("D0") == 1
