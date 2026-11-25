"""QA 배치도: 공정 흐름 선(Api.flow_lines) · 설비를 옮겨 흐름 바꾸기(Api.layout_move_apply)"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))

from test_partinfo import api  # noqa: E402,F401


def test_flow_lines_follow_the_conveyors_and_user_edits_win(api):  # noqa: F811
    r = api.flow_lines()
    parts = api._part_ctx()["layout"]["parts"]
    assert r["ok"] and r["lines"][0]["name"] == "본 흐름" and not r["lines"][0]["user"]
    assert [parts[i]["prefab"] for i in r["lines"][0]["parts"]] == ["BeltConveyor2M"]       # 센서로 꺾지 않는다 — 센서가 놓인 컨베이어 하나
    conv = next(q for q in parts if q["prefab"] == "BeltConveyor2M")
    btn = next(q for q in parts if q["prefab"] == "StartPushButton")
    assert not api.flow_edit_apply(0, [conv["key"]])["ok"]                                   # 설비 둘 이상
    e = api.flow_edit_apply(0, [conv["key"], btn["key"]], "끝을 바꿈")
    assert e["ok"] and "흐름을 직접 고쳤다" in e["text"] and "새로 들어온 설비" in e["text"] and "끝을 바꿈" in e["text"]
    line = api.flow_lines()["lines"][0]
    assert line["user"] and line["parts"] == [conv["i"], btn["i"]]                            # 고친 차례가 먼저
    assert api.flow_edit_apply(0, [])["ok"] and not api.flow_lines()["lines"][0]["user"]      # 지우면 자동 차례로


def test_moving_a_sensor_writes_the_scene_and_briefs_the_ai(api):  # noqa: F811
    from gxw_ladder import factoryio
    parts = api._part_ctx()["layout"]["parts"]
    sens = next(q for q in parts if q["prefab"] == "DiffusePhotoelectricSensor")
    assert not api.layout_move_apply([], "")["ok"]
    assert not api.layout_move_apply([{"key": sens["key"], "x": sens["x"], "z": sens["z"]}])["ok"]      # 같은 자리
    r = api.layout_move_apply([{"key": sens["key"], "x": sens["x"] + 0.5, "z": 0.26}], "센서를 끝으로")
    assert r["ok"] and r["n"] == 1 and Path(r["backup"]).is_file()
    assert "x +0.50 m" in r["changes"][0]["text"] and "z +0.25 m" in r["changes"][0]["text"]          # 1/8 m 칸에 맞춰 들어간다
    assert "공정 흐름을 바꿨다" in r["text"] and "센서를 끝으로" in r["text"] and "되돌리지 않는다" in r["text"]
    after = next(q for q in factoryio.read_layout(api._scene_path)["parts"] if q["key"] == sens["key"])
    assert (after["x"], after["z"]) == (sens["x"] + 0.5, 0.25)
