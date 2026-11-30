import pytest
import time
from pathlib import Path

from gxw_ladder import load_any
from gxw_ladder.ilcsv import parse_il_text, to_gxw2_csv
from gxw_ladder.ladder import build_ladder, layout_rung, render_ascii
from gxw_ladder.modbus import ModbusDataStore, ModbusServer
from gxw_ladder.plc import PLC
from gxw_ladder.runtime import Runtime, auto_mapping

SAMPLE = Path(__file__).resolve().parent.parent / "examples" / "mqttrobotplc.gxw"


def test_decode_sample():
    L = load_any(SAMPLE)
    assert L.cpu == "Q03UDV"
    assert L.programs == ["MAIN"]
    assert not L.unknown
    il = [str(i) for i in L.instructions]
    assert il[:2] == ["LD X0", "PLS M10"]          # 25-02 = PLS (Q03UDV 학습용 파일로 확인 — 예전엔 OUT으로 잘못 읽었다)
    assert il[12:15] == ["LD M10", "AND= D100 K0", "MOV K1 D100"]
    assert il[-1] == "END"
    assert len(L.instructions) == 28


def test_ladder_sample():
    ins = load_any(SAMPLE).instructions
    rungs = build_ladder(ins)
    assert len(rungs) == 12          # 6 PLS + 5 MOV + END
    txt = render_ascii(ins)
    assert "[ PLS M10 ]" in txt and "[ MOV K1 D100 ]" in txt and "[END]" in txt


def test_sample_logic():
    plc = PLC(load_any(SAMPLE).instructions)
    plc.write("X2", True)
    plc.scan(20)
    assert plc.read("M12") is True and plc.read("D100") == 3
    plc.write("X2", False)
    plc.write("X0", True)            # D100 already non-zero → no overwrite
    plc.scan(20)
    assert plc.read("D100") == 3


def test_branches_and_stack():
    ins = parse_il_text("""
        LD X0
        OR Y0
        LD X1
        ORI M1
        ANB
        ANI X2
        OUT Y0
        LD X3
        MPS
        AND X4
        OUT Y1
        MPP
        OUT Y2
        END""")
    plc = PLC(ins)
    plc.write("X0", True)
    plc.scan(10)
    assert plc.read("Y0") is True         # X0 & !M1 & !X2
    plc.write("X0", False)
    plc.scan(10)
    assert plc.read("Y0") is True         # self-hold via OR Y0
    plc.write("X2", True)
    plc.scan(10)
    assert plc.read("Y0") is False
    plc.write("X3", True)
    plc.scan(10)
    assert (plc.read("Y1"), plc.read("Y2")) == (False, True)
    lay = [layout_rung(r) for r in build_ladder(ins)]
    assert lay[0]["rows"] == 2 and lay[1]["rows"] == 2


def test_timer_counter_set_rst_pulse():
    ins = parse_il_text("""
        LD X0
        OUT T0 K10
        LD T0
        OUT Y0
        LD X1
        OUT C0 K3
        LD C0
        SET M0
        LD X2
        RST C0
        LDP X3
        INCP D0
        END""")
    plc = PLC(ins)
    plc.write("X0", True)
    for _ in range(9):
        plc.scan(100)
    assert plc.read("Y0") is False
    plc.scan(100)
    plc.scan(1)
    assert plc.read("Y0") is True
    for _ in range(3):
        plc.write("X1", True); plc.scan(1)
        plc.write("X1", False); plc.scan(1)
    assert plc.read("M0") is True and plc.get_word("C0") == 3
    plc.write("X2", True); plc.scan(1)
    assert plc.get_word("C0") == 0
    plc.write("X3", True); plc.scan(1); plc.scan(1)
    assert plc.read("D0") == 1


def test_csv_roundtrip():
    ins = load_any(SAMPLE).instructions
    back = parse_il_text(to_gxw2_csv(ins))
    assert [str(i) for i in back] == [str(i) for i in ins]


def test_auto_mapping_sample():
    m = auto_mapping(load_any(SAMPLE).instructions)
    assert m["inputs"] == {f"X{i}": i for i in range(6)}
    assert m["outputs"] == {f"M{10 + i}": i for i in range(6)}
    assert m["holding_registers"] == {"D100": 0}


def test_factoryio_link_end_to_end():
    store = ModbusDataStore()
    srv = ModbusServer("127.0.0.1", 0, store)
    srv.start()
    port = srv.server_address[1]
    try:
        ins = load_any(SAMPLE).instructions
        m = auto_mapping(ins)
        m["factoryio"] = {"host": "127.0.0.1", "port": port, "unit": 1}
        m["scan_ms"] = 10
        rt = Runtime(ins, m, link=True)
        rt.start()
        store.discrete[3] = True          # Factory IO sensor 3 → X3
        deadline = time.time() + 3
        while time.time() < deadline and store.holding[0] != 4:
            time.sleep(0.02)
        # M13은 PLS라 한 스캔만 켜진다 → 코일로는 확인하지 않고 결과(D100)만 본다
        assert store.holding[0] == 4      # D100 → holding 0
        assert rt.status()["link"]["connected"]
        rt.stop()
    finally:
        srv.shutdown()
        srv.server_close()


