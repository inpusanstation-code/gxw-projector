"""완성 뒤 '발표 브리핑' 만들기 — 발표 화면(슬라이드) + 발표자 대본.

사용자(2026-12-07): "발표 브리핑용 문서도 만들어지도록 … 어떤 설비, 기술을 어떤 용도로 썼으며 어떤 어려움이 있었고 어떻게 해결하였는지
(AI 입장에서 까다로웠던 부분이나, 일반적인 학생의 수준에서 어렵게 여겨지는 공정에 대한 문제상황을 가정하여 문제점과 해결방법을 설명)".

부분(PARTS)마다 AI에게 JSON으로 받는다 — 한 부분이 실패해도 나머지는 계속, 그 부분만 다시. 결과는 data/briefings/, 문서는 to_html(혼자 열리는 HTML — 화면 발표 · 인쇄).
어려움은 두 가지로 나눠 표시한다: 실제(앱의 작업 기록 · 사용자가 적은 것) / 예상(흔히 겪는 문제를 가정). 앱 기록에 없는 것을 '겪었다'고 쓰지 않는다.
"""
from __future__ import annotations

import html
import json
import threading
import time

import prompts
import tutor

PARTS = [("overview", "1. 프로젝트 소개"), ("equipment", "2. 사용한 설비"), ("tech", "3. 사용한 기술"),
         ("problems", "4. 어려웠던 점과 해결"), ("closing", "5. 결과와 예상 질문"), ("report", "6. 보고서 글"), ("shots", "7. 그림")]
MAX_IL = 46000
MINUTES = (5, 10, 15)


# ---------------------------------------------------------------- AI에게 줄 자료
def worklog_file(api):
    import app
    return app.DATA / "worklog" / (api._map_file(api._loaded).stem + ".json")


def worklog(api) -> list[dict]:
    try:
        d = json.loads(worklog_file(api).read_text(encoding="utf-8"))
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def worklog_add(api, ask: str, report: str) -> None:
    """AI에게 시킨 일과 보고를 프로젝트마다 남긴다(브리핑의 '실제로 겪은 어려움') — 60개까지"""
    if not getattr(api, "_loaded", None) or not str(report or "").strip():
        return
    f, log = worklog_file(api), worklog(api)
    log.append({"at": time.strftime("%Y-%m-%d %H:%M"), "ask": str(ask or "")[:600], "report": str(report)[:1800]})
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        t = f.with_suffix(".tmp")
        t.write_text(json.dumps(log[-60:], ensure_ascii=False, indent=1), encoding="utf-8")
        t.replace(f)
    except OSError:
        pass


def record_text(api, notes: str = "") -> str:
    """실제 기록: 사용자가 적은 것 + AI가 한 일"""
    out = []
    if notes.strip():
        out.append("[사용자가 직접 적은 어려움 — 실제 겪은 것]\n" + notes.strip()[:3000])
    rows = [f"- {r['at']} 요청: {r['ask'][:300]}\n  보고: {r['report'][:700]}" for r in worklog(api)[-25:]]
    hist = [str(h)[:700] for h in getattr(api, "_agent_hist", None) or []]
    if rows or hist:
        out.append("[앱의 AI가 이 프로젝트에서 실제로 한 일의 기록]\n" + "\n".join(rows + hist))
    return "\n\n".join(out)


