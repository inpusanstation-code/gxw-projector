"""구독 플랜(CLI) 연결: 진짜 도구 대신 가짜 실행 파일로 인자·표준 입력·답 받기·오류 안내를 본다."""
import json
import os
import stat
import sys

import pytest

import aicli
import llm

FAKE = r'''#!{py}
import json, os, sys
args = sys.argv[1:]
data = sys.stdin.read()
open(os.environ["FAKE_LOG"], "w", encoding="utf-8").write(json.dumps({{"args": args, "stdin": data, "cwd": os.getcwd()}}))
mode = os.environ.get("FAKE_MODE", "ok")
if mode == "login":
    sys.stderr.write("Error: Not logged in. Please run /login\n"); sys.exit(1)
if mode == "limit":
    sys.stderr.write("You've hit your usage limit\n"); sys.exit(1)
if "-o" in args:                                  # codex: 마지막 답은 -o 파일에
    open(args[args.index("-o") + 1], "w", encoding="utf-8").write("코덱스 답")
    print("event log line")
else:
    print("답: OK")
'''


@pytest.fixture
def fake(tmp_path, monkeypatch):
    exe = tmp_path / "fakecli"
    exe.write_text(FAKE.format(py=sys.executable), encoding="utf-8")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "log.json"
    monkeypatch.setenv("FAKE_LOG", str(log))
    monkeypatch.setattr(aicli, "find", lambda tool: str(exe))
    return lambda: json.loads(log.read_text(encoding="utf-8"))


MSGS = [{"role": "system", "content": "시스템 지시"}, {"role": "user", "content": "앞 질문"},
        {"role": "assistant", "content": "앞 답"}, {"role": "user", "content": "이번 \"질문\"\n둘째 줄"}]


@pytest.mark.skipif(os.name == "nt", reason="가짜 실행 파일은 셔뱅 스크립트")
def test_claude_args_and_stdin(fake):
    assert aicli.run("claude", MSGS, "sonnet") == "답: OK"
    got = fake()
    a = got["args"]
    assert a[:2] == ["-p", "--output-format"] and "--tools" in a and a[a.index("--tools") + 1] == ""
    assert a[a.index("--model") + 1] == "sonnet" and "--no-session-persistence" in a
    assert all("\n" not in x and '"' not in x for x in a)          # 인자에는 고정된 짧은 글만
    s = got["stdin"]                                                # 지시·이전 대화·이번 질문은 모두 표준 입력
    assert "시스템 지시" in s and "앞 답" in s and "이번 \"질문\"\n둘째 줄" in s
    assert os.path.basename(got["cwd"]).startswith("gxw-ai-")       # 빈 임시 폴더에서


@pytest.mark.skipif(os.name == "nt", reason="가짜 실행 파일은 셔뱅 스크립트")
def test_codex_reads_last_message_file(fake):
    assert aicli.run("codex", MSGS) == "코덱스 답"
    a = fake()["args"]
    assert a[0] == "exec" and a[-1] == "-" and "--skip-git-repo-check" in a
    assert a[a.index("--sandbox") + 1] == "read-only" and "-m" not in a


@pytest.mark.skipif(os.name == "nt", reason="가짜 실행 파일은 셔뱅 스크립트")
def test_gemini_prompt_flag(fake):
    assert aicli.run("gemini", MSGS, "gemini-2.5-pro") == "답: OK"
    a = fake()["args"]
    assert a[0] == "-p" and a[2:] == ["-m", "gemini-2.5-pro"]


@pytest.mark.skipif(os.name == "nt", reason="가짜 실행 파일은 셔뱅 스크립트")
@pytest.mark.parametrize("mode,word", [("login", "로그인"), ("limit", "한도")])
def test_errors_explained(fake, monkeypatch, mode, word):
    monkeypatch.setenv("FAKE_MODE", mode)
    with pytest.raises(aicli.CliError, match=word):
        aicli.run("claude", MSGS)


def test_missing_tool(monkeypatch):
    monkeypatch.setattr(aicli, "find", lambda tool: None)
    with pytest.raises(aicli.CliError, match="npm install -g @openai/codex"):
        aicli.run("codex", MSGS)


@pytest.mark.skipif(os.name == "nt", reason="가짜 실행 파일은 셔뱅 스크립트")
def test_llm_provider_cli(fake):
    m = llm.LLM({"provider": "cli", "cli_tool": "claude", "cli_model": ""})
    assert m.label == "구독 · Claude Code"
    assert m.chat("시스템", "질문") == "답: OK"
    assert list(m.stream("시스템", "질문")) == ["답: OK"]
    assert not llm.is_local({"provider": "cli"})
