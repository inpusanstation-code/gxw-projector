/* 이 앱만의 화면 코드. 공통 부품(api, toast, AskBox, Keys, aiStream…)은 common.js에 있다. */

const LEVELS = { beginner: "초급", intermediate: "중급", advanced: "고급" };

/* ---------------- 화면 이동 ---------------- */
function show(view) {
  if (!$(`#view-${view}`)) view = "home";
  document.body.dataset.view = view;
  $$(".view").forEach((el) => (el.hidden = el.id !== `view-${view}`));
  $$("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.view === view));
  if (S.settings.last_view !== view) { S.settings.last_view = view; api("save_settings", { last_view: view }); }
}
$("#tabs").addEventListener("click", (e) => { const b = e.target.closest("button[data-view]"); if (b) show(b.dataset.view); });
$("#logoBtn").addEventListener("click", () => show("home"));
$("#homeCards").addEventListener("click", (e) => {
  const c = e.target.closest(".card");
  if (!c) return;
  if (c.dataset.go) show(c.dataset.go);
  if (c.dataset.ask !== undefined) AskBox.open();
  if (c.dataset.open === "settings") openSettings();
  if (c.dataset.open === "file") openFile();
});

/* ---------------- 위 막대: AI 연결·설명 수준 ---------------- */
function renderTop(r) {
  if (r?.ai_label) $("#aiLabel").textContent = r.ai_label;
  if (r && "ai_local" in r) $("#aiWhere").textContent = r.ai_local ? "로컬" : "클라우드";
  $("#levelLabel").textContent = LEVELS[S.settings.level] || "초급";
}
$("#aiChip").addEventListener("click", () => openSettings());
$("#levelChip").addEventListener("click", () => {
  $$("#levelDlg [data-level]").forEach((b) => b.classList.toggle("on", b.dataset.level === S.settings.level));
  $("#levelDlg").showModal();
});
$("#levelDlg").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-level]");
  if (!b) return;
  await saveSettings({ level: b.dataset.level });
  $("#levelDlg").close();
});
$("#guideBtn").addEventListener("click", () => $("#guideDlg").showModal());
$("#settingsBtn").addEventListener("click", () => openSettings());
document.addEventListener("click", (e) => { if (e.target.closest("dialog [data-close]")) e.target.closest("dialog").close(); });

async function saveSettings(patch) {
  const r = await api("save_settings", patch);
  if (!r?.ok) return null;
  S.settings = r.settings;
  applyTheme(S.settings.theme);
  renderTop(r);
  return r;
}

/* ---------------- 설정 창 ---------------- */
let KEYS = {};
function fillSettings() {
  const s = S.settings;
  $("#sProvider").value = s.provider;
  $$("#settingsDlg .pv").forEach((el) => (el.hidden = el.dataset.pv !== s.provider));
  $$("#settingsDlg [data-set]").forEach((el) => { el.value = String(s[el.dataset.set] ?? ""); });
  $$("#settingsDlg [data-model]").forEach((sel) => {
    const cur = s[sel.dataset.model] || "";
    if (![...sel.options].some((o) => o.value === cur)) sel.innerHTML = cur ? `<option>${esc(cur)}</option>` : `<option value="">(목록을 불러오세요)</option>`;
    sel.value = cur;
  });
  $$("#settingsDlg .keyst").forEach((el) => { const k = KEYS[el.dataset.key]; el.textContent = k?.set ? `저장됨 ${k.masked}${k.source !== "keyring" ? ` (${k.source})` : ""}` : ""; });
  initClearables($("#settingsDlg"));
}
function openSettings() { fillSettings(); $("#aiTestOut").textContent = ""; $("#settingsDlg").showModal(); }
$("#sProvider").addEventListener("change", async (e) => { await saveSettings({ provider: e.target.value }); fillSettings(); });
$("#settingsDlg").addEventListener("change", async (e) => {
  const el = e.target;
  if (el.dataset.set) {
    const v = el.type === "number" ? +el.value : el.value === "true" ? true : el.value === "false" ? false : el.value;
    await saveSettings({ [el.dataset.set]: v });
    if (el.dataset.set === "theme") applyTheme(v);
  } else if (el.dataset.model) {
    await saveSettings({ [el.dataset.model]: el.value });
  } else if (el.dataset.keyin) {
    const r = await api("set_key", el.dataset.keyin, el.value);
    if (r?.ok) { KEYS = r.keys; el.value = ""; fillSettings(); toast("키를 저장했습니다"); }
  }
});
$("#settingsDlg").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-refresh]");
  if (!b) return;
  b.disabled = true;
  const r = await api("list_models", b.dataset.refresh);
  b.disabled = false;
  const sel = b.parentElement.querySelector("select");
  const cur = S.settings[sel.dataset.model];
  if (!r?.models?.length) { toast("모델 목록을 받지 못했습니다. 키·주소를 확인하세요.", true); return; }
  sel.innerHTML = r.models.map((m) => `<option ${m === cur ? "selected" : ""}>${esc(m)}</option>`).join("");
  if (!r.models.includes(cur)) await saveSettings({ [sel.dataset.model]: sel.value });
});
$("#aiTest").addEventListener("click", async () => {
  const out = $("#aiTestOut");
  out.innerHTML = `<span class="spin"></span> 시험하는 중…`;
  AI_PENDING++;
  const r = await api("ai_test");
  AI_PENDING--;
  out.textContent = r?.ok ? `연결됨 — 답: ${r.reply}` : `실패: ${r?.error || "알 수 없음"}`;
});

/* ================================================================ 프로젝트 ================================================================ */
const P = { proj: null, state: null, sel: null, zoom: 1, mapDraft: null, mapDirty: false };

