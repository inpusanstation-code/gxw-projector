"""공장은 끊임없이 돈다(flowrules): 흐르기만 하는 컨베이어 가리기 · 끊김 점검 · AI 없이 고치기"""
import flowauto
import flowrules


def _conv(i, x, name, dev, length=4.0):
    return {"i": i, "kind": "conveyor", "prefab": "BeltConveyor4m", "x": x, "z": 0.0, "y": 0.0, "fx": 1.0, "fz": 0.0, "len": length,
            "tags": [{"device": dev, "name": name, "table": "outputs"}]}


def _layout():
    return {"parts": [
        _conv(0, 0.0, "운반 | Run", "Y20"),                                      # 흐르기만 함
        _conv(1, 4.0, "클램프 앞 | Run", "Y21"),                                 # 위에 위치 결정기가 있다 → 공정상 선다
        {"i": 2, "kind": "actuator", "prefab": "PositionerRight", "x": 4.0, "z": 0.5, "y": 0.4, "fx": 1, "fz": 0, "tags": []},
        _conv(3, 8.0, "가공기 입구 | Run", "Y22"),                               # 끝에 가공기 → 들여보낼 때만
        {"i": 4, "kind": "actuator", "prefab": "MachiningCenter", "x": 10.6, "z": 0.0, "y": 0.0, "fx": 1, "fz": 0, "tags": []},
    ]}


def _spec(**kw):
    return {"steps": [{"name": "a", "outs": ["Y20"], "until": {"type": "on", "dev": "X0"}},
                      {"name": "b", "outs": ["Y21"], "until": {"type": "on", "dev": "X1"}},
                      {"name": "c", "outs": ["Y22"], "until": {"type": "on", "dev": "X2"}}], **kw}


def test_only_plain_carriers_count_as_transport():
    assert set(flowrules.transport(_layout())) == {"Y20"}


def test_check_flags_feed_and_idle_conveyor_and_fix_clears_them():
    lay = _layout()
    c = flowrules.check(_spec(), lay)
    assert {i["kind"] for i in c["issues"]} == {"feed", "stop"} and c["stops"] == ["Y20"]
    ops, did = flowrules.continuous_ops(_spec(), lay)
    fixed = flowauto.apply_ops(_spec(), ops)
    assert fixed["feed_cont"] is True and fixed["cont_outs"] == ["Y20"] and len(did) == 2
    assert flowrules.check(fixed, lay)["issues"] == []
    assert flowrules.continuous_ops(fixed, lay)[0] == []


def test_long_line_is_reported():
    sp = _spec(feed_cont=True, cont_outs=["Y20"])
    sp["steps"] = sp["steps"] * 5
    assert [i["kind"] for i in flowrules.check(sp, _layout())["issues"]] == ["long"]


def test_principle_is_in_every_design_prompt():
    import prompts
    for s in (prompts.DESIGN_FILL_SYSTEM, prompts.DESIGN_FIX_SYSTEM, prompts.FLOW_REVISE_SYSTEM):
        assert flowrules.PRINCIPLE in s


def _asm_layout():
    T = lambda d, n: {"device": d, "name": n}     # noqa: E731
    return {"parts": [
        {"i": 0, "kind": "actuator", "prefab": "TwoAxisPickNPlace", "x": 0, "z": 0, "y": 1, "fx": 1, "fz": 0,
         "tags": [T("Y30", "Asm | Move Z"), T("Y31", "Asm | Move X"), T("Y32", "Asm | Grab"), T("X10", "Asm | Moving Z"), T("X11", "Asm | Moving X"), T("X12", "Asm | Item detected")]},
        {"i": 1, "kind": "actuator", "prefab": "PositioningRightBar", "x": 0, "z": 1, "y": 0.5, "fx": 1, "fz": 0,
         "tags": [T("Y33", "Asm | Clamp lid"), T("Y34", "Asm | Pos. raise (lids)"), T("X13", "Asm | Lid clamped")]},
        {"i": 2, "kind": "actuator", "prefab": "PositioningRightBar", "x": 1, "z": 1, "y": 0.5, "fx": 1, "fz": 0,
         "tags": [T("Y35", "Asm | Clamp base"), T("Y36", "Asm | Pos. raise (bases)"), T("X14", "Asm | Base clamped")]},
        {"i": 3, "kind": "sensor", "prefab": "DiffuseSensor", "x": 0, "z": 1, "y": 0.5, "fx": 1, "fz": 0, "tags": [T("X15", "Asm | Lid at place")]},
        {"i": 4, "kind": "sensor", "prefab": "DiffuseSensor", "x": 1, "z": 1, "y": 0.5, "fx": 1, "fz": 0, "tags": [T("X16", "Asm | Base at place")]},
        {"i": 5, "kind": "sensor", "prefab": "DiffuseSensor", "x": 2, "z": 1, "y": 0.5, "fx": 1, "fz": 0, "tags": [T("X17", "Asm | Part leaving")]},
        {"i": 6, "kind": "actuator", "prefab": "Emitter", "x": 9, "z": 9, "y": 0, "fx": 1, "fz": 0, "tags": [T("Y40", "PL supply | Emit pallet")]},
        {"i": 7, "kind": "actuator", "prefab": "BeltConveyor", "x": 0, "z": 3, "y": 0, "fx": 1, "fz": 0, "tags": [T("Y37", "Asm | Lids conveyor"), T("Y38", "Asm | Bases conveyor")]},
    ]}


