"""시험은 이 PC에 켜져 있는 진짜 Factory IO·장면 폴더를 보지 않는다 (필요한 시험이 가짜를 넣는다)"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def no_real_factoryio(tmp_path, monkeypatch):
    from gxw_ladder import factoryio
    monkeypatch.setattr(factoryio, "find_process", lambda: {"running": False, "pid": None, "ports": []})
    monkeypatch.setattr(factoryio, "scene_dir", lambda: tmp_path / "no-scenes")
