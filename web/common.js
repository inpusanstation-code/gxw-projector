/* 공통 UI 부품 — 모든 앱에서 결국 요청받은 것들을 처음부터.
   - api(): 파이썬 호출 + 오류 알림        - toast()
   - 서버 붐빔(503 등) 재연결 안내 + [취소]  - AI 스트리밍(onChunk/onDone) + "따라 내려가기/멈춰 두기"
   - 팝업(<dialog>): 바깥 클릭·Esc로 닫기(닫는 클릭이 뒤를 누르지 않음)
   - 입력칸 흐린 ✕(지우기)                  - Esc: 입력칸에서 빠져나와 단축키가 먹게
   - 화면(모드)별 단축키 + 텐키(NumLock 상관없이)
   - 오른쪽 버튼 끌기 스크롤(방향·배율 설정, 끄는 중에도 선택 유지)
   - 질문 창(AskBox): 가운데 floating box, 최신이 위, 이어 묻기는 앞 질문·답변을 함께 보냄
   - 테마, 글자 크기(Ctrl +/-/0)
   app.js는 이것들을 쓰기만 하고, 앱에만 필요한 화면을 만든다. */

const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const S = { settings: {} };   // 앱 상태 — 설정은 init/save_settings 결과로 채운다

/* ---------------- 알림 ---------------- */
let toastTimer = 0;
function toast(msg, bad = false, ms = 2600) {
  let t = $("#toast");
  if (!t) { t = document.createElement("div"); t.id = "toast"; t.className = "toast"; t.setAttribute("role", "status"); document.body.append(t); }
  t.textContent = msg; t.classList.toggle("bad", bad); t.classList.add("on");
  toastPlace(t);
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove("on"), ms);
}
/* 진짜 화면(앱에 붙인 Factory IO 창 — embed.js, body.fv-embedded)은 앱 위에 떠 있는 OS 창이라 HTML은 그 위에 못 그린다
   (사용자: "알림이 앱에 이식한 factory io 화면에 가려서 제대로 안 보인다") → 그 창이 덮는 네모를 피해 가장 넓은 빈 쪽(오른쪽·왼쪽·아래·위)에 띄운다. */
function toastPlace(t) {
  const body = document.body.classList.contains("fv-embedded") && document.querySelector("#fioView .fv-body");
  Object.assign(t.style, { left: "", right: "", top: "", bottom: "", transform: "", maxWidth: "" });
  if (!body) return;
  const R = body.getBoundingClientRect(), W = innerWidth, H = innerHeight, pad = 12;
  const sides = [["right", W - R.right], ["left", R.left], ["below", H - R.bottom], ["above", R.top]].sort((a, b) => b[1] - a[1]);
  const th = t.offsetHeight || 40;
  for (const [side, room] of sides) {
    if ((side === "right" || side === "left") && room >= 220) {
      const x0 = side === "right" ? R.right : 0;
      Object.assign(t.style, { left: `${x0 + room / 2}px`, transform: "translateX(-50%)", maxWidth: `${room - pad * 2}px`, bottom: "1.5rem" });
      return;
    }
    if ((side === "below" || side === "above") && room >= th + pad * 2) {
      Object.assign(t.style, side === "below" ? { bottom: `${Math.max(pad, (H - R.bottom - th) / 2)}px` } : { top: `${Math.max(pad, (R.top - th) / 2)}px`, bottom: "auto" });
      return;
    }
  }
  Object.assign(t.style, { top: `${pad}px`, bottom: "auto" });     // 빈 곳이 없으면 맨 위(제목 줄 쪽)
}

/* ---------------- 파이썬 호출 ---------------- */
let AI_PENDING = 0;
async function api(name, ...args) {
  const fn = window.pywebview?.api?.[name];
  if (!fn) { toast(`'${name}' 기능을 찾지 못했습니다`, true); return null; }
  try {
    const r = await fn(...args);
    if (r && r.ok === false && r.error) toast(r.error, true, 5000);
    if (r && r.scene_ask && typeof sceneAsk === "function") sceneAsk(r.scene_ask, name, args);   // 앱이 장면 파일을 고쳐도 되는지 묻기(sceneedit.js)
    return r;
  } catch (e) {
    toast(`오류: ${e?.message || e}`, true, 5000);
    return null;
  }
}

