"""래더 격자 편집: 배치 → 격자 → 명령 목록이 원래 명령과 같아야 한다."""
from pathlib import Path

import pytest

from gxw_ladder import load_any
from gxw_ladder.ilcsv import parse_il_text
from gxw_ladder.ladder import build_ladder, kind, layout_rung, split_rungs
from gxw_ladder.ladedit import ConvertError, compile_grid, compile_segments, grid_from_layout

EX = Path(__file__).resolve().parent.parent / "examples"


def roundtrip(ins):
    """회로마다 격자로 바꿨다가 다시 명령으로"""
    out = []
    for (a, b), r in zip(split_rungs(ins), build_ladder(ins)):
        if kind(ins[a].op) in ("note", "label"):
            out += [str(i) for i in ins[a:b]]
            continue
        g = grid_from_layout(layout_rung(r), ins, 9)
        out += [str(i) for i in compile_grid(g)]
    return out


@pytest.mark.parametrize("name", ["mqttrobotplc.gxw", "factoryIO5.gxw"])
def test_samples_roundtrip(name):
    ins = load_any(EX / name).instructions
    assert roundtrip(ins) == [str(i) for i in ins]


@pytest.mark.parametrize("text", [
    "LD X0\nOR Y0\nLD X1\nORI M1\nANB\nANI X2\nOUT Y0",
    "LD X3\nMPS\nAND X4\nOUT Y1\nMPP\nOUT Y2",
    "LD X0\nMPS\nAND X1\nOUT Y0\nMRD\nANI X2\nOUT Y1\nMPP\nAND X3\nOUT Y2",
    "LD X0\nOUT Y0\nAND X1\nOUT Y1",
    "LD X0\nOUT Y0\nOUT Y1",
    "LD X0\nAND X1\nLD X2\nAND X3\nORB\nOUT Y0",
    "LDP X0\nORF X1\nAND= D0 K5\nOUT T0 K10",
    "LD X0\nINV\nOUT Y0",
    "LD X0\nLD X1\nOR X2\nANB\nMPS\nAND X5\nOUT Y0\nMPP\nLD X6\nOR X7\nANB\nMOV K1 D0",
    "FEND",
    "LD> D0 K3\nOR M0\nSET M1",
])
def test_roundtrip_text(text):
    ins = parse_il_text(text)
    assert roundtrip(ins) == [str(i) for i in ins]


def G(rows, v=(), cols=4):
    """글자로 격자 만들기: 'X0 - - | Y0' (-=가로선, .=빈칸)"""
    out = []
    for line in rows:
        left, _, o = line.partition("|")
        cells = [None if c == "." else {"t": "h"} if c == "-" else {"t": "c", "op": "LDI" if c[0] == "/" else "LD", "args": [c.lstrip("/")], "w": 1}
                 for c in left.split()]
        cells += [None] * (cols - len(cells))
        o = o.strip()
        out.append({"cells": cells, "out": {"op": "OUT", "args": [o]} if o else None})
    return {"cols": cols, "rows": out, "v": [list(x) for x in v]}


def il(g):
    return [str(i) for i in compile_grid(g)]


def test_or_branch():
    g = G(["X0 X2 - - | Y0", "/X1 . . ."], v=[(1, 0)])
    assert il(g) == ["LD X0", "ORI X1", "AND X2", "OUT Y0"]


def test_output_below_branch():
    g = G(["X0 X1 - - | Y1", ". - - - | Y0"], v=[(1, 0)])
    assert il(g) == ["LD X0", "MPS", "AND X1", "OUT Y1", "MPP", "OUT Y0"]


def test_two_rungs_in_one_block():
    g = G(["X0 - - - | Y0", "X1 - - - | Y1"])
    assert il(g) == ["LD X0", "OUT Y0", "LD X1", "OUT Y1"]


def test_errors():
    with pytest.raises(ConvertError, match="출력"):
        il(G(["X0 . . . | Y0"]))                      # 선이 끊김
    with pytest.raises(ConvertError, match="코일"):
        il(G(["X0 - - -"]))                           # 출력 없음
    with pytest.raises(ConvertError, match="단락"):
        il(G(["- X0 - - | Y0", ". - . ."], v=[(1, 0), (2, 0)]))
    assert il(G([". . . ."])) == []


def test_segments():
    ins = parse_il_text("LD X0\nOUT Y0\nLD X1\nOUT Y1\nEND")
    segs = [{"keep": [0, 2]}, {"il": 'NOTE "설명 글"'}, {"grid": G(["X5 X6 - - | Y5"])}, {"keep": [4, 5]}]
    out, firsts = compile_segments(segs, ins)
    assert [str(i) for i in out] == ["LD X0", "OUT Y0", 'NOTE "설명 글"', "LD X5", "AND X6", "OUT Y5", "END"]
    assert firsts == [0, 2, 3, 6]
