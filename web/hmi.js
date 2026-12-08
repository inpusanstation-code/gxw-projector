/* HMI · SCADA 화면 (hmiscada.py) — 래더와 공장 I/O로 앱이 만든 조작 패널·감시 화면. 값은 plc_state(P.state)로, 버튼은 hmi_press로 소프트 PLC에 쓴다.
   [편집]: 끌어서 옮기기 · 오른쪽 아래 귀퉁이로 크기 · 누르면 오른쪽에 속성 · 위젯·쪽 넣기/빼기 · [자동으로 다시 만들기] · [저장].
   문서 탭 'HMI · SCADA'와 #view-hmi는 이 파일이 만든다(index.html에는 script·link 한 줄씩). */

const HMI = { def: null, kind: "hmi", page: null, edit: false, sel: null, dirty: false, file: "", drag: null, pressed: {} };
const HMI_ROW = 44, HMI_GAP = 6;
const HMI_TYPES = { lamp: "램프", number: "숫자 표시", step: "단계 표시", button: "버튼", switch: "켜고 끄기 스위치", input: "숫자 넣기", rack: "창고 칸", label: "글(제목)" };
const HMI_MODES = { pulse: "누르는 동안 켬 (비트)", cmd: "지령: 값을 쓰고 잠시 뒤 0 (워드)", toggle: "켜고 끄기", set: "숫자 쓰기" };
const HMI_COLORS = { ok: "초록", bad: "빨강", warn: "노랑", accent: "파랑" };

(function hmiInit() {
  const tabs = $("#tabs");
  if (tabs && !tabs.querySelector('[data-view="hmi"]')) {
    const b = document.createElement("button");
    b.dataset.view = "hmi";
    b.innerHTML = `<span class="dt-ic conn"></span><span class="dt-t">HMI · SCADA</span>`;
    tabs.append(b);
  }
  const main = $("#view-il")?.parentElement || $("main");
  if (!main || $("#view-hmi")) return;
  const sec = document.createElement("section");
  sec.className = "view"; sec.id = "view-hmi"; sec.hidden = true;
  sec.innerHTML = `
  <div class="hmi-bar">
    <div class="hmi-seg" role="tablist">
      <button data-hkind="hmi" title="현장의 조작 패널 — 가동·정지·리셋·제작 시작·구역 상태">HMI 조작 패널</button>
      <button data-hkind="scada" title="감시 화면 — 구역 단계·수량·알람·재고 + 웹 SCADA 지령">SCADA 감시 · 지령</button>
    </div>
    <div class="hmi-pages" id="hmiPages"></div>
    <span class="grow"></span>
    <span class="hmi-state" id="hmiState"></span>
    <button class="btn small" id="hmiEditBtn" title="위젯을 옮기고 · 크기를 바꾸고 · 이름·장치를 고칩니다">편집</button>
    <button class="btn small ghost" id="hmiInfoBtn" title="어떻게 만들었는지">ⓘ</button>
  </div>
  <div class="hmi-editbar" id="hmiEditBar" hidden>
    <select id="hmiAddType" title="넣을 위젯">${Object.entries(HMI_TYPES).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select>
    <button class="btn small" id="hmiAdd">＋ 위젯 넣기</button>
    <span class="hmi-sep"></span>
    <button class="btn small" id="hmiPageAdd">＋ 쪽</button>
    <button class="btn small" id="hmiPageRename">쪽 이름</button>
    <button class="btn small" id="hmiPageLeft" title="쪽을 앞으로">◀</button>
    <button class="btn small" id="hmiPageRight" title="쪽을 뒤로">▶</button>
    <button class="btn small" id="hmiPageDel">쪽 지우기</button>
    <span class="hmi-sep"></span>
    <button class="btn small" id="hmiRegen" title="래더·I/O·태그 표로 처음부터 다시 만듭니다(지금 것은 .bak으로 남김)">자동으로 다시 만들기</button>
    <button class="btn small" id="hmiPickTl" title="팀 태그 표(tag_list.csv — hmi·scada 열)를 골라 그것으로 만듭니다">태그 표 고르기…</button>
    <span class="grow"></span>
    <span class="hmi-dirty" id="hmiDirty"></span>
    <button class="btn small" id="hmiRevert">되돌리기</button>
    <button class="btn small primary" id="hmiSave">저장</button>
  </div>
  <div class="hmi-notes" id="hmiNotes" hidden></div>
  <div class="hmi-body">
    <div class="hmi-scroll"><div class="hmi-canvas" id="hmiCanvas"></div></div>
    <aside class="hmi-props" id="hmiProps" hidden></aside>
  </div>`;
  main.append(sec);
  hmiBind();
})();

/* ---------------- 배치도 자리에 HMI · SCADA ----------------
   사용자: "scada hmi 부분은 배치도 위치를 차지할 수 있도록". Factory IO 화면 창(QA에서는 래더 자리에 붙는 창)의 배치도 칸 머리에 [배치도 | HMI · SCADA] —
   HMI · SCADA를 고르면 HMI 탭의 내용(같은 요소 — 처리기·편집 그대로)을 배치도 자리로 옮겨 Factory IO 영상을 보면서 누른다. 다시 [배치도]나 HMI 탭을 열면 제자리로. 고른 것은 gx_map_hmi. */
