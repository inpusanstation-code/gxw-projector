"""AI가 공장을 **직접 붙잡고** 고칠 때 쓰는 도구들(AI 조작 창구 mcp_server의 '조작' 수준).

사용자: "앱에서 연결된 AI가 방금 니가 한 작업들을 스스로 하게끔" — 2026-11-23에 바깥의 AI가 이 창구로 사용자의 공장을 끝까지 돌게 맞춘 방법 그대로다:
설비를 하나씩 켜 보고(gxw_pulse) · 되돌림 신호를 보고(gxw_selfcheck) · 화면을 찍어 보고(gxw_screenshot) · 설계를 고쳐 래더를 다시 만들고(gxw_design_apply)
· 장면의 설정·자리를 고치고(gxw_scene_settings · gxw_scene_move) · Factory IO를 다시 열고(gxw_fio_refresh) · 처음부터 돌려 지켜본다(gxw_start · gxw_watch · gxw_flow_state).
기록과 그림 한 장으로 추리만 하던 예전 방식은 시간 값만 바꾸며 헛돌았다.

mcp_server.Control이 이 클래스를 물려받는다. 도구 표는 AGENT_TOOLS (이름, 수준, 설명, 스키마 속성, 필수).
"""
from __future__ import annotations

import math
import re
import time
from pathlib import Path

STOCK_DIRS = [Path(p) / "Real Games" / "Factory IO" / "Scenes" for p in (r"C:\Program Files (x86)", r"C:\Program Files")]
NO_PULSE = re.compile(r"FACTORY I/O")

