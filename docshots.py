"""문서에 넣을 그림 — 래더의 특정 회로 + Factory IO 사진.

사용자(2026-12-07): "레더의 특정부분 스크린샷이나 factoryio 스크린샷을 섞어서 … 남발하지는 말고 꼭 필요한 부분만",
"이상한 각도에서 잘 보이지도 않는 사진 넣게 하지 말고 문서의 내용과 맥락에 맞는 사진과 구도를 맞춘 사진을", "필요하면 적절한 구도의 스크린샷을 찍는 AI 도구를".

① pick  = AI가 문서의 글을 읽고 그림이 있어야 이해되는 자리만 고른다(래더 MAX · 사진 MAX까지, 자리마다 하나).
② 래더는 그 회로만 새로 그린다(ladimg). ③ 사진은 그 설비의 위 카메라로 간 뒤 진짜 마우스 끌기로 비스듬히 내려 네 방향을 찍고(angles),
④ judge = AI가 네 장을 **직접 보고** 글과 맞고 잘 보이는 것 하나와 자를 자리를 고른다. 마땅한 것이 없으면 높은 각도로 한 번 더, 그래도 없으면 **넣지 않는다**.
그림 파일은 data/briefings/<프로젝트>_pics/ — 사용자가 다른 방향으로 바꾸거나 빼거나 지금 화면으로 다시 찍을 수 있다.
"""
from __future__ import annotations

import io
import json
import math
import time
import uuid

MAX = {"ladder": 3, "fio": 4}
SKIP = ("Belt", "Roller", "Sensor", "Mirror", "Aligner", "Safeguard", "Handrail", "Corner", "Platform", "Column", "Stairs", "Pallet", "Box", "RawMaterial", "Bracket", "Light",
        "Switchboard", "Button", "Indicator", "Display", "Emitter", "Remover", "Conveyor", "Selector", "Pillar", "Emergency", "Product", "Potentiometer")
KEEP = ("Palletizer", "ConveyorScale", "VisionSensor")
TALL = ("Stacker", "Rack", "Elevator", "Palletizer")
PX_DEG = 8.0                                                 # 마우스 8 px = 1° (Factory IO 2.5.10에서 잼 — 60 px에 7.5°)
VIEWS = (25, 115, 205, 295)                                  # 네 방향(위에서 본 각도)


# ---------------------------------------------------------------- 자리
def slots(doc: dict) -> dict:
    """그림을 넣을 수 있는 자리 {slot: 글}"""
    P = doc.get("parts") or {}
    out = {"flow": "전체 공정 흐름", "equipment": "사용한 설비", "tech": "적용한 제어 기술"}
    for k, x in enumerate((P.get("problems") or {}).get("items") or []):
        out[f"problem:{k}"] = f"문제 {k + 1} — {x['title']}"
    return out


def machines(lay) -> list[dict]:
    """사진으로 보여 줄 만한 설비 [{i, name, prefab, x, z}]"""
    out = []
    for p in (lay or {}).get("parts") or []:
        pf = p["prefab"]
        if p["kind"] == "scenery" or (any(s in pf for s in SKIP) and not any(s in pf for s in KEEP)):
            continue
        nm = (p.get("names") or [t["name"] for t in p["tags"]] or [pf])[0]
        out.append({"i": p["i"], "name": nm, "prefab": pf, "x": p["x"], "z": p["z"], "devs": p.get("devs") or []})
    return out


def rung_list(api) -> list[dict]:
    """문서에 그릴 만한 크기의 회로 [{block, text}]"""
    import ladimg
    notes = api.rung_notes().get("notes") or {}
    out = []
    for b in api._project_json()["blocks"]:
        if b.get("grid") and not b.get("locked") and b["kind"] == "rung" and ladimg.fits(b["grid"]) and any(r.get("out") for r in b["grid"]["rows"]):
            n = notes.get(b["first"]) or notes.get(str(b["first"])) or {}
            t = " — ".join(x for x in (n.get("unit"), n.get("func")) if x)
            if t:
                out.append({"b": b, "t": t[:110]})
    return out


SYSTEM = "너는 기술 문서의 편집자다. 글만으로 이해하기 어려운 자리에만 그림을 넣는다. 답은 JSON 하나만."


