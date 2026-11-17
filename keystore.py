"""API 키 보관 — 설정 파일(평문) 대신 Windows 자격 증명 관리자(keyring)에 저장한다.

키를 읽는 순서: 자격 증명 관리자(이 앱의 SERVICE 항목) → 환경변수.
설정 파일(data/settings.json)에는 키를 쓰지 않는다.
SERVICE는 앱마다 다르게 둔다 — 별개의 앱끼리 키를 공유하지 않는다(사용자가 원할 때만).
"""
import os

SERVICE = "gxw-ladder"
SECRETS = {"gemini_key": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
           "openai_key": ("OPENAI_API_KEY",),
           "anthropic_key": ("ANTHROPIC_API_KEY",),
           "openrouter_key": ("OPENROUTER_API_KEY",),
           "github_token": ("GXW_GITHUB_TOKEN", "GITHUB_TOKEN")}     # 업데이트용(gxw-projector Contents 읽기 전용)

try:
    import keyring
    from keyring.errors import PasswordDeleteError
except ImportError:          # run.bat으로 실행하면 설치됨
    keyring = None


class KeyStoreError(Exception):
    pass


def available():
    return keyring is not None


def stored(name, service=SERVICE):
    """자격 증명 관리자에 저장된 키만 (환경변수 제외)."""
    if keyring is None:
        return ""
    try:
        return keyring.get_password(service, name) or ""
    except Exception:
        return ""


def get(name):
    """(키, 출처) — 출처: 'keyring' | '환경변수 이름' | ''"""
    v = stored(name)
    if v:
        return v, "keyring"
    for e in SECRETS.get(name, ()):
        if os.environ.get(e):
            return os.environ[e], e
    return "", ""


def put(name, value):
    if name not in SECRETS:
        raise KeyStoreError(f"알 수 없는 키 이름: {name}")
    if keyring is None:
        raise KeyStoreError("keyring 패키지가 없어 키를 안전하게 저장할 수 없습니다 — run.bat으로 실행하세요 "
                            "(또는 환경변수 " + " / ".join(SECRETS.get(name, ())) + " 사용)")
    keyring.set_password(SERVICE, name, value.strip())


def delete(name):
    if keyring is None:
        return
    try:
        keyring.delete_password(SERVICE, name)
    except PasswordDeleteError:
        pass


def all_keys():
    """LLM 설정에 끼워 넣을 키들 (설정 파일에는 저장하지 않는다)"""
    return {name: get(name)[0] for name in SECRETS}


def status():
    """화면에 보여줄 상태 (키 값은 돌려주지 않음)."""
    out = {}
    for name in SECRETS:
        v, src = get(name)
        out[name] = {"set": bool(v), "source": src,
                     "masked": ("…" + v[-4:]) if len(v) > 12 else ("설정됨" if v else "")}
    return out


def migrate_plain(settings: dict):
    """예전 판이 설정 파일에 평문으로 남긴 키가 있으면 자격 증명 관리자로 옮기고 설정에서 지운다. 바뀌었으면 True"""
    moved = False
    for name in SECRETS:
        v = settings.pop(name, None)
        if v is None:
            continue
        moved = True
        if v and keyring is not None and not stored(name):
            put(name, v)
    return moved
