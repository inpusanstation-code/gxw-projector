"""레이블·FB 펼치기의 여러 모양: GX Works2가 컴파일한 .res와 맞춰 실제 장치 읽기 · 겹친 FB · VAR_IN_OUT · inst.핀 · 타이머 설정값 레이블 ·
글로벌·로컬 레이블 · 프로그램 순서(Param.wpa) · 오류는 errors에 · 레이블 명령 쓰기(바이트 그대로) · 원래 레이블 프로젝트에 다시 쓰기."""
import struct
from pathlib import Path

import pytest

from gxw_ladder import fbflat
from gxw_ladder.decoder import Instruction, Operand, RawBook, decode_records, encode_program, family_of
from gxw_ladder.gxw import Program
from gxw_ladder.plc import PLC

SAMPLE = Path(r"C:\Users\user\OneDrive\Desktop\power-on-io-prototype-2\intel_twin.gxw")


def lab(name):
    return Operand(name, bytes([0xDF]) + name.encode(), label=True)


def ins(op, *ops):
    return Instruction(op, [o if isinstance(o, Operand) else Operand(o) for o in ops])


def note(s):
    return ins("NOTE", '"' + s + '"')


def block(fb, inst, inputs, outputs):
    return [note(f";FB BLK START {fb}({inst})"), *inputs, note(";FB START"), note(f";FB_NAME {fb}"), note(";FB END"), *outputs, note(";FB BLK END")]


def lh(*pairs):
    """Labels.lh 흉내: UTF-16 글자열이 이름 · 형식 순으로(사이는 글자가 아닌 바이트)"""
    b = b"\x01\x00\x00\x00"
    for name, typ in pairs:
        b += name.encode("utf-16-le") + b"\x00\x00\x05\x00" + typ.encode("utf-16-le") + b"\x00\x00\x02\x00"
    return b


def fake_res(instrs):
    code, errors, _ = encode_program(instrs, "Q03UDV")
    assert not errors, errors
    n = struct.pack("<I", len(code))
    return b"\x00" * 54 + n + code + b"\x00" * 8 + n + code + b"\x00" * 16


PULSE = [ins("LDP", lab("Start")), ins("+", lab("Add"), lab("Cnt")),
         ins("LD", lab("Start")), ins("OUT", lab("Tm"), "K10"),
         ins("LD", lab("Start")), ins("ANI", lab("Tm")), ins("OUT", lab("Busy"))]


def pulse_call(inst, start, out, cnt):
    return block("pulse", inst,
                 [ins("LD", start), ins("OUT", lab("_Start")), ins("LD", lab("_TRUE")), ins("MOV", "K5", lab("_Add"))],
                 [ins("LD", lab("_Busy")), ins("OUT", out), ins("LD", lab("_TRUE")), ins("MOV", lab("_Cnt"), cnt)])


def texts(prog):
    return [str(i) for i in prog if not (i.op == "NOTE" and not i.raw)]


# ---------------------------------------------------------------- .res(GX Works2가 컴파일한 코드)와 맞추기
def test_real_devices_are_read_from_compiled_res():
    src = [ins("LD", "X0"), ins("OUT", "M0")] + pulse_call("a", "X0", "Y10", "D10") + [ins("END")]
    progs = [Program("pulse", PULSE), Program("zone1", src)]
    guess = fbflat.flatten(progs)
    ren = {"D10000": "D13311", "T1000": "T2047"}                       # GX Works2는 범위 끝에서부터 준다
    compiled = [Instruction(i.op, [Operand(ren.get(o.text, o.text)) for o in i.operands]) for i in guess["programs"]["zone1"]
                if not (i.op == "NOTE" and not i.raw)]
    r = fbflat.flatten(progs, {"zone1.res": fake_res(compiled)})
    assert r["source"]["zone1"] == "res" and not r["errors"] and not r["notes"]
    assert r["names"]["D13311"] == "zone1 | a.Add" and r["names"]["T2047"] == "zone1 | a.Tm"
    assert texts(r["programs"]["zone1"]) == [str(i) for i in compiled]
    assert all(i.raw for i in r["programs"]["zone1"] if not (i.op == "NOTE" and not i.raw))     # 컴파일한 코드의 바이트 그대로(스텝 수도 GX Works2와 같다)
    stale = compiled[:]
    stale[3] = Instruction("MOV", [Operand("K7"), Operand("D13311")])                           # 소스를 고치고 변환하지 않은 프로젝트
    r2 = fbflat.flatten(progs, {"zone1.res": fake_res(stale)})
    assert r2["source"]["zone1"] == "guess" and any("맞지 않아" in n for n in r2["notes"])
    assert texts(r2["programs"]["zone1"]) == texts(guess["programs"]["zone1"])


