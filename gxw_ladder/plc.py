"""Soft PLC: executes a MELSEC instruction list scan by scan."""
from __future__ import annotations

import re
import threading
import time

from .decoder import Instruction
from .ladder import CMP, kind

BIT_DEVS = {"X", "Y", "M", "L", "F", "V", "B", "SM", "SB", "TS", "TC", "CS", "CC", "SS", "SC"}
WORD_DEVS = {"D", "W", "R", "ZR", "SD", "SW", "Z", "TN", "CN", "SN"}
HEX_DEVS = {"X", "Y", "B", "W", "SB", "SW"}
_DEV_RE = re.compile(r"^(SM|SD|SB|SW|ZR|TS|TC|TN|CS|CC|CN|SS|SC|SN|X|Y|M|L|F|V|B|D|W|R|Z|T|C|K|H)([0-9A-F]+)$")


def parse_dev(text: str) -> tuple[str, int]:
    m = _DEV_RE.match(text.upper())
    if not m:
        raise ValueError(f"bad device: {text}")
    d, n = m.group(1), m.group(2)
    if d == "H":
        return "K", int(n, 16)
    base = 16 if d in HEX_DEVS else 10
    return d, int(n, base)


def dev_name(d: str, n: int) -> str:
    return f"{d}{n:X}" if d in HEX_DEVS else f"{d}{n}"


def _s16(v: int) -> int:
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


# 시뮬레이터가 실행할 수 있는 출력 명령 (접점·스택 명령은 ladder.kind로 판단)
SUPPORTED_OUTPUTS = {"OUT", "SET", "RST", "PLS", "PLF", "MOV", "MOVP", "+", "+P", "-", "-P", "*", "*P", "/", "/P",
                     "ADD", "ADDP", "SUB", "SUBP", "MUL", "MULP", "DIV", "DIVP", "INC", "INCP", "DEC", "DECP",
                     "FMOV", "FMOVP", "BMOV", "BMOVP"}


def unsupported(instrs: list[Instruction]) -> list[tuple[int, str]]:
    """시뮬레이터가 모르는 명령 (스텝, 명령)"""
    out = []
    for i, ins in enumerate(instrs):
        if kind(ins.op) == "output" and ins.op not in SUPPORTED_OUTPUTS:
            out.append((i, ins.op))
        elif kind(ins.op) in ("load", "and", "or") and not ins.operands:
            out.append((i, ins.op + " (장치 없음)"))
    return out


