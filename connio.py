"""Modbus · OPC UA 설정 내보내기 · 가져오기 — 사용자(2026-12-07): "modbus opcua 설정사항도 export import할수 있도록" (MX OPC Configurator 화면과 함께).

네 가지 파일:
  json  전체(역할 · 주소 · 포트 · I/O 표 · 이름 · OPC 태그 · 지연) — 앱끼리 그대로 옮기기
  io    Modbus 주소표 CSV · opc   OPC UA 태그표 CSV — 엑셀에서 고쳐 다시 가져오기
  mdb   미쓰비시 MX OPC Server의 설정(MX OPC Configurator) — 태그를 주고받는다
.mdb의 모양은 이 PC의 MX OPC Server 6.10이 만든 파일 둘에서 확인했다(MX_DataTagsRoot: RegisterName + StartingAddress, X·Y는 AddressBase 1 = 16진, BasicDataType 1 = 비트 · 2 = 워드).
Modbus 장치(DeviceType 1)의 모양은 사용자가 MX OPC Configurator에서 만들어 준 파일에서 — 장치 한 줄은 mx_modbus_device.json, 태그의 LocationType 0 Coil · 1 Input · 3 Input Register · 4 Holding Register.
StartingAddress는 0부터(MXRuntime.dll이 태그의 주소를 빼거나 더하지 않고 그대로 보낸다 — 실제 통신으로는 확인 전).
32비트 PowerShell + Jet 4.0(Windows에 들어 있다)으로 읽고 쓴다 — 새 의존성 없음. 원래 설정 파일은 건드리지 않고 늘 사본에 쓴다.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from gxw_ladder.plc import parse_dev
from worksave import CONN_KEYS

SECTS = ("inputs", "outputs", "input_registers", "holding_registers")
KIND = {"inputs": ("센서", "Discrete Input"), "outputs": ("액추에이터", "Coil"), "input_registers": ("아날로그 센서", "Input Register"), "holding_registers": ("아날로그 출력", "Holding Register")}
EXTRA = ("scan_ms", "opc_delay_ms", "plc_time_scale")
TYPE_KO = {"bit": "비트", "word": "정수", "float": "실수"}
DIR_KO = {"to_plc": "Factory IO → PLC", "from_plc": "PLC → Factory IO", "": "양쪽"}
IO_HEAD = ["장치", "종류", "Modbus 표", "주소", "이름"]
OPC_HEAD = ["OPC 태그", "장치", "형식", "방향", "배율", "이름"]
HEX = ("X", "Y", "B", "W")
MX_REG = ("X", "Y", "M", "L", "B", "D", "W", "R", "ZR")
MB_NAME = "GXW_Modbus"                                       # 앱이 .mdb에 넣는 Modbus 장치의 이름
MB_LOC = {"outputs": 0, "inputs": 1, "input_registers": 3, "holding_registers": 4}
BIT_REG = ("X", "Y", "M", "L", "B", "F", "S", "SM")


# ---------------------------------------------------------------- 내보내기
def dump(mapping: dict, settings: dict, title: str) -> dict:
    m = mapping or {}
    return {"format": "gxw-connection", "version": 1, "title": title,
            "settings": {k: settings[k] for k in CONN_KEYS if k in settings},
            "mapping": {**{s: m.get(s) or {} for s in SECTS}, "names": m.get("names") or {}, "opc_tags": m.get("opc_tags") or [], **{k: m[k] for k in EXTRA if m.get(k) is not None}}}


def _csv(head, rows) -> bytes:
    b = io.StringIO()
    w = csv.writer(b, lineterminator="\r\n")
    w.writerow(head)
    w.writerows(rows)
    return b.getvalue().encode("utf-8-sig")                  # 엑셀이 한글을 바로 읽는다


def io_csv(mapping) -> bytes:
    names = mapping.get("names") or {}
    return _csv(IO_HEAD, [[d, *KIND[s], a, names.get(d, "")] for s in SECTS for d, a in sorted((mapping.get(s) or {}).items(), key=lambda x: x[1])])


def tags_of(mapping) -> list[dict]:
    """OPC로 나가는 태그 — 이름 붙은 태그가 없으면 I/O 표의 장치 이름 그대로"""
    t = mapping.get("opc_tags") or []
    if t:
        return t
    return [{"name": d, "dev": d, "type": "bit" if s in ("inputs", "outputs") else "word", "dir": "to_plc" if s.startswith("input") else "from_plc"} for s in SECTS for d in (mapping.get(s) or {})]


def opc_csv(mapping) -> bytes:
    names = mapping.get("names") or {}
    return _csv(OPC_HEAD, [[t["name"], t["dev"], TYPE_KO.get(t.get("type"), "비트"), DIR_KO.get(t.get("dir") or "", ""), t.get("scale") or "", names.get(t["dev"], "")] for t in tags_of(mapping)])


# ---------------------------------------------------------------- 가져오기
def _text(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("글자를 읽지 못했습니다 — CSV를 UTF-8로 저장해 다시 하세요")


def _dev(d) -> str:
    d = str(d or "").strip().upper()
    m = re.fullmatch(r"([A-Z]+)0+([0-9A-F]+)", d)            # X00 → X0
    d = m.group(1) + m.group(2) if m else d
    try:
        parse_dev(d)
    except (ValueError, TypeError):
        raise ValueError(f"'{d}'는 PLC 장치가 아닙니다") from None
    return d


def clean_tags(rows, names=None) -> list[dict]:
    """[{name, dev, type, dir, scale}] 검사 — 이름이 비거나 겹치면 ValueError"""
    out, seen = [], set()
    for n, t in enumerate(rows, 1):
        name = str(t.get("name") or "").strip()
        if not name:
            raise ValueError(f"{n}번째 태그의 이름이 비어 있습니다")
        if name in seen:
            raise ValueError(f"태그 이름이 겹칩니다: {name}")
        seen.add(name)
        x = {"name": name, "dev": _dev(t.get("dev")), "type": t.get("type") if t.get("type") in TYPE_KO else "bit"}
        if t.get("dir") in ("to_plc", "from_plc"):
            x["dir"] = t["dir"]
        if x["type"] == "float":
            try:
                x["scale"] = float(t.get("scale") or 1) or 1.0
            except (TypeError, ValueError):
                raise ValueError(f"{name}의 배율 '{t.get('scale')}'이(가) 숫자가 아닙니다") from None
        out.append(x)
    return out


def _clean_map(m: dict) -> dict:
    out = {}
    for s in SECTS:
        if s in m:
            out[s] = {}
            for d, a in (m[s] or {}).items():
                try:
                    out[s][_dev(d)] = int(a)
                except (TypeError, ValueError) as e:
                    raise ValueError(str(e) if "장치" in str(e) else f"{d}의 주소 '{a}'가 숫자가 아닙니다") from None
                if not 0 <= out[s][_dev(d)] <= 65535:
                    raise ValueError(f"주소는 0~65535: {d} → {a}")
    if "names" in m:
        out["names"] = {str(k).strip().upper(): str(v).strip() for k, v in (m["names"] or {}).items() if str(v).strip()}
    if "opc_tags" in m:
        out["opc_tags"] = clean_tags(m["opc_tags"] or [])
    for k in EXTRA:
        if m.get(k) is not None:
            out[k] = float(m[k]) if k == "plc_time_scale" else int(m[k])
    return out


def load(path, defaults: dict | None = None, cur: dict | None = None) -> dict:
    """파일 → {kind, settings, mapping(바꿀 것만), notes}. 못 읽으면 ValueError(사람이 읽을 글)"""
    p = Path(path)
    if p.suffix.lower() == ".mdb":
        return _from_mdb(p, cur or {})
    text = _text(p.read_bytes())
    if text.lstrip().startswith("{"):
        return _from_json(text, defaults or {})
    return _from_csv(text)


def _from_json(text, defaults) -> dict:
    try:
        d = json.loads(text)
    except ValueError:
        raise ValueError("설정 파일이 깨져 있습니다") from None
    m, st = d.get("mapping"), d.get("settings") or {}
    if not isinstance(m, dict):
        raise ValueError("연결 설정 파일이 아닙니다 — 이 앱에서 내보낸 .json인지 확인하세요")
    if d.get("format") != "gxw-connection":                  # 예전에 내보낸 '연결설정.json'
        mb, ua = d.get("modbus") or {}, d.get("opc_ua") or {}
        ms, sl = mb.get("마스터") or {}, mb.get("슬레이브") or {}
        st = {"mb_role": mb.get("역할"), "mb_master": ms.get("방식"), "fio_host": ms.get("host"), "fio_port": ms.get("port"), "fio_unit": ms.get("unit"), "mb_serial": ms.get("직렬 포트"), "mb_baud": ms.get("baud"),
              "mb_parity": ms.get("parity"), "mb_stopbits": ms.get("stopbits"), "mb_slave": sl.get("방식"), "mb_srv_host": sl.get("host"), "mb_srv_port": sl.get("port"), "mb_srv_unit": sl.get("unit"),
              "mb_serial_slave": sl.get("직렬 포트"), "opc_host": ua.get("host"), "opc_port": ua.get("port"), "scan_ms": d.get("스캔_ms"), "open_autoconnect": d.get("열 때 자동 연결")}
        m = {**m, "names": d.get("names") or {}}
    out = {}
    for k, v in st.items():
        if k not in CONN_KEYS or v is None:
            continue
        want = type(defaults[k]) if k in defaults else type(v)
        try:
            out[k] = bool(v) if want is bool else want(v)
        except (TypeError, ValueError):
            raise ValueError(f"설정 {k}의 값 '{v}'이(가) 잘못됐습니다") from None
        if k.endswith("_port") and not 1 <= int(out[k]) <= 65535:
            raise ValueError(f"포트는 1~65535: {v}")
    return {"kind": "전체 연결 설정", "settings": out, "mapping": _clean_map(m), "notes": []}


def _from_csv(text) -> dict:
    delim = "\t" if text.split("\n", 1)[0].count("\t") > text.split("\n", 1)[0].count(",") else ","
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=delim) if any(c.strip() for c in r)]
    head = [c.strip() for c in rows[0]] if rows else []
    recs = [dict(zip(head, [c.strip() for c in r])) for r in rows[1:]]
    if "OPC 태그" in head and "장치" in head:
        ty, di = {v: k for k, v in TYPE_KO.items()}, {v: k for k, v in DIR_KO.items()}
        tags = clean_tags([{"name": r.get("OPC 태그"), "dev": r.get("장치"), "type": ty.get(r.get("형식"), r.get("형식")), "dir": di.get(r.get("방향"), r.get("방향")), "scale": r.get("배율")} for r in recs])
        if not tags:
            raise ValueError("태그가 하나도 없습니다")
        return {"kind": "OPC UA 태그표", "settings": {}, "mapping": {"opc_tags": tags, "names": {t["dev"]: r["이름"] for t, r in zip(tags, recs) if r.get("이름")}}, "notes": []}
    if "Modbus 표" in head and "주소" in head and "장치" in head:
        tb = {v[1]: s for s, v in KIND.items()}
        m: dict = {s: {} for s in SECTS}
        names = {}
        for n, r in enumerate(recs, 2):
            s = tb.get(r.get("Modbus 표"))
            if not s:
                raise ValueError(f"{n}번째 줄의 'Modbus 표'가 '{r.get('Modbus 표')}'입니다 — {' · '.join(tb)} 가운데 하나")
            if r["장치"] in m[s]:
                raise ValueError(f"장치가 겹칩니다: {r['장치']}")
            m[s][r["장치"]] = r["주소"]
            if r.get("이름"):
                names[_dev(r["장치"])] = r["이름"]
        if not recs:
            raise ValueError("표가 비어 있습니다")
        return {"kind": "Modbus 주소표", "settings": {}, "mapping": _clean_map({**m, "names": names}), "notes": []}
    raise ValueError("모르는 표입니다 — 이 앱에서 내보낸 Modbus 주소표 · OPC UA 태그표 CSV의 첫 줄(제목)을 그대로 두어야 합니다")


def merge(cur: dict, new: dict) -> dict:
    """지금 매핑 + 가져온 것 → 저장할 매핑. 표·태그는 통째로 바꾸고 이름은 덮어 더한다"""
    out = {**cur, **{k: v for k, v in new.items() if k not in ("names", "_mx")}}
    out["names"] = {**(cur.get("names") or {}), **(new.get("names") or {})}
    old = {t["dev"]: t for t in cur.get("opc_tags") or []}
    for t in out.get("opc_tags") or []:                      # 방향을 모르는 태그(MX OPC)는 지금 것 · 장치로
        if "dir" not in t:
            d = (old.get(t["dev"]) or {}).get("dir") or ("to_plc" if t["dev"][0] == "X" else "from_plc" if t["dev"][0] == "Y" else "")
            if d:
                t["dir"] = d
        if new.get("_mx") and (old.get(t["dev"]) or {}).get("type") == "float":
            t.update(type="float", scale=old[t["dev"]].get("scale") or 1.0)      # MX OPC에는 배율이 없다 — 이 프로젝트가 알던 것을 지킨다
    return out


SET_KO = {"fio_host": "Modbus 주소", "fio_port": "Modbus 포트", "fio_unit": "Slave ID", "mb_role": "Modbus 역할", "mb_srv_host": "Modbus 서버 주소", "mb_srv_port": "Modbus 서버 포트", "mb_srv_unit": "슬레이브 번호",
          "mb_serial": "직렬 포트", "mb_serial_slave": "직렬 포트(슬레이브)", "mb_baud": "속도", "mb_parity": "패리티", "mb_stopbits": "정지 비트", "opc_host": "OPC UA 주소", "opc_port": "OPC UA 포트", "scan_ms": "스캔 주기",
          "open_autoconnect": "열 때 자동 연결", "open_autorun": "열 때 자동 가동", "fio_speed": "Factory IO 배속", "mb_master": "Modbus 마스터 방식", "mb_slave": "Modbus 슬레이브 방식"}
SECT_KO = {"inputs": "센서 → PLC", "outputs": "PLC → 액추에이터", "input_registers": "아날로그 센서 → PLC", "holding_registers": "PLC → 아날로그 출력"}


def diff(cur: dict, settings: dict, got: dict) -> list[str]:
    """바뀌는 것만 사람 말로"""
    out, new = [], merge(json.loads(json.dumps(cur)), json.loads(json.dumps(got["mapping"])))
    for k, v in got["settings"].items():
        if settings.get(k) != v:
            out.append(f"{SET_KO.get(k, k)}: {settings.get(k) if settings.get(k) not in ('', None) else '(없음)'} → {v if v != '' else '(없음)'}")

    def table(title, a, b):
        add, rem, chg = len(b.keys() - a.keys()), len(a.keys() - b.keys()), sum(1 for k in a.keys() & b.keys() if a[k] != b[k])
        if add or rem or chg:
            out.append(f"{title}: " + " · ".join(x for x in (f"더하기 {add}" if add else "", f"빼기 {rem}" if rem else "", f"바꾸기 {chg}" if chg else "") if x) + f" ({len(a)} → {len(b)}개)")
    for s in SECTS:
        table(SECT_KO[s], cur.get(s) or {}, new.get(s) or {})
    key = lambda ts: {t["name"]: (t["dev"], t.get("type"), t.get("dir"), t.get("scale")) for t in ts or []}      # noqa: E731
    table("OPC UA 태그", key(cur.get("opc_tags")), key(new.get("opc_tags")))
    table("이름(메모)", cur.get("names") or {}, new.get("names") or {})
    for k, t in (("opc_delay_ms", "OPC 신호 지연(ms)"), ("plc_time_scale", "PLC 시간 배율"), ("scan_ms", "이 프로젝트의 스캔 주기(ms)")):
        if k in new and new[k] != cur.get(k):
            out.append(f"{t}: {cur.get(k) if cur.get(k) is not None else '(없음)'} → {new[k]}")
    return out


# ---------------------------------------------------------------- MX OPC Server (.mdb)
_PS = r"""param($f, $job)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$j = [IO.File]::ReadAllText($job, [Text.Encoding]::UTF8) | ConvertFrom-Json
$c = New-Object System.Data.OleDb.OleDbConnection("Provider=Microsoft.Jet.OLEDB.4.0;Data Source=$f" + $(if ($j.op -eq 'read') { ';Mode=Read' } else { '' }))
$c.Open()
function Query($q) { $m = $c.CreateCommand(); $m.CommandText = $q; $r = $m.ExecuteReader(); $o = @(); while ($r.Read()) { $h = [ordered]@{}; for ($i = 0; $i -lt $r.FieldCount; $i++) { $v = $r.GetValue($i); $h[$r.GetName($i)] = $(if ($v -is [DBNull]) { $null } else { $v }) }; $o += [pscustomobject]$h }; $r.Close(); ,$o }
function Exec($q, $ps) { $m = $c.CreateCommand(); $m.CommandText = $q; $m.Transaction = $tx; foreach ($p in $ps) { [void]$m.Parameters.AddWithValue('?', $(if ($null -eq $p) { [DBNull]::Value } else { $p })) }; [void]$m.ExecuteNonQuery() }
try {
  if ($j.op -eq 'read') {
    @{ devices = (Query 'SELECT ID, Name, PRM_UnitType, DeviceType, PRM_HostAddress, PRM_DestinationPortNumber, [Sequence] FROM MX_Channel_Devices ORDER BY ID')
       tags = (Query 'SELECT ID, ParentID, Name, Description, RegisterName, StartingAddress, BasicDataType, AccessRights, LocationType FROM MX_DataTagsRoot ORDER BY [Sequence]')
       polls = (Query 'SELECT ID, PrimaryRate FROM MX_PollRateDefinitions ORDER BY PrimaryRate, ID')
       max = (Query 'SELECT MAX(ID) AS id, MAX([Sequence]) AS seq FROM MX_DataTagsRoot') } | ConvertTo-Json -Depth 5 -Compress
  } else {
    $tx = $c.BeginTransaction()
    Exec 'DELETE FROM MX_DataTagsRoot WHERE ParentID = ?' @([int]$j.device)
    if ($j.mb) {
      Exec 'DELETE FROM MX_DataTagsRoot WHERE ParentID = ?' @([int]$j.mb.id)
      if ($j.mb.new) {
        $cols = @(); $vals = @()
        foreach ($p in $j.mb.row.PSObject.Properties) { $cols += $p.Name; $v = $p.Value[1]; $vals += ,$(if ($null -eq $v) { $null } else { [Convert]::ChangeType($v, [Type]("System." + $p.Value[0])) }) }
        Exec ('INSERT INTO MX_Channel_Devices ([' + ($cols -join '],[') + ']) VALUES (' + ((@('?') * $cols.Count) -join ',') + ')') $vals
        Exec "UPDATE IDSequences SET ID = ? WHERE SeqName = 'MX_Channel_Devices'" @([int]$j.mb.id + 1)
        Exec "UPDATE IDSequences SET ID = ? WHERE SeqName = '`$MX_Channel_Devices'" @([int]$j.mb.seq + 1)
      } else { Exec 'UPDATE MX_Channel_Devices SET PRM_HostAddress = ?, PRM_DestinationPortNumber = ?, Enable = ? WHERE ID = ?' @([string]$j.mb.host, [int]$j.mb.port, [bool]$j.mb.on, [int]$j.mb.id) }
    }
    foreach ($t in $j.tags) {
      $cols = 'ID','ParentID','Name','Sequence','Description','Enable','StartingAddress','BasicDataType','AdvancedDataType','UseAdvancedDataType','DataLength','VectorNumElements','AccessRights','SwapWBOrder','ConvertToWord','GenerateAlarms','Simulate','Status','Monitor','PollRateDefinition','UseConversion','RegisterName','AddressDatatype','AddressBase','VectorLowerBound','ManualValue','ManualValueLong','ManualValueDouble','ManualValueBool','BitOffset','Deadband','LocationType','BitField','BitNumber','BitCount','BitAccess','PXTagNo','PXOffset'
      $vals = @([int]$t.id, [int]$t.dev, [string]$t.name, [int]$t.seq, $(if ($t.desc) { [string]$t.desc } else { $null }), $true, [int]$t.addr, [int]$t.type, [int]$t.adv, $false, 10, 20, [int16]$t.rw, $false, $false, $false, $false, 0, $true, $(if ($t.poll) { [int]$t.poll } else { $null }), $false, [string]$t.reg, [int]$t.adt, [int]$t.base, 0, $false, 0, [double]0, $false, 0, [single]0, [int]$t.loc, $false, 0, 1, $false, 0, 0)
      Exec ('INSERT INTO MX_DataTagsRoot ([' + ($cols -join '],[') + ']) VALUES (' + ((@('?') * $cols.Count) -join ',') + ')') $vals
    }
    Exec "UPDATE IDSequences SET ID = ? WHERE SeqName = 'MX_DataTagsRoot'" @([int]$j.nextid)
    Exec "UPDATE IDSequences SET ID = ? WHERE SeqName = '`$MX_DataTagsRoot'" @([int]$j.nextseq)
    $tx.Commit()
    '{"ok": true}'
  }
} finally { $c.Close() }
"""


def _mdb(path, job: dict) -> dict:
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "SysWOW64" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if os.name != "nt" or not exe.exists():
        raise ValueError("MX OPC 설정(.mdb)은 64비트 Windows에서만 다룰 수 있습니다")
    d = Path(tempfile.mkdtemp(prefix="gxw-mdb-"))
    try:
        (d / "a.ps1").write_text(_PS, encoding="utf-8-sig")
        (d / "j.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([str(exe), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(d / "a.ps1"), str(path), str(d / "j.json")], capture_output=True, timeout=120, creationflags=0x08000000)
        out = r.stdout.decode("utf-8", "replace").strip().lstrip("\ufeff")
        if r.returncode or not out.startswith("{"):
            err = " ".join(r.stderr.decode("cp949", "replace").split())
            raise ValueError("MX OPC 설정을 다루지 못했습니다" + (f" — {err[:240]}" if err else ""))
        return json.loads(out)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _list(x) -> list:
    """PowerShell의 ConvertTo-Json은 배열을 {value, Count}로 감쌀 때가 있다"""
    if isinstance(x, dict) and "value" in x:
        x = x["value"]
    return x if isinstance(x, list) else [x] if x else []


def read_mdb(path) -> dict:
    with tempfile.TemporaryDirectory(prefix="gxw-mdb-") as t:      # MX OPC Configurator가 열어 둔 파일도 읽게 사본으로
        f = Path(t) / "a.mdb"
        shutil.copyfile(path, f)
        d = _mdb(f, {"op": "read"})
    return {k: _list(d.get(k)) for k in ("devices", "tags", "polls", "max")}


def mx_dev(reg, addr) -> str:
    return f"{reg}{int(addr):X}" if reg in HEX else f"{reg}{int(addr)}"


def _device(d) -> dict:
    """쓸 장치: GX Simulator2(UnitType 48) → 태그가 있는 것 → 첫째"""
    devs = [v for v in d["devices"] if not v.get("DeviceType")]      # 0 = 미쓰비시 PLC · 1 = Modbus
    if not devs:
        raise ValueError("MX OPC 설정에 장치(Device)가 없습니다 — MX OPC Configurator에서 장치를 하나 만든 뒤 다시 하세요")
    has = {t["ParentID"] for t in d["tags"]}
    return min(devs, key=lambda v: (v.get("PRM_UnitType") != 48, v["ID"] not in has, v["ID"]))


def _from_mdb(p, cur) -> dict:
    d = read_mdb(p)
    plc = [v for v in d["devices"] if not v.get("DeviceType")]
    dv = _device({**d, "devices": [v for v in plc if any(t["ParentID"] == v["ID"] for t in d["tags"])] or plc}) if plc else {"ID": -1, "Name": ""}
    rows, skip, names = [], [], {}
    for t in d["tags"]:
        reg = str(t["RegisterName"] or "").strip().upper()
        if t["ParentID"] != dv["ID"]:
            continue
        if reg not in MX_REG:
            skip.append(t["Name"])
            continue
        dev = mx_dev(reg, t["StartingAddress"])
        rows.append({"name": t["Name"], "dev": dev, "type": "bit" if reg in BIT_REG else "word"})
        if t.get("Description"):
            names[dev] = t["Description"]
    mb, mset, mnote = _modbus_of(d, {**{t["name"]: t["dev"] for t in cur.get("opc_tags") or []}, **{r["name"]: r["dev"] for r in rows}})
    if not rows and not mb:
        raise ValueError("이 MX OPC 설정에는 가져올 태그가 없습니다" + (f" — {mnote[0]}" if mnote else ""))
    m = {**mb, "names": names, "_mx": True, **({"opc_tags": clean_tags(rows)} if rows else {})}
    return {"kind": "MX OPC Server 설정 (" + " + ".join(x for x in (dv["Name"] if rows else "", "Modbus" if mb else "") if x) + ")", "settings": mset, "mapping": m, "notes": mnote + ([f"읽지 못해 뺀 태그 {len(skip)}개: {', '.join(skip[:5])}"] if skip else [])}


def _modbus_of(d, known: dict) -> tuple[dict, dict, list]:
    """Modbus 장치의 태그 → (I/O 표 넷, 주소·포트 설정, 알릴 것). 태그 이름이 PLC 장치(X0)이거나 아는 OPC 태그 이름일 때만 이을 수 있다"""
    devs = sorted((v for v in d["devices"] if v.get("DeviceType") == 1), key=lambda v: (v["Name"] != MB_NAME, v["ID"]))
    sect = {v: k for k, v in MB_LOC.items()}
    for v in devs:
        tags = [t for t in d["tags"] if t["ParentID"] == v["ID"]]
        out: dict = {s: {} for s in SECTS}
        lost = []
        for t in tags:
            dev = known.get(t["Name"])
            if not dev and re.fullmatch(rf"({'|'.join(MX_REG)})[0-9A-F]+", str(t["Name"]).upper()):
                try:
                    dev = _dev(t["Name"])
                except ValueError:
                    dev = None
            s = sect.get(t.get("LocationType"))
            if dev and s:
                out[s][dev] = int(t["StartingAddress"])
            else:
                lost.append(t["Name"])
        if any(out.values()):
            return out, {"fio_host": v["PRM_HostAddress"], "fio_port": int(v["PRM_DestinationPortNumber"])}, [f"Modbus 태그 {len(lost)}개는 어느 PLC 장치인지 몰라 뺐습니다: {', '.join(lost[:5])}"] if lost else []
        if tags:
            return {}, {}, [f"Modbus 장치 {v['Name']}의 태그는 이름이 PLC 장치(X0 …)가 아니어서 잇지 못했습니다: {', '.join(lost[:5])}"]
    return {}, {}, []


def find_mdb() -> Path | None:
    """이 PC의 MX OPC Server 설정 가운데 가장 최근 것(사본의 본)"""
    best = [f for r in (Path(r"C:\MELSEC"), Path(r"C:\Program Files (x86)\MELSEC")) if r.is_dir() for d in r.glob("MX OPC Server*") for f in d.glob("*.mdb")]
    return max(best, key=lambda f: f.stat().st_mtime, default=None)


def write_mdb(template, out, mapping, settings: dict | None = None) -> dict:
    """본(template)의 사본에 이 프로젝트의 태그를 넣어 out에 저장 → {tags, skipped, device, scaled}"""
    template, out = Path(template), Path(out)
    if out.exists() and out.resolve() == template.resolve():
        raise ValueError("지금 쓰는 MX OPC 설정 위에는 쓰지 않습니다 — 다른 이름으로 저장하세요")
    if out.with_suffix(".ldb").exists():
        raise ValueError("그 파일을 MX OPC Configurator가 열어 두고 있습니다 — 닫거나 다른 이름으로 저장하세요")
    d = read_mdb(template)
    dv = _device(d)
    mx = d["max"][0] if d["max"] else {}
    i, q = int(mx.get("id") or 0), int(mx.get("seq") or 0)
    names, rows, skip, scaled, seen = mapping.get("names") or {}, [], [], 0, set()
    for t in tags_of(mapping):
        m = re.fullmatch(r"([A-Z]+)([0-9A-F]+)", t["dev"])
        reg = m.group(1) if m else ""
        if reg not in MX_REG:                                # B·X의 16진 자리와 겹치는 이름(BA0)
            m = next((re.fullmatch(rf"({r})([0-9A-F]+)", t["dev"]) for r in HEX if re.fullmatch(rf"({r})([0-9A-F]+)", t["dev"])), None)
            reg = m.group(1) if m else ""
        name = re.sub(r"[^\w]+", "_", t["name"])
        if not reg or name.lower() in seen:
            skip.append(t["name"])
            continue
        seen.add(name.lower())
        i, q = i + 1, q + 1
        bit = reg in BIT_REG
        scaled += t.get("type") == "float"
        rows.append({"id": i, "seq": q, "name": name, "desc": str(names.get(t["dev"], ""))[:120], "reg": reg, "addr": int(m.group(2), 16 if reg in HEX else 10),
                     "type": 1 if bit else 2, "adt": 0 if bit else 1, "base": 1 if reg in HEX else 0})
    poll = d["polls"][0]["ID"] if d["polls"] else 1
    rows = [{**r, "dev": dv["ID"], "adv": 65537, "rw": 3, "loc": 4, "poll": poll} for r in rows]
    # Modbus 장치: 앱의 Modbus 주소표 그대로(Factory IO의 Modbus 서버에 붙는다) — OPC로 붙는 프로젝트면 꺼 둔 채로 넣는다(없는 서버에 계속 붙으려 하지 않게)
    st, mb, mbn = settings or {}, None, 0
    table = [(s, dd, a) for s in SECTS for dd, a in sorted((mapping.get(s) or {}).items(), key=lambda x: x[1])]
    if table and settings is not None:
        host, port, on = str(st.get("fio_host") or "127.0.0.1"), int(st.get("fio_port") or 502), not mapping.get("opc_tags")
        old = next((v for v in d["devices"] if v["Name"] == MB_NAME and v.get("DeviceType") == 1), None)
        mid, mseq = (old["ID"], old["Sequence"]) if old else (max(v["ID"] for v in d["devices"]) + 1, max(v["Sequence"] for v in d["devices"]) + 1)
        row = json.loads((Path(__file__).parent / "mx_modbus_device.json").read_text(encoding="utf-8"))
        for k, v in (("ID", mid), ("Name", MB_NAME), ("Sequence", mseq), ("Enable", on), ("PRM_HostAddress", host), ("PRM_DestinationPortNumber", port)):
            row[k][1] = v
        mb = {"id": mid, "seq": mseq, "new": old is None, "row": row, "host": host, "port": port, "on": on}
        by, used = {t["dev"]: re.sub(r"[^\w]+", "_", t["name"]) for t in mapping.get("opc_tags") or []}, set()
        for s, dd, a in table:
            nm = by.get(dd, dd)
            if nm.lower() in used:
                nm = f"{nm}_{s}"
            used.add(nm.lower())
            i, q = i + 1, q + 1
            bit = MB_LOC[s] < 2
            rows.append({"id": i, "seq": q, "dev": mid, "name": nm, "desc": f"{dd} {names.get(dd, '')}".strip()[:120], "reg": " ", "addr": int(a), "type": 1 if bit else 2, "adv": 65537 if bit else 65538, "adt": 0, "base": 0,
                         "rw": 3 if s in ("outputs", "holding_registers") else 1, "loc": MB_LOC[s], "poll": None})
            mbn += 1
    if not rows:
        raise ValueError("내보낼 태그가 없습니다 — I/O 매핑이나 OPC 태그를 먼저 채우세요")
    with tempfile.TemporaryDirectory(prefix="gxw-mdb-") as td:
        f = Path(td) / "a.mdb"
        shutil.copyfile(template, f)
        _mdb(f, {"op": "write", "device": dv["ID"], "mb": mb, "tags": rows, "nextid": i + 1, "nextseq": q + 1})
        got = [t for t in read_mdb(f)["tags"] if t["ParentID"] in (dv["ID"], (mb or {}).get("id"))]
        if len(got) != len(rows):
            raise ValueError(f"쓴 뒤 다시 읽으니 태그 수가 다릅니다 ({len(rows)} ≠ {len(got)})")
        shutil.copyfile(f, out)
    return {"tags": len(rows) - mbn, "skipped": skip, "device": dv["Name"], "scaled": scaled, "modbus": mbn, "modbus_on": bool(mb and mb["on"])}
