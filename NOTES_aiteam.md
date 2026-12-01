# AI 팀 모드 다시 짬 (2026-11-30)

사용자: "동시에 여러 업무를, 유저의 요구를 처리할 수 있도록 … 조작도 전부 다 되게 … 업무의 분담을 너무 칼같이 나누지 말고 한꺼번에 충돌 없이".

## 새 설계(요약)
- **일판(tasks)**: 사용자의 말 하나 = 일 하나(`Team.new_task`). 받는 사람 기본 = '누구나' → 쉬는 팀원 가운데 범위(scope) 낱말이 가장 많이 맞는 사람
  (조율 팀원은 긴/여러 줄 요청에 +0.5), 모두 바쁘면 `max_parallel`(설정 `ai_team_max`, 기본 4, 1~8)까지 도우미 `팀원 N`을 더 띄운다.
  팀원을 고르면 그 팀원 앞(쉬면 새 일, **일하는 중이면 지금 일에 덧붙임** — 다음 도구 답 끝에 붙고 그 일의 notes에 남음).
  상태: 기다림 queued · 하는 중 running · 맡긴 결과 기다림 waiting · 끝 · 실패 · 멈춤. 결과는 그 일을 시킨 쪽(사용자 / 맡긴 팀원)에게 보고(msg.task = 일 번호).
- **나눠 맡기기**: `gxw_team_task {text, to?}` = 지금 일의 아랫일. 맡긴 팀원이 끝나도 아랫일이 열려 있으면 그 일은 waiting →
  아랫일이 모두 끝나면 같은 팀원에게 다시 queued(resume, 결과들을 글에 붙여) → 마무리 보고 하나가 사용자에게. 쉬는 팀원에게 gxw_team_send = 그 팀원의 일(ask, 답이 보낸 쪽으로).
  `gxw_team_claim`(기다리는 일을 가져감 — 둘이 못 가져감) · `gxw_team_done`. 지휘를 반드시 거치지 않는다.
- **누구나 조작 + 자리 잠금(lease)**: 조작 권한 한 명 규칙 없음. `resources(name, args)` = 도구가 쓰는 자리:
  `factory`(gxw_start·reset·run·repeat·try·selfcheck·transfer_test·fio_speed·connect·open_project … · 장치 없는 강제 풀기 · watch stop_plc · app_view reload · failover 적용) ·
  `dev:Y20`(force·write_device·pulse) · `scene`(장면 고치기, fio_refresh는 factory+scene) · `camera` ·
  설계: gxw_design_apply의 ops path → `line:N` · `line:main`(steps·start·end·repeat) · `top:키`(ui는 `top:ui.키`) · `lines+`(줄 덧붙이기) · 줄 끼우기/빼기·통째 = `design`; 다른 설계 도구 = `design`.
  충돌: 같은 열쇠 · design ↔ line:/top:/lines+ · factory ↔ dev:*. 남이 잡았으면 `lock_wait`(20초) 기다린 뒤 PermissionError — **누가 · 무엇을 · 왜 · 몇 초 뒤 풀리는지 + gxw_team_send로 말하라**.
  도구를 부르는 동안만 잡는 call(최대 900초) / 일부러 잡는 hold(`gxw_team_lock`, 기본 5분·최대 20분, 그 팀원의 일이 끝나면 풀림 · `gxw_team_unlock`). 본인 잠금은 본인을 막지 않는다.
  공장 전체·장치 조작 전에는 일하는 다른 팀원에게 알림(예전과 같음).
- **덮어쓰기 막기(compare-and-set)**: 팀원마다 마지막으로 읽은 설계의 자리별 지문(`spec_hashes` — line:main · line:N · top:k)을 적는다(일을 시작할 때 · gxw_design_get 뒤 · 제 넣기 뒤 바뀐 자리).
  gxw_design_apply가 건드리는 자리가 그 뒤 **다른 쪽**이 바꾼 자리면 거절(누가 바꿨는지 + "다시 읽고 그 위에"). 실제 넣기는 짧은 뮤텍스로 하나씩(다른 줄 두 넣기는 차례대로 둘 다 성공).
  줄 통째 set 거절(whole_line: true로만) · must_keep 점검표 전후 비교(빠지면 그 팀원 답 + 사용자 + 일하는 팀원들에게 알림)는 그대로.
