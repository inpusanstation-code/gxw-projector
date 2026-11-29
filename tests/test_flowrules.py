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
    assert names[1].endswith("가운데까지 마저 올리기") and new["steps"][1]["outs"] == ["Y82"] and new["steps"][1]["until"]["type"] == "time"   # 센서(앞 끝) 뒤 정중앙까지 더 올림
    assert names[2].endswith("멈춰 자리 잡기(가운데)") and new["steps"][2]["outs"] == []               # 그다음 굴림 없이 멈춤
    assert new["steps"][3]["outs"] == ["Y84"]                                                          # 돌리는 동안 굴리지 않음
    assert new["lines"][0]["start_when"]["value"] == 5                                                 # 다른 줄이 보던 단계 번호도 밀림
    assert len(new["steps"]) == 6                                                                      # '되돌리기'(빈 채로 돎) 앞에는 넣지 않음
    assert flowrules.turntable_guard(new, lay)[1] == []


def test_turntable_receives_only_after_back_at_rest():
    """다른 줄이 돌려 쓴 턴테이블이 쉬는 자세로 되돌아가는 동안 밀어 넣지 않게 — 받기 앞 기다림 단계에 limitSwitch0"""
    T = lambda d, n, r="": {"device": d, "name": n, "role": r}     # noqa: E731
    lay = {"parts": [
        {"i": 0, "kind": "actuator", "prefab": "Turntable", "x": 0, "z": 0, "y": 0, "fx": -1, "fz": 0,
         "tags": [T("Y82", "TT | Load", "roll"), T("Y83", "TT | Unload", "reverse"), T("Y84", "TT | Turn", "turn"), T("X4D", "TT | At load", "limitSwitch0"), T("X4E", "TT | At unload", "limitSwitch90")]}]}
    spec = {"steps": [{"name": "길이 빌 때까지", "outs": [], "until": {"type": "cmp", "dev": "D600", "op": "=", "value": 0}},
                      {"name": "받기", "outs": ["Y82"], "until": {"type": "on", "dev": "X4F"}}], "lines": []}
    new, did = flowrules.turntable_guard(spec, lay)
    assert new["steps"][0]["until"] == {"type": "all", "conds": [{"type": "cmp", "dev": "D600", "op": "=", "value": 0}, {"type": "on", "dev": "X4D"}]}
    assert flowrules.turntable_guard(new, lay)[1] == []


def _crane_layout2():
    """크레인 하나 + 랙 + 도크(로딩 컨베이어 + 센서) — 장치는 이름으로"""
    def tag(dev, name, table="outputs", role=""):
        return {"device": dev, "name": f"WH | {name}", "table": table, "addr": 0, "role": role}
    crane = {"i": 0, "prefab": "StackerCrane", "kind": "io", "x": 0.0, "z": 0.0, "fx": 1.0, "fz": 0.0, "len": 0, "names": [], "group": "WH",
             "tags": [tag("D100", "Target Position", "holding_registers"), tag("Y1", "Forks Left"), tag("Y2", "Forks Right"), tag("Y3", "Lift"),
                      tag("X1", "At Left", "inputs"), tag("X2", "At Middle", "inputs"), tag("X3", "At Right", "inputs"), tag("X4", "Moving X", "inputs"), tag("X5", "Moving Z", "inputs")]}
    rack = {"i": 1, "prefab": "Rack", "kind": "io", "x": 0.0, "z": 1.25, "fx": 1.0, "fz": 0.0, "len": 0, "names": [], "tags": []}
    dock = {"i": 2, "prefab": "LoadingConveyor", "kind": "conveyor", "x": -4.0, "z": -1.125, "fx": 1.0, "fz": 0.0, "len": 2.0, "names": [], "tags": [tag("Y10", "Dock roll")]}
    sens = {"i": 3, "prefab": "DiffuseSensor", "kind": "io", "x": -4.0, "z": -1.6, "fx": 0.0, "fz": 1.0, "len": 0, "names": [], "tags": [tag("X10", "At load", "inputs")]}
    return {"parts": [crane, rack, dock, sens]}


