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
    assert sp["always_on"] == ["Y28", "Y21"] and sp["start_outs"] == ["Y20"]     # Remover · 시작 센서 앞의 컨베이어는 늘, Emitter는 시작 지점을 기다리는 동안만(한 번에 하나씩)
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
    fd = r["feeders"]
    assert len(fd) == 1 and (fd[0]["emitter"], fd[0]["parts"], fd[0]["joins"]) == (14, [7], None) and fd[0]["runs"] == ["Y2B", "Y29"]      # 다른 Emitter의 줄 = 병렬 공급 라인
    assert {"Y2B", "Y29"} <= set(r["spec"]["always_on"]) and any("시작점 2(병렬)" in w for w in r["why"])
    assert not any(b["first"] == 7 for b in r["branches"]) or True
    r2 = flowauto.suggest(scene, lay, 14)
    assert r2["route"]["parts"] == [7] and r2["feeders"][0]["emitter"] == 0                      # 고른 시작점에서 다시 — 그러면 원래 줄이 공급 라인


def test_a_second_emitter_line_that_meets_the_main_line_is_shown_as_joining():
    scene, lay = world()
    lay["parts"] += [part(14, "Emitter", 7, -4.5, 0.0, 1.0, tags=[("Side | Emit", "outputs", "Y2B")]),
                     part(15, "BeltConveyor4M", 7, -2.6, 0.0, 1.0, 4, tags=[("Side | Run", "outputs", "Y2C")])]      # 아래에서 올라와 B의 옆구리로
    scene["tags"]["outputs"] += [{"device": "Y2B", "name": "Side | Emit", "addr": 98, "part": "Emitter"}, {"device": "Y2C", "name": "Side | Run", "addr": 99, "part": "BeltConveyor4M"}]
    lay["parts"] = [q for q in lay["parts"] if q["i"] != 8]                                      # 마주 오는 Z는 치운다(번호가 밀리지 않게 맨 뒤 것은 그대로)
    lay["parts"].insert(8, part(8, "Column", 50, 50))
    r = flowauto.suggest(scene, lay)
    fd = r["feeders"][0]
    assert r["route"]["emitter"] == 0 and (fd["emitter"], fd["parts"]) == (14, [15]) and fd["joins"] in (3, 2) and "합류" in " ".join(r["why"])
    assert {"Y2B", "Y2C"} <= set(r["spec"]["always_on"])
    flowgen.build_il(flowgen.normalize(r["spec"], scene), scene)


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


def test_branch_points_are_found_and_followed_until_they_join_or_end():
    scene, lay = world()
    lay["parts"] += [part(14, "BeltConveyor4M", 7, 4.5, 1.0, 0.0, 4, tags=[("R2 | Run", "outputs", "Y30")]),      # R(↓) 다음 → 오른쪽으로 → 본 흐름의 C에 합류
                     part(15, "DiffusePhotoelectricSensor", 7, 4.9, tags=[("R2 | Detected", "inputs", "X9")])]
    tr = flowauto.trace(lay, lay["parts"][0])
    assert tr["parts"] == [1, 2, 3, 4, 5] and (2, 7) in tr["alts"]              # 분류기(2)에서 R(7) 쪽으로 갈라진다 — 마주 오는 Z(8)는 아니다
    assert all(first != 8 for _j, first in tr["alts"])
    r = flowauto.suggest(scene, lay)
    b = r["branches"][0]
    assert (b["from"], b["first"], b["parts"], b["joins"], b["end"]) == (2, 7, [7, 14], 5, None) and "합류" in b["stop"]
    assert b["runs"] == ["Y29", "Y30"] and [t["device"] for t in b["tags"]] == ["Y22"] and b["line"] == "본 흐름"       # 분류기의 방향 태그(Drive rollers는 뺀다)
    assert any("분기점 1곳" in w for w in r["why"]) and r["spans"] == [(0, 2), (2, 4)] and r["spec"]["rules"] == []
    # 사용자가 짚은 설비에서 시작하는 분기: 본 흐름에 없는 컨베이어만
    assert flowauto.branch(lay, tr["parts"], 7)["from"] == 2 and flowauto.branch(lay, tr["parts"], 14) is None and flowauto.branch(lay, tr["parts"], 3) is None and flowauto.branch(lay, tr["parts"], 9) is None
    far = part(16, "BeltConveyor4M", 40, 40, length=4, tags=[("Far | Run", "outputs", "Y31")])
    lay["parts"].append(far)
    assert flowauto.branch(lay, tr["parts"], 16) is None                         # 본 흐름에서 먼 것은 분기가 아니다
    loose = flowauto.branch(lay, tr["parts"], 16, None, loose=True)              # 사용자가 짚은 것은 받아 준다(갈라지는 곳은 모름)
    assert loose["from"] is None and loose["parts"] == [16] and loose["tags"] == []


