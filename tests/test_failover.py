"""고장 대체 공정(failover.py) — 조사 · 계획 → 설계 · 걷어 내기 · 그 자리에서 양방향 벨트"""
import copy
import json

import failover
import flowgen


def _spec():
    S = lambda n, outs, u: {"name": n, "outs": outs, "until": u}      # noqa: E731
    t = {"type": "time", "sec": 1}
    return {"start": "X1", "steps": [S("a", ["Y1"], t)], "cont_outs": ["Y9F", "Y20"], "always_on": [], "start_outs": ["Y21", "Y6B", "Y7B"], "rules": [{"when": {"type": "off", "dev": "X61"}, "outs": ["Y9F"]}],
            "lines": [{"name": "Base 2", "start": "X5F", "start_outs": ["Y99", "YBE"], "steps": [S("b", ["Y2"], t)]},
                      {"name": "Lid 1", "start": "X3", "steps": [S("c", ["Y3"], t)]},
                      {"name": "Lid 2", "start": "X61", "start_outs": ["Y9F"], "steps": [S("d", ["Y4"], t)]},
                      {"name": "Route 1", "start_when": {"type": "cmp", "dev": "D28", "op": ">", "value": 0}, "steps": [S("e", ["Y23"], t)]}],
            "ui": {"step_only": ["Y1"]}}


PLAN = {"lines": [{"key": "1", "name": "1라인", "faults": ["XA", "X5"], "switch": "XBC", "alarm": "Y11A", "ok_light": "Y11C", "emitters": ["Y21", "Y6B"], "vision": "D0", "gate": "X0", "busy": ["Lid 1", "본 흐름"]},
                  {"key": "2", "name": "2라인", "faults": ["X68", "X63"], "emitters": ["Y99", "YBE"], "vision": "D30", "gate": "X5E", "busy": ["Lid 2", "Base 2"]}],
        "moves": {"1": [{"name": "뚜껑용", "emit": "Y21", "wait": ["Lid 2"], "legs": [{"name": "꺾기", "tag": "pull", "outs": ["Y10C", "Y109"], "until": {"type": "on", "dev": "X6C"}}]},
                        {"name": "베이스용", "emit": "Y6B", "wait": ["Base 2"], "legs": [{"name": "통과", "tag": "pass", "outs": ["Y118", "Y117"], "until": {"type": "on", "dev": "X5F"}}]}]},
        "settle": {"1": ["받는 뚜껑"]}, "hold": {"1": ["Y22"]},
        "guards": [{"line": "Route 1", "ok": ["1"]}, {"line": "Lid 2", "ok": ["2"], "not_legs": {"turn": "1", "tags": ["pass"]}}],
        "gated": [{"out": "Y9F", "turn": "1", "off_tags": ["pass"]}],
        "extra_lines": [{"name": "받는 뚜껑", "start_when": {"type": "all", "conds": [{"type": "@fault", "line": "1"}, {"type": "on", "dev": "X6C"}, {"type": "cmp", "dev": "@turn:1", "op": "=", "value": "@leg:1:pull"}]},
                         "steps": [{"name": "가공", "outs": ["YA6"], "until": {"type": "on", "dev": "X7A"}}]}],
        "display": "D129", "step_only": ["Y10C", "Y117", "Y118"]}