def test_opcua_bridge_roundtrip(free_tcp_port):
    import asyncio
    import pytest
    asyncua = pytest.importorskip("asyncua")
    from gxw_ladder.opcua_server import OpcUaBridge
    plc = PLC(load_any(SAMPLE).instructions)
    b = OpcUaBridge(lambda: plc, "127.0.0.1", free_tcp_port, period_ms=20)
    assert b.start(), b.error
    try:
        async def client():
            async with asyncua.Client(f"opc.tcp://127.0.0.1:{free_tcp_port}/gxw-ladder/") as c:
                await c.get_node("ns=2;s=X1").write_value(asyncua.ua.Variant(True, asyncua.ua.VariantType.Boolean))
                for _ in range(40):
                    plc.scan(20)
                    await asyncio.sleep(0.02)
                return await c.get_node("ns=2;s=D100").read_value()
        assert asyncio.run(client()) == 2
        assert plc.read("M11") is False      # PLS M11 — 한 스캔만 켜졌다 꺼진다
    finally:
        b.stop()


def test_learn_opcodes_from_listing():
    from gxw_ladder.decoder import Instruction, Operand, learn_from_listing
    dec = [Instruction("LD", [Operand("X0")]), Instruction("?3f-02", [Operand("Y0")], raw=bytes.fromhex("3f02"), known=False)]
    csv = parse_il_text("LD X0\nSET Y0")
    learned, problems = learn_from_listing(dec, csv)
    assert learned == {"3f-02": "SET"} and not problems


def test_cfb_roundtrip_identical_streams(tmp_path):
    from gxw_ladder.cfb import read_cfb, write_cfb
    raw = SAMPLE.read_bytes()
    a = read_cfb(raw)
    b = read_cfb(write_cfb(a))
    assert a.streams == b.streams
    ia, ib = read_cfb(a.get("_hdb")), read_cfb(write_cfb(read_cfb(a.get("_hdb"))))
    assert ia.streams == ib.streams


def test_gxw_export_same_program_is_byte_identical(tmp_path):
    from gxw_ladder.cfb import read_cfb
    from gxw_ladder.gxwwrite import write_gxw
    ins = load_any(SAMPLE).instructions
    out = tmp_path / "same.gxw"
    write_gxw(SAMPLE, out, ins)

    def pou_res(path):
        outer = read_cfb(Path(path).read_bytes())
        inner = read_cfb(outer.get("_hdb"))
        return inner.get("16"), inner.get("12")

    (p0, r0), (p1, r1) = pou_res(SAMPLE), pou_res(out)
    strip = lambda b: b[:0x22] + b[0x32:]          # 시간 기록(SYSTEMTIME)만 다름
    assert strip(p0) == strip(p1) and strip(r0) == strip(r1)


def test_gxw_export_new_program(tmp_path):
    import pytest
    from gxw_ladder.gxwwrite import GxwWriteError, write_gxw
    ins = parse_il_text("LD X0\nOUT M10\nLD X3\nAND= D100 K0\nMOV K7 D100\nLD M10\nOUT M20\nEND")
    out = tmp_path / "new.gxw"
    r = write_gxw(SAMPLE, out, ins)
    assert r["count"] == 8
    back = load_any(out)
    assert [str(i) for i in back.instructions] == [str(i) for i in ins] and back.cpu == "Q03UDV"
    plc = PLC(back.instructions)
    plc.write("X3", True)
    plc.scan(10)
    assert plc.read("D100") == 7
    with pytest.raises(GxwWriteError):
        write_gxw(SAMPLE, tmp_path / "x.gxw", parse_il_text("LD X0\nSET ZZ9\nEND"))
    with pytest.raises(GxwWriteError):
        write_gxw(SAMPLE, SAMPLE, ins)


def test_gxw2_csv_matches_real_export_layout(tmp_path):
    """GX Works2가 내보낸 실제 CSV(FX3U 예시)의 앞부분과 글자 단위로 같아야 한다"""
    from gxw_ladder.ilcsv import gxw2_csv_bytes, load_il, to_gxw2_csv
    ins = parse_il_text("LD X000\nANI C1\nOR M1\nOUT C1 K5")
    text = to_gxw2_csv(ins, "PLC_Project", "FX3U/FX3UC")
    real = ('"(PLC_Project)"\r\n"PLC Information:"\t"FXCPU FX3U/FX3UC"\r\n'
            '"Step No."\t"Line Statement"\t"Instruction"\t"I/O(Device)"\t"Blank"\t"PI Statement"\t"Note"\r\n'
            '"0"\t""\t"LD"\t"X000"\t""\t""\t""\r\n"1"\t""\t"ANI"\t"C1"\t""\t""\t""\r\n'
            '"2"\t""\t"OR"\t"M1"\t""\t""\t""\r\n"3"\t""\t"OUT"\t"C1"\t""\t""\t""\r\n""\t""\t""\t"K5"\t""\t""\t""\r\n')
    assert text == real
    raw = gxw2_csv_bytes(ins, "MAIN", "Q03UDV")
    assert raw[:2] == b"\xff\xfe" and "QCPU (Q mode) Q03UDV".encode("utf-16-le") in raw
    f = tmp_path / "p.csv"
    f.write_bytes(raw)
    assert [str(i) for i in load_il(f)] == [str(i) for i in ins]