async function openFile() {
  const r = await api("open_dialog");
  if (r?.ok && r.project) loadedProject(r);
}
async function openPath(path) {
  const r = await api("open_project", path);
  if (r?.ok) loadedProject(r);
  else { const s = await api("init"); if (s?.settings) { S.settings = s.settings; renderRecent(); } }
}
/* 프로젝트 내용이 바뀌었을 때(열기·편집 적용·코드 배우기) 모든 화면을 다시 그린다 — 지금 화면은 그대로 */
function refreshProject(project) {
  P.proj = project;
  $("#fileLabel").textContent = P.proj.title.split("/")[0].trim();
  $("#fileChip").title = `${P.proj.path}\n(Ctrl+O 다른 파일 열기)`;
  $("#cpuLabel").textContent = [P.proj.cpu, `${P.proj.instructions.length} STEPS`].filter(Boolean).join(" · ");
  const ps = $("#progSel");
  ps.hidden = (P.proj.programs || []).length < 2;
  ps.innerHTML = (P.proj.programs || []).map((n) => `<option ${n === P.proj.program ? "selected" : ""}>${esc(n)}</option>`).join("");
  $("#editedTag").hidden = !P.proj.edited;
  $("#editedTag").textContent = P.proj.edited ? (P.proj.edit_saved ? "편집본" : "편집됨 · 저장 안 함") : "";
  $("#devList").dataset.sig = "";
  drawLadder(); renderIL(); renderMap();
}
function loadedProject(r) {
  P.sel = null; P.mapDraft = null; P.mapDirty = false;
  if (r.settings) S.settings = r.settings;
  refreshProject(r.project);
  closeEditor(true);
  renderRecent(); fillFio();
  if (P.proj.unknown?.length) toast(`해석하지 못한 명령 ${P.proj.unknown.length}종: ${P.proj.unknown.join(", ")} — 실행 때 건너뜁니다`, true, 7000);
  else toast(`열었습니다: ${P.proj.title} (${P.proj.instructions.length}스텝)`);
  show("ladder");
}
$("#fileChip").addEventListener("click", openFile);
document.addEventListener("click", (e) => { if (e.target.closest("button[data-open='file']") && !e.target.closest(".card")) openFile(); });

function renderRecent() {
  const ul = $("#recent"), rec = S.settings.recent || [];
  if (!rec.length) { ul.innerHTML = `<li class="empty">아직 연 파일이 없습니다.</li>`; return; }
  ul.innerHTML = rec.map((r) => `<li class="rec"><button class="rec-open" data-path="${esc(r.path)}"><b>${esc(r.title)}</b><small>${esc(r.path)}</small></button><span class="note">${esc(r.at || "")}</span><button class="btn ghost small" data-forget="${esc(r.path)}" title="목록에서 빼기">✕</button></li>`).join("");
}
$("#recent").addEventListener("click", async (e) => {
  const o = e.target.closest("[data-path]"), f = e.target.closest("[data-forget]");
  if (o) openPath(o.dataset.path);
  if (f) { const r = await api("forget_recent", f.dataset.forget); if (r?.settings) { S.settings = r.settings; renderRecent(); } }
});

/* ================================================================ 래더 그리기 ================================================================
   파이썬(ladder.layout_rung)이 격자 좌표를 준다: contact(x,y,i) · hline(x,y,w) · vline(x,y1,y2) · coil(x,y,i).
   출력(코일)은 모든 회로에서 오른쪽 끝에 맞춰 그린다(GX Works처럼). */
const CW = 118, RH = 64, LEFT = 70, COILW = 220, TOPPAD = 14;
const CMPS = ["<>", ">=", "<=", "=", ">", "<"];
const CMP_RE = /^(LD|AND|OR)(D|E|ED|\$)?(=|<>|>=|<=|>|<)$/;
const isCmp = (op) => CMP_RE.test(op);
const svgEl = (tag, attrs, text) => {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  if (text != null) el.textContent = text;
  return el;
};
const devName = (d) => P.proj?.mapping?.names?.[d] || "";

