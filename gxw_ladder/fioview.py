"""Factory IO 화면 보기 — Factory IO 창을 찍어 앱에 보여 주고(보기 전용), 같은 그림을 AI에게 '눈'으로 준다.

사용자: "factory io화면도 앱으로 보면서". Factory IO는 따로 도는 프로그램(Unity 창)이라 앱 안에 넣을 수는 없고, 창을 계속 찍는다.
Windows에서만 된다(ctypes — user32·gdi32). 순서:
  창 찾기(`find_window`: Factory IO 프로세스의 보이는 창 가운데 가장 큰 것, 없으면 제목에 'Factory I/O')
  → 찍기(`_grab_bgra`: PrintWindow(PW_RENDERFULLCONTENT) — 다른 창에 가려 있어도 찍힌다. 온통 검으면 화면에서 그 자리를 BitBlt)
  → 줄이기(StretchBlt HALFTONE) → JPEG(Pillow) / Pillow가 없으면 PNG(zlib).
**Windows 쪽은 개발 환경(리눅스)에서 진짜로는 못 돌린다** — tests/test_fioview.py가 가짜 user32·gdi32를 끼워 코드 경로만 돌린다
(처음 올린 판은 ctypes 함수를 사전의 열쇠로 써서 PC에서 TypeError가 났다). 실제 PC에서 확인되면 여기 적을 것.
"""
from __future__ import annotations

import struct
import sys
import zlib

WINDOWS = sys.platform == "win32"
TITLE_HINTS = ("factory i/o", "factory io")


class ViewError(Exception):
    pass


def fit(w: int, h: int, max_w: int) -> tuple[int, int]:
    """가로를 max_w까지 줄인 크기(비율 유지, 키우지는 않음)"""
    if w <= 0 or h <= 0:
        raise ViewError("창 크기가 0입니다 — Factory IO 창이 최소화돼 있는지 확인하세요")
    if w <= max_w:
        return w, h
    return max_w, max(1, round(h * max_w / w))


def encode(bgra: bytes, w: int, h: int, quality: int = 72) -> tuple[bytes, str]:
    """BGRA(위에서 아래로) → (바이트, MIME). Pillow가 있으면 JPEG, 없으면 PNG."""
    if len(bgra) != w * h * 4:
        raise ViewError(f"그림 크기가 맞지 않습니다 ({len(bgra)} ≠ {w}×{h}×4)")
    try:
        import io

        from PIL import Image
        out = io.BytesIO()
        Image.frombuffer("RGB", (w, h), bgra, "raw", "BGRX", 0, 1).save(out, "JPEG", quality=quality)
        return out.getvalue(), "image/jpeg"
    except ImportError:
        return _png(bgra, w, h), "image/png"


def _png(bgra: bytes, w: int, h: int) -> bytes:
    rgb = bytearray(w * h * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = bgra[2::4], bgra[1::4], bgra[0::4]
    stride = w * 3
    raw = b"".join(b"\x00" + bytes(rgb[y * stride:(y + 1) * stride]) for y in range(h))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 1)) + chunk(b"IEND", b""))


