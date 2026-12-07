"""OPC UA 서버: 소프트 PLC의 장치를 OPC UA 태그로 내보낸다.

Factory IO의 'OPC Client DA/UA' 드라이버(또는 Node-RED·SCADA 등 아무 OPC UA 클라이언트)가 여기에 붙는다.
  주소   : opc.tcp://<host>:<port>/gxw-ladder/
  태그   : Objects/PLC/<장치>   NodeId = ns=2;s=<장치>   (X0, Y1, M10 → Boolean, D100 → Int16)
  쓰기   : 클라이언트가 태그에 값을 쓰면 다음 동기화 때 PLC 장치에 들어간다(센서 → X).
           PLC 값이 바뀌면 태그에 반영된다(Y/M/D → 액추에이터).

asyncua는 asyncio 기반이라 전용 스레드에서 자기 이벤트 루프로 돈다(창·PLC 스캔을 막지 않음).
"""
from __future__ import annotations

import asyncio
import logging
import threading
from typing import Callable

URI = "urn:gxw-ladder"
PATH = "/gxw-ladder/"

_LOG = logging.getLogger(__name__)
_PATCHED = False


def patch_reconnect() -> None:
    """Factory IO의 OPC 클라이언트가 끊긴 뒤 스스로 다시 붙게(사용자: "opc는 자주 끊어지는데 자동으로 connect되도록").
    Factory IO는 구독 없이 읽기(Read)만 되풀이한다 → asyncua는 TCP가 한 번 끊기면 그 세션을 바로 닫고, Factory IO는 새 채널에서
    예전 세션 열쇠(AuthenticationToken)로 읽기를 보내다 BadUserAccessDenied만 받아 영영 빨간 '!'로 남았다(앱 로그: "Received a request of type 631 without an existing session").
    ① TCP가 끊겨도 활성 세션은 남긴다(세션 시간 제한이 지나면 asyncua가 스스로 닫음) ② 세션 없이 온 요청의 열쇠가 남은 세션이면 그 세션에 다시 잇고,
    ③ 모르는 열쇠(앱을 다시 켜 서버가 새로 뜬 경우)면 그 열쇠로 새 세션을 만들어 받아 준다 — 127.0.0.1에서만 여는 서버라 받아 준다."""
    global _PATCHED
    if _PATCHED:
        return
    try:
        from asyncua import ua
        from asyncua.server import uaprocessor as up
        from asyncua.server.internal_session import InternalSession, SessionState
    except Exception:   # noqa: BLE001 - asyncua 판이 달라도 서버는 돈다
        return
    try:
        from asyncua.server.user_managers import User, UserRole
    except Exception:   # noqa: BLE001
        try:
            from asyncua.crypto.permission_rules import User, UserRole   # type: ignore
        except Exception:   # noqa: BLE001
            User = UserRole = None
    P = up.UaProcessor
    if not hasattr(P, "_process_message") or not hasattr(P, "_should_close_session_on_transport_loss"):
        return
    free = {getattr(ua.ObjectIds, n) for n in ("CreateSessionRequest_Encoding_DefaultBinary", "CloseSessionRequest_Encoding_DefaultBinary",
            "ActivateSessionRequest_Encoding_DefaultBinary", "FindServersRequest_Encoding_DefaultBinary", "GetEndpointsRequest_Encoding_DefaultBinary",
            "RegisterServerRequest_Encoding_DefaultBinary", "RegisterServer2Request_Encoding_DefaultBinary")}
    orig_pm, orig_close = P._process_message, P._should_close_session_on_transport_loss

    def keep(self) -> bool:
        s = self.session
        if s is not None and s.external and s.is_activated():
            return False
        return orig_close(self)

    act = ua.ObjectIds.ActivateSessionRequest_Encoding_DefaultBinary

    async def pm(self, typeid, requesthdr, seqhdr, body):
        ident = getattr(typeid, "Identifier", None)
        if self.session is None and ident == act:
            # 모르는 세션 열쇠로 온 ActivateSession(Factory IO가 다른 서버 — 팀 브리지·앞서 뜬 서버 — 에서 받은 세션을 다시 쓰려 할 때):
            # 예전엔 BadSessionIdInvalid → Factory IO의 CONNECT가 "not connected"로 멈췄다. 그 열쇠로 세션을 만들어 두면 원래 처리가 그것을 찾아 활성화한다.
            tok = getattr(requesthdr, "AuthenticationToken", None)
            if tok is not None and not tok.is_null() and self.iserver.lookup_external_session(tok) is None:
                s = self.iserver.create_session(self.name, external=True)
                self.iserver.unregister_external_session(s)
                s.auth_token = tok
                self.iserver.register_external_session(s)
                s.session_timeout = 60.0
                s.nonce = b""
                _LOG.info("OPC: 모르는 세션 열쇠의 ActivateSession을 받아 줌 (%s)", self.name)
        if self.session is None and ident not in free:
            tok = getattr(requesthdr, "AuthenticationToken", None)
            if tok is not None and not tok.is_null():
                s = self.iserver.lookup_external_session(tok)
                if s is None or not s.is_activated():
                    s = self.iserver.create_session(self.name, external=True)
                    self.iserver.unregister_external_session(s)
                    s.auth_token = tok
                    self.iserver.register_external_session(s)
                    s.session_timeout = 60.0
                    if User is not None:
                        s.user = User(role=UserRole.User)      # 활성화한 세션과 같은 권한(익명이면 읽기·쓰기가 거절된다)
                    s.state = SessionState.Activated
                    InternalSession._current_connections += 1
                    s.touch()
                    s._start_timeout_watchdog()
                    _LOG.info("OPC: 예전 세션 열쇠로 다시 붙은 클라이언트를 받아 줌 (%s)", self.name)
                self.session = s
                self._closing = False
                if self._session_watchdog_task is None or self._session_watchdog_task.done():
                    self._session_watchdog_task = asyncio.create_task(self._session_watchdog_loop())
                for sub in self.iserver.subscription_service.subscriptions.values():
                    if sub.session_id == s.session_id:
                        sub.pub_result_callback = self.forward_publish_response
                        sub.pub_request_callback = self.get_publish_request
        return await orig_pm(self, typeid, requesthdr, seqhdr, body)

    P._process_message, P._should_close_session_on_transport_loss = pm, keep
    _PATCHED = True


