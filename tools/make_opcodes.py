"""CPU 계열의 명령 코드 표 만들기.

    python tools/make_opcodes.py <학습용.gxw> <같은 CSV> gxw_ladder/opcodes_<계열>.py

학습용 CSV(앱: 도구 → 학습용 CSV 만들기)를 GX Works2가 그 CPU의 새 프로젝트에서 읽어 저장한 .gxw와
CSV를 한 줄씩 맞춰 {코드: 명령}·{명령/피연산자 수: 코드} 표를 파이썬 파일로 쓴다. 줄이 하나라도 안 맞으면 멈춘다.
만든 파일은 decoder.py 아래쪽에서 FAMILY_OPCODES / FAMILY_FORMS에 넣는다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gxw_ladder import load_any  # noqa: E402
from gxw_ladder.decoder import adjust_code, family_of, signature  # noqa: E402
from gxw_ladder.ilcsv import load_il  # noqa: E402


def main():
    gxw, csv, out = sys.argv[1:4]
    L, C = load_any(gxw), load_il(csv)
    if len(L.instructions) != len(C):
        sys.exit(f"명령 수가 다릅니다: .gxw {len(L.instructions)} / CSV {len(C)}")
    codes, forms, sigs, bad = {}, {}, {}, []
    fam = family_of(L.cpu)
    for n, (d, c) in enumerate(zip(L.instructions, C)):
        if [o.text for o in d.operands] != [o.text for o in c.operands]:
            bad.append(f"{n}: 장치가 다름 {d} / {c}")
            continue
        if not c.operands and c.op[:1] in "PI" and c.op[1:].isdigit():
            continue                                     # 포인터 라벨(P1)은 명령 코드가 아니다 — decoder가 [3c]로 따로 다룬다
        code = d.raw.hex("-")
        if codes.setdefault(code, c.op) != c.op:
            bad.append(f"{n}: 코드 {code}가 {codes[code]}와 {c.op} 두 가지")
        key = f"{c.op}/{len(c.operands)}"
        if c.op == "RST" and c.operands[0].text[0] in "TC":
            key = "RST.T/1"                              # 타이머·카운터 리셋은 코드가 다르다
        sig = signature(c.op, [o.text for o in c.operands])
        if key not in forms:
            forms[key] = code
            if set(sig.split(",")) - {"d", ""}:
                sigs[key] = sig                          # 이 코드를 본 피연산자 모양(스텝 수가 여기에 달려 있다)
        elif adjust_code(forms[key], sigs.get(key), sig, fam) != code:        # 같은 명령의 다른 모양: 스텝 수 규칙으로 설명돼야 한다
            bad.append(f"{n}: {c} — {key}의 코드 {forms[key]}({sigs.get(key, '보통')})에서 규칙으로는 "
                       f"{adjust_code(forms[key], sigs.get(key), sig, fam)}인데 파일에는 {code} ({sig})")
    if bad:
        sys.exit("\n".join(bad))
    lines = [f'"""{L.cpu} 명령 코드 — 학습용 CSV(training.py)를 GX Works2({L.cpu}, 심플 프로젝트)가 읽어 저장한 .gxw와 한 줄씩 맞춘 것.',
             "", f"사용자가 만든 {Path(gxw).name} + 같은 CSV로 확인(tools/make_opcodes.py). 손으로 고치지 말고 같은 방법으로 다시 만든다.",
             "코드가 두 바이트 이상이면 둘째 바이트가 그 명령의 스텝 수다. 한 바이트 코드는 1스텝.", '"""', "",
             f'CPU = "{L.cpu}"', "", "# 코드 → 명령", "CODES = {"]
    lines += [f'    "{k}": "{v}",' for k, v in codes.items()]
    lines += ["}", "", '# 쓰기용: "명령/피연산자 수" → 코드 (RST.T = 타이머·카운터 리셋)', "FORMS = {"]
    lines += [f'    "{k}": "{v}",' for k, v in forms.items()] + ["}", "", "# 그 코드를 본 피연산자 모양 (모두 보통 장치·16비트 상수면 없음) — decoder.signature", "SIGS = {"]
    lines += [f'    "{k}": "{v}",' for k, v in sigs.items()] + ["}", ""]
    Path(out).write_text("\n".join(lines), encoding="utf-8")
    print(f"{L.cpu}: 코드 {len(codes)}개, 쓰기 형태 {len(forms)}개, 모양 {len(sigs)}개 → {out}")


if __name__ == "__main__":
    main()
