"""설비 세트 추론 — 빠진 짝을 찾아 놓을 자리를 정한다
(사용자: "컨베이어 벨트가 있으면 센서로 거르는 형식이 되는 경우가 태반이고 서로 combination으로 잘 엮이는 설비들 세트가 있잖아. 그 정도 추론하고 필요한 부분에 알아서 설치하게").

공장 설비는 짝으로 쓰인다. 배치(read_layout)만 보고 짝이 빠진 곳을 찾는다:
  · **움직이는 설비 앞에는 그것을 깨울 센서** — 컨베이어가 끝나는 곳 바로 뒤에 푸셔·멈춤 날·분류기·집게·가공기·엘리베이터·턴테이블이 있는데
    그 컨베이어의 끝쪽(1.2 m)에 센서가 없으면: 끝에서 0.35 m 앞에 센서.
  · **긴 컨베이어(4 m 이상)에 센서가 하나도 없으면**: 나가는 끝에 센서(그 뒤에서 무엇을 하든 부품이 왔는지 알아야 한다).
  · **팔레트 줄(롤러·엘리베이터)의 맨 앞에 팔레트 Emitter**(factoryio.pallet_spot — 맨 부품은 롤러 사이로 빠진다).
  · **줄의 끝에 Remover** — 컨베이어가 끝나는데 그 뒤 1.6 m 안에 아무 설비도(컨베이어·슈트·Remover·기계) 없으면 부품이 바닥에 쌓인다.
넣을 설비는 **그 장면에 있는 같은 종류의 설비를 본떠**(factoryio.add_parts) 넣는다 — 센서는 본뜬 센서가 제 컨베이어에 놓인 모양(옆으로 얼마, 높이 얼마, 어느 쪽을 보는지)을 그대로 옮긴다.
**어림이다**: 폭·높이는 본뜬 것에서 빌리고, 무엇이 '필요'한지는 흔한 구성에서 추론한 것이다. 사본 장면에 먼저 넣어 Factory IO에서 볼 수 있다.
"""
from __future__ import annotations

import math
import re

ACTOR = re.compile(r"Pusher|StopBlade|RollerStop|Sorter|PickNPlace|Palletizer|MachiningCenter|Elevator|Turntable|Positioning", re.I)
BIG = re.compile(r"MachiningCenter|Elevator|StackerCrane|Turntable|Palletizer|Rack", re.I)      # 큰 설비 — 입구가 가운데에서 멀다
SENSOR = "DiffusePhotoelectricSensor"
END_GAP = 0.35            # 컨베이어 끝에서 이만큼 앞에 센서


def _conv(layout):
    return [p for p in layout.get("parts") or [] if p.get("kind") == "conveyor" and (p.get("len") or 0) > 0]


def _local(c, p):
    """설비 p의 자리를 컨베이어 c 기준으로 → (흐름 방향으로 얼마, 오른쪽으로 얼마)"""
    dx, dz = p["x"] - c["x"], p["z"] - c["z"]
    return dx * c["fx"] + dz * c["fz"], dx * c["fz"] - dz * c["fx"]


def _sensors_on(layout, c):
    out = []
    for p in layout.get("parts") or []:
        if "sensor" not in (p.get("prefab") or "").lower():
            continue
        a, lat = _local(c, p)
        if abs(a) <= c["len"] / 2 + 0.3 and abs(lat) <= 1.1:
            out.append((a, p))
    return out


def sensor_template(layout) -> dict | None:
    """본뜰 센서와 그것이 제 컨베이어에 놓인 모양 → {key, lat(오른쪽으로 m), dy(컨베이어보다 얼마 위), turn0(컨베이어 방향의 각도°)} — 컨베이어 옆에 놓인 것 가운데서"""
    best = None
    for p in layout.get("parts") or []:
        if p.get("prefab") != SENSOR or not p.get("key"):
            continue
        for c in _conv(layout):
            a, lat = _local(c, p)
            if abs(a) <= c["len"] / 2 and 0.2 <= abs(lat) <= 1.1:
                d = abs(lat)
                if best is None or d < best[0]:
                    best = (d, {"key": p["key"], "lat": lat, "dy": p["y"] - c["y"], "turn0": math.degrees(math.atan2(c["fx"], c["fz"]))})
    return best[1] if best else None


