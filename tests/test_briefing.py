"""발표 브리핑(briefing.py) — 가짜 AI: 부분마다 만들기 · 실패해도 계속 · 그 부분만 다시 · 겪은 척하지 않기 · 문서"""
import time

import pytest
from test_lesson import api  # noqa: F401 — 같은 준비

REPLY = {
    "프로젝트 소개.": {"title": "스마트 공장", "subtitle": "부제", "summary": ["하나"], "flow": [{"step": "투입", "what": "원료를 낸다"}], "say": "안녕하세요"},
    "사용한 설비": {"items": [{"name": "저울", "use": "무게", "why": "불량"}], "say": "설비"},
    "사용한 제어 기술": {"items": [{"name": "인터록", "use": "충돌 방지", "why": "부딪힌다"}], "say": "기술"},
    "어려웠던 점": {"items": [{"title": "집게가 놓친다", "kind": "actual", "where": "조립", "situation": "떨어진다", "cause": "빠르다", "solution": "감지를 기다린다", "lesson": "신호", "level": "학생"},
                          {"title": "<b>리셋</b>", "kind": "이상한값", "situation": "x", "cause": "y", "solution": "z"}], "say": "문제"},
    "프로젝트 결과 보고서": {"abstract": "요약이다 <&>", "process": "흐름이다", "conclusion": "결론이다"},
    "결과와 마무리": {"results": ["자동 입고"], "improve": ["더"], "qa": [{"q": "왜?", "a": "그래서"}], "say": "감사"},
}


class Fake:
    label = "가짜"

    def __init__(self, fail=""):
        self.calls, self.fail = [], fail

    def chat_json(self, system, user, **kw):
        self.calls.append(user)
        k = next(k for k in REPLY if k in user.split("[JSON")[0])
        if k == self.fail:
            raise RuntimeError("AI 오류")
        return REPLY[k]


def _wait(a):
    for _ in range(1500):
        j = a.briefing_poll()["job"]
        if j["state"] != "running":
            return j
        time.sleep(0.02)
    raise AssertionError("끝나지 않음")


def test_briefing_parts_and_redo(api, monkeypatch, tmp_path):  # noqa: F811
    import app
    import briefing
    monkeypatch.setattr(app, "DATA", tmp_path)
    f = Fake(fail="사용한 제어 기술")
    monkeypatch.setattr(api, "_llm", lambda: f)
    import docshots
    monkeypatch.setattr(docshots, "build", lambda *a: {"items": [], "dropped": []})
    assert not api.doc_export("slides", "html")["ok"]
    assert api.briefing_start({"minutes": 5})["ok"]
    d = _wait(api)["doc"]
    assert set(d["parts"]) == {"overview", "equipment", "problems", "closing", "report", "shots"} and "tech" in d["errors"]
    assert "5분" in f.calls[0] and "LD" in f.calls[0]                                # 실제 래더가 들어간다
    assert [x["kind"] for x in d["parts"]["problems"]["items"]] == ["expected"] * 2     # 기록이 없으면 '실제 겪음'이 될 수 없다
    f.fail = ""
    assert api.briefing_start({"only": "tech"})["ok"]
    d = _wait(api)["doc"]
    assert set(d["parts"]) == {p for p, _ in briefing.PARTS} and not d["errors"]
    assert api.briefing_info()["doc"]["parts"]["overview"]["title"] == "스마트 공장"     # 저장돼 있다
    h = briefing.to_html(d)
    assert "<h1>스마트 공장</h1>" in h and "&lt;b&gt;리셋" in h and "<b>리셋</b>" not in h and "발표 대본" in h and "Q. 왜?" in h


def test_real_problems_need_a_record(api, monkeypatch, tmp_path):  # noqa: F811
    import app
    import briefing
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(api, "_llm", lambda: Fake())
    briefing.worklog_add(api, "집게가 놓쳐요", "감지를 기다리게 고쳤습니다")
    assert "집게가 놓쳐요" in briefing.material(api)
    assert api.briefing_start({})["ok"]
    assert [x["kind"] for x in _wait(api)["doc"]["parts"]["problems"]["items"]] == ["actual", "expected"]


