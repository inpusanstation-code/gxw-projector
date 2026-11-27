# 인수인계 — 2026-11-27 저녁 (고장 대체 공정 · 이미 나온 원료 치우기) — 여기부터 읽을 것

## 지금 상태 (장면 `문서\Factory IO\My Scenes\Twin-Cell-ASRS_1126.factoryio` · 설계 `data/specs/Twin-Cell-ASRS_1126_5af6e472.json`)
- **오늘 고친 코드는 하나도 올리지 않았다**(마지막 커밋 145bb399 뒤 전부). 사용자가 "올려"라고 하면 GitHub REST API로(메모리 push-without-git), 올린 뒤 data/update.json의 sha를 새 커밋으로.
- 고장 대체 공정(1라인 = 위 셀 XA·X5 / 2라인 = 아래 셀 X68·X63, 시연 스위치 XBC·XBE, 경고등 Y11A·Y11B, 초록등 Y11C·Y11D, 표시 D129)은 CLAUDE.md의 '고장 대체 공정' 절들 참고. 차례 줄 D2000(1라인 고장) · D2020(2라인 고장).
- **정리(purge)**: Remover 여섯 — 1라인 **Y11E**(IN Feed 끝) · **Y11F**(Base machining feed 끝) · **Y37**(Lid machining feed 끝) / 2라인 **Y39**(IN Feed 2 끝) · **YAF**(Base machining feed 2 끝) · **YB1**(Lid machining feed 2 끝).
  (Factory IO의 Modbus 서버는 2진 출력 칸이 256개까지라 뒤의 넷은 안 쓰는 태그 'Assembly | ArmRotate 3' · 'Assembly | GripperRotate 3' · 'Assembly 2 | …' 넷의 칸을 떼어 재사용 — `gxw_scene_wire {unwire, names}` · `factoryio.unwire_tags` · `SLOT_MAX` 새로 만듦.)
  설계의 정리 줄 둘: '고장 대체 · N라인 고장 — 처음에 이미 나온 원료 치우기'(단계 레지스터 D2060 · D2080: Remover 셋 14초 → 고장이 풀릴 때까지), 두 차례 줄의 start_when에 `D2060 = 2` / `D2080 = 2`.
  신호로 확인: 스위치를 켜면 Remover 셋이 14초 켜지고 그 뒤 차례 줄이 시작 · 풀면 평소대로.
- **방금 잡은 버그**: 연결 컨베이어 'Belt Conveyor (4m) 0'의 정방향 Y10C가 cont_outs에 되살아나 2라인 고장 때 역방향(Y116)과 같이 켜져 벨트가 섰다(사용자: "belt converyer4m가 멈춰서 아이템이 제대로 정리가 안되는거 같은데").
  고침: `scenegen.enforce`가 ui.step_only의 출력을 cont_outs에서 **늘** 뺀다 · `matflow.keep_running_ops`가 step_only를 건너뜀 · 설계의 ui.step_only = [Y10C, Y110, Y116, Y111, Y117, Y118, Y119, Y11E, Y11F, Y37, Y39, YAF, YB1], cont_outs에서 Y10C 빠진 것 확인.

## 확인이 끝나지 않은 것 (이어서 할 일, 차례대로)
0. **재시험 결과(Y10C를 뺀 뒤): 2라인 고장(XBE)은 아직 안 된다** — D2020이 4단계(넘기기)에서 60초 한도까지 서고 X3에 안 닿는다(두 번). 그 전 시험에서 원료는 X5E → X61 → XB6(연결 컨베이어 끝)까지는 갔다 →
   연결 컨베이어(역방향 Y116) ~ 위 IN Route(Y23 + 멈춤 날 Y119) ~ 위 Lid branch 사이에서 잃는다(위 Lid branch 왼쪽 바닥에 파란 원료가 떨어져 있었다). 오후 3시쯤에는 같은 길이 3바퀴 됐다 — 그 뒤 달라진 것:
   사용자의 15:46 Factory IO 저장(무엇을 바꿨는지 모름 — 물어볼 것) · 앱 AI가 끼운 1단계 · Remover Y11E(19.375, 16.75 — 위 IN Route 바로 앞, 꺼져 있어야 함: 켜져 있지 않은지 읽어 볼 것).
   먼저 gxw_burst로 4단계 동안 위 IN Route를 찍어 어디서 떨어지는지 볼 것. 1라인 고장(XBC)은 정리 뒤 차례 줄이 X6C · X5F까지 도는 것을 봤다(Y10C 고치기 전 기준).
   **1라인 고장(XBC)도 마지막 시험에서는 D2000이 1단계('아래 Lid 줄이 빌 때까지')에서 96초 서 있었다** — 바로 앞 XBE 시험이 남긴 원료로 아래 Lid 줄이 안 비어서인지(다시 gxw_start 뒤 XBC만 시험해 가릴 것) 확인 전.
