"""레이블·FB를 쓰는 프로젝트: 레이블 레코드 읽기 · FB를 호출 자리에 펼치기(GX Works2의 컴파일 규칙) · 인스턴스마다 다른 장치 · 시뮬레이터로 돌려 보기 · 새 Q03UDV 코드."""
from gxw_ladder import fbflat
from gxw_ladder.decoder import Instruction, Operand, decode_records, encode_program, family_of
from gxw_ladder.gxw import Program
from gxw_ladder.plc import PLC


def lab(name):
    return Operand(name, bytes([0xDF]) + name.encode(), label=True)


def ins(op, *ops):
    return Instruction(op, [o if isinstance(o, Operand) else Operand(o) for o in ops])


def note(s):
    return ins("NOTE", '"' + s + '"')


def call(inst, start, out):
    """FB pulse(inst): Start가 켜지면 cnt를 Add만큼 올리고 busy를 켠다"""
    return [note(f";FB BLK START pulse({inst})"),
            ins("LD", start), ins("OUT", lab("_Start")),
            ins("LD", lab("_TRUE")), ins("MOV", "K5", lab("_Add")),
            note(";FB START"), note(";FB_NAME pulse"), note(";FB IN_B:Start"), note(";FB END"),
            ins("LD", lab("_Busy")), ins("OUT", out),
            ins("LD", lab("_TRUE")), ins("MOV", lab("_Cnt"), "D" + out[1:]),
            note(";FB BLK END")]


FB = [ins("LDP", lab("Start")), ins("+", lab("Add"), lab("Cnt")),
      ins("LD", lab("Start")), ins("OUT", lab("Tm"), "K10"),
      ins("LD", lab("Start")), ins("ANI", lab("Tm")), ins("OUT", lab("Busy"))]


def test_label_record_is_an_operand():
    recs = [bytes([0x40, 0x03, 0x00, 0x10]), b"\xdfwstep", bytes([0xE8, 0x02]), bytes([0x20, 0x02]), b"\xdfpush", bytes([0x34, 0x02])]
    out = decode_records(recs, family_of("Q03UDV"))
    assert [str(i) for i in out] == ["LD= wstep K2", "OUT push", "END"]
    assert out[0].operands[0].label and not out[0].operands[1].label and all(i.known for i in out)


def test_fb_is_inlined_per_instance_and_runs():
    progs = [Program("pulse", FB), Program("zone10", call("b", "X1", "Y11") + [ins("END")]),
             Program("zone2", [ins("LD", "X0"), ins("OUT", "M0")] + call("a", "X0", "Y10") + [ins("END")])]
    assert fbflat.has_labels(progs)
    r = fbflat.flatten(progs)
    assert r["fbs"] == ["pulse"] and r["order"] == ["zone2", "zone10"] and not r["errors"]      # 숫자는 수로: zone2 < zone10
    assert r["instances"] == [("zone2", "pulse", "a"), ("zone10", "pulse", "b")]
    assert r["source"] == {"zone2": "guess", "zone10": "guess"}                                 # .res가 없다 → 장치는 어림
    whole = r["all"]
    assert not any(o.label for i in whole for o in i.operands) and sum(i.op == "END" for i in whole) == 1
    text = [str(i) for i in whole]
    assert "LD SM400" in text and not any(";FB" in t for t in text)
    # GX Works2처럼: 장치에 바로 이어진 핀은 그 장치를 쓴다(LDP X0 · OUT Y10 · + D? D10), 상수가 들어가는 핀만 장치를 받는다(MOV K5 D10000)
    za = [str(i) for i in r["programs"]["zone2"]]
    assert "LDP X0" in za and "OUT Y10" in za and "MOV K5 D10000" in za and "+ D10000 D10" in za
    by = {v: k for k, v in r["names"].items()}
    assert by["zone2 | a.Add"] != by["zone10 | b.Add"] and by["zone2 | a.Tm"].startswith("T1") and by["zone2 | a.Busy"] == "Y10"
    plc = PLC(whole)
    plc.wbit("X0", True)
    for _ in range(3):
        plc.scan(10)
    assert plc.rbit("Y10") and not plc.rbit("Y11") and plc.rw("D10") == 5 and plc.rw("D11") == 0      # 켜진 순간 한 번만 +5, 다른 인스턴스는 그대로
    plc.wbit("X1", True)
    for _ in range(3):
        plc.scan(10)
    assert plc.rbit("Y11") and plc.rw("D11") == 5 and plc.rw("D10") == 5
    for _ in range(120):                                                                               # 타이머(1초) 뒤 busy 꺼짐 — 인스턴스마다 제 타이머
        plc.scan(10)
    assert not plc.rbit("Y10") and not plc.rbit("Y11")


def test_rnd_and_two_operand_wxorp_read_and_write_for_q03udv():
    fam = family_of("Q03UDV")
    recs = [bytes([0x00]), bytes([0x9C, 0x00]), bytes.fromhex("5a020b"), bytes([0xA8, 0x50]),
            bytes.fromhex("4f040402"), bytes([0xE8, 0x30]), bytes([0xA8, 0xE8, 0x03]), bytes([0x34, 0x02])]
    out = decode_records(recs, fam)
    assert [str(i) for i in out] == ["LD X0", "RND D80", "WXORP K48 D1000", "END"] and all(i.known for i in out)
    fresh = [Instruction(i.op, [Operand(o.text) for o in i.operands]) for i in out]                    # 글자에서 다시(바이트 없이) 써도 같은 코드
    code, errors, _ = encode_program(fresh, fam)
    assert not errors and bytes.fromhex("5a020b") in code and bytes.fromhex("4f040402") in code
    plc = PLC(fresh)
    plc.ww("D1000", 16)
    plc.wbit("X0", True)
    plc.scan(10)
    plc.scan(10)
    assert plc.rw("D1000") == 32                                                                       # 16 xor 48, 켜진 순간 한 번