def test_station_is_recognised_and_split_ownership_is_rewired():
    lay = _asm_layout()
    st = flowrules.stations(lay)
    assert len(st) == 1 and st[0]["recv"]["place"] == "X16" and st[0]["pick"]["clamped"] == "X13" and st[0]["leave"] == "X17"
    split = {"start": "X16", "steps": [{"outs": ["Y35"], "until": {"type": "cmp", "dev": "D240", "op": ">=", "value": 9}},
                                       {"outs": ["Y38", "Y36"], "until": {"type": "on", "dev": "X17"}},
                                       {"outs": ["Y38"], "until": {"type": "time", "sec": 2}}],
             "lines": [{"name": "뚜껑 줄", "start": "X0", "steps": [{"outs": ["Y37"], "until": {"type": "on", "dev": "X15"}},
                                                                   {"outs": ["Y33"], "until": {"type": "time", "sec": 1}},
                                                                   {"outs": ["Y30", "Y32"], "until": {"type": "on", "dev": "X12"}}]}]}
    assert flowrules.station_issues(split, lay)
    new, did = flowrules.apply_station(split, lay, "Asm")
    assert flowrules.station_issues(new, lay) == []
    names = [s.get("name", "") for s in new["steps"]]
    assert names[0].endswith("받는 부품을 바에 붙이기") and len(new["steps"]) == 13              # 표준 12단계 + 뒤에 이어지던 1단계
    lid = new["lines"][0]["steps"]
    assert lid[0]["until"] == {"type": "off", "dev": "X15"} and len(lid) == 2                   # 자리가 비면 · 그 자리까지만
    grab = next(s for s in new["steps"] if s.get("name", "").endswith("내려가 집기"))
    assert grab["until"] == {"type": "on", "dev": "X12"} and "Y35" in grab["outs"] and "Y33" in grab["outs"]


def test_carrier_emitter_and_blind_grab_are_flagged():
    lay = _asm_layout()
    sp = {"feed_cont": True, "start_outs": ["Y40"], "steps": [{"outs": ["Y32"], "until": {"type": "time", "sec": 1.5}}]}
    kinds = [i["kind"] for i in flowrules.check(sp, lay)["issues"]]
    assert "carrier" in kinds and "blind" in kinds


def test_unit_setup_wires_station_and_is_idempotent():
    lay = _asm_layout()
    split = {"start": "X16", "steps": [{"outs": ["Y35"], "until": {"type": "time", "sec": 1}}, {"outs": ["Y38", "Y36"], "until": {"type": "on", "dev": "X17"}}],
             "lines": [{"name": "뚜껑 줄", "start": "X0", "steps": [{"outs": ["Y37"], "until": {"type": "on", "dev": "X15"}}, {"outs": ["Y30", "Y32"], "until": {"type": "on", "dev": "X12"}}]}]}
    new, did = flowrules.unit_setup(split, lay)
    assert did and new.get("feed_cont") is True
    assert flowrules.station_issues(new, lay) == []
    again, did2 = flowrules.unit_setup(new, lay)
    assert did2 == [] and again == new