function drawLadder() {
  const svg = $("#ladder"), pr = P.proj;
  $("#ladderEmpty").hidden = !!pr; svg.toggleAttribute("hidden", !pr);
  svg.innerHTML = "";
  if (!pr) return;
  const maxCols = Math.max(2, ...pr.rungs.map((r) => r.cols));
  const railR = LEFT + maxCols * CW + COILW;
  let y0 = TOPPAD;
  const midY = (top, y) => top + y * RH + RH * 0.62;
  const X = (x) => LEFT + x * CW;
  P.rungTops = [];
  for (const r of pr.rungs) {
    const g = svgEl("g", { class: "rung", "data-first": r.first });
    const h = r.rows * RH;
    const first = pr.instructions[r.first];
    g.append(svgEl("rect", { class: "rung-bg", x: 2, y: y0 + 2, width: railR + 12, height: h - 4, rx: 10 }));
    g.append(svgEl("rect", { class: "step-bg", x: 8, y: midY(y0, 0) - 10, width: LEFT - 20, height: 20, rx: 10 }));
    g.append(svgEl("text", { class: "step", x: 8 + (LEFT - 20) / 2, y: midY(y0, 0) + 4, "text-anchor": "middle" }, r.first));
    if (first.kind === "label") {
      const lb = first.op.replace(/:$/, "");
      g.append(svgEl("rect", { class: "label-bg", x: LEFT - 30, y: midY(y0, 0) - 12, width: 56, height: 24, rx: 6 }));
      g.append(svgEl("text", { class: "label-txt", x: LEFT - 2, y: midY(y0, 0) + 4, "text-anchor": "middle" }, lb));
      svg.append(g); P.rungTops.push([r.first, y0]); y0 += h; continue;
    }
    if (first.kind === "end") {
      g.append(svgEl("line", { class: "wire", x1: LEFT, y1: midY(y0, 0), x2: railR - COILW + 40, y2: midY(y0, 0) }));
      g.append(svgEl("rect", { class: "fbox", x: railR - COILW + 40, y: midY(y0, 0) - 13, width: COILW - 56, height: 26, rx: 3 }));
      g.append(svgEl("text", { class: "ftxt", x: railR - COILW / 2 + 12, y: midY(y0, 0) + 4, "text-anchor": "middle" }, "END"));
      svg.append(g); P.rungTops.push([r.first, y0]); y0 += h; continue;
    }
    for (const it of r.items) {
      if (it.t === "hline") g.append(svgEl("line", { class: "wire", x1: X(it.x), y1: midY(y0, it.y), x2: X(it.x + it.w), y2: midY(y0, it.y) }));
      else if (it.t === "vline") g.append(svgEl("line", { class: "wire", x1: X(it.x), y1: midY(y0, it.y1), x2: X(it.x), y2: midY(y0, it.y2) }));
      else if (it.t === "contact") g.append(drawContact(pr.instructions[it.i], it.i, X(it.x), midY(y0, it.y)));
      else if (it.t === "coil") {
        const yy = midY(y0, it.y);
        if (it.x === 0 || it.x < maxCols) g.append(svgEl("line", { class: "wire feed", "data-coil": it.i, x1: X(Math.min(it.x, r.cols)), y1: yy, x2: X(maxCols), y2: yy }));
        g.append(drawCoil(pr.instructions[it.i], it.i, X(maxCols), yy, railR));
      }
    }
    for (const e of r.errors || []) g.append(svgEl("text", { class: "bad-txt", x: LEFT + 6, y: y0 + h - 4 }, "⚠ " + e));
    svg.append(g);
    P.rungTops.push([r.first, y0]);
    y0 += h;
  }
  svg.prepend(svgEl("line", { class: "rail", x1: LEFT, y1: 0, x2: LEFT, y2: y0 + TOPPAD }));
  svg.append(svgEl("line", { class: "rail", x1: railR, y1: 0, x2: railR, y2: y0 + TOPPAD }));
  svg.setAttribute("viewBox", `0 0 ${railR + 16} ${y0 + TOPPAD * 2}`);
  applyZoom(railR + 16, y0 + TOPPAD * 2);
  markSelected();
}
function applyZoom(w, h) {
  const svg = $("#ladder");
  w = w ?? +svg.dataset.w; h = h ?? +svg.dataset.h;
  svg.dataset.w = w; svg.dataset.h = h;
  svg.setAttribute("width", w * P.zoom); svg.setAttribute("height", h * P.zoom);
  $("#zoomPct").textContent = Math.round(P.zoom * 100) + "%";
}
function drawContact(ins, i, x, y) {
  const g = svgEl("g", { class: "el contact", "data-i": i });
  const cx = x + CW / 2;
  if (isCmp(ins.op)) {
    const [, , typ = "", c] = ins.op.match(CMP_RE);
    g.append(svgEl("line", { class: "wire", x1: x, y1: y, x2: x + 10, y2: y }), svgEl("line", { class: "wire", x1: x + CW - 10, y1: y, x2: x + CW, y2: y }));
    g.append(svgEl("rect", { class: "cbox", x: x + 10, y: y - 13, width: CW - 20, height: 26, rx: 3 }));
    const label = `${typ}${c} ${ins.args.join(" ")}`;
    const ta = { class: "ctxt", x: cx, y: y + 4, "text-anchor": "middle" };
    if (label.length > 13) Object.assign(ta, { textLength: CW - 28, lengthAdjust: "spacingAndGlyphs" });
    g.append(svgEl("text", ta, label));
    g.dataset.dev = "";
    return g;
  }
  const dev = ins.args[0] || "";
  g.dataset.dev = dev;
  g.append(svgEl("line", { class: "wire", x1: x, y1: y, x2: cx - 9, y2: y }), svgEl("line", { class: "wire", x1: cx + 9, y1: y, x2: x + CW, y2: y }));
  g.append(svgEl("rect", { class: "hit", x: cx - 9, y: y - 14, width: 18, height: 28 }));
  g.append(svgEl("line", { class: "pin", x1: cx - 9, y1: y - 14, x2: cx - 9, y2: y + 14 }), svgEl("line", { class: "pin", x1: cx + 9, y1: y - 14, x2: cx + 9, y2: y + 14 }));
  const op = ins.op;
  if (/^(LDI|ANI|ORI)$|I$/.test(op) && op !== "INV") g.append(svgEl("line", { class: "pin", x1: cx - 9, y1: y + 14, x2: cx + 9, y2: y - 14 }));
  if (/P(I)?$/.test(op) && !/^(MEP)$/.test(op)) g.append(svgEl("text", { class: "edge", x: cx, y: y + 5, "text-anchor": "middle" }, "↑"));
  if (/F(I)?$/.test(op)) g.append(svgEl("text", { class: "edge", x: cx, y: y + 5, "text-anchor": "middle" }, "↓"));
  if (["INV", "MEP", "MEF", "EGP", "EGF"].includes(op)) { g.innerHTML = ""; g.append(svgEl("line", { class: "wire", x1: x, y1: y, x2: x + CW, y2: y }), svgEl("text", { class: "edge", x: cx, y: y - 6, "text-anchor": "middle" }, op === "INV" ? "／" : /P$/.test(op) ? "↑" : "↓")); return g; }
  g.append(svgEl("text", { class: "dev", x: cx, y: y - 22, "text-anchor": "middle" }, dev));
  const nm = devName(dev);
  if (nm) g.append(svgEl("text", { class: "cmt", x: cx, y: y + 28, "text-anchor": "middle" }, nm.length > 14 ? nm.slice(0, 13) + "…" : nm));
  return g;
}
function drawCoil(ins, i, x, y, railR) {
  const g = svgEl("g", { class: "el coil" + (ins.known === false ? " unknown" : ""), "data-i": i });
  const w = railR - x;
  if (ins.op === "OUT") {
    const dev = ins.args[0] || "", cx = x + w / 2;
    g.dataset.dev = /^[TC]\d/.test(dev) ? "" : dev;
    g.append(svgEl("line", { class: "wire", x1: x, y1: y, x2: cx - 14, y2: y }), svgEl("line", { class: "wire", x1: cx + 14, y1: y, x2: railR, y2: y }));
    g.append(svgEl("path", { class: "cbar", d: `M${cx - 8} ${y - 14} Q${cx - 16} ${y} ${cx - 8} ${y + 14} M${cx + 8} ${y - 14} Q${cx + 16} ${y} ${cx + 8} ${y + 14}` }));
    g.append(svgEl("rect", { class: "hit", x: cx - 16, y: y - 14, width: 32, height: 28 }));
    g.append(svgEl("text", { class: "dev", x: cx, y: y - 22, "text-anchor": "middle" }, dev + (ins.args[1] ? "  " + ins.args.slice(1).join(" ") : "")));
    const nm = devName(dev);
    if (nm) g.append(svgEl("text", { class: "cmt", x: cx, y: y + 28, "text-anchor": "middle" }, nm));
    return g;
  }
  g.dataset.dev = "";
  g.append(svgEl("line", { class: "wire", x1: x, y1: y, x2: x + 12, y2: y }), svgEl("line", { class: "wire", x1: railR - 12, y1: y, x2: railR, y2: y }));
  g.append(svgEl("rect", { class: "fbox", x: x + 12, y: y - 13, width: w - 24, height: 26, rx: 3 }));
  g.append(svgEl("text", { class: "ftxt", x: x + w / 2, y: y + 4, "text-anchor": "middle" }, [ins.op, ...ins.args].join("  ")));
  return g;
}
function markSelected() { $$("#ladder .rung").forEach((g) => g.classList.toggle("sel", +g.dataset.first === P.sel)); $("#askRung").disabled = P.sel == null; }

