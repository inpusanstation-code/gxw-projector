# HMI · SCADA 화면 — 작업 메모 (2026-11-30)

## 만든 것
- **`hmiscada.py`** — 화면 정의 만들기 · 검사 · 저장 · 누르기
  - 태그 표가 있으면 그것으로 만든다(`find_taglist` = 래더 파일·장면 파일 곁의 `io/tag_list.csv` 또는 `tag_list.csv`, 아니면 [태그 표 고르기…]). `hmi`·`scada` 열이 Y인 행만.
    - HMI 쪽: 운전(가동·정지·리셋·제작 시작 버튼, 자동·불량 시험 스위치, 가동 램프, 탱크) · 구역 상태(zone마다 대기/동작 램프) · 재고·출고(랙 54칸 그림 둘, 칸을 누르면 HMI_OUT_CELL에 번호) · 알람 · 값
    - SCADA 쪽: 개요(가동·자동·불량 램프, 수량, 구역 스텝 — 값의 뜻은 설명 글의 "(0 대기 / 10 …)"에서 읽음) · 명령(D9000~ 지령 + 그 결과 램프·응답) · 재고 · 알람 · 구역마다
  - 태그 표가 없으면 매핑의 `opc_tags`·장치 이름으로 짐작: D9000~D9499 = 지령, 이름에 시작·정지·리셋(Factory IO 'Line panel | Start' 꼴) = 버튼, 스위치·AUTO = 스위치,
    알람·에러·고장 = 빨간 램프, STEP·스텝 = 단계 표시, Y는 늘 램프, 'Z8내부 …'·FB 안쪽(`inst.member`) 비트는 램프, 센서·출력·값은 구역 제목을 단 큰 쪽(120개씩).
  - 공정 설계(flowgen)가 있으면 `start_btn`·`stop_btn`(stop_nc면 누르는 동안 꺼지는 B접점) 버튼 + 줄마다 단계 레지스터(seq_devs)를 단계 표시(값 k = k번째 단계 이름).
  - 누르기 `press`: **pulse** = 비트를 강제로 켜서 500 ms 뒤 풀고 끔(Factory IO가 매 스캔 쓰는 입력도 붙잡힘, value 0 = B접점) · **cmd** = 워드에 1을 쓰고 수락 비트가 켜지거나 1초(수락 있으면 최대 5초) 뒤 0으로 — 팀 문서의 웹 SCADA 핸드셰이크 ·
    **toggle** = 비트 반전 / 워드 0 ↔ 1(CMD_AUTO D9063처럼 1인 동안 켜지는 것) · **set** = 숫자 쓰기(배율 곱함). 재고 리셋은 확인 창.
- **`web/hmi.js` + `web/hmi.css`** — 문서 탭 'HMI · SCADA'(탭·`#view-hmi`는 스크립트가 만듦). [HMI 조작 패널 | SCADA 감시 · 지령] + 쪽 탭, 값은 기존 `plc_state` 폴링(`paintState`를 감쌈).
  [편집]: 끌어서 옮기기 · 오른쪽 아래 귀퉁이로 크기 · 누르면 오른쪽 속성(종류·이름·장치·색·배율·단위·값의 뜻·누르기 방식·값·시간·수락 장치·확인 창·랙 열/단/반대/칸 번호 쓸 곳·폭/높이) · 복제·지우기(Del) ·
  위젯 넣기 · 쪽 넣기/이름/순서/지우기 · [자동으로 다시 만들기](예전 것 .bak) · [태그 표 고르기…] · [저장]/[되돌리기]. ⓘ = 어떻게 만들었는지. 색은 토큰(var)만 — dark.css 다시 만들 필요 없음.
- 보기 메뉴에 'HMI · SCADA 화면' 한 줄.

## 바꾼 파일
- 새로: `hmiscada.py` · `web/hmi.js` · `web/hmi.css` · `tests/test_hmiscada.py` · `NOTES_scada.md`
- 고침(작게): `app.py`(plc_reset 뒤에 HMI 메서드 묶음 하나) · `worksave.py`(pack에 hmi.json, restore에서 되살림, 머리말 한 줄) · `web/index.html`(link 1줄 · script 1줄) · `web/app.js`(보기 메뉴 1줄)

