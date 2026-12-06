"""Factory IO 화면 보기: 그림 만들기(Windows 없이 되는 부분), AI에게 그림 붙이기, 못 받는 모델이면 그림 없이 다시"""
import base64
import struct
import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gxw_ladder import fioview  # noqa: E402


def test_fit_keeps_ratio_and_never_enlarges():
    assert fioview.fit(1920, 1080, 960) == (960, 540)
    assert fioview.fit(800, 600, 960) == (800, 600)
    with pytest.raises(fioview.ViewError):
        fioview.fit(0, 0, 960)


def test_png_fallback_is_a_valid_png_with_swapped_channels():
    bgra = bytes([255, 0, 0, 0]) * 4 + bytes([0, 0, 255, 0]) * 4       # 첫 줄 파랑, 둘째 줄 빨강 (4×2)
    png = fioview._png(bgra, 4, 2)
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", png[16:24]) == (4, 2)
    n = struct.unpack(">I", png[33:37])[0]
    raw = zlib.decompress(png[41:41 + n])
    assert raw[1:4] == bytes([0, 0, 255]) and raw[14:17] == bytes([255, 0, 0])     # RGB로: 파랑, 빨강
    assert fioview.is_blank(bytes(4 * 64)) and not fioview.is_blank(bgra * 8)


def test_encode_gives_jpeg_when_pillow_is_there():
    pytest.importorskip("PIL")
    data, mime = fioview.encode(bytes([10, 120, 240, 0]) * (32 * 16), 32, 16)
    assert mime == "image/jpeg" and data[:2] == b"\xff\xd8"
    with pytest.raises(fioview.ViewError):
        fioview.encode(b"1234", 32, 16)


def test_not_windows_says_so():
    if sys.platform == "win32":
        pytest.skip("Windows에서는 실제 창을 찾는다")
    with pytest.raises(fioview.ViewError, match="Windows"):
        fioview.grab()


def test_images_take_each_providers_shape():
    import llm
    msgs = llm._messages("sys", "질문", [{"role": "user", "content": "앞"}, {"role": "assistant", "content": "답"}], [b"JPG", (b"PNG", "image/png")])
    b64 = base64.b64encode(b"JPG").decode()
    a = llm.wire_images(msgs, "anthropic")[-1]["content"]
    assert a[0] == {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}}
    assert a[1]["source"]["media_type"] == "image/png" and a[2] == {"type": "text", "text": "질문"}
    o = llm.wire_images(msgs, "openai")[-1]["content"]
    assert o[0] == {"type": "text", "text": "질문"} and o[1]["image_url"]["url"] == f"data:image/jpeg;base64,{b64}"
    assert llm.wire_images(msgs, "ollama")[-1]["images"][0] == b64 and llm.wire_images(msgs, "ollama")[-1]["content"] == "질문"
    assert llm.wire_images(msgs, "cli")[-1]["images"] and llm.wire_images(msgs, "cli")[-1]["content"] == "질문"   # Claude Code는 그림 파일로 본다(aicli)
    plain = llm._messages("sys", "질문", None)
    assert llm.wire_images(plain, "anthropic") is plain                  # 그림이 없으면 손대지 않는다


def test_model_that_rejects_images_is_asked_again_without_them(monkeypatch):
    import llm
    ai = llm.LLM({"provider": "openai", "openai_model": "m", "openai_url": "http://x"})
    seen = []

    def once(msgs, *a):
        seen.append(any(m.get("images") for m in msgs))
        if seen[-1]:
            raise llm.LLMError("API 오류 400: image input not supported")
        return "글만으로 답"

    monkeypatch.setattr(ai, "_chat_once", once)
    assert ai.chat("s", "u", images=[b"JPG"]) == "글만으로 답"
    assert seen == [True, False] and "400" in ai.vision_error
    assert ai.chat("s", "u") == "글만으로 답" and ai.vision_error == ""