def material(api, notes: str = "") -> str:
    """래더 전체(줄이지 않음) · 장치 이름 · 연결 · Factory IO 설비 · 실제 기록"""
    L, parts = api._loaded, []
    il = "\n".join(str(i) for i in L.instructions)
    if len(il) > MAX_IL:                                     # 아주 큰 래더: 설명문과 출력·단계 명령만
        il = "\n".join(x for x in il.split("\n") if x.startswith(("NOTE", "OUT", "SET", "MOV", "LD="))) [:MAX_IL] + "\n(큰 래더라 설명문과 주요 명령만 실었다)"
    parts.append(("프로젝트", f"{L.title} · CPU {L.cpu or '모름'} · 연결 {'OPC UA' if getattr(api, '_opc', None) else 'Modbus TCP'}"))
    parts.append(("래더 전체 (명령 목록 — NOTE는 회로 설명문)", il))
    used = {o.text for i in L.instructions for o in i.operands}
    parts.append(("장치 이름", tutor._name_table(api, used)[:14000]))
    try:
        parts.append(("Factory IO 설비", tutor._factoryio(api)[:12000]))
    except Exception:  # noqa: BLE001 — Factory IO가 꺼져 있어도 만든다
        pass
    rec = record_text(api, notes)
    parts.append(("실제 기록", rec or "(없음 — 실제로 겪은 어려움의 기록이 없다. 모두 kind 'expected'로 쓸 것)"))
    return "\n\n".join(f"[{t}]\n{x}" for t, x in parts)


SYSTEM = """You prepare a Korean presentation briefing for a student team that built a factory-automation project: a PLC ladder program driving a Factory IO scene. The audience is teachers and classmates.
You get the real ladder, device names, equipment list and work records. Reply with ONE JSON object exactly in the shape asked, nothing else.
Rules:
- All text in natural Korean. Slide text is short (one idea per line, under 45 characters); the spoken script ("say") is polite spoken Korean (합니다체) that can be read aloud as is.
- Use only equipment, tags and functions that are in the material. Never invent numbers (speeds, percentages, production counts). If something is not in the material, leave it out.
- Say what a thing is FOR and WHY it was chosen, not just its name. Explain a term in a few plain words the first time (예: 스태커 크레인 — 창고 칸에 넣고 꺼내는 크레인).
- Prefer plain names over device numbers; put a device number only where a listener would ask for it.
- No markdown."""

SHAPES = {
    "overview": ('{"title": "발표 제목", "subtitle": "한 줄 부제", "summary": ["이 프로젝트를 설명하는 3~4줄"], "flow": [{"step": "공정 이름", "what": "하는 일 한 줄"}], "say": "대본"}',
                 "프로젝트 소개. flow는 물건이 들어와서 나갈 때까지의 순서 5~8개. say는 인사와 프로젝트 소개, 전체 흐름까지."),
    "equipment": ('{"items": [{"name": "설비 이름", "use": "어디에 무엇을 하려고 썼나", "why": "왜 이 설비인가 / 어떻게 다루나"}], "say": "대본"}',
                  "사용한 설비 6~10개(종류별로 묶어서: 컨베이어·센서·가공기·비전·저울·푸셔·집게·RFID·창고 크레인·엘리베이터 등 실제로 있는 것만). 공정 순서대로."),
    "tech": ('{"items": [{"name": "기술 이름", "use": "이 프로젝트의 어디에 어떤 용도로 썼나", "why": "안 썼다면 어떤 문제가 생기나"}], "say": "대본"}',
             "사용한 제어 기술 6~9개(예: 단계(시퀀스) 제어, 자기유지, 인터록, 타이머·카운터, FB(기능 블록), 색인 레지스터로 창고 칸 다루기, 아날로그 제어, RFID, OPC UA/Modbus 통신, HMI·SCADA — 래더에 실제로 있는 것만)."),
    "problems": ('{"items": [{"title": "문제를 한 줄로", "kind": "actual 또는 expected", "where": "어느 공정·설비", "situation": "어떤 일이 벌어지나(눈에 보이는 현상)", "cause": "왜 그런가(원인)", "solution": "어떻게 해결했나 — 이 래더에 실제로 있는 방법으로", "lesson": "배운 점 한 줄", "level": "학생에게 어려운 점 또는 AI에게도 까다로운 점"}], "say": "대본"}',
                 "어려웠던 점과 해결 6~8개, 중요한 것부터. 두 관점을 섞는다: (1) 일반적인 학생이 이 공정을 만들 때 막히는 곳 (2) AI에게도 까다로운 곳(화면을 직접 못 봐서 센서 신호로만 짐작, 통신 지연과 타이밍, 여러 설비가 동시에 같은 길을 쓰는 충돌, 리셋 뒤 PLC 기억과 실물의 어긋남 등). "
                 "kind는 [실제 기록]에 근거가 있는 것만 actual. 나머지는 이 공정에서 흔히 생기는 문제를 가정한 expected — 이때 situation은 '~하기 쉽다', solution은 '래더에서는 ~하도록 막았다'처럼 쓰고 겪은 척하지 않는다. "
                 "solution은 반드시 이 래더에 실제로 들어 있는 조건·타이머·인터록·단계에서 찾는다. say에서도 expected는 '이런 문제가 생기기 쉬워서 미리 이렇게 막았습니다'로 말한다."),
    "closing": ('{"results": ["이 프로젝트가 해내는 것 3~5줄"], "improve": ["아쉬운 점·앞으로 고칠 점 2~4줄"], "qa": [{"q": "예상 질문", "a": "답(두세 문장)"}], "say": "마무리 대본"}',
                "결과와 마무리. results는 래더로 확인되는 기능만(측정값을 지어내지 않는다). qa는 선생님·심사위원이 물을 만한 것 6~8개(왜 이렇게 했나, 이 신호가 없으면, 고장 나면, 실제 현장과 다른 점 등)."),
}

