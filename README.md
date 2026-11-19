# GXW Ladder

GX Works2 프로젝트(**.gxw**)를 읽어 **래더로 그리고**, **소프트 PLC로 시뮬레이션**하며, **Factory IO**(Modbus TCP 또는 OPC UA)와 연결하는 데스크톱 앱.
(pywebview + 스타터 키트 구조)

## 실행
`run.bat`을 더블클릭한다. 처음 한 번은 필요한 것을 알아서 설치한다(uv, 파이썬과 패키지, WebView2 런타임). 인터넷이 필요하다 — 이때만 진행 창이 보인다.
그다음부터는 **검은 창 없이** 켜진다(`run.bat`이 `start.vbs`에 넘기고 바로 닫힘). 첫 실행 때 앱 폴더에 생기는 **`GXW Ladder` 바로가기**를 바탕 화면·작업 표시줄에 두면 창이 한순간도 안 뜬다.
패키지 맞추기가 실패하면 알림 창이 뜨고 내용은 `data\run.log`에 남는다. 무슨 일인지 직접 보려면 `run.bat --console`.

## 화면 (GX Works2처럼)
메뉴 막대(프로젝트·편집·보기·온라인·디버그·도구·도움말) · 도구 모음 · 왼쪽 **내비게이션**(파라미터 / 전역 디바이스 코멘트 / POU > 프로그램 > MAIN / 디바이스 메모리 / 연결 대상) ·
가운데 문서 탭(`[PRG]모니터 MAIN 90스텝`) · 아래 **워치** · 상태 표시줄(RUN/STOP · 연결 · 강제 · 스캔).
래더는 GX Works2 모니터 화면처럼: 스텝 번호, 접점 위 장치 이름, 오른쪽 레일의 `( Y0 )`·`[SET M3 ]`, 비교 접점 `[= D4 K4]`, 초록 설명문, 켜진 접점·코일은 파랑, 워드 값은 장치 아래.
클릭 = 커서, **더블클릭 = 비트 ON/OFF**(장치 테스트).

## 조작·제어
- **RUN/STOP**(F5) · **장치 초기화** · **연결 단추**(도구 모음: 설정의 '열 때 연결' 방식으로 Factory IO Modbus / OPC UA를 한 번에 켜고 끔)
- **강제(포스)**: 워치에서 비트 [ON]/[OFF], 워드 [이 값 고정] — 프로그램(OUT·MOV…)·Factory IO·OPC가 써도 그 값 그대로. 강제 중인 장치는 주황, 상태 표시줄 `강제 n개`(누르면 모두 풀기). 장치 초기화도 강제를 푼다.
- 설정 → 운전: 파일을 열면 **바로 RUN**, 열 때 **자동 연결**(Modbus / OPC / 둘 다).
- AI 도우미(회로 질문)는 기본으로 숨김 — 설정 → 운전 → AI 도우미 '보이기'.

## 업데이트 (🔔)
GitHub `inpusanstation-code/gxw-projector`의 main에 올라온 새 버전을 앱이 알아서 확인한다(켤 때·창으로 돌아올 때·30분마다). 새 버전이면 위 막대 🔔에 빨간 점 → 눌러서 [지금 업데이트].
- 처음 한 번: ⚙ 설정 → 업데이트 → **GitHub 토큰**(비공개 저장소라 필요). GitHub → Settings → Developer settings → Fine-grained tokens → 저장소 gxw-projector, 권한 **Contents: Read-only**. 토큰은 Windows 자격 증명 관리자에 저장된다.
- 앱 폴더가 `git clone`으로 받은 것이면 `git pull`로, 아니면 토큰으로 zip을 받아 바꾼다. `data/`(설정·편집본·매핑·배운 명령 코드)는 그대로 둔다.
- 화면(web/)만 바뀐 업데이트는 창만 다시 읽는다. 파이썬이 바뀌었으면 [다시 시작] — `run.bat`으로 다시 켜서 패키지도 맞춘다.
- git 폴더에서 직접 고친 파일이 있으면 덮어쓰지 않고 알려 준다.

