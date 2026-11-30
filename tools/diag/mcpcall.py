"""켜져 있는 앱의 조작 창구(data/mcp.json)에 도구 하나를 부른다. python mcpcall.py <앱 폴더> <도구> [인자 JSON 파일]"""
import json
import sys
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
root = Path(sys.argv[1])
cfg = json.loads((root / "data" / "mcp.json").read_text(encoding="utf-8"))
args = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8")) if len(sys.argv) > 3 else {}
body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": sys.argv[2], "arguments": args}}).encode()
req = urllib.request.Request(cfg["url"], data=body, method="POST", headers={"Content-Type": "application/json", "Authorization": "Bearer " + cfg["token"]})
with urllib.request.urlopen(req, timeout=int(sys.argv[4]) if len(sys.argv) > 4 else 120) as r:
    res = json.loads(r.read())
out = res.get("result") or res
for c in out.get("content", []) if isinstance(out, dict) else []:
    if c.get("type") == "text":
        print(("오류: " if out.get("isError") else "") + c["text"][:6000])
    else:
        print("[", c.get("type"), "]")
if not isinstance(out, dict) or "content" not in out:
    print(json.dumps(res, ensure_ascii=False)[:3000])
