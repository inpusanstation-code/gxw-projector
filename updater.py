"""GitHub에서 업데이트 받기 (Hearth Mobile의 🔔 업데이트와 같은 생각, 데스크톱판).

- 확인: 저장소 main의 마지막 커밋이 지금 깔린 것과 다르면 '새 버전'. 바뀐 파일을 보고
  화면(web/)만 바뀌었으면 'web'(창만 다시 읽으면 됨), 파이썬·의존성이 바뀌었으면 'app'(다시 시작).
- 받기: 앱 폴더가 git 클론이면 `git pull --ff-only`(사용자 git 인증), 아니면 토큰으로 zip을 받아 덮어쓴다.
  data/(설정·편집본·매핑·배운 코드)·.venv/·.git/은 건드리지 않는다. 고친 파일이 있으면(git) 덮어쓰지 않는다.
- 비공개 저장소라 읽기 전용 GitHub 토큰(이 저장소 Contents 읽기)이 필요하다 → 자격 증명 관리자(keystore 'github_token').
"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

import requests

REPO = "inpusanstation-code/gxw-projector"
BRANCH = "main"
API = f"https://api.github.com/repos/{REPO}"
KEEP = {"data", ".venv", ".git", "__pycache__", ".pytest_cache"}       # 업데이트가 건드리지 않는 맨 위 폴더
WEB_ONLY = ("web/", "README.md", "CLAUDE.md", "tests/", "examples/", "tools/")   # 이것만 바뀌면 다시 시작 없이 화면만 다시 읽기
DEPS = ("pyproject.toml", "uv.lock", "run.bat")


class UpdateError(Exception):
    pass


class Updater:
    def __init__(self, base: Path, data: Path, get_token):
        self.base, self.data = Path(base), Path(data)
        self.get_token = get_token
        self.state_file = self.data / "update.json"
        self._lock = threading.Lock()
        self.busy = False

    # ------------------------------------------------------------ 상태
    def _state(self) -> dict:
        try:
            return json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self, **patch) -> dict:
        s = {**self._state(), **patch}
        self.data.mkdir(parents=True, exist_ok=True)
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.state_file)
        return s

    def is_git(self) -> bool:
        return (self.base / ".git").exists() and shutil.which("git") is not None

    def _git(self, *args, timeout=60) -> str:
        r = subprocess.run(["git", "-C", str(self.base), *args], capture_output=True, text=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            raise UpdateError((r.stderr or r.stdout).strip()[:400] or f"git {args[0]} 실패")
        return r.stdout.strip()

    def current(self) -> str:
        """지금 깔린 커밋 (모르면 '')"""
        if self.is_git():
            try:
                return self._git("rev-parse", "HEAD")
            except UpdateError:
                pass
        return self._state().get("sha", "")

    # ------------------------------------------------------------ GitHub
    def _headers(self, accept="application/vnd.github+json") -> dict:
        h = {"Accept": accept, "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "GXW-Ladder"}
        tok = (self.get_token() or "").strip()
        if tok:
            h["Authorization"] = f"Bearer {tok}"
        return h

    def _get(self, url, accept="application/vnd.github+json", **kw):
        try:
            r = requests.get(url, headers=self._headers(accept), timeout=kw.pop("timeout", 20), **kw)
        except requests.RequestException as e:
            raise UpdateError(f"GitHub에 닿지 못했습니다 — 인터넷 연결을 확인하세요 ({type(e).__name__})")
        if r.status_code in (401, 403, 404):
            if not self.get_token():
                raise UpdateError("GitHub 토큰을 넣어야 업데이트를 받을 수 있습니다(비공개 저장소) — ⚙ 설정 → 업데이트")
            if r.status_code == 403 and r.headers.get("X-RateLimit-Remaining") == "0":
                raise UpdateError("GitHub 요청 한도에 걸렸습니다 — 잠시 뒤 다시 확인합니다")
            raise UpdateError(f"GitHub에서 읽지 못했습니다({r.status_code}) — 토큰이 맞는지, gxw-projector 읽기 권한이 있는지 확인하세요")
        if r.status_code >= 400:
            raise UpdateError(f"GitHub 응답 오류 {r.status_code}")
        return r

    def check(self) -> dict:
        """확인만 한다. {current, latest, available, kind web|app, deps, commits[], files n, checked, error}"""
        out = {"checked": int(time.time()), "mode": "git" if self.is_git() else "zip"}
        try:
            cur = self.current()
            head = self._get(f"{API}/commits/{BRANCH}").json()
            latest = head["sha"]
            out.update(current=cur[:7], latest=latest[:7], available=bool(latest != cur),
                       date=head["commit"]["committer"]["date"],
                       msg=head["commit"]["message"].splitlines()[0])
            if latest != cur:
                files, commits = [], []
                if cur:
                    try:
                        cmp = self._get(f"{API}/compare/{cur}...{latest}").json()
                        files = [f["filename"] for f in cmp.get("files", [])]
                        commits = [{"sha": c["sha"][:7], "msg": c["commit"]["message"].splitlines()[0],
                                    "date": c["commit"]["committer"]["date"]} for c in cmp.get("commits", [])][-30:]
                        if cmp.get("status") in ("diverged", "behind"):
                            out["note"] = "이 PC의 판이 저장소보다 앞서 있거나 갈라졌습니다"
                    except UpdateError:
                        files = []
                if not commits:
                    commits = [{"sha": latest[:7], "msg": out["msg"], "date": out["date"]}]
                web_only = bool(files) and all(f.startswith(WEB_ONLY) for f in files)
                out.update(kind="web" if web_only else "app", deps=any(f in DEPS for f in files) or not files,
                           commits=list(reversed(commits)), files=len(files))
                if not cur:
                    out["note"] = "설치된 판을 몰라서(처음 업데이트) 전체를 받습니다"
            self._save(last_check=out["checked"], latest=latest, last_error="")
        except UpdateError as e:
            out["error"] = str(e)
            self._save(last_check=out["checked"], last_error=str(e))
        except (KeyError, ValueError) as e:
            out["error"] = f"GitHub 응답을 읽지 못했습니다: {e}"
        return out

    # ------------------------------------------------------------ 적용
    def apply(self, progress=lambda msg: None) -> dict:
        """새 버전을 받아 앱 폴더에 넣는다. {ok, sha, kind, deps, restart}"""
        with self._lock:
            if self.busy:
                raise UpdateError("이미 업데이트하는 중입니다")
            self.busy = True
        try:
            info = self.check()
            if info.get("error"):
                raise UpdateError(info["error"])
            if not info.get("available"):
                return {"ok": True, "nothing": True}
            if self.is_git():
                sha = self._apply_git(progress)
            else:
                sha = self._apply_zip(progress)
            self._save(sha=sha, applied=int(time.time()))
            return {"ok": True, "sha": sha[:7], "kind": info.get("kind", "app"), "deps": info.get("deps", True),
                    "restart": info.get("kind") != "web"}
        finally:
            self.busy = False

    def _apply_git(self, progress) -> str:
        progress("고친 파일이 있는지 보는 중…")
        dirty = [l for l in self._git("status", "--porcelain", "--untracked-files=no").splitlines() if l.strip()]
        if dirty:
            raise UpdateError("이 PC에서 고친 파일이 있어 덮어쓰지 않았습니다: " + ", ".join(l[3:] for l in dirty[:5])
                              + " — 되돌리거나(git checkout -- 파일) 따로 커밋한 뒤 다시 하세요")
        progress("git으로 받는 중…")
        try:
            self._git("fetch", "origin", BRANCH, timeout=180)
        except UpdateError as e:
            if self.get_token():              # git 인증이 없으면 토큰 zip으로
                progress("git 인증이 없어 토큰으로 받습니다…")
                return self._apply_zip(progress)
            raise UpdateError(f"git으로 받지 못했습니다: {e}")
        branch = self._git("rev-parse", "--abbrev-ref", "HEAD")
        if branch != BRANCH:
            raise UpdateError(f"지금 '{branch}' 브랜치입니다 — {BRANCH}로 바꾼 뒤 업데이트하세요(git checkout {BRANCH})")
        self._git("merge", "--ff-only", f"origin/{BRANCH}")
        return self._git("rev-parse", "HEAD")

    def _apply_zip(self, progress) -> str:
        progress("새 버전을 받는 중…")
        latest = self._get(f"{API}/commits/{BRANCH}").json()["sha"]
        r = self._get(f"{API}/zipball/{latest}", accept="application/vnd.github+json", timeout=120)
        try:
            zf = zipfile.ZipFile(io.BytesIO(r.content))
        except zipfile.BadZipFile:
            raise UpdateError("받은 파일이 zip이 아닙니다")
        names = [n for n in zf.namelist() if not n.endswith("/")]
        if not names:
            raise UpdateError("받은 zip이 비었습니다")
        root = names[0].split("/")[0] + "/"
        progress("파일을 바꾸는 중…")
        with tempfile.TemporaryDirectory(prefix="gxw_upd_") as tmp:
            tmpd = Path(tmp)
            new_files = []
            for n in names:
                rel = n[len(root):] if n.startswith(root) else n
                if not rel or rel.split("/")[0] in KEEP:
                    continue
                dest = (tmpd / rel).resolve()
                if tmpd.resolve() not in dest.parents:
                    raise UpdateError(f"이상한 경로가 들어 있어 멈췄습니다: {rel}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(zf.read(n))
                new_files.append(rel)
            if "app.py" not in new_files:
                raise UpdateError("받은 파일에 app.py가 없습니다 — 저장소가 맞는지 확인하세요")
            # 바꾸기: 새 파일을 덮고, 예전 판에만 있던 파일은 지운다(지난 업데이트 목록 기준)
            old = set(self._state().get("files", []))
            for rel in new_files:
                dst = self.base / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                part = dst.with_name(dst.name + ".updpart")
                shutil.copyfile(tmpd / rel, part)
                os.replace(part, dst)
            for rel in old - set(new_files):
                p = self.base / rel
                if p.is_file() and rel.split("/")[0] not in KEEP:
                    try:
                        p.unlink()
                    except OSError:
                        pass
        self._save(files=sorted(new_files))
        return latest

    # ------------------------------------------------------------ 다시 시작
    def restart_command(self, deps: bool) -> list[str]:
        """Windows: start.vbs(창 없이 run.bat --hidden → uv sync → pythonw app.py). 없으면 지금 파이썬으로 app.py"""
        vbs, bat = self.base / "start.vbs", self.base / "run.bat"
        if sys.platform == "win32" and vbs.exists():          # 창 없이 (run.bat --hidden: uv sync 후 pythonw)
            return ["wscript.exe", "//nologo", str(vbs)]
        if sys.platform == "win32" and bat.exists():
            return ["cmd", "/c", str(bat), "--hidden"]
        return [sys.executable, str(self.base / "app.py")]

    def relaunch(self, deps: bool = True) -> None:
        cmd = self.restart_command(deps)
        flags = (getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                 | getattr(subprocess, "CREATE_NO_WINDOW", 0))
        subprocess.Popen(cmd, cwd=str(self.base), creationflags=flags, close_fds=True)