/* ---------------- 서버 붐빔(503 등) → 재연결 안내 + [취소] ----------------
   AI를 부르는 중이면 자주(1.5초), 아니면 가끔(6초) 백엔드에 묻는다 */
let awSeen = false;
async function aiWaitPoll() {
  let r = null;
  if (!document.hidden && window.pywebview?.api?.ai_wait) { try { r = await window.pywebview.api.ai_wait(); } catch (e) { r = null; } }
  aiWaitShow(r && r.ok ? r.waits : []);
  setTimeout(aiWaitPoll, AI_PENDING > 0 || awSeen ? 1500 : 6000);
}
function aiWaitShow(ws) {
  let box = $("#aiWait");
  if (!box) {
    box = document.createElement("div"); box.id = "aiWait"; box.className = "ai-wait"; box.hidden = true; box.setAttribute("role", "status");
    document.body.appendChild(box);
    box.addEventListener("click", (e) => { const b = e.target.closest("[data-awx]"); if (b) { b.disabled = true; b.textContent = "취소하는 중…"; window.pywebview.api.ai_wait_cancel(b.dataset.awx); } });
  }
  const w = ws.find((x) => !x.cancel) || ws[0];
  if (!w) { if (awSeen && !box.dataset.cancel) toast("AI 서버에 다시 연결됐습니다"); awSeen = false; box.dataset.cancel = ""; box.hidden = true; return; }
  awSeen = true; if (w.cancel) box.dataset.cancel = "1";
  box.innerHTML = `<span>⚠ <b>AI 서버가 붐벼 연결이 잠깐 끊겼습니다</b> (${esc(w.label)} · HTTP ${w.code})<br>다시 연결될 때까지 기다리며 재시도합니다 — <b>${w.attempt}번째</b> 재시도 ${w.left ? w.left + "초 후" : "중…"}${ws.length > 1 ? ` <small>(기다리는 요청 ${ws.length}개)</small>` : ""}<br><small>토큰·요금 한도 문제가 아니라 서버 쪽이 잠시 몰린 경우입니다.</small></span><button class="btn small" data-awx="${w.key}" ${w.cancel ? "disabled" : ""}>${w.cancel ? "취소하는 중…" : "취소 (끊긴 채로 두기)"}</button>`;
  box.hidden = false;
}

/* ---------------- AI 스트리밍 ----------------
   aiStream("ask_start", req, {onText, onDone}) → 파이썬이 onChunk(id, 조각)/onDone(id, 결과)를 부른다.
   보이는 글상자(scroller)는 설정 ai_scroll에 따라 끝을 따라 내려가거나(follow) 첫 부분에 멈춰 둔다(hold). */
const STREAMS = {};
window.onChunk = (id, piece) => STREAMS[id]?.onText?.(piece);
window.onDone = (id, res) => { const s = STREAMS[id]; delete STREAMS[id]; AI_PENDING = Math.max(0, AI_PENDING - 1); s?.onDone?.(res || {}); };
async function aiStream(method, req, handlers) {
  AI_PENDING++;
  const r = await api(method, req);
  if (!r?.ok) { AI_PENDING--; handlers.onDone?.({ ok: false, error: r?.error || "시작하지 못했습니다" }); return null; }
  STREAMS[r.id] = handlers;
  return r.id;
}
/* 글을 덧붙인 뒤 스크롤: follow면 끝으로, hold면 덧붙이기 전 위치 그대로(브라우저가 끝으로 끌어내리는 것을 되돌림) */
function appendKeepingScroll(scroller, append) {
  const top = scroller.scrollTop;
  append();
  if ((S.settings.ai_scroll || "follow") === "follow") scroller.scrollTop = scroller.scrollHeight;
  else scroller.scrollTop = top;
}