def _gantry_layout(rest_over_pallet):
    T = lambda d, n: {"device": d, "name": n}     # noqa: E731
    g = (5.0, 0.2) if rest_over_pallet else (5.0, 1.8)
    return {"parts": [
        {"i": 0, "kind": "actuator", "prefab": "TwoAxisPickNPlace", "x": g[0], "z": g[1], "y": 1, "fx": 0, "fz": 1,
         "tags": [T("Y60", "G | Move Z"), T("Y61", "G | Move X"), T("Y62", "G | Grab"), T("X60", "G | Moving Z"), T("X61", "G | Moving X"), T("X62", "G | Item detected")]},
        {"i": 1, "kind": "actuator", "prefab": "PositioningRightBar", "x": 5.0, "z": 2.4, "y": 0.5, "fx": 1, "fz": 0,
         "tags": [T("Y63", "Loader | Clamp lid"), T("X63", "Loader | Pos. at limit (lids)"), T("X64", "Loader | Lid clamped")]},
        {"i": 2, "kind": "sensor", "prefab": "DiffusePhotoelectricSensor", "x": 5.0, "z": 2.0, "y": 0.5, "fx": 1, "fz": 0, "tags": [T("X65", "Pickup | Detected")]},
        {"i": 3, "kind": "sensor", "prefab": "DiffusePhotoelectricSensor", "x": 5.0, "z": 0.0, "y": 0.5, "fx": 1, "fz": 0, "tags": [T("X66", "Pallet center | Detected")]},
        {"i": 4, "kind": "conveyor", "prefab": "BeltConveyor4M", "x": 4.0, "z": 2.0, "y": 0, "fx": 1, "fz": 0, "len": 4.0, "tags": [T("Y64", "Part conveyor | Run")]},
        {"i": 5, "kind": "conveyor", "prefab": "RollerConveyor4M", "x": 4.0, "z": 0.0, "y": 0, "fx": 1, "fz": 0, "len": 4.0, "tags": [T("Y65", "Index pallet | Run")]},
        {"i": 6, "kind": "actuator", "prefab": "Emitter", "x": 2.0, "z": 0.0, "y": 0, "fx": 1, "fz": 0, "tags": [T("Y66", "Supply | Emit pallet")]},
    ]}


def test_transfer_direction_and_centering_follow_the_layout():
    for over_pallet in (True, False):
        t = flowrules.transfers(_gantry_layout(over_pallet))
        assert len(t) == 1 and t[0]["pick"]["clamped"] == "X64" and t[0]["drop"]["carrier"] == "Y66"
        assert t[0]["x_to_drop"] is (not over_pallet)
        steps = flowrules.transfer_steps(t[0], 4)
        names = [s["name"].split(": ", 1)[1] for s in steps]
        assert names[0].startswith("받침 한 장 부르기") and any("가운데" in n for n in names)
        grab = next(s for s in steps if s["name"].endswith("내려가 집기"))
        assert ("Y61" in grab["outs"]) is over_pallet                     # 쉬는 자리가 팔레트 위면 X를 켜서 집으러 간다


def _crane_layout():
    T = lambda d, n: {"device": d, "name": n}     # noqa: E731
    return {"parts": [
        {"i": 0, "kind": "actuator", "prefab": "StackerCrane", "x": 0, "z": 0, "y": 0, "fx": -1.0, "fz": 0.0,
         "tags": [T("D100", "WH | Target Position"), T("X25", "WH | Moving X"), T("X26", "WH | Moving Z"), T("X27", "WH | At Left"), T("X28", "WH | At Middle"),
                  T("X29", "WH | At Right"), T("Y51", "WH | Forks Left"), T("Y52", "WH | Forks Right"), T("Y53", "WH | Lift")]},
        {"i": 1, "kind": "other", "prefab": "Rack", "x": -1.0, "z": 1.25, "y": 0, "fx": 1, "fz": 0, "tags": []},
        {"i": 2, "kind": "conveyor", "prefab": "LoadingConveyor", "x": 4.0, "z": -1.125, "y": 0, "fx": 0, "fz": 1, "len": 0,
         "tags": [T("Y54", "WH Dock | Into ASRS"), T("Y55", "WH Dock | From ASRS")]},
        {"i": 3, "kind": "sensor", "prefab": "DiffusePhotoelectricSensor", "x": 4.0, "z": -1.5, "y": 0.5, "fx": 1, "fz": 0, "tags": [T("X2A", "WH Dock | Detected")]},
    ]}


