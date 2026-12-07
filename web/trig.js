/* 설비 설정 창의 첫 탭 '움직이는 조건' + 투입 속도 맞추기.
   (사용자: "어떤 센서나 어떤 스위치, 어떤 트리거에 의해 움직일지 자동적으로 판단해서 공장을 돌아가게 만드는 게 기본이고, 유저에게도 어떤 트리거나 분류 기준으로
    해당 설비가 움직이고 있는지 직관적으로 알게 해 주고, 유저가 수정할 수도 있게", "컨베이어 위에 여러 아이템이 뭉쳐 있지 않는 타이밍을 알아서 찾아서 emitter의 배출 주기를 알아서")
   설비마다 카드: 출력마다 '무엇이 켜고 → 무엇이 끄는가'(Api.trigger_info — triggers.py가 설계에서 뽑는다). 조건 옆 ✎ = 그 자리에서 센서·시간을 바꿔 적용(Api.trigger_set → 래더 다시).
   설계가 안 쓰는 설비 = [자동으로 정하기](Api.trigger_auto — 곁의 센서로 기본 루틴) · 못 잡으면 도구를 쥔 AI에게(qaAgentAsk).
   맨 위 = 투입 속도(Api.pace_info / pace_apply — pace.py): 가장 느린 구간에 원료 Emitter의 간격을 맞춘다. QA 중에는 qaPaceAuto가 잰 값으로 스스로 맞춘다(한 번, 끌 수 있다). */
const TRG = { info: null, only: false, kind: "", q: "", edit: null, pace: null, open: new Set() };
const TRG_KIND = { always: "늘", cont: "연속 투입 때 늘", rule: "조건이 맞는 동안", feed: "투입", idle: "쉬는 동안", run: "단계" };
function paceAutoOn() { return lsGet("gx_pace_auto") !== "0"; }

