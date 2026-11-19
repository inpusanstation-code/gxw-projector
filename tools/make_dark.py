"""다크 모드 색 만들기: web/common.css + web/app.css → web/dark.css

    python tools/make_dark.py

밝은 화면의 규칙 가운데 색이 든 선언만 골라, 같은 선택자를 `:root[data-theme="dark"]` 아래에 다시 쓴다.
밝기를 뒤집고 **따뜻한 톤**으로 맞춘다(사용자: "다크모드가 칙칙 — 부드럽고 따뜻한 느낌으로"):
무채색·푸른 회색(채도 낮은 색)은 갈색빛(WARM_HUE)으로 물들여 숯색 바탕·크림색 글이 되고, 파랑·초록·빨강은 색상은 두고 채도를 낮춰 부드럽게.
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
LO, HI = 0.13, 0.88            # 뒤집은 밝기의 범위: 흰색 → LO(바탕), 검정 → HI(글) — 새까맣지 않게
WARM_HUE = 30 / 360            # 무채색을 물들일 색상(호박·갈색 쪽)
NEUTRAL_C = 0.06               # 색 폭(가장 센 채널 − 가장 약한 채널)이 이보다 작으면 무채색(회색·푸른 회색)으로 본다
OVERRIDE = {"--accent": "#E3A76F", "--accent-soft": "#4A3A2C",   # 강조색(선택 테두리·주요 단추)은 따뜻한 호박색으로
            "--mon": "#7F9EDB"}                                # 모니터 '켜짐'은 GX Works2처럼 파랑(뜻이 있는 색) — 부드럽게
BLUE = (0.53, 0.72)            # 이 색상 범위(파랑)의 화면 장식(단추·제목·커서·선택)은 호박색으로 — 어두운 화면에서 파랑은 차갑다
HEX = re.compile(r"#([0-9A-Fa-f]{8}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{3,4})\b")
RGB = re.compile(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(,\s*[\d.]+\s*)?\)")


def flip(r: int, g: int, b: int) -> tuple[int, int, int]:
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    l2 = LO + (1 - l) ** 0.75 * (HI - LO)       # 중간 밝기의 색(파랑·초록 글)이 어두운 바탕에서 묻히지 않게 조금 밝은 쪽으로
    chroma = (max(r, g, b) - min(r, g, b)) / 255
    if chroma < NEUTRAL_C:                      # 회색 → 따뜻한 회갈색: 어두운 바탕은 옅게, 밝은 글은 크림색으로 조금 더
        h, s = WARM_HUE, 0.12 + 0.14 * l2
    elif l > 0.8 and BLUE[0] - 0.03 <= h <= BLUE[1]:   # 옅은 하늘색 바탕(선택 줄·패널 머리) → 호박빛 갈색(어두우면 남색이 되어 차갑다)
        h, s = WARM_HUE, 0.30
    elif BLUE[0] <= h <= BLUE[1]:               # 진한 파랑(단추·제목·커서) → 호박색
        h, s = WARM_HUE, min(s * 0.62, 0.55)
    else:                                       # 색 있는 것은 그 색 그대로, 덜 쨍하게
        s *= 0.62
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
            if prop in OVERRIDE and head.strip().startswith(":root"):
                new = OVERRIDE[prop]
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
