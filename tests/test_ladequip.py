"""래더로 본 설비(ladequip.py) — 설계 없는 프로젝트의 설비 설정 창"""
import pytest

import ladequip
from gxw_ladder.ilcsv import parse_il_text
from gxw_ladder.plc import PLC

IL = """NOTE "========== 프로그램 zone3 =========="
LD X0
OUT M0
LD= D300 K50
OUT M309
LD M0
LD M309
OR M310
ANB
OUT Y4F
LD= D300 K50
OUT T5 K20
LD<= D12 K200
MOV K1000 D10
END
"""
NAMES = {"M0": "COMMON 가동 유지", "D300": "Z3내부 STEP", "Y4F": "L CONV POWER0 구동", "X0": "시작", "D10": "TANK0 급수밸브", "D12": "TANK0 수위"}
LAY = {"parts": [{"i": 0, "key": "a", "prefab": "BeltConveyor2M", "devs": ["Y4F"]}, {"i": 1, "key": "b", "prefab": "Tank", "devs": ["D10", "D12"]}, {"i": 2, "key": "c", "prefab": "Frame", "devs": []}]}
TAGS = [{"dev": "D10", "dir": "from_plc", "scale": 100.0}, {"dev": "D12", "dir": "to_plc", "scale": 100.0}]


def _book():
    r = parse_il_text(IL)
    ins = r[0] if isinstance(r, tuple) else r
    return ladequip.Book(ins, NAMES, LAY, {}, TAGS, "", ["D300"]), PLC(ins)


def test_equipment_is_found_without_modbus_tags():
    b, _ = _book()
    rows = b.rows()
    assert [r["part"] for r in rows] == [0, 1] and [o["dev"] for o in rows[1]["outs"]] == ["D10"] and not any(r["unused"] for r in rows)


def test_why_it_is_off_follows_inner_signals():
    b, plc = _book()
    w = b.detail(0, plc)["outs"][0]["ways"][0]
    assert w["act"] == "on" and not w["cond"]["ok"]
    plc.write("M0", True), plc.write("D300", 40)
    run, grp = b.detail(0, plc)["outs"][0]["ways"][0]["cond"]["items"]
    assert run["base"] and run["ok"] and grp["t"] == "any" and not grp["ok"]
    sub = grp["items"][0]["sub"]
    assert sub["dev"] == "D300" and sub["now"] == "40" and "50" in sub["text"]
    plc.write("M309", True)
    assert b.detail(0, plc)["outs"][0]["ways"][0]["cond"]["ok"]


def test_values_are_tied_to_the_machine_and_can_be_changed():
    b, plc = _book()
    assert [(v["kind"], v["dev"], v["raw"] / v["scale"]) for v in b.detail(0, plc)["values"]] == [("time", "T5", 2.0)]
    vs = b.values()
    assert {(v["kind"], v["dev"], v["raw"]) for v in vs} == {("time", "T5", 20), ("limit", "D12", 200), ("set", "D10", 1000)}
    t = next(v for v in vs if v["kind"] == "time")
    new = ladequip.set_values(b.ins, [{"i": t["i"], "was": t["was"], "raw": 35}], vs)
    assert new[t["i"]] == "OUT T5 K35" and [x for k, x in enumerate(new) if k != t["i"]] == [str(x) for k, x in enumerate(b.ins) if k != t["i"]]
    for bad in ({"i": t["i"], "was": "OUT T5 K99", "raw": 35}, {"i": t["i"], "was": t["was"], "raw": 0}, {"i": 2, "was": str(b.ins[2]), "raw": 1}):
        with pytest.raises(ValueError):
            ladequip.set_values(b.ins, [bad], vs)


def test_warehouse_is_read_from_the_ladder():
    r = parse_il_text("""NOTE "========== 프로그램 common =========="
LD X5
FMOV K0 D2201 K6
NOTE "========== 프로그램 zone7 =========="
LD= D700 K10
AND X1
MOV K20 D700
LD= D700 K10
AND T9
MOV K900 D700
LD= D700 K20
MOV D2133 D2200Z0
OUT Y110
END
""")
    ins = r[0] if isinstance(r, tuple) else r
    lay = {"parts": [{"i": 4, "key": "c", "prefab": "StackerCrane", "devs": ["Y110"]}]}
    b, plc = ladequip.Book(ins, {}, lay, {}, [], "", ["D700"]), PLC(ins)
    plc.write("D700", 10)
    pages = [{"widgets": [{"type": "rack", "dev": "D2201", "label": "랙 재고 (6칸)", "rack": {"cols": 3, "rows": 2}},
                          {"type": "step", "dev": "D700", "zone": "Z7", "values": {"10": "RFID", "20": "크레인"}}, {"type": "lamp", "dev": "M1", "zone": "Z3"}]}]
    (w,) = b.warehouses(pages, plc)
    assert w["label"] == "랙" and w["crane"] == 4 and w["lamps"] == []
    s = w["steps"][0]
    assert s["now"] == 10 and [(n["to"], n["text"], n["alarm"]) for n in s["next"]] == [("20", "크레인", False), ("900", "", True)]
    assert [n["dev"] for n in s["next"][0]["cond"]["items"]] == ["X1"] and not s["next"][0]["cond"]["items"][0]["ok"]