/* 누르기: 회로 번호 → 회로 고르기, 접점/코일 → 비트 ON/OFF */
$("#ladder").addEventListener("click", async (e) => {
  const el = e.target.closest(".el"), rung = e.target.closest(".rung");
  if (el?.dataset.dev && /^(X|Y|M|L|B|F|SM|V)[0-9A-F]+$/i.test(el.dataset.dev)) {
    const dev = el.dataset.dev, cur = !!P.state?.bits?.[dev];
    await api("plc_write", dev, !cur);
    pollState(true);
    return;
  }
  if (rung) { P.sel = +rung.dataset.first === P.sel ? null : +rung.dataset.first; markSelected(); }
});
$("#zoomIn").onclick = () => { P.zoom = Math.min(2, P.zoom + 0.1); applyZoom(); };
$("#zoomOut").onclick = () => { P.zoom = Math.max(0.5, P.zoom - 0.1); applyZoom(); };
$("#ladderWrap").addEventListener("wheel", (e) => { if (!e.ctrlKey || !P.proj) return; e.preventDefault(); e.stopPropagation(); P.zoom = Math.min(2, Math.max(0.5, P.zoom - Math.sign(e.deltaY) * 0.1)); applyZoom(); }, { passive: false, capture: true });
$("#ldFind").addEventListener("input", (e) => {
  const q = e.target.value.trim().toUpperCase();
  $$("#ladder .el").forEach((el) => el.classList.remove("found"));
  if (!q || !P.proj) return;
  const hits = [];
  P.proj.instructions.forEach((ins, i) => { if (ins.args.some((a) => a === q || a.startsWith(q))) hits.push(i); });
  hits.forEach((i) => $$(`#ladder .el[data-i="${i}"]`).forEach((el) => el.classList.add("found")));
  const first = $("#ladder .el.found");
  if (first) first.scrollIntoView({ block: "center", behavior: "smooth" });
});
async function askRung() {
  if (P.sel == null) { toast("회로 왼쪽 번호를 눌러 회로를 먼저 고르세요"); return; }
  const r = await api("rung_text", P.sel);
  if (r?.ok) AskBox.open({ context: r.text });
}
$("#askRung").addEventListener("click", askRung);

/* ================================================================ PLC 실행 · 상태 ================================================================ */
async function setRun(run) { await api("plc_run", run); pollState(true); }
$("#runBtn").addEventListener("click", () => setRun(!P.state?.running));
$("#plcChip").addEventListener("click", () => (P.proj ? setRun(!P.state?.running) : openFile()));
$("#resetBtn").addEventListener("click", async () => { await api("plc_reset"); pollState(true); toast("모든 장치를 0으로 돌렸습니다"); });

let pollTimer = 0;
async function pollState(once = false) {
  clearTimeout(pollTimer);
  if (window.pywebview?.api?.plc_state && !document.hidden) {
    try { const r = await window.pywebview.api.plc_state(); if (r?.ok) { P.state = r.state; paintState(); } } catch (e) { /* 다음에 다시 */ }
  }
  if (!once) pollTimer = setTimeout(pollState, P.state?.running || P.state?.link ? 150 : 500);
  else pollTimer = setTimeout(pollState, 150);
}
function paintState() {
  const st = P.state;
  const running = !!st?.running;
  $("#plcDot").className = "dot " + (running ? "on" : "off");
  $("#plcLabel").textContent = !st ? "PLC" : running ? "실행 중" : "정지";
  $("#runIcon").textContent = running ? "■" : "▶";
  $("#runText").textContent = running ? "정지" : "실행";
  $("#runBtn").classList.toggle("running", running);
  $("#plcChip").classList.toggle("live", running);

  const link = st?.link;
  $("#fioChip").classList.toggle("live", !!link?.connected);
  $("#fioDot").className = "dot " + (!link ? "off" : link.connected ? "on" : "warn");
  const opc = st?.opc;
  const parts = [link && (link.connected ? "Modbus" : "Modbus…"), opc?.running && "OPC UA"].filter(Boolean);
  $("#fioLabel").textContent = parts.length ? parts.join(" + ") + " 연결" : "연결 없음";
  if (opc?.running) { $("#fioDot").className = "dot on"; $("#fioChip").classList.add("live"); }
  const os = $("#oStatus");
  os.innerHTML = `<span class="dot ${opc?.running ? "on" : "off"}"></span> ${opc?.running ? `켜짐 · 태그 ${opc.tags}개` : "꺼짐"}`;
  $("#oEndpoint").hidden = !opc?.running; $("#oUrl").textContent = opc?.endpoint || "";
  $("#oError").hidden = !opc?.error; $("#oError").textContent = opc?.error || "";
  const fs = $("#fStatus");
  if (fs) fs.innerHTML = `<span class="dot ${!link ? "off" : link.connected ? "on" : "warn"}"></span> ${!link ? "연결 안 됨" : link.connected ? `연결됨 (${esc(link.host)}:${link.port})` : "다시 연결 중…"}`;
  const fe = $("#fError");
  if (fe) { fe.hidden = !link?.error; fe.textContent = link?.error ? `연결 오류: ${link.error} — 2초마다 다시 시도합니다` : ""; }
  if (!st) return;
  $("#scanInfo").textContent = `스캔 ${st.scan.toLocaleString()} · ${st.scan_ms} ms`;
  // 래더 칠하기
  $$("#ladder .contact").forEach((g) => {
    const i = g.dataset.i, v = st.contacts[i];
    g.classList.toggle("on", v === true);
    if (v === undefined && g.dataset.dev) {        // 아직 한 번도 안 돈 접점은 장치 값으로
      const ins = P.proj.instructions[i]; const b = !!st.bits[g.dataset.dev];
      g.classList.toggle("on", /^(LDI|ANI|ORI)$/.test(ins.op) ? !b : b);
    }
  });
  $$("#ladder .coil").forEach((g) => {
    const dev = g.dataset.dev;
    g.classList.toggle("on", dev ? !!st.bits[dev] : st.power[g.dataset.i] === true);
  });
  $$("#ladder .feed").forEach((w) => w.classList.toggle("on", st.power[w.dataset.coil] === true));
  paintDevices(st);
  paintMapValues(st);
}
function paintDevices(st) {
  const box = $("#devList");
  const bits = Object.keys(st.bits).filter((k) => !/^SM40[0-2]$/.test(k)).sort(devSort);
  const words = Object.keys(st.words).sort(devSort);
  const sig = bits.join() + "|" + words.join();
  if (box.dataset.sig !== sig) {
    box.dataset.sig = sig;
    const grp = {};
    for (const b of bits) (grp[b.match(/^[A-Z]+/)[0]] ||= []).push(b);
    box.innerHTML = Object.entries(grp).map(([d, list]) => `<div class="dgrp"><h4>${d}</h4><div class="bits">${list.map((b) => `<button class="bit" data-bit="${b}" title="${esc(devName(b) || b)}">${b}</button>`).join("")}</div></div>`).join("")
      + (words.length ? `<div class="dgrp"><h4>워드</h4>${words.map((w) => `<label class="word"><span>${w}${devName(w) ? ` <small>${esc(devName(w))}</small>` : ""}</span><input type="number" data-word="${w}"></label>`).join("")}</div>` : "");
  }
  $$(".bit", box).forEach((b) => b.classList.toggle("on", !!st.bits[b.dataset.bit]));
  $$("input[data-word]", box).forEach((inp) => { if (document.activeElement !== inp) inp.value = st.words[inp.dataset.word] ?? 0; });
  $("#warnList").innerHTML = st.warnings?.length ? `<h4>알림</h4>` + st.warnings.map((w) => `<p class="note bad-note">${esc(w)}</p>`).join("") : "";
}
const devSort = (a, b) => {
  const [, da, na] = a.match(/^([A-Z]+)([0-9A-F]+)$/) || [, a, "0"], [, db, nb] = b.match(/^([A-Z]+)([0-9A-F]+)$/) || [, b, "0"];
  const order = ["X", "Y", "M", "L", "B", "F", "SM", "TS", "CS", "D", "W", "R", "TN", "CN", "SD"];
  const oa = order.indexOf(da), ob = order.indexOf(db);
  if (da !== db) return (oa < 0 ? 99 : oa) - (ob < 0 ? 99 : ob) || da.localeCompare(db);
  const hex = ["X", "Y", "B", "W"].includes(da);
  return parseInt(na, hex ? 16 : 10) - parseInt(nb, hex ? 16 : 10);
};
$("#devList").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-bit]");
  if (b) { await api("plc_write", b.dataset.bit, !b.classList.contains("on")); pollState(true); }
});
$("#devList").addEventListener("keydown", async (e) => {
  const inp = e.target.closest("input[data-word]");
  if (inp && e.key === "Enter") { await api("plc_write", inp.dataset.word, Math.trunc(+inp.value || 0)); inp.blur(); pollState(true); }
});

