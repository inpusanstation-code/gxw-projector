"""다크 모드 색(web/dark.css)은 tools/make_dark.py가 만든다 — CSS를 고치고 다시 안 만들었으면 여기서 걸린다"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))


def test_dark_css_is_up_to_date():
    import make_dark
    assert (ROOT / "web" / "dark.css").read_text(encoding="utf-8") == make_dark.build(), "python tools/make_dark.py 를 다시 돌리세요"


def test_colors_keep_hue_and_flip_lightness():
    import make_dark
    assert make_dark.dark_value("#FFFFFF") == "#1C1C1C" and make_dark.dark_value("#fff") == "#1C1C1C"
    r, g, b = (int(make_dark.dark_value("#000000")[i:i + 2], 16) for i in (1, 3, 5))
    assert r == g == b and r > 200                                   # 검은 글 → 밝은 글
    blue = make_dark.dark_value("#0A5FD0")
    assert int(blue[5:7], 16) > int(blue[1:3], 16)                   # 파랑은 파랑
    assert make_dark.dark_value("0 2px 8px rgba(0,0,0,.18)") == "0 2px 8px rgba(0,0,0,.18)"    # 그림자는 그대로
    assert make_dark.dark_selector(':root[data-theme="light"]') is None
