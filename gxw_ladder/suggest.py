"""확인되지 않은 명령 코드의 '추정' — 사용자가 보고 고르면 그때 배운다(코드표에 몰래 넣지 않는다).

근거는 그 코드가 놓인 자리(접점 자리인지, 피연산자가 무엇인지, 같은 파일의 다른 회로)와
이미 확인된 같은 계열 코드(첫 바이트가 같은 명령 묶음)다. 확신 high = 구조상 다른 답이 거의 없음.
"""
from __future__ import annotations

from .decoder import Instruction, family_of, norm_code

# (계열, 코드) → (명령, 확신, 근거)
SUGGESTIONS: dict[tuple[str, str], tuple[str, str, str]] = {
    ("Q02/Q02H", "06"): ("OR", "high", "LD X0 · ?06 M0 · ANI X1 · OUT M0 — 시작 버튼 + 자기유지(M0) + 정지 버튼(X1)의 전형적인 모양"),
    ("Q02/Q02H", "24-04"): ("RST", "high", "RST(24)와 첫 바이트가 같고 피연산자가 타이머 하나 — OUT(20) / OUT 타이머(21-04)와 같은 짝"),
    ("Q02/Q02H", "4c-04-07"): ("FMOV", "high", "MOV(4c-02-00)와 같은 4c 묶음, K0 D1 K20 = 'D1부터 20개를 0으로' (리셋 회로)"),
    ("Q02/Q02H", "52-03-04"): ("BKRST", "medium", "리셋 회로에서 M1 K50 — 'M1부터 50개를 끄기' 모양"),
    ("Q02/Q02H", "49-04-01"): ("+", "medium", "INCP·DECP(4a)와 이웃한 49 묶음, 항상 ON(SM400)에서 D1 D2 D3 / D3 D4 D5 — 합계로 보임 (- * 일 수도)"),
}


def suggest(instrs: list[Instruction], cpu: str) -> list[dict]:
    """프로그램 안의 모르는 코드마다 추정 하나(없으면 빈칸)"""
    family = family_of(cpu)
    seen: dict[str, dict] = {}
    for n, ins in enumerate(instrs):
        if ins.known or not ins.op.startswith("?"):
            continue
        code = norm_code(ins.op)
        if code in seen:
            seen[code]["count"] += 1
            continue
        op, conf, why = SUGGESTIONS.get((family, code), ("", "none", "추정할 근거가 없습니다 — GX Works2에서 그 스텝을 보고 넣어 주세요"))
        seen[code] = {"code": code, "op": op, "confidence": conf, "reason": why, "step": n, "count": 1,
                      "example": " ".join(o.text for o in ins.operands), "n_operands": len(ins.operands)}
    order = {"high": 0, "medium": 1, "low": 2, "none": 3}
    return sorted(seen.values(), key=lambda s: (order[s["confidence"]], s["step"]))