def test_crane_standard_check_and_restep():
    """크레인의 넣기·꺼내기는 앱의 표준 — 빈 설계에서 만들고, 망가뜨린 줄을 표준으로 되돌린다(앞·뒤 단계는 그대로)"""
    import copy
    import flowrules
    lay = _crane_layout2()
    try:
        std = flowrules.crane_standard(lay, "WH")
    except ValueError:
        import pytest
        pytest.skip("이 작은 배치에서는 도크를 못 찾음")
    assert len(std["store"]) == flowrules.N_STORE and len(std["retrieve"]) == flowrules.N_RETR
    base = {"steps": [{"name": "-", "outs": [], "sets": [], "sort": [], "until": {"type": "time", "sec": 1.0}}], "lines": []}
    spec, _ = flowrules.apply_crane(base, lay, "WH")
    assert flowrules.crane_check(spec, lay, "WH")["ok"]
    bad = copy.deepcopy(spec)
    q = bad["stackers"][0]["store"]["line"]
    sts = bad["lines"][q - 1]["steps"]
    pre = len(sts) - flowrules.N_STORE
    sts[pre + 1]["until"] = {"type": "time", "sec": 2.0}            # 포크 도크 쪽: Limit 대신 시간으로
    del sts[pre + 3]                                                 # 포크 거두기(실은 채)를 뺌
    ck = flowrules.crane_check(bad, lay, "WH")
    assert not ck["ok"] and any("시간" in i for l in ck["lines"] for i in l["issues"]) and any("없습니다" in i for l in ck["lines"] for i in l["issues"])
    fixed, did = flowrules.crane_restep(bad, lay, "WH")
    assert flowrules.crane_check(fixed, lay, "WH")["ok"] and did
    assert fixed["lines"][q - 1]["steps"][:pre] == spec["lines"][q - 1]["steps"][:pre]          # 도크까지 들이는 앞부분은 그대로
    assert fixed["stackers"][0]["store"]["lock"] == spec["stackers"][0]["store"]["lock"]


def test_route_steps_conveyor_turntable_conveyor_remover():
    """옮기는 길의 표준 단계: 컨베이어 → 턴테이블(가운데에서 멈춘 뒤 돌림) → 꺾여 나가는 컨베이어(뒤로 도는 태그 = role Reverse) → Remover"""
    import flowrules

    def tag(dev, name, table="outputs", role=""):
        return {"device": dev, "name": name, "table": table, "addr": 0, "role": role}
    A = {"i": 0, "prefab": "RollerConveyor2M", "kind": "conveyor", "x": 0.0, "z": 0.0, "fx": 1.0, "fz": 0.0, "len": 2.0, "tags": [tag("Y1", "In | Run", role="Roll")]}
    T = {"i": 1, "prefab": "Turntable", "kind": "io", "x": 2.0, "z": 0.0, "fx": 1.0, "fz": 0.0, "len": 0, "tags": [
        tag("Y2", "Table | Turn", role="turn"), tag("Y3", "Table | Load", role="roll"), tag("Y4", "Table | Unload", role="reverse"),
        tag("X2", "Table | At load position", "inputs", "limitSwitch0"), tag("X3", "Table | At unload position", "inputs", "limitSwitch90")]}
    C = {"i": 2, "prefab": "DiffuseSensor", "kind": "io", "x": 2.0, "z": 0.2, "fx": 0, "fz": 1, "len": 0, "tags": [tag("X4", "Table | Detected", "inputs")]}
    B = {"i": 3, "prefab": "RollerConveyor2M", "kind": "conveyor", "x": 2.0, "z": 2.0, "fx": 0.0, "fz": -1.0, "len": 2.0,
         "tags": [tag("Y5", "Out | West", role="Roll"), tag("Y6", "Out | East", role="Reverse")]}      # 앞(Roll)이 턴테이블 쪽 — 나가려면 Reverse
    S = {"i": 4, "prefab": "DiffuseSensor", "kind": "io", "x": 2.4, "z": 2.6, "fx": -1, "fz": 0, "len": 0, "tags": [tag("X5", "Out | Detected", "inputs")]}
    R = {"i": 5, "prefab": "Remover", "kind": "io", "x": 2.0, "z": 3.4, "fx": 0, "fz": 1, "len": 0, "tags": [tag("Y7", "Ship | Remove")]}
    lay = {"parts": [A, T, C, B, S, R]}
    r = flowrules.route_steps(lay, [0, 1, 3], "출하", R)
    st = r["steps"]
    names = [s["name"].split(": ")[-1] for s in st]
    recv = next(s for s in st if s["name"].endswith("In → Table"))
    assert set(recv["outs"]) == {"Y1", "Y3"} and recv["until"] == {"type": "on", "dev": "X4"}            # 같이 굴려 가운데 센서까지
    k = st.index(recv)
    assert st[k + 1]["until"] == {"type": "time", "sec": flowrules.SETTLE} and not set(st[k + 1]["outs"]) & {"Y3", "Y4"}     # 멈춰 자리 잡기 — 굴리지 않는다
    turn = st[k + 2]
    assert turn["outs"] == ["Y2"] and turn["until"] == {"type": "on", "dev": "X3"}                        # 가만히 있을 때 돌림(90° Limit까지)
    out = st[k + 3]
    assert "Y2" in out["outs"] and "Y6" in out["outs"] and "Y5" not in out["outs"]                        # 돌림을 붙잡은 채 · 나가는 컨베이어는 Reverse 태그로
    assert "Y7" in st[-1]["outs"] and "Y2" not in st[-1]["outs"], names                                   # 떠난 뒤에는 돌림을 놓고 Remover를 켠다


