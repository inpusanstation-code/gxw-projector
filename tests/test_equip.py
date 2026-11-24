"""설비 루틴 · 분류 규칙(routines.py) · 분류 결과 레지스터(flowgen sorts) · 자리 맞추기(align.py)"""
import align
import flowauto
import flowgen
import routines


def _scene():
    tag = lambda d, n: {"device": d, "name": n}  # noqa: E731
    return {"tags": {"inputs": [tag("X0", "Start"), tag("X1", "QC | At pusher"), tag("X2", "QC | Pusher front"), tag("X3", "QC | Pusher back"), tag("X4", "WH | Dock 1"), tag("X5", "WH | Dock 2")],
                     "outputs": [tag("Y20", "QC | Belt"), tag("Y21", "QC | Pusher"), tag("Y22", "WH | Out 1"), tag("Y23", "WH | Out 2")],
                     "input_registers": [tag("D10", "QC | Vision"), tag("D14", "WH | RFID status"), tag("D16", "WH | RFID data"), tag("D50", "WH | RFID data 2")],
                     "holding_registers": []}}


def _spec():
    step = lambda o, d: {"name": "s", "outs": [o], "until": {"type": "on", "dev": d}}  # noqa: E731
    return {"auto_start": True, "start": "X0", "steps": [step("Y20", "X1")],
            "lines": [{"name": "Out 1", "start": "", "end": "X4", "repeat": True, "start_when": {"type": "on", "dev": "X1"}, "steps": [step("Y22", "X4")]},
                      {"name": "Out 2", "start": "", "end": "X5", "repeat": True, "start_when": {"type": "on", "dev": "X1"}, "steps": [step("Y23", "X5")]}]}


def test_terms_become_conditions():
    cs = routines.conds([{"dev": "X1", "test": "on"}, {"dev": "D10", "test": "range", "value": 4, "value2": 6}, {"dev": "D16", "test": "odd"}])
    assert cs == [{"type": "on", "dev": "X1"}, {"type": "cmp", "dev": "D10", "op": ">=", "value": 4}, {"type": "cmp", "dev": "D10", "op": "<=", "value": 6},
                  {"type": "bit", "dev": "D16", "bit": 0, "value": 1}]
    alt = routines.conds([{"dev": "D16", "test": "even"}], {"D16": {"status": "D14", "data": "D50"}})[0]
    assert alt["type"] == "any" and alt["conds"][1]["conds"][1]["dev"] == "D50"


def test_pusher_routine_becomes_a_module_and_builds():
    spec, scene = _spec(), _scene()
    opts = {"terms": [{"dev": "X1", "test": "on"}, {"dev": "D10", "test": "=", "value": 4}], "delay": 0.3, "outs": ["Y21"],
            "hold": {"type": "on", "dev": "X2"}, "back": {"type": "on", "dev": "X3"}, "rearm": True}
    new = flowauto.apply_ops(spec, routines.ops(spec, "KEY", "QC 푸셔", opts))
    ln = new["lines"][-1]
    assert ln["name"] == "루틴 · QC 푸셔" and [s["name"] for s in ln["steps"]] == ["자리까지 기다림", "움직임", "돌아오기", "부품이 떠날 때까지"]
    assert ln["steps"][1]["outs"] == ["Y21"] and ln["steps"][3]["until"] == {"type": "off", "dev": "X1"} and new["ui"]["routines"]["KEY"]["line"] == ln["name"]
    il = flowgen.build_il(flowgen.normalize(new, scene), scene)["il"]
    assert "AND= D10 K4" in il and "OUT Y21" in il
    again = flowauto.apply_ops(new, routines.ops(new, "KEY", "QC 푸셔", {**opts, "on": False}))       # 다시 넣으면 그 줄만 바뀐다(줄 수 그대로) · 끄면 결코 안 맞는 조건
    assert len(again["lines"]) == len(new["lines"]) and again["lines"][-1]["start_when"] == routines.NEVER
    flowgen.build_il(flowgen.normalize(again, scene), scene)


def test_sort_rules_write_a_result_register_first_match_wins():
    spec, scene = _spec(), _scene()
    cfg = {"name": "창고", "targets": [{"line": "Out 1", "label": "크레인 1", "base": [{"type": "on", "dev": "X1"}]}, {"line": "Out 2", "label": "크레인 2", "base": [{"type": "on", "dev": "X1"}]}],
           "rules": [{"terms": [{"dev": "D16", "test": "<", "value": 100}], "to": 1}, {"kind": "fewer", "to": 0}], "default": 1}
    new = flowauto.apply_ops(spec, routines.sort_ops(spec, 0, cfg))
    assert new["lines"][0]["start_when"]["conds"][-1] == {"type": "cmp", "dev": "D700", "op": "=", "value": 0}
    il = flowgen.build_il(flowgen.normalize(new, scene), scene)["il"].splitlines()
    a, b, c = il.index("MOV K1 D700"), il.index("AND<= D230 D250"), il.index("AND< D16 K100")
    assert a < b < c and il[b + 1] == "MOV K0 D700" and il[c + 1] == "MOV K1 D700"      # 기본값 → 뒤 규칙 → 앞 규칙(나중의 MOV가 이긴다 = 위의 규칙이 먼저)
    assert "덜 보낸 쪽" in routines.sort_text(cfg, {}) and new["ui"]["sorts"][0]["default"] == 1
    again = flowauto.apply_ops(new, routines.sort_ops(new, 0, {**cfg, "rules": []}))    # 다시 넣어도 시작 조건에 비교가 쌓이지 않는다
    assert [c2 for c2 in again["lines"][0]["start_when"]["conds"] if c2.get("dev") == "D700"] == [{"type": "cmp", "dev": "D700", "op": "=", "value": 0}]