- 역할: `coord`(조율 — 큰 요청 나누기를 잘 함, 예전 'lead'도 이것으로 읽음) / `worker`. 범위는 힌트일 뿐(지침 `role_text`에 "벽이 아니다").
- 횟수 한도: 요청(뿌리 일) 하나에 AI를 `budget`(30)번까지 — 넘으면 그 일을 실패로 닫고 사용자에게 알림(서로 끝없이 주고받기 막기).

## 바꾼 파일
- `aiteam.py` — 통째로 다시(Team: 일판 · 스케줄러 · 도우미 · lease · CAS · 팀 도구 · TEAM_TOOLS 정의).
- `mcp_server.py` — 팀 도구 정의 블록을 `aiteam.TEAM_TOOLS`에서 가져오게(몇 줄). call/guard/after 흐름은 그대로.
- `app.py` — 설정 `ai_team_max` · team_info(max·any) · team_save(목록 또는 {members, max}) · _team_ensure(max_parallel) · team_stop(name | '#일번호' → `stop_one`). 국소.
- `web/aiteam.js` — 통째로 다시: 팀 상자에 일 목록(#teamTasks, 일마다 상태·맡은 팀원·결과, ■ = 그 일만 멈춤) · 팀원 칩(지금 일 번호) · 잡힌 자리(#teamLeases) ·
  받는 사람 기본 '누구나' · 팀 구성 창(조율/작업 · 잘 맞는 범위 · 동시 최대 수, 조작 권한 칸 없앰). 기존 기록 창 안에서(따로 창 없음)는 그대로.
- `web/app.css` — 일 목록·잡힌 자리·도우미 칩·최대 수 칸(토큰만) → `tools/make_dark.py`로 `web/dark.css` 다시 만듦.
- `tests/test_aiteam.py` — 통째로 다시(24개).
- qaagent.py · apiagent.py · items.js는 안 바꿈(이미 member·mode "team"을 받는다).

## MCP 도구
- 새로: `gxw_team_board`(일판 · 팀원 · 잡힌 자리) · `gxw_team_task` · `gxw_team_claim` · `gxw_team_done` · `gxw_team_lock` · `gxw_team_unlock`.
- 바뀜: `gxw_team_send`(쉬는 팀원 → 그 팀원의 일 · notify · to '누구나' = task) · `gxw_team_report`(지금 일을 시킨 쪽에게) · `gxw_team_status`(= board) · `gxw_team_inbox`(그대로).

## 시험(가짜 AI만)
동시 요청 둘(셋)이 두(세) 팀원에게 동시에 · 최대 수와 도우미 · 누구나 조작 + 알림 · 공장 전체 잠금이 처음부터 다시/장치 쓰기를 기다리게 하고 잡은 팀원 이름 ·
장치 단위 잠금 · 저절로 풀림 · 일 끝나면 hold 풀림 · 다른 줄 둘 동시 넣기 성공 · 같은 줄은 기다렸다 거절(잡은 팀원·줄 이름) · 묵은 설계 덮어쓰기 거절 → 다시 읽으면 됨 ·
claim 중복 막기 · 나눠 맡기기 → waiting → 결과 모아 마무리 보고 하나 · 일하는 팀원에게 사용자 말 덧붙이기 · 쉬는 팀원에게 물은 말이 일이 되고 답이 돌아옴 ·
줄 통째 set 거절 · 자리 열쇠 · must_keep · 횟수 한도 · 일/팀 멈추기 · 팀원 정리 · 지침 글 · 도구 등록 · override · inbox wait.
`pytest tests/test_aiteam.py` 24 passed · 전체(`--deselect tests/test_mcp.py` + 켜져 있는 앱 때문에 401인 test_factoryio::test_mcp_tools_survey_and_register 제외) 392 passed, 8 skipped.

## 확인 못 한 것
- **실제 AI(구독 Claude Code·API 키)로 팀을 돌린 것 없음** — 앱을 켜지 않았다. 여러 claude -p가 동시에 같은 MCP 창구를 쓰는 부하 · override 수 세기 · 범위 낱말 고르기의 실제 품질은 확인 전.
- 화면(aiteam.js)은 `node --check`만 — 미리보기·실제 앱에서 모양을 보지 않았다.
- lease는 앱 안의 팀원끼리만 막는다(밖의 AI·사용자 화면 조작은 예전처럼 `_agent_hold` 등). CAS의 줄 번호는 index 기준 — 줄 끼우기/빼기는 'design'(전체)로 잡아 막는다.
- CLAUDE.md의 'AI 팀 모드' 단락은 안 고쳤다(합칠 때 이 노트로 바꿀 것).