function trgCondHTML(c, row, side) {
  if (!c) return `<span class="tg-none">—</span>`;
  const chips = (c.devs || []).map((d) => `<b class="tg-dev" data-trgdev="${esc(d)}" title="지금 값">${esc(d)}<i data-trgval="${esc(d)}"></i></b>`).join("");
  const can = c.path && /until$|when$|start$/.test(c.path) && (!c.cond || ["on", "off", "time"].includes(c.cond.type));
  return `<span class="tg-cond">${esc(c.text)} ${chips}${can ? `<button class="tg-ed" data-trgedit="${esc(c.path)}" data-trgpart="${row.part}" data-trgside="${side}" title="이 조건 바꾸기">✎</button>` : ""}</span>`;
}
function trgWayHTML(w, row) {
  const where = w.kind === "run" ? `${esc(w.line)} · ${w.k1 === w.k2 ? w.k1 : w.k1 + "~" + w.k2}/${w.n}단계` : (w.line ? esc(w.line) + " · " : "") + TRG_KIND[w.kind];
  return `<div class="tg-way"><span class="tg-k tg-${w.kind}" title="${esc(w.note || "")}">${where}</span>`
    + `<span class="tg-io"><em class="on">켜짐</em>${trgCondHTML(w.on, row, "on")}</span>`
    + (w.off ? `<span class="tg-io"><em class="off">꺼짐</em>${trgCondHTML(w.off, row, "off")}</span>` : "") + `</div>`;
}
/* 설비 한 줄 요약 — 접힌 줄에 보이는 한 마디: 단계·조건으로 움직이면 그 켜짐 조건, 아니면 '늘'·'연속 투입 때 늘' */
function trgSumText(r) {
  if (r.unused) return "움직이는 조건 없음";
  const ways = r.outs.flatMap((o) => o.ways);
  const w = ways.find((x) => ["run", "rule", "feed"].includes(x.kind)) || ways[0];
  if (!w) return "";
  const n = ways.length > 1 ? ` 외 ${ways.length - 1}` : "";
  return (["run", "rule", "feed"].includes(w.kind) && w.on?.text ? w.on.text + (w.off?.text ? " → " + w.off.text : "") : TRG_KIND[w.kind]) + n;
}
/* 설비 한 줄(접힘) — 누르면 출력마다 켜짐·꺼짐 조건이 펼쳐진다(사용자: "너무 난잡하고 가독성도 떨어지고" — 예전엔 모든 설비의 모든 조건이 펼쳐져 있었다) */
function trgCardHTML(r, open) {
  const outs = r.outs.map((o) => `<div class="tg-out"><div class="tg-oh"><i class="tg-dot" data-trgval="${esc(o.dev)}"></i><b>${esc(o.name)}</b><small>${esc(o.dev)}</small></div>`
    + (o.ways.length ? o.ways.map((w) => trgWayHTML(w, r)).join("") : `<div class="tg-way"><span class="tg-none">설계가 이 출력을 켜지 않습니다</span></div>`) + `</div>`).join("");
  return `<details class="tg-card tg-row${r.unused ? " tg-unused" : ""}" data-trgcard="${r.part}"${open ? " open" : ""}><summary>`
    + `<span class="tg-dots">${r.outs.slice(0, 4).map((o) => `<i class="tg-dot" data-trgval="${esc(o.dev)}" title="${esc(o.name)}"></i>`).join("")}</span>`
    + `<b class="tg-name">${esc(r.name)}</b>${r.kind ? `<span class="so-kind">${esc(r.kind)}</span>` : ""}`
    + `<span class="tg-sum${r.unused ? " bad" : ""}" title="${esc(r.prefab)}">${esc(trgSumText(r))}</span>`
    + (r.unused ? (r.can_auto ? `<button class="btn small" data-trgauto="${r.part}" title="곁의 센서로 움직이는 조건을 넣습니다">자동으로 정하기</button>` : "") + `<button class="btn small" data-trgai="${r.part}">AI에게</button>` : "")
    + `<button class="pane-btn" data-eqgo="${r.part}">위치</button></summary><div class="tg-body">${outs}</div></details>`;
}
function paceHTML(p) {
  if (!p?.ok) return "";
  const rows = (p.lines || []).filter((l) => l.work_s);
  const tbl = rows.length ? `<details class="tg-pace-d"><summary>구간마다 잰 시간 (${rows.length})</summary><table class="eq-tbl"><tr><th>구간</th><th>하나에 걸린 시간</th><th>다음 구간을 기다린 시간</th><th>바퀴</th></tr>`
    + rows.map((l) => `<tr class="${l.line === p.neck ? "neck" : ""}"><td>${esc(l.line)}${l.line === p.neck ? " <small>← 가장 느림</small>" : ""}</td><td>${l.work_s}초</td><td>${l.gate_s || 0}초${(l.gate || 0) >= 0.25 ? " <small class=\"bad\">아이템이 서서 기다림</small>" : ""}</td><td>${l.cycles}</td></tr>`).join("") + `</table></details>` : "";
  const src = p.interval ? (p.source === "measured" ? "돌려서 잰 값" : "돌려 보기 전 어림(거리 ÷ 컨베이어 속도 · 단계 시간)") : "";
  return `<div class="tg-pace ${p.need ? "need" : "ok"}"><div class="tg-pace-h"><b>투입 속도 — 아이템이 뭉치지 않게</b>${src ? `<small>${src}</small>` : ""}<span class="grow"></span>`
    + `<label class="tg-chk" title="QA 중에 잰 값으로 원료 Emitter의 간격을 스스로 맞춥니다(Factory IO가 장면을 다시 엽니다)"><input type="checkbox" data-paceauto ${paceAutoOn() ? "checked" : ""}> 스스로 맞추기</label></div>`
    + `<p>${esc(p.why || "")}</p>`
    + (p.interval ? `<div class="eq-acts"><span class="eq-sub">원료 Emitter ${p.emitters.length}대 · 지금 ${p.now}(실제 ${p.now_real_s}초) · 배속 ${p.time_scale}</span><span class="grow"></span>`
      + `<label class="eq-sub">간격(장면 초) <input type="number" class="tg-num" data-paceval min="1" max="3600" value="${p.interval}"></label>`
      + `<button class="btn small ${p.need ? "primary" : ""}" data-pacego>이 간격으로 맞추고 Factory IO 다시 열기</button></div>` : "") + tbl + `</div>`;
}
async function eqTrigRender(keep) {
  const pane = $('#sortDlg [data-eqpane="trig"]'); if (!pane) return;
  const st = $(".so-list", pane)?.scrollTop || 0;              // 다시 그려도 보던 자리 그대로
  if (!keep || !TRG.info) {
    if (!$(".tg-wrap", pane)) pane.innerHTML = `<p class="eq-sub">읽는 중…</p>`;
    const [r, p, lay] = await Promise.all([api("trigger_info"), EQ.ladder ? null : api("pace_info"), api("project_layout")]);
    TRG.info = r; TRG.pace = p; TRG.layout = lay?.ok ? lay.layout : null; TRG.stamp = lay?.stamp || 0;
    if (r?.ladder && TRG.layout) lqPrepare(r, TRG.layout);       // ladequip.js — OPC 장면은 배치도에 태그가 없어 설비의 장치를 채운다
  }
  const r = TRG.info;
  if (!r?.ok) { pane.innerHTML = `<p class="eq-sub">${esc(r?.error || "읽지 못했습니다")}</p>`; return; }
  const q = TRG.q.trim().toLowerCase(), f = TRG.only ? "unused" : TRG.kind || "";
  const hit = (x) => !q || (x.name + " " + x.prefab + " " + x.kind + " " + x.outs.map((o) => o.dev + " " + o.name).join(" ")).toLowerCase().includes(q);
  const rows = r.rows.filter((x) => hit(x) && (f === "unused" ? x.unused : !f || x.kind === f));
  const kinds = {}; r.rows.forEach((x) => { if (x.kind) kinds[x.kind] = (kinds[x.kind] || 0) + 1; });
  const chip = (v, t, n, bad) => `<button class="tg-f${f === v ? " on" : ""}${bad ? " bad" : ""}" data-trgf="${esc(v)}">${esc(t)} <small>${n}</small></button>`;
  const p = TRG.pace;
  if (TRG.layout?.parts?.length && (r.ladder || lsGet("gx_trig_view") !== "list")) { trgMapView(pane, r, rows, f, chip, kinds); return; }
  pane.classList.remove("tg-mapmode");
  pane.innerHTML = (TRG.layout?.parts?.length ? `<div class="tg-bar"><span class="grow"></span><button class="pane-btn" data-trgview="map">배치도로 보기</button></div>` : "") + (r.has_design ? "" : `<p class="eq-warn">이 프로젝트에는 공정 설계가 없어 조건을 보여 줄 수 없습니다.</p>`)
    + (p?.ok && p.need ? `<div class="tg-note"><span>⚠ 원료가 공정보다 빨리 나와 아이템이 뭉칠 수 있습니다</span><button class="btn small" data-eqtab="pace">투입 속도 맞추기</button></div>` : "")
    + `<div class="tg-bar"><input type="search" class="tg-q" data-trgq placeholder="설비 · 장치 찾기" value="${esc(TRG.q)}">`
    + `<div class="tg-fs">${chip("", "전체", r.rows.length)}${r.unused ? chip("unused", "움직이지 않음", r.unused, true) : ""}${Object.entries(kinds).sort((a, b) => b[1] - a[1]).map(([k, n]) => chip(k, k, n)).join("")}</div>`
    + `<span class="grow"></span>${rows.length > 1 ? `<button class="pane-btn" data-trgall title="보이는 설비를 모두 펼치거나 접습니다">모두 펼치기/접기</button>` : ""}</div>`
    + (r.unused ? `<div class="tg-note bad"><span>설계가 쓰지 않아 <b>움직이지 않는 설비 ${r.unused}대</b></span><button class="btn small primary" data-trgauto="all">${r.unused}대 자동으로 정하기</button></div>` : "")
    + `<div class="so-list tg-list">` + (rows.map((x) => trgCardHTML(x, TRG.open.has(x.part) || rows.length === 1)).join("") || `<p class="so-sub">맞는 설비가 없습니다.</p>`) + `</div>`
    + `<p class="tg-help">줄을 누르면 출력마다 <b>켜짐 → 꺼짐</b> 조건이 펼쳐집니다 · ✎로 센서나 시간을 바꾸면 래더를 다시 만듭니다([되돌리기]로 취소)</p>`;
  const l = $(".so-list", pane); if (l) l.scrollTop = st;
  trgVals(r.values);
}
/* ───────── 배치도로 보기(기본) — 사용자: "이렇게 나열하면 너무 직관적이지 못하잖아 차라리 배치도 구조를 활용해서 직관적으로"
   왼쪽 = 배치도(움직이는 설비는 또렷이 · 설계가 안 쓰는 설비는 빨간 점선 · 지금 켜진 것은 초록 · 센서는 동그라미), 오른쪽 = 누른 설비의 켜짐 → 꺼짐 조건.
   설비를 누르면 그 설비를 켜고 끄는 센서에 고리(켬/끔)가 뜨고, 센서를 누르면 그 센서가 움직이는 설비 목록. 찾기·칩은 배치도에서 맞는 설비만 또렷이 남긴다.
   배치도는 LayoutMap 하나(TRG.map — svg를 떼어 두었다가 창을 다시 그릴 때 도로 붙인다). 목록으로 보기 = gx_trig_view "list". */