def test_old_warehouse_modes_map_to_rules():
    ws = {"reader": "D16", "alt": {"status": "D14", "data": "D50"}, "mode": "parity", "targets": [{"line": "Out 1", "label": "A"}, {"line": "Out 2", "label": "B"}]}
    c = routines.sort_from_wh(ws)
    assert c["rules"] == [{"terms": [{"dev": "D16", "test": "even"}], "to": 0}] and c["default"] == 1 and c["alts"]["D16"]["data"] == "D50"
    assert routines.sort_from_wh({**ws, "mode": "free"})["rules"] == [{"kind": "idle", "to": 1}]


def _part(i, prefab, x, z, fx=1.0, fz=0.0, y=0.375, tags=()):
    return {"i": i, "prefab": prefab, "x": x, "z": z, "y": y, "fx": fx, "fz": fz, "len": 0, "key": f"k{i}", "tags": list(tags), "names": []}


def test_pusher_is_fitted_to_the_stock_spot():
    # 기본 장면 Separating Station: 컨베이어 중심에서 0.875 m 옆 · 벨트보다 0.375 m 위 · 미는 쪽(Right)이 컨베이어를 향함
    lay = {"parts": [_part(0, "BeltConveyor4M", 10, 5), _part(1, "Pusher", 10.5, 5.875, 1.0, 0.0, 0.75), _part(2, "Pusher", 10.5, 6.5, -1.0, 0.0, 1.5),
                     _part(3, "DiffusePhotoelectricSensor", 10.0, 5.5)]}
    assert align.fit(lay, 1)["ok"]                                    # 맞게 놓인 것: Forward (1, 0) → Right (fz, -fx) = (0, -1) = 컨베이어 쪽
    r = align.fit(lay, 2)
    assert not r["ok"] and r["move"]["z"] == 5.875 and r["move"]["y"] == 0.75 and r["move"]["forward"] == [1, 0] and len(r["why"]) == 3
    assert align.fit(lay, 1, sensor=3)["move"]["x"] == 10.25           # 신호 센서보다 0.25 m 뒤
    assert [it["id"] for it in align.issues(lay)] == ["fit:2"]


def test_gap_moves_the_free_side_as_a_group():
    lay = {"parts": [_part(0, "BeltConveyor2M", 1, 0), _part(1, "BeltConveyor2M", 3.5, 0), _part(2, "DiffusePhotoelectricSensor", 1.5, 0.5),
                     _part(3, "BeltConveyor2M", 5.625, 0)]}
    found = align.issues(lay)                                          # 0 → 1 사이 0.5 m 틈 · 1 → 3 사이 0.125 m는 보통 간격
    assert [it["id"] for it in found] == ["gap:0:1"] and found[0]["fixable"]
    mv = {m["part"]: m for m in align.moves_of(found)}
    assert mv[0]["x"] == 1.5 and mv[2]["x"] == 2.0 and 1 not in mv       # 앞 묶음(컨베이어 + 붙은 센서)이 0.5 m 앞으로


def test_what_the_ai_put_in_the_design_shows_up_in_the_settings_window():
    """AI가 루틴 줄의 조건을 직접 고쳤으면(센서 기준 + 다른 구간의 단계) 화면 옵션은 설계에서 읽은 것 — 곁의 센서가 아닌 조건은 keep으로 지킨다"""
    import sortcfg
    saved = {"terms": [{"dev": "X1", "test": "on"}], "delay": 0, "outs": ["Y21"], "hold": {"type": "time", "sec": 1.5}, "back": None, "rearm": False, "line": "루틴 · 분류기"}
    ln = {"name": "루틴 · 분류기", "start_when": {"type": "all", "conds": [{"type": "cmp", "dev": "D10", "op": "=", "value": 2}, {"type": "cmp", "dev": "D240", "op": "=", "value": 3}]},
          "steps": [{"name": "자리까지 기다림", "outs": [], "until": {"type": "time", "sec": 3}}, {"name": "움직임", "outs": ["Y21"], "until": {"type": "time", "sec": 1.5}}]}
    got = routines.opts_from_line(ln, saved, ["X1", "D10"])
    assert got["terms"] == [{"dev": "D10", "test": "=", "value": 2}] and got["keep"] == [{"type": "cmp", "dev": "D240", "op": "=", "value": 3}]
    assert got["delay"] == 3 and got["outs"] == ["Y21"] and got["hold"] == {"type": "time", "sec": 1.5}
    again = routines.line("루틴 · 분류기", got)                # 다시 넣어도 AI가 넣은 조건이 남는다
    assert again["start_when"] == ln["start_when"] and [s["name"] for s in again["steps"]] == ["자리까지 기다림", "움직임"]
    simple, extras = sortcfg.split_cond(ln["start_when"], {"D10", "X1"})          # 간단한 칸: 비전 값 2에 체크 · 나머지는 '함께 걸린 조건'
    assert simple == {"dev": "D10", "op": "=", "values": [2]} and extras == [{"type": "cmp", "dev": "D240", "op": "=", "value": 3}]
    assert routines.opts_from_line({"start_when": dict(routines.NEVER), "steps": []}, saved, ["X1"]) is None
