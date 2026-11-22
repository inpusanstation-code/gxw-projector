"""Factory IO 조사(장면 파일의 태그, 프로세스가 연 포트) → 자동 세팅의 선택지 → AI가 만든 래더를 새 프로젝트로"""
import json
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIO5 = ROOT / "examples" / "factoryIO5.gxw"

from gxw_ladder import factoryio  # noqa: E402

K = "00000000-0000-0000-0000-00000000000"            # + 한 글자 = 태그 열쇠


def scene_xml(driver="32", extra_input=False):
    more = f'<BitInput3 PointIOKey="{K}7" />' if extra_input else ""
    more_obj = f'<Object><Proxy PrefabName="DiffusePhotoelectricSensor" /><BinaryInput Name="끝 감지" Key="{K}7" /></Object>' if extra_input else ""
    return f"""<FactoryIO Type="MySavedScene" Version="2.5.10">
  <Description Data="시험 장면" />
  <Object><Proxy PrefabName="StartPushButton" /><BinaryInput Name="Start" Key="{K}1" /><BinaryOutput Name="Start light" Key="{K}4" /></Object>
  <Object><Proxy PrefabName="StopPushButton" /><BinaryInput Name="Stop" Key="{K}2" /></Object>
  <Object><Proxy PrefabName="BeltConveyor2M" /><BinaryOutput Name="컨베이어" Key="{K}5" /><BinaryOutput Name="-" Key="{K}9" /></Object>
  <Object><Proxy PrefabName="VisionSensor" /><IntInput Name="비전" Key="{K}6" /></Object>
  <Object><Proxy PrefabName="DigitalDisplay" /><IntOutput Name="카운터" Key="{K}8" /></Object>
  {more_obj}
  <Drivers CurrentDriver="{driver}" RunInputKey="{K}3" RunOutputKey="{K}a">
    <ModbusTCPServer>
      <PointIOCount BitInputCount="3" BitOutputCount="3" FloatInputCount="0" FloatOutputCount="0" IntInputCount="0" IntOutputCount="0" NumericInputCount="1" NumericOutputCount="1" />
      <PointIOOffset BitInputOffset="0" BitOutputOffset="0" NumericInputOffset="0" NumericOutputOffset="0" />
      <BitInput0 PointIOKey="{K}1" /><BitInput1 PointIOKey="{K}2" /><BitInput2 PointIOKey="{K}3" />{more}
      <BitInput9 PointIOKey="00000000-0000-0000-0000-000000000000" />
      <BitOutput0 PointIOKey="{K}4" /><BitOutput1 PointIOKey="{K}5" /><BitOutput2 PointIOKey="{K}a" />
      <NumericInput0 PointIOKey="{K}6" /><NumericOutput0 PointIOKey="{K}8" />
      <Properties ScaleFactor="100" />
    </ModbusTCPServer>
  </Drivers>
</FactoryIO>"""


@pytest.fixture
def scenes(tmp_path, monkeypatch):
    d = tmp_path / "My Scenes"
    d.mkdir()
    (d / "작은 공장.factoryio").write_text("﻿" + scene_xml(), encoding="utf-8")
    time.sleep(0.02)
    (d / "큰 공장.factoryio").write_text("﻿" + scene_xml(extra_input=True), encoding="utf-8")
    (d / "다른 드라이버.factoryio").write_text(scene_xml(driver="16384"), encoding="utf-8")
    monkeypatch.setattr(factoryio, "scene_dir", lambda: d)
    return d


