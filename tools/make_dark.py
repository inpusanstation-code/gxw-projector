"""다크 모드 색 만들기: web/common.css + web/app.css → web/dark.css

    python tools/make_dark.py

밝은 화면의 규칙 가운데 색이 든 선언만 골라, 같은 선택자를 `:root[data-theme="dark"][data-dark="팔레트"]` 아래에 다시 쓴다.
**팔레트가 여럿**(사용자: "다크모드도 여러 조합을 만들어 유저가 선택") — 설정 `dark_style`, 화면은 `html[data-dark]`:
  warm     따뜻한 숯   — 무채색은 갈색빛, 장식 파랑은 호박색 (사용자: "칙칙 — 부드럽고 따뜻하게"가 처음 요청)
  gray     부드러운 회색 — 물들이지 않은 중간 회색, 대비를 낮춰 눈이 편하게, 파랑은 부드러운 파랑
  navy     깊은 밤     — 남색빛 바탕, 또렷한 하늘색 강조
  forest   숲         — 초록빛 회색 바탕, 세이지색 강조
  contrast 고대비      — 거의 검은 바탕·흰 글, 색은 진하게(잘 안 보일 때)
규칙: 밝기를 뒤집는다(흰 바탕 → 어두운 바탕, 검은 글 → 밝은 글). 무채색·푸른 회색(색 폭 < NEUTRAL_C)은 팔레트의 색(tint)으로 물들이고,
`blue_to`가 있으면 화면 장식 파랑(단추·제목·커서·선택)을 그 색상으로, 나머지 색(빨강·초록·노랑 — 뜻이 있는 색)은 그 색 그대로 채도만 조절.
`--accent`(강조)·`--mon`(모니터 '켜짐')은 팔레트마다 정해 둔다. 반투명 검정 그림자는 그대로, `KEEP`의 선택자(코드 창)는 건너뛴다.
손으로 고치지 않는다 — common.css·app.css를 고치면 다시 돌린다(tests/test_dark.py가 어긋나면 알려 준다).
"""
import colorsys
import re
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
SOURCES = ("common.css", "app.css")
COLOR_PROPS = {"background", "background-color", "color", "border", "border-color", "border-top", "border-right", "border-bottom", "border-left",
               "border-top-color", "border-right-color", "border-bottom-color", "border-left-color", "outline", "outline-color",
               "fill", "stroke", "box-shadow", "column-rule", "text-decoration-color", "caret-color"}
KEEP = (".code-pane", ".code-", "#codePane")          # 코드 창은 제 색(따뜻한 어둠·밝음)을 따로 가진다 — 그대로
NEUTRAL_C = 0.06               # 색 폭(가장 센 채널 − 가장 약한 채널)이 이보다 작으면 무채색(회색·푸른 회색)으로 본다
BLUE = (0.53, 0.72)            # 화면 장식 파랑의 색상 범위
HEX = re.compile(r"#([0-9A-Fa-f]{8}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{3,4})\b")
RGB = re.compile(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(,\s*[\d.]+\s*)?\)")

# 팔레트: lo·hi = 뒤집은 밝기 범위(흰색 → lo 바탕, 검정 → hi 글) · tint = 무채색을 물들일 색상(0~1)과 채도(바탕 s0 + 글 쪽 s1×밝기)
#        blue_to = 장식 파랑을 바꿀 색상(None이면 파랑 그대로) · sat = 다른 색의 채도 배율 · accent/mon = 강조·모니터 켜짐
PALETTES = {
    "warm": dict(name="따뜻한 숯", lo=0.13, hi=0.88, tint=30 / 360, s0=0.12, s1=0.14, blue_to=30 / 360, pale_s=0.30, sat=0.62,
                 accent="#E3A76F", accent_soft="#4A3A2C", mon="#7F9EDB"),
    "gray": dict(name="부드러운 회색", lo=0.17, hi=0.84, tint=0.0, s0=0.0, s1=0.0, blue_to=None, pale_s=0.0, sat=0.50,
                 accent="#8FB0DC", accent_soft="#3A4350", mon="#7FA8E0"),
    "navy": dict(name="깊은 밤", lo=0.12, hi=0.90, tint=218 / 360, s0=0.28, s1=0.16, blue_to=None, pale_s=0.0, sat=0.70,
                 accent="#7CB2FF", accent_soft="#1F3354", mon="#5FD0E8"),
    "forest": dict(name="숲", lo=0.13, hi=0.87, tint=140 / 360, s0=0.12, s1=0.10, blue_to=150 / 360, pale_s=0.22, sat=0.58,
                   accent="#9FCB8E", accent_soft="#2E4130", mon="#7FB2E0"),
    "contrast": dict(name="고대비", lo=0.05, hi=0.97, tint=0.0, s0=0.0, s1=0.0, blue_to=None, pale_s=0.0, sat=0.95,
                     accent="#FFC94D", accent_soft="#4A3B10", mon="#5EB4FF"),
}
DEFAULT = "warm"


def flip(r: int, g: int, b: int, pal: dict | None = None) -> tuple[int, int, int]:
    p = pal or PALETTES[DEFAULT]
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    l2 = p["lo"] + (1 - l) ** 0.75 * (p["hi"] - p["lo"])   # 중간 밝기의 색(파랑·초록 글)이 어두운 바탕에서 묻히지 않게 조금 밝은 쪽으로
    chroma = (max(r, g, b) - min(r, g, b)) / 255
    if chroma < NEUTRAL_C:                                   # 회색 → 팔레트 색으로 물든 회색
        h, s = p["tint"], p["s0"] + p["s1"] * l2
    elif p["blue_to"] is not None and l > 0.8 and BLUE[0] - 0.03 <= h <= BLUE[1]:   # 옅은 하늘색 바탕(선택 줄·패널 머리)
        h, s = p["blue_to"], p["pale_s"]
    elif p["blue_to"] is not None and BLUE[0] <= h <= BLUE[1]:  # 진한 파랑(단추·제목·커서)
        h, s = p["blue_to"], min(s * p["sat"], 0.55)
    else:                                                    # 뜻이 있는 색은 그 색 그대로, 채도만
        s = min(1.0, s * p["sat"])
    r2, g2, b2 = colorsys.hls_to_rgb(h, l2, s)
    return round(r2 * 255), round(g2 * 255), round(b2 * 255)


