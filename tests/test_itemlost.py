"""보이지 않는 아이템 가리기(app.Api._mark_lost) — 순서 회로가 그 구간 단계에서 컨베이어를 계속 돌리는데 다음 센서에 안 닿으면 'lost'"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _item(**kw):
    it = {"id": 13, "line": 0, "line_name": "창고 구역 A", "next_k": 1, "stuck": True, "done": 0, "secs": 466.0, "typical": 4.2,
          "at": {"dev": "X92", "name": "Inbound merge | Exit pallet"}, "next": {"dev": "X21", "name": "WH Inbound detected | Detected"}}
    it.update(kw)
    return it


def _line(k=1, on=True):
    return {"name": "창고 구역 A", "k": k, "outs": [{"dev": "YE7", "name": "Inbound merge | Downstream", "on": on}, {"dev": "Y4B", "name": "WH Inbound 1 | Run", "on": on}]}


def test_running_conveyors_without_arrival_mean_the_item_is_probably_gone():
    app = pytest.importorskip("app")
    items = [_item()]
    app.Api._mark_lost(items, [_line()])
    assert items[0]["lost"] and items[0]["state"] == "lost" and "X21" in items[0]["lost_why"] and "YE7" in items[0]["lost_why"]


def test_a_really_waiting_item_is_not_marked():
    app = pytest.importorskip("app")
    quiet = [_item()]
    app.Api._mark_lost(quiet, [_line(on=False)])                     # 단계가 아무것도 안 돌린다 — 진짜로 서 있는 것
    short = [_item(secs=30.0)]
    app.Api._mark_lost(short, [_line()])                             # 아직 짧다
    slow = [_item(secs=100.0, typical=40.0)]
    app.Api._mark_lost(slow, [_line()])                              # 보통 40초 걸리는 구간 — 4배(160초)는 안 됐다
    other = [_item()]
    app.Api._mark_lost(other, [_line(k=3)])                          # 줄이 다른 단계에 있다(앞선 아이템을 처리 중)
    assert not any(x[0].get("lost") for x in (quiet, short, slow, other))


def test_an_item_left_on_an_idle_line_is_marked():
    app = pytest.importorskip("app")
    items = [_item()]
    app.Api._mark_lost(items, [_line(k=0)])
    assert items[0]["lost"] and "쉬고" in items[0]["lost_why"]
