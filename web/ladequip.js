/* 설비 설정 창 — 래더를 그대로 돌리는 프로젝트(EQ.ladder). 파이썬 ladequip.py.
   (사용자: "설비 설정 탭은 기능을 하지 않는것 같다 … 현재 앱에서 적절한 역할을 할수 있도록")
   배치도에서 설비를 누르면 오른쪽에: 출력마다 지금 켜짐/꺼짐 · 켜지는 조건(맞는 것 ✓ / 안 맞는 것 ✕ — 안 맞으면 그 속까지) · 잠깐 켜 보기/켜 두기/꺼 두기 ·
   관련된 시간·값 고치기 · 래더/Factory IO에서 보기 · AI에게 바꾸게. '시간 · 값' 탭 = 래더의 모든 시간·값. 배치도·목록의 틀은 trig.js 것을 쓴다. */
const LQ = { d: null, html: "", vals: null, dirty: {}, ways: {}, busy: false, q: "" };
function lqPrepare(r, lay) {
  const rows = [...r.rows, ...r.sensors];
  for (const x of rows) {
    const p = lay.parts[x.part]; if (!p) continue;
    p.tags = [...x.outs.map((o) => ({ device: o.dev, name: o.name, table: "outputs" })), ...x.ins.map((o) => ({ device: o.dev, name: o.name, table: "inputs" }))];
    p.names = [x.name];
    if (p.kind === "scenery") p.kind = "io";
  }
  TRG.mapStamp = null;                                        // 장치를 채운 배치로 다시 그리게
}
const lqRow = (i) => TRG.info?.rows.find((x) => x.part === i) || TRG.info?.sensors?.find((x) => x.part === i) || null;
async function lqPick(i, center) {
  TRG.sel = i == null || !lqRow(+i) ? null : +i;
  const map = TRG.map; if (!map?.L) return;
  LQ.d = null; LQ.ways = {};
  if (TRG.sel == null) { map.clear(); map.setFocus([]); lqSide(true); return; }
  map.select(TRG.sel, !!center); map.setFocus([]);
  lqSide(true); await lqTick();
}
/* ───────── 조건 — 맞는 것은 한 줄, 안 맞는 것은 왜 안 맞는지 그 속까지 */
function lqCond(n) {
  if (n.t === "c") {
    if (n.base && n.ok) return "";
    const st = n.ok == null ? "" : n.ok ? "ok" : "no";
    return `<li class="${st}"><span>${esc(n.text)}${n.word ? ` <em>${esc(n.word)}</em>` : ""}${n.now && !n.ok ? ` <small>지금 ${esc(n.now)}</small>` : ""}</span>${n.sub && !n.ok ? lqList(n.sub) : ""}</li>`;
  }
  const kids = n.items.map(lqCond).filter(Boolean);
  return kids.length < 2 ? kids.join("") : `<li class="${n.ok ? "ok" : "no"} grp"><span>${n.t === "any" ? "다음 가운데 하나" : "모두"}</span><ul class="lq-c">${kids.join("")}</ul></li>`;
}
function lqList(n) {
  const items = n.t === "all" ? n.items : [n];
  const h = items.map(lqCond).join("");
  return h ? `<ul class="lq-c">${h}</ul>` : `<ul class="lq-c"><li class="ok"><span>공장이 도는 동안 늘</span></li></ul>`;
}
const lqNum = (v, s) => (v == null ? "?" : String(+(v / (s || 1)).toFixed(2)));
function lqOut(o) {
  const on = o.bit ? !!o.now : null, one = o.ways.length === 1;
  const ways = o.ways.map((w) => {
    const open = LQ.ways[w.i] ?? one, t = w.note || "";
    return `<details class="lq-w ${w.cond.ok ? "ok" : ""}" data-lqw="${w.i}"${open ? " open" : ""}><summary><em>${esc(w.how)}</em><span>${esc(t)}</span><button class="lq-go" data-lqrung="${w.first}" title="래더에서 이 회로 보기 (스텝 ${w.step})">래더</button></summary>${lqList(w.cond)}</details>`;
  }).join("");
  const acts = o.bit ? `<div class="lq-acts">${o.forced ? `<b class="lq-forced">${on ? "켜 둠" : "꺼 둠"} — 래더와 상관없이</b><button class="btn small primary" data-lqfree="${esc(o.dev)}">풀기</button>`
    : `<button class="btn small" data-lqpulse="${esc(o.dev)}" title="2초 동안 켰다가 저절로 풉니다 — 공장이 도는 중이면 물건이 밀릴 수 있습니다">2초 켜 보기</button><button class="btn small ghost" data-lqforce="${esc(o.dev)}" data-v="1" title="래더와 상관없이 켜 둡니다(풀 때까지)">켜 두기</button><button class="btn small ghost" data-lqforce="${esc(o.dev)}" data-v="0" title="래더와 상관없이 꺼 둡니다(풀 때까지)">꺼 두기</button>`}</div>` : "";
  return `<section class="lq-out"><div class="lq-oh"><i class="tg-dot${on ? " on" : ""}"></i><b>${esc(o.name)}</b><small>${esc(o.dev)}</small><span class="lq-st${on ? " on" : ""}">${o.bit ? (on ? "켜짐" : "꺼짐") : lqNum(o.now, o.scale)}</span></div>`
    + (ways || `<p class="tg-none">래더에 이 출력을 켜는 회로가 없습니다.</p>`) + acts + `</section>`;
}
function lqVal(v) {
  const k = v.i, cur = LQ.dirty[k], shown = cur ? cur.raw : v.raw;
  return `<label class="lq-v${cur ? " dirty" : ""}"><span>${esc(v.name)}${v.when ? `<small>${esc(v.when)}</small>` : ""}</span><input type="number" step="${v.scale === 1 ? 1 : 1 / v.scale}" data-lqv="${k}" value="${+(shown / v.scale).toFixed(2)}"><em>${esc(v.unit)}</em><button class="lq-go" data-lqrung="${v.first}" title="래더에서 보기 (스텝 ${v.step})">래더</button></label>`;
}
function lqFoot() {
  const n = Object.keys(LQ.dirty).length + (EQ.tab === "wh" ? shpDirty() : 0);
  return n ? `<div class="lq-foot"><span>바꾼 값 ${n}개</span><button class="btn small ghost" data-lqundo>취소</button><button class="btn small primary" data-lqapply>적용</button></div>` : "";
}
function lqSide(force) {
  const side = $('#sortDlg [data-eqpane="trig"] .tg-side'), r = TRG.info; if (!side || !r?.ok) return;
  const isOn = (d) => { const v = r.values?.[d]; return typeof v === "number" ? v !== 0 : !!v; };
  let html;
  if (TRG.sel != null && LQ.d?.part === TRG.sel) {
    const d = LQ.d, dev = (d.outs[0] || d.ins[0])?.dev;
    html = `<div class="tg-sh"><button class="pane-btn" data-trgpick="" title="설비 목록으로">←</button><b>${esc(d.name)}</b><span class="so-kind">${esc(d.kind)}</span></div>`
      + `<div class="tg-acts"><button class="btn small" data-lqfio="${esc(dev)}">Factory IO에서 보기</button></div>`
      + d.outs.map(lqOut).join("")
      + (d.ins.length ? `<div class="tg-lh">${d.outs.length ? "이 설비가 보내는 신호" : "신호"}</div>` + d.ins.map((x) => `<div class="lq-in"><i class="tg-dot${x.bit && x.now ? " on" : ""}"></i><span>${esc(x.name)}</span><small>${esc(x.dev)}</small><b>${x.bit ? (x.now ? "켜짐" : "꺼짐") : lqNum(x.now, x.scale)}</b></div>`).join("") : "")
      + (d.users.length ? `<div class="tg-lh">이 신호를 보고 움직이는 설비 ${d.users.length}대</div>` + d.users.map((i) => lqRow(i)).filter(Boolean).map((x) => `<button class="tg-li" data-trgpick="${x.part}"><b>${esc(x.name)}</b><span>${esc(x.outs[0]?.name || "")}</span></button>`).join("") : "")
      + (d.values.length ? `<div class="tg-lh">시간 · 값</div>` + d.values.map(lqVal).join("") : "")
      + `<div class="lq-ask"><input type="text" data-lqask placeholder="이 설비를 어떻게 바꿀까요? (예: 2초 더 돌게)"><button class="btn small" data-lqsend>AI에게</button></div>` + lqFoot();
  } else if (TRG.sel != null) html = `<p class="tg-none">읽는 중…</p>`;
  else {
    const q = TRG.q.trim().toLowerCase(), rows = TRG.rows || r.rows;
    const sens = q ? r.sensors.filter((x) => (x.name + " " + x.ins.map((o) => o.dev + " " + o.name).join(" ")).toLowerCase().includes(q)) : [];
    const sorted = [...rows].sort((a, b) => b.outs.some((o) => isOn(o.dev)) - a.outs.some((o) => isOn(o.dev)));
    const li = (x) => { const on = x.outs.filter((o) => isOn(o.dev)); return `<button class="tg-li${x.unused ? " bad" : ""}" data-trgpick="${x.part}"><b><u class="tg-dot${on.length ? " on" : ""}"></u> ${esc(x.name)}</b><em>${esc(x.kind)}</em><span>${esc(x.sensor ? x.ins[0]?.name || "" : on.length ? on.map((o) => o.name).join(" · ") : "꺼져 있음")}</span></button>`; };
    html = `<div class="tg-lh">${TRG.filtered ? `맞는 설비 ${rows.length + sens.length}대` : `설비 ${rows.length}대 · 지금 켜진 것 ${rows.filter((x) => x.outs.some((o) => isOn(o.dev))).length}대`}<small>누르면 언제 켜지는지, 지금 왜 멈춰 있는지 보입니다</small></div>`
      + (sorted.map(li).join("") + sens.map(li).join("") || `<p class="tg-none">맞는 설비가 없습니다.</p>`) + lqFoot();
  }
  if (!force && (html === LQ.html || LQ.down || side.contains(document.activeElement) && document.activeElement.matches("input"))) return;      // 누르는 중 · 적는 중에는 다시 그리지 않는다
  const top = LQ.at === TRG.sel ? side.scrollTop : 0; LQ.at = TRG.sel; LQ.html = html;
  side.innerHTML = html; side.scrollTop = top;
}
async function lqTick(force) {
  const d = $("#sortDlg"); if (!d?.open || !EQ.ladder || EQ.tab !== "trig" || !TRG.info?.ladder || (LQ.busy && !force)) return;
  LQ.busy = true; const sel = TRG.sel;
  let r = null; try { r = await window.pywebview.api.equip_ladder(sel); } catch (e) { /* 다음에 */ }
  LQ.busy = false;
  if (!r?.ok) return;
  TRG.info.values = r.values;
  const moved = TRG.sel !== sel;
  if (!moved) { const first = !LQ.d && r.detail; LQ.d = r.detail; if (first && r.detail) { const f = r.detail.users.slice(0, 12); TRG.map?.setFocus(f, f.map(() => "")); } }
  trgMapPaint(); lqSide();
  if (moved) lqTick(true);
}
setInterval(() => lqTick(), 1000);
addEventListener("pointerdown", () => { LQ.down = true; }, true);
addEventListener("pointerup", () => { setTimeout(() => { LQ.down = false; }, 50); }, true);
/* ───────── 창고 탭 — 래더가 관리하는 창고(사용자: "창고 부분을 뺀이유는?" → 래더에 맞춰 새로).
   왼쪽 = 칸 재고(HMI의 창고 칸과 같은 재고표), 오른쪽 = 지금 하는 일과 다음으로 넘어가려면 무엇이 맞아야 하는지 · 알람 · 수량 · 시간. 찬 칸을 누르면 출고 / 재고표 고치기. */