def suggest(layout: dict, settings: dict | None = None) -> list[dict]:
    """빠진 것으로 보이는 설비 → [{id, kind sensor|emitter|remover, prefab, x, z, y, turn, like, name, on(곁의 설비 번호), why}] (많아야 12개)"""
    import timing
    from gxw_ladder import factoryio
    parts = layout.get("parts") or []
    convs = _conv(layout)
    out = []
    tmpl = sensor_template(layout)
    nm = lambda p: (p["tags"][0]["name"] if p.get("tags") else p["prefab"])      # noqa: E731
    for c in convs:
        ex, ez = c["x"] + c["fx"] * c["len"] / 2, c["z"] + c["fz"] * c["len"] / 2
        sens = _sensors_on(layout, c)
        at_end = [s for a, s in sens if a >= c["len"] / 2 - 1.2]
        actor = next((p for p in parts if p is not c and ACTOR.search(p.get("prefab") or "") and math.hypot(p["x"] - ex, p["z"] - ez) <= 1.8), None)
        if actor and any("sensor" in (q.get("prefab") or "").lower() and math.hypot(q["x"] - actor["x"], q["z"] - actor["z"]) <= 1.5 for q in parts):
            actor = None                                      # 그 설비 곁에 이미 센서가 있다
        if tmpl and not at_end and (actor or (c["len"] >= 4 and not sens)):
            a = c["len"] / 2 - END_GAP
            rx, rz = c["fz"], -c["fx"]
            sx, sz = c["x"] + c["fx"] * a + rx * tmpl["lat"], c["z"] + c["fz"] * a + rz * tmpl["lat"]
            # **위치 결정기(포지셔너) 곁에는 센서를 놓지 않는다** — 클램프가 움직이는 자리라 센서가 그것을 막는다
            # (이 PC에서 확인: 여기 넣은 센서 때문에 Clamp를 켜도 Clamped가 안 켜지고 제품이 집게 아래로 밀리지 않았다. 센서를 치우자 바로 됐다).
            # 포지셔너는 제 신호(Clamped · Limit)가 있으니 센서가 없어도 된다.
            if any("Positioning" in (q.get("prefab") or "") and math.hypot(q["x"] - sx, q["z"] - sz) <= 1.0 for q in parts):
                continue
            why = (f"'{nm(c)}' 끝 바로 뒤에 '{nm(actor)}'({actor['prefab']})가 있는데 그 앞에 부품이 왔는지 볼 센서가 없습니다 — 움직이는 설비 앞에는 그것을 깨울 센서가 짝입니다."
                   if actor else f"'{nm(c)}'는 {c['len']:g} m 컨베이어인데 센서가 하나도 없습니다 — 나가는 끝에서 부품이 왔는지 알아야 다음 설비를 맞춰 움직일 수 있습니다.")
            out.append({"kind": "sensor", "prefab": SENSOR, "like": tmpl["key"], "x": round(c["x"] + c["fx"] * a + rx * tmpl["lat"], 3), "z": round(c["z"] + c["fz"] * a + rz * tmpl["lat"], 3),
                        "y": round(c["y"] + tmpl["dy"], 3), "turn": round(math.degrees(math.atan2(c["fx"], c["fz"])) - tmpl["turn0"], 2),
                        "name": f"{nm(c).split(' | ')[-1]} 끝 감지"[:50], "on": c["i"], "why": why})
        # 줄의 끝: 뒤에 아무것도 없다 → Remover
        after = [p for p in parts if p is not c and p.get("kind") != "scenery" and "sensor" not in (p.get("prefab") or "").lower()
                 and 0.0 < (p["x"] - ex) * c["fx"] + (p["z"] - ez) * c["fz"] + (p.get("len") or 0) / 2 + 1.3      # 끝에 걸쳐 놓인 Remover·슈트도 '뒤'로 본다
                 and math.hypot(p["x"] - ex, p["z"] - ez) <= (4.0 if BIG.search(p.get("prefab") or "") else 1.6) + (p.get("len") or 0) / 2]
        rem = next((p for p in parts if p.get("prefab") == "Remover" and p.get("key")), None)
        if rem and not after:
            out.append({"kind": "remover", "prefab": "Remover", "like": rem["key"], "x": round(ex + c["fx"] * 0.4, 3), "z": round(ez + c["fz"] * 0.4, 3), "y": None, "turn": 0,
                        "name": f"{nm(c).split(' | ')[-1]} 끝 회수"[:50], "on": c["i"],
                        "why": f"'{nm(c)}'가 끝나는 곳 뒤에 아무 설비도 없습니다 — 부품이 바닥에 떨어져 쌓이므로 줄의 끝에는 Remover가 짝입니다."})
    if timing.missing_bottom(settings, layout):
        sp = factoryio.pallet_spot(layout)
        em = next((p for p in parts if p.get("prefab") == "Emitter" and p.get("key")), None)
        if sp and em:
            head = parts[sp["part"]]
            out.insert(0, {"kind": "emitter", "prefab": "Emitter", "like": em["key"], "x": sp["x"], "z": sp["z"], "y": round(head["y"] + (em["y"] - _ground(convs, em)), 3),
                           "turn": round(math.degrees(math.atan2(head["fx"], head["fz"]) - math.atan2(em["fx"], em["fz"])), 2),      # 팔레트가 롤러 방향으로 길게 나오게(본뜬 Emitter의 방향 그대로면 옆으로 나와 롤러 옆 틀에 걸린다)
                           "name": "팔레트 투입 (Emit)", "on": sp["part"], "emitter": {"base": "Pallet", "parts": ["None"], "every": 60}, "why": sp["why"]})
    out = out[:12]
    for n, o in enumerate(out, 1):
        o["id"] = n
    return out