def test_empty_answer_is_an_error():
    import briefing
    with pytest.raises(ValueError):
        briefing.clean("equipment", {"items": []})


def test_report_docx_opens_and_has_everything(api):  # noqa: F811
    import io
    import zipfile
    from xml.dom import minidom

    import briefing
    import lesson
    import report
    parts = {p: briefing.clean(p, REPLY[k]) for p, k in (("overview", "프로젝트 소개."), ("equipment", "사용한 설비"), ("tech", "사용한 제어 기술"), ("problems", "어려웠던 점"), ("closing", "결과와 마무리"), ("report", "프로젝트 결과 보고서"))}
    z = zipfile.ZipFile(io.BytesIO(report.build({"title": "t", "parts": parts}, lesson.io_rows(api), [("PLC", "Q03")])))
    for n in z.namelist():
        minidom.parseString(z.read(n))                       # 모두 올바른 XML
    x = z.read("word/document.xml").decode("utf-8")
    for w in ("스마트 공장", "요약이다 &lt;&amp;&gt;", "저울", "인터록", "집게가 놓친다", "자동 입고", "결론이다", "Q03", "부록", "예상하고 대비한 문제"):
        assert w in x, w
    assert report.build({"title": "t", "parts": {"overview": parts["overview"]}})      # 일부만 있어도 만든다


def test_every_format(monkeypatch):
    import io
    import zipfile
    from xml.dom import minidom

    import briefing
    import docexport
    parts = {p: briefing.clean(p, REPLY[k]) for p, k in (("overview", "프로젝트 소개."), ("equipment", "사용한 설비"), ("problems", "어려웠던 점"), ("closing", "결과와 마무리"))}
    doc = {"title": "t", "parts": parts}
    les = {"title": "t", "sections": [{"title": "하는 일", "kind": "ai", "text": "글 <&>", "error": ""},
                                      {"title": "표", "kind": "table", "rows": [{"kind": "센서", "dev": "X0", "addr": 0, "name": "n"}], "text": ""}]}
    monkeypatch.setattr(docexport, "to_pdf", lambda page: b"%PDF" + page[:20])
    for kind, (_, _, fmts) in docexport.KINDS.items():
        for f in fmts:
            data = docexport.make(kind, f, les if kind == "lesson" else doc)
            if f in ("docx", "pptx"):
                z = zipfile.ZipFile(io.BytesIO(data))
                for n in z.namelist():
                    minidom.parseString(z.read(n))
            else:
                assert data.startswith(b"%PDF" if f == "pdf" else b"<!doctype html>")
    assert "글 &lt;&amp;&gt;" in docexport.make("lesson", "html", les).decode()


