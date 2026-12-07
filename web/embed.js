/* Factory IO의 진짜 창을 앱의 화면 자리에 붙이기(파이썬 fioembed.py — Api.fio_embed / fio_embed_off).
   (사용자: "앱에서 보여주는 factory io 화면 프레임을 좀 더 높여주고, factory io 화면에서 하듯이 마우스로 카메라 컨트롤")
   찍어 보내는 영상은 Windows의 창 찍기가 한 장에 40~70 ms라 초당 11~25장이 한계고, 밖에서 보낸 마우스는 Factory IO가 받지 않는다 →
   Factory IO 창을 테두리 없이 줄여 이 화면의 네모(.fv-body) 위에 올려 둔다: 프레임은 Factory IO 그대로, 마우스·키보드(WASD)도 Factory IO가 직접.
   0.15초마다 그 네모를 재서 바뀌면 알린다. 창(dialog)·메뉴가 열렸거나 다른 것이 그 네모를 덮으면(가운데·네 귀퉁이를 찍어 본다) null을 보내 잠깐 숨긴다 —
   진짜 창은 화면(HTML) 위에 떠 있어서 그 위로는 아무것도 그릴 수 없다. 숨긴 동안은 예전의 영상이 보인다.
   끄기: 화면 창 머리의 [진짜 화면] 단추(gx_fio_embed = "0") → Factory IO 창이 원래 모양으로 돌아간다. */
const EMB = { on: lsGet("gx_fio_embed") !== "0", last: "x", shown: false, busy: false, err: "", where: "" };
/* 붙일 자리: 'Factory IO 장면에서 래더 만들기' 창(#sceneDlg)이 열려 있으면 그 창의 화면 칸(.sc-view) — 사용자: "래더 생성 부분 화면도 qa처럼 factory io 앱 자체를 이식한 상태가 되게".
   아니면 Factory IO 화면 창(#fioView .fv-body). 그 밖의 창(dialog)·메뉴가 떠 있으면 숨긴다. */