def is_blank(bgra: bytes) -> bool:
    """온통 검은 그림인가(PrintWindow가 못 찍었을 때) — 군데군데만 본다"""
    step = max(4, (len(bgra) // 4000) & ~3)
    return not any(bgra[i] or bgra[i + 1] or bgra[i + 2] for i in range(0, len(bgra) - 3, step))


# ---------------------------------------------------------------- Windows
def _api():
    import ctypes
    from ctypes import wintypes as wt
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    H = ctypes.c_void_p
    I = ctypes.c_int
    sig = [                                                   # (함수, 인자, 반환) — 목록으로: ctypes 함수는 사전의 열쇠가 못 된다
        (u.IsWindowVisible, [H], wt.BOOL), (u.IsIconic, [H], wt.BOOL), (u.GetWindowTextLengthW, [H], I),
        (u.GetWindowTextW, [H, ctypes.c_wchar_p, I], I), (u.GetWindowThreadProcessId, [H, ctypes.POINTER(wt.DWORD)], wt.DWORD),
        (u.GetClientRect, [H, ctypes.POINTER(wt.RECT)], wt.BOOL), (u.ClientToScreen, [H, ctypes.POINTER(wt.POINT)], wt.BOOL),
        (u.GetDC, [H], H), (u.ReleaseDC, [H, H], I), (u.PrintWindow, [H, H, wt.UINT], wt.BOOL),
        (g.CreateCompatibleDC, [H], H), (g.CreateCompatibleBitmap, [H, I, I], H), (g.SelectObject, [H, H], H),
        (g.DeleteObject, [H], wt.BOOL), (g.DeleteDC, [H], wt.BOOL), (g.SetStretchBltMode, [H, I], I),
        (g.BitBlt, [H, I, I, I, I, H, I, I, wt.DWORD], wt.BOOL),
        (g.StretchBlt, [H, I, I, I, I, H, I, I, I, I, wt.DWORD], wt.BOOL),
        (g.GetDIBits, [H, H, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.c_void_p, wt.UINT], I),
    ]
    for fn, args, res in sig:
        fn.argtypes, fn.restype = args, res
    return ctypes, wt, u, g


def find_window(pid: int | None = None) -> dict | None:
    """Factory IO 창: {hwnd, title, w, h}. pid를 알면 그 프로세스의 창, 모르면 제목으로."""
    if not WINDOWS:
        return None
    ctypes, wt, u, _g = _api()
    found = []
    proto = ctypes.WINFUNCTYPE(wt.BOOL, ctypes.c_void_p, ctypes.c_void_p)

    def each(hwnd, _l):
        if not u.IsWindowVisible(hwnd):
            return True
        n = u.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(hwnd, buf, n + 1)
        owner = wt.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        title = buf.value
        if (pid and owner.value == pid) or (not pid and any(t in title.lower() for t in TITLE_HINTS)):
            rc = wt.RECT()
            u.GetClientRect(hwnd, ctypes.byref(rc))
            found.append({"hwnd": hwnd, "title": title, "w": rc.right - rc.left, "h": rc.bottom - rc.top, "min": bool(u.IsIconic(hwnd))})
        return True

    cb = proto(each)
    u.EnumWindows.argtypes = [proto, ctypes.c_void_p]
    u.EnumWindows(cb, None)
    return max(found, key=lambda f: f["w"] * f["h"]) if found else None


def _grab_bgra(hwnd, max_w: int) -> tuple[bytes, int, int]:
    ctypes, wt, u, g = _api()
    rc = wt.RECT()
    u.GetClientRect(hwnd, ctypes.byref(rc))
    w, h = rc.right - rc.left, rc.bottom - rc.top
    tw, th = fit(w, h, max_w)
    win = u.GetDC(hwnd)
    if not win:
        raise ViewError("Factory IO 창을 읽지 못했습니다")
    full_dc = small_dc = full_bmp = small_bmp = None
    try:
        full_dc, small_dc = g.CreateCompatibleDC(win), g.CreateCompatibleDC(win)
        full_bmp, small_bmp = g.CreateCompatibleBitmap(win, w, h), g.CreateCompatibleBitmap(win, tw, th)
        g.SelectObject(full_dc, full_bmp)
        old_small = g.SelectObject(small_dc, small_bmp)
        g.SetStretchBltMode(small_dc, 4)                      # HALFTONE

        def read() -> bytes:
            head = struct.pack("<IiiHHIIiiII", 40, tw, -th, 1, 32, 0, 0, 0, 0, 0, 0)    # BITMAPINFOHEADER, 위에서 아래로
            info = ctypes.create_string_buffer(head, 40 + 12)
            buf = ctypes.create_string_buffer(tw * th * 4)
            if (tw, th) == (w, h):                            # 줄이지 않는다(빠르게 찍기) — 찍은 비트맵에서 바로 읽는다
                old_full = g.SelectObject(full_dc, old_small)     # GetDIBits는 DC에 잡혀 있지 않은 비트맵에서 읽어야 한다
                try:
                    if not g.GetDIBits(full_dc, full_bmp, 0, th, buf, info, 0):
                        raise ViewError("그림을 읽지 못했습니다 (GetDIBits)")
                finally:
                    g.SelectObject(full_dc, old_full)
                return buf.raw
            g.StretchBlt(small_dc, 0, 0, tw, th, full_dc, 0, 0, w, h, 0x00CC0020)       # SRCCOPY
            g.SelectObject(small_dc, old_small)
            try:
                if not g.GetDIBits(small_dc, small_bmp, 0, th, buf, info, 0):
                    raise ViewError("그림을 읽지 못했습니다 (GetDIBits)")
            finally:
                g.SelectObject(small_dc, small_bmp)
            return buf.raw

        ok = u.PrintWindow(hwnd, full_dc, 1 | 2)              # PW_CLIENTONLY | PW_RENDERFULLCONTENT
        data = read() if ok else b""
        if not ok or is_blank(data):                          # 못 찍었으면 화면에서 그 자리를 — 가려 있으면 가린 것이 찍힌다
            pt = wt.POINT(0, 0)
            u.ClientToScreen(hwnd, ctypes.byref(pt))
            scr = u.GetDC(None)
            try:
                g.BitBlt(full_dc, 0, 0, w, h, scr, pt.x, pt.y, 0x00CC0020)
            finally:
                u.ReleaseDC(None, scr)
            data = read()
        return data, tw, th
    finally:
        for obj in (full_bmp, small_bmp):
            if obj:
                g.DeleteObject(obj)
        for dc in (full_dc, small_dc):
            if dc:
                g.DeleteDC(dc)
        u.ReleaseDC(hwnd, win)


def grab(max_w: int = 960, pid: int | None = None, quality: int = 72) -> dict:
    """한 장 찍기 → {data(바이트), mime, w, h, title}. 안 되면 ViewError(사용자에게 보일 글)."""
    if not WINDOWS:
        raise ViewError("Factory IO 화면 보기는 Windows에서만 됩니다")
    win = find_window(pid) or (find_window(None) if pid else None)
    if not win:
        raise ViewError("Factory IO 창을 찾지 못했습니다 — Factory IO를 켜 두세요")
    if win["min"]:
        raise ViewError("Factory IO 창이 최소화돼 있습니다 — 창을 복원하세요(다른 창에 가려지는 것은 괜찮습니다)")
    bgra, w, h = _grab_bgra(win["hwnd"], int(max_w))
    data, mime = encode(bgra, w, h, quality)
    return {"data": data, "mime": mime, "w": w, "h": h, "title": win["title"], "cw": win["w"], "ch": win["h"]}   # cw·ch = 창의 진짜 크기(입력 전달 좌표)


# ---------------------------------------------------------------- 빠르게 찍기 (연속 영상용 — fiostream.py)
_WIN = {"at": 0.0, "pid": None, "win": None}


def window(pid: int | None = None, ttl: float = 2.0) -> dict | None:
    """Factory IO 창 — 찾기(EnumWindows)를 매 장마다 하지 않게 ttl초 기억한다. 크기·최소화 여부는 그동안 예전 값일 수 있다."""
    import time
    now = time.monotonic()
    if _WIN["win"] is None or _WIN["pid"] != pid or now - _WIN["at"] > ttl:
        _WIN.update(at=now, pid=pid, win=find_window(pid) or (find_window(None) if pid else None))
    return _WIN["win"]


def grab_fast(max_w: int = 960, pid: int | None = None, quality: int = 62) -> dict:
    """연속 영상 한 장: 창 전체를 한 번에 읽은 뒤 Pillow로 줄여 JPEG. Pillow가 없으면 grab과 같다.
    창이 목표의 두 배 넘게 크면(4K 창 → 1280) **정수배로 먼저 줄인다**(`Image.reduce` — 칸을 묶어 평균만 내 큰 그림에서 훨씬 싸다), 나머지만 BILINEAR."""
    if not WINDOWS:
        raise ViewError("Factory IO 화면 보기는 Windows에서만 됩니다")
    try:
        from PIL import Image
    except ImportError:
        return grab(max_w, pid, quality)
    win = window(pid)
    if not win:
        raise ViewError("Factory IO 창을 찾지 못했습니다 — Factory IO를 켜 두세요")
    if win["min"]:
        _WIN["win"] = None                                    # 복원했는지 다음에 다시 본다
        raise ViewError("Factory IO 창이 최소화돼 있습니다 — 창을 복원하세요(다른 창에 가려지는 것은 괜찮습니다)")
    try:
        bgra, w, h = _grab_bgra(win["hwnd"], 1 << 30)         # 줄이지 않고
    except ViewError:
        _WIN["win"] = None
        raise
    import io
    im = Image.frombuffer("RGB", (w, h), bgra, "raw", "BGRX", 0, 1)
    tw, th = fit(w, h, int(max_w))
    if (tw, th) != (w, h):
        k = w // tw
        if k >= 2:
            im = im.reduce(k)
        if im.size != (tw, th):
            im = im.resize((tw, th), Image.BILINEAR)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=quality)
    return {"data": out.getvalue(), "mime": "image/jpeg", "w": tw, "h": th, "title": win["title"], "cw": w, "ch": h}


def streaming_ok() -> bool:
    """연속 영상을 쓸 수 있는가(Windows + Pillow)"""
    if not WINDOWS:
        return False
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


# ---------------------------------------------------------------- 입력 전달 (실험)
# 작은 창에서 한 마우스 조작을 Factory IO 창에 창 메시지(PostMessage)로 보낸다 — 커서를 옮기지 않고 Factory IO를 앞으로 꺼내지도 않는다.
# Factory IO(Unity)가 이런 메시지를 받아 주는지는 PC에서 해 봐야 안다(게임 엔진은 장치를 직접 읽어 무시하기도 한다). 확인되면 여기 적을 것.
WM = {"move": 0x0200, "ldown": 0x0201, "lup": 0x0202, "rdown": 0x0204, "rup": 0x0205, "mdown": 0x0207, "mup": 0x0208, "wheel": 0x020A}
MK = {"l": 0x0001, "r": 0x0002, "m": 0x0010}
MAX_EVENTS = 200


def pack_events(events: list, cw: int, ch: int) -> list[tuple[str, int, int, int]]:
    """화면이 보낸 [{t, x, y, b, d}] → [(종류, x, y, 값)] — 좌표는 창 안으로 자르고, 모르는 것은 버린다.
    값 = 눌려 있는 단추(MK_*) 또는 휠 한 칸(±120의 배수)."""
    out = []
    for e in (events or [])[:MAX_EVENTS]:
        if not isinstance(e, dict) or e.get("t") not in WM:
            continue
        try:
            x = min(max(int(e.get("x", 0)), 0), max(cw - 1, 0))
            y = min(max(int(e.get("y", 0)), 0), max(ch - 1, 0))
            v = (int(e.get("d", 0)) if e["t"] == "wheel" else sum(MK[k] for k in str(e.get("b", "")) if k in MK))
        except (TypeError, ValueError):
            continue
        out.append((e["t"], x, y, max(-1200, min(1200, v)) if e["t"] == "wheel" else v))
    return out


def send_input(events: list, pid: int | None = None) -> int:
    """마우스 조작을 Factory IO 창에 보낸다 → 보낸 개수"""
    if not WINDOWS:
        raise ViewError("Factory IO 조작은 Windows에서만 됩니다")
    win = find_window(pid) or (find_window(None) if pid else None)
    if not win:
        raise ViewError("Factory IO 창을 찾지 못했습니다")
    ctypes, wt, u, _g = _api()
    u.PostMessageW.argtypes = [ctypes.c_void_p, wt.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
    u.PostMessageW.restype = wt.BOOL
    n = 0
    for kind, x, y, v in pack_events(events, win["w"], win["h"]):
        if kind == "wheel":                                   # 휠은 화면 좌표, 위쪽 워드에 굴린 양
            pt = wt.POINT(x, y)
            u.ClientToScreen(win["hwnd"], ctypes.byref(pt))
            wparam, lparam = (v & 0xFFFF) << 16, ((pt.y & 0xFFFF) << 16) | (pt.x & 0xFFFF)
        else:
            wparam, lparam = v, (y << 16) | x
        if u.PostMessageW(win["hwnd"], WM[kind], wparam, lparam):
            n += 1
    return n

