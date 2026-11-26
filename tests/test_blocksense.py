"""구간 센서(blocksense): 같이 쓰는 길에 도착 센서가 없는 설비 찾기 · 새 센서로 단계 나누기 · 서는 자리의 센서 옮기기"""
import blocksense
import flowrules


def _tag(dev, name, table="outputs"):
    return {"device": dev, "name": name, "table": table, "addr": 0, "role": ""}


def _lay(mid_sensor=False, last_at=1.6):
    conv = lambda i, x, y: {"i": i, "key": f"c{i}", "prefab": "RollerConveyor2M", "kind": "conveyor", "x": x, "z": 0.0, "y": 0.5, "fx": 1.0, "fz": 0.0, "len": 2.0, "tags": [_tag(y, f"P{i + 1} | Run")]}      # noqa: E731
    sen = lambda i, x, d, nm: {"i": i, "key": f"s{i}", "prefab": "DiffusePhotoelectricSensor", "kind": "io", "x": x, "z": 0.6, "y": 0.9, "table": "inputs", "fx": 0.0, "fz": -1.0, "len": 0, "tags": [_tag(d, nm, "inputs")]}      # noqa: E731
    parts = [conv(0, 0.0, "Y1"), conv(1, 2.0, "Y2"), conv(2, 4.0, "Y3"), sen(3, 0.5, "X1", "P1 | Detected"), sen(4, 4.0 - 1.0 + last_at, "X3", "P3 | Detected")]
    if mid_sensor:
        parts.append(sen(5, 2.0, "X2", "P2 | Block detected"))
    return {"parts": parts}


def _spec():
    t = {"type": "time", "sec": 1.0}
    st = lambda nm, outs, u: {"name": nm, "outs": outs, "sets": [], "sort": [], "until": u}      # noqa: E731
    go = lambda nm: {"name": nm, "start": "", "start_when": {"type": "cmp", "dev": "D900" if nm == "입고" else "D901", "op": "=", "value": 1},      # noqa: E731
                     "steps": [st("P1에 오기", ["Y1"], {"type": "on", "dev": "X1"}), st("P1 → P3", ["Y1", "Y2", "Y3"], {"type": "on", "dev": "X3"}), st("P3 길이 빌 때까지", [], dict(t)), st("나감", ["Y3"], dict(t))]}
    return {"steps": [st("-", [], dict(t))], "lines": [go("입고"), go("출고")]}


def test_missing_block_sensor_is_found_and_then_used_to_split_the_step():
    found = blocksense.plan(_spec(), _lay())
    add = [o for o in found if o["kind"] == "add"]
    assert len(add) == 1 and add[0]["name"] == "P2" and add[0]["fixable"]                        # 가운데 컨베이어에 도착 센서가 없다
    assert abs(add[0]["x"] - 2.0) < 0.01 and abs(abs(add[0]["z"]) - 0.6) < 0.01                  # 짧은 컨베이어는 가운데 · 옆 거리는 본뜬 센서 그대로
    ops = blocksense.scene_ops(found)
    assert ops["add"][0]["prefab"] == "DiffusePhotoelectricSensor" and ops["add"][0]["like"]
    lay = _lay(mid_sensor=True)
    assert not [o for o in blocksense.plan(_spec(), lay) if o["kind"] == "add"]                  # 놓은 뒤에는 더 찾지 않는다
    new, did = blocksense.use_sensors(_spec(), lay)
    a = new["lines"][0]["steps"]
    assert did and len(a) == 5 and a[1]["until"] == {"type": "on", "dev": "X2"} and a[1]["outs"] == ["Y1", "Y2"]      # P2까지 먼저(P3는 아직 안 굴림)
    assert a[2]["outs"] == ["Y1", "Y2", "Y3"] and a[2]["until"] == {"type": "on", "dev": "X3"}
    assert blocksense.use_sensors(new, lay)[1] == []                                             # 다시 해도 더 나누지 않는다
    z0 = flowrules.shared_zones(_spec(), lay)[0]
    z1 = flowrules.shared_zones(new, lay)[0]
    assert len(z1["blocks"]) > len(z0["blocks"])                                                 # 구간이 하나 더 생겼다(뒤 줄이 한 칸 더 가까이)


def test_stop_sensor_too_close_to_the_entry_is_moved_downstream():
    found = blocksense.plan(_spec(), _lay(mid_sensor=True, last_at=0.4))                         # P3 센서가 들어오는 끝에서 0.4 m — 선 팔레트(1 m)가 P2에 걸친다
    mv = [o for o in found if o["kind"] == "move"]
    assert len(mv) == 1 and mv[0]["fixable"] and mv[0]["key"] == "s4" and abs(mv[0]["x"] - (3.0 + 1.15)) < 0.01
    assert not [o for o in blocksense.plan(_spec(), _lay(mid_sensor=True, last_at=1.6)) if o["kind"] == "move"]
