"""HMI · SCADA 화면(hmiscada.py): 래더·I/O·태그 표로 화면을 만들고 · 버튼이 소프트 PLC에 쓰고 · 고친 화면이 저장·세이브로 돌아온다."""
import json
import time
from pathlib import Path

import pytest

import hmiscada as H
from gxw_ladder.plc import PLC

TEAM_TAGLIST = Path(r"C:\Users\user\OneDrive\Desktop\power-on-io-prototype-2\io\tag_list.csv")

CSV = """tag,device,type,rw,zone,fio_tag,hmi,scada,scale,comment_top,comment_mid,comment_bottom,description
Z0_START_PB,X0,Bool,,Z0,,Y,,,,,,공장 가동 버튼 (HMI) — 켜면 M0이 자기유지됨
Z0_STOP_PB,X1,Bool,,Z0,,Y,,,,,,공장 정지 버튼 (HMI) — M0을 끔
SC_RUN_HOLD,M0,Bool,W,Z0,,Y,Y,,,,,가동 자기유지 (X0으로 켜고 X1로 끔)
HMI_AUTO_SW,M40,Bool,,Z0,,Y,,,,,,자동 생산 스위치 (켜 두는 동안 스스로 제작)
CMD_RUN,D9050,Int,R,Z0,,,Y,,,,,웹 SCADA 공장 가동 버튼 (누르는 동안 1) — HMI 버튼 X0과 같은 동작
CMD_AUTO,D9063,Int,R,Z0,,,Y,,,,,웹 SCADA 자동 생산 스위치 (1인 동안 켜짐) — HMI 스위치 M40과 같은 동작
CMD_OUT_CELL,D9011,Int,R,Z8,,,Y,,,,,웹 SCADA가 넣는 출고 셀 번호 (1~54) — 요청보다 먼저 씀
CMD_OUT_REQ,D9010,Int,R,Z8,,,Y,,,,,웹 SCADA 출고 요청 (1 = 요청) — 수락 M811을 보면 SCADA가 0으로
SC_OUT_ACK,M811,Bool,W,Z8,,,Y,,,,,웹 SCADA 출고 요청 처리 끝
SC_STEP_Z1,D100,Int,W,Z1,,,Y,,,,,zone 1 스텝 (0 대기 / 10 투입·이송·가공 / 20 가공 끝 — zone 3이 대기면 넘겨줌)
SC_IN_ALM,M4130,Bool,W,Z7,,Y,Y,,,,,입고 알람 (스텝 900 동안)
Z1_TANK_LEVEL,D1012,Float,R,Z1,,Y,,100,,,,탱크 수위 0~10 V (PLC 값 = V x 100)
"""


def _all(d):
    return [w for p in d["pages"] for w in p["widgets"]]


def _no_overlap(d):
    for p in d["pages"]:
        seen = {}
        for w in p["widgets"]:
            for y in range(w["y"], w["y"] + w["h"]):
                for x in range(w["x"], w["x"] + w["w"]):
                    assert (x, y) not in seen, (p["title"], w["label"], seen.get((x, y)))
                    seen[(x, y)] = w["label"]
    ids = [w["id"] for w in _all(d)]
    assert len(ids) == len(set(ids))


def _by(d, dev, kind=None):
    return [w for p in d["pages"] if kind in (None, p["kind"]) for w in p["widgets"] if w["dev"] == dev]


def test_parse_values():
    v = H.parse_values("zone 3 스텝 (0 대기 / 10 비전 / 40·50 이송 / 900 알람)")
    assert v == {"0": "대기", "10": "비전", "40": "이송", "50": "이송", "900": "알람"}
    assert H.parse_values("셀 번호 (1~54)") == {}


def test_taglist_makes_hmi_and_scada(tmp_path):
    f = tmp_path / "tag_list.csv"
    f.write_text(CSV, encoding="utf-8")
    d = H.generate({}, H.load_taglist(f), None, "t")
    assert d["source"] == "taglist"
    start = _by(d, "X0", "hmi")[0]
    assert start["type"] == "button" and start["action"]["mode"] == "pulse"
    assert _by(d, "M0", "hmi")[0]["type"] == "lamp"
    assert _by(d, "M40", "hmi")[0]["type"] == "switch"
    run = _by(d, "D9050", "scada")[0]
    assert run["type"] == "button" and run["action"] == {"mode": "cmd", "value": 1, "ms": 1000}
    auto = _by(d, "D9063", "scada")[0]
    assert auto["type"] == "switch" and auto["action"]["mode"] == "toggle"
    req = _by(d, "D9010", "scada")[0]
    assert req["action"]["ack"] == "M811"
    assert _by(d, "D9011", "scada")[0]["type"] == "input"
    step = _by(d, "D100", "scada")[0]
    assert step["type"] == "step" and step["values"]["10"] == "투입·이송·가공"
    tank = _by(d, "D1012")[0]
    assert tank["scale"] == 100 and tank["unit"] == "V"
    cmd_page = next(p for p in d["pages"] if p["title"] == "명령")
    order = [w["dev"] for w in cmd_page["widgets"] if w["type"] == "button"]
    assert order[0] == "D9050"                                                 # 가동이 맨 앞
    assert any(w["dev"] == "M0" for w in cmd_page["widgets"])                  # 지령 쪽에서도 결과(운전 중)가 보인다
    for w in _all(d):                                                          # 겹치지 않고 격자 안
        assert 0 <= w["x"] and w["x"] + w["w"] <= d["cols"]
    _no_overlap(d)
    assert H.clean(d)["pages"] == d["pages"] or len(H.clean(d)["pages"]) == len(d["pages"])


