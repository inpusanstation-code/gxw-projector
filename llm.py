"""LLM 연결: Ollama(로컬) / Gemini / Anthropic Claude / OpenAI 호환 API / 구독 플랜(CLI — aicli.py).

Five Ways·Code Tutor·Story Writer에서 고쳐 온 것을 처음부터 넣은 판:
- 서버 붐빔(502·503·504·529)이면 취소할 때까지 기다렸다가 다시 보낸다. 화면은 wait_state()로 안내 + [취소]
- 가벼운 모델이 깨뜨린 JSON은 고쳐 읽고, 그래도 안 되면 한 번 더 묻는다. 결과는 늘 dict
- Ollama: 생각 단계 끄기, 길이 제한, 시스템 프록시 우회, 저장한 다른 주소로 자동 전환(집 Wi-Fi ↔ Tailscale)
- Gemini: OpenAI 호환 주소, 생각 토큰만큼 출력 한도에 여유, 무료 등급 한도(429) 안내
- history: 이전 질문·답변을 함께 보내 이어 묻기 맥락을 유지한다
- stream(): 조각을 받는 대로 돌려준다(첫 조각 전 붐빔은 재시도, stop 이벤트로 멈춤)
"""
import base64
import json
import re
import threading
import time
import uuid

import requests

import aicli


class LLMError(Exception):
    pass


# ---------- 서버 붐빔(503 등) → 기다렸다가 다시 연결 ----------
# 토큰·요금 한도(429 등)가 아니라 서버가 잠깐 몰려 받지 못하는 경우만. 화면은 wait_state()를 보고 안내 + [취소]
BUSY_CODES = (502, 503, 504, 529)
BUSY_DELAYS = (3, 5, 8, 12, 20, 30)      # 재시도 간격(초) — 이후로는 30초마다
_WAITS = {}                              # key → {label, code, attempt, until, cancel}
_WAIT_LOCK = threading.Lock()


class Busy(LLMError):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


def _busy(r, label):
    if r.status_code in BUSY_CODES:
        raise Busy(r.status_code, f"{label} 서버가 붐빕니다 (HTTP {r.status_code}): {r.text[:200]}")


def wait_state():
    """지금 다시 연결을 기다리는 요청들 (화면 안내용)"""
    now = time.time()
    with _WAIT_LOCK:
        return [{"key": k, "label": w["label"], "code": w["code"], "attempt": w["attempt"],
                 "left": max(0, round(w["until"] - now)), "cancel": w["cancel"]} for k, w in _WAITS.items()]


def wait_cancel(key=None):
    """재시도 그만두기 (key 없으면 모두) — 그 요청은 오류로 끝난다"""
    with _WAIT_LOCK:
        for k, w in _WAITS.items():
            if key in (None, k):
                w["cancel"] = True


def _wait_busy(key, label, e, attempt):
    """붐빔 한 번: 정해진 시간만큼 기다린다. 그사이 취소되면 LLMError"""
    delay = BUSY_DELAYS[min(attempt, len(BUSY_DELAYS)) - 1]
    with _WAIT_LOCK:
        w = _WAITS.setdefault(key, {"label": label, "cancel": False})
        w.update(code=e.code, attempt=attempt, until=time.time() + delay)
    end = time.time() + delay
    while time.time() < end:
        if w["cancel"]:
            raise LLMError(f"AI 서버 연결이 불안정해(HTTP {e.code}) 다시 연결을 기다리다가 취소했습니다.") from None
        time.sleep(0.25)


def _wait_done(key):
    with _WAIT_LOCK:
        _WAITS.pop(key, None)


# ---------- JSON 응답 ----------
def extract_json(text: str):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        body = text[start:end + 1]
        for fix in (lambda t: t, _repair_json):
            try:
                return json.loads(fix(body))
            except json.JSONDecodeError:
                pass
    raise LLMError("AI 응답을 해석하지 못했습니다. 다른 모델을 써 보세요.")


