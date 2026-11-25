/* 배치도 찾기(사용자: "배치도에서 ctrl f로 장비나 센서, 설비의 이름으로 검색해서 이동·선택할 수 있게").
   Factory IO 화면 창(배치도)을 마지막으로 누르거나 그 위에 마우스가 있으면 Ctrl+F가 여기로(app.js ctrlF → mapFindWants).
   찾는 곳: 구역 이름 · 태그 이름 · 개체 이름 · 장치(X25 …) · 종류(prefab, 한글 별칭: 센서·컨베이어·푸셔 …). 낱말이 여럿이면 모두 들어 있는 것만.
   결과 목록(이름 · 종류 · 장치) — ↑↓ 고르기(배치도가 따라감) · Enter 다음 · Shift+Enter 이전 · 누르면 그 설비 · Esc 닫기. 맞는 설비는 배치도에 노란 테(.part.found). */
const MF = { hits: [], cur: -1, over: false };
const MF_KO = { 센서: "sensor", 컨베이어: "conveyor", 벨트: "belt", 롤러: "roller", 푸셔: "pusher", 분류기: "sorter", 턴테이블: "turntable", 엘리베이터: "elevator", 리프트: "elevator",
  크레인: "crane", 집게: "pick", 로봇: "pick", 가공기: "machining", 비전: "vision", 저울: "scale", 멈춤: "stop", 이미터: "emitter", 리무버: "remover", 위치: "position", 버튼: "button", 표시등: "light" };
