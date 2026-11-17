"""GX Works2 프로젝트(.gxw) → 래더 → 소프트 PLC → Factory IO(Modbus TCP) 연결 핵심 모듈.

화면(pywebview)과 상관없이 쓸 수 있다: python -m gxw_ladder --help
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .decoder import Instruction


@dataclass
class Loaded:
    path: str
    title: str
    cpu: str
    instructions: list[Instruction]
    programs: list[str] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)   # 해석하지 못한 명령 코드


def load_any(path: str | Path, program: str | None = None) -> Loaded:
    """.gxw(GX Works2 단일 파일 프로젝트) 또는 명령어 목록(.csv/.txt/.il)을 읽는다."""
    p = Path(path)
    if p.suffix.lower() == ".gxw":
        from .gxw import load_gxw
        proj = load_gxw(p)
        prog = proj.program(program)
        ins = prog.instructions
        return Loaded(str(p), f"{proj.name or p.stem} / {prog.name}", proj.cpu, ins,
                      [x.name for x in proj.programs], sorted({i.op for i in ins if not i.known}))
    from .ilcsv import load_il
    ins = load_il(p)
    return Loaded(str(p), p.stem, "", ins, [p.stem], [])