def test_build_makes_turn_line_rules_guards_and_strip_undoes_it():
    spec = _spec()
    plan = copy.deepcopy(PLAN)
    plan["settle"]["1"] = [failover.PREFIX + "받는 뚜껑"]
    new, notes = failover.build(spec, plan, flowgen.seq_devs)
    names = [l["name"] for l in new["lines"]]
    assert names[:4] == ["Base 2", "Lid 1", "Lid 2", "Route 1"] and names[4] == failover.PREFIX + "받는 뚜껑" and "1라인 고장" in names[5]
    turn = new["lines"][5]
    T = flowgen.seq_devs(6)["step"]
    assert new["ui"]["failover"]["turn_regs"] == {"1": T}
    # 차례 줄: 받는 줄이 빌 때까지 → Emitter 하나 → 길 → … → 살아 있는 라인 제 한 벌 → 끝날 때까지
    outs = [st["outs"] for st in turn["steps"]]
    assert outs[1] == ["Y21"] and outs[2] == ["Y10C", "Y109"] and outs[4] == ["Y6B"] and outs[5] == ["Y118", "Y117"]
    assert ["Y99", "YBE"] in outs and all(st["sets"] == [{"dev": "D129", "value": 1}] for st in turn["steps"])
    assert all(st["until"]["type"] == "any" and st["until"]["conds"][1]["type"] == "all" for st in turn["steps"])     # 고장이 풀리면 곧바로 넘어간다
    assert turn["start_when"]["type"] == "any" and {"type": "on", "dev": "XBC"} in turn["start_when"]["conds"]
    legs = new["ui"]["failover"]["legs"]["1"]
    assert legs["pull"] == [3] and legs["pass"] == [6]
    # 받는 줄: 자리표가 풀린다
    ex = new["lines"][4]["start_when"]["conds"]
    assert ex[0]["type"] == "any" and ex[2] == {"type": "cmp", "dev": T, "op": "=", "value": 3}
    # 규칙: Emitter는 '고장 없음'일 때만 넷 다 · 고장이면 hold · 알람 · 정상 등 / 양방향 벨트의 정방향은 그 단계 밖에서만
    R = [json.dumps(r, sort_keys=True) for r in new["rules"]]
    assert any('"Y21", "Y6B", "Y99", "YBE"' in r and '"off"' in r for r in R) and any('"Y22"' in r for r in R) and any('"Y11A"' in r for r in R) and any('"Y11C"' in r for r in R)
    assert {"when": {"type": "cmp", "dev": T, "op": "<", "value": 6}, "outs": ["Y9F"]} in new["rules"] and {"when": {"type": "off", "dev": "X61"}, "outs": ["Y9F"]} not in new["rules"]
    assert "Y9F" not in new["cont_outs"] and "Y9F" not in new["lines"][2]["start_outs"] and "Y21" not in new["start_outs"] and "Y99" not in new["lines"][0]["start_outs"]
    # 가드: 시작 센서가 조건으로 옮겨지고 '그 라인이 멀쩡할 때만' · '그 단계가 아닐 때만'
    g = new["lines"][2]
    assert g["start"] is None and {"type": "on", "dev": "X61"} in g["start_when"]["conds"] and {"type": "off", "dev": "X68"} in g["start_when"]["conds"]
    assert any(c.get("type") == "any" and c["conds"][0] == {"type": "cmp", "dev": T, "op": "<", "value": 6} for c in g["start_when"]["conds"])
    assert {"type": "off", "dev": "XBC"} in new["lines"][3]["start_when"]["conds"]
    assert new["ui"]["step_only"] == ["Y1", "Y10C", "Y117", "Y118"]
    # 다시 만들어도 겹치지 않는다 · 걷어 내면 처음과 같다
    again, _ = failover.build(new, plan, flowgen.seq_devs)
    assert [l["name"] for l in again["lines"]] == names and len(again["rules"]) == len(new["rules"])
    back = failover.strip(new)
    assert [l["name"] for l in back["lines"]] == names[:4] and back["lines"][2]["start"] == "X61" and "start_when" not in back["lines"][2]
    assert sorted(back["cont_outs"]) == sorted(spec["cont_outs"]) and sorted(back["start_outs"]) == sorted(spec["start_outs"]) and back["ui"] == {"step_only": ["Y1"]}
    assert {"when": {"type": "cmp", "dev": T, "op": "<", "value": 6}, "outs": ["Y9F"]} not in back["rules"]


