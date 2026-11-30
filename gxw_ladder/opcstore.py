"""OPC UA 서버를 앱과 따로 늘 켜 두는 프로세스(OPC 저장소) + 앱 쪽 잇기(OpcStoreLink).

사용자: "opc는 자주 끊어지는데 자동으로 connect되도록", "opc connect는 수동으로 해야 하나 modbus는 자동으로 되게 해 주더만".
Modbus는 앱이 클라이언트라 앱이 다시 붙는다. OPC는 Factory IO가 클라이언트다 — 앱을 다시 켜는 동안 서버가 꺼지면 Factory IO의
OPC 드라이버는 연결 거부(10061)든 끊긴 보안 채널(secure channel closed)이든 한 번이면 오류(빨간 '!')로 멈추고 손으로 CONNECT를 눌러야 했다
(이 PC에서 둘 다 확인 — 포트만 쥐는 중계로는 안 됐다: 뒤 서버가 바뀌면 보안 채널이 끊긴다).
그래서 **OPC 서버 자체를 앱과 분리된 프로세스로 늘 켜 둔다.** 그 안의 PLC는 값만 들고 있는 가짜(VPLC)이고, 앱이 0.01초마다 로컬 소켓으로
바뀐 값만 주고받는다: 앱 → 저장소 = PLC가 내보내는 장치 값(태그 방향이 to_plc가 아닌 것), 저장소 → 앱 = Factory IO(클라이언트)가 쓴 값.
앱을 다시 켜도 Factory IO의 연결은 그대로고, 앱이 꺼진 몇 초 동안 출력은 마지막 값에 머문다. 앱이 30분 넘게 안 오면 스스로 끝난다.

    python -m gxw_ladder.opcstore <host> <opc_port> <ctl_port> [cert_dir]
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

IDLE_EXIT = 1800.0


class VPLC:
    """OpcUaBridge가 부르는 만큼만 있는 PLC — 값을 들고 있고, 클라이언트(Factory IO)가 쓴 것은 차례 번호와 함께 따로 적는다."""

    def __init__(self):
        self.lock = threading.RLock()
        self.bits: dict = {}                # 장치 노드는 만들지 않는다(이름 붙은 태그만)
        self.words: dict = {}
        self.vals: dict = {}
        self.ext: dict = {}                 # 장치 → (값, 차례)
        self.seq = 0

    def read(self, dev):
        with self.lock:
            return self.vals.get(dev, 0)

    def write(self, dev, v):                # 브리지가 부른다 = 클라이언트가 썼다
        with self.lock:
            self.vals[dev] = v
            self.seq += 1
            self.ext[dev] = (v, self.seq)

    def app_set(self, dev, v):              # 앱의 PLC 값(클라이언트가 쓴 것으로 치지 않는다)
        with self.lock:
            self.vals[dev] = v


def serve(host: str, port: int, ctl: int, cert_dir: str | None = None) -> None:
    if cert_dir:                                     # 기록: data/opcstore.log (Factory IO가 무엇을 묻고 무엇이 거절되는지 — 연결 문제를 볼 때)
        import logging
        from logging.handlers import RotatingFileHandler
        h = RotatingFileHandler(str(Path(cert_dir).parent / "opcstore.log"), maxBytes=2_000_000, backupCount=1, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        root = logging.getLogger()
        root.addHandler(h)
        root.setLevel(logging.INFO)
    from .opcua_server import OpcUaBridge
    vplc, state = VPLC(), {"tags": [], "at": time.time()}
    br = OpcUaBridge(lambda: vplc, host, port, period_ms=10, tags=lambda: state["tags"], cert_dir=cert_dir)
    if not br.start():
        return
    if cert_dir:                                     # 연결 · 채널 · 세션 요청까지(읽기·쓰기 하나하나는 남기지 않음)
        import logging
        for n in ("asyncua.server.binary_server_asyncio", "asyncua.server.internal_session"):     # (uaprocessor는 읽기·쓰기마다 한 줄이라 뺀다 — 거절은 WARNING으로 남는다)
            logging.getLogger(n).setLevel(logging.INFO)
    srv = socket.socket()
    srv.bind((host, ctl))
    srv.listen(4)
    srv.settimeout(5)

    def client(c):
        f = c.makefile("rwb")
        try:
            for line in f:
                req = json.loads(line)
                state["at"] = time.time()
                if req.get("quit"):
                    f.write(b'{"ok": true}\n'); f.flush()
                    state["quit"] = True
                    return
                if isinstance(req.get("tags"), list):
                    state["tags"] = req["tags"]
                for dev, v in (req.get("set") or {}).items():
                    vplc.app_set(dev, v)
                since = int(req.get("since") or 0)
                with vplc.lock:
                    ext = {d: v for d, (v, s) in vplc.ext.items() if s > since}
                    seq = vplc.seq
                st = br.status()
                f.write((json.dumps({"ext": ext, "seq": seq, "clients": st.get("clients"), "aliases": st.get("aliases"),
                                     "error": st.get("error") or "", "endpoint": st.get("endpoint")}) + "\n").encode())
                f.flush()
        except (OSError, ValueError):
            pass
        finally:
            try:
                c.close()
            except OSError:
                pass

    while not state.get("quit") and time.time() - state["at"] < IDLE_EXIT:
        try:
            c, _ = srv.accept()
        except socket.timeout:
            continue
        threading.Thread(target=client, args=(c,), daemon=True).start()
    br.stop()


class OpcStoreLink:
    """앱 쪽: OpcUaBridge 대신 쓴다(같은 start · stop · status). 저장소가 없으면 띄운다."""

    def __init__(self, get_plc, host: str, port: int, ctl: int, tags, cert_dir: str | None = None, period_ms: int = 10, delay=None):
        self.get_plc, self.host, self.port, self.ctl, self.tag_list, self.cert_dir = get_plc, host, int(port), int(ctl), tags, cert_dir
        # 신호 지연(ms, 한 방향 — 함수: 바꾸면 바로): Factory IO → PLC, PLC → Factory IO 둘 다 이만큼 늦게 넘긴다(차례 그대로).
        # GX Works2 + 팀 브리지(주기 ~220 ms)에서 맞춘 래더는 그 늦음에 기대는 곳이 있다(intel_twin 왼쪽 집기: 벨트가 늦게 서야 제품이 집게 아래로).
        self.delay = delay or (lambda: 0)
        self.period = max(period_ms, 10) / 1000.0
        self.endpoint = f"opc.tcp://{host}:{port}/gxw-ladder/"
        self.running, self.error, self._st = False, "", {}
        self._stop = threading.Event()
        self._thread = None

    def _spawn(self) -> None:
        exe = sys.executable
        if exe.lower().endswith("python.exe") and Path(exe[:-10] + "pythonw.exe").exists():
            exe = exe[:-10] + "pythonw.exe"
        args = [exe, "-m", "gxw_ladder.opcstore", self.host, str(self.port), str(self.ctl)] + ([self.cert_dir] if self.cert_dir else [])
        # 창 없이: DETACHED_PROCESS로 띄우면 venv의 pythonw(중계)가 진짜 python.exe를 새 콘솔 창으로 띄워 사용자 화면에 터미널이 떴다 →
        # CREATE_NO_WINDOW(숨긴 콘솔 — 자식도 그것을 물려받는다) · 새 프로세스 그룹, 출력은 버린다. 그래도 앱과는 따로 산다(부모가 끝나도 남는다).
        flags = 0x08000000 | 0x00000200 if sys.platform == "win32" else 0
        for extra in ((0x01000000, 0) if sys.platform == "win32" else (0,)):           # 앱이 작업(job) 안이면 벗어나기(안 되면 없이)
            try:
                subprocess.Popen(args, cwd=str(Path(__file__).resolve().parent.parent), creationflags=flags | extra, close_fds=True,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=sys.platform != "win32")
                return
            except OSError:
                continue

    def _connect(self):
        return socket.create_connection((self.host, self.ctl), timeout=2)

    def start(self, timeout: float = 15.0) -> bool:
        try:
            self._connect().close()
        except OSError:
            self._spawn()
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                self._connect().close()
                break
            except OSError:
                time.sleep(0.2)
        else:
            self.error = "OPC 저장소(따로 도는 OPC 서버)를 띄우지 못했습니다"
            return False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        for _ in range(50):
            if self.running or self.error:
                break
            time.sleep(0.1)
        return self.running

    def stop(self, quit_store: bool = False) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
        if quit_store:
            try:
                with self._connect() as c:
                    c.sendall(b'{"quit": true}\n')
            except OSError:
                pass
        self.running = False

    def status(self) -> dict:
        st = self._st
        return {"endpoint": self.endpoint, "running": self.running, "error": self.error or st.get("error") or "", "tags": 0,
                "aliases": st.get("aliases") or 0, "clients": st.get("clients"), "store": True}

    def _loop(self) -> None:
        from collections import deque
        seen: dict = {}                       # 장치 → 앱 쪽에서 마지막으로 본 값(바뀌면 내보낼 줄에 넣는다)
        out_q: deque = deque()                # (내보낼 때, 장치, 값) — PLC → 저장소(Factory IO)
        in_q: deque = deque()                 # (넣을 때, 장치, 값) — 저장소(Factory IO) → PLC
        since, tags_sent = 0, None
        while not self._stop.is_set():
            try:
                c = self._connect()
                f = c.makefile("rwb")
            except OSError as e:
                self.running, self.error = False, f"OPC 저장소에 못 붙음: {e}"
                time.sleep(1)
                continue
            seen.clear()                      # (다시) 붙었다 — 저장소가 새로 떴을 수 있으니 모든 값을 다시 보내고 다시 받는다
            since = 0
            try:
                while not self._stop.is_set():
                    now = time.monotonic()
                    try:
                        d = max(0.0, float(self.delay() or 0) / 1000.0)
                    except Exception:  # noqa: BLE001
                        d = 0.0
                    tags = list(self.tag_list() or [])
                    req: dict = {"since": since}
                    if tags != tags_sent:
                        req["tags"] = tags
                    plc = self.get_plc()
                    if plc is not None:
                        for t in tags:
                            if t.get("dir") == "to_plc":
                                continue
                            dev = str(t.get("dev") or "").upper()
                            try:
                                v = plc.read(dev)
                            except (ValueError, KeyError):
                                continue
                            v = bool(v) if t.get("type") == "bit" else int(v)
                            if seen.get(dev) != v:
                                seen[dev] = v
                                out_q.append((now + d, dev, v))
                    changes = {}
                    while out_q and out_q[0][0] <= now:
                        _, dev, v = out_q.popleft()
                        changes[dev] = v
                    req["set"] = changes
                    f.write((json.dumps(req) + "\n").encode())
                    f.flush()
                    line = f.readline()
                    if not line:
                        raise OSError("저장소가 끊음")
                    res = json.loads(line)
                    if "tags" in req:
                        tags_sent = tags
                    since = int(res.get("seq") or since)
                    for dev, v in (res.get("ext") or {}).items():
                        in_q.append((now + d, dev, v))
                    if plc is not None:
                        while in_q and in_q[0][0] <= now:
                            _, dev, v = in_q.popleft()
                            try:
                                plc.write(dev, v)
                                seen[dev] = v
                            except (ValueError, KeyError):
                                pass
                    self._st, self.running, self.error = res, True, ""
                    time.sleep(self.period)
            except (OSError, ValueError) as e:
                self.running, self.error = False, f"OPC 저장소와 끊김: {e}"
                tags_sent = None
                time.sleep(0.5)
            finally:
                try:
                    c.close()
                except OSError:
                    pass

if __name__ == "__main__":
    serve(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else None)