function trgWayDevs(r) {                                      // 그 설비를 켜고 끄는 장치 → {dev: "켬" | "끔" | "켬·끔"}
  const m = {};
  r.outs.forEach((o) => o.ways.forEach((w) => [["on", "켬"], ["off", "끔"]].forEach(([s, t]) => (w[s]?.devs || []).forEach((d) => { if (!m[d]) m[d] = t; else if (!m[d].includes(t)) m[d] += "·" + t; }))));
  return m;
}
function trgMapView(pane, r, rows, f, chip, kinds) {
  const p = TRG.pace, L = TRG.layout;
  if (!$(".tg-wrap", pane)) {
    pane.innerHTML = `<div class="tg-top"></div><div class="tg-wrap"><div class="tg-mapbox"><div class="tg-legend"><span class="lg eq">조건 있음</span><span class="lg bad">움직이지 않음</span><span class="lg on">지금 켜짐</span><span class="lg sn">센서</span>`
      + `<span class="grow"></span><button class="pane-btn" data-trgfit title="배치도 전체가 보이게">전체</button></div></div><aside class="tg-side"></aside></div>`;
    if (!TRG.svg) {
      TRG.svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"); TRG.svg.setAttribute("class", "sc-map tg-map");
      TRG.map = new LayoutMap(TRG.svg, { onPart: (i) => trgPick(i), onBlank: () => trgPick(null) });
      const draw = TRG.map.render.bind(TRG.map); TRG.map.render = () => { draw(); trgMapPaint(); };      // 배치도를 돌리거나 다시 그려도 색이 남게
    }
    $(".tg-mapbox", pane).prepend(TRG.svg);
  }
  pane.classList.add("tg-mapmode");
  if (TRG.mapStamp !== TRG.stamp || TRG.map.L?.parts?.length !== L.parts.length) { TRG.mapStamp = TRG.stamp; TRG.map.set({ ...L, cameras: [] }); if (TRG.sel != null) TRG.map.select(TRG.sel); }
  TRG.rows = rows; TRG.filtered = !!(f || TRG.q.trim());
  $(".tg-top", pane).innerHTML = (r.has_design ? "" : `<p class="eq-warn">이 프로젝트에는 공정 설계가 없어 조건을 보여 줄 수 없습니다.</p>`)
    + `<div class="tg-bar"><input type="search" class="tg-q" data-trgq placeholder="설비 · 장치 찾기" value="${esc(TRG.q)}">`
    + `<div class="tg-fs">${chip("", "전체", r.rows.length)}${r.unused ? chip("unused", "움직이지 않음", r.unused, true) : ""}${Object.entries(kinds).sort((a, b) => b[1] - a[1]).map(([k, n]) => chip(k, k, n)).join("")}</div>`
    + `<span class="grow"></span>${p?.ok && p.need ? `<button class="btn small" data-eqtab="pace" title="원료가 공정보다 빨리 나와 아이템이 뭉칠 수 있습니다">⚠ 투입 속도 맞추기</button>` : ""}${r.ladder ? "" : `<button class="pane-btn" data-trgview="list">목록으로 보기</button>`}</div>`;
  trgMapPaint(); trgSidePaint();
  if (r.ladder) { const bad = $(".tg-legend .lg.bad", pane), eq = $(".tg-legend .lg.eq", pane); bad.hidden = !r.unused; bad.textContent = "래더가 안 씀"; eq.textContent = "설비"; }
}
function trgMapPaint() {
  const r = TRG.info, map = TRG.map; if (!r?.ok || !map?.L) return;
  const by = Object.fromEntries(r.rows.map((x) => [x.part, x])), hit = new Set((TRG.rows || r.rows).map((x) => x.part)), vals = r.values || {};
  const on = (d) => { const v = vals[d]; return typeof v === "number" ? v !== 0 : !!v; };
  $$(".part", map.svg).forEach((el) => {
    const i = +el.dataset.part, row = by[i], p = map.L.parts[i], sens = !row && p.tags.some((t) => t.table === "inputs");
    el.classList.toggle("tg-eq", !!row && !row.unused); el.classList.toggle("tg-bad", !!row?.unused); el.classList.toggle("tg-sn", sens);
    el.classList.toggle("tg-dim", row ? !hit.has(i) : TRG.filtered || !sens);
    el.classList.toggle("on", row ? row.outs.some((o) => on(o.dev)) : sens && p.tags.some((t) => t.device && on(t.device)));
  });
}
function trgPick(i, center) {
  if (TRG.info?.ladder) { lqPick(i, center); return; }
  TRG.sel = i == null ? null : +i;
  const map = TRG.map; if (!map?.L) return;
  if (TRG.sel == null) { map.clear(); map.setFocus([]); trgSidePaint(); return; }
  map.select(TRG.sel, !!center);
  const r = TRG.info, row = r.rows.find((x) => x.part === TRG.sel), parts = [], tx = [];
  if (row) Object.entries(trgWayDevs(row)).forEach(([d, t]) => { const q = map.partOf(d); if (q && q.i !== row.part && !parts.includes(q.i)) { parts.push(q.i); tx.push(t); } });
  else trgUsers(TRG.sel).forEach((u) => { parts.push(u.row.part); tx.push(u.how); });
  map.setFocus(parts, tx); trgSidePaint();
}
function trgUsers(i) {                                        // 그 센서(설비 i의 장치)가 켜고 끄는 설비들
  const p = TRG.map?.L?.parts[i], devs = new Set((p?.tags || []).map((t) => t.device).filter(Boolean)), out = [];
  (TRG.info?.rows || []).forEach((row) => { const m = trgWayDevs(row), how = [...devs].filter((d) => m[d]).map((d) => m[d]); if (how.length) out.push({ row, how: [...new Set(how.join("·").split("·"))].join("·") }); });
  return out;
}
function trgSidePaint() {
  const side = $('#sortDlg [data-eqpane="trig"] .tg-side'), r = TRG.info; if (!side || !r?.ok) return;
  if (r.ladder) { lqSide(true); return; }
  const line = (x, extra = "") => `<button class="tg-li${x.unused ? " bad" : ""}" data-trgpick="${x.part}"><b>${esc(x.name)}</b>${x.kind ? `<em>${esc(x.kind)}</em>` : ""}${extra ? `<i>${esc(extra)}</i>` : ""}<span>${esc(trgSumText(x))}</span></button>`;
  const row = TRG.sel == null ? null : r.rows.find((x) => x.part === TRG.sel), p = TRG.sel == null ? null : TRG.map?.L?.parts[TRG.sel];
  let html;
  if (row) {
    const outs = row.outs.map((o) => `<div class="tg-out"><div class="tg-oh"><i class="tg-dot" data-trgval="${esc(o.dev)}"></i><b>${esc(o.name)}</b><small>${esc(o.dev)}</small></div>`
      + (o.ways.length ? o.ways.map((w) => trgWayHTML(w, row)).join("") : `<div class="tg-way"><span class="tg-none">설계가 이 출력을 켜지 않습니다</span></div>`) + `</div>`).join("");
    html = `<div class="tg-card tg-sel${row.unused ? " tg-unused" : ""}" data-trgcard="${row.part}"><div class="tg-sh"><button class="pane-btn" data-trgpick="" title="설비 목록으로">←</button><b>${esc(row.name)}</b>${row.kind ? `<span class="so-kind">${esc(row.kind)}</span>` : ""}</div>`
      + `<div class="tg-sub">${esc(row.prefab)}${row.unused ? " · <b>설계가 쓰지 않아 움직이지 않습니다</b>" : ""}</div>`
      + `<div class="tg-acts">${row.unused ? (row.can_auto ? `<button class="btn small primary" data-trgauto="${row.part}" title="곁의 센서로 움직이는 조건을 넣습니다">곁의 센서로 자동으로 정하기</button>` : "") + `<button class="btn small" data-trgai="${row.part}">AI에게 정하게</button>` : ""}`
      + `<button class="btn small" data-eqgo="${row.part}" title="창을 닫고 Factory IO 화면·QA 배치도에서 이 설비를 봅니다">공장 화면에서 보기</button></div>${outs}`
      + `<p class="tg-help">배치도의 보라 고리 = 이 설비를 <b>켜고(켬) 끄는(끔)</b> 센서 · ✎로 센서나 시간을 바꾸면 래더를 다시 만듭니다([되돌리기]로 취소)</p></div>`;
  } else if (p) {
    const us = trgUsers(TRG.sel), nm = (p.tags[0]?.name || p.prefab || "").split(" | ").slice(0, 2).join(" · ");
    html = `<div class="tg-card tg-sel"><div class="tg-sh"><button class="pane-btn" data-trgpick="">←</button><b>${esc(nm)}</b><span class="so-kind">${p.tags.some((t) => t.table === "inputs") ? "센서" : "설비"}</span></div>`
      + `<div class="tg-sub">${esc(p.prefab)} · ${p.tags.map((t) => `<b class="tg-dev">${esc(t.device || "")}<i data-trgval="${esc(t.device || "")}"></i></b>`).join(" ")}</div>`
      + (us.length ? `<div class="tg-lh">이 센서가 움직이는 설비 ${us.length}대</div>` + us.map((u) => line(u.row, u.how)).join("") : `<p class="tg-none">이 ${p.tags.length ? "장치로 켜고 끄는 설비가 없습니다" : "설비에는 이어진 입출력이 없습니다"}.</p>`) + `</div>`;
  } else {
    const rows = [...(TRG.rows || r.rows)].sort((a, b) => (b.unused ? 1 : 0) - (a.unused ? 1 : 0));
    html = `<div class="tg-lh">${TRG.filtered ? `맞는 설비 ${rows.length}대` : `설비 ${r.rows.length}대`}<small>배치도나 아래 줄을 누르면 무엇이 켜고 끄는지 보입니다</small></div>`
      + (r.unused ? `<div class="tg-note bad"><span><b>움직이지 않는 설비 ${r.unused}대</b></span><button class="btn small primary" data-trgauto="all">자동으로 정하기</button></div>` : "")
      + (rows.map((x) => line(x)).join("") || `<p class="tg-none">맞는 설비가 없습니다.</p>`);
  }
  side.innerHTML = html; side.scrollTop = 0;
  trgVals(r.values);
}
/* 투입 속도 — 'Factory IO' 묶음의 작은 탭(예전엔 움직이는 조건 탭 맨 위를 늘 차지했다) */
async function eqPaceRender() {
  const pane = $('#sortDlg [data-eqpane="pace"]'); if (!pane) return;
  pane.innerHTML = `<p class="eq-sub">읽는 중…</p>`;
  TRG.pace = await api("pace_info");
  pane.innerHTML = paceHTML(TRG.pace) || `<p class="eq-sub">${esc(TRG.pace?.error || "투입 속도를 잴 수 있는 공정 설계가 없습니다")}</p>`;
  const d = $(".tg-pace-d", pane); if (d) d.open = true;
}
function trgVals(vals) {
  $$('#sortDlg [data-trgval]').forEach((el) => {
    const v = vals?.[el.dataset.trgval];
    el.classList.toggle("on", !!v && typeof v !== "number" || (typeof v === "number" && v !== 0));
    if (el.tagName === "I" && el.parentElement.classList.contains("tg-dev")) el.textContent = typeof v === "number" ? ` ${v}` : "";
  });
}
function trgEditOpen(btn) {
  const row = TRG.info.rows.find((x) => x.part === +btn.dataset.trgpart); if (!row) return;
  let cur = null;
  for (const o of row.outs) for (const w of o.ways) for (const s of ["on", "off"]) if (w[s]?.path === btn.dataset.trgedit) cur = w[s];
  const c = cur?.cond || { type: "on", dev: "" }, isStart = /start$/.test(btn.dataset.trgedit) && !/start_when$/.test(btn.dataset.trgedit);
  const sens = [...row.near]; (cur?.devs || []).forEach((d) => { if (/^X/i.test(d) && !sens.some((s) => s.dev === d)) sens.unshift({ dev: d, name: "" }); });
  const box = document.createElement("div"); box.className = "tg-edit"; box.dataset.path = btn.dataset.trgedit;
  box.innerHTML = `<select data-tgf="type"><option value="on"${c.type === "on" ? " selected" : ""}>센서가 켜지면</option>${isStart ? "" : `<option value="off"${c.type === "off" ? " selected" : ""}>센서가 꺼지면</option><option value="time"${c.type === "time" ? " selected" : ""}>시간이 지나면</option>`}</select>`
    + `<select data-tgf="dev">${sens.map((s) => `<option value="${esc(s.dev)}"${s.dev === c.dev ? " selected" : ""}>${esc(s.dev)} ${esc(s.name)}</option>`).join("")}</select>`
    + `<label data-tgsec><input type="number" data-tgf="sec" min="0.05" max="600" step="0.1" value="${c.sec || 1}"> 초</label>`
    + `<button class="btn small primary" data-trgsave>적용</button><button class="btn small" data-trgcancel>취소</button><small class="eq-sub">곁 5 m 안의 센서입니다. 다른 조건(값 비교 · 여러 조건)은 QA 채팅에서 AI에게 시키세요.</small>`;
  $$(".tg-edit", btn.closest(".tg-card")).forEach((x) => x.remove());
  btn.closest(".tg-way").after(box); trgEditSync(box);
}
function trgEditSync(box) {
  const t = $('[data-tgf="type"]', box).value;
  $('[data-tgf="dev"]', box).hidden = t === "time"; $("[data-tgsec]", box).hidden = t !== "time";
}
async function trgSave(box) {
  const simple = { type: $('[data-tgf="type"]', box).value, dev: $('[data-tgf="dev"]', box).value, sec: $('[data-tgf="sec"]', box).value };
  const r = await api("trigger_set", box.dataset.path, simple);
  if (!r?.ok) { alert(r?.error || "바꾸지 못했습니다"); return; }
  toast("조건을 바꾸고 래더를 다시 만들었습니다 — 해설 창의 [되돌리기]로 취소할 수 있습니다", false, 6000);
  await fixRefresh(); if ($("#fixUndo")) $("#fixUndo").disabled = false;
  eqTrigRender();
}
async function trgAuto(which) {
  const r = await api("trigger_auto", which === "all" ? null : [+which]);
  if (!r?.ok) { alert(r?.error || "정하지 못했습니다"); return; }
  if (r.done.length) { await fixRefresh(); if ($("#fixUndo")) $("#fixUndo").disabled = false; }
  if (r.done.length) toast(`${r.done.length}대에 곁의 센서로 움직이는 조건을 넣었습니다: ${r.done.slice(0, 4).join(", ")}${r.done.length > 4 ? " …" : ""}`, false, 8000);
  if (r.skip.length && r.ask && typeof qaAgentAsk === "function"
      && confirm(`${r.skip.length}대는 곁의 센서만으로는 정할 수 없습니다(${r.skip.slice(0, 3).map((s) => s.name).join(", ")}${r.skip.length > 3 ? " …" : ""}).\nAI에게 맡겨 정하게 할까요? (공장을 돌려 보며 정합니다)`)) {
    $("#sortDlg").close(); qaAgentAsk(r.ask, `움직이지 않는 설비 ${r.skip.length}대의 조건 정하기`); return;
  }
  eqTrigRender();
}
async function paceGo(val, quiet, auto) {
  const r = await api("pace_apply", val || null, !!auto);   // auto = QA가 스스로 — 설정 '장면 파일 자동 고침'을 따른다(ask면 sceneedit.js가 묻는다)
  if (!r?.ok) { if (!quiet) alert(r?.error || "맞추지 못했습니다"); return false; }
  toast(`원료 Emitter의 간격을 ${r.interval}(장면 초)로 맞췄습니다 — Factory IO가 장면을 다시 엽니다 (백업: ${r.scene.backup.split(/[\\/]/).pop()})`, false, 9000);
  $("#sortDlg")?.close?.();
  await fioRefresh(true, false, r.scene.path);
  return true;
}
/* QA 중: 잰 값으로 원료가 공정보다 빠르면(아이템이 쌓인다) 한 번 스스로 맞춘다 — items.js의 qaTick이 부른다 */
async function qaPaceAuto(r) {
  const p = r?.pace; if (!p?.need || p.source !== "measured" || !paceAutoOn()) return;
  if (!QA.on || QA.busy || AGENT.on || r.agent_hold || QA.paceBusy || (QA.paceN || 0) >= 2) return;
  if (p.now >= p.interval * 0.9) return;                        // 스스로는 '너무 빠른 것'만 고친다(느린 것을 빠르게 하는 일은 사용자가)
  QA.paceBusy = true; QA.paceN = (QA.paceN || 0) + 1;
  toast(`아이템이 쌓입니다 — ${p.why}`, false, 12000);
  try { await paceGo(null, true, true); } finally { QA.paceBusy = false; }
}
document.addEventListener("click", async (e) => {
  if (!e.target.closest("#sortDlg")) return;
  const tf = e.target.closest("[data-trgf]");
  if (tf) { const v = tf.dataset.trgf; TRG.only = v === "unused"; TRG.kind = v === "unused" ? "" : v; eqTrigRender(true); return; }
  const pk = e.target.closest("[data-trgpick]"); if (pk) { trgPick(pk.dataset.trgpick === "" ? null : +pk.dataset.trgpick, true); return; }
  const vw = e.target.closest("[data-trgview]"); if (vw) { lsSet("gx_trig_view", vw.dataset.trgview); $('#sortDlg [data-eqpane="trig"]').innerHTML = ""; eqTrigRender(true); return; }
  if (e.target.closest("[data-trgfit]")) { TRG.map?.fit(); return; }
  if (e.target.closest("[data-trgall]")) {
    const all = $$("#sortDlg details.tg-row"), open = !all.every((x) => x.open);
    all.forEach((x) => { x.open = open; const i = +x.dataset.trgcard; if (open) TRG.open.add(i); else TRG.open.delete(i); });
    return;
  }
  const ed = e.target.closest("[data-trgedit]"); if (ed) { trgEditOpen(ed); return; }
  if (e.target.closest("[data-trgcancel]")) { e.target.closest(".tg-edit").remove(); return; }
  if (e.target.closest("[data-trgsave]")) { trgSave(e.target.closest(".tg-edit")); return; }
  const au = e.target.closest("[data-trgauto]"); if (au) { trgAuto(au.dataset.trgauto); return; }
  const ai = e.target.closest("[data-trgai]");
  if (ai) {
    const row = TRG.info.rows.find((x) => x.part === +ai.dataset.trgai);
    $("#sortDlg").close();
    qaAgentAsk(`설비 '${row.name}'(${row.prefab}, 설비 ${row.part}, 출력 ${row.outs.map((o) => o.dev + " " + o.name).join(", ")})을 설계가 쓰지 않는다. 곁의 센서·스위치 가운데 무엇으로 움직일지 정해 설계에 넣고 돌려서 확인할 것.`, `${row.name}의 움직이는 조건 정하기`);
    return;
  }
  if (e.target.closest("[data-pacego]")) { paceGo(+$("#sortDlg [data-paceval]").value || null); return; }
});
document.addEventListener("toggle", (e) => {                 // 펼친 설비를 기억(조건을 바꿔 다시 그려도 그대로)
  const d = e.target; if (!d?.matches?.("#sortDlg details.tg-row")) return;
  const i = +d.dataset.trgcard; if (d.open) TRG.open.add(i); else TRG.open.delete(i);
}, true);
document.addEventListener("change", (e) => {
  if (!e.target.closest("#sortDlg")) return;
  if (e.target.matches("[data-paceauto]")) lsSet("gx_pace_auto", e.target.checked ? "1" : "0");
  else if (e.target.matches('[data-tgf="type"]')) trgEditSync(e.target.closest(".tg-edit"));
});
document.addEventListener("input", (e) => {
  if (!e.target.matches?.("#sortDlg [data-trgq]")) return;
  TRG.q = e.target.value; clearTimeout(TRG.t);
  TRG.t = setTimeout(async () => { await eqTrigRender(true); const i = $("#sortDlg [data-trgq]"); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }, 250);
});
