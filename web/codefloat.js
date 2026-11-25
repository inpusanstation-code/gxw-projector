/* QA 중 pymodbus 코드 = 떠 있는 창(사용자: "qa세션에서 pymodbus 코드보기 버튼을 눌러도 아무 반응이 없는데, floating box를 띄워서 볼 수 있도록").
   원인: QA 중에는 Factory IO 화면 창이 래더 화면 자리를 덮는다(qaDock) — 코드 창은 래더 옆에 열려 그 밑에 깔렸다.
   QA에 붙어 있는 동안(body.qa-dock)만 `#codePane`이 화면 위에 뜬다: 머리를 끌어 옮기고, 네 변·귀퉁이로 크기. 자리·크기는 창 크기의 비율로 gx_code_float에.
   QA를 끝내면 예전처럼 래더 옆으로 돌아간다(인라인 값은 CSS 변수뿐이라 그대로 둬도 된다). */
const CF = (() => {
  let st = {}; try { st = JSON.parse(lsGet("gx_code_float") || "{}"); } catch (e) { /* 처음 */ }
  return { x: st.x ?? 0.52, y: st.y ?? 0.3, w: st.w ?? 0.45, h: st.h ?? 0.6 };   // 처음 자리 = 오른쪽 AI 기록 위(Factory IO 화면을 가리지 않게)
})();
function cfApply() {
  const p = $("#codePane");
  CF.w = Math.max(280 / innerWidth, Math.min(0.98, CF.w)); CF.h = Math.max(160 / innerHeight, Math.min(0.96, CF.h));
  CF.x = Math.max(0, Math.min(1 - 60 / innerWidth, CF.x)); CF.y = Math.max(0, Math.min(1 - 40 / innerHeight, CF.y));
  p.style.setProperty("--cf-x", (CF.x * 100).toFixed(2) + "vw"); p.style.setProperty("--cf-y", (CF.y * 100).toFixed(2) + "vh");
  p.style.setProperty("--cf-w", (CF.w * 100).toFixed(2) + "vw"); p.style.setProperty("--cf-h", (CF.h * 100).toFixed(2) + "vh");
}
function cfSave() { lsSet("gx_code_float", JSON.stringify({ x: +CF.x.toFixed(4), y: +CF.y.toFixed(4), w: +CF.w.toFixed(4), h: +CF.h.toFixed(4) })); }
const cfOn = () => document.body.classList.contains("qa-dock");
(() => {
  const p = $("#codePane"), head = $(".code-head", p);
  cfApply();
  head.addEventListener("pointerdown", (e) => {                 // 머리를 끌어 옮기기
    if (!cfOn() || e.button !== 0 || e.target.closest("button, label, input")) return;
    e.preventDefault();
    const r = p.getBoundingClientRect(), dx = e.clientX - r.left, dy = e.clientY - r.top;
    head.setPointerCapture(e.pointerId); document.body.classList.add("fv-resizing");
    const mv = (m) => { CF.x = (m.clientX - dx) / innerWidth; CF.y = (m.clientY - dy) / innerHeight; cfApply(); };
    const up = () => { head.removeEventListener("pointermove", mv); head.removeEventListener("pointerup", up); document.body.classList.remove("fv-resizing"); cfSave(); };
    head.addEventListener("pointermove", mv); head.addEventListener("pointerup", up);
  });
  for (const d of ["n", "s", "e", "w", "ne", "nw", "se", "sw"]) {   // 크기 — 네 변·네 귀퉁이
    const h = document.createElement("div");
    h.className = `cf-rz fv-rz-${d}`; h.title = "끌어서 창 크기 바꾸기";
    p.appendChild(h);
    let s = null;
    h.addEventListener("pointerdown", (e) => {
      if (!cfOn() || e.button !== 0) return;
      e.preventDefault(); e.stopPropagation();
      const r = p.getBoundingClientRect();
      s = { x: e.clientX, y: e.clientY, l: r.left, t: r.top, w: r.width, h: r.height };
      h.setPointerCapture(e.pointerId); document.body.classList.add("fv-resizing");
    });
    h.addEventListener("pointermove", (e) => {
      if (!s) return;
      const dx = e.clientX - s.x, dy = e.clientY - s.y;
      let { l, t, w, h: hh } = s;
      if (d.includes("e")) w = Math.max(280, s.w + dx);
      if (d.includes("s")) hh = Math.max(160, s.h + dy);
      if (d.includes("w")) { w = Math.max(280, s.w - dx); l = s.l + s.w - w; }
      if (d.includes("n")) { hh = Math.max(160, s.h - dy); t = s.t + s.h - hh; }
      Object.assign(CF, { x: l / innerWidth, y: t / innerHeight, w: w / innerWidth, h: hh / innerHeight }); cfApply();
    });
    const end = () => { if (!s) return; s = null; document.body.classList.remove("fv-resizing"); cfSave(); };
    h.addEventListener("pointerup", end); h.addEventListener("pointercancel", end);
  }
  addEventListener("resize", cfApply);
  // 떠 있는 동안은 body 바로 아래로 옮긴다(래더 화면이 숨겨져 있어도 보이게), QA가 끝나면 래더 옆 제자리로
  const home = $("#codeSplit");
  const place = () => { const want = cfOn() ? document.body : home.parentElement; if (p.parentElement !== want) { if (cfOn()) document.body.appendChild(p); else home.after(p); } };
  new MutationObserver(place).observe(document.body, { attributes: true, attributeFilter: ["class"] });
  place();
})();
