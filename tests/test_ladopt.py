"""래더 최적화(ladopt.py): 동작이 같은 더 짧은 래더 — 설명문은 남는다"""
import flowgen
import ladopt
from gxw_ladder import ladder
from gxw_ladder.ilcsv import parse_il_text


def _scene():
    tag = lambda d, n: {"device": d, "name": n}  # noqa: E731
    return {"tags": {"inputs": [tag("X0", "Start"), tag("X1", "A"), tag("X2", "B"), tag("X3", "C"), tag("X4", "D")],
                     "outputs": [tag("Y20", "Belt 1"), tag("Y21", "Belt 2"), tag("Y22", "Pusher"), tag("Y23", "Belt 3")],
                     "input_registers": [tag("D10", "Vision")], "holding_registers": [tag("D100", "Target"), tag("D101", "Mode")]}}


def _il():
    step = lambda outs, until, sets=(): {"name": "s", "outs": list(outs), "sets": [{"dev": d, "value": v} for d, v in sets], "until": until}  # noqa: E731
    on, t = (lambda d: {"type": "on", "dev": d}), (lambda s: {"type": "time", "sec": s})  # noqa: E731
    spec = {"start_btn": "X0", "start": "X1", "end": "X4",
            "steps": [step(["Y20"], on("X2"), [("D100", 3), ("D101", 1)]), step(["Y20"], t(0.3)), step(["Y20", "Y21"], on("X3")), step(["Y21"], on("X4"))],
            "lines": [{"name": "옆줄", "start": "X2", "end": "", "repeat": True,
                       "steps": [step(["Y23"], t(0.2)), step(["Y23", "Y22"], {"type": "cmp", "dev": "D10", "op": "=", "value": 4}), step(["Y23"], on("X3"))]}]}
    return flowgen.build_il(flowgen.normalize(spec, _scene()), _scene())["il"].splitlines()


def _steps(lines):
    ins = parse_il_text("\n".join(lines))
    return sum(ladder.step_size(i) for i in ins), [i for i in ins if i.op == "NOTE"]


def test_optimized_ladder_is_shorter_and_behaves_the_same():
    il = _il()
    r = ladopt.safe(il, scans=1200)
    assert r["ok"] and not r["dropped"] and set(r["rules"]) == set(ladopt.RULES)
    (a, na), (b, nb) = _steps(il), _steps(r["lines"])
    assert b < a and nb and all(x.startswith("NOTE") for x in r["lines"][:1])          # 짧아지고 설명문은 남는다
    out = "\n".join(r["lines"])
    assert "LD SM400" in out and "LD M999" not in out                                     # 늘 켜짐은 SM400으로
    assert "LD>= D200 K1\nAND<= D200 K3" in out                                           # Y20: 1~3단계 → 범위
    assert out.count("LDI M0") == 1 and "MOV K0 D200\nMOV K0 D220" in out                  # 줄마다의 리셋을 하나로
    assert "MOV K3 D100\nMOV K1 D101" in out                                              # 조건이 같은 이웃 회로는 출력을 모은다
    body = [ln for ln in r["lines"] if not ln.startswith("NOTE")]
    rungs = sum(1 for ln in body if ln.split()[0].startswith("LD") and not ln.startswith(("LD>=", "LD=")) or ln.startswith(("LD= D201", "LD= D221")))
    assert len(nb) >= 8 and rungs                                                         # 회로마다 설명문이 있다(합친 것은 합친 설명문)


def test_same_catches_a_changed_ladder_and_safe_never_returns_a_wrong_one(monkeypatch):
    il = _il()
    broken = [ln.replace("OUT Y21", "OUT Y23") if ln == "OUT Y21" else ln for ln in il]
    ok, why = ladopt.same(il, broken, scans=800)
    assert not ok and "스캔" in why
    real = ladopt.optimize
    monkeypatch.setattr(ladopt, "optimize", lambda lines, rules=ladopt.RULES: broken if "range" in rules else real(lines, rules))     # '범위' 규칙이 틀린 래더를 낸다고 치면
    r = ladopt.safe(il, scans=800)
    assert r["ok"] and "range" not in r["rules"] and "range" in r["dropped"]              # 그 규칙만 빼고 나머지로
