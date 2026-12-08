"""회로 설명 — 래더의 회로마다 '어떤 장비의 어떤 기능인지'를 래더 오른쪽에 한 줄로.
(사용자: "레더에서 청크로 잡히는 덩어리 회로가 어떤 장비의 어떤 기능을 하는 회로인지 … 레더 오른쪽에 추가적으로 보여주는 옵션")

두 가지로 만든다:
  · rule — AI 없이 바로: 장치 이름(코멘트) · 그 장치가 달린 Factory IO 설비 · 명령에서 {unit 장비, func 하는 일}. 모든 회로에 늘 있다.
  · ai   — 사용자가 시켰을 때만(보이는 회로 / 전체): 회로 몇 개씩 묶어 AI에게 묻고 파일에 저장한다. 같은 회로(명령·장치 이름이 같음)면 다시 묻지 않는다.
저장: data/rungnotes/<매핑 파일 이름>.json {열쇠: {unit, func}} + "_guide"(이 공장에서 부르는 말 — AI에게 준다) · "_lr"([L 이름, R 이름] — 예: 파랑·초록 라인 / 금속 라인). 열쇠 = 회로의 명령 + 장치 이름의 해시 — 회로를 고치면 그 회로만 rule로 돌아간다."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from gxw_ladder.ladder import kind, split_rungs

BATCH = 30                     # AI에게 한 번에 묻는 회로 수
UNIT_MAX, FUNC_MAX = 70, 160
VERSION = 2                    # 설명 쓰는 법을 바꾸면 올린다(예전에 AI가 쓴 것은 다시 쓰게)

PREFAB = [(r"Emitter", "원료 공급기"), (r"Remover", "제거기"), (r"MachiningCenter", "가공기"), (r"StackerCrane", "창고 크레인"), (r"Pusher", "푸셔"),
          (r"PopUpWheelSorter|PivotArmSorter|Sorter", "분류기"), (r"ChainTransfer", "체인 이송기"), (r"Turntable", "턴테이블"), (r"Elevator", "엘리베이터"),
          (r"Palletizer", "팔레타이저"), (r"PickNPlace|Gantry", "집게"), (r"Positioning|Positioner|Clamp", "위치 결정기"), (r"StopBlade|RollerStop", "멈춤 장치"),
          (r"VisionSensor", "비전 센서"), (r"RFID", "RFID 리더"), (r"Scale", "저울"), (r"Tank", "탱크"), (r"LoadingConveyor", "적재 컨베이어"),
          (r"Conveyor", "컨베이어"), (r"Sensor|LightArray", "센서"), (r"Light|Siren", "경고등"), (r"Button|Selector|Switch", "버튼·스위치"), (r"Display", "표시기")]
OUT_OPS = {"OUT", "OUTH", "SET", "RST", "PLS", "PLF", "FF"}
CMP = re.compile(r"^(LD|AND|OR)(?:D|E|ED|\$)?(=|<>|>=|<=|>|<)$")
DEV = re.compile(r"^(?:SM|SD|SB|SW|ST|X|Y|M|L|B|F|S|D|W|R|ZR|T|C|V|Z)\d[0-9A-F]*$")
SECTION = re.compile(r"프로그램\s+(\S+)")
FB = re.compile(r"^FB\s+(\S+)\s+\((.+?)\)\s*-\s*(본문|입력|출력)")


def prefab_ko(prefab: str) -> str:
    return next((ko for rx, ko in PREFAB if re.search(rx, prefab or "")), prefab or "")


def note_text(ins) -> str:
    return re.sub(r'^NOTE\s*"?|"?$', "", str(ins)).strip()


def rungs(ins):
    """[(a, b, 구역, FB 인스턴스 글)] — 설명문·포인터가 아닌 회로만. 화면의 블록(blk.first = a)과 같은 자리."""
    out, sec, fb = [], "", ""
    for a, b in split_rungs(ins):
        if b - a == 1 and kind(ins[a].op) == "note":
            t = note_text(ins[a])
            m, f = SECTION.search(t), FB.match(t)
            if m:
                sec, fb = m.group(1), ""
            if f:
                fb = "" if f.group(3) == "출력" else f"{f.group(1)} ({f.group(2)})"
            continue
        if kind(ins[a].op) in ("note", "label", "end") or ins[a].op in ("END", "FEND"):
            continue
        out.append((a, b, sec, fb))
    return out


def devices(ins, a, b) -> list[str]:
    seen = []
    for i in ins[a:b]:
        for o in i.operands:
            if DEV.match(o.text) and o.text not in seen:
                seen.append(o.text)
    return seen


def key(ins, a, b, names) -> str:
    text = f"v{VERSION}\n" + "\n".join(str(i) for i in ins[a:b]) + "\n" + "|".join(str(names.get(d) or "") for d in devices(ins, a, b))
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def _num(t: str) -> str:
    return t[1:] if re.fullmatch(r"K-?\d+", t) else t


# 장치 이름에 쓰는 영어·약어 → 우리말(사용자: "설명들이 직관적이지 못한데, 어떤 장비의 어떤 움직임을 위한건지")
WORDS = [(r"CONV(?:EYOR)?\s*(\d*)", r"컨베이어\1"), (r"PUSHER", "푸셔"), (r"CLAMP", "클램프"), (r"VISION", "비전"), (r"BASE", "베이스"), (r"LID", "뚜껑"),
         (r"2\s*AXIS|TWO_?AXIS\d?", "2축 집게"), (r"3\s*AXIS|THREE_?AXIS\d?", "3축 집게"), (r"STK|STACKER(?:_INPUT|_OUTPUT)?", "창고 크레인"), (r"FORK", "포크"), (r"LIMIT", "끝 위치"),
         (r"PIVOT", "회전 분류기"), (r"SORTER", "분류기"), (r"TURN(?!T)", "회전"), (r"BELT", "벨트"), (r"EMIT(?:TER)?", "원료 공급"), (r"TANK\s*(\d*)", r"탱크\1"),
         (r"PALLET", "팔레트"), (r"LIFT|ELEV(?:ATOR)?", "리프트"), (r"GRAB", "집기"), (r"PICK", "집는 자리"), (r"FAIL|NG", "불량"), (r"RAISE", "들어올리기"), (r"ROLLER", "롤러"),
         (r"START", "시작"), (r"STOP", "정지"), (r"RESET", "리셋"), (r"FAULT|ERR(?:OR)?", "고장"), (r"BUSY", "동작 중"), (r"DONE|FINISH", "완료"), (r"SENSOR", "센서"),
         (r"MC\s*(\d)", r"가공기\1"), (r"CNC", "가공기"), (r"LEFT_?", "왼쪽 "), (r"RIGHT_?", "오른쪽 "), (r"BLUE", "파랑"), (r"GREEN", "초록"), (r"METAL", "금속"),
         (r"WSTEP|STEP", "단계"), (r"Z(\d{1,2})(?:내부)?(?=[\s>])", r"구역\1"), (r"COMMON", "공통")]
WORDS = [(re.compile(r"(?<![A-Za-z])" + rx + r"(?![A-Za-z])", re.I), ko) for rx, ko in WORDS]
STEP_LABEL = re.compile(r"STEP\s*(\d+)\s+(.+)", re.I)


class Ctx:
    """프로그램 전체를 한 번 훑어 둔 것: 우리말 이름 · 내부 신호가 결국 움직이는 장비 · 단계마다의 뜻"""

    def __init__(self, ins, names, parts, lr=None):
        self.side = lr if isinstance(lr, list) and len(lr) == 2 else ["왼쪽", "오른쪽"]
        self.ins, self.names, self.parts = ins, names, parts
        vs = [str(v) for v in names.values()]
        self.lr = sum(v.startswith("L ") for v in vs) >= 5 and sum(v.startswith("R ") for v in vs) >= 5      # 이름이 L …/R …로 왼쪽·오른쪽을 나누는 프로젝트
        self.rungs = rungs(ins)
        self.next, self.labels = {}, {}
        for a, b, _sec, _fb in self.rungs:
            reads, outs, steps = [], [], []
            for x in ins[a:b]:
                args = [o.text for o in x.operands]
                m = CMP.match(x.op)
                if m and len(args) >= 2:
                    if m.group(2) == "=" and not outs:
                        d, k = (args[0], args[1]) if args[1].startswith("K") else (args[1], args[0])
                        if k.startswith("K"):
                            steps.append((d, k[1:]))
                elif x.op in ("OUT", "SET") and args:
                    outs.append(args[0])
                elif x.op.startswith("MOV") and len(args) == 2 and args[1] in parts:
                    outs.append(args[1])
                elif re.match(r"^(LD|AND|OR)[PF]?$", x.op) and args:
                    reads.append(args[0])
            for d in reads:
                if re.match(r"^[MLB]\d", d) and "가동" not in str(names.get(d) or ""):
                    self.next.setdefault(d, []).extend(o for o in outs if o != d)
            for o in outs:
                m = STEP_LABEL.search(str(names.get(o) or ""))
                for d, n in steps:
                    if m and m.group(1) == n:
                        self.labels.setdefault((d, n), m.group(2).strip())

    def ko(self, d) -> str:
        t = str(self.names.get(d) or "")
        if not t:
            return _num(d)
        if self.lr:
            t = re.sub(r"^L ", "왼쪽 ", re.sub(r"^R ", "오른쪽 ", t))
        return self.word(t).replace("왼쪽", self.side[0]).replace("오른쪽", self.side[1])

    @staticmethod
    def word(t) -> str:
        for rx, ko in WORDS:
            t = rx.sub(ko, t)
        return re.sub(r"\s+", " ", t.replace("내부 ", " ").replace("_", " ")).strip()

    def drives(self, dev, deep=2) -> list[str]:
        """내부 신호가 켜지면 움직이는 출력(Y · 설비에 이어진 값) — 두 다리까지"""
        out, seen, cur = [], {dev}, [dev]
        for _ in range(deep):
            nxt = []
            for d in cur:
                for o in self.next.get(d, []):
                    if o in seen:
                        continue
                    seen.add(o)
                    if o.startswith("Y") or o in self.parts:
                        out.append(o)
                    else:
                        nxt.append(o)
            if out:
                break
            cur = nxt
        return out

    def machine(self, d) -> str:
        """출력 하나를 '무엇이'로: 이름 → 설비 종류 → 번호"""
        n = self.ko(d)
        k = prefab_ko(self.parts.get(d, ""))
        if n == d:
            return f"{k} {d}" if k else f"출력 {d}"
        return n if not k or k in n or any(w in n for w in ("컨베이어", "집게", "크레인", "클램프", "푸셔")) else f"{k} {n}"


def _list(xs, n=3) -> str:
    xs = list(dict.fromkeys(x for x in xs if x))
    return ", ".join(xs[:n]) + (f" 외 {len(xs) - n}" if len(xs) > n else "")


def motion(c: Ctx, moves) -> str:
    """[(출력, 덧붙임)] → '오른쪽 컨베이어 6대 돌리기, 왼쪽 푸셔전진' — 같은 쪽 컨베이어는 한 덩이로"""
    belts, rest = {}, []
    for d, t in dict.fromkeys(moves):
        n = c.machine(d)
        m = re.match(rf"^((?:{re.escape(c.side[0])}|{re.escape(c.side[1])})?\s*컨베이어)", n)
        if m and not t and n.endswith("구동"):
            belts.setdefault(m.group(1).strip(), []).append(n)
        elif t:
            rest.append(f"{n} {t}")
        else:
            rest.append(re.sub(r"클램프$", "클램프로 붙잡기", re.sub(r"\s*구동$", " 돌리기", n)) if re.search(r"구동$|클램프$|시작$|회전$|기$|전진$|후진$|이동$|공급$", n) else n + " 켜기")
    out = [f"{k} {len(v)}대 돌리기" if len(v) > 1 else re.sub(r"\s*구동$", " 돌리기", v[0]) for k, v in belts.items()]
    return _list(rest + out if rest and len(belts) else out + rest, 2)


def rule(c: Ctx, a, b, sec="", fb="") -> dict:
    """AI 없이: unit = 어떤 장비가 무엇을, func = 언제(와 그다음)"""
    ins, parts = c.ins, c.parts
    conds, acts, moves, label, nxt, owner = [], [], [], "", "", ""
    for x in ins[a:b]:
        op, args = x.op, [o.text for o in x.operands]
        base = op[:-1] if op.endswith("P") and op not in ("LDP", "ANDP", "ORP", "MPP") else op
        m = CMP.match(op)
        if m and len(args) >= 2:
            if acts or moves:
                continue
            d, k = (args[0], args[1]) if not args[0].startswith("K") else (args[1], args[0])
            n = c.ko(d)
            lab = c.labels.get((d, _num(k))) if m.group(2) == "=" else ""
            if "단계" in n and m.group(2) == "=":
                conds.append(f"{n} {_num(k)}" + (f"({c.word(lab)})" if lab else ""))
            elif m.group(2) == "<>" and k == "K0":
                conds.append(f"{n}이(가) 들어오면" if "단계" not in n else f"{n} 진행 중")
            else:
                conds.append(f"{n} {dict([('=', '='), ('<>', '≠'), ('>=', '이상'), ('<=', '이하'), ('>', '초과'), ('<', '미만')])[m.group(2)]} {_num(k)}" if m.group(2) in ("=", "<>")
                             else f"{n} {_num(k)} {dict([('>=', '이상'), ('<=', '이하'), ('>', '초과'), ('<', '미만')])[m.group(2)]}")
        elif re.match(r"^(LD|AND|OR|ANI|ORI)", op) and args and op != "ORB":
            d = args[0]
            if not acts and not moves and not d.startswith("SM") and "가동" not in str(c.names.get(d) or ""):
                off = op in ("LDI", "ANI", "ORI")
                t = c.ko(d)
                if re.match(r"^(T|ST)\d", d):
                    conds.append("시간이 다 되기 전" if off else "정한 시간이 지나면")
                elif "고장" in t and off:
                    continue                                 # '고장이 아니면'은 흔한 안전 조건 — 설명을 길게만 한다
                else:
                    conds.append(f"{t} {'꺼짐' if off else '켜짐'}")
        elif op in OUT_OPS and args:
            d = args[0]
            t = c.ko(d)
            m2 = STEP_LABEL.search(str(c.names.get(d) or ""))
            if d.startswith("Y") or d in parts:
                moves.append((d, "멈춤" if op == "RST" else "켜서 유지" if op == "SET" else ""))
            elif re.match(r"^(T|ST)\d", d) and op in ("OUT", "OUTH"):
                k = args[1] if len(args) > 1 else ""
                if re.fullmatch(r"K\d+", k):
                    acts.append(f"{int(k[1:]) * (0.01 if op == 'OUTH' else 0.1):g}초 기다림")
            elif re.match(r"^C\d", d) and op == "OUT":
                acts.append(f"{t if t != d else '개수'} 세기")
            elif op == "RST":
                acts.append(f"{t} 지움")
            else:
                if m2 and not label:
                    label = f"{m2.group(1)}단계 · {c.word(m2.group(2))}"
                for y in c.drives(d):
                    moves.append((y, ""))
                if not m2:
                    acts.append(f"'{t}' 신호" + (" 켜 둠" if op == "SET" else ""))
        elif base in ("MOV", "DMOV") and len(args) == 2:
            t = c.ko(args[1])
            if "단계" in t and args[0].startswith("K"):
                nxt, owner = _num(args[0]), t
            elif args[1] in parts or args[1].startswith("Y"):
                moves.append((args[1], f"= {_num(args[0])}" if args[0].startswith("K") else ""))
            else:
                acts.append(f"{t}에 {_num(args[0]) if args[0].startswith('K') else c.ko(args[0])} 기억")
        elif base in ("INC", "DINC", "DEC", "DDEC") and args:
            acts.append(f"{c.ko(args[0])} 하나 {'더하기' if 'INC' in base else '빼기'}")
        elif base == "BKRST" and args:
            acts.append("지난 신호 지움")
        elif base in ("CALL", "CJ") and args:
            acts.append(f"{args[0]}(으)로 {'부르기' if base == 'CALL' else '건너뛰기'}")
        elif kind(op) == "out" or (args and op not in ("ANB", "ORB", "MPS", "MRD", "MPP", "INV")):
            acts.append(f"{c.ko(args[-1])} 계산" if args and DEV.match(args[-1]) else f"{op} 계산")
    zone = c.word(re.sub(r"zone\s*(\d+)", r"구역\1", sec)) if sec else ""
    fbk = c.word(re.sub(r"[()]", " ", fb.split("(")[-1])) if fb else ""
    who = fbk or zone
    mv = motion(c, moves)
    if mv:
        unit = mv
        head = f"{who} {label}".strip() if label else ""
    elif label:
        unit, head = f"{who} {label}".strip(), ""
    elif acts:
        unit, head = f"{who}: {_list(acts, 2)}" if who else _list(acts, 2), ""
        acts = acts[2:]
    elif nxt:
        unit, head = f"{who}: {nxt}단계로 넘어감" if nxt != "0" else f"{who}: 처음(대기)으로 돌아감", ""
        nxt = ""
    else:
        unit, head = f"{who} 신호", ""
    rows = []
    if head:
        rows.append(head)
    conds = [re.sub(r"^(.*?)단계\s?(\d+) (.+) 켜짐$", r"\1\2단계(\3)", re.sub(r"^(.*?)단계 (\d+)(\(.+\))?$", r"\1\2단계\3", x)) for x in dict.fromkeys(conds)]
    if conds and not (head and len(conds) == 1):
        rows.append("언제: " + ", ".join(conds[:2]) + (f" 외 {len(conds) - 2}가지" if len(conds) > 2 else ""))
    if nxt:
        rows.append(f"그다음: {nxt}단계로" if nxt != "0" else "그다음: 처음(대기)으로")
    if not rows and acts:
        rows.append(_list(acts, 2))
    return {"unit": unit[:UNIT_MAX], "func": "\n".join(rows)[:FUNC_MAX]}


def all_notes(ins, names, parts, saved) -> dict:
    """{회로의 첫 명령 번호: {unit, func, by}}"""
    c, out = Ctx(ins, names, parts, saved.get("_lr")), {}
    for a, b, sec, fb in c.rungs:
        s = saved.get(key(ins, a, b, names))
        out[a] = {**s, "by": "ai"} if s else {**rule(c, a, b, sec, fb), "by": "rule"}
        out[a]["devs"] = rung_devs(ins, a, b)
    return out


# ---------------------------------------------------------------- 회로에 나오는 장치(X·Y 입출력 · M 릴레이 · D 레지스터 · 타이머 · 카운터)의 뜻
# 사용자: "청크내에 있는 d레지스터 같은 값에 대한 의미또한 직관적으로" · "M 릴레이에 대한 설명도 동일하게"
MEAN = re.compile(r"^(?:(?:M|L|D|R|C|T|ST)\d+|[XYBW][0-9A-F]+)$")


def rung_devs(ins, a, b) -> list:
    """[[장치, [그 회로에서 견주거나 넣는 값]]] — 나오는 차례대로"""
    out = {}
    for i in ins[a:b]:
        args = [o.text for o in i.operands]
        ks = [x[1:] for x in args if re.fullmatch(r"K-?\d+", x)]
        for d in args:
            if MEAN.match(d):
                out.setdefault(d, [])
                if d[0] in "DWR" and len(args) == 2:
                    out[d] += [k for k in ks if k not in out[d]]
    return [[d, v] for d, v in out.items()]


def dev_rule(c: Ctx, d) -> dict:
    """AI 없이: {name, vals}"""
    m = re.match(r"^(T|ST)\d", d)
    if m:
        for i in c.ins:
            if i.op in ("OUT", "OUTH") and len(i.operands) > 1 and i.operands[0].text == d and re.fullmatch(r"K\d+", i.operands[1].text):
                sec = int(i.operands[1].text[1:]) * (0.01 if i.op == "OUTH" else 0.1)
                return {"name": c.ko(d) if c.names.get(d) else "시간 재기", "vals": {}, "sec": round(sec, 2), "tick": 0.01 if i.op == "OUTH" else 0.1}
    name = c.machine(d) if d[0] in "XY" and (c.names.get(d) or d in c.parts) else c.ko(d) if c.names.get(d) else {"X": "이름 없는 입력", "Y": "이름 없는 출력", "M": "이름 없는 내부 신호", "C": "이름 없는 카운터"}.get(d[0], "이름 없는 값")
    return {"name": name, "vals": {n: c.word(t) for (x, n), t in c.labels.items() if x == d}}


def all_devs(ins, names, parts, saved) -> dict:
    """{장치: {name 뜻, vals {값: 뜻}, by}} — AI가 쓴 것은 장치의 이름(코멘트)이 그때와 같을 때만"""
    c, ai, out = Ctx(ins, names, parts, saved.get("_lr")), saved.get("_devs") or {}, {}
    for i in ins:
        for o in i.operands:
            d = o.text
            if d in out or not MEAN.match(d):
                continue
            s, r = ai.get(d), dev_rule(c, d)
            ok = s and s.get("was", "") == str(names.get(d) or "")
            out[d] = {**r, "name": s["name"], "vals": {**r["vals"], **(s.get("vals") or {})}, "by": "ai"} if ok else {**r, "by": "rule"}
    return out


def devs_todo(ins, names, saved, picks=None) -> list[str]:
    """AI가 아직 안 쓴 장치 — picks = 회로들(없으면 전체)"""
    ai, out = saved.get("_devs") or {}, []
    for a, b, *_ in (picks if picks is not None else rungs(ins)):
        for d, _k in rung_devs(ins, a, b):
            if d not in out and (d not in ai or ai[d].get("was", "") != str(names.get(d) or "")):
                out.append(d)
    return out


SYSTEM_D = """You explain PLC devices (X inputs, Y outputs, M relays, D registers, T timers, C counters) of one factory to a beginner who is looking at the ladder. Plain Korean.
Reply with JSON only: {"devs": {"M400": {"name": "..."}, "D400": {"name": "...", "vals": {"0": "...", "10": "..."}}, ...}} - one entry for every device given.
- X input: name = which sensor or button it is and what it tells while ON, at most 26 Korean characters, e.g. "푸셔 앞에 물건이 있음", "푸셔가 다 들어와 있음", "시작 버튼을 누름".
- Y output: name = which machine does what while ON, at most 26 Korean characters, e.g. "불량 빼는 푸셔를 밀어냄", "저울 앞 컨베이어를 돌림", "작업 중 표시등을 켬". An output without a name: tell it from the rung that drives it.
- M relay: name = what is true in the factory while it is ON, at most 26 Korean characters, e.g. "비전이 색을 읽기를 기다리는 중", "금속 라인 컨베이어 앞 구간을 돌려라", "푸셔가 고장 났다". Not "신호", not "플래그".
- D register: name = what the number means, at most 20 Korean characters, e.g. "금속 라인이 지금 몇 번째 일을 하는지", "비전이 읽은 뚜껑 종류", "탱크 물 높이".
  vals = for every constant listed for it, what that number means, at most 14 Korean characters each, e.g. {"0": "쉬는 중", "70": "양품 보내는 중"}. Omit vals when the numbers are only amounts.