def test_crane_is_wired_from_layout_alone_into_store_and_retrieve_lines():
    import flowgen
    lay = _crane_layout()
    import stacker
    g = flowrules.crane_geom(lay, stacker.cranes(lay)[0])
    assert g["into"] == "Y54" and g["out"] == "Y55" and g["ready"] == {"type": "on", "dev": "X2A"} and g["fork"] == "Y52"
    bare = {"auto_start": True, "start": "X2A", "steps": [{"outs": [], "until": {"type": "time", "sec": 1}}], "lines": []}
    new, did = flowrules.unit_setup(bare, lay)
    names = [ln["name"] for ln in new["lines"]]
    assert any(n.endswith("넣기") for n in names) and any(n.endswith("꺼내기·출하") for n in names)
    st = new["stackers"][0]
    assert st["target"] == "D100" and st["retrieve"]["min_count"] == 3          # 주문 단추가 없으면 임의 기준(찬 칸 3개)
    ret = next(ln for ln in new["lines"] if ln["name"].endswith("꺼내기·출하"))
    assert any(c.get("dev") == "D1062" for c in ret["start_when"]["conds"])         # 꺼낼 칸이 있을 때만
    assert flowrules.unit_setup(new, lay)[1] == []                                  # 다시 해도 그대로
    scene = {"tags": {"inputs": [{"device": d, "name": d} for d in ("X2A", "X25", "X26", "X27", "X28", "X29")],
                      "outputs": [{"device": d, "name": d} for d in ("Y51", "Y52", "Y53", "Y54", "Y55")],
                      "input_registers": [], "holding_registers": [{"device": "D100", "name": "D100"}]}}
    flowgen.build_il(flowgen.normalize(new, scene), scene)


def test_unit_map_lists_roles_sensors_and_status():
    lay = _asm_layout()
    m = flowrules.unit_map({"steps": []}, lay)
    asm = next(u for u in m["units"] if u["kind"] == "assembly")
    assert asm["status"] == "unused" and asm["sensors"]["받는 자리"] == "X16" and asm["standard"][0] == "받는 부품을 바에 붙이기"
    assert any(s["dev"] == "X15" and s["unit"] == "Asm" for s in m["sensors"])
    new, did = flowrules.apply_unit({"steps": [], "lines": []}, lay, "Asm")
    assert next(u for u in flowrules.unit_map(new, lay)["units"] if u["kind"] == "assembly")["status"] == "ok"


def test_crane_with_separate_exit_dock_ships_with_rack_side_fork():
    import stacker
    lay = _crane_layout()
    T = lambda d, n: {"device": d, "name": n}     # noqa: E731
    lay["parts"] += [{"i": 4, "kind": "conveyor", "prefab": "LoadingConveyor", "x": 4.0, "z": 1.25, "y": 0, "fx": 0, "fz": 1, "len": 0, "tags": [T("Y56", "Unload Conveyor")]},
                     {"i": 5, "kind": "conveyor", "prefab": "RollerConveyor2M", "x": 4.0, "z": 2.9, "y": 0, "fx": 0, "fz": 1, "len": 2.0, "tags": [T("Y57", "Exit Conveyor")]}]
    g = flowrules.crane_geom(lay, stacker.cranes(lay)[0])
    assert g["out_dock"]["drive"] == "Y56" and g["out_dock"]["exit"] == "Y57" and g["out_dock"]["free"] is None
    new, _ = flowrules.unit_setup({"auto_start": True, "steps": [{"outs": [], "until": {"type": "time", "sec": 1}}], "lines": []}, lay)
    ret = next(ln for ln in new["lines"] if ln["name"].endswith("꺼내기·출하"))
    put = next(s for s in ret["steps"] if "출고 도크에 내려놓기" in s["name"])
    assert put["outs"] == ["Y51"]                                                  # 랙 쪽 포크로 나가는 도크에
    assert ret["steps"][-1]["outs"] == ["Y56", "Y57"]                               # 나가는 도크 + 출구 컨베이어