REPORT_FIELDS = ("abstract", "purpose", "system", "process", "equipment", "tech", "problems", "conclusion")
SHAPES["report"] = ('{' + ", ".join(f'"{k}": "..."' for k in REPORT_FIELDS) + '}',
                    "프로젝트 결과 보고서에 들어갈 글. 표와 목록은 앱이 앞 부분의 내용으로 따로 넣으니 그것을 되풀이하지 말고, 표 앞뒤를 잇는 설명을 보고서 문체('~하였다', '~한다')의 완전한 문장으로 쓴다. say는 쓰지 않는다. "
                    "abstract = 요약(무엇을 왜 만들었고 어떻게 구현했고 무엇을 확인했는지 5~7문장), purpose = 목적과 배경 4~5문장, system = 시스템 구성(PLC·Factory IO·통신·HMI가 어떻게 이어지는지) 4~6문장, "
                    "process = 물건이 들어와 나갈 때까지의 흐름 6~9문장, equipment = 설비를 고른 기준 3~4문장, tech = 제어 구조를 어떻게 짰는지 5~7문장, problems = 문제 해결의 접근 방법 3~5문장(expected인 문제를 겪은 것처럼 쓰지 않는다), "
                    "conclusion = 결론과 배운 점 5~6문장. 라인을 왼쪽·오른쪽이라 부르지 말고 다루는 제품 이름으로 부른다(예: 파랑·초록 라인, 금속 라인). 문단을 나눌 때는 줄바꿈.")


def ask(part: str, mat: str, minutes: int, done: dict) -> str:
    shape, task = SHAPES[part]
    chars = {5: 350, 10: 700, 15: 1100}.get(minutes, 700)    # 부분마다 말할 글자 수(한국어는 1분에 300자쯤)
    prev = {k: v for k, v in done.items() if k not in (part, "shots") and v}
    cut = 14000 if part == "report" else 5000
    head = f"\n\n[앞에서 이미 쓴 부분 — 내용이 어긋나지 않게]\n{json.dumps(prev, ensure_ascii=False)[:cut]}" if prev else ""
    return f"[할 일]\n{task}\n발표 시간은 모두 {minutes}분이다. 이 부분의 say는 {chars}자 안팎.\n\n[JSON 모양]\n{shape}{head}\n\n{mat}"


def _s(x, n=400) -> str:
    return str(x if x is not None else "").strip()[:n]


