# 앱이 장면 파일(.factoryio)을 묻지 않고 고치지 않게 — 2026-11-30

계기: 다른 사람의 OPC 장면(twin_pj_2)을 열어 [Factory IO 다시 열어 연결]·QA를 켜자 앱이 묻지 않고 위 카메라 110대(`_ensure_top_cams`)와
Modbus 제어 태그(`scene_wire_controls`)를 넣었다. 드라이버도 Modbus로 바꿀 수 있었다(`fiorefresh.set_modbus_server_driver`).

## 장면 파일을 쓰는 길 (조사)

| 쓰는 함수 | 부르는 곳 | 분류 | 바꾼 것 |
|---|---|---|---|
| `factoryio.add_top_cameras` (+ `wire_controls`) | `Api._ensure_top_cams` ← `scene_info(cams=True)`(장면을 골라 열기) · `qa_start` | **(b) 자동** | 설정 `scene_edit`을 따름 |
| 〃 | `scene_top_cameras` ← 화면 `camTopMake`(설비를 눌렀는데 위 카메라 없음 — 첫 만들기는 확인 창 없음) | **(b) 자동** | `auto=True`로 부름 → 설정을 따름 |
| 〃 | `scene_top_cameras` ← [카메라 촘촘히] · 높이가 바뀐 위 카메라 다시 만들기(확인 창) | (a) 단추 | 그대로 + 기록 |
| `factoryio.wire_controls` | `scene_wire_controls` ← `link_auto`([자동으로 연결하기]의 한 차례) · `qa_start` | **(b) 자동** | `auto=True` → 설정을 따름 |
| 〃 | `scene_wire_controls` ← `camWireOffer`·`wireControls`(확인 창) | (a) | 그대로 + 기록 |
| `fiorefresh.set_modbus_server_driver` | `Refresh._main`(새로 고침) | **(b) 자동** | 설정을 따름 · OPC/다른 드라이버 장면은 절대 안 함 · ask면 `fio_refresh_start`가 시작 전에 묻는다 |
| `factoryio.write_settings` | `pace_apply` ← 화면 `qaPaceAuto`(QA가 스스로 Emitter 간격) | **(b) 자동** | `auto=True` → 설정을 따름 |
| 〃 | `pace_apply`(단추) · `part_settings_apply` · `mat_emitter_apply` · `design_fix_apply`(수정안 적용 — AI 수정안 자동 적용 포함) · agenttools | (a)/AI | 그대로 + 기록 |
| `add_area_cameras` · `add_camera` · `move_camera` · `remove_camera` | 카메라 막대 단추 · 배치도 우클릭·끌기 | (a) | 기록 |
| `add_parts` · `add_emitter` · `agenttools.move_parts/move_part/remove_part` · `make_reversible` · `wire_tags` · `unwire_tags` | 설비 추가·자리 맞추기·센서·흐름 옮기기 단추, AI 도구(gxw_scene_*) | (a)/AI | 기록(AI는 who = ai) |
| `scene_open_check`의 백업 되돌리기 | 설치 뒤 Factory IO가 못 열었을 때 | 자동(복구) | 기록 |
| `worksave.restore`의 장면 되돌리기 | 세이브 불러오기에서 사용자가 '되돌리기' 고름 | (a) | 기록 |
| `scene_swap` | 설계·흐름도 파일만 복사(장면 파일은 안 씀) | — | — |

## 바꾼 것

- **새 `gxw_ladder/sceneguard.py`** — 모든 장면 고침의 문:
  - `check(path)`: Factory IO 기본 장면(Program Files … Real Games)·읽기 전용 파일이면 `PermissionError`.
  - `before(path)`: check + 이 세션에서 그 파일을 처음 고칠 때 옆에 `<이름>.factoryio.gxw-orig-날짜시각` 백업(이름을 `.bak-*`와 다르게 해 기존 백업 규칙·시험과 안 겹침).
  - `record(path, what)`: `data/scene_edits.log`(JSON 한 줄씩, 400줄까지) — 때·장면·무엇(`WHAT_KO`)·누가(`actor`: user | auto | ai)·백업. 시험 중엔 앱의 진짜 data에 안 쓴다.
  - `write_bytes`(통째 쓰는 길용) · `recent` · `restore(id)`(세션 백업으로 — 지금 모습은 `.gxw-undo-…`로 남김).
