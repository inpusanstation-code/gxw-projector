"""Twin-Cell 설계에서 꼭 남아 있어야 하는 고침 점검표 — 설계를 넣거나 줄을 예전 판으로 되돌린 뒤 돌린다.
줄을 통째로 예전 판으로 되돌리면 그 뒤에 넣은 고침이 같이 지워졌다(2026-11-29~30: 크레인 칸 번호 0 막기 · Table 2 고침이 빠져 팔레트가 랙 앞에 걸침).
쓰기: uv run python tools/must_keep.py [설계 파일]  → 빠진 것이 있으면 종료 코드 1."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "data" / "specs" / "Twin-Cell-ASRS_1126_babf7ed0.json"

# (설명, 줄 이름 앞부분, 그 줄 JSON 안에 있어야 하는 글)
LINE_CHECKS = [
    ("크레인 2 적재: 칸 번호 0이면 칸으로 안 감", "셀2 크레인 2 적재", '"dev": "D1261", "op": "<>"'),
    ("크레인 1 적재: 칸 번호 0이면 칸으로 안 감", "셀1 크레인 1 적재", '"dev": "D1061", "op": "<>"'),
    ("크레인 2 꺼내기: 칸 번호 0이면 안 감", "크레인 2 꺼내기", '"dev": "D1263", "op": "<>"'),
    ("크레인 1 꺼내기: 칸 번호 0이면 안 감", "크레인 1 꺼내기", '"dev": "D1063", "op": "<>"'),
    ("크레인 1 꺼내기: 도크 빌 때만(X2A 꺼짐)", "크레인 1 꺼내기", '"type": "off", "dev": "X2A"'),
    ("크레인 2 꺼내기: 도크 빌 때만(X98 꺼짐)", "크레인 2 꺼내기", '"type": "off", "dev": "X98"'),
    ("크레인 2 꺼내기: Table 2 빌 때만(XA0 꺼짐)", "크레인 2 꺼내기", '"type": "off", "dev": "XA0"'),
    ("남쪽 입고: 팔레트를 Table 2 앞 끝(XA0)까지 다 올림", "WH Table → 남쪽(Table 2", '"type": "on", "dev": "XA0"'),
    ("셀2 창고 1단계: 우회로 끝 센서 XC1로(시간 아님)", "셀2 창고(크레인 2)", '"type": "on", "dev": "XC1"'),
    ("셀2 창고 3단계: XA7 또는 XA6", "셀2 창고(크레인 2)", '"dev": "XA6"'),
    ("Lid line 2: X7A 또는 시간", "분기 · Lid line 2", '"dev": "X7A"'),
    ("셀1 조립: 베이스 본 뒤 시작(D2200 = 2)", "셀1 조립·QC", '"dev": "D2200", "op": "=", "value": 2'),
    ("셀2 조립: 베이스 본 뒤 시작(D2220 = 2)", "셀2 조립·QC", '"dev": "D2220", "op": "=", "value": 2'),
    ("IN Route 번갈아: Lid 줄 빌 때(D260 = 0)", "IN Route 번갈아", '"dev": "D260", "op": "=", "value": 0'),
    ("셀1 조립 베이스 표시 줄(44, D2200)", "셀1 조립 — 베이스가 비전을", '"dev": "D8"'),
    ("셀2 조립 베이스 표시 줄(45, D2220)", "셀2 조립 — 베이스가 비전을", '"dev": "D33"'),
    ("셀1 QC 푸셔: 낱 부품 밀기 0.35초(비전 → 푸셔 0.9 m)", "셀1 QC 푸셔", '"sec": 0.35'),
    ("셀1 짝 틀린 제품 밀어내기(D8/D9)", "셀1 QC — 조립 짝이 틀린", '"dev": "D9"'),
    ("셀2 짝 틀린 제품 밀어내기(D33/D34)", "셀2 QC — 조립 짝이 틀린", '"dev": "D34"'),
    # 고장 우회(2026-11-29~30, 사용자: "잘되던 레더 건들지 말고 고장 라인별로 다른 레더")
    ("1라인 우회 새 판: 셀2 투입이 완전히 쉴 때 시작(D2040 = 0)", "고장 대체 · 1라인 고장 → 2라인 CNC로(새 판", '"dev": "D2040", "op": "=", "value": 0'),
    ("1라인 우회 새 판: 넘어온 뚜껑 줄 X7A 또는 시간", "고장 대체 · 1라인 새 판 — 넘어온 뚜껑", '"dev": "X7A"'),
    ("남쪽 입고: Table 2가 받는 자세(X9E)일 때만 내려보냄", "WH Table → 남쪽(Table 2", '"type": "on", "dev": "X9E"'),
    ("남쪽 입고: WH Table이 다 돈 뒤 0.6초 자리 잡고 밀기", "WH Table → 남쪽(Table 2", '{"type": "time", "sec": 0.6}'),
    ("남쪽 출고: WH Table이 다 돈 뒤 0.6초 자리 잡고 밀기", "WH Table → 남쪽 출고", '{"type": "time", "sec": 0.6}'),
    ("2라인 우회: 셀1 투입이 완전히 쉴 때 시작(D2100 = 0)", "고장 대체 · 2라인 고장 → 1라인", '"dev": "D2100", "op": "=", "value": 0'),
    ("셀1 투입: 1라인 고장 모드면 원료 안 냄(M900 꺼짐)", "셀1 투입 차례", '"type": "off", "dev": "M900"'),
    ("셀2 투입: 2라인 고장 모드면 원료 안 냄(M901 꺼짐)", "셀2 투입 차례", '"type": "off", "dev": "M901"'),
    ("셀2 투입: 넘어온 뚜껑이 빌 때(D2180 = 0)", "셀2 투입 차례", '"dev": "D2180", "op": "=", "value": 0'),
    ("Lid line 2: 넘어온 뚜껑 가공 중엔 시작 안 함(D2180 = 0)", "분기 · Lid line 2", '"dev": "D2180", "op": "=", "value": 0'),
    ("셀1 조립: 제품이 바를 지나면 바(Y3E)를 내려 다음 베이스를 조립 자리에 세움", "셀1 조립·QC", "② 바를 내려"),
    ("셀2 조립: 제품이 바를 지나면 바(YB6)를 내려 다음 베이스를 조립 자리에 세움", "셀2 조립·QC", "② 바를 내려"),
    ("셀2 QC 푸셔: 두 번 밀기(벨트 없이)", "셀2 QC 푸셔", "한 번 더 밀기"),
    ("셀1 팔레트 집기 확인: 집게 감지 + 집는 자리(X2E) 빔 — 빈 팔레트 막기", "셀1 팔레트 싣기", '"type": "off", "dev": "X2E"'),
    ("셀2 팔레트 집기 확인: 집게 감지 + 집는 자리(X85) 빔", "셀2 팔레트 싣기", '"type": "off", "dev": "X85"'),
    # 창고(2026-11-30 오전)
    ("셀1 창고: 마지막 단계는 합류 컨베이어 가운데(XAE)까지 — 곡선 앞에서 세움", "셀1 창고(크레인 1)", "곡선 앞에서 세움"),
    ("셀2 창고: 마지막 단계는 합류 컨베이어 가운데(XAE)까지 — 곡선 앞에서 세움", "셀2 창고(크레인 2)", "곡선 앞에서 세움"),
    ("구역 A 8단계: X2C(옆 센서)가 못 보면 X2D까지 가도 넘김", "창고 구역 A (합류", '{"type": "on", "dev": "X2C"}, {"type": "on", "dev": "X2D"}'),
    ("구역 A 4단계: 가운데(X2C·X2D)가 비어야 다음 팔레트", "창고 구역 A (합류", '{"type": "off", "dev": "X2C"}, {"type": "off", "dev": "X2D"}'),
    ("크레인 2 적재: 들기·내려놓기 = 1초 + Moving Z(X94) 꺼짐", "셀2 크레인 2 적재", '{"type": "time", "sec": 1.0}, {"type": "off", "dev": "X94"}'),
    ("크레인 2 꺼내기: 들기·내려놓기 = 1초 + Moving Z(X94) 꺼짐", "크레인 2 꺼내기", '{"type": "time", "sec": 1.0}, {"type": "off", "dev": "X94"}'),
    ("Table 2·3 → Dock 2 시작: 크레인 2 꺼내기 팔레트가 Table 2를 떠날 때까지(D660 > 27)", "셀2 Table 2·3 → Dock 2", '"dev": "D660", "op": ">", "value": 27'),
    ("Table 2·3 → Dock 2 시작: 크레인 1 꺼내기 팔레트가 Table 2를 떠날 때까지(D680 > 24)", "셀2 Table 2·3 → Dock 2", '"dev": "D680", "op": ">", "value": 24'),
    ("크레인 1 꺼내기: 도크에 내려놓기 = 1초 + Moving Z(X26) 꺼짐","크레인 1 꺼내기", '{"type": "time", "sec": 1.0}, {"type": "off", "dev": "X26"}'),
]


def check(spec: dict) -> list:
    lines = spec.get("lines") or []
    out = []
    for what, pre, txt in LINE_CHECKS:
        l = next((x for x in lines if str(x.get("name", "")).startswith(pre)), None)
        ok = l is not None and txt in json.dumps(l, ensure_ascii=False)
        out.append((ok, what))
    out.append((any(str(x.get("name", "")).startswith("셀2 QC 푸셔") for x in lines), "셀2 QC 푸셔: 끝까지 미는 줄"))
    out.append((bool((spec.get("ui") or {}).get("keep_units")), "ui.keep_units: QA를 켤 때 앱 표준으로 덮어쓰지 않음"))
    m903 = next((m for m in spec.get("modes") or [] if m.get("dev") == "M903"), None)
    out.append((m903 is not None and '"dev": "D2020", "op": "<", "value": 3' in json.dumps(m903, ensure_ascii=False),
                "M903: 2라인 우회가 2단계에서 기다리는 동안도 위 IN Route 번갈이(D2020 < 3)"))
    m900 = next((m for m in spec.get("modes") or [] if m.get("dev") == "M900"), None)
    out.append((m900 is not None and '"D2160"' in json.dumps(m900), "M900: 1라인 우회 새 판(D2160)이 도는 동안 1라인 모드 유지"))
    l23 = next((x for x in spec.get("lines") or [] if str(x.get("name", "")).startswith("크레인 1 꺼내기")), None)
    out.append((l23 is not None and "D660" not in json.dumps(l23["steps"][1]["until"]),
                "크레인 1 꺼내기 2단계: 크레인 2 꺼내기 전체(D660)를 기다리지 않음 — 그동안 입고가 통째로 섰다"))
    out.append((not any(r.get("outs") == ["YE7"] and r.get("when") == {"type": "off", "dev": "X92"} for r in spec.get("rules") or []),
                "규칙 'X92 꺼짐 → YE7'이 없음 — 합류 컨베이어가 늘 돌아 곡선 앞에 팔레트를 밀어 붙이지 않게"))
    hs = spec.get("hold_sets") or []
    out.append(("D100" in hs and "D116" in hs, "hold_sets: 크레인 목표 D100 · D116"))
    l40=next((x for x in (spec.get("lines") or []) if str(x.get("name","")).startswith("셀2 QC 푸셔")),None)
    out.append((l40 is not None and all("YD0" not in (st.get("outs") or []) for st in l40["steps"]), "셀2 QC 푸셔: 미는 동안 QC 출구 벨트(YD0)를 돌리지 않음"))
    yd0=[r for r in (spec.get("rules") or []) if r.get("outs")==["YD0"]]
    out.append((bool(yd0) and all("D2120" in json.dumps(r) for r in yd0), "YD0 규칙: 셀2 푸셔 줄(D2120)이 쉴 때만"))
    for belt,asm in (("Y3B","D340"),("YB3","D400")):
        rs=[r for r in (spec.get("rules") or []) if r.get("outs")==[belt]]
        out.append((bool(rs) and all(asm in json.dumps(r) for r in rs), f"조립 벨트 규칙 {belt}: 조립({asm})이 쉴 때만 — 다음 베이스가 조립 중에 붙어 오지 않게"))
    return out


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else SPEC
    spec = json.loads(path.read_text(encoding="utf-8"))
    res = check(spec)
    for ok, what in res:
        print(("OK   " if ok else "빠짐 ") + what)
    return 0 if all(ok for ok, _ in res) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