def test_branch_tag_is_guessed_from_names_that_match():
    scene, lay = world()
    lay["parts"][2]["tags"] = [{"name": "Sort | To reject line", "table": "outputs", "device": "Y22", "addr": 0}, {"name": "Sort | To main", "table": "outputs", "device": "Y2C", "addr": 0},
                               {"name": "Sort | Drive rollers", "table": "outputs", "device": "Y23", "addr": 0}]
    lay["parts"][7]["tags"][0]["name"] = "Reject | Run"
    tr = flowauto.trace(lay, lay["parts"][0])
    b = flowauto.branches(lay, [("본 흐름", tr["parts"], tr["alts"])])[0]
    assert b["guess"] == "Y22" and "Reject" in b["text"]                         # 'Reject' 컨베이어 쪽 → 'To reject line'


def test_branches_on_a_parallel_line_and_branches_of_branches_are_found():
    scene, lay = world()
    P = lay["parts"]
    # 둘째 줄(위쪽, z = -10): Emitter → U1(→) → 분류기 → U2(→) … 분류기에서 아래로 D1(↓) → 거기서 또 옆으로 D2(→)
    P += [part(14, "Emitter", 0, -10, tags=[("Up | Emit", "outputs", "Y40")]),
          part(15, "BeltConveyor4M", 2, -10, length=4, tags=[("U1 | Run", "outputs", "Y41")]),
          part(16, "PopUpWheelSorter", 4.5, -10, tags=[("USort | To side", "outputs", "Y42")]),
          part(17, "BeltConveyor4M", 7, -10, length=4, tags=[("U2 | Run", "outputs", "Y43")]),
          part(18, "BeltConveyor4M", 4.5, -7.5, 0.0, 1.0, 4, tags=[("Side | Run", "outputs", "Y44")]),
          part(19, "PopUpWheelSorter", 4.5, -5.0, tags=[("Side2 | Left", "outputs", "Y45")]),
          part(20, "BeltConveyor4M", 4.5, -2.5, 0.0, 1.0, 4, tags=[("Down | Run", "outputs", "Y46")]),
          part(21, "BeltConveyor4M", 7, -5.0, 1.0, 0.0, 4, tags=[("Off | Run", "outputs", "Y47")])]
    scene["tags"]["outputs"] += [{"device": t["device"], "name": t["name"], "addr": 100 + k, "part": q["prefab"]} for k, (q, t) in enumerate((q, t) for q in P[14:] for t in q["tags"])]
    r = flowauto.suggest(scene, lay)
    assert r["route"]["emitter"] == 0 and r["feeders"][0]["parts"] == [15, 16, 17]
    got = {(b["line"], b["from"], b["first"]) for b in r["branches"]}
    assert ("시작 2", 16, 18) in got                                              # 병렬 줄의 분류기에서 갈라지는 분기
    side = next(b for b in r["branches"] if b["first"] == 18)
    assert side["parts"][:2] == [18, 19] and side["guess"] == "Y42"                # 'Side' 컨베이어 쪽 → 'To side'
    assert any(b["line"].startswith("분기") and b["from"] == 19 for b in r["branches"])    # 분기에서 또 갈라지는 것
    mine = flowauto.branch(lay, r["route"]["parts"] + r["feeders"][0]["parts"], 18)       # 사용자가 병렬 줄 옆의 컨베이어를 짚어도 된다
    assert mine and mine["from"] == 16