def test_program_order_from_param():
    p = (struct.pack("<HH", 6, 0x0122) + b"\x00\x00"
         + struct.pack("<HHH", 6 + 14 * 2, 0x7000, 2) + b"\x0e\x00ZONE10  \x00\x01\x00\x00" + b"\x0e\x00ZONE2   \x00\x01\x00\x00")
    progs = [Program("pulse", PULSE), Program("zone2", pulse_call("a", "X0", "Y10", "D10") + [ins("END")]),
             Program("zone10", pulse_call("b", "X1", "Y11", "D11") + [ins("END")])]
    assert fbflat.program_order({"Param.wpa": p}) == ["ZONE10", "ZONE2"]
    r = fbflat.flatten(progs, {"Param.wpa": p})
    assert r["order"] == ["zone10", "zone2"] and r["param_order"]
    assert fbflat.flatten(progs)["order"] == ["zone2", "zone10"]                              # 설정을 못 읽으면 이름 순


# ---------------------------------------------------------------- 펼치기의 여러 모양
def test_nested_fb_gets_its_own_devices_per_outer_instance():
    outer = ([ins("LD", lab("Go")), ins("OUT", lab("Seen"))]
             + block("pulse", "p", [ins("LD", lab("Go")), ins("OUT", lab("_Start")), ins("LD", lab("_TRUE")), ins("MOV", "K5", lab("_Add"))],
                     [ins("LD", lab("_Busy")), ins("OUT", lab("Done")), ins("LD", lab("_TRUE")), ins("MOV", lab("_Cnt"), lab("Total"))]))
    top = (block("outer", "o1", [ins("LD", "X0"), ins("OUT", lab("_Go"))], [ins("LD", lab("_Done")), ins("OUT", "Y10"), ins("LD", lab("_TRUE")), ins("MOV", lab("_Total"), "D10")])
           + block("outer", "o2", [ins("LD", "X1"), ins("OUT", lab("_Go"))], [ins("LD", lab("_Done")), ins("OUT", "Y11"), ins("LD", lab("_TRUE")), ins("MOV", lab("_Total"), "D11")])
           + [ins("END")])
    r = fbflat.flatten([Program("pulse", PULSE), Program("outer", outer), Program("zone1", top)])
    assert not r["errors"], r["errors"]
    assert r["fbs"] == ["outer", "pulse"] and ("zone1", "pulse", "o1.p") in r["instances"]
    by = {v: k for k, v in r["names"].items()}
    assert by["zone1 | o1.p.Tm"] != by["zone1 | o2.p.Tm"]
    marks = [str(i) for i in r["programs"]["zone1"] if i.op == "NOTE" and not i.raw]
    assert "NOTE \"FB pulse (o1.p) - 본문\"" in marks                                       # 화면이 안쪽 FB도 접고 펼친다
    plc = PLC(r["all"])
    plc.wbit("X0", True)
    for _ in range(3):
        plc.scan(10)
    assert plc.rbit("Y10") and not plc.rbit("Y11") and plc.rw("D10") == 5 and plc.rw("D11") == 0


def test_fb_calling_itself_is_an_error_not_a_hang():
    rec = block("rec", "r", [ins("LD", lab("A")), ins("OUT", lab("_A"))], [])
    r = fbflat.flatten([Program("rec", [ins("LD", lab("A")), ins("OUT", lab("B"))] + rec), Program("zone1", block("rec", "x", [], []) + [ins("END")])])
    assert any("자기 자신" in e for e in r["errors"])


def test_var_in_out_pin_uses_the_same_device_both_ways_and_conflict_is_reported():
    fb = [ins("LDP", lab("Go")), ins("INC", lab("Val"))]
    ok = block("inc", "i", [ins("LD", "X0"), ins("OUT", lab("_Go")), ins("LD", lab("_TRUE")), ins("MOV", "D100", lab("_Val"))],
               [ins("LD", lab("_TRUE")), ins("MOV", lab("_Val"), "D100")])
    r = fbflat.flatten([Program("inc", fb), Program("zone1", ok + [ins("END")])])
    assert not r["errors"] and "INC D100" in texts(r["programs"]["zone1"])
    bad = block("inc", "i", [ins("LD", "X0"), ins("OUT", lab("_Go")), ins("LD", lab("_TRUE")), ins("MOV", "D100", lab("_Val"))],
                [ins("LD", lab("_TRUE")), ins("MOV", lab("_Val"), "D200")])
    r = fbflat.flatten([Program("inc", fb), Program("zone1", bad + [ins("END")])])
    assert any("두 곳" in e and "i.Val" in e for e in r["errors"])