function mapFindWants() {
  const w = $("#fioView");
  return !!(w && !w.hidden && FVMAP.L && (lastPane === "map" || MF.over || document.activeElement?.closest?.("#fioView")));
}
function mfHay(p) {
  const tags = p.tags || [];
  return [p.group, ...(p.names || []), p.prefab, ...tags.map((t) => t.name), ...tags.map((t) => t.device)].filter(Boolean).join(" \u0001 ").toLowerCase();
}
function mfLabel(p) { const t = p.tags?.[0]?.name || ""; return (p.group || (t.includes(" | ") ? t.split(" | ")[0] : t) || p.names?.[0] || p.prefab || "설비"); }
function mfSearch(q) {
  const words = q.trim().toLowerCase().split(/\s+/).filter(Boolean).map((w) => MF_KO[w] || w);
  if (!words.length) return [];
  const out = [];
  (FVMAP.L?.parts || []).forEach((p, i) => {
    const hay = mfHay(p); if (!words.every((w) => hay.includes(w))) return;
    const lab = mfLabel(p).toLowerCase(), all = words.join(" ");
    const devHit = (p.tags || []).some((t) => (t.device || "").toLowerCase() === all);
    const score = devHit || lab === all ? 0 : lab.startsWith(all) ? 1 : lab.includes(all) ? 2 : (p.tags || []).some((t) => (t.name || "").toLowerCase().includes(all)) ? 3 : 4;
    out.push([score, (p.tags || []).length ? 0 : 1, i]);
  });
  return out.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]).slice(0, 60).map((x) => x[2]);
}
function mfBox() {
  let b = $("#mapFind");
  if (b) return b;
  b = document.createElement("div"); b.id = "mapFind"; b.className = "map-find";
  b.innerHTML = `<div class="mf-row"><input id="mfInput" placeholder="장비·센서·설비 이름 · 장치(X25) · 종류(센서·컨베이어…)" autocomplete="off" spellcheck="false"><span id="mfCount" class="mf-count"></span>`
    + `<button data-mfstep="-1" title="이전 (Shift+Enter)">↑</button><button data-mfstep="1" title="다음 (Enter)">↓</button><button data-mfclose title="닫기 (Esc)">✕</button></div><div id="mfList" class="mf-list"></div>`;
  const host = $("#fvMap")?.parentElement || document.body;   // #fvMap은 svg라 그 부모(배치도 칸) 위에 띄운다
  if (host !== document.body && getComputedStyle(host).position === "static") host.style.position = "relative";
  host.appendChild(b);
  const inp = $("#mfInput", b);
  inp.addEventListener("input", () => { MF.hits = mfSearch(inp.value); MF.cur = MF.hits.length ? 0 : -1; MF.fresh = true; mfPaint(); if (MF.cur >= 0) mfGo(false); });
  inp.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); mapFindClose(); return; }
    if (e.key === "Enter") {                                   // 처음 Enter = 보이는 결과를 고른다, 그다음부터 다음 결과
      e.preventDefault();
      if (MF.fresh && !e.shiftKey && MF.cur >= 0) { MF.fresh = false; mfGo(true); mfPaint(); } else { MF.fresh = false; mfStep(e.shiftKey ? -1 : 1, true); }
      return;
    }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); MF.fresh = true; mfStep(e.key === "ArrowDown" ? 1 : -1, false); }
  });
  b.addEventListener("click", (e) => {
    const s = e.target.closest("[data-mfstep]"); if (s) { mfStep(+s.dataset.mfstep, true); return; }
    if (e.target.closest("[data-mfclose]")) { mapFindClose(); return; }
    const r = e.target.closest("[data-mfi]"); if (r) { MF.cur = +r.dataset.mfi; mfGo(true); mfPaint(); }
  });
  return b;
}
function mfStep(d, open) {
  if (!MF.hits.length) return;
  MF.cur = MF.cur < 0 ? 0 : (MF.cur + d + MF.hits.length) % MF.hits.length;
  mfGo(open); mfPaint();
}
function mfGo(open) {                                         // 고른 결과로 배치도를 옮기고 고른다(open = 그 설비의 입출력 띠 · 카메라도 — 사용자가 누른 것과 같게)
  const i = MF.hits[MF.cur]; if (i == null || !FVMAP.L) return;
  FVMAP.select(i, true);
  if (open && typeof fvPart === "function") { fvPart(i); FVMAP.select(i, true); }
}
function mfPaint() {
  const b = mfBox(), P = FVMAP.L?.parts || [];
  $("#mfCount", b).textContent = $("#mfInput", b).value.trim() ? (MF.hits.length ? `${MF.cur + 1}/${MF.hits.length}${MF.hits.length >= 60 ? "+" : ""}` : "없음") : "";
  $("#mfList", b).innerHTML = MF.hits.slice(0, 60).map((i, n) => {
    const p = P[i]; if (!p) return "";
    const tags = (p.tags || []).filter((t) => t.device).slice(0, 4).map((t) => `<span class="mf-dev"><b>${esc(t.device)}</b> ${esc((t.name || "").split(" | ").pop())}</span>`).join("");
    return `<div class="mf-hit${n === MF.cur ? " on" : ""}" data-mfi="${n}"><b>${esc(mfLabel(p))}</b> <small>${esc(p.prefab || "")}</small>${tags ? `<div class="mf-devs">${tags}</div>` : ""}</div>`;
  }).join("");
  $(".mf-hit.on", b)?.scrollIntoView({ block: "nearest" });
  const set = new Set(MF.hits);
  $$("#fvMap .part").forEach((el) => el.classList.toggle("found", set.has(+el.dataset.part)));
}
function mapFindOpen() {
  const b = mfBox(); b.hidden = false;
  const inp = $("#mfInput", b); inp.focus(); inp.select();
  if (inp.value.trim()) { MF.hits = mfSearch(inp.value); if (MF.cur >= MF.hits.length) MF.cur = MF.hits.length - 1; mfPaint(); }
  return true;
}
function mapFindClose() {
  const b = $("#mapFind"); if (b) b.hidden = true;
  $$("#fvMap .part.found").forEach((el) => el.classList.remove("found"));
  return true;
}
document.addEventListener("mousedown", (e) => { if (e.target.closest("#fioView")) lastPane = "map"; }, true);
document.addEventListener("mouseover", (e) => { MF.over = !!e.target.closest?.("#fioView"); }, true);
setInterval(() => { const b = $("#mapFind"); if (b && !b.hidden && MF.hits.length && !$("#fvMap .part.found")) mfPaint(); }, 1500);   // 배치도가 다시 그려지면 노란 테를 다시