function embTarget() {
  if (document.hidden || document.querySelector(".ctx-menu, .hd-pop") || (typeof MB !== "undefined" && MB.el)) return null;
  const sd = $("#sceneDlg"), open = [...document.querySelectorAll("dialog[open]")];
  if (sd?.open) return open.length === 1 ? { body: $(".sc-view", sd), where: "scene" } : null;
  if (open.length) return null;
  const el = $("#fioView"), body = el && $(".fv-body", el);
  // CSS로 가려졌는지(QA 중 다른 탭)는 getClientRects로 — offsetParent는 떠 있는 창(position: fixed)이면 늘 null이라 그걸로 보면 영영 붙지 않았다
  if (!body || el.hidden || el.classList.contains("novid") || !el.getClientRects().length) return null;
  return { body, where: "fv" };
}
function embRect() {
  EMB.why = "";
  if (!EMB.on) return null;
  const t = embTarget(); if (!t?.body) { EMB.why = "다른 창이 열려 있음"; return null; }
  const body = t.body; EMB.where = t.where;
  const b0 = body.getBoundingClientRect();
  // 화면 칸이 앱 창 밖으로 조금 나가 있으면(창을 아래로 길게 늘렸을 때) 보이는 부분에만 붙인다 — 예전엔 귀퉁이가 창 밖이라 '덮였다'로 보고 붙이지 않았다
  const L = Math.max(b0.left, 0), T = Math.max(b0.top, 0), R = Math.min(b0.right, window.innerWidth), B = Math.min(b0.bottom, window.innerHeight);
  const r = { left: L, top: T, right: R, bottom: B, width: R - L, height: B - T };
  if (r.width < 260 || r.height < 160) { EMB.why = "화면 칸이 너무 작거나 앱 창 밖에 있음"; return null; }
  const cp = $("#codePane");                                  // QA 중 떠 있는 코드 창(codefloat.js)이 화면에 조금이라도 걸치면 진짜 창을 뒤로(안 그러면 진짜 창이 코드 창을 덮는다) — 그동안은 영상
  if (t.where === "fv" && cp && !cp.hidden && document.body.classList.contains("qa-dock")) { const c = cp.getBoundingClientRect(); if (c.right > r.left && c.left < r.right && c.bottom > r.top && c.top < r.bottom) { EMB.why = "코드 창이 화면에 걸침"; return null; } }
  if (t.where === "fv" && $$(".over-fio").some((x) => { const c = x.getBoundingClientRect(); return c.width && c.right > r.left + 1 && c.left < r.right - 1 && c.bottom > r.top + 1 && c.top < r.bottom - 1; })) { EMB.why = "화면 창이 다른 칸 뒤에 있음"; return null; }   // 진짜 창은 앱보다 위라 앞으로 온 칸까지 덮는다 → 앱 뒤로 보내고 영상으로
  const pts = [[0.5, 0.5], [0.08, 0.1], [0.92, 0.1], [0.08, 0.9], [0.92, 0.9]];
  if (pts.some(([u, v]) => { const t = document.elementFromPoint(r.left + r.width * u, r.top + r.height * v); return !t || !body.contains(t); })) { EMB.why = "다른 것이 화면 칸을 덮음"; return null; }   // 다른 것이 덮었다
  const k = window.devicePixelRatio || 1;
  return [r.left * k, r.top * k, r.width * k, r.height * k].map(Math.round);
}
async function embTick() {
  if (EMB.busy || !window.pywebview?.api?.fio_embed) return;
  const rect = embRect(), key = JSON.stringify(rect);
  if (key === EMB.last && !(rect && !EMB.shown && Date.now() - (EMB.at || 0) > 1500)) return;   // 안 바뀌었다(붙이지 못한 채면 1.5초마다 다시 — Factory IO가 방금 켜졌을 수 있다)
  EMB.at = Date.now();
  const was = EMB.shown;
  if (!EMB.on && EMB.last === "off") return;
  EMB.busy = true;
  try {
    if (!EMB.on) { await window.pywebview.api.fio_embed_off(); EMB.last = "off"; EMB.shown = false; }
    else {
      const r = await window.pywebview.api.fio_embed(rect);
      EMB.last = key; EMB.shown = !!(r?.ok && rect && r.attached); EMB.err = r?.error || "";
    }
  } catch (e) { /* 다음에 다시 */ }
  EMB.busy = false;
  const img = $("#fvImg"), b = $("#fvEmbedBtn"), msg = $("#fvMsg");
  if (was && !EMB.shown && typeof fvTick === "function") fvTick();     // 숨긴 동안은 찍어 보내는 영상으로
  document.body.classList.toggle("fv-embedded", EMB.shown && EMB.where === "fv");
  document.body.classList.toggle("fv-embed-on", EMB.on);      // [진짜 화면]을 켜 두었으면 잠깐 못 붙어 있어도 카메라 옵션은 숨긴다(사용자: "진짜화면 켰는데 왜 카메라 타령이냐") — app.css
  if (EMB.on && !EMB.shown) { const fi = $("#fvInfo"); if (fi) { const why = EMB.why || EMB.err; fi.textContent = "진짜 화면 붙이는 중" + (why ? ` — 지금은 못 붙임: ${why}` : ""); fi.title = "붙지 못한 동안은 찍어 보내는 영상이 보입니다" + (why ? `
이유: ${why}` : ""); } }
  document.body.classList.toggle("sc-embedded", EMB.shown && EMB.where === "scene");      // 래더 만들기 창 — 그 창의 영상은 scLiveTick이 멈춘다(app.css가 카메라 고르기를 숨김)
  if (EMB.shown && EMB.where === "scene") { const si = $("#scImg"); fioStreamStop(si); si.hidden = true; const sm = $("#scImgMsg"); if (sm) sm.hidden = true; }
  if (EMB.shown && EMB.where === "scene") return;   // 진짜 화면이 붙어 있는 동안은 카메라 고르기·만들기 같은 옵션을 숨긴다(사용자: 카메라는 Factory IO 창에서 마우스로 직접) — app.css
  if (EMB.shown) { fioStreamStop(img); img.hidden = true; const fi = $("#fvInfo"); if (fi) { fi.textContent = "진짜 창 · Factory IO의 프레임 그대로"; fi.title = "찍어 보내는 영상이 아니라 Factory IO 창 그 자체입니다 — 마우스·키보드로 직접 조작됩니다"; } if (msg) { msg.hidden = false; msg.textContent = "Factory IO의 진짜 창을 여기에 붙였습니다 — 마우스·키보드로 Factory IO에서 하듯이 조작하세요"; } }
  if (b) { b.classList.toggle("on", EMB.on); b.title = "Factory IO의 진짜 창을 이 자리에 붙입니다 — 프레임이 Factory IO 그대로고, 마우스(오른쪽 끌기 = 돌리기 · 가운데 끌기 = 옮기기 · 휠 = 확대)·키보드(WASD)로 직접 조작합니다. 끄면 찍어 보내는 영상(초당 10~20장)으로 봅니다." + (EMB.err ? `\n지금 붙이지 못한 이유: ${EMB.err}` : ""); }
}
function embToggle() {
  EMB.on = !EMB.on; lsSet("gx_fio_embed", EMB.on ? "1" : "0"); EMB.last = "x";
  document.body.classList.toggle("fv-embed-on", EMB.on);
  if (!EMB.on) { EMB.shown = false; document.body.classList.remove("fv-embedded", "sc-embedded"); if (typeof fvTick === "function") fvTick(); }
  embTick();
  toast(EMB.on ? "Factory IO의 진짜 창을 화면 자리에 붙입니다 — 마우스로 직접 카메라를 움직일 수 있습니다" : "붙이기를 껐습니다 — Factory IO 창이 원래대로 돌아가고, 여기는 찍어 보내는 영상으로 보입니다", false, 5000);
}
setInterval(embTick, 150);
document.addEventListener("click", (e) => { if (e.target.closest("#fvEmbedBtn")) embToggle(); });
/* 확인·알림 창(confirm · alert · prompt)은 앱 창 위쪽 가운데에 뜨는 OS 창이라, 앱 위에 떠 있는 진짜 Factory IO 창이 그 자리를 덮으면 잘려 보였다
   (사용자: "메시지가 잘려 보이잖아 — 처리 방식을 바꾸든가 위치를 바꾸든가", "factoryio 창을 앱 뒤로 숨기면 화면이 안 나오잖아").
   → 띄우기 직전에 Factory IO 창을 **그 메시지 자리 아래로 잠깐 내린다**(위쪽만 줄어들고 화면은 계속 보인다). 닫히면 다음 embTick이 원래 자리로.
   그 호출(postMessage)은 창이 뜨기 전에 파이썬으로 나가고, 파이썬은 0.08초마다 자리를 맞춘다 — 그래서 잠깐 기다렸다 띄운다.
   대부분의 호출이 `if (!confirm(...))`처럼 기다리는 꼴이라 HTML 창으로 바꾸지 않고 이렇게 감싼다. */