def test_survey_reads_sorter_sides_and_reversible_belts():
    tag = lambda dev, name, role=None, table="outputs": {"device": dev, "name": name, "role": role, "table": table}      # noqa: E731
    lay = {"parts": [
        {"prefab": "PopUpWheelSorter", "x": 20.125, "z": 23.0, "fx": 1, "fz": 0, "tags": [tag("Y109", "S (Left)", "Left"), tag("Y10A", "S (Right)", "Right"), tag("Y10B", "S (+)", "Forward")]},
        {"prefab": "BeltConveyor4M", "x": 22.75, "z": 23.0, "fx": 1, "fz": 0, "len": 4.0, "tags": [tag("YA9", "Feed | Run", "Rotate"), tag("YAA", "Feed | Reverse", "Reverse")]},
        {"prefab": "BeltConveyor6M", "x": 20.125, "z": 26.375, "fx": 0, "fz": -1, "len": 6.0, "tags": [tag("Y9F", "Branch | Run")]},
        {"prefab": "StopBlade", "x": 20.625, "z": 23.0, "fx": 1, "fz": 0, "tags": [tag("Y118", "Blade")]},
        {"prefab": "MachiningCenter", "x": 27.5, "z": 24.4, "tags": [tag("YA6", "Lid CNC 2 | Start", "start"), tag("X68", "Lid CNC 2 | Error", "hasError", "inputs"), tag("X67", "Lid CNC 2 | Busy", "isBusy", "inputs")]},
        {"prefab": "WarningLight", "x": 25.9, "z": 25.9, "tags": [tag("Y11B", "Warning Light 3")]}]}
    r = failover.survey(lay)
    s = r["sorters"][0]
    assert s["left"] == "Y109" and s["right"] == "Y10A" and s["drive"] == "Y10B"
    assert s["sides"]["front"]["run"] == "YA9" and s["sides"]["front"]["reverse"] == "YAA" and s["sides"]["front"]["blade"] == "Y118" and s["sides"]["front"]["flows"] == "away"
    assert s["sides"]["left"]["run"] == "Y9F" and s["sides"]["left"]["reverse"] is None and s["sides"]["left"]["flows"] == "toward" and s["sides"]["left"]["blade"] is None
    assert r["machines"][0]["error"] == "X68" and r["machines"][0]["busy"] == "X67" and r["lights"][0]["near_machine"] == "Lid CNC 2"
    assert [b["reversible"] for b in r["belts"]] == [True, False]


def test_make_reversible_turns_a_single_belt_into_a_double_one(tmp_path):
    from gxw_ladder import factoryio
    src = None
    import pathlib
    for f in pathlib.Path("C:/Program Files (x86)/Real Games/Factory IO/Scenes").glob("*.factoryio") if pathlib.Path("C:/Program Files (x86)/Real Games/Factory IO/Scenes").exists() else []:
        t = f.read_text(encoding="utf-8-sig", errors="ignore")
        if "$C_BeltConveyor_OM_SingleBinary_NAME" in t and "<ModbusTCPServer>" in t:
            src = f
            break
    if src is None:
        import pytest
        pytest.skip("한 방향 벨트가 든 기본 장면이 없다")
    p = tmp_path / "s.factoryio"
    p.write_bytes(src.read_bytes())
    import re
    t = p.read_text(encoding="utf-8-sig")
    i = t.find("$C_BeltConveyor_OM_SingleBinary_NAME")
    name = re.search(r'<BinaryOutput Name="([^"]*)"', t[i:]).group(1)
    n0 = len(factoryio.read_scene(p)["tags"]["outputs"])
    r = factoryio.make_reversible(p, name)
    sc = factoryio.read_scene(p)
    assert r["reverse"]["name"].endswith("Reverse") and len(sc["tags"]["outputs"]) == n0 + 1 and any(x["name"] == name for x in sc["tags"]["outputs"])
    assert factoryio.make_reversible(p, name) == {"already": True}


def test_purge_line_runs_once_per_fault_and_turn_waits_for_it():
    spec = _spec()
    plan = copy.deepcopy(PLAN)
    plan["settle"]["1"] = [failover.PREFIX + "받는 뚜껑"]
    plan["purge"] = {"1": {"outs": ["Y120", "Y7E"], "sec": 10, "clear_outs": ["Y121"], "clear_sec": 5}}
    new, _ = failover.build(spec, plan, flowgen.seq_devs)
    names = [l["name"] for l in new["lines"]]
    pg = next(l for l in new["lines"] if "이미 나온 원료 치우기" in l["name"])
    q = names.index(pg["name"])
    assert [st["outs"] for st in pg["steps"]] == [["Y120", "Y7E"], [], ["Y121"]] and pg["steps"][0]["until"] == {"type": "time", "sec": 10.0}
    assert pg["steps"][1]["until"]["type"] == "all" and {"type": "off", "dev": "XBC"} in pg["steps"][1]["until"]["conds"]      # 고장이 풀릴 때까지 머문다 = 고장 한 번에 한 번
    assert pg["start_when"]["type"] == "any"
    turn = next(l for l in new["lines"] if "1라인 고장 →" in l["name"])
    first = turn["steps"][0]["until"]["conds"][0]
    assert first == {"type": "cmp", "dev": flowgen.seq_devs(q + 1)["step"], "op": "=", "value": 2} and turn["steps"][0]["outs"] == []
    assert new["ui"]["failover"]["turn_regs"]["1"] == flowgen.seq_devs(names.index(turn["name"]) + 1)["step"]
    assert [l["name"] for l in failover.strip(new)["lines"]] == names[:4]


