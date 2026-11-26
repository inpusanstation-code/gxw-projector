/* 흐름 사이드바(.mv-flowside — QA 배치도의 #mvFlowBar · 래더 만들기 창의 #scMfPanel) 폭을 오른쪽 가장자리를 끌어 조절
   (사용자: "사이드바 크기 조절할 수 있게"). 폭은 바깥 칸 폭의 비율로 기억(gx_flow_side_w — 앱을 다시 켜거나 창 크기가 바뀌어도 비율 유지),
   두 번 누르면 처음대로. 손잡이는 사이드바 **바깥**(형제)에 둔다 — 사이드바는 자주 다시 그려져(innerHTML) 안에 두면 끄는 중에 사라진다. */
const SIDE_KEY = "gx_flow_side_w";
function sideRatio() { const v = parseFloat(lsGet(SIDE_KEY) || ""); return v > 0.08 && v < 0.8 ? v : 0; }
function sideApply(el) {
  const r = sideRatio(), host = el.parentElement;
  if (!host) return;
  if (!r || el.classList.contains("folded")) { el.style.flexBasis = ""; el.style.width = ""; return; }
  const w = Math.round(Math.max(200, Math.min(host.clientWidth * r, host.clientWidth - 160)));
  if (el.classList.contains("mf-panel")) el.style.width = w + "px"; else el.style.flexBasis = w + "px";
}
function sideGrip(el) {
  let g = el._grip;
  if (!g || !g.isConnected) {
    g = document.createElement("div");
    g.className = "fs-grip" + (el.classList.contains("mf-panel") ? " abs" : "");
    g.title = "끌어서 폭 조절 · 두 번 누르면 처음대로";
    el.after(g); el._grip = g;
    g.addEventListener("pointerdown", (e) => {
      e.preventDefault(); e.stopPropagation();
      g.setPointerCapture(e.pointerId);
      const host = el.parentElement, x0 = e.clientX, w0 = el.getBoundingClientRect().width;
      document.body.classList.add("fs-resizing");
      const move = (ev) => {
        const w = Math.max(200, Math.min(w0 + ev.clientX - x0, host.clientWidth - 160));
        lsSet(SIDE_KEY, String((w / host.clientWidth).toFixed(4)));
        sideApply(el); sidePlace(el);
      };
      const up = () => { g.removeEventListener("pointermove", move); g.removeEventListener("pointerup", up); document.body.classList.remove("fs-resizing"); if (typeof qaDockFit === "function") qaDockFit(); };
      g.addEventListener("pointermove", move); g.addEventListener("pointerup", up);
    });
    g.addEventListener("dblclick", (e) => { e.stopPropagation(); lsSet(SIDE_KEY, ""); sideApply(el); sidePlace(el); });
  }
  if (g.previousElementSibling !== el) el.after(g);
  return g;
}
function sidePlace(el) {                                       // 떠 있는 판(.mf-panel)은 손잡이도 그 오른쪽 가장자리에 띄운다
  const g = el._grip; if (!g || !g.classList.contains("abs")) return;
  g.style.left = el.offsetLeft + el.offsetWidth - 3 + "px"; g.style.top = el.offsetTop + "px"; g.style.height = el.offsetHeight + "px";
}
function sideScan() {
  for (const el of document.querySelectorAll(".mv-flowside")) {
    const off = el.classList.contains("folded") || el.hidden || !el.offsetParent;
    if (off) { if (el._grip) el._grip.hidden = true; sideApply(el); continue; }
    const g = sideGrip(el); g.hidden = false; sideApply(el); sidePlace(el);
  }
}
setInterval(sideScan, 500);                                    // 사이드바는 다시 그려지고 접히고 새로 생긴다 — 가볍게 자주 본다
window.addEventListener("resize", sideScan);