def pick_prompt(doc, rungs, mach) -> str:
    P = {k: v for k, v in (doc.get("parts") or {}).items() if k in ("overview", "equipment", "tech", "problems")}
    txt = json.dumps({k: {a: b for a, b in v.items() if a != "say"} for k, v in P.items()}, ensure_ascii=False)[:12000]
    rl, size = [], 0
    for r in rungs:
        s = f"{r['b'].get('step')}: {r['t']}"
        size += len(s)
        if size > 26000:
            break
        rl.append(s)
    return f"""[할 일]
아래 문서(보고서 · 발표 자료)에 넣을 그림을 고른다. 그림은 두 가지다: ladder(래더의 한 회로) · fio(공장 설비의 사진).
- **꼭 필요한 것만.** 글을 읽는 사람이 그림 없이는 모습이나 원리를 떠올리기 어려운 자리에만. 모두 합쳐 4~6개, 래더는 {MAX['ladder']}개까지, 사진은 {MAX['fio']}개까지. 한 자리(slot)에 하나.
- 그림은 그 자리의 글이 말하는 바로 그것이어야 한다. 문제 자리에는 '해결'을 실제로 해내는 회로 또는 그 일이 일어나는 설비. 글과 조금 비슷한 회로를 억지로 넣지 않는다.
- 회로는 짧고 뜻이 분명한 것. 사진은 생김새를 보아야 아는 설비(로봇 · 크레인 · 가공기 · 저울 …). 공장 전체를 한 장에 담는 사진은 찍을 수 없으니 고르지 않는다(flow에는 대표 설비 하나가 꼭 필요할 때만).
- caption = 그림 밑에 쓸 한 줄(무엇을 하는 장면·회로인지). look = 사진에서 또렷이 보여야 하는 것. 왼쪽·오른쪽이라 쓰지 않는다.

[JSON 모양]
{{"items": [{{"slot": "problem:0", "kind": "ladder", "step": 123, "caption": "…", "why": "…"}}, {{"slot": "equipment", "kind": "fio", "machine": 12, "look": "…", "caption": "…", "why": "…"}}]}}

[자리(slot)]
{json.dumps(slots(doc), ensure_ascii=False)}

[문서]
{txt}

[공장 설비 — 번호: 이름 (종류)]
{chr(10).join(f"{m['i']}: {m['name']} ({m['prefab']}) 장치 {' '.join(m['devs'][:8])}" for m in mach) or '(사진을 찍을 수 없다 — 래더만 고른다)'}

[래더 회로 — 스텝: 하는 일]
{chr(10).join(rl)}"""


def clean(d: dict, doc, rungs, mach) -> list[dict]:
    steps = {r["b"].get("step"): r["b"] for r in rungs}
    ids, ok, out, n = {m["i"] for m in mach}, slots(doc), [], {"ladder": 0, "fio": 0}
    for x in d.get("items") or []:
        try:
            s, k = str(x.get("slot")), x.get("kind")
            if s not in ok or k not in MAX or n[k] >= MAX[k] or any(o["slot"] == s for o in out):
                continue
            it = {"id": uuid.uuid4().hex[:8], "slot": s, "kind": k, "caption": str(x.get("caption") or "").strip()[:120], "look": str(x.get("look") or "")[:300]}
            if k == "ladder":
                it["step"] = int(x["step"])
                if it["step"] not in steps:
                    continue
            else:
                it["machine"] = int(x["machine"])
                if it["machine"] not in ids:
                    continue
        except (TypeError, ValueError, KeyError, AttributeError):
            continue
        n[k] += 1
        out.append(it)
    return out


# ---------------------------------------------------------------- 찍기
def _shot(api, full=False):
    """Factory IO 화면 한 장(위 메뉴 · 아래 상태 줄 · 왼쪽 아래 통계를 잘라 낸 것) → PIL"""
    from PIL import Image
    from gxw_ladder import fioview
    im = Image.open(io.BytesIO(fioview.grab(1920, api._fio_pid(), quality=92)["data"])).convert("RGB")
    w, h = im.size
    return im.crop((int(w * 0.06), int(h * 0.04), int(w * 0.94), int(h * 0.975)))


def _jpg(im, q=88) -> bytes:
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q)
    return b.getvalue()


def can_shoot(api, lay) -> str:
    """사진을 못 찍는 이유(찍을 수 있으면 빈 글)"""
    from gxw_ladder import fioview
    if not lay or not lay.get("cameras"):
        return "이어진 Factory IO 장면에 저장된 카메라가 없습니다"
    if not fioview.find_window(api._fio_pid()):
        return "Factory IO가 켜져 있지 않습니다"
    return ""


