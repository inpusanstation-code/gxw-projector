"""창고 칸 번호 · 칸 표(stacker.py) — 구역 규칙으로 넣을 칸 고르기 · 칸에 적기 · 오래된 것부터 꺼내기를 시뮬레이터로"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import flowgen  # noqa: E402
import stacker  # noqa: E402
from gxw_ladder import factoryio  # noqa: E402
from gxw_ladder.ilcsv import parse_il_text  # noqa: E402
from gxw_ladder.plc import PLC  # noqa: E402
from test_factoryio import scene_xml  # noqa: E402

# 시험 장면: X0 Start · X1 Stop · X2 Running / Y20 · Y21 · Y22 / D0 비전(아날로그 센서) / D100 카운터(아날로그 출력 = 여기서는 크레인 Target)
R = stacker.regs(0)
SPEC = {"auto_start": True, "steps": [{"name": "쉼", "outs": [], "until": {"type": "time", "sec": 60}}],
        "lines": [{"name": "넣기", "start": "X0", "steps": [
                      {"name": "입고 자리", "sets": [{"dev": "D100", "value": 55}], "until": {"type": "time", "sec": 0.2}},
                      {"name": "칸으로", "sets": [{"dev": "D100", "from": R["store_lock"]}], "until": {"type": "time", "sec": 0.3}},
                      {"name": "돌아가기", "sets": [{"dev": "D100", "value": 55}], "until": {"type": "time", "sec": 0.2}}]},
                  {"name": "꺼내기", "start": "X2", "steps": [
                      {"name": "칸으로", "sets": [{"dev": "D100", "from": R["pick_lock"]}], "until": {"type": "time", "sec": 0.3}},
                      {"name": "돌아가기", "sets": [{"dev": "D100", "value": 55}], "until": {"type": "time", "sec": 0.2}}]}],
        "stackers": [{"name": "크레인", "target": "D100",
                      "zones": [{"name": "짝수", "slots": "1-3", "when": {"type": "bit", "dev": "D0", "bit": 0, "value": 0}}, {"name": "나머지", "slots": "10~12"}],
                      "store": {"line": 1, "lock": 2, "put": 3, "code_from": "D0"},
                      "retrieve": {"line": 2, "lock": 1, "take": 2, "order": "oldest"}}]}


@pytest.fixture
def scene(tmp_path):
    p = tmp_path / "S.factoryio"
    p.write_text(scene_xml(), encoding="utf-8")
    return factoryio.read_scene(p)


def test_slot_helpers():
    assert stacker.parse_slots("1-3, 10~12, 99, x, 2") == [1, 2, 3, 10, 11, 12]
    assert stacker.slots_text([1, 2, 3, 10, 12]) == "1-3, 10, 12"
    assert stacker.cell_pos(1) == (1, 1) and stacker.cell_pos(10) == (1, 2) and stacker.cell_pos(9) == (9, 1)
    assert stacker.cell_pos(7, order="col") == (2, 1)


def test_store_by_zone_and_retrieve_oldest(scene):
    norm = flowgen.normalize(SPEC, scene)
    st = norm["stackers"][0]
    assert st["cells"] == 54 and st["zones"][0]["slots"] == [1, 2, 3] and st["store"]["code_from"] == "D0"
    assert "창고 1 [크레인]" in flowgen.spec_text(norm, scene)
    r = flowgen.build_il(norm, scene)
    plc = PLC(parse_il_text(r["il"]))
    rd = plc.read

    def scan(n=1, **inp):
        for d, v in inp.items():
            plc.write(d, v)
        for _ in range(n):
            plc.scan(100)

    def store(code):
        scan(1, D0=code, X0=True)                                  # 0 → 1단계(입고 자리)
        scan(1, X0=False)                                          # → 2단계: 칸을 잠그고 크레인을 그 칸으로
        assert rd("D100") == rd(R["store_lock"]) != 0
        scan(6)

    scan(2)
    assert rd(R["store"]) == 1 and rd(R["pick"]) == 0              # 빈 창고: 넣을 칸 1, 꺼낼 칸 없음
    for code in (2, 4, 6):
        store(code)
    assert [rd(R["occ"](n)) for n in (1, 2, 3)] == [2, 4, 6] and rd(R["count"]) == 3
    store(8)                                                       # 짝수 구역이 가득 → 다음 구역(기본)
    store(5)                                                       # 홀수 → 기본 구역
    assert rd(R["occ"](10)) == 8 and rd(R["occ"](11)) == 5 and rd(R["count"]) == 5 and rd(R["store"]) == 12
    assert rd(R["pick"]) == 1                                      # 가장 오래된 것
    scan(1, X2=True)
    assert rd("D100") == 1 and rd(R["pick_lock"]) == 1             # 꺼내러 1번 칸으로
    scan(1, X2=False)
    scan(8)
    assert rd(R["occ"](1)) == 0 and rd(R["count"]) == 4 and rd(R["pick"]) == 2
    assert rd(R["store"]) == 12                                    # 지금 값(5)은 홀수 → 기본 구역의 빈 칸
    scan(1, D0=4)
    assert rd(R["store"]) == 1                                     # 짝수 → 비워진 1번 칸
    assert not plc.warnings


def test_min_count_holds_retrieve_until_enough(scene):
    # 사용자: "꺼내기를 3개 이상이면 꺼내는 걸로 했는데도 출고를 안 한다" — 그 칸은 '넣은 값' 조건이었다. 개수 조건은 min_count
    spec = {**SPEC, "stackers": [{**SPEC["stackers"][0], "retrieve": {**SPEC["stackers"][0]["retrieve"], "min_count": 3}}]}
    norm = flowgen.normalize(spec, scene)
    assert norm["stackers"][0]["retrieve"]["min_count"] == 3 and "3개 이상일 때만" in flowgen.spec_text(norm, scene)
    plc = PLC(parse_il_text(flowgen.build_il(norm, scene)["il"]))
    for d, v in ((R["occ"](1), 1), (R["occ"](2), 1), (R["count"], 2)):
        plc.write(d, v)
    plc.scan(100)
    assert plc.read(R["pick"]) == 0                                # 2칸 — 아직 안 꺼냄
    plc.write(R["occ"](3), 1); plc.write(R["count"], 3); plc.scan(100)
    assert plc.read(R["pick"]) != 0                                # 3칸 — 꺼낼 칸이 생김


def test_bad_config_is_refused(scene):
    bad = {**SPEC, "stackers": [{**SPEC["stackers"][0], "target": "D999"}]}
    with pytest.raises(flowgen.SpecError, match="Target"):
        flowgen.normalize(bad, scene)
    bad = {**SPEC, "stackers": [{**SPEC["stackers"][0], "store": {"line": 1, "lock": 9, "put": 3}}]}
    with pytest.raises(flowgen.SpecError, match="단계까지"):
        flowgen.normalize(bad, scene)


def test_guess_hooks_from_a_twin_cell_like_design(scene):
    spec = {**SPEC, "lines": [{"name": "적재", "start": "X0", "steps": [
                {"name": "a", "sets": [{"dev": "D100", "value": 55}], "until": {"type": "time", "sec": 1}},
                {"name": "b", "sets": [{"dev": "D100", "value": 0, "add_done": True}], "until": {"type": "time", "sec": 1}},
                {"name": "c", "sets": [{"dev": "D100", "value": 0, "add_done": True}], "until": {"type": "time", "sec": 1}},
                {"name": "d", "sets": [{"dev": "D100", "value": 55}], "until": {"type": "time", "sec": 1}}]},
            {"name": "출고", "start": "X2", "steps": [
                {"name": "a", "sets": [{"dev": "D100", "value": 1}], "until": {"type": "time", "sec": 1}},
                {"name": "b", "sets": [{"dev": "D100", "value": 1}], "until": {"type": "time", "sec": 1}},
                {"name": "c", "sets": [{"dev": "D100", "value": 55}], "until": {"type": "time", "sec": 1}}]}], "stackers": []}
    g = stacker.guess_hooks(flowgen.normalize(spec, scene), "D100")
    assert g["store"] == {"line": 1, "lock": 2, "put": 4, "name": "적재"} and g["retrieve"] == {"line": 2, "lock": 1, "take": 3, "name": "출고"}