/* ================================================================ I/O 매핑 · Factory IO ================================================================ */
const MAP_SECTS = [
  ["inputs", "센서 → PLC (디지털)", "Factory IO Inputs 번호", "X 등 비트"],
  ["outputs", "PLC → 액추에이터 (디지털)", "Factory IO Coils 번호", "Y·M 등 비트"],
  ["input_registers", "아날로그 센서 → PLC", "Input Register 번호", "D 등 워드"],
  ["holding_registers", "PLC → 아날로그 액추에이터", "Holding Register 번호", "D 등 워드"],
];
function fillFio() {
  const s = S.settings;
  $("#oHost").value = s.opc_host || "127.0.0.1"; $("#oPort").value = s.opc_port ?? 4840;
  $("#fHost").value = s.fio_host || "127.0.0.1"; $("#fPort").value = s.fio_port ?? 502; $("#fUnit").value = s.fio_unit ?? 1; $("#fScan").value = s.scan_ms ?? 20;
  initClearables($("#view-io"));
}
$("#fConnect").addEventListener("click", async () => {
  if (!P.proj) { toast("먼저 프로젝트를 여세요", true); return; }
  if (P.mapDirty) { const ok = await saveMap(); if (!ok) return; }
  const b = $("#fConnect"); b.disabled = true; b.innerHTML = `<span class="spin"></span> 연결하는 중…`;
  const r = await api("fio_connect", { fio_host: $("#fHost").value.trim() || "127.0.0.1", fio_port: +$("#fPort").value || 502, fio_unit: +$("#fUnit").value || 1, scan_ms: +$("#fScan").value || 20 });
  b.disabled = false; b.textContent = "연결";
  if (r?.ok) { S.settings = r.settings; toast("Factory IO에 연결했습니다. ▶ 실행(F5)을 누르면 PLC가 돕니다."); }
  pollState(true);
});
$("#fDisconnect").addEventListener("click", async () => { await api("fio_disconnect"); pollState(true); });
$("#fioChip").addEventListener("click", () => show("io"));

function renderMap() {
  const grid = $("#mapGrid");
  if (!P.proj) { grid.innerHTML = `<p class="note">프로젝트를 열면 프로그램에서 쓰는 장치로 매핑 표를 자동으로 채웁니다.</p>`; return; }
  const m = P.mapDraft || JSON.parse(JSON.stringify(P.proj.mapping));
  P.mapDraft = m;
  m.names ||= {};
  grid.innerHTML = MAP_SECTS.map(([k, title, addrH, devH]) => {
    const rows = Object.entries(m[k] || {}).sort((a, b) => a[1] - b[1]);
    return `<div class="panel map" data-sect="${k}"><h3>${title} <small>${rows.length}개</small></h3>
      <table><thead><tr><th>${devH}</th><th>${addrH}</th><th>이름(메모)</th><th>지금 값</th><th></th></tr></thead><tbody>
      ${rows.map(([dev, addr]) => `<tr data-dev="${esc(dev)}"><td><input type="text" data-f="dev" value="${esc(dev)}"></td><td><input type="number" data-f="addr" min="0" value="${addr}"></td><td><input type="text" data-f="name" value="${esc(m.names[dev] || "")}" placeholder="예: 시작 버튼"></td><td class="val" data-val="${esc(dev)}">-</td><td><button class="btn ghost small" data-del title="빼기">✕</button></td></tr>`).join("")}
      </tbody></table><button class="btn small" data-add>+ 줄 추가</button></div>`;
  }).join("");
  $("#mapDirty").hidden = !P.mapDirty;
}
function readMapDraft() {
  const m = { names: {} };
  for (const [k] of MAP_SECTS) {
    m[k] = {};
    $$(`.map[data-sect="${k}"] tbody tr`, $("#mapGrid")).forEach((tr) => {
      const dev = $("[data-f=dev]", tr).value.trim().toUpperCase(), addr = $("[data-f=addr]", tr).value, name = $("[data-f=name]", tr).value.trim();
      if (!dev) return;
      m[k][dev] = addr === "" ? 0 : +addr;
      if (name) m.names[dev] = name;
    });
  }
  return m;
}
function markMapDirty() { P.mapDirty = true; P.mapDraft = readMapDraft(); $("#mapDirty").hidden = false; }
$("#mapGrid").addEventListener("input", markMapDirty);
$("#mapGrid").addEventListener("click", (e) => {
  const sect = e.target.closest(".map")?.dataset.sect;
  if (!sect) return;
  if (e.target.closest("[data-del]")) { e.target.closest("tr").remove(); markMapDirty(); renderMap(); }
  if (e.target.closest("[data-add]")) {
    const m = readMapDraft(), used = Object.values(m[sect]);
    const next = used.length ? Math.max(...used) + 1 : 0;
    const base = sect === "inputs" ? "X" : sect === "outputs" ? "Y" : "D";
    let n = 0; const fmt = (i) => base === "D" ? `D${i}` : `${base}${i.toString(16).toUpperCase()}`;
    while (fmt(n) in m[sect]) n++;
    m[sect][fmt(n)] = next;
    P.mapDraft = m; P.mapDirty = true; renderMap();
    const rows = $$(`.map[data-sect="${sect}"] tbody tr`); rows.find((tr) => tr.dataset.dev === fmt(n))?.querySelector("input")?.focus();
  }
});
async function saveMap() {
  const r = await api("save_mapping", readMapDraft());
  if (!r?.ok) return false;
  P.proj.mapping = r.mapping; P.mapDraft = null; P.mapDirty = false;
  renderMap(); drawLadder(); $("#devList").dataset.sig = ""; pollState(true);
  toast("매핑을 저장하고 적용했습니다");
  return true;
}
$("#mapSave").addEventListener("click", saveMap);
$("#mapAuto").addEventListener("click", async () => {
  const r = await api("reset_mapping");
  if (!r?.ok) return;
  P.proj.mapping = r.mapping; P.mapDraft = null; P.mapDirty = false; renderMap(); drawLadder(); toast("프로그램에서 쓰는 장치로 다시 채웠습니다");
});
function paintMapValues(st) {
  $$("#mapGrid [data-val]").forEach((td) => {
    const d = td.dataset.val;
    if (d in st.bits) { td.textContent = st.bits[d] ? "ON" : "OFF"; td.className = "val " + (st.bits[d] ? "on" : ""); }
    else if (d in st.words) { td.textContent = st.words[d]; td.className = "val"; }
  });
}