1. 위 0번을 고친 뒤 다시 확인할 것: gxw_start → XBE를 강제로 켜 140초 — D2020이 4단계(위 Lid 줄로 넘기기)를 지나 X3(위 Lid branch 센서) · X1이 켜지는지 / XBC를 켜 D2000 · X6C · X5F / 풀고 평소 운전. scratchpad의 fx.py가 그 시험(없으면 gxw_transfer_test {on:[XBE], watch:[…]}).
2. 2라인 차례 줄(D2020)의 **1단계 '고장 직후 2라인 투입 길에 남은 원료를 Feed merge 2로 보관함에 치우기'(YC0·YC4·YC2·Y9D·Y9E 4초)는 내가 넣은 것이 아니다**(앱 AI가 넣은 것으로 보임) — Remover 정리와 겹친다. 빼도 되는지 사용자에게 묻거나, 뺄 때는 그 줄의 단계 번호를 보는 규칙·가드가 밀리는지 볼 것.
3. 위 Lid branch 왼쪽 바닥에 파란 원료 3개가 떨어져 있었다(사진, 벨트가 서 있던 시험 때) — Y10C 고친 뒤에도 떨어지는지 gxw_burst로 위 IN Route(20.1, 16.75) ~ Lid branch를 볼 것. 떨어지면 멈춤 날 Y119 + Y23 꺾기(4단계) 타이밍.
4. 화면으로 Remover가 실제로 원료를 지우는지(14초로 4 m 벨트를 다 훑는지) · 가공기·조립 안에 이미 들어간 것은 안 치운다(제 라인에서 끝남).
5. 다 되면 CLAUDE.md의 '고장 시연 — 이미 나온 원료 치우기' 절에 결과를 적고, `gxw_agent_hold {minutes: 0}`으로 앱 AI 보류를 풀 것(앱을 다시 켜도 풀린다).

## 일하는 법 (꼭)
- 이 공장에는 손이 셋(사용자 · 앱 AI · 밖의 AI). 밖에서 설계·장면을 고치기 전에 `gxw_agent_hold {minutes: 40}`, 끝나면 0.
- Factory IO를 다시 열기(gxw_fio_refresh) 전마다 사용자에게 저장 안 한 편집이 있는지 묻고, 장면 파일 저장 시각으로 확인. 사용자가 놓은 설비는 빼지 말 것.
- 앱만 다시 켜기: python/pythonw app.py 프로세스만 끄고(`taskkill /T` 금지 — Factory IO가 같이 꺼진다) `wscript start.vbs` → 8770 포트 대기.
- 양방향 벨트의 정방향 출력은 cont_outs에 두지 말 것(ui.step_only). gxw_design_apply 답의 app_added를 볼 것.
- 넣기 전 설계 백업: scratchpad `spec-before-purge.json`(없어졌으면 data/specs의 .bak · data/saves/history).

---

# 이어서 할 일 — Twin-Cell-ASRS 연속 운전 (2026-11-23 저녁 기준)

다음 AI 세션이 이 파일부터 읽고 이어 간다. 자세한 사실·근거는 `CLAUDE.md`의 '창고 적재 · 연속 투입' ①~⑫, 앱 AI 지침은 `qaagent.py`의 `PLAYBOOK`.

