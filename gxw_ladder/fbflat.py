"""레이블·FB(펑션 블록)를 쓰는 GX Works2 프로젝트 → 실제 장치만 쓰는 프로그램.

GX Works2는 레이블 있는 프로젝트를 컴파일할 때 레이블마다 장치를 자동으로 주고 FB 본문을 호출 자리에 펼친다. 앱의 소프트 PLC는 장치만 알므로 같은 일을 한다.

파일에서 본 모양(POWER ON 팀의 intel_twin.gxw, Q03UDV):
- 레이블       : 명령 뒤의 [df + ASCII 이름] 레코드 = 그 명령의 피연산자(decoder가 Operand.label로 읽는다).
- FB 호출      : NOTE ";FB BLK START fb(inst)"      ← 여기부터 인스턴스 inst
                   LD M610 / OUT _Start               ← 입력 핀에 넣기(`_핀`), `_TRUE` = 늘 켜짐
                   LD _TRUE / MOV D5023 _PosX
                 NOTE ";FB START" … ";FB END"       ← FB 본문이 들어갈 자리(사이의 NOTE는 핀 목록)
                   LD _TRUE / MOV _SetX D5020         ← 출력 핀 꺼내기
                   LD _Grab / OUT YDE
                 NOTE ";FB BLK END"
- 레이블 형식  : <이름>.Labels.lh — UTF-16 글자열이 이름 · 형식(BOOL · INT · TIMER …) 순으로.
- FB인 프로그램: 다른 프로그램이 FB BLK START로 부르는 것(스캔 프로그램에는 <이름>.tsk가 있다).

**GX Works2가 컴파일한 결과는 파일에 있다 — `<프로그램>.res`**(첫 코드 = 컴파일된 프로그램. 레이블이 없는 프로그램은 .pou 코드와 같고,
FB를 부르는 프로그램은 FB가 펼쳐지고 레이블이 실제 장치로 바뀐 코드다. intel_twin의 13개 스캔 프로그램 모두 확인).
거기서 본 GX Works2의 컴파일 규칙(intel_twin 13개 프로그램 모두 이 규칙으로 .res와 명령 하나하나가 같다):
- 입력 핀이 장치 하나에 바로 이어져 있으면(`LD X5A / OUT _detec`, `LD _TRUE / MOV D5013 _PosX`) 핀 자리에 그 장치를 그대로 쓴다(복사하지 않음).
- 상수가 들어가는 입력(`LD _TRUE / MOV K1000 _PickX`)은 핀에 장치를 주고 그 회로를 본문 앞에 남긴다(`LD SM400 / MOV K1000 D13298`).
- 출력 핀이 장치 하나로 바로 나가면(`LD _Grab / OUT YD6`, `LD _TRUE / MOV _SetX D5010`) 본문이 그 장치에 바로 쓴다.
- 그 밖의 레이블(본문의 VAR)은 자동 할당 범위의 **끝에서부터 아래로**(M9206 · D13306 · T2035 … — Param.wpa의 장치 점수 M 9216 · D 13312 · T 2048).
그래서 .res가 있으면 그것과 맞춰 본 **실제 장치 번호**를 쓴다(flatten()["source"][프로그램] = "res").
.res가 없거나(한 번도 변환하지 않은 프로젝트) 소스와 안 맞으면(소스를 고치고 변환하지 않음) 같은 규칙으로 펼치고 장치는 어림한다(BASE부터 위로 — "guess").
프로그램을 도는 순서는 Param.wpa의 프로그램 설정(블록 0x7000)에서 읽고, 없으면 이름 순(숫자는 수로: zone2 < zone10).
"""
from __future__ import annotations

import re
import struct

from .decoder import Instruction, Operand, _walk, decode_records, family_of
from .ladder import step_numbers

