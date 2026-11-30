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
    names: dict[str, str] = field(default_factory=dict)   # 레이블에 준 장치의 이름(레이블·FB를 쓰는 .gxw) — 매핑에 이름이 없을 때 쓴다
    fbs: list[str] = field(default_factory=list)          # FB 본문인 프로그램(혼자서는 돌지 않는다)
    src_steps: list | None = None                         # 레이블·FB를 펼친 프로그램: 명령마다 인쇄본(소스)의 스텝 — 펼쳐 넣은 것은 None
    fbcalls: dict = field(default_factory=dict)            # FB 인스턴스 → 입출력 핀 연결(화면의 FB 상자)


def _looks_ascii_ladder(p: Path) -> bool:
    """[글자 래더 저장]으로 만든 그림인가 — '|----| |-----( Y20 )' 같은 줄. 명령 목록에는 없는 모양이다."""
    if p.name.lower().endswith(".ladder.txt"):
        return True
    try:
        with open(p, "rb") as f:
            text = f.read(4096).decode("utf-8", "ignore")
    except OSError:
        return False
    import re
    return bool(re.search(r"(?m)^\s*\d*\s*\|-{2,}", text))


def _looks_xml(p: Path) -> bool:
    """글의 첫 글자가 '<'인가 (UTF-8·UTF-16 BOM, 앞 공백은 건너뜀) — 명령 목록은 '<'로 시작하지 않는다."""
    try:
        with open(p, "rb") as f:
            head = f.read(256)
    except OSError:
        return False
    for bom, enc in ((b"\xef\xbb\xbf", "utf-8"), (b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be")):
        if head.startswith(bom):
            text = head[len(bom):].decode(enc, "ignore")
            break
    else:
        text = head.decode("utf-8", "ignore")
    return text.lstrip().startswith("<")


def load_any(path: str | Path, program: str | None = None) -> Loaded:
    """.gxw(GX Works2 단일 파일 프로젝트) 또는 명령어 목록(.csv/.txt/.il)을 읽는다."""
    p = Path(path)
    if p.suffix.lower() == ".gxw":
        from .gxw import load_gxw
        proj = load_gxw(p)
        prog = proj.program(program)
        ins = prog.instructions
        return Loaded(str(p), f"{proj.name or p.stem} / {prog.name}", proj.cpu, ins,
                      [x.name for x in proj.programs], sorted({i.op for i in ins if not i.known}), dict(proj.names), list(proj.fbs),
                      prog.src_steps, dict(getattr(proj, "fbcalls", {}) or {}))
    if p.suffix.lower() == ".factoryio" or _looks_xml(p):
        # 장면 파일(XML)을 명령 목록으로 읽으면 태그 줄마다 '명령'이 되어 래더가 온통 깨져 보인다
        raise ValueError("Factory IO 장면(XML) 파일이라 명령 목록으로 읽을 수 없습니다 — "
                         "프로젝트 메뉴의 [Factory IO 장면에서 래더 만들기…]로 여세요")
    if p.suffix.lower() != ".csv" and _looks_ascii_ladder(p):
        # 글자 래더는 사람이 보는 그림이라 그림 줄 하나하나가 '명령'이 되어 엉뚱한 프로그램이 된다
        raise ValueError("글자 래더(그림) 파일이라 다시 불러올 수 없습니다 — 사람이 읽거나 인쇄하는 용도입니다. "
                         "다시 열 파일은 프로젝트 메뉴의 [다른 이름으로 저장…]·[명령 목록 저장…]·[CSV로 저장]으로 만드세요")
    from .ilcsv import load_il
    ins = load_il(p)
    return Loaded(str(p), p.stem, "", ins, [p.stem], [])
