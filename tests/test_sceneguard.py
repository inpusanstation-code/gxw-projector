"""앱이 스스로 장면 파일을 고치는 일 — 설정 scene_edit(ask·auto·never) · OPC/다른 드라이버 장면은 안 고침 · 백업·기록·되돌리기(gxw_ladder/sceneguard.py)"""
import os
import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fiorefresh  # noqa: E402
from gxw_ladder import factoryio, sceneguard  # noqa: E402
from test_fioview import LAYOUT_XML, WIRE_XML  # noqa: E402
from test_fiorefresh import SCENE, FakeApi, FakeOps, _run  # noqa: E402


@pytest.fixture
def api(tmp_path, monkeypatch):
    import app
    d = tmp_path / "data"
    for name, sub in (("DATA", ""), ("SETTINGS_FILE", "settings.json"), ("MAPS", "maps"), ("EDITS", "edits")):
        monkeypatch.setattr(app, name, d / sub if sub else d)
    a = app.Api()
    a._mcp.file = d / "mcp.json"
    assert a.open_project(str(Path(__file__).resolve().parent.parent / "examples" / "factoryIO5.gxw"))["ok"]
    yield a
    a.shutdown()
    sceneguard.configure(None)


def _layout(tmp_path, name="L.factoryio", driver="0"):
    p = tmp_path / name
    p.write_bytes(b"\xef\xbb\xbf" + LAYOUT_XML.replace('CurrentDriver="0"', f'CurrentDriver="{driver}"').encode("utf-8"))
    return p


def _wire(tmp_path, name="W.factoryio"):
    p = tmp_path / name
    p.write_bytes(WIRE_XML.encode("utf-8"))
    return p


def _tops(p):
    return [c for c in factoryio.read_layout(p)["cameras"] if c["name"].startswith(factoryio.TOP_PREFIX)]


def test_ask_mode_does_not_touch_the_scene_and_asks_once(api, tmp_path):
    p = _layout(tmp_path)
    raw = p.read_bytes()
    assert api._settings.get()["scene_edit"] == "ask"
    r = api.scene_info(str(p), True)                                   # 장면을 골라 열기
    assert r["ok"] and r["top_made"] == 0 and p.read_bytes() == raw and not list(tmp_path.glob("*.bak-*"))
    assert r["scene_ask"]["path"] == str(p) and "cams" in r["scene_ask"]["kinds"]
    q = _wire(tmp_path)
    qraw = q.read_bytes()
    w = api.scene_wire_controls(str(q), auto=True)                     # QA·자동 연결이 부르는 길
    assert w["ok"] and w["added"] == [] and w["skipped"] == "ask" and q.read_bytes() == qraw
    assert api._scene_ask_payload(str(q))["kinds"] == ["wire"]
    api.scene_edit_answer(str(q), True)
    assert api.scene_auto_apply(str(q))["done"] and factoryio.controls(factoryio.read_scene(q))
    assert api.scene_top_cameras(str(p), True)["skipped"] == "ask" and p.read_bytes() == raw
    # 대답: 고쳐도 됨 → 미뤄 둔 고침
    api.scene_edit_answer(str(p), True)
    a = api.scene_auto_apply(str(p))
    assert a["ok"] and a["need_reopen"] and _tops(p) and p.read_bytes() != raw
    assert api._scene_ask_payload(str(p)) is None
    log = api.scene_edits()["edits"]
    assert log and all(e["who"] == "auto" for e in log) and {e["what"] for e in log} >= {"wire_controls", "add_top_cameras"}
    b = Path(log[0]["backup"])
    assert b.is_file() and b.name.startswith(p.name + ".gxw-orig-") and b.read_bytes() == raw          # 세션 첫 고침 전 모습
    # 되돌리기
    u = api.scene_edit_undo(log[0]["id"])
    assert u["ok"] and p.read_bytes() == raw and Path(u["kept"]).is_file()
    assert api.scene_edits()["edits"][0]["what"] == "restore"


def test_answer_no_and_never_keep_the_scene(api, tmp_path):
    p = _layout(tmp_path)
    raw = p.read_bytes()
    api.scene_info(str(p), True)
    api.scene_edit_answer(str(p), False)
    assert api._scene_auto(str(p)) == "no" and api._scene_ask_payload(str(p)) is None
    assert not api.scene_auto_apply(str(p))["ok"] and p.read_bytes() == raw
    q = _layout(tmp_path, "Q.factoryio")
    api._settings.data["scene_edit"] = "never"
    r = api.scene_info(str(q), True)
    w = _wire(tmp_path)
    assert r["top_made"] == 0 and r["scene_ask"] is None and api.scene_wire_controls(str(w), auto=True)["skipped"] == "no"
    assert w.read_bytes() == WIRE_XML.encode("utf-8")
    api.scene_edit_forget()
    assert api._settings.get()["scene_edit_ok"] == {}