def test_fb_output_read_from_outside_as_inst_pin():
    out = decode_records([bytes([0x00]), b"\xdfa.Busy", bytes([0x34, 0x02])], family_of("Q03UDV"))
    assert str(out[0]) == "LD a.Busy" and out[0].operands[0].label                         # '.'이 든 레이블 레코드
    top = pulse_call("a", "X0", "Y10", "D10") + [ins("LD", lab("a.Busy")), ins("OUT", "M5"), ins("LD", lab("a.Tm")), ins("OUT", "M6"), ins("END")]
    r = fbflat.flatten([Program("pulse", PULSE), Program("zone1", top)])
    assert not r["errors"], r["errors"]
    t = texts(r["programs"]["zone1"])
    tm = {v: k for k, v in r["names"].items()}["zone1 | a.Tm"]
    assert t[-5:-1] == ["LD Y10", "OUT M5", f"LD {tm}", "OUT M6"]                          # 핀이 이어진 장치 · 본문의 타이머
    r = fbflat.flatten([Program("pulse", PULSE), Program("zone1", [ins("LD", lab("zz.Busy")), ins("OUT", "M5"), ins("END")])])
    assert any("zz" in e for e in r["errors"])


def test_word_label_as_timer_preset_and_retentive_timer():
    fb = [ins("LD", lab("Go")), ins("OUT", lab("Tm"), lab("Pre")), ins("LD", lab("Tm")), ins("OUT", lab("Q"))]
    top = block("tm", "t", [ins("LD", "X0"), ins("OUT", lab("_Go")), ins("LD", lab("_TRUE")), ins("MOV", "K3", lab("_Pre"))],
                [ins("LD", lab("_Q")), ins("OUT", "Y0")]) + [ins("END")]
    r = fbflat.flatten([Program("tm", fb), Program("zone1", top)])
    t = texts(r["programs"]["zone1"])
    assert not r["errors"] and "MOV K3 D10000" in t and "OUT T1000 D10000" in t
    plc = PLC(r["all"])
    plc.wbit("X0", True)
    for _ in range(40):
        plc.scan(10)
    assert plc.rbit("Y0")                                                                    # 0.3초 뒤 켜짐 — 설정값이 레이블 워드
    r = fbflat.flatten([Program("tm", fb), Program("zone1", top)], {"tm.Labels.lh": lh(("Tm", "RETENTIVETIMER"), ("Pre", "INT"))})
    assert "OUT ST0 D10000" in texts(r["programs"]["zone1"])


def test_global_and_local_labels_in_scan_programs_and_programs_without_fb():
    z1 = [ins("LD", "X0"), ins("OUT", lab("Flag")), ins("LD", "X1"), ins("OUT", lab("mine")), ins("END")]
    z2 = [ins("LD", lab("Flag")), ins("OUT", "Y0"), ins("LD", lab("mine")), ins("OUT", "Y1"), ins("END")]
    r = fbflat.flatten([Program("zone1", z1), Program("zone2", z2)], {"Global1.gh": lh(("Flag", "BOOL"))})
    assert not r["errors"] and r["fbs"] == []
    a, b = texts(r["programs"]["zone1"]), texts(r["programs"]["zone2"])
    assert a[1] == b[0].replace("LD", "OUT")                                                 # 글로벌은 두 프로그램이 같은 장치
    assert a[3].split()[1] != b[2].split()[1]                                                # 로컬은 프로그램마다 따로
    assert r["names"][a[1].split()[1]] == "글로벌 | Flag"


def test_broken_shapes_go_to_errors():
    r = fbflat.flatten([Program("zone1", block("ghost", "g", [ins("LD", "X0"), ins("OUT", lab("_A"))], []) + [ins("END")])])
    assert any("ghost" in e and "없습니다" in e for e in r["errors"])
    r = fbflat.flatten([Program("pulse", PULSE), Program("zone1", [note(";FB BLK START pulse(a)"), ins("LD", "X0"), ins("END")])])
    assert any("BLK END" in e for e in r["errors"])
    r = fbflat.flatten([Program("zone1", [Instruction("?df-5b-41", [], b"\xdf[A", known=False), ins("LD", lab("x")), ins("END")])])
    assert any("레이블 레코드" in e for e in r["errors"])


