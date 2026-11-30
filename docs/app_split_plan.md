# app.py 나누기 계획 (실행 전 — 계획만)

숫자는 `python tools/api_inventory.py --dead --md docs/app_split_inventory.md`로 만든 것(손으로 세지 않음). 메서드별 목록은 `docs/app_split_inventory.md`.

## 지금 모양 (2026-11-30, 팀 사본 기준)

- `app.py` 6,522줄 — 그 가운데 `class Api` 하나가 **메서드 300개 · 5,884줄**(90%). 나머지는 상수·`DEFAULTS`(설정 기본값)·`Settings`·`_il_text`·`main()`.
  (인수인계서의 '약 12k줄'은 예전 숫자이거나 다른 사본이다 — 이 사본에서 다시 셌다.)
- 화면(web/*.js)은 `pywebview.api.<이름>(…)`으로 Api의 **공개 메서드 이름**을 직접 부른다. MCP 도구(`mcp_server.Control`)·`agenttools`·`qaagent`·`aiteam`·`tutor`·`fiorefresh`·`trial`·`worksave`도 `api.<이름>`·`api._<내부>`를 부른다.
- 시험은 `app.DATA`·`app.SETTINGS_FILE`·`app.MAPS`·`app.EDITS`(·`app.LESSONS`)를 **모듈 전역으로 바꿔 끼운다**(15개 파일, DATA 27곳). 메서드 안에서 전역 이름으로 읽기 때문에 지금은 먹는다.
- Api 인스턴스 속성(`self._…` 대입)이 183곳 — 영역끼리 상태를 많이 나눠 쓴다(`_rt`·`_loaded`·`_settings`·`_mcp`·`_rec`·`_qa_cache`·`_design*`…).

### 영역별 크기

| 영역 | 새 모듈 | 메서드 | 줄 | 화면이 부르는 공개 메서드 | 시험이 부르는 공개 메서드 |
|---|---|---:|---:|---:|---:|
| 공정 설계·흐름(spec·flow·mat·창고·템플릿·분류) | `api_design.py` | 76 | 1669 | 39 | 10/51 |
| QA 세션·아이템 추적·시운전 | `api_qa.py` | 30 | 869 | 20 | 12/20 |
| 장면 편집(.factoryio)·배치·카메라 | `api_scene.py` | 31 | 815 | 26 | 17/27 |
| Factory IO 연결·화면·OPC·Modbus·자동 세팅 | `api_fio.py` | 34 | 589 | 24 | 14/25 |
| 설정·창·기타(init·shutdown·직접 위치 보정·옵코드 학습) | `api_misc.py` | 34 | 434 | 15 | 5/18 |
| 작업 세이브·내보내기·PLC 상태 이어 하기 | `api_worksave.py` | 18 | 398 | 10 | 7/10 |
| 프로젝트 열기·I/O·편집·변환 | `api_project.py` | 23 | 349 | 15 | 6/15 |
| AI 팀·자율 QA 에이전트·MCP | `api_agent.py` | 17 | 300 | 11 | 0/12 (test_agent·test_aiteam은 모듈을 직접 시험) |
| AI 연결·해설·레슨 | `api_ai.py` | 19 | 238 | 15 | 7/16 |
| PLC 실행·장치 | `api_plc.py` | 9 | 94 | 7 | 3/7 |
| 문제 고치기(fixer) | `api_fix.py` | 4 | 78 | 4 | 4/4 |
| 업데이트 | `api_update.py` | 5 | 51 | 4 | 0/4 (test_updater는 updater.py를 직접) |

영역은 메서드 이름의 앞머리로 정했다(`tools/api_inventory.py`의 `RULES`). 경계에 걸린 것(예: `scene_spec_*`는 설계, `scene_*`는 장면, `design_fix_*`는 설계)은 옮길 때 사람이 다시 본다.

## 방법: 믹스인(mixin) — 하위 객체는 쓰지 않는다

```python
# app.py (마지막 모양)
from api_project import ProjectMixin
from api_plc import PlcMixin
...
class Api(ProjectMixin, PlcMixin, FioMixin, SceneMixin, DesignMixin, QaMixin, AgentMixin, AiMixin,
          WorksaveMixin, FixMixin, UpdateMixin):
    def __init__(self): ...       # 상태 초기화는 한곳에(지금 그대로)
```

- **pywebview가 그대로 본다**: `js_api` 객체의 메서드는 상속한 것도 노출된다(`dir()`로 훑는다). 화면 쪽 `pywebview.api.qa_state()` 이름이 안 바뀐다 → web/ 수정 0.
- **하위 객체(`self.qa = QaApi(self)`)는 쓰지 않는다**: 화면 호출이 `pywebview.api.qa.qa_state`로 바뀌어 JS 수백 곳 + MCP·agenttools·시험의 `api.<이름>`을 모두 고쳐야 한다. 또 pywebview가 속성 객체를 따라 들어가 노출하는 방식이 판마다 달라 위험.
- 믹스인은 상태를 갖지 않는다(`__init__` 없음). 모든 상태는 `Api.__init__`에 그대로 — 영역끼리 `self._rt`·`self._settings`를 지금처럼 나눠 쓴다(이번 일의 목적은 '파일 나누기'이지 설계 바꾸기가 아니다).
- 같은 이름이 두 믹스인에 생기면 앞 클래스가 이긴다(MRO) — 옮길 때마다 아래 '중복 검사'를 돌린다.

### 모듈 전역(DATA·MAPS…) 문제 — 먼저 풀 것

메서드를 다른 파일로 옮기면 그 안의 `DATA`는 **그 파일의** 전역이 된다 → 시험의 `monkeypatch.setattr(app, "DATA", tmp)`가 먹지 않아 시험이 진짜 `data/`에 쓴다(가장 큰 위험).

해법(0단계):
1. `apppaths.py` 새로 — `BASE, DATA, SETTINGS_FILE, MAPS, EDITS, LESSONS, OPCODE_FILE …`. 믹스인은 `import apppaths as P` 후 **`P.DATA`로 읽는다**(`from apppaths import DATA` 금지 — 값이 복사된다).
2. `app.py`도 `P.DATA`로 바꾸되, 예전 이름(`app.DATA`)은 남긴다. 단 남긴 이름을 바꿔 끼워도 효과가 없으므로,
3. **시험의 바꿔 끼우기를 한곳으로**: `tests/conftest.py`에 `app_api(tmp_path, monkeypatch)` 고정구(fixture) — `apppaths`와 `app` 양쪽을 바꾸고 `Api()`를 만들어 주고 끝에 `shutdown()`. 15개 파일의 제각각인 `api` 고정구를 이것으로 바꾼다(한 커밋, 동작 변화 없음).
4. 지킴이 시험: 옮긴 모듈 소스에 `from apppaths import (DATA|MAPS|…)`가 없는지 정규식으로 검사.

## 순서 (단계마다 앱이 켜지고 전체 시험이 통과해야 다음으로)

각 단계 = 한 커밋 · `git diff --stat`으로 app.py에서 빠진 줄 수 = 새 파일에 든 줄 수(±import)인지 확인 · 전체 시험 · 앱 켜서 래더 화면·QA 세션이 뜨는지 눈으로.

0. **바탕**: `apppaths.py` + conftest의 `app_api` 고정구 + 시험 파일들의 고정구 정리. (코드 이동 없음)
1. **중복 검사 시험** 추가: `Api`의 MRO에서 같은 메서드 이름이 두 곳에 정의되면 실패(`tests/test_api_split.py`) + 화면이 부르는 이름(web/*.js의 `pywebview.api.X`)이 모두 `Api`에 있는지. 지금도 app.py 안에 **`_fio_pid`가 두 번 정의**돼 있다(626줄 10초 기억판이 4855줄 판에 가려 죽은 코드) — 이 시험이 바로 잡는다. 먼저 사람이 어느 쪽을 남길지 정한다.
2. **작고 떨어진 것부터**: `api_update.py`(5개·51줄) → `api_fix.py`(4·78) → `api_ai.py`(19·238). 다른 영역 상태를 거의 안 만진다 — 방법이 맞는지 확인하는 단계.
3. `api_plc.py`(9·94) · `api_project.py`(23·349) — `open_project`·`_swap_program`이 다른 영역을 많이 부르지만 **부르는 쪽은 그대로 `self.xxx`라 옮겨도 안 깨진다**.
4. `api_worksave.py`(18·398) · `api_fio.py`(34·589).
5. `api_scene.py`(31·815) · `api_agent.py`(17·300).
6. `api_qa.py`(30·869) — `qa_state`(204줄) 하나가 크다. 옮기기만 하고 쪼개기는 다음 일.
7. `api_design.py`(76·1669) — 가장 크다. 둘로 나누는 것을 권함: `api_design.py`(설계 고치기·재구성·줄 표준·잠금·흐름) / `api_equip.py`(창고 칸·템플릿·분류·루틴·트리거·투입 속도·래더 최적화).
8. 남은 `api_misc.py` 정리 → `app.py`에는 상수 다시 내보내기 · `DEFAULTS` · `Settings` · `class Api(…)` + `__init__` + `main()`만(목표 600줄 안쪽).

옮기는 방법(한 영역): 도구로 한다 — `ast`로 메서드의 시작~끝 줄(데코레이터·주석 포함)을 잘라 새 파일의 `class XMixin:` 아래에 그대로 붙이고 app.py에서 지운다. 새 파일 머리에는 그 메서드들이 쓰는 이름만 import(`pyflakes`로 빠진 이름 찾기). 손으로 옮기지 않는다(6.5k줄 파일, 한 줄이 수백 자인 곳이 많아 줄을 놓친다).

## 위험과 막는 법

| 위험 | 막는 법 |
|---|---|
| 시험이 진짜 data/에 씀(전역 바꿔 끼우기가 안 먹음) | 0단계 `apppaths` + `app_api` 고정구 + 소스 검사 |
| 같은 이름 메서드가 두 믹스인에(조용히 한쪽이 가려짐) | 1단계 MRO 중복 시험 |
| 화면이 부르는 메서드가 사라짐(JS는 실행해 봐야 안다) | 1단계 'JS가 부르는 이름이 다 있다' 시험 |
| 순환 import(믹스인이 app을 import) | 믹스인은 `app`을 import하지 않는다. 필요한 상수는 `apppaths`, 다른 영역 기능은 `self.`로 |
| `isinstance(api, app.Api)`·`app.Api.xxx` 바꿔 끼우기(시험 3곳 `setattr(app.Api, …)`) | 클래스 속성 바꿔 끼우기는 MRO상 Api가 먼저라 그대로 먹는다 — 시험으로 확인 |
| 팀원이 동시에 app.py를 고침 → 큰 충돌 | 영역 하나씩, 짧은 시간 안에 옮기고 바로 올린다. 옮기는 동안 그 영역 수정은 잠시 멈추자고 팀에 알린다 |
| 앱 업데이트(파일 통째 교체)로 새 파일이 늦게 도착 | updater는 바뀐 파일을 모두 받는다 — 새 .py는 kind app(다시 시작)이라 문제없음. 한 커밋에 app.py와 새 모듈을 같이 |
| pywebview가 믹스인 메서드를 노출 안 하는 판 | 2단계 직후 실제 앱에서 `update_check` 등 옮긴 것 하나를 눌러 본다(시험으로는 못 본다) |

## 어느 시험이 어느 영역을 지키나 (`api.<공개 메서드>(` 를 부르는 시험 파일)

- design: test_designfix · test_flowauto · test_moveflow · test_partinfo · test_scenegen · test_sceneswap · test_worksave — **공개 51개 중 10개만** 시험이 부른다(창고 칸·템플릿·분류·트리거·투입 속도는 모듈 시험(test_stacker·test_templates·test_sortcfg·test_triggers·test_pace)이 아래층만 본다 → 옮기기 전에 Api 경로의 짧은 '불러지기만 하는지' 시험을 더할 것)
- qa: test_designfix · test_fixer · test_lesson · test_trial (12/20)
- scene: test_designfix · test_fioview · test_flowgen · test_moveflow · test_partinfo · test_scenegen · test_sceneswap (17/27)
- fio: test_autosetup · test_factoryio · test_fiorefresh · test_fioview · test_lesson · test_worksave (14/25)
- worksave: test_saveas · test_scenegen · test_worksave (7/10)
- project / plc / misc: 거의 모든 시험이 `open_project`·`plc_*`·`save_settings`를 거친다
- ai: test_aistatus · test_lesson · test_tutor (7/16)
- fix: test_designfix · test_fioview · test_fixer · test_partinfo (4/4)
- agent: Api 메서드로는 0/12 — test_agent·test_aiteam·test_agentnote·test_agentguide·test_agentstop이 모듈(qaagent·aiteam)과 `agent_guide_text`류를 직접. `qa_agent_start`·`team_send`의 Api 경로 시험이 없다 → 옮기기 전에 가짜 AI로 하나
- update: 0/4 — test_updater는 updater.py만

**옮기기 전에 할 것**: 시험이 안 닿는 공개 메서드(인벤토리에서 '시험 0')에 대해 "부르면 예외 없이 dict를 돌려준다" 정도의 연기 시험(smoke test)을 영역마다 몇 개 — 옮긴 뒤 빠진 import(NameError)를 잡는 데 가장 효과가 크다. `pyflakes app.py api_*.py`로 '정의되지 않은 이름'도 같이 본다.

## 죽은 코드 후보 (지우지 않음 — 목록만)

`tools/api_inventory.py --dead`: 정의 말고는 이름이 파이썬·web 어디에도 안 나오는 함수(데코레이터로 등록된 것 · HTTP 처리기는 뺌). getattr·문자열 조립으로 부르는 것은 이 방법으로 못 본다.

- `app.py` `Api._fio_pid`(626줄, 11줄) — 같은 클래스 4855줄의 `_fio_pid`가 덮어써 **절대 안 불린다**. 그 결과 10초 기억이 없어져 `_fio_pid()`를 부를 때마다 tasklist·netstat을 돈다(부르는 곳 17곳 — qa_state·agenttools). 버그로 보고함
- `app.py` `Api.manual_fix_state`(3줄) · `Api.fio_survey`(4줄) — 화면·MCP·파이썬 어디서도 안 부름
- `agenttools.py:2351` `_arity` · `apiagent.py:274` `image_b64` · `fioembed.py:181` `_above` · `flowrules.py:2308` `_arrived` · `llm.py:590` `ollama_pick` · `matflow.py:31` `_ko`
- `gxw_ladder/plc.py:423·429·432` `PLC.get_bit`·`set_bit`·`set_word` — 공개 API처럼 보여 남겨 둘 만하다(밖의 스크립트가 쓸 수 있음)