def test_pictures_only_where_they_belong_and_in_every_format(tmp_path, monkeypatch):
    """문서 그림: 아는 자리에 하나씩만 · 한도를 넘지 않게 · 모든 형식에 들어간다"""
    import io
    import zipfile

    import briefing
    import docexport
    import docshots
    import ladimg
    parts = {p: briefing.clean(p, REPLY[k]) for p, k in (("overview", "프로젝트 소개."), ("equipment", "사용한 설비"), ("problems", "어려웠던 점"), ("closing", "결과와 마무리"))}
    doc = {"title": "t", "parts": parts}
    grid = {"cols": 2, "rows": [{"cells": [{"t": "c", "op": "LDI", "args": ["X0"], "w": 1, "i": 0}, {"t": "h"}], "out": {"op": "OUT", "args": ["Y0"], "i": 1}}], "v": []}
    rungs = [{"b": {"step": 10, "first": 0, "grid": grid}, "t": "일"}]
    got = docshots.clean({"items": [{"slot": "problem:0", "kind": "ladder", "step": 10, "caption": "회로"}, {"slot": "problem:0", "kind": "fio", "machine": 3},      # 같은 자리 → 하나만
                                    {"slot": "flow", "kind": "ladder", "step": 999}, {"slot": "없는 자리", "kind": "fio", "machine": 3},
                                    {"slot": "equipment", "kind": "fio", "machine": 3, "caption": "설비"}, {"slot": "tech", "kind": "fio", "machine": 99}, "x"]}, doc, rungs, [{"i": 3}])
    assert [(x["slot"], x["kind"]) for x in got] == [("problem:0", "ladder"), ("equipment", "fio")]
    data, w, h = ladimg.png([rungs[0]["b"]], {"X0": "센서"})
    for x in got:
        (tmp_path / f"{x['id']}.png").write_bytes(data)
        x.update(file=f"{x['id']}.png", w=w, h=h)
    got.append({"id": "q", "slot": "flow", "kind": "fio", "choose": True, "caption": "아직"})                         # 안 고른 사진은 안 들어간다
    parts["shots"] = {"items": got, "dropped": []}
    figs = docshots.load(doc, tmp_path)
    assert set(figs) == {"problem:0", "equipment"}
    monkeypatch.setattr(docexport, "to_pdf", lambda page: page)
    for kind, f, part in (("report", "docx", "word/media/"), ("slides", "pptx", "ppt/media/")):
        z = zipfile.ZipFile(io.BytesIO(docexport.make(kind, f, doc, figs=figs)))
        assert sum(n.startswith(part) for n in z.namelist()) == 2
    assert docexport.make("report", "pdf", doc, figs=figs).count(b"<figure>") == 2
    assert docexport.make("slides", "html", doc, figs=figs).count(b"<figure>") == 2
    les = {"title": "t", "sections": [{"id": "factory", "title": "설비", "kind": "ai", "text": "글", "error": ""}]}
    assert docexport.make("lesson", "html", les, figs=figs).count(b"<figure>") == 1


def test_photo_is_dropped_when_nothing_looks_good(tmp_path, monkeypatch):
    import types

    import docshots
    from PIL import Image
    replies = []
    api = types.SimpleNamespace(_llm=lambda: types.SimpleNamespace(chat_json=lambda *a, **k: replies.pop(0)))
    tried = []
    monkeypatch.setattr(docshots, "angles", lambda api, lay, x, z, pitch, zoom, v=None: tried.append(pitch) or [Image.new("RGB", (300, 200))] * 4)
    lay = {"parts": [{"prefab": "StackerCrane", "x": 1, "z": 2, "names": ["c"], "kind": "io"}]}
    it = {"id": "a", "machine": 0, "caption": "크레인", "look": ""}
    replies[:] = [{"best": 0, "next": "higher", "seen": "벽"}, {"best": 0, "seen": "바닥"}]
    assert docshots.make_photo(api, tmp_path, it, lay, "설비") is False and "file" not in it and tried[1] > tried[0]      # 더 위에서 한 번 더 → 그래도 없으면 안 넣음
    replies[:] = [{"best": 3, "box": [0.1, 0.1, 0.9, 0.9], "seen": "크레인"}]
    assert docshots.make_photo(api, tmp_path, it, lay, "설비") and it["view"] == 3 and it["w"] == 240
    it2 = {"id": "b", "machine": 0, "caption": "크레인", "look": ""}
    replies[:] = [{"best": 1, "seen": "못 봄"}]
    assert docshots.make_photo(api, tmp_path, it2, lay, "설비") and it2["choose"] and "file" not in it2                   # 그림을 못 보는 AI가 찍어서 고르지 않게


def test_save_waits_while_someone_reads_the_file(api, monkeypatch, tmp_path):  # noqa: F811
    """읽는 쪽이 파일을 쥐고 있어도(Windows) 조금 기다려 저장한다 — 사용자 화면: [WinError 5] 액세스가 거부되었습니다"""
    import json
    import threading
    import time
    f = tmp_path / "한글.json"
    f.write_text("{}", encoding="utf-8")
    h = open(f, encoding="utf-8")
    threading.Thread(target=lambda: (time.sleep(0.5), h.close())).start()
    api._briefing_save({"a": 1}, f)
    assert json.loads(f.read_text(encoding="utf-8")) == {"a": 1} and [p.name for p in tmp_path.iterdir() if p.suffix == ".tmp"] == []