## API (app.py `Api`)
- `hmi_get()` → {def, file, made} — 없으면 만들어 저장
- `hmi_generate(taglist=None)` — 다시 만들기(지난 태그 표 기억, 예전 것 .bak)
- `hmi_pick_taglist()` — 파일 창 → 그 표로 다시 만들기
- `hmi_save(def)` — `hmiscada.clean`으로 검사(모르는 종류·잘못된 장치는 거절), edited 표시
- `hmi_press({dev, action, scale, value})` — 소프트 PLC에 쓰기

## 저장
- `data/hmi/<매핑 파일 이름>.json`(프로젝트마다, 임시 파일 → 바꿔치기) · 세이브(.gxwsave)에 `hmi.json` → 불러오면 같은 이름으로 되살림(달랐으면 예전 것 .bak-시각), restored에 'HMI · SCADA 화면'.

## 확인한 것
- `tests/test_hmiscada.py` 8개(값의 뜻 읽기 · 태그 표 → 버튼/스위치/수락/입력/단계/배율 · 팀의 실제 tag_list.csv로 CMD_RUN…D9064·X0~X10·M10~M30·랙 둘 · 위젯 겹침 없음 ·
  이름 짐작 + 설계 버튼(B접점) · clean 거절 · press 네 방식 · **press로 래더가 실제로 움직임**(D9050 → M0 자기유지, D9051 → 끔, X0 펄스) · Api get/save/press + 세이브 왕복 + 다시 만들기 .bak) 통과.
  test_worksave · test_dark · test_saveas · test_opcalias도 통과. `node --check web/hmi.js web/app.js`.
- **격리 미리보기**(임시 데이터 폴더 · 자동 연결 없음 · fio_/update_ 등은 막은 서버, 포트 8811)에 `intel_twin.gxw`(사본) + 팀 태그 표: 화면이 태그 표로 만들어짐(쪽 16개),
  PLC RUN에서 **HMI [공장 가동](X0) → M0 켜짐 · SCADA [공장 정지](D9051) → M0 꺼짐 · [공장 가동](D9050 1 → 1.5초 뒤 0) → M0 유지 · [자동 생산](D9063 토글) → M42 켜짐, zone 1 스텝 10 · zone 11 스텝 15** — 실제 intel_twin 래더가 받음.
  편집: 진짜 마우스로 위젯 끌어 옮김 · 속성 바꾸기 · 랙 넣기 · 저장 → 다시 읽어도 그대로. 콘솔 오류 없음.

## 확인 못 한 것
- 실제 앱 창(pywebview)에서 · Factory IO가 붙은 상태에서 버튼이 공장을 움직이는 것(소프트 PLC·래더까지만 봄) · 다크 모드 모습 · 넓은 화면(미리보기는 폭 800px — 좁아서 버튼 글이 두 줄)
- 앱의 OPC 서버로 다른 클라이언트(팀 웹 SCADA 브리지)가 같은 D9xxx를 쓰면 이 화면의 '1초 뒤 0'과 겹칠 수 있다(브리지는 1초마다 다시 씀).
- Twin-Cell 같은 이름 짐작 프로젝트의 화면은 생성 결과만 봄(센서·출력 쪽이 수백 개 — 쓸모는 사용자가 정리해야 함).

## 열린 질문
- 지령 펄스 시간: 팀 문서는 "1초 이상", 지휘 세션 말은 "~0.5초" — 지금 1초(속성에서 바꿀 수 있음).
- 편집에서 위젯을 겹치게 놓아도 막지 않는다(그대로 겹쳐 그려짐).
- 매핑·래더가 바뀌어도 저장된 화면은 그대로다(자동으로 다시 만들지 않음 — [자동으로 다시 만들기]를 눌러야).
- MCP(AI 도구)로 화면을 읽고 고치는 길은 아직 없다.
