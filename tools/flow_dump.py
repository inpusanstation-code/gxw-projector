import json, sys
from pathlib import Path
root = Path(sys.argv[1]); sys.path.insert(0, str(root))
import matflow
from gxw_ladder import factoryio
scene = sys.argv[3]
L = factoryio.read_layout(scene)
cfg = matflow.load_cfg(root / "data", scene)
r = matflow.build(L, factoryio.read_settings(scene), cfg)
Path(sys.argv[2]).write_text(json.dumps({"D": {**r, "cfg": cfg}, "P": L["parts"]}, ensure_ascii=False, default=str), encoding="utf-8")
print("ok", len(L["parts"]))
