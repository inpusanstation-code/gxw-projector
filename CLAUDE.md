# GXW Ladder

공통 지침은 상위 폴더의 `..\CLAUDE.md`(새 앱 인수인계서)에 있다. 이 파일에는 이 앱에만 해당하는 것을 적는다.

**이어서 할 일은 `HANDOFF.md`**(Twin-Cell-ASRS 연속 운전 — 지금 구성 · 막힌 곳 · 남은 일 · 일하는 법).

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
- **전문가 모드**(설정 `expert`, 기본 끔 — 단계 막대 오른쪽 단추): 끄면 `body.simple` = 메뉴 막대·도구 모음·내비게이션·문서 탭·F키 도구 모음·워치를 숨기고,
  RUN·AI 해설·업데이트·사용법·설정 단추만 단계 막대로 옮겨 온다(`FL_MOVE`, 켜면 제자리로). 기능·단축키는 그대로다. 아래에 적힌 GX Works2 모양 화면은 모두 전문가 모드의 것.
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
  첫 설치 때 앱 폴더에 `GXW Ladder.lnk`(wscript start.vbs, .gitignore). 업데이트 후 다시 시작도 start.vbs로(`updater.restart_command`). `start.vbs`도 ASCII + CRLF.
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
