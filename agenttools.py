"""AI가 공장을 **직접 붙잡고** 고칠 때 쓰는 도구들(AI 조작 창구 mcp_server의 '조작' 수준).

사용자: "앱에서 연결된 AI가 방금 니가 한 작업들을 스스로 하게끔" — 2026-11-23에 바깥의 AI가 이 창구로 사용자의 공장을 끝까지 돌게 맞춘 방법 그대로다:
설비를 하나씩 켜 보고(gxw_pulse) · 되돌림 신호를 보고(gxw_selfcheck) · 화면을 찍어 보고(gxw_screenshot) · 설계를 고쳐 래더를 다시 만들고(gxw_design_apply)
· 장면의 설정·자리를 고치고(gxw_scene_settings · gxw_scene_move) · Factory IO를 다시 열고(gxw_fio_refresh) · 처음부터 돌려 지켜본다(gxw_start · gxw_watch · gxw_flow_state).
기록과 그림 한 장으로 추리만 하던 예전 방식은 시간 값만 바꾸며 헛돌았다.

mcp_server.Control이 이 클래스를 물려받는다. 도구 표는 AGENT_TOOLS (이름, 수준, 설명, 스키마 속성, 필수).
"""
from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path

STOCK_DIRS = [Path(p) / "Real Games" / "Factory IO" / "Scenes" for p in (r"C:\Program Files (x86)", r"C:\Program Files")]
NO_PULSE = re.compile(r"FACTORY I/O")

