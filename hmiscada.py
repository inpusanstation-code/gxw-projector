"""HMI · SCADA 화면 — 래더와 공장 I/O에서 앱이 화면 정의를 만들고, 사용자가 고친다.

정의(JSON, 프로젝트마다 data/hmi/<매핑 파일 이름>.json — 세이브 파일(.gxwsave)에는 hmi.json으로 들어간다):
  {"version": 1, "title", "made_at", "source": "taglist" | "opc" | "names", "notes": [...], "cols": 12,
   "edited": bool,                 # 사용자가 손으로 고쳤는가(다시 만들기 전에 묻는다)
   "pages": [{"id", "kind": "hmi" | "scada", "title", "widgets": [위젯…]}]}
  위젯 {"id", "type", "x", "y", "w", "h", "label", "dev", "tag", "note", …}
    lamp   — 비트(또는 워드 ≠ 0)가 켜지면 색: color ok | bad | warn | accent
    number — 워드 값 (scale로 나눔, unit, values {값: 뜻})
    step   — 단계 워드: 값의 뜻(values)을 글로, 0이면 '대기'
    button — 누르는 동안처럼: action {mode: pulse(비트를 ms 동안 켬) | cmd(워드에 value를 쓰고 ack가 켜지거나 ms 뒤 0으로)}
    switch — 켜고 끄기: action {mode: toggle}(비트 반전 · 워드 0 ↔ value)
    input  — 숫자를 넣어 그 워드에 씀(scale을 곱함)
    rack   — 창고 칸(cols × rows, 셀 n = base 워드 + n − 1, mirror = 좌우가 반대, pick = 칸을 누르면 그 번호를 쓸 워드)
    label  — 글(묶음 제목)

만드는 순서: ① 팀 태그 표(io/tag_list.csv — tag, device, type, rw, zone, hmi, scada, scale, description …)가 있으면 그 hmi·scada 열대로
② 없으면 매핑의 opc_tags(이름 붙은 태그)와 장치 이름(names)으로 짐작 ③ 공정 설계(flowgen)가 있으면 줄마다 단계 워드를 단계 표시로.
웹 SCADA 지령(D9000~D9499)은 '쓰고 → 수락이 오거나 1초 뒤 0으로'(팀 문서의 핸드셰이크)로 누른다.
"""
from __future__ import annotations

import csv
import json
import re
import threading
import time
from pathlib import Path

VERSION = 1
COLS = 12
TYPES = ("lamp", "number", "step", "button", "switch", "input", "rack", "label")
COLORS = ("ok", "bad", "warn", "accent")
MODES = ("pulse", "cmd", "toggle", "set")
MAX_PER_PAGE = 120                 # 한 쪽에 너무 많으면 읽을 수 없다 — 넘치면 다음 쪽으로
CMD_LO, CMD_HI = 9000, 9499        # 웹 SCADA 지령 영역(래더는 읽기만)
SIZE = {"lamp": (3, 1), "number": (3, 1), "step": (6, 1), "button": (2, 1), "switch": (2, 1), "input": (3, 1),
        "rack": (12, 7), "label": (12, 1)}

_BIT = re.compile(r"^(X|Y|M|L|B|F|SM|S|V)[0-9A-F]+$")
_WORD = re.compile(r"^(D|W|R|ZR|SD|TN|CN)\d+$")
_DEV = re.compile(r"^([A-Z]{1,2})([0-9A-F]+)(\.[0-9A-F])?$")


# ---------------------------------------------------------------- 장치
def norm_dev(dev) -> str:
    return str(dev or "").strip().upper()


def is_bit(dev: str) -> bool:
    d = norm_dev(dev)
    return bool(_BIT.match(d)) or "." in d


def is_word(dev: str) -> bool:
    return bool(_WORD.match(norm_dev(dev)))


def valid_dev(dev) -> bool:
    d = norm_dev(dev)
    if not d:
        return False
    try:
        from gxw_ladder.plc import parse_operand
        return parse_operand(d)[0] in ("bit", "word", "bitw", "tc")
    except Exception:  # noqa: BLE001
        return False


def _num(dev: str) -> int | None:
    m = re.match(r"^D(\d+)$", norm_dev(dev))
    return int(m.group(1)) if m else None


def is_cmd(dev: str) -> bool:
    n = _num(dev)
    return n is not None and (CMD_LO <= n <= CMD_HI or 3000 <= n <= 3999)   # 새 번호 구역에서는 D3000번대가 HMI·SCADA(humanize.NEW_MAP_TEXT)


