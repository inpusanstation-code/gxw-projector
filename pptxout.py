"""발표 브리핑 → PowerPoint(.pptx) — 새 의존성 없이 직접 쓴다. 글·표는 PowerPoint에서 그대로 고칠 수 있고, 대본은 슬라이드 노트에 든다."""
from __future__ import annotations

import io
import zipfile
from xml.sax.saxutils import escape

E = 9525                                                  # 1px = 9525 EMU, 슬라이드 1280×720 px
NAVY, BLUE, FONT = "1F3B66", "2F80ED", "맑은 고딕"
NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
GRP = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
KIND = {"actual": "실제 겪은 문제", "expected": "예상하고 대비한 문제"}


def _t(s) -> str:
    return escape("".join(c for c in str(s or "") if c == "\n" or ord(c) >= 32))


def _fill(c) -> str:
    return f'<a:solidFill><a:srgbClr val="{c}"/></a:solidFill>' if c else "<a:noFill/>"


def _run(s, size, color="1C2430", bold=False) -> str:
    return (f'<a:r><a:rPr lang="ko-KR" sz="{size * 100}" b="{int(bold)}">{_fill(color)}<a:latin typeface="{FONT}"/><a:ea typeface="{FONT}"/></a:rPr>'
            f'<a:t>{_t(s)}</a:t></a:r>')


class Slide:
    def __init__(self, say=""):
        self.x, self.n, self.say, self.bg, self.pics = [], 1, say, "", []

    def box(self, x, y, w, h, paras, fill="", line="", anchor="t", name="글"):
        """paras = [문단 XML]"""
        self.n += 1
        ln = f'<a:ln w="19050">{_fill(line)}</a:ln>' if line else "<a:ln><a:noFill/></a:ln>"
        self.x.append(f'<p:sp><p:nvSpPr><p:cNvPr id="{self.n}" name="{name} {self.n}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{x * E}" y="{y * E}"/><a:ext cx="{w * E}" cy="{h * E}"/></a:xfrm>'
                      f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{_fill(fill)}{ln}</p:spPr>'
                      f'<p:txBody><a:bodyPr wrap="square" anchor="{anchor}"><a:normAutofit/></a:bodyPr><a:lstStyle/>{"".join(paras) or "<a:p/>"}</p:txBody></p:sp>')

    def title(self, t):
        self.box(60, 36, 1160, 66, [f"<a:p>{_run(t, 32, NAVY, True)}</a:p>"], anchor="ctr", name="제목")
        self.box(70, 104, 1140, 4, [], fill=BLUE, name="줄")

    def bullets(self, items, size=24, y=140, h=520):
        pp = ('<a:pPr marL="342900" indent="-342900"><a:lnSpc><a:spcPct val="115000"/></a:lnSpc><a:spcAft><a:spcPts val="1000"/></a:spcAft>'
              '<a:buFont typeface="Arial"/><a:buChar char="•"/></a:pPr>')
        self.box(60, y, 1160, h, [f"<a:p>{pp}{_run(t, size)}</a:p>" for t in items])

    def table(self, head, rows, widths, size=16, y=132, heights=62):
        self.n += 1

        def cell(t, hd=False, first=False, k=0):
            return (f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p>{_run(t, size, "FFFFFF" if hd else NAVY if first else "1C2430", hd or first)}</a:p></a:txBody>'
                    f'<a:tcPr anchor="ctr" marL="110000" marR="110000">{_fill(NAVY if hd else "F3F6FB" if k % 2 else "FFFFFF")}</a:tcPr></a:tc>')
        rs = [f'<a:tr h="{46 * E}">' + "".join(cell(t, hd=True) for t in head) + "</a:tr>"] if head else []
        rs += [f'<a:tr h="{heights * E}">' + "".join(cell(t, first=c == 0, k=k) for c, t in enumerate(r)) + "</a:tr>" for k, r in enumerate(rows)]
        self.x.append(f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{self.n}" name="표 {self.n}"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr>'
                      f'<p:xfrm><a:off x="{70 * E}" y="{y * E}"/><a:ext cx="{sum(widths) * E}" cy="{(46 + heights * len(rows)) * E}"/></p:xfrm>'
                      '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table"><a:tbl><a:tblPr/><a:tblGrid>'
                      + "".join(f'<a:gridCol w="{w * E}"/>' for w in widths) + f'</a:tblGrid>{"".join(rs)}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>')

    def picture(self, p):
        """제목 아래 가운데에 그림 + 설명"""
        import docshots
        w, h = docshots.fit(p, 1120, 470, 1.9 if p["ext"] == "png" else 1.2)      # 래더는 2배로 그려 두어 키워도 또렷하다
        x, y = int(640 - w / 2), int(130 + (470 - h) / 2)
        self.pics.append(p)
        self.n += 1
        self.x.append(f'<p:pic><p:nvPicPr><p:cNvPr id="{self.n}" name="그림 {self.n}" descr="{_t(p["caption"]).replace(chr(34), "")}"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="rId{len(self.pics) + 1}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
                      f'<p:spPr><a:xfrm><a:off x="{x * E}" y="{y * E}"/><a:ext cx="{int(w * E)}" cy="{int(h * E)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:ln w="9525">{_fill("D5DBE5")}</a:ln></p:spPr></p:pic>')
        self.box(60, 615, 1160, 44, [f'<a:p><a:pPr algn="ctr"/>{_run(p["caption"], 18, "445066")}</a:p>'])

    def xml(self, no) -> str:
        bg = f"<p:bg><p:bgPr>{_fill(self.bg)}<a:effectLst/></p:bgPr></p:bg>" if self.bg else ""
        if not self.bg:
            self.box(1140, 676, 100, 30, [f'<a:p><a:pPr algn="r"/>{_run(no, 11, "98A2B3")}</a:p>'], name="쪽")
        return f'{HEAD}<p:sld {NS}><p:cSld>{bg}<p:spTree>{GRP}{"".join(self.x)}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'


