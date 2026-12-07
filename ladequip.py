"""래더로 본 설비 — 설계(flowgen) 없이 사용자의 래더를 그대로 돌리는 프로젝트의 [설비 설정] 창.
(사용자: "설비 설정 탭은 기능을 하지 않는것 같다 … 현재 앱에서 적절한 역할을 할수 있도록")

설비 설정 창은 공정 설계와 Modbus 태그만 읽어, OPC 장면 + 래더 그대로인 프로젝트에서는 설비가 0대였다. 여기서는 설비에 이어진 PLC 장치를 래더에서 찾아:
  Book.rows()        설비마다 출력·입력(배치도·목록)
  Book.detail(i)     설비 하나: 출력마다 켜는 회로 · 그 조건(모두/하나라도) · 지금 맞는지 + 관련된 시간·값
  Book.values()      래더에서 사람이 고칠 만한 숫자(타이머 초 · 개수 · 설비에 주는 값 · 센서 기준값)
  set_values(...)    그 숫자만 바꾼 명령 목록
말은 회로 설명(rungnote.py)이 이미 써 둔 장치의 뜻을 쓴다."""
from __future__ import annotations

import os
import re

import rungnote
from gxw_ladder.ladder import Contact, Parallel, Series, build_rung, kind, step_numbers

FIRST = {"OUT", "OUTH", "SET", "RST", "PLS", "PLF", "FF", "INC", "INCP", "DEC", "DECP", "DINC", "DDEC"}      # 첫 피연산자에 쓰는 명령
RANGE = {"BKRST", "BKRSTP", "FMOV", "FMOVP", "BMOV", "BMOVP", "ZRST"}                                          # (…, 시작, 개수)
BIT = re.compile(r"^[XYMLBSF][0-9A-F]+$")
SENSOR = re.compile(r"Sensor|LightArray")
OPK = {"=": "=", "<>": "≠", ">=": "≥", "<=": "≤", ">": ">", "<": "<"}
DEEP = 2                        # 내부 신호(M)를 몇 다리까지 풀어 보여 줄지


def _elems(nodes) -> dict:
    """직렬 목록 → {t: all|any|c, …}"""
    out = []
    for n in nodes:
        if isinstance(n, Contact):
            out.append({"t": "c", "i": n.idx})
        elif isinstance(n, Parallel):
            out.append({"t": "any", "items": [_elems([x]) for x in n.items]})
        elif isinstance(n, Series):
            s = _elems(n.items)
            out += s["items"] if s["t"] == "all" else [s]
    return out[0] if len(out) == 1 else {"t": "all", "items": out}


def leaves(node):
    if node["t"] == "c":
        yield node["i"]
    else:
        for x in node["items"]:
            yield from leaves(x)


