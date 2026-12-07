"""자동 출고 — 품목이 정한 개수 이상 쌓이면 출고(설비 설정 → 창고).
(사용자: "어떤 품목의 적재량이 얼마 이상이면 출하를 병행하여 시행하게 하는 부분" · "유저가 둘중에 하나를 선택할수 있게")

두 방식 — 설정 {mode, rules{재고표 첫 장치: {칸에 적힌 값: 기준 개수}}}:
  app    — 앱이 재고표를 보다가 출고 단추를 대신 누른다(App.tick). 래더는 그대로, 앱이 돌 때만.
  ladder — 래더에 '자동 출고' 회로를 한 번 덧붙인다(insert/strip — 설명문 START~END 사이). 기존 회로는 그대로: 출고 단추 비트를 SET 했다가 출고가 시작되면 RST.
           기준 개수는 W 레지스터(리셋 회로가 D를 통째로 지운다 — D에 두면 리셋할 때마다 자동 출고가 꺼진다) — 개수를 바꿔도 래더는 안 바뀐다. 0 = 끔.
창고 하나 = target{rack 재고표 첫 장치, n 칸 수, items{값: 이름}, btn 출고 단추, pick 칸 번호를 넣을 D | "", step 단계 D, busy 출고 중인 단계의 첫 값, run 가동 비트 | ""}.
칸을 고르는 창고(pick)는 단계 0일 때만, 래더가 칸을 고르는 창고는 단계가 100(출고)보다 작을 때 요청한다."""
from __future__ import annotations

import re

import humanize
import rungnote

START, END = "자동 출고 시작 — 앱이 넣은 회로", "자동 출고 끝"
OUT_FROM = 100                   # 입고·출고를 한 단계 레지스터가 맡는 창고에서 출고 단계의 첫 값
RETRY = 10.0                     # 요청이 안 먹었을 때 다시 하기까지(초)


def targets(whs, names) -> list[dict]:
    """ladequip.Book.warehouses의 결과 → 자동 출고를 걸 수 있는 창고들"""
    run = next((d for d, n in names.items() if re.match(r"^M\d+$", d) and "가동 유지" in str(n)), "")
    out = []
    for w in whs:
        r, rack = w["rack"], w["rack"].get("rack") or {}
        btn = next((b for b in w["buttons"] if "출고" in (b.get("label") or "") and not re.search("리셋|알람", b["label"]) and re.match(r"^M\d+$", b["dev"])), None)
        step = btn and next((s for s in w["steps"] if s.get("zone") == btn.get("zone") and re.search(r"시퀀스|zone \d+ 스텝|^SC_STEP", f"{s.get('label')} {s.get('tag')}")), None)
        if not btn or not step:
            continue
        pick = rack.get("pick") or ""
        items = {k: v for k, v in (r.get("values") or {"1": "찬 칸"}).items() if re.fullmatch(r"\d+", str(k)) and int(k) > 0}
        out.append({"rack": r["dev"], "n": int(rack.get("cols") or 9) * int(rack.get("rows") or 6), "items": items, "btn": btn["dev"], "pick": pick, "step": step["dev"],
                    "busy": 1 if pick else OUT_FROM, "run": run, "zone": "zone" + str(step["zone"])[1:], "label": w["label"]})
    return out


def clean(cfg, tgts) -> dict:
    """화면·파일에서 온 설정 다듬기 — 모르는 창고·품목은 버리고 개수는 1~칸 수(0 = 끔)"""
    cfg = cfg if isinstance(cfg, dict) else {}
    rules = {}
    for t in tgts:
        src = (cfg.get("rules") or {}).get(t["rack"]) or {}
        rules[t["rack"]] = {}
        for k in t["items"]:
            try:
                rules[t["rack"]][k] = max(0, min(int(src.get(k) or 0), t["n"]))
            except (TypeError, ValueError):
                rules[t["rack"]][k] = 0
    return {"mode": cfg.get("mode") if cfg.get("mode") in ("app", "ladder") else "ladder", "rules": rules}


# ---------------------------------------------------------------- 래더 방식
def _note(x) -> str:
    return rungnote.note_text(x) if str(x).startswith("NOTE") else ""


def blocks(ins) -> list[tuple[int, int]]:
    """앱이 넣은 자동 출고 덩이 [(처음, 끝 다음)]"""
    out, a = [], None
    for i, x in enumerate(ins):
        t = _note(x)
        if t.startswith(START):
            a = i
        elif t == END and a is not None:
            out.append((a, i + 1))
            a = None
    return out


def strip(ins) -> list[str]:
    drop = {i for a, b in blocks(ins) for i in range(a, b)}
    return [str(x) for i, x in enumerate(ins) if i not in drop]


def regs(ins) -> dict:
    """넣어 둔 회로에서 기준 개수의 자리를 읽는다 {재고표 첫 장치: {값: W 장치}} — 회로가 곧 기록이다"""
    out = {}
    for a, b in blocks(ins):
        res, rack = {}, {}
        for x in ins[a:b]:
            o = [q.text for q in x.operands]
            if x.op == "SER":
                res["D" + str(int(o[2][1:]) + 1)] = o[0][1:]
                rack = out.setdefault(o[1], {})
            elif x.op == "AND>=" and o[0] in res:
                rack[res[o[0]]] = o[1]
    return out


