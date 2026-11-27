/* QA 배치도 — 공정 흐름 선 켜고 끄기 · 설비를 끌어 옮겨 흐름 바꾸기.
   (사용자: "qa 때 배치도에서 공정 흐름도 볼 수 있게 흐름을 켰다 껐다 … qa 도중에 유저가 직접 위치 보정을 통해 설비, 센서 등의 위치를 바꿔서 공정 흐름을 바꿀 수 있도록.
    그렇게 바뀐 공정에 맞춰서 래더, 코드도 AI가 알아서 바꿔서 바뀐 공정 흐름을 알아서 완성")
   흐름: [흐름 보기] `[data-mapflow]`(gx_map_flow) → Api.flow_lines(설계의 줄마다 지나가는 설비 번호) → LayoutMap.setFlow — 설비를 옮기면 선도 따라간다.
   옮기기: [설비 옮기기] `[data-mapmove]` → FVMAP.moveMode — 설비·센서를 끌면 1/8 m 칸에 맞춰 옮기고(두 번 누르면 90° 돌리기), 배치도 아래 #mvBar에 옮긴 목록.
     [적용하고 AI에게 맡기기] = Api.layout_move_apply(장면 파일에 넣음 · 백업) → Factory IO 새로 고침(열리는지 확인 — QA.installed) → 끝나면 그 변화와 '바뀐 흐름에 맞춰 다시 완성하라'를 AI에게(qaAgentAsk).
     [되돌리기] = 배치도만 원래대로(아직 장면 파일은 안 건드렸다). Factory IO 쪽에서 손으로 옮기는 [직접 위치 보정](items.js)은 그대로 있다. */
/* 고장 대체 공정의 줄(이름이 "고장 대체 · " — failover.py)은 평소 흐름과 따로 본다(사용자: "추가된 대체 라인과 과정들도 별도로 볼수 있도록 흐름도, 배치도에도"):
   MV.fo = "hide"(기본 — 배치도에 안 그림) | "only"(대체 길만) | "all"(같이). 목록에는 늘 따로 묶어 보이고, 고른 줄은 어느 쪽이든 그린다. 배치도에는 점선. */
const MV = { fo: lsGet("gx_flow_fo") || "hide", kind: lsGet("gx_flow_kind") || "mat", flow: lsGet("gx_map_flow") === "1", on: false, moves: {}, after: null, lines: null, sel: null, edit: null };   // sel = 고른 줄(line) · edit = {line, parts[], at(끼울 자리), add}
const mvSnap = (v) => Math.round(v * 8) / 8;
const mvName = (p) => p.tags[0]?.name || p.names?.[0] || p.group || p.prefab || "설비";      // 태그 이름째로("IN | At end") — 구역 이름만으로는 어느 설비인지 모른다
/* 흐름 띠 #mvFlowBar(배치도 아래): 줄마다 칩 — 누르면 그 줄만 굵게(나머지는 흐리게), 다시 누르면 전체.
   (사용자: "흐름이 너무 난잡한데 좀 정리해서 볼 수 있도록 … 특정 흐름을 선택해서 유저가 흐름 자체를 편집")
   고른 줄의 [흐름 고치기] = 부품이 타고 갈 설비의 차례를 고친다: 차례 칩(◀ ▶ 로 차례 바꾸기 · ✕ 빼기) · [＋ 설비 넣기]를 켜고 배치도의 설비를 누르면 고른 칩 뒤에 들어간다.
   [적용하고 AI에게 맡기기] = Api.flow_edit_apply(설계의 ui.flows에 적어 둠) → AI가 그 줄의 단계를 새 차례대로 다시 짜고 돌려 확인한다. [자동 차례로] = 고친 것을 지움. */