def sets_text(layout: dict) -> str:
    """설비 세트(짝) 글 — 옮기는 설비마다 곁의 센서·받는 쪽을 묶어 AI에게 준다: 무엇을 보고 언제 움직이고 어디로 보내는지 추론하게"""
    parts = layout.get("parts") or []
    nm = lambda p: " / ".join(f"{t.get('device', '?')}({t['name']})" for t in p["tags"][:4]) or p["prefab"]      # noqa: E731
    rows = []
    for a in parts:
        if not re.search(r"Pusher|Sorter|StopBlade|RollerStop|PickNPlace|Palletizer|Turntable", a.get("prefab") or ""):
            continue
        near = sorted((p for p in parts if p is not a and p.get("kind") != "scenery" and math.hypot(p["x"] - a["x"], p["z"] - a["z"]) <= 2.6), key=lambda p: math.hypot(p["x"] - a["x"], p["z"] - a["z"]))
        sens = [p for p in near if "sensor" in (p.get("prefab") or "").lower()][:4]
        dest = [p for p in near if re.search(r"Chute|Remover|Conveyor", p.get("prefab") or "")][:4]
        rows.append(f"- {a['prefab']} [{nm(a)}] — 곁의 센서: {'; '.join(nm(p) for p in sens) or '없음'} — 곁의 컨베이어·슈트·Remover: {'; '.join(nm(p) for p in dest) or '없음'}")
        if len(rows) >= 14:
            break
    if not rows:
        return ""
    return ("[설비 세트 — 같이 쓰이는 짝 (자리로 추론한 것)]\n" + "\n".join(rows)
            + "\n쓰는 법: 푸셔·분류기는 **분류가 목적**이다 — 곁의 센서(비전 값·감지)를 기준으로 '어떤 것을 밀고 어떤 것을 지나가게 할지'를 정해 rules/sort에 넣는다. "
              "기준이 주어지지 않았으면 흔한 것으로 임의로 정한다(비전 센서 값이 0이 아니면/특정 값이면 밀기, 아니면 지나가기 — 모든 아이템이 어느 한 목적지에는 닿게). "
              "멈춤 날은 그 설비 앞에서 아이템을 세워 두는 것, 집게는 곁의 컨베이어에서 집어 다른 곁의 컨베이어·팔레트에 놓는 것이다.")


def _ground(convs, p):
    return min(convs, key=lambda q: (q["x"] - p["x"]) ** 2 + (q["z"] - p["z"]) ** 2)["y"] if convs else 0.0


def text(found: list[dict]) -> str:
    if not found:
        return ""
    ko = {"sensor": "센서", "emitter": "Emitter", "remover": "Remover"}
    return "\n".join(f"{o['id']}. {ko[o['kind']]} — {o['name']} ({o['x']:g}, {o['z']:g}) : {o['why']}" for o in found)
