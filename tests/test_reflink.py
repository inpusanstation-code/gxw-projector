"""AI 보고의 링크 대상 찾기(gxw_ref) — 이름·장치 번호 → 설비와 래더 회로, 바로 쓸 [[이름|대상]]"""
import types

import mcp_server
import qaagent
from gxw_ladder import ilcsv


def _self():
    il = ['NOTE "셀1 Base CNC 1단계 -> 2: 가공 시작"', "LD X25", "OUT Y31", 'NOTE "출력 원료 투입기"', "LD M0", "OUT Y40"]
    loaded = types.SimpleNamespace(instructions=ilcsv.parse_il_text("\n".join(il)), cpu="Q03UDV")
    lay = {"parts": [
        {"prefab": "DiffuseSensor", "x": 20.0, "z": 9.0, "group": "", "tags": [{"device": "X25", "name": "셀1 Base CNC | 가공기 앞 센서"}]},
        {"prefab": "DiffuseSensor", "x": 20.0, "z": 15.0, "group": "", "tags": [{"device": "X73", "name": "셀2 Base CNC | 가공기 앞 센서"}]},
        {"prefab": "Emitter", "x": 1.0, "z": 9.0, "group": "", "tags": [{"device": "Y31", "name": "원료 투입기"}]},
    ]}
    return types.SimpleNamespace(_need_project=lambda: None, _lay=lambda: lay, api=types.SimpleNamespace(_loaded=loaded))


def test_ref_finds_parts_by_name_and_device_and_ladder_by_note():
    r = mcp_server.Control.gxw_ref(_self(), {"queries": ["가공기 앞 센서", "Y31", "Base CNC 가공 시작"]})["refs"]
    assert r[0]["link"] == "[[가공기 앞 센서|X25,X73]]" and len(r[0]["parts"]) == 2
    assert r[1]["parts"][0]["prefab"] == "Emitter" and r[1]["rungs"] and r[1]["rungs"][0]["note"] == "셀1 Base CNC 1단계 -> 2: 가공 시작"
    assert r[2]["ladder_link"] == "[[Base CNC 가공 시작|스텝 0]]"


def test_ref_tool_is_registered_and_taught():
    assert {t[0]: t[1] for t in mcp_server.TOOLS}["gxw_ref"] == "read"
    assert "[[보이는 이름|대상]]" in qaagent.PLAYBOOK and "gxw_ref" in qaagent.PLAYBOOK
