"""자동 출고(shiprule.py) — 품목이 정한 개수 이상이면 출고"""
import shiprule
from gxw_ladder.ilcsv import parse_il_text
from gxw_ladder.plc import PLC

# 손으로 단추를 눌러야 나가는 창고: zone8 = 칸을 골라 출고(M810 · D810 · 단계 D800), zone13 = 래더가 칸을 고름(M1460 · 단계 D1400: 40 입고, 110 출고)
IL = """LD X0
OUT M0
NOTE "========== 프로그램 zone8 =========="
LD M0
AND M810
PLS M812
LD M812
AND= D800 K0
MOV K5 D800
LD= D800 K5
AND X1
MOV D810 Z0
MOV K0 D2200Z0
MOV K0 D800
NOTE "========== 프로그램 zone13 =========="
LDP M1460
SET M1461
LD= D1400 K40
AND X2
MOV K0 D1400
LD= D1400 K0
AND M1461
RST M1461
MOV K110 D1400
END
"""
T = [{"rack": "D2201", "n": 6, "items": {"1": "파랑", "3": "금속"}, "btn": "M810", "pick": "D810", "step": "D800", "busy": 1, "run": "M0", "zone": "zone8", "label": "랙"},
     {"rack": "D2301", "n": 6, "items": {"1": "사용 중"}, "btn": "M1460", "pick": "", "step": "D1400", "busy": 100, "run": "M0", "zone": "zone13", "label": "새 랙"}]


def _ins(t):
    r = parse_il_text(t)
    return r[0] if isinstance(r, tuple) else r


def _plc(ins):
    p = PLC(ins)
    p.write("X0", True)
    for k, v in enumerate((1, 3, 3, 3)):
        p.write(f"D{2201 + k}", v)
    return p


def _scan(p, n=4):
    for _ in range(n):
        p.scan()


def test_ladder_block_ships_until_below_the_threshold_and_comes_out_clean():
    old = _ins(IL)
    lines, names = shiprule.insert(old, T)
    new = _ins("\n".join(lines))
    assert shiprule.strip(new) == [str(x) for x in old]                     # 기존 회로는 하나도 안 바뀐다
    assert [str(x) for x in _ins("\n".join(shiprule.insert(new, T)[0]))] == lines      # 다시 넣어도 하나
    used = {o.text for x in old for o in x.operands}
    assert not used & set(names)
    w = shiprule.regs(new)["D2201"]
    p = _plc(new)
    _scan(p)
    assert p.rw("D800") == 0                                                # 기준 0 = 꺼짐
    p.write(w["3"], 3)
    _scan(p)
    assert p.rw("D800") == 5 and p.rw("D810") == 2 and not p.rbit("M810")   # 금속 가운데 번호가 가장 작은 2번 칸 · 단추는 다시 놓음
    p.write("X1", True), p.scan(), p.write("X1", False)
    _scan(p, 6)
    assert p.rw("D2202") == 0 and p.rw("D800") == 0                         # 하나 나가 2개 — 더는 안 나간다
    p.write("D2206", 3)
    _scan(p)
    assert p.rw("D800") == 5 and p.rw("D810") == 3                          # 또 차면 다음 것


def test_ladder_block_for_a_rack_that_picks_its_own_cell():
    new = _ins("\n".join(shiprule.insert(_ins(IL), T)[0]))
    p = _plc(new)
    p.write("D1400", 40), p.write("D2301", 1), p.write("D2302", 1), p.write(shiprule.regs(new)["D2301"]["1"], 2)
    _scan(p)
    assert p.rw("D1400") == 40 and p.rbit("M1461")                          # 입고가 끝나기를 기다린다
    p.write("X2", True)
    _scan(p)
    assert p.rw("D1400") == 110 and not p.rbit("M1461") and not p.rbit("M1460")      # 출고 시작 — 한 번 더 요청하지 않는다


def test_app_presses_the_button_once_until_it_starts():
    p, hit = _plc(_ins(IL)), []
    _scan(p)
    a = shiprule.App(hit.append)
    rules = {"D2201": {"1": 0, "3": 3}}
    a.tick(p, T, rules, 100), a.tick(p, T, rules, 101)
    assert hit == ["M810"] and p.rw("D810") == 2 and a.log[-1]["item"] == "금속"
    a.tick(p, T, rules, 111)
    assert hit == ["M810"] * 2                                              # 안 먹었으면 10초 뒤 다시
    p.write("D800", 5), a.tick(p, T, rules, 112)
    p.write("D800", 0), p.write("D2202", 0), a.tick(p, T, rules, 113)
    assert len(hit) == 2
    p.write("D2206", 3), p.write("X0", False), p.scan(), a.tick(p, T, rules, 130)
    assert len(hit) == 2                                                    # 공장이 멈춰 있으면 누르지 않는다


def test_settings_are_cleaned():
    c = shiprule.clean({"mode": "x", "rules": {"D2201": {"3": "99", "9": 1}, "D9": {"1": 1}}}, T)
    assert c == {"mode": "ladder", "rules": {"D2201": {"1": 0, "3": 6}, "D2301": {"1": 0}}}