FIO5 = SAMPLE.parent / "factoryIO5.gxw"


def test_q02_file_matches_gx_works2_screen():
    """사용자가 보낸 GX Works2 화면(50~118스텝)과 같은 회로로 읽혀야 한다"""
    L = load_any(FIO5)
    assert L.cpu == "Q02/Q02H"
    il = [str(i) for i in L.instructions]
    i = il.index('NOTE "두번째 비전"')
    assert il[i + 1: i + 5] == ["LD= D4 K4", "ANI T3", "SET M3", "INCP D11"]
    assert il[i + 5: i + 9] == ["LD M3", "ANI X7", "SET M12", "DECP D11"]
    assert il[i + 9: i + 11] == ["LD M12", "OUT T3 K8"]
    assert "MPS" in il and "MPP" in il and il[-1] == "END"
    assert [s for s in il if s.startswith("NOTE")] == ['NOTE "스토퍼"', 'NOTE "첫번째 비전"', 'NOTE "두번째 비전"',
                                                       'NOTE "세번째 비전"', 'NOTE "종료 및 리셋"', 'NOTE "출력부"']
    j = il.index('NOTE "종료 및 리셋"')                 # 두 번째로 보낸 화면: [+ D1 D2 D3] … [FMOV K0 D1 K20]
    assert il[j - 3: j] == ["LD SM400", "+ D1 D2 D3", "+ D3 D4 D5"]
    assert il[j + 1: j + 5] == ["LD X1", "RST T1", "BKRST M1 K50", "FMOV K0 D1 K20"]
    assert il[:4] == ["LD X0", "OR M0", "ANI X1", "OUT M0"]      # 세 번째 화면: 0스텝 자기유지
    assert not L.unknown


def test_q02_timer_contact_is_timer_not_current_value():
    L = load_any(FIO5)
    plc = PLC(L.instructions)
    plc.write("M12", True)               # 70스텝: M12 → OUT T3 K8, 75스텝: T3 · [= D12 K0] → Y22
    plc.scan(100)
    assert not plc.read("Y22")           # 세기 시작했다고 바로 켜지면 안 된다(예전엔 TN으로 읽어 켜졌다)
    for _ in range(8):
        plc.scan(100)
    assert plc.read("Y22")


def test_q02_export_same_program_byte_identical(tmp_path):
    from gxw_ladder.cfb import read_cfb
    from gxw_ladder.gxwwrite import write_gxw
    ins = load_any(FIO5).instructions
    out = tmp_path / "same.gxw"
    write_gxw(FIO5, out, ins)

    def pou(path):
        outer = read_cfb(Path(path).read_bytes())
        inner = read_cfb(outer.get("_hdb"))
        ids = {n: i for n, i in __import__("re").findall(r"<iID>(\d+)</iID>\s*<szName>([^<]*)</szName>",
                                                          outer.get("projectdatalist.xml").decode())}
        return inner.get(dict((b, a) for a, b in ids.items())["MAIN.Program.pou"])
    strip = lambda b: b[:0x22] + b[0x32:]
    assert strip(pou(FIO5)) == strip(pou(out))


def test_suggestions_for_q02_unknowns():
    from gxw_ladder.suggest import suggest
    L = load_any(FIO5)
    s = {x["code"]: x["op"] for x in suggest(L.instructions, L.cpu)}
    assert s == {}                       # 이 파일의 코드는 모두 확인됐다


def test_q02_step_numbers_match_gx_works2_print():
    """사용자가 보낸 GX Works2 인쇄물(Ladder, MAIN)의 회로 번호와 같아야 한다"""
    from gxw_ladder.ladder import kind, split_rungs, step_numbers
    ins = load_any(FIO5).instructions
    steps = step_numbers(ins)
    starts, note_at = [], None
    for a, _ in split_rungs(ins):
        if kind(ins[a].op) == "note":
            note_at = steps[a]
        else:
            starts.append(steps[a] if note_at is None else note_at)
            note_at = None
    assert starts == [0, 4, 12, 27, 32, 37, 39, 47, 50, 65, 70, 75, 80, 88, 91, 106, 111, 116, 118, 126, 129, 132, 141, 162, 175]
    il = [str(i) for i in ins]
    assert steps[il.index("LD= D4 K1")] == 20           # 교차 참조: D4를 20·58·99·137스텝에서 읽는다
    assert [steps[n] for n, s in enumerate(il) if s.startswith("LD= D4")] == [20, 58, 99]
    assert steps[il.index("+ D3 D4 D5")] == 137 and steps[il.index("OR M0")] == 1 and steps[il.index("LD M0")] == 168


