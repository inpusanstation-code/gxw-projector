"""완성·설명의 문서를 원하는 형식으로 — 사용자(2026-12-07): "word pdf html 등 원하는 형식의 파일로 export"
report(보고서) docx·pdf·html / slides(발표 자료) pptx·pdf·html·docx(대본) / lesson(구현 방법 설명) docx·pdf·html
PDF는 이 PC의 Edge(없으면 Chrome)가 HTML을 인쇄해 만든다 — 새 의존성 없음."""
from __future__ import annotations

import html
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import report

KINDS = {"report": ("보고서", "report", ("docx", "pdf", "html")), "slides": ("발표 자료", "briefing", ("pptx", "pdf", "html", "docx")),
         "lesson": ("구현 방법 설명", "explain", ("docx", "pdf", "html"))}
FMT = {"docx": "Word 문서", "pdf": "PDF 문서", "html": "웹 문서", "pptx": "PowerPoint 파일"}

CSS = """@page{size:A4;margin:20mm 18mm 18mm;@bottom-center{content:"- " counter(page) " -";font:9pt 'Malgun Gothic'}}@page:first{@bottom-center{content:""}}
*{box-sizing:border-box;word-break:keep-all;overflow-wrap:anywhere;-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{font:15px/1.75 'Malgun Gothic',sans-serif;color:#222;max-width:820px;margin:30px auto;padding:0 22px}p{margin:.5em 0}
.Title{font-size:34px;line-height:1.35;font-weight:700;color:#1F3B66;text-align:center;padding-top:180px;margin:0 0 14px}.Subtitle{font-size:19px;color:#555;text-align:center}.c{text-align:center}
h1{font-size:22px;color:#1F3B66;border-bottom:2px solid #1F3B66;padding-bottom:5px;margin:34px 0 14px}h2{font-size:17px;color:#1F3B66;margin:22px 0 8px}h1,h2{break-after:avoid}
table{border-collapse:collapse;width:100%;margin:10px 0 18px;font-size:13.5px;line-height:1.55;table-layout:fixed}th,td{border:1px solid #B8C2D0;padding:5px 9px;text-align:left;vertical-align:top}th{background:#1F3B66;color:#fff}
td:first-child{font-weight:700}.pr td:first-child{background:#EEF2F8;color:#1F3B66;width:15%}tr,.pr{break-inside:avoid}.page{height:60px}li{margin:.25em 0}figure{margin:16px 0 20px;text-align:center;break-inside:avoid}figure img{max-width:100%;border:1px solid #B8C2D0}figcaption{font-size:13px;color:#555;margin-top:4px}
@media print{body{max-width:none;margin:0;padding:0;font-size:10.5pt;line-height:1.65}p{orphans:3;widows:3}.page{break-before:page;height:0}}"""


