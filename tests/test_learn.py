"""AI 해설(학습) — 래더 우클릭의 '자세히 설명' · 설비로 이동 · QA AI와 역할 분리"""
from pathlib import Path
from types import SimpleNamespace

import prompts
import qaagent
import tutor
from gxw_ladder import factoryio

WEB = Path(__file__).resolve().parent.parent / "web"


def test_roles_do_not_overlap():
    assert "teaching only" in prompts.tutor_system("beginner")
    assert "학습용 해설은 하지 않는다" in qaagent.PLAYBOOK
    assert "agent-ok" not in (WEB / "app.js").read_text(encoding="utf-8")      # QA 밖의 입력칸이 공장 AI로 가지 않는다
    assert "detail" in prompts.TUTOR_TASKS and "detail" in tutor.TOPIC_IDS


def test_opc_devices_by_tag_name(monkeypatch):
    lay = {"parts": [{"prefab": "Conveyor", "tags": [], "opc": ["Z1_CONV"]},
                     {"prefab": "Sensor", "tags": [{"table": "inputs", "addr": 3, "device": "X3"}], "opc": ["S"]}]}
    monkeypatch.setattr(factoryio, "read_layout", lambda p: lay)
    m = {"scene": "a.factoryio", "inputs": {"X10": 3}, "opc_tags": [{"name": "Z1_CONV", "dev": "Y41"}]}
    r = tutor.project_layout(SimpleNamespace(_rt=SimpleNamespace(mapping=m)))
    assert [p["devs"] for p in r["parts"]] == [["Y41"], ["X10"]]


def test_opc_camera_rewires_one_item(tmp_path, monkeypatch):
    from gxw_ladder import sceneguard
    monkeypatch.setattr(sceneguard, "_log_dir", None, raising=False)
    f = tmp_path / "a.factoryio"
    src = ('<FactoryIO><Drivers CameraIndexOutputKey="cam-key"><OPCClientDA><Item0 InputPointIOKey="0" OutputPointIOKey="k0" ItemName="ns=2;s=Z1" ItemDisplayName="Z1" />'
           '<Item1 InputPointIOKey="0" OutputPointIOKey="k1" ItemName="ns=2;s=Z13" ItemDisplayName="Z13" /></OPCClientDA></Drivers></FactoryIO>')
    f.write_bytes(src.encode())
    factoryio.opc_camera(f, "Z13")
    out = f.read_bytes().decode()
    assert out == src.replace('"k1" ItemName="ns=2;s=Z13" ItemDisplayName="Z13"', '"cam-key" ItemName="ns=2;s=GXW_CAMERA" ItemDisplayName="GXW_CAMERA"')
