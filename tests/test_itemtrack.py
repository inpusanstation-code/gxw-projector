"""아이템 추적: 센서가 바뀐 순간으로 아이템이 어느 구간에 있는지 추정 — 순서대로 넘기기 · 멈춤 판정 · AI에게 줄 글"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import itemtrack  # noqa: E402

NORM = {"start": "X1", "steps": [{"name": "이송", "outs": ["Y1"], "until": {"type": "on", "dev": "X2"}},
                                 {"name": "기다림", "outs": [], "until": {"type": "time", "sec": 2}},
                                 {"name": "가공", "outs": ["Y2"], "until": {"type": "off", "dev": "X3"}},
                                 {"name": "배출", "outs": ["Y3"], "until": {"type": "on", "dev": "X4"}}],
        "lines": [{"name": "옆줄", "start": "", "steps": [{"name": "a", "outs": [], "until": {"type": "on", "dev": "X8"}},
                                                         {"name": "b", "outs": [], "until": {"type": "on", "dev": "X8"}},
                                                         {"name": "c", "outs": [], "until": {"type": "on", "dev": "X9"}}]}]}


def test_checkpoints_follow_the_design_and_skip_time_steps():
    cps = itemtrack.checkpoints(NORM)
    assert [(c["dev"], c["edge"], c["k"]) for c in cps[0]] == [("X1", "on", 0), ("X2", "on", 1), ("X3", "off", 3), ("X4", "on", 4)]
    assert [(c["dev"], c["k"]) for c in cps[1]] == [("X8", 1), ("X9", 3)]            # 같은 센서를 잇달아 기다리면 한 지점


def test_items_advance_in_order_and_the_one_left_behind_is_stuck():
    t = itemtrack.Tracker(itemtrack.checkpoints(NORM), {"X2": "가공기 | 입구"}, ["본 흐름", "옆줄"])
    v = {"X1": False, "X2": False, "X3": True, "X4": False, "X8": False, "X9": False}   # X3은 평소 켜져 있는 센서
    t.feed(v, 0)
    assert t.view(0) == []                                                            # 처음 본 값으로는 아이템을 만들지 않는다
    t.feed({**v, "X1": True}, 1)                                                      # 아이템 1이 시작 지점에
    t.feed(v, 2)
    t.feed({**v, "X2": True}, 5)                                                      # 1이 X2에 (구간 4초)
    t.feed({**v, "X1": True}, 6)                                                      # 아이템 2
    t.feed(v, 7)
    t.feed({**v, "X3": False}, 9)                                                     # 1이 X3을 가림(꺼짐 = 도착)
    items = {i["id"]: i for i in t.view(10)}
    assert items[1]["at"]["dev"] == "X3" and items[1]["next"]["dev"] == "X4" and items[1]["next_k"] == 4
    assert items[2]["at"]["dev"] == "X1" and items[2]["next"] == {"dev": "X2", "name": "가공기 | 입구"} and not items[2]["stuck"]
    assert t.typical(0, 1) == 4.0
    late = {i["id"]: i for i in t.view(40)}                                           # 2는 보통 4초인 구간에 34초째
    assert late[2]["stuck"] and late[2]["secs"] == 34 and late[2]["frac"] <= 0.92
    t.feed({**v, "X3": False, "X4": True}, 41)                                        # 1이 끝 지점에
    assert {i["id"]: i for i in t.view(42)}[1]["done"]
    t.feed({**v, "X3": False, "X4": True}, 50)
    assert {i["id"]: i["done"] for i in t.view(50)} == {1: True, 2: False}             # 끝난 것은 '완료'로 잠깐 남는다
    t.feed({**v, "X3": False, "X4": True}, 80)
    assert [i["id"] for i in t.view(80)] == [2]                                       # 그 뒤 사라진다
    t.note_done([0, 0], 81)                                                           # 줄의 완료 횟수가 늘면 가장 앞선 아이템이 완료
    t.note_done([1, 0], 82)
    two = t.view(83)[0]
    assert two["id"] == 2 and two["done"] and not two["stuck"]
    t.reset()
    assert t.view(51) == []


def test_item_text_says_where_it_stopped_and_that_the_sequencer_is_elsewhere():
    t = itemtrack.Tracker(itemtrack.checkpoints(NORM), {"X1": "입구 | 도착", "X2": "가공기 | 입구"})
    v = {"X1": False, "X2": False, "X3": True, "X4": False}
    t.feed(v, 0)
    t.feed({**v, "X1": True}, 1)
    it = t.view(31)[0]
    line = {"k": 3, "n": 4, "step": "가공", "zones": [{"steps": [{"k": 1, "name": "이송", "outs": ["Y1(컨베이어)"], "wait": "X2 켜지면"}]}]}
    txt = itemtrack.item_text(it, line, ["Y1 = OFF   입구 컨베이어 (BeltConveyor4M, 0.4 m)"])
    assert "아이템 #1" in txt and "X1(도착)" in txt and "30초째" in txt and "X2(입구)" in txt and "멈춰 있다" in txt
    assert "1단계 '이송'" in txt and "Y1(컨베이어)" in txt
    assert "지금 3/4단계" in txt and "입구(시작 지점)에서 차례를 기다리며" in txt and "start_outs" in txt   # 입구에 쌓인 아이템 — Emitter를 한 번에 하나씩 내게
    mid = {**it, "idx": 1, "next_k": 3}
    assert "돌고 있지 않으므로" in itemtrack.item_text(mid, {**line, "k": 4}, [])       # 줄 가운데의 아이템인데 순서 회로는 다른 단계에 있다
    assert "Y1 = OFF" in txt and "Factory IO 설비 설정" in txt


def test_speed_button_is_read_from_the_toolbar_colours():
    """배속 적용 여부: 도구 막대의 초록 단추 수(정지 단추 + 스톱워치) — 태그가 없어도 알 수 있게"""
    Image = __import__("pytest").importorskip("PIL.Image")
    from gxw_ladder import fioview

    def bar(greens):
        im = Image.new("RGB", (1920, 1080), (40, 42, 46))
        for x in greens:
            for xx in range(x, x + 50):
                for yy in range(0, 60):
                    im.putpixel((xx, yy), (130, 193, 168))
        return im

    assert fioview.green_runs(bar([1318, 1469])) == 2          # 실행 중 + 배속 적용
    assert fioview.green_runs(bar([1318])) == 1                # 실행 중, 배속 꺼짐
    assert fioview.green_runs(bar([])) == 0                    # 실행 중이 아님
    assert fioview.green_runs(bar([200])) == 0                 # 왼쪽 절반은 보지 않는다


def test_flicker_reset_and_machine_driven_sensors_do_not_make_phantom_items():
    """한 아이템이 지나가며 센서가 깜빡여도 하나 · 리셋 직후의 변화는 세지 않음 · 뒤쪽 센서가 혼자 켜져도 아이템을 만들지 않음"""
    t = itemtrack.Tracker(itemtrack.checkpoints(NORM))
    v = {"X1": False, "X2": False, "X3": True, "X4": False}
    t.feed(v, 0)
    t.feed({**v, "X1": True}, 1.0)
    t.feed(v, 1.2)
    t.feed({**v, "X1": True}, 1.4)                                                    # 0.4초 뒤 또 — 같은 아이템
    t.feed(v, 1.5)
    assert len(t.view(2)) == 1
    t.feed({**v, "X4": True}, 3)                                                      # 끝 센서가 혼자(설비가 움직여서) — 두 칸 넘게 뒤의 아이템은 안 옮긴다, 새로 만들지도 않는다
    one = t.view(3)
    assert len(one) == 1 and one[0]["at"]["dev"] == "X1" and not one[0]["done"]
    t.feed({**v, "X3": False}, 4)                                                     # 한 칸 건너뛴 것(X2를 못 봄)은 이어 준다
    assert t.view(4)[0]["at"]["dev"] == "X3"
    t.reset(quiet=5)
    import time
    now = time.time()
    t.feed(v, now)
    t.feed({**v, "X1": True}, now + 1)                                                # 리셋되는 동안의 변화
    assert t.view(now + 2) == []
    t.feed(v, now + 6)
    t.feed({**v, "X1": True}, now + 7)
    assert len(t.view(now + 8)) == 1


def test_a_side_line_end_is_a_merge_not_done_and_counted_lines_wait_for_the_end_counter():
    """병렬 줄의 끝 = 본 흐름으로 넘어감(완료 아님) · 끝 지점 센서가 있는 줄은 마지막 센서에 닿아도 완료가 아니다(완료 횟수가 늘어야)"""
    t = itemtrack.Tracker(itemtrack.checkpoints(NORM), {}, ["본 흐름", "옆줄"], counted=[True, False])
    v = {"X1": False, "X2": False, "X3": True, "X4": False, "X8": False, "X9": False}
    t.feed(v, 0)
    t.feed({**v, "X1": True}, 1)
    t.feed({**v, "X1": True, "X2": True}, 3)
    t.feed({**v, "X2": True, "X3": False}, 5)
    t.feed({**v, "X3": False, "X4": True}, 7)                 # 본 흐름의 마지막 센서 — 아직 완료가 아니다
    main = [i for i in t.view(8) if i["line"] == 0][0]
    assert main["at"]["dev"] == "X4" and not main["done"] and not main["stuck"]
    t.note_done([0, 0], 8)
    t.note_done([1, 0], 9)                                    # 끝 지점을 지나 완료 횟수가 늘었다
    main = [i for i in t.view(10) if i["line"] == 0][0]
    assert main["done"] and not main["merged"]
    t.feed({**v, "X8": True}, 11)                             # 옆줄
    t.feed({**v, "X8": True, "X9": True}, 13)
    side = [i for i in t.view(14) if i["line"] == 1][0]
    assert side["done"] and side["merged"]                    # 옆줄의 끝은 합류


def test_an_item_missed_at_the_start_is_picked_up_at_the_next_sensor_that_sees_parts():
    """첫 센서를 놓친 아이템(리셋 직후)은 부품을 직접 보는 다음 센서에서 다시 잡는다 — 설비의 신호가 혼자 바뀐 것으로는 만들지 않는다"""
    pf = {"X1": "DiffusePhotoelectricSensor", "X2": "MachiningCenter", "X3": "RetroreflectivePhotoelectricSensor", "X4": "InductiveSensor"}
    t = itemtrack.Tracker(itemtrack.checkpoints(NORM), {}, ["본 흐름", "옆줄"], prefabs=pf)
    v = {"X1": False, "X2": False, "X3": True, "X4": False, "X8": False, "X9": False}
    t.feed(v, 0)
    t.feed({**v, "X2": True}, 2)                              # 가공기의 신호(부품을 보는 센서가 아님)가 혼자 — 아이템을 만들지 않는다
    assert t.view(3) == []
    t.feed({**v, "X2": True, "X3": False}, 5)                 # 반사형 센서가 부품에 가려졌다 — 놓친 아이템을 여기서 잡는다
    got = t.view(6)
    assert len(got) == 1 and got[0]["at"]["dev"] == "X3" and not got[0]["origin"]
    t.feed({**v, "X2": True, "X3": False, "X4": True}, 8)     # 그 아이템이 다음(유도형) 센서로
    assert [i["at"]["dev"] for i in t.view(9)] == ["X4"]
    t.feed({**v, "X1": True}, 10)                             # 새 아이템
    t.feed({**v, "X1": True, "X3": False}, 12)                # 사이의 X2를 못 봤어도 부품을 보는 센서면 그 아이템을 넘긴다(새로 만들지 않는다)
    two = sorted(t.view(13), key=lambda i: i["id"])
    assert len(two) == 2 and two[1]["at"]["dev"] == "X3"


def test_item_keeps_its_number_across_split_lines():
    """줄을 구간으로 나눈 설계: 앞 줄의 마지막 센서 = 다음 줄의 첫 센서 → 새 아이템을 만들지 않고 같은 아이템이 넘어간다(줄 처리 순서와 상관없이)."""
    import itemtrack
    mk = lambda *d: [{"dev": x, "edge": "on", "k": i} for i, x in enumerate(d)]      # noqa: E731
    for order in ((("A", mk("S1", "S2", "S3")), ("B", mk("S3", "S4")), ("C", mk("S4", "S5"))),
                  (("B", mk("S3", "S4")), ("C", mk("S4", "S5")), ("A", mk("S1", "S2", "S3")))):
        t = itemtrack.Tracker([c for _n, c in order], {}, [n for n, _c in order], counted=[False] * 3, prefabs={})
        v, now, seen = {f"S{i}": False for i in range(1, 6)}, 100.0, []
        t.feed(v, now)
        for s in ("S1", "S2", "S3", "S4", "S5"):
            now += 2; v[s] = True; t.feed(v, now); now += 0.7; v[s] = False; t.feed(v, now)
            vw = t.view(now)
            assert len(vw) == 1 and vw[0]["id"] == 1                 # 끝까지 아이템 하나, 번호 그대로
            seen.append((vw[0]["line_name"], vw[0]["state"]))
        assert seen == [("A", "moving"), ("A", "moving"), ("B", "moving"), ("C", "moving"), ("C", "done")]
        assert vw[0]["path"] == ["A", "B"] and not vw[0]["merged"] or vw[0]["line"] > 0


def test_item_pushed_out_is_done_when_its_line_goes_back_to_idle():
    # 검사 줄(시작 X1)과 불량 배출 줄(조건으로 시작 — X1을 기다렸다가 푸셔 X2·X3)이 같은 센서를 본다
    cps = [[{"dev": "X1", "edge": "on", "k": 0}, {"dev": "X9", "edge": "on", "k": 1}],
           [{"dev": "X1", "edge": "on", "k": 1}, {"dev": "X2", "edge": "on", "k": 3}, {"dev": "X3", "edge": "on", "k": 4}]]
    t = itemtrack.Tracker(cps, prefabs={"X1": "DiffuseSensor Photoelectric", "X9": "Photoelectric"})
    v = {"X1": False, "X9": False, "X2": False, "X3": False}
    t.feed({**v, "_steps": [0, 0]}, 100.0)
    t.feed({**v, "X1": True, "_steps": [1, 0]}, 101.0)        # 좋은 제품: 불량 줄은 쉬는 중 → 그 줄에 헛것을 만들지 않는다
    assert [(it["line"], it["idx"]) for it in t.items] == [(0, 0)]
    t.feed({**v, "X9": True, "_steps": [1, 0]}, 103.0)
    t.feed({**v, "_steps": [0, 0]}, 104.0)
    t.feed({**v, "_steps": [0, 1]}, 110.0)                    # 불량 판정 → 불량 줄이 X1을 기다린다
    t.feed({**v, "X1": True, "_steps": [0, 2]}, 111.0)
    bad = [it for it in t.items if it["line"] == 1]
    assert len(bad) == 1 and not bad[0]["done"]
    t.feed({**v, "X2": False, "_steps": [0, 3]}, 112.0)
    t.feed({**v, "_steps": [0, 0]}, 115.0)                    # 푸셔가 밀고 돌아와 줄이 0단계로 → 그 아이템은 나갔다
    assert bad[0]["done"] and not any(x["stuck"] for x in t.view(400.0))
