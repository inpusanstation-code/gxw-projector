"""명령어 목록(CSV 등) → .gxw 쓰기 (실험 기능).

방식: 같은 CPU의 .gxw를 '본(템플릿)'으로 삼아, 그 안의 프로그램 스트림(<이름>.Program.pou)과
컴파일 결과(<이름>.res)의 코드만 새 코드로 바꾸고 나머지(파라미터·코멘트·라벨…)는 그대로 둔 새 파일을 만든다.
원본은 절대 덮어쓰지 않는다. 쓴 뒤에는 다시 읽어 명령 목록이 똑같은지 확인한다.

확인된 것(실제 파일 두 개, Q03UDV·Q02): .pou 머리말 [코드+20 길이 ×2][?][12 — 회로 수 아님, 그대로][?][FFFFFFFF] 코드 [뒤 꼬리],
.res [코드 길이][코드][8바이트][코드 길이][코드][꼬리]. 체크섬은 없다.
확인 안 된 것: GX Works2가 이 파일을 그대로 받아들이는지(디버그·분석 정보 스트림은 옛것 그대로) —
열면 [변환(F4)]을 한 번 하는 것이 안전하다.
"""
from __future__ import annotations

import re
import struct
from datetime import datetime
from pathlib import Path

from .cfb import read_cfb, write_cfb
from .decoder import RawBook, decode_program, encode_program, family_of, find_code_span
from .ladder import build_ladder


class GxwWriteError(Exception):
    pass


