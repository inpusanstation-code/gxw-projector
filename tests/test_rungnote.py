"""회로 설명(rungnote.py) — 회로마다 어떤 장비의 어떤 기능인지"""
import rungnote
from gxw_ladder.ilcsv import parse_il_text

IL = """NOTE "========== 프로그램 zone3 =========="
LD M0
AND= D300 K30
OUT Y64
LD= D300 K30
AND X81
MOV K40 D300
LD X1
OUT T5 K20
END
"""
NAMES = {"M0": "COMMON 가동 유지", "D300": "Z3내부 STEP", "Y64": "L 조립 LID CLAMP", "X81": "R 센서 BASE 감지"}
PARTS = {"Y64": "PositioningRightBar", "X81": "DiffusePhotoelectricSensor"}


def _ins():
    r = parse_il_text(IL)
    return r[0] if isinstance(r, tuple) else r


def test_rule_says_equipment_and_function():
    ins = _ins()
    rs = rungnote.rungs(ins)
    assert [x[2] for x in rs] == ["zone3"] * len(rs) and len(rs) == 3
    n = rungnote.all_notes(ins, NAMES, PARTS, {})
    a, b, c = [n[r[0]] for r in rs]
    assert a["unit"] == "L 조립 뚜껑 클램프로 붙잡기" and a["func"] == "언제: 구역3 30단계" and a["by"] == "rule"
    assert "40단계" in b["unit"] + b["func"]
    assert "2초 기다림" in c["unit"]


def test_inner_signal_is_told_by_the_machine_it_moves():
    r = parse_il_text("LD= D300 K30\nOUT M320\nLD M320\nOUT Y64\nEND\n")
    ins = r[0] if isinstance(r, tuple) else r
    names = {**NAMES, "M320": "Z3내부 STEP30 2축조립"}
    n = rungnote.all_notes(ins, names, PARTS, {})
    assert "뚜껑 클램프" in n[0]["unit"] and "30단계 · 2축조립" in n[0]["func"]      # 안쪽 신호만 켜는 회로도 결국 움직이는 장비로


def test_ai_notes_are_kept_until_the_rung_changes(tmp_path):
    ins = _ins()
    a, b, *_ = rungnote.rungs(ins)[0]
    got = rungnote.clean({"notes": {str(a): {"unit": "왼쪽 조립기", "func": "뚜껑을 붙잡는다"}, "9999": {"unit": "x", "func": "y"}}}, {a})
    assert list(got) == [a]
    f = tmp_path / "n" / "p.json"
    rungnote.save(f, {rungnote.key(ins, a, b, NAMES): got[a]})
    assert rungnote.all_notes(ins, NAMES, PARTS, rungnote.load(f))[a] == {"unit": "왼쪽 조립기", "func": "뚜껑을 붙잡는다", "by": "ai"}
    r = parse_il_text(IL.replace("OUT Y64", "SET Y64"))
    ins2 = r[0] if isinstance(r, tuple) else r
    assert rungnote.all_notes(ins2, NAMES, PARTS, rungnote.load(f))[a]["by"] == "rule"      # 고친 회로만 되돌아간다


def test_prompt_has_rung_numbers_and_names():
    ins = _ins()
    rs = rungnote.rungs(ins)
    t = rungnote.prompt(ins, rs, NAMES, PARTS)
    assert all(f"[{r[0]}]" in t for r in rs) and "L 조립 LID CLAMP [PositioningRightBar]" in t