def test_ldi_code_and_steps_match_second_print():
    """두 번째 인쇄물(다른 파일): 0 자기유지 · 4 M0 → Y20 Y28 Y29 · 8 X5 b접점에서 갈라져 T1 b접점 → Y21, T1 K30 · 17 END"""
    from gxw_ladder.decoder import OPCODES
    from gxw_ladder.ladder import split_rungs, step_numbers
    assert OPCODES["01"] == "LDI"
    ins = parse_il_text("LD X0\nOR M0\nANI X1\nOUT M0\nLD M0\nOUT Y20\nOUT Y28\nOUT Y29\n"
                        "LDI X5\nMPS\nANI T1\nOUT Y21\nMPP\nOUT T1 K30\nEND")
    steps = step_numbers(ins)
    assert [steps[a] for a, _ in split_rungs(ins)] == [0, 4, 8, 17]
    assert steps[ins.index(next(i for i in ins if str(i) == "OUT T1 K30"))] == 13


TRAIN = SAMPLE.parent / "train_Q2.gxw"


def test_q02_training_file_reads_like_its_csv():
    """학습용 CSV를 GX Works2(Q02)가 읽어 저장한 .gxw — 약 90종이 모두 CSV와 같은 명령으로 읽혀야 한다(32비트 상수 포함)"""
    from gxw_ladder.ilcsv import load_il
    L = load_any(TRAIN)
    assert L.cpu == "Q02/Q02H" and not L.unknown
    il = [str(i) for i in L.instructions]
    assert il == [str(i) for i in load_il(TRAIN.with_suffix(".csv"))]
    assert "LDD= D0 K1" in il and "DMOV K1 D2" in il and "PLS M21" in il and "RST C0" in il


def test_q02_training_steps_match_print():
    """같은 파일의 GX Works2 인쇄물: 회로 번호 0 2 4 6 8 11 … 348 354, END 357. 글자만으로 세어도 같아야 한다(편집한 회로)"""
    from gxw_ladder.ladder import split_rungs, step_numbers
    L = load_any(TRAIN)
    st = step_numbers(L.instructions, L.cpu)
    starts = [st[a] for a, _ in split_rungs(L.instructions)]
    assert starts[:27] == [0, 2, 4, 6, 8, 11, 14, 17, 20, 23, 26, 29, 32, 37, 43, 52, 55, 58, 61, 63, 65, 68, 71, 74, 79, 84, 89]
    assert starts[-8:] == [324, 329, 334, 338, 343, 348, 354, 357] and 138 in starts and 150 in starts
    assert step_numbers(parse_il_text("\n".join(str(i) for i in L.instructions)), L.cpu) == st


def test_q02_training_export_byte_identical(tmp_path):
    """읽은 것을 그대로 다시 쓰면 코드가 같아야 한다 — 쓰기 표(FORMS)와 32비트 상수(E9) 확인"""
    from gxw_ladder.decoder import encode_program, find_code_span
    from gxw_ladder.gxw import load_gxw
    prog = load_gxw(TRAIN).program(None)
    a, b = find_code_span(prog.raw)
    code, errors, _ = encode_program(parse_il_text("\n".join(str(i) for i in prog.instructions)), "Q02/Q02H")
    assert not errors and code == prog.raw[a:b]


TRAIN3 = SAMPLE.parent / "train_Q03UDV.gxw"


def test_q03udv_training_file_reads_like_its_csv_and_writes_back():
    """Q03UDV 학습용 파일: CSV와 같은 명령으로 읽히고, 다시 쓰면 코드가 같다. 스텝 수 바이트가 Q02와 다르다(LDP 02-02, + 49-03-01)"""
    from gxw_ladder.decoder import encode_program, find_code_span
    from gxw_ladder.gxw import load_gxw
    from gxw_ladder.ilcsv import load_il
    L = load_any(TRAIN3)
    assert L.cpu == "Q03UDV" and not L.unknown
    il = [str(i) for i in L.instructions]
    assert il == [str(i) for i in load_il(TRAIN3.with_suffix(".csv"))]
    prog = load_gxw(TRAIN3).program(None)
    a, b = find_code_span(prog.raw)
    code, errors, _ = encode_program(parse_il_text("\n".join(il)), "Q03UDV")
    assert not errors and code == prog.raw[a:b]


def test_q03udv_training_steps_match_print():
    """같은 파일의 GX Works2 인쇄물: Q03UDV는 스텝 수가 Q02와 다르다(펄스 접점 2, + D0 D1 D2 3 …) — END 345"""
    from gxw_ladder.ladder import split_rungs, step_numbers
    L = load_any(TRAIN3)
    st = step_numbers(L.instructions, L.cpu)
    starts = [st[a] for a, _ in split_rungs(L.instructions)]
    assert starts[:12] == [0, 2, 4, 7, 10, 13, 16, 20, 24, 27, 30, 34] and starts[-1] == 345
    assert step_numbers(parse_il_text("\n".join(str(i) for i in L.instructions)), L.cpu) == st


