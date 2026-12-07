"""래더 회로를 그림(PNG)으로 — 문서에 넣을 특정 회로만 GX Works2 모양으로 또렷하게 그린다(화면을 찍는 것이 아니라 새로 그려 글자가 흐려지지 않는다)."""
from __future__ import annotations

import io

K = 2                                                        # 그림 배율(인쇄해도 또렷하게)
STEP, CELL, OUT, ROW, NOTE = 62, 128, 210, 86, 30
INK, WIRE, GRAY, GREEN = (20, 28, 40), (40, 50, 66), (95, 105, 122), (24, 120, 62)


def _font(size, bold=False):
    from PIL import ImageFont
    for f in (("malgunbd.ttf",) if bold else ()) + ("malgun.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(f, int(size * K))
        except OSError:
            continue
    return ImageFont.load_default()


def _columns(grid) -> list[int]:
    """쓰인 칸마다의 폭 — 뒤에 선만 이어지는 칸은 그리지 않는다"""
    used = max([x + max(1, c.get("w", 1)) for r in grid["rows"] for x, c in enumerate(r["cells"]) if c and c["t"] == "c"] + [x for x, _ in grid["v"]] + [1])
    w = [0] * used
    for r in grid["rows"]:
        for x, c in enumerate(r["cells"][:used]):
            if c and c["t"] == "c":
                n = max(1, c.get("w", 1))
                for k in range(x, min(used, x + n)):
                    w[k] = max(w[k], CELL if n == 1 else 190 // n)
    return [v or 26 for v in w]


def width(grid) -> int:
    return STEP + sum(_columns(grid)) + OUT + 24


def fits(grid) -> bool:
    """문서 한 쪽의 폭에서 글자가 읽히는 회로인가"""
    return width(grid) <= 1010 and len(grid["rows"]) <= 5


def png(blocks: list[dict], names: dict, notes: dict | None = None) -> tuple[bytes, int, int]:
    """blocks = 래더 화면의 블록(grid · step) 하나 이상 → (PNG, 폭, 높이(1배 픽셀))"""
    from PIL import Image, ImageDraw
    fd, fb, fs = _font(14), _font(14, True), _font(11)
    blocks = [b for b in blocks if b.get("grid")]
    cw = [_columns(b["grid"]) for b in blocks]
    W = max(STEP + sum(c) + OUT + 24 for c in cw)
    head = [NOTE if (notes or {}).get(b["first"]) else 8 for b in blocks]
    H = sum(h + len(b["grid"]["rows"]) * ROW for h, b in zip(head, blocks)) + 10
    im = Image.new("RGB", (W * K, H * K), "white")
    d = ImageDraw.Draw(im)
    railR = W - 14

    def line(x1, y1, x2, y2, w=1.4, color=WIRE):
        d.line([(x1 * K, y1 * K), (x2 * K, y2 * K)], fill=color, width=max(1, round(w * K)))

    def cut(t, f, w):
        t = str(t)
        if d.textlength(t, font=f) <= w * K:
            return t
        while t and d.textlength(t + "…", font=f) > w * K:
            t = t[:-1]
        return t + "…"

    def text(x, y, t, f=fd, color=INK, anchor="mm", w=None):
        d.text((x * K, y * K), cut(t, f, w) if w else str(t), font=f, fill=color, anchor=anchor)

    y0 = 4
    for b, cols, hh in zip(blocks, cw, head):
        g, rows = b["grid"], b["grid"]["rows"]
        if hh == NOTE:
            text(STEP + 8, y0 + 15, notes[b["first"]], fb, GREEN, "lm", W - STEP - 30)
        y0 += hh
        X = [STEP]
        for c in cols:
            X.append(X[-1] + c)
        n, outx = len(cols), railR - OUT
        mid = lambda y: y0 + y * ROW + 58                    # noqa: E731
        text(STEP - 10, mid(0), b.get("step", ""), fs, GRAY, "rm")
        for y, r in enumerate(rows):
            yy = mid(y)
            for x in range(n):
                c = r["cells"][x] if x < len(r["cells"]) else None
                if not c or c["t"] == "x":
                    continue
                if c["t"] == "h":
                    line(X[x], yy, X[x + 1], yy)
                    continue
                x1, x2 = X[x], X[min(n, x + max(1, c.get("w", 1)))]
                cx, op, args = (x1 + x2) / 2, c["op"], c["args"]
                cmpop = next((o for o in ("<>", "<=", ">=", "=", "<", ">") if op.endswith(o)), "")
                if cmpop:
                    t = f"{cmpop}  " + "  ".join(args)
                    half = min((x2 - x1) / 2 - 8, d.textlength(t, font=fb) / K / 2 + 12)
                    line(x1, yy, cx - half, yy), line(cx + half, yy, x2, yy)
                    for s in (-1, 1):
                        line(cx + s * half, yy - 13, cx + s * half, yy + 13, 2), line(cx + s * half, yy - 13, cx + s * (half - 6), yy - 13, 2), line(cx + s * half, yy + 13, cx + s * (half - 6), yy + 13, 2)
                    text(cx, yy, t, fb, w=half * 2 - 8)
                else:
                    line(x1, yy, cx - 8, yy), line(cx + 8, yy, x2, yy)
                    line(cx - 8, yy - 12, cx - 8, yy + 12, 2), line(cx + 8, yy - 12, cx + 8, yy + 12, 2)
                    if op.endswith("I"):
                        line(cx - 10, yy + 12, cx + 10, yy - 12, 1.6)
                    elif op.endswith("P") and op != "MEP":
                        text(cx, yy, "↑", fb)
                    elif op.endswith("F"):
                        text(cx, yy, "↓", fb)
                    text(cx, yy - 23, " ".join(args) or op, fb, w=x2 - x1 - 4)
                nm = next((names[a] for a in args if names.get(a)), "")
                if nm:
                    text(cx, yy - (25 if cmpop else 41), nm, fs, GRAY, w=x2 - x1 - 6)
            o = r.get("out")
            if o:
                last = max([x + 1 for x in range(n) if x < len(r["cells"]) and r["cells"][x]] + [x for x, v in g["v"] if v in (y, y - 1)] + [0])
                line(X[min(n, last)], yy, outx, yy)
                cx = outx + OUT / 2
                if o["op"] == "OUT" and len(o["args"]) == 1:
                    half = 44
                    line(outx, yy, cx - half, yy), line(cx + half, yy, railR, yy)
                    d.arc([(cx - half) * K, (yy - 14) * K, (cx - half + 16) * K, (yy + 14) * K], 90, 270, fill=WIRE, width=2 * K)
                    d.arc([(cx + half - 16) * K, (yy - 14) * K, (cx + half) * K, (yy + 14) * K], 270, 90, fill=WIRE, width=2 * K)
                    text(cx, yy, o["args"][0], fb)
                else:
                    half = OUT / 2 - 8
                    line(outx, yy, cx - half, yy), line(cx + half, yy, railR, yy)
                    for s in (-1, 1):
                        line(cx + s * half, yy - 13, cx + s * half, yy + 13, 2), line(cx + s * half, yy - 13, cx + s * (half - 6), yy - 13, 2), line(cx + s * half, yy + 13, cx + s * (half - 6), yy + 13, 2)
                    text(cx, yy, "  ".join([o["op"], *o["args"]]), fb, w=half * 2 - 10)
                nm = next((names[a] for a in reversed(o["args"]) if names.get(a)), "")
                if nm:
                    text(cx, yy - 25, nm, fs, GRAY, w=OUT - 8)
        for x, y in g["v"]:
            if x <= n:
                line(X[x], mid(y), X[x], mid(y + 1))
        y0 += len(rows) * ROW
    line(STEP, 2, STEP, H - 2, 2.2, INK)
    line(railR, 2, railR, H - 2, 2.2, INK)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue(), W, H