const HMIMAP = { on: false };
function hmiRoot() { return $("#view-hmi"); }
function hmiMapSlot() {
  const box = $("#fvMapBox"); if (!box) return null;
  let slot = $("#fvHmiSlot");
  if (!slot) {
    slot = document.createElement("div"); slot.id = "fvHmiSlot"; slot.className = "fv-hmislot view-hmi-in"; slot.hidden = true;
    box.append(slot);
    hmiBindBox(slot);
    const bar = $(".sc-mapbar", box);
    if (bar && !$("#fvMapSeg", bar)) {
      const seg = document.createElement("span"); seg.id = "fvMapSeg"; seg.className = "fv-mapseg";
      seg.innerHTML = `<button class="sp-mini on" data-mapseg="map" title="설비 배치도">배치도</button><button class="sp-mini" data-mapseg="hmi" title="이 자리에 HMI 조작 패널 · SCADA 감시를 띄웁니다 — Factory IO 화면을 보면서 누르기">HMI · SCADA 패널</button>`;
      bar.prepend(seg);
      seg.addEventListener("click", (e) => { const b = e.target.closest("[data-mapseg]"); if (b) hmiInMap(b.dataset.mapseg === "hmi"); });
    }
  }
  return slot;
}
function hmiInMap(on, quiet) {
  const slot = hmiMapSlot(), root = hmiRoot(); if (!slot || !root) return;
  HMIMAP.on = !!on;
  if (!quiet) lsSet("gx_map_hmi", on ? "1" : "0");
  const box = $("#fvMapBox");
  box.classList.toggle("hmi-in-map", HMIMAP.on);
  $$("#fvMapSeg [data-mapseg]").forEach((b) => b.classList.toggle("on", (b.dataset.mapseg === "hmi") === HMIMAP.on));
  if (HMIMAP.on) {
    if (!slot.children.length) for (const c of [...root.children]) slot.append(c);    // HMI 탭의 내용을 통째로 옮긴다
    slot.hidden = false;
    hmiOpen();
  } else {
    for (const c of [...slot.children]) root.append(c);                                  // 제자리로
    slot.hidden = true;
  }
}
const hmiShowWas = show;
show = function (view) {
  // QA 중에 Factory IO 화면이 래더 자리에 붙어(qa-dock) 다른 탭을 덮던 것은 app.css가 숨긴다(body.qa-dock:not([data-view="ladder"]) #fioView)
  if (view === "hmi" && HMIMAP.on) hmiInMap(false, true);        // HMI 탭을 열면 내용을 탭으로 돌려놓는다(배치도 자리는 배치도로)
  hmiShowWas(view);
  if (view === "hmi") hmiOpen();
};
const hmiLoadedWas = loadedProject;
loadedProject = function (r) { HMI.def = null; HMI.dirty = false; HMI.sel = null; HMI.page = null; hmiLoadedWas(r); if (!HMIMAP.on && lsGet("gx_map_hmi") === "1" && document.body.dataset.view !== "hmi") hmiInMap(true, true); else if (document.body.dataset.view === "hmi" || HMIMAP.on) hmiOpen(); };
const hmiPaintWas = paintState;
paintState = function () { hmiPaintWas(); if ((document.body.dataset.view === "hmi" || HMIMAP.on) && HMI.def) hmiPaint(); };
setTimeout(() => { hmiMapSlot(); if (lsGet("gx_map_hmi") === "1" && P.proj) hmiInMap(true, true); }, 1200);

async function hmiOpen(force) {
  if (!P.proj) { $("#hmiCanvas").innerHTML = `<div class="hmi-empty">먼저 프로젝트를 여세요.</div>`; $("#hmiPages").innerHTML = ""; return; }
  if (HMI.def && !force) { hmiRender(); return; }
  const r = await api("hmi_get");
  if (!r?.ok) return;
  HMI.def = r.def; HMI.file = r.file; HMI.dirty = false; HMI.sel = null;
  if (r.made) toast("래더와 I/O로 HMI · SCADA 화면을 만들었습니다 — [편집]으로 고칠 수 있습니다", false, 5000);
  hmiPickPage();
  hmiRender();
}

