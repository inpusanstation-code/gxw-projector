"""Q03UDV 명령 코드 — 학습용 파일에 없던 것. 실제 프로젝트(POWER ON 팀의 intel_twin.gxw, 2026-11-30)의 바이트와 그 팀의 래더 문서를 맞춘 것.

- RND D80      = 5a-02-0b        : 그 자리의 설명문이 "난수 생성", plc/work/common_auto_production_ladder.md의 [RND D80]
- WXORP K48 D1000 = 4f-04-04-02  : plc/work/fix_list_2026-11-28.md의 [WXORP K48 D1000] · [WXORP K80 D2000](같은 자리 · 같은 피연산자).
  피연산자 3개짜리는 WAND 01 · WOR 03 · WXOR 05, 펄스형 WANDP 4f-04-01-02 · WORP 4f-04-03-02 — 2개짜리 WXOR(P)가 04인 것과 맞는다.
학습용 파일로 다시 확인하면 그 표로 옮긴다(이 파일은 make_opcodes가 만든 것이 아니다).
"""

CPU = "Q03UDV"

CODES = {
    "5a-02-0b": "RND",
    "4f-04-04-02": "WXORP",
}

FORMS = {
    "RND/1": "5a-02-0b",
    "WXORP/2": "4f-04-04-02",
}

SIGS: dict = {}
