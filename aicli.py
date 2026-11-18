"""구독 플랜으로 AI 쓰기 — 각 회사의 공식 명령줄 도구(CLI)에 로그인해 두고 앱이 그 도구를 불러 답을 받는다.

API 키 없이 사용자의 구독(Claude Pro/Max · ChatGPT Plus/Pro · Google 계정)으로 돈다. 쓴 만큼 그 플랜의 사용 한도에서 빠진다.
  claude  — Claude Code   `claude -p` (글은 표준 입력, --tools "" 로 도구 끔, --system-prompt 로 Claude Code 기본 지시를 바꿈)
  codex   — OpenAI Codex  `codex exec -` (글은 표준 입력, 읽기 전용 샌드박스, -o 파일에 마지막 답)
  gemini  — Gemini CLI    `gemini -p "…"` (표준 입력 글 뒤에 -p 글이 붙는다)
옵션은 각 도구의 도움말·설명서로 확인한 것만 쓴다. 명령줄 인자에는 고정된 짧은 글만 넣고(Windows .cmd 중계 파일의 따옴표 문제),
질문·지시는 모두 표준 입력으로 보낸다. 창 없는 앱(pythonw)에서 콘솔 창이 번쩍이지 않게 CREATE_NO_WINDOW로 띄운다.
"""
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
_SYSTEM_ARG = "You are an assistant inside the GXW Ladder desktop app. Follow the instructions in the user message exactly and reply with text only."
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
    return {k: {"name": t["name"], "plan": t["plan"], "path": find(k), "install": t["install"], "login_note": t["login_note"]}
            for k, t in TOOLS.items()}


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


def _args(tool, exe, model, out_file):
    if tool == "claude":
        a = [exe, "-p", "--output-format", "text", "--tools", "", "--no-session-persistence", "--system-prompt", _SYSTEM_ARG]
        return a + (["--model", model] if model else [])
    if tool == "codex":
        a = [exe, "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--color", "never", "-o", out_file]
        return a + (["-m", model] if model else []) + ["-"]
    a = [exe, "-p", "Follow the instructions above and reply."]   # gemini: 표준 입력 글 + 이 글
    return a + (["-m", model] if model else [])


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
        try:
            r = subprocess.run(_args(tool, exe, (model or "").strip(), out_file), input=_prompt_text(msgs).encode("utf-8"),
                               capture_output=True, cwd=work, timeout=max(timeout, 120), creationflags=_NO_WINDOW)
        except subprocess.TimeoutExpired:
            raise CliError(f"{t['name']} 응답 시간이 초과됐습니다.") from None
        except OSError as e:
            raise CliError(f"{t['name']}을(를) 실행하지 못했습니다: {e}") from None
        out = r.stdout.decode("utf-8", "replace").strip()
        err = r.stderr.decode("utf-8", "replace").strip()
        if tool == "codex" and os.path.exists(out_file):
            out = Path(out_file).read_text(encoding="utf-8", errors="replace").strip()
    if r.returncode != 0 or not out:
        msg = (err or out)[-400:]
        if any(w in msg.lower() for w in ("login", "log in", "sign in", "authenticat", "unauthorized", "api key", "credential", "oauth")):
            raise CliError(f"{t['name']}에 로그인이 필요합니다 — 설정 → AI 연결 → 구독 플랜의 [로그인]을 누르세요. ({msg[-160:]})")
        if any(w in msg.lower() for w in ("usage limit", "rate limit", "quota", "limit reached")):
            raise CliError(f"{t['name']} 구독 사용 한도에 걸렸습니다. 잠시 뒤 다시 하세요. ({msg[-160:]})")
        raise CliError(f"{t['name']} 오류 (코드 {r.returncode}): {msg or '답이 비어 있습니다'}")
    return out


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