- `gxw_ladder/factoryio.py`: `_swap`이 `before`/`record`를 부르고, 쓰는 함수 8개(wire_controls · add_area_cameras · _camera_edit · make_reversible · unwire_tags · wire_tags · add_parts(out 포함) · write_settings) 첫머리에 `_guard(p)`(임시 파일·백업을 만들기 전에 거절).
- `agenttools.py`: move_part · move_parts(out 포함) · remove_part가 check + `sceneguard.write_bytes`. 동작은 그대로.
- `fiorefresh.py`: `set_modbus_server_driver`가 `_guard` + `_swap`으로 / `Refresh._main`은 `api._scene_auto(path, "driver")`가 yes일 때만 드라이버를 바꿈(그 Api에 없으면 예전대로 — 시험용 가짜 Api).
- `mcp_server.py`: 도구 호출을 `sceneguard.actor("ai")`로 감쌈(기록에 'AI').
- `app.py`:
  - 설정 `scene_edit`("ask" 기본 | "auto" | "never") · `scene_edit_ok`(장면마다의 대답).
  - `_scene_auto(path, kind)` → yes | no | ask. **늘 no**: OPC 프로젝트의 장면(`mapping.opc_tags` + 같은 장면) · CurrentDriver가 Modbus 서버도 '없음'(0)도 아닌 장면 · 기본 장면.
  - `_scene_ask_add` / `_scene_ask_payload`(화면이 물을 글) · `scene_edit_answer(path, yes)` · `scene_edit_forget` · `scene_auto_apply(path)`(대답 뒤 미뤄 둔 제어 태그·위 카메라) · `scene_edits(path, limit)` · `scene_edit_undo(id)`.
  - `_ensure_top_cams` · `scene_wire_controls(path, auto)` · `scene_top_cameras(path, auto)` · `pace_apply(interval, auto)` · `fio_refresh_start`(ask + 드라이버를 바꿔야 하면 시작 전에 `scene_ask` + `retry`) — 결과에 `scene_ask`.
  - `link_auto`·`qa_start`는 `auto=True`로 부르고 결과에 `scene_ask`. 건너뛴 차례의 글: "장면 파일은 고치지 않았습니다(설정 → …에서 허락하면 이어 줍니다)".
  - `sceneguard.configure(DATA)`(Api.__init__), `scene_open_check`의 되돌리기도 기록.
- `worksave.py`: 세이브의 장면으로 되돌리기를 `sceneguard.write_bytes`로(기록).
- 화면:
  - 새 `web/sceneedit.js` — `sceneAsk`(장면마다 한 번 확인 창: 무엇을 넣는지 · 백업 · 되돌리는 곳; [확인] → `scene_edit_answer` + `scene_auto_apply` → 필요하면 `fioRefresh`; 새로 고침에서 물었으면 대답을 적고 새로 고침을 다시) · 설정의 [최근 장면 고침] 표 + 줄마다 [되돌리기] · [대답 지우기].
  - `web/common.js` `api()`: 결과에 `scene_ask`가 있으면 `sceneAsk`.
  - `web/index.html`: 설정에 'Factory IO 장면 파일' 묶음(select `data-set="scene_edit"`, 단추 둘, 안내, `#sceneEditsList`) + `<script src="sceneedit.js">`.
  - `web/app.js` `camTopMake`: 확인 없이 부르는 첫 만들기는 `auto`. `web/trig.js` `paceGo(…, auto)` · `qaPaceAuto`는 auto.
  - `web/app.css` `.se-table`(변수만) → `tools/make_dark.py` 다시 돌림(`web/dark.css`).
- 시험: 새 `tests/test_sceneguard.py`(7개) · `tests/test_fioview.py`의 '장면을 열면 위 카메라' 시험은 auto 설정으로(+ DATA 임시 폴더) · `tests/test_lesson.py`의 가짜 `scene_wire_controls`가 `auto` 인자를 받게.

## 확인한 것
- `test_sceneguard.py`: ask = 열기·QA 길·위 카메라·제어 태그 모두 파일 그대로(바이트 비교) + `scene_ask` → 대답 yes → 넣음 · 기록(who auto) · 세션 백업 = 처음 모습 · [되돌리기]로 처음과 같은 바이트 / no·never = 안 고침 / auto = 예전처럼 / OPC 프로젝트·다른 드라이버(7) 장면 = auto여도 안 고침, 단추(auto=False)는 함 / 새로 고침: ask면 시작 전에 물음, no면 드라이버 그대로, yes면 Modbus로 / 기본 장면 경로·읽기 전용 파일 거절(파일·임시 파일·백업 안 남음) / AI 도구 move_parts가 세션 백업 + 기록(who ai).
- 전체 시험(test_mcp 빼고, test_mcp_tools_survey_and_register 빼고): 386 통과 · 8 건너뜀. `node --check` sceneedit.js · common.js · app.js · trig.js.

## 확인 전
- 실제 앱 화면: 확인 창 글 · 설정 묶음 · [최근 장면 고침] 표의 모습(앱을 켜지 않았다 — 미리보기도 안 함).
- 실제 Factory IO: 대답 뒤 `scene_auto_apply` → 새로 고침 흐름(예전과 같은 함수들이라 될 것으로 봄).
- 되돌리기는 '그 세션의 그 파일 첫 고침 전'으로 — 고침 하나하나를 따로 되돌리지는 못한다(여러 번 고친 뒤 되돌리면 그 세션의 고침이 모두 돌아간다). 함수마다 따로 만들던 `.bak-*` 백업은 그대로 남는다.
- 기본값이 ask라 예전처럼 '묻지 않고 위 카메라부터'를 원하는 사용자는 설정을 '묻지 않고 고치기'로 바꿔야 한다.
- `design_fix_apply`의 장면 설정(AI 수정안)은 QA 자동 적용일 때도 그대로 쓴다(AI가 한 명시적 고침으로 보고 기록만 남김).
