"""다른 이름으로 저장: 지금 래더(편집본 포함) + I/O 매핑·이어진 장면을 새 파일로 옮기고 그 파일로 다시 연다 — 원래 파일은 그대로"""
import json

import pytest


def test_save_as_copies_program_and_mapping_and_reopens(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    api = app.Api()
    api._mcp.file = tmp_path / "mcp.json"
    out = tmp_path / "elsewhere" / "Copy.txt"

    class Win:
        def create_file_dialog(self, *a, **k):
            from webview.util import parse_file_type   # 진짜 pywebview처럼 형식 이름을 검사
            for t in k.get("file_types") or ():
                parse_file_type(t)
            return [str(out)]
    api._window = Win()
    try:
        assert api.new_project("Line", "LD X0\nOUT Y20\n", None, {"Y20": "벨트"})["ok"]
        src = api._loaded.path
        assert api.apply_il("LD X0\nAND X1\nOUT Y20\n")["ok"]             # 고친 래더(편집본)
        r = api.save_as()
        assert r["ok"] and r["saved_as"] == str(out) and api._loaded.path == str(out)
        assert "AND X1" in out.read_text(encoding="utf-8")                   # 고친 그대로
        assert "AND X1" not in open(src, encoding="utf-8").read()            # 원래 파일은 그대로
        m = json.loads(api._map_file(api._loaded).read_text(encoding="utf-8"))
        assert m["names"]["Y20"] == "벨트"                                   # 이름·매핑도 같이
    finally:
        api.shutdown() if hasattr(api, "shutdown") else None
