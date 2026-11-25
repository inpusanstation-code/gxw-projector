"""공정 템플릿(templates.py) — 한 창고의 입고·출고 줄(도크 공유)에서 배우고, 돌려 놓고 좌우가 뒤집힌 다른 창고에 입히기"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import flowgen  # noqa: E402
import stacker  # noqa: E402
import templates  # noqa: E402


def part(i, prefab, x, z, fx, fz, tags, length=0):
    return {"i": i, "prefab": prefab, "x": x, "z": z, "fx": fx, "fz": fz, "len": length, "key": f"k{i}", "group": "",
            "tags": [{"name": n, "device": d, "role": r, "table": "outputs" if d.startswith("Y") else "inputs"} for n, d, r in tags]}


def assembly(i0, crane_at, f, side, devs, name):
    """크레인 + 도크(양방향 컨베이어) + 도크 센서 둘 — side = 좌우(뒤집힌 배치는 -1)"""
    a = part(i0, "StackerCrane", crane_at[0], crane_at[1], f[0], f[1], [(f"{name} | Target Position", devs["target"], "targetPosition"), (f"{name} | Forks Left", devs["left"], "forksToLeft")])
    out = [a]
    for k, (prefab, rel, tags) in enumerate([("RollerConveyor2M", (0.0, -1.5), [(f"{name} dock | Into ASRS", devs["into"], ""), (f"{name} dock | From ASRS", devs["from"], "")]),
                                             ("DiffusePhotoelectricSensor", (0.0, -2.0), [(f"{name} dock center | Detected", devs["center"], "")]),
                                             ("DiffusePhotoelectricSensor", (0.5, -1.5), [(f"{name} dock end | Detected", devs["end"], "")])], 1):
        x, z = templates._abs(a, rel, side)
        out.append(part(i0 + k, prefab, x, z, f[0], f[1], tags, 2 if "Conveyor" in prefab else 0))
    return out


A = dict(target="D100", left="Y12", into="Y10", **{"from": "Y11"}, center="X10", end="X11")
B = dict(target="D116", left="Y22", into="Y20", **{"from": "Y21"}, center="X20", end="X21")
LAYOUT = {"parts": assembly(0, (0, 0), (1, 0), 1, A, "Warehouse") + assembly(10, (20, 10), (0, -1), -1, B, "Warehouse 2")}
R0 = stacker.regs(0)
SPEC = {"lines": [
    {"name": "입고", "start": "X10", "steps": [
        {"name": "도크 → 크레인", "outs": ["Y10", "Y12"], "until": {"type": "on", "dev": "X11"}},
        {"name": "칸으로", "sets": [{"dev": "D100", "from": R0["store_lock"]}], "until": {"type": "time", "sec": 2}}]},
    {"name": "출고", "start_when": {"type": "cmp", "dev": R0["pick"], "op": "<>", "value": 0}, "steps": [
        {"name": "칸으로", "sets": [{"dev": "D100", "from": R0["pick_lock"]}], "until": {"type": "time", "sec": 2}},
        {"name": "크레인 → 도크", "outs": ["Y11", "Y12"], "until": {"type": "on", "dev": "X10"}}]}],
    "stackers": [{"name": "창고 1", "target": "D100", "store": {"line": 1, "lock": 2, "put": 3}, "retrieve": {"line": 2, "lock": 1, "take": 2}}]}


def learned():
    tpl = templates.learn(SPEC, LAYOUT, [1, 2], "창고 입출고(도크 공유)", stacker_regs=R0)
    return templates.attach_stacker(tpl, SPEC["stackers"][0], [1, 2])


def test_learn_turns_devices_into_roles_and_adds_shared_guards():
    tpl = learned()
    assert tpl["anchor"]["prefab"] == "StackerCrane" and [e["prefab"] for e in tpl["equipment"]][0] == "StackerCrane" and len(tpl["equipment"]) == 4
    dock = next(e for e in tpl["equipment"] if e["prefab"] == "RollerConveyor2M")
    assert dock["rel"] == [0.0, -1.5] and {t["tail"] for t in dock["tags"]} == {"into asrs", "from asrs"}
    assert tpl["shared"] and tpl["shared"][0]["a"] == 0 and tpl["shared"][0]["b"] == 1        # 도크·크레인을 같이 쓴다 → 공유 가드
    s0, s1 = tpl["lines"][0]["start_when"], tpl["lines"][1]["start_when"]
    assert s0["type"] == "all" and {"type": "cmp", "dev": "@L1:step", "op": "=", "value": 0} in s0["conds"] and s0["conds"][0]["type"] == "on"
    assert {"type": "cmp", "dev": "@S:pick", "op": "<>", "value": 0} in s1["conds"] and {"type": "cmp", "dev": "@L0:step", "op": "=", "value": 0} in s1["conds"]
    assert tpl["lines"][0]["steps"][1]["sets"][0] == {"dev": next(f"@{e['id']}:targetPosition" for e in tpl["equipment"] if e["prefab"] == "StackerCrane"), "from": "@S:store_lock"}
    assert tpl["stacker"]["store"]["line"] == "@L0" and tpl["stacker"]["retrieve"]["line"] == "@L1" and not tpl["external"]


def test_apply_to_a_turned_and_mirrored_warehouse():
    tpl = learned()
    b = templates.bind(tpl, LAYOUT, LAYOUT["parts"][4])
    assert b["side"] == -1 and not b["missing"]
    r = templates.instantiate(tpl, b, 3, 1, stacker.regs)
    L0, L1 = r["lines"]
    R1 = stacker.regs(1)
    assert L0["start"] == "X20" and L0["steps"][0]["outs"] == ["Y20", "Y22"] and L0["steps"][0]["until"]["dev"] == "X21"
    assert L0["steps"][1]["sets"][0] == {"dev": "D116", "from": R1["store_lock"]}
    assert {"type": "cmp", "dev": flowgen.seq_devs(4)["step"], "op": "=", "value": 0} in L0["start_when"]["conds"]
    assert {"type": "cmp", "dev": R1["pick"], "op": "<>", "value": 0} in L1["start_when"]["conds"] and L1["steps"][1]["outs"] == ["Y21", "Y22"]
    assert r["stacker"]["target"] == "D116" and r["stacker"]["store"]["line"] == 3 and r["stacker"]["retrieve"]["line"] == 4 and not r["unbound"]


def test_missing_equipment_is_reported_with_where_it_should_be():
    tpl = learned()
    lay = {"parts": [p for p in LAYOUT["parts"] if p["i"] != 13]                # 창고 2의 도크 끝 센서가 없다
           + [part(90 + k, "DiffusePhotoelectricSensor", 50.0, 50.0 + k * 0, 1, 0, []) for k in range(2)]}   # 같은 거리의 먼 센서 둘(정렬이 dict를 비교하던 버그)
    b = templates.bind(tpl, lay, lay["parts"][4])
    miss = [m for m in b["missing"] if "at" in m]
    assert miss and miss[0]["prefab"] == "DiffusePhotoelectricSensor" and abs(miss[0]["at"][0] - LAYOUT["parts"][7]["x"]) < 0.01


def test_learn_a_step_range_without_touching_the_design():
    import copy
    before = copy.deepcopy(SPEC)
    core = templates.attach_stacker(templates.learn(SPEC, LAYOUT, [1, "2:1-1"], "핵심", stacker_regs=R0), SPEC["stackers"][0], [1, "2:1-1"], SPEC["lines"])
    assert SPEC == before                                                        # 공장의 설계는 그대로
    assert len(core["lines"][1]["steps"]) == 1 and core["source"] == ["1:1-2", "2:1-1"]
    r = core["stacker"]["retrieve"]
    assert (r["line"], r["lock"], r["take"]) == ("@L1", 1, 2) and core["stacker"]["store"]["line"] == "@L0"
    ship = templates.learn(SPEC, LAYOUT, ["2:2-2"], "출하")                       # 중간부터: 시작 = 앞 단계가 기다리던 것(시간이라 없음)
    assert ship["lines"][0]["name"].endswith("(2~2단계)") and "start_when" not in ship["lines"][0] and ship["lines"][0]["start"] == ""
    import pytest
    with pytest.raises(ValueError):
        templates.learn(SPEC, LAYOUT, ["2:3-5"], "x")


def test_learn_again_bumps_the_version_and_keeps_history(tmp_path):
    t1 = learned()
    templates.lib_save(tmp_path, t1)
    spec2 = {**SPEC, "lines": [dict(SPEC["lines"][0], steps=SPEC["lines"][0]["steps"] + [{"name": "돌아가기", "until": {"type": "time", "sec": 1}}]), SPEC["lines"][1]]}
    t2 = templates.learn(spec2, LAYOUT, [1, 2], "창고 입출고(도크 공유)", stacker_regs=R0, base=templates.lib_get(tmp_path, t1["id"]))
    assert t2["id"] == t1["id"] and t2["version"] == 2 and t2["history"][-1]["version"] == 1 and len(t2["lines"][0]["steps"]) == 3
    assert [t["id"] for t in templates.lib_list(tmp_path)] == [t1["id"]] and templates.summary(t2)["history"] == [1]