/* ---------------- OPC UA ---------------- */
$("#connTabs").addEventListener("click", (e) => {
  const b = e.target.closest("[data-conn]");
  if (!b) return;
  $$("#connTabs button").forEach((x) => x.classList.toggle("on", x === b));
  $$("[data-connpane]").forEach((el) => (el.hidden = el.dataset.connpane !== b.dataset.conn));
});
$("#oStart").addEventListener("click", async () => {
  if (!P.proj) { toast("먼저 프로젝트를 여세요", true); return; }
  const b = $("#oStart"); b.disabled = true; b.innerHTML = `<span class="spin"></span> 켜는 중…`;
  const r = await api("opc_start", { opc_host: $("#oHost").value, opc_port: +$("#oPort").value || 4840 });
  b.disabled = false; b.textContent = "서버 켜기";
  if (r?.ok) { S.settings = r.settings; toast(`OPC UA 서버를 켰습니다: ${r.opc.endpoint}`); }
  pollState(true);
});
$("#oStop").addEventListener("click", async () => { await api("opc_stop"); pollState(true); });
$("#oCopy").addEventListener("click", async () => {
  const url = $("#oUrl").textContent;
  try { await navigator.clipboard.writeText(url); toast("주소를 복사했습니다"); }
  catch (e) { const r = document.createRange(); r.selectNodeContents($("#oUrl")); getSelection().removeAllRanges(); getSelection().addRange(r); toast("주소를 골라 두었습니다 — Ctrl+C로 복사하세요"); }
});

/* ---------------- 프로그램 고르기 ---------------- */
$("#progSel").addEventListener("change", async (e) => {
  const r = await api("open_program", e.target.value);
  if (r?.ok) { P.sel = null; refreshProject(r.project); toast(`프로그램: ${r.project.program}`); }
});
$("#editedTag").addEventListener("click", () => { show("il"); openEditor(); });

/* ================================================================ 명령어 목록 ================================================================ */
function renderIL() {
  const pr = P.proj, tb = $("#ilTable");
  if (!pr) { tb.innerHTML = ""; $("#ilInfo").textContent = ""; return; }
  $("#ilInfo").textContent = `${pr.instructions.length}스텝 · 회로 ${pr.rungs.length}개${pr.unknown.length ? ` · 해석 못 한 명령 ${pr.unknown.length}종` : ""}`;
  const starts = new Set(pr.rungs.map((r) => r.first));
  const unsup = new Set((pr.unsupported || []).map((u) => u.i));
  tb.innerHTML = `<thead><tr><th>스텝</th><th>명령</th><th>장치</th><th>이름</th></tr></thead><tbody>` + pr.instructions.map((ins, i) =>
    `<tr class="${starts.has(i) ? "rstart" : ""} ${ins.known === false ? "unknown" : ""} ${unsup.has(i) && ins.known !== false ? "unsup" : ""}" data-i="${i}"><td>${i}</td><td>${esc(ins.op)}</td><td>${esc(ins.args.join("  "))}</td><td class="note">${ins.known === false ? `<button class="btn small soft" data-teach="${i}">알려 주기</button>` : unsup.has(i) ? "시뮬레이터가 모르는 명령 — 건너뜀" : esc(ins.args.map(devName).filter(Boolean).join(", "))}</td></tr>`).join("") + "</tbody>";
}
$("#ilFind").addEventListener("input", (e) => {
  const q = e.target.value.trim().toUpperCase();
  $$("#ilTable tbody tr").forEach((tr) => (tr.hidden = !!q && !tr.textContent.toUpperCase().includes(q)));
});
$("#view-il").addEventListener("click", async (e) => {
  const tb = e.target.closest("[data-teach]");
  if (tb) {
    const ins = P.proj.instructions[+tb.dataset.teach];
    $("#teachCode").textContent = ins.op.replace(/^\?/, ""); $("#teachStep").textContent = tb.dataset.teach; $("#teachArgs").textContent = ins.args.join(" ") || "(없음)";
    $("#teachMn").value = ""; $("#teachDlg").showModal(); $("#teachMn").focus();
    return;
  }
  const b = e.target.closest("[data-export]");
  if (!b) return;
  const r = await api("export_file", b.dataset.export);
  if (r?.ok && r.path) toast(`저장했습니다: ${r.path}`);
});

/* ---------------- 모르는 코드 가르치기 · CSV로 배우기 ---------------- */
async function teachOk() {
  const r = await api("teach_opcode", $("#teachCode").textContent, $("#teachMn").value);
  if (!r?.ok) return;
  $("#teachDlg").close();
  refreshProject(r.project);
  toast(`기억했습니다: ${Object.entries(r.learned).map(([k, v]) => `${k} = ${v}`).join(", ")}`);
}
$("#teachOk").addEventListener("click", teachOk);
$("#teachMn").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); teachOk(); } });
$("#learnCsv").addEventListener("click", async () => {
  const r = await api("learn_from_csv");
  if (!r?.ok || r.cancel) return;
  refreshProject(r.project);
  const n = Object.keys(r.learned || {}).length;
  toast(n ? `명령 코드 ${n}개를 배웠습니다` + (r.problems?.length ? ` (확인할 점 ${r.problems.length}개: ${r.problems[0]})` : "") : (r.problems?.[0] || "새로 배울 코드가 없습니다"), !!r.problems?.length && !n, 7000);
});