class PLC:
    TIMER_BASE_MS = 100            # T: low-speed timer, 100 ms units (Q default)

    def __init__(self, instrs: list[Instruction]):
        self.instrs = instrs
        self.lock = threading.RLock()
        self.bits: dict[str, bool] = {}
        self.words: dict[str, int] = {}
        self.forced: set[str] = set()
        self.prev_edge: dict[int, bool] = {}
        self.timer_acc_ms: dict[int, float] = {}
        self.warnings: set[str] = set()
        self.scan_count = 0
        self.scan_time_ms = 0.0
        self._last = time.monotonic()
        self.contact_state: dict[int, bool] = {}
        self.power: dict[int, bool] = {}   # power flow into each output instruction
        for ins in instrs:                 # pre-create used devices so they show in monitors
            for o in ins.operands:
                try:
                    d, n = parse_dev(o.text)
                except ValueError:
                    continue
                if d == "K":
                    continue
                if d in ("T", "C"):
                    self.bits.setdefault(dev_name(d + "S", n), False)
                    self.words.setdefault(dev_name(d + "N", n), 0)
                elif d in WORD_DEVS:
                    self.words.setdefault(dev_name(d, n), 0)
                else:
                    self.bits.setdefault(dev_name(d, n), False)

    # ------------------------------------------------------------ device access
    def get_bit(self, text: str) -> bool:
        d, n = parse_dev(text)
        if d in ("T", "C", "TC", "CC"):
            d = d[0] + "S"
        if d in WORD_DEVS:
            return bool(self.words.get(dev_name(d, n), 0))
        return self.bits.get(dev_name(d, n), False)

    def set_bit(self, text: str, v: bool, force: bool = False) -> None:
        d, n = parse_dev(text)
        name = dev_name(d, n)
        if name in self.forced and not force:
            return
        self.bits[name] = bool(v)

    def get_word(self, text: str) -> int:
        d, n = parse_dev(text)
        if d == "K":
            return n
        if d in ("T", "C"):
            d += "N"
        if d in BIT_DEVS:
            return int(self.bits.get(dev_name(d, n), False))
        return self.words.get(dev_name(d, n), 0)

    def set_word(self, text: str, v: int, force: bool = False) -> None:
        d, n = parse_dev(text)
        if d in ("T", "C"):
            d += "N"
        name = dev_name(d, n)
        if name in self.forced and not force:
            return
        self.words[name] = _s16(v)

    def write(self, text: str, value) -> None:
        """External write (UI / I/O link). Bit devices accept bool, word devices int."""
        with self.lock:
            d, _ = parse_dev(text)
            if d in WORD_DEVS or d in ("T", "C"):
                self.set_word(text, int(value), force=True)
            else:
                self.set_bit(text, bool(value), force=True)

    def read(self, text: str):
        with self.lock:
            d, _ = parse_dev(text)
            return self.get_word(text) if d in WORD_DEVS else self.get_bit(text)

    # ------------------------------------------------------------ helpers
    def _edge(self, i: int, v: bool) -> tuple[bool, bool]:
        prev = self.prev_edge.get(i, False)
        self.prev_edge[i] = v
        return v and not prev, prev and not v

    def _contact(self, i: int, ins: Instruction) -> bool:
        op = ins.op
        for base in ("LD", "AND", "OR"):
            if op.startswith(base) and op[len(base):] in CMP:
                c = op[len(base):]
                a, b = (self.get_word(o.text) for o in ins.operands[:2])
                return {"=": a == b, "<>": a != b, ">": a > b, "<": a < b,
                        ">=": a >= b, "<=": a <= b}[c]
        v = self.get_bit(ins.operands[0].text)
        suffix = op[2:] if op.startswith(("LD", "OR")) else op[3:] if op.startswith("AND") else op[2:]
        if op in ("LDI", "ANI", "ORI"):
            return not v
        if suffix in ("P", "F", "PI", "FI"):
            rise, fall = self._edge(i, v)
            r = rise if suffix[0] == "P" else fall
            return (not r) if suffix.endswith("I") else r
        return v

    def _warn(self, msg: str) -> None:
        if msg not in self.warnings:
            self.warnings.add(msg)

    # ------------------------------------------------------------ scan
    def scan(self, dt_ms: float | None = None) -> None:
        t0 = time.perf_counter()
        now = time.monotonic()
        if dt_ms is None:
            dt_ms = (now - self._last) * 1000.0
        self._last = now
        with self.lock:
            self.bits["SM400"] = True
            self.bits["SM401"] = False
            self.bits["SM402"] = self.scan_count == 0
            acc = False
            stack: list[bool] = []
            mps: list[bool] = []
            in_out = True
            for i, ins in enumerate(self.instrs):
                k = kind(ins.op)
                if k == "load":
                    if in_out:
                        stack, mps = [], []
                    else:
                        stack.append(acc)
                    in_out = False
                    acc = self._contact(i, ins)
                    self.contact_state[i] = acc
                elif k == "and":
                    c = self._contact(i, ins)
                    self.contact_state[i] = c
                    acc = acc and c
                elif k == "or":
                    c = self._contact(i, ins)
                    self.contact_state[i] = c
                    acc = acc or c
                elif k == "anb":
                    acc = stack.pop() and acc
                elif k == "orb":
                    acc = stack.pop() or acc
                elif k == "mps":
                    mps.append(acc)
                elif k == "mrd":
                    acc = mps[-1]
                elif k == "mpp":
                    acc = mps.pop()
                elif k == "inline":
                    if ins.op == "INV":
                        acc = not acc
                    else:
                        rise, fall = self._edge(i, acc)
                        acc = rise if ins.op == "MEP" else fall
                    self.contact_state[i] = acc
                elif k == "end":
                    break
                else:
                    in_out = True
                    self.power[i] = acc
                    self._exec(i, ins, acc, dt_ms)
            self.scan_count += 1
        self.scan_time_ms = (time.perf_counter() - t0) * 1000.0

    def _exec(self, i: int, ins: Instruction, acc: bool, dt_ms: float) -> None:
        op, ops = ins.op, [o.text for o in ins.operands]
        pulse = op.endswith("P") and op not in ("SET", "STOP")
        base = op[:-1] if pulse and len(op) > 1 else op
        if pulse:
            rise, _ = self._edge(i, acc)
            if not rise:
                return
        try:
            if op == "OUT":
                d, n = parse_dev(ops[0])
                if d in ("T", "TC", "TS"):
                    self._timer(i, n, acc, self.get_word(ops[1]) if len(ops) > 1 else 0, dt_ms)
                elif d in ("C", "CC", "CS"):
                    self._counter(i, n, acc, self.get_word(ops[1]) if len(ops) > 1 else 0)
                else:
                    self.set_bit(ops[0], acc)
                return
            if op in ("PLS", "PLF"):
                rise, fall = self._edge(i, acc)
                self.set_bit(ops[0], rise if op == "PLS" else fall)
                return
            if not acc:
                return
            if op == "SET":
                self.set_bit(ops[0], True)
            elif op == "RST":
                d, n = parse_dev(ops[0])
                if d in ("T", "C", "TC", "CC", "TS", "CS"):
                    self.bits[dev_name(d[0] + "S", n)] = False
                    self.words[dev_name(d[0] + "N", n)] = 0
                    self.timer_acc_ms.pop(n, None)
                elif d in WORD_DEVS:
                    self.set_word(ops[0], 0)
                else:
                    self.set_bit(ops[0], False)
            elif base == "MOV":
                self.set_word(ops[1], self.get_word(ops[0]))
            elif base in ("+", "ADD", "-", "SUB", "*", "MUL", "/", "DIV"):
                if len(ops) == 2:
                    a, b, dst = self.get_word(ops[1]), self.get_word(ops[0]), ops[1]
                else:
                    a, b, dst = self.get_word(ops[0]), self.get_word(ops[1]), ops[2]
                sym = {"ADD": "+", "SUB": "-", "MUL": "*", "DIV": "/"}.get(base, base)
                if sym == "/":
                    if b == 0:
                        self._warn(f"division by zero at step {i}")
                        return
                    self.set_word(dst, int(a / b))
                else:
                    self.set_word(dst, {"+": a + b, "-": a - b, "*": a * b}[sym])
            elif base == "INC":
                self.set_word(ops[0], self.get_word(ops[0]) + 1)
            elif base == "DEC":
                self.set_word(ops[0], self.get_word(ops[0]) - 1)
            elif base == "FMOV":
                d, n = parse_dev(ops[1])
                for k in range(self.get_word(ops[2])):
                    self.set_word(dev_name(d, n + k), self.get_word(ops[0]))
            elif base == "BMOV":
                (sd, sn), (dd, dn) = parse_dev(ops[0]), parse_dev(ops[1])
                vals = [self.get_word(dev_name(sd, sn + k)) for k in range(self.get_word(ops[2]))]
                for k, v in enumerate(vals):
                    self.set_word(dev_name(dd, dn + k), v)
            else:
                self._warn(f"unsupported instruction at step {i}: {ins}")
        except (IndexError, ValueError) as e:
            self._warn(f"step {i} {ins}: {e}")

    def _timer(self, i: int, n: int, acc: bool, k: int, dt_ms: float) -> None:
        if not acc:
            self.timer_acc_ms[n] = 0.0
            self.words[f"TN{n}"] = 0
            self.bits[f"TS{n}"] = False
            return
        a = self.timer_acc_ms.get(n, 0.0) + dt_ms
        self.timer_acc_ms[n] = a
        cur = min(int(a // self.TIMER_BASE_MS), max(k, 0))
        self.words[f"TN{n}"] = cur
        self.bits[f"TS{n}"] = cur >= k

    def _counter(self, i: int, n: int, acc: bool, k: int) -> None:
        rise, _ = self._edge(i, acc)
        cur = self.words.get(f"CN{n}", 0)
        if rise and cur < k:
            cur += 1
        self.words[f"CN{n}"] = cur
        self.bits[f"CS{n}"] = cur >= k

    def snapshot(self) -> dict:
        with self.lock:
            return {"bits": dict(self.bits), "words": dict(self.words),
                    "contacts": {str(k): v for k, v in self.contact_state.items()},
                    "power": {str(k): v for k, v in self.power.items()},
                    "forced": sorted(self.forced), "scan": self.scan_count,
                    "scan_ms": round(self.scan_time_ms, 3), "warnings": sorted(self.warnings)}