function embDodge(msg) {
  if (!EMB.shown || !window.pywebview?.api?.fio_embed) return;
  const t = embTarget(); if (!t?.body) return;
  const r = t.body.getBoundingClientRect(), W = window.innerWidth;
  const lines = String(msg || "").split(/\r?\n/).reduce((a, l) => a + Math.max(1, Math.ceil(l.length / 34)), 0);
  const box = { left: W / 2 - 250, right: W / 2 + 250, bottom: Math.min(window.innerHeight * 0.6, 150 + 21 * lines) };   // 메시지 창이 차지하는 자리(어림)
  if (r.right <= box.left || r.left >= box.right || r.top >= box.bottom) return;   // 겹치지 않는다
  const top = box.bottom + 6, h = r.bottom - top, k = window.devicePixelRatio || 1;
  const rect = h >= 120 ? [r.left, top, r.width, h] : null;   // 너무 줄면 그때만 잠깐 뒤로
  try { window.pywebview.api.fio_embed(rect && rect.map((v) => Math.round(v * k))); } catch (e) { /* 그래도 띄운다 */ }
  EMB.last = "modal";
  const t0 = Date.now(); while (Date.now() - t0 < 180) { /* 파이썬이 창을 옮길 틈 */ }
}
["alert", "confirm", "prompt"].forEach((n) => {
  const orig = window[n].bind(window);
  window[n] = (...a) => { embDodge(a[0]); try { return orig(...a); } finally { EMB.last = "x"; } };
});
