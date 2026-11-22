"""Factory IO로 장면을 열어 보고 열렸는지 확인: Player.log의 'Failed to open' + 화면 한 장.  python fioprobe.py <scene> <out.jpg> [wait]"""
import io
import os
import sys
import time

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
import fiorefresh  # noqa: E402
from gxw_ladder import fioview  # noqa: E402

scene, out = sys.argv[1], sys.argv[2]
wait = float(sys.argv[3]) if len(sys.argv) > 3 else 28
log = os.path.expandvars(r"%USERPROFILE%\AppData\LocalLow\Real Games\Factory IO\Player.log")
ops = fiorefresh.Ops()
p = ops.find_process()
exe = ops.exe_path(p.get("pid")) if p.get("running") else ""
if p.get("running"):
    ops.kill(p["pid"])
    time.sleep(2.5)
print(ops.launch(scene, exe))
time.sleep(wait)
try:
    txt = io.open(log, encoding="utf-8", errors="replace").read()
except OSError:
    txt = ""
fails = txt.count("Failed to open")
print("Failed to open:", fails)
if fails:
    i = txt.find("Failed to open")
    print(txt[i:i + 420])
try:
    g = fioview.grab(1280)
    open(out, "wb").write(g["data"])
    print("shot", g["w"], g["h"])
except Exception as e:  # noqa: BLE001
    print("shot failed", e)
