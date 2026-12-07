"""Modbus · OPC UA 설정 내보내기 · 가져오기 (connio.py)"""
import json
import os
from pathlib import Path

import pytest

import connio

MAP = {"inputs": {"X0": 0, "XA": 10}, "outputs": {"Y20": 3}, "input_registers": {"D10": 1}, "holding_registers": {}, "names": {"X0": "시작, \"버튼\"", "M5": "메모"},
       "opc_tags": [{"name": "Z1_START", "dev": "X0", "type": "bit", "dir": "to_plc"}, {"name": "Z1_LEVEL", "dev": "D10", "type": "float", "dir": "to_plc", "scale": 100.0}, {"name": "Z1_CMD", "dev": "D20", "type": "word"}],
       "opc_delay_ms": 180, "scene": "C:/내 장면.factoryio"}
DEF = {"fio_host": "127.0.0.1", "fio_port": 502, "opc_port": 4840, "mb_role": "tcp_client"}


def _load(tmp_path, name, data):
    f = tmp_path / name
    f.write_bytes(data)
    return connio.load(f, DEF)


def test_everything_round_trips(tmp_path):
    got = _load(tmp_path, "a.json", json.dumps(connio.dump(MAP, {**DEF, "fio_port": 504, "anthropic_key": "x"}, "t"), ensure_ascii=False).encode())
    assert got["settings"] == {**DEF, "fio_port": 504}                         # 연결 설정만 — 다른 설정은 나가지 않는다
    new = connio.merge({"scene": "D:/여기.factoryio"}, got["mapping"])
    assert new["scene"] == "D:/여기.factoryio"                                  # 장면 경로는 이 PC 것 그대로
    assert {k: new[k] for k in ("inputs", "outputs", "names", "opc_tags", "opc_delay_ms")} == {k: MAP[k] for k in ("inputs", "outputs", "names", "opc_tags", "opc_delay_ms")}
    assert connio.diff(MAP, {**DEF, "fio_port": 504}, got) == []


@pytest.mark.parametrize("enc", ["utf-8-sig", "cp949", "utf-16"])
def test_csv_round_trips_in_any_excel_encoding(tmp_path, enc):
    re_enc = lambda b: b.decode("utf-8-sig").encode(enc)                       # noqa: E731
    io_ = _load(tmp_path, "io.csv", re_enc(connio.io_csv(MAP)))
    assert io_["mapping"]["inputs"] == MAP["inputs"] and io_["mapping"]["names"]["X0"] == MAP["names"]["X0"] and "opc_tags" not in io_["mapping"]
    assert connio.diff(MAP, DEF, io_) == []
    opc = _load(tmp_path, "opc.csv", re_enc(connio.opc_csv(MAP)))
    assert opc["mapping"]["opc_tags"] == MAP["opc_tags"] and connio.diff(MAP, DEF, opc) == []


def test_old_export_file_still_imports(tmp_path):
    old = {"작업": "t", "스캔_ms": 20, "modbus": {"역할": "tcp_client", "마스터": {"host": "10.0.0.2", "port": 504, "unit": 1}}, "opc_ua": {"host": "127.0.0.1", "port": 4841}, "mapping": {"inputs": {"X1": 1}}, "names": {"X1": "센서"}}
    got = _load(tmp_path, "o.json", json.dumps(old, ensure_ascii=False).encode())
    assert got["settings"]["fio_host"] == "10.0.0.2" and got["settings"]["opc_port"] == 4841 and got["mapping"]["names"] == {"X1": "센서"}
    assert any("Modbus 주소: 127.0.0.1 → 10.0.0.2" in x for x in connio.diff({}, DEF, got))


@pytest.mark.parametrize("name,data,why", [
    ("a.json", b'{"x": 1}', "연결 설정 파일이 아닙니다"), ("a.json", b"{", "깨져"), ("a.csv", "가,나\n1,2\n".encode(), "모르는 표"),
    ("a.csv", "장치,종류,Modbus 표,주소,이름\nQQ,센서,Discrete Input,1,\n".encode(), "장치가 아닙니다"), ("a.csv", "장치,종류,Modbus 표,주소,이름\nX1,센서,Discrete Input,가,\n".encode(), "숫자가 아닙니다"),
    ("a.csv", "OPC 태그,장치,형식,방향,배율,이름\nA,X0,비트,,,\nA,X1,비트,,,\n".encode(), "겹칩니다")])