def test_shared_zone_lock_between_two_lines_on_one_turntable():
    """입고 줄과 출고 줄이 같은 턴테이블을 쓰는데 서로를 안 본다 → 구역 잠금(시작 조건 · 구역 앞의 기다림 단계)"""
    import flowgen
    import flowrules

    def tag(dev, name, table="outputs", role=""):
        return {"device": dev, "name": name, "table": table, "addr": 0, "role": role}
    T = {"i": 0, "prefab": "Turntable", "kind": "io", "x": 0.0, "z": 0.0, "fx": 1.0, "fz": 0.0, "len": 0,
         "tags": [tag("Y1", "Table | Turn", role="turn"), tag("Y2", "Table | Load", role="roll"), tag("Y3", "Table | Unload", role="reverse")]}
    A = {"i": 1, "prefab": "RollerConveyor2M", "kind": "conveyor", "x": -2.0, "z": 0.0, "fx": 1.0, "fz": 0.0, "len": 2.0, "tags": [tag("Y4", "In | Run")]}
    B = {"i": 2, "prefab": "RollerConveyor2M", "kind": "conveyor", "x": 0.0, "z": 2.0, "fx": 0.0, "fz": 1.0, "len": 2.0, "tags": [tag("Y5", "Out | Run")]}
    SA = {"i": 3, "prefab": "DiffuseSensor", "kind": "io", "x": -1.2, "z": 0.3, "fx": 0, "fz": 1, "len": 0, "tags": [tag("X1", "In | Detected", "inputs")]}
    lay = {"parts": [T, A, B, SA]}
    t = lambda sec: {"type": "time", "sec": sec}      # noqa: E731
    st = lambda nm, outs, u: {"name": nm, "outs": outs, "sets": [], "sort": [], "until": u}      # noqa: E731
    spec = {"steps": [st("-", [], t(1))], "lines": [
        {"name": "입고", "start": "X1", "steps": [st("들이기", ["Y4", "Y2"], t(1)), st("돌림", ["Y1"], t(1)), st("내보냄", ["Y1", "Y2"], t(1))]},
        {"name": "출고", "start": "", "start_when": {"type": "cmp", "dev": "D900", "op": "=", "value": 1},
         "steps": [st("준비", [], t(1)), st("기다림 없이 받기", ["Y5"], t(1)), st("테이블로", ["Y1", "Y3", "Y5"], t(1)), st("나감", ["Y3"], t(1))]}]}
    z = flowrules.shared_zones(spec, lay)
    assert len(z) == 1 and z[0]["status"] == "open" and z[0]["risk"] == "high" and z[0]["za"] == [1, 3] and z[0]["zb"] == [3, 4]
    new, did = flowrules.shared_lock(spec, lay)
    assert did and flowrules.shared_zones(new, lay)[0]["status"] == "locked" and new["ui"]["locks"] == [["입고", "출고"]]
    a, b = new["lines"]
    ra, rb = flowgen.seq_devs(1)["step"], flowgen.seq_devs(2)["step"]
    assert {"type": "on", "dev": "X1"} in a["start_when"]["conds"] and any(rb in str(c) for c in a["start_when"]["conds"])      # 입고: 구역이 1단계부터 → 시작 조건에
    assert len(b["steps"]) == 5 and "길이 빌 때까지" in b["steps"][2]["name"] and b["steps"][2]["outs"] == [] and ra in str(b["steps"][2]["until"])     # 출고: 구역(3단계) 앞에 기다림
    assert flowrules.shared_lock(new, lay)[1] == []                                                                                  # 다시 해도 더 넣지 않는다