## 할 수 있는 것
| 화면 | 기능 |
|---|---|
| 래더 | .gxw / 명령어 CSV 열기(Ctrl+O), 프로그램(POU) 고르기, 래더 그리기, ▶ 실행(F5)·정지·초기화, 통전 표시, 접점·코일 눌러 ON/OFF, 장치 모니터(비트·워드 값 바꾸기, 워치 표 찾기 — 워치를 누르고 Ctrl+F), 찾기(Ctrl+F — 장치·명령·코멘트, Enter 다음 · Shift+Enter 이전), 확대(Ctrl+휠), 고른 회로 AI 설명(Alt+Q) |
| I/O · Factory IO | **Modbus TCP**: Factory IO 'Modbus TCP/IP Server' 드라이버에 클라이언트로 연결, I/O 매핑 표(센서→X, Y/M→코일, D↔레지스터) · **OPC UA**: 모든 장치를 태그(`ns=2;s=X0`)로 내보내는 서버 — Factory IO 'OPC Client DA/UA', Node-RED, SCADA가 붙음 |
| 래더 편집 | GX Works2처럼 **키보드로 래더를 고친다**: F2 쓰기 모드 → 화살표로 커서 → F5 a접점 · F6 b접점 · F7 코일 · F8 명령 · F9/Shift+F9 선(병렬은 Shift+F5/F6) 또는 `LD X0`·`OUT Y20`을 바로 침 → **F4 변환**(돌고 있는 PLC에 바로 적용) → F3 모니터 · F5 RUN · Shift+Enter 비트 ON/OFF · Ctrl+S 편집본 저장. Shift+화살표로 범위를 골라 Ctrl+C/X/V(칸 네모 또는 회로 통째) |
| pymodbus 코드 | 래더 도구 모음의 **{ }** 단추(Ctrl+Shift+P · 보기 메뉴) → 래더 오른쪽에 **이 래더와 똑같이 동작하는 파이썬 코드**(pymodbus로 Factory IO와 주고받음)를 코드 편집기처럼 색을 입혀(기본은 부드럽고 따뜻한 어두운 톤, [밝게]로 미색 종이 톤). 회로 하나 = 코드 한 덩어리(주석의 스텝 번호가 래더와 같음). 래더 커서를 옮기면 그 회로 코드가 강조되고([따라가기]), 코드 줄을 누르면 래더의 그 명령으로. [저장…]으로 `.py` 파일 → `pip install pymodbus` 뒤 `python 파일.py`로 앱 없이 Factory IO를 돌릴 수 있다. 옮기지 못한 명령(흐름 제어·특수 모듈 등)은 ⚠로 표시 |
| Modbus 역할 | ModbusHD처럼 네 가지: **TCP 클라이언트**(Factory IO에 붙기) · **TCP 서버**(SCADA·HMI·다른 PLC가 붙음) · **RTU 마스터**(직렬 포트의 장치) · **RTU 슬레이브**. [연결 대상 · I/O] 화면에서 고르고, 주소는 아래 매핑 표를 그대로 씀 |
| AI 조작 | 이 PC의 AI 도구(Claude Code 등)가 앱에 붙어 직접 세팅: 설정 → **AI 조작**에서 허용 수준(보기 / 세팅 / 조작)을 고르고, 나오는 명령을 AI 도구에 등록. AI가 Factory IO 조사(Modbus 포트·장면의 태그 이름과 주소·지금 값) → I/O 매핑 → 연결까지 하고, 래더가 없으면 **명령 목록을 써서 새 프로젝트로 올려** 화면에 띄운다. 한 일은 설정 창에 기록됨 |
| AI 해설 (학습) | 도구 모음의 학사모 단추 · 메뉴 **해설(L)** · Shift+F1 → 래더 옆 패널. 주제를 누르면 AI가 **지금 앱의 실제 상황**(프로그램·장치 이름·지금 값·연결 상태·I/O 매핑·Factory IO 장면 태그)을 보고 설명: 이 래더의 공정 전체 / 고른 회로(Alt+E) / 지금 왜 켜졌나·안 켜지나(Alt+W) / 커서의 장치 / Modbus 연결 원리 / OPC UA 연결 원리 / Factory IO 부품이 움직이는 원리·조건 / 이해 확인 문제. 주제를 고르지 않아도 **아래 칸에 바로 물으면** 답한다(Enter = 이어 묻기, Alt+Enter·[새 질문] = 새로). 답은 **이 파일과 이어진 Factory IO 장면**(자동 세팅에서 고른 장면 — 태그 이름·PLC 장치·지금 값)과 최근 기록을 바탕으로 한다. 패널 왼쪽 가장자리를 끌어 폭, 가−/가+로 글자 크기, [넓게]로 화면 절반. 답 속 "스텝 N"을 누르면 그 회로로 간다. 설명 수준(초급·중급·고급)은 패널 위에서. AI 조작으로 붙은 구독 AI(Claude Code 등)에게 "이 공정 설명해 줘"라고 해도 같은 자료로 설명하고 패널에 띄운다('보기' 수준이면 됨) |
| 다크 모드 | 보기 → **다크 모드** 또는 설정 → 화면 → 화면 색(밝게 / 어둡게 / Windows 설정 따라). 어두운 색은 다섯 가지 중에서 고른다 — **따뜻한 숯**(기본) · 부드러운 회색 · 깊은 밤 · 숲 · 고대비: 설정 → 화면 → 다크 모드 색의 견본을 누르거나 보기 메뉴에서 |
| Factory IO 화면 | 도구 모음 오른쪽 **Factory IO 화면**: Factory IO 창을 앱 안의 작은 창으로 본다(보기 전용 — 머리를 끌어 옮기고 모서리로 크기 조절, 새로 고침 빠르게/보통/느리게). Factory IO 창이 다른 창에 가려져 있어도 되지만 최소화하면 안 된다. 창 위쪽 단추로 **Factory IO를 실행/정지 · 일시정지 · 리셋 · 카메라 전환**(Factory IO의 DRIVERS 화면에서 FACTORY I/O (Run)·(Pause)·(Reset)·(Camera Position) 태그를 주소에 이어 둔 장면에서만 — 안 이어져 있으면 이유를 보여 준다). **마우스 조작(실험)** 을 켜면 이 창에서 한 클릭·끌기·휠을 Factory IO 창에 전달한다 — Factory IO가 받아 주지 않으면 아무 일도 안 일어난다. 같은 화면 캡처를 **AI 해설·문제 고치기 때 AI에게도 보낸다**(그림을 읽는 모델만 — 못 받는 모델이면 글만으로 답하고 그렇게 표시. 끄기: 설정 → 화면) |
| 공정 설계 | [Factory IO 장면에서 래더 만들기] 창의 **공정 설계**: 시작·정지 버튼, **시작 지점**(부품이 오는 센서)과 **끝 지점**(완료 센서), **흐름**(단계마다 켤 설비 · 아날로그 출력 값 · 다음 단계로 넘어가는 조건: 센서 켜짐/꺼짐·시간·아날로그 비교), **분류 기준**(그 단계에서 조건이 맞으면 켤 설비), 운전 중 늘 켜 둘 설비를 정한다. 양방향 컨베이어의 방향은 + / − 태그 가운데 가는 쪽을 고른다. **[설계대로 래더 만들기 (AI 없이)]** 는 이 설계를 그대로 순서 회로로 만들고(같은 설계면 늘 같은 래더), **[AI로 래더 만들기]** 는 설계와 추가 설명을 AI에게 준다. 설계는 장면별로 기억된다 |
| 배치도 | 공정 설계 창 가운데의 **배치도**(Factory IO 화면 아래 — 화면과 배치도가 크게, 설정은 오른쪽): 장면 파일에 적힌 설비 위치를 위에서 본 그림(컨베이어·센서·설비, 휠로 확대·끌어서 이동, Factory IO에서 보는 방향과 다르면 [돌리기]·[뒤집기]). **설비를 누르면 그 설비의 입출력만 목록에 남고**, **목록의 줄을 누르면 배치도가 그 설비로 간다.** 시작·끝 지점이 배치도에 표시되고, 켜진 센서·움직이는 설비는 초록으로 보인다. 장면에 저장된 카메라가 있으면 누를 때마다 **가장 가까운 저장 카메라로 Factory IO 화면이 바뀐다**(DRIVERS 화면에서 FACTORY I/O (Camera Position) 태그를 주소에 이어 둔 장면에서만 — 엉뚱한 카메라로 가면 [첫 번호]를 0 ↔ 1로) |
| 고치면서 배치도 보기 | 도구 모음의 **Factory IO 화면** 창에서 **[배치도]** 를 켜면 화면 아래에 이 프로젝트에 이어진 장면의 배치도가 같이 뜬다(AI 해설·문제 고치기를 하면서 띄워 둔다). 설비를 누르면 그 입출력이 나오고, **장치를 누르면 래더에서 그 장치를 쓰는 자리로** 가며, **[이 설비로 묻기·고치기]** 를 누르면 AI 해설 패널에 "가리킨 설비"로 넘어가 그 설비에 대한 질문·문제 고치기가 된다. AI에게는 설비 배치(무엇이 무엇 옆에 있는지)도 같이 간다 |
| 실물로 알아보기 | 공정 설계 창 오른쪽: **Factory IO 화면**과 **입출력 목록**이 같이 보인다. 센서는 지금 켜짐/꺼짐이 불로 표시되고(Factory IO에서 상자를 센서 앞에 가져가면 그 센서에 불이 들어오고 "방금 바뀐 센서"에 뜬다), 그 줄의 **[시작]·[끝]** 으로 시작·끝 지점을 바로 정한다. 액추에이터는 **[잠깐 켜기]** 로 1.5초 움직여 어느 설비인지 화면에서 확인한다. 이름·장치로 거르기. Factory IO가 실행 중이고 드라이버가 연결돼 있어야 한다 |
| 장면에서 래더 만들기 | 프로젝트 → **Factory IO 장면에서 래더 만들기…** (또는 열기 창에서 `.factoryio` 파일 고르기): 장면 파일의 센서·액추에이터를 보여 주고, 원하는 공정을 적으면(비워도 됨) **AI가 래더를 쓴다** → 검사(장면에 없는 장치·못 쓰는 명령·.gxw 저장 가능 여부) → [프로젝트로 열기]하면 I/O 매핑·이름이 장면대로 채워진 새 프로젝트로 열리고, 래더 옆에 **pymodbus 코드**가 뜨고, **.gxw 저장 창**이 열린다(본 파일 없이도 기본 Q02/Q02H 본으로 저장). AI가 쓴 래더는 Factory IO에 붙여 돌려 보고 [문제 고치기]로 다듬는다 |
| 자동 시운전 | AI 해설 패널 아래 **[자동 시운전…]**: 시작 지점·끝 지점 센서(공정 설계에 정해 둔 것이 미리 들어온다), 시작 버튼, 제한 시간, 최대 횟수를 정하고 시작하면 — 래더를 Factory IO에 붙여 돌리고, **시작 지점 센서가 켜진 뒤 제한 시간 안에 끝 지점 센서가 켜지면 성공**. 안 되면 그동안의 기록·화면 캡처·공정 설계를 AI에게 주고 **고친 것을 바로 적용해 다시 돌린다**(최대 횟수까지). 번마다 결과·원인·바뀐 회로가 카드에 적히고, [멈춤]으로 언제든 끝낸다. 끝나면 [처음 래더로 되돌리기]. 장면에 FACTORY I/O (Run) 태그가 이어져 있으면 번마다 장면을 처음 상태로 돌리고, 없으면 이어서 돌린다 |
| 문제 고치기 | AI 해설 패널 아래 칸에 **Factory IO에서 본 문제**를 적고 [문제 고치기](Ctrl+Enter) — 예: "상자가 푸셔 앞에서 안 멈추고 지나간다". AI가 래더와 **최근 기록(센서·출력이 바뀐 순간)**에서 원인을 찾아 고칠 회로를 전/후로 보여 준다 → [적용]하면 실행 중인 프로그램에 바로 들어가고(RUN·연결 그대로), [고쳐졌는지 확인]으로 적용 뒤 기록을 다시 본다. **[자동 적용]**을 켜면 확인 없이 넣고 8초 뒤 스스로 확인해 안 됐으면 다시 고친다(최대 3번). [되돌리기]로 직전 프로그램으로. 문제를 적기 전에 한 번 돌려서 기록에 남겨 두면 잘 찾는다. Factory IO 장면 자체(센서 위치 등)는 못 고치고 손볼 곳을 알려 준다 |
| 자동 세팅 | [연결 대상 · I/O] → **자동 세팅…**: 이 PC를 조사(Factory IO가 연 Modbus 포트 — 502가 아니어도 찾음 · **장면 파일의 태그 이름과 주소** · 직렬 포트 · 프로그램의 장치)해 연결 방식·설정·I/O 매핑·장치 이름 안을 만들고, 바뀌는 것을 보여 준 뒤 [적용]. 정할 수 없는 것(어느 장면이 열려 있는지, 매핑 방식)은 **고를 수 있게** 보여 준다. AI 연결이 있으면 태그 뜻에 맞춰 다듬고, 없으면 규칙으로 |
| AI가 래더 만들기 | AI 도구가 Factory IO 장면의 태그로 래더(명령 목록)를 쓰고 `tools/fio_trial.py`로 **실제 Factory IO에 붙여 돌려 본 뒤**(pymodbus) `--register 이름`으로 앱에 올린다 — 매핑과 태그 이름이 채워진 새 프로젝트로 열림 (`data/projects`) |
| 명령어 | 명령어 목록, 찾기(Ctrl+F — 장치·명령·코멘트·스텝 번호, Enter 다음 · Shift+Enter 이전), **편집**(고쳐서 Ctrl+Enter로 바로 시뮬레이션, 편집본 저장/원래대로), 처음 보는 명령 코드 **알려 주기**·**CSV로 코드 배우기**, CSV(GX Works2용)·명령어·글자 래더 저장, **.gxw로 저장**(실험) |