/* ---------------- 팝업 창: 바깥(어두운 부분)을 누르면 닫기 ----------------
   창 안에서 누르기 시작해 바깥에서 뗀 경우(글자 드래그 등)는 닫지 않는다. Esc는 <dialog>가 알아서 닫는다 */
let dlgDownOutside = false;
const outsideRect = (el, e) => {
  const r = el.getBoundingClientRect();
  return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
};
document.addEventListener("mousedown", (e) => {
  const d = e.target.closest?.("dialog[open]");
  dlgDownOutside = e.button === 0 && !!d && e.target === d && outsideRect(d, e);
}, true);
document.addEventListener("click", (e) => {
  const d = e.target.closest?.("dialog[open]");
  if (!d || e.target !== d || !dlgDownOutside || !outsideRect(d, e)) return;
  dlgDownOutside = false;
  d.close("cancel");
});

/* ---------------- 입력칸 흐린 ✕ ----------------
   class="clearable"인 칸(그리고 모든 type=search)에 글자가 있으면 오른쪽 끝에 ✕. 누르면 지우고 input 이벤트를 다시 보내
   그 칸의 검색·거르기를 처음 상태로. 커서는 그 칸에 남는다 */
const isClearable = (el) => el?.matches?.("input.clearable, input[type=search], textarea.clearable");
const onX = (el, e) => el.classList.contains("has-value") && e.clientX > el.getBoundingClientRect().right - 28;
function syncClear(el) { if (isClearable(el)) el.classList.toggle("has-value", !!el.value); }
document.addEventListener("input", (e) => syncClear(e.target), true);
document.addEventListener("mousemove", (e) => { if (isClearable(e.target)) e.target.classList.toggle("x-hover", onX(e.target, e)); });
document.addEventListener("mousedown", (e) => {
  const el = e.target;
  if (!isClearable(el) || !onX(el, e)) return;
  e.preventDefault();
  el.value = ""; el.classList.remove("has-value", "x-hover");
  el.dispatchEvent(new Event("input", { bubbles: true }));
  el.focus();
});
function initClearables(root = document) { $$("input.clearable, input[type=search], textarea.clearable", root).forEach(syncClear); }

/* ---------------- 단축키: 화면(모드)별 + 공통 ----------------
   Keys.on("home", "Alt+1", fn) — 그 화면에서만. Keys.on("*", ...) — 어디서나.
   입력칸에 커서가 있으면 Ctrl/Alt가 없는 단축키는 글자 입력으로 둔다. Esc는 입력칸에서 빠져나오게 해서 단축키가 먹게 한다.
   텐키: Keys.numpad(e) → "0"~"9"·"+"·"-"·"Enter"… (NumLock이 꺼져 화살표로 오는 것도 같은 값) */
const Keys = {
  map: {},
  mode: () => document.body.dataset.view || "home",
  on(mode, combo, fn, opt) { if (opt?.notTyping) fn.notTyping = true; (this.map[mode] ||= {})[combo.toLowerCase()] = fn; },   // notTyping: 입력칸 안에서는 그 칸의 키로 둔다
  combo(e) {
    const k = e.code.startsWith("Numpad") ? "num" + (Keys.numpad(e) || "") : e.key.length === 1 ? e.key.toLowerCase() : e.key.toLowerCase();
    return [e.ctrlKey && "ctrl", e.altKey && "alt", e.shiftKey && e.key.length > 1 && "shift", k].filter(Boolean).join("+");
  },
  numpad(e) {
    const m = /^Numpad(\d)$/.exec(e.code);
    if (m) return m[1];
    return { NumpadAdd: "+", NumpadSubtract: "-", NumpadMultiply: "*", NumpadDivide: "/", NumpadDecimal: ".", NumpadEnter: "enter" }[e.code] || null;
  },
};
const typing = (el) => el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName));
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if (AskBox.isOpen() && (!typing(document.activeElement) || AskBox.contains(document.activeElement))) { e.preventDefault(); AskBox.close(); return; }
    if (typing(document.activeElement) && !document.activeElement.closest("dialog")) { document.activeElement.blur(); e.preventDefault(); return; }
  }
  if (document.querySelector("dialog[open]")) return;               // 팝업이 떠 있으면 팝업 안의 키만
  const c = Keys.combo(e);
  if (typing(e.target) && !e.ctrlKey && !e.altKey) return;
  const fn = Keys.map[Keys.mode()]?.[c] || Keys.map["*"]?.[c];
  if (fn && !(fn.notTyping && typing(e.target))) { e.preventDefault(); fn(e); }
});

