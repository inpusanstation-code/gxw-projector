"""flowgen: idle_outs — 0단계에만 켜고 연속 투입(M998)에도 늘 켜지지 않는다"""
import flowgen

SCENE = {"tags": {"inputs": [{"device": "X1", "name": "start"}, {"device": "X2", "name": "end"}],
                  "outputs": [{"device": "Y20", "name": "emit"}, {"device": "Y21", "name": "feed belt"}, {"device": "Y22", "name": "belt"}],
                  "input_registers": [], "holding_registers": []}}


def test_idle_outs_not_forced_by_continuous():
    spec = {"auto_start": True, "start": "X1", "end": "X2", "start_outs": ["Y20"], "idle_outs": ["Y21"], "always_on": ["Y21"],
            "steps": [{"name": "a", "outs": ["Y21", "Y22"], "until": {"type": "on", "dev": "X2"}}]}
    norm = flowgen.normalize(spec, SCENE)
    assert norm["idle_outs"] == ["Y21"] and "Y21" not in norm["always_on"]
    il = flowgen.build_il(norm, SCENE)["il"].splitlines()
    i20 = il.index("OUT Y20")
    i21 = il.index("OUT Y21")
    assert "OR M998" in il[i20 - 4:i20]                     # Emitter는 연속 투입이면 늘
    blk = il[il.index('NOTE "출력 feed belt"'):i21]
    assert "OR M998" not in blk and "LD= D200 K0" in blk and "OR= D200 K1" in blk


def test_feed_cont_sets_m998_every_scan():
    spec = {"auto_start": True, "start": "X1", "end": "X2", "start_outs": ["Y20"], "feed_cont": True,
            "steps": [{"name": "a", "outs": ["Y21"], "until": {"type": "on", "dev": "X2"}}]}
    il = flowgen.build_il(flowgen.normalize(spec, SCENE), SCENE)["il"].splitlines()
    i = il.index("SET M998")
    assert il[i - 2:i] == ["LD M999", "ORI M999"]


def test_line_start_when_condition():
    sc = {"tags": dict(SCENE["tags"], input_registers=[{"device": "D28", "name": "vision"}])}
    spec = {"auto_start": True, "steps": [{"name": "a", "outs": ["Y20"], "until": {"type": "time", "sec": 1}}],
            "lines": [{"name": "초록", "start_when": {"type": "cmp", "dev": "D28", "op": "=", "value": 4},
                       "steps": [{"name": "꺾기", "outs": ["Y22"], "until": {"type": "time", "sec": 1.5}}]}]}
    norm = flowgen.normalize(spec, sc)
    il = flowgen.build_il(norm, sc)["il"].splitlines()
    i = il.index("AND= D221 K0")
    assert il[i + 1] == "AND= D28 K4" and il[i + 2] == "MOV K1 D220"


def test_cont_outs_run_whenever_continuous():
    spec = {"auto_start": True, "start": "X1", "end": "X2", "cont_outs": ["Y21", "Y22"],
            "steps": [{"name": "a", "outs": ["Y21"], "until": {"type": "on", "dev": "X2"}}]}
    il = flowgen.build_il(flowgen.normalize(spec, SCENE), SCENE)["il"].splitlines()
    b21 = il[il.index('NOTE "출력 feed belt"'):il.index("OUT Y21")]
    assert "OR M998" in b21
    b22 = il[il.index('NOTE "출력 belt"'):il.index("OUT Y22")]
    assert b22[1] == "LD M998"                                  # 단계에서 안 쓰는 것도

