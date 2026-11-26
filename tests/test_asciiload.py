"""[글자 래더 저장]으로 만든 그림 파일은 명령 목록으로 읽지 않고 안내한다."""
import pytest

from gxw_ladder import load_any
from gxw_ladder.ladder import render_ascii
from gxw_ladder.ilcsv import to_il_text

SRC = load_any("examples/train_Q2_3.gxw").instructions


@pytest.mark.parametrize("name", ["t.ladder.txt", "renamed.txt"])
def test_ascii_ladder_is_refused_with_hint(tmp_path, name):
    p = tmp_path / name
    p.write_text(render_ascii(SRC), encoding="utf-8")
    with pytest.raises(ValueError, match="글자 래더"):
        load_any(p)


def test_instruction_list_still_loads(tmp_path):
    p = tmp_path / "list.txt"
    p.write_text(to_il_text(SRC) + 'NOTE "벨트 ---( 돌림 |---- 끝"\n', encoding="utf-8")
    assert len(load_any(p).instructions) == len(SRC) + 1