## 목표 (사용자가 정한 것)
- Factory IO 장면 `문서\Factory IO\My Scenes\Twin-Cell-ASRS.factoryio`를 **연속 투입으로 끊임없이** 돌린다 — 컨베이어·롤러는 계속 돌고, 부품이 쌓이거나 떨어지지 않고, 병목이 생기지 않게 Emitter 간격을 맞춘다.
- 흐름(사용자 확정): 원료 Emitter → **파랑 원료 = 위 Base CNC(베이스), 초록 원료 = 아래 Lid CNC(뚜껑)** → 조립에서 합침 → QC → 팔레트에 싣기 → **셀 1 → 크레인 1, 셀 2 → 크레인 2**(기본 분류, 진짜 기준은 나중에 사용자가 정함).
- 래더는 **모듈화** — 설비(스테이션)마다 제 도착 센서로 시작하고 제 설비만 만진다. 서로 다른 부분은 따로.
- **어느 공장이든·어느 AI 모델이든** "공장 돌려 봐" 하면 연속 투입 + 병목에 맞춘 Emitter 간격을 기본으로 한다(PLAYBOOK 5-2).

## 지금 구성 (설계 = `data/specs/Twin-Cell-ASRS_74353476.json`, 앱이 래더로 만든다)
| 모듈(병렬 줄) | 하는 일 | 시작 |
|---|---|---|
| 본 흐름 / 시작 3 · IN Raw 2 | 셀 1·2 인입 → Base CNC 가공 → 조립에 넘김(단계 8 = 넘기는 중) | X0 / X5E |
| 셀N 초록 분류(→ Lid CNC) | 비전 D28·D38 = 4(초록)이면 0.12초 곧게 → **구동(+)과 Right 같이** 1.5초 | start_when |
| 분기 · Lid line 1·2 | Lid CNC 가공 → 뚜껑을 조립 뚜껑 자리(X15·X73)까지만 | XE / X6C 쪽 |
| 셀N 조립·QC | 베이스 → 클램프 → 뚜껑 올 때까지 → 집게가 뚜껑 놓기 → 풀고 QC 분류기 지나면 끝 | start_when = 1구간 단계 8 |
| 셀N 팔레트 싣기 | 제품이 집는 자리(X2E·X85)에 오면 시작, 빈 팔레트 내보냄 → 싣기 → 실은 팔레트를 다음 컨베이어로(센서 다 지나게 + 0.6초) | X2E / X85 |
| 셀N 창고(크레인 N) | 합류 순서 문 → Inbound table → 창고 길 → 테이블들 → 도크 → 크레인 적재(칸 = 완료 횟수) | X2F / X91 |
| Purchase · Feed merge | Purchase는 한 번에 하나(idle_outs), Feed merge는 재작업을 당겨 올림 | |

- 설계 열쇠: `feed_cont = true`(래더가 M998 연속 투입을 늘 SET) · `cont_outs`(연속 투입 때 늘 도는 컨베이어·롤러) · 줄마다 `idle_outs`·`start_when`.
- Emitter 간격(장면 초, Time Scale 2.46): 원료 4개(E1·E3·E6·E7) **333** · 빈 팔레트(E2·E9) **60** · Purchase(E5) 8.
- 실측 한 바퀴(실제 초): Base CNC 17 · 조립 13~24 · 팔레트 11 · 크레인 1 48 · 크레인 2 75 → 두 셀이 창고 길을 번갈아 쓰므로 병목 ≈ 셀마다 123초.
- 결과: 15분에 10팔레트 적재(크레인 1 4 · 크레인 2 6)까지 확인한 판이 있다.

