"""앱의 코드(창 없이, 데이터 폴더는 임시)로 세이브 파일을 만들고, 다른 빈 데이터 폴더에서 불러와 본다.
  python proto_save.py <앱 폴더> <prototype 폴더> <proto-out 폴더> <세이브 파일>
"""
import asyncio
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT, SRC, BUILT, SAVE = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
os.environ["PYTEST_CURRENT_TEST"] = "proto_save"          # 앱의 자동 저장·백그라운드 일을 쉬게
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
sys.stdout.reconfigure(encoding="utf-8")
import app  # noqa: E402
import newproject  # noqa: E402
import worksave  # noqa: E402

NAME = "intel_twin"
SCENE = SRC / "twin_pj_2.factoryio"
REAL_DATA = ROOT / "data"
OPC_PORT = int(sys.argv[5]) if len(sys.argv) > 5 else 4840


def make_api(data: Path):
    app.DATA = data
    app.SETTINGS_FILE = data / "settings.json"
    app.MAPS = data / "maps"
    app.EDITS = data / "edits"
    a = app.Api()
    a._mcp.file = data / "mcp.json"
    a._settings.update(open_autoconnect="none")
    return a


mapping = json.loads((BUILT / "intel_twin.map.json").read_text(encoding="utf-8"))
GXW = SRC / "intel_twin.gxw"
from gxw_ladder import fbflat  # noqa: E402

# ------------------------------------------------------------ 만들기: 원본 .gxw를 그대로 연다(레이블·FB는 앱이 푼다) + 매핑
d1 = Path(tempfile.mkdtemp(prefix="gxwsave-make-"))
api = make_api(d1)
mf = d1 / "maps" / newproject.map_file_name(str(GXW), f"{NAME} / {fbflat.ALL}")
mf.parent.mkdir(parents=True, exist_ok=True)
m = {k: mapping[k] for k in ("inputs", "outputs", "input_registers", "holding_registers", "names", "opc_tags")}
m["scene"] = str(SCENE)
mf.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
r = api.open_project(str(GXW))
assert r.get("ok"), r
assert api._map_file(api._loaded) == mf, (api._map_file(api._loaded), mf)
api._settings.update(open_autoconnect="opc", open_autorun=False, opc_host="127.0.0.1", opc_port=4840)
r = api.work_save({})
assert r.get("ok"), r
meta, parts = worksave.read(Path(r["path"]))
meta["agent_hist"] = []
SAVE.parent.mkdir(parents=True, exist_ok=True)
worksave.write(SAVE, meta, parts)
api.shutdown()
print("세이브:", SAVE, SAVE.stat().st_size, "바이트")
print("  안에:", {k: len(v) for k, v in parts.items()})
print("  meta:", {k: meta[k] for k in ("name", "title", "source", "program", "edited", "scene", "step_total", "io", "has")}, meta["conn"].get("open_autoconnect"))
print("  목록에 보이는 모습:", {k: v for k, v in (worksave.info(SAVE) or {}).items() if k in ("name", "scene_name", "step_total", "io", "connect", "has")})

# ------------------------------------------------------------ 빈 데이터 폴더에서 불러오기
d2 = Path(tempfile.mkdtemp(prefix="gxwsave-load-"))
meta2, parts2 = worksave.read(SAVE)
meta2["source"] = str(d2 / "없는 폴더" / (NAME + ".gxw"))          # 다른 PC처럼: 원본 .gxw가 그 자리에 없다 → 세이브 안의 것이 되살아나야 한다
meta2["conn"]["opc_port"] = OPC_PORT
test_save = d2 / "t.gxwsave"
worksave.write(test_save, meta2, parts2)
(d2 / "projects").mkdir(parents=True)
api = make_api(d2)
r = api.work_load(str(test_save))
assert r.get("ok"), r
if r.get("need_scene"):
    r = api.work_load(str(test_save), "keep")
w = r.get("work") or {}
print("\n불러오기:", {k: w.get(k) for k in ("name", "restored", "scene_note", "connect")})
L, rt = api._loaded, api._rt
print("  프로그램:", L.title, "명령", len(L.instructions), "· 장면:", rt.mapping.get("scene"))
print("  매핑:", {k: len(rt.mapping.get(k) or {}) for k in ("inputs", "outputs", "input_registers", "holding_registers", "names")}, "OPC 태그", len(rt.mapping.get("opc_tags") or []))
pj = api._project_json()
print("  스텝", pj.get("step_total"), "· 회로", len(pj.get("blocks") or []), "· 오류 있는 회로", sum(1 for b in pj.get("blocks") or [] if b.get("errors")), "· 모르는 코드", L.unknown,
      "· 프로그램 목록", L.programs, "· 원본", L.path)
