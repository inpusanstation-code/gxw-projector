"""AI 자율 QA — **API 키로 연결한 AI**(Claude API · OpenAI 호환 · Gemini · OpenRouter · Ollama)가 앱의 조작 도구를 직접 부르는 고리.

사용자: "지금 니가 여기서 하는 일들을 앱에 다른 AI 연결해도 그대로 할 수 있게 구현해". qaagent.py는 구독 Claude Code(CLI)가 MCP로 붙는 길이고,
이것은 CLI 없이 앱이 스스로 대화를 돌린다: 도구 목록(mcp_server.TOOLS)을 그 AI의 함수 호출 형식으로 주고 → AI가 부른 도구를 McpServer.call로 실행 →
결과(글 + **그림** — gxw_screenshot · gxw_burst · gxw_try의 사진)를 돌려준다 → AI가 끝 보고를 낼 때까지.
지침은 qaagent.PLAYBOOK 그대로(찍어 보기 → 손으로 켜 보기 → 설계에 옮기기 → 다시 돌려 사진으로 확인).

- 형식은 둘: Claude API(messages + tools, tool_result 안에 그림) · OpenAI 호환(chat/completions + tools — OpenAI·OpenRouter·Gemini 호환 주소·Ollama /v1).
  OpenAI 호환은 tool 메시지에 그림을 못 넣어 바로 뒤에 user 메시지로 그림을 붙인다.
- 그림은 토큰이 커서 **마지막 두 번의 그림만** 대화에 남기고 앞의 것은 "[앞 그림 생략]"으로 바꾼다.
- 화면에 보이는 모양(state·log·view·halt)은 qaagent.Agent와 같다(app.qa_agent_* 가 둘을 가려 쓴다).
- **실제 API로는 아직 돌려 보지 않았다**(이 PC에는 API 키가 없다). tests/test_apiagent.py가 가짜 AI 답으로 고리·형식만 본다.
"""
from __future__ import annotations

import base64
import json
import threading
import time

import requests

import llm
import qaagent

MAX_TURNS = 120
KEEP_IMAGES = 2
KEEP_RESULTS, OLD_RESULT_CAP = 6, 1500     # 마지막 6번의 도구 답만 전문, 그 앞은 앞부분 1500자만(대화가 길어질수록 매 차례 다시 들어가던 것)


def tool_specs(tools, lean: bool = False) -> list[dict]:
    """mcp_server.TOOLS → [{name, description, schema}] — lean이면 설명은 앞부분만(전문은 gxw_guide)"""
    import mcp_server
    out = []
    for name, lvl, desc, schema in tools:
        desc = mcp_server.short_desc(desc) if lean else desc
        sc = json.loads(json.dumps(schema or {"type": "object", "properties": {}}))
        sc.setdefault("type", "object")
        sc.setdefault("properties", {})
        out.append({"name": name, "description": f"[{lvl}] {desc}"[:1000], "schema": sc})
    return out


def split_result(res: dict) -> tuple[str, list[tuple[str, str]]]:
    """McpServer.call의 결과 → (글, [(mime, base64)])"""
    text, imgs = [], []
    for c in (res or {}).get("content") or []:
        if c.get("type") == "image":
            imgs.append((c.get("mimeType") or "image/jpeg", c.get("data") or ""))
        elif c.get("type") == "text":
            text.append(str(c.get("text") or ""))
    t = "\n".join(text)
    if res.get("isError"):
        t = "도구 오류: " + t
    return t[:12000], imgs


