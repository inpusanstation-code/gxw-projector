"""단계 막대의 뒤쪽: 완성 뒤 설명서(가짜 AI) · 장면 파일은 래더로 열지 않는다 · 한 번에 연결(서버 없음)"""
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIO5 = ROOT / "examples" / "factoryIO5.gxw"


class FakeLLM:
    label = "가짜"

    def __init__(self, fail=()):
        self.calls, self.fail = [], set(fail)

    def chat(self, system, user, **kw):
        self.calls.append(user)
        for sid in self.fail:
            import prompts
            if prompts.LESSON_TASKS[sid][:40] in user:
                raise RuntimeError("AI 오류")
        return f"글 {len(self.calls)}"


@pytest.fixture
def api(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    monkeypatch.setattr(app, "LESSONS", tmp_path / "lessons")
    a = app.Api()
    a._mcp.file = tmp_path / "mcp.json"
    assert a.open_project(str(FIO5))["ok"]
    yield a
    a.shutdown()


def _wait(api):
    for _ in range(1500):                                # 상황 글을 모을 때 Factory IO를 찾아보느라 절마다 1~2초 걸릴 수 있다(꺼져 있을 때)
        j = api.lesson_poll()["job"]
        if j["state"] != "running":
            return j
        time.sleep(0.02)
    raise AssertionError("설명서 만들기가 끝나지 않음")


def test_lesson_makes_every_section_saves_and_redoes_one(api, monkeypatch):
    import lesson
    fake = FakeLLM(fail=["link"])
    monkeypatch.setattr(api, "_llm", lambda: fake)
    blank = api.lesson_info()["doc"]
    assert [s["id"] for s in blank["sections"]] == [s[0] for s in lesson.SECTIONS]
    io = next(s for s in blank["sections"] if s["id"] == "io")
    assert io["rows"] and all(r["dev"] and r["kind"] for r in io["rows"])          # 표는 AI 없이 매핑에서
    assert api.lesson_start()["ok"]
    j = _wait(api)
    secs = {s["id"]: s for s in j["doc"]["sections"]}
    assert j["state"] == "done" and secs["goal"]["text"] and secs["quiz"]["text"]
    assert secs["link"]["error"] and not secs["link"]["text"]                         # 한 절이 실패해도 나머지는 만든다
    assert "[프로젝트]" in fake.calls[0]                                               # 실제 상황 글이 들어간다
    saved = api.lesson_info()["doc"]                                                  # 저장돼 다시 열어도 그대로
    assert saved["at"] and {s["id"]: s["text"] for s in saved["sections"]}["goal"] == secs["goal"]["text"]
    fake.fail = set()
    n = len(fake.calls)
    assert api.lesson_start("link")["ok"]                                             # 그 절만 다시
    j = _wait(api)
    secs2 = {s["id"]: s for s in j["doc"]["sections"]}
    assert len(fake.calls) == n + 1 and secs2["link"]["text"] and secs2["goal"]["text"] == secs["goal"]["text"]
    html = lesson.to_html(j["doc"])
    assert "<table>" in html and secs2["link"]["text"] in html


def test_scene_file_is_never_read_as_a_ladder(api, tmp_path):
    import gxw_ladder
    sc = tmp_path / "a.factoryio"
    sc.write_bytes(b"\xef\xbb\xbf<Factoryio Type=\"MySavedScene\">\r\n<Camera>\r\n</Camera>\r\n</Factoryio>")
    with pytest.raises(ValueError):
        gxw_ladder.load_any(sc)
    r = api.open_project(str(sc))
    assert r["ok"] and r.get("scene") and "project" not in r                         # 래더 만들기 창으로 보낸다
    assert all(not x["path"].lower().endswith(".factoryio") for x in api._settings.get()["recent"])
    xml = tmp_path / "b.txt"                                                          # 이름만 바꾼 XML도
    xml.write_text("<?xml version='1.0'?>\n<x/>", encoding="utf-8")
    assert not api.open_project(str(xml))["ok"]
    il = tmp_path / "c.txt"
    il.write_text("LD X0\nOUT Y20\n", encoding="utf-8")
    assert api.open_project(str(il))["ok"]


def test_link_auto_reports_each_step_even_without_factory_io(api):
    r = api.link_auto("modbus")
    assert r["ok"] and [s["what"] for s in r["steps"]][:3] == ["Factory IO 찾기", "I/O 자동 할당", "Modbus 연결"]
    assert r["all"] == all(s["ok"] for s in r["steps"])
    assert all(s["ok"] or s["note"] for s in r["steps"])                              # 안 된 것은 무엇을 할지 알려 준다(이 PC에 Modbus 서버가 떠 있으면 연결된다)
    api.fio_disconnect()
    assert api._settings.get()["open_autoconnect"] == "modbus"


def test_link_auto_wires_control_tags_then_asks_to_reopen(api, tmp_path, monkeypatch):
    """제어 태그(실행·카메라)가 안 이어진 장면이면 이어 주고, Factory IO가 다시 열어야 한다고 알린다 — 연결은 그 뒤(화면의 새로 고침)"""
    sc = tmp_path / "s.factoryio"
    sc.write_text("<x/>", encoding="utf-8")
    api._rt.mapping["scene"] = str(sc)
    monkeypatch.setattr(api, "auto_setup_plan", lambda *a, **k: {"ok": True, "plan": {"role": "tcp_client"}, "diff": {"mapping": [], "names": [], "settings": []},
                                                                 "found": {"factoryio": {"running": True, "server": {"host": "127.0.0.1", "port": 502}, "scene": "s", "guess": False}}})
    monkeypatch.setattr(api, "auto_setup_apply", lambda *a, **k: {"ok": True})
    calls = []
    monkeypatch.setattr(api, "scene_wire_controls", lambda p, auto=False: calls.append(p) or {"ok": True, "added": ["Run", "Camera Position"]})
    r = api.link_auto("modbus")
    assert r["ok"] and r["need_reopen"] and r["scene"] == str(sc) and calls == [str(sc)]
    assert r["steps"][-1]["what"].startswith("제어 태그") and r["steps"][-1]["ok"]
    assert not any(s["what"] == "Modbus 연결" for s in r["steps"])                    # 다시 연 뒤에 연결한다


def test_press_start_needs_a_design(api):
    assert not api.qa_press_start()["ok"]                                            # 설계가 없는 프로젝트 — 시작 버튼을 모른다
