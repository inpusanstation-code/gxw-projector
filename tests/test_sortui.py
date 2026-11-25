"""AI가 설계에 바로 넣은 분류 지점(sorts)을 [설비 설정 → 여러 곳으로 나누기]가 고칠 수 있는 설정으로 바꾸고, 다시 넣어도 같은 설계가 되는지"""
import routines


def _spec():
    return {"sorts": [{"name": "크레인", "default": 1, "rules": [
        {"when": {"type": "cmp", "dev": "D220", "op": "=", "value": 0}, "to": 0},
        {"when": {"type": "cmp", "dev": "D230", "op": "<=", "ref": "D250"}, "to": 0},
        {"when": {"type": "bit", "dev": "D16", "bit": 0, "value": 0}, "to": 0}]}],
        "lines": [{"name": "크레인 1", "start_when": {"type": "all", "conds": [{"type": "on", "dev": "X1"}, {"type": "cmp", "dev": "D700", "op": "=", "value": 0}]}},
                  {"name": "크레인 2", "start_when": {"type": "all", "conds": [{"type": "on", "dev": "X1"}, {"type": "cmp", "dev": "D700", "op": "=", "value": 1}]}}]}


def test_ai_sort_becomes_editable_and_round_trips():
    sp = _spec()
    s2 = routines.with_sort_ui(sp)
    c = s2["ui"]["sorts"][0]
    assert [r["kind"] for r in c["rules"]] == ["idle", "fewer", "raw"]
    assert [t["line"] for t in c["targets"]] == ["크레인 1", "크레인 2"] and c["targets"][0]["base"] == [{"type": "on", "dev": "X1"}]
    assert "ui" not in sp                                    # 원본은 안 바뀜
    ops = {o["path"]: o["value"] for o in routines.sort_ops(s2, 0, c)}
    assert ops["sorts"][0]["rules"] == sp["sorts"][0]["rules"]
    assert ops["lines.1.start_when"] == sp["lines"][1]["start_when"]


def test_existing_ui_sorts_are_kept():
    sp = {**_spec(), "ui": {"sorts": [{"name": "사용자 것"}]}}
    assert routines.with_sort_ui(sp) is sp