## 시뮬레이터가 아는 명령 (Q/L 시리즈, 230여 개)
- 접점: LD/AND/OR + I·P·F, 비교 접점 16비트·32비트(D)·실수(E·ED)·문자열($), ANB ORB MPS MRD MPP INV MEP MEF EGP EGF
- 출력·제어: OUT(T 100ms·OUTH 10ms·ST 적산·C) SET RST PLS PLF FF SFT DELTA · MC/MCR · CJ SCJ JMP GOEND CALL RET FEND FOR NEXT BREAK STOP · 포인터 `P10`
- 전송·연산: MOV DMOV EMOV EDMOV $MOV CML BMOV FMOV DFMOV XCH SWAP · + - * / (16·32·BCD·실수·배정도·블록 BK) INC DEC
- 변환: BCD BIN FLT INT DBL WORD GRY GBIN NEG … · 논리 WAND WOR WXOR WXNR(D·BK) · 회전·시프트 ROR ROL RCR RCL SFR SFL BSFR BSFL DSFR DSFL
- 데이터: BSET BRST TEST BKRST SER SUM DECO ENCO SEG DIS UNI NDIS NUNI WTOB BTOW MAX MIN SORT WSUM MEAN · FIFO FIFW FIFR FPOP FINS FDEL
- 함수: SIN COS TAN ASIN ACOS ATAN RAD DEG SQR EXP LOG POW(…D 배정도) LIMIT BAND ZONE SCL RND · 문자열 $+ LEN BINDA DABIN BINHA HABIN STR VAL LEFT RIGHT MIDR MIDW INSTR … · 시계 DATERD DATEWR SECOND HOUR DATE+ DATE-
- 장치: `K4M0` 자리 지정, `D0.F` 비트 지정, `D0Z1` 인덱스, 상수 `K H E "문자열"`, 특수 릴레이 SM400~403·SM409~413(클록)·SD210~216(시계)
- 특수 모듈·통신(FROM/TO, SEND/RECV, PID …)은 건너뛰고 알림만 남긴다. 전체 목록은 편집기의 [쓸 수 있는 명령].

