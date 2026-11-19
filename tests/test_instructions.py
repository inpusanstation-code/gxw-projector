"""시뮬레이터 명령어 테스트 — 명령어 목록 텍스트로 프로그램을 만들고 한 번(또는 몇 번) 스캔한다."""
import math

import pytest

from gxw_ladder.ilcsv import parse_il_text
from gxw_ladder.plc import PLC, unsupported


def run(src: str, scans: int = 1, dt: float = 10, setup=None) -> PLC:
    plc = PLC(parse_il_text(src))
    if setup:
        setup(plc)
    for _ in range(scans):
        plc.scan(dt)
    assert not unsupported(plc.instrs), unsupported(plc.instrs)
    return plc


def body(lines: str) -> str:
    """조건 SM400(항상 ON)으로 출력 명령들을 감싼다"""
    return "\n".join(f"LD SM400\n{l.strip()}" for l in lines.strip().splitlines()) + "\nEND"


def test_addressing_digit_bitword_index():
    p = run(body("""
        MOV H00A5 K4M0
        MOV K4M0 D1
        MOV K5 Z1
        MOV K77 D10Z1
        BSET D2 K3
        MOV K1 K1Y0
        DMOV K100000 D20
        DMOV K8M0 D30
    """))
    assert p.rw("D1") == 0xA5 and p.rbit("M0") and not p.rbit("M1") and p.rbit("M2")
    assert p.rw("D15") == 77
    assert p.rbit("D2.3") and p.rw("D2") == 8
    assert p.rbit("Y0") and not p.rbit("Y1")
    assert p.rdw("D20") == 100000 and p.rw("D20") == _lo(100000)
    assert p.rdw("D30") == 0xA5


