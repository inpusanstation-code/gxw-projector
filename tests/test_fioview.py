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
    if fioview.WINDOWS:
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
        if not fioview.WINDOWS:
            assert api._fio_shot() == [] and "Windows" in api.fio_view()["error"]      # 못 찍으면 그림 없이 그냥 간다
            api._settings.update(ai_vision=False)
            assert api._fio_shot() == []
    finally:
        api.shutdown()