class Wire:
    """공급자별 요청 모양. send(system, msgs, tools) → (말, [ {id, name, args} ], 끝났나)"""

    def __init__(self, cfg: dict):
        self.cfg, self.p, self.usage = cfg, cfg.get("provider", "ollama"), None
        if self.p not in ("anthropic", "openai", "openrouter", "gemini", "ollama"):
            raise llm.LLMError("자율 QA를 API로 돌리려면 설정 → AI 연결에서 Claude API · OpenAI 호환 · Gemini · OpenRouter · Ollama 가운데 하나를 고르세요")

    # ---- 대화에 넣는 모양
    def user(self, text):
        return {"role": "user", "content": text}

    def assistant(self, raw):
        return raw

    def results(self, calls_results) -> list[dict]:
        """[(call, text, imgs)] → 대화에 붙일 메시지들"""
        if self.p == "anthropic":
            blocks = []
            for call, text, imgs in calls_results:
                content = [{"type": "text", "text": text or "(빈 결과)"}] + [
                    {"type": "image", "source": {"type": "base64", "media_type": m, "data": d}} for m, d in imgs]
                blocks.append({"type": "tool_result", "tool_use_id": call["id"], "content": content})
            return [{"role": "user", "content": blocks}]
        out, pics = [], []
        for call, text, imgs in calls_results:
            out.append({"role": "tool", "tool_call_id": call["id"], "content": (text or "(빈 결과)") + (f"\n[그림 {len(imgs)}장 — 바로 뒤에 붙임]" if imgs else "")})
            pics += imgs
        if pics:
            out.append({"role": "user", "content": [{"type": "text", "text": "위 도구가 돌려준 그림"}] +
                        [{"type": "image_url", "image_url": {"url": f"data:{m};base64,{d}"}} for m, d in pics]})
        return out

    @staticmethod
    def thin_images(msgs, keep=KEEP_IMAGES):
        """마지막 keep개 메시지의 그림만 남긴다(앞의 것은 글로 바꿈)"""
        seen = 0
        for m in reversed(msgs):
            c = m.get("content")
            if not isinstance(c, list):
                continue
            has = False
            for i, b in enumerate(c):
                if not isinstance(b, dict):
                    continue
                if b.get("type") in ("image", "image_url"):
                    has = True
                    if seen >= keep:
                        c[i] = {"type": "text", "text": "[앞 그림 생략]"}
                elif b.get("type") == "tool_result" and isinstance(b.get("content"), list):
                    inner = b["content"]
                    if any(x.get("type") == "image" for x in inner):
                        has = True
                        if seen >= keep:
                            b["content"] = [x if x.get("type") != "image" else {"type": "text", "text": "[앞 그림 생략]"} for x in inner]
            if has:
                seen += 1

    @staticmethod
    def thin_results(msgs, keep=KEEP_RESULTS, cap=OLD_RESULT_CAP):
        """오래된 도구 답의 글을 줄인다 — Claude 형식(tool_result 블록)과 OpenAI 형식(role tool) 둘 다"""
        seen = 0
        cut = lambda t: t if len(t) <= cap else t[:cap] + f"\n…[앞 차례의 답이라 {len(t) - cap}자를 줄였다 — 필요하면 그 도구를 다시 부를 것]"   # noqa: E731
        for m in reversed(msgs):
            if m.get("role") == "tool":
                seen += 1
                if seen > keep and isinstance(m.get("content"), str):
                    m["content"] = cut(m["content"])
                continue
            c = m.get("content")
            if m.get("role") != "user" or not isinstance(c, list):
                continue
            for b in c:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    seen += 1
                    if seen > keep and isinstance(b.get("content"), list):
                        for x in b["content"]:
                            if x.get("type") == "text":
                                x["text"] = cut(str(x.get("text") or ""))

    # ---- 보내기
    def send(self, system, msgs, tools, timeout=300):
        return self._anthropic(system, msgs, tools, timeout) if self.p == "anthropic" else self._openai(system, msgs, tools, timeout)

    def _anthropic(self, system, msgs, tools, timeout):
        key = self.cfg.get("anthropic_key")
        if not key:
            raise llm.LLMError("설정에서 Anthropic API 키를 입력하세요.")
        # 프롬프트 캐시: 지침·도구 목록(수만 토큰)은 차례마다 같다 → 캐시해 두면 다시 읽을 때 값의 10분의 1.
        # 대화의 마지막 블록에도 표시해 앞 차례까지를 이어서 캐시한다(표시는 많아야 4곳).
        tl = [{"name": t["name"], "description": t["description"], "input_schema": t["schema"]} for t in tools]
        if tl:
            tl[-1] = {**tl[-1], "cache_control": {"type": "ephemeral"}}
        body = {"model": self.cfg.get("anthropic_model"), "max_tokens": 16000,
                "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                "messages": self._cache_tail(msgs), "tools": tl}
        r = requests.post(llm.ANTHROPIC_URL + "/messages", json=body, timeout=timeout,
                          headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        llm._busy(r, "Claude API")
        if r.status_code >= 400:
            raise llm.LLMError(f"Claude API 오류 {r.status_code}: {r.text[:300]}")
        d = r.json()
        u = d.get("usage") or {}
        self.usage = {"in": int(u.get("input_tokens") or 0), "cache_read": int(u.get("cache_read_input_tokens") or 0),
                      "cache_write": int(u.get("cache_creation_input_tokens") or 0), "out": int(u.get("output_tokens") or 0)}
        text = "".join(b.get("text", "") for b in d.get("content") or [] if b.get("type") == "text")
        calls = [{"id": b["id"], "name": b["name"], "args": b.get("input") or {}} for b in d.get("content") or [] if b.get("type") == "tool_use"]
        return text, calls, {"role": "assistant", "content": d.get("content") or []}, not calls

    @staticmethod
    def _cache_tail(msgs):
        """보낼 사본 — 마지막 메시지의 마지막 블록에 cache_control(원래 대화는 건드리지 않음)"""
        if not msgs:
            return msgs
        out = list(msgs)
        last = dict(out[-1])
        c = last.get("content")
        if isinstance(c, str):
            c = [{"type": "text", "text": c}]
        if isinstance(c, list) and c and isinstance(c[-1], dict):
            c = list(c)
            c[-1] = {**c[-1], "cache_control": {"type": "ephemeral"}}
            last["content"] = c
            out[-1] = last
        return out

    def _endpoint(self):
        p, c = self.p, self.cfg
        if p == "openai":
            return c["openai_url"].rstrip("/") + "/chat/completions", c.get("openai_key"), c.get("openai_model")
        if p == "openrouter":
            return llm.OPENROUTER_URL + "/chat/completions", c.get("openrouter_key"), c.get("openrouter_model")
        if p == "gemini":
            return llm.GEMINI_URL + "/chat/completions", c.get("gemini_key"), (c.get("gemini_model") or "").removeprefix("models/")
        base = llm._ollama_base(c.get("ollama_url") or "http://127.0.0.1:11434")
        return base.rstrip("/") + "/v1/chat/completions", None, c.get("ollama_model")

    def _openai(self, system, msgs, tools, timeout):
        url, key, model = self._endpoint()
        if not model:
            raise llm.LLMError("설정에서 모델을 고르세요.")
        body = {"model": model, "messages": [{"role": "system", "content": system}] + msgs,
                "tools": [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["schema"]}} for t in tools],
                "max_tokens": 6000}
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        if self.p == "openrouter":
            headers.update({"X-Title": llm.APP_TITLE, "HTTP-Referer": llm.APP_URL})
        sess = llm._OLLAMA if self.p == "ollama" else requests
        r = sess.post(url, json=body, headers=headers, timeout=timeout)
        llm._busy(r, self.p)
        if r.status_code >= 400:
            raise llm.LLMError(f"{self.p} 오류 {r.status_code}: {r.text[:300]}")
        d = r.json()
        if d.get("error"):
            raise llm.LLMError(f"{self.p}: {str(d['error'])[:300]}")
        u = d.get("usage") or {}
        self.usage = {"in": int(u.get("prompt_tokens") or 0), "cache_read": int((u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0),
                      "cache_write": 0, "out": int(u.get("completion_tokens") or 0)}
        m = ((d.get("choices") or [{}])[0].get("message")) or {}
        calls = []
        for tc in m.get("tool_calls") or []:
            fn = tc.get("function") or {}
            try:
                args = json.loads(fn.get("arguments") or "{}") if isinstance(fn.get("arguments"), str) else (fn.get("arguments") or {})
            except ValueError:
                args = {}
            calls.append({"id": tc.get("id") or f"call_{len(calls)}", "name": fn.get("name"), "args": args})
        raw = {"role": "assistant", "content": m.get("content") or ""}
        if m.get("tool_calls"):
            raw["tool_calls"] = m["tool_calls"]
        return (m.get("content") or ""), calls, raw, not calls


class Agent(threading.Thread):
    """qaagent.Agent와 같은 모양(state·log·view·halt·summary·error·calls)"""

    def __init__(self, api, goal: str = "", minutes: float = 40, wire: Wire | None = None, mode: str = "full", history: str = "",
                 member: str = "", role: str = ""):
        super().__init__(daemon=True)
        self.member, self.role = member, role             # AI 팀 모드: 팀원 이름(McpServer.call에 넘김) · 역할 지침
        self.api, self.goal, self.minutes = api, (goal or "").strip(), float(minutes)
        self.mode, self.history = mode, history
        self.state, self.log, self.summary, self.error = "starting", [], "", ""
        self.t0, self.calls, self.usage = time.time(), 0, None
        self._stop_ev = threading.Event()
        self.wire = wire
        try:                                                  # 이번에 답하는 모델(설정에서 고른 이름 그대로 — API는 그 이름으로 부른다)
            cfg = api._settings.get()
            self.model = str(cfg.get(f"{cfg.get('provider')}_model") or "")
        except Exception:  # noqa: BLE001
            self.model = ""

    view = qaagent.Agent.view
    _add = qaagent.Agent._add
    _task = qaagent.Agent._task

    def halt(self):
        """[멈추기] — 곧바로 '멈춤'(화면·위치 보정이 바로 풀리게), 도구 사이에서 고리를 끝낸다. 부르던 도구 하나는 끝까지 간다."""
        self._stop_ev.set()
        if self.state in ("starting", "running"):
            self.state = "stopped"

    def run(self):
        import mcp_server
        api, mcp = self.api, self.api._mcp
        try:
            self.wire = self.wire or Wire(api._llm().cfg)
            ov_on(mcp)
            tools = tool_specs(mcp_server.TOOLS, lean=mcp.lean() if hasattr(mcp, "lean") else True)
            msgs = [self.wire.user(self._task())]
            self.state = "running"
            self._add("info", f"AI({self.wire.p})가 공장을 붙잡았습니다 — 도구를 부르는 대로 여기에 적힙니다")
            end = self.t0 + self.minutes * 60
            for _turn in range(MAX_TURNS):
                if self._stop_ev.is_set():
                    self.state = "stopped"
                    self._add("info", "멈췄습니다")
                    return
                if time.time() > end:
                    self._add("error", "시간이 다 됐습니다 — 여기서 멈춥니다")
                    self.state = "stopped"
                    return
                Wire.thin_images(msgs)
                Wire.thin_results(msgs)
                text, calls, raw, done = self.wire.send(qaagent.playbook(api) + (self.role or ""), msgs, tools)
                qaagent.add_usage(self, getattr(self.wire, "usage", None))
                msgs.append(self.wire.assistant(raw))
                if text.strip() and not done:                # 끝 말은 아래 'result'로 한 번만(같은 글이 AI·보고로 두 번 보이던 것)
                    self._add("say", text.strip())
                if done:
                    self.summary = text.strip()
                    self._add("result", self.summary or "(끝 — 보고 글 없음)")
                    self._add("info", qaagent.usage_text(self.usage))
                    if not self._stop_ev.is_set():
                        self.state = "done"
                    return
                res = []
                for c in calls:
                    if self._stop_ev.is_set():                   # 멈춘 뒤에는 남은 도구를 부르지 않는다
                        break
                    self.calls += 1
                    self._add("tool", f"{c['name']} {json.dumps(c['args'], ensure_ascii=False)[:300]}")
                    args = c["args"] if isinstance(c["args"], dict) else {}
                    out = mcp.call(c["name"], args, self.member) if self.member else mcp.call(c["name"], args)
                    t, imgs = split_result(out)
                    if out.get("isError"):
                        self._add("error", "도구가 거절·실패: " + t[:300])
                    res.append((c, t, imgs))
                msgs += self.wire.results(res)
            self._add("error", f"도구를 {MAX_TURNS}번 넘게 불러 멈춥니다")
            self.state = "stopped"
        except (llm.LLMError, requests.RequestException, OSError) as e:
            self.state, self.error = "failed", str(e)
            self._add("error", self.error)
        finally:
            ov_off(mcp)


def ov_on(mcp):
    """창구 수준을 잠깐 '조작'으로 — 여럿이 같이 돌아도(AI 팀) 마지막이 끝날 때 치운다(McpServer.override_on)"""
    if hasattr(mcp, "override_on"):
        mcp.override_on("control")
    else:
        mcp.override = "control"


def ov_off(mcp):
    if hasattr(mcp, "override_off"):
        mcp.override_off()
    else:
        mcp.override = None


def image_b64(data: bytes) -> str:
    return base64.b64encode(data).decode()
