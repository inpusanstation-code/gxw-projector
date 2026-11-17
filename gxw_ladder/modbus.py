"""Minimal Modbus TCP client + server (no third-party dependency)."""
from __future__ import annotations

import socket
import socketserver
import struct
import threading


class ModbusError(Exception):
    pass


class ModbusClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 502, unit: int = 1, timeout: float = 2.0):
        self.host, self.port, self.unit, self.timeout = host, port, unit, timeout
        self.sock: socket.socket | None = None
        self.tid = 0

    def connect(self) -> None:
        self.close()
        self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def close(self) -> None:
        if self.sock:
            try:
                self.sock.close()
            finally:
                self.sock = None

    def _recv(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("connection closed")
            buf += chunk
        return buf

    def _req(self, pdu: bytes) -> bytes:
        if self.sock is None:
            self.connect()
        self.tid = (self.tid + 1) & 0xFFFF
        self.sock.sendall(struct.pack(">HHHB", self.tid, 0, len(pdu) + 1, self.unit) + pdu)
        tid, _, ln, _ = struct.unpack(">HHHB", self._recv(7))
        resp = self._recv(ln - 1)
        if resp[0] & 0x80:
            raise ModbusError(f"exception code {resp[1]} for function {pdu[0]}")
        return resp

    @staticmethod
    def _bits(data: bytes, count: int) -> list[bool]:
        return [bool(data[i // 8] >> (i % 8) & 1) for i in range(count)]

    def read_coils(self, addr: int, count: int) -> list[bool]:
        r = self._req(struct.pack(">BHH", 1, addr, count))
        return self._bits(r[2:], count)

    def read_discrete_inputs(self, addr: int, count: int) -> list[bool]:
        r = self._req(struct.pack(">BHH", 2, addr, count))
        return self._bits(r[2:], count)

    def read_holding_registers(self, addr: int, count: int) -> list[int]:
        r = self._req(struct.pack(">BHH", 3, addr, count))
        return list(struct.unpack(f">{count}h", r[2:2 + 2 * count]))

    def read_input_registers(self, addr: int, count: int) -> list[int]:
        r = self._req(struct.pack(">BHH", 4, addr, count))
        return list(struct.unpack(f">{count}h", r[2:2 + 2 * count]))

    def write_coils(self, addr: int, values: list[bool]) -> None:
        packed = bytearray((len(values) + 7) // 8)
        for i, v in enumerate(values):
            if v:
                packed[i // 8] |= 1 << (i % 8)
        self._req(struct.pack(">BHHB", 15, addr, len(values), len(packed)) + bytes(packed))

    def write_registers(self, addr: int, values: list[int]) -> None:
        vals = [v & 0xFFFF for v in values]
        self._req(struct.pack(f">BHHB{len(vals)}H", 16, addr, len(vals), 2 * len(vals), *vals))


class ModbusDataStore:
    def __init__(self, size: int = 1024):
        self.lock = threading.Lock()
        self.coils = [False] * size
        self.discrete = [False] * size
        self.holding = [0] * size
        self.input = [0] * size


class _Handler(socketserver.BaseRequestHandler):
    def handle(self):
        store: ModbusDataStore = self.server.store
        sock = self.request
        while True:
            hdr = b""
            while len(hdr) < 7:
                c = sock.recv(7 - len(hdr))
                if not c:
                    return
                hdr += c
            tid, pid, ln, unit = struct.unpack(">HHHB", hdr)
            pdu = b""
            while len(pdu) < ln - 1:
                c = sock.recv(ln - 1 - len(pdu))
                if not c:
                    return
                pdu += c
            resp = self._process(store, pdu)
            sock.sendall(struct.pack(">HHHB", tid, 0, len(resp) + 1, unit) + resp)

    @staticmethod
    def _process(s: ModbusDataStore, pdu: bytes) -> bytes:
        fc = pdu[0]
        try:
            with s.lock:
                if fc in (1, 2):
                    addr, cnt = struct.unpack(">HH", pdu[1:5])
                    src = s.coils if fc == 1 else s.discrete
                    out = bytearray((cnt + 7) // 8)
                    for i in range(cnt):
                        if src[addr + i]:
                            out[i // 8] |= 1 << (i % 8)
                    return bytes([fc, len(out)]) + bytes(out)
                if fc in (3, 4):
                    addr, cnt = struct.unpack(">HH", pdu[1:5])
                    src = s.holding if fc == 3 else s.input
                    return bytes([fc, 2 * cnt]) + struct.pack(f">{cnt}H", *[v & 0xFFFF for v in src[addr:addr + cnt]])
                if fc == 5:
                    addr, val = struct.unpack(">HH", pdu[1:5])
                    s.coils[addr] = val == 0xFF00
                    return pdu[:5]
                if fc == 6:
                    addr, val = struct.unpack(">HH", pdu[1:5])
                    s.holding[addr] = val
                    return pdu[:5]
                if fc == 15:
                    addr, cnt, _ = struct.unpack(">HHB", pdu[1:6])
                    data = pdu[6:]
                    for i in range(cnt):
                        s.coils[addr + i] = bool(data[i // 8] >> (i % 8) & 1)
                    return pdu[:5]
                if fc == 16:
                    addr, cnt, _ = struct.unpack(">HHB", pdu[1:6])
                    vals = struct.unpack(f">{cnt}H", pdu[6:6 + 2 * cnt])
                    s.holding[addr:addr + cnt] = list(vals)
                    return pdu[:5]
        except (IndexError, struct.error):
            return bytes([fc | 0x80, 2])
        return bytes([fc | 0x80, 1])


class ModbusServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, host: str, port: int, store: ModbusDataStore | None = None):
        self.store = store or ModbusDataStore()
        super().__init__((host, port), _Handler)

    def start(self) -> threading.Thread:
        t = threading.Thread(target=self.serve_forever, daemon=True)
        t.start()
        return t