## .gxw로 저장 (실험)
같은 CPU의 .gxw를 **본(템플릿)**으로 삼아 프로그램 코드만 바꾼 **새 파일**을 만든다(본·원본은 그대로). 저장 뒤 다시 읽어 명령이 같은지 확인한다.
원래 프로그램을 그대로 쓰면 원본과 바이트 단위로 같게 나오는 것까지 확인했다. 다만 GX Works2에서 실제로 열어 본 것은 아니니,
열면 [변환(F4)]을 하고 먼저 사본으로 시험할 것. 명령 코드를 모르는 명령이 있으면 쓸 수 없다 →
[학습용 CSV 만들기] → GX Works2에서 그 CSV를 읽어 .gxw로 저장 → 앱에서 그 .gxw를 열고 [CSV로 코드 배우기]로 90여 개 명령을 한꺼번에 익힌다.

원본 .gxw 파일은 절대 고치지 않는다. 편집본은 `data/edits/`에 저장되고, GX Works2로 돌려보내려면 [CSV로 저장] 후 GX Works2에서 CSV로 읽는다.

## 다른 .gxw 파일
.gxw 안의 프로그램은 MELSEC 중간 코드(바이너리)로 저장돼 있고 공개된 명세가 없다. **CPU 계열마다 코드가 다르다**
(OUT: Q03UDV `25-02`, Q02 `20`). 확인된 코드: Q03UDV `LD OUT AND= MOV END`, Q02 `LD OUT(코일·타이머) ANI SET RST MPS MPP LD= AND= INCP DECP END`.
회로 설명문(GX Works2의 초록 글)도 읽는다. 처음 보는 코드는 도구 → **모르는 명령 코드 검토**에서 근거와 함께 추정을 보여 주고, 확인한 것만 배운다. 처음 보는 코드는 빨간 `?3f-02`처럼 보이고 실행 때 건너뛴다.
- 한 줄씩: [명령어] 화면 → 그 줄 [알려 주기] → 명령 이름(예: `SET`)
- 한꺼번에: GX Works2에서 같은 프로그램을 **CSV로 쓰기** → 앱에서 [CSV로 코드 배우기] — 줄을 맞춰 모든 코드를 배운다

