"""Decoder for MELSEC intermediate code stored in GX Works2 *.Program.pou streams.

Every record is framed by its own length byte at both ends::

    [n] payload ... [n]          (n = total record length, payload = n-2 bytes)

A record whose first payload byte is a known device code is an operand
(device codes match the MC-protocol binary codes: 0x9C = X, 0x90 = M, 0xA8 = D ...),
the remaining payload bytes are the device number (little endian).
Any other record is an instruction; operands follow it until the next instruction.

Only opcodes that were verified against real project files are in OPCODES.
Unknown opcodes are kept as ``?xx-yy`` so nothing is silently dropped; you can
teach the decoder new ones with an ``opcodes.json`` file (see load_opcode_file).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

# device code -> (name, number base)
DEVICES: dict[int, tuple[str, int]] = {
    0x9C: ("X", 16), 0x9D: ("Y", 16), 0x90: ("M", 10), 0x91: ("SM", 10),
    0x92: ("L", 10), 0x93: ("F", 10), 0x94: ("V", 10), 0xA0: ("B", 16),
    0xA1: ("SB", 16), 0xA8: ("D", 10), 0xA9: ("SD", 10), 0xB4: ("W", 16),
    0xB5: ("SW", 16), 0xAF: ("R", 10), 0xB0: ("ZR", 10), 0xCC: ("Z", 10),
    0xC0: ("TC", 10), 0xC1: ("TS", 10), 0xC2: ("TN", 10),
    0xC3: ("CC", 10), 0xC4: ("CS", 10), 0xC5: ("CN", 10),
    0xC6: ("SC", 10), 0xC7: ("SS", 10), 0xC8: ("SN", 10),
}
CONST_K = 0xE8

# payload hex -> mnemonic.  Verified against MAIN.Program.pou of a Q03UDV project.
OPCODES: dict[str, str] = {
    "00": "LD",
    "25-02": "OUT",
    "40-03-00-11": "AND=",
    "4c-02-00": "MOV",
    "34-02": "END",
}


LAST_FORMS: dict[str, str] = {}            # 마지막 learn_from_listing이 본 형태(저장은 호출한 쪽이)

# (명령, 피연산자 수) → 코드. 같은 이름이라도 피연산자 수에 따라 코드가 다를 수 있어 쓰기(인코딩)에 쓴다.
FORMS: dict[str, str] = {"LD/1": "00", "OUT/1": "25-02", "AND=/2": "40-03-00-11", "MOV/2": "4c-02-00", "END/0": "34-02"}


def norm_code(code: str) -> str:
    """'?40-03-00-11' / '40 03 00 11' / '40030011' → '40-03-00-11'"""
    c = code.strip().lstrip("?").lower().replace(" ", "").replace("-", "")
    if len(c) % 2 or any(ch not in "0123456789abcdef" for ch in c):
        raise ValueError(f"잘못된 코드: {code}")
    return "-".join(c[i:i + 2] for i in range(0, len(c), 2))


def load_opcode_file(path: str | Path) -> dict[str, str]:
    """사용자가 가르친 명령 코드 표 {"hex": "MNEMONIC"}를 합친다(없으면 그냥 넘어감)."""
    p = Path(path)
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    forms = data.pop("__forms__", {}) if isinstance(data.get("__forms__"), dict) else {}
    learned = {norm_code(k): str(v).upper() for k, v in data.items()}
    OPCODES.update(learned)
    FORMS.update({k: norm_code(v) for k, v in forms.items()})
    return learned


def save_opcode(path: str | Path, code: str, mnemonic: str, n_operands: int | None = None) -> None:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    data[norm_code(code)] = mnemonic.strip().upper()
    if n_operands is not None:
        data.setdefault("__forms__", {})[f"{mnemonic.strip().upper()}/{n_operands}"] = norm_code(code)
        FORMS[f"{mnemonic.strip().upper()}/{n_operands}"] = norm_code(code)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    OPCODES[norm_code(code)] = mnemonic.strip().upper()


def learn_from_listing(decoded: list["Instruction"], listing: list["Instruction"]) -> tuple[dict[str, str], list[str]]:
    """같은 프로그램의 .gxw 해석 결과와 GX Works2가 내보낸 CSV를 한 줄씩 맞춰 모르는 명령 코드를 배운다.
    돌려주는 것: ({코드: 명령}, [문제 설명]). 모든 줄의 (명령, 피연산자 수) 형태도 FORMS에 기록한다."""
    learned: dict[str, str] = {}
    for d, c in zip(decoded, listing):
        if [o.text for o in d.operands] == [o.text for o in c.operands] and (not d.known or d.op == c.op):
            LAST_FORMS[f"{c.op}/{len(c.operands)}"] = d.raw.hex("-")
    problems: list[str] = []
    if len(decoded) != len(listing):
        problems.append(f"명령 수가 다릅니다 (.gxw {len(decoded)}개, CSV {len(listing)}개) — 같은 프로그램을 내보낸 CSV인지 확인하세요")
    for n, (d, c) in enumerate(zip(decoded, listing)):
        da, ca = [o.text for o in d.operands], [o.text for o in c.operands]
        if da != ca:
            problems.append(f"스텝 {n}: 장치가 다릅니다 ({d} ↔ {c})")
            if len(problems) > 5:
                break
            continue
        if not d.known:
            code = d.raw.hex("-")
            if learned.get(code, c.op) != c.op:
                problems.append(f"코드 {code}가 {learned[code]}와 {c.op} 두 가지로 나옵니다")
            learned[code] = c.op
        elif d.op != c.op:
            problems.append(f"스텝 {n}: {d.op} ↔ {c.op}")
    return learned, problems


@dataclass
class Operand:
    text: str            # e.g. "X0", "D100", "K5"
    raw: bytes = b""

    def __str__(self) -> str:
        return self.text


@dataclass
class Instruction:
    op: str
    operands: list[Operand] = field(default_factory=list)
    raw: bytes = b""
    known: bool = True

    def __str__(self) -> str:
        return " ".join([self.op] + [o.text for o in self.operands])


def _operand(payload: bytes) -> Operand | None:
    code = payload[0]
    num = int.from_bytes(payload[1:], "little") if len(payload) > 1 else 0
    if code == CONST_K:
        if len(payload) > 1 and payload[-1] & 0x80:      # signed constant
            num -= 1 << (8 * (len(payload) - 1))
        return Operand(f"K{num}", payload)
    if code in DEVICES:
        name, base = DEVICES[code]
        return Operand(f"{name}{num:X}" if base == 16 else f"{name}{num}", payload)
    return None


def _walk(data: bytes, start: int) -> list[bytes] | None:
    recs, i = [], start
    while i < len(data):
        n = data[i]
        if n == 0:
            break
        if n < 3 or i + n > len(data) or data[i + n - 1] != n:
            return None
        recs.append(data[i + 1: i + n - 1])
        i += n
    return recs


def find_code_span(data: bytes) -> tuple[int, int]:
    """코드(레코드 줄)의 시작·끝 위치. END로 끝나는 가장 긴 줄"""
    best = (0, 0, 0)
    for start in range(0x20, min(len(data), 0x400)):
        recs = _walk(data, start)
        if recs and recs[-1] == bytes.fromhex("3402") and len(recs) > best[2]:
            end = start + sum(len(r) + 2 for r in recs)
            best = (start, end, len(recs))
    if not best[2]:
        raise ValueError("END로 끝나는 코드를 찾지 못했습니다")
    return best[0], best[1]


# ---------------------------------------------------------------- 인코딩 (.gxw 쓰기용)
DEV_CODES = {name: code for code, (name, _) in DEVICES.items()}
VERIFIED_DEVICES = {"X", "M", "D"}            # 실제 파일에서 확인한 장치 코드 (나머지는 MC 프로토콜 값과 같다고 가정)


def _num_bytes(v: int, signed: bool) -> bytes:
    n = 1
    while True:
        try:
            return v.to_bytes(n, "little", signed=signed)
        except OverflowError:
            n += 1


def encode_operand(text: str) -> tuple[bytes, list[str]]:
    """피연산자 → 레코드 내용. (내용, 확인 안 된 점들). 못 하면 ValueError"""
    from .plc import parse_operand, TC_BIT
    r = parse_operand(text)
    notes = []
    if r[0] == "k":
        v = r[1]
        if not 0 <= v <= 127:
            notes.append(f"{text}: 0~127 밖의 상수 인코딩은 확인 안 됨")
        return bytes([CONST_K]) + _num_bytes(v, True), notes
    if r[0] in ("bit", "word", "tc") and (len(r) < 4 or r[3] is None):
        d = r[1]
        if r[0] == "tc":
            d = TC_BIT[d] if d != "ST" else "SS"         # 접점/코일 문맥은 GX Works2가 정한다 — 접점 코드로 둔다
            notes.append(f"{text}: 타이머·카운터 장치 코드는 확인 안 됨")
        if d not in DEV_CODES:
            raise ValueError(f"{text}: 장치 코드를 모릅니다")
        if d not in VERIFIED_DEVICES and r[0] != "tc":
            notes.append(f"{text}: {d} 장치 코드(0x{DEV_CODES[d]:02X})는 MC 프로토콜 값으로 가정")
        if r[2] > 255:
            notes.append(f"{text}: 255 넘는 장치 번호 인코딩은 확인 안 됨")
        return bytes([DEV_CODES[d]]) + _num_bytes(r[2], False), notes
    raise ValueError(f"{text}: 이 형식(자리 지정·비트 지정·인덱스·실수·문자열·포인터)은 .gxw 코드가 아직 확인 안 됨")


def encode_program(instrs: list["Instruction"]) -> tuple[bytes, list[str], list[str]]:
    """명령 목록 → 중간 코드. (코드, 못 하는 것, 확인 안 된 점)"""
    rev = {}
    for code, mn in OPCODES.items():
        rev.setdefault(mn, code)
    for key, code in FORMS.items():
        rev.setdefault(key.split("/")[0], code)
    out = bytearray()
    errors: list[str] = []
    notes: list[str] = []
    for n, ins in enumerate(instrs):
        code = FORMS.get(f"{ins.op}/{len(ins.operands)}")
        if code is None and rev.get(ins.op) is not None:
            code = rev[ins.op]
            notes.append(f"{ins.op}: 피연산자 {len(ins.operands)}개 형태의 코드는 확인 안 됨 (다른 형태의 코드를 씀)")
        if code is None and ins.op.startswith("?"):
            code = ins.op[1:]
        if code is None:
            errors.append(f"스텝 {n}: {ins.op} — 이 명령의 .gxw 코드를 아직 모릅니다")
            continue
        payload = bytes.fromhex(code.replace("-", ""))
        out += bytes([len(payload) + 2]) + payload + bytes([len(payload) + 2])
        for o in ins.operands:
            try:
                pl, nt = encode_operand(o.text)
                notes += nt
            except ValueError as e:
                errors.append(f"스텝 {n}: {e}")
                continue
            out += bytes([len(pl) + 2]) + pl + bytes([len(pl) + 2])
    if not instrs or instrs[-1].op != "END":
        payload = bytes.fromhex(FORMS["END/0"].replace("-", ""))
        out += bytes([len(payload) + 2]) + payload + bytes([len(payload) + 2])
        notes.append("마지막에 END를 붙였습니다")
    return bytes(out), errors, sorted(set(notes))


def find_code(data: bytes) -> list[bytes]:
    """Locate the record chain: the longest valid chain that ends with END."""
    best: list[bytes] = []
    fallback: list[bytes] = []
    for start in range(0x20, min(len(data), 0x400)):
        recs = _walk(data, start)
        if not recs:
            continue
        if recs[-1] == bytes.fromhex("3402") and len(recs) > len(best):
            best = recs
        elif len(recs) > len(fallback):
            fallback = recs
    if best:
        return best
    if len(fallback) >= 3:          # END가 없는 프로그램(서브 프로그램 등)
        return fallback
    raise ValueError("no MELSEC intermediate code found in stream")


def decode_records(recs: list[bytes]) -> list[Instruction]:
    out: list[Instruction] = []
    for payload in recs:
        opnd = _operand(payload) if len(payload) >= 2 else None
        if opnd is not None and out:
            out[-1].operands.append(opnd)
            continue
        key = payload.hex("-")
        mnem = OPCODES.get(key)
        out.append(Instruction(mnem or f"?{key}", [], payload, known=mnem is not None))
    return out


def decode_program(data: bytes) -> list[Instruction]:
    return decode_records(find_code(data))