/* ---------------- 편집 ---------------- */
let edTimer = 0, edDirty = false;
let INS_LOADED = false;
async function loadInsList() {
  if (INS_LOADED) return;
  const r = await api("instruction_list");
  if (!r?.ok) return;
  INS_LOADED = true;
  $("#insCount").textContent = `(${r.supported.length}개)`;
  $("#insList").innerHTML = r.supported.map((n) => `<code>${esc(n)}</code>`).join(" ") + `<p class="note">건너뛰는 명령: ${r.noop.map(esc).join(" ")}</p>`;
}
async function openEditor() {
  if (!P.proj) { toast("먼저 프로젝트를 여세요", true); return; }
  const r = await api("il_text");
  if (!r?.ok) return;
  $("#edText").value = r.text; edDirty = false;
  $("#ilView").hidden = true; $("#editor").hidden = false; $("#editBtn").hidden = true;
  $("#edText").focus();
  checkEditor(); loadInsList();
}
function closeEditor(force = false) {
  if (!force && edDirty && !confirm("적용하지 않은 편집이 있습니다. 닫을까요?")) return;
  $("#ilView").hidden = false; $("#editor").hidden = true; $("#editBtn").hidden = false; edDirty = false;
}
async function checkEditor() {
  const r = await api("check_il", $("#edText").value);
  if (!r?.ok) return;
  const box = $("#edCheck");
  const items = [...r.errors.map((e) => `<li class="bad">${esc(e)}</li>`), ...r.unsupported.map((e) => `<li class="warn">${esc(e)} — 시뮬레이션 때 건너뜀</li>`)];
  box.innerHTML = `<div class="ed-stat"><b>${r.steps}</b> 스텝 ${items.length ? `· 확인할 점 <b>${items.length}</b>` : `· <span class="okc">문제 없음</span>`}${edDirty ? ` · <span class="warnc">적용 안 됨</span>` : ""}</div>` + (items.length ? `<ul>${items.join("")}</ul>` : "");
}
$("#edText").addEventListener("input", () => { edDirty = true; clearTimeout(edTimer); edTimer = setTimeout(checkEditor, 350); });
$("#edText").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && e.ctrlKey) { e.preventDefault(); applyEdit(); }
  if (e.key === "Tab") { e.preventDefault(); document.execCommand("insertText", false, "  "); }
});
async function applyEdit() {
  const r = await api("apply_il", $("#edText").value);
  if (!r?.ok) return;
  edDirty = false; P.sel = null;
  refreshProject(r.project); checkEditor();
  toast(`적용했습니다 — ${r.project.instructions.length}스텝으로 시뮬레이션 중${r.project.edit_saved ? "" : " (저장하려면 [편집본 저장])"}`);
}
$("#editBtn").addEventListener("click", openEditor);
$("#edApply").addEventListener("click", applyEdit);
$("#edClose").addEventListener("click", () => closeEditor());
$("#edSave").addEventListener("click", async () => {
  if (edDirty) await applyEdit();
  const r = await api("save_edit");
  if (r?.ok) { refreshProject(r.project); toast("편집본을 저장했습니다 — 다음에 이 파일을 열면 편집본으로 열립니다 (원본 .gxw는 그대로)", false, 5000); }
});
$("#edRevert").addEventListener("click", async () => {
  if (!confirm("파일에서 읽은 원래 프로그램으로 되돌릴까요? 저장한 편집본도 지워집니다.")) return;
  const r = await api("revert_il");
  if (!r?.ok) return;
  refreshProject(r.project);
  const t = await api("il_text"); if (t?.ok) $("#edText").value = t.text;
  edDirty = false; checkEditor(); toast("원래 프로그램으로 되돌렸습니다");
});

/* ---------------- .gxw로 저장 ---------------- */
async function gxwPlanShow() {
  const r = await api("gxw_plan");
  if (!r?.ok) return null;
  const pl = r.plan, box = $("#gxwPlan");
  const items = [...pl.errors.map((e) => `<li class="bad">${esc(e)}</li>`), ...pl.notes.map((e) => `<li class="warn">${esc(e)}</li>`)];
  box.innerHTML = `<div class="ed-stat">${pl.ok ? `<span class="okc">쓸 수 있음</span>` : `<span class="warnc">아직 쓸 수 없음</span>`} · 코드 ${pl.bytes}바이트${pl.notes.length ? ` · 확인 안 된 점 ${pl.notes.length}` : ""}</div>` + (items.length ? `<ul>${items.join("")}</ul>` : "");
  $("#gxwGo").disabled = !pl.ok;
  return r;
}
$("#gxwExport").addEventListener("click", async () => {
  if (!P.proj) { toast("먼저 프로젝트를 여세요", true); return; }
  const r = await gxwPlanShow();
  if (!r) return;
  if (!$("#gxwTemplate").value) $("#gxwTemplate").value = r.template || "";
  $("#gxwProgram").value = r.program || "MAIN";
  $("#gxwDlg").showModal();
});
$("#gxwPick").addEventListener("click", async () => { const r = await api("pick_template"); if (r?.template) $("#gxwTemplate").value = r.template; });
$("#gxwGo").addEventListener("click", async () => {
  const b = $("#gxwGo"); b.disabled = true; b.innerHTML = `<span class="spin"></span> 저장하는 중…`;
  const r = await api("export_gxw", $("#gxwTemplate").value, $("#gxwProgram").value.trim() || "MAIN");
  b.disabled = false; b.textContent = "새 .gxw 저장";
  if (r?.ok && r.path) { $("#gxwDlg").close(); toast(`저장했습니다: ${r.path} (${r.steps}스텝, 다시 읽어 확인함)`, false, 6000); }
});
$("#trainCsv").addEventListener("click", async () => {
  const r = await api("training_csv");
  if (r?.ok && r.path) toast(`학습용 CSV를 저장했습니다: ${r.path}`, false, 5000);
});

/* ---------------- 업데이트 (GitHub에서 실시간) ----------------
   파이썬이 켤 때·30분마다 확인해 onUpdateInfo로 알려 준다. 창으로 돌아오면(포커스) 한 번 더 묻는다(5분 안에는 다시 안 감). */