class Book:
    def __init__(self, ins, names, layout, saved, tags=None, cpu="", steps=()):
        self.ins, self.names, self.lay = ins, names, layout
        self.tags = {t["dev"]: t for t in tags or [] if t.get("dev")}
        self.parts = {d: p["prefab"] for p in layout["parts"] for d in p.get("devs") or []}
        self.c = rungnote.Ctx(ins, names, self.parts, saved.get("_lr"))
        self.mean = rungnote.all_devs(ins, names, self.parts, saved)
        self.saved, self.stepno, self.step_devs = saved, step_numbers(ins, cpu), set(steps)
        self.writers, self.rung_of, self.conds = {}, {}, {}
        for a, b, sec, fb in self.c.rungs:
            r = build_rung(ins, a, b)
            for i in range(a, b):
                self.rung_of[i] = (a, b, sec, fb)
            for extra, o in r.branches:
                if kind(ins[o].op) != "output":
                    continue
                cond = _elems(list(r.trunk) + list(extra))
                self.conds[o] = cond
                for d in self.dests(ins[o]):
                    self.writers.setdefault(d, []).append(o)

    @staticmethod
    def dests(x) -> list[str]:
        args = [o.text for o in x.operands]
        if not args:
            return []
        if x.op in FIRST:
            return args[:1]
        if x.op in RANGE and len(args) >= 2:
            m, n = re.match(r"^([A-Z]+)(\d+)$", args[-2]), re.match(r"^K(\d+)$", args[-1])
            if m and n and m.group(1) not in "XYBW":
                return [f"{m.group(1)}{int(m.group(2)) + k}" for k in range(min(int(n.group(1)), 512))]
            return args[-2:-1]
        return args[-1:]

    # ---------------------------------------------------------------- 말
    def name(self, d) -> str:
        return (self.mean.get(d) or {}).get("name") or (self.c.machine(d) if d in self.names or d in self.parts else d)

    def text(self, t) -> str:
        """장치 이름 조각 → 우리말(회로 설명과 같은 규칙)"""
        if self.c.lr:
            t = re.sub(r"^L ", "왼쪽 ", re.sub(r"^R ", "오른쪽 ", t))
        return self.c.word(t).replace("왼쪽", self.c.side[0]).replace("오른쪽", self.c.side[1])

    def part_name(self, p) -> str:
        outs = self.outs(p)
        raw = [str(self.names.get(d) or "") for d in outs or p.get("devs") or []]
        raw = [x for x in raw if x]
        k = rungnote.prefab_ko(p["prefab"])
        if not raw:
            return k
        cut = os.path.commonprefix(raw) if len(raw) > 1 else re.sub(r"\s*(구동|감지|생성|전진|WARN|판별값|\(\+\))$", "", raw[0].strip())
        if len(raw) > 1 and not all(len(x) == len(cut) or x[len(cut)] == " " for x in raw):
            cut = cut.rsplit(" ", 1)[0] if " " in cut.strip() else cut      # 낱말 가운데에서 잘렸으면 그 낱말은 뺀다
        n = (self.text(cut.strip()) or self.text(raw[0])).replace("원료 공급", "원료 공급기")
        if n in (self.c.side[0], self.c.side[1]):
            n = f"{n} {k}"
        return n if not k or k in n or any(w in n for w in ("컨베이어", "집게", "크레인", "클램프", "푸셔", "롤러", "리프트", "분류기", "센서", "비전", "RFID", "경광등")) else f"{n} {k}"

    def is_out(self, d) -> bool:
        return d.startswith("Y") or (not d.startswith("X") and (self.tags.get(d) or {}).get("dir") == "from_plc")

    def outs(self, p) -> list[str]:
        return [d for d in p.get("devs") or [] if self.is_out(d)]

    # ---------------------------------------------------------------- 목록
    def rows(self) -> list[dict]:
        out = []
        for p in self.lay["parts"]:
            ds = p.get("devs") or []
            if not ds:
                continue
            o = self.outs(p)
            sens = not o or bool(SENSOR.search(p["prefab"]))
            out.append({"part": p["i"], "key": p["key"], "name": self.part_name(p), "prefab": p["prefab"], "kind": rungnote.prefab_ko(p["prefab"]), "sensor": sens,
                        "outs": [{"dev": d, "name": self.name(d), "ways": []} for d in o], "ins": [{"dev": d, "name": self.name(d)} for d in ds if d not in o],
                        "unused": bool(o) and not any(self.writers.get(d) for d in o), "near": []})
        return out

    # ---------------------------------------------------------------- 조건(지금 맞는지까지)
    def leaf(self, i, plc) -> dict:
        x = self.ins[i]
        op, args = x.op, [o.text for o in x.operands]
        m = rungnote.CMP.match(op)
        out = {"t": "c", "i": i, "dev": "", "text": str(x), "ok": None, "now": ""}
        if args and "가동" in str(self.names.get(args[0]) or ""):
            out["base"] = True                               # 공장이 돌고 있으면 — 맞을 때는 보여 주지 않는다
        try:
            if m and len(args) >= 2:
                d, k = (args[0], args[1]) if not args[0].startswith("K") else (args[1], args[0])
                sym = m.group(2) if not args[0].startswith("K") else {">": "<", "<": ">", ">=": "<=", "<=": ">="}.get(m.group(2), m.group(2))
                vals = (self.mean.get(d) or {}).get("vals") or {}
                kt = k[1:] if k.startswith("K") else self.name(k)
                out.update(dev=d, text=f"{self.name(d)} {OPK[sym]} {kt}" + (f" ({vals[kt]})" if vals.get(kt) else ""), ok=bool(plc._cmp(op, args)))
                v = plc.rw(d)
                out["now"] = f"{v}" + (f" ({vals[str(v)]})" if vals.get(str(v)) else "")
            elif args:
                d, off = args[0], op in ("LDI", "ANI", "ORI", "LDPI", "LDFI", "ANDPI", "ANDFI", "ORPI", "ORFI")
                v = bool(plc.rbit(d))
                mv = self.mean.get(d) or {}
                tm = f" {mv['sec']:g}초" if mv.get("sec") else ""
                if tm:
                    word = "지나기 전" if off else "지남"
                else:
                    word = ("꺼지는 순간" if op.endswith("F") else "켜지는 순간" if op.endswith("P") else "꺼짐" if off else "켜짐")
                out.update(dev=d, text=self.name(d) + tm, word=word, ok=(not v) if off or word == "꺼지는 순간" else v)
        except Exception:  # noqa: BLE001 — 못 읽는 장치는 '모름'으로
            pass
        return out

    def cond(self, node, plc, deep=0, seen=()) -> dict:
        if node["t"] == "c":
            n = self.leaf(node["i"], plc)
            d = n["dev"]
            if deep and re.match(r"^[MLB]\d", d) and d not in seen and "가동" not in str(self.names.get(d) or ""):
                ws = [o for o in self.writers.get(d, []) if self.ins[o].op in ("OUT", "SET", "PLS")]
                if 0 < len(ws) <= 4:
                    subs = [self.cond(self.conds[o], plc, deep - 1, (*seen, d)) for o in ws]
                    n["sub"] = subs[0] if len(subs) == 1 else {"t": "any", "items": subs, "ok": any(s["ok"] for s in subs)}
            return n
        items = [self.cond(x, plc, deep, seen) for x in node["items"]]
        ok = all(x["ok"] is not False for x in items) if node["t"] == "all" else any(x["ok"] for x in items)
        return {"t": node["t"], "items": items, "ok": ok}

    def way(self, o, plc) -> dict:
        x = self.ins[o]
        args = [a.text for a in x.operands]
        a, b, sec, fb = self.rung_of[o]
        if x.op in ("OUT", "OUTH"):
            act, how = "on", "이때 켜짐"
        elif x.op == "SET":
            act, how = "hold", "이때 켜져서 유지"
        elif x.op == "RST" or x.op.startswith("BKRST"):
            act, how = "off", "이때 꺼짐"
        elif re.match(r"^D?E?MOVP?$", x.op):
            act, how = "val", f"이때 {self.num(args[-1], args[0])}"
        else:
            act, how = "val", "이때 계산해 넣음"
        s = self.saved.get(rungnote.key(self.ins, a, b, self.names))
        return {"act": act, "how": how, "i": o, "first": a, "step": self.stepno[a], "note": (s or {}).get("unit", ""), "cond": self.cond(self.conds[o], plc, DEEP)}

    def num(self, dev, k) -> str:
        if not k.startswith("K"):
            return f"'{self.name(k)}' 값을 넣음"
        vals = (self.mean.get(dev) or {}).get("vals") or {}
        s = (self.tags.get(dev) or {}).get("scale")
        v = f"{int(k[1:]) / s:g}" if s and s != 1 else k[1:]
        return f"{v}" + (f"({vals[k[1:]]})" if vals.get(k[1:]) else "") + "을(를) 넣음"

    def detail(self, i, plc) -> dict | None:
        p = next((q for q in self.lay["parts"] if q["i"] == i and q.get("devs")), None)
        if not p:
            return None
        row = next(r for r in self.rows() if r["part"] == i)
        forced = set(plc.forced)

        def now(d):
            try:
                return int(plc.rw(d))
            except Exception:  # noqa: BLE001
                return None
        outs = [{"dev": d["dev"], "name": d["name"], "bit": bool(BIT.match(d["dev"])), "now": now(d["dev"]), "scale": (self.tags.get(d["dev"]) or {}).get("scale") or 1,
                 "forced": d["dev"] in forced, "ways": [self.way(o, plc) for o in self.writers.get(d["dev"], [])[:8]]} for d in row["outs"]]
        ins = [{**d, "bit": bool(BIT.match(d["dev"])), "now": now(d["dev"]), "scale": (self.tags.get(d["dev"]) or {}).get("scale") or 1, "forced": d["dev"] in forced} for d in row["ins"]]
        return {**{k: row[k] for k in ("part", "key", "name", "prefab", "kind", "sensor", "unused")}, "outs": outs, "ins": ins,
                "users": self.users([d["dev"] for d in row["ins"]], i), "values": self.related(p)}

    def users(self, devs, me) -> list[dict]:
        """이 센서·신호를 보고 움직이는 설비들 — 출력의 조건에 바로 있거나 내부 신호를 거쳐"""
        want, out = set(devs), []
        if not want:
            return out
        for p in self.lay["parts"]:
            if p["i"] != me and any(want & self.seen(d) for d in self.outs(p)):
                out.append(p["i"])
        return out

    def seen(self, dev, deep=DEEP, skip=()) -> set:
        """그 장치를 켜는 조건에 나오는 장치들(내부 신호는 따라 들어감, 단계 레지스터는 그 단계로 넘어가는 조건까지)"""
        out = set()
        for o in self.writers.get(dev, []):
            for i in leaves(self.conds[o]):
                for a in self.ins[i].operands:
                    d = a.text
                    if rungnote.MEAN.match(d) and d not in out and d not in skip:
                        out.add(d)
                        if deep and re.match(r"^[MLB]\d", d) and "가동" not in str(self.names.get(d) or ""):
                            out |= self.seen(d, deep - 1, (*skip, dev))
        return out

    # ---------------------------------------------------------------- 고칠 수 있는 숫자
    def values(self) -> list[dict]:
        out = []
        for i, x in enumerate(self.ins):
            args = [o.text for o in x.operands]
            if i not in self.rung_of:
                continue
            a, _b, sec, fb = self.rung_of[i]
            grp = self.text(re.sub(r"[()]", " ", fb.split("(")[-1])).strip() if fb else self.text(re.sub(r"zone\s*(\d+)", r"구역\1", sec)) or "래더"
            zone = re.sub(r"zone\s*(\d+)", r"구역 \1", sec) or "래더"
            base = {"i": i, "was": str(x), "first": a, "step": self.stepno[a], "zone": zone, "group": grp}
            k = next((t for t in args if re.fullmatch(r"K-?\d+", t)), None)
            if k is None:
                continue
            n = int(k[1:])
            m = rungnote.CMP.match(x.op)
            if x.op in ("OUT", "OUTH") and re.match(r"^(T|ST)\d+$", args[0]):
                out.append({**base, "kind": "time", "dev": args[0], "name": self.name(args[0]), "raw": n, "scale": 100 if x.op == "OUTH" else 10, "unit": "초"})
            elif x.op == "OUT" and re.match(r"^C\d+$", args[0]) and n < 32767:      # 32767 = 세기만 하는 카운터
                out.append({**base, "kind": "count", "dev": args[0], "name": self.name(args[0]), "raw": n, "scale": 1, "unit": "번"})
            elif re.match(r"^MOVP?$", x.op) and len(args) == 2 and args[0] == k and n and args[1] in self.parts and (self.tags.get(args[1]) or {}).get("scale", 1) != 1:      # 밸브·높이 같은 양만(부품 종류·명령 번호는 뜻이 정해진 값)
                s = self.tags[args[1]]["scale"]
                out.append({**base, "kind": "set", "dev": args[1], "name": self.name(args[1]), "raw": n, "scale": s, "unit": "V" if s != 1 else "", "when": self.short(i)})
            elif m and m.group(1) in ("LD", "AND", "OR") and x.op == m.group(1) + m.group(2) and len(args) == 2:
                d = args[0] if args[1] == k else args[1]
                if d in self.parts and (self.tags.get(d) or {}).get("dir") == "to_plc" and self.tags[d].get("scale", 1) != 1:
                    s = self.tags[d]["scale"]
                    sym = m.group(2) if args[1] == k else {">": "<", "<": ">", ">=": "<=", "<=": ">="}.get(m.group(2), m.group(2))
                    out.append({**base, "kind": "limit", "dev": d, "name": f"{self.name(d)} {OPK[sym]}", "raw": n, "scale": s, "unit": "V" if s != 1 else "", "when": self.caption(a)})
        return out

    def caption(self, first) -> str:
        a, b, _s, _f = self.rung_of[first]
        s = self.saved.get(rungnote.key(self.ins, a, b, self.names)) or rungnote.rule(self.c, a, b, _s, _f)
        return str(s.get("unit") or "")

    def short(self, o) -> str:
        return self.caption(self.rung_of[o][0])

    def related(self, p) -> list[dict]:
        """이 설비의 시간·값: 설비의 장치를 바로 쓰는 것 + 출력의 조건에 나오는 타이머 + 그 조건과 같은 단계에서 재는 타이머 + 이 설비의 센서를 보는 타이머"""
        mine = set(p.get("devs") or [])
        near, pairs = set(mine), set()
        for d in self.outs(p):
            near |= self.seen(d)
            pairs |= self.step_pairs(d)
        near -= {d for d in near if "가동" in str(self.names.get(d) or "")}
        out = []
        for v in self.values():
            if v["kind"] in ("set", "limit"):
                hit = v["dev"] in mine
            else:
                c = self.conds.get(v["i"])
                lv = list(leaves(c)) if c else []
                ds = {o.text for j in lv for o in self.ins[j].operands}
                hit = v["dev"] in near or bool(ds & mine) or any(self.pair(j) in pairs for j in lv)
            if hit:
                out.append(v)
        return out

    def pair(self, i):
        x = self.ins[i]
        a = [o.text for o in x.operands]
        m = rungnote.CMP.match(x.op)
        return (a[0], a[1]) if m and m.group(2) == "=" and len(a) == 2 and a[0] in self.step_devs else None

    def step_pairs(self, dev, deep=DEEP, skip=()) -> set:
        out = set()
        for o in self.writers.get(dev, []):
            for i in leaves(self.conds[o]):
                q = self.pair(i)
                if q:
                    out.add(q)
                d = self.ins[i].operands[0].text if self.ins[i].operands else ""
                if deep and re.match(r"^[MLB]\d", d) and d not in skip and "가동" not in str(self.names.get(d) or ""):
                    out |= self.step_pairs(d, deep - 1, (*skip, dev))
        return out


    # ---------------------------------------------------------------- 창고(재고표가 래더 안에 있는 프로젝트)
    def next_steps(self, dev, plc, vals=None) -> list[dict]:
        """단계 레지스터 dev가 지금 값에서 어디로, 무엇이 맞으면 넘어가는가 [{to, text, first, step, alarm, cond}]"""
        now, vals, out = plc.rw(dev), {**((self.mean.get(dev) or {}).get("vals") or {}), **(vals or {})}, []
        for o in self.writers.get(dev, []):
            x = self.ins[o]
            src = x.operands[0].text if x.operands else ""
            if not re.match(r"^MOVP?$", x.op) or not re.fullmatch(r"K-?\d+", src):
                continue
            here = False
            for i in leaves(self.conds[o]):
                q = self.ins[i]
                m = rungnote.CMP.match(q.op)
                if m and m.group(2) == "=" and dev in [a.text for a in q.operands]:
                    here = here or f"K{now}" in [a.text for a in q.operands]
            if here:
                to, a = src[1:], self.rung_of[o][0]
                c = self.cond(self.conds[o], plc, DEEP)
                if c["t"] == "all":                          # '지금 이 단계'라는 조건은 뻔하니 뺀다
                    c["items"] = [n for n in c["items"] if n.get("dev") != dev]
                out.append({"to": to, "text": vals.get(to, ""), "first": a, "step": self.stepno[a], "alarm": int(to) >= 900, "cond": c})
        return sorted(out, key=lambda q: q["alarm"])

    def warehouses(self, pages, plc) -> list[dict]:
        """HMI 정의의 창고 칸(rack) 하나가 창고 하나 — 그 재고표를 만지는 프로그램(zone7 · zone8 …)이 그 창고의 일이다"""
        ws = [w for p in pages for w in p.get("widgets") or []]
        out, done = [], set()
        for w in ws:
            m = re.match(r"^D(\d+)$", str(w.get("dev") or ""))
            if w.get("type") != "rack" or not m or w["dev"] in done:
                continue
            done.add(w["dev"])
            base, r = int(m.group(1)), w.get("rack") or {}
            n = int(r.get("cols") or 9) * int(r.get("rows") or 6)
            secs = set()
            for i, (_a, _b, sec, _fb) in self.rung_of.items():
                for a in self.ins[i].operands:
                    q = re.match(r"^D(\d+)(Z\d+)?$", a.text)
                    if q and (base <= int(q.group(1)) < base + n or q.group(2) and int(q.group(1)) == base - 1):
                        secs.add(sec)
            secs = sorted(s for s in secs if re.search(r"\d", s))      # common(전체 지우기)은 창고의 일이 아니다
            zones = {"Z" + re.search(r"\d+", s).group() for s in secs}
            mine, seen = {"step": [], "lamp": [], "number": [], "button": []}, set()
            for x in ws:
                if x.get("zone") in zones and x.get("type") in mine and x.get("dev") not in seen and not str(x.get("dev")).startswith("D30"):
                    seen.add(x["dev"])
                    v = {**((self.mean.get(x["dev"]) or {}).get("vals") or {}), **(x.get("values") or {})}
                    mine[x["type"]].append({**x, "values": v})
            for s in mine["step"]:
                s["name"] = self.name(s["dev"])
                s["now"], s["next"] = plc.rw(s["dev"]), self.next_steps(s["dev"], plc, s["values"])
            crane = next((p["i"] for p in self.lay["parts"] if "StackerCrane" in p["prefab"]
                          and any(self.rung_of[o][2] in secs for d in self.outs(p) for o in self.writers.get(d, []))), None)
            out.append({"rack": w, "label": re.sub(r"\s*\(.*\)$", "", w.get("label") or "창고").replace(" 재고", ""), "crane": crane, "steps": mine["step"], "lamps": mine["lamp"],
                        "numbers": mine["number"], "buttons": mine["button"], "values": [v for v in self.values() if v["zone"].replace(" ", "") in {re.sub(r"zone", "구역", s) for s in secs}]})
        return out


def set_values(ins, edits, allowed) -> list[str]:
    """edits[{i, was, raw}] → 그 숫자만 바꾼 명령 줄들. 래더가 그사이 바뀌었거나 고칠 수 있는 숫자가 아니면 ValueError."""
    lines, ok = [str(x) for x in ins], {v["i"]: v for v in allowed}
    if not edits:
        raise ValueError("바꾼 값이 없습니다")
    for e in edits:
        i, raw = int(e["i"]), int(e["raw"])
        v = ok.get(i)
        if not v or lines[i] != e.get("was"):
            raise ValueError("그사이 래더가 바뀌었습니다 — 창을 다시 열어 주세요")
        lo = 1 if v["kind"] in ("time", "count") else -32768
        if not lo <= raw <= 32767:
            raise ValueError(f"{v['name']}: {lo / v['scale']:g}~{32767 / v['scale']:g} 사이로 적어 주세요")
        lines[i] = re.sub(rf"(?<!\S)K{v['raw']}(?!\S)", f"K{raw}", lines[i], count=1)
    return lines
