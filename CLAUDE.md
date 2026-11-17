# GXW Ladder

공통 지침은 상위 폴더의 `..\CLAUDE.md`(새 앱 인수인계서)에 있다. 이 파일에는 이 앱에만 해당하는 것을 적는다.

## 구조 (스타터 키트에서 시작)
- `app.py` — pywebview 창과 `Api`(화면이 부르는 파이썬). 화면 호출은 `_js()` 줄로만.
- `llm.py` — AI 연결(Gemini / Ollama / Claude / OpenRouter / OpenAI 호환), 붐빔 재시도, JSON 수리, 스트리밍, 이어 묻기 history.
- `prompts.py` — 프롬프트와 `VERSION`(고치면 올리고, 캐시 키에 넣는다).
- `keystore.py` — API 키는 자격 증명 관리자(서비스 `gxw-ladder`). 설정 파일에 키를 쓰지 않는다.
- `webview2.py` — WebView2 확인·자동 설치(main 첫 줄).
- `web/common.js`·`common.css` — 공통 UI 부품(팝업 닫기, ✕, 단축키 층, 우클릭 끌기 스크롤, 질문 창, 붐빔 안내). 앱 화면은 `web/app.js`·`app.css`.
- `data/` — 설정·사용자 데이터. 커밋하지 않는다.

## 규칙
- `run.bat`은 ASCII + CRLF. 고친 뒤 Python으로 `\n`과 `\r\n` 개수가 같은지 확인한다(`sed -i` 금지).
- 실행은 창 없이: `run.bat`은 설치가 다 돼 있으면 `start.vbs`(wscript, 창 숨김)로 `run.bat --hidden`(uv sync → `data\run.log`, 실패면 mshta 알림 → pythonw app.py)을 넘기고 닫는다.
  처음 설치·뭔가 빠졌을 때만 보이는 창(`:setup`, `--console`로도). 더블클릭으로 켠 창은 `exit 0`으로 닫는다(Windows Terminal에서 남지 않게 — 콘솔에서 친 경우는 `exit /b`).
  첫 설치 때 앱 폴더에 `GXW Ladder.lnk`(wscript start.vbs, .gitignore). 업데이트 후 다시 시작도 start.vbs로(`updater.restart_command`). `start.vbs`도 ASCII + CRLF.
- 커밋·푸시는 사용자가 "올려"라고 할 때만. 커밋 메시지는 한국어.
- 저장소: 비공개 `inpusanstation-code/gxw-projector`(기본 main — 앱 업데이트도 main에서 받는다) / 작성자는 저장소 안에서 로컬로 설정.

## 이 앱의 기능
GX Works2 .gxw → 래더 → 소프트 PLC → Factory IO(Modbus TCP 클라이언트 / OPC UA 서버). 사용자용 설명은 README.md.

### gxw_ladder 패키지 (화면과 독립, `python -m gxw_ladder`)
- `gxw.py` — 바깥 OLE → `projectdatalist.xml`(iID→파일 이름) → `_hdb`(안쪽 OLE, 스트림 이름 = iID). `*.Program.pou`가 프로그램, `*.pji`에 CPU 이름.
- `decoder.py` — 중간 코드: 레코드마다 `[길이] 내용 [길이]`. 첫 바이트가 장치 코드(MC 프로토콜 값: 9C=X, 9D=Y, 90=M, A8=D, E8=K 상수…)면 피연산자, 아니면 명령.
  **확인된 명령 코드는 `OPCODES`의 5개뿐**(00=LD, 25-02=OUT, 40-03-00-11=AND=, 4c-02-00=MOV, 34-02=END). 추측으로 코드를 더하지 않는다 —
  사용자가 가르친 것(`data/opcodes.json`)이나 CSV 맞추기(`learn_from_listing`)로만 늘린다.
- `ladder.py` — 명령 목록 → 회로(렁) 나누기 → 직렬/병렬 트리(ANB/ORB/MPS) → 격자 좌표(`layout_rung`) · 글자 래더.
- `plc.py` — 스캔 실행기. `parse_operand`(K4M0·D0.F·D0Z1·K/H/E/"문자열"·포인터), rw/rdw/rf/rd64/rs 읽기·쓰기,
  흐름(CJ/CALL/FOR/MC, 레이블 표), 명령 표 `HANDLERS`(@reg로 등록, 뒤 P는 자동 펄스), `NOOP`(특수 모듈·통신: 건너뜀+알림).
  새 명령은 `@reg("이름")` 함수 하나 + tests/test_instructions.py에 한 줄.
- `cfb.py` — OLE 복합 파일 읽기·쓰기(디렉터리 항목은 원본 그대로, 스트림 크기만 바꿈). olefile과 결과 비교 테스트 있음.
- `gxwwrite.py` + `decoder.encode_program` — .gxw 쓰기(실험). 본 .gxw의 `.pou`(머리말: 코드+20 길이×2, 회로 수, FFFFFFFF)와
  `.res`([길이][코드]×2) 코드만 바꿈. 명령 코드는 `FORMS`(명령/피연산자 수 → 코드)에서만 — 추측 금지. `training.py` = 학습용 프로그램.
- `runtime.py` — 스캔 스레드 + `FactoryIOLink`(Modbus: DI→X, 코일←Y/M, IR→D, HR←D), `auto_mapping`.
- `modbus.py` — 의존성 없는 Modbus TCP 클라이언트·서버(서버는 시험·fake-fio용).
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

### 화면 (web/app.js)
- 상태는 `plc_state`를 150~500ms마다 물어 그린다(evaluate_js로 밀지 않음).
- 래더 SVG는 파이썬 격자 좌표로 그림. 출력은 오른쪽 끝 정렬. 켜짐 = `--live`(초록), 선택·버튼 = `--accent`.
- 원본 .gxw는 쓰지 않는다. 편집본 `data/edits/*.il.txt`, 매핑 `data/maps/*.json`.
- 창 없이 화면 확인: `python tools/preview.py <파일>` → 브라우저(Playwright 스크린샷). pywebview api를 HTTP로 넘기는 심이 들어간다.