async function mvFlowLoad(force) {
  // 재료 흐름(matflow.js — 기본): Emitter의 재료마다 · 래더 줄(예전): 설계의 줄마다. 사이드바 머리의 [재료 | 래더 줄]로 바꾼다(gx_flow_kind)
  if (typeof matState === "function") { const s = matState(FVMAP); s.on = MV.flow && MV.kind === "mat"; if (!s.on) matPaint(FVMAP); }
  if (MV.flow && MV.kind === "mat") {
    if (FVMAP.L) FVMAP.setFlow(null); await matLoad(FVMAP, force);
    if (!MV.lines) { try { const r = await window.pywebview.api.flow_lines(); MV.lines = r?.ok ? r.lines : null; } catch (e) { /* 대체 공정 단추만 안 보인다 */ } }
    mvFlowBar(); return;
  }
  if (!MV.flow) { if (FVMAP.L) FVMAP.setFlow(null); mvFlowBar(); return; }
  if (!MV.lines || force) { let r = null; try { r = await window.pywebview.api.flow_lines(); } catch (e) { /* 다음에 */ } MV.lines = r?.ok ? r.lines : null; if (r && !r.ok && force) toast(r.error || "흐름을 읽지 못했습니다", true, 5000); }
  mvFlowDraw();
}
function mvFlowDraw() {
  if (!FVMAP.L) return;
  if (MV.kind === "mat") { FVMAP.setFlow(null); if (typeof matPaint === "function") matPaint(FVMAP); mvFlowBar(); return; }
  const lines = (MV.lines || []).map((l) => (MV.edit && MV.edit.line === l.line ? { ...l, parts: MV.edit.parts } : l));
  const shown = lines.filter((l) => l.line === MV.sel || (MV.fo === "all" ? true : MV.fo === "only" ? l.failover : !l.failover));
  FVMAP.setFlow(MV.flow ? shown : null, MV.sel, !!MV.edit);
  mvFlowBar();
}
/* 흐름 목록 = 배치도 왼쪽 사이드바(사용자: "흐름 부분은 배치도 label에서 왼쪽 사이드바 형식으로 나열되게") — 오른쪽의 아이템 목록과 짝.
   줄마다 한 줄(색 · 이름 전체 · ✎ 직접 고친 차례), 고른 줄은 그 자리에서 펼쳐 타고 가는 차례 + [이 흐름 고치기]. ◀/▶로 접기(gx_flow_side). */
