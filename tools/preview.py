"""브라우저 미리보기(개발용): pywebview 창 없이 web/ 화면을 띄우고, window.pywebview.api 호출을 HTTP로 진짜 Api에 넘긴다.

    python tools/preview.py [project.gxw] [--port 8765]

파일 고르기·저장 대화상자는 창이 없어 동작하지 않는다(열 파일은 인자로 준다).
"""
import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import app  # noqa: E402

SHIM = """<script>
window.pywebview = { api: new Proxy({}, { get: (_, name) => async (...args) => {
  const r = await fetch('/api/' + name, { method: 'POST', body: JSON.stringify(args) });
  return r.json();
} }) };
setTimeout(() => window.dispatchEvent(new Event('pywebviewready')), 0);
</script>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", nargs="?")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    api = app.Api()
    if a.file:
        print(api.open_project(a.file).get("error", "opened"))

    class H(BaseHTTPRequestHandler):
        def log_message(self, *x):
            pass

        def _send(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?")[0].lstrip("/") or "index.html"
            f = (BASE / "web" / path).resolve()
            if not f.is_file() or BASE / "web" not in f.parents:
                return self._send(404, b"", "text/plain")
            body = f.read_bytes()
            if path == "index.html":
                body = body.replace(b'<script src="common.js">', SHIM.encode() + b'<script src="common.js">')
            ctype = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}.get(f.suffix, "application/octet-stream")
            self._send(200, body, ctype + "; charset=utf-8")

        def do_POST(self):
            name = self.path.rsplit("/", 1)[-1]
            args = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"[]")
            fn = getattr(api, name, None)
            if name.startswith("_") or not callable(fn):
                return self._send(404, b'{"ok":false,"error":"no such api"}', "application/json")
            try:
                res = fn(*args)
            except Exception as e:  # 미리보기에서는 오류를 화면에 그대로 보여 준다
                res = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            self._send(200, json.dumps(res, ensure_ascii=False).encode(), "application/json")

    print(f"http://127.0.0.1:{a.port}/")
    ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()


if __name__ == "__main__":
    main()
