# GXW Ladder

GX Works2 프로젝트(**.gxw**)를 읽어 **래더로 그리고**, **소프트 PLC로 시뮬레이션**하며, **Factory IO**(Modbus TCP 또는 OPC UA)와 연결하는 데스크톱 앱.
(pywebview + 스타터 키트 구조)

## 실행
`run.bat`을 더블클릭한다. 처음 한 번은 필요한 것을 알아서 설치한다(uv, 파이썬과 패키지, WebView2 런타임). 인터넷이 필요하다 — 이때만 진행 창이 보인다.
그다음부터는 **검은 창 없이** 켜진다(`run.bat`이 `start.vbs`에 넘기고 바로 닫힘). 첫 실행 때 앱 폴더에 생기는 **`GXW Ladder` 바로가기**를 바탕 화면·작업 표시줄에 두면 창이 한순간도 안 뜬다.
패키지 맞추기가 실패하면 알림 창이 뜨고 내용은 `data\run.log`에 남는다. 무슨 일인지 직접 보려면 `run.bat --console`.

## 업데이트 (🔔)
GitHub `inpusanstation-code/gxw-projector`의 main에 올라온 새 버전을 앱이 알아서 확인한다(켤 때·창으로 돌아올 때·30분마다). 새 버전이면 위 막대 🔔에 빨간 점 → 눌러서 [지금 업데이트].
- 처음 한 번: ⚙ 설정 → 업데이트 → **GitHub 토큰**(비공개 저장소라 필요). GitHub → Settings → Developer settings → Fine-grained tokens → 저장소 gxw-projector, 권한 **Contents: Read-only**. 토큰은 Windows 자격 증명 관리자에 저장된다.
- 앱 폴더가 `git clone`으로 받은 것이면 `git pull`로, 아니면 토큰으로 zip을 받아 바꾼다. `data/`(설정·편집본·매핑·배운 명령 코드)는 그대로 둔다.
- 화면(web/)만 바뀐 업데이트는 창만 다시 읽는다. 파이썬이 바뀌었으면 [다시 시작] — `run.bat`으로 다시 켜서 패키지도 맞춘다.
- git 폴더에서 직접 고친 파일이 있으면 덮어쓰지 않고 알려 준다.

## 할 수 있는 것
| 화면 | 기능 |
|---|---|
| 래더 | .gxw / 명령어 CSV 열기(Ctrl+O), 프로그램(POU) 고르기, 래더 그리기, ▶ 실행(F5)·정지·초기화, 통전 표시, 접점·코일 눌러 ON/OFF, 장치 모니터(비트·워드 값 바꾸기), 장치 찾기, 확대(Ctrl+휠), 고른 회로 AI 설명(Alt+Q) |
| I/O · Factory IO | **Modbus TCP**: Factory IO 'Modbus TCP/IP Server' 드라이버에 클라이언트로 연결, I/O 매핑 표(센서→X, Y/M→코일, D↔레지스터) · **OPC UA**: 모든 장치를 태그(`ns=2;s=X0`)로 내보내는 서버 — Factory IO 'OPC Client DA/UA', Node-RED, SCADA가 붙음 |
| 명령어 | 명령어 목록, **편집**(고쳐서 Ctrl+Enter로 바로 시뮬레이션, 편집본 저장/원래대로), 처음 보는 명령 코드 **알려 주기**·**CSV로 코드 배우기**, CSV(GX Works2용)·명령어·글자 래더 저장, **.gxw로 저장**(실험) |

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
.gxw 안의 프로그램은 MELSEC 중간 코드(바이너리)로 저장돼 있고 공개된 명세가 없다. 장치(X·Y·M·D…)는 다 읽지만,
명령 코드는 지금 `LD · OUT · AND= · MOV · END`만 확인돼 있다. 처음 보는 코드는 빨간 `?3f-02`처럼 보이고 실행 때 건너뛴다.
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
오른쪽 위 AI 칸(또는 ⚙ 설정)에서 공급자를 고른다. API 키는 Windows 자격 증명 관리자에 저장된다.