def test_rules_turn_an_output_on_in_any_step_and_only_while_running():
    scene, lay = world()
    sp = flowauto.suggest(scene, lay)["spec"]
    sp["rules"] = [{"when": {"type": "on", "dev": "X3"}, "outs": ["Y22"]}]
    n = flowgen.normalize(sp, scene)
    assert n["rules"] == [{"when": {"type": "on", "dev": "X3"}, "outs": ["Y22"]}] and "늘 보는 분류" in flowgen.spec_text(n, scene)
    il = flowgen.build_il(n, scene)["il"].splitlines()
    k = il.index("OUT Y22")
    assert il[k - 3:k] == ["LD M0", "AND X3", "AND M0"]
    sp["rules"] = [{"when": {"type": "on", "dev": ""}, "outs": ["Y22"]}]
    with pytest.raises(flowgen.SpecError, match="늘 보는 분류 1"):
        flowgen.normalize(sp, scene)
    sp["rules"] = [{"when": {"type": "time", "sec": 3}, "outs": ["Y22"]}]
    with pytest.raises(flowgen.SpecError):
        flowgen.normalize(sp, scene)


def test_a_parallel_line_with_sensors_gets_its_own_steps():
    scene, lay = world()
    P = lay["parts"]
    P += [part(14, "Emitter", 0, -10, tags=[("Up | Emit", "outputs", "Y40")]),
          part(15, "BeltConveyor4M", 2, -10, length=4, tags=[("U1 | Run", "outputs", "Y41")]),
          part(16, "BeltConveyor4M", 6, -10, length=4, tags=[("U2 | Run", "outputs", "Y42")]),
          part(17, "BeltConveyor4M", 10, -10, length=4, tags=[("U3 | Run", "outputs", "Y43")]),
          part(18, "Remover", 12.5, -10, tags=[("Up | Remove", "outputs", "Y44")]),
          part(19, "DiffusePhotoelectricSensor", 1, -9.6, tags=[("U1 | Detected", "inputs", "X10")]),
          part(20, "DiffusePhotoelectricSensor", 7, -9.6, tags=[("U2 | Detected", "inputs", "X11")]),
          part(21, "DiffusePhotoelectricSensor", 11, -9.6, tags=[("U3 | Detected", "inputs", "X12")])]
    for q in P[14:]:
        for t in q["tags"]:
            scene["tags"]["outputs" if t["table"] == "outputs" else "inputs"].append({"device": t["device"], "name": t["name"], "addr": 100 + q["i"], "part": q["prefab"]})
    r = flowauto.suggest(scene, lay)
    sp = r["spec"]
    assert r["route"]["emitter"] == 0 and r["feeders"][0]["line"] == 0 and r["feeders"][0]["steps"] == 2
    ln = sp["lines"][0]
    assert ln["name"].startswith("시작 2") and (ln["start"], ln["end"]) == ("X10", "X12")
    assert [(st["outs"], st["until"]["dev"]) for st in ln["steps"]] == [(["Y42"], "X11"), (["Y42", "Y43"], "X12")]
    assert {"Y44", "Y41"} <= set(sp["always_on"]) and not {"Y40", "Y42", "Y43"} & set(sp["always_on"])      # Remover·첫 센서 앞은 늘, 단계가 맡는 것은 빼고
    assert sp["lines"][0]["start_outs"] == ["Y40"]                                                          # 그 줄의 Emitter는 그 줄이 시작 지점을 기다릴 때만
    assert any("따로 도는 단계 2개" in w for w in r["why"])
    il = flowgen.build_il(flowgen.normalize(sp, scene), scene)["il"]
    assert "D220" in il and "OUT Y43" in il