- T timer: name = what it waits for or watches, at most 24 Korean characters, e.g. "부품이 자리 잡기를 기다림", "푸셔가 너무 오래 걸리는지 감시", "컨베이어를 조금 더 돌림". The app shows the seconds itself - do not write them.
- C counter: what it counts.
- No device numbers, no English abbreviations (but keep SCADA and HMI: "SCADA 화면", "HMI 화면"), no 왼쪽/오른쪽 (use the line or place names given). Use only what is given; if unknown, say what it is used for."""


def prompt_devs(ins, devs, names, parts, saved) -> str:
    c, want, rows = Ctx(ins, names, parts, saved.get("_lr")), set(devs), {d: {"set": [], "use": [], "k": {}} for d in devs}
    for a, b, sec, fb in c.rungs:
        s = saved.get(key(ins, a, b, names)) or rule(c, a, b, sec, fb)
        cap = f"{s['unit']} ({s['func']})".replace("\n", " ")[:90]
        for i in ins[a:b]:
            args = [o.text for o in i.operands]
            for n, d in enumerate(args):
                if d not in want:
                    continue
                w = i.op in OUT_OPS or (kind(i.op) == "out" and n == len(args) - 1) or (i.op.startswith(("MOV", "DMOV")) and n == 1)
                q = rows[d]["set" if w else "use"]
                if cap not in q and len(q) < 3:
                    q.append(cap)
                if d[0] in "DWR" and len(args) == 2:
                    for x in args:
                        if re.fullmatch(r"K-?\d+", x):
                            rows[d]["k"].setdefault(x[1:], (c.labels.get((d, x[1:])) or cap)[:60])
    g = saved.get("_guide")
    out = [f"[이 공장에서 부르는 말 — 꼭 이대로]\n{g}"] if g else []
    for d in devs:
        r = rows[d]
        mv = [c.machine(y) for y in c.drives(d)] if d[0] == "M" else []
        sec = dev_rule(c, d).get("sec") if d[0] in "TS" else None
        out.append(f"{d}: 이름 '{names.get(d) or '-'}'" + (f" · {sec:g}초 타이머" if sec else "") + (f" · 설비 {parts[d]}" if d in parts else "") + ("\n 바꾸는 회로: " + " / ".join(r["set"]) if r["set"] else "") + ("\n 쓰는 회로: " + " / ".join(r["use"]) if r["use"] else "")
                   + (f"\n 켜지면 움직이는 장비: {_list(mv, 4)}" if mv else "") + ("\n 값: " + " · ".join(f"{k}={t}" for k, t in list(r["k"].items())[:16]) if r["k"] else ""))
    return "\n".join(out)


def clean_devs(reply, devs, names) -> dict:
    got, out = (reply or {}).get("devs") if isinstance(reply, dict) else None, {}
    for d in devs:
        v = (got or {}).get(d)
        if isinstance(v, dict) and str(v.get("name") or "").strip():
            vals = v.get("vals") if isinstance(v.get("vals"), dict) else {}
            out[d] = {"name": str(v["name"]).strip()[:60], "vals": {str(k): str(t).strip()[:30] for k, t in vals.items() if re.fullmatch(r"-?\d+", str(k))}, "was": str(names.get(d) or "")}
    return out


def load(path) -> dict:
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(path, data: dict) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=0), encoding="utf-8")
    os.replace(tmp, p)


SYSTEM = """You write captions beside the rungs of a Mitsubishi PLC ladder, for a beginner who watches the real factory move. The reader must see at once WHICH MACHINE MAKES WHICH MOVEMENT.
Reply with JSON only: {"notes": {"<rung number>": {"unit": "...", "func": "..."}, ...}} - one entry for every rung given. Korean, plain words.
- unit (the headline, at most 24 Korean characters): "<기계> — <움직임>". Examples: "불량 빼는 푸셔 — 불량품을 밀어냄", "조립 자리 — 베이스와 뚜껑을 붙잡음", "창고 크레인 — 포크를 랙 쪽으로 뻗음", "입구 컨베이어 — 원료를 실어 보냄".
  An internal signal or step rung is also written as the movement it finally causes: use the "움직이는 장비" line given for that rung. "금속 라인 조립 자리 — 부품이 오기를 기다림" for a waiting step, "금속 라인 — 고장이면 멈춤" for a fault rung.