BASE = {"M": 6000, "D": 10000, "T": 1000, "C": 500}
TRUE = "SM400"
ALL = "전체"                                   # 모든 스캔 프로그램을 이어 붙인 가상의 프로그램 이름
WORD_T = {"INT": 1, "WORD": 1, "ANY16": 1, "DINT": 2, "DWORD": 2, "REAL": 2, "TIME": 2, "ANY32": 2}
TIMER_T = {"TIMER", "RETENTIVETIMER", "RETENTIVE_TIMER", "LONGTIMER", "LONG_TIMER"}
COUNTER_T = {"COUNTER", "LONGCOUNTER", "LONG_COUNTER"}
TYPE_WORDS = set(WORD_T) | TIMER_T | COUNTER_T | {"BOOL", "BIT", "FALSE", "TRUE"}
BIT_OPS = {"LD", "LDI", "AND", "ANI", "OR", "ORI", "OUT", "SET", "RST", "PLS", "PLF", "LDP", "LDF", "ANDP", "ANDF", "ORP", "ORF"}
_BLK = re.compile(r";FB BLK START (\w+)\((\w+)\)")
_CONTACT = re.compile(r"^(LD|AND|OR|ANI|LDI|ORI|ANB|ORB|MPS|MRD|MPP|INV|MEP|MEF|EGP|EGF)")
_CONST = re.compile(r"^(K-?\d+|H[0-9A-Fa-f]+|E[-+0-9.eE]+|\".*\")$")
MARK_IN, MARK_BODY, MARK_OUT = "입력", "본문", "출력"


def has_labels(programs) -> bool:
    return any(o.label for p in programs for i in p.instructions for o in i.operands)


def _note(ins: Instruction) -> str:
    return ins.operands[0].text.strip('"') if ins.op == "NOTE" and ins.operands else ""


def natural(name: str):
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", name)]


def lh_types(b: bytes) -> dict[str, str]:
    """Labels.lh(·Global.gh) → {레이블: 형식}"""
    strs = [m.group(0).decode("utf-16-le") for m in re.finditer(rb"(?:[\x20-\x7e]\x00){2,}", b or b"")]
    out: dict[str, str] = {}
    for a, t in zip(strs, strs[1:]):
        if re.fullmatch(r"[A-Za-z_]\w*", a) and a.upper() not in TYPE_WORDS and t.strip().upper() in TYPE_WORDS - {"FALSE", "TRUE"} and a not in out:
            out[a] = t.strip().upper()
    return out


def program_order(files: dict) -> list[str]:
    """Param.wpa의 프로그램 설정(블록 0x7000: [길이 u16][0x7000][개수 u16] + 개수 × [0e 00][이름 8바이트][종류 2][0 2])
    → 실행 순서의 프로그램 이름(대문자, 공백 뗌). 못 읽으면 []."""
    b = files.get("Param.wpa") or b""
    i = 0
    while i + 6 <= len(b):
        n, bid = struct.unpack_from("<HH", b, i)
        if n < 4:
            break
        if bid == 0x7000:
            cnt = struct.unpack_from("<H", b, i + 4)[0]
            if 6 + 14 * cnt != n:
                return []
            out = []
            for k in range(cnt):
                e = b[i + 6 + 14 * k: i + 20 + 14 * k]
                if e[:2] != b"\x0e\x00":
                    return []
                out.append(e[2:10].decode("ascii", "replace").strip())
            return out
        i += n
    return []


def res_code(b: bytes, cpu: str = "Q03UDV") -> list[Instruction] | None:
    """<프로그램>.res의 첫 코드(GX Works2가 컴파일한 프로그램) → 명령. 형식이 다르면 None.
    .res = [머리 54][길이 u32][코드][8바이트][둘째 길이][둘째 코드][꼬리] — gxwwrite._new_res와 같은 형식."""
    if not b or len(b) < 70:
        return None
    n1 = struct.unpack_from("<I", b, 54)[0]
    if 58 + n1 + 12 > len(b):
        return None
    recs = _walk(b[58:58 + n1], 0)
    if not recs or sum(len(r) + 2 for r in recs) != n1:
        return None
    return decode_records(recs, family_of(cpu))


def kind_of(name: str, typ: str, body) -> tuple[str, int]:
    """레이블 → (장치 종류, 차지하는 수). 형식을 못 읽었으면 쓰임새로."""
    if typ in TIMER_T:
        return ("ST", 1) if typ.startswith("RETENTIVE") else ("T", 1)
    if typ in COUNTER_T:
        return "C", 1
    if typ in ("BOOL", "BIT"):
        return "M", 1
    if typ in WORD_T:
        return "D", WORD_T[typ]
    bit = word = timer = False
    for ins in body:
        for j, o in enumerate(ins.operands):
            if o.label and o.text == name:
                if ins.op in ("OUT", "OUTH") and j == 0 and len(ins.operands) >= 2:
                    timer = True
                elif ins.op in BIT_OPS and not (ins.op in ("OUT", "OUTH") and j >= 1):     # OUT T K? — 둘째는 설정값(워드)
                    bit = True
                else:
                    word = True
    return ("T", 1) if timer else ("D", 1) if word and not bit else ("M", 1)