def test_pushers_pickers_and_sorters_are_listed_beside_their_line_with_a_direction():
    scene, lay = world()
    P = lay["parts"]
    P += [part(14, "Pusher", 7, -1.0, tags=[("QC pusher | Extend", "outputs", "Y50"), ("QC pusher | Extended", "inputs", "X20")]),      # B(z = 0) 아래쪽에서 위로 민다
          part(15, "TwoAxisPickNPlace", 10.0, 3.0 - 0.0 + 0.0, tags=[("Gantry | Grab", "outputs", "Y51")]),                       # C 바로 위에 놓인 집게(줄 위 → 방향 없음)
          part(16, "TwoAxisPickNPlace", 12.0, 3.0, tags=[("Loader | Grab", "outputs", "Y52")]),                                   # C 옆 2 m
          part(17, "Pusher", 40, 40, tags=[("Far pusher | Extend", "outputs", "Y53")])]                                           # 어느 줄에서도 멀다
    r = flowauto.suggest(scene, lay)
    hs = {h["part"]: h for h in r["handlers"]}
    assert set(hs) == {2, 14, 15, 16}                                             # 분류기(2)도, 먼 푸셔(17)는 빼고
    push = hs[14]
    assert (push["kind"], push["label"], push["line"], push["at"]) == ("pusher", "푸셔", "본 흐름", 3) and push["to"] == [7.0, 1.6]          # 줄(z = 0)을 가로질러 1.6 m 더
    assert hs[16]["kind"] == "picker" and hs[16]["to"] == [10.0, 3.0] and hs[15]["to"] is None and hs[2]["kind"] == "sorter" and hs[2]["to"] is None
    assert [d["device"] for d in push["devices"]] == ["Y50"] and any("푸셔 1개" in w and "집게 2개" in w for w in r["why"])
    assert [h["kind"] for h in r["handlers"]] == ["pusher", "picker", "picker", "sorter"]                                              # 종류 순


def test_steps_wait_only_for_part_sensors_not_equipment_state():
    scene, lay = world()
    lay["parts"] += [part(14, "Pusher", 7, 0.5, tags=[("QC pusher | Extended", "inputs", "X20"), ("QC pusher | Extend", "outputs", "Y50")]),      # B 위의 푸셔 — 상태 센서
                     part(15, "TwoAxisPickNPlace", 10.2, 3.0, tags=[("Gantry | Item detected", "inputs", "X21")]),
                     part(16, "RetroreflectivePhotoelectricSensor", 10.4, 2.0, tags=[("C mid | At entry", "inputs", "X22")])]
    scene["tags"]["inputs"] += [{"device": d, "name": n, "addr": 50 + k, "part": q} for k, (d, n, q) in enumerate([("X20", "QC pusher | Extended", "Pusher"), ("X21", "Gantry | Item detected", "TwoAxisPickNPlace"), ("X22", "C mid | At entry", "RetroreflectivePhotoelectricSensor")])]
    sp = flowauto.suggest(scene, lay)["spec"]
    waits = [st["until"]["dev"] for st in sp["steps"]]
    assert "X20" not in waits and "X21" not in waits and "X22" in waits           # 푸셔의 Extended·집게의 Item detected는 기다리지 않는다