class OpcUaBridge:
    def __init__(self, get_plc: Callable, host: str = "127.0.0.1", port: int = 4840,
                 period_ms: int = 50, names: Callable[[], dict] | None = None, tags: Callable[[], list] | None = None,
                 cert_dir: str | None = None, bind_port: int | None = None):
        # bind_port: 실제로 여는 포트(중계 opcrelay.py가 port를 쥐고 여기로 잇는다 — 앱을 다시 켜는 동안 Factory IO가 '거절'을 받지 않게). 주소(endpoint)는 port 그대로.
        self.bind_port = int(bind_port) if bind_port else None
        # Factory IO의 OPC Client DA/UA(.NET)는 서버에 인증서가 없으면 "Server did not return the certificate used to create the secure channel"로
        # 붙지 못한다(사용자 PC에서 확인, POWER ON 팀 브리지의 README에도 같은 말) → cert_dir가 있으면 자체 서명 인증서를 한 번 만들어 싣는다(보안 없음도 그대로 연다).
        self.cert_dir = cert_dir
        self.get_plc = get_plc                 # 프로그램을 바꿔도(편집) 지금 PLC를 따라가게 함수로 받는다
        self.host, self.port, self.period = host, int(port), max(period_ms, 10) / 1000.0
        self.names = names or (lambda: {})
        # 이름 붙은 태그(매핑의 opc_tags): [{name, dev, type bit|word|float, scale}] → NodeId ns=2;s=<name>.
        # 다른 OPC 브리지에 맞춰 만든 Factory IO 장면(항목 이름 = 태그 이름, 워드 Int32 · 실수 Float = 장치 값 ÷ scale)을 그대로 붙이려고 둔다.
        self.tag_list = tags or (lambda: [])
        self.aliases = 0
        self._server = None
        self.cert = ""
        self.endpoint = f"opc.tcp://{host}:{port}{PATH}"
        self.running = False
        self.error = ""
        self.tags = 0
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------ 바깥(동기)에서 부르는 것
    def start(self, timeout: float = 10.0) -> bool:
        self._thread = threading.Thread(target=lambda: asyncio.run(self._main()), daemon=True)
        self._thread.start()
        self._ready.wait(timeout)
        return self.running

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        self.running = False

    def status(self) -> dict:
        clients = None
        try:                                    # 붙어 있는 클라이언트 수(Factory IO · SCADA) — asyncua 안쪽 값이라 못 읽으면 None
            clients = len(self._server.bserver.clients) if self.running and self._server is not None else None
        except Exception:  # noqa: BLE001
            clients = None
        return {"endpoint": self.endpoint, "running": self.running, "error": self.error, "tags": self.tags, "aliases": self.aliases, "clients": clients}

    # ------------------------------------------------------------ 서버
    async def _main(self) -> None:
        try:
            from asyncua import Server, ua
        except ImportError:
            self.error = "asyncua 패키지가 없습니다 — run.bat으로 실행하면 설치됩니다"
            self._ready.set()
            return
        for name in ("asyncua", "asyncua.server", "asyncua.server.address_space"):
            logging.getLogger(name).setLevel(logging.WARNING)
        patch_reconnect()
        server = Server()
        self._server = server
        try:
            await server.init()
            server.set_endpoint(self.endpoint)
            if self.bind_port:
                server.socket_address = (self.host, self.bind_port)
            server.set_server_name("GXW Projector soft PLC")
            policies = [ua.SecurityPolicyType.NoSecurity]
            if self.cert_dir:
                try:
                    import socket
                    from pathlib import Path
                    from asyncua.crypto.cert_gen import setup_self_signed_certificate
                    from cryptography.x509.oid import ExtendedKeyUsageOID
                    import json as _json
                    uri = "urn:gxw-ladder:server"
                    d = Path(self.cert_dir)
                    d.mkdir(parents=True, exist_ok=True)
                    key, cert = d / "opc_server_key.pem", d / "opc_server_cert.der"
                    # 같은 장면을 다른 OPC 서버(팀 브리지)로도 돌리는 프로젝트면 그 서버의 인증서·이름을 그대로 쓴다(app.py가 opc_identity.json을 적는다):
                    # Factory IO는 붙었던 서버의 인증서를 기억해, 인증서가 다른 서버로 바꾸면 세션을 만들자마자 닫았다(CONNECT가 "not connected").
                    ident = d / "opc_identity.json"
                    try:
                        idj = _json.loads(ident.read_text(encoding="utf-8")) if ident.exists() else None
                    except ValueError:
                        idj = None
                    if idj and Path(idj.get("cert", "")).exists() and Path(idj.get("key", "")).exists():
                        cert, key, uri = Path(idj["cert"]), Path(idj["key"]), str(idj.get("uri") or uri)
                    else:
                        await setup_self_signed_certificate(key, cert, uri, socket.gethostname(),
                                                            [ExtendedKeyUsageOID.SERVER_AUTH, ExtendedKeyUsageOID.CLIENT_AUTH],
                                                            {"commonName": "gxw-projector"})
                    await server.set_application_uri(uri)
                    await server.load_certificate(str(cert))
                    await server.load_private_key(str(key))
                    policies += [ua.SecurityPolicyType.Basic256Sha256_Sign, ua.SecurityPolicyType.Basic256Sha256_SignAndEncrypt]
                    self.cert = str(cert)
                except Exception as e:  # noqa: BLE001 — 인증서가 없어도 서버는 연다(Factory IO 말고는 붙는다)
                    self.error = f"인증서를 만들지 못했습니다(Factory IO가 못 붙을 수 있음): {type(e).__name__}: {e}"
            server.set_security_policy(policies)
            idx = await server.register_namespace(URI)
            folder = await server.nodes.objects.add_object(ua.NodeId("PLC", idx), ua.QualifiedName("PLC", idx))
            nodes: dict[str, tuple] = {}         # 장치 → (노드, 형식, 마지막으로 서로 맞춘 값)

            async def ensure(plc):
                names = self.names()
                with plc.lock:
                    devs = [(d, bool(v)) for d, v in plc.bits.items() if not d.startswith("SM")] + \
                           [(d, int(v)) for d, v in plc.words.items()]
                for dev, val in devs:
                    if dev in nodes:
                        continue
                    vt = ua.VariantType.Boolean if isinstance(val, bool) else ua.VariantType.Int16
                    node = await folder.add_variable(ua.NodeId(dev, idx), ua.QualifiedName(dev, idx), ua.Variant(val, vt))
                    await node.set_writable()
                    if names.get(dev):
                        await node.write_attribute(ua.AttributeIds.Description,
                                                   ua.DataValue(ua.Variant(ua.LocalizedText(names[dev]), ua.VariantType.LocalizedText)))
                    nodes[dev] = (node, vt, val)
                self.tags = len(nodes)

            alias: dict[str, list] = {}          # 태그 이름 → [노드, 종류, scale, 장치, 마지막으로 서로 맞춘 장치 값]

            def raw_of(kind, scale, v):          # 노드 값 → 장치 값
                if kind == "bit":
                    return bool(v)
                try:
                    x = round(float(v) * scale) if kind == "float" else int(v)
                except (TypeError, ValueError, OverflowError):
                    return 0
                return max(-32768, min(32767, x))

            def node_of(kind, scale, raw):       # 장치 값 → 노드 값
                if kind == "bit":
                    return ua.Variant(bool(raw), ua.VariantType.Boolean)
                if kind == "float":
                    return ua.Variant(float(raw) / scale, ua.VariantType.Float)
                return ua.Variant(int(raw), ua.VariantType.Int32)

            async def ensure_alias(plc):
                for t in self.tag_list() or []:
                    try:
                        name, dev = str(t["name"]), str(t["dev"]).upper()
                        kind = t.get("type") if t.get("type") in ("bit", "word", "float") else ("bit" if dev[:1] in "XYMLBF" else "word")
                        scale = float(t.get("scale") or 1) or 1.0
                    except (KeyError, TypeError, ValueError):
                        continue
                    if name in alias and alias[name][3] != dev:          # 래더의 번호를 옮겼다(Api.ladder_renumber) — 저장소는 앱보다 오래 살아 옛 장치를 붙들고 있었다(2026-12-07)
                        if t.get("dir") == "to_plc":                     # Factory IO가 준 값은 새 자리로 — 안 그러면 0이 노드에 덮인다
                            try:
                                plc.write(dev, alias[name][4])
                            except ValueError:
                                continue
                        alias[name][3] = dev
                    if name in alias or name in nodes:
                        continue
                    try:
                        raw = plc.read(dev)
                    except ValueError:
                        continue
                    raw = bool(raw) if kind == "bit" else int(raw)
                    node = await server.nodes.objects.add_variable(ua.NodeId(name, idx), ua.QualifiedName(name, idx), node_of(kind, scale, raw))
                    await node.set_writable()
                    alias[name] = [node, kind, scale, dev, raw]
                self.aliases = len(alias)

            # 클라이언트가 쓴 값은 쓰기 콜백으로 받는다. 예전엔 주기(50 ms)마다 노드 값을 모두 await로 읽어 비교했는데,
            # PLC 장치가 1만 개(intel_twin — 레이블에 준 장치까지)가 되자 이벤트 루프가 그것만 하느라 Factory IO의 요청에 늦게 답해 OPC가 자꾸 끊겼다.
            from asyncua.common.callback import CallbackType
            written: dict = {}                   # NodeId 글 → 마지막으로 클라이언트가 쓴 값

            def on_write(ev, _disp):
                for wv in getattr(ev.request_params, "NodesToWrite", None) or []:
                    if wv.AttributeId == ua.AttributeIds.Value and wv.Value is not None and wv.Value.Value is not None:
                        written[wv.NodeId.Identifier] = wv.Value.Value.Value
            server.subscribe_server_callback(CallbackType.PostWrite, on_write)

            async def set_node(node, var):       # 서버가 직접 값을 바꿀 때(빠른 길 — 클라이언트 쓰기 콜백을 타지 않는다)
                await server.write_attribute_value(node.nodeid, ua.DataValue(var))

            async with server:
                self.running = True
                if not self.error.startswith("인증서"):
                    self.error = ""
                self._ready.set()
                ticks = 0
                while not self._stop.is_set():
                    plc = self.get_plc()
                    if plc is not None:
                        named = bool(self.tag_list())
                        if ticks % 20 == 0:              # 새 장치·태그는 1초에 한 번만 살핀다
                            if not named:                # 이름 붙은 태그가 있으면(다른 브리지에 맞춘 장면) 장치 노드는 만들지 않는다 — 장면은 이름으로만 붙는다
                                await ensure(plc)
                            await ensure_alias(plc)
                        ticks += 1
                        got_w, written_now = dict(written), None
                        written.clear()
                        for dev, (node, vt, last) in list(nodes.items()):
                            if dev in got_w:                          # 클라이언트가 썼다 → PLC로
                                v = bool(got_w[dev]) if vt == ua.VariantType.Boolean else int(got_w[dev])
                                plc.write(dev, v)
                                nodes[dev] = (node, vt, v)
                                continue
                            try:
                                cur_plc = plc.read(dev)
                            except ValueError:
                                continue
                            cur_plc = bool(cur_plc) if vt == ua.VariantType.Boolean else int(cur_plc)
                            if cur_plc != last:                       # PLC가 바꿨다 → 태그로
                                await set_node(node, ua.Variant(cur_plc, vt))
                                nodes[dev] = (node, vt, cur_plc)
                        for name, a in alias.items():
                            node, kind, scale, dev, last = a
                            if name in got_w:                         # 클라이언트(Factory IO·SCADA)가 썼다 → PLC로
                                v = raw_of(kind, scale, got_w[name])
                                plc.write(dev, v)
                                a[4] = v
                                continue
                            try:
                                cur = plc.read(dev)
                            except ValueError:
                                continue
                            cur = bool(cur) if kind == "bit" else int(cur)
                            if cur != last:                           # PLC가 바꿨다 → 태그로
                                await set_node(node, node_of(kind, scale, cur))
                                a[4] = cur
                        del written_now
                    await asyncio.sleep(self.period)
        except OSError as e:
            self.error = f"포트 {self.port}를 열지 못했습니다 (이미 쓰는 프로그램이 있나요?): {e}"
        except Exception as e:  # noqa: BLE001 - 상태로 화면에 알린다
            self.error = f"{type(e).__name__}: {e}"
        finally:
            self.running = False
            self._ready.set()