def test_purge_spots_reuse_a_remover_or_ask_to_install_one():
    tag = lambda dev, name, table="outputs": {"device": dev, "name": name, "role": None, "table": table}      # noqa: E731
    lay = {"parts": [{"prefab": "BeltConveyor4M", "x": 17.75, "z": 16.75, "y": 0.375, "fx": 1, "fz": 0, "len": 4.0, "tags": [tag("Y20", "IN Feed | Run")]},
                     {"prefab": "BeltConveyor2M", "x": 15.25, "z": 15.25, "y": 0.375, "fx": 0, "fz": -1, "len": 2.0, "tags": [tag("Y25", "IN Hold | Run")]},
                     {"prefab": "Remover", "x": 15.25, "z": 13.875, "y": 0.5, "tags": [tag("Y26", "IN Reject end | Remove")]}]}
    spots, notes = failover.purge_spots(lay, ["Y20", "Y25", "Y99"])
    # 벨트 위에 놓는 Remover는 벨트 면보다 위여야 닿는다(벨트 + 0.75 — 기본 장면 Sorting by Weight). 0.5였을 때는 켜도 아무것도 안 지웠다
    assert spots[0]["install"] == {"prefab": "Remover", "x": 19.375, "z": 16.75, "y": 1.125, "like": 2, "name": "Purge | IN Feed"}
    assert spots[1]["have"] == "Y26" and "install" not in spots[1] and "low" not in spots[1] and len(notes) == 1      # 벨트 끝 너머 바닥의 것은 그대로
    lay["parts"].append({"prefab": "Remover", "x": 19.375, "z": 16.75, "y": 0.5, "tags": [tag("Y11E", "Purge | IN Feed")]})
    spots, notes = failover.purge_spots(lay, ["Y20"])
    assert spots[0]["have"] == "Y11E" and spots[0]["low"] == {"y": 0.5, "need_y": 1.125} and "너무 낮다" in notes[0]


def test_purge_steps_wait_for_a_shared_line_and_hold_after_waits_for_the_purge():
    spec = _spec()
    plan = copy.deepcopy(PLAN)
    plan["settle"]["1"] = [failover.PREFIX + "받는 뚜껑"]
    other = spec["lines"][0]["name"]
    plan["purge"] = {"1": {"steps": [{"name": "모으기", "outs": ["Y119", "Y10C"], "sec": 7},
                                     {"name": "빌 때까지", "wait": [other], "until_step": 2, "limit": 25},
                                     {"name": "던지기", "outs": ["Y117", "Y9A", "Y37", "Y39"], "sec": 12}]}}
    plan["hold_after"] = {"1": ["Y9B"]}
    new, _ = failover.build(spec, plan, flowgen.seq_devs)
    names = [l["name"] for l in new["lines"]]
    pg = next(l for l in new["lines"] if "이미 나온 원료 치우기" in l["name"])
    preg = flowgen.seq_devs(names.index(pg["name"]) + 1)["step"]
    oreg = flowgen.seq_devs(1)["step"]
    assert [st["outs"] for st in pg["steps"]] == [["Y119", "Y10C"], [], ["Y117", "Y9A", "Y37", "Y39"], []]
    assert pg["steps"][1]["until"] == {"type": "any", "conds": [{"type": "cmp", "dev": oreg, "op": "=", "value": 0}, {"type": "cmp", "dev": oreg, "op": ">", "value": 2}]}
    assert pg["steps"][1]["limit"] == 25 and "limit" not in pg["steps"][0]
    turn = next(l for l in new["lines"] if "1라인 고장 →" in l["name"])
    assert turn["steps"][0]["until"]["conds"][0] == {"type": "cmp", "dev": preg, "op": "=", "value": 4}       # 치우기 걸음 셋 뒤의 '고장이 풀릴 때까지'
    r = next(r for r in new["rules"] if r["outs"] == ["Y9B"])
    assert r["when"]["type"] == "all" and r["when"]["conds"][1] == {"type": "cmp", "dev": preg, "op": "=", "value": 4}