/* ---------------- 오른쪽 버튼 끌기 스크롤 ----------------
   설정 drag_scroll: grab(종이를 잡고 끌듯) | follow(마우스 방향) | off, drag_scroll_speed: 배율.
   살짝 떨린 건 그냥 우클릭으로 보고, 끌었으면 이어서 뜨는 우클릭 메뉴는 막는다. 선택(하이라이트)은 건드리지 않는다 */
const DS = { el: null, y: 0, lastY: 0, acc: 0, moved: false, eatMenu: false };
function scrollableAt(node) {
  for (let el = node instanceof Element ? node : node?.parentElement; el && el !== document.body; el = el.parentElement) {
    const oy = getComputedStyle(el).overflowY;
    if ((oy === "auto" || oy === "scroll") && el.scrollHeight > el.clientHeight + 1) return el;
  }
  return null;
}
/* 커서 아래에 스크롤할 곳이 없으면 지금 보이는 화면의 본문(class="view-scroll") */
const mainScroller = () => $$(".view-scroll").find((el) => el.offsetParent !== null && el.scrollHeight > el.clientHeight + 1) || null;
/* 휠처럼: 안쪽 상자가 끝에 닿으면 바깥 상자로 이어서 스크롤 */
function scrollChain(start, dy) {
  for (let el = start; el; el = scrollableAt(el.parentElement)) {
    const before = el.scrollTop;
    el.scrollTop = before + dy;
    if (Math.abs(el.scrollTop - before) >= 0.5) return;
  }
}
document.addEventListener("mousedown", (e) => {
  if (e.button !== 2 || (S.settings.drag_scroll || "grab") === "off") return;
  if (document.querySelector("dialog[open]") && !e.target.closest("dialog")) return;
  const el = scrollableAt(e.target) || mainScroller();
  if (!el) return;
  Object.assign(DS, { el, y: e.clientY, lastY: e.clientY, acc: 0, moved: false });
  e.preventDefault();  // 끄는 동안 글자가 선택되지 않게(이미 고른 선택은 그대로)
});
document.addEventListener("mousemove", (e) => {
  if (!DS.el) return;
  if (!(e.buttons & 2)) { DS.el = null; document.body.classList.remove("drag-scrolling"); return; }
  if (!DS.moved && Math.abs(e.clientY - DS.y) < 4) return;
  if (!DS.moved) { DS.moved = true; DS.lastY = DS.y; document.body.classList.add("drag-scrolling"); }
  const dir = S.settings.drag_scroll === "follow" ? 1 : -1;
  DS.acc += dir * (e.clientY - DS.lastY) * (+S.settings.drag_scroll_speed || 3);
  DS.lastY = e.clientY;
  const step = Math.trunc(DS.acc);  // 소수점은 모아 뒀다가 다음에 쓴다
  if (step) { DS.acc -= step; scrollChain(DS.el, step); }
});
document.addEventListener("mouseup", (e) => {
  if (e.button !== 2 || !DS.el) return;
  DS.eatMenu = DS.moved;
  DS.el = null;
  document.body.classList.remove("drag-scrolling");
});
document.addEventListener("contextmenu", (e) => { if (DS.eatMenu) { e.preventDefault(); DS.eatMenu = false; } });