AGENT_TOOLS = [
    ("gxw_ref", "read", "보고·말에 넣을 **링크의 대상**을 찾는다(사용자가 누르면 그 설비·래더·코드로 가는 [[보이는 이름|대상]]). "
     "queries = 찾을 것들(설비·센서·구역 이름의 일부 \"가공기 앞 센서\"·\"Base CNC\", 장치 번호 \"X25\", 래더 회로 설명문의 일부 \"Base CNC 시작\"). "
     "답: 찾을 것마다 맞는 설비(종류·이름·장치·자리)와 래더 회로(스텝·설명문), 그리고 바로 쓸 수 있는 link 예시. 끝 보고를 쓰기 전에 부를 것.",
     {"queries": {"type": "array", "items": {"type": "string"}, "maxItems": 20}}, ("queries",)),
    ("gxw_flow_state", "read", "공정의 지금 상태: 운전 중인가, 줄마다 몇 단계(k/n)·단계 이름·무엇을 기다리는가·그 단계에 머문 초·끝까지 간 횟수. 공장이 끝까지 도는지는 '끝까지 간 횟수'가 느는 것으로 본다.", {}, ()),
    ("gxw_design_get", "read", "이 프로젝트의 공정 설계: 단계 목록(path = 고칠 때 쓰는 자리 'steps.23' · 'lines.0.steps.2', name, outs, sets, until). 래더는 이 설계에서 규칙으로 만들어진다 — 래더를 직접 고치지 말고 설계를 고칠 것. "
     "큰 설계는 길다 — 고칠 곳만 보려면 path(앞부분 'top' · 'steps' · 'lines.3' · 'stackers.0')를 준다. "
     "text = 설계를 사람 글로도, roles = 설비마다 목적·표준 순서(unit_roles).",
     {"path": {"type": "string", "description": "이 자리로 시작하는 것만 — 'lines.3' · 'steps' · 'stackers' · 'top'"},
      "text": {"type": "boolean", "default": False}, "roles": {"type": "boolean", "default": False}}, ()),
    ("gxw_layout", "read", "설비 배치: 설비마다 번호·종류(prefab)·자리(x, z 미터)·높이·향하는 쪽(fx, fz)·동작 방식·태그(장치·이름·원래 뜻 role). near(장치 이름) 또는 at([x, z] 미터)와 radius(미터)를 주면 그 곁의 것만 — "
     "그때는 태그 없는 설비(가이드 Aligner·틀·FreeRoller …)도 나온다(부품이 비뚤어지거나 떨어지는 곳을 볼 때).",
     {"near": {"type": "string"}, "at": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}, "radius": {"type": "number", "default": 3}}, ()),
    ("gxw_cameras", "read", "Factory IO에 저장된 카메라 목록(번호·이름·보는 자리 x, z) — gxw_screenshot의 camera에 번호를 준다. 'TOP …'은 위에서 내려다보는 카메라, "
     "'GXW NN'·'GXW NNb/c/d'는 같은 곳을 비스듬히 네 방향에서 보는 카메라. near(장치) 또는 at([x, z])를 주면 그 곁의 카메라를 가까운 순으로(limit개) — "
     "위에서는 안 보이는 것(입구 칸 안·틀에 걸린 것·높이)은 비스듬한 카메라 여러 개로 찍어 볼 것.",
     {"near": {"type": "string"}, "at": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}, "limit": {"type": "integer", "default": 12}}, ()),
    ("gxw_screenshot", "read", "Factory IO 화면을 한 장 찍어 그림으로 돌려준다. camera(저장된 카메라 번호)를 주면 그 카메라로 바꾼 뒤 찍는다. near(장치 이름)를 주면 그 설비에 가장 가까운 위 카메라로. "
     "crop([x0, y0, x1, y1] 0~1)을 주면 화면의 그 부분만 크게(작은 것 — 부품이 돌아갔는지·가이드 끝과 입구 틀 — 을 볼 때). "
     "설비가 실제로 어디에 있고 부품이 어디에 서 있는지는 이것으로 확인할 것(짐작 금지). 다른 것(앱의 따라가기·사용자)이 카메라를 바꿀 수 있으니 찍을 때마다 camera를 줄 것.",
     {"camera": {"type": "integer"}, "near": {"type": "string"}, "width": {"type": "integer", "default": 1024},
      "crop": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4}}, ()),
    ("gxw_try", "control", "손으로 해 보기: PLC를 STOP에 두고 steps[{device, value, seconds}]를 **차례로 켜 둔 채**(앞 것을 풀지 않고) 진행하며, 차례마다 바뀐 센서(되돌림 신호·Detected·Clamped …)를 돌려준다. "
     "집게·클램프·크레인처럼 여러 출력을 순서대로 맞춰야 하는 설비의 올바른 순서를 찾을 때 — 한 차례에서 기대한 신호가 안 오면 그 차례에서 멈추고 무엇이 안 왔는지 알려 준다(expect). "
     "camera를 주면 끝난 뒤 그 카메라로 한 장 찍어 같이 돌려준다. 끝나면 이 도구가 켠 출력을 모두 꺼 둔다(release=false면 그대로 — gxw_force on=false 또는 gxw_start가 푼다). "
     "성공한 순서만 설계(gxw_design_apply)에 옮길 것.",
     {"steps": {"type": "array", "items": {"type": "object"}, "description": "[{device, value(기본 true), seconds(기본 1), expect(이 차례에서 켜지거나 바뀌어야 할 센서 — 없으면 안 봄)}]"},
      "camera": {"type": "integer"}, "release": {"type": "boolean", "default": True}}, ("steps",)),
    ("gxw_burst", "read", "부품이 움직이는 순간을 연속으로 찍어 한 장(번호·초가 적힌 바둑판)으로 돌려준다 — 한 장으로는 안 보이는 것(어디서 비뚤어지는지·떨어지는지·집게가 언제 잡는지)을 볼 때. "
     "camera(번호) 또는 near(장치)로 구도를 정하고 — 찍는 내내 그 카메라로 다시 맞춘다(다른 곳이 카메라를 바꿔도). until{device, value}를 주면 그 사건이 일어나는 순간(많아야 wait초)부터 찍는다 — 시간을 어림해 찍지 말고 보려는 사건을 until로. "
     "frames(많아야 12) · every(초, 찍는 데 0.3초쯤 걸린다) · crop([x0, y0, x1, y1] 0~1 — 화면의 그 부분만 크게).",
     {"camera": {"type": "integer"}, "near": {"type": "string"}, "until": {"type": "object"}, "wait": {"type": "number", "default": 60},
      "frames": {"type": "integer", "default": 9}, "every": {"type": "number", "default": 0.5},
      "crop": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4}}, ()),
    ("gxw_stock_scene", "read", "Factory IO에 들어 있는 기본 장면에서 설비의 자리를 읽는다(설비 간격이 맞는지 비교할 때 — 계산으로 짐작하지 말 것). name을 안 주면 장면 이름 목록, "
     "주면 그 장면의 설비(prefab · x, y, z 미터 · 향하는 쪽) — prefabs(종류 이름 목록)로 거를 수 있다.",
     {"name": {"type": "string"}, "prefabs": {"type": "array", "items": {"type": "string"}}}, ()),
    ("gxw_scene_settings", "setup", "Factory IO 장면 파일의 설정(Emitter의 간격·총 개수·부품·받침, 센서의 감지 거리)을 읽는다. changes[{id, field, value}]를 주면 장면 파일에 넣는다(백업). "
     "넣은 뒤에는 gxw_fio_refresh로 Factory IO를 다시 열어야 먹는다.",
     {"changes": {"type": "array", "items": {"type": "object"}}}, ()),
    ("gxw_scene_move", "setup", "장면 파일에서 설비 하나의 자리·높이·방향을 고친다(백업). device(그 설비의 태그 장치) 또는 part(gxw_layout의 번호)로 고르고, x·z(미터, 1/8 m 칸으로 맞춰짐) · y(높이 미터, 1/8 m 칸)와 forward([fx, fz] — 0·±1)를 준다. "
     "높이·자리가 맞는지는 gxw_views로 여러 각도에서 잘 되는 같은 설비와 견줘 볼 것. 넣은 뒤 gxw_fio_refresh. 사용자가 놓은 설비를 옮기는 일이니 화면과 기본 장면으로 확인한 근거가 있을 때만, 한 번에 하나씩.",
     {"device": {"type": "string"}, "part": {"type": "integer"}, "x": {"type": "number"}, "z": {"type": "number"}, "y": {"type": "number"},
      "fine": {"type": "number", "description": "1/8 m 칸 사이 미세 위치(미터, 장면 파일의 FinePosition — 어느 방향인지는 gxw_views로 확인)"},
      "forward": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}}, ()),
    ("gxw_align_entry", "setup", "가공기 입구(받침) 줄에 맞춰 가이드 두 개를 대칭으로 놓는다: entry = 입구 센서 장치(예: 'At entry' 반사형 센서 — 맞은편 반사판과의 가운데를 입구 줄로 잡는다), "
     "guides = [가이드 번호, 가이드 번호](gxw_layout의 번호, 컨베이어 양쪽), width = 두 가이드 곧은 부분 사이 통로 폭(미터, 원료 폭 + 조금 — 입구 받침 안쪽 폭보다 좁게). "
     "1/8 m 칸과 미세 위치(FinePosition)를 같이 써서 맞추고, 바뀐 자리를 돌려준다. 가이드의 곧은 줄이 자리 값에서 안쪽으로 얼마나 들어와 있는지는 inset(기본 0.03 m — Aligner3에서 잼). "
     "놓은 뒤 gxw_fio_refresh → gxw_screenshot(위 카메라 crop)으로 통로 가운데가 입구 받침 가운데와 같은 줄인지 볼 것.",
     {"entry": {"type": "string"}, "guides": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2},
      "width": {"type": "number", "default": 0.44}, "inset": {"type": "number", "default": 0.03}}, ("entry", "guides")),
    ("gxw_views", "read", "한 설비를 **여러 각도에서** 한 번에 본다: near(장치) 또는 at([x, z]) 곁의 카메라(비스듬한 GXW NN·b·c·d와 위 TOP) 가운데 가까운 것 n개(기본 4)로 찍어 한 장(2×2)에 붙여 돌려준다. "
     "높낮이·자리가 맞는지(설비가 컨베이어 위·옆 어디에 떠 있는지, 받침과 틈이 있는지)는 위에서 한 장으로는 안 보인다 — 잘 되는 같은 종류의 설비도 같은 방법으로 찍어 견줄 것. crop([x0,y0,x1,y1])으로 화면 가운데만 크게.",
     {"near": {"type": "string"}, "at": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}, "n": {"type": "integer", "default": 4},
      "crop": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4}}, ()),
    ("gxw_lost", "read", "넘어짐·떨어짐·끼임 점검: Factory IO는 아이템이 쓰러지거나 바닥에 떨어져도 알려 주지 않는다 — **부품을 보는 센서를 기다리며 stall초 넘게 서 있는 줄**을 찾아 "
     "그 구간(앞 센서 → 기다리는 센서)의 자리·그 단계가 켜는 설비·지금 값을 주고, photos면 그 구간을 위(TOP)와 비스듬히(GXW) 찍어 한 장으로 돌려준다(쓰러짐·바닥·비뚤게 걸림은 비스듬한 그림에서 보인다). "
     "seconds를 주면 그동안 지켜보며 평소보다 3배 넘게 오래 걸린 단계(걸렸다 풀린 곳)와 내내 켜져 있던 부품 센서(비뚤게 걸려 센서를 가린 것)도 적는다. "
     "떨어진 것이 확인되면: 원인(밀기 시간·회전 시점·틈·가이드)을 고친 뒤 그 줄의 단계 레지스터(reg)를 gxw_write_device로 0으로 — 다음 부품을 받는다(떨어진 부품은 바닥에 남는다, 깨끗이 하려면 gxw_start).",
     {"seconds": {"type": "number", "default": 0}, "stall": {"type": "number", "default": 20}, "photos": {"type": "boolean", "default": True},
      "max": {"type": "integer", "default": 3}, "at": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2,
                                                           "description": "멈춘 줄이 없어도 이 자리([x, z])를 찍어 본다(사용자가 쓰러진 것을 본 곳)"}}, ()),
    ("gxw_app_view", "control", "이 앱(GXW Projector) 창을 찍어 그림으로 돌려준다 — 새로 만든 화면이 실제로 어떻게 보이는지 확인할 때. "
     "open = 먼저 열 화면: qa(QA 세션 켜기) · wh_sort(설비 설정 창 열기) · equip(설비 설정 창의 tab: sort|multi|scene|align, part를 주면 그 설비의 [자세히 설정]도 편다) · close(열린 창 닫기) · reload(화면 파일을 고친 뒤 다시 읽기) · 없으면 지금 화면 그대로. "
     "QA를 켜도 밖의 AI가 조작 중인 것으로 표시해(10분) 앱의 자동 고치기·투입 방식 바꾸기는 쉰다.",
     {"open": {"type": "string", "enum": ["qa", "wh_sort", "equip", "fio", "flow", "flow_sel", "flow_edit", "move", "dock", "embed_on", "embed_off", "shot", "close", "reload", "hmi", "io", "ladder", "learn", "learn_pick"], "description": "learn = 래더에서 그 장치(tab: X0)를 우클릭한 메뉴 · learn_pick = 열린 우클릭 메뉴에서 글자(tab)가 든 줄 누르기"},
      "click": {"type": "string", "description": "보이는 단추 가운데 이 글자가 든 첫 단추를 누른다(예: '공장 가동') — HMI·화면 흐름 확인용"},"tab": {"type": "string"}, "part": {"type": "integer"}, "line": {"type": "integer"}, "say": {"type": "string", "description": "앱 밖에서 화면을 시험할 때만: QA 칸에 이 글을 넣고 [AI에게 시키기]를 누른다(앱 안의 AI는 쓰지 말 것)"}, "wait": {"type": "number", "default": 3}, "width": {"type": "integer", "default": 1400}}, ()),
    ("gxw_scene_add", "setup", "장면 파일에 설비를 하나 넣는다 — 장면에 이미 있는 설비(like = gxw_layout의 번호)를 **방향·높이까지 그대로 복제**해 x·z(미터, 1/8 m 칸)에 놓는다(백업). "
     "부품이 비뚤어지거나 바닥에 떨어지는 곳에 가이드(Aligner)·틀을 더할 때 — 같은 일을 잘 하고 있는 곳의 가이드를 본뜨고, 그 가이드가 제 컨베이어에서 놓인 자리만큼 옮겨 놓을 것. "
     "turn(°)을 주면 세로축으로 더 돌린다(본뜬 설비가 놓인 컨베이어 방향 → 새 컨베이어 방향만큼). 태그가 있는 설비(멈춤 날·센서 …)면 빈 Modbus 칸에 잇고 **이 프로젝트의 매핑에도 장치로 잇는다**(name = 새 태그 이름). "
     "넣은 뒤 gxw_fio_refresh(열리지 않으면 앱이 백업으로 되돌린다). **태그 있는 설비를 복제했으면 gxw_try로 켬/끔에 따라 실제로 움직이는지 꼭 확인** — "
     "Twin-Cell에서 복제한 멈춤 날(StopBlade)은 신호를 안 따르고 늘 막았다(그럴 땐 백업으로 되돌리고 사용자에게 Factory IO에서 직접 놓아 달라고 할 것).",
     {"like": {"type": "integer"}, "x": {"type": "number"}, "z": {"type": "number"}, "y": {"type": "number"}, "turn": {"type": "number"}, "name": {"type": "string"}}, ("like", "x", "z")),
    ("gxw_scene_install", "setup", "**장면에 설비를 새로 놓는다 — 종류 이름으로.** 공정에 필요한 설비가 장면에 없으면(센서 · 멈춤 날 · 컨베이어 · 가이드 · 위치 결정기 · 탱크 · Remover …) 사용자에게 놓아 달라고 하지 말고 이것으로 놓는다. "
     "인자 없이(또는 find: 글) = 놓을 수 있는 종류: in_scene(이 장면에 있는 종류 · 개수) · from_stock(장면엔 없지만 Factory IO 기본 장면에서 틀을 빌릴 수 있는 종류와 그 신호). "
     "prefab · x · z(미터, 1/8 m 칸) · y(높이 m — 곁의 같은 줄 설비와 같게) · turn(틀에서 세로축으로 더 돌릴 각도°) · name(태그 이름) · like(이 장면의 같은 종류 설비 번호 — 그것의 방향·높이를 본뜸)로 놓는다. "
     "태그(2진 · 아날로그 모두)는 새 열쇠로 Modbus 칸과 이 프로젝트의 I/O에 이어진다. 놓은 뒤 gxw_fio_refresh → gxw_screenshot으로 확인 → 어긋나면 gxw_scene_move → 장치를 gxw_design_apply로 단계에 넣는다. "
     "같은 자리에 같은 종류가 이미 있으면 놓지 말 것(겹친다). 센서를 구간에 놓는 일은 gxw_block_sensors가, 틈·어긋남은 gxw_align · gxw_fit_part가 먼저다.",
     {"prefab": {"type": "string"}, "find": {"type": "string"}, "x": {"type": "number"}, "z": {"type": "number"}, "y": {"type": "number"}, "turn": {"type": "number"},
      "name": {"type": "string"}, "like": {"type": "integer"}}, ()),
    ("gxw_scene_remove", "setup", "장면 파일에서 설비 하나를 뺀다(백업). part = gxw_layout의 번호. 태그 없는 설비(가이드 Aligner·틀·장식)는 그냥, "
     "태그 있는 설비(센서·위치 결정기 …)는 tagged=true로 — Modbus 칸 연결을 비우고 프로젝트 매핑에서도 장치를 지운다. **설계가 그 장치를 쓰고 있으면 빼지 않는다**(먼저 gxw_design_apply로 단계에서 뺄 것). 뺀 뒤 gxw_fio_refresh.",
     {"part": {"type": "integer"}, "tagged": {"type": "boolean", "default": False}}, ("part",)),
    ("gxw_scene_link", "setup", "이 프로젝트에 이어진 Factory IO 장면 파일을 바꾼다(래더·I/O 매핑은 그대로, 장면 연결만) — Factory IO에 열린 장면과 앱에 이어진 장면이 다를 때 "
     "(배치도·걸림 판단·설비 제안이 엉뚱한 장면을 보고 있다). path = 장면 파일 경로, 또는 name = 파일 이름(예: twin_pj_2) — 이름이면 프로젝트 파일 곁 폴더·최근 장면에서 찾는다. 인자 없이 = 지금 이어진 장면과 후보 목록.",
     {"path": {"type": "string"}, "name": {"type": "string"}}, ()),
    ("gxw_scene_wire", "setup", "장면에 있는 설비의 태그 가운데 **드라이버(Modbus 서버)에 안 이어진 것**을 잇는다 — 푸셔·컨베이어·센서가 gxw_layout에 있는데 그 출력/입력 장치가 없을 때"
     "(설계에 '그 장치가 없다'고 못 쓰는 경우). names를 안 주면 목록만: unwired(안 이어진 태그) · faults(Factory IO에서 고장·강제 값이 켜진 태그 — 신호를 줘도 안 움직이는 원인). "
     "names[태그 이름]를 주면 장면 파일에 잇고(백업) 프로젝트 매핑에 새 장치를 넣는다, unfault(기본 true)면 고장·강제도 끈다. 그 뒤 gxw_fio_refresh → 새 장치를 gxw_design_apply로 설계에.",
     {"names": {"type": "array", "items": {"type": "string"}}, "unfault": {"type": "boolean", "default": True},
      "unwire": {"type": "array", "items": {"type": "string"}, "description": "떼어 낼 태그 이름 — Modbus 서버의 2진 칸은 256개까지라 가득 찼을 때, 래더가 안 쓰는 태그를 떼어 칸을 비운다(names와 같이 주면 뗀 칸에 바로 잇는다)"}}, ()),
    ("gxw_sort", "control", "분류 기준: 분류에 쓰이는 설비(푸셔 · 멈춤 날 · 턴테이블 · 집게 · 휠/암 분류기 · 위치 결정기)마다 출력 · 곁의 센서(무엇인지 알려 주는 비전·저울·RFID 먼저, 지금 값) · "
     "설계에서 그 설비를 움직이는 곳과 지금 조건. part를 안 주면 목록만. part + dev(센서) + op(on|off|=|<>|>|>=|<|<=) + values[숫자]를 주면 그 설비의 기준을 바꾼다"
     "(values가 여럿이고 op가 = 이면 '그 가운데 하나'). 설계가 그 설비를 아직 안 쓰면 바꾸지 못하고 ask(해야 할 일)를 돌려준다 — 그때는 gxw_design_apply로 줄을 새로 만든다.",
     {"part": {"type": "integer"}, "dev": {"type": "string"}, "op": {"type": "string"}, "values": {"type": "array", "items": {"type": "number"}}}, ()),
    ("gxw_design_apply", "control", "공정 설계를 고치고 래더를 다시 만들어 바로 넣는다(편집본·설계 저장, 앱에서 되돌리기 가능). ops[{op: set|insert|append|remove, path, index?, value}] — path는 gxw_design_get의 자리. "
     "단계 = {name, outs[장치], sets[{dev, value, add_done?}], until{type: on|off|time|cmp|all, dev, sec, op, value, conds}}. 검사에 걸리면 넣지 않고 오류를 돌려준다. "
     "설계 맨 위 열쇠: feed_cont(true = 연속 투입을 래더가 늘 켬 — 기본으로 켤 것) · cont_outs(연속 투입 때 늘 돌릴 컨베이어) · always_on · rules. 병렬 줄: start · start_when(조건으로 시작) · idle_outs(기다리는 동안만 켤 컨베이어). "
     "ui.step_only[출력] = 단계에서만 켜는 출력(고장 때만 쓰는 우회 컨베이어 등) — 앱이 늘 켬·벨트 규칙에 스스로 더하지 않는다. 답의 app_added = 앱이 이번에 스스로 더한 것(늘 돌리는 출력 · 규칙 · 끼운 단계).",
     {"ops": {"type": "array", "items": {"type": "object"}}, "note": {"type": "string"}, "touch_proven": {"type": "boolean", "default": False},
      "whole_line": {"type": "boolean", "default": False, "description": "AI 팀 모드: 줄·단계 목록을 통째로 set하는 것을 정말 허락(지휘에게 알린 뒤에만)"}}, ("ops",)),
    ("gxw_failover", "control", "**고장 대체 공정**(한 라인의 설비가 고장 나면 그 라인의 원료를 상대 라인의 설비로 번갈아 보내 같은 제품을 계속 만든다) — 지침의 [고장 대체 공정 — 앱의 절차]대로. "
     "action: survey(가공기·고장 신호 · Emitter · 휠 분류기의 네 방향에 붙은 컨베이어와 틈의 멈춤 날 · 벨트가 양방향인가 · 경고등·스위치·표시 + 지금 들어가 있는 계획) · "
     "dry / build {plan}(계획 → 차례 줄 · 규칙 · 기존 줄의 가드 · 알람 · 시연 스위치를 앱이 한꺼번에 만든다. 다시 부르면 앞서 만든 것을 걷어 내고 새로) · remove · panel {x, z}(시연 패널을 장면에 놓는다) · "
     "**purge_exit {sorter(휠 분류기의 출력 장치), side?, install?}**(고장이 난 순간 **이미 나와 있던 원료를 치울 자리** — 옆에 컨베이어가 없는 분류기가 앞 틈의 멈춤 날에 기대어 "
     "원료를 바깥 바닥의 Remover로 던진다. survey의 sorters[].exits가 그런 분류기다. install이면 빠진 멈춤 날·바닥 Remover를 놓는다 → plan.purge{steps}에 넣으면 앱이 정리 줄을 만든다. "
     "컨베이어 위에 Remover를 올려 지우는 것은 하지 않는다) · purge {belts}(예전 방식 — 벨트 끝 위의 Remover. 쓰지 말 것).",
     {"action": {"type": "string", "enum": ["survey", "dry", "build", "remove", "panel", "purge_exit", "purge"]}, "plan": {"type": "object"}, "x": {"type": "number"}, "z": {"type": "number"}, "name": {"type": "string"},
      "sorter": {"type": "string"}, "side": {"type": "string", "enum": ["left", "right"]},
      "belts": {"type": "array", "items": {"type": "string"}}, "install": {"type": "boolean", "default": False}}, ()),
    ("gxw_transfer_test", "control", "길 시험 — on[출력]을 강제로 켜고 off[출력]을 강제로 끈 채 seconds(기본 90) 동안 watch[길을 따라 놓인 센서·비전 — 지나가는 차례대로]를 30 ms마다 읽어 "
     "**센서마다 원료가 몇 개 지나갔는지** 센다(처음 센서 N개 → 마지막 센서 몇 개 = 몇 개 중 몇 개가 넘어갔나). start: true면 처음부터 다시 돌리고 시작. 끝나면 강제를 모두 푼다. "
     "컨베이어를 거꾸로 돌리거나 분류기·멈춤 날을 다르게 써서 새 길이 되는지 볼 때 — 설계에 넣기 전에 이것으로 6개 넘게 확인할 것.",
     {"on": {"type": "array", "items": {"type": "string"}}, "off": {"type": "array", "items": {"type": "string"}}, "watch": {"type": "array", "items": {"type": "string"}},
      "seconds": {"type": "number", "default": 90}, "start": {"type": "boolean", "default": False}}, ("watch",)),
    ("gxw_agent_hold", "control", "**앱 밖에서 일하는 AI 전용** — 앱의 AI가 돌고 있으면 멈추고, minutes(기본 30, 많아야 120) 동안 새로 뜨지 않게 잡아 둔다(자동 고치기도 쉰다). "
     "같은 공장을 앱 AI와 동시에 고치면 서로의 설계·장면을 덮어쓴다 — 밖에서 설계·장면을 고치기 전에 부르고, 끝나면 minutes: 0으로 푼다. 앱의 AI 자신은 부르지 말 것.",
     {"minutes": {"type": "number", "default": 30}}, ()),
    ("gxw_scene_reversible", "setup", "한 방향 벨트 컨베이어를 **그 자리에서 양방향으로** 바꾼다(새로 놓지 않는다) — device = 그 컨베이어의 출력 장치. 있던 출력은 정방향 그대로, 역방향 출력이 하나 더 생겨 매핑에 이어진다(백업). "
     "고장 우회처럼 기존 컨베이어를 거꾸로 돌려 길을 만들 때. 넣은 뒤 gxw_fio_refresh → gxw_pulse로 역방향 확인 → 설계에(정·역을 같이 켜지 않게, 역방향은 ui.step_only에).",
     {"device": {"type": "string"}}, ("device",)),
    ("gxw_proven", "control", "검증된 판 — 앱이 '끝까지 도는 것을 본' 줄·늘 켜기·규칙의 모양을 적어 둔 것과 지금 설계를 견준다. **예전에 되던 것이 안 될 때 · 기존 줄을 고치기 전에** 부른다. "
     "답: changed(그때와 달라진 줄 — 어느 열쇠·몇 단계) · top_changed(빠지거나 더해진 늘 켜기·규칙) · unproven(아직 끝까지 도는 것을 못 본 줄). "
     "restore[줄 이름 | 'cont_outs' | 'always_on' | 'start_outs' | 'idle_outs' | 'rules' | 'all'] = 그 부분만 검증된 판으로 되돌려 래더를 다시 만든다. all: true = 같은 줄도 보여 줌. "
     "gxw_design_apply는 검증된 것을 바꾸는 고침을 한 번 거절한다(특수 상황이면 새 줄을 덧붙이고, 그 줄이 원인이면 touch_proven: true로).",
     {"restore": {"type": "array", "items": {"type": "string"}}, "all": {"type": "boolean", "default": False}}, ()),
    ("gxw_gaps", "read", "컨베이어·저울·분류기 사이의 틈을 배치에서 찾는다(부품이 아래로 빠지는 곳). 같은 방향으로 이어지는 두 설비의 앞 끝과 뒤 끝 사이가 min(미터, 기본 0.1)보다 넓으면 보고한다 — "
     "길이: 벨트·롤러는 이름의 NM, ConveyorScale은 뒤 0.625·앞 0.5, PopUpWheelSorter 0.5·0.5(기본 장면 Sorting by Weight에서 잰 값). 그 틈 안에 놓인 FreeRoller·가이드도 같이 적는다. "
     "사진에서 부품이 걸린 것인지 떨어진 것인지 헷갈리면 이것과 gxw_views(비스듬히)로 본다.",
     {"min": {"type": "number", "default": 0.1}, "max": {"type": "number", "default": 1.0}}, ()),
    ("gxw_photo", "control", "설비를 **보기 좋은 구도**로 찍는다 — device(그 장치가 달린 설비) 또는 at[x, z]를 비스듬히 네 방향에서 찍어 번호 붙은 한 장으로. 문서·보고용 사진, 설비의 생김새를 볼 때(위에서 본 사진은 알아보기 어렵다). "
     "pitch = 내려다보는 각도(기본 42 — 가리면 60), zoom = 휠 칸(+ 다가감). **문서에 넣기**: 찍은 뒤 use(번호) · slot(flow | equipment | tech | problem:번호) · caption을 주면 그 사진을 완성·설명의 문서 그림으로 — 글과 맞고 잘 보이는 것만, 남발하지 말 것. box[왼, 위, 오, 아래](0~1)로 자른다. "
     "찍는 동안 사용자의 마우스 커서가 잠깐씩 움직인다.",
     {"device": {"type": "string"}, "at": {"type": "array", "items": {"type": "number"}}, "pitch": {"type": "number", "default": 42}, "zoom": {"type": "integer", "default": 0}, "use": {"type": "integer"},
           "slot": {"type": "string"}, "caption": {"type": "string"}, "box": {"type": "array", "items": {"type": "number"}}}, ()),
    ("gxw_camera_mouse", "control", "Factory IO의 카메라를 진짜 마우스 입력으로 움직인 뒤 화면을 찍어 돌려준다 — 저장된 카메라(gxw_cameras)로 안 보이는 각도·거리에서 볼 때. "
     "kind: rotate(오른쪽 단추 끌기 = 돌려 보기) · pan(가운데 단추 끌기 = 옆으로 옮기기) · zoom(휠). dx·dy = 끄는 양(픽셀 — **민감하다: 20~60부터**), wheel = 휠 칸 수(+ 다가감, 1~3). "
     "at = 창 안의 자리 [0~1, 0~1](기본 가운데). 하는 동안(0.5초쯤) 사용자의 마우스 커서가 Factory IO 창으로 갔다 돌아온다 — 꼭 필요할 때만, 한 번에 조금씩. "
     "앱의 '아이템 따라가기'나 gxw_screenshot의 camera는 저장된 카메라로 다시 바꾸므로, 이렇게 맞춘 구도는 그 전까지만 남는다.",
     {"kind": {"type": "string", "enum": ["rotate", "pan", "zoom"]}, "dx": {"type": "integer", "default": 0}, "dy": {"type": "integer", "default": 0},
      "wheel": {"type": "integer", "default": 0}, "at": {"type": "array", "items": {"type": "number"}}, "width": {"type": "integer", "default": 1024}}, ()),
    ("gxw_ladder_opt", "control", "래더 최적화(ladopt.py) — 일하는 래더는 그대로 두고, 동작이 같은 더 짧은 판(회로 설명문 유지)을 계산한다: 크기(전·후 스텝)와 시뮬레이터로 같은 동작인지 확인한 결과. "
     "try=true면 그 최적화 판을 PLC에 넣어 돌려 본다(장치 값·RUN·연결 그대로, 편집본·설계는 안 바뀜), try=false면 원래 판으로 돌아간다. 사용자가 저장할 때 옵션으로 쓰는 것이다 — 설계를 고칠 때는 원래 판에서.",
     {"try": {"type": "boolean"}}, ()),
    ("gxw_user_images", "read", "사용자가 앱의 입력칸에 붙여 넣은 그림(스크린샷)을 돌려준다 — n번째(1부터, 기본 1). 요청 글에 '그림 N장을 붙였다'가 있으면 먼저 이것으로 볼 것. 그림에 보이는 것은 사실이다.",
     {"n": {"type": "integer", "default": 1}}, ()),
    ("gxw_align", "control", "설비 자리 점검·자동 맞추기(align.py): 컨베이어 사이 틈(gap) · 중심 줄 어긋남(side) · 컨베이어에 붙어 일하는 설비(푸셔·멈춤 날·위치 결정기·피벗 암)가 "
     "Factory IO 기본 장면의 같은 설비 자리와 다른 것(fit — 옆 거리·높이·방향)을 찾아 옮길 값과 함께 돌려준다. apply=true면 fixable인 것을(ids를 주면 그것만) 장면 파일에서 옮긴다(백업 하나) — "
     "그 뒤 gxw_fio_refresh로 다시 열 것. test=true면 사본 장면에만. 푸셔·분류기가 허공에서 헛돌면(gxw_selfcheck·타이밍 점검의 empty) 먼저 이것으로 자리를 볼 것.",
     {"apply": {"type": "boolean", "default": False}, "ids": {"type": "array", "items": {"type": "string"}}, "test": {"type": "boolean", "default": False}}, ()),
    ("gxw_fit_part", "control", "설비 하나(푸셔·멈춤 날·위치 결정기·피벗 암 분류기)를 곁의 컨베이어에 맞춰 놓는다 — 기본 장면에서 읽은 자리: 푸셔 = 컨베이어 중심에서 0.875 m 옆 · 벨트보다 0.375 m 위 · "
     "미는 쪽(Right)이 컨베이어를 향함. sensor(신호를 주는 센서의 장치)를 주면 푸셔를 그 센서보다 lead(기본 0.25 m) 뒤에 둔다. apply=false면 어디가 어긋났는지와 옮길 값만.",
     {"device": {"type": "string"}, "part": {"type": "integer"}, "sensor": {"type": "string"}, "lead": {"type": "number", "default": 0.25}, "apply": {"type": "boolean", "default": False}}, ()),
    ("gxw_routine", "control", "설비 루틴(routines.py) — '조건이 맞으면 → (delay초 뒤) → 출력을 켠다(시간 또는 센서까지) → 돌아오기 → 조건이 풀리면 다시 대기'를 그 설비의 병렬 줄(모듈)로 설계에 넣고 래더를 다시 만든다. "
     "푸셔(센서가 부품을 보면 민다)·휠 분류기(값이 맞으면 구동+방향)·멈춤 날 모두 이 틀. 인자 없이 부르면 루틴을 넣을 수 있는 설비·첫 값·고를 센서 목록. "
     "넣기: key(목록의 key) 또는 device(그 설비의 장치) + opts{terms[{dev, test(on|off|=|<>|<|<=|>|>=|range|even|odd), value, value2}], delay, outs[장치], "
     "hold{type time, sec} 또는 {type on|off, dev}, back(같은 모양 또는 null), rearm(조건 센서가 풀릴 때까지 기다림), on(false면 끔)}. 비전 센서 값: 1 파랑 원료 … 9 금속 베이스.",
     {"key": {"type": "string"}, "device": {"type": "string"}, "opts": {"type": "object"}}, ()),
    ("gxw_sort_rules", "control", "분류 규칙 — 보낼 곳(줄)이 여럿인 분류 지점: 규칙을 위에서부터 보고 처음 맞는 곳으로, 안 맞으면 default. 결과는 레지스터 D700+s에(보낼 곳 번호), 보낼 곳마다 그 줄의 시작 조건이 그 값을 본다. "
     "인자 없이 부르면 지금 분류 지점들과 줄 이름·값 센서 목록. 넣기: s(0부터) + cfg{name, targets[{line(줄 이름), label}], rules[{terms[…], to(보낼 곳 번호)} | {kind: fewer|idle, to}], default}. "
     "fewer = 덜 보낸 쪽이 그곳이면(번갈아 보내기), idle = 그곳의 줄이 비어 있으면.",
     {"s": {"type": "integer"}, "cfg": {"type": "object"}}, ()),
    ("gxw_fio_speed", "setup", "Factory IO 배속: 지금 Time Scale 태그 값(실제로 도는 빠르기 — PC가 못 따라가면 정해 둔 배속보다 낮게 나온다)·설정 fio_speed·화면의 배속 단추가 켜져 있는지(speed_applied)를 읽는다. "
     "apply=true면 설정대로 맞춘다(필요하면 B 키 — Factory IO 창을 잠깐 앞으로 가져온다), value(1~4)를 주면 설정도 바꾼다. samples초 동안 Time Scale을 여러 번 읽어 평균·최소·최대도 준다.",
     {"apply": {"type": "boolean", "default": False}, "value": {"type": "integer"}, "samples": {"type": "number", "default": 5}}, ()),
    ("gxw_flow_rebuild", "control", "**사용자가 처음부터 다시 짜 달라고 할 때만.** 구조가 조금 바뀐 것은 지금 설계를 고쳐 맞출 것(다듬은 분류·시간·단계를 버리지 않게). 바뀐 배치에서 흐름을 처음부터 다시 잡아 래더까지 만든다 — 앱이 잡은 흐름 + 설비 표준(조립·옮겨 싣기·창고·가공기·분류·RFID·턴테이블·벨트). "
     "장면에 없어진 장치는 매핑·설계에서 먼저 치운다. 예전 단계·줄은 버리고(구조가 바뀌면 맞지 않는다) 시작/정지 단추·화면 설정만 물려받는다. 되돌리기에 쌓인다. 그 뒤 gxw_units로 확인 → gxw_start로 돌려 다듬는다.", {}, ()),
    ("gxw_units", "control", "**설비·센서마다 할 일 — 공장을 맡으면 맨 먼저 읽을 것.** 설비마다: 종류(조립·옮겨 싣기·창고·푸셔·멈춤 날·리프트) · 할 일 · 제 출력/되돌림 신호 · "
     "쓰는 센서(뜻: 받는 자리·얹을 자리·집는 자리·놓는 자리·도크 …) · 쓰는 컨베이어 · 표준 순서 · 지금 설계가 지키는가(status ok|fix|unused, issue). "
     "센서마다: 놓인 벨트 · 어느 설비의 것 · 흐름이 여기서 부품을 세우는가(stop). name과 apply: true면 그 설비 하나를 표준대로 이어 래더 다시(조립·옮겨 싣기·창고; 푸셔·멈춤 날·리프트는 gxw_routine). "
     "unused·fix인 설비는 그 할 일대로 이을 것 — 푸셔는 무엇을 밀지(불량 기준)를 정해 gxw_routine/gxw_sort로.",
     {"name": {"type": "string"}, "apply": {"type": "boolean", "default": False}, "sensors": {"type": "boolean", "default": False}}, ()),
    ("gxw_unit_setup", "control", "**설비의 목적대로 한 번에 맞추기 — 먼저 이것부터.** 앱이 장면에서 알아본 설비마다 정해진 일을 표준 순서로 잇는다(AI가 다시 짤 필요 없음): "
     "조립 스테이션(받는 부품 붙잡기 → 얹을 부품 도착·붙잡기 → 집힘 확인 → 얹기 → 풀고 내보내기) · 옮겨 싣기(받침 한 장 부르기 → 옮길 부품 붙잡기(정렬) → 집힘 확인 → 놓을 자리 위 → 놓기 → 제자리) · "
     "흐름의 벨트(서야 할 센서까지는 늘 돎) · 연속 투입. 인자 없이 = 무엇을 알아봤고 무엇을 바꿀지(바꾸지 않음), apply: true = 설계에 넣고 래더 다시. 그 뒤 gxw_start로 확인.",
     {"apply": {"type": "boolean", "default": False}}, ()),
    ("gxw_crane", "control", "**스태커 크레인(창고)의 넣기 · 꺼내기 순서 — 다시 찾지 말고 이것을 쓴다.** 크레인의 동작은 정해져 있다: "
     "넣기 = 쉬는 자리(55)에서 멈춤(Moving X·Z 꺼짐) → 포크 도크 쪽(그쪽 Limit) → 들어 올림(Lift) → 포크 거두기(Middle Limit) → 칸 표가 고른 빈 칸으로(멈춤) → 포크 랙 쪽(Limit) → 내려놓기 → 포크 거두기 → 쉬는 자리. "
     "꺼내기 = 꺼낼 칸으로 → 포크 랙 쪽 → 들어 올림 → 거두기 → 쉬는 자리 → 포크 도크 쪽 → 내려놓기 → 거두기. "
     "인자 없이 = 크레인마다 장치 · 도크 · 도크 쪽 포크(지금 설계가 쓰는 쪽, 없으면 배치 어림) · **이 장면의 장치로 쓴 표준 단계**(standard.store / standard.retrieve — 그대로 설계에 쓸 수 있는 steps) · "
     "지금 설계의 넣기/꺼내기 줄과 견준 것(check — 빠진 동작 · 표준에 없는 동작 · 되돌림 신호가 있는데 시간으로만 넘김 · 칸을 고정 번호로). "
     "apply: true + name = 그 크레인의 줄에서 **크레인을 쓰는 단계만** 표준으로 갈아 끼우고 래더를 다시 만든다(도크까지 들이는 앞부분 · 내보내는 뒷부분 · 시작 조건은 그대로, 칸 표의 lock/put/take도 맞춤). "
     "설계가 그 크레인을 아직 안 쓰거나 한 줄이 넣고 꺼내기를 다 하면 넣는 줄 + 꺼내는 줄 + 칸 표를 새로 만든다. 그 뒤 gxw_start로 돌려 확인하고, 고칠 것은 도크에서 팔레트가 서는 자리·들고 내리는 시간 같은 미세 조정뿐이다. 칸 번호·넣기/꺼내기 조건은 gxw_stacker. "
     "**출하 길도 앱이 만든다**: cranes[].ship = 도크에서 맞닿은 컨베이어·턴테이블을 따라 Remover까지의 길(path)과 그 **표준 단계**(steps — 턴테이블: 받는 쪽을 향함 → 받기(가운데 센서) → 멈춰 자리 잡기 → 나가는 쪽으로 돌림 → 내보내기 · "
     "컨베이어: 보내는 것과 받는 것을 같이 굴려 받는 쪽 센서까지 · 센서 없는 컨베이어는 다음 설비까지 한 단계로) · notes(확인할 것). ship: true + name(+ dest = Remover 이름) = 꺼내기 줄의 크레인 동작 뒤를 그 단계로 갈아 끼운다. "
     "다른 구간(창고로 들어가는 길 등)의 단계는 gxw_route.",
     {"name": {"type": "string"}, "apply": {"type": "boolean", "default": False}, "ship": {"type": "boolean", "default": False}, "dest": {"type": "string"}}, ()),
    ("gxw_block_sensors", "control", "**구간 센서 — 입고·출고가 같은 길을 더 빠릿빠릿하게 같이 쓰도록 센서를 더 놓고 · 옮기고 · 감지 거리를 맞춘다.** 어느 공장에나 쓴다. 구간 잠금(gxw_shared)은 도착을 알 수 있는 곳마다 구간을 나누므로 센서가 모자라면 구간이 굵어진다. "
     "인자 없이 = 찾기만 → found[{id, kind, name, why, fixable}]: add(같이 쓰는 컨베이어·턴테이블에 도착 센서가 없어 옆 설비와 한 단계로 묶여 굴림 → 센서를 놓으면 구간이 하나 더) · "
     "move(물체가 서는 컨베이어의 도착 센서가 들어오는 끝에 너무 가까워 선 물체의 꼬리가 앞 설비에 걸침 → 가는 쪽으로 옮김) · range(확산형 센서의 감지 거리가 못 미치거나 옆 컨베이어까지 닿음). "
     "apply: true(+ ids · test) = 장면 파일에 넣는다(백업, 새 센서는 I/O 매핑에도) — test: true면 사본 장면에만. 넣은 뒤 **gxw_fio_refresh로 Factory IO를 다시 열고**(사용자가 Factory IO에서 편집 중이면 저장했는지 먼저 묻는다) → "
     "use: true = 새(또는 안 쓰던) 센서에서 단계를 나누고 구간 잠금을 다시 맞춘다(래더 다시) → gxw_start로 돌려 확인. 자리·거리는 배치에서 어림한 것이라 넣은 센서가 물체를 실제로 보는지 gxw_watch·gxw_burst로 확인하고, 아니면 gxw_scene_move로 조금 옮긴다. "
     "위치 결정기 곁에는 놓지 않는다(클램프를 막는다).",
     {"apply": {"type": "boolean", "default": False}, "ids": {"type": "array", "items": {"type": "integer"}}, "test": {"type": "boolean", "default": False}, "use": {"type": "boolean", "default": False}}, ()),
    ("gxw_shared", "control", "**같은 설비를 두 줄이 쓰는 곳 — 입고와 출고(또는 두 셀)가 같은 컨베이어·턴테이블·센서를 지날 때, 될 수 있는 한 같이 움직이면서도 부딪치지 않게.** 어느 공장에나 쓴다(설비 이름이 아니라 줄이 켜는 출력으로 본다). "
     "인자 없이 = 설비를 같이 쓰는 줄 쌍마다: 함께 쓰는 설비(parts) · 지나가는 방향(way: same 같은 차례 | opposite 마주 봄 | single 설비 하나) · **구간(blocks)**: 같은 방향이면 설비 하나하나가 구간(뒤 줄이 한 칸 뒤에서 따라간다), "
     "마주 보면 통째로 한 구간(한쪽이 다 빠져나간 뒤 들어간다) — 구간마다 줄의 점유 단계(za·zb)와 잠금이 걸렸는가(locked) · alias(한 줄의 시작 센서가 상대의 길 위 = 상대의 팔레트로 헛 시작) · "
     "status: open(서로 안 본다 = 부딪칠 수 있다) | partial · locked(앱 잠금) | ok · half(손으로 건 조건 — 앱이 안 건드린다) · risk(high = 턴테이블이 끼었거나 설비 둘 이상 · low = 설비 하나 — 넘겨주는 자리일 수 있다). "
     "apply: true = open·partial 가운데 risk high인 쌍에 **구간 잠금**을 넣고 래더를 다시 만든다(pairs: [[a, b], …]로 짚으면 그 쌍만 — low도): 구간에 들어가기 바로 앞에서 '상대가 그 구간 밖'을 기다린다 "
     "(1단계부터 구간이면 시작 조건에 · 아니면 '길이 빌 때까지' 단계 — 굴리는 출력은 끄고 턴테이블의 돌림만 붙잡는다). 같은 순간에 둘이 들어가려 하면 줄 번호가 앞선 쪽만 들어간다. "
     "**refine: true(+ pairs) = 손으로 건 통째 잠금을 구간 잠금으로 바꾼다** — 시작 조건·넘어가는 조건의 `상대 줄 단계 = 0`(상대가 다 끝나야 움직임)을 빼고, 같이 쓰는 설비의 구간마다 잠가 상대가 그 설비를 쓰는 동안만 기다리게 한다(출고가 덜 끝났어도 입고가 남는 설비로 지나간다). `= 5` 같은 넘겨받기·범위 비교는 그대로 둔다. "
     "unlock: true + pairs = 앱이 넣은 잠금을 뺀다(다시 짜기 전에). 줄의 단계를 고쳐 구간이 바뀌었으면 apply를 다시 부른다(낡은 잠금은 새것으로 바뀐다). "
     "half·ok인 쌍은 사람이 건 조건이라 앱이 안 건드린다 — 통째로 막아 한쪽이 오래 기다린다면 그 조건을 빼고(gxw_design_apply) apply로 구간 잠금을 넣는 것이 더 많이 같이 움직인다. 넣은 뒤 gxw_start로 돌려 번갈아·같이 지나가는지, 서로 기다려 둘 다 서지 않는지 확인.",
     {"apply": {"type": "boolean", "default": False}, "unlock": {"type": "boolean", "default": False}, "refine": {"type": "boolean", "default": False}, "pairs": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}}, "all": {"type": "boolean", "default": False}}, ()),
    ("gxw_route", "control", "**설비에서 설비로 팔레트·부품을 옮기는 단계를 앱이 만든다 — 컨베이어·센서·턴테이블 연계를 직접 계산하지 말 것.** from · to = 설비 이름(gxw_layout의 이름 — 태그의 \"구역 |\" 앞). "
     "배치에서 맞닿은 컨베이어·턴테이블을 따라 가장 짧은 길(path)을 찾고 그 표준 단계(steps: name · outs · until — gxw_design_apply에 그대로 쓸 수 있다)와 확인할 것(notes)을 준다. "
     "턴테이블은 가운데에서 멈춘 뒤에만 돌리고 위에 있는 동안 돌림을 붙잡는다 · 방향은 태그의 원래 뜻(Roll/Reverse)으로 고른다 · 도착 센서가 없으면 다음 설비까지 한 단계로 묶는다. via = 꼭 지나갈 설비 이름들(차례대로). "
     "길을 못 찾으면(설비가 안 이어짐) 그렇게 알려 준다 — 억지로 짜지 말고 사용자에게 무엇을 놓아야 하는지 말할 것.",
     {"from": {"type": "string"}, "to": {"type": "string"}, "via": {"type": "array", "items": {"type": "string"}}, "label": {"type": "string"}}, ("from", "to")),
    ("gxw_station", "control", "**조립 스테이션**(같은 이름의 집게 + 위치 결정기 + 자리 센서 — 앱이 알아본다): 받는 부품을 바에 붙여 붙잡고 → 얹을 부품이 올 때까지 기다려 붙잡고 → 집힌 것(Item detected)을 확인해 얹고 → 풀어 내보내는 것이 기본. "
     "인자 없이 = 스테이션 목록·장치·표준 순서와 설계가 기본을 어기는 곳(두 줄이 나눠 맡음 · 기다리지 않는 신호). apply: true(name 없으면 어기는 스테이션 모두) = 설계에서 그 스테이션을 표준 조립 줄 하나로 바꾸고 래더를 다시 만든다"
     "(받는 쪽 줄의 조립 부분을 바꾸고 뒤는 잇는다 · 얹을 부품을 나르는 줄은 자리가 비면 그 자리까지만). 그 뒤 gxw_start로 확인.",
     {"apply": {"type": "boolean", "default": False}, "name": {"type": "string"}}, ()),
    ("gxw_continuity", "control", "**끊김 점검 — 공장은 끊임없이 돈다.** 서도 되는 이유는 ① 공정(설비에서 일함) ② 병목(다음 자리가 참)뿐이다. "
     "답: design(설계에서 이유 없이 서는 곳 — 연속 투입 꺼짐 · 흐르기만 하는 컨베이어가 단계에서만 켜짐 · 부품 하나만 따라가는 긴 줄) · "
     "live(공장이 돌고 있으면 지금 서 있는 줄마다 이유 판정: bottleneck 다른 줄을 기다림 / process 설비 신호를 기다림 / idle 이유 없이 섬 — 부품을 옮길 설비가 꺼짐) · next(할 일). "
     "fix: true면 AI 없이 고칠 수 있는 것(연속 투입 켜기 · 흐르기만 하는 컨베이어를 cont_outs에)을 설계에 넣고 래더를 다시 만든다 — 그 뒤 gxw_start로 확인. 긴 줄은 gxw_split_line.",
     {"fix": {"type": "boolean", "default": False}, "stall": {"type": "number", "default": 10}}, ()),
    ("gxw_split_line", "control", "연속 투입용: 긴 줄 하나(line 0 = 본 흐름, n = 병렬 줄 n)를 구간으로 나눠 구간마다 따로 도는 순서 회로로 바꾸고 래더를 다시 만든다. "
     "순서 회로는 줄마다 부품 하나만 따라가서, 줄이 길면 그 앞의 롤러·컨베이어가 첫 부품만 보내고 한 바퀴 내내 선다 — 나누면 구간이 끝나는 대로 다음 부품을 받는다. "
     "at = 새 구간이 시작하는 단계 번호들(1부터; 그 앞 단계가 센서 켜짐을 기다려야 한다 — 그 센서가 새 구간의 시작 지점). 앞 구간은 부품을 넘기기 전에 다음 구간이 빌 때까지 기다린다. "
     "names = 구간 이름들(첫 구간 포함). 이 줄의 단계 레지스터를 비교하던 조건(다른 줄과의 순서 맞추기)은 notes로 알려 준다 — gxw_design_apply로 다시 맞출 것.",
     {"line": {"type": "integer", "default": 0}, "at": {"type": "array", "items": {"type": "integer"}}, "names": {"type": "array", "items": {"type": "string"}}}, ("at",)),
    ("gxw_triggers", "control", "설비마다 무엇이 켜고 무엇이 끄는가(설계에서): 인자 없이 = 목록(설비 · 출력 · 켜는 조건 · 끄는 조건 · 그 조건의 자리 path · unused = 설계가 안 쓰는 설비). "
     "only_unused=true면 안 쓰는 설비만, part로 한 설비만. path + type(on|off|time) + dev | sec = 그 조건 하나를 바꾸고 래더 다시. auto=true = 안 쓰는 설비에 곁의 센서로 기본 조건을 넣음"
     "(못 잡은 것은 skip으로 — 그것은 gxw_routine·gxw_design_apply로 직접 정할 것). 모든 설비는 센서·스위치·단계 가운데 무엇으로 움직이는지가 있어야 한다.",
     {"part": {"type": "integer"}, "only_unused": {"type": "boolean"}, "path": {"type": "string"}, "type": {"type": "string"}, "dev": {"type": "string"}, "sec": {"type": "number"},
      "auto": {"type": "boolean"}}, []),
    ("gxw_stacker", "control", "창고(스태커 크레인) 칸 번호 · 칸 표. 인자 없이 = 크레인마다 장치(Target Position · 포크 · 리밋) · 칸 설정(구역 · 넣기/꺼내기 줄) · 지금 칸 표(찬 칸 번호와 넣은 값) · "
     "넣을 칸·꺼낼 칸 · 어림한 넣기/꺼내기 자리(guess). 칸 = 1~54(Target Position 값, 0 = 그 자리 멈춤, 55 = 쉬는 자리), 기본 9열 × 6단 · 1 = 입고 쪽 첫 열 맨 아래 · 가로 먼저(확인 전 — 다르면 cols·rows·order). "
     "target(크레인의 Target Position 레지스터) + set{name, cols, rows, order, zones[{name, slots '1-27', when(조건 — 없으면 기본)}], store{line, lock, put, code | code_from(레지스터 — RFID 번호 등)}, "
     "retrieve{line, lock, take, order oldest|first|last, match{op, value}(칸에 적힌 값 조건 — 개수 아님), min_count(찬 칸이 N개 이상일 때만 꺼냄)}} =설정을 설계에 넣고 래더 다시(convert 기본 true = 그 줄에서 크레인을 칸으로 보내던 고정 값·완료 횟수를 칸 표가 고른 칸으로 바꿈). "
     "line = 줄 번호(0 = 본 흐름, n = 설계의 lines[n-1]), lock = 칸으로 가기 시작하는 단계, put = 놓고 나서 처음 단계, take = 들고 나서 처음 단계. "
     "target + slots + op(occupy|clear|clear_all) + code = 칸 표를 손으로(장면에 이미 놓인 팔레트 등). 꺼낼 칸이 있을 때만 꺼내는 줄을 돌리려면 그 줄의 start_when에 cmp(꺼낼 칸 레지스터) <> 0을.",
     {"target": {"type": "string"}, "set": {"type": "object"}, "convert": {"type": "boolean", "default": True}, "slots": {"type": "string"},
      "op": {"type": "string", "enum": ["occupy", "clear", "clear_all"]}, "code": {"type": "integer", "default": 1}}, []),
    ("gxw_template", "control", "공정 템플릿(재료 투입 · 가공 · 입고 · 출고 같은 모듈): 잘 도는 줄에서 배우고, 사용자가 정한 개수만큼 같은 종류의 설비에 입히고, 고친 것을 다시 배워 버전을 올린다. "
     "action list = 템플릿과 이 설계에 입힌 인스턴스(changed = 입힌 뒤 줄이 고쳐짐, done = 끝까지 간 횟수, suggest = 고친 것이 돌고 있으니 템플릿에 반영할 만함). "
     "learn(lines = 병렬 줄 번호 1…, name, kind, update = 템플릿 id → 새 판) = 그 줄들의 장치를 '설비(기준 설비에서의 자리) + 태그의 원래 뜻'으로 바꿔 둔다 — 스태커 크레인이 있으면 그것이 기준, 창고 칸 설정도 같이. "
     "같은 설비(도크·턴테이블·크레인)를 쓰는 줄끼리는 공유 가드(서로 쉬는 동안만 시작)가 들어간다 — 한 줄에서 입고·출고가 같이 일어나는 공장. "
     "plan(id, count | anchors) = 이 장면에서 입힐 수 있는 기준 설비마다 묶어 보기(busy = 이미 설계가 씀, missing = 못 찾은 설비·태그 — 예상 자리 at[x, z]: 센서가 없으면 gxw_scene_add로 넣을 곳). "
     "apply(id, anchors) = 그 설비들에 줄을 새로 붙이고 래더 다시(busy · missing은 건너뜀). 사용자가 '창고 N개'처럼 말하면 plan count = N.",
     {"action": {"type": "string", "enum": ["list", "learn", "plan", "apply"]}, "id": {"type": "string"},
      "lines": {"type": "array", "items": {"type": ["integer", "string"]}, "description": "줄 번호 또는 '23:1-12'(그 줄의 단계 범위만 — 공장의 줄은 나누지 않는다)"},
      "name": {"type": "string"}, "kind": {"type": "string"}, "update": {"type": "string"}, "count": {"type": "integer"}, "anchors": {"type": "array", "items": {"type": "integer"}}}, ["action"]),
    ("gxw_pace", "setup", "투입 속도(아이템이 컨베이어 위에서 뭉치지 않게): 앱이 QA 내내 재 둔 구간별 '하나에 걸린 시간'·'다음 구간을 기다린 시간'(gate가 크면 그 줄 위에 아이템이 서 있다 = 뭉침), "
     "병목, 원료 Emitter의 지금 간격과 맞는 간격을 바로 준다(잰 것이 없으면 거리 ÷ 컨베이어 속도·단계 시간의 어림 — source). gxw_takt처럼 기다리지 않는다. "
     "apply=true면 그 간격(또는 interval — 장면 초)을 원료 Emitter에 넣고 Factory IO를 다시 연다. 컨베이어가 '다음 구간이 빌 때까지' 자주 서 있으면 먼저 이것.",
     {"apply": {"type": "boolean", "default": False}, "interval": {"type": "number"}}, []),
    ("gxw_takt", "setup", "연속 투입의 속도 맞추기: seconds 동안 줄(구간)마다 한 바퀴(0단계를 떠나 다시 0단계)에 걸린 실제 시간을 재고, 다음 구간이 비기를 기다린 시간은 빼서 "
     "'일하는 시간'을 낸다 → 가장 느린 구간(병목) × Time Scale × margin = Emitter 간격(장면 초). apply=true면 원료 Emitter(부품을 내는 것, UpTo 0)의 간격을 그 값으로 장면에 넣고 Factory IO를 다시 연다. "
     "부품이 쌓여 떨어지면 Emitter가 공정보다 빠른 것 — 이것으로 맞출 것. 공장이 막혀 바퀴가 안 잡히면(hopeless) seconds를 늘리지 말고 막힌 곳을 고친 뒤 gxw_start부터.",
     {"seconds": {"type": "number", "default": 180}, "margin": {"type": "number", "default": 1.1}, "apply": {"type": "boolean", "default": False},
      "lines": {"type": "array", "items": {"type": "string"}, "description": "병목을 볼 줄 이름(일부만 맞아도 됨) — 없으면 Emitter가 먹이는 흐름 전부"},
      "emitters": {"type": "array", "items": {"type": "string"}, "description": "바꿀 Emitter id(E1 …) — 없으면 원료 Emitter 전부"}}, ()),
    ("gxw_fio_button", "control", "Factory IO 화면의 단추를 앱이 진짜 마우스로 누른다(사용자: 'reset the simulation 버튼도 필요하면 알아서 누르게'). "
     "button = reset(↺ reset the simulation — 실행 상태 그대로 장면만 처음으로: 물건이 사라지고 설비가 제자리) · stop_run(정지 ■ → 실행 ▶ — Reset이 안 먹을 때). "
     "**보통은 gxw_start를 쓴다**(Reset을 누르고 PLC 메모리·단계도 비우고 시작 신호까지 준다). 이것은 장면만 치우고 PLC 상태는 그대로 두고 싶을 때 — "
     "예: 바닥에 떨어지거나 끼인 물건만 치우고 래더는 지금 단계에서 계속, 또는 gxw_start가 scene_not_reset일 때 한 번 더. 답의 ok가 false면 why를 보고 사용자에게 부탁할 것. "
     "단추는 한 번만 누르고(안 먹으면 그때만 장면 다시 열기 한 번), 45초 안에 이미 확인된 리셋이 있었으면 누르지 않는다(skipped) — 일부러 다른 단추를 골라 꼭 눌러야 하면 force: true.",
     {"button": {"type": "string", "enum": ["reset", "stop_run"], "default": "reset"},
      "force": {"type": "boolean", "default": False, "description": "45초 안의 리셋이 있어도 누른다(일부러 다른 단추를 고를 때만)"}}, ()),
    ("gxw_assess", "control", "**시험 전 · 막혔다고 의심될 때 먼저** — 지금 공장이 시험할 만한지 앱이 판정한다: 신호(구동이 켜진 채 센서가 그대로인 걸림·쌓임 · 래더 단계 레지스터가 한참 그대로 · 설계 줄이 센서를 기다리며 섬 · 기다리던 사건이 안 옴) "
     "+ 화면(Factory IO를 몇 초 간격으로 두 장 찍어 움직임) + 마지막 다시 시작이 장면을 정말 되돌렸는지 → {verdict: ok | jammed | bunch | stalled | floor | not_reset | unknown, why, evidence, next}(bunch = 컨베이어·가공기 앞에 물건이 뭉침 — 한 벨트에 둘 · 이어진 벨트 끝·입구 · 가공기가 바쁜데 입구 앞에 다음 원료). "
     "act: true면 나쁠 때 곧바로 **확인되는 리셋**(Reset(↺) → 화면으로 확인 → 안 되면 한 번 더 → ■ → ▶ → 그래도 안 되면 장면 다시 열기)으로 처음부터 + 저장된 시작 신호 — 결과는 restarted. "
     "verdict가 ok가 아니면 그 공장에서 지켜보기·시험을 하지 말 것(뜻이 없다).",
     {"act": {"type": "boolean", "default": False, "description": "나쁘면 곧바로 확인되는 리셋으로 처음부터"},
      "look": {"type": "boolean", "default": True, "description": "false면 화면을 찍지 않고 신호만(빠름)"}}, ()),
    ("gxw_run_signals", "read", "**공장이 안 돈다 → 리셋하기 전에 먼저** — 래더에서 '공장을 돌리는 신호'를 찾아 표로: 운전 유지(자기유지 — 예 M0 = 가동 X0 · SCADA 가동 D9050, 끊는 것 정지 X1 · D9051) · 자동 생산(M42 = HMI 스위치 M40 · SCADA D9063) · 라인·제작 시작. "
     "줄마다 그 비트의 지금 값 · 켜는 입력과 짝지은 HMI/SCADA 단추 · 끊는 조건(정지·비상) 가운데 지금 걸린 것 · 꺼진 까닭. "
     "press: [비트 · 이름 · 단추 글자] 또는 auto: true(운전 유지·자동 생산 가운데 꺼진 것)면 **HMI 단추를 누르는 것과 같은 길**(펄스·토글 규칙 그대로)로 눌러 켜고 켜졌는지 다시 읽는다(조작 수준 필요). "
     "끊는 조건이 걸려 있으면 누르지 않고 그 까닭을 준다. 직접 값을 써서(gxw_write_device) 몰래 켜지 말 것 — 사용자가 HMI에서 보는 것과 같게.",
     {"press": {"type": "array", "items": {"type": "string"}, "description": "켤 운전 신호 — 비트(M42) · 이름 · 입력 장치 · 단추 글자('자동 생산')"},
      "auto": {"type": "boolean", "default": False, "description": "운전 유지·자동 생산 가운데 꺼진 것을 모두 켬"}}, ()),
    ("gxw_start", "control", "공장을 처음 상태로 되돌리고(Factory IO 장면 리셋 · 단계 0) PLC RUN + 시작 버튼을 눌러 처음부터 돌린다. from_beginning=false면 리셋 없이 RUN과 시작 버튼만. 길이 막혔으면(gxw_watch의 missed · hopeless) 그 공장에서 더 시험하지 말고 고친 뒤 이것부터. 제어 태그가 없는 장면(OPC 등)은 Factory IO 화면의 ■ → ▶ 단추로 되돌린다 — 답에 scene_not_reset이 있으면 장면을 못 되돌린 것이니 시험하지 말고 사용자에게 ■ → ▶를 부탁할 것, memory_cleared가 있으면 PLC 메모리가 비었으니 가동·자동 생산 같은 시작 신호를 다시 줄 것.",
     {"from_beginning": {"type": "boolean", "default": True},
      "signals": {"type": "array", "description": "다시 시작한 뒤 줄 래더의 시작 신호(가동 단추 · 자동 생산 명령 등) [{device, value, pulse?(초 — 눌렀다 떼는 신호)}] — 한 번 주면 앱이 프로젝트마다 기억해 다음 gxw_start부터 스스로 준다",
                  "items": {"type": "object"}}}, ()),
    ("gxw_repeat", "control", "같은 시험을 여러 번: runs번(많아야 6) 공장을 처음부터 돌리고(gxw_start) 저마다 성공의 사건 until{device, value}이 일어나는지 본다(wait = 그 사건의 한도, 많아야 180 — 일어나면 곧바로 다음 실행) → 성공 횟수·걸린 초. "
     "한 번 된 것으로 '고쳤다'고 하지 말고 이것으로 몇 번 중 몇 번 되는지 볼 것(부품이 돌아 오는 정도처럼 실행마다 달라지는 것이 많다). shots=true면 실행마다 camera로 한 장씩 찍어 바둑판으로 돌려준다.",
     {"until": {"type": "object"}, "runs": {"type": "integer", "default": 3}, "wait": {"type": "number", "default": 120},
      "camera": {"type": "integer"}, "shots": {"type": "boolean", "default": False}}, ("until",)),
    ("gxw_watch", "control", "**시간이 아니라 사건을 기다린다** — expect[{device, value, op?, within?}] = 일어나야 할 사건을 차례대로(예: 팔레트 투입기 켜짐 → 도착 센서 켜짐 → 단계 레지스터 >= 30). "
     "사건이 일어나는 즉시 다음 사건으로 넘어가고, 모두 일어나면 곧바로 돌아온다(reached true · 사건마다 걸린 초). 어느 사건이 제 within초(기본 20 — 그 사건이 보통 걸리는 시간의 두세 배) 안에 안 일어나면 "
     "그 자리에서 돌아와 missed(어느 사건 · 그때의 값들)를 준다 → 더 기다리지 말고 그 구간의 래더·설비를 바로 고치고 다시 돌린다. op = '=' · '!=' · '>=' · '<=' · '>' · '<'(워드 값). "
     "expect를 주면 seconds는 필요 없다. 'N분 지켜보기'는 하지 않는다. — 그 밖(예전 방식): seconds(많아야 90) 동안 지켜보며 바뀐 순간을 적어 돌려준다: 줄의 단계가 넘어간 때, 끝까지 간 횟수, devices에 적은 장치의 변화. **문제가 보이면(줄이 센서를 기다리며 stall초(기본 15) 넘게 섬 · 아이템 멈춤/사라짐 · 헛도는 설비) 곧바로 돌아와 problem을 준다 — 그때는 더 지켜보지 말고 바로 고친다.** "
     "until{device, value}를 주면 그 값이 되는 즉시, stop_plc=true면 그때 PLC를 STOP에 두고 컨베이어 출력을 끈 뒤 돌아온다(제품을 그 자리에 세워 두고 손으로 실험할 때). "
     "strict=true면 '줄이 센서를 기다리며 stall초 넘게 선 것'만 문제로 본다(다른 줄·고장이 풀리기를 기다리는 단계 · 가공 중인 아이템 · 헛도는 설비 어림은 빼고) — "
     "고친 뒤 길게 돌려 확인할 때는 strict + stall 40쯤으로 이어 부르고, 돌아오면 그 자리(gxw_lost)만 본다.",
     {"seconds": {"type": "number", "default": 30}, "devices": {"type": "array", "items": {"type": "string"}},
      "until": {"type": "object"}, "stop_plc": {"type": "boolean", "default": False}, "until_problem": {"type": "boolean", "default": True}, "stall": {"type": "number", "default": 15},
      "expect": {"type": "array", "items": {"type": "object", "properties": {"device": {"type": "string"}, "value": {"type": ["integer", "boolean"]}, "op": {"type": "string"},
                                                                             "within": {"type": "number"}, "what": {"type": "string"}}, "required": ["device"]}},
      "strict": {"type": "boolean", "default": False}}, ()),
    ("gxw_pulse", "control", "설비를 직접 움직여 본다: device를 value(기본 켬)로 seconds(기본 2) 동안 강제하고, 그동안과 푼 뒤 1초 동안 바뀐 센서를 돌려준다. keep=true면 풀지 않고 둔다(gxw_force로 푼다). "
     "PLC가 STOP이어도 된다(STOP에서는 래더가 방해하지 않는다 — 원인을 찾을 때는 STOP에서 하나씩).",
     {"device": {"type": "string"}, "value": {"type": ["boolean", "integer"], "default": True}, "seconds": {"type": "number", "default": 2}, "keep": {"type": "boolean", "default": False}}, ("device",)),
    ("gxw_selfcheck", "control", "설비 점검: 켜면 되돌림 신호가 와야 하는 설비(클램프 → Clamped, 올리기 → Limit, Z·X → Moving, 포크 → Limit …)를 하나씩 켜 보고 신호가 오는지 본다. "
     "안 오는 것은 **막혀 있거나 고장**이다(예: 곁에 놓인 센서가 클램프를 막음). near(장치)·radius로 범위를 줄 수 있다. PLC를 STOP에 두고 한다.",
     {"near": {"type": "string"}, "radius": {"type": "number", "default": 3}}, ()),
    ("gxw_ladder_diff", "read", "**래더가 원본과 어디가 달라졌나** — 지금 래더(편집본)를 파일에서 읽은 원본(.gxw를 앱이 펼친 것 / CSV·명령 목록 원본)과 프로그램·zone(설명문 '프로그램 X' 경계)별로 견준다. "
     "'예전에는 됐는데 지금 안 된다' · 누가(앱 AI·사용자) 래더를 바꿨는지 의심될 때 추리 전에 먼저 부를 것. program 또는 zone(예: 'zone5')을 주면 그 부분만. "
     "답: 부분마다 same|changed · 바뀐 곳(추가·삭제·변경 줄과 원본·지금 스텝) · 편집 기록(되돌리기 더미의 note). "
     "revert {zone: 'zone5'} 또는 {steps: [from, to]}(지금 래더의 스텝 범위에 걸친 바뀐 곳)를 주면 **그 부분만 원본으로** 되돌린다(조작 수준 · gxw_ladder_edit와 같은 길 — 편집본 저장 · 앱의 [되돌리기]).",
     {"program": {"type": "string"}, "zone": {"type": "string"}, "revert": {"type": "object", "description": "{zone: 이름} 또는 {steps: [from, to]} — 그 부분만 원본으로"},
      "limit": {"type": "integer", "default": 30}}, ()),
    ("gxw_scene_history", "read", "**장면 파일이 언제·누가(ai/user/auto)·무엇을 바꿨나** — data/scene_edits.log와 장면 곁의 백업(.bak-* · .gxw-orig-*)을 차례로 견줘 바뀐 때마다 "
     "옮긴 설비(어디서 → 어디로) · 넣은/뺀 설비 · 바뀐 설정(Emitter 간격·센서 거리)을 준다. 설비가 갑자기 떨어뜨리거나 빈 곳을 짚으면(누가 옮겼을 수 있다) 추리 전에 먼저 부를 것. "
     "path(없으면 이 프로젝트의 장면) · since('2026-12-01 09:00' 또는 '09:00'). "
     "revert {keys: [Proxy Key] | parts: [gxw_layout 번호], time?: '…'}를 주면 **그 설비의 자리·방향만** 그때로 되돌린다(time 없으면 가장 오래된 백업 = 처음 모습, keys·parts 없으면 그때와 다른 설비 모두 — 조작 수준 · 백업). 되돌린 뒤 gxw_fio_refresh.",
     {"path": {"type": "string"}, "since": {"type": "string"},
      "revert": {"type": "object", "description": "{keys?: [Proxy Key], parts?: [번호], time?: 'YYYY-MM-DD HH:MM:SS'}"}, "limit": {"type": "integer", "default": 12}}, ()),
    ("gxw_pick_probe", "control", "**3축 집게가 실제로 물건을 잡는 자리(PickX/PickY) 찾기** — PLC를 STOP에 두고 집게의 목표 출력(SetX·SetY·SetZ)을 강제로 움직여 x_range × y_range를 step 간격으로 훑으며 "
     "내려갈 때마다 감지(Detect · Box Detected)가 켜지는지 본다. fb = FB 인스턴스 이름(예: 'left3axis') 또는 FB 이름 — 래더 그대로 프로젝트의 FB 핀(SetX·PosX·Detect …)에서 장치를 스스로 찾는다. "
     "FB가 아니면 pins{set_x, set_y, set_z, pos_x, pos_y, pos_z, detect, grab?}로 장치를 준다. 값의 단위는 FB 입력 상수와 같다(1000 = 10.00). 집는 자리에 물건을 하나 둔 채(공장을 그 자리에서 세운 뒤) 부를 것. "
     "끝나면 강제를 모두 풀고 PLC를 원래 RUN/STOP으로 — 그 뒤 찾은 값으로 gxw_ladder_edit(PickX/PickY 상수) → gxw_start.",
     {"fb": {"type": "string"}, "pins": {"type": "object"}, "x_range": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
      "y_range": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}, "step": {"type": "number", "default": 50},
      "z_down": {"type": "number", "description": "내려갈 Z 목표(없으면 FB의 DownZ 상수, 그것도 없으면 1000)"}, "tol": {"type": "number", "default": 5},
      "wait": {"type": "number", "default": 5, "description": "한 번 움직일 때 기다리는 최대 초"}}, ("x_range", "y_range")),
    ("gxw_cycle_times", "read", "**구간 시간 재기(바퀴마다)** — events[{name, device, value, op?}](한 바퀴에 일어나는 차례대로 — 예: 집는 자리 도착 X47 켜짐 → 집기 끝 M515 → 팔레트 도착 …)를 0.05초마다 읽어 "
     "사건 사이 걸린 시간·바퀴 사이 쉬는 시간을 바퀴마다 표로(평균·최대) 주고 **가장 오래 걸리는 구간(병목)**을 짚는다. 시간을 채우지 않는다: until_count 바퀴가 차면 곧바로 끝, "
     "다음 사건이 stall초(없으면 앞 바퀴들의 그 구간 최대의 3배, 처음엔 60초) 넘게 안 오면 '어디서 섰는지'와 함께 일찍 끝. seconds_max는 상한일 뿐. "
     "op: = · <> · > · >= · < · <= (값 비교 — 없으면 같음). 0.05초보다 짧은 펄스는 놓칠 수 있으니 래치·단계 레지스터를 쓸 것.",
     {"events": {"type": "array", "items": {"type": "object"}, "minItems": 2, "maxItems": 12}, "until_count": {"type": "integer", "default": 3},
      "seconds_max": {"type": "number", "default": 300}, "stall": {"type": "number"}}, ("events",)),
]


