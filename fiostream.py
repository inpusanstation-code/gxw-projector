"""Factory IO 화면을 연속 영상으로 — 한 장씩 받아 오던 것이 끊겨 보였다(사용자: "화면 표현이 렉이 좀 걸리는데 부드럽게 움직이게").

127.0.0.1에만 열리는 작은 HTTP 서버가 MJPEG(multipart/x-mixed-replace)를 흘려보내고, 화면은 <img src="http://127.0.0.1:포트/v/토큰?w=960">로 받는다
— 브라우저가 알아서 이어 그리므로 파이썬↔화면 다리(evaluate·base64)를 안 거친다.
주소에는 켤 때마다 새로 만드는 토큰이 들어 있어 이 앱의 화면만 받는다. 붙은 화면이 없으면 찍지 않는다(연결마다 그 연결이 살아 있는 동안만 찍는다).
찍기는 gxw_ladder/fioview.grab_fast(창 전체를 한 번에 읽고 Pillow로 줄여 JPEG — HALFTONE 줄이기보다 빠르다). 목표는 초당 FPS장, 찍는 데 걸린 만큼 덜 쉰다.
Windows가 아니거나 Pillow가 없으면 `url()`이 빈 글 → 화면은 예전처럼 한 장씩 받는다.
"""
from __future__ import annotations

import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from gxw_ladder import fioview

FPS = 30                 # 목표 — 실제로는 창 찍기(PrintWindow 40~70 ms)가 한계다. 더 부드럽게는 진짜 창 붙이기(fioembed.py)
BOUNDARY = "gxwframe"


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *a):                               # 조용히
        pass

    def do_GET(self):
        owner: Stream = self.server.owner                    # type: ignore[attr-defined]
        u = urlparse(self.path)
        if u.path != f"/v/{owner.token}":
            self.send_error(404)
            return
        try:
            w = max(240, min(1920, int(parse_qs(u.query).get("w", ["960"])[0])))
        except ValueError:
            w = 960
        self.send_response(200)
        self.send_header("Content-Type", f"multipart/x-mixed-replace; boundary={BOUNDARY}")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        period = 1.0 / FPS
        owner.clients += 1
        try:
            while not owner.stopped.is_set():
                t0 = time.monotonic()
                try:
                    f = owner.grab(w)
                except fioview.ViewError:                     # 창이 없거나 최소화 — 화면이 따로 물어 이유를 보여 준다. 여기서는 기다렸다 다시
                    if owner.stopped.wait(0.7):
                        break
                    continue
                self.wfile.write(f"--{BOUNDARY}\r\nContent-Type: {f['mime']}\r\nContent-Length: {len(f['data'])}\r\n\r\n".encode("ascii"))
                self.wfile.write(f["data"])
                self.wfile.write(b"\r\n")
                self.wfile.flush()
                owner.frames += 1
                owner.stamps.append(time.monotonic())
                del owner.stamps[:-45]
                rest = period - (time.monotonic() - t0)
                if rest > 0 and owner.stopped.wait(rest):
                    break
        except (BrokenPipeError, ConnectionError, OSError):   # 화면이 닫았다
            pass
        finally:
            owner.clients -= 1


class Stream:
    def __init__(self, get_pid=lambda: None, grab=None):
        self.get_pid = get_pid
        self._grab = grab or (lambda w: fioview.grab_fast(w, self.get_pid()))
        self.token = secrets.token_urlsafe(18)
        self.stopped = threading.Event()
        self.clients = self.frames = 0
        self.stamps: list[float] = []                        # 보낸 장의 시각(최근 것만) — 실제 초당 장수를 화면에 보여 주려고
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.daemon_threads = True
        self.httpd.owner = self                              # type: ignore[attr-defined]
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()


    def fps(self) -> float:
        """최근 3초 동안 실제로 보낸 초당 장수"""
        now = time.monotonic()
        return len([t for t in self.stamps if now - t <= 3.0]) / 3.0
    def grab(self, w: int) -> dict:
        return self._grab(w)

    def url(self, w: int = 960) -> str:
        return f"http://127.0.0.1:{self.port}/v/{self.token}?w={int(w)}"

    def stop(self):
        self.stopped.set()
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except OSError:
            pass