# ---------------------------------------------------------------- 쓰기: 레이블 명령도 바이트 그대로
def test_label_instructions_encode_like_gx_works2():
    fam = "Q03UDV"
    prog = [ins("LD", lab("_x")), ins("OUT", lab("_y")), ins("OUT", lab("t"), "K30"), ins("OUT", lab("t"), lab("p")),
            ins("MOV", "K1", lab("w")), ins("LDP", lab("s")), ins("END")]
    code, errors, _ = encode_program(prog, fam)
    assert not errors
    back = decode_records(__import__("gxw_ladder.decoder", fromlist=["_walk"])._walk(code, 0), family_of(fam))
    assert [str(i) for i in back] == [str(i) for i in prog]
    assert [i.raw.hex("-") for i in back] == ["00-02", "20-02", "21-04", "21-05", "4c-02-00", "02-03", "34-02"]   # intel_twin.gxw에서 본 코드
    book = RawBook().add(back)                                                               # 레이블 명령에서 배운 모양을 장치 명령에 잘못 옮기지 않는다
    code2, _, _ = encode_program([ins("LD", "X0"), ins("OUT", "Y0"), ins("END")], fam, book)
    assert "LD/1" in book.forms and code2.startswith(bytes([3, 0x00, 3]) + bytes([4, 0x9C, 0x00, 4]))    # LD X0 = 00 (00-02가 아니라)


# ---------------------------------------------------------------- 실제 프로젝트(intel_twin.gxw — 이 PC에 있을 때만)
needs_sample = pytest.mark.skipif(not SAMPLE.exists(), reason="intel_twin.gxw가 이 PC에 없음")


@needs_sample
def test_real_project_uses_gx_works2_devices_and_printout_steps():
    from gxw_ladder.gxw import load_gxw
    p = load_gxw(SAMPLE)
    assert not p.notes
    assert {k for k, v in p.label_source.items() if v == "res"} == {"zone3", "zone4", "zone5", "zone6", "zone7", "zone8", "zone13"}
    assert p.names["D13302"] == "zone5 | left3axis.StepNo" and p.names["M9206"].startswith("zone3 | left_twoaxis0.")
    z5 = p.program("zone5")
    res = fbflat.res_code(p.files["zone5.res"], p.cpu)
    assert texts(z5.instructions) == [str(i) for i in res]                                 # 앱이 펼친 것 = GX Works2가 컴파일한 것
    z3 = p.program("zone3")
    head = next(k for k, i in enumerate(z3.instructions) if i.op == "NOTE" and "left_twoaxis0) - 입력" in i.operands[0].text)
    assert z3.src_steps[head] == 278                                                        # 인쇄본의 FB 상자 회로 번호
    assert z3.src_steps[-1] == 402                                                          # END도 인쇄본 번호


@needs_sample
def test_real_project_round_trips_and_refuses_to_overwrite_fb_programs(tmp_path):
    from gxw_ladder.decoder import decode_program, find_code
    from gxw_ladder.gxw import load_gxw
    from gxw_ladder.gxwwrite import GxwWriteError, write_gxw
    p = load_gxw(SAMPLE)
    for fn, b in p.files.items():                                                           # 소스(.pou) 그대로 다시 쓰면 바이트가 같다(표만으로)
        if fn.endswith(".Program.pou"):
            code = b"".join(bytes([len(r) + 2]) + r + bytes([len(r) + 2]) for r in find_code(b))
            src = decode_program(b, p.cpu)
            fresh = [Instruction(i.op, [Operand(o.text, label=o.label) for o in i.operands], i.raw if i.op == "NOTE" else b"") for i in src]
            got, errors, _ = encode_program(fresh, p.cpu)
            assert not errors and (got == code or got == code + bytes([4, 0x34, 0x02, 4])), fn   # FB 본문에는 END가 없다
    z3 = decode_program(p.files["zone3.Program.pou"], p.cpu)
    out = tmp_path / "same.gxw"
    write_gxw(SAMPLE, out, z3, "zone3")
    q = load_gxw(out)
    assert q.files["zone3.Program.pou"] == p.files["zone3.Program.pou"] and q.files["zone3.res"] == p.files["zone3.res"]
    changed = z3[:-1] + [Instruction("LD", [Operand("X0")]), Instruction("OUT", [Operand("M7777")]), z3[-1]]
    with pytest.raises(GxwWriteError, match="FB를 부르는"):
        write_gxw(SAMPLE, tmp_path / "changed.gxw", changed, "zone3")
    flat = p.program("zone3").instructions                                                   # 펼친 래더를 원래 자리에 쓰면 레이블·FB가 깨진다 → 거절
    with pytest.raises(GxwWriteError):
        write_gxw(SAMPLE, tmp_path / "flat.gxw", flat, "zone3")
    common = decode_program(p.files["common.Program.pou"], p.cpu)                            # 레이블 없는 프로그램은 예전처럼 고쳐 쓸 수 있다
    edited = common[:-1] + [Instruction("LD", [Operand("X0")]), Instruction("OUT", [Operand("M7777")]), common[-1]]
    write_gxw(SAMPLE, tmp_path / "common.gxw", edited, "common")
    back = decode_program(load_gxw(tmp_path / "common.gxw").files["common.Program.pou"], p.cpu)
    assert [str(i) for i in back] == [str(i) for i in edited]
