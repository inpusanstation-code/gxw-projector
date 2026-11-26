"""재료 흐름(matflow.py): Emitter의 재료 길 · 집게 결합/싣기 · 분류 · 그은 선 · 출하 라인"""
import matflow


def conv(i, x, z, fx=1.0, fz=0.0, ln=4.0, name="C"):
    return {"i": i, "key": f"k{i}", "prefab": "BeltConveyor4M", "kind": "conveyor", "x": x, "z": z, "y": 0, "fx": fx, "fz": fz, "len": ln, "tags": [{"name": f"{name} | Run", "table": "outputs", "addr": i, "device": ""}]}


def part(i, prefab, x, z, name=None, fx=1.0, fz=0.0):
    return {"i": i, "key": f"k{i}", "prefab": prefab, "kind": "io", "x": x, "z": z, "y": 0, "fx": fx, "fz": fz, "len": 0,
            "tags": [{"name": f"{name or prefab} | X", "table": "outputs", "addr": 100 + i, "device": ""}]}


def layout():
    P = [conv(0, 2, 0, name="Raw A"), conv(1, 6, 0, name="Raw B"),           # 원료: x 0 → 8
         conv(2, 2, 4, name="Pal A"), conv(3, 6, 4, name="Pal B"), conv(4, 10, 4, name="Pal C"),   # 팔레트: x 0 → 12
         part(5, "Emitter", 0.2, 0, "Raw stock"), part(6, "Emitter", 0.2, 4, "Pallet stock"),
         part(7, "TwoAxisPickNPlace", 8.3, 2, "Gantry"), part(8, "Remover", 12.3, 4, "Out"),
         conv(9, 2, 10, name="Other")]
    return {"parts": P}


SET = {"items": [{"kind": "emitter", "key": "k5", "parts": ["RawMaterialBlue"], "bases": []},
                 {"kind": "emitter", "key": "k6", "parts": [], "bases": ["Pallet"]}]}


def test_materials_and_move():
    r = matflow.build(layout(), SET, {})
    names = {("원료" if "Raw" in m["name"] else "팔레트" if m["name"] == "Pallet" else m["name"]): m for m in r["materials"]}
    assert "원료" in names and "팔레트" in names
    assert names["팔레트"]["carrier"] and names["팔레트"]["end"] == 8
    pk = next(n for n in r["nodes"] if n["kind"] == "picker")
    assert pk["op"] == "move" and pk["onto"] == names["팔레트"]["id"] and pk["pick"] == names["원료"]["id"]
    assert names["원료"]["merge"]["into"] == names["팔레트"]["id"]          # 실려서 팔레트 줄로 이어 간다
    r2 = matflow.build(layout(), SET, {"ops": {"k7": "none"}})
    assert all(m["merge"] is None for m in r2["materials"])


def test_drawn_link_redirects():
    r = matflow.build(layout(), SET, {"links": [{"a": "k0", "b": "k9"}]})
    raw = next(m for m in r["materials"] if m["name"].startswith("Blue Raw"))
    assert raw["parts"][:2] == [0, 9] and r["links"][0]["used"]


def test_ship_line_from_store():
    L = layout()
    L["parts"].append(part(10, "StackerCrane", 2, 12, "WH"))
    L["parts"].append(part(11, "Remover", 6.0, 10, "Ship out"))
    r = matflow.build(L, SET, {"ships": [{"from": "k10", "to": "k11"}]})
    sh = next(m for m in r["materials"] if m.get("ship"))
    assert sh["parts"] == [9] and sh["end"] == 11 and sh["stop"].startswith("도착")
    assert "출하 라인" in r["text"]


def test_item_names_plan_and_machine():
    r = matflow.build(layout(), SET, {})
    assert any(m["name"] == "Blue Raw Material" for m in r["materials"])          # Emitter에 고른 아이템 그대로
    r2 = matflow.build(layout(), SET, {"items": {"k5": {"parts": ["RawMaterialGreen", "RawMaterialMetal"], "bases": []}}})
    assert any(m["name"] == "Green Raw Material · Metal Raw Material" for m in r2["materials"])
    assert next(e for e in r2["emitters"] if e["key"] == "k5")["planned"]


def test_manual_route_custom_hidden():
    r = matflow.build(layout(), SET, {"routes": {"m5": ["k5", "k0", "k9"]}, "custom": [{"name": "내 흐름", "items": {"parts": ["BoxM"], "bases": []}, "parts": ["k2", "k3", "k8"]}],
                                      "hidden": ["m6"]})
    raw = next(m for m in r["materials"] if m["id"] == "m5")
    assert raw["manual"] and raw["parts"] == [0, 9] and raw["emitter"] == 5
    cu = next(m for m in r["materials"] if m["id"] == "u0")
    assert cu["parts"] == [2, 3] and cu["end"] == 8 and cu["name"] == "내 흐름"
    assert next(m for m in r["materials"] if m["id"] == "m6")["hidden"]


def test_keep_running_flow_belts():
    L = layout()
    for q in L["parts"]:
        for t in q["tags"]:
            t["device"] = f"Y{q['i'] + 10}"
    ids = {0, 1}
    spec = {"steps": [{"outs": ["Y11"]}], "cont_outs": [], "always_on": [], "rules": []}
    ops, added = matflow.keep_running_ops(spec, L, ids)
    assert [a.split()[0] for a in added] == ["Y10"]          # Y11은 단계에서 켜니 그대로, Y10(아무 데서도 안 켬)만 늘 돌게
    assert ops[0]["value"] == ["Y10"] and any(o["path"] == "feed_cont" for o in ops)


def test_locked_emitter_skipped_by_pace(tmp_path):
    import pace
    matflow.save_cfg(tmp_path, "S.factoryio", {"locked": ["k5"]})
    st = {"items": [{"kind": "emitter", "key": "k5", "id": "E1", "parts": ["RawMaterialBlue"], "values": {"UpTo": "0", "MinTimeToEmit": "300", "MaxTimeToEmit": "300"}},
                    {"kind": "emitter", "key": "k6", "id": "E2", "parts": ["BoxM"], "values": {"UpTo": "0", "MinTimeToEmit": "10", "MaxTimeToEmit": "10"}}]}
    matflow.mark_locked(st, tmp_path, "S.factoryio")
    assert [e["id"] for e in pace.raw_emitters(st)] == ["E2"]      # 사용자가 정한 E1은 자동 맞추기에서 빠진다


def test_store_choice_survives_save(tmp_path):
    """재료마다 고른 창고(@store)가 저장 뒤에도 그대로 — 예전엔 "main"으로 바뀌어 사라졌다"""
    import matflow
    cfg = {"item_routes": {"em": {"Blue Raw Material": {"sorter": "branch", "@path": ["a", "b"], "@store": "crane2"}, "Green Raw Material": {"@store": "none", "@junk": "main"}}}}
    matflow.save_cfg(tmp_path, "S.factoryio", cfg)
    got = matflow.load_cfg(tmp_path, "S.factoryio")["item_routes"]["em"]
    assert got["Blue Raw Material"] == {"sorter": "branch", "@path": ["a", "b"], "@store": "crane2"}
    assert got["Green Raw Material"] == {"@store": "none"}