def angles(api, lay, x, z, pitch=42, zoom=0, views=VIEWS) -> list:
    """(x, z)를 비스듬히 네 방향에서 찍는다 → PIL 목록. 위 카메라로 간 뒤 진짜 마우스 끌기로 돌린다(그동안 사용자의 커서가 잠깐씩 움직인다)."""
    from gxw_ladder import fioview
    cams = list(enumerate(lay["cameras"]))
    tops = [c for c in cams if c[1]["name"].startswith("TOP ") and not c[1]["name"].startswith("TOP S")] or cams
    i = min(tops, key=lambda c: math.hypot(c[1]["x"] - x, c[1]["z"] - z))[0]
    was = None
    dev = api._opc_camera(lay.get("path"))
    if dev:
        was = api._rt.plc.read(dev)
    r = api.scene_camera(i, lay.get("path"))
    if not r.get("ok"):
        raise RuntimeError(r.get("error") or "카메라를 옮기지 못했습니다")
    time.sleep(1.1)
    pid, out, at = api._fio_pid(), [], 0
    for k, v in enumerate(views):
        dx, dy = (v - at) * PX_DEG, (88 - pitch) * PX_DEG if k == 0 else 0
        fioview.mouse_gesture("rotate", int(dx), int(dy), zoom if k == 0 else 0, pid, None, 30)
        at = v
        time.sleep(0.5)
        out.append(_shot(api))
    if was is not None:
        try:
            api.scene_camera(int(was) - int(api._settings.get().get("fio_cam_first", 0)), lay.get("path"))
        except Exception:  # noqa: BLE001
            pass
    return out


