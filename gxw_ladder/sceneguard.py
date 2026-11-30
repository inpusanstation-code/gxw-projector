"""Factory IO 장면 파일(.factoryio)을 고치는 모든 길이 지나가는 문 — 거절 · 세션 백업 · 기록 · 되돌리기.

사용자의 장면을 앱이 묻지 않고 고친 일(다른 사람의 OPC 장면에 위 카메라 110대·Modbus 제어 태그)이 있어 만들었다(2026-11-30).
- `check(path)`  : Factory IO가 깔아 둔 기본 장면(Program Files·Real Games\\…\\Scenes)이거나 쓸 수 없는 파일이면 PermissionError.
- `before(path)` : check + 이 세션에서 그 파일을 처음 고칠 때 옆에 `<이름>.gxw-orig-날짜시각` 백업(앱을 켠 뒤 첫 고침 전의 모습).
- `record(path, what)` : 무엇을 고쳤는지 한 줄(JSON) — `configure(DATA)`가 정한 폴더의 scene_edits.log. 기록 폴더가 없으면 기록만 건너뛴다.
- `recent()` · `restore(id)` : 화면의 '최근 장면 고침' 목록과 [되돌리기](그 고침이 쓴 세션 백업으로 — 그 세션의 그 파일 고침이 모두 돌아간다).
- `actor(who)` : 누가 고치는지(user | auto | ai) — with 블록 안의 고침에 붙는다(스레드마다).
factoryio._swap · agenttools.move_parts/remove_part · fiorefresh.set_modbus_server_driver · 앱의 백업 되돌리기가 이것을 부른다."""
from __future__ import annotations

import json
import os
import shutil
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

_lock = threading.Lock()
_local = threading.local()
_session: dict[str, str] = {}                 # 정규화한 경로 → 이 세션의 백업 파일
_log_dir: Path | None = None
LOG_NAME = "scene_edits.log"
KEEP = 400                                    # 기록 줄 수 한도(넘으면 앞쪽을 버린다)

WHAT_KO = {
    "wire_controls": "제어 태그(실행·카메라) 잇기", "add_top_cameras": "설비 위 카메라 넣기", "add_area_cameras": "구역 카메라 넣기",
    "add_camera": "카메라 넣기", "remove_camera": "카메라 지우기", "move_camera": "카메라 옮기기", "make_reversible": "컨베이어를 양방향으로",
    "unwire_tags": "태그 떼기", "wire_tags": "태그 잇기", "add_parts": "설비 넣기", "add_emitter": "Emitter 넣기", "write_settings": "설비 설정 바꾸기",
    "move_parts": "설비 옮기기", "remove_part": "설비 빼기", "set_modbus_server_driver": "드라이버를 Modbus TCP/IP Server로", "restore": "백업으로 되돌림",
}


def configure(data_dir) -> None:
    """기록을 둘 폴더(앱의 data) — 앱이 켤 때 한 번"""
    global _log_dir
    _log_dir = Path(data_dir) if data_dir else None


def _key(p) -> str:
    return os.path.normcase(os.path.abspath(str(p)))