# 고쳐 넣어도(편집본) 그대로인가 · .gxw로 다시 써지는가(Q03UDV 본 파일)
il0 = "\n".join(str(i) for i in L.instructions) + "\n"
ra = api.apply_il(il0.replace("END\n", "LD X0\nOUT M5999\nEND\n"))
print("  편집 넣기:", ra.get("ok"), ra.get("error") or "", "· 명령", len(api._loaded.instructions))
from gxw_ladder.gxwwrite import plan, template_cpu  # noqa: E402
for tm in (ROOT / "examples" / "train_Q03UDV_3.gxw", GXW):
    pl = plan(api._loaded.instructions, template_cpu(tm), tm)
    print("  .gxw로 쓰기 계획 (본 파일", tm.name + "):", "됨" if pl["ok"] else "안 됨", pl["errors"][:4])
out_gxw = d2 / "out.gxw"
re_ = api.export_gxw(str(ROOT / "examples" / "train_Q03UDV_3.gxw"), "MAIN", str(out_gxw))
print("  .gxw 내보내기:", {k: re_.get(k) for k in ("ok", "error", "steps", "same")})
if out_gxw.exists():
    import gxw_ladder  # noqa: E402
    back = gxw_ladder.load_any(str(out_gxw))
    a = [str(i) for i in api._loaded.instructions if i.op != "NOTE"]
    b = [str(i) for i in back.instructions if i.op != "NOTE"]
    print("  다시 읽으면 같은 명령인가:", a == b, len(a), len(b), "· 모르는 코드", back.unknown)

# ------------------------------------------------------------ 돌려 보기(시뮬레이터)
assert api.apply_il(il0).get("ok")                       # 시험으로 넣은 회로를 뺀다(프로그램을 바꾸면 PLC가 새로 만들어진다)
rt = api._rt
plc = rt.plc
api.plc_run(True)
time.sleep(0.5)
plc.write("X0", True)
time.sleep(0.3)
plc.write("X0", False)
time.sleep(1.0)
print("\n운전: M0 =", plc.read("M0"), "· 경고", sorted(plc.warnings)[:10])
# 자동 생산 켜기(M40) → zone 1·2가 원재료를 부르는지
plc.write("M40", True)
time.sleep(2.0)
plc.write("M40", False)
print("  자동 생산 뒤: D100 =", plc.read("D100"), "D200 =", plc.read("D200"), "D1000 =", plc.read("D1000"), "D2000 =", plc.read("D2000"),
      "Y40(왼쪽 Emitter) =", plc.read("Y40"), "Y41 =", plc.read("Y41"), "· 경고", sorted(plc.warnings)[:10])
# WXORP 확인: 래더와 같은 꼴을 따로 돌려 본다
from gxw_ladder.ilcsv import parse_il_text  # noqa: E402
from gxw_ladder.plc import PLC  # noqa: E402
t = PLC(parse_il_text("LD X0\nWXORP K48 D0\nRND D1\nEND\n"))
t.ww("D0", 16)
t.wbit("X0", True)
t.scan(10)
t.scan(10)
print("  WXORP K48 D0 (16에서, 켜진 순간 한 번): D0 =", t.rw("D0"), "· RND D1 =", t.rw("D1"), "· 경고", sorted(t.warnings))

# ------------------------------------------------------------ OPC UA: 장면이 쓰는 이름으로 붙는지
st = api.plc_state()["state"].get("opc")
print("\nOPC 서버(열 때 자동):", st)
if not st or not st.get("running"):
    print("  다시 켬:", api.opc_start({"opc_port": OPC_PORT}))
time.sleep(2.5)
print("  상태:", api._opc.status() if api._opc else None)


async def probe():
    from asyncua import Client, ua
    async with Client(f"opc.tcp://localhost:{OPC_PORT}/") as c:
        print("  이름 공간:", await c.get_namespace_array())
        for nm in ("Z1_EMIT", "Z1_EMIT_PART", "Z1_TANK_FILL", "Z1_SEN0", "Z1_TANK_LEVEL"):
            n = c.get_node(f"ns=2;s={nm}")
            print("   ", nm, "=", await n.read_value(), (await n.read_data_type_as_variant_type()).name)
        await c.get_node("ns=2;s=Z1_SEN0").write_value(ua.DataValue(ua.Variant(True, ua.VariantType.Boolean)))
        await c.get_node("ns=2;s=Z1_TANK_LEVEL").write_value(ua.DataValue(ua.Variant(7.25, ua.VariantType.Float)))
        await asyncio.sleep(0.5)
        print("  Factory IO가 쓴 것처럼: Z1_SEN0 ← True → X40 =", plc.read("X40"), "· Z1_TANK_LEVEL ← 7.25 → D1012 =", plc.read("D1012"))
        plc.write("D1010", 500)
        await asyncio.sleep(0.5)
        print("  PLC D1010 = 500 → Z1_TANK_FILL =", await c.get_node("ns=2;s=Z1_TANK_FILL").read_value())

try:
    asyncio.run(probe())
except Exception as e:  # noqa: BLE001
    print("  OPC 확인 실패:", type(e).__name__, e)
api.shutdown()
for d in (d1, d2):
    shutil.rmtree(d, ignore_errors=True)