def pairs(layout: dict) -> list[dict]:
    """켜면 되돌림 신호가 와야 하는 (출력, 입력) 짝 — 한 설비의 같은 묶음(role)에 2진 출력 하나와 2진 입력 하나가 있는 것.
    집게의 Grab ↔ Detected(부품이 있어야 켜짐)와 컨베이어·Emitter는 뺀다."""
    out = []
    for i, p in enumerate((layout or {}).get("parts") or []):
        if re.search(r"Emitter|Remover|Conveyor|FactoryIO|Button|Light|Display|Selector", p.get("prefab") or ""):
            continue
        groups: dict = {}
        for t in p.get("tags") or []:
            if t.get("device") and t.get("table") in ("inputs", "outputs"):
                groups.setdefault(t.get("role") or "", {"inputs": [], "outputs": []})[t["table"]].append(t)
        for role, g in groups.items():
            if len(g["inputs"]) == 1 and len(g["outputs"]) == 1 and not re.search(r"grip|detect", role + g["inputs"][0]["name"], re.I):
                out.append({"part": i, "prefab": p["prefab"], "x": p["x"], "z": p["z"], "out": g["outputs"][0]["device"], "out_name": g["outputs"][0]["name"],
                            "in": g["inputs"][0]["device"], "in_name": g["inputs"][0]["name"]})
    return out


def move_part(path, key: str, x=None, z=None, forward=None, y=None, fine=None) -> dict:
    """장면 파일에서 Proxy Key가 key인 설비의 자리·높이·방향을 고친다(그 줄들만, 백업) → {backup, old, new}. 자리는 1/8 m 칸의 정수(소수면 Factory IO가 못 연다)."""
    import shutil
    p = Path(path)
    b = p.read_bytes()
    nb, r = _moved(b, key, x, z, forward, y, fine)
    if nb == b:
        return {"changed": False}
    from gxw_ladder import sceneguard
    sceneguard.check(p)
    bak = str(p) + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(p, bak)
    sceneguard.write_bytes(p, nb, "move_parts")              # 세션 백업 · 기록(sceneguard)
    return {"changed": True, "backup": bak, **r}


def move_parts(path, moves: list[dict], out=None) -> dict:
    """여러 설비를 한 번에 옮긴다(백업 하나) — moves[{key, x, z, y, forward}]. out을 주면 원본은 그대로 두고 그 파일에 쓴다 → {changed(개수), backup, path}"""
    import shutil
    p = Path(path)
    b = nb = p.read_bytes()
    n = 0
    for m in moves:
        nb2, _r = _moved(nb, m["key"], m.get("x"), m.get("z"), m.get("forward"), m.get("y"), m.get("fine"))
        n += nb2 != nb
        nb = nb2
    if nb == b:
        return {"changed": 0, "path": str(out or p)}
    from gxw_ladder import sceneguard
    if out:
        sceneguard.write_bytes(out, nb, "move_parts")
        return {"changed": n, "path": str(out), "backup": ""}
    sceneguard.check(p)
    bak = str(p) + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(p, bak)
    sceneguard.write_bytes(p, nb, "move_parts")              # 세션 백업 · 기록(sceneguard)
    return {"changed": n, "backup": bak, "path": str(p)}


def _moved(b: bytes, key: str, x=None, z=None, forward=None, y=None, fine=None):
    """장면 파일의 바이트에서 그 설비의 자리·방향 줄만 고친 새 바이트 → (바이트, {old, new})"""
    i = b.find(b'Key="' + key.encode() + b'"')
    if i < 0:
        raise ValueError("그 설비를 장면 파일에서 찾지 못했습니다")
    j = b.index(b"</Proxy>", i)
    seg = b[i:j]
    m = re.search(rb'<Position X="(-?\d+)" Y="(-?\d+)" Z="(-?\d+)" />', seg)
    if not m:
        raise ValueError("그 설비의 자리(Position)를 읽지 못했습니다")
    px, py, pz = (int(v) for v in m.groups())
    nx = round(float(x) * 8) if x is not None else px
    nz = round(float(z) * 8) if z is not None else pz
    ny = round(float(y) * 8) if y is not None else py
    seg = seg.replace(m.group(0), b'<Position X="%d" Y="%d" Z="%d" />' % (nx, ny, nz))
    if fine is not None:                         # 1/8 m 칸 사이 미세 위치(미터) — 기본 장면도 0.025·0.05·-0.0625를 쓴다
        seg = re.sub(rb"<FinePosition>[^<]*</FinePosition>", ("<FinePosition>%s</FinePosition>" % (("%.4f" % float(fine)).rstrip("0").rstrip(".") or "0")).encode(), seg, count=1)
    if forward:
        fx, fz = (int(round(float(v))) for v in forward)
        if (abs(fx), abs(fz)) not in ((1, 0), (0, 1)):
            raise ValueError("forward는 [1,0] · [-1,0] · [0,1] · [0,-1] 가운데 하나")
        th = math.atan2(fx, fz)
        g = lambda v: ("%.7f" % v).rstrip("0").rstrip(".") if abs(v) > 1e-9 else "0"      # noqa: E731
        seg = re.sub(rb'<Rotation [^/]*/>', ('<Rotation X="0" Y="%s" Z="0" W="%s" />' % (g(math.sin(th / 2)), g(math.cos(th / 2)))).encode(), seg, count=1)
        seg = re.sub(rb'<Forward [^/]*/>', b'<Forward X="%d" Y="0" Z="%d" />' % (fx, fz), seg, count=1)
        seg = re.sub(rb'<Right [^/]*/>', b'<Right X="%d" Y="0" Z="%d" />' % (fz, -fx), seg, count=1)
    return b[:i] + seg + b[j:], {"old": {"x": px / 8, "y": py / 8, "z": pz / 8}, "new": {"x": nx / 8, "y": ny / 8, "z": nz / 8}}


def remove_part(path, key: str, tagged: bool = False) -> dict:
    """장면 파일에서 Proxy Key가 key인 설비(<Object> 한 덩어리)를 뺀다(백업). 태그(드라이버에 이어진 입출력)가 있는 설비는 tagged=True일 때만 —
    그 태그가 이어진 Modbus 서버 칸(PointIOKey)을 빈 칸(0 GUID)으로 비운다 → {removed, backup, tag_keys}."""
    import shutil
    p = Path(path)
    raw = p.read_bytes()
    bom = raw[:3] == b"\xef\xbb\xbf"
    text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
    m = None
    for b in re.finditer(r"[ \t]*<Object\b[^>]*>.*?</Object>(\r?\n)?", text, flags=re.S):
        if f'Key="{key}"' in b.group(0).split("</Proxy>")[0]:
            m = b
            break
    if not m:
        raise ValueError("그 설비를 장면 파일에서 찾지 못했습니다")
    tag_keys = re.findall(r"<(?:Binary|Int|Float|Analogue)(?:Input|Output)\b[^>]*\bKey=\"([^\"]+)\"", m.group(0))
    rest = text[:m.start()] + text[m.end():]
    shared = [k for k in tag_keys if re.search(rf'<(?:Binary|Int|Float|Analogue)(?:Input|Output)\b[^>]*\bKey="{re.escape(k)}"', rest)]
    if shared:                                    # 다른 설비가 같은 태그 열쇠를 쓴다(잘못 복제된 것) → 그 칸은 그 설비 것이니 비우지 않고 이 덩어리만 뺀다
        tag_keys = [k for k in tag_keys if k not in shared]
        tagged = True
    if tag_keys and not tagged:
        raise ValueError("입출력 태그가 있는 설비는 tagged=true로만 뺀다(드라이버 칸도 비운다) — 아니면 자리를 옮길 것(gxw_scene_move)")
    from gxw_ladder import sceneguard
    sceneguard.check(p)
    bak = str(p) + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(p, bak)
    out = text[:m.start()] + text[m.end():]
    for k in tag_keys:                            # Modbus 서버 칸의 연결을 비운다(빈 칸 = 0 GUID)
        out = out.replace(f'PointIOKey="{k}"', 'PointIOKey="00000000-0000-0000-0000-000000000000"')
    sceneguard.write_bytes(p, (b"\xef\xbb\xbf" if bom else b"") + out.encode("utf-8"), "remove_part")
    return {"removed": True, "backup": bak, "tag_keys": tag_keys, "shared_keys": len(shared)}


def squash(changes: list[dict]) -> list[str]:
    """바뀐 순간 목록 → 글 줄. 워드(D…)가 잇달아 바뀐 것은 '처음→끝 (몇 초 동안)' 한 줄로(리프트 위치처럼 매 스캔 바뀌는 값)."""
    out, open_w = [], {}
    for c in changes:
        d = c["dev"]
        if d[:1] == "D":
            w = open_w.get(d)
            if w:
                w["b"], w["t1"] = c["b"], c["t"]
                continue
            w = open_w[d] = {"t0": c["t"], "t1": c["t"], "a": c["a"], "b": c["b"], "name": c["name"], "at": len(out)}
            out.append(None)
            continue
        out.append(f"{c['t']}s {d} {c['name']} {c['a']}→{c['b']}")
    for d, w in open_w.items():
        span = f" ({w['t0']}~{w['t1']}s)" if w["t1"] != w["t0"] else ""
        out[w["at"]] = f"{w['t0']}s {d} {w['name']} {w['a']}→{w['b']}{span}"
    return out


def stock_scenes() -> list[Path]:
    return sorted(f for d in STOCK_DIRS if d.is_dir() for f in d.glob("*.factoryio"))