def clean(part: str, d: dict) -> dict:
    """AI의 JSON → 아는 모양만. 비었으면 ValueError"""
    def rows(key, fields, n):
        return [r for r in ({f: _s(x.get(f)) for f in fields} for x in d.get(key, []) or [] if isinstance(x, dict)) if r[fields[0]]][:n]

    def lines(key, n):
        return [_s(x, 200) for x in d.get(key, []) or [] if _s(x)][:n]
    out = {"say": _s(d.get("say"), 4000)}
    if part == "overview":
        out.update(title=_s(d.get("title"), 80), subtitle=_s(d.get("subtitle"), 120), summary=lines("summary", 6), flow=rows("flow", ("step", "what"), 9))
        ok = out["title"] and out["flow"]
    elif part == "report":
        out = {k: _s(d.get(k), 2500) for k in REPORT_FIELDS}
        ok = out["abstract"] or out["process"]
    elif part in ("equipment", "tech"):
        out["items"] = rows("items", ("name", "use", "why"), 12)
        ok = out["items"]
    elif part == "problems":
        out["items"] = rows("items", ("title", "kind", "where", "situation", "cause", "solution", "lesson", "level"), 10)
        for x in out["items"]:
            x["kind"] = "actual" if x["kind"] == "actual" else "expected"
        ok = out["items"]
    else:
        out.update(results=lines("results", 6), improve=lines("improve", 6), qa=rows("qa", ("q", "a"), 10))
        ok = out["results"] or out["qa"]
    if not ok:
        raise ValueError("AI의 답에 쓸 내용이 없습니다")
    return out


def blank(api) -> dict:
    return {"title": api._loaded.title, "path": api._loaded.path, "at": "", "minutes": 10, "notes": "", "parts": {}, "errors": {}}


class Briefing:
    """부분마다 차례로 만든다(스레드). view()를 화면이 물어 그린다."""

    def __init__(self, api, base: dict, only: str | None = None):
        self.api, self.only, self.doc = api, only, base
        if not only:
            base["parts"], base["errors"] = {}, {}
        self.state, self.now, self.note, self.stop = "running", "", "", threading.Event()

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def _run(self):
        try:
            mat = material(self.api, self.doc.get("notes") or "")
            real = bool(record_text(self.api, self.doc.get("notes") or ""))
            for pid, title in PARTS:
                if self.only and pid != self.only:
                    continue
                if self.stop.is_set():
                    self.state = "stopped"
                    return
                self.now = title
                self.doc["errors"].pop(pid, None)
                try:
                    if pid == "shots":                       # 문서에 넣을 래더 회로 · Factory IO 사진(docshots.py)
                        import docshots
                        self.doc["parts"][pid] = docshots.build(self.api, self.doc, self.api._pics_dir(), lambda t: setattr(self, "note", t), self.stop.is_set)
                        continue
                    d = self.api._llm().chat_json(SYSTEM, ask(pid, mat, int(self.doc.get("minutes") or 10), self.doc["parts"]), max_tokens=8000, timeout=420)
                    d = clean(pid, d)
                    if pid == "problems" and not real:       # 기록이 하나도 없으면 '실제'일 수 없다
                        for x in d["items"]:
                            x["kind"] = "expected"
                    self.doc["parts"][pid] = d
                except Exception as e:  # noqa: BLE001 — 한 부분이 안 돼도 나머지는 계속
                    self.doc["errors"][pid] = str(e) or type(e).__name__
            self.doc["at"] = time.strftime("%Y-%m-%d %H:%M")
            self.doc["prompt_version"] = prompts.VERSION
            self.state = "done"
        except Exception as e:  # noqa: BLE001
            self.state, self.now = "error", f"{type(e).__name__}: {e}"

    def view(self) -> dict:
        want = [p for p, _ in PARTS if not self.only or p == self.only]
        n = sum(1 for p in want if p in self.doc["errors"] or (p in self.doc["parts"] and (not self.only or self.state != "running")))
        return {"state": self.state, "now": self.now, "note": self.note, "done": n, "total": len(want), "doc": self.doc}