def _plain(text: str) -> Instruction:
    return Instruction("NOTE", [Operand('"' + text.replace('"', "'") + '"')])


class _Ref:
    """아직 장치가 정해지지 않은 레이블 자리"""
    __slots__ = ("key",)

    def __init__(self, key):
        self.key = key


def _circuits(instrs):
    """[명령] → 회로 목록(출력 뒤에 다시 LD 계열이 오면 새 회로). 설명문은 따로 한 덩어리."""
    out, cur, had_out = [], [], False
    for i in instrs:
        if i.op == "NOTE":
            if cur:
                out.append(cur)
            out.append([i])
            cur, had_out = [], False
            continue
        if had_out and i.op.startswith("LD"):
            out.append(cur)
            cur, had_out = [], False
        cur.append(i)
        if not _CONTACT.match(i.op):
            had_out = True
    if cur:
        out.append(cur)
    return out


def flatten(programs, files: dict | None = None, base: dict | None = None, use_res: bool = True, cpu: str = "Q03UDV") -> dict:
    """programs = [Program(name, instructions)] → {
        programs: {이름: [Instruction]}  — 스캔 프로그램마다 레이블을 장치로 바꾸고 FB를 펼친 것(END 포함),
        all: [Instruction]               — 그것들을 순서대로 이은 것(END는 맨 끝 하나),
        order, fbs, names: {장치: "프로그램 | 인스턴스.레이블"}, instances: [(프로그램, fb, 인스턴스)],
        source: {이름: "res" | "guess" | "plain"}, src_index: {이름: [원래 명령 번호 | None]},
        src_steps: {이름: [인쇄본(소스)의 스텝 | None — FB를 펼쳐 넣은 명령·표시]}, errors: [글], notes: [글]}"""
    files = files or {}
    by = {p.name: p.instructions for p in programs}
    called = {m.group(1) for ins_list in by.values() for i in ins_list for m in [_BLK.match(_note(i))] if m}
    fbs = sorted(n for n in by if n in called)
    scans = [n for n in by if n not in called]
    param = program_order(files)
    up = {n.upper(): n for n in scans}
    order = [up[x] for x in param if x in up] if param else []
    order += sorted((n for n in scans if n not in order), key=natural)
    types = {n: lh_types(files.get(n + ".Labels.lh", b"")) for n in by}
    gtypes: dict[str, str] = {}
    for fn, b in sorted(files.items()):
        if fn.lower().endswith(".gh"):
            gtypes.update(lh_types(b))
    nxt = dict(BASE)
    nxt.update(base or {})
    names: dict[str, str] = {}
    errors: list[str] = []
    notes: list[str] = []
    instances: list[tuple] = []
    source: dict[str, str] = {}
    src_index: dict[str, list] = {}
    src_steps: dict[str, list] = {}
    gvars: dict[str, str] = {}                 # 글로벌 레이블은 프로젝트에 하나(어느 프로그램이 먼저 써도 같은 장치)

    def compile_prog(p: str):
        """→ (틀: [(명령, 피연산자들 — Operand | _Ref, 표시 | None, 원래 번호 | None)], 변수 {열쇠: (종류, 수, 이름)}, 별칭 {열쇠: 값})"""
        out: list = []
        vars_: dict[str, tuple] = {}
        alias: dict[str, object] = {}
        insts: list = []
        calls: list = []

        def var(key, kind, n, what):
            vars_.setdefault(key, (kind, n, what))
            return _Ref(key)

        def local(nm: str, scope_types: dict, scope_body, prefix: str, what: str):
            if nm == "_TRUE":
                return Operand(TRUE)
            if "." in nm:                                        # 밖에서 inst.핀 — 그 인스턴스의 핀 자리(핀이 장치로 바뀌었으면 그 장치)
                inst, pin = nm.split(".", 1)
                fb = dict((i[2], i[1]) for i in insts).get(inst) or _decl_fb(p, inst)
                if not fb:
                    errors.append(f"{p}: {nm} — 이 프로그램에 {inst}라는 FB 인스턴스가 없습니다")
                    return Operand(nm)
                k, n = kind_of(pin, types.get(fb, {}).get(pin, ""), by.get(fb, []))
                return var(f"{prefix}{inst}.{pin}", k, n, f"{what}{inst}.{pin}")
            if nm not in scope_types and nm in gtypes:
                k, n = kind_of(nm, gtypes[nm], scope_body)
                return var(f"@global.{nm}", k, n, f"글로벌 | {nm}")
            k, n = kind_of(nm, scope_types.get(nm, ""), scope_body)
            return var(f"{prefix}{nm}", k, n, f"{what}{nm}")

        def emit(ins, resolve, src):
            if not any(o.label for o in ins.operands):
                out.append((ins, list(ins.operands), None, src))
                return
            out.append((ins, [resolve(o) if o.label else o for o in ins.operands], None, src))

        def mark(fb, inst, what, src=None):
            out.append((None, None, f"FB {fb} ({inst}) - {what}", src))

        def block(seg, fb, inst, prefix, what, resolve_outer, stack, src0):
            """FB 호출 덩어리 하나: seg = [BLK START … BLK END]"""
            key = f"{prefix}{inst}"                            # 변수 열쇠의 앞머리 (예: zone5|left3axis)
            shown = (what + inst).split(" | ", 1)[-1]             # 화면 이름: left3axis · 겹친 FB면 outer.inner
            instances.append((p, fb, shown))
            insts.append((p, fb, inst))
            try:
                a = next(k for k, i in enumerate(seg) if _note(i) == ";FB START")
                z = next(k for k, i in enumerate(seg) if _note(i) == ";FB END")
            except StopIteration:
                errors.append(f"{p}: FB {fb}({inst}) 호출에 ;FB START / ;FB END가 없습니다")
                return
            ins_part, out_part = seg[1:a], seg[z + 1:-1]
            if fb not in by:
                errors.append(f"{p}: FB {fb}의 본문이 프로젝트에 없습니다")
            if fb in stack:
                errors.append(f"{p}: FB {fb}가 자기 자신을 부릅니다({' → '.join(stack + [fb])}) — 펼치지 않습니다")
                return
            ftypes, fbody = types.get(fb, {}), by.get(fb, [])

            def pin_ref(nm):                                   # 부르는 쪽의 `_핀`
                pin = nm[1:]
                k, n = kind_of(pin, ftypes.get(pin, ""), fbody)
                return var(f"{key}.{pin}", k, n, f"{what}{inst}.{pin}")

            def call_side(o):
                if o.text == "_TRUE":
                    return Operand(TRUE)
                if o.text.startswith("_") and len(o.text) > 1:
                    return pin_ref(o.text)
                return resolve_outer(o)

            def subst(pin, val):
                k = f"{key}.{pin}"
                old = alias.get(k)
                if old is not None and _txt(old) != _txt(val):
                    errors.append(f"{p}: {inst}.{pin} 핀이 두 곳({_txt(old)} · {_txt(val)})에 이어져 있습니다 — 첫 것만 씁니다")
                    return
                alias[k] = val

            # FB 상자의 입출력 연결점(GX Works2의 FB 상자처럼 화면에 그린다) — 핀 이름과 그 핀에 이어진 것(장치·상수·조건), 장치는 나중에 실제 장치로 푼다
            pins = {"fb": fb, "inst": shown, "ins": [], "outs": []}
            calls.append(pins)

            def pin_of(o):
                return o.label and o.text.startswith("_") and o.text != "_TRUE"

            def conds(cs):                                    # 앞의 접점들 → [(부정?, 피연산자)] (늘 켜짐은 뺀다)
                r = []
                for i in cs:
                    if _CONTACT.match(i.op) and i.operands and i.operands[0].text != "_TRUE":
                        r.append((i.op in ("LDI", "ANI", "ORI"),
                                  call_side(i.operands[0]) if i.operands[0].label else i.operands[0]))
                return r

            for c in _circuits(ins_part):
                last = c[-1]
                if last.op == "NOTE" or not last.operands:
                    continue
                dst = last.operands[0] if last.op in ("OUT", "OUTH", "SET", "RST") else last.operands[-1]
                if not pin_of(dst):
                    continue
                src = conds(c[:-1])
                if last.op not in ("OUT", "OUTH", "SET", "RST"):
                    v = last.operands[0]
                    src = [(False, call_side(v) if v.label else v)] + src
                pins["ins"].append((dst.text[1:], src))
            for c in _circuits(out_part):
                if c[-1].op == "NOTE" or not c[-1].operands:
                    continue
                last = c[-1]
                pin = next((o for i in c for o in i.operands if pin_of(o)), None)
                if pin is None:
                    continue
                dst = last.operands[0] if last.op in ("OUT", "OUTH", "SET", "RST") else last.operands[-1]
                pins["outs"].append((pin.text[1:], [(False, call_side(dst) if dst.label else dst)]))
            kept_in, kept_out = [], []
            for c in _circuits(ins_part):
                f = _pin_form(c, "in")
                if f:
                    subst(f[0], call_side(f[1]) if f[1].label else f[1])
                else:
                    kept_in.append(c)
            for c in _circuits(out_part):
                f = _pin_form(c, "out")
                if f:
                    subst(f[0], call_side(f[1]) if f[1].label else f[1])
                else:
                    kept_out.append(c)
            mark(fb, shown, MARK_IN, src0)                      # 인쇄본은 FB 상자 하나를 이 스텝의 회로로 센다
            for c in kept_in:
                for i in c:
                    if i.op != "NOTE":
                        emit(i, call_side, None)
            mark(fb, shown, MARK_BODY)
            if fb in by:
                def inner(o):
                    if o.text == "_TRUE":
                        return Operand(TRUE)
                    if o.text not in ftypes and o.text in gtypes:
                        k, n = kind_of(o.text, gtypes[o.text], fbody)
                        return var(f"@global.{o.text}", k, n, f"글로벌 | {o.text}")
                    if "." in o.text:
                        return local(o.text, ftypes, fbody, key + ".", f"{what}{inst}.")
                    k, n = kind_of(o.text, ftypes.get(o.text, ""), fbody)
                    return var(f"{key}.{o.text}", k, n, f"{what}{inst}.{o.text}")
                walk([i for i in fbody if i.op != "END"], inner, key + ".", f"{what}{inst}.", stack + [fb], None)
            mark(fb, shown, MARK_OUT)
            for c in kept_out:
                for i in c:
                    if i.op != "NOTE":
                        emit(i, call_side, None)

        def walk(instrs, resolve, prefix, what, stack, src_of):
            k = 0
            while k < len(instrs):
                ins = instrs[k]
                s = _note(ins)
                m = _BLK.match(s) if s else None
                if m:
                    depth, j = 0, k
                    while j < len(instrs):
                        t = _note(instrs[j])
                        if _BLK.match(t):
                            depth += 1
                        elif t == ";FB BLK END":
                            depth -= 1
                            if depth == 0:
                                break
                        j += 1
                    if j >= len(instrs):
                        errors.append(f"{p}: FB {m.group(1)}({m.group(2)}) 호출이 ;FB BLK END 없이 끝납니다")
                        return
                    block(instrs[k:j + 1], m.group(1), m.group(2), prefix, what, resolve, stack, src_of(k) if src_of else None)
                    k = j + 1
                    continue
                if s in (";FB START", ";FB END", ";FB BLK END"):
                    errors.append(f"{p}: 짝이 맞지 않는 {s}")
                    k += 1
                    continue
                if ins.op.startswith("?df"):
                    errors.append(f"{p}: 읽지 못한 레이블 레코드 {ins.op} (배열·구조체 레이블은 아직 모릅니다)")
                emit(ins, resolve, src_of(k) if src_of else None)
                k += 1

        def top(o):
            return local(o.text, types.get(p, {}), by[p], f"{p}|", f"{p} | ")

        walk(by[p], top, f"{p}|", f"{p} | ", [], lambda k: k)
        return out, vars_, alias, calls

    def _decl_fb(p, inst):
        """프로그램의 Labels.lh에서 인스턴스 선언(이름 다음 글자열이 FB 이름)을 찾는다"""
        b = files.get(p + ".Labels.lh", b"")
        strs = [m.group(0).decode("utf-16-le") for m in re.finditer(rb"(?:[\x20-\x7e]\x00){2,}", b or b"")]
        for a, t in zip(strs, strs[1:]):
            if a == inst and t in by:
                return t
        return None

    def chase(v, alias, seen=()):
        while isinstance(v, _Ref) and v.key in alias and v.key not in seen:
            seen = seen + (v.key,)
            v = alias[v.key]
        return v

    def materialize(tpl, vars_, alias, devmap):
        res, idx = [], []
        for ins, ops, mk, src in tpl:
            if mk is not None:
                res.append(_plain(mk))
                idx.append(src)
                continue
            new, changed = [], False
            for o in ops:
                if isinstance(o, _Ref):
                    v = chase(o, alias)
                    if isinstance(v, _Ref):
                        v = Operand(devmap[v.key])
                    elif v.label:
                        v = Operand(v.text)
                    new.append(Operand(v.text, v.raw if not v.label else b"", v.pre))
                    changed = True
                elif o.label:                                 # 풀지 못한 레이블(오류에 적었다)
                    new.append(Operand(o.text))
                    changed = True
                else:
                    new.append(o)
            res.append(Instruction(ins.op, new, b"" if changed else ins.raw, ins.known, ins.common) if changed or new != ins.operands else ins)
            idx.append(src)
        return res, idx

    def bind(tpl, vars_, alias, compiled):
        """틀을 GX Works2가 컴파일한 코드와 하나씩 맞춰 레이블의 실제 장치를 읽는다 → ({열쇠: 장치}, None) | (None, 어긋난 곳)"""
        body = [t for t in tpl if t[2] is None]
        code = compiled
        if len(body) != len(code):
            return None, f"명령 수가 다릅니다(소스를 펼치면 {len(body)} · .res {len(code)})"
        devmap: dict[str, str] = {}
        for n, ((ins, ops, _mk, _src), c) in enumerate(zip(body, code)):
            if ins.op != c.op or len(ops) != len(c.operands):
                return None, f"{n}번째 명령: 소스 {ins.op} · .res {c}"
            if ins.op == "NOTE":
                continue
            for o, d in zip(ops, c.operands):
                v = chase(o, alias) if isinstance(o, _Ref) else o
                if isinstance(v, _Ref):
                    if devmap.setdefault(v.key, d.text) != d.text:
                        return None, f"{n}번째 명령 {c}: 레이블 {v.key}가 {devmap[v.key]}와 {d.text} 두 장치로 나옵니다"
                elif _txt(v) != d.text:
                    return None, f"{n}번째 명령: 소스 {ins} → {_txt(v)} · .res {d.text}"
        return devmap, None

    def guess(vars_, alias, tpl):
        devmap = {}
        for ins, ops, mk, src in tpl:
            for o in ops or []:
                if isinstance(o, _Ref):
                    v = chase(o, alias)
                    if isinstance(v, _Ref) and v.key not in devmap:
                        if v.key.startswith("@global.") and v.key in gvars:
                            devmap[v.key] = gvars[v.key]
                            continue
                        kind, n, what = vars_[v.key]
                        nxt.setdefault(kind, BASE.get(kind, 0))
                        d = f"{kind}{nxt[kind]}"
                        nxt[kind] += n
                        devmap[v.key] = d
                        if v.key.startswith("@global."):
                            gvars[v.key] = d
        return devmap

    out: dict[str, list] = {}
    fbcalls: dict[str, dict] = {}
    for p in order:
        tpl, vars_, alias, calls = compile_prog(p)
        devmap = None
        uses = any(isinstance(o, _Ref) for t in tpl for o in (t[1] or []))
        compiled = res_code(files.get(p + ".res", b""), cpu) if use_res else None
        if not uses and not any(t[2] for t in tpl):
            source[p] = "plain"
            devmap = {}
        elif compiled is not None:
            bad = [str(i) for i in compiled if not i.known or any(o.label for o in i.operands)]
            if bad:
                notes.append(f"{p}: .res에 읽지 못한 명령이 있어 장치를 어림합니다 ({bad[0]})")
            else:
                devmap, why = bind(tpl, vars_, alias, compiled)
                if devmap is None:
                    notes.append(f"{p}: GX Works2가 컴파일한 코드(.res)가 소스와 맞지 않아(변환하지 않은 편집?) 레이블 장치를 어림합니다 — {why}")
                else:
                    source[p] = "res"
        if devmap is None:
            if compiled is None and use_res:
                notes.append(f"{p}: 컴파일한 코드(.res)가 없어 레이블 장치를 어림합니다({', '.join(f'{k}{v}~' for k, v in sorted(BASE.items()))})")
            source[p] = "guess"
            devmap = guess(vars_, alias, tpl)
        prog, idx = materialize(tpl, vars_, alias, devmap)
        if source[p] == "res":                           # 컴파일한 코드의 바이트를 그대로(스텝 수가 GX Works2와 같다)
            it = iter(compiled)
            prog = [i if t[2] is not None else next(it) for t, i in zip(tpl, prog)]
        out[p] = prog
        src_index[p] = idx

        def show(o):                                         # 핀에 이어진 것 → 실제 장치·상수 글
            if isinstance(o, _Ref):
                v = chase(o, alias)
                return devmap.get(v.key, "?") if isinstance(v, _Ref) else v.text
            return o.text

        for c in calls:                                      # 화면의 FB 상자: 인스턴스 → 핀 연결(같은 이름의 인스턴스는 먼저 것)
            fbcalls.setdefault(c["inst"], {"fb": c["fb"], "prog": p,
                                           "ins": [[pin, [("/" if neg else "") + show(o) for neg, o in src]] for pin, src in c["ins"]],
                                           "outs": [[pin, [show(o) for _neg, o in dst]] for pin, dst in c["outs"]]})
        st = step_numbers(by[p], cpu)
        src_steps[p] = [st[k] if k is not None else None for k in idx]
        for key, d in devmap.items():
            if key in vars_:
                names.setdefault(d, vars_[key][2])
        for k, v in alias.items():                       # 핀이 바로 이어진 장치: 이름이 없을 때만 핀 이름
            v = chase(v, alias)
            d = devmap.get(v.key) if isinstance(v, _Ref) else v.text
            if d and not _CONST.match(d) and k in vars_:
                names.setdefault(d, vars_[k][2])
    whole: list[Instruction] = []
    for p in order:
        whole.append(_plain(f"========== 프로그램 {p} =========="))
        whole += [i for i in out[p] if i.op != "END"]
    end = next((i for p in order for i in out[p] if i.op == "END"), None)
    whole.append(end or Instruction("END"))
    return {"programs": out, "all": whole, "order": order, "fbs": fbs, "names": names, "instances": instances,
            "errors": errors, "notes": notes, "source": source, "src_index": src_index, "src_steps": src_steps, "param_order": bool(param),
            "calls": fbcalls}


