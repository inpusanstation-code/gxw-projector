"""Instruction-list text/CSV import & export.

Accepts:
  * GX Works2 "Write to CSV file" output (tab or comma separated, UTF-16 or UTF-8):
        "Step No."  "Line Statement"  "Instruction"  "I/O(Device)" ...
    operands of multi-operand instructions continue on following rows with an
    empty Instruction column.
  * plain text, one instruction per line:  ``LD X0`` / ``MOV K1 D100``  (``;`` comments)
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from .decoder import Instruction, Operand


def _decode(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "cp932", "cp949", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


_TOKEN = re.compile(r'"[^"]*"|;.*|//.*|[^\s,]+')


def _dev(s: str) -> str:
    """장치·상수는 대문자로, "문자열" 상수는 그대로"""
    s = s.strip()
    return s if s.startswith('"') else s.upper()


def parse_il_text(text: str) -> list[Instruction]:
    lines = text.splitlines()
    header_idx = next((i for i, l in enumerate(lines) if "Instruction" in l and "Device" in l), None)
    if header_idx is None:
        out = []
        for line in lines:
            parts = _TOKEN.findall(line)
            parts = parts[: next((k for k, s in enumerate(parts) if s.startswith((";", "//"))), len(parts))]
            if not parts:
                continue
            if parts[0].isdigit():          # optional step number
                parts = parts[1:]
            if parts:
                op = parts[0].upper()
                out.append(Instruction(op, [Operand(_dev(p)) for p in parts[1:]], known=not op.startswith("?")))
        return out

    body = "\n".join(lines[header_idx:])
    delim = "\t" if "\t" in lines[header_idx] else ","
    rows = list(csv.reader(io.StringIO(body), delimiter=delim))
    head = [h.strip() for h in rows[0]]
    ci = next(i for i, h in enumerate(head) if h.startswith("Instruction"))
    di = next(i for i, h in enumerate(head) if "Device" in h)
    out: list[Instruction] = []
    for row in rows[1:]:
        if len(row) <= max(ci, di):
            continue
        ins, dev = row[ci].strip(), row[di].strip()
        if ins:
            out.append(Instruction(ins.upper(), [Operand(_dev(dev))] if dev else [], known=not ins.startswith("?")))
        elif dev and out:
            out[-1].operands.append(Operand(_dev(dev)))
    return out


def load_il(path: str | Path) -> list[Instruction]:
    return parse_il_text(_decode(Path(path).read_bytes()))


def to_il_text(instrs: list[Instruction]) -> str:
    return "\n".join(f"{i:4d}  {ins}" for i, ins in enumerate(instrs)) + "\n"


def to_gxw2_csv(instrs: list[Instruction], program: str = "MAIN") -> str:
    """CSV in the layout GX Works2 'Read from CSV file' expects (tab separated)."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t", quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    w.writerow([program])
    w.writerow(["Step No.", "Line Statement", "Instruction", "I/O(Device)", "Blank", "PI Statement", "Note"])
    for n, ins in enumerate(instrs):
        ops = ins.operands or [None]
        w.writerow([str(n), "", ins.op, ops[0].text if ops[0] else "", "", "", ""])
        for o in ops[1:]:
            w.writerow(["", "", "", o.text, "", "", ""])
    return buf.getvalue()
