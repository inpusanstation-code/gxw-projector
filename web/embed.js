/* Factory IO의 진짜 창을 앱의 화면 자리에 붙이기(파이썬 fioembed.py — Api.fio_embed / fio_embed_off).
   (사용자: "앱에서 보여주는 factory io 화면 프레임을 좀 더 높여주고, factory io 화면에서 하듯이 마우스로 카메라 컨트롤")
   찍어 보내는 영상은 Windows의 창 찍기가 한 장에 40~70 ms라 초당 11~25장이 한계고, 밖에서 보낸 마우스는 Factory IO가 받지 않는다 →
   Factory IO 창을 테두리 없이 줄여 이 화면의 네모(.fv-body) 위에 올려 둔다: 프레임은 Factory IO 그대로, 마우스·키보드(WASD)도 Factory IO가 직접.
   0.15초마다 그 네모를 재서 바뀌면 알린다. 창(dialog)·메뉴가 열렸거나 다른 것이 그 네모를 덮으면(가운데·네 귀퉁이를 찍어 본다) null을 보내 잠깐 숨긴다 —
   진짜 창은 화면(HTML) 위에 떠 있어서 그 위로는 아무것도 그릴 수 없다. 숨긴 동안은 예전의 영상이 보인다.
   끄기: 화면 창 머리의 [진짜 화면] 단추(gx_fio_embed = "0") → Factory IO 창이 원래 모양으로 돌아간다. */
const EMB = { on: lsGet("gx_fio_embed") !== "0", last: "x", shown: false, busy: false, err: "" };
function embRect() {
  if (!EMB.on) return null;
  const el = $("#fioView"), body = el && $(".fv-body", el);
  if (!body || el.hidden || document.hidden || el.classList.contains("novid")) return null;
  if (document.querySelector("dialog[open], .ctx-menu, .hd-pop") || (typeof MB !== "undefined" && MB.el)) return null;
  const r = body.getBoundingClientRect();
  if (r.width < 260 || r.height < 160) return null;
  const cp = $("#codePane");                                  // QA 중 떠 있는 코드 창(codefloat.js)이 화면에 조금이라도 걸치면 진짜 창을 뒤로(안 그러면 진짜 창이 코드 창을 덮는다) — 그동안은 영상
  if (cp && !cp.hidden && document.body.classList.contains("qa-dock")) { const c = cp.getBoundingClientRect(); if (c.right > r.left && c.left < r.right && c.bottom > r.top && c.top < r.bottom) return null; }
  const pts = [[0.5, 0.5], [0.08, 0.1], [0.92, 0.1], [0.08, 0.9], [0.92, 0.9]];
  if (pts.some(([u, v]) => { const t = document.elementFromPoint(r.left + r.width * u, r.top + r.height * v); return !t || !body.contains(t); })) return null;   // 다른 것이 덮었다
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
  document.body.classList.toggle("fv-embedded", EMB.shown);   // 진짜 화면이 붙어 있는 동안은 카메라 고르기·만들기 같은 옵션을 숨긴다(사용자: 카메라는 Factory IO 창에서 마우스로 직접) — app.css
  if (EMB.shown) { fioStreamStop(img); img.hidden = true; const fi = $("#fvInfo"); if (fi) { fi.textContent = "진짜 창 · Factory IO의 프레임 그대로"; fi.title = "찍어 보내는 영상이 아니라 Factory IO 창 그 자체입니다 — 마우스·키보드로 직접 조작됩니다"; } if (msg) { msg.hidden = false; msg.textContent = "Factory IO의 진짜 창을 여기에 붙였습니다 — 마우스·키보드로 Factory IO에서 하듯이 조작하세요"; } }
  if (b) { b.classList.toggle("on", EMB.on); b.title = "Factory IO의 진짜 창을 이 자리에 붙입니다 — 프레임이 Factory IO 그대로고, 마우스(오른쪽 끌기 = 돌리기 · 가운데 끌기 = 옮기기 · 휠 = 확대)·키보드(WASD)로 직접 조작합니다. 끄면 찍어 보내는 영상(초당 10~20장)으로 봅니다." + (EMB.err ? `\n지금 붙이지 못한 이유: ${EMB.err}` : ""); }
}
function embToggle() {
  EMB.on = !EMB.on; lsSet("gx_fio_embed", EMB.on ? "1" : "0"); EMB.last = "x";
  if (!EMB.on) { EMB.shown = false; document.body.classList.remove("fv-embedded"); if (typeof fvTick === "function") fvTick(); }
  embTick();
  toast(EMB.on ? "Factory IO의 진짜 창을 화면 자리에 붙입니다 — 마우스로 직접 카메라를 움직일 수 있습니다" : "붙이기를 껐습니다 — Factory IO 창이 원래대로 돌아가고, 여기는 찍어 보내는 영상으로 보입니다", false, 5000);
}
setInterval(embTick, 150);
document.addEventListener("click", (e) => { if (e.target.closest("#fvEmbedBtn")) embToggle(); });
