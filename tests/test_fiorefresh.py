"""Factory IO 새로 고침 — 가짜 Windows(Ops)·가짜 Modbus 서버로 차례를 돌려 본다"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fiorefresh  # noqa: E402
from gxw_ladder import factoryio  # noqa: E402

SCENE = """<FactoryIO Type="MySavedScene">
  <Object><Proxy PrefabName="BeltConveyor4M" Key="k1"><Position X="80" Y="0" Z="188" /><Forward X="1" Y="0" Z="0" />
    <Tags><Tag Name="IN Feed | Run" Key="11111111-1111-1111-1111-111111111111" /></Tags></Proxy></Object>
  <Drivers CurrentDriver="0" RunOutputKey="22222222-2222-2222-2222-222222222222" RunningInputKey="33333333-3333-3333-3333-333333333333">
    <ModbusTCPServer>
      <PointIOCount BitInputCount="1" BitOutputCount="2" NumericInputCount="0" NumericOutputCount="0" />
      <PointIOOffset BitInputOffset="0" BitOutputOffset="0" NumericInputOffset="0" NumericOutputOffset="0" />
      <BitInput0 PointIOKey="33333333-3333-3333-3333-333333333333" />
      <BitOutput0 PointIOKey="11111111-1111-1111-1111-111111111111" />
      <BitOutput1 PointIOKey="22222222-2222-2222-2222-222222222222" />
      <Properties ScaleFactor="100" />
    </ModbusTCPServer>
  </Drivers>