AGENT_TOOLS = [
    ("gxw_flow_state", "read", "공정의 지금 상태: 운전 중인가, 줄마다 몇 단계(k/n)·단계 이름·무엇을 기다리는가·그 단계에 머문 초·끝까지 간 횟수. 공장이 끝까지 도는지는 '끝까지 간 횟수'가 느는 것으로 본다.", {}, ()),
    ("gxw_design_get", "read", "이 프로젝트의 공정 설계: 글(text)과 단계 목록(path = 고칠 때 쓰는 자리 'steps.23' · 'lines.0.steps.2', name, outs, sets, until). 래더는 이 설계에서 규칙으로 만들어진다 — 래더를 직접 고치지 말고 설계를 고칠 것.", {}, ()),
    ("gxw_layout", "read", "설비 배치: 설비마다 번호·종류(prefab)·자리(x, z 미터)·높이·향하는 쪽(fx, fz)·동작 방식·태그(장치·이름·원래 뜻 role). near(장치 이름)와 radius(미터)를 주면 그 곁의 것만.",
     {"near": {"type": "string"}, "radius": {"type": "number", "default": 3}}, ()),
    ("gxw_cameras", "read", "Factory IO에 저장된 카메라 목록(번호·이름·보는 자리 x, z) — gxw_screenshot의 camera에 번호를 준다. 'TOP …'은 위에서 내려다보는 카메라.", {}, ()),
    ("gxw_screenshot", "read", "Factory IO 화면을 한 장 찍어 그림으로 돌려준다. camera(저장된 카메라 번호)를 주면 그 카메라로 바꾼 뒤 찍는다. near(장치 이름)를 주면 그 설비에 가장 가까운 위 카메라로. "
     "설비가 실제로 어디에 있고 부품이 어디에 서 있는지는 이것으로 확인할 것(짐작 금지).",
     {"camera": {"type": "integer"}, "near": {"type": "string"}, "width": {"type": "integer", "default": 1280}}, ()),
    ("gxw_stock_scene", "read", "Factory IO에 들어 있는 기본 장면에서 설비의 자리를 읽는다(설비 간격이 맞는지 비교할 때 — 계산으로 짐작하지 말 것). name을 안 주면 장면 이름 목록, "
     "주면 그 장면의 설비(prefab · x, y, z 미터 · 향하는 쪽) — prefabs(종류 이름 목록)로 거를 수 있다.",
     {"name": {"type": "string"}, "prefabs": {"type": "array", "items": {"type": "string"}}}, ()),
    ("gxw_scene_settings", "setup", "Factory IO 장면 파일의 설정(Emitter의 간격·총 개수·부품·받침, 센서의 감지 거리)을 읽는다. changes[{id, field, value}]를 주면 장면 파일에 넣는다(백업). "
     "넣은 뒤에는 gxw_fio_refresh로 Factory IO를 다시 열어야 먹는다.",
     {"changes": {"type": "array", "items": {"type": "object"}}}, ()),
    ("gxw_scene_move", "setup", "장면 파일에서 설비 하나의 자리·방향을 고친다(백업). device(그 설비의 태그 장치) 또는 part(gxw_layout의 번호)로 고르고, x·z(미터, 1/8 m 칸으로 맞춰짐)와 forward([fx, fz] — 0·±1)를 준다. "
     "넣은 뒤 gxw_fio_refresh. 사용자가 놓은 설비를 옮기는 일이니 화면과 기본 장면으로 확인한 근거가 있을 때만, 한 번에 하나씩.",
     {"device": {"type": "string"}, "part": {"type": "integer"}, "x": {"type": "number"}, "z": {"type": "number"},
      "forward": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}}, ()),
    ("gxw_design_apply", "control", "공정 설계를 고치고 래더를 다시 만들어 바로 넣는다(편집본·설계 저장, 앱에서 되돌리기 가능). ops[{op: set|insert|append|remove, path, index?, value}] — path는 gxw_design_get의 자리. "
     "단계 = {name, outs[장치], sets[{dev, value, add_done?}], until{type: on|off|time|cmp, dev, sec, op, value}}. 검사에 걸리면 넣지 않고 오류를 돌려준다.",
     {"ops": {"type": "array", "items": {"type": "object"}}, "note": {"type": "string"}}, ("ops",)),
    ("gxw_start", "control", "공장을 처음 상태로 되돌리고(Factory IO 장면 리셋 · 단계 0) PLC RUN + 시작 버튼을 눌러 처음부터 돌린다. from_beginning=false면 리셋 없이 RUN과 시작 버튼만.",
     {"from_beginning": {"type": "boolean", "default": True}}, ()),
    ("gxw_watch", "control", "seconds(많아야 90) 동안 지켜보며 바뀐 순간을 적어 돌려준다: 줄의 단계가 넘어간 때, 끝까지 간 횟수, devices에 적은 장치의 변화. "
     "until{device, value}를 주면 그 값이 되는 즉시, stop_plc=true면 그때 PLC를 STOP에 두고 컨베이어 출력을 끈 뒤 돌아온다(제품을 그 자리에 세워 두고 손으로 실험할 때).",
     {"seconds": {"type": "number", "default": 30}, "devices": {"type": "array", "items": {"type": "string"}},
      "until": {"type": "object"}, "stop_plc": {"type": "boolean", "default": False}}, ()),
    ("gxw_pulse", "control", "설비를 직접 움직여 본다: device를 value(기본 켬)로 seconds(기본 2) 동안 강제하고, 그동안과 푼 뒤 1초 동안 바뀐 센서를 돌려준다. keep=true면 풀지 않고 둔다(gxw_force로 푼다). "
     "PLC가 STOP이어도 된다(STOP에서는 래더가 방해하지 않는다 — 원인을 찾을 때는 STOP에서 하나씩).",
     {"device": {"type": "string"}, "value": {"type": ["boolean", "integer"], "default": True}, "seconds": {"type": "number", "default": 2}, "keep": {"type": "boolean", "default": False}}, ("device",)),
    ("gxw_selfcheck", "control", "설비 점검: 켜면 되돌림 신호가 와야 하는 설비(클램프 → Clamped, 올리기 → Limit, Z·X → Moving, 포크 → Limit …)를 하나씩 켜 보고 신호가 오는지 본다. "
     "안 오는 것은 **막혀 있거나 고장**이다(예: 곁에 놓인 센서가 클램프를 막음). near(장치)·radius로 범위를 줄 수 있다. PLC를 STOP에 두고 한다.",
     {"near": {"type": "string"}, "radius": {"type": "number", "default": 3}}, ()),
]