/* ---------------- 테마·글자 크기 ---------------- */
const DARK_MQ = window.matchMedia ? matchMedia("(prefers-color-scheme: dark)") : null;
let THEME = "light";
const DARK_STYLES = ["warm", "gray", "navy", "forest", "contrast"];   // dark.css의 팔레트(tools/make_dark.py PALETTES)
function applyTheme(t) {                                   // light | dark | system(Windows 설정 따라) — 색은 dark.css([data-theme="dark"][data-dark="팔레트"])
  THEME = t === "dark" || t === "system" ? t : "light";
  const ds = S.settings?.dark_style;
  document.documentElement.dataset.dark = DARK_STYLES.includes(ds) ? ds : "warm";
  document.documentElement.dataset.theme = THEME === "system" ? (DARK_MQ?.matches ? "dark" : "light") : THEME;
}
DARK_MQ?.addEventListener?.("change", () => THEME === "system" && applyTheme("system"));
function applyFontScale(f) { document.documentElement.style.setProperty("--font-scale", f || 1); }
async function stepFont(d) {
  const f = d === 0 ? 1 : Math.round(Math.min(1.6, Math.max(0.8, (+S.settings.font_scale || 1) + d * 0.1)) * 10) / 10;
  S.settings.font_scale = f;
  applyFontScale(f);
  const r = await api("save_settings", { font_scale: f });
  if (r?.settings) S.settings = r.settings;
}
document.addEventListener("keydown", (e) => {
  if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
  if (e.key === "=" || e.key === "+") { e.preventDefault(); stepFont(1); }
  if (e.key === "-" || e.key === "_") { e.preventDefault(); stepFont(-1); }
  if (e.key === "0") { e.preventDefault(); stepFont(0); }
});

/* ---------------- 질문 창 (floating box) ----------------
   AskBox.open({context}) — context(고른 문장·코드 등)가 있으면 그 대상에 대해 묻는다.
   - 최신 질문 카드가 맨 위. 아래 입력칸에 쓰면 맨 위 카드에 이어 묻기(앞 질문·답변을 함께 보냄)
   - '/'로 시작하거나 [새 질문]을 누르면 새 카드
   - 바깥을 누르면 닫기만 한다(뒤의 버튼이 같이 눌리지 않게 투명한 막이 클릭을 받는다), Esc로도 닫힘
   - 머리를 끌어 옮기고, 오른쪽 아래 모서리로 크기 조절 */
