import base64
import json
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
cfg = json.load(open(sys.argv[1] + "/data/mcp.json", encoding="utf-8"))
args = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": sys.argv[4] if len(sys.argv) > 4 else "gxw_screenshot", "arguments": args}}).encode()
r = json.loads(urllib.request.urlopen(urllib.request.Request(cfg["url"], data=body, method="POST",
                                                            headers={"Content-Type": "application/json", "Authorization": "Bearer " + cfg["token"]}), timeout=90).read())
for c in r["result"]["content"]:
    if c["type"] == "image":
        open(sys.argv[2], "wb").write(base64.b64decode(c["data"]))
        print("saved")
    else:
        print(c["text"][:800])