class AgentTools:
    """api = app.Api (mcp_server.Control이 물려받는다)"""

    # ---- 안에서 쓰는 것
    def _scene(self):
        from mcp_server import ToolError
        rt = self.api._rt
        scene = (rt.mapping.get("scene") or "") if rt else ""
        if not scene or not Path(scene).is_file():
            raise ToolError("이 프로젝트에 이어진 Factory IO 장면이 없습니다")
        return scene

    def _lay(self):
        import tutor
        lay = tutor.project_layout(self.api, self._scene())
        if not lay:
            from mcp_server import ToolError
            raise ToolError("설비 배치를 읽지 못했습니다")
        return lay

    def _near(self, lay, dev, radius):
        if not dev:
            return list(range(len(lay["parts"])))
        d = str(dev).upper()
        me = next((p for p in lay["parts"] if any(t.get("device") == d for t in p["tags"])), None)
        if not me:
            from mcp_server import ToolError
            raise ToolError(f"장치 {d}가 달린 설비를 찾지 못했습니다")
        return [i for i, p in enumerate(lay["parts"]) if math.hypot(p["x"] - me["x"], p["z"] - me["z"]) <= float(radius or 3)]

    def _inputs(self):
        m = self.api._rt.mapping
        return [d for t in ("inputs", "input_registers") for d in (m.get(t) or {})]

    def _read(self, devs):
        plc, out = self.api._rt.plc, {}
        for d in devs:
            try:
                v = plc.read(d)
                out[d] = int(v)
            except Exception:  # noqa: BLE001
                pass
        return out

    def _changes(self, sec, last, names, t0, until=None, exact=()):
        """sec 동안 last(장치 → 값)의 변화를 적는다 → [{t, dev, name, a, b}]. until(dev, value)이 되면 바로 끝."""
        out, end = [], time.time() + sec
        while time.time() < end:
            cur = self._read(last)
            for d, v in cur.items():
                a = last[d]
                if v != a and (d[0] != "D" or d in exact or abs(v - a) >= max(2, abs(a) * 0.02)):
                    out.append({"t": round(time.time() - t0, 2), "dev": d, "name": names.get(d, ""), "a": a, "b": v})
                    last[d] = v
            if until and cur.get(until[0], self._read([until[0]]).get(until[0])) == until[1]:
                break
            time.sleep(0.03)
        return out

    def _names(self, lay):
        return {t["device"]: t["name"] for p in lay["parts"] for t in p["tags"] if t.get("device")}

    # ---- 보기
    def gxw_flow_state(self, a):
        self._need_project()
        st = self.api.qa_state()
        if not st.get("ok"):
            from mcp_server import ToolError
            raise ToolError(st.get("error") or "상태를 읽지 못했습니다")
        keep = ("name", "k", "n", "step", "wait", "secs", "done")
        return {"plc_run": st.get("run"), "running_m0": st.get("m0"), "connected": st.get("linked"), "has_design": st.get("design"),
                "lines": [{k: l.get(k) for k in keep} for l in st.get("lines") or []], "timing": st.get("timing"), "why": st.get("why")}

    def gxw_design_get(self, a):
        import flowgen
        from gxw_ladder import factoryio
        from mcp_server import ToolError
        self._need_project()
        scene, spec = self.api._design()
        if not scene:
            raise ToolError(spec)
        sc = factoryio.read_scene(scene)
        norm = flowgen.normalize(spec, sc)
        names = {t["device"]: t["name"] for g in sc["tags"].values() for t in g if t.get("device")}
        # 설계에 있는 것은 다 보여 준다 — 예전엔 줄의 start_when·idle_outs · 단계의 limit · stackers·sorts·cont_outs·hold_sets가 빠져 AI가 공유 가드·창고 칸 설정을 못 보고 고쳤다
        row = lambda path, s: {"path": path, "name": s["name"], "outs": [f"{d} {names.get(d, '')}" for d in s["outs"]], "sets": s.get("sets") or [], "until": s["until"],      # noqa: E731
                               **({"limit": s["limit"]} if s.get("limit") else {}), **({"sort": s["sort"]} if s.get("sort") else {})}
        out = {"scene": scene, "text": flowgen.spec_text(norm, sc)[:6000],
               "top": {k: norm.get(k) for k in ("start_btn", "stop_btn", "auto_start", "start", "end", "repeat", "always_on", "start_outs", "idle_outs", "cont_outs",
                                                "hold_sets", "feed_cont", "rules", "sorts")}
               | {"step_only": (spec.get("ui") or {}).get("step_only") or [], "lines_max": flowgen.LINE_MAX,
                  # path "time_factor" — 모든 시간(N초 단계 · 시간 한도)에 곱하는 배수. 시간을 맞춘 때의 실제 배속(ui.tuned_scale) ÷ 지금 실제 배속(gxw_fio_speed의 time_scale_avg)
                  "time_factor": float(spec.get("time_factor") or 1.0), "tuned_scale": (spec.get("ui") or {}).get("tuned_scale")},     # path "ui.step_only" — 앱이 늘 켬·벨트 규칙에 더하지 않는 출력
               "steps": [row(f"steps.{i}", s) for i, s in enumerate(norm["steps"])],
               "lines": [{"path": f"lines.{q}", "line": q + 1, "step_reg": flowgen.seq_devs(q + 1)["step"], "done_reg": flowgen.seq_devs(q + 1)["done"], "name": l["name"], "start": l.get("start"), "start_when": l.get("start_when"),
                          "end": l.get("end"), "repeat": l.get("repeat"), "start_outs": l.get("start_outs"), "idle_outs": l.get("idle_outs"),
                          "steps": [row(f"lines.{q}.steps.{i}", s) for i, s in enumerate(l["steps"])]} for q, l in enumerate(norm.get("lines") or [])],
               "stackers": [{"path": f"stackers.{s}", "name": st["name"], "target": st["target"], "cells": st["cells"], "cols": st["cols"], "rows": st["rows"], "order": st["order"],
                             "zones": [{"name": z["name"], "slots": __import__("stacker").slots_text(z["slots"]), "when": z.get("when")} for z in st["zones"]],
                             "store": st.get("store"), "retrieve": st.get("retrieve")} for s, st in enumerate(norm.get("stackers") or [])]}
        try:                                         # 끊김 점검(flowrules — 공정·병목 말고 이유 없이 서는 곳) — PLAYBOOK의 기본 원칙
            import flowrules
            c = flowrules.check(spec, self._lay())
            if a.get("roles"):                       # 1만 2천 자까지 — 물을 때만(토큰 줄이기)
                out["unit_roles"] = flowrules.roles_text(self._lay())[:12000]          # 설비의 목적·표준 순서(이 장면의 장치 이름으로)
            out["continuity"] = {"issues": [i["text"] for i in c["issues"]], "stops": c["stops"],
                                 "fix": "AI 없이 고칠 것: feed_cont true + stops를 cont_outs에(gxw_design_apply) · 긴 줄은 gxw_split_line"} if c["issues"] else {"issues": []}
        except Exception:  # noqa: BLE001
            pass
        if not a.get("text") and getattr(self.api, "_mcp", None) is not None and self.api._mcp.lean():
            out.pop("text", None)                    # 단계 목록과 같은 내용 — 물을 때만
        want = str(a.get("path") or "").strip().strip(".")
        if want:                                     # 그 자리만(큰 설계를 통째로 받지 않게)
            keep = {"scene": out["scene"], "path": want}
            for k in ("continuity", "unit_roles", "text"):
                if k in out:
                    keep[k] = out[k]
            if want == "top":
                keep["top"] = out["top"]
            else:
                head = want.split(".")[0]
                rows = out.get(head)
                if isinstance(rows, list):
                    keep[head] = [r for r in rows if (rp := str(r.get("path", ""))) == want or rp.startswith(want + ".") or want.startswith(rp + ".")]
                else:
                    raise ToolError(f"path는 'top' · 'steps' · 'lines.N' · 'stackers.N' 가운데 하나로 시작한다: {want}")
            return keep
        return out

    def gxw_ref(self, a):
        """링크 대상 찾기 — 화면(web/reflink.js)이 푸는 대상과 같은 모양: 장치 번호(쉼표) · '스텝 N' · '코드 스텝 N' · 태그 이름."""
        from gxw_ladder.ladder import step_numbers
        self._need_project()
        lay = self._lay()
        L = self.api._loaded
        ins = L.instructions
        steps = step_numbers(ins, L.cpu)
        notes = [(steps[n], i.operands[0].text.strip('"') if i.operands else "") for n, i in enumerate(ins) if i.op == "NOTE"]
        dev_re = re.compile(r"^(SM|SD|X|Y|M|L|B|F|D|W|R|T|C|ZR)[0-9A-F]+$", re.I)
        out = []
        for q in (a.get("queries") or [])[:20]:
            q = str(q).strip()
            if not q:
                continue
            ql = q.lower()
            if dev_re.match(q):
                d = q.upper()
                parts = [i for i, p in enumerate(lay["parts"]) if any((t.get("device") or "").upper() == d for t in p["tags"])]
                uses = [steps[n] for n, i in enumerate(ins) if any(o.text.upper() == d for o in i.operands)]
                rungs = [{"step": s, "note": next((t for st, t in reversed(notes) if st <= s), "")} for s in uses[:4]]
            else:
                words = [w for w in re.split(r"[\s·,/]+", ql) if len(w) >= 2]
                def score(names):
                    names = " ".join(n.lower() for n in names if n)
                    return (ql in names) * 10 + sum(w in names for w in words)
                cand = []
                for i, p in enumerate(lay["parts"]):
                    s = score([p.get("group"), p.get("prefab"), *[t["name"] for t in p["tags"]]])
                    if s and p["tags"]:
                        cand.append((s, i))
                cand.sort(key=lambda x: -x[0])
                top = cand[0][0] if cand else 0
                parts = [i for s, i in cand if s >= max(1, top - 1)][:8]
                ns = sorted(((score([t]), st, t) for st, t in notes), key=lambda x: (-x[0], x[1]))
                rungs = [{"step": st, "note": t} for s, st, t in ns if s and s >= (ns[0][0] if ns else 0)][:5]
            rows = [{"part": i, "prefab": lay["parts"][i]["prefab"], "x": lay["parts"][i]["x"], "z": lay["parts"][i]["z"],
                     "tags": [f"{t.get('device') or '-'} {t['name']}" for t in lay["parts"][i]["tags"]][:6]} for i in parts]
            devs = []
            for i in parts:                                    # 설비마다 대표 장치 하나(센서면 그 센서, 아니면 첫 출력)
                tg = [t for t in lay["parts"][i]["tags"] if t.get("device")]
                if tg:
                    devs.append(tg[0]["device"])
            link = f"[[{q}|{','.join(dict.fromkeys(devs))}]]" if devs else (f"[[{q}|스텝 {rungs[0]['step']}]]" if rungs else "")
            out.append({"query": q, "parts": rows, "rungs": rungs, "link": link or None,
                        "ladder_link": f"[[{q}|스텝 {rungs[0]['step']}]]" if rungs else None})
        return {"refs": out, "how": "보고에서 [[보이는 이름|대상]]으로 쓴다. 대상 = 장치 번호(여럿이면 쉼표) · '스텝 N'(래더) · '코드 스텝 N'(pymodbus 코드). "
                "설비가 여럿 나오면 말하려는 것만 골라 대상에 넣을 것."}

    def gxw_layout(self, a):
        self._need_project()
        lay = self._lay()
        at = a.get("at")
        if at:
            ax, az, r = float(at[0]), float(at[1]), float(a.get("radius") or 3)
            idx = [i for i, p in enumerate(lay["parts"]) if math.hypot(p["x"] - ax, p["z"] - az) <= r]
        else:
            idx = self._near(lay, a.get("near"), a.get("radius"))
        rows = []
        for i in idx:
            p = lay["parts"][i]
            if not (a.get("near") or at) and not p["tags"] and p.get("kind") == "scenery":
                continue
            rows.append({"part": i, "prefab": p["prefab"], "x": p["x"], "z": p["z"], "y": p.get("y"), "forward": [p.get("fx"), p.get("fz")], "len": p.get("len") or None,
                         "mode": p.get("mode") or None, "tags": [{"dev": t.get("device"), "name": t["name"], "role": t.get("role") or None, "io": t["table"]} for t in p["tags"]]})
        return {"unit": "미터 (장면 파일의 Position은 1/8 m)", "parts": rows[:120]}

    def gxw_cameras(self, a):
        self._need_project()
        lay = self._lay()
        cams = [{"camera": i, "name": c["name"], "x": c.get("x"), "z": c.get("z")} for i, c in enumerate(lay.get("cameras") or [])]
        at = a.get("at")
        if a.get("near") and not at:
            me = lay["parts"][self._near(lay, a["near"], 0.01)[0]]
            at = [me["x"], me["z"]]
        if at:
            ax, az = float(at[0]), float(at[1])
            cams = [dict(c, dist=round(math.hypot(c["x"] - ax, c["z"] - az), 2)) for c in cams if c.get("x") is not None]
            cams.sort(key=lambda c: c["dist"])
            cams = cams[:max(1, min(60, int(a.get("limit") or 12)))]
        return {"cameras": cams}

    def gxw_screenshot(self, a):
        import io
        from PIL import Image
        from gxw_ladder import fioview
        from mcp_server import ToolError
        self._need_project()
        cam, note = self._cam_for(a), ""
        if cam is not None:
            r = self.api.scene_camera(int(cam), self._scene())
            note = f"카메라 {cam}" + ("" if r.get("ok") else f" (전환 실패: {r.get('error')})")
            time.sleep(1.0)
        crop = a.get("crop")
        try:
            g = fioview.grab(1920 if crop else max(480, min(1920, int(a.get("width") or 1024))), self.api._fio_pid(), quality=85 if crop else 80)
        except Exception as e:  # noqa: BLE001
            raise ToolError(f"화면을 찍지 못했습니다: {e}") from None
        data, mime, w, h = g["data"], g["mime"], g["w"], g["h"]
        if crop:
            c = [max(0.0, min(1.0, float(v))) for v in crop]
            if c[2] <= c[0] or c[3] <= c[1]:
                raise ToolError("crop은 [x0, y0, x1, y1] (x0 < x1, y0 < y1, 0~1)")
            im = Image.open(io.BytesIO(data)).convert("RGB")
            W, H = im.size
            im = im.crop((int(W * c[0]), int(H * c[1]), int(W * c[2]), int(H * c[3])))
            s = min(3.0, 1400 / max(1, im.size[0]))
            im = im.resize((max(1, int(im.size[0] * s)), max(1, int(im.size[1] * s))))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=88)
            data, mime, (w, h) = buf.getvalue(), "image/jpeg", im.size
            note += f" · 부분 {c}"
        return {"_image": (data, mime), "text": f"Factory IO 화면 {w}×{h} {note} — 사용자가 Factory IO에서 카메라를 움직이면 다른 곳이 찍힐 수 있다."}

    def _cam_for(self, a):
        """camera 번호, 아니면 near 장치에 가장 가까운 위 카메라 → 번호(없으면 None)"""
        cam = a.get("camera")
        if cam is None and a.get("near"):
            lay = self._lay()
            me = lay["parts"][self._near(lay, a["near"], 0.01)[0]]
            tops = [(i, c) for i, c in enumerate(lay.get("cameras") or []) if c["name"].startswith("TOP ")] or list(enumerate(lay.get("cameras") or []))
            if tops:
                cam = min(tops, key=lambda ic: math.hypot(ic[1]["x"] - me["x"], ic[1]["z"] - me["z"]))[0]
        return cam

    def gxw_burst(self, a):
        import base64
        import io
        from PIL import Image, ImageDraw
        from gxw_ladder import fioview
        from mcp_server import ToolError
        self._need_project()
        api, scene = self.api, self._scene()
        cam = self._cam_for(a)
        n = max(2, min(12, int(a.get("frames") or 9)))
        every = max(0.0, min(5.0, float(a.get("every") if a.get("every") is not None else 0.5)))
        crop = [max(0.0, min(1.0, float(v))) for v in (a.get("crop") or [0, 0, 1, 1])]
        if crop[2] <= crop[0] or crop[3] <= crop[1]:
            raise ToolError("crop은 [x0, y0, x1, y1] (x0 < x1, y0 < y1, 0~1)")
        if cam is not None:
            api.scene_camera(int(cam), scene)
            time.sleep(0.8)
        waited = None
        if isinstance(a.get("until"), dict) and a["until"].get("device"):
            dev, val = str(a["until"]["device"]).upper(), int(a["until"].get("value", 1))
            t0, end = time.time(), time.time() + max(1.0, min(180.0, float(a.get("wait") or 60)))
            while time.time() < end and self._read([dev]).get(dev) != val:
                time.sleep(0.03)
            waited = {"device": dev, "value": val, "reached": self._read([dev]).get(dev) == val, "after": round(time.time() - t0, 1)}
        shots, t0 = [], time.time()
        for k in range(n):
            if cam is not None and k and k % 3 == 0:
                api.scene_camera(int(cam), scene)                # 앱의 따라가기 등이 바꿔 놓았을 수 있다
            try:
                g = fioview.grab(1280, api._fio_pid(), quality=85)
            except Exception as e:  # noqa: BLE001
                raise ToolError(f"화면을 찍지 못했습니다: {e}") from None
            raw = g["data"] if isinstance(g["data"], (bytes, bytearray)) else base64.b64decode(g["data"])
            im = Image.open(io.BytesIO(raw)).convert("RGB")
            W, H = im.size
            shots.append((time.time() - t0, im.crop((int(W * crop[0]), int(H * crop[1]), int(W * crop[2]), int(H * crop[3])))))
            time.sleep(every)
        cw, ch = shots[0][1].size
        cols = 3 if n > 4 else 2
        s = min(1.0, 1800 / (cw * cols))
        tw, th = max(1, int(cw * s)), max(1, int(ch * s))
        sheet = Image.new("RGB", (tw * cols, th * ((n + cols - 1) // cols)), "white")
        for k, (t, im) in enumerate(shots):
            im = im.resize((tw, th))
            d = ImageDraw.Draw(im)
            d.rectangle((0, 0, 92, 18), fill=(0, 0, 0))
            d.text((4, 3), f"{k}  +{t:.1f}s", fill=(255, 255, 0))
            sheet.paste(im, ((k % cols) * tw, (k // cols) * th))
        buf = io.BytesIO()
        sheet.save(buf, "JPEG", quality=82)
        return {"_image": (buf.getvalue(), "image/jpeg"),
                "text": f"{n}장 연속 (카메라 {cam if cam is not None else '지금 화면'}) · 찍은 때 {[round(t, 1) for t, _ in shots]}초" + (f" · 기다림 {waited}" if waited else "")}

    def gxw_align_entry(self, a):
        from mcp_server import ToolError
        self._need_project()
        scene, lay = self._scene(), self._lay()
        parts = lay["parts"]
        sen = parts[self._near(lay, a["entry"], 0.01)[0]]
        mirrors = [p for p in parts if p["prefab"] == "RetroreflectiveMirror"]
        if not mirrors:
            raise ToolError("반사판을 찾지 못했습니다")
        mir = min(mirrors, key=lambda p: math.hypot(p["x"] - sen["x"], p["z"] - sen["z"]))
        gs = [parts[int(i)] for i in a["guides"]]
        # 컨베이어가 흐르는 축: 센서와 반사판을 잇는 방향의 수직 — 센서·반사판이 z로 떨어져 있으면 흐름은 x, 옆 방향은 z
        lateral = "z" if abs(mir["z"] - sen["z"]) >= abs(mir["x"] - sen["x"]) else "x"
        center = (sen[lateral] + mir[lateral]) / 2
        # 기본 0.44 + inset 0.03 → 입구 줄 ±0.25 m: 사용자가 Factory IO에서 직접 맞춰 저장한 Aligner3 자리(Twin-Cell 두 Lid 셀 — 가공기가 4번 중 4번 받음)
        half = float(a.get("width") or 0.44) / 2 + float(a.get("inset") if a.get("inset") is not None else 0.03)
        gs.sort(key=lambda p: p[lateral])
        targets = [center - half, center + half]
        out = []
        for g, tgt in zip(gs, targets):
            grid = round(tgt * 8) / 8
            rest = round(tgt - grid, 4)               # ±0.0625 안 — 미세 위치로
            # 미세 위치의 방향: Twin-Cell에서 잼 — 컨베이어 +z 쪽 레일(Forward -x)은 +값이 -z로, -z 쪽 레일(Forward +x)은 +값이 +z로 → 둘 다 '안쪽'이 +
            inward = 1 if g[lateral] > center else -1   # 이 가이드에서 안쪽이 lateral의 +인지 -인지(위쪽 가이드는 -)
            fine = round(-rest * inward, 4) if inward == 1 else round(rest, 4)
            kw = {lateral: grid}
            r = move_part(scene, g["key"], kw.get("x"), kw.get("z"), None, None, fine)
            out.append({"part": g["i"] if "i" in g else None, "prefab": g["prefab"], "target": round(tgt, 3), "grid": grid, "fine": fine, "changed": r.get("changed")})
        self.api._part_cache = self.api._qa_cache = None
        return {"entry_center": round(center, 3), "axis": lateral, "width": a.get("width") or 0.5, "guides": out,
                "next": "gxw_fio_refresh 뒤 위 카메라로 통로 가운데·폭을 확인(미세 위치의 방향은 한 장면에서만 잰 것)"}

    def gxw_views(self, a):
        import io
        from PIL import Image, ImageDraw
        from gxw_ladder import fioview
        from mcp_server import ToolError
        self._need_project()
        api, scene, lay = self.api, self._scene(), self._lay()
        at = a.get("at")
        if not at:
            if not a.get("near"):
                raise ToolError("near(장치) 또는 at([x, z])를 줄 것")
            me = lay["parts"][self._near(lay, a["near"], 0.01)[0]]
            at = [me["x"], me["z"]]
        ax, az = float(at[0]), float(at[1])
        cams = [(math.hypot(c["x"] - ax, c["z"] - az), i, c["name"]) for i, c in enumerate(lay.get("cameras") or []) if c.get("x") is not None]
        cams.sort()
        n = max(1, min(6, int(a.get("n") or 4)))
        # 같은 자리를 보는 방향 카메라(GXW NN, NNb, NNc, NNd)를 먼저 — 위 카메라(TOP·…t)는 하나만
        pick, tops = [], 0
        for d, i, name in cams:
            top = name.startswith("TOP") or re.search(r"\d+t\b", name)
            if top and tops >= 1:
                continue
            pick.append((i, name))
            tops += 1 if top else 0
            if len(pick) >= n:
                break
        crop = [max(0.0, min(1.0, float(v))) for v in (a.get("crop") or [0, 0, 1, 1])]
        tiles = []
        for i, name in pick:
            api.scene_camera(int(i), scene)
            time.sleep(1.0)
            try:
                g = fioview.grab(1280, api._fio_pid(), quality=85)
            except Exception as e:  # noqa: BLE001
                raise ToolError(f"화면을 찍지 못했습니다: {e}") from None
            im = Image.open(io.BytesIO(g["data"])).convert("RGB")
            W, H = im.size
            im = im.crop((int(W * crop[0]), int(H * crop[1]), int(W * crop[2]), int(H * crop[3])))
            tiles.append((name, im))
        cols = 2 if len(tiles) > 1 else 1
        tw = 800
        th = int(tiles[0][1].size[1] * tw / tiles[0][1].size[0])
        sheet = Image.new("RGB", (tw * cols, th * ((len(tiles) + cols - 1) // cols)), "white")
        for k, (name, im) in enumerate(tiles):
            im = im.resize((tw, th))
            d = ImageDraw.Draw(im)
            d.rectangle((0, 0, 8 + 7 * len(name), 18), fill=(0, 0, 0))
            d.text((4, 3), name, fill=(255, 255, 0))
            sheet.paste(im, ((k % cols) * tw, (k // cols) * th))
        buf = io.BytesIO()
        sheet.save(buf, "JPEG", quality=85)
        return {"_image": (buf.getvalue(), "image/jpeg"), "text": "여러 각도: " + " · ".join(f"{i} {nm}" for i, nm in pick)}

    def gxw_app_view(self, a):
        import os
        from gxw_ladder import fioview
        from mcp_server import ToolError
        api = self.api
        if api._window is None:
            raise ToolError("앱 창이 없습니다(창 없이 도는 앱)")
        api._agent_hold = time.time() + 600                      # QA를 켜도 투입 방식·자동 고치기를 건드리지 않게
        js = {"qa": "if (!QA.on) qaStart(); 'ok'",
              "wh_sort": "sortOpen(); 'ok'",
              "close": "document.querySelectorAll('dialog[open]').forEach(d => d.close()); 'ok'",
              "fio": "fvToggle(true); 'ok'",
              "flow": "fvToggle(true); fvMapToggle(true); if (!MV.flow) document.querySelector('[data-mapflow]').click(); 'ok'",       # 배치도에 공정 흐름 선
              "move": "fvToggle(true); fvMapToggle(true); if (!MV.on) mvMode(true); 'ok'",                                              # 배치도의 설비 옮기기 모드
              "dock": "fvToggle(true); if (typeof qaDock === 'function') qaDock(true); 'ok'",      # QA 화면에서 공장 화면을 래더 자리에                 # Factory IO 화면 창 열기(진짜 창 붙이기 확인용)
              "shot": "shotFromFio(); 'ok'",          # [이 화면을 AI에게] — 지금 Factory IO 화면을 채팅 입력칸에 붙인다
              "embed_on": "if (!EMB.on) embToggle(); 'ok'", "embed_off": "if (EMB.on) embToggle(); 'ok'",
              "hmi": "show('hmi'); 'ok'",              # HMI · SCADA 화면 탭
              "io": "show('io'); 'ok'",                # 연결 대상 · I/O 탭
              "ladder": "if (typeof qaEnd === 'function' && QA.on) qaEnd(false); show('ladder'); 'ok'",
              "reload": "Promise.all([...document.querySelectorAll('script[src],link[rel=stylesheet]')].map((x) => fetch(x.src || x.href, {cache: 'reload'}).catch(() => 0))).then(() => location.reload()); 'ok'",   # 고친 화면 파일을 캐시 말고 새로
              "fb_toggle": "(() => { const h = document.querySelector('#ladder .fb-head'); if (h) fbToggle(h.dataset.fb); setTimeout(() => document.querySelector('#ladder .fb-rect')?.scrollIntoView({block: 'start'}), 300); return 'ok'; })()",
              "ladder_fb":"if (typeof qaEnd === 'function' && QA.on) qaEnd(false); show('ladder'); setTimeout(() => document.querySelector('#ladder .fb-rect')?.scrollIntoView({block: 'center'}), 400); 'ok'",   # 래더의 첫 FB 상자로
              # 화면 안의 상태(진짜 화면 붙이기 · 지금 화면 · HMI 자리) — 답의 text에 붙는다
              "state": "JSON.stringify({view: document.body.dataset.view, emb: (typeof EMB !== 'undefined') ? {on: EMB.on, shown: EMB.shown, where: EMB.where, why: EMB.why, err: EMB.err, last: EMB.last} : null,"
                       " fv: (() => { const f = document.querySelector('#fioView'); return f ? {hidden: f.hidden, novid: f.classList.contains('novid'), rects: f.getClientRects().length} : null; })(),"
                       " docHidden: document.hidden, menus: document.querySelectorAll('.ctx-menu, .hd-pop').length, mb: (typeof MB !== 'undefined' && MB.el) ? 1 : 0,"
                       " dialogs: [...document.querySelectorAll('dialog[open]')].map((d) => d.id || d.className), target: (typeof embTarget === 'function') ? JSON.stringify(embTarget() && embTarget().where) : null,"
                       " hmiMap: (typeof HMIMAP !== 'undefined') ? HMIMAP.on : null, info: (document.querySelector('#fvInfo') || {}).textContent || ''})"}.get(a.get("open") or "")
        if a.get("open") == "equip":                             # 설비 설정 창의 탭(sort·multi·scene·align) — part를 주면 그 설비의 [자세히 설정]도 편다
            tab = a.get("tab") if a.get("tab") in ("trig", "vals", "wh", "sort", "multi", "scene", "align") else "sort"
            js = f"eqOpen('{tab}')"
            if a.get("part") is not None:
                js += f".then(() => {{ const c = document.querySelector('#sortDlg [data-sopart=\"{int(a['part'])}\"]'); if (EQ.ladder) trgPick({int(a['part'])}, true); else if (c) eqRtToggle(c).then(() => c.scrollIntoView()); }})"
            js += "; 'ok'"
        if a.get("open") == "learn":                             # 래더 우클릭 메뉴(web/learn.js)를 실제 창에서 확인할 때
            js = ("(() => { if (QA.on) qaEnd(false); show('ladder'); const i = tutorIndex().byDev.get(devKey(" + json.dumps(str(a.get("tab") or "X0")[:12]) + "))?.[0]; if (i == null) return 'none';"
                  " tutorGoInstr(i); setTimeout(() => { const r = document.querySelector('#ladder .cursor').getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2;"
                  " (document.querySelector(`#ladder .el[data-i=\"${i}\"]`) || document.querySelector('#ladder .cursor')).dispatchEvent(new MouseEvent('contextmenu', {bubbles: true, cancelable: true, button: 2, clientX: x, clientY: y})); }, 700); return 'ok'; })()")
        if a.get("open") == "learn_pick":
            js = "(() => { const b = [...document.querySelectorAll('.ctx-menu button')].find((x) => x.textContent.includes(" + json.dumps(str(a.get("tab") or "")[:60]) + ")); if (b) b.click(); return b ? 'ok' : 'none'; })()"
        if a.get("open") in ("flow_sel", "flow_edit"):           # 배치도의 흐름 띠: 한 줄 고르기(line) · 그 줄 고치기
            n = int(a.get("line") or 0)
            js = (f"fvToggle(true); fvMapToggle(true); if (!MV.flow) document.querySelector('[data-mapflow]').click(); "
                  f"setTimeout(() => {{ MV.sel = {n}; " + ("const l = (MV.lines || []).find(x => x.line === MV.sel); if (l) MV.edit = { line: l.line, parts: [...l.parts], at: 1, add: true }; " if a["open"] == "flow_edit" else "MV.edit = null; ")
                  + "mvFlowDraw(); }, 1500); 'ok'")
        if a.get("click"):                                       # 보이는 단추 가운데 글자에 click이 든 첫 단추를 누른다(화면의 단추 흐름을 밖에서 확인할 때 — 예: HMI의 '공장 가동')
            # 지금 보이는 화면(view) 안의 단추를 먼저, 글자가 똑같은 것을 먼저(예: SCADA 페이지 '명령'이 문서 탭 '명령 목록'보다)
            js = ("(() => { const want = " + json.dumps(str(a["click"])[:80]) + "; const txt = (x) => (x.textContent || '').replace(/\\s+/g, ' ').trim();"
                  " const view = document.querySelector('#view-' + (document.body.dataset.view || '')); const vis = (x) => x.offsetParent;"
                  " const pools = [view ? [...view.querySelectorAll('button')] : [], [...document.querySelectorAll('button')]];"
                  " for (const pool of pools) { const p = pool.filter(vis); const b = p.find((x) => txt(x) === want) || p.find((x) => txt(x).includes(want)); if (b) { b.scrollIntoView({block: 'center'}); b.click(); return 'clicked'; } }"
                  " return 'none'; })()")
        if a.get("say"):                                         # QA 칸에 글을 넣고 [AI에게 시키기]를 누른 것처럼(화면의 요청 흐름을 밖에서 확인할 때)
            js = "document.querySelector('#tutorInput').value = " + json.dumps(str(a["say"])[:2000]) + "; qaSend(); 'ok'"
        got = None
        if js:
            try:
                got = api._window.evaluate_js(js)
            except Exception as e:  # noqa: BLE001
                raise ToolError(f"화면을 열지 못했습니다: {e}") from None
        time.sleep(max(0.5, min(15.0, float(a.get("wait") or 3))))
        win = fioview.find_window(os.getpid())
        if not win:
            raise ToolError("앱 창을 찾지 못했습니다")
        if win["min"]:
            win = fioview.unminimize(win, os.getpid())
        bgra, w, h = fioview._grab_bgra(win["hwnd"], int(a.get("width") or 1400))
        data, mime = fioview.encode(bgra, w, h, 85)
        return {"_image": (data, mime), "text": f"앱 창 {w}×{h} · {win['title']}" + (f"\n{got}" if isinstance(got, str) and got not in ("ok", "clicked") else "")}

    def gxw_lost(self, a):
        import statistics
        import flowgen
        import itemtrack
        from gxw_ladder import factoryio
        from mcp_server import ToolError
        self._need_project()
        api, lay = self.api, self._lay()
        scene, spec = api._design()
        if not scene:
            raise ToolError(spec)
        norm = flowgen.normalize(spec, factoryio.read_scene(scene))
        cps = itemtrack.checkpoints(norm)
        where, prefab = {}, {}
        for p in lay["parts"]:
            for t in p.get("tags") or []:
                if t.get("device"):
                    where.setdefault(t["device"], (p["x"], p["z"]))
                    prefab.setdefault(t["device"], p.get("prefab") or "")
        sees = lambda d: bool(itemtrack.PRESENCE.search(prefab.get(d, "")))      # noqa: E731 — 부품을 직접 보는 센서
        names = dict(api._rt.mapping.get("names") or {})
        stall = max(5.0, float(a.get("stall") or 20))
        sec = max(0.0, min(120.0, float(a.get("seconds") or 0)))

        # ---- 지켜보기: 단계마다 걸린 시간, 내내 켜져 있던 부품 센서
        dur, slow, on_all = {}, [], None
        pres = sorted({c["dev"] for line in cps for c in line if sees(c["dev"])})
        st = api.qa_state()
        if not st.get("ok"):
            raise ToolError(st.get("error") or "상태를 읽지 못했습니다")
        if sec:
            t0, prev, on_all = time.time(), {}, set(pres)
            while time.time() - t0 < sec:
                st = api.qa_state()
                now = time.time()
                for q, l in enumerate(st.get("lines") or []):
                    k = l.get("k")
                    if q in prev and prev[q][0] != k and prev[q][0]:
                        pk, since = prev[q]
                        dur.setdefault((q, pk), []).append(now - since)
                    if q not in prev or prev[q][0] != k:
                        prev[q] = (k, now)
                v = self._read(pres)
                on_all = {d for d in on_all if v.get(d)}
                time.sleep(0.4)
            for (q, k), xs in dur.items():
                if len(xs) >= 2:
                    med = statistics.median(xs)
                    worst = max(xs)
                    if worst > max(4.0, 3 * med):
                        l = (st.get("lines") or [{}])[q] if q < len(st.get("lines") or []) else {}
                        slow.append({"line": l.get("name"), "k": k, "median_s": round(med, 1), "worst_s": round(worst, 1), "times": len(xs)})

        # ---- 지금 서 있는 줄: 부품 센서를 기다리며 stall초 넘게
        sus = []
        for q, l in enumerate(st.get("lines") or []):
            w, k = l.get("wait") or {}, l.get("k") or 0
            dev = w.get("dev")
            if not k or w.get("type") not in ("on", "off") or not dev or not sees(dev) or (l.get("secs") or 0) < stall:
                continue
            line = cps[q] if q < len(cps) else []
            back = [c["dev"] for c in line if c["k"] < k and sees(c["dev"]) and c["dev"] != dev]
            frm = back[-1] if back else None
            seq = norm if q == 0 else (norm.get("lines") or [])[q - 1]
            step = (seq.get("steps") or [])[k - 1] if k - 1 < len(seq.get("steps") or []) else {}
            outs = step.get("outs") or []
            vals = self._read(outs + [dev] + ([frm] if frm else []))
            pts = [where[d] for d in (frm, dev) if d and d in where]
            mid = [round(sum(p[0] for p in pts) / len(pts), 3), round(sum(p[1] for p in pts) / len(pts), 3)] if pts else None
            sus.append({"line": l.get("name"), "reg": flowgen.seq_devs(q)["step"], "k": k, "step": l.get("step"), "secs": l.get("secs"),
                        "from": f"{frm} {names.get(frm, '')}" if frm else None, "from_now": vals.get(frm) if frm else None,
                        "waiting": f"{dev} {names.get(dev, '')}", "waiting_edge": w.get("type"), "waiting_now": vals.get(dev),
                        "outs": [f"{d} {names.get(d, '')} = {vals.get(d)}" for d in outs], "at": mid,
                        "guess": ("앞 센서에는 아직 부품이 있다 — 앞에서 걸림(비뚤어짐·턱·끼임)" if frm and vals.get(frm) else
                                  "앞 센서를 떠났는데 기다리는 센서에 안 왔다 — 사이에서 쓰러졌거나 바닥에 떨어졌을 수 있음") if w.get("type") == "on" else
                                 "부품이 기다리는 센서를 떠나지 않는다 — 걸렸거나 설비가 안 밀어 줌"})
        sus.sort(key=lambda s: -(s["secs"] or 0))
        out = {"stalled": sus, "slow_steps": slow,
               "stuck_on": {"note": "지켜보는 내내 켜져 있던 부품 센서 — 비뚤게 걸려 센서를 가린 것일 수도, 원래 늘 켜진 센서(가공기 Stock present 등)일 수도 있다: 사진으로 볼 것",
                            "devices": [f"{d} {names.get(d, '')}" for d in sorted(on_all or [])]} if sec >= 10 else None,
               "next": ("사진에서 쓰러짐·떨어짐·비뚤게 걸림을 확인하고 원인을 고친 뒤(gxw_burst로 그 구간을 지나는 순간을 찍으면 어디서 넘어지는지 보인다), "
                        "그 줄의 reg를 gxw_write_device로 0 → 다음 부품을 받는다") if sus else "부품 센서를 기다리며 서 있는 줄 없음"}
        # ---- 사진
        spots = [(f"S{n + 1} {s['line'][:14]}", s["at"]) for n, s in enumerate(sus[:max(1, min(4, int(a.get("max") or 3)))]) if s["at"]]
        if a.get("at"):
            spots.insert(0, ("여기", [float(a["at"][0]), float(a["at"][1])]))
        if a.get("photos", True) and spots:
            import io
            from PIL import Image, ImageDraw
            from gxw_ladder import fioview
            cams = [(i, c) for i, c in enumerate(lay.get("cameras") or []) if c.get("x") is not None]
            tiles = []
            for label, (x, z) in spots[:4]:
                near = sorted(cams, key=lambda ic: math.hypot(ic[1]["x"] - x, ic[1]["z"] - z))
                top = next((ic for ic in near if ic[1]["name"].startswith("TOP")), None)
                obl = next((ic for ic in near if not ic[1]["name"].startswith("TOP") and not re.search(r"\d+t\b", ic[1]["name"])), None)
                for ic in (top, obl):
                    if not ic:
                        continue
                    api.scene_camera(int(ic[0]), scene)
                    time.sleep(1.0)
                    try:
                        g = fioview.grab(1280, api._fio_pid(), quality=85)
                    except Exception as e:  # noqa: BLE001
                        raise ToolError(f"화면을 찍지 못했습니다: {e}") from None
                    tiles.append((f"{label} · {ic[1]['name']}", Image.open(io.BytesIO(g["data"])).convert("RGB")))
            if tiles:
                cols, tw = 2, 800
                th = int(tiles[0][1].size[1] * tw / tiles[0][1].size[0])
                sheet = Image.new("RGB", (tw * cols, th * ((len(tiles) + 1) // 2)), "white")
                for k, (name, im) in enumerate(tiles):
                    im = im.resize((tw, th))
                    d = ImageDraw.Draw(im)
                    d.rectangle((0, 0, 8 + 7 * len(name), 18), fill=(0, 0, 0))
                    d.text((4, 3), name, fill=(255, 255, 0))
                    sheet.paste(im, ((k % cols) * tw, (k // cols) * th))
                buf = io.BytesIO()
                sheet.save(buf, "JPEG", quality=85)
                return {"_image": (buf.getvalue(), "image/jpeg"), "text": json.dumps(out, ensure_ascii=False)}
        return out

    def gxw_stock_scene(self, a):
        from gxw_ladder import factoryio
        from mcp_server import ToolError
        files = stock_scenes()
        if not a.get("name"):
            return {"scenes": [f.stem for f in files], "note": "이 PC에 설치된 Factory IO의 기본 장면" if files else "기본 장면 폴더를 찾지 못했습니다"}
        f = next((x for x in files if x.stem.lower() == str(a["name"]).lower()), None)
        if not f:
            raise ToolError("그 이름의 기본 장면이 없습니다 — name 없이 불러 목록을 볼 것")
        want = {str(x).lower() for x in a.get("prefabs") or []}
        lay = factoryio.read_layout(f)
        return {"scene": f.stem, "parts": [{"prefab": p["prefab"], "x": p["x"], "y": p.get("y"), "z": p["z"], "forward": [p.get("fx"), p.get("fz")],
                                           "tags": [t["name"] for t in p["tags"]][:8]}
                                          for p in lay["parts"] if not want or p["prefab"].lower() in want][:150]}

    # ---- 장면 파일
    def gxw_scene_settings(self, a):
        from gxw_ladder import factoryio
        from mcp_server import ToolError
        self._need_project()
        scene = self._scene()
        st = factoryio.read_settings(scene)
        if not a.get("changes"):
            return {"items": [{k: it.get(k) for k in ("id", "name", "kind", "prefab", "values", "parts", "bases")} for it in st["items"]],
                    "note": "Emitter: MinTimeToEmit·MaxTimeToEmit = 내보내는 간격(초, 0이면 켜져 있는 동안 계속 겹쳐 나온다) · UpTo = 총 개수(0 = 제한 없음)"}
        ch = factoryio.clean_setting_changes(st, a["changes"])
        if not ch:
            raise ToolError("넣을 수 있는 변경이 없습니다(모르는 id·필드이거나 지금 값과 같다)")
        r = factoryio.write_settings(scene, ch)
        self.api._part_cache = self.api._qa_cache = None
        return {"changed": [{k: c[k] for k in ("id", "name", "field", "old", "new")} for c in ch], "backup": r.get("backup"), "next": "gxw_fio_refresh로 Factory IO를 다시 열 것"}

    def gxw_scene_move(self, a):
        from mcp_server import ToolError
        self._need_project()
        scene, lay = self._scene(), self._lay()
        if a.get("part") is not None:
            if not 0 <= int(a["part"]) < len(lay["parts"]):
                raise ToolError("그 번호의 설비가 없습니다")
            p = lay["parts"][int(a["part"])]
        else:
            # 그 장치가 달린 설비 자체 — 같은 자리에 다른 설비가 겹쳐 있어도(분류기 위 비전 센서) 그것을 옮기지 않게.
            # (2026-11-23: 예전엔 '그 자리 0.01 m 안의 첫 설비'를 골라 비전 센서 대신 IN Route 분류기를 옮겼다)
            d = str(a.get("device") or "").upper()
            p = next((q for q in lay["parts"] if any(t.get("device") == d for t in q["tags"])), None) if d else None
        if not p or not p.get("key"):
            raise ToolError("옮길 설비를 device나 part로 고를 것")
        try:
            r = move_part(scene, p["key"], a.get("x"), a.get("z"), a.get("forward"), a.get("y"), a.get("fine"))
        except ValueError as e:
            raise ToolError(str(e)) from None
        self.api._part_cache = self.api._qa_cache = None
        return {"part": p["prefab"], **r, "next": "gxw_fio_refresh로 Factory IO를 다시 열 것"}

    def gxw_scene_add(self, a):
        from gxw_ladder import factoryio
        from mcp_server import ToolError
        self._need_project()
        scene, lay = self._scene(), self._lay()
        i = int(a["like"])
        if not 0 <= i < len(lay["parts"]) or not lay["parts"][i].get("key"):
            raise ToolError("like는 gxw_layout의 설비 번호(본뜰 설비)")
        p = lay["parts"][i]
        item = {"prefab": p["prefab"], "like": p["key"], "x": float(a["x"]), "z": float(a["z"])}
        if a.get("y") is not None:
            item["y"] = float(a["y"])
        if a.get("turn"):
            item["turn"] = float(a["turn"])
        if a.get("name"):
            item["name"] = str(a["name"])[:50]
        try:
            r = factoryio.add_parts(scene, [item])
        except ValueError as e:
            raise ToolError(str(e)) from None
        # 새 설비에 입출력 태그가 있으면 이 프로젝트의 매핑에도 잇는다(장치 이름 = 장면 주소 규칙 suggest_device) — 그래야 설계·래더가 그 장치를 쓴다
        wired = []
        new_tags = [t for ad in r.get("added") or [] for t in ad.get("tags") or []]
        if new_tags:
            m = {k: dict(v) if isinstance(v, dict) else v for k, v in self.api._rt.mapping.items() if k in ("inputs", "outputs", "input_registers", "holding_registers", "names", "scene")}
            for t in new_tags:
                sect = m.setdefault(t["table"], {})
                if t["device"] not in sect and t["addr"] not in sect.values():
                    sect[t["device"]] = t["addr"]
                    m.setdefault("names", {})[t["device"]] = t["name"]
                    wired.append(f"{t['device']} = {t['name']} ({t['table']} {t['addr']})")
            res = self.api.save_mapping(m)
            if not res.get("ok"):
                raise ToolError(f"설비는 넣었지만 매핑을 잇지 못했습니다: {res.get('error')}")
        self.api._part_cache = self.api._qa_cache = None
        self.api._scene_edit = {"scene": scene, "backup": r.get("backup")}
        return {"added": r.get("added"), "backup": r.get("backup"), "like": {"part": i, "prefab": p["prefab"], "x": p["x"], "z": p["z"]},
                "mapped": wired or None, "next": "gxw_fio_refresh로 Factory IO를 다시 열 것" + (" — 새 장치는 gxw_design_apply로 단계에 넣어야 움직인다" if wired else "")}

    def gxw_scene_install(self, a):
        """장면에 설비를 **종류 이름으로** 놓는다 — 장면에 그 종류가 없어도 Factory IO 기본 장면에서 틀을 빌린다. prefab 없이 부르면 놓을 수 있는 종류 목록."""
        from gxw_ladder import factoryio
        from mcp_server import ToolError
        self._need_project()
        scene, lay = self._scene(), self._lay()
        here = {}
        for p in lay["parts"]:
            here[p["prefab"]] = here.get(p["prefab"], 0) + 1
        libs = stock_scenes()
        if not a.get("prefab"):
            stock = {}
            for f in libs:
                for pf, blk in factoryio.prefab_blocks(f).items():
                    if pf not in here and pf not in stock:
                        stock[pf] = {"from": f.stem, "tags": re.findall(r'<GroupIO Description="([^"]*)"', blk)[:10]}
            q = str(a.get("find") or "").lower()
            return {"in_scene": {k: v for k, v in sorted(here.items()) if q in k.lower()},
                    "from_stock": {k: v for k, v in sorted(stock.items()) if q in k.lower()},
                    "how": "prefab(종류 이름 그대로) · x · z(미터)로 다시 부르면 놓는다. 높이 y와 방향 forward는 곁의 같은 줄 설비(gxw_layout의 y · fx·fz)에 맞출 것 — 컨베이어는 앞뒤 설비와 같은 y."}
        prefab = str(a["prefab"])
        if a.get("x") is None or a.get("z") is None:
            raise ToolError("x · z(미터)를 줄 것")
        item = {"prefab": prefab, "x": float(a["x"]), "z": float(a["z"])}
        like = a.get("like")
        if like is not None and 0 <= int(like) < len(lay["parts"]) and lay["parts"][int(like)]["prefab"] == prefab:
            item["like"] = lay["parts"][int(like)]["key"]
        if a.get("y") is not None:
            item["y"] = float(a["y"])
        if a.get("turn"):
            item["turn"] = float(a["turn"])
        if a.get("name"):
            item["name"] = str(a["name"])[:50]
        try:
            r = factoryio.add_parts(scene, [item], library=libs)
        except ValueError as e:
            raise ToolError(str(e)) from None
        wired = []
        new_tags = [t for ad in r.get("added") or [] for t in ad.get("tags") or []]
        if new_tags:
            m = {k: dict(v) if isinstance(v, dict) else v for k, v in self.api._rt.mapping.items() if k in ("inputs", "outputs", "input_registers", "holding_registers", "names", "scene")}
            for t in new_tags:
                sect = m.setdefault(t["table"], {})
                if t["device"] not in sect and t["addr"] not in sect.values():
                    sect[t["device"]] = t["addr"]
                    m.setdefault("names", {})[t["device"]] = t["name"]
                    wired.append(f"{t['device']} = {t['name']} ({t['table']} {t['addr']})")
            res = self.api.save_mapping(m)
            if not res.get("ok"):
                raise ToolError(f"설비는 넣었지만 매핑을 잇지 못했습니다: {res.get('error')}")
        self.api._part_cache = self.api._qa_cache = None
        self.api._scene_edit = {"scene": scene, "backup": r.get("backup")}
        return {"installed": prefab, "borrowed": prefab not in here, "added": r.get("added"), "backup": r.get("backup"), "mapped": wired or None,
                "next": "gxw_fio_refresh로 Factory IO를 다시 열고(열기 실패면 앱이 백업으로 되돌린다) gxw_screenshot으로 자리·높이·방향을 본 뒤, 어긋나면 gxw_scene_move로 맞출 것. "
                        + ("새 장치는 gxw_pulse로 움직이는지 보고 gxw_design_apply로 단계에 넣어야 쓴다." if wired else "")}

    def gxw_sort(self, a):
        from mcp_server import ToolError
        self._need_project()
        if a.get("part") is None:
            r = self.api.sort_info()
            if not r.get("ok"):
                raise ToolError(r.get("error") or "분류 설비를 읽지 못했습니다")
            return {"points": [{"part": p["part"], "kind": p["kind"], "name": p["name"], "outs": [o["dev"] for o in p["outs"]], "unwired": p.get("unwired", False),
                                "used": (p.get("used") or {}).get("label"), "now": p.get("text"),
                                "sensors": [{k: s.get(k) for k in ("dev", "name", "word", "dist", "now", "values") if s.get(k) is not None} for s in p["sensors"]]} for p in r["points"]]}
        r = self.api.sort_set(int(a["part"]), {"dev": a.get("dev"), "op": a.get("op") or "", "values": a.get("values") or []})
        if r.get("ok"):
            return {"changed": r["name"], "now": r["text"]}
        if r.get("ask"):
            return {"changed": None, "ask": r["ask"]}
        raise ToolError(r.get("error") or "바꾸지 못했습니다")

    def gxw_scene_wire(self, a):
        from gxw_ladder import factoryio
        from mcp_server import ToolError
        self._need_project()
        scene = self._scene()
        if a.get("unwire"):
            # Modbus 서버의 2진 칸은 256개까지 — 가득 차면 래더가 안 쓰는 태그를 떼어 그 칸을 새 태그가 쓰게 한다
            import json as _json
            import re as _re
            want = [str(n) for n in a["unwire"]]
            sc = factoryio.read_scene(scene)
            by = {x["name"]: x for t in factoryio.TABLES for x in sc["tags"][t]}
            prog = _json.dumps(self.gxw_program({}), ensure_ascii=False)
            used = [f"{n}({by[n]['device']})" for n in want if n in by and _re.search(r"(?<![0-9A-Za-z])%s(?![0-9A-Za-z])" % _re.escape(by[n]["device"]), prog)]
            if used:
                raise ToolError("지금 래더가 쓰는 태그는 떼지 않습니다: " + ", ".join(used))
            try:
                r = factoryio.unwire_tags(scene, want)
            except ValueError as e:
                raise ToolError(str(e)) from None
            m = {k: dict(v) if isinstance(v, dict) else v for k, v in self.api._rt.mapping.items() if k in ("inputs", "outputs", "input_registers", "holding_registers", "names", "scene")}
            for t in r["removed"]:
                for dev, ad in list((m.get(t["table"]) or {}).items()):
                    if ad == t["addr"]:
                        m[t["table"]].pop(dev, None)
                        (m.get("names") or {}).pop(dev, None)
            self.api.save_mapping(m)
            self.api._part_cache = self.api._qa_cache = None
            if a.get("names") is None:
                return {"unwired_now": [f"{t['name']} ({t['table']} {t['addr']})" for t in r["removed"]], "backup": r["backup"],
                        "next": "빈 칸이 생겼다 — 이을 태그를 names로 다시 부를 것(그 칸을 쓴다)"}
        if a.get("names") is None:
            r = factoryio.unwired_tags(scene)
            sc = factoryio.read_scene(scene)
            r["slots"] = {"outputs": len(sc["tags"]["outputs"]), "inputs": len(sc["tags"]["inputs"]), "max": 256,
                          "note": "Factory IO의 Modbus 서버는 2진 입력·출력 칸이 256개씩까지 — 가득 차면 unwire[래더가 안 쓰는 태그 이름]로 칸을 비운 뒤 이을 것"}
            r["next"] = "이을 태그 이름을 names로 다시 부를 것" if r["unwired"] else "안 이어진 태그가 없다"
            return r
        try:
            r = factoryio.wire_tags(scene, [str(n) for n in a["names"]], unfault=a.get("unfault", True) is not False)
        except ValueError as e:
            raise ToolError(str(e)) from None
        wired = []
        if r["added"]:
            m = {k: dict(v) if isinstance(v, dict) else v for k, v in self.api._rt.mapping.items() if k in ("inputs", "outputs", "input_registers", "holding_registers", "names", "scene")}
            for t in r["added"]:
                sect = m.setdefault(t["table"], {})
                if t["device"] not in sect and t["addr"] not in sect.values():
                    sect[t["device"]] = t["addr"]
                    m.setdefault("names", {})[t["device"]] = t["name"]
                    wired.append(f"{t['device']} = {t['name']} ({t['table']} {t['addr']})")
            res = self.api.save_mapping(m)
            if not res.get("ok"):
                raise ToolError(f"장면에는 이었지만 매핑을 잇지 못했습니다: {res.get('error')}")
        self.api._part_cache = self.api._qa_cache = None
        return {"wired": wired, "unfaulted": r["unfaulted"], "backup": r["backup"],
                "next": "gxw_fio_refresh로 Factory IO를 다시 연 뒤, gxw_pulse로 새 장치가 실제로 움직이는지 보고 gxw_design_apply로 설계에 넣을 것" if (wired or r["unfaulted"]) else "바뀐 것이 없다"}

    def gxw_transfer_test(self, a):
        """출력을 강제로 켜고/끄고 원료가 길을 따라 센서에 닿는지 센다 — '몇 개 중 몇 개가 넘어갔나'를 신호로"""
        from mcp_server import ToolError
        self._need_project()
        api = self.api
        on = [str(d).upper() for d in a.get("on") or []]
        off = [str(d).upper() for d in a.get("off") or []]
        watch = [str(d).upper() for d in a.get("watch") or []]
        if not watch:
            raise ToolError("watch(길을 따라 놓인 센서·비전 장치들 — 지나가는 차례대로)를 줄 것")
        secs = max(5.0, min(240.0, float(a.get("seconds") or 90)))
        api._agent_hold = time.time() + 600
        if a.get("start"):
            self.gxw_start({})
            time.sleep(2)
        plc = api._rt.plc
        for d in on:
            plc.force(d, True)
        for d in off:
            plc.force(d, False)
        count, first, seq = {d: 0 for d in watch}, {}, []
        try:
            last = self._read(watch)
            t0 = time.time()
            while time.time() - t0 < secs:
                cur = self._read(watch)
                for d in watch:
                    x, y = last.get(d), cur.get(d)
                    if y != x and y not in (0, False, None):      # 켜짐·값이 생김 = 원료 하나가 지나감
                        count[d] += 1
                        first.setdefault(d, round(time.time() - t0, 1))
                        if len(seq) < 80:
                            seq.append(f"{round(time.time() - t0, 1)} {d}={y if not isinstance(y, bool) else 'on'}")
                last = cur
                if self._note_waiting():
                    break
                time.sleep(0.03)
        finally:
            for d in on + off:
                plc.unforce(d)
        head, tail = count[watch[0]], count[watch[-1]]
        return {"seconds": round(time.time() - t0, 1), "passed": count, "first_seen_s": first, "sequence": seq,
                "result": (f"처음 센서 {watch[0]}를 {head}개가 지났고 마지막 센서 {watch[-1]}에 {tail}개가 닿았다" + (" — 모두 넘어감" if head and tail >= head else
                           " — 원료가 아예 안 왔다(Emitter 간격 · 앞 구간을 볼 것)" if not head else " — 중간에서 빠진다: 수가 줄어드는 센서 사이를 gxw_burst로 볼 것")),
                "note": "강제는 모두 풀었다. 길 위에 남은 원료는 gxw_start로 치운다"}

    def gxw_failover(self, a):
        """고장 대체 공정 — 조사 · 계획으로 래더 만들기 · 걷어 내기 · 시연 패널 (failover.py)"""
        import failover
        import flowgen
        import scenegen
        from mcp_server import ToolError
        self._need_project()
        api, act = self.api, str(a.get("action") or "survey")
        scene, spec = api._design()
        if not scene:
            raise ToolError(spec)
        if act == "survey":
            r = failover.survey(self._lay())
            fo = (spec.get("ui") or {}).get("failover") or {}
            return {**{k: r[k] for k in ("machines", "emitters", "sorters", "belts", "blades", "removers", "lights", "selectors", "displays")},
                    "built": bool(fo), "plan": fo.get("plan"), "turn_regs": fo.get("turn_regs"),
                    "lines_in_design": [{"line": q + 1, "name": l.get("name"), "start": l.get("start"), "step_reg": flowgen.seq_devs(q + 1)["step"]} for q, l in enumerate(spec.get("lines") or [])],
                    "next": "① 두 라인의 가공기·고장 신호·Emitter·투입 비전/센서를 묶는다 ② 분류기의 sides로 길을 정한다(한 방향 벨트 = gxw_scene_reversible · 지나가야 하는 분류기의 꺾이는 쪽 틈 = 멈춤 날 gxw_scene_install) "
                            "③ gxw_transfer_test로 길마다 '몇 개 중 몇 개' ④ action build(plan) ⑤ 고장 신호를 gxw_force로 켜 3바퀴 넘게 확인"}
        if act in ("build", "dry"):
            plan = a.get("plan")
            if not isinstance(plan, dict):
                raise ToolError("plan을 줄 것(모양은 지침의 [고장 대체 공정 — 앱의 절차])")
            try:
                new, notes = failover.build(spec, plan, flowgen.seq_devs)
                built = scenegen.from_spec(api, scene, new)
            except (ValueError, KeyError) as e:
                raise ToolError(f"그 계획으로는 설계가 되지 않습니다: {e}") from None
            if built["check"]["errors"]:
                raise ToolError("그 계획으로 만든 래더가 검사에 걸립니다: " + "; ".join(built["check"]["errors"][:4]))
            if act == "dry":
                return {"ok": True, "notes": notes, "lines": len(new.get("lines") or []), "turn_regs": new["ui"]["failover"]["turn_regs"], "legs": new["ui"]["failover"]["legs"]}
            ops = [{"op": "set", "path": k, "value": new.get(k)} for k in ("rules", "lines", "cont_outs", "start_outs", "always_on") if new.get(k) is not None]
            ops += [{"op": "set", "path": "ui.failover", "value": new["ui"]["failover"]}, {"op": "set", "path": "ui.step_only", "value": new["ui"].get("step_only") or []}]
            r = self.gxw_design_apply({"ops": ops, "note": "고장 대체 공정(고장 신호가 없으면 예전과 같다)", "touch_proven": True})
            return {**r, "notes": notes, "turn_regs": new["ui"]["failover"]["turn_regs"], "legs": new["ui"]["failover"]["legs"],
                    "next": "gxw_start → 고장 신호를 끈 채 평소대로 도는지 먼저 → gxw_force로 한 라인의 고장 신호를 켜고 gxw_watch(차례 줄의 turn_reg · 길의 센서)로 3바퀴 넘게 → 반대쪽도"}
        if act == "remove":
            new = failover.strip(spec)
            ops = [{"op": "set", "path": k, "value": new.get(k)} for k in ("rules", "lines", "cont_outs", "start_outs", "always_on") if new.get(k) is not None]
            ops += [{"op": "set", "path": "ui", "value": new.get("ui") or {}}]
            return self.gxw_design_apply({"ops": ops, "note": "고장 대체 공정을 걷어 냄", "touch_proven": True})
        if act == "panel":
            if a.get("x") is None or a.get("z") is None:
                raise ToolError("x · z(패널을 놓을 자리, 미터)를 줄 것")
            items, notes = failover.panel_items(self._lay(), float(a["x"]), float(a["z"]), str(a.get("name") or "Failover panel"))
            if not items:
                raise ToolError(notes[0] if notes else "놓을 것이 없습니다")
            placed = []
            for it in items:
                r = self.gxw_scene_install(it)
                tg = [(t["device"], t["table"]) for ad in r.get("added") or [] for t in ad.get("tags") or []] if isinstance(r, dict) else []
                placed.append({"prefab": it["prefab"], "name": it.get("name"), "devices": tg})
            return {"placed": placed, "notes": notes,
                    "next": "gxw_fio_refresh로 다시 연 뒤 — 선택 스위치의 첫 장치(돌렸을 때 켜짐)를 plan.lines[].switch에, StartPushButton의 등(outputs)을 ok_light에, DigitalDisplay를 display에 넣고 action build"}
        if act == "purge_exit":
            ex, items, notes = failover.purge_exit_items(self._lay(), str(a.get("sorter") or ""), a.get("side"))
            if not ex:
                raise ToolError(" / ".join(notes) or "sorter(그 휠 분류기의 출력 장치)를 줄 것")
            if not a.get("install") or not items:
                return {"exit": ex, "to_install": items, "notes": notes,
                        "next": ("install: true로 다시 부르면 빠진 것(멈춤 날 · 바닥 Remover)을 놓는다" if items else "멈춤 날과 바닥 Remover가 이미 있다") +
                                " → gxw_fio_refresh → gxw_transfer_test로 '그 분류기의 turn + drive + blade + remover'를 켜고 원료가 사라지는지(뒤 센서에 안 닿는지) + gxw_burst로 확인"}
            placed = []
            for it in items:
                r = self.gxw_scene_install(it)
                dev = next((t["device"] for ad in (r.get("added") or []) for t in ad.get("tags") or [] if t.get("table") == "outputs"), None) if isinstance(r, dict) else None
                placed.append({"prefab": it["prefab"], "device": dev, "at": [it["x"], it["z"]]})
            return {"exit": ex, "placed": placed, "notes": notes,
                    "next": "gxw_fio_refresh → 시험(gxw_transfer_test · gxw_burst) → plan.purge{고장 난 라인 key: {steps: [{name, outs: [투입 컨베이어들 + turn + drive + blade + remover], sec}, …]}} · "
                            "그 분류기를 우회 쪽으로 돌리는 출력은 hold 대신 hold_after에 · 새 멈춤 날·Remover의 출력은 step_only에 → action build"}
        if act == "purge":
            spots, notes = failover.purge_spots(self._lay(), [str(d) for d in a.get("belts") or []])
            if not spots:
                raise ToolError("belts(이미 나온 원료가 흘러와 사라질 컨베이어의 출력 장치들)를 줄 것 — 보통 그 라인의 '분류기 바로 앞 투입 컨베이어'와 '가공기 앞 투입 컨베이어들'. " + " / ".join(notes))
            if not a.get("install"):
                return {"spots": spots, "notes": notes, "next": "install: true로 다시 부르면 없는 자리에 Remover를 놓는다(이미 있는 것은 그대로 쓴다)"}
            got = []
            for sp in spots:
                if sp.get("have"):
                    got.append({"belt": sp["belt"], "remover": sp["have"], "installed": False})
                    continue
                r = self.gxw_scene_install(sp["install"])
                dev = next((t["device"] for ad in (r.get("added") or []) for t in ad.get("tags") or [] if t.get("table") == "outputs"), None) if isinstance(r, dict) else None
                got.append({"belt": sp["belt"], "remover": dev, "installed": True, "at": sp["at"]})
            return {"removers": got, "notes": notes,
                    "next": "gxw_fio_refresh → plan.purge{고장 난 라인 key: {outs: [그 Remover들 + 그 벨트를 돌릴 출력(늘 돌지 않는 것만)], sec: 원료가 끝까지 흘러올 시간(길이 ÷ 속도 — 보통 10~15), "
                            "clear_outs?: [풀린 뒤 길 위의 것을 치울 출력], clear_sec?}} → action build. 새 Remover의 출력은 step_only에도 넣는다(평소엔 꺼져 있어야 한다)"}
        raise ToolError("action은 survey | dry | build | remove | panel | purge_exit | purge")

    def gxw_agent_hold(self, a):
        """밖에서 작업하는 AI가 앱 AI를 멈추고(돌고 있으면) minutes 동안 새로 뜨지 않게 잡아 둔다 — minutes 0 = 풀기"""
        # 예전엔 앱 AI 한 명(_agent)만 멈췄다 — 팀(claude -p 여럿)은 계속 돌며 같은 공장을 고치고 다시 시작해 밖의 시험을 깼다(2026-12-01)
        return self.api.outside_hold(float(a.get("minutes", 30)))

    def gxw_scene_reversible(self, a):
        """한 방향 벨트를 그 자리에서 양방향으로(정방향 태그는 그대로 · 역방향 태그를 더해 매핑에 잇는다)"""
        from gxw_ladder import factoryio
        from mcp_server import ToolError
        self._need_project()
        scene = self._scene()
        dev = str(a.get("device") or "").upper()
        name = (self.api._rt.mapping.get("names") or {}).get(dev) or ""
        tags = [t for g in factoryio.read_scene(scene)["tags"].values() for t in g]
        addr = (self.api._rt.mapping.get("outputs") or {}).get(dev)
        hit = [t for t in tags if t.get("addr") == addr and t in factoryio.read_scene(scene)["tags"]["outputs"]] if addr is not None else []
        tag = hit[0]["name"] if hit else name
        if not tag:
            raise ToolError("device(그 컨베이어의 출력 장치)를 줄 것")
        try:
            r = factoryio.make_reversible(scene, tag)
        except ValueError as e:
            raise ToolError(str(e)) from None
        if r.get("already"):
            return {"already": True, "note": "이미 양방향 컨베이어다"}
        t = r["reverse"]
        m = {k: dict(v) if isinstance(v, dict) else v for k, v in self.api._rt.mapping.items() if k in ("inputs", "outputs", "input_registers", "holding_registers", "names", "scene")}
        sect = m.setdefault("outputs", {})
        if t["device"] not in sect and t["addr"] not in sect.values():
            sect[t["device"]] = t["addr"]
            m.setdefault("names", {})[t["device"]] = t["name"]
        res = self.api.save_mapping(m)
        if not res.get("ok"):
            raise ToolError(f"장면은 바꿨지만 매핑을 잇지 못했습니다: {res.get('error')}")
        self.api._scene_edit = r["backup"]
        self.api._part_cache = self.api._qa_cache = None
        return {"forward": dev, "reverse": t["device"], "reverse_name": t["name"], "backup": r["backup"],
                "next": "gxw_fio_refresh로 다시 연 뒤 gxw_pulse로 역방향이 도는지 보고, 정·역 출력을 **같이 켜지 않게** 설계에 넣을 것(역방향 출력은 ui.step_only에)"}

    def gxw_scene_remove(self, a):
        from mcp_server import ToolError
        self._need_project()
        scene, lay = self._scene(), self._lay()
        i = int(a["part"])
        if not 0 <= i < len(lay["parts"]) or not lay["parts"][i].get("key"):
            raise ToolError("part는 gxw_layout의 설비 번호")
        p = lay["parts"][i]
        devs = [t.get("device") for t in p["tags"] if t.get("device")]
        # 잘못 복제된 것(다른 설비와 같은 태그를 나눠 가짐 — 같은 장치 이름): 그 신호는 다른 설비 것이니 이 덩어리만 뺀다(매핑·설계는 그대로)
        twin = bool(devs) and any(q is not p and set(devs) & {t.get("device") for t in q.get("tags") or []} for q in lay["parts"])
        if twin:
            try:
                r = remove_part(scene, p["key"], tagged=True)
            except ValueError as e:
                raise ToolError(str(e)) from None
            self.api._part_cache = self.api._qa_cache = None
            return {"part": i, "prefab": p["prefab"], "x": p["x"], "z": p["z"], "twin": True, **r,
                    "next": "다른 설비와 신호를 나눠 쓰던 복제본만 뺐다(신호·매핑은 그대로). gxw_fio_refresh로 Factory IO를 다시 열 것"}
        if p["tags"] and not a.get("tagged"):
            raise ToolError("입출력 태그가 있는 설비다 — 빼려면 tagged=true(설계가 그 장치를 쓰지 않을 때만)")
        if devs:
            d = self.gxw_design_get({})
            # '늘 돌리기'(cont_outs)와 step_only는 세지 않는다 — 앱이 스스로 넣는 것이라(흐름의 구동은 늘 켬) 빼도 설비가 있는 동안 도로 생겨, 설비를 영영 못 뺐다.
            # 그것들은 설비를 뺀 뒤 아래에서 설계에서 걷어 낸다.
            top = {k: v for k, v in (d.get("top") or {}).items() if k not in ("cont_outs", "step_only")}
            used = json.dumps({"top": top, "steps": d.get("steps"), "lines": d.get("lines")}, ensure_ascii=False)
            busy = [x for x in devs if re.search(rf'(?<![0-9A-Z]){re.escape(x)}(?![0-9A-F])', used)]
            if busy:
                raise ToolError(f"설계가 이 설비의 장치 {busy}를 쓰고 있다 — 먼저 gxw_design_apply로 그 단계·조건에서 뺄 것")
            soft = [x for x in devs if x in ((d.get("top") or {}).get("cont_outs") or []) or x in ((d.get("top") or {}).get("step_only") or [])]
        try:
            r = remove_part(scene, p["key"], tagged=bool(a.get("tagged")))
        except ValueError as e:
            raise ToolError(str(e)) from None
        if devs:                                     # 프로젝트 매핑에서도 지운다
            m = {k: dict(v) if isinstance(v, dict) else v for k, v in self.api._rt.mapping.items() if k in ("inputs", "outputs", "input_registers", "holding_registers", "names", "scene")}
            for sect in ("inputs", "outputs", "input_registers", "holding_registers", "names"):
                for dv in devs:
                    (m.get(sect) or {}).pop(dv, None)
            self.api.save_mapping(m)
        self.api._part_cache = self.api._qa_cache = None
        if devs and soft:                            # 앱이 넣어 둔 늘 돌리기·step_only에서 그 장치를 걷어 낸다(설비가 없으니 도로 생기지 않는다)
            try:
                import flowauto
                import scenegen
                sp = self.api._spec_load(scene) or {}
                sp["cont_outs"] = [x for x in sp.get("cont_outs") or [] if x not in devs]
                if (sp.get("ui") or {}).get("step_only"):
                    sp["ui"]["step_only"] = [x for x in sp["ui"]["step_only"] if x not in devs]
                sp = flowauto.prune_missing(sp, scenegen.load_scene(scene))
                sp = sp[0] if isinstance(sp, tuple) else sp
                self.gxw_design_apply({"ops": [{"op": "set", "path": "cont_outs", "value": sp.get("cont_outs") or []},
                                               {"op": "set", "path": "ui.step_only", "value": (sp.get("ui") or {}).get("step_only") or []}],
                                       "note": "뺀 설비의 출력을 늘 돌리기에서 걷어 냄", "touch_proven": True})
            except Exception:  # noqa: BLE001 — 못 걷어 내도 설계를 읽을 때 앱이 치운다(_design_repair)
                pass
        return {"part": i, "prefab": p["prefab"], "x": p["x"], "z": p["z"], "unmapped": devs or None, **r,
                "next": "gxw_fio_refresh로 Factory IO를 다시 열 것 — 번호가 하나씩 당겨지니 gxw_layout을 다시 읽을 것"}

    # ---- 조작
    def gxw_design_apply(self, a):
        import flowauto
        import scenegen
        from mcp_server import ToolError
        self._need_project()
        api = self.api
        scene, spec = api._design()
        if not scene:
            raise ToolError(spec)
        try:
            new = flowauto.apply_ops(spec, a.get("ops"))
            built = scenegen.from_spec(api, scene, new)
        except ValueError as e:
            raise ToolError(f"그 고침으로는 설계가 되지 않습니다: {e}") from None
        if built["check"]["errors"]:
            raise ToolError("그 설계로 만든 래더가 검사에 걸립니다: " + "; ".join(built["check"]["errors"][:4]))
        # 잘 돌던 것(검증된 판 그대로인 줄·늘 켜기·규칙)을 바꾸는 고침은 한 번 멈춰 판단하게 한다 — 덧붙이기만 한 고침은 그대로 지나간다
        hit = []
        try:
            import proven
            hit = proven.touched(spec, new, proven.load(api._proven_file(scene)))
        except Exception:  # noqa: BLE001
            hit = []
        if hit and not a.get("touch_proven"):
            raise ToolError("넣지 않았다 — 이 고침은 **끝까지 도는 것을 확인한(검증된) 것**을 바꾼다:\n- " + "\n- ".join(hit[:10]) + "\n" + proven.ADVICE)
        now, was_edited = "\n".join(str(x) for x in api._loaded.instructions), api._edited
        self._ok(api.apply_il(built["il"]), "적용")
        api.save_edit()
        api.scene_spec_save(scene, new)
        api._clamp_line_steps(new)                    # 단계 수가 줄어든 줄이 없는 단계에서 서지 않게
        api._fix_undo.append({"il": now, "edited": was_edited, "values": {}, "summary": "AI 자율 QA: " + str(a.get("note") or "설계 고침")[:80], "spec": spec, "scene": scene})
        del api._fix_undo[:-10]
        api._part_cache = api._qa_cache = None
        out = {"applied": len(a.get("ops") or []), "steps_in_design": len(new.get("steps") or []), "ladder_steps": api._project_json()["step_total"]}
        if hit:
            out["proven_touched"] = hit[:10]
            out["next"] = ("검증된 것을 바꿨다 — 다른 일을 하기 전에 gxw_start로 돌려 **그 줄이 예전처럼 끝까지 도는지**(시작 센서에 원료가 닿고 마지막 단계까지) 먼저 본다. "
                           "안 되면 gxw_proven {restore: [그 이름]}으로 되돌린다.")
        try:                                                  # 앱이 스스로 더한 것을 숨기지 않는다(AI가 뺀 '늘 켜기'를 앱이 말없이 되살려 한참 헤맸다)
            added = scenegen.enforce_diff(new, scenegen.enforce(api, scene, None, new))
            if added:
                out["app_added"] = added
        except Exception:  # noqa: BLE001
            pass
        return out

    def gxw_proven(self, a):
        import proven
        from mcp_server import ToolError
        self._need_project()
        api = self.api
        r = api.proven_info()
        if not r.get("ok"):
            raise ToolError(r.get("error") or "읽지 못했습니다")
        if a.get("restore"):
            names = [str(x) for x in (a["restore"] if isinstance(a["restore"], list) else [a["restore"]])]
            ops, did = proven.restore_ops(r["spec"], r["proven"], names)
            if not ops:
                return {"restored": [], "note": "되돌릴 것이 없습니다 — 그 이름의 검증된 판이 없거나 이미 같습니다"}
            api._agent_hold = time.time() + 600
            res = self.gxw_design_apply({"ops": ops, "note": "검증된 판으로 되돌림: " + ", ".join(did)[:60], "touch_proven": True})
            return {"restored": did, **res, "next": "gxw_start로 처음부터 돌려 그 줄이 끝까지 도는지 볼 것"}
        when = lambda t: time.strftime("%m-%d %H:%M", time.localtime(t)) if t else None      # noqa: E731
        lines = [{**x, "proven_at": when(x.get("proven_at"))} for x in r["lines"] if a.get("all") or x["state"] != "same"]
        return {"proven_lines": sum(1 for x in r["lines"] if x["state"] != "unproven"), "same": sum(1 for x in r["lines"] if x["state"] == "same"),
                "changed": [x for x in lines if x["state"] == "changed"], "unproven": [x["name"] for x in lines if x["state"] == "unproven"],
                "top_changed": r["top"], "top_proven_at": when(r.get("top_proven_at")), "removed_lines": r.get("removed_lines"),
                "how": "changed = 끝까지 도는 것을 본 모양에서 달라진 줄(keys · 다른 단계 번호) · top_changed = 그때보다 빠지거나 더해진 늘 켜기·규칙. "
                       "예전에 되던 것이 안 되면 여기 나온 것부터 의심하고 restore: [줄 이름 | 'cont_outs' | 'always_on' | 'rules' | 'all']로 그 부분만 되돌린다."}

    def _note_waiting(self) -> bool:
        team = getattr(self.api, "_team", None)
        if team is not None:                                  # AI 팀: 이 도구를 부른 팀원에게 온 사용자의 말
            try:
                me = getattr(self.api._tl, "member", "")
                if me and team.waiting_note(me):
                    return True
            except Exception:  # noqa: BLE001
                pass
        return any(not n["read"] for n in getattr(self.api, "_agent_notes", None) or [])

    # 더 기다려도 나아질 것이 없는 상태 — 지켜보는 도구(gxw_watch · gxw_repeat · gxw_takt)는 until_problem을 꺼도 이것이면 곧바로 돌아온다
    # (사용자: "이미 다 걸려서 개선의 여지가 없는 상황에서 그냥 계속 넋놓고 지켜 보는데 … 빨리빨리 끝내고 수정작업이나 개선 작업을").
    def _hopeless(self, st: dict, stall: float = 15.0, dev: str | None = None) -> str:
        try:
            if self.api._in_reset_grace():                    # 확인된 리셋 직후 — 아직 판정하지 않는다
                return ""
        except Exception:  # noqa: BLE001
            pass
        jam = AgentTools._jam_text(self)                      # 컨베이어에 물건이 걸리거나 쌓였다 — 래더·설계 프로젝트 모두
        if jam:
            return jam + ". 더 지켜봐도 달라지지 않는다"
        try:                                                  # 래더를 그대로 돌리는 프로젝트 — 줄 표가 없으니 단계 레지스터로 본다(Api._ladder_stalls)
            if self.api._ladder_only():
                ls = self.api._ladder_stalls()
                if ls:
                    return "래더의 단계가 안 넘어간다 — " + ", ".join(f"{x['dev']}{('(' + x['name'] + ')') if x['name'] else ''} = {x['value']}단계 {x['secs']}초째" for x in ls[:5]) + ". 더 지켜봐도 달라지지 않는다"
                return ""
        except Exception:  # noqa: BLE001
            pass
        if not isinstance(st, dict) or not st.get("ok"):
            return ""
        lines = [l for l in st.get("lines") or [] if 1 <= (l.get("k") or 0) <= (l.get("n") or 0)]
        stuck = [l for l in lines if (l.get("wait") or {}).get("type") not in (None, "time") and (l.get("secs") or 0) >= stall]
        if dev:                                               # 기다리는 그 센서를 줄도 같이 기다리는데 한참 안 온다 → 더 봐도 안 온다
            w = [l for l in stuck if str((l.get("wait") or {}).get("dev") or "").upper() == dev and (l.get("secs") or 0) >= max(30.0, 2 * stall)]
            if w:
                l = w[0]
                return (f"'{l.get('name')}' 줄이 {l.get('k')}/{l.get('n')}단계 '{l.get('step', '')}'에서 {dev}을(를) {int(l.get('secs') or 0)}초째 기다린다 — "
                        "부품이 그 센서에 닿지 못하고 있다. 더 기다려도 오지 않는다")
        if not lines or len(stuck) < len(lines):
            return ""
        ev = list(getattr(getattr(self.api, "_rec", None), "events", None) or [])[-500:]
        lastx = max((t for t, d, _v in ev if str(d)[:1] == "X"), default=0.0)
        quiet = time.time() - lastx if lastx else None
        if quiet is not None and quiet < max(20.0, stall):
            return ""
        names = ", ".join(f"'{l.get('name')}' {l.get('k')}단계({int(l.get('secs') or 0)}초)" for l in stuck[:4])
        return (f"움직이는 줄이 하나도 없다 — 도는 줄 {len(lines)}개가 모두 센서를 기다리며 서 있고({names}{' …' if len(stuck) > 4 else ''})"
                + (f", 어느 센서도 {int(quiet)}초째 바뀌지 않았다" if quiet is not None else "") + ". 더 지켜봐도 달라지지 않는다")

    def _jam_text(self) -> str:
        """Api._jam_check의 첫 걸림을 한 줄로('' = 없음)"""
        f = getattr(self.api, "_jam_check", None)
        if not callable(f):
            return ""
        try:
            js = f()
        except Exception:  # noqa: BLE001
            return ""
        if not js:
            return ""
        j = js[0]
        if j.get("kind") == "bunch":                          # 뭉침 — 구동이 꺼져 있어도 물건이 붙어 섬(한 벨트에 둘 · 이어진 벨트 끝·입구 · 가공기가 바쁜데 입구 앞에 다음 원료)
            return (f"뭉침 — {j.get('cname')}: {j.get('why') or '물건이 붙어 서 있다'} — 센서 {', '.join(j.get('sensors') or [])}가 {j.get('secs')}초째 함께 '있음'"
                    + (f" 외 {len(js) - 1}곳" if len(js) > 1 else "") + " (투입 간격 · 앞 벨트가 비어야 보냄 조건을 고칠 것)")
        what = "여러 물건이 밀려 쌓였다" if j.get("kind") == "pile" else "물건이 걸려 안 나간다"
        return (f"{j.get('cname')} 컨베이어에 {what} — 구동({', '.join(j.get('drives') or [])})이 켜진 채 센서 {', '.join(j.get('sensors') or [])}가 {j.get('secs')}초째 그대로"
                + (f" 외 {len(js) - 1}곳" if len(js) > 1 else ""))

    HOPELESS_NEXT = ("가망 없는 지켜보기라 일찍 끝냈다 — **같은 것을 다시 지켜보지 말 것.** 지금 할 일: ① 막힌 원인을 하나로 정한다(gxw_lost · gxw_units — 한 번만) "
                     "② 설계·장면을 고친다(gxw_design_apply 등) ③ gxw_start로 처음부터 돌려 그 구간만 본다. 원인을 모르겠어도 지켜보기를 되풀이하지 말고, 가장 그럴듯한 고침을 넣고 돌려서 가려낸다.")

    def gxw_triggers(self, a):
        from mcp_server import ToolError
        self._need_project()
        api = self.api
        if a.get("path"):
            api._agent_hold = time.time() + 600
            return self._ok2(api.trigger_set(a["path"], {"type": a.get("type"), "dev": a.get("dev"), "sec": a.get("sec")}))
        if a.get("auto"):
            api._agent_hold = time.time() + 600
            r = self._ok2(api.trigger_auto([int(a["part"])] if a.get("part") is not None else None))
            return {"done": r["done"], "skip": r["skip"]}
        r = api.trigger_info()
        if not r.get("ok"):
            raise ToolError(r.get("error") or "읽지 못했습니다")
        rows = [x for x in r["rows"] if (a.get("part") is None or x["part"] == int(a["part"])) and (not a.get("only_unused") or x["unused"])]
        side = lambda c: None if not c else ({"text": c["text"], "path": c["path"]} if c.get("path") else c["text"])      # noqa: E731
        return {"unused": r["unused"], "parts": [{"part": x["part"], "name": x["name"], "kind": x["kind"] or x["prefab"], "unused": x["unused"],
                                                  "outs": [{"dev": o["dev"], "name": o["name"], "ways": [{"kind": w["kind"], "line": w["line"], "on": side(w["on"]), "off": side(w.get("off"))}
                                                                                                    for w in o["ways"]]} for o in x["outs"]],
                                                  **({"near_sensors": [f"{s['dev']} {s['name']}" for s in x.get("near") or []]} if x["unused"] or a.get("part") is not None else {})} for x in rows]}

    def gxw_template(self, a):
        self._need_project()
        api, act = self.api, a.get("action") or "list"
        if act == "learn":
            return self._ok2(api.template_learn(a.get("lines") or [], a.get("name") or "", a.get("kind") or "", a.get("update") or ""))
        if act == "plan":
            return self._ok2(api.template_plan(a.get("id") or "", a.get("count"), a.get("anchors")))
        if act == "apply":
            api._agent_hold = time.time() + 600
            return self._ok2(api.template_apply(a.get("id") or "", a.get("anchors") or []))
        return self._ok2(api.template_list())

    def gxw_stacker(self, a):
        self._need_project()
        api = self.api
        if a.get("target") and a.get("set") is not None:
            api._agent_hold = time.time() + 600
            return self._ok2(api.stacker_set(a["target"], a["set"], a.get("convert", True)))
        if a.get("target") and a.get("op"):
            r = self._ok2(api.stacker_slots(a["target"], a["op"], a.get("slots"), a.get("code") or 1))
            live = r["live"]
            return {"filled": {str(n): v for n, v in enumerate(live["occ"], 1) if v}, "count": live["count"], "store": live["store"], "pick": live["pick"]}
        r = self._ok2(api.stacker_info())
        out = []
        for c in r["cranes"]:
            live, cfg = c.get("live"), c.get("cfg")
            out.append({"name": c["name"], "part": c["part"], "devices": {k: c.get(k) for k in ("target", "left", "right", "lift", "moving_x", "moving_z", "at_left", "at_middle", "at_right")},
                        "configured": bool(cfg), "regs": c["regs"],
                        "config": ({k: cfg[k] for k in ("name", "cols", "rows", "order", "cells", "store", "retrieve")} | {"zones": [{"name": z["name"], "slots": __import__("stacker").slots_text(z["slots"]), "when": z.get("when")} for z in cfg["zones"]]}) if cfg else None,
                        "filled": {str(n): v for n, v in enumerate(live["occ"], 1) if v} if live else None,
                        "now": {k: live[k] for k in ("store", "store_lock", "pick", "pick_lock", "count")} if live else None, "guess": c.get("guess")})
        return {"cranes": out, "lines": [{"line": x["q"], "name": x["name"], "steps": len(x["steps"])} for x in r["lines"]], "why": r.get("why")}

    def gxw_pace(self, a):
        self._need_project()
        api = self.api
        if not a.get("apply"):
            return self._ok2(api.pace_info())
        api._agent_hold = time.time() + 600
        r = self._ok2(api.pace_apply(a.get("interval")))
        out = {"interval": r["interval"], "backup": r["scene"]["backup"]}
        out["refresh"] = self.gxw_fio_refresh({}).get("state") if hasattr(self, "gxw_fio_refresh") else "gxw_fio_refresh로 다시 열 것"
        return out

    def gxw_takt(self, a):
        import math
        import statistics
        from gxw_ladder import factoryio
        from mcp_server import ToolError
        self._need_project()
        api = self.api
        secs = max(30.0, min(900.0, float(a.get("seconds") or 180)))
        t_end = time.time() + secs
        track: dict[str, dict] = {}
        dead = ""
        while time.time() < t_end:
            if self._note_waiting():                          # 사용자의 새 피드백 — 재던 데까지로 돌아간다
                break
            st = api.qa_state()
            dead = self._hopeless(st, 30.0)                    # 공장이 통째로 서 있으면 잴 것이 없다 — 남은 시간을 기다리지 않는다
            if dead:
                break
            now = time.time()
            for l in st.get("lines") or []:
                tr = track.setdefault(l["name"], {"k": l["k"], "t0": None, "gate": 0.0, "last": now, "cycles": [], "work": []})
                dt = now - tr["last"]
                w = l.get("wait") or {}
                if tr["t0"] is not None and str(w.get("dev") or "")[:1] == "D" and w.get("type") == "cmp":
                    tr["gate"] += dt                                # 다음 구간·다른 줄을 기다린 시간 — 일한 시간이 아니다
                if tr["k"] == 0 and l["k"] >= 1:
                    tr["t0"], tr["gate"] = now, 0.0
                elif tr["k"] >= 1 and l["k"] == 0 and tr["t0"] is not None:
                    c = now - tr["t0"]
                    tr["cycles"].append(round(c, 1))
                    tr["work"].append(round(c - tr["gate"], 1))
                    tr["t0"] = None
                tr["k"], tr["last"] = l["k"], now
            time.sleep(0.5)
        rows = [{"line": n, "cycles": len(t["cycles"]), "cycle_s": statistics.median(t["cycles"]) if t["cycles"] else None,
                 "work_s": statistics.median(t["work"]) if t["work"] else None, "busy_now": t["t0"] is not None} for n, t in track.items()]
        want = [s.lower() for s in a.get("lines") or []]
        pick = [r for r in rows if r["work_s"] and (any(w in r["line"].lower() for w in want) if want else not any(x in r["line"] for x in ("Purchase", "Feed merge")))]
        if dead:
            return {"lines": rows, "hopeless": dead, "next": self.HOPELESS_NEXT}
        if not pick:
            return {"lines": rows, "note": "한 바퀴를 다 돈 구간이 없습니다 — seconds를 늘리거나 공장이 도는지(gxw_flow_state) 볼 것"}
        # 한 바퀴만 잡힌 구간은 부품을 기다린 시간까지 들어가 부풀기 쉽다(Twin-Cell: 166초 — 같은 구간이 다른 셀에서는 17초) → 두 바퀴 넘게 잡힌 구간이 있으면 그것들로 병목을 정한다
        sure = [r for r in pick if r["cycles"] >= 2]
        neck = max(sure or pick, key=lambda r: r["work_s"])
        ts = api._fio_time_scale() or float(api._settings.get().get("fio_speed") or 1)
        margin = max(1.0, float(a.get("margin") or 1.1))
        interval = int(math.ceil(neck["work_s"] * ts * margin))
        out = {"lines": rows, "bottleneck": neck["line"], "bottleneck_work_s": neck["work_s"], "time_scale": ts,
               "emitter_interval_scene_s": interval, "real_s": round(interval / ts, 1)}
        if not a.get("apply"):
            return out
        scene = self._scene()
        import matflow
        from pathlib import Path as _P
        sets = matflow.mark_locked(factoryio.read_settings(scene), _P(__file__).resolve().parent / "data", scene)
        ids = set(a.get("emitters") or [])
        ems = [it for it in sets["items"] if it["kind"] == "emitter" and (it["id"] in ids if ids else (it.get("parts") and str(it["values"].get("UpTo")) == "0" and not it.get("locked")))]
        out["locked"] = [f"{it['id']} {it.get('name')} (사용자가 간격을 정함 — 건드리지 않음)" for it in sets["items"] if it.get("locked")]
        if not ems:
            raise ToolError("바꿀 원료 Emitter가 없습니다")
        ch = factoryio.clean_setting_changes(sets, [{"id": it["id"], "field": f, "value": interval} for it in ems for f in ("MinTimeToEmit", "MaxTimeToEmit")])
        if ch:
            factoryio.write_settings(scene, ch)
            out["refresh"] = self.gxw_fio_refresh({}).get("state") if hasattr(self, "gxw_fio_refresh") else "gxw_fio_refresh로 다시 열 것"
        out["emitters"] = [f"{it['id']} {it.get('name')}" for it in ems]
        out["changed"] = len(ch)
        return out

    def gxw_gaps(self, a):
        import align
        self._need_project()
        out = align.gaps(self._lay(), float(a.get("min") or 0.1), float(a.get("max") or 1.0))
        return {"gaps": out, "note": "같은 방향으로 이어지는 설비만 본다(곡선·꺾이는 곳·턴테이블은 안 본다). 틈이 있으면 gxw_align(자동) · 설비를 1/8 m 옮기거나(gxw_scene_move) 틈에 FreeRoller를 넣는다(gxw_scene_add)."}

    def _ok2(self, r):
        from mcp_server import ToolError
        if not isinstance(r, dict) or not r.get("ok"):
            raise ToolError((r or {}).get("error") or "실패")
        return {k: v for k, v in r.items() if k != "ok"}

    def gxw_photo(self, a):
        import docshots
        import tutor
        from mcp_server import ToolError
        self._need_project()
        api = self.api
        if a.get("use"):
            ims = getattr(api, "_photo", None)
            if not ims or not 1 <= int(a["use"]) <= len(ims):
                raise ToolError("먼저 use 없이 불러 사진을 찍으세요")
            r = api.briefing_info()
            if r.get("job"):
                raise ToolError("브리핑을 만드는 중입니다")
            if str(a.get("slot")) not in docshots.slots(r["doc"]):
                raise ToolError("slot은 이 가운데 하나: " + json.dumps(docshots.slots(r["doc"]), ensure_ascii=False))
            r = self._ok2(api.briefing_pic({"op": "add_now", "slot": a["slot"], "caption": a.get("caption")}))
            it = next(x for x in r["doc"]["parts"]["shots"]["items"] if x["id"] == r["id"])
            folder = api._pics_dir()
            docshots.save_photo(folder, it, ims, 0)
            docshots.use_view(folder, it, int(a["use"]), a["box"] if isinstance(a.get("box"), list) and len(a["box"]) == 4 else (0, 0, 1, 1))
            api._briefing_save(r["doc"])
            return {"added": it["id"], "slot": it["slot"], "caption": it["caption"]}
        lay = tutor.project_layout(api)
        why = docshots.can_shoot(api, lay)
        if why:
            raise ToolError(why)
        if isinstance(a.get("at"), list) and len(a["at"]) == 2:
            x, z = a["at"]
        else:
            d = str(a.get("device") or "").upper()
            p = next((p for p in lay["parts"] if d and d in (p.get("devs") or [])), None)
            if not p:
                raise ToolError(f"장치 {d or '(없음)'}가 달린 설비를 찾지 못했습니다 — at[x, z]로 자리를 주세요")
            x, z = p["x"], p["z"]
        try:
            api._photo = docshots.angles(api, lay, float(x), float(z), max(15, min(80, float(a.get("pitch") or 42))), max(-12, min(8, int(a.get("zoom") or 0))))
        except Exception as e:  # noqa: BLE001
            raise ToolError(str(e)) from None
        return {"_image": (docshots.sheet(api._photo), "image/jpeg"), "text": "네 방향에서 찍은 사진(1~4번). 문서에 넣으려면 gxw_photo {use: 번호, slot, caption} — 가리거나 작게 나온 것뿐이면 pitch·zoom을 바꿔 다시."}

    def gxw_camera_mouse(self, a):
        from gxw_ladder import fioview
        from mcp_server import ToolError
        api = self.api
        api._agent_hold = time.time() + 600
        kind = a.get("kind") if a.get("kind") in ("rotate", "pan", "zoom") else "rotate"
        lim = lambda v, m: max(-m, min(m, int(v or 0)))       # noqa: E731
        at = a.get("at") if isinstance(a.get("at"), list) and len(a["at"]) == 2 else None
        try:
            fioview.mouse_gesture(kind, lim(a.get("dx"), 600), lim(a.get("dy"), 600), lim(a.get("wheel"), 12), api._fio_pid(), at)
            time.sleep(0.35)
            g = fioview.grab(int(a.get("width") or 1024), api._fio_pid(), 80)
        except fioview.ViewError as e:
            raise ToolError(str(e)) from None
        return {"_image": (g["data"], g["mime"]), "text": f"카메라 {kind} dx {lim(a.get('dx'), 600)} dy {lim(a.get('dy'), 600)} 휠 {lim(a.get('wheel'), 12)} 뒤의 화면 {g['w']}×{g['h']}"}

    def gxw_ladder_opt(self, a):
        self._need_project()
        api = self.api
        if a.get("try") is not None:
            r = self._ok2(api.opt_try(bool(a["try"])))
            return {"trying": r["trying"], "steps": r["project"].get("step_total")}
        end = time.time() + 120
        while time.time() < end:
            r = self._ok2(api.opt_info())
            if r["state"] != "running":
                return {k: r[k] for k in ("state", "result", "error", "trying")}
            time.sleep(1.0)
        return {"state": "running"}

    def gxw_user_images(self, a):
        from mcp_server import ToolError
        imgs = getattr(self.api, "_user_imgs", None) or []
        if not imgs:
            return "이번 요청에 사용자가 붙인 그림은 없다 — 그림 없이 진행할 것(공장 화면은 gxw_screenshot)."      # 오류가 아니다(예전엔 빨간 '도구가 거절'로 떴다)
        n = max(1, min(len(imgs), int(a.get("n") or 1)))
        return {"_image": imgs[n - 1], "text": f"사용자가 붙인 그림 {n}/{len(imgs)}"}

    def gxw_align(self, a):
        self._need_project()
        api = self.api
        api._agent_hold = time.time() + 600
        plan = self._ok2(api.align_plan())
        if not a.get("apply"):
            return {"issues": [{k: it[k] for k in ("id", "kind", "title", "why", "at", "fixable", "note")} | {"moves": len(it["moves"])} for it in plan["issues"]],
                    "note": "벨트 사이 0.125 m는 기본 장면에도 있는 보통 간격이라 세지 않는다. apply=true로 옮긴 뒤 gxw_fio_refresh"}
        r = self._ok2(api.align_apply(a.get("ids") or None, bool(a.get("test"))))
        return {**r, "next": "gxw_fio_refresh로 Factory IO를 다시 열고(test면 path를 주어) gxw_views로 볼 것"}

    def gxw_fit_part(self, a):
        import align
        from mcp_server import ToolError
        self._need_project()
        lay = self._lay()

        def find(dev):
            d = str(dev or "").upper()
            return next((q["i"] for q in lay["parts"] if any(t.get("device") == d for t in q["tags"])), None) if d else None
        i = int(a["part"]) if a.get("part") is not None else find(a.get("device"))
        if i is None or not 0 <= i < len(lay["parts"]):
            raise ToolError("맞출 설비를 device나 part로 고를 것")
        r = align.fit(lay, i, find(a.get("sensor")), float(a.get("lead") or align.PUSH_LEAD))
        if r is None:
            raise ToolError(f"{lay['parts'][i]['prefab']}의 기준 자리는 모릅니다(아는 것: {', '.join(align.REF)}) — gxw_stock_scene으로 기본 장면의 같은 설비와 비교할 것")
        if not a.get("apply") or not r.get("move"):
            return r
        self.api._agent_hold = time.time() + 600
        m = move_parts(self._scene(), [r["move"]])
        self.api._part_cache = self.api._qa_cache = None
        return {**r, "moved": m, "next": "gxw_fio_refresh로 Factory IO를 다시 열 것"}

    def gxw_routine(self, a):
        from mcp_server import ToolError
        self._need_project()
        api = self.api
        info = self._ok2(api.equip_info())
        if not a.get("opts"):
            return {"routines": [{k: r[k] for k in ("part", "key", "name", "prefab", "kind_ko", "why", "outs", "ins", "opts", "saved", "text")} | {"sensors_near": r["sens"][:12]} for r in info["routines"]]}
        key = a.get("key")
        if not key and a.get("device"):
            d = str(a["device"]).upper()
            key = next((r["key"] for r in info["routines"] if any(o["dev"] == d for o in r["outs"] + r["ins"])), None)
        if not key:
            raise ToolError("루틴을 넣을 설비를 key나 device로 고를 것(인자 없이 부르면 목록)")
        api._agent_hold = time.time() + 600
        return self._ok2(api.equip_routine_set(key, a["opts"]))

    def gxw_sort_rules(self, a):
        self._need_project()
        api = self.api
        if not a.get("cfg"):
            info = self._ok2(api.equip_info())
            return {"sorts": info["sorts"], "lines": info["lines"], "value_sensors": info["nums"]}
        api._agent_hold = time.time() + 600
        return self._ok2(api.equip_sort_set(int(a.get("s") or 0), a["cfg"]))

    def gxw_fio_speed(self, a):
        from gxw_ladder import fioview
        api = self.api
        out = {}
        if a.get("apply") or a.get("value") is not None:
            # 배속은 사용자가 정한다 — AI가 스스로 바꾸지 않는다(2026-12-01, 사용자: "4배속으로 하면 래더 속도랑 달라져서 1배속으로 하기로 했잖아" —
            # 앱 AI가 '배속 단추가 꺼져 있으면 켠다'는 지침대로 두 번이나 4배속으로 올렸다). 사용자가 그 배속을 직접 말했을 때만 user_said로.
            if not str(a.get("user_said") or "").strip():
                raise ValueError("배속(value·apply)은 사용자가 시킬 때만 바꾼다 — 지금 배속을 그대로 두고 타이밍은 래더(time_factor·사건 조건)로 맞출 것. "
                                 "사용자가 배속을 정해 달라고 했으면 그 말을 user_said에 그대로 적어 다시 부를 것")
            out["apply"] = api.fio_speed(a.get("value"), bool(a.get("apply", True)))
        vals = []
        end = time.time() + max(0.5, min(30.0, float(a.get("samples") or 5)))
        while time.time() < end:
            v = api._fio_time_scale()
            if v is not None:
                vals.append(v)
            time.sleep(0.5)
        try:
            applied = fioview.speed_applied(api._fio_pid())
        except Exception as e:  # noqa: BLE001
            applied = f"못 읽음: {e}"
        info = {}
        try:
            info = api.fio_view_info() or {}
        except Exception:  # noqa: BLE001
            pass
        out.update(setting=api._settings.get().get("fio_speed", 4), time_scale_avg=round(sum(vals) / len(vals), 2) if vals else None,
                   time_scale_min=min(vals) if vals else None, time_scale_max=max(vals) if vals else None, speed_button_on=applied,
                   fio_window={k: info.get(k) for k in ("w", "h", "fps", "found", "iconic") if k in info},
                   note="Time Scale 태그는 Factory IO가 실제로 도는 빠르기다 — 배속 단추가 켜져 있는데 설정보다 낮으면 PC(그래픽)가 그 배속을 못 따라가는 것")
        return out

    def gxw_flow_rebuild(self, a):
        """바뀐 배치에서 흐름을 처음부터(Api.design_rebuild)"""
        import flowrules
        from mcp_server import ToolError
        self._need_project()
        r = self.api.design_rebuild()
        if not r.get("ok"):
            raise ToolError(r.get("error") or "흐름을 다시 잡지 못했습니다")
        scene, spec = self.api._design()
        m = flowrules.unit_map(spec or {}, self._lay())
        return {"done": r.get("did") or [], "units": [{"name": u["name"], "kind": u["kind"], "status": u["status"], "issue": u["issue"]} for u in m["units"]],
                "next": "gxw_units로 unused·fix·ai인 설비를 할 일대로 잇고 → gxw_start로 처음부터 돌려 확인(문제가 보이면 그 자리부터 고침)"}

    def gxw_units(self, a):
        """설비·센서마다 할 일(flowrules.unit_map) / name + apply면 그 설비 하나를 표준대로"""
        import flowrules
        from mcp_server import ToolError
        self._need_project()
        scene, spec = self.api._design()
        if not scene:
            raise ToolError(spec)
        lay = self._lay()
        out = {}
        if a.get("apply"):
            if not a.get("name"):
                raise ToolError("어느 설비를 이을지 name을 주세요(gxw_units의 units[].name)")
            r = self.api.design_unit_apply(a["name"])
            if not r.get("ok"):
                raise ToolError(r.get("error") or "잇지 못했습니다")
            out["done"] = r.get("did") or []
            scene, spec = self.api._design()
        m = flowrules.unit_map(spec, lay)
        units = m["units"] if not a.get("name") else [u for u in m["units"] if u["name"] == a["name"]]
        out["units"] = units
        if a.get("sensors") or a.get("name"):
            out["sensors"] = m["sensors"] if not a.get("name") else [s for s in m["sensors"] if s["unit"] == a["name"]]
        else:
            out["sensors_note"] = f"센서 {len(m['sensors'])}개 — sensors: true로 센서마다(벨트 · 설비 · 서는 자리) 본다"
        return out

    def gxw_unit_setup(self, a):
        """설비의 목적대로 한 번에(flowrules.unit_setup) — 미리 보기 / apply"""
        import flowrules
        from mcp_server import ToolError
        self._need_project()
        scene, spec = self.api._design()
        if not scene:
            raise ToolError(spec)
        lay = self._lay()
        out = {"stations": [s["name"] for s in flowrules.stations(lay)],
               "transfers": [{"name": t["name"], "pick": t["pick"]["place"], "clamp": t["pick"]["clamp"], "drop": t["drop"]["place"], "carrier": t["drop"]["carrier"]} for t in flowrules.transfers(lay)]}
        if a.get("apply"):
            r = self.api.design_units_apply()
            if not r.get("ok"):
                raise ToolError(r.get("error") or "맞추지 못했습니다")
            out["done"] = r.get("did") or [r.get("note")]
        else:
            out["would_do"] = flowrules.unit_setup(spec, lay, float(self.api._settings.get().get("fio_speed", 4) or 1))[1] or ["바꿀 것 없음"]
        return out

    def gxw_crane(self, a):
        """스태커 크레인의 표준 넣기·꺼내기 순서 · 지금 줄과 견주기 / apply면 크레인 동작 단계를 표준으로(flowrules.crane_standard · crane_check · crane_restep)"""
        import flowrules
        import stacker
        from mcp_server import ToolError
        self._need_project()
        scene, spec = self.api._design()
        if not scene:
            raise ToolError(spec)
        out = {}
        if a.get("apply"):
            if not a.get("name"):
                raise ToolError("어느 크레인인지 name을 주세요(gxw_crane의 cranes[].name)")
            r = self.api.design_crane_apply(a["name"])
            if not r.get("ok"):
                raise ToolError(r.get("error") or "바꾸지 못했습니다")
            out["done"] = r.get("did") or [r.get("note")]
            scene, spec = self.api._design()
        if a.get("ship"):
            if not a.get("name"):
                raise ToolError("어느 크레인인지 name을 주세요")
            r = self.api.design_crane_ship_apply(a["name"], a.get("dest") or "")
            if not r.get("ok"):
                raise ToolError(r.get("error") or "바꾸지 못했습니다")
            out["ship_done"] = r.get("did") or []
            scene, spec = self.api._design()
        lay = self._lay()

        def cond(u):
            if not u:
                return ""
            if u.get("type") in ("all", "any"):
                return ("모두: " if u["type"] == "all" else "하나라도: ") + " · ".join(cond(x) for x in u.get("conds") or [])
            if u["type"] == "time":
                return f"{u.get('sec')}초"
            if u["type"] == "cmp":
                return f"{u.get('dev')} {u.get('op')} {u.get('value', u.get('ref'))}"
            return f"{u.get('dev')} {'켜짐' if u['type'] == 'on' else '꺼짐'}"
        rows = []
        for c in stacker.cranes(lay):
            if a.get("name") and c["name"] != a["name"] or not c.get("target"):
                continue
            row = {"name": c["name"], "devices": {k: c.get(k) for k in ("target", "left", "right", "lift", "at_left", "at_middle", "at_right", "moving_x", "moving_z") if c.get(k)}}
            try:
                si = next((i for i, x in enumerate(spec.get("stackers") or []) if str(x.get("target") or "").upper() == str(c["target"]).upper()), None)
                std = flowrules.crane_standard(lay, c["name"], si or 0, flowrules.crane_dock_fork(spec, lay, c["name"]))
                row.update(dock=std["dock"], dock_fork=std["fork"], dock_fork_from=std["fork_from"],
                           standard={k: [{"name": s["name"].split(": ")[-1], "outs": s["outs"], "sets": s["sets"], "until": s["until"], "until_text": cond(s["until"])} for s in std[k]] for k in ("store", "retrieve")},
                           check=flowrules.crane_check(spec, lay, c["name"]))
            except ValueError as e:
                row["error"] = str(e)
            try:
                sh = flowrules.ship_standard(lay, c["name"], a.get("dest") or "")
                row["ship"] = {"path": sh["path"], "steps": [{"name": s["name"].split(": ", 1)[-1], "outs": s["outs"], "until": s["until"], "until_text": cond(s["until"])} for s in sh["steps"]], "notes": sh["notes"]}
            except ValueError as e:
                row["ship"] = {"error": str(e)}
            rows.append(row)
        out["cranes"] = rows
        out["how"] = ("넣기·꺼내기 순서는 standard 그대로다 — 직접 다시 찾지 말 것. check.lines[].issues가 있으면 apply: true로 크레인 동작 단계를 갈아 끼우고 gxw_start로 확인. "
                      "dock_fork_from이 '배치(어림)'이면 처음 한 번 gxw_try로 그 포크가 도크 쪽인지(팔레트가 들리는지) 확인하고, 반대면 설계의 넣기 줄에서 포크를 바꾼 뒤 다시 apply.")
        return out

    def gxw_block_sensors(self, a):
        """구간 센서: 찾기 · 장면에 넣기 · 단계 나누기(blocksense)"""
        from mcp_server import ToolError
        self._need_project()
        r = self.api.design_block_sensors({k: a.get(k) for k in ("apply", "ids", "test", "use") if a.get(k)})
        if not r.get("ok"):
            raise ToolError(r.get("error") or "하지 못했습니다")
        out = {"found": [{k: o.get(k) for k in ("id", "kind", "name", "why", "fixable", "x", "z", "old", "new") if o.get(k) is not None} for o in r.get("found") or []]}
        for k in ("scene", "skipped", "need_reopen", "did", "note"):
            if r.get(k):
                out[k] = r[k]
        out["how"] = ("found가 있으면 apply: true로 장면에 넣고 → gxw_fio_refresh → use: true → gxw_start로 확인. fixable false는 앱이 못 넣는 것(why에 까닭) — 사용자에게 한 줄로 알린다." if not (a.get("apply") or a.get("use"))
                      else "넣었으면 Factory IO를 다시 열고 use: true, 나눴으면 gxw_start로 돌려 두 줄이 더 가까이 붙어 움직이는지 본다.")
        return out
    def gxw_shared(self, a):
        """같은 설비를 쓰는 줄 쌍 · 구역 잠금(flowrules.shared_zones · shared_lock)"""
        import flowrules
        from mcp_server import ToolError
        self._need_project()
        scene, spec = self.api._design()
        if not scene:
            raise ToolError(spec)
        out = {}
        if a.get("unlock"):
            if not a.get("pairs"):
                raise ToolError("어느 쌍의 잠금을 뺄지 pairs: [[a, b], …]를 주세요")
            r = self.api.design_shared_lock(a["pairs"], True)
            if not r.get("ok"):
                raise ToolError(r.get("error") or "빼지 못했습니다")
            out["unlocked"] = r.get("did") or [r.get("note")]
            scene, spec = self.api._design()
        if a.get("refine"):
            r = self.api.design_shared_lock(a.get("pairs") or None, "refine")
            if not r.get("ok"):
                raise ToolError(r.get("error") or "바꾸지 못했습니다")
            out["refined"] = r.get("did") or [r.get("note")]
            scene, spec = self.api._design()
        if a.get("apply"):
            r = self.api.design_shared_lock(a.get("pairs") or None)
            if not r.get("ok"):
                raise ToolError(r.get("error") or "넣지 못했습니다")
            out["done"] = r.get("did") or [r.get("note")]
            scene, spec = self.api._design()
        zs = flowrules.shared_zones(spec, self._lay())
        show = [z for z in zs if a.get("all") or z["status"] not in ("ok", "half") or z["alias"]]
        out["pairs"] = [{"a": z["a"], "a_name": z["a_name"], "a_zone": f"{z['za'][0]}~{z['za'][1]}/{z['na']}단계", "b": z["b"], "b_name": z["b_name"], "b_zone": f"{z['zb'][0]}~{z['zb'][1]}/{z['nb']}단계",
                         "parts": z["parts"], "way": z["way"], "blocks": z["blocks"], "status": z["status"], "risk": z["risk"], "a_refs_b": z["a_refs_b"], "b_refs_a": z["b_refs_a"],
                         **({"alias": "a의 시작 센서가 b의 길 위" if z["alias"] == ["a"] else "b의 시작 센서가 a의 길 위" if z["alias"] == ["b"] else "서로의 시작 센서가 상대의 길 위"} if z["alias"] else {})} for z in show]
        out["summary"] = {k: sum(1 for z in zs if z["status"] == k) for k in ("open", "partial", "locked", "ok", "half")}
        out["how"] = ("open + risk high = 동시에 들어가 부딪칠 수 있는 곳 — apply: true로 구역 잠금. half = 한쪽 줄만 상대를 본다: 안 보는 쪽이 상대의 구역에 끼어들 수 있는지 보고 필요하면 그 줄에 조건을 더한다. "
                      "alias가 있으면 그 줄은 상대의 팔레트로 헛 시작한다 — 시작 조건에 '상대가 구역 밖'을 걸어야 한다(apply가 넣는다).")
        return out

    def gxw_route(self, a):
        """설비에서 설비로 옮기는 표준 단계(flowrules.route_steps) — 배치에서 맞닿은 컨베이어·턴테이블을 따라"""
        import collections

        import flowrules
        import matflow
        from mcp_server import ToolError
        self._need_project()
        lay = self._lay()
        P = lay.get("parts") or []
        carr = lambda p: p.get("kind") == "conveyor" or "Turntable" in str(p.get("prefab") or "") or p.get("prefab") == "Remover"      # noqa: E731

        def find(nm):
            n = str(nm or "").strip().lower()
            hit = [p for p in P if carr(p) and any(str(t.get("name") or "").lower().split(" | ")[0] == n or str(t.get("name") or "").lower() == n for t in p.get("tags") or [])]
            hit = hit or [p for p in P if carr(p) and any(n and n in str(t.get("name") or "").lower() for t in p.get("tags") or [])]
            if not hit:
                raise ToolError(f"'{nm}'이라는 컨베이어·턴테이블·Remover를 찾지 못했습니다 — gxw_layout의 이름을 쓰세요")
            return hit[0]
        adj = matflow.carrier_graph(lay)
        stops = [find(a.get("from"))] + [find(v) for v in a.get("via") or []] + [find(a.get("to"))]
        end = stops[-1] if stops[-1].get("prefab") == "Remover" else None
        if end is not None:                                  # Remover = 그 곁(1.6 m)의 컨베이어까지 간 뒤 내보내기
            near = sorted((p for p in P if p.get("kind") == "conveyor" and str(p["i"]) in adj), key=lambda p: (p["x"] - end["x"]) ** 2 + (p["z"] - end["z"]) ** 2)
            if not near:
                raise ToolError("그 Remover 곁에 컨베이어가 없습니다")
            stops[-1] = near[0]
        ids = [stops[0]["i"]]
        for b in stops[1:]:
            prev, dq = {ids[-1]: None}, collections.deque([ids[-1]])
            while dq:
                i = dq.popleft()
                if i == b["i"]:
                    break
                for j in adj.get(str(i), []):
                    if j not in prev and (j == b["i"] or any(str(t.get("device") or "").upper().startswith("Y") for t in P[j].get("tags") or [])) and j not in ids[:-1]:
                        prev[j] = i
                        dq.append(j)
            if b["i"] not in prev:
                raise ToolError(f"'{flowrules._pname(P[ids[-1]])}'에서 '{flowrules._pname(b)}'까지 맞닿아 이어진 컨베이어·턴테이블이 없습니다 — 설비가 떨어져 있습니다(무엇을 놓아야 하는지 사용자에게 알릴 것)")
            seg, i = [], b["i"]
            while i is not None:
                seg.append(i)
                i = prev[i]
            ids += seg[::-1][1:]
        r = flowrules.route_steps(lay, ids, str(a.get("label") or ""), end)
        return {**r, "how": "steps를 그 줄의 알맞은 자리에 gxw_design_apply로 넣는다(다른 줄과 같은 턴테이블을 쓰면 시작 조건에 '그 줄 0단계'를 걸 것). notes의 것은 gxw_start로 돌려 보며 확인."}

    def gxw_station(self, a):
        """조립 스테이션 목록·점검 / apply면 표준 조립 줄로 바꾸기(flowrules.apply_station)"""
        import flowrules
        from mcp_server import ToolError
        self._need_project()
        scene, spec = self.api._design()
        if not scene:
            raise ToolError(spec)
        out = {}
        if a.get("apply"):
            r = self.api.design_station_apply(a.get("name") or None)
            if not r.get("ok"):
                raise ToolError(r.get("error") or "바꾸지 못했습니다")
            out["done"] = r.get("did") or [r.get("note")]
            scene, spec = self.api._design()
        lay = self._lay()
        out["stations"] = [{"name": s["name"], "devices": {k: s[k] for k in ("z", "x", "grab", "det", "mz", "mx", "leave")}, "recv": s["recv"], "pick": s["pick"],
                            "standard": [x["name"] for x in flowrules.station_line(s)["steps"]]} for s in flowrules.stations(lay)]
        out["issues"] = [i["text"] for i in flowrules.station_issues(spec, lay)] or ["모든 조립 스테이션이 기본 순서를 지킴"]
        return out

    def gxw_continuity(self, a):
        """끊김 점검(flowrules) + 지금 서 있는 줄의 이유 판정 + (fix면) AI 없이 고치기"""
        import flowrules
        from mcp_server import ToolError
        self._need_project()
        scene, spec = self.api._design()
        if not scene:
            raise ToolError(spec)
        out = {}
        if a.get("fix"):
            self._need_level("control") if hasattr(self, "_need_level") else None
            r = self.api.design_continuous_apply()
            if not r.get("ok"):
                raise ToolError(r.get("error") or "고치지 못했습니다")
            out["fixed"] = r.get("did") or [r.get("note") or "고칠 것 없음"]
            scene, spec = self.api._design()
        c = flowrules.check(spec, self._lay())
        out["design"] = [i["text"] for i in c["issues"]] or ["설계에서 이유 없이 서는 곳은 찾지 못함"]
        live = []
        try:
            st = self.api.qa_state()
            stall = float(a.get("stall") or 10)
            for l in st.get("lines") or [] if st.get("run") and st.get("m0") else []:
                w = l.get("wait") or {}
                if not (1 <= l.get("k", 0) <= l.get("n", 0)) or w.get("type") == "time" or l.get("secs", 0) < stall:
                    continue
                outs = l.get("outs") or []
                dev = str(w.get("dev") or "").upper()
                if w.get("type") == "cmp" and re.match(r"^D(2\d\d|3\d\d|4\d\d|5\d\d|6\d\d|7\d\d)$", dev):
                    why, kind = "다른 줄(구간)이 비기를 기다림 — 병목. 그 줄이 오래 안 비면 그 줄을 고칠 것", "bottleneck"
                elif not outs or not any(o.get("on") for o in outs):
                    why, kind = "이 단계는 부품을 옮길 설비를 켜지 않았다(꺼짐) — 이유 없이 서 있다. outs에 그 구간 컨베이어를 넣거나 cont_outs로", "idle"
                else:
                    why, kind = f"설비 신호 {w.get('name') or ''} {dev}를 기다림 — 공정일 수 있다. 부품이 그 센서에 못 닿고 있으면 고장(화면·gxw_lost로 확인)", "process"
                live.append({"line": l.get("name"), "step": f"{l['k']}/{l['n']} {l.get('step', '')}", "secs": int(l.get("secs", 0)), "kind": kind, "why": why})
        except Exception:  # noqa: BLE001
            pass
        out["live"] = live or ["지금 이유 없이 오래 서 있는 줄 없음(또는 공장이 안 돎)"]
        nxt = []
        if c["stops"] or not spec.get("feed_cont"):
            nxt.append("gxw_continuity fix: true")
        if any(i["kind"] == "long" for i in c["issues"]):
            nxt.append("긴 줄은 gxw_split_line으로 설비·구역마다 나눔")
        if any(isinstance(x, dict) and x["kind"] == "idle" for x in live):
            nxt.append("idle 줄: 그 단계의 outs/until을 gxw_design_apply로 고친 뒤 gxw_start")
        out["next"] = nxt or ["끊김 없음 — gxw_watch로 끝까지 간 횟수가 느는지 확인"]
        return out

    def gxw_split_line(self, a):
        import flowauto
        from mcp_server import ToolError
        self._need_project()
        scene, spec = self.api._design()
        if not scene:
            raise ToolError(spec)
        try:
            new, notes = flowauto.split_line(spec, int(a.get("line") or 0), a.get("at") or [], a.get("names"))
        except ValueError as e:
            raise ToolError(str(e)) from None
        r = self.gxw_design_apply({"ops": [{"op": "set", "path": "steps", "value": new["steps"]}, {"op": "set", "path": "end", "value": new.get("end") or ""},
                                           {"op": "set", "path": "lines", "value": new["lines"]}], "note": "줄을 구간으로 나눔"})
        return dict(r, lines=[l.get("name") for l in new["lines"]], notes=notes)

    def gxw_fio_button(self, a):
        """Factory IO의 Reset(↺) 또는 ■ → ▶ 단추만 누른다 — PLC 메모리·단계는 건드리지 않는다"""
        self._need_project()
        api = self.api
        try:
            pid = api._fio_pid()
        except Exception:  # noqa: BLE001
            pid = None
        # 단추 한 번 → 화면으로 확인 → 안 됐으면 그때만 장면 다시 열기 한 번(Api._fio_scene_reset — gxw_start와 같은 판정).
        # 45초 안에 확인된 리셋이 있었으면 다시 안 누름(skipped) — force: true면 그래도 누른다(일부러 다른 단추를 고를 때).
        r = api._fio_scene_reset(pid, "reset" if str(a.get("button") or "reset") == "reset" else "stop_run", force=bool(a.get("force")))
        api._last_reset = {"at": time.time(), "ok": bool(r.get("ok")), "by": r.get("by") or "", "why": r.get("why") or ""}
        if r.get("ok") and getattr(api, "_tracker", None):
            api._tracker.reset(quiet=3.0)
        if r.get("ok"):
            api._blocked = None                               # 확인된 리셋일 때만 막힘을 푼다
            try:
                api._meaningless_reset(ok=True)               # 멈춤·걸림 시계도 처음부터 + 잠깐 판정 쉼
            except Exception:  # noqa: BLE001
                pass
        out = {"ok": bool(r.get("ok")), "button": a.get("button") or "reset", "by": r.get("by"), "tries": r.get("tries") or []}
        if not r.get("ok"):
            out["why"] = r.get("why") or "누르지 못했다"
            out["scene_not_reset"] = "Factory IO 장면이 처음 상태로 돌아가지 않았다 — 막힌 물건이 그대로다. 이 상태로 시험하지 말 것."
        else:
            out["next"] = "장면만 처음으로 돌아갔다 — PLC의 단계·메모리는 그대로다. 래더가 물건을 기다리는 단계에 있으면 그대로 이어지고, 어긋났으면 gxw_start로 처음부터."
        return out

    def gxw_assess(self, a):
        """지금 공장이 시험할 만한가 — 신호(걸림·쌓임·선 단계·막힘) + 화면(두 장 사이 움직임) → 판정. act면 나쁠 때 확인되는 리셋으로 처음부터"""
        self._need_project()
        api = self.api
        r = api.assess(look=a.get("look", True) is not False)
        out = dict(r)
        out.pop("key", None)
        if a.get("act") and r["verdict"] in api.BAD_VERDICTS:
            s = api.restart_verified()
            out["restarted"] = s
            if isinstance(s, dict) and s.get("scene_not_reset"):
                out["next"] = "확인되는 리셋(Reset 두 번 → ■ → ▶ → 장면 다시 열기)이 모두 안 됐다 — 시험하지 말고 사용자에게 Factory IO에서 ■ → ▶를 한 줄로 부탁할 것"
            else:
                out["next"] = "처음부터 다시 돌렸다(장면 확인됨) — 막혔던 원인을 고쳤는지 gxw_watch {expect}로 그 구간의 사건을 확인할 것. 원인을 안 고쳤으면 또 막힌다"
        elif a.get("act"):
            out["restarted"] = None
        return out

    def gxw_start(self, a):
        self._need_project()
        api = self.api
        api.plc_force(None, None, False)
        out = {}
        if a.get("from_beginning", True):
            r = api.qa_restart()
            out["reset"] = r.get("reset") if r.get("ok") else r.get("error")
            if r.get("button"):
                out["reset_by"] = {"reset": "Factory IO의 Reset(↺) 단추를 눌렀다", "stop-run": "Factory IO의 정지(■) → 실행(▶) 단추를 눌렀다"}.get(r["button"], r["button"])
            if r.get("ok") and r.get("reset") and not r.get("reset_error"):
                api._blocked = None                           # 깨끗한 공장 — 막힘 표시를 푼다
                try:
                    api._meaningless_reset(ok=True)           # 멈춤·걸림 시계도 처음부터 + 잠깐 판정 쉼(리셋 전후 단계 값이 같아도 '서 있음'이 안 되게)
                except Exception:  # noqa: BLE001
                    pass
            if r.get("reset_error"):
                out["scene_not_reset"] = ("Factory IO 장면을 처음 상태로 되돌리지 **못했다**: " + str(r["reset_error"]) + " — 막힌 부품이 그대로 남아 있다. "
                                          "이 상태로 시험하지 말 것: 사용자에게 Factory IO에서 정지(■) 뒤 실행(▶)을 눌러 달라고 한 줄로 보고하고 끝낸다.")
            if r.get("memory_cleared"):
                out["memory_cleared"] = ("장면을 처음 상태로 되돌리고 PLC의 모든 장치를 0으로 비웠다(래더를 그대로 돌리는 프로젝트 — 강제는 그대로). "
                                         "래더가 요구하는 시작 신호(가동 단추 · 자동 생산 같은 명령 값)를 지금 다시 줄 것.")
            time.sleep(2.0)
        api.plc_run(True)
        time.sleep(0.5)
        r = api.qa_press_start()
        out["start_button"] = "눌렀음" if r.get("ok") else r.get("error")
        # 래더의 시작 신호(가동 단추 · 자동 생산 같은 명령 값) — 한 번 알려 주면 앱이 프로젝트마다 기억해 다음부터 스스로 준다
        # (사용자: "길막히거나 공정테스트가 불가한 상황이 되면 알아서 factory io재시작 버튼도 알아서 누르게" — 다시 시작한 뒤 공장이 서 있지 않게)
        sig = self._start_signals(a.get("signals"))
        # 운전 신호는 래더에서 찾아 HMI·SCADA 단추 길로 준다(사용자 2026-12-01: "래더상에서 공장을 돌리는 신호를 주는 게 뭔지 보고 HMI·SCADA 버튼을 활성화하는 식으로") —
        # 운전 유지(자기유지) · 자동 생산 비트가 꺼져 있으면 그 단추를 누르고 켜졌는지 확인. 저장 신호는 표로 못 켤 때만(같은 장치의 단추 길로).
        try:
            rs = api.run_signals(auto=True, saved=sig)
        except Exception as e:  # noqa: BLE001
            rs = {"ok": False, "error": str(e)}
        if rs.get("ok"):
            given = [f"{p['button']} → {p['bit']}" for p in rs.get("pressed") or []] + list(rs.get("saved_signals") or [])
            if given:
                out["signals"] = given
                out.pop("memory_cleared", None)
            out["run_signals"] = [ln for ln, r in zip(rs.get("text") or [], rs.get("table") or []) if r.get("auto")] or (rs.get("text") or [])[:4]
            if rs.get("still_off"):
                out["run_signals_off"] = [f"{s.get('name') or s['bit']}({s['bit']}) 꺼짐 — " + "; ".join(s.get("why") or []) for s in rs["still_off"]]
            if rs.get("skipped"):
                out["run_signals_skipped"] = [f"{s['bit']}: {s['why']}" for s in rs["skipped"] if s.get("why") != "이미 켜짐"]
            if rs.get("note"):
                out["run_signals_note"] = rs["note"]
        else:
            out.setdefault("signal_errors", []).append(str(rs.get("error")))
        if out.get("memory_cleared") and not out.get("signals"):
            out["memory_cleared"] += (" 래더에서 운전 신호를 찾지 못했다 — gxw_run_signals로 보거나, 시작 신호를 gxw_start {signals: [{device, value, pulse?(초)}]}로 한 번 주면 "
                                      "앱이 기억해 다음 gxw_start부터 스스로 준다.")
        time.sleep(1.0)
        out["state"] = self.gxw_flow_state({})
        return out

    def gxw_run_signals(self, a):
        from mcp_server import LEVELS, ToolError
        self._need_project()
        api = self.api
        act = bool(a.get("press")) or bool(a.get("auto"))
        if act:
            mcp = getattr(api, "_mcp", None)
            lvl = getattr(mcp, "level", "control") if mcp is not None else "control"
            if LEVELS.index(lvl if lvl in LEVELS else "off") < LEVELS.index("control"):
                raise ToolError("운전 신호를 누르려면 조작 수준이 필요하다 — 보기만 하려면 press·auto 없이 부를 것")
        r = api.run_signals(press=a.get("press") or None, auto=bool(a.get("auto")))
        if not r.get("ok"):
            raise ToolError(r.get("error") or "실패")
        out = {k: r[k] for k in ("running", "text", "pressed", "skipped", "still_off", "note") if k in r}
        out["table"] = [{"bit": x["bit"], "name": x.get("name"), "kind": x["kind_ko"], "on": x["on"],
                         "inputs": [{"dev": i["dev"], "when": i["text"], "now": i.get("now"),
                                     **({"button": f"{i['widget'].get('panel', '').upper()} '{i['widget'].get('label')}' ({i['widget'].get('page')})"} if i.get("widget") else {})}
                                    for i in x["inputs"]],
                         "stops": [{"when": s["text"], "active": s["active"]} for s in x["stops"]],
                         **({"why_off": x["why_off"]} if not x["on"] else {})} for x in r.get("table") or []]
        if not act:
            off = [x for x in r.get("table") or [] if x.get("auto") and not x["on"]]
            out["next"] = ("운전 유지·자동 생산 가운데 꺼진 것이 있다 — 끊는 조건이 걸려 있지 않으면 gxw_run_signals {auto: true}로 그 HMI 단추를 눌러 켤 것(리셋으로 해결되지 않는다)"
                           if off else "운전 신호는 모두 켜져 있다 — 공장이 안 돌면 원인은 다른 곳(gxw_assess · gxw_program find)")
        return out

    def _start_signals(self, new=None) -> list:
        """이 프로젝트의 시작 신호 — new를 주면 저장(data/start_signals.json), 안 주면 저장된 것"""
        import json as _json
        import app as _app
        api = self.api
        f = _app.DATA / "start_signals.json"
        key = str(getattr(api._loaded, "path", "") or "").lower()
        try:
            allsig = _json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            allsig = {}
        if isinstance(new, list):
            clean = []
            for s in new[:8]:
                if isinstance(s, dict) and s.get("device"):
                    v = s.get("value", 1)
                    one = {"device": str(s["device"]).upper(), "value": int(v) if not isinstance(v, bool) else int(v)}
                    if s.get("pulse"):
                        one["pulse"] = max(0.2, min(5.0, float(s["pulse"])))
                    clean.append(one)
            allsig[key] = clean
            try:
                f.write_text(_json.dumps(allsig, ensure_ascii=False), encoding="utf-8")
            except OSError:
                pass
        if key not in allsig:                                # 세이브를 불러오면 같은 래더가 다른 폴더(data/projects · 다른 PC)에서 열린다 → 파일 이름이 같은 것
            name = key.replace("/", "\\").rsplit("\\", 1)[-1]
            key = next((k for k in reversed(list(allsig)) if name and k.replace("/", "\\").rsplit("\\", 1)[-1] == name), key)
        return list(allsig.get(key) or [])

    def gxw_repeat(self, a):
        import io
        from PIL import Image, ImageDraw
        from mcp_server import ToolError
        self._need_project()
        u = a.get("until") or {}
        if not u.get("device"):
            raise ToolError("until{device, value}를 줄 것")
        dev, val = str(u["device"]).upper(), int(u.get("value", 1))
        runs = max(1, min(6, int(a.get("runs") or 3)))
        wait = max(5.0, min(180.0, float(a.get("wait") or 120)))
        rows, tiles = [], []
        for k in range(runs):
            self.gxw_start({})
            t0, got, dead, chk = time.time(), None, "", time.time() + 10
            while time.time() - t0 < wait:
                if self._read([dev]).get(dev) == val:
                    got = round(time.time() - t0, 1)
                    break
                if time.time() >= chk:                         # 가망이 없으면 이 번은 끝낸다(남은 시간을 다 기다리지 않는다)
                    chk = time.time() + 2
                    dead = self._hopeless(self.api.qa_state(), 15.0, dev)
                    if dead:
                        break
                time.sleep(0.05)
            rows.append({"run": k + 1, "ok": got is not None, "sec": got, **({"hopeless": dead} if dead else {})})
            if dead and k >= 1 and rows[-2].get("hopeless"):   # 두 번 잇달아 같은 꼴 — 더 되풀이해 봐야 같다
                rows.append({"stopped": f"{k + 1}번 만에 그만둠 — {runs - k - 1}번은 돌리지 않았다", "next": self.HOPELESS_NEXT})
                break
            if a.get("shots") and a.get("camera") is not None:
                shot = self.gxw_screenshot({"camera": a["camera"]})
                im = Image.open(io.BytesIO(shot["_image"][0])).convert("RGB")
                im = im.resize((640, int(im.size[1] * 640 / im.size[0])))
                ImageDraw.Draw(im).text((6, 6), f"run {k + 1}: {'OK ' + str(got) + 's' if got is not None else 'FAIL'}", fill=(255, 255, 0))
                tiles.append(im)
        res = {"device": dev, "value": val, "ok": sum(bool(r.get("ok")) for r in rows), "runs": runs, "detail": rows}
        if tiles:
            cols = 2 if len(tiles) > 1 else 1
            w, h = tiles[0].size
            sheet = Image.new("RGB", (w * cols, h * ((len(tiles) + cols - 1) // cols)), "white")
            for i, im in enumerate(tiles):
                sheet.paste(im, ((i % cols) * w, (i // cols) * h))
            buf = io.BytesIO()
            sheet.save(buf, "JPEG", quality=82)
            return {"_image": (buf.getvalue(), "image/jpeg"), "text": json.dumps(res, ensure_ascii=False)}
        return res

    def gxw_watch(self, a):
        from mcp_server import ToolError
        self._need_project()
        api, sec = self.api, max(1.0, min(90.0, float(a.get("seconds") or 30)))
        names = dict(api._rt.mapping.get("names") or {})
        until = None
        if isinstance(a.get("until"), dict) and a["until"].get("device"):
            until = (str(a["until"]["device"]).upper(), int(a["until"].get("value", 1)))
        devs = [str(d).upper() for d in a.get("devices") or []] + ([until[0]] if until else [])
        # 사건 기다리기(사용자: "시간을 정해두지 말고 의도했던 event가 일어나는 것을 기다리고 결과를 보고 즉시 공정, 레더 등을 수정하거나 재시작하게")
        expect = []
        for e in a.get("expect") or []:
            if isinstance(e, dict) and e.get("device"):
                v = e.get("value", 1)
                expect.append({"dev": str(e["device"]).upper(), "op": str(e.get("op") or "=").strip(), "val": int(v) if not isinstance(v, bool) else int(v),
                               "within": max(1.0, min(300.0, float(e.get("within") or 20))), "what": str(e.get("what") or "")[:80]})
        expect = expect[:12]

        def _met(e, v):
            if v is None:
                return False
            v = int(v) if isinstance(v, bool) else v
            return {"=": v == e["val"], "==": v == e["val"], "!=": v != e["val"], "<>": v != e["val"], ">=": v >= e["val"], "<=": v <= e["val"],
                    ">": v > e["val"], "<": v < e["val"]}.get(e["op"], v == e["val"])
        if expect:
            devs += [e["dev"] for e in expect]
            sec = sum(e["within"] for e in expect) + 1
        ei, e_t0, e_log, missed = 0, time.time(), [], None
        t0, last, log = time.time(), self._read(devs), []
        prev = None
        # 문제가 보이면 곧바로 돌아온다(사용자: "공장을 지켜본다는데 대체 저 꼴 나고 있는 걸 왜 가만히 지켜본다는 건데") — 줄이 센서를 기다리며 stall초 넘게 섬 ·
        # 아이템이 멈춤/사라짐 · 헛도는 설비. watch를 시작할 때 이미 서 있던 것은 처음 한 번은 바로 알린다(그것부터 고칠 것).
        def _nm(x):
            return x.get("name", "") if isinstance(x, dict) else str(x or "")
        stall = max(5.0, float(a.get("stall") or 15))
        watch_problems = a.get("until_problem", True)
        # strict = '줄이 센서(켜짐·꺼짐)를 기다리며 선 것'만 문제로 본다 — 길게 돌려 확인할 때. 다른 줄·고장이 풀리기를 기다리는 단계(값 비교)와
        # 가공 중인 아이템의 '멈춤' · 헛도는 설비 어림은 여기서 자주 헛짚는다(2026-11-28: 가공기 안의 아이템과 분류기 구동을 문제로 알려 0~4초 만에 돌아왔다)
        strict = bool(a.get("strict"))
        problem = []
        st, dead, jam, jam_chk = {}, "", "", 0.0
        while time.time() - t0 < sec:
            try:
                st = api.qa_state()                           # 설계가 없는 프로젝트(래더 그대로)는 실패할 수 있다 — expect·장치 변화는 그래도 본다
            except Exception as ex:  # noqa: BLE001
                st = {"ok": False, "error": str(ex)}
            st = st if isinstance(st, dict) else {"ok": False}
            cur = [(l.get("k"), l.get("done")) for l in st.get("lines") or []] if st.get("ok") else []
            if cur != prev:
                for q, l in enumerate(st.get("lines") or []):
                    if prev is None or q >= len(prev) or prev[q] != cur[q]:
                        log.append({"t": round(time.time() - t0, 1), "line": l.get("name"), "k": l.get("k"), "n": l.get("n"), "step": l.get("step"), "done": l.get("done")})
                prev = cur
            if watch_problems and st.get("ok"):
                problem = [f"'{l.get('name')}' {l.get('k')}/{l.get('n')}단계 '{l.get('step', '')}'에서 {int(l.get('secs', 0))}초째 섬 — 기다리는 것: "
                           f"{(l.get('wait') or {}).get('name') or ''} {(l.get('wait') or {}).get('dev') or ''}"
                           for l in st.get("lines") or [] if 1 <= (l.get("k") or 0) <= (l.get("n") or 0)
                           and (l.get("wait") or {}).get("type") not in ((None, "time", "cmp") if strict else (None, "time")) and (l.get("secs") or 0) >= stall]
                if not strict:
                    problem += [f"아이템 {it.get('id')} — {it.get('state')}: {it.get('lost_why') or ''} ({_nm(it.get('at'))} → {_nm(it.get('next'))})"
                                for it in st.get("items") or [] if it.get("state") in ("stopped", "lost")][:6]
                    problem += [f"헛도는 설비: {t.get('text') or t}" for t in (st.get("timing") or [])[:4]]
                if problem:
                    break
            if not a.get("ignore_jam") and time.time() >= jam_chk:          # 컨베이어에 물건이 걸리거나 쌓였다 — expect가 있든 없든 곧바로 돌아온다
                jam_chk = time.time() + 1.0
                jam = self._jam_text()
                if jam:
                    break
            dead = self._hopeless(st, stall, until[0] if until else None)      # until_problem을 꺼도 — 가망이 없으면 돌아온다
            if dead:
                break
            n0 = len(log)
            log += self._changes(0.1 if expect else 0.25, last, names, t0, until, {e["dev"] for e in expect})
            if expect:                                            # 지금 값 또는 방금 지나간 변화(짧은 펄스)로 사건을 차례대로 맞춘다
                seen = [(c["dev"], c["b"]) for c in log[n0:]]
                while ei < len(expect):
                    e = expect[ei]
                    # 지금 값은 바로 읽는다 — _changes는 워드의 작은 변화(0 → 1 등)를 적지 않아 last가 늦을 수 있다
                    if _met(e, self._read([e["dev"]]).get(e["dev"])) or any(d == e["dev"] and _met(e, b) for d, b in seen):
                        e_log.append({"event": e["what"] or f"{e['dev']} {e['op']} {e['val']}", "dev": e["dev"], "name": names.get(e["dev"], ""), "after": round(time.time() - e_t0, 1)})
                        ei, e_t0 = ei + 1, time.time()
                        continue
                    break
                if ei >= len(expect):
                    break
                if time.time() - e_t0 > expect[ei]["within"]:
                    e = expect[ei]
                    api._blocked = {"at": time.time(), "what": e["what"] or f"{e['dev']} {e['op']} {e['val']}"}
                    missed = {"event": e["what"] or f"{e['dev']} {e['op']} {e['val']}", "dev": e["dev"], "name": names.get(e["dev"], ""), "now": self._read([e["dev"]]).get(e["dev"]),
                              "waited": round(time.time() - e_t0, 1), "index": ei + 1, "of": len(expect)}
                    break
            if until and last.get(until[0]) == until[1]:
                break
            if self._note_waiting():                          # 사용자가 방금 피드백을 보냈다 — 더 기다리지 않고 돌아가 읽게 한다
                break
        out = {"seconds": round(time.time() - t0, 1), "events": log[-160:], "reached": bool(until and last.get(until[0]) == until[1]) if until else None}
        if expect:
            out["expected"] = e_log
            out["reached"] = ei >= len(expect)
            if out["reached"]:
                out["next"] = "기다리던 사건이 모두 일어났다 — 더 지켜보지 말고 다음 일(다음 구간의 사건을 기다리거나 보고)로."
            elif missed:
                out["missed"] = missed
                out["next"] = (f"{missed['index']}번째 사건이 {missed['waited']}초 안에 안 일어났다 — **길이 막혔다. 이 공장에서는 더 시험하지 않는다**(막힌 부품 뒤로는 무엇을 해도 안 된다). "
                               "앞 사건까지는 됐으니 그 사이 구간이 원인이다: 필요하면 그 자리를 한 번만 본 뒤(gxw_screenshot · gxw_read_devices) 그 회로를 읽어(설계면 gxw_design_get · 래더면 gxw_program find) 고치고 "
                               "→ **gxw_start로 처음부터 다시 돌린 뒤** 같은 expect로 확인한다. 고칠 것을 아직 모르겠어도 먼저 gxw_start로 깨끗한 공장을 만든다 — "
                               "gxw_start 전에는 지켜보기·시험 도구(gxw_watch · gxw_takt · gxw_transfer_test · gxw_burst until)를 앱이 받지 않는다.")
        if problem:
            out["problem"] = problem
            out["next"] = ("문제가 보여 지켜보기를 멈추고 돌아왔다 — 더 지켜보지 말고 지금 고칠 것: gxw_units·gxw_lost로 그 자리의 설비·센서를 보고 → 설계를 고치고(gxw_design_apply) → gxw_start로 다시 돌려 확인. "
                           "(지켜보기만 필요하면 until_problem: false)")
        if jam:
            rsn = "bunch" if jam.startswith("뭉침") else "jam"
            api._blocked = {"at": time.time(), "what": jam[:160], "reason": rsn}
            out["meaningless"] = {"reason": rsn, "text": jam}
            out["problem"] = (out.get("problem") or []) + [jam]
            out["next"] = ("[앱의 안내 — 시험이 의미 없어짐] " + jam + " — 이 공장에서는 더 시험해도 뜻이 없다. 더 지켜보지 말고 그 컨베이어·센서를 움직이는 회로를 찾아"
                           "(래더 그대로면 gxw_program {find: '그 장치'} · 설계면 gxw_design_get) 원인 하나를 고칠 것(gxw_ladder_edit · gxw_design_apply · 장면 도구) — "
                           "고치면 앱이 공장을 다시 시작한다. 고칠 것이 없으면 gxw_fio_button {button: reset} 또는 gxw_start. 그다음 같은 expect로 확인.")
            if out.get("reached") and expect:
                out["reached"] = False
        if dead and not out.get("reached") and not jam:
            api._blocked = {"at": time.time(), "what": str(dead)[:160]}
            out["hopeless"] = dead
            out["next"] = self.HOPELESS_NEXT
        if self._note_waiting():
            out["cut_short"] = "사용자의 새 피드백이 와서 일찍 돌아왔다(아래) — 읽고 나서 필요하면 다시 지켜볼 것"
        if a.get("stop_plc") and (not until or out["reached"]):
            api.plc_run(False); api._ai_plc_mark("AI가 제품을 그 자리에 세워 두고 손으로 실험하는 중")
            lay = self._lay()
            for p in lay["parts"]:                           # STOP에서는 출력이 마지막 값에 머문다 — 컨베이어를 꺼 둔다
                if re.search(r"Conveyor|Emitter", p.get("prefab") or ""):
                    for t in p["tags"]:
                        if t.get("device") and t["table"] == "outputs":
                            api._rt.plc.force(t["device"], False)
            out["plc"] = "STOP — 컨베이어·Emitter 출력을 강제로 꺼 두었다(gxw_force on=false로 풀거나 gxw_start가 푼다)"
        if not log and not st.get("ok") and not expect:
            raise ToolError(st.get("error") or "상태를 읽지 못했습니다")
        return out

    def gxw_pulse(self, a):
        from mcp_server import ToolError
        self._need_project()
        rt = self.api._rt
        dev = str(a.get("device") or "").upper()
        names = dict(rt.mapping.get("names") or {})
        if NO_PULSE.search(names.get(dev, "")):
            raise ToolError("FACTORY I/O 제어 태그는 여기서 건드리지 않는다(gxw_start를 쓸 것)")
        if not (rt.link and rt.link.connected):
            raise ToolError("Factory IO에 연결돼 있지 않습니다 — gxw_connect 먼저")
        val = a.get("value", True)
        sec = max(0.1, min(15.0, float(a.get("seconds") or 2)))
        last, t0 = self._read(self._inputs()), time.time()
        try:
            rt.plc.force(dev, val)
        except Exception as e:  # noqa: BLE001
            raise ToolError(f"{dev}를 강제하지 못했습니다: {e}") from None
        ch = self._changes(sec, last, names, t0)
        if not a.get("keep"):
            rt.plc.force(dev, False if isinstance(val, bool) else 0)
            time.sleep(0.05)
            rt.plc.unforce(dev) if rt.running else None      # STOP에서는 꺼 둔 채로 둔다(출력이 마지막 값에 머물기 때문)
            ch += self._changes(1.0, last, names, t0)
        return {"device": dev, "name": names.get(dev, ""), "value": val, "held": sec, "kept": bool(a.get("keep")),
                "sensor_changes": ch[:80] or "바뀐 센서가 없다 — 이 설비가 움직이지 않았거나(막힘·고장), 움직여도 센서가 보는 것이 없다"}

    def gxw_scene_link(self, a):
        """이어진 장면 바꾸기 — Api.scene_swap(mode keep: 주소 그대로)"""
        from mcp_server import ToolError
        self._need_project()
        api = self.api
        cur = str(api._rt.mapping.get("scene") or "")
        roots = []
        lp = Path(str(getattr(api._loaded, "path", "") or ""))
        if lp.parent.exists():
            roots += [lp.parent, lp.parent.parent]
        if cur:
            roots.append(Path(cur).parent)
        roots.append(Path.home() / "Documents" / "Factory IO" / "My Scenes")
        cands = []
        for r in roots:
            try:
                for f in list(r.glob("*.factoryio")) + list(r.glob("*/*.factoryio")):
                    if str(f) not in cands:
                        cands.append(str(f))
            except OSError:
                pass
        path = str(a.get("path") or "").strip()
        name = str(a.get("name") or "").strip()
        if not path and name:
            want = name.lower().removesuffix(".factoryio")
            hit = [c for c in cands if Path(c).stem.lower() == want] or [c for c in cands if want in Path(c).stem.lower()]
            if not hit:
                raise ToolError(f"'{name}' 장면 파일을 못 찾았다 — 후보: " + ", ".join(Path(c).name for c in cands[:20]))
            path = hit[0]
        if not path:
            return {"linked": cur, "candidates": cands[:40]}
        if not Path(path).is_file():
            raise ToolError(f"파일이 없다: {path}")
        r = api.scene_swap(path, "keep")
        if not r.get("ok"):
            raise ToolError(r.get("error") or "장면을 바꾸지 못했다")
        return {"linked": path, "old": cur, "result": {k: r.get(k) for k in ("copied", "missing", "added", "pruned") if k in r},
                "next": "배치도·판단이 이제 이 장면을 본다. Factory IO에 같은 장면이 열려 있으면 그대로 진행."}

    def gxw_try(self, a):
        from mcp_server import ToolError
        self._need_project()
        api, rt = self.api, self.api._rt
        if not (rt.link and rt.link.connected):
            raise ToolError("Factory IO에 연결돼 있지 않습니다 — gxw_connect 먼저")
        names = dict(rt.mapping.get("names") or {})
        steps = a.get("steps") or []
        if not steps or len(steps) > 24:
            raise ToolError("steps는 1~24개")
        api.plc_run(False); api._ai_plc_mark("AI가 설비를 하나씩 켜 보며 되돌림 신호를 확인하는 시험 중")
        time.sleep(0.2)
        touched, out, t0 = [], [], time.time()
        last = self._read(self._inputs())
        stopped = None
        for n, st in enumerate(steps):
            dev = str(st.get("device") or "").upper()
            if not dev or NO_PULSE.search(names.get(dev, "")):
                raise ToolError(f"{n}번째 차례: device가 없거나 FACTORY I/O 제어 태그다")
            val = st.get("value", True)
            sec = max(0.1, min(10.0, float(st.get("seconds") or 1)))
            try:
                rt.plc.force(dev, val)
            except Exception as e:  # noqa: BLE001
                raise ToolError(f"{dev}를 강제하지 못했습니다: {e}") from None
            if dev not in touched:
                touched.append(dev)
            ch = self._changes(sec, last, names, t0)
            row = {"step": n, "device": dev, "name": names.get(dev, ""), "value": val, "sensors": squash(ch) or "바뀐 센서 없음"}
            exp = str(st.get("expect") or "").upper()
            if exp:
                row["expect"] = exp
                row["got"] = any(c["dev"] == exp for c in ch)
            out.append(row)
            if exp and not row["got"]:
                stopped = f"{n}번째 차례({dev} {names.get(dev, '')} = {val})에서 기대한 {exp} {names.get(exp, '')}가 바뀌지 않아 멈췄다"
                break
        res = {"plc": "STOP", "steps": out, "stopped": stopped, "ok": stopped is None}
        if a.get("release", True):
            for d in touched:                                # STOP에서는 출력이 마지막 값에 머문다 — 꺼 둔다
                v = rt.plc.read(d)
                rt.plc.force(d, 0 if not isinstance(v, bool) and d[0] == "D" else False)
            # 예전엔 출력을 강제로 꺼 둔 채 PLC를 STOP으로 남겨 gxw_start를 부를 때까지 공장이 서 있었다
            # (사용자 2026-12-06: "아직도 계속 이유없이 plc를 멈추는데") → 시험이 끝나면 강제를 풀고 RUN으로 되돌린다. 이어서 시험하려면 release: false.
            for d in touched:
                try:
                    rt.plc.unforce(d)
                except Exception:  # noqa: BLE001
                    pass
            api.plc_run(True)
            res["plc"] = "RUN"
            res["released"] = "이 도구가 켠 출력을 끄고 강제를 풀어 PLC를 다시 RUN에 두었다 — 래더가 지금 단계에서 이어 간다(어긋났으면 gxw_start)"
        if a.get("camera") is not None:
            shot = self.gxw_screenshot({"camera": a["camera"]})
            res_text = json.dumps(res, ensure_ascii=False, indent=1)
            return {"_image": shot["_image"], "text": res_text + "\n" + shot["text"]}
        return res

    def gxw_selfcheck(self, a):
        from mcp_server import ToolError
        self._need_project()
        rt = self.api._rt
        if not (rt.link and rt.link.connected):
            raise ToolError("Factory IO에 연결돼 있지 않습니다 — gxw_connect 먼저")
        lay = self._lay()
        idx = set(self._near(lay, a.get("near"), a.get("radius")))
        res = []
        for pr in [x for x in pairs(lay) if x["part"] in idx][:24]:
            before = self._read([pr["in"]]).get(pr["in"])
            was = bool(self._read([pr["out"]]).get(pr["out"]))
            rt.plc.force(pr["out"], not was)
            t0, got = time.time(), None
            while time.time() - t0 < 4.0:
                if self._read([pr["in"]]).get(pr["in"]) != before:
                    got = round(time.time() - t0, 2)
                    break
                time.sleep(0.03)
            rt.plc.force(pr["out"], was)
            time.sleep(1.2)
            if rt.running:
                rt.plc.unforce(pr["out"])
            res.append({"part": pr["part"], "prefab": pr["prefab"], "at": [pr["x"], pr["z"]], "output": f"{pr['out']} {pr['out_name']}", "feedback": f"{pr['in']} {pr['in_name']}",
                        "ok": got is not None, "note": f"{got}초 뒤 신호가 바뀜" if got is not None else
                        "**4초 동안 신호가 안 바뀜 — 이 설비는 막혀 있거나 움직이지 못한다.** 곁 0.6 m 안에 놓인 다른 설비(센서·틀)가 가로막는지 gxw_layout·gxw_screenshot으로 볼 것"})
        return {"checked": len(res), "blocked": [r for r in res if not r["ok"]], "fine": [f"{r['output']} → {r['feedback']} ({r['note']})" for r in res if r["ok"]]}


    # ================= 2026-12-01: 밖의 팀이 쓴 방법을 앱 도구로(사용자: "새로 만든 AI 도구나 rule들은 그때그때 앱에 이식 — 나중에 앱 AI로만") =================
    def _level_at_least(self, need: str) -> bool:
        import mcp_server
        srv = getattr(self.api, "_mcp", None)
        lvl = getattr(srv, "level", "off") if srv is not None else "off"
        return mcp_server.LEVELS.index(lvl if lvl in mcp_server.LEVELS else "off") >= mcp_server.LEVELS.index(need)

    def _need_control(self, what: str):
        from mcp_server import LEVEL_KO, ToolError
        if not self._level_at_least("control"):
            raise ToolError(f"{what}는 '{LEVEL_KO['control']}' 수준이 필요하다 — 사용자에게 설정 → AI 조작의 허용 수준을 올려 달라고 할 것(보기만은 revert 없이)")

    def _apply_ladder_lines(self, lines: list[str], note: str) -> dict:
        """명령 줄들을 지금 래더로 넣는다 — gxw_ladder_edit와 같은 길(검사 · apply_il · 편집본 저장 · 되돌리기 더미)"""
        from mcp_server import ToolError
        api = self.api
        text = "\n".join(lines)
        chk = api.check_il(text)
        base = set(api.check_il("\n".join(str(i) for i in api._loaded.instructions)).get("errors") or [])
        new_err = [e for e in chk.get("errors") or [] if e not in base and "END" not in e]
        if new_err:
            raise ToolError("넣지 않았다 — 되돌린 래더가 검사에 걸린다: " + "; ".join(new_err[:5]))
        now, was_edited = "\n".join(str(i) for i in api._loaded.instructions), api._edited
        r = self._ok(api.apply_il(text), "적용")
        try:
            api.save_edit()
        except Exception:  # noqa: BLE001
            pass
        api._fix_undo.append({"il": now, "edited": was_edited, "values": {}, "summary": "AI: " + (note or "래더를 원본으로 되돌림")[:80]})
        del api._fix_undo[:-10]
        api._part_cache = api._qa_cache = None
        api._fix_at = time.time()                             # 고친 것 — 사건으로 확인하게(gxw_watch expect)
        return r

    ZONE_RE = re.compile(r"프로그램\s+(\S+?)\s*=+")

    def _zones(self, ins) -> list[tuple[str, int, int]]:
        """명령 목록 → [(부분 이름, 처음, 끝)] — '========== 프로그램 X ==========' 설명문이 경계(레이블·FB '전체'). 없으면 통째 하나"""
        marks = []
        for n, i in enumerate(ins):
            s = str(i)
            if s.startswith("NOTE"):
                m = self.ZONE_RE.search(s)
                if m:
                    marks.append((m.group(1), n))
        if not marks:
            t = getattr(self.api._loaded, "title", "") or "전체"
            return [(t.split("/")[-1].strip() or "전체", 0, len(ins))]
        out = []
        if marks[0][1] > 0:
            out.append(("(앞부분)", 0, marks[0][1]))
        for k, (name, s) in enumerate(marks):
            out.append((name, s, marks[k + 1][1] if k + 1 < len(marks) else len(ins)))
        return out

    @staticmethod
    def _zone_pick(name: str, want: str) -> bool:
        a, b = name.lower().replace(" ", ""), str(want).lower().replace(" ", "")
        return a == b or (b.isdigit() and re.sub(r"\D", "", a) == b and a.rstrip("0123456789") in ("zone", "z"))

    def gxw_ladder_diff(self, a):
        """지금 래더 vs 원본 — 부분(프로그램·zone)마다 같음/바뀜 + 바뀐 곳 · revert면 그 부분만 원본으로"""
        import difflib
        from mcp_server import ToolError
        from gxw_ladder.ladder import step_numbers
        self._need_project()
        api = self.api
        orig = list(getattr(api, "_original", None) or [])
        cur = list(api._loaded.instructions)
        if not orig:
            raise ToolError("원본(파일에서 읽은 그대로)이 없다 — 이 프로젝트는 원본과 견줄 수 없다")
        cpu = api._loaded.cpu
        so, sc = step_numbers(orig, cpu), step_numbers(cur, cpu)
        zo, zc = self._zones(orig), self._zones(cur)
        want = str(a.get("zone") or a.get("program") or "").strip()
        names = list(dict.fromkeys([z[0] for z in zo] + [z[0] for z in zc]))
        if want:
            names = [n for n in names if self._zone_pick(n, want)]
            if not names:
                raise ToolError(f"'{want}' 부분이 없다 — 부분: " + ", ".join(dict.fromkeys(z[0] for z in zc))[:600])
        do, dc = {z[0]: z for z in zo}, {z[0]: z for z in zc}
        limit = max(1, min(int(a.get("limit") or 30), 200))
        parts, hunks_all = [], []                             # hunks_all: (부분, 원본 i1, i2, 지금 j1, j2) — 절대 위치
        for name in names:
            o, c = do.get(name), dc.get(name)
            A = [str(i) for i in orig[o[1]:o[2]]] if o else []
            B = [str(i) for i in cur[c[1]:c[2]]] if c else []
            if A == B:
                parts.append({"zone": name, "state": "same", "lines": len(B)})
                continue
            sm = difflib.SequenceMatcher(None, A, B, autojunk=False)
            hunks = []
            for tag, i1, i2, j1, j2 in sm.get_opcodes():
                if tag == "equal":
                    continue
                ai, bj = (o[1] if o else 0), (c[1] if c else len(cur))
                hunks_all.append((name, ai + i1, ai + i2, bj + j1, bj + j2))
                h = {"kind": {"replace": "변경", "delete": "삭제", "insert": "추가"}[tag]}
                if i2 > i1:
                    h["orig_step"] = so[ai + i1]
                    h["orig"] = A[i1:i2][:12]
                if j2 > j1:
                    h["step"] = sc[bj + j1]
                    h["now"] = B[j1:j2][:12]
                elif bj + j1 < len(cur):
                    h["at_step"] = sc[bj + j1]
                hunks.append(h)
            parts.append({"zone": name, "state": "changed" if o and c else ("only_now" if c else "only_orig"),
                          "changes": len(hunks), "hunks": hunks[:limit], "more": max(0, len(hunks) - limit)})
        hist = [u.get("summary") for u in (getattr(api, "_fix_undo", None) or []) if u.get("summary")][-10:]
        ef = None
        try:
            f = api._edit_file(api._loaded)
            if f.exists():
                ef = {"file": str(f), "saved": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(f.stat().st_mtime))}
        except Exception:  # noqa: BLE001
            pass
        out = {"edited": bool(getattr(api, "_edited", False)), "zones": parts,
               "summary": f"부분 {len(parts)}개 가운데 바뀐 것 {sum(1 for p in parts if p['state'] != 'same')}개",
               "edit_history": hist, "edit_file": ef}
        rv = a.get("revert")
        if not rv:
            if any(p["state"] != "same" for p in parts):
                out["next"] = "바뀐 것이 원인이면 revert {zone} 또는 {steps: [from, to]}로 그 부분만 원본으로 → gxw_start → gxw_watch {expect}로 확인"
            return out
        self._need_control("래더 되돌리기")
        if not isinstance(rv, dict):
            raise ToolError("revert는 {zone: 이름} 또는 {steps: [from, to]}")
        pick = []
        if rv.get("zone"):
            pick = [h for h in hunks_all if self._zone_pick(h[0], rv["zone"])]
        elif rv.get("steps"):
            try:
                lo, hi = (int(x) for x in list(rv["steps"])[:2])
            except (TypeError, ValueError):
                raise ToolError("revert.steps는 [from, to] 스텝 번호") from None
            for h in hunks_all:
                s0 = sc[h[3]] if h[3] < len(sc) else (sc[-1] + 1 if sc else 0)
                s1 = sc[h[4] - 1] if h[4] > h[3] else s0
                if s0 <= hi and s1 >= lo:
                    pick.append(h)
        else:
            raise ToolError("revert에 zone 또는 steps를 줄 것")
        if not pick:
            return {**out, "reverted": 0, "note": "그 범위에 원본과 다른 곳이 없다 — 되돌릴 것 없음"}
        lines = [str(i) for i in cur]
        for name, i1, i2, j1, j2 in sorted(pick, key=lambda h: h[3], reverse=True):     # 뒤에서부터 — 앞 위치가 안 밀리게
            lines[j1:j2] = [str(x) for x in orig[i1:i2]]
        note = "원본으로 되돌림: " + (f"부분 {rv['zone']}" if rv.get("zone") else f"스텝 {rv['steps']}")
        r = self._apply_ladder_lines(lines, note)
        return {"reverted": len(pick), "zones": sorted({h[0] for h in pick}), "ladder_steps": r["project"]["step_total"],
                "next": "바로 PLC에 들어갔다(편집본 저장 · 앱의 [되돌리기]로 무를 수 있다). 스텝 번호가 밀렸다. gxw_start(확인되는 리셋) → gxw_watch {expect}로 그 구간을 확인할 것."}

    # ---------- 장면 바뀜 기록 ----------
    _TS_RE = re.compile(r"(20\d{6})-?(\d{6})?")

    def _scene_snaps(self, p: Path) -> list[dict]:
        """장면 곁의 백업들 → [{t(그 백업을 만든 때 — 그때 고치기 직전 모습), file}] 오래된 순(같은 내용은 하나만)"""
        import hashlib
        snaps = []
        for f in p.parent.glob(p.name + ".*"):
            suf = f.name[len(p.name):]
            if not (suf.startswith(".bak") or suf.startswith(".gxw-orig") or suf.startswith(".gxw-undo")) or not f.is_file():
                continue
            m = self._TS_RE.search(suf)
            if m and m.group(2):
                t = time.mktime(time.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S"))
            else:
                t = f.stat().st_mtime                          # 날짜만 든 이름(.bak-before-…) — 파일 시각
            snaps.append({"t": t, "file": f})
        snaps.sort(key=lambda s: (s["t"], s["file"].name))
        out, last = [], None
        for s in snaps:
            h = hashlib.md5(s["file"].read_bytes()).hexdigest()
            if h != last:
                out.append({**s, "hash": h})
            last = h
        return out

    @staticmethod
    def _since_ts(s) -> float:
        s = str(s or "").strip()
        if not s:
            return 0.0
        if re.fullmatch(r"\d{1,2}:\d{2}(:\d{2})?", s):
            s = time.strftime("%Y-%m-%d ") + s
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return time.mktime(time.strptime(s, fmt))
            except ValueError:
                pass
        from mcp_server import ToolError
        raise ToolError(f"시각을 읽지 못했다: {s} — 'YYYY-MM-DD HH:MM:SS' 또는 'HH:MM'")

    @staticmethod
    def _layout_index(path) -> dict:
        from gxw_ladder import factoryio
        L = factoryio.read_layout(path)
        out = {}
        for q in L["parts"]:
            k = q.get("key")
            if k:
                out[k] = q
        return out

    @staticmethod
    def _part_label(q) -> str:
        tags = [t.get("name") for t in q.get("tags") or [] if t.get("name")]
        return (tags[0].split("|")[0].strip() if tags else "") or q.get("name") or q.get("prefab") or "?"

    def _scene_diff(self, pa, pb) -> dict:
        A, B = self._layout_index(pa), self._layout_index(pb)
        moved = []
        for k, q in B.items():
            o = A.get(k)
            if not o:
                continue
            d = max(abs(o["x"] - q["x"]), abs(o["z"] - q["z"]), abs((o.get("y") or 0) - (q.get("y") or 0)))
            turned = (round(o.get("fx", 0), 2), round(o.get("fz", 0), 2)) != (round(q.get("fx", 0), 2), round(q.get("fz", 0), 2))
            if d > 0.01 or turned:
                moved.append({"key": k, "prefab": q.get("prefab"), "name": self._part_label(q),
                              "devices": [t.get("device") for t in q.get("tags") or [] if t.get("device")][:4],
                              "from": [round(o["x"], 3), round(o.get("y") or 0, 3), round(o["z"], 3)],
                              "to": [round(q["x"], 3), round(q.get("y") or 0, 3), round(q["z"], 3)],
                              **({"turned": [[o.get("fx"), o.get("fz")], [q.get("fx"), q.get("fz")]]} if turned else {})})
        added = [{"key": k, "prefab": q.get("prefab"), "name": self._part_label(q), "at": [round(q["x"], 3), round(q["z"], 3)]} for k, q in B.items() if k not in A]
        removed = [{"key": k, "prefab": q.get("prefab"), "name": self._part_label(q), "at": [round(q["x"], 3), round(q["z"], 3)]} for k, q in A.items() if k not in B]
        settings = []
        try:
            from gxw_ladder import factoryio
            sa = {i.get("key"): i for i in factoryio.read_settings(pa).get("items") or [] if i.get("key")}
            for i in factoryio.read_settings(pb).get("items") or []:
                o = sa.get(i.get("key"))
                if o and o.get("values") != i.get("values"):
                    ch = {f: [o["values"].get(f), v] for f, v in (i.get("values") or {}).items() if (o.get("values") or {}).get(f) != v}
                    settings.append({"key": i.get("key"), "name": i.get("name") or i.get("prefab"), "changed": ch})
        except Exception:  # noqa: BLE001
            pass
        return {"moved": moved, "added": added, "removed": removed, "settings": settings}

    def _scene_path(self, a) -> Path:
        from mcp_server import ToolError
        p = a.get("path") or ""
        if not p:
            try:
                p = (self.api._rt.mapping or {}).get("scene") or ""
            except Exception:  # noqa: BLE001
                p = ""
        if not p:
            raise ToolError("장면 파일을 모른다 — path를 줄 것(이 프로젝트에 이어진 장면이 없다)")
        p = Path(p)
        if not p.is_file():
            raise ToolError(f"장면 파일이 없다: {p}")
        return p

    def gxw_scene_history(self, a):
        """장면 파일의 바뀜(언제 · 누가 · 무엇을) — 기록 + 백업 견주기 · revert면 그 설비 자리만 그때로"""
        from mcp_server import ToolError
        from gxw_ladder import sceneguard
        p = self._scene_path(a)
        since = self._since_ts(a.get("since"))
        log = []
        for e in sceneguard.recent(sceneguard.KEEP, p):
            try:
                e["ts"] = time.mktime(time.strptime(e["t"], "%Y-%m-%d %H:%M:%S"))
            except (KeyError, ValueError):
                continue
            log.append(e)
        snaps = self._scene_snaps(p)
        chain = snaps + [{"t": time.time(), "file": p, "now": True}]
        limit = max(1, min(int(a.get("limit") or 12), 40))
        rv = a.get("revert")
        if rv:
            return self._scene_revert(p, snaps, rv)
        changes = []
        for k in range(len(chain) - 1):
            s0, s1 = chain[k], chain[k + 1]
            if s1["t"] < since:
                continue
            try:
                d = self._scene_diff(s0["file"], s1["file"])
            except Exception as e:  # noqa: BLE001
                changes.append({"from": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(s0["t"])), "error": f"{type(e).__name__}: {e}"})
                continue
            if not any(d.values()):
                continue
            by = [e for e in log if s0["t"] - 1 <= e["ts"] < s1["t"] - (0 if s1.get("now") else 1)]
            changes.append({"from": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(s0["t"])),
                            "to": "지금" if s1.get("now") else time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(s1["t"])),
                            "who": sorted({e.get("who") or "?" for e in by}) or ["모름(기록 없음 — Factory IO에서 직접 저장했을 수 있다)"],
                            "what": list(dict.fromkeys(e.get("label") or e.get("what") for e in by))[:6],
                            "moved": d["moved"][:30], "added": d["added"][:20], "removed": d["removed"][:20], "settings": d["settings"][:20],
                            "backup_before": str(s0["file"])})
        changes = changes[-limit:]
        out = {"scene": str(p), "backups": len(snaps), "log_entries": len([e for e in log if e["ts"] >= since]),
               "changes": changes, "oldest_backup": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(snaps[0]["t"])) if snaps else None}
        if not snaps:
            out["note"] = "견줄 백업이 없다 — 앱이 이 장면을 고친 적이 없거나 백업이 지워졌다"
        elif any(c.get("moved") for c in changes):
            out["next"] = "옮긴 설비가 원인이면 revert {keys: [key], time?}로 그 설비 자리만 되돌린 뒤 gxw_fio_refresh → gxw_start → gxw_watch {expect}"
        return out

    _PLACE_TAGS = (rb"<Position [^/]*/>", rb"<Rotation [^/]*/>", rb"<Forward [^/]*/>", rb"<Up [^/]*/>", rb"<Right [^/]*/>", rb"<FinePosition>[^<]*</FinePosition>")

    @staticmethod
    def _proxy_seg(b: bytes, key: str):
        i = b.find(b'Key="' + key.encode() + b'"')
        if i < 0:
            return None
        j = b.find(b"</Proxy>", i)
        return (i, j) if j > 0 else None

    def _scene_revert(self, p: Path, snaps: list, rv) -> dict:
        import shutil
        from mcp_server import ToolError
        from gxw_ladder import sceneguard
        self._need_control("장면 되돌리기")
        if not isinstance(rv, dict):
            raise ToolError("revert는 {keys?: [...], parts?: [...], time?: '…'}")
        if not snaps:
            raise ToolError("되돌릴 백업이 없다")
        if rv.get("time"):
            t = self._since_ts(rv["time"])
            src = next((s for s in snaps if s["t"] >= t - 1), None)
            if src is None:
                return {"reverted": 0, "note": "그 뒤로 바뀐 백업이 없다 — 지금 모습이 그때 모습이다"}
        else:
            src = snaps[0]
        keys = [str(k) for k in rv.get("keys") or []]
        if rv.get("parts"):
            from gxw_ladder import factoryio
            L = factoryio.read_layout(p)["parts"]
            for n in rv["parts"]:
                q = next((x for x in L if x.get("i") == int(n)), None) or (L[int(n)] if 0 <= int(n) < len(L) else None)
                if not q or not q.get("key"):
                    raise ToolError(f"설비 번호 {n}를 찾지 못했다(gxw_layout의 번호)")
                keys.append(q["key"])
        d = self._scene_diff(src["file"], p)
        if not keys:
            keys = [m["key"] for m in d["moved"]]
        if not keys:
            return {"reverted": 0, "note": "그때와 자리가 다른 설비가 없다"}
        old, cur = src["file"].read_bytes(), p.read_bytes()
        nb, done, skipped = cur, [], []
        for k in keys:
            so, sn = self._proxy_seg(old, k), self._proxy_seg(nb, k)
            if not so or not sn:
                skipped.append({"key": k, "why": "그때 장면 또는 지금 장면에 그 설비가 없다(넣거나 뺀 설비는 자리만 되돌릴 수 없다)"})
                continue
            oseg, nseg = old[so[0]:so[1]], nb[sn[0]:sn[1]]
            seg = nseg
            for pat in self._PLACE_TAGS:
                mo, mn = re.search(pat, oseg), re.search(pat, seg)
                if mo and mn:
                    seg = seg[:mn.start()] + mo.group(0) + seg[mn.end():]
            if seg != nseg:
                nb = nb[:sn[0]] + seg + nb[sn[1]:]
                m = next((x for x in d["moved"] if x["key"] == k), None)
                done.append({"key": k, **({"name": m["name"], "from": m["to"], "to": m["from"]} if m else {})})
        if nb == cur:
            return {"reverted": 0, "skipped": skipped, "note": "바꿀 것이 없었다(이미 그때 자리)"}
        sceneguard.check(p)
        bak = str(p) + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
        shutil.copy2(p, bak)
        sceneguard.write_bytes(p, nb, "move_parts", f"되돌림: {len(done)}대 → {time.strftime('%H:%M:%S', time.localtime(src['t']))} 자리")
        try:
            self.api._part_cache = self.api._qa_cache = None
        except Exception:  # noqa: BLE001
            pass
        return {"reverted": len(done), "parts": done, "skipped": skipped, "to_state_of": str(src["file"]), "backup": bak,
                "next": "장면 파일만 바뀌었다 — Factory IO가 다시 열어야 먹는다: 사용자가 Factory IO에서 편집 중이 아닌지(저장했는지) 확인한 뒤 gxw_fio_refresh → gxw_start → gxw_watch {expect}"}

    # ---------- 집게 자리 찾기 ----------
    _PIN_ALIAS = {"set_x": ("setx", "targetx", "x_set"), "set_y": ("sety", "targety", "y_set"), "set_z": ("setz", "targetz", "z_set"),
                  "pos_x": ("posx", "positionx", "x_pos"), "pos_y": ("posy", "positiony", "y_pos"), "pos_z": ("posz", "positionz", "z_pos"),
                  "detect": ("detect", "detected", "boxdetected", "itemdetected", "detec"), "grab": ("grab", "grabbed"), "down_z": ("downz",)}

    def _probe_pins(self, a) -> tuple[dict, str]:
        from mcp_server import ToolError
        pins = {k: str(v).upper() for k, v in (a.get("pins") or {}).items() if v}
        name = ""
        if a.get("fb"):
            calls = getattr(self.api._loaded, "fbcalls", None) or {}
            want = str(a["fb"]).strip().lower()
            hits = [(k, v) for k, v in calls.items() if k.lower() == want] or [(k, v) for k, v in calls.items() if str(v.get("fb", "")).lower() == want]
            if not hits:
                raise ToolError("그 FB 인스턴스가 없다 — 인스턴스: " + ", ".join(f"{k}({v.get('fb')})" for k, v in calls.items())[:600] if calls
                                else "이 프로젝트에는 FB 호출이 없다 — pins{set_x, set_y, set_z, pos_x, pos_y, pos_z, detect}로 장치를 줄 것")
            if len(hits) > 1:
                raise ToolError("그 FB를 부르는 인스턴스가 여럿이다 — 인스턴스 이름으로: " + ", ".join(k for k, _ in hits))
            name, v = hits[0]
            conn = {}
            for pin, devs in list(v.get("ins") or []) + list(v.get("outs") or []):
                if devs:
                    conn[re.sub(r"[^a-z]", "", str(pin).lower())] = str(devs[0]).upper()
            for k, al in self._PIN_ALIAS.items():
                if k not in pins:
                    hit = next((conn[x] for x in al if x in conn), None)
                    if hit:
                        pins[k] = hit
        miss = [k for k in ("set_x", "set_y", "set_z", "pos_x", "pos_y", "pos_z", "detect") if k not in pins]
        if miss:
            raise ToolError("집게의 장치를 다 찾지 못했다: " + ", ".join(miss) + " — pins로 줄 것")
        return pins, name

    def gxw_pick_probe(self, a):
        """3축 집게를 강제로 움직여 감지가 켜지는 집는 자리를 찾는다(tools/diag/pick_probe.py를 앱 도구로)"""
        from mcp_server import ToolError
        self._need_project()
        api = self.api
        pins, inst = self._probe_pins(a)
        try:
            x0, x1 = sorted(float(v) for v in a["x_range"])
            y0, y1 = sorted(float(v) for v in a["y_range"])
            step = max(1.0, float(a.get("step") or 50))
        except (KeyError, TypeError, ValueError):
            raise ToolError("x_range·y_range는 [처음, 끝], step은 수") from None
        xs = [x0 + step * k for k in range(int((x1 - x0) / step + 1e-9) + 1)]
        ys = [y0 + step * k for k in range(int((y1 - y0) / step + 1e-9) + 1)]
        if len(xs) * len(ys) > 80:
            raise ToolError(f"자리가 너무 많다({len(xs) * len(ys)}개) — 80개 이하로(step을 키우거나 범위를 좁힐 것)")
        zd = a.get("z_down")
        if zd is None and pins.get("down_z", "").startswith("K"):
            zd = float(pins["down_z"][1:])
        zd = float(zd if zd is not None else 1000)
        tol, wait = float(a.get("tol") or 5), max(0.5, min(float(a.get("wait") or 5), 20))
        for k in ("set_x", "set_y", "set_z"):
            if pins[k].startswith("K"):
                raise ToolError(f"{k}가 상수({pins[k]})다 — 움직일 출력 장치가 필요하다")
        plc = api._rt.plc
        was = bool(api._rt.running)
        api._agent_hold = time.time() + 600
        forced = []
        sp = getattr(self, "_probe_sleep", time.sleep)

        def f(dev, v):
            plc.force(dev, v)
            if dev not in forced:
                forced.append(dev)

        def go(x, y, z):
            f(pins["set_x"], int(x)); f(pins["set_y"], int(y)); f(pins["set_z"], int(z))
            t0 = time.time()
            v = {}
            while time.time() - t0 < wait:
                v = self._read([pins["pos_x"], pins["pos_y"], pins["pos_z"], pins["detect"]])
                if all(abs(float(v.get(pins[p], 1e9)) - t) <= tol for p, t in (("pos_x", x), ("pos_y", y), ("pos_z", z))):
                    return v, True
                sp(0.1)
            return v, False

        hits, rows, unreached = [], [], 0
        api.plc_run(False); api._ai_plc_mark("AI가 3축 집게로 집는 자리를 훑어 보는 시험 중")
        try:
            if pins.get("grab"):
                f(pins["grab"], False)                        # 잡은 채 훑지 않게
            go(xs[0], ys[0], 0)
            stop = False
            for y in ys:
                for x in xs:
                    go(x, y, 0)
                    v, ok = go(x, y, zd)
                    sp(0.3)
                    v = self._read([pins["pos_z"], pins["detect"]])
                    det = bool(v.get(pins["detect"]))
                    rows.append({"x": x, "y": y, "z": v.get(pins["pos_z"]), "reached": ok, "detect": det})
                    unreached += not ok
                    if det:
                        hits.append([x, y])
                    go(x, y, 0)
                    if self._note_waiting():
                        stop = True
                        break
                if stop:
                    break
        finally:
            for d in forced:
                try:
                    plc.unforce(d)
                except Exception:  # noqa: BLE001
                    pass
            api.plc_run(was)
        best = None
        if hits:
            cx, cy = sum(h[0] for h in hits) / len(hits), sum(h[1] for h in hits) / len(hits)
            best = min(hits, key=lambda h: (h[0] - cx) ** 2 + (h[1] - cy) ** 2)
        return {"instance": inst or None, "pins": pins, "z_down": zd, "points": len(rows), "detected_at": hits, "best": best,
                "unreached": unreached, "rows": rows[:80],
                "result": (f"감지가 켜진 자리 {len(hits)}곳 — 가운데에 가까운 것 PickX {best[0]:g} · PickY {best[1]:g}" if hits
                           else "어느 자리에서도 감지가 안 켜졌다 — 집는 자리에 물건이 없거나(먼저 그 자리에 세울 것) 범위·z_down이 틀렸다"),
                "next": ("FB 입력 상수(PickX·PickY)를 gxw_ladder_edit로 이 값으로 → gxw_start → gxw_watch {expect: [집기 끝]}" if hits else
                         "물건을 집는 자리에 세운 뒤(gxw_screenshot으로 확인) 범위를 넓혀 다시"),
                "note": "강제는 모두 풀었고 PLC는 원래 " + ("RUN" if was else "STOP") + "으로 — 집게가 훑은 자리에 서 있으니 시험은 gxw_start로 처음부터"}

    # ---------- 구간 시간 ----------
    @staticmethod
    def _ev_true(v, want, op) -> bool:
        if v is None:
            return False
        if want is None:
            return bool(v)
        if isinstance(want, bool):
            return bool(v) == want
        try:
            x, w = float(v), float(want)
        except (TypeError, ValueError):
            return False
        return {"=": x == w, "==": x == w, "<>": x != w, "!=": x != w, ">": x > w, ">=": x >= w, "<": x < w, "<=": x <= w}.get(op or "=", x == w)

    def gxw_cycle_times(self, a):
        """사건 차례로 바퀴마다 구간 시간 — until_count 바퀴면 곧바로 끝, 막히면 일찍 끝"""
        from mcp_server import ToolError
        self._need_project()
        evs = []
        for n, e in enumerate(a.get("events") or []):
            if not isinstance(e, dict) or not e.get("device"):
                raise ToolError("events는 [{name, device, value, op?}]")
            evs.append({"name": str(e.get("name") or e["device"]), "dev": str(e["device"]).upper(), "value": e.get("value", True), "op": e.get("op")})
        if len(evs) < 2:
            raise ToolError("사건이 둘 넘게 필요하다(한 바퀴의 처음과 그다음)")
        need = max(1, min(int(a.get("until_count") or 3), 50))
        smax = max(2.0, min(float(a.get("seconds_max") or 300), 1800))
        fixed_stall = a.get("stall")
        poll = float(getattr(self, "_cycle_poll", 0.05))
        devs = list(dict.fromkeys(e["dev"] for e in evs))
        prev = {e_i: False for e_i in range(len(evs))}
        cycles, cur, gaps, last_end, aborted = [], None, [], None, 0
        t_start = time.time()
        last_ev_t = t_start
        why = "seconds_max"
        k = 0
        while True:
            now = time.time()
            if now - t_start > smax:
                break
            vals = self._read(devs)
            for i, e in enumerate(evs):
                on = self._ev_true(vals.get(e["dev"]), e["value"], e["op"])
                rise, prev[i] = on and not prev[i], on
                if not rise:
                    continue
                if i == 0:
                    if cur is not None:
                        aborted += 1                          # 바퀴가 끝나기 전에 처음 사건이 또 — 그 바퀴는 버린다
                    if last_end is not None:
                        gaps.append(round(now - last_end, 2))
                    cur, k, last_ev_t = [now], 1, now
                elif cur is not None and i == k:
                    cur.append(now)
                    k += 1
                    last_ev_t = now
                    if k == len(evs):
                        cycles.append(cur)
                        last_end, cur, k = now, None, 0
            if len(cycles) >= need:
                why = "until_count"
                break
            seg_max = [max(c[s + 1] - c[s] for c in cycles) for s in range(len(evs) - 1)] if cycles else []
            if cur is not None:
                lim = float(fixed_stall) if fixed_stall else (3 * seg_max[k - 1] + 2 if seg_max else 60.0)
                if now - last_ev_t > lim:
                    why = "stall"
                    break
            elif cycles:
                lim = float(fixed_stall) if fixed_stall else max(60.0, 3 * (max(gaps) if gaps else 0) + 5)
                if now - last_ev_t > lim:
                    why = "stall"
                    break
            elif now - t_start > (float(fixed_stall) if fixed_stall else 60.0):
                why = "stall"
                break
            if self._note_waiting():
                why = "user_note"
                break
            time.sleep(poll)
        segs = [f"{evs[s]['name']} → {evs[s + 1]['name']}" for s in range(len(evs) - 1)]
        table = [{"cycle": n + 1, "total": round(c[-1] - c[0], 2), **{segs[s]: round(c[s + 1] - c[s], 2) for s in range(len(segs))}} for n, c in enumerate(cycles)]
        stats = []
        for s, nm in enumerate(segs):
            xs = [c[s + 1] - c[s] for c in cycles]
            if xs:
                stats.append({"segment": nm, "avg": round(sum(xs) / len(xs), 2), "max": round(max(xs), 2), "min": round(min(xs), 2)})
        out = {"cycles": len(cycles), "ended_by": why, "seconds": round(time.time() - t_start, 1), "table": table, "segments": stats,
               "between_cycles": {"avg": round(sum(gaps) / len(gaps), 2), "max": max(gaps)} if gaps else None, "aborted_cycles": aborted}
        if stats:
            b = max(stats, key=lambda s: s["avg"])
            tot = sum(s["avg"] for s in stats) or 1
            out["bottleneck"] = {**b, "share": round(b["avg"] / tot, 2)}
        if why == "stall":
            if cur is not None:
                out["stalled"] = {"waiting_for": evs[k]["name"], "device": evs[k]["dev"], "after": evs[k - 1]["name"], "secs": round(time.time() - last_ev_t, 1)}
                out["next"] = f"'{evs[k - 1]['name']}' 뒤 '{evs[k]['name']}'가 안 온다 — 그 구간을 고치고(gxw_program find {evs[k]['dev']}) gxw_start → 다시"
            else:
                out["stalled"] = {"waiting_for": evs[0]["name"], "device": evs[0]["dev"], "secs": round(time.time() - last_ev_t, 1)}
                out["next"] = "바퀴의 처음 사건이 안 온다 — 공급·앞 구간이 섰다(gxw_assess)"
        elif why == "until_count" and stats:
            out["next"] = f"병목은 '{out['bottleneck']['segment']}'(평균 {out['bottleneck']['avg']}초) — 앞 구간을 앞당겨도 이 구간이 줄지 않으면 소용없다"
        return out

def _arity(fn) -> int:
    import inspect
    return len(inspect.signature(fn).parameters)
