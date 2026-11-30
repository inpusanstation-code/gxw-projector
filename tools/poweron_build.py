"""power-on-io-prototype-2 → 명령 목록 + 매핑(I/O · 이름 · OPC 태그) 파일.
  python proto_build.py <앱 폴더> <prototype 폴더> <out 폴더>
"""
import collections
import csv
import io
import json
import re
import sys
from pathlib import Path

ROOT, SRC, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
from gxw_ladder import load_any  # noqa: E402
from gxw_ladder.gxw import load_gxw  # noqa: E402

# 레이블·FB는 앱이 .gxw를 읽을 때 푼다(gxw_ladder/fbflat.py) — 따로 고르지 않으면 모든 프로그램을 이은 '전체'
L = load_any(SRC / "intel_twin.gxw")
proj = load_gxw(SRC / "intel_twin.gxw")
il = "\n".join(str(i) for i in L.instructions) + "\n"
auto_names = dict(L.names)
rep = {"labels": auto_names, "instances": [n for n in auto_names.values()], "unknown": L.unknown}
print("프로그램:", L.title, "·", L.programs, "· FB:", L.fbs, "· 풀며 생긴 문제:", proj.notes)
if L.unknown:
    print("!! 모르는 코드가 남음:", L.unknown)


def text_of(p: Path) -> str:
    b = p.read_bytes()
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16")
    return b.decode("utf-8-sig")


# ---- 장치 이름: GX 코멘트(통합본에 읽어 넣는 것) → 태그 표의 설명 → FB 인스턴스의 레이블
names: dict[str, str] = {}
for row in csv.reader(io.StringIO(text_of(SRC / "io" / "GX_코멘트.csv")), delimiter="\t"):
    if len(row) >= 2 and re.fullmatch(r"[A-Z]+[0-9A-F]+", row[0].strip().upper()) and row[1].strip():
        names[row[0].strip().upper()] = re.sub(r"\s+", " ", row[1].strip())
tl = list(csv.DictReader(io.StringIO(text_of(SRC / "io" / "tag_list.csv"))))
for r in tl:
    d = (r.get("device") or "").strip().upper()
    if d and d not in names:
        c = " ".join(x for x in (r.get("comment_top"), r.get("comment_mid"), r.get("comment_bottom")) if x) or r.get("tag") or ""
        if c.strip():
            names[d] = c.strip()
for d, nm in auto_names.items():
    names.setdefault(d, nm)

# ---- OPC 태그: 브리지 설정(tools/gen_tags_yaml.py가 태그 표에서 만든 것) 그대로
yaml = (SRC / "bridge" / "tags.yaml").read_text(encoding="utf-8")
opc = []
for m in re.finditer(r"- \{name: (\S+), address: (\S+), type: (\w+)(?:, scale: ([\d.]+))?, direction: (\w+)\}", yaml):
    t = {"name": m.group(1), "dev": m.group(2).upper(), "type": m.group(3), "dir": m.group(5)}
    if m.group(4):
        t["scale"] = float(m.group(4))
    opc.append(t)
by_name = {t["name"]: t for t in opc}

# ---- 장면: OPC 항목 ↔ 장면 태그(종류 · 주소) → Modbus 표(장면 태그의 주소 그대로 — 드라이버를 Modbus로 바꿔 이을 때 쓴다)
raw = (SRC / "twin_pj_2.factoryio").read_bytes().decode("utf-8-sig", "replace")
Z = "00000000-0000-0000-0000-000000000000"
tags = {m.group(4): (m.group(1), m.group(2), int(m.group(3)))
        for m in re.finditer(r'<(\w+?(?:Input|Output))\b Name="([^"]*)" Address="(\d+)" Key="([^"]+)"', raw)}
items = re.findall(r'<Item\d+ InputPointIOKey="([^"]+)" OutputPointIOKey="([^"]+)" ItemName="ns=2;s=([^"]+)"', raw)
tables = {"inputs": {}, "outputs": {}, "input_registers": {}, "holding_registers": {}}
miss, nokey, kinds = [], [], collections.Counter()
for a, b, n in items:
    t = by_name.get(n)
    if not t:
        miss.append(n)
        continue
    key = a if a != Z else b
    tg = tags.get(key)
    if not tg:
        nokey.append(n)
        continue
    kind, tname, addr = tg
    kinds[kind] += 1
    binary = kind.startswith("Binary")
    table = ("inputs" if binary else "input_registers") if a != Z else ("outputs" if binary else "holding_registers")
    tables[table][t["dev"]] = addr
    t["fio"] = tname
mapping = dict(tables)
mapping["names"] = names
mapping["opc_tags"] = [{k: v for k, v in t.items() if k in ("name", "dev", "type", "scale", "dir")} for t in opc]   # dir: to_plc = Factory IO → PLC

OUT.mkdir(parents=True, exist_ok=True)
(OUT / "intel_twin.il.txt").write_text(il, encoding="utf-8")
(OUT / "intel_twin.map.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=1), encoding="utf-8")
(OUT / "labels.json").write_text(json.dumps(rep["labels"], ensure_ascii=False, indent=1), encoding="utf-8")
print("명령 줄", il.count("\n"), "· 레이블에 준 장치", len(auto_names))
print("이름", len(names), "· OPC 태그", len(opc), collections.Counter((t["type"], t["dir"]) for t in opc))
print("장면 OPC 항목", len(items), "· 브리지 설정에 없는 항목", miss, "· 장면 태그를 못 찾은 항목", nokey)
print("장면 태그 종류", dict(kinds), "· 표", {k: len(v) for k, v in tables.items()})
used = set(re.findall(r"\b([XY][0-9A-F]+)\b", il))
opcdev = {t["dev"] for t in opc}
print("래더가 쓰는 X·Y", len(used), "· 그중 OPC 태그에 없는 것", sorted(used - opcdev, key=lambda d: (d[0], int(d[1:], 16))))
