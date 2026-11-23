"""AI 자율 QA의 부품: 되돌림 신호 짝 찾기 · 설비 옮기기(장면 파일) · AI가 내는 줄 읽기 · 도구가 창구에 등록됐는지."""
import json

import agenttools
import mcp_server
import qaagent

SCENE = """<?xml version="1.0" encoding="utf-8"?>
<Scene>
  <Object Locked="False">
    <Proxy PrefabName="DiffusePhotoelectricSensor" Key="aaaa1111-0000-0000-0000-000000000001">
      <Position X="364" Y="9" Z="124" />
      <Rotation X="0" Y="0" Z="0" W="1" />
      <Forward X="0" Y="0" Z="1" />
      <Up X="0" Y="1" Z="0" />
      <Right X="1" Y="0" Z="0" />
    </Proxy>
  </Object>
</Scene>
"""


def test_pairs_finds_actuator_with_feedback_only():
    lay = {"parts": [
        {"prefab": "PositioningRightBar", "x": 1, "z": 1, "tags": [
            {"device": "X25", "name": "Limit", "role": "", "table": "inputs"}, {"device": "Y51", "name": "Raise", "role": "", "table": "outputs"},
            {"device": "X26", "name": "Clamped", "role": "clampGroupIO", "table": "inputs"}, {"device": "Y52", "name": "Clamp", "role": "clampGroupIO", "table": "outputs"}]},
        {"prefab": "TwoAxisPickNPlace", "x": 2, "z": 1, "tags": [
            {"device": "X20", "name": "Moving Z", "role": "Picker", "table": "inputs"}, {"device": "Y4A", "name": "Z", "role": "Picker", "table": "outputs"},
            {"device": "X22", "name": "Detected", "role": "Gripper", "table": "inputs"}, {"device": "Y4C", "name": "Grab", "role": "Gripper", "table": "outputs"}]},
        {"prefab": "BeltConveyor2M", "x": 3, "z": 1, "tags": [{"device": "Y48", "name": "conv", "role": "", "table": "outputs"}]},
    ]}
    got = {(p["out"], p["in"]) for p in agenttools.pairs(lay)}
    assert got == {("Y51", "X25"), ("Y52", "X26"), ("Y4A", "X20")}      # 집게의 Grab ↔ Detected(부품이 있어야 켜짐)와 컨베이어는 뺀다


def test_move_part_edits_only_that_part_with_integer_grid(tmp_path):
    f = tmp_path / "s.factoryio"
    f.write_bytes(SCENE.encode("utf-8"))
    r = agenttools.move_part(f, "aaaa1111-0000-0000-0000-000000000001", x=46.5, z=14.0, forward=[-1, 0])
    s = f.read_text(encoding="utf-8")
    assert r["changed"] and r["old"] == {"x": 45.5, "y": 9 / 8, "z": 15.5} and r["new"] == {"x": 46.5, "y": 9 / 8, "z": 14.0}
    assert '<Position X="372" Y="9" Z="112" />' in s and '<Forward X="-1" Y="0" Z="0" />' in s and '<Right X="0" Y="0" Z="1" />' in s
    assert (tmp_path / r["backup"].split("\\")[-1].split("/")[-1]).exists()
    assert agenttools.move_part(f, "aaaa1111-0000-0000-0000-000000000001", x=46.5)["changed"] is False      # 같은 자리면 고치지 않는다


def test_agent_reads_stream_lines():
    a = qaagent.Agent(api=None, goal="팔레트가 떨어진다")
    a._line(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "상태를 읽습니다"},
                                                                    {"type": "tool_use", "name": "mcp__gxw__gxw_pulse", "input": {"device": "Y52"}}]}}))
    a._line(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "is_error": True, "content": [{"type": "text", "text": "거절"}]}]}}))
    a._line("not json")
    a._line(json.dumps({"type": "result", "result": "끝까지 돌았습니다", "is_error": False}))
    kinds = [l["kind"] for l in a.log]
    assert kinds == ["say", "tool", "error", "result"] and a.calls == 1 and a.summary == "끝까지 돌았습니다"
    assert a.log[1]["text"].startswith("gxw_pulse ") and "팔레트가 떨어진다" in a._task()


def test_agent_tools_are_registered_with_levels():
    names = {t[0]: t[1] for t in mcp_server.TOOLS}
    for n in ("gxw_selfcheck", "gxw_pulse", "gxw_watch", "gxw_start", "gxw_design_apply"):
        assert names[n] == "control" and hasattr(mcp_server.Control, n)
    assert names["gxw_screenshot"] == "read" and names["gxw_scene_move"] == "setup" and names["gxw_fio_refresh"] == "control"
    assert "Clamped" in qaagent.PLAYBOOK and "gxw_stock_scene" in qaagent.PLAYBOOK
