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
    rgb = lambda v: tuple(int(v[i:i + 2], 16) for i in (1, 3, 5))
    assert make_dark.dark_value("#FFFFFF") == make_dark.dark_value("#fff")
    r, g, b = rgb(make_dark.dark_value("#FFFFFF"))
    assert 25 < r < 60 and r > g > b                                 # 흰 바탕 → 따뜻한 숯색(새까맣지 않게, 갈색빛)
    r, g, b = rgb(make_dark.dark_value("#000000"))
    assert r > 200 and r > g > b                                     # 검은 글 → 크림색 글
    r, g, b = rgb(make_dark.dark_value("#B7BCC4"))
    assert r > b                                                     # 푸른 회색도 따뜻하게
    r, g, b = rgb(make_dark.dark_value("#0A5FD0"))
    assert r > g > b                                                 # 화면 장식 파랑(단추·제목) → 호박색
    r, g, b = rgb(make_dark.dark_value("#C5221F"))
    assert r > g and r > b                                           # 빨강(오류)은 빨강
    css = make_dark.build()
    assert "--mon: #7F9EDB" in css and "--accent: #E3A76F" in css     # 모니터 '켜짐'은 파랑, 강조색은 호박색
    assert make_dark.dark_value("0 2px 8px rgba(0,0,0,.18)") == "0 2px 8px rgba(0,0,0,.18)"    # 그림자는 그대로
    assert make_dark.dark_selector(':root[data-theme="light"]') is None
