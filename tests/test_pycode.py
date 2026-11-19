"""래더 → pymodbus 코드: 생성한 코드의 scan()이 앱의 시뮬레이터와 같은 입력에서 같은 값을 내는지 (예제 파일마다)."""
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gxw_ladder import load_any  # noqa: E402
from gxw_ladder.ilcsv import parse_il_text  # noqa: E402
from gxw_ladder.plc import PLC  # noqa: E402
from gxw_ladder.pycode import generate  # noqa: E402


def _run_same(ins, cpu="", scans=400, seed=1):
    out = generate(ins, cpu)
    ns: dict = {}
    exec(compile(out["code"], "<gen>", "exec"), ns)        # main()은 __name__ 검사로 안 돈다 — pymodbus 없이
    plc = PLC(ins)
    xs = sorted({o.text for i in ins for o in i.operands if o.text.startswith("X")})
    rnd = random.Random(seed)
    for n in range(scans):
        for x in xs:
            if rnd.random() < 0.15:
                v = not plc.bits.get(x, False)
                plc.bits[x] = v
                ns["B"][x] = v
        plc.scan(50.0)
        ns["scan"](50.0)
        skip = lambda k: k.startswith(("SM", "SD"))
        for k in set(plc.bits) | set(ns["B"]):
            if not skip(k):
                assert plc.bits.get(k, False) == ns["B"].get(k, False), (n, k)
        for k in set(plc.words) | set(ns["W"]):
            if not skip(k):
                assert plc.words.get(k, 0) == ns["W"].get(k, 0), (n, k)
    return out


@pytest.mark.parametrize("name", ["factoryIO5.gxw", "mqttrobotplc.gxw"])
def test_example_projects_behave_the_same(name):
    L = load_any(ROOT / "examples" / name)
    ins, cpu = L.instructions, L.cpu
    out = generate(ins, cpu)
    if out["unsupported"]:
        pytest.skip(f"옮기지 못한 명령이 있어 비교하지 않음: {out['unsupported'][:3]}")
    _run_same(ins, cpu)


def test_features_and_maps():
    il = """LD X0
OR M0
ANI X1
OUT M0
LDP X2
OUT C3 K3
LD M0
MPS
AND X3
OUT T1 K5
MRD
AND X4
OUT Y20
MPP
ANI T1
SET M10
LD= D10 K0
AND> D11 K-2
MOVP K7 D12
LD X6
INCP D10
+ K2 D11
LD X7
RST M10
RST C3
PLS M20
LD M0
MEP
FF M21
LD X1
BKRST M0 K3
FMOV K5 D100 K3
END"""
    ins = parse_il_text(il)
    out = _run_same(ins, scans=600, seed=7)
    assert not out["unsupported"]
    code = out["code"]
    assert "def scan(dt_ms):" in code and "from pymodbus.client import ModbusTcpClient" in code
    assert "# ── 스텝 0" in code and "timer(\"T\", 1," in code
    assert len(out["rungs"]) >= 5 and all(r["line0"] <= r["line1"] for r in out["rungs"])
    lines = code.split("\n")
    for ln, i in out["lines"].items():                     # 줄 → 명령: 그 줄이 그 회로 안에 있다
        r = next(r for r in out["rungs"] if r["first"] <= i < r["end"])
        assert r["line0"] <= ln <= r["line1"], (ln, i, lines[ln - 1])


def test_unsupported_is_reported_not_crashing():
    ins = parse_il_text("LD X0\nCJ P10\nLD X1\nOUT Y0\nP10\nEND")
    out = generate(ins)
    assert out["unsupported"] and "CJ" in out["unsupported"][0]["ins"]
    compile(out["code"], "<gen>", "exec")


def test_branch_after_mpp_with_ld_anb():
    """GX Works2가 만드는 'MPP 뒤 LD…ANB' 갈래: 위 갈래의 조건과 새 병렬 블록을 AND"""
    ins = parse_il_text("LD X0\nMPS\nAND X3\nOUT Y1\nMPP\nLD X4\nOR X5\nANB\nOUT Y20\nEND")
    out = generate(ins)
    assert not out["unsupported"]
    ns: dict = {}
    exec(compile(out["code"], "<gen>", "exec"), ns)
    for x0, x4, want in ((True, True, True), (False, True, False), (True, False, False)):
        ns["B"].update(X0=x0, X4=x4, X5=False)
        ns["scan"](10.0)
        assert ns["B"]["Y20"] is want, (x0, x4)


def test_branch_after_mpp_matches_simulator():
    """시뮬레이터도 'MPP 뒤 LD…ANB'를 바르게 돌린다 — 생성 코드와 같은 값"""
    ins = parse_il_text("LD X0\nMPS\nAND X3\nOUT Y1\nMRD\nLD X4\nOR X5\nANB\nOUT Y2\nMPP\nLD X6\nORI X7\nANB\nOUT Y20\nLD X3\nOUT Y30\nEND")
    out = _run_same(ins, scans=300, seed=3)
    assert not out["unsupported"]
