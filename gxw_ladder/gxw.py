"""Reader for GX Works2 single-file projects (*.gxw).

Layout (reverse-engineered):

    outer OLE compound file
      projectdatalist.xml   -> table iID -> file name (e.g. 16 -> MAIN.Program.pou)
      _hdb                  -> inner OLE compound file, one stream per iID
         "16"               -> program body (MELSEC intermediate code)
         "30"               -> *.pji, contains CPU model (e.g. Q03UDV)
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from pathlib import Path

import olefile

from .decoder import Instruction, decode_program


@dataclass
class Program:
    name: str
    instructions: list[Instruction]
    raw: bytes = b""
    src_steps: list | None = None     # 레이블·FB를 펼친 프로그램: 명령마다 인쇄본(소스 .pou)의 스텝, 펼쳐 넣은 것은 None


@dataclass
class GxwProject:
    path: str
    name: str = ""
    cpu: str = ""
    files: dict[str, bytes] = field(default_factory=dict)
    programs: list[Program] = field(default_factory=list)
    fbs: list[str] = field(default_factory=list)          # FB(펑션 블록)인 프로그램 이름 — 레이블 있는 프로젝트
    names: dict[str, str] = field(default_factory=dict)   # 레이블에 준 장치 → "프로그램 | 인스턴스.레이블"
    notes: list[str] = field(default_factory=list)        # 레이블·FB를 풀며 생긴 문제
    fbcalls: dict[str, dict] = field(default_factory=dict)        # FB 인스턴스 → {fb, prog, ins: [[핀, [이어진 것]]], outs} — 화면의 FB 상자
    label_source: dict[str, str] = field(default_factory=dict)   # 프로그램마다 레이블 장치를 어디서: "res"(GX Works2가 컴파일한 코드) · "guess"(어림) · "plain"

    def program(self, name: str | None = None) -> Program:
        if not self.programs:
            raise ValueError("project has no decodable program")
        if name is None:
            return self.programs[0]
        for p in self.programs:
            if p.name.lower() == name.lower():
                return p
        raise KeyError(name)


def _read_utf16_name(data: bytes, offset: int) -> str | None:
    """Read a <u32 length><UTF-16LE chars> string."""
    if offset + 4 > len(data):
        return None
    n = int.from_bytes(data[offset:offset + 4], "little")
    if not 0 < n < 64:
        return None
    raw = data[offset + 4: offset + 4 + 2 * n]
    try:
        return raw.decode("utf-16le").rstrip("\x00")
    except UnicodeDecodeError:
        return None


def load_gxw(path: str | Path) -> GxwProject:
    path = str(path)
    # 파일을 쥐고 있지 않게 통째로 읽는다 — 열어 둔 채로 두면 Windows에서 그 파일을 바꿔치기(.gxw 내보내기의 .tmp → 원래 이름)하지 못한다
    outer = olefile.OleFileIO(io.BytesIO(Path(path).read_bytes()))
    proj = GxwProject(path=path)

    xml = outer.openstream("projectdatalist.xml").read().decode("utf-8", "replace")
    id_to_name = {
        m.group(1): m.group(2)
        for m in re.finditer(r"<iID>(\d+)</iID>\s*<szName>([^<]*)</szName>", xml)
    }
    if outer.exists("projectlist.xml"):
        pl = outer.openstream("projectlist.xml").read().decode("utf-8", "replace")
        m = re.search(r"<szName>([^<]*)</szName>", pl)
        if m:
            proj.name = m.group(1)

    inner = olefile.OleFileIO(io.BytesIO(outer.openstream("_hdb").read()))
    for entry in inner.listdir(streams=True, storages=False):
        sid = "/".join(entry)
        fname = id_to_name.get(sid, f"stream_{sid}")
        proj.files[fname] = inner.openstream(sid).read()

    for fname, data in proj.files.items():
        if fname.lower().endswith(".pji") and not proj.cpu:
            proj.cpu = _read_utf16_name(data, 6) or ""

    for fname, data in sorted(proj.files.items()):
        if fname.endswith(".Program.pou"):
            pname = fname[: -len(".Program.pou")]
            proj.programs.append(Program(pname, decode_program(data, proj.cpu), data))
    from . import fbflat
    if fbflat.has_labels(proj.programs):
        # 레이블·FB를 쓰는 프로젝트: 스캔 프로그램은 레이블을 장치로 바꾸고 FB를 펼친 것으로, 맨 앞에는 모두 이은 '전체'(따로 고르지 않으면 이것이 열린다).
        # FB 본문 프로그램은 레이블 이름 그대로 뒤에 둔다(보기용 — 혼자서는 돌지 않는다).
        flat = fbflat.flatten(proj.programs, proj.files, cpu=proj.cpu)
        raw = {p.name: p.raw for p in proj.programs}
        body = {p.name: p for p in proj.programs}
        proj.programs = ([Program(fbflat.ALL, flat["all"])] + [Program(n, flat["programs"][n], raw[n], flat["src_steps"][n]) for n in flat["order"]]
                         + [body[n] for n in flat["fbs"]])
        proj.fbs, proj.names, proj.notes = flat["fbs"], flat["names"], flat["errors"] + flat["notes"]
        proj.label_source = flat["source"]
        proj.fbcalls = flat.get("calls", {})
    return proj
