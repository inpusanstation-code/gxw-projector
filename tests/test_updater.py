"""업데이트: GitHub API는 가짜로, git 저장소·zip은 진짜로 만들어 시험한다."""
import io
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import updater  # noqa: E402


class FakeResp:
    def __init__(self, data=None, content=b""):
        self._data, self.content = data, content

    def json(self):
        return self._data


def fake_github(monkeypatch, up: updater.Updater, head_sha: str, files=(), zip_bytes=b"", commits=None):
    def _get(url, accept="", **kw):
        if url.endswith(f"/commits/{updater.BRANCH}"):
            return FakeResp({"sha": head_sha, "commit": {"message": "새 기능\n\n본문", "committer": {"date": "2026-11-18T00:00:00Z"}}})
        if "/compare/" in url:
            return FakeResp({"status": "ahead", "files": [{"filename": f} for f in files],
                             "commits": commits or [{"sha": head_sha, "commit": {"message": "새 기능", "committer": {"date": "2026-11-18"}}}]})
        if "/zipball/" in url:
            return FakeResp(content=zip_bytes)
        raise AssertionError(url)
    monkeypatch.setattr(up, "_get", _get)


def make_zip(files: dict, root="inpusanstation-code-gxw-projector-abc123/") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, body in files.items():
            z.writestr(root + name, body)
    return buf.getvalue()


def test_check_classifies_web_only_and_app(tmp_path, monkeypatch):
    up = updater.Updater(tmp_path, tmp_path / "data", lambda: "tok")
    up._save(sha="a" * 40)
    fake_github(monkeypatch, up, "b" * 40, files=["web/app.js", "web/app.css"])
    i = up.check()
    assert i["available"] and i["kind"] == "web" and not i["deps"] and i["commits"][0]["msg"] == "새 기능"
    fake_github(monkeypatch, up, "b" * 40, files=["web/app.js", "gxw_ladder/plc.py", "pyproject.toml"])
    i = up.check()
    assert i["kind"] == "app" and i["deps"]
    fake_github(monkeypatch, up, "a" * 40)
    assert up.check()["available"] is False


def test_zip_update_keeps_data_and_removes_old_files(tmp_path, monkeypatch):
    base = tmp_path / "app"
    (base / "data").mkdir(parents=True)
    (base / "data" / "settings.json").write_text('{"keep": 1}')
    (base / "app.py").write_text("old")
    (base / "old_only.py").write_text("x")
    up = updater.Updater(base, base / "data", lambda: "tok")
    up._save(sha="a" * 40, files=["app.py", "old_only.py"])
    z = make_zip({"app.py": "new", "web/app.js": "js", "data/settings.json": "OVERWRITE!"})
    fake_github(monkeypatch, up, "c" * 40, files=["app.py"], zip_bytes=z)
    res = up.apply()
    assert res["ok"] and res["restart"] and res["sha"] == "c" * 7
    assert (base / "app.py").read_text() == "new" and (base / "web/app.js").read_text() == "js"
    assert json.loads((base / "data/settings.json").read_text()) == {"keep": 1}      # data/는 그대로
    assert not (base / "old_only.py").exists()
    assert up.current() == "c" * 40


def test_zip_rejects_path_escape(tmp_path, monkeypatch):
    base = tmp_path / "app"
    base.mkdir()
    up = updater.Updater(base, base / "data", lambda: "tok")
    z = make_zip({"app.py": "x", "../evil.txt": "bad"})
    fake_github(monkeypatch, up, "d" * 40, zip_bytes=z)
    with pytest.raises(updater.UpdateError):
        up.apply()
    assert not (tmp_path / "evil.txt").exists()


def git(*a, cwd):
    subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True)


@pytest.mark.skipif(shutil.which("git") is None, reason="git 없음")       # git이 아예 없는 PC에서도 다른 시험은 돌게
def test_git_update_fast_forward_and_dirty_guard(tmp_path, monkeypatch):
    remote = tmp_path / "remote"
    remote.mkdir()
    git("init", "-q", "-b", "main", cwd=remote)
    git("config", "user.email", "t@t", cwd=remote)
    git("config", "user.name", "t", cwd=remote)
    (remote / "app.py").write_text("v1")
    git("add", ".", cwd=remote)
    git("commit", "-qm", "v1", cwd=remote)
    local = tmp_path / "local"
    git("clone", "-q", str(remote), str(local), cwd=tmp_path)
    (remote / "app.py").write_text("v2")
    git("commit", "-qam", "v2", cwd=remote)
    new_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=remote, capture_output=True, text=True).stdout.strip()

    up = updater.Updater(local, local / "data", lambda: "")
    assert up.is_git()
    fake_github(monkeypatch, up, new_sha, files=["app.py"])
    (local / "app.py").write_text("고친 것")                     # 이 PC에서 고친 파일 → 덮어쓰지 않음
    with pytest.raises(updater.UpdateError, match="고친 파일"):
        up.apply()
    git("checkout", "--", "app.py", cwd=local)
    res = up.apply()
    assert res["ok"] and (local / "app.py").read_text() == "v2" and up.current() == new_sha


def test_no_token_message(tmp_path, monkeypatch):
    up = updater.Updater(tmp_path, tmp_path / "data", lambda: "")

    class R:
        status_code = 404
        headers = {}
    monkeypatch.setattr(updater.requests, "get", lambda *a, **k: R())
    i = up.check()
    assert "토큰" in i["error"]