def flags(ins) -> list[str]:
    return [x.operands[0].text for a, b in blocks(ins) for x in ins[a:b] if x.op in ("SET",)]


def _section_end(ins, zone) -> int:
    """그 프로그램의 마지막 자리(다음 프로그램 머리 설명문 앞) — 없으면 END 앞"""
    at = None
    for i, x in enumerate(ins):
        m = rungnote.SECTION.search(_note(x))
        if m and at is not None:
            return i
        if m and m.group(1) == zone:
            at = i
    return next((i for i, x in enumerate(ins) if x.op == "END"), len(ins))


def insert(ins, tgts, extra=()) -> tuple[list[str], dict]:
    """→ (명령 줄들, {새 장치: 이름}). 이미 넣어 둔 덩이는 새로 바꾼다."""
    from gxw_ladder.ilcsv import parse_il_text
    r = parse_il_text("\n".join(strip(ins)))
    base = r[0] if isinstance(r, tuple) else r
    taken = humanize.used(base, extra)
    wused = {int(q.text[1:], 16) for x in base for q in x.operands if re.fullmatch(r"W[0-9A-F]+", q.text)} | {int(str(e)[1:], 16) for e in extra if re.fullmatch(r"W[0-9A-F]+", str(e))}
    w0, names, put = 0x100, {}, []

    def take(kind, near, n=1):
        got = humanize.free(base, kind, near, n, extra, taken)
        taken.update((kind, g) for g in got)
        return got[0]
    for t in tgts:
        near = int(t["step"][1:])
        flag, tim = f"M{take('M', near)}", f"T{take('T', min(near, 1400))}"
        L = [f'NOTE "{START}: {t["label"]}"']
        ser, calc, ask = [], [], []
        for k, nm in t["items"].items():
            d = take("D", near, 2)
            while w0 in wused:
                w0 += 1
            w, w0 = f"W{w0:X}", w0 + 1
            pos, cnt = f"D{d}", f"D{d + 1}"
            names.update({pos: f"자동출고 {t['label']} {nm} 칸", cnt: f"자동출고 {t['label']} {nm} 개수", w: f"자동출고 {t['label']} {nm} 기준"})
            calc.append(f"SER K{k} {t['rack']} {pos} K{t['n']}")
            ser = [f"LD {t['run']}"] if t["run"] else ["LD SM400"]
            ask += ser + [f"AND= {t['step']} K0" if t["pick"] else f"AND< {t['step']} K{t['busy']}", f"ANI {flag}", f"ANI {t['btn']}", f"AND<> {w} K0", f"AND>= {cnt} {w}"] \
                + ([f"MOV {pos} {t['pick']}"] if t["pick"] else []) + [f"SET {t['btn']}", f"SET {flag}"]
        names[flag] = f"자동출고 {t['label']} 요청 중"
        names[tim] = f"자동출고 {t['label']} 다시 시도"
        # 뒤에 적힌 순서: 개수 세기 → 시작했으면 요청 거두기 → 새 요청(거두는 것이 먼저라 켠 단추가 적어도 한 스캔은 남는다)
        L += ["LD SM400", *calc, f"LD {flag}", f"OUT {tim} K{int(RETRY * 10)}", f"LD {flag}", f"AND>= {t['step']} K{t['busy']}", f"OR {tim}", f"RST {t['btn']}", f"RST {flag}", *ask, f'NOTE "{END}"']
        put.append((t["zone"], L))
    lines = [str(x) for x in base]
    for zone, L in sorted(((_section_end(base, z), L) for z, L in put), key=lambda q: -q[0]):
        lines[zone:zone] = L
    return lines, names


# ---------------------------------------------------------------- 앱 방식
def count(plc, t) -> dict:
    """{값: (개수, 가장 작은 칸 번호)}"""
    a, out = int(t["rack"][1:]), {}
    for i in range(t["n"]):
        v = str(plc.rw(f"D{a + i}"))
        if v in t["items"]:
            c, first = out.get(v, (0, i + 1))
            out[v] = (c + 1, first)
    return out


class App:
    """앱이 출고 단추를 대신 누르기 — 1초마다 tick"""

    def __init__(self, press):
        self.press, self.asked, self.log = press, {}, []

    def tick(self, plc, tgts, rules, now) -> None:
        for t in tgts:
            step, at = plc.rw(t["step"]), self.asked.get(t["rack"])
            if step >= t["busy"]:
                self.asked.pop(t["rack"], None)              # 출고가 시작됐다
                continue
            if t["run"] and not plc.rbit(t["run"]) or (t["pick"] and step) or (at and now - at < RETRY) or (at and not t["pick"] and step):
                continue
            c = count(plc, t)
            over = [(c[k][0] - n, k) for k, n in (rules.get(t["rack"]) or {}).items() if n and k in c and c[k][0] >= n]
            if not over:
                self.asked.pop(t["rack"], None)
                continue
            _more, k = max(over)
            if t["pick"]:
                plc.write(t["pick"], c[k][1])
            self.press(t["btn"])
            self.asked[t["rack"]] = now
            self.log.append({"rack": t["rack"], "item": t["items"][k], "cell": c[k][1] if t["pick"] else 0, "n": c[k][0]})
            del self.log[:-20]
