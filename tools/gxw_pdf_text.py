"""인쇄본 PDF → 쪽마다 글(자리 순서대로). python -I pdf_text.py <pdf> <out 폴더>"""
import sys
from pathlib import Path

from pypdf import PdfReader

sys.stdout.reconfigure(encoding="utf-8")
pdf, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
r = PdfReader(str(pdf))
print("쪽", len(r.pages))
tot = 0
for n, pg in enumerate(r.pages, 1):
    try:
        t = pg.extract_text(extraction_mode="layout") or ""
    except Exception:  # noqa: BLE001
        t = pg.extract_text() or ""
    tot += len(t)
    (out / f"p{n:02d}.txt").write_text(t, encoding="utf-8")
    imgs = len(list(pg.images)) if n <= 3 else "-"
    if n <= 3:
        print(f"--- {n}쪽: 글자 {len(t)} · 그림 {imgs}")
        print(t[:1500])
print("글자 모두", tot)