def test_fix_and_tutor_send_the_factory_io_shot(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    try:
        assert api.open_project(str(ROOT / "examples" / "factoryIO5.gxw"))["ok"]
        calls = []

        class Fake:
            label, vision_error = "가짜", ""

            def chat_json(self, system, user, max_tokens=0, temperature=0, timeout=0, history=None, images=None):
                calls.append((user, images))
                return {"cause": "화면에서 보면 상자가 끼어 있다", "edits": []}

        import fixer
        monkeypatch.setattr(api, "_fio_shot", lambda: [(b"JPG", "image/jpeg")])
        plan, _h = fixer.propose(api, Fake(), api._rec, "상자가 안 움직여요", images=api._fio_shot())
        assert calls[0][1] == [(b"JPG", "image/jpeg")] and "[첨부 그림]" in calls[0][0] and plan["vision"] == {"sent": True, "error": ""}
        plan, _h = fixer.propose(api, Fake(), api._rec, "상자가 안 움직여요")
        assert calls[1][1] is None and "[첨부 그림]" not in calls[1][0] and plan["vision"]["sent"] is False
        monkeypatch.undo()
        if sys.platform != "win32":
            assert api._fio_shot() == [] and "Windows" in api.fio_view()["error"]      # 못 찍으면 그림 없이 그냥 간다
            api._settings.update(ai_vision=False)
            assert api._fio_shot() == []
    finally:
        api.shutdown()


class _Fn:
    """ctypes 함수 흉내 — 진짜처럼 사전의 열쇠가 못 되고(argtypes·restype를 붙일 수 있고) 부르면 주어진 일을 한다"""
    __hash__ = None

    def __init__(self, do=None):
        self.do, self.calls = do or (lambda *a: 1), 0

    def __call__(self, *a):
        self.calls += 1
        return self.do(*a)


def _fake_windows(monkeypatch, printed=True, iconic=False, pid=4242):
    """user32·gdi32를 흉내 낸다: 창 하나(800×600), PrintWindow가 되면 회색 그림, 안 되면 검은 그림 → 화면 BitBlt로 회색"""
    import ctypes
    import types
    state, posted = {"filled": False}, []

    def enum(cb, _l):
        cb(77, None)
        return 1

    def text(hwnd, buf, n):
        buf.value = "Factory I/O"
        return 11

    def owner(hwnd, ref):
        ref._obj.value = pid
        return 1

    def rect(hwnd, ref):
        ref._obj.right, ref._obj.bottom = 800, 600
        return 1

    def printw(*a):
        state["filled"] = printed
        return 1

    def bitblt(*a):
        state["filled"] = True
        return 1

    def dibits(dc, bmp, a, lines, buf, info, usage):
        buf[:] = (b"\x80" if state["filled"] else b"\x00") * len(buf)
        return lines

    u = types.SimpleNamespace(
        IsWindowVisible=_Fn(), IsIconic=_Fn(lambda h: int(iconic)), GetWindowTextLengthW=_Fn(lambda h: 11), GetWindowTextW=_Fn(text),
        GetWindowThreadProcessId=_Fn(owner), GetClientRect=_Fn(rect), ClientToScreen=_Fn(), GetDC=_Fn(lambda h: 9), ReleaseDC=_Fn(),
        PrintWindow=_Fn(printw), EnumWindows=_Fn(enum), PostMessageW=_Fn(lambda *a: posted.append(a) or 1), posted=posted)
    g = types.SimpleNamespace(
        CreateCompatibleDC=_Fn(lambda h: 5), CreateCompatibleBitmap=_Fn(lambda h, w, hh: 6), SelectObject=_Fn(lambda d, o: 3), DeleteObject=_Fn(),
        DeleteDC=_Fn(), SetStretchBltMode=_Fn(), BitBlt=_Fn(bitblt), StretchBlt=_Fn(), GetDIBits=_Fn(dibits))
    monkeypatch.setattr(ctypes, "windll", types.SimpleNamespace(user32=u, gdi32=g), raising=False)
    monkeypatch.setattr(ctypes, "WINFUNCTYPE", lambda *a: (lambda f: f), raising=False)
    monkeypatch.setattr(fioview, "WINDOWS", True)
    return u, g


def test_windows_path_runs_end_to_end_with_fake_api(monkeypatch):
    u, g = _fake_windows(monkeypatch)
    win = fioview.find_window(4242)
    assert win == {"hwnd": 77, "title": "Factory I/O", "w": 800, "h": 600, "min": False}
    assert fioview.find_window(1) is None and fioview.find_window(None)["hwnd"] == 77       # 다른 pid면 없음, pid 없이면 제목으로
    r = fioview.grab(400, 4242)
    assert (r["w"], r["h"], r["title"]) == (400, 300, "Factory I/O") and len(r["data"]) > 50
    assert u.PrintWindow.calls == 1 and g.BitBlt.calls == 0                                 # 찍혔으면 화면에서 다시 안 뜬다
    assert g.DeleteObject.calls == 2 and g.DeleteDC.calls == 2 and u.ReleaseDC.calls == 1   # 잡은 것은 다 놓는다
    assert fioview.grab(400, 999)["w"] == 400                                               # pid가 달라도 제목으로 찾는다


def test_black_printwindow_falls_back_to_the_screen(monkeypatch):
    u, g = _fake_windows(monkeypatch, printed=False)
    r = fioview.grab(800, 4242)
    assert g.BitBlt.calls == 1 and (r["w"], r["h"]) == (800, 600)
    _fake_windows(monkeypatch, iconic=True)
    with pytest.raises(fioview.ViewError, match="최소화"):
        fioview.grab(800, 4242)


def test_mouse_events_become_window_messages(monkeypatch):
    u, _g = _fake_windows(monkeypatch)
    n = fioview.send_input([{"t": "move", "x": 10, "y": 20, "b": ""}, {"t": "ldown", "x": 10, "y": 20, "b": "l"}, {"t": "move", "x": 5000, "y": -3, "b": "lr"},
                            {"t": "lup", "x": 10, "y": 20}, {"t": "wheel", "x": 1, "y": 2, "d": -120}, {"t": "format-disk"}, "x"], 4242)
    assert n == 5
    assert u.posted[0] == (77, 0x0200, 0, (20 << 16) | 10) and u.posted[1] == (77, 0x0201, 1, (20 << 16) | 10)
    assert u.posted[2] == (77, 0x0200, 3, (0 << 16) | 799)                 # 좌표는 창(800×600) 안으로, 단추 둘
    assert u.posted[4][1] == 0x020A and u.posted[4][2] == ((-120) & 0xFFFF) << 16
    assert fioview.pack_events([{"t": "wheel", "x": 0, "y": 0, "d": 999999}], 10, 10)[0][3] == 1200
    assert fioview.grab(400, 4242)["cw"] == 800


def test_control_tags_run_pause_reset_camera(tmp_path, monkeypatch):
    import threading
    import time
    from gxw_ladder import factoryio
    from gxw_ladder.modbus import ModbusDataStore, ModbusServer
    from gxw_ladder.runtime import FactoryIOLink
    scene = {"name": "S", "tags": {"outputs": [{"addr": 0, "name": "Conveyor"}, {"addr": 43, "name": "FACTORY I/O (Run)"}, {"addr": 49, "name": "FACTORY I/O (Reset)"}],
                                   "holding_registers": [{"addr": 42, "name": "FACTORY I/O (Camera Position)"}],
                                   "inputs": [{"addr": 7, "name": "FACTORY I/O (Running)"}], "input_registers": []}}
    ctl = factoryio.controls(scene)
    assert ctl == {"run": {"table": "outputs", "addr": 43}, "reset": {"table": "outputs", "addr": 49},
                   "camera": {"table": "holding_registers", "addr": 42}, "running": {"table": "inputs", "addr": 7}}
    assert factoryio.controls(None) == {}
    store = ModbusDataStore()
    srv = ModbusServer("127.0.0.1", 0, store)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    host, port = srv.server_address
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    monkeypatch.setattr(FactoryIOLink, "extra", {"coils": {}, "registers": {}})
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    try:
        assert api.open_project(str(ROOT / "examples" / "factoryIO5.gxw"))["ok"]
        assert not api.fio_control("run", True)["ok"]                         # 아직 조사 전
        monkeypatch.setattr(factoryio, "survey", lambda s, scene_path=None, folder=None: {"scene": scene, "server": {"host": host, "port": port}, "scene_guess": True})
        store.discrete[7] = True
        r = api.fio_controls()
        assert r["controls"] == ["camera", "reset", "run", "running"] and r["why"] == "" and r["state"]["running"] is True and r["state"]["run"] is False
        assert api.fio_control("run", True)["ok"] and store.coils[43] is True
        assert api.fio_control("camera", 2)["ok"] and store.holding[42] == 2
        assert api.fio_control("reset")["ok"] and store.coils[49] is True
        time.sleep(0.7)
        assert store.coils[49] is False                                         # 누름 단추처럼 떼어진다
        assert not api.fio_control("pause", True)["ok"] and not api.fio_control("rm -rf", 1)["ok"]   # 이어지지 않은 것·모르는 것
        # 연결된 링크가 매핑 사이에 낀 Run 코일을 끄지 않는다 (40~45를 한 번에 쓰는데 43번은 extra 값 — 프로젝트 매핑에 없는 주소)
        link = FactoryIOLink({"inputs": {}, "outputs": {"Y20": 40, "Y21": 45}, "input_registers": {}, "holding_registers": {}})
        link.client.host, link.client.port = host, port
        link.write_outputs(api._rt.plc)
        assert store.coils[43] is True and store.coils[41] is False
        api.fio_control("run", False)
        link.write_outputs(api._rt.plc)
        assert store.coils[43] is False
        link.close()
        monkeypatch.setattr(factoryio, "survey", lambda s, scene_path=None, folder=None: {"scene": {"name": "S", "tags": {}}, "server": {"host": host, "port": port}})
        assert "이어져 있지 않습니다" in api.fio_controls()["why"]
    finally:
        api.shutdown()
        srv.shutdown()


def test_control_mapped_to_a_plc_device_goes_through_the_plc(tmp_path, monkeypatch):
    """Run 코일이 PLC 장치에 매핑돼 있으면(새 프로젝트가 그렇게 만든다) 그 장치에 쓴다"""
    app = pytest.importorskip("app")
    from gxw_ladder import factoryio
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    wrote = []
    monkeypatch.setattr(factoryio, "write_control", lambda *a: wrote.append(a))
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    try:
        assert api.open_project(str(ROOT / "examples" / "factoryIO5.gxw"))["ok"]
        dev, addr = next(iter(api._rt.mapping["outputs"].items()))
        api._fio_ctl = {"server": {"host": "127.0.0.1", "port": 1}, "ctl": {"run": {"table": "outputs", "addr": addr}}}
        r = api.fio_control("run", True)
        assert r["ok"] and r["device"] == dev and api._rt.plc.read(dev) is True
        assert wrote and wrote[0][3:] == ("outputs", addr, True)                # 연결이 꺼져 있으니 Factory IO에도 직접
    finally:
        api.shutdown()


def test_scene_live_values_and_actuator_pulse(tmp_path, monkeypatch):
    """공정 설계 창: 지금 값 읽기, 액추에이터 잠깐 켜기(직접 쓰기 → 시간이 지나면 꺼짐, 앱이 RUN·연결 중이고 매핑된 주소면 PLC 장치를 잠깐 강제)"""
    import threading
    import time
    from gxw_ladder import factoryio
    from gxw_ladder.modbus import ModbusDataStore, ModbusServer
    from gxw_ladder.runtime import FactoryIOLink
    store = ModbusDataStore()
    srv = ModbusServer("127.0.0.1", 0, store)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    host, port = srv.server_address
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    monkeypatch.setattr(FactoryIOLink, "extra", {"coils": {}, "registers": {}})
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    try:
        monkeypatch.setattr(factoryio, "find_process", lambda: {"running": False, "pid": None, "ports": []})
        api._settings.update(fio_host="127.0.0.1", fio_port=1)
        assert "응답하지 않습니다" in api.scene_live()["error"] and not api.scene_pulse(3)["ok"]
        monkeypatch.setattr(factoryio, "find_process", lambda: {"running": True, "pid": 1, "ports": [{"host": host, "port": port}]})
        api._fio_srv_at = 0                                                    # 기억한 '없음'을 버리고 다시 찾게
        store.discrete[5], store.input[1] = True, 37
        r = api.scene_live()
        assert r["ok"] and r["server"] == {"host": host, "port": port} and r["live"]["inputs"][5] is True and r["live"]["input_registers"][1] == 37
        p = api.scene_pulse(60, 0.3)
        assert p["ok"] and p["device"] is None and store.coils[60] is True and FactoryIOLink.extra["coils"] == {60: True}
        time.sleep(0.6)
        assert store.coils[60] is False and FactoryIOLink.extra["coils"] == {}
        assert not api.scene_pulse("x")["ok"] and not api.scene_pulse(-1)["ok"]
        # 앱이 연결돼 RUN 중이고 매핑된 주소 → PLC 장치를 잠깐 강제
        assert api.open_project(str(ROOT / "examples" / "factoryIO5.gxw"))["ok"]
        dev, addr = next(iter(api._rt.mapping["outputs"].items()))
        api._rt.running = True
        api._rt.link = type("L", (), {"connected": True, "close": lambda self: None})()
        p = api.scene_pulse(addr, 0.3)
        assert p["device"] == dev and dev in api._rt.plc.forced and api._rt.plc.read(dev) is True
        time.sleep(0.6)
        assert dev not in api._rt.plc.forced and api._rt.plc.read(dev) is False
        api._rt.link = None
    finally:
        api.shutdown()
        srv.shutdown()


LAYOUT_XML = """<FactoryIO Type="MySavedScene" Version="2.5.6">
  <Camera>
    <CameraPosition Name="01 - Line" Type="OrbitCamera"><Data><CameraPosition X="2" Y="5" Z="2" /><PivotPosition X="10" Y="1" Z="23.5" /></Data></CameraPosition>
    <CameraPosition Name="02 - Far" Type="OrbitCamera"><Data><CameraPosition X="40" Y="5" Z="2" /><PivotPosition X="48" Y="1" Z="6" /></Data></CameraPosition>
    <CameraPosition Name="Current" Type="OrbitCamera"><Data><CameraPosition X="1" Y="1" Z="1" /><PivotPosition X="0" Y="0" Z="0" /></Data></CameraPosition>
  </Camera>
  <Object><Proxy PrefabName="BeltConveyor4M" Key="k1"><Position X="80" Y="3" Z="188" /><Forward X="1" Y="0" Z="0" /></Proxy>
    <BinaryOutput Name="IN Feed | Run" Key="00000000-0000-0000-0000-00000000000b" /></Object>
  <Object><Proxy PrefabName="DiffusePhotoelectricSensor" Key="k2"><Position X="96" Y="8" Z="192" /><Forward X="0" Y="0" Z="1" /></Proxy>
    <BinaryInput Name="IN Approach | Detected" Key="00000000-0000-0000-0000-00000000000a" /></Object>
  <Object><Proxy PrefabName="MetalCorner" Key="k3"><Position X="400" Y="1" Z="40" /></Proxy></Object>
  <Object><Proxy PrefabName="NoPosition" Key="k4" /></Object>
  <Drivers CurrentDriver="0" CameraIndexOutputKey="00000000-0000-0000-0000-00000000000c">
    <ModbusTCPServer>
      <PointIOOffset BitInputOffset="0" BitOutputOffset="0" NumericInputOffset="0" NumericOutputOffset="0" />
      <BitInput4 PointIOKey="00000000-0000-0000-0000-00000000000a" /><BitOutput2 PointIOKey="00000000-0000-0000-0000-00000000000b" />
      <NumericOutput1 PointIOKey="00000000-0000-0000-0000-00000000000c" />
    </ModbusTCPServer>
  </Drivers>
</FactoryIO>"""


def test_layout_gives_positions_in_metres_with_tags_and_saved_cameras(tmp_path, monkeypatch):
    from gxw_ladder import factoryio
    p = tmp_path / "L.factoryio"
    p.write_text(LAYOUT_XML, encoding="utf-8")
    L = factoryio.read_layout(p)
    conv, sens, scen = L["parts"]                                           # 위치 없는 물체는 빠진다
    assert (conv["kind"], conv["x"], conv["z"], conv["len"], conv["fx"], conv["group"]) == ("conveyor", 10.0, 23.5, 4.0, 1.0, "IN Feed")      # 1/8 m, 길이는 이름의 4M
    assert conv["tags"] == [{"name": "IN Feed | Run", "table": "outputs", "addr": 2, "device": "Y22", "role": ""}]
    assert sens["kind"] == "io" and sens["tags"][0]["device"] == "X4" and (sens["x"], sens["z"]) == (12.0, 24.0)
    assert scen["kind"] == "scenery" and scen["tags"] == []
    assert [c["name"] for c in L["cameras"]] == ["01 - Line", "02 - Far"] and L["cameras"][0]["x"] == 10.0      # 'Current'는 뺀다
    assert all("cx" in c and "cz" in c for c in L["cameras"])                                                   # 카메라가 서 있는 자리도(배치도에 보는 방향을 그린다)
    assert L["bounds"] == [10.0, 5.0, 50.0, 24.0]
    # 앱: 장면 정보에 배치가 따라오고, 카메라 전환은 카메라 태그 주소(Holding Register 1)에 번호 + 첫 번호를 쓴다
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    wrote = []
    monkeypatch.setattr(factoryio, "write_control", lambda *a: wrote.append(a[3:]))
    try:
        info = api.scene_info(str(p))
        assert info["ok"] and len(info["layout"]["parts"]) == 3 and info["cam_base"] == 0
        sc = factoryio.read_scene(p)
        monkeypatch.setattr(factoryio, "survey", lambda s, scene_path=None, folder=None: {"scene": sc, "server": {"host": "127.0.0.1", "port": 1}, "scene_guess": True})
        monkeypatch.setattr(factoryio, "read_control_state", lambda *a: {})
        assert app.DEFAULTS["fio_cam_first"] == 0 and "fio_cam_base" not in app.DEFAULTS       # 사용자 PC에서 확인: 0부터. 예전 열쇠에 남은 1은 안 쓴다
        r = api.scene_camera(1)
        assert r["ok"] and wrote[-1] == ("holding_registers", 1, 1)
        assert (r["wrote"], r["addr"], r["running"], r["can_run"]) == (1, 1, None, False)             # 무엇을 어디에 썼는지 (실행 여부는 Running 태그가 없어 모름)
        monkeypatch.setattr(factoryio, "read_control_state", lambda *a: {"running": False, "camera": 1})
        assert api.scene_camera(1)["running"] is False
        monkeypatch.setattr(factoryio, "read_control_state", lambda *a: {})
        api._settings.update(fio_cam_first=1)
        assert api.scene_camera(0)["ok"] and wrote[-1] == ("holding_registers", 1, 1)
        assert not api.scene_camera("x")["ok"]
        api._fio_ctl = {"server": {"host": "h", "port": 1}, "ctl": {}}
        assert "Camera Position" in api.scene_camera(0)["error"]                # 카메라 태그가 안 이어진 장면
    finally:
        api.shutdown()


def test_project_layout_uses_project_devices_and_ai_gets_layout_and_pointed_part(tmp_path, monkeypatch):
    """Factory IO 화면 창의 배치도: 이 프로젝트의 매핑대로 장치 이름이 붙고, AI에게는 설비 배치와 '가리킨 설비'가 간다"""
    import time
    import tutor
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    p = tmp_path / "L.factoryio"
    p.write_text(LAYOUT_XML, encoding="utf-8")
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    try:
        assert api.open_project(str(ROOT / "examples" / "factoryIO5.gxw"))["ok"]
        assert "이어진 Factory IO 장면이 없습니다" in api.project_layout()["error"] and tutor.layout_text(api) == ""
        assert api.new_project("Lay", "LD X4\nOUT Y22\nEND", str(p))["ok"]
        r = api.project_layout()
        conv, sens = r["layout"]["parts"][:2]
        assert r["ok"] and r["name"] == "L" and r["cam_tag"] is True and conv["tags"][0]["device"] == "Y22" and sens["tags"][0]["device"] == "X4"
        api._rt.mapping["outputs"] = {"Y99": 2}                                    # 매핑이 다르면 그 장치 이름으로, 없으면 빈 글
        api._rt.mapping["inputs"] = {}
        r = api.project_layout()
        assert r["layout"]["parts"][0]["tags"][0]["device"] == "Y99" and r["layout"]["parts"][1]["tags"][0]["device"] == ""
        text = tutor.layout_text(api)
        assert "설비 배치" in text and "(10.0, 23.5) IN Feed · BeltConveyor4M 길이 4m 방향(1,0): Y99=Run" in text and "주소4=Detected" in text
        asked = []

        class Fake:
            label, vision_error = "가짜", ""

            def chat_json(self, system, user, **k):
                asked.append(user)
                return {"cause": "모름", "edits": []}

        monkeypatch.setattr(api, "_llm", lambda: Fake())
        fid = api.fix_start({"problem": "컨베이어가 안 돈다", "focus": "IN Feed · BeltConveyor4M: Y99=IN Feed | Run"})["id"]
        for _ in range(750):
            if api.fix_poll(fid)["state"] != "working":
                break
            time.sleep(0.02)
        assert "가리킨 설비" in asked[0] and "IN Feed · BeltConveyor4M" in asked[0] and "설비 배치" in asked[0]
    finally:
        api.shutdown()


WIRE_XML = """\ufeff<FactoryIO Type="MySavedScene" Version="2.5.6">
  <Object><Proxy PrefabName="BeltConveyor4M" Key="k1"><Position X="80" Y="3" Z="188" /></Proxy>
    <BinaryOutput Name="IN Feed | Run" Key="00000000-0000-0000-0000-00000000000b" /></Object>
  <Drivers CurrentDriver="0" RunInputKey="11111111-0000-0000-0000-000000000001" PauseInputKey="11111111-0000-0000-0000-000000000002"
           RunOutputKey="11111111-0000-0000-0000-000000000003" PauseOutputKey="11111111-0000-0000-0000-000000000004"
           ResetOutputKey="11111111-0000-0000-0000-000000000005" CameraIndexOutputKey="11111111-0000-0000-0000-000000000006">
    <ModbusTCPServer>
      <PointIOCount BitInputCount="0" BitOutputCount="3" FloatInputCount="0" FloatOutputCount="0" IntInputCount="0" IntOutputCount="0" NumericInputCount="0" NumericOutputCount="0" />
      <PointIOOffset BitInputOffset="0" BitOutputOffset="10" NumericInputOffset="0" NumericOutputOffset="0" />
      <BitOutput0 PointIOKey="00000000-0000-0000-0000-00000000000b" />
      <BitOutput1 PointIOKey="00000000-0000-0000-0000-000000000000" />
      <BitOutput2 PointIOKey="11111111-0000-0000-0000-000000000004" />
      <Properties ScaleFactor="100" />
    </ModbusTCPServer>
  </Drivers>
</FactoryIO>"""


def test_wire_controls_adds_only_the_missing_tags_and_keeps_the_rest(tmp_path, monkeypatch):
    from gxw_ladder import factoryio
    p = tmp_path / "W.factoryio"
    p.write_bytes(WIRE_XML.encode("utf-8"))
    before = p.read_bytes()
    r = factoryio.wire_controls(p)
    got = {x["what"]: (x["table"], x["slot"], x["addr"]) for x in r["added"]}
    assert got == {"run": ("outputs", 1, 11),            # 빈 칸(1번)에 — 주소는 자리 옮김(10)을 더한 것
                   "reset": ("outputs", 3, 13),          # 빈 칸이 없으면 개수를 늘리고 새 칸
                   "camera": ("holding_registers", 0, 0), "running": ("inputs", 0, 0), "paused": ("inputs", 1, 1)}      # pause는 이미 이어져 있어 건너뜀
    after = p.read_bytes()
    assert after[:3] == b"\xef\xbb\xbf" and b"\r\n" not in after
    text = after.decode("utf-8-sig")
    assert 'BitInputCount="2" BitOutputCount="4"' in text and 'NumericOutputCount="1"' in text
    assert '<BitOutput0 PointIOKey="00000000-0000-0000-0000-00000000000b" />' in text and text.index("<BitOutput3 ") < text.index("<Properties")
    assert Path(r["backup"]).read_bytes() == before and not (tmp_path / "W.factoryio.wiretmp").exists()
    sc = factoryio.read_scene(p)
    assert sc["tags"]["outputs"][0]["name"] == "IN Feed | Run" and set(factoryio.controls(sc)) == {"run", "pause", "reset", "camera", "running", "paused"}
    assert factoryio.wire_controls(p) == {"added": [], "backup": "", "path": str(p)}             # 다시 눌러도 또 고치지 않는다
    assert len(list(tmp_path.glob("W.factoryio.bak-*"))) == 1
    bad = tmp_path / "Bad.factoryio"
    bad.write_text('<FactoryIO><Drivers CurrentDriver="0" /></FactoryIO>', encoding="utf-8")
    with pytest.raises(ValueError, match="Modbus"):
        factoryio.wire_controls(bad)
    assert bad.read_text(encoding="utf-8").startswith("<FactoryIO><Drivers")                    # 못 고치면 그대로
    # 앱: 단추
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    try:
        q = tmp_path / "Q.factoryio"
        q.write_bytes(WIRE_XML.encode("utf-8"))
        assert api.scene_info(str(q))["cam_tag"] is False
        api._fio_ctl = {"server": None, "ctl": {}}
        r = api.scene_wire_controls(str(q))
        assert r["ok"] and len(r["added"]) == 5 and api._fio_ctl is None and api.scene_info(str(q))["cam_tag"] is True
        assert "Modbus" in api.scene_wire_controls(str(bad))["error"] and not api.scene_wire_controls(None)["ok"]
    finally:
        api.shutdown()


def test_control_tags_come_from_the_scene_in_use_not_a_guess(tmp_path, monkeypatch):
    """사용자 PC에서: DRIVERS에는 카메라 태그가 이어져 있는데 앱은 '이어져 있지 않다'고 했다 — 장면을 추측했고, 드라이버가 '없음'으로 저장된 그 장면은 추측에서 빠졌다"""
    from gxw_ladder import factoryio
    p = tmp_path / "L.factoryio"
    p.write_text(LAYOUT_XML, encoding="utf-8")                  # CurrentDriver="0" — 추측으로는 안 뽑힌다
    monkeypatch.setattr(factoryio, "find_process", lambda: {"running": True, "pid": 1, "ports": []})
    monkeypatch.setattr(factoryio, "read_live", lambda *a, **k: {"inputs": [False] * 16, "outputs": [False] * 16, "input_registers": [0] * 8, "holding_registers": [0] * 8})
    sv = factoryio.survey({}, str(p), folder=tmp_path / "empty")                # 장면 폴더에 없어도 지정한 파일을 읽는다
    assert sv["scene"]["name"] == "L" and sv["scene_guess"] is False and "camera" in factoryio.controls(sv["scene"])
    assert factoryio.survey({}, None, folder=tmp_path / "empty")["scene"] is None
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    wrote = []
    monkeypatch.setattr(factoryio, "write_control", lambda *a: wrote.append(a[3:]))
    monkeypatch.setattr(factoryio, "read_control_state", lambda *a: {})
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    try:
        api._fio_ctl = {"server": {"host": "h", "port": 1}, "ctl": {}, "scene": "다른 장면"}     # 앞서 추측한(틀린) 장면이 남아 있어도
        r = api.scene_camera(1, str(p))
        assert r["ok"] and wrote[-1] == ("holding_registers", 1, 1) and api._fio_ctl["scene"] == str(p)
        api._fio_ctl = None
        assert api.scene_info(str(p))["ok"] and api._ctl_scene == str(p)
        monkeypatch.setattr(factoryio, "scene_dir", lambda: tmp_path / "empty", raising=False)
        c = api.fio_controls()                                                    # 화면 창의 단추도 방금 고른 장면에서
        assert "camera" in c["controls"] and c["scene_path"] == str(p)
    finally:
        api.shutdown()


def test_area_cameras_are_added_after_the_saved_ones_and_regenerated_not_duplicated(tmp_path, monkeypatch):
    from gxw_ladder import factoryio
    p = tmp_path / "L.factoryio"
    p.write_bytes(b"\xef\xbb\xbf" + LAYOUT_XML.encode("utf-8"))
    before = p.read_bytes()
    lay0 = factoryio.read_layout(p)
    cl = factoryio.area_clusters(lay0)
    assert len(cl) == 1 and cl[0]["n"] == 2 and cl[0]["name"] == "GXW 01 - IN Feed" and round(cl[0]["x"], 1) == 11.0        # 컨베이어(10, 23.5)와 센서(12, 24)가 한 구역
    r = factoryio.add_area_cameras(p)
    assert r["added"] == 1 and Path(r["backup"]).read_bytes() == before
    text = p.read_bytes().decode("utf-8-sig")
    assert p.read_bytes()[:3] == b"\xef\xbb\xbf"
    cams = factoryio.read_layout(p)["cameras"]
    assert [c["name"] for c in cams] == ["01 - Line", "02 - Far", "GXW 01 - IN Feed"]                # 기존 번호(0, 1)는 그대로, 새 것은 그 뒤
    assert text.index('Name="GXW 01') < text.index('Name="Current"') and '<PivotPosition X="11" Y="1" Z="23.75" />' in text
    assert '<CameraPosition X="9" Y="9" Z="17.75" />' in text                                              # 보는 점에서 (-2, +8, -6)
    assert factoryio.add_area_cameras(p)["added"] == 1 and len(factoryio.read_layout(p)["cameras"]) == 3   # 다시 해도 겹치지 않는다
    assert factoryio.read_scene(p)["tags"]["outputs"][0]["name"] == "IN Feed | Run"
    bad = tmp_path / "NoCam.factoryio"
    bad.write_text('<FactoryIO><Object><Proxy PrefabName="X"><Position X="1" Y="1" Z="1" /></Proxy></Object></FactoryIO>', encoding="utf-8")
    with pytest.raises(ValueError, match="카메라 칸"):
        factoryio.add_area_cameras(bad)
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    try:
        r = api.scene_add_cameras(str(p))
        assert r["ok"] and r["cameras"] == ["GXW 01 - IN Feed"] and len(api.scene_info(str(p))["layout"]["cameras"]) == 3
        assert "카메라 칸" in api.scene_add_cameras(str(bad))["error"] and not api.scene_add_cameras(None)["ok"]
    finally:
        api.shutdown()


def test_stream_serves_mjpeg_frames_only_with_the_token_and_stops_grabbing_when_nobody_watches():
    import socket
    import time
    import urllib.error
    import urllib.request
    import fiostream
    asked = []

    def grab(w):
        asked.append(w)
        if len(asked) == 2:
            raise fioview.ViewError("창이 없다")                               # 한 번 실패해도 영상은 이어진다
        return {"data": b"\xff\xd8JPEG%d\xff\xd9" % len(asked), "mime": "image/jpeg"}

    st = fiostream.Stream(grab=grab)
    try:
        assert st.url(800).startswith(f"http://127.0.0.1:{st.port}/v/{st.token}") and st.url(800).endswith("?w=800")
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(f"http://127.0.0.1:{st.port}/v/wrong", timeout=3)
        fiostream.FPS, keep = 200, fiostream.FPS
        try:
            sk = socket.create_connection(("127.0.0.1", st.port), timeout=5)
            sk.sendall(f"GET /v/{st.token}?w=5000 HTTP/1.0\r\n\r\n".encode())
            got = b""
            while got.count(b"--gxwframe") < 3:
                got += sk.recv(65536)
            sk.close()
        finally:
            fiostream.FPS = keep
        assert b"multipart/x-mixed-replace; boundary=gxwframe" in got and b"Content-Type: image/jpeg" in got and b"\xff\xd8JPEG1\xff\xd9" in got
        assert asked[0] == 1920                                                  # 폭은 240~1920으로 자른다
        time.sleep(0.4)
        n = len(asked)
        time.sleep(0.3)
        assert len(asked) == n and st.clients == 0                               # 보는 화면이 없으면 찍지 않는다
    finally:
        st.stop()


def test_stream_api_is_off_where_it_cannot_capture(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    try:
        monkeypatch.setattr(fioview, "WINDOWS", False)
        assert api.fio_stream(800) == {"ok": False} and "Windows" in api.fio_view_info()["error"]       # 화면은 한 장씩 받는 길로
        monkeypatch.setattr(fioview, "WINDOWS", True)
        monkeypatch.setattr(fioview, "streaming_ok", lambda: True)
        monkeypatch.setattr(api, "_fio_pid", lambda: None)
        fioview._WIN["win"] = None
        monkeypatch.setattr(fioview, "find_window", lambda pid=None: None)
        assert "찾지 못했습니다" in api.fio_view_info()["error"]
        fioview._WIN["win"] = None
        monkeypatch.setattr(fioview, "find_window", lambda pid=None: {"hwnd": 1, "title": "Factory I/O", "w": 1600, "h": 900, "min": False})
        assert api.fio_view_info() == {"ok": True, "fps": 0, "cw": 1600, "ch": 900, "title": "Factory I/O"}
        r = api.fio_stream(5000)
        assert r["ok"] and r["url"].endswith("?w=1920") and api.fio_stream(640)["url"].split("?")[0] == r["url"].split("?")[0]   # 서버는 하나
    finally:
        fioview._WIN["win"] = None
        api.shutdown()


def test_fast_grab_reads_the_window_unscaled_and_remembers_it(monkeypatch):
    pytest.importorskip("PIL")
    import io
    from PIL import Image
    u, g = _fake_windows(monkeypatch)
    fioview._WIN["win"] = None
    try:
        r = fioview.grab_fast(400, 4242)
        im = Image.open(io.BytesIO(r["data"]))
        assert r["mime"] == "image/jpeg" and (r["w"], r["h"], r["cw"], r["ch"]) == (400, 300, 800, 600) and im.size == (400, 300)
        assert abs(im.getpixel((200, 150))[0] - 0x80) < 4 and g.StretchBlt.calls == 0        # 줄이기는 Pillow가(GDI로 안 줄임)
        fioview.grab_fast(400, 4242)
        assert u.EnumWindows.calls == 1 and g.DeleteDC.calls == 4                              # 창 찾기는 한 번, 잡은 것은 장마다 놓는다
        fioview._WIN["win"] = None
        _fake_windows(monkeypatch, iconic=True)
        with pytest.raises(fioview.ViewError, match="최소화"):
            fioview.grab_fast(400, 4242)
        assert fioview._WIN["win"] is None                                                     # 복원했는지 다음에 다시 본다
    finally:
        fioview._WIN["win"] = None


def test_area_cameras_pick_the_side_not_hidden_by_tall_equipment_and_can_save_every_direction(tmp_path):
    from gxw_ladder import factoryio
    assert [factoryio.view_offset(k) for k in range(4)] == [(-2.0, 8.0, -6.0), (6.0, 8.0, -2.0), (2.0, 8.0, 6.0), (-6.0, 8.0, 2.0)]
    assert factoryio.view_offset(1, 0.5) == (3.0, 4.0, -1.0)
    part = lambda prefab, x, z: {"prefab": prefab, "x": x, "z": z, "kind": "scenery"}  # noqa: E731
    lay = {"parts": [part("BeltConveyor4M", 10, 10), part("Rack", 9.2, 7.6)]}          # 원래 방향(카메라가 z 작은 쪽)의 시선 위에 랙
    assert factoryio.view_blocked(lay, 10, 10, factoryio.view_offset(0)) > 0 and factoryio.view_blocked(lay, 10, 10, factoryio.view_offset(1)) == 0
    assert factoryio.best_view(lay, 10, 10) == 1                                        # 다음 방향으로
    assert factoryio.best_view({"parts": [part("BeltConveyor4M", 10, 10), part("BeltConveyor4M", 9.2, 7.6)]}, 10, 10) == 0      # 낮은 설비는 안 가린다
    assert factoryio.best_view({"parts": [part("Rack", 10.2, 10.1)]}, 10, 10) == 0      # 보는 점에 있는 것(그 설비 자신)은 세지 않는다
    p = tmp_path / "L.factoryio"
    p.write_bytes(b"\xef\xbb\xbf" + LAYOUT_XML.encode("utf-8"))
    r = factoryio.add_area_cameras(p, views=True)
    assert (r["added"], r["areas"]) == (5, 1)
    area = r["cameras"][0].split(" - ", 1)[1]
    assert r["cameras"] == [f"GXW 01{v} - {area}" for v in ("", "b", "c", "d", "t")]
    text = p.read_bytes().decode("utf-8-sig")
    assert '<CameraPosition X="17" Y="9" Z="21.75" />' in text and '<CameraPosition X="11" Y="14" Z="22.75" />' in text       # 90° 돈 것, 위에서
    assert [c["name"] for c in factoryio.read_layout(p)["cameras"]][:2] == ["01 - Line", "02 - Far"]
    r = factoryio.add_area_cameras(p, radius=5, dist=0.5)                               # 다시 만들면 방향 카메라도 지우고 새로
    assert r["added"] == 1 and len(factoryio.read_layout(p)["cameras"]) == 3
    assert '<CameraPosition X="10" Y="5" Z="20.75" />' in p.read_bytes().decode("utf-8-sig")                                # 거리 절반


def test_cameras_added_by_hand_survive_area_regeneration_and_can_be_removed(tmp_path, monkeypatch):
    from gxw_ladder import factoryio
    p = tmp_path / "L.factoryio"
    p.write_bytes(b"\xef\xbb\xbf" + LAYOUT_XML.encode("utf-8"))
    before = p.read_bytes()
    r = factoryio.add_camera(p, 30.126, 12, '입구 "A" <1>', views=True)
    assert r["cameras"] == [f"MY 01{v} - 입구 'A' (1)" for v in ("", "b", "c", "d", "t")] and Path(r["backup"]).read_bytes() == before
    text = p.read_bytes().decode("utf-8-sig")
    assert '<PivotPosition X="30.13" Y="1" Z="12" />' in text and '<CameraPosition X="28.13" Y="9" Z="6" />' in text and p.read_bytes()[:3] == b"\xef\xbb\xbf"
    assert factoryio.add_camera(p, 5, 5)["cameras"] == ["MY 02 - camera"]
    names = lambda: [c["name"] for c in factoryio.read_layout(p)["cameras"]]  # noqa: E731
    assert names()[:2] == ["01 - Line", "02 - Far"] and names()[-1] == "MY 02 - camera" and len(names()) == 8
    factoryio.add_area_cameras(p)                                               # 구역 카메라를 다시 만들어도 내 카메라는 남는다
    assert [n for n in names() if n.startswith("MY ")] == r["cameras"] + ["MY 02 - camera"] and names()[-1].startswith("GXW 01")
    g = factoryio.remove_camera(p, "MY 01c - 입구 'A' (1)")                      # 방향 카메라 하나를 골라도 그 번호를 통째로
    assert g["removed"] == r["cameras"] and [n for n in names() if n.startswith("MY ")] == ["MY 02 - camera"]
    assert factoryio.add_camera(p, 1, 1, "x")["cameras"] == ["MY 03 - x"]       # 번호는 다시 쓰지 않는다(남은 것 다음)
    with pytest.raises(ValueError, match="MY"):
        factoryio.remove_camera(p, "01 - Line")                                 # 원래 있던 카메라는 못 지운다
    with pytest.raises(ValueError, match="찾지 못했습니다"):
        factoryio.remove_camera(p, "MY 09 - 없음")
    assert factoryio.read_scene(p)["tags"]["outputs"][0]["name"] == "IN Feed | Run"
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    try:
        r = api.scene_camera_edit(str(p), {"op": "add", "x": 3, "z": 4, "label": "here"})
        assert r["ok"] and r["cameras"] == ["MY 04 - here"]
        assert api.scene_camera_edit(str(p), {"op": "remove", "name": "MY 04 - here"})["removed"] == ["MY 04 - here"]
        assert not api.scene_camera_edit(str(p), {"op": "add"})["ok"] and not api.scene_camera_edit(None, {"op": "add", "x": 1, "z": 1})["ok"]
    finally:
        api.shutdown()


def test_dragging_a_camera_moves_only_where_it_stands(tmp_path, monkeypatch):
    from gxw_ladder import factoryio
    p = tmp_path / "L.factoryio"
    p.write_bytes(b"\xef\xbb\xbf" + LAYOUT_XML.encode("utf-8"))
    before = p.read_bytes()
    c0 = factoryio.read_layout(p)["cameras"]
    r = factoryio.move_camera(p, "02 - Far", 3.456, -7)
    assert (r["cx"], r["cz"]) == (3.46, -7.0) and Path(r["backup"]).read_bytes() == before
    c1 = factoryio.read_layout(p)["cameras"]
    assert c1[0] == c0[0] and (c1[1]["cx"], c1[1]["cz"], c1[1]["x"], c1[1]["z"]) == (3.46, -7.0, c0[1]["x"], c0[1]["z"])      # 다른 카메라·보는 점은 그대로
    diff = [(a, b) for a, b in zip(before.decode("utf-8-sig").splitlines(), p.read_bytes().decode("utf-8-sig").splitlines()) if a != b]
    assert len(diff) == 1 and 'X="3.46"' in diff[0][1] and 'Z="-7"' in diff[0][1] and diff[0][0].split('Y="')[1].split('"')[0] == diff[0][1].split('Y="')[1].split('"')[0]   # 그 한 줄, 높이는 그대로
    for bad in ("없는 카메라", "Current", ""):
        with pytest.raises(ValueError):
            factoryio.move_camera(p, bad, 1, 1)
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    try:
        r = api.scene_camera_edit(str(p), {"op": "move", "name": "01 - Line", "cx": 1, "cz": 2})
        assert r["ok"] and (r["cx"], r["cz"]) == (1.0, 2.0) and not api.scene_camera_edit(str(p), {"op": "move", "name": "x", "cx": 1, "cz": 2})["ok"]
    finally:
        api.shutdown()


def test_eight_directions_are_saved_45_degrees_apart_for_live_switching(tmp_path):
    import math
    from gxw_ladder import factoryio
    assert factoryio.view_offset(1, 1.0, 4) == (6.0, 8.0, -2.0) and factoryio._n_views(True) == 4 and factoryio._n_views(8) == 8 and factoryio._n_views(0) == 0
    offs = [factoryio.view_offset(k, 1.0, 8) for k in range(8)]
    assert all(abs(math.hypot(o[0], o[2]) - math.hypot(2, 6)) < 1e-3 and o[1] == 8.0 for o in offs)       # 같은 거리·높이로 한 바퀴
    ang = sorted(math.degrees(math.atan2(o[2], o[0])) % 360 for o in offs)
    assert all(abs((b - a) - 45) < 0.01 for a, b in zip(ang, ang[1:]))
    p = tmp_path / "L.factoryio"
    p.write_bytes(b"\xef\xbb\xbf" + LAYOUT_XML.encode("utf-8"))
    r = factoryio.add_area_cameras(p, views=8)
    area = r["cameras"][0].split(" - ", 1)[1]
    assert r["cameras"] == [f"GXW 01{v} - {area}" for v in ("", "b", "c", "d", "e", "f", "g", "h", "t")] and r["added"] == 9
    cams = [c for c in factoryio.read_layout(p)["cameras"] if c["name"].startswith("GXW ")]
    assert len({(c["cx"], c["cz"]) for c in cams}) == 9 and len({(c["x"], c["z"]) for c in cams}) == 1    # 보는 점은 하나, 서 있는 자리는 아홉
    assert factoryio.add_camera(p, 1, 1, "x", views=8)["added"] == 9


def test_top_cameras_and_segment_cameras_frame_the_stretch_an_item_is_in(tmp_path):
    """위 카메라: 설비마다 하나 + 아이템이 지나는 구간(지난 센서 → 다음 센서)마다 하나 — 구간이 길면 더 높이. 다시 만들어도 겹치지 않고, 원래 카메라는 그대로"""
    from gxw_ladder import factoryio
    p = tmp_path / "L.factoryio"
    p.write_bytes(b"\xef\xbb\xbf" + LAYOUT_XML.encode("utf-8"))
    old = [c["name"] for c in factoryio.read_layout(p)["cameras"]]
    segs = [{"name": "S0-00 - A→B", "x": 11.0, "z": 23.75, "span": 2.0}, {"name": "S0-01 - B→C", "x": 30.0, "z": 23.0, "span": 20.0}]
    r = factoryio.add_top_cameras(p, segments=segs)
    cams = factoryio.read_layout(p)["cameras"]
    assert [c["name"] for c in cams[:len(old)]] == old and r["added"] == len(cams) - len(old)
    short = next(c for c in cams if c["name"].startswith("TOP S0-00 "))
    long_ = next(c for c in cams if c["name"].startswith("TOP S0-01 "))
    assert (short["x"], short["z"]) == (11.0, 23.75) and round(short["cy"] - short["py"], 1) == factoryio.TOP_VIEW[1]      # 짧은 구간: 기본 높이, 구간 가운데를 본다
    assert long_["cy"] - long_["py"] > 2 * factoryio.TOP_VIEW[1] and abs(long_["cx"] - 30.0) < 0.01                       # 긴 구간: 그만큼 높이 올라가 양 끝이 다 들어온다
    assert any(c["name"].startswith("TOP 001") for c in cams)                                                            # 설비 위 카메라도 같이
    again = factoryio.add_top_cameras(p, segments=segs)
    assert again["added"] == r["added"] and len(factoryio.read_layout(p)["cameras"]) == len(cams)


def test_loading_a_scene_makes_top_cameras_first_without_asking(tmp_path, monkeypatch):
    """설정 scene_edit = auto: 장면을 골라 열면(scene_info의 cams) 위 카메라가 없을 때 묻지 않고 먼저 만든다 — 목록에서 보기만 한 장면은 건드리지 않고, 두 번 만들지 않는다.
    (기본 ask에서는 고치지 않고 scene_ask를 돌려준다 — tests/test_sceneguard.py)"""
    import app
    from gxw_ladder import factoryio
    monkeypatch.setattr(app, "DATA", tmp_path / "data")
    p = tmp_path / "L.factoryio"
    p.write_bytes(b"\xef\xbb\xbf" + LAYOUT_XML.encode("utf-8"))
    api = app.Api()
    api._settings.data["scene_edit"] = "auto"
    n0 = len(factoryio.read_layout(p)["cameras"])
    r = api.scene_info(str(p))
    assert r["ok"] and r["top_made"] == 0 and len(factoryio.read_layout(p)["cameras"]) == n0 and not list(tmp_path.glob("*.bak-*"))
    r = api.scene_info(str(p), True)
    tops = [c for c in r["layout"]["cameras"] if c["name"].startswith(factoryio.TOP_PREFIX)]
    assert r["ok"] and r["top_made"] == len(tops) > 0 and list(tmp_path.glob("*.bak-*"))
    assert api.scene_info(str(p), True)["top_made"] == 0 and len(factoryio.read_layout(p)["cameras"]) == n0 + len(tops)