def _repair_json(t):
    """가벼운 모델이 가끔 내는 깨진 JSON을 고친다:
    - 여는 따옴표 빠진 글 값: "note": (계획을) 세우다"  →  "note": "(계획을) 세우다"
    - 끝에 남은 쉼표: [1, 2,]  →  [1, 2]"""
    t = re.sub(r'(":\s*)(?![\s"\[{\-\d]|true\b|false\b|null\b)([^"\n]+)"(\s*[,}\]\n])', r'\1"\2"\3', t)
    return re.sub(r",(\s*[}\]])", r"\1", t)


class ListReply(dict):
    """{"items": [...]} 대신 [...]만 돌려준 응답(가벼운 모델이 가끔 그런다).
    목록을 기대하는 data.get("키", []) 에는 그 목록을, 나머지 키는 없는 것으로 답한다."""
    def __init__(self, items):
        super().__init__()
        self.items_list = items

    def get(self, key, default=None):
        return self.items_list if isinstance(default, list) else default


def as_object(data):
    """chat_json 결과를 늘 dict로: 객체 하나만 든 목록은 그 객체, 그 밖의 목록은 ListReply, 나머지는 빈 dict."""
    if isinstance(data, dict):
        return data
    if isinstance(data, list):
        if len(data) == 1 and isinstance(data[0], dict):
            return data[0]
        return ListReply(data)
    return {}


def clean_text(text):
    """화면에 보여 주기 전 정리: 모델이 섞어 보내는 <br> 같은 HTML 줄바꿈 태그를 줄바꿈으로"""
    return re.sub(r"<br\s*/?>", "\n", text or "", flags=re.I)


def _messages(system, user, history, images=None):
    """system + 이전 대화(history: [{"role": "user"|"assistant", "content"}]) + 이번 질문.
    images: JPEG 바이트 목록 — 이번 질문에 붙는 그림(Factory IO 화면 캡처). 공급자별 모양은 `wire_images`가 만든다."""
    msgs = [{"role": "system", "content": system}] if system else []
    msgs += [{"role": m["role"], "content": m["content"]} for m in history or [] if m.get("content")]
    last = {"role": "user", "content": user}
    if images:
        last["images"] = [{"mime": b[1] if isinstance(b, tuple) else "image/jpeg",          # (바이트, MIME) 또는 JPEG 바이트
                           "data": base64.b64encode(b[0] if isinstance(b, tuple) else b).decode("ascii")} for b in images]
    return msgs + [last]


def wire_images(msgs, provider):
    """그림이 붙은 메시지를 공급자의 모양으로. 그림이 없으면 그대로.
    - Claude API: content = [{type: image, source: {type: base64, media_type, data}}, {type: text}] (그림이 글 앞)
    - Ollama: 메시지의 images = [base64] (그대로)
    - OpenAI 호환(OpenAI·OpenRouter·Gemini의 OpenAI 호환 주소): content = [{type: text}, {type: image_url, image_url: {url: data:…}}]
    - 구독 CLI: Claude Code면 그림 파일로(Read 도구로 보게), Codex·Gemini CLI는 뗀다"""
    if not any(m.get("images") for m in msgs):
        return msgs
    out = []
    for m in msgs:
        imgs = m.get("images")
        if not imgs:
            out.append(m)
        elif provider == "ollama":
            out.append({**m, "images": [b["data"] for b in imgs]})
        elif provider == "cli":
            out.append(m)                                # 그대로 — aicli가 Claude Code면 그림 파일로 넘기고(Read 도구), 다른 CLI면 뗀다
        elif provider == "anthropic":
            out.append({"role": m["role"], "content": [
                *({"type": "image", "source": {"type": "base64", "media_type": b["mime"], "data": b["data"]}} for b in imgs),
                {"type": "text", "text": m["content"]}]})
        else:
            out.append({"role": m["role"], "content": [
                {"type": "text", "text": m["content"]},
                *({"type": "image_url", "image_url": {"url": f"data:{b['mime']};base64,{b['data']}"}} for b in imgs)]})
    return out


def _no_images(msgs):
    return [{k: v for k, v in m.items() if k != "images"} for m in msgs]


def is_local(cfg):
    """Ollama·내부망 서버면 로컬로 본다 — 문맥이 작으니 보낼 글을 줄여야 한다"""
    if cfg.get("provider") == "ollama":
        return True
    if cfg.get("provider") == "openai":
        host = re.sub(r"^https?://", "", cfg.get("openai_url") or "").split("/")[0].split(":")[0]
        return host in ("localhost", "127.0.0.1") or host.startswith(("192.168.", "10.", "100.")) or host.endswith(".ts.net")
    return False