const UPD = { info: null, ready: null, busy: false };
function updPaint() {
  const i = UPD.info, ready = UPD.ready;
  const has = !!(ready || i?.available);
  $("#updDot").hidden = !has;
  $("#updBtn").title = ready ? "업데이트를 받았습니다 — 다시 시작" : i?.available ? `새 버전: ${i.msg || i.latest}` : i?.error ? `업데이트 확인 실패: ${i.error}` : "업데이트 확인";
  if (!$("#updDlg").open) return;
  const head = $("#updHead"), list = $("#updList");
  if (ready) {
    head.innerHTML = `<b class="okc">받았습니다</b> — ${ready.restart ? "다시 시작하면 새 판으로 돕니다" : "화면을 다시 읽었습니다"} <code>${esc(ready.sha || "")}</code>`;
    list.innerHTML = "";
  } else if (!i) {
    head.innerHTML = `<span class="spin"></span> 확인하는 중…`; list.innerHTML = "";
  } else if (i.error) {
    head.innerHTML = `<b class="bad-note">확인하지 못했습니다</b><br><span class="note">${esc(i.error)}</span>`; list.innerHTML = "";
  } else if (!i.available) {
    head.innerHTML = `<b>최신 버전입니다</b> <code>${esc(i.current)}</code> · ${esc(i.msg || "")}`; list.innerHTML = "";
  } else {
    head.innerHTML = `<b>새 버전이 있습니다</b> <code>${esc(i.current || "?")}</code> → <code>${esc(i.latest)}</code> · ${i.kind === "web" ? "화면만 바뀜(다시 시작 없이)" : "다시 시작 필요"}${i.deps ? " · 패키지도 맞춤" : ""}`;
    list.innerHTML = (i.commits || []).map((c) => `<li><code>${esc(c.sha)}</code> ${esc(c.msg)} <small>${esc((c.date || "").slice(0, 10))}</small></li>`).join("");
  }
  $("#updNote").textContent = i?.note || "";
  $("#updGo").hidden = !i?.available || !!ready || UPD.busy;
  $("#updRestart").hidden = !(ready && ready.restart);
}
async function updCheck(force) {
  const r = await api("update_check", !!force);
  if (r?.ok) { UPD.info = r.info; UPD.ready = r.ready; updPaint(); }
  return r;
}
window.onUpdateInfo = (r) => {
  const was = UPD.info?.latest;
  UPD.info = r.info; UPD.ready = r.ready; updPaint();
  if (r.info?.available && r.info.latest !== was) toast(`새 버전이 있습니다: ${r.info.msg || r.info.latest} — 🔔를 누르세요`, false, 6000);
};
window.onUpdateProgress = (m) => { const p = $("#updProg"); p.hidden = false; p.innerHTML = `<span class="spin"></span> ${esc(m)}`; };
window.onUpdateDone = (res) => {
  UPD.busy = false; $("#updProg").hidden = true;
  if (!res.ok) { toast(res.error || "업데이트하지 못했습니다", true, 7000); updPaint(); return; }
  if (res.nothing) { toast("이미 최신 버전입니다"); updCheck(true); return; }
  UPD.ready = res; UPD.info = null;
  if (!res.restart) { toast("화면을 새 판으로 다시 읽습니다"); setTimeout(() => location.reload(), 800); return; }
  toast("새 판을 받았습니다 — [다시 시작]을 누르면 적용됩니다", false, 6000);
  updPaint();
};
async function openUpdate() {
  $("#updProg").hidden = !UPD.busy;
  const st = await api("update_state");
  if (st?.ok) { UPD.ready = st.ready; UPD.busy = st.busy; $("#updMode").textContent = `지금 판 ${st.current || "?"} · ${st.mode === "git" ? "git으로 받음" : "토큰으로 zip 받음"}`; }
  $("#updDlg").showModal(); updPaint();
  if (!UPD.ready) updCheck(true);
}
$("#updBtn").addEventListener("click", openUpdate);
$("#updRecheck").addEventListener("click", () => { UPD.info = null; updPaint(); updCheck(true); });
$("#updCheckNow").addEventListener("click", () => { $("#settingsDlg").close(); openUpdate(); });
$("#updGo").addEventListener("click", async () => {
  if (P.state?.running && !confirm("PLC가 돌고 있습니다. 업데이트를 받는 동안에도 돌지만, 다시 시작하면 멈춥니다. 계속할까요?")) return;
  UPD.busy = true; updPaint(); window.onUpdateProgress("시작하는 중…");
  const r = await api("update_apply");
  if (!r?.ok) { UPD.busy = false; $("#updProg").hidden = true; updPaint(); }
});
$("#updRestart").addEventListener("click", async () => {
  $("#updRestart").disabled = true; $("#updRestart").textContent = "다시 시작하는 중…";
  await api("update_restart");
});
let updFocusAt = 0;
function updOnReturn() {
  if (document.hidden || !S.settings.update_auto || Date.now() - updFocusAt < 60000) return;
  updFocusAt = Date.now();
  if (KEYS.github_token?.set) updCheck(false);
}
window.addEventListener("focus", updOnReturn);
document.addEventListener("visibilitychange", updOnReturn);

/* ---------------- 단축키 ---------------- */
Keys.on("*", "`", () => AskBox.open());
Keys.on("*", "alt+1", () => show("home"));
Keys.on("*", "alt+2", () => show("ladder"));
Keys.on("*", "alt+3", () => show("io"));
Keys.on("*", "alt+4", () => show("il"));
Keys.on("*", "alt+h", () => show("home"));
Keys.on("*", "f1", () => $("#guideDlg").showModal());
Keys.on("*", "ctrl+o", openFile);
Keys.on("*", "f5", () => P.proj && setRun(!P.state?.running));
Keys.on("*", "alt+i", () => (AskBox.isOpen() ? AskBox.focusInput() : Keys.mode() === "ladder" ? $("#ldFind").focus() : AskBox.open()));
Keys.on("ladder", "alt+q", askRung);
Keys.on("ladder", "ctrl+f", () => $("#ldFind").focus());
Keys.on("il", "ctrl+f", () => $("#ilFind").focus());
Keys.on("il", "ctrl+e", () => ($("#editor").hidden ? openEditor() : $("#edText").focus()));
for (const [k, d] of [["num8", -1], ["num2", 1]]) Keys.on("*", k, () => { const el = mainScroller(); if (el) el.scrollBy({ top: d * el.clientHeight * 0.4, behavior: "smooth" }); });

/* ---------------- 시작 ---------------- */
onReady(async () => {
  const r = await api("init");
  if (!r) return;
  S.settings = r.settings;
  KEYS = r.keys;
  applyTheme(S.settings.theme);
  applyFontScale(S.settings.font_scale);
  renderTop(r);
  initClearables();
  renderRecent(); renderMap(); fillFio();
  if (r.project) refreshProject(r.project);
  show(S.settings.start_view === "last" ? S.settings.last_view : r.project ? "ladder" : "home");
  pollState();
  if (!r.keyring) toast("keyring이 없어 API 키를 안전하게 저장할 수 없습니다 — run.bat으로 실행하세요", true, 6000);
});
