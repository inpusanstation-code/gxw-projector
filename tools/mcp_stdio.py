"""stdio ↔ 앱의 AI 조작 창구(MCP) 다리.

HTTP로 못 붙는 AI 도구(Claude 데스크톱 등)는 이 파일을 실행하게 등록한다:

    "gxw-ladder": {"command": "<앱 폴더>\\.venv\\Scripts\\python.exe", "args": ["<앱 폴더>\\tools\\mcp_stdio.py"]}

표준 입력으로 온 JSON-RPC 한 줄을 앱(127.0.0.1)에 그대로 넘기고 답을 한 줄로 돌려준다. 주소와 토큰은 앱이 쓴 data/mcp.json에서 읽는다.
앱이 꺼져 있거나 설정에서 AI 조작을 켜지 않았으면 그 사실을 오류로 알려 준다. 파이썬 기본 모듈만 쓴다.
"""
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import os

CONF = Path(os.environ.get("GXW_MCP_CONF") or Path(__file__).resolve().parent.parent / "data" / "mcp.json")


def forward(line: str):
    try:
        conf = json.loads(CONF.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise RuntimeError("GXW Projector 앱에서 AI 조작을 켠 적이 없습니다 — 앱의 설정 → AI 조작에서 허용 수준을 고르세요") from None
    req = urllib.request.Request(conf["url"], data=line.encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                                          "Authorization": f"Bearer {conf['token']}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"앱이 요청을 거절했습니다 (HTTP {e.code}) — 앱 설정의 AI 조작을 확인하세요") from None
    except OSError:
        raise RuntimeError("GXW Projector 앱에 닿지 못했습니다 — 앱이 켜져 있는지, 설정 → AI 조작이 켜져 있는지 확인하세요") from None


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            out = forward(line)
        except RuntimeError as e:
            try:
                mid = json.loads(line).get("id")
            except (ValueError, AttributeError):
                mid = None
            if mid is None:                      # 알림에는 답하지 않는다
                continue
            out = json.dumps({"jsonrpc": "2.0", "id": mid, "error": {"code": -32000, "message": str(e)}}, ensure_ascii=False)
        if out.strip():
            sys.stdout.write(" ".join(out.splitlines()) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
