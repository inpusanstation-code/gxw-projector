/* 래더 최적화(파이썬 ladopt.py) — ⑤ 완성 화면의 저장 단추 아래.
   (사용자: "지금처럼 하고 최종 저장할 때만 래더 최적화를 … 기존에 하던 건 그대로 두고, 최적화 옵션만. 최적화 버전만 따로 돌려 볼 수 있도록", "회로 설명문이나 주석은 꼭 필요함")
   일하는 래더(설계에서 만든 것 — AI·설비 설정이 고친다)는 그대로. 체크하면 저장(.gxw · CSV · 명령 목록)할 때만 동작이 같은 더 짧은 판으로 쓴다(설명문은 남는다).
   [최적화 판으로 돌려 보기] = 그 판을 PLC에 넣어 공장을 돌려 본다(장치 값·RUN·연결 그대로) ↔ [원래 판으로 돌아가기]. 편집본·설계는 안 바뀐다. */
const OPT = { info: null, busy: false };
const optOn = () => lsGet("gx_save_opt") === "1";
function optPaint() {
  let box = $("#dnOpt");
  if (!box) { box = document.createElement("div"); box.id = "dnOpt"; box.className = "dn-opt"; $(".dn-save").after(box); }
  const i = OPT.info, r = i?.result, n = (v) => (v ?? 0).toLocaleString();
  const stat = !i ? "" : i.state === "running" ? `<span class="spin"></span> 줄일 수 있는 만큼 계산하고, 같은 동작인지 시뮬레이터로 확인하는 중…`
    : i.state === "error" ? `<b class="bad-note">계산하지 못했습니다</b> ${esc(i.error)}`
      : !r.ok || !r.rules.length ? `이 래더는 같은 동작으로 줄일 곳을 찾지 못했습니다.`
        : `<b>${n(r.before)} → ${n(r.after)} 스텝</b> (논리 ${n(r.logic_before)} → ${n(r.logic_after)} · 회로 설명문 ${r.notes_after}개 유지) · 무작위 입력 ${n(r.checked)}스캔 동안 모든 장치 값이 원래 판과 같았습니다`
          + (Object.keys(r.dropped || {}).length ? ` <small>(일부 줄이기는 동작이 달라져 쓰지 않음)</small>` : "");
  const can = i?.state === "done" && r?.ok && r.rules.length;
  const html = `<label class="dn-optck"><input type="checkbox" id="dnOptOn" ${optOn() ? "checked" : ""}> <b>저장할 때 래더 최적화</b> <span>동작은 그대로, 사람이 짠 것처럼 더 짧게 — 회로 설명문·장치 주석은 그대로 둡니다. 앱에서 일하는 래더는 바뀌지 않습니다.</span></label>`
    + `<div class="dn-optstat">${stat}</div>`
    + `<div class="dn-optacts"><span class="dn-optnow ${i?.trying ? "try" : ""}">지금 PLC에서 도는 것: <b>${i?.trying ? "최적화 판" : "원래 판"}</b></span>`
    + (i?.trying ? `<button class="btn small primary" data-opttry="0">원래 판으로 돌아가기</button>` : `<button class="btn small" data-opttry="1" ${can ? "" : "disabled"} title="최적화 판을 PLC에 넣어 공장을 돌려 봅니다 — 장치 값·RUN·연결은 그대로, 편집본·설계는 안 바뀝니다">최적화 판으로 돌려 보기</button>`) + `</div>`;
  if (box.dataset.h !== html) { box.dataset.h = html; box.innerHTML = html; }
}
async function optTick() {
  const v = $("#view-done");
  if (!v || v.hidden || document.hidden || OPT.busy || !P.proj || !window.pywebview?.api?.opt_info) return;
  try { const r = await window.pywebview.api.opt_info(); if (r?.ok) { OPT.info = r; optPaint(); } } catch (e) { /* 다음에 */ }
}
setInterval(optTick, 1500);
document.addEventListener("change", (e) => { if (e.target.id === "dnOptOn") lsSet("gx_save_opt", e.target.checked ? "1" : "0"); });
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-opttry]"); if (!b || OPT.busy) return;
  OPT.busy = true; b.disabled = true;
  const r = await api("opt_try", b.dataset.opttry === "1");
  OPT.busy = false;
  if (!r?.ok) { if (r?.error) toast(r.error, true, 7000); return; }
  toast(r.trying ? "최적화 판을 PLC에 넣었습니다 — 공장이 그대로 도는지 보세요. [원래 판으로 돌아가기]로 되돌립니다" : "원래 판으로 돌아왔습니다", false, 7000);
  if (typeof fixRefresh === "function") await fixRefresh();
  optTick();
});
