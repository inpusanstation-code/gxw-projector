"""흐름도에서 고른 '적재할 창고' → 설계의 창고 분류 규칙(whstore.plan) — AI 없이 앱이 바로"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import flowauto  # noqa: E402
import whstore  # noqa: E402

CRANES = [{"key": "W1", "name": "Warehouse", "devs": {"D100"}}, {"key": "W2", "name": "Warehouse 2", "devs": {"D116"}}]


def spec_with(rules, default=0):
    tg = [{"line": "북쪽(크레인 1)", "label": "크레인 1", "base": []}, {"line": "남쪽(크레인 2)", "label": "크레인 2", "base": []}, {"line": "출고(Remover)", "label": "Remover 출고", "base": []}]
    return {"steps": [], "stackers": [{"name": "크레인 1", "target": "D100"}, {"name": "크레인 2", "target": "D116"}],
            "lines": [{"name": t["line"], "steps": [], "start_when": {"type": "all", "conds": [{"type": "cmp", "dev": "D700", "op": "=", "value": i}]}} for i, t in enumerate(tg)],
            "sorts": [{"name": "창고 분류", "default": default, "rules": []}],
            "ui": {"sorts": [{"name": "창고 분류", "targets": tg, "alts": {}, "rules": rules, "default": default, "reader": ""}]}}


VISION = [{"terms": [{"dev": "D5", "test": ">=", "value": 7}], "to": 1}]            # 금속 → 크레인 2, 그 밖 → 크레인 1
RFID = [{"terms": [{"dev": "D16", "test": "even"}], "to": 0}]                        # RFID 짝수 → 크레인 1


def W(color, want):
    return {"color": color, "want": want}


def test_info_reads_what_the_ladder_does():
    inf = whstore.info(spec_with(VISION), CRANES)
    assert [t["crane"] for t in inf["targets"]] == ["W1", "W2", None] and inf["targets"][2]["out"]
    assert inf["codes"] == "D5" and inf["by_color"] == {"Blue": "W1", "Green": "W1", "Metal": "W2"} and inf["uniform"] is None
    r = whstore.info(spec_with(RFID, 1), CRANES)
    assert r["codes"] is None and r["by_color"] == {} and r["rules"] == 1               # RFID 번호로는 재료를 모른다
    assert whstore.info(spec_with([], 1), CRANES)["uniform"] == "W2"


def test_per_material_choice_becomes_a_rule_and_clearing_restores():
    spec = spec_with(VISION)
    inf = whstore.info(spec, CRANES)
    p = whstore.plan(spec, inf, [W("Blue", "W2")])
    assert p["kind"] == "direct"
    new = flowauto.apply_ops(spec, p["ops"])
    i2 = whstore.info(new, CRANES)
    assert i2["by_color"] == {"Blue": "W2", "Green": "W1", "Metal": "W2"}             # 고른 색만 바뀌고 나머지는 예전 기준 그대로
    assert whstore.plan(new, i2, [W("Blue", "W2")])["kind"] == "none"                  # 같은 선택으로는 다시 만들지 않는다
    back = whstore.plan(new, i2, [])
    b = flowauto.apply_ops(new, back["ops"])
    assert json.dumps(b["ui"]["sorts"], sort_keys=True) == json.dumps(spec["ui"]["sorts"], sort_keys=True) and "wh_auto" not in b["ui"]
    assert whstore.plan(spec, inf, [W("Metal", "W2")])["kind"] == "none"               # 지금 래더와 같은 선택


def test_all_to_one_warehouse_and_no_store():
    spec = spec_with(RFID, 1)
    inf = whstore.info(spec, CRANES)
    p = whstore.plan(spec, inf, [W("Blue", "W2"), W("Green", "W2")])                   # 고른 것이 모두 한 창고 → 모두 그리로
    new = flowauto.apply_ops(spec, p["ops"])
    assert p["kind"] == "direct" and whstore.info(new, CRANES)["uniform"] == "W2" and new["ui"]["wh_auto"]["rules"] == RFID
    n = whstore.plan(spec, inf, [W(None, "none")])                                     # 적재하지 않음 → 출고 쪽
    assert whstore.info(flowauto.apply_ops(spec, n["ops"]), CRANES)["uniform"] == "none"


def test_mixed_choice_without_a_material_sensor_goes_to_ai():
    spec = spec_with(RFID, 1)
    p = whstore.plan(spec, whstore.info(spec, CRANES), [W("Blue", "W1"), W("Green", "W2")])
    assert p["kind"] == "ai" and "RFID" in p["why"] and p["ask"]
    assert whstore.plan(spec, None, [W("Blue", "W1")])["kind"] == "ai" and whstore.plan(spec, None, [])["kind"] == "none"
