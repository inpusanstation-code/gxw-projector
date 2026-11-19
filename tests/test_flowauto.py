"""흐름 자동으로 잡기 — 작은 배치에서 Emitter → 컨베이어 → Remover를 따라가고, 만든 설계가 래더로 돌아가는지"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import flowauto  # noqa: E402
import flowgen  # noqa: E402


def part(i, prefab, x, z, fx=1.0, fz=0.0, length=0.0, tags=(), kind=None):
    return {"i": i, "prefab": prefab, "kind": kind or ("conveyor" if "Conveyor" in prefab else "io" if tags else "scenery"), "x": x, "z": z, "fx": fx, "fz": fz, "len": length,
            "tags": [{"name": n, "table": t, "device": d, "addr": 0} for n, t, d in tags], "group": "", "names": [n for n, _t, _d in tags]}


def world():
    """Emitter → A(→) → 분류기 → B(→) → 굽은 것 → C(↓) → Remover.  분류기에서 옆으로 빠지는 R(↓)과, 마주 오는 Z가 있다."""
    P = [part(0, "Emitter", 0, 0, tags=[("In | Emit", "outputs", "Y20")]),
         part(1, "BeltConveyor4M", 2, 0, length=4, tags=[("A | Run", "outputs", "Y21")]),
         part(2, "PopUpWheelSorter", 4.5, 0, tags=[("Sort | Left", "outputs", "Y22"), ("Sort | Drive rollers", "outputs", "Y23")]),
         part(3, "BeltConveyor4M", 7, 0, length=4, tags=[("B | Run", "outputs", "Y24"), ("B | Reverse", "outputs", "Y25")]),
         part(4, "CurvedBeltConveyor", 9.6, 0.4, tags=[("Bend | Run", "outputs", "Y26")]),
         part(5, "BeltConveyor4M", 10, 3, 0.0, 1.0, 4, tags=[("C | Run", "outputs", "Y27")]),
         part(6, "Remover", 10, 5.6, tags=[("Out | Remove", "outputs", "Y28")]),
         part(7, "BeltConveyor4M", 4.5, 2.5, 0.0, 1.0, 4, tags=[("R | Run", "outputs", "Y29")]),
         part(8, "BeltConveyor4M", 7, -1.2, -1.0, 0.0, 4, tags=[("Z | Run", "outputs", "Y2A")]),
         part(9, "DiffusePhotoelectricSensor", 1, 0.4, tags=[("A | Detected", "inputs", "X0")]),
         part(10, "DiffusePhotoelectricSensor", 8.5, 0.4, tags=[("B end | Detected", "inputs", "X1")]),
         part(11, "DiffusePhotoelectricSensor", 10.4, 4.5, tags=[("C end | Detected", "inputs", "X2")]),
         part(12, "DiffusePhotoelectricSensor", 30, 30, tags=[("Far | Detected", "inputs", "X3")]),
         part(13, "StartPushButton", 0, -3, tags=[("Start", "inputs", "X4")])]
    scene = {"name": "W", "tags": {"inputs": [{"device": t["device"], "name": t["name"], "addr": k, "part": p["prefab"]} for k, (p, t) in enumerate((p, t) for p in P for t in p["tags"] if t["table"] == "inputs")],
                                   "outputs": [{"device": t["device"], "name": t["name"], "addr": k, "part": p["prefab"]} for k, (p, t) in enumerate((p, t) for p in P for t in p["tags"] if t["table"] == "outputs")],
                                   "input_registers": [], "holding_registers": []}}
    return scene, {"parts": P, "cameras": [], "bounds": [0, 0, 10, 6]}


def test_route_follows_conveyor_directions_from_the_emitter_to_the_remover():
    scene, lay = world()
    tr = flowauto.trace(lay, lay["parts"][0])
    assert tr["parts"] == [1, 2, 3, 4, 5] and tr["end"] == 6                    # 곧게 가는 쪽(B)으로, 옆으로 빠지는 R·마주 오는 Z로는 안 간다
    r = flowauto.suggest(scene, lay)
    assert r["ok"] and r["route"] == {"parts": [1, 2, 3, 4, 5], "sensors": [9, 10, 11], "end": 6, "emitter": 0}
    sp = r["spec"]
    assert (sp["start"], sp["end"], sp["start_btn"], sp["auto_start"]) == ("X0", "X2", "X4", False)      # 첫 센서 = 시작, 마지막 = 끝, 하나뿐인 시작 버튼
    assert sp["always_on"] == ["Y20", "Y28", "Y21"]                              # Emitter · Remover · 시작 센서 앞의 컨베이어
    assert [(s["outs"], s["until"]) for s in sp["steps"]] == [(["Y23", "Y24"], {"type": "on", "dev": "X1"}), (["Y24", "Y26", "Y27"], {"type": "on", "dev": "X2"})]
    assert "Y25" not in str(sp["steps"]) and "Y22" not in str(sp["steps"])       # Reverse·분류 방향은 고르지 않는다
    assert {d for x in r["loose"] for d in x["devices"]} == {"Y22", "Y25"} and any("Y22" in w for w in r["why"])
    assert "X3" not in str(sp)                                                   # 경로에서 먼 센서는 안 쓴다


def test_the_suggested_design_passes_the_checks_and_becomes_a_ladder():
    scene, lay = world()
    sp = flowauto.suggest(scene, lay)["spec"]
    il = flowgen.build_il(flowgen.normalize(sp, scene), scene)["il"]
    assert "OUT Y24" in il and "OUT Y27" in il and "X1" in il


def test_scenes_without_an_emitter_or_with_several():
    scene, lay = world()
    lay2 = {**lay, "parts": [p for p in lay["parts"] if p["prefab"] != "Emitter"]}
    assert not flowauto.suggest(scene, lay2)["ok"]
    lay["parts"].append(part(14, "Emitter", 4.5, 1.0, tags=[("Side | Emit", "outputs", "Y2B")]))
    scene["tags"]["outputs"].append({"device": "Y2B", "name": "Side | Emit", "addr": 99, "part": "Emitter"})
    r = flowauto.suggest(scene, lay)
    assert [s["emitter"] for s in r["starts"]] == [0, 14] and r["route"]["emitter"] == 0          # 길게 이어지는 쪽이 먼저
    assert flowauto.suggest(scene, lay, 14)["route"]["parts"] == [7]                             # 고른 시작점에서 다시


class FakeLLM:
    def __init__(self, answers):
        self.answers, self.asked = list(answers), []

    def chat_json(self, system, user, **kw):
        self.asked.append((user, kw.get("history")))
        return self.answers.pop(0)


def test_ai_revises_the_design_and_is_asked_again_when_it_uses_a_device_the_scene_lacks():
    scene, lay = world()
    r0 = flowauto.suggest(scene, lay)
    good = {**r0["spec"], "always_on": ["Y20", "Y21"]}
    bad = {**r0["spec"], "always_on": ["Y99"]}
    ai = FakeLLM([{"spec": bad, "summary": "x"}, {"spec": good, "summary": "Remover는 늘 켜지 않게 했습니다"}])
    r = flowauto.revise(ai, scene, lay, r0["spec"], "Remover는 빼 줘", r0["route"])
    assert r["asked_again"] and r["spec"]["always_on"] == ["Y20", "Y21"] and "Remover" in r["summary"]
    assert "Remover는 빼 줘" in ai.asked[0][0] and "#1 BeltConveyor4M" in ai.asked[0][0] and "Y99" in ai.asked[1][0] and ai.asked[1][1]
    with pytest.raises(ValueError, match="적어"):
        flowauto.revise(FakeLLM([]), scene, lay, r0["spec"], "  ")
    with pytest.raises(flowgen.SpecError):
        flowauto.revise(FakeLLM([{"spec": bad}, {"nope": 1}]), scene, lay, r0["spec"], "x")


def test_api_suggests_from_a_scene_file(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    try:
        assert not api.scene_spec_suggest(str(tmp_path / "none.factoryio"))["ok"]
        assert not api.scene_spec_revise({"path": "x", "spec": {}, "feedback": ""})["ok"] and not api.scene_spec_poll("nope")["ok"]
    finally:
        api.shutdown()