const WH = { list: null, cur: 0, cell: 0, html: "", busy: false };
async function whRender() {
  const pane = $('#sortDlg [data-eqpane="wh"]'); if (!pane) return;
  if (!HMI.def) { const h = await api("hmi_get"); if (h?.ok) HMI.def = h.def; }      // 나가는·들어오는 칸(hmiRackMoves)
  pane.classList.add("tg-mapmode");
  if (!$(".wh-wrap", pane)) pane.innerHTML = `<div class="wh-top tg-bar"></div><div class="tg-wrap wh-wrap"><div class="wh-rack"></div><aside class="tg-side"></aside></div>`;
  await whTick();
}
async function whTick() {
  if (WH.busy) return; WH.busy = true;
  let r = null; try { let s; [r, s] = await Promise.all([window.pywebview.api.equip_warehouse(), window.pywebview.api.ship_get()]); if (s?.ok) SHP.st = s; } catch (e) { /* 다음에 */ }
  WH.busy = false;
  const pane = $('#sortDlg [data-eqpane="wh"]'); if (!pane) return;
  if (!r?.ok || !r.list.length) { WH.list = null; pane.innerHTML = `<p class="eq-sub">${esc(r?.error || "래더에서 창고 재고표를 찾지 못했습니다 — HMI · SCADA 화면에 '창고 칸'을 놓으면 여기에 나옵니다")}</p>`; return; }
  WH.list = r.list; if (WH.cur >= r.list.length) WH.cur = 0;
  whPaint();
}
const whCells = (w) => Array.from({ length: (w.rack.rack?.cols || 9) * (w.rack.rack?.rows || 6) }, (_, k) => hmiVal(hmiWordOf(w.rack.dev, k)));
const whMean = (w, v) => w.rack.values?.[String(v)] || String(v);
function whPaint(force) {
  const pane = $('#sortDlg [data-eqpane="wh"]'), w = WH.list?.[WH.cur]; if (!w || !$(".wh-wrap", pane)) return;
  const cells = whCells(w), full = cells.filter(Boolean).length, kinds = {};
  cells.forEach((v) => { if (v) kinds[whMean(w, v)] = (kinds[whMean(w, v)] || 0) + 1; });
  const top = `<div class="tg-fs">${WH.list.map((x, i) => `<button class="tg-f${i === WH.cur ? " on" : ""}" data-whcur="${i}">${esc(x.label)} <small>${whCells(x).filter(Boolean).length}칸 참</small></button>`).join("")}</div><span class="grow"></span><span class="eq-sub">빈 칸 ${cells.length - full} · 찬 칸 ${full}${Object.entries(kinds).length > 1 || w.rack.values?.["1"] !== Object.keys(kinds)[0] ? Object.entries(kinds).map(([k, n]) => ` · ${esc(k)} ${n}`).join("") : ""}</span>`;
  const tb = $(".wh-top", pane); if (tb._h !== top) { tb._h = top; tb.innerHTML = top; }
  const box = $(".wh-rack", pane), id = w.rack.dev;
  if (box.dataset.id !== id) { box.dataset.id = id; box.innerHTML = `<div class="hw-rack"><div class="hr-grid" style="grid-template-columns:repeat(${w.rack.rack?.cols || 9},1fr)">${hmiRackCells(w.rack)}</div></div>`; }
  const mv = {}; for (const m of hmiRackMoves(w.rack)) if (m.on) mv[m.n] = m.kind;
  for (const c of $$("[data-hcell]", box)) {
    const n = +c.dataset.hcell, v = cells[n - 1], t = v ? whMean(w, v) : "";
    $("[data-hc]", c).textContent = t; c.classList.toggle("full", !!v); c.dataset.col = HMI_COLOR.find(([re]) => re.test(t))?.[1] || "";
    c.dataset.mv = mv[n] || ""; c.classList.toggle("wh-sel", WH.cell === n); c.title = `${n}번 칸 — ${v ? t : "빈 칸"}`;
  }
  const side = $(".tg-side", pane), html = whSide(w, cells);
  if (!force && (html === WH.html || LQ.down || side.contains(document.activeElement) && document.activeElement.matches("input"))) return;
  const st = side.scrollTop; WH.html = html; side.innerHTML = html; side.scrollTop = st;
}
function whSide(w, cells) {
  const val = (x) => hmiVal(x.dev), mean = (x, v) => x.values?.[String(v)];
  let h = "";
  if (WH.cell) {
    const v = cells[WH.cell - 1], out = whOut(w);
    h += `<section class="wh-cell"><div class="lq-oh"><b>${WH.cell}번 칸 — ${v ? esc(whMean(w, v)) : "빈 칸"}</b><button class="pane-btn wh-x2" data-whx>✕</button></div><div class="lq-acts">`
      + (v ? (out && w.rack.rack?.pick ? `<button class="btn small primary" data-whout>이 칸 출고</button>` : "") + `<button class="btn small" data-whput="0" title="실제로는 비었는데 재고표에만 남아 있을 때 — 크레인은 움직이지 않습니다">재고표에서 비우기</button>`
        : Object.entries(w.rack.values || { 1: "찬 칸" }).filter(([k]) => +k > 0).map(([k, t]) => `<button class="btn small" data-whput="${k}" title="실제로는 들어 있는데 재고표에 없을 때 — 크레인은 움직이지 않습니다">${esc(t)}(으)로 적기</button>`).join("")) + `</div></section>`;
  } else h += `<p class="tg-none">칸을 누르면 ${w.rack.rack?.pick ? "출고하거나 " : ""}재고표를 고칠 수 있습니다.</p>`;
  if (!w.rack.rack?.pick && whOut(w)) h += `<div class="lq-acts"><button class="btn small primary" data-whout>출고 (래더가 고른 칸)</button></div>`;
  const bad = w.lamps.filter((x) => x.color === "bad" && val(x));
  if (bad.length) h += `<div class="tg-note bad"><span><b>${bad.map((x) => esc(x.label)).join(" · ")}</b>${w.numbers.filter((x) => /알람 ?원인|에러 ?번호|멈춘 (스텝|단계)/.test(x.label) && val(x)).map((x) => `<br>${esc(x.label)}: ${esc(mean(x, val(x)) || String(val(x)))}`).join("")}</span></div>`
    + `<div class="lq-acts">${w.buttons.map((x, i) => (/알람.*리셋/.test(x.label) ? `<button class="btn small" data-whbtn="${i}">${esc(x.label)}</button>` : "")).join("")}</div>`;
  h += shpHTML(w, cells);
  h += `<div class="tg-lh">지금 하는 일</div>`;
  h += w.steps.map((s) => {
    const name = whName(s), idle = !s.now;
    const nx = s.next.filter((n) => !n.alarm);
    return `<section class="lq-out"><div class="lq-oh"><i class="tg-dot${idle ? "" : " on"}"></i><b>${esc(name)}</b><span class="lq-st${idle ? "" : s.now >= 900 ? " bad" : " on"}">${esc(mean(s, s.now) || (idle ? "쉬는 중" : s.now + "단계"))}</span></div>`
      + nx.map((n) => `<details class="lq-w ${n.cond.ok ? "ok" : ""}" data-lqw="wh${n.first}"${(LQ.ways["wh" + n.first] ?? !idle) ? " open" : ""}><summary><em>다음: ${esc(n.text || (n.to === "0" ? "쉬는 중" : n.to + "단계"))}</em><span>${idle ? "시작하려면" : "넘어가려면"}</span><button class="lq-go" data-lqrung="${n.first}" title="래더에서 보기 (스텝 ${n.step})">래더</button></summary>${lqList(n.cond)}</details>`).join("") + `</section>`;
  }).join("") || `<p class="tg-none">단계를 찾지 못했습니다.</p>`;
  if (w.crane != null) h += `<div class="lq-acts"><button class="btn small" data-whcrane="${w.crane}">크레인 자세히 보기</button></div>`;
  const nums = w.numbers.filter((x) => !/알람|에러|멈춘/.test(x.label));
  if (nums.length) h += `<div class="tg-lh">값</div>` + nums.map((x) => `<div class="lq-in"><span>${esc(x.label)}</span><b>${esc(mean(x, val(x)) || hmiFmt(x, val(x)))}</b></div>`).join("");
  if (w.values.length) h += `<div class="tg-lh">시간 · 값</div>` + w.values.map(lqVal).join("");
  return h + lqFoot();
}
const whName = (s) => (s.name && s.name !== s.dev ? s.name : s.label);
const whOut = (w) => w.buttons.find((x) => /출고/.test(x.label) && !/리셋|알람/.test(x.label));
setInterval(() => { if ($("#sortDlg")?.open && EQ.ladder && EQ.tab === "wh") whTick(); }, 1000);
document.addEventListener("click", async (e) => {
  const pane = e.target.closest?.('#sortDlg [data-eqpane="wh"]'), w = WH.list?.[WH.cur]; if (!pane || !w) return;
  const t = (n) => e.target.closest(`[data-${n}]`)?.dataset;
  const cu = t("whcur"); if (cu) { WH.cur = +cu.whcur; WH.cell = 0; whPaint(true); return; }
  const c = t("hcell"); if (c) { WH.cell = WH.cell === +c.hcell ? 0 : +c.hcell; whPaint(true); $(".tg-side", pane).scrollTop = 0; return; }
  if (t("whx")) { WH.cell = 0; whPaint(true); return; }
  const pt = t("whput");
  if (pt) { const d = hmiWordOf(w.rack.dev, WH.cell - 1), r = await api("plc_write", d, +pt.whput); if (r?.ok) { toast(`${WH.cell}번 칸을 ${+pt.whput ? `'${whMean(w, +pt.whput)}'(으)로 적었습니다` : "재고표에서 비웠습니다"}`); await pollState(true); whPaint(true); } return; }
  if (t("whout")) {
    const b = whOut(w), pick = w.rack.rack?.pick;
    if (pick) { const r = await api("hmi_press", { dev: pick, action: { mode: "set" }, value: WH.cell }); if (!r?.ok) return; }
    setTimeout(() => hmiPress(b), pick ? 200 : 0); toast(pick ? `${WH.cell}번 칸 출고를 요청했습니다` : "출고를 요청했습니다"); return;
  }
  const bt = t("whbtn"); if (bt) { hmiPress(w.buttons[+bt.whbtn]); return; }
  const cr = t("whcrane"); if (cr) { await eqShow("trig"); trgPick(+cr.whcrane, true); }
});
/* ───────── 자동 출고(창고 탭) — 품목이 정한 개수 이상이면 출고. 실행 방법을 사용자가 고른다: 래더에 회로로 | 앱이 단추를 대신(shiprule.py) */
const SHP = { st: null, draft: null };
const shpCfg = () => SHP.draft || SHP.st?.cfg;
const shpEdit = () => (SHP.draft ||= JSON.parse(JSON.stringify(SHP.st.cfg)));
function shpDirty() {
  const a = SHP.draft, b = SHP.st?.cfg; if (!a || !b) return 0;
  let n = a.mode !== b.mode ? 1 : 0;
  for (const [r, it] of Object.entries(a.rules)) for (const [k, v] of Object.entries(it)) if (v !== (b.rules[r]?.[k] || 0)) n++;
  return n;
}
function shpHTML(w, cells) {
  const t = SHP.st?.targets?.find((x) => x.rack === w.rack.dev), c = shpCfg(); if (!t || !c) return "";
  const r = c.rules[t.rack] || {}, any = Object.values(SHP.st.cfg.rules).some((x) => Object.values(x).some(Boolean));
  const rows = Object.entries(t.items).map(([k, nm]) => {
    const n = r[k] || 0, now = cells.filter((v) => String(v) === k).length;
    return `<label class="shp-r${n ? " on" : ""}"><input type="checkbox" data-shpon="${k}"${n ? " checked" : ""}><b>${esc(Object.keys(t.items).length > 1 ? nm : "찬 칸")}</b><span><input type="number" min="1" max="${t.n}" data-shpn="${k}" value="${n || SHP.last?.[t.rack + k] || 5}"${n ? "" : " disabled"}>개 이상이면 출고</span><small>지금 ${now}개</small></label>`;
  }).join("");
  const opt = (v, t1, t2) => `<label class="shp-m${c.mode === v ? " on" : ""}"><input type="radio" name="shpMode" data-shpmode="${v}"${c.mode === v ? " checked" : ""}><span><b>${t1}</b><small>${t2}</small></span></label>`;
  const s = SHP.st, last = s.log?.filter((x) => x.rack === t.rack).pop();
  const st = !any ? "꺼져 있음" : s.in_ladder ? "켜짐 — 래더가 하는 중" : s.cfg.mode === "app" ? "켜짐 — 앱이 하는 중" + (last ? ` · 마지막 요청: ${last.item}${last.cell ? ` ${last.cell}번 칸` : ""}` : "") : "래더에 회로가 없어 멈춰 있음";
  const fix = any && s.cfg.mode === "ladder" && !s.in_ladder && !SHP.draft ? `<button class="btn small" data-shpfix>래더에 다시 넣기</button>` : "";
  return `<section class="shp"><div class="lq-oh"><b>자동 출고</b><span class="lq-st${any && (s.in_ladder || s.cfg.mode === "app") ? " on" : ""}">${esc(st)}</span></div>${fix}${rows}<div class="shp-h">실행 방법 <small>(모든 창고에 같이)</small></div><div class="shp-ms">`
    + opt("ladder", "래더에 넣기", "회로를 한 번 덧붙입니다. 앱 없이도 돌고 .gxw로 저장됩니다") + opt("app", "앱이 대신 누르기", "래더는 그대로. 이 앱이 켜져 있을 때만 됩니다") + `</div></section>`;
}
async function shpApply(c = SHP.draft) {
  const any = Object.values(c.rules).some((x) => Object.values(x).some(Boolean));
  const add = c.mode === "ladder" && any && !SHP.st.in_ladder, del = c.mode === "app" && SHP.st.in_ladder;
  if ((add || del) && L.changed && !confirm("변환하지 않은 래더 편집이 있습니다 — 적용하면 그 편집은 사라집니다. 계속할까요?")) return false;
  if (add && !confirm("래더에 자동 출고 회로를 덧붙입니다. 기존 회로는 바뀌지 않고, [되돌리기]로 뺄 수 있습니다.\n기준을 이미 넘은 품목은 바로 출고가 시작됩니다.\n\n넣을까요?")) return false;
  const r = await api("ship_set", c); if (!r?.ok) return false;
  SHP.st = r; SHP.draft = null;
  if (r.changed) { await fixRefresh(); if ($("#fixUndo")) $("#fixUndo").disabled = false; }
  toast(r.changed === "added" ? "래더에 자동 출고 회로를 넣었습니다" : r.changed === "removed" ? "래더에서 자동 출고 회로를 뺐습니다" : "자동 출고 설정을 저장했습니다", false, 4000);
  whPaint(true); return true;
}
document.addEventListener("change", (e) => {
  const x = e.target, w = WH.list?.[WH.cur]; if (!x.closest?.("#sortDlg .shp") || !w || !SHP.st) return;
  const d = shpEdit(), r = (d.rules[w.rack.dev] ||= {});
  if (x.dataset.shpmode) d.mode = x.dataset.shpmode;
  else if (x.dataset.shpon) { const k = x.dataset.shpon, n = +x.closest(".shp-r").querySelector("[data-shpn]").value || 5; (SHP.last ||= {})[w.rack.dev + k] = n; r[k] = x.checked ? n : 0; }
  else if (x.dataset.shpn) r[x.dataset.shpn] = Math.max(1, Math.round(+x.value) || 1);
  if (!shpDirty()) SHP.draft = null;
  setTimeout(() => whPaint(true), 0);
});
document.addEventListener("click", (e) => { if (e.target.closest?.("#sortDlg [data-shpfix]")) shpApply(SHP.st.cfg); });
/* ───────── 시간 · 값 탭 */
async function lqValsRender(keep) {
  const pane = $('#sortDlg [data-eqpane="vals"]'); if (!pane) return;
  if (!keep || !LQ.vals) { const r = await api("equip_values"); if (!r?.ok) { pane.innerHTML = `<p class="eq-sub">${esc(r?.error || "읽지 못했습니다")}</p>`; return; } LQ.vals = r.values; }
  const q = LQ.q.trim().toLowerCase(), vs = LQ.vals.filter((v) => !q || `${v.name} ${v.when || ""} ${v.dev} ${v.zone} ${v.group}`.toLowerCase().includes(q)), by = new Map();
  vs.forEach((v) => by.set(v.zone, [...(by.get(v.zone) || []), v]));
  if (!$(".lq-vals", pane)) pane.innerHTML = `<div class="tg-bar"><input type="search" class="tg-q" data-lqq placeholder="시간 · 값 찾기" value="${esc(LQ.q)}"><span class="eq-sub">바꾸면 바로 공장에 적용되고 [되돌리기]로 취소할 수 있습니다</span></div><div class="so-list lq-vals"></div><div class="lq-footbox"></div>`;
  const l = $(".lq-vals", pane), top = l.scrollTop;
  l.innerHTML = [...by].map(([z, xs]) => `<div class="tg-lh">${esc(z === "common" ? "공통" : z)}</div>` + xs.map(lqVal).join("")).join("") || `<p class="tg-none">맞는 것이 없습니다.</p>`;
  l.scrollTop = top; $(".lq-footbox", pane).innerHTML = lqFoot();
}
function lqRepaint() { if (EQ.tab === "wh") whPaint(true); else if (EQ.tab === "vals") lqValsRender(true); else lqSide(true); }
async function lqApply() {
  if (EQ.tab === "wh" && shpDirty() && !(await shpApply())) return;
  const ed = Object.values(LQ.dirty); if (!ed.length) return;
  if (L.changed && !confirm("변환하지 않은 래더 편집이 있습니다 — 적용하면 그 편집은 사라집니다. 계속할까요?")) return;
  const r = await api("equip_values_set", ed); if (!r?.ok) return;
  LQ.dirty = {}; LQ.vals = null;
  toast(`값 ${r.n}개를 바꿔 공장에 적용했습니다 — [되돌리기]로 취소할 수 있습니다`, false, 5000);
  await fixRefresh(); if ($("#fixUndo")) $("#fixUndo").disabled = false;
  if (EQ.tab === "wh") whTick(); else if (EQ.tab === "vals") lqValsRender(); else { lqSide(true); lqTick(true); }
}
document.addEventListener("click", async (e) => {
  const t = e.target; if (!t.closest?.("#sortDlg") || !EQ.ladder) return;
  const at = (n) => t.closest(`[data-${n}]`)?.dataset;
  const rung = at("lqrung");
  if (rung) { e.preventDefault(); $("#sortDlg").close(); if (QA.on && typeof qaDock === "function") qaDock(false); const b = L.doc?.blocks.findIndex((k) => k.first === +rung.lqrung); if (b >= 0) { show("ladder"); setCur(b, 0, 0); } return; }
  const fio = at("lqfio"); if (fio) { $("#sortDlg").close(); learnGo(fio.lqfio); return; }
  const pu = at("lqpulse"); if (pu) { const r = await api("equip_pulse", pu.lqpulse, 2); if (r?.ok) toast("2초 동안 켭니다"); lqTick(true); return; }
  const fo = at("lqforce"); if (fo) { await api("plc_force", fo.lqforce, fo.v === "1"); lqTick(true); return; }
  const fr = at("lqfree"); if (fr) { await api("plc_force", fr.lqfree, null, false); lqTick(true); return; }
  if (t.closest("[data-lqundo]")) { LQ.dirty = {}; SHP.draft = null; lqRepaint(); return; }
  if (t.closest("[data-lqapply]")) { lqApply(); return; }
  if (t.closest("[data-lqsend]")) lqSend();
});
function lqSend() {
  const x = $("#sortDlg [data-lqask]"), d = LQ.d, s = x?.value.trim(); if (!d) return;
  if (!s) { x.focus(); return; }
  $("#sortDlg").close();
  qaAgentAsk(`설비 '${d.name}'(${d.prefab}, 장치 ${[...d.outs, ...d.ins].map((o) => `${o.dev} ${o.name}`).join(", ")}): ${s}`, `${d.name}: ${s}`);
}
document.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.matches?.("#sortDlg [data-lqask]")) { e.preventDefault(); lqSend(); } });
document.addEventListener("change", (e) => {
  const x = e.target; if (!x.matches?.("#sortDlg [data-lqv]")) return;
  const i = +x.dataset.lqv, v = (LQ.d?.values || []).find((q) => q.i === i) || LQ.vals?.find((q) => q.i === i) || WH.list?.flatMap((w) => w.values).find((q) => q.i === i); if (!v) return;
  const raw = Math.round(+x.value * v.scale);
  if (x.value === "" || !Number.isFinite(raw) || raw === v.raw) delete LQ.dirty[i]; else LQ.dirty[i] = { i, was: v.was, raw };
  setTimeout(lqRepaint, 0);
});
document.addEventListener("input", (e) => { if (!e.target.matches?.("#sortDlg [data-lqq]")) return; LQ.q = e.target.value; clearTimeout(LQ.t); LQ.t = setTimeout(() => lqValsRender(true), 200); });
document.addEventListener("toggle", (e) => { const d = e.target; if (d?.matches?.("#sortDlg details[data-lqw]")) LQ.ways[d.dataset.lqw] = d.open; }, true);
