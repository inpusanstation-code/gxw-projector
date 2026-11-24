"""설비가 움직이는 조건(triggers.py) · 투입 속도 맞추기(pace.py)"""
import flowauto
import flowgen
import pace
import pytest
import triggers


def _scene():
    tag = lambda d, n: {"device": d, "name": n}  # noqa: E731
    return {"tags": {"inputs": [tag("X0", "In | Arrived"), tag("X1", "QC | At pusher"), tag("X2", "QC | End")],
                     "outputs": [tag("Y20", "In | Belt"), tag("Y21", "QC | Belt"), tag("Y22", "QC | Pusher"), tag("Y23", "In | Emitter")],
                     "input_registers": [], "holding_registers": []}}


def _layout():
    t = lambda d, n, tb: {"device": d, "name": n, "table": tb}  # noqa: E731
    mk = lambda i, prefab, x, tags, kind="": {"i": i, "key": f"K{i}", "prefab": prefab, "x": x, "z": 0.0, "kind": kind, "tags": tags}  # noqa: E731
    return {"parts": [mk(0, "BeltConveyor4M", 2.0, [t("Y20", "In | Belt", "outputs")], "conveyor"),
                      mk(1, "DiffuseSensor", 0.0, [t("X0", "In | Arrived", "inputs")]),
                      mk(2, "DiffuseSensor", 6.0, [t("X1", "QC | At pusher", "inputs")]),
                      mk(3, "BeltConveyor4M", 6.0, [t("Y21", "QC | Belt", "outputs")], "conveyor"),
                      mk(4, "Pusher", 6.0, [t("Y22", "QC | Pusher", "outputs")]),
                      mk(5, "DiffuseSensor", 12.0, [t("X2", "QC | End", "inputs")]),
                      mk(6, "Emitter", 0.0, [t("Y23", "In | Emitter", "outputs")])]}


def _spec():
    return {"auto_start": True, "start": "X0", "start_outs": ["Y23"], "always_on": [],
            "steps": [{"name": "들이기", "outs": ["Y20"], "until": {"type": "on", "dev": "X1"}},
                      {"name": "넘기기", "outs": ["Y20", "Y21"], "until": {"type": "time", "sec": 2}},
                      {"name": "끝까지", "outs": ["Y21"], "until": {"type": "on", "dev": "X2"}}]}


def test_each_output_says_what_turns_it_on_and_off():
    norm = flowgen.normalize(_spec(), _scene())
    rows = {r["part"]: r for r in triggers.table(norm, _layout())}
    belt = rows[0]["outs"][0]["ways"][0]                      # 1~2단계를 한 덩이로: 줄의 시작이 켜고, 2단계의 시간이 끈다
    assert (belt["kind"], belt["k1"], belt["k2"]) == ("run", 1, 2) and belt["on"]["path"] == "start" and belt["off"]["path"] == "steps.1.until"
    qc = rows[3]["outs"][0]["ways"][0]
    assert qc["on"]["devs"] == ["X1"] and qc["on"]["path"] == "steps.0.until" and "X2" in qc["off"]["text"]
    assert rows[6]["outs"][0]["ways"][0]["kind"] == "feed"
    assert rows[4]["unused"] and rows[4]["can_auto"] and not rows[0]["unused"]          # 푸셔는 설계가 안 쓴다 → 자동으로 잡을 수 있는 종류
    assert rows[3]["trig_parts"] == [2, 5]


def test_edit_one_condition_and_rebuild():
    spec, scene = _spec(), _scene()
    new = flowauto.apply_ops(spec, triggers.edit_ops("steps.1.until", triggers.cond_from({"type": "on", "dev": "x2"})))
    assert new["steps"][1]["until"] == {"type": "on", "dev": "X2"}
    flowgen.build_il(flowgen.normalize(new, scene), scene)
    assert flowauto.apply_ops(spec, triggers.edit_ops("start", {"type": "on", "dev": "X1"}))["start"] == "X1"
    for bad in (lambda: triggers.cond_from({"type": "on"}), lambda: triggers.cond_from({"type": "time", "sec": 0}),
                lambda: triggers.edit_ops("steps.1.outs", {"type": "on", "dev": "X1"}), lambda: triggers.edit_ops("start", {"type": "time", "sec": 1})):
        with pytest.raises(ValueError):
            bad()


