"""창고 분류(whsort) · 비트 조건 · hold_sets(리프트가 쉴 때 0으로 내려가지 않게)"""
import flowauto
import flowgen
import whsort
from gxw_ladder import ilcsv, plc as P

SC = {"tags": {"inputs": [{"device": "X1", "name": "s"}],
               "outputs": [{"device": "Y20", "name": "a"}, {"device": "Y21", "name": "b"}],
               "input_registers": [{"device": "D16", "name": "rfid"}], "holding_registers": [{"device": "D113", "name": "lift"}]}}
STEP = lambda o: {"name": "x", "outs": [o], "until": {"type": "time", "sec": 1}}      # noqa: E731


def _spec():
    return {"auto_start": True, "steps": [STEP("Y20")],
            "lines": [{"name": "북", "start_when": {"type": "cmp", "dev": "D16", "op": ">", "value": -1}, "steps": [STEP("Y20")]},
                      {"name": "남", "start_when": {"type": "cmp", "dev": "D16", "op": ">", "value": -1}, "steps": [STEP("Y21")]}]}


def _cfg(mode, value=0):
    return {"reader": "D16", "mode": mode, "value": value, "targets": [{"line": "북", "label": "크레인 1", "base": []}, {"line": "남", "label": "크레인 2", "base": []}]}


def _starts(spec, rfid):
    il = flowgen.build_il(flowgen.normalize(spec, SC), SC)["il"]
    p = P.PLC(ilcsv.parse_il_text(il))
    p.write("D16", rfid)
    for _ in range(3):
        p.scan()
    return p.read("D220") > 0, p.read("D240") > 0


def test_parity_sends_even_north_odd_south():
    spec = flowauto.apply_ops(_spec(), whsort.ops(_spec(), _cfg("parity")))
    assert spec["ui"]["wh_sort"]["mode"] == "parity"
    assert _starts(spec, 6414) == (True, False)
    assert _starts(spec, 6423) == (False, True)
    sw = flowauto.apply_ops(_spec(), whsort.ops(_spec(), _cfg("parity_swap")))
    assert _starts(sw, 6414) == (False, True)


def test_below_and_only():
    b = flowauto.apply_ops(_spec(), whsort.ops(_spec(), _cfg("below", 6420)))
    assert _starts(b, 6414) == (True, False) and _starts(b, 6431) == (False, True)
    o = flowauto.apply_ops(_spec(), whsort.ops(_spec(), _cfg("only1")))
    assert _starts(o, 6414) == (False, True)


def test_hold_sets_keeps_last_value():
    spec = {"auto_start": True, "hold_sets": ["D113"],
            "steps": [{"name": "up", "outs": [], "sets": [{"dev": "D113", "value": 445}], "until": {"type": "time", "sec": 1}}]}
    il = flowgen.build_il(flowgen.normalize(spec, SC), SC)["il"]
    assert "MOV K0 D113" not in il
    il2 = flowgen.build_il(flowgen.normalize({**spec, "hold_sets": []}, SC), SC)["il"]
    assert "MOV K0 D113" in il2


def test_two_readers_any():
    sc = {"tags": dict(SC["tags"], input_registers=[{"device": d, "name": d} for d in ("D14", "D16", "D50")])}
    cfg = {**_cfg("parity"), "alt": {"status": "D14", "data": "D50"}}
    spec = flowauto.apply_ops(_spec(), whsort.ops(_spec(), cfg))
    il = flowgen.build_il(flowgen.normalize(spec, sc), sc)["il"]
    assert "ORB" in il and "ANB" in il

    def run(st, a, b):
        p = P.PLC(ilcsv.parse_il_text(il))
        p.write("D14", st); p.write("D16", a); p.write("D50", b)
        for _ in range(3):
            p.scan()
        return p.read("D220") > 0, p.read("D240") > 0
    assert run(0, 6414, 7) == (True, False)          # 첫째 리더가 읽음 → 짝수
    assert run(1, 6414, 6423) == (False, True)       # 첫째가 못 읽음 → 둘째 리더의 홀수


def test_describe():
    assert "짝수 → 크레인 1" in whsort.describe(_cfg("parity"))