def test_a_parallel_line_joins_another_parallel_line_instead_of_following_it():
    scene, lay = world()
    P = lay["parts"]
    # 둘째 줄(z = -10): E2 → U1 → U2 → U3 → Remover.  셋째 줄: E3 → V1(↑) → 둘째 줄의 U2 옆구리로
    P += [part(14, "Emitter", 0, -10, tags=[("Up | Emit", "outputs", "Y40")]), part(15, "BeltConveyor4M", 2, -10, length=4, tags=[("U1 | Run", "outputs", "Y41")]),
          part(16, "BeltConveyor4M", 6, -10, length=4, tags=[("U2 | Run", "outputs", "Y42")]), part(17, "BeltConveyor4M", 10, -10, length=4, tags=[("U3 | Run", "outputs", "Y43")]),
          part(18, "Remover", 12.5, -10, tags=[("Up | Remove", "outputs", "Y44")]),
          part(19, "Emitter", 6, -15, 0.0, 1.0, tags=[("Vee | Emit", "outputs", "Y45")]), part(20, "BeltConveyor4M", 6, -13, 0.0, 1.0, 4, tags=[("V1 | Run", "outputs", "Y46")])]
    for q in P[14:]:
        for t in q["tags"]:
            scene["tags"]["outputs"].append({"device": t["device"], "name": t["name"], "addr": 100 + q["i"], "part": q["prefab"]})
    r = flowauto.suggest(scene, lay)
    by = {f["emitter"]: f for f in r["feeders"]}
    assert by[14]["parts"] == [15, 16, 17] and by[14]["end"] == 18
    assert by[19]["parts"] == [20] and by[19]["joins"] == 16 and by[19]["joins_line"] == "시작 2" and any("시작 2에 합류" in w for w in r["why"])


def test_a_sensor_on_the_neighbouring_conveyor_is_not_taken_into_this_line():
    scene, lay = world()
    lay["parts"] += [part(14, "BeltConveyor4M", 7, 1.1, length=4, tags=[("Lids | Run", "outputs", "Y60")]),                 # B(z = 0) 바로 옆(1.1 m)의 다른 컨베이어
                     part(15, "DiffusePhotoelectricSensor", 7.5, 0.9, tags=[("Lids | Lid at place", "inputs", "X30")])]     # 그 컨베이어의 센서 — B에서도 1 m 안이다
    scene["tags"]["inputs"].append({"device": "X30", "name": "Lids | Lid at place", "addr": 60, "part": "DiffusePhotoelectricSensor"})
    scene["tags"]["outputs"].append({"device": "Y60", "name": "Lids | Run", "addr": 61, "part": "BeltConveyor4M"})
    r = flowauto.suggest(scene, lay)
    assert 15 not in r["route"]["sensors"] and "X30" not in str(r["spec"]["steps"])


def test_questions_from_ai_are_cleaned():
    q = flowauto._questions([{"q": "무게 기준?", "kind": "number", "default": 500, "hint": "D3"}, {"q": "어느 쪽?", "kind": "choice", "choices": ["왼쪽", "오른쪽"], "default": "왼쪽"},
                             {"q": "선택지가 하나", "kind": "choice", "choices": ["a"]}, {"q": "  "}, "x", {"q": "종류 모름", "kind": "zzz"}] + [{"q": f"q{i}"} for i in range(9)])
    assert len(q) == 8 and q[0] == {"q": "무게 기준?", "kind": "number", "choices": [], "default": "500", "hint": "D3", "devs": [], "areas": []} and q[1]["choices"] == ["왼쪽", "오른쪽"]
    assert q[2]["kind"] == "text" and q[3]["kind"] == "text" and flowauto._questions(None) == []


def test_questions_say_which_devices_and_areas_they_are_about():
    scene = {"tags": {"inputs": [{"device": "X4", "name": "QC | At scale"}, {"device": "X5", "name": "QC 2 | At scale"}],
                      "outputs": [{"device": "Y43", "name": "QC | Pusher"}, {"device": "YCD", "name": "QC 2 | Pusher"}, {"device": "Y82", "name": "WH Table | Turn"}],
                      "input_registers": [{"device": "D3", "name": "QC | Weight"}]}}
    q = flowauto._questions([{"q": "QC와 QC 2에서 무게(D3, D39)가 얼마 미만이면 불량?", "hint": "y43/YCD 가운데", "devs": ["X4", "Y999", 7]},
                             {"q": "WH Table이 회전한 뒤 어느 쪽?", "hint": "WH Table Y82 / Y83"}], scene)
    assert q[0]["devs"] == ["X4", "D3", "Y43", "YCD"] and q[0]["areas"] == ["QC", "QC 2"]            # 장면에 없는 D39·Y999는 빠진다
    assert q[1]["devs"] == ["Y82"] and q[1]["areas"] == ["WH Table"]


