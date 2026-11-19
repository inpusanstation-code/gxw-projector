"""Factory IO 새로 고침 — 장면 파일을 고칠 때마다 손으로 하던 일을 한 번에(사용자: "설정 바꾸거나 새로운 파일 열 때마다 factory io 가서 새로 다시 파일 열고,
modbus 연결하고 재생 누르고 앱 연동 확인하는 과정을 반복하는 게 너무 번거롭다 — 새로고침 버튼 하나로 자동화").

차례(`Refresh` 스레드, 화면은 view()를 0.5초마다 그린다):
  scene  어느 장면 파일인지 · 장면이 Modbus TCP 서버 드라이버로 저장돼 있지 않으면 그렇게 고친다(CurrentDriver — 백업)
  close  켜져 있는 Factory IO를 닫는다(저장 안 함 — 열려 있던 장면의 저장 안 한 변경은 사라진다. 그게 "저장하지 말고 다시 열기")
  open   Factory IO를 그 장면 파일로 켠다(실행 파일 + 장면 경로, 실행 파일을 모르면 파일 연결 = 더블클릭과 같다) → 창이 뜰 때까지
  driver Modbus 서버가 응답할 때까지 기다린다. **Factory IO의 CONNECT 단추를 밖에서 누를 길은 확인하지 못했다**(설명서 사이트가 안 열림, 장면 파일에 자동 연결 값이 없음)
         → 얼마 기다려도 안 뜨면 "DRIVERS → CONNECT를 눌러 주세요"라고 알리고 계속 기다린다. 누르면 나머지는 자동으로 이어진다.
  link   앱(PLC)을 그 서버에 연결한다(프로젝트가 열려 있을 때)
  run    FACTORY I/O (Run) 태그로 실행(▶)한다(태그가 이어져 있을 때)
  check  값을 읽어 연동을 확인한다

**실제 Factory IO로는 못 돌려 봤다** — 장면 경로를 인자로 주면 그 장면이 열리는지, 드라이버가 저절로 연결되는지는 PC에서 확인이 필요하다. 그래서 단계마다 본 것을 그대로 적는다.
Windows에 손대는 일은 `Ops`에 모아 두었다(시험은 가짜 Ops).
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path

from gxw_ladder import factoryio

STEPS = [("scene", "장면 파일"), ("close", "Factory IO 닫기"), ("open", "장면 다시 열기"), ("driver", "Modbus 서버 연결"),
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

    def launch(self, scene: str, exe: str = "") -> str:
        """Factory IO를 장면 파일로 켠다 → 어떻게 켰는지(글). 못 켜면 OSError."""
        if exe and Path(exe).exists():
            subprocess.Popen([exe, scene], cwd=str(Path(exe).parent))
            return "실행 파일에 장면 경로를 넘겨 켰습니다"
        os.startfile(scene)                                       # type: ignore[attr-defined]  # 파일 연결(더블클릭과 같다)
        return "장면 파일을 열었습니다(파일 연결)"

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
        backup = p.with_name(p.name + ".bak-" + time.strftime("%Y%m%d-%H%M%S"))
        backup.write_bytes(raw)
        tmp.replace(p)
    finally:
        if tmp.exists():
            tmp.unlink()
    return {"changed": True, "backup": str(backup)}


class Refresh(threading.Thread):
    def __init__(self, api, cfg: dict | None = None, ops: Ops | None = None):
        super().__init__(daemon=True)
        cfg = cfg or {}
        self.api, self.ops = api, ops or Ops()
        self.path = str(cfg.get("path") or "")
        self.reopen = cfg.get("reopen", True) is not False      # False = Factory IO는 그대로 두고 연결·실행·확인만
        self.wait_window = float(cfg.get("wait_window", 120))
        self.wait_driver = float(cfg.get("wait_driver", 300))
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
        if self.reopen:
            try:
                d = set_modbus_server_driver(path)
                if d["changed"]:
                    note += " — 드라이버를 Modbus TCP/IP Server로 맞췄습니다(백업을 남김)"
            except (ValueError, OSError) as e:
                note += f" — 드라이버는 그대로 둠({e})"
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
            self._set("open", "ok", how + " — 열린 장면이 맞는지는 화면에서 확인하세요")

        # 4. Modbus 서버
        self._set("driver", "run", "Factory IO의 Modbus 서버를 기다리는 중…")
        t_drv = time.time()

        def server():
            _p, srv, _live = factoryio.find_server(api._settings.get())
            if not srv and time.time() - t_drv > self.ask_after and not self.need:
                self.need = "Factory IO에서 FILE → DRIVERS → (Modbus TCP/IP Server) → CONNECT 를 눌러 주세요. 누르면 나머지는 자동으로 이어집니다."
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

        # 5. 앱 연결
        if rt:
            self._set("link", "run")
            r = api.fio_connect({"fio_host": srv["host"], "fio_port": srv["port"], "mb_master": "tcp"})
            if r.get("ok"):
                self._set("link", "ok", "PLC가 Factory IO와 값을 주고받습니다" + ("" if getattr(rt, "running", True) else " — PLC는 STOP입니다(RUN을 눌러야 래더가 돕니다)"))
            else:
                self._set("link", "fail", r.get("error") or "연결하지 못했습니다")
        else:
            self._set("link", "skip", "열린 프로젝트가 없습니다(장면만 볼 때는 필요 없습니다)")

        # 6. 실행
        self._set("run", "run")
        c = api.fio_controls()
        ctl = (c or {}).get("controls") or []
        if "run" in ctl:
            r = api.fio_control("run", True)
            if not r.get("ok"):
                self._set("run", "fail", r.get("error") or "실행하지 못했습니다")
            else:
                running = None
                if "running" in ctl:
                    running = self._wait(lambda: (api.fio_ctl_state().get("state") or {}).get("running"), 6)
                self._set("run", "ok" if running or "running" not in ctl else "fail",
                          "실행 중" if running else ("실행을 보냈습니다" if "running" not in ctl else "실행을 보냈지만 Factory IO가 실행 중이 아닙니다 — ▶를 눌러 보세요"))
        else:
            self._set("run", "fail", "FACTORY I/O (Run) 태그가 이어져 있지 않습니다 — Factory IO에서 ▶를 누르거나 [앱이 대신 이어 주기]")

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
        try:
            from gxw_ladder import fioview
            fioview._WIN["win"] = None
        except Exception:  # noqa: BLE001
            pass
