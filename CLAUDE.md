# GXW Projector

공통 지침은 상위 폴더의 `..\CLAUDE.md`(새 앱 인수인계서)에 있다. 이 파일에는 이 앱에만 해당하는 것을 적는다.

**이어서 할 일은 `HANDOFF.md`**(Twin-Cell-ASRS 연속 운전 — 지금 구성 · 막힌 곳 · 남은 일 · 일하는 법).

## 작업 세이브 파일 `.gxwsave` (2026-11-26) — `worksave.py` + `web/worksave.js`
사용자: "다른 factoryio파일 로드하거나, 다른 ai붙였다가 다시 이전 작업그대로 돌아오려니까 방법이 없다", "이 앱 자체적인 세이브 파일을 만들어서 한꺼번에 … 불러오고 저장하고",
"유저가 일일이 factoryio켜고, modus opc 다시 연결하고 레더파일 다시 로드하고, 그걸 일일이 매번 다하라고?", "상단 메뉴에 중복되는 옵션들이랑 쓸데없는거 다 정리해".
- 세이브 = zip: save.json(이름 · 원래 경로·제목 · 장면 · 연결 설정 `CONN_KEYS` · AI 연결 `AI_KEYS`(키는 안 넣음) · agent_hist · 화면 상태 ui) + source/ + program.il.txt + mapping.json + spec.json + mflow.json + stackers.json + scene/*.factoryio.
- 자동 저장: `data/saves/<파일 이름>.gxwsave` — 화면이 1분마다 `work_autosave(ui)` · 다른 파일을 열기 직전(`open_project`의 `_work_auto`) · 끌 때. 바뀐 것이 있을 때만 쓰고, 한 시간에 한 번 예전 판을 `data/saves/history/`(12개).
  `open_project`는 그 파일의 세이브에서 연결 설정을 되살린다(`_work_conn` — 설정은 앱에 하나라 다른 작업에서 바꾸면 달라져 있었다).
- 불러오기 `Api.work_load(path, scene_mode)` → `worksave.restore`: 직전 작업을 `data/saves/이전/`에 남기고 → 래더 파일(없으면 되살림) · 편집본 · 매핑 · 설계 · 흐름도 · 칸 표(예전 것은 `bak/`) · 연결/AI 설정을 되돌리고 `open_project`.
  **장면 파일이 세이브 때와 다르면 묻는다**(`need_scene` → "restore"(지금 것은 `.bak-gxwsave-…`) | "keep"). 화면 `workLoad`가 이어서 `fioRefresh(장면)`(Factory IO 다시 열기 → 연결 → ▶) → `workAfterRefresh`(PLC RUN).
- 목록 `work_list`: 세이브 폴더 + 설정 `saves`(다른 곳에 저장한 것) + **세이브가 생기기 전의 작업**(`_legacy` — 최근 파일 · data/projects; 불러오기 = 그 파일 열기 + fioRefresh).
  화면: 시작 화면 맨 위 '하던 작업 불러오기'(`[data-wklist]`) · Ctrl+O/프로젝트 메뉴/파일 이름 칩 = 같은 목록의 창 `#workDlg`(`openFile`을 바꿔 끼움 — 래더 파일을 직접 여는 것은 창 안의 [래더 파일 열기]) · Ctrl+S = `workSave`(통째로).
- **설계가 없는 장면에서 AI가 아예 시작하지 않았다**(사용자가 장면을 `Twin-Cell-ASRS_1126.factoryio`로 따로 저장해 이었더니 "이 장면에 저장해 둔 공정 설계가 없습니다" — 설계·흐름도는 장면 경로·이름별로 저장된다):
  `Api._design_bootstrap`(`_design`이 설계를 못 찾으면, 장면마다 한 세션에 한 번) = 다른 장면의 설계 가운데 X·Y 장치가 이 장면에 60% 넘게 있는 것을 가져오고(흐름도도, 없을 때만) 안 맞는 곳은 `_design_repair` 몫, 없으면 `flowauto.suggest`.
- 배속: `_speed_watch`(fio_ctl_state가 부른다) — 실행 중인데 Time Scale이 1배로 읽히면 앱이 B 키로 적용(실행 한 번에 3번까지 · 15초 간격 · 사용자가 [배속 켜기/끄기]로 끈 것은 안 건드림). 예전엔 [자동으로 연결하기]·새로 고침 뒤에만 맞췄다.
- 메뉴 막대: 프로젝트(불러오기 · 작업 저장 · 다른 곳에 저장 · 사본 · 새로 만들기 · 내보내기 넷 · 설정) · 편집(변환 F4 포함) · 보기 · 온라인(강제 풀기 · Factory IO 다시 열어 연결 포함) · 도구 · AI · 도움말. 변환·디버그 메뉴와 중복 항목은 없앴다. **메뉴에 같은 기능을 두 군데 넣지 말 것.**
- **세이브를 불러와도 AI 연결은 되돌리지 않는다**(사용자: "다른AI를 붙여도 … 다 작성된 레더나 설정은 그대로 구현되어야") — 작업과 AI는 따로. save.json의 `ai`는 기록용.
  AI 연결·모델을 바꾸면 `renderTop`이 패널 머리(#tutorAi)·#scAi·#lsAi까지 그 자리에서 바꾸고 알림("다음 요청부터 이 모델로").
- **개별 파일로 내보내기**(사용자: "로드는 gxwsave로 하더라도 … .factoryio gxw csv modbus opc 설정 저장 파일등 개별로 export"): `Api.work_export_info` · `work_export(kinds, folder)`(`EXPORT_KINDS`:
  scene · gxw(본 파일 = 연 .gxw 또는 기본 본 파일, 한글 이름이면 project.gxw) · csv · il · ladder · py · conn(`<이름>_연결설정.json` — Modbus 역할·주소 · OPC UA 끝점 · 매핑 · 이름) · io(`_IO.csv`, 엑셀용 BOM) · design · flow · save)
  → 고른 폴더 안에 `<이름>_export_월일-시분` 폴더를 새로 만들어(덮어쓰지 않음), 하나가 실패해도 나머지는 쓴다. 화면 `workExportOpen`(#exportDlg — 체크 · [폴더 고르고 내보내기] · 결과 · [폴더 열기]),
  프로젝트 메뉴의 내보내기 넷은 이것 하나로 합쳤다(.gxw 본 파일을 직접 고르는 예전 창은 그 안의 단추). **실제 앱 창에서 눌러 본 것은 아직**(그때 앱 AI가 일하는 중이라 다시 켜지 않았다 — 시험으로만).
- tests/test_worksave.py(저장 → 다른 작업 → 불러오기로 모두 복구 · 바뀐 장면은 묻기 · 설계 없는 장면이 비슷한 장면의 설계를 가져옴). 시험 중에는 자동 저장을 안 한다(`PYTEST_CURRENT_TEST`).
- **확인한 것**: 실제 앱을 다시 켜자 세이브 둘이 자동으로 생기고, Twin-Cell-ASRS로 돌아가 QA가 돌며 배속이 적용됨(2.74배). **확인 전**: 불러오기 창·시작 화면 목록의 모습(화면을 찍어 보지 않음) · 세이브 파일로 불러와 Factory IO가 다시 열리는 전 과정 · 다른 PC로 옮긴 세이브 · `_1126` 장면에 가져온 설계가 실제로 도는지(장치가 일부 다르다 — YA0 등).

## 뼈대 = 단계 막대 (2026-11-22, 사용자: "지금 앱이 너무 복잡해. 과정을 직관적으로 … 갈아 엎어서 다시 구성해봐")
- 사용자가 정한 흐름: **CSV → gxw 변환 → Factory IO 구현 → AI와 QA** / **GXW(CSV 변환 가능) → Factory IO 구현 → QA** / **.factoryio 읽기 → 흐름·래더 자동 구성 → QA → gxw 완성**
  + Modbus·OPC 자동 연결·자동 할당 + 완성 뒤 학생용 구현 방법 설명 세션.
- `web/flow.js` — 화면 위 `#flowBar`: ① 가져오기 → ② 래더 → ③ 공장 연결 → ④ AI와 QA → ⑤ 완성·설명 (`FLOW.step`, 화면은 `FLOW_VIEW`; 지난 단계는 눌러서 돌아감).
  단계마다 화면 하나 + 안내 한 줄 `#flowHint`(②·④는 래더 화면 위) + 파란 [다음](`[data-flnext]` → `flowNext`). 하던 단계·끝낸 단계는 프로젝트마다 localStorage `gx_flow_<경로>`.
  시작한 길 `flowRoute()` = gxw(.gxw) · scene(매핑에 scene이 있고 data/projects의 파일) · csv(그 밖) — ②의 안내와 단추(.gxw로 저장 / CSV로 저장 / 공정 설계 다시 보기)만 다르다.
  app.js의 `show`·`loadedProject`·`qaStart`·`qaEnd`를 flow.js가 감싼다(화면이 바뀌면 단계 막대가 따라감, QA는 어디서 켜도 ④). 단계를 안 바꾸고 화면만 바꿀 때는 `flowShow`.
- ① 시작 화면 = 길 셋 `.start-cards [data-start]`(csv·gxw·scene → `open_dialog(kind)`가 그 종류를 먼저 보임) + "하던 작업 이어서"(최근 파일).
- ③ `#view-link` — **[자동으로 연결하기] 하나** = `Api.link_auto(mode modbus|opc|both)`: 자동 세팅의 규칙 안(조사 → I/O 할당) 적용 → Modbus 연결 / OPC UA 서버 → PLC RUN → Factory IO ▶,
  된 것·안 된 것을 `steps[{what, ok, note}]`로(안 돼도 끝까지), 고른 방식을 `open_autoconnect`에 저장. 안 된 것이 있으면 [Factory IO 다시 열어 연결](`fioRefresh`)·[직접 설정].
- ⑤ `#view-done` — 저장 단추 + **구현 방법 설명**(`lesson.py`): 절 `SECTIONS`(하는 일 · I/O 표(AI 없이 매핑에서) · 연결 원리 · 래더를 짠 순서 · 설비 원리 · 해 보기·문제),
  AI 절은 `tutor.context` + `prompts.LESSON_TASKS`·`lesson_system`으로 하나씩(한 절이 실패해도 계속, [↻ 다시]로 그 절만), `data/lessons/`에 저장, [문서로 저장] = HTML 한 장(`to_html`).
  API `lesson_info`·`lesson_start(only)`·`lesson_poll`·`lesson_stop`·`lesson_export`. tests/test_lesson.py(가짜 AI). 실제 AI(구독 Claude)로는 첫 절 하나만 만들어 봤다.
- **화면은 하나**(2026-11-26, 사용자: "전문가 모드 구분하는 거 의미 없으니까 없애고 하나로 통일"): 예전의 전문가/단순 모드(`expert`·`body.simple`·`FL_MOVE`·`#flExpert`)를 없앴다 —
  단계 막대 + 메뉴 막대·도구 모음·문서 탭이 늘 보이고, 내비게이션·워치는 닫힌 것이 기본(아래). 아래에 적힌 GX Works2 모양 화면이 곧 그 화면이다(사용자: "전문가 모드 위주로 통일").
- **흐름 사이드바 폭 조절 · 재료 판 정리**(2026-11-26, 사용자: "사이드바 크기 조절할 수 있게 만들고, uiux 좀 더 가독성 있고 직관적으로"): `web/sideresize.js` — `.mv-flowside`(QA의 #mvFlowBar · 래더 만들기 창의 #scMfPanel)
  **바깥 형제**로 손잡이 `.fs-grip`(사이드바는 자주 innerHTML로 다시 그려 안에 두면 끄는 중에 사라짐; 떠 있는 판은 `.abs`로 그 가장자리에), 폭 = 바깥 칸의 비율 `gx_flow_side_w`, 두 번 누르면 처음대로. 미리보기에서 진짜 마우스로 끌어 확인.
  재료 판(matflow.js)은 묶음 `.mf-sec` 셋: **내보내기 설정**(재료 바꾸기·위치·장면에 넣기 + 간격/개수/무작위 표 `.mf-grid`) · **이 재료의 길**(길 고치기 + 세로 이음선의 단계 목록) · **래더와 비교**(`details[data-mfcmp]` 접힘 — 머리에 '⚠ 다른 곳 N', 줄마다 흐름도/래더 두 줄, [분류만 다시 맞추기]·[이 흐름대로 래더 맞추기]). Emitter 머리의 재료 글 중복은 뺌.
- **흐름도를 지금 래더에 맞추기**(2026-11-26, 사용자: "흐름도랑 다르게 돌아가는데 지금 공장 제대로 돌아가니까 흐름도를 지금 돌아가는 거에 맞춰"): matflow.js `matFitToLadder` —
  래더는 그대로, Emitter·재료마다 손으로 그린 길을 지우고 길 위 분류기를 `sort_info`의 조건(simple: Part ID·비전 값 = · ≠ · 비교)으로 곧게/갈래(래더가 안 쓰는 분류기 = 곧게, 번갈아 D70x·단계 조건 = 앱 기본),
  흐름도에서만 바꾼 Emitter 재료는 장면 것으로. 그 뒤엔 **래더가 기준**(localStorage `gx_mf_ladfirst_<장면>` — 흐름도를 저장해도 keep_running·분류 자동 넣기를 안 함, 비교만; 분류를 직접 고르거나 [이 흐름대로 래더 맞추기]를 누르면 풀림).
  단추: '래더와 비교' 묶음의 [흐름도를 지금 래더에 맞추기]. 밖에서 한 번 부탁 = data/mflow 설정 파일에 `"fit_ladder": true`(화면이 읽으면 맞추고, 저장하면 지워짐).
  **Twin-Cell에 함**: 자동 흐름은 초록 재작업 원료를 Feed merge에서 IN Hold(Remover)로 곧게 보냈다 — 실제 래더는 Feed merge가 IN Feed로 당기고 IN Route 비전(D28·D38 = 4)이 초록을 Lid CNC로 →
  Rework stock·Rework stock 2의 Green Raw Material에 그 길(@path: Feed merge → IN Feed → IN Route → Lid CNC → Lid index rollers → Assembly → QC → 팔레트 → …)을 넣었다(이전 설정 백업은 %TEMP%\mflow-before-green.json).
  파랑·금속은 IN Route 곧게(Base CNC). 이 PC에는 그 전까지 data/mflow가 없었다(흐름도는 전부 자동이었다).
- **그 뒤로는 흐름도가 기준 — 고치면 앱이 공정을 맞춘다**(2026-11-26, 사용자: "지금은 공정 돌아가는게 맞으니까 흐름도를 공정에 맞춰야 하지만, 앞으로는 흐름도에 맞춰서 공정과정을 앱이 알아서 맞춰주도록"):
  위의 '래더가 기준'(ladfirst — 저장해도 비교만)은 **없앴다**. matflow.js `matSave`가 예전 설정과 견줘(`matEditKind` — item_routes·routes·custom·ops·joins·links·ships·items; locked·hidden은 아님)
  sort(분류기 곧게/갈래만) | ai(길 @path·가공·결합·재료·출하)면 `matSyncQueue` → 1.5초(sort)·8초(ai, 이어서 고치면 다시 셈, 그리는 중이면 미룸) 뒤 `matSyncRun`:
  늘 돌 벨트(`mat_keep_running`) → `matApplySorts(auto)` → `matCompare` → 다 맞으면 끝, 길이 바뀌었거나 앱이 못 넣은 분류기가 있으면 `matApply`(AI — 하는 중이면 대기에). 판 위에 "흐름도를 고쳤습니다 — 곧 맞춥니다 [지금 맞추기][맞추지 않기]",
  '래더와 비교' 묶음의 체크 [흐름도를 고치면 공정을 자동으로 맞추기](`gx_mf_autosync`, 기본 켬 — 끄면 [공정을 이 흐름에 맞추기] 단추만). `matFitToLadder`의 저장은 quiet(맞추기를 부르지 않음).
  **기준(`gx_mf_sortbase_<장면>` — 분류기 key → 갈래로 가는 비전 값)**: 래더에 맞췄을 때·처음 읽었을 때·앱이 넣었을 때 적는다. 자동 맞추기는 **기준과 달라진 분류기만** 건드린다
  (예전 코드는 저장할 때마다 길 위 분류기 전부를 색 조건으로 sort_set — Feed merge(X4C 켜짐)·Lid index rollers(단계)처럼 색이 아닌 조건으로 잘 돌던 것을 덮어쓸 뻔했다),
  지금 래더가 색이 아닌 조건으로 움직이는 분류기는 앱이 덮어쓰지 않고 AI 글에 넣는다. 비교도 기준과 같으면 '같음'(그래서 맞춘 직후 '다른 곳 6'이 안 나온다). `matApplySorts`는 고른 Emitter 하나가 아니라 **모든 Emitter의 재료**를 합친다
  (하나만 보면 다른 Emitter의 갈래 재료가 조건에서 빠졌다). scratchpad의 node 시험(실제 Twin-Cell 흐름 + 가짜 Api)으로 확인: 분류만 → sort_set(IN Route, [1,4]) · 길 바꿈 → AI · 자동 끔 → 대기만 · 간격 잠금 저장 → 아무것도 안 함.
  **실제 앱에서 고쳐 공정이 따라 바뀌는 것은 확인 전**(그때 앱 AI가 공장을 돌리는 중이었다).
- **장면 파일이 바뀌면 배치도를 스스로 다시 읽는다**(2026-11-26, 사용자: "유저가 직접 공장 구조 바꿨는데 배치도에 적용이 안됨" — 배치도는 창을 열 때 한 번만 읽었다):
  `Api.scene_stamp`(이어진 장면의 저장 시각, `project_layout`의 `stamp`) → app.js의 3초 점검이 달라지면 `fvMapLoad` + 재료 흐름 다시(`mvFlowLoad(true)`) + 알림. 설비 옮기는 중·흐름 그리는 중이면 미룸.
  **Factory IO에서 저장(Ctrl+S)해야** 파일이 바뀐다(열린 장면은 밖에서 못 읽는다). 앱을 다시 켜 바뀐 장면으로 배치도가 뜨는 것만 확인 — 켜 둔 채 Factory IO에서 저장해 저절로 바뀌는 것은 확인 전.
- **"Emitter N대가 꺼져 있어" 헛알림**(같은 날, 사용자: "이건 의미 있는 메세지임?", "고치게 해도 별 차이가 없던데"): 설계가 안 쓰는 Emitter(Metal stock 둘)와 idle_outs의 Emitter(Purchase stock — 줄이 쉴 때만 켬)를 고장으로 셌다 →
  `qa_state`: idle_outs도 start_outs처럼(그 줄이 0단계인데 꺼졌을 때만 bad) · 안 쓰는 것은 `unused`만(bad 아님), 화면은 unused를 빼고 센다. 단추의 AI 글도 "모두 always_on에"(하나씩 내보내기·팔레트 규칙을 깬다)에서 "문제 있는 것만"으로.
  **적용 띠**(2026-11-26, 사용자: "흐름 바꿨으면 적용할수 있게 하는 버튼이 있어야 할거 아니냐" — 고친 직후 잠깐 뜨는 작은 글과 접힌 '래더와 다른 곳' 안에만 있었다):
  matflow.js `matApplyBarHTML` = QA 흐름 판 맨 위(스크롤 밖) `.mf-applybar` — 흐름도를 고쳤거나(`s.sync`) 래더와 다르면(`s.compare`·`s.sortAsk`) 큰 **[✔ 이 흐름을 공정에 적용]** `[data-mfapplynow]`
  (= `matSyncRun`: 앱이 분류 조건 먼저 → 그래도 다르면 AI) · 고친 직후엔 [적용 안 함]. 미리보기에서 가짜 상태로 모양만 확인 — **실제 앱에서 눌러 공정이 바뀌는 것은 확인 전.**
  **집게 동그라미 메뉴에 결합 상대**(같은 날, 사용자: "결합부에서 어떤 재료랑 결합하는지도 정하거나, 보여주도록"): `matNodeMenu` — 결합/싣기 아래에 '결합 상대: … (자동 — 길에서 만나는 것 | 직접 정함)' +
  `matJoinOpts`의 재료 8개까지 바로 고르기(→ cfg.joins[집게 key], 더 있으면 `matJoinPop`) · [자동으로]. 미리보기에서 가짜 데이터로 메뉴 글만 확인.
- **AI가 고치는 중의 공장을 고장으로 오해하지 않게**(2026-11-26, 사용자: "앱이 레더 수정중에 공장이 맛이 가는걸 유저가 오해하지 않도록"): items.js `qaAgentWork()` = AI가 도는 동안의 한 마디
  (살펴보는 중 · **래더를 고치는 중 — 고치는 도중의 모습**(`AGENT.dirty`: 고쳐 넣었고 아직 gxw_start 전) · 처음부터 다시 돌리는 중 · 고친 것을 확인하는 중) →
  ① QA 머리의 상태가 빨간 "일부가 멈춰 있습니다" 대신 파란 그 글 + "(지금 서 있는 줄 N개는 고치는 과정)" ② 상황판 위 `.qa2-working` 설명 + 멈춤 카드는 흐리게(`#tutorPane.agent-busy`)
  ③ Factory IO 화면 창의 영상 위 띠 `#fvAgentNote`. 실제 앱에서 AI가 도는 중에 뜨는 것을 확인. 배치도의 Emitter가 겹치면 누를 때마다 다음 것(`matflow.js`), Emitter를 고르면 첫 재료가 바로 골라져 갈래 줄(점선)이 흐려진다,
  [보기 설정]의 [센서 숨기기](`gx_map_sens`, `.sens-off`).
- **흐름도의 끊김 둘 · 적재/출하 표시**(2026-11-26): ① 곡선 롤러 컨베이어 → 턴테이블이 2.4 m라 `flowauto._walk`(reach 2.2)가 못 이었다(셀 2 팔레트 길이 B pallet bypass 끝에서 끊김) → CurvedRoller는 2.7.
  ② 손으로 그린 길(@path)이 중간에서 끝나면 `matManualRoute`가 마지막 설비가 있는 자동 줄(`matChain`)을 따라 Remover·창고까지 잇는다(끝에 낀 센서는 뗌).
  ③ 고른 재료의 길 위에 **표시**(사용자: "어디서 적재가 되는지 여부랑 출하 되는 위치도 표기, 변경되게"): `.mf-badge` — 창고 '📥 적재'/'적재 안 함' · 길의 끝 '📤 출하'/'길이 여기서 끝',
  누르면 `matBadgeMenu`(ctxMenu): 여기에 적재 / 지나감(cfg.ops) · 다른 창고로(`matVia`) · 출하 위치 바꾸기(D.places → `matViaEnd`) · 가는 길의 창고에 적재. 바꾸면 흐름도 저장 → 자동 맞추기(위).
  **표시·메뉴는 화면에서 확인 전**(사용자가 Factory IO를 편집 중이라 QA를 켜지 않았다).
  **셀 2의 길에 '적재'가 안 떴다**(2026-11-26, 사용자: IN Raw 2의 길이 창고를 지나 출하로만 그려진 화면 — "이건 적재가 안된다는거임?"): matflow.py가 창고마다 닿는 재료 줄을 4개까지만 남겨(`touch[:4]`)
  셀 2의 팔레트 줄(m498)이 잘렸다 → 12개까지. 장면으로 계산해 확인(m498·m414에 'Warehouse에 적재'). **Warehouse 2(크레인 2)는 어느 재료 줄에서도 3 m 안에 없어 흐름도에 적재로 안 잡힌다**(길을 그려 이어야 함) — 그대로.
  **같은 버그는 한꺼번에**(같은 날, 다른 길에서 또 같은 것 — 사용자: "버그를 하나하나 다 집어줘야하나?", "똑같은 버그면 일괄 수정되게"): 모든 Emitter·재료의 길을 화면과 같은 코드로 계산하는 점검 =
  `uv run python tools/flow_dump.py <앱 폴더> <out.json> <장면>` → `node tools/flow_routes.js <앱 폴더> <out.json>`(길마다 일(stops)을 찍고 '창고 없이 출하'를 센다). 찾은 것: **그린 길(@path)은 창고를 크레인 몸체 3.2 m로만 봤다**
  (자동 길은 도크 2.5 m) → `matManualRoute`도 도크로 · 길 곁을 스치기만 하는 다른 셀의 집게가 이미 실린 재료를 또 싣던 것(Rework stock 2: Pallet gantry 2 → Pallet gantry)도 뺌. Twin-Cell 7개 길 모두 적재가 잡힘(계산).
  **흐름도의 길 규칙을 고치면 이 점검을 돌릴 것.**
  **둘째 Emitter가 제 재료를 못 찾았다**(사용자: Rework stock에서 "metal raw material은 왜 선택 못하나" — 재료 단추도 안 떴다): 같은 컨베이어에서 같은 재료를 내는 Emitter들은 파이썬이 재료 줄 하나로 묶는다(`m.emitters`).
  화면은 `m.emitter === 그 Emitter`로만 찾아(12곳) 둘째 Emitter(IN Raw와 같은 Metal을 내게 된 Rework stock)는 재료가 없는 것으로 → 모두 `matEmHas(m, i)`로. [재료 추가] 목록은 원래 '이미 내는 재료'를 뺀다.
  **겹친 Emitter는 벌려 그린다**(같은 날, 사용자: "다른 emitter눌러도 옮겨가거나 선택 해제가 안되잖아 또"): 한자리의 Emitter 둘(IN Raw · Rework stock)은 '누를 때마다 다음 것'으로 돌기만 해 **선택 해제가 안 됐고**,
  둘이 같은 재료·같은 길이면 눌러도 그대로로 보였다 → matPaint가 1.8 안의 Emitter들을 옆으로 2.7씩 벌려(제자리까지 점선 `.lead`, 이름표는 위·아래 번갈아) 하나씩 따로 눌리게,
  누른 그 Emitter로 · 고른 것을 다시 누르면 해제. **미리보기에서 실제 Twin-Cell 데이터 + 진짜 마우스로 확인**(Rework stock → IN Raw → Rework stock 2 → 다시 눌러 해제).
  미리보기 요령: 실제 데이터 = `tools/flow_dump.py`의 JSON을 web/에 잠깐 두고 fetch → `FVMAP.set` + `matState(FVMAP).data`(가짜 Api의 mat_flow·mat_flow_stamp도 같은 것을 돌려줘야 1.5초 점검이 지우지 않는다) ·
  클릭 좌표는 viewport를 정해 두고 '찍은 그림 좌표 = css ÷ (viewport 폭 ÷ 그림 폭)' — 한 번 눌러 pointerdown의 clientX로 배율을 재고 쓸 것.
  **재료마다 적재할 창고 고르기**(같은 날, 사용자: "warehouse (stacker) 가 2개인데 흐름도에서 어떤 warehouse에 적재 할지 선택, 변경하게"): `cfg.item_routes[Emitter][재료]["@store"]` = 창고(크레인) key | "none" | 없음(자동 = 길이 지나가는 창고).
  `matRoute` = `matStoreApply(matRoute0(…))` — 고른 창고로 적재 일을 바꿔 끼운다(길에서 떨어진 Warehouse 2도: 배치도에 '📥 적재' + 길의 가장 가까운 점에서 점선 `.mf-store.far`), 창고 곁을 안 지나는 길에도 고르는 줄(ghost).
  고르는 곳: '이 재료의 길'의 적재 줄 `select[data-mfstore]`(창고마다 · 적재하지 않음) · 배치도의 적재 표시 메뉴(`matBadgeMenu` → `matStoreSet`, [자동으로]). 예전 적재|그냥 지나감 단추(창고 전체의 cfg.ops)는 이 줄에서 뺐다.
  바꾸면 `matEditKind` = "ai"(적용 띠 → AI가 그 창고의 도크로 가는 턴테이블·크레인 줄을 맞춤 — `matFlowText`에 '사용자가 이 창고에 넣기로 정함'). 점검 `node tools/flow_storepick.js <앱 폴더> <dump.json>`(Emitter마다 창고별 길).
  **그런데 실제 앱에서는 저장이 안 됐다**(사용자: "warehouse2를 선택하고 공정에 적용 눌러도 변화가 없다"): 파이썬 `matflow.save_cfg`가 item_routes의 "@" 열쇠를 "@path"만 알아 `"@store"`를 `"main"`으로 바꿔 썼다
  → "@…" 열쇠는 글 그대로 저장(tests/test_matflow.py). **미리보기의 가짜 Api는 파이썬 저장을 거치지 않는다 — 설정에 새 열쇠를 넣으면 save_cfg·load_cfg 왕복을 시험할 것.** 고친 뒤 앱을 다시 켰다.
  **곧은 점선만으로는 안 된다 → 도크까지 실제 설비를 따라**(사용자: "warehouse2로 적재하려면 추가 컨베이어, 센서 턴테이블을 거쳐가야하는데 저렇게 그냥 선만 이어놓으면 알아서 되나?"):
  파이썬 `matflow.carrier_graph`(부품이 타는 설비끼리 맞닿음 — 축 선분 사이 거리 ≤ 반지름 합 + 0.6 m; 턴테이블·곡선 1.35 · 점 설비 0.9 · 다른 층 제외 → 결과의 `adj`) + 창고 place마다 `dock`(crane_geom).
  화면 `matStorePath` = 길의 설비들에서 그 도크까지 너비 우선(길의 뒤쪽에서 갈라지는 것 먼저) → 적재 일의 `spur`·`via`(이름 차례) · `nopath`(이어진 설비 없음).
  배치도: 그 길을 점선 굵은 선 + 화살표 + 점(`.mf-spur`)으로, 도크 → 크레인 실선 / 길이 없으면 곧은 점선 + '이어진 길 없음'. 판: 적재 줄 아래 '가는 길: A → B → C'(`.mf-stvia` — `.mf-via`는 이미 다른 데서 쓴다).
  AI 글(`matFlowText`): 그 설비 차례 + '받기 → 턴테이블은 가운데에서 멈춘 뒤 돌리기 → 도크 → 크레인, gxw_units로 센서·출력을 보고, 같은 턴테이블을 쓰는 줄과 겹치지 않게'. 길이 없으면 '억지로 짜지 말고 무엇을 놓을지 보고'.
  Twin-Cell 계산: Warehouse = WH Table → WH Dock · **Warehouse 2 = WH Table 2 → WH Shipping bend → WH Table 3 → WH Dock 2** · Purchase stock은 두 창고 모두 길 없음. **흐름도는 길을 보여 주고 AI에게 넘길 뿐 — 그 설비들의 단계(래더)는 적용했을 때 AI가 짠다(확인 전).**
  **고른 창고는 앱이 설계의 창고 분류 지점에 바로 넣는다 — `whstore.py`**(사용자: "중간에 rfid로 warehouse 적재위치를 다르게 하는 부분도 있는데 그것도 앱이 자동으로 처리하게"):
  실제로 어느 크레인으로 갈지는 흐름도가 아니라 설계의 분류 지점(ui.sorts '창고 분류' → D700, 보낼 곳 = 크레인 1 · 크레인 2 · Remover 출고)이 정한다. `whstore.info(spec, cranes)` = 그 지점을 읽음
  (보낼 곳 ↔ 창고: stackers[].target이 그 크레인의 장치 → stackers[].name이 보낼 곳 이름에 든 것 · `codes` = 규칙이 값 센서 하나(0~9 — 비전)만 보면 그 장치 · `by_color` = 색마다 지금 가는 창고 · `uniform`).
  `whstore.plan(spec, info, wants[{color, want}])`: 고른 것이 모두 한 곳 → **규칙 없이 기본 = 그곳**(모든 팔레트) · 값 센서로 나누는 설계면 **색마다**(파랑 1~3 · 초록 4~6 · 금속 7~9 범위 규칙 — 고르지 않은 색은 예전 기준 그대로)
  · 재료를 알 수 없는 기준(RFID 짝/홀 …)인데 재료마다 다르게 고름 · 그쪽으로 보내는 줄이 없음 → `ai`(why · ask) · "none" = 출고 쪽 보낼 곳. 앱이 손대기 전 규칙은 `ui.wh_auto`에 두고, 고른 것을 다 지우면 그것으로 되돌린다. 모양만 다르고 같은 나눔이면 래더를 다시 안 만든다.
  API `mat_store_sync(path)`(→ `_design_commit` — 래더 다시 · 되돌리기; 앱 AI가 도는 중이면 안 건드림) · `mat_flow` 결과의 `wh`(`_mat_wh`). 화면: `matStoreSet` → 저장(quiet) → `matStoreSync`(바로 넣었으면 알림 + 기록 '앱: …', 못 넣으면 적용 띠에 이유 → AI에게 `s.storeAsk`).
  `matEditKind`는 @store를 세지 않는다(AI를 부르지 않게). **고르지 않은 재료는 래더가 정하는 대로 그린다**(`matStoreApply` — by_color/uniform → 그 창고 '래더대로', 재료와 상관없는 기준이면 '래더가 나누는 기준: …'), 고르는 칸 첫 줄 = [래더의 분류 기준대로].
  **지금 Twin-Cell 설계의 창고 분류는 RFID가 아니라 값 센서 D5**(≥ 7 → 크레인 2 · 1~6 → 크레인 1 — 금속만 크레인 2)다. 실제 저장 설계로 마른 실행(색마다 · 모두 한 곳 · 적재 안 함 · 지우면 처음과 같음) + tests/test_whstore.py.
  **확인 전**: 실제 앱에서 고르기 → 래더가 다시 만들어져 공장이 그 크레인으로 보내는 것(파이썬 Api 경로는 시험이 닿지 않는다) · D5가 분류 지점에서 그 재료의 값을 제때 읽는지.
  미리보기에서 실제 데이터로 고르기 → 저장 → 표시가 Warehouse 2로 옮겨가고 적용 띠가 뜨는 것 확인. **적용해 AI가 실제로 크레인 2로 보내게 래더를 맞추는 것은 확인 전**(흐름도는 그림·AI에게 줄 글일 뿐 — 래더는 적용해야 바뀐다).
- **화면 머리의 [⧉ 배치도 크게]** `#fvMapFloatBtn`(사용자: "화면 전체보기 창에서 배치도 전체보기(floating box) 버튼도"): 배치도를 꺼 두고 화면만 보고 있어도 떠 있는 큰 배치도(mapfloat.js)로, 닫으면 꺼 두었던 상태로(`MAPF.wasHidden`).
- **다른 이름으로 저장**(2026-11-26, 사용자가 프로젝트 메뉴를 보내며 "다른 이름으로 저장 만들어"): 프로젝트 메뉴 [저장 (편집본)] Ctrl+S · [다른 이름으로 저장…] Ctrl+Shift+S →
  `Api.save_as` = 저장 창(기본 data/projects, `<이름>_사본.txt`) → 지금 래더(편집본 포함)를 명령 목록 .txt로 + 매핑 파일(I/O·이름·이어진 장면 → 공정 설계·QA도 이어짐)을 새 이름으로 복사 → 그 파일로 다시 연다(원래 파일은 그대로, 같은 파일을 고르면 편집본 저장).
  화면 `saveAs`(app.js — 고친 래더가 있으면 먼저 변환). tests/test_saveas.py. **실제 앱에서 저장 창을 띄워 본 것은 아직**(그때 앱 AI가 일하는 중이라 다시 켜지 않음).
- **Factory IO가 초록(CONNECT)인데 앱은 '연결 실패'**(2026-11-26): `fio_connect`가 첫 접속에 실패하면(Factory IO가 다시 열리는 중 등) 링크를 버려 영영 다시 붙지 않았다 →
  실패해도 링크를 남겨 스캔이 2초마다 다시 붙는다(`retrying`). QA 머리의 '연결 실패'는 지금 붙어 있으면 숨기고, Factory IO 화면 창의 '서버가 응답하지 않습니다'는 10초마다 다시 조사한다.
- **장면 파일은 래더로 열지 않는다**: `load_any`가 .factoryio·'<'로 시작하는 글을 거절하고, `open_project`는 .factoryio면 `{scene}`을 돌려 화면이 래더 만들기 창을 연다
  (사용자가 다른 PC에서 장면만 열었더니 XML 줄이 명령으로 보였다 — "레더 명령어 다 깨져 보인다").
- 미리보기: `.claude/launch.json`의 gxw-preview(포트 8791 — 8765는 이 PC의 다른 프로그램이 쓴다). **미리보기의 [자동으로 연결하기]는 이 PC의 진짜 Factory IO에 붙어 돌린다.**
- 이 PC에서 tests의 test_autosetup 1개·test_fioview 1개는 Factory IO(Modbus 502)가 켜져 있으면 실패한다(수정과 무관).

- **③이 제어 태그까지**(사용자: 카메라 태그 안내 알림을 보내며 "이 부분까지 한번에"): `link_auto`가 연결 전에 `scene_wire_controls`(Run·Pause·Reset·Camera·Running·Paused + **Time Scale**)를 부르고,
  이었으면 `need_reopen` → 화면이 `fioRefresh(true, true, scene)`(다시 열기 → 연결 → 실행)로 잇는다(`linkAfterRefresh`). 장면이 추정뿐이면 파일을 건드리지 않는다.
- **QA "운전 중이 아닙니다"** = 시작 버튼을 안 누른 것 → 상황판에 원인 + [시작 버튼 눌러 주기](`qa_press_start` — 그 입력을 0.6초 강제), 정지 버튼이 눌린 것으로 읽히면 같이 알림(`qa_state`의 start_btn·stop_block).
- **재생 배속**(사용자: "기본은 4배속"): 설정 `fio_speed`(기본 4). Factory IO에는 배속을 쓰는 태그가 없다(Time Scale 태그는 읽기만 — 정지 0 · 슬로 0.1 · 보통 1 · 빨리 2/3/4).
  이 PC에서 확인: **B 키(배속 적용 켜기/끄기)는 진짜 키 입력(SendInput)으로만 먹는다** — 창 메시지(PostMessage)는 안 먹고, 창을 앞으로 가져온 뒤 0.5초 기다려 0.3초 눌러야 한다(`fioview.send_key`, 누른 뒤 앞 창으로 돌려놓음).
  `Api.fio_speed(value, apply)` = 저장 + auto.cfg에 `scene.time_scale = N`(`fiorefresh.set_time_scale` — **1보다 큰 값을 받아 주는지 확인 전**) + Time Scale 태그가 읽히면 필요할 때만 B를 누른다(못 읽으면 안 누름 — 켜져 있던 것을 끌 수 있다).
  `fio_speed_toggle` = 그냥 B 한 번. `_speed_auto` = 연결·새로 고침 뒤 조용히 맞추기. 화면: Factory IO 화면 창의 `#fvSpeed`·`#fvSpeedTgl`. 몇 배인지(2/3/4)를 밖에서 바꾸는 길은 못 찾았다(콘솔에 글자를 치는 방법은 시험하다 그만둠).
- **QA 화면 배치**(사용자: "배치도 factory io 카메라를 화면 왼쪽에 나눠서, 래더 보기 버튼은 위에 따로, 오른쪽에는 입력"): `qaDock(on)`(flow.js) — `body.qa-dock`가 떠 있는 `#fioView`를 래더 화면 자리(`#view-ladder`의 네모 → CSS 변수 `--qd-*`, ResizeObserver)에 붙인다.
  QA를 켜면 기본으로 붙고, 안내 줄의 [래더 보기] ↔ [공장 화면 보기]로 바꾼다. 붙어 있는 동안 창 자리는 저장하지 않는다(`fvSave`).
- **QA의 AI가 "여긴 정상"으로 끝내지 못하게**(사용자: 컨베이어가 멈춰 있는데 "고칠 것이 없습니다 … 포탑 쪽을 QA할 때 확인해 주세요"라는 답 — "'난 할 일 다 했다'는 식의 액션은 취하지 않도록", "래더를 고치고 설비 옵션을 고치고 위치가 멀다·높낮이가 안 맞는다는 피드백을"):
  `DESIGN_FIX_SYSTEM` = 목표는 흐름 전체(시작 → 끝) · 사용자가 본 것은 사실 · 고른 범위는 '본 곳'이지 한계가 아님 · 순서 ① 래더/설계 ② 장면 설정 ③ 물리 피드백(무엇을 어디로 얼마나) · 멈춘 줄이 있으면 ops가 비면 안 됨.
  `Api._qa_stalled_text`(15초 넘게 머문 줄 + 그 단계가 켜는 설비의 지금 ON/OFF) → `fix_design(…, stalled)`가 글에 "[지금 멈춘 줄]"로 넣고, 고침 없이 오면 **한 번 되묻는다**. 화면의 범위 지시문도 "이것만 고친다 · 건드리지 말 것"에서 "먼저 여기를 보되 진짜 막힌 곳을 고칠 것"으로.
  **실제 AI가 이 프롬프트로 멈춘 컨베이어를 고치는지는 확인 전**(가짜 AI 시험만).

- **아이템 추적 QA**(사용자: "아이템의 흐름 자체를 추적 … 특정 아이템을 클릭해서 그 아이템과 관련된 문제를 지적하면 그에 맞춰 래더 + factoryio 설비 설정을 고치게 — 유저가 일일이 설비를 클릭해 봐야 제대로 하지도 못한다"):
  Factory IO는 아이템 위치를 밖으로 알려 주지 않는다(태그·화면 그림뿐) → **센서가 바뀐 순간으로 추정**. `itemtrack.py`: `checkpoints(norm)` = 줄마다 지나가는 센서의 순서(시작 지점 + 단계의 until on/off — 시간 단계는 건너뜀),
  `Tracker.feed(값)` = 첫 센서가 반응하면 새 아이템 · i번째가 반응하면 바로 뒤의 가장 앞선 아이템이 i로 · 마지막이면 끝(4초 뒤 사라짐), 구간마다 걸린 시간의 가운데값(`typical`)으로 자리(`frac`)와 멈춤(15초 그리고 보통의 2.5배 넘게)을 어림.
  `Api._track`(qa_state가 부른다 — QA를 켠 뒤에만, 설계가 바뀌면 새로, 40 ms마다 PLC에서 읽는 스레드) → `qa_state`의 `items`. `qa_restart`가 추적도 비운다.
  `Api.qa_item(id)` = AI에게 줄 글(`item_text`: 지나온 센서 · 멈춘 구간 · 그 구간을 맡는 단계 · **줄의 순서 회로가 다른 단계에 있으면 그 사실** · 두 센서 사이 1.6 m 안 설비 출력의 지금 ON/OFF) + 배치도에 표시할 설비.
  `Api.qa_click(u, v, cam, aspect)` = Factory IO 화면에서 누른 자리 → 저장된 카메라의 자리·보는 점(`read_layout` cameras의 `cy`·`py` 추가)으로 바닥의 자리 → 3 m 안의 가장 가까운 아이템, 없으면 가장 가까운 설비.
  **화각 60°는 어림이고 PC에서 맞는지 확인 전** — 지금 화면이 저장된 카메라 구도일 때만 맞는다(모르면 배치도에서 고르라고 알림). 누른 자리 주변을 자른 그림(`_fio_shot_crop`)도 AI에게 간다(`design_fix_start`의 `click`).
  화면(`web/items.js`): 배치도의 주황 점(멈춘 것은 빨강 — `LayoutMap.setItems`·`cb.onItem`, 설비보다 먼저 눌린다) · Factory IO 그림을 끌지 않고 누르면 `qaVideoClick` · '지금 할 일'의 아이템 카드(`qaItemCard` — 짚은 아이템이 먼저, 없으면 멈춘 아이템 목록)
  · [이 아이템의 문제를 AI에게 고치게]·입력칸 Enter = `qaItemSend`(→ `qaFixAsk`, 설계 고치기와 같은 수정안 → 적용). 설비·구역을 골라서 하는 방식은 그대로 남아 있다.
  tests/test_itemtrack.py(추적·멈춤·글). **실제 Factory IO에서 추정이 얼마나 맞는지, 화면 클릭이 맞는 아이템을 짚는지는 확인 전**(미리보기는 가짜 아이템으로 점·카드가 뜨는 것만 봄).

- **Factory IO가 전체 화면이면 다른 창으로 가는 순간 스스로 최소화한다**(사용자: "alt tab으로 바꿨는데 왜 내린 판정이 나냐" — 이 PC에서 확인: 창 1920×1080, Alt+Tab·앱이 B 키를 누르고 돌아올 때 IsIconic).
  예전엔 "창이 최소화돼 있습니다 — 복원하세요"만 띄웠다 → `fioview.unminimize`가 **앞으로 가져오지 않고 되살려(SW_SHOWNOACTIVATE) 맨 뒤로 보낸 뒤(HWND_BOTTOM)** 계속 찍는다(`grab`·`grab_fast`·`fio_view_info`, `send_key` 뒤에도).
  이 PC에서 확인: 최소화 상태에서 찍기 성공, Factory IO가 앞으로 나오지 않음. 되살린 전체 화면 창이 사용자 화면을 가리지 않는지는 사용자 눈으로 확인 전.
- **카메라 태그 알림 대신 바로 해 주기**(사용자: "앱에서 화면 이동하려면 아직도 이런다"): `scene_camera`의 그 오류에 `need_wire` → 화면 `camWireOffer`(한 번 물어보고 `scene_wire_controls` → `fioRefresh`), 상태 줄에 [앱이 이어 주고 Factory IO 다시 열기].
  `qa_start`도 제어 태그가 안 이어져 있으면 이어 주고 `need_reopen` → QA를 바로 켜도 새로 고침으로 이어진다(③을 안 거친 경우).

- **배속 '적용' 여부를 화면에서 읽는다**(사용자: "4배속으로 처음 등록은 되는데 적용이 안 되는데" — auto.cfg의 `scene.time_scale = 4`는 먹지만 B 키로 '적용'해야 빨라지고, Time Scale 태그가 안 이어져 있어 앱이 누르지 않았다):
  `fioview.speed_applied()` = 도구 막대(오른쪽 절반, 위쪽 세 줄)의 초록 단추 수(`green_runs`) — 실행 중이면 정지(■) 단추, 배속 적용 중이면 스톱워치 단추도 초록 → 2개 이상 True · 1개 False · 0개 None.
  이 PC의 화면에서 확인(4x 적용 중 → 2). `fio_speed`는 태그로 못 읽으면 이것으로 판단해 B를 누르고 다시 확인한다. 색·자리는 Factory IO 2.5.10 화면 기준 — 판이 바뀌면 다시 잴 것.
- **설비를 누르면 바로 위에서**(사용자: "설비를 누르면 설비 상단에서 보는 구도로 곧바로, 카메라가 없으면 해당 위치에 카메라 만들어서"): 열려 있는 장면에는 카메라를 못 만든다(파일에 넣고 다시 열어야) →
  `factoryio.add_top_cameras(path, radius 1.2)` = 설비(1.2 m 안은 묶음)마다 `TOP NNN - 이름`(보는 점 위 7 m, `TOP_VIEW`)을 한 번에 넣는다(사용자 장면 사본에서 35대, 다시 해도 겹치지 않음). API `scene_top_cameras`(제어 태그도 같이 잇는다).
  화면: `camGoPart(map, p)` — 2.5 m 안의 TOP 카메라가 있으면 그것으로(`camTopOf`), 없으면 예전처럼 가장 가까운 저장 카메라 + 처음 한 번 "만들까요?"(`camTopMake` → 새로 고침). TOP 카메라는 목록·배치도에 안 그린다(`camIsTop` → `camIsVar`).
  **아이템 따라가기**(`qaFollowCam`, 아이템 카드의 체크 `gx_item_follow`)도 TOP → 구역의 't' → 가장 가까운 카메라 순으로, 구역이 바뀔 때 넘어간다(1.5초에 한 번).
  **Factory IO가 TOP 카메라 수십 대가 든 장면을 잘 열고 구도가 맞는지는 PC에서 확인 전.**

- **QA 화면 다듬기(2026-11-22 뒤쪽)**: QA 중에는 `body.qa-run` = 내비게이션·워치를 접는다(전문가 모드에서도, 끝내면 돌아옴). 배치도 오른쪽에 **아이템 목록** `#fvItems`(items.js가 `#fvMap`을 `.fv-maprow`로 감싼다 —
  멈춘 것 먼저, 누르면 그 아이템; 사용자: "배치도에서 겹쳐 있을 때 누르기가 힘들다"). 위 카메라(TOP)가 있으면 따라가기·설비 누르기는 **거리 제한 없이 늘 가장 가까운 TOP**(사용자가 TOP 구도 화면을 보내며 "이 정도 구도로 따라가게").
  **Time Scale 레지스터는 100배로 온다**(사용자 화면: 4배속일 때 '400배속'으로 보였다) → `_fio_time_scale`과 화면이 100으로 나눈다.
- **멈추면 AI가 스스로 고친다 + 끝까지 간 것은 완료**(사용자: "아이템이 멈추면 AI가 자동으로 문제점을 파악하게 만들어서 수정하도록 해. 공정의 마지막으로 와서 멈춘 거면 완료됐다고 표기"):
  `qaItemAuto`(items.js, 목록 위 체크 `gx_item_auto` 기본 켬) — 멈춘 아이템이 생기고 QA가 한가하면(수정 중 아님 · 방금 적용한 지 20초 지남) 가장 오래 멈춘 것을 짚어 `qaItemSend("", auto)` →
  수정안이 오면 [자동 적용]과 상관없이 바로 적용하고 처음부터 다시(`QA.itemAuto`). 같은 구간(`qaItemKey` = 줄 + 다음 센서)은 `QA_ITEM_MAX` 3번까지, 지난 시도(`QA.itemTries` — `qaItemTried`가 적용·'적용할 것 없음' 모두 적는다)를 다음 질문에 붙인다.
  3번 뒤에도 안 풀리면 알림만 하고 그 구간은 더 묻지 않는다. 적용할 수정이 없는 답이 오면 그 카드가 남아 있는 동안 자동은 쉰다.
  완료: `Tracker.note_done(줄마다 완료 횟수)` — 순서 회로의 완료 수(D210…)가 늘면 그 줄의 가장 앞선 아이템을 완료로(마지막 단계가 시간 대기라 마지막 센서 뒤에 남아 '멈춤'으로 보이던 것), 완료한 아이템은 30초(`DONE_KEEP`) 동안 초록 ✓로 보인다.
  **실제 AI·실제 Factory IO로 자동 고리가 도는 것은 확인 전**(미리보기는 가짜 아이템으로 목록·카드만 봄).

- **"잔뜩 멈춰 있는 게 뻔히 보이는데"의 진짜 원인 = 순서 회로는 줄마다 아이템 하나만 따라가는데 Emitter는 늘 켜져 있었다**(사용자 화면: 입구 센서 앞에 아이템 6·8·10이 50초째 '멈춤', AI는 "멈춘 줄 없음 — 정상"):
  flowgen 설계에 **`start_outs`**(본 흐름은 맨 위, 병렬 줄은 `lines[i].start_outs`) = 그 줄이 시작 지점을 기다리는 0단계에서만 켜는 설비 → Emitter를 여기에 두면 앞선 아이템이 줄을 다 지나간 뒤 다음 것이 나온다
  (`LD= D200 K0 / OR M998 / AND M0 / OUT`). 시작 지점 센서가 없는 줄은 쓰지 않는다. always_on과 겹치면 always_on에서 뺀다. `flowauto.suggest`는 줄의 Emitter를 처음부터 start_outs에.
  **M998 = 연속 투입**(`flowgen.M_CONT`): 켜면 start_outs의 설비를 늘 켠다 — 래더를 다시 만들지 않고 이 비트만 바꾼다(`Api.qa_feed(cont)`). 예전 설계는 `Api.qa_feed_setup`(AI 없이: 늘 켜 두던 Emitter를 가장 가까운 줄의 시작 지점으로)로 옮긴다
  — 사용자 설계로 계산해 봄: Y31(차체 원자재) → 본 흐름, Y38(포탑 원자재) → 병렬 줄 1. `DESIGN_FIX_SYSTEM`에도 "ONE ITEM PER LINE"·start_outs·쌓임은 진짜 결함.
- **QA 세 단계**(사용자: "하나씩 보내면서 성공하는지 확인 > 연속으로 보내서 성공 및 잘못되는 것 QA > 최종 래더 및 공장 설비 확정", "하나씩 보내는 시험 중이라는 걸 알 수 있게"):
  상황판 위의 띠 `#qaPhase`(items.js `qaPhasePaint`, `qa_state`의 `feed {can, cont, always}`) — ① 하나씩(QA를 켜면 여기서 시작 `qa_start` → `qa_feed(False)`; 본 흐름이 `QA_PHASE_OK` 2번 끝까지 가고 멈춘 것이 없으면 스스로 ②)
  → ② 연속(M998 = 1; `QA_PHASE_OK2` 3번 넘게 끝까지 가고 멈춘 것이 없으면 확정 단추가 파랗게) → ③ [래더 · 설비 확정](QA 끝 → ⑤ 완성·설명). 고치면 그 단계의 횟수를 다시 센다. 설계가 예전 것이면 [하나씩 보내는 시험으로 바꾸기].
- **아이템 추적의 헛것 줄이기**(같은 화면 — AI: "유도형 센서가 리셋되며 켜진 것이지 팔레트가 지나간 것이 아니다"): 아이템은 **줄의 첫 센서에서만 생긴다**(뒤쪽 센서가 혼자 켜지면 무시), 뒤쪽 센서는 두 칸 안에 있던 아이템만 넘긴다(`SKIP_MAX`),
  같은 센서의 0.6초 안 재도착은 같은 아이템(`DEBOUNCE`), `qa_restart` 뒤 6초는 세지 않는다(`reset(quiet)`). 입구에서 차례를 기다리는 아이템은 `item_text`가 그 사실과 start_outs로 고칠 것을 적는다.
- **삐뚤게 고정 · 짝이 안 맞음**(사용자: "아이템이 삐뚤하게 고정되거나 서로 짝을 못 맞추는 경우도 파악해서 고칠 수 있도록"): 앱은 아이템의 방향을 모른다 → **그림으로 AI가 본다**. `DESIGN_FIX_SYSTEM`의 "ALIGNMENT AND PAIRING"
  (고정 전에 잠깐 기다리기·컨베이어 세우기 → 그 자리의 위치 결정기·멈춤 날 → Emitter의 RandomPartOrientation/Position 끄기 → 직접 옮길 것 / 두 부품이 모두 왔을 때만 집기·조립, 양쪽 줄을 하나씩 내보내 맞추기).
  위 카메라가 아이템을 따라가는 중이면 화면 가운데를 자른 그림을 같이 보낸다. ② 단계의 [화면 보고 점검] = 멈춘 것이 없어도 지금 화면에서 그런 것을 찾게 한다(없으면 '이상 없음').
  **실제 AI가 그림에서 이런 결함을 알아보고 맞게 고치는지는 확인 전.**

- `timing.py` — **층 구분 + 헛도는 설비 탐지**(사용자: "아이템 bottom/middle/top 부분을 구분해서 맞추도록 하는 것을 기본으로 하고, clamper, movingz, pallete 배출 타이밍이 안 맞아서 헛돌거나 멈추는 경우도 AI가 탐지해서 고칠 수 있도록"):
  `layers(장면 설정, 배치)` = 아이템의 층 글 — Emitter가 내는 부품·태그 이름에서 어림(위: lid·뚜껑·포탑 / 아래: pallet·팔레트 / 가운데: base·차체·원자재; 팔레트가 없으면 몸통이 아래), 층마다 그 층을 다루는 태그, **그 층을 내는 Emitter가 없으면 그 사실**,
  기본 규칙 넷(아래가 고정된 뒤 위 · 층마다 하나씩 · 층마다 제 설비 · 풀고 내보내기). `fill_design`의 head와 설계 고치기(`Api._layers_text`)에 붙고, 두 프롬프트에 "LAYERS — … DEFAULT".
  사용자 장면: 가운데 = 차체, 위 = 포탑, 아래 = 팔레트(적재 로봇은 있는데 **팔레트 Emitter가 없다**).
  `analyze(기록, 배치, 지금, 120초, 끝까지 간 수)` = 옮기는 설비(`ACTORS`: 집게·고정/위치 결정기·푸셔·멈춤 날·분류기…)의 출력이 켜진 순간마다 — empty(앞뒤 4초에 그 설비·곁 1.6 m 센서가 하나도 안 바뀜; 집게는 '집힌 것 있음'이 안 켜짐)
  · nofeedback(같은 묶음(`role`)의 되돌림 신호가 5초 안에 안 바뀜) · churn(6번 넘게 움직였는데 끝까지 간 것이 0). 두 번 이상이고 절반 넘게 그럴 때만. 센서의 극성을 몰라도 되게 '바뀌었는가'만 본다.
  `Api._timing`(3초마다, `_rec.events`) → `qa_state`의 `timing` → ① `_qa_stalled_text`에 "[타이밍 점검 …]"으로 붙어 AI가 고침 없이 못 끝낸다 ② 화면: 단계 띠에 "헛도는 설비 N개", 멈춘 아이템이 없으면 `qaItemAuto`가 이것으로 스스로 묻는다(구간 열쇠 `timing:장치`, 3번까지), 있으면 ③ 확정 단추가 파랗지 않다.
  `DESIGN_FIX_SYSTEM`의 "TIMING FAULTS"(집기 순서: 내려감 → Moving Z 멈춤 → Grab → 집힌 것 있음 → 올라감 / 고정은 그 자리 센서로 들어온 단계에서 / 팔레트는 제품이 준비됐을 때). tests/test_timing.py.
  **실제 기록에서 헛동작을 맞게 잡는지(잘못 잡는 것은 없는지)는 PC에서 확인 전.**

- **팔레트 Emitter를 앱이 장면에 만들어 넣는다**(사용자: "pallete emitter가 없어서 진행을 못하면 ai가 직접 적절한 곳에 생성해서 작동하게 할 수 없나?" → "만들어") — 장면에 **설비를 새로 넣는 첫 기능**:
  `factoryio.add_emitter(path, x, z, name, base, parts, out, every)` = 장면에 있는 Emitter의 `<Object>`를 **복제**해 Proxy Key·태그 Key(새 GUID) · `ComponentIO Index`(파일의 가장 큰 번호 + 1) · 태그 `Address`(BinaryOutput의 가장 큰 번호 + 1)
  · Position(1/8 m, 높이는 본뜬 Emitter가 제 컨베이어 위에 떠 있던 만큼) · `<Bases Pallet="True"/>` · `<Parts None="True"/>` · 간격 12초·UpTo 0으로 바꿔 본뜬 것 바로 뒤에 넣고, 그 태그를 Modbus 서버의 코일에 잇는다(`_wire_key`).
  다시 읽어 예전 태그·설비가 그대로이고 새 태그가 이어졌는지 확인(어긋나면 저장 안 함), 원본은 백업. `out=`을 주면 원본을 건드리지 않고 그 파일에만 쓴다. `pallet_spot(layout)` = 이름에 팔레트가 든 컨베이어의 들어오는 끝.
  사용자 장면의 사본에서 해 봄: '팔레트 적재 롤러' 입구 (44.9, 15.1)에 넣고 코일 74 = Y6A — 바뀐 줄은 새 Object 21줄 + 개수 한 줄 + 새 코일 한 줄.
  `Api.scene_add_emitter({x, z, name, base, test})`: test = `<이름> (emitter test).factoryio` 사본에만 / 아니면 장면에 넣고 → `project_set_scene(…, remap)`로 I/O에 새 장치 → 설계의 always_on에 넣어 래더 다시(되돌리기에 쌓음).
  `qa_state`의 `need_emitter`(`timing.missing_bottom` — 팔레트를 다루는 설비는 있는데 팔레트 Emitter가 없음) → QA 단계 띠에 [사본 장면에 넣어 시험]·[팔레트 Emitter 만들기](`qaAddEmitter`), 프로젝트 배치도 우클릭 [여기에 팔레트 Emitter 넣기].
  **확인 전(가장 중요)**: Factory IO가 복제해 넣은 설비를 받아 주는지 · 받침 이름 'Pallet'(다른 장면의 Remover에서 본 이름)과 `Parts None`이 팔레트만 내게 하는지 · 놓은 자리·높이가 맞는지. 그래서 사본 시험을 먼저 권한다. tests/test_factoryio.py(복제·잇기·사본).
- **WASD 카메라**(사용자: "카메라를 wasd로 컨트롤이 되는 것 같은데 그걸 기본으로 어디서나"): Factory IO의 WASD(자유 비행)는 그 창이 앞에 있을 때만 먹고, 밖에서 키를 보내려면 창을 앞으로 가져와야 한다(전체 화면이면 앱을 덮는다) →
  앱에서는 **저장된 카메라 사이를 옮긴다**(items.js `camKeyMove`): W·S·A·D = 화면의 위·아래·왼쪽·오른쪽 60° 안의 가장 가까운 카메라(위 카메라 TOP이 있으면 그것들끼리), Q·E = 돌려 보기.
  Factory IO 화면이 보일 때만, 글을 치는 중·창(dialog)이 열려 있을 때·래더 쓰기 모드에서는 가로채지 않는다. 좌우가 화면과 맞는지는 PC에서 확인 전.

- `combos.py` + `factoryio.add_parts` — **설비 세트 추론 → 빠진 것을 알아서 설치**(사용자: "상식적으로 pallette roller가 있으면 pallette emitter가 어딘가에 있어야 하고 … 흐름상 어디에 있어야 하는지 추론할 수 있는 거 아니냐",
  "컨베이어 벨트가 있으면 센서로 거르는 형식이 태반이고 서로 combination으로 잘 엮이는 설비 세트가 있잖아. 그 정도 추론하고 필요한 부분에 알아서 설치하게"):
  `factoryio.pallet_spot(layout)`은 **이름이 아니라 구조로**: 롤러 컨베이어·엘리베이터·로딩 컨베이어 = 팔레트가 타는 줄(맨 부품은 롤러 사이로 빠진다) → 그 줄의 맨 앞(뒤쪽에 다른 팔레트 설비가 없는 롤러) 위가 Emitter 자리,
  곁 3 m 안의 집게·팔레타이저 = 싣는 곳. `why`(추론한 이유)를 같이 준다. 사용자 장면: 팔레트 적재 롤러 → 엘리베이터A → 2층 → 엘리베이터B → 창고 … / 싣는 곳 = 팔레트 적재 로봇.
  `combos.suggest(layout, settings)` = 빠진 것으로 보이는 설비: ① 움직이는 설비(`ACTOR`: 푸셔·멈춤·분류기·집게·가공기·엘리베이터…)가 컨베이어 끝 1.8 m 안에 있는데 그 끝쪽에도, 그 설비 곁 1.5 m에도 센서가 없으면 끝에서 0.35 m 앞에 센서
  ② 4 m 이상인데 센서가 하나도 없는 컨베이어의 끝에 센서 ③ 팔레트 줄 맨 앞의 Emitter ④ 끝난 뒤 아무 설비도 없는 컨베이어에 Remover(큰 설비 `BIG`는 4 m까지 '뒤'로 본다). 저마다 `why`.
  센서는 `sensor_template`(컨베이어 옆에 놓인 센서 하나가 제 컨베이어에서 옆으로 얼마·얼마 위·어느 쪽을 보는지)을 그대로 옮긴다(컨베이어 방향만큼 돌려서).
  `factoryio.add_parts(path, items, out)` = 종류(prefab)마다 **장면에 있는 것을 복제**: Proxy Key·태그 Key 새로 · ComponentIO Index·태그 Address는 가장 큰 번호 다음 · Position · `turn`이면 Rotation(쿼터니언 `_yaw`)과 Forward·Right도 돌림
  · 2진 태그는 드라이버의 빈 칸(없으면 개수 +1)에 잇기(`_wire_key`) · 다시 읽어 확인 · 백업(또는 `out=` 사본). `add_emitter`는 먼저 만든 Emitter 전용 판(같은 방식).
  사용자 장면 사본: 팔레트 Emitter 1 + 센서 2(분류 배출 컨베이어 끝 · 창고 제품 컨베이어 끝)를 찾고, 넣은 뒤 다시 보면 0개. Remover의 `<Bases Pallet … SquarePallet … StackableBox …>`에서 받침 이름 'Pallet'을 확인.
  `Api._missing`(→ `qa_state`의 `missing`) · `Api.scene_combo_apply({ids, test})`(test = '(설비 추가 시험)' 사본 / 아니면 넣고 → `project_set_scene(remap)` → 새 Emitter·Remover는 always_on에 넣어 래더 다시).
  화면: QA 단계 띠 "빠진 것으로 보이는 설비 N개"([무엇을 왜] 접힘 · [배치도에서 자리 보기] · [사본 장면에 넣어 시험] · [빠진 설비 N개 설치] → Factory IO 새로 고침).
  `combos.sets_text(layout)` = **설비 세트 글**(옮기는 설비마다 곁의 센서 · 곁의 컨베이어·슈트·Remover) → fill·fix 두 프롬프트의 "SORTING AND EQUIPMENT SETS — decide, do not ask"와 같이:
  (사용자: "pusher가 있으면 당연히 분류하는 게 목적 … AI가 임의로 정해서 분류하게 하고, 일단은 아이템이 목적지까지 다 도달하게 만든 다음에 유저가 디테일을 잡아 주면 되잖아") 기준이 없으면 흔한 것으로 정하고 summary에 "임의로 정한 기준:" 한 줄씩.
  **확인 전(가장 중요)**: Factory IO가 본떠 넣은 설비(센서·Emitter·Remover)가 든 장면을 여는지, 센서가 컨베이어를 제대로 보는지(본뜬 센서의 높이·방향을 빌린 것). 제안이 실제로 필요한 것인지도 어림이다 → 사본 시험을 먼저 권한다. tests/test_combos.py.

- **설비 넣기가 사용자 장면을 못 열게 만들었다(2026-11-22)** — 사용자: "없는 장비 넣는다면서 설비 다 날려먹고", "파일 자체를 날려먹었네"(Factory IO: Open Failed · 설비가 앞쪽 스무 개쯤만 보임). 백업(`.bak-날짜시각`)으로 되돌렸다.
  **원인**: Factory IO의 장면 파일은 `<ComponentIO Index>`가 **파일 순서대로 늘어난다**(100, 101, 102 …). 처음 판은 새 설비를 본뜬 설비 바로 뒤에 끼워 넣어 Index 170이 116과 117 사이에 왔고,
  Factory IO가 그 자리에서 읽기를 멈췄다(`%USERPROFILE%\AppData\LocalLow\Real Games\Factory IO\Player.log`: `Failed to open … NullReferenceException at EditContext.Deserialize` — **열기 실패의 원인은 이 로그에서 본다**).
  앱의 확인(다시 읽어 태그·설비 수 비교)은 XML로는 멀쩡해서 통과했다 — **Factory IO가 실제로 여는지는 앱의 검사로 알 수 없다.**
  **고침**: `add_parts`는 새 설비를 **마지막 `<Object>` 뒤에, 넣는 차례대로**(Index = 가장 큰 번호 다음부터) 붙인다. `add_emitter`도 `add_parts`에 맡긴다. tests/test_combos.py가 '새 것은 맨 뒤 · Index가 순서대로'를 본다.
  **원본 장면에 넣는 것은 막아 두었다**(설정 `scene_install_ok` 기본 False → `INSTALL_BLOCKED`, 화면에는 [사본 장면에 넣어 시험]만). 사본이 Factory IO에서 열리는 것을 확인한 뒤에만 풀 것.
  순서를 고친 것으로 열리는지, `<Parts None="True" />`가 맞는지는 **아직 Factory IO로 확인 못 함**(이 세션에서 Factory IO를 껐다 켜는 것은 허락되지 않았다).
  `Api._heal_scene`(qa_start가 부른다) = 장면을 백업으로 되돌린 뒤 매핑에 남은 '장면에 없는 주소'와 설계에 남은 '장면에 없는 장치'를 치우고 래더를 다시 만든다(안 그러면 설계 검사에 걸린다).
  교훈: 사용자 파일을 고치는 새 기능은 **사본으로 실제 프로그램에서 열리는 것을 본 뒤에** 원본에 쓰게 할 것. '사본 시험' 단추를 만들어 놓고도 원본 단추를 같이 내놓은 것이 잘못이었다.

- **설비 넣기 — Factory IO에서 직접 열어 확인한 것(2026-11-22 밤, 사용자: "확인해 봐" — 사본 장면을 이 PC의 Factory IO 2.5.10으로 껐다 켜며)**:
  **진짜 원인은 자리 값이 소수였던 것**이다. `<Position X Y Z>`는 1/8 m 칸의 **정수**여야 한다 — 같은 설비를 `Z="122"`로 두면 열리고 `Z="121.8"`이면 Open Failed(NullReferenceException at EditContext.Deserialize).
  하나씩 빼 보며 좁힌 결과: 드라이버 잇기 · ComponentIO 번호 · 태그 Address · 태그 자체 · 끼워 넣는 자리(맨 끝에 붙여도 소수면 실패)는 원인이 아니었다. 위의 '번호 순서' 추정은 틀렸다(맨 끝에 붙이는 것은 그대로 둔다 — 해가 없다).
  → `add_parts`는 자리를 `round(m × 8)`로 넣는다. 그렇게 만든 사본(팔레트 Emitter + 센서 2, 하나는 90° 돌린 것)이 오류 없이 열렸고, **새 Emitter의 코일을 켜니 롤러 위에 팔레트가 나왔다** — `<Bases Pallet="True" />` + `<Parts None="True" />`가 맞다.
  아직 못 본 것: 넣은 센서가 부품을 실제로 감지하는지 · Remover 복제 · 다른 장면.
  **안전장치**: `Api.scene_open_check(path, backup)` = Factory IO의 Player.log에 'Failed to open <장면>'이 있으면 그 백업으로 되돌리고 `_heal_scene` → 화면 `installAfterRefresh`(설치 뒤 새로 고침이 끝나면 부른다 — `QA.installed`)가 알리고 다시 연다.
  원본 설치는 다시 풀었다(`scene_install_ok` 기본 True). **장면 파일을 고치는 기능을 새로 만들면 `scratchpad`의 `fioprobe.py`처럼 사본을 Factory IO로 열어 Player.log를 보는 확인을 먼저 할 것**(Factory IO를 껐다 켜는 것은 사용자에게 허락을 받고).

- **아이템을 누르면 그 아이템이 화면에 보여야 한다**(사용자: "아이템 눌렀을 때 카메라 각도가 아이템을 볼 수가 없잖아. 내 취지를 모르겠니?" — 가장 가까운 '설비 위' 카메라로 가서 아이템이 화면 밖에 있었다):
  **구간 카메라** `TOP S줄-번호 - A→B` = 아이템이 지나는 구간(지난 센서 → 다음 센서)마다 두 센서의 가운데 위에서, 구간이 길면 그만큼 높이(`add_top_cameras(…, segments)` — 높이 배율 = max(1, (길이 + 4) / 9), 4배까지).
  `Api._item_segments(path)`(설계의 `itemtrack.checkpoints` + 배치)로 만들고, 번호 = 아이템 추적의 `idx` → 화면 `qaFollowCam`이 아이템의 (줄, idx)로 그 카메라를 찾는다(없으면 가장 가까운 설비 위 카메라).
  아이템을 누르면 곧바로 그 카메라로(`qaFollowCam(item, true)`), 구간 카메라가 없거나 위 카메라가 예전 높이면 한 번 "다시 만들까요?"(`camTopMake(path, true)`). 설비를 누를 때는 구간 카메라를 쓰지 않는다(`camTopOf`).
  위 카메라의 기본 높이는 10 m(`TOP_VIEW = (0, 10, -0.4)` — 사용자가 보낸 구도: 가로 20 m쯤이 한눈에), 설비 위 카메라는 2 m 안을 묶는다.
  사용자 장면 사본: 구간 26개(본 흐름 21 · 포탑 줄 5), 가장 긴 구간 11.1 m → 높이 16.8 m. **계산으로 확인**: 구간마다 두 센서가 화면 가운데에서 가장자리까지의 0.44(화각 60°) · 0.69(화각 40°로 좁게 잡아도) 안에 들어온다.
  **Factory IO 화면으로는 확인 전**(화각을 모른다 — 좁으면 긴 구간에서 끝이 잘릴 수 있다). tests/test_fioview.py(구간 카메라의 자리·높이·다시 만들기).
- **그 밖의 다듬기(같은 날)**: 병렬 줄의 끝에 닿은 아이템은 '완료'가 아니라 **'본 흐름으로 넘어감'**(`merged`), 끝 지점 센서가 있는 줄은 완료 횟수가 늘어야 완료(`Tracker.counted`) — 사용자: "완료되지도 않았는데 대체 뭐가 완료됐다는 건지".
  줄이 멈췄는데 추적된 아이템이 없으면 `qaItemAuto`가 그 줄을 스스로 고치게(`line:이름:단계`). Emitter 꺼짐 카드는 켜져야 할 때 꺼져 있을 때만(`emitters[].bad`), 머리 줄은 실제 상태(`qaHealthText`).
  **피드백 대기** `QA.notes`(AI가 찾는 중·적용 중에 Enter → 입력칸 위 `#qaNotes`에 쌓임 → 다음 `qaFixAsk`에 모두 붙고, AI가 한가해지면 `qaNotesFlush`가 그것으로 묻는다).
  [실험하고 고치게]와 자동 실험은 뺐다(사용자: "그냥 빼" — 겪는 문제가 순서·타이밍이라 얻는 것이 없었다; `probe.py`·API는 남아 있다). 새로 고침이 끝나면 단추를 누른 창(앱)으로 돌아온다(`fioview.focus`, 실패했을 때는 그대로).
  새로 넣은 Emitter(팔레트)는 본 흐름의 `start_outs`에(늘 켜 두면 자리가 빌 때마다 또 나온다 — 사용자: "2개 꺼내놓은 건 일부러 그런 거임?"), `qa_start`가 남아 있는 '늘 켜 두는 Emitter'를 옮긴다.
- tests: 이 PC에서 Factory IO가 **켜져 있으면** test_autosetup·test_fioview·test_fixer·test_tutor 몇 개가, **꺼져 있으면** 상황 글을 모으는 데 시간이 걸려 기다림이 짧은 시험이 실패할 수 있다(test_lesson은 기다림을 늘렸다).

- **공장을 직접 돌려 끝까지 맞춘 날(2026-11-23)** — 사용자: "했다고 끝이 아니라 저걸 흐름대로 마무리를 해야 할 거 아니냐", "지금 니가 하고 있는 걸 앱에서 해 주면 되겠네".
  앱의 AI(기록·화면 한 장 → 설계 고침)는 시간 값만 바꾸며 헛돌았다. **설비를 하나씩 켜 보고 되돌림 신호·화면을 본 것**으로만 원인이 나왔다. 사용자의 탱크 공장에서 확인한 사실:
  ① **앱이 넣은 센서가 포지셔너의 클램프를 막았다** — Clamp를 켜도 Clamped가 안 켜지고 제품이 집게 아래로 안 밀렸다(조립 구간의 같은 설비는 2초 안에 Clamped). 센서를 치우자 바로 됐다.
     위치 결정기(PositioningRightBar)의 **Clamp는 제품을 로봇 쪽으로 밀어 집게 바로 아래에 놓는 것**이다(집게의 X 쉬는 자리는 컨베이어 가운데보다 0.125 m 로봇 쪽). → `combos.suggest`는 포지셔너 1 m 안에 센서를 놓지 않는다.
     되는 순서: 바에 붙이기(컨베이어) → 컨베이어 정지 → Clamp → Clamped 켜짐 → Z 하강 → Detected 켜짐 → +Grab 0.5초 → Clamp 풀고 Z 올림 → X → Z 내림 → Grab 풂 → 올림 → 복귀.
  ② **앱이 넣은 팔레트 Emitter가 본뜬 Emitter의 방향 그대로라 팔레트가 가로로 나와 롤러의 옆 틀에 얹혔다**(롤러를 3초 돌려도 그대로) → `add_emitter`·`combos`는 그 자리 컨베이어의 Forward에 맞춰 돌린다
     (Factory IO의 기본 장면 Automated Warehouse도 Emitter의 Forward가 롤러 축과 나란하다). **간격 0초면 0.3초만 켜도 팔레트가 세 장 겹쳐 나온다** → 간격 기본 60초.
  ③ **엘리베이터는 층의 (하)·(상) 센서가 둘 다 켜져야 높이가 맞다.** (상)에서 멈추면 조금 높아 나가는 것은 되지만 들어오는 팔레트가 턱에 걸린다 → (상)까지 간 뒤 저속으로 내려 (하)가 켜지게 하는 '높이 맞춤' 단계.
  ④ **스태커 크레인**(Numerical): Target 55 = 입고 자리 · 1 = 입고 쪽에서 첫 열 맨 아래 칸(열마다 1.125 m). 이 장면에서는 (Left) = 입고 컨베이어 쪽, (Right) = 랙 쪽.
     입고: Left → Left Limit → Lift 1초 → 포크 접기(Middle Limit) → Target = 칸 → Moving-X·Z 꺼짐 → Right → Right Limit → Lift 끔 1초 → 접기 → Target 55.
     **기본 장면의 간격**(Automated Warehouse에서 읽음, 1/8 m 단위): 랙은 크레인에서 옆으로 10(1.25 m) · 입고 컨베이어는 반대쪽으로 9(1.125 m) · 랙 세 개의 가운데는 크레인에서 Forward 쪽으로 10 · 컨베이어는 Forward 반대쪽으로 38.
     사용자의 장면은 이 간격 그대로였다 — 계산으로 랙을 0.125 m 옮겼다가 팔레트가 떨어져 되돌렸다. **설비 간격이 의심되면 계산하지 말고 `C:\Program Files (x86)\Real Games\Factory IO\Scenes\*.factoryio`(기본 장면)의 같은 설비와 비교할 것.**
  ⑤ 설계에 `sets[].add_done`(값 + 그 줄의 완료 횟수 — 크레인의 칸 번호가 바퀴마다 하나씩) · `STEP_MAX` 90.
  **직접 붙는 방법**(이 세션에서 쓴 것): 설정 `mcp_level` control + scratchpad의 `serve.py`(창 없이 `app.Api()` + MCP)·`m.py`(도구 부르기 · `force` · `look` = 카메라 맞추고 화면 찍기). PLC를 STOP에 두고 `gxw_force`로 설비를 하나씩 켠다(STOP에서도 강제·연결은 돈다, 출력은 STOP 때 마지막 값에 머무니 강제로 꺼야 한다). 시작 버튼(XA)은 0.6초 강제.
  앱의 QA(자동 고치기)와 같이 돌리면 서로 공장을 다시 시작해 실험이 깨진다 — 한쪽만. 사용자가 Factory IO 카메라를 움직이는 동안은 찍은 화면이 엉뚱하다(찍기 직전에 Camera Position을 쓴다).
  MCP 도구 `gxw_fio_refresh`(새로 고침을 끝까지 기다려 차례별 결과) 추가. Factory IO 소리: 설정 `fio_audio`(기본 끔) → 새로 고침 때 auto.cfg에 `audio.enabled = False`(`fiorefresh.set_audio`).

- **AI 자율 QA**(사용자: "앱에서 연결된 AI가 방금 니가 한 작업들을 스스로 하게끔 앱에서 구성을 하고 설정을 니가 만들어 놓으라고") — `qaagent.py` + `agenttools.py`:
  QA 화면의 **[🤖 AI에게 통째로 맡기기]**(`#qaAgent`, items.js `qaAgentStart`·`qaAgentTick`, 진행 기록 `#qaAgentLog`, [멈추기]) → `Api.qa_agent_start({goal, minutes})`·`qa_agent_poll(since)`·`qa_agent_stop`.
  `qaagent.Agent`(스레드) = 조작 창구를 잠깐 '조작' 수준으로(`McpServer.override` — 사용자의 설정 `mcp_level`은 그대로, 꺼져 있으면 켰다가 끝나면 끔) → 임시 폴더에 MCP 설정·지침 파일 →
  `claude -p --output-format stream-json --verbose --mcp-config … --strict-mcp-config --allowedTools mcp__gxw --tools "" --no-session-persistence --system-prompt-file …`(할 일은 표준 입력, 옵션은 `claude --help` 2.1.x에서 확인).
  AI에게는 앱의 창구 말고 아무 도구도 없다. 나오는 줄(JSON)에서 AI의 말·부른 도구·끝 보고를 `log`에. 지침 `PLAYBOOK` = 일하는 순서(돌려 보기 → 서는 곳에 세우기 → 점검·하나씩 켜 보기·화면 → 손으로 한 번 성공 → 설계에 옮기기 → 처음부터 다시 → 끝까지 간 횟수 2번 + 화면 확인)
  + 위 '공장을 직접 돌려 맞춘 날'의 확인된 사실. **지침을 고칠 때는 실제 공장에서 확인한 것만 넣을 것.** 도는 동안 화면의 다른 자동 고치기(`qaItemAuto`)는 쉰다(`AGENT.on`).
  도구(`agenttools.AGENT_TOOLS` — mcp_server.Control이 물려받는다): gxw_flow_state · gxw_design_get · gxw_layout · gxw_cameras · **gxw_screenshot**(그림을 돌려줌 — `call`의 `_image`) · gxw_stock_scene(기본 장면의 설비 자리)
  · gxw_scene_settings · **gxw_scene_move**(`move_part` — 자리는 1/8 m 정수, 방향은 Rotation·Forward·Right 함께, 백업) · **gxw_design_apply**(ops → 래더 다시 → 편집본·설계 저장, 되돌리기에 쌓음) · gxw_start(리셋 + RUN + 시작 버튼)
  · gxw_watch(단계가 넘어간 때·장치 변화, `until` + `stop_plc`로 부품을 그 자리에 세움) · gxw_pulse(강제 → 바뀐 센서) · **gxw_selfcheck**(`pairs` = 한 설비의 같은 묶음(role)에 2진 출력 하나·입력 하나 → 켜 보고 4초 안에 안 바뀌면 '막힘') · gxw_fio_refresh.
  **실제로 돌려 봄**(이 PC, 구독 Claude Code): 이미 맞춰 둔 공장에서 AI가 도구 16번(상태 → 설계 → gxw_start → gxw_watch → 화면 여러 장)으로 '끝까지 간 횟수 0 → 3, 서는 곳 없음'을 확인하고 보고(약 4분).
  **고장 난 공장을 AI가 스스로 고치는 것은 아직 못 봤다**(고장을 다시 만들어 돌려 보지 않았다). Codex·Gemini CLI는 도구 연결 옵션을 확인하지 못해 막아 두었다. tests/test_agent.py(짝 찾기 · 설비 옮기기 · 줄 읽기 · 도구 등록).

- **가이드·떨어짐·포지셔너를 직접 맞춘 날(2026-11-23 아침, 다른 PC — Twin-Cell-ASRS)** — 사용자: "가드레일 위치를 바꿔서 맞춰", "필요하면 AI 조작 도구를 스스로 만들어 쓰라고".
  새 AI 도구(agenttools): **gxw_burst**(연속 촬영 바둑판 — 한 장으로 안 보이던 것이 이것으로 다 보였다) · gxw_layout의 `at:[x,z]`(태그 없는 Aligner·틀까지) · **gxw_scene_add**(장면의 설비를 방향째 복제).
  확인한 사실: ① **CNC 입구 끼임** = 원료가 45° 돌아 입구 칸 앞에 마름모로 끼어 Busy가 안 옴(At entry는 꺼짐). 원인 둘 — 앱 QA AI가 넣은 '입구에서 살짝 뒤로 빼기'(역회전)가 바르게 선 원료를 돌림 / 가이드(Aligner2) 둘이 엇갈려(시작 쪽 −z, 끝 쪽 +z) 입구 앞에서 한쪽만 잡음.
     → 역회전 빼고, 아래쪽 가이드를 2 m 앞(입구 1 m 앞)으로 옮겨 **양쪽 깔때기**(컨베이어 중심 ±0.375 m = 입구 칸 중심 줄) — 원료가 곧게 들어가 로봇이 집는 것을 연속 촬영으로 봄. 셀 배치 자체는 기본 장면 Production Line의 가공기 셀과 1/8 m까지 같다(기본 장면엔 입구 가이드 없음).
     가이드를 바깥으로 비켜 두는 것은 사용자가 틀렸다고 함 — "입구에 딱 맞게", "깔대기처럼 양쪽에".
  ② **Feed merge에서 재작업 원료가 떨어짐** = 곡선을 돌아 내려온 원료가 분류기에 반만 올라온 채 휠이 앞(+x)으로 끌어 IN Feed 바깥 가장자리로 떨어짐. IN Feed 들머리에 가이드를 하나 더 넣었더니 가장자리에 걸친 원료를 오히려 바깥으로 밀었다(되돌림).
     → 설계에 병렬 줄 'Feed merge 재작업 받기'(X4C가 켜지면 Right(-z, Y7E/YC3)를 0.7초 — 분류기 위로 당긴 뒤 앞으로). 한 번 시험에서 안 떨어짐(돌아간 채 나가기는 함).
  ③ 포지셔너가 너무 빨리 잡음 → 네 곳에 '바에 붙이기 0.6초(컨베이어) → 멈춘 뒤 0.3초 → Clamp'. ④ 부품을 싣으려고 기다리는 팔레트 컨베이어는 정상(사용자 확인).
  **같은 공장을 앱의 QA 자동 고치기가 동시에 고치고 82초쯤마다 리셋했다** — 밖에서 실험할 때는 앱 QA를 끄게 할 것. Factory IO의 자동 고치기 단계(Reset·역회전)는 실제로 해가 될 수 있다.
  Time Scale 4배라 Factory IO 안의 움직임은 실제 초의 4배 빠르다(타이밍 값은 그 기준).
  ⑤ **팔레트 집게(Pallet gantry)는 쉬는 자리가 팔레트 위** — 설계가 X를 반대로 써서 빈손으로 지나갔다(gxw_try로 확인: 클램프 → Clamped 0.44초 / X 내밀기 → Z 내리기 → Item detected 0.28초).
     두 셀을 '팔레트 가운데로(PL Pallet center) → 바에 붙이기 → 클램프(Clamped) → X 내밀기 → Z 내리기(Item detected) → 잡기 → 클램프 풀고 들기 → X 거두기 → 내리기 → 놓기 → 올리기'로 — 셀 2가 끝까지 감(Deck cargo check 켜짐).
  ⑥ **Purchase 리프트(아날로그 Elevator)에서 박스가 바닥으로** = 위층에서 Setpoint 1000(위층보다 높음, 위치 934) + 싣기에서 롤러를 12초 돌려 반대쪽으로 빠짐.
     → 위층 Setpoint **445**(low 1·high 1 둘 다 켜짐, 손으로 잼) · '위층에 맞추기'(D29 ≥ 440) · 싣기는 Purchase cargo(X5B) 켜질 때까지 · 하강은 D29 ≤ 60. 아래층은 0(low 0·high 0).
  ⑦ 셀 2 마지막 단계가 실은 팔레트가 Deck cargo check 2에 닿자마자 끝나 컨베이어가 서서 적재 자리를 막았다 → 센서를 지날 때까지 + 1.5초 내보내기. 그 뒤 **본 흐름이 처음으로 끝까지 감**(Shipping handoff).
  ⑧ **Lid CNC 입구의 초록(재작업) 원료가 45° 마름모로 끼임** — 아직 못 고침. 확인한 것: 원료는 IN Route에서 Lid 줄로 꺾일 때 이미 돌아가 있다(셀 1의 분류기 출구 Aligner3을 빼 보니 덜 돌아가지만 여전히 끼임).
     깔때기 앞 예비 가이드: 같은 깔때기를 한 번 더 두면 그 좁은 끝에 걸린다(사용자: "똑같은 깔대기로 하면 의미가 없다") → 곡선 바깥쪽 한 짝만 남김. 입구 깔때기 위쪽은 1/8 m 벌림(Lid 두 셀).
     공급 컨베이어를 짧게 거꾸로 돌렸다 다시 밀어도 마름모는 안 풀린다. 남은 방법: 입구 앞에 컨베이어 폭 전체를 막는 멈춤 날(StopBlade)을 두고 원료를 밀어 붙여 평평하게 세운 뒤 내리기(태그 있는 설비 추가 → 매핑 remap · 설계 단계).
     Lid line의 '가공 시작'에 공급 컨베이어 Y31이 빠져 원료가 입구 칸 앞에서 멈춘 것은 고침(Lid line 2는 YA9가 있었다).
     **멈춤 날 시험**(사용자: "그렇게 해봐"): Lid buffer stop을 90° 돌려 복제해 입구 깔때기 앞(23.25, 9.625)에 넣고 매핑(YFF = 코일 223)까지 이음 —
     날을 올리면 원료가 **완전히 바로 섰다**(연속 촬영). 그런데 **날을 내려도(출력 꺼짐, Factory IO 서버의 코일도 꺼짐) 날이 그대로 막아** 원료가 못 지나갔다.
     설비 번호(ComponentIO Index — 이 장면은 **설비 종류마다 1, 2, 3…**, 복제본은 77)를 같은 종류의 다음 번호(5)로 고쳐 다시 넣어도 같았다 → 백업으로 되돌림.
     add_parts는 이제 같은 종류 안에서 다음 번호를 준다(해는 없다). 원인은 모름 — 다음은 사용자가 Factory IO 편집기에서 멈춤 날을 직접 놓고 저장하면 앱이 태그를 잇는 길.
     gxw_scene_add는 새 태그를 프로젝트 매핑에도 잇게 고쳤다. 새 도구 gxw_scene_remove(태그 없는 설비만).
     원래 있던 멈춤 날을 그 자리로 **옮겨도** 똑같이 막았다 → 복제 문제가 아니라 이 벨트 위에서 날이 안 내려가는 것(사용자 사진: 날이 벨트 면 위 막대로 남음). 되돌림.
     **위치 결정기(PositioningRightBar, 조립기 Assembly bases 것을 복제)는 신호를 따른다**(Clamp → Clamped 0.5초) — 22.375, 9.75 (YFF 막대 비키기 · XAA at limit · Y100 클램프 · XAB Clamped) + 도착 센서 XAC(21.75, 10.125 — 22.0이면 막대를 감지해 늘 켜짐).
     입구 깔때기 가이드 둘과 바깥 예비 가이드는 뺐다(바로 세운 원료를 오히려 돌렸다). 원료가 거의 바르게 오면 바로 서서 입구에 들어가 Busy까지 감(한 번 확인), 30°쯤 돌아 오면 아직 끼인다 —
     '앞 막대에 붙인 채 클램프 + 다시 클램프'를 넣었지만 아직 확인 못 함. Lid CNC 2 셀은 손대지 않음. 새 도구: gxw_views(여러 각도 한 장) · gxw_scene_move의 y(높이)·fine(FinePosition).
     이어서: 위치 결정기 높이는 0.75 m가 맞다(사용자 확인 — 0.625·0.5는 클램프 판이 벨트에 박혀 Clamped가 안 옴). z 9.75(+1/8 m)는 클램프 판이 벨트 틀 밖으로 나가 끼어 흔들렸다(사용자 사진) → 9.625.
     **클램프는 원료를 옆으로 밀어 입구 줄과 어긋나게 했다 → 클램프를 빼고 앞 막대에만 1초 붙여 바로 세움**(사용자: "clamper 말고 다른 방법").
     그 뒤 Base 셀과 같은 Aligner2 깔때기(9.25·10.0)를 되살렸을 때 원료가 곧게 들어가 Busy까지 간 실행이 있었고(한 번), 깔때기 안에서 15° 돌아 걸린 실행도 있었다.
     그다음 깔때기를 빼고 Aligner3(끝만 꺾인 곧은 레일) 두 개를 23.75, 9.375·9.875에 넣음 — **확인 전**. 사용자가 Factory IO에서 직접 가이드를 깔아 보였는데,
     저장 전에 내가 새로 고침(저장 안 하고 닫기)해 사라졌을 가능성이 크다 → PLAYBOOK에 '사용자가 편집 중이면 저장했는지 먼저 묻기'.
     같은 무렵 Lid line은 'Lid CNC → Lid return detected'에서 156초 서 있었다(입구가 아닌 그 뒤 — 확인 전).
     **최종(사용자가 Factory IO에서 직접 맞춰 저장, 12:26)**: 위치 결정기·도착 센서는 뺌(사용자: "하는 일 없으니 빼라" — gxw_scene_remove tagged로 장면·Modbus 칸·매핑·설계에서 모두).
     입구 앞은 **Aligner3 곧은 레일 둘을 입구 줄(입구 센서·반사판 가운데 9.625 / 23.0)에서 ±0.25 m**(9.875·9.375 / 23.25·22.75, 미세 위치 0) — 사용자 저장 전 같은 배치로 두 셀 모두 가공기가 4/4 받음.
     미세 위치(FinePosition)는 옆 방향으로 움직이지만 사용자가 Factory IO에서 저장하자 0으로 돌아갔다. 새 도구: gxw_repeat(몇 번 중 몇 번) · gxw_align_entry(입구 줄 ±0.25 기본) · gxw_scene_remove tagged.
     팔레트 집게 자리에 팔레트가 덜 와 제품이 앞쪽에 놓이던 것 → 'PL Pallet center' 뒤 0.15초 더 보내기(두 셀, 확인 전).
     **교훈**: 사용자가 Factory IO 편집기에서 손보는 중에 내가 두 번 새로 고침해(저장 안 하고 닫기) 사용자의 배치를 날렸다 — 사용자가 손보는 중이면 저장했는지 먼저 묻고, 저장 파일에서 읽을 것.
  ⑨ Feed merge 재작업 받기(휠을 0.7초 아래로)가 그때 지나던 파란 원료를 IN Hold로 보내는 것으로 보인다(사진에서 IN Hold 쪽에 파란 원료가 쌓임) — 확인·고치기 전.
- **창고 적재 · 연속 투입(2026-11-23 오후, Twin-Cell)** — 사용자: "이거 분류하고 stacker에 올려야지" → "기본값으로 짜"(분류 기준은 나중에 사용자가) · "연속으로 보냈으면 컨베이어랑 롤러도 계속 돌게":
  ① **기본 분류 = 셀 1 → 크레인 1(D100), 셀 2 → 크레인 2(D116)**. 크레인 단계: 입고 자리(55)에서 Moving X·Z 꺼짐 → 포크 Left(도크 쪽) → 들기 → 거두기(Middle) → 칸(0 + 완료 횟수, add_done) → Right(랙 쪽) → 내리기 → 거두기 → 55.
     완료 세기는 크레인의 At Left(한 팔레트에 한 번). 도크는 가운데 센서 + 0.3초(끝 센서까지 밀면 팔레트가 크레인 뒤로 떨어졌다 — 사용자 사진). **크레인이 실제로 칸에 넣는 것은 아직 화면으로 확인 전.**
  ② **Inbound table**: 쉬는 자세 = 남북(Load = 남쪽), Turn 켬 = 동서(Unload = 동쪽에서 받음, gxw_try로 확인). 셀 2 팔레트는 B pallet bypass로 동쪽에서 온다 → 돌리고 받고 되돌린 뒤 남쪽으로.
     예전 교착(사용자 화면) = bypass를 늘 켜 둬서 테이블이 돌아 있는데 팔레트를 밀어 넣어 반쯤 걸림. 테이블마다 '완전히 올리기 0.3초 → 멈춰 자리 잡기 0.6초' 뒤에 돌린다(사용자: 들어가는 도중에 돌리면 레일 이탈).
  ③ **합류 순서**: 창고 구간끼리 cmp로 — 셀1 창고 문 = 셀2 창고(D440) < 2, 셀2 창고 문 = 셀1 창고(D380) < 1. `flowgen`에 조건 `all`(모두) · cmp가 안쪽 단계·완료 레지스터(D200+20n·D210+20n)를 받게 넓힘, `main_cond`·`cond_devs`(아이템 추적·상황판이 '모두' 조건을 읽게).
  ④ **연속 투입이 첫 부품만 보내고 서던 원인** = 본 흐름 62단계가 순서 회로 하나(부품 하나) → **`flowauto.split_line` + AI 도구 `gxw_split_line`**: 줄을 구간으로 나눠 구간마다 따로 돌림
     (새 구간 시작 = 앞 단계가 기다리던 센서, 앞 구간은 넘기기 전에 '다음 구간 = 0'을 기다림, 끝 지점·add_done은 마지막 구간으로). 두 셀 모두 인입·Base CNC / 조립·QC / 팔레트 싣기 / 창고로 나눔(병렬 줄 12개 = LINE_MAX).
     하나씩 보내기(M998 끔)는 이 공장에서 조립이 뚜껑을 영영 기다린다(Emitter 하나가 베이스·뚜껑을 다 내는데 한 바퀴에 하나만).
  ⑤ 설계에 **`cont_outs`**(연속 투입이면 단계와 상관없이 늘 돌리는 컨베이어·롤러 — `LD/OR M998`) · **`idle_outs`**(0단계에만, M998에도 안 켜짐 — 분류기 바로 뒤 벨트에 쓰면 부품이 분류기에 걸려 뒤가 다 섰다, 지금은 안 씀).
  ⑦ **속도 맞추기**(사용자: "emitter 나오는 속도랑도 맞추고, cnc 처리 속도랑도 맞춰야지"): Emitter 간격 20(장면 초 = 실제 5초, 4배속)이라 가공기 앞에 쌓여 떨어졌다 → AI 도구 **`gxw_takt`**
     (줄마다 0단계를 떠나 돌아올 때까지의 실제 시간 − 다른 구간을 기다린 시간 = 일한 시간, 병목 × Time Scale × margin = 간격, apply면 원료 Emitter(부품 있음·UpTo 0)에 넣고 Factory IO 다시 열기). 손으로 먼저 120으로 둠.
  ⑧ Feed merge 재작업이 벨트 북쪽 가장자리로 떨어짐(사용자 사진) = 구동(Y7F·YC4)이 늘 돌아 반만 올라온 부품을 끌고 감 → 구동은 그 줄의 idle_outs, 당기기 0.7초(구동 멈춤) → 내보내기 1.5초.
  ⑨ **IN Route 분류 = 비전 색**(사용자: "아래로 보내라고 했다고 다 밑으로 보내면 어떻게 하냐" — 파랑 원료 → Base CNC(곧게), 초록 → 아래 Lid CNC): 'Reserve merge exit' 비전(D28·D38)을 분류기 바로 앞(x 19.5)으로 옮기고,
     모듈 '셀N 초록 분류(→ Lid CNC)' = `start_when`(D28 = 4)으로 시작해 분류기 꺾기(Y23·Y9B)를 1.5초 붙잡는다. 구동(Y24·Y9C)은 연속 투입 때 늘(꺾기는 구동이 돌아야 움직인다 — 구동을 끄면 안 꺾임, 비전이 분류기 한가운데면 늦어 대각선으로 떨어짐).
     flowgen: 병렬 줄의 **`start_when`**(센서 대신 조건으로 시작) · `LINE_MAX` 16(D200~D520). 잘못한 것: 'Base 줄이 차 있으면 다음 부품은 아래로' 규칙이 파랑까지 Lid CNC로 보냈다(지움).
     **도구 버그**: gxw_scene_move의 device가 '그 자리 0.01 m 안의 첫 설비'를 골라, 분류기 위에 놓인 비전 대신 **분류기를 옮겼다**(사용자: "롤러 위치를 왜 옮기는데") → 그 장치가 달린 설비 자체를 고르게 고침, 분류기는 원래 자리로.
     IN Route와 Base CNC 입구 벨트 사이 틈(원래 장면부터, 0.125 m) → 입구 벨트를 22.625로(사용자: "틈을 저렇게 크게 두는 이유가 뭔데") — **가공기 입구가 그대로 받는지 확인 전**.
  ⑩ 사용자: "레더를 모듈화해서 서로 완전히 다른 부분은 별도로" — 설비(가공기·조립·QC·팔레트·창고·Purchase)마다 제 도착 센서로 시작하고 제 설비만 만지는 모듈로 다시 짜는 중(인입 순서 회로가 연속 벨트보다 늦어 이미 지나간 센서를 기다리던 것이 원인).
  ⑪ **끝까지 돈 구성(2026-11-23 저녁, 9분에 크레인 2가 3팔레트·크레인 1이 2팔레트)** — 모듈마다 제 센서·제 설비만:
     · IN Route: 휠 분류기는 **(+) 구동과 Right를 같이** 켜야 꺾이고 45°로 민다 — 비전(19.5)이 초록을 보면 0.12초 곧게 들인 뒤 Right 1.5초(늦으면 동쪽으로 대각선으로 빠져 떨어짐). 초록 4/4 → Lid 줄, 파랑 4/4 → Base 줄.
     · Base CNC → 조립: 늘 켜진 X3A(조립 앞 확산 센서 — 아무것도 없어도 켜짐) 대신 **단계로 넘김**(1구간 마지막 단계 = 조립 구간 단계 > 0까지, 조립 구간 start_when = 1구간 단계 8).
     · **조립 스테이션 = 한 모듈**: 베이스 → 클램프(X19) → 뚜껑 자리(X15)까지 기다림 → 집게가 뚜껑 놓기 → 풀고 QC. Lid 줄은 Lid CNC → 뚜껑을 조립 자리까지만(예전엔 두 순서 회로가 조립을 나눠 잡아 엇갈려 섰다).
     · QC 구간은 분류기를 지나면 끝(리젝트돼도 안 섬) · 팔레트 구간은 제품이 집는 자리(X2E)에 오면 시작해 빈 팔레트를 그때 내보냄, 통과·집기 컨베이어는 그 구간의 idle_outs.
     · 창고 구간은 팔레트 싣기 컨베이어(Y48·YDF)를 쓰지 않고, 팔레트 구간이 실은 팔레트를 센서를 다 지나게 밀어 준다(예전엔 창고 구간이 Y48을 돌려 싣는 중인 다음 팔레트를 밀어냈다).
     · Emitter 간격: 원료 600(장면 초 = 실제 150초, 크레인 한 바퀴에 맞춤) · 빈 팔레트 60(0.1이면 0.5초 펄스에 여러 장).
     · 앱 QA가 새로 고침 뒤 다시 켜지며 `qa_feed(False)`로 연속 투입을 꺼 공장이 섰다 → `_agent_hold` 중에는 투입 방식을 그대로.
     · 넣은 것: Feed merge 재작업 줄을 1/8 m 당겨 틈을 메움 · IN Feed 북쪽 가장자리 일자 가이드 · Base CNC 입구 깔때기 → 일자 가이드 · Base CNC 입구 벨트 22.625.
  ⑫ **연속 투입·속도 맞추기를 기본 절차로**(사용자: "다른 factoryio 파일을 불러와도 AI더러 공장 돌려보라고 하면 emitter 간격·병목 안 생기는 타이밍을 고려해 할당하는 것을 기본으로, 다른 AI 모델을 붙여도 동일하게"):
     qaagent.PLAYBOOK의 5-2(구독 CLI·API 키 AI 모두 이 지침) = feed_cont 켜기 → 긴 줄 gxw_split_line → gxw_takt로 구간 시간(두 바퀴 넘게) → 원료 Emitter = 병목 × Time Scale × 1.1(공유 길은 번갈아 쓰는 구간을 더함) → 10분 지켜보기.
     gxw_takt는 두 바퀴 넘게 잡힌 구간으로만 병목을 고른다(한 바퀴짜리는 부품 기다린 시간까지 들어가 부풂), margin 기본 1.1. 설계 `feed_cont`(래더가 M998 SET).
     Twin-Cell 실측: Base CNC 구간 17초 · 조립 13~24초 · 팔레트 11초 · 크레인 1 48초 · 크레인 2 75초 → 공유 길 때문에 셀마다 123초 → Emitter 333(장면 초, Time Scale 2.46).
  ⑬ **속도 올리기(2026-11-24)** — 사용자: "래더와 설정만으로, 시간 대기를 잰 최소값으로 줄이고 Emitter를 병목에 맞춰, 하나씩 바꾸고 5분 넘게 확인".
     잰 것(실제 초, Time Scale 2.2): 조립·팔레트 집게 X 0.8~0.96 · Z 0.4~0.59 · 크레인 들기 0.75~0.93 · 포크 1.0~1.17 · 클램프 0.46~0.51 · 턴테이블 1.1~1.25 · Moving이 켜지기까지 0.17 이하 · RFID 상태 0.15.
     → 동작 시간 단계는 `all[0.25초, 그 동작의 Moving 꺼짐]`(scratchpad `speed1.py` — 앞 단계와 비교해 바뀐 동작 출력을 찾음), 뚜껑 클램프 = Lid clamped까지, 크레인 all의 1초 → 0.3,
     Lid 줄 = 접근 센서·입구 센서·Busy로(10초 '다시 Start' 없앰), Inbound stopper 2 → 0.6 · RFID 1 → 0.3 · 테이블 자리 잡기 0.6 → 0.3 · 잡기/놓기 0.5 → 0.3. 원료 Emitter 333 → 244(공유 창고 길 = 크레인 1 + 2 = 100초).
     한 바퀴(전 → 후): 인입·Base CNC 17.4 → 14.7 · 조립 13.3 → 9.1 · 팔레트 12.8 → 10.2 · 크레인 1 56.8 → 42.1 · 크레인 2 83.7 → 57.9.
     같이 고친 멈춤: Base CNC는 **Start를 가공이 끝날 때까지 붙잡아야** 돈다(떼면 문 열린 채 Busy만 켜짐) · 조립 구간 시작 = 베이스가 조립 자리(X1B·X79)에 오면 + 대기 중 조립 컨베이어(idle_outs) ·
     Lid 줄은 조립 뚜껑 자리(X15·X73)가 비었을 때만 뚜껑을 보냄(뚜껑이 쌓여 엇조립 → 빈 팔레트가 테이블에 비뚤게 끼었다) · 팔레트 집게 내리기 = Item detected까지(누가 1초로 바꿔 빈 팔레트를 보냄).
     **오늘 아침 원료 Emitter가 20으로 돌아가 있었다**(08:54 장면 백업 — 앱 QA 자동 고치기로 보임). 밖에서 조작하지 않는 동안엔 앱 QA가 설계·장면을 바꿀 수 있다.
     틈(사용자 사진): AI 도구 **`gxw_gaps`**(곧게·옆으로 이어지는 설비 사이 틈, 사이에 설비가 있으면 뺌, 틈 안의 FreeRoller·가이드) — **휠 분류기는 뒤 0.375 · 앞 0.5 m**(뒤로 들어오는 벨트에 0.125 틈이 보였다), 저울 뒤 0.625 · 앞 0.5.
     인입 묶음을 1/8 m씩 옮겨 메움(Feed merge·IN Feed·재작업·IN Hold +0.125, 원료 입구·재작업 공급 +0.25) · 팔레트 컨베이어 42.875 · 저울 앞 틈엔 FreeRoller 둘(34.625·34.75) · 리젝트 끝 깔때기 가이드는 뺐다(오히려 떨어뜨림).
     통과 → 팔레트 틈에 넣은 FreeRoller는 제품을 막아 뺐다. 남은 0.125 틈: 저울 → QC 분류기 · Lid 반송 → Lid 분류기(기본 장면 Sorting by Weight도 같은 간격).
  ⑭ **창고 구역·비어 있는 크레인 · 넘어짐 점검(2026-11-24)** — 사용자: "stacker로 가는 레일에 여러 팔레트가 올라가게" → 창고 길을 구역으로(구역 A 합류 → RFID → 중간 · 구역 B → WH Table, 끝에서 다음 구역이 빌 때까지 기다림),
     크레인은 고정 배정 대신 **비어 있는 쪽으로**(사용자 선택). 내보내기: 남쪽(Table 2·3 → Dock 2 → 크레인 2) 길이 비어 있으면 남쪽 먼저, 차 있으면 북쪽(크레인 1) — 예전엔 크레인 1이 늘 비어 남쪽을 한 번도 안 썼다.
     남쪽 길을 연속 촬영으로 확인(Table 2 → Table 3 → Dock 2 → 크레인 집기, 넘어짐 없음).
     사용자: "crane쪽에 넘어진 pallete이나 아이템들을 인식하고 문제점 파악 및 개선 프로세스가 없다" → AI 도구 **`gxw_lost`**: 부품을 보는 센서(`itemtrack.PRESENCE`)를 기다리며 stall초(20) 넘게 선 줄 →
     구간(앞 센서 → 기다리는 센서)의 자리·켜는 설비·지금 값·추정(앞 센서에 아직 있으면 걸림, 떠났는데 안 왔으면 사이에서 떨어짐) + 위(TOP)·비스듬한(GXW) 사진 한 장, seconds면 평소 3배 넘게 걸린 단계·내내 켜진 부품 센서, `at`이면 그 자리도 찍음.
     복구 = 원인을 고친 뒤 그 줄의 단계 레지스터(`reg`)를 0으로(떨어진 것은 장면에 남는다 — 깨끗이는 gxw_start). PLAYBOOK의 '넘어짐·떨어짐 점검'. 사용자 그림의 쓰러진 팔레트는 예전 설계(도크 나누기) 때 남은 것으로 보인다(그 뒤 장면을 리셋하지 않았다) — 원인은 확인 못 함.
     (내보내기 규칙은 아래 ⑮의 RFID 분류로 바뀌었다.)
  ⑮ **RFID 창고 분류 · 리프트 헛움직임 · Purchase 중간 멈춤(2026-11-24 오후)**:
     · 사용자: "엘리베이터가 불필요하게 아래위로" → 원인 = flowgen의 '아날로그 출력: 기본 0'(어느 단계도 값을 안 주면 0) — 줄이 0단계로 돌아갈 때마다 리프트 Setpoint가 0(맨 아래)이 됐다가 1단계에서 445로.
       설계 `hold_sets`(마지막 값을 지키는 아날로그 출력) = D113(리프트) · D106·D118(RFID Command — 0이면 '태그 있나?'라 Execute가 번호를 안 읽는다).
     · 사용자: "컨베이어가 중간에 멈춰서 박스가 겹친다" → Purchase 1단계가 12초 시간 대기라 저장 컨베이어 한가운데에서 박스가 섰다 → '리프트 위층 확인 → 리프트까지 멈추지 않고(X5B)'. 한 바퀴 28초 → 약 20초.
     · 사용자: "RFID 인식으로 분류 기준을 나누고 stacker 2개에 분배, 기준은 임의로, 나중에 유저가 바꿀 수 있게" → `whsort.py` + 설계 `ui.wh_sort`(리더·두 내보내기 줄·각 줄의 기본 조건·방식):
       짝수 → 크레인 1 · 홀수 → 크레인 2(기본) / 거꾸로 / 번호 < N / 비어 있는 크레인 / 한쪽만. 두 내보내기 줄의 start_when을 다시 쓴다. API `wh_sort_set(mode, value)`(래더 다시 · 되돌리기),
       `qa_state.wh_sort`(설명·크레인마다 보낸 수 = 내보내기 줄의 완료 횟수(끝 지점 X2A·XA2)·마지막 번호) → 창 `whSortOpen`(items.js — 선택지 카드 · 지금 기준/보낸 팔레트/마지막 번호 요약, 색은 토큰만).
       여는 곳: 도구 모음 **[분류 기준]** `#whSortTb`(사용자: "별도의 버튼을 둬서 유저가 원할 때" — 단순 모드에서는 단계 막대로 옮겨 옴 `FL_MOVE`, QA를 안 켜도 됨) · QA 단계 띠의 [창고 분류 기준 바꾸기].
       앱 창에서 직접 열어 확인함(AI 도구 **`gxw_app_view`** = 앱 창 찍기 + open qa|wh_sort|close|reload — 화면을 고친 뒤 실제 모습 확인용).
       구역 A는 '구역 B가 빌 때까지' 뒤에 읽는다(먼저 읽으면 B에서 기다리는 팔레트의 번호를 덮어씀), 멈춤 날에 1.2초 자리 잡은 뒤 읽기 + 한 번 더.
       **셀 2 팔레트는 북쪽 리더(D16)로 늘 못 읽는다(Status 1)** — Inbound table에서 돌아 들어와 태그가 반대쪽에 온다 → 남쪽 리더(alternate 1: YFA · D118 · 상태 D48 · 번호 D50)도 같이 읽고,
       분류 조건 = (D14 = 0 그리고 D16 짝/홀) 또는 (D14 ≠ 0 그리고 D50 짝/홀). 6분 확인: 10팔레트 모두 번호가 읽히고 기준대로 갔다(크레인 1 4 · 크레인 2 6).
       flowgen에 조건 `bit`(D16.0 → `AND D16.0`) · `any`(또는 — LD 덩이 + ORB + ANB). 
     · 셀 1 Base CNC 5단계: 고정 3초 → 입구 센서 X7(At entry) 꺼짐(셀 2와 같게), 4바퀴 확인.
     · 크레인 칸 = 0 + 완료 횟수라 장면 리셋 뒤에는 입고 쪽 가까운 칸부터 채워 한 바퀴가 8초쯤으로 짧다(고장 아님 — 랙에 쌓인 것을 화면으로 봄).
  ⑥ **앱 QA 자동 고치기가 밖의 AI와 싸웠다**(합류 문 조건을 'XA7 꺼짐 + 0.5초'로 바꿔 두 줄이 한 길로, IN Feed를 start_outs로 옮겨 멈춤) → MCP 조작 도구를 쓰면 `Api._agent_hold` 10분:
     `design_fix_start` 거절, `qa_state.agent_hold` → 화면의 `qaItemAuto`·`qaAutoRetry`·①→② 자동 넘김이 쉰다.
- **다른 AI도 같은 일을**(사용자: "지금 니가 여기서 하는 일들을 앱에 다른 AI 연결해도 그대로 할 수 있게") — `apiagent.py`: API 키로 연결한 AI(Claude API · OpenAI 호환 · Gemini · OpenRouter · Ollama /v1)에게
  mcp_server.TOOLS를 함수 호출 형식으로 주고 McpServer.call로 실행하는 고리(그림은 Claude API면 tool_result 안에, OpenAI 호환이면 바로 뒤 user 메시지로; 마지막 두 번의 그림만 남김). 지침은 qaagent.PLAYBOOK 그대로.
  `Api.qa_agent_start`가 공급자로 가른다(구독 CLI면 Claude Code만 → qaagent, 아니면 apiagent). **실제 API로는 아직 안 돌려 봄**(이 PC에 키가 없다 — tests/test_apiagent.py는 가짜 답). Codex·Gemini CLI는 이 PC에 없어 도구 연결 옵션을 확인 못 함.
  PLAYBOOK에 '눈으로 보기'(gxw_burst · 비스듬한 카메라 · crop · 사용자의 그림은 사실)·'손으로 해 보기'(gxw_try · 아날로그 값 재기 · 강제 남기지 않기)와 위 사실들을 넣었다.
  새 도구: **gxw_try**(STOP에서 차례로 켜 둔 채 차례마다 바뀐 센서, expect가 안 오면 멈춤, camera로 끝 사진, 워드 변화는 `squash`로 한 줄) · gxw_screenshot `crop` · gxw_cameras `near`/`at`(가까운 순).

- **QA·해설 = 입력칸 하나, 도구를 쥔 AI가 직접**(2026-11-24, 사용자: "여기서 하는 qa 피드백, 래더 수정 요청, 조건 추가 같은 걸 앱에서 할 수 있도록 … 앱에서 아무리 해달라고 해도 안 되더라. qa에도 쓸데없이 버튼만 많고",
  "레더 창 AI 해설 버튼도 정리 … AI와 대화를 통해서 수정, 개선 여부를 판단하도록"):
  예전 QA 입력은 '수정안만 내는 AI'(`design_fix_start`)로 가서 태그 잇기·실험·장면 고치기를 못 했고, [AI에게 통째로 맡기기]는 `api.qa_agent_start(…)`(api는 함수다)라 **아예 동작하지 않았다**.
  지금: 모든 'AI에게 고치게'(`qaFixAsk` — qaSend·아이템·멈춘 줄·자동)가 `qaAgentAsk`(items.js) → `Api.qa_agent_start({goal, mode: "ask"})` = qaagent/apiagent의 **요청 하나만 하는 모드**
  (`_task`가 "사용자의 요청"으로 시작 · PLAYBOOK의 [사용자의 요청을 받았을 때]: 그것만 · 모호하면 정해서 하고 "임의로 정한 것" · 돌려서 확인 · 한국어 짧은 보고 · 물어본 것은 답만). 앞 요청·보고 4개를 다음 요청에 붙인다(`_agent_hist`).
  화면: 기록 `#qaAgentLog`(나 · AI · 도구 · 보고) + [AI에게 시키기] `#qaAsk`(Enter) · [멈추기] · [되돌리기] `#qaUndo2` · [↻ 처음부터 다시] `#qaRerun2` · [공장 전체 맡기기] `#qaAgent`(mode full).
  AI가 하는 중에 적은 글은 대기(`QA.notes`)에 올라가 끝나면 이어서 시킨다. 화면을 다시 읽어도 `qaAgentSync`가 하던 기록을 잇는다.
  숨긴 것: ①②③·실험 단추 줄(`.qa-old`) · 단계 띠 `#qaPhase` · 아래 옵션 줄 · 'QA할 설비를 고르세요' 카드(→ 멈춘 줄 하나 또는 안내 한 줄). '멈추면 AI가 자동으로'는 **기본 켬**(사용자가 끈 `gx_item_auto` = "0"만 끔 — 한때 기본 끔이었다가 사용자: "AI 연결하면 당연히 기본으로 체크돼 있는 게 정상").
  **설계가 있는 프로젝트는 QA 밖의 해설 패널도 같은 모양**(`#tutorPane.agent-ok` — designCheck가 붙인다: 단추 묶음 숨김, Enter = qaSend). 설계가 없는 프로젝트는 예전 해설 단추 그대로. 주제 단추(위)는 남아 있다.
  새 도구 **gxw_scene_wire**(`factoryio.unwired_tags`·`wire_tags` — 설비는 있는데 드라이버에 안 이어진 태그를 잇고 고장·강제 값을 끔 → 매핑에 새 장치) · gxw_app_view의 `say`(밖에서 QA 칸에 글을 넣어 시험).
  `qa_state`가 '모두/또는' 조건의 rules에서 KeyError로 죽던 것(상황판 전체가 멈춤)을 고쳤다.
  **실제로 해 봄**(이 PC, 구독 Claude Code, test 장면): "초록 원료만 푸셔 1로" 2분 45초(설계 고침 → 처음부터 돌림 → 연속 사진 확인 → 보고) · "원래대로" · "분류 기준 알려 줘, 고치지는 마" 25초(고침 없이 답).
  test 장면에서 확인한 것: 4배속 벨트 위 푸셔는 미는 동안 벨트를 세워야 한다(rules의 all[cmp 단계 <> 2]) — PLAYBOOK에 적음. API 키 AI(apiagent)로는 아직 안 해 봄.

- `sortcfg.py` — **분류 기준 = 분류 설비 모두**(2026-11-24, 사용자: "분류는 창고만 하는 게 아니잖아. pusher나 blade, turn table, pickandplace, wheel sorter, arm sorter, positioner … 그 설비와 센서들의 연관관계를 구성해서 유저가 분류 기준을 설정할 수 있게"):
  `points(layout, spec, names)` = prefab 이름으로 고른 분류 설비(`SORTERS`)마다 출력 · 곁 5 m 센서(비전·저울·RFID 먼저, 가까운 순; 숫자 비전은 값 이름 `VISION`) · 설계에서 그 설비를 움직이는 곳
  (병렬 줄의 start_when/start → '늘 보는 분류' 규칙 → 본 흐름의 start) · 지금 조건(글 + 화면 칸 모양 `simple_of`). `cond_of`(화면의 {dev, op, values} → on/off · cmp · 값 여럿이면 any) · `ops`(그 조건만 설계에) · `ask_text`.
  `Api.sort_info` · `Api.sort_set(part, simple)` = 설계가 그 설비를 쓰고 있으면 조건만 바꿔 래더 다시(되돌리기에 쌓음), 아니면(안 쓰는 설비 · 태그 안 이어진 설비 · 본 흐름인데 값 비교) `{ask}` → 화면이 도구를 쥔 AI에게 넘긴다.
  화면: 도구 모음 [분류 기준] → `sortOpen`(items.js, `#sortDlg` — 설비마다 카드: 지금 기준 · 센서 고르기 · 켜지면/꺼지면 · 값 체크/비교 · [적용] · [위치 보기]). 창고 분류(`whSortOpen`)는 그 창의 [창고 분류 기준…]으로.
  AI 도구 `gxw_sort`(목록 / 바꾸기). test 장면(푸셔 둘)에서 도구로 바꿔 설계·래더에 반영되는 것을 봄. **화면의 [적용] 단추 · AI에게 넘기는 길 · 푸셔 말고 다른 설비 종류는 확인 전**(prefab 이름은 Twin-Cell 등에서 맞는지 볼 것).

- **설비 설정 창 = 분류 기준 창 + 탭 넷**(2026-11-24 저녁, 사용자: "설비의 위치가 안 맞거나 할 때 자동으로 맞춰 주고, 분류 기준 옵션이 너무 제한적 … factory io 설비들의 설정 옵션들을 쉽게 정리해서",
  "pusher는 센서의 기준으로 신호를 받아 밀어내는 게 기본이니까 그런 세팅 루틴을 고려해서 옵션을, 공중에서 헛움직임만 반복하면 위치가 잘못된 거니까 위치 조정도 앱이 자동으로, AI 도구도 새로"):
  도구 모음 [설비 설정](`#whSortTb`) → `sortOpen`의 `#sortDlg`에 `web/equip.js`가 탭을 붙인다(`eqTabsHTML`·`eqPanesHTML`·`eqAfter` — sortOpen이 부른다, `eqOpen(tab)`):
  ① **설비별 분류·동작** = sortcfg의 카드 그대로 + 카드마다 **[자세히 설정]** = `routines.py`의 **설비 루틴**: ① 언제(조건 줄 여럿 — 센서 · 켜지면/꺼지면 · = ≠ < ≤ > ≥ · 범위 · 짝/홀, 비전은 값 이름) → ② 기다림(초)
     → ③ 켤 출력 → ④ 얼마나(시간 | 센서 켜질/꺼질 때까지) → ⑤ 돌아오기 → ⑥ 조건 센서가 풀릴 때까지. `routines.defaults`(종류별 첫 값: 푸셔 = 곁 센서 켜짐 → 밀기 → Front Limit까지 → Back Limit까지)
     · `line`(병렬 줄 '루틴 · 이름' — start_when + 단계) · `ops`(같은 줄이 있으면 바꾸고 없으면 맨 뒤에 — 가운데 줄은 지우지 않는다, 끄기 = 결코 안 맞는 조건) · 설정은 `ui.routines[설비 key]`.
     `Api.equip_info`·`equip_routine_set(key, opts)`(`replace_rule` = 그 설비를 켜던 '늘 보는 분류'를 빼고 바꾸기) → `_design_commit`(ops → 래더 다시 → 저장 · 되돌리기).
  ② **여러 곳으로 나누기** = 규칙 목록(위에서부터 처음 맞는 곳, 안 맞으면 기본): 값 조건 · 덜 보낸 쪽(`fewer` — 번갈아) · 비어 있으면(`idle`). flowgen 설계 **`sorts`** = 결과 레지스터 **D700+s**(`sort_reg` —
     기본값 MOV 뒤에 규칙을 뒤에서부터 MOV → 위 규칙이 이긴다), 보낼 곳마다 그 줄의 start_when = base + `cmp D700 = 번호`. cmp에 **`ref`**(레지스터끼리 비교 — 완료 횟수). `routines.sort_ops`·`sort_from_wh`(예전 창고 방식 여섯 → 규칙),
     설정 `ui.sorts[s]`, `Api.equip_sort_set(s, cfg)`. 예전 `whSortOpen` 창은 더 안 연다(코드는 남음). 새 분류 지점 = 줄 둘 이상 고르기.
  ③ **Factory IO 설정** = Emitter · **Remover**(`read_settings`의 `remover` — 지울 부품·받침; 모두 지우는 기본이면 한 줄로 접음) · 센서 감지 거리 표 → `part_settings_apply` → 새로 고침. 부품 이름은 `PARTS_ALL`·`BASES_ALL`(한글은 equip.js `PART_KO`).
     장면 파일에 든 설정은 이것이 전부다(동작 방식은 태그가 바뀌어 안 건드림 · 컨베이어 속도는 파일에 없다) — 기본 장면 21개를 훑어 확인.
  ④ **자리 맞추기** = `align.py`: `issues` = gap(곧게 이어지는 컨베이어 사이 틈 — **벨트끼리 0.125 m는 기본 장면에도 있는 보통 간격이라 0.25부터**, FreeRoller로 메운 곳·사이에 다른 설비가 있으면 뺌)
     · side(중심 줄 어긋남 — 저울의 0.125는 정상) · **fit**(푸셔·멈춤 날·위치 결정기·피벗 암이 기본 장면의 자리와 다름 — `REF`: 푸셔 = 컨베이어 중심에서 **0.875 m 옆 · 벨트보다 0.375 m 위 · Right(fz, −fx)가 컨베이어 쪽**
     (Separating Station), 멈춤 날·위치 결정기 = 중심 · +0.375 · 같은 방향, 피벗 암 = 0.5 옆; 루틴의 신호 센서가 있으면 푸셔는 그보다 0.25 m 뒤). 틈·어긋남은 다른 설비에 안 닿은 쪽 **묶음째**(이어진 컨베이어 + 붙은 작은 설비) 옮김,
     양쪽 다 닿아 있으면 fixable False. `agenttools.move_parts`(백업 하나, `out` = 사본) · `Api.align_plan`·`align_apply(ids, test)` → 새로 고침 → `QA.installed`로 열림 확인.
     기본 장면 21개에서 issues 0, Twin-Cell은 Lid return belt → 분류기 0.125 둘(자동 불가)만.
  AI 도구: **gxw_align** · **gxw_fit_part** · **gxw_routine** · **gxw_sort_rules** · gxw_gaps는 align.gaps로 · gxw_app_view `open: equip`(tab·part). PLAYBOOK에 '[자리가 어긋난 설비 · 헛도는 푸셔·분류기]'.
  tests/test_equip.py. **확인한 것**: 앱 창에서 네 탭이 뜨는 것(test 장면), 도구로 목록·점검이 도는 것, Twin-Cell을 창 없이 읽어 equip_info·align_plan.
  **확인 전**: 루틴·분류 규칙을 실제로 적용해 공장이 그대로 도는 것 · 자리 맞추기로 옮긴 장면을 Factory IO가 여는 것(자리는 정수 칸이라 될 것으로 보지만 안 해 봄) · 어긋난 푸셔를 실제로 옮겨 밀리는 것.
- **채팅 입력칸에 그림 붙여넣기**(사용자: "앱 채팅 입력창에서도 스크린샷 이미지를 붙여넣어서 AI와 qa나 질문을"): `web/paste.js` — `#tutorInput`에 Ctrl+V·끌어다 놓기 → `#tutorShots`(4장, 긴 변 1600 JPEG) → `shotsTake()`.
  QA·요청: `qaAgentAsk` → `qa_agent_start`의 `images` → `Api._user_imgs` + 요청 글에 "그림 N장 — gxw_user_images로 먼저 볼 것" → AI 도구 **gxw_user_images**(n). 질문·해설: `tutorRunFirst` → `tutor_start`의 `images`(Factory IO 화면보다 앞에 붙임).
  구독 CLI의 해설(도구 없는 길)은 그림을 못 받는다 → 알림. 미리보기에서 붙여넣기·작은 그림 표시 확인, tests/test_paste.py. **실제 AI가 붙인 그림을 보고 답하는 것은 확인 전.**
- **AI 연결 상태를 한눈에**(2026-11-24, 사용자: 설정 창을 보내며 "구독 플랜인지 api 연결인지 연결됐다는 건지 안 됐다는 건지 알 수가 없으니"): 설정 → AI 연결 맨 위의 띠 `#aiStatus`(app.js `aiStatusPaint`·`aiStatusShow`) =
  ✔ 연결됨(초록) / ? 준비됨 · 아직 시험 안 함(노랑) / ✕ 연결 안 됨(빨강) + 이름 · 연결 방식(구독 플랜 — API 키 안 씀 / API 키 — 쓴 만큼 요금 / 내 PC) · 모델 · 상태 · '할 일'(빠진 것 하나) · [연결 시험]이 그 띠 안에.
  `Api.ai_status`는 AI를 부르지 않는다: 구독은 설치(`aicli.status`) + **`aicli.login_state`**(Claude Code만 — `claude auth status`의 JSON loggedIn·subscriptionType, 0.5초; 계정 이름·메일은 안 읽는다.
  Codex·Gemini CLI는 상태 명령을 확인 못 해 '준비됨 · 시험으로 확인') / API는 키·모델이 있는지 / `ai_test` 결과(`_ai_tested` — 공급자·도구·모델·주소가 바뀌면 버림, 앱을 다시 켜면 없다).
  상태 막대의 AI 칩에 같은 색 점 `#aiDot`. tests/test_aistatus.py. 미리보기에서 세 상태의 모습 확인(이 PC는 '연결됨 · 로그인됨 · Max 플랜'). **API 키 공급자의 실제 연결 시험은 안 해 봄**(이 PC에 키가 없다).
- **대기 피드백에 그림이 같이 붙는다**(사용자: AI가 하는 중에 그림을 붙이고 글을 보낸 화면 — "업로드한 이미지가 피드백이랑 따로 논다": 글은 대기 줄로 올라갔는데 그림은 입력칸에 남아 있었다):
  `qaNoteAdd`가 그때 입력칸에 붙어 있던 그림을 가져가(`shotsTake`) `QA.noteImgs`(QA.notes와 같은 순서)에 두고, 대기 줄에 작은 그림으로 보인다(×는 글과 그림을 같이 뺌).
  대기를 꺼낼 때(`qaAgentTick`의 이어서 시키기 · `qaFixAsk`) `qaNotesTakeImgs` → `QA.pendingImgs` → `qaAgentAsk`가 입력칸의 그림과 합쳐 4장까지 보낸다. 미리보기에서 붙이기 → 대기 → 꺼내기 → 빼기를 확인. **실제 AI에게 가는 것은 확인 전.**
- **AI 진행 기록은 사람 말로**(사용자: gxw_flow_state · gxw_design_get … 이 늘어선 화면 — "알 수도 없는 도구들 나열하는 게 중요한 게 아니라 문제를 해결하는 게 중요한 건데"): items.js `qaAgentLog` —
  도구 호출은 줄로 쌓지 않는다. 지금 하는 일은 상태 줄에 한 마디(`AGENT_NOW`: 공장을 지켜보는 중 · 화면을 보는 중 · 설비를 직접 움직여 보는 중 · 래더·설계를 고치는 중 …),
  **공장·래더·장면을 바꾼 호출만** '한 일' 줄로(`AGENT_DID` — gxw_design_apply의 note를 붙여 "래더·설계를 고쳤습니다 — …", 장면 고침 · Factory IO 다시 열기 · 처음부터 다시 돌림; 읽기만 한 호출은 null).
  도구가 거절된 것(AI가 알아서 다른 길을 찾는 일)도 숨긴다. [자세히] `#qaAgentDetail`(`gx_agent_detail`, 기본 끔)을 켜면 예전처럼 도구 이름·인자·거절까지. '도구 N번' 숫자도 뺐다.
  gxw_user_images는 그림이 없으면 오류가 아니라 "이번 요청에 그림 없음" 글을 돌려준다(빨간 '도구가 거절'로 뜨던 것). 미리보기에서 사용자의 화면과 같은 기록을 넣어 확인. 새 도구를 만들면 `AGENT_NOW`·`AGENT_DID`에 넣을 것.
- **QA 중 상황판은 납작하게**(사용자: "윗부분에 노는 공간이 너무 많잖아. qa 피드백창 위로 최대한 올려서 공간 확보"): `#tutorPane.qa-on`에서 `.qa-board` 높이 20vh까지 · 카드 여백·테두리 줄임 ·
  긴 안내 글(`.qa2-sub`) 숨김(멈춘 아이템 카드는 제목 옆 한 마디 `.qa2-hint`) · 아이템 줄은 한 줄(넘치면 …) · 기록 창 단추 줄도 낮게. 미리보기에서 같은 내용(멈춘 아이템 2개)으로 상황판 약 240 → 122 px, 기록 창이 나머지를 채움.
- **어떤 모델로 도는지 + 모델 고르기**(사용자: "AI 연결했으면 어떤 모델로 가동 중인지도 정보를 보여줘", "유저가 어떤 모델로 돌릴 건지도 선택하게"):
  구독 Claude Code는 `--output-format json`으로 부른다(aicli `_claude_json` — 답 글 `result` + **실제로 답한 모델** `modelUsage`의 열쇠, 2.1.x에서 확인; 곁일을 한 작은 모델이 섞이면 읽은 글이 가장 많은 쪽 `model_of`)
  → `aicli.LAST_MODEL[도구]`(정식 이름 'claude-fable-5-2'). 자율 QA는 stream-json의 `system` 줄 `model` → `Agent.model`(apiagent는 설정의 모델 이름) → QA 상태 줄의 작은 표 `.qa-agent-model`.
  보이는 곳: 설정의 상태 띠 '모델' 줄("claude-fable-5-2 (도구의 기본)" / "… (고른 것: sonnet)" / 써 보기 전엔 "… 이름은 [연결 시험]을 하면 표시") · 상태 막대 AI 칩 · 해설 패널 머리(`Llm.label`).
  고르기: 설정 → AI 연결 → 모델 `#cliModelSel`(`aicli.MODELS` — Claude Code: 기본 · fable · opus · sonnet = `claude --help`의 --model 별명 + [직접 입력…] 정식 이름; Codex·Gemini CLI는 이름을 확인 못 해 기본·직접 입력만).
  `cli_model`·`cli_tool`을 바꾸면 `LAST_MODEL`을 비운다(지난 이름이 남지 않게). API 키 공급자는 원래의 모델 목록 그대로.
  **이 PC에서 확인**: 연결 시험 → 띠·칩에 정식 이름이 뜸, sonnet을 고르면 저장되고 띠가 바뀜. 같은 PC에서도 앱을 켠 환경에 따라 기본 모델이 다르게 나왔다(터미널 fable · 미리보기 haiku) — 그래서 보여 주는 것이 뜻이 있다.
  **고른 별명으로 실제 답이 그 모델에서 오는지는 확인 전**(sonnet을 고른 뒤 시험까지는 안 했다). tests/test_aistatus.py.
- **아이템 목록 = 나온 아이템의 상태와 자리**(사용자: 배치도 옆 목록을 보내며 "여기는 멈춘 장비를 보여주지 말고 나온 아이템의 상태와 위치를 따라가게"):
  원인 = 설계를 구간(모듈)으로 나눈 뒤로 아이템이 줄을 넘을 때마다 새 번호가 생겼고, 줄이 만들어 보이는 가짜 아이템(synthetic '본'·'병N')까지 섞여 목록이 줄·설비 목록처럼 보였다.
  `itemtrack.Tracker`: **앞 줄의 마지막 센서 = 다음 줄의 첫 센서**면 새 아이템을 만들지 않고 같은 아이템을 넘긴다(`feeds_into`·`_handoff` — 줄을 처리하는 순서와 상관없이, `handed`로 같은 도착을 두 번 세지 않음).
  뒤에 이어지는 줄이 있는 줄의 끝은 '완료'가 아니다(`has_next`). view에 `state`(moving 가는 중 · stopped 서 있음 · waiting 다음 구간을 기다림 · done) · `path`(지나온 구간 이름) · `pos`.
  화면 `qaItemListPaint`: 번호(나온 순서)대로 제자리 — 상태 한 마디 + "A → B 사이" + 지금 구간 이름 + 그 구간에서 얼마나 왔는지 막대, 서 있는 것은 빨강(맨 위로 올리지 않는다), synthetic은 넣지 않는다(멈춘 줄은 상황판이).
  start_when으로 시작하는 줄(센서 없이 조건으로)과 시작 센서가 앞 줄의 끝 센서와 다른 줄은 여전히 새 번호가 된다. tests/test_itemtrack.py(세 줄을 건너도 번호 하나). **실제 공장에서 번호가 이어지는지는 확인 전**(가짜 센서 순서 · 미리보기의 가짜 목록만).
- **배치도의 설비를 QA 채팅에 언급**(사용자: "배치도에서 설비를 선택해서 우클릭으로 qa 채팅창에 쉽게 언급하게 링크로 보낼 수 있게"): `web/mention.js` —
  Factory IO 화면 창의 배치도에서 설비 우클릭 → `mapMenu`의 **[QA 채팅에 언급 — 이름]**(고른 설비(`QA.queue`)가 여럿이면 [고른 설비 N개를 QA 채팅에 언급]도) → `mentionAdd`가 입력칸 커서 자리에 `@[이름]`을 넣고
  입력칸 위 `#tutorMentions`에 칩(누르면 배치도가 그 설비로 `mentionGo`, ✕는 글에서도 뺌). 이름 = 구역(group·태그의 "구역 |") → 태그 이름 → prefab(`mentionLabel`), 같은 이름의 다른 설비는 `#번호`.
  보낼 때 `qaAgentAsk`가 `mentionDetail(goal)` = 글에 남은 언급마다 "종류 · 자리 (x, z) · 장치: X25 이름, Y52 이름"을 글 끝에 붙인다(기록에는 사용자가 쓴 글만). 기록의 '나' 줄에서는 `@[이름]`이 링크(`mentionLinks`).
  한 번 언급한 설비는 세션 동안 기억(`MENTION.reg`)해 대기에 올린 글이 나중에 가도 풀린다. 미리보기에서 가짜 배치로 메뉴 → 칩 → 붙는 글 → 링크 → 빼기를 확인.
  **실제 배치도에서 우클릭해 AI에게 가는 것은 확인 전.** 설계가 없는 프로젝트의 예전 질문 길(tutor_start)에는 붙지 않는다.
- **장면을 열면 위 카메라부터**(사용자: "factoryio파일 로드 할때 설비 위에 카메라부터 생성 하고 시작해 그냥"): `Api._ensure_top_cams(path)` = 그 장면에 `TOP …` 카메라가 하나도 없으면 묻지 않고
  제어 태그 잇기 + `add_top_cameras`(설계가 있으면 구간 카메라도, 백업) → 넣은 수. 부르는 곳: `scene_info(path, cams=True)`(사용자가 그 파일을 **골라 열었을 때** — 열기 창에서 .factoryio · [다른 파일…] · 장면 목록에서 고름;
  공정 설계 창이 뜨며 목록의 첫 장면을 그냥 보여 줄 때는 건드리지 않는다) · `qa_start`(만들었으면 `need_reopen` → 새로 고침). 한 세션에 같은 파일은 한 번만 시도. 화면은 넣은 수를 알림으로.
  `camTopMake`의 처음 만들기 확인 창도 없앴다(높이가 바뀌어 다시 만들 때만 묻는다). 기본 장면 Automated Warehouse의 사본으로 확인(보기만 0 · 골라 열기 4대 + 백업 · 다시 0 · 태그 그대로), tests/test_fioview.py.
  **이렇게 넣은 카메라가 든 장면을 Factory IO가 여는 것은 예전에 확인한 방식 그대로지만 이번에 다시 열어 보지는 않았다.**
- `triggers.py` + `web/trig.js` — **움직이는 조건**(2026-11-24, 사용자: "어떤 센서나 어떤 스위치 어떤 트리거에 의해 움직일지 자동적으로 판단해서 공장을 돌아가게 만드는 게 기본이고, 유저에게도 … 직관적으로 알게 해 주고, 수정할 수도 있게"):
  설비 설정 창의 **첫 탭**(`EQ.tab` 기본 "trig"). `triggers.table(norm, layout)` = 출력이 있는 설비마다 출력별 '켜지는 길'(`ways`: always · cont · rule · feed · idle · run = 이어진 단계 k1~k2 —
  **켜는 것 = 앞 단계의 until(첫 단계면 줄의 시작), 끄는 것 = 마지막 단계의 until**) + 그 조건의 설계 자리 `path`. 화면: 설비 카드에 출력마다 [줄 · 단계] 켜짐 조건 → 꺼짐 조건(장치 칩은 지금 값), ✎ = 그 자리에서
  센서 켜지면/꺼지면/시간으로 바꿈(`Api.trigger_set(path, simple)` → `_design_commit`; 줄의 start는 '켜지면'만, 값 비교·여러 조건은 AI에게). 설계가 안 쓰는 설비(`unused`)는 점선 카드 +
  [곁의 센서로 자동으로 정하기](`Api.trigger_auto` = `routines.defaults` → 루틴 줄; 종류를 아는 설비만) · [AI에게 정하게](`qaAgentAsk`). AI 도구 `gxw_triggers`(목록 · only_unused · path로 바꾸기 · auto).
  탱크 공장에서 읽어 봄: 설비 42대 가운데 안 쓰는 것 5대 — **분류 스톱블레이드 · 육군형/해병형 분류기(PivotArmSorter)가 설계에 없다**(분류가 안 되고 있다 — 아직 안 넣음).
  **확인 전**: 화면의 ✎ 적용 · 자동으로 정하기를 실제 프로젝트에서 눌러 본 것(미리보기는 실제 설계를 읽어 탭이 뜨는 것만 봄).
- `pace.py` — **투입 속도 맞추기**(사용자: "cnc 작동시간이나 컨베이어 길이·속도 등을 고려해서 컨베이어 위에 여러 아이템이 뭉쳐 있지 않는 타이밍을 알아서 찾아서 emitter의 배출 주기와 빈도를 알아서",
  "아이템끼리 뭉치거나 부딪히면 뭔가 잘못됐으니 컨베이어가 이유 없이 멈추지 않는지 확인해서 고치라고"): 뭉침의 원인 = 원료가 병목보다 빨리 나와 앞 구간들이 '다음 구간이 빌 때까지'(D200~ 비교 = gate) 서는 것.
  `Meter`(qa_state가 부를 때마다 줄의 k·wait를 먹임 — 한 바퀴 · 일한 시간 = 한 바퀴 − gate · gate 비율) · `estimate`(돌리기 전: 시간 단계 + 센서 사이 거리 ÷ (벨트 0.6 · 롤러 0.45 m/s × 배속) + 가공기 6초) ·
  `plan` = 병목(두 바퀴 넘게 잰 구간, 없으면 어림) × 배속 × `MARGIN` 1.15 → **원료 Emitter(부품을 내고 UpTo 0 — 빈 팔레트 Emitter는 뺀다) 전부를 같은 간격으로**(조립은 1:1). need = 지금이 그 0.9배보다 빠름(또는 잰 값보다 1.6배 넘게 느리고 뭉침 없음).
  `Api.pace_info`·`pace_apply(interval)`(장면 파일에 넣음 → 화면이 새로 고침), `qa_state.pace`(5초마다). 화면: '움직이는 조건' 탭 맨 위 카드(왜 · 구간마다 잰 시간 표 · 간격 칸 · [맞추고 다시 열기]),
  **QA 중 스스로**(`qaPaceAuto` — 잰 값으로 너무 빠를 때만, QA 한 번에 2번까지, `gx_pace_auto` 끄면 안 함). AI 도구 `gxw_pace`(바로 답 · apply). PLAYBOOK 5-1·5-1b.
  **탱크 공장에서 실제로**: Emitter 둘이 8~10(장면 초 = 실제 2초)이었고 병목(창고 인입·팔레트·엘리베이터)은 24.6초 → 검사·분류가 한 바퀴 23.6초 가운데 20초를 기다리며 서 있었다 → 114(실제 28.5초)로.
  start_outs에 둔 Emitter도 간격이 0단계 대기보다 짧으면 그동안 여러 개를 낸다 — 간격이 한 바퀴보다 길어야 하나씩이다.
- **설비 설정 창의 적용 단추는 하나**(2026-11-24, 사용자: "적용은 저 전체 창에 하나만", "루틴 적용이랑 아래에 적용이랑 차이가 뭔데. 하나만 넣으라고"): 분류 카드의 [적용]·[자세히 설정]의 [루틴 적용]을 없애고
  창 아래 `[data-soapplyall]`(items.js `sortDirtyCards`·`sortApplyAll` — 카드의 처음 값 `data-base`와 견줌, 펼친 루틴 칸은 equip.js `eqRtDirty`·`eqRtApply`; 둘 다 고쳤으면 루틴이 먼저). [루틴 끄기]는 표시만(`box.dataset.off`), 아직 없는 루틴은 "이 동작을 넣기" 체크(`[data-rtuse]`).
  값 체크를 모두 해제 = `routines.NEVER`(움직이지 않음 — `sortcfg.cond_of`). 적용 뒤 `sortOpen`은 스크롤·펼친 칸을 지키고 카드에 "✔ 방금 적용함"(`SORT.applied`). **새 적용 단추를 카드마다 만들지 말 것.**
- **설비 설정 창 = 묶음 넷 + 공정 복사**(2026-11-26, 사용자: "설비 설정 메뉴들 너무 난잡하고 가독성도 떨어지고 … uiux랑 기능 카테고리 통합해서 필요한 주요기능 위주로 정리"): equip.js `EQ_GROUPS` —
  위 탭 [동작 조건(trig)] [분류(sort · multi)] [창고(stk)] [Factory IO(pace · scene · align)] + 오른쪽 작은 [공정 복사(tpl)], 묶음 안은 작은 탭 `.eq-seg`(묶음마다 마지막 것 기억 `EQ.last`). 탭 열쇠는 예전 그대로.
  투입 속도는 trig 맨 위에서 Factory IO 묶음의 `pace` 탭으로(`eqPaceRender`) — 맞출 것이 있으면 trig에 한 줄 알림. '동작 조건' 목록은 설비마다 **접힌 한 줄**(`details.tg-row` — 출력 점 · 이름 · 종류 · 한 마디 `trgSumText`, 펼친 것은 `TRG.open`에 기억),
  거르기 칩 `[data-trgf]`(전체 · 움직이지 않음 · 종류별) · [모두 펼치기/접기]. 같이: app.css의 `var(--live)`는 없는 토큰이었다(켜진 점이 안 보였다) → `--ok`. 미리보기에서 가짜 Api로 확인 — **실제 프로젝트의 창으로는 확인 전.**
  **이 창에 새 기능을 넣을 때는 위 탭을 늘리지 말고 맞는 묶음의 작은 탭으로.**
  **동작 조건 = 배치도**(같은 날, 접힌 목록을 보고 사용자: "이렇게 나열하면 너무 직관적이지 못하잖아 차라리 배치도 구조를 활용해서"): trig.js `trgMapView` — 왼쪽 배치도(`TRG.map` = LayoutMap 하나 더, svg `.tg-map`은 떼어 두었다가 창을 다시 그릴 때 도로 붙임;
  `Api.project_layout`의 배치, 카메라는 뺌) · 오른쪽 `.tg-side`. 색(`trgMapPaint`): 조건 있는 설비 = 파란 테 · 설계가 안 쓰는 설비 = 빨간 점선 · 지금 켜짐 = 초록 · 센서 = 동그라미 · 찾기/칩에 안 맞는 것은 흐리게.
  설비를 누르면(`trgPick`) 오른쪽에 출력마다 켜짐 → 꺼짐 조건(✎ 그대로) + 배치도에 그 설비를 켜고 끄는 센서의 보라 고리 '켬'/'끔'(`trgWayDevs` → setFocus), **센서를 누르면 그 센서가 움직이는 설비 목록**(`trgUsers`).
  아무것도 안 골랐으면 설비 목록(움직이지 않는 것 먼저, 누르면 배치도가 그리로). 창은 `eq-wide`(1500px · 92vh). [목록으로 보기] = 예전 접힌 목록(`gx_trig_view` "list"), 배치가 없으면 목록.
  미리보기에서 가짜 배치·진짜 마우스 클릭으로 확인 — **실제 Twin-Cell 배치(설비 128대)에서 겹침·읽기 쉬움은 확인 전.**
  **분류 · 설비마다도 배치도**(같은 날, 사용자: "여기도 배치도 구도 활용해서"): equip.js `eqSortMap`(eqShow가 sort 탭에서 부름) — sortOpen이 그린 카드는 **그대로 두고 자리만 옮긴다**(달라진 카드 세기·[적용] 하나가 숨은 카드도 읽는다):
  왼쪽 배치도(`SORTM.map`) · 오른쪽에 고른 설비의 카드 하나(`.so-cur`), 안 골랐으면 분류 설비 목록 `.so-index`(바꿈 · ✔ 적용함 표시). 분류 설비 = 파란 테(설계가 안 쓰면 빨간 점선) ·
  고른 설비의 후보 센서 = 굵은 테 · 지금 기준 센서 = 보라 고리 '기준'. **후보 센서를 배치도에서 누르면 그 카드의 센서 고르기가 바뀐다**(`eqSortMapPick` → select에 change). 배치가 없으면 예전 카드 목록.
  잡은 것: 센서 select는 change 처리 중에 카드가 조건 칸을 다시 그려 떼어진다 → 그 뒤의 처리기는 `closest`로 못 찾는다(`hasAttribute("data-sodev")`로 받음 — 예전에도 센서를 바꾼 직후 '바꾼 N곳'이 안 올라갔다).
  미리보기에서 가짜 배치로 확인(설비 누르기 · 센서 눌러 바꾸기 · 바꾼 1곳 적용 · 목록). **실제 프로젝트에서 [자세히 설정]이 좁은 오른쪽 칸에 잘 들어가는지는 확인 전.**
- **아이템 목록의 헛것**(사용자: "배출된 아이템을 왜 리스트에 표기해놓고 멈춤 상태라고"): 추적기 스레드가 줄마다의 단계 레지스터(D200+20q)도 읽어 `feed`의 `_steps`로 —
  줄이 한 바퀴를 끝내고 0단계로 돌아가면 그 줄에 남은 아이템은 끝(`left`) · 쉬는 줄의 (시작 센서가 아닌) 센서는 아이템을 만들지 않음(검사 줄과 불량 배출 줄이 같은 센서를 본다) · 시작 센서에 닿았는데 그 줄이 3초 안에 안 움직이면 지움.
  배치도 줄의 [아이템 숨기기] `[data-mapitems]`(`gx_map_items`). **실제 공장에서 확인 전.**
- **카메라 촘촘히 + 끄는 동안 이어서**(사용자: "카메라 좀 설비랑 흐름 맞춰서 더 많이 깔아라 … 마우스로 더 자연스럽게"): `add_top_cameras`가 설비 둘레 1.6 m 안을 2 m 격자로 `TOP F###`(위 카메라 합쳐 `TOP_MAX` 110대까지 —
  탱크 공장 사본: 61대(격자 40), 장면의 카메라 모두 128대). 배치도 줄의 [카메라 촘촘히] `#fvCamDense`(묻지 않고 깔고 새로 고침, `QA.installed`로 열림 확인). 그림을 끄는 동안 60px마다 `camKeyMove`(위 카메라끼리).
  **카메라 128대가 든 장면을 Factory IO가 여는지는 확인 전**(공장이 도는 중이라 다시 열어 보지 않았다).
- **하는 중인 AI가 피드백을 바로 읽는다**(2026-11-24, 사용자: "유저 피드백을 곧바로 읽게" → 끊지 않고 다음 동작 사이에): AI가 도는 동안 보낸 글은 `Api.qa_agent_note(text, images)` → `_agent_notes` →
  **AI가 다음에 부르는 도구의 답 끝에 붙는다**(`McpServer._user_note` → `Api.agent_note_text` — "[사용자가 방금 보낸 피드백 …]", 한 번만; 그림은 `_user_imgs`에 더해 gxw_user_images 번호로). 구독 CLI·API 키 AI 모두 같은 길.
  gxw_watch·gxw_takt는 피드백이 오면 일찍 돌아온다(`_note_waiting`). PLAYBOOK "[일하는 중에 온 피드백]"(같은 방향이면 근거로 · 다르면 안전한 데까지 하고 바꿈 · 물은 것이면 답하고 계속).
  화면: 대기 줄에 "전달됨 · 곧 읽음" → `qa_agent_poll`의 `notes_read` → 줄에서 빠져 기록에 "나 (하는 중에 보냄 · AI가 읽음)". AI가 읽기 전에 끝나면 예전처럼 끝난 뒤 이어서 시킨다.
  기록 창 위 띠 `#qaAgentNow`(지금 하는 일 `AGENT_DOING` · 단계 살펴보기›고치기›다시 돌리기›확인 · 시킨 일) · 기록 창은 맨 아래에 붙어 있으면 새 글을 따라 내려감(`qaLogPin`).
  **실제 AI가 도는 중에 피드백을 받아 방향을 바꾸는 것은 확인 전**(시험: 도구 답에 한 번 붙는 것 · 미리보기: 전달됨 → 읽음 표시).
- `fioembed.py` + `web/embed.js` — **Factory IO의 진짜 창을 앱의 화면 자리에 붙인다**(2026-11-25, 사용자: "factory io 화면 프레임을 좀 더 높여주고, factory io 화면에서 하듯이 마우스로 카메라 컨트롤"):
  이 PC에서 잰 것: 창 찍기(PrintWindow)가 한 장에 70 ms(2560×1369 창 · 작은 창 960×540이어도 38 ms) → 영상은 초당 11~25장이 한계 · **밖에서 보낸 마우스 메시지(PostMessage)는 Factory IO가 안 받는다**
  (같은 간격의 가만히 둔 화면과 차이 없음 — 처음에 바뀐 것처럼 보인 것은 앱의 카메라 따라가기였다) · **진짜 입력(SendInput)은 먹는다**(오른쪽 끌기 = 돌리기 · 가운데 끌기 = 옮기기 · 휠 = 확대, 가만히 0.4 ↔ 조작 30~47).
  그래서 Factory IO 창의 테두리·제목을 떼고(WS_POPUP) 줄여 화면의 `.fv-body` 네모 위에 올려 둔다 — 프레임은 Factory IO 그대로(60), 마우스·키보드(WASD)도 Factory IO가 직접.
  부모·주인 창으로 묶지 않는다(앱이 죽으면 Factory IO 창도 사라진다) → `Embed` 스레드가 0.08초마다 자리와 위아래 차례만: Factory IO를 늘 앱 창 바로 위에(다른 프로그램이 앞이면 같이 그 뒤에), Factory IO를 누르고 조작하는 동안은 앱을 그 바로 뒤에.
  화면 `embTick`(0.15초): 네모를 재서 `Api.fio_embed(rect 장치 픽셀)` — 창(dialog)·메뉴가 열렸거나 다른 것이 그 네모를 덮으면(가운데·네 귀퉁이 `elementFromPoint`) null → Factory IO를 앱 뒤로 숨기고 그동안은 예전 영상.
  끄기 = 화면 창 머리의 **[진짜 화면]** `#fvEmbedBtn`(`gx_fio_embed` = "0", 기본 켬) → `fio_embed_off` → 원래 모양. 되돌릴 때는 **SW_SHOWNOACTIVATE(보통 크기) 뒤 SW_MAXIMIZE**(모양만 되돌리고 최대화만 부르면 작은 채 남는다 — 실제로 겪음).
  붙이기 전 모양은 `data/fio_embed.json` → 앱이 갑자기 꺼지면 다음에 켤 때 `fioembed.recover`가 되돌린다(확인: 강제 종료 → 다시 켜기 → 테두리·최대화 복구). Factory IO가 전체 화면(테두리 없는 창)이면 붙이지 않는다.
  **이 PC에서 확인**: 붙이기 · 끄기 · 다시 켜기 · 창이 열리면 숨고 닫히면 돌아옴 · 앱이 다른 프로그램 뒤에 있어도 같이 붙어 있음. **사용자가 직접 마우스로 돌려 본 것은 아님**(창이 진짜 창이니 될 것). 붙어 있는 동안 그림 위의 앱 기능(눌러서 아이템 짚기 `qaVideoClick` · 끌어서 저장 카메라 넘기기)은 안 먹는다(진짜 창이 덮는다) — 그 기능이 필요하면 [진짜 화면]을 끈다.
  AI 도구 **gxw_camera_mouse**(`fioview.mouse_gesture` — 진짜 마우스로 rotate·pan·zoom 뒤 화면을 찍어 줌; 잠깐 Factory IO를 맨 위로 올리고 커서를 옮겼다 되돌린다 · 민감해서 dx 20~60부터). 영상의 목표 `fiostream.FPS` 30. gxw_app_view `open: fio|dock|embed_on|embed_off`. tests/test_embed.py.
- **Factory IO가 다시 열리면 스스로 다시 붙는다**(2026-12-01, 사용자: "또 안 붙었다" — 새로 고침·장면 다시 열기 뒤 새 창(0x14cf0000 최대화 보통 창)이 앱을 덮고, [진짜 화면]을 껐다 켜야 붙었다):
  `Embed._stale`(0.08초 고리마다) = 창이 닫힘 · 같은 창인데 테두리·두꺼운 틀이 되살아남(Unity가 로딩 뒤 모양을 되돌림) · 다른 프로세스 · (1초마다) 숨음 · 같은 Factory IO의 더 큰 테두리 있는 창이 따로 생김 → `_drop`(되돌리지 않고 놓음) → 다시 찾아 붙임.
  예전에 붙였던 것과 다른 창은 `SETTLE` 2초 지켜본 뒤 붙이고, 저장 모양(data/fio_embed.json)은 새 창 기준. `fiorefresh.Refresh.run`이 끝날 때 `api._fio_pid_at = 0`(기억한 pid 버림) + `_embed.reattach()`.
  tests/test_embedreattach.py(가짜 user32 — 창 바뀜 · 모양 되돌림 · 숨은 로딩 창 · 알림).
  **그래도 안 붙었다(같은 날 05:33 — 장면 다시 열기 뒤 14초+)**: data/fio_embed.json에 새 창이 적혀 있는데 창은 테두리 그대로 = 상태 파일을 쓴 직후 SetWindowLong에서 고리가 멈춘 것으로 본다(장면을 여는 Unity 주 스레드가 메시지를 안 받으면 다른 프로세스 창의 모양 바꾸기는 그때까지 기다린다 — 코드로 본 추정).
  → 붙이기 전 `_responsive`(SendMessageTimeout WM_NULL 300 ms, SMTO_ABORTIFHUNG)가 답할 때까지 기다림 · Factory IO 창의 SetWindowPos는 모두 SWP_ASYNCWINDOWPOS · 되돌리기도 응답 없으면 건너뜀 ·
  고리가 5초 넘게 못 돌면 `Api.fio_embed`가 버리고 새 Embed(`stuck`·`abandon`) · 멈춘 Embed가 테두리를 뗀 창은 상태 파일로 알아봐 Alt+Enter 없이 이어받음 · data/app.log에 'embed: …'(붙임 · 놓음 · 응답 없음 기다림 · 알림 · 고리 오류 · 새 Embed로 바꿈).
  **세 번째(14:47)**: 진짜 원인은 `_fio_scene_reset`의 press()가 단추를 못 누르면 `fio_embed_off`로 Embed를 없애고 다시 붙이기를 화면에 맡긴 것 — embed.js는 네모가 바뀔 때만 다시 불렀다.
  → 지휘가 press()에서 rect를 기억해 finally에서 `fio_embed(rect)` · embed.js는 네모가 같아도 붙어 있으면 2초 · 못 붙었으면 1.5초마다 fio_embed를 부르고(앞 호출이 8초 넘게 안 오면 다시) ·
  `Embed.stuck()` = 이유(꺼짐 · 스레드 끝남 · 5초 넘게 못 돎) → Api.fio_embed가 새로 띄움 · Factory IO 창에 하는 ShowWindow는 ShowWindowAsync · 'embed:' 로그에 고리 시작/끝 · 끔. tests/test_embedreattach.py 10개.
  **실제 앱에서는 앱을 다시 켠 뒤부터 — 확인 전.**
- **래더 만들기 창에도 진짜 화면**(2026-11-25, 사용자: "레더 생성 부분 화면도 qa처럼 factory io 앱 자체를 이식한 상태가 되게"): embed.js `embTarget` — `#sceneDlg`가 열려 있고 다른 창이 없으면 그 창의 `.sc-view`가 붙일 자리
  (그 밖의 dialog가 열려 있으면 숨김, 예전처럼 Factory IO 화면 창 `.fv-body`는 창이 하나도 없을 때). 붙어 있는 동안 `body.sc-embedded` — `scLiveTick`이 찍기를 멈추고, 화면 칸을 52%로 키우고 저장 카메라 고르기·만들기를 숨긴다.
  미리보기에서 가짜 fio_embed로 확인(열면 그 칸의 네모를 보냄 · 다른 창이 뜨면 null · 닫으면 null). **실제 앱에서 붙는 모습은 확인 전.**
  주의: **미리보기에서 pywebview.api에 대입해도 가짜로 안 바뀐다**(api가 매번 새로 만들어지는 Proxy) — `window.pywebview = {api: new Proxy(…)}`로 통째로 바꿀 것. 안 그러면 미리보기의 Api가 진짜 Factory IO 창에 fio_embed를 부른다.
  **Factory IO가 전체 화면(테두리 없는 1920×1080)이면 붙지 않았다**(사용자: "앱 자체를 이식했으면 마우스 컨트롤도 자유롭게 해줘야" — 찍은 영상만 보였다) →
  `fioembed.Embed._attach`가 **Alt+Enter를 한 번** 진짜 키로 눌러 창 모드로 바꾼 뒤 붙인다(`fioview.send_key(…, mods=(0x12,))` — 이 PC에서 확인: 누르자 곧바로 창 모드가 되고 켜져 있던 앱이 래더 만들기 창에 붙임),
  `saved.full`이면 뗄 때 다시 Alt+Enter로 전체 화면. 토글이라 Embed 하나에 한 번만 누른다.
  **확인·알림 창(confirm·alert·prompt)이 진짜 창에 가려 잘렸다**(사용자: "메시지가 잘려 보이잖아" → 숨기는 안에 "factoryio 창을 앱 뒤로 숨기면 화면이 안 나오잖아"):
  embed.js가 세 함수를 감싸 `embDodge` — 띄우기 직전에 메시지 자리(앱 위쪽 가운데 ±250 px, 높이 = 150 + 줄 수 × 21)와 겹치면 Factory IO 창의 **위쪽만 그 아래로 내린 네모**를 보내고 0.18초 기다린 뒤 띄운다
  (pywebview의 api 호출은 postMessage로 바로 나가 confirm이 막아도 파이썬이 받는다), 닫히면 원래 자리로. 남는 높이가 120 px 미만일 때만 잠깐 뒤로. **실제 앱에서 메시지 창으로 확인 전.**
- `web/scenelayout.js` — **래더 만들기 창 오른쪽을 흐름 위주로**(2026-11-25, 사용자: "레더 생성 단계도 좀 직관적으로 버튼 정리, 흐름 위주로 레더를 생성·조정할 수 있도록 메뉴를 정리"): 켤 때 요소를 옮긴다(id·처리기 그대로 — qacompose.js와 같은 방식).
  맨 위(붙박이) = 장면 파일 + 걸음 띠 `[data-scxstep]`(① 흐름 잡기 → ② 흐름 고치기 → ③ 래더 만들기 → ④ 열고 QA — 설계·결과로 지금 걸음을 칠함, 누르면 그 자리로) + 탭 `[data-scxtab]`
  흐름(자동으로 잡기 · 앱이 잡은 흐름 `#scAutoWhy` · 말로 고치기 `.sc-fix`(파랑 상자) · 접힌 'AI로 만들 때 덧붙일 말' `#scGoal` · 접힌 설명) / 단계 `#scSpec`(N줄·단계 수) / 분기·옮기는 설비 `#scBranches` / 입출력 / 만든 래더 `#scResult`(보이게 되면 저절로 이 탭).
  아래 줄 = [③ 래더 만들기: AI로 채워서 만들기 · 설계 그대로 만들기] [④ 프로젝트로 열고 QA 시작 · 열기만] · 닫기. `#scSpecBox` details는 없어졌다. 탭은 `gx_sc_tab`.
  미리보기에서 탱크 공장 장면으로 탭·걸음 띠·단계 탭 확인. **실제 앱에서는 다시 읽은 뒤 확인 전**(그때 AI가 래더를 쓰는 중이었다).
- **지금 화면을 단추 하나로 AI 채팅에**(2026-11-25, 사용자: "유저가 화면을 조정해서 버튼을 누르면 그 화면이 곧바로 ai qa채팅창 입력창으로 … 윈도우 스크린샷 기능을 안 써도 되게"):
  Factory IO 화면 창의 **[📷 이 화면을 AI에게]** `#fvShotBtn`(영상 바로 위 줄 `.fv-hint`의 오른쪽 — 사용자: "factory io 화면 주변에 있는 게 맞다") → paste.js `shotFromFio` = `Api.fio_view(1600)`(진짜 화면으로 붙어 있어도 그 창을 그대로 찍는다)의 그림을 `SHOTS.list`에 → 해설 패널을 열고 입력칸에 커서.
  4장까지 이어 붙임(구도를 바꿔 가며), 그 뒤는 붙여넣은 그림과 같은 길(`qaAgentAsk`의 images → gxw_user_images). gxw_app_view `open: shot`. **이 PC에서 확인**: Twin-Cell 화면에서 두 번 → 입력칸 위에 그 화면 두 장.
  실제 AI에게 보내 답을 받는 것까지는 안 해 봄(그 길은 붙여넣기와 같다).
- **래더 좁게 보기**(2026-11-25, 사용자: "레더보기가 너무 넓은 공간을 차지한다. 아무것도 안 쓰여있는 긴 가로줄의 길이는 좀 줄여서"): 격자의 칸 수는 가장 넓은 회로에 맞춰져 짧은 회로는 빈 가로선이 길게 늘어났다 →
  모니터 모드의 `drawLadder`가 회로마다 마지막 접점·세로선 뒤의 칸(`usedOf`)을 짧은 토막(`TAIL` = 칸의 0.45)으로 줄이고 출력·오른쪽 모선을 바로 뒤에 붙인다(`L.geo[b]`의 used·outX·railR, 칸 자리는 `cellX(b, x)` — 커서·선택·클릭이 이것을 쓴다).
  쓰기 모드(F2)는 칸을 놓아야 해서 격자 그대로(모드를 바꾸면 다시 그린다). 끄기 = localStorage `gx_ld_compact` "0"(화면 단추는 없다). 전체 폭은 여전히 가장 넓은 회로까지.
  미리보기에서 가짜 회로(출력 3개짜리 · 접점 10개 · 비교 접점)로 그림·커서 자리를 확인. **실제 프로젝트의 래더 화면으로는 안 봄**(사용자가 QA 중이라 화면을 넘기지 않았다).
- `ladopt.py` + `web/opt.js` — **래더 최적화는 최종 저장할 때만, 옵션으로**(2026-11-25, 사용자: "사람이 짠다고 치면 훨씬 더 간소하게 짤 수 있다고 하던데" →
  "지금처럼 하고 최종 저장할 때만 … 기존에 하던 건 그대로 두고, 최적화 옵션만. 최적화 버전만 따로 돌려 볼 수 있도록" · **"지금이나 최적화 버전에나 회로 설명문이나 주석은 꼭 필요함"**):
  일하는 래더(설계에서 규칙으로 만든 것 — 모양이 일정해 AI·설비 설정이 고친다)는 그대로. `ladopt.optimize(명령 줄들, rules)` = 같은 동작의 짧은 목록, **설명문은 남긴다**(합친 회로는 설명문도 합침, 60자):
  sm400(`LD M999 / ORI M999` → `LD SM400`) · m0(단계 레지스터는 정지하면 0이라 `LD M0 / AND= D2xx K(≥1)`의 LD M0와 단계 ≥1만 모은 출력 회로 끝의 AND M0는 군더더기)
  · hoist(줄마다의 '정지하면 처음 단계로'·'단계 복사'를 처음 것 하나로 — 사이에서 그 레지스터를 건드리면 안 모음) · merge(조건이 같은 이웃 회로의 출력 모으기) · range(`LD= D K1 / OR= … K2 / OR= … K3` → `LD>= / AND<=`).
  `same(a, b)` = 두 래더를 같은 무작위 입력으로 시뮬레이터 1,500스캔 — 모든 비트·워드가 같은지. `safe` = 다르면 규칙을 하나씩 빼 같은 것만(틀린 래더는 내지 않는다).
  Twin-Cell에서 잰 것: **16,085 → 14,105 스텝(논리 4,259 → 3,399, −20% · 설명문 547 → 487개)**, 계산 12초. 스텝의 73%가 설명문이라(사용자가 꼭 필요하다고 함) 전체로는 12%만 준다 — 설명문 줄이기는 하지 않는다.
  API `opt_info`(뒤에서 계산) · `opt_try(on)`(최적화 판을 PLC에 넣어 돌려 봄 ↔ 원래 판 — 편집본·설계는 안 바뀜, 다른 길로 프로그램이 바뀌면 `_swap_program`이 끝냄) · `export_file(fmt, opt)`·`export_gxw(…, opt)`(`_export_ins` — 본 파일이 SM400을 못 쓰면 그 규칙만 빼고).
  화면: ⑤ 완성의 저장 단추 아래 `#dnOpt` — [☐ 저장할 때 래더 최적화](`gx_save_opt`) · 전후 스텝·검사 결과 · [최적화 판으로 돌려 보기]/[원래 판으로 돌아가기]. AI 도구 `gxw_ladder_opt`. tests/test_ladopt.py.
  **이 PC에서 확인**: 최적화 판으로 실제 공장 2분(줄들이 넘어가고 완료 5 → 12 → 19, 경고 없음) → 원래 판으로 돌아와도 계속 돎 · 최적화 판이 기본 본 파일(train_Q2_3.gxw)로 .gxw에 써지는지 검사 통과.
  **확인 전**: 최적화해 저장한 .gxw를 GX Works2에서 여는 것 · 화면의 체크·단추를 실제 앱에서 눌러 본 것(미리보기로 모양만).
- `stacker.py` + `web/stackerui.js` — **창고 칸 번호 · 칸 표가 기본**(2026-11-25, 사용자: "stacker(warehouse)는 기본적으로 적재 slot마다 번호가 부여되는 것을 기본으로 … AI가 적재 출하를 수월하게, 유저도 조건 부여를 수월하고 자세하게. 필요하면 AI 도구를 추가로"):
  설명서(Stations — Stacker Crane and Rack, 이 세션에서 읽음): Target Position = 칸 1~54 · 0 = 그 자리 멈춤 · 54 초과 = 쉬는 자리(55) · 랙은 한 칸 깊이, 양쪽에서 넣기. **칸 번호가 실제 어느 자리인지는 설명서에 없다** —
  기본 9열 × 6단 · 1 = 입고 쪽 첫 열 맨 아래 · 가로 먼저(설정 cols·rows·order, 화면으로 확인 전). 설계 `stackers[{name, target, cols, rows, order, zones[{name, slots '1-27', when}], store{line, lock, put, code|code_from}, retrieve{line, lock, take, order oldest|first|last, match}}]`
  (line = 줄 번호 0 = 본 흐름 · n = lines[n-1]). PLC 칸 표(크레인 s마다 D1000+200s): +1~54 넣은 값(0 = 빔) · +101~154 넣은 차례 · +60 넣을 칸 · +61 넣는 중인 칸 · +62 꺼낼 칸 · +63 꺼내는 중인 칸 · +64 찬 칸 수 · +65 차례 세기 · +70+z 구역의 빈 칸.
  래더(`stacker.build_il`, flowgen이 아날로그 출력 앞에 넣음): 구역마다 가장 낮은 빈 칸 → 위 구역이 이기는 넣을 칸 · 꺼낼 칸(오래된 것 = 차례 최소 / 번호 작은·큰 것, 넣은 값 조건) · lock 단계에 들어서면 잠그고 put/take 단계에 들어서면 칸에 적기/비우기 —
  **색인(Z) 없이 칸마다 비교 회로를 펼친다**(시뮬레이터 · .gxw · pymodbus가 다 읽게). 줄의 sets에 `from`(레지스터 → MOV) 추가. `_INTERNAL`에 D1000~D1799.
  Api `stacker_info` · `stacker_set(target, cfg, convert)`(convert = 넣기/꺼내기 줄의 크레인 칸 값(고정 · add_done)을 잠근 칸으로) · `stacker_slots(target, op occupy|clear|clear_all, slots, code)` · 칸 표를 `data/stackers/<장면>.json`에(3초마다 바뀌면, 앱을 다시 켜면 PLC가 비었을 때 되살림) · `qa_restart`가 Factory IO를 리셋했으면 비움.
  AI 도구 **gxw_stacker**(목록 · set · slots/op) + PLAYBOOK. 화면: 설비 설정 창 [창고 칸] 탭 — 칸 격자(단·열, 찬 칸 = 넣은 값, 다음 넣을 칸 초록 점선 · 다음 꺼낼 칸 빨강 점선 · 넣는 중▲ · 꺼내는 중▼ · 구역 색, 누르면 [찬 것으로 표시]/[비우기] = 칸 표만 바로)
  · 칸 설정(이름 · 열 · 단 · 번호 순서 · 구역(이름 · 칸 · 늘/짝수/홀수/비교 · ↑ · ✕ · 순서 경고) · 넣기/꺼내기 줄·단계·값·차례 · 줄 값 바꾸기 체크) · 탭 아래 [적용] 하나. tests/test_stacker.py(시뮬레이터: 구역 · 넘침 · 오래된 것 꺼내기 · 어림).
  **Twin-Cell에 넣고 실제로 돌려 봄**: 크레인 1(D100, 줄 15 lock 6 put 10) · 크레인 2(D116, 줄 17 넣기 · 줄 23 꺼내기 lock 1 take 5, 줄 23 start_when D1262 <> 0) — 5분 동안 크레인 1이 1~6번 칸을 차례로 채우고, 크레인 2는 1~3 → 오래된 1번 · 2번을 꺼내고 빈 1번에 다시 넣었다.
  **꺼내기 개수 조건 `retrieve.min_count`**(2026-11-25, 사용자: "꺼내기를 3개 이상이면 꺼내는 걸로 했는데도 출고를 안 한다" — 그 사용자가 고친 칸은 `match`(칸에 **적힌 값** ≥ 3)였고 적는 값이 늘 1이라 꺼낼 칸이 영영 0이었다):
  찬 칸 수(+64)가 N보다 작으면 꺼낼 칸(+62) = 0 → 꺼내기 줄(start_when `D…62 <> 0`)이 시작하지 않는다. 라이브 두 크레인의 match는 지웠다(개수 조건은 설계의 start_when `D1064/D1264 >= 3`에 이미 있다).
  **[창고 칸] 탭을 문장으로**(사용자: "유저가 뭘 해야 어떤 효과가 나는지 알기 너무 힘들다"): 칸 격자 옆에 📥 넣기("빈 칸 가운데 번호가 가장 낮은 칸에" · 구역 나누기는 접힘) · 📤 꺼내기("찬 칸이 [N]개 이상이 되면 [먼저 넣은 것부터] 꺼냅니다" · '특정 물건만 꺼내기'(match)는 접힘)
  + **'그러면 지금은'** 줄(`[data-stkeff]` — 다음 물건은 7번 칸으로 / 아직 안 꺼냄 — 2칸 더 차면). 줄·단계·열·단·번호 순서·convert는 접힌 [고급]. 구역이 하나면 칸에 구역 색을 안 칠한다. 미리보기에서 가짜 칸 표로 확인.
  **확인 전**: 칸 번호의 실제 자리(화면으로 랙의 팔레트를 못 봄) · 크레인 2의 넣기·꺼내기 줄이 같은 Target(D116)을 쓰는 것은 예전부터 같다.
- `templates.py` + `web/tplui.js` — **공정 템플릿: 배우기 · 정한 개수만큼 입히기 · 키우기**(2026-11-25, 사용자: "재료 투여 > 가공 > 적재(입고) > 출고 … 템플릿과 센서·설비를 앱 내에 미리",
  "유저가 지정한 개수에 맞는 템플릿을 앱이 앱 내에서 학습", "같은 라인에서 입고와 출고가 동시에 … 컨베이어 방향·센서 추가·턴테이블 방향 … 템플릿 형식을 만들고 발전"):
  `learn(spec, layout, 줄들)` = 줄에 쓰인 장치 → 설비(기준 설비 = 스태커 크레인, 없으면 가장 많이 쓰인 설비)에서의 자리 rel[앞, 옆] + 태그의 원래 뜻(role, 없으면 이름 끝) `@E3:키` · 같은 템플릿의 줄 레지스터 `@L1:step` · 창고 칸 표 `@S:pick` · 밖의 레지스터 `@X:D520`(external로 알림).
  **공유 가드**: 같은 설비를 쓰는 줄끼리 start_when에 '다른 줄 0단계'를 더한다(한 줄에서 입고·출고). 방향(Into/From · Turn/Load/Unload)은 태그의 원래 뜻으로 따라온다.
  `bind(tpl, layout, anchor)` = 좌우 그대로/뒤집힘 둘 다 시험, **가까운 짝부터** 묶음(설비 차례대로 고르면 빠진 센서 자리를 옆 센서가 차지했다 — 시험으로 잡음), 못 찾은 것은 예상 자리 at[x, z].
  `instantiate` = 새 줄 번호·새 창고 칸 표 번호로. 보관 `data/templates/<id>.json`(version · history 10개 · stats.applied). 설계의 `ui.templates` = 입힌 인스턴스(base = 입힐 때의 줄 → 고쳐졌는지).
  Api `template_list`(+ 설계의 줄) · `template_learn(줄, 이름, kind, update_id)` · `template_plan(id, count, anchors)`(busy = 이미 설계가 씀) · `template_apply(id, anchors)`(busy·missing은 건너뜀) · `template_status`(changed · done · suggest).
  AI 도구 **gxw_template**(list · learn · plan · apply) + PLAYBOOK '공정 템플릿부터'. 화면: 설비 설정 창 [공정 템플릿] 탭(카드 · 개수 → 입힐 곳 보기 · 줄에서 배우기 · 입힌 곳 [템플릿에 반영] · 아래 [적용] 하나). tests/test_templates.py(돌려 놓고 뒤집힌 창고에 입히기 · 빠진 센서).
  **Twin-Cell에서 배워 봄**: 크레인 2의 적재(줄 17) + 꺼내기(줄 23) → '창고 입출고 — 도크 공유' v1(설비 14 · 공유 가드 · 칸 설정 · 밖의 레지스터 D520·D620). plan 2개: 크레인 2 14/14, 크레인 1 10/14 —
  꺼내기 줄이 출하 길(Table 2 · Dispatch 1~4 · Remover)까지 품고 있어 크레인 1에는 안 맞는다 → **창고 핵심과 출하 길은 따로 배우는 것이 맞다**. 두 크레인 모두 이미 쓰여 실제로 입히지는 않았다.
  **잘 돌던 공장을 템플릿에 맞춰 나눴다가 망가뜨렸다(2026-11-25 오후) — 되돌림**: 줄 23을 나눠 출하 줄 24(시작 X9B)를 만들었더니 **입고 팔레트가 Table 3 센서를 지날 때 출하 줄이 헛 시작**해 Table 3을 돌려 입고 길을 막았다.
  같은 때 **시간 한도 버그**: 한도가 걸린 뒤 타이머를 안 풀어, 시작 조건이 켜진 채면 줄이 매 스캔 0 ↔ k로 깜빡였다(구역 A 컨베이어가 30 ms마다 켜졌다 꺼져 팔레트가 곡선 입구에 비뚤게 끼임) → flowgen이 한도 회로에서 `RST T`(시뮬레이터로 확인), 구역 A의 한도는 설계에서 뺐다.
  나누기는 원래 18단계 줄 23으로 되돌리고 줄 24를 뺐다(줄 21도 D660으로). 칸 표·템플릿은 그대로 둔다(사용자: 필요한 것).
  **사용자: "기존에 잘 돌아가는 걸 기준으로 템플릿을 만들고 발전시키라고"** → `templates.learn`이 **줄의 단계 범위**('23:1-12')를 받는다(`parse_pick`·`_slice` — 공장의 줄은 그대로, 1단계부터 뗀 줄은 단계 레지스터도 템플릿 줄로 바꿈, 칸 설정의 단계도 당김).
  **앱 밖에서(저장된 설계 + 장면 파일) 배움**: '창고 입출고 — 도크 공유 (핵심)' v2 = 줄 17 + 줄 23의 1~12단계(크레인 · Dock 2 · 도크 센서 · Table 3, 공유 가드, 칸 설정) → **크레인 1·2 모두 4/4로 묶임** ·
  '출하 길 — Table 3 → Dispatch → Remover' v1 = 줄 23의 13~18단계(11개 — 자기 길에만 맞음). 공장에는 아무것도 바꾸지 않았다.
  같은 때 다른 세션(Gxw projector QA session)이 같은 공장을 돌리며 리셋했다 — 두 곳이 동시에 공장을 만지지 말 것. 남은 문제(그 세션 몫): 구역 A 1단계(Inbound merge → X21)에서 팔레트가 안 온다(컨베이어는 돎 — 오전 #13과 같은 자리).
  같이 고침: **gxw_design_get이 줄의 start_when·idle_outs·repeat · 단계의 limit·sort · stackers·sorts·cont_outs·hold_sets를 안 보여 줬다**(AI가 공유 가드·창고 칸 설정을 못 보고 고칠 수 있었다) → 다 보여 주고 줄마다 line 번호·step_reg도.
- **[보정 끝] 단추가 안 보였다**(2026-11-25, 사용자: "보정 끝 버튼이 대체 어디 있나", "인간이 저 버튼을 볼 수 있다고 생각하니?"): 아래 도구 줄(qacompose.js)의 단추는 `ghost`(바탕 없음)인데 보정 중에 `primary`(흰 글자)를 더해
  흰 바탕 위 흰 글자가 됐다(누를 수는 있었음) → 보정 중에는 ghost를 떼고, CSS `.qc-tools .btn.primary`는 칠함 + 노란 안내 상자 안에 큰 [✔ 보정 끝 — AI에게 알리기](`data-manualdone`). **ghost 단추에 primary를 더할 때 조심할 것.**
- **답과 요청을 번호로 짝짓기**(2026-11-25, 사용자: "요구사항과 전혀 맞지 않는 답변을 서로 매칭", "유저 요청사항도 충분히 다 보여지게 — AI 답변이 느려서 어떤 질문·요구였는지 확인이 꼭 필요"):
  예전엔 `[답]`을 가장 최근의 말에, 끝 보고를 처음 요청에 붙이고 글을 46자로 잘랐다 → 하는 중에 보낸 말에 번호(`_agent_notes`의 id)를 붙여 AI에게(`- #n 글`, `[답 #n]`으로 답하라 · 여럿이면 말마다) ·
  화면 `qaAgentLine`은 **번호로만** 짝: `[답 #n]` → #n, 번호 없는 첫 `[답]` → 처음 요청, 번호 없는 그다음은 기다리는 말이 하나일 때만 그 말(여럿이면 "어느 말인지 번호를 붙이지 않았습니다").
  끝 보고 위에 `details.al-reqs` = 이번 요청 모두(처음 요청 + #1, #2 … 글 전체, 따로 답함/답 없음). '나' 줄에 `#n` 표, 요청 글은 잘리지 않음. PLAYBOOK·tests/test_agentnote.py도 `[답 #n]`.
- **[멈추기]가 AI를 못 멈췄다**(2026-11-25, 사용자: "직접 위치 보정 하려고 멈추기 해도 'AI가 공장을 붙잡고 있습니다'"): `qaagent.Agent.halt`가 `p.kill()`만 — Windows에서 claude가 .cmd 중계로 뜨면 중계만 죽고 진짜 Claude Code는 살아서
  도구를 계속 부르고 출력 관을 붙잡아 state가 'running'에 머물렀다(위치 보정·설비 옮기기가 그것을 보고 거절). → `taskkill /PID … /T /F`(나무째) + 곧바로 state 'stopped', 띄우는 사이 멈춤도 처리.
  apiagent도 halt에서 곧바로 'stopped', 멈춘 뒤 남은 도구를 안 부름. tests/test_agentstop.py(cmd 밑 일꾼까지 멈춤 — 예전 방식은 일꾼이 계속 돎을 확인). 그때 남아 있던 AI(claude.exe)는 손으로 끝냄.
  **그다음(2026-11-26, 사용자: "직접 위치 보정 하면 알아서 멈추게 해라 유저가 일일이 두번 누르게 만들지 말고")**: `manual_fix_begin`·`layout_move_apply`는 거절하지 않고 `Api._halt_agent`로 하던 AI를 스스로 멈춘다(`halted`).
  보정 중(`MANUAL.on`)에는 화면이 AI를 다시 부르지 않는다(대기 글 `qaNotesFlush` · 진단만 하고 끝난 일 잇기). tests/test_agentstop.py. **실제 앱에서 AI가 도는 중에 눌러 본 것은 아직.**
- **붙인 그림 크게 보기가 세로로 잘렸다**(2026-11-25, 사용자: "찍어 올린 이미지를 다시 클릭했을 때 세로로 나온다 — 가로로 찍은 구도대로"): items.js `shotView`가 그림을 읽기 전에 dialog를 열어 창 폭이 빈 그림에 맞춰 정해졌고,
  그 뒤 그림이 높이에 맞춰 커지며 옆이 잘렸다(가로 스크롤) → 그림을 다 읽은 뒤(Image onload) 찍은 비율 그대로 창의 90% × 86% 안에 맞는 px 크기를 정해 열고, dialog는 `width: fit-content`.
  미리보기에서 1600×860 · 700×1200 그림 모두 비율 그대로(스크롤 없음).
- **알림이 진짜 화면에 가리지 않게**(2026-11-25, 사용자: "알림이 앱에 이식한 factory io 화면에 가려서 제대로 안 보인다"): 진짜 화면은 앱 위의 OS 창이라 HTML을 그 위에 못 그린다 →
  common.js `toastPlace` — `body.fv-embedded`면 `.fv-body` 네모를 피해 가장 넓은 빈 쪽(오른쪽·왼쪽 220 px 이상이면 그 칸 가운데 아래 · 아니면 아래·위)에, 빈 곳이 없으면 맨 위. 붙어 있지 않으면 예전처럼 아래 가운데.
  미리보기에서 왼쪽 창 · 화면 폭 전체 창 · 안 붙음 세 경우 확인. **실제 붙인 창으로는 확인 전.**
- **Factory IO 화면 창 크기 = 네 변·네 귀퉁이 끌기**(사용자: "가로세로 길이를 자유롭게"): CSS `resize`의 오른쪽 아래 귀퉁이는 진짜 화면(embed)이 덮어 못 잡았다 →
  app.js `fvResizers`가 `.fv-rz-*` 손잡이 여덟 개를 창 둘레 테두리(`#fioView` padding 0 5px 5px) 위에 둔다(.fv-body와 안 겹침 — embRect의 덮임 검사에 안 걸림), 놓으면 `fvSave`. QA에 붙어 있을 때(qa-dock)는 숨김.
- **QA 화면 칸의 비율을 기억**(사용자: "각 label의 크기를 저장해서 앱을 껐다 켜거나 다른 파일을 열어도 비율이 유지되게") — 모두 **비율**, 프로젝트와 상관없이 하나:
  해설(QA) 패널 폭 `gx_tutor_wr`(→ `--tutor-w` vw, 예전 px `gx_tutor_w`는 처음 켤 때 바꿈) · 배치도/화면 높이 `gx_fio_mapr`(→ `#fvMapBox` flex %, 예전 `gx_fio_maph`도 바꿈)
  · 배치도/아이템 목록 폭 `gx_qa_itemsr`(`web/qalayout.js`의 손잡이 `.qa-itsplit`) · 상황판/AI 기록 높이 `gx_qa_boardr`(손잡이 `.qa-bsplit`, QA 중에만 — `#tutorPane.qa-bsized`). 손잡이를 두 번 누르면 처음대로.
  미리보기에서 끌기 → 다시 읽기로 네 비율이 돌아오는 것을 확인.
- **설비 · 래더 장치 정보**(2026-11-25, 사용자: "정지되어 있는 설비나 아이템을 눌렀을 때 설비의 이름과 래더상에서 할당된 레지스터 정보 등도 직관적으로"): items.js `ladBlockHTML(equip, ladder, 제목)` = 접는 묶음 `details.lad`(`gx_lad_open`) —
  설비마다 이름·종류·구역·(지난/다음 센서) + 이어진 PLC 장치 칩(지금 ON/OFF·값) · 맡은 순서 회로: 단계 레지스터(D200+20n = k/n단계) · 완료 횟수(D210+20n) · 그 구간 단계(`next_k`)가 켜는 출력 · 넘어가는 조건의 장치 · 단계 타이머(T·TN).
  붙는 곳: 짚은 아이템 카드(`qa_item`의 `equip`·`ladder`) · QA하는 설비 카드(`ladPartEquip` + `Api.qa_ladder(q, k)`, 10초 기억) · 멈춘 줄 카드. 값은 `Api.qa_devs`로 1초마다 보이는 장치만, 칩을 누르면 래더의 그 자리로(QA 도킹이면 래더 보기로 바꿈).
  설비 이름은 링크 `.lad-go [data-ladpart]`(사용자: "설비도 링크를 둬서 누르면 해당 설비로") — 누르면 `mentionGo`(QA에서 래더를 보고 있었으면 공장 화면으로), 우클릭 = `mentionAdd`(QA 입력칸에 언급).
  미리보기에서 가짜 데이터로 모양 확인, tests/test_designfix.py(qa_ladder·qa_item·qa_devs). **실제 QA 화면에서는 확인 전.**
  (그 시험의 `qa_restart` 검사가 실패하던 것은 앱이 아니라 시험의 경주였다: 시험 설계는 시작 지점 센서가 없어 다시 돌자마자 1단계로 넘어간다 → 완료 횟수 D210이 비워졌는지로 확인하게 고침.)
- **QA 중 pymodbus 코드 = 떠 있는 창**(사용자: "qa세션에서 pymodbus 코드보기 버튼을 눌러도 아무 반응이 없다" — 코드 창이 래더 옆에 열려 QA에 붙은 Factory IO 화면 창 밑에 깔렸다):
  `web/codefloat.js` — `body.qa-dock`인 동안 `#codePane`을 body 아래로 옮겨 `position: fixed`(z 46), 머리 끌기·네 변/귀퉁이(`.cf-rz`)로 자리·크기, 창 크기의 비율로 `gx_code_float`(처음 자리 = 오른쪽 AI 기록 위).
  QA가 끝나면 `#codeSplit` 뒤 제자리로. QA 중 `codeToggle`은 `show("ladder")`를 부르지 않는다. 코드 창이 Factory IO 화면에 걸치면 embed.js `embRect`가 진짜 창을 뒤로 보낸다(안 그러면 진짜 창이 덮음).
  미리보기에서 가짜 코드로 뜨기·옮기기·다시 읽어 자리 유지·QA 끝나면 제자리를 확인. 실제 QA 화면·진짜 화면(embed)과 같이 본 것은 아님.
- **AI 보고 속 링크**(사용자: "'가공기 앞 센서'·'셀 1,2 가공기'·'줄의 원료 투입기' 같은 설비·센서, 래더의 특정 부분, 코드를 지칭하는 부분은 링크를 둬서 누르면 곧바로 확인"):
  AI는 `[[보이는 이름|대상]]`으로 쓴다(qaagent.PLAYBOOK [보고 쓰는 법] — 대상 = 장치 번호(쉼표로 여럿) · "스텝 N" · "코드 스텝 N" · 태그 이름 · "@x,z"; 번호는 대상 칸에만이라 '장치 번호 쓰지 말 것'과 맞음).
  새 AI 도구 **gxw_ref**(queries → 맞는 설비·래더 회로(생성 래더의 NOTE 설명문으로 스텝을 찾음)·바로 쓸 link) — 끝 보고 전에 부르게 지침에 적음.
  화면 `web/reflink.js`: `refLinks`(items.js `qaReportHTML`이 결론·고친 것·말 줄마다 부름 — 표시 없이 적힌 장치 번호도 프로그램·배치도에 있으면 링크) · `refGo`(설비 → QA 중이면 공장 화면으로 바꾸고 `mentionGo`,
  여럿이면 누를 때마다 다음 설비 · Shift+클릭 = 래더 / 스텝 → [래더 보기]로 바꿔 `tutorGoStep` / 코드 스텝 → 코드 창 열고 그 회로). 풀 수 없는 대상은 이름만(링크 없음).
  tests/test_reflink.py. 미리보기에서 가짜 배치·보고로 링크 모양·누르기(설비 · 다음 설비 · 스텝)를 확인. **실제 AI가 이 표시를 지켜 쓰는지는 확인 전.**
  참고: 앱이 켜져 있으면(AI 조작 창구가 8770을 잡음) tests/test_mcp.py 4개가 401로 실패한다(수정과 무관).
- **QA·요청 입력칸 정리**(사용자: "qa 입력부분이 너무 작고 정리되어 있지 않으니 보기좋고 직관적이게"): `web/qacompose.js`가 켤 때 요소를 옮긴다(id·처리기 그대로, `.qa-agent-head`는 없앰) —
  `.tutor-foot` 안: ① `.qc-status`(#qaAgentState · [자세히]) ② `.qc-card`(입력칸 — 글만큼 늘어남, 화면 높이 30%까지 · 아래 줄 `.qc-send` = 단축키 도움말 · [멈추기] · [AI에게 시키기 ↵]) ③ `.qc-tools`(직접 위치 보정 · 되돌리기 · 처음부터 다시 | 공장 전체 맡기기, 옅은 단추).
  `.qc-only`는 `#tutorPane.qa-on`/`.agent-ok`(+ AI가 도는 중이면 상태 줄)에서만 보인다 — 예전 해설 모드는 입력칸 + 단추 묶음 그대로. 주의: 이 모드의 `.tutor-foot`은 `flex-wrap: nowrap`이어야 한다(wrap이면 줄 폭이 긴 도움말에 맞춰 패널 밖으로 넘친다).
  미리보기에서 QA 모양·예전 해설 모양 확인.
- **링크 우클릭 = QA 입력칸에 넣기**(2026-11-25, 사용자: "링크가 붙은 부분은 우클릭해서 qa 입력창에 곧바로 옮겨 넣을 수 있게"): reflink.js의 contextmenu(캡처 단계) — AI 보고의 `a.reflink`가 설비로 풀리면
  `@[보이는 이름]` 언급(`refMentionText` → `MENTION.reg`; 셀 1·2처럼 여럿이면 배열 값 → `mentionDetail`이 설비마다 한 줄), 스텝이면 "이름(스텝 N)", 장치만이면 "이름(X25)".
  래더 정보 칩(`.lad-chip`)은 "X25 이름". 넣는 것은 mention.js `mentionInsert`(커서 자리, 이미 든 것은 뺌). 미리보기에서 가짜 배치로 우클릭 → 입력칸·칩·AI에게 가는 글 확인. **실제 QA 기록에서는 확인 전.**
- `web/moveflow.js` — **QA 배치도의 공정 흐름 선 · 설비를 끌어 옮겨 흐름 바꾸기**(2026-11-25, 사용자: "qa 때 배치도에서 공정 흐름도 볼 수 있게 흐름을 켰다 껐다 … 유저가 직접 위치 보정을 통해 설비, 센서 등의 위치를 바꿔서
  공정 흐름을 바꿀 수 있도록 … 바뀐 공정에 맞춰서 래더, 코드도 AI가 알아서 바꿔서 바뀐 공정 흐름을 완성"):
  [흐름 보기] `[data-mapflow]`(`gx_map_flow`) → `Api.flow_lines` = 설계의 줄마다 지나가는 설비 번호(시작 센서 → 단계마다 아직 안 지난 컨베이어 → 기다리는 센서) → `LayoutMap.setFlow`(`.flow` — 줄마다 색 여섯 가지 · 화살표 · 줄 이름).
  설비 번호로 그리므로 설비를 옮기면 선이 따라간다. Twin-Cell에서 18줄. **차례는 어림이다**(센서·컨베이어의 자리를 이은 것 — 실제 부품의 길과 조금 다를 수 있다).
  [설비 옮기기] `[data-mapmove]` → `FVMAP.moveMode`(LayoutMap.bind의 `pm` — 설비를 끌면 `cb.onPartMove(i, x, z)`) → `mvMoved`(1/8 m 칸 · 배치도의 자리만 바꿔 둠) · 두 번 누르면 90° 돌리기(`mvTurn`) ·
  배치도 아래 `#mvBar`(옮긴 설비 칩 · ✕ = 그 설비만 제자리 · [모두 되돌리기]) → **[적용하고 AI에게 맡기기]** = `Api.layout_move_apply(moves[{key, x, z, forward}], 입력칸의 글)`
  (`agenttools.move_parts` — 백업 하나 → `layout_diff`로 바뀐 것 + AI에게 줄 글: 바뀐 배치에서 길을 다시 읽고 → 단계를 다시 짜고 → 사용자가 옮긴 것은 되돌리지 않고 → 처음부터 돌려 확인 → 보고)
  → `fioRefresh`(`QA.installed`로 열림 확인) → 끝나면 `mvAfterRefresh`(app.js fioRefreshWatch가 부른다)가 `qaAgentAsk`. Factory IO 쪽에서 손으로 옮기는 [직접 위치 보정](items.js)은 그대로 있다.
  **확인한 것**: 실제 앱에서 흐름 선·옮기기 모드가 뜨는 것 · 미리보기에서 가짜 배치로 끌기(3.5 → 2.5 m, 선이 따라감) · 돌리기 · 되돌리기 · tests/test_moveflow.py(장면 파일에 들어가고 AI 글이 나옴).
  **확인 전(가장 중요)**: 실제 장면에서 옮겨 적용 → Factory IO가 다시 열고 → AI가 바뀐 흐름을 끝까지 완성하는 것(사용자의 공장을 건드려야 해서 안 해 봄) · 배치도의 설비 그림이 실제 크기가 아니라 겹쳐 보이는 곳에서 원하는 것을 잡기 어려울 수 있다.
- **흐름 선 정리 · 흐름 자체를 고치기**(같은 날, 사용자: 선이 지그재그로 엉킨 배치도를 보내며 "흐름이 너무 난잡한데 좀 정리해서 … 특정 흐름을 선택해서 유저가 흐름 자체를 편집"):
  `Api.flow_lines`는 이제 **부품이 타는 설비만**(컨베이어·턴테이블·분류기·가공기 — 센서는 그것이 놓인 컨베이어로 `_carrier_of`, 같은 설비는 한 번) → `LayoutMap.flowPts`가 컨베이어의 **축을 따라 끝에서 끝까지** 잇는다(센서 자리로 꺾지 않는다).
  `setFlow(lines, sel, badges)`: 고르지 않았을 때는 모두 가늘고 옅게(이름표 없음 · 화살표 드문드문), **고른 줄만 굵게 + 이름**, 나머지는 더 흐리게. 배치도 아래 흐름 띠 `#mvFlowBar` = 줄마다 색 칩(누르면 그 줄만, 다시 누르면 전체).
  고른 줄의 **[이 흐름 고치기]** = 부품이 타고 갈 설비의 차례를 고친다(`MV.edit`): 차례 칩(누르면 그 설비로 · ◀ ▶ 차례 바꾸기 · ✕ 빼기) · [＋ 설비 넣기]를 켜고 배치도의 설비를 누르면 고른 칩 뒤에(`mvFlowPick` — FVMAP의 onPart가 먼저 묻는다; 센서를 누르면 그 컨베이어) · 배치도에 차례 번호.
  **[적용하고 AI에게 맡기기]** = `Api.flow_edit_apply(line, 설비 key들, 입력칸의 글)` — 설계의 `ui.flows[줄 이름]`에 적어 두고(그 뒤로 흐름 선은 이 차례가 먼저 — 칩에 ✎) AI에게: 예전 차례 · 새 차례(설비·자리·장치) · 빠진/들어온 설비 →
  그 줄의 단계를 새 차례대로 다시 짜고, 이어져 있지 않아 못 가면 억지로 짜지 말고 무엇을 옮길지 보고, 처음부터 돌려 확인. [자동 차례로] = 고친 것을 지움(래더는 그대로).
  **흐름 편집 창**(2026-11-25, 사용자: "흐름 편집을 시작하면 floating box로 별도의 편집 창을 만들어서 좀 더 자세하게"): `web/flowedit.js` — MV.edit가 생기면 떠 있는 창 `#flowEd`(끌기·크기, `gx_fe_pos`), 흐름 띠는 안내 한 줄 + [편집 창 보기].
  차례 표(설비 이름 · 태그 · 종류 · 장치, 앞 설비와의 틈 `feGap` = 끝에서 상대 축까지 − 반 폭 0.5: 이어짐 / N m 틈 / 1.2 m 넘으면 ⚠, ↑ ↓ ✕, 누르면 배치도가 그리로) · 설비 넣기([배치도에서 골라 넣기] = MV.edit.add, 고른 설비 곁 1.5 m의 이어진 설비 제안 `feNear`)
  · 이 줄의 지금 단계(QA 상황판 zones, 접힘 `gx_fe_steps`) · AI에게 덧붙일 말 `#feNote`(mvFlowApply가 입력칸보다 먼저 씀) · [처음 차례로]·[그만두기]·[적용하고 AI에게 맡기기]. `mvFlowDraw`를 감싸 차례가 바뀔 때마다 다시 그린다.
  미리보기에서 가짜 배치로 넣기·빼기·순서·처음 차례·닫기 확인. **실제 Twin-Cell 배치에서 틈 판정이 맞는지 · 적용해 AI가 다시 짜는 것은 확인 전.**
  **흐름 목록 = 배치도 왼쪽 사이드바**(같은 날, 사용자: "흐름 부분은 배치도 label에서 왼쪽 사이드바 형식으로"): `#mvFlowBar`(같은 id·data 속성)가 `.fv-maprow`의 첫 칸 `.mv-flowside`(210 px — 오른쪽 아이템 목록과 짝)로.
  [흐름 N줄](= 전체) · 줄마다 색 점 + 이름 전체(✎ = 직접 고친 차례) · 고른 줄은 그 자리에서 펼쳐 타고 가는 차례 + [자동 차례로]·[이 흐름 고치기](편집 중이면 안내 + [편집 창 보기]) · 고르면 그 줄이 보이게 스크롤 ·
  ◀/▶ 접기(`gx_flow_side` — 접으면 색 점만). 우클릭 언급(mention.js)은 그대로. 배치도 아래 띠는 없어졌다.
  **확인한 것**: 실제 앱(Twin-Cell 22줄)에서 띠 · 한 줄 고르기 · 고치기 화면 · 고른 줄이 컨베이어를 따라 그려지는 것, tests/test_moveflow.py. **확인 전**: 고친 차례를 적용해 AI가 그 줄을 실제로 다시 짜는 것.
- **'있는 것처럼 나오는데 화면에 없는' 아이템**(2026-11-25, 사용자: "13번 아이템은 화면에 보이지도 않는데 있는 것처럼 나온다"): 실제 앱에서 읽어 보니 추적의 헛것이 아니라 **순서 회로의 믿음**이었다 —
  창고 구역 A가 X92(Exit pallet)로 시작해 1단계에서 컨베이어 넷(YE7·Y61·YE0·Y4B)을 466초 돌렸는데 X21에 아무것도 안 왔고, 셀 2 창고(7단계)가 구역 A(D560 < 1)를 기다려 창고 전체가 섰다(그 뒤 리셋돼 원인 — 헛 시작인지 떨어짐인지 — 은 못 봄).
  `Api._mark_lost`(qa_state): 멈춘 아이템인데 줄이 그 구간 단계(`next_k`)에서 출력을 켜 둔 채 `LOST_SEC` 45초 + 보통의 4배를 넘거나, 줄이 0단계인데 남은 아이템 → `lost`·`state 'lost'`·`lost_why`.
  화면: 목록 "보이지 않을 수 있음"(점선 노랑) · 배치도 회색 '?' · 카드에 이유 + [목록에서 지우기] / [그 줄을 처음으로](`Api.qa_item_drop(id, reset_line)` — 단계·복사 레지스터 0) · 상황판의 '멈춤' 수에서 뺌.
  AI에게 가는 글(`item_text`)에 "실제로는 없을 가능성이 크다 — 시작 조건·시간 한도로 고칠 것". tests/test_itemlost.py. **실제 공장에서 맞게 가리는지는 확인 전.**
  **단계 시간 한도** `steps[].limit`(초, flowgen): 넘어가는 조건이 그때까지 안 맞으면 그 줄을 0단계로 — 그 단계의 시간 타이머 자리 T(100+100n+k)를 쓰므로 until에 시간이 든 단계에는 못 쓴다(SpecError).
  래더 = `OUT T K(limit×10)` + `AND T → MOV K0 단계`(넘어가기 회로가 뒤라 같은 스캔이면 그쪽이 이긴다). spec_text·DESIGN_FIX_SYSTEM(VERSION 30)·PLAYBOOK에 적음, tests/test_flowgen.py(시뮬레이터).
  **Twin-Cell에 넣음**(사용자 허락): 창고 구역 A(lines.17)의 1·2·8단계(→ X21 · → X47 · → X2C, 평소 4초쯤)에 30초. 넣은 뒤 2분 지켜봄 — 구역 A가 돌고 크레인 1·2가 팔레트 3장을 실음. **한도가 실제로 걸려 풀리는 것은 아직 못 봄**(헛 시작이 다시 일어나야 보인다).
- **배치도 머리 정리**(사용자: "배치도 부분도 지금 버튼이 너무 많고 직관적이지 못하니까 uiux도 같이 좀 정리해"): `.sc-mapbar`(Factory IO 화면 창) = 이름 · 늘 쓰는 것 셋 `.map-tog`([흐름] · [설비 옮기기] · [끌어서 고르기] — 켜짐은 색으로, 글은 그대로)
  · [선택 모두 해제](고른 것이 있을 때만) … [보기 설정 ▾] `#fvMapPop`(details — 아이템 점 · 카메라 표시 · 배치도 방향(돌리기·뒤집기) · 카메라 촘촘히; 밖을 누르면 닫힘) · [전체]. 단추의 id·data 속성은 그대로라 예전 코드가 그대로 먹는다.
  **배치도에 새 단추를 밖에 늘어놓지 말 것** — 늘 쓰는 것이 아니면 [보기 설정] 안에.
- **진짜 화면이면 카메라 옵션을 숨긴다**(사용자: "진짜화면인 경우에는 카메라관련 선택 옵션들은 화면에 나타나지 않도록"): embed.js가 붙어 있는 동안 `body.fv-embedded` →
  CSS가 `#fvCamBar`(카메라 고르기·◀▶·만들기·따라가기) · 화면 위 끌기/휠 안내(`.fv-hint-t` — [이 화면을 AI에게]는 남김) · 보기 설정의 '카메라 표시'·'화면 카메라' 줄 · 배치도의 카메라 점을 숨기고,
  앱의 WASD 저장 카메라 건너뛰기도 쉰다(Factory IO 창이 직접 받는다). 설비를 누르면 화면도 따라가는 동작은 마지막 설정 그대로 돈다. 미리보기에서 클래스를 켜고 끄며 숨김만 확인(진짜 창을 붙여 보지는 않음).
- **보고 속 표시 없는 설비 이름도 링크**(2026-11-25, 사용자: "문장에 링크가 달리지 않는 부분이 있다" — AI가 [[ ]]를 처음 한 번만 달거나 줄여 씀): reflink.js `refIndex`(배치도가 바뀌면 다시) =
  배치도 이름(구역 · 태그의 "구역 |" 앞 · 개체 이름, 영문이 든 3자 이상) + 그 뒤쪽 두 낱말 이상(WH Table 2 → "Table 2", WH Shipping bend → "Shipping bend") · 번호 범위("Dispatch 1~4" → 대상 "a;b;c") ·
  종류(Remover·Emitter·StackerCrane·Turntable → "prefab:X") · 한글 별칭(`REF_KO` 크레인·턴테이블·엘리베이터 + 번호 → "prefab:X#n": 이름이 n으로 끝나는 것, 1은 번호 없는 것) · 장치 번호(대문자만).
  종류만 쓴 말은 바로 앞에 링크한 설비에서 5 m 안의 가장 가까운 것("Dispatch 4 끝의 Remover" → WH Shipped pallet). Twin-Cell 배치로 확인(크레인 1 = Warehouse, 크레인 2 = Warehouse 2).
  **붙여 쓴 번호는 따로**(사용자: "Table 2·3처럼 두 요소를 붙여 놓았으면 2, 3 부분에 링크를 따로"): `refLinks`의 `more` — 번호로 끝나는 설비 링크(자동이든 [[ ]]든, 줄인 이름은 온 이름으로) 바로 뒤의 `·` `,` `/` `와·과·및` + 숫자를
  같은 이름의 그 번호 설비로(크레인은 prefab#n), 단위가 붙은 숫자(3초·2개·단계…)는 건너뜀. 따로 누를 수 있게 작은 단추 모양 `a.reflink.ref-num`.
- **흐름도 QA 채팅에 언급**(2026-11-25, 사용자: "각 흐름 중 선택해서 우클릭하면 qa 채팅창으로 보내서"): 흐름 띠의 칩(전체 말고)·고른 흐름의 이름 우클릭 → mention.js `mentionFlow` = `@[흐름: 이름]`
  (MENTION.reg 값 `{flow: 줄}` — 설비 언급과 같은 표, 초록 칩 `.mflow`, 누르면 `mentionFlowGo` = 그 흐름만 보기). 보낼 때 `mentionDetail` → `mentionFlowText`: 설계의 어느 줄(본 흐름 / lines.N-1) · 타고 가는 차례 · 지금 k/n단계·초·완료 · 단계 목록(30개까지).
  미리보기에서 Twin-Cell 배치 + 가짜 흐름으로 우클릭 → 칩 → AI 글 → 링크 → 누르면 그 흐름 확인. **실제 앱에서는 확인 전.**
- **배치도 찾기 Ctrl+F**(2026-11-25, 사용자: "배치도에서 ctrl f로 장비나 센서, 설비의 이름으로 검색해서 이동·선택"): `web/mapfind.js` — Factory IO 화면 창을 마지막으로 눌렀거나 마우스가 그 위면
  app.js `ctrlF`가 `mapFindOpen`(배치도 칸 왼쪽 위 상자 `#mapFind`). 찾는 곳 = 구역·태그 이름·개체 이름·장치·prefab(+ 한글 별칭 `MF_KO` 센서·컨베이어·푸셔…), 낱말 모두 든 것만, 이름 그대로·앞부분·포함 순.
  ↑↓ = 고르며 배치도가 따라감 · 처음 Enter = 그 설비 고르기(fvPart — 입출력 띠·카메라) · 다음 Enter = 다음 · Shift+Enter = 이전 · Esc 닫기. 걸린 설비는 노란 테 `.part.found`.
  미리보기에서 Twin-Cell 배치로 확인. **실제 앱에서는 확인 전**(진짜 화면이 앞에 있으면 키가 Factory IO로 간다 — 배치도를 먼저 누를 것).
- **같은 답이 'AI'·'보고'로 두 번**(같은 날): AI의 마지막 말과 끝 보고(result)가 같은 글 → `qaAgentLine`이 result를 넣을 때 바로 앞 AI 줄(`.al-say`, `row._raw`)이 같은 글이면 지운다(사이에 '나' 줄이 있으면 그대로). apiagent는 끝 말을 say로 넣지 않는다.
  **"…"라고 적어 주세요 → [승인 · 실행]**(사용자: "뭔가를 써 달라고 하지 말고 옆에 승인 버튼을 별도로 달아서 누르면 해당 프롬프트가 입력되고 실행되도록"): items.js `RP_ASK`·`rpAskHTML`(qaReportHTML의 모든 줄) —
  따옴표 안의 글 + "(이)라고/고/을 적어·말해·입력해·써·시켜·요청해 주세요"를 칩 + 단추로, 누르면 `#tutorInput`에 넣고 `qaSend`(AI가 하는 중이면 대기 — 단추가 '대기에 올림'/'보냄'). PLAYBOOK '해 주실 일'에 이 형식을 쓰라고(따옴표 안은 바로 할 수 있는 요청만).
  **또 나옴**(다른 세션이 `[답]` 표시를 들인 뒤): AI 줄은 `[답]`을 떼고 적는데 끝 보고는 안 떼서 글이 달랐다 → result도 `[답]`(**[답]** · [답]: 포함)을 뗀 뒤 견준다(화면에도 안 남음). 미리보기에서 네 경우(같음 · 굵은 표시 · 다름 · 사이에 '나') 확인.
- **'…에 대한 답'은 정말 답한 말에만**(2026-11-25, 사용자: "컨베이어가 안 돈다 … 다시 돌게 맞춰봐" 아래에 "팔레트에 놓인 제품이 어느 쪽으로 치우쳤는지 찍어 봅니다"가 답으로 묶인 화면 —
  "질문에 맞지 않은 답변들을 연결시켜 놓고 마치 질문에 답을 한 것처럼 넘어가는데"): 예전엔 피드백 뒤의 **첫 AI 말이면 무엇이든** "↳ '…'에 대한 답"으로 묶었다.
  지금: AI가 사용자의 말에 직접 답하는 말은 **`[답]`으로 시작**한다 — `agent_note_text`(피드백을 도구의 답 끝에 붙일 때 "다음 말은 반드시 `[답]`으로 시작해 이 말에 직접 답할 것 · 하던 일의 진행 상황을 답처럼 쓰지 말 것"),
  PLAYBOOK의 [일하는 중에 온 피드백], 요청 모드의 `_task`(첫 말도 `[답]`). 답하지 않고 다른 도구를 부르면 그 도구의 답에 다시 일러 준다(`Api._note_due` — 세 번까지, `[답]` 말이 기록에 생기면 그만).
  화면 `qaAgentLine`: `[답]`으로 시작하는 AI 말(표시는 떼고 보인다)과 끝 보고에만 "↳ … 에 대한 답/보고" · 사용자의 말 아래 `.al-wait` "AI의 답을 기다리는 중…"(답이 오면 사라짐) ·
  끝 보고까지 답이 없던 '하는 중에 보낸 말'에는 "AI가 이 말에 따로 답하지 않았습니다 — 아래 끝 보고를 보세요". tests/test_agentnote.py · 미리보기에서 같은 대화로 표시 확인.
  **확인 전**: 실제 AI가 `[답]`으로 피드백에 맞게 답하는 것(그때 앱에서 AI가 일하는 중이라 앱을 다시 켜지 않았다 — 파이썬 쪽은 다음에 앱을 켤 때부터).
- **화면의 localStorage가 앱을 다시 켜면 지워졌다**(2026-11-25, 사용자: "앱 껐다 키니까 화면 분할 배율 정해 놓은 게 계속 초기화된다"): pywebview의 `webview.start()` 기본은 `private_mode=True`(설명서: 세션 사이에 아무것도 저장하지 않음)라
  `gx_*` 전부(칸 나눔 비율 gx_tutor_wr·gx_fio_mapr·gx_qa_itemsr·gx_qa_boardr · 창 자리 · 펼친 칸 · QA 차례 qaRestore …)가 **앱을 다시 켤 때마다 사라지고 있었다**(미리보기 브라우저에서는 남아 몰랐다).
  → `webview.start(private_mode=False, storage_path=data/webview)`. **그 뒤로 HTTP 캐시도 남아 고친 화면 파일 대신 예전 것을 띄웠다**(2026-11-26 — 없앤 [전문가 모드 끄기]가 다시 켠 뒤에도 보임) →
  `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS`에 `--disable-http-cache` + 켤 때 `EBWebView/Default/Cache`·`Code Cache` 지움(Local Storage는 그대로). 고친 뒤 확인: 다시 켜자 새 화면이 뜸. 숨긴 pywebview 창 두 번으로 확인: 예전 = 두 번째 실행에서 None, 지금 = 남음. **localStorage에 둔 새 기능은 앱을 다시 켠 뒤에도 남는지 이것을 기억할 것.**
- **수습하지 말고 다시 시작**(2026-11-25, 사용자: "공장이 수습할 수 없을 정도가 되고, 수정안을 시험해 보다가 수습이 힘들어지면 앱 AI가 쓸데없이 시간 지체하지 말고 공장 재시작해서 수정 사항 검증·재수정·개선을 신속하게 — 앱 자체적으로 가이드"):
  ① PLAYBOOK의 **[수습하지 말고 다시 시작]**: 수정을 넣었으면 처음부터 다시 · 부품이 쓰러짐/떨어짐/겹침/실험으로 엉뚱한 자리 · 멈춘 줄 셋 이상 · 같은 자리를 세 번 봐도 그대로 → 곧바로 gxw_start.
     빠른 고리 = 원인 하나 → 고침 하나 → gxw_start → gxw_watch(그 구간만) → 다음. 한 바퀴 2~3분.
  ② **앱이 직접 일러 준다** `Api.agent_guide_text(도구 이름, 인자)`(mcp_server.call이 도구의 답 끝에 붙인다 — 구독 CLI·API 키 AI 모두): 부른 도구를 적어 두고
     · 수정 도구(`GUIDE_CHANGE` — 보기만 한 호출은 안 셈)를 쓴 지 2분 넘게 gxw_start가 없음 · 60초 넘게 선 줄이 셋 이상(시간 대기 빼고)이고 시작한 지 3분 넘음 · 손으로 건드린 것(`GUIDE_MESS` 강제·실험) 6번 넘음
     · 시작한 지 8분인데 끝까지 간 수가 그대로 → "[앱의 안내 — 다시 시작] 이유 … 바로 gxw_start". 3분에 한 번, gxw_start·gxw_fio_refresh를 부르면 처음으로. 기록 창에도 '앱의 안내' 한 줄.
  tests/test_agentguide.py. **실제 AI가 이 안내를 받고 바로 다시 시작하는지는 확인 전**(그때 앱에서 AI가 일하는 중이라 다시 켜지 않았다 — 다음에 앱을 켤 때부터).
- **[공정 복사] 탭(예전 이름 '공정 템플릿' — templates.py · web/tplui.js)의 글과 모양**(2026-11-25, 사용자: "좀 인간이 알아먹는 언어로 써놔라 대체 뭘 하는 곳인지 알 수가 없다. uiux도 산만하지 않게 직관적으로"):
  화면의 말만 바꿨다(API·저장 형식·AI 도구 gxw_template은 그대로): 템플릿 → **저장한 공정** · 배우기 → **저장하기** · 입히기 → **복사하기** · 공유 가드 → "같은 설비를 번갈아 씁니다(한쪽이 쉬는 동안에만 시작)" ·
  판 v2 → "2번째로 고쳐 저장" · '밖의 레지스터 D520…' → "다른 공정과 차례를 맞추는 부분은 복사되지 않습니다"(번호는 title에만) · '앞 −4.75 · 옆 −1.125 m'는 [무엇이 들어 있나] 안.
  모양: 맨 위 한 줄(무엇을 하는 곳인지) + 세 걸음(저장 → 복사 → 고친 것 반영) + 예 → **저장한 공정** 카드(이름 · 한 줄 요약 · [복사할 곳 찾기], 줄·설비 목록은 접음 `details.tpl-more`)
  → 복사할 곳 목록("필요한 설비 N대를 모두 찾음" / "이미 다른 공정이 쓰는 설비" / "설비가 모자람 — 빠진 설비: …") → **복사해 쓴 곳** → **＋ 새로 저장하기**(`details.tpl-new` — 저장한 것이 없을 때만 펼침) → 아래 [N곳에 복사하기].
  **이 창에 새 글을 넣을 때도 안쪽 말(템플릿·가드·레지스터·판)을 화면에 쓰지 말 것.** 미리보기에서 사용자의 화면과 같은 내용으로 확인.
- **래더 만들기 창의 배치도 = 지금 설계의 흐름**(2026-11-25, 사용자: "AI로 흐름 고치기 됐다는데 배치도에서는 변화가 반영이 안 된다"): 배치도의 주황 선은 `flowauto.suggest`가 장면 배치로 잡은 흐름(SC.route)이라 설계를 고쳐도 그대로였다.
  `Api.scene_spec_flow(path, spec)`(= QA의 `flow_lines`와 같은 규칙 `_design_flow` — 줄마다 타고 가는 설비) → `scDesignFlow`(scRenderSpec이 0.4초 뒤 부름: AI 고치기 · 되돌리기 · 손으로 고친 설계 모두)가 `SCMAP.setFlow`로 줄마다 색 선,
  `svg.has-flow`면 주황 선은 흐리게. 설계 검사에 걸리면 예전 선을 둔다. 미리보기에서 Twin-Cell 설계로 확인(단계를 줄이면 선이 줄어듦). **실제 AI 고치기 뒤의 모습은 확인 전.**
- **흐름 고치기 AI가 크레인 둘 중 하나만 이었다**(2026-11-25, 사용자: "stacker 2중에 하나만 이었는데 저게 맞음?" → "유저가 기준을 제시 안 하면 AI가 임의의 기준으로 분류하고 나중에 유저가 바꿀 수 있게"):
  AI는 "번갈아 보낼 카운터가 없다"며 Warehouse 2를 비워 두고 물었다 — `FLOW_REVISE_SYSTEM`에 start_when·sorts(D700)·all/any/bit·cmp ref·줄의 단계/완료 레지스터·add_done이 없었다.
  지시문에 그것들 + "같은 일을 하는 설비 둘은 둘 다 쓴다(줄마다 + 분류 지점)" + **DECIDE, DO NOT ASK**(기준이 없으면 흔한 것으로 정하고 summary에 '임의로 정한 기준:' 줄)를 넣었다(VERSION 31).
  `revise`는 AI가 빠뜨린 ui·stackers·hold_sets·cont_outs·feed_cont를 원래 설계에서 되살리고, `routines.with_sort_ui`로 AI가 넣은 sorts를 **ui.sorts**(설비 설정 → 여러 곳으로 나누기가 고치는 모양)로 바꿔 둔다
  (`sort_cfg_from_design` — 보낼 곳 = start_when에 `D70s = 번호`가 든 줄, 규칙은 idle·fewer로 알아보고 나머지는 kind "raw"(when + 글) — `sort_ops`·`sort_text`·equip.js가 'AI가 정한 조건'으로 그대로 다룬다). `_sort_cfgs`도 ui.sorts가 없으면 이것으로.
  화면: 흐름 고치기 결과에 'AI가 임의로 정한 기준' 상자 + 바꾸는 곳 안내. tests/test_sortui.py(바꾸고 다시 넣으면 같은 설계). **실제 AI가 이 지시문으로 크레인 둘을 다 잇는지는 확인 전.**
- **진짜 화면을 켰는데 카메라 줄이 보였다**(2026-11-25, 사용자: "qa에서 진짜화면 켰는데 왜 카메라 타령이냐" — Factory IO 화면 창이 앱 창 아래로 넘쳐 있었고, 정보 줄은 '영상 · 초당 15장'):
  `embRect`가 화면 칸의 귀퉁이를 찍어 '덮였는지' 봤는데 앱 창 밖 귀퉁이는 elementFromPoint가 null이라 '덮였다'로 보고 붙이지 않았다 → 화면 칸을 **앱 창 안으로 잘라** 보이는 부분에 붙인다.
  카메라 옵션 숨기기는 `body.fv-embed-on`(= [진짜 화면]을 켜 둠 — 잠깐 못 붙어 있어도)으로, 못 붙은 동안은 `#fvInfo`에 이유(`EMB.why`). 미리보기에서 가짜 fio_embed로 넘친 창이 붙는 것 확인. **실제 앱에서는 확인 전.**
- `flowrules.py` — **공장은 끊임없이 돈다(기본 원칙)**(2026-11-25, 사용자: "흐름까지 다 그려놨는데 뜬금없이 컨베이어가 멈추는 일은 기본적으로 없게", "공정상 필요해서 멈추거나 병목으로 자동으로 멈추는 것 외에 이유 없이 멈춰 가만히 있게 하지 말라",
  "필요하면 추가 AI 도구 작성해서"): 서도 되는 이유는 ① 공정(설비에서 일함) ② 병목(다음 자리가 참)뿐. `PRINCIPLE`(영문) = DESIGN_FILL·DESIGN_FIX·FLOW_REVISE 지시문 끝에 붙는다(prompts.py 맨 아래, VERSION 32) + qaagent.PLAYBOOK 첫머리.
  `transport(layout)` = 흐르기만 하는 컨베이어(벨트 둘레 1.1 m에 `STATION` 설비가 없고 나가는 끝 1.6 m에 가공기·턴테이블·리프트·크레인(`FEEDS`)이 없음) · `check(spec, layout)` = 연속 투입 꺼짐(feed) · 흐르기만 하는 컨베이어가 단계에서만 켜짐(stop) · 단계 12개 넘는 줄(long)
  → 글이 fill_design head · fix_design · revise의 user 글에 붙는다 · `continuous_ops` = AI 없이 feed_cont + 그 컨베이어를 cont_outs에(긴 줄은 AI·split_line 몫). `flowauto.suggest`는 처음부터 feed_cont + cont_outs.
  화면: 래더 만들기 창 흐름 탭의 `#scCont`(scContPaint — scene_spec_flow의 cont, 설계 검사에 걸려도 보임) [끊김 없이 돌게 고치기](`scene_spec_continuous`, [고치기 전으로]로 되돌림) · [긴 줄을 AI에게 나누게].
  API `design_continuous_apply`(열린 프로젝트) · AI 도구 **gxw_continuity**(control — 설계 점검 · 지금 서 있는 줄마다 bottleneck/process/idle 판정 · fix) · gxw_design_get의 `continuity`. tests/test_flowrules.py.
  미리보기에서 Twin-Cell: 흐르기만 하는 컨베이어 17개가 단계에서만 켜짐 + 긴 줄 5개 → 고치기로 17개가 cont_outs로. **cont_outs로 늘 도는 컨베이어 끝에서 부품이 다음 벨트에 줄 서는 모습(병목)은 Factory IO로 확인 전.**
- **기본 흐름 잇기 · 설비의 목적 · 조립 스테이션을 앱이 스스로**(2026-11-25, 사용자: "흐름도까지 이어 줬는데 컨베이어가 멈추고 아이템이 도착도 안 했는데 팔레트를 보낸다", "기본적인 흐름도 정도는 이을 수 있게 가이드를 이식",
  "pallet gantry나 clamper, positioner는 설비 자체가 목적성이 뚜렷한데 그거에 맞춰서 흐름을 이어 주는 역할을", "조립 설비는 위치를 맞추고 필요한 부품들을 기다리고 위치가 틀어지지 않게 맞추는 게 기본 — 앱 자체적으로"):
  Twin-Cell에서 잰 원인: ① 빈 팔레트 Emitter(Y49·YDE)가 팔레트 줄의 start_outs → feed_cont(M998)로 늘 켜져 제품 없이 팔레트가 나옴 ② 갠트리 집기가 시간(1.5초)으로만 ③ 조립을 뚜껑 줄(집게·뚜껑 클램프)과 셀 조립 줄(베이스 클램프 + `D260 >= 15`로 뚜껑 줄 단계 번호를 기다림)이 나눠 맡아 서로 기다리다 섬.
  `flowrules`: PRINCIPLE에 BASIC FLOW CONNECTIONS(받침은 제품이 왔을 때 그 줄이 한 장만 · 집기·클램프는 되돌림 신호로 · 이동은 도착 센서로 · 먼저 보내지 않기) ·
  `carriers`(이름에 pallet·base인 Emitter)를 늘·대기 출력에 두면 check의 carrier · `blind_steps`(집기·클램프를 **시작하는** 단계가 되돌림 신호가 있는데 시간으로만) ·
  `roles`/`roles_text`(집게·위치 결정기/클램프·푸셔·멈춤 날·리프트마다 하는 일·표준 순서·제 장치·곁의 센서 — fill/fix/revise의 글, gxw_design_get의 `unit_roles`) ·
  **조립 스테이션** `stations`(같은 이름의 Move Z·Move X·Grab·Item detected + 자리 센서 'at place' 둘(위 lid/top/뚜껑 · 아래 base/body/베이스) — Twin-Cell의 Assembly·Assembly 2 맞게 알아봄)
  · `station_line`(받는 부품 바에 붙이기 0.5초 → 붙잡기(Clamped) → 얹을 부품 도착 → 붙이기 → 붙잡기 → 내려 집기(Item detected) → 풀고 올림 → 위로 → 내려 얹기 → 놓기(Item detected 꺼짐) → 제자리 → 풀어 내보내기(Part leaving))
  · `station_issues`(안 씀 · 두 줄이 나눠 맡음 · 기다리지 않는 신호) · `apply_station`(받는 쪽 줄의 조립 부분을 표준으로 바꾸고 뒤는 잇기 · 얹을 부품 줄은 '자리가 빌 때까지' 넣고 그 자리까지만).
  `flowauto.suggest`가 스테이션을 처음부터 표준 줄로. API `scene_spec_station` · `design_station_apply`, AI 도구 **gxw_station**, 래더 만들기 창 `#scCont`의 [조립 스테이션을 표준 순서로]. tests/test_flowrules.py.
  **라이브 Twin-Cell에 넣은 것**: 두 팔레트 줄 — start_outs에서 팔레트 Emitter 빼고, 첫 단계 '받침 한 장 부르기'(자리 센서 X23/X84가 꺼져 있을 때만 Emitter, 켜질 때까지 Y48/YDF) · 로더 클램프는 Lid clamped(X38/X8C)까지 · 갠트리 잡기는 Item detected(X34/X88)까지.
  **조립 스테이션 바꾸기는 라이브에 아직 안 넣음**(마른 실행으로 설계 검사·래더 통과만) — 그때 앱의 QA 자동 고치기가 같은 설계를 동시에 고치고 있었다(D260 >= 13 → 15, 셀 1 줄에 단계가 생김). Factory IO에서 표준 조립 순서가 실제로 도는지는 확인 전.
- **설비의 목적대로가 기본 → 그다음 미세 조정**(같은 날 이어서, 사용자: "clamper, positioner, pickandplace는 아이템 고정시키고 정렬해서 잡아서 옮기고 합치는 용도 … 앱 자체에서 미리 AI 도구로",
  "그건 기본으로 되게 하고 그다음에 앱이 타이밍이나 각도 같은 거 설비 위치 미세 조정", "팔레트나 박스에 아이템 놓을 때는 당연히 중간에 맞춰 놓는 게 기본", "흐름에 명확히 있는 컨베이어는 왜 아무 이유 없이 멈추냐"):
  `flowrules` 추가 — **흐름의 벨트** `belt_rules`(단계에서만 켜지는 벨트마다 '그 벨트 위에서 흐름이 부품을 세우는 센서가 모두 비면 돎' rules; 센서는 가장 가까운 벨트 하나에만(길이 없는 저울·곡선 포함) · 들어가는 끝 0.3 m 안·설비 위치 센서(`POSN` low/high/limit …)는 뺌)
  · **옮겨 싣기** `transfers`(조립 스테이션이 아닌 집게 + 3 m 안 위치 결정기(Clamped 먼저, 없으면 at limit) + 그 곁 부품 센서 = 집는 자리 + 집게 3 m 안 다른 벨트의 부품 센서 = 놓는 자리 + 그 벨트 8 m 안 받침 Emitter)
  · `transfer_steps`(받침 한 장 부르기 → **받침을 집게 아래 가운데로**(센서는 앞 끝을 본다 — `center_m` = 집게 자리를 벨트 축에 내린 점 − (센서 − 받침 길이/2), `CARRIER_LEN` 팔레트 1.0 · 박스 0.5 m 어림, 시간 = 거리 ÷ (벨트 0.6 · 롤러 0.45 × 배속 `fio_speed`))
  → 붙잡기(Clamped) → 집기(Item detected) → … → 놓기(Item detected 꺼짐)). **집게 방향은 배치로**: 몸체에 가까운 자리 = 쉬는 자리(`x_to_drop`) — Twin-Cell Pallet gantry는 쉬는 자리가 팔레트 위(X 켜기 = 제품 쪽, 공장에서 확인한 것과 같음).
  · `unit_setup`(조립 스테이션 → 옮겨 싣기 → continuous_ops(연속 투입 · 흐르기만 하는 벨트 · 흐름의 벨트 규칙)) — **기본**: `flowauto.suggest` · `scenegen`(AI가 채운 뒤) · `qa_start`(`design_units_apply`, steps에 "설비의 목적대로 맞추기") · AI 도구 **gxw_unit_setup**(PLAYBOOK의 [먼저 할 일]; 그다음은 미세 조정만 — gxw_pace·takt · gxw_align·fit_part·scene_move · gxw_burst).
  PRINCIPLE에 UNIT WIRING IS THE APP'S STANDARD · PUT IT IN THE MIDDLE · A BELT IN THE FLOW RUNS UNTIL… 래더 만들기 창 `#scCont` 단추 [설비 목적대로 맞추기] = `scene_spec_station`(name 없으면 unit_setup).
  **라이브 Twin-Cell**: 조립 스테이션 둘을 표준 줄로 바꿔 넣고(마른 실행 → 적용) · 흐름의 벨트 13개 규칙 넣고 → 처음부터 돌려 3분: 두 조립이 끝까지 돌고 · 두 팔레트 줄이 싣고 내보내 · Warehouse 1이 받기 시작(그 사이 60초쯤에 앱의 QA가 공장 전체를 다시 시작함).
  그 뒤 앱의 QA AI가 팔레트 줄을 '빈 팔레트 하나 부르기 → 가운데로 → 클램프 → X 내밀기 …'로 다시 썼고, unit_setup은 지금 설계에서 바꿀 것이 없다. **조립 스테이션의 X 방향은 아직 '얹을 부품 쪽이 쉬는 자리'로 가정**(Twin-Cell은 맞음) · 가운데 거리의 받침 길이는 어림 — 화면으로 미세 조정.
  쉘 heredoc 안에 백슬래시(\b 등)를 넣으면 도구가 바꿔 버린다 — 정규식이 든 코드는 파일 편집으로 넣을 것(flowrules.py에 \x08이 들어갔었다).
- **창고(스태커) 표준 · 어떤 설계에도 · 설비·센서마다 할 일**(같은 날 이어서, 사용자: "stacker는 센서랑 컨베이어 벨트랑 연계해서 신호가 오면 적재하고 특정 조건에서 출하", "지금 설계뿐만 아니라 그 어떤 설계가 와도",
  "설비마다 센서마다 AI 도구 붙여서 자기가 해야 할 역할이 뭔지, 연계된 센서와 컨베이어들을 어떻게 이용해야 하는지부터 AI와 설정하게"):
  예전 창고 줄 = 한 줄이 넣고 → 주문(X4B)을 기다리며 크레인을 붙잡고 → 같은 팔레트를 꺼냄(그동안 못 넣음, 크레인 1은 늘 1번 칸).
  `flowrules.apply_crane` = **넣는 줄**(원래 줄의 앞부분(도크까지) + 쉬는 자리 → 포크 도크 쪽 → 들기 → 거두기 → 칸 표의 빈 칸(base+61) → 포크 랙 쪽 → 내려놓기 → 거두기 → 쉬는 자리; 시작 = 원래 시작 + 꺼내는 줄 0단계 + 빈 칸 있음)
  + **꺼내는 줄**(오래된 칸(base+63) → … → 도크에 내려놓기 → 원래 줄의 출하 길; 시작 = 주문 단추(이름·단계 이름에 order·주문·출고)가 있으면 그것 + 꺼낼 칸 있음 + 넣는 줄 0단계 + 도크 비어 있음, 없으면 임의 기준 `min_count` 3) + stackers 칸 표(store/retrieve lock·put·take).
  **배치만으로**(설계가 크레인을 안 쓸 때 `crane_geom`): 제 랙(옆으로 1.6 m 안 — 옆 크레인 랙은 뺌)의 반대편 0.5~2 m의 컨베이어(LoadingConveyor 먼저) = 도크, 태그 into/from = 들이기/내보내기, 그 벨트 센서 → 없으면 1 m 안 부품 센서 → 크레인의 At Load = 도크 신호,
  **도크 쪽 포크 = 랙 반대쪽**(Twin-Cell 두 크레인 모두 Forks Right — 쓰던 줄과 같음). 도크로 들이는 벨트는 규칙(도크 빔 · 꺼내는 줄 0단계). `transfer_unused`/`add_transfer_line`·`crane_unused` — 안 쓰던 집게·창고도 표준 줄로.
  `unit_setup`에 크레인 · 안 쓰는 집게, `check`에 그 이슈. 빈 설계(본 흐름 한 단계)로 Twin-Cell에서 조립 둘 · 갠트리 둘 · 창고 둘 · 벨트 7을 배치만으로 잇고 래더 검사 통과.
  **`unit_map`**(설비마다 종류·할 일·제 신호·쓰는 센서(뜻)·컨베이어·표준 순서·status ok|fix|unused / 센서마다 벨트·설비·서는 자리) · `apply_unit`(설비 하나) → AI 도구 **gxw_units**(PLAYBOOK 맨 먼저), API `design_unit_apply`.
  Twin-Cell에서 **QC 푸셔 둘을 설계가 안 쓴다**(unused) — 무엇을 밀지(불량 기준)는 AI·[설비 설정]에서.
  **단계 수가 줄면 줄이 없는 단계에서 섰다**(라이브: 'Warehouse 1 적재' 14/12) → `Api._clamp_line_steps`(_design_commit · gxw_design_apply · design_fix_apply 뒤 — 단계 레지스터가 단계 수보다 크면 0).
  **라이브 Twin-Cell에 창고 표준을 넣었다**(주문 X4B · 칸 표). 그 뒤 앱 QA가 공장을 다시 시작했고 2분 동안 팔레트가 창고까지 오지 않아 **넣기·꺼내기가 실제로 도는 것은 아직 못 봄**.
  주의: MCP 도구를 밖에서 부르면 앱이 **앱 AI에게 줄 사용자 피드백(#번호)**을 그 도구의 답에 붙여 넘긴다 — 밖에서 부른 쪽이 받아 버리면 앱 AI는 못 받는다(이번에 #2 '푸셔로 조립 불량 치우기'를 내가 받음).
- **크레인의 넣기·꺼내기 순서 = 앱의 표준 + 전용 AI 도구 `gxw_crane`**(2026-11-26, 사용자: "stacker crane에서 적재물을 넣고 빼는 것도 사실 이미 과정은 정해져 있는 거 아닌가 … 매번 그 과정을 AI가 반복해서 재학습하게 하는 것보다
  앱 자체에 넣고 빼는 crane의 step by step 순서 정도는 앱이 기본으로 구현하게 가이드(AI 도구)를"): 표준 순서 자체는 `apply_crane`에 있었지만(gxw_units · gxw_unit_setup 안에 묻혀 있었다) AI가 그 순서를 **바로 보고 · 지금 줄과 견주고 · 크레인 부분만 갈아 끼우는** 길이 없었다.
  flowrules: `crane_standard(layout, name, si, fork)` = 이 장면의 장치로 쓴 표준 단계(넣기 9 · 꺼내기 8 — apply_crane을 빈 설계에 입힌 것) · `crane_dock_fork` = **지금 설계가 도크에서 쓰는 포크**(있으면 배치 어림보다 먼저)
  · `crane_lines`(그 크레인을 쓰는 줄 · 범위 · 넣기/꺼내기) · `crane_check`(빠진 동작 · 표준에 없는 동작 · 되돌림 신호가 있는데 시간으로만 · 칸을 고정 번호로) · `crane_restep`(크레인을 쓰는 단계만 표준으로 — 앞·뒤·시작 조건 그대로,
  단계 수가 바뀌면 `shift_steps`, 칸 표 lock/put/take 맞춤; 칸 표가 없거나 한 줄이 다 하면 apply_crane). Api `design_crane_apply(name)` · 도구 gxw_crane(목록 = 장치 · 도크 · 표준 단계 · check / apply) · PLAYBOOK '[스태커 크레인 — 넣기·꺼내기 순서는 앱의 표준이다]'.
  **Twin-Cell에서 읽어 봄**(저장 설계 + 장면): **배치로 어림한 도크 쪽 포크(Right)가 지금 잘 도는 설계(Left)와 반대**였다 → 설계의 것을 따르게(그래서 dock_fork_from을 같이 준다). 그렇게 견주면 크레인 1의 두 줄은 표준 그대로,
  크레인 2의 꺼내기 줄만 다르다(7단계 — 도크에 내려놓는 끝부분). 갈아 끼운 설계는 다시 점검해 ok(마른 실행). **라이브에는 안 넣었다**(잘 도는 줄은 손으로 줄인 시간이 들어 있다 — 표준은 들기·내리기 1.0초).
  tests/test_flowrules.py. **확인 전**: 실제 AI가 이 도구를 쓰는 것 · 갈아 끼운 순서로 공장이 도는 것.
- **옮기는 길(출하 길 포함)의 단계 = 앱이 배치에서 만든다 — `flowrules.route_steps` · AI 도구 `gxw_route` · gxw_crane의 `ship`**(2026-11-26, 사용자: "출하 과정을 지금 앱이 감을 못 잡고 있다 — 컨베이어와 센서, 턴테이블이랑
  연계해야 하는데 그걸 계산 중인 거 같다"): AI가 좌표·방향으로 턴테이블·컨베이어 연계를 매번 계산하고 있었다. `route_steps(layout, ids, label, end, drive)` = 맞닿은 설비 차례를 따라 한 칸씩:
  받는 턴테이블이 들어오는 쪽을 향함(Limit까지) → 보내는 설비 + 받는 설비를 같이 굴림(받는 쪽 도착 센서 `_arrive` — 턴테이블 = 가운데 센서 · 컨베이어 = 가는 쪽으로 가장 먼 센서) → 턴테이블은 `SETTLE` 0.5초 멈춘 뒤 나가는 쪽으로 돌림
  (위에 있는 동안 Turn을 붙잡고 떠나면 놓음) · **도착 센서가 없는 컨베이어는 다음 설비까지 한 단계로 묶어 같이 굴림** · 끝이 Remover면 그 출력도 켜고 '센서 꺼짐 + 1.5초'. 방향은 `_roll_dev` —
  **태그의 원래 뜻(role Roll/Reverse)이 먼저**(이름은 사용자가 바꾼다: 한 롤러의 두 태그가 "WH Shipping bend | Run"(Roll) · "Aisle 2 link | East"(Reverse)였다), 턴테이블은 `turntable_move`. 도크처럼 이름으로 방향을 모르는 것은 `drive`로 정해 준다(crane_geom의 out).
  `ship_path(layout, crane, dest)` = 도크(나가는 도크가 따로면 그것 — crane_geom의 out_dock에 `part` 추가)에서 `matflow.carrier_graph` 위의 가장 짧은 길로 Remover 곁(1.6 m) 컨베이어까지(굴릴 출력이 없는 설비는 안 지남) ·
  `ship_standard` · `ship_apply`(꺼내기 줄의 크레인 동작 뒤를 갈아 끼움 — 바로 뒤의 '아무것도 안 켜고 기다리는' 단계는 남김). Api `design_crane_ship_apply` · 도구: gxw_crane의 cranes[].ship(path · steps · notes) + `ship: true`,
  **gxw_route {from, to, via}**(아무 구간이나 — 길을 못 찾으면 그렇게 답함) · PLAYBOOK '[옮기는 길 — 컨베이어·센서·턴테이블 연계는 앱이 계산한다]'.
  **Twin-Cell에서 만들어 봄**: 크레인 2 = Dock 2 → Table 3 → (Aisle 2 link) → Table 2 → Dispatch 1~4 → Remover 10단계 — **손으로 맞춰 잘 돌던 줄(11단계)과 켜는 출력·기다리는 센서가 거의 같다**(다른 것: Table 3의 도착 센서를 X9D로 — 지금 줄은 X9B 'At front').
  크레인 1 = Dock → WH Table → Dispatch link → Table 2 → … 9단계(지금 설계는 Table에 올린 뒤 '남쪽 출고 길' 줄에 넘긴다 — 줄을 나눠 쓰는 것은 그대로 둘 것). **라이브에는 안 넣었다.** tests/test_flowrules.py(턴테이블에서 꺾이는 길).
  **확인 전**: 실제 AI가 이 도구로 출하를 맞추는 것 · 만든 단계로 공장이 도는 것 · 같은 턴테이블을 쓰는 줄끼리의 시작 조건(겹치지 않게)은 여전히 AI·사용자 몫.
- **같은 설비를 두 줄이 쓴다 → 구역 잠금 — `flowrules.shared_zones`·`shared_lock` · AI 도구 `gxw_shared`**(2026-11-26, 사용자: "출고와 입고를 같은 컨베이어·센서·턴테이블 안에서 처리하려니까 자꾸 충돌이 나는 거 같은데
  이런 것도 가이드(AI 도구)를 앱에 미리 넣어 놓아서 과정을 간소화"): `line_use` = 줄마다 단계가 켜는 '부품이 타는 설비'(컨베이어·턴테이블 — 출력 → 설비) · 시작 센서가 놓인 설비(`_carrier_of_sensor`) · 조건으로 보는 다른 줄(단계·완료 레지스터의 cmp).
  `shared_zones` = 설비를 같이 쓰는 줄 쌍: 구역(그 설비를 처음~마지막으로 켜는 단계 za·zb) · status ok(서로 본다) | half(한쪽만) | open(아무도) · alias(시작 센서가 상대의 길 위 = 헛 시작) · risk high(턴테이블이 끼었거나 설비 둘 이상) | low(설비 하나 — 넘겨주는 자리일 수 있다).
  `shared_lock(spec, layout, pairs)` = open 쌍에 잠금(기본은 risk high만, pairs로 짚으면 그것만): 상대가 제 구역 안이면 못 들어감 — 구역이 1단계부터면 **시작 조건**에(`_zone_free` — = 0 | < lo | 또는(< lo, > hi)),
  아니면 구역 바로 앞에 **'길이 빌 때까지' 단계**(굴리는 출력 없음 · 턴테이블의 Turn만 붙잡음)를 끼우고 `shift_steps`. 단계 레지스터는 그 스캔에 바로 바뀌어(`MOV K1 D2xx`) 둘이 같이 들어가려 하면 래더에서 앞선 줄만 들어간다. 본 흐름(0)은 안 건드림.
  Api `design_shared_lock(pairs)` · 도구 gxw_shared(목록 — 기본은 ok 아닌 것 / apply · pairs · all) · PLAYBOOK '[같은 설비를 두 줄이 쓴다 — 입고·출고가 한 길에서 부딪칠 때]'(교착 = 한 줄이 상대의 구역 안에서 기다림).
  **Twin-Cell 저장 설계로 읽어 봄**: 쌍 32개(ok 9 · half 18 · open 5). open + high 3개 = **'셀2 Table 2·3 → Dock 2'(크레인 2 입고) ↔ '창고 구역 B' · ↔ 'WH Table → 북쪽'(WH Table을 같이 씀)** ·
  **'WH Table → 남쪽 출고' ↔ '크레인 2 꺼내기 → 출고'(Table 2 · Dispatch 1~4를 같이 씀)** — 서로를 전혀 안 본다. open + low 2개 = Lid line ↔ 조립·QC(Assembly — 넘겨주는 자리로 보여 앱이 안 건드림).
  잠금 3개를 넣은 설계는 검사·래더 만들기 통과(마른 실행, 단계 +3).
  **구간을 잘게 — 같이 움직이면서 안 부딪치게(같은 날, 사용자: "핵심은 출고와 입고가 가능한 한 동시에 진행되면서도 서로 간섭이나 충돌이 없게 … 이 공정에만 쓰이는 게 아니라 범용 가이드(AI 도구)를")**:
  처음 판은 '함께 쓰는 설비 전체'를 한 덩어리로 잠가 한쪽이 끝까지 빠져나가야 다른 쪽이 들어갔다 → `_pair_blocks` = **철도의 폐색 구간**: 두 줄이 그 설비들을 **같은 차례**로 지나가면 설비 하나하나가 구간(뒤 줄이 한 칸 뒤에서 따라감 —
  한 단계에서 같이 켜기 시작하는 설비는 한 구간), **반대 차례**(마주 봄)면 통째로 한 구간(가운데에서 마주쳐 둘 다 서지 않게). 구간마다 양쪽에 잠금(`_has_guard` — 시작 조건 또는 구간 바로 앞 '길이 빌 때까지' 단계의 조건이 `_zone_free(상대, 그 구간)`와 같음).
  status: open | partial · locked(앱 잠금 — 설계 `ui.locks[[a 이름, b 이름]]`에 적은 쌍) | ok · half(손으로 건 조건 — 안 건드림). 같은 자리에서 여러 줄을 기다리면 단계 하나에 조건만 더하고, 구간이 늘어 낡은 조건은 새것으로 바꾼다.
  `shared_unlock(pairs)`(앱 잠금 빼기 — '길이 빌 때까지' 단계 · 시작 조건의 상대 단계 비교) · 도구 gxw_shared에 way · blocks · `unlock`. PLAYBOOK도 '통째로 세우지 말고 구간으로'. tests: 같은 방향(구간 3 · 기다림 3) · 마주 봄(한 구간) · 풀기.
  **라이브 Twin-Cell에 넣음**(사용자: "넣어 봐"): 굵은 잠금 3 → 풀고 → 구간 잠금(16↔19 · 16↔20 = WH Table 한 구간 / **22↔23 = WH Table 2 | Dispatch 1+2 | Dispatch 3+4 세 구간**, 같은 방향).
  같이 잡은 버그 둘: ① 넘어가는 조건이 '또는'이면 **QA 상황판(qa_state)이 KeyError 'dev'로 죽었다**(wait_text · `flowgen.main_cond`가 '모두'만 풀었다) → 둘 다 '또는'을 읽게(tests/test_flowgen.py).
  ② **앱을 켠 뒤 처음 리셋하면 예전 창고 칸 표가 되살아났다**(`_stacker_clear` → `_stacker_save`가 'PLC가 비었네' 하고 파일에서 복원) → 랙은 비었는데 칸 표엔 팔레트 → 크레인 1이 빈 칸에서 '꺼내' 도크에 아무것도 없이 출고 줄이 4분 넘게 섬 → 비울 때는 되살리지 않는다.
  굵은 잠금으로 8분: 처음 4분 크레인 1에 4 · 크레인 2에 5장 적재, 그 뒤 출고에서 멈춤.
  **구간 잠금 + ② 고친 뒤 9분**: 잠금을 넣은 줄들은 움직였고(크레인 1에 4 · 크레인 2에 3장 적재, 잠금 때문에 선 곳 없음), **또 '크레인 1 꺼내기'의 10단계 'WH Dock → WH Table'에서 섰다**(X31을 160초 넘게 기다림 — ②만의 문제가 아니었다).
  그때 화면: 도크·WH Table 위에 팔레트가 없다 · 랙 맨 아래에 3장 · 칸 표는 2·3번만 참(찬 칸 2). 출력은 맞게 켜져 있다(Y55 From ASRS · Y82 Table Load · Y84 Turn, X4E 켜짐). **꺼낸 팔레트가 도크에 안 놓였거나 사라진 원인은 못 찾았다**(크레인을 하나씩 켜 보는 실험이 필요).
  그리고 이 줄이 서면 입고 전체가 선다 — 창고 구역 A·셀 창고 줄이 손으로 건 조건(D680 = 0 등 '상대 줄 전체가 0단계')으로 꺼내기 줄을 통째로 기다린다(half·ok 쌍). **입고·출고를 같이 움직이려면 이 통째 조건들을 구간 잠금으로 바꿔야 한다 — 아직 안 함.**
  **출고가 서던 진짜 원인 = 스태커 크레인은 Target Position이 0이면 Lift가 듣지 않는다**(같은 날, 사용자: "이어서 찾아" — 손으로 확인):
  ① 위에서 찍으니 랙에 3장 그대로 — 사라진 것이 아니라 **못 꺼낸 것**(칸 표만 '꺼냄') ② 크레인 1이 한 장 넣은 뒤 PLC를 세우고 gxw_try로 꺼내기를 한 동작씩: 목표를 1번 칸에 둔 채로는 끝까지 성공
  (포크 랙 쪽 → Lift(Moving Z 0.6초) → 거두기 → 55 → 포크 도크 쪽 → 내리기(도크 가운데 센서 켜짐) → 도크 → WH Table(X31 3.5초)) ③ **포크를 넣기 전에 목표를 0으로 떨어뜨리면 Lift를 켜도 Moving Z가 안 바뀌고 빈손으로 돌아온다**.
  라이브의 꺼내기 줄은 포크·들기·거두기 단계에 목표 값(sets)이 없어 그동안 0이었다(입고 줄은 단계마다 적어 잘 됐다). → `flowrules.crane_hold` = 설계가 쓰는 크레인 목표 레지스터를 **hold_sets**에(값을 안 주는 단계에서 마지막 값을 지킴),
  `scenegen.enforce`가 래더를 만들 때마다 입힌다(어느 공장이든) + 라이브 설계의 hold_sets에 D100·D116 추가 + PLAYBOOK의 크레인 문단에 그 사실. tests/test_flowrules.py.
  실험 요령(scratchpad의 m.py · retrtest.py 방식 — 다음에도 쓸 것): gxw_start → gxw_flow_state로 크레인 적재 완료를 기다림 → gxw_try(release false로 이어서) + camera로 사진. **목표 0이 '제자리 멈춤'이라는 것만 보고 넘어가지 말 것 — 그 상태에서 다른 축이 듣는지는 따로다.**
  고친 뒤 9분(재시작 없이): **크레인 1·2 꺼내기 줄이 돌았다**(크레인 2는 1번을 꺼내고 4번에 다시 넣음 · 크레인 1 꺼내기 줄은 한 바퀴) · 60초 넘게 선 곳은 모두 '상대 줄이 끝날 때까지'(65~90초).
  **통째 잠금 → 구간 잠금 `shared_refine`**(사용자: "출고 라인이 완전히 마무리되지 않아도 입고가 남는 컨베이어나 센서·턴테이블을 거쳐 입고를 할 수 있는 상황이면 동시에 진행되어야 하는 게 핵심"):
  설비를 같이 쓰는 쌍(ok · half)에서 시작 조건·넘어가는 조건의 `상대 단계 = 0`만 빼고(그것뿐이던 기다림 단계는 0.1초 · `= 5` 넘겨받기·범위 비교는 그대로) ui.locks에 올린 뒤 shared_lock으로 구간마다 잠근다.
  같이: **자원 = 줄이 움직이는 설비 전부**(`line_use` — 컨베이어·턴테이블뿐 아니라 크레인·집게; 출력 + 아날로그 sets, Emitter·Remover 제외) · **옮기는 설비 곁 2.5 m의 컨베이어는 그 설비를 쓰는 동안 같이 찬 것으로**(크레인이 도크에 내려놓는 동안 도크 출력은 꺼져 있다)
  · **'같은 방향'은 들어가는 차례와 나가는 차례가 두 줄에서 모두 같을 때만**(미리 돌려 두는 턴테이블 때문에 마주 보는 길을 같은 방향으로 본 적이 있다 — 그러면 가운데에서 마주친다). 도구 gxw_shared `refine` · Api `design_shared_lock(pairs, "refine")` · PLAYBOOK.
  **라이브 Twin-Cell의 창고 쪽 줄(15번 뒤)에 넣음**: 통째 조건 22개 → 12쌍 구간 잠금(크레인 1 입고 ↔ 꺼내기 = 크레인 + 도크 한 구간 · 북쪽 입고 ↔ 크레인 1 꺼내기 = 도크 + WH Table 한 구간 · 출고끼리 = 설비마다) — locked 15 · 검사·래더 통과. **넣은 뒤 도는 것은 아래 지켜보기.**
  **그래도 입고가 출고를 기다렸다**(사용자 화면: 아래 Dispatch에 출고 팔레트가 가는 동안 위쪽 입고 팔레트가 서 있음 — "가만히 출고가 끝나기만 바보같이 기다리는 게 아니라"):
  '창고 구역 A' 4단계의 넘어가는 조건이 모두(D580<1, **D680=0, D660=0**) — 두 꺼내기 줄이 통째로 끝나야 RFID 앞에서 떠났다. 구역 A는 꺼내기 줄과 **같이 쓰는 설비가 하나도 없어** shared_zones의 쌍이 아니었고 refine이 못 봤다.
  → `shared_refine`이 **설비를 같이 쓰지 않는 줄을 통째로 기다리는 `= 0`**도 뺀다(그 상대 줄이 앱 구간 잠금으로 지켜지는 줄 — ui.locks · 이번에 바꾼 쌍 — 일 때만; 다음 줄로 넘기는 `<1`·범위 비교는 그대로).
  라이브에 넣음: 구역 A → 크레인 1·2 꺼내기 대기 2개 · 크레인 2 꺼내기 → 구역 B 대기 1개. 남은 손 조건(구역 B 1단계의 `D680<8` 같은 범위 비교)은 그대로다.
  그다음: 구간 잠금이 다 걸린(locked) 쌍에 남은 **손으로 건 범위 비교**(상대 단계 `<`·`>` — 앱 잠금·'길이 빌 때까지' 단계의 것은 빼고)도 `shared_refine`이 뺀다(라이브: 크레인 1 꺼내기 ↔ 크레인 2 꺼내기 1개).
  구역 A 4단계의 `D580 < 1`(구역 B가 완전히 빌 때까지)은 그대로 — 구역 B가 WH Table 위에서 팔레트 한 장을 붙잡는 완충이라(순서 회로 하나 = 팔레트 하나) 구간으로 못 쪼갠다.
  **멈춰 있는 단계도 점유다 · 넘겨받는 줄의 길 예약**(같은 날, 사용자: "동시 진행은 어느 정도 되는데, 턴테이블이 물체가 중앙에 위치하기도 전에 돌아서 공정이 망가졌다"):
  원인 = 구간의 점유를 '그 설비를 굴리는 단계'로만 봤다 → 구역 B가 팔레트를 WH Table에 올려 자리 잡기(5)·붙잡기(6) 중인데 잠금은 3~4단계만 막아, 크레인 1 꺼내기·셀2 줄이 그 턴테이블을 돌렸다.
  `line_use`: ① 아무것도 굴리지 않는 단계(자리 잡기 · 붙잡기 · '길이 빌 때까지')는 물체가 있던 설비(마지막 도착 센서의 설비, 모르면 앞 단계가 굴리던 것)를 그대로 점유
  ② 크레인은 도크가 2.5 m 밖이어도 그 줄이 쓰는 가장 가까운 컨베이어(6 m 안)를 같이 점유 ③ `hold`·`next` = 줄 Y가 '줄 X가 붙잡는 단계 v일 때'(`X 단계 = v`) 시작하면 Y의 첫 걸음(붙잡은 설비를 떠나 처음 닿는 설비).
  `_reserve(X, L)`(shared_zones가 쌍마다) = 그 첫 걸음 가운데 **L이 마주 오는 것**(L이 붙잡는 설비보다 먼저 쓰는 설비)만 X의 붙잡는 단계에 얹는다 — 구역 B(테이블에 붙잡음) → 북쪽 줄(도크) ↔ 크레인 1 꺼내기(도크 → 테이블)가
  서로 영영 기다리는 교착을 막는다(도크 + 테이블 한 구간: 구역 B 3~6 ↔ 꺼내기 1~14). 같은 쪽으로 가는 길(Dispatch)은 얹지 않는다(뒤따라가면 됨).
  점유가 넓어져 낡은 잠금은 partial로 보이고 `gxw_shared {apply}`가 새 구간으로 바꾼다. 라이브에 넣음(5쌍 갱신 · locked 15). tests/test_flowrules.py(붙잡는 단계 점유 · 예약).
  **'아무것도 안 굴리는 단계 = 그 자리에 있다'로 보므로, 물체가 떠난 뒤 제 일만 하는 단계는 그 설비의 출력을 하나라도 켜야 다른 설비로 옮겨 간 것으로 읽힌다.**
  **턴테이블 위에 서는 물체는 정중앙에 — 앱의 기본**(같은 날, 사용자: "턴테이블은 물체를 정중앙에 두는 게 기본 중의 기본이다. 앱에 박아 넣어라"): `turntable_guard(spec, layout, ts)`의 첫 걸음 ⓪ —
  가운데 센서까지 받고 그 턴테이블 위에서 서는 단계(다음 단계가 그 턴테이블을 굴리지 않거나, 굴리면서 돌림을 바꾼다) 뒤에 '가운데까지 마저 올리기'(같은 출력으로 `tt_center_sec(ts)` = 길이 반 0.5 m ÷ (0.45 m/s × 배속) — 4배속 0.28초;
  가운데 센서는 물체의 **앞 끝**에서 켜진다) + '멈춰 자리 잡기'(굴림 없음 `SETTLE`)를 끼운다. 그대로 굴려 지나가는 단계 · 이미 시간으로 마저 올리는 단계가 있으면 그대로(다시 해도 같다). 돌리기 시작하는 단계에서는 그 턴테이블의 굴림을 늘 끈다.
  `scenegen.enforce`가 배속(`fio_speed`)과 함께 래더를 만드는 모든 길에서 입힌다(AI·사용자·설계 고치기 누가 고쳐도). 끝(앞/뒤 Limit) 센서로 받는 단계는 건드리지 않는다.
  라이브: 크레인 2 꺼내기(WH Table 3 · WH Table 2) · 크레인 1 꺼내기(WH Table) 세 곳에 들어감(단계 256 → 259) — 단계가 밀려 잠금 2쌍을 다시 맞춤(`gxw_shared {apply}`). 0.28초는 팔레트(1 m) 어림 — 화면으로 미세 조정.
  enforce는 설계가 저장될 때 입혀지므로, 규칙을 새로 넣은 뒤엔 설계를 한 번 저장시켜야 한다(이번엔 gxw_design_apply로 ui 한 칸을 적어 저장시킴).
  **고친 뒤 9분 지켜봄**(점유·교착 규칙 + 정중앙): 크레인 1 적재 11 · 크레인 2 적재 10(그 전 지켜보기는 2~3) · 꺼내기 두 줄도 돎 · 60초 넘게 선 곳은 '구역 A가 빌 때까지' 63초뿐. 턴테이블이 정중앙에 서는지는 화면으로 확인 전.
  `_pair_blocks`의 '같은 방향' = 들어가는 차례는 엄격히, **나가는 차례는 같아도 됨**(두 설비를 한 단계에서 같이 놓는 것 — 예전엔 이것을 마주 봄으로 봐 통째로 잠갔다: 남쪽 입고 ↔ 크레인 1 꺼내기가 구간 2개로 나뉨).
- `blocksense.py` — **구간 센서: 센서를 더 놓고 · 옮기고 · 감지 거리를 맞춘다 · AI 도구 `gxw_block_sensors`**(2026-11-26, 사용자: "좀 더 빠릿빠릿한 출고 입고 동시 진행을 위해 추가적인 센서가 필요하거나 기존 센서의 위치나 설정 조정이 필요하면
  앱이 알아서 센서 추가나, 센서 위치 조정, 설정값 조정 등을 수행하도록 하는 기능도 앱에 가이드로 박아 넣어(AI 도구 추가)"): 구간 잠금은 도착을 알 수 있는 곳마다 구간을 나누므로 센서가 모자라면 구간이 굵다.
  `plan(spec, layout, settings)` = add(두 줄이 같이 쓰는 컨베이어·턴테이블인데 그 위에 부품 센서가 없고 한 단계가 옆 설비와 같이 굴림 → `combos.sensor_template`을 본떠, 2.2 m 이하·턴테이블은 가운데 · 긴 것은 Forward 끝 0.35 m 안쪽; 위치 결정기 1 m 안은 뺌)
  · move(물체가 서는 컨베이어의 도착 센서가 들어오는 끝에서 1.15 m(물체 1 m + 0.15) 안 → 선 물체의 꼬리가 앞 설비에 걸쳐 앞 구간이 실제로 안 빔 → 가는 쪽으로; 컨베이어가 짧으면 fixable False)
  · range(같이 쓰는 길의 확산형 센서 Range가 컨베이어 가운데에 못 미치거나 옆 컨베이어까지 닿음 — `RANGE_MAX` 안에서). `scene_ops`(add_parts · move_parts · write_settings 모양) ·
  `use_sensors`(한 단계가 둘 이상을 같이 굴리는데 사이 설비에 설계가 안 쓰는 센서가 있으면 '그 센서까지'(그 설비까지만 굴림) + 원래 단계로 나눔 → shift_steps) → 그 뒤 `shared_lock`이 구간을 다시 잡는다.
  Api `design_block_sensors({apply, ids, test, use})`(test = '<장면> (센서 조정 시험).factoryio' 사본에만 · 원본이면 백업 + `project_set_scene(remap)` + need_reopen · use = 단계 나누기 + 잠금 → `_design_commit`).
  도구 gxw_block_sensors(찾기 → apply → gxw_fio_refresh → use → gxw_start) + PLAYBOOK + items.js AGENT_NOW·AGENT_DID. tests/test_blocksense.py.
  **Twin-Cell에서 찾은 것**: 센서 추가 7곳(PL Loaded pallet · Inbound merge · WH Dispatch link · WH Shipping bend · WH Inbound release · Dispatch 1 · Dispatch 3), 옮기기·감지 거리 0. **사본 장면에 7개를 넣는 것까지 확인**(새 입력 XAD~XB3).
  **원본에 넣고 돌림**(사용자: "넣고 돌려 봐"): Factory IO가 7개 든 장면을 열었다. **처음엔 7개 모두 5분 동안 한 번도 안 켜졌다** — 본뜬 센서가 벨트 컨베이어 것(컨베이어보다 0.625 m 위)이라 롤러 위 팔레트(낮다) 위로 지나갔다.
  → `blocksense._template(layout, C)` = **같은 종류의 컨베이어(prefab 앞 6글자: Roller · BeltCo)에 놓인 확산형 센서의 가장 흔한 놓임새**(이 장면의 롤러: 옆 0.5 m · 0.375 m 위)를 본뜬다. 넣어 둔 7개는 높이만 0.625로 낮춤(move_parts y) → 7개 모두 팔레트가 지날 때 켜짐(XAD 8 · XAE 14 · XAF 4 · XB0 4 · XB1 10 · XB2 2 · XB3 2번 바뀜).
  **넣은 센서는 단계를 나누기 전에 켜지는지부터 본다**(못 보는 센서로 나누면 그 줄이 영영 선다) — 값이 몇 번 바뀌는지 세는 것으로 충분(scratchpad의 sens.py 방식: gxw_read_devices를 0.25초마다).
  **출하 줄을 촘촘히**(같은 날, 사용자: "출하 라인은 물체 간 간격을 좀 더 가깝게 해도 되니까 … 좀 더 촘촘하게 출하 컨베이어로 내보내도 된다"): use로 Dispatch 1(XB2) · Dispatch 3(XB3) · WH Dispatch link(XAF)에서 단계를 나눔 →
  출하 세 줄(남쪽 출고 · 크레인 1·2 꺼내기)의 구간이 Table 2 | Dispatch 1+2 | Dispatch 3+4(3개)에서 **Table 2 | Dispatch 1 | 2 | 3 | 4(5개)**로. 같이 잡은 것 셋:
  ① `line_use`: 턴테이블의 **돌림만 붙잡은 단계는 굴리는 것이 아니다**(물체는 있던 자리 — 돌림 출력만으로 '그 턴테이블로 옮겨 갔다'고 읽었다) · 턴테이블 제 끝 센서(At front)로 받으면 그 턴테이블이 있는 자리
  ② `shared_lock`: '길이 빌 때까지' 단계가 붙잡는 돌림은 **다음 단계도 그 돌림을 쓸 때만**(이미 떠난 Table 2의 돌림을 Dispatch 대기 내내 붙잡아, Table 2가 계속 그 줄 것으로 보이고 구간이 '마주 봄'으로 굵어졌다)
  **그런데 공정이 망가졌다**(사용자: "컨베이어랑 연계 못해서 계속 멈추고 공정 망가지잖아"): 원인 = `flowrules.belt_rules`의 '흐름이 기다리는 센서가 없으면 그 벨트의 끝 센서로' — 구간 센서를 놓자 enforce가
  `XAD 꺼짐 → Y4A`(PL Loaded pallet) · `XAF 꺼짐 → Y50`(WH Dispatch link) · `XB0 꺼짐 → Y85`(WH Shipping bend) = **센서가 비면 늘 돈다**를 만들어, 그 컨베이어들이 줄의 순서와 상관없이 돌았다(싣는 중인 팔레트를 밀어냄).
  → belt_rules는 ⓐ 흐름이 **실제로 기다리는** 센서만(안 쓰는 센서로는 규칙을 안 만든다) ⓑ **두 줄 넘게 단계로 굴리는 벨트(같이 쓰는 길 = 잠금 구간)는 건드리지 않는다.** 라이브의 그 규칙 셋은 뺌(rules 43 → 40).
  **장면에 센서를 넣으면 enforce가 설계에 무엇을 더하는지(rules · cont_outs) 꼭 견줘 볼 것.** 그리고 그 무렵 **앱의 QA AI(claude -p --mcp-config)가 14:24에 떠서 같은 공장을 고치고 다시 시작하고 있었다**(내가 앱을 다시 켜 부모 없이 남음 — 14:33에 설계가 저장됨) — 밖에서 일할 때는 앱 QA의 자동 고치기가 쉬고 있는지(조작 도구를 10분 안에 불렀는지) 볼 것.
  참고: Dispatch 1~3(Y56·Y57·Y58)은 cont_outs(늘 돎)라 그 위의 '길이 빌 때까지'는 팔레트를 실제로 세우지 못한다 — 출하 줄의 진짜 문은 Table 2 → Dispatch 1 들머리다(출하는 붙어 가도 된다는 사용자 말과 맞음).
  **규칙 셋을 뺀 뒤 13분 30초 이어 돌림(리셋 없이)**: 크레인 1 적재 15 · 크레인 2 적재 15 · 크레인 1 꺼내기 → 출고 11 · 크레인 2 꺼내기 → 출고 11 · 마지막 4분 동안 60초 넘게 선 줄 없음(그 앞 9분도 45초 넘게 센서를 기다린 창고·출하 줄 없음).
  그 바로 앞 9분 지켜보기 끝에 보인 60~97초 대기(크레인 2 꺼내기 28단계 등)는 다시 나오지 않았다 — 원인은 못 봄. 턴테이블 정중앙·출하 간격은 신호로만 봤고 화면으로는 확인 전.
  ③ `use_sensors`: 바로 앞이 기다림 단계면 그 앞의 굴리던 단계를 출발점으로. use는 한 번 더 부르면 남은 것(잠금이 돌림을 놓은 뒤 보이는 Dispatch 3)을 마저 나눈다. 라이브: 단계 259 → 274 · locked 15.
  주의: ui.sorts의 보낼 곳 `base`에는 예전 `= 0` 조건이 남아 있다 — [여러 곳으로 나누기]·창고 고르기로 분류를 다시 적용하면(sort_ops) 시작 조건에 되살아난다(그때 gxw_shared refine을 다시).
  기본 장면 21개에 shared_zones·shared_lock을 돌려 오류 없음(다만 기본 장면은 줄이 한두 개라 같이 쓰는 쌍이 2개뿐 — 범용성의 근거는 시험 + Twin-Cell).
- **창고 둘레까지 배치에서 — 어떤 설계에도**(2026-11-25, 사용자: "stacker도 주변 컨베이어랑 센서랑 warehouse 위치랑 기본적으로 연계해서 움직임을 완성", "지금 설계뿐만 아니라 어떤 설계에서도"):
  `crane_geom` 추가: `dock_part` · **나가는 도크**(`out_dock` — 같은 자리 앞뒤 0.6 m · 랙 쪽 0.5~2 m의 로딩 컨베이어 + 1 m 안 센서(없으면 시간 3초) + 그 너머 출구 컨베이어) · `entry`(들어오는 도크 너머의 입구 컨베이어).
  `dock_approach`(도크 축 2.2 m 안의 **턴테이블** — Factory IO 턴테이블: 0°면 굴림 축 = f, Turn = 90° 축 (−fz, fx), Load(roll) = + · Unload(reverse) = − (Twin-Cell WH Table의 쓰던 줄로 확인);
  `turntable_move`(방향 → 돌림 여부·굴릴 출력) · 가운데 센서 · 붙은 길: 턴테이블 쪽으로 보내는 컨베이어 = 들어오는 길(그 끝 센서 = 넣는 줄 시작), 나머지 = 나가는 길) · `approach_steps`(들어오기: 들어오는 쪽 향함 → 받기 → 자리 잡기 → 도크 쪽으로 → 도크로 / 나가기: 도크 쪽 → 도크에서 받기 → 출하 쪽으로 → 내보내기)
  · `rack_cols`(곁의 랙 모듈 × 3, 9까지). `apply_crane`이 배치에서 만들 때 이것들을 쓴다: 나가는 도크가 따로면 꺼내기는 쉬는 자리에서 **랙 쪽 포크**로 거기에 놓고 → 나가는 도크 + 출구 컨베이어로 내보냄.
  기본 장면이 태그를 "Moving Z"처럼 신호 이름만 쓰면 설비 이름을 '집게 N' · '스태커 크레인 N'으로(stacker.cranes도).
  **Factory IO 기본 장면 21개 + 이 PC 장면 2개를 빈 설계에서 unit_setup → 모두 래더 검사 통과**: Twin-Cell(조립 2 · 옮겨 싣기 2 · 창고 2 — 턴테이블 길 포함) · Automated Warehouse(창고: 들어오는 도크 X1 → 칸 / 꺼내 나가는 도크로) · 탱크 공장(창고 · 집게) · Pick & Place(Basic) · Assembler(옮겨 싣기).
  **아직 앱이 알아보지 못하는 설비**: Palletizer · 3축 Pick & Place XYZ · Production Line의 로봇·가공기 셀 · 분류(푸셔·피벗 암 — 무엇을 밀지 기준이 필요) · 엘리베이터 — 그 장면들은 줄을 못 만든다. 기본 장면 창고가 Factory IO에서 실제로 도는지는 확인 전.
- **남은 설비들도 태그의 원래 뜻(role)으로**(2026-11-25, 사용자: "Palletizer · 3축 · 로봇 셀 · 분류 · 엘리베이터도", "rfid도 분류·물품 확인을 위해 넣은 거니까 임의로 AI가 기준을 정해 분배하고 나중에 유저가 정하게"):
  기본 장면 21개의 태그 role을 읽어 맞춤(scratchpad survey_units.py) — MachiningCenter start/isBusy/produceLids · Pusher Front/Back · PopUpWheelSorter Left/Right/Forward · ChainTransfer group_roll/divertleft/divertright · PivotArmSorter Turn/Rotate ·
  Elevator Roll/Reverse/enterSensor/Platform · RFIDReader Execute/Command/Read data/Status(이름으로).
  `machines`·`machine_line`(입구 센서('entry' 이름 먼저)에 원료 → Start + Produce Lids(이름에 base가 없으면) → Busy 켜짐 → **Busy 꺼질 때까지 Start 붙잡음** → 나감 센서) + 입구로 보내는 벨트는 입구가 빌 때(rules).
  `diverters`·`diverter_rules`(설계가 안 쓰는 분류 설비 → rules: 앞의 부품 센서(1.8 m) + 기준 — 비전(3.5 m)이면 **색**(파랑 1~3 · 초록 4~6 · 금속 7~9, 설비마다 다른 색) / 없으면 라이트 커튼 '높음' / 없으면 6 m 안 **RFID 번호 짝수**; 휠·체인은 굴림도) — 모두 '임의로 정한 기준', [설비 설정]에서 바꿈(짝/홀은 routines의 even/odd).
  `rfid_readers`·`rfid_line`·`rfid_setup`(물품이 리더 앞 센서에 서면 Command = 1(일련번호) → Execute 0.3초 → 떠날 때까지; Command는 hold_sets). `nostd_units`(엘리베이터 · 팔레타이저 · 아날로그 3축 집게 — 앱 표준 없음, unit_map status 'ai').
  unit_setup · check · unit_map에 모두. **빈 설계에서**: Production Line 가공기 둘 · Separating Station 푸셔 둘(색) · Sorting by Height 체인(높이) · Twin-Cell 가공기 넷·RFID 넷·분류 · 탱크 공장 가공기 둘·푸셔 — 모두 래더 검사 통과.
  남은 것: 기준 센서가 없는 분류(Converge Station 체인 · Sorting Station 피벗 암 · Sorting by Weight 휠 — 저울 값의 단위를 몰라 기준을 못 정함) · 합류용 휠(Twin-Cell Feed merge 등)도 빈 설계에선 색 분류로 잡힌다(어림) · Factory IO로 돌려 본 것 없음.
- **구조가 바뀌면 흐름을 처음부터 다시**(2026-11-25, 사용자: 직접 위치 보정으로 설비 42개를 옮기고 하나를 뺀 뒤 배치도 흐름 선이 엉키고 QA가 "공정 설계가 없어" — "QA에서 구조를 바꾸면 다시 흐름도를 AI가 짜도록"):
  원인 = 예전 설계가 뺀 장치(Y20)를 '늘 켜 둠'에 갖고 있어 설계 검사에 걸림(그래서 '설계 없음') + 흐름 선은 예전 단계 그대로.
  `flowauto.rebuild(scene, layout, old, ts)` = suggest(+ unit_setup — `suggest`에 ts 인자) → 예전 설계에서 시작/정지 단추·stop_nc·ui(flows·sorts·routines·templates 빼고)만 물려받음.
  `Api.design_rebuild`(_heal_scene → rebuild → _design_commit(새 열쇠 set · 사라진 열쇠는 비움), 되돌리기) · AI 도구 **gxw_flow_rebuild** · PLAYBOOK [구조가 바뀌면].
  **스스로 알아챔**: `Api._struct_check`(qa_state가 3초에 한 번 — 매핑 장면 파일 시각이 바뀌면 `layout_diff`) → `qa_state.structure_changed {id, n, text}` → 화면(items.js)이 AI가 쉬면 한 번 `qaAgentAsk`("구조가 바뀜 — 흐름을 처음부터 다시 짜기").
  직접 위치 보정 끝(`manual_fix_end`)·배치도 설비 옮기기(`layout_move_apply`)는 제 글로 AI에게 가므로 `_struct_seen`으로 겹치지 않게 하고, 그 글에도 '⓪ 먼저 gxw_flow_rebuild'.
  사용자가 바꾼 Twin-Cell 장면으로 마른 실행: 예전 설계 무효(Y20) → rebuild 본 흐름 13단계 + 줄 18개, 래더 통과 · 조립2·옮겨싣기2·창고2·가공기4·분류7 ok. **라이브에는 안 넣음**(앱 AI가 일하는 중).
  **이어서(같은 날)**: 사용자가 다시 켜도 "저장된 설계를 읽지 못했습니다: 늘 켜 둘 설비 Y20이 이 장면에 없습니다"(`_part_ctx`) — 설계를 읽는 곳은 오류만 냈다(치우기는 qa_start에서만).
  → `Api._design_repair`(`_design()`·`_part_ctx`가 설계를 읽을 때마다): 지금 장면으로 normalize가 안 되면 ① `_heal_scene` ② 그래도 안 되면 `design_rebuild` — 같은 장면 시각·설계에는 한 번만(`_repair_key`, `_repairing`으로 되풀이 막음),
  `qa_state.repair_note` → 화면 알림 + QA 기록 '앱: …'. tests/test_designfix.py. **라이브에서 확인**: 앱을 다시 켜고 설계를 읽자 Y20만 치워선 안 맞아 흐름을 처음부터(본 흐름 13단계 + 줄 18개) 다시 잡았고 저장된 설계가 맞게 됐다.
  **잘못(같은 날)**: `_design_repair`가 치워도 안 맞으면 `design_rebuild`로 처음부터 다시 짜게 했더니, 앱을 다시 켤 때 Twin-Cell의 다듬은 설계(분류·시간·손본 단계)를 버리고 자동 흐름으로 바꿔
  **첫 분류도 못 했다**(사용자: "지금 구조 바꾸고 제대로 첫 번째 분류도 못 하고 있는데 무슨 정지됐다고 뜨냐"). → 이제 고치기는 **치우기(_heal_scene)까지만**, 그래도 안 맞으면 설계는 그대로 두고 앱 AI에게 '그 부분만'(_struct_pending).
  AI 글·PLAYBOOK·gxw_flow_rebuild 설명도 '지금 설계를 바뀐 배치에 맞춘다 · 처음부터는 사용자가 원할 때만'. **예전 설계는 앱 메모리의 되돌리기에만 남아 있었다**(설계 파일은 덮였고 백업이 없다) —
  교훈: 설계를 통째로 바꾸는 일은 설계 파일을 먼저 백업할 것(scene_spec_save에 백업 없음).
- **벨트가 이유 없이 서는 것은 누가 고쳐도 앱이 막는다**(2026-11-25, 사용자: "진짜 컨베이어 무지성으로 멈추는 건 알아서 수정하게 못 하냐?"): `scenegen.enforce` =
  flowrules.continuous_ops(연속 투입 · 흐르기만 하는 벨트 · 흐름의 벨트 규칙) + turntable_guard를 **`scenegen.from_spec`(설계 → 래더를 만드는 모든 길 — 10곳)과 `Api.scene_spec_save`** 앞에서 늘 입힌다.
  예전엔 QA를 켤 때만(unit_setup) 입혀서, 그 뒤 앱 AI·설계 고치기·사용자가 고친 설계에서 다시 빠질 수 있었다. 설정 `enforce_flow` False로 끈다. 실패하면 설계 그대로.
  Twin-Cell 설계에서 벨트 규칙을 지우고 연속 투입을 꺼 본 설계 → enforce 뒤 끊김 0, 두 번 해도 같음.
- **QA가 넋 놓고 있던 원인 = 조작 도구의 10분 쉬기가 앱 자기 AI에도 걸렸다**(2026-11-25, 사용자: "QA에서도 넋 놓고 있다는 거잖아"): mcp_server.call이 control 도구를 부를 때마다 `_agent_hold` 10분 →
  화면의 자동 고치기(`qaItemAuto`)·단계 넘기기가 쉰다. 앱 자기 AI(qaagent·apiagent)도 같은 창구를 써서 **그 AI가 끝난 뒤 10분 동안 QA가 아무것도 안 했다**(밖에서 내가 부른 것도 같음).
  고침: 앱 자기 AI가 도는 중(`_agent.state` starting/running)에 부른 것과 보기만 하는 도구(`HOLD_FREE`: app_view·screenshot·burst·views·flow_state·cameras)는 쉬기를 걸지 않는다. 앱을 다시 켜야 적용 — 그때 앱 AI가 일하는 중이라 다시 켜지 않았다.
- **지켜보기만 하지 않기**(2026-11-25, 사용자: 앱 AI가 '공장을 지켜보는 중(길어야 90초)'인 화면 — "공장을 지켜본다는데 대체 저 꼴 나고 있는 걸 왜 가만히 지켜본다는 건데"):
  `gxw_watch`가 **문제가 보이면 곧바로** 돌아온다(`until_problem` 기본 켬): 줄이 센서를 기다리며 `stall`(15)초 넘게 섬 · 아이템 stopped/lost · 헛도는 설비(timing) → `problem` + `next`("더 지켜보지 말고 지금 고칠 것").
  PLAYBOOK '보기만 하지 않는다'. 가짜 상태로 0.1초 만에 돌아오는 것 확인. **턴테이블 가드는 라이브 Twin-Cell에 넣었다**(4곳, 사용자 승인) — 그 뒤 내가 공장을 처음부터 다시 돌려 지켜보는 동안 앱 AI도 같은 공장을 고치고 있었다:
  **앱 AI가 일하는 동안 밖에서 gxw_start·리셋을 하지 말 것**(서로의 실험을 깬다).
- **턴테이블은 가운데에서 멈춘 뒤에만 돌린다**(2026-11-25, 사용자: "물체가 중앙에 올 때까지 기다렸다가 돌리게 — 안 그러면 각도가 어그러지고 엎어진다, 앱 자체 기본으로"):
  `flowrules.turntables`(role turn · roll/reverse · limitSwitch0/90 · frontLimit/backLimit + 0.45 m 안 가운데 센서) · `turntable_guard` = 모든 줄에서 돌림 출력이 바뀌는 단계마다:
  그 단계의 굴림을 끄고(돌리는 동안 안 굴림), 앞 단계가 **받는 중**(그 턴테이블의 가운데·끝 센서를 기다림, 또는 그 뒤의 시간 '안착')이었으면 '멈춰 자리 잡기(가운데)' `SETTLE` 0.5초(굴림 없음)를 끼운다 — 내보내던 중(다른 센서를 기다림)이면 비어 있으니 안 끼움.
  끼우면 `shift_steps`가 그 줄의 단계 번호를 보던 곳(다른 줄의 cmp · rules · sorts · 창고 칸 표 lock/put/take)을 민다. unit_setup(마지막에) · check · PRINCIPLE.
  `approach_steps`의 자리 잡기도 굴림 없이 SETTLE. 라이브 Twin-Cell 설계를 마른 실행: 4곳(WH Table 2·3 받은 뒤)에 끼우고 래더 통과 — **라이브에는 아직 안 넣음**(앱을 다시 켜고 QA를 켜면 design_units_apply가 넣는다).
  처음 판은 '내보낸 뒤'에도 '가운데에 올 때까지'를 끼워(빈 턴테이블에서 영영 기다림) 마른 실행에서 잡아 고침.
- **진단에서 끝내지 않기**(2026-11-25, 사용자: 앱 AI가 "턴테이블을 돌리는 단계와 꺾이는 컨베이어가 설계에 아예 없습니다"로 끝낸 화면 — "단계가 없으면 래더 수정해서 단계를 맞추겠다고까지 진행해야지 여기서 끝내는 게 맞냐"):
  PLAYBOOK의 [사용자의 요청을 받았을 때]에 '진단에서 끝내지 않는다'(빠진 단계·설비·컨베이어 = 할 일 → gxw_units → 설계에 넣기 → gxw_start로 확인, "없습니다"로 끝나면 실패).
  화면 `qaAgentDiagOnly`(items.js): 끝난 일이 고친 도구 0번(AGENT.fixes) · 마지막 말(`AGENT.lastText`)에 없습니다·빠진·안 돌·쓰지 않 … · 물어본 요청 아님 · 이 요청에 아직 안 이음이면 앱이 **한 번** `qaAgentAsk`("방금 찾은 것을 그대로 고쳐라 …")로 이어서 시킨다(그 일은 다시 잇지 않음).
  미리보기에서 판정 다섯 경우(진단만 · 고침 · 질문 · 이어서 시킨 일 · 정상) 확인. `flowrules.ROLES`에 턴테이블(받기 → 돌림(Limit) → 내보내기 → 되돌림).
- **앱을 켜면 Factory IO 전체 화면이 앱을 덮었다**(2026-11-25, 사용자: "자꾸 앱 켰는데 factoryio 전체화면이 뜬다 제대로 앱 안에 이식해라"): `Embed`가 Alt+Enter를 **앱을 켠 뒤 한 번만** 눌러
  새로 고침·다시 켜진 Factory IO는 전체 화면으로 남았고, 떼면(앱 끌 때) 다시 Alt+Enter로 전체 화면으로 돌려놓아 다음 시작이 또 전체 화면이었다.
  고침(fioembed.py): Alt+Enter는 **창(hwnd)마다 3번까지 3초 간격** · 뗄 때 전체 화면으로 되돌리지 않음(테두리 있는 최대화). tests/test_embedfull.py. **Factory IO를 다시 켜서 바로 붙는지는 확인 전.**
  **PC 설정(레지스트리 등)은 건드리지 말 것** — 처음엔 Factory IO의 Unity 화면 설정(레지스트리)을 창 모드로 바꾸게 했다가 사용자: "왜 pc 레지스트리를 쳐 건드리냐. 앱을 고치라니까" → 코드를 빼고 값을 원래(1)로 되돌렸다.
- `matflow.py` + `web/matflow.js` — **재료 흐름 = 배치도 흐름 선의 기본**(2026-11-25, 사용자: "흐름만들기를 … 선으로 그어서 이을수 있게", "배치도 흐름선을 emit에서 나오는 재료를 기준으로 … pickandplace에서는 결합이나 이동(pallete, box등)을 선택, pusher나 blade 등에서는 분류여부를 선택, stacker에서는 적재 표시, 결합되면 결합된 재료의 흐름선과 같이 이어서", "qa랑 처음에 factoryio 파일 불러와서 레더 구성할떄 둘다", "출하라인은 적재소(warehouse, stacker 등)를 시작점으로 경유 장비·컨베이어를 걸쳐서 도착지를 또다른 적재소나 remover, 또다른 컨베이어로"):
  배치만으로(AI 없이) `build(layout, read_settings, cfg)` = Emitter마다 재료 줄(이름은 Emitter의 Parts/Bases — 원료·베이스·뚜껑·상자·팔레트, 받침만 내면 carrier) → flowauto._walk로 따라가기 · 분류 설비(푸셔·멈춤 날·휠·턴테이블 …)는 sort|pass(분류함이면 갈래 줄 = 같은 재료의 점선 줄, 세 겹까지)
  · 집게(PickNPlace·Gantry …)는 3.2 m 안에 닿는 재료 줄 둘 → 받는 쪽(받침 우선, 없으면 더 멀리 가는 줄) · 놓는 쪽 → combine(결합)|move(싣기)|none — 놓는 줄은 거기서 끊기고(cut) 받는 줄 곁에 나란히 끝까지(merge, 받는 줄이 또 실리면 그다음까지)
  · 창고(StackerCrane, 도크 = flowrules.crane_geom)는 store|pass · **출하 라인** `cfg.ships[{from 창고, to 도착(창고·Remover·컨베이어)}]` = 창고에서 그은 선(없으면 곁의 로딩 컨베이어를 창고 반대쪽으로 뒤집어) → 따라가기 → 도착지에서 끊음
  · **그은 선** `cfg.links[{a, b}]`(설비 key) = 길이 a에 닿으면 b로(Emitter·창고에서 그으면 거기서 시작, b가 컨베이어가 아니면 그리로 들어가 끝). 설정은 `data/mflow/<장면>.json`. API `mat_flow(path)`·`mat_flow_set(path, cfg)`, `text` = AI에게 줄 글.
  화면: 두 배치도(SCMAP·FVMAP)에 같은 그림(`.mflow` — LayoutMap.render를 감싸 다시 입힘). 동그라미(결·싣·집·분·–·적)를 누르면 고르기 메뉴, [✏ 선 긋기] = 설비에서 설비로 끌기(캡처 단계에서 LayoutMap의 끌기보다 먼저) · 그은 선을 누르면 지움,
  [이 흐름대로 래더 맞추기] = 래더 만들기 창은 [흐름 고치기](scene_spec_revise)에 글을 넣어 누름 / QA는 qaAgentAsk. 래더 만들기 창은 배치도 머리의 [재료 흐름](`gx_sc_mf`, 기본 켬) + 떠 있는 판 `#scMfPanel`(접기 `gx_sc_mf_fold`),
  QA는 [흐름] 사이드바 머리의 [재료 | 래더 줄](`MV.kind`, `gx_flow_kind` 기본 mat — 래더 줄은 예전 설계 줄 보기·고치기 그대로). 함수 이름은 `mat*`(mapfind.js가 `mf*`를 이미 씀 — 처음에 mfPaint가 겹쳐 안 그려졌다).
  **어떤 재료인지 보이게**(사용자: 같은 청록 선이 여러 갈래로 겹친 화면 — "어떤재료의 흐름인지 알수가 없잖아 이러면"): 재료·갈래·출하 줄마다 다른 색 10가지(c0~c9 · 목록 점 mc0~9) · 이름 = 재료 + **가는 곳**
  (갈래 = 지나가는 가공기·창고 → 끝 Remover → 마지막 설비의 태그 이름 `_dest` — '원료 → Base CNC', '원료 → QC Reject conveyor'; 본 줄은 via) · 줄 위 이름표(12칸마다, 많아야 4개) · 실려 가는 선에도 '원료 → Lid CNC 실림' ·
  선을 누르면(끌지 않고) 그 재료만(받는 재료도 같이 밝게), 목록도 그 줄로.
  **재료 이름 = Emitter에 고른 아이템 그대로 + 가는 동안 바뀌는 이름**(사용자: "'원료'라고만 쳐 써놓으면 … 내가 이미 emit에서 설정해놓은 emit재료들이 이미 있는데"): `material_of`가 Parts/Bases를 묶어 '원료 파랑·초록·금속' · '상자 중' · '팔레트',
  `_stages` = 줄을 따라 이름이 바뀌는 곳 stages[{at, name}] + 한 일 story — 가공기(설비 이름 Lid/Base → 뚜껑·베이스, 노드 kind machine으로 흐름도에서 바꿈 base|lid) · 결합 → '제품(베이스+뚜껑)' · 싣기 → '팔레트 + 제품(…)' · 창고 적재 · Remover,
  갈래는 갈라진 자리의 부모 이름에서 시작(결합 뒤 QC 불량 갈래 = 제품), 출하 줄 = 그 창고에 넣는 것 + ' 출하'. title = 처음 → 마지막. 배치도 이름표는 구간마다 그 구간의 이름.
  **Emitter를 골라 세부 조정**(사용자: "특정 emitter를 기준으로 … 재료도 흐름도 상에서 변경", "여러개의 emitter가 있으면 여러개를 기준으로", "유저가 특정 emitter를 선택해서 세부조정하게"): 판 위 'Emitter' 목록 —
  체크 = 배치도에 그림(여럿, 기본 전부, `gx_mf_off_<장면>`), 이름(또는 배치도의 Emitter 동그라미)을 누르면 그 하나만(`focusEm`) + 세부 카드: 내보내는 부품·받침 체크(누르면 cfg.items에 두고 흐름도에 바로 — '바꿈') · 간격 최소/최대 · 총 개수 · 자리/방향 무작위
  · 이 재료가 지나가는 곳(가공·결합·분류·적재 고르기) · [Factory IO 장면에 넣기] = `Api.mat_emitter_apply(path, key, values)`(clean_setting_changes → write_settings, 백업) → 새로 고침을 물음.
  **판 = Emitter별 나무 목록**(사용자: "emitter많으면 계속 쳐 내리고 올리고를 반복하란거냐"): Emitter마다 두 줄(이름 · 재료), 누른 것 하나만 펼쳐 [재료 바꾸기](체크 목록은 이때만) · [위치] · [장면에 넣기] · 간격/개수 · 무작위
  · 그 Emitter의 재료 줄(한 줄씩 '무엇이 되어 · 어디로', 누르면 한 일·지나가는 설비 고르기). 출하 라인 · 그은 선 · 직접 그린 흐름은 접힌 무리. 판은 배치도 왼쪽 250 px, 스크롤은 목록 하나.
  **직접 그리기**(사용자: "유저가 임의로 선을 긋거나 이을수 있게 … 시스템이 멋대로 그려놓은거 말고 편집을 입맛대로"): 재료 줄의 [✎ 직접 편집](또는 배치도에서 줄을 두 번 누름) · [＋ 새 흐름 그리기] → 편집 판(차례 목록 ↑↓✕ · 새 흐름은 이름·재료) —
  배치도에서 설비를 누르면 고른 점 뒤에, 설비에서 설비로 끌면 둘을 잇고, 번호를 누르면 그 점, Delete = 빼기, [저장]. 저장 = cfg.routes{재료 id: [key…]}(자동 길 대신) · cfg.custom[{name, items, parts}](id u0…; Emitter에서 시작하고 재료를 안 고르면 그 Emitter의 재료)
  · cfg.hidden(자동 줄 숨기기) · [자동으로](routes 지움). 첫 점이 Emitter면 거기서 시작, 마지막이 Remover면 끝(`_manual`). 예전 '선 긋기'는 [↪ 길 돌리기](자동 길을 한 곳만 돌림)로 이름을 바꿔 남김.
  **이름은 Factory IO 화면의 이름 그대로**(사용자가 Part to Emit · Base to Emit 메뉴를 보내며 "이렇게 이름이 다 있는데. 자꾸 뭉뚱그려서"): `FIO_NAME`(Blue Raw Material · Box (M) · Pallet · Square Pallet · Stackable Box …),
  아이템마다 따로 · 단계가 아이템 목록을 따라간다(`stages[{at, items, name}]`): 가공기 = 같은 색 Raw Material → Product Base/Lid(`_machine`), 결합 = 같은 색끼리 'Blue Product Base + Blue Product Lid'(`_combine`, Base가 먼저),
  싣기 = 'Pallet + (…)', 출하 = '출하: …'. 재료 고르기 칸도 같은 이름(`item_names` → `MAT_NAMES`). 가공기 동그라미는 B/L.
  **Emitter는 배치도에서 고른다**(사용자: "emitter를 다 나열하는거면 아까전이랑 차이가 뭔대 … 배치도에서 emitter위치를 강조하고 유저가 거기를 누르면 거기만 상세 조정"): 모든 Emitter를 배치도에 큰 표시(`.mf-emk` — 색 점 + 점선 고리 + 이름표)로,
  누르면 그 Emitter만(`focusEm`) — 왼쪽 판에는 그 Emitter의 세부 조정만(목록 없음), 아무것도 안 골랐으면 안내 한 줄 + 직접 그린 흐름 · 출하 라인 · 그은 선. 아이템 이름표는 Emitter나 재료를 골랐을 때만 그린다(배치도를 덮지 않게).
  **Emitter 표시를 눌러도 안 열렸다**(사용자: "눌렀는데 뭐 어쩌라고 아무것도 안뜨잖아"): LayoutMap이 pointerdown에서 setPointerCapture를 해 click의 대상이 svg로 바뀌고, QA 설비 고르기(onPart)가 먼저 가져갔다 —
  미리보기 시험은 click을 그 요소에 직접 보내 놓쳤다. → Emitter 표시는 **캡처 단계 pointerdown**에서 받고(stopPropagation), 줄 누르기는 pointerdown 때의 대상으로 판단, 재료 흐름이 켜져 있으면 QA 고리(.marks)는 누름을 받지 않음.
  **배치도 클릭 기능은 진짜 마우스(신뢰된 이벤트)로 확인할 것** — 미리보기 창은 DPR 1.18이라 스크린샷 좌표 × 1.28 ≠ 화면 좌표(요소의 getBoundingClientRect ÷ 1.28로 눌러야 맞다).
  **겹치지 않게**(같은 말: "버튼이 겹치면 좀 알아서 안겹치는 구성을"): 동그라미(분·결·B/L·적)는 `matSpread`로 서로·Emitter 표시에서 비켜 그리고 제자리까지 가는 가는 선, 이름표는 `matPlaceLabels`로 빈자리(위·아래·좌우)에만 · 없으면 뺀다(고른 재료 먼저).
  **글을 걷어냄 · 재료 하나 · 선을 바로 고치기**(사용자: "재료 이름하나만 쓰고, 흐름만 선으로 보여주고 유저가 편집할수 있게", "재료 하나의 흐름을", "결합됐을때만 결합된 재료라 같이 가게", "직관적으로 유저가 고치게", "글을 저딴식으로 깔아놓는게 대체 무슨의미가"):
  배치도에는 글 없음(선 · 동그라미 · Emitter 이름만 — `matPlaceLabels`는 남아 있지만 안 씀). Emitter를 누르면 그 재료 단추(Blue Raw Material / Green … — `s.item`)로 **하나**를 고르고, 줄 이름 = 그 재료 하나(`matPick` — 같은 색 아이템,
  결합·싣기 뒤에만 'Blue Product Base + Blue Product Lid' · 'Pallet + …'). 줄 설명(story)·안내 상자 없음(설명은 title로만). 파이썬 `short_name`(색을 뗀 이름)은 남겨 둠.
  **손잡이**: 고른 Emitter의 줄마다 점 ● = 끌어 다른 설비에 놓으면 바꾸기 · 우클릭 = 빼기, 사이 ＋ = 끌어 끼우기, 끝 ＋ = 늘이기 → 놓는 즉시 `matSaveRoute`(cfg.routes / custom). 편집 판([✎ 직접 편집])도 그대로 있다.
  **미리보기로 손잡이를 확인하지 못했다**(사용자가 미리보기 다시 켜기를 막음) — 실제 앱에서 확인할 것.
  **고른 재료 하나의 길**(사용자: "눌러놓은건 3개뿐인데 뭔 누르지도 않을걸 쳐 나열 … 정작 누른건 눌러도 아무런 차이도 없잖아. 그래서 정작 emit에서 나오는건 어디로 간다는건데"):
  예전엔 Emitter 밑에 분류 갈래 줄 7개를 늘어놓았고(고른 재료가 아님), 재료를 바꿔도 길이 같았다. → `matRoute(D, Emitter, 재료, 선택)` = 본 줄을 따라가다
  분류기(분류함·갈래가 있는 것)에서 **그 재료만** 갈래로 보낼지(cfg.item_routes[Emitter key][재료][분류기 key] = "branch", 기본 곧게) → 갈래 줄로, 결합·싣기로 끝나면 받는 줄로 넘어가 끝까지.
  배치도: 그 길 하나만 굵게(`.mf-route`, 나머지 줄은 흐리게 `mf-routing`). 판: 일어나는 곳만 한 줄씩(`matStopsHTML` — ◉ 시작 · 분류 [곧게|갈래] · 가공 → Blue Product Lid · 결합 → Blue Product Base + Blue Product Lid · 실림 · 적재 · 끝), 누르면 배치도가 그 설비로.
  Twin-Cell 데이터로 node에서 계산 확인: Blue(곧게) = Lid CNC → Assembly → Pallet gantry → Warehouse → WH Shipped pallet / Green(IN Route 갈래) = Base CNC → Assembly 결합 → …. 화면으로는 확인 전.
  **세 재료가 같은 길 · 선 긋듯 고치기**(사용자: "3개 다 경로가 똑같잖아 … 직관적으로 유저가 선긋듯이 수정가능하게"): 기본 분류 = 가공기(CNC)로 갈라지는 분류기마다 재료 번호의 c번째 비트(곧게/갈래) +
  곧게가 막다른 줄이면 갈래 → Twin-Cell: Blue = 1번 셀 Lid CNC · Green = 2번 셀 Base CNC 2 · Metal = 1번 셀 Base CNC(node로 계산 확인). 고르면 cfg.item_routes[…][분류기]가 이긴다.
  **고치기**: 굵은 길(`.mf-route .hit`) 아무 데나 잡고 끌어 설비에 놓기 = 가장 가까운 길의 점까지 + 그 설비 + 그 설비가 있는 줄의 원래 길(`matSaveItemPath` → cfg.item_routes[Emitter][재료]["@path"] = 설비 key 차례, `matManualRoute`),
  점 끌기 = 그 점부터 다시, 끝점 끌기 = 잇기, 점 우클릭 = 빼기, [자동 길로] = @path 지움. 끄는 동안 `mf-dragging`(흐름 그림이 누름을 안 받아 놓는 자리의 설비를 찾음). 예전 하얀 손잡이(matFull 기반)는 그리지 않는다.
  **화면으로는 확인 전**(미리보기 다시 켜기가 막혀 있었다).
  **고른 재료의 길을 바꾸는 세 가지**(사용자: "지금 이 창 상태에서 저기 할당된 위치를 바꿀수 있게", "바꾸고 싶고 직관적으로 선긋듯이"): ① 목록의 설비 칸 = 같은 종류의 장면 설비 고르기(`matAlts` — D.equip 전부,
  `matVia` = 그 설비가 있는 줄 가운데 지금 길과 앞에서 만나는 것으로 이어 붙임, 못 찾으면 그 자리에 끼우고 끝) ② [✏ 길 그리기](`s.draw2`) = Emitter부터 배치도 설비를 차례로 누름 · 우클릭 = 한 칸 지우기 · [완료]
  ③ 굵은 길·길 위 동그라미를 끌어 설비에 놓기(그 뒤는 `matChain` — 결합·싣기 뒤 줄까지). 모두 cfg.item_routes[…]["@path"]. 그은 길의 목록(`matManualRoute`)은 장면 설비(D.equip) 기준 — 길 위의 가공기, 길 곁 3.2 m(컨베이어 선분까지)의 집게·창고.
  **미리보기에서 진짜 마우스로 확인**: Emitter 누르기 → 패널, 길 그리기(설비 다섯 번 누르기 → 완료 → 저장), 목록에서 Base CNC → Lid CNC 바꾸기, 길 위 분류기에서 끌어 Base machining feed에 놓기.
  잡힌 것: 그리기 중 다른 흐름 선의 투명한 '누름 선'이 설비를 덮음(→ `mf-drawing`이면 흐름 그림 전체가 누름을 안 받음), 길 위의 동그라미가 점을 덮음(→ 동그라미에서 끌면 길 끌기, 그냥 누르면 메뉴).
  미리보기와 앱이 같은 data/mflow 파일을 쓴다 — 시험 전에 백업하고 끝나면 되돌릴 것.
  **길 목록의 고르기 단추 · 이어 고치기 · 적재 여부**(사용자: "결합점 같은 위치도 다 설정하게 … 다 어디갔는데", "완료해서 저장해도 나중에 거기부터 다시 이어쓰거나 특정부분만 지울수 있게", "이렇게 된건 적재가 된다는거냐 안된다는거냐"):
  줄마다 단추(`MAT_OPTS` — 가공 Product Base로|Product Lid로 · 집게 결합|싣기|쓰지 않음 · 창고 적재|그냥 지나감) → cfg.ops[설비 key](D.equip에 key). 안 쓰는 집게·지나가는 창고도 줄로 남아 다시 켤 수 있다(kind picker · storeoff).
  [✏ 길 고치기] = 지금 길을 불러옴(`draw2 {ids, at}`): 설비 누르기 = 고른 점 뒤에 끼우기, 길 위의 설비·번호 누르기 = 그 점부터 이어 쓰기, ✕·우클릭 = 그 점만 지우기, [처음부터].
  배치도의 창고: 고른 재료의 길이 그 창고에 실제로 적재되면(길의 일에 store가 있으면) 도크 → 크레인이 굵은 실선 + '여기 적재', 아니면 '적' 표시가 흐려짐. 미리보기에서 단추·✕·이어 고치기·저장 확인.
  **결합 가능 지점**(사용자: "positioner, pickandplace가 있는곳은 결합시킬수 있는곳이잖아 거기도 하이라이트해서 결합시키는 옵션 주고 뭐랑 결합시킬지 정하게"): 집게·위치 결정기(`POSITIONER` — Positioning·Positioner·Clamp, D.equip kind positioner)를
  배치도에 보라 점선 고리 '결합'(`.mf-jn`, 정한 것은 실선 + '+ 재료')로, 누르면 `matJoinPop`(결합|싣기|안 씀 + 무엇과: Emitter가 내는 재료 · 직접 그린 흐름 · 가공된 것(각 원료 색의 Product Base/Lid)) → cfg.joins[설비 key] = {op, with: "출처|아이템"}.
  고른 재료의 길이 그 지점을 지나면 이름에 붙는다(`matJoinWhat` — 결합 = '… + 그것', 싣기 = '그것 + …'), AI 글에 '결합 지점 …: 결합 — 함께 할 재료'. 미리보기에서 진짜 클릭으로 창 열기·적용 확인.
  **간격·개수 칸이 적용 안 됨**(사용자: "저기서 숫자 설정해도 적용이 안되잖아"): 예전엔 [장면에 넣기]를 눌러야만 들어갔다 → 칸을 바꾸면(change) 곧바로 `mat_emitter_apply(path, key, {필드: 값})`로 장면 파일에(백업),
  패널에 '장면 파일에 넣었습니다 · [Factory IO 다시 열기]'(`s.reopen` → fioRefresh). 장면 사본으로 확인(MinTimeToEmit 333 → 120, 원본 장면은 그대로).
  **결합 상대를 길 목록에서**(사용자: "화면에 emit 되는 어떤 재료랑 결합되는지 정하게 해달라고 … 몇번을"): 결합·싣기 줄마다 [무엇과 ▾](`matJoinOpts` — 화면의 Emitter가 내는 재료 먼저 · 직접 그린 흐름 · 가공된 것, '자동' = 길에서 만나는 것)
  → cfg.joins[그 집게 key]. 정한 곳부터 뒤 줄(결합·싣기)이 그 이름을 이어받는다(`forced`). 배치도의 결합 고리는 같은 이름·3 m 안의 집게·위치 결정기를 하나로(예전엔 스테이션마다 3개 겹침).
  **배치도 크게 보기**(`web/mapfloat.js`, 사용자: "배치도는 따로 floating box로 떼어서 좀 더 넓게"): 배치도 머리 [⧉ 크게 보기] → #fvMapBox(머리·흐름 목록·배치도·아이템 목록)를 통째로 떠 있는 창 #mapFloat로 옮김(요소만 옮겨 처리기 그대로),
  머리 끌기·오른쪽 아래 크기(비율로 `gx_map_float`), [제자리로]·✕ = 원래 자리. Esc로는 안 닫음(편집 중 Esc와 겹침).
  **Emitter 재료 추가·빼기**(사용자: "여기서 emitter에서 배출하는 재료 추가도"): 재료 단추마다 ×, 줄 끝 [＋ 재료 추가 ▾](아직 안 내는 것, CNC 원료는 (CNC)) → `matEmitterItems` = cfg.items + 곧바로 장면 파일(`mat_emitter_apply`) + [Factory IO 다시 열기]. 장면 사본으로 확인.
  **흐름도 → 래더 분류 자동**(사용자: 실제 공장이 "흐름도 개무하고 한쪽으로만 보내는데", "당연히 분류기들은 흐름도에 맞춰지게 레더를 자동으로 구성해야지"): 흐름도는 그림일 뿐 래더를 안 바꿨다 →
  `matApplySorts` = 고른 Emitter의 재료마다 길(`matRoute`)을 따라 분류기에서 갈래로 가는 재료의 그 자리 이름 → 비전 값(`matVisionCode`: 파랑/초록/금속 × 원료 1·4·7 / 뚜껑 2·5·8 / 베이스 3·6·9)
  → `Api.sort_set(분류기, {dev: 곁의 비전 센서, op: "=", values})`(설계가 쓰는 분류기면 래더를 다시 만들어 넣음 · 되돌리기). QA 배치도에서 흐름 설정을 저장할 때마다 0.6초 뒤 자동(같은 결과면 건너뜀 `sortSig`),
  모두 곧게이고 원래 기준이 비전 센서가 아닌 분류기(QC 무게 불량 등)는 건드리지 않음. 설계가 안 쓰는 분류기는 판에 [AI에게 맡기기]. [분류 다시 맞추기] 단추.
  **확인은 가짜 sort_info/sort_set으로만**(보내는 값 · 자동 · 건너뜀) — 실제 프로젝트를 미리보기에 열면 이 PC의 Factory IO에 붙을 수 있어 안 함. 실제 래더가 바뀌어 공장이 그대로 나누는지는 확인 전.
  **크게 보기에서 흐름이 사라짐**(사용자: "크게만 쳐 만들고 emit 강조한거랑 지금까지 설정한거 다 날려버리면", "이 설정을 큰화면에서 하고 싶다는거"): 설정 파일은 그대로였고, 앱을 다시 켜거나 화면을 다시 읽은 뒤
  재료 흐름이 스스로 켜지지 않았다(처음 읽는 일을 예전 '래더 줄' 코드만 함) → moveflow 1.5초 점검이 재료 모드에서 `matState(FVMAP)`가 꺼져 있거나 비었으면 `mvFlowLoad`.
  고른 Emitter·재료는 장면마다 `gx_mf_focus_<장면 파일 이름>`에 기억해 다시 켜도 그대로. 미리보기에서 다시 읽기 → 저절로 켜짐 → 크게 보기에 Emitter 표시·길·판 그대로 · 다시 읽어도 Rework stock/Blue 그대로를 확인.
  JS의 정규식에 백슬래시를 넣을 때는 셸 heredoc을 쓰지 말고 Edit로(`[\/]`가 `[\/]`로 바뀌었다).
  **[이 흐름대로 래더 맞추기]가 적용 안 됨**(사용자: "왜 흐름도대로 레더 만들기 했는데 자꾸 적용이 안되냐고"): AI에게 보내던 글이 파이썬이 처음 자동으로 잡은 줄(`D.text`)이라 직접 그린 길·고른 분류·결합 상대가 안 갔다 →
  `matFlowText` = Emitter마다 재료 하나씩 화면의 길(설비 차례) + 분류기 곧게/갈래 + 가공 + 결합(상대) + 적재 + 끝/끊김. `matApply`는 먼저 `matApplySorts`(앱이 분류 조건을 넣음) → 그 사실과 함께 AI에게.
  직접 그린 길(@path)의 분류기: 앞 설비 → 분류기 → 다음 설비가 45° 넘게 꺾이면 '갈래'(`matManualRoute`의 sort 일), 판에는 '갈래로 (그린 길)'. 턴테이블은 색 분류 조건에서 뺌.
  사용자 실제 저장 흐름으로 글·보낼 값 확인(가짜 sort_set) — 실제 AI가 그 글로 래더를 맞추는지는 확인 전.
  **AI가 시험 중일 때 PLC STOP**(사용자: "plc 작성중이라 이러는거냐?"): AI가 gxw_try 등으로 PLC를 세워 설비를 켜 보는 동안은 빨간 'PLC가 STOP' 대신 'AI가 시험하느라 PLC를 세워 두었습니다'(AGENT.on) · [다시 붙이기] 누르지 말라고.
  **흐름도를 말하면 흐름도 내용을 같이**: QA에 적은 말에 '흐름도·흐름대로'가 있으면 `matFlowAttach` = matFlowText를 붙여 보냄(하는 중인 AI에게 `qa_agent_note` · 새로 시키는 `qaAgentAsk` 둘 다) — 예전엔 그 문장만 갔다.
  AI가 하는 중에 [이 흐름대로 래더 맞추기]를 누르면 대기에 '흐름대로…' 한 줄로 올라가는데, 그것도 보낼 때 흐름도 내용이 붙는다.
  **흐름도 vs 래더 비교**(사용자: "plc 다해도 흐름도랑 완전히 다른데"): 실제 설계를 보니 2번 셀 입구 분류기(Pop Up Wheel Sorter 0)는 색과 상관없이 번갈아(D700 sorts), Feed merge·IN Route는 D27 1~6 + 본 흐름 단계 조건 —
  흐름도는 래더에 들어간 적이 없었고, 자동 분류 맞추기는 '번갈아'·단계 조건이 섞인 분류기에 끼울 수 없었다. → `matCompare` = 분류기마다 흐름도(갈래/곧게 재료) vs 래더(sort_info의 text, D70x 섞임 표시) → 판 '래더와 다른 곳 N',
  [이 흐름대로 래더 맞추기]가 `matCompareText`(다른 곳 + '번갈아 조건은 빼고 색으로')를 AI 글에 붙인다. 실제 설계의 sort_info로 확인(Feed merge · Pop Up Wheel Sorter 0 다름).
  남은 것: 분류 조건이 '모두/또는'으로 묶여 simple 값이 없으면 같은지 판단이 느슨하다(QC가 '같음'으로 나옴). 래더를 흐름도대로 바꾸는 일은 여전히 AI 몫(앱이 직접 바꾸지 못함).
  **흐름도의 벨트·분류기는 이유 없이 서지 않게**(사용자: "흐름도에 걸쳐있는 컨베이어나 분류기류들은 이유없이 멈추게 하지 말라고 천번은 이야기 했는데"): 예전 규칙(enforce)은 설계 단계에서 쓰는 벨트만 봤다 →
  `matflow.flow_parts`(재료 줄 + 직접 그린 길 @path) · `keep_running_ops` = 흐름도 위 컨베이어 구동·분류기 구동(롤러·(+) — `DRIVE_T`) 가운데 늘 켜 둠·단계·규칙 어디에도 없는 것 → cont_outs(+ 연속 투입).
  `scenegen.enforce`가 data/mflow 설정이 있으면 늘 입힘(래더를 만드는 모든 길) · `Api.mat_keep_running` = 지금 바로 래더 다시(화면: 흐름도 저장 0.6초 뒤 · [이 흐름대로 래더 맞추기] 먼저).
  사용자 실제 데이터: 6개(Lid return bend 2 · Lid return belt 2 · Pallet loader 2 · QC·QC 2 구동)가 아무 데서도 안 켜지고 있었다. 실제 공장에서 도는지는 확인 전.
  **직접 정한 Emitter 간격 잠금**(사용자: "여기 간격은 수정했는대 매번 재시작할때마다 ㅈ대로 바꿔놓는거"): QA를 켜면 `qaPaceAuto` → `pace_apply`(병목에 맞춤)와 AI 도구 gxw_takt가 원료 Emitter 간격을 덮어썼다 →
  흐름도 판에서 간격을 바꾸면 cfg.locked에 그 Emitter key(`mat_emitter_apply`), `matflow.mark_locked`가 settings 항목에 locked → `pace.raw_emitters`·gxw_takt가 건너뜀(gxw_takt 답에 locked 목록).
  판에 '🔒 간격을 직접 정함 [잠금 풀기]'. 이미 바뀐 값은 한 번 더 정해야 잠긴다.
  Twin-Cell에서: 재료 4줄 + 분류 갈래 6 · 결합 2(Assembly·Assembly 2) · 싣기 2(Pallet gantry 1·2) · 적재 1(Warehouse) · 출하 Warehouse → WH Dock … Dispatch 4 → WH Shipped pallet. 미리보기에서 두 배치도·선 긋기·출하 라인 판을 확인, tests/test_matflow.py.
  **확인 전**: 실제 앱(pywebview)에서 끌어 긋기 · [이 흐름대로 래더 맞추기]로 AI가 설계를 맞추는 것 · Warehouse 2(B pallet bypass로 빠져 적재가 안 잡힘 — 선을 그어야 함) · 집게의 결합/싣기 자동 판단은 어림(재료 이름·남은 길이).
- 내비게이션·워치 창은 닫힌 것이 기본(`gx_nav_show`·`gx_watch_show` = "1"일 때만 연다).
- `aiteam.py` + `web/aiteam.js` — **AI 팀 모드**(2026-12-01에 바뀜 — 맨 끝 절)(2026-11-30, 사용자: "여러개의 세션을 … 지휘감독 보고 하는 세션이랑, 밑에서 작업하고 속한 세션에 보고하는 세션으로 나눠서"):
  지휘 1 + 작업 팀원 N(설정 `ai_team`, 기본 = 지휘 · 조작(조작 권한) · 창고 · 조립·QC). `Api.team_send({text, to, images})`(기본 지휘에게) · `team_poll(since)` · `team_stop(name)` · `team_info`·`team_save`.
  팀원마다 qaagent(구독 Claude Code — MCP 주소 `?member=이름`) 또는 apiagent(`McpServer.call(…, member)`)를 mode "team"으로, 역할 지침(`aiteam.role_text`)을 PLAYBOOK 끝에.
  메시지 함 `Team.msgs`: 도는 팀원에게 온 말은 **다음 도구 답 끝에** `[팀 메시지]`로, 쉬는 팀원은 그 말을 할 일로 새로 돌림. 작업 팀원 끝 보고 → 지휘 함 → 지휘 다시 깨움, 지휘 끝 보고 → 사용자. 한 요청에 `budget` 30번까지.
  MCP 도구 gxw_team_send · gxw_team_inbox(wait) · gxw_team_report · gxw_team_status. `McpServer.call`이 팀원 호출을 `Team.guard`·`after`로 감싼다:
  조작 도구(`needs_control` — gxw_start·force·write_device·fio_refresh·장면 고치기·reload …)는 조작 권한 팀원만 · 지휘는 설계 넣기·조작 거절 · 공장 전체 조작 전 다른 팀원에게 알림(notice) ·
  설계 넣기(`is_design_write`)는 잠금 하나(90초 기다림) · gxw_design_apply의 줄 통째 set(`lines.N` 등)은 `whole_line: true` 없으면 거절 + 지휘에게 알림 ·
  넣기 전·뒤로 `tools/must_keep.py`의 `check(spec)`를 견주어 **새로 빠진 것만** 그 팀원 답과 지휘에게(점검표 파일이 없으면 건너뜀). 창구 수준 올리기는 `override_on/off`(마지막 AI가 끝날 때 치움).
  화면: QA 입력칸 위 상태 줄 [AI 팀](`gx_team_on`)·⚙ 팀 구성 창 → 팀원 카드 · 팀 기록(누가 → 누구) · 받는 사람 `#teamTo`, 켜져 있으면 qaSend가 팀에게. tests/test_aiteam.py(가짜 AI).
  **실제 AI(구독·API 키)로 팀을 돌려 본 것은 확인 전**(이 PC의 앱·공장은 다른 세션이 시험 중이라 안 건드림 — 미리보기는 가짜 api로 화면만 봄).

- **토큰 줄이기(2026-12-06, 설정 `agent_lean` 기본 켬)** — 사용자: "앱이 토큰을 너무 무식하게 많이 먹는다 그에비해 앱의 퍼포먼스가 너무 저조하다".
  잰 것: AI 요청 하나마다 들어가는 고정분 = 지침 PLAYBOOK 3만 8천 자 + 도구 98개 설명·입력 틀 6만 1천 자(한국어는 거의 글자당 1토큰), 그 위에 도구 답(설계 전체 JSON을 들여쓰기해서 · unit_roles 1만 2천 자 · 길이 한도 없음)이 차례마다 쌓이고,
  QA의 '멈추면 AI가 자동으로'가 구간마다 3번씩 따로 세어 사실상 끝없이 AI 대화를 새로 띄웠다. API 키 길(apiagent)은 프롬프트 캐시도 없었다.
  고친 것: ① `mcp_server.short_desc` — 도구 목록에는 설명 앞부분(300자)만, 전문은 새 도구 **gxw_guide {tool}** ② `qaagent.lean_playbook`·`guide` — 특수 상황 절(검증된 판 고치기 · 고장 대체 공정 둘)은 머리 줄만,
  '확인된 사실'은 항목 첫머리 차례만 남기고 전문은 **gxw_guide {topic}**(proven · failover · failover_app · facts) ③ 도구 답은 들여쓰기 없는 JSON + 1만 6천 자 한도(`fit_result` — 좁히는 인자로 다시 물으라고)
  ④ gxw_design_get: text(단계 목록과 같은 내용)·unit_roles는 물을 때만(`text`·`roles`), `path`로 그 줄만 ⑤ apiagent: Claude API에 `cache_control`(지침 · 도구 목록 끝 · 대화 끝) · 마지막 6번 말고는 도구 답을 1500자로 줄임(`thin_results`)
  ⑥ 화면 찍기 기본 폭 1280 → 1024 ⑦ 자동으로 띄우는 AI는 한 시간에 4번까지(`qaAutoBudget`, localStorage `gx_auto_hour`, 0 = 안 함 — 사용자가 직접 시킨 것은 안 셈) ⑧ 끝날 때 기록에 토큰 사용량 한 줄(`usage_text` — CLI의 result 줄 usage·total_cost_usd / API 응답의 usage).
  고정분 9만 9천 → 7만 7천 자. **실제 AI로 돌려 품질이 떨어지지 않는지(gxw_guide를 제때 부르는지)는 PC에서 확인 전** — 떨어지면 설정 `agent_lean`을 false로 두면 예전 그대로. tests/test_lean.py.
  CLI-Anything(HKUDS)은 GUI 앱의 소스에서 Click CLI를 만들어 주는 생성기다 — 이 앱은 이미 AI용 창구(MCP 도구)가 있어 바꿔 얻는 것이 적다고 판단했다(사용자에게 설명함).

## 구조 (스타터 키트에서 시작)
- `app.py` — pywebview 창과 `Api`(화면이 부르는 파이썬). 화면 호출은 `_js()` 줄로만.
- `llm.py` — AI 연결(Gemini / Ollama / Claude / OpenRouter / OpenAI 호환), 붐빔 재시도, JSON 수리, 스트리밍, 이어 묻기 history.
- `prompts.py` — 프롬프트와 `VERSION`(고치면 올리고, 캐시 키에 넣는다).
- `keystore.py` — API 키는 자격 증명 관리자(서비스 `gxw-ladder`). 설정 파일에 키를 쓰지 않는다.
- `aicli.py` — **구독 플랜으로 AI**(공급자 `cli`, 설정 `cli_tool` claude|codex|gemini · `cli_model`): 사용자가 로그인해 둔 공식 CLI를 부른다 — API 키 없음.
  `claude -p --output-format text --tools "" --no-session-persistence --system-prompt …` · `codex exec --skip-git-repo-check --sandbox read-only --color never -o 파일 -` · `gemini -p "…"`(표준 입력 글 뒤에 붙음).
  옵션은 각 CLI의 도움말·설명서에서 확인한 것만. 인자에는 고정된 짧은 글만, 질문·지시·이전 대화는 모두 표준 입력(.cmd 중계 파일 따옴표 문제). 빈 임시 폴더에서 CREATE_NO_WINDOW로 실행.
  스트리밍 없음(다 받은 뒤 한 번에). 설정 창 `#cliState`(API `cli_status`), [로그인 창 열기](API `cli_login` → 새 콘솔 창에서 `claude /login`·`codex login`·`gemini`).
  Claude API(`_anthropic_req`)는 **temperature를 보내지 않는다**(Sonnet 5.5·Opus 5.5가 400) · max_tokens는 최소 8000(늘 켜진 생각이 한도를 먹음) · 모델 목록 `anthropic_models`(GET /v1/models).
  설정의 **AI 연결 칸은 AI 도우미를 숨겨도 늘 보인다**(예전엔 `ai-only`라 기본 설정에서 안 보였다). 도구 메뉴 → AI 연결….
- `autosetup.py` — **자동 세팅**(I/O 화면 [자동 세팅…] · 도구 메뉴): `survey`(조사 — mcp_server.Control의 status·mapping·probe + `factoryio.survey`) → `rule_plan`(AI 없이: 응답하는 Modbus 서버가 있으면 TCP 클라이언트, 장면의 태그로 이름·매핑)
  → `ai_plan`(앱의 AI 연결로 다듬기, 프롬프트 `prompts.AUTOSETUP_SYSTEM`) → `clean`(허용된 설정 키·읽히는 장치만) → 화면에서 바뀌는 것(`diff`)을 보고 [적용] → `Api.auto_setup_apply`.
  AI가 안 되면 규칙 안으로 계속한다. **AI가 Factory IO 태그 번호를 지어내지 않게** 한다 — 태그는 장면 파일에서 읽은 것(`FACTORYIO_TAGS`)만 주고, 장면에 없는 주소로 이은 칸은 `clean`이 questions에 적는다.
  **선택지**(사용자: "필요한 경우 유저에게 선택사항을 옵션으로"): 정할 수 없는 것은 `plan["choices"]`(지금은 scene = 열려 있는 장면, mapping = keep|address|order)로 내고,
  화면(`[data-aschoice]`)에서 고르면 `chosen`으로 `auto_setup_plan(hint, use_ai, chosen)`을 다시 부른다. address = 장치 번호가 곧 Factory IO 주소. tests/test_autosetup.py는 가짜 서버·가짜 AI.
- `tutor.py` — **AI 해설(학습)**(사용자: "학생이 앱을 보고 이해할 수 있는 AI 해설·설명·학습 기능 — 공정, 래더의 특정 부분, Modbus·OPC 원리, Factory IO 유닛의 원리·조건"):
  `TOPICS`(process·rung·why·device·modbus·opc·factoryio·quiz) → `context(api, topic, rung, device)`가 **실제 값만** 글로 모은다(스텝 번호 붙은 프로그램, 장치 이름, 지금 값, 연결 상태, 매핑, 장면 태그 — 없는 것은 "없음").
  프롬프트는 `prompts.tutor_system`·`TUTOR_TASKS`(지어내지 말 것, 자리는 '스텝 N', 끝에 '해 보기:'). API `tutor_start`(질문 창과 같은 onChunk/onDone, 돌려주는 `first` = 상황이 든 첫 user 글 → 이어 묻기의 history)·`tutor_topics`·`tutor_note`.
  화면: `main` 오른쪽 `#tutorPane`(도구 모음 `#tutorBtn`, 메뉴 해설(L), Shift+F1 · Alt+E 회로 · Alt+W 왜), 답 속 "스텝 N"을 누르면 그 회로로(`tutorGoStep`). `ai_enabled`와 상관없이 열린다.
  **주제 단추 없이 바로 묻기**: 주제 `ask`(단추로는 안 보임, needs "question") — 카드가 없거나 [새 질문](Alt+Enter)·마지막 카드가 문제 고치기/밖에서 온 해설이면 새 카드(`tutorFollow(fresh)`), 아니면 이어 묻기.
  **이 파일과 이어진 Factory IO 장면**: 매핑 파일의 `scene`(장면 경로 — 자동 세팅 적용·`new_project` 때 기록, `save_mapping`은 안 주면 그대로 둠) → `_factoryio`가 그 장면을 survey에 넘긴다(없으면 추정이라고 적음).
  modbus·opc 말고 모든 주제에 장면 태그·PLC 장치·지금 값·앱 연결 상태(`_link_line`)를 붙이고, why·ask·process·rung에는 `_rec` 최근 기록 40초도.
  **답 속 링크**(`tutorLinkify`): "스텝 N" → 그 회로, 장치 이름(X22·D125·T41, TN/CN은 T/C로) → **해설이 말하는 그 명령**(`tutorPickInstr`):
  같은 줄에 그 장치가 든 명령이 통째로 있으면 그 명령 → 아니면 문맥 스텝(같은 줄의 스텝 → 이 답에서 앞서 말한 스텝 → 카드 `ctxStep`)의 회로 안 → 가장 가까운 곳 → 문맥이 없으면 그 장치를 쓰는 곳.
  누르면 `tutorGoInstr`(커서 + 깜빡임 `.flash`). 프로그램에 없는 장치는 링크 안 함.
  크기: 왼쪽 가장자리 `#tutorGrip`을 끌어 폭(`--tutor-w`, 최대 80vw, 두 번 누르면 380), 가−/가+ 글자(`--tutor-fs` 0.8~1.8), [넓게](화면 절반) — localStorage `gx_tutor_w`·`gx_tutor_fs`.
  **구독 AI(MCP)**: `gxw_explain_context`(같은 상황 글 + 할 일) · `gxw_show_explanation`(해설을 패널에 띄움 — `_tutor_rev`를 화면이 `plc_state`에서 본다). 둘 다 '보기' 수준. tests/test_tutor.py는 가짜 AI.
- `fixer.py` — **문제 고치기**(사용자: "factory io를 보면서 문제가 생기는 부분을 프롬프트로 설명하면 실시간으로 ai가 수정" → **확인 후 적용 + 자동 적용 스위치**):
  AI는 화면을 못 본다 → `Recorder`(Api._rec, 50ms마다 매핑된 장치·프로그램의 X/Y/M/L/B/S/D를 읽어 **바뀐 순간**만 적음 — T·C 현재값은 뺀다)가 눈.
  `propose`(상황 + 기록 + 문제 글 → `prompts.fix_system`의 JSON: cause·summary·edits[{step, action replace|insert_before|delete, il, why}]·writes·scene_advice·fixed)
  → `build`(회로 단위 고침을 지금 프로그램에 입힘 — 뒤에서부터, 전후 `diff`, `check_il`로 새로 생긴 오류만 `errors`; 걸리면 AI에게 한 번 되돌려 묻는다).
  API `fix_start`(스레드) · `fix_poll` · `fix_apply`(수정안을 만든 뒤 프로그램이 바뀌었으면 거절, 되돌리기 더미 `_fix_undo`) · `fix_undo` · `recent_events`. `fix_start({verify_of})` = 적용 뒤 기록으로 고쳐졌는지 확인(같은 대화 history).
  화면: 해설 패널 아래 [문제 고치기](Ctrl+Enter) · [자동 적용](설정 `fix_auto`: 바로 넣고 8초 뒤 확인, 최대 3번) · [되돌리기] · [기록 보기]. **Factory IO 장면은 못 고친다**(scene_advice로 알려만). MCP에는 `gxw_recent_events`(보기). tests/test_fixer.py는 가짜 AI.
- `scenegen.py` — **Factory IO 장면(.factoryio) → 래더 자동 만들기 → .gxw 저장**(사용자: ".factoryio 파일을 열어서 자동으로 pymodbus로 레더 구현하고, gxw로 저장되게"):
  `brief`(장면 태그: 장치·주소·이름·설비 종류) → `generate`(앱의 AI 연결, `prompts.SCENEGEN_SYSTEM` — JSON {summary, il, names, notes})
  → `check`(명령은 `ALLOWED`만 · **X/Y는 장면에 있는 장치만** · 시뮬레이터가 읽는지 · **기본 본 파일 `examples/train_Q2_3.gxw`(Q02/Q02H)로 .gxw에 써지는지** — 걸리면 AI에게 한 번 되돌려 묻는다)
  **안 쓴 액추에이터**(사용자가 큰 장면에서 12개 넘게 빠진 것을 보고 물음 → "그렇게 바꿔줘"): AI는 모든 액추에이터를 쓰거나 `unused {장치: 이유}`에 적어야 한다.
  `check`의 `silent`(이유 없이 빠진 것 — FACTORY I/O (Pause)·(Reset)은 안 셈)가 있으면 검사 오류와 함께 **한 번 되묻고**, (오류 수, silent 수)가 줄었을 때만 그 답으로 바꾼다(`asked_again`). 창에는 빠진 것 전부와, AI가 적은 이유를 따로 보여 준다.
  → `Api.scene_open` = `new_project`(매핑·이름은 장면대로, 매핑의 `scene`에 경로). API `scene_info`·`scene_pick`·`scene_scenes`·`scene_generate`(스레드)·`scene_generate_poll`.
  화면: 프로젝트 메뉴 [Factory IO 장면에서 래더 만들기…] 또는 열기 창에서 .factoryio를 고르면 `#sceneDlg` → [AI로 래더 만들기] → [프로젝트로 열기] → 래더 옆 pymodbus 코드 창이 열리고, 체크돼 있으면 .gxw 저장 창(본 파일 = 기본 본 파일).
  프롬프트의 약속: FACTORY I/O (Run)이 액추에이터에 있으면 늘 켠다(`LD M999 / ORI M999 / OUT …`), 정지 버튼·반사형 센서는 평소 ON. **AI가 쓴 래더가 공장을 제대로 돌리는지는 돌려 봐야 안다** → [문제 고치기]로. tests/test_scenegen.py는 가짜 AI(만들기 → 열기 → .gxw 저장 → 다시 읽기까지).
  **AI로 만들 때 생긴 일과 고침**(사용자가 Twin-Cell에서 [AI로 래더 만들기] 결과를 보냄 — "이런 게 잔뜩 뜨는데": 안 쓴 액추에이터 150줄이 모두 같은 이유, 그리고 래더는 `LD= D200 K1 / OUT Y20` … `LD= D200 K2 / OUT Y20`처럼
  **같은 출력에 OUT을 단계마다 따로** 써서 앞 단계에서 켠 것이 꺼지는데도 "검사 통과"였다):
  ① `check`가 Y·M·L·B·F에 OUT이 둘 이상이면 오류("같은 출력에 OUT을 여러 번" — 타이머·카운터는 안 셈) → AI에게 되묻는다. 프롬프트에도 "NEVER write OUT for the same device twice".
  ② **설계가 있고 '추가 설명'(note)이 비어 있으면 AI를 부르지 않고 `from_spec`**(규칙으로 만든 것이 그 설계 그대로다) — `notes`에 그렇게 적는다. 추가 설명이 있을 때만 AI.
  ③ 설계가 있는데 AI의 래더가 되물은 뒤에도 검사에 걸리면 **규칙으로 만든 래더로 바꾼다**(`ai_failed`, 걸린 것을 notes에). ④ 설계에 없는 액추에이터는 `unused`에 "공정 설계에 없는 설비"를 앱이 채운다(`_spec_devices` — AI가 일일이 적느라 토큰을 쓰지 않게, silent로 되묻지도 않게).
  ⑤ 화면: 안 쓴 액추에이터는 같은 이유끼리 묶어 접는다(`scUnusedHTML` → `details.sc-unused`).
  **그다음 — [AI로 래더 만들기] = AI가 설계를 채우고, 래더는 규칙으로**(사용자가 Twin-Cell의 4425스텝 결과를 보내며 "AI로 래더 만들기 했더니 이젠 이러는데?" — 위 ②로 AI를 안 부르고 설계 그대로를 긴 글과 함께 돌려줬다):
  설계가 있으면 `scenegen.generate`는 `flowauto.fill_design`(→ `prompts.DESIGN_FILL_SYSTEM`: 가공기 Start/Busy · 멈춤·클램프 · 푸셔·분류기 규칙 · 집게 순서 · 표시등 + 사용자의 추가 설명 — **고칠 곳 ops만**, 근거가 없으면 `cannot`에)
  → `from_spec`(규칙으로 래더) → {by: "design", design(채운 설계), ai{summary, ops, cannot}}. AI가 못 채우면(장면에 없는 장치·검사에 걸림) 설계 그대로 + `ai_failed`. **위 ②·③(note가 비면 AI를 안 부름 · AI 래더의 폴백)은 이것으로 바뀌었다** — 설계가 있을 때 AI는 래더를 쓰지 않는다.
  `Api.scene_generate`가 채운 설계를 그 장면의 설계로 저장한다(화면의 `ui`는 그대로) → 나중의 [설계 고치기]가 거기서 이어 간다. 화면은 `p.design`을 SC.spec에 넣고([고치기 전으로] 가능) 결과를 정리해 보여 준다:
  머리 줄(무엇으로 만들었는지) · AI가 채운 것 · 채우지 못한 것 · 접는 묶음(래더가 쓰지 않는 액추에이터 · 이 래더가 하는 일 · 명령 목록).
  같이 고친 자동 설계의 잘못 둘: ① `_sensors`가 **부품을 보는 센서만**(`PRESENCE` — prefab에 Sensor·LightArray) 고른다 — 예전엔 푸셔의 Extended·집게의 Item detected·위치 결정기의 at limit까지 '다음 단계 조건'으로 넣어 거기서 영영 멈추는 설계가 나왔다.
  ② 병렬 줄은 길게 이어지는 것부터 잡고, **이미 잡은 다른 병렬 줄에 닿아도 합류**(`line_of`, `feeders[].joins_line`) — 예전엔 팔레트 공급 2가 둘째 셀의 줄을 끝까지 따라가 같은 컨베이어를 두 줄이 맡았다.
  **실제 AI(구독 Claude CLI)로 돌린 결과**(사용자: "너로 로그인해서 AI래더 만들기 하니까 이젠 이런다" — 5군데 채움(가공기 두 대 Start → Busy, 표시등) + 긴 '채우지 못한 것'): AI가 한 일은 맞았고 고친 것은 둘.
  ① **센서는 가장 가까운 컨베이어의 것**(`_sensors`: `carriers` 가운데 가장 가까운 설비가 이 줄(`route`)에 없으면 옆줄의 센서라 뺀다) — AI가 짚어 줌: 베이스 줄이 1.1 m 옆 뚜껑 컨베이어의 'Lid at place'를 기다려 멈추는 설계였다.
  ② **AI가 묻고 사용자가 답하는 고리**: `DESIGN_FILL_SYSTEM`의 답에 `questions[{q, kind number|choice|text, choices, default, hint}]`(답 하나로 그 설비를 채울 수 있는 것, `flowauto._questions`가 다듬어 많아야 8개) → `plan["ai"]["questions"]`
  → 화면 `scQuestionsHTML`(`.sc-ask` — 미리 채워진 값은 AI가 권한 값) → [답을 주고 다시 채우기] `scAnswer(false)` = '추가 설명'(`#scGoal`)에 "답: 질문 → 답" 줄을 붙여 `scGenerate("ai")`,
  [기본값으로 알아서 채우게 하기] `scAnswer(true)` = "정해지지 않은 것은 기본값으로 알아서 …" 한 줄(프롬프트가 이 두 가지 글을 안다 — 정한 값은 summary에 적게). '채우지 못한 것'은 질문이 있으면 접어 둔다. **이 고리는 가짜 AI로만 시험했다.**
  **질문이 어디 이야기인지 짚기**(사용자: 질문 8개가 뜬 화면 — "질문이 어디의 어떤 설비와 흐름을 두고 이야기하는 건지 직관적으로 … 해당 질문을 누르거나 별도의 버튼을"):
  `_questions(qs, scene)`가 질문마다 `devs`(AI가 적은 devs + 질문·힌트 글의 장치 이름 — 장면에 있는 것만) · `areas`(글에 나오는 구역 이름 = 태그 이름의 "구역 |", 긴 이름부터)를 붙인다. 프롬프트도 `devs`를 적게 한다.
  화면: `scQWhere(q)` → {parts, chips, lines(`scLineOf` — 본 흐름·시작 N·분기 N, 줄에 없는 센서는 1.6 m 안의 가장 가까운 줄)} — 질문 아래 `.sc-qwhere`에 [📍 어디?]·줄 이름(`.sc-qline`)·설비 칩(`[data-gopart]`).
  질문 글이나 [📍 어디?](`[data-qshow]` → `scQShow`) = 배치도에 그 설비 전부를 자주색 점선 고리 + "QN"(`LayoutMap.setFocus` → `.mark.ask`)으로 표시하고 첫 설비로(확대는 그대로, 카메라도 따라감), 그 질문에 `.cur`.
  장치를 짚은 구역은 구역 전체를 또 표시하지 않는다. 새 결과가 오면 고리를 지운다.
  **결과를 사람이 읽게**(사용자: 73줄짜리 '이 래더가 하는 일' 글과 144개 칩을 보내며 "잘된다는 건지 안 된다는 건지 알 수가 없네 … 단계표나 이미지, 흐름도 등으로 최대한 직관적으로"): 설계에서 만든 결과(by design·rule)는 화면이 `SC.spec`에서 그린다.
  `scVerdictHTML` = 판정 카드(`.sc-verdict` ok|warn|bad): 순서대로 움직이는 줄(줄마다 단계 수·시작 → 끝) · **멈출 수 있는 곳**(`scStalls` — 단계가 기다리는 센서가 달린 설비에 액추에이터가 있는데 설계가 그 가운데 아무것도 안 켬:
  리프트 위치 센서를 기다리는데 리프트를 안 움직이는 것. [단계표에서 보기] `[data-vdstep]`) · 움직이지 않는 설비 수. **앱이 미리 본 것일 뿐 실제로 끝까지 가는지는 돌려 봐야 안다**고 카드에 적는다.
  `scDoesHTML` = '이 래더가 하는 일': 줄마다 흐름도(`.does-flow` — 넘어가는 센서의 구역 이름을 → 로, 시작 초록·끝 빨강) + 접힌 단계표(`table.sc-steps`: 단계 · 켜는 설비 · 넘어가는 때, 멈출 수 있는 단계는 노랑 ⚠)
  + 늘 켜 두는 설비(구역별) · 늘 보는 분류 · 글로 보기(예전 글). `scIdleHTML` = 움직이지 않는 설비를 구역별로. 모든 칩은 `scGoChip`(`[data-gopart]` — 배치도·화면이 그 설비로).
  **AI가 먼저 정하고, 묻는 것은 돌려 본 뒤에**(사용자: "최대한 있는 설비를 활용하는 쪽으로 … 뭘 분류할지는 흔한 공장의 설정(불량 제거, 용도별, 용량별 분류 시나리오 등)을 AI가 임의로 정해서 일단 짜 놓고
  흐름대로 공장이 처음부터 끝까지 돌아가게 만드는 것에 초점 … 뭘 어디로 어떻게 분류할지는 완성 후 QA 과정에서 유저에게 물어 설정"): **위의 '묻고 답한 뒤 채우기'는 이것으로 바뀌었다.**
  `DESIGN_FILL_SYSTEM`의 우선순위 = ① 처음부터 끝까지 멈추지 않기(NO STALLS — 설계가 스스로 일어나게 하는 것만 기다림, 아니면 시간) ② 있는 설비를 최대한 ③ 묻지 말고 흔한 시나리오로 정하기
  (무게 미달 = 불량 → 푸셔·리젝트 컨베이어, 비전 값 = 종류별, 높이·크기 = 용량별, 조립용 옆줄도 돌리되 본 흐름이 영영 기다리지 않게, 창고는 안전하게 못 짜면 바로 출하).
  `questions` = **AI가 정한 것**(default = 설계에 이미 넣은 값) — 화면 "AI가 임의로 정한 것 N가지"(지금 답하지 않아도 됨, [바꾼 값으로 지금 다시 채우기]는 값이 달라진 것만 "답:" 줄로; [기본값으로 알아서] 단추는 없앴다).
  `Api.scene_generate`가 이것을 설계의 `ui.assumed`에 저장 → `design_info`의 `assumed` → 해설 패널 **[분류·설정 정하기 (N)]** `#assumeBtn`(`assumeOpen` — 카드에 질문·답 칸 `scQInput`)
  → [이 값으로 설계 고치기] `assumeSend` → `design_fix_start({problem, answers[{i, value}]})`(문제 글 앞에 "답: 질문 → 값" 줄, 문제 글 없이 답만으로도 됨 — `DESIGN_FIX_SYSTEM`이 이 줄을 안다)
  → 수정안 → `design_fix_apply`가 `ui.assumed[i]`에 default = 정한 값·`answered`. **실제 AI가 이 프롬프트로 멈추지 않는 설계를 내는지는 PC에서 확인 전**(시험은 가짜 AI).
  **AI가 쓴 글도 설비별 카드로**(사용자: 'AI가 설계에 채운 것' 여덟 줄이 한 덩어리로 붙은 화면 — "이 부분도 너무 가독성 떨어지니까"): `scAiItems`(줄마다 "설비 이름: 내용" → {head, body}) → `scAiListHTML(text, "did"|"not")` =
  카드(`.ai-item` — 채운 것 초록 · 쓰지 못한 것 주황): 왼쪽 설비 이름(' / '·', '로 나눠, 장면의 구역 이름이 들어 있으면 누르는 칩 `[data-aiarea]` — 그 구역 설비 전부에 고리 + 그리로) · 오른쪽 문장마다 한 줄(장치 이름은 칩, "N초"는 굵게).
  프롬프트도 summary·cannot을 "설비 이름: 한 일" 한 줄씩 쓰게 한다. 제목이 없는 줄은 글만 보인다.
  **AI 채우기가 실패했는데 성공처럼 보였다**(사용자: "Claude Code 응답 시간이 초과됐습니다" 아래에 초록 "설계대로 도는 래더입니다" 카드 — "이건 실패한 거 아닌가?"): `ai_failed`면 머리 줄 "문법 검사만 통과 · AI 채우기 실패 — 기본 래더",
  판정 카드는 빨강 "AI가 설계를 채우지 못했습니다 — 아래는 AI 없이 만든 기본 래더", 알림에 늘 [다시 AI로 만들기]. 시간 초과의 원인: 설비를 최대한 쓰게 한 뒤로 답이 길어졌는데 `_ask_ops`가 240초만 기다렸다 → 900초·max_tokens 12000,
  기다리는 동안 지난 시간(`#scWait`)을 보여 준다.
  **큰 설계는 줄마다 나눠 묻는다**(사용자: 15분으로 늘렸다는 말에 "아니 레더를 성공하게 만들어야지"): `flowauto.fill_rounds(spec)` = 병렬 줄이 있거나 단계가 25개를 넘으면
  [본 흐름 · 병렬 줄마다 · 나머지 설비(분기를 새 병렬 줄로·표시등·창고)] 차례로, 작으면 한 차례. `fill_design(…, progress, verify)`는 차례마다 **그때까지 채운 설계**를 주고 "[이번 차례의 범위]"를 붙여 묻는다(답이 짧다 — 차례당 480초).
  답을 입혀 `normalize` + `verify`(= `scenegen.from_spec`의 검사 오류)까지 통과한 차례만 받아들이고, **실패한 차례는 그것만 버리고 계속**한다(`failed["차례: 이유"]`). 모든 차례가 실패했을 때만 `ai_failed`.
  summary·cannot은 이어 붙이고 questions는 합쳐 12개까지. 일부만 실패하면 notes에 적고 [이어서 다시 채우기](지금 설계에서 이어 간다). 진행은 `job["progress"]` → `scene_generate_poll`의 progress → `#scProg`("2/4 차례 · 시작 3 …").
  tests/test_flowauto.py: 세 차례 가운데 한 차례가 두 번 틀려도 나머지가 반영되는지. **실제 AI로 차례마다 얼마나 걸리는지는 PC에서 확인 전.**
- `flowgen.py` — **공정 설계 → 래더**(사용자: "유저가 정한 시작과 끝지점, 유저가 정한 흐름을 바탕으로 컨베이어 방향·분류 기준 등을 세부 설정하고 그걸 바탕으로 래더를 자동으로 짜는 과정이 선행돼야" —
  장면 파일만으로는 AI가 시작·끝을 모른다). 설계 `spec`(모양은 모듈 머리말): start_btn·stop_btn(stop_nc)·auto_start · start(부품이 오는 센서)·end(완료 센서)·repeat · always_on ·
  steps[{name, outs(그 단계 동안 켤 설비 — **방향은 +/− 태그 가운데 가는 쪽을 고르는 것**), sets[{dev, value}](아날로그 출력), until{on|off|time|cmp}, sort[{when, outs}](분류 기준)}] · note.
  `normalize`(장면에 없는 장치·빠진 값 → `SpecError`) · `spec_text`(같은 설계를 글로 — AI에게 준다) · **`build_il` = 규칙으로(AI 없이) 순서 회로**:
  M0 운전 중 · D200 지금 단계(0 = 시작 지점 대기) · D201 스캔 처음 복사(넘어가는 조건은 D201로 → 한 스캔에 한 단계) · D210 완료 횟수 · T(100+k) 단계 시간 · M999 늘 꺼짐. 출력은 장치마다 OUT 하나(단계들을 OR, 분류는 `LD= … AND 조건 ORB`).
  `scenegen.from_spec`(규칙) / `scenegen.generate(…, spec)`(AI — 설계 글을 따르게). 설계는 장면별로 `data/specs/`에 저장(`scene_spec_save`, `scene_info`가 돌려준다).
  화면: `#sceneDlg`의 `#scSpec`(SC.spec을 고치고 `scRenderSpec`으로 다시 그림 — 글자 칸은 값만) · [설계대로 래더 만들기 (AI 없이)] `#scRule` · [AI로 래더 만들기] `#scMake`.
  tests/test_flowgen.py가 만든 래더를 시뮬레이터로 돌려 설계대로 움직이는지 본다. **다음 차례(사용자와 얘기 중): 만든 래더를 Factory IO에 붙여 돌려 보고 시작→끝이 되는지 확인해 고치기를 되풀이.**
- `flowauto.py` — **공정 설계의 첫 안을 앱이 먼저 잡는다**(사용자: "emitter가 있는 쪽이 시작인 경우가 대부분이니까, 앱이 자동적으로 emitter가 있는 지점을 시작점으로 잡고 그걸 기준으로
  컨베이어 방향이나 흐름을 알아서 먼저 잡아주는 게 좋다. 그다음에 유저가 피드백을 주면 AI가 수정"): `suggest(scene, layout, emitter)` — AI 없이 배치(`read_layout`)만으로:
  `trace` = Emitter 자리의 컨베이어에서 출발 → **컨베이어는 Forward 쪽으로 보낸다** → 나가는 끝에서 가장 가까운 다음 설비(곧게 가는 쪽 먼저: 거리 + 0.8×꺾임, 마주 오는 것은 뺌).
  길이를 모르는 것(곡선·저울 = kind conveyor인데 len 0)과 `PASS`(분류기 1.7 m · 턴테이블 2.2 · 가공기 3.6 …)는 '지나가는 설비' — 그 반지름 안에서 들어가는 끝이 가까운 컨베이어로. Remover(1.6 m)에 닿으면 끝.
  `_sensors` = 경로에서 1 m 안의 센서를 지나가는 순서로 → 첫 센서 = 시작 지점, 마지막 = 끝 지점, 센서 사이마다 한 단계(그 구간의 컨베이어 + until 다음 센서), 첫 센서 앞 컨베이어·Emitter·Remover = 늘 켜 둘 설비.
  컨베이어의 태그는 이름에 Reverse 같은 말이 없는 첫 번째(`_run_tag`), 지나가는 설비는 곧게 보내는 태그(`DRIVE`: Drive rollers·Run·Load)만 — **분류 방향·가공 시작·되돌리기는 정하지 않고 `loose`·`why`에 적는다**.
  Emitter가 여럿이면 `starts`(컨베이어가 많이 이어지는 순 — 사용자 장면: 원료 26개 · 팔레트 18개 · 재작업 2개)에서 고른다. 사용자 장면에서 원료 Emitter → … → 출하 Remover까지 31개 설비·30단계가 나오고 `flowgen.build_il`을 통과한다.
  `revise(llm, scene, layout, spec, feedback, route)` = 지금 설계를 사용자의 말대로 AI가 고침(`prompts.FLOW_REVISE_SYSTEM` — 설계 JSON 모양·장면의 장치만) → `flowgen.normalize`로 검사, 걸리면 그 오류를 주고 한 번 되묻는다.
  API `scene_spec_suggest(path, emitter)` · `scene_spec_revise({path, spec, feedback, route})`(스레드) · `scene_spec_poll(id)`.
  화면(`#scSpecBox`): [흐름 자동으로 잡기] `#scAutoBtn` · 시작점 `#scAutoStart` · 근거 `#scAutoWhy` · [흐름 고치기] `#scFix`/`#scFixBtn`(고친 요약 `#scFixOut`, [고치기 전으로] `SC.specBefore`).
  **저장해 둔 설계가 없는 장면을 열면 자동으로 잡아 넣는다**(`scAuto(null, true)`), 있으면 경로만 그린다. 배치도에는 주황 선 + 화살표(`LayoutMap.setRoute` — Emitter → 설비 가운데들 → Remover, "시작"·"끝").
  **어림이다**: 설비의 폭·분류기가 보내는 방향은 모른다. 갈림길에서는 곧은 쪽을 고른다. tests/test_flowauto.py(작은 배치 · 가짜 AI).
  **분기점**(사용자: 본 흐름에서 아래로 갈라지는 컨베이어를 가리키며 "엄연히 흐름의 일부이고 분기점인데 알아서 인식하게 하거나 유저가 분기점임을 인식시키게"): `_walk`(따라가기 하나로 — `trace`도 이것)가
  고르지 않은 쪽 가운데 곧은 컨베이어로 바로 들어가는 것(1.3 m 안)을 `alts[(갈라지는 설비, 그쪽 첫 설비)]`로 모은다(분류기 앞의 컨베이어에서는 안 적고 그 분류기에서 적는다).
  `branch(layout, main, first, junction)` = 그 분기를 따라감 — 본 흐름의 설비에 닿거나 **옆구리로 들어가면 합류**(Remover보다 먼저 본다), 아니면 Remover·막다른 곳까지 →
  {from, from_name, parts, joins, end, stop, text, tags(갈라지는 설비의 방향 태그 — DRIVE는 뺌), guess(분기 쪽 이름과 닮은 태그: 'Lid branch' ↔ 'To lid line'), runs(분기 컨베이어), step(그 분기점을 지나는 단계 — `spans`)}.
  사용자 장면: Feed merge → IN Hold(Remover), IN Route → Lid branch … (본 흐름에 합류). QC 리젝트처럼 분류기에서 2 m 넘게 떨어진 것은 못 찾는다 → **사용자가 짚는다**: 공정 설계 창 배치도에서 그 컨베이어 우클릭 → [여기서 갈라지는 분기로 넣기]
  (`scBranchAt` → API `scene_spec_branch(path, route, part)` — 들어가는 끝에서 3 m 안의 본 흐름 설비가 분기점). 화면 `#scBranches`(`scRenderBranches`): 분기마다 [보내는 태그] 고르기 + [설계에 넣기] =
  분기 컨베이어를 '늘 켜 둘 설비'에 + 그 단계에 분류 기준 `{when: 빈 조건, outs: [태그]}` — **어떤 조건일 때 보낼지는 사용자가 단계 카드에서 고른다**(앱은 모른다). 배치도에는 점선 + "분기 N"(넣은 것은 초록).
  **분기점을 모든 줄에서**(사용자: Twin-Cell 장면에서 "분기점 인식을 제대로 못하고 유저가 직접 수정도 못하는 것 같다 … 위에 있는 라인도 분기점이 분명 있잖아" — 위쪽 줄은 다른 Emitter의 병렬 줄이라 분기를 안 찾았고, 우클릭도 본 흐름 근처만 받았다):
  `branches(layout, lines)` — lines = [(줄 이름, 설비들, alts)] = 본 흐름 + 병렬 줄(`feeders[].alts`) → 분기마다 `line`("본 흐름"·"시작 2"·"분기 3"), **분기에서 또 갈라지는 것도**(`branch()`의 `alts`를 줄에 넣어 계속, 많아야 24개).
  사용자가 짚을 때(`scene_spec_branch`)는 이미 잡은 줄 전부(본 흐름·병렬 줄·분기)를 기준으로, 갈라지는 곳을 못 찾아도 받는다(`loose` → from None). 목록의 분기는 모두 ×로 뺄 수 있다.
  **분기의 조건은 단계가 아니라 `rules`로**: flowgen 설계에 `rules[{when(on|off|cmp), outs}]` = 운전 중 **어느 단계에서나** 조건이 맞으면 켬(`LD M0 / AND 조건 … ORB / AND M0 / OUT`) — 병렬 줄은 단계 밖에서 돌기 때문.
  화면: 설계의 '늘 보는 분류 N' 줄(`rules.j.when`·`rules.j.outs`, [＋ 늘 보는 분류 기준]), 분기의 [설계에 넣기]는 여기에 넣는다(예전엔 그 분기점을 지나는 단계의 분류 기준). `FLOW_REVISE_SYSTEM`에도 rules.
  **공정 설계 칸을 읽기 쉽게 + 누르면 그 자리로**(사용자: Emitter 9개인 Twin-Cell 장면에서 글 덩어리·설비 47개가 늘어선 화면 — "가독성이 너무 떨어진다 … 옆에 번호가 붙는 부분을 눌러도 배치도와 화면이 해당 부분으로 이동하게"):
  `scRenderFlow`(`#scAutoWhy`) = 한 줄 요약(본 흐름 설비·단계·병렬 시작점·분기점·못 정한 설비 수) + 접는 묶음 `details.aw-sec`(본 흐름의 설비 순서 `scPathChips` · 병렬 시작점마다 한 줄 · 자동으로 못 정한 설비) — `why` 글은 이제 화면에 안 쓰고 설계의 note(AI용)에만.
  `spAlways` = '늘 켜 둘 설비'를 줄마다 묶어(본 흐름 · 시작 N · 분기 N — `route.feeders[].runs`·`branches[].runs`) 10개가 넘으면 접어 둔다(`SC.alwaysOpen`). 단계 카드는 아날로그 줄을 쓸 때만 보이고([＋ 아날로그]), 위에 "단계 N개" 머리.
  **누르면 배치도와 Factory IO 화면이 그 자리로**(`scGoPart`·`scGoDev` → `scSelectPart(center)` + 가까운 카메라): 단계 번호 `[data-spgostep]`(넘어가는 조건의 센서 → 없으면 켜는 첫 설비, 그 카드에 `.cur`) · 설비 칩의 이름 `[data-spgo]` · 흐름·분기의 이름 `[data-gopart]`.
  **옮기는 설비**(사용자: "pickNplace, pusher 등과 같은 분류기(불량 제거 등)는 흐름도에 포함은 시키되, 별도의 색과 방향으로 표기"): `flowauto.handlers(layout, lines)` — 이름(prefab)으로 `HANDLERS`
  푸셔(Pusher, 2.4 m) · 집게(PickNPlace·Palletizer…, 3.2 m) · 분류기(Sorter·Turntable…, 1.2 m) · 멈춤(StopBlade·RollerStop, 1.5 m) 가운데 어느 줄(본 흐름·시작 N·분기 N) 곁에 있는 것 →
  {part, kind, label, name, x, z, to, line, at, devices}. **방향 `to`는 어림**: 설비 자리 → 가장 가까운 줄의 점 쪽 — 푸셔는 줄을 가로질러 1.6 m 더(밀어내는 쪽), 집게는 그 점까지(양쪽 화살표), 줄 위에 놓인 분류기·멈춤은 방향 없음.
  사용자 장면: QC 푸셔 → 리젝트 컨베이어 쪽, 집게 2, 분류기 5, 멈춤 4. 배치도에 **자주색**(`.route .hd` — 고리 + 종류 첫 글자 + 화살표), `scRenderFlow`의 "옮기는 설비 N개" 묶음(종류·이름·어느 줄의 어디 곁·태그, [분류에 넣기] = '늘 보는 분류'에 한 줄 — 조건은 사용자가).
  설계에는 자동으로 넣지 않는다(언제 밀고 집을지는 배치만으로 모른다).
  **배치도에서 눌러 고르고 설정**(사용자: "푸셔, 집게, 분류기, 멈춤 설비들도 배치도에서 눌러 선택, 설정할 수 있게"): `.route .hd`는 누를 수 있다 → `LayoutMap`의 `cb.onHandler(part, e)` → `hdOpen`(작은 창 `.hd-pop`, 그 설비 선택 `MAPVIEW.hdSel` + 입출력 목록 거르기 + 가까운 카메라):
  옮기는 방향 [↻ 90° 돌리기][뒤집기][없애기][처음대로] · 액추에이터마다 [잠깐 켜기](`scene_pulse` — 무엇이 움직이는지 Factory IO에서 본다)·[조건 넣기](= '늘 보는 분류'에 `{when: 빈 조건, outs: [그 장치]}`) · 센서 목록 ·
  이 설비를 켜는 '늘 보는 분류' 줄([고치기] = 설계의 그 줄로 `hdGoRule`, ×) · [흐름에서 빼기]. 사용자가 고친 방향·뺀 설비는 **설계의 `ui.hd`**(설비 번호 → {to} | {off} — 장면별 설계와 같이 저장, `flowgen.normalize`는 모르는 열쇠라 버린다)에 두고
  흐름을 다시 잡아도 입힌다(`hdApplyUi` — `route.handlersAll`에서 걸러 `route.handlers`로). '옮기는 설비' 묶음의 이름을 눌러도 같은 창, 뺀 것은 [되돌리기].
  **Emitter가 여럿 = 시작점이 여럿인 병렬 공장**(사용자: "당연히 시작점도 여러 개가 병렬로 진행되는 공장인 거니까 함께 인식하고 표현"): 고른 시작점의 줄이 본 흐름(단계로 나누는 줄), 나머지 Emitter의 줄은 `feeders`
  [{emitter, name, parts(본 흐름과 만나기 전까지), joins | end, runs, text}] — 같은 컨베이어의 Emitter는 한 줄. 사용자 장면: 팔레트 공급 → PL Index pallet에서 합류, 재작업 → Feed merge에서 합류.
  **공정 설계는 순서 하나라서** 공급 라인의 Emitter·컨베이어는 `always_on`에 넣는다— 이것은 센서가 모자란 줄만. 센서가 둘 이상인 줄은 아래 '병렬 줄'로 따로 돈다.
  **병렬 줄마다 따로 도는 순서 회로**(사용자: "병렬 줄마다 따로 단계로 도는 순서 회로도 만들어줘"): flowgen 설계에 `lines[{name, start, end, repeat, steps}]`(많아야 `LINE_MAX` 12줄) — 위의 start·end·steps가 본 흐름(0번 줄).
  `seq_devs(n)` = n번 줄의 안쪽 장치: 단계 D(200+20n) · 복사 D(201+20n) · 완료 횟수 D(210+20n) · 단계 시간 T(100+100n+k) → 본 흐름은 예전 그대로 D200·D201·D210·T101~, 병렬 줄 1은 D220·D221·D230·T201~.
  `build_il`은 줄마다 같은 순서 회로(정지하면 0 · 스캔 처음 복사 · 0단계 시작 지점 대기 · 단계 넘어가기 · 끝 지점 세기)를 만들고, 출력은 **모든 줄의 단계를 OR**(`LD= D200 K3 / OR= D220 K1 …`). 운전(M0)·늘 켜 둘 설비·늘 보는 분류는 같이 쓴다.
  `normalize`는 `_steps(steps, dv, "병렬 줄 N ")`로 줄마다 검사, `spec_text`는 "[본 흐름]"·"[병렬 줄 N: 이름]" 덩이로.
  `flowauto`: 병렬 줄(`feeders`)마다 `_line_steps`(본 흐름과 같은 방법 — 센서 사이마다 한 단계)로 나눠 `spec.lines`에 넣는다 — Emitter·Remover·첫 센서 앞 컨베이어는 늘 켜 둘 설비, 단계가 맡는 컨베이어는 거기서 뺀다. `feeders[].line`(몇 번째 병렬 줄)·`steps`.
  센서가 둘보다 적은 줄(사용자의 Base-Lid-Main의 팔레트 공급·재작업 줄)은 예전처럼 늘 돌린다. 화면: 설계 아래 `details.sp-line`(이름·시작/끝 지점·되풀이·단계 카드 `spStepsHTML("lines.N")`·[줄 지우기]) · [＋ 병렬 줄 추가],
  단계 카드의 단추는 `data-base`("" = 본 흐름)로 줄을 가린다(`spStepsOf`). `FLOW_REVISE_SYSTEM`에도 lines. tests: test_flowgen(두 줄이 따로 넘어가는지 시뮬레이터) · test_flowauto(센서 있는 병렬 줄 → 단계). 배치도에는 청록 선 + "시작 2"·"시작 3", `why`에 "시작점 N(병렬)".
- **공정 설계할 때 실물로 알아보기**(사용자: "옆에 factoryio 화면을 보면서 직관적으로 시작점과 끝지점을 정하게, 입출력을 누르면 화면이 그에 맞춰 이동" → Factory IO 카메라를 밖에서 그 설비로 보낼 길은 없다 → **방법 1(이것) + 방법 2(배치도 — 아직)**):
  `#sceneDlg` 오른쪽 칸(`.sc-right`): Factory IO 화면(`fio_view`) + 입출력 목록 `#scTags`(`scRenderIo`) — 센서는 지금 켜짐/꺼짐 불(`scene_live` 0.6초마다, 창이 열려 있을 때만), 바뀌면 노랑 + `#scRecent`("방금 바뀐 센서"),
  센서 줄의 [시작]·[끝] = 시작·끝 지점으로(`scMarkPicks`), 액추에이터 줄의 [잠깐 켜기] = `scene_pulse(addr, 1.5)`(직접 쓰고 시간 뒤 끔 — 앱이 연결돼 RUN 중이고 매핑된 주소면 PLC 장치를 잠깐 강제), `#scFilter`로 거르기.
  `factoryio.find_server`(응답하는 Modbus 서버 — `Api._fio_server`가 15초 기억). 시작·정지 버튼은 그 종류가 하나뿐일 때만 미리 고른다(큰 장면에서 엉뚱한 것을 고르지 않게).
  **방법 2 = 배치도**(만듦): `factoryio.read_layout`(설비마다 위치(m)·Forward·길이(이름의 4M)·이어진 태그·"구역", 저장된 카메라의 Pivot) → `scene_info`의 `layout` → `#scMap`(SVG, `scRenderMap` — 컨베이어는 Forward 쪽으로 긴 네모, 센서는 동그라미, 태그 있는 설비는 네모, 태그 없는 것은 회색 점).
  휠 = 확대 · 끌기 = 이동 · [돌리기]/[뒤집기](Factory IO에서 보는 방향과 맞추기, localStorage `gx_map_view`) · 켜진 센서·설비는 초록(`scMapLive`) · 시작/끝 지점 표시(`scMapMarks`).
  설비를 누르면 그 입출력만 목록에(`scSelectPart`), 목록의 줄을 누르면 배치도가 그 설비로 — 둘 다 **가장 가까운 저장 카메라로 Factory IO 화면 전환**(`scNearestCam` → `scene_camera(i)` = Camera Position 태그에 i + 설정 `fio_cam_first`).
  **카메라 번호가 0부터인지 1부터인지는 확인 못 함**(설명서 사이트가 이 환경에서 안 열림) → 화면의 [첫 번호]로 바꾸게 함. 카메라 태그가 드라이버에 안 이어진 장면에서는 이유를 한 번 알려 준다. 폭·컨베이어 아닌 설비의 크기는 모른다(대략의 표시).
  **앱이 제어 태그를 이어 주기**(사용자: DRIVERS 화면에 빈 Holding Reg 칸이 없어 "이건 뭐 어쩌란 거임?" → "앱이 대신 하게 단추"): `factoryio.wire_controls(path)` — 장면 파일의 `<ModbusTCPServer>` 칸에
  Run·Pause·Reset(코일)·Camera Position(Holding Register)·Running·Paused(Discrete Input)를 잇는다. 빈 칸(PointIOKey가 0뿐인 GUID)이 있으면 거기에, 없으면 `PointIOCount`의 개수를 늘리고 새 `<BitOutputN PointIOKey=… />` 줄을 `<Properties` 앞에.
  **글을 그대로 두고 그 줄들만 고친다**(BOM·줄바꿈 보존 — 실제 장면에서 개수 한 줄 + 새 줄 6개만 달라짐), 원본은 `<이름>.factoryio.bak-날짜시각`, 고친 뒤 다시 읽어 예전 태그가 그대로인지·새 태그가 이어졌는지 확인하고 어긋나면 쓰지 않는다. 다시 눌러도 또 고치지 않는다.
  API `scene_wire_controls(path)`(path 없으면 매핑의 scene). 단추: 배치도 아래 안내(`.sc-camwarn`)의 [앱이 대신 이어 주기], Factory IO 화면 창의 '단추를 쓸 수 없는 이유' 옆. 고친 뒤 **Factory IO에서 저장하지 말고 장면을 다시 열어야** 한다(확인 창·알림에 적음).
  사용자가 보여 준 CONFIGURATION 화면: I/O Points의 Digital Inputs / Digital Outputs / Register Inputs / Register Outputs = Offset·Count(= 파일의 BitInput/BitOutput/NumericInput/NumericOutput Offset·Count), I/O Config는 Write Digital = Inputs · Read Digital = Coils · Write Register = Input Registers · Read Register = Holding Registers, 포트 504.
  **사용자 PC에서 확인: 이어 준 장면이 Factory IO에서 잘 열린다**(센서 83 → 85). 그런데 "배치도에서 눌러도 화면 변화가 없다" — 그때 Factory IO는 편집 모드였다(실행 중이 아니면 드라이버 값이 안 먹는 것으로 보인다, 확인 전).
  그래서 `scene_camera`가 `wrote`·`addr`·`running`(Running 태그가 이어져 있으면)·`can_run`을 돌려주고, 배치도 아래 `.sc-camstat`에 "○○ 보냄 (Holding Reg 13 ← 0)"과 실행 중이 아니면 그 사실 + [▶ Factory IO 실행]을 늘 보여 준다(조용히 실패하지 않게).
  **진짜 원인은 장면 추측이었다**(사용자: "등록해도 이러고 재생 버튼 눌러놔도 이러는데" — DRIVERS에는 Holding Reg 13 = Camera Position인데 앱은 "이어져 있지 않다"):
  `scene_camera` → `fio_controls` → `survey`가 장면을 **추측**했고, 이 장면은 CurrentDriver=0('없음')으로 저장돼 있어 추측(`modbus_server`인 것만)에서 빠졌다.
  고침: `scene_camera(index, path)`는 **지금 보고 있는 장면 파일**에서 태그 주소를 읽는다(`_ctl_use`), `fio_controls`는 매핑의 scene → 공정 설계 창에서 마지막으로 고른 장면(`_ctl_scene`) → 추측 순,
  `survey(…, scene_path)`는 지정한 파일을 장면 폴더 목록에 없어도·드라이버가 '없음'이어도 그대로 읽는다. **제어 태그 주소는 추측한 장면에서 가져오지 말 것.**
  **사용자 PC에서 확인: 카메라 단추를 누르면 그 카메라 구도로 바뀐다**(Camera Position 태그 동작 — 첫 번호 0으로 맞는 듯). 그런데 "배치도 아이템을 누르면 아무 반응이 없다" —
  저장된 카메라가 5개뿐이라 대부분의 설비가 지금 카메라와 같은 카메라에 속했고, 그때 앱은 아무것도 안 보내고 아무 표시도 안 했다.
  고침: 같은 카메라여도 다시 보내고 상태 줄에 그 이유를 적는다 + **[구역마다 카메라 만들기]** = `factoryio.add_area_cameras(path)`:
  `area_clusters`(태그 있는 설비·컨베이어를 반지름 5 m로 묶음 — 사용자 장면은 17구역, 설비에서 가장 가까운 카메라까지 가운데값 1.7 m) → `<Camera>` 칸의 기존 카메라 뒤·`Current` 앞에
  `GXW NN - 구역 이름`(OrbitCamera, 보는 점 = 구역 가운데 y 1, 카메라 = 보는 점 + (-2, +8, -6))을 넣는다. 기존 번호는 안 바뀌고, 다시 누르면 'GXW ' 것을 지우고 새로 만든다. 백업·다시 읽어 확인은 wire_controls와 같다.
  **사용자 PC에서 확인: Factory IO가 이렇게 넣은 카메라를 받아들이고 태그로 전환된다. 첫 번호는 0이다**(Camera Position 값 n = 파일의 n+1번째 카메라).
  근거: 사용자 화면 두 장 — 5를 보냈더니 'GXW 01 - IN Raw'(파일 순서 5, 0부터) 구역이, 15를 보냈더니 'GXW 11 - QC'(순서 15)가 보였다(장면 파일의 구역별 설비와 맞춰 봄).
  한때 사용자가 첫 번호를 1로 두었고 나도 기본값을 1로 바꿨다가 "카메라 화면이랑 선택한 설비랑 따로 논다"는 말을 들었다 — 그 앞의 "구도가 멀다"도 번호가 밀려 옆 구역을 본 것이었다.
  그래서 설정 열쇠를 `fio_cam_first`(기본 0)로 바꿔 예전 `fio_cam_base`에 저장된 1을 버렸고, 구도는 원래의 비스듬한 `CAM_OFFSET = (-2, 8, -6)`으로 되돌렸다(화면에서 잘 보였다). [첫 번호] 선택은 남겨 둔다.
  **가려서 안 보일 때**(사용자: "아직 다른 설비에 가려져서 … 카메라를 더 만들거나, 구도를 컨트롤할 수 있게"): `add_area_cameras(path, radius, dist, views)` —
  ① `best_view` = 네 방향(`view_offset(k)` — CAM_OFFSET을 90°씩 돌림) 가운데 높은 설비에 덜 가리는 쪽을 구역의 기본 카메라로(`view_blocked`: 시선이 `TALL`의 설비 위로 지나가는지.
  **높이·폭은 장면 파일에 없어 이름으로 어림한 값** — 랙·스태커 크레인 7 m …). ② views면 구역마다 다섯 개: `GXW 03 - …`(기본) · `03b`·`03c`·`03d`(90°씩) · `03t`(위).
  화면: 방향 카메라는 목록·배치도에 안 그리고(`camIsVar`) `.sc-camdir` [보는 방향] 단추(`CAMDIRS`, `camDir`)로 바로 전환 — 구역마다 고른 방향을 기억(`MAPVIEW.dirs`, `camWithDir`).
  만들기 설정(카메라 막대, localStorage `gx_cam_opts`): 구역 크게 5 / 보통 3.5 / 작게 2.5 m(사용자 장면 17 / 28 / 39구역) · 거리 0.6 / 1 / 1.5배 · 방향 여럿(기본 켬). API `scene_add_cameras(path, opts)`.
  **Factory IO가 카메라 100개 넘게 저장된 장면을 잘 여는지, 고른 방향이 실제로 덜 가리는지는 PC에서 확인 전.** 카메라를 밖에서 자유롭게 돌릴 길은 여전히 없다(저장된 카메라끼리 바꾸기뿐).
  **우클릭으로 카메라 넣기**(사용자: "배치도에서 우클릭해서 카메라 추가 생성 하게 못하나?"): `LayoutMap`의 contextmenu → `cb.onMenu({x, z(미터 — xy()를 거꾸로), part, cam, cx, cy})` → `mapMenu` → `ctxMenu`(작은 메뉴 `.ctx-menu`, 열린 dialog 안에 붙임).
  [이 설비를/여기를 보는 카메라 추가] = `factoryio.add_camera(path, x, z, label, dist, views)` — 이름 `MY NN - 글`(방향 여럿이면 b·c·d·t도, `camVar`가 GXW와 같이 다룬다), Current 바로 앞에 넣는다.
  'GXW '가 아니라 구역 카메라를 다시 만들어도 남는다. 넣은 카메라 위에서 우클릭 → [카메라 지우기] = `remove_camera`(그 번호의 방향 카메라도 같이, MY만). 둘 다 `_camera_edit`(백업 · 다시 읽어 태그·설비 확인). API `scene_camera_edit(path, {op, …})`.
  거리·방향 여럿은 카메라 막대의 설정(`camOpts`)을 따른다. 여러 개 넣고 Factory IO에서 장면을 한 번만 다시 열면 된다(알림에 적음).
  **카메라 줄을 알아보기 쉽게**(사용자: 단추 33개가 늘어선 화면 — "가독성이 너무 떨어진다, 직관적으로 카메라 지점을 알 수 있게, 이름도 알기 쉽게"): `camBarHTML` =
  한 줄(`.cam-row`): ◀ [카메라 고르기 `select[data-camsel]` — 묶음: 원래 있던 카메라 / 구역 카메라 / 내가 넣은 카메라] ▶(`camStep`) · 돌려 보기 [⟲ 왼쪽][오른쪽 ⟳](`camRot` — "", b, c, d를 돈다)[위에서][처음 방향] · [설비를 누르면 화면도 따라가기].
  상태 줄은 "지금 화면: 구역 25 · WH Inbound curve"(`camNice` — GXW/MY 이름을 풀어 씀, 주소·값은 ⓘ의 title로). 만들기·설정은 접힌 `details.cam-make`(열림 여부 `gx_cam_make`): 구역 나누기 · 카메라 거리 · 방향마다 저장 · [구역 카메라 자동으로 만들기] · 직접 넣기 안내 · 표시 설명 · 카메라 번호의 시작.
  배치도: 카메라는 색 동그라미 + 짧은 번호(`camTag` — 구역 = 숫자(보라), 내 것 = M1(주황), 원래 것 = C1(파랑)), 지금 카메라는 **서 있는 자리에서 보는 점까지 점선**(`LayoutMap.camView`, `read_layout`의 cameras에 `cx`·`cz` 추가; 위에서 보는 것은 점선 동그라미).
  **카메라 자리를 끌어 옮기기**(사용자: "카메라가 바라보는 각도(검은 점선과 검은 점)를 직접 잡아서 움직이면 그 각도가 화면에 적용되게"): 배치도의 검은 점(`.camview .eye`)을 끌면(`LayoutMap.bind`의 `eye` — 놓을 때 `cb.onCamMove(i, x, z)`)
  `camMoved` → `scene_camera_edit(path, {op: "move", name, cx, cz})` → `factoryio.move_camera`(그 카메라의 `<CameraPosition X Z>`만 고침 — 보는 점·높이는 그대로, 원래 있던 카메라도 된다).
  **Factory IO 화면에 바로 적용되지는 않는다** — 설명서를 다 봤지만(콘솔 `camera.position_index`, Web API는 태그 읽기·쓰기뿐) 열려 있는 장면의 카메라를 밖에서 움직일 길이 없다. 그래서 장면 파일에 저장하고 상태 줄에 [⟳ Factory IO 새로 고침]을 낸다.
  `_camera_edit`은 10분 안에 만든 백업이 있으면 새로 만들지 않는다(끌 때마다 백업이 쌓이지 않게). 참고: Web API(`app.web_server = True`, 7410, Ultimate 판)의 `GET /api/tags`는 **지금 열린 장면의 태그**를 준다 — 열린 장면이 무엇인지 확인하는 데 쓸 수 있다(아직 안 씀).
  **끄는 대로 바로 바뀌게**(사용자: "카메라 각도를 추가하는 게 아니라 원하는 각도로 옮기는 것뿐인데 새로고침까지 해야 하나?"): 열린 장면의 카메라는 밖에서 못 움직이지만 **저장된 카메라끼리의 전환은 바로 된다** →
  방향을 촘촘히 저장해 두고(`views` = 방향 수 — 화면은 8: `view_offset(k, dist, n)`이 360/n°씩, 이름 `GXW 03b`~`h` + `t`; `_n_views`: True = 4), 점을 끄는 동안 `cb.onCamAim(x, z)` → `camAim`이
  같은 곳을 보는 카메라들(`camSiblings`) 가운데 끄는 쪽 각도에 가장 가까운 것으로 `fioCamera`(가운데 30% 안으로 끌면 `t` 위에서). 장면 파일을 안 고치니 새로 고침이 없다.
  방향 카메라가 3대 미만인 카메라(원래 있던 것·하나만 만든 것)는 예전대로 자유롭게 옮겨 저장 + 새로 고침(`camMoved`). `camRot`은 그 구역에 저장된 방향만큼 돈다. 예전에 5개(4방향 + 위)로 만든 장면도 끌기가 바로 된다(90° 단위).
  **카메라 표시는 흐리게**(사용자: "배치도에서 카메라 표시는 반투명으로(더 나은 방법이 있다면 그것으로) 흐름을 보고 설정하는 것에 방해가 되지 않도록"): `MAPVIEW.camShow` dim(기본)·full·off —
  배치도 줄의 단추 `[data-mapcams]`(흐리게 → 또렷이 → 숨김, localStorage `gx_map_cams`, `mapCamShow`가 svg에 `cams-dim`/`cams-off`). dim = 작고 투명도 0.3(마우스를 올리면 또렷이, 지금 카메라는 0.85),
  **겹친 자리를 누르면 설비가 먼저**(`elementsFromPoint`로 아래 것까지 봐서 hd → part → cam; full일 때만 cam이 part보다 먼저). off는 카메라와 보는 방향 점선까지 숨긴다.
  **배치도는 누를 때 확대를 바꾸지 않는다**(사용자: "zoom은 유저가 정한 것에서 임의로 바뀌지 않도록") — 목록의 줄을 누르면 그 설비가 가운데 오게 옮기기만 하고, 배치도에서 누르면 그대로.
  **화면·배치도가 가운데**(사용자: "화면과 배치도를 메인으로 두는 게 직관적"): `#sceneDlg` = `.sc-main`(Factory IO 화면 + 큰 배치도, 창 높이를 채움) | `.sc-side`(장면 고르기 · 입출력 목록 `details.sc-box` · 공정 설계 · 결과).
  단계는 표가 아니라 카드(`.sp-step`). 배치도에서 설비를 누르면 배치도도 그 설비로 다가간다. **카메라 태그가 안 이어진 장면**(사용자 PC에서 "눌러도 화면 변화가 없다" — 원인이 이것, 그리고 Factory IO 창이 최소화돼 있었다):
  `scene_info`·`project_layout`의 `cam_tag`가 false면 배치도 아래에 늘 안내(`.sc-camwarn`)를 보이고, 설비를 눌러 따라가는 전환은 알림 없이 건너뛴다.
  **문제 고치기·해설을 하면서도 본다**(사용자: "AI와 문제점 수정·개선을 시킬 때도 배치도와 화면을 보면서"): 배치도는 `LayoutMap` 클래스 하나(app.js — `SCMAP` 공정 설계 창, `FVMAP` Factory IO 화면 창; 방향 `MAPVIEW`는 같이 쓴다).
  Factory IO 화면 창 `#fvMapBtn` → `#fvMapBox`: `Api.project_layout`(= `tutor.project_layout` — 매핑의 `scene` 장면, **태그의 장치를 이 프로젝트의 매핑대로** 바꿈) → 설비를 누르면 `#fvPart`에 입출력,
  장치를 누르면 래더에서 그 장치를 쓰는 자리로(`tutorGoInstr`), [이 설비로 묻기·고치기] = `tutorFocus`(해설 패널 입력칸 위 `#tutorFocus`) → `tutor_start`·`fix_start`의 `focus` → `prompts.focus_note`.
  AI에게는 `tutor.layout_text`(설비 배치: 좌표·구역·종류·장치, x 순)가 `_factoryio` 끝에 붙는다 — 무엇이 무엇 옆에 있는지.
  **장면 파일에서 확인한 사실**(사용자가 보낸 Base-Lid-Main.factoryio — 설비 212개, 센서 83·액추에이터 115·아날로그 29·13): `<Object><Proxy PrefabName Key><Position X Y Z/><Rotation X Y Z W/><Forward/><Up/><Right/>` —
  **위치 단위는 1/8 m**(MachiningCenter X=196 → 24.5 ≈ 저장된 카메라 '01 - Machining'의 Pivot X=24). `<Camera><CameraPosition Name Type="OrbitCamera"><Data><CameraPosition X Y Z/><PivotPosition X Y Z/>`(미터) = 저장된 카메라들.
  태그 이름은 "구역 | 이름" 꼴. 이 장면은 CurrentDriver=0(없음)으로 저장돼 있어도 ModbusTCPServer 칸에 태그가 이어져 있다. 이 파일은 사용자 것이라 저장소에 넣지 않았다.
- **돌려 본 뒤 설계 고치기**(사용자: "AI로 흐름 고치기는 래더를 다 만들고 작동을 하고 나서 QA하는 느낌으로 하는 부분 아닌가?" → "만들어"): [문제 고치기]는 래더를 직접 고쳐서 설계에서 다시 만들면 사라진다 → **수정이 설계에 남는 길**.
  `flowauto.fix_design(llm, scene, layout, spec, problem, observed, images)` — AI는 설계를 통째로 다시 쓰지 않고 **고칠 곳만**(`ops`: set · append · insert · remove, path = "steps.6.until"·"lines.0.steps.2.outs" — 0부터) 낸다(`prompts.DESIGN_FIX_SYSTEM`:
  cause·summary·ops·cannot). `apply_ops`로 입혀 `flowgen.normalize` — 걸리면 그 오류를 주고 한 번 되묻는다. 큰 설계도 답이 짧아 잘리지 않는다.
  `observed` = `Api._design_observed`: 줄마다 지금 몇 단계인지(D200·D220… → 단계 이름·넘어가는 조건·JSON 자리) + 지금 값 + 최근 60초에 바뀐 순간(`Recorder`).
  API `design_info`(이 프로젝트의 매핑 scene에 설계가 저장돼 있는가) · `design_fix_start({problem, focus})`(스레드 — 고친 설계를 `scenegen.from_spec`으로 래더까지 만들어 검사, 설계 글의 바뀐 줄 `diff`,
  지금 래더가 설계에서 나온 그대로가 아니면 `hand_edits`) · `design_fix_poll` · `design_fix_apply`(`apply_il`로 바꿔 넣고 `scene_spec_save`, 되돌리기 더미에 예전 프로그램과 **예전 설계**) — `fix_undo`가 설계도 되돌린다.
  화면: 해설 패널의 [설계 고치기] `#designSend`(Ctrl+Shift+Enter, 설계가 있는 프로젝트에서만 보임 `designCheck`) → 카드에 원인·설계에서 고칠 곳(＋/－ 줄 `.design-diff`)·설계로 못 고치는 것 → [설계에 적용하고 래더 다시 만들기].
  tests/test_designfix.py(가짜 AI: 고침 입히기 · 되묻기 · 적용 · 되돌리기). **실제 AI·실제 Factory IO로는 확인 전.**
- **QA 세션**(사용자: "래더 적용해서 factory io를 보면서 qa를 실시간으로 할 수 있는 세션을 만들어줘"): 해설 패널 아래 [QA 세션] `#qaBtn` → `qaStart` = 해설 패널 + Factory IO 화면 창 + 배치도를 띄우고
  `Api.qa_start`(Factory IO 연결(`_fio_server`의 포트) → PLC RUN → `fio_control("run")` — 된 것·안 된 것을 `steps`로, 안 돼도 세션은 연다). 상황판 `#qaBoard`(해설 패널 위)가 0.7초마다 `Api.qa_state`를 그린다:
  줄마다 {지금 단계 k/n · 단계 이름 · 기다리는 것(`wait` — 그 장치의 지금 값) · 그 단계에 머문 시간(`_qa_seen`: 단계가 바뀐 때부터) · 완료 수} + 장면의 Emitter가 켜져 있는지(`emitters` — 꺼진 것은 빨강, [모두 켜게 고치기]).
  한 단계에 '멈춤 기준'(기본 25초, `gx_qa_stall`)보다 오래 머물면(시간 대기는 빼고) **멈춤** → [AI에게 고치게] = `qaProblem`(어느 줄 몇 단계·몇 초·기다리는 조건·켜는 설비) → `designAsk`(설계 고치기와 같은 수정안 → 적용).
  줄을 누르면 배치도·화면이 기다리는 센서로, 배치도에는 줄마다 기다리는 센서에 "대기" 고리(`FVMAP.setFocus`). 상황판은 계속 다시 그리므로 단추는 `pointerdown`에서 받는다. 설계가 없는 프로젝트는 상황판 없이 화면·배치도 + [문제 고치기].
  `qa_state`는 장면·설계를 `_qa_cache`에 기억(파일 시각·설계가 바뀌면 다시). **실제 Factory IO로는 확인 전**(미리보기·가짜 AI로 뜨는 것만 봄, '멈춤 → 고치게' 단추는 눌러 보지 못했다).
  같이: `flowauto.suggest`가 **장면의 모든 Emitter**를 늘 켜 둘 설비에 넣는다(사용자: "emitter에서 아이템들이 한꺼번에 나오질 않는다" — 곁에 컨베이어를 못 찾은 Emitter는 빠져 있었다. 사용자 장면에서 이것이 원인인지는 확인 전).
  **Factory IO 화면 창은 보기만**(사용자: "프레임이 너무 떨어진다 … 카메라 이동, 각도 조절, 재생 일시정지 새로 고침 정도만"): 리셋·카메라 번호·마우스 조작(실험)·다시 조사 단추를 뺐다(`.fv-x`, `fvMouseOn` = false).
  프레임: 영상 폭은 1280까지(`STREAM_MAX_W`), `grab_fast`가 큰 창(사용자 창 3840×2054)은 `Image.reduce`로 정수배 먼저 줄임, JPEG 품질 62, 창 머리에 실제 "초당 N장"(`Stream.fps` → `fio_view_info`의 fps).
  **얼마나 빨라졌는지는 PC에서 확인 전** — 4K 창을 PrintWindow로 찍는 시간 자체는 못 줄인다(Factory IO 창을 작게 하면 더 부드럽다고 title에 적음).
  **QA 세션을 여는 곳**(사용자: "AI랑 qa하는 세션이 어디인 거임??" — 해설 패널 아래 작은 단추뿐이라 못 찾았다): 도구 모음 오른쪽 **[QA 세션]** `#qaTb` · 해설 메뉴 · 공정 설계 창 아래 **[프로젝트로 열고 QA 시작]** `#scOpenQa`(`scOpenProject(true)` — 열고 바로 `qaStart`).
  [프로젝트로 열기]만 눌렀을 때의 알림도 도구 모음의 [QA 세션]을 가리킨다.
  **그림 위에서 마우스로 카메라**(사용자: "여기서 마우스로 카메라 이동, 카메라 각도 이동은 되게 못하나?"): 자유로운 조작은 길이 없어(위 참고) **저장된 카메라끼리 전환**으로 — `camGestures(img)`(`#fvImg`·`#scImg`):
  끌기 = `camPan(dx, dy)`(끈 반대쪽 53° 안의 가장 가까운 이웃 카메라로, 보는 방향 글자는 그대로) · 오른쪽 끌기/Shift+끌기 = 70px마다 `camRot` · 휠 = `camTop`(위에서 `t` ↔ 앞서 보던 방향).
  지금 카메라를 모르면(`MAPVIEW.cam` −1) 먼저 첫 구역 카메라로 맞춘다(`camEnsure`). 화면의 오른쪽 = Unity 좌표로 앞 (fx, fz) → (fz, −fx)라고 잡았다 — **좌우가 맞는지는 PC에서 확인 전**. 구역 카메라가 없으면 원래 카메라 사이만 오간다.
  **수정안은 적용해야 고쳐진다 — 그것이 보이게**(사용자: 수정안 카드를 보고 "이러면 고쳐진 건가?" — 적용 단추가 긴 바뀐 줄 아래에 있어 화면 밖이었다): `designRender`의 맨 위 `.fix-acts.design-top`(붙박이)
  "아직 적용되지 않았습니다 … [설계에 적용하고 래더 다시 만들기]", 바뀐 줄은 `details.design-diffbox`로 접음. 적용하면 "✔ 적용했습니다" + [처음부터 다시 돌리기] `[data-qareset]` → `Api.qa_restart`
  (줄마다 단계·복사 D를 0 + Factory IO Run을 껐다 켬 — Run 태그가 없으면 단계만, `reset` False). 상황판에도 [처음부터 다시].
  **상황판을 세 칸으로 다시**(사용자: "qa세션이 너무 난잡해서 뭐가 문제인지 어디가 진행 중인지 어디서 뭘 고치라고 해야 할지 감이 안 온다" — 줄마다 단추·긴 글, 그 아래 해설 목록에 긴 수정안 카드): `qaPaint` =
  ① `.qa2-head` 한 줄 상태("● 연결됨 · 돌아가는 중" / "⚠ 확인 필요" + 안 된 것만) · [처음부터 다시]·[다시 붙이기]·[끝내기] · ⚙(멈춤 기준)
  ② **`.qa2-now` 지금 할 일 — 늘 하나만**(`qaNowHTML`): 멈춘 곳 없음 / Emitter 꺼짐 / **N줄이 멈춤 → [AI에게 고치게 (멈춘 N줄 한 번에)]**(`qaFixAll` — 입력칸에 적어 둔 '본 것'도 같이) / AI가 찾는 중 /
  수정안(원인·고칠 것 + **[적용하고 처음부터 다시 돌리기]** `qaFixApply` = `design_fix_apply` → `qaReset`, 바뀌는 줄은 접음) / 적용함([되돌리기]). 수정안은 해설 목록의 카드가 아니라 여기 뜬다(`QA.fix`).
  [자동 적용]이 켜져 있으면 수정안이 오는 대로 적용하고 다시 돌린다.
  ③ `.qa2-table` 줄 표: 상태(● 진행 · ⏸ 멈춤 · … 대기) · 줄 · 단계(막대) · 기다리는 것 · 머문 시간 · 완료 — 누르면 배치도·화면이 그 센서로. 줄마다 있던 [AI에게 고치게]는 없앴다.
  ②·①은 내용이 바뀔 때만 다시 그린다(`qaSet` — 펼친 것이 안 닫히게). QA 중에는 해설 패널의 주제 단추를 숨긴다(`#tutorPane.qa-on`). 해설 패널의 [설계 고치기]·[분류·설정 정하기]는 그대로(카드로).
  **구역별로 차근차근**(사용자: "구역별로 차근차근 풀어나가도록 하자"): `qa_state`의 줄마다 `zones[{name, from, to, dev, state done|now|todo}]` — 이어진 단계를 그 단계가 다루는 설비의 구역 이름(기다리는 센서의 "구역 |", 없으면 켜는 첫 설비)으로 묶고,
  줄이 가장 멀리 간 단계(`_qa_far` — `qa_start`에서만 비움, [처음부터 다시]로는 안 지워져 풀어 놓은 구역이 '통과'로 남는다)를 넘은 구역은 done.
  화면: 줄 표 대신 줄마다 구역 칩(`.qa2-z` — ✔ 통과 › ▶ 지금 / ⏸ 멈춤 › 아직; 누르면 그 구역으로). '지금 할 일'은 멈춘 줄 가운데 **맨 앞 하나의 구역만**: "먼저 풀 곳: 본 흐름 · Base CNC 구역" + [이 구역을 AI에게 고치게] `[data-qafixone]`
  (`qaZoneProblem` — "이 구역(from~to단계)만 고친다, 다음 구역의 첫 센서에 닿게, 다른 구역·줄은 건드리지 말 것"), 그다음 차례는 글로만. [멈춘 N줄 한 번에]는 작은 단추로 남겼다.
  **사용자가 구역을 고르고 → AI와 고치고 → 돌려 보며 판별 → 다음 구역**(사용자: "유저가 풀어갈 구역과 설비를 정하고 그걸 ai랑 같이 qa하면서 수정하고 실시간으로 실행해보면서 개선되는지 여부를 판별하고 다음으로 넘어가는 식" — 위의 '맨 앞 멈춘 구역을 앱이 고름'은 추천 단추로만 남았다):
  `QA.target {li, name, occ, passes, fixes, prevK, prevDone}` — 구역 칩 `[data-qazone]`·추천 단추 `[data-qapick]`·**배치도의 설비**(`qaPickPart` — 그 설비의 장치를 쓰는 구역, `zones[].devs`)로 고른다(`qaSetTarget`). 단계가 끼워져도 이름+몇 번째로 다시 찾는다(`qaTargetZone`).
  '지금 할 일' = "지금 푸는 구역: 줄 · 구역" + 상태(멈춤/지나는 중/부품 대기) + **판별**(`qaTrack`이 0.7초마다: 줄의 단계가 구역 끝을 넘으면 `passes`++ — "✔ 고친 뒤 N번 통과 → 다음 구역에 닿음" / "✖ 수정 N번 뒤에도 멈춤" / "지켜보는 중")
  + 그 구역의 단계표(`zones[].steps` — 켜는 설비 · 넘어가는 때, 지금 단계 강조) + [이 구역을 AI에게 고치게](`qaTargetProblem` — 이 구역의 단계 글·지금 상황·이미 적용한 수정 수·"이 구역만"·사용자가 적은 '본 것'; 멈춰 있지 않으면 본 것을 적어야 보낸다)
  · [처음부터 다시 돌려 보기] · [✔ 됐다 — 다음 구역으로](`qaNextZone` — `QA.solved`에 표시(칩에 ✓), 다음 구역·다음 줄). 적용하면 `fixes`++·`passes` 0.
  **QA에서 Factory IO 장면의 설정도 넣는다**(사용자: "factory IO 쪽도 수정되게 못하나?" → "앱이 설비 위치는 못 움직이니까 위치 이동은 유저가 하고, 설정이나 분류 기준 같은 것들은 유저랑 AI가 QA하면서 자동으로 값들을 설정하고 입력하게"):
  `factoryio.read_settings(path)` = 고칠 수 있는 설정 {items[{id E1·S3, key(Proxy Key), kind, prefab, name, values, parts, bases}], part_names, base_names} — 장면 파일의
  `<Emitter MinTimeToEmit MaxTimeToEmit UpTo RandomPartPosition RandomPartOrientation><Bases …/><Parts …/></Emitter>`와 `<Sensor Range="…"/>`(Base-Lid-Main에서 확인).
  뜻은 **설명서에서 확인**(docs.factoryio.com/manual/parts/emitter): Min/Max Time = 내보내는 간격(둘 다 0 = 자리가 비는 대로) · **Up to = 내보낼 총 개수(0 = 장면 한도 500까지)** · 받침·부품을 여럿 고르면 무작위. 센서 한계는 /manual/parts/sensors(Diffuse 0~1.6 m 등 → `RANGE_MAX`).
  **사용자 장면의 Emitter가 모두 `UpTo="1"`이었다 — "emitter에서 아이템들이 한꺼번에 나오질 않는다"의 원인으로 보인다(하나 내고 끝). PC에서 UpTo 0으로 바꿔 확인할 것.**
  `settings_text`(AI에게) → `DESIGN_FIX_SYSTEM`의 답에 `scene[{id, field, value, why}]` → `clean_setting_changes`(아는 id·필드·범위 안·지금과 다른 값만; Parts·Bases는 파일에 나온 이름만; 한계를 모르는 센서는 지금 값의 두 배까지)
  → `plan["scene"]`·`job["scene_changes"]`, `can_apply`는 설계 ops나 장면 설정이 있으면 → `design_fix_apply`가 래더·설계 뒤에 `write_settings`(그 속성 값만 고침 — 시험 장면에서 바뀐 줄 = 고친 값의 줄뿐, 백업·다시 읽어 태그·설비 확인) → 답의 `scene{changed, backup}`
  → 화면 `sceneSetAfter` = 알림 + `fioRefresh(true, false)`(Factory IO를 다시 열어 연결·실행까지). QA 수정안과 설계 고치기 카드에 "Factory IO 장면 설정 N개"(`sceneSetHTML` — 설비·항목(`SET_KO`)·예전 → 새 값·이유),
  **위치·방향·동작 방식(OperatingMode)은 고치지 않는다** — AI가 '직접 해야 하는 것'(cannot)에 무엇을 어디로 옮기라고 적는다. [되돌리기]는 래더·설계만 되돌린다(장면 설정은 백업 파일로).
  tests/test_factoryio.py(읽기·정리·쓰기 — BOM·줄바꿈 보존). **고친 장면이 Factory IO에서 잘 열리고 값이 먹는지는 PC에서 확인 전.**
  **QA 범위 = 배치도에서 고른 설비, Ctrl+클릭으로 여러 개를 차례로**(사용자: "qa 할때 범위는 배치도를 기준으로 유저가 선택한 설비를 기준으로 하게 하고 ctrl 좌클릭으로 복수의 설비를 선택하여 순차적으로 qa를 진행"):
  `LayoutMap`이 `cb.onPart(i, e)`로 클릭 이벤트를 넘긴다 → `qaPickPart(i, e)`: 그냥 누르면 `QA.queue = [i]`, **Ctrl(⌘)+클릭은 줄에 더하기·빼기**(누른 순서 = 진행 순서, 지금 하던 설비는 그대로). `qaQueueGo(n)` → `QA.target = {part, passes, fixes, …}`.
  지금 설비의 범위 `qaPartScope(r, i)` = 그 설비의 장치를 쓰는 단계들(`zones[].steps[].devs` — 가장 많이 쓰는 줄) → 구역과 같은 모양 {l, z{name, from, to, steps, devs, tags, rules, always, unused}}이라 판별(`qaTrack`)·단계표·[AI에게 고치게]를 같이 쓴다.
  단계가 아니라 '늘 보는 분류'·'늘 켜 둘 설비'로만 움직이는 설비(`qa_state`의 `rules[{text, devs}]`·`always`)는 그 규칙을 보여 주고 판별은 사용자가, 아무 데도 안 쓰이면 "설계가 이 설비를 쓰지 않습니다 → [이 설비를 쓰게 AI에게 고치게]".
  `qaTargetProblem`(설비): 장치·쓰는 단계·규칙 + "이 설비와 이 설비를 쓰는 단계·분류 규칙·이 설비의 장면 설정만". 화면: "지금 QA하는 설비 (2/3): 이름" + 차례 칩 `.qa2-queue [data-qaq]`(누르면 건너뜀, 됐다 ✓ `QA.doneParts`),
  [✔ 됐다 — 다음 설비 [이름]로], 배치도에는 고른 설비마다 차례 번호 고리("▶1"·"2"·"✓3" — `setFocus(parts, 글 배열)`). 구역 칩을 누르면 설비 줄을 비우고 구역 단위(예전 방식).
  **끌어서(네모) 여러 개를 한 번에**(사용자: "드레그로도 복수의 설비, 센서 등을 부분 qa 요소로 넣을 수 있도록"): `LayoutMap`의 `cb.onBox`가 있으면 Ctrl(⌘)·Shift를 누르고 끌거나 `boxMode`(배치도 위 [끌어서 고르기] `#fvMapBox2`)일 때
  화면을 옮기지 않고 네모(`rect.selbox`)를 그리고, 놓으면 가운데가 네모 안인 설비 번호들을 `cb.onBox(list, e)`로 → `qaPickBox`: 입출력이 이어진 것만, **흐름 순서대로**(쓰는 줄·첫 단계 → 규칙으로만 → 안 쓰이는 것, 같으면 왼쪽부터) 차례 끝에 붙인다. 차례 칩 옆 [비우기] `[data-qaqclear]`.
  **끌어서 빼기**(사용자: "드레그로 해당 부분을 선택 해제 할 수도 있게"): Alt+끌기 또는 `boxMode === "sub"`면 빨간 네모(`rect.selbox.sub`) → `cb.onBox(list, e, true)` → `qaPickBox(…, sub)`가 네모 안의 것을 차례에서 뺀다(지금 하던 설비는 남아 있으면 그대로).
  [끌어서 고르기] 단추는 누를 때마다 끌어서 넣기(파랑) → 끌어서 빼기(빨강) → 끔.
  **전체 선택 해제**(사용자: "전체 선택 해제 버튼도 만들어줘"): 배치도 위 `#fvSelClear` [선택 모두 해제 (N)](차례가 있을 때만 보임)와 차례 칩 옆 [모두 해제] → `qaClearSel`.
  **QA 세션은 질문 창과 따로**(사용자: QA 중에 "컨베이어가 멈춰있어서 아이템이 멈춰있잖아"라고 치니 '질문' 카드로 해설이 달린 화면 — "qa세션이랑 일반 질문 세션이랑은 분리해야지. qa는 문제 지적과 개선을 목적으로 하는 건데"):
  QA 중(`#tutorPane.qa-on`)에는 해설 목록·주제 단추·[보내기]·[새 질문]·[문제 고치기]·[설계 고치기]·[분류·설정 정하기]·[자동 시운전]·[기록 보기]를 숨기고 상황판이 패널을 채운다. 입력칸의 Enter와 `#qaSend` [AI에게 고치게] = `qaSend`
  — 적은 글은 **질문이 아니라 문제**로, 고른 범위(`qaTargetProblem`)로 `qaFixAsk`. 고른 것이 없으면 "범위 없음"으로(기록에서 관련된 곳만 고치라고 + 멈춘 줄). 질문은 [끝내기] 뒤 AI 해설에서.
  **고른 범위만 먼저**(같은 말: "유저가 지정한 범위의 설비만 우선적으로 뜨게 만들어, 나머지 다 같이 뜨면 너무 정신 사납다"): 전체 줄·구역 칩은 `details.qa2-all`로 접어 두고 한 줄 요약("전체 줄 3개 보기 — 멈춤 3 · 진행 0 · 대기 0")만.
  **QA 진행 단추 줄 + 단추는 click으로**(사용자: "개선한 다음에 곧바로 적용 후 재시동해 볼 수 있는 버튼이 뭔지 불분명하고 저기 있는 버튼들은 눌러도 작동을 안 함"): 입력칸 위에 늘 같은 자리의 `#qaActs`(QA 중에만):
  **[① AI에게 고치게]** `#qaSend` → **[② 적용하고 다시 돌리기]** `#qaApply`(수정안이 왔을 때만 켜짐 — `qaFixApply`: 넣고 → 처음 상태로 → 다시 돌림; 장면 설정이 있으면 "Factory IO를 다시 열어 돌리기") → **[③ 됐다 — 다음]** `#qaNextBtn` · [↻ 다시 돌려 보기] `#qaRerun`.
  지금 누를 것만 파랗다(`qaPaint`가 켜짐·강조를 정함). 누르면 `QA.busy` 글("공장을 처음 상태로 돌려 다시 돌리는 중…")이 `#qaBusy`에 바로 뜬다 — `qa_restart`는 제어 태그 조사 때문에 몇 초 걸려 아무 반응이 없어 보였다.
  상황판 머리·'지금 할 일'의 단추는 `click`으로 받는다(`qaBoardAct` — 예전엔 전부 `pointerdown`; 사용자 PC에서 안 눌린 원인은 확인하지 못했다 — 미리보기에서는 둘 다 됐다), 계속 다시 그리는 `.qa2-lines`만 `pointerdown`.
  **Factory IO 화면 창 — 배치도만 · 높이 조절**(사용자: "이것도 배치도만 보게 할 수 있도록 만들고, 크기 조절도 가능하게"): [화면] `#fvVidBtn`(`fvVideo` — 끄면 `#fioView.novid`: 영상을 숨기고 찍지도 않으며 배치도가 창을 채움, `gx_fio_vid`) ·
  배치도와 영상 사이 `#fvSplit`을 끌어 배치도 높이(`fvMapHeight`, `gx_fio_maph`, 두 번 누르면 처음대로). 창은 98vw × 96vh까지.
  **[처음부터 다시]가 Factory IO를 못 멈추던 원인**(사용자: "처음부터 다시를 누르면 재시작되게 해야 하는 거 아니냐"): Run 태그가 PLC 장치에 매핑돼 있으면 `fio_control("run", False)`는 그 장치에 0을 쓰는데,
  flowgen·scenegen이 만든 래더는 그 장치를 **늘 켠다**(`LD M999 / ORI M999 / OUT`) → 다음 스캔에 도로 켜져 Factory IO가 멈추지 않았다(자동 시운전의 리셋·화면 창의 [정지]도 같은 문제).
  고침: `fio_control`의 run은 매핑된 장치면 끌 때 `plc.force(dev, False)`로 붙잡고, 켤 때 `unforce` + 쓰기. `qa_restart`는 끄고 1.5초 뒤 켠다. **실제 Factory IO에서 장면이 처음 상태로 돌아가는지는 PC에서 확인 전.**
- **하던 작업 이어 가기**(사용자: "중간에 하던 작업이 저장이 안 되잖아. 굳이 gxw로 만들지 않아도 자동저장이 되도록 하고 하던 작업을 이어갈 수 있게" · "배치도를 매번 인식시켜서 처음부터 계속 해야 하잖아. gxw로 저장을 해도"):
  ① **편집본 자동 저장**(설정 `autosave`, 기본 켬): `Api._autosave_edit` — `apply_il`(QA·설계 고치기·문제 고치기의 적용)·`apply_ladder`(F4 변환)·`fix_undo` 뒤에 `data/edits/*.il.txt`로 바로 저장, 원래 프로그램으로 돌아오면 지운다.
  앱이 업데이트로 다시 켜져도(`reopen_last`) 고친 그대로 열린다. 원본 .gxw는 건드리지 않는다. 화면의 편집 표시는 "편집본 · 자동 저장됨".
  ② **.gxw로 저장한 파일에도 장면이 이어지게**: `export_gxw`가 지금 프로젝트의 매핑 파일(I/O·이름·`scene`)을 저장한 .gxw 몫의 이름으로도 복사한다(`linked`).
  ③ **열 때 물려받기** `_adopt_mapping(loaded)`: 매핑을 저장한 적 없는 파일의 명령(설명문 빼고)이 장면에 이어진 어느 프로젝트의 래더(편집본 → 프로젝트 파일)와 **모두 같으면** 그 매핑을 복사 — 이 고침 전에 저장해 둔 .gxw도 같은 래더면 이어진다. 다르면 손대지 않는다.
  ④ **손으로 잇기**: Factory IO 화면 창의 배치도에 장면이 없으면 [장면 파일 잇기…] `[data-fvscene]` → `Api.project_set_scene(path, remap)`(매핑의 `scene`에 저장; remap이면 I/O도 그 장면 태그대로). 설계는 장면별로 저장돼 있으니 이으면 QA·설계 고치기가 살아난다.
  ⑤ **QA 차례 기억**: 고른 설비 차례·됐다 표시·지금 구역을 프로젝트마다 localStorage(`gx_qa_<제목>` — `qaSave`·`qaRestore`)에 두고 [QA 세션]을 다시 켜면 그 자리에서.
  ⑥ **공정 설계 창에서 이어서 열기**: `scene_info`의 `project`(`Api._scene_project` — 매핑의 scene이 이 장면인 가장 최근 프로젝트) → 창 위쪽에 "이 장면으로 만들어 둔 프로젝트가 있습니다" + [이어서 열고 QA 계속]·[이어서 열기] `[data-scresume]`.
  공정 설계는 원래 장면별로 `data/specs/`에 저장된다(장면을 다시 고르면 그대로 나온다). tests/test_designfix.py(자동 저장 · 같은 래더 물려받기 · 손으로 잇기).
- `fioparts.py` — **Factory IO 설비 사전**(사용자: "도무지 AI를 붙여도 문제점 해결을 못하는데 개선 방안 없나?" — AI는 태그 이름('Base CNC | Start')만 보고 설비의 동작을 짐작하고 있었다):
  `PARTS`[(prefab 정규식, 제목, 글)] = **Factory IO 설명서(docs.factoryio.com/manual/parts — stations·heavy-load·light-load·sensors·operators·items, `curl`로 읽음)의 태그 표·수치** + "Consequences:"(그 사실에서 끌어낸 것 — 실제 Factory IO로 확인 전).
  가공기(로봇이 entry bay의 원료를 스스로 싣는다 · Busy는 처리 중일 때만 · 원료 아닌 것은 Error · lid 6초/base 3초) · 2축 집게(Moving은 움직이는 동안만 = 짧은 펄스) · 3축 집게(디지털은 rising edge마다 0.125 m 한 걸음) ·
  위치 결정기 · 팝업 휠 분류기((+)가 구동, Left/Right는 방향) · 푸셔(Back Limit는 평소 ON) · 멈춤 날·롤러 멈춤(평소 내려가 있음, 출력 = 올리기) · 턴테이블 · 엘리베이터 · 스태커 크레인(목표 1~54, 0 = 멈춤, 55 = 대기) ·
  저울(부품 무게) · 비전 센서(숫자 0~9의 뜻, All ID는 종류가 아님) · RFID · 컨베이어 속도. **설명서에 없는 설비는 적지 않는다(추측 금지).** 반사형 센서는 설명서의 태그 설명('beam interrupted')과 PC에서 본 것(평소 ON)이 달라 둘 다 적었다.
  `notes(layout, only)` = 그 장면에 있는 설비의 항목만 + 설비마다 "이 장면: [구역] 장치 = 태그 이름"(태그가 둘 이상인 것) → `flowauto.fill_design`의 head와 `fix_design`의 user 글에 붙는다(사용자 장면에서 약 1만 1천 자).
  `DESIGN_FIX_SYSTEM`: 이 글을 먼저 읽고 근거로 삼을 것 · 기다리는 센서가 기록에서 한 번도 안 바뀌었으면 부품이 못 닿는 것 · **"[앞서 적용했지만 풀리지 않은 수정]"**은 되풀이하지 말고 다른 원인을, 두 번 실패하면 그 until을 시간으로 바꿔 줄이 서지 않게.
  화면: 적용한 수정의 원인·요약을 `QA.target.tries`에 모아 `qaTriesText`가 다음 질문에 붙인다(통과하면 안 붙임). **[자동 적용]이 켜져 있으면 `qaAutoRetry`**(qaTick): 적용 뒤 고른 범위가 또 멈추면 스스로 다시 묻는다(수정 `QA_AUTO_MAX` 3번까지, `autoAt`으로 한 번씩만).
  tests/test_fioparts.py. **실제 AI가 이 글로 더 잘 고치는지는 PC에서 확인 전.**
- `probe.py` — **QA 실험**(사용자: "실험 기능도 만들어줘" — 기록만 보고 추리하지 않고 공장을 직접 건드려 본 결과를 AI에게): `candidates(norm, layout, line, k, part)` = 실험할 장치(매핑된 비트 출력, 많아야 8) —
  고른 설비의 출력 / 멈춘 단계의 outs + 기다리는 센서가 달린 설비와 그 곁 1.6 m 설비의 출력. **Emitter·Remover·FACTORY I/O 제어 태그는 뺀다.**
  `Probe`(스레드): 장치마다 **뒤집어 본다**(꺼져 있으면 `plc.force(dev, True)`, 래더가 켜 두고 있으면 False) 2.5초 → 풀고 1.2초, 그동안 매핑된 센서(inputs·input_registers)를 50 ms마다 읽어 바뀐 것 {dev, a→b, t, phase hold|release}.
  끝나면(멈춰도·오류여도) 강제를 모두 푼다. `text(results)` = "[실험 결과 …]" 글(공장이 도는 중이라 상관없는 변화가 섞일 수 있다고 적음).
  API `qa_probe_start({line, k, part})`(연결돼 RUN 중일 때만) · `qa_probe_poll` · `qa_probe_stop`. 화면: QA 단추 줄의 **[🧪 실험하고 고치게]** `#qaProbe` → `qaProbeFix`(`qaProbeRun` — 진행은 `#qaBusy`) → 결과 글을 문제 글 뒤에 붙여 `qaFixAsk(problem, shown, probe)`;
  수정안 카드에 접힌 "🧪 실험 결과"(`details.qa2-probe`). 범위 = 고른 설비 / 고른 구역에서 줄이 서 있는 단계 / 고른 것이 없으면 멈춘 첫 줄. **자동 재시도(`qaAutoRetry`)는 실험부터 한다**(실험을 못 하면 그냥 묻는다).
  `DESIGN_FIX_SYSTEM`: 실험 결과가 가장 강한 근거 — 부품을 그 센서로 보내는 액추에이터를 outs에, 실제로 부품을 보는 센서를 until에. 문제 글 한도는 9000자로 늘렸다(실험 글이 잘리지 않게).
  tests/test_probe.py(가짜 PLC). **실제 Factory IO에서 강제가 설비를 움직이고 센서 변화가 잡히는지는 PC에서 확인 전**(미리보기에서는 연결이 없어 API를 흉내 내 단추 흐름만 봄).
- `partinfo.py` + `web/partwin.js` — **설비 창**(사용자: "설비 하나를 누르면 직접 정할 수 있는 옵션들을 앱에서 전부 보여주고 연결된 센서나 설비들도 연계해서 볼 수 있도록"):
  Factory IO 화면 창의 배치도에서 설비를 누르면(`fvPart` → `partOpen(i)`; 머리의 [누르면 열기] `gx_part_auto`, 아래 띠의 [⚙ 옵션·연결 보기]) 떠 있는 창 `#partWin`(끌어 옮김·크기 조절)에 다섯 묶음(`details.pw-sec`, 열림 `gx_part_open`):
  ① **입출력** — 장치·이름·**원래 태그 뜻**(`role`)·지금 값(`[data-pwval]` — 1초마다 값만 갈아 끼움) · [잠깐 켜기](`scene_pulse`) [ON 고정][OFF 고정][풀기](`plc_force` — 입력도: 센서가 켜진 것처럼) · 레지스터는 [이 값 고정] · 장치를 누르면 래더의 그 자리.
  ② **Factory IO 장면 설정** — 동작 방식(`mode`, 읽기만 — Factory IO에서만 바꾼다) + `read_settings`의 그 설비 것(Emitter: 간격·총 개수·부품·받침·무작위 / 센서: 감지 거리)을 칸으로 →
  [장면 파일에 저장하고 Factory IO 다시 열기] = `Api.part_settings_apply(changes)`(`clean_setting_changes` → `write_settings`, 백업) → `sceneSetAfter`(새로 고침).
  ③ **설계에서 하는 일** — 시작/끝 지점·버튼인지 · 출력마다 [운전 중 늘 켜 두기] · 이 설비를 쓰는 단계(줄·k/n·켜는 것·**다음 단계로 넘어가는 때**: 켜지면/꺼지면/값 비교/시간 + 센서(이 설비·이어진 설비의 입력) 고르기) · 걸린 '늘 보는 분류'의 조건
  → [설계에 적용하고 래더 다시 만들기] = `Api.part_design_apply(i, edits)`(`partinfo.design_ops` → `flowauto.apply_ops` → `scenegen.from_spec` 검사 → `apply_il` + 설계 저장, 되돌리기 더미에 예전 프로그램·설계 — **AI 없이**; 늘 켜 두기는 그 설비의 장치만).
  ④ **이어진 센서·설비**(`linked`): 같은 단계에서 같이 켜지는 것 · 그 단계가 기다리는 센서 · 이 설비의 신호를 기다리는 동안 켜는 것 · 같은 분류 규칙 · 곁에 있는 것(1.6 m + 컨베이어 길이의 반, 가공기·턴테이블은 `flowauto.PASS` 반지름) —
  이유·거리·태그의 지금 값, 누르면 그 설비의 창으로, 배치도에는 파란 점선(`.part.lk`). ⑤ 설명서(`fioparts.lookup` — 영문).
  `Api._part_ctx`가 배치·정리된 설계·장면 설정을 기억한다(장면 파일 시각·매핑·설계가 바뀌면 다시). 고치던 값이 있으면 뼈대를 다시 그리지 않고, 다른 설비로 갈 때 묻는다.
  같이: `factoryio.read_layout`의 설비에 `key`(Proxy Key)·`mode`(`<OperatingMode Description>`에서 `$C_`·`_NAME` 뗀 것 — 사용자 장면: 푸셔 Monostable · 저울 Default20 · 비전 DetectsAllNumerical · 크레인 Numerical), 태그에 `role`(`<GroupIO Description>` =
  **사용자가 태그 이름을 바꿔도 남는 원래 뜻**: 분류기 Left/Right/Forward · 가공기 start/isBusy/hasError · 턴테이블 limitSwitch0/90 · 크레인 targetPosition/forksToLeft …) → `fioparts.notes`가 AI에게도 "(원래 태그: …)"·"동작 방식 …"을 준다.
  tests/test_partinfo.py. **실제 Factory IO에서 입력 강제·장면 설정 저장이 먹는지는 PC에서 확인 전**(미리보기: 창이 뜨고 설계 적용·강제·이어진 설비 누르기까지 봄).
- `trial.py` — **자동 시운전**(사용자: "돌려 보고 시작→끝 확인해서 고치기 되풀이도 만들어줘"): `Trial`(스레드) 한 번의 흐름 = ① 처음 상태로(FACTORY I/O (Run) 태그가 이어져 있으면 껐다 켜서 장면 리셋 + PLC 0, 없으면 이어서 돌리고 그렇게 적음)
  ② PLC RUN + 시작 버튼을 0.5초 대신 누름(PLC의 그 입력을 잠깐 강제) ③ `fixer.Recorder`의 기록에서 **시작 지점 센서가 켜진 뒤 끝 지점 센서가 켜지면 성공**, 제한 시간이 지나면 실패
  ④ 실패면 `fixer.propose(…, record_since=t0, images=화면 캡처)`(문제 글 = 목표·본 것·리셋 여부·공정 설계 글) → 수정안을 `Api.fix_apply`로 **확인 없이 바로 적용** → 다음 번. 마지막 번에는 AI를 안 부른다.
  끝: success · gave_up(횟수 다 씀) · need_user(AI가 적용할 수정을 못 냄) · stopped · error. `applied` = 이 시운전이 적용한 수 → `trial_revert`가 그만큼 `fix_undo`.
  API `trial_info`(고를 센서 = 매핑의 inputs, 장면에 저장한 공정 설계의 시작·끝·시작 버튼과 그 글, 리셋 가능 여부) · `trial_start`(연결이 없으면 `_fio_server`의 포트로 `fio_connect`) · `trial_poll` · `trial_stop` · `trial_revert`.
  화면: 해설 패널 아래 [자동 시운전…](`trialOpen` — 설정 카드 → `trialWatch`가 0.5초마다 그림, 시작하면 Factory IO 화면 창을 띄움). tests/test_trial.py는 가짜 AI + PLC 입력을 써 주는 공장 흉내(실패 → 고침 → 성공 → 되돌리기).
  **실제 Factory IO로는 아직 못 돌려 봤다.**
- `fiorefresh.py` — **Factory IO 새로 고침**(사용자: "설정 바꾸거나 새로운 파일 열 때마다 factory io 가서 다시 파일 열고, modbus 연결하고 재생 누르고 앱 연동 확인하는 과정이 너무 번거롭다 — 새로고침 버튼 하나로"):
  **Factory IO 설명서에서 확인한 방법**(이 세션의 환경 `gxw-projector`에 docs.factoryio.com·community.factoryio.com을 허용해 읽음 — docs.factoryio.com/manual/console, community /t/26·/t/25):
  장면 열기 = `Factory IO.exe "load:<장면 경로>"`(실행 모드로 바로는 뒤에 `run`; **경로만 넘기면 안 열린다 — 사용자 PC에서 확인**) · 콘솔 명령 `scene.load_from_path(r"…")`·`scene.start_in_run_mode`·
  `drivers.modbustcp_server.auto_connect`("automatically start the server")·`.port`·`camera.position_index`·`app.force_quit()`·`app.web_server` · 콘솔 명령은 시작할 때 읽는 설정 파일에 적을 수 있다
  (config.cfg(%LOCALAPPDATA%\Real Games\Factory IO — 끝낼 때 Factory IO가 씀) → 설치 폴더·ProgramData의 auto.cfg → 문서\Factory IO\auto.cfg 순). **드라이버 설정(자동 연결·포트)은 장면이 아니라 이 설정 파일들에**, 어느 드라이버를 쓰는지는 장면 파일에 있다.
  `Refresh`(스레드) 차례 `STEPS` = scene(`set_modbus_server_driver` = 장면의 CurrentDriver를 32로 · `set_auto_connect` = 문서의 auto.cfg에 자동 연결 한 줄, 다른 줄은 그대로·처음 고칠 때 `.bak-gxw`)
  → close(taskkill /F — 저장 안 함) → open(`Ops.launch` = 실행 파일(닫기 전에 알아낸 것 → 설정 `fio_exe` → `find_exe`의 흔한 자리) + `load:<장면>` + `run`)
  → driver(`find_server`가 응답할 때까지 최대 5분 — 15초가 지나도 없으면 `need`에 CONNECT를 눌러 달라고, 누르면 이어진다) → link(`fio_connect` — **열린 프로젝트의 매핑 scene이 다른 장면이면 연결하지 않고 `fio_disconnect`**)
  → run(**주소는 이 장면 파일에서** `_ctl_use(path)` → `fio_control("run", True)` → 쓴 값·읽은 값을 적음: "Run(Coil n) = 1, Running(Input m) = 0") → check.
  사용자 PC에서 본 것: ① 경로만 넘겨 켜면 장면이 안 열린다 ② 앱이 고른 파일(Twin-Cell-ASRS)과 Factory IO에 열린 장면(Base-Lid-Main)이 달라 실행 중인데도 "실행 중이 아닙니다"로 나왔다(다른 파일의 Running 주소를 읽음) — 그래서 그 경우를 글로 짚는다.
  API `fio_refresh_start({path, reopen})`·`fio_refresh_poll`·`fio_refresh_stop`. 화면: `[data-fiorefresh]` 단추 → 진행 카드 `#fioRefresh`(실패면 [연결만 다시]·[처음부터 다시]). 제어 태그 이어 주기·구역 카메라 만들기 뒤에는 바로 새로 고침할지 묻는다.
  **load:·run·자동 연결이 사용자 PC에서 실제로 되는지는 확인 전**(tests/test_fiorefresh.py는 가짜 `Ops`).
- `gxw_ladder/fioview.py` — **Factory IO 화면 보기 + AI의 눈**(사용자: "factory io화면도 앱으로 보면서 … 자동으로 공장 구축·수정·개선" — 3단계 계획의 1단계.
  2단계 = 장면 파일(.factoryio)의 설비 형식 배우기(사용자가 장면 파일 쌍을 보내기로 함), 3단계 = AI가 장면을 만들고 고치기. Factory IO는 열린 장면을 밖에서 못 고친다 → 파일을 고쳐 다시 여는 방식뿐):
  Windows ctypes로 Factory IO 창을 찍는다 — `find_window`(프로세스의 가장 큰 보이는 창, 없으면 제목) → `PrintWindow(PW_RENDERFULLCONTENT)`, 온통 검으면 화면에서 BitBlt → HALFTONE으로 줄여 JPEG(Pillow, 없으면 PNG).
  **사용자 PC에서 확인: 화면이 잘 나온다**(2026-11-19 — 처음 판은 ctypes 함수를 사전의 열쇠로 써서 TypeError, 고친 뒤 됨). 리눅스에서는 tests/test_fioview.py의 가짜 user32·gdi32로 코드 경로만 돌린다. 
  **연속 영상**(사용자: "화면 표현이 렉이 좀 걸리는데 부드럽게"): `fiostream.py` — 127.0.0.1의 임의 포트에 MJPEG(multipart/x-mixed-replace) 서버(주소에 켤 때마다 새 토큰, 초당 `FPS` 15장, 붙은 화면이 있을 때만 찍음).
  `fioview.grab_fast`(창을 2초 기억 `window()`, 줄이지 않고 읽어 Pillow로 줄여 JPEG). API `fio_stream(max_w)` → {ok, url}(Windows + Pillow가 아니면 ok False → 화면은 예전처럼 `fio_view` 한 장씩) · `fio_view_info`(창이 있는지·크기 — 영상 중에는 2초마다 이것만).
  화면: `fioStreamSrc(img, w)`(폭 160 단위)·`fioStreamStop(img)` — `#fvImg`·`#scImg` 둘 다. 창을 닫거나 앱이 안 보이면 끊는다. **실제 Windows에서 얼마나 부드러운지는 확인 전**(리눅스에서는 가짜 API·진짜 HTTP로만 시험).
  **창에서 Factory IO 조작**(사용자: "그 화면으로 컨트롤은 안 되나" → 둘 다 진행): ① 단추 `#fvBar` — 실행/정지·일시정지·리셋·카메라 번호 = Factory IO의 제어 태그
  (`factoryio.CONTROL_TAGS`: FACTORY I/O (Run)·(Pause)·(Reset) 코일, (Camera Position) Holding Register, 상태는 (Running)·(Paused) — **장면의 드라이버에서 주소에 이어져 있어야** 켜진다, 아니면 `#fvWhy`에 이유. Time Scale은 센서 쪽이라 못 쓴다).
  API `fio_controls`(survey로 주소 찾기 — 느려서 창 열 때·[↻]만) · `fio_ctl_state`(1.5초마다) · `fio_control(action, value)`: 그 주소가 PLC 장치에 매핑돼 있으면 장치에 쓰고, 아니면 직접 쓰고 `FactoryIOLink.extra`에도 둔다
  (**링크는 매핑된 코일의 처음~끝을 한 번에 써서, 사이에 낀 주소는 extra가 없으면 스캔마다 꺼진다**). 리셋은 0.4초 뒤 뗀다.
  ② **마우스 조작(실험)** `#fvMouse`: 그림 위의 클릭·끌기·휠 → 창 좌표(`cw`·`ch`)로 바꿔 `fio_input` → `fioview.send_input`(PostMessage WM_MOUSEMOVE/L·R·M BUTTON/WHEEL — 커서를 안 옮김).
  **Factory IO(Unity)가 이 메시지를 받아 주는지는 아직 모른다 — PC에서 확인되면 여기 적을 것**(안 먹히면 이 기능은 뺀다). API `fio_view(max_w)`(data URL) · `_fio_shot()`(AI용 한 장, 설정 `ai_vision` 기본 켬).
  화면: 도구 모음 `#fioBtn` → 떠 있는 작은 창 `#fioView`(머리 끌어 옮김, 모서리로 크기, 간격 고르기, localStorage `gx_fio_view`, 보기 메뉴).
  AI에게: `llm`의 `images=[(바이트, MIME)]` → `wire_images`가 공급자별 모양으로(Claude API image 블록 · OpenAI 호환 image_url · Ollama images · 구독 CLI는 뗌).
  **그 모델이 그림을 못 받아 오류가 나면 그림 없이 한 번 더 보내고 `vision_error`에 이유** → 답 아래 `.vision-note`. 붙이는 곳: `fixer.propose`·`tutor_start`(modbus·opc·quiz·device 주제는 뺌), 글 끝에 `prompts.SHOT_NOTE`(태그·주소는 그림에서 짐작 말 것).
- `gxw_ladder/factoryio.py` — **이 PC의 Factory IO 조사**(실제 PC에서 확인한 것): Modbus 서버 포트는 502가 아닐 수 있다(이 PC는 504) → `find_process`(tasklist + netstat로 프로세스가 듣는 포트).
  태그 이름·주소는 Modbus가 아니라 **장면 파일**(문서\Factory IO\My Scenes\*.factoryio, XML)에 있다 → `read_scene`: `<Drivers CurrentDriver="32">`(32 = Modbus TCP Server — 확인된 번호만 `DRIVERS`에),
  `<ModbusTCPServer>`의 BitInputN/BitOutputN/NumericInputN/NumericOutputN(PointIOKey) ↔ `<Object>` 안 태그의 Key·Name, Run/Running 같은 것은 Drivers의 *Key 속성(`SPECIAL`).
  어느 장면이 열려 있는지는 Factory IO가 알려 주지 않는다 → `rank_scenes` = 추정(`scene_guess`) → 선택지로. 센서 쪽(입력)만 본다: 태그 없는 주소에 값이 있으면 탈락,
  정지 버튼 B접점·반사형 센서(엘리베이터 입구·출구 포함)는 평소 켜져 있다는 것으로 점수, 그다음 최근 저장 순. **코일은 보지 않는다**(앞서 붙었던 제어기가 쓴 값이 남아 있어 맞는 장면을 탈락시켰었다).
  새 래더의 장치 이름 `suggest_device`: 센서 n → X(16진 n), 액추에이터 n → Y(20+n), 아날로그 센서 n → D n, 아날로그 출력 n → D(100+n) (사용자의 IO 목록 CSV와 같은 규칙). `survey`가 한 번에.
  Run 코일을 끄면 시뮬레이션이 멈추고 장면이 처음 상태로 돌아간다(확인). tests/conftest.py가 시험에서는 진짜 Factory IO·장면 폴더를 못 보게 막는다.
- `newproject.py` — **AI가 만든 래더를 새 프로젝트로**: `data/projects/<이름>.txt` + 매핑 파일(`map_file_name` — `Api._map_file`과 같은 규칙). 앱 안은 `Api.new_project(name, il, scene_path, names, server)`,
  앱 밖은 `via_mcp`(켜져 있는 앱의 창구 → 화면이 바로 바뀜) 또는 `write_project`(파일 + 설정의 최근 파일).
- `tools/fio_trial.py` — **래더를 Factory IO에 붙여 실제로 돌려 보기**(사용자: "AI가 pymodbus를 활용해서 공장을 컨트롤 시뮬"): `uv run --with pymodbus python tools/fio_trial.py <il> --seconds N --watch D120,…`
  (앱의 PLC 엔진 + pymodbus 클라이언트, 센서가 바뀔 때마다 이름으로 한 줄, 끝나면 센서별 횟수) → `--register 이름`으로 앱에 올린다. pymodbus는 앱 의존성이 아니다(도구만).
  `data/gen/tank7_ladder.py`·`tank8_ladder.py`가 이 방법으로 만든 예(탱크 공장: 식 → LD/AND/OR/ANB/ORB 생성기, 구역별 스텝 D120~D126을 스캔 처음에 D140~로 복사해 한 스캔에 한 번만 넘어가게).
  **맨 부품은 롤러 컨베이어·엘리베이터에 못 올린다**(롤러 사이로 빠짐 — 7단계에서 확인) → 8단계는 팔레트에 실은 뒤에만 엘리베이터를 탄다.
- **API로 올린 직후 앱을 다시 켜면 그 판으로 덮어쓴다**(2026-11-23: git이 없는 PC에서 GitHub API로 올린 뒤 앱을 다시 켜자, data/update.json의 sha가 예전 것이라 앱이 새 커밋을 받아 그 뒤에 고친 flowgen.py를 지웠다) —
  올린 다음 더 고칠 것이면 앱을 다시 켜기 전에 update.json의 sha를 새 커밋으로 맞추거나, 고친 뒤 다시 올릴 것. 설계의 **`feed_cont`**(래더가 M998을 스캔마다 SET — 연속 투입이 앱 재시작·QA에 꺼지지 않게)도 이때 지워져 다시 넣었다.
- **업데이트가 고친 파일을 덮어쓴다**: 이 폴더가 git 클론이 아니면 앱의 [지금 업데이트]가 추적 파일을 통째로 GitHub 판으로 바꾼다(2026-11-18에 올리지 않은 수정이 사라져 다시 적용했다). 고친 뒤에는 바로 올릴 것.
- `webview2.py` — WebView2 확인·자동 설치(main 첫 줄).
- `mcp_server.py` — **AI 조작 창구**(사용자: "너나 다른 AI가 직접 로컬 상황에 맞춰 세팅"): 127.0.0.1에만 열리는 MCP 서버(POST /mcp, JSON-RPC, 답은 JSON — 의존성 없음).
  토큰(`data/mcp.json`, Bearer) 필수, Origin 머리말이 있으면 거절. 설정 `mcp_level` off < read < setup < control(기본 off) — 수준이 모자란 도구는 거절하며 무엇을 올려야 하는지 알려 준다.
  도구(`TOOLS`: gxw_status·probe·**factoryio**(장면 태그·지금 값)·program·read_devices·get/set_mapping·**new_project**(명령 목록 → 새 프로젝트, 장면대로 매핑)·connect·run·write_device·apply_program …)는 `Control`이 `Api` 호출로 옮긴다. 새 도구 = TOOLS 한 줄 + Control 메서드.
  세팅·조작 도구가 성공하면 `Api._ui_rev`가 올라가고 화면이 `plc_state`의 rev를 보고 다시 읽는다(`aiChanged`). 부른 기록 `log`는 설정 창에 보인다.
  stdio만 되는 도구는 `tools/mcp_stdio.py`가 이어 준다. tests/test_mcp.py는 실제 HTTP로 부른다.
- `web/common.js`·`common.css` — 공통 UI 부품(팝업 닫기, ✕, 단축키 층, 우클릭 끌기 스크롤, 질문 창, 붐빔 안내). 앱 화면은 `web/app.js`·`app.css`.
- `data/` — 설정·사용자 데이터. 커밋하지 않는다.

## 규칙
- `run.bat`은 ASCII + CRLF. 고친 뒤 Python으로 `\n`과 `\r\n` 개수가 같은지 확인한다(`sed -i` 금지).
- 실행은 창 없이: `run.bat`은 설치가 다 돼 있으면 `start.vbs`(wscript, 창 숨김)로 `run.bat --hidden`(uv sync → `data\run.log`, 실패면 mshta 알림 → pythonw app.py)을 넘기고 닫는다.
  처음 설치·뭔가 빠졌을 때만 보이는 창(`:setup`, `--console`로도). 더블클릭으로 켠 창은 `exit 0`으로 닫는다(Windows Terminal에서 남지 않게 — 콘솔에서 친 경우는 `exit /b`).
  첫 설치 때 앱 폴더에 `GXW Projector.lnk`(wscript start.vbs, .gitignore). 업데이트 후 다시 시작도 start.vbs로(`updater.restart_command`). `start.vbs`도 ASCII + CRLF.
  **uv 가상환경의 `pythonw.exe`(중계 파일)가 콘솔을 여는 일이 있었다**(사용자 스크린샷: 창 제목 `.venv\Scripts\pythonw.exe`) → 앱은 늘 숨긴 콘솔에서 켠다
  (첫 설치 직후에도 start.vbs로, 숨김 cmd 안에서 `start /b`), 그리고 `app._detach_console()`이 켜자마자 `FreeConsole`(출력·오류는 `data/app.log`).
- 커밋·푸시는 사용자가 "올려"라고 할 때만. 커밋 메시지는 한국어.
- 저장소: 비공개 `inpusanstation-code/gxw-projector`(기본 main — 앱 업데이트도 main에서 받는다) / 작성자는 저장소 안에서 로컬로 설정.

## 이 앱의 기능
GX Works2 .gxw → 래더 → 소프트 PLC → Factory IO(Modbus TCP 클라이언트 / OPC UA 서버). 사용자용 설명은 README.md.

### gxw_ladder 패키지 (화면과 독립, `python -m gxw_ladder`)
- `gxw.py` — 바깥 OLE → `projectdatalist.xml`(iID→파일 이름) → `_hdb`(안쪽 OLE, 스트림 이름 = iID). `*.Program.pou`가 프로그램, `*.pji`에 CPU 이름.
- `decoder.py` — 중간 코드: 레코드마다 `[길이] 내용 [길이]`. 첫 바이트가 장치 코드(MC 프로토콜 값: 9C=X, 9D=Y, 90=M, A8=D, E8=K 상수…)면 피연산자, 아니면 명령.
  **CPU 계열마다 코드가 다르다.** 확인된 것만 `OPCODES`에: Q03UDV(mqttrobotplc.gxw) 00 25-02(PLS) 40-03-00-11 4c-02-00 34-02,
  Q02/Q02H(factoryIO5.gxw — 사용자가 보낸 **같은 파일의 GX Works2 화면**과 맞춤) 20 21-04 0d 23 24 1a 1c 40-03-00-10 4a-02-00-02(INCP) 4a-02-02-02(DECP) 34,
  그리고 두 번째 화면(종료 및 리셋 회로)으로 49-04-01(+) 24-04(RST 타이머 — 쓰기 형태 `RST.T/1`) 52-03-04(BKRST) 4c-04-07(FMOV). 세 번째 화면(0스텝 자기유지)으로 06(OR). 이 파일에 모르는 코드는 이제 없다.
  다른 파일의 인쇄물로 01(LDI — 쓰기 형태는 계열 모름 `*`).
  **Q02/Q02H는 `opcodes_q02.py`(약 90종)** — 사용자가 학습용 CSV를 GX Works2에서 읽어 저장한 `examples/train_Q2.gxw`(+ 같은 CSV, 인쇄물)와 한 줄씩 맞춰 만든 표.
  **Q03UDV는 `opcodes_q03udv.py`** — 같은 방법(`examples/train_Q03UDV.gxw`). 명령 종류 바이트는 Q02와 같고 스텝 수 바이트만 다르다(LDP 02 ↔ 02-02, + 49-04-01 ↔ 49-03-01).
  **3차(흐름 제어) `opcodes_q03udv_3.py`** — `examples/train_Q03UDV_3.gxw`: CJ 4d-02-00 · CALL 54-02-01 · MC 2c-02 · MCR 30 · FOR 6a-02-00 · NEXT 6a-01-01 · WDT 61-01-00 · FEND 33 · RET 6a-01-02.
  피연산자 D0 = 포인터 P, D2 = 네스팅 N. **라벨 P1 = 레코드 [3c] + 포인터** → 피연산자 없는 명령 "P1"(1스텝)로 읽고 그렇게 쓴다. 인터럽트 포인터 I는 아직 못 봄.
  **2차 `opcodes_q03udv_2.py`** — `examples/train_Q03UDV_2.gxw`(비교 접점 전 종류·OUTH·FIFW/FIFR·펄스형·32비트 논리 … 약 100종)와 **피연산자 형식**:
  수식 레코드가 장치 앞에 붙는다 — `f0 n` 인덱스(D0Z1) · `f1 n` 자리 지정(K4M0) · `f2 n` 비트 지정(D205.A) → `Operand.pre`. 상수 `ea` H · `eb` H 32비트 · `ec` E(float32) · `ee` 문자열.
  **K 상수는 2의 보수(16/32비트)를 부호 없는 수로 보고 앞쪽 0 바이트를 뗀 것**: K128 = e8-80, K-1 = e8-ff-ff (예전엔 e8-80을 -128로 잘못 읽었다). 장치 번호도 같은 식(D300 = a8-2c-01).
  **스텝 수 바이트는 피연산자 모양에 따라 달라진다**(`signature`·`sig_steps`·`adjust_code`): 인덱스 +1, 자리 지정 +1(K4·32비트 명령의 K8은 +0), 32비트 상수 +1(회전 횟수는 16비트 — `const32`),
  실수 상수 +1, OUT F +1, 비트 지정 +0, 한 바이트 코드는 스텝 바이트가 붙는다(LD X0Z0 = 00-02). 표의 `SIGS` = 그 코드를 본 모양. make_opcodes가 파일 전체로 이 규칙을 검사한다.
  **Q02/Q02H도 2차·3차 완료**(`opcodes_q02_2.py`·`opcodes_q02_3.py`, `examples/train_Q2_2.gxw`·`train_Q2_3.gxw`). **스텝 수 규칙은 계열마다 다르다**(`_EXTRA`):
  Q03UDV는 인덱스·32비트 상수·실수 상수·자리 지정·OUT F가 +1, Q02/Q02H는 자리 지정·OUT F·Z 레지스터 피연산자(MOV K1 Z0)만 +1이고 인덱스·32비트 상수·실수 상수는 +0.
  사용자가 CSV 머리말만 Q02이고 프로젝트는 Q03UDV인 파일을 두 번 보냈었다 — **파일 안의 CPU(.pji)를 먼저 확인**할 것(GX Works2는 CSV 머리말이 아니라 프로젝트의 CPU로 저장한다). **다른 계열 표에만 있는 여러 바이트 코드는 쓰지 않는다**(스텝 수 바이트가 계열마다 다름) — 본 파일에 있으면 RawBook으로.
  표는 `python tools/make_opcodes.py <학습용.gxw> <CSV> gxw_ladder/opcodes_<계열>.py`로 만든다(손으로 고치지 않는다).
  계열 표 `FAMILY_OPCODES[계열]`을 전체 표 `OPCODES`보다 먼저 본다. **25-02는 PLS다**(OUT은 20) — 예전에 mqttrobotplc.gxw의 `PLS M10`을 `OUT M10`으로 잘못 읽고 있었다.
  피연산자 E9 = 32비트 명령의 상수(LDD=·DMOV, 글자로는 K). **코드의 둘째 바이트 = 스텝 수**(`code_steps`, 한 바이트 코드는 1) → `ladder.step_size`가 이것으로 센다.
  **처음 보는 CPU는 공통 표로 읽는다**(`common_key` = 둘째 바이트를 뺀 코드, `common_table`): 두 표가 이 키로는 89개 모두 같다는 것이 근거. 그렇게 읽은 명령은 `Instruction.common`,
  화면에는 CPU 옆 "공통 표로 읽음"(project `common_codes`). .gxw 쓰기는 여전히 그 CPU의 표가 필요하다(스텝 수 바이트).
  다른 CPU 계열은 같은 방법(도구 → 학습용 CSV 만들기 → GX Works2에서 읽어 저장 → 그 .gxw와 CSV)으로 표를 만든다. 모르는 계열의 추정에는 다른 계열 표를 '아마'로 보여 준다(`suggest.py`).
  추측으로 코드를 더하지 않는다 — 사용자가 가르친 것(`data/opcodes.json`), CSV 맞추기(`learn_from_listing`), [모르는 명령 코드 검토](`suggest.py`의 근거 있는 추정을 사용자가 체크)로만.
  쓰기용 `FAMILY_FORMS[계열][명령/피연산자 수]`(계열 = CPU 문자열). `80` 레코드 = 회로 설명문 `[80][스텝 수][CP949 글]` → `NOTE "글"`(kind note, 실행 안 함, 쓰기는 원래 바이트 그대로).
  **둘째 바이트는 스텝 수 = 2 + ⌈글 바이트 수 / 2⌉**(factoryIO5의 여섯 설명문) — 예전엔 '종류'로 알고 새 설명문에 06을 넣었다. 새 설명문은 `note_record`로.
  글자로 다시 읽은 명령(편집본·편집기·래더 변환)은 `Api._with_raw`가 원래 파일의 같은 명령으로 바꿔 바이트를 되살린다.
  장치 코드 C2·C5·C8 = T·C·ST 자체(접점·코일·RST 모두) — TN으로 읽으면 타이머 접점이 바로 켜지는 버그였다.
- `ladder.py` — 명령 목록 → 회로(렁) 나누기 → 직렬/병렬 트리(ANB/ORB/MPS) → 격자 좌표(`layout_rung`) · 글자 래더.
  `step_size`/`step_numbers` = GX Works2 스텝 번호(화면의 회로 번호·명령 목록·스텝 수는 모두 이것 — 명령 순번이 아니다). 규칙은 사용자가 보낸 factoryIO5 **인쇄물**(회로 번호 0 4 12 27 … 175, 교차 참조)과 맞춘 것:
  접점·코일·SET·RST 1, 비교 접점 3, OUT/RST 타이머 4, 그 밖 1+피연산자 수, 설명문 2+⌈(CP949 바이트+1)/2⌉이고 **회로 번호는 딸린 설명문의 스텝**. 인쇄물에 없던 명령은 짐작값.
- `plc.py` — 스캔 실행기. `parse_operand`(K4M0·D0.F·D0Z1·K/H/E/"문자열"·포인터), rw/rdw/rf/rd64/rs 읽기·쓰기,
  흐름(CJ/CALL/FOR/MC, 레이블 표), 명령 표 `HANDLERS`(@reg로 등록, 뒤 P는 자동 펄스), `NOOP`(특수 모듈·통신: 건너뜀+알림).
  새 명령은 `@reg("이름")` 함수 하나 + tests/test_instructions.py에 한 줄.
  출력 뒤 LD는 보통 새 회로라 블록 스택·MPS를 비우지만, 뒤에서 ANB/ORB로 앞 결과에 붙는 갈래(`MPP / LD X4 / OR X5 / ANB / OUT Y20` — GX Works2가 만드는 모양)면 쌓는다:
  `PLC.branch_loads` = `ladder._joins_back`이 참인 LD 자리(회로 나누기와 같은 판단). 예전엔 여기서 'pop from empty list' 경고와 함께 틀린 값을 냈다.
- `ladedit.py` — 래더 격자 ↔ 명령(화면의 키보드 편집용). `grid_from_layout`(배치 → 칸), `compile_grid`(칸 → 명령: 선으로 이어진 점을 한 마디로 묶고
  접점을 간선으로 보아 직렬·병렬로 줄임, 출력이 여럿이면 지배 마디에서 MPS/MRD/MPP), `compile_segments`(안 고친 회로는 원래 명령 그대로).
  tests/test_ladedit.py: 예제 두 파일의 모든 회로가 격자를 거쳐도 같은 명령으로 돌아와야 한다. `ladder.split_rungs`는 출력 뒤 `LD…ANB`(갈래 안 병렬)를 같은 회로로 본다.
- `cfb.py` — OLE 복합 파일 읽기·쓰기(디렉터리 항목은 원본 그대로, 스트림 크기만 바꿈). olefile과 결과 비교 테스트 있음.
- `gxwwrite.py` + `decoder.encode_program` — .gxw 쓰기(실험). 본 .gxw의 `.pou`(머리말: 코드+20 길이×2, 12(회로 수 아님 — 그대로 둠), FFFFFFFF)와
  `.res`([머리 54][길이][코드][8바이트][둘째 길이][둘째 코드][꼬리] — 둘째는 같은 코드가 한 번 더이거나 길이 0) 코드만 바꿈.
  **.res의 길이를 안 고치면 GX Works2가 래더를 예전 길이만큼만 읽는다**(사용자: 2343스텝이 68스텝에서 잘림 — 예전 코드는 둘째가 빈 .res를 못 고치고 그대로 뒀다). 못 고치면 저장하지 않는다.
  **바깥 `history.xml`에 데이터마다 크기(iFileSize)·MD5(szMD5val, base64)가 있다** — 안 고치면 GX Works2가 예전 크기만큼만 읽거나 못 연다(`_fix_history`; 사용자가 GX Works2에서 고쳐 저장한 base23b.gxw와 비교: .pou·.res는 시각 말고 같았고 .res 시각은 GX Works2도 안 바꾼다). 고친 뒤 사용자가 GX Works2에서 확인: 회로 추가(test11)·긴 프로그램(test12, 제목 1001 Step — 앱의 스텝 수와 같음) 모두 끝까지 열림.
  사용자가 GX Works2에서 연 것: 시험 파일 8개(그릇만 다시 짬·같은 프로그램·회로 추가·큰 프로그램·새 설명문·예전 프로젝트 본) 모두 열림. **한글 파일 이름은 GX Works2가 못 열었다** → 저장 이름 기본값은 영문. 명령 코드는 `FORMS`(명령/피연산자 수 → 코드)에서만 — 추측 금지. `training.py` = 학습용 프로그램.
  **표보다 먼저 `RawBook`**(decoder): 본 파일의 모든 프로그램과 (같은 CPU 계열이면) 지금 연 파일에서 본 바이트 — 똑같은 명령은 통째로, 같은 "명령/피연산자 수"는 그 코드로,
  같은 피연산자(D300·K1500)는 그 바이트로, 설명문은 그 레코드로 옮긴다. 그래서 CSV·편집본(바이트가 없는 글자)도 본 파일에 있던 것은 그대로 써진다(`gxwwrite.raw_book`, API `gxw_plan_for`).
  아직 못 쓰는 것: 어느 파일에도 없고 그 CPU 표에도 없는 명령, 인덱스와 자리·비트 지정을 함께 쓴 피연산자, 인터럽트 포인터 I.
- `runtime.py` — 스캔 스레드 + `FactoryIOLink`(마스터 쪽: TCP 클라이언트 / RTU 마스터 — DI→X, 코일←Y/M, IR→D, HR←D), `auto_mapping`,
  `ServerLink`(슬레이브 쪽: PLC가 TCP 서버 / RTU 슬레이브 — 같은 표를 거울로: inputs=코일(마스터가 쓰면 X로), outputs=Discrete Input, input_registers=Holding, holding_registers=Input Register.
  마스터가 **쓴 주소만** PLC로 넘겨서 아무도 안 쓰는 동안은 화면에서 X를 눌러 볼 수 있다). `Runtime.link`와 `Runtime.server`는 같이 켤 수 있고, 프로그램을 바꿔도(`_swap_program`) 그대로 넘긴다.
  API: `fio_connect`(mb_master tcp|rtu) · `mb_server_start/stop`(mb_slave tcp|rtu) · `serial_ports`. 화면: I/O 화면의 `#mbRoles`(설정 `mb_role`). 파일을 새로 열면 서버·슬레이브는 끈다.
- `modbus.py` — Modbus 네 역할(사용자: ModbusHD 기능을 추가 — TCP 서버·클라이언트, RTU 슬레이브·마스터). TCP는 의존성 없이, RTU는 직렬 포트만 pyserial(`open_serial`).
  RTU 틀(주소+PDU+CRC16)은 read/write만 있는 줄 위에서 돌아 포트 없이 시험한다(tests/test_modbus_roles.py의 Pipe). `process_pdu`는 TCP 서버·RTU 슬레이브 공통.
- `opcua_server.py` — asyncua 서버를 전용 스레드·이벤트 루프로. 태그 = 장치, 클라이언트가 쓴 값→PLC, PLC 값→태그.
- `ilcsv.py` — GX Works2 CSV(탭, UTF-16) 읽기·쓰기, 한 줄 텍스트 명령 목록.
- `pycode.py` — **래더 → pymodbus 파이썬 코드**(사용자: "레더 보기 옆에 pymodbus에서 작성된 코드도 동시에 볼 수 있도록, vscode처럼 색깔"): 지금 래더와 **똑같이 동작하는** 독립 실행 파일
  (`scan()` 안에 회로마다 한 덩어리 + I/O 매핑 + `main()`이 pymodbus로 Factory IO와 주고받음, 3.10 `device_id`/`slave` 둘 다). 시뮬레이터와 같은 규칙: 출력 앞에서 조건을 `cN`에 담고,
  펄스 접점은 그 자리에서 `eN = rise(i, …)`(단락 평가로 이전 값이 안 바뀌는 일 없게), 펄스·카운터 열쇠 = 명령 번호, 타이머 100 ms(OUTH 10)·ST 유지.
  회로 안의 LD는 늘 앞 값을 쌓는다(MPP 뒤 LD…ANB) — 시뮬레이터도 같은 판단(`PLC.branch_loads`).
  옮기지 못하는 것(흐름 제어·특수 모듈·인덱스 Z·32비트 대부분)은 `# ⚠` 주석 + `unsupported`. `generate()`가 회로 ↔ 줄(`rungs` line0~line1, `lines` 줄 → 명령)도 준다.
  tests/test_pycode.py: 예제 파일마다 시뮬레이터와 생성 코드를 같은 무작위 입력으로 400스캔 돌려 모든 비트·워드가 같은지.
  화면: 래더 도구 모음 `{ }` 단추(`#codeBtn`, Ctrl+Shift+P, 보기 메뉴) → `#codePane`(래더 오른쪽, `#codeSplit` 끌어 폭 `--code-w`), API `pycode` · 저장은 `export_file("py")`.
  색은 `pyHighlight`(토큰 종류만 나눔) + CSS 변수 `--c-*`: 기본 **따뜻한 어둠**(갈색빛 숯색 바탕·크림색 글 — 사용자: "다크모드가 칙칙, 부드럽고 따뜻하게"), [밝게]로 미색 종이 톤(`#codeTheme`, `data-ctheme`, localStorage `gx_code_theme`). 래더 커서 → 그 회로 줄 파랑(`codeSync`, ladedit `markSelected`가 부름, [따라가기]), 줄 클릭 → 그 명령으로.

### 업데이트 (`updater.py`, Hearth Mobile UpdateManager의 데스크톱판)
- 저장소 `inpusanstation-code/gxw-projector` main. 확인 = `/commits/main` sha ≠ 지금 판(git이면 HEAD, 아니면 `data/update.json`의 sha) → `/compare`로 바뀐 파일·커밋 목록.
  바뀐 파일이 모두 `WEB_ONLY`(web/·문서·tests…)면 kind web(창만 다시 읽기), 아니면 app(다시 시작). `DEPS`(pyproject·run.bat)가 바뀌면 run.bat으로 다시 켜 uv sync.
- 받기: git 클론이면 `git fetch` + `merge --ff-only`(고친 파일 있으면 거절, main이 아니면 거절, git 인증 실패하면 토큰 zip으로),
  아니면 `/zipball/<sha>` → 임시 폴더 → 파일마다 바꿔치기(.updpart → replace), 지난 목록(`files`)에만 있던 파일은 지움. `KEEP`(data·.venv·.git) 손대지 않음, 경로 밖으로 나가는 이름은 멈춤.
- 토큰 = keystore `github_token`(환경변수 GXW_GITHUB_TOKEN/GITHUB_TOKEN). 확인 주기: `_update_loop`(켜고 6초 뒤, `update_interval_min` 30분) + 화면 focus/visibility(1분 간격, 서버는 5분 안이면 기억한 값).
- 화면: 위 막대 🔔(`#updBtn`, 빨간 점 `#updDot`) → `#updDlg`. 파이썬 → `onUpdateInfo`·`onUpdateProgress`·`onUpdateDone`.
- **올릴 때**: main에 올리면 사용자 앱이 받아 간다. 화면만 고쳤으면 다시 시작 없이 적용된다 — 화면이 새 API를 쓰면 app.py도 같이 바뀌므로 자동으로 다시 시작 쪽.

### 화면 (web/app.js) — GX Works2 모양, 조작·제어 중심
- 사용자: "uiux도 gxworks2처럼"(같은 파일의 GX Works2 화면을 보냄), "학습툴이 아니라 조작 컨트롤 기능을 주로". AI 도우미는 기본 숨김(`ai_enabled`, body.no-ai).
- 틀: `#menubar`(MENUS 정의 → 드롭다운) · `.toolbar` · `#navPane`(트리 `renderNav`) · `#tabs`(문서 탭 = 화면) · `main` · `#devPanel`(워치 표) · `.statusbar`. 창 제목은 `set_title`.
- 래더 `drawLadder`(ladedit.js, 격자에서 그림): CW 78 · RH 50, 출력 3칸(`OUTC`)은 레일에 붙음, 비교 접점 3칸(파이썬 `ladder._cw`), 설명문 `stmt` 줄, 클릭 = 커서, 더블클릭 = 비트 쓰기(쓰기 모드에서는 회로 입력).
  모니터: `.el.on`(파랑 `--mon`), 워드 값 `[data-mdev]`(T/C는 TN/CN), 강제는 `.forced`(주황).
- 키보드 편집(`web/ladedit.js`, 사용자: "gxworks2처럼 키보드로 래더 수정 편집 작동까지"): 문서 `L.doc.blocks`(파이썬 `_project_json`의 blocks — 회로마다 격자, 설명문·포인터는 글),
  커서 `L.cur {b,y,x}`(x = cols면 출력 칸), `L.mode` read|write(F2/F3, body[data-lmode]). 키는 `LK` 표 하나(도구 모음 `#ldTools`도 이 표) — GX Works2와 같은 자리:
  F5 sF5 F6 sF6 F7 F8 F9 sF9 cF9 cF10 sF7 sF8 aF7 aF8 caF10, Shift+Ins/Del, Ctrl+Ins/Del, 글자를 치면 `#ldEntry`. 쓰기 모드에서 F5는 접점이라 RUN은 Ctrl+F5.
  모든 고침은 `edit(fn)`으로(실행 취소 스냅숏, 실패면 되돌림, 고친 블록 dirty=회색). F4 `convertLadder` → API `apply_ladder(segments, 스텝 수)` → `_swap_program`(장치 값·RUN 그대로).
  Ctrl+화살표 = `LINE.draw`(지나가는 자리에 선, 이미 있으면 지움 — 사용자: "다시 그리면 없어지는 게 GX Works2 편집 기능").
  선택 `L.anchor`(Shift+화살표·Shift+클릭; `selRange` — 한 블록 안이면 칸 네모, 걸치면 블록 통째), `L.clip`(Ctrl+C/X/V: 칸은 커서 자리에 덮어쓰기, 블록은 커서 블록 위에 끼움).
  모르는 코드·스택 오류가 있는 블록은 `locked`(구조를 믿을 수 없어 통째 지우기만). 입력칸 안에서는 F키·Ctrl+S만 먹는다(`Keys.on(…, {notTyping})`).
- 찾기 `FIND`(ladedit.js, `#ldFind`는 래더 화면 오른쪽 위 떠 있는 상자 `#ldFindBox` — Ctrl+F·도구 모음 돋보기 `#findBtn`으로 열고 Esc·✕로 닫음(`closeFind`, 찾은 표시도 지움), Ctrl+F는 명령 목록 화면 말고는 어디서나 래더로): 장치는 정확히 같은 이름(`devKey`, 앞의 0 무시)·명령 앞부분·코멘트 일부 → 스텝 순, 찾기 칸에서 Enter 다음·Shift+Enter 이전(돌아감), `#ldFindCount` n/m, drawLadder 뒤 `refreshFind`. F3은 모니터 모드라 쓰지 않음.
  명령 목록·워치도 떠 있는 상자(`findBox` 공통 부품: ↑·↓·✕, Esc 닫기 — `ILBOX` `#ilFindBox`는 목록 위(`#ilArea`, 편집기 열면 숨김), `WTBOX` `#wtFindBox`는 워치 표 위, 여는 단추 `#ilFindBtn`·`#wtFindBtn`).
  명령 목록 화면은 `ILF`(app.js, `#ilFind`·`#ilFindCount`): 같은 규칙(`insMatch`) + 숫자만 = 그 스텝, 설명문은 글 일부. 줄을 거르지 않고 노랑 표시·이동, 줄 클릭 = 거기서부터.
  워치 표는 `WTF`(app.js, `#wtFind`·`#wtFindCount`): 장치 정확히(T1 → TS1·TN1, C1 → CS1·CN1) · 코멘트 일부. 워치를 마지막으로 눌렀으면 Ctrl+F가 워치 칸으로(`ctrlF`, `lastPane`).
- **다크 모드**(사용자: "앱 다크모드도"): 설정 `theme` light|dark|system → `applyTheme`(common.js)이 `html[data-theme]`를 정한다. 색은 `web/dark.css` —
  **`python tools/make_dark.py`가 common.css·app.css에서 만든다**(색 든 선언을 `:root[data-theme="dark"]` 아래에 다시 쓰고 밝기를 뒤집음, 반투명 검정 그림자는 그대로, `KEEP`의 선택자는 건너뜀).
  **팔레트 여럿**(사용자: "다크모드도 여러 조합을 만들어 유저가 선택"): `PALETTES` warm(따뜻한 숯 — 기본, 무채색은 갈색빛·장식 파랑은 호박색) · gray(부드러운 회색, 낮은 대비) · navy(깊은 밤, 남색빛·하늘색 강조) ·
  forest(숲, 초록빛 회색·세이지 강조) · contrast(고대비). 팔레트마다 `tint`(무채색을 물들일 색상)·`lo/hi`(밝기 범위)·`blue_to`(장식 파랑을 바꿀 색상, None이면 파랑 그대로)·`sat`·`accent`·`mon`.
  선택자 `:root[data-theme="dark"][data-dark="키"]` — 설정 `dark_style`(기본 warm) → `applyTheme`가 `html[data-dark]`(common.js `DARK_STYLES`). 빨강·초록·노랑(뜻이 있는 색)은 어느 팔레트에서나 그 색.
  설정 → 화면 → 다크 모드 색: 견본 단추 `#darkPick .dark-swatch`(색은 dark.css 머리의 `.dark-swatch[data-pal] --sw-*` — make_dark `swatch()`), 누르면 바로 그 팔레트로 어둡게. 보기 메뉴에도 팔레트 목록.
  tests/test_dark.py: 팔레트마다 글·강조색이 바탕 위에서 읽히는지(대비 7·4.5), 빨강은 빨강, 앱(JS·HTML)에 다 있는지.
  CSS에서 색을 고치면 다시 돌릴 것(tests/test_dark.py가 어긋나면 걸린다). 색은 JS·HTML에 직접 쓰지 않는다(다크 모드에서 안 바뀐다). 보기 메뉴 [다크 모드]·설정 → 화면 → 화면 색·다크 모드 색.
- 설정 창은 넓게 두 단(`.set-cols` — `section.set-sec` 단위로 나뉜다. 사용자: "세로로 너무 기니 가로를 늘려").
- 도구 모음 오른쪽(해설 패널 바로 위): `#pyBtn`(래더 옆 pymodbus 코드 창 `codeToggle` — `gxw_ladder/pycode.py`) · `#tutorBtn`(AI 해설). 코드 창(`.code-*`)은 제 색을 따로 가져 make_dark의 `KEEP`으로 건너뛴다.
- 강제: `PLC.force/unforce`(이름은 `PLC.forced`, wbit·ww가 건너뜀 → 프로그램·Factory IO·OPC 모두 못 바꿈, reset이 풂), API `plc_force`, 워치 [ON]/[OFF]/[이 값 고정]/[풀기].
- 열 때 자동: `open_autorun`, `open_autoconnect`(none|modbus|opc|both — 도구 모음 `#connBtn`도 이 방식).

- 상태는 `plc_state`를 150~500ms마다 물어 그린다(evaluate_js로 밀지 않음).
- 래더 SVG는 파이썬 격자 좌표로 그림. 출력은 오른쪽 끝 정렬. 켜짐 = `--live`(초록), 선택·버튼 = `--accent`.
- 원본 .gxw는 쓰지 않는다. 편집본 `data/edits/*.il.txt`, 매핑 `data/maps/*.json`.
- 창 없이 화면 확인: `python tools/preview.py <파일>` → 브라우저(Playwright 스크린샷). pywebview api를 HTTP로 넘기는 심이 들어간다.

## Factory IO 장면만 바꾸기 (2026-11-27) — `Api.scene_swap` · app.js `sceneSwap`
사용자: "기존에 하던 작업에서 factoryio만 다른걸로 로드할수 있게 … factoryio 구조를 다른 곳에서 변경했는데, 레더나, 흐름도 등 설정은 일단 유지한 채로 시작하고 싶어서".
- 설계(`data/specs/<이름>_<경로 해시>.json`) · 흐름도(`data/mflow/<이름>.json`) · 창고 칸 표(`data/stackers/<이름>.json`)는 **장면 파일의 경로·이름으로** 저장돼 있어, 장면만 이으면(`project_set_scene`) 새 장면에서는 '설계 없음'이었다.
- 프로젝트 메뉴 **[Factory IO 장면만 바꾸기…]** → 파일 창 → `scene_swap(path)`: 하던 AI를 멈추고 → 그 셋을 새 장면 몫으로 복사(새 장면에 이미 있던 것은 `.bak-swap-시각`, 예전 장면 것은 그대로 남김)
  → 매핑의 `scene`만 바꿈(래더 · I/O 매핑 그대로; 새 장면에만 있는 태그는 빈 주소·안 쓰는 장치 이름일 때만 더함) → `{copied, kept, missing(설계가 쓰는데 새 장면에 그 주소의 태그가 없는 장치), added, parts}`.
  화면이 요약을 보여 주고 Factory IO를 그 장면으로 다시 열지 묻는다(`fioRefresh(true, false, scene)`).
- **설계를 새 구조에 맞추는 일은 하지 않는다**(일단 유지): `_struct_seen`으로 '구조가 바뀜 → AI에게'를 건너뛰고 `_boot_tried`에 넣어 다른 장면의 설계를 또 가져오지 않는다.
  다만 설계가 새 장면에 없는 장치를 쓰면 `_design_repair`(→ `_heal_scene`)가 그 장치만 치운다(안 그러면 설계 검사에 걸려 '설계 없음'이 된다).
- 흐름도 설정의 열쇠는 설비의 Proxy Key라 **같은 장면을 다른 곳에서 고친 파일**이면 그대로 맞는다(새로 만든 설비는 열쇠가 달라 그 부분만 자동 길).
- tests/test_sceneswap.py(다른 경로·이름의 장면으로 바꿔도 래더·매핑·설계·흐름도 유지 · 새 장면의 기존 설계는 백업). **실제 앱에서 메뉴를 눌러 Factory IO가 새 장면으로 열리는 것은 확인 전.**
- **바꾼 직후 "이 프로젝트에는 공정 설계가 없어"**(같은 날, 사용자 화면): 새 장면(Twin-Cell-ASRS_1126)에서 컨베이어 하나(Lid bend 2 = YA0)가 빠져 있었고 설계가 그것을 cont_outs·대기 출력·단계 6곳에서 썼다 →
  `flowgen.normalize`가 "설비 'YA0'는 이 장면에 없습니다"로 설계 전체를 거절. `_heal_scene`은 늘 켬·시작 출력·단계 출력만 치워서 cont_outs의 것이 남았다.
  → `flowauto.prune_missing(spec, scene)` = 없는 장치만 어디서든 걷어 낸다(늘 켬 · 연속 · 값 지킴 · 대기 · 단계 · 분류 · 규칙의 출력 / 조건이 그 센서만 보면 넘어가는 때 = 1초 · 줄의 시작 = 결코 안 맞음(그 줄은 쉼) · 규칙 = 뺌;
  X·Y 말고 다른 것은 검사 오류의 장치 이름으로 30번까지). `_heal_scene`이 이것을 쓰고, `scene_swap`이 바꾼 직후 부른다(결과 `pruned` · `design_ok`). 화면 요약에 걷어 낸 것.
  라이브: 앱을 다시 켜자 설계가 읽힘(has_design · 25줄). 이 두 장면은 태그 주소가 하나도 안 밀렸다(YA0만 없어짐) — **주소가 밀린 장면(설비를 빼며 Factory IO가 번호를 다시 매긴 것)은 아직 못 다룬다**(장치 이름 = 주소라 뜻이 바뀐다; 태그 Key로 옮겨 적는 길이 필요).
- **주소가 달라진 장면 — 설비를 따라가기 / 주소 그대로**(같은 날, 사용자: "주소 밀린 장면도 다룰 수 있게 만들면, 일부러 주소를 변경한 경우는 어떻게 되는 거임?" → "그렇게 만들어") — `sceneswap.py`:
  장치 이름은 주소에서 나오므로(출력 주소 n → Y(20+n)) 주소가 달라지면 같은 이름이 다른 설비를 가리킨다. 장면 파일의 태그마다 변하지 않는 **Key**로 예전·새 장면을 견준다.
  `moves(old, new, mapping)` = 같은 Key인데 주소가 다른 태그(moved) · 없어진 태그(gone) · `rename_map`(예전 장치 → 새 주소의 장치; 새 이름을 안 옮겨지는 다른 장치가 쓰면 이름은 두고 주소만 · 없어진 설비의 이름을 다른 설비가 물려받으면 예전 것은 '없는 이름'(…FFFn)으로 비켜 둠 → prune_missing이 걷어 냄)
  · `rename_obj`(설계·칸 표 JSON — 장치인 글·열쇠를 **한꺼번에**, 서로 자리를 바꾼 것도) · `rename_il`(명령 목록의 피연산자만 — 첫 낱말·NOTE는 안 건드림, K4Y30 · D16.0 · D100Z1도) · `rename_mapping`(장치 → 새 주소, 이름표도 한꺼번에).
  `Api.scene_swap(path, mode)`: moved가 있는데 mode가 없으면 **아무것도 안 바꾸고** `{need_choice, moved, n_moved, n_same, text}` → 화면이 묻는다([확인] 설비 따라가기(권장) / [취소] → 주소 그대로 / 그만두기) → `mode` "follow" | "keep"으로 다시.
  follow = 새 장면 몫의 설계·칸 표 · 매핑 · 래더(apply_il)를 옮겨 적는다(예전 장면 몫은 그대로). keep = 예전처럼. 주소가 하나도 안 달라졌으면 묻지 않는다. tests/test_sceneswap.py(둘이 자리를 바꾼 장면 — 묻기 · 따라가기 · 그대로).
  **확인 전**: 실제 장면(주소가 밀린 것)으로 해 본 것 — 지금 가진 두 장면은 주소가 안 밀려 이 길을 안 탄다. 흐름도(data/mflow)는 설비 Key라 옮겨 적을 것이 없다. `ui`의 화면용 글 속 장치 번호(이름표 글)는 그대로일 수 있다.
- **보고 속 이름 없는 설비(태그 안 이어진 Tank)도 링크**(2026-11-27, 사용자: "보고에 tank는 링크가 되어 있지가 않다" — '셀 1 Tank'): 그 탱크는 태그가 없어 배치도 이름(구역·태그 이름)이 없고 종류 이름으로만 불린다 →
  reflink.js `refIndex`가 **이름 없는 설비(구역·태그 없음)의 종류 이름**(영문 4자 이상)도 종류 낱말(`pf`)에 넣는다. 그 낱말로 부른 것은 같은 종류 가운데 이름 없는 쪽(이름 있는 것은 제 이름 'CNC coolant'로 불린다),
  하나면 대상을 `@x,z`로 적어 눌렀을 때 그 설비로 간다. scratchpad의 node 시험(가짜 배치)으로 확인 — 실제 QA 기록에서는 화면을 다시 읽은 뒤부터.

## 탱크 신호(아날로그 태그) · AI가 설비를 스스로 옮기고 놓기 (2026-11-27)
- **"셀 1 탱크를 계속 못 잇는다"의 원인 = 앱이 `<AnalogueInput>`·`<AnalogueOutput>` 태그를 몰랐다**(사용자: "이거 계속 못하고 있는데 이유가 뭔가", "앱 버그인가?"): Tank(아날로그 모드)의 수위계·유량계·채우기/배출 밸브는 Binary·Int·Float가 아니라 Analogue 태그다.
  `factoryio._TAG_RE`·`add_parts`·`agenttools.remove_part`가 Binary|Int|Float만 봐서 ① 안 이어진 태그 목록(gxw_scene_wire)에 탱크 신호가 안 나옴 → AI가 "신호가 없다" ② 탱크를 복제해도 태그 열쇠를 새로 안 줘 **두 탱크가 같은 열쇠(= 같은 신호)** ③ 그래서 뺄 수도 없었다.
  → 세 곳 모두 Analogue를 안다(드라이버 칸은 NumericInput/NumericOutput — 이어져 있던 셀 2 탱크로 확인). `add_parts`는 복제한 설비의 숫자 태그(Int·Float·Analogue)도 Modbus 칸에 잇는다(예전엔 2진만).
  `remove_part`: 다른 설비와 열쇠를 나눠 쓰는 것(잘못된 복제본)은 그 덩어리만 빼고 칸은 안 비운다 · gxw_scene_remove는 그런 쌍둥이(같은 장치 이름)를 매핑·설계 검사 없이 뺀다.
  **라이브(Twin-Cell-ASRS_1126)**: 같은 자리에 겹쳐 있던 복제 탱크 둘을 뺌(백업) → 셀 1 탱크(Tank 0)의 태그 넷을 이음: **D57 수위 · D58 유량 · D125 채우기 밸브 · D126 배출 밸브** → Factory IO 다시 열림.
  설계: 셀 1의 Base CNC(본 흐름 8·9단계)·Lid CNC(Lid line 9·10단계)가 가공 중 D126 = 50, 끝나면 0(그 전엔 앱 AI가 셀 1의 가공기도 셀 2 탱크 D102에 물려 놓았다) · Purchase 줄 7~9단계 = 두 탱크 가운데 하나라도 10% 밑이면 둘 다 95%까지 채움(D101·D125 = 1000).
- **AI가 설비를 스스로 옮기고 새로 놓는다**(사용자: "필요하면 AI가 알아서 기존 설비들 위치보정이나 신규 설치도 가능하게 … 필요하면 새로운 AI 도구 작성해서"):
  새 도구 **gxw_scene_install**{prefab, x, z, y, turn, name, like} = 종류 이름으로 놓기 — 장면에 그 종류가 없으면 Factory IO 기본 장면(`agenttools.stock_scenes`)에서 틀을 빌린다(`factoryio.prefab_blocks` · `add_parts(…, library)`),
  인자 없이 = 놓을 수 있는 종류(in_scene · from_stock + 그 신호). 태그는 새 열쇠로 Modbus 칸·프로젝트 I/O에 이어진다. gxw_scene_install·gxw_scene_add 뒤의 **gxw_fio_refresh는 Factory IO가 그 장면을 열었는지 본다**(`Api._scene_edit` → `scene_open_check` — 못 열었으면 백업으로 되돌리고 `open_failed`).
  PLAYBOOK '[설비를 스스로 옮기고 새로 놓는다]'(사용자에게 미루지 않기 · 옮기기 도구 · 놓기 도구 · 안 이어진 것은 잇기 · 차례 · 지킬 것). items.js AGENT_NOW·AGENT_DID.
  **확인한 것**: 장면 사본에 Palletizer(기본 장면에서 빌림) + Tank(복제)를 놓아 설비 +2 · 태그 열쇠 중복 0 · 모두 이어짐(파일 수준). **확인 전(가장 중요)**: 빌려 온 종류가 든 장면을 Factory IO가 여는지 · 놓은 자리·높이가 맞는지 · 실제 AI가 이 도구를 쓰는 것.
- **탱크마다 따로 채우기 · 병렬 줄 한도 24 → 32**(같은 날, 사용자: "따로 채우게 못하나?", "따로 상황에 맞게"): 줄이 한도(24)에 차 있어 Purchase 줄 끝에 두 탱크를 묶어 채우고 있었다(하나만 낮아도 둘 다).
  `flowgen.LINE_MAX` 32 — 24번 줄까지는 예전 그대로 D200+20n, **25번 줄부터는 D1800+20(n−25)**(`LINE_OLD`·`D_SEQ2`; D700~ = 분류 · D1000~D1799 = 창고 칸 표와 안 겹침), 타이머는 T100+100n 그대로. `seq_devs`가 기준 —
  식을 직접 쓰던 곳(itemtrack의 단계 레지스터 · sortcfg.nice_text · whsort · `_INTERNAL`)을 seq_devs로. **줄의 레지스터를 식(200+20n)으로 직접 쓰지 말 것.** tests/test_flowgen.py.
  라이브: Purchase 줄의 채우기 3단계를 빼고 줄 둘을 새로 — '셀 1 냉각수 채우기'(start_when D57 < 100 → D125 = 1000, D57 ≥ 950까지 → 0) · '셀 2 냉각수 채우기'(D10 · D101). 설계의 병렬 줄 26개.
  2분 30초 확인: 셀 1 탱크가 10% 밑으로 내려가자 **혼자** 98%까지 찼고, 그동안 11%이던 셀 2 탱크는 채워지지 않고 계속 줄었다. 가공 중 배출 밸브 5%도 탱크마다 따로 열림.
  남은 것: 리셋 직후 수위가 17%에서 시작해(0이 아님) '처음에 가득 찬 상태'는 아니었다 — 10% 밑으로 내려가야 채운다.
- **AI가 하는 시험을 구체적으로 — 무엇을 · 왜 · 얼마나 · 공장에는**(2026-11-27, 사용자: "구체적으로 ai가 어떤 목적으로 어떤 시험을 하고 있는지 얼마나 걸릴지 … ai가 시험중인것뿐이고, 공장이 잘못된것은 아니라는 것을 알수 있는 문구"):
  items.js `AGENT_TEST[도구](인자)` → {what · why · eta(초) · effect(공장에 어떻게 보이는지) · stops(멈춰 보이는 시험인가)} · `agentTest`(표에 없으면 '읽기만 — 영향 없음') · `agentDevs`(인자의 장치 → 이름(번호)).
  `AGENT.test`(도구가 불릴 때 + t0) · `AGENT.say`(AI가 그 직전에 한 말 한 줄 — **목적은 이것이 먼저**, 없으면 표의 why) → `agentTestLines()` = "지금 하는 시험 · 목적 · 걸리는 시간(약 N초 · 남은 시간 / 예상보다 길어지는 중) · 공장에는(멈추는 시험이면 '공장이 잘못된 것이 아니라 AI가 일부러 하는 시험')".
  세 곳에 붙는다: Factory IO 화면 위 띠(`#fvAgentNote`) · QA 상황판 위 띠(`.qa2-working` — 둘 다 `qaAgentWorkHTML`) · 기록 창 위 띠(`#qaAgentNow`의 `.an-test`). 1초마다 다시 그려 남은 시간이 준다.
  node로 문구 확인(gxw_try · gxw_burst · gxw_watch · 읽기 도구). **실제 AI가 도는 화면에서는 확인 전.** 새 도구를 만들면 `AGENT_TEST`에도 넣을 것(공장을 움직이거나 세우는 것이면 꼭).
  **띠는 늘 두 줄**(같은 날, 사용자: "문구가 너무 길고 문구 길이가 변할때마다 화면 레이아웃이 변해서 번잡스럽다"): 네 줄을 늘어놓던 것을 `agentTestBrief()`의 **한 줄**로 —
  제목 = "AI가 {지금 하는 시험}", 아래 한 줄 = "AI의 시험 — 고장 아님 | 공장은 그대로 돕니다 · 약 N초 남음(5초 단위로만 바뀜) · 목적". 두 띠(`.qa2-working`·`.fv-agent-note`)는 높이 46px 고정 · 넘치면 … ·
  자세한 네 줄(`agentTestLines`)은 마우스를 올리면(title). 기록 창 위 띠의 긴 안내 글도 그 한 줄 + title로. **AI 상태 띠에 줄을 늘리지 말 것 — 길이가 바뀌면 화면이 출렁인다.**
  QA 패널 안의 중복: 상황판 위 띠(`.qa2-working`)는 숨기고 기록 창 위 띠(`#qaAgentNow`) 하나만 — Factory IO 화면 위 띠는 다른 창이라 그대로(사용자: "똑같은 메세지가 중복으로 … 하나로 통일하든가").

## 고장 우회(대체 공정)를 앱 AI가 못 끝낸 까닭 · 가망 없는 지켜보기 끝내기 (2026-11-27)
사용자: "base, lid cnc공정 한 라인이 고장나면 다른편 라인으로 1턴씩 돌아가면서 자동으로 대체 공정을 수행하도록 시켰는데, 도무지 답을 찾지 못하는거 같다. 앱의 문제인지 버그인지 확인하고 개선해봐" ·
"이미 다 걸려서 개선의 여지가 없는 상황에서 그냥 계속 넋놓고 지켜 보는데 … 빨리빨리 끝내고 수정작업이나 개선 작업을 하도록 할수 없나".
앱 AI의 지난 보고 4건(세이브의 agent_hist)과 저장 설계를 읽어 가려낸 것 — **대부분 앱 쪽이었다**:
- **줄 한도 32가 또 찼다**("설계의 줄이 이미 최대 32개라서 우회 줄을 새로 더할 수 없습니다" — AI가 냉각수 배수 줄을 지우고 그 자리에 넣었다) → `flowgen.LINE_MAX` 48(25~48번 줄 = D1800~D2279, 타이머 T100+100n 그대로). 실제 설계에 줄 8개를 더해 40줄로 래더가 만들어지는 것 확인.
- **앱이 '늘 켜기'를 말없이 되살렸다**: 우회 줄이 연결 컨베이어(Y108)의 끝 센서를 기다리면 `belt_rules`가 "센서가 비면 그 벨트는 돈다" 규칙을 스스로 더해(실제 설계로 재현) 평소에도 돌았고, 마주 오는 Lid 줄 2의 원료를 반대로 밀어냈다.
  AI는 빼면 다시 생기는 까닭을 몰라 요청 하나를 통째로 썼다. → ① 설계 **`ui.step_only`[출력]** = 단계에서만 켜는 출력(`scenegen.enforce`가 그 출력을 cont_outs·새 규칙에 더하지 않는다)
  ② `scenegen.enforce_diff` → **gxw_design_apply의 답 `app_added`**(앱이 이번에 스스로 더한 늘 돌리는 출력 · 규칙 · 끼운 단계 + step_only 안내) ③ gxw_design_get의 top에 step_only · lines_max, 줄마다 `done_reg`.
- **가망 없는 지켜보기**: gxw_watch의 '문제면 바로 돌아오기'는 until_problem을 끄면 안 먹었고, gxw_repeat(한 번에 최대 180초 × 6번) · gxw_takt(최대 900초)에는 없었다 →
  `AgentTools._hopeless(st, stall, dev)` = ⓐ 도는 줄이 모두 센서를 기다리며 서 있고 어느 X 입력도 20초 넘게 안 바뀜(`_rec.events`) ⓑ 기다리는 그 센서를 줄도 30초 넘게 기다림 → 세 도구가 곧바로 돌아와 `hopeless` + `HOPELESS_NEXT`(다시 지켜보지 말고 고치기 → gxw_start).
  gxw_repeat는 두 번 잇달아 그러면 남은 번을 안 돌린다. `Api.agent_guide_text`: 고치는 도구 없이 보는 도구(`GUIDE_LOOK`)만 부르는데 서 있는 (줄, 단계)가 그대로면 **네 번째부터 1분에 한 번** "[앱의 안내 — 그만 보고 고칠 것]"(기록 창에도 한 줄).
- PLAYBOOK: '[가망 없는 지켜보기는 하지 않는다]' · '[고장 때의 대체 공정(우회)]'(Error 입력 · 병렬 줄 하나 start_when · 원래 줄엔 '고장 꺼짐'/받는 줄엔 '우회 줄 0단계' · **1턴씩 = 완료 횟수끼리 cmp ref** · step_only · 받는 줄의 시작 자리까지만 데려다 놓기 · 역방향 신호가 없으면 컨베이어를 하나 더 놓거나 한 번만 부탁).
- AI가 "줄은 센서 하나로만 시작" · "새 줄의 단계 번호를 시작 조건에 쓰지 못하게 막았다"고 한 것은 재현되지 않았다(start 없이 start_when '또는' · `D1940 = 0` 모두 실제 설계에서 통과) — 지침에 적어 둠.
- 같이: `whsort.py`에 `import flowgen`이 빠져 있었다(지난 seq_devs 정리 때 — test_whsort가 잡음).
- tests/test_agentguide.py(같은 막힘 네 번째 · _hopeless) · tests/test_flowgen.py(enforce_diff). **확인 전**: 앱을 다시 켠 뒤 실제 AI가 일찍 돌아와 고치기로 넘어가는 것 · step_only로 우회 줄이 끝까지 도는 것.
  **라이브 공장의 우회 줄(lines.31 '위 Lid CNC 고장 → 연결 컨베이어 → Lid CNC 2')은 내가 손대지 않았다** — 그때 앱 AI가 같은 공장을 고치는 중이었다. 아래 → 위 방향은 연결 컨베이어에 역방향 신호가 없어 지금 장면으로는 못 한다.
- **같은 날 이어서 — 앱을 다시 켜고 실제 공장에서 본 것**: ① 두 셀 모두 분류기가 Lid 쪽으로 보낸 원료가 Lid 입구 센서(X3·X61)에 **한 번도 안 닿았다**(4분 · 4번 모두 5초 한도로 끝남).
  10시 세이브(`data/saves/history/Twin-Cell-ASRS-20261127-10.gxwsave` — 그때는 Lid 줄이 돌았다)와 견주니 앱 AI가 우회를 넣으며 **잘 돌던 것을 바꿔 놓았다**: 분류기 구동 Y24·Y9C와 Lid bend Y28 · Lid branch 2 Y9F를 cont_outs에서 뺌 ·
  구동 규칙 `X0 → Y24`를 `X0 그리고 D460 <> 2`(꺾는 동안 구동 끔 — 휠 분류기는 구동과 방향을 **같이** 켜야 꺾인다)로 · 꺾기 단계를 0.7초에서 'X3까지(한도 5초)'로.
  ② 내가 그것만 10시대로 되돌리고 우회 줄(lines.31: ui.step_only Y108 · 완료 횟수로 번갈아(lines.3 end X61 · lines.31 end XB6) · 조립 2 뚜껑 자리까지 두 단계)을 넣었지만(scratchpad fix1.json · 넣기 전 설계 spec-before-fix1.json),
  **27초 뒤 사용자가 다시 시킨 앱 AI가 같은 설계를 덮어썼다**(11:59 — cont_outs에서 다시 빠짐, 규칙은 `D460 = 0`) → 확인하지 못하고 손을 뗌. **앱 AI가 도는 동안에는 밖에서 설계를 넣지 말 것(또 겪음) — 넣기 전에 gxw-agent claude 프로세스가 있는지 볼 것.**
  ③ 사용자: "cnc 한 라인 고장일떄는 특수상황이니까 기존의 잘되는 레더를 굳이 건드리지말고 한 라인이 고장났을때만 작동하는 레더를 추가로 붙이는게 낫지 않나? 지금 예전에 되던것도 안되게 꼬아버린거 같은데" → PLAYBOOK 우회 문단 첫 줄에 그 원칙(기존 줄·규칙·늘 켜기는 그대로, 고장 신호가 켜졌을 때만 시작하는 줄을 덧붙임, 고친 뒤 고장 신호를 끈 채 먼저 확인).
  ④ QA 머리의 "Factory IO 실행(▶): 제어 태그가 이어져 있지 않음"은 앱을 다시 켠 직후 Factory IO가 아직 안 떠 있을 때의 결과가 남은 것 → `qa_state`가 붙은 뒤 5초마다 다시 ▶를 해 보고 되면 `run_ok`(화면이 그 알림을 거둠), 서버가 없을 때의 글도 "아직 응답하지 않습니다"로.
  ⑤ 앱 프로세스를 `taskkill /T`로 끄면 **앱이 켠 Factory IO도 같이 꺼진다**(자식 프로세스) — 앱만 끌 때는 /T 없이.
  물리 구조 메모(장면에서 읽음): 연결 컨베이어 Y108(z 17.4 → 23.4, +z 한 방향)과 Lid branch 2 Y9F(z 29.4 → 23.4, −z)가 z 23.38에서 머리를 맞대고, 그 자리에 Stop Blade 0(Y102), 푸셔 0은 z 23.0(연결 컨베이어의 끝 0.38 m 위)에서 +x로 Lid machining feed 2에 민다. 센서 XB6(z 22.25, 연결 컨베이어 끝) · XB7(z 23.62, Lid branch 2 끝) · 비전 D56(z 21.38) · D55(z 24.5).
- **같은 날 — 내가 직접 고침(사용자: "네가 직접 고쳐" · "예전처럼 첫번째 아이템을 밑으로 빼고 두번째 따라오는걸 직진으로")**:
  ① scratchpad fix2.json: 분류기 쪽만 10시 세이브대로(cont_outs에 Y28·Y9F·Y24·Y9C · always_on에 Y2D·YA5(Produce lids) · 분류기 규칙 넷 · 줄 '셀1 금속 → Lid CNC'·'셀2 초록 분류') + 우회 줄(ui.step_only [Y108] ·
  번갈아: 우회 줄 start_when `D1950 <= D290`(ref) · 아래 초록 줄은 또는[XA 꺼짐, D290 <= D1950] + 우회 줄 0단계 · Lid line 2 end X61 · 우회 줄 end XB6 · 끝에 '조립 2 뚜껑 자리까지' 두 단계). → **아래 Lid 줄이 되살아남**(32초마다 한 바퀴, 7바퀴 봄).
  ② 위 Lid 줄은 그래도 X3에 안 닿았다 — 연속 사진(gxw_burst crop): **'셀1 금속 → Lid CNC'가 접근 센서 X0로 시작하는데 그 센서는 분류기에서 1.5 m 앞**이라 꺾기(0.12~0.82초)가 원료가 오기 전(1.5초)에 끝났다
  (아래 셀은 분류기 바로 앞 비전 값 D38로 시작해서 됐다). → fix3.json: 줄 13과 우회 줄의 시작을 `D28 >= 7`(분류기 앞 비전)로(X0 뺌 — 우회 줄은 `X0 켜짐 그리고 D28 >= 7`이라 **영영 시작할 수 없었다**: 둘이 동시에 참인 때가 없다).
  → **위 Lid 줄도 끝까지**(X3 → 가공 → X15 조립 뚜껑 자리, 3바퀴 봄). 첫 원료가 아래(Lid)로 꺾이고 2초 동안 뒤 원료는 직진 — 그대로다.
  ③ 고장 신호(XA 강제)를 켠 우회 시험은 **못 끝냄**: 43초쯤 뒤 공장 전체가 멈췄다 — 실행 코일(YFC)이 강제 OFF = 앱의 [직접 위치 보정](manual_fix_begin)이 눌린 것으로 보인다(사용자가 Factory IO에서 편집 중). XA 강제는 풀었다.
- `proven.py` — **검증된 판: 잘 돌던 것을 고칠지, 덧붙일지**(사용자: "기존에 잘되던걸 굳이 고치는게 나을지, 특수상황에 대한 별도의 레더를 추가하는게 나을지 적절하게 판단할수 있게, 필요하면 AI도구를 추가해서, 앱에 이식해"):
  `Api._proven_start`(스레드 — PLC RUN 중 0.1초마다 줄의 단계 레지스터) → `proven.Watch.feed`: 줄이 마지막 단계에서 0단계로 돌아오면 한 바퀴, 같은 모양으로 2바퀴 → 그 줄의 검증된 판 ·
  같은 맨 위 설정 아래 줄 3개가 돌면 맨 위(cont_outs·always_on·start_outs·idle_outs·rules)도(`@top`). 파일 `data/specs/<장면>.proven.json`(줄이 바뀌어도 새 모양이 2바퀴 돌 때까지 예전 판을 지킨다). 시험 중에는 안 돈다.
  `proven.touched(cur, new, proven)` = 고침이 '검증된 판 그대로인 것'을 바꾸는가(새 줄·새 규칙·늘 켜기에 더하기는 안 셈) → **gxw_design_apply가 한 번 거절**하며 무엇을 건드리는지 + `ADVICE`(특수 상황이면 새 줄을 덧붙임 / 그 줄이 원인이면 `touch_proven: true` + note) ·
  넣었으면 답에 `proven_touched` + '그 줄이 예전처럼 도는지 먼저'. AI 도구 **gxw_proven**(달라진 줄 — 어느 열쇠·몇 단계 · 빠지거나 더해진 늘 켜기·규칙 / `restore[줄 이름 | cont_outs | always_on | rules | all]` = 그 부분만 되돌림).
  PLAYBOOK '[잘 돌던 것을 고칠까, 덧붙일까]'("예전에는 됐는데 지금 안 된다" → 추리 전에 gxw_proven). items.js AGENT_NOW·AGENT_DID. tests/test_proven.py.
  **확인 전**: 앱을 다시 켜야 돈다(그때 사용자가 직접 위치 보정 중이라 다시 켜지 않았다) · 실제 공장에서 검증된 판이 쌓이는 것 · 실제 AI가 거절을 받고 덧붙이기로 바꾸는 것. gxw_split_line · gxw_shared · gxw_routine 등 다른 고치는 길에는 이 판단이 아직 없다(gxw_design_apply만).
- **같은 날 오후 — 끝까지 한 것(사용자: "저장함, 이어서 해" · "장비 바꿨으니까 확인하면서 작업해")**:
  ① 사용자가 연결부를 바꿨다: 푸셔·멈춤 날 0 → **휠 분류기 0(20.125, 23.0)**, 연결 컨베이어 6 m → **4 m(Y10C, z 17.25~21.25)**, 사이에 프리 롤러(나중에 컨베이어 저울로).
  ② 휠 분류기 0이 +z를 보고 있어 Right+구동이 아래 원료를 45°로 되밀어 **모서리 밖에 쌓였다**(연속 사진) → **투입 컨베이어 쪽(+x)을 보게 돌림**: 아래 원료(−z로 옴) = Right(Y10A)+구동(Y10B) = 끌어들이며 꺾기,
  위(우회) 원료(+z로 옴) = Left(Y109)+구동. 구동만 켜면 2번 중 1번 걸렸다(끌어들이지 못해 반쯤 얹힌 채 돎). Lid line 2는 '시간 5초 + 1초'를 없애고 한 단계(X6C까지)로 — 한 바퀴 32 → 22초.
  ③ 우회 줄이 시작도 못 한 까닭 둘: 앱 AI가 새로 만든 'IN Route 번갈아' 줄이 고장 때도 위 원료를 Lid 쪽으로 꺾음(→ start_when에 XA 꺼짐) · **프리 롤러 1.25 m 위에서 원료가 선다**(동력 없음) → 동력 있는 것으로 이어야 한다.
  ④ **내 잘못**: 사용자가 Factory IO에서 프리 롤러를 지우고 컨베이어 저울을 넣어 둔 것을(저장 전) 장면 파일만 보고 gxw_fio_refresh로 날렸고, 그 자리에 휠 분류기를 멋대로 놓았다
  (사용자: "free roller 다지우고 converyer scale 넣었는데 왜 또 바꿨니"). → 보조 분류기를 빼고 **컨베이어 저울(20.25, 22.0, +z — Y110 Run · Y111 Reverse · D60 Weight)**을 놓음(QC 저울을 본뜸: 벨트 중심에서 오른쪽 0.125 · 뒤 0.625 · 앞 0.5).
  **"저장함"은 그 말을 한 때까지다 — Factory IO를 다시 열기(gxw_fio_refresh) 직전마다, 사용자가 "장비 바꿨다"고 하면 특히, 장면 파일의 저장 시각이 그 말보다 뒤인지 보고 아니면 저장했는지 물을 것.**
  ⑤ **설계가 통째로 날아갔다(13:00) — 앱 버그**: `scene_spec_save`가 파일을 그 자리에서 써서, 쓰는 도중 다른 스레드(qa_state)의 `_spec_load`가 반쪽 JSON을 읽음 → '설계 없음' → `_design_bootstrap`이 **다른 장면의 설계(6단계)로 덮어씀**.
  → 저장은 임시 파일 + os.replace · 줄이 3개 넘게 줄어드는 저장은 `.bak-시각`을 남김 · `_spec_load`는 읽기 실패에 네 번 다시 · `_design_bootstrap`은 **설계 파일이 있으면 절대 덮어쓰지 않는다**.
  복구(scratchpad recover.py · spec-recovered.json): 12:04 세이브(줄 순서·맨 위 열쇠) + **12:58의 검증된 판(proven.json — 줄 27개 · 맨 위)** + 번갈아 줄 둘 + 우회 줄 → 34줄 · 래더 32438스텝. 검증된 판이 없었으면 12:04 뒤의 것은 못 살렸다.
  ⑥ gxw_scene_remove가 설비를 못 빼던 것: 앱이 스스로 넣는 '늘 돌리기'(분류기 구동 → cont_outs)를 '설계가 쓰는 장치'로 세어 거절 → cont_outs·step_only는 세지 않고, 뺀 뒤 걷어 낸다.
  ⑦ items.js: 밖에서 조작 중(`agent_hold`)이면 '구조가 바뀜 → 앱 AI 부르기'를 하지 않는다(내가 장면을 고칠 때마다 앱 AI가 떠서 공장을 다시 시작시키고 PLC를 세웠다).
  **확인(신호로)**: 고장 신호 끔 = 위·아래 Lid 줄 2바퀴씩 끝까지 / XA 강제 켬 170초 = 우회 줄 4바퀴(연결 컨베이어 끝 비전 → XB6 → X6C → Lid CNC 2 Busy 15초 → X7A → 조립 2 뚜껑 자리 X73), 위 Lid 줄은 안 시작, 아래 셀 원료와 번갈아(우회 완료 수 ≤ 아래 줄 도착 수일 때만 우회 — 처음엔 밀린 만큼 우회가 잇달아 간다).
  **확인 전**: 화면으로 본 것은 없다(사용자가 카메라를 움직이는 중이라 연속 사진이 엉뚱했다) · 저울 자리가 사용자가 놓았던 자리와 같은지 · 위 Lid CNC가 고장인 동안 위 셀 조립은 뚜껑을 못 받는다(우회한 뚜껑은 아래 조립 2로 간다) · 아래 → 위 방향 우회는 없다(연결 컨베이어가 한 방향).
- **사용자가 밝힌 진짜 요구(같은 날 끝)**: "12(base+lid)가 1라인, 34가 2라인 — 1라인이 고장나면 그 원료(베이스 + 뚜껑 한 벌)가 2라인으로 가서 1턴씩 번갈아 같은 제품을 계속 만들게 · 2라인이 고장나면 1라인에서 똑같이 ·
  금속 베이스는 금속 뚜껑과, 색 있는 베이스는 색 있는 뚜껑과 — 완제품 구성이 달라지면 안 된다 · CNC 다음 컨베이어 구성도 생각해야". **지금 만든 것은 그 일부뿐이다**: 위 셀 원료가 한 방향(위 → 아래)으로 Lid CNC 2에만 닿는 뚜껑 우회.
  지금 장면으로는 안 되는 것: ① 위 셀 원료가 Base CNC 2에 닿는 길이 없다(연결 컨베이어는 Lid machining feed 2 앞 휠 분류기에서 끝나고, 그 너머 Lid branch 2는 반대로 흐른다) ② 아래 → 위 길이 없다 ③ 그래서 우회한 뚜껑이 아래 셀 베이스와 결합된다(구성이 섞인다).
  되려면: 우회 길이 **상대 셀의 IN Route 분류기보다 앞**(IN Feed)으로 들어가 그 셀의 분류기가 베이스·뚜껑으로 나누게 하고, 양방향으로, 한 벌(베이스 + 뚜껑)씩 번갈아 넣는다(조립은 살아 있는 셀의 조립 하나에서 제 짝끼리). 배치를 크게 바꾸는 일이라 사용자에게 먼저 물음 — **안 함**.
  PLAYBOOK 우회 문단 맨 앞에 '먼저 길부터 — 한 벌 단위 · 분류기보다 앞으로 · 부분 우회를 완성인 것처럼 짜지 말 것'. 엄격한 1턴 교대용 '차례 줄'(fix8)은 조건 중첩('모두' 안에 '모두')에 걸려 안 들어갔다 — 지금은 완료 횟수 비교(밀린 만큼 우회가 먼저).
- **부분 우회는 껐다**(사용자: "하나의 라인(base cnc + lid cnc)에서 green+metal, blue+metal 이런 조합을 만들면 안된다") — 우회 줄(lines.31)의 시작을 결코 안 맞게(D28 = 99), 'IN Route 2 번갈아'는 예전 조건으로. 끈 뒤 두 Lid 줄 2바퀴 확인.
  사용자의 차례 방식: **"고장났을때는 emitter쪽 컨베이어를 멈췄다가 턴이 오면 다시 움직이게"** = 고장 중에는 두 셀의 투입 컨베이어(IN Feed · IN Feed 2 — 지금 cont_outs라 늘 돈다)를 세워 두고, 차례인 셀 것만 한 벌(베이스 + 뚜껑) 들여보낸 뒤 그 벌이 조립에 들어가면 다음 차례. 벌 단위 번갈이는 이것으로 짠다(다음에 할 일).
  남은 것은 길: 고장 난 셀의 원료가 상대 셀의 **분류기 앞**으로 들어가는 컨베이어(양방향)가 장면에 없다 — 지금 연결 컨베이어는 위 → 아래 Lid CNC 2 투입 컨베이어로만 간다.
- **교차 연결 · 대체 공정 래더(같은 날 오후, 사용자: "네가 놓아" → "고장났을때는 emitter쪽 … 턴이 오면" · "ai연결 없이도 레더상에서 … 그렇게 작동이 되게")**:
  ① 장면: 두 셀의 **Feed merge 휠 분류기(15.25, 16.75 / 30.125) 사이 x 15.25 줄**에 양방향 4 m 벨트 셋 — Cross link A(19.25: Y10D 정 · Y10E 역) · B(23.375: Y10F · Y112) · C(27.5: Y113 · Y114), Lid machining feed 2(양방향 모드)를 본뜸, 정방향 = +z(위 셀 → 아래 셀).
  그 자리에 있던 아래 셀 불량 배출부(IN Hold 2 · Remover · 상자 · D35 · X7D · X60)는 Feed merge 2의 +z 쪽으로 옮김(설계가 실제로는 안 쓰던 곳). 앱 AI가 그사이 Cross link C 끝에 놓은 멈춤 날(Y115)은 뺌 — 아래 → 위로 꺾는 원료가 거기 걸려 바닥에 떨어졌다(사진).
  넣기 전 것: scratchpad scene-before-crosslink.factoryio · spec-before-crosslink.json · map-before-crosslink.json.
  ② 사진으로 본 것: 위 Feed merge Left(Y7D)+구동 → Cross link(+z) → 아래 Feed merge 2가 Left(YC2)+구동으로 끌어들여 IN Feed 2에 올림(한 번). 아래 → 위는 멈춤 날을 뺀 뒤로 확인 못 함.
  ③ 래더(fix10.json — AI 없이 돎): Emitter 넷(Y21·Y6B · Y99·YBE)을 start_outs에서 빼고 규칙 '고장 신호 넷(XA·X5·X68·X63)이 모두 꺼짐 → 넷 다 켬'(평소와 같음) · 규칙 '1라인 고장 → Y7D + 교차 정방향' · '2라인 고장(1라인은 멀쩡) → YC3 + 교차 역방향' ·
  줄 둘 '고장 대체 · N라인 고장 → 상대 라인에서 한 벌씩 번갈아'(16단계: 고장 난 줄 Emitter만 켜 투입 비전에 두 개가 지나가면 끔 → 그 한 벌이 살아 있는 줄 투입 센서를 두 번 지남 → 살아 있는 줄 Emitter만 켜 한 벌 → 투입 센서 두 번 → 되풀이; 단계마다 한도).
  **확인**: XA를 켜자 위 Emitter 한 벌만 나오고(D0 7·7) 아래 Emitter는 쉼 — 번갈이의 앞 절반은 래더대로. **안 된 것**: 넘어간 한 벌이 아래 투입 센서 X5E에 안 잡혀 5단계에서 한도(90초)로 처음으로 돌아간다(전체 사진에서는 한 벌이 교차 컨베이어를 타고 가는 것이 보임 — 도착 뒤를 못 봄; 사용자가 카메라를 움직여 연속 사진이 어긋났다).
  ④ 사용자: "추가 컨베이어 없이 기존의 컨베이어만 가지고도 할 수 없나?" — 기존 컨베이어만으로는 원료 한 벌을 상대 줄의 두 가공기로 옮길 길이 없다. 컨베이어 없이 하려면 **살아 있는 줄의 투입부에 상대 줄 원료를 내는 Emitter를 더 놓고**(평소 꺼 둠) 고장 차례에만 켜는 길이 있다(옮기는 길이 필요 없어 훨씬 단순) — 사용자에게 물음.
- **멈춤 날은 사용자가 직접 놓은 것이었다**(세이브의 agent_hist: "사용자가 방금 Factory IO에서 설비를 직접 손으로 고치고 저장했다 — Cross link C z 27.625 → 27.5 · StopBlade 새로 놓음 (15.25, 29.5)") — 나는 앱 AI가 놓은 줄 알고 뺐다. 그 무렵 실행 코일이 강제 OFF였던 것도 [직접 위치 보정]이었다.
  **이 공장에는 손이 셋이다: 사용자(Factory IO에서 직접 · 직접 위치 보정) · 앱 AI(보정 끝이 자동으로 부른다) · 밖의 나.** 장면에 낯선 설비가 생겼으면 누가 놓았는지부터 본다(세이브의 agent_hist · 장면 백업 시각) — 사용자가 놓은 것은 빼지 말고 그 뜻(여기서는 '차례가 올 때까지 세워 두기')에 맞춰 래더를 짤 것.
  그 멈춤 날 자리(Cross link C 끝과 Feed merge 2 사이)는 아래 → 위로 꺾는 원료(Feed merge 2 Right)를 막아 바닥으로 떨어뜨렸다(사진) — 다시 놓는다면 분류기에서 한 칸 떨어진 Cross link C 위쪽이어야 한다.
  Emitter를 껐다 켜면: 오래 꺼 둔 뒤 켜면 두 Emitter가 곧바로 하나씩 낸다(한 벌) · 평소(둘 다 켜짐)에서 고장으로 넘어간 직후에는 두 Emitter의 때가 어긋나 하나만 나오기도 했다 — '비전에 두 개'로 한 벌을 세는 방식은 첫 차례에 어긋날 수 있다.

## 고장 대체 공정 — 기존 컨베이어를 거꾸로 돌려 상대 라인의 두 CNC로 (2026-11-27 오후, 끝까지 된 것)
사용자: "추가로 깔아놓은 컨베이어 지울테니까 기존 컨베이어 구성으로 고장라인 발생시 컨베이어 이동 방향을 그때그때 바꿔가며 양쪽 끝에 있는 cnc까지 분배가 될수 있도록 레더와 센서 컨베이어 설정을 해봐" ·
"필요하면 추가 AI도구 제작해서" · "앱ai의 간섭 때문에 진행을 못하겠으면 니가 필요할때마다 앱ai를 정지해서 진행해" · "고장나지 않은 cnc라인에서도 lid랑 base랑 분배되어야 … 분배하는 롤러 세팅도 고장났을때는 별도의 움직임을".
(교차 컨베이어 셋은 사용자가 직접 지웠다. 옮겨 둔 아래 셀 불량 배출부는 Feed merge 2의 +z 쪽에 그대로.)
- **새 AI 도구 둘**: `gxw_scene_reversible {device}`(`factoryio.make_reversible` — 한 방향 벨트를 **그 자리에서** 양방향 모드로: CurrentOperatingMode 0 → 1 · OperatingMode를 DoubleBinary로 · 있던 태그는 Rotate(이름·주소·열쇠 그대로) + '… | Reverse' 태그를 더해 Modbus 칸·매핑에. Factory IO가 그대로 연다)
  · `gxw_agent_hold {minutes}`(밖의 AI가 앱 AI를 멈추고 그동안 새로 못 뜨게 — `Api._outside_until` → `qa_agent_start`가 거절; 앱을 다시 켜면 풀린다).
- **장면**: 연결 컨베이어 4 m(Y10C 정 +z · **Y116 역**) · Lid branch 2(Y9F 정 −z · **Y117 역 +z**)를 양방향으로 · 저울은 원래 양방향(Y110 · Y111) ·
  **멈춤 날 둘을 '벽'으로**: Link pass blade(Y118 — 휠 분류기 0과 Lid machining feed 2 사이 틈 20.625, 23.0) · Link pass blade 1(Y119 — 위 IN Route 분류기와 Base machining feed 사이 20.625, 16.75), 둘 다 forward (1, 0).
- **실제로 확인한 사실(휠 분류기)**: ① 분류기는 제 앞(forward) 말고는 45°로만 민다 — 옆에서 들어온 원료를 그대로 지나가게 하려면 **꺾이는 쪽 출구에 멈춤 날을 세우고 Left/Right+구동**: 날에 기대어 미끄러져 지나간다(6/6 · 6/6).
  투입 컨베이어를 거꾸로 돌려 벽으로 쓰는 것은 안 된다(분류기 가장자리에 끼어 쌓임 — 사진). ② 옆에서 들어온 원료를 분류기 앞쪽 컨베이어로 꺾기 = **들어오는 방향 쪽 Left/Right + 구동**(끌어들이며 꺾기) — 구동만 켜면 반쯤 걸쳐 선다.
  ③ 벨트의 정·역 출력이 같이 켜지면 벨트가 선다(사용자: "중간에 안움직이는 컨베이어가 있다" — Y10C가 cont_outs에 남아 역방향과 같이 켜졌다). **양방향으로 만든 벨트의 정방향은 cont_outs·start_outs에서 빼고 단계·규칙 하나로만.**
- **래더(AI 없이 돎 — 고장 신호가 없으면 예전과 같다)**: 고장 신호 = 1라인 XA(Lid CNC Error)·X5(Base CNC Error) / 2라인 X68·X63. Emitter 넷은 규칙 '넷 다 꺼짐 → 켬'.
  · 줄 **'고장 대체 · 1라인 고장 → 2라인 CNC로'**(D2000, 20단계): 아래 Lid 줄이 빌 때까지 → 위 Emitter **하나**(Y21)로 뚜껑용 → 연결·저울 → 휠 분류기 0이 Left+구동으로 Lid machining feed 2에(X6C) → 아래 Base 줄이 빌 때까지 → 위 Emitter 하나(Y6B)로 베이스용 →
    날(Y118)을 세워 분류기 0 통과 → Lid branch 2 역(Y117) → 아래 분류기가 Left+구동으로 Base machining feed 2에(X5F) → 넘어온 뚜껑 가공이 끝날 때까지 → 아래 Emitter 둘로 제 한 벌(D30 두 번 · X5E 두 번) → 제 뚜껑·베이스 가공이 끝날 때까지 → 되풀이.
    (한 벌을 같이 내면 1초 간격이라 컨베이어 위에서 못 가른다 → **Emitter를 하나씩** 켠다.) 규칙: 고장 1 → Y22(위 분류기 Left) · Y9F는 `D2000 < 7 또는 > 8`일 때만(통과 중엔 역방향).
  · 줄 '고장 대체 · 넘어온 뚜껑을 Lid CNC 2에서 가공 → 조립 2'(D1940 — X6C가 켜질 때 시작, Lid line 2의 6단계부터와 같은 순서) · Lid line 2의 시작에 '통과 중이 아님 · 2라인 고장 아님'.
  · 줄 **'고장 대체 · 2라인 고장 → 1라인 CNC로'**(D2020, 18단계): 아래 Emitter 하나(Y99) → [Y10A·Y10B·Y118 · Y111 · Y116 · Y23 · **Y119**] = 분류기 0 통과(−z) · 저울·연결 역방향 · 위 분류기에서 날을 세워 위 Lid branch로(X3 → 위 Lid 줄이 제 순서대로) →
    아래 Emitter 하나(YBE) → 같은 길에서 날(Y119)을 내리고 위 분류기 Right+구동으로 Base machining feed에(X1 → 본 흐름) → 위 Emitter 둘로 제 한 벌(D0 · X0) → 끝날 때까지. 규칙: 고장 2 → Y9B(아래 분류기 Right) · 'IN Route 2 번갈아'는 2라인 고장이 아닐 때만.
  · 위 'IN Route 번갈아'의 꺾기 단계는 0.9초(앱 AI가 'X3까지'로 바꿔 둔 것 — 바로 뒤 원료도 같이 꺾였다). ui.step_only = Y10C·Y110·Y116·Y111·Y117·Y118·Y119.
- **확인(신호로, 각 200초 넘게)**: XA 강제 = 3바퀴(약 67초씩): 넘어온 뚜껑 X6C → Lid CNC 2 → 조립 2(X73) · 넘어온 베이스 X61(통과) → X5F → Base CNC 2 · 제 한 벌은 X5F·X61 하나씩. X68 강제 = 3바퀴(약 77초씩): X3 → 위 Lid CNC → X15 · X1 → 위 Base CNC(X4) · 제 한 벌은 X3·X1 하나씩.
  고장 신호를 풀면 평소대로(시험마다 gxw_start로 시작해 확인). **확인 전**: 화면으로 조립된 제품의 조합(금속+금속 · 색+색)을 본 것 · 고장이 운전 도중에 생겼다 풀리는 순간(길 위에 남은 원료) · 두 라인이 같이 고장 · Base CNC 쪽 고장 신호(X5 · X63)로 시험한 것.
- **앱의 자동 속도 맞추기가 시험 중에 Emitter 간격을 556·569로 바꾸고 Factory IO를 다시 열었다**(원료가 3분 넘게 안 나와 시험이 헛돌았다) → 간격 120으로 되돌리고 흐름도 설정의 `locked`에 원료 Emitter 넷(+ Purchase)을 넣어 잠금. 밖에서 시험할 때 원료가 안 나오면 간격부터 볼 것.
- 사용자가 CNC 둘에 경고 알람을 올렸다고 함("고장난 라인에는 알람 울리는 식으로 연결") — 그때 장면 파일에는 아직 없었다(저장 전) → 저장을 부탁함. 저장되면 gxw_scene_wire로 잇고 규칙 '고장 1 → 알람 1 · 고장 2 → 알람 2'.
- **고장 알람**(사용자: "warning알람 2개 cnc 2개에 올려놨으니까 그걸로 고장난 라인에는 알람 울리는 식으로 연결해. 시험할때도 동일하게"): 처음 "저장했어"라고 했을 때 장면 파일은 그대로였다(저장 시각 · 파일 안의 WarningLight로 확인 → 다시 저장을 부탁, 파일이 바뀔 때까지 기다림).
  저장된 뒤: WarningLight 둘(25.875, 19.625 = 1라인 Base CNC 쪽 **Y11A** 'Warning Light 2' · 25.875, 25.875 = 2라인 Lid CNC 2 쪽 **Y11B** 'Warning Light 3')을 gxw_scene_wire로 잇고
  규칙 '또는[XA, X5] → Y11A' · '또는[X68, X63] → Y11B'. 고장 신호 넷을 하나씩 강제로 켜 확인(1라인 둘 → Y11A만 · 2라인 둘 → Y11B만 · 풀면 꺼짐) — 강제로 켠 시험도 같은 규칙을 탄다.
  gxw_scene_wire가 같이 끈 것: Factory IO에서 강제 값이 켜져 있던 태그 둘('Lid CNC | Produce lids' · 'WH Shipped pallet | Remove') — 래더가 둘 다 늘 켜므로 동작은 같다.
- **시연 패널(Factory IO 안)**(사용자: "유저가 대체 라인작동을 시연할수 잇게 컨트롤 패널 구성을 하나 만들어놔줘" → Factory IO 안에): 두 라인 사이 바닥 (17.5, 23.5)에 ElectricSwitchboard + Line panel의 부품을 본뜬 것(앞면 z −0.25 · 좌우 ±0.125 · 높이 1.375/1.5/1.625):
  선택 스위치 둘 — **XBC**(1라인 고장 시연 · 쉬는 쪽 접점 XBD) · **XBE**(2라인 · XBF) / 초록 표시등 둘(StartPushButton의 등) **Y11C**(1라인 정상) · **Y11D**(2라인 정상) / 숫자 표시 **D129**(0 정상 · 1 · 2 = 고장 난 라인).
  Selector_Type1은 두 위치: 쉴 때 State0 접점(XBD·XBF)이 켜지고, 돌리면 Default 접점(XBC·XBE)이 켜진다.
  래더: 설계의 조건을 훑어 `또는[XA, X5]`에는 XBC를, `모두[XA 꺼짐, X5 꺼짐]`에는 XBC 꺼짐을 더함(2라인은 X68·X63 ↔ XBE — 7 + 7곳) → 스위치 = 그 라인의 CNC 고장과 같은 신호(대체 공정 · 경고등 · Emitter 번갈이 모두 같은 길).
  규칙 '그 라인 고장 없음 → 초록등' · 대체 줄의 모든 단계에 sets D129 = 1/2. **고장이 풀리면 대체 줄이 곧바로 0단계로**: 두 줄의 모든 단계의 넘어가는 조건을 `또는[원래 조건, 그 라인 고장 없음]`으로(줄에는 '중단' 조건이 없어 이렇게 — 스위치를 되돌려도 중간 단계에 남아 표시가 2로 남았다).
  확인(스위치 입력을 강제로): 정상 = 초록 둘 · 표시 0 / XBC = 1라인 경고등 켬 · 1라인 초록 끔 · 표시 1 · 대체 줄 진행(한 바퀴) / XBE = 반대쪽 / 되돌리면 2초 안에 0단계 · 표시 0, 그 뒤 100초 평소 운전(두 셀 뚜껑·베이스 3~4개씩 끝까지).
  **확인 전**: Factory IO 화면에서 스위치를 손으로 돌려 본 것(입력 강제로만) · 넘기는 도중에 스위치를 되돌렸을 때 길 위에 남은 원료.
  같이: 장면 폴더가 OneDrive라 연달아 고치면 PermissionError(파일 바꿔치기) → `factoryio._swap`(8번까지 조금씩 기다려 다시)으로 모든 바꿔치기를.

## 고장 대체 공정을 앱의 기능으로 — `failover.py` · AI 도구 · 흐름 목록의 따로 보기 (2026-11-27)
사용자: "지금 여기서 한 대체 라인 구성 과정을 앱이 자체적으로 앱ai와 수행할수 있도록 앱에 기능들과 ai도구들 추가할거 추가해줘" · "추가된 대체 라인과 과정들도 별도로 볼수 있도록 흐름도, 배치도에도 해당 부분과 기능 추가".
- `failover.py`: `survey(layout)`(가공기의 Error·Busy · Emitter · **휠 분류기마다 네 방향(front·back·left·right)에 붙은 컨베이어 — 한 방향인가(reverse) · 어느 쪽으로 흐르나(away|toward|across) · 그 틈(gap_at)에 멈춤 날이 있나** · 벨트 · 경고등(가까운 가공기) · 스위치 · 표시)
  · `build(spec, plan, seq_devs)`(계획 → 새 설계: 차례 줄('고장 대체 · A 고장 → B 설비로' — 받는 줄이 빌 때까지 → Emitter **하나** → legs → … → settle → 살아 있는 라인 제 한 벌(비전 n번 · 투입 센서 n번) → busy 줄이 끝날 때까지; 모든 단계 `또는[원래, 그 라인 고장 없음]` · 숫자 표시 sets)
  · 규칙(Emitter는 '모든 라인 고장 없음'일 때만 — start_outs·cont_outs·always_on에서 뺌 · hold · alarm · ok_light) · gated(양방향 벨트의 정방향: 늘 켜기에서 빼고 `turn < 첫 단계` · `turn > 마지막 단계` 규칙 둘 — 그 출력만 켜던 예전 규칙은 뺌)
  · guards(기존 줄의 시작 센서를 조건으로 옮기고 '그 라인이 멀쩡할 때' · '차례 줄이 그 단계들에 있지 않을 때') · extra_lines(자리표 `{"type": "@fault"|"@ok", "line"}` · `"@turn:key"` · `"@leg:key:tag"` · `"@reg:줄 이름"`)
  · 먼저 적은 라인의 고장이 이긴다. 만든 것은 `ui.failover{plan, rules, guards(원래 start·start_when), moved(늘 켜기에서 뺀 것), step_only, turn_regs, legs}`에 적어 두고 `strip`이 그것으로 걷어 낸다(다시 build해도 겹치지 않음).
  · `panel_items(layout, x, z)`(장면의 배전함 패널 부품을 본뜬 시연 패널 목록).
- AI 도구: **gxw_failover** {action: survey | dry | build {plan} | remove | panel {x, z}} · **gxw_transfer_test** {on, off, watch, seconds, start}(강제로 켜고/끄고 30 ms마다 읽어 **센서마다 지나간 수** — '몇 개 중 몇 개') · gxw_scene_reversible · gxw_agent_hold(앞에서).
  PLAYBOOK '[고장 대체 공정 — 앱의 절차(gxw_failover)]' 0~7(조사 → 길 정하기(있는 컨베이어를 거꾸로 · 통과할 분류기 틈에 멈춤 날 · 꺾기는 끌어들이며) → gxw_transfer_test 6개 넘게 → build → 고장 끈 채 · 켠 채 3바퀴 · 풀기 → 패널 → 보고).
  items.js: AGENT_NOW·AGENT_DID·AGENT_TEST(gxw_transfer_test = '멈춰 보이는 시험').
- **흐름 목록·배치도**: `flow_lines`의 줄에 `failover`(이름이 '고장 대체 · ') → moveflow.js: 목록에서 평소 줄 아래 **'고장 대체 공정 N줄' 묶음**(`mvFlowRows`, 이름의 앞머리는 떼고 기울임) + 단추 `[data-flfo]` = `MV.fo`(`gx_flow_fo`): hide(기본 — 배치도에 안 그림) → only(대체 길만) → all(같이). 고른 줄은 어느 쪽이든 그린다.
  배치도의 대체 줄은 **점선**(`.fl.fo`). 재료 흐름(흐름도) 머리에는 대체 줄이 있으면 **[고장 대체 길]** `[data-flfojump]`(래더 줄 보기 + only로 바뀜).
- tests/test_failover.py(build — 차례 줄·자리표·규칙·가드·늘 켜기 정리 · 다시 만들어도 같음 · strip으로 처음과 같음 / survey — 분류기의 sides·날·양방향 / make_reversible — 기본 장면의 한 방향 벨트).
- **확인한 것**: 실제 Twin-Cell 장면에서 survey(IN Route의 front = Base machining feed + 날 Y119 · left = 연결 컨베이어(역 Y116) · 분류기 0의 front = Lid machining feed 2 + 날 Y118 …) · 앱 화면의 흐름도 머리에 [고장 대체 길] 단추가 뜸.
  **확인 전**: 지금 공장의 대체 공정은 손으로 넣은 것이라 `ui.failover`가 없다(survey의 built = false — 같은 계획으로 build하면 손으로 넣은 줄 셋은 이름으로 걷어 내지만 손으로 넣은 규칙·가드는 남는다) ·
  실제 AI가 이 절차로 처음부터 끝까지 하는 것 · 래더 줄 목록의 '고장 대체 공정' 묶음과 점선을 화면으로 본 것(단추만 봄) · gxw_failover panel을 실제로 부른 것(오늘 패널은 같은 방법을 손으로).

## 고장 시연 — 이미 나온 원료 치우기(purge) (2026-11-27)
사용자: "고장 시연할떄 이미 배출된 아이템들을 정리하는 과정도 필요 … ai도구를 추가로 생성해서 앱에 이식 … 공장 설비내에서 가능하면 그렇게 … 필요하면 추가 롤러나 컨베이어 remover등을 알아서 설치".
- `failover.py`: `plan.purge{라인 key: {outs, sec, clear_outs, clear_sec}}` → `build`가 줄 '고장 대체 · <라인> 고장 — 처음에 이미 나온 원료 치우기'(그 라인 고장으로 시작 → outs를 sec초 → '고장이 풀릴 때까지' → (clear))를 만들고
  차례 줄 맨 앞에 '정리 줄이 2단계일 때까지'를 끼운다. `purge_spots(layout, belts)` = 벨트의 나가는 끝 0.4 m 안쪽 위(벨트 + 0.125 m)의 Remover 자리 — 0.9 m 안에 이미 있으면 그것을 쓴다. `survey`의 `removers`.
- AI 도구 `gxw_failover {action: "purge", belts[], install}`(자리 보기 / install = Remover를 놓고 태그를 이음 → gxw_fio_refresh) · PLAYBOOK 대체 공정 절차 5-1(있는 리젝트 길·Remover 먼저, 없으면 놓기 → plan.purge). tests/test_failover.py.
- **라이브 Twin-Cell**: Remover 여섯 — 1라인 Y11E(IN Feed 끝) · Y11F(Base machining feed 끝) · Y37(Lid machining feed 끝) / 2라인 Y39 · YAF · YB1(같은 자리 — 처음엔 Y120~Y123이었으나 Modbus 출력 칸 256개 한도로 안 이어져, 안 쓰는 태그 넷의 칸을 떼어 재사용: gxw_scene_wire의 unwire). Factory IO가 그 장면을 열었다.
  손으로 넣은 설계라 build 대신 줄 둘을 덧붙임(D2060 · D2080: Remover 셋 14초 → 고장이 풀릴 때까지) + 두 차례 줄의 start_when에 `정리 줄 단계 = 2`(단계를 끼우면 Y9F 규칙이 보는 단계 번호가 밀려서) + ui.step_only에 여섯 출력. 넣기 전 설계: scratchpad spec-before-purge.json.
  **확인(신호)**: 고장 없이 80초 평소대로 · 운전 중 XBC(1라인 시연 스위치) 강제 = Remover 14초 → 그 뒤 차례 줄이 뚜껑용 하나부터 시작해 2바퀴(X6C → … X61 → X5F) · 풀면 Emitter 넷 복귀 / XBE도 같은 차례.
  **확인 전**: 화면으로 Remover가 실제로 원료를 지우는 것(14초면 벨트 4 m를 다 훑는지) · 가공기 안·조립 쪽에 이미 들어간 것은 치우지 않는다(그대로 제 라인에서 끝남) · Remover가 평소(꺼짐)에 원료를 안 건드리는지는 평소 운전 신호로만 봄.
- **이어서(같은 날)**: Factory IO의 Modbus 서버는 2진 칸이 256개까지 — `factoryio.SLOT_MAX` · `unwire_tags` · gxw_scene_wire `unwire`. 연결 컨베이어 정방향 Y10C가 cont_outs에 되살아나 2라인 고장 때 벨트가 섰다 → enforce가 step_only 출력을 cont_outs에서 늘 뺌 · matflow.keep_running_ops도 건너뜀. **그 뒤의 재시험·남은 일은 HANDOFF.md 맨 위.**

## 고장 정리 = 분류기가 바깥 바닥 Remover로 던진다 (2026-11-28, 다른 PC에서 이어서)
사용자: "remover를 컨베이어에 설치하는건 반칙이잖아" · "롤러랑 컨베이어 연계해서 바닥에 있는 remover(없으면 설치, 방향도 새로 설정) 돌려서 다 없애는 쪽으로" ·
"cnc전부분에도 롤러가 바깥으로 보낼수도 있는거고. 밖으로 빼는 경로가 있는 부분도 이미 있잖아 거기로 보내서 다 치운다음에 우회과정을 실행" · "필요하면 그때그때 직접 AI도구 작성해서 사용하고 앱에 이식해".
- **어제의 컨베이어 위 Remover 여섯은 처음부터 아무것도 안 지웠다**(연속 사진): 높이 0.5 m = 벨트 면보다 아래. 기본 장면에서 벨트 위 Remover는 벨트 + 0.75 m · 롤러 + 0.5 m(`failover.remover_lift`). 다섯은 뺐고 하나(Y39)는 바닥으로 옮겼다.
- **확인한 사실(휠 분류기)**: ① **거꾸로는 못 지나간다** — 투입 컨베이어를 거꾸로 돌려 되돌린 원료는 분류기 앞 가장자리에 걸린다(Left/Right + 구동을 켜도) → 치우는 길은 늘 앞으로.
  ② 옆이 빈 분류기는 **앞 틈에 멈춤 날 + 그쪽 Left/Right + 구동**이면 원료가 날에 기대어 분류기 밖 바닥으로 떨어진다 — 뒤에서 온 것 2/2 · 반대쪽 옆 컨베이어(거꾸로)로 들어온 것 4/4, 바닥 Remover에서 사라짐.
- **장면**: 아래 분류기 IN Route 2의 빈 옆(+z) 바닥에 Remover **Y39**(20.125, 31.125, y 0.5) · 그 앞 틈에 멈춤 날 **Y37** 'Purge blade 2'(20.625, 30.125 — Y119를 본뜸, 신호를 따른다).
  위 분류기 IN Route는 양옆이 다 컨베이어라 제 자리에서 못 던진다 → 연결 컨베이어를 건너 같은 Remover로.
  **저울(Link scale)을 x 20.25 → 20.375 · 그 옆 가이드(Aligner3)를 20.5 → 20.625로** — 아래 → 위 방향 원료가 가운데 분류기의 멈춤 날에 기대어 나올 때 저울의 옆 틀에 걸려 바닥으로 떨어졌다
  (그 길만 돌려 세니 8개 중 1개 통과 — 어제 "2라인 고장이 4단계에서 선다"의 원인). 옮긴 뒤 XBE 두 바퀴 · XBC 두 바퀴 반 통과.
- **설계**(lines.37·38 · 넣기 전 = `data/specs/…282a6de0.json.bak-before-floorpurge`):
  1라인 정리 D2060 = ① 투입부의 것을 Left + 멈춤 날 Y119로 연결 컨베이어에 모으기 7초(저울은 세워 둠) → ② 아래 Lid 줄이 빌 때까지 → ③ 연결 컨베이어·저울·가운데 분류기 통과·Lid branch 2(거꾸로) → 아래 분류기가 던지기 12초 → ④ 고장이 풀릴 때까지.
  2라인 정리 D2080 = ① 아래 분류기가 바로 던지기 8초 → ② 아래 Lid 줄이 Lid branch 2를 다 쓸 때까지 → ③ 연결 컨베이어·저울·가운데 분류기·Lid branch 2에 **서 있던 것**을 거꾸로 모아 던지기 10초 → ④.
  차례 줄 시작 = 정리 줄 4단계 · Lid line 2 시작에 `D2060 <> 3` · Y9F 규칙에 `D2060 <> 3` · `D2080 <> 1,2,3` · Y9B 규칙에 `D2080 = 4` · ui.step_only에 Y37·Y39.
  ③이 없으면: 고장 순간 가운데 분류기 둘레에 서 있던 원료가 첫 차례보다 먼저 넘어가 차례가 어긋나고 뒤 원료가 길에서 막혔다(두 번 재현).
- **확인(신호 + 연속 사진)**: XBE = 정리 18초 → 두 바퀴(96초씩: 넘긴 뚜껑 X3 · 베이스 X1 · 위 라인 제 한 벌) / XBC = 정리 23초 → 두 바퀴 반(79초씩: X6C · X5F · 아래 라인 제 한 벌) / 고장 없이 110초 평소대로. 앱을 다시 켠 뒤 한 번씩 더.
  **확인 전**: 화면에서 스위치를 손으로 돌린 것 · 고장이 풀리는 순간 길 위의 것 · 이미 분류기를 지나 가공기 앞 투입 컨베이어에 있던 원료는 치우지 않는다(제 줄이 끝냄 — 진짜 가공기 고장이면 입구에 남는다) · 두 라인 동시 고장.
- **앱에 옮긴 것**: `failover.survey`의 sorters[].`exits`(옆이 빈 쪽 — 꺾는 출력 · 바닥 자리 · 앞 틈 · 이미 있는 Remover/날) · `purge_exit_items` · AI 도구 `gxw_failover {action: "purge_exit", sorter, side?, install?}` ·
  plan.purge의 `steps`(걸음 여럿 — 시간 걸음 · 다른 줄이 빌 때까지 기다리는 걸음 wait/until_step) · plan.`hold_after`(치우기가 끝난 뒤부터 켤 출력) · PLAYBOOK 5-1 다시 씀(컨베이어 위 Remover 금지 · 앞으로만 · 서 있던 것 쓸어내기).
  이 공장의 대체 공정은 여전히 손으로 넣은 설계다(`ui.failover` 없음) — 새 plan 모양으로 build한 것은 시험(tests/test_failover.py)으로만.
- **강제를 풀어도 켜진 채 남는 출력**(내 실수로 찾음): 프로그램에 안 나오는 출력(Base machining feed Reverse Y8A)을 시험하느라 강제로 켰다 풀었더니 값이 남아 정방향과 같이 켜져 그 벨트가 한참 서 있었다(gxw_start도 못 끔).
  → `PLC.unforce`가 프로그램에 없는 Y는 풀면서 끈다(`in_program`). **벨트가 이유 없이 서 있으면 그 벨트의 역방향 출력 값부터 읽을 것.**
- **"다 됐다"고 보고한 직후 사용자: "지금 아이템이 가운데 걸려서 있는데 잘되는거 맞냐" · "적어도 다됐다고 알릴때는 공장이 의도대로 잘 돌아가고, 고장났을때 상황에도 의도대로 다 잘돌아가고 있을때 보고해야하지 않나"**
  — 신호 숫자 몇 개와 짧은 시험만 보고 보고했다. **보고 전에: 평소 운전 5분 넘게 + 두 고장을 운전 도중에 켜고 + 도중에 풀고, 구역마다 사진으로 걸린 것·떨어진 것이 없는지 본 뒤에.** 그 뒤 찾은 것:
  · **'처음부터 다시'(qa_restart)가 원료를 한 벌 더 냈다**: 래더가 도는 채 장면을 리셋하고 3초 뒤 단계를 또 0으로 돌려, 그 사이 나온 한 벌 뒤에 곧바로 한 벌이 더 나왔다(초록 둘이 3초 간격) → 뒤따라온 것은 받아 줄 줄이 없어 가운데 분류기에 걸리거나 떨어짐.
    → Factory IO를 먼저 세우고 → 래더를 세워 출력을 끄고 → 비우고 → 다시 켠 뒤 2.5초 기다렸다 한 번 더 비우고 래더를 돌린다. 창고 칸 표를 비울 때 '꺼낼 칸·넣을 칸' 계산값도 비운다(래더가 서 있어 예전 값이 남으면 꺼내기 줄이 빈 랙에서 시작해 영영 섰다).
  · **아래 라인은 뚜껑용 원료 공급이 처리보다 빨랐다**(약 28초마다 냄 · 아래 Lid 줄 한 바퀴 25~27초) — 앞 것을 처리 중일 때 온 것은 주인 없이 가운데 분류기·저울에 섰다 → '셀2 투입 차례' 첫 단계 = '아래 Lid 줄이 빌 때까지'. 그 뒤 5분: 뚜껑 7 = 투입 7 = 조립 7.
  · 저울을 옮긴 배치에서는 평소의 '끌어들이며 꺾기'가 저울 쪽으로 흐른다 → Lid line 2의 그 단계에 저울 정방향(Y110 — 분류기 쪽으로 되밀기)을 같이 켠다.
  · **고장이 풀리는 순간**: 우회 중이던 원료가 연결 컨베이어 위에 남았다 → 두 정리 줄 끝에 '풀린 뒤: 아래 Lid 줄이 Lid branch 2를 다 쓸 때까지 → 우회 길을 쓸어 바닥 Remover로 12초' + Emitter 규칙·'셀2 투입 차례'는 정리 줄이 0단계로 돌아온 뒤에.
  · 해 봤지만 안 된 것(되돌림): 저울을 원래 자리로(우회 통과가 다시 걸린다 — 원래 자리에서는 날에 눌린 원료가 날을 넘어 Lid 투입 컨베이어로 들어가거나 떨어진다) · 가운데 분류기의 멈춤 날을 1/8 m 안쪽으로(내려가 있어도 입구를 막는다)
    · 모서리 가이드를 뒤집기 · 아래 Lid 줄이 바쁠 때 Lid branch 2 세우기(서 있는 벨트로는 분류기가 꺾어 넣지 못해 초록이 Base 줄로 갔다).
  · **이 PC는 4배속을 켜도 실제 1.3~1.9배**(다른 PC 2.2~2.5배 — `gxw_fio_speed`의 time_scale). 시간으로 맞춘 단계들이 그 PC 기준이라 여기서는 드물게 어긋나는 것으로 보인다. 시험 도중 배속 단추가 꺼져 1배로 돈 적도 있다(그러면 전부 어긋난다 — 이상하면 배속부터 읽을 것).
  · **끝내지 못한 것(이 상태로 보고함)**: ① 창고 합류부 — 팔레트가 곡선 컨베이어를 나오며 비뚤어져 끼어 창고 길 전체가 선 일이 한 번(그 뒤 9장은 통과 · 원인 못 찾음)
    ② 셀 2 팔레트 집게가 '내리기(집힌 것 있음)'에서 7분 넘게 선 일이 한 번 — 그러면 아래 Lid 줄이 안 비어 1라인 고장의 정리 줄 2걸음(아래 Lid 줄이 빌 때까지)이 60초 한도로 되풀이되고 우회가 시작을 못 한다
    ③ 그래서 **마지막 설계(풀린 뒤 쓸어내기까지 넣은 것)로 1라인 고장을 끝까지 본 것은 없다**. 2라인 고장은 그 직전 설계로 운전 도중에 켜 두 바퀴 반 통과 · 풀린 뒤 쓸어내기는 한 번 돌렸지만 그때 배속이 떨어져 결과를 못 믿는다.
- **같은 날 오후 — "이어서 고쳐"(창고 곡선 끼임 · 팔레트 집게 멈춤)**: 원인은 한 뿌리였다 — **시간으로 맞춘 단계 + 이 PC의 출렁이는 배속**.
  · 이 PC는 4배속에서 실제 1.3~1.9배로 출렁인다(Time Scale 태그) → **배속 설정을 2로**(`gxw_fio_speed {value: 2}` → 다시 열기): 실제 2.0으로 안정. 앱을 다시 켜면 배속 단추가 꺼져 1배로 도는 일이 있다 — 시험할 때 배속을 같이 잴 것(scratchpad soak.py가 45초마다 잼).
  · **설계 `time_factor`**(flowgen — 모든 N초 단계·시간 한도에 곱함 · `ui.tuned_scale` = 시간을 맞춘 때의 실제 배속 2.4): 지금 1.2(= 2.4 ÷ 2.0). gxw_design_get의 top에 보인다. PLAYBOOK '[다른 PC에서 맞춘 공장이 여기서는 드문드문 선다 — 먼저 실제 배속]'.
  · **턴테이블 정중앙 = 받는 방향의 반대쪽 끝 센서가 켜지는 순간**(`flowrules.tt_far_limit` — Load(roll)로 받으면 앞 끝 · Unload(reverse)면 뒤 끝; 그때 들어온 쪽 끝 센서가 같이 꺼진다. 30 ms 기록으로 확인).
    예전엔 가운데 센서(제품 높이에서 봄 — 팔레트가 반도 올라오기 전에 켜진다) + 0.3초라 0.2~0.5 m 못 미친 채 돌았다 → 비뚤어져 곡선·레일에 낌. `turntable_guard`가 '시간으로 마저 올리기' 단계를 끝 센서 조건으로 바꾼다(여섯 곳) —
    그 뒤 셀 2 팔레트가 Inbound table 한가운데에 서서 반듯하게 나가는 것을 연속 사진 다섯 번으로 봄.
  · **확인(2배속 · time_factor 1.2 · 끝 센서)**: 평소 8분 = 위 8·7·8 → 팔레트 8 → 창고 7 / 아래 11·11·12 → 8 → 6, 오래 선 줄 없음(두 번). 2라인 고장을 운전 도중에 켬 = 정리 22초 → 우회 두 바퀴 반(약 106초씩).
  · **아직 남은 것(이 상태로 멈춤)**: ① 고장을 푼 직후처럼 원료가 몰릴 때 **Base 가공 줄에 주인 없는 원료**가 생긴다(앞 것 처리 중에 X1을 지나 줄이 시작을 못 함 → 가공기 입구까지 가 Busy인 채 섬). 고쳐 본 두 가지는 되돌림:
    투입 컨베이어를 늘 켜기에서 빼기(다음 원료가 분류기 출구에서 막혀 Base 줄이 굶음) · '입구에 남은 원료 가공' 줄 덧붙이기(**가공기 입구 센서 X7·X65는 평소에도 꺼진 값** — 줄이 헛돌며 Start를 눌렀다).
    ② 창고 쪽은 몇 분에 한 번씩 다른 자리에서 선다(WH Table에서 남쪽으로 보낸 팔레트가 XAF에 안 닿고 다음 팔레트가 테이블 앞에서 막힘 · Table 3 → Dock 2 · Table 2 출구에서 비뚤어짐) — 끝 센서 규칙 뒤에도 한 번 봄, 원인 못 찾음.
    ③ 아래 QC 분류기 가장자리에 제품이 걸린 일 한 번 ④ **1라인 고장은 이 설정에서 끝까지 못 봄** · 2라인 고장을 푼 뒤는 ①로 위 Base 가공기가 선 것을 봄.
    ⑤ 팔레트 집는 자리: 팔레트 싣기가 창고에 막혀 제품이 셋 넘게 밀리면 둘이 붙어 바에 닿고 집게가 '내리기'에서 영영 선다(1라인이 두 라인 몫을 받는 고장 때 잘 생긴다).
- **같은 날 저녁 — 구간만 보기 · 서면 바로 끝내기**(사용자, 다른 창에서 전달: "시험을 5분씩 채우지 말고 서면 바로 끝내고 구간만", "그건 이미 앱에 이식한 AI 도구가 하는 일 — 직접 짠 스크립트로 시간 채우지 말 것"):
  · 길게 확인할 때 = **gxw_watch {strict: true, stall: 40~60}**을 이어 부른다(새 옵션 strict = 줄이 센서(켜짐·꺼짐)를 기다리며 선 것만 문제로 — 값 비교 대기 · 가공 중 아이템 '멈춤' · 헛도는 설비 어림은 0~4초 만에 헛짚었다) → 돌아오면 gxw_lost(구간·사진).
    gxw_lost는 '부품을 보는 센서'만 봐서 턴테이블 끝 센서(At front)를 기다리는 줄은 안 나온다 — 그때는 그 장치 곁을 gxw_screenshot.
  · **셀 2 QC 분류기 가장자리에 제품이 걸리던 원인(구간 재현 → 고침)**: 규칙 '저울 출구(X80)에 제품 + 푸셔 자리 비전(D43)이 4~6 → 분류기 Left'. D43은 2 m 뒤의 **앞 제품**을 보고, 분류기 왼쪽엔 설비가 없다
    → 정상 제품 둘이 가까우면 뒤 것이 바닥으로 튕겨 나갔다(D43을 5로 강제하고 gxw_burst until X80 — 그대로 날아감). 그 규칙과 셀 1의 같은 규칙(X1D · D24 → Y42)을 뺌 → 같은 조건에서 곧게 통과.
  · **창고에서 찾은 것 셋(지켜보기가 설 때마다 그 자리 사진으로)**: ① 한 팔레트를 두고 'WH Table → 북쪽'과 '→ 남쪽' 줄이 **둘 다** 시작(북쪽이 실어 간 뒤 분류 값 D700이 바뀜 → 남쪽 줄이 빈 테이블을 돌리며 XAF를 영영 기다림)
    → 남쪽 줄 둘의 시작에 `D600 = 0` ② 구역 B가 앞 팔레트를 내보내는 줄이 끝나기 전에 다음 팔레트를 올림 → 2단계 대기에 `D600 = 0 · D620 = 0`
    ③ 'Table 2·3 → Dock 2' 1단계가 0.25초만 더 올린 채 Table 2를 돌려 가장자리에서 비뚤어짐 → 끝 센서 XA0로(turntable_guard도 '줄이 가운데 센서로 시작 + 첫 단계가 시간'인 경우를 바꾸게 넓힘). 턴테이블 '자리 잡기'는 모두 0.8초.
    그 뒤 7분 동안 북쪽 18 · 남쪽 4 · 꺼내 출고 2+2까지 돌았다.
  · **1라인 고장**: 켠 채 4분 선 줄 없음 · 정리 37초 → 우회 한 바퀴 약 95초(X6C → X5F → 제 한 벌) → 도중에 풀고 200초 선 줄 없음 — 단 그때는 확인 스크립트의 걸러내기 잘못으로 창고 쪽 멈춤을 못 봤다(원료·가공·우회 쪽 단계 기록은 맞다).
  · **아직 서는 곳(멈춘 자리)**: WH Table 동쪽 입구에서 팔레트가 비뚤게 걸림(테이블을 쓰는 줄은 모두 쉬는 중이었다 — 그 전에 누가 돌렸는지 못 봄. 꺼내기 줄 D680 · 출고 줄 D640과 구역 B 사이의 차례를 볼 것).
    고장을 푼 직후 Base 가공 줄의 '주인 없는 원료'(위 ①)도 그대로다.
- 이 PC: git이 있다(인수인계서의 'git 없음'은 다른 PC 이야기). 세이브를 불러오면 장면이 `data/scenes/Twin-Cell-ASRS_1126.factoryio`로 되살아나고 설계 파일은 `Twin-Cell-ASRS_1126_282a6de0.json`(경로 해시가 다르다).
  사용자가 Factory IO에서 따로 저장한 `내 장면\Twin-Cell-ASRS_1128.factoryio`는 작업 장면과 같게 맞춰 두었다(앱은 data/scenes 것을 연다).

## 드문드문 서던 것들의 뿌리 = 시간으로 맞춘 단계 + 서로 안 보는 줄 (2026-11-29, 사용자: "이어서 봐")
이 PC는 배속 2에서도 실제 1.3~2.0배로 출렁인다(공장에 물건이 쌓일수록 떨어짐). 서는 자리를 **설 때마다 그 자리 사진·기록으로** 하나씩 잡았더니 거의 다 같은 두 뿌리였다.
도구: scratchpad의 wt.py(gxw_watch strict를 이어 부르고 서면 gxw_lost) + 그 구간만 기록(장치 변화)·연속 촬영(c2b·ibmon·whb·flog.py — 다시 만들 때는 gxw_read_devices를 0.1초마다 + gxw_burst).
- **턴테이블이 팔레트 꼬리를 문 채 되돌아가 비튼다**(연속 사진): 도크로 넘긴 직후 테이블을 놓으면 꼬리가 걸친 팔레트가 10~20° 돌아가고, 크레인은 비틀린 채 넣었다가 그대로 꺼내 도크 틀에 끼운다.
  → 'Table 3 → Dock 2'의 마지막 단계와 'WH Table → 북쪽'의 새 4단계 = **크레인이 들어 거둘 때까지(적재 줄 6단계 이상) 테이블을 돌린 채 붙잡기**(한도 30초) · 크레인 1 적재 줄의 시작은 `D600 < 3 또는 = 4`.
  Inbound table에서 남쪽으로 내보낼 때는 '0.8초 더' 앞에 **꼬리가 테이블 끝 센서(XA5·XA6 꺼짐)를 지날 때까지** 단계를 끼움(두 창고 줄).
- **'N초 + 움직이는 중 꺼짐' 조건의 N이 0.25~0.3초**(34곳 — 조립 집게 · 팔레트 집게 · 두 크레인): 배속이 떨어진 순간에는 움직임이 시작되기 전에 통과해, 집게가 옆으로 가는 도중에 내려오고 크레인이 칸에 닿기 전에 포크를 낸다 → 모두 0.6초.
  **'바에 붙이기 0.6초'**(조립 · 팔레트 집는 자리 6곳)도 제품이 바에 못 닿아 집게가 빈 자리로 내려왔다 → 1.5초(바에 대고 미는 것은 길어도 해가 없다). 어제의 '팔레트 집게가 내리기에서 선다'가 이것이었다(제품이 밀려 붙은 것이 아니었다).
- **같은 길을 서로 안 보고 쓰던 줄**: 남쪽 입고(WH Table → Table 2 → Table 3 → Dock 2)와 크레인 2 꺼내기(Dock 2 → Table 3 → Table 2 → Dispatch)는 **마주 본다** — 꺼내기가 Table 2를 돌려 둔 채 남쪽 팔레트가 들어가 비뚤게 끼었다.
  → 남쪽 줄 2단계에 `D660 = 0 또는 > 24` · 4단계에 `D660 < 16 또는 > 24` · 꺼내기 줄 시작에 `D620 = 0` · 16단계에 `D620 < 5`.
- **QC 분류기 '왼쪽으로 꺾기' 규칙이 되살아났다 — 앱 버그**: QA를 켤 때(unit_setup → `flowrules.diverter_rules`) 앱이 '설계가 안 쓰는 분류 설비'로 보고 색 규칙을 다시 넣었다(구동·반대쪽 꺾기는 쓰고 있었는데 꺾는 출력 하나만 봄).
  → `diverters`: 휠 분류기의 꺾는 쪽 = **그 옆 0.95 m에 받아 줄 컨베이어가 있는 쪽만**(없으면 규칙을 만들지 않는다) + `all_outs`, `diverter_rules`: 그 설비의 출력 가운데 하나라도 설계가 쓰면 건드리지 않는다. 남은 복사본 넷은 뺌(규칙 72 → 68).
- **Base 가공 줄의 주인 없는 원료**: 앞 것을 처리하는 동안 분류기 출구(X1·X5F)를 지난 원료. 세기 방식(들어온 수 vs 가공한 수)은 **뚜껑용 원료가 꺾일 때 출구 센서를 스쳐 헛세어져** 버렸다(줄이 없는 원료를 기다리며 Start를 붙잡고, 차례 줄의 'Base 줄이 빌 때까지'를 막음).
  지금: 투입 컨베이어(Y89·YC5)를 cont_outs에서 빼고(ui.step_only) 규칙 '접근 센서(X39·X7B)가 비었거나 줄이 4단계 미만이면 돈다' → 처리 중에 온 원료는 접근 센서 자리에 선다 · 줄의 시작 = `X1 또는 X39`(`X5F 또는 X7B`) ·
  3단계 = '접근 센서 또는 6초'(시작할 때 0.7초 굴려 센서를 지나친 경우). 어제의 d9(컨베이어를 단계에서만)가 굶던 것과 다른 점 = 평소엔 늘 돈다.
  flowgen: **'또는' 조건에 시간을 낱 갈래로 하나** 넣을 수 있다(`any[센서, N초]` — _cond · _has_time, tests/test_flowgen.py). 그런 단계에는 limit를 못 쓴다.
- **빈 팔레트 Emitter 간격이 206(장면 초)이었다**(누가 바꿨는지 모름): 팔레트를 103초(실제) 안에 두 번 부르면 안 나와 줄이 영영 섰다(고장 때 한 라인이 두 몫을 받으면 생김) → 간격 30 · 2단계 '팔레트를 가운데로'에 한도 40초(안 오면 처음으로 → 다시 부름).
  **Emitter를 팔레트가 올 때까지 켜 두는 것은 안 된다**(해 봄 — 한 장이 더 나와 빈 팔레트가 창고 길로 흘러가 Inbound table 위에서 다음 팔레트와 부딪쳤다. 가운데 센서 XA7은 제품 높이를 봐서 빈 팔레트를 못 본다).
- 고장 대체 차례 줄의 '제 둘째 원료가 투입부에': 한 벌이 0.3초 간격으로 붙어 오면 투입 센서가 둘을 하나로 본다 → `또는[센서, 고장 풀림, 4초]`.
- **Table 2에 올려놓은 팔레트가 주인 없이 남았다**(기록 + 연속 사진으로 잡음 — 창고에서 '팔레트가 돌아가 낀다'의 큰 뿌리): 남쪽 줄이 팔레트를 Table 2에 올리고 끝나는 **그 스캔에** 크레인 2 꺼내기가 시작하면
  'Table 2·3 → Dock 2' 줄이 시작을 못 한다(꺼내기 중이라) → 꺼내기 줄이 그 팔레트를 제 것인 줄 알고 출고로 보내고(Table 3 → Table 2 단계가 0.6초 만에 끝남), 정작 꺼낸 팔레트는 Table 3에 남아 다음 팔레트의 도착 센서를 미리 켠다 → 줄줄이 어긋나 비틀림.
  → Table 2에 팔레트가 있으면(XA2·XA0) 그 길로 들어오는 줄(남쪽 2단계 · 남쪽 출고 2단계 · 크레인 1 꺼내기 14단계)은 기다리고 크레인 2 꺼내기는 시작하지 않는다 ·
  'Table 2·3 → Dock 2' 줄은 WH Table 출력을 안 쓰고(이미 Table 2 위) 구역 B(`D580 < 3`)를 기다리지 않는다(서로 기다려 굳지 않게) · 크레인 1 꺼내기는 15단계부터만 본다.
  넣은 뒤 9분 동안 크레인 2 적재가 3~5건에서 **9건**으로(그 전엔 팔레트가 조용히 출고로 새고 있었다). **줄이 '끝나는 스캔'과 다음 줄이 '시작하는 스캔' 사이에 다른 줄이 끼어드는지 볼 것 — 넘겨주는 자리의 센서(XA2)를 다른 줄들의 조건에 넣는다.**
- **확인(배속 설정 2 · 실제 1.3~2.0)**: Table 2 고침 뒤 평소 운전 9분 · 6분 선 줄 없음(두 번). 그 앞 설계로는 2라인 고장(정리 21초 → 우회 두 바퀴 → 풀고 170초) · 1라인 고장(정리 26초 → 우회 세 바퀴 → 풀고 150초)이 선 줄 없이 돌았다.
  **Table 2 고침 뒤의 2라인 고장은 두 번 다 3~4분쯤에 다른 자리에서 섰다 — 아직 '다 됐다'가 아니다**:
  ① 위 셀의 뚜껑 하나가 가공기 → 조립 뚜껑 자리 사이에서 사라져(사진에 없음) 위 조립이 뚜껑을 영영 기다림(Lid line 12단계에 한도가 없다) — 다시 돌린 때는 안 나옴, 원인 못 봄
  ② 창고 입구 직선(Inbound approach, WH Table 0.7 m 앞)에서 제품 실린 팔레트가 15°쯤 돌아가 걸림 — RFID 멈춤 자리에서는 반듯했다(연속 사진 8번). 그 뒤(중간 센서 X2C → 접근 X2D) 구간은 못 봄.
  **확인 전**: Table 2 고침 뒤의 1라인 고장 · 화면에서 스위치를 손으로 돌린 것 · 두 라인 동시 고장 · 30분 넘는 연속 운전.
- **11-29 오후(사용자: "이어서 잡아")** — 설 때마다 그 구간만 기록·사진으로:
  · **움직임 대기를 신호로**: 'N초 + 움직이는 중 꺼짐' 33곳을 두 단계로 나눔 — ① 움직이는 중이 켜질 때까지(또는 1.5초) ② 꺼질 때까지(scratchpad d29·d30, `flowrules.shift_steps`로 단계 번호를 보는 곳을 밀었다; 단계 384 → 417).
    0.6초로 늘리기만 해서는 Factory IO가 느려진 순간 또 통과했다(셀 1 팔레트 집게가 X를 안 낸 채 빈 팔레트 위로 내려옴).
  · **조립 뚜껑 자리 센서(X15·X73)가 치우쳐 온 뚜껑을 못 본다**(사진: 뚜껑이 벨트 안쪽 가장자리에 서 있는데 센서 꺼짐 → 조립이 영영 기다림) → 뚜껑을 보낸 줄(두 Lid 줄 · 넘어온 뚜껑 줄)이 '센서 또는 8초' 뒤 '뚜껑 도착 알림' 1초 단계를 두고, 조립 줄은 '센서 또는 그 단계'로 넘어간다.
  · **조립이 바쁠 때 온 베이스를 조립 줄이 놓쳤다**(조립 자리 센서가 0.3초만 켜짐): Base 가공은 조립이 쉬거나 제품을 내보내는 단계(21) 이상일 때만 시작 + 가공 뒤 '조립이 이 베이스를 받을 때까지'(조립 단계 > 0 또는 8초).
  · 연달은 두 단계가 같은 센서 켜짐을 기다리던 곳 셋(Lid 반송 센서 X2B·X7A) — 짧게 한 번 켜지면 뒤 단계가 영영 기다림 → 뒤 단계는 '센서 또는 0.5초'. QC 분류기 출구(X20·X83) = '센서 또는 6초'.
  · 고장 대체 차례 줄의 '살아 있는 라인 제 한 벌'을 하나씩 띄워 내보냄(둘을 같이 켜면 붙어 나와 분류기가 못 가름).
  · **이 PC에서는 배속 1로**(설정 `fio_speed` 1 · 설계 `time_factor` 2.4): 2배속에서는 Factory IO가 실제 1.3~2.0으로 출렁이고, 신호가 늦게 와 턴테이블이 늦게 서서 팔레트가 Table 2에서 넘치고(사진) 짧은 센서 신호를 놓쳤다. 1배속은 실제 1.0으로 안정.
  · **확인(1배속)**: 평소 9분 반 선 줄 없음 · 1라인 고장 400초(정리 98초 → 우회 두 바퀴 약 157초씩) → 풀고 170초 선 줄 없음 · 2라인 고장 두 번 —
    한 번은 150초 만에 크레인 1 꺼내기 팔레트가 WH Table → Table 2 연결 컨베이어에서 비뚤게 걸림(원인 못 봄 — 같은 구간을 촬영하며 두 번 더 지났을 때는 깨끗), 한 번은 420초 선 줄 없음.
    그 뒤 평소 운전에서 **셀 2 팔레트 집게가 X·Z 명령에 아예 안 움직이는 상태**가 한 번(gxw_try로 직접 켜도 Moving 신호 없음 → 장면 리셋 뒤엔 정상) · 박스(Purchase) 줄이 20분 서 있다 스스로 풀린 일 한 번 — 둘 다 원인 못 봄.
- **11-29 저녁 — 창고 비틀림의 마지막 뿌리 = 쉬는 자세로 되돌아가는 턴테이블에 밀어 넣기**(사진: 구역 B 팔레트가 WH Table 동쪽 입구에 비뚤게 걸림, 그때 X4D 켜짐·X31 꺼짐):
  다른 줄(북쪽·남쪽·꺼내기)이 WH Table을 돌려 쓰고 끝내면 테이블이 쉬는 자세로 되돌아가는 동안 구역 B가 들여보냈다(기다리는 조건은 '그 줄들이 끝났다'뿐).
  → **앱의 기본 규칙** `flowrules.turntable_guard` ⓪-2: 돌리지 않은 턴테이블로 받기 시작하는 단계 앞의 기다림 단계에 그 턴테이블의 limitSwitch0(쉬는 자세)을 더한다(tests/test_flowrules.py). Twin-Cell에서 7곳(WH Table 2·3 · Inbound table).
  구역 B 2단계에는 손으로 X4D · X31 꺼짐도. 앱을 다시 켠 뒤 설계를 한 번 저장시켜(ui.tt_rest_guard) enforce가 입히게 했다.
  **확인(1배속, 재시작 없이 이어서 29분)**: 평소 150초 → 2라인 고장 820초 → 풀고 180초 → 1라인 고장 400초 → 풀고 180초 — 선 줄 없음(150초 기준), 크레인 1 적재 12 · 크레인 2 적재 7 · 꺼내 출고 6+6.
  끝에 일곱 곳 사진: 걸리거나 비뚤어진 팔레트 없음. 셀 2 QC 둘레 바닥에 부품 하나가 떨어져 있는 것처럼 보인다(줄은 안 섬 — 확인 전).
- **저울 자리 되돌림**(11-29 저녁, 사용자: 저울이 혼자 튀어나온 화면 — "이따구로 컨베이어 삐뚤게 할 이유 없으니까 다시 정렬해"): Link scale 20.375 → **20.25**(기본 장면 Sorting by Weight와 같은 놓임새 = 벨트 축에서 오른쪽 0.125 — 화면에서는 줄이 곧다) · 옆 가이드 20.625 → 20.5.
  예전에 '아래 → 위 우회 원료가 저울 틀에 걸린다'며 옮겼던 것 — **설비를 삐뚤게 놓아 문제를 피하지 말 것.** 그 걸림이 다시 나오면 래더(꺾는 시간·순서)로 풀 것. 되돌린 뒤 우회 통과는 아직 다시 안 봄.
- 교훈: **시간으로 넘어가는 단계는 그 PC의 실제 배속이 출렁이면 드물게 어긋난다 — 되돌림 신호·끝 센서로 바꾸거나, 해가 없는 쪽으로 넉넉히.** 같은 설비를 쓰는 줄은 마주 보는지부터(gxw_shared).
  사용자가 저장한 `내 장면\Twin-Cell-ASRS_1129.factoryio`(11-28 15:48)는 작업 장면과 설비가 같았다(그 뒤 작업 장면은 팔레트 Emitter 간격만 바뀜).

## 고장 우회 = 라인마다 따로 · 평소 간격 한 벌 · 색/순서로 뚜껑·베이스 (2026-11-29 밤)
사용자: "고장우회는 기본 공장 공정을 유지한 채 고장모드로 별도로 움직이는 추가적인 레더로", "1번라인 고장일 때랑 2번라인 고장일 때 레더를 별개로 둬서 서로 섞이지 않게",
"고장우회로 넘어간 턴은 끝까지 마무리하고 다음 턴부터 정상 라인으로", "같은 라인이면 정상 emit 간격이랑 똑같이", "green lid, blue base", "metal도 base lid 분류", "기존에 잘되는거 수정하지 말고 새로운 우회 레더 작성 · 지우지 말고 보존하고 발전시키라고".
- **모드 비트**(flowgen `modes` — M90x, 앞에 정한 모드를 뒤에서 쓸 수 있다 · tests): M900 = 1라인 모드(고장 신호 · 시연 스위치 XBC · 정리/우회/넘어온 뚜껑 줄이 0이 아님) ·
  M901 = 2라인 모드(M900이 아닐 때만) · M902 = 1라인 모드에서 Lid line 2가 돌아도 되는 때 · M903 = 2라인 모드에서 위 IN Route 번갈이가 돌아도 되는 때. 우회 줄이 0단계로 돌아올 때까지 모드가 남아 **넘어간 한 벌은 끝까지 마무리**된다.
- 강제(시연 스위치 강제 등)가 설계를 넣을 때마다 풀리던 것 → `_swap_program`이 강제도 넘긴다.
- **2라인 고장**(줄 '고장 대체 · 2라인 고장 → 1라인 CNC로'): 2라인 한 벌(초록 YBE → 파랑 Y99)을 평소 간격으로 → Lid branch 2 거꾸로 → 가운데 분류기가 하나씩 끌어 연결(거꾸로)로(둘째는 Lid branch 2 끝에서 잠깐 대기) →
  위 IN Route에서 **색으로**: 연결 입구 비전 D56 = 초록이면 줄 '2라인 — 넘긴 초록을 위 분류기에서 Lid 쪽으로'(멈춤 날 Y119 + Right Y23 → X3), 파랑은 곧게 Base(X1) →
  위 Lid 줄이 빌 때까지 → 1라인 제 한 벌(금속 둘, 평소 IN Route 번갈이가 뚜껑/베이스로 나눔). 넘기는 동안 연결·저울(거꾸로)·IN Route 구동은 규칙으로 늘 돈다.
- **1라인 고장 — 새 판**(줄 '고장 대체 · 1라인 고장 → 2라인 CNC로(새 판 …)' D2160 + 넘어온 뚜껑 줄 '1라인 새 판 — …' D2180): 1라인 한 벌(금속 둘 — Y21 → Y6B, 평소 간격) → IN Route Left로 연결(앞으로) →
  **순서로 나눔**: 첫 것이 저울에 넘어가면(D56 지남) 연결을 세워 둘째를 붙잡고 가운데 분류기 Left+구동 → Lid CNC 2 투입(X6C) / 둘째는 멈춤 날 Y118 세워 통과 → Lid branch 2 거꾸로 → 아래 분류기 → Base CNC 2 투입(X5F)
  → 넘어온 뚜껑이 Lid CNC 2에서 끝날 때까지 → 2라인 제 한 벌. **예전 판(줄 '… [예전 판 — 쉬게 둠]')은 지우지 않았다** — 시작 조건에 `D2160 = 999`(결코 안 맞음)를 덧붙여 쉬게 둠.
  새 판에 맞춘 것은 모두 덧붙이기(새 레지스터가 0이면 예전과 같다): M900에 D2160·D2180 ≠ 0 · M902에 '둘째가 Lid branch 2를 거꾸로 쓰는 9~10단계가 아닐 때' · Y22 규칙에 2~10단계 · 연결/저울 규칙 둘 · 정리 줄 5단계에 D2160·D2180 = 0.
  확인(신호, 1배속 아님 — 4배속 설정): 1바퀴 약 60초 · 두 바퀴 모두 첫 금속 → Lid CNC 2 · 둘째 → Base CNC 2 → 셀2 조립 금속+금속 OK, 셀2 제 한 벌 파랑+초록 OK · **둘째가 넘어가는 도중 고장을 풀어도** 그 한 벌이 끝까지 가 금속+금속 OK, 그 뒤 우회 줄 0.
  2라인 고장: 셀1 조립 6번 모두 OK(금속+금속 3 · 파랑+초록 3), 넘기는 도중 풀기도 OK.
  **확인 전**: 두 라인 동시 고장 · 화면에서 스위치를 손으로 · 30분 넘게.
- **고장 → 정상 전환에서 짝이 어긋나던 것 셋(같은 날 밤, 다른 세션·사용자가 사진으로 짚음 — 전환 시험 sw1~sw5로 하나씩)**:
  ① 우회가 끝난 직후 셀2 투입이 Lid 2 줄이 아직 넘어온 차례의 뚜껑을 가공하는 중에 초록을 내 → 갈 곳 없는 초록이 가운데 분류기에 걸리고 그 짝 파랑이 뚜껑 없이 감 → '셀2 투입 차례' 시작에 D280 = 0.
  ② 넘어온 뚜껑이 Lid CNC 2에 있는 동안 Lid line 2가 같이 시작해 남의 원료를 제 것으로 셈 → Lid line 2·셀2 투입 시작에 D2180 = 0 · D1940 = 0.
  ③ **고장 때 한 벌보다 원료가 더 넘어가던 진짜 원인**: '셀1 투입 차례'가 고장 순간 한 바퀴 중간이면(시작 조건만 M900으로 막혀 있었다) 고장 중에도 원료를 더 냈다 → 내보내기 앞 단계(1·3단계)에 'M900 꺼짐'(셀2 투입 1단계엔 'M901 꺼짐') — 평소엔 늘 참.
  같이: 1라인 정리 모으기 5 → 8초 · 바닥 Remover 쓸어내기 8 → 16초. QC: '셀1/셀2 QC — 뚜껑 없는 베이스 밀어내기'(비전 3·6·9면 팔레트 줄이 바빠도 밂, 예전 푸셔 줄 30·40을 본뜬 새 줄 — 예전 줄은 그대로).
  확인(sw5, 리셋 뒤 깨끗한 공장): 평소 60초 → 1라인 고장 → 둘째가 넘어가는 중에 풀기 → 정상 — 고장 중 추가 원료 없음 · 넘긴 한 벌 금속+금속 OK · 그 뒤 짝 모두 OK. **고장 시험 사이에는 리셋할 것**(남은 원료가 다음 시험을 흐린다).
  2라인 쪽도 같은 날 전환 시험(sw6~sw8): ④ 우회 2단계가 '셀1 투입 차례 ≥ 6'이면 넘어가 셀1 제 한 벌이 아직 줄에 닿기 전에 우회가 원료를 내 — 10·11단계('둘 다 위 셀에')가 셀1 제 원료로 맞춰져 건너뛰고 넘긴 파랑이 IN Route 곁에 남음 →
  두 우회의 대기 단계를 '상대 셀 투입 차례 = 0 · Lid/Base 줄 빔'으로(1라인 새 판 1단계도 D2040 = 0 · D220 = 0). ⑤ 2라인 고장 순간 셀1이 낸 한 벌이 둘 다 Base로 — M903(2라인 모드에서 위 IN Route 번갈이 허용)이 D2020 < 2였다 → < 3(우회가 2단계에서 기다리는 동안도 번갈이).
  확인: sw8(2라인: 평소 → 고장 → 넘기는 중 풀기 → 정상) 짝 8개 모두 OK · sw9(1라인 다시) 짝 모두 OK. 다른 세션이 QC에 '짝이 틀린 제품 밀어내기' 줄(lines.46·47)을 더했다(뚜껑 비전 0은 '모름'으로 안 밂).
- **앱을 다시 켜고 QA를 켜면 검증한 조립 줄이 표준으로 덮어써졌다(2026-11-30 00:23)**: `qa_start` → `design_units_apply`(flowrules.unit_setup)가 조립 두 줄(21단계 · 뚜껑 쥠 확인 · 베이스 표시 래치)을 앱 표준 16단계로 바꿔 두 셀이 '놓기'(X12 꺼짐)에서 100초 넘게 섰다 →
  되돌리고(lines.6·9 = 21단계 + start_when [X1B/X79 켜짐, D2200/D2220 = 1]) **설계 `ui.keep_units` = true면 qa_start가 표준 맞추기를 건너뛴다**(app.py). 손으로 다듬어 검증한 설계에는 이 표시를 둘 것.
  같은 밤 앱 고침: **프로그램을 바꿔 끼울 때 펄스 기억(prev_edge — 명령 자리로 매겨져 못 넘김)이 비어 켜져 있던 LDP가 한 번 헛 펄스**(끝 지점 LDP → 완료 횟수 INC) → `plc.quiet_edges`(_swap_program이 켬, tests/test_quiet_edges.py).
  Lid line 2 13단계(그리고 넘어온 뚜껑 줄 43의 8단계) 'Lid CNC 2 → Lid return detected 2'가 X7A만 기다려, 뚜껑이 가공 끝 단계에 X7A를 지나가 버리면 영영 섰다(두 뚜껑이 분류기 입구에 겹침) → 'X7A 또는 4초'.
  '메탈 lid base 분배' 세션: QC 푸셔 타이밍(비전 → 푸셔 거리) · 짝 틀린 제품 밀어내기(lines.46·47) · 베이스 표시 줄(lines.44·45) · Base 가공은 조립이 쉬거나 내보내는 중일 때만(본 흐름·lines.0 4단계).

## 앱: 이어 하기 · QA 자동 이어 열기 · AI 해설 창 · 이름 (2026-11-30)
사용자: "앱에 멋대로 돌리는 거 없애고 세이브 파일 불러오거나 앱 껐다 키면 마지막에 하던 거 그대로 이어서", "qa 중이던 세이브·프로젝트는 곧바로 qa 세션으로",
"AI 해설 부분 위로 올려서 qa 대화창 넓게", "앱 이름은 gxw projector다".
- **QA를 켤 때 앱이 설계를 바꾸지 않는다**: 설정 `qa_auto_setup`(기본 False)일 때만 `qa_start`가 표준 맞추기(design_units_apply) · `qa_feed_setup` · `qa_feed(False)`를 한다. 설계 `ui.keep_units`도 그대로 지킨다.
  (00:22에 앱이 검증한 조립 두 줄을 표준 16단계로 덮어써 두 셀이 '놓기'에서 섰다.)
- **PLC 상태 이어 하기**: `Api._plc_keep_start`(2초마다 `data/plc_state/<매핑>.json` — running · 비트 · 워드 · 타이머 · 강제 · Factory IO pid) → `open_project`가 `_plc_resume`
  (Factory IO가 **같은 프로세스**로 켜져 있고 세이브 불러오기 중이 아닐 때만 되살림, `quiet_edges`로 헛 펄스 막음) → 돌던 중이면 RUN, 앱이 일시정지했으면 풂.
  끌 때(shutdown) 연결돼 돌던 중이면 Factory IO를 일시정지(Pause 태그)하고 저장 — 앱이 꺼진 동안 원료가 센서를 지나 놓치던 것. 실제로 껐다 켜서 같은 pid로 이어 돎을 확인.
- **QA 자동 이어 열기**(app.js `qaWasOn`·`qaResume`, worksave.js `workAfterRefresh`): 프로젝트의 localStorage `gx_qaon_<경로>` = "1"이거나 **단계 막대가 ④ AI와 QA**(`gx_flow_<경로>`.step = 4)면
  앱을 켤 때(onReady 0.8초 뒤) · 세이브를 불러온 뒤(Factory IO 새로 고침이 끝나면) QA 세션을 연다. 켜자마자 연결 전이라 실패하면 4초 간격으로 세 번 더.
  **시작이 실패한 것은 'QA를 끝냄'으로 적지 않는다**(`qaEnd(false)` — 예전엔 한 번 실패하면 다음부터 영영 안 열렸다). 세이브의 ui에 이 두 열쇠가 같이 들어간다(경로가 든 localStorage).
  실제 앱에서 창을 다시 읽어 저절로 열리는 것 확인.
- **AI 해설 창 = 단계 막대 높이부터**(app.css `body.tp-up` · app.js 끝 `tpLift`): 해설 창이 열려 있으면 `position: fixed`로 단계 막대 위끝 ~ 상태 막대 위까지(오른쪽 세로 한 칸),
  단계 막대·안내 줄·문서 탭·main은 그만큼 오른쪽을 비운다(`--tp-w` = clamp(260px, --tutor-w, 80vw)). QA 중에는 제목 줄 = QA 상태 줄 하나('AI 해설' 글·가−·가+·넓게 숨김, 상태·[처음부터 다시]·[다시 붙이기]·[끝내기]·×).
  실제 앱 화면으로 확인.
- **이름 GXW Ladder → GXW Projector**(파일 20개 글자 바꿈 — 창 제목·README·프롬프트·run.bat·start.vbs·바로 가기 이름 등). 열쇠 저장소 서비스 `gxw-ladder`와 패키지 `gxw_ladder`는 그대로(바꾸면 저장한 키·가져오기가 깨진다).
- **AI 팀 모드**(별도 세션이 만든 브랜치 `claude/ai-team-c3ab3b` → main에 합침): `aiteam.py` · `web/aiteam.js` — 지휘 1 + 작업 팀원 N · 팀원끼리 메시지 · 공장 조작 권한은 한 명 · 설계 잠금 · 줄 통째 set 거절 · 점검표(must_keep)로 빠진 고침 알림.
  QA 입력칸 위 [AI 팀]. **가짜 AI 시험 11개만 통과 — 실제 AI로는 아직 안 돌림.**
- `tools/must_keep.py` — **고친 것이 빠지지 않았는지 점검표**(줄 이름 + 조건 문자열 · 모드 비트 · keep_units · hold_sets 등, 빠지면 exit 1). 설계를 넣거나 되돌린 뒤 늘 돌린다.
  세션마다 고칠 때 그 항목을 더한다(오늘 끝 42개쯤). 사용자: "왜 전에 둔 조건이 빠지는데", "왜 멋대로 이전으로 쳐 돌리는데" — **예전 세이브·스냅숏에서 줄을 통째로 되살리지 말 것**(그 뒤의 고침이 사라진다).

## 공장(Twin-Cell) — 11-30 새벽에 고친 것 (여러 세션이 나눠서)
세션 넷이 같이 일했다: 이 세션(지휘) · '컨베이어 정렬'(턴테이블·장면·센서) · '롤러 멈춤 현상'(창고 입고 구역) · '메탈 lid base 분배'(조립·QC). **같은 설계를 동시에 고쳐 서로의 고침을 덮은 일이 여러 번** — 고치기 전에 지금 파일을 다시 읽고, 고친 뒤 must_keep.
- **턴테이블은 다 돈 뒤 0.6초 자리 잡고 굴린다 · 꼬리가 떠난 뒤 놓는다** — WH Table(북·남·구역 B·크레인 1 꺼내기), Table 2·3 모든 줄에 같은 규칙. 비틀림 여러 건이 '돌자마자 굴림'이었다.
  WH Table에서 Table 2로 굴리는 단계는 모두 Table 2가 쉬는 자세(X9E)일 때만(크레인 1 꺼내기가 Table 2를 돌려 둔 채 남쪽이 굴려 부딪힘).
- **팔레트 간격 = 센서로**(사용자: "부딪히게 하지 말고 최소한의 거리", "센서를 쓰라고 초로 대충 넘어가지 말고"):
  접근 롤러 Y4E · RFID 앞 롤러 Y4B를 cont_outs(늘 돎)에서 빼고 ui.step_only에, 규칙 'X2D 비면 Y4E' · 'X21 비면 Y4B'만 — 뒤 팔레트는 그 센서에서 서서 앞 팔레트와 2~4 m 떨어진다.
  구역 B 4단계 = 앞 팔레트 꼬리가 X2D를 지나면 끝, 5단계는 Inlet·Table만(Y4E 안 씀). 구역 B 시작 = X2C 또는 X2D · 구역 A 9단계 = 팔레트가 X2C를 떠나면 · 구역 A 4단계 = 구역 B ≥ 2.
  **늘 도는 컨베이어 위에서 뒤 팔레트가 앞 팔레트에 닿을 때까지 밀려 오는 것이 '붙음'의 뿌리** — 간격이 필요한 곳은 '센서 비면 돎' 규칙으로.
- **구역 A 뒤따르기**(죽어 있던 lines.12를 바꿈): 앞 팔레트가 RFID 멈춤(구역 A ≥ 3)에 있으면 다음 팔레트를 합류 곡선으로 들여 X21까지 · 구역 A 시작 = X92 · XAE(합류 Block detected) · X21 · X47 가운데 하나
  (팔레트가 X92를 지나 곡선 앞에 서면 구역 A가 영영 시작 안 하던 것).
- **Inbound table은 먼저 온 쪽 먼저**: 셀2 창고 줄 1단계 = 팔레트가 우회로를 따라 내려오는 동안(지금은 20초 — **우회로 끝 센서 XC1로 바꾸는 중**, 아래 남은 것) Inbound table을 잡지 않음 · 셀1은 셀2가 테이블을 돌리기 전(D440 < 3)이면 진행.
  셀2가 셀1 팔레트가 테이블 가장자리에 걸친 채 테이블을 돌리게 했던 'D380 ≥ 9'는 되돌림(D380 = 0).
- **뚜껑 자리 센서가 비뚤게 선 뚜껑을 못 볼 때의 교착**: 두 Lid 줄 끝 = '센서 또는 8초' + 덧붙인 '뚜껑 도착 알림' 1초 단계 · 조립 4단계 = '센서 또는 그 알림 단계'(D260 = 13 · D280 = 16).
  앱(enforce)이 조립 벨트 규칙(조립 중에도 돎)을 다시 붙여 두어 Y3B·YB3는 ui.step_only.
- '메탈 lid base 분배' 세션: 베이스 표시 래치 · 뚜껑 집기 확인(뚜껑 자리가 비어야) · 셀2 QC 푸셔는 벨트를 세운 채 두 번(벨트 규칙도 푸셔 줄을 기다림) ·
  조립 벨트는 조립이 쉴 때만. 빈 팔레트 막기(비전)는 실린 팔레트를 못 읽어 되돌림 — 집게 쪽 신호로 다시 넣을 것.
- 장면: Factory IO가 연 `내 장면\Twin-Cell-ASRS_1129`와 앱의 `data/scenes/_1126`은 설비 677개가 같았다. 우회로 끝 센서 XC1('B pallet bypass | South 3 end', 49.0, 14.0)을 `_1126`에 넣었다(다시 열기 전).
- 이 PC: 배속 설정 4 · 실제 1.3~1.9배 · 설계 time_factor 1.5.
- 세션별 오늘 기록(요약):
  · '컨베이어 정렬': 1라인 우회 새 판(lines 42/43) · 전환 고침(고장 모드에 투입 안 함 · 상대 셀 투입 0일 때만 우회 시작 · M903 < 3 · 정리 8초/16초) — 두 고장 전환 시험 8/8 · 7/7 짝 맞음 ·
    plc.quiet_edges · ui.keep_units · 크레인 움직임 시작 대기 3초 · 모든 턴테이블 0.6초 자리 잡기 · Table 2로 굴리는 것은 X9E · 셀2 창고 3단계·Lid line 2단계·Table 2→3 5단계에 한도.
    자기 실수: 셀2 창고 '< 2' 같은 스캔 경주 · Dispatch 기준을 바꿔 Table 2가 돌아 있는데 받음 · 'lines' 통째 적용으로 line 40 덮음(모두 고침). Factory IO 화면을 사용자가 붙잡고 있으면 카메라 돌리기가 안 먹는다.
  · '롤러 멈춤 현상'(창고): 크레인 꺼내기는 도크가 빌 때만 · 크레인 1 꺼내기 통째 대기 둘 뺌 · 셀2 창고 Inbound table '쉬는 자세 + 0.6초' · 구역 A 뒤따르기.
    실수: 구역 A 4단계 'D580 ≥ 3'이 팔레트를 붙여 보냄(되돌림). 사실: 구역 A는 매 바퀴 9~21초 공급을 기다린다(병목은 셀 창고/Inbound table).
  · '메탈 lid base 분배'(조립·QC·팔레트): 2라인 우회 색(초록 → 뚜껑 · 파랑 → 베이스) · 조립은 '베이스 표시'(lines 44/45)가 있어야 시작 · 뚜껑 집기 확인 = 집게 감지 + 뚜껑 자리 빔 ·
    조립 18단계 나눔(바 0.3초 올린 뒤 내림 — 다음 베이스가 자리에 섬) · QC 푸셔(셀1 0.35초 · 셀2 벨트 세우고 두 번 · 낱/원료만(1·3·4·6·7·9) · 짝 틀린 것 lines 46/47 · 비전이 1초 넘게 남으면 다시 밂) ·
    팔레트: 들고 있음 = 집게 감지 그리고 집는 자리 빔 · 빈 팔레트 막기(집게 쪽) 넣음. 사실: 셀2 비전은 푸셔 자리, 셀1은 0.9 m 앞 · 벨트 약 1 m/s · **도는 줄에 단계를 끼우면 깨진다(쉴 때만)**.
- **AI 팀 = 기존 기록 창 안에서**(2026-11-30, 사용자: "별도의 창을 두지 말고 기존의 피드백 상태창 안에서 멀티세션으로"): aiteam.js — 팀 전용 기록 창(#teamLog)·큰 팀원 카드를 없애고, 팀의 말(누가 → 누구)은 `#qaAgentLog`에 이어 쌓는다(`.al.tl`),
  기록 창 위 `#teamBox`는 한 줄 띠(팀원 칩 `.tm-chip`: 상태 점/도는 표시 · 이름 · 조작 · 지금 하는 일 · ■ 멈춤, 누르면 그 팀원에게). 상황판·AI 한 명 기록도 그대로 보인다. 미리보기에서 가짜 api로 모양 확인 — **실제 AI 팀으로는 확인 전.**

## 조립·팔레트 지켜보기 — 빈 팔레트 막기 · 셀2 뚜껑 사라짐 (2026-11-30 오전, 설계는 안 바꿈)
읽기만 함(gxw_read_devices 0.1초마다 장치 변화 기록 약 27분, 그사이 창고 세션의 리셋 3번 — 리셋으로 끊긴 바퀴는 빼고 이어서 셈).
- **빈 팔레트 막기**(팔레트 싣기 12단계 '집게 감지 그리고 집는 자리 빔', 한도 2초): 셀1 18번 · 셀2 14번 확인을 지나 팔레트로 — 모두 집게 감지 = 1 · 집는 자리 = 0, **걸려서 처음으로 돌아간 일 0번**(헛걸림 없음, 빈손으로 보낸 것 없음).
  끝까지 간 팔레트 싣기 바퀴: 셀1 17 · 셀2 13.
- **셀2 뚜껑 사라짐은 다시 안 나왔다**: 셀2 조립 18바퀴(셀1 21바퀴) 모두 끝까지 — 11단계(들고 있나 확인)에서 걸린 일 0, 집게 감지(X70·X12)가 들기~내리기(11~13단계) 사이에 꺼진 일 0.
  재현이 안 되어 원인을 직접 못 봤으므로 설계는 그대로 둠(지휘 세션 지시). 연속 촬영은 카메라를 다른 쪽(사용자·앱)이 계속 움직여 쓸 수 없었다 — 고정 카메라가 필요하면 그때 화면을 쓰는 사람이 없을 때.
  참고: 뚜껑 자리 센서 X73은 뚜껑이 온 뒤 0.4초 만에 꺼지기도 한다(바에 붙이기 전) → 11단계의 'X73 꺼짐'은 늘 이미 참이라 실제 확인은 '집게 감지'뿐이다.
- **멈춘 것(내 줄 밖)**: 두 팔레트 줄이 16단계(창고 줄이 빌 때까지)에서 약 5분 — 셀 창고 줄 D380(셀1)이 1단계에서 306초, D440(셀2)도 그대로 서 있었다(그 뒤 리셋). 셀2는 한때 원료가 안 와(Lid line 2가 2단계에서 대기) 조립·팔레트가 쉬었다.
- 선 줄 없이 돈 구간: 리셋 뒤 약 6분 반(셀1 조립·팔레트 각 8~10바퀴, 셀2는 그 가운데 4분 동안 5바퀴 뒤 원료 없음) · 다음 기록 처음 3분 반(두 셀 조립·팔레트 각 5~6바퀴) → 그 뒤 창고 줄에서 막힘.

## 창고 — 11-30 오전 (창고 세션, 지휘 지시 A·B·D)
이 PC: 배속 설정 4 · 실제 2.0~2.6배 · 설계 time_factor 1.0(지휘가 맞춤). 설계 파일 `data/specs/Twin-Cell-ASRS_1126_babf7ed0.json`(must_keep.py도 이 이름으로 고침).
- **A 합류 곡선 앞**: 규칙 'X92 꺼짐 → YE7'(합류 컨베이어가 늘 돎)을 뺐다 — 지휘가 YE7을 step_only로 옮겼지만 이 규칙이 남아 곡선이 서 있어도 팔레트를 곡선 앞에 밀어 붙였다.
  두 셀 창고 줄의 마지막 단계 = '0.8초' → 'XAE 켜짐까지'(팔레트는 합류 컨베이어 가운데에서 서고, 곡선으로는 구역 A 1단계·뒤따르기 줄만 한 장씩 들인다).
- **구역 A → B 넘김(A의 충돌 길)**: X2C(Inbound midpoint)는 컨베이어 옆에서 축 방향으로 보는 센서라 **팔레트를 못 보고 지나가는 일이 있다**(기록으로 확인 — X2C가 한 번도 안 켜졌는데 팔레트는 늘 도는 Y4D를 타고 X2D까지 가 구역 B가 크레인 1에 넣었고, 구역 A는 8단계에서 X2C를 영영 기다렸다).
  → 구역 A 8단계 = 'X2C 또는 X2D' · 4단계(다음 팔레트 내보내기) = '구역 B < 1 또는 ≥ 4(테이블에 싣는 중) 그리고 X2C·X2D 모두 빔'(예전 '≥ 2'는 X2D에서 기다리는 팔레트에 다음 팔레트를 붙여 보낼 수 있었다).
- **B 크레인 들기·내려놓기**: 크레인 2 적재 5·10단계 · 크레인 2 꺼내기 4·9단계 · 크레인 1 꺼내기 10단계가 '1.0초'뿐이었다(크레인 1 적재는 Moving Z 신호) → '1.0초 그리고 Moving Z(X94/X26) 꺼짐'(단계 수 그대로).
  Dock 2 옆에 떨어진 팔레트가 이것 때문인지는 **연속 촬영으로 못 봤다**(덜 내려간 채 포크를 거두는 길을 막은 것 — 고친 뒤 8분 동안 Dock 2 둘레 바닥에 새로 떨어진 것 없음, 사진).
- **D 턴테이블 점검**(scratchpad ttaudit.py): 모든 창고 줄에서 굴리기 전 돌림 Limit 확인 · 꼬리가 떠난 뒤 되돌림이 센서(앞 단계에서 확인하고 돌림을 붙잡은 채)로 지켜지고 있었다 — 시간으로만 지키는 곳은 없었다.
  WH Table 가장자리에 30° 걸린 팔레트는 재현 전(그 무렵 구역 A 곡선·직선에서 20~30° 돌아간 팔레트를 두 번 사진으로 봄 — 들어올 때 이미 돌아 있던 것으로 보인다).
- **확인**: 위 고침을 다 넣고 gxw_start → **8분 동안 45초 넘게 선 줄 없음**(strict) — 크레인 1 적재 13 · 크레인 2 적재 8 · 북쪽 13 · 남쪽 12 · 크레인 1·2 꺼내기 출고 5·5 · Lid 줄 12·14 · Purchase 20.
- **사고(되돌림)**: gxw_design_apply의 `{op: remove, path: "rules", index: N}`가 **규칙 76개 전체를 지웠다**(index는 무시된다) — 1~2분 안에 백업에서 75개로 되살림. 리스트에서 하나만 뺄 때는 걸러 낸 리스트를 set.
- **남은 것**: ① 8분 끝 무렵 합류 곡선·YE0에 팔레트 3~4장이 다시 줄 서 있었다(사진 — 서로 닿은 것 하나). YE0이 cont_outs(늘 돎)라 Y4B가 서 있을 때(X21에 팔레트) 다음 팔레트를 Y4B에 반쯤 밀어 올린다 → YE0도 'X21 비면 돎'으로 바꿀 것 — 확인 전.
  ② C(입고가 출고를 통째로 기다림) — 후보: 크레인 1 꺼내기 2단계 `D660 <= 1`(크레인 2 꺼내기가 다 끝날 때까지). gxw_shared refine은 아직 안 함. ③ Dock 2 낙하 · WH Table 30° 재현과 연속 촬영.
  그때 사용자가 Factory IO를 직접 만지고(편집 팔레트·리셋) 있어 손을 뗐다.

## POWER ON(intel_twin) 프로젝트를 세이브로 — 레이블·FB 펼치기 · 이름 붙은 OPC 태그 (2026-11-30)
사용자: GitHub `INTELPowerPack/power-on`(비공개)을 "앱에서 불러올 수 있게 gxwsave로" → "니가 제작하지 말고 저기 만들어 놓은 거 그대로 구현". 원본 = 바탕 화면 `power-on-io-prototype-2`
(`intel_twin.gxw` Q03UDV · `twin_pj_2.factoryio` · `io/tag_list.csv` · `io/GX_코멘트.csv` · `bridge/tags.yaml`). 처음 준 `power-on-main`(main 브랜치)에는 래더가 없었다 — **없는 것을 지어내 만들지 말고 어디 있는지 물을 것.**
- **이 .gxw는 레이블 + FB를 쓴다**(앱의 해독기는 실제 장치만 안다): 레이블은 명령 뒤의 `[df + ASCII 이름]` 레코드(앱은 `?df-…` 모르는 명령으로 읽는다) = 그 명령의 피연산자.
  FB 호출은 `NOTE ";FB BLK START fb(inst)"` → 입력 핀 넣기(`OUT _Start` · `LD _TRUE / MOV D5023 _PosX`) → `;FB START … ;FB END`(본문 자리) → 출력 핀 꺼내기(`MOV _SetX D5020` · `LD _Grab / OUT YDE`) → `;FB BLK END`.
  형식은 `<이름>.Labels.lh`(UTF-16 글자열: 이름 · BOOL/INT/TIMER). 프로그램 18개 = common · zone1~8 · zone10~13 + FB 다섯(stacker · RFID · twoaxis · threeaxis · pusher).
- `tools/fbflat.py` `flatten(gxw)` = 레이블을 피연산자로 되돌리고, FB 인스턴스(10개)마다 레이블에 장치를 하나씩 주어(저장소 규칙의 자동 할당 범위: **M6000~ · D10000~ · T1000~**) 본문을 호출 자리에 펼친 **명령 목록 하나**(common → zone 번호 순, 2,768줄 · 5,527스텝).
  `_TRUE` = SM400. 앱의 Q03UDV 표에 없던 코드 둘은 저장소 문서로 확인: `5a-02-0b` = RND(설명문 "난수 생성" · common_auto_production_ladder.md) · `4f-04-04-02` = WXORP(fix_list_2026-11-28.md의 `[WXORP K48 D1000]`) — fbflat 안에서만 바꾼다(`KNOWN_UNKNOWN`, 앱의 표에는 안 넣음 → 이 래더는 **.gxw로 다시 쓰지 못한다**).
  프로그램 실행 순서는 파일에서 읽지 못해 이름 순으로 두었다(GX Works2의 프로그램 설정 순서와 다르면 한 스캔 차이가 날 수 있다).
- `tools/poweron_build.py`(명령 목록 + 매핑: 이름 = GX 코멘트 → 태그 표 → FB 레이블 · Modbus 표 = 장면 태그의 Address · **`opc_tags`** = bridge/tags.yaml 452개) → `tools/poweron_save.py`(창 없이 앱 코드로 세이브를 쓰고, 빈 데이터 폴더에서 불러와 시뮬레이터·OPC로 확인; 진짜 data는 안 건드림).
  `uv run python -I tools/poweron_build.py <앱> <원본 폴더> <out>` → `uv run python tools/poweron_save.py <앱> <원본 폴더> <out> <세이브> [시험 OPC 포트]`. 팀이 .gxw를 고치면 다시 돌린다.
- **이름 붙은 OPC 태그**(앱 고침): 그 장면은 OPC Client DA/UA로 `ns=2;s=<태그 이름>`(Z1_EMIT …, 워드 Int32 · 실수 Float = 장치 값 ÷ scale)에 붙는다 — 앱의 OPC 서버는 `ns=2;s=<장치>`(Int16)만 냈다.
  매핑의 `opc_tags[{name, dev, type bit|word|float, scale}]` → `OpcUaBridge(tags=)`가 그 이름의 노드를 더 만든다(장치 노드는 그대로). `save_mapping`은 opc_tags를 지킨다(화면이 안 보내도). tests/test_opcalias.py.
- 세이브 `data/saves/intel_twin.gxwsave`(사본: 원본 폴더): 연결 = OPC UA 서버 4840 · 장면 = 원본 폴더의 파일 경로. 공정 설계·흐름도는 없다(래더를 그대로 돌리는 프로젝트 — QA의 설계 기능은 안 쓴다).
- **확인한 것**(창 없이): 불러오기 → 회로 741개 오류 0 · X0 → M0 운전 · M40(자동 생산) → zone 1·2가 원재료 부름(D100·D200 = 10, Emitter 켜짐) · 경고 없음 · OPC로 Z1_SEN0 쓰기 → X40 · Z1_TANK_LEVEL 7.25 → D1012 725.
  **확인 전**: 실제 앱 창에서 불러오기(그때 앱은 다른 작업 중이라 다시 켜지 않았다 — OPC 이름 태그는 **앱을 다시 켠 뒤부터**) · Factory IO가 그 장면으로 앱의 OPC 서버에 붙어 공장이 도는 것 · 래더 전체의 동작(원본 팀도 GX Simulator2로 다 돌려 보지 않았다고 적어 둠) · HMI·웹 SCADA 쪽(D9050~ 지령은 OPC 태그로 쓸 수 있다).
- **같은 날 이어서 — 앱이 레이블·FB를 스스로 푼다 · RND/WXORP를 표에 · 인쇄본과 대조**(사용자: "RND, WXORP의 쓰기 코드랑 FB도 구현되게 만들어" · "레더 pdf파일도 같이 있으니까 비교하면서 맞춰봐"). **위 문단의 `tools/fbflat.py` · '.gxw로 다시 쓰지 못한다' · KNOWN_UNKNOWN은 이것으로 바뀌었다.**
  · `decoder`: 레코드 `[df + ASCII 이름]` = 앞 명령의 피연산자 `Operand(label=True)`(예전엔 모르는 명령 `?df-…`). `gxw_ladder/opcodes_q03udv_4.py` = `5a-02-0b` RND · `4f-04-04-02` WXORP(피연산자 2개) — 학습용 파일이 아니라 실제 프로젝트 + 팀 문서 + 인쇄본으로 확인한 표(읽기·쓰기 모두).
  · `gxw_ladder/fbflat.py` `flatten(programs, files)` → `load_gxw`가 레이블이 있는 프로젝트면: 프로그램 목록 = **'전체'**(모든 스캔 프로그램을 이름 순(zone2 < zone10)으로 이은 것 — 따로 고르지 않으면 이것이 열린다) + 스캔 프로그램마다(레이블 → 장치, FB 펼침) + FB 본문(레이블 이름 그대로, 보기용).
    FB인 프로그램 = 다른 프로그램이 `;FB BLK START`로 부르는 것. `GxwProject.fbs·names·notes` · `Loaded.names·fbs` · `_mapping_for`가 레이블에 준 장치의 이름을 매핑 이름에 채운다(적힌 이름이 먼저).
  · 세이브는 이제 **원본 `intel_twin.gxw`를 그대로 여는** 프로젝트(제목 `intel_twin / 전체`, 세이브 안에 .gxw). 다른 PC처럼 원본이 없으면 세이브 안의 것이 data/projects에 되살아난다(확인). 편집 넣기 · Q03UDV 본 파일로 .gxw 내보내기 → 다시 읽으면 같은 명령(2,704개) 확인.
  · **인쇄본 `intel_twin.pdf`(69쪽, 글자 PDF)와 대조** — `tools/gxw_pdf_text.py`(pypdf로 쪽마다 글) → `tools/gxw_pdf_compare.py`(프로그램마다 회로 번호 · 낱말 수) · `tools/gxw_pdf_labels.py`(라벨 쪽의 데이터형 ↔ 앱이 준 장치 종류):
    스캔 프로그램 13개 + FB 본문 5개 모두 **장치·레이블·상수·명령 낱말 수가 같다**(common 368/368 … stacker 217/217) · FB를 안 쓰는 프로그램은 회로 번호가 모두 같고, FB를 부르는 프로그램은 인쇄본이 FB 상자 하나를 한 회로로 세는 것만 다르다 ·
    인쇄본에 `RND`·`WXORP K48`·`WXORP K80`이 그 자리에 찍혀 있다 · 레이블 113개의 종류(Bit → M · Word → D · Timer → T)와 인스턴스 10개(zone3의 left_twoaxis·left_twoaxis_1은 선언만 있고 안 씀)가 같다 · 인쇄 순서 = common → zone1~8 → zone10~13(앱이 이은 순서와 같다).
    인쇄본으로 **알 수 없는 것**: GX Works2가 레이블에 실제로 준 장치 번호 · 프로그램 실행 순서 설정(인쇄 순서일 뿐).
  · tests/test_fbflat.py(레이블 레코드 · 인스턴스마다 다른 장치로 펼쳐 시뮬레이터에서 돎 · RND/WXORP 읽기·쓰기). 다른 래더 인쇄본이 같이 오면 위 비교 도구부터 돌릴 것.
  · **OPC로 붙는 프로젝트의 새로 고침·불러오기**(같은 날): `fiorefresh.Refresh`는 매핑에 `opc_tags`가 있고 그 장면이면 **장면의 드라이버를 Modbus로 바꾸지 않고**(예전 코드는 `set_modbus_server_driver`로 OPC 장면을 Modbus로 돌려놓을 뻔했다) `_opc_rest` = 앱의 OPC UA 서버 켜기 → Factory IO가 붙기(`OpcUaBridge.status().clients` — asyncua 안쪽 값)를 기다림(15초 뒤 'DRIVERS → OPC Client DA/UA → CONNECT' 안내) → 남은 Modbus 연결 끊기.
    MCP 도구 `gxw_work_load {path, scene}`(setup) = 세이브 불러오기: 붙어 있던 Factory IO는 일시정지 + Modbus 끊기 + 화면 다시 읽기, **Factory IO는 다시 열지 않는다**(열려 있는 장면의 저장 안 한 편집 때문에 — 열려면 사용자에게 묻고 gxw_fio_refresh).
    실제 앱에서 확인: 창 닫기로 끄고(`CloseMainWindow` — /T 없이, Factory IO는 그대로) 다시 켠 뒤 gxw_work_load → 제목 `intel_twin.gxw - [[PRG]전체 6025스텝]` · 프로그램 19개 · 모르는 코드 0 · OPC 서버 4840에 이름 붙은 태그 452개 · Modbus 연결 없음 · PLC STOP.
    **확인 전**: Factory IO를 twin_pj_2 장면으로 열어 OPC로 붙는 것(그때 Factory IO에는 Twin-Cell 장면이 열려 있어 닫지 않았다) · `_opc_rest`는 가짜 없이 코드만(시험 없음).
  · **Factory IO가 OPC로 못 붙었다 — "Server did not return the certificate used to create the secure channel"**(사용자 화면, 같은 날): Factory IO의 OPC Client DA/UA(.NET)는 보안 없음으로 붙어도 서버 인증서가 있어야 한다(팀 브리지 README·bridge.py도 같은 이유로 자체 서명 인증서를 만든다).
    → `OpcUaBridge(cert_dir=)`가 `data/certs/opc_server_cert.der`·`opc_server_key.pem`(개인 키 — data/는 저장소에 안 올라감)을 한 번 만들어 싣고 보안 없음 + Basic256Sha256(서명 · 서명+암호화)을 연다. 끝점 셋 모두 인증서 1025바이트를 내주는 것 확인. Factory IO에서 다시 CONNECT 한 결과는 확인 전.
  · **실제 Factory IO로 돌림**(같은 날): 인증서를 넣은 뒤 Factory IO(twin_pj_2, OPC Client DA/UA)가 붙음(clients 1) · CMD_RUN(D9050 = 1 → 0) → M0 · CMD_AUTO(D9063 = 1 유지 — 래더가 `OR= D9063 K1 → M42`로 수준을 보므로 0으로 되돌리면 꺼진다) → zone 1·2 투입, 부품이 X40을 지나 C1 = 2, zone 3이 받음.
    zone 5가 스텝 20(3축 집기 FB 끝 M515 기다림)에서 60초 넘게 머무름 — 원인 확인 전. 센서 펄스는 0.1초 읽기로 놓친다(X40·Busy) — 지켜볼 때는 카운터·단계 레지스터로.
    **앱이 장면 파일을 고쳤다**: 그 장면을 [Factory IO 다시 열어 연결]로 열 때 `_ensure_top_cams`(위 카메라 110대) + 제어 태그 잇기(Modbus 칸 9줄)가 들어갔다(드라이버는 OPC 그대로, 백업 `twin_pj_2.factoryio.bak-20261130-102606`). 남의 프로젝트 장면에도 묻지 않고 넣는 동작이다 — 그대로 둠(사용자에게 알림).
  · **FB 접기·펼치기**(같은 날, 사용자: "fb는 앱에서 폈다 접었다 할 수 있게"): `web/ladedit.js` `fbScan`·`FBV` — 래더 화면에서 설명문 "FB fb (inst) - 본문" … "- 출력" 사이를 한 줄 머리(`.fb-head` "▶ FB threeaxis (left3axis) — 본문 회로 24개 · 눌러서 펼치기")로 접는다.
    기본 접힘(인쇄본처럼), 누르면 펼침/접힘, 펼친 인스턴스는 `gx_fb_open`. 접힌 블록은 높이 0으로 그리고 위아래 화살표가 건너뛰며, 찾기·장치로 가기(`setCur`)가 접힌 곳을 가리키면 저절로 펼친다. 보기만 바뀌고 실행·변환·스텝 번호는 그대로.
    격리 미리보기(임시 데이터 폴더 · 자동 연결 없음)에서 intel_twin으로 확인: 머리 10개 · 진짜 마우스로 펼침(회로 533 → 542)·접힘 · 접힌 3축 FB 안으로 가기 → 저절로 펼쳐지고 커서.
  · **래더 오른쪽 끝을 한 줄로**(같은 날, 사용자: "가로줄 끝나는 부분이 길이가 들쭉날쭉한데 맞춰줄 수 없나"): 좁게 보기(모니터 모드)가 회로마다 제 마지막 접점 뒤에서 출력·오른쪽 모선을 그려 끝이 들쭉날쭉했다
    → 모든 회로가 가장 넓은 회로(`wide`)에 맞춰 출력을 같은 자리에 두고 오른쪽 모선은 하나(`rightRail`). 빈 칸을 줄이는 것은 그대로(가장 넓은 회로 뒤의 빈 칸만). 격리 미리보기에서 intel_twin의 모든 회로 railR이 한 값(1224).
  · **OPC 장면에서 Modbus 기준 안내가 '연결 끊김'처럼 보였다**(같은 날, 사용자: "이건 왜 이런 건가 연결된 거 같은데"): Factory IO 화면 창의 실행·일시정지·카메라 단추는 Modbus 제어 태그로만 움직인다 — 이 장면은 OPC(항목 256/256으로 꽉 참)라 못 쓴다.
    `fio_controls`가 OPC 프로젝트면 `{opc, why}` = 'OPC UA로 붙어 있음(클라이언트 N) · 단추는 Factory IO에서 직접'(화면 `.fv-why.opc` 파란 안내), `fio_control`은 실패 대신 `{ok, skipped, note}`(QA 머리의 빨간 'Factory IO가 아직 응답하지 않습니다'가 안 뜨게).
    **앱을 다시 켜면 OPC 서버가 몇 초 꺼져 Factory IO가 끊긴다(10061) — 다시 켜기 전에 사용자에게 말할 것, 켠 뒤 Factory IO에서 CONNECT를 다시 눌러야 할 수 있다**(이번엔 저절로 다시 붙은 것처럼 보였다가 사용자가 CONNECT).
  · **OPC가 자꾸 끊긴 원인 = 앱의 OPC 서버가 바빠서**(같은 날, 사용자: "opc 자꾸 끊기는데 알아서 자동으로 연결되게 못하나"): 서버가 PLC의 모든 장치를 노드로 냈는데(레이블에 준 장치까지 10,661개 — 연결 화면의 '태그 10661개')
    50 ms마다 그 노드를 모두 `await read_value()`로 읽어 클라이언트가 쓴 값을 찾느라 이벤트 루프가 막혀 Factory IO의 요청에 늦게 답했다. → 클라이언트가 쓴 값은 **쓰기 콜백(PostWrite)**으로 받고, PLC → 태그는 바뀐 것만 `write_attribute_value`,
    새 장치·태그는 1초에 한 번만 살피고, **이름 붙은 태그(opc_tags)가 있으면 장치 노드는 내지 않는다**(장면은 이름으로만 붙는다). Factory IO의 OPC 클라이언트는 config.cfg에 auto_connect 항목이 없다(다른 드라이버는 있다) — 끊기지 않게 하는 것이 답.
  · **QA·새로 고침이 OPC 프로젝트의 Modbus 표를 통째로 지웠다**(같은 날 10:26): `_heal_scene`이 장면의 Modbus 칸에서 주소를 찾는데 OPC 장면엔 하나도 없어 '장면에 없는 주소'로 모두 치웠다 → opc_tags가 있으면 건너뜀. 매핑 파일은 빌드 결과에서 되살림(`.bak-before-restore`).
  · **연결 화면에 OPC 태그 표**(사용자: "opc io 연결 내역들 여기 다 떠야 하는 거 아닌가"): `opcTagsHTML` — 매핑에 opc_tags가 있으면 I/O 매핑 자리에 OPC 태그 452개를 네 묶음(센서 → PLC · PLC → 액추에이터 · 값 → PLC · PLC → 값)으로, 태그 이름 · PLC 장치 · 형식(실수는 ÷scale) · 이름 · 지금 값(실수는 V로).
    Modbus 표는 접힌 '이 장면은 OPC로 붙어서 쓰지 않습니다' 아래, 연결 칸은 OPC 탭으로. opc_tags에 `dir`(to_plc | from_plc)을 넣었다(poweron_build). 읽기 전용.
  · **QA 머리의 'DRIVERS → Modbus … CONNECT · 연결이 끊겼습니다'**(같은 날): `qa_start`가 OPC 프로젝트에서도 Modbus로 붙으려 해 2초마다 다시 붙는 링크가 남았다 → opc_tags가 있으면 Modbus 링크를 끊고 OPC 서버 상태(클라이언트 수)로 '연결' 단계를 적고, 장면 파일에 카메라·제어 태그를 넣지 않는다. `qa_state.linked`도 OPC 클라이언트가 있으면 참. **앱을 다시 켜야 적용 — 확인 전.**

## 에이전트 팀으로 한 개선 (2026-11-30 오후) — 팀원 5명이 각자 사본 폴더에서, 지휘 세션이 3-way로 합침
사용자: "에이전트 팀 구성해서 앱 개선 발전 작업 하자" · "scada, hmi도 레더와 공장에 맞춰서 앱에서 자동으로 구성되게 하고 편집도 가능하게" · "앱ai로 연결해서 하는 것도 에이전트팀 시스템으로 … 조작도 전부 다 되게 … 충돌 없이" · **"다음부턴 팀원 세션으로 띄워서 보이게 해"**.
이 폴더는 git이 아니라 worktree를 못 쓴다 → 팀원마다 scratchpad의 사본(`team/<이름>`, data·.venv 제외)을 주고, 끝나면 base 스냅숏과 견주는 줄 단위 3-way(scratchpad `tools/merge3.py`)로 합쳤다(합치기 전 원본은 `team/main-before-*`). 시험은 `UV_PROJECT_ENVIRONMENT=<원본 .venv>`로. 각 팀원의 자세한 기록은 원본 루트의 `NOTES_*.md`.
- **시험 정리**(NOTES_tests.md): 앱이 켜져 있으면 깨지던 시험의 원인 = `mcp_port: 0`이 `or 8770`으로 8770이 됨 + Windows `SO_REUSEADDR`로 같은 포트가 두 번 열림 → `mcp_server.want_port` · `_Server`(Windows에서 재사용 끔). `tests/conftest.py`가 502·503·504·4840·8770과 바깥 연결을 막는다. `tests/test_no_live_ports.py`. `docs/app_split_plan.md`(app.py 쪼개기 계획 — 믹스인, 경로 전역 먼저).
  찾았지만 안 고친 것: `Api._fio_pid`가 두 번 정의(뒤의 것이 10초 기억판을 덮음 → 매번 tasklist/netstat) · `gxw_ladder/modbus.py` TCP 서버도 SO_REUSEADDR.
- **HMI · SCADA 화면**(NOTES_scada.md): `hmiscada.py` + `web/hmi.js`·`hmi.css` — 보기 메뉴 'HMI · SCADA 화면' 탭. 팀 `io/tag_list.csv`(래더·장면 곁에서 찾거나 고름)의 hmi·scada 열 → 페이지(HMI: 운전·구역 상태·재고·출고·알람·값 / SCADA: 개요·명령·재고·알람·구역별), 없으면 opc_tags·이름·설계로 짐작.
  누르기: 비트 = 0.5초 강제 후 풂(X0 가동 등 Factory IO가 덮어써도 됨) · D9xxx 명령 = 1을 쓰고 응답 비트나 1초 뒤 0 · 토글(D9063 자동) · 숫자. 편집 모드(끌기·크기·속성·페이지·자동으로 다시 만들기(.bak)·저장). `data/hmi/<매핑 이름>.json`, 세이브에 `hmi.json`. API hmi_get·hmi_generate·hmi_pick_taglist·hmi_save·hmi_press. 격리 미리보기에서 X0 → M0, D9051 → M0 끔, D9063 → M42·zone1 10 확인.
  QA에 붙은 Factory IO 화면(qa-dock)이 다른 탭을 덮어서, HMI 탭을 열면 qaDock(false)(hmi.js의 show 감싸기 — 미리보기에서 확인, **실제 앱 창에서는 앱을 다시 켠 뒤 확인 전**).
- **장면 파일 보호**(NOTES_scene.md): `gxw_ladder/sceneguard.py`(모든 장면 쓰기 = 기본 장면·읽기 전용 거절 · 세션마다 `.gxw-orig-<시각>` 백업 · `data/scene_edits.log`) · 설정 `scene_edit` ask(기본, 장면마다 한 번 묻고 `scene_edit_ok`에 기억)|auto|never — 앱이 스스로 하는 위 카메라·제어 태그·드라이버 바꾸기·속도 맞추기에. OPC 프로젝트 장면·다른 드라이버 장면·기본 장면은 절대 자동으로 안 고침. 설정 화면 '최근 장면 고침' [되돌리기]. `web/sceneedit.js`, tests/test_sceneguard.py.
- **앱 AI 팀**(2026-12-01에 바뀜 — 맨 끝 절)(NOTES_aiteam.md): 요청 하나 = 할 일 하나, '누구나'에게 보내면 쉬는 팀원이 맡고 모두 바쁘면 도우미를 `ai_team_max`(기본 4)까지 · 조작 권한 한 명 규칙 없앰 → 도구가 건드리는 것(공장 전체·장치·설계 줄·설계 전체·장면·카메라)마다 잠금(20초 기다린 뒤 누가 쥐었는지 알려 거절, `gxw_team_lock`) · 설계 줄은 읽은 판 비교(다른 팀원이 바꾼 줄은 거절) · 할 일 판 MCP(gxw_team_board·task·claim·done·lock·unlock). 가짜 AI로만 시험 — **실제 AI 여럿 동시 실행은 확인 전.**
- **레이블·FB**(NOTES_fb.md): GX Works2가 실제로 준 레이블 장치는 `<프로그램>.res`의 첫 코드 덩이(컴파일된 판 — FB가 이미 펼쳐져 있음)에 있다 → `fbflat`이 그 규칙(장치에 바로 이어진 핀은 그 장치를 그대로, 상수 핀만 장치+회로, 안쪽 레이블은 범위 끝에서 아래로 M9215~·D13311~·T2047~)으로 펼쳐 `.res`와 명령마다 맞춰 본다(intel_twin FB 프로그램 7개 모두 일치 → '전체' 6025 → **5247스텝**). `.res`가 없거나 낡으면 예전 차례 추정 + notes. 실행 순서 = `Param.wpa`. 중첩 FB·VAR_IN_OUT·`inst.Pin`·전역 레이블 등. `src_steps`(인쇄본 스텝). 레이블 레코드 쓰기(손 안 댄 FB 프로그램은 .pou·.res 바이트 그대로, 고친 레이블 프로그램은 거절).
  intel_twin 매핑의 예전 추정 이름 226개(M6000~·D10000~·T1000~)는 지움(`.bak-before-fbnames`) — 새 이름은 앱이 읽을 때 채운다.
- gxw_app_view `open`에 hmi · io · ladder.
- 합친 뒤 전체 시험 **433 passed, 8 skipped**(앱이 켜진 채로).
- **실제 앱에서 HMI·SCADA 단추 확인**(같은 날, 사용자: "다시 켜서 해봐"): 앱을 다시 켜자 Factory IO가 OPC로 저절로 다시 붙었다(클라이언트 1). gxw_app_view에 `click`(보이는 화면 안의 단추를 글자로 누름 — 글자가 똑같은 것 먼저)을 더해 실제 창의 단추를 눌렀다:
  HMI [공장 정지] → M0 꺼짐(Y41 컨베이어 꺼짐) · [공장 가동] → M0 켜짐(Y40 Emitter 켜짐) · SCADA [자동 생산](D9063) → 0 · M42 꺼짐 → 다시 누르면 1 · M42 켜짐 · HMI [자동 생산] 스위치는 M40(팀 태그 표대로 — 래더가 M40 또는 D9063으로 M42).
  SCADA 개요의 램프·구역 단계(zone 1·2 = 10 투입·이송·가공)가 실제 값으로 보임. HMI 스위치를 1.2초 안에 두 번 누르면 두 번째가 화면 값이 늦게 와 또 켜기로 갔다(토글이 화면에 보이는 값 기준 — 확인 전). 공장 생산이 끝까지 도는지는 이번엔 안 봄.
- **연결 화면의 표 = 연결 탭을 따른다**(같은 날, 사용자: "opc 연결 상태인데 modbus 매핑표라고 되어 있다"): OPC 태그 표가 있는 프로젝트는 OPC 탭이면 'OPC 태그' 표만(저장·자동 채우기·자동 세팅 단추 숨김), Modbus 탭이면 'Modbus 매핑 (이 프로젝트는 OPC로 붙습니다 — Modbus로 붙일 때만 씀)' 표만 — 탭을 바꾸면 다시 그림(`renderMap`의 opcView).
  OPC 상태 줄 = 장치 태그 + 이름 태그 수 + 붙은 클라이언트 수(예전엔 이름 태그만 있으면 '태그 0개'), 태그 설명(`#oTagNote`)·도움말(`#oHelpNote`)도 OPC 태그 표가 있으면 그에 맞는 글. 격리 미리보기에서 확인.
  QA 중 다른 탭을 열면 붙어 있던 공장 화면을 CSS로 가림(`body.qa-dock:not([data-view="ladder"]) #fioView`), embed는 가려진 화면 칸이면 붙이지 않음.

## HMI · SCADA를 배치도 자리에 · OPC 자동 재연결 (2026-11-30 오후)
- **배치도 자리의 HMI · SCADA**(사용자: "scada hmi 부분은 배치도 위치를 차지할 수 있도록", "버튼 너무 남는 공간이 많다"): hmi.js `hmiInMap` — Factory IO 화면 창 배치도 칸 머리의 [배치도 | HMI · SCADA 패널](`#fvMapSeg`) →
  HMI 탭의 내용(같은 요소 — 처리기·편집 그대로)을 `#fvHmiSlot`으로 옮기고 배치도·흐름 목록·아이템 목록은 가린다(`#fvMapBox.hmi-in-map`, 칸 높이는 패널만큼 · 60%까지, 나머지는 Factory IO 화면). HMI 탭을 열면 제자리로. `gx_map_hmi`(다시 켜도 그대로).
  **편집이 아니면 촘촘히**(`.hmi-compact` — 격자 자리 대신 위→아래·왼→오른 차례로 글 길이만큼, 머리글·창고 칸은 한 줄 통째). 편집하면 예전 격자. 실제 앱(intel_twin)에서 확인.
- **OPC가 끊기면 Factory IO가 스스로 다시 붙는다**(사용자: "opc는 자주 끊어지는데 자동으로 connect되도록"): Factory IO의 OPC 클라이언트에는 auto_connect 설정이 없다(Assembly-CSharp의 설정 열쇠로 확인 — 다른 드라이버만 있음).
  원인은 서버 쪽: Factory IO는 구독 없이 Read만 되풀이 → asyncua가 TCP가 한 번 끊기면 세션을 바로 닫고, Factory IO는 새 채널에서 예전 세션 열쇠로 Read를 보내 BadUserAccessDenied만 받으며 빨간 '!'로 남았다(앱 로그 "Received a request of type 631 without an existing session").
  `opcua_server.patch_reconnect`(서버를 켤 때): 끊겨도 활성 세션을 남김(60초 쉬면 asyncua가 닫음) · 세션 없이 온 요청의 열쇠가 남은 세션이면 다시 잇고, 모르는 열쇠(앱을 다시 켠 경우)면 그 열쇠로 세션을 새로 만들어 받아 준다(127.0.0.1 전용).
  tests/test_opcreconnect.py(끊긴 뒤 예전 열쇠 · 서버를 새로 띄운 뒤). **실제로**: 고친 뒤 앱을 다시 켜자 Factory IO가 CONNECT 없이 10초 안에 다시 붙음(로그에 거절 한 번 뒤 조용).
- 같이: `runtime._step_link`가 다른 스레드가 `self.link = None`으로 바꾸는 순간 AttributeError로 **PLC 스캔 스레드가 죽었다**(앱 로그) → 지역 변수로 잡음.
- **이어서(같은 날)**: 앱이 꺼져 있는 동안은 서버가 없어 Factory IO가 10초(ua_reconnect_timeout 기본) 만에 포기했다(로그 10061 한 번) → `fiorefresh.set_opc_reconnect` = 문서\Factory IO\auto.cfg에
  `drivers.opc_client.ua_reconnect_timeout = 3600000`(Factory IO가 켤 때 읽음 — `opc_start`가 늘 적는다). Factory IO를 다시 켠 뒤로 **앱을 껐다 켜도 CONNECT 없이 다시 붙음**(두 번 확인, Factory IO 드라이버 화면 초록 ✔).
- **진짜 화면이 붙지 않던 것 = 내가 넣은 확인**: embed.js `embTarget`의 `!el.offsetParent`(QA 중 다른 탭이면 가려짐)는 떠 있는 창(position: fixed)이면 늘 null → `getClientRects().length`로.
  같이: app.py에 `_fio_pid`가 두 번 정의돼 뒤의 것(10초 기억 없이 tasklist·netstat)이 이겼다 → 뒤의 것 뺌. gxw_app_view `open: "state"` = 화면 안의 상태(EMB · 열린 창 · HMI 자리)를 글로.
- **확인**: Factory IO를 auto.cfg 고친 뒤 다시 켠 다음부터 앱을 껐다 켜도 23초 안에 CONNECT 없이 다시 붙음(Player.log 오류 없음). Modbus와 다른 점: Modbus는 앱이 클라이언트라 앱이 다시 붙고, OPC는 Factory IO가 클라이언트라 Factory IO가 다시 붙어야 한다 — auto.cfg 줄이 없던 때 켠 Factory IO는 한 번 손으로 CONNECT.
- **HMI 단추가 배치도 자리에서 안 눌렸다**: 누르기 처리기가 #view-hmi에만 걸려 있었다 → `hmiBindBox`(탭과 #fvHmiSlot 둘 다).
- **FB 상자**(사용자: "gxworks2처럼 fb라도 입출력 연결점을 보여 줄 수 있도록, 펼쳤을 때 fb 부분에 옅은 색깔 차이를"): fbflat이 호출마다 핀 연결을 모아(`calls` — 인스턴스 → {fb, prog, ins: [[핀, [이어진 것]]], outs}) Loaded.fbcalls → `_project_json`의 `fbcalls`
  → ladedit.js `fbDrawBox`: '- 입력' 표시 자리에 상자(왼쪽 = 핀에 들어가는 접점(모니터 색 그대로) · 값/상수, 오른쪽 = 코일 · 값, 위 = 인스턴스 이름, 안 = 핀 이름). 상자·제목을 누르면 본문 펼침/접힘.
  펼치면 상자가 옅은 파랑, 본문·입력 핀 회로에 옅은 바탕(`.fb-bg`) + 끝 줄 '└ FB … 끝'. '- 입력'·'- 출력' 설명문 줄은 상자가 대신(입력 핀 회로·끝 줄은 펼쳤을 때만). intel_twin left_twoaxis0의 핀이 GX Works2 화면과 같다(two_axis_input←M320 … z_move→Y61). gxw_app_view `open: ladder_fb | fb_toggle`.
- 같이: 런타임에서 intel_twin 공정을 돌려 본 것 — zone 5 스텝 20(3축 집기 FB)이 집는 자리에 제품이 지나간 뒤 내려가 'item detected'(XC2)를 못 받고 10초 뒤 FB 고장(내부 스텝 900, D5030 = 20). 팀 래더·장면의 타이밍 문제라 고치지 않음.
- **그래도 빨간 '!'(14:28)** — 앱을 다시 켤 때 Factory IO가 '연결 거부(10061)'를 한 번이라도 받으면 OPC 드라이버가 오류로 멈춘다: 소켓은 다시 ESTABLISHED인데 값이 안 오간다
  (탱크 배출 밸브 D1011을 6초 강제로 열어도 수위 D1012 그대로 — 위의 'clients 1'은 소켓 수일 뿐 확인이 못 됐다). ua_reconnect_timeout을 늘려도 소용없었다.
  → `gxw_ladder/opcrelay.py` = 앱과 분리된 작은 프로세스가 원래 포트(4840)를 늘 쥐고, 앱의 서버는 port+1(4841, `OpcUaBridge(bind_port=)` → asyncua `socket_address`, 주소는 4840 그대로)에서 연다.
  앱이 꺼져 있는 동안 들어온 연결은 거절하지 않고 최대 120초 붙잡았다가 서버가 뜨면 잇는다. 서버가 30분 넘게 없으면 스스로 끝. `Api._opc_relay`(opc_start가 — 이미 누가 4840을 쥐고 있으면 그대로; DETACHED · 작업(job) 벗어나기). 끄기 = 설정 opc_relay False.
  tests/test_opcrelay.py. **실제 확인 전**: 중계가 뜬 뒤 Factory IO에서 한 번 CONNECT → 앱을 다시 켜도 값이 오가는지(탱크 밸브 시험으로 볼 것).
- **중계(opcrelay)로는 안 됐다 → OPC 서버를 따로 도는 프로세스로(`gxw_ladder/opcstore.py`)**: 중계는 포트만 쥐어, 앱 쪽 서버가 바뀌면 Factory IO의 보안 채널이 끊겨(Player.log "The secure channel has been closed") 드라이버가 또 멈췄다(중계·test_opcrelay는 지움).
  이제 이름 붙은 태그 프로젝트는 **OPC 저장소** 프로세스(4840, 같은 OpcUaBridge + 값만 든 VPLC)가 Factory IO를 늘 붙잡고, 앱(`OpcStoreLink`, app.opc_start)은 로컬 소켓(port+9 = 4849, JSON 줄)으로 0.05초마다 바뀐 값만 주고받는다:
  앱 → 저장소 = 방향이 to_plc가 아닌 태그의 PLC 값, 저장소 → 앱 = Factory IO가 쓴 값(차례 번호 since). 앱이 꺼져도 저장소·Factory IO 연결은 그대로(출력은 마지막 값). 앱이 30분 안 오면 저장소가 끝남. opc_stop·앱 종료는 저장소를 끄지 않는다. 끄기 = 설정 opc_store False.
  띄우기: CREATE_NO_WINDOW · 새 그룹 · 작업 벗어나기 · 출력 버림(처음 판은 DETACHED라 venv 중계가 진짜 python.exe를 보이는 콘솔로 띄웠다 — 사용자 화면에 터미널).
  **확인**: 한 번 CONNECT한 뒤 앱을 껐다 켜도 Factory IO 로그에 오류 없음 · 탱크 급수 밸브를 강제로 열면 수위가 오름(8.92 → 9.80 V). tests/test_opcstore.py(가짜 Factory IO 클라이언트가 붙은 채 앱 쪽을 끊고 새로 붙여도 양쪽으로 값이 오감).
  이 장면의 배출 밸브(D1011)는 열어도 수위가 안 내려간다(장면 쪽 — 확인 전). 시험 때 Factory IO가 DRIVER 화면이면 시뮬레이션이 멈춰 값이 안 바뀐 것처럼 보일 수 있다.
  처음 판으로 뜬 저장소의 터미널 창(Windows Terminal, 제목 = 저장소 python 경로)은 끄지 않고 ShowWindow(SW_HIDE)로 숨겼다(끄면 Factory IO가 끊긴다). 고친 판으로 새로 띄우면 창이 생기지 않음(시험 포트에서 확인).

- **intel_twin 왼쪽 집기(zone 5 스텝 20)가 서는 것 — 앱이 래더를 잘못 해석한 것은 아님(0.1초 기록으로 확인)**: zone 3이 X47(집는 자리 센서)에서 벨트(Y4F·Y51·Y52)를 바로 끄고 → zone 5가 팔레트를 X48까지 → 3축 FB가 집는 자리(X 10.00 · Y 5.50)로 가서 끝까지 내렸는데(Z 10.00) 'item detected'(XC2)가 안 와 10초 뒤 900.
  제품이 집게 아래에 없다 = 벨트가 늦게 섰을 가능성 — 앱 쪽 신호 지연(저장소 50 ms + 잇기 50 ms + 스캔 20 ms 여러 번)이 팀 브리지(126~172 ms)보다 길었다. → 저장소·잇기 10 ms, 이 프로젝트의 scan_ms 10(매핑 백업 .bak-before-scan10). **고친 뒤 실제로 집는지는 확인 전.**
- **ua_reconnect_timeout 1시간은 해가 됐다**: Factory IO가 다른 서버(팀 브리지)에 CONNECT해도 예전 세션 열쇠로만 다시 붙으려 해(브리지 로그 BadSessionIdInvalid → "no ActivateSession within 30s") 연결이 안 됐다 → opc_start에서 적던 것을 빼고, auto.cfg에는 기본값(10000)을 명시(Factory IO는 끌 때 config.cfg에 지금 값을 써서, 줄만 지우면 1시간이 남는다). Factory IO를 다시 켜야 적용.

- **intel_twin 왼쪽 집기 — 원인 확정(GX Works2 + 팀 브리지와 견줌)**: 앱이 래더를 잘못 읽은 것이 아니라 **앱이 더 빨라서**다. 브리지(GX Simulator2 MX 호출 · 주기 p95 ~220 ms)로 돌리면
  X47(집는 자리 센서)이 켜진 뒤 0.6초 만에 다시 꺼진다 = 벨트 정지가 늦게 닿아 제품이 센서를 지나 집게 아래까지 가고, 집게가 Z 7.72에서 'Box Detected'. 앱에서는 X47이 켜진 채(제품이 센서 자리에 섬) → 집게 아래가 비어 10초 뒤 FB 900.
  래더가 브리지의 느림에 기대고 있다. 고칠 곳 후보: 래더(X47 뒤 벨트를 잠깐 더 돌리기) — 팀 몫 / 앱에 'GX 브리지와 같은 지연' 옵션. **아직 안 고침(사용자에게 물음).**
- **OPC 신호 지연 옵션**(사용자: "앱에 지연 옵션 넣어줘"): 매핑의 `opc_delay_ms`(한 방향, 0~2000) → `OpcStoreLink(delay=)`가 Factory IO → PLC · PLC → Factory IO 값을 그만큼 늦게 넘긴다(차례 그대로, 큐 둘).
  연결 화면 OPC 탭 '신호 지연 … ms [적용]'(이름 붙은 태그 프로젝트에서만 보임) → `Api.opc_delay_set`(매핑 파일에 저장, 바로 적용). `save_mapping`이 scan_ms · opc_delay_ms를 지키게 고침(예전엔 화면에서 매핑을 저장하면 scan_ms가 사라졌다).
  intel_twin = 250 ms(팀 브리지 주기 ~220 ms). 다시 붙으면 앱이 모든 값을 다시 보내고 다시 받는다(저장소가 새로 떴을 수 있다). tests/test_opcstore.py(지연 400 ms → PLC에 0.4초 넘어 들어감).
  **intel_twin 왼쪽 집기가 이 값으로 실제로 되는지는 확인 전**(그때 사용자가 GX Works2 + 팀 브리지로 4840을 쓰는 중).
- **팀 브리지에서 앱으로 옮기면 Factory IO CONNECT가 "not connected"로 안 됐다**: Factory IO가 브리지에서 받은 세션 열쇠로 ActivateSession을 보내고 앱 서버가 BadSessionIdInvalid → `patch_reconnect`가 모르는 열쇠의 ActivateSession도 그 열쇠로 세션을 만들어 받아 준다(tests/test_opcreconnect.py). 저장소를 다시 띄워야 적용 — 사용자 CONNECT로 확인 전.

- **intel_twin 왼쪽 집기 — 앱에서 됨**: 신호 지연 250 ms로 X47이 켜진 뒤 0.5초에 꺼지고(제품이 집게 아래로) Box Detected → FB 끝 → zone 5 완료(팔레트). 팀 브리지 ↔ 앱 전환은 **인증서**가 원인이었다(포트 아님):
  Factory IO는 붙었던 OPC 서버의 인증서를 기억해 다른 서버에는 세션을 만들자마자 닫았다(저장소 기록: Create session → Close session, 10초마다) →
  `Api._opc_identity`가 프로젝트 곁의 `bridge/certs/server_cert.der · server_key.pem`과 bridge.py의 uri(`urn:factory-bridge:server`)를 `data/certs/opc_identity.json`에 적고, 서버가 그 인증서·이름으로 연다(바뀌면 저장소를 다시 띄움).
  그 뒤로 앱을 껐다 켜도 Factory IO가 그대로 붙어 있음. 저장소 기록 `data/opcstore.log`(연결·세션·거절만).
- **PLC 시간 배율**(사용자: "4배속으로 작업해도 1배속에서 같은 결과"): 매핑 `plc_time_scale` → Runtime이 스캔마다 `plc.time_scale` → 타이머·시계 릴레이가 실제 시간 × 배율로 간다,
  OPC 신호 지연도 ÷ 배율(`Api._opc_delay_now` — 지연은 1배속 기준의 실제 ms로 정함). 연결 화면 OPC 탭 'PLC 시간 배율 [1~4배] — Factory IO 배속과 같게' → `plc_time_scale_set`. tests/test_timescale.py.
  남는 차이: 스캔 10 ms(4배속이면 공장 시간 40 ms) · Factory IO 자기 갱신 주기. **4배속으로 실제 돌려 본 것은 아직.**
- **4배속 시험(Factory IO 4× + PLC 시간 배율 4 + 지연 250 ms)**: 제품이 모두 불량으로 빠졌다(왼쪽 NG 2 · 오른쪽 NG 1, 양품 0) — 비전 값처럼 잠깐만 켜지는 센서 값을 놓친다. Factory IO의 OPC 갱신 주기(실제 ~30~60 ms)는 배속을 따라 빨라지지 않아, 4배속이면 부품이 센서 앞에 있는 시간이 ¼이라 갱신 사이로 빠진다. 배율 옵션은 타이머만 맞춘다 — 이 장면은 4배속에서 같은 결과가 안 난다.

- **4배속 불량의 진짜 원인(기록으로 확인 — 위의 "비전 값을 놓친다"는 틀린 짐작)**: 비전 값은 4배속에서도 0.3초씩 보여 제대로 담긴다. 걸리는 것은 **무게 판정**: zone 3 스텝 60이 T350(공장 시간 2초 = 4배속에서 실제 0.5초)이 끝나는 순간 저울 값(D1020)이 범위 안인지 본다. 저울 값은 제품이 올라오는 동안 크게 흔들리다 가라앉는데, Factory IO의 갱신 간격(실제 ~40 ms)과 앱 지연은 배속을 따라 줄지 않아 4배속에서는 공장 시간으로 ~0.4초 늦게(1배속 ~0.3초) 보인다 → 가라앉은 값이 판정 직전(0.13초 전)에 겨우 닿거나 못 닿아 불량. 통과한 한 번도 아슬아슬. 2배속이면 여유가 더 있다(확인 전).

- **창고 쪽 엎어짐도 지연 때문**: 크레인 FB(zone 7 stacker)는 움직임을 지시하고 0.5초(T2015) 뒤 Moving Z(X103)가 꺼졌는지로 끝을 본다 — 지연 250 ms × 2 + Factory IO 갱신이면 왕복 ~0.54초라 움직이기 시작한 신호가 오기 전에 "끝났다"로 읽고 다음 스텝으로(팔레트가 엎어지고 D700 900 · 원인 3 크레인 에러 · 스텝 70). 왼쪽 집기는 늦어야(≥ 0.5초) 되고 크레인은 왕복 0.5초 안이어야 된다 → intel_twin 지연 **180 ms**(왕복 ~0.4초, GX 브리지와 비슷). 180 ms로 5분: 입고 2장 더(D905 2 → 4), 크레인·집기 고장 없음.

- **오늘 만든 AI 도구 · 다음에 만들 도구 · 진단 스크립트 정리 = `docs/ai_tools_2026-11-30.md`**, 스크립트는 `tools/diag/`(앱의 조작 창구 · OPC 저장소에 붙음). 다음 AI는 거기 4절(다음에 만들 도구)부터.

## AI 팀을 기본 길로 · 래더 그대로 돌리는 프로젝트 고치기 · 사건 기다리기 (2026-12-01)
사용자: "여러개의 ai세션들이 여러개의 유저 피드백 빨리빨리 동시에 읽고 적용 … 너무 피드백 반영이 느리다. 지휘 세션 말고는 … 업무를 분할할 필요 없이 그냥 일이 몰리면 한꺼번에 다 일하는 구조로. AI팀 버튼을 따로두는것도 무슨 의미" ·
"레더 고치는데 왜 굳이 csv를 찾는거임?" · "시간을 정해두지 말고 의도했던 event가 일어나는 것을 기다리고 결과를 보고 즉시 공정, 레더 등을 수정하거나 재시작하게".
- **느렸던 까닭**: [AI 팀]이 꺼진 채(기본) AI 한 명이 피드백 #1~#4를 '다음 도구 답'에서 하나씩 읽고 있었다. → **팀이 유일한 길**(web/aiteam.js가 `qaSend`·`qaAgentAsk`를 감싸 모두 `team_send`로): [AI 팀] 단추 · 받는 사람 · 팀원 범위(조작/창고/조립·QC)를 없앰.
  팀 = `지휘` 한 명(aiteam.DEFAULT_MEMBERS) + 일이 몰리면 앱이 `작업 N`을 `ai_team_max`(⚙, 기본 4)까지 띄움. `_pick`은 범위 점수 없이 쉬는 팀원 앞사람부터(첫 말 = 지휘), AI가 일하는 중에 보낸 말은 대기에 안 올리고 곧바로 새 일.
  모두 바쁘고 더 못 띄우면 `user_says`가 일하는 팀원(덧붙인 말이 적은 쪽)에게 바로 읽힘 + 지켜보는 도구가 일찍 돌아옴(`Team.waiting_note` ← agenttools `_note_waiting`, 부른 팀원은 `api._tl.member` 스레드 지역). 일 글에 앞서 끝난 요청 3개(`_recent_text`).
  화면: 상태 줄 `#qaAgentState`·[멈추기] `#qaAgentStop`(= team_stop)을 팀이 그리고 `AGENT.on = 팀이 일하는 중`(자동 고치기 등이 그것을 본다). 설정 `ai_team`(이름·범위)은 더 안 읽는다. [직접 위치 보정](`_halt_agent`)은 팀도 멈춘다.
  없어진 것(팀 길에서): 진단만 하고 끝낸 일 잇기(qaAgentDiagOnly) · 피드백 `#n` 짝짓기 · AGENT_TEST 띠의 시험 설명 — 필요하면 팀 기록에서 다시.
- **CSV를 찾은 까닭**: intel_twin처럼 설계 없이 .gxw 래더(5천 스텝)를 그대로 돌리는 프로젝트 — gxw_program은 통째로만 주고 gxw_apply_program은 통째로만 받아 AI가 "끝까지 못 읽어 못 고쳤다 · CSV로 내보내 달라"고 했다.
  `Api._ladder_only()`(래더에 flowgen의 '단계 복사' 설명문이 없음) → ① `gxw_program {find | from, to}`(그 회로들만 + 장치 이름, 명령 1500개 넘는 프로그램을 통째로 달라면 차례(설명문)만) ② 새 도구 **`gxw_ladder_edit {edits[{step, action replace|insert_before|insert_after|delete, il}], note}`**(fixer.build — 회로 단위, 검사에 걸리면 하나도 안 넣음, 되돌리기에 쌓음)
  ③ 그런 프로젝트에서 설계를 쓰는 도구(aiteam.is_design_write)는 mcp_server.call이 거절(`LADDER_ONLY` — 설계의 래더로 통째로 바뀌는 것을 막음, `ladder_overwrite: true`로만) ④ 할 일 글 끝 `Api.agent_project_note()` · gxw_design_get의 `ladder_only` · PLAYBOOK '[래더를 그대로 돌리는 프로젝트]'.
- **사건 기다리기**: `gxw_watch {expect: [{device, value, op?, within?, what?}]}` — 사건이 차례대로 일어나는 즉시 돌아오고(reached · 사건마다 걸린 초), within(기본 20초) 안에 안 일어나면 그 자리에서 `missed`. PLAYBOOK '[시간이 아니라 사건을 기다린다]'(N분 지켜보기 금지 · 보고·권하는 요청에도 시간을 쓰지 않음).
- tests/test_ladderedit.py(예제 .gxw로 네 가지) · tests/test_aiteam.py(기본 팀 · 모두 바쁠 때). **확인 전**: 실제 앱 화면(미리보기는 이 PC의 진짜 공장·AI에 붙을 수 있어 안 띄움 — node 문법 확인만) · 실제 AI 여럿이 동시에 도는 것 · 실제 AI가 gxw_ladder_edit·expect를 쓰는 것. **앱을 다시 켜야 적용.**

## AI 팀을 기본 동작으로 · 래더 그대로 프로젝트의 회로 단위 고침 · 사건 기다리기 (2026-12-01)
- **AI 팀 = 지휘 한 명 + 일이 몰리면 '작업 N'**(사용자: "지휘 세션 말고는 굳이 업무를 분할할 필요 없이 일이 몰리면 한꺼번에 다 일하는 구조로 … AI팀 버튼을 따로 두는 것도 무슨 의미"):
  `aiteam.DEFAULT_MEMBERS` = 지휘 하나(범위로 나눈 조작·창고·조립·QC 팀원은 없앴다). `Team._pick` = 범위로 고르지 않고 쉬는 팀원 가운데 앞사람(지휘가 쉬면 지휘), 모두 바쁘면 `HELPER` '작업 N'을 `ai_team_max`(max_parallel)까지 더 띄운다.
  `Team.user_says` = 받는 사람이 일하는 중이면 그 팀원의 다음 도구 답에 바로, **모두 바쁘고 더 못 띄우면 줄 세우지 않고 일하는 팀원에게 바로**(덧붙인 말이 적은 쪽 · 같으면 지휘).
  `waiting_note(name)` = 그 팀원에게 안 읽힌 사용자의 말이 있나 → agenttools `_note_waiting`이 보고 gxw_watch 등이 일찍 돌아와 읽는다. `_recent_text` = 앞서 끝난 요청·보고 3개를 새 일에 붙인다("그거 말고 반대로"가 통하게).
  app.py `team_info`·`team_save`·`team_send`·`team_poll`·`team_stop` · `_halt_agent`가 팀이 도는 중이면 팀도 멈춘다(직접 위치 보정 등). [AI 팀] 단추는 없애고 기본 동작으로 — 화면(`web/aiteam.js`)은 다른 세션이 하는 중.
- **래더를 그대로 돌리는 프로젝트는 래더를 회로 단위로 고친다**(사용자: "레더 고치는데 왜 굳이 csv를 찾는거임? 이전에 이런거 없이도 잘했잖아"): `Api._ladder_only()` = 지금 래더에 flowgen의 '단계 복사' 설명문이 하나도 없음(사용자의 .gxw·CSV — intel_twin 등).
  `Api.agent_project_note()` = 그런 프로젝트면 AI의 할 일 글 끝에 "[이 프로젝트는 래더를 그대로 돌린다 …] gxw_program {find} → gxw_ladder_edit · 설계 도구는 막힘 · CSV를 달라고 하지 말 것 · 단계는 래더의 단계 레지스터를 gxw_read_devices·gxw_watch로".
  새 도구(mcp_server): **gxw_program**(read — 인자 없으면 큰 프로그램은 차례(설명문)만 · `find`(장치 · 장치 이름 · 설명문의 말) · `from`/`to` = 그 회로만) · **gxw_ladder_edit**(control — `edits[{step, action replace|insert_before|delete, il}]` + note, 회로 단위, 편집본 저장 · [되돌리기]).
  설계를 쓰는 도구(`aiteam.is_design_write`)는 래더 그대로 프로젝트에서 `LADDER_ONLY`로 거절(`ladder_overwrite`로만 넘음), gxw_design_get의 답 앞에도 그 글.
  화면(items.js): AGENT_NOW·AGENT_DID('래더를 고쳤습니다 — note · N곳')·AGENT_DOING·AGENT_TEST에 두 도구 · `qaAgentDiagOnly` 뒤 이어서 시키는 글에 '래더 그대로 프로젝트면 gxw_program find → gxw_ladder_edit'.
- **시간이 아니라 사건을 기다린다**(사용자: "시간을 정해두면 의미없이 시간만 보내게 되는 일이 잦아지잖아, 시간을 정해두지 말고 의도했던 event가 일어나는 것을 기다리고 결과를 보고 즉시 공정, 레더 등을 수정하거나 재시작하게 해"):
  `gxw_watch {expect[{device, value, op, within(기본 20 · 1~300초), what}]}`(12개까지) = 사건을 차례로 맞춰(지금 값 또는 방금 지나간 짧은 펄스) 다 일어나면 곧바로 돌아오고, 한 사건이 within 안에 안 오면 `missed{event, dev, now, waited, index, of}`.
  expect를 주면 seconds는 필요 없다(예전 seconds 방식·문제면 일찍 돌아오기는 그대로). qaagent.PLAYBOOK '[시간이 아니라 사건을 기다린다 …]'·'[래더를 그대로 돌리는 프로젝트 …]' 문단 + 남아 있던 '10분쯤 지켜본다'(5-2의 ⑤) · '지켜볼 때 gxw_lost'를 expect로 확인 · missed면 그때 gxw_lost로 고침.
  화면: gxw_watch에 expect가 있으면 '기다리는 사건: what → what …' · 걸리는 시간 = within의 합.
- **확인한 것**: 파이썬 쪽 기존 시험 통과(AI 팀 25개 포함 · test_agent · test_agentnote · test_agentguide) · items.js 문법(node --check). **확인 전**: 새 도구의 시험과 팀 화면은 다른 세션이 하는 중 · **실제 앱·실제 AI로는 확인 전 — 앱을 다시 켜야 적용.**

- **끊긴 AI 일 이어 하기**(같은 날, 사용자: "앱이 꺼졌으면 다음에 다시 켰을때 끊어진 작업을 이어서 하게 할거냐고 물어보게 … 이어서 하겠다고 하면 다시 ai에게 이어서 하도록 지시"):
  `Api._team_pending_save`(team_send · team_poll마다 — 아직 안 끝난 사용자 요청과 덧붙인 말을 `data/ai_pending.json`에, 끝나거나 사용자가 멈추면 빠짐; 끌 때(shutdown `_closing`)는 지우지 않고 팀의 AI 프로세스를 멈춤)
  → 다시 켜면 aiteam.js `teamResumeAsk`(3.5초 뒤, `Api.team_pending` — 같은 프로젝트일 때만)가 기록 창 위 `#teamResume`에 "끊긴 AI 일 N개 — 이어서 할까요?" [이어서 하기] = 요청마다 '끊긴 데서 이어서(지금 상태를 먼저 읽고 된 것은 다시 하지 말 것)'를 붙여 `teamAsk` / [이어서 하지 않기] = `team_pending_clear`.
  AI가 어디까지 했는지는 남기지 않는다(요청 글만). tests/test_ladderedit.py. **실제 앱에서 껐다 켜 묻는 것은 확인 전**(넣은 때 앱 AI 둘이 일하는 중이라 다시 켜지 않았다 — 다음에 켠 뒤부터 기록된다).
- **'처음부터 다시'가 OPC 장면을 실제로 되돌린다 · 막히면 시험을 막는다**(같은 날, 사용자: "event 기준으로 공정 길이 막혀서 진행이 불가하면 빨리 재시작 … 왜 자꾸 되지도 않는 환경에서 테스트를" · "알아서 factory io 재시작 버튼도 누르게"):
  원인 = `qa_restart`가 OPC 장면에서 `fio_control`의 skipped를 '되돌렸다'로 세어 **장면은 그대로**였다(막힌 팔레트가 남은 채 AI가 계속 시험). → `Api._restart_by_screen` = 래더 세움 → `fioview.run_toggle_reset`(도구 막대의 초록 ■을 진짜 마우스로 눌러 정지 → 같은 자리 ▶, 초록 단추로 확인)
  → 래더 그대로 프로젝트는 PLC 메모리 전부 0(강제는 그대로) → RUN. `gxw_start {signals}` = 래더의 시작 신호를 한 번 주면 `data/start_signals.json`에 프로젝트마다 기억해 다음부터 스스로(intel_twin: D9050 0.6초 펄스 · D9063 = 1 저장함).
  막힘: gxw_watch의 missed·hopeless → `api._blocked` → gxw_start 전에는 gxw_watch·gxw_takt·gxw_transfer_test·until 있는 gxw_burst 거절(mcp_server `BLOCKED_TOOLS`).
  **실제로 확인**(intel_twin): gxw_start → 장면이 처음 상태(컨베이어 위 팔레트 없음 · 탱크 빔)로, 신호까지 줘서 M0·M42 켜지고 zone 1·2가 투입 단계.
  **확인 전 · 남은 것**: 도구 막대가 찍힌 그림에 안 보일 때가 있다(같은 창인데 메뉴만 — 까닭 모름; 그때는 창을 앞으로 가져와 한 번 더 보고, 그래도 없으면 scene_not_reset으로 답한다) ·
  Factory IO의 **Reset 단추**(사용자: "reset the simulation 버튼도 … 알아서 누르게")는 아직 따로 누르지 않는다 — 자리를 재려고 다음 다시 시작 때 도구 막대 그림을 `data/fio_toolbar.png`에 남긴다(■ → ▶가 같은 일을 한다).
- **Reset(↺) 단추를 앱이 누른다**(같은 날, 사용자: "reset the simulation 버튼도 … 알아서 누르게" → "마저 붙여"): `fioview.green_boxes`(초록 ■의 자리와 폭) · `sim_reset` = ■에서 오른쪽으로 단추 둘(‖ 다음)이 ↺ — 이 PC의 실제 화면(창 1822 px: ■ 1245 · ‖ 1295 · ↺ 1345 · ⏱ 1395)에서 잼.
  `_restart_by_screen`은 Reset 한 번을 먼저, 못 누르면 ■ → ▶. gxw_start의 답 `reset_by`. **실제 확인**: gxw_start → "Reset(↺) 단추를 눌렀다" · Factory IO 통계의 Time elapsed가 17초로 다시 셈 · 실행 중(초록 ■) · OPC 연결 그대로 · 시작 신호 뒤 M0·M42 켜짐.
  도구 막대가 안 찍히던 까닭 = **DPI**: 이 PC는 150%라 DPI를 모르는 프로세스(시험용 python)의 PrintWindow는 창의 왼쪽 1214 px만 찍는다(도구 막대는 오른쪽). 앱 프로세스에서는 다 찍힌다 — 밖에서 화면을 볼 때는 `SetProcessDPIAware` + ImageGrab(scratchpad shot.py 방식).
  시험 중(PYTEST_CURRENT_TEST)에는 sim_reset·run_toggle_reset이 진짜 창을 누르지 않는다. Factory IO 왼쪽 아래에 통계 표시(FPS·Time elapsed)가 켜져 있었다 — 누가 켰는지 모름(이 기능의 클릭 자리와는 다름).
- **AI 도구 `gxw_fio_button {button: reset | stop_run}`**(같은 날, 사용자: "앱ai가 reset버튼도 활용하게 하라는 말(필요하면 ai도구 추가)이었는데"): 예전엔 Reset이 gxw_start 안에서만 눌렸다(장면 + PLC 메모리 + 시작 신호를 한꺼번에).
  이 도구는 Factory IO의 Reset(↺)(또는 ■ → ▶)만 누르고 PLC 상태는 그대로 — 떨어지거나 끼인 물건만 치우고 래더는 지금 단계에서 이어 갈 때, gxw_start가 scene_not_reset일 때 한 번 더. 막힘 표시를 푼다 · 팀 잠금은 'factory' · PLAYBOOK·AGENT_NOW/DID/TEST에 넣음.
  tests/test_ladderedit.py(가짜 단추). **앱 AI가 실제로 이 도구를 골라 쓰는 것은 확인 전.** 같은 날 '항상 위' 버그(단추를 누르려고 Factory IO를 잠깐 TOPMOST로 올린 사이 화면 붙이기가 앱을 그 뒤에 끼워 둘 다 항상 위가 됨)도 고침 — fioembed `_no_topmost` · fioview `PIN_UNTIL`.
- **공장이 서면 앱 AI가 스스로 고치고 다시 시작**(같은 날, 사용자: 원료가 가공기 앞에 쌓인 화면 — "공장 난장판인데 계속 돌리는데 일부러 이러는거냐" · "앱ai가 공정을 제대로 돌게 만들어야 하는 건데 자꾸 외부ai가 들어가게" ·
  "길막히거나 테스트에서 만족 안 되는 event 나오면 곧바로 수정하고 재시작하는 프로세스가 앱ai 자체적으로 시작되게 … 전에는 이 정도는 아니었는데"):
  **더 나빠진 까닭(내가 한 것)**: ① 보내는 길을 팀 하나로 바꾸면서 앱의 안내(`agent_guide_text` — 다시 시작하라 · 그만 보고 고쳐라)가 `_agent`(AI 한 명)만 봐서 **팀 AI에게는 하나도 안 갔다** ② 오늘 앱을 여러 번 다시 켜 "공장 전체를 맡김"이 6번 끊기고 이어졌다
  ③ 래더를 그대로 돌리는 프로젝트(intel_twin)는 원래부터 앱이 '공장이 섰다'를 몰랐다(줄 표가 없음 — 설계 프로젝트만 qaItemAuto가 자동으로 고치게 했다).
  고침: `Api._ladder_steps`(래더에서 단계 레지스터 = MOV 상수 셋 넘게 + = 비교에 쓰이는 D — intel_twin: D100~D1400 구역 단계 + FB 안쪽) · `_ladder_stalls`(0이 아닌 값에 `STALL_SEC` 90초 넘게)
  → AI가 일하는 중이면 `_ladder_guide`가 도구 답에 "[앱의 안내 — 공정이 섰다]"(보기 → gxw_program find → gxw_ladder_edit → gxw_fio_button reset · gxw_start → expect)를 붙이고 `_blocked`(시험 도구 거절) · `_hopeless`도 이것으로
  · AI가 쉬고 있으면 aiteam.js `teamStallWatch`(5초마다 `Api.ladder_stall_poll`)가 앱 AI에게 "[앱이 시킴 — 공정이 섰다]"로 시킨다(같은 막힘 3번까지 · `gx_item_auto` "0"이면 안 함 · 직접 위치 보정 중엔 안 함).
  `agent_guide_text`는 팀원(`_tl.member` → team.agents)에게도 안내를 준다. 할 일 글(agent_project_note)에 찾은 단계 레지스터 목록. tests/test_ladderedit.py.
  **확인 전**: 실제 공장에서 90초 기준이 정상 대기(하류를 기다리는 구역)를 막힘으로 잘못 보지 않는지 · 앱 AI가 이 안내대로 고치고 Reset하는 고리가 실제로 도는지.
- **고치고 시험했는데 또 실패하면 곧바로 다음 고리**(같은 날, 사용자: "바닥에 아이템이 떨어지지 않게 하라는 요청을 했으면 … 아이템이 또 떨어지면 원인 분석, 재가동 프로세스로 곧바로 넘어가야 할 거 아니냐 왜 넋놓고 가만히 있냐고"):
  ① mcp_server: 고치는 도구(`FIX_TOOLS` · gxw_scene_*)가 성공하면 `api._fix_at` → 그 뒤 gxw_watch를 expect/until 없이(시간만 채우는 지켜보기) 부르면 거절 — "이 고침이 맞았으면 일어나야 할 사건으로 확인하라"(missed면 막힘 → reset → 다시).
  ② aiteam.js `teamUnfinished`: 사용자가 시킨 일이 '아직 안 됨'(결론에 안 됐·일부만·실패 · 또/다시 떨어 · 여전히 · 확인 못 …)으로 끝나면 앱이 곧바로 "[앱이 이어서 n/3]"으로 다시 시킨다(reset → expect로 끊기는 곳 → 고치기 → 다시, 같은 고침 되풀이 금지) — 한 요청에 3번까지, gx_item_auto "0"·직접 위치 보정 중이면 안 함.
  tests/test_ladderedit.py. **확인 전**: 앱 AI가 실제로 이 고리를 끝까지 도는지 · 보고 글의 '아직 안 됨' 판정이 맞는지(정규식 어림).
- **이어 하기가 무엇을 잇는지 보이게**(같은 날, 사용자: 시킨 일이 "(이어서) ×8 공장 전체를 맡김"으로만 보인 화면 — "앱 껐다 켰을 때 뭘 이어서 하는지를 제대로 보여줘야 할 거 아니냐"):
  `_team_pending_save`가 겹친 "(이어서)"·이어 하기 머리말을 떼고 처음 요청만(shown · text) + `resumed`(몇 번 이어 했나) + `last`(끊기기 직전 그 팀원 AI가 한 말 3줄). 묻는 상자는 요청 이름 굵게 · "(앞서 N번 이어 함)" · "끊기기 직전: …",
  이어서 하면 AI에게 그 말을 "[끊기기 직전 AI가 한 말 — 여기까지 하고 있었다]"로 주고 기록 줄은 "(이어서 N번째) 요청 — 끊기기 직전: …". tests/test_ladderedit.py.
- **AI 연결이 한도에 걸리면 앱이 스스로 시키지 않는다**(같은 날, 사용자: "You've hit your 5-hour limit"가 수십 줄 쌓인 화면 — "얘 왜이러나"):
  원인 = `teamStallWatch`가 5초마다 보는데 시킨 일이 한도로 곧바로 실패해 또 시켰고, 선 장치들의 **묶음**을 열쇠로 세어 장치가 하나 더 서면 새 막힘으로 보고 3번 한도가 처음부터였다.
  고침: aiteam.js `teamLimitCheck`(보고 글의 hit your … limit · usage limit · rate limit · not logged in … → `TEAM.limitUntil` = 'resets 12:40pm'의 시각 또는 30분, 알림·기록 한 줄) · `teamLimited()`면 공정이 섰음 · 아직 안 됨 · 진단만 잇기를 모두 쉼 ·
  공정이 섰음은 **장치마다** 3번 · 한 번 시킨 뒤 90초는 안 시킴. aiteam.py `Team.LIMIT_RE` → `limit_until` 20분 동안 새 팀원을 안 띄우고 큐의 일은 실패로(사용자가 직접 말하면 한 번은 해 봄). tests/test_aiteam.py.

## AI 해설(학습)과 QA 세션(공장)의 역할 나누기 · 래더 우클릭 학습 (2026-12-07)
사용자: "ai해설의 ai는 학습을 위한거고 qa세션의 ai는 공장 qa를 위한거니까 역할을 겹치게 하지 마" · "ladder에서 우클릭해서 해당 부분에 대한 설명을 자세하게" · "우클릭으로 해당하는 설비의 factoryio로 이동시켜 보면서 학습".
- 예전의 `#tutorPane.agent-ok`(설계가 있는 프로젝트면 QA 밖의 입력칸도 공장 AI에게)를 **없앴다**. QA 밖 = 늘 해설 AI(`tutorFollow`, 도구 없음), 고치기 단추(문제 고치기·설계 고치기·자동 시운전 …)와 QA 기록은 안 보인다. QA 중 = 공장 AI만.
  공장을 고치는 일(`qaAgentAsk`)을 QA 밖에서 부르면(설비 설정·흐름도 등) QA 세션을 켜고 거기서 한다. 지침도 나눔: `prompts.tutor_system`(teaching only) · qaagent.PLAYBOOK '[너의 역할 — 공장 QA]'. **해설 패널에 고치는 기능을 다시 넣지 말 것.**
- `web/learn.js` — 래더 우클릭: 이 접점·명령 / 이 회로 / 고른 회로 여러 개 **자세히 설명**(tutor 주제 `detail`, `rung_to` = 범위의 끝 — 앞뒤 회로·그 장치를 바꾸고 쓰는 다른 곳까지) · 왜 켜졌나 · **Factory IO에서 보기**(그 회로의 장치마다 → 화면 창 + 배치도 + 카메라 `learnGo`).
  장치 → 설비는 `project_layout`의 `devs`(OPC 장면은 장면 파일 `<OPCClientDA>`의 항목 열쇠로). OPC 장면은 카메라를 앱이 못 바꿔 배치도 표시만. tests/test_learn.py.
  사본 미리보기(가짜 Api)에서 진짜 우클릭으로 확인. **확인 전**: 실제 AI의 설명 · 실제 Factory IO 카메라 이동.
- **OPC 장면의 카메라**: Factory IO 웹 기능(app.web_server)은 이 PC의 라이선스(Modbus and OPC — Player.log)에서 안 열린다(2026-12-07 시험, auto.cfg 되돌림). intel_twin의 OPC 칸 256개는 꽉 찼고, 래더에 안 나오는 장치가 이어진 칸은 Z13_USED_CNT(D1413, 숫자 표시기 'store num') 하나 → 사용자 허락으로 그 칸(Item255)을 Camera Position에 이었다: `factoryio.opc_camera` · 항목 GXW_CAMERA = 매핑 opc_tags의 D9990 · `Api._opc_camera`·`scene_camera`가 그 장치에 카메라 번호를 쓴다. 실제 앱에서 우클릭 X47·Y61·X103 → 카메라 47·95·37로 맞게 감. 되돌리기 = 장면·매핑의 `.bak-before-camera`(store num 표시기는 PLC와 끊김). 래더 우클릭을 밖에서 확인 = gxw_app_view open learn·learn_pick.
- **옮겨 간 설비를 배치도에서 강조**(사용자: "어디부분인지 직관적으로 확인하기 힘들다"): learn.js `learnShow`·`learnPaint` — 그 설비를 가운데·크게, 나머지는 조금 흐리게(`.sc-map.learn-on`), 맨 위에 파란(강조색) 모양 + 얇은 고리 + 작은 이름표 `.learn-hi`(처음의 빨강·큰 이름표·계속 퍼지는 고리는 "너무 강하잖아"), 아래 줄에 '지금 보는 곳' + [강조 끄기](배치도를 눌러도 지워짐). 실제 앱에서 확인.
- **Factory IO 화면 창의 자리·크기는 사용자가 맞춘 그대로**: `learnPlace`는 맞춘 적이 없을 때만 자리를 잡고(화면 밖이면 크기는 두고 안으로만), `fvSave`는 닫힌 창(크기 0)으로 저장을 덮지 않는다(예전엔 창을 닫으면 크기를 잃었다). 사본 미리보기에서 닫기·다시 열기·다시 읽기 확인.
- **Factory IO 화면 창 밖을 누르면 창을 접는다**(app.js `FV_OUT` — 래더·해설 패널·단계 막대·탭; 도구 모음·메뉴·대화 창·떠 있는 다른 창과 QA에 붙어 있을 때는 빼고). 예전의 '누른 쪽이 위로'(over-fio)는 없앴다.
- **해설: 방금 한 질문을 입력칸 바로 위에**(`#tutorNowQ` · app.js `tutorNowQ`·`tutorGoQ`): 보내는 순간 목록도 그 질문으로 내려가고, 긴 답이 오면 질문이 목록 맨 위에. 누르면 그 질문 자리로. QA 중에는 안 보인다.
- **래더의 잘린 주석 전체 보기**(learn.js `.ld-tip` · `learnCmts`): 접점·코일에 마우스를 올리면(0.2초) 장치마다 주석 전체(비교·MOV처럼 주석을 안 그리는 것도), 우클릭하면 메뉴 맨 위에. 안 잘린 주석에는 안 뜬다.
- **해설 목록 = 질문 하나에 상자 하나**(app.js `tutorTurn`·`tutorFormat`, `.tq`; 사용자: "중구난방이고 뭐가 질문이고 대답인지 직관적으로 알수가 없다"): 시간 순서(새 것이 맨 아래), 위 파란 줄 = 질문 N(이어 물은 것은 "이어서"), 아래 = 답. 새로 물으면 지난 답은 접힘(질문 줄을 누르면 폄). 답은 제목·점·"해 보기" 상자로, "그림을 못 보냄" 안내는 한 번만.
  질문 줄의 [이어 묻기](`tutorPick` — 지난 질문까지의 대화에서 갈라져 이어 묻기) · [↩ 스텝 N 회로](`tutorGoHome` — 물을 때 고른 회로로, 이어 물은 질문도 처음 회로). 화면을 다시 읽으면 해설 대화가 사라진다 — 사용자가 해설을 보는 중에는 앱 화면을 다시 읽지 말 것.

## 회로 설명 — 래더 오른쪽에 어떤 장비의 어떤 움직임인지 (2026-12-07) — `rungnote.py` + `web/rungnote.js`
사용자: "덩어리 회로가 어떤 장비의 어떤 기능을 하는 회로인지 … 레더 오른쪽에" → "설명들이 직관적이지 못한데, 어떤 장비의 어떤 움직임을 위한건지".
- 래더 도구 모음 [회로 설명] `#rnBtn`(`gx_rungnote`, 기본 끔) → 래더가 그 폭만큼 줄고(ladedit.js `ldFit`의 `rnWidth`) 회로마다 한 칸(굵은 줄 = 어떤 장비가 무엇을, 아래 = 언제). 모니터 모드에서만.
- `rule`(AI 없이, 늘): 장치 이름을 우리말로(`WORDS`) · 내부 신호만 켜는 회로도 그 신호가 결국 움직이는 장비로(`Ctx.drives`) · 이름의 "STEP30 2축조립"으로 단계의 뜻(`Ctx.labels`).
- AI(단추를 눌렀을 때만 — 보이는 회로 / 전체, `BATCH` 30개씩): "<기계> — <움직임>". `data/rungnotes/<매핑 이름>.json`에 저장, 회로(명령·이름)가 같으면 다시 안 묻는다. 설명 쓰는 법을 바꾸면 `VERSION`을 올린다. intel_twin 32개로 확인(15개에 약 15초).
- **회로에 나오는 X·Y·M·D·C·T의 뜻**(사용자: "d레지스터 같은 값에 대한 의미" · "M 릴레이 · T 타이머 · X Y 입출력도 동일하게"): 설명 칸 아래 목록 `.rn-d` — 뜻 + 지금 켜짐 / 지금 값의 뜻 / 타이머 지난 시간(`rnLive`, 보이는 칸만 0.5초마다). 파이썬 `rung_devs`·`all_devs`, AI는 `SYSTEM_D`·`prompt_devs` → 저장 파일의 `_devs`(그 장치의 이름이 그때와 같을 때만 씀).
- **HMI · SCADA의 어느 메뉴인지**(사용자: "hmi의 어떤 메뉴값인지도"): 장치 뜻 아래에 'HMI › 값 › 디바이스 보기 … 입력칸'(hmi.js `hmiPlaces` — 앱의 HMI 정의에서, AI 없음), 누르면 `hmiGo`가 그 쪽을 열고 깜빡인다. 설명 글에서 SCADA·HMI는 우리말로 바꾸지 않는다.
- **왼쪽·오른쪽이라 쓰지 않는다**(사용자: "원료 종류나 … 위치를 그려볼수 있는 표현으로"): 저장 파일의 `_guide`(이 공장에서 부르는 말 — AI에게) · `_lr`. intel_twin: L = 파랑·초록 라인 · R = 금속 라인.

## 설비 설정 창 = 래더로 본 설비 (2026-12-07) — `ladequip.py` + `web/ladequip.js`
사용자: "설비 설정 탭은 기능을 하지 않는것 같다 … 현재 앱에서 적절한 역할을 할수 있도록". 원인 = 창이 Modbus 태그와 공정 설계만 읽어 OPC 장면 + 래더 그대로(`_ladder_only`)인 intel_twin에서는 설비 0대, 설계로 적용하면 사용자 래더를 덮을 수 있었다.
- `_ladder_only`면(`EQ.ladder`) 탭 셋: **설비**(배치도 → 누르면 출력마다 켜지는 조건 ✓/✕와 지금 안 맞는 것 · 2초 켜 보기/켜 두기/꺼 두기 · 관련 시간·값 · 래더/Factory IO로 · AI에게) · **시간 · 값**(타이머·기준값을 고쳐 바로 적용, 되돌리기) · **Factory IO**(원료 공급기·센서). 설계가 있는 프로젝트는 예전 그대로.
- 말은 회로 설명(rungnote)의 장치 뜻. API equip_ladder · equip_values · equip_values_set · equip_pulse. `_design_commit`·`part_design_apply`·`sort_set`은 래더 그대로 프로젝트에서 거절(LADDER_KEEP). tests/test_ladequip.py.
- 사본 미리보기(실제 데이터, 공장에 안 붙음)에서 확인. 실제 앱에서 설비 탭·창고 탭이 뜨는 것까지 확인(출력 켜 보기 · 값 바꾸기 · 출고 단추는 실제 공장에서 안 눌러 봄).
- **창고 탭**(`Book.warehouses`·`next_steps`, API equip_warehouse, ladequip.js `wh*`): HMI 정의의 창고 칸(rack) 하나 = 창고 하나. 그 재고표를 만지는 프로그램(zone7·8 …)의 단계·알람·수량·단추를 모으고, 단계마다 '다음으로 넘어가려면'을 래더 조건으로. 칸을 누르면 출고 · 재고표만 고치기(장치 쓰기). 설계의 창고 칸(stacker.py, D1000번대)은 이런 프로젝트에 쓰지 말 것 — 그 번지를 다른 설비가 쓴다.
- **자동 출고**(`shiprule.py`, API ship_get·ship_set, `data/autoship/`, ladequip.js `shp*`): 창고 탭에서 품목마다 'N개 이상이면 출고' + 실행 방법을 사용자가 고른다 — 래더에 넣기(설명문 '자동 출고 시작 …'~'자동 출고 끝' 덩이만 덧붙임, 기존 회로 그대로, 기준 개수는 W100~ — 리셋이 D를 통째로 지워서; 앱이 1초마다 지켜 줌) | 앱이 출고 단추를 대신 누르기. 처음엔 모두 꺼짐. tests/test_shiprule.py. **실제 공장에서 켜 본 것은 아직.**
