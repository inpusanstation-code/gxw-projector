"""Modbus 네 역할: TCP 클라이언트·TCP 서버·RTU 마스터·RTU 슬레이브 (직렬 포트 대신 메모리 줄로 시험)"""
import queue
import threading
import time

from gxw_ladder.ilcsv import parse_il_text
from gxw_ladder.modbus import (ModbusClient, ModbusDataStore, ModbusError, ModbusRtuClient, ModbusRtuSlave, ModbusServer,
                               crc16)
from gxw_ladder.runtime import FactoryIOLink, Runtime, ServerLink, auto_mapping

import pytest

PROG = "LD X0\nOUT Y0\nLD X1\nMOV D0 D10\nLD SM400\n+ D0 K1 D11\nEND"


class Pipe:
    """직렬 포트 한쪽 끝 흉내: write한 것이 반대쪽 read로 나온다"""

    def __init__(self, rx, tx, timeout=0.3):
        self.rx, self.tx, self.timeout, self.buf = rx, tx, timeout, b""

    def write(self, data):
        self.tx.put(bytes(data))

    def read(self, n):
        end = time.monotonic() + self.timeout
        while len(self.buf) < n:
            try:
                self.buf += self.rx.get(timeout=max(0.0, end - time.monotonic()))
            except queue.Empty:
                break
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def reset_input_buffer(self):
        self.buf = b""

    def close(self):
        pass


def pipes():
    a, b = queue.Queue(), queue.Queue()
    return Pipe(a, b), Pipe(b, a)


def test_crc16_known_value():
    assert crc16(bytes.fromhex("010300000002")) == bytes.fromhex("C40B")      # 흔한 예제 틀 01 03 00 00 00 02 C4 0B


def test_rtu_master_and_slave_roundtrip():
    m, s = pipes()
    store = ModbusDataStore()
    store.holding[5:8] = [10, 0xFFFF, 30]
    store.discrete[2] = True
    slave = ModbusRtuSlave(s, store, unit=7)
    slave.start()
    try:
        c = ModbusRtuClient(m, unit=7)
        assert c.read_holding_registers(5, 3) == [10, -1, 30]
        assert c.read_discrete_inputs(0, 4) == [False, False, True, False]
        c.write_coils(3, [True, False, True])
        c.write_registers(100, [1234, -5])
        assert store.coils[3:6] == [True, False, True] and store.holding[100:102] == [1234, 0xFFFB]
        assert store.written["coils"] == {3, 4, 5} and store.written["holding"] == {100, 101}
        with pytest.raises(ModbusError):
            c.read_holding_registers(5000, 2)                               # 범위 밖 → 예외 응답
        with pytest.raises(TimeoutError):
            ModbusRtuClient(m, unit=9).read_coils(0, 1)                     # 다른 번호에는 답하지 않는다
    finally:
        slave.stop()


def test_rtu_slave_ignores_broken_frame():
    m, s = pipes()
    slave = ModbusRtuSlave(s, ModbusDataStore(), unit=1)
    m.write(bytes.fromhex("0103000000020000"))                              # CRC 틀림
    assert slave.serve_once() is False
    good = bytes.fromhex("010300000002")
    m.write(good + crc16(good))
    assert slave.serve_once() is True and m.read(9)[:3] == bytes.fromhex("010304")


def _wait(cond, sec=3):
    end = time.time() + sec
    while time.time() < end and not cond():
        time.sleep(0.02)
    return cond()


def test_plc_as_tcp_server():
    """PLC가 서버: 마스터가 코일 0(X0)을 켜면 Y0(Discrete Input 0)이 켜지고, Holding에 쓴 D0가 Input Register로 계산돼 나온다"""
    ins = parse_il_text(PROG)
    m = auto_mapping(ins)
    m["scan_ms"] = 5
    assert m["inputs"] == {"X0": 0, "X1": 1} and m["outputs"] == {"Y0": 0}
    m["input_registers"], m["holding_registers"] = {"D0": 0}, {"D10": 0, "D11": 1}
    rt = Runtime(ins, m)
    link = ServerLink(m)
    srv = ModbusServer("127.0.0.1", 0, link.store)
    srv.start()
    link.closer = lambda: (srv.shutdown(), srv.server_close())
    rt.server = link
    rt.start()
    try:
        c = ModbusClient("127.0.0.1", srv.server_address[1])
        assert c.read_discrete_inputs(0, 1) == [False]
        c.write_coils(0, [True, True])
        c.write_registers(0, [41])
        assert _wait(lambda: c.read_discrete_inputs(0, 1) == [True])
        assert _wait(lambda: c.read_input_registers(0, 2) == [41, 42])
        assert c.read_coils(0, 2) == [True, True] and c.read_holding_registers(0, 1) == [41]
        rt.plc.write("X0", False)                     # 마스터가 다시 쓰지 않으면 화면에서 바꾼 값이 유지된다
        assert _wait(lambda: c.read_discrete_inputs(0, 1) == [False]) and c.read_coils(0, 1) == [False]
        assert rt.status()["mbserver"]["role"] == "tcp_server" and rt.status()["mbserver"]["requests"] > 5
        c.close()
    finally:
        rt.stop()
        link.close()


def test_plc_as_rtu_master_and_rtu_slave_talk_to_each_other():
    """PLC 둘: 하나는 RTU 슬레이브(서버 역할), 하나는 RTU 마스터 — 마스터 PLC의 Y0가 슬레이브 PLC의 X0로 간다"""
    a, b = pipes()
    slave_ins = parse_il_text("LD X0\nOUT Y0\nEND")
    sm = auto_mapping(slave_ins)
    sm["scan_ms"] = 5
    srt = Runtime(slave_ins, sm)
    slink = ServerLink(sm, "rtu_slave")
    slave = ModbusRtuSlave(b, slink.store, unit=1)
    slave.start()
    slink.closer = slave.stop
    srt.server = slink
    srt.start()
    master_ins = parse_il_text("LD X0\nOUT M0\nLD M5\nOUT Y0\nEND")
    mm = auto_mapping(master_ins)                    # inputs X0←DI0(슬레이브의 Y0), outputs Y0→coil0(슬레이브의 X0)
    mm["scan_ms"] = 5
    mrt = Runtime(master_ins, mm)
    mrt.link = FactoryIOLink(mm, ModbusRtuClient(a, unit=1), "rtu_master")
    mrt.start()
    try:
        mrt.plc.write("M5", True)                    # 마스터 Y0 ON → 슬레이브 X0 ON → 슬레이브 Y0 ON → 마스터 X0 ON → 마스터 M0 ON
        assert _wait(lambda: srt.plc.read("Y0") is True)
        assert _wait(lambda: mrt.plc.read("M0") is True)
        assert mrt.status()["link"]["role"] == "rtu_master" and mrt.status()["link"]["connected"]
    finally:
        mrt.stop()
        srt.stop()
        slink.close()
