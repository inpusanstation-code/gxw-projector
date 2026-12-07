"""발표 브리핑(briefing.py)의 내용을 **보고서(Word .docx)** 로 — 사용자(2026-12-07): "report 형식의 문서도 export 되도록".

새 의존성 없이 .docx(= XML이 든 zip)를 직접 쓴다. 차례: 표지 → 요약 → 1 개요 → 2 시스템 구성 → 3 설비 → 4 제어 기술 → 5 문제와 해결 → 6 결과 → 부록(I/O 표).
글은 브리핑의 'report' 부분(AI가 보고서 말투로 쓴 문단)이 있으면 그것을, 없으면 슬라이드 내용만으로 만든다.
"""
from __future__ import annotations

import io
import time
import zipfile
from xml.sax.saxutils import escape

FONT = "맑은 고딕"
NAVY = "1F3B66"
KIND = {"actual": "실제 겪은 문제", "expected": "예상하고 대비한 문제"}


def _clean(t) -> str:
    return escape("".join(c for c in str(t or "") if c in "\n\t" or ord(c) >= 32))


class Doc:
    def __init__(self):
        self.x: list[str] = []
        self.media: list[tuple[bytes, str]] = []
        self.fign = 0

    def run(self, t, bold=False, color="", size=0) -> str:
        pr = ("<w:b/>" if bold else "") + (f'<w:color w:val="{color}"/>' if color else "") + (f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>' if size else "")
        body = '</w:t><w:br/><w:t xml:space="preserve">'.join(_clean(t).split("\n"))
        return f'<w:r>{f"<w:rPr>{pr}</w:rPr>" if pr else ""}<w:t xml:space="preserve">{body}</w:t></w:r>'

    def p(self, t="", style="", **kw):
        al = kw.pop("align", "")
        before = kw.pop("before", None)
        ppr = (f'<w:pStyle w:val="{style}"/>' if style else "") + (f'<w:spacing w:before="{before}"/>' if before is not None else "") + (f'<w:jc w:val="{al}"/>' if al else "")
        self.x.append(f'<w:p>{f"<w:pPr>{ppr}</w:pPr>" if ppr else ""}{self.run(t, **kw) if t else ""}</w:p>')

    def paras(self, t):
        for s in str(t or "").split("\n"):
            if s.strip():
                self.p(s.strip())

    def h(self, t, level=1):
        self.p(t, f"Heading{level}")

    def bullets(self, items):
        for t in items or []:
            self.p(t, "ListBullet")

    def image(self, p: dict):
        """p = {data, ext, w, h, caption} — 가운데에, 아래에 '그림 n. 설명'"""
        import docshots
        self.fign += 1
        w, h = docshots.fit(p, 560, 330, 0.95)
        cx, cy = int(w * 9525), int(h * 9525)
        self.media.append((p["data"], p["ext"]))
        n = len(self.media)
        A = "http://schemas.openxmlformats.org/drawingml/2006"
        self.x.append('<w:p><w:pPr><w:keepNext/><w:spacing w:before="160" w:after="60"/><w:jc w:val="center"/></w:pPr><w:r><w:drawing>'
                      f'<wp:inline xmlns:wp="{A}/wordprocessingDrawing" distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{n}" name="그림 {n}" descr="{_clean(p["caption"]).replace(chr(34), "")}"/>'
                      f'<a:graphic xmlns:a="{A}/main"><a:graphicData uri="{A}/picture"><pic:pic xmlns:pic="{A}/picture"><pic:nvPicPr><pic:cNvPr id="{n}" name="그림 {n}"/><pic:cNvPicPr/></pic:nvPicPr>'
                      f'<pic:blipFill><a:blip r:embed="rIdP{n}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
                      '<a:ln w="6350"><a:solidFill><a:srgbClr val="B8C2D0"/></a:solidFill></a:ln></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>')
        self.p(f"그림 {self.fign}. {p['caption']}", align="center", size=19, color="555555")

    def page(self):
        self.x.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')

    def table(self, head, rows, widths):
        """widths = 쪽 폭(9350 = A4 본문)을 나눈 값들"""
        def cell(t, w, hd=False, first=False):
            fill = f'<w:shd w:val="clear" w:color="auto" w:fill="{NAVY}"/>' if hd else ""
            return (f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{fill}</w:tcPr><w:p><w:pPr><w:pStyle w:val="Cell"/></w:pPr>'
                    f'{self.run(t, bold=hd or first, color="FFFFFF" if hd else "")}</w:p></w:tc>')
        b = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="B8C2D0"/>' for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
        out = [f'<w:tbl><w:tblPr><w:tblW w:w="{sum(widths)}" w:type="dxa"/><w:tblBorders>{b}</w:tblBorders><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="110" w:type="dxa"/><w:right w:w="110" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>'
               + "".join(f'<w:gridCol w:w="{w}"/>' for w in widths) + "</w:tblGrid>"]
        out.append('<w:tr><w:trPr><w:cantSplit/><w:tblHeader/></w:trPr>' + "".join(cell(t, w, hd=True) for t, w in zip(head, widths)) + "</w:tr>")
        for r in rows:
            out.append("<w:tr><w:trPr><w:cantSplit/></w:trPr>" + "".join(cell(t, w, first=k == 0) for k, (t, w) in enumerate(zip(r, widths))) + "</w:tr>")
        self.x.append("".join(out) + "</w:tbl>")
        self.p()

    def pairs(self, rows):
        """왼쪽 이름 · 오른쪽 글(문제·원인·해결 표)"""
        b = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="B8C2D0"/>' for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
        rows = [(k, v) for k, v in rows if v]
        out = [f'<w:tbl><w:tblPr><w:tblW w:w="9350" w:type="dxa"/><w:tblBorders>{b}</w:tblBorders><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="110" w:type="dxa"/><w:right w:w="110" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid><w:gridCol w:w="1350"/><w:gridCol w:w="8000"/></w:tblGrid>']
        for n, (k, v) in enumerate(rows):
            kn = "<w:keepNext/>" if n < len(rows) - 1 else ""        # 한 문제의 표가 쪽 사이에서 잘리지 않게
            if v:
                out.append('<w:tr><w:trPr><w:cantSplit/></w:trPr><w:tc><w:tcPr><w:tcW w:w="1350" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="EEF2F8"/></w:tcPr>'
                           f'<w:p><w:pPr><w:pStyle w:val="Cell"/>{kn}</w:pPr>{self.run(k, bold=True, color=NAVY)}</w:p></w:tc>'
                           f'<w:tc><w:tcPr><w:tcW w:w="8000" w:type="dxa"/></w:tcPr><w:p><w:pPr><w:pStyle w:val="Cell"/>{kn}</w:pPr>{self.run(v)}</w:p></w:tc></w:tr>')
        self.x.append("".join(out) + "</w:tbl>")
        self.p()

    def save(self, title: str) -> bytes:
        W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
        head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        doc = (f'{head}<w:document {W}><w:body>{"".join(self.x)}<w:sectPr><w:footerReference w:type="default" r:id="rId2"/><w:pgSz w:w="11906" w:h="16838"/>'
               '<w:pgMar w:top="1440" w:right="1278" w:bottom="1300" w:left="1278" w:header="700" w:footer="600" w:gutter="0"/><w:titlePg/></w:sectPr></w:body></w:document>')

        def st(sid, name, ppr="", rpr="", based="Normal", nxt="Normal"):
            return (f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{name}"/>' + (f'<w:basedOn w:val="{based}"/><w:next w:val="{nxt}"/>' if sid != "Normal" else "")
                    + f'<w:qFormat/><w:pPr>{ppr}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>')

        def sz(n, bold=True, color=NAVY):
            return ("<w:b/>" if bold else "") + f'<w:color w:val="{color}"/><w:sz w:val="{n}"/><w:szCs w:val="{n}"/>'
        styles = (f'{head}<w:styles {W}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:eastAsia="{FONT}" w:cs="{FONT}"/><w:sz w:val="21"/><w:szCs w:val="21"/><w:lang w:val="ko-KR" w:eastAsia="ko-KR"/></w:rPr></w:rPrDefault></w:docDefaults>'
                  + st("Normal", "Normal", '<w:spacing w:after="120" w:line="320" w:lineRule="auto"/>')
                  + st("Title", "Title", '<w:spacing w:before="3600" w:after="200"/><w:jc w:val="center"/>', sz(46))
                  + st("Subtitle", "Subtitle", '<w:spacing w:after="200"/><w:jc w:val="center"/>', sz(28, False, "555555"))
                  + st("Heading1", "heading 1", f'<w:keepNext/><w:pBdr><w:bottom w:val="single" w:sz="8" w:space="4" w:color="{NAVY}"/></w:pBdr><w:spacing w:before="420" w:after="180"/><w:outlineLvl w:val="0"/>', sz(32))
                  + st("Heading2", "heading 2", '<w:keepNext/><w:spacing w:before="260" w:after="100"/><w:outlineLvl w:val="1"/>', sz(25))
                  + st("ListBullet", "List Bullet", '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr><w:spacing w:after="60"/><w:ind w:left="420" w:hanging="260"/>')
                  + st("Cell", "Table Cell", '<w:spacing w:before="50" w:after="50" w:line="276" w:lineRule="auto"/>', '<w:sz w:val="19"/><w:szCs w:val="19"/>')
                  + "</w:styles>")
        num = (f'{head}<w:numbering {W}><w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/><w:lvlJc w:val="left"/>'
               '<w:pPr><w:ind w:left="420" w:hanging="260"/></w:pPr></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>')
        foot = (f'{head}<w:ftr {W}><w:p><w:pPr><w:pStyle w:val="Cell"/><w:jc w:val="center"/></w:pPr><w:r><w:t xml:space="preserve">- </w:t></w:r><w:fldSimple w:instr=" PAGE "><w:r><w:t>1</w:t></w:r></w:fldSimple>'
                '<w:r><w:t xml:space="preserve"> -</w:t></w:r></w:p></w:ftr>')
        ct = (f'{head}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
              '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Default Extension="jpg" ContentType="image/jpeg"/>' + "".join(f'<Override PartName="/word/{n}.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.{t}+xml"/>'
              for n, t in (("document", "document.main"), ("styles", "styles"), ("footer1", "footer"), ("numbering", "numbering")))
              + '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>')
        R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

        def rels(items):
            return f'{head}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(f'<Relationship Id="{i}" Type="{t}" Target="{g}"/>' for i, t, g in items) + "</Relationships>"
        core = (f'{head}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{_clean(title)}</dc:title></cp:coreProperties>')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", ct)
            z.writestr("_rels/.rels", rels([("rId1", R + "/officeDocument", "word/document.xml"), ("rId2", "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties", "docProps/core.xml")]))
            z.writestr("docProps/core.xml", core)
            z.writestr("word/document.xml", doc)
            z.writestr("word/styles.xml", styles)
            z.writestr("word/numbering.xml", num)
            z.writestr("word/footer1.xml", foot)
            z.writestr("word/_rels/document.xml.rels", rels([("rId1", R + "/styles", "styles.xml"), ("rId2", R + "/footer", "footer1.xml"), ("rId3", R + "/numbering", "numbering.xml")]
                                                                 + [(f"rIdP{k}", R + "/image", f"media/p{k}.{e}") for k, (_, e) in enumerate(self.media, 1)]))
            for k, (data, e) in enumerate(self.media, 1):
                z.writestr(f"word/media/p{k}.{e}", data)
        return buf.getvalue()


def build(doc: dict, io_rows: list[dict] | None = None, facts: list[tuple] | None = None, D=Doc, figs: dict | None = None) -> bytes:
    """브리핑 문서 → .docx 바이트. io_rows = lesson.io_rows(부록) · facts = [(이름, 값)] (CPU · 연결 …)"""
    P, d = doc.get("parts") or {}, D()
    o, eq, te, pr, cl, rp = (P.get(k) or {} for k in ("overview", "equipment", "tech", "problems", "closing", "report"))
    title = o.get("title") or str(doc.get("title") or "").split("/")[0].strip()
    d.p(title, "Title")
    d.p(o.get("subtitle") or "프로젝트 결과 보고서", "Subtitle")
    d.p("프로젝트 결과 보고서", align="center", before=1200, size=24, color="555555")
    d.p(time.strftime("%Y년 %m월 %d일").replace("년 0", "년 ").replace("월 0", "월 "), align="center", color="555555")
    d.p("이름 · 소속: ______________________", align="center", before=2400)
    d.page()
    if rp.get("abstract"):
        d.h("요약")
        d.paras(rp["abstract"])
    n = 0

    def fig(slot):
        for x in (figs or {}).get(slot) or []:
            d.image(x)

    def sec(t):
        nonlocal n
        n += 1
        d.h(f"{n}. {t}")
        return n
    if o:
        k = sec("프로젝트 개요")
        if rp.get("purpose"):
            d.h(f"{k}.1 목적", 2)
            d.paras(rp["purpose"])
        d.h(f"{k}.{2 if rp.get('purpose') else 1} 주요 기능", 2)
        d.bullets(o.get("summary"))
    if facts:
        sec("시스템 구성")
        d.paras(rp.get("system"))
        d.table(("항목", "내용"), facts, (2600, 6750))
    if o.get("flow"):
        sec("공정 흐름")
        d.paras(rp.get("process"))
        d.table(("순서", "공정", "하는 일"), [(str(i), f["step"], f["what"]) for i, f in enumerate(o["flow"], 1)], (900, 2850, 5600))
        fig("flow")
    if eq.get("items"):
        sec("사용한 설비")
        d.paras(rp.get("equipment"))
        d.table(("설비", "사용한 곳", "이유와 방법"), [(x["name"], x["use"], x["why"]) for x in eq["items"]], (2250, 3400, 3700))
        fig("equipment")
    if te.get("items"):
        sec("적용한 제어 기술")
        d.paras(rp.get("tech"))
        d.table(("기술", "사용한 곳", "적용하지 않으면"), [(x["name"], x["use"], x["why"]) for x in te["items"]], (2250, 3400, 3700))
        fig("tech")
    if pr.get("items"):
        k = sec("문제점과 해결 방법")
        d.paras(rp.get("problems"))
        for i, x in enumerate(pr["items"], 1):
            d.h(f"{k}.{i} {x['title']}", 2)
            d.pairs([("구분", KIND.get(x["kind"], "")), ("위치", x["where"]), ("문제", x["situation"]), ("원인", x["cause"]), ("해결", x["solution"]), ("배운 점", x["lesson"])])
            fig(f"problem:{i - 1}")
    if cl:
        k = sec("결과 및 고찰")
        if cl.get("results"):
            d.h(f"{k}.1 결과", 2)
            d.bullets(cl["results"])
        if cl.get("improve"):
            d.h(f"{k}.2 개선할 점", 2)
            d.bullets(cl["improve"])
        if rp.get("conclusion"):
            d.h(f"{k}.3 결론", 2)
            d.paras(rp["conclusion"])
    if io_rows:
        d.page()
        d.h("부록. 입출력(I/O) 할당표")
        d.table(("PLC 장치", "구분", "이름"), [(str(r["dev"]), r["kind"].split(" (")[0], r["name"]) for r in sorted(io_rows, key=lambda r: (r["table"], len(str(r["dev"])), str(r["dev"])))], (1700, 3150, 4500))
    return d.save(title)
