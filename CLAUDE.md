# GXW Ladder

공통 지침은 상위 폴더의 `..\CLAUDE.md`(새 앱 인수인계서)에 있다. 이 파일에는 이 앱에만 해당하는 것을 적는다.

## 구조 (스타터 키트에서 시작)
- `app.py` — pywebview 창과 `Api`(화면이 부르는 파이썬). 화면 호출은 `_js()` 줄로만.
- `llm.py` — AI 연결(Gemini / Ollama / Claude / OpenRouter / OpenAI 호환), 붐빔 재시도, JSON 수리, 스트리밍, 이어 묻기 history.
- `prompts.py` — 프롬프트와 `VERSION`(고치면 올리고, 캐시 키에 넣는다).
- `keystore.py` — API 키는 자격 증명 관리자(서비스 `gxw-ladder`). 설정 파일에 키를 쓰지 않는다.
- `autosetup.py` — **자동 세팅**(I/O 화면 [자동 세팅…] · 도구 메뉴): `survey`(조사 — mcp_server.Control의 status·mapping·probe 재사용) → `rule_plan`(AI 없이: 응답하는 Modbus 서버가 있으면 TCP 클라이언트)
  → `ai_plan`(앱의 AI 연결로 다듬기, 프롬프트 `prompts.AUTOSETUP_SYSTEM`) → `clean`(허용된 설정 키·읽히는 장치만) → 화면에서 바뀌는 것(`diff`)을 보고 [적용] → `Api.auto_setup_apply`.
  AI가 안 되면 규칙 안으로 계속한다. **AI가 Factory IO 태그 번호를 지어내지 않게** 한다(Modbus로는 알 수 없음 — 사용자가 적어 준 것만, 나머지는 questions). tests/test_autosetup.py는 가짜 서버·가짜 AI.
- `webview2.py` — WebView2 확인·자동 설치(main 첫 줄).
- `mcp_server.py` — **AI 조작 창구**(사용자: "너나 다른 AI가 직접 로컬 상황에 맞춰 세팅"): 127.0.0.1에만 열리는 MCP 서버(POST /mcp, JSON-RPC, 답은 JSON — 의존성 없음).
  토큰(`data/mcp.json`, Bearer) 필수, Origin 머리말이 있으면 거절. 설정 `mcp_level` off < read < setup < control(기본 off) — 수준이 모자란 도구는 거절하며 무엇을 올려야 하는지 알려 준다.
  도구(`TOOLS`: gxw_status·probe·program·read_devices·get/set_mapping·connect·run·write_device·apply_program …)는 `Control`이 `Api` 호출로 옮긴다. 새 도구 = TOOLS 한 줄 + Control 메서드.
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
  쓰기용 `FAMILY_FORMS[계열][명령/피연산자 수]`(계열 = CPU 문자열). `80` 레코드 = 회로 설명문(CP949) → `NOTE "글"`(kind note, 실행 안 함, 쓰기는 원래 바이트 그대로).
  장치 코드 C2·C5·C8 = T·C·ST 자체(접점·코일·RST 모두) — TN으로 읽으면 타이머 접점이 바로 켜지는 버그였다.
- `ladder.py` — 명령 목록 → 회로(렁) 나누기 → 직렬/병렬 트리(ANB/ORB/MPS) → 격자 좌표(`layout_rung`) · 글자 래더.
  `step_size`/`step_numbers` = GX Works2 스텝 번호(화면의 회로 번호·명령 목록·스텝 수는 모두 이것 — 명령 순번이 아니다). 규칙은 사용자가 보낸 factoryIO5 **인쇄물**(회로 번호 0 4 12 27 … 175, 교차 참조)과 맞춘 것:
  접점·코일·SET·RST 1, 비교 접점 3, OUT/RST 타이머 4, 그 밖 1+피연산자 수, 설명문 2+⌈(CP949 바이트+1)/2⌉이고 **회로 번호는 딸린 설명문의 스텝**. 인쇄물에 없던 명령은 짐작값.
- `plc.py` — 스캔 실행기. `parse_operand`(K4M0·D0.F·D0Z1·K/H/E/"문자열"·포인터), rw/rdw/rf/rd64/rs 읽기·쓰기,
  흐름(CJ/CALL/FOR/MC, 레이블 표), 명령 표 `HANDLERS`(@reg로 등록, 뒤 P는 자동 펄스), `NOOP`(특수 모듈·통신: 건너뜀+알림).
  새 명령은 `@reg("이름")` 함수 하나 + tests/test_instructions.py에 한 줄.
- `ladedit.py` — 래더 격자 ↔ 명령(화면의 키보드 편집용). `grid_from_layout`(배치 → 칸), `compile_grid`(칸 → 명령: 선으로 이어진 점을 한 마디로 묶고
  접점을 간선으로 보아 직렬·병렬로 줄임, 출력이 여럿이면 지배 마디에서 MPS/MRD/MPP), `compile_segments`(안 고친 회로는 원래 명령 그대로).
  tests/test_ladedit.py: 예제 두 파일의 모든 회로가 격자를 거쳐도 같은 명령으로 돌아와야 한다. `ladder.split_rungs`는 출력 뒤 `LD…ANB`(갈래 안 병렬)를 같은 회로로 본다.
- `cfb.py` — OLE 복합 파일 읽기·쓰기(디렉터리 항목은 원본 그대로, 스트림 크기만 바꿈). olefile과 결과 비교 테스트 있음.
- `gxwwrite.py` + `decoder.encode_program` — .gxw 쓰기(실험). 본 .gxw의 `.pou`(머리말: 코드+20 길이×2, 12(회로 수 아님 — 그대로 둠), FFFFFFFF)와
  `.res`([길이][코드]×2) 코드만 바꿈. 명령 코드는 `FORMS`(명령/피연산자 수 → 코드)에서만 — 추측 금지. `training.py` = 학습용 프로그램.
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
- 강제: `PLC.force/unforce`(이름은 `PLC.forced`, wbit·ww가 건너뜀 → 프로그램·Factory IO·OPC 모두 못 바꿈, reset이 풂), API `plc_force`, 워치 [ON]/[OFF]/[이 값 고정]/[풀기].
- 열 때 자동: `open_autorun`, `open_autoconnect`(none|modbus|opc|both — 도구 모음 `#connBtn`도 이 방식).

- 상태는 `plc_state`를 150~500ms마다 물어 그린다(evaluate_js로 밀지 않음).
- 래더 SVG는 파이썬 격자 좌표로 그림. 출력은 오른쪽 끝 정렬. 켜짐 = `--live`(초록), 선택·버튼 = `--accent`.
- 원본 .gxw는 쓰지 않는다. 편집본 `data/edits/*.il.txt`, 매핑 `data/maps/*.json`.
- 창 없이 화면 확인: `python tools/preview.py <파일>` → 브라우저(Playwright 스크린샷). pywebview api를 HTTP로 넘기는 심이 들어간다.