# ---------------------------------------------------------------- 발표 문서(HTML)
CSS = """*{box-sizing:border-box;word-break:keep-all;overflow-wrap:anywhere}body{margin:0;background:#e9edf3;color:#1c2430;font:20px/1.5 'Malgun Gothic','Apple SD Gothic Neo',sans-serif}
.bar{position:sticky;top:0;z-index:5;display:flex;gap:8px;align-items:center;padding:8px 16px;background:#1F3B66;color:#fff;font-size:14px}.bar b{flex:1}
.bar button{font:inherit;padding:4px 12px;border:1px solid #fff8;border-radius:5px;background:transparent;color:#fff;cursor:pointer}
.s{width:1120px;min-height:630px;margin:22px auto 0;padding:46px 60px 40px;background:#fff;box-shadow:0 2px 12px #0002;position:relative;display:flex;flex-direction:column}
.s h2{margin:0 0 24px;font-size:38px;color:#1F3B66;border-bottom:3px solid #2F80ED;padding-bottom:8px}.s .no{position:absolute;right:22px;bottom:12px;color:#98a2b3;font-size:14px}
.cover{justify-content:center;background:#1F3B66;color:#fff}.cover h1{font-size:52px;line-height:1.25;margin:0 0 16px}.cover p{font-size:24px;margin:0;color:#cfe0fb}.cover .no{color:#fff8}
ul{margin:0;padding-left:1.1em}li{margin:.5em 0;font-size:26px}.flow{display:grid;grid-template-columns:repeat(4,1fr);gap:20px}
.flow div{border:2px solid #2F80ED;border-radius:10px;padding:20px 18px;background:#f3f8ff;font-size:20px;min-height:170px}.flow b{display:block;color:#1F3B66;font-size:24px;margin-bottom:8px}.flow i{font-style:normal;color:#2F80ED;font-weight:700;margin-right:6px}
table{border-collapse:collapse;width:100%;font-size:20px}th{background:#1F3B66;color:#fff;text-align:left;padding:10px 14px}td{border-bottom:1px solid #d5dbe5;padding:11px 14px;vertical-align:top}td:first-child{font-weight:700;white-space:nowrap;color:#1F3B66}
.pb{display:grid;grid-template-columns:120px 1fr;gap:24px 22px;font-size:26px}.pb b{color:#fff;border-radius:6px;padding:4px 0;text-align:center;align-self:start;font-size:20px;margin-top:3px}
.pb .q{background:#C0392B}.pb .c{background:#B9770E}.pb .a{background:#1E8449}.pb .l{background:#1F3B66}
.tag{display:inline-block;font-size:16px;font-weight:700;border-radius:12px;padding:2px 12px;margin-left:12px;vertical-align:middle;background:#eef1f5;color:#566}.tag.actual{background:#fde8e4;color:#a5281b}.sub{color:#667;font-size:19px;margin:-10px 0 26px}
.say{width:1120px;margin:0 auto;padding:12px 60px 16px;background:#fffbe8;border-top:2px dashed #e0c65a;font-size:16px;white-space:pre-wrap;color:#4a4323}.say:before{content:'🎤 발표 대본';display:block;font-weight:700;margin-bottom:4px}
figure{margin:0;flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:0}figure img{max-width:100%;max-height:400px;border:1px solid #d5dbe5}figcaption{margin-top:12px;font-size:20px;color:#445}
.nosay .say{display:none}.qa dt{font-weight:700;color:#1F3B66;margin-top:.6em}.qa dd{margin:0 0 .2em 1.2em;font-size:18px}
body.show{background:#000;overflow:hidden}body.show .bar,body.show .say,body.show .doc{display:none}body.show .s{display:none;margin:0;position:fixed;left:50%;top:50%;box-shadow:none;height:630px;overflow:hidden}body.show .s.on{display:flex}body.show .s li{break-inside:avoid}
@media print{@page{size:A4 landscape;margin:8mm}body{background:#fff}.bar{display:none}.s,.say{width:100%;margin:0;box-shadow:none}.s{min-height:0;page-break-before:always;padding:20px 30px}.s:first-of-type{page-break-before:auto}.s,.s h2,th,.pb b,.flow div,.tag{-webkit-print-color-adjust:exact;print-color-adjust:exact}tr,.flow div{break-inside:avoid}}"""
JS = """const S=[...document.querySelectorAll('section.s')];let i=0;
function fit(){const k=Math.min(innerWidth/1120,innerHeight/630);S.forEach(s=>s.style.transform=document.body.classList.contains('show')?`translate(-50%,-50%) scale(${k})`:'')}
function go(n){i=Math.max(0,Math.min(S.length-1,n));S.forEach((s,k)=>s.classList.toggle('on',k===i))}
function show(on){document.body.classList.toggle('show',on);if(on){go(i);document.documentElement.requestFullscreen?.().catch(()=>{})}else if(document.fullscreenElement)document.exitFullscreen();fit()}
addEventListener('resize',fit);document.addEventListener('fullscreenchange',()=>{if(!document.fullscreenElement)show(false)});
addEventListener('keydown',e=>{if(!document.body.classList.contains('show'))return;if(['ArrowRight',' ','PageDown','Enter'].includes(e.key)){e.preventDefault();go(i+1)}else if(['ArrowLeft','PageUp','Backspace'].includes(e.key))go(i-1);else if(e.key==='Escape')show(false)});
document.addEventListener('click',e=>{if(document.body.classList.contains('show'))go(i+(e.clientX<innerWidth*.25?-1:1))});"""
KIND = {"actual": "실제 겪은 문제", "expected": "예상 문제 — 미리 대비"}