</FactoryIO>
"""


class FakeOps(fiorefresh.Ops):
    def __init__(self, running=True, window_after=1, exe="C:/FIO/Factory IO.exe"):
        self.running, self.window_after, self.exe = running, window_after, exe
        self.log, self.polls = [], 0
        import tempfile
        self.cfg = Path(tempfile.mkdtemp()) / "Factory IO" / "auto.cfg"

    def find_process(self):
        return {"running": self.running, "pid": 77 if self.running else None, "ports": []}

    def exe_path(self, pid):
        return self.exe

    def kill(self, pid):
        self.log.append(("kill", pid))
        self.running = False

    def auto_cfg(self):
        return self.cfg

    def launch(self, scene, exe=""):
        self.log.append(("launch", Path(scene).name, exe))
        if exe == "missing":
            raise OSError("없음")
        self.running = True
        return "켰습니다"

    def window(self, pid):
        self.polls += 1
        return self.polls >= self.window_after

    def sleep(self, sec):
        pass


class FakeApi:
    """새로 고침이 쓰는 Api의 부분만"""
    def __init__(self, tmp, rt=True, ctl=("run", "running")):
        import types
        self._settings = types.SimpleNamespace(data={"fio_exe": ""}, get=lambda: self._settings.data, update=lambda **k: self._settings.data.update(k))
        self._rt = types.SimpleNamespace(mapping={}, running=True) if rt else None
        self._ctl_scene, self.calls, self.ctl, self.running = "", [], list(ctl), False
        self._fio_pid_at, self._fio_srv, self._fio_srv_at = 1.0, {"old": 1}, 1.0
        self._fio_ctl, self.deaf, self.overwritten = {"old": 1}, False, False

    def fio_connect(self, cfg):
        self.calls.append(("connect", cfg["fio_port"]))
        return {"ok": True}

    def fio_disconnect(self):
        self.calls.append(("disconnect",))
        return {"ok": True}

    def _ctl_use(self, path):
        addr = {"run": 1, "running": 0}
        self._fio_ctl = {"server": {"host": "h", "port": 1}, "scene": str(path),
                         "ctl": {k: {"table": "outputs" if k == "run" else "inputs", "addr": addr[k]} for k in self.ctl}}

    def fio_control(self, action, value=None):
        self.calls.append((action, value))
        self.running = True
        return {"ok": True}

    def fio_ctl_state(self):
        return {"ok": True, "state": {"running": self.running and not self.deaf, "run": self.running and not self.overwritten}}


def _scene(tmp_path):
    p = tmp_path / "S.factoryio"
    p.write_bytes(b"\xef\xbb\xbf" + SCENE.encode("utf-8"))
    return p


def _run(r):
    r.run()                                                  # 스레드 없이 그 자리에서
    return {s["key"]: s["state"] for s in r.steps}


def test_driver_is_set_to_modbus_server_only_once_with_a_backup(tmp_path):
    p = _scene(tmp_path)
    before = p.read_bytes()
    assert not factoryio.read_scene(p)["modbus_server"]
    d = fiorefresh.set_modbus_server_driver(p)
    assert d["changed"] and Path(d["backup"]).read_bytes() == before and p.read_bytes()[:3] == b"\xef\xbb\xbf"
    assert factoryio.read_scene(p)["modbus_server"] and p.read_bytes().count(b"\n") == before.count(b"\n")
    assert p.read_bytes().replace(b'CurrentDriver="32"', b'CurrentDriver="0"') == before          # 그 값만 달라진다
    assert fiorefresh.set_modbus_server_driver(p) == {"changed": False, "backup": ""}


def test_refresh_closes_reopens_connects_runs_and_checks(tmp_path, monkeypatch):
    p = _scene(tmp_path)
    ops, api = FakeOps(), FakeApi(tmp_path)
    monkeypatch.setattr(factoryio, "find_server", lambda s=None: ({}, {"host": "127.0.0.1", "port": 504}, {"inputs": [True]}))
    r = fiorefresh.Refresh(api, {"path": str(p)}, ops)
    st = _run(r)
    assert st == {k: "ok" for k, _t in fiorefresh.STEPS} and r.state == "done" and r.summary == "새로 고침 완료"
    assert ops.log == [("kill", 77), ("launch", "S.factoryio", "C:/FIO/Factory IO.exe")]
    assert api.calls == [("connect", 504), ("run", True)] and api._ctl_scene == str(p)
    assert api._settings.data["fio_exe"] == "C:/FIO/Factory IO.exe" and api._fio_srv is None      # 실행 파일을 기억, 예전에 기억한 서버는 버림
    assert factoryio.read_scene(p)["modbus_server"]                                               # 드라이버도 맞춰 둠
    note = r.view()["steps"][0]["note"]
    assert "S.factoryio" in note and "auto.cfg" in note and ops.cfg.read_text(encoding="utf-8") == fiorefresh.AUTO_LINE + "\nscene.time_scale = 4\naudio.enabled = False\n"   # 자동 연결 + 열 때의 배속
    assert "Run(Coil 1) = 1, Running(Input 0) = 1" in r.view()["steps"][5]["note"] and api._fio_ctl["scene"] == str(p)   # 주소는 이 장면 파일에서


def test_auto_cfg_keeps_the_users_own_lines(tmp_path):
    f = tmp_path / "Factory IO" / "auto.cfg"
    assert fiorefresh.set_auto_connect(f) == {"changed": True, "backup": ""} and f.read_text(encoding="utf-8") == fiorefresh.AUTO_LINE + "\n"
    assert fiorefresh.set_auto_connect(f) == {"changed": False, "backup": ""}
    f.write_text("video.quality = 'Low'\ndrivers.modbustcp_server.auto_connect = False\ndrivers.modbustcp_server.port = 504\n", encoding="utf-8")
    d = fiorefresh.set_auto_connect(f)
    assert d["changed"] and Path(d["backup"]).read_text(encoding="utf-8").count("False") == 1
    assert f.read_text(encoding="utf-8") == "video.quality = 'Low'\ndrivers.modbustcp_server.port = 504\n" + fiorefresh.AUTO_LINE + "\n"
    assert not fiorefresh.set_auto_connect(f)["changed"]


def test_launch_uses_the_documented_load_and_run_arguments(tmp_path, monkeypatch):
    exe = tmp_path / "Factory IO.exe"
    exe.write_bytes(b"")
    got = []
    monkeypatch.setattr(fiorefresh.subprocess, "Popen", lambda cmd, cwd=None: got.append((cmd, cwd)))
    how = fiorefresh.Ops().launch(r"C:\My Scenes\A B.factoryio", str(exe))
    assert got == [([str(exe), r"load:C:\My Scenes\A B.factoryio", "run"], str(tmp_path))] and "load:" in how
    monkeypatch.setattr(fiorefresh.Ops, "find_exe", lambda self: "")
    with pytest.raises(OSError, match="실행 파일"):
        fiorefresh.Ops().launch("x.factoryio", "")


def test_a_project_made_for_another_scene_is_not_connected_and_wrong_scene_is_named(tmp_path, monkeypatch):
    p = _scene(tmp_path)
    monkeypatch.setattr(factoryio, "find_server", lambda s=None: ({}, {"host": "127.0.0.1", "port": 504}, {"inputs": [True]}))
    api = FakeApi(tmp_path)
    api._rt.mapping["scene"] = str(tmp_path / "Other.factoryio")
    api.deaf = True                                                                              # Run을 켜도 Running이 안 켜진다(열린 장면이 다르다)
    r = fiorefresh.Refresh(api, {"path": str(p), "reopen": False, "wait_run": 0}, FakeOps())
    st = _run(r)
    assert st["link"] == "skip" and ("disconnect",) in api.calls and not any(c[0] == "connect" for c in api.calls)
    assert "Other" in r.view()["steps"][4]["note"]
    assert st["run"] == "fail" and "다른 것 같습니다" in r.view()["steps"][5]["note"] and "Running(Input 0) = 0" in r.view()["steps"][5]["note"]
    api = FakeApi(tmp_path)
    api._rt.mapping["scene"] = str(p)                                                            # 같은 장면의 프로젝트는 연결한다
    api.overwritten = api.deaf = True
    r = fiorefresh.Refresh(api, {"path": str(p), "reopen": False, "wait_run": 0}, FakeOps())
    st = _run(r)
    assert st["link"] == "ok" and st["run"] == "fail" and "되돌아갑니다" in r.view()["steps"][5]["note"]


def test_refresh_asks_for_connect_when_the_server_does_not_come_up_and_continues_after(tmp_path, monkeypatch):
    p = _scene(tmp_path)
    ops, api = FakeOps(running=False), FakeApi(tmp_path, rt=False, ctl=())
    api._settings.data["fio_exe"] = "C:/FIO/Factory IO.exe"
    seen = []

    def find_server(s=None):
        seen.append(r.need)
        return ({}, {"host": "127.0.0.1", "port": 504} if len(seen) > 3 else None, {"inputs": []})
    monkeypatch.setattr(factoryio, "find_server", find_server)
    r = fiorefresh.Refresh(api, {"path": str(p), "ask_after": -1}, ops)
    st = _run(r)
    assert any("CONNECT" in n for n in seen) and r.need == ""                                     # 기다리는 동안 알리고, 끝나면 지운다
    assert st["close"] == "skip" and st["open"] == "ok" and st["driver"] == "ok" and "CONNECT" in r.view()["steps"][3]["note"]
    assert st["link"] == "skip" and st["run"] == "ok" and st["check"] == "ok"                     # 프로젝트 없음 · Run 태그 없음(run 인자로 켰다)
    assert r.state == "done" and ops.log == [("launch", "S.factoryio", "C:/FIO/Factory IO.exe")]


def test_refresh_reports_what_it_could_not_do(tmp_path, monkeypatch):
    p = _scene(tmp_path)
    monkeypatch.setattr(factoryio, "find_server", lambda s=None: ({}, None, None))
    r = fiorefresh.Refresh(FakeApi(tmp_path), {}, FakeOps())
    assert _run(r)["scene"] == "fail" and r.state == "failed" and "장면" in r.summary             # 어느 장면인지 모름
    ops = FakeOps(running=False, exe="")
    api = FakeApi(tmp_path)
    api._settings.data["fio_exe"] = "missing"
    r = fiorefresh.Refresh(api, {"path": str(p)}, ops)
    assert _run(r)["open"] == "fail" and "직접 켜서" in r.summary
    r = fiorefresh.Refresh(FakeApi(tmp_path), {"path": str(p), "wait_driver": 0}, FakeOps())
    st = _run(r)
    assert st["open"] == "ok" and st["driver"] == "fail" and st["link"] == "skip" and "CONNECT" in r.summary
    r = fiorefresh.Refresh(FakeApi(tmp_path), {"path": str(p), "reopen": False}, FakeOps(running=False))
    assert _run(r)["open"] == "fail"                                                              # 연결만 다시인데 Factory IO가 꺼져 있다
    ops = FakeOps()
    monkeypatch.setattr(factoryio, "find_server", lambda s=None: ({}, {"host": "h", "port": 1}, {}))
    r = fiorefresh.Refresh(FakeApi(tmp_path), {"path": str(p), "reopen": False}, ops)
    st = _run(r)
    assert st["close"] == "skip" and st["check"] == "ok" and ops.log == [] and r.state == "done"  # Factory IO는 건드리지 않는다


def test_api_starts_one_refresh_at_a_time(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    try:
        assert api.fio_refresh_poll() == {"ok": True, "refresh": None} and "fio_exe" in app.DEFAULTS
        r = api.fio_refresh_start({"path": ""})                                                   # 장면을 몰라 곧 끝난다
        assert r["ok"] and [s["key"] for s in r["refresh"]["steps"]] == [k for k, _t in fiorefresh.STEPS]
        api._refresh.join(5)
        v = api.fio_refresh_poll()["refresh"]
        assert v["state"] == "failed" and v["steps"][0]["state"] == "fail" and all(s["state"] in ("fail", "skip") for s in v["steps"])
        assert api.fio_refresh_stop()["ok"]
    finally:
        api.shutdown()


def test_opc_project_never_says_modbus(tmp_path):
    import types
    p = _scene(tmp_path)
    before = p.read_bytes()
    api = FakeApi(tmp_path)
    api._rt.mapping = {"opc_tags": [{"name": "A", "dev": "X0"}], "scene": str(p)}
    api._opc = types.SimpleNamespace(status=lambda: {"running": True, "clients": 1, "aliases": 1})
    r = fiorefresh.Refresh(api, {"path": str(p)}, FakeOps())
    _run(r)
    assert r.state == "done" and [s["title"] for s in r.steps if s["key"] == "driver"] == ["OPC UA 연결"]
    assert "Modbus" not in str(r.view()) and p.read_bytes() == before