def test_unknown_cpu_reads_with_common_table():
    """처음 보는 CPU: 스텝 수 바이트를 뺀 공통 표로 읽는다 — 두 학습용 파일을 '모르는 CPU'로 풀어도 CSV와 같아야 하고 스텝도 같다"""
    from gxw_ladder.decoder import common_key, common_table, decode_program
    from gxw_ladder.gxw import load_gxw
    from gxw_ladder.ilcsv import load_il
    from gxw_ladder.ladder import step_numbers
    from gxw_ladder.opcodes_q02 import CODES as q02
    from gxw_ladder.opcodes_q03udv import CODES as q03
    assert {common_key(c): op for c, op in q02.items()} == {common_key(c): op for c, op in q03.items()}
    assert common_key("49-04-01") == common_key("49-03-01") == "49-01" and common_table()["49-01"] == "+"
    for path in (TRAIN, TRAIN3):
        prog = load_gxw(path).program(None)
        ins = decode_program(prog.raw, "Q99XYZ")
        assert [str(i) for i in ins] == [str(i) for i in load_il(path.with_suffix(".csv"))]
        assert all(i.known for i in ins)
        assert step_numbers(ins, "Q99XYZ") == step_numbers(prog.instructions, load_gxw(path).cpu)
    known = load_gxw(TRAIN3).program(None).instructions
    assert not any(i.common for i in known)              # 제 표가 있는 CPU는 공통 표를 쓰지 않는다
    assert any(i.common for i in decode_program(load_gxw(TRAIN3).program(None).raw, "Q99XYZ"))


def test_gxw_write_reuses_bytes_seen_in_real_files(tmp_path):
    """.gxw 쓰기: 본 파일·연 파일에 있던 명령·피연산자는 그 바이트를 그대로 — 표에 없는 명령·확인 안 된 인코딩도 쓸 수 있다"""
    from gxw_ladder.decoder import Instruction, Operand, RawBook, encode_program
    from gxw_ladder.gxw import load_gxw
    from gxw_ladder.gxwwrite import plan, write_gxw
    # 1) 표에 없는 명령(가짜 코드)과 큰 번호·큰 상수: 책에 있으면 오류·'확인 안 됨' 없이 그 바이트로
    seen = [Instruction("XYZ>=", [Operand("D300", bytes.fromhex("a82c01")), Operand("K1500", bytes.fromhex("e8dc05"))], bytes.fromhex("7f030311"))]
    prog = parse_il_text("LD X0\nXYZ>= D300 K1500\nMOV K1500 D300\nXYZ>= D300 K7\nEND")
    code, errors, notes = encode_program(prog, "Q02/Q02H")
    assert any("XYZ>=" in e for e in errors)
    code, errors, notes = encode_program(prog, "Q02/Q02H", RawBook().add(seen))
    assert not errors and not notes
    assert bytes.fromhex("7f030311") in code and bytes.fromhex("05a82c0105") in code and code.count(bytes.fromhex("05e8dc0505")) == 2
    # 2) 실제 파일: 글자로만 된 같은 프로그램(CSV·편집본처럼 바이트가 없는 것)을 그 파일을 본으로 쓰면 원본과 코드가 같다(설명문 포함)
    ins = load_any(FIO5).instructions
    text = parse_il_text("\n".join(str(i) for i in ins))
    assert not any(i.raw for i in text)
    pl = plan(text, "Q02/Q02H", FIO5)
    assert pl["ok"] and not pl["notes"]
    out = tmp_path / "again.gxw"
    write_gxw(FIO5, out, text)
    a, b = load_gxw(FIO5).program(None), load_gxw(out).program(None)
    from gxw_ladder.decoder import find_code_span
    sa, sb = find_code_span(a.raw), find_code_span(b.raw)
    assert a.raw[sa[0]:sa[1]] == b.raw[sb[0]:sb[1]]


def test_flow_control_steps_match_third_training_print():
    """3차 학습용 프로그램(흐름 제어·포인터)을 GX Works2(Q03UDV)가 그대로 받아 인쇄한 회로 번호: 0 3 5 9 12 14 15 17 20 21 23 24 27 28.
    포인터는 1스텝이고 그 회로의 번호는 포인터의 스텝(P1 = 5), MC 2 · MCR 1 · CJ/CALL/FOR 2 · NEXT/WDT/FEND/RET 1."""
    from gxw_ladder.ladder import kind, split_rungs, step_numbers
    from gxw_ladder.training import training_program
    ins = parse_il_text(training_program(3))
    steps = step_numbers(ins, "Q03UDV")
    starts, held = [], None
    for a, _ in split_rungs(ins):
        if kind(ins[a].op) == "label":
            held = steps[a]
        else:
            starts.append(steps[a] if held is None else held)
            held = None
    assert starts == [0, 3, 5, 9, 12, 14, 15, 17, 20, 21, 23, 24, 27, 28]
    il = [str(i) for i in ins]
    assert steps[il.index("CALL P2")] == 7 and steps[il.index("MC N0 M301")] == 10 and steps[il.index("INC D50")] == 18   # 교차 참조


TRAIN33 = SAMPLE.parent / "train_Q03UDV_3.gxw"


