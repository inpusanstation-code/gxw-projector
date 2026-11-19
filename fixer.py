"""문제 고치기 — 학생이 Factory IO를 보며 "여기서 이렇게 잘못된다"고 적으면 AI가 래더(와 장치 값)를 고친다.

사용자: "factory io를 보면서 문제가 생기는 부분을 앱에서 프롬프트로 설명하면 실시간으로 ai가 수정" → 확인 후 적용(A) + 자동 적용 스위치.

AI는 화면을 못 본다. 눈 노릇은 `Recorder`: 매핑된 센서·출력과 프로그램의 장치가 **언제 무엇으로 바뀌었는지** 최근 기록.
흐름: `propose`(상황 + 기록 + 문제 글 → JSON 수정안) → `build`(회로 단위 고침을 지금 프로그램에 입혀 새 명령 목록·전후 비교·검사)
→ 화면에서 [적용](`Api.fix_apply` — 실행 중인 프로그램에 바로, 되돌리기 쌓음) → 몇 초 뒤 `verify`(적용 뒤 기록으로 고쳐졌는지, 아니면 다음 수정안).
고칠 수 있는 것: 래더, 장치 값. **Factory IO 장면(센서 위치·부품)은 못 고친다** — AI는 scene_advice로 알려만 준다.
"""
from __future__ import annotations

import collections
import json
import threading
import time

import prompts
import tutor
from gxw_ladder.ilcsv import parse_il_text
from gxw_ladder.ladder import step_numbers

ACTIONS = ("replace", "insert_before", "delete")
MAX_EDITS = 12


class Recorder:
    """장치가 바뀐 순간을 적어 둔다(최근 것만). 스캔 스레드와 따로 돌며 짧은 주기로 읽는다 — 아주 짧은 펄스는 놓칠 수 있다."""

    def __init__(self, api, period: float = 0.05, keep: int = 1500):
        self.api, self.period = api, period
        self.events = collections.deque(maxlen=keep)       # (시각, 장치, 값)
        self.last: dict[str, object] = {}
        self._plc = None
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def stop(self):
        self._stop.set()

    def devices(self) -> list[str]:
        rt = self.api._rt
        m = rt.mapping
        devs = [d for t in ("inputs", "outputs", "input_registers", "holding_registers") for d in (m.get(t) or {})]
        for i in rt.plc.instrs if hasattr(rt.plc, "instrs") else self.api._loaded.instructions:
            for o in i.operands:
                t = o.text
                if tutor.re.fullmatch(r"[XYMLBSD][0-9A-F]+", t) and t not in devs:     # T·C 현재값은 계속 바뀌어 기록을 덮는다 → 뺀다
                    devs.append(t)
        return devs[:260]

    def sample(self, now: float | None = None):
        rt = self.api._rt
        if not rt or not self.api._loaded:
            return
        if rt.plc is not self._plc:                          # 프로그램이 바뀌었다 → 장치 목록을 다시
            self._plc, self._devs = rt.plc, self.devices()
            self.last = {d: self.last.get(d) for d in self._devs}
        now = time.time() if now is None else now
        for d in self._devs:
            try:
                v = rt.plc.read(d)
            except Exception:  # noqa: BLE001
                continue
            if self.last.get(d) is None:
                self.last[d] = v                             # 처음 본 값은 변화가 아니다
            elif v != self.last[d]:
                self.last[d] = v
                self.events.append((now, d, v))

    def _loop(self):
        while not self._stop.wait(self.period):
            try:
                self.sample()
            except Exception:  # noqa: BLE001 — 기록은 곁다리: 프로그램 바꾸는 중에 걸려도 넘어간다
                pass

    def text(self, seconds: float = 40, since: float | None = None, limit: int = 220) -> str:
        now = time.time()
        start = since if since is not None else now - seconds
        names = tutor._names(self.api)
        rows = [e for e in self.events if e[0] >= start][-limit:]
        if not rows:
            return "(이 동안 바뀐 장치 없음 — PLC가 STOP이거나 연결이 안 됐거나 공장이 멈춰 있다)"
        out = []
        for t, d, v in rows:
            v = ("ON" if v else "OFF") if isinstance(v, bool) else v
            out.append(f"{t - now:7.1f}s  {d} → {v}" + (f"   ({names[d]})" if d in names else ""))
        return "시각은 지금 기준(음수 = 몇 초 전). 바뀐 순간만 적혀 있다.\n" + "\n".join(out)

    def now_values(self) -> str:
        names = tutor._names(self.api)
        out = []
        for d, v in self.last.items():
            if v is None:
                continue
            v = ("ON" if v else "OFF") if isinstance(v, bool) else v
            if v in ("OFF", 0) and d not in names and d[0] not in "XY":
                continue                                     # 꺼져 있는 이름 없는 내부 장치는 줄인다
            out.append(f"{d} = {v}" + (f"   ({names[d]})" if d in names else ""))
        return "\n".join(out) or "(값 없음)"


