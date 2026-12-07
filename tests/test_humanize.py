"""사람이 짠 것 같은 래더: 장치 번호 정리(humanize) · 앱이 짜는 래더의 구조(flowgen) — 사용자: "사람이 … 보고 배워서 실전에서 진짜 써먹을 수 있는 구조" """
import flowgen
import humanize
from gxw_ladder.ilcsv import parse_il_text
from gxw_ladder.plc import PLC

SCENE = {"tags": {"inputs": [{"device": "X0", "name": "start"}, {"device": "X1", "name": "in"}, {"device": "X2", "name": "out"}],
                  "outputs": [{"device": "Y20", "name": "belt"}], "input_registers": [], "holding_registers": []}}


def _il():
    spec = {"start_btn": "X0", "start": "X1", "end": "X2", "steps": [{"name": "보내기", "outs": ["Y20"], "until": {"type": "on", "dev": "X2"}}]}
    return flowgen.build_il(flowgen.normalize(spec, SCENE), SCENE)


def test_sections_in_field_order():
    il = _il()["il"]
    at = [il.index(f"===== {n}.") for n in (1, 2, 3, 4)]
    assert at == sorted(at) and "M999" not in il


def test_stall_alarm_on_and_clears():
    p = PLC(parse_il_text(_il()["il"]))
    p.bits["X0"] = True
    p.scan(100)
    p.bits["X0"] = False
    p.bits["X1"] = True
    for _ in range(10):
        p.scan(100)
    p.bits["X1"] = False
    assert p.read("D200") == 1 and not p.read("M929")
    for _ in range(flowgen.STALL_SEC * 10 + 5):
        p.scan(100)
    assert p.read("M930") and p.read("M929") and p.read("Y20")        # 알리기만 — 설비는 그대로
    p.bits["X2"] = True
    for _ in range(3):
        p.scan(100)
    assert p.read("D200") == 0 and not p.read("M929")


IL = """LD M300
OUT M301
LD= D13305 K1
AND X45
MOV K2 D13305
LD D13305.0
OUT M9203
LD T2030
OUT Y55
LD M301
OUT T2030 K30
FMOV K0 D330 K5
END"""


def test_numbers_follow_the_zone():
    ins = parse_il_text(IL)
    names = {"D13305": "zone3 | left_pusher.wstep", "M9203": "zone3 | left_pusher.x", "T2030": "zone3 | left_pusher.watch"}
    p = humanize.plan(ins, names)
    r = p["ren"]
    assert r["T2030"] == "T300" and r["M9203"] == "M310" and r["D13305"] == "D300"
    out = humanize.rename(IL, r)
    assert "D300.0" in out and "13305" not in out and "MOV K2 D300" in out
    assert p["names"]["D300"] == "Z3 left_pusher wstep"
    assert humanize.same(ins, r, 200)[0]


def test_does_not_take_used_or_outside_devices():
    ins = parse_il_text(IL)
    names = {"D13305": "zone3 | a.b"}
    assert humanize.plan(ins, names, extra=["D300"])["ren"]["D13305"] != "D300"
    assert "D13305" not in humanize.plan(ins, names, extra=["D13305"])["ren"]      # 밖(HMI · OPC)에서 쓰는 것은 안 옮긴다


def test_wide_and_block_devices_stay():
    ins = parse_il_text("LD X0\nDMOV K1 D13000\nFMOV K0 D13100 K4\nMOV K1 D13200\nEND")
    p = humanize.plan(ins)
    assert set(p["ren"]) == {"D13200"} and {"D13000", "D13100"} <= set(p["skipped"])


def test_wrong_rename_is_caught():
    ins = parse_il_text("LD X0\nMOV K1 D13000\nLD X1\nMOV K2 D5\nLD= D13000 K1\nOUT Y20\nEND")
    assert not humanize.same(ins, {"D13000": "D5"}, 200)[0]


def test_new_project_register_map():
    ins = parse_il_text("""LD X0
MOV K1 D100
MOV K1 D2000
MOV K1 D3999
MOV K1 D4000
MOV K1 D9050
OUT M300
END""")
    assert humanize.odd_new(ins) == ["D4000", "D9050"]
    assert humanize.odd_new(ins, taken=["D9050"]) == ["D4000"]        # 장면이 준 입출력은 그대로
    assert not humanize.check_new(parse_il_text("END"), ins)      # 이미 있는 프로젝트를 고칠 때는 그 프로젝트의 구역(D9000번대)도 된다
    assert "D3000" in humanize.STYLE_EN and "D3000" in humanize.STYLE_KO


def test_app_made_ladder_is_not_refused_by_the_map():
    assert humanize.odd_new(parse_il_text(_il()["il"])) == []