배운 코드는 `data/opcodes.json`에 남아 다른 파일에도 쓰인다.

## 창 없이 (명령줄)
```
python -m gxw_ladder info   project.gxw
python -m gxw_ladder ladder project.gxw                     # 글자 래더
python -m gxw_ladder run    project.gxw --host 127.0.0.1 --port 502
python -m gxw_ladder run    project.gxw --no-modbus --opc 4840
python -m gxw_ladder fake-fio --port 5020                   # Factory IO 대신 시험용 Modbus 서버
python -m gxw_ladder gxw program.csv --template same_cpu.gxw out.gxw   # CSV → .gxw (실험)
python tools/preview.py project.gxw                         # 브라우저로 화면 미리보기(개발용)
python -m pytest tests
```

## AI 연결
⚙ 설정 → **AI 연결**(또는 도구 메뉴 → AI 연결…)에서 공급자를 고른다. API 키는 Windows 자격 증명 관리자에 저장된다.

- **구독 플랜**(API 키 없이): Claude Pro·Max, ChatGPT Plus·Pro, Google 계정으로. 각 회사의 공식 명령줄 도구를 이 PC에 깔고 로그인해 두면 앱이 그 도구를 불러 쓴다(쓴 만큼 그 플랜의 한도에서 빠짐).
  1. [Node.js](https://nodejs.org) 설치
  2. 명령 프롬프트에서 하나 설치 — `npm install -g @anthropic-ai/claude-code` (Claude) · `npm install -g @openai/codex` (ChatGPT) · `npm install -g @google/gemini-cli` (Google)
  3. 설정 → AI 연결 → 공급자 **구독 플랜** → 도구 고르기 → **[로그인 창 열기]** → 브라우저에서 로그인
  4. **[연결 시험]**
- **API 키**: Gemini(무료 키 가능) · Claude · OpenRouter · OpenAI 호환, 또는 내 PC의 Ollama.
