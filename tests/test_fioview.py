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
    assert llm.wire_images(msgs, "cli")[-1] == {"role": "user", "content": "질문"}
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
    state = {"filled": False}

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
        PrintWindow=_Fn(printw), EnumWindows=_Fn(enum))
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