## 남은 일 (먼저 할 것부터)
1. **[막힘] 셀 2 창고 구간이 8단계에서 섬** — 마지막 15분 시험에서 'Inbound merge → WH Inbound detected'(X21 기다림)로 714초. 셀 1 창고는 합류 문에서 그것을 기다리며 같이 섰다(두 셀 1팔레트씩).
   - 바로 앞에 고친 것: 셀 1 팔레트 구간의 '팔레트를 다음 컨베이어에 완전히 올리기'를 Y48만으로(앞 판은 Y48+Y4A로 밀다 빈 팔레트가 바닥에 떨어졌다). 셀 2 쪽은 안 건드렸다 — 이번 멈춤과의 관계는 모름.
   - 할 것: gxw_flow_state로 단계 확인 → gxw_screenshot(near X21·camera 455)로 팔레트가 어디 있는지 → Inbound merge(YE7·YE0)·WH Inbound curve(Y61)·WH Inbound 1(Y4B)가 그 단계에 켜지는지(gxw_read_devices). 팔레트가 테이블·합류 구간에서 비뚤어졌을 가능성(앞서 두 번 그랬다).
2. **15분 넘게 서는 곳 없이 도는지 확인** — `scratchpad`의 `stage.py`처럼 모듈마다 바퀴 수·지금 단계·머문 시간을 모아 본다. 팔레트 앞 줄(통과 컨베이어 위 제품)이 계속 늘면 원료 간격을 늘린다.
3. **크레인이 실제로 랙 칸에 넣는지 화면으로 확인** — 지금은 창고 구간이 끝까지 도는 것(신호)만 봤다. 포크 Left = 도크 쪽, Right = 랙 쪽은 신호로만 확인.
4. **가끔 초록 원료가 가공 없이 QC까지 와 리젝트됨** — 줄은 안 서지만 원인 모름(Lid CNC 입구에서 두 개가 같이 들어가는지 의심).
5. 처리량을 더 올리려면: 창고 길을 두 셀이 번갈아 쓰는 것이 병목 → 셀 2를 B pallet bypass에서 바로 셀 2 창고로 보내는 길이 있는지(장면 배치) 검토.

## 일하는 법 (이번에 사용자에게 혼난 것 — 꼭 지킬 것)
- **한 번에 한 가지만 고치고 신호로 확인한 뒤 다음으로.** 여러 개를 한꺼번에 바꾸면 공유 컨베이어 때문에 다른 줄이 깨진다.
- 실패 원인이 뻔하면 계속 지켜보지 말고 바로 멈추고 고친다. 사진은 신호로 답이 안 날 때만(연속 촬영 gxw_burst가 가장 잘 보인다).
- 장면 설비를 옮길 때는 옮긴 뒤 gxw_layout으로 **그 설비가 맞는지** 확인(장치로 고르던 도구가 비전 대신 분류기를 옮긴 적이 있다 — 고쳤다).
- 사용자가 말한 대로만: "초록을 아래로"를 "다 아래로"로 바꾸지 말 것.
- 앱 QA 자동 고치기와 같이 돌리지 않는다 — MCP 조작 도구를 쓰면 앱이 10분 동안 쉰다(`_agent_hold`).

## 도구·환경
- 앱 조작 창구: `http://127.0.0.1:8770/mcp`(토큰 `data/mcp.json`, 설정 `mcp_level` control). 이번 세션은 `scratchpad`의 `m.py`(도구 부르기)·`restart.ps1`(앱 다시 켜기 + 연결)로 붙었다.
- 주로 쓴 도구: gxw_flow_state · gxw_design_get/apply · gxw_split_line · gxw_takt · gxw_start · gxw_watch · gxw_try · gxw_burst · gxw_screenshot · gxw_layout · gxw_scene_move/add/remove · gxw_scene_settings · gxw_fio_refresh.
- 장면 파일을 고치면 gxw_fio_refresh(저장 안 하고 닫았다 다시 연다 — **사용자가 Factory IO에서 손보는 중이면 저장했는지 먼저 물을 것**).
- 이 PC에는 git이 없다 → "올려"는 GitHub REST API로(토큰 keystore `github_token`). **올린 직후 앱을 다시 켜면 앱이 그 판으로 업데이트하며 그 뒤 고친 파일을 덮어쓴다** — 올린 다음 고칠 것이면 `data/update.json`의 sha를 새 커밋으로 맞추거나 다시 올릴 것.
