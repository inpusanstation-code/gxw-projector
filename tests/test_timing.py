"""타이밍 점검: 기록에서 헛도는 설비(빈손 집기 · 부품 없이 고정 · 되풀이만) 찾기 + 아이템의 층 글"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import timing  # noqa: E402


def tag(dev, name, table, role=""):
    return {"device": dev, "name": name, "table": table, "role": role}


LAY = {"parts": [
    {"i": 0, "prefab": "TwoAxisPickNPlace", "x": 0, "z": 0, "tags": [tag("Y1", "Move Z", "outputs", "Picker"), tag("X1", "Moving Z", "inputs", "Picker"),
                                                                      tag("Y2", "Grab", "outputs", "Gripper"), tag("X2", "Item detected", "inputs", "Gripper")]},
    {"i": 1, "prefab": "PositioningRightBar", "x": 5, "z": 0, "tags": [tag("Y3", "Clamp base", "outputs", "clampGroupIO"), tag("X3", "Base clamped", "inputs", "clampGroupIO")]},
    {"i": 2, "prefab": "DiffusePhotoelectricSensor", "x": 5.5, "z": 0, "tags": [tag("X9", "At clamp", "inputs")]},
    {"i": 3, "prefab": "BeltConveyor4M", "x": 20, "z": 0, "len": 4, "tags": [tag("Y9", "Conveyor", "outputs")]},
]}


def pulses(dev, times, width=1.0):
    return [e for t in times for e in ((t, dev, True), (t + width, dev, False))]


def test_gripper_that_grabs_nothing_and_clamp_without_a_part_are_found():
    ev = pulses("Y2", [10, 30, 50, 70])                       # 네 번 집었는데 '집힌 것 있음'은 한 번만
    ev += pulses("X2", [30.5], 5)
    ev += pulses("Y3", [12, 32, 52])                          # 세 번 고정했는데 곁의 센서(X9)는 한 번도 안 바뀌었다
    ev += pulses("X3", [12.4, 32.4, 52.4])                    # 되돌림 신호(Clamped)는 온다 — 그래도 부품이 없었다
    ev += pulses("Y9", [5, 25, 45, 65])                       # 컨베이어는 보지 않는다
    found = {f["dev"]: f for f in timing.analyze(sorted(ev), LAY, now=100, span=120)}
    assert set(found) == {"Y2", "Y3"}
    assert found["Y2"]["kind"] == "empty" and (found["Y2"]["acts"], found["Y2"]["bad"]) == (4, 3) and "Item detected" in found["Y2"]["text"]
    assert found["Y3"]["kind"] == "empty" and found["Y3"]["bad"] == 3 and found["Y3"]["part"] == 1
    txt = timing.text(list(found.values()))
    assert "타이밍 점검" in txt and "헛동작" in txt and "Y2(Grab)" in txt


def test_good_cycles_are_not_reported_but_no_feedback_and_churn_are():
    ok = sorted(pulses("Y2", [10, 30, 50]) + pulses("X2", [10.5, 30.5, 50.5], 4) + pulses("Y3", [12, 32, 52]) + pulses("X3", [12.3, 32.3, 52.3]) + pulses("X9", [11, 31, 51], 6))
    assert timing.analyze(ok, LAY, now=100) == []             # 부품이 올 때마다 고정하고, 집으면 집힌다
    nofb = sorted(pulses("Y3", [12, 32, 52]) + pulses("X9", [11, 31, 51], 6))      # 고정을 켰는데 Clamped가 한 번도 안 온다
    f = timing.analyze(nofb, LAY, now=100)
    assert [x["kind"] for x in f] == ["nofeedback"] and "X3" in f[0]["text"]
    churn = sorted(pulses("Y1", [10, 20, 30, 40, 50, 60, 70]) + pulses("X1", [10.2, 20.2, 30.2, 40.2, 50.2, 60.2, 70.2]) + pulses("X2", [11, 21, 31, 41, 51, 61, 71], 2))
    assert [x["kind"] for x in timing.analyze(churn, LAY, now=100, done_delta=0)] == ["churn"]      # 일곱 번 오르내렸는데 끝까지 간 것이 없다
    assert timing.analyze(churn, LAY, now=100, done_delta=2) == []
    assert timing.analyze([], LAY, now=100) == [] and timing.text([]) == ""


def test_layers_are_guessed_from_names_and_a_missing_emitter_is_said():
    st = {"items": [{"kind": "emitter", "name": "차체 원자재 투입 (Emit)", "parts": ["RawMaterialMetal"], "bases": ["None"]},
                    {"kind": "emitter", "name": "포탑 원자재 투입 (Emit)", "parts": ["RawMaterialBlue"], "bases": ["None"]}]}
    lay = {"parts": [{"prefab": "PositioningRightBar", "tags": [tag("Y26", "Clamp lid", "outputs"), tag("Y28", "Clamp base", "outputs")]},
                     {"prefab": "TwoAxisPickNPlace", "tags": [tag("Y4C", "팔레트 적재 로봇 (Grab)", "outputs")]}]}
    t = timing.layers(st, lay)
    rows = {ln.split(":")[0]: ln for ln in t.splitlines()}
    assert "차체" in rows["가운데(middle)"] and "Y28(Clamp base)" in rows["가운데(middle)"]
    assert "포탑" in rows["위(top)"] and "Y26(Clamp lid)" in rows["위(top)"]
    assert "Emitter가 이 장면에 없다" in rows["아래(bottom)"] and "Y4C" in rows["아래(bottom)"]      # 팔레트를 다루는 설비는 있는데 내보내는 Emitter가 없다
    two = timing.layers(st, {"parts": [lay["parts"][0]]})     # 팔레트가 없는 장면: 몸통이 아래, 뚜껑이 위
    assert "아래(bottom): 차체" in two and "가운데(middle):" not in two
    assert timing.layers({"items": []}, {"parts": []}) == ""
