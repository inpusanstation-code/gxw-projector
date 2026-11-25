"""진짜 화면: Factory IO가 전체 화면이면 창마다 Alt+Enter를 3번까지(3초 간격) 누르고, 새로 켜진 창에는 다시 누른다 · 떼어도 전체 화면으로 되돌리지 않는다"""
import fioembed


class _U:
    def __init__(self, style):
        self.style = style

    def GetWindowLongPtrW(self, h, i):
        return self.style


def _embed(monkeypatch, wins, presses, clock):
    e = fioembed.Embed.__new__(fioembed.Embed)
    e._alt, e.error, e.get_pid, e.saved, e.hwnd = {}, "", (lambda: None), None, None
    monkeypatch.setattr(fioembed, "_u", lambda: (__import__("ctypes"), None, _U(0x80000000)))      # WS_POPUP만 = 전체 화면
    monkeypatch.setattr(fioembed.fioview, "find_window", lambda pid=None: {"hwnd": wins[0]})
    monkeypatch.setattr(fioembed.fioview, "send_key", lambda *a, **k: presses.append(wins[0]))
    monkeypatch.setattr(fioembed.time, "monotonic", lambda: clock[0])
    return e


def test_alt_enter_retries_per_window(monkeypatch):
    wins, presses, clock = [100], [], [10.0]
    e = _embed(monkeypatch, wins, presses, clock)
    for t in (10.0, 11.0, 13.5, 17.0, 21.0, 30.0):           # 3초 간격으로만, 3번까지
        clock[0] = t
        assert e._attach() is False
    assert presses == [100, 100, 100]
    assert "Alt+Enter" in e.error
    wins[0] = 200                                            # Factory IO가 다시 켜짐(새 창) → 다시 누른다
    clock[0] = 40.0
    e._attach()
    assert presses[-1] == 200
