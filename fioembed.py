"""Factory IO의 진짜 창을 앱의 화면 자리에 붙인다 — 그림을 찍어 보내지 않으므로 프레임은 Factory IO 그대로, 마우스·키보드도 Factory IO가 직접 받는다.

사용자: "앱에서 보여주는 factory io 화면 프레임을 좀 더 높여주고, factory io 화면에서 하듯이 마우스로 카메라 컨트롤하게 할 수 없나?"
이 PC에서 잰 것(2026-11-25, Factory IO 2.5.10, 창 2560×1369):
  · 찍기(PrintWindow)는 한 장에 70 ms(작은 창 960×540이어도 38 ms) — 아무리 줄이고 압축을 빨리 해도 초당 11~25장이 한계다.
  · 밖에서 보낸 마우스 메시지(PostMessage 오른쪽 끌기·휠)는 Factory IO가 받지 않는다(같은 간격의 가만히 둔 화면과 차이가 없었다) — 진짜 입력만 먹는다.
  · 창의 테두리·제목을 떼고(WS_POPUP) 960×540으로 줄이는 것은 잘 된다. 되돌릴 때는 **보통 크기로 되살린 뒤(SW_RESTORE) 최대화(SW_MAXIMIZE)** 해야 한다
    (모양만 되돌리고 SW_MAXIMIZE만 부르면 '이미 최대화'로 알고 작은 채 남는다).
그래서: Factory IO 창을 테두리 없이 줄여 앱 창의 그 네모 위에 올려 둔다. 부모·주인 창으로 묶지는 않는다(앱이 죽으면 Factory IO 창도 같이 사라진다) —
대신 0.08초마다 자리와 위아래 차례만 맞춘다: Factory IO 창을 늘 앱 창 바로 위에(다른 프로그램이 앞이면 둘이 같이 그 뒤에 깔린다), Factory IO를 눌러 조작하는 동안은 앱을 그 바로 뒤에.
화면(web/embed.js)이 그 네모를 알려 주고, 창·메뉴가 그 위를 덮어야 할 때는 None을 보내 Factory IO 창을 앱 뒤로 숨긴다.
붙이기 전의 모양·자리는 data/fio_embed.json에 적어 둔다 — 앱이 갑자기 꺼져도 다음에 켤 때 `recover`가 되돌린다.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from gxw_ladder import fioview

GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_POPUP, WS_CAPTION, WS_THICKFRAME, WS_MINIMIZEBOX, WS_MAXIMIZEBOX, WS_SYSMENU, WS_MAXIMIZE = 0x80000000, 0x00C00000, 0x00040000, 0x00020000, 0x00010000, 0x00080000, 0x01000000
FRAME = WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU | WS_MAXIMIZE
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_FRAMECHANGED = 0x0001, 0x0002, 0x0010, 0x0020
MIN_W, MIN_H = 240, 150
SWP_ASYNC = 0x4000    # SWP_ASYNCWINDOWPOS — 다른 프로세스(Factory IO)의 창을 옮길 때 그 창이 바빠도 기다리지 않는다
HUNG_MS = 300         # 붙이기 전에 Factory IO 창이 메시지에 답하는지(SendMessageTimeout) 기다리는 한도
STUCK_SEC = 5.0       # 고리가 이만큼 한 바퀴도 못 돌면 '멈춤'(Api.fio_embed가 새 Embed로 바꾼다)
_last_log = {"msg": "", "t": 0.0}


def _log(msg: str) -> None:
    """data/app.log에 'embed: …' 한 줄(앱의 출력이 app.log로 간다) — 같은 글은 30초에 한 번만"""
    now = time.time()
    if msg == _last_log["msg"] and now - _last_log["t"] < 30:
        return
    _last_log.update(msg=msg, t=now)
    try:
        print(f"embed: {time.strftime('%H:%M:%S')} {msg}", flush=True)
    except Exception:  # noqa: BLE001
        pass
SETTLE = 2.0          # 새로 나타난 Factory IO 창은 이만큼(초) 지켜본 뒤 붙인다 — 로딩 중인 Unity 창은 모양을 스스로 몇 번 바꾼다
CHECK_EVERY = 1.0     # 붙어 있는 창이 아직 '그 창'인지(같은 프로세스의 큰 새 창이 생기지 않았나) 살피는 간격


def _u():
    ctypes, wt, u, _g = fioview._api()
    for name in ("GetWindowLongPtrW", "SetWindowLongPtrW"):
        if not hasattr(u, name):                             # 32비트
            setattr(u, name, getattr(u, name.replace("Ptr", "")))
    u.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    u.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    try:
        u.ShowWindowAsync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    except AttributeError:
        pass
    u.IsWindow.argtypes = u.IsIconic.argtypes = u.IsZoomed.argtypes = u.IsWindowVisible.argtypes = [ctypes.c_void_p]
    u.GetWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    u.GetWindow.restype = ctypes.c_void_p
    u.GetForegroundWindow.restype = ctypes.c_void_p
    u.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    try:
        u.SendMessageTimeoutW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p]
        u.SendMessageTimeoutW.restype = ctypes.c_ssize_t
    except AttributeError:
        pass
    u.ClientToScreen.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    return ctypes, wt, u


def _show(u, h, n) -> None:
    """ShowWindow는 다른 프로세스의 창이 바쁘면 그 창이 답할 때까지 기다린다 → ShowWindowAsync(없으면 ShowWindow)"""
    f = getattr(u, "ShowWindowAsync", None)
    (f or u.ShowWindow)(h, n)


def _responsive(u, ctypes, hwnd, ms: int = HUNG_MS) -> bool:
    """그 창이 메시지에 답하는가 — Factory IO가 장면을 여는 동안(Unity 주 스레드가 바쁨) 창 모양을 바꾸면(SetWindowLong·SetWindowPos는
    그 창이 메시지를 받을 때까지 기다린다) 붙이는 고리가 통째로 멈췄다(2026-12-01: 장면 다시 열기 뒤 14초 넘게 안 붙고 [진짜 화면]을 껐다 켜야 붙음)"""
    f = getattr(u, "SendMessageTimeoutW", None)
    if f is None:
        return True
    try:
        res = ctypes.c_size_t(0)
        return bool(f(ctypes.c_void_p(hwnd), 0, 0, 0, 0x0002, int(ms), ctypes.byref(res)))     # WM_NULL · SMTO_ABORTIFHUNG
    except Exception:  # noqa: BLE001
        return True


def _restore(hwnd, style: int, rect, was_max: bool) -> None:
    """붙이기 전의 모양으로: 테두리·제목 되살리고 → 보통 크기 자리로 → (최대화였으면) 최대화 → 맨 뒤로(앞으로 튀어나오지 않게)"""
    ctypes, _wt, u = _u()
    h = ctypes.c_void_p(hwnd)
    if not u.IsWindow(h):
        return
    if not _responsive(u, ctypes, hwnd, 1000):
        _log(f"되돌리기 건너뜀 — Factory IO 창 {hwnd}가 응답하지 않는다")
        return
    u.SetWindowLongPtrW(h, GWL_STYLE, int(style) & ~WS_MAXIMIZE)
    x, y, w, hh = rect
    u.SetWindowPos(h, ctypes.c_void_p(1), int(x), int(y), max(400, int(w)), max(300, int(hh)), SWP_NOACTIVATE | SWP_FRAMECHANGED)
    if was_max:
        _show(u, h, 4)                                   # SW_SHOWNOACTIVATE — 보통 크기로
        _show(u, h, 3)                                   # SW_MAXIMIZE
        u.SetWindowPos(h, ctypes.c_void_p(1), 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)


def recover(state_file: Path, pid=None) -> bool:
    """앱이 붙여 둔 채 꺼졌으면(상태 파일이 남아 있다) Factory IO 창을 되돌린다 → 되돌렸는가"""
    try:
        st = json.loads(Path(state_file).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    done = False
    try:
        ctypes, wt, u = _u()
        # 붙였던 그 창(hwnd·프로그램)을 되돌린다 — 예전엔 창을 다시 찾아 되돌려, 앱이 다른 창(Chrome)을 붙인 채 꺼지면
        # 다음에 켤 때 Factory IO를 그 자리·모양으로 바꾸고 Chrome은 테두리 없는 채 남았다(사용자: "아직도 browser 잡아 놓고 있다")
        win = None
        if st.get("hwnd") and u.IsWindow(ctypes.c_void_p(st["hwnd"])):
            owner = wt.DWORD()
            u.GetWindowThreadProcessId(ctypes.c_void_p(st["hwnd"]), ctypes.byref(owner))
            if not st.get("pid") or owner.value == st["pid"]:
                win = {"hwnd": st["hwnd"]}
        elif not st.get("hwnd"):
            win = fioview.find_window(pid) or fioview.find_window(None)     # 예전 상태 파일(창 번호 없음)
        if win and not (u.GetWindowLongPtrW(ctypes.c_void_p(win["hwnd"]), GWL_STYLE) & WS_CAPTION == WS_CAPTION):    # 아직 테두리 없는 채다
            _restore(win["hwnd"], st["style"], st["rect"], st.get("max", True))
            done = True
    except Exception:  # noqa: BLE001
        pass
    try:
        Path(state_file).unlink()
    except OSError:
        pass
    return done


class Embed:
    def __init__(self, state_file: Path, get_pid=lambda: None, app_hwnd=None):
        self.state_file, self.get_pid = Path(state_file), get_pid
        self.app = app_hwnd or fioview.own_window()
        self.rect = None                                     # 앱 창의 클라이언트 좌표(장치 픽셀) (x, y, w, h) — None이면 숨김
        self.hwnd = None
        self.saved = None                                    # {style, rect[x, y, w, h], max}
        self.error = ""
        self.stopped = threading.Event()
        self.lock = threading.Lock()
        self.placed = None
        self._alt = {}                                       # 창(hwnd)마다 Alt+Enter를 누른 횟수·때
        self._seen = {}                                      # 창(hwnd) → 처음 본 때(monotonic) — 새 창은 SETTLE초 지난 뒤 붙인다
        self._checked = 0.0
        self._want_reattach = False
        self.reattached = 0                                  # 스스로 다시 붙인 횟수(시험·화면 표시용)
        self.tick_at = time.monotonic()                      # 고리가 마지막으로 한 바퀴를 끝낸 때 — stuck()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    # ---- 화면이 부른다
    def set_rect(self, rect) -> None:
        with self.lock:
            self.rect = tuple(int(v) for v in rect) if rect and rect[2] >= MIN_W and rect[3] >= MIN_H else None

    def view(self) -> dict:
        return {"on": True, "attached": bool(self.hwnd), "shown": bool(self.hwnd and self.rect), "error": self.error}

    def stuck(self) -> str:
        """고리가 쓸 수 없는가 → 이유("" = 멀쩡). 멈춤(STUCK_SEC 넘게 한 바퀴도 못 돎 — 응답 없는 창을 기다리는 중 등) · 끝남 · 꺼짐"""
        if self.stopped.is_set():
            return "꺼진 Embed"
        alive = getattr(self.thread, "is_alive", None)
        if alive is None:                                    # 시험의 가짜 스레드
            return ""
        if not alive():
            return "고리 스레드가 끝났다"
        if time.monotonic() - self.tick_at > STUCK_SEC:
            return f"고리가 {time.monotonic() - self.tick_at:.0f}초째 한 바퀴도 못 돌았다"
        return ""

    def abandon(self) -> None:
        """멈춘 고리를 버린다 — 되돌리기·join 없이(그 고리가 깨어나도 더는 창을 건드리지 않게 stopped만)"""
        self.stopped.set()

    def reattach(self) -> None:
        """Factory IO를 다시 열었다(새로 고침·장면 다시 열기·리셋) — 다음 고리에서 지금 창을 다시 찾아 붙인다.
        붙어 있던 창이 그대로면 모양만 다시 맞추고, 바뀌었으면 새 창에 붙는다."""
        self._want_reattach = True
        _log("다시 붙이라는 알림(새로 고침 끝)")

    def stop(self) -> None:
        _log(f"끔(창 {self.hwnd} 원래 모양으로)")
        self.stopped.set()
        self.thread.join(timeout=2.0)
        self._detach()

    # ---- 안쪽
    def _find(self):
        """지금의 Factory IO 창 — 앱이 기억한 프로세스 번호(10초 기억이라 다시 켜진 직후엔 예전 번호일 수 있다) → 제목 순"""
        try:
            pid = self.get_pid()
        except Exception:  # noqa: BLE001
            pid = None
        return (fioview.find_window(pid) if pid else None) or fioview.find_window(None)

    def _drop(self, why: str = "") -> None:
        """붙어 있던 창을 놓는다(되돌리지 않음 — 이미 사라졌거나 Factory IO가 스스로 모양을 바꿨다) → 다음 고리에서 다시 찾아 붙인다"""
        if self.hwnd:
            self.reattached += 1
            _log(f"창 {self.hwnd} 놓음 — {why}")
        self.hwnd = self.saved = self.placed = None
        self._tried = 0.0
        if why:
            self.error = why

    def _stale(self, u, ctypes) -> str:
        """붙어 있는 창이 더는 '붙여 둔 그 창'이 아니면 이유(아니면 "").
        라이브 버그(2026-12-01): Factory IO를 다시 열면(새로 고침·장면 다시 열기) 새 창이 최대화된 보통 창(0x14cf0000)으로 앱을 덮었는데
        Embed는 예전 창(또는 로딩 중의 창)에 붙어 있다고 알고 아무것도 안 했다 — [진짜 화면]을 껐다 켜야 붙었다."""
        h = ctypes.c_void_p(self.hwnd)
        if not u.IsWindow(h):
            return "Factory IO 창이 닫혔습니다 — 새 창을 찾는 중"
        style = u.GetWindowLongPtrW(h, GWL_STYLE)
        if style & WS_CAPTION == WS_CAPTION or style & WS_THICKFRAME:
            return "Factory IO가 창 모양을 되돌렸습니다 — 다시 붙이는 중"        # 같은 창이지만 Unity가 로딩 뒤 테두리·최대화를 되살렸다
        if self.saved and self.saved.get("pid"):
            owner = ctypes.c_ulong()
            try:
                u.GetWindowThreadProcessId(h, ctypes.byref(owner))
                if owner.value and owner.value != self.saved["pid"]:
                    return "Factory IO가 다시 켜졌습니다 — 다시 붙이는 중"
            except Exception:  # noqa: BLE001
                pass
        now = time.monotonic()
        if now - self._checked >= CHECK_EVERY:
            self._checked = now
            if not u.IsWindowVisible(h):
                return "붙여 둔 Factory IO 창이 숨었습니다 — 새 창을 찾는 중"
            win = self._find()
            if win and win["hwnd"] != self.hwnd and (win.get("w", 0) * win.get("h", 0) > self._area(u, ctypes)):
                ws = u.GetWindowLongPtrW(ctypes.c_void_p(win["hwnd"]), GWL_STYLE)
                if ws & WS_CAPTION == WS_CAPTION or ws & WS_THICKFRAME or not (ws & WS_POPUP):
                    return "Factory IO의 새 창이 생겼습니다 — 새 창에 붙이는 중"     # 다시 켜진 Factory IO의 진짜 창(테두리 있는 보통 창)
        return ""

    def _area(self, u, ctypes) -> int:
        try:
            rc = (ctypes.c_long * 4)()
            u.GetWindowRect(ctypes.c_void_p(self.hwnd), ctypes.byref(rc))
            return max(0, rc[2] - rc[0]) * max(0, rc[3] - rc[1])
        except Exception:  # noqa: BLE001
            return 0

    def _attach(self) -> bool:
        ctypes, wt, u = _u()
        win = self._find()
        if not win:
            self.error = "Factory IO 창을 찾지 못했습니다 — Factory IO를 켜 두세요"
            return False
        last = getattr(self, "_last_hwnd", None)
        if last and win["hwnd"] != last:                     # 예전에 붙였던 것과 다른 창 = Factory IO가 다시 켜졌다 → 로딩이 끝날 때까지 SETTLE초 지켜본다
            seen = getattr(self, "_seen", None)
            if seen is None:
                seen = self._seen = {}
            now = time.monotonic()
            first = seen.setdefault(win["hwnd"], now)
            if len(seen) > 32:
                self._seen = {win["hwnd"]: first}
            if now - first < SETTLE:
                self.error = "Factory IO 창이 열리는 중 — 곧 붙입니다"
                return False
        h = ctypes.c_void_p(win["hwnd"])
        if not _responsive(u, ctypes, win["hwnd"]):          # 장면을 여는 중 — 창을 건드리면 이 고리가 멈춘다. 답할 때까지 기다린다
            self.error = "Factory IO가 장면을 여는 중(응답 없음) — 끝나면 붙입니다"
            _log(f"창 {win['hwnd']}가 아직 응답하지 않는다 — 기다림")
            return False
        if getattr(self, "stopped", None) is not None and self.stopped.is_set():
            return False
        style = u.GetWindowLongPtrW(h, GWL_STYLE)
        mine = self._ours(win["hwnd"]) if getattr(self, "state_file", None) and not (style & WS_CAPTION == WS_CAPTION or style & WS_THICKFRAME) else None
        if mine:                                             # 앞의 Embed(멈춰 버린 것)가 이미 테두리를 뗀 창 — 전체 화면이 아니다. 그때 적어 둔 원래 모양을 이어받는다
            style = int(mine["style"])
        elif not style & WS_CAPTION == WS_CAPTION and not style & WS_THICKFRAME:
            # 전체 화면이면 앱이 Alt+Enter를 눌러 창 모드로 바꾼 뒤 붙인다(사용자: "앱 자체를 이식했으면 마우스 컨트롤도 자유롭게" — 전체 화면이라 붙이지 못하고 찍은 영상만 보였다).
            # 이 PC에서 확인: 진짜 키 입력(SendInput) Alt+Enter로 Factory IO 2.5.10이 창 모드가 되고 곧바로 붙었다. 한 번만 누른다(토글이라 되풀이하면 되돌아간다).
            # 창마다(새로 고침으로 Factory IO가 다시 켜지면 새 창) 3번까지, 3초 간격 — 예전엔 앱을 켠 뒤 한 번만 눌러, 다시 켜진 Factory IO는 전체 화면으로 앱을 덮은 채 남았다.
            n, t0 = self._alt.get(win["hwnd"], (0, 0.0))
            if n < 3 and time.monotonic() - t0 >= 3.0:
                self._alt[win["hwnd"]] = (n + 1, time.monotonic())
                try:
                    fioview.send_key(0x0D, 0.15, self.get_pid(), mods=(0x12,))
                    self.error = "Factory IO를 창 모드로 바꾸는 중…"
                except Exception as e:  # noqa: BLE001
                    self.error = f"Factory IO가 전체 화면입니다 — 창 모드(Alt+Enter)로 바꿔 주세요 ({e})"
                return False
            if n >= 3:
                self.error = "Factory IO가 전체 화면입니다 — Factory IO 창에서 Alt+Enter를 눌러 창 모드로 바꿔 주세요"
            return False
        was_max = bool(u.IsZoomed(h))
        if u.IsIconic(h) or was_max:
            _show(u, h, 4)                               # 보통 크기로(앞으로 가져오지 않고) — 그때의 자리를 적어 둔다
        rc = wt.RECT()
        u.GetWindowRect(h, ctypes.byref(rc))
        owner = wt.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(owner))
        self.saved = {"style": int(style), "rect": [rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top], "max": was_max,
                      "hwnd": int(win["hwnd"]), "pid": int(owner.value)}
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            self.state_file.write_text(json.dumps(self.saved), encoding="utf-8")
        except OSError:
            pass
        u.SetWindowLongPtrW(h, GWL_STYLE, (int(style) & ~FRAME) | WS_POPUP)
        u.SetWindowPos(h, ctypes.c_void_p(1), 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_FRAMECHANGED | SWP_ASYNC)
        self.hwnd, self.placed, self.error = win["hwnd"], None, ""
        _log(f"창 {win['hwnd']}(pid {owner.value}) 붙임")
        self._last_hwnd = win["hwnd"]
        return True

    def _ours(self, hwnd):
        """상태 파일이 이 창을 앱이 테두리를 뗀 창으로 적고 있으면 그 내용"""
        try:
            st = json.loads(self.state_file.read_text(encoding="utf-8"))
            return st if st.get("hwnd") == hwnd and "style" in st else None
        except (OSError, ValueError):
            return None

    def _detach(self) -> None:
        if self.hwnd and self.saved:
            try:
                # 떼면 테두리 있는 창(최대화)으로 — 전체 화면으로는 되돌리지 않는다(되돌리면 다음에 앱을 켤 때 전체 화면이 앱을 덮었다)
                _restore(self.hwnd, self.saved["style"], self.saved["rect"], self.saved["max"])
            except Exception:  # noqa: BLE001
                pass
        self.hwnd = self.saved = None
        try:
            self.state_file.unlink()
        except OSError:
            pass

    def _above(self, u, ctypes, top, low) -> bool:
        """top 창이 low 창보다 위에 있는가(위아래 차례)"""
        h = u.GetWindow(ctypes.c_void_p(low), 3)             # GW_HWNDPREV = 바로 위
        for _ in range(400):
            if not h:
                return False
            if h == top:
                return True
            h = u.GetWindow(ctypes.c_void_p(h), 3)
        return False

    def _tick(self) -> None:
        ctypes, wt, u = _u()
        if self._want_reattach:                              # 새로 고침·장면 다시 열기가 끝났다고 알려 왔다
            self._want_reattach = False
            self._checked = 0.0
            if self.hwnd:
                why = self._stale(u, ctypes)
                if why:
                    self._drop(why)
            self._tried = 0.0
        if self.hwnd:
            why = self._stale(u, ctypes)
            if why:                                          # 창이 닫혔거나·바뀌었거나·Factory IO가 모양을 되돌렸다 → 새로 붙인다
                self._drop(why)
        if not self.app or not u.IsWindow(ctypes.c_void_p(self.app)):
            self.app = fioview.own_window()
        with self.lock:
            rect = self.rect
        if not self.hwnd:
            if rect is None or time.monotonic() - getattr(self, "_tried", 0.0) < 0.5:      # 못 찾았으면 0.5초에 한 번만 다시
                return
            self._tried = time.monotonic()
            if not self._attach():
                return
        h, a = ctypes.c_void_p(self.hwnd), ctypes.c_void_p(self.app) if self.app else None
        if rect is None or not a or u.IsIconic(a):           # 숨김: 앱 창 바로 뒤로(자리는 그대로 — 앱에 가려 안 보인다)
            if self.placed != "hidden":
                u.SetWindowPos(h, a or ctypes.c_void_p(1), 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_ASYNC)
                self.placed = "hidden"
            return
        pt = wt.POINT(rect[0], rect[1])
        u.ClientToScreen(a, ctypes.byref(pt))
        want = (pt.x, pt.y, rect[2], rect[3])
        fg = u.GetForegroundWindow()
        if u.IsIconic(h):
            _show(u, h, 4)
        if self.placed != want:
            u.SetWindowPos(h, ctypes.c_void_p(0), want[0], want[1], want[2], want[3], SWP_NOACTIVATE | 0x0004 | SWP_ASYNC)     # 자리·크기만(위아래 차례는 아래에서)
            self.placed = want
        if time.time() < getattr(fioview, "PIN_UNTIL", 0):   # 앱이 Factory IO 단추를 누르는 중(fioview.click이 잠깐 맨 위로 올림) — 위아래 차례를 건드리면 도로 가려져 다른 창을 누른다(2026-12-07)
            return
        if fg == self.hwnd:                                  # Factory IO를 눌러 조작하는 중 — 앱을 그 바로 뒤에(다른 프로그램 뒤로 빠지지 않게)
            if u.GetWindow(h, 2) != self.app:                # GW_HWNDNEXT = 바로 아래
                u.SetWindowPos(a, h, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
            self._no_topmost()
            return
        prev = u.GetWindow(a, 3)                             # 앱 창 바로 위의 창 — Factory IO가 늘 거기(앱에 붙어 다닌다: 다른 프로그램이 앞이어도 앱이 보이는 만큼은 같이 보인다)
        if prev != self.hwnd:
            # '항상 위' 창(다른 프로그램의 떠 있는 창 등) 바로 뒤에 끼우면 Windows가 Factory IO도 '항상 위'로 만들고, 그 뒤 앱을 Factory IO 뒤에 끼우면 앱까지 '항상 위'가 됐다
            # (사용자 2026-12-01: "왜 앱이랑 factoryio가 화면 맨위에 고정되게 만들어 놨냐") → 그런 창 뒤라면 '항상 위가 아닌 창 가운데 맨 위'(HWND_TOP)로
            after = prev if prev and not (u.GetWindowLongPtrW(ctypes.c_void_p(prev), -20) & 0x8) else 0
            u.SetWindowPos(h, ctypes.c_void_p(after), 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_ASYNC)
        self._no_topmost()

    def _no_topmost(self) -> None:
        """앱과 Factory IO가 '항상 위'(WS_EX_TOPMOST)로 잡혀 있으면 푼다 — 붙여 두는 동안 어느 쪽도 '항상 위'일 까닭이 없다"""
        if time.time() < getattr(fioview, "PIN_UNTIL", 0):      # 앱이 Factory IO 단추를 누르느라 잠깐 맨 위로 올린 중(fioview.click) — 끝나면 거기서 푼다
            return
        ctypes, wt, u = _u()
        for w in (self.hwnd, self.app):
            if w and u.GetWindowLongPtrW(ctypes.c_void_p(w), -20) & 0x8:
                u.SetWindowPos(ctypes.c_void_p(w), ctypes.c_void_p(-2), 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | (SWP_ASYNC if w == self.hwnd else 0))   # HWND_NOTOPMOST

    def _loop(self) -> None:
        _log("고리 시작")
        while not self.stopped.wait(0.08):
            try:
                self._tick()
            except Exception as e:  # noqa: BLE001
                self.error = f"{type(e).__name__}: {e}"
                _log(f"고리 오류 {self.error}")
                time.sleep(0.5)
            self.tick_at = time.monotonic()
        _log("고리 끝(꺼짐)")