def pairs(layout: dict) -> list[dict]:
    """켜면 되돌림 신호가 와야 하는 (출력, 입력) 짝 — 한 설비의 같은 묶음(role)에 2진 출력 하나와 2진 입력 하나가 있는 것.
    집게의 Grab ↔ Detected(부품이 있어야 켜짐)와 컨베이어·Emitter는 뺀다."""
    out = []
    for i, p in enumerate((layout or {}).get("parts") or []):
        if re.search(r"Emitter|Remover|Conveyor|FactoryIO|Button|Light|Display|Selector", p.get("prefab") or ""):
            continue
        groups: dict = {}
        for t in p.get("tags") or []:
            if t.get("device") and t.get("table") in ("inputs", "outputs"):
                groups.setdefault(t.get("role") or "", {"inputs": [], "outputs": []})[t["table"]].append(t)
        for role, g in groups.items():
            if len(g["inputs"]) == 1 and len(g["outputs"]) == 1 and not re.search(r"grip|detect", role + g["inputs"][0]["name"], re.I):
                out.append({"part": i, "prefab": p["prefab"], "x": p["x"], "z": p["z"], "out": g["outputs"][0]["device"], "out_name": g["outputs"][0]["name"],
                            "in": g["inputs"][0]["device"], "in_name": g["inputs"][0]["name"]})
    return out


def move_part(path, key: str, x=None, z=None, forward=None) -> dict:
    """장면 파일에서 Proxy Key가 key인 설비의 자리·방향을 고친다(그 줄들만, 백업) → {backup, old, new}. 자리는 1/8 m 칸의 정수(소수면 Factory IO가 못 연다)."""
    import shutil
    p = Path(path)
    b = p.read_bytes()
    i = b.find(b'Key="' + key.encode() + b'"')
    if i < 0:
        raise ValueError("그 설비를 장면 파일에서 찾지 못했습니다")
    j = b.index(b"</Proxy>", i)
    seg = old = b[i:j]
    m = re.search(rb'<Position X="(-?\d+)" Y="(-?\d+)" Z="(-?\d+)" />', seg)
    if not m:
        raise ValueError("그 설비의 자리(Position)를 읽지 못했습니다")
    px, py, pz = (int(v) for v in m.groups())
    nx = round(float(x) * 8) if x is not None else px
    nz = round(float(z) * 8) if z is not None else pz
    seg = seg.replace(m.group(0), b'<Position X="%d" Y="%d" Z="%d" />' % (nx, py, nz))
    if forward:
        fx, fz = (int(round(float(v))) for v in forward)
        if (abs(fx), abs(fz)) not in ((1, 0), (0, 1)):
            raise ValueError("forward는 [1,0] · [-1,0] · [0,1] · [0,-1] 가운데 하나")
        th = math.atan2(fx, fz)
        g = lambda v: ("%.7f" % v).rstrip("0").rstrip(".") if abs(v) > 1e-9 else "0"      # noqa: E731
        seg = re.sub(rb'<Rotation [^/]*/>', ('<Rotation X="0" Y="%s" Z="0" W="%s" />' % (g(math.sin(th / 2)), g(math.cos(th / 2)))).encode(), seg, count=1)
        seg = re.sub(rb'<Forward [^/]*/>', b'<Forward X="%d" Y="0" Z="%d" />' % (fx, fz), seg, count=1)
        seg = re.sub(rb'<Right [^/]*/>', b'<Right X="%d" Y="0" Z="%d" />' % (fz, -fx), seg, count=1)
    if seg == old:
        return {"changed": False}
    bak = str(p) + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(p, bak)
    p.write_bytes(b[:i] + seg + b[j:])
    return {"changed": True, "backup": bak, "old": {"x": px / 8, "z": pz / 8}, "new": {"x": nx / 8, "z": nz / 8}}


def stock_scenes() -> list[Path]:
    return sorted(f for d in STOCK_DIRS if d.is_dir() for f in d.glob("*.factoryio"))