/* 장치가 HMI · SCADA 화면의 어느 메뉴(쪽)의 무엇인지 — 회로 설명(rungnote.js)이 보여 준다(사용자: "hmi의 어떤 메뉴값인지도 설명이 되게"). def → Map(장치 → [{kind, page, wid, text}]) */
const HMI_WHAT = { lamp: "램프", number: "표시값", step: "단계 표시", button: "버튼", switch: "스위치", input: "입력칸", rack: "창고 칸" };
function hmiPlaces(def) {
  const out = new Map(), seen = new Set(), cut = (t) => t.split(/ — | \(/)[0].trim();
  const add = (dev, p, w, label) => {
    const k = `${dev}|${p.id}|${label}`; if (!dev || seen.has(k)) return;
    seen.add(k); if (!out.has(dev)) out.set(dev, []);
    out.get(dev).push({ kind: p.kind, page: p.id, wid: w.id, text: `${p.kind === "scada" ? "SCADA" : "HMI"} › ${p.title} › ${label} ${HMI_WHAT[w.type]}` });
  };
  for (const p of def?.pages || []) for (const w of p.widgets || []) {
    if (!w.dev || !HMI_WHAT[w.type]) continue;
    const base = w.label || w.dev, d = p.widgets.some((o) => o !== w && o.label === w.label) && (w.note || "").includes(" — ") ? cut(w.note.slice(w.note.indexOf(" — ") + 3)) : "";   // 같은 쪽에 같은 이름이 여럿이면 무엇인지까지
    if (w.type === "rack") { for (let i = 0; i < (w.rack?.cols || 9) * (w.rack?.rows || 6); i++) add(hmiWordOf(w.dev, i), p, w, `${base} ${i + 1}번`); continue; }
    add(w.dev, p, w, d ? `${base} (${d})` : base);
  }
  return out;
}
async function hmiGo(pl) {                                     // 그 메뉴를 열고 그 칸을 깜빡인다
  show("hmi");
  if (!HMI.def) await hmiOpen();
  HMI.kind = pl.kind; HMI.page = pl.page; HMI.sel = null; hmiRender();
  const el = $(`#hmiCanvas [data-wid="${CSS.escape(pl.wid)}"]`); if (!el) return;
  el.scrollIntoView({ block: "center" }); el.classList.add("hw-flash"); setTimeout(() => el.classList.remove("hw-flash"), 3200);
}
function hmiPages() { return (HMI.def?.pages || []).filter((p) => p.kind === HMI.kind); }
function hmiCur() { return (HMI.def?.pages || []).find((p) => p.id === HMI.page) || null; }
function hmiPickPage() {
  const ps = hmiPages();
  if (!ps.some((p) => p.id === HMI.page)) HMI.page = ps[0]?.id || null;
}

/* ---------------- 그리기 ---------------- */
function hmiRender() {
  const d = HMI.def;
  $$(".hmi-seg button").forEach((b) => b.classList.toggle("on", b.dataset.hkind === HMI.kind));
  $("#hmiPages").innerHTML = hmiPages().map((p) => `<button class="${p.id === HMI.page ? "on" : ""}" data-hpage="${esc(p.id)}">${esc(p.title)}</button>`).join("")
    || `<span class="note">이 화면에는 쪽이 없습니다${HMI.edit ? " — [＋ 쪽]" : ""}</span>`;
  $("#hmiEditBtn").classList.toggle("primary", HMI.edit);
  $("#hmiEditBtn").textContent = HMI.edit ? "편집 끝" : "편집";
  $("#hmiEditBar").hidden = !HMI.edit;
  $("#hmiDirty").textContent = HMI.dirty ? "● 저장하지 않은 고침" : d?.edited ? "손으로 고친 화면" : "앱이 만든 화면";
  for (const el of [$("#view-hmi"), $("#fvHmiSlot")]) el?.classList.toggle("hmi-editing", HMI.edit);
  const pg = hmiCur(), cols = d?.cols || 12;
  const cv = $("#hmiCanvas");
  // 편집이 아니면 촘촘히(사용자: "버튼 너무 남는 공간이 많다") — 격자 자리 대신 위→아래·왼→오른 차례로 글 길이만큼만, 머리글·창고 칸은 한 줄 통째
  HMI.compact = !HMI.edit;
  cv.classList.toggle("hmi-compact", HMI.compact);
  cv.style.gridTemplateColumns = HMI.compact ? "" : `repeat(${cols}, minmax(0, 1fr))`;
  cv.style.gridAutoRows = HMI.compact ? "" : `${HMI_ROW}px`;
  const rows = Math.max(8, ...((pg?.widgets || []).map((w) => (w.y || 0) + (w.h || 1))), 1) + (HMI.edit ? 3 : 0);
  cv.style.minHeight = HMI.compact ? "" : `${rows * (HMI_ROW + HMI_GAP)}px`;
  const ws = pg ? (HMI.compact ? [...pg.widgets].sort((a, b) => (a.y || 0) - (b.y || 0) || (a.x || 0) - (b.x || 0)) : pg.widgets) : [];
  cv.innerHTML = ws.map(hmiWidgetHTML).join("");
  hmiProps();
  hmiPaint();
}

function hmiWidgetHTML(w) {
  const pos = HMI.compact ? "" : `grid-column:${(w.x || 0) + 1} / span ${w.w || 1};grid-row:${(w.y || 0) + 1} / span ${w.h || 1}`;
  const tip = esc([w.dev, w.tag, w.note].filter(Boolean).join(" · "));
  const cls = `hw hw-${w.type}${HMI.sel === w.id ? " sel" : ""}${w.color ? " c-" + w.color : ""}`;
  const rz = HMI.edit ? `<span class="hw-rz" data-hrz></span>` : "";
  const lab = esc(w.label || w.dev || "");
  let body = "";
  if (w.type === "label") body = `<span class="hw-head">${lab}</span>`;
  else if (w.type === "lamp") body = `<span class="hl-dot"></span><span class="hw-lab">${lab}</span>`;
  else if (w.type === "number") body = `<span class="hw-lab">${lab}</span><b class="hw-val" data-hv>—</b>`;
  else if (w.type === "step") body = `<span class="hw-lab">${lab}</span><b class="hw-val" data-hv>—</b><span class="hw-mean" data-hm></span>`;
  else if (w.type === "button") body = `<button class="hw-btn" data-hpress${w.confirm ? ' data-hconfirm="1"' : ""}>${lab}</button>`;
  else if (w.type === "switch") body = `<button class="hw-btn hw-sw" data-hpress><span class="hl-dot"></span><span>${lab}</span><small data-hv></small></button>`;
  else if (w.type === "input") body = `<span class="hw-lab">${lab}</span><input type="number" step="any" data-hin title="넣고 Enter"><button class="btn small" data-hset>쓰기</button><small class="hw-now" data-hv></small>`;
  else if (w.type === "rack") body = `<span class="hw-lab">${lab}${w.rack?.pick ? ` <small class="note" title="${esc(w.rack.pick)}에 그 번호를 넣습니다">— 찬 칸을 누르면 출고할 칸으로 고릅니다<b data-hpicked></b></small>` : ""}<span class="hr-moves" data-hmoves></span></span><div class="hr-grid" style="grid-template-columns:repeat(${w.rack?.cols || 9},1fr)">${hmiRackCells(w)}</div>`;
  return `<div class="${cls}" data-wid="${esc(w.id)}" style="${pos}" title="${tip}">${body}${rz}</div>`;
}

/* 창고 칸의 값에 붙은 이름(위젯의 '값의 뜻')에 색 이름이 들어 있으면 그 색으로 */
const HMI_COLOR = [[/파랑|파란|blue/i, "blue"], [/초록|green/i, "green"], [/금속|metal/i, "metal"], [/실패|모름/, "bad"]];
function hmiRackCells(w) {
  const r = w.rack || {}, cols = r.cols || 9, rows = r.rows || 6, out = [];
  for (let row = rows; row >= 1; row--)                          // 맨 아래가 1단(팀 문서의 랙 그림과 같게)
    for (let c = 1; c <= cols; c++) {
      const n = (row - 1) * cols + (r.mirror ? cols + 1 - c : c);
      out.push(`<button class="hr-cell" data-hcell="${n}" title="${n}번 칸"><small>${n}</small><b data-hc="${n}"></b></button>`);
    }
  return out.join("");
}

/* 지금 이 창고에서 나가는 · 들어오는 칸 — 화면 정의의 다른 위젯에서 찾는다: '이번에 출고하는 셀 번호' 같은 숫자 + 같은 구역의 단계.
   (사용자: "출고 접수된 칸이 렉의 어디칸인지 알 수 있게") 반환 [{kind out|in, n, on, text}] — out은 끝난 뒤에도 마지막 칸(on = false)을 준다 */
function hmiMoveDefs() {
  if (HMI.moves?.of === HMI.def) return HMI.moves.list;
  const all = [], walk = (x) => { if (Array.isArray(x)) x.forEach(walk); else if (x && typeof x === "object") { if (x.dev && x.type) all.push(x); Object.values(x).forEach(walk); } };
  walk(HMI.def);
  const num = (re) => all.find((w) => w.type === "number" && re.test(`${w.label} ${w.note}`));
  const step = (z) => all.find((w) => w.type === "step" && w.zone === z && /^SC_STEP_Z|시퀀스|zone \d+ 스텝/i.test(`${w.tag} ${w.label}`));
  const list = [];
  const add = (sub, kind, cell, on) => { const st = cell && step(cell.zone); if (st) list.push({ sub, kind, cell: cell.dev, step: st, on }); };
  add(false, "out", num(/출고하는 (셀|칸)/), (v) => v > 0 && v < 900);
  add(false, "in", num(/입고에서 넣을 (셀|칸)/), (v) => v >= 20 && v < 30);
  const both = num(/넣거나 꺼낼 (셀|칸)/);
  add(true, "out", both, (v) => v >= 100 && v < 900);
  add(true, "in", both, (v) => v >= 40 && v < 50);
  HMI.moves = { of: HMI.def, list };
  return list;
}
function hmiRackMoves(w) {
  const r = w.rack || {}, cols = r.cols || 9;
  return hmiMoveDefs().filter((m) => m.sub === !!r.mirror).map((m) => {
    const n = hmiVal(m.cell), v = hmiVal(m.step.dev), on = m.on(v);
    if (n < 1 || n > cols * (r.rows || 6) || (!on && (m.kind === "in" || m.sub))) return null;
    const row = Math.ceil(n / cols), c = (n - 1) % cols + 1;
    return { kind: m.kind, n, on, where: `아래에서 ${row}단 · 왼쪽에서 ${r.mirror ? cols + 1 - c : c}번째`, step: on ? m.step.values?.[String(v)] || "" : "" };
  }).filter(Boolean);
}

/* 장치 값: P.state.bits / words (켜진 비트·0이 아닌 워드만 올 수 있다 — 없으면 0) */
function hmiVal(dev) {
  const st = P.state; if (!st || !dev) return 0;
  const m = /^([A-Z]+)(\d+)\.([0-9A-F])$/i.exec(dev);
  if (m) { const v = +(st.words?.[m[1].toUpperCase() + m[2]] || 0); return (v >> parseInt(m[3], 16)) & 1; }
  if (/^(D|W|R|ZR|SD|TN|CN)\d+$/i.test(dev)) return +(st.words?.[dev] || 0);
  return st.bits?.[dev] ? 1 : 0;
}
function hmiFmt(w, v) {
  if (w.scale) { const dec = Math.max(0, Math.round(Math.log10(w.scale))); return (v / w.scale).toFixed(dec) + (w.unit ? " " + w.unit : ""); }
  return String(v) + (w.unit ? " " + w.unit : "");
}
function hmiWordOf(dev, k) { const m = /^([A-Z]+)(\d+)$/i.exec(dev || ""); return m ? m[1].toUpperCase() + (+m[2] + k) : ""; }

function hmiPaint() {
  const pg = hmiCur(); if (!pg) return;
  const st = P.state;
  $("#hmiState").innerHTML = !st ? "" : st.running ? `<span class="dot on"></span> PLC RUN` : st.stop_reason ? `<span class="stop-why-mini ${esc(st.stop_reason.kind)}" title="${esc(st.stop_reason.detail)}">PLC STOP — ${esc(st.stop_reason.title)}</span>` : `<span class="dot off"></span> PLC STOP — 눌러도 래더가 돌지 않습니다`;
  const byId = {}; for (const w of pg.widgets) byId[w.id] = w;
  for (const el of $$("#hmiCanvas [data-wid]")) {
    const w = byId[el.dataset.wid]; if (!w || w.type === "label") continue;
    const v = hmiVal(w.dev);
    if (w.type === "lamp") el.classList.toggle("on", !!v);
    else if (w.type === "number") { const s = w.values?.[String(v)]; const b = el.querySelector("[data-hv]"); b.textContent = s || hmiFmt(w, v); b.title = s ? `${w.dev} = ${v}` : ""; b.classList.toggle("no", /^거절/.test(s || "")); }
    else if (w.type === "step") {
      el.querySelector("[data-hv]").textContent = String(v);
      el.querySelector("[data-hm]").textContent = w.values?.[String(v)] || (v ? "" : "대기");
      el.classList.toggle("on", !!v); el.classList.toggle("alarm", v >= 900);
    } else if (w.type === "switch") { el.classList.toggle("on", !!v); el.querySelector("[data-hv]").textContent = v ? "켜짐" : "꺼짐"; }
    else if (w.type === "button") el.classList.toggle("on", !!v || !!HMI.pressed[w.id]);
    else if (w.type === "input") el.querySelector("[data-hv]").textContent = `지금 ${hmiFmt(w, v)}`;
    else if (w.type === "rack") for (const c of el.querySelectorAll("[data-hc]")) {
      const cv = hmiVal(hmiWordOf(w.dev, +c.dataset.hc - 1));
      const ct = cv ? w.values?.[String(cv)] || String(cv) : "", cc = HMI_COLOR.find(([re]) => re.test(ct))?.[1] || "";
      c.textContent = ct; c.parentElement.classList.toggle("full", !!cv);
      if (c.dataset.hcol !== cc) { c.dataset.hcol = cc; c.parentElement.dataset.col = cc; }
      c.parentElement.title = `${c.dataset.hc}번 칸 — ${cv ? ct : "빈 칸"}`;
      c.parentElement.classList.toggle("pick", !!w.rack?.pick && hmiVal(w.rack.pick) === +c.dataset.hc);
    }
    if (w.type === "rack") {
      const mv = hmiRackMoves(w), cell = {};
      for (const m of mv) cell[m.n] = m.kind === "out" ? (m.on ? "out" : cell[m.n] || "last") : cell[m.n] === "out" ? "out" : "in";
      for (const c of el.querySelectorAll("[data-hcell]")) { const k = cell[c.dataset.hcell] || ""; if ((c.dataset.mv || "") !== k) c.dataset.mv = k; }
      const box = el.querySelector("[data-hmoves]"), html = mv.map((m) => `<span class="hr-mv ${m.kind}${m.on ? " on" : ""}">${m.kind === "out" ? (m.on ? "출고 중" : "마지막 출고") : "입고 중"} <b>${m.n}번 칸</b> (${m.where})${m.step ? ` — ${esc(m.step)}` : ""}</span>`).join("");
      if (box && box._h !== html) { box._h = html; box.innerHTML = html; }
    }
    if (w.type === "rack" && w.rack?.pick) { const n = hmiVal(w.rack.pick), p = el.querySelector("[data-hpicked]"); if (p) p.textContent = n ? ` · 고른 칸 ${n}번` : ""; }
  }
}

/* ---------------- 누르기 ---------------- */
async function hmiPress(w, value) {
  if (!w?.dev) { toast("장치가 정해지지 않았습니다 — [편집]에서 장치를 넣으세요", true); return; }
  if (w.confirm && !confirm(`'${w.label}'을(를) 누를까요?\n(${w.dev})`)) return;
  const action = w.type === "input" ? { mode: "set" } : (w.action || { mode: w.type === "switch" ? "toggle" : "pulse" });
  const r = await api("hmi_press", { dev: w.dev, action, scale: w.scale || 0, value });
  if (!r?.ok) return;
  if (r.mode === "pulse" || r.mode === "cmd") { HMI.pressed[w.id] = 1; setTimeout(() => { delete HMI.pressed[w.id]; hmiPaint(); }, Math.min(r.ms || 500, 3000)); }
  if (!P.state?.running) toast(P.state?.stop_reason ? `PLC STOP — ${P.state.stop_reason.title}: ${P.state.stop_reason.detail}` : "PLC가 STOP이라 래더가 받지 않습니다 — 온라인 → PLC RUN", true, 5000);
  pollState(true);
}

/* ---------------- 편집 ---------------- */
function hmiFind(id) { return hmiCur()?.widgets.find((w) => w.id === id) || null; }
function hmiTouch() { HMI.dirty = true; $("#hmiDirty").textContent = "● 저장하지 않은 고침"; }
function hmiNewId(p = "w") { const all = new Set((HMI.def.pages || []).flatMap((pg) => [pg.id, ...pg.widgets.map((w) => w.id)])); let n = all.size + 1; while (all.has(p + n)) n++; return p + n; }
const HMI_SIZE = { lamp: [3, 1], number: [3, 1], step: [6, 1], button: [2, 1], switch: [2, 1], input: [3, 1], rack: [12, 8], label: [12, 1] };

function hmiFree(pg, w, h) {
  const cols = HMI.def.cols || 12, used = new Set();
  for (const o of pg.widgets) for (let y = o.y; y < o.y + o.h; y++) for (let x = o.x; x < o.x + o.w; x++) used.add(`${x},${y}`);
  for (let y = 0; y < 400; y++) for (let x = 0; x + w <= cols; x++) {
    let ok = true;
    for (let yy = y; yy < y + h && ok; yy++) for (let xx = x; xx < x + w; xx++) if (used.has(`${xx},${yy}`)) { ok = false; break; }
    if (ok) return [x, y];
  }
  return [0, 0];
}
function hmiAdd(type) {
  const pg = hmiCur(); if (!pg) { toast("먼저 쪽을 만드세요", true); return; }
  const [w, h] = HMI_SIZE[type] || [3, 1], [x, y] = hmiFree(pg, w, h);
  const wd = { id: hmiNewId(), type, x, y, w, h, label: HMI_TYPES[type], dev: "", tag: "", note: "" };
  if (type === "button") wd.action = { mode: "pulse", ms: 500 };
  if (type === "switch") wd.action = { mode: "toggle" };
  if (type === "rack") wd.rack = { cols: 9, rows: 6, mirror: false, pick: "" };
  if (type === "lamp") wd.color = "ok";
  pg.widgets.push(wd); HMI.sel = wd.id; hmiTouch(); hmiRender();
}

function hmiProps() {
  const box = $("#hmiProps"), w = HMI.edit ? hmiFind(HMI.sel) : null;
  box.hidden = !w;
  if (!w) { box.innerHTML = ""; return; }
  const a = w.action || {}, r = w.rack || {};
  const vals = Object.entries(w.values || {}).map(([k, v]) => `${k}=${v}`).join("\n");
  const row = (lab, inner, cls = "") => `<label class="hp-row ${cls}"><span>${lab}</span>${inner}</label>`;
  const has = (...t) => t.includes(w.type);
  box.innerHTML = `<div class="hp-head"><b>위젯</b><span class="grow"></span><button class="btn small ghost" data-hpx="close" title="닫기">✕</button></div>
    ${row("종류", `<select data-hp="type">${Object.entries(HMI_TYPES).map(([k, v]) => `<option value="${k}"${k === w.type ? " selected" : ""}>${v}</option>`).join("")}</select>`)}
    ${row("이름", `<input type="text" data-hp="label" value="${esc(w.label || "")}">`)}
    ${has("label") ? "" : row("장치", `<input type="text" data-hp="dev" value="${esc(w.dev || "")}" placeholder="예: M0 · D100 · X0">`)}
    ${has("lamp") ? row("켜지면 색", `<select data-hp="color">${Object.entries(HMI_COLORS).map(([k, v]) => `<option value="${k}"${k === (w.color || "ok") ? " selected" : ""}>${v}</option>`).join("")}</select>`) : ""}
    ${has("number", "input") ? row("배율", `<input type="number" step="any" data-hp="scale" value="${w.scale || ""}" placeholder="PLC 값 ÷ 배율">`) + row("단위", `<input type="text" data-hp="unit" value="${esc(w.unit || "")}">`) : ""}
    ${has("number", "step") ? row("값의 뜻", `<textarea data-hp="values" rows="4" placeholder="한 줄에 하나: 10=투입">${esc(vals)}</textarea>`) : ""}
    ${has("button", "switch") ? row("누르면", `<select data-hpa="mode">${Object.entries(HMI_MODES).map(([k, v]) => `<option value="${k}"${k === (a.mode || "") ? " selected" : ""}>${v}</option>`).join("")}</select>`)
      + row("쓰는 값", `<input type="number" data-hpa="value" value="${a.value ?? ""}" placeholder="${a.mode === "pulse" ? "1 (0 = 평소 켜진 B접점)" : "1"}">`)
      + (["pulse", "cmd"].includes(a.mode) ? row("시간 (ms)", `<input type="number" data-hpa="ms" value="${a.ms ?? ""}" placeholder="${a.mode === "cmd" ? "1000" : "500"}">`) : "")
      + (a.mode === "cmd" ? row("수락 장치", `<input type="text" data-hpa="ack" value="${esc(a.ack || "")}" placeholder="켜지면 곧바로 0으로 (예: M811)">`) : "")
      + row("누르기 전에 묻기", `<input type="checkbox" data-hp="confirm"${w.confirm ? " checked" : ""}>`, "hp-check") : ""}
    ${has("rack") ? row("열", `<input type="number" data-hpr="cols" value="${r.cols || 9}">`) + row("단", `<input type="number" data-hpr="rows" value="${r.rows || 6}">`)
      + row("좌우 반대", `<input type="checkbox" data-hpr="mirror"${r.mirror ? " checked" : ""}>`, "hp-check")
      + row("누르면 번호를 쓸 곳", `<input type="text" data-hpr="pick" value="${esc(r.pick || "")}" placeholder="예: D9011">`) : ""}
    ${row("폭 · 높이", `<span class="hp-two"><input type="number" data-hp="w" value="${w.w}" min="1"><input type="number" data-hp="h" value="${w.h}" min="1"></span>`)}
    ${w.tag || w.note ? `<div class="hp-note">${esc([w.tag, w.note].filter(Boolean).join(" — "))}</div>` : ""}
    <div class="hp-acts"><button class="btn small" data-hpx="dup">복제</button><button class="btn small" data-hpx="del">지우기 (Del)</button></div>`;
}

function hmiPropChange(el) {
  const w = hmiFind(HMI.sel); if (!w) return;
  const v = el.type === "checkbox" ? el.checked : el.value;
  if (el.dataset.hp) {
    const k = el.dataset.hp;
    if (k === "values") { const o = {}; for (const ln of String(v).split(/\n/)) { const m = /^\s*(-?\d+)\s*[=:]\s*(.+)$/.exec(ln); if (m) o[String(+m[1])] = m[2].trim(); } w.values = o; }
    else if (k === "w" || k === "h") w[k] = Math.max(1, Math.min(+v || 1, k === "w" ? (HMI.def.cols || 12) - w.x : 30));
    else if (k === "scale") { if (+v) w.scale = +v; else delete w.scale; }
    else if (k === "type") {
      w.type = v;
      if (v === "button" && !w.action) w.action = { mode: /^D/i.test(w.dev) ? "cmd" : "pulse" };
      if (v === "switch") w.action = { mode: "toggle" };
      if (v === "rack" && !w.rack) w.rack = { cols: 9, rows: 6, mirror: false, pick: "" };
    } else if (k === "confirm") { if (v) w.confirm = true; else delete w.confirm; }
    else w[k] = k === "dev" ? String(v).trim().toUpperCase() : v;
  } else if (el.dataset.hpa) {
    w.action = w.action || {}; const k = el.dataset.hpa;
    if (v === "" || v == null) delete w.action[k]; else w.action[k] = k === "ack" ? String(v).trim().toUpperCase() : k === "mode" ? v : +v;
  } else if (el.dataset.hpr) {
    w.rack = w.rack || {}; const k = el.dataset.hpr;
    w.rack[k] = k === "mirror" ? !!v : k === "pick" ? String(v).trim().toUpperCase() : Math.max(1, +v || 1);
  }
  hmiTouch();
  const keep = el.dataset.hp || el.dataset.hpa || el.dataset.hpr;
  const pane = $("#hmiCanvas").querySelector(`[data-wid="${CSS.escape(w.id)}"]`);
  if (pane) pane.outerHTML = hmiWidgetHTML(w);
  if (["type", "mode"].includes(keep)) hmiProps();
  hmiPaint();
}

/* 끌어서 옮기기 · 크기 */
function hmiCell(e) {
  const cv = $("#hmiCanvas"), R = cv.getBoundingClientRect(), cols = HMI.def.cols || 12;
  const cw = (R.width + HMI_GAP) / cols, rh = HMI_ROW + HMI_GAP;
  return [(e.clientX - R.left) / cw, (e.clientY - R.top) / rh];
}
function hmiDragStart(e, el) {
  const w = hmiFind(el.dataset.wid); if (!w) return;
  const rz = !!e.target.closest("[data-hrz]");
  const [cx, cy] = hmiCell(e);
  HMI.drag = { w, rz, cx, cy, x: w.x, y: w.y, ww: w.w, hh: w.h, moved: false, el };
  el.setPointerCapture?.(e.pointerId);
  e.preventDefault();
}
function hmiDragMove(e) {
  const d = HMI.drag; if (!d) return;
  const [cx, cy] = hmiCell(e), cols = HMI.def.cols || 12;
  const dx = Math.round(cx - d.cx), dy = Math.round(cy - d.cy);
  if (!dx && !dy && !d.moved) return;
  d.moved = true;
  if (d.rz) { d.w.w = Math.max(1, Math.min(d.ww + dx, cols - d.w.x)); d.w.h = Math.max(1, Math.min(d.hh + dy, 30)); }
  else { d.w.x = Math.max(0, Math.min(d.x + dx, cols - d.w.w)); d.w.y = Math.max(0, d.y + dy); }
  d.el.style.gridColumn = `${d.w.x + 1} / span ${d.w.w}`; d.el.style.gridRow = `${d.w.y + 1} / span ${d.w.h}`;
}
function hmiDragEnd() {
  const d = HMI.drag; HMI.drag = null; if (!d) return;
  HMI.sel = d.w.id;
  if (d.moved) { hmiTouch(); hmiRender(); } else { $$("#hmiCanvas .hw.sel").forEach((x) => x.classList.remove("sel")); d.el.classList.add("sel"); hmiProps(); }
}

async function hmiSave() {
  const r = await api("hmi_save", HMI.def);
  if (!r?.ok) return;
  HMI.def = r.def; HMI.dirty = false; hmiRender(); toast("HMI · SCADA 화면을 저장했습니다 (작업 저장에도 같이 들어갑니다)");
}
async function hmiRegen(pick) {
  if ((HMI.dirty || HMI.def?.edited) && !confirm("지금 화면을 버리고 래더·I/O로 처음부터 다시 만들까요?\n(저장된 것은 .bak으로 남깁니다)")) return;
  const r = await api(pick ? "hmi_pick_taglist" : "hmi_generate");
  if (!r?.ok || r.cancel) return;
  HMI.def = r.def; HMI.dirty = false; HMI.sel = null; hmiPickPage(); hmiRender();
  toast("다시 만들었습니다 — " + (r.def.notes || [])[0], false, 6000);
}

/* 누르기·고르기는 HMI 탭(#view-hmi)과 배치도 자리(#fvHmiSlot) 두 곳에서 받는다 — 단추가 배치도 자리로 옮겨 가면 탭에 건 처리기에 닿지 않았다(사용자: "hmi 버튼들 눌러도 아무 반응이 없잖아") */
function hmiBindBox(sec) {
  if (!sec || sec.dataset.hbound) return;
  sec.dataset.hbound = "1";
  sec.addEventListener("click", async (e) => {
    const k = e.target.closest("[data-hkind]"), p = e.target.closest("[data-hpage]");
    if (k) { HMI.kind = k.dataset.hkind; HMI.sel = null; hmiPickPage(); hmiRender(); return; }
    if (p) { HMI.page = p.dataset.hpage; HMI.sel = null; hmiRender(); return; }
    const x = e.target.closest("[data-hpx]");
    if (x) {
      const pg = hmiCur(), w = hmiFind(HMI.sel);
      if (x.dataset.hpx === "close") HMI.sel = null;
      else if (x.dataset.hpx === "del" && w) { pg.widgets = pg.widgets.filter((o) => o !== w); HMI.sel = null; hmiTouch(); }
      else if (x.dataset.hpx === "dup" && w) { const c = JSON.parse(JSON.stringify(w)); c.id = hmiNewId(); [c.x, c.y] = hmiFree(pg, c.w, c.h); pg.widgets.push(c); HMI.sel = c.id; hmiTouch(); }
      hmiRender(); return;
    }
    if (HMI.edit) return;                                            // 편집 중에는 누르기 대신 고르기
    const wel = e.target.closest("[data-wid]"); if (!wel) return;
    const w = hmiFind(wel.dataset.wid); if (!w) return;
    if (e.target.closest("[data-hpress]")) hmiPress(w);
    else if (e.target.closest("[data-hset]")) { const inp = wel.querySelector("[data-hin]"); if (inp.value !== "") hmiPress(w, inp.value); }
    else if (e.target.closest("[data-hcell]") && w.rack?.pick) {
      const n = +e.target.closest("[data-hcell]").dataset.hcell;
      const r = await api("hmi_press", { dev: w.rack.pick, action: { mode: "set" }, value: n });
      if (r?.ok) { toast(`출고할 칸: ${n}번${hmiVal(hmiWordOf(w.dev, n - 1)) ? " — [출고]를 누르면 나갑니다" : " — 빈 칸입니다"}`); pollState(true); }
    }
  });
  sec.addEventListener("keydown", (e) => {
    const inp = e.target.closest("[data-hin]");
    if (inp && e.key === "Enter" && !HMI.edit) { const w = hmiFind(inp.closest("[data-wid]").dataset.wid); if (w && inp.value !== "") hmiPress(w, inp.value); }
  });
}
function hmiBind() {
  hmiBindBox($("#view-hmi"));
  $("#hmiCanvas").addEventListener("pointerdown", (e) => {
    if (!HMI.edit) return;
    const el = e.target.closest("[data-wid]");
    if (!el) { HMI.sel = null; $$("#hmiCanvas .hw.sel").forEach((x) => x.classList.remove("sel")); hmiProps(); return; }
    hmiDragStart(e, el);
  });
  document.addEventListener("pointermove", hmiDragMove);
  document.addEventListener("pointerup", hmiDragEnd);
  $("#hmiProps").addEventListener("change", (e) => { if (e.target.matches("[data-hp],[data-hpa],[data-hpr]")) hmiPropChange(e.target); });
  $("#hmiProps").addEventListener("input", (e) => { if (e.target.matches('input[type="text"][data-hp="label"]')) hmiPropChange(e.target); });
  $("#hmiEditBtn").addEventListener("click", () => {
    if (HMI.edit && HMI.dirty && confirm("고친 것을 저장할까요?\n[취소] = 저장하지 않고 편집만 끝냄(화면을 다시 읽으면 사라집니다)")) hmiSave();
    HMI.edit = !HMI.edit; if (!HMI.edit) HMI.sel = null; hmiRender();
  });
  $("#hmiInfoBtn").addEventListener("click", () => { const n = $("#hmiNotes"); n.hidden = !n.hidden; n.innerHTML = hmiNotesHTML(); });
  $("#hmiAdd").addEventListener("click", () => hmiAdd($("#hmiAddType").value));
  $("#hmiPageAdd").addEventListener("click", () => {
    const t = prompt("새 쪽 이름", HMI.kind === "hmi" ? "조작" : "감시"); if (!t) return;
    const pg = { id: hmiNewId("p"), kind: HMI.kind, title: t.slice(0, 40), widgets: [] };
    HMI.def.pages.push(pg); HMI.page = pg.id; hmiTouch(); hmiRender();
  });
  $("#hmiPageRename").addEventListener("click", () => { const pg = hmiCur(); if (!pg) return; const t = prompt("쪽 이름", pg.title); if (t) { pg.title = t.slice(0, 40); hmiTouch(); hmiRender(); } });
  $("#hmiPageDel").addEventListener("click", () => {
    const pg = hmiCur(); if (!pg || !confirm(`'${pg.title}' 쪽과 위젯 ${pg.widgets.length}개를 지울까요?`)) return;
    HMI.def.pages = HMI.def.pages.filter((p) => p !== pg); HMI.page = null; hmiPickPage(); hmiTouch(); hmiRender();
  });
  for (const [id, dir] of [["#hmiPageLeft", -1], ["#hmiPageRight", 1]]) $(id).addEventListener("click", () => {
    const ps = HMI.def.pages, pg = hmiCur(); if (!pg) return;
    const same = ps.filter((p) => p.kind === pg.kind), i = same.indexOf(pg), j = i + dir;
    if (j < 0 || j >= same.length) return;
    const a = ps.indexOf(pg), b = ps.indexOf(same[j]); [ps[a], ps[b]] = [ps[b], ps[a]]; hmiTouch(); hmiRender();
  });
  $("#hmiRegen").addEventListener("click", () => hmiRegen(false));
  $("#hmiPickTl").addEventListener("click", () => hmiRegen(true));
  $("#hmiSave").addEventListener("click", hmiSave);
  $("#hmiRevert").addEventListener("click", () => { if (!HMI.dirty || confirm("저장하지 않은 고침을 버릴까요?")) { HMI.def = null; hmiOpen(true); } });
  document.addEventListener("keydown", (e) => {
    if (document.body.dataset.view !== "hmi" || !HMI.edit || !HMI.sel) return;
    if (e.target.closest("input,textarea,select")) return;
    if (e.key === "Delete") { const pg = hmiCur(); pg.widgets = pg.widgets.filter((w) => w.id !== HMI.sel); HMI.sel = null; hmiTouch(); hmiRender(); e.preventDefault(); }
    else if (e.key === "Escape") { HMI.sel = null; hmiRender(); }
  });
}

function hmiNotesHTML() {
  const d = HMI.def || {};
  const src = { taglist: "팀 태그 표(hmi·scada 열)", opc: "OPC 태그 이름 · 장치 이름(짐작)", names: "장치 이름(짐작)" }[d.source] || "—";
  return `<b>어떻게 만들었나</b> — ${esc(src)} · 만든 때 ${esc(d.made_at || "")}${d.saved_at ? ` · 저장 ${esc(d.saved_at)}` : ""}
    <ul>${(d.notes || []).map((n) => `<li>${esc(n)}</li>`).join("")}</ul>
    <div class="note">버튼: 비트는 누르는 동안(0.5초) 켰다가 풀고, 웹 SCADA 지령(D9000~)은 1을 쓰고 수락이 오거나 1초 뒤 0으로 돌립니다. 저장 파일: ${esc(HMI.file)}</div>`;
}
