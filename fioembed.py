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
    u.IsWindow.argtypes = u.IsIconic.argtypes = u.IsZoomed.argtypes = [ctypes.c_void_p]
    u.GetWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    u.GetWindow.restype = ctypes.c_void_p
    u.GetForegroundWindow.restype = ctypes.c_void_p
    u.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    u.ClientToScreen.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    return ctypes, wt, u


def _restore(hwnd, style: int, rect, was_max: bool) -> None:
    """붙이기 전의 모양으로: 테두리·제목 되살리고 → 보통 크기 자리로 → (최대화였으면) 최대화 → 맨 뒤로(앞으로 튀어나오지 않게)"""
    ctypes, _wt, u = _u()
    h = ctypes.c_void_p(hwnd)
    if not u.IsWindow(h):
        return
    u.SetWindowLongPtrW(h, GWL_STYLE, int(style) & ~WS_MAXIMIZE)
    x, y, w, hh = rect
    u.SetWindowPos(h, ctypes.c_void_p(1), int(x), int(y), max(400, int(w)), max(300, int(hh)), SWP_NOACTIVATE | SWP_FRAMECHANGED)
    if was_max:
        u.ShowWindow(h, 4)                                   # SW_SHOWNOACTIVATE — 보통 크기로
        u.ShowWindow(h, 3)                                   # SW_MAXIMIZE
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
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    # ---- 화면이 부른다
    def set_rect(self, rect) -> None:
        with self.lock:
            self.rect = tuple(int(v) for v in rect) if rect and rect[2] >= MIN_W and rect[3] >= MIN_H else None

    def view(self) -> dict:
        return {"on": True, "attached": bool(self.hwnd), "shown": bool(self.hwnd and self.rect), "error": self.error}

    def stop(self) -> None:
        self.stopped.set()
        self.thread.join(timeout=2.0)
        self._detach()

    # ---- 안쪽
    def _attach(self) -> bool:
        ctypes, wt, u = _u()
        win = fioview.find_window(self.get_pid()) or fioview.find_window(None)
        if not win:
            self.error = "Factory IO 창을 찾지 못했습니다 — Factory IO를 켜 두세요"
            return False
        h = ctypes.c_void_p(win["hwnd"])
        style = u.GetWindowLongPtrW(h, GWL_STYLE)
        if not style & WS_CAPTION == WS_CAPTION and not style & WS_THICKFRAME:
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
            u.ShowWindow(h, 4)                               # 보통 크기로(앞으로 가져오지 않고) — 그때의 자리를 적어 둔다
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
        u.SetWindowPos(h, ctypes.c_void_p(1), 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_FRAMECHANGED)
        self.hwnd, self.placed, self.error = win["hwnd"], None, ""
        return True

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
        if self.hwnd and not u.IsWindow(ctypes.c_void_p(self.hwnd)):       # Factory IO가 꺼졌다(새로 고침) — 다시 찾는다
            self.hwnd = self.saved = self.placed = None
        if not self.app or not u.IsWindow(ctypes.c_void_p(self.app)):
            self.app = fioview.own_window()
        with self.lock:
            rect = self.rect
        if not self.hwnd:
            if rect is None or time.monotonic() - getattr(self, "_tried", 0.0) < 1.0:      # 못 찾았으면 1초에 한 번만 다시
                return
            self._tried = time.monotonic()
            if not self._attach():
                return
        h, a = ctypes.c_void_p(self.hwnd), ctypes.c_void_p(self.app) if self.app else None
        if rect is None or not a or u.IsIconic(a):           # 숨김: 앱 창 바로 뒤로(자리는 그대로 — 앱에 가려 안 보인다)
            if self.placed != "hidden":
                u.SetWindowPos(h, a or ctypes.c_void_p(1), 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
                self.placed = "hidden"
            return
        pt = wt.POINT(rect[0], rect[1])
        u.ClientToScreen(a, ctypes.byref(pt))
        want = (pt.x, pt.y, rect[2], rect[3])
        fg = u.GetForegroundWindow()
        if u.IsIconic(h):
            u.ShowWindow(h, 4)
        if self.placed != want:
            u.SetWindowPos(h, ctypes.c_void_p(0), want[0], want[1], want[2], want[3], SWP_NOACTIVATE | 0x0004)     # 자리·크기만(위아래 차례는 아래에서)
            self.placed = want
        if fg == self.hwnd:                                  # Factory IO를 눌러 조작하는 중 — 앱을 그 바로 뒤에(다른 프로그램 뒤로 빠지지 않게)
            if u.GetWindow(h, 2) != self.app:                # GW_HWNDNEXT = 바로 아래
                u.SetWindowPos(a, h, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
            return
        prev = u.GetWindow(a, 3)                             # 앱 창 바로 위의 창 — Factory IO가 늘 거기(앱에 붙어 다닌다: 다른 프로그램이 앞이어도 앱이 보이는 만큼은 같이 보인다)
        if prev != self.hwnd:
            u.SetWindowPos(h, ctypes.c_void_p(prev) if prev else ctypes.c_void_p(0), 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)

    def _loop(self) -> None:
        while not self.stopped.wait(0.08):
            try:
                self._tick()
            except Exception as e:  # noqa: BLE001
                self.error = f"{type(e).__name__}: {e}"
                time.sleep(0.5)