def dark_value(value: str, pal: dict | None = None) -> str:
    def _hex(m: re.Match) -> str:
        v = m.group(1)
        if len(v) in (3, 4):
            v = "".join(c * 2 for c in v)
        r, g, b = (int(v[i:i + 2], 16) for i in (0, 2, 4))
        return "#%02X%02X%02X" % flip(r, g, b, pal) + v[6:]

    def _rgb(m: re.Match) -> str:
        if m.group(4) and max(int(m.group(i)) for i in (1, 2, 3)) < 48:
            return m.group(0)                                # 반투명 검정 = 그림자·막 — 어두운 화면에서도 검정
        r, g, b = flip(*(int(m.group(i)) for i in (1, 2, 3)), pal)
        return f"rgba({r}, {g}, {b}{m.group(4)})" if m.group(4) else f"rgb({r}, {g}, {b})"

    return RGB.sub(_rgb, HEX.sub(_hex, value))


def blocks(css: str):
    """(머리, 몸) — 가장 바깥 블록부터. 주석은 미리 지운다."""
    i, n = 0, len(css)
    while i < n:
        j = css.find("{", i)
        if j < 0:
            return
        depth, k = 1, j + 1
        while k < n and depth:
            depth += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
        yield css[i:j].strip(), css[j + 1:k - 1]
        i = k


def root_of(key: str) -> str:
    return f':root[data-theme="dark"][data-dark="{key}"]'


def dark_selector(sel: str, key: str = DEFAULT) -> str | None:
    sel, root = sel.strip(), root_of(key)
    if "data-theme" in sel:
        return None                                  # 이미 테마를 가리는 규칙(밝은 화면 고정·common.css의 어두운 토큰)은 건너뛴다
    if sel.startswith(":root"):
        return root + sel[5:]
    if sel.startswith("html"):
        return f'html[data-theme="dark"][data-dark="{key}"]' + sel[4:]
    return f"{root} {sel}"


def convert(css: str, key: str = DEFAULT, indent: str = "") -> list[str]:
    pal, out = PALETTES[key], []
    override = {"--accent": pal["accent"], "--accent-soft": pal["accent_soft"], "--mon": pal["mon"]}
    for head, body in blocks(css):
        if head.startswith("@media"):
            if "prefers-color-scheme" in head:
                continue
            inner = convert(body, key, indent + "  ")
            if inner:
                out += [f"{indent}{head} {{"] + inner + [f"{indent}}}"]
            continue
        if head.startswith("@"):
            continue                                 # @keyframes · @font-face
        decls = []
        for d in re.split(r";(?![^(]*\))", body):
            if ":" not in d:
                continue
            prop, value = d.split(":", 1)
            prop, value = prop.strip(), value.strip()
            if prop == "color-scheme":
                continue
            new = value if "url(" in value else dark_value(value, pal)
            if prop in override and head.strip().startswith(":root"):
                new = override[prop]
            if new != value or prop in COLOR_PROPS:      # 색 속성은 안 바뀌어도 다시 쓴다(transparent·none·var(--x)):
                decls.append(f"{prop}: {new}")           # 앞의 어두운 규칙이 더 센 선택자라, 뒤의 밝은 쪽 덮어쓰기가 지지 않게
        sels = [s for s in (dark_selector(x, key) for x in head.split(",") if not any(k in x for k in KEEP)) if s]
        if decls and sels:
            out.append(f"{indent}{', '.join(sels)} {{ {'; '.join(decls)}; }}")
    return out


def swatch(key: str) -> dict:
    """설정 창의 견본 색(바탕·면·글·강조·모니터) — 밝은 화면의 같은 토큰을 이 팔레트로 바꾼 값"""
    pal = PALETTES[key]
    return {"bg": dark_value("#F0F0F0", pal), "surface": dark_value("#FFFFFF", pal), "ink": dark_value("#1A1A1A", pal),
            "line": dark_value("#C9CDD3", pal), "accent": pal["accent"], "mon": pal["mon"]}


def build() -> str:
    lines = ["/* 다크 모드 — tools/make_dark.py가 common.css·app.css에서 만든 파일. 손으로 고치지 않는다. */",
             ':root[data-theme="dark"] { color-scheme: dark; }',
             "/* 설정 창의 다크 모드 견본 (어느 화면에서나 같은 색) */"]
    for key in PALETTES:
        sw = swatch(key)
        lines.append(f'.dark-swatch[data-pal="{key}"] {{ ' + " ".join(f"--sw-{k}: {v};" for k, v in sw.items()) + " }")
    sources = [(name, re.sub(r"/\*.*?\*/", "", (WEB / name).read_text(encoding="utf-8"), flags=re.S)) for name in SOURCES]
    for key, pal in PALETTES.items():
        lines.append(f"/* ================ {key} — {pal['name']} ================ */")
        for name, css in sources:
            lines += [f"/* ---- {name} ---- */"] + convert(css, key)
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    out = build()
    (WEB / "dark.css").write_text(out, encoding="utf-8")
    print(f"web/dark.css — {len(out.splitlines())}줄, 팔레트 {len(PALETTES)}개")
    sys.exit(0)
