"""검증된 판(proven.py) — 끝까지 돈 줄을 적어 두고, 그것을 건드리는 고침을 가려낸다."""
import copy

import proven


def _spec():
    step = lambda n, sec=1: {"name": n, "outs": ["Y1"], "until": {"type": "time", "sec": sec}}      # noqa: E731
    return {"start": "X1", "steps": [step("a"), step("b")], "cont_outs": ["Y5", "Y6"], "always_on": [], "rules": [{"when": {"type": "on", "dev": "X0"}, "outs": ["Y24"]}],
            "lines": [{"name": "Lid", "start": "X3", "steps": [step("p"), step("q"), step("r")]}, {"name": "Pal", "start": "X4", "steps": [step("s"), step("t")]}]}


def _run(w, spec, name, n, times, t=0.0):
    ch = False
    for _ in range(times):
        for k in list(range(1, n + 1)) + [0]:
            t += 1
            ch = w.feed(spec, {name: k}, t) or ch
    return ch


def test_two_full_cycles_prove_a_line_and_a_reset_midway_does_not():
    s, w = _spec(), proven.Watch()
    w.feed(s, {"Lid": 0, "Pal": 0, proven.MAIN: 0}, 0)
    for k in (1, 2, 0, 1, 2, 0, 1, 2, 0):                     # 2단계에서 0으로 = 한도에 걸려 처음으로(끝까지 간 것이 아니다) — 마지막 단계가 시간이어도 3단계 가운데 2단계는 n-1
        w.feed(s, {"Lid": k}, 1)
    assert "Lid" in w.proven                                   # n-1에서 끝난 것도 마지막이 짧은 시간 단계면 한 바퀴로 본다(0.1초 표본이 놓친다)
    s2 = copy.deepcopy(s); s2["lines"][0]["steps"][2]["until"] = {"type": "on", "dev": "X9"}
    w2 = proven.Watch(); w2.feed(s2, {"Lid": 0}, 0)
    for k in (1, 2, 0, 1, 2, 0, 1, 2, 0):
        w2.feed(s2, {"Lid": k}, 1)
    assert "Lid" not in w2.proven                              # 마지막 단계가 센서를 기다리는 줄은 그 단계를 봐야 한다
    assert _run(w2, s2, "Lid", 3, 2) and w2.proven["Lid"]["line"]["steps"][2]["until"]["dev"] == "X9"


def test_top_is_proven_when_three_lines_ran_and_touching_proven_things_is_reported():
    s, w = _spec(), proven.Watch()
    w.feed(s, {"Lid": 0, "Pal": 0, proven.MAIN: 0}, 0)
    _run(w, s, "Lid", 3, 2); _run(w, s, "Pal", 2, 2); _run(w, s, proven.MAIN, 2, 2)
    p = w.proven
    assert {"Lid", "Pal", proven.MAIN, "@top"} <= set(p)
    assert proven.diff(s, p)["changed"] == 0
    # 덧붙이기만 한 고침(새 줄 · 새 규칙 · 늘 켜기에 더하기)은 건드린 것이 아니다
    add = copy.deepcopy(s)
    add["lines"].append({"name": "우회", "start_when": {"type": "on", "dev": "XA"}, "steps": [{"name": "x", "outs": ["Y9"], "until": {"type": "time", "sec": 1}}]})
    add["rules"].append({"when": {"type": "on", "dev": "XA"}, "outs": ["Y9"]}); add["cont_outs"].append("Y7")
    assert proven.touched(s, add, p) == []
    # 잘 돌던 줄의 단계 · 늘 켜기에서 빼기 · 규칙 바꾸기는 걸린다
    bad = copy.deepcopy(s)
    bad["lines"][0]["steps"][1]["until"] = {"type": "on", "dev": "X3"}; bad["cont_outs"].remove("Y6")
    bad["rules"][0]["when"] = {"type": "all", "conds": [{"type": "on", "dev": "X0"}, {"type": "off", "dev": "X2"}]}
    hit = proven.touched(s, bad, p)
    assert any("Lid" in h and "단계 2" in h for h in hit) and any("Y6" in h for h in hit) and any("Y24" in h for h in hit) and len(hit) == 3
    # 이미 달라져 있는 줄(검증된 판 그대로가 아님)을 또 고치는 것은 막지 않는다
    assert not any("Lid" in h for h in proven.touched(bad, s, p))
    # 견주기 + 그 부분만 되돌리기
    d = proven.diff(bad, p)
    assert [r["name"] for r in d["lines"] if r["state"] == "changed"] == ["Lid"] and d["top"]["cont_outs"]["removed"] == ["Y6"] and d["top"]["rules"]["n"] == [1, 1]
    import flowauto
    ops, did = proven.restore_ops(bad, p, ["all"])
    back = flowauto.apply_ops(bad, ops)
    assert proven.diff(back, p)["changed"] == 0 and len(back["rules"]) == 1 and len(did) == 3