@pytest.mark.skipif(not TEAM_TAGLIST.is_file(), reason="팀 저장소가 이 PC에 없다")
def test_team_taglist_commands():
    d = H.generate({}, H.load_taglist(TEAM_TAGLIST), None, "intel_twin")
    want = {"D9050": "cmd", "D9051": "cmd", "D9052": "cmd", "D9060": "cmd", "D9061": "cmd", "D9062": "cmd", "D9063": "toggle", "D9064": "toggle",
            "D9020": "cmd", "D9021": "cmd"}
    for dev, mode in want.items():
        w = _by(d, dev, "scada")
        assert w and w[0]["action"]["mode"] == mode, dev
    for dev in ("X0", "X1", "X2", "X5", "X10", "M10", "M20", "M30"):
        assert any(w["type"] == "button" for w in _by(d, dev, "hmi")), dev
    assert any(w["type"] == "lamp" for w in _by(d, "M0", "hmi"))
    racks = [w for w in _all(d) if w["type"] == "rack"]
    assert {w["dev"] for w in racks} >= {"D4201", "D4301"} and any(w["rack"]["mirror"] for w in racks)
    assert any(w["type"] == "step" and w["values"] for w in _by(d, "D700", "scada"))
    _no_overlap(d)
    H.clean(d)


def test_names_mode_and_design_buttons():
    mapping = {"inputs": {"X0": 0, "X1": 1, "X2": 2}, "outputs": {"Y20": 0}, "holding_registers": {"D100": 0},
               "names": {"X0": "Line panel | Start", "X1": "Line panel | Stop", "X2": "Pickup stop | Detected", "Y20": "Belt | Run",
                         "M0": "운전 중", "D9050": "CMD_RUN 가동 지령", "D100": "Z1 스텝"}}
    spec = {"start_btn": "X0", "stop_btn": "X1", "stop_nc": True, "steps": [{"name": "이송"}, {"name": "가공"}],
            "lines": [{"name": "옆줄", "steps": [{"name": "받기"}]}]}
    d = H.generate(mapping, None, spec, "t")
    assert d["source"] == "names"
    start, stop = _by(d, "X0", "hmi")[0], _by(d, "X1", "hmi")[0]
    assert start["type"] == "button" and start["action"]["force"] and start["action"].get("value", 1) == 1
    assert stop["action"]["value"] == 0                                        # B접점 정지 — 누르면 꺼진다
    assert _by(d, "X2")[0]["type"] == "lamp"                                   # 센서 이름의 stop은 버튼이 아니다
    assert _by(d, "Y20")[0]["type"] == "lamp"
    assert _by(d, "D9050", "scada")[0]["action"]["mode"] == "cmd"
    steps = {w["dev"]: w for w in _all(d) if w["type"] == "step"}
    assert steps["D200"]["values"] == {"0": "대기", "1": "이송", "2": "가공"} and "D220" in steps
    _no_overlap(d)
    H.clean(d)


def test_clean_rejects_bad():
    with pytest.raises(ValueError):
        H.clean({"pages": [{"kind": "hmi", "widgets": [{"type": "lamp", "dev": "QQ9"}]}]})
    with pytest.raises(ValueError):
        H.clean({"pages": [{"kind": "hmi", "widgets": [{"type": "rocket", "dev": "M0"}]}]})
    c = H.clean({"pages": [{"kind": "x", "widgets": [{"type": "button", "dev": "m5", "x": 99, "w": 50}]}]})
    w = c["pages"][0]["widgets"][0]
    assert c["pages"][0]["kind"] == "hmi" and w["dev"] == "M5" and w["x"] == c["cols"] - 1 and w["w"] == 1 and w["action"]["mode"] == "pulse"


def _wait(fn, t=2.0):
    t0 = time.time()
    while time.time() - t0 < t:
        if fn():
            return True
        time.sleep(0.02)
    return False