def _systemtime(dt: datetime) -> bytes:
    return struct.pack("<8H", dt.year, dt.month, (dt.weekday() + 1) % 7, dt.day, dt.hour, dt.minute, dt.second,
                       dt.microsecond // 1000)


def _stream_ids(outer) -> dict[str, str]:
    xml = outer.get("projectdatalist.xml").decode("utf-8", "replace")
    return {m.group(2): m.group(1) for m in re.finditer(r"<iID>(\d+)</iID>\s*<szName>([^<]*)</szName>", xml)}


def _new_pou(old: bytes, code: bytes, rungs: int, stamp: bytes) -> bytes:
    a, b = find_code_span(old)
    old_len = b - a
    if old[a - 4: a] != b"\xff\xff\xff\xff" or struct.unpack_from("<I", old, a - 0x18)[0] != old_len + 20 \
            or struct.unpack_from("<I", old, a - 0x14)[0] != old_len + 20:
        raise GxwWriteError("본 파일의 프로그램 머리말이 처음 보는 형식입니다 (지금은 GX Works2 단순 프로젝트 래더만)")
    head = bytearray(old[:a])
    struct.pack_into("<II", head, a - 0x18, len(code) + 20, len(code) + 20)
    # a-0x0C 칸은 회로 수가 아니었다(두 파일 모두 12 — 회로 31개인 Q02 파일도 12): GX Works2 래더 칸 수 같은 설정으로 보고 본 파일 값 그대로 둔다
    if head[0x22:0x24] == old[0x22:0x24] and 2000 < struct.unpack_from("<H", head, 0x22)[0] < 2200:
        head[0x22:0x32] = stamp
    return bytes(head) + code + old[b:]


def _new_res(old: bytes, old_code: bytes, code: bytes, stamp: bytes) -> bytes:
    """.res: [머리 54바이트][코드 길이][코드][8바이트][둘째 길이][둘째 코드][꼬리].
    둘째 코드는 첫째와 같은 것이 한 번 더 들어 있거나(예전에 만든 프로젝트) 길이 0으로 비어 있다(CSV로 읽어 막 만든 프로젝트).
    이 길이를 안 고치면 GX Works2가 래더를 예전 프로그램 길이만큼만 읽어 뒤가 잘린다(사용자 화면: 2343스텝이 68스텝으로)."""
    if len(old) < 70:
        raise GxwWriteError("본 파일의 .res 형식이 처음 보는 형식입니다")
    n1 = struct.unpack_from("<I", old, 54)[0]
    p = 58 + n1
    if old[58:p] != old_code or len(old) < p + 12:
        raise GxwWriteError("본 파일의 .res 형식이 처음 보는 형식입니다")
    mid, n2 = old[p:p + 8], struct.unpack_from("<I", old, p + 8)[0]
    if n2 not in (0, n1) or (n2 and old[p + 12:p + 12 + n2] != old_code):
        raise GxwWriteError("본 파일의 .res 형식이 처음 보는 형식입니다")
    nl = struct.pack("<I", len(code))
    out = bytearray(old[:54] + nl + code + mid + (nl + code if n2 else struct.pack("<I", 0)) + old[p + 12 + n2:])
    # GX Works2는 .res의 시각을 바꾸지 않는다(base23b.gxw) — 그대로 둔다
    return bytes(out)


def _res_code(old: bytes) -> bytes | None:
    """.res의 첫 코드(GX Works2가 컴파일한 프로그램). 레이블 없는 프로그램은 .pou 코드와 같다. 형식이 다르면 None."""
    if len(old) < 70:
        return None
    n1 = struct.unpack_from("<I", old, 54)[0]
    return old[58:58 + n1] if 58 + n1 <= len(old) else None


def _fix_history(xml: bytes, changed: dict[str, bytes]) -> bytes:
    """바깥 history.xml에는 데이터마다 크기(iFileSize)와 MD5(szMD5val, base64)가 적혀 있다.

    이걸 안 고치면 GX Works2가 예전 크기만큼만 읽거나(래더가 잘림) 파일을 열지 못한다 —
    사용자가 GX Works2에서 고쳐 저장한 base23b.gxw와 비교해 확인. changed = {스트림 번호: 새 내용}."""
    import base64
    import hashlib
    import re
    text = xml.decode("utf-8")
    for pid, data in changed.items():
        hits = list(re.finditer(rf"<iProjectdataID>{pid}</iProjectdataID>.*?</D_History>", text, re.S))
        if not hits:
            raise GxwWriteError(f"history.xml에 데이터 {pid}의 기록이 없습니다 — 이 본 파일로는 저장하지 않습니다")
        m = hits[-1]
        md5 = base64.b64encode(hashlib.md5(data).digest()).decode()
        body, n1 = re.subn(r"<iFileSize>\d+</iFileSize>", f"<iFileSize>{len(data)}</iFileSize>", m[0])
        body, n2 = re.subn(r"<szMD5val>[^<]*</szMD5val>", f"<szMD5val>{md5}</szMD5val>", body)
        if n1 != 1 or n2 != 1:
            raise GxwWriteError(f"history.xml의 데이터 {pid} 기록을 고치지 못했습니다 — 이 본 파일로는 저장하지 않습니다")
        text = text[:m.start()] + body + text[m.end():]
    return text.encode("utf-8")


def template_cpu(template: str | Path) -> str:
    try:
        from .gxw import load_gxw
        return load_gxw(template).cpu
    except Exception:
        return ""


def raw_book(template: str | Path | None, cpu: str, source=None) -> RawBook:
    """본 파일의 모든 프로그램 + (같은 CPU 계열이면) 지금 연 파일에서 본 바이트.
    source = (명령 목록, 그 파일의 CPU) — 파일에서 읽은 그대로의 명령(raw가 붙어 있는 것)."""
    book = RawBook()
    if source and source[0] and family_of(source[1]) == family_of(cpu):
        book.add(source[0])
    if template:
        try:
            from .gxw import load_gxw
            for prog in load_gxw(template).programs:
                book.add(prog.instructions)
        except Exception:  # noqa: BLE001 — 본 파일을 못 읽으면 표만으로
            pass
    return book


def plan(instrs, cpu: str = "", template: str | Path | None = None, source=None) -> dict:
    """쓰기 전에 검사만: 인코딩 가능 여부와 확인 안 된 점 (cpu = 본 파일의 CPU — 계열마다 코드가 다르다)"""
    code, errors, notes = encode_program(instrs, cpu, raw_book(template, cpu, source))
    return {"ok": not errors, "errors": errors[:40], "notes": notes[:40], "bytes": len(code)}


def write_gxw(template: str | Path, out: str | Path, instrs, program: str = "MAIN", source=None) -> dict:
    template, out = Path(template), Path(out)
    if out.resolve() == template.resolve():
        raise GxwWriteError("본 파일에 덮어쓸 수 없습니다 — 다른 이름으로 저장하세요")
    cpu = template_cpu(template)
    code, errors, notes = encode_program(instrs, cpu, raw_book(template, cpu, source))
    if errors:
        raise GxwWriteError("이 명령은 아직 .gxw로 쓸 수 없습니다:\n" + "\n".join(errors[:15]))
    from .ladder import kind
    if any(kind(i.op) == "label" and i.op.startswith("I") for i in instrs):
        raise GxwWriteError("인터럽트 포인터(I0 같은 라벨)의 .gxw 형식은 아직 확인 안 됨")

    outer = read_cfb(template.read_bytes())
    inner = read_cfb(outer.get("_hdb"))
    ids = _stream_ids(outer)
    pou_name, res_name = f"{program}.Program.pou", f"{program}.res"
    if pou_name not in ids:
        raise GxwWriteError(f"본 파일에 프로그램 '{program}'이(가) 없습니다")
    pou_old = inner.get(ids[pou_name])
    a, b = find_code_span(pou_old)
    old_code = pou_old[a:b]
    if res_name not in ids:
        raise GxwWriteError(f"본 파일에 {res_name}이(가) 없습니다 — 이 본 파일로는 저장하지 않습니다")
    compiled_differs = _res_code(inner.get(ids[res_name])) not in (None, old_code)
    old_labels = any(o.label for i in decode_program(pou_old, cpu) for o in i.operands)
    unchanged = code == old_code
    if (compiled_differs or old_labels) and not unchanged:
        # 레이블·FB 프로그램: .pou는 레이블 그대로의 소스, .res는 GX Works2가 FB를 펼치고 레이블에 장치를 준 컴파일 결과다.
        # 앱은 .res를 다시 만들지 못한다(GX Works2의 자동 할당·변환 정보까지) → 바뀐 프로그램은 쓰지 않는다. 바뀌지 않았으면 두 스트림 그대로.
        why = ("FB를 부르는 레이블 프로그램이라 GX Works2가 컴파일한 코드(.res)를 다시 만들어야 합니다" if compiled_differs
               else "레이블을 쓰는 프로그램입니다")
        raise GxwWriteError(f"본 파일의 프로그램 '{program}'은(는) {why} — 앱이 고친 래더를 이 자리에 쓰지 않습니다. "
                            f"레이블 없는 프로그램이나 레이블 없는 본 파일에 쓰세요(고친 것은 GX Works2에서 직접 옮기고 [전체 변환])")
    rungs = len(build_ladder(instrs if instrs[-1].op == "END" else instrs + []))
    stamp = _systemtime(datetime.now())
    if not unchanged:
        inner.set(ids[pou_name], _new_pou(pou_old, code, rungs, stamp))
        try:
            inner.set(ids[res_name], _new_res(inner.get(ids[res_name]), old_code, code, stamp))
        except GxwWriteError as e:                     # 길이가 안 맞는 .res를 남기면 GX Works2에서 래더가 잘린다 → 쓰지 않는다
            raise GxwWriteError(f"{e} — 이 본 파일로는 저장하지 않습니다(.res를 고치지 못하면 GX Works2에서 래더가 잘립니다)") from None
    outer.set("history.xml", _fix_history(outer.get("history.xml"),
                                          {ids[n]: inner.get(ids[n]) for n in (pou_name, res_name)}))
    outer.set("_hdb", write_cfb(inner))
    data = write_cfb(outer)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_bytes(data)

    # 다시 읽어 확인 — 그 프로그램의 .pou를 그대로 읽는다(레이블 있는 프로젝트는 load_gxw가 펼친 것을 주므로)
    from .gxw import load_gxw
    back = decode_program(load_gxw(tmp).files[pou_name], cpu)
    from .decoder import note_text

    def norm(i):                                         # 설명문은 글만 본다(앞뒤 공백·CP949에 없는 글자는 쓰면서 정리된다)
        return f'NOTE "{note_text(i)}"' if i.op == "NOTE" else str(i)
    want = [norm(i) for i in instrs] + ([] if instrs[-1].op == "END" else ["END"])
    got = [norm(i) for i in back]
    if got != want:
        tmp.unlink()
        diff = next((k for k, (x, y) in enumerate(zip(got, want)) if x != y), min(len(got), len(want)))
        a = want[diff] if diff < len(want) else "(없음)"
        b = got[diff] if diff < len(got) else "(없음)"
        raise GxwWriteError(f"다시 읽은 결과가 다릅니다 — {diff}번째 명령: 쓰려던 것 [{a}] / 읽힌 것 [{b}]"
                            f"{'' if len(got) == len(want) else f' (명령 수 {len(want)} → {len(got)})'}. 저장하지 않았습니다")
    tmp.replace(out)
    from .ladder import step_numbers
    return {"path": str(out), "steps": step_numbers(back, cpu)[-1], "count": len(back), "notes": notes}   # steps = GX Works2 제목의 스텝 수
