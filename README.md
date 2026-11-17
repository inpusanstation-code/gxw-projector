# GXW Ladder

GX Works2 프로젝트(**.gxw**)를 읽어 **래더로 그리고**, **소프트 PLC로 시뮬레이션**하며, **Factory IO**(Modbus TCP 또는 OPC UA)와 연결하는 데스크톱 앱.
(pywebview + 스타터 키트 구조)

## 실행
`run.bat`을 더블클릭한다. 처음 한 번은 필요한 것을 알아서 설치한다(uv, 파이썬과 패키지, WebView2 런타임). 인터넷이 필요하다.

## 할 수 있는 것
| 화면 | 기능 |
|---|---|
| 래더 | .gxw / 명령어 CSV 열기(Ctrl+O), 프로그램(POU) 고르기, 래더 그리기, ▶ 실행(F5)·정지·초기화, 통전 표시, 접점·코일 눌러 ON/OFF, 장치 모니터(비트·워드 값 바꾸기), 장치 찾기, 확대(Ctrl+휠), 고른 회로 AI 설명(Alt+Q) |
| I/O · Factory IO | **Modbus TCP**: Factory IO 'Modbus TCP/IP Server' 드라이버에 클라이언트로 연결, I/O 매핑 표(센서→X, Y/M→코일, D↔레지스터) · **OPC UA**: 모든 장치를 태그(`ns=2;s=X0`)로 내보내는 서버 — Factory IO 'OPC Client DA/UA', Node-RED, SCADA가 붙음 |
| 명령어 | 명령어 목록, **편집**(고쳐서 Ctrl+Enter로 바로 시뮬레이션, 편집본 저장/원래대로), 처음 보는 명령 코드 **알려 주기**·**CSV로 코드 배우기**, CSV(GX Works2용)·명령어·글자 래더 저장 |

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
python tools/preview.py project.gxw                         # 브라우저로 화면 미리보기(개발용)
python -m pytest tests
```

## AI 연결
오른쪽 위 AI 칸(또는 ⚙ 설정)에서 공급자를 고른다. API 키는 Windows 자격 증명 관리자에 저장된다.
