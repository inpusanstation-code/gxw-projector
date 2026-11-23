"""설비 세트 추론: 빠진 짝(움직이는 설비 앞의 센서 · 팔레트 줄 맨 앞의 Emitter · 줄 끝의 Remover)을 찾고, 그 장면의 같은 설비를 본떠 넣는다"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import combos  # noqa: E402
from gxw_ladder import factoryio  # noqa: E402
from test_factoryio import K, scene_xml  # noqa: E402


def obj(prefab, key, x, z, y=3, fwd=(1, 0), io="", extra=""):
    return (f'<Object Locked="False"><Proxy PrefabName="{prefab}" Key="{K}{key}"><Position X="{x * 8}" Y="{y}" Z="{z * 8}" /><Rotation X="0" Y="0.7071068" Z="0" W="0.7071068" />'
            f'<Forward X="{fwd[0]}" Y="0" Z="{fwd[1]}" /><Up X="0" Y="1" Z="0" /><Right X="{fwd[1]}" Y="0" Z="{-fwd[0]}" /></Proxy><ComponentIO Index="{100 + int(key, 16) % 50}" />{io}{extra}</Object>\n  ')


def scene(tmp_path):
    """벨트 A(0~4) → 벨트 B(4~8, 센서 있음) → 푸셔 / 벨트 C(세로, 4 m, 센서 없음 — 끝에 아무것도 없음) / 롤러(팔레트 줄) + 집게 / Emitter(원자재) · Remover 하나"""
    extra = (obj("BeltConveyor4M", "c1", 2, 0, io=f'<BinaryOutput Name="A 컨베이어" Address="50" Key="{K}d1" />')
             + obj("BeltConveyor4M", "c2", 6, 0, io=f'<BinaryOutput Name="B 컨베이어" Address="51" Key="{K}d2" />')
             + obj("DiffusePhotoelectricSensor", "c3", 5, 0.4, y=9, io=f'<BinaryInput Name="B 가운데" Address="20" Key="{K}d3" />', extra='<Sensor Range="0.7" />')
             + obj("Pusher", "c4", 8.6, 0.6, io=f'<BinaryOutput Name="푸셔" Address="52" Key="{K}d4" />')
             + obj("BeltConveyor4M", "c5", 20, 2, fwd=(0, 1), io=f'<BinaryOutput Name="C 컨베이어" Address="53" Key="{K}d5" />')
             + obj("RollerConveyor2M", "c6", 30, 1, fwd=(0, 1), y=2, io=f'<BinaryOutput Name="적재 롤러" Address="54" Key="{K}d6" />')
             + obj("TwoAxisPickNPlace", "c7", 31.5, 1, io=f'<BinaryOutput Name="집게" Address="55" Key="{K}d7" />')
             + obj("Emitter", "c8", 0.2, 0, y=9, io=f'<BinaryOutput Name="원자재 (Emit)" Address="56" Key="{K}d8" />',
                   extra='<Emitter MinTimeToEmit="5" MaxTimeToEmit="5" UpTo="0" RandomPartPosition="False" RandomPartOrientation="False"><Bases None="True" /><Parts RawMaterialBlue="True" /></Emitter>')
             + obj("Remover", "c9", 8.4, -1.5, y=1, io=f'<BinaryOutput Name="불량 회수" Address="57" Key="{K}d9" />', extra='<Remover><Bases Pallet="True" /><Parts RawMaterialBlue="True" /></Remover>')
             + "<Drivers ")
    wires = "".join(f'<BitOutput{3 + n} PointIOKey="{K}d{k}" />' for n, k in enumerate("12456789")) + f'<BitInput3 PointIOKey="{K}d3" />'
    xml = scene_xml().replace("<Drivers ", extra, 1).replace('BitInputCount="3" BitOutputCount="3"', 'BitInputCount="4" BitOutputCount="11"').replace("<NumericInput0", wires + "<NumericInput0")
    p = tmp_path / "S.factoryio"
    p.write_bytes(b"\xef\xbb\xbf" + xml.replace("\n", "\r\n").encode("utf-8"))
    return p


def test_missing_companions_are_inferred_from_the_layout(tmp_path):
    p = scene(tmp_path)
    lay, st = factoryio.read_layout(p), factoryio.read_settings(p)
    tmpl = combos.sensor_template(lay)
    assert tmpl and tmpl["lat"] == pytest.approx(-0.4) and tmpl["dy"] == pytest.approx(0.75)      # 본뜬 센서: 컨베이어 옆 0.4 m, 0.75 m 위
    found = {(o["kind"], o["name"]): o for o in combos.suggest(lay, st)}
    kinds = sorted(k for k, _n in found)
    assert kinds == ["emitter", "remover", "remover", "sensor", "sensor", "sensor"], sorted(found)
    assert ("emitter", "팔레트 투입 (Emit)") in found and "팔레트가 타는 줄" in found[("emitter", "팔레트 투입 (Emit)")]["why"]      # 롤러 = 팔레트 줄, 그 맨 앞
    sb = found[("sensor", "B 컨베이어 끝 감지")]                                                    # 푸셔 앞: B의 끝(8)에서 0.35 앞, 본뜬 센서와 같은 쪽 옆
    assert (sb["x"], sb["z"]) == (7.65, pytest.approx(0.4)) and "Pusher" in sb["why"] and sb["turn"] == 0
    sc = found[("sensor", "C 컨베이어 끝 감지")]                                                    # 세로 컨베이어: 90° 돌려서, 옆으로
    assert sc["turn"] == pytest.approx(-90) and (sc["x"], sc["z"]) == (pytest.approx(19.6), 3.65) and "센서가 하나도 없습니다" in sc["why"]
    assert ("remover", "C 컨베이어 끝 회수") in found                                                # C가 끝나는 곳 뒤에 아무것도 없다
    assert ("remover", "적재 롤러 끝 회수") in found and ("sensor", "A 컨베이어 끝 감지") in found      # 롤러 뒤에도 아무것도 없다 · A도 센서 없는 4 m 컨베이어
    assert ("remover", "B 컨베이어 끝 회수") not in found and ("remover", "A 컨베이어 끝 회수") not in found   # B 뒤에는 푸셔·Remover가, A 뒤에는 B가 있다
    assert "설비 세트" in combos.sets_text(lay) and "Pusher" in combos.sets_text(lay) and "임의로 정한다" in combos.sets_text(lay)


def test_found_parts_are_cloned_in_wired_and_nothing_is_suggested_twice(tmp_path):
    p = scene(tmp_path)
    before = factoryio.read_scene(p)
    found = combos.suggest(factoryio.read_layout(p), factoryio.read_settings(p))
    copy = tmp_path / "S (시험).factoryio"
    r = factoryio.add_parts(p, found, out=copy)
    assert len(r["added"]) == 6 and r["backup"] == "" and not list(tmp_path.glob("*.bak-*"))
    sc = factoryio.read_scene(copy)
    assert len(sc["tags"]["inputs"]) == len(before["tags"]["inputs"]) + 3 and len(sc["tags"]["outputs"]) == len(before["tags"]["outputs"]) + 3
    old = {t["key"] for tb in before["tags"].values() for t in tb}
    assert all((t["addr"], t["key"]) in [(q["addr"], q["key"]) for q in sc["tags"][tb]] for tb in before["tags"] for t in before["tags"][tb])      # 예전 태그는 그대로
    new_in = [t for t in sc["tags"]["inputs"] if t["key"] not in old]
    assert sorted(t["name"] for t in new_in) == ["A 컨베이어 끝 감지", "B 컨베이어 끝 감지", "C 컨베이어 끝 감지"] and {t["addr"] for t in new_in} == {4, 5, 9}      # 빈 칸(9)부터 쓰고 모자라면 개수를 늘린다
    text = copy.read_bytes().decode("utf-8-sig")
    assert text.count('PrefabName="DiffusePhotoelectricSensor"') == 4 and text.count('PrefabName="Emitter"') == 2 and '<Bases Pallet="True" />' in text
    lay2 = factoryio.read_layout(copy)
    turned = [q for q in lay2["parts"] if q["prefab"] == "DiffusePhotoelectricSensor" and abs(q["x"] - 19.6) < 0.1][0]      # 넣을 때 1/8 m 칸에 맞춘다(19.6 → 19.625)
    assert (round(turned["fx"], 3), round(turned["fz"], 3)) == (0, 1)                             # 세로 컨베이어의 센서는 90° 돌아 있다
    assert combos.suggest(lay2, factoryio.read_settings(copy)) == []                               # 넣고 나면 더 찾지 않는다
    with pytest.raises(ValueError):
        factoryio.add_parts(p, [{"prefab": "StackerCrane", "x": 1, "z": 1}])                       # 본뜰 것이 없는 종류


def test_new_parts_go_after_the_last_object_with_increasing_component_numbers(tmp_path):
    """Factory IO는 ComponentIO Index가 파일 순서대로 늘어나야 읽는다 — 새 설비를 가운데 끼우면 그 자리에서 읽기를 멈춘다(사용자 장면이 그렇게 망가졌다)"""
    import re
    p = scene(tmp_path)
    found = combos.suggest(factoryio.read_layout(p), factoryio.read_settings(p))
    out = tmp_path / "O.factoryio"
    factoryio.add_parts(p, found, out=out)
    text = out.read_bytes().decode("utf-8-sig")
    objs = re.findall(r"<Object\b[^>]*>.*?</Object>", text, flags=re.S)
    old_n = len(re.findall(r"<Object\b[^>]*>.*?</Object>", p.read_bytes().decode("utf-8-sig"), flags=re.S))
    assert all(any(n in o for n in ("끝 감지", "끝 회수", "팔레트 투입")) for o in objs[old_n:]) and len(objs) == old_n + len(found)      # 새 것은 모두 맨 뒤에
    assert not any(n in o for o in objs[:old_n] for n in ("끝 감지", "끝 회수", "팔레트 투입"))
    # ComponentIO Index는 설비 종류마다 따로 — 새 것은 같은 종류의 가장 큰 번호 다음부터, 같은 종류 안에서 겹치지 않게
    pref = lambda o: re.search(r'PrefabName="([^"]+)"', o).group(1)      # noqa: E731
    idx = lambda o: int(m.group(1)) if (m := re.search(r'<ComponentIO Index="(-?\d+)"', o)) else None      # noqa: E731
    for o in objs[old_n:]:
        same_old = [idx(x) for x in objs[:old_n] if pref(x) == pref(o) and (idx(x) or -1) >= 0]
        same_new = [idx(x) for x in objs[old_n:] if pref(x) == pref(o)]
        if idx(o) is not None and idx(o) >= 0:
            assert idx(o) > max(same_old or [0]) and len(set(same_new)) == len(same_new)
    assert not [v for o in objs[old_n:] if (m := re.search(r'<Position X="([^"]+)" Y="([^"]+)" Z="([^"]+)"', o)) for v in m.groups() if "." in v]      # 자리는 정수(1/8 m 칸) — 소수면 Factory IO가 장면을 못 연다