def slides(doc: dict, figs: dict | None = None) -> list[dict]:
    """문서 → [{cls, title, html, say}]"""
    e, P, out = html.escape, doc.get("parts") or {}, []

    def add(title, body, say="", cls=""):
        out.append({"title": title, "html": body, "say": say, "cls": cls})

    def fig(slot, title):                                    # 그림은 그 이야기 바로 다음 장에 크게
        import base64
        import docshots
        for p in (figs or {}).get(slot) or []:
            mime = "png" if p["ext"] == "png" else "jpeg"
            add(title, f"<figure><img style='width:{docshots.fit(p, 1000, 400, 1.7 if p['ext'] == 'png' else 1.1)[0]:.0f}px' src='data:image/{mime};base64,{base64.b64encode(p['data']).decode()}' alt=''><figcaption>{e(p['caption'])}</figcaption></figure>")

    def ul(x):
        return "<ul>" + "".join(f"<li>{e(t)}</li>" for t in x) + "</ul>"

    def table(head, items, n=5):
        for k in range(0, len(items), n):                    # 한 장에 n줄까지
            yield "<table><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr>" + "".join(
                "<tr>" + "".join(f"<td>{e(x[f])}</td>" for f in ("name", "use", "why")) + "</tr>" for x in items[k:k + n]) + "</table>"
    o = P.get("overview")
    if o:
        add("", f"<h1>{e(o['title'])}</h1><p>{e(o['subtitle'])}</p>", o["say"], "cover")
        if o["summary"]:
            add("프로젝트 소개", ul(o["summary"]))
        add("전체 공정 흐름", "<div class='flow'>" + "".join(f"<div><b><i>{k}</i>{e(f['step'])}</b>{e(f['what'])}</div>" for k, f in enumerate(o["flow"], 1)) + "</div>")
        fig("flow", "공정의 모습")
    for pid, title, head in (("equipment", "사용한 설비", ("설비", "어디에 썼나", "왜 · 어떻게")), ("tech", "사용한 기술", ("기술", "어디에 썼나", "없다면 생기는 문제"))):
        if P.get(pid):
            pages = list(table(head, P[pid]["items"]))
            for k, t in enumerate(pages):
                add(title + (f" ({k + 1}/{len(pages)})" if len(pages) > 1 else ""), t, P[pid]["say"] if k == 0 else "")
            fig(pid, title)
    pr = P.get("problems")
    if pr:
        add("어려웠던 점과 해결", "<ul>" + "".join(f"<li>{e(x['title'])}<span class='tag {x['kind']}'>{KIND[x['kind']]}</span></li>" for x in pr["items"]) + "</ul>", pr["say"])
        for k, x in enumerate(pr["items"], 1):
            rows = [("q", "문제", x["situation"]), ("c", "원인", x["cause"]), ("a", "해결", x["solution"]), ("l", "배운 점", x["lesson"])]
            add(f"{k}. {x['title']}", f"<p class='sub'>{e(x['where'])}<span class='tag {x['kind']}'>{KIND[x['kind']]}</span></p><div class='pb'>"
                + "".join(f"<b class='{c}'>{n}</b><span>{e(t)}</span>" for c, n, t in rows if t) + "</div>", x["level"] and "참고 — " + x["level"])
            fig(f"problem:{k - 1}", f"{k}. {x['title']}")
    c = P.get("closing")
    if c:
        if c["results"]:
            add("결과", ul(c["results"]), c["say"])
        if c["improve"]:
            add("앞으로 고칠 점", ul(c["improve"]), "" if c["results"] else c["say"])
        add("", "<h1>감사합니다</h1><p>질문을 받겠습니다</p>", "", "cover")
    return out