def test_q03udv_flow_control_file_reads_writes_and_steps(tmp_path):
    """3차 학습용 파일(흐름 제어): 포인터 P(d0)·네스팅 N(d2)·라벨([3c] + 포인터)까지 CSV와 같게 읽고, 다시 쓰면 코드가 같고, 스텝이 인쇄물과 같다"""
    from gxw_ladder.decoder import common_table, encode_program, find_code_span
    from gxw_ladder.gxw import load_gxw
    from gxw_ladder.gxwwrite import write_gxw
    from gxw_ladder.ilcsv import load_il
    from gxw_ladder.ladder import kind, split_rungs, step_numbers
    L = load_any(TRAIN33)
    il = [str(i) for i in L.instructions]
    assert not L.unknown and il == [str(i) for i in load_il(TRAIN33.with_suffix(".csv"))]
    assert il[1] == "CJ P1" and il[4] == "P1" and "MC N0 M301" in il and "MCR N0" in il and il[-5:] == ["P2", "LD X0", "OUT M303", "RET", "END"]
    steps = step_numbers(L.instructions, L.cpu)
    starts, held = [], None
    for a, _ in split_rungs(L.instructions):
        if kind(L.instructions[a].op) == "label":
            held = steps[a]
        else:
            starts.append(steps[a] if held is None else held)
            held = None
    assert starts == [0, 3, 5, 9, 12, 14, 15, 17, 20, 21, 23, 24, 27, 28]
    prog = load_gxw(TRAIN33).program(None)
    a, b = find_code_span(prog.raw)
    text = parse_il_text("\n".join(il))
    code, errors, _ = encode_program(text, "Q03UDV")
    assert not errors and code == prog.raw[a:b]
    out = tmp_path / "flow.gxw"
    assert write_gxw(TRAIN33, out, text)["count"] == len(il)          # 라벨이 있어도 저장된다
    assert common_table()["4d-00"] == "CJ" and common_table()["6a-02"] == "RET"      # 다른 CPU에서도 공통 표로 읽힌다


TRAIN22 = SAMPLE.parent / "train_Q03UDV_2.gxw"


def test_q03udv_second_training_file_formats():
    """2차 학습용 파일(Q03UDV): 비교 접점 전 종류 · OUTH · FIFW/FIFR · 비트 지정 · 자리 지정 · 인덱스 · 16진 · 큰 상수·음수 · 큰 장치 번호 · 실수 · 문자열.
    CSV와 같게 읽히고(GX Works2가 뺀 'LD V0' 한 줄은 CSV에서도 뺐다), 스텝이 인쇄물과 같고(END 626), 글자로 다시 쓰면 코드가 같다."""
    from gxw_ladder.decoder import encode_program, find_code_span
    from gxw_ladder.gxw import load_gxw
    from gxw_ladder.ilcsv import load_il
    from gxw_ladder.ladder import split_rungs, step_numbers
    L = load_any(TRAIN22)
    il = [str(i) for i in L.instructions]
    assert L.cpu == "Q03UDV" and not L.unknown
    assert il == [str(i) for i in load_il(TRAIN22.with_suffix(".csv"))]
    for want in ("AND>= D0 K1", "OUTH T2 K10", "FIFW D0 D100", "FIFR D0 D100", "LD D205.A", "SET D1.F", "MOV K4M0 D0", "MOV D0 K4Y20", "MOV D0Z0 D1",
                 "LD X0Z0", "MOV HFFFF D0", "DMOV H12345678 D2", "MOV K128 D0", "MOV K255 D0", "MOV K1500 D0", "MOV K-1 D0", "MOV K-32768 D0",
                 "DMOV K-100000 D2", "MOV K1 D5000", "OUT M8000", "OUT Y1FF", "EMOV E1.5 D2", '$MOV "ABC" D0', "MOV R0 D0", "OUT F1"):
        assert want in il, want
    st = step_numbers(L.instructions, L.cpu)
    starts = [st[a] for a, _ in split_rungs(L.instructions)]
    assert starts[-6:] == [607, 610, 613, 616, 620, 626] and st[-1] == 628
    prog = load_gxw(TRAIN22).program(None)
    a, b = find_code_span(prog.raw)
    text = parse_il_text("\n".join(il))
    code, errors, notes = encode_program(text, "Q03UDV")
    assert not errors and code == prog.raw[a:b]
    assert step_numbers(text, "Q03UDV") == st                       # 글자뿐인 명령도 같은 스텝


