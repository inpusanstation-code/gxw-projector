"""flowauto.split_line: 긴 줄을 구간으로 나눠 구간마다 따로 도는 순서 회로로(연속 투입)"""
import pytest

import flowauto
import flowgen


def _s(name, dev):
    return {"name": name, "outs": ["Y20"], "sets": [], "until": {"type": "on", "dev": dev}}


def test_split_main_into_segments():
    spec = {"start": "X0", "end": "X9", "steps": [_s("a", "X1"), _s("b", "X2"), _s("c", "X3"), _s("d", "X9")],
            "lines": [{"name": "옆줄", "start": "X5", "steps": [{"name": "w", "outs": [], "sets": [], "until": {"type": "cmp", "dev": "D200", "op": "<", "value": 3}}]}]}
    new, notes = flowauto.split_line(spec, 0, [3], ["앞", "뒤"])
    assert [s["name"] for s in new["steps"]] == ["a", "다음 구간(뒤)이 빌 때까지 기다리기", "b"]
    gate = new["steps"][1]["until"]
    assert gate == {"type": "cmp", "dev": flowgen.seq_devs(2)["step"], "op": "<", "value": 1}   # 새 구간 = 병렬 줄 2
    seg = new["lines"][1]
    assert seg["name"] == "뒤" and seg["start"] == "X2" and seg["end"] == "X9" and new["end"] == ""
    assert [s["name"] for s in seg["steps"]] == ["c", "d"]
    assert notes and "D200" in notes[0]


def test_split_needs_sensor_before_cut():
    spec = {"steps": [{"name": "a", "outs": [], "sets": [], "until": {"type": "time", "sec": 1}}, _s("b", "X2")], "lines": []}
    with pytest.raises(flowgen.SpecError):
        flowauto.split_line(spec, 0, [2])