def listing(api) -> str:
    """회로 사이를 빈 줄로 뗀 명령 목록 — AI는 회로 단위(그 회로의 첫 스텝 번호)로 고친다"""
    L = api._loaded
    ins = L.instructions
    steps = step_numbers(ins, L.cpu)
    return "\n\n".join(tutor._listing(ins, steps, a, b) for a, b in tutor._rung_spans(ins))


def context(api, rec: Recorder, since: float | None = None, since_label: str = "고친 뒤부터") -> str:
    L = api._loaded
    steps = step_numbers(L.instructions, L.cpu)
    parts = [("프로젝트", f"CPU {L.cpu or '모름'} · {steps[-1]}스텝 · {tutor._plc_state(api)}"),
             ("프로그램 (왼쪽 = 스텝 번호, 빈 줄 = 회로 경계)", listing(api)),
             ("장치 이름", tutor._name_table(api)),
             ("Factory IO", tutor._factoryio(api)),
             ("지금 값", rec.now_values()),
             ("최근 기록 — 장치가 바뀐 순간" + (f" ({since_label})" if since else ""), rec.text(since=since))]
    return "\n\n".join(f"[{k}]\n{v}" for k, v in parts)


def build(api, out: dict) -> dict:
    """AI의 JSON → 검사한 수정안. 회로 단위 고침을 지금 프로그램에 입혀 새 명령 목록과 전후 비교를 만든다."""
    get = out.get if isinstance(out, dict) else (lambda k, d=None: d)
    L = api._loaded
    ins = L.instructions
    steps = step_numbers(ins, L.cpu)
    spans = tutor._rung_spans(ins)
    plan = {"cause": str(get("cause") or "")[:3000], "summary": str(get("summary") or "")[:600],
            "scene_advice": str(get("scene_advice") or "")[:2000], "fixed": get("fixed") if isinstance(get("fixed"), bool) else None,
            "edits": [], "writes": {}, "problems": [], "diff": []}
    todo = []
    for e in (get("edits") or [])[:MAX_EDITS]:
        if not isinstance(e, dict) or e.get("action") not in ACTIONS:
            plan["problems"].append(f"알 수 없는 고침을 뺐습니다: {json.dumps(e, ensure_ascii=False)[:120]}")
            continue
        try:
            step = int(e.get("step"))
        except (TypeError, ValueError):
            plan["problems"].append("스텝 번호가 없는 고침을 뺐습니다")
            continue
        span = next(((a, b) for a, b in spans if steps[a] <= step < steps[b]), None)
        if span is None and e["action"] == "insert_before" and step >= steps[len(ins) - 1]:
            span = (len(ins) - 1, len(ins)) if ins and ins[-1].op == "END" else (len(ins), len(ins))
        if span is None:
            plan["problems"].append(f"스텝 {step}에 회로가 없어 그 고침을 뺐습니다")
            continue
        try:
            new = [] if e["action"] == "delete" else parse_il_text(str(e.get("il") or ""))
        except Exception as ex:  # noqa: BLE001
            plan["problems"].append(f"스텝 {step}: 명령을 읽지 못했습니다 ({ex})")
            continue
        new = [i for i in new if i.op != "END"]
        if e["action"] != "delete" and not new:
            plan["problems"].append(f"스텝 {step}: 넣을 명령이 비어 있습니다")
            continue
        if any(not (b <= span[0] or a >= span[1]) for a, b, *_ in todo if e["action"] != "insert_before"):
            plan["problems"].append(f"스텝 {step}: 같은 회로를 두 번 고치려 해 뒤의 것을 뺐습니다")
            continue
        a, b = (span[0], span[0]) if e["action"] == "insert_before" else span
        todo.append((a, b, new, e["action"], steps[span[0]], str(e.get("why") or "")[:300]))
    result = list(ins)
    for a, b, new, action, step, why in sorted(todo, key=lambda t: (t[0], t[1]), reverse=True):   # 뒤에서부터 입혀야 번호가 안 밀린다
        result[a:b] = new
    for a, b, new, action, step, why in sorted(todo, key=lambda t: t[0]):
        plan["edits"].append({"step": step, "action": action, "why": why})
        plan["diff"].append({"step": step, "action": action, "why": why,
                             "before": "\n".join(str(i) for i in ins[a:b]), "after": "\n".join(str(i) for i in new)})
    from gxw_ladder.plc import valid_operand
    for d, v in (get("writes") or {}).items() if isinstance(get("writes"), dict) else []:
        d = str(d).upper()
        if valid_operand(d) and isinstance(v, (bool, int)) and len(plan["writes"]) < 20:
            plan["writes"][d] = v
        else:
            plan["problems"].append(f"쓸 수 없는 값 {d} = {v}를 뺐습니다")
    plan["il"] = "\n".join(str(i) for i in result)
    if plan["edits"]:
        chk = api.check_il(plan["il"])
        base = set(api.check_il("\n".join(str(i) for i in ins))["errors"])
        plan["errors"] = [e for e in chk["errors"] if e not in base]          # 원래 있던 경고는 이 수정안 탓이 아니다
        plan["unsupported"] = chk["unsupported"]
    else:
        plan["errors"], plan["unsupported"] = [], []
    plan["can_apply"] = bool(plan["edits"] or plan["writes"]) and not plan["errors"]
    return plan