def _lo(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def test_arithmetic_16_32_bcd_float():
    p = run(body("""
        + K7 K5 D0
        - K7 K10 D1
        * K300 K300 D2
        / K17 K5 D4
        MOV K10 D6
        + K3 D6
        D+ K70000 K70000 D10
        D* K100000 K100000 D12
        D/ K-7 K2 D16
        B+ H0019 H0023 D20
        BCD K1234 D21
        BIN H0099 D22
        FLT K3 D30
        E* E1.5 D30 D32
        INT D32 D34
        ED+ E0.1 E0.2 D40
        INC D6
        DEC D7
        NEG D1
    """))
    assert p.rw("D0") == 12 and p.rw("D1") == 3                 # NEG(-3)
    assert p.rdw("D2") == 90000
    assert (p.rw("D4"), p.rw("D5")) == (3, 2)
    assert p.rw("D6") == 14 and p.rw("D7") == -1
    assert p.rdw("D10") == 140000
    assert p.rq("D12") == 10 ** 10
    assert (p.rdw("D16"), p.rdw("D18")) == (-3, -1)
    assert p.rw("D20") == 0x42 and p.rw("D21") == 0x1234 and p.rw("D22") == 99
    assert p.rf("D32") == pytest.approx(4.5) and p.rw("D34") == 5
    assert p.rd64("D40") == pytest.approx(0.3)


def test_divide_by_zero_sets_error():
    p = run(body("/ K1 K0 D0"))
    assert p.rbit("SM0") and p.rw("SD0") == 4100 and p.warnings


def test_compare_contacts_all_types():
    src = """
        LD= K5 K5
        OUT M0
        LDD> K70000 K1
        OUT M1
        LD SM400
        EMOV E2.5 D0
        LDE< D0 E3.0
        OUT M2
        LD SM400
        $MOV "ABC" D10
        LD$= D10 "ABC"
        OUT M3
        LD SM400
        AND<> K1 K2
        OR<= K9 K1
        OUT M4
        END"""
    p = run(src, scans=2)
    assert all(p.rbit(f"M{k}") for k in range(5))


def test_logic_rotate_shift_bits():
    p = run(body("""
        MOV H00F0 D0
        WAND H0FF0 D0 D1
        WOR H000F D0 D2
        WXOR H00FF D0 D3
        MOV H8001 D4
        ROL D4 K1
        MOV K1 D5
        SFL D5 K4
        MOV H00F0 D6
        SUM D6 D7
        TEST D6 K4 M10
        MOV K3 D8
        DECO D8 M20 K3
        MOV K0 D9
        ENCO M20 D9 K3
        SEG K8 D11
        MOV H1234 D12
        SWAP D12
    """))
    assert p.rw("D1") == 0xF0 and p.rw("D2") == 0xFF and p.rw("D3") == 0x0F
    assert p.rw("D4") == 3 and p.rbit("SM700")
    assert p.rw("D5") == 16 and p.rw("D7") == 4 and p.rbit("M10")
    assert p.rbit("M23") and not p.rbit("M22") and p.rw("D9") == 3
    assert p.rw("D11") == 0x7F and p.rw("D12") == 0x3412


def test_block_and_table_ops():
    p = run(body("""
        FMOV K7 D0 K3
        BMOV D0 D10 K3
        MOV K9 D11
        SER K9 D10 D20 K3
        MAX D10 D30 K3
        WSUM D10 D40 K3
        MOV K0 D50
        FIFW K11 D50
        FIFW K22 D50
        FIFR D60 D50
        MOV K5 D70
        MOV K1 D71
        MOV K3 D72
        SORT D70 K3 K1 M5 D80
    """))
    assert [p.rw(f"D1{k}") for k in range(3)] == [7, 9, 7]
    assert (p.rw("D20"), p.rw("D21")) == (2, 1)
    assert (p.rw("D30"), p.rw("D31")) == (9, 2)
    assert p.rdw("D40") == 23
    assert p.rw("D60") == 11 and p.rw("D50") == 1 and p.rw("D51") == 22
    assert [p.rw(f"D7{k}") for k in range(3)] == [1, 3, 5] and p.rbit("M5")


def test_timers_counters_retentive_highspeed():
    src = """
        LD X0
        OUT T0 K10
        LD X0
        OUTH T1 K5
        LD X1
        OUT ST2 K3
        LD X2
        OUT C0 K2
        LD T0
        OUT Y0
        LD T1
        OUT Y1
        LD ST2
        OUT Y2
        LD C0
        OUT Y3
        END"""
    p = PLC(parse_il_text(src))
    p.write("X0", True)
    p.write("X1", True)
    p.scan(10)
    p.scan(40)
    p.scan(10)
    assert p.rbit("Y1") and not p.rbit("Y0")           # 고속 5 x 10 ms
    p.scan(300)                                          # 적산 360 ms ≥ 300 → ST2 ON
    p.write("X1", False)
    p.scan(1000)
    assert p.rbit("Y0") and p.rbit("Y2") and p.rw("ST2") == 3   # 적산 타이머는 꺼져도 유지
    for _ in range(2):
        p.write("X2", True); p.scan(1)
        p.write("X2", False); p.scan(1)
    assert p.rbit("Y3") and p.rw("C0") == 2


def test_program_flow_cj_call_for_mc():
    src = """
        LD SM400
        MOV K0 D0
        LD SM400
        FOR K5
        LD SM400
        INC D0
        NEXT
        LD X0
        CJ P10
        LD SM400
        MOV K99 D1
        P10
        LD SM400
        CALL P20
        LD X1
        MC N0 M100
        LD SM400
        OUT Y10
        MCR N0
        FEND
        P20
        LD SM400
        INC D2
        RET
        END"""
    p = PLC(parse_il_text(src))
    p.write("X0", True)
    p.scan(10)
    assert p.rw("D0") == 5 and p.rw("D1") == 0 and p.rw("D2") == 1 and not p.rbit("Y10")
    p.write("X0", False)
    p.write("X1", True)
    p.scan(10)
    assert p.rw("D1") == 99 and p.rw("D2") == 2 and p.rbit("Y10") and p.rbit("M100")
    assert not unsupported(p.instrs)


def test_edges_ff_pls_egp():
    src = """
        LD X0
        FF Y0
        LD X0
        PLS M0
        LD X0
        EGP V0
        OUT M1
        LDP X0
        INCP D0
        END"""
    p = PLC(parse_il_text(src))
    p.write("X0", True)
    p.scan(1)
    assert p.rbit("Y0") and p.rbit("M0") and p.rbit("M1") and p.rw("D0") == 1
    p.scan(1)
    assert p.rbit("Y0") and not p.rbit("M0") and not p.rbit("M1") and p.rw("D0") == 1


def test_strings_and_functions():
    p = run(body("""
        $MOV "HELLO" D0
        $+ "!" D0
        LEN D0 D10
        BINDA K-42 D20
        DABIN D20 D30
        LEFT D0 D40 K2
        INSTR "LL" D0 D50 K1
        EMOV E30.0 D60
        RAD D60 D62
        SIN D62 D64
        SQR E16.0 D66
        LIMIT K0 K100 K150 D70
        BAND K-10 K10 K25 D71
        ZONE K-5 K5 K3 D72
        MOV K1 D80
        MOV K2 D81
        MOV K3 D82
        SECOND D80 D84
    """))
    assert p.rs("D0") == "HELLO!" and p.rw("D10") == 6
    assert p.rw("D30") == -42 and p.rs("D40") == "HE" and p.rw("D50") == 3
    assert p.rf("D64") == pytest.approx(0.5, abs=1e-6) and p.rf("D66") == 4.0
    assert (p.rw("D70"), p.rw("D71"), p.rw("D72")) == (100, 15, 8)
    assert p.rdw("D84") == 3723


def test_stop_and_noop_modules():
    p = run(body("""
        FROM H0 K0 D0 K1
        MOV K1 D1
    """))
    assert p.rw("D1") == 1 and any("FROM" in w for w in p.warnings)
    p2 = PLC(parse_il_text("LD X0\nSTOP\nLD SM400\nINC D0\nEND"))
    p2.scan(1)
    p2.write("X0", True)
    p2.scan(1)
    p2.scan(1)
    assert p2.stopped_by_program and p2.rw("D0") == 1


def test_special_relays_clock():
    p = PLC(parse_il_text("LD SM412\nOUT Y0\nLD SM402\nINC D0\nEND"))
    p.scan(400)
    assert not p.rbit("Y0") and p.rw("D0") == 1
    p.scan(200)
    assert p.rbit("Y0") and p.rw("D0") == 1
    assert p.rw("SD210") >= 2024


def test_many_instructions_known():
    from gxw_ladder.plc import supported_list
    names = set(supported_list())
    for n in ["MOV", "DMOV", "EMOV", "BMOV", "FMOV", "+", "D+", "E+", "B+", "*", "/", "INC", "DEC", "BCD", "BIN", "FLT",
              "INT", "WAND", "DOR", "BKXOR", "ROR", "RCL", "SFR", "BSFL", "DSFL", "BSET", "TEST", "SER", "SUM", "DECO",
              "ENCO", "SEG", "DIS", "UNI", "MAX", "SORT", "WSUM", "FIFW", "FIFR", "FINS", "FDEL", "SIN", "SQR", "LIMIT",
              "BAND", "ZONE", "$MOV", "$+", "LEN", "BINDA", "DABIN", "INSTR", "DATERD", "SECOND", "HOUR", "CJ", "CALL",
              "RET", "FOR", "NEXT", "BREAK", "FEND", "STOP", "SET", "RST", "SFT", "MC", "MCR", "OUT", "OUTH", "PLS",
              "PLF", "FF"]:
        assert n in names, n
    assert len(names) > 200


def test_force_holds_against_program_and_io():
    p = PLC(parse_il_text("LD X0\nOUT Y0\nLD SM400\nMOV K5 D0\nEND"))
    p.force("Y0", True)                  # 프로그램은 Y0를 끄려 하지만(X0 OFF) 강제가 이긴다
    p.force("D0", 99)                    # MOV K5 D0도 못 바꾼다
    p.scan(10)
    assert p.read("Y0") is True and p.read("D0") == 99
    p.force("X0", False)
    p.write("X0", True)                  # Factory IO·OPC가 써도 강제값 그대로
    p.scan(10)
    assert p.read("X0") is False
    p.unforce("Y0"); p.unforce("D0")
    p.scan(10)
    assert p.read("Y0") is False and p.read("D0") == 5
    p.unforce()
    assert not p.forced


@pytest.mark.parametrize("x0,x3,x4,x5,y1,y20", [
    (True, True, True, False, True, True), (True, False, False, True, False, True),
    (True, True, False, False, True, False), (False, True, True, True, False, False)])
def test_branch_after_mpp_with_ld_anb(x0, x3, x4, x5, y1, y20):
    """GX Works2가 만드는 'MPP 뒤 LD…ANB' 갈래: Y20 = X0 AND (X4 OR X5) — 출력 뒤 LD에서 스택을 비우면 틀린다"""
    src = "LD X0\nMPS\nAND X3\nOUT Y1\nMPP\nLD X4\nOR X5\nANB\nOUT Y20\nLD X3\nOUT Y30\nEND"
    plc = run(src, setup=lambda p: p.bits.update(X0=x0, X3=x3, X4=x4, X5=x5))
    assert not plc.warnings, plc.warnings
    assert plc.bits["Y1"] is y1 and plc.bits["Y20"] is y20 and plc.bits["Y30"] is x3   # 뒤의 새 회로는 따로