class LLM:
    def __init__(self, settings: dict):
        self.cfg = settings
        self.provider = settings.get("provider", "ollama")

    @property
    def label(self):
        p = self.provider
        if p == "ollama":
            return f"Ollama · {self.cfg.get('ollama_model') or '모델 미선택'}"
        if p == "anthropic":
            return f"Claude · {self.cfg.get('anthropic_model')}"
        if p == "gemini":
            return f"Gemini · {self.cfg.get('gemini_model')}"
        if p == "openrouter":
            return f"OpenRouter · {self.cfg.get('openrouter_model') or '모델 미선택'}"
        if p == "cli":
            t = aicli.TOOLS.get(self.cfg.get("cli_tool") or "claude", aicli.TOOLS["claude"])
            m = (self.cfg.get("cli_model") or "").strip()
            used = aicli.LAST_MODEL.get(self.cfg.get("cli_tool") or "claude", "")      # 실제로 답한 모델(써 본 뒤에만 안다)
            return f"구독 · {t['name']}{' · ' + (used or m) if (used or m) else ''}"
        return f"OpenAI 호환 · {self.cfg.get('openai_model')}"

    def chat_json(self, system, user, max_tokens=900, temperature=0.4, timeout=90, history=None, images=None):
        text = self.chat(system, user, max_tokens, temperature, timeout, want_json=True, history=history, images=images)
        try:
            return as_object(extract_json(text))
        except LLMError:  # 깨진 JSON(가벼운 모델이 가끔): 한 번 더 묻는다
            text = self.chat(system, user + "\n\n(Your previous reply was not valid JSON. Reply with valid JSON only.)",
                             max_tokens, min(temperature, 0.2), timeout, want_json=True, history=history)
            return as_object(extract_json(text))

    def chat(self, system, user, max_tokens=900, temperature=0.4, timeout=90, want_json=False, history=None, images=None):
        """서버가 붐비면(503 등) 취소할 때까지 기다렸다가 다시 보낸다.
        images(JPEG 바이트들)를 주면 이번 질문에 그림을 붙인다 — 그 모델이 그림을 못 받아 오류가 나면 그림 없이 한 번 더 보내고
        `vision_error`에 이유를 적는다(부른 쪽이 '그림은 못 봤다'고 알릴 수 있게)."""
        key, attempt = uuid.uuid4().hex[:10], 0
        msgs = _messages(system, user, history, images)
        self.vision_error = "구독 CLI로는 그림을 보낼 수 없습니다" if images and self.provider == "cli" else ""
        try:
            while True:
                try:
                    return clean_text(self._chat_once(msgs, max_tokens, temperature, timeout, want_json))
                except Busy as e:
                    attempt += 1
                    _wait_busy(key, self.label, e, attempt)
                except LLMError as e:
                    if not any(m.get("images") for m in msgs):
                        raise
                    self.vision_error, msgs = str(e), _no_images(msgs)      # 그림 없이 다시
        finally:
            _wait_done(key)

    def stream(self, system, user, max_tokens=1500, temperature=0.5, timeout=120, history=None, stop=None, images=None):
        """답변 조각을 받는 대로 돌려준다. 첫 조각 전에 서버가 붐비면 기다렸다가 다시 연결한다.
        stop: threading.Event — 켜지면 그 자리에서 멈춘다(받은 데까지는 이미 돌려준 상태)"""
        key, attempt = uuid.uuid4().hex[:10], 0
        msgs = _messages(system, user, history, images)
        self.vision_error = "구독 CLI로는 그림을 보낼 수 없습니다" if images and self.provider == "cli" else ""
        try:
            while True:
                gen = self._stream_once(msgs, max_tokens, temperature, timeout)
                try:
                    first = next(gen, None)
                    break
                except Busy as e:
                    attempt += 1
                    _wait_busy(key, self.label, e, attempt)
                except LLMError as e:
                    if not any(m.get("images") for m in msgs):
                        raise
                    self.vision_error, msgs = str(e), _no_images(msgs)      # 그 모델이 그림을 못 받는다 → 그림 없이 다시
                except requests.exceptions.ConnectionError:
                    raise LLMError(f"{self.label}에 연결할 수 없습니다. 주소와 실행 상태를 확인하세요.") from None
                except requests.exceptions.Timeout:
                    raise LLMError(f"{self.label} 응답 시간이 초과됐습니다.") from None
        finally:
            _wait_done(key)
        if first is None:
            return
        yield clean_text(first)
        for piece in gen:
            if stop is not None and stop.is_set():
                gen.close()
                return
            yield clean_text(piece)

    def _cli(self, msgs, timeout):
        try:
            return aicli.run(self.cfg.get("cli_tool") or "claude", msgs, self.cfg.get("cli_model") or "", timeout)
        except aicli.CliError as e:
            raise LLMError(str(e)) from None

    def _chat_once(self, msgs, max_tokens, temperature, timeout, want_json):
        msgs = wire_images(msgs, self.provider)
        if self.provider == "cli":                  # 구독 플랜: CLI가 답을 통째로 준다
            return self._cli(msgs, timeout)
        try:
            if self.provider == "ollama":
                return self._ollama(msgs, temperature, timeout, want_json, max_tokens)
            if self.provider == "anthropic":
                return self._anthropic(msgs, max_tokens, temperature, timeout)
            if self.provider == "gemini":
                return self._gemini(msgs, max_tokens, temperature, timeout, want_json)
            if self.provider == "openrouter":
                return self._openrouter(msgs, max_tokens, temperature, timeout, want_json)
            return self._openai(msgs, max_tokens, temperature, timeout, want_json)
        except requests.exceptions.ConnectionError:
            raise LLMError(f"{self.label}에 연결할 수 없습니다. 주소와 실행 상태를 확인하세요.")
        except requests.exceptions.Timeout:
            raise LLMError(f"{self.label} 응답 시간이 초과됐습니다.")

    # ---------- Ollama ----------
    _NO_THINK = {}  # 모델별로 think 옵션을 받는지 기억

    def _ollama_post(self, body, timeout, **kw):
        """지금 주소로 보내고, 닿지 않으면 저장해 둔 다른 주소로(집 Wi-Fi ↔ Tailscale처럼 자리에 따라 주소가 다를 때).
        닿은 주소는 OLLAMA_SWITCHED로 알려 설정에 남긴다. 닿지 않는 주소에 오래 매달리지 않게 연결은 4초만 기다린다"""
        cur = self.cfg.get("ollama_url") or ""
        alts = [x["url"] for x in self.cfg.get("ollama_urls") or [] if x.get("url") and _ollama_base(x["url"]) != _ollama_base(cur)]
        if not alts:
            return ollama_request("POST", cur, "/api/chat", json=body, timeout=timeout, **kw)
        err = None
        for url in [cur] + alts:
            try:
                r = ollama_request("POST", url, "/api/chat", json=body, timeout=(4, timeout), **kw)
            except requests.exceptions.ConnectionError as e:  # 연결 시간 초과(ConnectTimeout)도 여기
                err = e
                continue
            if url != cur:
                self.cfg["ollama_url"] = url
                if OLLAMA_SWITCHED:
                    OLLAMA_SWITCHED(url)
            return r
        raise err

    def _ollama_body(self, msgs, temperature, max_tokens, stream):
        model = self.cfg.get("ollama_model")
        if not model:
            raise LLMError("설정에서 Ollama 모델을 고르세요.")
        body = {
            "model": model,
            "messages": msgs,
            "stream": stream,
            # 출력 길이를 묶어 두면 짧은 요청이 빨리 끝난다
            "options": {"temperature": temperature, "num_predict": max_tokens + 200},
            "keep_alive": "30m",
        }
        if self.cfg.get("ollama_ctx"):
            body["options"]["num_ctx"] = int(self.cfg["ollama_ctx"])
        # 생각(thinking) 단계를 끈다. 이 옵션을 모르는 모델이면 한 번 실패한 뒤 다시는 보내지 않는다.
        if LLM._NO_THINK.get(model, True):
            body["think"] = False
        return body

    def _ollama_send(self, body, timeout, **kw):
        model = body["model"]
        r = self._ollama_post(body, timeout, **kw)
        if r.status_code == 400 and "think" in r.text.lower() and "think" in body:
            LLM._NO_THINK[model] = False
            body.pop("think")
            r = self._ollama_post(body, timeout, **kw)
        _busy(r, "Ollama")
        if r.status_code == 404:
            raise LLMError(f"이 Ollama에 '{model}' 모델이 없습니다. 목록 새로고침 후 설치된 모델을 고르거나 'ollama pull {model}'을 실행하세요.")
        if r.status_code >= 400:
            raise LLMError(f"Ollama 오류 {r.status_code}: {r.text[:300]}")
        return r

    def _ollama(self, msgs, temperature, timeout, want_json, max_tokens=900):
        body = self._ollama_body(msgs, temperature, max_tokens, False)
        if want_json:
            body["format"] = "json"
        r = self._ollama_send(body, timeout)
        content = r.json().get("message", {}).get("content") or ""
        if not content.strip():
            raise LLMError(f"'{body['model']}'이 빈 응답을 보냈습니다. 다른 모델로 바꿔 보세요.")
        return content

    # ---------- Claude ----------
    def _anthropic_req(self, msgs, max_tokens, temperature, timeout, stream=False):
        key = self.cfg.get("anthropic_key")
        if not key:
            raise LLMError("설정에서 Anthropic API 키를 입력하세요.")
        system = "\n\n".join(m["content"] for m in msgs if m["role"] == "system")
        # temperature는 보내지 않는다 — 새 모델(Sonnet 5.5·Opus 5.5 …)은 기본값이 아닌 temperature를 400으로 거절한다.
        # 새 모델은 생각(thinking)이 늘 켜져 있고 그것도 max_tokens에 들어가므로, 짧은 요청도 한도를 넉넉히(쓴 만큼만 낸다)
        body = {
            "model": self.cfg["anthropic_model"],
            "max_tokens": max(max_tokens, 8000),
            "messages": [m for m in msgs if m["role"] != "system"],
        }
        if system:
            body["system"] = system
        if stream:
            body["stream"] = True
        r = requests.post(
            ANTHROPIC_URL + "/messages",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json=body, timeout=timeout, stream=stream,
        )
        _busy(r, "Claude API")
        if r.status_code in (401, 403):
            raise LLMError("Claude API 키가 올바르지 않습니다. 설정 → AI 연결에서 키를 다시 넣으세요.")
        if r.status_code == 404:
            raise LLMError(f"Claude API에 '{body['model']}' 모델이 없습니다. 설정에서 [목록]을 눌러 고르세요.")
        if r.status_code >= 400:
            raise LLMError(f"Claude API 오류 {r.status_code}: {r.text[:200]}")
        return r

    def _anthropic(self, msgs, max_tokens, temperature, timeout):
        r = self._anthropic_req(msgs, max_tokens, temperature, timeout)
        d = r.json()
        text = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
        if d.get("stop_reason") == "refusal" and not text:
            raise LLMError("Claude가 이 요청에 답하지 않았습니다(안전 거절). 질문을 바꾸거나 다른 모델을 고르세요.")
        return text

    # ---------- OpenAI 호환 ----------
    def _openai_req(self, msgs, max_tokens, temperature, timeout, want_json, stream=False):
        key = self.cfg.get("openai_key")
        body = {
            "model": self.cfg["openai_model"],
            "messages": msgs,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if want_json:
            body["response_format"] = {"type": "json_object"}
        if stream:
            body["stream"] = True
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        r = requests.post(self.cfg["openai_url"].rstrip("/") + "/chat/completions",
                          headers=headers, json=body, timeout=timeout, stream=stream)
        _busy(r, "API")
        if r.status_code >= 400:
            raise LLMError(f"API 오류 {r.status_code}: {r.text[:200]}")
        return r

    def _openai(self, msgs, max_tokens, temperature, timeout, want_json):
        r = self._openai_req(msgs, max_tokens, temperature, timeout, want_json)
        return r.json()["choices"][0]["message"]["content"]

    # ---------- OpenRouter (키 하나로 여러 회사 모델, OpenAI 호환) ----------
    def _openrouter_req(self, msgs, max_tokens, temperature, timeout, want_json, stream=False):
        key = self.cfg.get("openrouter_key")
        if not key:
            raise LLMError("설정에서 OpenRouter API 키를 넣으세요. openrouter.ai/keys에서 발급됩니다.")
        model = (self.cfg.get("openrouter_model") or "").strip()
        if not model:
            raise LLMError("설정에서 OpenRouter 모델을 고르세요.")
        body = {
            "model": model,
            "messages": msgs,
            "max_tokens": max_tokens + 1500,  # 생각(reasoning)하는 모델은 그 토큰도 한도에 들어간다
            "temperature": temperature,
            "reasoning": {"effort": "low", "exclude": True},  # 생각은 짧게, 답에는 안 섞이게(모르는 모델은 무시됨)
        }
        if want_json:
            body["response_format"] = {"type": "json_object"}
        if stream:
            body["stream"] = True
        headers = {"Authorization": f"Bearer {key}", "X-Title": APP_TITLE, "HTTP-Referer": APP_URL}
        for _ in range(2):
            r = requests.post(OPENROUTER_URL + "/chat/completions", headers=headers, json=body, timeout=timeout, stream=stream)
            if r.status_code == 400 and "response_format" in body and ("response_format" in r.text or "json" in r.text.lower()):
                body.pop("response_format")  # JSON 모드를 모르는 모델: 빼고 다시(지시문이 JSON만 달라고 한다)
                continue
            break
        msg = {401: "OpenRouter API 키가 올바르지 않습니다.",
               402: "OpenRouter 크레딧이 모자랍니다. 충전하거나 무료 모델(:free)을 고르세요.",
               404: f"OpenRouter에 '{model}' 모델이 없거나 지금 쓸 수 없습니다. 설정에서 다시 고르세요.",
               429: "OpenRouter 요청 한도를 넘었습니다(무료 모델은 분당·하루 한도). 잠시 뒤 다시 하거나 다른 모델을 고르세요."}
        if r.status_code in msg:
            raise LLMError(msg[r.status_code])
        _busy(r, "OpenRouter")
        if r.status_code >= 400:
            raise LLMError(f"OpenRouter 오류 {r.status_code}: {r.text[:200]}")
        return r

    def _openrouter(self, msgs, max_tokens, temperature, timeout, want_json):
        d = self._openrouter_req(msgs, max_tokens, temperature, timeout, want_json).json()
        if d.get("error"):  # 200인데 모델 쪽 오류를 담아 보내는 경우
            raise LLMError(f"OpenRouter: {str(d['error'].get('message') if isinstance(d['error'], dict) else d['error'])[:200]}")
        return ((d.get("choices") or [{}])[0].get("message") or {}).get("content") or ""

    # ---------- Gemini (OpenAI 호환 주소) ----------
    def _gemini_req(self, msgs, max_tokens, temperature, timeout, want_json, stream=False):
        key = self.cfg.get("gemini_key")
        if not key:
            raise LLMError("설정에서 Gemini API 키를 입력하세요. aistudio.google.com에서 무료로 발급됩니다.")
        model = (self.cfg.get("gemini_model") or "").strip().removeprefix("models/")
        if not model:
            raise LLMError("설정에서 Gemini 모델을 고르세요.")
        body = {
            "model": model,
            "messages": msgs,
            # 생각(thinking) 토큰도 출력 한도에 포함되므로 여유를 둔다
            "max_tokens": max_tokens + 1500,
            "temperature": temperature,
            "reasoning_effort": "low",
        }
        if want_json:
            body["response_format"] = {"type": "json_object"}
        if stream:
            body["stream"] = True
        headers = {"Authorization": f"Bearer {key}"}
        for attempt in range(3):
            r = requests.post(GEMINI_URL + "/chat/completions", headers=headers, json=body, timeout=timeout, stream=stream)
            if r.status_code == 400 and ("reasoning" in r.text or "response_format" in r.text):
                # 이 모델이 지원하지 않는 옵션이면 빼고 다시
                body.pop("reasoning_effort", None) if "reasoning" in r.text else body.pop("response_format", None)
                continue
            if r.status_code == 429:
                text = r.text
                if "limit: 0" in text:
                    m = re.search(r"model: ([\w.\-]+)", text)
                    bad = m.group(1) if m else model
                    raise LLMError(f"'{bad}' 모델은 무료 등급 할당량이 0입니다. 설정에서 flash 계열 모델로 바꾸세요.")
                m = re.search(r"retry in ([\d.]+)s", text)
                wait = float(m.group(1)) if m else 0
                if attempt < 2 and wait <= 8:
                    time.sleep(wait + 0.5)
                    continue
                raise LLMError("Gemini 무료 등급 요청 한도를 넘었습니다. 1분쯤 뒤 다시 하세요.")
            _busy(r, "Gemini")
            if r.status_code in (401, 403):
                raise LLMError("Gemini API 키가 올바르지 않습니다.")
            if r.status_code == 404:
                raise LLMError(f"Gemini에 '{model}' 모델이 없습니다. 설정에서 목록을 새로고침해 고르세요.")
            if r.status_code >= 400:
                raise LLMError(f"Gemini 오류 {r.status_code}: {r.text[:200]}")
            return r
        raise LLMError("Gemini 요청이 계속 실패했습니다. 잠시 후 다시 시도하세요.")

    def _gemini(self, msgs, max_tokens, temperature, timeout, want_json):
        r = self._gemini_req(msgs, max_tokens, temperature, timeout, want_json)
        return r.json()["choices"][0]["message"].get("content") or ""

    # ---------- 스트리밍 ----------
    def _stream_once(self, msgs, max_tokens, temperature, timeout):
        p = self.provider
        msgs = wire_images(msgs, p)
        if p == "cli":                              # 조각으로 주지 않으니 다 받은 뒤 한 번에
            yield self._cli(msgs, timeout)
            return
        if p == "ollama":
            body = self._ollama_body(msgs, temperature, max_tokens, True)
            with self._ollama_send(body, timeout, stream=True) as r:
                for line in r.iter_lines():
                    if not line:
                        continue
                    d = json.loads(line)
                    if "error" in d:
                        raise LLMError(f"Ollama 오류: {d['error']}")
                    piece = d.get("message", {}).get("content") or ""
                    if piece:
                        yield piece
                    if d.get("done"):
                        return
        elif p == "anthropic":
            with self._anthropic_req(msgs, max_tokens, temperature, timeout, stream=True) as r:
                for d in _sse(r):
                    if d.get("type") == "content_block_delta":
                        piece = (d.get("delta") or {}).get("text") or ""
                        if piece:
                            yield piece
                    elif d.get("type") == "error":
                        raise LLMError(f"Claude API 오류: {d.get('error', {}).get('message', '')}")
        else:
            req = {"gemini": self._gemini_req, "openrouter": self._openrouter_req}.get(p, self._openai_req)
            with req(msgs, max_tokens, temperature, timeout, False, stream=True) as r:
                for d in _sse(r):
                    for ch in d.get("choices", []):
                        piece = (ch.get("delta") or {}).get("content") or ""
                        if piece:
                            yield piece


def _sse(resp):
    """서버가 보내는 'data: {...}' 줄을 차례로 dict로"""
    for raw in resp.iter_lines():
        line = raw.decode("utf-8", "ignore").strip() if isinstance(raw, bytes) else raw.strip()
        if line.startswith("data:"):
            data = line[5:].strip()
            if data == "[DONE]":
                return
            if data:
                yield json.loads(data)


GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"


# Ollama는 내 PC나 Tailscale 안에 있으니 Windows/환경변수 프록시를 거치지 않는다.
# (회사·학교 PC는 시스템 프록시가 걸려 있어 localhost 요청이 프록시로 새는 경우가 있다)
_OLLAMA = requests.Session()
_OLLAMA.trust_env = False
OLLAMA_SWITCHED = None  # 저장한 다른 Ollama 주소로 바꿔 연결했을 때 부른다(app.py가 설정에 남긴다)


def ollama_pick(url, saved):
    """지금 주소와 저장한 주소들 중 지금 닿는 첫 주소(모두 안 되면 None). 하나에 1.5초씩만 기다린다"""
    for u in [url] + [x["url"] for x in saved or [] if x.get("url")]:
        try:
            if ollama_request("GET", u, "/api/tags", timeout=(1.5, 3)).status_code < 400:
                return u
        except requests.RequestException:
            continue
    return None


def ollama_request(method, url, path, **kw):
    """127.0.0.1로 먼저, 연결이 안 되면 원래 주소(localhost → IPv6 포함)로 한 번 더."""
    first = _ollama_base(url)
    orig = (url or "").strip().rstrip("/")
    if orig and not orig.startswith(("http://", "https://")):
        orig = "http://" + orig
    try:
        return _OLLAMA.request(method, first + path, **kw)
    except requests.exceptions.ConnectionError:
        if orig and orig != first:
            return _OLLAMA.request(method, orig + path, **kw)
        raise


def _ollama_base(url):
    """http://localhost → http://127.0.0.1 (Ollama는 IPv4에서만 듣는 경우가 많다)."""
    url = (url or "http://127.0.0.1:11434").strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    return re.sub(r"^(https?://)localhost(?=[:/]|$)", r"\g<1>127.0.0.1", url)


GEMINI_SKIP = ("embedding", "image", "tts", "live", "audio", "veo", "imagen", "computer-use", "robotics", "aqa")


def gemini_models(key):
    if not key:
        return []
    try:
        r = requests.get(GEMINI_URL + "/models", headers={"Authorization": f"Bearer {key}"}, timeout=10)
        r.raise_for_status()
        ids = [m["id"].removeprefix("models/") for m in r.json().get("data", [])]
    except (requests.RequestException, ValueError, KeyError):
        return []
    ids = [i for i in ids if "gemini" in i and not any(s in i for s in GEMINI_SKIP)]
    # flash 계열을 위로
    return sorted(set(ids), key=lambda i: ("flash" not in i, "lite" in i, i))


def ollama_models(url):
    try:
        r = ollama_request("GET", url, "/api/tags", timeout=8)
        r.raise_for_status()
        return sorted(m["name"] for m in r.json().get("models", []))
    except (requests.RequestException, ValueError, KeyError):
        return []


ANTHROPIC_URL = "https://api.anthropic.com/v1"


def anthropic_models(key):
    """Claude API 모델 목록(GET /v1/models — 새 모델이 먼저 온다)"""
    if not key:
        return []
    try:
        r = requests.get(ANTHROPIC_URL + "/models", params={"limit": 100},
                         headers={"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout=10)
        r.raise_for_status()
        return [m["id"] for m in r.json().get("data", [])]
    except (requests.RequestException, ValueError, KeyError):
        return []


OPENROUTER_URL = "https://openrouter.ai/api/v1"
APP_TITLE, APP_URL = "GXW Projector", "https://github.com/inpusanstation-code"  # OpenRouter 사용 기록에 보이는 앱 이름


def openrouter_models():
    """OpenRouter 모델 목록(키 없이 받는다) — 무료(:free) 먼저, 글을 내는 모델만"""
    try:
        r = requests.get(OPENROUTER_URL + "/models", timeout=15)
        r.raise_for_status()
        data = r.json().get("data", [])
    except (requests.RequestException, ValueError):
        return []
    data = [m for m in data if "text" in ((m.get("architecture") or {}).get("output_modalities") or ["text"])]
    free = lambda m: str((m.get("pricing") or {}).get("prompt")) in ("0", "0.0")
    return [m["id"] for m in sorted(data, key=lambda m: (not free(m), m["id"]))]


OPENAI_SKIP = ("embedding", "embed", "whisper", "tts", "dall-e", "moderation", "transcribe", "realtime",
               "audio", "image", "search", "davinci", "babbage")


def openai_models(url, key):
    try:
        r = requests.get((url or "").rstrip("/") + "/models",
                         headers={"Authorization": f"Bearer {key}"} if key else {}, timeout=10)
        r.raise_for_status()
        ids = [m["id"] for m in r.json().get("data", [])]
    except (requests.RequestException, ValueError, KeyError):
        return []
    return sorted(i for i in ids if not any(s in i for s in OPENAI_SKIP))
