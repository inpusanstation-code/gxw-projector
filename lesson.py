"""완성 뒤 학생용 '구현 방법 설명' 만들기 (사용자: "최종 완성 후 학생들을 위한 구현 방법 설명 세션").

완성된 래더·I/O 매핑·연결 상태·Factory IO 장면(= tutor.context가 모으는 실제 값)으로 절(section)마다 글을 만든다.
I/O 표는 AI 없이 매핑에서 그대로 — 나머지 절은 앱의 AI 연결로(프롬프트 prompts.LESSON_TASKS).
한 절이 실패해도 나머지는 계속하고, 그 절만 다시 만들 수 있다. 결과는 프로젝트마다 data/lessons/에 저장, HTML로 내보낸다.
"""
from __future__ import annotations

import html
import threading
import time

import prompts
import tutor

# (id, 제목, 종류 table|ai, tutor.context 주제)
SECTIONS = [
    ("goal", "1. 이 공장이 하는 일", "ai", "process"),
    ("io", "2. 입출력(I/O) 표 — 무엇이 어디에 이어져 있나", "table", ""),
    ("link", "3. PLC와 Factory IO가 이어지는 원리", "ai", "link"),
    ("build", "4. 래더를 이렇게 짰다 — 순서대로", "ai", "process"),
    ("factory", "5. 설비가 움직이는 원리와 조건", "ai", "factoryio"),
    ("quiz", "6. 직접 해 보기 · 확인 문제", "ai", "quiz"),
]
TABLE_KO = {"inputs": "센서 → PLC (Discrete Input)", "outputs": "PLC → 액추에이터 (Coil)",
            "input_registers": "아날로그 센서 → PLC (Input Register)", "holding_registers": "PLC → 아날로그 출력 (Holding Register)"}


def io_rows(api) -> list[dict]:
    """I/O 표: 매핑에 있는 장치마다 {table, kind, dev, addr, name} — AI 없이 실제 값 그대로"""
    m = api._rt.mapping
    names = m.get("names") or {}
    rows = []
    for t, label in TABLE_KO.items():
        for dev, addr in (m.get(t) or {}).items():
            rows.append({"table": t, "kind": label, "dev": dev, "addr": addr, "name": names.get(dev, "")})
    return rows


def _link_topic(api) -> str:
    """지금 OPC UA 서버만 켜져 있으면 opc, 아니면 modbus"""
    rt = api._rt
    opc = bool(getattr(api, "_opc", None))
    return "opc" if opc and not (rt and rt.link) else "modbus"


def blank(api) -> dict:
    L = api._loaded
    secs = []
    for sid, title, kind, _ in SECTIONS:
        s = {"id": sid, "title": title, "kind": kind, "text": "", "error": ""}
        if kind == "table":
            s["rows"] = io_rows(api)
        secs.append(s)
    return {"title": L.title, "path": L.path, "at": "", "prompt_version": prompts.VERSION, "sections": secs}


class Lesson:
    """절마다 차례로 만든다(스레드). view()를 화면이 물어 그린다."""

    def __init__(self, api, base: dict | None = None, only: str | None = None):
        self.api, self.only = api, only
        self.doc = base if base and only else blank(api)
        for s in self.doc["sections"]:                       # 표는 늘 지금 매핑으로
            if s["kind"] == "table":
                s["rows"] = io_rows(api)
        self.state, self.now, self.stop = "running", "", threading.Event()

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def _run(self):
        api = self.api
        lv = api._settings.get()["level"]
        try:
            for sid, title, kind, topic in SECTIONS:
                if kind != "ai" or (self.only and sid != self.only):
                    continue
                if self.stop.is_set():
                    self.state = "stopped"
                    return
                sec = next(s for s in self.doc["sections"] if s["id"] == sid)
                self.now = title
                sec["error"] = ""
                try:
                    t = _link_topic(api) if topic == "link" else topic
                    ctx = tutor.context(api, t)
                    sec["text"] = api._llm().chat(prompts.lesson_system(lv), prompts.lesson_user(sid, ctx),
                                                  max_tokens=3000, timeout=300).strip()
                except Exception as e:  # noqa: BLE001 — 한 절이 안 돼도 나머지는 계속
                    sec["error"] = str(e) or type(e).__name__
            self.doc["at"] = time.strftime("%Y-%m-%d %H:%M")
            self.state = "done"
        except Exception as e:  # noqa: BLE001
            self.state, self.now = "error", f"{type(e).__name__}: {e}"

    def view(self) -> dict:
        ai = [s for s in self.doc["sections"] if s["kind"] == "ai" and (not self.only or s["id"] == self.only)]
        done = sum(1 for s in ai if s["text"] or s["error"])
        return {"state": self.state, "now": self.now, "done": done, "total": len(ai), "doc": self.doc}


def to_html(doc: dict) -> str:
    """혼자 열리는 HTML 한 장(인쇄용) — 글은 그대로, 줄바꿈만 살린다"""
    e = html.escape
    out = ["<!doctype html><html lang='ko'><head><meta charset='utf-8'>", f"<title>{e(doc['title'])} — 구현 방법 설명</title>",
           "<style>body{font:15px/1.7 'Malgun Gothic',sans-serif;max-width:860px;margin:32px auto;padding:0 20px;color:#222}"
           "h1{font-size:1.5rem;border-bottom:2px solid #1F3B66;padding-bottom:6px}h2{font-size:1.15rem;color:#1F3B66;margin-top:2em}"
           "p{white-space:pre-wrap;margin:.4em 0}table{border-collapse:collapse;width:100%;font-size:.92rem}"
           "th,td{border:1px solid #bbb;padding:3px 8px;text-align:left}th{background:#eef2f7}code{font-family:Consolas,monospace}"
           ".note{color:#777;font-size:.85rem}@media print{h2{break-after:avoid}}</style></head><body>",
           f"<h1>{e(doc['title'])} — 구현 방법 설명</h1>", f"<p class='note'>GXW Projector에서 만듦 · {e(doc.get('at') or '')}</p>"]
    for s in doc["sections"]:
        out.append(f"<h2>{e(s['title'])}</h2>")
        if s["kind"] == "table":
            rows = s.get("rows") or []
            if not rows:
                out.append("<p class='note'>이어진 입출력이 없습니다.</p>")
            else:
                out.append("<table><tr><th>종류</th><th>PLC 장치</th><th>주소</th><th>이름(Factory IO 태그)</th></tr>")
                out += [f"<tr><td>{e(r['kind'])}</td><td><code>{e(str(r['dev']))}</code></td><td>{e(str(r['addr']))}</td><td>{e(r['name'])}</td></tr>" for r in rows]
                out.append("</table>")
        elif s["text"]:
            out.append(f"<p>{e(s['text'])}</p>")
        else:
            out.append(f"<p class='note'>{e(s['error'] or '아직 만들지 않았습니다.')}</p>")
    out.append("</body></html>")
    return "\n".join(out)