def is_stock(path) -> bool:
    """Factory IO가 깔아 둔 기본 장면(설치 폴더) — 앱은 고치지 않는다(복사본에만)"""
    k = _key(path).replace("/", "\\")
    pf = [os.environ.get(v, "") for v in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432")]
    in_pf = any(x and k.startswith(os.path.normcase(x).rstrip("\\") + "\\") for x in pf) or "\\program files" in k
    return in_pf and "real games" in k


def check(path) -> None:
    p = Path(path)
    if is_stock(p):
        raise PermissionError(f"Factory IO 기본 장면은 고치지 않습니다 — 내 장면 폴더에 사본을 만든 뒤 하세요 ({p.name})")
    if p.exists():
        if not os.access(p, os.W_OK):
            raise PermissionError(f"장면 파일에 쓸 수 없습니다(읽기 전용) — {p.name}")
    elif not os.access(p.parent if p.parent.exists() else Path.cwd(), os.W_OK):
        raise PermissionError(f"그 폴더에 쓸 수 없습니다 — {p.parent}")


@contextmanager
def actor(who: str):
    """with sceneguard.actor("auto"): … — 그 안에서 일어난 장면 고침에 누가 했는지 붙인다"""
    old = getattr(_local, "who", None)
    _local.who = who
    try:
        yield
    finally:
        _local.who = old


def who() -> str:
    return getattr(_local, "who", None) or "user"


def _what() -> str:
    """부른 쪽 함수 이름(밑줄로 시작하지 않는 첫 것) — factoryio의 _swap·_camera_edit 위의 add_top_cameras 같은"""
    f = sys._getframe(2)
    for _ in range(12):
        if f is None:
            break
        n = f.f_code.co_name
        if n in WHAT_KO:
            return n
        f = f.f_back
    return "edit"


def session_backup(path) -> str:
    return _session.get(_key(path), "")


def before(path) -> str:
    """고치기 직전: 거절할지 보고, 이 세션 첫 고침이면 백업 → 백업 경로(새 파일이면 '')"""
    p = Path(path)
    check(p)
    k = _key(p)
    with _lock:
        b = _session.get(k)
        if b and Path(b).is_file():
            return b
        if not p.is_file():
            return ""
        b = str(p.with_name(p.name + ".gxw-orig-" + time.strftime("%Y%m%d-%H%M%S")))
        shutil.copy2(p, b)
        _session[k] = b
        return b


def record(path, what: str | None = None, detail: str = "", backup: str | None = None) -> dict:
    p = Path(path)
    what = what or _what()
    e = {"id": f"{int(time.time() * 1000):x}{os.getpid() % 997:03d}", "t": time.strftime("%Y-%m-%d %H:%M:%S"), "path": str(p), "name": p.name,
         "what": what, "label": WHAT_KO.get(what, what), "who": who(), "backup": backup if backup is not None else session_backup(p), "detail": str(detail)[:300]}
    if _log_dir is None:
        return e
    if os.environ.get("PYTEST_CURRENT_TEST") and _key(_log_dir) == _key(Path(__file__).resolve().parent.parent / "data"):
        return e                                  # 시험 중에는 앱의 진짜 기록에 쓰지 않는다(시험이 고친 임시 장면이 목록에 섞이지 않게)
    try:
        _log_dir.mkdir(parents=True, exist_ok=True)
        f = _log_dir / LOG_NAME
        with _lock:
            lines = f.read_text(encoding="utf-8").splitlines() if f.is_file() else []
            lines = lines[-(KEEP - 1):] + [json.dumps(e, ensure_ascii=False)]
            f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        pass
    return e


def write_bytes(path, data: bytes, what: str | None = None, detail: str = "") -> dict:
    """장면 파일을 통째로 쓰는 길(agenttools 등) — before → 쓰기 → record"""
    before(path)
    Path(path).write_bytes(data)
    return record(path, what or _what(), detail)


def recent(limit: int = 50, path=None) -> list[dict]:
    if _log_dir is None:
        return []
    f = _log_dir / LOG_NAME
    try:
        lines = f.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for ln in reversed(lines):
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        if path and _key(e.get("path", "")) != _key(path):
            continue
        e["can_undo"] = bool(e.get("backup")) and Path(e["backup"]).is_file() and e.get("what") != "restore"
        out.append(e)
        if len(out) >= limit:
            break
    return out


def restore(entry_id: str) -> dict:
    """그 고침이 쓴 백업으로 장면 파일을 되돌린다(지금 모습은 '.gxw-orig-되돌리기 전-…'로 남긴다)"""
    e = next((x for x in recent(KEEP) if x.get("id") == entry_id), None)
    if not e:
        raise ValueError("그 기록을 찾지 못했습니다")
    b, p = Path(e.get("backup") or ""), Path(e["path"])
    if not e.get("backup") or not b.is_file():
        raise ValueError("그 고침의 백업 파일이 없습니다")
    check(p)
    keep = ""
    if p.is_file():
        keep = str(p.with_name(p.name + ".gxw-undo-" + time.strftime("%Y%m%d-%H%M%S")))
        shutil.copy2(p, keep)
    tmp = p.with_name(p.name + ".undotmp")
    shutil.copyfile(b, tmp)
    tmp.replace(p)
    r = record(p, "restore", f"{e.get('label')} ({e.get('t')}) 전으로", backup=keep)
    return {"path": str(p), "from": str(b), "kept": keep, "entry": r}