def test_constants_and_step_rules():
    from gxw_ladder.decoder import _operand, encode_operand_recs, encode_program, signature
    # 상수: 2의 보수를 부호 없는 수로, 앞쪽 0 바이트는 뗀다 — 예전에는 e8-80(K128)을 -128로 읽었다
    for raw, text in (("e880", "K128"), ("e8ff", "K255"), ("e8ffff", "K-1"), ("e880ff", "K-128"), ("e80080", "K-32768"), ("e8dc05", "K1500"),
                      ("e9a08601", "K100000"), ("e96079feff", "K-100000"), ("ea10", "H10"), ("eb78563412", "H12345678"), ("ec0000c03f", "E1.5")):
        assert _operand(bytes.fromhex(raw)).text == text
        assert encode_operand_recs(text, "Q03UDV", raw[:2] in ("e9", "eb"))[0] == [bytes.fromhex(raw)]
    assert encode_operand_recs("D205.A")[0] == [bytes.fromhex("f20a"), bytes.fromhex("a8cd")]
    assert encode_operand_recs("K2X0")[0] == [bytes.fromhex("f102"), bytes.fromhex("9c00")]
    assert encode_operand_recs("D10Z1")[0] == [bytes.fromhex("f001"), bytes.fromhex("a80a")]
    # 파일에 없던 조합도 규칙으로: 인덱스 둘 = +2, 꽉 찬 자리 지정 = +0, 접점의 인덱스 = 00-02
    code, errors, _ = encode_program(parse_il_text("LD M5Z1\nMOV D3Z0 D7Z1\nMOV K4X20 D9\nAND>= D300 K1500\nOUT Y30\nEND"), "Q03UDV")
    assert not errors
    assert bytes.fromhex("04000204") in code and bytes.fromhex("054c040005") in code and bytes.fromhex("054c020005") in code
    assert signature("MOV", ["D3Z0", "D7Z1"]) == "x,x" and bytes.fromhex("064003031106") in code
    # 다른 CPU 계열의 표에만 있는 명령(스텝 수 바이트가 다를 수 있다)은 쓰지 않는다 — 한 바이트 코드(접점 등)와 본 파일에 있던 것만
    code, errors, _ = encode_program(parse_il_text("LD X0\nFIFW D0 D100\nEND"), "Q06UDH")
    assert errors and all("다른 CPU 계열" in e for e in errors) and any("FIFW" in e for e in errors)      # END도 계열마다 달라(34 / 34-02) 같이 막힌다
    from gxw_ladder.decoder import Instruction, Operand, RawBook
    book = RawBook().add([Instruction("FIFW", [Operand("D0", bytes.fromhex("a800")), Operand("D100", bytes.fromhex("a864"))], bytes.fromhex("550400")),
                          Instruction("END", [], bytes.fromhex("3402"))])
    code, errors, _ = encode_program(parse_il_text("LD X0\nFIFW D7 D100\nEND"), "Q06UDH", book)
    assert not errors and bytes.fromhex("0555040005") in code            # 본 파일에서 본 코드(스텝 4)를 쓴다


@pytest.mark.parametrize("name, end", [("train_Q2_2.gxw", 643), ("train_Q2_3.gxw", 28)])
def test_q02_second_and_third_training_files(name, end):
    """Q02/Q02H의 2차(명령·피연산자 형식)·3차(흐름 제어) 학습용 파일: 학습용 목록과 같게 읽히고, 글자로 다시 쓰면 코드가 같다.
    스텝 수 규칙이 Q03UDV와 다르다 — 인덱스·32비트 상수·실수 상수는 스텝이 안 늘고, Z 레지스터가 피연산자면 +1."""
    from gxw_ladder.decoder import encode_program, find_code_span
    from gxw_ladder.gxw import load_gxw
    from gxw_ladder.ilcsv import load_il
    from gxw_ladder.ladder import step_numbers
    path = SAMPLE.parent / name
    L = load_any(path)
    il = [str(i) for i in L.instructions]
    assert L.cpu == "Q02/Q02H" and not L.unknown and not any(i.common for i in L.instructions)
    assert il == [str(i) for i in load_il(path.with_suffix(".csv"))]
    prog = load_gxw(path).program(None)
    a, b = find_code_span(prog.raw)
    text = parse_il_text("\n".join(il))
    code, errors, notes = encode_program(text, "Q02/Q02H")
    assert not errors and code == prog.raw[a:b]
    assert step_numbers(text, "Q02/Q02H") == step_numbers(L.instructions, L.cpu)
    assert step_numbers(L.instructions, L.cpu)[len(il) - 1] == end        # GX Works2 인쇄물의 END 스텝 (회로 번호 158개·14개가 모두 일치)


def test_step_rules_differ_between_cpu_families():
    from gxw_ladder.decoder import encode_program
    prog = parse_il_text("LD X0Z0\nMOV D0Z0 D1\nDMOV K100000 D2\nMOV K1 Z0\nEND")
    q03, e1, _ = encode_program(prog, "Q03UDV")
    q02, e2, _ = encode_program(prog, "Q02/Q02H")
    assert not e1 and not e2
    assert bytes.fromhex("04000204") in q03 and bytes.fromhex("054c030005") in q03 and bytes.fromhex("054c020005") in q03   # 인덱스 +1, MOV K1 Z0는 2스텝
    assert bytes.fromhex("030003") in q02 and bytes.fromhex("04000204") not in q02                                       # Q02: 인덱스가 붙어도 LD는 1스텝
    assert q02.count(bytes.fromhex("054c020005")) == 1 and q02.count(bytes.fromhex("054c030005")) == 1                   # MOV D0Z0 D1 = 2스텝, MOV K1 Z0 = 3스텝