const AskBox = (() => {
  let box, veil, list, input, target, cards = [], ctx = "", fresh = true;
  function build() {
    veil = document.createElement("div"); veil.className = "ask-veil"; veil.hidden = true;
    box = document.createElement("section"); box.className = "ask-box"; box.hidden = true; box.setAttribute("role", "dialog"); box.setAttribute("aria-label", "질문");
    box.innerHTML = `<div class="ask-head"><b>질문하기</b><small>Esc 닫기 · '/'로 새 질문</small><button class="btn ghost small" data-new>새 질문</button><button class="btn ghost small" data-close aria-label="닫기">✕</button></div>
      <div class="ask-list"><p class="ask-empty">궁금한 단어나 내용을 아래에 적어 보세요.</p></div>
      <div class="ask-target" hidden></div>
      <div class="ask-foot"><textarea class="clearable" rows="2" placeholder="질문 (Enter 보내기 · Shift+Enter 줄바꿈)"></textarea><button class="btn primary" data-send>보내기</button></div>`;
    document.body.append(veil, box);
    list = $(".ask-list", box); input = $("textarea", box); target = $(".ask-target", box);
    veil.addEventListener("mousedown", (e) => { e.preventDefault(); close(); });
    $("[data-close]", box).onclick = close;
    $("[data-new]", box).onclick = () => { fresh = true; ctx = ""; showTarget(); input.focus(); };
    $("[data-send]", box).onclick = send;
    input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } });
    dragBy($(".ask-head", box), box);
  }
  function showTarget() {
    target.hidden = !ctx && fresh;
    target.textContent = ctx ? `질문 대상: ${ctx.slice(0, 80)}${ctx.length > 80 ? "…" : ""}` : fresh ? "" : "맨 위 질문에 이어서 묻습니다";
  }
  function open(opts = {}) {
    if (!box) build();
    if (opts.context) { ctx = opts.context; fresh = true; }
    veil.hidden = box.hidden = false;
    showTarget();
    input.focus();
    if (opts.question) { input.value = opts.question; send(); }
  }
  function close() { if (box) veil.hidden = box.hidden = true; }
  function card(q) {
    const el = document.createElement("article"); el.className = "ask-card";
    el.innerHTML = (ctx ? `<div class="ctx">${esc(ctx)}</div>` : "");
    list.prepend(el);
    return { el, ctx, turns: [] };
  }
  async function send() {
    let q = input.value.trim();
    if (!q) return;
    if (q.startsWith("/")) { q = q.slice(1).trim(); fresh = true; }
    if (!q) return;
    $(".ask-empty", list)?.remove();
    let c = cards[0];
    if (fresh || !c) { c = card(q); cards.unshift(c); fresh = false; ctx = ""; }
    $$(".ask-card", list).forEach((el) => el.classList.toggle("latest", el === c.el));
    if (c.el !== list.firstElementChild) list.prepend(c.el);
    const turn = document.createElement("div"); turn.className = "ask-turn";
    turn.innerHTML = `<div class="ask-q">${esc(q)}</div><div class="ask-a"><span class="spin"></span> 답을 만드는 중…</div>`;
    c.el.append(turn);
    const a = $(".ask-a", turn);
    input.value = ""; syncClear(input); showTarget();
    list.scrollTop = 0;
    const history = c.turns.flatMap((t) => [{ role: "user", content: t.q }, { role: "assistant", content: t.a }]);
    const rec = { q, a: "" }; c.turns.push(rec);
    let first = true;
    await aiStream("ask_start", { question: q, context: c.ctx, history }, {
      onText: (piece) => { if (first) { a.textContent = ""; first = false; } rec.a += piece; appendKeepingScroll(list, () => (a.textContent += piece)); },
      onDone: (res) => {
        if (!res.ok) { a.classList.add("err"); a.textContent = res.error || "실패했습니다"; c.turns.pop(); }
        else if (first) a.textContent = "(빈 답변)";
        input.focus();
      },
    });
  }
  return { open, close, isOpen: () => !!box && !box.hidden, contains: (el) => !!box?.contains(el), focusInput: () => input?.focus() };
})();

/* 머리(handle)를 끌어 상자(el)를 옮긴다 — 처음 끌 때 가운데 정렬(transform)을 실제 위치로 바꾼다 */
function dragBy(handle, el) {
  handle.addEventListener("mousedown", (e) => {
    if (e.button !== 0 || e.target.closest("button")) return;
    const r = el.getBoundingClientRect();
    Object.assign(el.style, { left: r.left + "px", top: r.top + "px", transform: "none" });
    const dx = e.clientX - r.left, dy = e.clientY - r.top;
    const move = (m) => {
      el.style.left = Math.min(innerWidth - 60, Math.max(0, m.clientX - dx)) + "px";
      el.style.top = Math.min(innerHeight - 40, Math.max(0, m.clientY - dy)) + "px";
    };
    const up = () => { removeEventListener("mousemove", move); removeEventListener("mouseup", up); };
    addEventListener("mousemove", move); addEventListener("mouseup", up);
    e.preventDefault();
  });
}

/* ---------------- 시작 ----------------
   app.js에서 onReady(async () => {...})로 시작 코드를 넘긴다 */
function onReady(fn) {
  const go = () => { aiWaitPoll(); fn(); };
  if (window.pywebview?.api?.init) go();
  else window.addEventListener("pywebviewready", go, { once: true });
}