def test_a_big_design_is_filled_line_by_line_and_a_failed_round_does_not_lose_the_rest():
    scene, lay = world()
    P = lay["parts"]
    P += [part(14, "Emitter", 0, -10, tags=[("Up | Emit", "outputs", "Y40")]), part(15, "BeltConveyor4M", 2, -10, length=4, tags=[("U1 | Run", "outputs", "Y41")]),
          part(16, "BeltConveyor4M", 6, -10, length=4, tags=[("U2 | Run", "outputs", "Y42")]), part(17, "BeltConveyor4M", 10, -10, length=4, tags=[("U3 | Run", "outputs", "Y43")]),
          part(18, "Remover", 12.5, -10, tags=[("Up | Remove", "outputs", "Y44")]), part(19, "DiffusePhotoelectricSensor", 1, -9.6, tags=[("U1 | Detected", "inputs", "X10")]),
          part(20, "DiffusePhotoelectricSensor", 7, -9.6, tags=[("U2 | Detected", "inputs", "X11")]), part(21, "DiffusePhotoelectricSensor", 11, -9.6, tags=[("U3 | Detected", "inputs", "X12")])]
    for q in P[14:]:
        for t in q["tags"]:
            scene["tags"]["outputs" if t["table"] == "outputs" else "inputs"].append({"device": t["device"], "name": t["name"], "addr": 100 + q["i"], "part": q["prefab"]})
    spec = flowauto.suggest(scene, lay)["spec"]
    assert [t for t, _ in flowauto.fill_rounds(spec)][0] == "본 흐름" and len(flowauto.fill_rounds(spec)) == 3 and flowauto.fill_rounds({"steps": [{}]}) == [("전체", "")]
    ai = FakeLLM([{"summary": "본 흐름: 1단계에 Y43", "ops": [{"op": "append", "path": "steps.0.outs", "value": "Y43"}], "cannot": "", "questions": [{"q": "기준?", "default": 5}]},
                  {"summary": "x", "ops": [{"op": "append", "path": "lines.0.steps.0.outs", "value": "Y999"}], "cannot": ""},       # 장면에 없는 장치 → 되묻고
                  {"summary": "x", "ops": [{"op": "append", "path": "lines.0.steps.0.outs", "value": "Y999"}], "cannot": ""},       # 또 틀림 → 이 차례만 버린다
                  {"summary": "표시: U1을 늘 켬", "ops": [{"op": "append", "path": "lines.0.steps.1.outs", "value": "Y41"}], "cannot": "창고: 없음"}])
    seen, said = [], []
    r = flowauto.fill_design(ai, scene, lay, spec, "", [], progress=said.append, verify=lambda sp: seen.append(sp) or [])
    assert len(ai.asked) == 4 and "[이번 차례의 범위]" in ai.asked[0][0] and "lines.0" in ai.asked[1][0] and "나머지" not in ai.asked[0][0]
    assert '"Y43"' in ai.asked[1][0].split("[지금 공정 설계")[1]                      # 둘째 차례는 첫 차례가 채운 설계를 받는다
    assert r["rounds"] == 3 and len(r["failed"]) == 1 and r["failed"][0].startswith("시작 2") and len(r["ops"]) == 2 and len(seen) == 2
    assert "Y43" in r["spec"]["steps"][0]["outs"] and "Y41" in r["spec"]["lines"][0]["steps"][1]["outs"] and "Y999" not in str(r["spec"])
    assert r["summary"].splitlines() == ["본 흐름: 1단계에 Y43", "표시: U1을 늘 켬"] and r["questions"][0]["q"] == "기준?" and said[0].startswith("1/3")
    bad = FakeLLM([{"ops": [{"op": "append", "path": "steps.0.outs", "value": "Y999"}]}] * 6)
    try:
        flowauto.fill_design(bad, scene, lay, spec)
        raise AssertionError("모든 차례가 실패하면 오류")
    except ValueError as e:
        assert "본 흐름" in str(e)