- func (at most 40 Korean characters): when or why it happens, in everyday words. Examples: "비전이 색을 읽으면 다음으로 넘어간다", "2초 동안 보낸 뒤 클램프로 붙잡는다".
- Do not use 왼쪽/오른쪽: the reader cannot picture which side. Name the place by the material it handles (파랑·초록 라인, 금속 라인) or by its place in the process
  (원료 입구, 가공기 앞, 조립 자리, 저울, 불량 빼는 곳, 팔레트 싣는 자리, 창고 앞, 출고 쪽). For a direction say toward what (선반 쪽, 물건 받는 쪽, 다음 컨베이어 쪽).
- Never write device numbers (M400, D30), register names, "STEP = 10", "신호 ON", "켜서 유지", arrows or English abbreviations (but keep SCADA and HMI: "SCADA 화면", "HMI 화면"): turn them into what a person would see (CONV = 컨베이어, LID = 뚜껑, BASE = 베이스, STK = 창고 크레인).
- Neighbouring rungs of the same machine must read like one story in order.
- Use only what is given. If the purpose really cannot be told, say plainly what changes; never invent a machine."""


def prompt(ins, picks, names, parts, guide="", old=None) -> str:
    """picks = rungs()의 항목들 · guide = 이 공장에서 부르는 말 · old = {첫 명령 번호: 예전 설명}(말만 고쳐 쓸 때)"""
    c, out = Ctx(ins, names, parts), [f"[이 공장에서 부르는 말 — 꼭 이대로]\n{guide}"] if guide else []
    for a, b, sec, fb in picks:
        devs = devices(ins, a, b)
        known = [f"{d}={names.get(d) or ''}" + (f" [{parts[d]}]" if d in parts else "") for d in devs if names.get(d) or d in parts]
        outs = [x.operands[0].text for x in ins[a:b] if x.op in ("OUT", "SET") and x.operands]
        moves = [c.machine(y) for o in outs for y in ([o] if o.startswith("Y") else c.drives(o))]
        steps = [f"{d}={n} 은 '{t}' 단계" for (d, n), t in c.labels.items() if d in devs and f"K{n}" in {o.text for x in ins[a:b] for o in x.operands}]
        out.append(f"[{a}] 구역 {sec or '-'}" + (f" · FB {fb}" if fb else "") + "\n" + " / ".join(str(i) for i in ins[a:b])[:700]
                   + ("\n이름: " + ", ".join(known)[:700] if known else "") + ("\n움직이는 장비: " + _list(moves, 6) if moves else "") + ("\n단계의 뜻: " + ", ".join(steps[:5]) if steps else "")
                   + (f"\n예전 설명: {old[a]['unit']} | {old[a]['func']}" if old and a in old else ""))
    return "\n\n".join(out)


def clean(reply, firsts) -> dict:
    """AI의 답 → {첫 명령 번호: {unit, func}} (물어본 회로만)"""
    got = (reply or {}).get("notes") if isinstance(reply, dict) else None
    out = {}
    for k, v in (got or {}).items():
        try:
            n = int(re.sub(r"\D", "", str(k)))
        except ValueError:
            continue
        if n in firsts and isinstance(v, dict) and str(v.get("func") or "").strip():
            out[n] = {"unit": str(v.get("unit") or "").strip()[:UNIT_MAX], "func": str(v["func"]).strip()[:FUNC_MAX]}
    return out
