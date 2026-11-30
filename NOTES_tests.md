# 시험 정리 노트 (2026-11-30, 팀 사본)

실행: `$env:UV_PROJECT_ENVIRONMENT="…\gxw-projector-…\.venv"; uv run --with pytest python -m pytest tests -q -p no:cacheprovider`
(진짜 앱이 8770·4840을 쓰고 Factory IO가 504에 떠 있는 이 PC에서)

## 처음 (고치기 전)
`5 failed, 379 passed, 8 skipped in 133s`
- test_mcp.py 4개(test_off_by_default_and_token_required · test_levels_gate_tools · test_setup_flow_like_an_agent · test_stdio_bridge) — HTTP 401 / KeyError 'result'
- test_factoryio.py::test_mcp_tools_survey_and_register — HTTP 401

## 원인
1. **진짜 버그**: 시험은 `mcp_port: 0`(빈 포트)을 주는데 app.py가 `int(s.get("mcp_port") or 8770)` — 0이 거짓이라 **8770**이 됐다.
2. **진짜 버그(Windows)**: `ThreadingHTTPServer`는 `allow_reuse_address = True` → Windows의 SO_REUSEADDR은 **이미 진짜 앱이 듣는 8770을 또 열게** 해 준다. 시험 서버는 조용히 떴고, 요청은 진짜 앱이 받아 401(토큰이 다름). 즉 시험이 켜져 있는 앱의 포트를 가로채고 있었다.
   (사용자가 앱을 두 개 켜도 둘째가 오류 없이 같은 포트를 연다 — 같은 이유.)
3. 시험이 진짜 네트워크를 볼 수 있었다: `factoryio.find_server`는 127.0.0.1:502와 설정 포트(시험이 504를 넣기도 함)를 실제로 찔러 본다, `gxw_probe`는 502·4840을, `tutor` 상황 글 모으기도 Factory IO를 찾는다. 이 PC에서 Factory IO가 켜져 있으면/꺼져 있으면 결과·시간이 달라졌다(인수인계서의 'test_autosetup·test_fioview는 Factory IO가 켜져 있으면 실패'). test_core의 OPC 시험은 고정 포트 48411.
4. 스레드 결과를 2~6초만 기다리는 시험(tutor·fixer·designfix·scenegen·fioview) — 느린 순간에 흔들릴 수 있다.

## 고친 것
- `mcp_server.py`: `want_port(settings)`(0 = 빈 포트, 없을 때만 8770) · `DEFAULT_PORT` · `_Server`(Windows에서 `allow_reuse_address = False`) — 서버는 `_Server`로 연다.
- `app.py` 두 곳(`_mcp_apply` · `_team_ensure`)과 `qaagent.py` 한 곳: `int(… or 8770)` → `mcp_server.want_port(…)`. `_mcp_apply`는 설정이 0이면 이미 열린 빈 포트를 다시 열지 않는다.
- `tests/conftest.py`(모든 시험에 자동):
  - `LIVE_PORTS = {502, 503, 504, 4840, 8770}` — 이 PC 안의 그 포트로 `connect`/`connect_ex`는 거절, `bind`도 거절(시험은 포트 0을 쓸 것).
  - 바깥 접속(127.x·localhost 아닌 곳) 거절 + 바깥 이름 풀기(`getaddrinfo`) 거절 — GitHub·AI 공급자에 나가지 않는다.
  - 예전 것 그대로: `factoryio.find_process` 가짜(없음) · `scene_dir` 빈 폴더.
  - `free_port()` · `free_tcp_port` 고정구.
- `tests/test_core.py`: OPC 시험이 48411 대신 `free_tcp_port`.
- 기다림을 넉넉히(끝나면 바로 빠져나오므로 통과 시간은 그대로): test_tutor 2초 → 15초 ×2 · test_fixer 4 → 15 · test_designfix 6 → 15 ×2 · test_scenegen 6 → 15 · test_fioview 4 → 15.
- 새 `tests/test_no_live_ports.py`(9개): `app.Api()`만 만들면 아무 포트도 안 연다(bind 0번, `_mcp.httpd`·`_opc` 없음, 기본 설정의 `_mcp_apply`도 안 엶) · `mcp_port 0` → 빈 포트(LIVE_PORTS 아님) · 막기가 실제로 동작(포트마다 · 바깥) · Windows에서 MCP 서버가 포트를 나눠 쓰지 않음.
  → Api를 만드는 것은 안전하다. 포트를 여는 것은 `main()`의 `_mcp_apply()`(설정이 off가 아니면), `opc_start`(파일을 열 때 `open_autoconnect`가 opc/both면), `mb_server_start`, `fio_stream`(빈 포트) 뿐.

## 결과
`393 passed, 8 skipped in 72s` — 두 번 연달아 같음(그 전에도 고친 뒤 세 번 392~393 통과). 시간이 133초 → 72초로 준 것은 막힌 포트가 곧바로 거절돼 Factory IO 찾기가 기다리지 않기 때문.
건너뛴 8개: test_aicli 6(셔뱅 스크립트 가짜 실행 파일 — Windows 불가) · test_fioview 1(Windows에서는 진짜 창을 찾는 시험이라 일부러) · test_updater 1(시험 환경의 git 확인).

## 아직 남은 것 / 주의
- 하위 프로세스(test_mcp::test_stdio_bridge · test_agentstop)는 conftest 막기 밖이다 — 지금은 시험이 연 빈 포트로만 붙는다.
- `modbus.py`의 TCP 서버도 `allow_reuse_address = True`다(Windows에서 502를 쓰는 Factory IO와 같이 열릴 수 있다). 시험은 conftest가 막지만 앱에서는 그대로 — 고치지 않았다(팀원 영역, 보고만).
- **진짜 버그(안 고침, app.py 충돌 피함)**: `Api._fio_pid`가 두 번 정의돼 있다(626줄 10초 기억판이 4855줄 판에 가려짐) → 부를 때마다 tasklist·netstat(17곳, qa_state 포함). 4855줄 쪽을 지우면 된다.
- `docs/app_split_plan.md`(나누기 계획) · `docs/app_split_inventory.md`(영역별 메서드·줄 수·죽은 코드 후보) · `tools/api_inventory.py`(그것을 만드는 도구).