def test_press_pulse_cmd_toggle_set():
    p = PLC([])
    H.press(p, {"mode": "pulse", "ms": 100}, "M10")
    assert p.read("M10") and "M10" in p.forced
    assert _wait(lambda: not p.read("M10") and "M10" not in p.forced)
    p.write("X1", True)                                                        # B접점 정지: 평소 켜짐 → 누르는 동안 꺼짐
    H.press(p, {"mode": "pulse", "ms": 100, "value": 0}, "X1")
    assert not p.read("X1")
    assert _wait(lambda: p.read("X1"))
    H.press(p, {"mode": "cmd", "value": 1, "ms": 150}, "D9050")
    assert p.read("D9050") == 1
    assert _wait(lambda: p.read("D9050") == 0)
    H.press(p, {"mode": "cmd", "value": 1, "ms": 5000, "ack": "M811"}, "D9010")
    time.sleep(0.1)
    assert p.read("D9010") == 1
    p.write("M811", True)                                                      # 수락이 오면 곧바로 0으로
    assert _wait(lambda: p.read("D9010") == 0, 1.0)
    H.press(p, {"mode": "toggle", "value": 1}, "D9063")
    assert p.read("D9063") == 1
    H.press(p, {"mode": "toggle", "value": 1}, "D9063")
    assert p.read("D9063") == 0
    H.press(p, {"mode": "toggle"}, "M40")
    assert p.read("M40")
    H.press(p, {"mode": "set"}, "D1012", scale=100, value="7.25")
    assert p.read("D1012") == 725
    with pytest.raises(ValueError):
        H.press(p, {"mode": "pulse"}, "ZZ1")


def test_press_drives_ladder():
    """버튼이 래더의 지령 입력을 실제로 움직인다: CMD_RUN(D9050) 펄스 → 자기유지 M0, CMD_STOP → 끔"""
    from gxw_ladder.ilcsv import parse_il_text as parse_text
    p = PLC(parse_text("LD= D9050 K1\nOR X0\nOR M0\nANI X1\nAND<> D9051 K1\nOUT M0\n"))
    H.press(p, {"mode": "cmd", "value": 1, "ms": 100}, "D9050")
    p.scan()
    assert p.read("M0")
    assert _wait(lambda: p.read("D9050") == 0)
    p.scan()
    assert p.read("M0")                                                        # 지령이 0으로 돌아가도 운전은 유지
    H.press(p, {"mode": "cmd", "value": 1, "ms": 100}, "D9051")
    p.scan()
    assert not p.read("M0")
    assert _wait(lambda: p.read("D9051") == 0)                                 # 정지 지령이 풀린 뒤
    H.press(p, {"mode": "pulse", "ms": 100}, "X0")
    p.scan()
    assert p.read("M0")


@pytest.fixture
def api(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    a = app.Api()
    a._mcp.file = tmp_path / "mcp.json"
    a._settings.update(open_autoconnect="none")
    yield a
    a.shutdown()


def test_api_get_save_press_and_worksave(api, tmp_path):
    (tmp_path / "proj").mkdir()
    assert api.new_project("Line", "LD= D9050 K1\nOR M0\nOUT M0\n", None, {"M0": "운전 중", "D9050": "CMD_RUN 가동 지령"})["ok"]
    r = api.hmi_get()
    assert r["ok"] and r["made"] and Path(r["file"]).exists()
    d = r["def"]
    assert api.hmi_get()["made"] is False                                     # 한 번 만들면 그대로 읽는다
    d["pages"][0]["widgets"].append({"id": "zz", "type": "label", "label": "내가 넣은 글", "x": 0, "y": 20, "w": 12, "h": 1})
    s = api.hmi_save(d)
    assert s["ok"] and s["def"]["edited"]
    assert api.hmi_save({"pages": [{"widgets": [{"type": "lamp", "dev": "?!"}]}]})["ok"] is False
    w = next(w for w in _all(s["def"]) if w["dev"] == "D9050")
    assert api.hmi_press({"dev": w["dev"], "action": w["action"]})["ok"]
    assert api._rt.plc.read("D9050") == 1

    save = api.work_save({})
    assert save["ok"]
    hf = Path(api.hmi_get()["file"])
    hf.unlink()
    assert api.new_project("Other", "LD X0\nOUT Y20\n")["ok"]
    back = api.work_load(save["path"])
    assert back["ok"] and "HMI · SCADA 화면" in back["work"]["restored"]
    d2 = api.hmi_get()
    assert d2["made"] is False and any(w.get("label") == "내가 넣은 글" for w in _all(d2["def"]))
    g = api.hmi_generate()
    assert g["ok"] and not g["def"]["edited"] and hf.with_name(hf.name + ".bak").exists()