def test_auto_mode_behaves_as_before(api, tmp_path):
    p = _layout(tmp_path)
    api._settings.data["scene_edit"] = "auto"
    r = api.scene_info(str(p), True)
    assert r["top_made"] > 0 and _tops(p) and r["scene_ask"] is None


def test_opc_projects_and_other_drivers_are_never_auto_touched(api, tmp_path):
    api._settings.data["scene_edit"] = "auto"
    p = _layout(tmp_path)
    raw = p.read_bytes()
    api._rt.mapping.update(scene=str(p), opc_tags={"X0": "ns=1;s=a"})
    assert api._scene_auto(str(p)) == "no"
    assert api.scene_info(str(p), True)["top_made"] == 0 and api.scene_wire_controls(None, auto=True)["added"] == [] and p.read_bytes() == raw
    api._rt.mapping.pop("opc_tags")
    q = _layout(tmp_path, "OPC.factoryio", driver="7")                 # 다른 드라이버로 저장된 장면
    assert api._scene_auto(str(q)) == "no" and api.scene_info(str(q), True)["top_made"] == 0
    # 단추로 직접 시킨 것(auto=False)은 한다 — 기록은 남는다
    s = _wire(tmp_path)
    api._rt.mapping.update(scene=str(s), opc_tags={"X0": "ns=1;s=a"})
    assert api.scene_wire_controls(None, auto=True)["added"] == [] and s.read_bytes() == WIRE_XML.encode("utf-8")
    w = api.scene_wire_controls(str(s))
    assert w["ok"] and w["added"] and api.scene_edits(str(s))["edits"][0]["who"] == "user"


def test_refresh_does_not_switch_the_driver_without_permission(api, tmp_path, monkeypatch):
    p = tmp_path / "S.factoryio"
    p.write_bytes(b"\xef\xbb\xbf" + SCENE.encode("utf-8"))
    raw = p.read_bytes()
    r = api.fio_refresh_start({"path": str(p), "reopen": True})       # ask: 시작하지 않고 묻는다
    assert not r["ok"] and "driver" in r["scene_ask"]["kinds"] and api._refresh is None and p.read_bytes() == raw
    monkeypatch.setattr(factoryio, "find_server", lambda s=None: ({}, {"host": "127.0.0.1", "port": 504}, {"inputs": [True]}))
    fa = FakeApi(tmp_path)
    fa._scene_auto = lambda path, kind="": "no"
    st = _run(fiorefresh.Refresh(fa, {"path": str(p)}, FakeOps()))
    assert st["scene"] == "ok" and p.read_bytes() == raw
    fa._scene_auto = lambda path, kind="": "yes"
    _run(fiorefresh.Refresh(fa, {"path": str(p)}, FakeOps()))
    assert factoryio.read_scene(p)["modbus_server"]


def test_stock_and_read_only_scenes_are_refused(tmp_path):
    stock = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Real Games" / "Factory IO" / "Scenes" / "x.factoryio"
    assert sceneguard.is_stock(stock)
    with pytest.raises(PermissionError):
        sceneguard.check(stock)
    p = _layout(tmp_path)
    raw = p.read_bytes()
    os.chmod(p, stat.S_IREAD)
    try:
        with pytest.raises(PermissionError):
            factoryio.wire_controls(p)
        assert p.read_bytes() == raw and not list(tmp_path.glob("*.bak-*")) and not list(tmp_path.glob("*tmp"))
    finally:
        os.chmod(p, stat.S_IREAD | stat.S_IWRITE)


def test_ai_tool_edits_go_through_the_guard(tmp_path):
    """AI 도구의 설비 옮기기(agenttools.move_parts)도 세션 백업 + 기록 — 동작은 그대로"""
    import agenttools
    sceneguard.configure(tmp_path / "data")
    try:
        p = _layout(tmp_path)
        key = factoryio.read_layout(p)["parts"][0]["key"]
        with sceneguard.actor("ai"):
            r = agenttools.move_parts(p, [{"key": key, "x": 1.0, "z": 2.0}])
        assert r["changed"] == 1 and Path(r["backup"]).is_file()
        e = sceneguard.recent(5, p)[0]
        assert e["what"] == "move_parts" and e["who"] == "ai" and Path(e["backup"]).is_file()
    finally:
        sceneguard.configure(None)