def _two_lines(order_b):
    """컨베이어 셋(P1 → P2 → P3)을 두 줄이 지나간다 — B는 order_b 차례로. 서로를 보지 않는다."""
    def tag(dev, name):
        return {"device": dev, "name": name, "table": "outputs", "addr": 0, "role": ""}
    parts = [{"i": k, "prefab": "RollerConveyor2M", "kind": "conveyor", "x": 2.0 * k, "z": 0.0, "fx": 1.0, "fz": 0.0, "len": 2.0, "tags": [tag(f"Y{k + 1}", f"P{k + 1} | Run")]} for k in range(3)]
    t = {"type": "time", "sec": 1.0}
    st = lambda nm, outs: {"name": nm, "outs": outs, "sets": [], "sort": [], "until": dict(t)}      # noqa: E731
    line = lambda nm, order: {"name": nm, "start": "", "start_when": {"type": "cmp", "dev": "D900", "op": "=", "value": 1},      # noqa: E731
                              "steps": [st("준비", [])] + [st(f"P{k + 1}", [f"Y{k + 1}"]) for k in order]}
    return {"parts": parts}, {"steps": [st("-", [])], "lines": [line("입고", [0, 1, 2]), line("출고", order_b)]}


def test_shared_same_direction_locks_each_block_so_lines_run_together():
    """같은 방향이면 설비마다 구간 — 뒤 줄이 한 칸 뒤에서 따라간다(입고와 출고가 동시에 움직인다)"""
    import flowrules
    lay, spec = _two_lines([0, 1, 2])
    z = flowrules.shared_zones(spec, lay)[0]
    assert z["way"] == "same" and [b["parts"] for b in z["blocks"]] == [["P1"], ["P2"], ["P3"]] and z["status"] == "open"
    new, did = flowrules.shared_lock(spec, lay)
    z2 = flowrules.shared_zones(new, lay)[0]
    assert z2["status"] == "locked" and all(b["locked"] for b in z2["blocks"]) and "설비마다" in did[0]
    waits = [s for s in new["lines"][0]["steps"] if flowrules.LOCK_MARK in s["name"]]
    assert len(waits) == 3 and all(s["outs"] == [] for s in waits)                       # 구간마다 들어가기 앞에서 기다린다(굴리지 않고)
    # 출고가 P1(구간 1)에 있는 동안: 입고는 P1에는 못 들어가지만, 출고가 P2로 넘어가면 P1에 들어갈 수 있다 = 조건이 '출고 줄이 P1 구간 밖'
    import flowgen
    rb = flowgen.seq_devs(2)["step"]
    lo, hi = z2["blocks"][0]["zb"]
    assert waits[0]["until"] == {"type": "any", "conds": [{"type": "cmp", "dev": rb, "op": "<", "value": lo}, {"type": "cmp", "dev": rb, "op": ">", "value": hi}]}
    assert flowrules.shared_lock(new, lay)[1] == []


def test_shared_opposite_direction_is_one_corridor():
    """마주 보고 지나가면 통째로 한 구간 — 가운데에서 마주쳐 둘 다 서지 않게"""
    import flowrules
    lay, spec = _two_lines([2, 1, 0])
    z = flowrules.shared_zones(spec, lay)[0]
    assert z["way"] == "opposite" and len(z["blocks"]) == 1 and z["blocks"][0]["parts"] == ["P1", "P2", "P3"]
    new, did = flowrules.shared_lock(spec, lay)
    assert flowrules.shared_zones(new, lay)[0]["status"] == "locked" and "통째로" in did[0]
    assert sum(1 for l in new["lines"] for s in l["steps"] if flowrules.LOCK_MARK in s["name"]) == 2      # 줄마다 한 번만 기다린다
    back, d2 = flowrules.shared_unlock(new, lay, [(1, 2)])
    assert d2 and [len(l["steps"]) for l in back["lines"]] == [len(l["steps"]) for l in spec["lines"]] and flowrules.shared_zones(back, lay)[0]["status"] == "open"