PDF_CSS = "@media print{@page{size:1120px 630px;margin:0}.say,.doc,.bar{display:none!important}.s,.s:first-of-type{width:1120px;height:630px;min-height:630px;padding:46px 60px 40px;overflow:hidden}}"


def to_html(doc: dict, pdf: bool = False, figs: dict | None = None) -> str:
    """혼자 열리는 HTML 한 장 — [발표 시작]은 전체 화면 슬라이드, 인쇄하면 한 장에 하나씩. 예상 질문은 화면 발표에는 안 나온다."""
    e = html.escape
    sl = slides(doc, figs)
    o = (doc.get("parts") or {}).get("overview") or {}
    out = ["<!doctype html><html lang='ko'><head><meta charset='utf-8'>", f"<title>{e(o.get('title') or doc['title'])} — 발표</title><style>{CSS}{PDF_CSS if pdf else ""}</style></head><body>",
           "<div class='bar'><b>발표 브리핑</b><button onclick='event.stopPropagation();show(true)'>▶ 발표 시작 (← → 로 넘김)</button>"
           "<button onclick=\"document.body.classList.toggle('nosay')\">대본 보이기/숨기기</button><button onclick='print()'>인쇄 · PDF</button></div>"]
    for k, s in enumerate(sl, 1):
        out.append(f"<section class='s {s['cls']}'>" + (f"<h2>{e(s['title'])}</h2>" if s["title"] else "") + s["html"] + f"<span class='no'>{k} / {len(sl)}</span></section>")
        if s["say"]:
            out.append(f"<div class='say'>{e(s['say'])}</div>")
    qa = ((doc.get("parts") or {}).get("closing") or {}).get("qa") or []
    if qa:
        out.append("<div class='doc'><div class='s' style='min-height:0;display:block'><h2>예상 질문과 답 (발표자용)</h2><dl class='qa'>" + "".join(f"<dt>Q. {e(x['q'])}</dt><dd>{e(x['a'])}</dd>" for x in qa) + "</dl></div></div>")
    out.append(f"<script>{JS}</script></body></html>")
    return "\n".join(out)