def test_estimate_uses_distance_and_step_times():
    norm = flowgen.normalize(_spec(), _scene())
    est = pace.estimate(norm, _layout(), 1.0)[0]
    assert est["work_s"] == pytest.approx(6 / 0.6 + 2 + 6 / 0.6, abs=0.2)             # 6 m ÷ 0.6 m/s + 2초 + 6 m
    assert pace.estimate(norm, _layout(), 4.0)[0]["work_s"] == pytest.approx(2.5 + 2 + 2.5, abs=0.2)    # 4배속이면 움직임은 4배 빠르다(시간 단계는 그대로)


def _settings(interval):
    return {"items": [{"id": "E1", "kind": "emitter", "name": "원료", "values": {"MinTimeToEmit": str(interval), "MaxTimeToEmit": str(interval), "UpTo": "0"}, "parts": ["RawMaterialBlue"]},
                      {"id": "E2", "kind": "emitter", "name": "팔레트", "values": {"MinTimeToEmit": "60", "MaxTimeToEmit": "60", "UpTo": "0"}, "parts": ["None"], "bases": ["Pallet"]}]}


def test_meter_takes_gate_waiting_out_and_plan_matches_the_bottleneck():
    m = pace.Meter()
    t = 1000.0
    def lap(work, gate):                                      # 가: 일 work초 + 다음 구간을 gate초 기다림 / 나: 30초
        nonlocal t
        for k, w, dur in ((1, {"type": "on", "dev": "X1"}, work), (2, {"type": "cmp", "dev": "D220"}, gate), (0, None, 1)):
            for _ in range(int(dur * 2)):
                m.feed([{"name": "가", "k": k, "wait": w}, {"name": "나", "k": 1 if (t % 31) < 30 else 0, "wait": {"type": "time"}}], t)
                t += 0.5
    m.feed([{"name": "가", "k": 0, "wait": None}, {"name": "나", "k": 0, "wait": None}], t)
    for _ in range(4):
        lap(10, 20)
    rows = {r["line"]: r for r in m.rows()}
    assert rows["가"]["cycles"] >= 3 and rows["가"]["work_s"] == pytest.approx(10, abs=1) and rows["가"]["gate"] >= 0.5
    assert rows["나"]["work_s"] == pytest.approx(30, abs=1.5)
    p = pace.plan(m.rows(), [], _settings(8), 4.0)
    assert p["source"] == "measured" and p["neck"] == "나" and p["need"] and "가" in p["jam"]
    assert p["interval"] == pytest.approx(30 * 4 * pace.MARGIN, abs=8)
    assert {c["id"] for c in p["changes"]} == {"E1"} and len(p["changes"]) == 2          # 빈 팔레트 Emitter는 건드리지 않는다
    assert not pace.plan(m.rows(), [], _settings(p["interval"]), 4.0)["need"]            # 맞춘 뒤에는 바꿀 것이 없다
    est = pace.plan([], [{"line": "가", "work_s": 12.0}], _settings(8), 2.0)              # 잰 것이 없으면 어림으로
    assert est["source"] == "estimate" and est["need"] and est["interval"] == 28


def test_unchecking_every_value_is_a_change_meaning_never():
    import routines
    import sortcfg
    sens = [{"dev": "D4", "word": True, "values": {"2": "파랑 뚜껑"}}, {"dev": "D9", "word": True}]
    assert sortcfg.cond_of({"dev": "D4", "op": "=", "values": []}, sens) == routines.NEVER      # 체크를 모두 해제 = 어느 값에도 움직이지 않음(오류가 아니다)
    with pytest.raises(ValueError):
        sortcfg.cond_of({"dev": "D9", "op": "=", "values": []}, sens)                          # 숫자를 적는 칸은 비우면 안 된다