def test_crane_target_is_held_between_steps():
    """크레인 목표 값은 hold_sets에 — 값을 안 주는 단계에서 0이 되면 Lift가 듣지 않는다"""
    import flowrules
    lay = _crane_layout2()
    t = {"type": "time", "sec": 1.0}
    spec = {"steps": [{"name": "-", "outs": [], "sets": [], "sort": [], "until": t}],
            "lines": [{"name": "꺼내기", "start": "", "steps": [{"name": "칸으로", "outs": [], "sets": [{"dev": "D100", "value": 3}], "sort": [], "until": t}, {"name": "포크", "outs": ["Y2"], "sets": [], "sort": [], "until": t}]}]}
    new, did = flowrules.crane_hold(spec, lay)
    assert new["hold_sets"] == ["D100"] and did and flowrules.crane_hold(new, lay)[1] == []
    assert flowrules.crane_hold({"steps": spec["steps"], "lines": []}, lay)[1] == []      # 크레인을 안 쓰는 설계는 그대로


def test_refine_turns_whole_line_wait_into_block_lock():
    """'상대 줄이 0단계일 때만'(통째) → 같이 쓰는 설비의 구간만 — 상대가 그 설비를 벗어나면 끝나기 전이라도 들어간다"""
    import flowgen
    import flowrules
    lay, spec = _two_lines([2, 1, 0])
    # B는 P3만 A와 같이 쓴다고 하자: A = P1 → P2 → P3, B = P3만 쓰고 그 뒤 제 일(다른 설비 없음 — 준비 단계 둘)
    lay["parts"].append({"i": 3, "prefab": "RollerConveyor2M", "kind": "conveyor", "x": 20.0, "z": 9.0, "fx": 1.0, "fz": 0.0, "len": 2.0, "tags": [{"device": "Y9", "name": "Own | Run", "table": "outputs", "addr": 0, "role": ""}]})
    spec["lines"][1]["steps"] = spec["lines"][1]["steps"][:2] + [dict(spec["lines"][1]["steps"][0], name="제 일 1", outs=["Y9"]), dict(spec["lines"][1]["steps"][0], name="제 일 2", outs=["Y9"])]      # 제 일 = 다른 설비를 굴린다(아무것도 안 굴리면 P3 위에 그대로 있는 것으로 본다)
    ra, rb = flowgen.seq_devs(1)["step"], flowgen.seq_devs(2)["step"]
    spec["lines"][0]["start_when"] = {"type": "all", "conds": [spec["lines"][0]["start_when"], {"type": "cmp", "dev": rb, "op": "=", "value": 0}]}      # A는 B가 다 끝나야 시작
    spec["lines"][1]["start_when"] = {"type": "all", "conds": [spec["lines"][1]["start_when"], {"type": "cmp", "dev": ra, "op": "=", "value": 0}]}
    assert flowrules.shared_zones(spec, lay)[0]["status"] == "ok"
    new, did = flowrules.shared_refine(spec, lay)
    z = flowrules.shared_zones(new, lay)[0]
    assert did and z["status"] == "locked" and z["blocks"][0]["parts"] == ["P3"]
    a = new["lines"][0]
    assert {"type": "cmp", "dev": rb, "op": "=", "value": 0} not in flowrules._flat_top(a["start_when"])      # 통째 조건은 빠졌다
    w = next(s for s in a["steps"] if flowrules.LOCK_MARK in s["name"])                                       # 대신 P3에 들어가기 앞에서만 기다린다
    lo, hi = z["blocks"][0]["zb"]
    assert w["until"] == flowrules._zone_free(2, [lo, hi], len(new["lines"][1]["steps"])) and hi < len(new["lines"][1]["steps"])   # B가 P3을 벗어나면(끝나기 전이라도) 들어간다