def _txt(v) -> str:
    return v.key if isinstance(v, _Ref) else v.text


def _pin_form(c, side):
    """핀이 장치 하나에 바로 이어진 회로인가 → (핀 이름, 이어진 피연산자) | None.
    입력: [LD 장치, OUT _p] · [LD _TRUE, MOV 장치 _p](상수는 아님) / 출력: [LD _p, OUT 장치] · [LD _TRUE, MOV _p 장치]"""
    if len(c) != 2:
        return None
    a, b = c
    pin = lambda o: o.label and o.text.startswith("_") and o.text != "_TRUE" and len(o.text) > 1   # noqa: E731
    dev = lambda o: not _CONST.match(o.text) and not (o.label and o.text.startswith("_"))           # noqa: E731
    if side == "in":
        if a.op == "LD" and len(a.operands) == 1 and dev(a.operands[0]) and b.op == "OUT" and len(b.operands) == 1 and pin(b.operands[0]):
            return b.operands[0].text[1:], a.operands[0]
        if a.op == "LD" and len(a.operands) == 1 and a.operands[0].text == "_TRUE" and b.op == "MOV" and len(b.operands) == 2 \
                and dev(b.operands[0]) and pin(b.operands[1]):
            return b.operands[1].text[1:], b.operands[0]
    else:
        if a.op == "LD" and len(a.operands) == 1 and pin(a.operands[0]) and b.op == "OUT" and len(b.operands) == 1 and dev(b.operands[0]):
            return a.operands[0].text[1:], b.operands[0]
        if a.op == "LD" and len(a.operands) == 1 and a.operands[0].text == "_TRUE" and b.op == "MOV" and len(b.operands) == 2 \
                and pin(b.operands[0]) and dev(b.operands[1]):
            return b.operands[0].text[1:], b.operands[1]
    return None