@pytest.fixture
def fake_fio(monkeypatch):
    """Factory IO 흉내: 502가 아닌 포트의 Modbus 서버 — 프로세스가 연 포트로만 찾을 수 있다. Stop(1번)이 켜져 있다."""
    from gxw_ladder.modbus import ModbusDataStore, ModbusServer
    store = ModbusDataStore()
    store.discrete[1] = True
    srv = ModbusServer("127.0.0.1", 0, store)
    srv.start()
    port = srv.server_address[1]
    monkeypatch.setattr(factoryio, "find_process", lambda: {"running": True, "pid": 1, "ports": [{"host": "127.0.0.1", "port": port}]})
    yield srv
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def api(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    for name, sub in (("DATA", ""), ("SETTINGS_FILE", "settings.json"), ("MAPS", "maps"), ("EDITS", "edits")):
        monkeypatch.setattr(app, name, tmp_path / sub if sub else tmp_path)
    a = app.Api()
    a._mcp.file = tmp_path / "mcp.json"
    yield a
    a.shutdown()


def test_scene_file_gives_tag_names_addresses_and_devices(scenes):
    sc = factoryio.read_scene(scenes / "작은 공장.factoryio")
    assert sc["modbus_server"] and sc["driver"] == "ModbusTCPServer" and sc["description"] == "시험 장면"
    assert [(x["addr"], x["name"], x["device"]) for x in sc["tags"]["inputs"]] == [(0, "Start", "X0"), (1, "Stop", "X1"), (2, "FACTORY I/O (Running)", "X2")]
    assert [(x["name"], x["device"], x["part"]) for x in sc["tags"]["outputs"]] == [
        ("Start light", "Y20", "StartPushButton"), ("컨베이어", "Y21", "BeltConveyor2M"), ("FACTORY I/O (Run)", "Y22", "FactoryIO")]
    assert sc["tags"]["input_registers"][0]["device"] == "D0" and sc["tags"]["holding_registers"][0]["device"] == "D100"
    m = factoryio.scene_mapping(sc)
    assert m["inputs"] == {"X0": 0, "X1": 1, "X2": 2} and m["outputs"]["Y21"] == 1 and m["names"]["Y21"] == "컨베이어" and m["names"]["D100"] == "카운터"
    assert not factoryio.read_scene(scenes / "다른 드라이버.factoryio")["modbus_server"]


def test_live_values_pick_the_scene_that_fits(scenes):
    live = {"inputs": [False, True, False, True], "outputs": [False] * 4, "input_registers": [0], "holding_registers": [0]}   # 3번 센서가 켜져 있다
    ranked = factoryio.rank_scenes(live, scenes)
    assert [x["name"] for x in ranked] == ["큰 공장", "작은 공장", "다른 드라이버"]
    assert ranked[0]["fits"] is True and ranked[1]["fits"] is False and "3" in ranked[1]["why"][0]
    assert ranked[0]["score"] == 2                                   # Stop은 켜져 있고 Start는 꺼져 있다
    assert factoryio.rank_scenes(None, scenes)[0]["name"] == "큰 공장"  # 값을 못 읽으면 최근 저장 순


def test_survey_finds_server_on_the_port_factory_io_opened(scenes, fake_fio):
    s = factoryio.survey({"fio_host": "127.0.0.1", "fio_port": 1})
    assert s["server"] == {"host": "127.0.0.1", "port": fake_fio.server_address[1]}
    assert s["scene"]["name"] == "큰 공장" and s["scene_guess"]
    assert {x["name"]: x["value"] for x in s["scene"]["tags"]["inputs"]}["Stop"] is True
    picked = factoryio.survey({"fio_port": 1}, str(scenes / "작은 공장.factoryio"))
    assert picked["scene"]["name"] == "작은 공장" and not picked["scene_guess"]


def test_auto_setup_uses_scene_tags_and_offers_choices(api, scenes, fake_fio):
    assert api.open_project(str(FIO5))["ok"]
    r = api.auto_setup_plan("", False)
    p = r["plan"]
    assert p["role"] == "tcp_client" and p["settings"]["fio_port"] == fake_fio.server_address[1]
    assert r["found"]["factoryio"] == {"running": True, "server": {"host": "127.0.0.1", "port": fake_fio.server_address[1]}, "scene": "큰 공장", "guess": True}
    by_id = {c["id"]: c for c in p["choices"]}
    assert [o["label"] for o in by_id["scene"]["options"]] == ["큰 공장", "작은 공장"] and by_id["scene"]["value"].endswith("큰 공장.factoryio")
    assert by_id["mapping"]["value"] == "order"                      # 프로그램의 장치(X5, Y28 …)가 이 장면에 없다 → 순서대로
    assert p["mapping"]["names"]["X0"] == "Start" and p["mapping"]["names"]["X1"] == "Stop"      # 그 주소에 있는 태그 이름
    # 사용자가 고른다: 다른 장면 + '장치 번호 = 주소'
    r2 = api.auto_setup_plan("", False, {"scene": str(scenes / "작은 공장.factoryio"), "mapping": "address"})
    p2 = r2["plan"]
    assert p2["chosen"]["mapping"] == "address" and p2["mapping"]["inputs"] == {"X0": 0, "X1": 1, "X2": 2}
    assert p2["mapping"]["outputs"] == {"Y20": 0, "Y21": 1, "Y22": 2} and p2["mapping"]["names"]["Y21"] == "컨베이어"
    assert any("장면에 없어" in x for x in p2["reasons"])
    done = api.auto_setup_apply(p2, True, False)
    assert done["ok"] and done["connected"] and api._rt.mapping["outputs"] == {"Y20": 0, "Y21": 1, "Y22": 2}
    time.sleep(0.3)
    assert api.plc_state()["state"]["bits"]["X1"] is True            # Stop 센서가 X1로 들어온다


def test_new_project_from_il_fills_mapping_from_scene(api, scenes, fake_fio, tmp_path):
    il = 'NOTE "자기유지"\nLD X0\nOR M0\nAND X1\nOUT M0\nLD M0\nOUT Y21\nOUT Y20\nEND\n'
    r = api.new_project("시험 공장", il, str(scenes / "작은 공장.factoryio"), {"M0": "운전 중"}, {"host": "127.0.0.1", "port": fake_fio.server_address[1]})
    assert r["ok"] and r["project"]["title"] == "시험 공장" and not r["check"]["errors"]
    assert Path(r["project"]["path"]) == tmp_path / "projects" / "시험 공장.txt"
    m = r["project"]["mapping"]
    assert m["outputs"] == {"Y20": 0, "Y21": 1, "Y22": 2} and m["names"]["X0"] == "Start" and m["names"]["M0"] == "운전 중"
    assert r["settings"]["recent"][0]["path"] == r["project"]["path"] and api._settings.get()["fio_port"] == fake_fio.server_address[1]
    assert api.fio_connect()["ok"]
    api.plc_run(True)
    api.plc_write("M0", True)                                        # Stop(X1)이 켜져 있으니 자기유지된다
    time.sleep(0.4)
    assert fake_fio.store.coils[1] is True and fake_fio.store.coils[0] is True      # 컨베이어·Start light가 Factory IO로 나갔다
    assert not api.new_project("빈", "")["ok"]


def test_mcp_tools_survey_and_register(api, scenes, fake_fio):
    api.save_settings({"mcp_level": "setup", "mcp_port": 0})

    def tool(tool_name, **args):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool_name, "arguments": args}}).encode()
        req = urllib.request.Request(api._mcp.url, data=body, method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {api._mcp.token}"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            res = json.loads(resp.read())["result"]
        return res["isError"], json.loads(res["content"][0]["text"]) if not res["isError"] else res["content"][0]["text"]

    err, s = tool("gxw_factoryio")
    assert not err and s["server"]["port"] == fake_fio.server_address[1] and s["scene"]["tags"]["outputs"][1]["device"] == "Y21"
    rev = api._ui_rev
    err, r = tool("gxw_new_project", name="AI 래더", il="LD X0\nOUT Y21\nEND", scene=s["scene"]["path"], host="127.0.0.1", port=s["server"]["port"])
    assert not err and r["opened"] == "AI 래더" and r["mapped"]["inputs"] == 4 and not r["problems"]
    assert api._ui_rev == rev + 1 and api._loaded.title == "AI 래더"   # 화면이 다시 읽는다
    # 앱 밖의 도구(tools/fio_trial.py)가 쓰는 길도 같은 창구로
    import newproject
    msg = newproject.via_mcp(api._mcp.file.parent, "밖에서", "LD X1\nOUT Y20\nEND", s["scene"]["path"], {"M1": "메모"}, None)
    assert msg.startswith("앱에 올렸습니다") and api._loaded.title == "밖에서" and api._rt.mapping["names"]["M1"] == "메모"
    api.save_settings({"mcp_level": "read"})
    assert newproject.via_mcp(api._mcp.file.parent, "거절", "LD X1\nOUT Y20", None, None, None).startswith("앱이 거절했습니다")


def test_write_project_without_app(tmp_path):
    import newproject
    (tmp_path / "settings.json").write_text(json.dumps({"recent": [{"path": "old.gxw"}], "theme": "dark"}), encoding="utf-8")
    p = newproject.write_project(tmp_path, 'a/b:c', "LD X0\nOUT Y20", {"inputs": {"x0": 0}, "outputs": {"Y20": 0}, "names": {"x0": "시작"}}, {"host": "127.0.0.1", "port": 504})
    assert p.name == "a_b_c.txt" and p.read_text(encoding="utf-8").endswith("OUT Y20\n")
    s = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert s["recent"][0]["path"] == str(p) and s["recent"][1]["path"] == "old.gxw" and s["fio_port"] == 504 and s["theme"] == "dark"
    m = json.loads((tmp_path / "maps" / newproject.map_file_name(str(p), p.stem)).read_text(encoding="utf-8"))
    assert m["inputs"] == {"X0": 0} and m["names"] == {"X0": "시작"}


def test_scene_settings_are_read_cleaned_and_written_without_touching_anything_else(tmp_path):
    extra = f"""<Object><Proxy PrefabName="Emitter" Key="{K}e1"><Position X="1" Y="0" Z="2" /></Proxy><BinaryOutput Name="IN | Emit" Key="{K}b1" />
    <Emitter MinTimeToEmit="1" MaxTimeToEmit="1" UpTo="1" RandomPartPosition="False" RandomPartOrientation="False">
      <Bases />
      <Parts RawMaterialBlue="True" />
    </Emitter></Object>
  <Object><Proxy PrefabName="DiffusePhotoelectricSensor" Key="{K}e2" /><BinaryInput Name="IN | Seen" Key="{K}b2" /><Sensor Range="0.7" /></Object>
  <Object><Proxy PrefabName="Remover" Key="{K}e3" /><Remover><Bases Pallet="True" /><Parts RawMaterialBlue="True" RawMaterialGreen="True" /></Remover></Object>
  <Drivers """
    p = tmp_path / "S.factoryio"
    p.write_bytes(b"\xef\xbb\xbf" + scene_xml().replace("<Drivers ", extra, 1).replace("\n", "\r\n").encode("utf-8"))
    st = factoryio.read_settings(p)
    assert [(i["id"], i["kind"], i["name"]) for i in st["items"]] == [("E1", "emitter", "IN | Emit"), ("S1", "sensor", "비전")][:1] + [(i["id"], i["kind"], i["name"]) for i in st["items"]][1:]
    em = st["items"][0]
    assert em["values"]["UpTo"] == "1" and em["parts"] == ["RawMaterialBlue"] and em["bases"] == [] and "RawMaterialGreen" in st["part_names"] and st["base_names"] == ["Pallet"]
    sid = next(i["id"] for i in st["items"] if i["name"] == "IN | Seen")
    assert "UpTo 1" in factoryio.settings_text(st) and "한계 1.6 m" in factoryio.settings_text(st)
    ch = factoryio.clean_setting_changes(st, [{"id": "e1", "field": "UpTo", "value": 0, "why": "하나만 나온다"}, {"id": "E1", "field": "UpTo", "value": 9999}, {"id": "E1", "field": "Position", "value": 1},
                                              {"id": "E1", "field": "RandomPartPosition", "value": False}, {"id": "E1", "field": "Parts", "value": ["RawMaterialGreen", "Banana"]},
                                              {"id": sid, "field": "Range", "value": 5}, {"id": sid, "field": "Range", "value": 1.2}, {"id": "Z9", "field": "UpTo", "value": 0}, "x"])
    assert [(c["id"], c["field"], c["old"], c["new"]) for c in ch] == [("E1", "UpTo", "1", "0"), ("E1", "Parts", "RawMaterialBlue", "RawMaterialGreen"), (sid, "Range", "0.7", "1.2")]
    before = p.read_bytes()
    w = factoryio.write_settings(p, ch)
    after = p.read_bytes()
    assert w["changed"] == 3 and Path(w["backup"]).read_bytes() == before and after[:3] == b"\xef\xbb\xbf" and after.count(b"\r\n") == before.count(b"\r\n")
    a, b = before.decode("utf-8-sig").split("\r\n"), after.decode("utf-8-sig").split("\r\n")
    assert len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 3 and 'UpTo="0"' in after.decode("utf-8-sig") and '<Parts RawMaterialGreen="True" />' in after.decode("utf-8-sig")
    assert '<Parts RawMaterialBlue="True" RawMaterialGreen="True" />' in after.decode("utf-8-sig")            # Remover의 것은 그대로
    assert factoryio.read_settings(p)["items"][0]["values"]["UpTo"] == "0" and factoryio.read_scene(p)["tags"] == factoryio.read_scene(Path(w["backup"]))["tags"]
    with pytest.raises(ValueError):
        factoryio.write_settings(p, factoryio.clean_setting_changes(factoryio.read_settings(p), [{"id": "E1", "field": "MinTimeToEmit", "value": 30}]))      # 최소가 최대보다 길다


def test_an_emitter_is_cloned_into_the_scene_and_wired_to_a_free_coil(tmp_path):
    """팔레트 Emitter 만들기: 있는 Emitter를 복제해 자리·열쇠·번호·내는 것만 바꾸고 드라이버의 새 코일에 잇는다 — 예전 태그는 그대로, 사본에만 쓸 수도 있다"""
    extra = f"""<Object Locked="False"><Proxy PrefabName="Emitter" Key="{K}e1"><Position X="8" Y="9" Z="16" /><Forward X="1" Y="0" Z="0" /></Proxy>
    <ComponentIO Index="116" CurrentOperatingMode="0" />
    <OperatingMode Description="$C_Emitter_OM_Default_NAME"><GroupIO Description="Default">
      <BinaryOutput Name="IN | Emit" Address="41" Key="{K}b1" OpenCircuit="False" />
    </GroupIO></OperatingMode>
    <Emitter MinTimeToEmit="8" MaxTimeToEmit="10" UpTo="1" RandomPartPosition="False" RandomPartOrientation="False">
      <Bases None="True" />
      <Parts RawMaterialBlue="True" />
    </Emitter>
  </Object>
  <Object><Proxy PrefabName="RollerConveyor2M" Key="{K}e4"><Position X="80" Y="4" Z="40" /><Forward X="1" Y="0" Z="0" /></Proxy><BinaryOutput Name="팔레트 적재 롤러" Address="42" Key="{K}b4" /></Object>
  <Drivers """
    p = tmp_path / "S.factoryio"
    xml = scene_xml().replace("<Drivers ", extra, 1).replace('BitOutputCount="3"', 'BitOutputCount="4"').replace("<NumericInput0", f'<BitOutput3 PointIOKey="{K}b4" /><NumericInput0')
    p.write_bytes(b"\xef\xbb\xbf" + xml.replace("\n", "\r\n").encode("utf-8"))      # 롤러의 태그는 코일 3에 이어져 있다
    before = factoryio.read_scene(p)
    spot = factoryio.pallet_spot(factoryio.read_layout(p))
    assert spot and spot["name"] == "팔레트 적재 롤러" and (spot["x"], spot["z"]) == (9.6, 5.0)      # 롤러(10, 5) 위, 들어오는 끝에서 0.6 m 안쪽
    assert "팔레트가 타는 줄" in spot["why"] and spot["chain"] == ["팔레트 적재 롤러"]
    copy = tmp_path / "S (emitter test).factoryio"
    orig = p.read_bytes()
    r = factoryio.add_emitter(p, spot["x"], spot["z"], out=copy)
    assert p.read_bytes() == orig and not list(tmp_path.glob("*.bak-*"))
    assert r["device"] == "Y24" and r["addr"] == 4 and r["backup"] == "" and p.read_bytes() != copy.read_bytes()     # 원본은 그대로, 사본에는 백업을 안 만든다
    sc = factoryio.read_scene(copy)
    new = [t for t in sc["tags"]["outputs"] if t["name"] == "팔레트 투입 (Emit)"]
    assert new and new[0]["addr"] == 4 and new[0]["part"] == "Emitter"
    assert [(t["addr"], t["key"]) for t in sc["tags"]["outputs"] if t["key"] != new[0]["key"]] == [(t["addr"], t["key"]) for t in before["tags"]["outputs"]]
    text = copy.read_bytes().decode("utf-8-sig")
    assert text.count('PrefabName="Emitter"') == 2 and 'ComponentIO Index="117"' in text and 'Address="43"' in text and '<Bases Pallet="True" />' in text and '<Parts None="True" />' in text
    assert 'BitOutputCount="5"' in text and "<BitOutput4 PointIOKey=" in text and "\r\n" in text
    em = [q for q in factoryio.read_layout(copy)["parts"] if q["prefab"] == "Emitter"]
    assert len(em) == 2 and (em[1]["x"], em[1]["z"]) == (9.625, 5.0)      # 1/8 m 칸에 맞춘 자리(정수여야 Factory IO가 연다)
    st = [i for i in factoryio.read_settings(copy)["items"] if i["kind"] == "emitter"]
    assert st[1]["bases"] == ["Pallet"] and st[0]["bases"] == ["None"] and st[1]["values"]["UpTo"] == "0"
    with pytest.raises(ValueError):
        factoryio.add_emitter(copy, 1, 1, base="Nope")
    plain = tmp_path / "P.factoryio"
    plain.write_text(scene_xml(), encoding="utf-8")
    with pytest.raises(ValueError):
        factoryio.add_emitter(plain, 1, 1)                    # 본뜰 Emitter가 없는 장면