class HtmlDoc(report.Doc):
    """report.Doc과 같은 부르는 법 — HTML 한 장으로"""

    def p(self, t="", style="", **kw):
        if not t:
            return
        s = html.escape(str(t)).replace("\n", "<br>")
        if style.startswith("Heading"):
            self.x.append(f"<h{style[-1]}>{s}</h{style[-1]}>")
        elif style == "ListBullet":
            self.x.append(f"<ul><li>{s}</li></ul>")
        else:
            m = f" style='margin-top:{kw['before'] // 15}px'" if kw.get("before") else ""
            self.x.append(f"<p class='{style}{' c' if kw.get('align') == 'center' else ''}'{m}>{s}</p>")

    def image(self, p):
        import base64
        import docshots
        self.fign += 1
        w, _ = docshots.fit(p, 640, 380, 0.95)
        mime = "png" if p["ext"] == "png" else "jpeg"
        self.x.append(f"<figure><img style='width:{w:.0f}px' src='data:image/{mime};base64,{base64.b64encode(p['data']).decode()}' alt=''><figcaption>그림 {self.fign}. {html.escape(p['caption'])}</figcaption></figure>")

    def page(self):
        self.x.append("<div class='page'></div>")

    def table(self, head, rows, widths):
        e = html.escape
        self.x.append("<table><colgroup>" + "".join(f"<col style='width:{w * 100 / sum(widths):.0f}%'>" for w in widths) + "</colgroup><thead><tr>"
                      + "".join(f"<th>{e(h)}</th>" for h in head) + "</tr></thead>"
                      + "".join("<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in r) + "</tr>" for r in rows) + "</table>")

    def pairs(self, rows):
        e = html.escape
        self.x.append("<table class='pr'>" + "".join(f"<tr><td>{e(k)}</td><td>{e(v)}</td></tr>" for k, v in rows if v) + "</table>")

    def save(self, title):
        body = "\n".join(self.x).replace("</ul>\n<ul>", "")
        return f"<!doctype html><html lang='ko'><head><meta charset='utf-8'><title>{html.escape(title)}</title><style>{CSS}</style></head><body>{body}</body></html>".encode("utf-8")


LESSON_FIG = {"goal": ("flow",), "build": ("tech", "problem"), "factory": ("equipment",)}     # 구현 방법 설명의 절 ← 그림의 자리


def lesson_doc(doc, D, figs=None):
    d = D()
    d.p(f"{doc['title'].split('/')[0].strip()} — 구현 방법 설명", "Heading1")
    for s in doc["sections"]:
        d.h(s["title"], 2)
        if s["kind"] == "table":
            d.table(("종류", "PLC 장치", "주소", "이름"), [(r["kind"], str(r["dev"]), str(r["addr"]), r["name"]) for r in s.get("rows") or []], (2900, 1500, 1200, 3750))
        else:
            d.paras(s["text"] or s["error"] or "아직 만들지 않았습니다.")
            for slot, ps in (figs or {}).items():
                if slot.split(":")[0] in LESSON_FIG.get(s.get("id"), ()):
                    for p in ps:
                        d.image(p)
    return d.save("구현 방법 설명")


def script_doc(doc, D):
    """발표 대본 — 부분마다 할 말 + 예상 질문"""
    import briefing
    P, d = doc.get("parts") or {}, D()
    d.p(((P.get("overview") or {}).get("title") or doc["title"]) + " — 발표 대본", "Heading1")
    for pid, title in briefing.PARTS:
        if (P.get(pid) or {}).get("say"):
            d.h(title, 2)
            d.paras(P[pid]["say"])
    qa = (P.get("closing") or {}).get("qa") or []
    if qa:
        d.h("예상 질문과 답")
    for x in qa:
        d.h("Q. " + x["q"], 2)
        d.paras(x["a"])
    return d.save("발표 대본")


def browser() -> str:
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        for p in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
            if base and (Path(base) / p).exists():
                return str(Path(base) / p)
    return ""


def to_pdf(page: bytes) -> bytes:
    exe = browser()
    if not exe:
        raise RuntimeError("PDF를 만들 Edge·Chrome을 찾지 못했습니다 — HTML로 저장한 뒤 브라우저에서 인쇄 → PDF로 저장하세요")
    d = Path(tempfile.mkdtemp(prefix="gxw-pdf-"))
    try:
        (d / "a.html").write_bytes(page)
        out = d / "a.pdf"
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--no-pdf-header-footer",
                        f"--user-data-dir={d / 'u'}", f"--print-to-pdf={out}", (d / "a.html").as_uri()],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for _ in range(50):                                  # 중계 프로세스가 먼저 끝나는 일이 있다
            if out.exists() and out.read_bytes().rstrip().endswith(b"%%EOF"):
                return out.read_bytes()
            time.sleep(0.2)
        raise RuntimeError("Edge가 PDF를 만들지 못했습니다 — HTML로 저장해 브라우저에서 인쇄하세요")
    finally:
        time.sleep(0.3)
        shutil.rmtree(d, ignore_errors=True)


def make(kind: str, fmt: str, doc: dict, io_rows=None, facts=None, figs=None) -> bytes:
    if fmt not in KINDS[kind][2]:
        raise ValueError(f"{fmt} 형식은 없습니다")
    if fmt == "pptx":
        import pptxout
        return pptxout.build(doc, figs)
    D = report.Doc if fmt == "docx" else HtmlDoc
    if kind == "report":
        data = report.build(doc, io_rows, facts, D, figs)
    elif kind == "lesson":
        data = lesson_doc(doc, D, figs)
    elif fmt == "docx":
        data = script_doc(doc, D)
    else:
        import briefing
        data = briefing.to_html(doc, fmt == "pdf", figs).encode("utf-8")
    return to_pdf(data) if fmt == "pdf" else data
