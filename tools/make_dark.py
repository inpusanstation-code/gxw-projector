"""다크 모드 색 만들기: web/common.css + web/app.css → web/dark.css

    python tools/make_dark.py

밝은 화면의 규칙 가운데 색이 든 선언만 골라, 같은 선택자를 `:root[data-theme="dark"]` 아래에 다시 쓴다.
색은 색상(hue)은 그대로 두고 밝기만 뒤집는다(흰 바탕 → 어두운 바탕, 검은 글 → 밝은 글, 파랑·초록·빨강은 그 색 그대로).
손으로 고치지 않는다 — common.css·app.css를 고치면 다시 돌린다(tests/test_dark.py가 어긋나면 알려 준다).
"""
import colorsys
import re
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
SOURCES = ("common.css", "app.css")
DARK = ':root[data-theme="dark"]'
COLOR_PROPS = {"background", "background-color", "color", "border", "border-color", "border-top", "border-right", "border-bottom", "border-left",
               "border-top-color", "border-right-color", "border-bottom-color", "border-left-color", "outline", "outline-color",
               "fill", "stroke", "box-shadow", "column-rule", "text-decoration-color", "caret-color"}
KEEP = (".code-pane", ".code-", "#codePane")          # 코드 창은 제 색(따뜻한 어둠·밝음)을 따로 가진다 — 그대로
LO, HI = 0.11, 0.90            # 뒤집은 밝기의 범위: 흰색 → LO(바탕), 검정 → HI(글)
HEX = re.compile(r"#([0-9A-Fa-f]{8}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{3,4})\b")
RGB = re.compile(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(,\s*[\d.]+\s*)?\)")


def flip(r: int, g: int, b: int) -> tuple[int, int, int]:
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    l2 = LO + (1 - l) ** 0.75 * (HI - LO)       # 중간 밝기의 색(파랑·초록 글)이 어두운 바탕에서 묻히지 않게 조금 밝은 쪽으로
    if s > 0.25:                                # 진한 색은 어두운 바탕에서 조금 덜 쨍하게
        s *= 0.85
    r2, g2, b2 = colorsys.hls_to_rgb(h, l2, s)
    return round(r2 * 255), round(g2 * 255), round(b2 * 255)


def _hex(m: re.Match) -> str:
    v = m.group(1)
    if len(v) in (3, 4):
        v = "".join(c * 2 for c in v)
    r, g, b = (int(v[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02X%02X%02X" % flip(r, g, b) + v[6:]


def _rgb(m: re.Match) -> str:
    if m.group(4) and max(int(m.group(i)) for i in (1, 2, 3)) < 48:
        return m.group(0)                            # 반투명 검정 = 그림자·막 — 어두운 화면에서도 검정
    r, g, b = flip(*(int(m.group(i)) for i in (1, 2, 3)))
    return f"rgba({r}, {g}, {b}{m.group(4)})" if m.group(4) else f"rgb({r}, {g}, {b})"


def dark_value(value: str) -> str:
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


def dark_selector(sel: str) -> str | None:
    sel = sel.strip()
    if "data-theme" in sel:
        return None                                  # 이미 테마를 가리는 규칙(밝은 화면 고정·common.css의 어두운 토큰)은 건너뛴다
    if sel.startswith(":root"):
        return DARK + sel[5:]
    if sel.startswith("html"):
        return "html[data-theme=\"dark\"]" + sel[4:]
    return f"{DARK} {sel}"


def convert(css: str, indent: str = "") -> list[str]:
    out = []
    for head, body in blocks(css):
        if head.startswith("@media"):
            if "prefers-color-scheme" in head:
                continue
            inner = convert(body, indent + "  ")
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
            new = value if "url(" in value else dark_value(value)
            if new != value or prop in COLOR_PROPS:      # 색 속성은 안 바뀌어도 다시 쓴다(transparent·none·var(--x)):
                decls.append(f"{prop}: {new}")           # 앞의 어두운 규칙이 더 센 선택자라, 뒤의 밝은 쪽 덮어쓰기가 지지 않게
        sels = [s for s in (dark_selector(x) for x in head.split(",") if not any(k in x for k in KEEP)) if s]
        if decls and sels:
            out.append(f"{indent}{', '.join(sels)} {{ {'; '.join(decls)}; }}")
    return out


def build() -> str:
    lines = ["/* 다크 모드 — tools/make_dark.py가 common.css·app.css에서 만든 파일. 손으로 고치지 않는다. */",
             f"{DARK} {{ color-scheme: dark; }}"]
    for name in SOURCES:
        css = re.sub(r"/\*.*?\*/", "", (WEB / name).read_text(encoding="utf-8"), flags=re.S)
        lines += [f"/* ---- {name} ---- */"] + convert(css)
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    (WEB / "dark.css").write_text(build(), encoding="utf-8")
    print(f"web/dark.css — {len(build().splitlines())}줄")
    sys.exit(0)
