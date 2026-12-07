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
    n = rungnote.all_notes(ins, NAMES, PARTS, rungnote.load(f))[a]
    assert (n["unit"], n["func"], n["by"]) == ("왼쪽 조립기", "뚜껑을 붙잡는다", "ai")
    r = parse_il_text(IL.replace("OUT Y64", "SET Y64"))
    ins2 = r[0] if isinstance(r, tuple) else r
    assert rungnote.all_notes(ins2, NAMES, PARTS, rungnote.load(f))[a]["by"] == "rule"      # 고친 회로만 되돌아간다


def test_prompt_has_rung_numbers_and_names():
    ins = _ins()
    rs = rungnote.rungs(ins)
    t = rungnote.prompt(ins, rs, NAMES, PARTS)
    assert all(f"[{r[0]}]" in t for r in rs) and "L 조립 LID CLAMP [PositioningRightBar]" in t


def test_meaning_of_m_and_d():
    r = parse_il_text("LD= D300 K30\\nOUT M320\\nLD M320\\nMOV K40 D300\\nOUT T5 K20\\nEND\\n".replace("\\\\n", chr(10)).replace("\\n", chr(10)))
    ins = r[0] if isinstance(r, tuple) else r
    names = {**NAMES, "M320": "Z3내부 STEP30 2축조립"}
    assert rungnote.rung_devs(ins, 0, 2) == [["D300", ["30"]], ["M320", []]]
    d = rungnote.all_devs(ins, names, PARTS, {})
    assert d["D300"]["vals"] == {"30": "2축조립"} and d["T5"]["sec"] == 2
    todo = rungnote.devs_todo(ins, names, {})
    assert todo == ["D300", "M320", "T5"]
    got = rungnote.clean_devs({"devs": {"M320": {"name": "집게가 뚜껑을 얹는 중"}, "T5": {"name": "자리 잡기를 기다림"}, "D300": {"name": "지금 하는 일", "vals": {"40": "들어올리는 중", "x": "?"}}}}, todo, names)
    d = rungnote.all_devs(ins, names, PARTS, {"_devs": got})
    assert (d["T5"]["name"], d["T5"]["sec"]) == ("자리 잡기를 기다림", 2) and d["M320"] == {"name": "집게가 뚜껑을 얹는 중", "vals": {}, "by": "ai"} and d["D300"]["vals"] == {"30": "2축조립", "40": "들어올리는 중"}
    assert rungnote.all_devs(ins, {**names, "M320": "다른 이름"}, PARTS, {"_devs": got})["M320"]["by"] == "rule"


def test_inputs_and_outputs_are_explained_too():
    ins = _ins()
    d = rungnote.all_devs(ins, NAMES, PARTS, {})
    assert d["Y64"]["name"] == "L 조립 뚜껑 클램프" and "베이스 감지" in d["X81"]["name"] and d["X1"]["name"] == "이름 없는 입력"
    assert {"Y64", "X81", "X1"} <= set(rungnote.devs_todo(ins, NAMES, {}))
    assert "Y64: 이름 'L 조립 LID CLAMP' · 설비 PositioningRightBar" in rungnote.prompt_devs(ins, ["Y64"], NAMES, PARTS, {})