def test_new_statements_are_written_with_their_step_count(tmp_path):
    """새 설명문: 둘째 바이트 = 스텝 수(2 + ⌈바이트 수 / 2⌉ — factoryIO5의 설명문 여섯 개와 같은 식). 앞뒤 공백·CP949에 없는 글자가 있어도 저장되고 다시 읽힌다.
    (사용자 화면: 새 설명문 20개를 '06'으로 쓰다가 '다시 읽은 결과가 다릅니다'로 저장이 안 됐다)"""
    from gxw_ladder.decoder import encode_program, note_record
    from gxw_ladder.gxw import load_gxw
    from gxw_ladder.gxwwrite import write_gxw
    from gxw_ladder.ladder import step_numbers
    orig = load_any(FIO5).instructions
    for i in orig:
        if i.op == "NOTE":
            assert 2 + (len(i.raw) - 2 + 1) // 2 == i.raw[1]      # 식이 실제 파일의 여섯 설명문과 같다(글의 앞 공백까지 센 바이트 수)
    assert note_record(parse_il_text('NOTE "가나다라"')[0]) == bytes([0x80, 6]) + "가나다라".encode("cp949")
    text = parse_il_text('NOTE "  새로 넣은 설명  "\nLD X0\nOUT Y20\nNOTE "스마일 \u263a 글자"\nNOTE ""\nLD X1\nOUT Y21\nEND')
    code, errors, notes = encode_program(text, "Q02/Q02H")
    assert not errors and not notes
    out = tmp_path / "notes.gxw"
    r = write_gxw(FIO5, out, text)
    back = load_gxw(out).program(None).instructions
    assert r["count"] == len(text) and str(back[0]) == 'NOTE "새로 넣은 설명"' and back[0].raw[1] == 2 + (len("새로 넣은 설명".encode("cp949")) + 1) // 2
    assert step_numbers(back, "Q02/Q02H") == step_numbers(text, "Q02/Q02H")


def test_reloaded_edit_keeps_file_bytes(tmp_path, monkeypatch):
    """편집본(글자)을 다시 열어도 원래 파일에 있던 명령·설명문은 파일의 바이트가 붙는다 → 설명문 경고 없이 원본과 같은 코드로 써진다"""
    app = pytest.importorskip("app")
    for name, sub in (("DATA", ""), ("SETTINGS_FILE", "settings.json"), ("MAPS", "maps"), ("EDITS", "edits")):
        monkeypatch.setattr(app, name, tmp_path / sub if sub else tmp_path)
    a = app.Api()
    try:
        assert a.open_project(str(FIO5))["ok"]
        il = a.il_text()["text"]
        assert a.apply_il(il.replace("OUT Y26", "OUT Y26\nLD X5\nOUT Y31"))["ok"] and a.save_edit()["ok"]
        assert a.open_project(str(FIO5))["ok"] and a._edited
        ins = a._loaded.instructions
        assert all(i.raw for i in ins if i.op == "NOTE") and [str(i) for i in ins if not i.raw] == ["OUT Y31"]      # 파일에 없던 명령만 바이트가 없다
        pl = a.gxw_plan()["plan"]
        assert pl["ok"] and not pl["notes"]
    finally:
        a.shutdown()


@pytest.mark.parametrize("template", ["train_Q2_3.gxw", "factoryIO5.gxw"])
def test_gxw_write_updates_res_lengths(tmp_path, template):
    """.res의 코드 길이를 같이 고쳐야 한다 — 안 고치면 GX Works2가 래더를 예전 길이만큼만 읽는다(사용자 화면: 2343스텝 프로그램이 68스텝에서 잘림).
    .res는 코드가 한 번(막 만든 프로젝트) 또는 두 번(예전 프로젝트) 들어 있다."""
    import struct
    from gxw_ladder.decoder import find_code_span
    from gxw_ladder.gxw import load_gxw
    from gxw_ladder.gxwwrite import write_gxw
    src = SAMPLE.parent / template
    il = [str(i) for i in load_any(src).instructions]
    more = "\n".join(il[:-1] + [f"LD X{n:X}\nOUT M{500 + n}" for n in range(40)] + ["END"])      # 프로그램이 훨씬 길어진다
    out = tmp_path / "longer.gxw"
    write_gxw(src, out, parse_il_text(more), source=(load_any(src).instructions, load_any(src).cpu))
    P = load_gxw(out)
    pou = P.program(None).raw
    a, b = find_code_span(pou)
    code = pou[a:b]
    res = next(v for k, v in P.files.items() if k.endswith(".res"))
    old_res = next(v for k, v in load_gxw(src).files.items() if k.endswith(".res"))
    assert struct.unpack_from("<I", res, 54)[0] == len(code) and res[58:58 + len(code)] == code
    n2 = struct.unpack_from("<I", res, 58 + len(code) + 8)[0]
    assert n2 in (0, len(code)) and (res.count(code) == 2) == (old_res.count(load_gxw(src).program(None).raw[79:79 + struct.unpack_from("<I", old_res, 54)[0]]) == 2)
    assert struct.unpack_from("<I", pou, 55)[0] == len(code) + 20
