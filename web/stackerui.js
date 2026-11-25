/* 설비 설정 창의 [창고 칸] 탭(사용자: "stacker는 적재 slot마다 번호가 부여되는 것을 기본으로 … 유저도 조건 부여를 좀 더 수월하고 자세하게").
   크레인마다: 칸 격자(번호 · 찬 칸 = 넣은 값 · 넣을 칸/꺼낼 칸 테 · 넣는 중▲/꺼내는 중▼ · 구역 색) — 칸을 누르면 [찬 것으로 표시]/[비우기](칸 표를 바로 고침)
   설정(설계에 — 탭 아래 [적용] 하나): 칸 배치(열·단·번호 순서) · 구역(위에서부터: 이름 · 칸 · 조건 — 없으면 기본) · 넣기(줄 · 칸 잠그는 단계 · 적는 단계 · 넣을 값) · 꺼내기(줄 · 단계 · 차례 · 넣은 값 조건).
   Api.stacker_info / stacker_set / stacker_slots. 칸 표는 1.5초마다 다시 읽는다(설정 칸은 그대로). */
const STK = { info: null, sel: {}, base: {}, timer: 0 };
const STK_TESTS = [["", "늘(기본 구역)"], ["even", "짝수"], ["odd", "홀수"], ["=", "="], ["<>", "≠"], ["<", "<"], ["<=", "≤"], [">", ">"], [">=", "≥"]];
function stkCondToUi(w) {
  if (!w) return { test: "" };
  if (w.type === "bit") return { dev: w.dev, test: w.value ? "odd" : "even" };
  if (w.type === "cmp" && !w.ref) return { dev: w.dev, test: w.op, value: w.value };
  return { raw: w, test: "raw" };
}
function stkUiToCond(u) {
  if (!u || !u.test) return null;
  if (u.test === "raw") return u.raw;
  if (u.test === "even" || u.test === "odd") return { type: "bit", dev: u.dev, bit: 0, value: u.test === "odd" ? 1 : 0 };
  return { type: "cmp", dev: u.dev, op: u.test, value: +u.value || 0 };
}
function stkCfgOf(c) {                                          // 화면에 보일 설정 — 있으면 그것, 없으면 어림한 줄로 채운 첫 안
  const r = c.raw || {}, g = c.guess || {};
  const zones = (c.cfg?.zones || [{ name: "전체", slots: Array.from({ length: 54 }, (_, i) => i + 1) }]).map((z) => ({ name: z.name, slots: stkSlotsText(z.slots), cond: stkCondToUi(z.when) }));
  const st = r.store || (g.store ? { line: g.store.line, lock: g.store.lock, put: g.store.put, code: 1 } : null);
  const rt = r.retrieve || (g.retrieve ? { line: g.retrieve.line, lock: g.retrieve.lock, take: g.retrieve.take, order: "oldest" } : null);
  return { name: r.name || c.name, cols: c.cfg?.cols || r.cols || 9, rows: c.cfg?.rows || r.rows || 6, order: c.cfg?.order || r.order || "row", zones, store: st, retrieve: rt, convert: true };
}
function stkSlotsText(ns) {
  ns = [...new Set(ns)].sort((a, b) => a - b); const out = [];
  for (let i = 0; i < ns.length;) { let j = i; while (j + 1 < ns.length && ns[j + 1] === ns[j] + 1) j++; out.push(j > i ? `${ns[i]}-${ns[j]}` : `${ns[i]}`); i = j + 1; }
  return out.join(", ");
}
function stkParse(text, cells) {
  const out = [];
  for (const p of String(text || "").replace(/[~–]/g, "-").split(",")) {
    const m = /^\s*(\d+)\s*(?:-\s*(\d+))?\s*$/.exec(p); if (!m) continue;
    const a = +m[1], b = m[2] ? +m[2] : a;
    for (let n = Math.min(a, b); n <= Math.max(a, b); n++) if (n >= 1 && n <= cells && !out.includes(n)) out.push(n);
  }
  return out;
}
function stkPos(n, cols, rows, order) { const k = n - 1; return order === "col" ? [Math.floor(k / rows) + 1, (k % rows) + 1] : [(k % cols) + 1, Math.floor(k / cols) + 1]; }
async function stkRender() {
  const pane = $('#sortDlg [data-eqpane="stk"]'); if (!pane) return;
  const r = await api("stacker_info"); STK.info = r?.ok ? r : null;
  if (!STK.info) { pane.innerHTML = `<div class="eq-sub">${esc(r?.error || "창고 정보를 읽지 못했습니다")}</div>`; return; }
  if (!STK.info.cranes.length) { pane.innerHTML = `<div class="eq-sub">이 장면에는 스태커 크레인(창고)이 없습니다.</div>`; return; }
  STK.base = {};
  pane.innerHTML = `<div class="eq-sub stk-intro">창고마다 <b>언제 넣고 언제 꺼낼지</b>를 정하는 곳입니다. 문장의 칸을 바꾸고 아래 [적용]을 누르세요. 칸을 누르면 그 칸을 손으로 찬 칸/빈 칸으로 바꿀 수 있습니다.`
    + ` <span class="stk-key"><i class="full"></i>찬 칸 <i class="next-in"></i>다음에 넣을 칸 <i class="next-out"></i>다음에 꺼낼 칸</span></div>`
    + STK.info.cranes.map((c, ci) => stkCardHTML(c, ci)).join("")
    + `<div class="stk-foot"><span class="eq-sub" id="stkDirty">바꾼 것이 없습니다</span><span class="grow"></span><button class="btn primary" data-stkapply disabled>적용</button></div>`;
  $$(".stk-card", pane).forEach((card) => { STK.base[card.dataset.stk] = JSON.stringify(stkRead(card)); });
  stkDirtyPaint();
  clearInterval(STK.timer);
  STK.timer = setInterval(stkTick, 1500);
}
function stkRegSel(attr, v, empty) {                         // 레지스터 고르기(이 프로젝트의 아날로그 센서 — RFID 번호 · 비전 값 …)
  return `<select ${attr}>${empty != null ? `<option value="">${empty}</option>` : ""}${(STK.info?.regs || []).map((x) => `<option value="${x.dev}" ${x.dev === v ? "selected" : ""}>${esc(eqShort(x.name) || x.dev)} · ${x.dev}</option>`).join("")}</select>`;
}
function stkZoneHTML(z, zi) {                                 // 구역 한 줄: 색 · 이름 · 칸 · 조건(늘 / 짝수 / 홀수 / 비교) · ↑ · ✕
  const noIf = !z.cond.test || z.cond.test === "raw";
  return `<div class="stk-zone" data-zone="${zi}"><span class="stk-zc z${zi % 8}"></span><input data-z="name" value="${esc(z.name)}" placeholder="구역 이름">`
    + `<input data-z="slots" value="${esc(z.slots)}" placeholder="칸 (예: 1-27)" title="칸 번호 — 1-27, 30, 40~45">`
    + `<select data-z="test">${STK_TESTS.map(([k, t]) => `<option value="${k}" ${k === z.cond.test ? "selected" : ""}>${t}</option>`).join("")}${z.cond.test === "raw" ? `<option value="raw" selected>(복잡한 조건 — 그대로)</option>` : ""}</select>`
    + `<span class="stk-zif" ${noIf ? "hidden" : ""}>${stkRegSel('data-z="dev"', z.cond.dev)}<input type="number" data-z="value" value="${esc(z.cond.value ?? 0)}" ${["even", "odd"].includes(z.cond.test) ? "hidden" : ""}></span>`
    + `<button class="eq-x" data-zup title="위로(위의 구역이 먼저)" ${zi ? "" : "disabled"}>↑</button><button class="eq-x" data-zdel title="이 구역 빼기">✕</button>`
    + (z.cond.raw ? `<input type="hidden" data-z="raw" value="${esc(JSON.stringify(z.cond.raw))}">` : "") + `</div>`;
}
function stkCardHTML(c, ci) {
  const f = stkCfgOf(c), L = STK.info.lines;
  const lineSel = (h, k) => `<select data-stk="${k}.line"><option value="">(없음)</option>${L.map((l) => `<option value="${l.q}" ${h && +h.line === l.q ? "selected" : ""}>${esc(l.name)}</option>`).join("")}</select>`;
  const stepSel = (h, k, key, extra) => { const l = h && L.find((x) => x.q === +h.line); const n = l ? l.steps.length + (extra ? 1 : 0) : 0;
    return `<select data-stk="${k}.${key}">${Array.from({ length: n }, (_, i) => i + 1).map((k2) => `<option value="${k2}" ${h && +h[key] === k2 ? "selected" : ""}>${k2}${l && l.steps[k2 - 1] ? " · " + esc(l.steps[k2 - 1].slice(0, 26)) : " · (끝난 뒤)"}</option>`).join("")}</select>`; };
  const regSel = (k, v, empty) => stkRegSel(`data-stk="${k}"`, v, empty);
  const zonesOpen = f.zones.length > 1 || f.zones.some((z) => z.cond.test);
  const order = f.retrieve?.order || "oldest", m = f.retrieve?.match;
  // 사용자: "유저가 뭘 해야 어떤 효과가 나는지 알기 너무 힘든 구조" → 한 줄짜리 문장 규칙 둘(넣기 · 꺼내기) + 바로 아래 '그러면 지금은 …'.
  // 줄·단계(래더 연결)와 칸 배치는 접힌 [고급]으로 — 보통은 건드릴 일이 없다.
  return `<section class="stk-card" data-stk="${ci}" data-target="${esc(c.target || "")}"><header><b>${esc(f.name || c.name)}</b><span class="grow"></span><span class="stk-now" data-stknow></span></header>`
    + `<div class="stk-body"><div class="stk-grid" data-stkgrid></div>`
    + `<div class="stk-rules">`
    + `<div class="stk-rule in"><div class="stk-rh">📥 넣기</div>`
    + (f.store ? `<div class="stk-sent">빈 칸 가운데 <b>번호가 가장 낮은 칸</b>에 넣습니다.</div>`
      + `<details class="stk-more" ${zonesOpen ? "open" : ""}><summary>칸을 구역으로 나눠 넣기 ${zonesOpen ? `(${f.zones.length}구역)` : ""}</summary>`
      + `<div class="eq-sub">위 구역부터 봅니다 — 조건이 맞고 빈 칸이 있는 구역에 넣습니다. 조건이 '늘'이면 언제나.</div>`
      + `<div data-zones>${f.zones.map(stkZoneHTML).join("")}</div><button class="btn small" data-zadd>＋ 구역</button></details>`
      : `<div class="stk-sent eq-sub">넣는 줄이 정해지지 않았습니다 — [고급]에서 줄을 고르세요.</div><div data-zones hidden>${f.zones.map(stkZoneHTML).join("")}</div><button hidden data-zadd></button>`)
    + `</div>`
    + `<div class="stk-rule out"><div class="stk-rh">📤 꺼내기</div>`
    + (f.retrieve ? `<div class="stk-sent">찬 칸이 <input type="number" min="1" max="54" data-stk="retrieve.minc" value="${f.retrieve?.min_count || 1}">개 이상이 되면 `
      + `<select data-stk="retrieve.order"><option value="oldest" ${order === "oldest" ? "selected" : ""}>먼저 넣은 것부터</option><option value="first" ${order === "first" ? "selected" : ""}>번호 작은 칸부터</option><option value="last" ${order === "last" ? "selected" : ""}>번호 큰 칸부터</option></select> 꺼냅니다.</div>`
      + `<details class="stk-more" ${m ? "open" : ""}><summary>특정 물건만 꺼내기 ${m ? "(켜짐)" : ""}</summary>`
      + `<div class="stk-sent">칸에 적힌 값(RFID 번호 등)이 <select data-stk="retrieve.mop"><option value="">(아무거나)</option>${["=", "<>", "<", "<=", ">", ">="].map((o) => `<option ${m?.op === o ? "selected" : ""}>${o}</option>`).join("")}</select><input type="number" data-stk="retrieve.mval" value="${m?.value ?? 0}"> 인 칸만</div>`
      + `<div class="eq-sub">개수가 아닙니다 — 넣을 때 칸마다 적은 값입니다(지금 넣는 값: ${f.store?.code_from ? esc(f.store.code_from) + " 레지스터" : "늘 " + (f.store?.code || 1)}). 맞는 칸이 없으면 꺼내지 않습니다.</div></details>`
      : `<div class="stk-sent eq-sub">꺼내는 줄이 정해지지 않았습니다 — [고급]에서 줄을 고르세요.</div>`)
    + `</div>`
    + `<div class="stk-effect" data-stkeff></div>`
    + `</div></div><div class="stk-cellbar" data-stkcell hidden></div>`
    + `<details class="stk-adv"><summary>고급 — 래더 연결 · 칸 배치 <span class="eq-sub">(보통은 바꿀 필요 없음)</span></summary>`
    + `<div class="stk-row"><label>이름 <input data-stk="name" value="${esc(f.name)}"></label><label>열 <input type="number" min="1" max="30" data-stk="cols" value="${f.cols}"></label><label>단 <input type="number" min="1" max="20" data-stk="rows" value="${f.rows}"></label>`
    + `<label>번호 순서 <select data-stk="order"><option value="row" ${f.order === "row" ? "selected" : ""}>가로 먼저(같은 단 1, 2, 3…)</option><option value="col" ${f.order === "col" ? "selected" : ""}>세로 먼저(같은 열 위로)</option></select></label><span class="eq-sub">Target ${esc(c.target || "?")} = 칸 번호(1~54)</span></div>`
    + `<div class="stk-row">넣는 줄 ${lineSel(f.store, "store")} 칸 정하는 단계 ${stepSel(f.store, "store", "lock")} 찬 칸으로 적는 단계 ${stepSel(f.store, "store", "put", true)}`
    + ` 칸에 적을 값 <select data-stk="store.codekind"><option value="k" ${f.store?.code_from ? "" : "selected"}>고정</option><option value="reg" ${f.store?.code_from ? "selected" : ""}>레지스터 값(RFID 번호 등)</option></select>`
    + `<input type="number" data-stk="store.code" value="${f.store?.code || 1}" ${f.store?.code_from ? "hidden" : ""}>${regSel("store.code_from", f.store?.code_from, "").replace("<select ", `<select ${f.store?.code_from ? "" : "hidden "}`)}</div>`
    + `<div class="stk-row">꺼내는 줄 ${lineSel(f.retrieve, "retrieve")} 칸 정하는 단계 ${stepSel(f.retrieve, "retrieve", "lock")} 빈 칸으로 적는 단계 ${stepSel(f.retrieve, "retrieve", "take", true)}</div>`
    + `<label class="stk-conv"><input type="checkbox" data-stk="convert" checked> 그 줄에서 크레인을 칸으로 보내던 값을 앱이 고른 칸으로 바꾸기</label>`
    + `</details></section>`;
}
function stkRead(card) {
  const g = (k) => $(`[data-stk="${k}"]`, card)?.value ?? "";
  const zones = $$(".stk-zone", card).map((z) => {
    const v = (k) => $(`[data-z="${k}"]`, z)?.value ?? "";
    const raw = v("raw") ? JSON.parse(v("raw")) : null;
    const when = v("test") === "raw" ? raw : stkUiToCond({ test: v("test"), dev: v("dev"), value: v("value") });
    return { name: v("name") || "구역", slots: v("slots"), ...(when ? { when } : {}) };
  });
  const store = g("store.line") === "" ? null : { line: +g("store.line"), lock: +g("store.lock"), put: +g("store.put"),
    ...(g("store.codekind") === "reg" && g("store.code_from") ? { code_from: g("store.code_from") } : { code: +g("store.code") || 1 }) };
  const retrieve = g("retrieve.line") === "" ? null : { line: +g("retrieve.line"), lock: +g("retrieve.lock"), take: +g("retrieve.take"), order: g("retrieve.order"),
    ...(g("retrieve.mop") ? { match: { op: g("retrieve.mop"), value: +g("retrieve.mval") || 0 } } : {}),
    ...(+g("retrieve.minc") > 1 ? { min_count: +g("retrieve.minc") } : {}) };
  return { name: g("name"), cols: +g("cols") || 9, rows: +g("rows") || 6, order: g("order"), zones, store, retrieve };
}
function stkDirty() { return $$("#sortDlg .stk-card").filter((c) => JSON.stringify(stkRead(c)) !== STK.base[c.dataset.stk]); }
function stkDirtyPaint() {
  const d = stkDirty(), b = $("#sortDlg [data-stkapply]"), n = $("#stkDirty"); if (!b) return;
  b.disabled = !d.length; b.textContent = d.length ? `바꾼 창고 ${d.length}곳 적용` : "적용";
  if (n) n.textContent = d.length ? "적용하면 설계에 넣고 래더를 다시 만듭니다(되돌리기 가능)" : "바꾼 것이 없습니다";
  $$("#sortDlg .stk-card").forEach((c) => c.classList.toggle("so-dirty", d.includes(c)));
}
function stkGridPaint(card) {
  const c = STK.info?.cranes?.[+card.dataset.stk]; if (!c) return;
  const f = stkRead(card), cells = Math.min(54, f.cols * f.rows), live = c.live, sel = STK.sel[card.dataset.stk];
  const zoneOf = {}; f.zones.forEach((z, zi) => stkParse(z.slots, cells).forEach((n) => { if (zoneOf[n] == null) zoneOf[n] = zi; }));
  const at = {}; for (let n = 1; n <= cells; n++) { const [x, y] = stkPos(n, f.cols, f.rows, f.order); at[`${x},${y}`] = n; }
  let h = `<table><tbody>`;
  for (let y = f.rows; y >= 1; y--) {
    h += `<tr><th>${y}단</th>`;
    for (let x = 1; x <= f.cols; x++) {
      const n = at[`${x},${y}`]; if (!n) { h += `<td></td>`; continue; }
      const v = live?.occ?.[n - 1] || 0, cls = [f.zones.length > 1 || zoneOf[n] == null ? `z${(zoneOf[n] ?? 9) % 10}` : "", v ? "full" : "", live?.store === n ? "next-in" : "", live?.pick === n ? "next-out" : "", live?.store_lock === n ? "lock-in" : "", live?.pick_lock === n ? "lock-out" : "", sel === n ? "sel" : ""].filter(Boolean).join(" ");
      h += `<td class="${cls}" data-cell="${n}" title="${n}번 칸 · ${x}열 ${y}단${zoneOf[n] != null ? " · 구역 " + esc(f.zones[zoneOf[n]].name) : " · 구역 없음(넣지 않음)"}${v ? ` · 찬 칸(넣은 값 ${v})` : " · 빈 칸"}${live?.store === n ? " · 다음에 넣을 칸" : ""}${live?.pick === n ? " · 다음에 꺼낼 칸" : ""}"><b>${n}</b>${v ? `<i>${v}</i>` : ""}${live?.store_lock === n ? "<u>▲</u>" : live?.pick_lock === n ? "<u>▼</u>" : ""}</td>`;
    }
    h += `</tr>`;
  }
  h += `<tr><th></th>${Array.from({ length: f.cols }, (_, i) => `<th>${i + 1}열</th>`).join("")}</tr></tbody></table>`;
  const g = $("[data-stkgrid]", card); if (g.dataset.h !== h) { g.dataset.h = h; g.innerHTML = h; }
  const now = $("[data-stknow]", card);
  now.innerHTML = live ? `<b>${live.count}</b> / ${cells}칸 찼음` : "";
  // '그러면 지금은' — 설정(화면에 고친 값 포함)과 지금 칸 표로 다음에 일어날 일을 한 문장으로
  const eff = $("[data-stkeff]", card);
  if (eff) {
    const minc = f.retrieve?.min_count || 1, lines = [];
    if (!live) lines.push(`<span class="eq-sub">[적용]을 누르면 칸 표가 생기고, 여기에 다음에 일어날 일이 나옵니다.</span>`);
    else {
      if (live.store_lock) lines.push(`📥 지금 <b>${live.store_lock}번 칸</b>에 넣는 중`);
      else if (f.store) lines.push(live.store ? `📥 다음 물건은 <b>${live.store}번 칸</b>으로 갑니다` : `📥 빈 칸이 없어 넣지 못합니다`);
      if (live.pick_lock) lines.push(`📤 지금 <b>${live.pick_lock}번 칸</b>을 꺼내는 중`);
      else if (f.retrieve) {
        if (live.count < minc) lines.push(`📤 아직 꺼내지 않습니다 — ${live.count}칸 찼고, <b>${minc - live.count}칸 더</b> 차면 꺼내기 시작`);
        else if (live.pick) lines.push(`📤 다음에 <b>${live.pick}번 칸</b>을 꺼냅니다`);
        else lines.push(`📤 꺼낼 칸이 없습니다${f.retrieve.match ? " — '특정 물건만 꺼내기' 조건에 맞는 칸이 없습니다" : ""}`);
      }
      const saved = JSON.stringify(f) !== STK.base[card.dataset.stk];
      if (saved) lines.push(`<span class="eq-sub">※ 바꾼 설정은 [적용]을 눌러야 공장에 들어갑니다 — 위 문장은 적용된 설정 기준</span>`);
    }
    const h2 = lines.join("<br>"); if (eff.dataset.h !== h2) { eff.dataset.h = h2; eff.innerHTML = h2; }
  }
  const bar = $("[data-stkcell]", card);
  bar.hidden = !sel || !live;
  if (sel && live) { const v = live.occ[sel - 1] || 0, [x, y] = stkPos(sel, f.cols, f.rows, f.order);
    bar.innerHTML = `<b>${sel}번 칸</b> (${x}열 ${y}단) — ${v ? `찬 칸 · 넣은 값 ${v}` : "빈 칸"} <span class="grow"></span>값 <input type="number" data-stkcode value="${v || 1}"><button class="btn small" data-stkocc>찬 것으로 표시</button><button class="btn small" data-stkclr ${v ? "" : "disabled"}>비우기</button><span class="eq-sub">칸 표만 바로 바뀝니다(설비는 안 움직임)</span>`; }
}
async function stkTick() {
  const pane = $('#sortDlg [data-eqpane="stk"]');
  if (!pane || pane.hidden || !$("#sortDlg")?.open) { clearInterval(STK.timer); return; }
  const r = await api("stacker_info"); if (!r?.ok) return;
  r.cranes.forEach((c, i) => { if (STK.info.cranes[i]) STK.info.cranes[i].live = c.live; });
  $$(".stk-card", pane).forEach(stkGridPaint);
}
document.addEventListener("click", async (e) => {
  const card = e.target.closest("#sortDlg .stk-card");
  if (e.target.closest("[data-stkapply]")) {
    const b = e.target.closest("[data-stkapply]"); b.disabled = true; b.textContent = "적용하는 중…";
    const errs = [], ok = [];
    for (const c of stkDirty()) {
      const cfg = stkRead(c), conv = $('[data-stk="convert"]', c)?.checked !== false;
      const r = await api("stacker_set", c.dataset.target, cfg, conv);
      if (r?.ok) ok.push(`${cfg.name}${r.converted?.length ? ` (줄 ${r.converted.length}곳을 칸 표로)` : ""}`); else errs.push(`${cfg.name} — ${r?.error || "실패"}`);
    }
    if (ok.length) { toast(`창고 칸 설정을 적용했습니다 — ${ok.join(" / ")}`, false, 7000); if (typeof fixRefresh === "function") await fixRefresh(); if ($("#fixUndo")) $("#fixUndo").disabled = false; }
    if (errs.length) alert("적용하지 못한 것:\n" + errs.join("\n"));
    stkRender();
    return;
  }
  if (!card) return;
  const cell = e.target.closest("[data-cell]");
  if (cell) { const n = +cell.dataset.cell; STK.sel[card.dataset.stk] = STK.sel[card.dataset.stk] === n ? null : n; stkGridPaint(card); return; }
  const occ = e.target.closest("[data-stkocc]"), clr = e.target.closest("[data-stkclr]");
  if (occ || clr) {
    const n = STK.sel[card.dataset.stk]; if (!n) return;
    const r = await api("stacker_slots", card.dataset.target, occ ? "occupy" : "clear", String(n), +$("[data-stkcode]", card).value || 1);
    if (r?.ok) { STK.info.cranes[+card.dataset.stk].live = r.live; stkGridPaint(card); }
    return;
  }
  if (e.target.closest("[data-zadd]")) {
    const zi = $$(".stk-zone", card).length;
    $("[data-zones]", card).insertAdjacentHTML("beforeend", stkZoneHTML({ name: `구역 ${zi + 1}`, slots: "", cond: { test: "" } }, zi));
    $('[data-z="slots"]', $$(".stk-zone", card).pop()).focus();
    stkAfterEdit(card); return;
  }
  const zu = e.target.closest("[data-zup]"), zd = e.target.closest("[data-zdel]");
  if (zu) { const z = zu.closest(".stk-zone"); if (z.previousElementSibling) z.parentNode.insertBefore(z, z.previousElementSibling); stkAfterEdit(card); return; }
  if (zd) { zd.closest(".stk-zone").remove(); stkAfterEdit(card); return; }
});
function stkAfterEdit(card) {
  $$(".stk-zone", card).forEach((z, i) => { const c = $(".stk-zc", z); c.className = `stk-zc z${i % 8}`; const up = $("[data-zup]", z); if (up) up.disabled = !i; });
  // 위에서부터 보므로: 조건 없는(기본) 구역 아래의 구역은 칸이 겹치면 닿지 않는다 · 아무 구역에도 없는 칸에는 넣지 않는다
  const f = stkRead(card), cells = Math.min(54, f.cols * f.rows), warn = [];
  const seen = new Set();
  f.zones.forEach((z, i) => { const sl = stkParse(z.slots, cells); if (!sl.length) warn.push(`'${z.name}'에 칸 번호가 없습니다`); if (!z.when && f.zones.slice(i + 1).some((y) => y.when)) warn.push(`'${z.name}'(늘)이 아래 구역보다 먼저 맞아서, 그 아래의 조건 있는 구역은 '${z.name}'가 가득 찰 때만 씁니다 — 조건 있는 구역을 위로(↑)`); sl.forEach((n) => seen.add(n)); });
  const none = cells - seen.size;
  if (none > 0) warn.push(`어느 구역에도 없는 칸 ${none}개에는 넣지 않습니다`);
  let w = $("[data-stkwarn]", card);
  if (!w) { w = document.createElement("div"); w.className = "stk-warn"; w.dataset.stkwarn = ""; $("[data-zadd]", card).after(w); }
  w.hidden = !warn.length; w.innerHTML = warn.map((x) => `⚠ ${esc(x)}`).join("<br>");
  stkGridPaint(card); stkDirtyPaint();
}
document.addEventListener("change", (e) => {
  const card = e.target.closest("#sortDlg .stk-card"); if (!card) return;
  const k = e.target.dataset.stk, z = e.target.dataset.z;
  if (z === "test") { const zone = e.target.closest(".stk-zone"), t = e.target.value; $(".stk-zif", zone).hidden = !t || t === "raw"; $('[data-z="value"]', zone).hidden = ["even", "odd"].includes(t); }
  if (k === "store.codekind") { $('[data-stk="store.code"]', card).hidden = e.target.value === "reg"; $('[data-stk="store.code_from"]', card).hidden = e.target.value !== "reg"; }
  if (k === "store.line" || k === "retrieve.line") {           // 줄을 바꾸면 단계 고르기를 그 줄 것으로
    const which = k.split(".")[0], c = STK.info.cranes[+card.dataset.stk], f = stkRead(card);
    const tmp = document.createElement("div"); tmp.innerHTML = stkCardHTML({ ...c, raw: { ...(c.raw || {}), [which]: f[which] ? { ...f[which], lock: 1, [which === "store" ? "put" : "take"]: 2 } : null } }, +card.dataset.stk);
    for (const key of ["lock", which === "store" ? "put" : "take"]) $(`[data-stk="${which}.${key}"]`, card).outerHTML = $(`[data-stk="${which}.${key}"]`, tmp).outerHTML;
  }
  stkAfterEdit(card);
});
document.addEventListener("input", (e) => { const card = e.target.closest("#sortDlg .stk-card"); if (card && (e.target.dataset.z === "slots" || ["cols", "rows"].includes(e.target.dataset.stk))) stkAfterEdit(card); });
setInterval(() => { $$("#sortDlg .stk-card").forEach((c) => { if (!$("[data-stkgrid]", c).dataset.h) stkGridPaint(c); }); }, 500);     // 처음 그리기