def test_survey_finds_the_sorter_side_that_throws_to_the_floor():
    tag = lambda dev, name, role=None, table="outputs": {"device": dev, "name": name, "role": role, "table": table}      # noqa: E731
    lay = {"parts": [
        {"prefab": "BeltConveyor4M", "x": 17.75, "z": 30.125, "y": 0.375, "fx": 1, "fz": 0, "len": 4.0, "tags": [tag("Y98", "IN Feed 2 | Run")]},
        {"prefab": "PopUpWheelSorter", "x": 20.125, "z": 30.125, "y": 0.625, "fx": 1, "fz": 0,
         "tags": [tag("Y9A", "IN Route 2 | L", "Left"), tag("Y9B", "IN Route 2 | R", "Right"), tag("Y9C", "IN Route 2 | Drive", "Forward")]},
        {"prefab": "BeltConveyor4M", "x": 22.75, "z": 30.125, "y": 0.375, "fx": 1, "fz": 0, "len": 4.0, "tags": [tag("YC5", "Base feed 2 | Run")]},
        {"prefab": "BeltConveyor6M", "x": 20.125, "z": 26.375, "y": 0.375, "fx": 0, "fz": -1, "len": 6.0, "tags": [tag("Y9F", "Lid branch 2 | Run")]},
        {"prefab": "StopBlade", "x": 20.625, "z": 16.75, "y": 0.75, "fx": 1, "fz": 0, "tags": [tag("Y119", "Blade 1")]},
        {"prefab": "Remover", "x": 15.25, "z": 33.0, "y": 0.5, "tags": [tag("Y9E", "IN Reject end 2 | Remove")]}]}
    s = failover.survey(lay)["sorters"][0]
    assert set(s["sides"]) == {"front", "back", "right"} and [e["side"] for e in s["exits"]] == ["left"]
    e = s["exits"][0]
    assert e["turn"] == "Y9A" and e["floor_at"] == [20.125, 31.125] and e["blade_at"] == [20.625, 30.125] and e["remover"] is None and e["blade"] is None
    ex, items, _ = failover.purge_exit_items(lay, "Y9C")
    assert ex["drive"] == "Y9C" and [it["prefab"] for it in items] == ["StopBlade", "Remover"]
    assert items[0] == {"prefab": "StopBlade", "x": 20.625, "z": 30.125, "name": "Purge blade | IN Route 2", "like": 4, "y": 0.75, "turn": 0}
    assert items[1] == {"prefab": "Remover", "x": 20.125, "z": 31.125, "y": 0.5, "name": "Purge floor | IN Route 2", "like": 5}
    lay["parts"] += [{"prefab": "StopBlade", "x": 20.625, "z": 30.125, "y": 0.75, "fx": 1, "fz": 0, "tags": [tag("Y37", "Purge blade 2")]},
                     {"prefab": "Remover", "x": 20.125, "z": 31.125, "y": 0.5, "tags": [tag("Y39", "Purge floor")]}]
    ex, items, _ = failover.purge_exit_items(lay, "Y9A")
    assert ex["blade"] == "Y37" and ex["remover"] == "Y39" and items == []
    assert failover.purge_exit_items(lay, "Y9A", "right")[0] == {}      # 오른쪽은 컨베이어(Lid branch 2)다 — 바깥이 아니다


def test_unforce_turns_off_an_output_nobody_drives():
    from gxw_ladder import ilcsv
    from gxw_ladder.plc import PLC
    plc = PLC(ilcsv.parse_il_text("LD X0\nOUT Y20\n"))
    plc.force("Y8A", True)      # 프로그램에 없는 출력(컨베이어 역방향)을 시험하느라 켬
    plc.force("Y20", True)
    plc.unforce()
    assert plc.read("Y8A") is False       # 아무도 다시 쓰지 않으니 풀면서 꺼야 한다(안 그러면 정방향과 같이 켜져 벨트가 선다)
    assert "Y20" in plc.in_program