function mvFlowRows(body) {                                    // 평소 줄 → '고장 대체 공정' 묶음(따로) — 고른 줄은 그 자리에서 펼친다
  const row = (l) => `<button class="fs-row f${l.line % 6}${l.failover ? " fo" : ""}${MV.sel === l.line ? " on" : ""}" data-flsel="${l.line}" title="${esc(l.name)} — 누르면 이 흐름만 봅니다(다시 누르면 전체) · 우클릭 = QA 입력칸에 이 흐름을 넣기${l.user ? " · 직접 고친 차례" : ""}"><i></i><span>${esc(l.failover ? l.name.replace(/^고장 대체 · /, "") : l.name)}${l.user ? " ✎" : ""}</span></button>`
    + (MV.sel === l.line && body ? `<div class="fs-open">${body}</div>` : "");
  const fo = MV.lines.filter((l) => l.failover), nm = MV.lines.filter((l) => !l.failover);
  const lab = { hide: "배치도에 안 그림", only: "대체 길만 그림", all: "평소 길과 같이 그림" }[MV.fo] || "";
  return nm.map(row).join("") + (fo.length ? `<div class="fs-sec"><b>고장 대체 공정 ${fo.length}줄</b><button class="fs-fo ${MV.fo}" data-flfo title="고장 났을 때만 도는 줄 — 누를 때마다: 배치도에 안 그림 → 대체 길만 → 평소 길과 같이">${lab}</button></div>` + fo.map(row).join("") : "");
}function mvFlowBar() {
  let bar = $("#mvFlowBar");
  const row = $("#fvMap").closest(".fv-maprow");
  if (!bar) { bar = document.createElement("div"); bar.id = "mvFlowBar"; bar.className = "mv-flowside view-scroll"; if (row) row.prepend(bar); else $("#fvMap").after(bar); }
  else if (row && bar.parentElement !== row) row.prepend(bar);
  const fold = lsGet("gx_flow_side") === "0";
  const kindSw = `<span class="mf-kind"><button class="${MV.kind === "mat" ? "on" : ""}" data-flkind="mat" title="Emitter가 내는 재료마다 길을 그립니다 — 결합·싣기·분류·적재를 고르고 선을 그어 잇습니다">재료</button><button class="${MV.kind === "mat" ? "" : "on"}" data-flkind="line" title="공정 설계(래더)의 줄마다 타고 가는 설비 — 줄의 차례를 고칩니다">래더 줄</button></span>`
    + (MV.kind === "mat" && (MV.lines || []).some((l) => l.failover) ? `<button class="fs-fo only" data-flfojump title="고장 났을 때만 도는 대체 공정의 길을 배치도에 따로 봅니다(래더 줄 보기로 바뀝니다)">고장 대체 길</button>` : "");
  if (MV.kind === "mat") {
    bar.hidden = !MV.flow;
    if (bar.hidden) return;
    bar.classList.toggle("folded", fold);
    const s = matState(FVMAP);
    const html = fold ? `<button class="fs-fold" data-flfold title="흐름 목록 펼치기">▶</button><div class="fs-dots">${(s.data?.materials || []).filter((m) => m.branch_of == null).map((m) => `<button class="fs-dot mc${m.color}${s.sel === m.id ? " on" : ""}" data-mfsel="${esc(m.id)}" title="${esc(matLabel(m))}"><i></i></button>`).join("")}</div>`
      : matPanelHTML(FVMAP, `<div class="fs-head"><button class="fs-all${s.sel == null ? " on" : ""}" data-mfsel="" title="모든 재료를 같이 봅니다">재료 ${s.data?.materials.length ?? ""}</button>${kindSw}<button class="fs-fold" data-flfold title="흐름 목록 접기">◀</button></div>`);
    if (bar.dataset.h !== html) { const st = $(".fs-list", bar)?.scrollTop || 0; bar.dataset.h = html; bar.innerHTML = html; const l = $(".fs-list", bar); if (l) l.scrollTop = st; }
    return;
  }
  bar.hidden = !MV.flow || !MV.lines?.length;
  if (bar.hidden) return;
  bar.classList.toggle("folded", fold);
  if (fold) {
    const html = `<button class="fs-fold" data-flfold title="흐름 목록 펼치기">▶</button><div class="fs-dots">${MV.lines.map((l) => `<button class="fs-dot f${l.line % 6}${MV.sel === l.line ? " on" : ""}" data-flsel="${l.line}" title="${esc(l.name)}"><i></i></button>`).join("")}</div>`;
    if (bar.dataset.h !== html) { bar.dataset.h = html; bar.innerHTML = html; }
    return;
  }
  const P = FVMAP.L?.parts || [], nm = (i) => esc(((P[i]?.tags[0]?.name || P[i]?.prefab || "?").split(" | ")[0]));
  const cur = MV.lines.find((l) => l.line === MV.sel);
  let body = "";
  if (cur && !MV.edit) body = `<div class="fs-path">${cur.parts.map((i) => `<span>${nm(i)}</span>`).join(`<i>→</i>`)}</div><div class="fs-acts">`
    + (cur.user ? `<button class="btn small" data-flauto title="직접 고친 차례를 지우고 설계에서 자동으로 잡은 차례로 되돌립니다">자동 차례로</button>` : "")
    + `<button class="btn small primary" data-fledit>이 흐름 고치기</button></div>`;
  if (cur && MV.edit && typeof feRender === "function") {      // 자세한 편집은 떠 있는 창(flowedit.js) — 목록에는 안내만
    body = `<div class="fs-hint">흐름 고치는 중 — 편집 창에서 차례를 고칩니다${MV.edit.add ? " · <b>배치도에서 넣을 설비를 누르세요</b>" : ""}</div><div class="fs-acts"><button class="btn small" data-feshow>편집 창 보기</button></div>`;
  }
  if (cur && (!MV.edit || typeof feRender === "function")) {
    const rows = mvFlowRows(body);
    const html = `<div class="fs-head"><button class="fs-all${MV.sel == null ? " on" : ""}" data-flsel="all" title="모든 흐름을 같이 봅니다">흐름 ${MV.lines.length}줄</button>${kindSw}<button class="fs-fold" data-flfold title="흐름 목록 접기">◀</button></div><div class="fs-list">${rows}</div>`;
    if (bar.dataset.h !== html) { const st = $(".fs-list", bar)?.scrollTop || 0; bar.dataset.h = html; bar.innerHTML = html; const l = $(".fs-list", bar); if (l) l.scrollTop = st; }
    if (bar._sel !== MV.sel) { bar._sel = MV.sel; $(".fs-open", bar)?.scrollIntoView({ block: "nearest" }); $(".fs-row.on", bar)?.scrollIntoView({ block: "nearest" }); }     // 고른 흐름이 보이게(펼친 칸까지)
    return;
  }
  if (!cur) {
    bar._sel = null;
    const rows = mvFlowRows("");
    const html = `<div class="fs-head"><button class="fs-all on" data-flsel="all">흐름 ${MV.lines.length}줄</button>${kindSw}<button class="fs-fold" data-flfold title="흐름 목록 접기">◀</button></div><div class="fs-list">${rows}</div>`;
    if (bar.dataset.h !== html) { const st = $(".fs-list", bar)?.scrollTop || 0; bar.dataset.h = html; bar.innerHTML = html; const l = $(".fs-list", bar); if (l) l.scrollTop = st; }
    return;
  }
  const chips = MV.lines.map((l) => `<button class="fl-chip f${l.line % 6}${MV.sel === l.line ? " on" : ""}" data-flsel="${l.line}"><i></i>${esc(l.name)}</button>`).join("");
  if (cur && MV.edit) {
    const e = MV.edit;
    body = `<div class="fl-row"><b>${esc(cur.name)} — 흐름 고치는 중</b><span class="fl-hint">부품이 타고 갈 설비의 차례입니다. 칩을 눌러 고르고 ◀ ▶ 로 차례를 바꾸거나 ✕로 뺍니다.${e.add ? " <b>배치도에서 넣을 설비를 누르세요</b> — 고른 칩 뒤에 들어갑니다." : ""}</span></div>`
      + `<div class="fl-seq">` + e.parts.map((i, n) => `<span class="fl-way${e.at === n ? " on" : ""}" data-flway="${n}"><em>${n + 1}</em>${nm(i)}`
        + (e.at === n ? `<button data-flmv="-1" title="앞으로" ${n ? "" : "disabled"}>◀</button><button data-flmv="1" title="뒤로" ${n < e.parts.length - 1 ? "" : "disabled"}>▶</button><button data-fldel title="이 흐름에서 빼기">✕</button>` : "") + `</span>`).join(`<span class="fl-arr">→</span>`) + `</div>`
      + `<div class="fl-row"><button class="btn small${e.add ? " primary" : ""}" data-fladd>${e.add ? "넣기 끝" : "＋ 설비 넣기"}</button><span class="grow"></span><button class="btn small" data-flcancel>그만두기</button>`
      + `<button class="btn small primary" data-flapply ${e.parts.length >= 2 ? "" : "disabled"} title="이 차례를 설계에 적어 두고, AI가 이 줄의 단계·래더를 새 차례대로 다시 짜서 돌려 확인합니다">적용하고 AI에게 맡기기</button></div>`;
  }
  const html = `<div class="fl-chips"><button class="fl-chip all${MV.sel == null ? " on" : ""}" data-flsel="all">전체 ${MV.lines.length}줄</button>${chips}</div>${body}`;
  if (bar.dataset.h !== html) { bar.dataset.h = html; bar.innerHTML = html; }
}
function mvFlowPick(i) {                                       // 배치도에서 설비를 눌렀다 — 흐름에 넣는 중이면 고른 칩 뒤에 넣는다(true = 여기서 받았다)
  const e = MV.edit; if (!e || !e.add || MV.on) return false;
  const P = FVMAP.L?.parts || [], p = P[i]; if (!p) return true;
  let c = i;
  if (p.kind !== "conveyor" && !/Turntable|Sorter|Transfer|Elevator|MachiningCenter|Crane|Pusher|PickNPlace|Palletizer/i.test(p.prefab)) {     // 센서·작은 설비를 눌렀으면 그것이 놓인 컨베이어로
    let best = null;
    P.forEach((q) => { if (q.kind !== "conveyor") return; const dx = p.x - q.x, dz = p.z - q.z, h = (q.len || 0) / 2, al = Math.max(-h, Math.min(h, dx * q.fx + dz * q.fz)), d = Math.hypot(dx - al * q.fx, dz - al * q.fz); if (d <= 1.1 && (!best || d < best[0])) best = [d, q.i]; });
    if (!best) { toast("컨베이어·턴테이블·분류기처럼 부품이 타는 설비를 누르세요", true, 4000); return true; }
    c = best[1];
  }
  if (e.parts.includes(c)) { e.at = e.parts.indexOf(c); mvFlowDraw(); return true; }
  const at = e.at == null ? e.parts.length : e.at + 1;
  e.parts.splice(at, 0, c); e.at = at; mvFlowDraw();
  return true;
}
async function mvFlowApply(auto) {
  const e = MV.edit, line = auto ? MV.sel : e.line, P = FVMAP.L?.parts || [];
  const keys = auto ? [] : e.parts.map((i) => P[i]?.key).filter(Boolean);
  if (!auto && keys.length !== e.parts.length) { toast("장면 파일에서 찾을 수 없는 설비가 들어 있습니다", true, 5000); return; }
  if (!auto && typeof AGENT !== "undefined" && AGENT.on) { toast("AI가 일하는 중입니다 — 끝난 뒤에 적용하세요", true, 5000); return; }
  const feNote = auto ? "" : ($("#feNote")?.value || "").trim();          // 편집 창의 '덧붙일 말' → 없으면 입력칸
  const note = auto ? "" : feNote || $("#tutorInput").value.trim();
  const r = await api("flow_edit_apply", line, keys, note);
  if (!r?.ok) { if (r?.error) alert(r.error); return; }
  if (note && !feNote) { $("#tutorInput").value = ""; if (typeof syncClear === "function") syncClear($("#tutorInput")); }
  MV.edit = null; await mvFlowLoad(true);
  if (r.text && typeof qaAgentAsk === "function") qaAgentAsk(r.text, r.shown + (note ? ` — ${note}` : "")); else toast(r.shown, false, 5000);
}
document.addEventListener("click", (ev) => {
  const bar = ev.target.closest("#mvFlowBar"); if (!bar) return;
  const kb = ev.target.closest("[data-flkind]");
  if (kb) { if (MV.edit && !confirm("고치던 흐름을 버릴까요?")) return; MV.edit = null; MV.kind = kb.dataset.flkind; lsSet("gx_flow_kind", MV.kind); bar.dataset.h = ""; mvFlowLoad(true); return; }
  if (ev.target.closest("[data-flfold]")) { lsSet("gx_flow_side", lsGet("gx_flow_side") === "0" ? "1" : "0"); mvFlowBar(); if (typeof qaDockFit === "function") qaDockFit(); return; }
  if (ev.target.closest("[data-flfojump]")) { MV.kind = "line"; lsSet("gx_flow_kind", "line"); MV.fo = "only"; lsSet("gx_flow_fo", "only"); MV.sel = null; bar.dataset.h = ""; mvFlowLoad(true); return; }
  if (ev.target.closest("[data-flfo]")) { MV.fo = { hide: "only", only: "all", all: "hide" }[MV.fo] || "hide"; lsSet("gx_flow_fo", MV.fo); mvFlowDraw(); return; }
  const s = ev.target.closest("[data-flsel]");
  if (s) { if (MV.edit && !confirm("고치던 흐름을 버릴까요?")) return; MV.edit = null; const v = s.dataset.flsel === "all" ? null : +s.dataset.flsel; MV.sel = MV.sel === v ? null : v; mvFlowDraw(); return; }
  const e = MV.edit;
  if (ev.target.closest("[data-feshow]")) { const w = $("#flowEd"); if (w) { w.hidden = false; w.style.zIndex = 60; } return; }
  if (ev.target.closest("[data-fledit]")) { const l = MV.lines.find((x) => x.line === MV.sel); if (l) { MV.edit = { line: l.line, parts: [...l.parts], at: l.parts.length - 1, add: false }; mvFlowDraw(); } return; }
  if (ev.target.closest("[data-flauto]")) { if (confirm("직접 고친 차례를 지우고 자동으로 잡은 차례로 되돌릴까요? (래더는 바뀌지 않습니다)")) mvFlowApply(true); return; }
  if (!e) return;
  const mvb = ev.target.closest("[data-flmv]");
  if (mvb) { const k = e.at + +mvb.dataset.flmv; if (k >= 0 && k < e.parts.length) { [e.parts[e.at], e.parts[k]] = [e.parts[k], e.parts[e.at]]; e.at = k; mvFlowDraw(); } return; }
  if (ev.target.closest("[data-fldel]")) { e.parts.splice(e.at, 1); e.at = Math.min(e.at, e.parts.length - 1); mvFlowDraw(); return; }
  const w = ev.target.closest("[data-flway]"); if (w) { e.at = +w.dataset.flway; mvFlowDraw(); if (FVMAP.L) FVMAP.select(e.parts[e.at], true); return; }
  if (ev.target.closest("[data-fladd]")) { e.add = !e.add; mvFlowDraw(); return; }
  if (ev.target.closest("[data-flcancel]")) { MV.edit = null; mvFlowDraw(); return; }
  if (ev.target.closest("[data-flapply]")) mvFlowApply(false);
});
function mvButtons() {
  $$("[data-mapflow]").forEach((b) => { b.textContent = "흐름"; b.classList.toggle("on", MV.flow); });        // 켜짐은 색으로(글은 그대로 — 단추가 무엇인지 늘 같게)
  $$("[data-mapmove]").forEach((b) => { b.textContent = MV.on ? "옮기기 끝" : "설비 옮기기"; b.classList.toggle("on", MV.on); });
  $("#fvMap")?.classList.toggle("moving", MV.on);
}
function mvPaint() {
  let bar = $("#mvBar");
  if (!bar) { bar = document.createElement("div"); bar.id = "mvBar"; bar.className = "mv-bar"; ($("#fvMap").closest(".fv-maprow") || $("#fvMap")).after(bar); }
  const list = Object.values(MV.moves);
  bar.hidden = !MV.on && !list.length;
  if (bar.hidden) return;
  const P = FVMAP.L?.parts || [];
  bar.innerHTML = `<b>설비 옮기기</b> ` + (list.length ? `<span class="mv-list">` + list.map((m) => { const p = P[m.i]; const dx = p.x - m.ox, dz = p.z - m.oz;
      return `<span class="mv-chip" data-mvgo="${m.i}" title="누르면 배치도가 이 설비로">${esc(m.name)} ${dx || dz ? `<small>x ${dx >= 0 ? "+" : ""}${dx.toFixed(3).replace(/0+$/, "").replace(/\.$/, "")} · z ${dz >= 0 ? "+" : ""}${dz.toFixed(3).replace(/0+$/, "").replace(/\.$/, "")} m</small>` : ""}${m.turned ? ` <small>돌림</small>` : ""}<button data-mvundo="${m.i}" title="이 설비만 제자리로">✕</button></span>`; }).join("") + `</span>`
      + `<span class="grow"></span><button class="btn small" data-mvreset>모두 되돌리기</button><button class="btn small primary" data-mvapply title="장면 파일에 넣고 Factory IO를 다시 연 뒤, AI가 바뀐 흐름에 맞춰 래더까지 다시 완성합니다">적용하고 AI에게 맡기기 (${list.length})</button>`
    : `<span class="mv-hint">설비·센서를 끌어 옮기세요(1/8 m 칸에 맞춰집니다) · 두 번 누르면 90° 돌리기 · 왜 옮기는지 아래 입력칸에 적어 두면 AI에게 같이 갑니다</span>`);
}
function mvRedraw() { const vb = FVMAP.vb; FVMAP.render(); FVMAP.vb = vb; FVMAP.view(); mvPaint(); mvFlowDraw(); if (typeof qaItemsPaint === "function") { /* 아이템 점은 다음 상태 때 다시 그려진다 */ } }
function mvTouch(i) {
  const p = FVMAP.L.parts[i];
  return MV.moves[i] ||= { i, key: p.key, name: mvName(p), ox: p.x, oz: p.z, ofx: p.fx, ofz: p.fz, turned: false };
}
function mvSettle(i) { const m = MV.moves[i], p = FVMAP.L.parts[i]; if (m && p.x === m.ox && p.z === m.oz && p.fx === m.ofx && p.fz === m.ofz) delete MV.moves[i]; else if (m) m.turned = p.fx !== m.ofx || p.fz !== m.ofz; }
function mvMoved(i, x, z) {                                   // 배치도에서 설비를 끌어 놓았다(LayoutMap의 cb.onPartMove)
  if (!MV.on || !FVMAP.L?.parts[i]) return;
  const p = FVMAP.L.parts[i];
  if (!p.key) { toast("이 설비는 장면 파일에서 찾을 수 없어 옮기지 못합니다", true, 4000); mvRedraw(); return; }
  mvTouch(i); p.x = mvSnap(x); p.z = mvSnap(z); mvSettle(i); mvRedraw();
}
function mvTurn(i) {                                          // 90° 돌리기: Forward (fx, fz) → (fz, −fx)
  const p = FVMAP.L?.parts[i]; if (!MV.on || !p?.key) return;
  mvTouch(i); [p.fx, p.fz] = [p.fz, -p.fx]; mvSettle(i); mvRedraw();
}
function mvUndo(i) { const m = MV.moves[i], p = FVMAP.L?.parts[i]; if (!m || !p) return; p.x = m.ox; p.z = m.oz; p.fx = m.ofx; p.fz = m.ofz; delete MV.moves[i]; mvRedraw(); }
function mvMode(on) {
  if (on && !FVMAP.L) { toast("배치도를 먼저 여세요(Factory IO 화면 창의 [배치도])", true, 4000); return; }
  if (on && typeof AGENT !== "undefined" && AGENT.on) { toast("AI가 일하는 중입니다 — 끝난 뒤나 [멈추기] 뒤에 옮기세요", true, 5000); return; }
  MV.on = on; FVMAP.moveMode = on; mvButtons(); mvPaint();
}
async function mvApply() {
  const list = Object.values(MV.moves), P = FVMAP.L?.parts || []; if (!list.length) return;
  if (!confirm(`설비 ${list.length}대를 옮긴 자리를 장면 파일에 넣습니다(원본은 백업).\nFactory IO를 닫고 장면을 다시 엽니다 — Factory IO에서 저장하지 않은 것은 사라집니다.\n다시 열리면 AI가 바뀐 흐름에 맞춰 설계·래더를 다시 완성합니다. 계속할까요?`)) return;
  const moves = list.map((m) => { const p = P[m.i], o = { key: m.key }; if (p.x !== m.ox || p.z !== m.oz) { o.x = p.x; o.z = p.z; } if (m.turned) o.forward = [Math.round(p.fx), Math.round(p.fz)]; return o; });
  const note = $("#tutorInput").value.trim();
  const r = await api("layout_move_apply", moves, note);
  if (!r?.ok) { if (r?.error) alert(r.error); return; }
  if (note) { $("#tutorInput").value = ""; if (typeof syncClear === "function") syncClear($("#tutorInput")); }
  MV.moves = {}; mvMode(false); MV.lines = null;
  const shown = `배치도에서 설비 ${r.changes.length}대를 옮겼습니다 — ` + r.changes.slice(0, 5).map((c) => `${c.name}(${c.text})`).join(" / ") + (r.changes.length > 5 ? " …" : "") + (note ? ` — ${note}` : "");
  MV.after = { text: r.text, shown, path: r.path };
  if (typeof qaAgentLine === "function") qaAgentLine("info", `옮긴 자리를 장면에 넣었습니다(${r.n}대) — Factory IO를 다시 엽니다. 열리면 AI가 바뀐 흐름에 맞춰 다시 완성합니다`);
  lsSet("gx_fr_ok", "1");
  if (typeof QA !== "undefined") QA.installed = { path: r.path, backup: r.backup };        // 못 열면 백업으로 되돌린다(installAfterRefresh)
  await fioRefresh(true, false, r.path);
}
async function mvAfterRefresh(v) {                             // 새로 고침이 끝났다 → 열렸으면 AI에게
  const a = MV.after; if (!a || v?.state === "running") return;
  MV.after = null;
  let chk = null; try { chk = await window.pywebview.api.scene_open_check(a.path, null); } catch (e) { /* 모르면 그냥 간다 */ }
  if (chk?.failed) { if (typeof qaAgentLine === "function") qaAgentLine("error", "Factory IO가 옮긴 장면을 열지 못했습니다 — 백업으로 되돌렸습니다. AI에게 맡기지 않았습니다"); return; }
  if (typeof fvMapToggle === "function" && FVMAP.L) { try { await fvMapToggle(true, true); } catch (e) { /* 넘어감 */ } }
  mvFlowLoad(true);
  if (typeof qaAgentAsk === "function") qaAgentAsk(a.text, a.shown);
}
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-mapflow]")) { MV.flow = !MV.flow; lsSet("gx_map_flow", MV.flow ? "1" : "0"); mvButtons(); mvFlowLoad(true); return; }
  if (e.target.closest("[data-mapmove]")) { mvMode(!MV.on); return; }
  if (e.target.closest("[data-mvapply]")) { mvApply(); return; }
  if (e.target.closest("[data-mvreset]")) { Object.keys(MV.moves).forEach((i) => mvUndo(+i)); return; }
  const u = e.target.closest("[data-mvundo]"); if (u) { mvUndo(+u.dataset.mvundo); return; }
  const g = e.target.closest("[data-mvgo]"); if (g && FVMAP.L) FVMAP.select(+g.dataset.mvgo, true);
});
$("#fvMap")?.addEventListener("dblclick", (e) => { const el = MV.on && e.target.closest?.(".part[data-part]"); if (el) { e.preventDefault(); e.stopPropagation(); mvTurn(+el.dataset.part); } }, true);
setInterval(() => {                                           // 배치도가 새로 그려지면(장면을 다시 읽음) 흐름 선을 다시 입힌다 · 옮기던 것이 있으면 그 자리도
  if (!FVMAP.L || $("#fioView")?.hidden) return;
  if (MV.flow && MV.kind === "mat") { const ms = typeof matState === "function" && matState(FVMAP); if (ms && (!ms.on || !ms.data)) mvFlowLoad(true); }      // 앱을 다시 켜거나 화면을 다시 읽은 뒤에도 재료 흐름이 저절로 켜지게
  else if (MV.flow && !$("#fvMap .flow")?.firstChild) mvFlowLoad(!MV.lines);
  else if (MV.flow && FVMAP.flowSel !== MV.sel) mvFlowDraw();
  if (MV.on && !FVMAP.moveMode) FVMAP.moveMode = true;
}, 1500);
mvButtons();
/* 배치도 머리 정리(사용자: "배치도 부분도 지금 버튼이 너무 많고 직관적이지 못하니까"): 늘 쓰는 것만 밖에 — [흐름]·[설비 옮기기]·[끌어서 고르기] / [전체].
   가끔 쓰는 것(아이템 점 · 카메라 표시 · 돌리기·뒤집기 · 카메라 촘촘히)은 [보기 설정 ▾] 안. 밖을 누르면 닫힌다. */
document.addEventListener("pointerdown", (e) => { const d = $("#fvMapPop"); if (d?.open && !e.target.closest("#fvMapPop")) d.open = false; }, true);
