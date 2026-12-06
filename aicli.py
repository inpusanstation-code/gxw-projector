"""구독 플랜으로 AI 쓰기 — 각 회사의 공식 명령줄 도구(CLI)에 로그인해 두고 앱이 그 도구를 불러 답을 받는다.

API 키 없이 사용자의 구독(Claude Pro/Max · ChatGPT Plus/Pro · Google 계정)으로 돈다. 쓴 만큼 그 플랜의 사용 한도에서 빠진다.
  claude  — Claude Code   `claude -p` (글은 표준 입력, --tools "" 로 도구 끔, --system-prompt 로 Claude Code 기본 지시를 바꿈)
  codex   — OpenAI Codex  `codex exec -` (글은 표준 입력, 읽기 전용 샌드박스, -o 파일에 마지막 답)
  gemini  — Gemini CLI    `gemini -p "…"` (표준 입력 글 뒤에 -p 글이 붙는다)
옵션은 각 도구의 도움말·설명서로 확인한 것만 쓴다. 명령줄 인자에는 고정된 짧은 글만 넣고(Windows .cmd 중계 파일의 따옴표 문제),
질문·지시는 모두 표준 입력으로 보낸다. 창 없는 앱(pythonw)에서 콘솔 창이 번쩍이지 않게 CREATE_NO_WINDOW로 띄운다.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = {
    "claude": {"name": "Claude Code", "plan": "Claude Pro · Max", "exe": "claude",
               "install": "npm install -g @anthropic-ai/claude-code", "login": ["/login"],
               "login_note": "창이 열리면 /login 을 치고 브라우저에서 Claude 계정으로 로그인한 뒤 창을 닫으세요."},
    "codex": {"name": "OpenAI Codex", "plan": "ChatGPT Plus · Pro", "exe": "codex",
              "install": "npm install -g @openai/codex", "login": ["login"],
              "login_note": "브라우저가 열리면 'Sign in with ChatGPT'로 로그인하세요. 끝나면 창을 닫아도 됩니다."},
    "gemini": {"name": "Gemini CLI", "plan": "Google 계정 (무료 한도 · Google AI Pro)", "exe": "gemini",
               "install": "npm install -g @google/gemini-cli", "login": [],
               "login_note": "처음 켜면 로그인 방법을 묻습니다 — 'Sign in with Google'을 골라 브라우저에서 로그인한 뒤 창을 닫으세요."},
}
# 화면에서 고를 수 있는 모델(사용자: "유저가 어떤 모델로 돌릴 건지도 선택하게") — 도구의 도움말에서 확인한 이름만. "" = 도구가 고르는 기본.
# Claude Code: `claude --help`의 --model "alias for the latest model (e.g. 'fable', 'opus', or 'sonnet') or a model's full name"(2.1.x).
# Codex·Gemini CLI는 이 PC에 없어 이름을 확인하지 못했다 — 기본 또는 직접 입력.
MODELS = {
    "claude": [("", "기본 — 도구가 고르는 모델"), ("fable", "Fable (최신)"), ("opus", "Opus (최신)"), ("sonnet", "Sonnet (최신)")],
    "codex": [("", "기본 — 도구가 고르는 모델")],
    "gemini": [("", "기본 — 도구가 고르는 모델")],
}
LAST_MODEL: dict = {}                                        # 도구 → 마지막으로 실제 답한 모델의 정식 이름(도구가 알려 준 것 — 'claude-fable-5-2')
_SYSTEM_ARG = "You are an assistant inside the GXW Projector desktop app. Follow the instructions in the user message exactly and reply with text only."
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW
_NEW_CONSOLE = 0x00000010 if os.name == "nt" else 0         # CREATE_NEW_CONSOLE


class CliError(Exception):
    pass


def find(tool):
    """도구 실행 파일 경로(없으면 None). npm 전역 설치 폴더가 PATH에 없을 때도 찾아본다"""
    exe = TOOLS[tool]["exe"]
    p = shutil.which(exe)
    if p:
        return p
    extra = []
    if os.name == "nt":
        ad, la, home = os.environ.get("APPDATA", ""), os.environ.get("LOCALAPPDATA", ""), Path.home()
        extra = [Path(ad) / "npm", Path(la) / "Programs" / "claude", home / ".local" / "bin", home / ".claude" / "local"]
    else:
        extra = [Path.home() / ".local" / "bin", Path.home() / ".claude" / "local", Path("/usr/local/bin")]
    for d in extra:
        p = shutil.which(exe, path=str(d))
        if p:
            return p
    return None


def status():
    """화면에 보일 도구별 상태: 설치됐는지·경로·설치 명령·로그인 안내"""
    return {k: {"name": t["name"], "plan": t["plan"], "path": find(k), "install": t["install"], "login_note": t["login_note"],
                "models": [{"id": i, "label": lb} for i, lb in MODELS.get(k, [])], "last_model": LAST_MODEL.get(k, "")}
            for k, t in TOOLS.items()}


def login_state(tool):
    """그 도구에 로그인돼 있는가 → {known, logged_in, plan, method}. AI를 부르지 않고 도구의 상태 명령으로만 본다(0.5초쯤).
    Claude Code는 `claude auth status`(JSON: loggedIn · subscriptionType · authMethod — 2.1.x에서 확인). 계정 이름·메일은 돌려주지 않는다.
    다른 도구는 상태 명령을 확인하지 못해 known False(연결 시험으로만 알 수 있다)."""
    out = {"known": False, "logged_in": None, "plan": "", "method": ""}
    exe = find(tool) if tool in TOOLS else None
    if not exe or tool != "claude":
        return out
    try:
        r = subprocess.run([exe, "auth", "status"], capture_output=True, timeout=12, creationflags=_NO_WINDOW, cwd=str(Path.home()))
        d = json.loads(r.stdout.decode("utf-8", "replace") or "{}")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return out
    if not isinstance(d, dict) or "loggedIn" not in d:
        return out
    return {"known": True, "logged_in": bool(d.get("loggedIn")), "plan": str(d.get("subscriptionType") or ""), "method": str(d.get("authMethod") or "")}


def _prompt_text(msgs):
    """system·이전 대화·이번 질문을 한 덩어리 글로 (CLI는 한 번에 한 글을 받는다)"""
    parts = []
    for m in msgs:
        role = m["role"]
        if role == "system":
            parts.append(f"[Instructions]\n{m['content']}")
        elif role == "assistant":
            parts.append(f"[Your earlier reply]\n{m['content']}")
        else:
            parts.append(f"[User]\n{m['content']}")
    if len([m for m in msgs if m["role"] != "system"]) > 1:
        parts.append("Answer the last [User] message, taking the earlier conversation into account.")
    return "\n\n".join(parts)


def _args(tool, exe, model, out_file, images=False):
    if tool == "claude":
        # json = 답 글(result)과 **실제로 답한 모델**(modelUsage의 열쇠)을 같이 준다(2.1.x에서 확인) — text로는 어떤 모델이 답했는지 알 수 없다
        # 그림이 있으면 빈 작업 폴더에 그림 파일을 두고 Read 도구만 켠다(Claude Code의 Read는 그림을 본다) — 다른 도구는 그대로 끔
        a = [exe, "-p", "--output-format", "json", "--tools", "Read" if images else "", "--no-session-persistence", "--system-prompt", _SYSTEM_ARG]
        if images:
            a += ["--allowedTools", "Read"]
        return a + (["--model", model] if model else [])
    if tool == "codex":
        a = [exe, "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--color", "never", "-o", out_file]
        return a + (["-m", model] if model else []) + ["-"]
    a = [exe, "-p", "Follow the instructions above and reply."]   # gemini: 표준 입력 글 + 이 글
    return a + (["-m", model] if model else [])


def _write_images(msgs, work) -> list:
    """메시지에 붙은 그림({data base64, mime})을 작업 폴더에 파일로 → 파일 이름 목록(12장까지)"""
    import base64
    names = []
    for m in msgs:
        for b in m.get("images") or []:
            if len(names) >= 12:
                break
            try:
                ext = {"image/png": "png", "image/webp": "webp", "image/gif": "gif"}.get(str(b.get("mime") or ""), "jpg")
                name = f"shot{len(names) + 1}.{ext}"
                (Path(work) / name).write_bytes(base64.b64decode(b["data"]))
                names.append(name)
            except (KeyError, ValueError, TypeError, OSError):
                continue
    return names


def run(tool, msgs, model="", timeout=180):
    """도구에 묻고 답 글을 돌려준다. 실패하면 CliError(사람이 읽을 안내)"""
    if tool not in TOOLS:
        raise CliError(f"모르는 도구: {tool}")
    t = TOOLS[tool]
    exe = find(tool)
    if not exe:
        raise CliError(f"{t['name']}이(가) 이 PC에 없습니다. 설정 → AI 연결 → 구독 플랜에서 설치 명령을 확인하세요: {t['install']}")
    with tempfile.TemporaryDirectory(prefix="gxw-ai-") as work:   # 빈 폴더에서 돌린다 — 도구가 앱 파일을 보지 않게
        out_file = str(Path(work) / "answer.txt")
        files = _write_images(msgs, work) if tool == "claude" else []
        prompt = _prompt_text(msgs)
        if files:
            prompt += ("\n\n[Images]\nBefore answering, open each of these image files with the Read tool and look at them carefully "
                       "(they are screenshots referred to above): " + ", ".join(files))
        try:
            r = subprocess.run(_args(tool, exe, (model or "").strip(), out_file, bool(files)), input=prompt.encode("utf-8"),
                               capture_output=True, cwd=work, timeout=max(timeout, 120), creationflags=_NO_WINDOW)
        except subprocess.TimeoutExpired:
            raise CliError(f"{t['name']} 응답 시간이 초과됐습니다.") from None
        except OSError as e:
            raise CliError(f"{t['name']}을(를) 실행하지 못했습니다: {e}") from None
        out = r.stdout.decode("utf-8", "replace").strip()
        err = r.stderr.decode("utf-8", "replace").strip()
        if tool == "codex" and os.path.exists(out_file):
            out = Path(out_file).read_text(encoding="utf-8", errors="replace").strip()
        if tool == "claude":
            out, err = _claude_json(out, err)
    if r.returncode != 0 or not out:
        msg = (err or out)[-400:]
        if any(w in msg.lower() for w in ("login", "log in", "sign in", "authenticat", "unauthorized", "api key", "credential", "oauth")):
            raise CliError(f"{t['name']}에 로그인이 필요합니다 — 설정 → AI 연결 → 구독 플랜의 [로그인]을 누르세요. ({msg[-160:]})")
        if any(w in msg.lower() for w in ("usage limit", "rate limit", "quota", "limit reached")):
            raise CliError(f"{t['name']} 구독 사용 한도에 걸렸습니다. 잠시 뒤 다시 하세요. ({msg[-160:]})")
        raise CliError(f"{t['name']} 오류 (코드 {r.returncode}): {msg or '답이 비어 있습니다'}")
    return out


def model_of(usage) -> str:
    """Claude Code가 알려 준 modelUsage({모델 이름: 쓴 양}) → 답한 모델(여럿이면 출력 토큰이 가장 많은 것)"""
    if not isinstance(usage, dict) or not usage:
        return ""
    # 도구가 곁일(제목 짓기 따위)에 작은 모델을 같이 쓰면 열쇠가 둘이 된다 — 대화를 맡은 모델은 읽은 글(시스템 글 포함)이 가장 많은 쪽이다
    size = lambda v: sum(int(v.get(k) or 0) for k in ("inputTokens", "cacheReadInputTokens", "cacheCreationInputTokens")) if isinstance(v, dict) else 0      # noqa: E731
    return max(usage, key=lambda k: size(usage[k]))


def _claude_json(out: str, err: str):
    """`--output-format json`의 답 → (답 글, 오류 글). 실제 모델은 LAST_MODEL['claude']에. JSON이 아니면 그대로(예전 판·오류 글)."""
    try:
        d = json.loads(out)
    except ValueError:
        return out, err
    if isinstance(d, list):                                   # 판에 따라 사건 목록으로 오기도 한다 — 마지막 result
        d = next((x for x in reversed(d) if isinstance(x, dict) and x.get("type") == "result"), {})
    if not isinstance(d, dict) or "result" not in d:
        return out, err
    m = model_of(d.get("modelUsage"))
    if m:
        LAST_MODEL["claude"] = m
    text = str(d.get("result") or "").strip()
    return ("", text or err) if d.get("is_error") else (text, err)


def open_login(tool):
    """로그인용 콘솔 창을 연다(Windows). 사용자가 그 창에서 브라우저로 로그인한다"""
    t = TOOLS[tool]
    exe = find(tool)
    if not exe:
        raise CliError(f"{t['name']}이(가) 없습니다. 먼저 설치하세요: {t['install']}")
    if os.name == "nt":
        subprocess.Popen(["cmd", "/k", exe, *t["login"]], creationflags=_NEW_CONSOLE, cwd=str(Path.home()))
    else:                                           # 개발용(리눅스·맥): 터미널을 열 수 없으니 명령만 알려 준다
        raise CliError(f"터미널에서 실행하세요: {Path(exe).name} {' '.join(t['login'])}".strip())
    return t["login_note"]


if __name__ == "__main__":                          # 손으로 시험: python aicli.py claude "1+1은?"
    tool, q = sys.argv[1], " ".join(sys.argv[2:]) or "Reply with exactly: OK"
    print(run(tool, [{"role": "user", "content": q}]))