class AgentTools:
    """api = app.Api (mcp_server.Control이 물려받는다)"""

    # ---- 안에서 쓰는 것
    def _scene(self):
        from mcp_server import ToolError
        rt = self.api._rt
        scene = (rt.mapping.get("scene") or "") if rt else ""
        if not scene or not Path(scene).is_file():
            raise ToolError("이 프로젝트에 이어진 Factory IO 장면이 없습니다")
        return scene

    def _lay(self):
        import tutor
        lay = tutor.project_layout(self.api, self._scene())
        if not lay:
            from mcp_server import ToolError
            raise ToolError("설비 배치를 읽지 못했습니다")
        return lay

    def _near(self, lay, dev, radius):
        if not dev:
            return list(range(len(lay["parts"])))
        d = str(dev).upper()
        me = next((p for p in lay["parts"] if any(t.get("device") == d for t in p["tags"])), None)
        if not me:
            from mcp_server import ToolError
            raise ToolError(f"장치 {d}가 달린 설비를 찾지 못했습니다")
        return [i for i, p in enumerate(lay["parts"]) if math.hypot(p["x"] - me["x"], p["z"] - me["z"]) <= float(radius or 3)]

    def _inputs(self):
        m = self.api._rt.mapping
        return [d for t in ("inputs", "input_registers") for d in (m.get(t) or {})]

    def _read(self, devs):
        plc, out = self.api._rt.plc, {}
        for d in devs:
            try:
                v = plc.read(d)
                out[d] = int(v)
            except Exception:  # noqa: BLE001
                pass
        return out

    def _changes(self, sec, last, names, t0, until=None):
        """sec 동안 last(장치 → 값)의 변화를 적는다 → [{t, dev, name, a, b}]. until(dev, value)이 되면 바로 끝."""
        out, end = [], time.time() + sec
        while time.time() < end:
            cur = self._read(last)
            for d, v in cur.items():
                a = last[d]
                if v != a and (d[0] != "D" or abs(v - a) >= max(2, abs(a) * 0.02)):
                    out.append({"t": round(time.time() - t0, 2), "dev": d, "name": names.get(d, ""), "a": a, "b": v})
                    last[d] = v
            if until and cur.get(until[0], self._read([until[0]]).get(until[0])) == until[1]:
                break
            time.sleep(0.03)
        return out

    def _names(self, lay):
        return {t["device"]: t["name"] for p in lay["parts"] for t in p["tags"] if t.get("device")}

    # ---- 보기
    def gxw_flow_state(self, a):
        self._need_project()
        st = self.api.qa_state()
        if not st.get("ok"):
            from mcp_server import ToolError
            raise ToolError(st.get("error") or "상태를 읽지 못했습니다")
        keep = ("name", "k", "n", "step", "wait", "secs", "done")
        return {"plc_run": st.get("run"), "running_m0": st.get("m0"), "connected": st.get("linked"), "has_design": st.get("design"),
                "lines": [{k: l.get(k) for k in keep} for l in st.get("lines") or []], "timing": st.get("timing"), "why": st.get("why")}

    def gxw_design_get(self, a):
        import flowgen
        from gxw_ladder import factoryio
        from mcp_server import ToolError
        self._need_project()
        scene, spec = self.api._design()
        if not scene:
            raise ToolError(spec)
        sc = factoryio.read_scene(scene)
        norm = flowgen.normalize(spec, sc)
        names = {t["device"]: t["name"] for g in sc["tags"].values() for t in g if t.get("device")}
        row = lambda path, s: {"path": path, "name": s["name"], "outs": [f"{d} {names.get(d, '')}" for d in s["outs"]], "sets": s.get("sets") or [], "until": s["until"]}      # noqa: E731
        out = {"scene": scene, "text": flowgen.spec_text(norm, sc)[:6000],
               "top": {k: norm.get(k) for k in ("start_btn", "stop_btn", "auto_start", "start", "end", "repeat", "always_on", "start_outs", "rules")},
               "steps": [row(f"steps.{i}", s) for i, s in enumerate(norm["steps"])],
               "lines": [{"path": f"lines.{q}", "name": l["name"], "start": l.get("start"), "end": l.get("end"), "start_outs": l.get("start_outs"),
                          "steps": [row(f"lines.{q}.steps.{i}", s) for i, s in enumerate(l["steps"])]} for q, l in enumerate(norm.get("lines") or [])]}
        return out

    def gxw_layout(self, a):
        self._need_project()
        lay = self._lay()
        idx = self._near(lay, a.get("near"), a.get("radius"))
        rows = []
        for i in idx:
            p = lay["parts"][i]
            if not a.get("near") and not p["tags"] and p.get("kind") == "scenery":
                continue
            rows.append({"part": i, "prefab": p["prefab"], "x": p["x"], "z": p["z"], "y": p.get("y"), "forward": [p.get("fx"), p.get("fz")], "len": p.get("len") or None,
                         "mode": p.get("mode") or None, "tags": [{"dev": t.get("device"), "name": t["name"], "role": t.get("role") or None, "io": t["table"]} for t in p["tags"]]})
        return {"unit": "미터 (장면 파일의 Position은 1/8 m)", "parts": rows[:120]}

    def gxw_cameras(self, a):
        self._need_project()
        lay = self._lay()
        return {"cameras": [{"camera": i, "name": c["name"], "x": c.get("x"), "z": c.get("z")} for i, c in enumerate(lay.get("cameras") or [])]}

    def gxw_screenshot(self, a):
        from gxw_ladder import fioview
        from mcp_server import ToolError
        self._need_project()
        cam, note = a.get("camera"), ""
        if cam is None and a.get("near"):
            lay = self._lay()
            me = lay["parts"][self._near(lay, a["near"], 0.01)[0]]
            tops = [(i, c) for i, c in enumerate(lay.get("cameras") or []) if c["name"].startswith("TOP ")]
            if tops:
                cam = min(tops, key=lambda ic: math.hypot(ic[1]["x"] - me["x"], ic[1]["z"] - me["z"]))[0]
        if cam is not None:
            r = self.api.scene_camera(int(cam), self._scene())
            note = f"카메라 {cam}" + ("" if r.get("ok") else f" (전환 실패: {r.get('error')})")
            time.sleep(1.0)
        try:
            g = fioview.grab(max(480, min(1920, int(a.get("width") or 1280))), self.api._fio_pid(), quality=80)
        except Exception as e:  # noqa: BLE001
            raise ToolError(f"화면을 찍지 못했습니다: {e}") from None
        return {"_image": (g["data"], g["mime"]), "text": f"Factory IO 화면 {g['w']}×{g['h']} {note} — 사용자가 Factory IO에서 카메라를 움직이면 다른 곳이 찍힐 수 있다."}

    def gxw_stock_scene(self, a):
        from gxw_ladder import factoryio
        from mcp_server import ToolError
        files = stock_scenes()
        if not a.get("name"):
            return {"scenes": [f.stem for f in files], "note": "이 PC에 설치된 Factory IO의 기본 장면" if files else "기본 장면 폴더를 찾지 못했습니다"}
        f = next((x for x in files if x.stem.lower() == str(a["name"]).lower()), None)
        if not f:
            raise ToolError("그 이름의 기본 장면이 없습니다 — name 없이 불러 목록을 볼 것")
        want = {str(x).lower() for x in a.get("prefabs") or []}
        lay = factoryio.read_layout(f)
        return {"scene": f.stem, "parts": [{"prefab": p["prefab"], "x": p["x"], "y": p.get("y"), "z": p["z"], "forward": [p.get("fx"), p.get("fz")],
                                           "tags": [t["name"] for t in p["tags"]][:8]}
                                          for p in lay["parts"] if not want or p["prefab"].lower() in want][:150]}

    # ---- 장면 파일
    def gxw_scene_settings(self, a):
        from gxw_ladder import factoryio
        from mcp_server import ToolError
        self._need_project()
        scene = self._scene()
        st = factoryio.read_settings(scene)
        if not a.get("changes"):
            return {"items": [{k: it.get(k) for k in ("id", "name", "kind", "prefab", "values", "parts", "bases")} for it in st["items"]],
                    "note": "Emitter: MinTimeToEmit·MaxTimeToEmit = 내보내는 간격(초, 0이면 켜져 있는 동안 계속 겹쳐 나온다) · UpTo = 총 개수(0 = 제한 없음)"}
        ch = factoryio.clean_setting_changes(st, a["changes"])
        if not ch:
            raise ToolError("넣을 수 있는 변경이 없습니다(모르는 id·필드이거나 지금 값과 같다)")
        r = factoryio.write_settings(scene, ch)
        self.api._part_cache = self.api._qa_cache = None
        return {"changed": [{k: c[k] for k in ("id", "name", "field", "old", "new")} for c in ch], "backup": r.get("backup"), "next": "gxw_fio_refresh로 Factory IO를 다시 열 것"}

    def gxw_scene_move(self, a):
        from mcp_server import ToolError
        self._need_project()
        scene, lay = self._scene(), self._lay()
        if a.get("part") is not None:
            if not 0 <= int(a["part"]) < len(lay["parts"]):
                raise ToolError("그 번호의 설비가 없습니다")
            p = lay["parts"][int(a["part"])]
        else:
            p = lay["parts"][self._near(lay, a.get("device") or "", 0.01)[0]] if a.get("device") else None
        if not p or not p.get("key"):
            raise ToolError("옮길 설비를 device나 part로 고를 것")
        try:
            r = move_part(scene, p["key"], a.get("x"), a.get("z"), a.get("forward"))
        except ValueError as e:
            raise ToolError(str(e)) from None
        self.api._part_cache = self.api._qa_cache = None
        return {"part": p["prefab"], **r, "next": "gxw_fio_refresh로 Factory IO를 다시 열 것"}

    # ---- 조작
    def gxw_design_apply(self, a):
        import flowauto
        import scenegen
        from mcp_server import ToolError
        self._need_project()
        api = self.api
        scene, spec = api._design()
        if not scene:
            raise ToolError(spec)
        try:
            new = flowauto.apply_ops(spec, a.get("ops"))
            built = scenegen.from_spec(api, scene, new)
        except ValueError as e:
            raise ToolError(f"그 고침으로는 설계가 되지 않습니다: {e}") from None
        if built["check"]["errors"]:
            raise ToolError("그 설계로 만든 래더가 검사에 걸립니다: " + "; ".join(built["check"]["errors"][:4]))
        now, was_edited = "\n".join(str(x) for x in api._loaded.instructions), api._edited
        self._ok(api.apply_il(built["il"]), "적용")
        api.save_edit()
        api.scene_spec_save(scene, new)
        api._fix_undo.append({"il": now, "edited": was_edited, "values": {}, "summary": "AI 자율 QA: " + str(a.get("note") or "설계 고침")[:80], "spec": spec, "scene": scene})
        del api._fix_undo[:-10]
        api._part_cache = api._qa_cache = None
        return {"applied": len(a.get("ops") or []), "steps_in_design": len(new.get("steps") or []), "ladder_steps": api._project_json()["step_total"]}

    def gxw_start(self, a):
        self._need_project()
        api = self.api
        api.plc_force(None, None, False)
        out = {}
        if a.get("from_beginning", True):
            r = api.qa_restart()
            out["reset"] = r.get("reset") if r.get("ok") else r.get("error")
            time.sleep(2.0)
        api.plc_run(True)
        time.sleep(0.5)
        r = api.qa_press_start()
        out["start_button"] = "눌렀음" if r.get("ok") else r.get("error")
        time.sleep(1.0)
        out["state"] = self.gxw_flow_state({})
        return out

    def gxw_watch(self, a):
        from mcp_server import ToolError
        self._need_project()
        api, sec = self.api, max(1.0, min(90.0, float(a.get("seconds") or 30)))
        names = dict(api._rt.mapping.get("names") or {})
        until = None
        if isinstance(a.get("until"), dict) and a["until"].get("device"):
            until = (str(a["until"]["device"]).upper(), int(a["until"].get("value", 1)))
        devs = [str(d).upper() for d in a.get("devices") or []] + ([until[0]] if until else [])
        t0, last, log = time.time(), self._read(devs), []
        prev = None
        while time.time() - t0 < sec:
            st = api.qa_state()
            cur = [(l.get("k"), l.get("done")) for l in st.get("lines") or []] if st.get("ok") else []
            if cur != prev:
                for q, l in enumerate(st.get("lines") or []):
                    if prev is None or q >= len(prev) or prev[q] != cur[q]:
                        log.append({"t": round(time.time() - t0, 1), "line": l.get("name"), "k": l.get("k"), "n": l.get("n"), "step": l.get("step"), "done": l.get("done")})
                prev = cur
            log += self._changes(0.25, last, names, t0, until)
            if until and last.get(until[0]) == until[1]:
                break
        out = {"seconds": round(time.time() - t0, 1), "events": log[-160:], "reached": bool(until and last.get(until[0]) == until[1]) if until else None}
        if a.get("stop_plc") and (not until or out["reached"]):
            api.plc_run(False)
            lay = self._lay()
            for p in lay["parts"]:                           # STOP에서는 출력이 마지막 값에 머문다 — 컨베이어를 꺼 둔다
                if re.search(r"Conveyor|Emitter", p.get("prefab") or ""):
                    for t in p["tags"]:
                        if t.get("device") and t["table"] == "outputs":
                            api._rt.plc.force(t["device"], False)
            out["plc"] = "STOP — 컨베이어·Emitter 출력을 강제로 꺼 두었다(gxw_force on=false로 풀거나 gxw_start가 푼다)"
        if not log and not st.get("ok"):
            raise ToolError(st.get("error") or "상태를 읽지 못했습니다")
        return out

    def gxw_pulse(self, a):
        from mcp_server import ToolError
        self._need_project()
        rt = self.api._rt
        dev = str(a.get("device") or "").upper()
        names = dict(rt.mapping.get("names") or {})
        if NO_PULSE.search(names.get(dev, "")):
            raise ToolError("FACTORY I/O 제어 태그는 여기서 건드리지 않는다(gxw_start를 쓸 것)")
        if not (rt.link and rt.link.connected):
            raise ToolError("Factory IO에 연결돼 있지 않습니다 — gxw_connect 먼저")
        val = a.get("value", True)
        sec = max(0.1, min(15.0, float(a.get("seconds") or 2)))
        last, t0 = self._read(self._inputs()), time.time()
        try:
            rt.plc.force(dev, val)
        except Exception as e:  # noqa: BLE001
            raise ToolError(f"{dev}를 강제하지 못했습니다: {e}") from None
        ch = self._changes(sec, last, names, t0)
        if not a.get("keep"):
            rt.plc.force(dev, False if isinstance(val, bool) else 0)
            time.sleep(0.05)
            rt.plc.unforce(dev) if rt.running else None      # STOP에서는 꺼 둔 채로 둔다(출력이 마지막 값에 머물기 때문)
            ch += self._changes(1.0, last, names, t0)
        return {"device": dev, "name": names.get(dev, ""), "value": val, "held": sec, "kept": bool(a.get("keep")),
                "sensor_changes": ch[:80] or "바뀐 센서가 없다 — 이 설비가 움직이지 않았거나(막힘·고장), 움직여도 센서가 보는 것이 없다"}

    def gxw_selfcheck(self, a):
        from mcp_server import ToolError
        self._need_project()
        rt = self.api._rt
        if not (rt.link and rt.link.connected):
            raise ToolError("Factory IO에 연결돼 있지 않습니다 — gxw_connect 먼저")
        lay = self._lay()
        idx = set(self._near(lay, a.get("near"), a.get("radius")))
        res = []
        for pr in [x for x in pairs(lay) if x["part"] in idx][:24]:
            before = self._read([pr["in"]]).get(pr["in"])
            was = bool(self._read([pr["out"]]).get(pr["out"]))
            rt.plc.force(pr["out"], not was)
            t0, got = time.time(), None
            while time.time() - t0 < 4.0:
                if self._read([pr["in"]]).get(pr["in"]) != before:
                    got = round(time.time() - t0, 2)
                    break
                time.sleep(0.03)
            rt.plc.force(pr["out"], was)
            time.sleep(1.2)
            if rt.running:
                rt.plc.unforce(pr["out"])
            res.append({"part": pr["part"], "prefab": pr["prefab"], "at": [pr["x"], pr["z"]], "output": f"{pr['out']} {pr['out_name']}", "feedback": f"{pr['in']} {pr['in_name']}",
                        "ok": got is not None, "note": f"{got}초 뒤 신호가 바뀜" if got is not None else
                        "**4초 동안 신호가 안 바뀜 — 이 설비는 막혀 있거나 움직이지 못한다.** 곁 0.6 m 안에 놓인 다른 설비(센서·틀)가 가로막는지 gxw_layout·gxw_screenshot으로 볼 것"})
        return {"checked": len(res), "blocked": [r for r in res if not r["ok"]], "fine": [f"{r['output']} → {r['feedback']} ({r['note']})" for r in res if r["ok"]]}


def _arity(fn) -> int:
    import inspect
    return len(inspect.signature(fn).parameters)
