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


def test_feedback_sent_while_working_rides_on_the_next_tool_answer():
    """하는 중에 온 피드백은 끊지 않고 다음 도구의 답 끝에 붙어 간다(한 번만) — 지켜보는 도구는 그동안 기다리지 않는다"""
    import types
    import app
    import mcp_server
    api = app.Api.__new__(app.Api)
    api._agent_notes, api._user_imgs = [], []
    api._agent = types.SimpleNamespace(state="running", _add=lambda *a: None, view=lambda since=0: {})
    api._decode_images = lambda imgs: []
    assert app.Api.qa_agent_note(api, "  ", None) == {"ok": False}
    r = app.Api.qa_agent_note(api, "그 컨베이어 말고 푸셔를 봐", None)
    assert r == {"ok": True, "id": 1}
    srv = mcp_server.McpServer.__new__(mcp_server.McpServer)
    srv.api = api
    first = srv._user_note()
    assert "사용자가 방금 보낸 피드백" in first and "푸셔를 봐" in first
    assert srv._user_note() == ""                             # 한 번 읽히면 다시 붙지 않는다
    assert app.Api.qa_agent_poll(api)["notes_read"] == [1]
    api._agent.state = "done"                                  # 끝난 뒤에는 받지 않는다(화면이 대기에 둔다)
    assert app.Api.qa_agent_note(api, "늦은 말", None) == {"ok": False}


def test_manual_fix_diff_names_what_the_user_moved():
    import app
    part = lambda i, key, x, z, fx=1.0, fz=0.0, name="QC | Belt": {"i": i, "key": key, "prefab": "BeltConveyor2M", "x": x, "z": z, "y": 0.0, "fx": fx, "fz": fz,
                                                                    "tags": [{"name": name}]}  # noqa: E731
    before = app.Api._layout_snap({"parts": [part(0, "A", 1.0, 2.0), part(1, "B", 5.0, 2.0), part(2, "C", 9.0, 2.0, name="Out | Belt")]})
    after = app.Api._layout_snap({"parts": [part(0, "A", 1.0, 2.0), part(1, "B", 5.25, 2.0, 0.0, 1.0), part(2, "D", 3.0, 4.0, name="New | Sensor")]})
    ch = {c["kind"]: c for c in app.Api.layout_diff(before, after)}
    assert set(ch) == {"moved", "added", "removed"}
    assert "x +0.25 m" in ch["moved"]["text"] and "방향 +x → +z" in ch["moved"]["text"] and ch["moved"]["name"] == "QC"
    assert ch["added"]["name"] == "New" and ch["removed"]["name"] == "Out"
    assert app.Api.layout_diff(before, before) == []