def propose(api, llm, rec: Recorder, problem: str, history=None, since: float | None = None, images=None, record_since: float | None = None) -> tuple[dict, list]:
    """수정안과, 다음에 이어 물을 history. since가 있으면 확인(verify): 고친 뒤의 기록으로 고쳐졌는지 묻는다.
    images = Factory IO 화면 캡처 [(바이트, MIME)] — 있으면 AI가 기록과 함께 화면도 본다(plan["vision"]에 봤는지·못 본 이유)."""
    lv = api._settings.get().get("level")
    # record_since = 기록을 이때부터만 준다(자동 시운전: 이번 시운전을 시작한 때) — since와 달리 '고친 뒤 확인'으로 묻지는 않는다
    ctx = context(api, rec, since) if since is not None else context(api, rec, record_since, "이번 시운전을 시작한 때부터")
    user = prompts.fix_user(problem, ctx, verify=since is not None)
    if images:
        out = llm.chat_json(prompts.fix_system(lv), user + prompts.SHOT_NOTE, max_tokens=3000, temperature=0.2, timeout=150, history=history, images=images)
    else:
        out = llm.chat_json(prompts.fix_system(lv), user, max_tokens=3000, temperature=0.2, timeout=150, history=history)
    plan = build(api, out)
    plan["vision"] = {"sent": bool(images), "error": getattr(llm, "vision_error", "") if images else ""}
    hist = list(history or []) + [{"role": "user", "content": user}, {"role": "assistant", "content": json.dumps(out, ensure_ascii=False)}]
    if plan["errors"]:                                       # 검사에 걸리면 한 번 더: 무엇이 걸렸는지 알려 준다
        again = ("Your edits do not pass the program check:\n" + "\n".join(plan["errors"][:10])
                 + "\nReturn the corrected JSON (same format). Keep MPS/MPP and LD/ANB/ORB balanced.")
        out2 = llm.chat_json(prompts.fix_system(lv), again, max_tokens=3000, temperature=0.1, timeout=150, history=hist)
        plan2 = build(api, out2)
        if not plan2["errors"]:
            plan2["vision"] = plan["vision"]
            plan = plan2
            hist += [{"role": "user", "content": again}, {"role": "assistant", "content": json.dumps(out2, ensure_ascii=False)}]
    return plan, hist[-8:]