def _cover(big, small, say=""):
    s = Slide(say)
    s.bg = NAVY
    s.box(90, 200, 1100, 170, [f"<a:p>{_run(big, 40, 'FFFFFF', True)}</a:p>"], anchor="b")
    s.box(90, 380, 1100, 60, [f"<a:p>{_run(small, 20, 'CFE0FB')}</a:p>"])
    return s


def slides(doc: dict, figs: dict | None = None) -> list[Slide]:
    P, out = doc.get("parts") or {}, []

    def add(title, say=""):
        s = Slide(say)
        s.title(title)
        out.append(s)
        return s

    def fig(slot, title):
        for p in (figs or {}).get(slot) or []:
            add(title).picture(p)
    o = P.get("overview")
    if o:
        out.append(_cover(o["title"], o["subtitle"], o["say"]))
        if o["summary"]:
            add("프로젝트 소개").bullets(o["summary"])
        s = add("전체 공정 흐름")
        for k, f in enumerate(o["flow"][:8]):
            head = f'<a:p><a:pPr><a:spcAft><a:spcPts val="800"/></a:spcAft></a:pPr>{_run(f"{k + 1}  ", 20, BLUE, True)}{_run(f["step"], 20, NAVY, True)}</a:p>'
            s.box(70 + k % 4 * 290, 150 + k // 4 * 250, 270, 220, [head, f'<a:p>{_run(f["what"], 16)}</a:p>'], fill="F3F8FF", line=BLUE)
        fig("flow", "공정의 모습")
    for pid, title, head in (("equipment", "사용한 설비", ("설비", "어디에 썼나", "왜 · 어떻게")), ("tech", "사용한 기술", ("기술", "어디에 썼나", "없다면 생기는 문제"))):
        it = (P.get(pid) or {}).get("items") or []
        n = -(-len(it) // 5)
        for k in range(n):
            s = add(title + (f" ({k + 1}/{n})" if n > 1 else ""), P[pid]["say"] if k == 0 else "")
            s.table(head, [(x["name"], x["use"], x["why"]) for x in it[k * 5:k * 5 + 5]], (260, 420, 460), size=18, heights=88)
        if n:
            fig(pid, title)
    pr = P.get("problems")
    if pr:
        add("어려웠던 점과 해결", pr["say"]).bullets([f"{x['title']}  ({KIND[x['kind']]})" for x in pr["items"]], size=22)
        for k, x in enumerate(pr["items"], 1):
            s = add(f"{k}. {x['title']}", x["level"] and "참고 — " + x["level"])
            s.box(60, 118, 1160, 40, [f"<a:p>{_run(x['where'] + '  ·  ' + KIND[x['kind']], 16, '667085')}</a:p>"])
            rows = [(n, x[f]) for n, f in (("문제", "situation"), ("원인", "cause"), ("해결", "solution"), ("배운 점", "lesson")) if x[f]]
            s.table((), rows, (150, 990), size=20, y=180, heights=100)
            fig(f"problem:{k - 1}", f"{k}. {x['title']}")
    c = P.get("closing")
    if c:
        if c["results"]:
            add("결과", c["say"]).bullets(c["results"])
        if c["improve"]:
            add("앞으로 고칠 점", "" if c["results"] else c["say"]).bullets(c["improve"])
        qa = "\n\n".join(f"Q. {x['q']}\nA. {x['a']}" for x in c["qa"])
        out.append(_cover("감사합니다", "질문을 받겠습니다", "[예상 질문]\n" + qa if qa else ""))
    return out


def _theme() -> str:
    cl = "".join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k, v in (
        ("dk1", "1C2430"), ("lt1", "FFFFFF"), ("dk2", NAVY), ("lt2", "EEF2F8"), ("accent1", BLUE), ("accent2", "C0392B"), ("accent3", "1E8449"),
        ("accent4", "B9770E"), ("accent5", NAVY), ("accent6", "667085"), ("hlink", BLUE), ("folHlink", "667085")))
    f = f'<a:latin typeface="{FONT}"/><a:ea typeface="{FONT}"/><a:cs typeface=""/>'
    sf = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    ln = f'<a:ln w="9525">{sf}</a:ln>'
    ef = "<a:effectStyle><a:effectLst/></a:effectStyle>"
    return (f'{HEAD}<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="GXW"><a:themeElements><a:clrScheme name="GXW">{cl}</a:clrScheme>'
            f'<a:fontScheme name="GXW"><a:majorFont>{f}</a:majorFont><a:minorFont>{f}</a:minorFont></a:fontScheme>'
            f'<a:fmtScheme name="GXW"><a:fillStyleLst>{sf * 3}</a:fillStyleLst><a:lnStyleLst>{ln * 3}</a:lnStyleLst><a:effectStyleLst>{ef * 3}</a:effectStyleLst>'
            f'<a:bgFillStyleLst>{sf * 3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>')


def build(doc: dict, figs: dict | None = None) -> bytes:
    sl = slides(doc, figs)
    media: dict[str, bytes] = {}
    CM = '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" ' + " ".join(f'accent{i}="accent{i}"' for i in range(1, 7)) + ' hlink="hlink" folHlink="folHlink"/>'
    CMO = "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>"
    f: dict[str, str] = {}

    def rels(path, items):
        f[path] = (f'{HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i}" Type="{R}{t}" Target="{g}"/>' for i, (t, g) in enumerate(items, 1)) + "</Relationships>")
    types = [("/ppt/presentation.xml", "presentationml.presentation.main"), ("/ppt/slideMasters/slideMaster1.xml", "presentationml.slideMaster"),
             ("/ppt/slideLayouts/slideLayout1.xml", "presentationml.slideLayout"), ("/ppt/notesMasters/notesMaster1.xml", "presentationml.notesMaster"),
             ("/ppt/theme/theme1.xml", "theme"), ("/ppt/theme/theme2.xml", "theme")]
    rels("_rels/.rels", [("officeDocument", "ppt/presentation.xml")])
    f["ppt/theme/theme1.xml"] = f["ppt/theme/theme2.xml"] = _theme()
    bg = '<p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
    f["ppt/slideMasters/slideMaster1.xml"] = (f'{HEAD}<p:sldMaster {NS}><p:cSld>{bg}<p:spTree>{GRP}</p:spTree></p:cSld>{CM}'
                                              '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>')
    rels("ppt/slideMasters/_rels/slideMaster1.xml.rels", [("slideLayout", "../slideLayouts/slideLayout1.xml"), ("theme", "../theme/theme1.xml")])
    f["ppt/slideLayouts/slideLayout1.xml"] = f'{HEAD}<p:sldLayout {NS} type="blank"><p:cSld name="빈 화면"><p:spTree>{GRP}</p:spTree></p:cSld>{CMO}</p:sldLayout>'
    rels("ppt/slideLayouts/_rels/slideLayout1.xml.rels", [("slideMaster", "../slideMasters/slideMaster1.xml")])

    def ph(i, typ, name, x, y, w, h, body=""):
        idx = ' idx="1"' if typ == "body" else ""
        return (f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="{name}"/><p:cNvSpPr/><p:nvPr><p:ph type="{typ}"{idx}/></p:nvPr></p:nvSpPr>'
                f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
                + (f"<p:txBody><a:bodyPr/><a:lstStyle/>{body}</p:txBody>" if body else "") + "</p:sp>")

    def notes(say):
        paras = "".join(f'<a:p><a:r><a:rPr lang="ko-KR" sz="1200"/><a:t>{_t(s)}</a:t></a:r></a:p>' for s in str(say).split("\n")) if say else "<a:p/>"
        return ph(2, "sldImg", "그림", 685800, 1143000, 5486400, 3086100) + ph(3, "body", "노트", 685800, 4400550, 5486400, 3600450, paras)
    f["ppt/notesMasters/notesMaster1.xml"] = f'{HEAD}<p:notesMaster {NS}><p:cSld>{bg}<p:spTree>{GRP}{notes("")}</p:spTree></p:cSld>{CM}</p:notesMaster>'
    rels("ppt/notesMasters/_rels/notesMaster1.xml.rels", [("theme", "../theme/theme2.xml")])
    for k, s in enumerate(sl, 1):
        f[f"ppt/slides/slide{k}.xml"] = s.xml(f"{k} / {len(sl)}")
        types.append((f"/ppt/slides/slide{k}.xml", "presentationml.slide"))
        it = [("slideLayout", "../slideLayouts/slideLayout1.xml")]
        for j, p in enumerate(s.pics):
            media[f"ppt/media/p{k}_{j}.{p['ext']}"] = p["data"]
            it.append(("image", f"../media/p{k}_{j}.{p['ext']}"))
        if s.say:
            it.append(("notesSlide", f"../notesSlides/notesSlide{k}.xml"))
            types.append((f"/ppt/notesSlides/notesSlide{k}.xml", "presentationml.notesSlide"))
            f[f"ppt/notesSlides/notesSlide{k}.xml"] = f"{HEAD}<p:notes {NS}><p:cSld><p:spTree>{GRP}{notes(s.say)}</p:spTree></p:cSld>{CMO}</p:notes>"
            rels(f"ppt/notesSlides/_rels/notesSlide{k}.xml.rels", [("notesMaster", "../notesMasters/notesMaster1.xml"), ("slide", f"../slides/slide{k}.xml")])
        rels(f"ppt/slides/_rels/slide{k}.xml.rels", it)
    N = range(1, len(sl) + 1)
    f["ppt/presentation.xml"] = (f'{HEAD}<p:presentation {NS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
                                 '<p:notesMasterIdLst><p:notesMasterId r:id="rId2"/></p:notesMasterIdLst><p:sldIdLst>'
                                 + "".join(f'<p:sldId id="{255 + k}" r:id="rId{k + 2}"/>' for k in N)
                                 + f'</p:sldIdLst><p:sldSz cx="{1280 * E}" cy="{720 * E}"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    rels("ppt/_rels/presentation.xml.rels", [("slideMaster", "slideMasters/slideMaster1.xml"), ("notesMaster", "notesMasters/notesMaster1.xml")]
         + [("slide", f"slides/slide{k}.xml") for k in N] + [("theme", "theme/theme1.xml")])
    ct = (f'{HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Default Extension="jpg" ContentType="image/jpeg"/>'
          + "".join(f'<Override PartName="{p}" ContentType="application/vnd.openxmlformats-officedocument.{t}+xml"/>' for p, t in types) + "</Types>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        for p, x in [*f.items(), *media.items()]:
            z.writestr(p, x)
    return buf.getvalue()
