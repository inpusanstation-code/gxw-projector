"""다크 모드 색(web/dark.css)은 tools/make_dark.py가 만든다 — CSS를 고치고 다시 안 만들었으면 여기서 걸린다.
팔레트가 여럿(따뜻한 숯·부드러운 회색·깊은 밤·숲·고대비) — 저마다 글이 바탕 위에서 읽히는지, 뜻이 있는 색이 남는지 본다."""
import colorsys
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

rgb = lambda v: tuple(int(v[i:i + 2], 16) for i in (1, 3, 5))


def lum(v):                                               # WCAG 상대 휘도
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in rgb(v))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_dark_css_is_up_to_date():
    import make_dark
    assert (ROOT / "web" / "dark.css").read_text(encoding="utf-8") == make_dark.build(), "python tools/make_dark.py 를 다시 돌리세요"


def test_every_palette_is_in_the_css_and_the_app():
    import make_dark
    css = make_dark.build()
    js = (ROOT / "web" / "common.js").read_text(encoding="utf-8")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    for key, pal in make_dark.PALETTES.items():
        assert f'[data-dark="{key}"]' in css and f'.dark-swatch[data-pal="{key}"]' in css
        assert f'"{key}"' in js, key                                   # common.js DARK_STYLES
        assert f'data-pal="{key}"' in html, key                         # 설정 창의 견본
        sw = make_dark.swatch(key)
        assert contrast(sw["ink"], sw["surface"]) >= 7, (key, sw)      # 글은 바탕 위에서 넉넉히 읽힌다
        assert contrast(sw["accent"], sw["surface"]) >= 4.5, (key, sw)  # 강조색(선택·단추)도 보인다
        assert lum(sw["surface"]) < 0.06, (key, sw)                     # 어두운 바탕


def test_warm_palette_is_warm():
    import make_dark
    v = make_dark.dark_value
    assert v("#FFFFFF") == v("#fff")
    r, g, b = rgb(v("#FFFFFF"))
    assert 25 < r < 60 and r > g > b                                 # 흰 바탕 → 따뜻한 숯색(새까맣지 않게, 갈색빛)
    r, g, b = rgb(v("#000000"))
    assert r > 200 and r > g > b                                     # 검은 글 → 크림색 글
    r, g, b = rgb(v("#0A5FD0"))
    assert r > g > b                                                 # 화면 장식 파랑(단추·제목) → 호박색
    assert v("0 2px 8px rgba(0,0,0,.18)") == "0 2px 8px rgba(0,0,0,.18)"    # 그림자는 그대로
    assert make_dark.dark_selector(':root[data-theme="light"]') is None


def test_palettes_differ_and_keep_meaningful_colors():
    import make_dark
    P = make_dark.PALETTES
    hue = lambda v: colorsys.rgb_to_hls(*(c / 255 for c in rgb(v)))[0] * 360
    gray = make_dark.dark_value("#F0F0F0", P["gray"])
    assert len(set(rgb(gray))) == 1                                  # 부드러운 회색은 물들이지 않는다
    r, g, b = rgb(make_dark.dark_value("#F0F0F0", P["navy"]))
    assert b > r                                                     # 깊은 밤은 남색빛
    r, g, b = rgb(make_dark.dark_value("#F0F0F0", P["forest"]))
    assert g > r and g > b                                           # 숲은 초록빛
    assert lum(make_dark.swatch("contrast")["surface"]) < lum(make_dark.swatch("gray")["surface"])   # 고대비가 더 검다
    for key in P:
        red = make_dark.dark_value("#C5221F", P[key])                # 빨강(오류)은 어느 팔레트에서나 빨강
        assert hue(red) < 15 or hue(red) > 345, (key, red)
        assert P[key]["mon"] != P[key]["accent"]                     # 모니터 '켜짐'과 강조색은 구별된다
