"""Factory IO 새로 고침 — 장면 파일을 고칠 때마다 손으로 하던 일을 한 번에(사용자: "설정 바꾸거나 새로운 파일 열 때마다 factory io 가서 새로 다시 파일 열고,
modbus 연결하고 재생 누르고 앱 연동 확인하는 과정을 반복하는 게 너무 번거롭다 — 새로고침 버튼 하나로 자동화").

**Factory IO 설명서에서 확인한 방법**(docs.factoryio.com/manual/console · community.factoryio.com/t/26 "Load a scene at startup" · /t/25 "configuration files"):
  · 장면 열기: `Factory IO.exe "load:<장면 경로>"`, 실행 모드로 바로: 뒤에 `run`. (경로만 넘기면 안 열린다 — 사용자 PC에서 그랬다.)
  · 드라이버 자동 연결: 콘솔 명령 `drivers.modbustcp_server.auto_connect = True`("automatically start the server"). 콘솔 명령은 시작할 때 읽는 문서 폴더의 `Factory IO/auto.cfg`에 적어 둘 수 있다
    (config.cfg → 설치 폴더·ProgramData의 auto.cfg → 문서의 auto.cfg 순으로 읽는다). 드라이버 설정(자동 연결·포트)은 장면이 아니라 이 설정 파일들에 있다.
  · 어느 드라이버를 쓰는지는 장면 파일에 있다(CurrentDriver) → `set_modbus_server_driver`.

차례(`Refresh` 스레드, 화면은 view()를 0.5초마다 그린다):
  scene  어느 장면 파일인지 · 장면의 드라이버를 Modbus TCP 서버로(백업) · auto.cfg에 자동 연결 한 줄(`set_auto_connect` — 다른 줄은 그대로, 처음 고칠 때 백업)
  close  켜져 있는 Factory IO를 닫는다(저장 안 함 — 그게 "저장하지 말고 다시 열기")
  open   `Factory IO.exe "load:<장면>" run` → 창이 뜰 때까지
  driver Modbus 서버가 응답할 때까지. 자동 연결이 안 먹어 한참 안 뜨면 "DRIVERS → CONNECT를 눌러 주세요"라고 알리고 계속 기다린다(누르면 이어진다)
  link   앱(PLC)을 그 서버에 연결 — **열린 프로젝트가 다른 장면의 것이면 연결하지 않고, 붙어 있던 연결도 끊는다**(다른 장면의 매핑으로 코일을 쓰면 Run 코일까지 0으로 덮는다)
  run    FACTORY I/O (Run) 태그로 실행 — **주소는 이 장면 파일에서 읽는다**(`Api._ctl_use`). 쓴 값·읽은 값을 그대로 적는다
  check  값을 읽어 연동을 확인한다

사용자 PC에서 본 것: 경로만 넘겨 켜면 장면이 안 열린다 · 앱이 고른 파일과 Factory IO에 열린 장면이 다르면 "실행 중이 아닙니다"로 나온다(다른 파일의 주소를 읽으니까).
**load:·run·자동 연결은 설명서에서 읽은 것이고 PC에서 돌려 보기 전이다.** Windows에 손대는 일은 `Ops`에 모아 두었다(시험은 가짜 Ops).
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path

from gxw_ladder import factoryio

STEPS = [("scene", "장면 파일"), ("close", "Factory IO 닫기"), ("open", "장면 다시 열기"), ("driver", "드라이버 연결"),
         ("link", "앱 연결"), ("run", "실행 (▶)"), ("check", "연동 확인")]


class Ops:
    """Windows 쪽 일 — 시험에서는 가짜로 바꾼다"""

    def find_process(self) -> dict:
        return factoryio.find_process()

    def exe_path(self, pid: int) -> str:
        """프로세스의 실행 파일 경로(다시 켤 때 쓴다) — 못 얻으면 빈 글"""
        if os.name != "nt" or not pid:
            return ""
        try:
            import ctypes
            from ctypes import wintypes as wt
            k = ctypes.windll.kernel32
            k.OpenProcess.restype = wt.HANDLE
            h = k.OpenProcess(0x1000, False, int(pid))            # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return ""
            try:
                buf, n = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
                return buf.value if k.QueryFullProcessImageNameW(wt.HANDLE(h), 0, buf, ctypes.byref(n)) else ""
            finally:
                k.CloseHandle(wt.HANDLE(h))
        except (OSError, AttributeError):
            return ""

    def kill(self, pid: int) -> None:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(["taskkill", "/PID", str(int(pid)), "/F"], capture_output=True, timeout=15, creationflags=flags)

    def find_exe(self) -> str:
        """설치된 Factory IO 실행 파일(흔한 자리) — 없으면 빈 글"""
        for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432")):
            if base:
                f = Path(base) / "Real Games" / "Factory IO" / "Factory IO.exe"
                if f.exists():
                    return str(f)
        return ""

    def launch(self, scene: str, exe: str = "") -> str:
        """Factory IO를 그 장면으로, 실행 모드로 켠다: `Factory IO.exe "load:<경로>" run`(설명서의 명령줄) → 어떻게 켰는지. 못 켜면 OSError."""
        exe = exe if exe and Path(exe).exists() else self.find_exe()
        if not exe:
            raise OSError("Factory IO 실행 파일을 찾지 못했습니다 — Factory IO를 한 번 켜 둔 채로 새로 고침 하면 위치를 기억합니다")
        subprocess.Popen([exe, f"load:{scene}", "run"], cwd=str(Path(exe).parent))
        return "장면을 지정해 실행 모드로 켰습니다(load: · run)"

    def auto_cfg(self) -> Path:
        return factoryio.documents_dir() / "Factory IO" / "auto.cfg"

    def window(self, pid) -> bool:
        from gxw_ladder import fioview
        try:
            return bool(fioview.find_window(pid))
        except Exception:  # noqa: BLE001
            return False

    def sleep(self, sec: float) -> None:
        time.sleep(sec)


def set_modbus_server_driver(path: str | Path) -> dict:
    """장면 파일의 지금 드라이버를 Modbus TCP/IP Server(32)로 → {changed, backup}. `<Drivers CurrentDriver="…"` 그 값만 고친다(백업, 다시 읽어 확인).
    Factory IO가 드라이버를 고르고 저장하면 쓰는 값과 같다. 이렇게 하면 장면을 열었을 때 DRIVERS 화면에 그 드라이버가 골라져 있다."""
    import re
    p = Path(path)
    if factoryio.read_scene(p)["modbus_server"]:
        return {"changed": False, "backup": ""}
    raw = p.read_bytes()
    bom = raw[:3] == b"\xef\xbb\xbf"
    text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
    new, n = re.subn(r'(<Drivers\b[^>]*?\bCurrentDriver=")[^"]*(")', r"\g<1>32\g<2>", text, count=1)
    if n != 1:
        raise ValueError("장면 파일에서 드라이버 칸을 찾지 못했습니다")
    before = factoryio.read_scene(p)
    tmp = p.with_name(p.name + ".drvtmp")
    tmp.write_bytes((b"\xef\xbb\xbf" if bom else b"") + new.encode("utf-8"))
    try:
        after = factoryio.read_scene(tmp)
        strip = lambda sc: {t: [(x["addr"], x["name"]) for x in sc["tags"][t]] for t in factoryio.TABLES}  # noqa: E731
        if not after["modbus_server"] or strip(after) != strip(before):
            raise ValueError("고친 파일이 예상과 달라 저장하지 않았습니다 (원본은 그대로입니다)")
        factoryio._guard(p)
        backup = p.with_name(p.name + ".bak-" + time.strftime("%Y%m%d-%H%M%S"))
        backup.write_bytes(raw)
        factoryio._swap(tmp, p)                              # sceneguard: 세션 백업 · 기록
    finally:
        if tmp.exists():
            tmp.unlink()
    return {"changed": True, "backup": str(backup)}


AUTO_LINE = "drivers.modbustcp_server.auto_connect = True"


def set_auto_connect(cfg: str | Path) -> dict:
    """Factory IO가 시작할 때 읽는 auto.cfg에 'Modbus TCP 서버 자동 연결' 한 줄을 둔다 → {changed, backup}.
    다른 줄은 건드리지 않는다(같은 설정을 다르게 적은 줄만 바꾼다). 파일이 있었으면 처음 고칠 때 `auto.cfg.bak-gxw`로 남긴다."""
    import re
    f = Path(cfg)
    old = f.read_text(encoding="utf-8-sig", errors="replace") if f.exists() else ""
    lines = [ln for ln in old.splitlines() if not re.match(r"\s*drivers\.modbustcp_server\.auto_connect\b", ln)]
    new = "\n".join(lines + [AUTO_LINE]) + "\n"
    if AUTO_LINE in old.splitlines() and len(lines) == len(old.splitlines()) - 1:
        return {"changed": False, "backup": ""}
    backup = ""
    if f.exists():
        b = f.with_name(f.name + ".bak-gxw")
        if not b.exists():
            b.write_bytes(f.read_bytes())
        backup = str(b)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(new, encoding="utf-8")
    return {"changed": True, "backup": backup}


def set_time_scale(cfg: str | Path, scale) -> bool:
    """auto.cfg에 'scene.time_scale = N' 한 줄(Factory IO가 시작할 때 읽는 콘솔 명령 — 설명서 /manual/console). 다른 줄은 그대로. 바꿨으면 True.
    **Factory IO가 1보다 큰 값을 여기서 받아 주는지는 확인 전**(설명서의 설명은 'slow motion에 쓰는 time scale', 기본 0.1)."""
    import re
    f = Path(cfg)
    old = f.read_text(encoding="utf-8-sig", errors="replace") if f.exists() else ""
    line = f"scene.time_scale = {float(scale):g}"
    lines = [ln for ln in old.splitlines() if not re.match(r"\s*scene\.time_scale\b", ln)]
    new = "\n".join(lines + [line]) + "\n"
    if new == old:
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(new, encoding="utf-8")
    return True


def set_audio(cfg: str | Path, on: bool) -> bool:
    """auto.cfg에 'audio.enabled = True|False' 한 줄(Factory IO의 config.cfg에 있는 콘솔 변수 — 이 PC의 config.cfg에서 확인). 다른 줄은 그대로. 바꿨으면 True.
    Factory IO는 끝낼 때 config.cfg에 지금 값을 쓰지만 auto.cfg를 그 뒤에 읽으므로, 여기 적어 두면 켤 때마다 이 값이 된다
    (사용자: "audio는 끔 상태를 기본으로 … 새로고침해도 다시 안 켜지게")."""
    import re
    f = Path(cfg)
    old = f.read_text(encoding="utf-8-sig", errors="replace") if f.exists() else ""
    lines = [ln for ln in old.splitlines() if not re.match(r"\s*audio\.enabled\b", ln)]
    new = "\n".join(lines + [f"audio.enabled = {bool(on)}"]) + "\n"
    if new == old:
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(new, encoding="utf-8")
    return True


OPC_RECONNECT_MS = 3_600_000


def set_opc_reconnect(cfg: str | Path, ms: int = OPC_RECONNECT_MS) -> bool:
    """auto.cfg에 'drivers.opc_client.ua_reconnect_timeout = N' 한 줄 → 바꿨으면 True.
    Factory IO의 OPC 클라이언트에는 자동 연결 설정이 없고(config.cfg·Assembly-CSharp의 설정 열쇠로 확인), 끊기면 이 시간(기본 10초) 동안만 다시 붙으려 한다 —
    앱을 다시 켜느라 서버가 10초 넘게 내려가 있으면 10061 한 번으로 포기하고 빨간 '!'로 남았다(사용자: "opc 자동 연결 안 됐다"). 한 시간으로 늘린다.
    Factory IO가 **다음에 켤 때** 읽는다(config.cfg 다음에 auto.cfg를 읽는다)."""
    import re
    f = Path(cfg)
    old = f.read_text(encoding="utf-8-sig", errors="replace") if f.exists() else ""
    lines = [ln for ln in old.splitlines() if not re.match(r"\s*drivers\.opc_client\.ua_reconnect_timeout\b", ln)]
    new = "\n".join(lines + [f"drivers.opc_client.ua_reconnect_timeout = {int(ms)}"]) + "\n"
    if new == old:
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(new, encoding="utf-8")
    return True


def same_file(a: str, b: str) -> bool:
    return bool(a and b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


class Refresh(threading.Thread):
    def __init__(self, api, cfg: dict | None = None, ops: Ops | None = None):
        super().__init__(daemon=True)
        cfg = cfg or {}
        self.api, self.ops = api, ops or Ops()
        try:                                                  # 단추를 누른 그 창(앱) — 끝나면 여기로 돌아온다(사용자: "새로고침 누르면 앱으로 마지막에 돌아와야지 왜 factory io에 머물러 있냐")
            from gxw_ladder import fioview
            self.app_hwnd = (fioview.own_window() or fioview.foreground()) if ops is None else None
        except Exception:  # noqa: BLE001
            self.app_hwnd = None
        self.path = str(cfg.get("path") or "")
        self.reopen = cfg.get("reopen", True) is not False      # False = Factory IO는 그대로 두고 연결·실행·확인만
        self.wait_window = float(cfg.get("wait_window", 120))
        self.wait_driver = float(cfg.get("wait_driver", 300))
        self.wait_run = float(cfg.get("wait_run", 8))            # Run을 켠 뒤 Running이 켜지기를 기다리는 시간
        self.ask_after = float(cfg.get("ask_after", 15))        # 창이 뜬 뒤 이만큼 기다려도 서버가 없으면 CONNECT를 눌러 달라고 알린다
        self.stop = threading.Event()
        self.state = "running"                                   # running | done | failed | stopped
        self.steps = [{"key": k, "title": t, "state": "wait", "note": ""} for k, t in STEPS]
        self.summary = ""
        self.need = ""                                           # 사용자가 지금 해 줘야 하는 일(있으면 화면이 크게 보여 준다)
        self.t0 = time.time()

    # ---- 상태
    def _set(self, key: str, state: str, note: str = "") -> None:
        s = next(x for x in self.steps if x["key"] == key)
        s["state"], s["note"] = state, note or s["note"]

    def view(self) -> dict:
        return {"state": self.state, "steps": [dict(s) for s in self.steps], "summary": self.summary, "need": self.need,
                "path": self.path, "sec": round(time.time() - self.t0, 1)}

    def _wait(self, cond, limit: float, every: float = 0.5):
        """cond()가 참을 줄 때까지(그 값을 돌려준다) — 시간이 다 되거나 멈추면 None"""
        end = time.time() + limit
        while not self.stop.is_set():
            v = cond()
            if v:
                return v
            if time.time() >= end:
                return None
            self.ops.sleep(every)
        return None

    class _Fail(Exception):
        pass

    def run(self) -> None:
        try:
            self._main()
            if self.stop.is_set():
                self.state = "stopped"
                self.summary = self.summary or "멈췄습니다"
            elif self.state == "running":
                self.state = "done"
        except Refresh._Fail as e:
            self.state, self.summary = "failed", str(e)
        except Exception as e:  # noqa: BLE001
            self.state, self.summary = "failed", f"새로 고침 중 오류 ({type(e).__name__}: {e})"
        finally:
            self.need = ""
            for s in self.steps:
                if s["state"] in ("wait", "run"):
                    s["state"] = "skip"
            try:                                              # Factory IO가 새 창으로 다시 열렸다 → 앱 화면 자리에 다시 붙이라고 알린다(예전엔 [진짜 화면]을 껐다 켜야 붙었다)
                if hasattr(self.api, "_fio_pid_at"):
                    self.api._fio_pid_at = 0                  # 기억해 둔 예전 프로세스 번호를 버린다
                emb = getattr(self.api, "_embed", None)
                if emb is not None and hasattr(emb, "reattach"):
                    emb.reattach()
            except Exception:  # noqa: BLE001
                pass
            if self.app_hwnd:                                 # 끝나면 늘 앱으로(실패해도 — 무엇을 할지는 앱의 진행 카드에 적혀 있다), 10초 동안 Factory IO가 도로 나오면 다시
                try:
                    from gxw_ladder import fioview
                    fioview.hold_focus(self.app_hwnd)
                except Exception:  # noqa: BLE001
                    pass

    def _opc_rest(self, path: str) -> None:
        """OPC UA로 붙는 프로젝트의 뒤쪽 차례: 앱의 OPC UA 서버를 켜고 → Factory IO(OPC Client DA/UA)가 붙기를 기다린다. Modbus 연결·Run 코일은 쓰지 않는다."""
        api = self.api
        self._set("driver", "run", "앱의 OPC UA 서버를 켜는 중…")
        st = api._opc.status() if getattr(api, "_opc", None) else None
        if not st or not st.get("running"):
            r = api.opc_start()
            if not r.get("ok"):
                self._set("driver", "fail", r.get("error") or "OPC UA 서버를 켜지 못했습니다")
                raise Refresh._Fail("앱의 OPC UA 서버를 켜지 못했습니다 — " + str(r.get("error") or ""))
        port = api._settings.get().get("opc_port", 4840)
        url = f"opc.tcp://localhost:{port}"
        t0 = time.time()

        def joined():
            n = (api._opc.status() if api._opc else {}).get("clients")
            if n is None:                                          # 붙은 수를 알 수 없으면 기다리지 않는다
                return "unknown"
            if not n and time.time() - t0 > self.ask_after and not self.need:
                self.need = (f"Factory IO가 아직 앱의 OPC UA 서버에 붙지 않았습니다. Factory IO에서 FILE → DRIVERS → OPC Client DA/UA → "
                             f"서버 주소가 {url} 인지 보고 CONNECT 를 눌러 주세요. 누르면 나머지는 자동으로 이어집니다.")
                self._set("driver", "run", "Factory IO의 CONNECT를 기다리는 중")
            return n
        got = self._wait(joined, self.wait_driver, 1.0)
        asked, self.need = bool(self.need), ""
        if self.stop.is_set():
            return
        if not got:
            self._set("driver", "fail", "Factory IO가 OPC UA 서버에 붙지 않았습니다")
            raise Refresh._Fail(f"Factory IO가 앱의 OPC UA 서버({url})에 붙지 않았습니다 — DRIVERS에서 OPC Client DA/UA를 CONNECT 한 뒤 [연결만 다시]")
        tags = (api._opc.status() or {}).get("aliases") or 0
        self._set("driver", "ok", f"OPC UA 서버 {url} · 이름 붙은 태그 {tags}개" + (" (CONNECT를 누른 뒤)" if asked else "") + ("" if got != "unknown" else " — 붙었는지는 확인하지 못함"))
        if getattr(api._rt, "link", None):
            api.fio_disconnect()                                   # 예전 작업의 Modbus 연결이 남아 있으면 끊는다(다른 장면의 주소로 쓰지 않게)
        self._set("link", "ok", "PLC가 OPC UA 태그로 Factory IO와 값을 주고받습니다" + ("" if getattr(api._rt, "running", True) else " — PLC는 STOP입니다(RUN을 눌러야 래더가 돕니다)"))
        self._set("run", "ok" if self.reopen else "skip", "실행 모드로 켰습니다(run) — 이 장면은 실행·정지 태그가 OPC에 없어 앱에서 ▶를 확인하지 못합니다" if self.reopen else "Factory IO에서 ▶를 누르세요")
        self._set("check", "ok", "OPC UA로 연결됨")
        self.summary = "Factory IO가 OPC UA로 붙었습니다"

    # ---- 차례
    def _main(self) -> None:
        api, ops = self.api, self.ops
        rt = getattr(api, "_rt", None)
        # 1. 장면
        self._set("scene", "run")
        path = self.path or ((rt.mapping.get("scene") or "") if rt else "") or getattr(api, "_ctl_scene", "")
        if not path or not Path(path).is_file():
            self._set("scene", "fail", "어느 장면 파일인지 알 수 없습니다")
            raise Refresh._Fail("어느 장면 파일을 열지 알 수 없습니다 — [Factory IO 장면에서 래더 만들기] 창에서 장면을 고르거나, 장면에서 만든 프로젝트를 연 뒤 하세요")
        self.path = path = str(path)
        note = Path(path).name
        # OPC로 붙는 프로젝트(매핑에 opc_tags — 장면이 OPC Client DA/UA 드라이버로 저장돼 있다): 드라이버를 Modbus로 바꾸면 그 장면의 OPC 항목 연결이 쓸모없어진다 → 장면은 건드리지 않는다
        opc = bool(rt and rt.mapping.get("opc_tags") and same_file(rt.mapping.get("scene") or "", path))
        if opc:
            next(s for s in self.steps if s["key"] == "driver")["title"] = "OPC UA 연결"
        if self.reopen and opc:
            note += " — OPC UA로 붙는 장면이라 드라이버를 바꾸지 않습니다"
            try:
                set_time_scale(ops.auto_cfg(), api._settings.get().get("fio_speed", 4))
                set_audio(ops.auto_cfg(), bool(api._settings.get().get("fio_audio", False)))
            except OSError as e:
                note += f" — auto.cfg는 못 고침({e})"
        elif self.reopen:
            ask = getattr(api, "_scene_auto", None)              # 설정 scene_edit(ask·auto·never) — 다른 드라이버로 저장된 장면·OPC 장면은 늘 그대로
            allow = ask(path, "driver") if callable(ask) else "yes"
            try:
                if allow != "yes":
                    if not factoryio.read_scene(path)["modbus_server"]:
                        note += " — 드라이버는 그대로 둠(장면 파일 자동 고침이 꺼져 있거나 다른 드라이버의 장면 — Factory IO의 DRIVERS에서 Modbus TCP/IP Server를 고르세요)"
                else:
                    from gxw_ladder import sceneguard
                    with sceneguard.actor("auto"):
                        d = set_modbus_server_driver(path)
                    if d["changed"]:
                        note += " — 드라이버를 Modbus TCP/IP Server로 맞췄습니다(백업을 남김)"
            except (ValueError, OSError) as e:
                note += f" — 드라이버는 그대로 둠({e})"
            try:
                if set_auto_connect(ops.auto_cfg())["changed"]:
                    note += " — Factory IO 시작 설정(auto.cfg)에 Modbus 서버 자동 연결을 넣었습니다"
                set_time_scale(ops.auto_cfg(), api._settings.get().get("fio_speed", 4))   # 열 때의 배속(설정 fio_speed)
                set_audio(ops.auto_cfg(), bool(api._settings.get().get("fio_audio", False)))   # 소리(설정 fio_audio, 기본 끔)
            except OSError as e:
                note += f" — auto.cfg는 못 고침({e})"
        self._set("scene", "ok", note)
        api._ctl_scene = path

        # 2·3. 닫고 다시 열기
        proc = ops.find_process()
        if not self.reopen:
            self._set("close", "skip", "Factory IO는 그대로 둡니다")
            self._set("open", "ok" if proc.get("running") else "fail", "켜져 있음" if proc.get("running") else "Factory IO가 켜져 있지 않습니다")
            if not proc.get("running"):
                raise Refresh._Fail("Factory IO가 켜져 있지 않습니다 — [처음부터 다시]를 누르세요")
        else:
            exe = ""
            if proc.get("running"):
                self._set("close", "run")
                exe = ops.exe_path(proc["pid"])
                if exe:
                    api._settings.update(fio_exe=exe)
                ops.kill(proc["pid"])
                if not self._wait(lambda: not ops.find_process().get("running"), 15):
                    self._set("close", "fail", "닫히지 않았습니다")
                    raise Refresh._Fail("Factory IO를 닫지 못했습니다 — 직접 닫은 뒤 다시 하세요")
                self._set("close", "ok", "닫았습니다(저장 안 함)")
            else:
                self._set("close", "skip", "켜져 있지 않았습니다")
            exe = exe or str(api._settings.get().get("fio_exe") or "")
            self._set("open", "run", "Factory IO를 켜는 중…")
            try:
                how = ops.launch(path, exe)
            except (OSError, AttributeError) as e:
                self._set("open", "fail", f"켜지 못했습니다 ({e})")
                raise Refresh._Fail("Factory IO를 켜지 못했습니다 — Factory IO를 직접 켜서 이 장면을 연 뒤, [연결만 다시]를 누르세요") from e
            self._reset_caches()
            got = self._wait(lambda: (lambda p: p if p.get("running") and ops.window(p["pid"]) else None)(ops.find_process()), self.wait_window, 1.0)
            if self.stop.is_set():
                return
            if not got:
                self._set("open", "fail", "창이 뜨지 않았습니다")
                raise Refresh._Fail("Factory IO 창이 뜨지 않았습니다 — 직접 켜서 이 장면을 연 뒤, [연결만 다시]를 누르세요")
            self._set("open", "ok", how)

        if opc:
            self._opc_rest(path)
            return

        # 4. Modbus 서버
        next(s for s in self.steps if s["key"] == "driver")["title"] = "Modbus 서버 연결"
        self._set("driver", "run", "Factory IO의 Modbus 서버를 기다리는 중…")
        t_drv = time.time()

        def server():
            _p, srv, _live = factoryio.find_server(api._settings.get())
            if not srv and time.time() - t_drv > self.ask_after and not self.need:
                self.need = (f"Modbus 서버가 저절로 켜지지 않았습니다. Factory IO에 '{Path(path).stem}' 장면이 열려 있는지 보고(아니면 FILE → Open), "
                             "FILE → DRIVERS → Modbus TCP/IP Server → CONNECT 를 눌러 주세요. 누르면 나머지는 자동으로 이어집니다.")
                self._set("driver", "run", "CONNECT를 기다리는 중 — 자동으로 연결되지 않았습니다")
            return srv
        srv = self._wait(server, self.wait_driver, 1.0)
        asked, self.need = bool(self.need), ""
        if self.stop.is_set():
            return
        if not srv:
            self._set("driver", "fail", "서버가 응답하지 않습니다")
            raise Refresh._Fail("Factory IO의 Modbus 서버가 응답하지 않습니다 — DRIVERS에서 Modbus TCP/IP Server를 CONNECT 한 뒤 다시 하세요")
        self._set("driver", "ok", f"{srv['host']}:{srv['port']}" + (" (CONNECT를 누른 뒤)" if asked else ""))
        self._reset_caches()

        # 5. 앱 연결 — 이 장면으로 만든 프로젝트일 때만(다른 장면의 매핑으로 코일을 쓰면 엉뚱한 설비를 움직이고 Run 코일도 덮는다)
        map_scene = (rt.mapping.get("scene") or "") if rt else ""
        if rt and map_scene and not same_file(map_scene, path):
            api.fio_disconnect()
            self._set("link", "skip", f"열린 프로젝트는 다른 장면({Path(map_scene).stem})의 것이라 연결하지 않았습니다 — 이 장면으로 래더를 만들어 [프로젝트로 열기] 하면 연결됩니다")
        elif rt:
            self._set("link", "run")
            r = api.fio_connect({"fio_host": srv["host"], "fio_port": srv["port"], "mb_master": "tcp"})
            if r.get("ok"):
                self._set("link", "ok", "PLC가 Factory IO와 값을 주고받습니다" + ("" if getattr(rt, "running", True) else " — PLC는 STOP입니다(RUN을 눌러야 래더가 돕니다)"))
            else:
                self._set("link", "fail", r.get("error") or "연결하지 못했습니다")
        else:
            self._set("link", "skip", "열린 프로젝트가 없습니다(장면만 볼 때는 필요 없습니다)")

        # 6. 실행 — 제어 태그 주소는 이 장면 파일에서(열린 프로젝트나 추측한 장면의 주소를 쓰면 엉뚱한 코일에 쓴다)
        self._set("run", "run")
        api._fio_ctl = None
        api._ctl_use(path)
        ctl = (api._fio_ctl or {}).get("ctl") or {}
        if "run" in ctl:
            r = api.fio_control("run", True)
            if not r.get("ok"):
                self._set("run", "fail", r.get("error") or "실행하지 못했습니다")
            else:
                state = lambda: (api.fio_ctl_state().get("state") or {})  # noqa: E731
                running = self._wait(lambda: state().get("running"), self.wait_run) if "running" in ctl else None
                st = state()
                seen = f"Run(Coil {ctl['run']['addr']}) = {int(bool(st.get('run')))}" + (f", Running(Input {ctl['running']['addr']}) = {int(bool(st.get('running')))}" if "running" in ctl else "")
                if running or "running" not in ctl:
                    self._set("run", "ok", ("실행 중" if running else "실행을 보냈습니다") + f" — {seen}")
                elif not st.get("run"):
                    self._set("run", "fail", f"Run 코일에 1을 썼는데 0으로 되돌아갑니다 — 다른 제어기(앱의 PLC 연결 등)가 그 코일을 0으로 쓰고 있습니다 ({seen})")
                else:
                    self._set("run", "fail", f"Run을 켰는데 Factory IO가 실행 중이라고 답하지 않습니다 ({seen}) — Factory IO에 열린 장면이 이 파일({Path(path).stem})과 다른 것 같습니다. FILE → Open으로 이 장면을 연 뒤 [연결만 다시]")
        elif self.reopen:
            self._set("run", "ok", "실행 모드로 켰습니다(run) — FACTORY I/O (Run) 태그가 이어져 있지 않아 앱에서 확인·제어는 못 합니다([앱이 대신 이어 주기])")
        else:
            self._set("run", "fail", "FACTORY I/O (Run) 태그가 이어져 있지 않습니다 — Factory IO에서 ▶를 누르거나 [앱이 대신 이어 주기]")

        try:                                                 # 설정한 배속으로(읽을 수 있을 때만 — B 키)
            if next(s for s in self.steps if s["key"] == "run")["state"] == "ok":
                api._speed_auto()
        except Exception:  # noqa: BLE001
            pass

        # 7. 확인
        self._set("check", "run")
        _p, srv2, live = factoryio.find_server(api._settings.get())
        if srv2 and live is not None:
            link_ok = next(s for s in self.steps if s["key"] == "link")["state"] in ("ok", "skip")
            self._set("check", "ok" if link_ok else "fail", "Factory IO의 값을 읽었습니다" + ("" if link_ok else " — 다만 앱(PLC) 연결은 안 됐습니다"))
        else:
            self._set("check", "fail", "값을 읽지 못했습니다")
        bad = [s["title"] for s in self.steps if s["state"] == "fail"]
        self.summary = ("새로 고침 완료" if not bad else "끝났지만 확인이 필요합니다: " + ", ".join(bad))
        if bad:
            self.state = "failed"

    def _reset_caches(self) -> None:
        api = self.api
        api._fio_pid_at, api._fio_srv, api._fio_srv_at = 0.0, None, 0.0
        api._fio_ctl = None
        try:
            from gxw_ladder import fioview
            fioview._WIN["win"] = None
        except Exception:  # noqa: BLE001
            pass
