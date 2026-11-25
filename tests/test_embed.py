"""Factory IO 진짜 창 붙이기(fioembed.py) · 진짜 마우스 카메라 도구 — Windows 창이 없는 곳에서는 모양만 본다"""
import agenttools
import fioembed


def test_embed_rect_rules_and_tool_is_registered(tmp_path, monkeypatch):
    monkeypatch.setattr(fioembed.Embed, "_loop", lambda self: None)          # 창을 건드리는 고리는 돌리지 않는다
    e = fioembed.Embed(tmp_path / "s.json", app_hwnd=1)
    e.set_rect([10, 20, 900, 500])
    assert e.rect == (10, 20, 900, 500) and e.view() == {"on": True, "attached": False, "shown": False, "error": ""}
    e.set_rect([0, 0, 100, 80])                                              # 너무 작으면 숨김
    assert e.rect is None
    e.set_rect(None)
    assert e.rect is None
    assert fioembed.recover(tmp_path / "none.json") is False                 # 붙여 둔 채 꺼진 적이 없으면 아무 일도 없다
    names = [t[0] for t in agenttools.AGENT_TOOLS]
    assert "gxw_camera_mouse" in names and fioembed.FRAME & fioembed.WS_CAPTION