def test_bad_files_say_why(tmp_path, name, data, why):
    with pytest.raises(ValueError, match=why):
        _load(tmp_path, name, data)


def test_mx_addresses():
    assert connio.mx_dev("X", 32) == "X20" and connio.mx_dev("M", 32) == "M32"


MDB = Path(r"C:\MELSEC\MX OPC Server 6.10\MXConfigurator_FIO.mdb")


@pytest.mark.skipif(os.name != "nt" or not MDB.exists(), reason="MX OPC Server가 깔린 PC에서만")
def test_mx_opc_mdb_round_trip(tmp_path):
    before = MDB.read_bytes()
    out = tmp_path / "한글 이름.mdb"
    r = connio.write_mdb(MDB, out, MAP)
    assert r["tags"] == 3 and r["device"] == "Dev01" and r["scaled"] == 1 and MDB.read_bytes() == before      # 본은 그대로
    got = connio.load(out)
    assert [(t["name"], t["dev"], t["type"]) for t in got["mapping"]["opc_tags"]] == [("Z1_START", "X0", "bit"), ("Z1_LEVEL", "D10", "word"), ("Z1_CMD", "D20", "word")]
    assert got["mapping"]["names"]["X0"] == MAP["names"]["X0"]
    assert connio.diff(MAP, DEF, got) == []                                    # 배율·방향은 이 프로젝트가 알던 것을 지킨다
    r = connio.write_mdb(MDB, out, MAP, {"fio_host": "10.0.0.5", "fio_port": 504})          # Modbus 장치도 같이
    assert r["tags"] == 3 and r["modbus"] == 4 and not r["modbus_on"]                     # OPC로 붙는 프로젝트라 꺼 둔 채로
    d = connio.read_mdb(out)
    mb = next(v for v in d["devices"] if v["Name"] == connio.MB_NAME)
    assert mb["DeviceType"] == 1 and (mb["PRM_HostAddress"], mb["PRM_DestinationPortNumber"]) == ("10.0.0.5", 504)
    assert sorted((t["LocationType"], t["StartingAddress"], t["AccessRights"], t["BasicDataType"]) for t in d["tags"] if t["ParentID"] == mb["ID"]) == [(0, 3, 3, 1), (1, 0, 1, 1), (1, 10, 1, 1), (3, 1, 1, 2)]
    got = connio.load(out, DEF, MAP)
    assert got["settings"] == {"fio_host": "10.0.0.5", "fio_port": 504} and {s: got["mapping"][s] for s in connio.SECTS} == {s: MAP[s] for s in connio.SECTS}
    again = tmp_path / "again.mdb"
    only = {**MAP, "opc_tags": []}                                                        # Modbus로만 붙는 프로젝트: 켠 채로, 있던 장치는 다시 쓴다
    r = connio.write_mdb(out, again, only, {"fio_host": "127.0.0.1", "fio_port": 502})
    d = connio.read_mdb(again)
    assert r["modbus_on"] and sum(v["Name"] == connio.MB_NAME for v in d["devices"]) == 1
    assert {s: connio.load(again, DEF, only)["mapping"][s] for s in connio.SECTS} == {s: MAP[s] for s in connio.SECTS}
    with pytest.raises(ValueError, match="다른 이름"):
        connio.write_mdb(out, out, MAP)


from test_lesson import api  # noqa: E402,F401


def test_import_applies_and_keeps_a_backup(api, tmp_path):  # noqa: F811
    cur = json.loads(json.dumps(api._rt.mapping))
    f = tmp_path / "opc.csv"
    f.write_bytes(connio.opc_csv(MAP))
    c = api.conn_import_check(str(f))
    assert c["ok"] and any("OPC UA 태그" in x for x in c["diff"]) and api._rt.mapping == cur      # 고르기만 해서는 안 바뀐다
    r = api.conn_import_apply(str(f))
    assert r["ok"] and [t["name"] for t in api._rt.mapping["opc_tags"]] == ["Z1_START", "Z1_LEVEL", "Z1_CMD"]
    assert api._rt.mapping["inputs"] == cur["inputs"]                                               # 태그표는 Modbus 표를 건드리지 않는다
    assert api.conn_import_check(str(f))["diff"] == [] and not api.conn_import_apply(str(tmp_path / "없음.json"))["ok"]