# ---------------------------------------------------------------- 태그 표
def load_taglist(path) -> list[dict]:
    p = Path(path)
    raw = p.read_bytes()
    for enc in ("utf-8-sig", "cp949", "utf-16"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("태그 표의 글자를 읽지 못했습니다")
    rows = []
    for r in csv.DictReader(text.splitlines()):
        r = {str(k or "").strip().lower(): str(v or "").strip() for k, v in r.items()}
        if r.get("tag") and r.get("device"):
            r["device"] = norm_dev(r["device"])
            rows.append(r)
    if not rows:
        raise ValueError("태그 표에 tag·device 열이 없습니다")
    return rows


def find_taglist(*paths) -> Path | None:
    """래더 파일·장면 파일 곁의 io/tag_list.csv(팀 저장소 모양) 또는 tag_list.csv"""
    for p in paths:
        if not p:
            continue
        d = Path(str(p))
        d = d if d.is_dir() else d.parent
        for c in (d / "io" / "tag_list.csv", d / "tag_list.csv", d.parent / "io" / "tag_list.csv"):
            if c.is_file():
                return c
    return None


def parse_values(desc: str) -> dict:
    """'(0 대기 / 10 투입·이송 / 40·50 이송 / 900 알람)' → {"0": "대기", "10": "투입·이송", "40": "이송", "50": "이송", "900": "알람"}"""
    out: dict[str, str] = {}
    for grp in re.findall(r"\(([^()]*)\)", str(desc or "")):
        parts = [x.strip() for x in grp.split("/")]
        got = {}
        for x in parts:
            m = re.match(r"^((?:-?\d+)(?:\s*[·,~]\s*-?\d+)*)\s+(.+)$", x)
            if not m:
                continue
            label = re.split(r"\s+—\s+|\s+-\s+", m.group(2))[0].strip()[:24]
            for n in re.findall(r"-?\d+", m.group(1)):
                got[str(int(n))] = label
        if len(got) >= 2:
            out.update(got)
    return out


def _ack_of(desc: str) -> str:
    m = re.search(r"수락\s*\(?\s*([MXYLB]\d+)", str(desc or ""))
    return m.group(1) if m else ""


def _short(desc: str, n: int = 26) -> str:
    s = re.split(r"\s+—\s+", re.sub(r"\s*\([^()]*\)", "", str(desc or "")))[0].strip()
    s = re.sub(r"\s*\([^)]*$", "", s)
    s = re.sub(r"^(웹\s*SCADA\s*(가\s*)?|HMI\s*(에서\s*)?)(넣는\s+)?", "", s)
    s = re.sub(r"\s*(버튼|스위치)$", "", s) or s
    return s.strip()[:n]


# ---------------------------------------------------------------- 분류(한 줄 → 위젯)
_ALARM = re.compile(r"ALM|ALARM|ERR|FAULT|WARN|알람|에러|고장|경고", re.I)
_STEP = re.compile(r"STEP|스텝|단계", re.I)
_BTN = re.compile(r"(^|_)PB($|_)|BTN|버튼|START|STOP|RESET|기동|가동|정지|리셋|시작", re.I)
_SW = re.compile(r"(^|_)SW($|_)|스위치|AUTO|자동", re.I)
_INPUT = re.compile(r"넣는|써넣을|입력|보거나 쓸|셀 번호|CELL", re.I)
_RACK = re.compile(r"^(.*?INV)_(\d{1,2})$", re.I)


def widget_for(tag: str, dev: str, typ: str = "", desc: str = "", rw: str = "", scale: str = "", panel: str = "hmi") -> dict:
    """태그 하나 → 위젯(위치 없음). typ = Bool | Int | Float(태그 표) 또는 bit | word | float(opc_tags)."""
    dev = norm_dev(dev)
    t = (typ or "").lower()
    bit = t in ("bool", "bit") or (not t and is_bit(dev))
    flt = t in ("float",)
    text = f"{tag} {desc}"
    w: dict = {"dev": dev, "tag": tag, "label": _short(desc) or tag, "note": str(desc or "")[:200]}
    if re.search(r"STOCK_RESET|재고 리셋", text, re.I):          # 팀 문서: 잘못 누르지 않게 확인 창
        w["confirm"] = True
    if bit:
        if rw.upper() == "W" or re.match(r"^SC_", tag, re.I):     # PLC가 쓰는 비트(상태) — 누르는 것이 아니다
            w.update(type="lamp", color="bad" if _ALARM.search(text) else "ok")
        elif _BTN.search(text) and ("버튼" in (desc or "") or re.search(r"(^|_)PB($|_)|BTN", tag, re.I)
                                    or not re.search(r"표시|램프|유지|켜짐$|중\b", desc or "")):
            w.update(type="button", action={"mode": "pulse", "ms": 500})
        elif _SW.search(tag) or "스위치" in (desc or ""):
            w.update(type="switch", action={"mode": "toggle"})
        else:
            w.update(type="lamp", color="bad" if _ALARM.search(text) else "ok")
        return w
    sc = 0.0
    try:
        sc = float(scale) if scale else 0.0
    except ValueError:
        sc = 0.0
    if flt and sc:
        w["scale"] = sc
    if is_cmd(dev) or (rw.upper() == "R" and not flt and tag.upper().startswith("CMD")):
        if _INPUT.search(text):
            w.update(type="input")
        elif "스위치" in (desc or "") or "인 동안" in (desc or "") or _SW.search(tag):
            w.update(type="switch", action={"mode": "toggle", "value": 1})
        else:
            act = {"mode": "cmd", "value": 1, "ms": 1000}
            ack = _ack_of(desc)
            if ack:
                act.update(ack=ack, ms=5000)
            w.update(type="button", action=act)
        return w
    if _INPUT.search(desc or "") and panel == "hmi" and not rw:
        w.update(type="input")
        return w
    vals = parse_values(desc)
    if _STEP.search(tag) and not re.search(r"ERR", tag, re.I):
        w.update(type="step")
    else:
        w.update(type="number")
    if vals:
        w["values"] = vals
    if flt and sc:
        w.setdefault("unit", "V" if re.search(r"\bV\b|0~10\s*V|0-10V", text) else "")
    return w


# ---------------------------------------------------------------- 배치
def layout(widgets: list[dict], cols: int = COLS) -> list[dict]:
    """차례대로 왼쪽 → 오른쪽으로 놓고, 묶음 제목·창고 칸은 새 줄에서."""
    x = y = rowh = 0
    for w in widgets:
        dw, dh = SIZE.get(w.get("type"), (3, 1))
        w.setdefault("w", dw)
        w.setdefault("h", dh)
        ww, hh = min(int(w["w"]), cols), int(w["h"])
        full = w.get("type") == "rack" or ww >= cols
        if full and x:
            x, y, rowh = 0, y + max(rowh, 1), 0
        if x + ww > cols:
            x, y, rowh = 0, y + max(rowh, 1), 0
        w["x"], w["y"] = x, y
        x += ww
        rowh = max(rowh, hh)
        if full:
            x, y, rowh = 0, y + hh, 0
    return widgets


class _Ids:
    def __init__(self):
        self.n = 0

    def __call__(self, p="w"):
        self.n += 1
        return f"{p}{self.n}"


def _page(ids, kind, title, widgets) -> list[dict]:
    """위젯이 많으면 쪽을 나눈다(제목 뒤에 2, 3 …)."""
    out = []
    chunks = [widgets[i:i + MAX_PER_PAGE] for i in range(0, len(widgets), MAX_PER_PAGE)] or [[]]
    for n, ch in enumerate(chunks):
        for w in ch:
            w["id"] = ids()
        out.append({"id": ids("p"), "kind": kind, "title": title + (f" {n + 1}" if n else ""), "widgets": layout(ch)})
    return out


_PRIO = ("RUN|START_PB|가동", "STOP|정지", "^(?!.*(STOCK|CNT|ALM|재고|수량|알람)).*(RESET|리셋)", "START|시작", "AUTO|자동", "DEFECT|FAULT|고장|불량")


def _cmd_order(w: dict):
    """가동 · 정지 · 리셋 · 제작 시작 · 자동 · 고장 주입 차례로, 그다음 장치 번호"""
    text = f"{w.get('tag', '')} {w.get('label', '')}"
    kind = {"button": 0, "switch": 1, "input": 2}.get(w.get("type"), 3)
    pr = next((i for i, rx in enumerate(_PRIO) if re.search(rx, text, re.I)), len(_PRIO))
    return (kind if kind == 2 else 0, pr, kind, _dev_key(w.get("dev") or ""))


def _head(text) -> dict:
    return {"type": "label", "label": text, "dev": ""}


def _zone_key(z: str) -> tuple:
    m = re.match(r"^Z(?:ONE)?(\d+)$", str(z or "").upper())
    return (0, int(m.group(1))) if m else (1, str(z))


def _zone_title(z: str) -> str:
    m = re.match(r"^Z(?:ONE)?(\d+)$", str(z or "").upper())
    return f"구역 {m.group(1)}" if m else (str(z) or "기타")


def _racks(items: list[dict], pick: str = "") -> tuple[list[dict], list[dict]]:
    """SC_INV_01 … SC_INV_54 같은 칸 태그를 창고 칸 위젯 하나로 묶는다 → (칸 위젯들, 남은 것)"""
    groups: dict[str, list] = {}
    rest = []
    for w in items:
        m = _RACK.match(w.get("tag") or "")
        if m and _num(w["dev"]) is not None:
            groups.setdefault(m.group(1).upper(), []).append((int(m.group(2)), w))
        else:
            rest.append(w)
    racks = []
    for pref, cells in groups.items():
        if len(cells) < 6:
            rest.extend(w for _, w in cells)
            continue
        cells.sort()
        n0, w0 = cells[0]
        base = _num(w0["dev"]) - (n0 - 1)
        cnt = max(n for n, _ in cells)
        cols = 9 if cnt % 9 == 0 else (10 if cnt % 10 == 0 else min(cnt, 10))
        sub = "SUB" in pref
        racks.append({"type": "rack", "dev": f"D{base}", "tag": pref, "label": ("새 랙 재고" if sub else "랙 재고") + f" ({cnt}칸)",
                      "rack": {"cols": cols, "rows": -(-cnt // cols), "mirror": sub, "pick": "" if sub else pick},
                      "note": w0.get("note", ""), "w": 12, "h": 2 + -(-cnt // cols)})
    return racks, rest


# ---------------------------------------------------------------- 태그 표로 만들기
def _from_taglist(rows: list[dict], ids) -> tuple[list, list]:
    notes = []
    hmi = [r for r in rows if r.get("hmi", "").upper() == "Y"]
    scada = [r for r in rows if r.get("scada", "").upper() == "Y"]
    if not hmi and not scada:                              # 열이 비어 있으면 이름으로 짐작
        notes.append("태그 표에 hmi·scada 표시가 없어 이름으로 골랐습니다 — 확인해 주세요")
        hmi = [r for r in rows if re.match(r"^(HMI|ZONE\d*_|Z0_|SC_)", r["tag"], re.I)]
        scada = [r for r in rows if re.match(r"^(SC_|CMD_)", r["tag"], re.I)]
    pages = []

    def mk(r, panel):
        return widget_for(r["tag"], r["device"], r.get("type", ""), r.get("description", "") or r.get("comment_bottom", ""),
                          r.get("rw", ""), r.get("scale", ""), panel)

    # ---- HMI: 운전 · 구역 상태 · 재고/출고 · 알람 · 값
    hw = [mk(r, "hmi") | {"zone": r.get("zone", "")} for r in hmi]
    out_cell = next((w["dev"] for w in hw if w["type"] == "input" and re.search(r"OUT_CELL", w["tag"], re.I)), "")
    racks, hw = _racks(hw, out_cell)
    ctl = [w for w in hw if w["type"] in ("button", "switch") and not re.search(r"OUT|INV|STOCK|IN_ALM|MON", w["tag"], re.I)]
    run = [w for w in hw if w["type"] == "lamp" and re.search(r"RUN_HOLD|^SC_RUN|AUTO_ON|DEFECT_ON", w["tag"], re.I)]
    alarm = [w for w in hw if w not in ctl and _ALARM.search(w["tag"])]
    zone = [w for w in hw if re.search(r"ZONE\d+_(IDLE|RUN)$", w["tag"], re.I)]
    stock = [w for w in hw if w not in ctl and w not in alarm and re.search(r"INV|STOCK|OUT|CELL|IN_ALM", w["tag"], re.I)]
    used = {id(w) for w in ctl + run + alarm + zone + stock}
    rest = [w for w in hw if id(w) not in used]
    if hw or racks:
        ctl.sort(key=_cmd_order)
        p1 = [_head("가동")] + ctl + run
        tanks = [w for w in rest if re.search(r"TANK", w["tag"], re.I)]
        if tanks:
            p1 += [_head("탱크")] + tanks
            rest = [w for w in rest if w not in tanks]
        pages += _page(ids, "hmi", "운전", p1)
        if zone:
            zw = []
            for z in sorted({re.search(r"ZONE(\d+)_", w["tag"], re.I).group(1) for w in zone}, key=int):
                idle = next((w for w in zone if w["tag"].upper() == f"ZONE{z}_IDLE"), None)
                runw = next((w for w in zone if w["tag"].upper() == f"ZONE{z}_RUN"), None)
                zw.append(_head(f"zone {z}") | {"w": 2})
                for w, lab, col in ((idle, "대기", "accent"), (runw, "동작 중", "ok")):
                    if w:
                        w.update(label=lab, color=col, w=2)
                        zw.append(w)
            pages += _page(ids, "hmi", "구역 상태", zw)
        if stock or racks:
            pages += _page(ids, "hmi", "재고 · 출고", stock + racks)
        if alarm:
            pages += _page(ids, "hmi", "알람", alarm)
        if rest:
            pages += _page(ids, "hmi", "값", rest)
    # ---- SCADA: 개요 · 명령 · 재고 · 알람 · 구역마다
    sw = [mk(r, "scada") | {"zone": r.get("zone", "")} for r in scada]
    cmd_cell = next((w["dev"] for w in sw if w["type"] == "input" and is_cmd(w["dev"]) and re.search(r"OUT_CELL", w["tag"], re.I)), "")
    sracks, sw = _racks(sw, cmd_cell)
    taken: set = set()

    def pick(cond):                                          # 한 위젯은 한 묶음에만(같은 dict가 두 쪽에 들어가면 자리가 겹친다)
        out = [w for w in sw if id(w) not in taken and cond(w)]
        taken.update(id(w) for w in out)
        return out
    cmds = pick(lambda w: is_cmd(w["dev"]) or w["type"] in ("button", "switch", "input"))
    acks = {w["action"].get("ack") for w in cmds if w.get("action", {}).get("ack")}
    ack_w = pick(lambda w: w["dev"] in acks or re.search(r"_ACK$|^SC_OUT_NG$", w["tag"], re.I))
    srun = pick(lambda w: w["type"] == "lamp" and re.search(r"RUN_HOLD|^SC_RUN|AUTO_ON|DEFECT_ON", w["tag"], re.I))
    salarm = pick(lambda w: _ALARM.search(w["tag"]))
    steps = pick(lambda w: w["type"] == "step")
    counts = pick(lambda w: re.search(r"_CNT_|^SC_CNT", w["tag"], re.I))
    stock2 = pick(lambda w: re.search(r"INV|SUB_EMPTY|USED_CNT", w["tag"], re.I))
    used = taken
    srest = [w for w in sw if id(w) not in used]
    if sw or sracks:
        ov = [_head("가동")] + srun + ([_head("수량")] + counts if counts else []) + ([_head("구역 스텝")] + steps if steps else [])
        pages += _page(ids, "scada", "개요", ov)
        if cmds:
            cmds.sort(key=_cmd_order)
            pages += _page(ids, "scada", "명령", [_head("상태")] + [dict(w) for w in srun] + [_head("지령 (쓰고 → 수락이나 1초 뒤 0으로)")] + cmds
                           + ([_head("응답")] + ack_w if ack_w else []))
        if sracks or stock2:
            pages += _page(ids, "scada", "재고", stock2 + sracks)
        if salarm:
            pages += _page(ids, "scada", "알람", salarm)
        byz: dict[str, list] = {}
        for w in srest:
            byz.setdefault(w.get("zone") or "", []).append(w)
        for z in sorted(byz, key=_zone_key):
            pages += _page(ids, "scada", _zone_title(z), byz[z])
    notes.append(f"태그 표로 만들었습니다 — HMI {len(hmi)}개 · SCADA {len(scada)}개 태그")
    return pages, notes


# ---------------------------------------------------------------- 이름으로 짐작하기
_ZONE_RE = (re.compile(r"^\s*(Z(?:ONE)?\s*\d+)[\s_:|-]", re.I), re.compile(r"^\s*(COMMON)\b", re.I), re.compile(r"^\s*([^|]{2,30}?)\s*\|"))


def zone_of(name: str) -> str:
    for rx in _ZONE_RE:
        m = rx.match(str(name or ""))
        if m:
            z = m.group(1).strip()
            mm = re.match(r"^Z(?:ONE)?\s*(\d+)$", z, re.I)
            return f"Z{int(mm.group(1))}" if mm else z
    return ""


def _from_names(mapping: dict, ids, spec: dict | None) -> tuple[list, list]:
    notes = []
    names = {norm_dev(k): str(v) for k, v in (mapping.get("names") or {}).items()}
    fio_in = {norm_dev(k) for k in (mapping.get("inputs") or {})}
    items: dict[str, dict] = {}
    src = "names"
    for t in mapping.get("opc_tags") or []:                 # 이름 붙은 OPC 태그 — 장치마다 하나
        if not isinstance(t, dict) or not t.get("dev"):
            continue
        d = norm_dev(t["dev"])
        items.setdefault(d, {"tag": str(t.get("name") or d), "dev": d, "type": t.get("type", ""), "desc": names.get(d, ""),
                             "rw": "R" if t.get("dir") == "to_plc" else "W", "scale": str(t.get("scale") or "")})
        src = "opc"
    for sect in ("inputs", "outputs", "input_registers", "holding_registers"):
        for d in mapping.get(sect) or {}:
            d = norm_dev(d)
            items.setdefault(d, {"tag": names.get(d, d), "dev": d, "type": "", "desc": names.get(d, ""), "rw": "", "scale": ""})
    for d, nm in names.items():
        if valid_dev(d):
            items.setdefault(d, {"tag": nm, "dev": d, "type": "", "desc": nm, "rw": "", "scale": ""})
    items = {d: x for d, x in items.items() if not re.search(r"FACTORY I/O", x["tag"] + x["desc"], re.I)}
    pages = []
    ctl, alarms, steps, cmds = [], [], [], []
    byz: dict[str, list] = {}
    for d, x in sorted(items.items(), key=lambda kv: _dev_key(kv[0])):
        label_src = x["desc"] or x["tag"]
        tail = re.split(r"\|", label_src)[-1].strip()            # 'Line panel | Start' → 'Start'(Factory IO 태그 이름)
        w = widget_for(x["tag"], d, x["type"], x["desc"] or x["tag"], x["rw"], x["scale"])
        w["label"] = _short(label_src) or d
        if d.startswith("Y") and w["type"] in ("button", "switch"):   # Y = 설비를 움직이는 출력 — 누르는 것이 아니다
            w.pop("action", None)
            w.update(type="lamp", color="ok")
        if w["type"] in ("button", "switch") and not is_cmd(d):
            panelish = re.fullmatch(r"(start|stop|reset|emergency\s*stop|e-?stop|auto|manual|가동|정지|리셋|시작|비상\s*정지)(\s*(button|pb|버튼))?", tail, re.I)
            inner = "내부" in label_src or bool(re.search(r"[A-Za-z]\w*\.\w", label_src))   # 'Z8내부 …' · FB 인스턴스의 안쪽(left_twoaxis0.z_st)
            if (d in fio_in and "|" in label_src and not panelish) or inner:
                w.pop("action", None)
                w.update(type="lamp", color="ok")                  # 센서 이름에 stop이 든 것('Gantry pickup stop | Detected') · 래더 안쪽 비트
        if w["type"] == "switch" and d in fio_in:
            w["action"]["force"] = True
        if w["type"] == "button" and d in fio_in:               # Factory IO가 그 입력을 매 스캔 쓴다 — 누르는 동안 강제로 붙잡는다
            w["action"]["force"] = True
            if re.search(r"stop|정지", tail, re.I) and not re.search(r"start|시작", tail, re.I):
                w["action"]["value"] = 0                           # Factory IO 정지 버튼은 평소 켜진 B접점
        z = zone_of(x["tag"]) or zone_of(x["desc"])
        w["zone"] = z
        if is_cmd(d):
            cmds.append(w)
        elif w["type"] in ("button", "switch"):
            ctl.append(w)
        elif _ALARM.search(x["tag"] + " " + x["desc"]):
            alarms.append(w)
        elif w["type"] == "step":
            steps.append(w)
        else:
            kind = "입력" if d.startswith("X") else "값" if is_word(d) else "출력"
            byz.setdefault(kind, []).append(w)
    have_ctl = {w["dev"] for w in ctl}
    for w in _spec_buttons(spec, names):
        if w["dev"] in have_ctl:
            for c in ctl:                                        # 설계가 말해 준 것이 이름 짐작보다 맞다(B접점 정지 등)
                if c["dev"] == w["dev"]:
                    c.update(type="button", action=w["action"], label=w["label"])
        else:
            ctl.insert(0, w)
            for lst in [alarms, steps] + list(byz.values()):
                lst[:] = [x for x in lst if x["dev"] != w["dev"]]
    seq = _spec_steps(spec)
    have = {w["dev"] for w in steps}
    for w in seq:
        if w["dev"] not in have:
            steps.append(w)
    ctl.sort(key=_cmd_order)
    hmi = [_head("가동")] + ctl if ctl else []
    if steps:
        hmi += [_head("공정 단계")] + [dict(w) for w in steps]
    pages += _page(ids, "hmi", "운전", hmi or [_head("가동 버튼을 찾지 못했습니다 — [편집]으로 넣으세요")])
    if alarms:
        pages += _page(ids, "hmi", "알람", [dict(w) for w in alarms])
    ov = ([_head("공정 단계")] + steps if steps else []) + ([_head("알람")] + alarms if alarms else [])
    pages += _page(ids, "scada", "개요", ov or [_head("단계·알람 장치를 찾지 못했습니다")])
    if cmds:
        pages += _page(ids, "scada", "명령", [_head("지령 (쓰고 → 1초 뒤 0으로)")] + cmds)
    for kind in ("입력", "출력", "값"):                          # 구역(이름 앞부분)마다 제목을 달아 한 쪽에 — 작은 구역이 수십 쪽으로 흩어지지 않게
        ws = byz.get(kind) or []
        if not ws:
            continue
        grp: dict[str, list] = {}
        for w in ws:
            grp.setdefault(w.get("zone") or "", []).append(w)
        flat = []
        for z in sorted(grp, key=_zone_key):
            if len(grp) > 1:
                flat.append(_head(_zone_title(z) if z else "구역 없음"))
            flat += grp[z]
        pages += _page(ids, "scada", {"입력": "센서 · 입력", "출력": "출력", "값": "값"}[kind], flat)
    if src == "opc":
        notes.append("팀 태그 표가 없어 OPC 태그 이름과 장치 이름으로 짐작했습니다 — 화면을 확인하고 고쳐 주세요")
    else:
        notes.append("팀 태그 표가 없어 장치 이름으로 짐작했습니다 — 버튼·램프 종류를 확인해 주세요")
    if seq:
        notes.append(f"공정 설계의 줄 {len(seq)}개를 단계 표시로 넣었습니다")
    return pages, notes


def _dev_key(d: str):
    m = _DEV.match(d)
    if not m:
        return ("~", 0, d)
    try:
        n = int(m.group(2), 16) if m.group(1) in ("X", "Y") else int(m.group(2))
    except ValueError:
        n = 0
    return (m.group(1), n, d)


def _spec_buttons(spec: dict | None, names: dict | None = None) -> list[dict]:
    """공정 설계의 시작·정지 버튼(start_btn · stop_btn, stop_nc = 평소 켜진 정지 버튼) → 누르는 버튼.
    Factory IO가 그 입력을 매 스캔 쓰므로 누르는 동안 강제로 붙잡는다(force)."""
    if not isinstance(spec, dict):
        return []
    names = names or {}
    out = []
    for key, lab, val in (("start_btn", "시작", 1), ("stop_btn", "정지", 0 if spec.get("stop_nc", True) else 1)):
        d = norm_dev(spec.get(key))
        if d and valid_dev(d):
            out.append({"type": "button", "dev": d, "tag": key, "label": lab, "note": (names.get(d) or "") + " — 공정 설계의 " + key,
                        "action": {"mode": "pulse", "ms": 600, "value": val, "force": True}})
    return out


def _spec_steps(spec: dict | None) -> list[dict]:
    """공정 설계(flowgen) → 줄마다 단계 표시(값 k = k번째 단계의 이름, 0 = 대기)"""
    if not isinstance(spec, dict) or not isinstance(spec.get("steps"), list):
        return []
    try:
        import flowgen
    except Exception:  # noqa: BLE001
        return []
    out = []
    lines = [{"name": "본 흐름", "steps": spec.get("steps") or []}] + [x for x in spec.get("lines") or [] if isinstance(x, dict)]
    for n, ln in enumerate(lines):
        st = ln.get("steps") or []
        if not st:
            continue
        try:
            dev = flowgen.seq_devs(n)["step"]
        except Exception:  # noqa: BLE001
            continue
        vals = {"0": "대기"}
        for k, s in enumerate(st, 1):
            vals[str(k)] = str((s or {}).get("name") or f"{k}단계")[:24]
        out.append({"type": "step", "dev": dev, "tag": "", "label": str(ln.get("name") or f"줄 {n}")[:30], "values": vals,
                    "note": f"공정 설계의 단계 레지스터 ({len(st)}단계)"})
    return out[:60]


# ---------------------------------------------------------------- 진입점
def generate(mapping: dict | None, taglist: list[dict] | None = None, spec: dict | None = None, title: str = "") -> dict:
    ids = _Ids()
    mapping = mapping or {}
    if taglist:
        pages, notes = _from_taglist(taglist, ids)
        src = "taglist"
        seq = _spec_steps(spec)
        if seq:
            for w in seq:
                w["id"] = ids()
            pages += [{"id": ids("p"), "kind": "scada", "title": "공정 단계", "widgets": layout(seq)}]
    else:
        pages, notes = _from_names(mapping, ids, spec)
        src = "opc" if mapping.get("opc_tags") else "names"
    if not pages:
        pages = [{"id": ids("p"), "kind": "hmi", "title": "운전", "widgets": []}]
    return {"version": VERSION, "title": title, "made_at": time.strftime("%Y-%m-%d %H:%M:%S"), "source": src, "notes": notes,
            "cols": COLS, "edited": False, "pages": pages}


def clean(defn) -> dict:
    """화면이 보낸 정의를 검사해 정리한다 — 모르는 종류·잘못된 장치는 오류(ValueError)."""
    if not isinstance(defn, dict) or not isinstance(defn.get("pages"), list):
        raise ValueError("화면 정의의 모양이 잘못됐습니다")
    cols = max(4, min(int(defn.get("cols") or COLS), 48))
    out = {"version": VERSION, "title": str(defn.get("title") or "")[:80], "made_at": str(defn.get("made_at") or ""),
           "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"), "source": str(defn.get("source") or ""), "cols": cols,
           "notes": [str(x)[:300] for x in (defn.get("notes") or [])][:20], "edited": bool(defn.get("edited")), "pages": []}
    seen = set()
    for pg in defn["pages"][:60]:
        if not isinstance(pg, dict):
            continue
        kind = pg.get("kind") if pg.get("kind") in ("hmi", "scada") else "hmi"
        pid = str(pg.get("id") or f"p{len(out['pages']) + 1}")[:20]
        ws = []
        for w in (pg.get("widgets") or [])[:400]:
            if not isinstance(w, dict):
                continue
            t = w.get("type")
            if t not in TYPES:
                raise ValueError(f"모르는 위젯 종류: {t}")
            dev = norm_dev(w.get("dev"))
            if t != "label" and dev and not valid_dev(dev):
                raise ValueError(f"장치 이름이 잘못됐습니다: {w.get('dev')}")
            wid = str(w.get("id") or "")[:20]
            if not wid or wid in seen:
                wid = f"w{len(seen) + 1}"
                while wid in seen:
                    wid += "x"
            seen.add(wid)
            c = {"id": wid, "type": t, "dev": dev, "label": str(w.get("label") or "")[:60], "tag": str(w.get("tag") or "")[:60],
                 "note": str(w.get("note") or "")[:300]}
            for k, lo, hi in (("x", 0, cols - 1), ("y", 0, 400), ("w", 1, cols), ("h", 1, 30)):
                try:
                    v = int(w.get(k, SIZE[t][0] if k == "w" else SIZE[t][1] if k == "h" else 0))
                except (TypeError, ValueError):
                    v = lo
                c[k] = max(lo, min(v, hi))
            c["w"] = min(c["w"], cols - c["x"])
            if w.get("color") in COLORS:
                c["color"] = w["color"]
            try:
                if w.get("scale") not in (None, "", 0):
                    sc = float(w["scale"])
                    if sc:
                        c["scale"] = sc
            except (TypeError, ValueError):
                pass
            if w.get("unit"):
                c["unit"] = str(w["unit"])[:8]
            if isinstance(w.get("values"), dict):
                c["values"] = {str(int(k)): str(v)[:30] for k, v in w["values"].items() if re.match(r"^-?\d+$", str(k).strip())}
            if w.get("confirm"):
                c["confirm"] = True
            a = w.get("action")
            if t in ("button", "switch") or isinstance(a, dict):
                a = a if isinstance(a, dict) else {}
                mode = a.get("mode") if a.get("mode") in MODES else ("toggle" if t == "switch" else "cmd" if is_word(dev) else "pulse")
                ca = {"mode": mode}
                for k, lo, hi in (("ms", 50, 60000), ("value", -32768, 32767)):
                    if a.get(k) not in (None, ""):
                        try:
                            ca[k] = max(lo, min(int(float(a[k])), hi))
                        except (TypeError, ValueError):
                            pass
                if a.get("ack"):
                    ack = norm_dev(a["ack"])
                    if not valid_dev(ack):
                        raise ValueError(f"수락 장치 이름이 잘못됐습니다: {a['ack']}")
                    ca["ack"] = ack
                if a.get("force"):
                    ca["force"] = True
                c["action"] = ca
            if t == "rack":
                r = w.get("rack") if isinstance(w.get("rack"), dict) else {}
                pick = norm_dev(r.get("pick"))
                c["rack"] = {"cols": max(1, min(int(r.get("cols") or 9), 30)), "rows": max(1, min(int(r.get("rows") or 6), 30)),
                             "mirror": bool(r.get("mirror")), "pick": pick if pick and valid_dev(pick) else ""}
            ws.append(c)
        out["pages"].append({"id": pid, "kind": kind, "title": str(pg.get("title") or "쪽")[:40], "widgets": ws})
    if not out["pages"]:
        out["pages"] = [{"id": "p1", "kind": "hmi", "title": "운전", "widgets": []}]
    return out


def file_for(data: Path, map_file: Path) -> Path:
    return Path(data) / "hmi" / (Path(map_file).stem + ".json")


def load(path: Path) -> dict | None:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save(path: Path, defn: dict) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(defn, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


# ---------------------------------------------------------------- 누르기(소프트 PLC에 쓰기)
def press(plc, action: dict, dev: str, *, scale: float = 0.0, value=None, sleep=time.sleep) -> dict:
    """위젯을 눌렀을 때. plc = gxw_ladder.plc.PLC(write·read·force·unforce·forced).
    pulse  — 비트를 ms(기본 500) 동안 켠다(강제로 붙잡아 Factory IO·래더가 그 사이 덮지 못하게) → 풀고 끔
    cmd    — 워드에 value(기본 1)를 쓰고, ack 비트가 켜지면 또는 ms(기본 1000) 뒤 0으로(팀의 웹 SCADA 핸드셰이크)
    toggle — 비트 반전 / 워드 0 ↔ value
    set    — 숫자를 씀(value × scale)
    끝내기(풀기·0으로)는 뒤에서(스레드) 하고 곧바로 돌아온다."""
    dev = norm_dev(dev)
    if not valid_dev(dev):
        raise ValueError(f"장치 이름이 잘못됐습니다: {dev}")
    a = dict(action or {})
    mode = a.get("mode") or ("cmd" if is_word(dev) else "pulse")
    ms = int(a.get("ms") or (1000 if mode == "cmd" else 500))
    if mode == "pulse":
        on = bool(int(a.get("value", 1)))                     # value 0 = 평소 켜진(B접점) 버튼 — 누르면 꺼진다
        was = dev in getattr(plc, "forced", set())
        plc.force(dev, on)

        def done():
            sleep(ms / 1000)
            if not was:
                plc.unforce(dev)
            plc.write(dev, not on)
        threading.Thread(target=done, daemon=True).start()
        return {"ok": True, "mode": mode, "ms": ms}
    if mode == "cmd":
        v = int(a.get("value", 1) if value is None else value)
        ack = norm_dev(a.get("ack"))
        plc.write(dev, v)

        def done():
            t0 = time.monotonic()
            while time.monotonic() - t0 < ms / 1000:
                if ack and plc.read(ack):
                    break
                sleep(0.05)
            plc.write(dev, 0)
        threading.Thread(target=done, daemon=True).start()
        return {"ok": True, "mode": mode, "ms": ms, "ack": ack}
    if mode == "toggle":
        cur = plc.read(dev)
        if is_word(dev):
            nv = 0 if cur else int(a.get("value") or 1)
        else:
            nv = not bool(cur)
        if a.get("force"):
            plc.force(dev, nv)
        else:
            plc.write(dev, nv)
        return {"ok": True, "mode": mode, "value": nv if not isinstance(nv, bool) else int(nv)}
    if mode == "set":
        try:
            f = float(value if value is not None else a.get("value", 0))
        except (TypeError, ValueError):
            raise ValueError("숫자를 넣으세요") from None
        v = int(round(f * scale)) if scale else int(round(f))
        if not -32768 <= v <= 32767:
            raise ValueError("값이 너무 큽니다(−32768 ~ 32767)")
        plc.write(dev, v)
        return {"ok": True, "mode": mode, "value": v}
    raise ValueError(f"모르는 누르기 방식: {mode}")


# ---------------------------------------------------------------- 운전 신호: 래더에서 공장을 돌리는 비트 찾기
# (사용자 2026-12-01: "공장 안 돈다고 reset만 할 게 아니라 래더상에서 공장을 돌리는 신호를 주는 게 뭔지 보고 HMI·SCADA 버튼을 활성화하는 식으로")
# 래더 그대로 프로젝트(intel_twin 등)는 공장이 돌려면 운전 유지(M0 = X0 or M0 or D9050=1, 끊는 것 X1 · D9051) · 자동 생산(M42 = M40 or D9063=1) 같은
# 비트가 켜져야 한다. 그 비트를 켜는 입력(X 버튼 · HMI의 M · SCADA의 D 지령)과 그 입력의 HMI/SCADA 단추를 짝지어 표로 만든다.
_CONTACT = {"LD", "LDI", "AND", "ANI", "OR", "ORI", "LDP", "LDF", "ANDP", "ANDF", "ORP", "ORF"}
_NEGC = {"LDI", "ANI", "ORI"}
_CMPOP = re.compile(r"^(LD|AND|OR)(=|<>|>=|<=|>|<)$")
_RUN_EXCL = re.compile(r"RESET|RST|리셋|STOP|정지|비상|EMG|FAULT|ALM|고장|불량|DEFECT|TEST|시험|시연|수동|MANUAL|JOG|수량|COUNT|CLEAR|CLR|재고", re.I)
_RUN_AUTO = re.compile(r"AUTO|자동", re.I)
_RUN_LINE = re.compile(r"START|시작|제작|요청|REQ|LINE|라인", re.I)
_STOP_NAME = re.compile(r"STOP|정지|비상|EMG", re.I)
_HMI_NAME = re.compile(r"HMI|SCADA|버튼|스위치|(^|[_\s])(PB|SW)($|[_\s])", re.I)
KIND_KO = {"run": "운전 유지", "auto": "자동 생산(모드)", "mode": "모드", "line": "라인·제작 시작", "cmd": "지령"}
_KIND_ORDER = {"run": 0, "auto": 1, "mode": 2, "line": 3, "cmd": 4}


def _ins_tuple(i) -> tuple[str, list[str]]:
    if isinstance(i, str):
        p = i.strip().split()
        return (p[0].upper() if p else "", [x.upper() for x in p[1:]])
    return (str(getattr(i, "op", "")).upper(), [str(getattr(o, "text", o)).upper() for o in (getattr(i, "operands", None) or [])])


def _rungs(instrs) -> list[tuple[list, list]]:
    """명령 목록 → 회로마다 (접점들, 출력들). 접점 = (장치, 부정, (비교, 값) | None), 출력 = (명령, 장치).
    설명문·라벨에서 끊고, 출력 뒤의 LD에서 새 회로 — 블록(ANB·ORB·MPS)은 펼쳐서 본다(어림)."""
    out, cts, outs, seen_out = [], [], [], False

    def flush():
        nonlocal cts, outs, seen_out
        if cts or outs:
            out.append((cts, outs))
        cts, outs, seen_out = [], [], False
    for i in instrs:
        op, ops = _ins_tuple(i)
        if not op or op == "NOTE" or op.endswith(":") or re.match(r"^P\d+$", op):
            flush()
            continue
        load = op.startswith("LD") and op not in ("LDD",)
        if load and seen_out:
            flush()
        if op in _CONTACT and ops:
            cts.append((ops[0], op in _NEGC, None))
        elif _CMPOP.match(op) and len(ops) == 2:
            a, b = ops
            m = re.match(r"^K(-?\d+)$", b)
            if m and _WORD.match(a):
                cts.append((a, False, (_CMPOP.match(op).group(2), int(m.group(1)))))
        elif op in ("ANB", "ORB", "MPS", "MRD", "MPP", "INV"):
            pass
        else:
            seen_out = True
            if op in ("OUT", "SET", "RST") and ops:
                outs.append((op, ops[0]))
    flush()
    return out


def _widget_index(defn: dict | None) -> dict:
    """장치 → [(쪽 종류, 쪽 제목, 위젯)] — 누를 수 있는 것(버튼·스위치·숫자 넣기)만, HMI 쪽 먼저"""
    idx: dict[str, list] = {}
    for pg in (defn or {}).get("pages") or []:
        for w in pg.get("widgets") or []:
            if w.get("type") in ("button", "switch") and w.get("dev"):
                idx.setdefault(norm_dev(w["dev"]), []).append((pg.get("kind") or "hmi", str(pg.get("title") or ""), w))
    for v in idx.values():
        v.sort(key=lambda t: 0 if t[0] == "hmi" else 1)
    return idx


def _pick_widget(cands: list, want: int | None):
    for kind, title, w in cands:
        a = w.get("action") or {}
        if want is None:
            if a.get("mode") in (None, "pulse", "toggle", "set") and int(a.get("value", 1) or 0) != 0 or a.get("mode") == "toggle":
                return kind, title, w
        else:
            if int(a.get("value", 1) if a.get("value") not in (None, "") else 1) == want and a.get("mode") in ("cmd", "toggle", "set", None):
                return kind, title, w
    return None


def run_signals(instrs, names: dict | None = None, defn: dict | None = None, limit: int = 16) -> list[dict]:
    """래더에서 '공장을 돌리는 비트'와 그것을 켜는 입력·끊는 조건 → 표(줄마다 dict). 값은 넣지 않는다(run_state)."""
    names = {norm_dev(k): str(v) for k, v in (names or {}).items()}
    widx = _widget_index(defn)
    rungs = _rungs(instrs)
    driven = {d for _c, outs in rungs for op, d in outs if op in ("OUT", "SET")}   # 래더가 스스로 켜는 비트 — 사람이 주는 입력이 아니다
    uses: dict[str, int] = {}
    for cts, _o in rungs:
        for d, _n, _c in cts:
            uses[d] = uses.get(d, 0) + 1

    def nm(d):
        return names.get(d, "")

    def op_input(d):
        if d in widx or is_cmd(d):
            return True
        if d in driven:
            return False
        n = nm(d)
        if d.startswith("X") and (_BTN.search(n) or _SW.search(n)):
            return True
        return bool(n and _HMI_NAME.search(n))

    rows: dict[str, dict] = {}
    for cts, outs in rungs:
        for op, b in outs:
            if not re.match(r"^(M|L|B)\d+$", b):
                continue
            r = rows.setdefault(b, {"bit": b, "name": nm(b), "latch": False, "inputs": [], "stops": [], "_rst": []})
            if op == "RST":
                r["_rst"].append(cts)
                continue
            for d, neg, cmp in cts:
                if d == b and not neg and cmp is None:
                    r["latch"] = True
                elif neg and cmp is None:
                    r["stops"].append({"dev": d, "name": nm(d), "when": 1})
                elif cmp and cmp[0] == "<>":
                    r["stops"].append({"dev": d, "name": nm(d), "when": cmp[1]})
                elif cmp is None and d.startswith("X") and _STOP_NAME.search(nm(d)):
                    r["stops"].append({"dev": d, "name": nm(d), "when": 0})
                elif op_input(d) and (cmp is None or cmp[0] == "="):
                    want = cmp[1] if cmp else None
                    if not any(x["dev"] == d and x.get("value") == want for x in r["inputs"]):
                        r["inputs"].append({"dev": d, "name": nm(d), "value": want})
    table = []
    for b, r in rows.items():
        for cts in r.pop("_rst"):                             # RST 회로의 조건 = 끊는 조건
            for d, neg, cmp in cts:
                if cmp is None and not neg:
                    r["stops"].append({"dev": d, "name": nm(d), "when": 1})
        if not r["inputs"]:
            continue
        texts = [r["name"]] + [x["name"] for x in r["inputs"]]
        if _RUN_EXCL.search(r["name"] or ""):
            continue                                          # 리셋·정지·고장 시험·수량 같은 것은 '돌리는 신호'가 아니다
        named = [t for t in texts[1:] if t]
        if named and len(named) == len(texts) - 1 and all(_RUN_EXCL.search(t) for t in named):
            continue
        wtypes = []
        for x in r["inputs"]:
            c = _pick_widget(widx.get(x["dev"], []), x["value"])
            if c:
                kind, title, w = c
                x["widget"] = {"id": w.get("id"), "page": title, "panel": kind, "label": w.get("label") or "", "type": w.get("type")}
                x["action"] = dict(w.get("action") or {"mode": "toggle" if w.get("type") == "switch" else ("cmd" if is_word(x["dev"]) else "pulse")})
                wtypes.append(w.get("type"))
                texts.append(w.get("label") or "")
            elif is_word(x["dev"]):
                v = x["value"] if x["value"] is not None else 1
                x["action"] = {"mode": "cmd", "value": v, "ms": 1000, "ack": b} if r["latch"] else {"mode": "toggle", "value": v}
            else:
                x["action"] = {"mode": "pulse", "ms": 500} if r["latch"] else {"mode": "toggle", **({"force": True} if x["dev"].startswith("X") else {})}
        if r["latch"]:
            kind = "run"
        elif _RUN_AUTO.search(" ".join(t for t in texts if t)):
            kind = "auto"
        elif "switch" in wtypes or any((x.get("action") or {}).get("mode") == "toggle" for x in r["inputs"] if x.get("widget")):
            kind = "mode"
        elif _RUN_LINE.search(" ".join(t for t in texts if t)):
            kind = "line"
        else:
            kind = "cmd"
        r.update(kind=kind, kind_ko=KIND_KO[kind], uses=uses.get(b, 0), auto=kind in ("run", "auto"))
        r["inputs"].sort(key=_input_rank)
        seen = set()
        r["stops"] = [s for s in r["stops"] if not ((s["dev"], s["when"]) in seen or seen.add((s["dev"], s["when"])))]
        table.append(r)
    table.sort(key=lambda r: (_KIND_ORDER[r["kind"]], -r["uses"], _dev_key(r["bit"])))
    return table[:limit]


def _input_rank(x: dict):
    w = x.get("widget")
    if w:
        return (0 if w.get("panel") == "hmi" else 1, 0)
    d = x["dev"]
    return (2, 0 if is_cmd(d) else 1 if d.startswith("M") else 2)


def _cond_text(dev: str, name: str, when) -> str:
    who = f"{name}({dev})" if name else dev
    if is_word(dev):
        return f"{who} = {when}"
    return f"{who} {'켜짐' if when else '꺼짐'}"


def run_state(table: list[dict], read) -> list[dict]:
    """표에 지금 값을 채운다 — read(장치) → 값. 꺼진 비트에는 why_off(지금 걸린 끊는 조건)."""
    out = []
    for r in table:
        r = json.loads(json.dumps(r))
        r["on"] = bool(read(r["bit"]))
        for x in r["inputs"]:
            v = read(x["dev"])
            x["now"] = int(v) if not isinstance(v, bool) else int(v)
            x["text"] = _cond_text(x["dev"], x.get("name", ""), x["value"] if x["value"] is not None else 1)
        why = []
        for s in r["stops"]:
            v = read(s["dev"])
            v = int(v) if not isinstance(v, bool) else int(v)
            s["active"] = (v == s["when"]) if is_word(s["dev"]) else (bool(v) == bool(s["when"]))
            s["text"] = _cond_text(s["dev"], s.get("name", ""), s["when"])
            if s["active"]:
                why.append(s["text"] + " → 끊김")
        r["blocked"] = bool(why)
        if not r["on"]:
            r["why_off"] = why or ["켜는 입력이 하나도 안 들어옴 — " + " / ".join(x["text"] for x in r["inputs"][:3])]
        out.append(r)
    return out


def best_input(row: dict) -> dict | None:
    return (row.get("inputs") or [None])[0]


def press_target(action: dict, dev: str, read) -> bool:
    """이 입력을 눌러야 하는가 — 토글은 이미 켜진(목표 값) 것을 누르면 꺼지니 누르지 않는다"""
    a = action or {}
    if a.get("mode") == "toggle":
        v = read(dev)
        if is_word(dev):
            return int(v or 0) != int(a.get("value") or 1)
        return not bool(v)
    return True


def annotate_live(defn: dict, table: list[dict]) -> dict:
    """스위치 위젯에 '실제로 공정을 돌리는 비트'를 붙인다(live) — HMI 스위치 M40이 꺼져 있어도 SCADA 지령으로 M42가 켜질 수 있어
    스위치만 보면 '꺼짐'으로 보였다. 화면이 둘 다 보인다(스위치 꺼짐 · 실제 켜짐)."""
    by = {}
    for r in table:
        for x in r.get("inputs") or []:
            by.setdefault(x["dev"], r)
    for pg in (defn or {}).get("pages") or []:
        for w in pg.get("widgets") or []:
            r = by.get(norm_dev(w.get("dev")))
            if r and w.get("type") == "switch" and r["bit"] != norm_dev(w.get("dev")):
                w["live"] = r["bit"]
                w["live_label"] = r.get("name") or r["bit"]
                others = [x for x in r["inputs"] if x["dev"] != norm_dev(w.get("dev"))]
                if others:
                    w["live_note"] = "그 밖에 켜는 것: " + " · ".join(
                        (x.get("widget") or {}).get("label") or x.get("name") or x["dev"] for x in others[:3])
    return defn


def run_table_text(rows: list[dict]) -> list[str]:
    """사람이 읽는 한 줄씩"""
    out = []
    for r in rows:
        ins = " / ".join(((x.get("widget") or {}).get("label") or x.get("name") or x["dev"])
                         + (f"[{(x.get('widget') or {}).get('panel', '').upper()}]" if x.get("widget") else "") for x in r["inputs"][:4])
        st = "켜짐" if r.get("on") else "꺼짐"
        line = f"{r['kind_ko']} {r.get('name') or r['bit']}({r['bit']}) = {st} ← {ins}"
        if not r.get("on") and r.get("why_off"):
            line += " · 꺼진 까닭: " + "; ".join(r["why_off"][:3])
        out.append(line)
    return out
