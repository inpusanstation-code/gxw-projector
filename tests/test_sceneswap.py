"""하던 작업은 그대로 두고 Factory IO 장면만 다른 파일로(Api.scene_swap): 래더 · I/O 매핑 · 공정 설계 · 흐름도가 새 장면 몫으로 따라온다."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))

from test_designfix import SPEC  # noqa: E402
from test_factoryio import scene_xml  # noqa: E402
from test_worksave import api  # noqa: E402,F401


def test_swap_scene_keeps_ladder_design_and_flow(api, tmp_path):  # noqa: F811
    import matflow
    old = tmp_path / "S.factoryio"
    old.write_text(scene_xml(), encoding="utf-8")
    new = tmp_path / "moved" / "S_edited.factoryio"
    new.parent.mkdir()
    new.write_text(scene_xml(), encoding="utf-8")                                # 다른 곳에서 고쳐 온 장면(다른 경로 · 다른 이름)
    assert api.new_project("Line", "LD X0\nOUT Y20\n", str(old), {"Y20": "벨트"})["ok"]
    assert api.apply_il("LD X0\nAND X1\nOUT Y20\n")["ok"]
    assert api.scene_spec_save(str(old), SPEC)["ok"]
    matflow.save_cfg(tmp_path, str(old), {"ops": {"k": "sort"}})
    before_map = {k: dict(api._rt.mapping.get(k) or {}) for k in ("inputs", "outputs")}
    assert api._spec_load(str(new)) is None                                      # 새 장면에는 아직 아무것도 없다

    r = api.scene_swap(str(new))
    assert r["ok"] and r["scene"] == str(new) and r["old"] == str(old), r
    assert {"공정 설계", "흐름도"} <= set(r["copied"]) and not r["missing"]
    assert api._rt.mapping["scene"] == str(new) and api._rt.mapping["names"]["Y20"] == "벨트"
    assert {k: dict(api._rt.mapping.get(k) or {}) for k in ("inputs", "outputs")} == before_map       # I/O 매핑은 그대로
    assert [str(i) for i in api._loaded.instructions if not str(i).startswith("NOTE")] == ["LD X0", "AND X1", "OUT Y20"]   # 고친 래더 그대로
    assert api._spec_load(str(new))["steps"][0]["name"] == "이송"                # 설계가 새 장면 몫으로
    assert matflow.load_cfg(tmp_path, str(new))["ops"] == {"k": "sort"}          # 흐름도도
    assert api._spec_load(str(old))["steps"][0]["name"] == "이송"                # 예전 장면 것은 그대로 남는다(되돌아갈 수 있게)
    scene, spec = api._design()
    assert scene == str(new) and isinstance(spec, dict)                          # 설계가 있는 프로젝트로 읽힌다
    assert not api.scene_swap(str(new))["ok"]                                    # 같은 파일로는 안 바꾼다

    # 새 장면에 이미 설계가 있었으면 백업해 두고 하던 작업의 것으로
    third = tmp_path / "T.factoryio"
    third.write_text(scene_xml(), encoding="utf-8")
    other = json.loads(json.dumps(SPEC)); other["steps"][0]["name"] = "다른 설계"
    api._spec_file(str(third)).write_text(json.dumps(other, ensure_ascii=False), encoding="utf-8")
    r = api.scene_swap(str(third))
    assert r["ok"] and "공정 설계" in r["kept"] and api._spec_load(str(third))["steps"][0]["name"] == "이송"
    assert list(api._spec_file(str(third)).parent.glob(api._spec_file(str(third)).name + ".bak-swap-*"))


def test_swap_to_scene_missing_a_device_still_reads_the_design(api, tmp_path):  # noqa: F811
    """새 장면에서 설비가 빠져 설계가 쓰는 장치가 없어도 '설계 없음'이 되지 않는다 — 그 장치만 걷어 내고 나머지는 그대로"""
    import flowauto
    import flowgen
    from gxw_ladder import factoryio
    old = tmp_path / "S.factoryio"
    old.write_text(scene_xml(), encoding="utf-8")
    sc = factoryio.read_scene(str(old))
    outs = sorted(flowgen.devices(sc)["outputs"])
    assert len(outs) >= 2
    spec = json.loads(json.dumps(SPEC))
    spec["cont_outs"] = [outs[0], "Y9F"]                                          # Y9F = 이 장면에 없는 장치(다른 곳에서 뺀 설비)
    spec["steps"][0]["outs"] = list(spec["steps"][0].get("outs") or []) + ["Y9F"]
    new, did = flowauto.prune_missing(spec, sc)
    assert did and "Y9F" not in json.dumps(new) and outs[0] in new["cont_outs"]
    flowgen.normalize(new, sc)                                                    # 걷어 낸 설계는 읽힌다
    assert new["steps"][0]["name"] == spec["steps"][0]["name"] and len(new["steps"]) == len(spec["steps"])
    assert flowauto.prune_missing(new, sc)[1] == []                               # 다시 해도 더 빼지 않는다


def _swapped_xml():
    """같은 장면인데 액추에이터 둘(Start light · 컨베이어)의 주소가 서로 바뀐 것"""
    from test_factoryio import K
    x = scene_xml()
    a = f'<BitOutput0 PointIOKey="{K}4" /><BitOutput1 PointIOKey="{K}5" />'
    assert a in x
    return x.replace(a, f'<BitOutput0 PointIOKey="{K}5" /><BitOutput1 PointIOKey="{K}4" />')


def test_swap_asks_when_addresses_moved_and_follows_the_equipment(api, tmp_path):  # noqa: F811
    """주소가 달라진 태그가 있으면 먼저 묻고, '설비 따라가기'면 래더·설계·매핑의 장치가 같은 설비를 계속 가리킨다(번호는 새 주소로)"""
    import sceneswap
    from gxw_ladder import factoryio
    old = tmp_path / "S.factoryio"
    old.write_text(scene_xml(), encoding="utf-8")
    new = tmp_path / "S2.factoryio"
    new.write_text(_swapped_xml(), encoding="utf-8")
    a, b = factoryio.read_scene(str(old)), factoryio.read_scene(str(new))
    conv_old = next(t["device"] for t in a["tags"]["outputs"] if t["name"] == "컨베이어")
    conv_new = next(t["device"] for t in b["tags"]["outputs"] if t["name"] == "컨베이어")
    lamp_old = next(t["device"] for t in a["tags"]["outputs"] if t["name"] == "Start light")
    assert conv_old != conv_new and conv_new == lamp_old                          # 둘이 자리를 바꿨다
    assert api.new_project("Line", f"LD X0\nOUT {conv_old}\nLD X1\nOUT {lamp_old}\n", str(old), {conv_old: "벨트"})["ok"]
    spec = json.loads(json.dumps(SPEC).replace("Y21", conv_old))
    spec["always_on"] = [conv_old]
    assert api.scene_spec_save(str(old), spec)["ok"]

    r = api.scene_swap(str(new))
    assert r["ok"] and r["need_choice"] and r["n_moved"] == 2 and "컨베이어" in r["text"]
    assert api._rt.mapping["scene"] == str(old)                                   # 고르기 전에는 아무것도 안 바뀐다

    r = api.scene_swap(str(new), "follow")
    assert r["ok"] and r["mode"] == "follow" and r["renamed"] == 2, r
    il = [str(i) for i in api._loaded.instructions if not str(i).startswith("NOTE")]
    assert f"OUT {conv_new}" in il and il.index(f"OUT {conv_new}") == il.index("LD X0") + 1   # X0가 켜던 것은 여전히 컨베이어(번호만 새 주소)
    m = api._rt.mapping
    assert m["scene"] == str(new) and m["names"].get(conv_new) == "벨트"
    addr = {t["device"]: t["addr"] for t in b["tags"]["outputs"]}
    assert m["outputs"][conv_new] == addr[conv_new]
    assert conv_new in api._spec_load(str(new))["always_on"]                      # 설계도 같은 설비를
    assert conv_old in api._spec_load(str(old))["always_on"]                      # 예전 장면 몫은 그대로

    # 서로 바꾼 것도 한 번에 옮겨 적는다
    assert sceneswap.rename_il("OUT Y20\nMOV K4Y21 D0\nNOTE Y20 그대로\nLD D16.0", {"Y20": "Y21", "Y21": "Y20", "D16": "D17"}) == "OUT Y21\nMOV K4Y20 D0\nNOTE Y20 그대로\nLD D17.0"
    assert sceneswap.rename_obj({"outs": ["Y20", "Y21"], "until": {"dev": "D16.0"}, "name": "Y20 컨베이어"}, {"Y20": "Y21", "Y21": "Y20", "D16": "D17"}) == {"outs": ["Y21", "Y20"], "until": {"dev": "D17.0"}, "name": "Y20 컨베이어"}


def test_swap_keep_addresses_leaves_ladder_alone(api, tmp_path):  # noqa: F811
    old = tmp_path / "S.factoryio"
    old.write_text(scene_xml(), encoding="utf-8")
    new = tmp_path / "S2.factoryio"
    new.write_text(_swapped_xml(), encoding="utf-8")
    assert api.new_project("Line", "LD X0\nOUT Y21\n", str(old))["ok"]
    before = dict(api._rt.mapping["outputs"])
    r = api.scene_swap(str(new), "keep")
    assert r["ok"] and r["mode"] == "keep" and r["renamed"] == 0
    assert [str(i) for i in api._loaded.instructions if not str(i).startswith("NOTE")] == ["LD X0", "OUT Y21"]
    assert dict(api._rt.mapping["outputs"]) == before and api._rt.mapping["scene"] == str(new)