def sheet(ims) -> bytes:
    """번호를 붙인 바둑판 한 장(AI 도구용)"""
    from PIL import Image, ImageDraw
    import ladimg
    w, h = 800, int(800 * ims[0].height / ims[0].width)
    o = Image.new("RGB", (w * 2, h * ((len(ims) + 1) // 2)))
    d = ImageDraw.Draw(o)
    for k, im in enumerate(ims):
        x, y = k % 2 * w, k // 2 * h
        o.paste(im.resize((w, h)), (x, y))
        d.rectangle((x + 6, y + 6, x + 54, y + 54), fill="black")
        d.text((x + 30, y + 30), str(k + 1), font=ladimg._font(16, True), fill="white", anchor="mm")
    return _jpg(o, 82)


JUDGE = """같은 설비를 네 방향에서 찍은 사진 4장(차례대로 1~4번)이다. 문서에 넣을 한 장을 고른다.
[들어갈 자리] {slot}
[그림 설명] {caption}
[보여야 하는 것] {look}
[설비] {name}

고르는 기준 — 하나라도 어긋나면 쓰지 않는다:
1. 그 설비가 화면에서 크고 또렷하다. 다른 설비 · 울타리 · 계단 · 바닥판에 크게 가리지 않는다.
2. 설비의 앞모습이나 일하는 부분이 보인다. 벽 · 지붕 · 뒷면만 보이는 사진, 바닥만 넓은 사진은 안 된다.
3. 문서를 읽는 사람이 설명 없이도 무엇을 찍은 사진인지 안다.

box = 그 사진에서 설비를 중심으로 잘라 낼 자리 [왼쪽, 위, 오른쪽, 아래] (0~1). 주변이 조금 남게, 폭과 높이 모두 0.45 이상.
best = 사진 번호(1~4). 쓸 만한 것이 없으면 0. next = 0일 때 다시 찍을 방법: "higher"(더 위에서) | "in"(더 가까이).
seen = 고른 사진에 실제로 보이는 것(한 문장). **사진을 직접 볼 수 없었으면 seen에 "못 봄".**
JSON만: {{"best": 2, "box": [0.1, 0.1, 0.9, 0.9], "next": "", "seen": "…"}}"""


def judge(api, it, ims, slot, name) -> dict:
    small = []
    for im in ims:
        im = im.copy()
        im.thumbnail((1000, 1000))
        small.append((_jpg(im, 80), "image/jpeg"))
    d = api._llm().chat_json(SYSTEM, JUDGE.format(slot=slot, caption=it["caption"], look=it.get("look") or it["caption"], name=name), max_tokens=2000, timeout=240, images=small)
    if "못 봄" in str(d.get("seen") or "못 봄"):
        return {"blind": True}
    try:
        best = int(d.get("best") or 0)
        b = [max(0.0, min(1.0, float(v))) for v in d.get("box") or (0, 0, 1, 1)]
    except (TypeError, ValueError):
        best, b = 0, [0, 0, 1, 1]
    if len(b) != 4 or b[2] - b[0] < 0.35 or b[3] - b[1] < 0.35:
        b = [0, 0, 1, 1]
    return {"best": best if 1 <= best <= len(ims) else 0, "box": b, "next": str(d.get("next") or "")}


def save_photo(folder, it, ims, n, box=(0, 0, 1, 1)):
    """네 장을 모두 두고(사용자가 다른 방향으로 바꿀 수 있게) n번을 잘라 그림으로"""
    folder.mkdir(parents=True, exist_ok=True)
    for k, im in enumerate(ims, 1):
        (folder / f"{it['id']}_{k}.jpg").write_bytes(_jpg(im))
    it["views"] = len(ims)
    it["best"], it["box"] = n, list(box)                     # AI가 고른 방향과 자른 자리 — 다른 방향을 봤다가 돌아오면 그대로
    if n:
        use_view(folder, it, n, box)


def use_view(folder, it, n, box=(0, 0, 1, 1)):
    from PIL import Image
    im = Image.open(io.BytesIO((folder / f"{it['id']}_{n}.jpg").read_bytes()))
    w, h = im.size
    im = im.crop((int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h)))
    (folder / f"{it['id']}.jpg").write_bytes(_jpg(im, 90))
    it.update(file=f"{it['id']}.jpg", view=n, w=im.width, h=im.height, at=time.time())


def make_ladder(api, folder, it):
    import ladimg
    b = next((b for b in api._project_json()["blocks"] if b.get("grid") and b.get("step") == it["step"]), None)
    if not b:
        raise RuntimeError(f"스텝 {it['step']} 회로가 없습니다")
    data, w, h = ladimg.png([b], (api._rt.mapping or {}).get("names") or {})
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{it['id']}.png").write_bytes(data)
    it.update(file=f"{it['id']}.png", w=w, h=h, at=time.time())


def make_photo(api, folder, it, lay, slot, say=lambda t: None) -> bool:
    """설비 하나를 찍고 AI가 고른다 → 넣을 만한 것이 있었는가"""
    p = lay["parts"][it["machine"]]
    x, z, name = p["x"], p["z"], f"{(p.get('names') or [p['prefab']])[0]} ({p['prefab']})"
    pitch, zoom = 38, 0 if any(t in p["prefab"] for t in TALL) else 1        # 카메라는 10 m보다 멀어지지 않는다(휠로 다가가기만 된다)
    for k in range(2):
        say(f"{it['caption'] or name} — 사진 찍는 중{' (구도를 바꿔 다시)' if k else ''}")
        ims = angles(api, lay, x, z, pitch, zoom, VIEWS if not k else tuple(v + 45 for v in VIEWS))
        say(f"{it['caption'] or name} — 사진 고르는 중")
        r = judge(api, it, ims, slot, name)
        if r.get("blind"):                                   # 그림을 못 보는 AI: 사용자가 네 장 가운데 고른다(고르기 전에는 문서에 안 들어간다)
            save_photo(folder, it, ims, 0)
            it["choose"] = True
            return True
        if r["best"]:
            save_photo(folder, it, ims, r["best"], r["box"])
            return True
        pitch, zoom = (pitch, zoom + 3) if r["next"] == "in" else (58, 0)
    return False


def build(api, doc, folder, say=lambda t: None, stop=lambda: False) -> dict:
    """그림 고르기 → 만들기. {items, dropped[못 넣은 것과 이유]}"""
    import tutor
    lay = tutor.project_layout(api)
    why = can_shoot(api, lay)
    mach = [] if why else machines(lay)
    rungs = rung_list(api)
    say("그림이 필요한 자리를 고르는 중")
    items = clean(api._llm().chat_json(SYSTEM, pick_prompt(doc, rungs, mach), max_tokens=4000, timeout=300), doc, rungs, mach)
    ok, dropped = [], [f"사진 — {why}"] if why else []
    names = slots(doc)
    for it in items:
        if stop():
            break
        try:
            if it["kind"] == "ladder":
                make_ladder(api, folder, it)
            elif not make_photo(api, folder, it, lay, names[it["slot"]], say):
                dropped.append(f"{it['caption']} — 잘 보이는 구도가 없어 넣지 않음")
                continue
            ok.append(it)
        except Exception as e:  # noqa: BLE001 — 하나가 안 돼도 나머지는
            dropped.append(f"{it['caption']} — {e}")
    return {"items": ok, "dropped": dropped}


# ---------------------------------------------------------------- 문서에 넣기
def load(doc, folder) -> dict:
    """{slot: [{data, ext, w, h, caption}]} — 파일이 있는 것만, 그림 번호는 문서에 넣는 차례로"""
    out: dict = {}
    for it in ((doc.get("parts") or {}).get("shots") or {}).get("items") or []:
        f = folder / str(it.get("file") or "-")
        try:
            data = f.read_bytes()
        except OSError:
            continue
        out.setdefault(it["slot"], []).append({"data": data, "ext": f.suffix[1:].lower(), "w": int(it.get("w") or 800), "h": int(it.get("h") or 450), "caption": it.get("caption") or ""})
    return out


def fit(p, mw, mh, up=1.0) -> tuple[float, float]:
    """(폭, 높이)를 상자 안에 — 작은 그림은 up배까지만 키운다"""
    k = min(mw / p["w"], mh / p["h"], up)
    return p["w"] * k, p["h"] * k
