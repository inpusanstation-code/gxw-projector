"""flowgen: '모두(all)' 조건 · 다른 줄 단계 레지스터 비교"""
import pytest

import flowgen

DV = {"inputs": {"X1": "a", "X2": "b"}, "outputs": {"Y20": "o"}, "input_registers": {"D5": "r"}, "holding_registers": {}}


def test_all_condition_and_internal_step_register():
    c = flowgen._cond({"type": "all", "conds": [{"type": "on", "dev": "X1"}, {"type": "cmp", "dev": "D220", "op": "<", "value": 3},
                                                {"type": "time", "sec": 1}]}, DV, "t", True)
    assert c["type"] == "all" and len(c["conds"]) == 3
    il = flowgen._cond_il(c, 4)
    assert il.splitlines() == ["AND X1", "AND< D220 K3", f"AND T{flowgen.T_BASE + 4}"]
    assert flowgen._has_time(c) == 1.0
    assert "그리고" in flowgen._cond_text(c, {})


def test_all_rejects_two_times_and_unknown_register():
    with pytest.raises(flowgen.SpecError):
        flowgen._cond({"type": "all", "conds": [{"type": "time", "sec": 1}, {"type": "time", "sec": 2}]}, DV, "t", True)
    with pytest.raises(flowgen.SpecError):
        flowgen._cond({"type": "cmp", "dev": "D999", "op": "=", "value": 1}, DV, "t", True)