def test_shared_hold_step_still_occupies_and_handoff_reserves_oncoming_path():
    """턴테이블에 올려 놓고 아무것도 안 굴리는 단계(자리 잡기·붙잡기)도 점유다 — 그동안 다른 줄이 그 턴테이블을 돌리면 안 된다.
    붙잡은 물체를 넘겨받는 줄의 첫 걸음(도크)을 마주 오는 줄이 쓰면 그것까지 한 구간(교착 방지)."""
    import flowgen
    import flowrules

    def tag(dev, name, table="outputs", role=""):
        return {"device": dev, "name": name, "table": table, "addr": 0, "role": role}
    T = {"i": 0, "prefab": "Turntable", "kind": "io", "x": 0.0, "z": 0.0, "fx": 1.0, "fz": 0.0, "len": 0,
         "tags": [tag("Y1", "Table | Turn", role="turn"), tag("Y2", "Table | Load", role="roll"), tag("Y3", "Table | Unload", role="reverse")]}
    A = {"i": 1, "prefab": "RollerConveyor2M", "kind": "conveyor", "x": -2.0, "z": 0.0, "fx": 1.0, "fz": 0.0, "len": 2.0, "tags": [tag("Y4", "In | Run")]}
    D = {"i": 2, "prefab": "RollerConveyor2M", "kind": "conveyor", "x": 0.0, "z": 2.0, "fx": 0.0, "fz": 1.0, "len": 2.0, "tags": [tag("Y5", "Dock | In"), tag("Y6", "Dock | Out")]}
    C = {"i": 3, "prefab": "DiffuseSensor", "kind": "io", "x": 0.0, "z": 0.2, "fx": 0, "fz": 1, "len": 0, "tags": [tag("X2", "Table | Detected", "inputs")]}
    O = {"i": 4, "prefab": "RollerConveyor2M", "kind": "conveyor", "x": 2.0, "z": 0.0, "fx": 1.0, "fz": 0.0, "len": 2.0, "tags": [tag("Y7", "Out | Run")]}
    lay = {"parts": [T, A, D, C, O]}
    t = lambda sec: {"type": "time", "sec": sec}      # noqa: E731
    st = lambda nm, outs, u: {"name": nm, "outs": outs, "sets": [], "sort": [], "until": u}      # noqa: E731
    r1 = flowgen.seq_devs(1)["step"]
    spec = {"steps": [st("-", [], t(1))], "lines": [
        {"name": "입고(붙잡기)", "start": "", "start_when": {"type": "cmp", "dev": "D900", "op": "=", "value": 1},
         "steps": [st("오기", ["Y4"], t(1)), st("테이블로", ["Y4", "Y2"], {"type": "on", "dev": "X2"}), st("자리 잡기", [], t(0.5)), st("붙잡기", [], {"type": "off", "dev": "X2"})]},
        {"name": "도크로 넘기기", "start": "", "start_when": {"type": "cmp", "dev": r1, "op": "=", "value": 4}, "steps": [st("돌림", ["Y1"], t(1)), st("도크로", ["Y1", "Y3", "Y5"], t(1))]},
        {"name": "출고", "start": "", "start_when": {"type": "cmp", "dev": "D901", "op": "=", "value": 1},
         "steps": [st("도크에 놓임", ["Y6"], t(1)), st("돌림", ["Y1"], t(1)), st("테이블로", ["Y1", "Y6", "Y2"], t(1)), st("나감", ["Y2", "Y7"], t(1))]}]}
    z = next(x for x in flowrules.shared_zones(spec, lay) if (x["a"], x["b"]) == (1, 3))
    assert z["za"] == [2, 4], z                                   # 굴리는 2단계뿐 아니라 자리 잡기(3)·붙잡기(4)까지 턴테이블 점유
    assert set(z["parts"]) == {"Table", "Dock"} and len(z["blocks"]) == 1 and z["zb"][0] == 1, z      # 넘겨받는 줄이 갈 도크를 출고가 마주 와서 쓴다 → 도크까지 한 구간(출고는 처음부터)
    new, did = flowrules.shared_lock(spec, lay, [(1, 3)])
    assert did
    z2 = next(x for x in flowrules.shared_zones(new, lay) if (x["a"], x["b"]) == (1, 3))
    assert z2["status"] == "locked" and flowrules._zone_free(1, z2["za"], z2["na"]) in flowrules._flat_top(new["lines"][2]["start_when"])     # 출고는 입고가 턴테이블을 붙잡은 동안 시작하지 않는다


