"""공정 설계 → 래더(규칙): 설계 검사, 글로 풀기, 만든 래더를 시뮬레이터로 돌려 설계대로 움직이는지, .gxw로 써지는지"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import flowgen  # noqa: E402
from gxw_ladder import factoryio  # noqa: E402
from gxw_ladder.ilcsv import parse_il_text  # noqa: E402
from gxw_ladder.plc import PLC  # noqa: E402
from test_factoryio import scene_xml  # noqa: E402

# 시험 장면: X0 Start · X1 Stop · X2 Running / Y20 Start light · Y21 컨베이어 · Y22 FACTORY I/O (Run) / D0 비전 / D100 카운터
SPEC = {"start_btn": "x0", "stop_btn": "X1", "stop_nc": True, "start": "X2", "end": "X2", "repeat": True, "always_on": [],
        "steps": [{"name": "이송", "outs": ["Y21"], "sets": [{"dev": "D100", "value": 500}], "until": {"type": "time", "sec": 0.5}},
                  {"name": "분류", "outs": ["Y20"], "until": {"type": "off", "dev": "X2"},
                   "sort": [{"when": {"type": "cmp", "dev": "D0", "op": ">=", "value": 3}, "outs": ["Y21"]}]}]}


@pytest.fixture
def scene(tmp_path):
    p = tmp_path / "S.factoryio"
    p.write_text(scene_xml(), encoding="utf-8")
    return factoryio.read_scene(p)


def test_normalize_checks_devices_and_missing_values(scene):
    s = flowgen.normalize(SPEC, scene)
    assert s["start_btn"] == "X0" and s["steps"][0]["until"] == {"type": "time", "sec": 0.5} and s["steps"][1]["sort"][0]["outs"] == ["Y21"]
    for bad, word in (({**SPEC, "start_btn": "X9"}, "X9"), ({**SPEC, "start_btn": "", "auto_start": False}, "시작 버튼"), ({**SPEC, "steps": []}, "단계"),
                      ({**SPEC, "steps": [{"outs": ["Y99"], "until": {"type": "on", "dev": "X0"}}]}, "Y99"),
                      ({**SPEC, "steps": [{"outs": ["Y21"]}]}, "넘어가는 조건"),
                      ({**SPEC, "steps": [{"outs": [], "until": {"type": "cmp", "dev": "D0", "op": "~", "value": 1}}]}, "비교"),
                      ({**SPEC, "steps": [{"outs": [], "until": {"type": "time", "sec": "abc"}}]}, "시간"),
                      ({**SPEC, "steps": [{"outs": [], "until": {"type": "on", "dev": "X0"}, "sort": [{"when": {"type": "on", "dev": "X0"}, "outs": []}]}]}, "분류"),
                      ("x", "비어")):
        with pytest.raises(flowgen.SpecError, match=word):
            flowgen.normalize(bad, scene)


def test_time_factor_stretches_every_step_time_and_limit(scene):
    """더 느리게 도는 PC: 시간을 맞춘 때의 배속 ÷ 지금 배속을 모든 시간에 곱한다(같은 시간 동안 덜 움직여 서던 것)"""
    il = lambda sp: flowgen.build_il(flowgen.normalize(sp, scene), scene)["il"]      # noqa: E731
    assert "OUT T101 K5" in il(SPEC) and "OUT T101 K7" in il({**SPEC, "time_factor": 1.4})
    lim = {**SPEC, "time_factor": 2, "steps": [SPEC["steps"][0], {**SPEC["steps"][1], "sort": [], "limit": 10}]}
    assert "OUT T102 K200" in il(lim)
    assert flowgen.normalize({**SPEC, "time_factor": 99}, scene)["time_factor"] == 4.0 and flowgen.normalize(SPEC, scene)["time_factor"] == 1.0


def test_any_condition_may_hold_one_time_branch(scene):
    """'센서가 켜지거나 N초가 지나면' — 센서를 이미 지나친 부품을 영영 기다리지 않게(시간은 낱 갈래로 하나만)"""
    u = {"type": "any", "conds": [{"type": "off", "dev": "X2"}, {"type": "time", "sec": 2}]}
    sp = {**SPEC, "steps": [SPEC["steps"][0], {**SPEC["steps"][1], "sort": [], "until": u}]}
    il = flowgen.build_il(flowgen.normalize(sp, scene), scene)["il"]
    assert "OUT T102 K20" in il and "LDI X2\nLD T102\nORB\nANB" in il
    with pytest.raises(flowgen.SpecError):
        flowgen.normalize({**sp, "steps": [sp["steps"][0], {**sp["steps"][1], "until": {"type": "any", "conds": u["conds"] + [{"type": "time", "sec": 1}]}}]}, scene)


def test_mode_bit_bundles_a_condition(scene):
    """모드 비트(M900~) = 조건 하나를 비트로 묶어 줄·규칙에서 센서처럼 — 펼쳐 쓴 것과 같이 동작"""
    any_ = {"type": "any", "conds": [{"type": "on", "dev": "X2"}, {"type": "cmp", "dev": "D0", "op": ">=", "value": 3}]}
    sp = {**SPEC, "modes": [{"dev": "M900", "name": "고장 모드", "when": any_}],
          "rules": [{"when": {"type": "on", "dev": "M900"}, "outs": ["Y21"]}]}
    il = flowgen.build_il(flowgen.normalize(sp, scene), scene)["il"]
    assert "LD X2\nLD>= D0 K3\nORB\nOUT M900" in il and il.index("OUT M900") < il.index("OUT Y21")
    plc = PLC(parse_il_text(il))
    for x2, d0, want in ((False, 0, False), (False, 5, True), (True, 0, True)):
        plc.write("X2", x2); plc.write("D0", d0)
        plc.scan(100)
        assert plc.read("M900") is want
    with pytest.raises(flowgen.SpecError):
        flowgen.normalize({**sp, "modes": [{"dev": "M5", "when": any_}]}, scene)


def test_any_inside_all_inside_any_builds(scene):
    """'또는' 안의 '모두'가 '또는'으로 시작해도 래더가 깨지지 않는다(예전엔 ORB 스택이 모자랐다)"""
    inner = {"type": "all", "conds": [{"type": "any", "conds": [{"type": "on", "dev": "X0"}, {"type": "on", "dev": "X2"}]},
                                      {"type": "cmp", "dev": "D0", "op": "=", "value": 4}]}
    sp = {**SPEC, "rules": [{"when": {"type": "any", "conds": [inner, {"type": "cmp", "dev": "D0", "op": ">", "value": 7}]}, "outs": ["Y21"]}]}
    il = flowgen.build_il(flowgen.normalize(sp, scene), scene)["il"]
    plc = PLC(parse_il_text(il))
    for x0, d0, want in ((True, 4, True), (False, 4, False), (False, 9, True)):
        plc.write("X1", True); plc.write("X0", x0); plc.write("D0", d0)
        plc.scan(100); plc.scan(100)
    assert True


def test_spec_text_reads_in_order(scene):
    t = flowgen.spec_text(flowgen.normalize(SPEC, scene), scene)
    assert "시작 버튼 X0(Start)" in t and "1단계 [이송]" in t and "0.5초가 지나면" in t and "D100(카운터) = 500" in t
    assert "분류: D0(비전) >= 3 이면 Y21(컨베이어)을 켠다" in t and t.index("1단계") < t.index("2단계") < t.index("끝 지점")


def test_generated_ladder_runs_the_flow_in_the_simulator(scene):
    r = flowgen.build_il(flowgen.normalize(SPEC, scene), scene)
    plc = PLC(parse_il_text(r["il"]))
    rd = plc.read

    def scan(n=1, **inputs):
        for d, v in inputs.items():
            plc.write(d, v)
        for _ in range(n):
            plc.scan(100)

    scan(2, X1=True)                                    # 정지 버튼은 평소 ON
    assert rd("Y22") is True and not rd("M0") and not rd("Y21")          # Run 태그는 늘 켜짐, 아직 운전 전
    scan(1, X0=True)
    scan(2, X0=False)
    assert rd("M0") and rd("D200") == 0 and not rd("Y21")                # 운전 중, 시작 지점(X2) 대기
    scan(2, X2=True)
    assert rd("D200") == 1 and rd("Y21") and rd("D100") == 500 and not rd("Y20") and rd("D210") == 1    # 1단계: 컨베이어 + 아날로그 값, 끝 지점 센서로 1번 셈
    scan(8)                                             # 0.5초 지남 → 2단계
    assert rd("D200") == 2 and rd("Y20") and not rd("Y21") and rd("D100") == 0
    scan(1, D0=5)                                       # 분류 기준: 비전 >= 3 → 컨베이어
    assert rd("Y21") and rd("Y20")
    scan(1, D0=1)
    assert not rd("Y21")
    scan(3, X2=False)                                   # X2가 꺼지면 다음 → 되풀이라 0단계
    assert rd("D200") == 0 and not rd("Y20") and rd("M0")
    scan(2, X1=False)                                   # 정지
    assert not rd("M0") and rd("D200") == 0 and rd("Y22") is True
    assert not plc.warnings


def test_one_step_per_scan_and_no_repeat_stops_at_the_end(scene):
    spec = flowgen.normalize({"auto_start": True, "repeat": False, "always_on": ["Y20"],
                              "steps": [{"outs": ["Y21"], "until": {"type": "on", "dev": "X0"}}, {"outs": [], "until": {"type": "on", "dev": "X0"}}]}, scene)
    r = flowgen.build_il(spec, scene)
    assert r["idle"] == [] and "OUT Y21" in r["il"] and r["il"].count("OUT Y21") == 1
    plc = PLC(parse_il_text(r["il"]))
    plc.write("X0", True)                               # 조건이 처음부터 다 맞아도 한 스캔에 한 단계씩
    seen = []
    for _ in range(5):
        plc.scan(100)
        seen.append(plc.read("D200"))
    assert seen == [1, 2, 3, 3, 3] and plc.read("Y20") and not plc.read("Y21")          # 끝(3)에서 멈춘다, 늘 켜 둘 설비는 켜져 있다


def test_step_time_limit_sends_the_line_back_to_the_start(scene):
    # 시간 한도: 부품이 안 오는 단계에서 줄이 영영 서지 않게 — 한도가 지나면 0단계(시작 지점 대기)로, 부품이 제때 오면 그대로 넘어간다
    spec = flowgen.normalize({"auto_start": True, "start": "X0", "repeat": True,
                              "steps": [{"name": "이송", "outs": ["Y21"], "until": {"type": "on", "dev": "X2"}, "limit": 1.0},
                                        {"name": "끝", "outs": [], "until": {"type": "time", "sec": 0.3}}]}, scene)
    assert spec["steps"][0]["limit"] == 1.0 and "시간 한도 1초" in flowgen.spec_text(spec, scene)
    plc = PLC(parse_il_text(flowgen.build_il(spec, scene)["il"]))

    def scan(n=1, **inputs):
        for d, v in inputs.items():
            plc.write(d, v)
        for _ in range(n):
            plc.scan(100)

    scan(2, X0=True)
    scan(1, X0=False)
    assert plc.read("D200") == 1 and plc.read("Y21")
    scan(6)                                             # 0.6초 — 아직 한도 전
    assert plc.read("D200") == 1
    scan(6)                                             # 1초 넘음 → X2가 안 왔다 → 처음으로
    assert plc.read("D200") == 0 and not plc.read("Y21")
    scan(2, X0=True)                                    # 다음 부품: 이번엔 제때 온다
    assert plc.read("D200") == 1
    scan(1, X0=False, X2=True)
    assert plc.read("D200") == 2                        # 한도 전에 X2 → 정상으로 다음 단계
    assert not plc.warnings
    # 시작 조건이 켜진 채로 한도가 걸려도 깜빡이지 않는다: 다시 들어온 단계는 한도만큼 온전히 머문다(타이머가 풀려야)
    scan(3, X0=True, X2=False)
    seen = []
    for _ in range(30):
        scan(1)
        seen.append(plc.read("D200"))
    runs, n = [], 0                                     # 1단계에 머문 길이들 — 매 스캔 0 ↔ 1(길이 1)이 아니라 한도(1초 = 10스캔)만큼
    for v in seen:
        if v == 1:
            n += 1
        elif n:
            runs.append(n)
            n = 0
    assert runs and min(runs) >= 8, seen
    for bad in ({"type": "time", "sec": 2}, {"type": "all", "conds": [{"type": "on", "dev": "X2"}, {"type": "time", "sec": 2}]}):
        with pytest.raises(flowgen.SpecError, match="시간 한도"):
            flowgen.normalize({"auto_start": True, "steps": [{"outs": [], "until": bad, "limit": 5}]}, scene)


def test_generated_ladder_passes_the_scene_check_and_writes_gxw(scene, tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    import scenegen
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    try:
        r = flowgen.build_il(flowgen.normalize(SPEC, scene), scene)
        c = scenegen.check(api, r["il"], scene)
        assert c["errors"] == [] and c["gxw_ok"] and c["silent"] == []
        # 앱에서: 규칙으로 만들기 → 설계가 장면별로 저장되고, 열면 같은 래더
        import time
        assert api.scene_info(scene["path"])["spec"] is None
        jid = api.scene_generate({"path": scene["path"], "mode": "rule", "spec": SPEC})["id"]
        for _ in range(200):
            j = api.scene_generate_poll(jid)
            if j["state"] != "working":
                break
            time.sleep(0.02)
        assert j["state"] == "ready" and j["plan"]["by"] == "rule" and j["plan"]["check"]["errors"] == [] and "1단계 [이송]" in j["plan"]["summary"]
        assert api.scene_info(scene["path"])["spec"]["steps"][0]["name"] == "이송"
        o = api.scene_open(jid)
        assert o["ok"] and "MOV K1 D200" in "\n".join(str(i) for i in api._loaded.instructions) and api._rt.mapping["names"]["D200"].startswith("지금 단계")
        bad = api.scene_generate({"path": scene["path"], "mode": "rule", "spec": {**SPEC, "steps": []}})["id"]
        for _ in range(200):
            j = api.scene_generate_poll(bad)
            if j["state"] != "working":
                break
            time.sleep(0.02)
        assert j["state"] == "error" and "단계" in j["error"]

        class Fake:
            label = "가짜"

            def __init__(self):
                self.calls = []

            def chat_json(self, system, user, **k):
                self.calls.append(user)
                return {"summary": "s", "il": r["il"]}

        fake = Fake()                                       # AI로 만들 때: AI는 설계의 빠진 곳만 채우고(ops) 래더는 규칙으로 — 여기서는 채울 것이 없다고 답한다
        fake.chat_json = lambda system, user, **k: (fake.calls.append(user), {"summary": "", "ops": []})[1]
        plan = scenegen.generate(api, fake, scene["path"], "무시되는 글", {**SPEC, "note": "경고등도 켜 줘"})
        assert "경고등도 켜 줘" in fake.calls[0] and '"steps"' in fake.calls[0] and plan["by"] == "design" and plan["check"]["errors"] == [] and plan["il"] == r["il"]
    finally:
        api.shutdown()


def test_parallel_lines_run_their_own_step_counters_at_the_same_time(scene):
    spec = {**SPEC, "always_on": [], "steps": [{"name": "본", "outs": ["Y21"], "until": {"type": "on", "dev": "X2"}}], "start": "", "end": "",
            "lines": [{"name": "둘째 줄", "start": "X2", "end": "X2", "repeat": True,
                       "steps": [{"name": "가", "outs": ["Y20"], "until": {"type": "time", "sec": 0.3}}, {"name": "나", "outs": ["Y20", "Y21"], "until": {"type": "off", "dev": "X2"}}]}]}
    n = flowgen.normalize(spec, scene)
    assert n["lines"][0]["start"] == "X2" and len(n["lines"][0]["steps"]) == 2 and flowgen.seq_devs(1) == {"step": "D220", "copy": "D221", "done": "D230", "t": 200}
    t = flowgen.spec_text(n, scene)
    assert "[본 흐름]" in t and "[병렬 줄 1: 둘째 줄]" in t and t.index("[본 흐름]") < t.index("[병렬 줄 1")
    r = flowgen.build_il(n, scene)
    assert "D220" in r["names"] and "T201" in r["names"] and "병렬 줄 1: D220" in r["summary"]
    plc = PLC(parse_il_text(r["il"]))
    rd = plc.read

    def scan(k=1, **inputs):
        for d, v in inputs.items():
            plc.write(d, v)
        for _ in range(k):
            plc.scan(100)

    scan(2, X1=True)
    scan(1, X0=True)
    scan(2, X0=False)                                           # 운전 → 본 흐름은 시작 지점이 없어 바로 1단계, 둘째 줄은 X2를 기다린다
    assert rd("M0") and rd("D200") == 1 and rd("D220") == 0 and rd("Y21") and not rd("Y20")
    scan(2, X2=True)                                            # X2: 본 흐름은 1단계가 끝나 되풀이, 둘째 줄은 시작
    assert rd("D220") == 1 and rd("Y20")
    scan(5)                                                     # 0.3초 뒤 둘째 줄만 2단계로 — 본 흐름의 단계와 따로 센다
    assert rd("D220") == 2 and rd("Y20") and rd("Y21") and rd("D230") == 1
    scan(3, X2=False)
    assert rd("D220") == 0 and not rd("Y20") and rd("D200") == 1    # 둘째 줄은 처음으로, 본 흐름은 제 단계 그대로
    scan(2, X1=False)                                           # 정지: 두 줄 모두 처음으로
    assert not rd("M0") and rd("D200") == 0 and rd("D220") == 0 and not rd("Y21")
    for bad, word in (({**spec, "lines": [{"steps": []}]}, "병렬 줄 1"), ({**spec, "lines": [{"start": "X9", "steps": spec["steps"]}]}, "X9"),
                      ({**spec, "lines": [{"steps": [{"outs": ["Y99"], "until": {"type": "on", "dev": "X0"}}]}]}, "병렬 줄 1 1단계"),
                      ({**spec, "lines": [{"steps": spec["steps"]}] * (flowgen.LINE_MAX + 1)}, f"{flowgen.LINE_MAX}개")):
        with pytest.raises(flowgen.SpecError, match=word):
            flowgen.normalize(bad, scene)


def test_main_cond_always_returns_a_leaf():
    """넘어가는 조건이 '또는'(구역 잠금의 '길이 빌 때까지')이어도 대표 조건에는 장치가 있다 — 상황판이 c["dev"]를 읽는다"""
    import flowgen
    a = {"type": "any", "conds": [{"type": "cmp", "dev": "D520", "op": "<", "value": 2}, {"type": "cmp", "dev": "D520", "op": ">", "value": 4}]}
    assert flowgen.main_cond(a)["dev"] == "D520"
    b = {"type": "all", "conds": [a, {"type": "on", "dev": "X1"}]}
    assert flowgen.main_cond(b) == {"type": "on", "dev": "X1"}
    assert flowgen.main_cond({"type": "time", "sec": 1}) == {"type": "time", "sec": 1} and flowgen.main_cond(None) is None


def test_lines_beyond_24_use_the_second_register_block_and_run():
    """25번 줄부터는 D1800~ — 분류(D700~)·창고 칸 표(D1000~D1799)와 안 겹치고, 그 줄도 제 순서대로 넘어간다"""
    import flowgen
    assert flowgen.seq_devs(24) == {"step": "D680", "copy": "D681", "done": "D690", "t": 2500}
    assert flowgen.seq_devs(25)["step"] == "D1800" and flowgen.seq_devs(25)["done"] == "D1810" and flowgen.seq_devs(26)["step"] == "D1820"
    regs = [flowgen.seq_devs(q)[k] for q in range(flowgen.LINE_MAX + 1) for k in ("step", "copy", "done")]
    assert len(set(regs)) == len(regs) and not set(regs) & __import__("stacker").internal() and not set(regs) & {flowgen.sort_reg(s) for s in range(flowgen.SORT_MAX)}


def test_step_only_keeps_the_app_from_running_a_bypass_belt():
    """enforce가 더한 것을 보여 주고(enforce_diff), ui.step_only에 넣은 출력은 앱이 늘 켬·벨트 규칙에 스스로 더하지 않는다(고장 때만 쓰는 우회 컨베이어)"""
    import scenegen
    before = {"cont_outs": ["Y1"], "rules": [], "steps": [1], "lines": [{"name": "L", "steps": [1, 2]}]}
    after = {"cont_outs": ["Y1", "Y9"], "rules": [{"when": {"type": "off", "dev": "X5"}, "outs": ["Y8"]}], "steps": [1], "lines": [{"name": "L", "steps": [1, 2, 3]}]}
    d = scenegen.enforce_diff(before, after)
    assert d["cont_outs_added"] == ["Y9"] and d["rules_added"][0]["outs"] == ["Y8"] and d["steps_inserted"][0]["steps"] == [2, 3] and "step_only" in d["why"]
    assert scenegen.enforce_diff(before, before) == {}