def test_machine_cell_and_vision_diverter_are_wired_from_roles():
    T = lambda d, n, r="": {"device": d, "name": n, "role": r}     # noqa: E731
    lay = {"parts": [
        {"i": 0, "kind": "actuator", "prefab": "MachiningCenter", "x": 0, "z": 0, "y": 0, "fx": 0, "fz": 1,
         "tags": [T("Y21", "Lids center (produce lids)", "produceLids"), T("Y22", "Lids center (start)", "start"), T("X1", "Lids center (busy)", "isBusy")]},
        {"i": 1, "kind": "sensor", "prefab": "RetroreflectivePhotoelectricSensor", "x": 1.0, "z": -2.9, "y": 0.5, "fx": 0, "fz": -1, "tags": [T("X0", "Lids at entry")]},
        {"i": 2, "kind": "conveyor", "prefab": "BeltConveyor2M", "x": 1.4, "z": -3.7, "y": 0, "fx": 0, "fz": 1, "len": 2.0, "tags": [T("Y20", "Lids raw conveyor")]},
        {"i": 3, "kind": "actuator", "prefab": "Pusher", "x": 10.0, "z": 0, "y": 0.4, "fx": 0, "fz": 1, "tags": [T("Y30", "Pusher 1"), T("X10", "Pusher 1 front", "Front")]},
        {"i": 4, "kind": "sensor", "prefab": "CapacitiveSensor", "x": 10.9, "z": 0.2, "y": 0.3, "fx": -1, "fz": 0, "tags": [T("X11", "Sensor 1")]},
        {"i": 5, "kind": "sensor", "prefab": "VisionSensor", "x": 10.9, "z": 0.5, "y": 1.0, "fx": 0, "fz": 1, "tags": [T("D0", "Vision sensor 1")]},
    ]}
    m = flowrules.machines(lay)
    assert m and m[0]["start"] == "Y22" and m[0]["entry"] == {"type": "off", "dev": "X0"} and m[0]["feed"] == "Y20" and m[0]["make_lids"]
    new, did = flowrules.unit_setup({"auto_start": True, "steps": [{"outs": [], "until": {"type": "time", "sec": 1}}], "lines": []}, lay)
    ml = next(ln for ln in new["lines"] if ln["name"].startswith("가공"))
    assert ml["steps"][1]["until"] == {"type": "off", "dev": "X1"} and "Y22" in ml["steps"][1]["outs"]      # 가공이 끝날 때까지 Start
    push = next(r for r in new["rules"] if r["outs"] == ["Y30"])
    assert push["when"]["conds"][0] == {"type": "on", "dev": "X11"} and push["when"]["conds"][1]["type"] == "any"


def test_turntable_turns_only_after_item_is_centred_and_stopped():
    T = lambda d, n, r="": {"device": d, "name": n, "role": r}     # noqa: E731
    lay = {"parts": [
        {"i": 0, "kind": "actuator", "prefab": "Turntable", "x": 0, "z": 0, "y": 0, "fx": -1, "fz": 0,
         "tags": [T("Y82", "TT | Load", "roll"), T("Y83", "TT | Unload", "reverse"), T("Y84", "TT | Turn", "turn"), T("X4D", "TT | At load", "limitSwitch0"), T("X4E", "TT | At unload", "limitSwitch90")]},
        {"i": 1, "kind": "sensor", "prefab": "DiffusePhotoelectricSensor", "x": 0, "z": 0.1, "y": 0.5, "fx": 1, "fz": 0, "tags": [T("X31", "TT center | Detected")]}]}
    spec = {"steps": [{"name": "받기", "outs": ["Y82"], "until": {"type": "on", "dev": "X31"}},
                      {"name": "돌리며 보내기", "outs": ["Y84", "Y82"], "until": {"type": "on", "dev": "X4E"}},
                      {"name": "보내기", "outs": ["Y84", "Y83"], "until": {"type": "on", "dev": "X99"}},
                      {"name": "되돌리기", "outs": [], "until": {"type": "on", "dev": "X4D"}}],
            "lines": [{"name": "다른 줄", "start_when": {"type": "cmp", "dev": "D200", "op": ">=", "value": 3}, "steps": [{"outs": [], "until": {"type": "time", "sec": 1}}]}]}
    new, did = flowrules.turntable_guard(spec, lay)
    names = [s["name"] for s in new["steps"]]
    assert names[1].endswith("멈춰 자리 잡기(가운데)") and new["steps"][1]["outs"] == []               # 받은 뒤 굴림 없이 멈춤
    assert new["steps"][2]["outs"] == ["Y84"]                                                          # 돌리는 동안 굴리지 않음
    assert new["lines"][0]["start_when"]["value"] == 4                                                 # 다른 줄이 보던 단계 번호도 밀림
    assert len(new["steps"]) == 5                                                                      # '되돌리기'(빈 채로 돎) 앞에는 넣지 않음
    assert flowrules.turntable_guard(new, lay)[1] == []
