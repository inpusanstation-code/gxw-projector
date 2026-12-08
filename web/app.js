/* 이 앱만의 화면 코드. 공통 부품(api, toast, AskBox, Keys, aiStream…)은 common.js에 있다. */

const LEVELS = { beginner: "초급", intermediate: "중급", advanced: "고급" };

/* ---------------- 화면 이동 (문서 탭) ---------------- */
function show(view) {
  if (!$(`#view-${view}`)) view = "home";
  document.body.dataset.view = view;
  $$(".view").forEach((el) => (el.hidden = el.id !== `view-${view}`));
  $$("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.view === view));
  $$("#navTree .tn").forEach((n) => n.classList.toggle("sel", n.dataset.view === view && !n.dataset.prog || (view === "ladder" && n.dataset.prog === P.proj?.program)));
  if (S.settings.last_view !== view) { S.settings.last_view = view; api("save_settings", { last_view: view }); }
}
$("#tabs").addEventListener("click", (e) => { const b = e.target.closest("button[data-view]"); if (b) show(b.dataset.view); });
$("#homeCards").addEventListener("click", () => {});
document.addEventListener("click", (e) => { if (e.target.closest("[data-ask]") && S.settings.ai_enabled) AskBox.open(); });

/* ---------------- 메뉴 막대 (GX Works2처럼: 프로젝트 · 편집 · 보기 · 온라인 · 디버그 · 도구 · 도움말) ---------------- */
/* 하던 작업은 그대로 두고 Factory IO 장면 파일만 다른 것으로(다른 곳에서 구조를 고친 장면을 가져왔을 때) — 래더·I/O·설계·흐름도·칸 표를 새 장면 몫으로 가져간다. 설계를 새 구조에 맞추는 일은 하지 않는다. */
async function sceneSwap() {
  if (!P.proj) { toast("먼저 하던 작업을 여세요", true); return; }
  let r = await api("scene_swap", null);
  if (!r || r.cancel) return;
  if (!r.ok) { toast(r.error || "장면을 바꾸지 못했습니다", true, 9000); return; }
  const nm = (p) => String(p || "").split(/[\\/]/).pop();
  if (r.need_choice) {                                         // 같은 설비인데 입출력 주소가 달라진 것이 있다 → 설비를 따라갈지, 주소를 그대로 둘지
    const head = `새 장면(${nm(r.scene)})에서 입출력 주소가 달라진 설비가 ${r.n_moved}개 있습니다(그대로인 것 ${r.n_same}개).\n\n${r.text}\n\n`;
    let mode = null;
    if (confirm(head + "[확인] 설비를 따라가기 (권장) — 래더·설계가 같은 설비를 계속 움직입니다. 그 설비의 장치 번호는 새 주소에 맞게 바뀝니다.\n[취소] 다른 선택(주소 그대로 두기 · 그만두기)")) mode = "follow";
    else if (confirm("주소를 그대로 둘까요?\n\n[확인] 주소 그대로 — 래더는 같은 주소를 계속 씁니다(그 주소에 일부러 다른 설비를 물렸을 때).\n[취소] 장면을 바꾸지 않고 그만두기")) mode = "keep";
    if (!mode) return;
    r = await api("scene_swap", r.scene, mode);
    if (!r?.ok) { toast(r?.error || "장면을 바꾸지 못했습니다", true, 9000); return; }
  }
  const lines = [`장면을 바꿨습니다: ${nm(r.old) || "(없음)"} → ${nm(r.scene)}`, ""];
  lines.push(r.copied?.length ? `그대로 가져온 것: 래더 · I/O 매핑 · ${r.copied.join(" · ")}` : "그대로 둔 것: 래더 · I/O 매핑" + (r.old ? " (설계·흐름도는 이미 같거나 예전 장면에 없었습니다)" : ""));
  if (r.kept?.length) lines.push(`새 장면에 이미 있던 ${r.kept.join(" · ")}은(는) 백업해 두었습니다(.bak-swap-…)`);
  if (r.parts?.new != null) lines.push(`설비 수: ${r.parts.old ?? "?"} → ${r.parts.new}`);
  if (r.added) lines.push(`새 장면에만 있는 입출력 ${r.added}개를 I/O에 더했습니다(있던 것은 그대로)`);
  if (r.missing?.length) lines.push("", `⚠ 설계가 쓰는데 새 장면에 없는 입출력 ${r.missing.length}개: ` + r.missing.slice(0, 8).map((x) => x.dev + (x.name ? `(${x.name})` : "")).join(", ") + (r.missing.length > 8 ? " …" : ""),
    "   → 설계는 그대로 두었습니다. 그 부분은 나중에 AI에게 고치게 하면 됩니다.");
  if (r.mode === "follow") lines.push(`주소가 달라진 설비 ${r.n_moved}개는 설비를 따라갔습니다(장치 ${r.renamed}개를 새 주소에 맞게 옮겨 적음)`, ...(r.notes || []).map((x) => "   · " + x));
  if (r.mode === "keep") lines.push(`주소가 달라진 설비 ${r.n_moved}개 — 주소는 그대로 두었습니다(래더는 같은 주소를 씁니다)`);
  if (r.pruned?.length) lines.push("", `새 장면에서 없어진 설비의 장치만 설계에서 걷어 냈습니다(나머지는 그대로): ` + r.pruned.slice(0, 6).join(" / ") + (r.pruned.length > 6 ? " …" : ""));
  if (r.design_ok !== true && r.design_ok) lines.push("", "⚠ 설계가 아직 새 장면과 안 맞는 곳이 있습니다: " + String(r.design_ok).slice(0, 160));
  lines.push("", "Factory IO를 이 장면으로 다시 열어 연결할까요?");
  try { fvLoadCtl(); fvMapLoad(); designCheck(); } catch (e) { /* 화면 창이 닫혀 있으면 넘어간다 */ }
  try { if (typeof mvFlowLoad === "function") mvFlowLoad(true); } catch (e) { /* */ }
  if (confirm(lines.join("\n"))) fioRefresh(true, false, r.scene);
  else toast(`장면을 ${nm(r.scene)}(으)로 바꿨습니다 — Factory IO는 아직 예전 장면일 수 있습니다`, false, 9000);
}
const MENUS = () => [
  ["프로젝트(P)", [
    ["불러오기… (하던 작업 · 파일)", "Ctrl+O", () => workOpenList()],
    ["작업 저장 (래더 · 연결 · 장면 · 설계 · 흐름도 한꺼번에)", "Ctrl+S", () => workSave(false), !P.proj],
    ["다른 곳에 작업 저장… (USB · 다른 PC로)", "", () => workSave(true), !P.proj],
    ["사본으로 새 작업 만들기…", "Ctrl+Shift+S", () => saveAs(), !P.proj],
    "-",
    ["Factory IO 장면만 바꾸기… (래더 · 설계 · 흐름도는 그대로)", "", () => sceneSwap(), !P.proj],
    ["새로 만들기 — Factory IO 장면에서 래더…", "", () => openSceneDlg()],
    "-",
    ["개별 파일로 내보내기… (장면 · .gxw · CSV · Modbus/OPC 설정 …)", "", () => workExportOpen(), !P.proj],
    "-",
    ["설정…", "", () => openSettings()],
  ]],
  ["편집(E)", [
    ["쓰기 모드", "F2", () => { show("ladder"); setLMode("write"); }, !P.proj, L.mode === "write"],
    ["읽기(모니터) 모드", "Shift+F2 · F3", () => { show("ladder"); setLMode("read"); }, !P.proj, L.mode === "read"],
    "-",
    ["실행 취소", "Ctrl+Z", () => LK["ctrl+z"](), !L.undo.length],
    ["다시 실행", "Ctrl+Y", () => LK["ctrl+y"](), !L.redo.length],
    ["잘라내기", "Ctrl+X", () => LK["ctrl+x"](), L.mode !== "write"],
    ["복사", "Ctrl+C", () => LK["ctrl+c"](), !P.proj],
    ["붙여넣기", "Ctrl+V", () => LK["ctrl+v"](), L.mode !== "write" || !L.clip],
    "-",
    ["줄 삽입", "Shift+Ins", () => LK["shift+insert"](), L.mode !== "write"],
    ["줄 삭제", "Shift+Del", () => LK["shift+delete"](), L.mode !== "write"],
    ["칸 삽입", "Ctrl+Ins", () => LK["ctrl+insert"](), L.mode !== "write"],
    ["칸 삭제", "Ctrl+Del", () => LK["ctrl+delete"](), L.mode !== "write"],
    "-",
    ["변환 — 고친 래더를 바로 적용", "F4", () => convertLadder(), !P.proj || !L.changed],
    ["장치 번호 정리… (D13305 → D330처럼 사람이 쓰는 번호로)", "", () => ladderTidy(), !P.proj],
    ["명령어 편집 (글자)", "Ctrl+E", () => { show("il"); openEditor(); }, !P.proj],
    ["찾기", "Ctrl+F", () => findFocus(), !P.proj],
  ]],
  ["보기(V)", [
    ["확대", "Ctrl+휠↑", () => setZoom(P.zoom + 0.1)],
    ["축소", "Ctrl+휠↓", () => setZoom(P.zoom - 0.1)],
    ["100%", "", () => setZoom(1)],
    "-",
    ["Factory IO 화면 (작은 창)", "", () => fvToggle(), false, !$("#fioView").hidden],
    ["다크 모드", "", () => saveSettings({ theme: document.documentElement.dataset.theme === "dark" ? "light" : "dark" }), false, document.documentElement.dataset.theme === "dark"],
    ["pymodbus 코드 (래더 옆)", "Ctrl+Shift+P", () => codeToggle(), !P.proj, !$("#codePane").hidden],
    ["회로 설명 (래더 오른쪽)", "", () => rnToggle(), !P.proj, typeof RN !== "undefined" && RN.on],
    ["HMI · SCADA 화면 (조작 패널 · 감시)", "", () => show("hmi"), !P.proj, document.body.dataset.view === "hmi"],
    "-",
    ["내비게이션", "", () => togglePane("nav"), false, !$("#navPane").hidden],
    ["워치", "", () => togglePane("watch"), false, !$("#devPanel").hidden],
  ]],
  ["온라인(O)", [
    [P.state?.running ? "PLC STOP" : "PLC RUN", "F5 · Ctrl+F5", () => setRun(!P.state?.running), !P.proj],
    ["커서의 비트 ON/OFF", "Shift+Enter", () => toggleAtCursor(), !P.proj],
    ["장치 초기화", "", () => $("#resetBtn").click(), !P.proj],
    ["강제 모두 풀기", "", () => unforceAll(), !P.state?.forced?.length],
    "-",
    ["Factory IO 다시 열어 연결 · 실행", "", () => fioRefresh(), !P.proj],
    ["연결 설정 (Modbus · OPC UA · I/O)…", "", () => show("io")],
  ]],
  ["도구(T)", [
    ["자동 세팅… (연결·I/O 매핑)", "", () => openAutoSetup(), !P.proj],
    "-",
    ["모르는 명령 코드 검토…", "", () => openSuggest(), !P.proj?.unknown?.length],
    ["CSV로 코드 배우기…", "", () => $("#learnCsv").click(), !P.proj],
    ["학습용 CSV 만들기…", "", () => $("#trainCsv").click()],
    "-",
    ["AI 연결…", "", () => openSettings("aiConnHead")],
  ]],
  ["AI(L)", [
    ["AI 해설 (학습)", "Shift+F1", () => ($("#tutorPane").hidden ? openTutor() : closeTutor()), false, !$("#tutorPane").hidden],
    ["QA 세션 (공장) — 돌리면서 AI와 고치기", "", () => (QA.on ? qaEnd() : qaStart()), !P.proj, QA.on],
    ...(S.settings.ai_enabled ? [["고른 회로 AI 질문", "Alt+Q", () => askRung(), P.sel == null], ["질문 창", "`", () => AskBox.open()]] : []),
    "-",
    ["이 래더의 공정 전체", "", () => openTutor("process"), !P.proj],
    ["고른 회로 설명", "Alt+E", () => openTutor("rung"), P.sel == null],
    ["고른 회로 자세히 설명", "래더 우클릭", () => openTutor("detail"), P.sel == null],
    ["지금 왜 켜졌나 / 안 켜지나", "Alt+W", () => openTutor("why"), P.sel == null],
    ["커서의 장치는 어디에 쓰이나", "", () => openTutor("device"), !P.proj],
    "-",
    ["Modbus 연결 원리", "", () => openTutor("modbus"), !P.proj],
    ["OPC UA 연결 원리", "", () => openTutor("opc"), !P.proj],
    ["Factory IO 부품이 움직이는 원리·조건", "", () => openTutor("factoryio"), !P.proj],
    "-",
    ["이해 확인 문제", "", () => openTutor("quiz"), !P.proj],
    "-",
    ["마지막 수정 되돌리기", "", () => $("#fixUndo").click(), $("#fixUndo").disabled],
  ]],
  ["도움말(H)", [
    ["사용법", "F1", () => $("#guideDlg").showModal()],
    ["업데이트 확인…", "", () => openUpdate()],
  ]],
];
const MB = { open: null, el: null };
function renderMenubar() { $("#menubar").innerHTML = MENUS().map(([n], k) => `<button data-mi="${k}">${esc(n)}</button>`).join(""); }
function openMenu(k) {
  closeMenu();
  const def = MENUS()[k], btn = $(`#menubar [data-mi="${k}"]`);
  const m = document.createElement("div"); m.className = "menu"; m.setAttribute("role", "menu");
  m.innerHTML = def[1].map((it, j) => it === "-" ? "<hr>" : `<button data-j="${j}" ${it[3] ? "disabled" : ""} class="${it[4] ? "chk" : ""}"><span>${esc(it[0])}</span><span class="k">${esc(it[1] || "")}</span></button>`).join("");
  const r = btn.getBoundingClientRect();
  Object.assign(m.style, { left: r.left + "px", top: r.bottom + "px" });
  m.addEventListener("click", (e) => { const b = e.target.closest("[data-j]"); if (!b || b.disabled) return; closeMenu(); def[1][+b.dataset.j][2](); });
  document.body.append(m); btn.classList.add("open"); MB.open = k; MB.el = m;
}
function closeMenu() { MB.el?.remove(); MB.el = null; MB.open = null; $$("#menubar button").forEach((b) => b.classList.remove("open")); }
$("#menubar").addEventListener("mousedown", (e) => { const b = e.target.closest("[data-mi]"); if (!b) return; e.preventDefault(); MB.open === +b.dataset.mi ? closeMenu() : openMenu(+b.dataset.mi); });
$("#menubar").addEventListener("mouseover", (e) => { const b = e.target.closest("[data-mi]"); if (b && MB.open != null && MB.open !== +b.dataset.mi) openMenu(+b.dataset.mi); });
// 바깥을 누르면 닫는다 — pointerdown을 캡처 단계에서(배치도 등은 pointerdown에서 preventDefault·stopPropagation을 해 mousedown이 오지 않았다),
// 그리고 앱이 포커스를 잃을 때도(붙여 둔 Factory IO 진짜 창을 누르면 화면에는 아무 이벤트도 안 온다). 사용자: "바깥 부분을 누르면 자동으로 닫혀야"
document.addEventListener("pointerdown", (e) => { if (MB.el && !e.target.closest(".menu") && !e.target.closest("#menubar")) closeMenu(); }, true);
window.addEventListener("blur", () => { if (MB.el) closeMenu(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && MB.el) { closeMenu(); e.stopPropagation(); } }, true);

/* 도구 모음 단추 */
document.addEventListener("click", (e) => {
  const a = e.target.closest(".toolbar [data-act]");
  if (a) ({ gxw: () => $("#gxwExport").click(), edit: () => { show("il"); openEditor(); }, conn: () => show("io") })[a.dataset.act]?.();
  const x = e.target.closest(".toolbar [data-export]");
  if (x) exportAs(x.dataset.export);
});
async function saveAs() {                                    // 다른 이름으로 저장 — 지금 래더 + I/O 매핑 + 이어진 장면을 새 프로젝트 파일로, 그 파일로 다시 연다
  if (!P.proj) { toast("먼저 프로젝트를 여세요", true); return; }
  if (typeof L !== "undefined" && L.changed && typeof convertLadder === "function" && !(await convertLadder())) return;
  const r = await api("save_as");
  if (!r || r.cancel) return;
  if (!r.ok) { toast(r.error || "저장하지 못했습니다", true, 6000); return; }
  if (r.saved_as) { loadedProject(r); toast(`다른 이름으로 저장했습니다 — ${r.saved_as} (이제 이 파일로 작업합니다 · I/O 매핑·장면 연결도 같이 옮김)`, false, 7000); }
  else if (r.project) { refreshProject(r.project); toast("같은 파일이라 편집본으로 저장했습니다"); }
}
document.addEventListener("keydown", (e) => {                 // Ctrl+Shift+S = 다른 이름으로 저장
  if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "s") { e.preventDefault(); e.stopPropagation(); saveAs(); }
}, true);
async function exportAs(fmt) {
  if (!P.proj) { toast("먼저 프로젝트를 여세요", true); return; }
  const r = await api("export_file", fmt, typeof optOn === "function" && optOn());     // 최적화 옵션(opt.js) — 켜 두면 저장할 때만 더 짧은 판으로
  if (r?.ok && r.path) toast(`저장했습니다: ${r.path}` + (r.opt ? ` — 최적화 판(${r.opt.before.toLocaleString()} → ${r.opt.after.toLocaleString()} 스텝)` : ""), false, 6000);
}

/* 다크 모드 색 고르기(설정 → 화면): 견본을 누르면 그 팔레트로 바로 어둡게 */
function darkPickPaint() {
  const on = document.documentElement.dataset.theme === "dark";
  $$("#darkPick .dark-swatch").forEach((b) => b.classList.toggle("on", on && b.dataset.pal === document.documentElement.dataset.dark));
}
$("#darkPick").addEventListener("click", async (e) => {
  const b = e.target.closest(".dark-swatch");
  if (!b) return;
  await saveSettings({ theme: "dark", dark_style: b.dataset.pal });
  fillSettings(); darkPickPaint();
});

/* 이 PC 브라우저 저장소 (창 크기·열림 기억) */
const lsGet = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };
const lsSet = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* 저장 못 해도 동작엔 지장 없음 */ } };

/* ---------------- pymodbus 코드 창 (래더 옆) ----------------
   파이썬(gxw_ladder/pycode.py)이 지금 래더와 똑같이 동작하는 pymodbus 코드를 만들고, 회로 ↔ 줄 대응을 준다.
   래더 커서를 옮기면 그 회로의 줄이 파랗게(따라가기), 줄을 누르면 래더의 그 명령으로. 색은 VS Code Dark+. */
const CODE = { proj: null, data: null, lines: [] };
const PY_KW = new Set(["def", "class", "lambda", "global", "nonlocal", "and", "or", "not", "in", "is", "None", "True", "False", "pass", "del", "assert", "async", "await"]);
const PY_CTL = new Set(["if", "elif", "else", "for", "while", "return", "import", "from", "as", "try", "except", "finally", "raise", "with", "break", "continue", "yield"]);
const PY_BUILTIN = new Set(["print", "int", "bool", "len", "range", "max", "min", "sum", "abs", "divmod", "enumerate", "sorted", "str", "round", "isinstance", "SystemExit", "KeyboardInterrupt"]);
/* 한 줄씩 색을 입힌다 — 여러 줄 문자열(""" … """)은 줄을 넘어 이어진다 */
function pyHighlight(lines) {
  let inDoc = false;
  const span = (cls, t) => `<span class="${cls}">${esc(t)}</span>`;
  return lines.map((line) => {
    let out = "", k = 0;
    if (inDoc) {
      const e = line.indexOf('"""');
      if (e < 0) return span("py-str", line);
      out += span("py-str", line.slice(0, e + 3)); k = e + 3; inDoc = false;
    }
    const re = /("""|'{3}|[rbfRBF]{0,2}"(?:[^"\\]|\\.)*"|[rbfRBF]{0,2}'(?:[^'\\]|\\.)*'|#.*$|\b\d+(?:\.\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b)/g;
    re.lastIndex = k;
    let m, prevWord = "";
    while ((m = re.exec(line))) {
      out += esc(line.slice(k, m.index));
      const t = m[0];
      if (t === '"""' || t === "'".repeat(3)) {
        const e = line.indexOf(t, m.index + 3);
        if (e < 0) { out += span("py-str", line.slice(m.index)); inDoc = true; k = line.length; break; }
        out += span("py-str", line.slice(m.index, e + 3)); k = e + 3; re.lastIndex = k; continue;
      }
      let cls;
      if (t[0] === "#") cls = t.startsWith("# ⚠") ? "py-com warn" : t.startsWith("# ──") ? "py-com rh" : "py-com";
      else if (/^[rbfRBF]{0,2}["']/.test(t)) cls = "py-str";
      else if (/^\d/.test(t)) cls = "py-num";
      else if (PY_CTL.has(t)) cls = "py-ctl";
      else if (PY_KW.has(t)) cls = "py-kw";
      else if (prevWord === "def") cls = "py-fn";
      else if (prevWord === "class") cls = "py-cls";
      else if (line[re.lastIndex] === "(") cls = PY_BUILTIN.has(t) || /^[a-z_]/.test(t) ? "py-fn" : "py-cls";
      else if (/^[A-Z][A-Z0-9_]*$/.test(t)) cls = "py-const";
      else cls = "py-var";
      out += span(cls, t); k = m.index + t.length;
      if (!/^\s*$/.test(t)) prevWord = t;
    }
    return out + esc(line.slice(k));
  });
}
async function codeLoad() {
  if (!P.proj) return;
  const r = await api("pycode");
  const body = $("#codeBody");
  if (!r?.ok) { body.innerHTML = `<div class="cl"><span class="ln"></span><span class="tx py-com warn">${esc(r?.error || "코드를 만들지 못했습니다")}</span></div>`; return; }
  CODE.proj = P.proj; CODE.data = r;
  CODE.lines = r.code.replace(/\n$/, "").split("\n");
  const html = pyHighlight(CODE.lines);
  body.innerHTML = html.map((h, n) => `<div class="cl" data-ln="${n + 1}"><span class="ln">${n + 1}</span><span class="tx">${h || " "}</span></div>`).join("");
  $("#codeFile").textContent = r.name;
  const bad = r.unsupported || [];
  $("#codeWarn").hidden = !bad.length;
  $("#codeWarn").textContent = bad.length ? `⚠ 옮기지 못한 명령 ${bad.length}개` : "";
  $("#codeWarn").title = bad.map((u) => `스텝 ${u.step} ${u.ins} — ${u.why}`).join("\n");
  codeSync(true);
}
function codeRungOf(i) { return CODE.data?.rungs.find((r) => r.first <= i && i < r.end) || null; }
function codeSync(force = false) {
  if ($("#codePane").hidden || !CODE.data || !L.doc) return;
  if (!force && !$("#codeFollow").checked) return;
  const blk = curBlock(), el = elemAtCursor();
  const i = el?.i ?? blk?.first;
  $$("#codeBody .cl.rung, #codeBody .cl.cur").forEach((c) => c.classList.remove("rung", "cur"));
  if (i == null) return;
  const r = codeRungOf(i);
  if (!r) return;
  const rows = $$("#codeBody .cl").slice(r.line0 - 1, r.line1);
  rows.forEach((c) => c.classList.add("rung"));
  Object.entries(CODE.data.lines).forEach(([ln, k]) => { if (k === el?.i) $(`#codeBody .cl[data-ln="${ln}"]`)?.classList.add("cur"); });
  const box = $("#codeBody"), first = rows[0];
  if (first && (first.offsetTop < box.scrollTop || first.offsetTop > box.scrollTop + box.clientHeight - 60)) box.scrollTop = Math.max(0, first.offsetTop - 60);
}
function codeToggle(on) {
  const pane = $("#codePane"), show_ = on ?? pane.hidden;
  if (show_ && !P.proj) { toast("먼저 프로젝트를 여세요", true); return; }
  pane.hidden = $("#codeSplit").hidden = !show_;
  $("#codeBtn").classList.toggle("on", show_);
  lsSet("gx_code_open", show_ ? "1" : "0");
  if (show_) { if (!document.body.classList.contains("qa-dock")) show("ladder"); if (CODE.proj !== P.proj) codeLoad(); else codeSync(true); }   // QA 중에는 떠 있는 창으로(codefloat.js) — 단계·화면은 그대로
}
$("#codeBtn").addEventListener("click", () => codeToggle());
function codeTheme(t) {                                      // 따뜻한 어둠(warm-dark) ↔ 따뜻한 밝음(warm-light)
  t = t === "warm-light" ? "warm-light" : "warm-dark";
  $("#codePane").dataset.ctheme = t;
  $("#codeTheme").textContent = t === "warm-dark" ? "밝게" : "어둡게";
  lsSet("gx_code_theme", t);
}
$("#codeTheme").addEventListener("click", () => codeTheme($("#codePane").dataset.ctheme === "warm-dark" ? "warm-light" : "warm-dark"));
codeTheme(lsGet("gx_code_theme"));
$("#codeClose").addEventListener("click", () => codeToggle(false));
$("#codeSave").addEventListener("click", () => exportAs("py"));
$("#codeCopy").addEventListener("click", async () => {
  if (!CODE.data) return;
  try { await navigator.clipboard.writeText(CODE.data.code); toast("코드를 복사했습니다"); } catch (e) { toast("복사하지 못했습니다 — [저장…]으로 파일로 받으세요", true); }
});
$("#codeBody").addEventListener("click", (e) => {
  const row = e.target.closest(".cl[data-ln]");
  if (!row || !CODE.data || getSelection().toString()) return;
  const ln = +row.dataset.ln, i = CODE.data.lines[ln];
  if (i != null) { show("ladder"); curToInstr(i); $(`#ladder .el[data-i="${i}"]`)?.scrollIntoView({ block: "center", inline: "nearest" }); codeSync(true); return; }
  const r = CODE.data.rungs.find((x) => x.line0 <= ln && ln <= x.line1);
  if (r) { tutorGoStep(r.step); codeSync(true); }
});
dragSize($("#codeSplit"), (m) => {
  const box = $("#ldSplit").getBoundingClientRect();
  const wpx = Math.min(box.width * 0.75, Math.max(280, box.right - m.clientX));
  document.body.style.setProperty("--code-w", wpx + "px"); lsSet("gx_code_w", wpx);
});
(() => { const w = lsGet("gx_code_w"); if (w) document.body.style.setProperty("--code-w", w + "px"); })();

/* 내비게이션·워치 창: 닫기/보이기, 끌어서 크기 조절(폭·높이는 이 PC 브라우저 저장소에 기억) */
function togglePane(which, on) {
  const el = which === "nav" ? $("#navPane") : $("#devPanel");
  el.hidden = on === undefined ? !el.hidden : !on;
  (which === "nav" ? $("#navSplit") : $("#watchSplit")).hidden = el.hidden;
  lsSet(`gx_${which}_show`, el.hidden ? "0" : "1");
}
$("#navClose").onclick = () => togglePane("nav", false);
$("#watchClose").onclick = () => togglePane("watch", false);
function dragSize(handle, onMove) {
  handle.addEventListener("mousedown", (e) => {
    e.preventDefault();
    const mv = (m) => onMove(m), up = () => { removeEventListener("mousemove", mv); removeEventListener("mouseup", up); document.body.style.cursor = ""; };
    addEventListener("mousemove", mv); addEventListener("mouseup", up);
  });
}
dragSize($("#navSplit"), (m) => { const w = Math.min(520, Math.max(160, m.clientX)); document.body.style.setProperty("--nav-w", w + "px"); lsSet("gx_nav_w", w); });
dragSize($("#watchSplit"), (m) => { const h = Math.min(innerHeight - 220, Math.max(70, innerHeight - m.clientY - 28)); document.body.style.setProperty("--watch-h", h + "px"); lsSet("gx_watch_h", h); });
(() => {
  const w = lsGet("gx_nav_w"), h = lsGet("gx_watch_h");
  if (w) document.body.style.setProperty("--nav-w", w + "px");
  if (h) document.body.style.setProperty("--watch-h", h + "px");
  // 기본은 닫힘(사용자: "네비게이션, 워치 바는 끄는 걸 기본으로") — 보기 메뉴에서 켜면 그때부터 기억한다
  togglePane("nav", lsGet("gx_nav_show") === "1");
  togglePane("watch", lsGet("gx_watch_show") === "1");
})();

/* 내비게이션 트리 (GX Works2 프로젝트 트리처럼) */
const NAV_OPEN = { param: false, pou: true, prg: true };
function renderNav() {
  const pr = P.proj, tree = $("#navTree");
  $("#navHead").textContent = pr ? pr.title.split("/")[0].trim() : "프로젝트";
  const node = (key, ico, label, attrs = "", kids = null, meta = "") =>
    `<li><div class="tn" ${attrs}>${kids ? `<span class="tw" data-tw="${key}">${NAV_OPEN[key] ? "−" : "+"}</span>` : `<span class="tw none"></span>`}<span class="tico ${ico}"></span><span>${esc(label)}</span>${meta}</div>${kids && NAV_OPEN[key] ? `<ul>${kids}</ul>` : ""}</li>`;
  if (!pr) { tree.innerHTML = node("open", "folder", "프로젝트 열기…", 'data-open="file"'); return; }
  const progs = (pr.programs || []).map((n) => node("p_" + n, "prg", n, `data-prog="${esc(n)}"`, null,
    n === pr.program ? `<span class="tmeta">${pr.step_total}스텝</span>${pr.unknown?.length ? `<span class="tbad">모르는 코드 ${pr.unknown.length}</span>` : ""}${pr.edited ? `<span class="tbad">편집됨</span>` : ""}` : "")).join("");
  tree.innerHTML =
    node("param", "param", "파라미터", 'data-view="home"', node("cpu", "param", `PLC 파라미터 (${pr.cpu || "CPU 모름"})`, 'data-view="home"')) +
    node("cmt", "cmt", "전역 디바이스 코멘트", 'data-view="io"') +
    node("pou", "folder", "POU", "", node("prg", "folder", "프로그램", "", progs) + node("il", "prg", "명령 목록 (IL)", 'data-view="il"')) +
    node("dev", "dev", "디바이스 메모리 (워치)", 'data-act="watch"') +
    node("conn", "conn", "연결 대상 (Factory IO · OPC)", 'data-view="io"');
  show(document.body.dataset.view);
}
$("#navTree").addEventListener("click", async (e) => {
  const tw = e.target.closest("[data-tw]");
  if (tw) { NAV_OPEN[tw.dataset.tw] = !NAV_OPEN[tw.dataset.tw]; renderNav(); return; }
  const n = e.target.closest(".tn");
  if (!n) return;
  if (n.dataset.prog) {
    if (n.dataset.prog !== P.proj.program) { const r = await api("open_program", n.dataset.prog); if (r?.ok) { P.sel = null; refreshProject(r.project); } }
    show("ladder"); return;
  }
  if (n.dataset.view) show(n.dataset.view);
  if (n.dataset.act === "watch") togglePane("watch", true);
});
$("#navTree").addEventListener("dblclick", (e) => { const n = e.target.closest(".tn"); const tw = n?.querySelector("[data-tw]"); if (tw && !e.target.closest("[data-tw]")) tw.click(); });
$(".nav-acc").addEventListener("click", (e) => {
  const b = e.target.closest("[data-acc]");
  if (!b) return;
  $$(".nav-acc button").forEach((x) => x.classList.toggle("on", x === b));
  ({ project: () => show(P.proj ? "ladder" : "home"), recent: () => show("home"), conn: () => show("io") })[b.dataset.acc]();
});
function connMode() { const m = S.settings.open_autoconnect; return m && m !== "none" ? m : P.proj?.mapping?.opc_tags?.length ? "opc" : "modbus"; }
function connPaint() {
  const st = P.state, link = st?.link, opc = st?.opc?.running;
  const on = !!(link?.connected || opc), trying = !!(link && !link.connected);
  const b = $("#connBtn");
  b.classList.toggle("on", on && !trying); b.classList.toggle("warn", trying);
  $("#connBtnText").textContent = trying ? "연결 중…" : on ? "연결됨" : ({ modbus: "Modbus 연결", opc: "OPC 켜기", both: "연결" })[connMode()];
}
$("#connBtn").addEventListener("click", async () => {
  if (!P.proj) { toast("먼저 프로젝트를 여세요", true); return; }
  const st = P.state;
  if (st?.link || st?.opc?.running) {                    // 끄기
    await api("fio_disconnect"); await api("opc_stop"); toast("연결을 끊었습니다"); pollState(true); return;
  }
  const m = connMode(), msgs = [];
  if (m === "modbus" || m === "both") { const r = await api("fio_connect"); if (r?.ok) msgs.push("Factory IO(Modbus) 연결"); }
  if (m === "opc" || m === "both") { const r = await api("opc_start"); if (r?.ok) msgs.push(`OPC UA 서버 ${r.opc.endpoint}`); }
  if (msgs.length) toast(msgs.join(" · "));
  pollState(true);
});
function connTab(which) { $(`#connTabs [data-conn="${which}"]`)?.click(); }

/* ---------------- 위 막대: AI 연결·설명 수준 ---------------- */
function renderTop(r) {
  if (r?.ai_label) {
    /* AI 연결·모델을 바꾸면 보이는 곳 모두 그 자리에서(사용자: "ai 모델 바꾸면 좀 곧바로 적용된거 나오게") — 예전엔 상태 막대만 바뀌고
       해설·QA 패널 머리(#tutorAi) · 래더 만들기 창(#scAi) · 완성 화면(#lsAi)은 패널을 다시 열 때까지 예전 이름이었다 */
    const was = $("#aiLabel").textContent;
    $("#aiLabel").textContent = r.ai_label;
    for (const id of ["tutorAi", "scAi", "lsAi"]) { const el = $("#" + id); if (el) el.textContent = `— ${r.ai_label}`; }
    if (was && was !== r.ai_label && was !== "-" && S.booted) {
      const busy = typeof AGENT !== "undefined" && AGENT.on;
      toast(`AI 연결: ${r.ai_label}` + (busy ? " — 지금 하는 일은 앞의 모델로 끝내고, 다음 요청부터 이 모델로 합니다" : " — 다음 요청부터 이 모델로 합니다"), false, busy ? 6000 : 3000);
    }
    S.booted = true;
  }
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

function applyAiVisible() { document.body.classList.toggle("no-ai", !S.settings.ai_enabled); }
async function saveSettings(patch) {
  const r = await api("save_settings", patch);
  if (!r?.ok) return null;
  S.settings = r.settings;
  applyTheme(S.settings.theme);
  applyAiVisible(); renderMenubar(); connPaint();
  renderTop(r);
  return r;
}

/* ---------------- 설정 창 ---------------- */
let KEYS = {};
function fillSettings() {
  const s = S.settings;
  $("#sProvider").value = s.provider;
  $$("#settingsDlg .pv").forEach((el) => (el.hidden = el.dataset.pv !== s.provider));
  cliPaint();
  $$("#settingsDlg [data-set]").forEach((el) => { el.value = String(s[el.dataset.set] ?? ""); });
  $$("#settingsDlg [data-model]").forEach((sel) => {
    const cur = s[sel.dataset.model] || "";
    if (![...sel.options].some((o) => o.value === cur)) sel.innerHTML = cur ? `<option>${esc(cur)}</option>` : `<option value="">(목록을 불러오세요)</option>`;
    sel.value = cur;
  });
  $$("#settingsDlg .keyst").forEach((el) => { const k = KEYS[el.dataset.key]; el.textContent = k?.set ? `저장됨 ${k.masked}${k.source !== "keyring" ? ` (${k.source})` : ""}` : ""; });
  initClearables($("#settingsDlg"));
}
/* ---------------- AI 조작 창구 (MCP) ---------------- */
const MCP_LEVELS = { read: "보기", setup: "세팅", control: "조작" };
async function mcpPaint(newToken = false) {
  const r = await api("mcp_info", newToken);
  if (!r?.ok) return;
  const m = r.mcp, box = $("#mcpBox");
  box.hidden = m.level === "off";
  $("#mcpState").innerHTML = m.running ? `<span class="dot on"></span> 켜짐 — 허용: <b>${MCP_LEVELS[m.level]}</b>` : `<span class="dot warn"></span> ${esc(m.error || "켜지 못했습니다")}`;
  $("#mcpCmd").textContent = m.claude_code || ""; $("#mcpUrl").textContent = m.url || ""; $("#mcpTok").textContent = m.token || ""; $("#mcpStdio").textContent = m.stdio || "";
  $("#mcpLogN").textContent = m.log.length ? `(${m.log.length})` : "(아직 없음)";
  $("#mcpLog").innerHTML = m.log.map((l) => `<li class="${l.ok ? "" : "bad"}"><b>${esc(l.at)}</b> ${esc(l.tool)} <small>${esc(l.args === "{}" ? "" : l.args)}</small>${l.error ? `<br><small>→ ${esc(l.error)}</small>` : ""}</li>`).join("");
}
$("#mcpNewTok").addEventListener("click", () => mcpPaint(true));
$("#settingsDlg").addEventListener("change", (e) => { if (["mcp_level", "mcp_port"].includes(e.target.dataset.set)) setTimeout(mcpPaint, 150); });
$("#settingsDlg").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-copy]");
  if (!b) return;
  const text = $("#" + b.dataset.copy).textContent;
  try { await navigator.clipboard.writeText(text); toast("복사했습니다"); }
  catch (err) { const r = document.createRange(); r.selectNodeContents($("#" + b.dataset.copy)); getSelection().removeAllRanges(); getSelection().addRange(r); toast("골라 두었습니다 — Ctrl+C로 복사하세요"); }
});
$("#aiCtlChip").addEventListener("click", () => openSettings());
async function aiChanged() {
  const r = await api("init");
  if (!r) return;
  S.settings = r.settings;
  if (r.project) { if (L.changed) toast("AI가 프로그램·설정을 바꿨습니다 — 변환하지 않은 편집은 사라졌습니다", true, 5000); P.mapDraft = null; P.mapDirty = false; refreshProject(r.project); }
  renderRecent(); fillFio(); connPaint();
  if ($("#settingsDlg").open) { fillSettings(); mcpPaint(); }
  toast("AI가 설정을 바꿨습니다 — 설정 → AI 조작에서 한 일을 볼 수 있습니다", false, 3500);
}
function openSettings(section) {
  mcpPaint(); fillSettings(); darkPickPaint(); $("#aiTestOut").textContent = ""; aiStatusPaint(); $("#settingsDlg").showModal();
  if (section) $("#" + section)?.scrollIntoView({ block: "start" });
}
/* AI 연결 상태(설정 창 맨 위 · 상태 막대의 점) — 구독 플랜인지 API 키인지 · 연결됐는지 · 무엇이 빠졌는지 한눈에
   (사용자: "구독 플랜인지 api 연결인지 연결됐다는 건지 안 됐다는 건지 알 수가 없으니") */
const AIS_MARK = { ok: "✔", ready: "?", no: "✕" };
function aiStatusShow(st) {
  if (!st) return;
  const box = $("#aiStatus");
  box.dataset.state = st.state;
  $("#aisMark").textContent = AIS_MARK[st.state] || "?";
  $("#aisTitle").textContent = st.title;
  $("#aisWhat").textContent = st.name;
  $("#aisHow").textContent = st.how;
  $("#aisModel").textContent = st.model || "고르지 않음";
  $("#aisDetailRow").hidden = !st.detail; $("#aisDetail").textContent = st.detail || "";
  $("#aisTodo").hidden = !st.todo; $("#aisTodo").textContent = st.todo ? `할 일: ${st.todo}` : "";
  if (st.tested) {
    const m = Math.floor(st.tested.ago / 60);
    $("#aiTestOut").textContent = st.tested.ok ? `연결 시험 통과 (${m ? `${m}분 전` : "방금"}) — 답: ${st.tested.note}` : "";
  } else if (st.state !== "no") $("#aiTestOut").textContent = st.state === "ready" ? "[연결 시험]을 누르면 실제로 답이 오는지 확인합니다." : "";
  else $("#aiTestOut").textContent = "";
  const dot = $("#aiDot");
  dot.className = "dot" + (st.state === "ok" ? " on" : st.state === "ready" ? " warn" : " bad");
  $("#aiChip").title = `AI 연결: ${st.title} — ${st.name} · ${st.how}\n모델: ${st.model || "고르지 않음"}` + (st.todo ? `\n${st.todo}` : "") + "\n(누르면 설정)";
}
async function aiStatusPaint() {
  const r = await api("ai_status");
  if (r?.ok) aiStatusShow(r.status);
}

/* 구독 플랜(CLI): 고른 도구가 이 PC에 있는지 · 설치 명령 · 로그인 창 */
let CLI = null;
async function cliPaint(recheck = false) {
  if (S.settings.provider !== "cli") return;
  if (!CLI || recheck) { $("#cliState").textContent = "확인하는 중…"; const r = await api("cli_status"); CLI = r?.tools || {}; }
  const t = CLI[S.settings.cli_tool || "claude"];
  if (!t) return;
  $("#cliState").innerHTML = t.path
    ? `<span class="dot on"></span> ${esc(t.name)} 설치됨 <small>${esc(t.path)}</small><br>로그인이 안 돼 있을 때만: [로그인 창 열기] → ${esc(t.plan)} 계정으로 로그인 → [다시 확인]`
    : `<span class="dot warn"></span> ${esc(t.name)}이(가) 이 PC에 없습니다 — Node.js(nodejs.org)를 설치한 뒤 명령 프롬프트에서 아래 명령을 실행하고 [다시 확인]`;
  cliModelPaint(t);
  $("#cliInstall").hidden = !!t.path;
  $("#cliInstallCmd").textContent = t.install;
  $("#cliLogin").disabled = !t.path;
}
/* 구독 도구의 모델 고르기(사용자: "유저가 어떤 모델로 돌릴 건지도 선택하게"): 도구의 도움말에서 확인한 이름 + 직접 입력 */
function cliModelPaint(t) {
  const sel = $("#cliModelSel"), cur = (S.settings.cli_model || "").trim(), list = t.models || [];
  const known = list.some((m) => m.id === cur);
  sel.innerHTML = list.map((m) => `<option value="${esc(m.id)}">${esc(m.label)}</option>`).join("") + `<option value="__custom">직접 입력…</option>`;
  sel.value = known ? cur : "__custom";
  $("#cliModelText").hidden = known; $("#cliModelText").value = cur;
}
$("#cliModelSel").addEventListener("change", async (e) => {
  const v = e.target.value;
  if (v === "__custom") { $("#cliModelText").hidden = false; $("#cliModelText").focus(); return; }
  $("#cliModelText").hidden = true; $("#cliModelText").value = v;
  await saveSettings({ cli_model: v }); aiStatusPaint();
});
$("#cliRecheck").addEventListener("click", async () => { await cliPaint(true); aiStatusPaint(); });
$("#cliLogin").addEventListener("click", async () => {
  const r = await api("cli_login", S.settings.cli_tool || "claude");
  if (r?.ok) toast(r.note, false, 9000); else toast(r?.error || "로그인 창을 열지 못했습니다", true, 7000);
});
$("#sProvider").addEventListener("change", async (e) => { await saveSettings({ provider: e.target.value }); fillSettings(); aiStatusPaint(); });
$("#settingsDlg").addEventListener("change", async (e) => {
  const el = e.target;
  if (el.dataset.set) {
    const v = el.type === "number" ? +el.value : el.value === "true" ? true : el.value === "false" ? false : el.value;
    await saveSettings({ [el.dataset.set]: v });
    if (el.dataset.set === "theme") { applyTheme(v); darkPickPaint(); }
    if (el.dataset.set === "cli_tool") cliPaint();
    if (/^(cli_|ollama_|openai_)/.test(el.dataset.set)) aiStatusPaint();
  } else if (el.dataset.model) {
    await saveSettings({ [el.dataset.model]: el.value }); aiStatusPaint();
  } else if (el.dataset.keyin) {
    const r = await api("set_key", el.dataset.keyin, el.value);
    if (r?.ok) { KEYS = r.keys; el.value = ""; fillSettings(); toast("키를 저장했습니다"); aiStatusPaint(); }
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
  out.textContent = "";
  if (r?.status) aiStatusShow(r.status); else aiStatusPaint();
  if (r?.ai_label) { renderTop(r); const ta = $("#tutorAi"); if (ta) ta.textContent = `— ${r.ai_label}`; }      // 실제로 답한 모델 이름을 상태 막대·해설 패널 머리에도
  toast(r?.ok ? "AI 연결 시험 통과" : `AI 연결 시험 실패: ${r?.error || "알 수 없음"}`, !r?.ok, r?.ok ? 2600 : 8000);
});

/* ================================================================ 프로젝트 ================================================================ */
const P = { proj: null, state: null, sel: null, zoom: 1, mapDraft: null, mapDirty: false };

async function openFile() {
  const r = await api("open_dialog");
  if (r?.ok && r.project) loadedProject(r);
  else if (r?.ok && r.scene) openSceneDlg(r.scene);          // .factoryio를 골랐다 → 래더 만들기
}
/* ---------------- Factory IO 장면에서 래더 만들기 ----------------
   장면 파일의 태그를 보여 주고 → AI가 래더를 쓰고(파이썬 scenegen.py, 검사 포함) → 새 프로젝트로 열고 → pymodbus 코드 창 · .gxw 저장 창 */
const SC = { path: "", job: null };
const SC_KIND = { inputs: "센서", outputs: "액추에이터", input_registers: "아날로그 센서", holding_registers: "아날로그 출력" };
function scShowScene(r) {
  if (!r?.ok || !r.scene) return;
  SC.path = r.scene.path; SC.job = null;
  $("#scAi").textContent = `— ${r.ai_label || "AI 연결 없음"}`;
  const list = $("#scList");
  if (![...list.options].some((o) => o.value === SC.path)) list.add(new Option(r.scene.name, SC.path), 0);
  list.value = SC.path;
  scRenderIo(r.scene.tags);
  $("#scResult").hidden = true; $("#scOpen").disabled = true;
  if (r.project) {                                           // 이 장면으로 만들어 둔 프로젝트가 있다 → 처음부터 다시 만들지 않고 이어서(사용자: "배치도를 매번 인식시켜서 처음부터 계속 해야 하잖아")
    SC.resume = r.project; $("#scResult").hidden = false;
    $("#scResult").innerHTML = `<div class="sc-resume"><b>이 장면으로 만들어 둔 프로젝트가 있습니다</b> — ${esc(r.project.name)}${r.project.edited ? " (고친 내용 자동 저장됨)" : ""}
      <div class="sc-res-acts"><button class="btn primary" data-scresume="qa">이어서 열고 QA 계속</button><button class="btn" data-scresume="open">이어서 열기</button>
      <span class="sp-hint">공정 설계도 저장돼 있습니다. 새로 만들려면 아래 [AI로 래더 만들기]·[설계대로 래더 만들기].</span></div></div>`;
  }
  SC.tags = r.scene.tags;
  SC.spec = r.spec && Array.isArray(r.spec.steps) ? r.spec : spDefault(SC.tags);       // 저장해 둔 설계가 있으면 그대로
  for (const st of SC.spec.steps) { st.outs ||= []; st.sets ||= []; st.sort ||= []; st.until ||= { type: "on", dev: "" }; }
  SC.spec.always_on ||= []; SC.spec.rules ||= [];
  if (typeof SC.spec.note === "string" && !$("#scGoal").value) $("#scGoal").value = SC.spec.note;
  scRenderSpec();
  if (r.top_made) toast(`설비 위 카메라 ${r.top_made}대를 장면 파일에 넣었습니다(원본은 백업) — Factory IO는 이 장면을 다시 열 때부터 씁니다`, false, 7000);
  SC.layout = r.layout; SC.camBase = r.cam_base || 0; SC.camTag = r.cam_tag !== false; MAPVIEW.cam = -1; MAPVIEW.camWarned = false;
  scRenderMap();
  scMarkPicks(); scLiveTick();
  SC.route = null; SC.specBefore = null; SCMAP.setRoute(null); SCMAP.setFlow(null); SCMAP.svg?.classList.remove("has-flow"); $("#scBranches").hidden = true;
  $("#scAutoWhy").hidden = $("#scFixOut").hidden = $("#scFixUndo").hidden = true; $("#scAutoStart").innerHTML = ""; SC.stepCur = null; SC.alwaysOpen = undefined; SC.lineOpen = new Set();
  scAuto(null, !(r.spec && Array.isArray(r.spec.steps)));     // 저장해 둔 설계가 없으면 앱이 먼저 잡아 준다(있으면 경로만 그린다)
}
/* 흐름 자동으로 잡기(파이썬 flowauto.suggest): Emitter → 컨베이어 방향 → Remover. apply면 설계를 그 안으로 바꾸고, 아니면 배치도에 경로와 시작점 목록만. */
async function scAuto(emitter, apply) {
  const path = SC.path;
  let r = null; try { r = await window.pywebview.api.scene_spec_suggest(path, emitter ?? null); } catch (e) { /* 예전 판의 파이썬 */ }
  if (path !== SC.path) return;
  const why = $("#scAutoWhy"), sel = $("#scAutoStart");
  sel.innerHTML = (r?.starts || []).map((x) => `<option value="${x.emitter}" ${r.route?.emitter === x.emitter ? "selected" : ""}>본 흐름: ${esc(x.name)} — 컨베이어 ${x.conveyors}개${x.reaches_remover ? ", 끝까지" : ""}</option>`).join("");
  sel.parentElement.hidden = (r?.starts || []).length < 2;
  if (!r?.ok) { if (apply && r?.error) { why.hidden = false; why.innerHTML = `<div class="warn">${esc(r.error)}</div>`; } return; }
  SC.route = { ...r.route, branches: r.branches || [], spans: r.spans || [], feeders: r.feeders || [], handlers: r.handlers || [], loose: r.loose || [], stop: (r.why || [])[2] || "" };
  if (apply) { const keep = SC.spec?.ui; SC.spec = r.spec; if (keep) SC.spec.ui = keep; $("#scGoal").value = ""; scMarkPicks(); }
  hdApplyUi();
  SCMAP.setRoute(SC.route);
  scRenderBranches();
  scRenderSpec();                                             // '늘 켜 둘 설비'를 줄마다 묶으려면 경로가 있어야 한다
  scRenderFlow(apply);
}
/* 앱이 잡은 흐름을 한눈에: 한 줄 요약 + 접는 묶음(본 흐름의 설비 순서 · 병렬 시작점 · 자동으로 정하지 못한 설비). 이름을 누르면 배치도와 화면이 그 설비로 간다(scGoPart). */
function scPartName(i) { const q = SC.layout?.parts?.[i]; return q ? ((q.tags?.[0]?.name || q.prefab).split(" | ")[0]) : ""; }
function scPathChips(ids) {
  const out = []; let last = "";
  for (const i of ids) { const n = scPartName(i); if (!n || n === last) continue; last = n; out.push(`<button class="aw-chip" data-gopart="${i}" title="배치도와 화면을 이 설비로">${esc(n)}</button>`); }
  return out.join(`<span class="aw-sep">›</span>`);
}
function scRenderFlow(open) {
  const box = $("#scAutoWhy"), R = SC.route;
  box.hidden = !R;
  if (!R) return;
  const P = SC.layout?.parts || [], names = Object.fromEntries(Object.values(SC.tags || {}).flat().map((x) => [x.device, x.name]));
  const endName = R.end != null && P[R.end] ? (P[R.end].tags?.[0]?.name || "Remover") : "";
  const emName = P[R.emitter]?.tags?.[0]?.name || "Emitter";
  const hands = R.handlers || [], hidden = (R.handlersAll || []).length - hands.length;
  const feeders = R.feeders || [], loose = (R.loose || []).flatMap((x) => x.devices.map((d) => ({ d, part: x.part })));
  box.innerHTML = `<div class="aw-head"><b>앱이 잡은 흐름</b><span class="aw-stat">본 흐름 설비 ${R.parts.length}개</span><span class="aw-stat">단계 ${SC.spec?.steps?.length || 0}개</span>${(SC.spec?.lines || []).length ? `<span class="aw-stat fd">따로 도는 병렬 줄 ${SC.spec.lines.length}개</span>` : ""}`
    + (feeders.length ? `<span class="aw-stat fd">병렬 시작점 ${feeders.length}곳</span>` : "") + ((R.branches || []).length ? `<span class="aw-stat br">분기점 ${R.branches.length}곳</span>` : "")
    + (hands.length ? `<span class="aw-stat hd">옮기는 설비 ${hands.length}개</span>` : "") + (loose.length ? `<span class="aw-stat warn">못 정한 설비 ${loose.length}개</span>` : "") + `</div>`
    + `<details class="aw-sec" ${open ? "open" : ""}><summary><i class="aw-key main"></i>본 흐름 — <b>${esc(emName.split(" | ")[0])}</b>에서 ${endName ? `<b>${esc(endName.split(" | ")[0])}</b>(Remover)까지` : "이어지는 곳까지"}</summary>
        <div class="aw-path">${scPathChips([R.emitter, ...R.parts, R.end].filter((i) => i != null))}</div></details>`
    + (feeders.length ? `<details class="aw-sec"><summary><i class="aw-key fd"></i>병렬 시작점 ${feeders.length}곳 — 다른 Emitter에서 오는 줄 </summary>`
        + feeders.map((f, n) => `<div class="aw-line"><b>시작 ${n + 2}</b><div class="aw-path">${scPathChips([f.emitter, ...f.parts])}<span class="aw-tail">${f.joins != null ? `→ <button class="aw-chip join" data-gopart="${f.joins}">${esc(scPartName(f.joins))}</button>에서 본 흐름에 합류`
            : f.end != null ? "→ 본 흐름과 만나지 않고 Remover까지" : "→ 본 흐름과 만나지 않음"}</span>
            <span class="aw-tail ${f.line != null ? "ok" : ""}">${f.line != null ? `· 따로 도는 단계 ${f.steps}개 (아래 병렬 줄 ${f.line + 1})` : "· 센서가 모자라 단계 없이 늘 돕니다"}</span></div></div>`).join("") + `</details>` : "")
    + (hands.length || hidden ? `<details class="aw-sec"><summary><i class="aw-key hd"></i>옮기는 설비 ${hands.length}개 — ${Object.entries(hands.reduce((m, h) => ((m[h.label] = (m[h.label] || 0) + 1), m), {})).map(([k, v]) => `${k} ${v}`).join(" · ")} (불량 제거·옮겨 싣기·갈라 보내기)</summary>`
        + hands.map((h) => `<div class="aw-line hd"><b>${esc(h.label)}</b><div class="aw-path"><button class="aw-chip hd" data-hdopen="${h.part}" title="이 설비를 고르고 설정한다 (배치도에서 눌러도 된다)">${esc(h.name)}</button><span class="aw-tail">${esc(h.line)}의 <button class="aw-chip" data-gopart="${h.at}">${esc(scPartName(h.at))}</button> 곁${h.to ? (h.kind === "pusher" ? " — 줄 밖으로 밀어냄" : " — 줄과 오가며 옮김") : ""}</span>
            ${h.devices.length ? `<span class="aw-tail">· ${h.devices.slice(0, 4).map((d) => esc(d.device) + " " + esc(d.name.split(" | ").pop())).join(", ")}${h.devices.length > 4 ? " …" : ""}</span><button class="sp-mini" data-hdrule="${h.part}" title="'늘 보는 분류'에 한 줄을 넣는다 — 어떤 조건일 때 이 설비를 움직일지 거기서 고른다">분류에 넣기</button>` : ""}</div></div>`).join("")
        + (hidden ? `<div class="sp-hint">흐름에서 뺀 설비 ${hidden}개 <button class="sp-mini" data-hdback>되돌리기</button></div>` : "") + `<div class="sp-hint">배치도에서 자주색 설비를 누르면 방향·움직이는 조건을 정하고 [잠깐 켜기]로 움직여 볼 수 있습니다.</div></details>` : "")
    + (loose.length ? `<details class="aw-sec"><summary><i class="aw-key warn"></i>자동으로 정하지 못한 설비 ${loose.length}개 — 분류 방향·가공 시작·되돌리기 (쓰려면 단계에 넣거나 [흐름 고치기]에 적으세요)</summary>
        <div class="aw-path">${loose.map((x) => `<button class="aw-chip" data-gopart="${x.part}" title="배치도와 화면을 이 설비로">${esc(x.d)} ${esc(names[x.d] || "")}</button>`).join("")}</div></details>` : "")
    + `<div class="sp-hint">배치도: 주황 = 본 흐름, 청록 = 병렬 시작점, 점선 = 분기, 자주 = 옮기는 설비(화살표 = 옮기는 방향). 이름을 누르면 배치도와 Factory IO 화면이 그 설비로 갑니다. 다른 점은 아래 [흐름 고치기]에 말로 적거나 단계를 직접 고치세요.</div>`;
}
document.addEventListener("click", (e) => {
  const o = e.target.closest("#scAutoWhy [data-hdopen]");
  if (o) { const r = o.getBoundingClientRect(); scGoPart(+o.dataset.hdopen); hdOpen(+o.dataset.hdopen, r.left - 380, r.bottom); return; }
  if (e.target.closest("#scAutoWhy [data-hdback]")) { for (const k of Object.keys(SC.spec.ui?.hd || {})) if (SC.spec.ui.hd[k].off) delete SC.spec.ui.hd[k]; hdApplyUi(); SCMAP.setRoute(SC.route); scRenderFlow(true); }
});
document.addEventListener("click", (e) => {                 // 옮기는 설비 → '늘 보는 분류'에 한 줄(조건은 사용자가 고른다). 켤 설비는 그 설비의 첫 액추에이터를 넣어 두고 고치게 한다
  const b = e.target.closest("#scAutoWhy [data-hdrule]"); if (!b) return;
  const h = (SC.route?.handlers || []).find((x) => x.part === +b.dataset.hdrule); if (!h) return;
  (SC.spec.rules ||= []).push({ when: { type: "on", dev: "" }, outs: h.devices.slice(0, 1).map((d) => d.device) });
  scRenderSpec();
  const row = $$("#scSpec .sp-row.sort")[SC.spec.rules.length - 1];
  row?.scrollIntoView({ block: "center", behavior: "smooth" }); row?.classList.add("flash"); setTimeout(() => row?.classList.remove("flash"), 2500);
  toast(`'늘 보는 분류'에 ${h.name}을(를) 넣었습니다 — 어떤 조건일 때 움직일지, 켤 설비가 맞는지 고르세요`, false, 7000);
});
/* 옮기는 설비(푸셔·집게·분류기·멈춤)를 배치도에서 눌러 고르고 설정한다 — 작은 창 `.hd-pop`:
   방향(앱이 자리로 어림한 것 — 90° 돌리기·뒤집기·없애기) · 액추에이터 [잠깐 켜기](무엇이 움직이는지 Factory IO에서 본다) · 이 설비를 움직이는 '늘 보는 분류'(넣기·그 줄로 가기) · 흐름에서 빼기.
   사용자가 고친 방향과 뺀 설비는 설계의 `ui.hd`(설비 번호 → {to} | {off})에 두어 장면과 같이 저장되고, 흐름을 다시 잡아도 입힌다(hdApplyUi). */
function hdApplyUi() {
  const ui = SC.spec?.ui?.hd || {}, R = SC.route;
  if (!R) return;
  R.handlersAll ||= R.handlers || [];
  R.handlers = R.handlersAll.filter((h) => !ui[h.part]?.off).map((h) => (ui[h.part] && "to" in ui[h.part] ? { ...h, to: ui[h.part].to, edited: true } : h));
}
function hdSetUi(part, v) { ((SC.spec.ui ||= {}).hd ||= {})[part] = { ...(SC.spec.ui.hd[part] || {}), ...v }; hdApplyUi(); SCMAP.setRoute(SC.route); scRenderFlow(true); }
function hdRules(h) { const devs = new Set(h.devices.map((d) => d.device)); return (SC.spec.rules || []).map((r, j) => ({ r, j })).filter((x) => (x.r.outs || []).some((d) => devs.has(d))); }
function hdCondText(c) {
  const nm = (d) => `${d} ${(spName(d) || "").split(" | ").pop()}`;
  return !c?.type ? "조건 없음" : c.type === "on" ? (c.dev ? `${nm(c.dev)} 켜지면` : "센서를 고르세요") : c.type === "off" ? (c.dev ? `${nm(c.dev)} 꺼지면` : "센서를 고르세요") : c.type === "cmp" ? `${c.dev || "?"} ${c.op || "="} ${c.value ?? "?"}` : "";
}
function hdOpen(part, x, y) {
  const h = (SC.route?.handlers || []).find((q) => q.part === part); if (!h) return;
  MAPVIEW.hdSel = part; SCMAP.setRoute(SC.route);
  scSelectPart(part, { center: false, filter: true });        // 입출력 목록을 이 설비 것만 · 화면도 가까운 카메라로
  $(".hd-pop")?.remove();
  const m = document.createElement("div"); m.className = "hd-pop"; m.dataset.part = part;
  ($("dialog[open]") || document.body).appendChild(m);
  const paint = () => {
    const cur = (SC.route.handlers || []).find((q) => q.part === part);
    if (!cur) { close(); return; }
    const ins = (SC.layout.parts[part]?.tags || []).filter((t) => t.table === "inputs" || t.table === "input_registers");
    const addr = Object.fromEntries((SC.tags?.outputs || []).map((o) => [o.device, o.addr])), rules = hdRules(cur);
    m.innerHTML = `<div class="hp-head"><span class="hp-kind ${cur.kind}">${esc(cur.label)}</span><b>${esc(cur.name)}</b><span class="grow"></span><button data-hp="close" title="닫기">✕</button></div>
      <div class="sp-hint">${esc(cur.line)}의 ${esc(scPartName(cur.at))} 곁 · ${esc(cur.prefab || "")}</div>
      <div class="hp-sec"><label>옮기는 방향</label><span>${cur.to ? (cur.kind === "picker" ? "줄과 오가며 옮김" : "화살표 쪽으로 보냄") : "없음"}${cur.edited ? " (고침)" : " (앱이 자리로 어림)"}</span>
        <div class="hp-row"><button data-hp="rot" title="화살표를 90° 돌린다">↻ 90° 돌리기</button><button data-hp="flip" title="화살표를 반대쪽으로">뒤집기</button><button data-hp="none" title="방향 화살표를 없앤다">없애기</button>${cur.edited ? `<button data-hp="auto" title="앱이 어림한 방향으로">처음대로</button>` : ""}</div></div>
      <div class="hp-sec"><label>액추에이터 ${cur.devices.length}개</label>${cur.devices.length ? cur.devices.map((d) => `<div class="hp-dev"><span title="${esc(d.name)}"><b>${esc(d.device)}</b> ${esc(d.name.split(" | ").pop())}</span><span class="grow"></span>${addr[d.device] != null ? `<button data-hp="pulse" data-addr="${addr[d.device]}" title="Factory IO에서 1.5초 켰다 끈다 — 무엇이 움직이는지 본다">잠깐 켜기</button>` : ""}<button data-hp="rule" data-dev="${esc(d.device)}" title="'늘 보는 분류'에 이 액추에이터를 켜는 줄을 넣는다">조건 넣기</button></div>`).join("") : `<div class="sp-hint">이어진 액추에이터가 없습니다.</div>`}</div>
      ${ins.length ? `<div class="hp-sec"><label>센서 ${ins.length}개</label><div class="sp-hint">${ins.map((t) => `${esc(t.device)} ${esc(t.name.split(" | ").pop())}`).join(" · ")}</div></div>` : ""}
      <div class="hp-sec"><label>언제 움직이나 — 늘 보는 분류</label>${rules.length ? rules.map(({ r, j }) => `<div class="hp-dev"><span>${esc(hdCondText(r.when))} → ${esc((r.outs || []).join(", "))}</span><span class="grow"></span><button data-hp="gorule" data-j="${j}" title="설계의 그 줄에서 조건과 켤 설비를 고친다">고치기</button><button data-hp="delrule" data-j="${j}" title="이 줄을 지운다">×</button></div>`).join("")
        : `<div class="sp-hint">아직 없습니다 — 위 [조건 넣기]로 넣고, 어떤 센서·값일 때 움직일지 고르세요. 단계 안에서만 움직이게 하려면 그 단계의 '켤 설비'나 '분류 기준'에 넣으면 됩니다.</div>`}</div>
      <div class="hp-row end"><button data-hp="off" title="이 설비를 흐름 표시에서 뺀다(설계의 '옮기는 설비' 묶음에서 되돌릴 수 있다)">흐름에서 빼기</button></div>`;
    const r = m.getBoundingClientRect();
    m.style.left = Math.max(6, Math.min(x + 14, innerWidth - r.width - 6)) + "px"; m.style.top = Math.max(6, Math.min(y - 20, innerHeight - r.height - 6)) + "px";
  };
  const close = () => { m.remove(); document.removeEventListener("pointerdown", away, true); document.removeEventListener("keydown", key, true); if (MAPVIEW.hdSel === part) { MAPVIEW.hdSel = null; SCMAP.setRoute(SC.route); } };
  const away = (e) => { if (!m.contains(e.target) && !e.target.closest?.(".hd")) close(); };
  const key = (e) => { if (e.key === "Escape") { e.stopPropagation(); e.preventDefault(); close(); } };
  m.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-hp]"); if (!b) return;
    const cur = (SC.route.handlers || []).find((q) => q.part === part), act = b.dataset.hp;
    if (act === "close") return close();
    if (act === "rot" || act === "flip") {
      const v = cur.to ? [cur.to[0] - cur.x, cur.to[1] - cur.z] : [1.6, 0];
      const w = act === "rot" ? [-v[1], v[0]] : [-v[0], -v[1]];
      hdSetUi(part, { to: [+(cur.x + w[0]).toFixed(2), +(cur.z + w[1]).toFixed(2)], off: false });
    } else if (act === "none") hdSetUi(part, { to: null, off: false });
    else if (act === "auto") { delete SC.spec.ui.hd[part]; hdApplyUi(); SCMAP.setRoute(SC.route); scRenderFlow(true); }
    else if (act === "off") { hdSetUi(part, { off: true }); return close(); }
    else if (act === "pulse") { b.disabled = true; const r = await api("scene_pulse", +b.dataset.addr, 1.5); if (r?.ok) toast("1.5초 켰습니다 — Factory IO 화면에서 무엇이 움직이는지 보세요"); b.disabled = false; return; }
    else if (act === "rule") { (SC.spec.rules ||= []).push({ when: { type: "on", dev: "" }, outs: [b.dataset.dev] }); scRenderSpec(); hdGoRule(SC.spec.rules.length - 1); }
    else if (act === "gorule") hdGoRule(+b.dataset.j);
    else if (act === "delrule") { SC.spec.rules.splice(+b.dataset.j, 1); scRenderSpec(); }
    paint();
  });
  paint();
  setTimeout(() => { document.addEventListener("pointerdown", away, true); document.addEventListener("keydown", key, true); }, 0);
}
function hdGoRule(j) {
  const row = $$("#scSpec .sp-row.sort")[j];
  row?.scrollIntoView({ block: "center", behavior: "smooth" }); row?.classList.add("flash"); setTimeout(() => row?.classList.remove("flash"), 2500);
}
function scGoPart(i) { if (SC.layout?.parts?.[i]) scSelectPart(i, { center: true, filter: false }); }
function scGoDev(dev) { const q = dev && SCMAP.partOf(dev); if (q) scGoPart(q.i); return !!q; }
document.addEventListener("click", (e) => {
  const b = e.target.closest("#sceneDlg [data-gopart]");
  if (b) { e.preventDefault(); scGoPart(+b.dataset.gopart); }
});
/* 분기점(파이썬 flowauto.branches·branch): 본 흐름에서 갈라지는 곳. 앱이 찾은 것 + 사용자가 배치도에서 짚은 것(우클릭 → 분기로 넣기).
   [설계에 넣기] = 분기 컨베이어를 '늘 켜 둘 설비'에, 그 분기점을 지나는 단계에 분류 기준(조건 → 보내는 태그)을 하나 넣는다 — 조건은 사용자가 단계 카드에서 고른다. */
function scRenderBranches() {
  const box = $("#scBranches"), list = SC.route?.branches || [];
  box.hidden = !SC.route;
  if (!SC.route) return;
  const names = Object.fromEntries((SC.tags?.outputs || []).map((x) => [x.device, x.name]));
  box.innerHTML = `<b>분기점</b> <span class="sp-hint">— 줄(본 흐름·병렬 줄)에서 갈라지는 곳입니다. 배치도에 점선으로 그려집니다. <b>앱이 못 찾은 곳은 배치도에서 그 컨베이어를 우클릭 → [여기서 갈라지는 분기로 넣기]</b>, 잘못 잡힌 것은 ×로 뺍니다.</span>`
    + (list.length ? "" : `<div class="sp-hint">찾은 분기점이 없습니다.</div>`)
    + list.map((b, n) => `<div class="sc-branch${b.on ? " on" : ""}" data-br="${n}"><div><b>분기 ${n + 1}</b>${b.line ? ` <span class="sp-hint">[${esc(b.line)}]</span>` : ""} · ${b.from != null ? `<button class="aw-chip" data-gopart="${b.from}">${esc(b.from_name)}</button>에서 갈라져` : "갈라지는 곳을 못 찾음"} <span class="aw-path">${scPathChips(b.parts)}</span> <span class="sp-hint">(${esc(b.stop)})</span></div>
      <div class="sp-row"><label>보내는 태그</label><select data-brtag>${`<option value="">— 없음 / 고르기 —</option>` + b.tags.map((t) => `<option value="${esc(t.device)}" ${(b.tag ?? b.guess) === t.device ? "selected" : ""}>${esc(t.device)} ${esc(t.name)}</option>`).join("")}</select>
        <span class="sp-hint">${b.tags.length ? "갈라지는 설비가 이 분기 쪽으로 보낼 때 켜는 것" : "갈라지는 설비에 방향 태그가 없습니다 — 넣은 뒤 '늘 보는 분류'에서 켤 설비를 고르세요"}</span><span class="grow"></span>
        ${b.on ? `<span class="okc">설계에 넣음 — 위 '늘 보는 분류'에서 조건을 고르세요</span>` : `<button class="btn small" data-bradd>설계에 넣기</button>`}<button class="sp-mini" data-brdel title="이 분기를 목록에서 뺀다(잘못 잡혔을 때)">×</button></div>
      <div class="sp-hint">켜 둘 컨베이어: ${b.runs.map((d) => `${esc(d)} ${esc((names[d] || "").split(" | ")[0])}`).join(", ") || "없음"}</div></div>`).join("");
}
$("#scBranches").addEventListener("change", (e) => {
  const row = e.target.closest("[data-br]"); if (!row || !("brtag" in e.target.dataset)) return;
  SC.route.branches[+row.dataset.br].tag = e.target.value;
});
$("#scBranches").addEventListener("click", (e) => {
  const row = e.target.closest("[data-br]"); if (!row) return;
  const n = +row.dataset.br, b = SC.route.branches[n];
  if (e.target.closest("[data-brdel]")) { SC.route.branches.splice(n, 1); SCMAP.setRoute(SC.route); scRenderBranches(); return; }
  if (!e.target.closest("[data-bradd]")) return;
  const tag = b.tag ?? b.guess;
  for (const d of b.runs) if (!SC.spec.always_on.includes(d)) SC.spec.always_on.push(d);       // 분기 쪽 컨베이어는 운전 중 늘 돌린다
  (SC.spec.rules ||= []).push({ when: { type: "on", dev: "" }, outs: tag ? [tag] : [] });      // 어느 단계에서나 보는 분류 — 조건은 사용자가 고른다
  b.on = true;
  scRenderSpec(); scRenderBranches(); SCMAP.setRoute(SC.route);
  const rows = $$("#scSpec .sp-row.sort"), row2 = rows[SC.spec.rules.length - 1];
  row2?.scrollIntoView({ block: "center", behavior: "smooth" }); row2?.classList.add("flash"); setTimeout(() => row2?.classList.remove("flash"), 2500);
  toast("'늘 보는 분류'에 넣었습니다 — 어떤 조건일 때 이 분기로 보낼지 고르세요", false, 7000);
});
async function scBranchAt(part) {                           // 배치도에서 짚은 설비를 분기의 첫 설비로 — 본 흐름·병렬 줄·다른 분기 어디서 갈라지든
  if (!SC.route) { toast("먼저 [흐름 자동으로 잡기]로 흐름을 잡으세요", true); return; }
  const r = await api("scene_spec_branch", SC.path, SC.route, part);
  if (!r?.ok) return;
  const b = r.branch;
  b.user = true; b.line = "직접 짚음";
  SC.route.branches = [...(SC.route.branches || []), b];
  SCMAP.setRoute(SC.route); scRenderBranches();
  $("#scBranches").scrollIntoView({ block: "nearest", behavior: "smooth" });
}
$("#scAutoBtn").addEventListener("click", () => {
  if (spFilled() && !confirm("지금 공정 설계를 앱이 자동으로 잡은 흐름으로 바꿉니다. 계속할까요?")) return;
  scAuto($("#scAutoStart").value || null, true);
});
$("#scAutoStart").addEventListener("change", (e) => {
  if (spFilled() && !confirm("시작점을 바꾸면 공정 설계를 그 시작점에서 다시 잡습니다. 계속할까요?")) { scAuto(SC.route?.emitter ?? null, false); return; }
  scAuto(e.target.value, true);
});
/* 흐름 고치기(파이썬 flowauto.revise): 지금 설계 + 사용자의 말 → AI가 고친 설계. 고치기 전 설계는 SC.specBefore에 두어 되돌릴 수 있다. */
$("#scFixBtn").addEventListener("click", async () => {
  const fb = $("#scFix").value.trim(), out = $("#scFixOut"), b = $("#scFixBtn");
  if (!fb) { toast("어떻게 고칠지 적어 주세요", true); $("#scFix").focus(); return; }
  b.disabled = true; out.hidden = false; out.innerHTML = `<span class="spin"></span> AI가 공정 설계를 고치는 중… (1분쯤 걸릴 수 있습니다)`;
  const path = SC.path;
  let r = await api("scene_spec_revise", { path, spec: SC.spec, feedback: fb, route: SC.route });
  const id = r?.id;
  while (r?.ok && id) { r = await window.pywebview.api.scene_spec_poll(id); if (r?.state !== "working") break; await new Promise((res) => setTimeout(res, 700)); }
  b.disabled = false;
  if (path !== SC.path) return;
  if (!r?.ok || r.state === "error") { out.innerHTML = `<div class="bad">${esc(r?.error || "고치지 못했습니다")}</div>`; return; }
  SC.specBefore = JSON.parse(JSON.stringify(SC.spec));
  SC.spec = r.result.spec;
  for (const st of SC.spec.steps) { st.outs ||= []; st.sets ||= []; st.sort ||= []; st.until ||= { type: "on", dev: "" }; }
  SC.spec.always_on ||= []; SC.spec.rules ||= [];
  scRenderSpec(); scMarkPicks();
  $("#scFixUndo").hidden = false; $("#scFix").value = "";
  const sum = String(r.result.summary || "(설명 없음)").split("\n"), picked = sum.filter((l) => /^\s*임의로 정한 기준/.test(l));
  out.innerHTML = `<b>AI가 고친 것</b><div style="white-space:pre-wrap">${esc(sum.filter((l) => !picked.includes(l)).join("\n"))}</div>`
    + (picked.length ? `<div class="warn" style="white-space:pre-wrap"><b>AI가 임의로 정한 기준</b>\n${esc(picked.map((l) => l.replace(/^\s*임의로 정한 기준\s*[:：]\s*/, "· ")).join("\n"))}\n<small>바꾸려면 여기에 말로 적거나, 프로젝트로 연 뒤 [설비 설정 → 여러 곳으로 나누기]에서 고치세요.</small></div>` : "")
    + `<div class="sp-hint">위 설계에 반영했습니다 — 배치도의 색 선이 고친 설계의 흐름입니다(줄마다 색, 주황 선은 처음 자동으로 잡은 흐름). 더 고칠 점이 있으면 이어서 적으세요. 마음에 안 들면 [고치기 전으로].</div>`;
});
$("#scFixUndo").addEventListener("click", () => {
  if (!SC.specBefore) return;
  SC.spec = SC.specBefore; SC.specBefore = null; $("#scFixUndo").hidden = true;
  scRenderSpec(); scMarkPicks(); $("#scFixOut").innerHTML = "고치기 전의 설계로 되돌렸습니다.";
});
async function openSceneDlg(path) {
  const dlg = $("#sceneDlg");
  if (!dlg.open) dlg.showModal();
  const l = await api("scene_scenes"), list = $("#scList");
  list.innerHTML = (l?.scenes || []).map((x) => `<option value="${esc(x.path)}">${esc(x.name)}</option>`).join("");
  const first = path || list.value;
  if (first) scShowScene(await api("scene_info", first, !!path));      // 사용자가 그 파일을 골라 열었으면(path) 위 카메라부터 만든다
  else { $("#scTags").innerHTML = `<div>이 PC에서 장면 파일을 찾지 못했습니다 — [다른 파일…]로 고르세요.</div>`; $("#scAi").textContent = ""; }
}
/* ---- 실물로 알아보기(오른쪽 칸): Factory IO 화면 + 입출력 목록. 센서는 지금 켜짐/꺼짐이 보이고(상자를 센서 앞에 가져가면 불이 들어온다),
   액추에이터는 [잠깐 켜기]로 움직여 본다. 센서 줄의 [시작]·[끝]으로 시작·끝 지점을 바로 정한다. 창이 열려 있는 동안만 값을 읽는다. ---- */
function scRenderIo(tags) {
  const rows = (t) => (tags[t] || []).map((x) => {
    const btn = t === "inputs" ? `<button data-scpick="start" title="이 센서를 시작 지점으로">시작</button><button data-scpick="end" title="이 센서를 끝 지점으로">끝</button>`
      : t === "outputs" ? `<button data-scpulse="${x.addr}" title="1.5초 동안 켜서 Factory IO 화면에서 어느 설비인지 본다">잠깐 켜기</button>` : `<span class="val"></span>`;
    return `<div class="io nolive" data-t="${t}" data-addr="${x.addr}" data-dev="${esc(x.device)}" data-q="${esc((x.device + " " + x.name + " " + (x.part || "")).toLowerCase())}"><i class="lamp"></i><span class="dev">${esc(x.device)}</span><span class="nm" title="${esc(x.name)}${x.part ? " · " + esc(x.part) : ""}">${esc(x.name)}${x.part ? ` <small>· ${esc(x.part)}</small>` : ""}</span>${btn}</div>`;
  }).join("");
  $("#scTags").innerHTML = Object.entries(SC_KIND).map(([t, label]) => (tags[t] || []).length ? `<h5>${label} ${tags[t].length}개</h5>${rows(t)}` : "").join("")
    || `<div class="bad" style="padding:8px">이 장면의 Modbus TCP Server 드라이버에 이어진 태그가 없습니다 — Factory IO의 DRIVERS 화면에서 센서·액추에이터를 주소에 끌어 놓고 저장하세요.</div>`;
  SC.last = {}; SC.recent = []; $("#scRecent").textContent = ""; $("#scFilter").value = ""; syncClear($("#scFilter"));
}
/* ---- 배치도: 장면 파일의 설비 위치(파이썬 factoryio.read_layout — 미터)를 위에서 본 그림으로. 두 곳에서 쓴다:
   공정 설계 창(#scMap)과, 언제든 띄워 두는 Factory IO 화면 창(#fvMap — 문제 고치기·해설을 하면서 본다).
   컨베이어만 길이를 안다(이름의 4M) — 폭과 다른 설비 크기는 대략의 표시다. 방향이 Factory IO와 다르면 [돌리기]·[뒤집기](두 배치도가 같이 바뀐다). ---- */
const MAPVIEW = { rot: 0, flip: false, cam: -1, camWarned: false, maps: [] };
/* 배치도의 카메라 표시: dim(기본 — 작고 흐리게, 겹친 자리에서는 설비가 먼저 눌린다) · full(또렷이, 카메라가 먼저) · off(숨김).
   사용자: "카메라 표시는 반투명으로 만들어서 유저가 흐름을 보고 설정하는 것에 방해가 되지 않도록" */
const CAMSHOW = { dim: "카메라 흐리게", full: "카메라 또렷이", off: "카메라 숨김" };
MAPVIEW.camShow = CAMSHOW[lsGet("gx_map_cams")] ? lsGet("gx_map_cams") : "dim";
function mapCamShow(next) {
  if (next) { const ks = Object.keys(CAMSHOW); MAPVIEW.camShow = ks[(ks.indexOf(MAPVIEW.camShow) + 1) % ks.length]; lsSet("gx_map_cams", MAPVIEW.camShow); }
  MAPVIEW.maps.forEach((m) => { m.svg.classList.toggle("cams-dim", MAPVIEW.camShow === "dim"); m.svg.classList.toggle("cams-off", MAPVIEW.camShow === "off"); });
  $$("[data-mapcams]").forEach((b) => { b.textContent = CAMSHOW[MAPVIEW.camShow]; b.classList.toggle("on", MAPVIEW.camShow !== "dim"); });
}
document.addEventListener("click", (e) => { if (e.target.closest("[data-mapcams]")) mapCamShow(true); });
/* 아이템 점 숨기기(사용자: "아이템을 안 보이게 껐다 켜는 버튼 — 장비를 선택을 못 하잖아"): 점만 숨긴다(목록·추적은 그대로) */
function mapItemsShow(toggle) {
  if (toggle) lsSet("gx_map_items", lsGet("gx_map_items") === "0" ? "1" : "0");
  const off = lsGet("gx_map_items") === "0";
  MAPVIEW.maps.forEach((m) => m.svg.classList.toggle("items-off", off));
  $$("[data-mapitems]").forEach((b) => { b.textContent = off ? "아이템 보이기" : "아이템 숨기기"; b.classList.toggle("on", off); });
  // 센서 숨기기(사용자: "배치도에 센서 숨기기 버튼도") — 센서 동그라미만 숨긴다(고른 센서는 보임). 흐름·컨베이어를 볼 때 가리지 않게
  const soff = lsGet("gx_map_sens") === "0";
  MAPVIEW.maps.forEach((m) => m.svg.classList.toggle("sens-off", soff));
  $$("[data-mapsens]").forEach((b) => { b.textContent = soff ? "센서 보이기" : "센서 숨기기"; b.classList.toggle("on", soff); });
}
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-mapitems]")) mapItemsShow(true);
  else if (e.target.closest("[data-mapsens]")) { lsSet("gx_map_sens", lsGet("gx_map_sens") === "0" ? "1" : "0"); mapItemsShow(); }
});
try { const v = JSON.parse(lsGet("gx_map_view") || "[0,false]"); MAPVIEW.rot = v[0] | 0; MAPVIEW.flip = !!v[1]; } catch (e) { /* 처음 */ }
function mapTurn(rot, flip) {
  if (rot) MAPVIEW.rot = (MAPVIEW.rot + 1) % 4;
  if (flip) MAPVIEW.flip = !MAPVIEW.flip;
  lsSet("gx_map_view", JSON.stringify([MAPVIEW.rot, MAPVIEW.flip]));
  MAPVIEW.maps.forEach((m) => { m.vb = null; m.render(); });
}
class LayoutMap {
  constructor(svg, cb = {}) { this.svg = svg; this.cb = cb; this.L = null; this.vb = null; this.sel = null; this.marks = {}; MAPVIEW.maps.push(this); this.bind(); }
  xy(x, z) { let px = MAPVIEW.flip ? -x : x, py = -z; for (let k = 0; k < MAPVIEW.rot; k++) [px, py] = [-py, px]; return [px, py]; }
  set(L) { this.L = L; this.vb = null; this.sel = null; this.render(); }
  render() {
    const L = this.L;
    if (!L?.parts?.length) { this.svg.innerHTML = ""; return; }
    const pts = L.parts.map((p) => this.xy(p.x, p.z)), xs = pts.map((q) => q[0]), ys = pts.map((q) => q[1]);
    this.full = [Math.min(...xs) - 2.5, Math.min(...ys) - 2.5, Math.max(...xs) - Math.min(...xs) + 5, Math.max(...ys) - Math.min(...ys) + 5];
    this.vb ||= [...this.full];
    const o = this.xy(0, 0);
    const shape = (p, k) => {
      const [cx, cy] = pts[k];
      if (p.kind === "scenery") return `<circle class="scn" cx="${cx}" cy="${cy}" r="0.14"/>`;
      const title = `<title>${esc(p.prefab)}${p.names.length ? "\n" + esc(p.names.join("\n")) : ""}</title>`;
      let body;
      if (p.kind === "conveyor") {
        const f = this.xy(p.fx, p.fz), len = p.len || 2, ang = Math.atan2(f[1] - o[1], f[0] - o[0]) * 180 / Math.PI, w = p.len ? 1 : 2;
        body = `<rect class="conv" x="${-len / 2}" y="${-w / 2}" width="${len}" height="${w}" rx="0.12" transform="translate(${cx} ${cy}) rotate(${ang})"/>`;
      } else if (p.tags.some((t) => t.table === "inputs") && !p.tags.some((t) => t.table === "outputs")) body = `<circle class="sens" cx="${cx}" cy="${cy}" r="0.3"/>`;
      else body = `<rect class="io" x="${cx - 0.4}" y="${cy - 0.4}" width="0.8" height="0.8" rx="0.08"/>`;
      return `<g class="part${this.sel === p.i ? " sel" : ""}" data-part="${p.i}">${title}${body}</g>`;
    };
    const order = { scenery: 0, conveyor: 1, io: 2 };
    const idx = L.parts.map((p, k) => k).sort((x, y) => order[L.parts[x].kind] - order[L.parts[y].kind]);
    const cams = (L.cameras || []).map((c, i) => { if (camIsVar(c)) return ""; const [x, y] = this.xy(c.x, c.z); return `<g class="cam ${camKind(c)}${camMain(L, MAPVIEW.cam) === i ? " cur" : ""}" data-cam="${i}"><title>${esc(camNice(c))} — 눌러서 Factory IO 화면을 이 카메라로 (우클릭: 메뉴)</title><circle cx="${x}" cy="${y}" r="0.62"/><text x="${x}" y="${y + 0.27}">${camTag(L, i)}</text></g>`; }).join("");
    this.svg.innerHTML = idx.map((k) => shape(L.parts[k], k)).join("") + `<g class="route"></g><g class="flow"></g><g class="camview"></g>` + cams + `<g class="marks"></g>`;
    this.view(); this.setMarks(this.marks); this.camView(); this.setRoute(this.route); this.setFlow(this.flow); mapCamShow(false); mapItemsShow(false);
  }
  camView() {                                                // 지금 카메라가 어디에 서서 어디를 보는지: 카메라 자리(작은 점)에서 보는 점까지 굵은 선
    const g = this.svg.querySelector(".camview"), c = this.L?.cameras?.[MAPVIEW.cam];
    if (!g) return;
    if (!c || c.cx == null) { g.innerHTML = ""; return; }
    const [x, y] = this.xy(c.x, c.z), [ex, ey] = this.xy(c.cx, c.cz);
    g.innerHTML = Math.hypot(ex - x, ey - y) < 1.6 ? `<circle class="top" cx="${x}" cy="${y}" r="1.25"/>`           // 위에서 보는 카메라
      : `<line x1="${ex}" y1="${ey}" x2="${x}" y2="${y}"/><circle class="eye" cx="${ex}" cy="${ey}" r="0.55"><title>카메라가 서 있는 자리 — 끌면 보는 방향이 바뀝니다. 방향마다 저장해 둔 카메라는 바로, 아니면 장면 파일에 저장 후 새로 고침</title></circle>`;
  }
  view() { if (this.vb) this.svg.setAttribute("viewBox", this.vb.map((v) => v.toFixed(3)).join(" ")); }
  fit() { if (this.full) { this.vb = [...this.full]; this.view(); } }
  partOf(dev) { return this.L?.parts.find((q) => q.tags.some((t) => t.device === dev)) || null; }
  setRoute(r) {                                              // 앱이 잡은 흐름 {parts[설비 번호 순서], emitter, end} → 설비 가운데를 잇는 굵은 선 + 화살표
    this.route = r || null;
    const g = $(".route", this.svg); if (!g) return;
    const P = this.L?.parts || [], ids = r ? [r.emitter, ...r.parts, r.end].filter((i) => i != null && P[i]) : [];
    if (ids.length < 2) { g.innerHTML = ""; return; }
    const pts = ids.map((i) => this.xy(P[i].x, P[i].z));
    let arrows = "";
    for (let k = 1; k < pts.length; k++) {
      const [ax, ay] = pts[k - 1], [bx, by] = pts[k], len = Math.hypot(bx - ax, by - ay);
      if (len < 1.2) continue;
      const mx = (ax + bx) / 2, my = (ay + by) / 2, ux = (bx - ax) / len, uy = (by - ay) / len;
      arrows += `<path d="M${mx + ux * 0.45} ${my + uy * 0.45}L${mx - ux * 0.3 - uy * 0.32} ${my - uy * 0.3 + ux * 0.32}L${mx - ux * 0.3 + uy * 0.32} ${my - uy * 0.3 - ux * 0.32}z"/>`;
    }
    const tx = (pt, t) => `<text x="${pt[0]}" y="${pt[1] - 1}">${t}</text>`;
    const side = (r.branches || []).map((b, n) => {            // 분기: 갈라지는 설비 → 분기의 설비들 → (합류하는 설비) — 점선, 번호
      const q = [b.from, ...b.parts, b.joins].filter((i) => i != null && P[i]).map((i) => this.xy(P[i].x, P[i].z));
      if (q.length < 2) return "";
      const m = q[Math.min(1, q.length - 1)];
      return `<polyline class="br${b.on ? " on" : ""}" points="${q.map((v) => v.join(",")).join(" ")}"/><circle class="brdot" cx="${q[0][0]}" cy="${q[0][1]}" r="0.5"/><text class="brtx" x="${m[0] + 0.7}" y="${m[1] - 0.5}">분기 ${n + 1}</text>`;
    }).join("");
    const feed = (r.feeders || []).map((f, n) => {             // 다른 Emitter에서 오는 병렬 줄: Emitter → 그 줄의 설비들 → (합류하는 설비 또는 Remover)
      const q = [f.emitter, ...f.parts, f.joins ?? f.end].filter((i) => i != null && P[i]).map((i) => this.xy(P[i].x, P[i].z));
      if (q.length < 2) return "";
      return `<polyline class="fd" points="${q.map((v) => v.join(",")).join(" ")}"/><text class="fdtx" x="${q[0][0]}" y="${q[0][1] - 1}">시작 ${n + 2}</text>`;
    }).join("");
    const hand = (r.handlers || []).map((h) => {                // 옮기는 설비(푸셔·집게·분류기·멈춤): 자주색 고리 + 옮기는 방향 화살표(집게는 양쪽)
      const [x, y] = this.xy(h.x, h.z);
      let arrow = "";
      if (h.to) {
        const [tx2, ty2] = this.xy(h.to[0], h.to[1]), len = Math.hypot(tx2 - x, ty2 - y) || 1, ux = (tx2 - x) / len, uy = (ty2 - y) / len;
        const head = (px, py, sx) => `<path d="M${px} ${py}L${px - sx * ux * 0.55 - uy * 0.3} ${py - sx * uy * 0.55 + ux * 0.3}L${px - sx * ux * 0.55 + uy * 0.3} ${py - sx * uy * 0.55 - ux * 0.3}z"/>`;
        arrow = `<line x1="${x}" y1="${y}" x2="${tx2}" y2="${ty2}"/>${head(tx2, ty2, 1)}${h.kind === "picker" ? head(x, y, -1) : ""}`;
      }
      return `<g class="hd ${h.kind}${MAPVIEW.hdSel === h.part ? " sel" : ""}" data-hd="${h.part}"><title>${esc(h.label)} — ${esc(h.name)} (${esc(h.line)}) · 눌러서 설정</title>${arrow}<circle cx="${x}" cy="${y}" r="0.62"/><text x="${x}" y="${y + 0.24}">${h.label[0]}</text></g>`;
    }).join("");
    g.innerHTML = feed + side + hand + `<polyline points="${pts.map((q) => q.join(",")).join(" ")}"/>${arrows}${tx(pts[0], "시작")}${r.end != null ? tx(pts[pts.length - 1], "끝") : ""}`;
  }
  flowPts(ids) {                                             // 설비 번호들 → 선의 점들: 컨베이어는 축을 따라 끝에서 끝까지(앞 점에 가까운 끝부터), 나머지는 가운데
    const P = this.L?.parts || [], out = [];
    const ends = (p) => { const h = (p.len || 0) / 2; return h ? [[p.x - p.fx * h, p.z - p.fz * h], [p.x + p.fx * h, p.z + p.fz * h]] : [[p.x, p.z]]; };
    const d2 = (a, b) => (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2;
    const list = ids.filter((i) => P[i]);
    list.forEach((i, k) => {
      let e = ends(P[i]);
      if (e.length === 2) {
        const ref = out.length ? out[out.length - 1].w : (list[k + 1] != null ? [P[list[k + 1]].x, P[list[k + 1]].z] : null);
        if (ref && (out.length ? d2(e[1], ref) < d2(e[0], ref) : d2(e[0], ref) < d2(e[1], ref))) e = [e[1], e[0]];   // 처음 것은 다음 설비에서 먼 끝부터
      }
      e.forEach((w) => out.push({ w, i }));
    });
    return out.map((o) => ({ p: this.xy(o.w[0], o.w[1]), i: o.i }));
  }
  setFlow(lines, sel = null, badges = false) {               // 공정 흐름 선(moveflow.js): [{name, line, parts[설비 번호 …]}] · sel = 고른 줄(line) — 그것만 굵게, 나머지는 흐리게 · badges = 고른 줄의 설비에 차례 번호
    this.flow = lines || null; this.flowSel = sel; this.flowBadges = badges;
    const g = $(".flow", this.svg); if (!g) return;
    const P = this.L?.parts || [];
    g.innerHTML = (lines || []).map((ln) => {
      const pts = this.flowPts(ln.parts); if (pts.length < 2) return "";
      const on = sel === ln.line, q = pts.map((o) => o.p);
      let arrows = "", acc = 0;
      for (let k = 1; k < q.length; k++) {
        const [ax, ay] = q[k - 1], [bx, by] = q[k], len = Math.hypot(bx - ax, by - ay); acc += len;
        if (len < 1.2 || (!on && acc < 5)) continue;           // 고르지 않은 줄은 화살표를 드문드문
        acc = 0;
        const mx = (ax + bx) / 2, my = (ay + by) / 2, ux = (bx - ax) / len, uy = (by - ay) / len, s = on ? 1 : 0.75;
        arrows += `<path d="M${mx + ux * 0.4 * s} ${my + uy * 0.4 * s}L${mx - ux * 0.25 * s - uy * 0.28 * s} ${my - uy * 0.25 * s + ux * 0.28 * s}L${mx - ux * 0.25 * s + uy * 0.28 * s} ${my - uy * 0.25 * s - ux * 0.28 * s}z"/>`;
      }
      let extra = "";
      if (on) {
        extra = `<text class="fl-name" x="${q[0][0] + 0.7}" y="${q[0][1] - 0.7}">${esc(ln.name.length > 22 ? ln.name.slice(0, 21) + "…" : ln.name)}</text>`;
        if (badges) extra += ln.parts.filter((i) => P[i]).map((i, n) => { const [x, y] = this.xy(P[i].x, P[i].z); return `<g class="fl-no"><circle cx="${x}" cy="${y}" r="0.48"/><text x="${x}" y="${y + 0.2}">${n + 1}</text></g>`; }).join("");
      }
      return `<g class="fl f${ln.line % 6}${ln.failover ? " fo" : ""}${on ? " sel" : sel != null ? " dim" : ""}" data-flow="${ln.line}"><title>${esc(ln.name)}</title><polyline points="${q.map((v) => v.join(",")).join(" ")}"/>${arrows}<circle class="fl-start" cx="${q[0][0]}" cy="${q[0][1]}" r="${on ? 0.42 : 0.3}"/>${extra}</g>`;
    }).join("");
  }
  setMarks(m) {                                              // {start: 장치, end: 장치} → 초록·빨강 고리
    this.marks = m || {};
    const g = $(".marks", this.svg); if (!g) return;
    const mark = (dev, cls, text) => {
      const p = dev && this.partOf(dev); if (!p) return "";
      const [x, y] = this.xy(p.x, p.z);
      return `<circle class="mark ${cls}" cx="${x}" cy="${y}" r="0.75"/><text class="marktx ${cls}" x="${x + 0.9}" y="${y + 0.2}">${text}</text>`;
    };
    const foc = (this.focus || []).map((i, n) => { const p = this.L?.parts[i]; if (!p) return ""; const [x, y] = this.xy(p.x, p.z);
      return `<circle class="mark ask" cx="${x}" cy="${y}" r="0.95"/><text class="marktx ask" x="${x + 1.05}" y="${y - 0.55}">${esc(Array.isArray(this.focusTx) ? (this.focusTx[n] ?? "") : (this.focusTx || ""))}</text>`; }).join("");
    g.innerHTML = mark(this.marks.start, "start", "시작") + mark(this.marks.end, "end", "끝") + foc;
  }
  setFocus(parts, text = "") { this.focus = parts || []; this.focusTx = text; this.setMarks(this.marks); }   // AI의 질문이 말하는 설비들 → 자주색 고리
  itemXY(it) {                                               // 추적한 아이템의 어림 자리: 지난 센서의 설비 → 다음 센서의 설비 사이
    const a = this.partOf(it.at.dev) || (it.next && this.partOf(it.next.dev)), b = (it.next && this.partOf(it.next.dev)) || a;
    if (!a) return null;
    return this.xy(a.x + (b.x - a.x) * it.frac, a.z + (b.z - a.z) * it.frac);
  }
  setItems(items, sel) {                                     // 아이템 = 주황 점(멈춘 것은 빨강, 고른 것은 굵은 테) — 누르면 cb.onItem(id)
    if (!this.L || !this.svg.firstChild) return;
    let g = $(".items", this.svg);
    if (!g) { g = document.createElementNS("http://www.w3.org/2000/svg", "g"); g.setAttribute("class", "items"); this.svg.appendChild(g); }
    const seen = {};
    g.innerHTML = (items || []).map((it) => {
      const p = this.itemXY(it); if (!p) return "";
      const k = p[0].toFixed(1) + "," + p[1].toFixed(1), n = seen[k] = (seen[k] || 0) + 1;      // 같은 자리에 겹치면 옆으로 조금씩
      const x = p[0] + (n - 1) * 0.5, y = p[1] - (n - 1) * 0.35;
      if (it.merged) return "";                               // 병렬 줄의 끝 = 본 흐름으로 넘어감 — 완료 표시를 하지 않는다
      if (it.done) return `<g class="item done"><circle cx="${x}" cy="${y}" r="0.75"/><text x="${x}" y="${y + 0.25}">✓</text><title>아이템 #${it.id} — 공정의 끝 지점까지 갔습니다(완료)</title></g>`;
      return `<g class="item${it.lost ? " lost" : it.stuck ? " stuck" : ""}${it.id === sel ? " sel" : ""}" data-item="${it.id}"><circle cx="${x}" cy="${y}" r="0.75"/><text x="${x}" y="${y + 0.25}">${it.lost ? "?" : it.short ?? it.id}</text>`
        + `<title>아이템 #${it.id} — ${esc(it.line_name)} · ${Math.round(it.secs)}초째${it.lost ? " (화면에 없을 수 있음 — " + esc(it.lost_why || "") + ")" : it.stuck ? " (멈춤)" : ""} — 누르면 이 아이템을 짚습니다</title></g>`;
    }).join("");
  }
  live(live) {                                               // 켜진 센서·움직이는 설비를 초록으로
    if (!this.L) return;
    $$(".part", this.svg).forEach((el) => {
      const p = this.L.parts[+el.dataset.part];
      el.classList.toggle("on", !!live && p.tags.some((t) => (t.table === "inputs" || t.table === "outputs") && live[t.table]?.[t.addr]));
    });
  }
  select(i, center = false) {
    const p = this.L?.parts[i]; if (!p) return null;
    this.sel = i;
    $$(".part", this.svg).forEach((el) => el.classList.toggle("sel", +el.dataset.part === i));
    if (center) {                                            // 그 설비가 가운데 오게 옮기기만 한다 — 확대는 사용자가 정한 그대로
      const [x, y] = this.xy(p.x, p.z);
      this.vb = [x - this.vb[2] / 2, y - this.vb[3] / 2, this.vb[2], this.vb[3]]; this.view();
    }
    return p;
  }
  clear() { this.sel = null; $$(".part.sel", this.svg).forEach((x) => x.classList.remove("sel")); }
  nearestCam(p) {                                            // 방향 카메라(GXW 03b…)는 빼고 고른 뒤, 그 구역에서 고른 방향으로
    let best = -1, bd = 1e9;
    (this.L?.cameras || []).forEach((c, i) => { if (camIsVar(c)) return; const d = (c.x - p.x) ** 2 + (c.z - p.z) ** 2; if (d < bd) { bd = d; best = i; } });
    return camWithDir(this.L, best);
  }
  bind() {
    const svg = this.svg; let drag = null, pm = null;         // pm = 설비를 끌어 옮기는 중(moveMode — moveflow.js)
    const toWorld = (mx, my) => { let [px, py] = [mx, my]; for (let k = 0; k < MAPVIEW.rot; k++) [px, py] = [py, -px]; return [MAPVIEW.flip ? -px : px, -py]; };   // xy()를 거꾸로
    const toMap = (e) => { const r = svg.getBoundingClientRect(), s = Math.max(this.vb[2] / r.width, this.vb[3] / r.height); return [this.vb[0] + this.vb[2] / 2 + (e.clientX - r.left - r.width / 2) * s, this.vb[1] + this.vb[3] / 2 + (e.clientY - r.top - r.height / 2) * s, s]; };
    svg.addEventListener("wheel", (e) => {
      if (!this.vb) return; e.preventDefault(); e.stopPropagation();
      const [mx, my] = toMap(e), k = e.deltaY > 0 ? 1.25 : 0.8, w = Math.min(this.full[2] * 1.5, Math.max(3, this.vb[2] * k)), f = w / this.vb[2];
      this.vb = [mx - (mx - this.vb[0]) * f, my - (my - this.vb[1]) * f, w, this.vb[3] * f]; this.view();
    }, { passive: false });
    let eye = null;                                           // 카메라 자리(검은 점)를 끄는 중
    svg.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || !this.vb) return;
      e.stopPropagation();
      const itEl = e.target.closest?.(".item[data-item]");    // 아이템 점이 설비보다 먼저(끝난 것은 누르지 않는다)
      if (itEl && this.cb.onItem) { this.cb.onItem(+itEl.dataset.item, e); return; }
      if (e.target.closest?.(".camview .eye") && this.cb.onCamMove) { eye = { cam: MAPVIEW.cam, moved: false }; svg.setPointerCapture(e.pointerId); svg.classList.add("eyedrag"); return; }
      const mvEl = this.moveMode && this.cb.onPartMove && e.target.closest?.(".part[data-part]");      // 옮기기 모드: 설비를 잡았다
      if (mvEl) { pm = { i: +mvEl.dataset.part, el: mvEl, at: toMap(e), d: null }; svg.setPointerCapture(e.pointerId); return; }
      // 네모로 고르기(cb.onBox가 있을 때): Ctrl(⌘)·Shift를 누르고 끌거나, [끌어서 고르기]를 켜 두고 끌면 화면을 옮기지 않고 네모를 그린다
      // Alt를 누르고 끌거나 boxMode가 "sub"면 **빼는 네모**(빨강) — 네모 안의 것을 고른 데서 뺀다(사용자: "드레그로 해당 부분을 선택 해제 할 수도 있게")
      const box = !!this.cb.onBox && (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || this.boxMode), sub = box && (e.altKey || this.boxMode === "sub");
      drag = { x: e.clientX, y: e.clientY, vb: [...this.vb], moved: false, box, sub, at: toMap(e) }; svg.setPointerCapture(e.pointerId);
    });
    svg.addEventListener("mousedown", (e) => e.stopPropagation());             // 창을 끌어 옮기는 것과 섞이지 않게
    svg.addEventListener("pointermove", (e) => {
      if (eye) {                                              // 방향 카메라가 있으면 끄는 쪽의 저장 카메라로 바로 전환, 없으면 점과 점선을 따라 움직이고 놓을 때 저장
        const [mx, my] = toMap(e), ln = svg.querySelector(".camview line"), dot = svg.querySelector(".camview .eye");
        let [px, py] = [mx, my];
        for (let k = 0; k < MAPVIEW.rot; k++) [px, py] = [py, -px];              // xy()를 거꾸로
        if (this.cb.onCamAim?.(MAPVIEW.flip ? -px : px, -py)) { eye.live = true; return; }
        eye.moved = true; eye.at = [mx, my];
        ln?.setAttribute("x1", mx); ln?.setAttribute("y1", my); dot?.setAttribute("cx", mx); dot?.setAttribute("cy", my);
        return;
      }
      if (pm) { const [mx, my] = toMap(e); pm.d = [mx - pm.at[0], my - pm.at[1]]; pm.el.setAttribute("transform", `translate(${pm.d[0]} ${pm.d[1]})`); return; }
      if (!drag) return;
      const s = toMap(e)[2], dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 4) { drag.moved = true; svg.classList.add("drag"); }
      if (drag.moved && drag.box) {                             // 네모(배치도 좌표)
        const [mx, my] = toMap(e), x0 = Math.min(mx, drag.at[0]), y0 = Math.min(my, drag.at[1]), w = Math.abs(mx - drag.at[0]), h = Math.abs(my - drag.at[1]);
        if (!drag.el) { drag.el = document.createElementNS("http://www.w3.org/2000/svg", "rect"); drag.el.setAttribute("class", drag.sub ? "selbox sub" : "selbox"); svg.appendChild(drag.el); }
        drag.el.setAttribute("x", x0); drag.el.setAttribute("y", y0); drag.el.setAttribute("width", w); drag.el.setAttribute("height", h); drag.rect = [x0, y0, x0 + w, y0 + h];
        return;
      }
      if (drag.moved) { this.vb = [drag.vb[0] - dx * s, drag.vb[1] - dy * s, drag.vb[2], drag.vb[3]]; this.view(); }
    });
    svg.addEventListener("contextmenu", (e) => {               // 우클릭: 그 자리에 카메라 넣기 / 넣은 카메라 지우기
      if (!this.vb || !this.L) return;
      e.preventDefault(); e.stopPropagation();
      let [px, py] = toMap(e);
      for (let k = 0; k < MAPVIEW.rot; k++) [px, py] = [py, -px];              // xy()를 거꾸로
      const el = document.elementFromPoint(e.clientX, e.clientY), part = el?.closest?.(".part"), cam = el?.closest?.(".cam");
      this.cb.onMenu?.({ x: MAPVIEW.flip ? -px : px, z: -py, part: part && svg.contains(part) ? +part.dataset.part : null, cam: cam && svg.contains(cam) ? +cam.dataset.cam : null, cx: e.clientX, cy: e.clientY });
    });
    svg.addEventListener("pointerup", (e) => {
      if (eye) {
        const was = eye; eye = null; svg.classList.remove("eyedrag");
        if (was.moved && was.at && !was.live) {
          let [px, py] = was.at;
          for (let k = 0; k < MAPVIEW.rot; k++) [px, py] = [py, -px];            // xy()를 거꾸로
          this.cb.onCamMove(was.cam, MAPVIEW.flip ? -px : px, -py);
        }
        return;
      }
      if (pm) {                                               // 놓았다 → 그 자리(미터)로 cb.onPartMove — 끌지 않고 누르기만 했으면 고르기
        const w = pm; pm = null;
        if (w.d && Math.hypot(w.d[0], w.d[1]) > 0.05) { const p = this.L.parts[w.i], [ox, oy] = this.xy(p.x, p.z), [x, z] = toWorld(ox + w.d[0], oy + w.d[1]); this.cb.onPartMove(w.i, x, z); }
        else { w.el.removeAttribute("transform"); this.cb.onPart?.(w.i, e); }
        return;
      }
      const was = drag; drag = null; svg.classList.remove("drag");
      if (was?.el) was.el.remove();
      if (was?.box && was.moved && was.rect) {                  // 네모 안에 가운데가 든 설비·센서 → cb.onBox(번호들)
        const [x0, y0, x1, y1] = was.rect;
        const inside = (this.L?.parts || []).filter((q) => { const [px, py] = this.xy(q.x, q.z); return px >= x0 && px <= x1 && py >= y0 && py <= y1; }).map((q) => q.i);
        this.cb.onBox(inside, e, !!was.sub); return;
      }
      if (!was || was.moved) return;
      const under = document.elementsFromPoint(e.clientX, e.clientY).filter((x) => svg.contains(x));          // 겹쳐 있으면 그 아래 것도 본다
      const pick = (sel) => under.map((x) => x.closest?.(sel)).find(Boolean), part = pick(".part"), cam = pick(".cam"), hd = pick(".hd");
      const camFirst = MAPVIEW.camShow === "full";             // 카메라를 흐리게 둔 동안은 그 아래의 설비가 먼저 눌린다
      if (hd && this.cb.onHandler) this.cb.onHandler(+hd.dataset.hd, e);
      else if (cam && (camFirst || !part)) this.cb.onCam?.(+cam.dataset.cam);
      else if (part) this.cb.onPart?.(+part.dataset.part, e);
      else if (cam) this.cb.onCam?.(+cam.dataset.cam);
      else { this.clear(); this.cb.onBlank?.(); }
    });
  }
}
/* 저장된 카메라 단추 줄(배치도 아래) — 두 배치도가 같이 쓴다 */
/* 구역 카메라의 방향(파이썬 factoryio.add_area_cameras(views)): 'GXW 03 - …'가 기본(덜 가리는 방향), 'GXW 03b'·'c'·'d' = 90°씩 돈 것, 't' = 위에서.
   방향 카메라는 목록·배치도에 따로 그리지 않고 [돌려 보기] 단추로 고른다. 고른 방향은 구역마다 기억한다(MAPVIEW.dirs — 그 구역의 설비를 다시 누르면 그 방향으로). */
const CAMDIRS = [["", "기본", "이 구역에서 높은 설비에 가장 덜 가리는 방향"], ["b", "↻ 90°", "기본에서 90° 돌아서 본다"], ["c", "↻ 180°", "반대쪽에서 본다"], ["d", "↻ 270°", "기본에서 270° 돌아서 본다"], ["t", "위", "거의 바로 위에서 내려다본다"]];
function camVar(name) { const m = /^((?:GXW|MY) \d+)([a-z]?) - /.exec(name || ""); return m ? { n: m[1], v: m[2] } : null; }   // MY = 배치도에서 우클릭으로 넣은 것
const camIsTop = (c) => /^TOP /.test(c?.name || "");     // 설비 바로 위 카메라 — 목록·배치도에는 안 그리고 설비를 누를 때만 쓴다
const camIsVar = (c) => !!camVar(c.name)?.v || camIsTop(c);
/* 설비를 누르면 그 설비 바로 위에서 보는 구도로(사용자: "설비를 누르면 설비 상단에서 보는 구도로 곧바로, 카메라가 없으면 그 위치에 카메라를 만들어서").
   열려 있는 장면의 카메라는 밖에서 못 만든다(장면 파일에 넣고 다시 열어야 보인다) → **설비마다 위 카메라를 한 번에 만들어 두고**(scene_top_cameras) 그다음부터는 누르는 즉시 바뀐다. */
const TOPCAM = { asked: false, busy: false };
function camTopOf(L, p) {                                    // 그 자리에 가장 가까운 위 카메라(거리 제한 없음 — 위 카메라가 있으면 늘 그 구도로), 없으면 -1
  let best = -1, bd = Infinity;
  (L?.cameras || []).forEach((c, i) => { if (!camIsTop(c) || /^TOP S/.test(c.name)) return; /* 구간 카메라(TOP S…)는 아이템용 — 설비를 누를 때는 설비 위 카메라 */ const d =(c.x - p.x) ** 2 + (c.z - p.z) ** 2; if (d < bd) { bd = d; best = i; } });
  return best;
}
function camTopOld(L) {                                      // 장면에 든 위 카메라가 예전 높이인가(기준 높이가 바뀌었다 — 사용자가 원하는 구도에 맞춰 7 m → 10 m)
  const t = (L?.cameras || []).find(camIsTop);
  return !!t && L.top_h != null && t.cy != null && Math.abs((t.cy - (t.py ?? 1)) - L.top_h) > 0.4;
}
async function camTopMake(scene, redo) {
  if (TOPCAM.busy) return;
  if (redo && !confirm(redo ? "위에서 보는 카메라의 높이가 바뀌었습니다(더 높이, 더 넓게 — 컨베이어 여러 대가 한눈에).\n장면의 위 카메라를 새 높이로 다시 만들까요?\n\n· 원본은 백업하고, Factory IO에서 장면을 한 번 다시 엽니다(저장하지 않은 변경은 사라집니다)."
    : "설비마다 '바로 위에서 보는 카메라'를 장면 파일에 만들어 둘까요?\n\n· 한 번 만들면 그다음부터는 설비를 누르는 즉시 그 설비 위에서 봅니다.\n· 원본은 백업하고, Factory IO에서 장면을 한 번 다시 엽니다(저장하지 않은 변경은 사라집니다).")) return;
  TOPCAM.busy = true;
  const r = await api("scene_top_cameras", scene || P.proj?.scene || null, !redo);   // 묻지 않고 부른 첫 만들기는 설정 '장면 파일 자동 고침'을 따른다(ask면 sceneedit.js가 묻는다)
  TOPCAM.busy = false;
  if (!r?.ok) return;
  toast(`위에서 보는 카메라 ${r.added}대를 만들었습니다 — Factory IO에서 장면을 다시 엽니다`, false, 5000);
  lsSet("gx_fr_ok", "1");
  await fioRefresh(true, false, r.path || scene || "");
}
document.addEventListener("click", async (e) => {            // [카메라 촘촘히] — 위 카메라를 격자로 다시 깐다(묻지 않는다). 다시 연 뒤 Factory IO가 못 열었으면 백업으로(installAfterRefresh)
  if (!e.target.closest("#fvCamDense") || TOPCAM.busy) return;
  TOPCAM.busy = true;
  const r = await api("scene_top_cameras", FVMAP.L?.path || P.proj?.scene || null);
  TOPCAM.busy = false;
  if (!r?.ok) { toast(r?.error || "카메라를 만들지 못했습니다", true, 7000); return; }
  toast(`위 카메라 ${r.added}대를 깔았습니다(원본 백업) — Factory IO가 장면을 다시 엽니다`, false, 7000);
  lsSet("gx_fr_ok", "1");
  if (typeof QA !== "undefined") QA.installed = { path: r.path, backup: r.backup };
  await fioRefresh(true, false, r.path);
});
function camGoPart(map, p) {                                 // 설비 → 위 카메라가 있으면 그것으로, 없으면 가장 가까운 저장 카메라 + (처음 한 번) 만들지 묻기
  const L = map.L, top = camTopOf(L, p);
  if (top >= 0 && camTopOld(L) && !TOPCAM.askedOld) { TOPCAM.askedOld = true; setTimeout(() => camTopMake(L?.path, true), 50); }
  if (top >= 0) return fioCamera(top, true);
  const went = fioCamera(map.nearestCam(p), true);
  if (!TOPCAM.asked && !(L?.cameras || []).some(camIsTop)) { TOPCAM.asked = true; setTimeout(() => camTopMake(L?.path), 50); }
  return went;
}
/* 카메라를 사람이 읽는 이름으로: 'GXW 25 - WH Inbound curve' → 구역 25 · WH Inbound curve, 'MY 01 - 입구' → 내 카메라 1 · 입구. 종류 = orig(장면에 있던 것)·area(구역)·mine(우클릭으로 넣은 것).
   배치도의 짧은 표시(camTag): 구역은 번호만, 내 것은 M1, 원래 것은 C1 … */
function camKind(c) { return /^GXW \d/.test(c.name) ? "area" : /^MY \d/.test(c.name) ? "mine" : "orig"; }
function camNice(c) {
  const m = /^(GXW|MY) (\d+)[a-z]? - (.*)$/.exec(c?.name || "");
  return !m ? (c?.name || "카메라") : (m[1] === "GXW" ? `구역 ${+m[2]}` : `내 카메라 ${+m[2]}`) + ` · ${m[3]}`;
}
const CAMVIEW_NAMES = new Proxy({ "": "", t: " (위에서)" }, { get: (o, k) => (k in o ? o[k] : " (돌린 방향)") });
function camTag(L, i) {
  const c = L.cameras[i], m = /^(GXW|MY) (\d+)/.exec(c.name);
  return m ? (m[1] === "GXW" ? String(+m[2]) : "M" + +m[2]) : "C" + (L.cameras.slice(0, i + 1).filter((x) => camKind(x) === "orig").length);
}
function camSiblings(L, i) {                                // 같은 곳을 보는 방향 카메라들(위에서 보는 것 포함) → [{j(번호), v(방향 글자), o(카메라)}]
  const k = camVar(L?.cameras?.[i]?.name);
  return k ? L.cameras.map((o, j) => ({ o, j, k: camVar(o.name) })).filter((x) => x.k && x.k.n === k.n).map((x) => ({ j: x.j, v: x.k.v, o: x.o })) : [];
}
function camRot(d) {                                        // 돌려 보기: 기본 → b → c → … → 기본 (d = -1이면 거꾸로) — 그 구역에 저장된 방향만큼
  const L = camLayout(), k = camVar(L?.cameras?.[MAPVIEW.cam]?.name);
  if (!k) return;
  const ring = camSiblings(L, MAPVIEW.cam).map((x) => x.v).filter((v) => v !== "t").sort(), at = Math.max(0, ring.indexOf(k.v));
  if (ring.length > 1) camDir(ring[(at + d + ring.length) % ring.length]);
}
/* 카메라 점을 끄는 동안: 그 구역에 방향 카메라가 저장돼 있으면, 끄는 쪽에 가장 가까운 것으로 **그 자리에서** Factory IO 화면을 바꾼다(가운데 가까이 끌면 '위에서').
   저장된 카메라끼리의 전환이라 새로 고침이 필요 없다. 방향 카메라가 없는 카메라면 false → 자유롭게 옮겨 장면 파일에 저장하는 쪽(camMoved). */
function camAim(map, x, z) {
  const L = map.L, c = L?.cameras?.[MAPVIEW.cam], sib = camSiblings(L, MAPVIEW.cam).filter((s) => s.o.cx != null);
  if (!c || sib.length < 3) return false;
  const reach = Math.max(...sib.map((s) => Math.hypot(s.o.cx - s.o.x, s.o.cz - s.o.z))), top = sib.find((s) => s.v === "t");
  let best = null;
  if (top && Math.hypot(x - c.x, z - c.z) < reach * 0.3) best = top;
  else {
    const a = Math.atan2(z - c.z, x - c.x); let bd = 9;
    for (const s of sib) {
      if (s.v === "t") continue;
      let e = Math.abs(Math.atan2(s.o.cz - s.o.z, s.o.cx - s.o.x) - a); if (e > Math.PI) e = 2 * Math.PI - e;
      if (e < bd) { bd = e; best = s; }
    }
  }
  if (best && best.j !== MAPVIEW.cam) { (MAPVIEW.dirs ||= {})[camVar(c.name).n] = best.v; fioCamera(best.j); }
  return true;
}
/* ---- 그림 위에서 마우스로 카메라(사용자: "여기서 마우스로 카메라 이동, 카메라 각도 이동은 되게 못하나?") ----
   열려 있는 장면의 카메라를 밖에서 자유롭게 움직일 길은 없다(설명서 확인) → **저장된 카메라끼리의 전환**으로 흉내 낸다(이것은 바로 된다):
   왼쪽 끌기 = 옮기기(끈 반대쪽에 있는 이웃 구역의 카메라로, 보는 방향은 그대로) · 오른쪽 끌기 = 돌려 보기(70px마다 한 칸) · 휠 = 위에서 ↔ 비스듬히.
   구역 카메라(GXW …)를 만들어 둔 장면에서 쓸모가 있다 — 없으면 원래 있던 카메라 사이만 오간다. 오른쪽 벡터는 Unity 좌표(앞 (fx, fz) → 오른쪽 (fz, −fx))로 잡았다. PC에서 좌우가 뒤집혀 보이면 고칠 것. */
function camEnsure() {                                      // 지금 카메라를 모르면(앱이 아직 한 번도 안 바꿨다) 첫 구역 카메라로 맞추고 false
  const L = camLayout(); if (!L?.cameras?.length) { toast("이 장면의 저장된 카메라를 읽지 못했습니다 — [배치도]를 열어 두세요", true, 5000); return false; }
  if (MAPVIEW.cam >= 0 && L.cameras[MAPVIEW.cam]) return true;
  const j = L.cameras.findIndex((c) => { const k = camVar(c.name); return k && !k.v; });
  fioCamera(j >= 0 ? j : 0); return false;
}
function camPan(dx, dy) {                                   // 화면을 (dx, dy)만큼 끌었다 → 그 반대쪽(보이는 쪽)의 이웃 카메라로
  if (!camEnsure()) return;
  const L = camLayout(), c = L.cameras[MAPVIEW.cam], main = camMain(L, MAPVIEW.cam), kv = camVar(c.name)?.v || "";
  const ref = c.cx != null && Math.hypot(c.x - c.cx, c.z - c.cz) > 0.5 ? c : (camSiblings(L, MAPVIEW.cam).find((x) => x.v !== "t" && x.o.cx != null)?.o || null);
  let fx = 0, fz = 1; if (ref) { const d = Math.hypot(ref.x - ref.cx, ref.z - ref.cz) || 1; fx = (ref.x - ref.cx) / d; fz = (ref.z - ref.cz) / d; }
  const rx = fz, rz = -fx, wx = -dx * rx + dy * fx, wz = -dx * rz + dy * fz, wl = Math.hypot(wx, wz) || 1;
  let best = -1, bd = 1e9;
  L.cameras.forEach((o, j) => {
    if (camIsVar(o) || j === main) return;
    const vx = o.x - c.x, vz = o.z - c.z, d = Math.hypot(vx, vz); if (d < 0.5) return;
    if ((vx * wx + vz * wz) / (d * wl) < 0.6) return;        // 끈 쪽에서 53° 안에 있는 것만
    if (d < bd) { bd = d; best = j; }
  });
  if (best < 0) { toast("그쪽에는 저장된 카메라가 없습니다" + (L.cameras.some((o) => camVar(o.name)) ? "" : " — 배치도 아래 [카메라 더 만들기]에서 구역 카메라를 만들면 촘촘히 옮길 수 있습니다"), true, 5000); return; }
  const n = camVar(L.cameras[best].name)?.n, same = n && kv ? camFind(L, n, kv) : -1;      // 보는 방향은 그대로
  fioCamera(same >= 0 ? same : camWithDir(L, best));
}
function camTop(on) {                                       // 위에서 ↔ 비스듬히
  if (!camEnsure()) return;
  const L = camLayout(), k = camVar(L.cameras[MAPVIEW.cam].name); if (!k) return toast("이 카메라는 방향을 바꿀 수 없습니다 — 구역 카메라(카메라 더 만들기)에서 됩니다", true, 5000);
  if (on && k.v !== "t") { MAPVIEW.lastDir = k.v; camDir("t"); } else if (!on && k.v === "t") camDir(MAPVIEW.lastDir || "");
}
function camGestures(img) {
  let g = null;
  img.addEventListener("pointerdown", (e) => { if (fvMouseOn()) return; e.preventDefault(); img.setPointerCapture(e.pointerId); g = { x: e.clientX, y: e.clientY, ax: e.clientX, rot: e.button === 2 || e.shiftKey, turned: 0 }; img.classList.add("dragging"); });
  img.addEventListener("pointermove", (e) => {
    if (g && !e.buttons) { g = null; img.classList.remove("dragging"); return; }      // 단추를 뗀 것을 놓쳤다(창 밖에서 뗌) — 끌기가 남아 마우스만 움직여도 카메라가 넘어가지 않게
    if (g && !g.rot) {                                     // 끄는 동안 이어서 옮긴다(위 카메라가 촘촘히 깔려 있으면 60px마다 그쪽 이웃 카메라로 — 놓을 때까지 기다리지 않는다)
      const L = camLayout(), dx = e.clientX - (g.px ?? g.x), dy = e.clientY - (g.py ?? g.y), d = Math.hypot(dx, dy);
      if (d >= 60 && Date.now() - (g.at || 0) > 180 && L?.cameras?.some(camIsTop) && typeof camKeyMove === "function") {
        g.px = e.clientX; g.py = e.clientY; g.at = Date.now(); g.moved = true;
        camKeyMove(-dx / d, dy / d);                           // 그림을 오른쪽으로 끌면 왼쪽을 본다 · 아래로 끌면 위쪽(앞)을 본다
      }
      return;
    }
    if (!g || !g.rot) return;
    const d = e.clientX - g.ax;
    if (Math.abs(d) >= 70) { g.ax = e.clientX; g.turned++; if (camEnsure()) camRot(d > 0 ? -1 : 1); }
  });
  const end = (e) => {
    if (!g) return; const dx = e.clientX - g.x, dy = e.clientY - g.y, was = g; g = null; img.classList.remove("dragging");
    if (was.moved) return;                                    // 끄는 동안 이미 옮겼다
    if (!was.rot && Math.hypot(dx, dy) >= 40) camPan(dx, dy);
    else if (!was.rot && Math.hypot(dx, dy) < 8 && typeof qaVideoClick === "function") qaVideoClick(e, img);   // 그냥 누름 = 그 자리의 아이템 짚기(QA 중)
  };
  img.addEventListener("pointerup", end); img.addEventListener("pointercancel", () => { g = null; img.classList.remove("dragging"); });
  let wheelAt = 0;
  img.addEventListener("wheel", (e) => { if (fvMouseOn()) return; e.preventDefault(); const now = Date.now(); if (now - wheelAt < 500) return; wheelAt = now; camTop(e.deltaY > 0); }, { passive: false });
  img.addEventListener("contextmenu", (e) => e.preventDefault());
  img.title = "끌기 = 화면 옮기기(이웃 구역의 카메라로) · 오른쪽 끌기(또는 Shift+끌기) = 돌려 보기 · 휠 = 위에서 ↔ 비스듬히  — 저장된 카메라끼리 바꾸는 것이라 한 칸씩 움직입니다";
  img.classList.add("cam-drag");
}
function camStep(d) {                                       // 이전·다음 카메라(방향 카메라는 건너뛴다)
  const L = camLayout(), list = (L?.cameras || []).map((c, i) => i).filter((i) => !camIsVar(L.cameras[i]));
  if (!list.length) return;
  const at = list.indexOf(camMain(L, MAPVIEW.cam));
  fioCamera(camWithDir(L, list[(at + d + list.length) % list.length]));
}
function camLayout() { return $("#sceneDlg").open ? SC.layout : FV.layout; }
function camFind(L, n, v) { return (L?.cameras || []).findIndex((c) => { const k = camVar(c.name); return k && k.n === n && k.v === v; }); }
function camMain(L, i) { const k = camVar(L?.cameras?.[i]?.name); if (!k || !k.v) return i; const j = camFind(L, k.n, ""); return j < 0 ? i : j; }
function camWithDir(L, i) {                                  // 구역의 기본 카메라 i → 그 구역에서 고른 방향의 카메라
  const k = camVar(L?.cameras?.[i]?.name), v = k && (MAPVIEW.dirs ||= {})[k.n];
  const j = v ? camFind(L, k.n, v) : -1;
  return j < 0 ? i : j;
}
function camDirPaint() {
  const L = camLayout(), k = camVar(L?.cameras?.[MAPVIEW.cam]?.name);
  $$(".sc-camdir").forEach((el) => { el.hidden = !k || camFind(L, k.n, "t") < 0; });
  $$(".sc-camdir [data-camdir]").forEach((b) => b.classList.toggle("cur", !!k && b.dataset.camdir === k.v));
  $$("[data-camsel]").forEach((el) => { el.value = String(camMain(L, MAPVIEW.cam)); if (el.selectedIndex < 0) el.value = "-1"; });
  MAPVIEW.maps.forEach((m) => m.camView?.());
}
function camDir(v) {
  const L = camLayout(), k = camVar(L?.cameras?.[MAPVIEW.cam]?.name);
  if (!k) return;
  const j = camFind(L, k.n, v);
  if (j < 0) return toast("이 구역에는 그 방향의 카메라가 없습니다 — [카메라 더 만들기]에서 '돌려 볼 수 있게 방향마다 저장'을 켜고 다시 만드세요", true, 6000);
  (MAPVIEW.dirs ||= {})[k.n] = v;
  fioCamera(j);
}
function camOpts() { try { return { radius: 5, dist: 1, views: true, ...JSON.parse(lsGet("gx_cam_opts") || "{}") }; } catch (e) { return { radius: 5, dist: 1, views: true }; } }
function camBarHTML(L, base, camTag = true) {
  const warn = camTag ? "" : `<details class="sc-camwarn"><summary>설비를 눌러도 Factory IO 화면이 안 따라옵니다 — 카메라 태그를 이어야 합니다 (누르면 방법)</summary>
    <ol><li>Factory IO의 DRIVERS 화면 오른쪽 <b>ACTUATORS</b> 목록에서 <b>FACTORY I/O (Camera Position)</b>을 찾습니다(목록 아래쪽).</li>
    <li>가운데 표의 <b>빈 Holding Reg 칸</b>에 끌어다 놓습니다.</li>
    <li>빈 칸이 없으면: 오른쪽 위 <b>CONFIGURATION</b> → <b>I/O Points</b>에서 <b>Register Outputs의 Count</b>를 1 늘리고(예: 13 → 14) 돌아오면 빈 Holding Reg 칸이 하나 생깁니다.
      실행·일시정지·리셋 단추와 시운전의 장면 리셋까지 쓰려면 <b>Digital Outputs의 Count</b>도 3 늘려 FACTORY I/O (Run)·(Pause)·(Reset)을 Coil 칸에 이으세요.</li>
    <li>장면을 저장(Ctrl+S)하고, 이 창에서 장면을 다시 고르면 이 안내가 사라집니다.</li></ol>
    <div>지금은 이 태그가 이어져 있지 않아 카메라를 바꿀 수 없습니다. 배치도와 목록은 그대로 따라갑니다.</div>
    <div class="sc-wire"><button class="btn small" data-wire title="장면 파일에 FACTORY I/O (Camera Position)·(Run)·(Pause)·(Reset)·(Running)·(Paused)을 빈 주소에 이어 준다 — 원본은 백업으로 남긴다">앱이 대신 이어 주기</button><span>장면 파일을 고칩니다(백업을 남김). 실행·일시정지·리셋 태그도 같이 이어집니다.</span></div></details>`;
  if (!(L?.cameras || []).length) return warn + `<span class="sp-hint">이 장면에는 저장된 카메라가 없습니다 — Factory IO에서 카메라 위치를 하나 저장해 두면 여기서 전환하고 더 만들 수 있습니다.</span>`;
  const o = camOpts(), groups = [["orig", "장면에 원래 있던 카메라"], ["area", "구역 카메라 (자동으로 만든 것)"], ["mine", "내가 넣은 카메라 (배치도에서 우클릭)"]];
  const opt = (c, i) => `<option value="${i}">${esc(camNice(c))}</option>`;
  const sel = `<option value="-1">— 카메라 고르기 —</option>` + groups.map(([k, t]) => {
    const list = L.cameras.map((c, i) => (!camIsVar(c) && camKind(c) === k ? opt(c, i) : "")).join("");
    return list ? `<optgroup label="${t}">${list}</optgroup>` : "";
  }).join("");
  const pick = (key, list) => `<select data-camopt="${key}">${list.map(([v, t]) => `<option value="${v}" ${+o[key] === v ? "selected" : ""}>${t}</option>`).join("")}</select>`;
  return warn
    + `<div class="cam-row"><b class="cam-lbl">Factory IO 카메라</b>`
    + `<button data-camstep="-1" title="이전 카메라">◀</button><select data-camsel title="Factory IO 화면을 이 카메라로 바꾼다 — 배치도의 카메라 표시를 눌러도 된다">${sel}</select><button data-camstep="1" title="다음 카메라">▶</button>`
    + `<span class="sc-camdir" hidden><span class="cam-lbl">돌려 보기</span>`
    + `<button data-camrot="-1" title="같은 곳을 왼쪽으로 한 칸 돌아간 자리에서 본다">⟲ 왼쪽</button><button data-camrot="1" title="같은 곳을 오른쪽으로 한 칸 돌아간 자리에서 본다">오른쪽 ⟳</button>`
    + `<button data-camdir="t" title="같은 곳을 거의 바로 위에서 내려다본다">위에서</button><button data-camdir="" title="이 구역에서 높은 설비에 가장 덜 가리는 처음 방향으로">처음 방향</button></span>`
    + `<span class="grow"></span><label title="배치도의 설비나 입출력 목록의 줄을 누르면, 가장 가까운 카메라로 Factory IO 화면을 바꾼다"><input type="checkbox" data-camauto ${lsGet("gx_cam_auto") === "0" ? "" : "checked"}> 설비를 누르면 화면도 따라가기</label></div>`
    + `<div class="sc-camstat" hidden></div>`
    + `<details class="cam-make" ${lsGet("gx_cam_make") === "1" ? "open" : ""}><summary>카메라 더 만들기 · 설정</summary>`
    + `<div class="cam-box"><b>자동으로 만들기</b><span>설비를 가까운 것끼리 묶어 구역마다 카메라를 만듭니다. 다시 만들면 예전 구역 카메라는 지우고 새로 만듭니다.</span>`
    + `<div class="cam-row"><label>구역 나누기 ${pick("radius", [[5, "크게 — 카메라 적게"], [3.5, "보통"], [2.5, "잘게 — 카메라 많이, 더 가까이"]])}</label>`
    + `<label>카메라 거리 ${pick("dist", [[0.6, "가까이"], [1, "보통"], [1.5, "멀리"]])}</label>`
    + `<label title="구역마다 방향이 다른 카메라 아홉 개(45°씩 여덟 방향 · 위에서)를 저장한다 — 배치도에서 카메라의 검은 점을 끌거나 [돌려 보기]를 누르면 새로 고침 없이 바로 바뀐다. 끄면 구역마다 하나"><input type="checkbox" data-camopt="views" ${o.views ? "checked" : ""}> 돌려 볼 수 있게 방향마다 저장 (구역마다 9개)</label>`
    + `<button class="cam-go" data-camgen title="장면 파일에 구역 카메라를 넣는다 (원본은 백업)">구역 카메라 자동으로 만들기</button></div></div>`
    + `<div class="cam-box"><b>원하는 자리에 직접 넣기</b><span>배치도에서 보고 싶은 설비나 자리를 <b>우클릭 → 카메라 추가</b>. 넣은 카메라(주황 M1, M2 …) 위에서 우클릭하면 지울 수 있습니다. 거리와 방향 저장은 위 설정을 따릅니다.</span></div>`
    + `<div class="cam-box"><b>배치도 표시</b><span><i class="cam-key orig"></i> C1 … 장면에 원래 있던 카메라 · <i class="cam-key area"></i> 숫자 = 구역 카메라 · <i class="cam-key mine"></i> M1 … 내가 넣은 카메라 · 점선 = 지금 카메라가 서 있는 자리(검은 점)에서 보는 곳까지 — <b>검은 점을 끌면 보는 방향이 바뀝니다</b> — 방향마다 저장해 둔 카메라(구역·내 카메라)는 끄는 대로 바로, 그렇지 않은 카메라는 장면 파일에 저장한 뒤 새로 고침</span></div>`
    + `<div class="cam-box"><b>엉뚱한 카메라로 갈 때만</b><div class="cam-row"><label title="Factory IO가 카메라를 0부터 세는지 1부터 세는지 — 보통 0">카메라 번호의 시작 <select data-cambase><option value="0" ${base ? "" : "selected"}>0 (보통)</option><option value="1" ${base ? "selected" : ""}>1</option></select></label></div></div>`
    + `</details>`;
}
const camAuto = () => lsGet("gx_cam_auto") !== "0";
async function fioCamera(i, quiet) {                        // Factory IO를 저장된 카메라 i로 (quiet = 설비를 눌러 따라가는 전환: 같은 카메라면 안 보냄)
  if (i < 0) return;
  const same = i === MAPVIEW.cam && quiet;                   // 이 설비에 가장 가까운 저장 카메라가 지금 것과 같다 — 그래도 다시 보내고, 왜 안 움직이는지 적는다
  const scene = $("#sceneDlg").open ? SC.path : (FV.layout?.path || "");          // 지금 보고 있는 장면의 태그 주소를 쓴다(추측하지 않게)
  let r = null; try { r = await window.pywebview.api.scene_camera(i, scene || null); } catch (e) { /* 아래에서 적는다 */ }
  const name = camLayout()?.cameras?.[i]?.name || `카메라 ${i}`;
  let msg, bad = false;
  if (r?.ok) {
    MAPVIEW.cam = i; const main = camMain(camLayout(), i);
    $$(".sc-map .cam").forEach((b) => b.classList.toggle("cur", +b.dataset.cam === main));
    camDirPaint();
    const L = camLayout(), c = L?.cameras?.[i], nice = `<b>${esc(camNice(c))}</b>${CAMVIEW_NAMES[camVar(name)?.v || ""] || ""}`, canTurn = camFind(L, camVar(name)?.n, "t") >= 0;
    const tech = `<span class="cam-tech" title="Factory IO의 FACTORY I/O (Camera Position) 태그(Holding Reg ${r.addr})에 ${r.wrote}을 썼습니다 — 저장 이름: ${esc(name)}">ⓘ</span>`;
    msg = same ? `이 설비에 가장 가까운 카메라가 지금 보고 있는 ${nice}라서 화면이 그대로입니다. ` + (canTurn ? "가려서 안 보이면 [돌려 보기]를 눌러 보세요." : "더 가까이 보려면 아래 [카메라 더 만들기]를 여세요.")
      : `지금 화면: ${nice} ${tech}` + (r.running === true ? (canTurn ? " — 가려서 안 보이면 [돌려 보기]" : "") : "");
    if (r.running === false) { bad = true; msg += ` — <b>Factory IO가 실행 중이 아닙니다.</b> 실행(▶) 중일 때만 카메라가 바뀝니다.` + (r.can_run ? ` <button class="sp-mini" data-camrun>▶ Factory IO 실행</button>` : " Factory IO에서 ▶를 누르세요."); }
    else if (r.running == null) msg += " — Factory IO가 실행(▶) 중이어야 바뀝니다";

  } else {
    bad = true; msg = esc(r?.error || "카메라를 바꾸지 못했습니다");
    if (r?.need_wire) { msg += ` <button class="sp-mini" data-camwire>앱이 이어 주고 Factory IO 다시 열기</button>`; if (!quiet) camWireOffer(scene); }   // 알림만 띄우지 않고 바로 해 준다
    else if (!quiet) toast(r?.error || "카메라를 바꾸지 못했습니다", true, 7000);
  }
  $$(".sc-camstat").forEach((el) => { el.innerHTML = msg; el.classList.toggle("bad", bad); el.hidden = false; });
  return r;
}
/* 카메라 태그가 안 이어져 있다 → 앱이 장면 파일에 이어 주고 Factory IO를 다시 연다(사용자: "앱에서 화면 이동하려면 아직도 이런다"). 물어보는 것은 한 번만 */
const CAMWIRE = { asked: false, busy: false };
async function camWireOffer(scene, force) {
  if (CAMWIRE.busy || (CAMWIRE.asked && !force)) return;
  CAMWIRE.asked = true;
  if (!confirm("Factory IO 화면을 앱에서 옮기려면 카메라 태그가 장면에 이어져 있어야 합니다.\n\n앱이 장면 파일에 이어 주고(원본은 백업) Factory IO에서 장면을 다시 열까요?\n· Factory IO에서 저장하지 않은 변경은 사라집니다.\n· 한 번만 하면 됩니다.")) return;
  CAMWIRE.busy = true;
  const r = await api("scene_wire_controls", scene || P.proj?.scene || null);
  CAMWIRE.busy = false;
  if (!r?.ok) return;
  lsSet("gx_fr_ok", "1");                                   // 방금 확인했다 — 새로 고침이 또 묻지 않게
  await fioRefresh(true, false, r.path || scene || "");
}
document.addEventListener("click", (e) => { if (e.target.closest("[data-camwire]")) camWireOffer($("#sceneDlg").open ? SC.path : (FV.layout?.path || ""), true); });

/* Factory IO 새로 고침(파이썬 fiorefresh.py): 닫기 → 장면 다시 열기 → Modbus 서버 → 앱 연결 → 실행 → 확인. 진행은 떠 있는 카드 #fioRefresh에(0.5초마다 fio_refresh_poll).
   끝나면 장면 정보·제어 태그·배치도를 다시 읽는다. reopen false = Factory IO는 그대로 두고 연결·실행·확인만. */
const FR = { timer: 0 };
const FR_ICON = { wait: "·", run: "…", ok: "✓", skip: "–", fail: "!" };
function fioRefreshPaint(v) {
  let el = $("#fioRefresh");
  if (!el) { el = document.createElement("div"); el.id = "fioRefresh"; el.className = "fio-refresh-card"; }
  const host = $("dialog[open]") || document.body;           // 열린 창 위에 보이게
  if (el.parentElement !== host) host.appendChild(el);
  const busy = v.state === "running";
  el.innerHTML = `<div class="fr-head"><b>Factory IO 새로 고침</b><span class="grow"></span>${busy ? `<span class="fr-sec">${Math.round(v.sec)}초</span><button data-frstop>멈춤</button>` : `<button data-frclose title="닫기">✕</button>`}</div>`
    + (v.need ? `<div class="fr-need">${esc(v.need)}</div>` : "")
    + `<ol class="fr-steps">` + v.steps.map((s) => `<li class="${s.state}"><i>${FR_ICON[s.state] || ""}</i><span><b>${esc(s.title)}</b>${s.note ? ` — ${esc(s.note)}` : ""}</span></li>`).join("") + `</ol>`
    + (busy ? "" : `<div class="fr-sum ${v.state}">${esc(v.summary || "")}</div>`
      + (v.state === "failed" ? `<div class="fr-again"><button data-fragain="0" title="Factory IO는 그대로 두고 연결·실행·확인만 다시">연결만 다시</button><button data-fragain="1">처음부터 다시</button></div>` : ""));
}
async function fioRefreshWatch() {
  clearTimeout(FR.timer);
  let r = null; try { r = await window.pywebview.api.fio_refresh_poll(); } catch (e) { /* 다음에 */ }
  const v = r?.refresh;
  if (!v) return;
  fioRefreshPaint(v);
  if (v.state === "running") { FR.timer = setTimeout(fioRefreshWatch, 500); return; }
  MAPVIEW.cam = -1;                                          // 끝났다 — 다시 읽는다
  if (typeof linkAfterRefresh === "function") linkAfterRefresh(v);
  if (typeof installAfterRefresh === "function") installAfterRefresh(v);
  if (typeof mvAfterRefresh === "function") mvAfterRefresh(v);
  if ($("#sceneDlg").open) $("#scCamBar")._afterWire?.();
  if (!$("#fioView").hidden) { $("#fvCamBar")._afterWire?.(); fvTick(); }
  if (v.state === "done") setTimeout(() => { if ($("#fioRefresh .fr-sum.done")) $("#fioRefresh")?.remove(); }, 6000);
}
async function fioRefresh(reopen = true, ask = true, scenePath = "") {
  const path = scenePath || ($("#sceneDlg").open ? SC.path : (FV.layout?.path || P.proj?.scene || ""));
  if (reopen && ask && lsGet("gx_fr_ok") !== "1") {
    if (!confirm("Factory IO를 닫고 장면을 다시 엽니다.\n\n· Factory IO에서 저장하지 않은 변경은 사라집니다(장면 파일에 넣은 제어 태그·카메라는 파일에 있으므로 그대로 반영됩니다).\n· 그다음 Factory IO와 앱 연결(Modbus 또는 OPC UA) → 실행(▶) → 연동 확인까지 자동으로 합니다.\n· 드라이버가 저절로 연결되지 않으면 DRIVERS의 CONNECT만 한 번 눌러 주면 이어집니다.\n\n계속할까요? (다음부터는 묻지 않습니다)")) return;
    lsSet("gx_fr_ok", "1");
  }
  const r = await api("fio_refresh_start", { path, reopen });
  if (r?.ok) { fioRefreshPaint(r.refresh); fioRefreshWatch(); }
}
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-fiorefresh]")) fioRefresh();
  else if (e.target.closest("[data-frstop]")) window.pywebview.api.fio_refresh_stop();
  else if (e.target.closest("[data-frclose]")) $("#fioRefresh")?.remove();
  else if (e.target.closest("[data-fragain]")) fioRefresh(e.target.closest("[data-fragain]").dataset.fragain === "1", false);
});
/* 장면 파일에 제어 태그 이어 주기(파이썬 factoryio.wire_controls) — 고친 뒤 Factory IO에서 장면을 다시 열어야 한다 */
async function wireControls(path, after) {
  if (!confirm("장면 파일을 고쳐 Factory IO 제어 태그(카메라·실행·일시정지·리셋)를 빈 주소에 이어 줍니다.\n\n· 원본은 같은 폴더에 백업으로 남습니다.\n· Factory IO에서 그 장면이 열려 있으면, 고친 뒤 저장하지 말고 장면을 다시 여세요(저장하면 도로 덮입니다).\n\n계속할까요?")) return;
  const r = await api("scene_wire_controls", path || null);
  if (!r?.ok) return;
  if (!r.added.length) { toast("이을 태그가 없습니다 — 이미 모두 이어져 있습니다"); after?.(); return; }
  const list = r.added.map((x) => `${x.name} → ${x.table === "outputs" ? "Coil" : x.table === "inputs" ? "Input" : "Holding Reg"} ${x.addr}`).join("\n");
  if (confirm(`장면 파일에 이어 주었습니다:\n\n${list}\n\nFactory IO에는 장면을 다시 열어야 반영됩니다(저장하지 말고).\n지금 [Factory IO 새로 고침]으로 다시 열고 연결·실행까지 할까요?\n\n백업: ${r.backup}`)) fioRefresh(true, false);
  after?.();
}
/* 배치도 우클릭 메뉴(파이썬 factoryio.add_camera·remove_camera): 그 자리(설비 위면 그 설비)를 보는 카메라를 장면 파일에 넣는다 — 이름 'MY 01 - …'.
   거리·방향 여럿은 카메라 막대의 설정(camOpts)을 따른다. 여러 개를 넣은 뒤 Factory IO에서 장면을 한 번만 다시 열면 된다. */
function ctxMenu(x, y, items) {
  $(".ctx-menu")?.remove();
  const m = document.createElement("div");
  m.className = "ctx-menu";
  m.innerHTML = items.map((it, i) => it.note ? `<div class="note">${esc(it.note)}</div>` : `<button data-i="${i}">${esc(it.label)}</button>`).join("");
  ($("dialog[open]") || document.body).appendChild(m);       // 열린 창(dialog) 위에 보이게
  const r = m.getBoundingClientRect();
  m.style.left = Math.max(4, Math.min(x, innerWidth - r.width - 4)) + "px"; m.style.top = Math.max(4, Math.min(y, innerHeight - r.height - 4)) + "px";
  const close = () => { m.remove(); document.removeEventListener("pointerdown", away, true); document.removeEventListener("keydown", key, true); };
  const away = (e) => { if (!m.contains(e.target)) close(); };
  const key = (e) => { if (e.key === "Escape") { e.stopPropagation(); e.preventDefault(); close(); } };
  m.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { close(); items[+b.dataset.i].run(); } });
  setTimeout(() => { document.addEventListener("pointerdown", away, true); document.addEventListener("keydown", key, true); }, 0);
}
/* 카메라 자리(검은 점)를 끌어 옮김 → 장면 파일의 그 카메라에 저장(파이썬 factoryio.move_camera). Factory IO에는 새로 고침 뒤에 보인다 — 여러 대를 옮기고 한 번만 새로 고치면 된다. */
async function camMoved(map, i, x, z, scene) {
  const c = map.L?.cameras?.[i];
  if (!c) return;
  const r = await api("scene_camera_edit", scene || null, { op: "move", name: c.name, cx: x, cz: z });
  if (!r?.ok) { map.camView(); return; }                     // 못 고쳤으면 그림을 되돌린다
  c.cx = r.cx; c.cz = r.cz;
  MAPVIEW.maps.forEach((m) => { const o = m.L?.cameras?.[i]; if (o && o.name === c.name) { o.cx = r.cx; o.cz = r.cz; } m.camView(); });
  $$(".sc-camstat").forEach((el) => {
    el.innerHTML = `<b>${esc(camNice(c))}</b> 카메라의 자리를 옮겨 장면 파일에 저장했습니다. Factory IO 화면에는 장면을 다시 열어야 보입니다 — 다른 카메라도 옮긴 뒤 한 번에 <button class="sp-mini fio-refresh" data-fiorefresh>⟳ Factory IO 새로 고침</button>`;
    el.classList.remove("bad"); el.hidden = false;
  });
}
function mapMenu(map, ev, scene, after) {
  const L = map.L, part = ev.part != null ? L.parts[ev.part] : null, cam = ev.cam != null ? L.cameras[ev.cam] : null, o = camOpts();
  const at = part ? { x: part.x, z: part.z } : { x: ev.x, z: ev.z };
  let near = part;
  if (!near) { let bd = 1e9; L.parts.forEach((q) => { if (q.kind === "scenery") return; const d = (q.x - at.x) ** 2 + (q.z - at.z) ** 2; if (d < bd) { bd = d; near = q; } }); }
  const dflt = near ? (near.group || near.tags?.[0]?.name || near.prefab) : "camera";
  const items = [{ label: part ? `이 설비를 보는 카메라 추가${o.views ? " (방향 아홉 개)" : ""}` : `여기를 보는 카메라 추가${o.views ? " (방향 아홉 개)" : ""}`, run: async () => {
    const label = prompt("카메라 이름 (목록에 'MY 01 - 이름'으로 보입니다)", dflt);
    if (label == null) return;
    const r = await api("scene_camera_edit", scene || null, { op: "add", x: at.x, z: at.z, label, dist: o.dist, views: o.views ? 8 : 0 });
    if (!r?.ok) return;
    toast(`${r.cameras[0]} 을(를) 장면 파일에 넣었습니다 — 다 넣은 뒤 [⟳ Factory IO 새로 고침]을 누르면 Factory IO에 반영됩니다`, false, 9000);
    MAPVIEW.cam = -1; after?.();
  } }];
  if (map === FVMAP && typeof qaAddEmitter === "function")    // 프로젝트의 배치도: 고른 자리에 팔레트 Emitter를 만들어 넣는다(장면 파일을 고침)
    items.push({ label: "여기에 팔레트 Emitter 넣기 (장면 파일에 만들어 넣음)", run: () => qaAddEmitter(false, { x: at.x, z: at.z }) },
               { label: "여기에 팔레트 Emitter 넣기 — 사본 장면에 시험", run: () => qaAddEmitter(true, { x: at.x, z: at.z }) });
  if (map === FVMAP && typeof mentionAdd === "function") {     // 프로젝트의 배치도: 설비를 QA 채팅에 언급으로(mention.js) — 고른 것이 여럿이면 한 번에
    const sel = (QA.queue || []).filter((i) => L.parts[i]);
    if (part) items.unshift({ label: `QA 채팅에 언급 — ${mentionLabel(part)}`, run: () => mentionAdd(part.i) });
    if (sel.length > 1) items.splice(part ? 1 : 0, 0, { label: `고른 설비 ${sel.length}개를 QA 채팅에 언급`, run: () => mentionAdd(sel) });
  }
  const inLine = (i) => SC.route.parts.includes(i) || [...(SC.route.feeders || []), ...(SC.route.branches || [])].some((x) => (x.parts || []).includes(i));
  if (map === SCMAP && part && SC.route && !inLine(part.i) && (part.kind === "conveyor" || /Sorter|Turntable|Transfer/.test(part.prefab)))
    items.unshift({ label: `여기서 갈라지는 분기로 넣기 — ${(part.tags?.[0]?.name || part.prefab).split(" | ")[0]}`, run: () => scBranchAt(part.i) });
  if (cam && cam.name.startsWith("MY ")) items.push({ label: `카메라 지우기: ${cam.name}`, run: async () => {
    if (!confirm(`${cam.name} 카메라를 장면 파일에서 지웁니다(방향 카메라도 같이). 원본은 백업으로 남습니다.\n\n지우면 그 뒤 카메라의 번호가 당겨지므로, Factory IO에서 장면을 다시 열기 전에는 카메라 전환이 어긋날 수 있습니다.`)) return;
    const r = await api("scene_camera_edit", scene || null, { op: "remove", name: cam.name });
    if (!r?.ok) return;
    toast(`${r.removed.length}개를 지웠습니다 — [⟳ Factory IO 새로 고침]을 누르면 Factory IO에 반영됩니다`, false, 7000);
    MAPVIEW.cam = -1; after?.();
  } });
  else if (cam) items.push({ note: "이 카메라는 원래 장면에 있던 것이거나 구역 카메라라 여기서 지우지 않습니다" });
  items.push({ note: `카메라 거리 ${o.dist === 0.6 ? "가까이" : o.dist === 1.5 ? "멀리" : "보통"} · ${o.views ? "돌려 볼 수 있게 9개" : "1개"} — 아래 [카메라 더 만들기 · 설정]을 따릅니다` });
  ctxMenu(ev.cx, ev.cy, items);
}
/* 구역마다 저장 카메라 만들기(파이썬 factoryio.add_area_cameras) — 고친 뒤 Factory IO에서 장면을 다시 열어야 한다 */
async function areaCameras(path, after) {
  const o = camOpts();
  if (!confirm("설비를 가까운 것끼리 묶어, 구역마다 가까이 보는 카메라를 장면 파일에 저장합니다.\n배치도에서 설비를 누르면 그 구역 카메라로 Factory IO 화면이 갑니다.\n\n"
    + "· 구역마다 높은 설비(랙·크레인 …)에 덜 가리는 방향을 골라 기본 카메라로 둡니다.\n"
    + (o.views ? "· 구역마다 아홉 개(45°씩 여덟 방향 · 위에서)를 넣습니다 — 배치도에서 카메라의 검은 점을 끌거나 [돌려 보기]를 누르면 새로 고침 없이 바로 바뀝니다.\n" : "· 구역마다 하나씩 넣습니다('돌려 볼 수 있게 방향마다 저장'을 켜면 아홉 개씩).\n")
    + "· 기존 카메라는 그대로 두고 그 뒤에 'GXW 01 - …' 이름으로 넣습니다(다시 누르면 새로 만듭니다).\n· 원본은 같은 폴더에 백업으로 남습니다.\n· Factory IO에서 그 장면이 열려 있으면, 고친 뒤 저장하지 말고 장면을 다시 여세요.\n\n계속할까요?")) return;
  const r = await api("scene_add_cameras", path || null, { ...o, views: o.views ? 8 : 0 });
  if (!r?.ok) return;
  if (confirm(`${r.areas}구역, 카메라 ${r.added}개를 장면 파일에 넣었습니다.\n\nFactory IO에는 장면을 다시 열어야 반영됩니다(저장하지 말고).\n지금 [Factory IO 새로 고침]으로 다시 열고 연결·실행까지 할까요?\n\n백업: ${r.backup}`)) fioRefresh(true, false);
  MAPVIEW.cam = -1; MAPVIEW.dirs = {};
  after?.();
}
function camBarBind(el) {
  el.addEventListener("click", (e) => { const b = e.target.closest("[data-camdir]"); if (b) camDir(b.dataset.camdir); });
  el.addEventListener("change", (e) => {
    const k = e.target.dataset?.camopt; if (!k) return;
    lsSet("gx_cam_opts", JSON.stringify({ ...camOpts(), [k]: k === "views" ? e.target.checked : +e.target.value }));
  });
  el.addEventListener("click", (e) => { if (e.target.closest("[data-camgen]")) areaCameras(el.dataset.scene || "", el._afterWire); });
  el.addEventListener("click", (e) => { if (e.target.closest("[data-wire]")) wireControls(el.dataset.scene || "", el._afterWire); });
  el.addEventListener("click", async (e) => {
    if (!e.target.closest("[data-camrun]")) return;
    const r = await api("fio_control", "run", true);
    if (r?.ok) { const c = MAPVIEW.cam; MAPVIEW.cam = -1; setTimeout(() => fioCamera(c < 0 ? 0 : c), 900); }       // 실행된 뒤 같은 카메라를 다시 보낸다
  });
  el.addEventListener("click", (e) => {
    const rot = e.target.closest("[data-camrot]"), step = e.target.closest("[data-camstep]");
    if (rot) camRot(+rot.dataset.camrot); else if (step) camStep(+step.dataset.camstep);
  });
  el.addEventListener("change", (e) => { if ("camsel" in e.target.dataset && +e.target.value >= 0) fioCamera(camWithDir(camLayout(), +e.target.value)); });
  el.addEventListener("toggle", (e) => { if (e.target.classList?.contains("cam-make")) lsSet("gx_cam_make", e.target.open ? "1" : "0"); }, true);
  el.addEventListener("change", async (e) => {
    if ("camauto" in e.target.dataset) { lsSet("gx_cam_auto", e.target.checked ? "1" : "0"); $$("[data-camauto]").forEach((x) => (x.checked = e.target.checked)); }
    if ("cambase" in e.target.dataset) { await saveSettings({ fio_cam_first: +e.target.value }); MAPVIEW.cam = -1; $$("[data-cambase]").forEach((x) => (x.value = e.target.value)); }
  });
}
/* 공정 설계 창의 배치도 */
const SCMAP = new LayoutMap($("#scMap"), {
  onPart: (i) => scSelectPart(i), onCam: (i) => fioCamera(i),             // 배치도에서 누른 것은 이미 보이는 자리 — 화면을 옮기지 않는다
  onMenu: (ev) => mapMenu(SCMAP, ev, SC.path, $("#scCamBar")._afterWire),
  onCamMove: (i, x, z) => camMoved(SCMAP, i, x, z, SC.path),
  onCamAim: (x, z) => camAim(SCMAP, x, z),
  onHandler: (part, e) => hdOpen(part, e.clientX, e.clientY),
  onBlank: () => { $$("#scTags .io").forEach((x) => (x.hidden = false)); },
});
function scRenderMap() {
  $("#scMapBox").hidden = !SC.layout?.parts?.length;
  SCMAP.set(SC.layout);
  $("#scCamBar").innerHTML = camBarHTML(SC.layout, SC.camBase, SC.camTag); camDirPaint();
  $("#scCamBar").dataset.scene = SC.path || "";
  $("#scCamBar")._afterWire = async () => scShowScene(await api("scene_info", SC.path));
}
/* 설비 하나를 고른다: 배치도에서 강조하고(center면 그리로 옮김), 목록에는 그 설비의 입출력만, Factory IO는 가까운 카메라로 */
function scSelectPart(i, { center = false, filter = true } = {}) {
  const p = SCMAP.select(i, center); if (!p) return;
  if (filter) {
    const devs = new Set(p.tags.map((t) => t.device));
    $("#scFilter").value = ""; syncClear($("#scFilter"));
    $$("#scTags .io").forEach((el) => (el.hidden = devs.size > 0 && !devs.has(el.dataset.dev)));
    $("#scLiveState").textContent = devs.size ? `${p.group || p.prefab} — ${devs.size}개만 보는 중 (거르기 칸을 비우면 전부)` : `${p.prefab} — 이어진 입출력 없음`;
  }
  if (camAuto()) camGoPart(SCMAP, p);
}
$("#scMapRot").addEventListener("click", () => mapTurn(true, false));
$("#scMapFlip").addEventListener("click", () => mapTurn(false, true));
$("#scMapFit").addEventListener("click", () => SCMAP.fit());
camBarBind($("#scCamBar"));

function scMarkPicks() {                                    // 시작·끝 지점으로 고른 센서를 목록에 표시
  $$("#scTags .io[data-t='inputs']").forEach((el) => {
    const d = el.dataset.dev, st = SC.spec?.start === d, en = SC.spec?.end === d;
    el.classList.toggle("pick", st || en);
    $("[data-scpick='start']", el)?.classList.toggle("is", st); $("[data-scpick='end']", el)?.classList.toggle("is", en);
  });
  SCMAP.setMarks({ start: SC.spec?.start, end: SC.spec?.end });
}
function scApplyLive(live) {
  const now = Date.now();
  $$("#scTags .io").forEach((el) => {
    const t = el.dataset.t, v = live?.[t]?.[+el.dataset.addr], key = t + el.dataset.addr;
    el.classList.toggle("nolive", v === undefined);
    if (t === "inputs" || t === "outputs") {
      el.classList.toggle("on", !!v);
      if (t === "inputs" && v !== undefined && SC.last[key] !== undefined && SC.last[key] !== v) {        // 방금 바뀐 센서
        el.classList.add("chg"); setTimeout(() => el.classList.remove("chg"), 2500);
        SC.recent = [{ dev: el.dataset.dev, name: $(".nm", el).title, on: !!v, at: now }, ...SC.recent.filter((r) => r.dev !== el.dataset.dev)].slice(0, 4);
      }
    } else { const s = $(".val", el); if (s) s.textContent = v === undefined ? "" : v; }
    if (v !== undefined) SC.last[key] = v;
  });
  SCMAP.live(live);
  SC.recent = SC.recent.filter((r) => now - r.at < 20000);
  $("#scRecent").innerHTML = SC.recent.length ? "방금 바뀐 센서: " + SC.recent.map((r) => `<button data-scgo="${esc(r.dev)}" title="${esc(r.name)} — 눌러서 목록에서 보기">${esc(r.dev)} ${r.on ? "켜짐" : "꺼짐"}</button>`).join("") : "";
}
async function scLiveTick() {
  clearTimeout(SC.liveTimer);
  if (!$("#sceneDlg").open || document.hidden) fioStreamStop($("#scImg"));
  if (!$("#sceneDlg").open) return;
  if (!document.hidden) {
    try {
      const r = await window.pywebview.api.scene_live();
      if (r?.ok) { scApplyLive(r.live); if (SCMAP.sel == null) $("#scLiveState").textContent = `● 실시간 (${r.server.host}:${r.server.port})`; }
      else { scApplyLive(null); $("#scLiveState").textContent = "지금 값을 못 읽음"; $("#scLiveState").title = r?.error || ""; }
      const img = $("#scImg"), msg = $("#scImgMsg"), box = $(".sc-view");
      if (document.body.classList.contains("sc-embedded")) { fioStreamStop(img); img.hidden = true; msg.hidden = true; SC.liveOk = !!r?.ok; SC.liveTimer = setTimeout(scLiveTick, 600); return; }   // 진짜 창이 붙어 있다(embed.js) — 찍지 않는다
      const vw = Math.round(box.clientWidth * Math.min(2, devicePixelRatio || 1));
      const stream = await fioStreamSrc(img, vw);
      const v = stream ? await window.pywebview.api.fio_view_info() : await window.pywebview.api.fio_view(vw);
      if (v?.ok) { if (!stream) img.src = v.src; img.hidden = false; msg.hidden = true; } else { img.hidden = true; msg.hidden = false; msg.textContent = v?.error || "화면을 받지 못했습니다"; }
      SC.liveOk = !!r?.ok;
    } catch (e) { /* 다음에 다시 */ }
  }
  SC.liveTimer = setTimeout(scLiveTick, SC.liveOk ? 600 : 2500);
}
$("#scFilter").addEventListener("input", (e) => { const q = e.target.value.trim().toLowerCase(); SCMAP.clear(); $$("#scTags .io").forEach((el) => (el.hidden = !!q && !el.dataset.q.includes(q))); });
$("#scRecent").addEventListener("click", (e) => {
  const b = e.target.closest("[data-scgo]"); if (!b) return;
  $("#scFilter").value = ""; $$("#scTags .io").forEach((el) => (el.hidden = false));
  const el = $(`#scTags .io[data-dev="${b.dataset.scgo}"]`); if (el) { el.scrollIntoView({ block: "center" }); el.classList.add("chg"); setTimeout(() => el.classList.remove("chg"), 2500); }
});
$("#scTags").addEventListener("click", async (e) => {
  const row = e.target.closest(".io"), pick = e.target.closest("[data-scpick]"), pulse = e.target.closest("[data-scpulse]");
  if (row && !pick && !pulse && SC.layout) {                 // 줄을 누르면 배치도가 그 설비로 가고 Factory IO는 가까운 카메라로
    const p = SCMAP.partOf(row.dataset.dev);
    if (p) { scSelectPart(p.i, { center: true, filter: false }); $$("#scTags .io.cur").forEach((x) => x.classList.remove("cur")); row.classList.add("cur"); }
    return;
  }
  if (pick && row) { const k = pick.dataset.scpick; SC.spec[k] = SC.spec[k] === row.dataset.dev ? "" : row.dataset.dev; scRenderSpec(); scMarkPicks(); return; }
  if (pulse) {
    pulse.disabled = true;
    const r = await api("scene_pulse", +pulse.dataset.scpulse, 1.5);
    if (r?.ok) { pulse.textContent = "켜는 중…"; setTimeout(() => { pulse.textContent = "잠깐 켜기"; pulse.disabled = false; }, r.sec * 1000 + 200); if (r.device) toast(`${r.device}을(를) 잠깐 강제로 켭니다 (앱이 연결돼 RUN 중)`, false, 2500); }
    else pulse.disabled = false;
  }
});
$("#sceneDlg").addEventListener("close", () => clearTimeout(SC.liveTimer));

/* ---- 공정 설계: 시작·끝 지점, 흐름(단계마다 켤 설비·넘어가는 조건·분류 기준). SC.spec을 고치고 다시 그린다(글자 칸은 그리지 않고 값만).
   파이썬 flowgen.py가 같은 모양을 검사해 래더로 만든다. 장면별로 저장돼 다음에 그대로 나온다. ---- */
const spGet = (path) => path.split(".").reduce((o, k) => o?.[k], SC.spec);
function spSet(path, v) { const ks = path.split("."), last = ks.pop(); const o = ks.reduce((x, k) => x[k], SC.spec); o[last] = v; }
function spDefault(tags) {
  const only = (part) => { const l = (tags.inputs || []).filter((x) => x.part === part); return l.length === 1 ? l[0].device : ""; };   // 버튼이 하나뿐일 때만 미리 고른다(여럿이면 사용자가)
  return { start_btn: only("StartPushButton"), stop_btn: only("StopPushButton"), stop_nc: true, auto_start: false, start: "", end: "", repeat: true, always_on: [], rules: [],
           steps: [{ name: "", outs: [], sets: [], until: { type: "on", dev: "" }, sort: [] }] };
}
function spOpts(table, sel, none = "—") {
  return `<option value="">${none}</option>` + (SC.tags?.[table] || []).map((x) => `<option value="${esc(x.device)}" ${x.device === sel ? "selected" : ""}>${esc(x.device)} ${esc(x.name)}</option>`).join("");
}
const spName = (d) => { for (const t of Object.keys(SC.tags || {})) { const x = SC.tags[t].find((y) => y.device === d); if (x) return x.name; } return ""; };
function spChip(path, d, i) {                                // 설비 하나: 이름을 누르면 배치도와 화면이 그 설비로, ×는 빼기
  return `<span class="sp-chip" title="${esc(d)} ${esc(spName(d))} — 누르면 배치도와 화면이 이 설비로"><span class="go" data-spgo="${esc(d)}">${esc(d)} ${esc(spName(d).slice(0, 22))}</span><button data-sprm="${path}.${i}" title="빼기">×</button></span>`;
}
/* 운전 중 늘 켜 둘 설비: 많으면 벽이 된다 → 줄마다 묶어(본 흐름 · 시작 N · 분기 N · 그 밖) 접어 둔다. 지우기 번호는 always_on의 원래 자리 그대로. */
function spAlways() {
  const list = SC.spec.always_on || [], R = SC.route;
  const groups = [], put = (label, cls, devs) => { const it = list.map((d, i) => [d, i]).filter(([d]) => devs.has(d) && !taken.has(d)); it.forEach(([d]) => taken.add(d)); if (it.length) groups.push({ label, cls, it }); };
  const taken = new Set();
  if (R) {
    (R.feeders || []).forEach((f, n) => put(`시작 ${n + 2} · ${(f.name || "").split(" | ")[0]}`, "fd", new Set(f.runs || [])));
    (R.branches || []).forEach((b, n) => put(`분기 ${n + 1} · ${(b.text || "").split(" → ")[0]}`, "br", new Set(b.runs || [])));
  }
  const rest = list.map((d, i) => [d, i]).filter(([d]) => !taken.has(d));
  if (rest.length) groups.unshift({ label: R ? "본 흐름" : "", cls: "main", it: rest });
  const open = SC.alwaysOpen ?? list.length <= 10;
  return `<details class="sp-always" ${open ? "open" : ""}><summary>운전 중 늘 켜 둘 설비 <b>${list.length}개</b>` + (groups.length > 1 ? ` <span class="sp-hint">— ${groups.map((g) => `${esc(g.label)} ${g.it.length}`).join(" · ")}</span>` : "")
    + `</summary>${groups.map((g) => `<div class="sp-agroup ${g.cls}">${g.label ? `<span class="lbl">${esc(g.label)}</span>` : ""}<span class="sp-chips">${g.it.map(([d, i]) => spChip("always_on", d, i)).join("")}</span></div>`).join("")}
    <div class="sp-agroup"><span class="sp-chips"><select class="sp-add" data-spadd="always_on">${spOpts("outputs", "", "＋ 설비")}</select></span><span class="sp-hint">예: Emitter, 늘 도는 컨베이어. FACTORY I/O (Run)은 알아서 늘 켭니다.</span></div></details>`;
}
function spChips(path) {
  const list = spGet(path) || [];
  return `<span class="sp-chips">${list.map((d, i) => `${spChip(path, d, i)}`).join("")}<select class="sp-add" data-spadd="${path}">${spOpts("outputs", "", "＋ 설비")}</select></span>`;
}
function spCond(path, time) {
  const c = spGet(path) || {};
  const types = [["on", "센서가 켜지면"], ["off", "센서가 꺼지면"], ...(time ? [["time", "시간이 지나면"]] : []), ["cmp", "아날로그 값이"]];
  let h = `<span class="sp-cond"><select data-sp="${path}.type">${types.map(([v, t]) => `<option value="${v}" ${c.type === v ? "selected" : ""}>${t}</option>`).join("")}</select>`;
  if (c.type === "time") h += `<input type="number" step="0.1" min="0.1" data-sp="${path}.sec" data-num value="${c.sec ?? ""}" placeholder="초"> 초`;
  else if (c.type === "cmp") h += `<select data-sp="${path}.dev">${spOpts("input_registers", c.dev)}</select><select data-sp="${path}.op">${["=", "<>", ">", ">=", "<", "<="].map((o) => `<option ${c.op === o ? "selected" : ""}>${esc(o)}</option>`).join("")}</select><input type="number" data-sp="${path}.value" data-num value="${c.value ?? ""}" placeholder="값">`;
  else h += `<select data-sp="${path}.dev">${spOpts("inputs", c.dev)}</select>`;
  return h + "</span>";
}
function spFill(sp) {                                        // 빠진 칸을 채운다(저장해 둔 예전 설계 · AI가 낸 설계)
  const fix = (st) => { st.outs ||= []; st.sets ||= []; st.sort ||= []; st.until ||= { type: "on", dev: "" }; };
  sp.always_on ||= []; sp.rules ||= []; sp.lines ||= []; (sp.steps ||= []).forEach(fix);
  for (const ln of sp.lines) { ln.steps ||= []; ln.steps.forEach(fix); if (ln.repeat == null) ln.repeat = true; }
  return sp;
}
/* 끊김 점검(파이썬 flowrules — 사용자: "공정상 필요해서 멈추거나 병목으로 자동으로 멈추는 것 외에 이유 없이 멈춰 가만히 있게 하지 말라"):
   연속 투입이 꺼짐 · 흐르기만 하는 컨베이어가 단계에서만 켜짐 · 부품 하나만 따라가는 긴 줄 → 설계 칸 아래 상자 + [끊김 없이 돌게 고치기](AI 없이) / 긴 줄은 AI에게. */
function scContPaint(c) {
  const box = $("#scCont"); if (!box) return;
  const iss = c?.issues || [];
  box.hidden = !iss.length;
  if (!iss.length) return;
  const long = iss.some((i) => i.kind === "long");
  box.innerHTML = `<b>⚠ 공장이 이유 없이 서는 곳 ${iss.length}가지</b> <span class="sp-hint">— 서도 되는 것은 설비에서 일할 때·다음 자리가 찼을 때(병목)뿐입니다</span>`
    + `<ul>${iss.map((i) => `<li>${esc(i.text)}</li>`).join("")}</ul>`
    + `<div class="cont-acts">${c.can_fix ? `<button class="btn small primary" data-contfix>끊김 없이 돌게 고치기</button><span class="sp-hint">연속 투입 켜기 · 흐르기만 하는 컨베이어는 늘 돌게 (AI 없이)</span>` : ""}`
    + (iss.some((i) => ["station", "belt", "blind", "carrier"].includes(i.kind)) ? `<button class="btn small primary" data-contstation>설비 목적대로 맞추기</button>` : "")
    + (long ? `<button class="btn small" data-contai>긴 줄을 AI에게 나누게</button>` : "") + `</div>`;
}
document.addEventListener("click", async (e) => {
  if (e.target.closest("#scCont [data-contfix]")) {
    const r = await api("scene_spec_continuous", SC.path, SC.spec);
    if (!r?.ok) { toast(r?.error || "고치지 못했습니다", true); return; }
    SC.specBefore = JSON.parse(JSON.stringify(SC.spec)); SC.spec = r.spec; $("#scFixUndo").hidden = false;
    scRenderSpec(); toast((r.did || []).join(" · ") || "고칠 것이 없었습니다", false, 5000);
  } else if (e.target.closest("#scCont [data-contstation]")) {
    const r = await api("scene_spec_station", SC.path, SC.spec, null);
    if (!r?.ok) { toast(r?.error || "바꾸지 못했습니다", true); return; }
    SC.specBefore = JSON.parse(JSON.stringify(SC.spec)); SC.spec = r.spec; $("#scFixUndo").hidden = false;
    scRenderSpec(); toast((r.did || []).join(" · ") || "바꿀 것이 없었습니다", false, 8000);
  } else if (e.target.closest("#scCont [data-contai]")) {
    $("#scFix").value = "한 줄이 부품을 하나씩만 따라가는 긴 줄을 설비·구역마다 모듈로 나눠서 여러 부품이 동시에 흐르게 해 줘. 모듈끼리는 다음 모듈이 비면 넘기고, 서는 곳은 설비에서 일할 때와 다음 자리가 찼을 때뿐이게.";
    $("#scFixBtn").click();
  }
});
/* 지금 설계(AI가 고친 것 포함)를 배치도에 줄마다 색 선으로 — 주황 선(자동으로 잡은 흐름)은 그 밑에 흐리게. 설계가 바뀔 때마다 0.4초 뒤 한 번. */
function scDesignFlow() {
  clearTimeout(SC.flowT);
  SC.flowT = setTimeout(async () => {
    const path = SC.path, spec = SC.spec; if (!path || !spec) return;
    let r = null; try { r = await window.pywebview.api.scene_spec_flow(path, spec); } catch (e) { /* 예전 판의 파이썬 */ }
    if (path !== SC.path || spec !== SC.spec) return;
    if (r?.cont) scContPaint(r.cont);                          // 끊김 점검은 설계 검사에 걸려도 보인다
    if (!r?.ok) return;                                        // 설계 검사에 걸리면(빈 칸 등) 예전 선을 그대로 둔다
    const lines = r.lines;
    SCMAP.setFlow(lines);
    SCMAP.svg?.classList.toggle("has-flow", !!lines?.length);
  }, 400);
}
function scRenderSpec() {
  const sp = SC.spec, box = $("#scSpec");
  if (!sp || !SC.tags) { box.innerHTML = ""; return; }
  scDesignFlow();
  spFill(sp);
  const chk = (key, label, title = "") => `<label title="${title}"><input type="checkbox" data-sp="${key}" data-bool ${sp[key] ? "checked" : ""}> ${label}</label>`;
  const hasAnalog = (SC.tags.holding_registers || []).length > 0;
  box.innerHTML = `
    <div class="sp-row"><label>시작 버튼 <select data-sp="start_btn">${spOpts("inputs", sp.start_btn, "없음")}</select></label>${chk("auto_start", "시작 버튼 없이 바로 운전")}
      <label>정지 버튼 <select data-sp="stop_btn">${spOpts("inputs", sp.stop_btn, "없음")}</select></label>${chk("stop_nc", "정지 버튼은 평소 ON (B접점)", "Factory IO의 정지 버튼은 보통 평소에 켜져 있다가 누르면 꺼집니다")}</div>
    <div class="sp-row"><label title="부품이 도착하면 한 사이클이 시작되는 센서 — 비우면 운전하자마자 1단계">시작 지점 <select data-sp="start">${spOpts("inputs", sp.start, "없음 (바로 1단계)")}</select></label>
      <label title="공정이 끝났다고 볼 센서 — 켜질 때마다 완료 횟수(D210)를 셉니다">끝 지점 <select data-sp="end">${spOpts("inputs", sp.end, "없음")}</select></label>${chk("repeat", "마지막 단계 뒤 처음으로 되풀이")}</div>
    ${spAlways()}
    ${(sp.rules ||= []).map((r, j) => `<div class="sp-row sort"><label title="운전 중 어느 단계에서나 이 조건이 맞으면 켠다 — 분기점의 분류기, 병렬로 도는 줄의 설비">늘 보는 분류 ${j + 1}</label>${spCond(`rules.${j}.when`, false)} → 켤 설비 ${spChips(`rules.${j}.outs`)}<span class="grow"></span><button class="sp-mini" data-spdel="rules.${j}">×</button></div>`).join("")}
    <div class="sp-row"><button class="sp-mini" data-spnew="rule" title="단계와 상관없이, 운전 중 조건이 맞을 때마다 켤 설비 — 분기점에서 한쪽으로 보내는 분류기 같은 것">＋ 늘 보는 분류 기준</button><span class="sp-hint">분기점처럼 순서와 상관없이 "이 조건이면 이쪽으로"를 정할 때.</span></div>
    <div class="sp-steps-head"><b>${(sp.lines || []).length ? "본 흐름 — " : ""}단계 ${sp.steps.length}개</b><span class="sp-hint">위에서 아래로 한 번에 하나씩. 번호나 설비 이름을 누르면 배치도와 화면이 그 자리로 갑니다.</span></div>
    ${spStepsHTML("")}
    <div class="sp-row"><button class="sp-mini" data-spnew="step" data-base="">＋ 단계 추가</button><span class="sp-hint">한 설비를 여러 단계에서 켜도 됩니다.</span></div>
    ${(sp.lines ||= []).map((ln, n) => `<details class="sp-line" data-line="${n}" ${SC.lineOpen?.has(n) ? "open" : ""}>
      <summary><i class="aw-key fd"></i><b>병렬 줄 ${n + 1}</b> ${esc(ln.name || "")} <span class="sp-hint">— 단계 ${(ln.steps || []).length}개 · 본 흐름과 따로, 동시에 돕니다${ln.start ? ` · 시작 ${esc(ln.start)}` : ""}${ln.end ? ` · 끝 ${esc(ln.end)}` : ""}</span></summary>
      <div class="sp-row"><label>이름 <input type="text" class="nm" data-sp="lines.${n}.name" value="${esc(ln.name || "")}" placeholder="예: 팔레트 공급"></label>
        <label title="이 줄에 부품이 도착하면 이 줄의 한 사이클이 시작되는 센서 — 비우면 운전하자마자 1단계">시작 지점 <select data-sp="lines.${n}.start">${spOpts("inputs", ln.start, "없음 (바로 1단계)")}</select></label>
        <label title="이 줄이 끝났다고 볼 센서 — 켜질 때마다 이 줄의 완료 횟수를 셉니다">끝 지점 <select data-sp="lines.${n}.end">${spOpts("inputs", ln.end, "없음")}</select></label>
        <label><input type="checkbox" data-sp="lines.${n}.repeat" data-bool ${ln.repeat !== false ? "checked" : ""}> 마지막 단계 뒤 처음으로 되풀이</label><span class="grow"></span>
        <button class="sp-mini" data-spdel="lines.${n}" title="이 병렬 줄을 지운다(그 줄의 단계도)">줄 지우기 ×</button></div>
      ${spStepsHTML(`lines.${n}`)}
      <div class="sp-row"><button class="sp-mini" data-spnew="step" data-base="lines.${n}">＋ 단계 추가</button></div>
    </details>`).join("")}
    <div class="sp-row"><button class="sp-mini" data-spnew="line" title="본 흐름과 따로, 제 단계 번호로 동시에 도는 줄 — Emitter가 여럿인 공장">＋ 병렬 줄 추가</button><span class="sp-hint">다른 Emitter에서 오는 줄처럼 본 흐름과 동시에 따로 도는 순서.</span></div>`;
}
/* 한 줄의 단계 카드들 — base = "" (본 흐름) 또는 "lines.N" (병렬 줄). 칸의 경로는 `${base}.steps.k…` */
function spStepsOf(base) { return base ? ((spGet(base).steps ||= [])) : SC.spec.steps; }
function spStepsHTML(base) {
  const sp = SC.spec, list = spStepsOf(base), pre = base ? `${base}.steps` : "steps", hasAnalog = (SC.tags.holding_registers || []).length > 0;
  return list.map((st, k) => `<div class="sp-step${SC.stepCur === `${base}:${k}` ? " cur" : ""}">
      <div class="sp-row"><button class="n" data-spgostep="${k}" data-base="${base}" title="배치도와 Factory IO 화면을 이 단계의 자리로">${k + 1}</button><input type="text" class="nm" data-sp="${pre}.${k}.name" value="${esc(st.name || "")}" placeholder="단계 이름 (예: 이송)"><span class="grow"></span>
        ${hasAnalog && !(st.sets || []).length ? `<button class="sp-mini" data-spnew="set" data-k="${k}" data-base="${base}" title="이 단계에서 아날로그 출력에 값을 넣는다">＋ 아날로그</button>` : ""}
        <button class="sp-mini" data-spnew="sort" data-k="${k}" data-base="${base}" title="이 단계에서 조건에 따라 다른 설비를 켠다">＋ 분류 기준</button><button class="sp-mini" data-spmove="${k}" data-base="${base}" data-d="-1" ${k ? "" : "disabled"}>↑</button><button class="sp-mini" data-spmove="${k}" data-base="${base}" data-d="1" ${k < list.length - 1 ? "" : "disabled"}>↓</button><button class="sp-mini" data-spdel="${pre}.${k}" ${list.length > 1 ? "" : "disabled"} title="이 단계 지우기">×</button></div>
      <div class="sp-row"><label title="이 단계 동안 켤 설비 — 양방향 컨베이어는 + / − 태그 가운데 가는 방향">켤 설비</label>${spChips(`${pre}.${k}.outs`)}</div>
      ${hasAnalog && (st.sets || []).length ? `<div class="sp-row"><label>아날로그 출력</label>${(st.sets || []).map((x, j) => `<span class="sp-cond"><select data-sp="${pre}.${k}.sets.${j}.dev">${spOpts("holding_registers", x.dev)}</select>=<input type="number" data-sp="${pre}.${k}.sets.${j}.value" data-num value="${x.value ?? ""}"><button class="sp-mini" data-spdel="${pre}.${k}.sets.${j}">×</button></span>`).join(" ")}<button class="sp-mini" data-spnew="set" data-k="${k}" data-base="${base}">＋ 값</button></div>` : ""}
      <div class="sp-row"><label title="이 조건이 되면 다음 단계로 넘어간다">다음 단계로</label>${spCond(`${pre}.${k}.until`, true)}</div>
      ${(st.sort || []).map((r, j) => `<div class="sp-row sort"><label>분류 ${j + 1}</label>${spCond(`${pre}.${k}.sort.${j}.when`, false)} → 켤 설비 ${spChips(`${pre}.${k}.sort.${j}.outs`)}<span class="grow"></span><button class="sp-mini" data-spdel="${pre}.${k}.sort.${j}">×</button></div>`).join("")}
    </div>`).join("");
}
function spStructural(fn) { fn(); scRenderSpec(); }
$("#scSpec").addEventListener("change", (e) => {
  const el = e.target;
  if (el.dataset.spadd) { if (el.value) spStructural(() => { const l = spGet(el.dataset.spadd); if (!l.includes(el.value)) l.push(el.value); }); return; }
  if (!el.dataset.sp) return;
  const v = "bool" in el.dataset ? el.checked : "num" in el.dataset ? (el.value === "" ? "" : +el.value) : el.value;
  spSet(el.dataset.sp, v);
  if (el.dataset.sp === "start" || el.dataset.sp === "end") scMarkPicks();
  if (el.dataset.sp.endsWith(".type")) spStructural(() => {});            // 조건 종류가 바뀌면 칸이 바뀐다
});
$("#scSpec").addEventListener("input", (e) => { const el = e.target; if (el.dataset.sp && el.type === "text") spSet(el.dataset.sp, el.value); });
$("#scSpec").addEventListener("toggle", (e) => {
  if (e.target.classList?.contains("sp-always")) SC.alwaysOpen = e.target.open;
  if (e.target.classList?.contains("sp-line")) { const n = +e.target.dataset.line; (SC.lineOpen ||= new Set())[e.target.open ? "add" : "delete"](n); }
}, true);
$("#scSpec").addEventListener("click", (e) => {
  const go = e.target.closest("[data-spgo]");
  if (go) { if (!scGoDev(go.dataset.spgo)) toast("이 설비의 자리를 배치도에서 찾지 못했습니다", true); return; }
  const gs = e.target.closest("[data-spgostep]");
  if (gs) {                                                  // 단계의 자리 = 넘어가는 조건의 센서, 없으면 켜는 첫 설비
    const k = +gs.dataset.spgostep, base = gs.dataset.base || "", st = spStepsOf(base)[k];
    SC.stepCur = `${base}:${k}`; $$("#scSpec .sp-step").forEach((el) => el.classList.remove("cur")); gs.closest(".sp-step")?.classList.add("cur");
    if (!([st.until?.dev, ...(st.outs || [])].some((d) => scGoDev(d)))) toast("이 단계의 설비 자리를 배치도에서 찾지 못했습니다", true);
    return;
  }
  const b = e.target.closest("button"); if (!b) return;
  e.preventDefault();
  if (b.dataset.sprm) spStructural(() => { const ks = b.dataset.sprm.split("."), i = +ks.pop(); spGet(ks.join(".")).splice(i, 1); });
  else if (b.dataset.spdel) spStructural(() => { const ks = b.dataset.spdel.split("."), i = +ks.pop(); spGet(ks.join(".")).splice(i, 1); });
  else if (b.dataset.spmove) spStructural(() => { const k = +b.dataset.spmove, d = +b.dataset.d, a = spStepsOf(b.dataset.base || ""); [a[k], a[k + d]] = [a[k + d], a[k]]; });
  else if (b.dataset.spnew === "step") spStructural(() => spStepsOf(b.dataset.base || "").push({ name: "", outs: [], sets: [], until: { type: "on", dev: "" }, sort: [] }));
  else if (b.dataset.spnew === "line") spStructural(() => { (SC.spec.lines ||= []).push({ name: "", start: "", end: "", repeat: true, steps: [{ name: "", outs: [], sets: [], until: { type: "on", dev: "" }, sort: [] }] }); (SC.lineOpen ||= new Set()).add(SC.spec.lines.length - 1); });
  else if (b.dataset.spnew === "rule") spStructural(() => (SC.spec.rules ||= []).push({ when: { type: "on", dev: "" }, outs: [] }));
  else if (b.dataset.spnew === "sort") spStructural(() => (spStepsOf(b.dataset.base || "")[+b.dataset.k].sort ||= []).push({ when: { type: "on", dev: "" }, outs: [] }));
  else if (b.dataset.spnew === "set") spStructural(() => (spStepsOf(b.dataset.base || "")[+b.dataset.k].sets ||= []).push({ dev: "", value: 0 }));
});
const spFilled = () => !!SC.spec?.steps?.some((s) => (s.outs || []).length || s.until?.dev || s.until?.sec);
$("#scList").addEventListener("change", async (e) => scShowScene(await api("scene_info", e.target.value, true)));
$("#scPick").addEventListener("click", async () => scShowScene(await api("scene_pick")));
/* AI가 묻는 것(파이썬 flowauto._questions): 답 하나로 그 설비를 채울 수 있는 질문들 → 답을 '추가 설명'에 "답: 질문 → 답" 줄로 붙여 다시 채우게 한다.
   사용자: (실제 AI의 '채우지 못한 것'을 보고) "이젠 이런다" — 글로만 나오면 답할 길이 없다. [기본값으로 알아서]는 AI가 권한 값·합리적인 기본값으로 정하게 한다(정한 값은 알려 준다). */
function scQuestionsHTML(ai) {
  const qs = ai?.questions || [];
  if (!qs.length) return "";
  return `<div class="sc-ask"><h5>AI가 임의로 정한 것 ${qs.length}가지 <span class="sp-hint">— 일단 이 값으로 처음부터 끝까지 돌아가게 짰습니다. <b>지금 답하지 않아도 됩니다</b>: 프로젝트로 열어 돌려 본 뒤 해설 패널의 [분류·설정 정하기]에서 바꿉니다. 질문이나 [📍 어디?]를 누르면 그 설비로 갑니다</span></h5>`
    + qs.map((q, i) => { const w = scQWhere(q); return `<div class="sc-q" data-q="${i}"><label ${w.parts.length ? `data-qshow title="누르면 배치도에 이 질문의 설비 ${w.parts.length}개를 표시하고 그리로 간다"` : ""}>${esc(q.q)}</label>${scQInput(q)}
        <div class="sc-qwhere">${w.parts.length ? `<button class="btn small" data-qshow title="배치도에 이 질문의 설비를 모두 표시하고 첫 설비로 간다">📍 어디?</button>` : `<span class="sp-hint">배치도에서 짚을 설비를 찾지 못했습니다</span>`}
          ${w.lines.map((l) => `<span class="sc-qline">${esc(l)}</span>`).join("")}
          ${w.chips.map((c) => `<button class="aw-chip" data-gopart="${c.part}" title="${esc(c.title)} — 누르면 배치도와 화면이 이 설비로">${esc(c.text)}</button>`).join("")}</div>
        ${q.hint ? `<span class="sp-hint">${esc(q.hint)}</span>` : ""}</div>`; }).join("")
    + `<div class="sc-res-acts"><button class="btn small" data-qsend title="값을 바꾼 것만 '추가 설명'에 붙여 AI가 설계를 그 값으로 다시 채운다">바꾼 값으로 지금 다시 채우기</button>
      <span class="sp-hint">칸의 값은 AI가 정해 설계에 넣은 값입니다. 그대로 두면 그 값으로 돕니다.</span></div></div>`;
}
function scQInput(q) {                                       // 답 칸(공정 설계 창·해설 패널 같이 쓴다) — 처음 값 = AI가 정한 값
  const d = q.default || "";
  return q.kind === "choice" ? `<select data-qa data-was="${esc(d)}">${q.choices.includes(d) ? "" : `<option value="">${esc(d || "— 고르기 —")}</option>`}${q.choices.map((c) => `<option ${c === d ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>`
    : `<input data-qa data-was="${esc(d)}" type="${q.kind === "number" ? "number" : "text"}" value="${esc(d)}" placeholder="${q.kind === "number" ? "값" : "답"}">`;
}
/* 질문 하나가 말하는 곳(사용자: "질문이 어디의 어떤 설비와 흐름을 두고 이야기하는 건지 직관적으로 … 해당 질문을 누르거나 별도의 버튼을"):
   q.devs(장치) → 그 설비, q.areas(구역 이름) → 그 구역의 설비들 → {parts(배치도에 표시할 설비 번호), chips(누르면 그 설비로), lines(어느 줄: 본 흐름·시작 N·분기 N)} */
function scLineOf(i) {
  const R = SC.route, P = SC.layout?.parts; if (!R || !P?.[i]) return "";
  const lines = [["본 흐름", R.parts || []], ...(R.feeders || []).map((f, n) => [`시작 ${n + 2}`, [f.emitter, ...(f.parts || [])]]), ...(R.branches || []).map((b, n) => [`분기 ${n + 1}`, b.parts || []])];
  for (const [name, ps] of lines) if (ps.includes(i)) return name;
  const h = (R.handlersAll || R.handlers || []).find((x) => x.part === i); if (h?.line) return h.line;
  let best = "", bd = 1.6;                                   // 센서·줄 곁의 설비: 1.6 m 안에서 가장 가까운 줄의 설비
  for (const [name, ps] of lines) for (const k of ps) { const q = P[k]; if (!q) continue; const d = Math.hypot(q.x - P[i].x, q.z - P[i].z) - (q.len || 0) / 2; if (d < bd) { bd = d; best = name; } }
  return best;
}
function scQWhere(q) {
  const P = SC.layout?.parts || [], parts = [], chips = [], lines = [];
  const add = (i) => { if (!parts.includes(i)) parts.push(i); const l = scLineOf(i); if (l && !lines.includes(l)) lines.push(l); };
  for (const d of q.devs || []) {
    const p = SCMAP.partOf(d); if (!p) continue;
    add(p.i); chips.push({ part: p.i, text: `${d} ${spName(d).slice(0, 24)}`, title: `${d} ${spName(d)}` });
  }
  for (const a of q.areas || []) {
    const ps = P.filter((p) => p.tags.some((t) => (t.name || "").split(" | ")[0].trim() === a));
    if (!ps.length) continue;
    if (ps.some((p) => parts.includes(p.i))) continue;         // 그 구역의 장치를 이미 짚었으면 구역 전체를 또 표시하지 않는다
    ps.forEach((p) => add(p.i));
    chips.push({ part: ps[0].i, text: `구역 ${a}` + (ps.length > 1 ? ` (설비 ${ps.length})` : ""), title: `구역 ${a}` });
  }
  return { parts, chips: chips.slice(0, 14), lines };
}
function scQShow(el) {                                       // 그 질문의 설비를 배치도에 모두 표시(자주색 고리 + 질문 번호)하고 첫 설비로 — 확대는 그대로
  const n = +el.dataset.q, q = SC.lastAi?.questions?.[n]; if (!q) return;
  const w = scQWhere(q); if (!w.parts.length) return;
  $$("#scResult .sc-q.cur").forEach((x) => x.classList.remove("cur")); el.classList.add("cur");
  SCMAP.setFocus(w.parts, `Q${n + 1}`);
  scSelectPart(w.parts[0], { center: true, filter: false });
  const box = SCMAP.svg.getBoundingClientRect(), out = w.parts.filter((i) => { const c = $(`.part[data-part="${i}"]`, SCMAP.svg)?.getBoundingClientRect(); return c && (c.right < box.left || c.left > box.right || c.bottom < box.top || c.top > box.bottom); }).length;
  toast(`질문 ${n + 1}: 배치도에 설비 ${w.parts.length}개를 표시했습니다` + (w.lines.length ? ` — ${w.lines.join(" · ")}` : "") + (out ? ` (${out}개는 지금 보이는 범위 밖 — 이름을 누르면 그리로 갑니다)` : ""), false, 6000);
}
function scAnswer() {                                        // 값을 바꾼 것만 "답: 질문 → 값" 줄로 '추가 설명'에 붙여 다시 채운다
  const qs = SC.lastAi?.questions || [], goal = $("#scGoal"), add = [];
  $$("#scResult .sc-q").forEach((el) => { const a = $("[data-qa]", el), v = a.value.trim(), q = qs[+el.dataset.q]; if (v && q && v !== a.dataset.was) add.push(`답: ${q.q} → ${v}`); });
  if (!add.length) { toast("바꾼 값이 없습니다 — 그대로 두면 AI가 정한 값으로 돕니다", true); return; }
  goal.value = (goal.value.trim() ? goal.value.trim() + "\n" : "") + add.join("\n"); syncClear(goal);
  scGenerate("ai");
}
/* AI가 쓴 글("설비 이름: 한 일. 또 한 일." 줄들)을 설비별 카드로(사용자: 여덟 줄이 한 덩어리로 붙은 화면 — "이 부분도 너무 가독성 떨어지니까"):
   줄마다 [제목 = 설비 이름 칩(구역 이름이면 누를 수 있다)] + [문장마다 한 줄, 장치 이름(D24·Y43)은 누르는 칩]. 제목이 없는 줄은 글만. */
function scAiItems(text) {
  return String(text || "").split(/\n+/).map((ln) => ln.replace(/^\s*[-•·*]\s*/, "").trim()).filter(Boolean).map((ln) => {
    const k = ln.search(/[:：]\s/);
    return k > 0 && k <= 70 ? { head: ln.slice(0, k).trim(), body: ln.slice(k + 1).trim() } : { head: "", body: ln };
  });
}
function scAreaParts(name) { return (SC.layout?.parts || []).filter((q) => q.tags.some((t) => (t.name || "").split(" | ")[0].trim() === name)); }
function scAiListHTML(text, cls) {
  const areas = [...new Set((SC.layout?.parts || []).flatMap((q) => q.tags.map((t) => (t.name || "").includes(" | ") ? t.name.split(" | ")[0].trim() : "")))].filter(Boolean).sort((a, b) => b.length - a.length);
  const areaOf = (piece) => areas.find((a) => piece === a || new RegExp(`(^|[^A-Za-z0-9])${a.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}([^A-Za-z0-9]|$)`).test(piece));
  const headHTML = (h) => h.split(/\s*\/\s*|,\s+|\s*·\s*|(?<=[가-힣A-Za-z0-9])와\s+|(?<=[가-힣A-Za-z0-9])과\s+/).filter(Boolean).map((piece) => {
    const a = areaOf(piece), ps = a ? scAreaParts(a) : [];
    return ps.length ? `<button class="aw-chip ai-go" data-gopart="${ps[0].i}" data-aiarea="${esc(a)}" title="구역 ${esc(a)} (설비 ${ps.length}개) — 누르면 배치도와 화면이 그리로">${esc(piece)}</button>` : `<span class="ai-name">${esc(piece)}</span>`;
  }).join("");
  const bodyHTML = (b) => b.split(/(?<=[다요음임]\.)\s+/).filter(Boolean).map((sent) => `<li>${esc(sent).replace(/(^|[^A-Za-z0-9])([XYD][0-9A-F]{1,4})(?![A-Za-z0-9])/g, (m, pre, d) => { const q = SCMAP.partOf(d); return q ? `${pre}<button class="aw-chip ai-dev" data-gopart="${q.i}" title="${esc(d)} ${esc(spName(d))} — 누르면 배치도와 화면이 이 설비로">${d}</button>` : m; })
      .replace(/(\d+(?:\.\d+)?초)/g, "<b>$1</b>")}</li>`).join("");
  return `<div class="ai-list ${cls}">` + scAiItems(text).map((it) => `<div class="ai-item">${it.head ? `<div class="ai-head">${headHTML(it.head)}</div>` : ""}<ul class="ai-body">${bodyHTML(it.body)}</ul></div>`).join("") + `</div>`;
}
/* ---- 결과를 사람이 읽게(사용자: "잘된다는 건지 안 된다는 건지 알 수가 없네 … 단계표나 이미지, 흐름도 등을 활용해서 최대한 직관적으로") ----
   scVerdictHTML = 판정 카드: 움직이는 줄 · 멈출 수 있는 곳 · 움직이지 않는 설비.  scDoesHTML = 줄마다 흐름도(구역 → 구역) + 단계표.
   '멈출 수 있는 곳'은 앱이 설계와 배치만 보고 아는 것 하나뿐이다: **기다리는 센서가 달린 설비에 액추에이터가 있는데 래더가 그 가운데 아무것도 안 켠다**(예: 리프트의 위치 센서를 기다리는데 리프트를 안 움직임).
   실제로 끝까지 가는지는 돌려 봐야 안다 — 카드에 그렇게 적는다. */
function scArea(dev) { return (spName(dev) || dev).split(" | ")[0].trim(); }
function scTagShort(dev) { const n = spName(dev) || ""; return n.includes(" | ") ? n.split(" | ").slice(1).join(" | ") : n; }
function scSpecLines(spec) { return [{ name: "본 흐름", start: spec.start, end: spec.end, repeat: spec.repeat, steps: spec.steps || [] }, ...(spec.lines || []).map((l, n) => ({ ...l, name: l.name || `병렬 줄 ${n + 1}`, steps: l.steps || [] }))]; }
function scSpecUsed(spec) {
  const u = new Set(spec.always_on || []);
  const eat = (st) => { (st.outs || []).forEach((d) => u.add(d)); (st.sets || []).forEach((x) => u.add(x.dev)); (st.sort || []).forEach((x) => (x.outs || []).forEach((d) => u.add(d))); };
  scSpecLines(spec).forEach((l) => l.steps.forEach(eat)); (spec.rules || []).forEach((r) => (r.outs || []).forEach((d) => u.add(d)));
  return u;
}
function scStalls(spec) {                                    // [{line, k(1부터), dev, part, idle[장치]}]
  const used = scSpecUsed(spec), out = [];
  scSpecLines(spec).forEach((l, n) => l.steps.forEach((st, k) => {
    const d = st.until?.dev, q = d && (st.until.type === "on" || st.until.type === "off") ? SCMAP.partOf(d) : null; if (!q) return;
    const acts = q.tags.filter((t) => (t.table === "outputs" || t.table === "holding_registers") && t.device).map((t) => t.device);
    if (acts.length && !acts.some((a) => used.has(a))) out.push({ line: l.name, n, k: k + 1, dev: d, part: q.i, idle: acts });
  }));
  return out;
}
function scUntilText(u) {
  if (!u?.type) return "조건 없음";
  if (u.type === "time") return `${u.sec}초 뒤`;
  if (u.type === "cmp") return `${u.dev} ${scTagShort(u.dev)} ${u.op} ${u.value}`;
  return `${scArea(u.dev)} · ${scTagShort(u.dev) || u.dev} ${u.type === "on" ? "켜지면" : "꺼지면"}`;
}
function scGoChip(dev, text, cls = "") { const q = SCMAP.partOf(dev); return `<button class="aw-chip ${cls}" ${q ? `data-gopart="${q.i}"` : "disabled"} title="${esc(dev)} ${esc(spName(dev))}${q ? " — 누르면 배치도와 화면이 이 설비로" : ""}">${esc(text)}</button>`; }
function scVerdictHTML(p, c) {
  const spec = SC.spec, lines = scSpecLines(spec).filter((l) => l.steps.length), stalls = scStalls(spec), idle = (c.silent || []).length;
  const areas = new Set((c.silent || []).map(scArea));
  const row = (cls, icon, head, body) => `<div class="vd-row ${cls}"><span class="vd-ic">${icon}</span><div><b>${head}</b>${body ? `<div class="vd-body">${body}</div>` : ""}</div></div>`;
  const overall = c.errors.length ? ["bad", "래더에 고쳐야 할 것이 있습니다"] : p.ai_failed ? ["bad", "AI가 설계를 채우지 못했습니다 — 아래는 AI 없이 만든 기본 래더입니다(컨베이어만 움직이고 가공기·집게·분류는 없습니다)"] : stalls.length ? ["warn", `돌아가지만 ${stalls.length}군데에서 멈출 수 있습니다`] : ["ok", "설계대로 도는 래더입니다"];
  return `<div class="sc-verdict ${overall[0]}"><div class="vd-head">${overall[1]} <span class="sp-hint">— 앱이 설계와 배치를 보고 미리 판단한 것입니다. 부품이 실제로 끝까지 가는지는 Factory IO에서 돌려 봐야 압니다([프로젝트로 열기] → 실행, 안 맞으면 [설계 고치기]).</span></div>`
    + row("ok", "✔", `순서대로 움직이는 줄 ${lines.length}개`, lines.map((l) => `<div>${esc(l.name)} — <b>${l.steps.length}단계</b>: ${l.start ? scGoChip(l.start, scArea(l.start)) : "?"} → ${l.end ? scGoChip(l.end, scArea(l.end)) : "?"}${l.repeat === false ? "" : " · 되풀이"}</div>`).join("")
        + `<div class="sp-hint">늘 켜 두는 설비 ${(spec.always_on || []).length}개${(spec.rules || []).length ? ` · 늘 보는 분류 ${(spec.rules || []).length}개` : ""}</div>`)
    + (stalls.length ? row("warn", "⚠", `멈출 수 있는 곳 ${stalls.length}군데`, stalls.map((x) => `<div>${esc(x.line)} <b>${x.k}단계</b>가 ${scGoChip(x.dev, `${scArea(x.dev)} · ${scTagShort(x.dev)}`)}를 기다리는데, 그 설비(${x.idle.map((a) => esc(`${a} ${scTagShort(a)}`)).join(", ")})를 래더가 움직이지 않습니다 <button class="btn small" data-vdstep="${x.n}.${x.k}">단계표에서 보기</button></div>`).join("")
        + `<div class="sp-hint">그 설비를 움직이는 단계를 설계에 넣거나, 아래 질문에 답해 AI가 채우게 하세요.</div>`) : row("ok", "✔", "기다리는 센서의 설비를 안 움직여서 멈추는 곳은 찾지 못했습니다", ""))
    + (idle ? row("idle", "○", `움직이지 않는 설비 ${idle}개 (구역 ${areas.size}곳)`, `<div class="sp-hint">이 설비들이 꼭 있어야 부품이 지나가는 것은 아닙니다(뚜껑 조립·불량 분류·창고 저장 같은 일을 안 할 뿐). 아래 '움직이지 않는 설비'에서 구역별로 봅니다.</div>`) : row("ok", "✔", "장면의 모든 액추에이터를 씁니다", ""))
    + `</div>`;
}
function scDoesHTML(spec, text) {
  const stalls = scStalls(spec), bad = new Set(stalls.map((x) => `${x.n}.${x.k}`));
  const lines = scSpecLines(spec).filter((l) => l.steps.length || l.start);
  const flow = (l) => { const seq = []; const push = (d) => { if (!d) return; const a = scArea(d); if (seq.length && seq[seq.length - 1].a === a) return; seq.push({ a, d }); };
    push(l.start); l.steps.forEach((st) => push(st.until?.dev && st.until.type !== "cmp" ? st.until.dev : null)); push(l.end);
    return seq.map((x, i) => (i ? `<span class="fl-arrow">→</span>` : "") + scGoChip(x.d, x.a, i === 0 ? "fl-start" : i === seq.length - 1 ? "fl-end" : "")).join(""); };
  const outs = (st) => [...(st.outs || []).map((d) => scGoChip(d, `${scArea(d)} · ${scTagShort(d)}`)), ...(st.sets || []).map((x) => scGoChip(x.dev, `${scArea(x.dev)} = ${x.value}`)),
    ...(st.sort || []).map((x) => `<span class="sp-hint">(${esc(scUntilText(x.when))}: ${(x.outs || []).map((d) => esc(scTagShort(d) || d)).join(", ")})</span>`)].join(" ") || `<span class="sp-hint">아무것도 켜지 않고 기다림</span>`;
  const table = (l, n) => `<table class="sc-steps"><thead><tr><th>단계</th><th>이 단계에서 켜는 설비</th><th>다음 단계로 넘어가는 때</th></tr></thead><tbody>`
    + `<tr class="st-wait"><td>대기</td><td><span class="sp-hint">부품을 기다림</span></td><td>${l.start ? scGoChip(l.start, scUntilText({ type: "on", dev: l.start })) : "시작 지점 없음"}</td></tr>`
    + l.steps.map((st, k) => `<tr data-strow="${n}.${k + 1}" class="${bad.has(`${n}.${k + 1}`) ? "st-bad" : ""}"><td><b>${k + 1}</b></td><td>${st.name && !/→/.test(st.name) ? `<div class="st-name">${esc(st.name)}</div>` : ""}${outs(st)}</td>
        <td>${st.until?.dev ? scGoChip(st.until.dev, scUntilText(st.until)) : esc(scUntilText(st.until))}${bad.has(`${n}.${k + 1}`) ? ` <span class="st-warn" title="이 센서가 달린 설비를 래더가 움직이지 않습니다">⚠ 멈출 수 있음</span>` : ""}</td></tr>`).join("")
    + `<tr class="st-wait"><td>끝</td><td colspan="2">${l.end ? `${scGoChip(l.end, `${scArea(l.end)} · ${scTagShort(l.end)}`)}가 켜질 때마다 완료 1개를 셉니다` : "끝 지점 없음"} · ${l.repeat === false ? "한 번만" : "처음으로 돌아가 되풀이"}</td></tr></tbody></table>`;
  const always = new Map(); (spec.always_on || []).forEach((d) => { const a = scArea(d); (always.get(a) || always.set(a, []).get(a)).push(d); });
  const n = scSpecLines(spec);
  return `<details class="sc-unused sc-does" open><summary><b>이 래더가 하는 일</b> <span class="sp-hint">— 줄 ${lines.length}개. 이름을 누르면 배치도와 화면이 그 설비로 갑니다</span></summary>`
    + `<div class="does-run">${spec.auto_start || !spec.start_btn ? "켜면 바로 운전합니다" : `${scGoChip(spec.start_btn, scTagShort(spec.start_btn) || spec.start_btn)}을 누르면 운전`}${spec.stop_btn ? ` · ${scGoChip(spec.stop_btn, scTagShort(spec.stop_btn) || spec.stop_btn)}로 정지` : ""}</div>`
    + lines.map((l) => { const k = n.findIndex((x) => x.name === l.name); return `<div class="does-line"><div class="does-name">${esc(l.name)} <span class="sp-hint">${l.steps.length}단계</span></div><div class="does-flow">${flow(l)}</div>
        <details class="does-steps" data-stline="${k}"><summary>단계표 보기 (${l.steps.length}단계)</summary>${table(l, k)}</details></div>`; }).join("")
    + (always.size ? `<details class="does-steps"><summary>운전 중 늘 켜 두는 설비 ${(spec.always_on || []).length}개 (구역 ${always.size}곳)</summary>${[...always.entries()].map(([a, ds]) => `<div class="un-area"><b>${esc(a)}</b> ${ds.map((d) => scGoChip(d, scTagShort(d) || d)).join(" ")}</div>`).join("")}</details>` : "")
    + ((spec.rules || []).length ? `<details class="does-steps"><summary>단계와 상관없이 늘 보는 분류 ${(spec.rules || []).length}개</summary>${spec.rules.map((r) => `<div class="un-area">${esc(scUntilText(r.when))} → ${(r.outs || []).map((d) => scGoChip(d, `${scArea(d)} · ${scTagShort(d)}`)).join(" ")}</div>`).join("")}</details>` : "")
    + (text ? `<details class="does-steps"><summary>글로 보기 (장치 번호 포함)</summary><div style="white-space:pre-wrap">${esc(text)}</div></details>` : "")
    + `</details>`;
}
function scIdleHTML(silent, names) {                         // 움직이지 않는 설비: 구역별로
  if (!silent?.length) return "";
  const by = new Map(); silent.forEach((d) => { const a = (names[d] || d).split(" | ")[0].trim(); (by.get(a) || by.set(a, []).get(a)).push(d); });
  return `<details class="sc-unused"><summary><b>움직이지 않는 설비 ${silent.length}개</b> <span class="sp-hint">— 구역 ${by.size}곳. 쓰려면 설계의 단계·늘 보는 분류에 넣거나 질문에 답해 AI가 채우게 하세요 (눌러서 보기)</span></summary>`
    + [...by.entries()].sort((a, b) => b[1].length - a[1].length).map(([a, ds]) => `<div class="un-area"><b>${esc(a)}</b> <span class="sp-hint">${ds.length}</span> ${ds.map((d) => scGoChip(d, (names[d] || "").split(" | ").slice(1).join(" | ") || d)).join(" ")}</div>`).join("") + `</details>`;
}
/* 안 쓴 액추에이터: 같은 이유끼리 묶어 접어 둔다(장면이 크면 150줄이 넘는다 — 사용자: "AI로 래더 만들기 했더니 이런 게 잔뜩 뜨는데") */
function scUnusedHTML(unused) {
  const ent = Object.entries(unused || {});
  if (!ent.length) return "";
  const by = new Map();
  for (const [d, r] of ent) { const k = String(r).lastIndexOf(" — "), why = k < 0 ? "" : String(r).slice(k + 3), nm = k < 0 ? String(r) : String(r).slice(0, k); (by.get(why) || by.set(why, []).get(why)).push(`${d} ${nm}`); }
  const groups = [...by.entries()].sort((a, b) => b[1].length - a[1].length);
  return `<details class="sc-unused"><summary><b>쓰지 않은 액추에이터 ${ent.length}개</b> <span class="sp-hint">— ${groups.slice(0, 3).map(([w, l]) => `${esc(w || "이유 없음")} ${l.length}개`).join(" · ")}${groups.length > 3 ? " …" : ""} (눌러서 보기)</span></summary>`
    + groups.map(([w, l]) => `<div class="un-group"><div class="un-why">${esc(w || "이유 없음")} <span class="sp-hint">${l.length}개</span></div><div class="un-list">${l.map((x) => `<span>${esc(x)}</span>`).join("")}</div></div>`).join("") + `</details>`;
}
async function scGenerate(mode) {
  if (!SC.path) { toast("장면 파일을 고르세요", true); return; }
  const b = $(mode === "rule" ? "#scRule" : "#scMake"), label = b.textContent, box = $("#scResult");
  SC.spec.note = $("#scGoal").value;
  const spec = mode === "rule" || spFilled() ? SC.spec : null;             // 설계를 안 채웠으면 AI는 태그 이름과 추가 설명만으로
  $("#scRule").disabled = $("#scMake").disabled = true; b.innerHTML = `<span class="spin"></span> ${mode === "rule" ? "래더를 만드는 중…" : "AI가 래더를 쓰는 중…"}`; $("#scOpen").disabled = true;
  box.hidden = false; box.innerHTML = mode === "rule" ? `<span class="spin"></span> 공정 설계를 검사하고 래더로 만듭니다…`
    : `<span class="spin"></span> ${spec ? "AI가 공정 설계의 빠진 곳(가공기·집게·분류기·푸셔 …)을 채우고, 그 설계로 래더를 만들어 검사합니다" : "AI가 장면의 입출력으로 래더를 쓰고, 시뮬레이터와 .gxw 쓰기 검사를 합니다"}. 큰 장면은 몇 분 걸립니다(줄마다 나눠 묻습니다) — <b id="scWait">0초</b> 지남 <span id="scProg" class="sp-hint"></span>`;
  let r = await api("scene_generate", { path: SC.path, goal: $("#scGoal").value, spec, mode });
  const id = r?.id, t0 = Date.now();
  while (r?.ok && id) {
    r = await window.pywebview.api.scene_generate_poll(id); if (r?.state !== "working") break;
    const sec = Math.round((Date.now() - t0) / 1000), w = $("#scWait"); if (w) w.textContent = sec >= 60 ? `${Math.floor(sec / 60)}분 ${sec % 60}초` : `${sec}초`; if ($("#scProg")) $("#scProg").textContent = r.progress ? `· ${r.progress}` : "";
    await new Promise((res) => setTimeout(res, 700));
  }
  $("#scRule").disabled = $("#scMake").disabled = false; b.textContent = label;
  if (!r?.ok || r.state === "error") { box.innerHTML = `<div class="bad">${esc(r?.error || "만들지 못했습니다")}</div>`; box.scrollIntoView({ block: "nearest" }); return; }
  const p = r.plan, c = p.check; SC.job = id; SC.lastAi = p.ai || null; SCMAP.setFocus([]);
  if (p.design) {                                            // AI가 채운 설계 — 화면의 설계도 그것으로(저장도 파이썬이 했다). 배치도에서 고친 방향 같은 것은 그대로
    const ui = SC.spec?.ui; SC.specBefore = JSON.parse(JSON.stringify(SC.spec)); SC.spec = spFill(p.design); SC.spec.ui = { ...(ui || {}), ...(p.design.ui || {}) };
    scRenderSpec(); scMarkPicks(); $("#scFixUndo").hidden = false; if (SC.route) scRenderFlow(false);
  }
  const how = p.ai_failed ? "AI 채우기 실패 — 공정 설계 그대로 만든 기본 래더" : p.ai?.failed?.length ? `AI가 설계를 채우고(${p.ai.ops}군데 · ${p.ai.rounds}차례 중 ${p.ai.failed.length}차례 실패), 그 설계로 만든 래더` : p.by === "design" ? `AI가 설계를 채우고(${p.ai?.ops || 0}군데), 그 설계로 만든 래더` : p.by === "rule" ? (mode === "ai" ? "공정 설계 그대로 만든 래더 (AI는 반영되지 않음)" : "공정 설계대로 만든 래더 (AI 없이)") : "AI가 쓴 래더";
  const names = Object.fromEntries((SC.tags?.outputs || []).map((x) => [x.device, x.name]));
  const other = (c.warnings || []).filter((w) => !w.startsWith("래더가 쓰지 않는 액추에이터"));
  const lines = (p.summary || "").split("\n").length, ilLines = (p.il || "").split("\n").length;
  box.innerHTML = `<div class="sc-res-head">${c.errors.length ? `<span class="bad">검사에 걸린 것이 있습니다 (${c.errors.length})</span>` : `<span class="okc">${p.ai_failed ? "문법 검사만 통과" : "검사 통과"}</span>`} · <b>${how}</b> · ${c.steps}스텝${p.asked_again || p.ai?.asked_again ? " · AI에게 한 번 되물어 고친 결과" : ""} · ${c.gxw_ok ? ".gxw로 저장 가능" : ".gxw 저장은 확인 필요"}</div>`
    + (p.notes.length ? `<div class="sc-res-note ${p.ai_failed ? "bad" : ""}">${esc(p.notes.join("\n"))}${p.ai?.failed?.length && !p.ai_failed ? `<div class="sc-res-acts"><button class="btn primary small" data-scretry>이어서 다시 채우기</button></div>` : ""}${p.ai_failed ? `<div class="sc-res-acts">${/로그인/.test(p.notes.join(" ")) ? `<button class="btn small" data-clilogin title="구독 플랜으로 쓰는 명령줄 도구의 로그인 창을 연다 — 데스크톱 앱의 로그인과는 따로다">로그인 창 열기</button>` : ""}<button class="btn primary small" data-scretry>다시 AI로 만들기</button><span class="sp-hint">${/시간/.test(p.notes.join(" ")) ? "큰 장면은 AI가 답하는 데 몇 분 걸립니다 — 이제 15분까지 기다립니다." : ""} 아래는 AI 없이 만든 기본 래더(컨베이어를 센서에서 센서로만)입니다.</span></div>` : ""}</div>` : "")
    + (p.by !== "ai" && SC.spec ? scVerdictHTML(p, c) : "")
    + (p.ai?.summary ? `<details class="sc-unused sc-ailist" open><summary><b>AI가 설계에 채운 것</b> <span class="sp-hint">— ${scAiItems(p.ai.summary).length}가지. 설비 이름·장치를 누르면 배치도와 화면이 그리로 갑니다</span></summary>${scAiListHTML(p.ai.summary, "did")}<div class="sp-hint">위 공정 설계에도 반영했습니다 — 마음에 안 들면 [고치기 전으로]. 돌려 본 뒤에는 해설 패널의 [설계 고치기]로 이어서 다듬습니다.</div></details>` : "")
    + scQuestionsHTML(p.ai)
    + (p.ai?.cannot ? `<details class="sc-unused sc-ailist"><summary><b>AI가 쓰지 못한 설비</b> <span class="sp-hint">— ${scAiItems(p.ai.cannot).length}가지와 그 이유 (눌러서 보기)</span></summary>${scAiListHTML(p.ai.cannot, "not")}</details>` : "")
    + (c.errors.length ? `<h5>고쳐야 하는 것</h5><div class="bad">${esc(c.errors.join("\n"))}</div>` : "")
    + (other.length ? `<h5>참고</h5><div class="warn">${esc(other.join("\n"))}</div>` : "")
    + scIdleHTML(c.silent, names)
    + scUnusedHTML(c.unused)
    + (p.by !== "ai" && SC.spec ? scDoesHTML(SC.spec, p.summary) : p.summary ? `<details class="sc-unused"><summary><b>이 래더가 하는 일</b> <span class="sp-hint">— ${lines}줄 (눌러서 보기)</span></summary><div style="white-space:pre-wrap">${esc(p.summary)}</div></details>` : "")
    + `<details class="sc-unused"><summary><b>명령 목록</b> <span class="sp-hint">— ${ilLines}줄 (눌러서 보기)</span></summary><pre>${esc(p.il)}</pre></details>`;
  $("#scOpen").disabled = !p.il;
  box.scrollIntoView({ block: "start", behavior: "smooth" });
}
$("#scMake").addEventListener("click", () => scGenerate("ai"));
$("#scResult").addEventListener("click", async (e) => {
  if (e.target.closest("[data-clilogin]")) { const r = await api("cli_login", S.settings?.cli_tool || "claude"); if (r?.ok !== false) toast(r?.note || "로그인 창을 열었습니다 — 로그인을 마친 뒤 다시 만드세요", false, 9000); }
  else if (e.target.closest("[data-scretry]")) scGenerate("ai");
  else if (e.target.closest("[data-qsend]")) scAnswer();
  else if (e.target.closest("[data-aiarea]")) SCMAP.setFocus(scAreaParts(e.target.closest("[data-aiarea]").dataset.aiarea).map((q) => q.i), "");   // 그 구역의 설비 전부에 고리(가는 것은 data-gopart가 한다)
  else if (e.target.closest("[data-vdstep]")) {              // 판정 카드의 [단계표에서 보기] → 그 줄의 단계표를 펴고 그 줄로
    const [n, k] = e.target.closest("[data-vdstep]").dataset.vdstep.split("."), d = $(`#scResult .does-steps[data-stline="${n}"]`); if (!d) return;
    d.open = true; d.closest(".sc-does").open = true;
    const tr = $(`[data-strow="${n}.${k}"]`, d); tr?.scrollIntoView({ block: "center", behavior: "smooth" }); tr?.classList.add("flash"); setTimeout(() => tr?.classList.remove("flash"), 1600);
  }
  else if (e.target.closest("[data-qshow]")) scQShow(e.target.closest(".sc-q"));
});
$("#scRule").addEventListener("click", () => scGenerate("rule"));
async function scOpenProject(qa) {                          // qa = 열고 바로 QA 세션(사용자: "AI랑 qa하는 세션이 어디인 거임??" — 해설 패널 아래 작은 단추라 못 찾았다)
  if (!SC.job) { toast("먼저 래더를 만드세요 ([AI로 래더 만들기] 또는 [설계대로 래더 만들기])", true); return; }
  const r = await api("scene_open", SC.job);
  if (!r?.ok) return;
  $("#sceneDlg").close(); loadedProject(r); show("ladder");
  if (qa) { if (!$("#codePane").hidden && typeof codeToggle === "function") codeToggle(false); qaStart(); return; }      // QA 때는 코드 창 대신 화면·배치도·상황판
  if (typeof codeToggle === "function" && $("#codePane").hidden) codeToggle(true);      // 래더 옆에 pymodbus 코드
  toast("장면에서 만든 래더를 열었습니다 — 돌려 보며 고치려면 위 도구 모음의 [QA 세션]을 누르세요", false, 9000);
  if ($("#scGxw").checked) {
    if (r.template) $("#gxwTemplate").value = r.template;
    setTimeout(() => $("#gxwExport").click(), 400);
  }
}
$("#scOpen").addEventListener("click", () => scOpenProject(false));
$("#scResult").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-scresume]"); if (!b || !SC.resume) return;
  $("#sceneDlg").close(); await openPath(SC.resume.path); show("ladder");
  if (b.dataset.scresume === "qa") qaStart();
});
$("#scOpenQa").addEventListener("click", () => scOpenProject(true));
async function openPath(path) {
  const r = await api("open_project", path);
  if (r?.ok && r.scene) { openSceneDlg(r.scene); return; }   // 장면 파일 → 래더 만들기 창
  if (r?.ok) loadedProject(r);
  else { if (r?.error) toast(r.error, true, 6000); const s = await api("init"); if (s?.settings) { S.settings = s.settings; renderRecent(); } }
}
/* 프로젝트 내용이 바뀌었을 때(열기·편집 적용·코드 배우기) 모든 화면을 다시 그린다 — 지금 화면은 그대로 */
function refreshProject(project) {
  P.proj = project;
  designCheck();                                             // 이 프로젝트의 장면에 공정 설계가 있으면 [설계 고치기] 단추를 보인다
  const name = P.proj.title.split("/")[0].trim();
  $("#fileLabel").textContent = name;
  $("#fileChip").title = `${P.proj.path}\n(Ctrl+O 다른 파일 열기)`;
  $("#cpuLabel").textContent = (P.proj.cpu || "") + (P.proj.common_codes ? " · 공통 표로 읽음" : "");
  $("#cpuLabel").title = P.proj.common_codes ? `이 CPU의 코드표가 없거나 표에 없는 코드 ${P.proj.common_codes}개를 공통 표(Q02·Q03UDV에서 확인, 스텝 수 바이트 제외)로 읽었습니다. GX Works2와 다른 곳이 있으면 학습용 CSV로 이 CPU의 표를 만드세요.` : "";
  const ps = $("#progSel");
  ps.hidden = (P.proj.programs || []).length < 2;
  ps.innerHTML = (P.proj.programs || []).map((n) => `<option ${n === P.proj.program ? "selected" : ""}>${esc(n)}</option>`).join("");
  $("#editedTag").hidden = !P.proj.edited;
  $("#editedTag").textContent = P.proj.edited ? (P.proj.edit_saved ? "편집본 · 자동 저장됨" : "편집됨 · 저장 안 함") : "";
  const n = P.proj.unknown?.length || 0;
  $("#suggestBtn").hidden = !n; $("#suggestCount").textContent = n ? String(n) : "";
  $("#devList").dataset.sig = "";
  tabTitles();
  $("#projInfoHead").hidden = $("#projInfo").hidden = false;
  $("#projInfo").innerHTML = [["파일", P.proj.path], ["CPU", (P.proj.cpu || "-") + (P.proj.common_codes ? ` — 명령 ${P.proj.common_codes}개를 공통 표로 읽음(이 CPU에서 직접 확인한 코드가 아님)` : "")], ["프로그램", (P.proj.programs || []).join(", ")],
    ["지금 프로그램", `${P.proj.program} · ${P.proj.step_total}스텝 · 회로 ${P.proj.rungs.length}개`],
    ["모르는 명령 코드", n ? `${n}종 — 도구 → 모르는 명령 코드 검토` : "없음"], ["편집", P.proj.edited ? (P.proj.edit_saved ? "편집본(저장됨)" : "편집됨 · 저장 안 함") : "원본"]]
    .map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join("");
  api("set_title", `GXW Projector - ${P.proj.path} - [[PRG]${P.proj.program} ${P.proj.step_total}스텝]`);
  renderNav(); drawLadder(); renderIL(); renderMap();
  if (!$("#codePane").hidden) codeLoad();                 // 프로그램이 바뀌었다 → 코드도 다시
  else if (lsGet("gx_code_open") === "1") codeToggle(true);
}
function tabTitles() {
  if (!P.proj) return;
  const mon = L.mode === "write" ? "쓰기 " : P.state?.running ? "모니터 " : "";
  $("#tabLadder").textContent = `[PRG]${mon}${P.proj.program} ${P.proj.step_total}스텝`;
  $("#tabIl").textContent = `[PRG]명령 목록 ${P.proj.program}`;
}
function loadedProject(r) {
  P.sel = null; P.mapDraft = null; P.mapDirty = false;
  if (r.settings) S.settings = r.settings;
  refreshProject(r.project);
  closeEditor(true);
  renderRecent(); fillFio();
  if (P.proj.unknown?.length) toast(`모르는 명령 코드 ${P.proj.unknown.length}종 — 실행 때 건너뜁니다. 도구 모음의 전구(도구 → 모르는 명령 코드 검토)에서 추정을 확인하세요`, true, 8000);
  else toast(`열었습니다: ${P.proj.title} (${P.proj.step_total}스텝)${r.auto?.run ? " · RUN" : ""}${r.auto?.modbus === true ? " · Factory IO 연결" : ""}${r.auto?.opc === true ? " · OPC UA 켜짐" : ""}`);
  if (P.proj.common_codes && !P.proj.unknown?.length) toast(`열었습니다: ${P.proj.title} — 이 CPU(${P.proj.cpu || "모름"})는 공통 표로 읽었습니다. GX Works2와 다른 곳이 있으면 알려 주세요`, false, 7000);
  for (const k of ["modbus", "opc"]) if (typeof r.auto?.[k] === "string") toast(r.auto[k], true, 7000);
  show("ladder");
}
$("#fileChip").addEventListener("click", openFile);
document.addEventListener("click", (e) => { if (e.target.closest("[data-open='file']")) openFile(); });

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

/* ================================================================ 래더 그리기 (GX Works2 모양) ================================================================
   파이썬(ladder.layout_rung)이 격자 좌표를 준다: contact(x,y,i,w) · hline(x,y,w) · vline(x,y1,y2) · coil(x,y,i).
   GX Works2처럼: 흰 바탕·가는 선, 왼쪽 여백에 스텝 번호, 장치 이름은 접점 위, 출력은 오른쪽 레일에 붙은 ( Y0 ) / [SET  M3 ],
   비교 접점은 [= D4 K4] 3칸, 회로 설명문은 초록 글, 클릭 = 파란 커서, 더블클릭 = 비트 ON/OFF(장치 테스트). */
const CW = 78, RH = 60, LEFT = 54, TOPPAD = 8, OUTC = 3, MINCOLS = 9, STMT_H = 20;
/* 한 칸(행) 안의 세로 배치 — 모든 글자가 칸(=선택 상자) 안에 들어오게 한 곳에서 정한다.
   y = 선 높이. 위로: 장치 설명(CMT) → 장치 이름(DEV) → 기호(±9) → 아래: 모니터 값(MVAL). */
const MID = 0.6, CELL_UP = RH * MID - 1, CELL_DN = RH * (1 - MID) - 1;   // 선택 상자 = [y-CELL_UP, y+CELL_DN]
const CMT_DY = -24, DEV_DY = -13, TXT_DY = 4, MVAL_DY = 18;
const textW = (s, px) => [...s].reduce((w, ch) => w + (ch.charCodeAt(0) > 0x2e7f ? px : px * 0.6), 0);
const fit = (s, maxW, px = 11) => {                     // 너비(px)에 맞게 자르기(한글은 2칸)
  s = String(s ?? "");
  if (textW(s, px) <= maxW) return s;
  while (s && textW(s + "…", px) > maxW) s = s.slice(0, -1);
  return s + "…";
};
const cellHit = (x, y, w) => svgEl("rect", { class: "hit", x, y: y - CELL_UP, width: w, height: CELL_UP + CELL_DN });
const CMP_RE = /^(LD|AND|OR)(D|E|ED|\$)?(=|<>|>=|<=|>|<)$/;
const isCmp = (op) => CMP_RE.test(op);
const svgEl = (tag, attrs, text) => {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  if (text != null) el.textContent = text;
  return el;
};
const devName = (d) => P.proj?.mapping?.names?.[d] || "";
const WORD_RE = /^(D|W|R|ZR|SD|SW|Z)[0-9A-F]+$|^(T|ST|C)\d+$/i;
const bracket = (x, y, right) => svgEl("path", { class: "brk", d: right ? `M${x - 4} ${y - 9} L${x} ${y - 9} L${x} ${y + 9} L${x - 4} ${y + 9}` : `M${x + 4} ${y - 9} L${x} ${y - 9} L${x} ${y + 9} L${x + 4} ${y + 9}` });
function mval(dev, x, y, anchor = "middle") {   // 모니터: 워드 장치 현재값(GX Works2처럼 장치 아래)
  if (!WORD_RE.test(dev)) return null;
  return svgEl("text", { class: "mval", x, y, "text-anchor": anchor, "data-mdev": dev.toUpperCase() }, "");
}

/* drawLadder · 커서 · 키보드 편집은 ladedit.js */
function applyZoom(w, h) {
  const svg = $("#ladder");
  w = w ?? +svg.dataset.w; h = h ?? +svg.dataset.h;
  if (!w) return;
  svg.dataset.w = w; svg.dataset.h = h;
  const k = P.zoom * (L.fit || 1);     // L.fit = 화면 폭에 맞춘 배율(ladedit.js ldFit)
  svg.setAttribute("width", w * k); svg.setAttribute("height", h * k);
  $("#zoomPct").textContent = Math.round(P.zoom * 100) + "%";
}
function setZoom(z) { P.zoom = Math.min(2.5, Math.max(0.4, Math.round(z * 10) / 10)); if (typeof ldRelayout === "function" && P.proj) ldRelayout(); else applyZoom(); }

function drawContact(ins, i, x, y, w, pw) {        // pw = 그릴 폭(px, 없으면 칸 수 × CW)
  const g = svgEl("g", { class: "el contact" + (ins.known === false ? " unknown" : ""), "data-i": i ?? "", "data-args": ins.args.join(" ") });
  if (/^(LDI|ANI|ORI)$/.test(ins.op)) g.dataset.neg = "1";
  const W = pw || w * CW;
  g.append(cellHit(x, y, W));
  if (isCmp(ins.op)) {                                   // [= D4 K4]
    const [, , typ = "", c] = ins.op.match(CMP_RE);
    g.dataset.dev = "";
    g.append(svgEl("line", { class: "wire", x1: x, y1: y, x2: x + 6, y2: y }), svgEl("line", { class: "wire", x1: x + W - 6, y1: y, x2: x + W, y2: y }));
    g.append(svgEl("rect", { class: "mon", x: x + 6, y: y - 9, width: W - 12, height: 18, opacity: 0 }));
    g.append(bracket(x + 6, y, false), bracket(x + W - 6, y, true));
    g.append(svgEl("text", { class: "mn", x: x + 12, y: y + TXT_DY }, typ + c));
    ins.args.forEach((a, k) => {
      const cx = x + W * (0.45 + 0.33 * k);
      g.append(svgEl("text", { class: "op", x: cx, y: y + TXT_DY, "text-anchor": "middle" }, fit(a, W * 0.3)));
      const m = mval(a, cx, y + MVAL_DY); if (m) g.append(m);
    });
    return g;
  }
  const cx = x + W / 2, op = ins.op;
  if (["INV", "MEP", "MEF", "EGP", "EGF"].includes(op)) {
    g.append(svgEl("line", { class: "wire", x1: x, y1: y, x2: x + W, y2: y }));
    if (op === "INV") g.append(svgEl("line", { class: "pin", x1: cx - 6, y1: y + 7, x2: cx + 6, y2: y - 7 }));
    else g.append(svgEl("text", { class: "edge", x: cx, y: y - 4, "text-anchor": "middle" }, /P$/.test(op) ? "↑" : "↓"));
    if (ins.args[0]) g.append(svgEl("text", { class: "dev", x: cx, y: y + DEV_DY, "text-anchor": "middle" }, fit(ins.args[0], W - 6)));
    return g;
  }
  const dev = ins.args[0] || "";
  g.dataset.dev = dev;
  g.append(svgEl("line", { class: "wire", x1: x, y1: y, x2: cx - 6, y2: y }), svgEl("line", { class: "wire", x1: cx + 6, y1: y, x2: x + W, y2: y }));
  g.append(svgEl("rect", { class: "mon", x: cx - 6, y: y - 8, width: 12, height: 16 }));
  g.append(svgEl("line", { class: "pin", x1: cx - 6, y1: y - 8, x2: cx - 6, y2: y + 8 }), svgEl("line", { class: "pin", x1: cx + 6, y1: y - 8, x2: cx + 6, y2: y + 8 }));
  if (/^(LDI|ANI|ORI)$|PI$|FI$/.test(op)) g.append(svgEl("line", { class: "pin", x1: cx - 6, y1: y + 8, x2: cx + 6, y2: y - 8 }));
  if (/^(LD|AND|OR)PI?$/.test(op)) g.append(svgEl("text", { class: "edge", x: cx, y: y + 4, "text-anchor": "middle" }, "↑"));
  if (/^(LD|AND|OR)FI?$/.test(op)) g.append(svgEl("text", { class: "edge", x: cx, y: y + 4, "text-anchor": "middle" }, "↓"));
  g.append(svgEl("text", { class: "dev", x: cx, y: y + DEV_DY, "text-anchor": "middle" }, fit(dev, W - 6)));
  const nm = devName(dev);
  if (nm) g.append(svgEl("text", { class: "cmt", x: cx, y: y + CMT_DY, "text-anchor": "middle" }, fit(nm, W - 6, 10)));
  if (/^(T|ST|C)\d+$/i.test(dev)) { const m = mval(dev, cx, y + MVAL_DY); if (m) g.append(m); }
  return g;
}
function drawOutput(ins, i, x, railR, y) {
  const g = svgEl("g", { class: "el coil" + (ins.known === false ? " unknown" : ""), "data-i": i ?? "", "data-args": ins.args.join(" ") });
  g.append(cellHit(x, y, railR - x));
  if (ins.op === "OUT") {                                 // ( Y22 ) — 레일에 붙음, 설정값(K8)은 위 오른쪽
    const dev = ins.args[0] || "", lx = railR - CW * 1.05;
    g.dataset.dev = /^(T|ST|C)\d/i.test(dev) ? "" : dev;
    g.append(svgEl("line", { class: "wire", x1: x, y1: y, x2: lx, y2: y }));
    g.append(svgEl("path", { class: "cbar", d: `M${lx + 4} ${y - 9} Q${lx - 3} ${y} ${lx + 4} ${y + 9} M${railR - 9} ${y - 9} Q${railR - 2} ${y} ${railR - 9} ${y + 9}` }));
    g.append(svgEl("text", { class: "dev", x: lx + 8, y: y + TXT_DY }, fit(dev, railR - lx - 20)));
    if (ins.args[1]) g.append(svgEl("text", { class: "kval", x: railR - 4, y: y + DEV_DY, "text-anchor": "end" }, fit(ins.args.slice(1).join(" "), CW - 8, 10)));
    const nm = devName(dev);
    if (nm) g.append(svgEl("text", { class: "cmt", x: railR - 4, y: y + CMT_DY, "text-anchor": "end" }, fit(nm, railR - x - 8, 10)));
    if (/^(T|ST|C)\d+$/i.test(dev)) { const m = mval(dev, lx + 8, y + MVAL_DY, "start"); if (m) g.append(m); }
    return g;
  }
  g.dataset.dev = "";                                     // [SET  M3 ] / [MOV K1 D100 ] / [END ]
  const bx = x + 4, ex = railR - 3;
  g.append(svgEl("line", { class: "wire", x1: x, y1: y, x2: bx, y2: y }));
  g.append(bracket(bx, y, false), bracket(ex, y, true));
  g.append(svgEl("text", { class: "mn", x: bx + 7, y: y + TXT_DY }, ins.op));
  const args = ins.args, s0 = bx + Math.max(CW * 0.85, 9 + ins.op.length * 7.5), step = (ex - 6 - s0) / Math.max(args.length, 1);
  args.forEach((a, k) => {
    const cx = s0 + step * (k + 0.5);
    g.append(svgEl("text", { class: "op", x: cx, y: y + TXT_DY, "text-anchor": "middle" }, fit(a, step - 6)));
    const m = mval(a, cx, y + MVAL_DY); if (m) g.append(m);
  });
  return g;
}
$("#zoomIn").onclick = () => setZoom(P.zoom + 0.1);
$("#zoomOut").onclick = () => setZoom(P.zoom - 0.1);
$("#ladderWrap").addEventListener("wheel", (e) => { if (!e.ctrlKey || !P.proj) return; e.preventDefault(); e.stopPropagation(); setZoom(P.zoom - Math.sign(e.deltaY) * 0.1); }, { passive: false, capture: true });
async function askRung() {
  if (P.sel == null) { toast("회로를 먼저 눌러 고르세요"); return; }
  const r = await api("rung_text", P.sel);
  if (r?.ok) AskBox.open({ context: r.text });
}
$("#askRung").addEventListener("click", askRung);

/* ================================================================ AI 해설 (학습) ================================================================
   오른쪽 패널. 주제를 누르면 파이썬(tutor.py)이 지금 상황(프로그램·값·연결·태그)을 모아 AI에게 묻고 답이 흘러 들어온다.
   맨 위 카드에 이어 묻기(첫 질문의 상황 글이 history에 들어 있다). 답 속의 "스텝 N"을 누르면 그 회로로 간다.
   앱 밖의 AI(MCP gxw_show_explanation)가 보낸 해설도 여기 카드로 뜬다(plc_state의 tutor_rev). */
const Tutor = { topics: null, cards: [], busy: null, rev: 0, shown: 0 };
function tutorDevice() { const el = typeof elemAtCursor === "function" && L.doc ? elemAtCursor() : null; return el?.args?.find((a) => /^[A-Z]+[0-9A-F]+$/.test(a) && !/^[KHE]/.test(a)) || ""; }
function closeTutor() { $("#tutorPane").hidden = true; $("#tutorBtn").classList.remove("on"); }
async function openTutor(topic) {
  if (topic && QA.on) { toast("지금은 QA 세션(공장 고치기)입니다 — 해설은 QA를 끝낸 뒤, 또는 래더에서 우클릭해 여세요", true, 5000); return; }
  $("#tutorPane").hidden = false; $("#tutorBtn").classList.add("on");
  if (!Tutor.topics) {
    const r = await api("tutor_topics");
    if (!r?.ok) return;
    Tutor.topics = r.topics; $("#tutorAi").textContent = `— ${r.ai_label || "AI 연결 없음"}`;
    $("#tutorTopics").innerHTML = r.topics.filter((t) => t.needs !== "question").map((t) => `<button data-topic="${t.id}" data-needs="${t.needs}">${esc(t.title)}</button>`).join("");
    tutorNotes(r);
  }
  $("#tutorLevel").textContent = LEVELS[S.settings.level] || "초급";
  $("#fixAuto").checked = !!S.settings.fix_auto;
  tutorButtons();
  if (topic) tutorAsk(topic);
}
function tutorButtons() {
  $("#tutorNowQ").classList.toggle("busy", !!Tutor.busy);
  if ($("#tutorPane").hidden) return;
  const dev = tutorDevice();
  $$("#tutorTopics button").forEach((b) => {
    const n = b.dataset.needs;
    b.disabled = !P.proj || !!Tutor.busy || (n === "rung" && P.sel == null) || (n === "device" && !dev);
    b.title = !P.proj ? "먼저 프로젝트를 여세요" : n === "rung" && P.sel == null ? "래더에서 회로를 먼저 누르세요" : n === "device" ? (dev ? `커서의 장치 ${dev}` : "래더에서 접점·코일을 먼저 누르세요") : "";
  });
  $("#tutorSend").hidden = $("#tutorNew").hidden = !!Tutor.busy; $("#tutorStop").hidden = !Tutor.busy || Tutor.busy === "fix"; $("#fixSend").disabled = !!Tutor.busy || !P.proj; $("#designSend").disabled = !!Tutor.busy || !P.proj;
}
function tutorCard(title, sub, who) {
  $(".tutor-empty", $("#tutorList"))?.remove();
  const el = document.createElement("article"); el.className = "tutor-card";
  el.innerHTML = `<h4>${esc(title)}<small>${esc(sub || "")}</small>${who ? `<span class="who">${esc(who)}</span>` : ""}</h4>`;
  $("#tutorList").append(el);                                // 시간 순서대로 — 새 것이 맨 아래, 입력칸 바로 위
  $$("#tutorList .tutor-card").forEach((c) => c.classList.toggle("latest", c === el));
  $("#tutorList").scrollTop = $("#tutorList").scrollHeight;
  return el;
}
/* 질문 하나 = 상자 하나: 위 파란 줄이 질문(번호), 아래가 답(사용자: "중구난방이고 뭐가 질문이고 대답인지 직관적으로 알수가 없다").
   새로 물으면 지난 답은 접혀 질문 줄만 남는다 — 질문 줄을 누르면 펴고 접는다. → 답이 들어갈 칸 */
function tutorTurn(card, text, follow) {
  $$("#tutorList .tq").forEach((x) => x.classList.add("shut"));
  tutorPick(null);
  const sec = document.createElement("section"); sec.className = "tq";
  sec.innerHTML = `<div class="tutor-q" title="누르면 답을 접거나 폅니다"><b>질문 ${Tutor.n = (Tutor.n || 0) + 1}</b><span>${follow ? `<small>${esc(follow)}</small>` : ""}${esc(text)}</span>${tutorHomeBtn(card.home)}<button class="tq-pick" title="이 질문과 답에 이어서 묻습니다 — 입력칸에 적고 Enter">이어 묻기</button><i class="tq-fold"></i></div><div class="tq-a"></div>`;
  card.el.classList.add("chat"); card.el.append(sec);
  card.box = $(".tq-a", sec); card.sec = sec; sec._tq = { no: Tutor.n, text, home: card.home };
  tutorNowQ(text, sec);
}
/* 지난 질문을 골라 이어 묻기(사용자: "지난 질문을 골라서 이어 물을 수 있게"): 질문 줄의 [이어 묻기] → 입력칸 위 띠에 고른 질문이 보이고, 다음에 보내는 글이 그 질문까지의 대화에 이어진다(✕ = 그만두기) */
function tutorPick(sec) {
  if (sec && sec === Tutor.pick) sec = null;                  // 다시 누르면 풀린다
  Tutor.pick = sec;
  $$("#tutorList .tq").forEach((x) => x.classList.toggle("picked", x === sec));
  $("#tutorNowQ").classList.toggle("pick", !!sec);
  if (!sec) { tutorNowPaint(); return; }
  sec.classList.remove("shut");
  $("#tutorNowQ").hidden = false;
  $("#tutorNowQ").innerHTML = `<b>질문 ${sec._tq.no}에 이어 묻기</b><span>${esc(sec._tq.text)}</span>${tutorHomeBtn(sec._tq.home)}<button class="tq-unpick" title="이어 묻지 않기">✕</button>`;
  $("#tutorInput").focus();
}
$("#tutorList").addEventListener("click", (e) => { if (e.target.closest(".tq-home")) { tutorGoHome(e.target.closest(".tq")._tq.home); return; } const k = e.target.closest(".tq-pick"); if (k) { tutorPick(k.closest(".tq")); return; } const q = e.target.closest(".tq > .tutor-q"); if (q && !String(getSelection())) q.parentElement.classList.toggle("shut"); });
/* 답을 읽기 좋게: "…:"로 끝나는 줄 = 제목, "- " = 점, "해 보기:" = 상자(링크를 단 뒤의 노드를 줄마다 묶는다) */
function tutorFormat(a) {
  const lines = [[]];
  for (const n of [...a.childNodes]) { if (n.nodeType === 3 && n.data === "\n") lines.push([]); else lines[lines.length - 1].push(n); }
  a.textContent = "";
  for (const ns of lines) {
    const d = document.createElement("div"); d.append(...ns);
    const t = d.textContent.trim();
    d.className = !t ? "ta-gap" : /^해 보기\s*:/.test(t) ? "ta-try" : /^\s*[-·•]\s/.test(d.textContent) ? "ta-li" : /[:：]$/.test(t) && t.length <= 60 ? "ta-h" : "ta-p";
    if (d.className === "ta-li") { const f = d.firstChild; if (f?.nodeType === 3) { if (/^\s{2,}/.test(f.data)) d.classList.add("in"); f.data = f.data.replace(/^\s*[-·•]\s+/, ""); } }
    a.append(d);
  }
  a.classList.add("fmt");
}
/* 답이 끝나면 "스텝 12"를 누를 수 있게 */
/* 해설 속 "스텝 N"과 장치 이름(X22·D125·M108·T41…)에 링크를 붙인다.
   장치 링크는 이름만 같은 아무 곳이 아니라 **해설이 말하는 그 자리**로 간다:
   ① 같은 줄에 그 장치가 든 명령이 통째로 적혀 있으면(예: "MOV K1 D125", "LD= D145 K0") 그 명령
   ② 아니면 해설의 문맥 스텝 — 같은 줄의 "스텝 N"(앞 우선) → 이 답에서 앞서 말한 스텝 → 카드의 회로(ctxStep) — 의 회로 안, 없으면 그 스텝에 가장 가까운 곳
   ③ 문맥이 전혀 없으면 그 장치를 쓰는(OUT·SET·MOV …의 대상) 곳, 그것도 없으면 처음 나오는 곳.
   돌려주는 값 = 이 답에서 마지막으로 말한 스텝(이어 묻기의 다음 답에 문맥으로) */
const DEV_HEX = new Set(["X", "Y", "B", "W", "SB", "SW"]);
const DEV_ALIAS = { TN: "T", TS: "T", CN: "C", CS: "C", SN: "ST", SS: "ST" };
const LINK_RE = /스텝\s*(\d+)|(?<![A-Za-z0-9_])(SM|SD|SB|SW|ZR|TN|TS|CN|CS|SN|SS|ST|X|Y|M|L|B|F|S|D|W|R|T|C|V|Z)(\d[0-9A-F]*)(?![A-Za-z0-9_])/g;
const WRITE_OPS = /^(OUT|SET|RST|PLS|PLF|FF|MOVP?|DMOVP?|BMOVP?|FMOVP?|INCP?|DECP?|[+\-*/]P?|BKRST)$/;
function tutorIndex() {                                      // 장치 → 명령 번호들 (프로그램이 바뀌면 다시)
  if (Tutor.idx?.proj === P.proj) return Tutor.idx;
  const byDev = new Map(), pr = P.proj;
  pr.instructions.forEach((ins, i) => ins.args.forEach((a) => { const k = devKey(a); if (!byDev.has(k)) byDev.set(k, []); if (!byDev.get(k).includes(i)) byDev.get(k).push(i); }));
  const starts = pr.rungs.map((r) => pr.steps[r.first]).sort((x, y) => x - y);
  return (Tutor.idx = { proj: pr, byDev, starts });
}
const insText = (ins) => [ins.op, ...ins.args].join(" ").toUpperCase();
function tutorPickInstr(tok, line, ctx, cur = false) {
  const pr = P.proj, ix = tutorIndex();
  let cands = ix.byDev.get(devKey(tok)) || [];
  if (!cands.length) return null;
  const up = line.toUpperCase().replace(/\s+/g, " ");
  const verbatim = cands.filter((i) => { const t = insText(pr.instructions[i]), k = up.indexOf(t); return k >= 0 && !/[A-Z0-9]/.test(up[k + t.length] || ""); });
  if (verbatim.length) cands = verbatim;                     // ① 줄에 적힌 바로 그 명령
  else if (cur) { const coil = cands.filter((i) => pr.instructions[i].op === "OUT"); if (coil.length) cands = coil; }   // TN1·CN1(현재값) → 타이머·카운터 코일
  if (ctx != null) {                                         // ② 문맥 스텝의 회로 안 → 가장 가까운 곳
    const lo = [...ix.starts].reverse().find((s) => s <= ctx) ?? 0, hi = ix.starts.find((s) => s > ctx) ?? Infinity;
    const inRung = cands.filter((i) => pr.steps[i] >= lo && pr.steps[i] < hi);
    if (inRung.length) return inRung[0];
    return cands.reduce((b, i) => (Math.abs(pr.steps[i] - ctx) < Math.abs(pr.steps[b] - ctx) ? i : b), cands[0]);
  }
  const k = devKey(tok);                                      // ③ 문맥 없음: 그 장치를 바꾸는 곳 → 처음
  return cands.find((i) => { const ins = pr.instructions[i]; return WRITE_OPS.test(ins.op) && devKey(ins.args[ins.args.length - 1] || "") === k; }) ?? cands[0];
}
function tutorLinkify(a, ctxStep = null) {
  const text = a.textContent; a.textContent = "";
  let lastStep = ctxStep;
  for (const [n, line] of text.split("\n").entries()) {
    if (n) a.append("\n");
    const ms = [...line.matchAll(LINK_RE)];
    const lineSteps = ms.filter((m) => m[1]).map((m) => [m.index, +m[1]]);
    let last = 0;
    for (const m of ms) {
      let el = null;
      if (m[1]) {
        el = document.createElement("span"); el.className = "steplink"; el.dataset.step = m[1]; el.title = "이 회로로 가기";
      } else if (P.proj && (DEV_HEX.has(m[2]) || /^\d+$/.test(m[3]))) {
        const dev = (DEV_ALIAS[m[2]] || m[2]) + m[3];
        const ctx = (lineSteps.filter(([k]) => k < m.index).pop() || lineSteps[0] || [0, lastStep])[1];
        const i = tutorPickInstr(dev, line, ctx, /^(TN|CN|SN)$/.test(m[2]));
        if (i != null) {
          const ins = P.proj.instructions[i];
          el = document.createElement("span"); el.className = "devlink"; el.dataset.i = i;
          el.title = `스텝 ${P.proj.steps[i]}의 ${[ins.op, ...ins.args].join(" ")}(으)로 가기`;
        }
      }
      if (!el) continue;
      a.append(line.slice(last, m.index)); el.textContent = m[0]; a.append(el); last = m.index + m[0].length;
    }
    a.append(line.slice(last));
    if (lineSteps.length) lastStep = lineSteps[lineSteps.length - 1][1];
  }
  return lastStep;
}
function tutorGoInstr(i) {                                    // 장치 링크: 그 명령의 칸으로 커서 + 잠깐 반짝
  if (!L.doc) return;
  show("ladder"); curToInstr(i);
  const el = $(`#ladder .el[data-i="${i}"]`);
  if (!el) { toast("고친 뒤 변환하지 않은 회로라 그 자리를 찾지 못했습니다"); return; }
  el.scrollIntoView({ block: "center", inline: "center" });
  el.classList.remove("flash"); void el.getBBox(); el.classList.add("flash");
  setTimeout(() => el.classList.remove("flash"), 1600);
}
function tutorGoStep(step) {
  if (!L.doc) return;
  let b = -1;
  L.doc.blocks.forEach((k, i) => { if (!k.dirty && k.step != null && k.step <= step) b = i; });
  if (b < 0) return;
  show("ladder"); setCur(b, 0, 0);
}
/* 물었을 때 래더에서 고르고 있던 회로 — 답 속 링크를 여기저기 누른 뒤 돌아온다(사용자: "최초에 고른 회로로 되돌아갈수 있는 링크"). 이어 물은 질문도 처음 회로를 물려받는다 */
const ASK_HOME = ["rung", "device", "question"];
function tutorHere() {
  const b = P.sel == null || !L.doc ? -1 : L.doc.blocks.findIndex((k) => !k.dirty && k.first === P.sel);
  if (b < 0 || L.doc.blocks[b].step == null) return null;
  return { step: L.doc.blocks[b].step, y: L.cur?.b === b ? L.cur.y : 0, x: L.cur?.b === b ? L.cur.x : 0 };
}
function tutorGoHome(h) {
  const b = L.doc ? L.doc.blocks.findIndex((k) => !k.dirty && k.step === h.step) : -1;
  if (b < 0) { tutorGoStep(h.step); return; }                 // 그사이 래더가 바뀌었다 — 그 스텝에 가장 가까운 회로로
  if (QA.on && typeof QADOCK !== "undefined" && QADOCK.on) { qaDock(false); flowPaint(); }
  show("ladder"); setCur(b, h.y, h.x);
}
const tutorHomeBtn = (h) => (h ? `<button class="tq-home" title="질문할 때 고른 회로로 돌아갑니다">↩ 스텝 ${h.step} 회로</button>` : "");
async function tutorAsk(topic, question = "", to = null, shown = "") {      // to = 고른 범위의 마지막 회로(래더에서 여러 회로를 골라 우클릭) · shown = 화면에 보일 질문(없으면 question)
  if (Tutor.busy) return;
  const t = Tutor.topics?.find((x) => x.id === topic); if (!t) return;
  const dev = tutorDevice(), blk = L.doc ? curBlock() : null;
  const sub = t.needs === "rung" ? (blk?.step != null ? `스텝 ${blk.step}` : "") : t.needs === "device" ? dev : "";
  const card = { el: tutorCard(t.title, sub), topic, turns: [], first: null, ctxStep: t.needs === "rung" ? blk?.step ?? null : null, home: ASK_HOME.includes(t.needs) ? tutorHere() : null };
  Tutor.cards.unshift(card);
  tutorTurn(card, shown || question || t.title + (sub ? ` — ${sub}` : ""));
  const rec = { q: "", a: "" }; card.turns.push(rec);
  await tutorRunFirst(card, { topic, rung: P.sel, rung_to: to, device: dev, question: question + (typeof mentionDetail === "function" ? mentionDetail(question) : "") }, rec);   // 첫 user 글(상황 포함)은 파이썬이 돌려준다 → 이어 물을 때 history로
}
/* 방금 한 질문을 입력칸 바로 위에(사용자: "질문을 하면 질문한 내용이 바로 질문 박스 위에 보이도록") — 긴 답을 읽는 동안에도 남아 있고, 누르면 그 질문 자리로. 보내는 순간 목록도 그 질문으로 내려간다 */
const NOWQ = { el: null };
function tutorNowQ(text, el) {
  NOWQ.el = el; NOWQ.text = text; tutorNowPaint();
  requestAnimationFrame(tutorGoQ);
}
function tutorNowPaint() {
  const b = $("#tutorNowQ"); b.hidden = !NOWQ.el;
  b.innerHTML = NOWQ.el ? `<b>내 질문</b><span>${esc(NOWQ.text)}</span>${tutorHomeBtn(NOWQ.el._tq?.home)}<i class="spin"></i>` : "";
}
function tutorGoQ() {                                         // 질문을 목록의 맨 위로(답이 그 아래에 보이게)
  const list = $("#tutorList"), el = Tutor.pick || NOWQ.el; if (!el?.isConnected) return;
  el.classList.remove("shut");
  list.scrollTop += el.getBoundingClientRect().top - list.getBoundingClientRect().top - 8;
}
$("#tutorNowQ").addEventListener("click", (e) => { if (e.target.closest(".tq-home")) tutorGoHome((Tutor.pick || NOWQ.el)._tq.home); else if (e.target.closest(".tq-unpick")) tutorPick(null); else tutorGoQ(); });
async function tutorRunFirst(card, req, rec) {
  const a = document.createElement("div"); a.className = "tutor-a"; a.innerHTML = `<span class="spin"></span> 해설을 만드는 중…`;
  (card.box || card.el).append(a);
  const sec = card.sec; if (sec) Object.assign(sec._tq, { card, rec });
  let first = true;
  Tutor.busy = "pending"; tutorButtons();
  AI_PENDING++;
  if (!req.history && Tutor.focus) req = { ...req, focus: Tutor.focus.text };       // 배치도에서 가리킨 설비
  const imgs = typeof shotsTake === "function" ? shotsTake() : [];                  // 입력칸에 붙여 둔 그림(paste.js)
  if (imgs.length) {
    req = { ...req, images: imgs };
    const n = document.createElement("div"); n.className = "tutor-shots sent"; n.innerHTML = imgs.map((u) => `<span class="shot"><img src="${u}" alt="붙인 그림"></span>`).join(""); a.before(n);
    if (S.settings?.provider === "cli") toast("구독 CLI로 하는 해설·질문은 그림을 받지 못합니다 — 설계가 있는 프로젝트의 요청 칸(QA)이나 API 키로 연결한 AI에서는 그림을 봅니다", true, 9000);
  }
  const r = await api("tutor_start", req);
  if (!r?.ok) { AI_PENDING--; Tutor.busy = null; tutorButtons(); a.classList.add("err"); a.textContent = r?.error || "시작하지 못했습니다"; card.turns.pop(); return; }
  if (r.first) rec.q = r.first;
  Tutor.busy = r.id; tutorButtons();
  STREAMS[r.id] = {
    onText: (piece) => { const was = first; if (first) { a.textContent = ""; first = false; } rec.a += piece; if (was) { a.textContent += piece; if (!Tutor.pick) tutorGoQ(); } else appendKeepingScroll($("#tutorList"), () => (a.textContent += piece)); },
    onDone: (res) => {
      Tutor.busy = null; tutorButtons();
      if (!res.ok) { a.classList.add("err"); a.textContent = (res.error || "실패했습니다") + "\n→ 상태 막대의 AI 칩(또는 설정)에서 AI 연결을 확인하세요."; card.turns.pop(); }
      else if (first) a.textContent = "(빈 답변)";
      else { a.textContent = a.textContent.replace(/\*\*/g, ""); card.ctxStep = rec.step = tutorLinkify(a, card.ctxStep); tutorFormat(a); sec?.classList.add("done"); }       // 이 답이 말한 스텝을 다음 답의 문맥으로
      if (res.ok && res.vision?.sent && !(res.vision.error && NOWQ.vis)) a.insertAdjacentHTML("afterend", visionNote(res.vision));
      if (res.vision?.error) NOWQ.vis = true;                 // 그림을 못 보낸다는 안내는 한 번만(답마다 붙으면 어지럽다)
    },
  };
}
/* 주제 단추 없이 바로 묻기: 카드가 없거나(또는 [새 질문]) 마지막 카드가 문제 고치기·밖에서 온 해설이면 새 '질문' 카드 —
   상황(프로그램·이 파일과 이어진 Factory IO 장면·지금 값·최근 기록)은 파이썬이 모아 붙인다 */
async function tutorFollow(fresh = false) {
  const input = $("#tutorInput"), q = input.value.trim();
  if (!q || Tutor.busy) return;
  if (!P.proj) { toast("먼저 프로젝트를 여세요", true); return; }
  let card = Tutor.cards[0], from = "이어서";
  const pick = !fresh && Tutor.pick?._tq, at = pick ? pick.card.turns.indexOf(pick.rec) : -1;
  if (at >= 0) {
    from = `질문 ${pick.no}에 이어서`;
    if (pick.card !== card || at < card.turns.length - 1) {     // 지난 질문에서 갈라진다 — 그 질문까지의 대화만 들고 맨 아래에 새로(그 뒤에 물은 것은 섞지 않는다)
      card = { el: tutorCard("이어 묻기", ""), topic: pick.card.topic, turns: pick.card.turns.slice(0, at + 1), first: null, ctxStep: pick.rec.step ?? null, home: pick.card.home };
      Tutor.cards.unshift(card);
    }
  }
  if (fresh || !card || !card.turns.length || card.fix || card.note) {
    input.value = ""; syncClear(input);
    await tutorAsk("ask", q);
    return;
  }
  const history = card.turns.flatMap((t) => [{ role: "user", content: t.q }, { role: "assistant", content: t.a }]);
  tutorTurn(card, q, from);
  input.value = ""; syncClear(input);
  const rec = { q, a: "" }; card.turns.push(rec);
  await tutorRunFirst(card, { topic: card.topic, question: q, history }, rec);
}
function tutorNotes(r) {
  (r.notes || []).slice(Tutor.shown || 0).forEach((n) => {
    const card = { el: tutorCard(n.title, n.at, n.who), topic: "process", turns: [{ q: `[${n.who}가 보낸 해설: ${n.title}]`, a: n.text }], first: null, note: true };
    const a = document.createElement("div"); a.className = "tutor-a"; a.textContent = n.text; card.el.append(a); tutorLinkify(a); tutorFormat(a);
    Tutor.cards.unshift(card);
  });
  Tutor.shown = (r.notes || []).length; Tutor.rev = r.rev ?? Tutor.rev;
}
async function tutorIncoming() {                         // 앱 밖의 AI가 해설을 보냈다 → 패널을 열고 보여 준다
  if (!Tutor.topics) { await openTutor(); return; }
  $("#tutorPane").hidden = false; $("#tutorBtn").classList.add("on");
  const r = await api("tutor_topics"); if (r?.ok) { if ((r.notes || []).length < (Tutor.shown || 0)) Tutor.shown = 0; tutorNotes(r); }
  tutorButtons();
}
/* ---------------- Factory IO 화면 (떠 있는 작은 창) ----------------
   파이썬(gxw_ladder/fioview.py)이 Factory IO 창을 찍어 주고, 열려 있는 동안 간격을 두고 다시 받는다(앞 장을 받은 뒤에 다음 장).
   보기 전용. 같은 화면을 해설·문제 고치기 때 AI에게도 보낸다(설정 ai_vision). */
const FV = { timer: 0, busy: false };
/* 연속 영상(파이썬 fiostream.py — MJPEG): <img>의 src를 영상 주소로 두면 브라우저가 이어 그린다. 못 쓰는 PC(STREAM.ok false)에서는 예전처럼 한 장씩.
   폭은 160 단위로 올려 잡아 창 크기를 조금 바꿀 때마다 다시 잇지 않게 한다. 안 볼 때는 fioStreamStop으로 끊는다(끊으면 파이썬도 찍기를 멈춘다). */
const STREAM = { ok: undefined };
const STREAM_MAX_W = 1280;
async function fioStreamSrc(img, w) {
  if (STREAM.ok === false) return false;
  w = Math.min(STREAM_MAX_W, Math.max(320, Math.ceil(w / 160) * 160));   // 폭은 1280까지 — 4K 창을 그대로 보내면 줄이고 압축하는 데 시간이 다 간다(사용자: "프레임이 너무 떨어진다")
  if (img.dataset.sw === String(w)) return true;
  let r = null;
  try { r = await window.pywebview.api.fio_stream(w); } catch (e) { /* 예전 판의 파이썬 */ }
  STREAM.ok = !!r?.ok;
  if (!r?.ok) return false;
  img.onerror = () => { delete img.dataset.sw; };            // 끊겼다 — 다음 번에 다시 잇는다
  img.dataset.sw = w; img.src = r.url;
  return true;
}
function fioStreamStop(img) { if (img.dataset.sw) { delete img.dataset.sw; img.removeAttribute("src"); } }
function fvSaved() { try { return JSON.parse(lsGet("gx_fio_view") || "{}"); } catch (e) { return {}; } }
function fvSave() {
  const el = $("#fioView"), r = el.getBoundingClientRect();
  if (document.body.classList.contains("qa-dock")) return;   // QA 화면에 붙어 있는 동안의 자리는 기억하지 않는다
  if (el.hidden || !r.width) { lsSet("gx_fio_view", JSON.stringify({ ...fvSaved(), open: false })); return; }      // 닫힌 창은 크기가 0으로 재진다 — 예전엔 이것이 사용자가 맞춘 크기를 지웠다
  lsSet("gx_fio_view", JSON.stringify({ open: !el.hidden, x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height), rate: $("#fvRate").value }));
}
async function fvTick() {
  clearTimeout(FV.timer);
  const el = $("#fioView");
  if (el.hidden) return;
  const img = $("#fvImg"), msg = $("#fvMsg");
  if (typeof EMB !== "undefined" && EMB.shown) { fioStreamStop(img); FV.timer = setTimeout(fvTick, 1500); return; }   // Factory IO의 진짜 창이 이 자리에 붙어 있다(embed.js) — 찍지 않는다
  if (document.hidden || el.classList.contains("novid")) fioStreamStop(img);       // 화면을 숨겼으면(배치도만) 찍지 않는다
  else if (!FV.busy) {
    FV.busy = true;
    try {
      const w = Math.round(el.clientWidth * Math.min(2, devicePixelRatio || 1));
      FV.stream = await fioStreamSrc(img, w);
      $("#fvRate").hidden = FV.stream;
      const r = FV.stream ? await window.pywebview.api.fio_view_info() : await window.pywebview.api.fio_view(w);   // 영상일 때는 창이 있는지·크기만 가끔 묻는다
      if (r?.ok) { if (!FV.stream) img.src = r.src; img.hidden = false; msg.hidden = true; $("#fvInfo").textContent = FV.stream ? `영상${r.fps ? ` · 초당 ${Math.round(r.fps)}장` : ""}` : `${r.w}×${r.h}`; $("#fvInfo").title = `Factory IO 창 ${r.cw}×${r.ch}` + (r.cw > 2200 ? " — 창이 크면 찍는 데 오래 걸립니다. Factory IO 창을 작게 하면 더 부드럽습니다" : ""); FV.cw = r.cw; FV.ch = r.ch; }
      else { img.hidden = true; msg.hidden = false; msg.textContent = r?.error || "화면을 받지 못했습니다"; $("#fvInfo").textContent = ""; }
    } catch (e) { /* 다음에 다시 */ }
    FV.busy = false;
  }
  FV.timer = setTimeout(fvTick, FV.stream || $("#fioView img[hidden]") ? 2000 : +$("#fvRate").value);
}
/* 조작 단추: Factory IO의 제어 태그(Run·Pause·Reset·Camera Position)에 쓴다 — 장면에서 주소에 이어져 있는 것만 켜진다 */
function fvPaintCtl(state) {
  const has = (k) => FV.controls?.includes(k);
  $("#fvRun").disabled = !has("run"); $("#fvPause").disabled = !has("pause"); $("#fvReset").disabled = !has("reset");
  $("#fvCam").disabled = !has("camera"); $("#fvCamBox").classList.toggle("off", !has("camera"));
  if (state) FV.state = state;
  const st = FV.state || {}, running = st.running ?? st.run, paused = st.paused ?? st.pause;
  $("#fvRun").textContent = running ? "■ 정지" : "▶ 실행"; $("#fvRun").classList.toggle("on", !!running);
  $("#fvPause").textContent = paused ? "▶ 계속" : "⏸ 일시정지"; $("#fvPause").classList.toggle("on", !!paused);
  if (st.camera != null && document.activeElement !== $("#fvCam")) $("#fvCam").value = st.camera;
  $("#fvState").textContent = (!FV.controls?.length ? "" : running == null ? "" : paused ? "일시정지" : running ? "실행 중" : "정지")
    + (st.time_scale != null && running ? ` · ${+(st.time_scale / 100).toFixed(2)}배속` : "");   // 레지스터에는 100배로 온다(4배속 = 400)
  if (document.activeElement !== $("#fvSpeed")) $("#fvSpeed").value = String(S.settings.fio_speed || 4);
}
/* 재생 배속: 고르면 저장 + 지금 Factory IO에 맞춘다(읽을 수 있을 때), [배속 켜기/끄기] = B 키 한 번 */
$("#fvSpeed").addEventListener("change", async (e) => {
  const r = await api("fio_speed", +e.target.value);
  if (!r?.ok) return;
  S.settings.fio_speed = r.want;
  toast(r.note || (r.want > 1 ? `배속을 적용했습니다${r.now ? ` (지금 ${r.now}배)` : ""}` : "보통 속도(1배)로 돌렸습니다"), !!r.note, r.note ? 9000 : 3000);
  fvTick();
});
$("#fvSpeedTgl").addEventListener("click", async () => {
  const b = $("#fvSpeedTgl"); b.disabled = true;
  const r = await api("fio_speed_toggle");
  b.disabled = false;
  if (r?.ok) toast(r.now != null ? `지금 ${r.now}배속` : "배속 적용을 바꿨습니다 (B 키) — Factory IO 위쪽 스톱워치 표시를 확인하세요", false, 4000);
  fvTick();
});
async function fvLoadCtl() {
  $("#fvState").textContent = "제어 태그 조사 중…";
  const r = await api("fio_controls");
  FV.controls = r?.ok ? r.controls : [];
  let why = r?.ok ? r.why : r?.error || "";
  for (const id of ["fvRun", "fvPause"]) { const b = $("#" + id); b.dataset.tip ||= b.title; b.title = r?.opc ? "OPC로 연결하는 장면이라 앱에서는 누를 수 없습니다 — Factory IO 화면의 단추를 누르세요" : b.dataset.tip; }
  if (r?.opc) why = /붙어 있습니다/.test(why) ? "" : why.split(". ")[0];      // OPC로 잘 붙어 있으면 안내를 박아 두지 않는다(사용자: "계속 여기에 박아놓을 필요는 없는거 같은데") — 안 붙었을 때만 한 마디
  $("#fvWhy").hidden = !why;
  $("#fvWhy").classList.toggle("opc", !!r?.opc);                  // OPC로 붙은 장면: 고장이 아니라 안내(파란색)
  $("#fvWhy").innerHTML = why ? (r?.opc ? `ℹ ${esc(why)}` : `단추를 쓸 수 없는 이유: ${esc(why)}`) + (r?.scene_path && /이어져 있지 않습니다/.test(why) ? ` <button class="sp-mini" data-wire>앱이 대신 이어 주기</button>` : "") : "";
  FV.scenePath = r?.scene_path || "";
  fvPaintCtl(r?.state || {});
}
// '서버가 응답하지 않습니다'는 그 순간의 조사 결과 — 창이 열려 있으면 10초마다 다시 본다(Factory IO가 다시 열리는 중이었을 수 있다)
setInterval(() => { const w = $("#fvWhy"); if (w && !w.hidden && /응답하지 않습니다|아직 붙지|꺼져 있습니다/.test(w.textContent) && !$("#fioView")?.hidden) fvLoadCtl(); }, 10000);
async function fvCtl(action, value) {
  const r = await api("fio_control", action, value);
  if (!r?.ok) { toast(r?.error || "Factory IO에 쓰지 못했습니다", true); return; }
  if (r.device) toast(`${r.device}에 썼습니다 — 이 태그는 PLC 장치에 매핑돼 있어 프로그램이 다시 바꿀 수 있습니다`, false, 4000);
  setTimeout(fvCtlState, 350);
}
async function fvCtlState() {
  clearTimeout(FV.stTimer);
  if ($("#fioView").hidden) return;
  if (FV.controls?.length && !document.hidden) { try { const r = await window.pywebview.api.fio_ctl_state(); if (r?.state) fvPaintCtl(r.state); } catch (e) { /* 다음에 */ } }
  FV.stTimer = setTimeout(fvCtlState, 1500);
}
/* 마우스 조작(실험): 그림 위의 클릭·끌기·휠을 Factory IO 창 좌표로 바꿔 보낸다. 움직임은 모아서 40ms마다 한 번 */
function fvPoint(e) {
  const r = $("#fvImg").getBoundingClientRect();
  return { x: Math.round((e.clientX - r.left) / r.width * (FV.cw || r.width)), y: Math.round((e.clientY - r.top) / r.height * (FV.ch || r.height)) };
}
const fvButtons = (e) => (e.buttons & 1 ? "l" : "") + (e.buttons & 2 ? "r" : "") + (e.buttons & 4 ? "m" : "");
function fvSend(ev) {
  (FV.queue ||= []).push(ev);
  if (FV.sendTimer) return;
  FV.sendTimer = setTimeout(async () => {
    const q = FV.queue; FV.queue = []; FV.sendTimer = 0;
    const out = q.filter((x, i) => x.t !== "move" || q[i + 1]?.t !== "move");        // 이어진 움직임은 마지막 것만
    let r = null; try { r = await window.pywebview.api.fio_input(out); } catch (e) { /* 다음 것에서 */ }
    if (r && !r.ok && !FV.inputWarned) { FV.inputWarned = true; toast(r.error || "조작을 전달하지 못했습니다", true); }
  }, 40);
}
/* Factory IO 화면 창의 배치도: 이 프로젝트에 이어진 장면(매핑의 scene)의 설비 위치. 설비를 누르면 그 입출력(이 프로젝트의 PLC 장치)이 나오고,
   장치를 누르면 래더에서 그 장치를 쓰는 자리로, [이 설비로 묻기·고치기]는 AI 해설 패널에 '가리킨 설비'로 넘긴다. Factory IO는 가까운 저장 카메라로. */
const FVMAP = new LayoutMap($("#fvMap"), { onItem: (id) => { if (typeof qaPickItem === "function") qaPickItem(id); }, onPart: (i, e) => { if (typeof mvFlowPick === "function" && mvFlowPick(i)) return; fvPart(i); if (typeof qaPickPart === "function") qaPickPart(i, e); }, onBox: (list, e, sub) => qaPickBox(list, e, sub), onCam: (i) => fioCamera(i), onBlank: () => fvPart(null),
  onMenu: (ev) => mapMenu(FVMAP, ev, FV.layout?.path || "", $("#fvCamBar")._afterWire),
  onCamMove: (i, x, z) => camMoved(FVMAP, i, x, z, FV.layout?.path || ""), onCamAim: (x, z) => camAim(FVMAP, x, z),
  onPartMove: (i, x, z) => { if (typeof mvMoved === "function") mvMoved(i, x, z); } });
const FV_PART_HINT = "설비를 누르면 그 입출력과, 래더에서 쓰이는 자리를 볼 수 있습니다.";
async function fvMapLoad() {
  if ($("#fvMapBox").hidden) return;
  let r = null; try { r = await window.pywebview.api.project_layout(); } catch (e) { /* 아래 */ }
  FV.layout = r?.ok ? r.layout : null; FV.stamp = r?.stamp || 0;
  FVMAP.set(FV.layout);
  $("#fvMapName").textContent = r?.ok ? `배치도 — ${r.name}` : "배치도";
  $("#fvCamBar").innerHTML = FV.layout ? camBarHTML(FV.layout, r.cam_base, r.cam_tag !== false) : ""; camDirPaint();
  $("#fvCamBar").dataset.scene = FV.layout?.path || "";
  $("#fvCamBar")._afterWire = () => { fvLoadCtl(); fvMapLoad(); };
  $("#fvPart").textContent = r?.ok ? FV_PART_HINT : (r?.error || "배치도를 읽지 못했습니다");
  if (!r?.ok && P.proj) $("#fvPart").insertAdjacentHTML("beforeend", ` <button class="ask" data-fvscene title="이 프로젝트에 Factory IO 장면 파일(.factoryio)을 이어 준다 — 배치도·공정 설계·QA가 그 장면을 쓴다. 한 번 이으면 기억한다">장면 파일 잇기…</button>`);
  fvMapLive();
}
/* 장면 파일이 바뀌면(사용자가 Factory IO에서 설비를 옮기고·넣고·빼고 저장) 배치도와 흐름을 다시 읽는다 — 사용자: "유저가 직접 공장 구조 바꿨는데 배치도에 적용이 안됨"
   (예전엔 배치도를 창을 열 때 한 번만 읽었다). 설비를 옮기는 중·흐름을 그리는 중이면 끝난 뒤에. */
setInterval(async () => {
  if (!FV.layout || !FV.stamp || FV.reloading || document.hidden || $("#fvMapBox")?.hidden) return;
  if ((typeof MV !== "undefined" && (MV.edit || Object.keys(MV.moves || {}).length)) || FVMAP.mf?.draw2 || FVMAP.mf?.edit) return;
  let r = null; try { r = await window.pywebview.api.scene_stamp(); } catch (e) { return; }
  if (!r?.stamp || r.stamp === FV.stamp) return;
  FV.reloading = true;
  try {
    const before = FV.layout.parts?.length || 0;
    await fvMapLoad();
    if (typeof mvFlowLoad === "function") { if (FVMAP.mf) FVMAP.mf.data = null; await mvFlowLoad(true); }
    const n = (FV.layout?.parts?.length || 0) - before;
    toast(`Factory IO 장면이 바뀌어 배치도를 다시 읽었습니다${n ? ` (설비 ${n > 0 ? "+" : ""}${n})` : ""}`, false, 5000);
  } finally { FV.reloading = false; }
}, 3000);
function fvPart(i) {
  const box = $("#fvPart");
  if (i == null) { box.textContent = FV_PART_HINT; FV.part = null; return; }
  const p = FVMAP.select(i); if (!p) return;
  FV.part = p;
  const used = (d) => !!d && !!P.proj && (tutorIndex().byDev.get(devKey(d)) || []).length > 0;
  box.innerHTML = `<b>${esc(p.group || p.prefab)}</b><small>${esc(p.prefab)}</small>`
    + (p.tags.length ? p.tags.map((t) => `<button class="tg ${used(t.device) ? "" : "no"}" data-dev="${esc(t.device)}" data-t="${t.table}" data-addr="${t.addr}" title="${t.device ? (used(t.device) ? "래더에서 이 장치를 쓰는 자리로" : "래더가 이 장치를 쓰지 않습니다") : "이 프로젝트의 I/O 매핑에 없는 주소"}">${esc(t.device || "주소 " + t.addr)} ${esc(t.name.split("|").pop().trim())}</button>`).join("") : `<span class="sp-hint">이어진 입출력 없음</span>`)
    + `<button class="ask" data-fvopts title="이 설비의 입출력 조작 · Factory IO 장면 설정 · 설계에서 하는 일 · 이어진 센서·설비를 한 창에서 본다">⚙ 옵션·연결 보기</button>`
    + `<button class="ask" data-fvask title="AI 해설(학습)에서 이 설비에 대해 묻는다">이 설비로 묻기</button>`;
  if (camAuto()) camGoPart(FVMAP, p);
  if (typeof partOpen === "function") partOpen(i);              // 설비 창(partwin.js): 그 설비의 옵션 전부 + 이어진 센서·설비
}
function tutorFocus(f) {                                    // 배치도에서 가리킨 설비 → 다음 질문·문제 고치기에 같이 간다
  Tutor.focus = f;
  const el = $("#tutorFocus"); el.hidden = !f;
  if (f) el.innerHTML = `<span title="${esc(f.text)}">가리킨 설비: <b>${esc(f.label)}</b> — 이 설비에 대해 묻거나 문제를 적으세요</span><button title="가리킨 설비 지우기">✕</button>`;
}
$("#tutorFocus").addEventListener("click", (e) => { if (e.target.closest("button")) tutorFocus(null); });
$("#fvPart").addEventListener("click", async (e) => {
  if (e.target.closest("[data-fvopts]")) { if (FV.part) partOpen(FV.part.i, true); return; }
  if (e.target.closest("[data-fvscene]")) {                   // 장면이 안 이어진 프로젝트(다른 데서 만든 .gxw 등)에 장면을 잇는다
    const remap = confirm("I/O 매핑도 고르는 장면의 태그대로 바꿀까요?\n\n· [확인] 이 래더가 그 장면에서 만든 것(X0·Y20… 이 장면 주소 순)일 때\n· [취소] 매핑은 그대로 두고 장면만 잇기");
    const r = await api("project_set_scene", null, remap);
    if (r?.ok && !r.cancel) { toast(`장면을 이었습니다 — ${r.scene.split(/[\\/]/).pop()}` + (r.has_design ? " · 저장해 둔 공정 설계가 있어 QA·설계 고치기를 쓸 수 있습니다" : ""), false, 8000); fvLoadCtl(); fvMapLoad(); designCheck(); }
    return;
  }
  const tg = e.target.closest(".tg"), ask = e.target.closest("[data-fvask]");
  if (tg && !tg.classList.contains("no")) { const i = tutorIndex().byDev.get(devKey(tg.dataset.dev))?.[0]; if (i != null) tutorGoInstr(i); }
  if (ask && FV.part) {
    const p = FV.part;
    tutorFocus({ label: p.group || p.prefab, text: `${p.group || "-"} · ${p.prefab} (배치도 좌표 ${p.x.toFixed(1)}, ${p.z.toFixed(1)}): ` + (p.tags.map((t) => `${t.device || "주소" + t.addr}=${t.name}`).join(", ") || "이어진 입출력 없음") });
    await openTutor(); $("#tutorInput").focus();
  }
});
async function fvMapLive() {
  clearTimeout(FV.mapTimer);
  if ($("#fioView").hidden || $("#fvMapBox").hidden || !FV.layout) return;
  if (!document.hidden) {
    try {
      const r = await window.pywebview.api.scene_live();
      FVMAP.live(r?.ok ? r.live : null);
      if (r?.ok) $$("#fvPart .tg").forEach((b) => b.classList.toggle("on", (b.dataset.t === "inputs" || b.dataset.t === "outputs") && !!r.live[b.dataset.t]?.[+b.dataset.addr]));
      FV.mapOk = !!r?.ok;
    } catch (e) { /* 다음에 */ }
  }
  FV.mapTimer = setTimeout(fvMapLive, FV.mapOk ? 700 : 3000);
}
function fvMapToggle(on) {
  const box = $("#fvMapBox"), show_ = on ?? box.hidden, el = $("#fioView");
  if (!show_ && el.classList.contains("novid")) { el.classList.remove("novid"); $("#fvVidBtn").classList.add("on"); lsSet("gx_fio_vid", "1"); }      // 배치도를 끄면 화면은 다시 보인다(둘 다 숨길 수는 없다)
  box.hidden = !show_; el.classList.toggle("withmap", show_); $("#fvMapBtn").classList.toggle("on", show_);
  lsSet("gx_fio_map", show_ ? "1" : "0");
  if (show_) { if (el.getBoundingClientRect().height < 520 && !fvSaved().w) el.style.height = "620px"; fvMapLoad(); } else clearTimeout(FV.mapTimer);
}
/* 배치도만 보기 · 배치도 높이(사용자: "이것도 배치도만 보게 할 수 있도록 만들고, 크기 조절도 가능하게"): [화면] `#fvVidBtn`을 끄면 영상을 숨기고(찍지도 않는다) 배치도가 창을 채운다.
   둘 다 볼 때는 사이의 `#fvSplit`을 끌어 배치도 높이를 정한다(localStorage gx_fio_vid · gx_fio_maph). 창 자체는 머리를 끌어 옮기고 모서리로 크기를 바꾼다. */
function fvVideo(on) {
  const el = $("#fioView");
  el.classList.toggle("novid", !on); $("#fvVidBtn").classList.toggle("on", on); lsSet("gx_fio_vid", on ? "1" : "0");
  if (!on && $("#fvMapBox").hidden) fvMapToggle(true);        // 둘 다 숨길 수는 없다
  fvMapHeight(); fvTick();
}
function fvMapHeight(h) {                                    // 배치도 높이 — 끌어 정한 값(px)을 **창 높이의 비율**로 기억한다(gx_fio_mapr — 창 크기·QA에 붙은 자리·다른 파일이 달라도 같은 비율). 화면을 숨겼거나 정한 적이 없으면 저절로
  const el = $("#fioView"), box = $("#fvMapBox"), novid = el.classList.contains("novid");
  if (h !== undefined) { lsSet("gx_fio_mapr", h && el.clientHeight ? (h / el.clientHeight).toFixed(4) : ""); lsSet("gx_fio_maph", ""); }
  let r = +lsGet("gx_fio_mapr") || 0;
  const old = +lsGet("gx_fio_maph") || 0;                    // 예전 판이 px로 적어 둔 것 — 지금 창 높이로 비율로 바꾼다
  if (!r && old && el.clientHeight > 200) { r = Math.min(0.85, old / el.clientHeight); lsSet("gx_fio_mapr", r.toFixed(4)); lsSet("gx_fio_maph", ""); }
  box.style.flex = novid ? "1 1 auto" : r ? `0 0 ${(r * 100).toFixed(2)}%` : "";
}
/* 창 크기를 네 변·네 귀퉁이로(사용자: "factory io 화면 보기 창의 가로세로 길이를 자유롭게") — CSS resize는 오른쪽 아래 귀퉁이 하나뿐인데
   그 자리를 진짜 화면(embed.js — Factory IO 창이 .fv-body 위에 올라앉는다)이 덮어 잡을 수 없었다. 손잡이는 창 둘레의 테두리(padding) 위에만 있어 .fv-body와 겹치지 않는다. */
function fvResizers(el) {
  const MINW = 260, MINH = 170;
  for (const d of ["n", "s", "e", "w", "ne", "nw", "se", "sw"]) {
    const h = document.createElement("div");
    h.className = `fv-rz fv-rz-${d}`; h.title = "끌어서 창 크기 바꾸기";
    el.appendChild(h);
    let st = null;
    h.addEventListener("pointerdown", (e) => {
      if (document.body.classList.contains("qa-dock") || e.button !== 0) return;
      e.preventDefault(); e.stopPropagation();
      const r = el.getBoundingClientRect();
      Object.assign(el.style, { left: r.left + "px", top: r.top + "px", width: r.width + "px", height: r.height + "px", right: "auto", bottom: "auto" });
      st = { x: e.clientX, y: e.clientY, l: r.left, t: r.top, w: r.width, h: r.height };
      h.setPointerCapture(e.pointerId); document.body.classList.add("fv-resizing");
    });
    h.addEventListener("pointermove", (e) => {
      if (!st) return;
      const dx = e.clientX - st.x, dy = e.clientY - st.y, s = {};
      if (d.includes("e")) s.width = Math.max(MINW, Math.min(innerWidth - st.l, st.w + dx));
      if (d.includes("s")) s.height = Math.max(MINH, Math.min(innerHeight - st.t, st.h + dy));
      if (d.includes("w")) { const w = Math.max(MINW, Math.min(st.l + st.w, st.w - dx)); s.width = w; s.left = st.l + st.w - w; }
      if (d.includes("n")) { const hh = Math.max(MINH, Math.min(st.t + st.h, st.h - dy)); s.height = hh; s.top = st.t + st.h - hh; }
      for (const k in s) el.style[k] = Math.round(s[k]) + "px";
    });
    const end = () => { if (!st) return; st = null; document.body.classList.remove("fv-resizing"); fvSave(); };
    h.addEventListener("pointerup", end); h.addEventListener("pointercancel", end);
  }
}
function fvMouseOn() { return false; }                      // 마우스 조작(실험)은 뺐다 — 이 창은 보기·카메라·실행/일시정지·새로 고침만(사용자: "디테일한 설비 설정, 이동을 하지는 않을 거니까")
/* 떠 있는 Factory IO 화면 창 밖(래더 등 화면 · 해설 패널 · 단계 막대 …)을 누르면 창을 접는다(사용자: "factory io화면 밖을 누르면 그냥 … 접는걸로") — 다시 열기는 도구 모음의 [Factory IO 화면].
   도구 모음·메뉴(RUN 등)와 떠 있는 다른 창·대화 창을 누르는 것은 빼고, QA에 붙어 있을 때(qa-dock)도 하지 않는다. */
const FV_OUT = "main, #tutorPane, #navPane, #devPanel, #flowBar, #flowHint, #tabs";
document.addEventListener("pointerdown", (e) => {
  const el = $("#fioView");
  if (!el || el.hidden || document.body.classList.contains("qa-dock")) return;
  if (!e.target.closest?.("#fioView, #mapFloat, #partWin, #flowEd, dialog, .ctx-menu") && e.target.closest?.(FV_OUT)) fvToggle(false);
}, true);
function fvToggle(on) {
  const el = $("#fioView"), show_ = on ?? el.hidden;
  el.hidden = !show_; $("#fioBtn").classList.toggle("on", show_);
  if (show_ && !el.style.left) el.style.right = ($("#tutorPane").hidden ? 18 : $("#tutorPane").offsetWidth + 26) + "px";   // 옮긴 적이 없으면 해설 패널을 가리지 않는 자리에
  if (show_) { fvTick(); fvLoadCtl().then(fvCtlState); if (lsGet("gx_fio_map") === "1") fvMapToggle(true); } else { clearTimeout(FV.timer); clearTimeout(FV.stTimer); clearTimeout(FV.mapTimer); fioStreamStop($("#fvImg")); }
  fvSave(); renderMenubar();
}
(() => {
  let st = {}; try { st = JSON.parse(lsGet("gx_fio_view") || "{}"); } catch (e) { /* 처음 */ }
  const el = $("#fioView");
  if (st.w) Object.assign(el.style, { width: st.w + "px", height: st.h + "px" });
  if (st.x != null) Object.assign(el.style, { left: Math.max(0, Math.min(innerWidth - 120, st.x)) + "px", top: Math.max(0, Math.min(innerHeight - 60, st.y)) + "px", right: "auto", bottom: "auto" });
  if (st.rate) $("#fvRate").value = st.rate;
  dragBy($(".fv-head", el), el);
  fvResizers(el);
  el.addEventListener("mouseup", fvSave);
  $("#fvRate").addEventListener("change", () => { fvSave(); fvTick(); });
  $("#fvClose").addEventListener("click", () => fvToggle(false));
  $("#fvRun").addEventListener("click", () => fvCtl("run", !(FV.state?.running ?? FV.state?.run)));
  $("#fvPause").addEventListener("click", () => fvCtl("pause", !(FV.state?.paused ?? FV.state?.pause)));
  $("#fvReset").addEventListener("click", () => fvCtl("reset"));
  $("#fvCam").addEventListener("change", (e) => fvCtl("camera", +e.target.value || 0));
  $("#fvReload").addEventListener("click", () => { fvLoadCtl(); fvMapLoad(); });
  $("#fvWhy").addEventListener("click", (e) => { if (e.target.closest("[data-wire]")) wireControls(FV.scenePath, () => { fvLoadCtl(); fvMapLoad(); }); });
  $("#fvMapBtn").addEventListener("click", () => fvMapToggle());
  $("#fvVidBtn").addEventListener("click", () => fvVideo($("#fioView").classList.contains("novid")));
  if (lsGet("gx_fio_vid") === "0") { $("#fioView").classList.add("novid"); $("#fvVidBtn").classList.remove("on"); }
  fvMapHeight();
  (() => {                                                    // 배치도와 화면 사이를 끌어 높이 나누기
    const sp = $("#fvSplit"); let st = null;
    sp.addEventListener("pointerdown", (e) => { e.preventDefault(); e.stopPropagation(); st = { y: e.clientY, h: $("#fvMapBox").getBoundingClientRect().height }; sp.setPointerCapture(e.pointerId); });
    sp.addEventListener("pointermove", (e) => { if (st) fvMapHeight(Math.max(120, Math.min($("#fioView").clientHeight - 140, st.h + e.clientY - st.y))); });
    sp.addEventListener("pointerup", () => { st = null; });
    sp.addEventListener("dblclick", () => fvMapHeight(0));
    sp.addEventListener("mousedown", (e) => e.stopPropagation());
  })();
  $("#fvMapRot").addEventListener("click", () => mapTurn(true, false));
  $("#fvMapFlip").addEventListener("click", () => mapTurn(false, true));
  $("#fvMapFit").addEventListener("click", () => FVMAP.fit());
  camBarBind($("#fvCamBar"));
  $("#fvMouse").checked = lsGet("gx_fio_mouse") === "1"; el.classList.toggle("mouse", $("#fvMouse").checked);
  $("#fvMouse").addEventListener("change", (e) => { lsSet("gx_fio_mouse", e.target.checked ? "1" : "0"); el.classList.toggle("mouse", e.target.checked); FV.inputWarned = false; });
  const img = $("#fvImg"), DOWN = ["ldown", "mdown", "rdown"], UP = ["lup", "mup", "rup"];
  img.addEventListener("pointerdown", (e) => { if (!fvMouseOn()) return; e.preventDefault(); img.setPointerCapture(e.pointerId); fvSend({ t: DOWN[e.button] || "ldown", ...fvPoint(e), b: fvButtons(e) }); });
  img.addEventListener("pointermove", (e) => { if (fvMouseOn()) fvSend({ t: "move", ...fvPoint(e), b: fvButtons(e) }); });
  img.addEventListener("pointerup", (e) => { if (fvMouseOn()) fvSend({ t: UP[e.button] || "lup", ...fvPoint(e), b: fvButtons(e) }); });
  img.addEventListener("wheel", (e) => { if (!fvMouseOn()) return; e.preventDefault(); fvSend({ t: "wheel", ...fvPoint(e), d: -Math.sign(e.deltaY) * 120 }); }, { passive: false });
  img.addEventListener("contextmenu", (e) => fvMouseOn() && e.preventDefault());
  $("#fioBtn").addEventListener("click", () => fvToggle());
  document.addEventListener("visibilitychange", () => !document.hidden && fvTick());
  if (st.open) setTimeout(() => fvToggle(true), 800);
})();
const visionNote = (v) => !v?.sent ? "" : `<div class="vision-note">${v.error ? "Factory IO 화면은 AI가 받지 못했습니다 — " + esc(String(v.error).slice(0, 140)) : "Factory IO 화면 캡처도 함께 보았습니다"}</div>`;

/* ---------------- 문제 고치기 ----------------
   Factory IO에서 본 문제를 적으면 AI가 기록(장치가 바뀐 순간)과 래더에서 원인을 찾아 회로 단위 수정안을 낸다(파이썬 fixer.py).
   기본은 전/후를 보고 [적용]. [자동 적용]이 켜져 있으면 바로 넣고, 몇 초 뒤 고쳐졌는지 확인해 안 됐으면 다시(최대 FIX_ROUNDS번). */
const FIX_ROUNDS = 3, FIX_WAIT = 8000;
const ACT_KO = { replace: "바꿈", insert_before: "앞에 넣음", delete: "지움" };
async function fixRefresh() { const r = await api("init"); if (r?.project) { if (L.changed) toast("변환하지 않은 편집은 사라졌습니다", true, 4000); refreshProject(r.project); } }
async function fixPollUntil(id) {
  for (;;) {
    const r = await api("fix_poll", id);
    if (!r?.ok || r.state !== "working") return r;
    await new Promise((res) => setTimeout(res, 500));
  }
}
function fixRender(body, r, id) {
  const p = r.plan, st = (cls, t) => `<span class="fix-state ${cls}">${esc(t)}</span>`;
  let h = "";
  if (p.fixed === true) h += st("ok", "✔ 기록으로 보아 고쳐졌습니다");
  if (p.fixed === false) h += st("bad", "아직 고쳐지지 않았습니다 — 다음 수정안");
  if (p.cause) h += `<h5>원인</h5><div class="tutor-a">${esc(p.cause)}</div>`;
  if (p.diff.length) h += `<h5>고칠 곳 — ${esc(p.summary || "")}</h5>` + p.diff.map((d) => `<div class="fix-diff"><header><span class="steplink" data-step="${d.step}">스텝 ${d.step}</span><b>${ACT_KO[d.action] || d.action}</b></header>${d.before && d.action !== "insert_before" ? `<pre class="del">${esc(d.before)}</pre>` : ""}${d.after ? `<pre class="add">${esc(d.after)}</pre>` : ""}${d.why ? `<div class="why">${esc(d.why)}</div>` : ""}</div>`).join("");
  const w = Object.entries(p.writes || {});
  if (w.length) h += `<h5>값 쓰기</h5><div class="tutor-a">${esc(w.map(([d, v]) => `${d} ← ${v === true ? "ON" : v === false ? "OFF" : v}`).join(", "))}</div>`;
  if (p.scene_advice) h += `<h5>Factory IO 장면에서 직접 손볼 것</h5><div class="tutor-a">${esc(p.scene_advice)}</div>`;
  const warn = [...(p.errors || []), ...(p.problems || [])];
  if (warn.length) h += `<h5>걸린 것</h5><div class="tutor-a err">${esc(warn.join("\n"))}</div>`;
  h += visionNote(p.vision);
  h += `<div class="fix-acts">${p.can_apply ? `<button class="btn primary small" data-fixapply="${id}">적용</button><button class="btn small" data-fixdrop>버리기</button>` : p.fixed === true ? "" : st("", p.errors?.length ? "검사에 걸려 적용할 수 없습니다" : "고칠 것을 내지 않았습니다 — 문제를 더 자세히 적거나 한 번 더 돌려 기록에 남겨 보세요")}</div>`;
  body.innerHTML = h;
  $$(".tutor-a", body).forEach((a) => !a.classList.contains("err") && tutorLinkify(a));
}
async function fixAsk(problem, verifyOf = null, card = null) {
  if (Tutor.busy) return;
  if (!card) {
    card = { el: tutorCard("문제 고치기", "", ""), topic: "process", turns: [], fix: true };
    card.el.classList.add("fix-card");
    const q = document.createElement("div"); q.className = "fix-problem"; q.style.whiteSpace = "pre-wrap"; q.textContent = shown || problem; card.el.append(q);
    Tutor.cards.unshift(card);
  }
  const body = document.createElement("div"); body.className = "fix-body";
  body.innerHTML = `<span class="spin"></span> ${verifyOf ? "고쳐졌는지 기록을 보는 중…" : "기록과 래더에서 원인을 찾는 중…"}`;
  card.el.append(body);
  Tutor.busy = "fix"; tutorButtons();
  const s = await api("fix_start", verifyOf ? { verify_of: verifyOf } : { problem, focus: Tutor.focus?.text });
  const r = s?.ok ? await fixPollUntil(s.id) : s;
  Tutor.busy = null; tutorButtons();
  if (!r?.ok || r.state === "error") { body.innerHTML = `<div class="tutor-a err">${esc(r?.error || "실패했습니다")}</div>`; return; }
  fixRender(body, r, s.id);
  card.fixId = s.id; card.round = r.round;
  if ($("#fixAuto").checked && r.plan.can_apply) fixApply(s.id, card, body);
}
async function fixApply(id, card, body) {
  const acts = $(".fix-acts", body);
  const r = await api("fix_apply", id);
  if (!r?.ok) { acts.innerHTML = `<span class="fix-state bad">${esc(r?.error || "적용하지 못했습니다")}</span>`; return; }
  $("#fixUndo").disabled = false;
  acts.innerHTML = `<span class="fix-state ok">✔ 적용했습니다 (${r.steps}스텝)</span><button class="btn small" data-fixverify="${id}">고쳐졌는지 확인</button>`;
  fixRefresh();
  if ($("#fixAuto").checked && (card.round || 0) < FIX_ROUNDS - 1) {
    const note = document.createElement("span"); note.className = "fix-state"; note.textContent = ` ${FIX_WAIT / 1000}초 뒤 자동으로 확인합니다…`; acts.append(note);
    setTimeout(() => { if ($("#fixAuto").checked && card.fixId === id) { note.remove(); fixAsk("", id, card); } }, FIX_WAIT);
  }
}
/* 돌려 본 뒤 설계 고치기(파이썬 flowauto.fix_design): 본 문제 + 그때의 기록 → AI가 설계의 고칠 곳만 낸다 → 앱이 설계에 입혀 래더를 다시 만든다 → [적용]하면 프로그램을 바꿔 넣고 설계를 저장.
   [문제 고치기]는 래더를 직접 고친다(설계에서 다시 만들면 사라진다) — 이쪽은 수정이 설계에 남는다. 이 프로젝트의 장면에 공정 설계가 저장돼 있을 때만 단추가 보인다(designCheck). */
async function designCheck() {
  let r = null; try { r = P.proj ? await window.pywebview.api.design_info() : null; } catch (e) { /* 예전 판의 파이썬 */ }
  const b = $("#designSend");
  b.hidden = !r?.has;
  /* AI 해설 = 학습용(설명만), QA 세션 = 공장용(도구를 쥔 AI) — 역할을 겹치지 않는다(사용자 2026-12-07). QA 밖의 입력칸은 늘 해설 AI에게 간다 */
  if (QA.on && r?.has && typeof qaAgentSync === "function") qaAgentSync();
  const ab = $("#assumeBtn"); Tutor.assumed = r?.has ? (r.assumed || []) : [];
  ab.hidden = !Tutor.assumed.length; ab.textContent = `분류·설정 정하기 (${Tutor.assumed.filter((a) => !a.answered).length || "✓"})`;
  if (r?.has) b.title = `돌려 본 뒤: 적은 문제를 AI가 기록에서 찾아 공정 설계(${r.scene} — 단계 ${r.steps}개${r.lines ? `, 병렬 줄 ${r.lines}개` : ""})를 고치고, 고친 설계로 래더를 다시 만든다 — 수정이 설계에 남는다 (Ctrl+Shift+Enter)`;
}
function designRender(body, r, id) {
  const p = r.plan, st = (cls, t) => `<span class="fix-state ${cls}">${esc(t)}</span>`;
  // 맨 위: 지금 상태(사용자: 수정안 카드를 보고 "이러면 고쳐진 건가?" — 적용 단추가 긴 글 아래에 있어 안 보였다). 수정안은 **적용을 눌러야** 래더에 들어간다.
  let h = `<div class="fix-acts design-top ${p.can_apply ? "todo" : ""}">${p.can_apply ? `<b>아직 적용되지 않았습니다</b> — 아래 수정안을 보고 누르세요 <button class="btn primary small" data-designapply="${id}">설계에 적용하고 래더 다시 만들기 (${p.steps}스텝)</button><button class="btn small" data-fixdrop>버리기</button>`
    : st("", p.errors?.length ? "검사에 걸려 적용할 수 없습니다" : "설계에서 고칠 것을 찾지 못했습니다")}</div>`;
  if (p.cause) h += `<h5>원인</h5><div class="tutor-a">${esc(p.cause)}</div>`;
  if (p.summary || p.diff.length) h += `<h5>설계에서 고칠 곳${p.ops ? ` (${p.ops}군데)` : ""}</h5>` + (p.summary ? `<div class="tutor-a">${esc(p.summary)}</div>` : "")
    + (p.diff.length ? `<details class="design-diffbox"><summary>바뀌는 줄 ${p.diff.length}개 보기 (－ 지워짐 · ＋ 새로)</summary><div class="design-diff">${p.diff.map((ln) => `<div class="${ln[0] === "+" ? "add" : "del"}">${esc(ln[0] === "+" ? "＋ " : "－ ")}${esc(ln.slice(1))}</div>`).join("")}</div></details>` : "");
  h += sceneSetHTML(p.scene);
  if (p.cannot) h += `<h5>설계로는 못 고치는 것</h5><div class="tutor-a">${esc(p.cannot)} <span class="sp-hint">— 이런 것은 [문제 고치기]로 래더를 직접 고치거나 Factory IO 장면을 손봐야 합니다.</span></div>`;
  if (p.errors?.length) h += `<h5>걸린 것</h5><div class="tutor-a err">${esc(p.errors.join("\n"))}</div>`;
  if (p.hand_edits && p.can_apply) h += `<div class="fix-state bad">지금 래더에는 설계에 없는 수정(손으로 고쳤거나 [문제 고치기]로 넣은 것)이 있습니다 — 적용하면 설계에서 다시 만든 래더로 바뀌어 그 수정은 사라집니다([되돌리기]로 복구할 수 있습니다).</div>`;
  h += visionNote(p.vision ? { sent: true, error: p.vision } : null);
  body.innerHTML = h;
  $$(".tutor-a", body).forEach((a) => !a.classList.contains("err") && tutorLinkify(a));
}
/* 돌려 본 뒤 QA에서 묻기(사용자: "뭘 분류할지는 AI가 임의로 정해서 일단 짜 놓고 … 완성 후 QA 과정에서 유저에게 물어 설정"):
   AI가 임의로 정했던 것(설계의 ui.assumed — design_info의 assumed)을 카드로 보여 주고, 바꾼 값만 design_fix_start의 answers로 → 설계 고치기와 같은 흐름(수정안 → 적용 → 래더 다시 만들기) */
function assumeOpen() {
  if (Tutor.busy) return;
  const qs = Tutor.assumed || []; if (!qs.length) return;
  const card = { el: tutorCard("분류·설정 정하기", "", ""), topic: "process", turns: [], fix: true };
  card.el.classList.add("fix-card"); Tutor.cards.unshift(card);
  const body = document.createElement("div"); body.className = "fix-body assume";
  body.innerHTML = `<div class="sp-hint">래더를 만들 때 AI가 임의로 정한 것입니다. 공장이 도는 것을 본 뒤, 바꾸고 싶은 것만 값을 고쳐 [이 값으로 설계 고치기]를 누르세요 — 설계와 래더가 그 값으로 바뀝니다.</div>`
    + qs.map((q, i) => `<div class="sc-q" data-q="${i}"><label>${esc(q.q)}${q.answered ? ` <span class="sc-qline">정함</span>` : ""}</label>${scQInput(q)}
        <div class="sc-qwhere tutor-a">${(q.devs || []).map((d) => esc(d)).join(" ")}${q.hint ? ` <span class="sp-hint">${esc(q.hint)}</span>` : ""}</div></div>`).join("")
    + `<div class="fix-acts"><button class="btn primary small" data-assumesend>이 값으로 설계 고치기</button><button class="btn small" data-fixdrop>닫기</button></div>`;
  card.el.append(body);
  $$(".tutor-a", body).forEach((a) => tutorLinkify(a));                       // 장치 이름 → 래더에서 그 장치를 쓰는 자리
  card.el.scrollIntoView({ block: "nearest" });
}
function assumeSend(body) {
  const answers = [], lines = [];
  $$(".sc-q", body).forEach((el) => { const a = $("[data-qa]", el), v = a.value.trim(), i = +el.dataset.q; if (v && v !== a.dataset.was) { answers.push({ i, value: v }); lines.push(`${Tutor.assumed[i].q} → ${v}`); } });
  if (!answers.length) { toast("바꾼 값이 없습니다 — 고칠 값을 바꾸세요", true); return; }
  const extra = $("#tutorInput").value.trim(); $("#tutorInput").value = ""; syncClear($("#tutorInput"));
  designAsk(extra, answers, lines.join("\n") + (extra ? "\n" + extra : ""));
}
async function designAsk(problem, answers = null, shown = null) {
  if (Tutor.busy) return;
  const card = { el: tutorCard("설계 고치기", "", ""), topic: "process", turns: [], fix: true };
  card.el.classList.add("fix-card");
  const q = document.createElement("div"); q.className = "fix-problem"; q.textContent = problem; card.el.append(q);
  Tutor.cards.unshift(card);
  const body = document.createElement("div"); body.className = "fix-body";
  body.innerHTML = `<span class="spin"></span> 기록에서 어느 단계에서 멈췄는지 보고 설계를 고치는 중… (1분쯤 걸릴 수 있습니다)`;
  card.el.append(body);
  Tutor.busy = "fix"; tutorButtons();
  const s = await api("design_fix_start", { problem, focus: Tutor.focus?.text, answers: answers || [] });
  let r = s;
  while (r?.ok && s?.id) { r = await api("design_fix_poll", s.id); if (!r?.ok || r.state !== "working") break; await new Promise((res) => setTimeout(res, 600)); }
  Tutor.busy = null; tutorButtons();
  if (!r?.ok || r.state === "error") { body.innerHTML = `<div class="tutor-a err">${esc(r?.error || "실패했습니다")}</div>`; return; }
  designRender(body, r, s.id);
}
$("#assumeBtn").addEventListener("click", assumeOpen);
$("#tutorList").addEventListener("click", (e) => { const b = e.target.closest("[data-assumesend]"); if (b) assumeSend(b.closest(".fix-body")); });
$("#designSend").addEventListener("click", () => {
  const input = $("#tutorInput"), q = input.value.trim();
  if (!P.proj) { toast("먼저 프로젝트를 여세요"); return; }
  if (!q) { toast("Factory IO에서 본 문제를 적으세요 (예: 부품이 가공기 앞에서 멈춰서 안 들어간다)"); input.focus(); return; }
  if (Tutor.busy) return;
  input.value = ""; syncClear(input); designAsk(q);
});
$("#tutorList").addEventListener("click", async (e) => {
  const ap = e.target.closest("[data-designapply]"); if (!ap) return;
  const acts = ap.closest(".fix-acts");
  ap.disabled = true;
  const r = await api("design_fix_apply", ap.dataset.designapply);
  if (!r?.ok) { acts.innerHTML = `<span class="fix-state bad">${esc(r?.error || "적용하지 못했습니다")}</span>`; return; }
  $("#fixUndo").disabled = false;
  acts.classList.remove("todo");
  sceneSetAfter(r);
  acts.innerHTML = `<span class="fix-state ok">✔ 적용했습니다 — 설계를 고치고 래더를 다시 만들어 넣었습니다 (${r.steps}스텝).</span> <span class="sp-hint">단계가 끼워졌으면 지금 단계 번호가 어긋날 수 있습니다 →</span> <button class="btn small" data-qareset title="줄마다 단계를 0으로 돌리고 Factory IO를 껐다 켜서(장면이 처음 상태로) 처음부터 다시 돌린다">처음부터 다시 돌리기</button>`;
  fixRefresh();
});
$("#fixSend").addEventListener("click", () => {
  const input = $("#tutorInput"), q = input.value.trim();
  if (!P.proj) { toast("먼저 프로젝트를 여세요"); return; }
  if (!q) { toast("Factory IO에서 본 문제를 적으세요 (예: 상자가 푸셔 앞에서 안 멈추고 지나간다)"); input.focus(); return; }
  if (Tutor.busy) return;
  input.value = ""; syncClear(input); fixAsk(q);
});
$("#tutorList").addEventListener("click", async (e) => {
  const card = Tutor.cards.find((c) => c.el === e.target.closest(".tutor-card"));
  const ap = e.target.closest("[data-fixapply]"), vf = e.target.closest("[data-fixverify]");
  if (ap && card) fixApply(ap.dataset.fixapply, card, ap.closest(".fix-body"));
  else if (vf && card) { vf.disabled = true; fixAsk("", vf.dataset.fixverify, card); }
  else if (e.target.closest("[data-fixdrop]")) e.target.closest(".fix-acts").innerHTML = `<span class="fix-state">버렸습니다</span>`;
});
/* ---------------- 자동 시운전 ----------------
   래더를 Factory IO에 붙여 돌려 보고(파이썬 trial.py), 시작 지점 센서가 켜진 뒤 끝 지점 센서가 켜지는지 본다. 안 되면 그동안의 기록과 화면을 AI에게 주고
   고친 것을 바로 적용해 다시 돌린다(최대 횟수까지). 진행은 이 카드에 번마다 적히고, [멈춤]으로 언제든 끝낸다. 끝나면 [처음 래더로 되돌리기]. */
const TR = { card: null, timer: 0 };
async function trialOpen() {
  if (!P.proj) { toast("먼저 프로젝트를 여세요"); return; }
  await openTutor();
  const info = await api("trial_info");
  if (!info?.ok) return;
  if (info.running) { trialWatch(TR.card || trialCard()); return; }
  const card = trialCard();
  const opts = (sel, none) => (none ? `<option value="">${none}</option>` : "") + info.inputs.map((x) => `<option value="${esc(x.dev)}" ${x.dev === sel ? "selected" : ""}>${esc(x.dev)} ${esc(x.name)}</option>`).join("");
  card.body.innerHTML = `<div class="trial-form">
    <label><span>시작 지점</span><select data-tr="start">${opts(info.start, "없음 — 운전을 시작한 때부터 잰다")}</select></label>
    <label><span>끝 지점</span><select data-tr="end">${opts(info.end, "고르세요")}</select></label>
    <label><span>시작 버튼</span><select data-tr="start_btn">${opts(info.start_btn, "없음 — 래더가 스스로 시작")}</select></label>
    <label><span>제한 시간</span><input type="number" data-tr="timeout" min="3" max="900" value="60"> 초 안에 끝 지점까지 &nbsp; <span>최대</span><input type="number" data-tr="rounds" min="1" max="10" value="5"> 번</label>
    ${info.spec_text ? `<div class="hint">이 장면에 저장해 둔 공정 설계를 AI에게 같이 줍니다.</div>` : `<div class="hint">공정 설계가 없으면 AI는 래더·기록·화면만 보고 고칩니다 — [Factory IO 장면에서 래더 만들기]에서 설계를 해 두면 더 잘 고칩니다.</div>`}
    ${info.can_reset ? `<div class="hint">번마다 Factory IO 장면을 처음 상태로 돌린 뒤 돌립니다(FACTORY I/O (Run) 태그).</div>` : `<div class="warnc">이 장면은 FACTORY I/O (Run) 태그가 이어져 있지 않아 앱이 장면을 리셋하지 못합니다 — 번마다 앞선 상태에서 이어서 돌립니다. 깨끗하게 하려면 Factory IO에서 직접 리셋하거나, DRIVERS 화면에서 그 태그를 Coils 칸에 이어 두세요.</div>`}
    ${info.connected ? "" : `<div class="hint">Factory IO에 아직 연결돼 있지 않습니다 — 시작하면 연결합니다(드라이버가 CONNECT 상태여야 합니다).</div>`}
    <div class="hint">시작 버튼을 고르면 앱이 0.5초 눌러 줍니다. 실패하면 AI(${esc(info.ai_label || "AI 연결 없음")})가 고친 것을 <b>확인 없이 바로 적용</b>하고 다시 돌립니다. 끝난 뒤 처음 래더로 되돌릴 수 있습니다.</div>
    <div class="fix-acts"><button class="btn primary small" data-trgo>시운전 시작</button><button class="btn small" data-trclose>닫기</button></div></div>`;
  card.info = info;
}
function trialCard() {
  const el = tutorCard("자동 시운전", "", "");
  el.classList.add("fix-card", "trial-card");
  const body = document.createElement("div"); el.append(body);
  const card = { el, body, topic: "process", turns: [], fix: true };
  Tutor.cards.unshift(card); TR.card = card;
  return card;
}
function trialPaint(card, t, canUndo) {
  const st = { running: "돌리는 중…", success: "성공", gave_up: "끝까지 가지 못했습니다", need_user: "사람이 봐야 합니다", stopped: "멈춤", error: "오류" }[t.state] || t.state;
  const c = t.cfg, dn = (d) => d ? `${d}` : "—";
  let h = `<div class="hint" style="font-size:0.82rem;color:var(--muted)">시작 ${esc(dn(c.start))} → 끝 ${esc(dn(c.end))} · ${c.timeout}초 · 최대 ${c.rounds}번</div><div class="trial-rounds">`;
  for (const r of t.rounds) {
    h += `<div class="trial-round ${r.state}"><b>${r.round}번째</b>${r.state === "running" ? `<span class="spin"></span> ` : ""}${esc(r.note || "")}`
      + (r.cause ? `<div class="tutor-a">${esc(r.cause)}</div>` : "")
      + (r.diff || []).map((d) => `<div class="fix-diff"><header><span class="steplink" data-step="${d.step}">스텝 ${d.step}</span><b>${ACT_KO[d.action] || d.action}</b></header>${d.before && d.action !== "insert_before" ? `<pre class="del">${esc(d.before)}</pre>` : ""}${d.after ? `<pre class="add">${esc(d.after)}</pre>` : ""}${d.why ? `<div class="why">${esc(d.why)}</div>` : ""}</div>`).join("")
      + (r.scene_advice ? `<div class="tutor-a"><b>Factory IO 장면에서 손볼 것:</b> ${esc(r.scene_advice)}</div>` : "")
      + ((r.errors || []).length ? `<div class="tutor-a err">${esc(r.errors.join("\n"))}</div>` : "") + `</div>`;
  }
  h += `</div>`;
  if (t.state === "running") h += `<div class="fix-acts"><button class="btn small" data-trstop>멈춤</button><span class="fix-state">Factory IO 화면 창을 띄워 두면 돌아가는 것을 볼 수 있습니다</span></div>`;
  else h += `<div class="trial-end ${t.state === "success" ? "success" : "bad"}">${esc(st)} — ${esc(t.message || "")}</div><div class="fix-acts">${t.applied > 0 ? `<button class="btn small" data-trrevert title="이 시운전이 적용한 수정 ${t.applied}개를 모두 되돌린다">처음 래더로 되돌리기 (${t.applied})</button>` : ""}<button class="btn small" data-tragain>다시 시운전</button></div>`;
  card.body.innerHTML = h;
  $$(".tutor-a", card.body).forEach((a) => !a.classList.contains("err") && tutorLinkify(a));
  $("#fixUndo").disabled = !canUndo;
}
async function trialWatch(card) {
  clearTimeout(TR.timer);
  let r = null; try { r = await window.pywebview.api.trial_poll(); } catch (e) { /* 다음에 */ }
  const t = r?.trial; if (!t) return;
  const sig = JSON.stringify([t.state, t.applied, t.rounds.map((x) => [x.state, x.note, !!x.cause])]);
  if (sig !== card.sig) {
    const applied = t.applied !== card.applied;
    card.sig = sig; card.applied = t.applied;
    trialPaint(card, t, r.can_undo);
    if (applied) fixRefresh();                              // AI가 고친 래더를 화면에
  }
  if (t.state === "running") { Tutor.busy = "fix"; tutorButtons(); TR.timer = setTimeout(() => trialWatch(card), 500); }
  else { Tutor.busy = null; tutorButtons(); }
}
$("#trialBtn").addEventListener("click", trialOpen);

/* ---- QA 세션(사용자: "래더 적용해서 factory io를 보면서 qa를 실시간으로 할 수 있는 세션") ----
   단추 하나로: Factory IO 연결 → PLC RUN → ▶(파이썬 qa_start) + Factory IO 화면 창과 배치도를 띄우고, 해설 패널 위 상황판(#qaBoard)을 0.7초마다(qa_state).
   **상황판은 세 칸뿐**(사용자: "너무 난잡해서 뭐가 문제인지 어디가 진행 중인지 어디서 뭘 고치라고 해야 할지 감이 안 온다"):
     ① 머리 — 한 줄 상태(이상이 있을 때만 무엇이 안 됐는지) · [처음부터 다시] · [끝내기]
     ② **지금 할 일**(.qa2-now) — 늘 하나만: 지켜보는 중 / N줄이 멈춤 → [AI에게 고치게](멈춘 줄을 한 번에) / AI가 찾는 중 / 수정안(원인 두세 줄 + [적용하고 처음부터 다시]) / 적용함
     ③ 줄 표 — 줄마다 한 줄: ●진행 ⏸멈춤 …대기 · 몇 단계 · 무엇을 기다리는지 · 몇 초째 (누르면 배치도·화면이 그 센서로)
   수정안은 해설 목록의 카드가 아니라 ②에 뜬다(QA.fix). [자동 적용]이 켜져 있으면 수정안이 오는 대로 적용하고 처음부터 다시 돌린다.
   ②는 내용이 바뀔 때만 다시 그린다(펼친 것·누르는 중인 단추가 날아가지 않게) — ③만 매번. */
const QA = { on: false, timer: null, st: null, pre: null, stallSec: +(lsGet("gx_qa_stall") || 25), fix: { state: "idle" }, html: {}, target: null, solved: {}, queue: [], qi: 0, doneParts: {} };
function qaWaitText(w) {
  if (!w) return "—";
  if (w.type === "time") return `${w.sec}초 지나기`;
  const nm = `${(w.name || w.dev).split(" | ").join(" · ")}`;
  if (w.type === "cmp") return `${nm} ${w.op} ${w.value} (지금 ${w.now})`;
  return `${nm} ${w.type === "on" ? "켜지기" : "꺼지기"}`;
}
function qaWaitFull(w) {                                     // AI에게 줄 글: 장치 번호와 지금 값까지
  if (!w) return "없음";
  if (w.type === "time") return `${w.sec}초 지나기`;
  if (w.type === "cmp") return `${w.dev}(${w.name}) ${w.op} ${w.value} (지금 ${w.now})`;
  return `${w.dev}(${w.name}) ${w.type === "on" ? "켜지기" : "꺼지기"} (지금 ${w.now ? "켜짐" : "꺼짐"})`;
}
function qaProblem(l) {
  return `${l.name} ${l.k}단계 [${l.step}]에서 ${Math.round(l.secs)}초째 멈춰 있다. 기다리는 조건: ${qaWaitFull(l.wait)}. 이 단계에서 켜는 설비: ${l.outs.map((o) => `${o.dev}(${o.name})`).join(", ") || "없음"}.`;
}
/* 사용자가 고른 '지금 푸는 구역'(사용자: "유저가 풀어갈 구역과 설비를 정하고 그걸 ai랑 같이 qa하면서 수정하고 실시간으로 실행해보면서 개선되는지 여부를 판별하고 다음으로 넘어가는 식"):
   QA.target = {li(줄), name(구역 이름), occ(같은 이름 가운데 몇 번째), passes(고른 뒤·마지막 수정 뒤 이 구역을 통과한 횟수), fixes(이 구역에 적용한 수정 수), prevK, prevDone}
   구역은 단계가 끼워지면 번호가 바뀌므로 이름으로 다시 찾는다. 통과 = 줄의 단계가 이 구역 안(또는 앞)에서 구역 끝을 넘어감(마지막 구역은 완료 횟수가 늘어남). */
function qaZoneKey(li, z, zones) { return `${li}|${z.name}|${zones.filter((x) => x.name === z.name).indexOf(z)}`; }
/* QA 범위 = 배치도에서 고른 설비(사용자: "qa 할때 범위는 배치도를 기준으로 유저가 선택한 설비를 기준으로 하게 하고 ctrl 좌클릭으로 복수의 설비를 선택하여 순차적으로 qa를 진행"):
   QA.queue = 고른 설비 번호(누른 순서) · QA.qi = 지금 몇 번째. 그냥 누르면 그 설비 하나, Ctrl+클릭은 줄에 더하기/빼기. 지금 설비의 범위는 '그 설비의 장치를 쓰는 단계들' —
   구역과 같은 모양({l, z{name, from, to, steps, devs}})으로 만들어 아래 판별·단계표·AI에게 줄 글을 같이 쓴다. 단계가 아니라 늘 보는 분류·늘 켜 둘 설비로만 움직이면 z.rules·z.always, 아무 데도 안 쓰이면 z.unused. */
function qaPartName(i) { const q = FVMAP.L?.parts?.[i]; return q ? (q.group || (q.tags?.[0]?.name || "").split(" | ")[0] || q.prefab) : `설비 ${i}`; }
function qaPartScope(r, i) {
  const q = FVMAP.L?.parts?.[i]; if (!q || !r?.lines) return null;
  const D = new Set(q.tags.map((t) => t.device).filter(Boolean));
  const tags = q.tags.filter((t) => t.device).map((t) => `${t.device}=${(t.name || "").split(" | ").pop()}`);
  let best = null;
  r.lines.forEach((l, li) => { const st = (l.zones || []).flatMap((z) => z.steps).filter((x) => (x.devs || []).some((d) => D.has(d))); if (st.length && (!best || st.length > best.st.length)) best = { l, li, st }; });
  const rules = (r.rules || []).filter((x) => x.devs.some((d) => D.has(d))).map((x) => x.text), always = (r.always || []).filter((d) => D.has(d));
  const z = { name: qaPartName(i), part: i, prefab: q.prefab, tags, devs: [...D], steps: best ? best.st : [], from: best ? Math.min(...best.st.map((x) => x.k)) : 0, to: best ? Math.max(...best.st.map((x) => x.k)) : 0,
              rules, always, unused: !best && !rules.length && !always.length };
  return { l: best ? best.l : null, li: best ? best.li : -1, z, zi: best ? best.l.zones.findIndex((zz) => zz.from <= z.to && z.to <= zz.to) : -1 };
}
function qaTargetZone(r) {
  const t = QA.target; if (!t) return null;
  if (t.part != null) return qaPartScope(r, t.part);
  const l = r?.lines?.[t.li]; if (!l) return null;
  const same = (l.zones || []).filter((z) => z.name === t.name), z = same[t.occ] || same[0];
  return z ? { l, li: t.li, z, zi: l.zones.indexOf(z) } : null;
}
function qaQueueGo(n) {                                      // 줄의 n번째 설비를 지금 QA하는 것으로
  QA.qi = Math.max(0, Math.min(n, QA.queue.length - 1));
  const i = QA.queue[QA.qi]; if (i == null) { QA.target = null; qaPaint(); return; }
  if (QA.target?.part !== i) {
    const x = qaPartScope(QA.st, i);
    QA.target = { part: i, passes: 0, fixes: 0, prevK: x?.l ? x.l.k : 0, prevDone: x?.l ? x.l.done : 0 };
    if (["ready", "error", "applied"].includes(QA.fix.state)) QA.fix = { state: "idle" };
  }
  qaPaint();
}
function qaSetTarget(li, zi, quiet) {
  const l = QA.st?.lines?.[li], z = l?.zones?.[zi]; if (!z) return;
  QA.queue = []; QA.qi = 0;
  QA.target = { li, name: z.name, occ: l.zones.filter((x) => x.name === z.name).indexOf(z), passes: 0, fixes: 0, prevK: l.k, prevDone: l.done };
  if (["ready", "error", "applied"].includes(QA.fix.state)) QA.fix = { state: "idle" };
  if (!quiet) { const q = z.dev && FVMAP.partOf(z.dev); if (q) { FVMAP.select(q.i, true); fvPart(q.i, true); } }
  qaPaint();
}
function qaTrack(r) {                                        // 통과 세기(0.7초마다)
  const t = QA.target, x = qaTargetZone(r); if (!x || !x.l) return;
  const { l, z } = x, last = z.to === l.n;
  if ((t.prevK <= z.to && l.k > z.to && t.prevK >= 1) || (last && l.done > t.prevDone)) t.passes++;
  t.prevK = l.k; t.prevDone = l.done;
}
function qaPickPart(i, e) {                                  // 배치도에서 설비를 눌렀다: 그냥 = 그 설비 하나 / Ctrl(⌘)+클릭 = QA할 줄에 더하기·빼기(누른 순서대로 진행)
  if (!QA.on || !QA.st?.lines || !FVMAP.L?.parts?.[i]) return;
  if (!(FVMAP.L.parts[i].tags || []).some((t) => t.device)) { toast("이 설비에는 이어진 입출력이 없어 QA할 것이 없습니다", true, 4000); return; }
  if (e?.ctrlKey || e?.metaKey) {
    const at = QA.queue.indexOf(i), cur = QA.queue[QA.qi];
    if (at >= 0) QA.queue.splice(at, 1); else QA.queue.push(i);
    const keep = QA.queue.indexOf(cur);                       // 지금 하던 설비는 그대로(뺀 것이 지금 것이면 그 자리의 다음 것)
    qaQueueGo(keep >= 0 ? keep : Math.min(QA.qi, QA.queue.length - 1));
  } else { QA.queue = [i]; qaQueueGo(0); }
}
/* 끌어서(네모) 여러 설비·센서를 한 번에 차례에 넣는다(사용자: "드레그로도 복수의 설비, 센서 등을 부분 qa 요소로 넣을 수 있도록"):
   배치도에서 Ctrl·Shift를 누르고 끌거나 [끌어서 고르기](`FVMAP.boxMode`)를 켜고 끈다. 입출력이 이어진 것만, **흐름 순서대로**(그 설비를 쓰는 줄·첫 단계 → 규칙으로만 움직이는 것 → 안 쓰이는 것, 같으면 왼쪽부터) 차례 끝에 붙인다. */
function qaPickBox(list, e, sub) {
  if (!QA.on) { toast("QA 세션에서 쓰는 기능입니다 — 도구 모음의 [QA 세션]을 먼저 켜세요", true, 5000); return; }
  if (!QA.st?.lines) return;
  if (sub) {                                                 // 빼는 네모: 네모 안의 것을 차례에서 뺀다(지금 하던 설비가 남아 있으면 그대로, 빠졌으면 그 자리의 다음 것)
    const out = new Set(list), cur = QA.queue[QA.qi], n0 = QA.queue.length;
    QA.queue = QA.queue.filter((i) => !out.has(i));
    if (QA.queue.length === n0) { toast("네모 안에 차례에 든 설비가 없습니다", true, 4000); return; }
    const keep = QA.queue.indexOf(cur);
    qaQueueGo(keep >= 0 ? keep : Math.min(QA.qi, QA.queue.length - 1));
    toast(`설비·센서 ${n0 - QA.queue.length}개를 QA 차례에서 뺐습니다 (남은 ${QA.queue.length}개)`, false, 5000);
    return;
  }
  const P = FVMAP.L?.parts || [], ok = list.filter((i) => (P[i]?.tags || []).some((t) => t.device) && !QA.queue.includes(i));
  if (!ok.length) { toast(list.length ? "네모 안의 설비는 이미 차례에 있거나 이어진 입출력이 없습니다" : "네모 안에 설비가 없습니다", true, 4000); return; }
  const key = (i) => { const x = qaPartScope(QA.st, i); return x?.l ? [0, x.li, x.z.from] : x && !x.z.unused ? [1, 0, 0] : [2, 0, 0]; };
  ok.sort((a, b) => { const ka = key(a), kb = key(b); return ka[0] - kb[0] || ka[1] - kb[1] || ka[2] - kb[2] || P[a].x - P[b].x; });
  const empty = !QA.queue.length;
  QA.queue.push(...ok);
  qaQueueGo(empty ? 0 : QA.qi);
  toast(`설비·센서 ${ok.length}개를 QA 차례에 넣었습니다 (모두 ${QA.queue.length}개 — 흐름 순서대로)`, false, 5000);
}
function qaClearSel() {                                      // 전체 선택 해제(사용자: "전체 선택 해제 버튼도 만들어줘") — 차례를 비운다('됐다' 표시는 남긴다)
  if (!QA.queue.length) return;
  const n = QA.queue.length; QA.queue = []; QA.qi = 0; QA.target = null;
  if (["ready", "error", "applied"].includes(QA.fix.state)) QA.fix = { state: "idle" };
  FVMAP.clear?.(); qaPaint(); toast(`고른 설비·센서 ${n}개를 모두 해제했습니다`, false, 4000);
}
function qaNextZone() {                                      // 됐다 → 이 구역을 '해결'로 표시하고 다음 구역으로(줄의 끝이면 다음 줄의 첫 구역)
  if (QA.queue.length) {                                     // 고른 설비 줄: 지금 것을 '됐다'로 표시하고 다음 설비로
    QA.doneParts[QA.queue[QA.qi]] = true;
    if (QA.qi + 1 < QA.queue.length) { qaQueueGo(QA.qi + 1); const q = FVMAP.L?.parts?.[QA.queue[QA.qi]]; if (q) { FVMAP.select(q.i, true); fvPart(q.i); } return; }
    toast(`고른 설비 ${QA.queue.length}개를 모두 봤습니다 — 배치도에서 다음에 볼 설비를 고르세요`, false, 7000);
    QA.queue = []; QA.qi = 0; QA.target = null; qaPaint(); return;
  }
  const x = qaTargetZone(QA.st); if (!x) return;
  QA.solved[qaZoneKey(QA.target.li, x.z, x.l.zones)] = true;
  if (x.zi + 1 < x.l.zones.length) return qaSetTarget(QA.target.li, x.zi + 1);
  const li = QA.target.li + 1; if (QA.st.lines[li]?.zones?.length) return qaSetTarget(li, 0);
  QA.target = null; qaPaint(); toast("마지막 구역까지 왔습니다 — 남은 구역은 구역 칩을 눌러 고르세요", false, 6000);
}
/* 풀리지 않은 수정을 다음 질문에 알려 준다(사용자: "도무지 AI를 붙여도 문제점 해결을 못하는데") — 같은 진단을 되풀이하지 않게.
   통과가 한 번도 없는 동안 적용한 수정의 원인·요약(`QA.target.tries`, 최근 3개). 통과하면(`qaTrack`) 비운다. */
function qaTriesText() {
  const t = (QA.target?.tries || []).slice(-3); if (!t.length || QA.target.passes) return "";
  return "[앞서 적용했지만 풀리지 않은 수정]\n" + t.map((x, i) => `  ${i + 1}) 진단: ${x.cause || "-"}\n     고친 것: ${x.summary || "-"}`).join("\n") + "\n→ 위 진단은 틀렸을 가능성이 높다. 같은 것을 다시 내지 말고 다른 원인을 찾을 것.\n";
}
/* [자동 적용]이 켜져 있으면: 적용하고 다시 돌렸는데 고른 범위가 또 멈추면 스스로 다시 묻는다(많아야 QA_AUTO_MAX번 — 지난 시도를 같이 준다) */
const QA_AUTO_MAX = 3;
function qaAutoRetry(r) {
  const t = QA.target; if (!t || QA.fix.state !== "applied" || QA.busy || Tutor.busy || !$("#fixAuto").checked || r?.agent_hold) return;
  if (t.passes || t.fixes >= QA_AUTO_MAX || t.autoAt === t.fixes) return;
  const x = qaTargetZone(r); if (!x?.l || !qaStalled(x.l) || !(x.z.from <= x.l.k && x.l.k <= x.z.to)) return;
  t.autoAt = t.fixes;
  toast(`수정 ${t.fixes}번 뒤에도 멈춤 → 지난 시도를 알려 주고 자동으로 다시 고칩니다 (${t.fixes + 1}/${QA_AUTO_MAX})`, false, 6000);
  // 실험(설비를 하나씩 켰다 꺼 보기)은 뺐다 — 겪는 문제가 대부분 순서·타이밍이라 얻는 것이 없고 공장만 흔들었다(사용자: "그냥 빼")
  qaFixAsk(qaTargetProblem(x, "") + qaTriesText(), (x.z.part != null ? `설비 ${x.z.name}` : `${x.l.name} · ${x.z.name} 구역`) + " · 다시");
}
/* 실험하고 고치게(사용자: "실험 기능도 만들어줘"): AI에게 묻기 전에 앱이 지금 범위의 액추에이터를 하나씩 잠깐 뒤집어 보고(`qa_probe_start` → probe.py) 바뀐 센서를 적어, 그 결과 글을 문제 글에 붙여 묻는다.
   범위 = 고른 설비 / 고른 구역에서 줄이 서 있는 단계 / 고른 것이 없으면 멈춘 첫 줄의 단계. 실패하면(연결 안 됨·출력 없음) 알리고 실험 없이 묻지는 않는다 — auto면 실험 없이 그냥 묻는다. */
async function qaProbeRun(x) {
  const req = x?.z?.part != null ? { part: x.z.part, line: x.l ? x.li : null, k: x.l ? x.l.k : null } : x?.l ? { line: x.li, k: x.l.k } : null;
  if (!req) return { error: "실험할 범위가 없습니다 — 배치도에서 설비를 고르거나 멈춘 줄이 있어야 합니다" };
  const s = await api("qa_probe_start", req);
  if (!s?.ok) return { error: s?.error || "실험을 시작하지 못했습니다" };
  let r = null;
  for (;;) {
    r = await api("qa_probe_poll");
    if (!r?.ok || r.state !== "working") break;
    QA.busy = `🧪 ${r.progress || "실험 중…"} — 설비가 잠깐씩 움직입니다 (모두 약 ${Math.round(s.seconds)}초)`; qaPaint();
    if (!QA.on) { api("qa_probe_stop"); break; }
    await new Promise((res) => setTimeout(res, 400));
  }
  QA.busy = ""; qaPaint();
  if (!r?.ok || r.state === "error") return { error: r?.error || "실험이 실패했습니다" };
  return { text: r.text || "", n: (r.results || []).length, hits: (r.results || []).filter((q) => q.changes.length).length };
}
async function qaProbeFix(auto) {
  if (QA.fix.state === "asking" || QA.busy || Tutor.busy) return;
  const st = QA.st; let x = qaTargetZone(st);
  if (!x) { const li = (st?.lines || []).findIndex(qaStalled); if (li >= 0) { const l = st.lines[li]; x = { l, li, z: qaZone(l) || { name: l.name, from: l.k, to: l.k, steps: [] }, loose: true }; } }
  const input = $("#tutorInput"), note = input.value.trim();
  QA.busy = "🧪 실험을 준비하는 중…"; qaPaint();
  const pr = await qaProbeRun(x); QA.busy = ""; qaPaint();
  if (pr.error && !auto) { toast(pr.error, true, 7000); return; }
  if (!QA.on) return;
  input.value = ""; syncClear(input);
  const base = x.loose ? `사용자가 범위를 고르지 않았다. 지금 멈춰 있는 줄:\n${qaProblem(x.l)}` + (note ? `\n사용자가 본 것: ${note}` : "") : qaTargetProblem(x, note);
  const shown = (x.z.part != null ? `설비 ${x.z.name}` : `${x.l.name} · ${x.z.name}`) + (pr.error ? " · 실험 못 함" : ` · 🧪 실험 ${pr.n}개(센서가 바뀐 것 ${pr.hits}개)`) + (note ? ` · 본 것: ${note}` : "");
  qaFixAsk(base + (pr.text ? "\n\n" + pr.text : ""), shown, pr.error ? null : { text: pr.text, n: pr.n, hits: pr.hits });
}
function qaTargetProblem(x, note) {                          // AI에게 줄 글: 이 구역(또는 이 설비)만
  if (x.z.part != null) {
    const { l, z } = x, inZone = l && z.from <= l.k && l.k <= z.to;
    return `사용자가 지금 QA하는 설비: [${z.name}] (${z.prefab}) — 장치: ${z.tags.join(", ")}.\n`
      + (z.steps.length ? `이 설비를 쓰는 단계(${l.name}):\n` + z.steps.map((st) => `  ${st.k}단계 [${st.name}]: 켜는 것 ${st.outs.join(", ") || "없음"} → ${st.wait} 다음 단계`).join("\n") + "\n" : "이 설비의 장치를 쓰는 단계는 없다.\n")
      + (z.rules.length ? `이 설비가 걸린 '늘 보는 분류': ${z.rules.join(" / ")}\n` : "") + (z.always.length ? `운전 중 늘 켜 두는 장치: ${z.always.join(", ")}\n` : "")
      + (z.unused ? "지금 설계는 이 설비를 전혀 쓰지 않는다 — 이 설비가 제 일을 하도록 설계에 넣어라(흐름이 멈추지 않게).\n" : "")
      + (l ? (inZone ? qaProblem(l) : `지금 ${l.name}은 ${l.k}단계에 있다.`) + "\n" : "")
      + (QA.target.fixes ? `이 설비에는 이미 수정을 ${QA.target.fixes}번 적용했고, 그 뒤 이 설비의 단계를 통과한 횟수는 ${QA.target.passes}번이다.\n` : "") + qaTriesText()
      + `**이 설비와, 이 설비를 쓰는 단계·분류 규칙·이 설비의 장면 설정**을 먼저 여기를 본다. 그러나 **목표는 부품이 흐름대로 끝까지 가는 것**이다 — 여기가 정상이면 한 줄로만 말하고, 줄을 실제로 막고 있는 곳(다른 단계·구역·병렬 줄)을 찾아 그곳을 고칠 것. 고침 없이 끝내지 말 것.`
      + (note ? `\n사용자가 본 것: ${note}` : "");
  }
  const { l, z } = x, nx = l.zones[x.zi + 1], inZone = z.from <= l.k && l.k <= z.to;
  return `사용자가 지금 QA하는 구역: ${l.name}의 [${z.name}] 구역 (${z.from}~${z.to}단계).\n`
    + z.steps.map((st) => `  ${st.k}단계 [${st.name}]: 켜는 것 ${st.outs.join(", ") || "없음"} → ${st.wait} 다음 단계`).join("\n") + "\n"
    + (inZone ? qaProblem(l) : `지금 이 줄은 ${l.k}단계에 있다(${l.k < z.from ? "아직 이 구역에 오지 않음" : "이 구역을 지나감"}).`) + "\n"
    + (QA.target.fixes ? `이 구역에는 이미 수정을 ${QA.target.fixes}번 적용했고, 그 뒤 이 구역을 통과한 횟수는 ${QA.target.passes}번이다.\n` : "") + qaTriesText()
    + `**이 구역**부터 본다 — 목표는 부품이 이 구역을 지나 다음 구역${nx ? ` [${nx.name}]` : ""}의 첫 센서에 닿는 것. 먼저 여기를 본다. 그러나 **목표는 부품이 흐름대로 끝까지 가는 것**이다 — 여기가 정상이면 한 줄로만 말하고, 줄을 실제로 막고 있는 곳(다른 단계·구역·병렬 줄)을 찾아 그곳을 고칠 것. 고침 없이 끝내지 말 것.`
    + (note ? `\n사용자가 본 것: ${note}` : "");
}
function qaZone(l) { return (l.zones || []).find((z) => z.from <= l.k && l.k <= z.to) || null; }
function qaZoneProblem(l) {                                  // 한 번에 한 구역만(사용자: "구역별로 차근차근 풀어나가도록 하자")
  const z = qaZone(l), nx = z && (l.zones || [])[l.zones.indexOf(z) + 1];
  return qaProblem(l) + (z ? `\n지금은 **이 구역 [${z.name}] (${l.name}의 ${z.from}~${z.to}단계)**부터 본다 — 부품이 이 구역을 지나 다음 구역${nx ? ` [${nx.name}]` : ""}의 첫 센서에 닿게 하는 것이 목표다. 먼저 여기를 본다. 그러나 **목표는 부품이 흐름대로 끝까지 가는 것**이다 — 여기가 정상이면 한 줄로만 말하고, 줄을 실제로 막고 있는 곳(다른 단계·구역·병렬 줄)을 찾아 그곳을 고칠 것. 고침 없이 끝내지 말 것.` : "");
}
function qaStalled(l) { return l.k >= 1 && l.k <= l.n && l.wait?.type !== "time" && l.secs >= QA.stallSec; }
function qaSet(sel, html) { const el = $(sel, $("#tutorPane")); if (el && QA.html[sel] !== html) { QA.html[sel] = html; el.innerHTML = html; } }
function qaNowHTML(r) {
  const f = QA.fix, stalls = (r?.lines || []).filter(qaStalled), off = (r?.emitters || []).filter((e) => (e.bad ?? !e.on) && !e.unused);   // 설계가 아예 안 쓰는 Emitter(쓸지 말지는 사용자가 정한 것)는 고장이 아니다   // 한 번에 하나씩 내는 Emitter는 줄이 바쁜 동안 꺼져 있는 것이 정상
  const box = (cls, icon, title, body) => `<div class="qa2-card ${cls}"><div class="qa2-title"><span class="qa2-ic">${icon}</span><b>${title}</b></div>${body || ""}</div>`;
  if (f.state === "asking") return box("wait", `<span class="spin"></span>`, "AI가 기록을 보고 원인을 찾는 중입니다…", `<div class="qa2-sub">1~2분 걸릴 수 있습니다. 공장은 그대로 돌고 있습니다.</div><div class="qa2-q">${esc(f.shown || "")}</div>`);
  if (f.state === "error") return box("bad", "✖", "AI가 수정안을 내지 못했습니다", `<div class="qa2-sub">${esc(f.error || "")}</div><div class="qa2-acts"><button class="btn small" data-qafixall>다시 시도</button><button class="btn small" data-qafixdrop>닫기</button></div>`);
  if (f.state === "ready") {
    const p = f.plan;
    return box(p.can_apply ? "todo" : "bad", p.can_apply ? "②" : "✖", p.can_apply ? "AI의 수정안이 왔습니다 — 아직 적용 전입니다" : "AI가 적용할 수 있는 수정을 내지 못했습니다",
      (f.probe ? `<details class="qa2-probe"><summary>🧪 실험 결과 — 액추에이터 ${f.probe.n}개를 뒤집어 봄 · 센서가 바뀐 것 ${f.probe.hits}개 (AI가 이것을 보고 진단했습니다)</summary><pre>${esc(f.probe.text.split("\n").slice(1).join("\n"))}</pre></details>` : "")
      + (p.cause ? `<div class="qa2-lab">원인</div><div class="qa2-text">${esc(p.cause)}</div>` : "")
      + (p.summary ? `<div class="qa2-lab">고칠 것${p.ops ? ` (설계 ${p.ops}군데)` : ""}</div><div class="qa2-text">${esc(p.summary)}</div>` : "")
      + sceneSetHTML(p.scene)
      + (p.cannot ? `<div class="qa2-lab">직접 해야 하는 것 <span class="qa2-sub">— 설비·센서 위치는 Factory IO에서 옮겨야 합니다</span></div><div class="qa2-text">${esc(p.cannot)}</div>` : "")
      + (p.errors?.length ? `<div class="qa2-lab">걸린 것</div><div class="qa2-text bad">${esc(p.errors.join("\n"))}</div>` : "")
      + (p.hand_edits && p.can_apply ? `<div class="qa2-sub">지금 래더에 손으로 고친 것이 있으면 적용할 때 사라집니다([되돌리기]로 복구).</div>` : "")
      + `<div class="qa2-acts">${p.can_apply ? `<button class="btn primary" data-qafixapply>${p.scene?.length ? "적용하고 Factory IO를 다시 열어 돌리기" : "적용하고 처음부터 다시 돌리기"}</button>` : ""}<button class="btn small" data-qafixdrop>${p.can_apply ? "버리기" : "닫기"}</button></div>`
      + (p.diff?.length ? `<details class="qa2-diff"><summary>바뀌는 줄 ${p.diff.length}개 보기</summary><div class="design-diff">${p.diff.map((ln) => `<div class="${ln[0] === "+" ? "add" : "del"}">${esc(ln[0] === "+" ? "＋ " : "－ ")}${esc(ln.slice(1))}</div>`).join("")}</div></details>` : ""));
  }
  if (!r) return box("wait", `<span class="spin"></span>`, "Factory IO에 붙이는 중…", "");
  if (!r.design) return box("idle", "ⓘ", "이 프로젝트에는 공정 설계가 없어 단계를 보여 줄 수 없습니다", `<div class="qa2-sub">${esc(r.why || "")} Factory IO 화면과 배치도를 보면서 아래 칸에 문제를 적고 [문제 고치기]를 쓰세요.</div>`);
  const applied = f.state === "applied" ? `<div class="qa2-done">✔ 방금 수정을 적용하고 처음부터 다시 돌렸습니다${f.summary ? ` — ${esc(f.summary.split("\n")[0].slice(0, 140))}` : ""} <button class="pane-btn" data-qaundo title="방금 적용한 수정을 되돌린다(래더와 설계)">되돌리기</button></div>` : "";
  if (r.run && !r.m0 && r.start_btn) {                        // 연결·RUN은 됐는데 운전이 꺼져 있다 = 시작 버튼을 아직 아무도 안 눌렀다(사용자: "이건 왜 이러는거임")
    const nm = (b) => `${esc((b.name || "").split(" | ").pop() || b.dev)} (${esc(b.dev)})`;
    return applied + box("todo", "▶", "시작 버튼을 아직 누르지 않았습니다", `<div class="qa2-sub">이 래더는 시작 버튼 ${nm(r.start_btn)}을 눌러야 운전(M0)이 켜집니다. Factory IO에서 그 버튼을 눌러도 되고, 아래 단추로 앱이 대신 눌러 줄 수 있습니다.`
      + (r.stop_block ? `<br><b>정지 버튼 ${nm(r.stop_block)}이 눌린 것으로 읽힙니다</b> — 풀리지 않으면 운전이 유지되지 않습니다(Factory IO와 연결이 안 됐을 때도 이렇게 보입니다).` : "") + `</div>`
      + `<div class="qa2-acts"><button class="btn primary" data-qapress>시작 버튼 눌러 주기</button><button class="btn small" data-qarestart>다시 붙이기 (연결 · RUN · ▶)</button></div>`);
  }
  if (r.run && r.m0 && typeof qaItemCard === "function") { const h = qaItemCard(r, box); if (h) return applied + h; }   // 아이템을 짚었거나 멈춘 아이템이 있다
  if (!r.run && r.stop_reason) {                              // 멈춘 까닭을 분명히(사용자: "필요해서 멈춘 거다, 수정 중이라 멈춘 거다 확실하게 보이게")
    const w = r.stop_reason, busy = w.kind === "need" || w.kind === "fix";
    return applied + stopReasonHTML(w) + (busy ? "" : `<div class="qa2-acts"><button class="btn primary small" data-qarestart>다시 붙이기 (연결 · RUN · ▶)</button></div>`);
  }
  if (!r.run || !r.m0) return applied + box("bad", "!", r.run ? "운전 중이 아닙니다 (M0 꺼짐)" : "PLC가 STOP입니다", `<div class="qa2-acts"><button class="btn primary small" data-qarestart>다시 붙이기 (연결 · RUN · ▶)</button></div>`);
  if (off.length) return applied + box("todo", "①", `Emitter ${off.length}대가 꺼져 있어 부품이 나오지 않습니다`, `<div class="qa2-sub">${off.map((e) => esc((e.name || e.dev).split(" | ")[0])).join(", ")}</div><div class="qa2-acts"><button class="btn primary" data-qaemfix>AI에게 모두 켜게 고치게</button></div>`);
  const x = qaTargetZone(r);
  if (!x) {                                                  // 아직 구역을 안 골랐다 → 고르게 한다(멈춘 곳이 있으면 맨 앞 것을 권한다)
    const l = stalls[0], z = l && qaZone(l);
    // QA 정리(2026-11-24, 사용자: "쓸데없이 버튼만 많고 쓸모 있는 기능이 없다"): 고르는 절차를 요구하지 않는다 — 멈춘 곳이 있으면 그것 하나, 없으면 안내 한 줄
    if (l) return applied + box("bad", "⏸", `${esc(l.name)}이(가) ${Math.round(l.secs)}초째 멈춰 있습니다${stalls.length > 1 ? ` (멈춘 줄 ${stalls.length}개)` : ""}`,
      `<div class="qa2-sub">${l.k}/${l.n}단계 · ${esc(z?.name || "")} — ${esc(qaWaitText(l.wait))}</div>`
      + (typeof ladBlockHTML === "function" ? ladBlockHTML(null, ladPartLad(r.lines.indexOf(l), l.k), `멈춘 순서 회로 — ${l.name}`) : "") + `<div class="qa2-acts"><button class="btn primary" data-qafixall>AI에게 고치게</button></div>`);
    return applied + box("idle", "✓", "멈춘 곳이 없습니다",
      `<div class="qa2-sub">아래 칸에 시킬 것을 적고 Enter — 본 문제, 바꿀 순서·시간, 분류 조건 추가 같은 것을 AI가 직접 고치고 돌려서 확인합니다. 특정 설비 이야기면 배치도에서 그 설비를 먼저 눌러 두세요.</div>`);
  }
  const isPart = x.z.part != null, nq = QA.queue.length;
  const queue = isPart && nq ? `<div class="qa2-queue">${QA.queue.map((pi, n) => `${n ? `<i class="qa2-arr">›</i>` : ""}<span class="qa2-z ${n === QA.qi ? "now" : QA.doneParts[pi] ? "done" : "todo"}" data-qaq="${n}" title="누르면 이 설비로">${n + 1}. ${esc(qaPartName(pi))}${QA.doneParts[pi] ? " ✓" : ""}</span>`).join("")}<button class="pane-btn" data-qaqclear title="고른 설비를 모두 차례에서 뺀다(배치도 위의 [선택 모두 해제]와 같다)">모두 해제</button><span class="qa2-sub">Ctrl+클릭 = 더하기·빼기 · Ctrl+끌기 = 네모로 넣기 · Alt+끌기 = 네모로 빼기</span></div>` : "";
  const nextBtn = (hot) => `<button class="btn ${hot ? "primary" : ""}" data-qanext title="이 설비를 '됐다'로 표시하고 다음으로 넘어간다">✔ 됐다 — ${isPart ? (QA.qi + 1 < nq ? `다음 설비 [${esc(qaPartName(QA.queue[QA.qi + 1]))}]로` : "끝") : "다음 구역으로"}</button>`;
  if (isPart && !x.l) {                                      // 단계가 쓰지 않는 설비: 늘 보는 분류·늘 켜 둘 설비로만 움직이거나, 아예 안 쓰임
    const z0 = x.z;
    return applied + box(z0.unused ? "todo" : "wait", z0.unused ? "①" : "▶", `지금 QA하는 설비${nq > 1 ? ` (${QA.qi + 1}/${nq})` : ""}: ${esc(z0.name)}`, queue
      + `<div class="qa2-state ${z0.unused ? "stall" : "idle"}">${z0.unused ? "지금 설계는 이 설비를 쓰지 않습니다 — 움직이지 않습니다" : "이 설비는 단계가 아니라 아래 규칙으로 움직입니다 — 되는지는 Factory IO 화면을 보고 판단하세요"}</div>`
      + (z0.rules.length ? `<div class="qa2-lab">늘 보는 분류</div><div class="qa2-text">${z0.rules.map((t2) => esc(t2)).join("\n")}</div>` : "")
      + (z0.always.length ? `<div class="qa2-sub">운전 중 늘 켜 두는 장치: ${z0.always.map((d) => esc(d)).join(", ")}</div>` : "")
      + (typeof ladBlockHTML === "function" ? ladBlockHTML(ladPartEquip(z0.part), null) : `<div class="qa2-sub">장치: ${z0.tags.map((t2) => esc(t2)).join(" · ")}</div>`)
      + `<div class="qa2-sub qa2-how">아래 단추로: <b>①</b> 바라는 동작을 적고 고치게 → <b>②</b> 적용하고 다시 돌리기 → <b>③</b> 됐다</div>
         <div class="qa2-sub">Factory IO에서 본 것·바라는 동작을 아래 칸에 적고 누르세요(예: 가벼운 부품이 와도 푸셔가 안 민다).</div>`);
  }
  const { l, z } = x, t = QA.target, inZone = z.from <= l.k && l.k <= z.to, stall = inZone && qaStalled(l), nx = isPart ? null : l.zones[x.zi + 1];
  const state = stall ? ["stall", `⏸ ${l.k}단계에서 멈춰 있습니다 — ${esc(qaWaitText(l.wait))}를 기다리는데 오지 않습니다`]
    : inZone ? ["go", `● 이 구역을 지나는 중 (${l.k}단계)`]
    : l.k === 0 ? ["idle", "… 부품이 시작 지점에 오기를 기다리는 중"] : l.k < z.from ? ["idle", `… 부품이 아직 앞 구역에 있습니다 (${l.k}단계)`] : ["idle", "이 구역을 지나갔습니다"];
  const verdict = t.passes ? ["ok", `✔ ${t.fixes ? "고친 뒤 " : ""}이 구역을 ${t.passes}번 통과했습니다${nx ? ` → 다음 구역 [${esc(nx.name)}]에 닿음` : isPart ? " (이 설비의 단계를 지나감)" : " (끝 지점까지)"}`]
    : t.fixes ? (stall ? ["bad", `✖ 수정 ${t.fixes}번 적용 뒤에도 아직 멈춥니다 — 본 것을 적고 다시 고치게 하세요`] : ["wait", `수정 ${t.fixes}번 적용 — 통과하는지 지켜보는 중…`]) : null;
  return applied + box(stall ? "todo" : t.passes ? "ok" : "wait", stall ? "①" : t.passes ? "✔" : "▶", isPart ? `지금 QA하는 설비${nq > 1 ? ` (${QA.qi + 1}/${nq})` : ""}: ${esc(z.name)} <span class="qa2-sub">${esc(l.name)} ${z.from === z.to ? z.from : `${z.from}~${z.to}`}단계</span>` : `지금 푸는 구역: ${esc(l.name)} · ${esc(z.name)}`,
    queue + `<div class="qa2-state ${state[0]}">${state[1]}</div>${verdict ? `<div class="qa2-verdict ${verdict[0]}">${verdict[1]}</div>` : ""}`
     + (isPart && typeof ladBlockHTML === "function" ? ladBlockHTML(ladPartEquip(z.part), ladPartLad(x.li, inZone ? l.k : z.from), `이 설비를 쓰는 순서 회로 — ${l.name}`) : "") + `
     <table class="qa2-steps"><tbody>${z.steps.map((st) => `<tr class="${st.k === l.k ? (stall ? "cur stall" : "cur") : ""}"><td>${st.k}</td><td>${st.outs.map((o) => esc(o)).join("<br>") || `<span class="qa2-sub">켜는 것 없음</span>`}</td><td>→ ${esc(st.wait)}</td></tr>`).join("")}</tbody></table>
     <div class="qa2-sub qa2-how">아래 단추로: <b>①</b> 본 것을 적고 고치게 → <b>②</b> 수정안이 오면 적용하고 다시 돌리기 → 통과하면 <b>③</b> 됐다</div>
     <div class="qa2-sub">Factory IO에서 본 것(예: 부품이 기계 앞에 서 있다 / 집게가 안 내려온다)을 아래 칸에 적고 ${isPart ? "[이 설비를 AI에게 고치게]. 다른 설비는 배치도에서 누르고, Ctrl+클릭으로 차례에 더합니다" : "[이 구역을 AI에게 고치게]. 다른 구역은 아래 칩에서, 설비 단위로는 배치도에서 고릅니다"}.</div>`);
}
/* 하던 QA를 이어 가게: 고른 설비 차례·됐다 표시·지금 구역을 프로젝트마다 기억한다(localStorage) — 앱이 업데이트로 다시 켜져도 [QA 세션]을 누르면 그 자리에서 */
function qaKey() { return "gx_qa_" + (P.proj?.title || ""); }
function qaSave() {
  if (!QA.on || !P.proj) return;
  const t = QA.target, v = JSON.stringify({ queue: QA.queue, qi: QA.qi, doneParts: QA.doneParts, solved: QA.solved, zone: t && t.part == null ? { li: t.li, name: t.name, occ: t.occ } : null });
  if (v !== QA.saved) { QA.saved = v; lsSet(qaKey(), v); }
}
function qaRestore() {
  let v = null; try { v = JSON.parse(lsGet(qaKey()) || "null"); } catch (e) { /* 없음 */ }
  if (!v || !QA.st?.lines) return;
  const P2 = FVMAP.L?.parts || [];
  QA.solved = v.solved || {}; QA.doneParts = v.doneParts || {};
  QA.queue = (v.queue || []).filter((i) => P2[i]);
  if (QA.queue.length) { qaQueueGo(Math.min(v.qi || 0, QA.queue.length - 1)); toast(`지난번 QA를 이어 갑니다 — 고른 설비 ${QA.queue.length}개 가운데 ${QA.qi + 1}번째`, false, 6000); }
  else if (v.zone) { const l = QA.st.lines[v.zone.li], zi = (l?.zones || []).findIndex((z, n, a) => z.name === v.zone.name && a.filter((x) => x.name === z.name).indexOf(z) === (v.zone.occ || 0)); if (zi >= 0) { qaSetTarget(v.zone.li, zi, true); toast(`지난번 QA를 이어 갑니다 — ${l.name} · ${v.zone.name} 구역`, false, 6000); } }
}
function qaHealthText(r) {                                   // 머리 줄의 상태 — '돌아가는 중'은 정말 돌 때만(사용자: "정지 상태인데 정지 상태인지 인지도 못하고 있고")
  if (!r.run) return r.stop_reason ? `■ PLC STOP — ${r.stop_reason.title}` : "■ PLC가 STOP입니다";
  if (r.design && !r.m0) return "■ 운전이 꺼져 있습니다 (시작 버튼)";
  const work = typeof qaAgentWork === "function" && qaAgentWork();        // AI가 고치는 중 = 멈춰 보여도 고장이 아니다
  if (work) { const n = (r.lines || []).filter(qaStalled).length; return work[0] + (n ? ` (지금 서 있는 줄 ${n}개는 고치는 과정)` : ""); }
  const stalls = (r.lines || []).filter(qaStalled), stuck = (r.items || []).filter((x) => x.stuck && !x.done && !x.lost).length;
  if (stalls.length && stalls.length === (r.lines || []).length) return `⏸ 멈춰 있습니다 — 줄 ${stalls.length}개 모두 ${Math.round(Math.max(...stalls.map((l) => l.secs)))}초째`;
  if (stalls.length || stuck) return `⏸ 일부가 멈춰 있습니다 — 줄 ${stalls.length}개${stuck ? ` · 아이템 ${stuck}개` : ""}`;
  return "● 연결됨 · 돌아가는 중";
}
function qaPaint() {
  const box = $("#qaBoard"), r = QA.st; box.hidden = !QA.on; $("#tutorPane").classList.toggle("qa-on", QA.on);
  if (!QA.on) return;
  if (!$(".qa2-now", box)) { box.innerHTML = `<div class="qa2-now"></div><details class="qa2-all"><summary></summary><div class="qa2-lines"></div></details>`; QA.html = {}; }
  // QA 머리 줄(상태 · 처음부터 다시 · 다시 붙이기 · 끝내기)은 'AI 해설' 제목 줄의 빈 자리에 — 한 줄을 아껴 QA 대화창을 넓게(사용자 2026-11-30)
  const pt = $("#tutorPane .pane-title");
  if (pt && !$(".qa2-head", pt)) { const h = document.createElement("div"); h.className = "qa2-head"; pt.querySelector("span")?.after(h); QA.html = {}; }
  // QA를 켤 때의 '연결 실패'는 그 순간의 결과 — 지금 붙어 있으면 더 보이지 않는다(사용자: DRIVERS가 초록인데 '연결 실패'가 남아 있었다)
  const bad = [...(QA.pre || []).filter((x) => !x.ok && !(r?.linked && /연결/.test(x.what)) && !(r?.run_ok && /실행/.test(x.what))).map((x) => `${x.what}: ${x.note}`), ...(r && !r.linked ? ["Factory IO와 연결이 끊겼습니다"] : [])];
  qaSet(".qa2-head", `<b class="qa2-name">QA 세션</b><span class="qa2-health ${!bad.length && r?.run && typeof qaAgentWork === "function" && qaAgentWork() ? "work" : bad.length || (r && !qaHealthText(r).startsWith("●")) ? "bad" : "ok"}">${bad.length ? "⚠ 확인 필요" : r ? qaHealthText(r) : "붙이는 중…"}</span><span class="grow"></span>
    <button class="pane-btn" data-qareset title="줄마다 단계를 0으로 돌리고 Factory IO를 껐다 켜서(장면이 처음 상태로) 처음부터 다시 돌린다">처음부터 다시</button><button class="pane-btn" data-qarestart title="연결 · PLC RUN · ▶를 다시 한다">다시 붙이기</button><button class="pane-btn" data-qaend>끝내기</button>
    <details class="qa2-set"><summary title="설정">⚙</summary><label>한 단계에 <input type="number" min="5" max="600" step="5" value="${QA.stallSec}" data-qastall>초 넘게 머물면 '멈춤'</label></details>`
    + (bad.length ? `<div class="qa2-badlist">${bad.map((t) => `<div>${esc(t)}</div>`).join("")}</div>` : ""));
  const work = typeof qaAgentWork === "function" && qaAgentWork();
  qaSet(".qa2-now", (work ? `<div class="qa2-working">${qaAgentWorkHTML(work)}</div>` : "") + qaNowHTML(r));
  const rows = (r?.lines || []).map((l, i) => {
    const stall = qaStalled(l), idle = l.k === 0, done = l.k > l.n, pct = l.n ? Math.min(100, Math.round(100 * Math.min(l.k, l.n) / l.n)) : 0;
    return `<tr class="${stall ? "stall" : idle ? "idle" : "go"}" data-qaline="${i}" title="누르면 배치도와 화면이 기다리는 센서로${l.step ? " — " + esc(l.step) : ""}">
      <td class="st">${stall ? "⏸ 멈춤" : idle ? "… 대기" : done ? "✔ 끝" : "● 진행"}</td><td class="nm">${esc(l.name)}</td>
      <td class="pg"><span class="qa2-bar"><i style="width:${pct}%"></i></span>${idle ? "" : `${Math.min(l.k, l.n)}/${l.n}`}</td>
      <td class="wt">${idle ? "부품이 오기를 기다림" : esc(qaWaitText(l.wait))}</td><td class="sc">${Math.round(l.secs)}초</td><td class="dn" title="끝 지점까지 간 횟수">${l.done ? `완료 ${l.done}` : ""}</td></tr>`;
  }).join("");
  const tz = qaTargetZone(r);
  const zrows = (r?.lines || []).map((l, i) => {              // 줄마다: 이름 · 상태 · 구역 진행(✔ 통과 → ▶ 지금 / ⏸ 멈춤 → ○ 아직)
    const stall = qaStalled(l), idle = l.k === 0;
    const chips = (l.zones || []).map((z, zi) => `${zi ? `<i class="qa2-arr">›</i>` : ""}<span class="qa2-z ${z.state === "now" ? (stall ? "stall" : "now") : z.state}${QA.solved[qaZoneKey(i, z, l.zones)] ? " solved" : ""}${tz && tz.l === l && tz.z === z ? " target" : ""}" data-qazone="${i}.${zi}" title="${esc(z.name)} — ${z.from === z.to ? z.from : `${z.from}~${z.to}`}단계 · 누르면 이 구역을 '지금 푸는 구역'으로(배치도와 화면도 그리로)">${z.state === "done" ? "✔ " : z.state === "now" ? (stall ? "⏸ " : "▶ ") : ""}${esc(z.name)}</span>`).join("");
    return `<div class="qa2-line ${stall ? "stall" : idle ? "idle" : "go"}"><div class="qa2-lh" data-qaline="${i}" title="누르면 배치도와 화면이 기다리는 센서로"><b>${esc(l.name)}</b>
        <span class="st">${stall ? "⏸ 멈춤" : idle ? "… 부품 대기" : l.k > l.n ? "✔ 끝" : "● 진행"}</span><span class="pg">${idle ? "" : `${Math.min(l.k, l.n)}/${l.n}단계 · `}${idle ? "" : esc(qaWaitText(l.wait)) + " · "}${Math.round(l.secs)}초</span>${l.done ? `<span class="dn">완료 ${l.done}</span>` : ""}</div>
      <div class="qa2-zs">${chips}</div></div>`;
  }).join("");
  // 고른 범위만 먼저 보이게(사용자: "유저가 지정한 범위의 설비만 우선적으로 뜨게 만들어, 나머지 다 같이 뜨면 너무 정신 사납다") — 전체 줄·구역은 접어 두고 한 줄 요약만
  const nst = (r?.lines || []).filter(qaStalled).length, ngo = (r?.lines || []).filter((l) => l.k >= 1 && l.k <= l.n && !qaStalled(l)).length;
  qaSet(".qa2-all > summary", r?.lines?.length ? `전체 줄 ${r.lines.length}개 보기 <span class="qa2-sub">— ${nst ? `<b class="qa2-warnc">멈춤 ${nst}</b> · ` : ""}진행 ${ngo} · 대기 ${r.lines.length - nst - ngo} (구역 칩을 누르면 구역 단위로 QA)</span>` : "");
  $(".qa2-all", box).hidden = !r?.lines?.length;
  qaSet(".qa2-lines", zrows);
  // 늘 같은 자리의 진행 단추(사용자: "개선한 다음에 곧바로 적용 후 재시동해 볼 수 있는 버튼이 뭔지 불분명하고 … 눌러도 작동을 안 함") — 지금 누를 것만 파랗게
  const fx = QA.fix, canApply = fx.state === "ready" && !!fx.plan?.can_apply, hasT = !!qaTargetZone(r), busy = !!QA.busy || fx.state === "asking";
  const set = (id, on, hot, text) => { const b2 = $(id); b2.disabled = !on || busy; b2.classList.toggle("primary", !!hot && on && !busy); if (text) b2.textContent = text; };
  set("#qaSend", true, !canApply, fx.state === "asking" ? "① AI가 찾는 중…" : "① AI에게 고치게");
  set("#qaApply", canApply, true, canApply && fx.plan.scene?.length ? "② 적용하고 Factory IO를 다시 열어 돌리기" : "② 적용하고 다시 돌리기");
  set("#qaNextBtn", hasT, fx.state === "applied" || (QA.target?.passes > 0), "③ 됐다 — 다음");
  set("#qaRerun", true, false);
  $("#fvSelClear").hidden = !QA.queue.length; if (QA.queue.length) $("#fvSelClear").textContent = `선택 모두 해제 (${QA.queue.length})`;
  $("#qaBusy").hidden = !QA.busy; $("#qaBusy").innerHTML = QA.busy ? `<span class="spin"></span> ${esc(QA.busy)}` : "";
  const wait = (r?.lines || []).map((l) => l.wait?.dev && FVMAP.partOf(l.wait.dev)?.i).filter((i) => i != null);
  const foc = QA.queue.length ? QA.queue : wait, ftx = QA.queue.length ? QA.queue.map((pi, n) => (n === QA.qi ? `▶${n + 1}` : QA.doneParts[pi] ? `✓${n + 1}` : `${n + 1}`)) : "대기";
  if (FVMAP.L && JSON.stringify([foc, ftx]) !== JSON.stringify([FVMAP.focus || [], FVMAP.focusTx])) FVMAP.setFocus(foc, ftx);      // 배치도: 고른 설비에 차례 번호(없으면 줄마다 기다리는 센서에 "대기")
}
async function qaTick() {
  clearTimeout(QA.timer); if (!QA.on) return;
  const el = document.activeElement;
  if (!document.hidden && !(el && el.matches?.("[data-qastall]"))) { try { const r = await window.pywebview.api.qa_state(); if (r?.ok) { QA.st = r; if (!QA.restored && FVMAP.L) { QA.restored = true; qaRestore(); } qaTrack(r); qaAutoRetry(r); if (typeof qaItemsPaint === "function") qaItemsPaint(r); qaPaint(); qaSave(); } } catch (e) { /* 다음에 */ } }
  QA.timer = setTimeout(qaTick, 700);
}
async function qaPressStart() {
  const r = await api("qa_press_start");
  if (!r?.ok) return;
  toast(`시작 버튼 ${r.dev}을 눌렀습니다` + (r.stop_block ? " — 정지 버튼이 눌린 것으로 읽혀 운전이 유지되지 않을 수 있습니다" : ""), !!r.stop_block, 5000);
}
/* QA 중이었는지를 프로젝트마다 기억 — 세이브를 불러오거나 앱·Factory IO를 다시 켜도 QA 중이던 프로젝트면 곧바로 QA 세션으로(사용자 2026-11-30).
   열쇠에 프로젝트 경로가 들어 있어 작업 세이브(workUi)에도 같이 담긴다. */
const qaOnKey = () => (P.proj?.path ? "gx_qaon_" + P.proj.path : "");
function qaOnMark(on) { const k = qaOnKey(); if (k) { try { localStorage.setItem(k, on ? "1" : "0"); } catch (e) { /* 넘어감 */ } } }
function qaWasOn() {   // QA 중이었나: 표시가 있으면 그것, 없으면(이 기능 전에 QA하던 프로젝트) 단계 막대가 ④ AI와 QA에 있었는지
  const k = qaOnKey(); if (!k) return false;
  if (lsGet(k) === "1") return true;                           // 단계 막대가 ④ AI와 QA에 있으면 QA 중이던 프로젝트로 본다
  try { return (JSON.parse(lsGet("gx_flow_" + P.proj.path) || "{}") || {}).step === 4; } catch (e) { return false; }
}
function qaResume(why, tries = 4) {
  if (!P.proj || QA.on || !qaWasOn()) return false;
  if (tries === 4) toast(`${why} — QA 중이던 프로젝트라 QA 세션을 바로 이어 엽니다`, false, 5000);
  qaStart().then(() => { if (!QA.on && tries > 1) setTimeout(() => qaResume(why, tries - 1), 4000); });   // 켜자마자는 연결 전이라 실패할 수 있다 — 몇 번 더
  return true;
}
async function runStart() {                                  // 래더를 그대로 돌리는 프로젝트: 운전 신호를 줘 공장을 켠다(설계로 만든 래더면 아무것도 안 함)
  const r = await api("run_start"); if (!r?.ok || r.skipped === true) return;
  if (r.still_off?.length) toast("운전 신호가 켜지지 않았습니다 — " + r.still_off.map((s) => `${s.name || s.bit}: ${(s.why || []).join(", ")}`).join(" / "), true, 9000);
  else if (r.pressed?.length || r.saved_signals?.length) toast("공장 가동 — " + [...(r.pressed || []).map((p) => p.button), ...(r.saved_signals || [])].join(" · "), false, 6000);
}
async function qaStart() {
  if (!P.proj) { toast("먼저 프로젝트를 여세요"); return; }
  qaOnMark(true);
  QA.placeholder ??= $("#tutorInput").placeholder; $("#tutorInput").placeholder = "AI에게 시킬 것을 적고 Enter — 본 문제(부품이 여기서 선다) · 바꿀 것(초록 베이스는 푸셔 0으로 밀어 내) · 조건·분류 기준 추가. AI가 직접 고치고 돌려서 확인합니다";
  QA.on = true; QA.st = null; QA.pre = null; QA.fix = { state: "idle" }; QA.target = null; QA.solved = {}; QA.queue = []; QA.qi = 0; QA.doneParts = {}; QA.restored = false; QA.saved = ""; $("#qaBtn").classList.add("on"); $("#qaTb").classList.add("on");
  await openTutor(); qaPaint();
  fvToggle(true); fvMapToggle(true);                          // Factory IO 화면 + 배치도
  const r = await api("qa_start");
  if (!r?.ok) { qaEnd(false); return; }                      // 시작이 실패한 것은 'QA를 끝냄'이 아니다 — 다음에 켤 때도 이어 연다
  QA.pre = r.steps; designCheck(); qaTick();
  if (r.need_reopen) fioRefresh(true, true, r.scene);        // 제어 태그를 방금 이었다 → Factory IO가 장면을 다시 열어야 한다(다시 열기 → 연결 → 실행)
}
function qaEnd(record = true) { if (record) qaOnMark(false); $("#fvSelClear").hidden = true; if (QA.placeholder) $("#tutorInput").placeholder = QA.placeholder; setTimeout(designCheck, 0); QA.on = false; clearTimeout(QA.timer); $("#qaBtn").classList.remove("on"); $("#qaTb").classList.remove("on"); FVMAP.setFocus([]); qaPaint(); }
$("#qaBtn").addEventListener("click", () => (QA.on ? qaEnd() : qaStart()));
$("#qaTb").addEventListener("click", () => (QA.on ? qaEnd() : qaStart()));
$("#fvSelClear").addEventListener("click", () => qaClearSel());
$("#qaSend").addEventListener("click", qaSend);
$("#qaApply").addEventListener("click", () => qaFixApply());
$("#qaNextBtn").addEventListener("click", () => qaNextZone());
$("#qaRerun").addEventListener("click", () => qaReset());
$("#qaProbe").addEventListener("click", () => qaProbeFix());
$("#fvMapBox2").addEventListener("click", (e) => {            // 꺼짐 → 끌어서 넣기 → 끌어서 빼기 → 꺼짐
  FVMAP.boxMode = !FVMAP.boxMode ? "add" : FVMAP.boxMode === "add" ? "sub" : false;
  const b = e.currentTarget; b.classList.toggle("on", FVMAP.boxMode === "add"); b.classList.toggle("sub", FVMAP.boxMode === "sub");
  b.textContent = FVMAP.boxMode === "sub" ? "끌어서 빼기" : FVMAP.boxMode === "add" ? "끌어서 넣기" : "끌어서 고르기";
  $("#fvMap").classList.toggle("boxmode", !!FVMAP.boxMode);
});
camGestures($("#fvImg")); camGestures($("#scImg"));
async function qaReset() {                                   // 줄마다 단계 0 + Factory IO 껐다 켜기 → 처음부터
  if (QA.busy) return false;
  QA.busy = "공장을 처음 상태로 돌려 다시 돌리는 중… (몇 초 걸립니다)"; qaPaint();
  let r = null; try { r = await api("qa_restart"); if (r?.ok && r.memory_cleared) await runStart(); } finally { QA.busy = ""; qaPaint(); }
  if (!r?.ok) return false;
  toast(r.reset ? "처음부터 다시 돌립니다 — Factory IO 장면을 처음 상태로 돌렸습니다" : "단계를 처음으로 돌렸습니다 — Factory IO는 리셋하지 못했습니다(Run 태그가 이어져 있지 않음). Factory IO에서 직접 ⟲ 하세요", !r.reset, 7000);
  return true;
}
document.addEventListener("click", (e) => { if (e.target.closest("[data-qareset]") && !e.target.closest("#qaBoard")) qaReset(); });
/* AI가 정한 Factory IO 장면 설정(Emitter 간격·개수·부품, 센서 감지 거리) — 적용하면 앱이 장면 파일에 넣고 Factory IO를 다시 연다(위치는 못 옮긴다 → '사용자가 옮길 것'은 cannot에) */
const SET_KO = { MinTimeToEmit: "내보내는 간격(최소, 초)", MaxTimeToEmit: "내보내는 간격(최대, 초)", UpTo: "내보낼 총 개수(0 = 제한 없음)", Parts: "내보내는 부품", Bases: "받침(팔레트)", RandomPartPosition: "무작위 위치", RandomPartOrientation: "무작위 방향", Range: "감지 거리(m)" };
function sceneSetHTML(list) {
  if (!list?.length) return "";
  return `<div class="qa2-lab">Factory IO 장면 설정 ${list.length}개 <span class="qa2-sub">— 적용하면 장면 파일에 넣고 Factory IO를 다시 엽니다(백업을 남김)</span></div><table class="qa2-set-t"><tbody>`
    + list.map((c) => `<tr><td><b>${esc((c.name || c.id).split(" | ").join(" · "))}</b><div class="qa2-sub">${esc(SET_KO[c.field] || c.field)}</div></td><td class="v"><s>${esc(c.old || "없음")}</s> → <b>${esc(c.new || "없음")}</b></td><td class="qa2-sub">${esc(c.why || "")}</td></tr>`).join("") + `</tbody></table>`;
}
async function sceneSetAfter(r) {                            // design_fix_apply의 답에 장면 설정이 있었으면: 넣은 결과를 알리고 Factory IO를 다시 연다 → true(새로 고침을 걸었다)
  const sc = r?.scene; if (!sc) return false;
  if (sc.error || !sc.changed) { toast(`장면 설정은 넣지 못했습니다 — ${sc.error || "바꿀 것을 찾지 못함"}`, true, 9000); return false; }
  toast(`Factory IO 장면 설정 ${sc.changed}개를 넣었습니다 — Factory IO를 다시 엽니다 (백업: ${sc.backup.split(/[\\/]/).pop()})`, false, 9000);
  await fioRefresh(true, false);
  return true;
}
/* 수정안을 상황판의 '지금 할 일'에서 받는다(해설 목록의 카드가 아니라) */
async function qaFixAsk(problem, shown, probe) {
  if (QA.fix.state === "asking" || Tutor.busy) return;
  let extra = $("#tutorInput").value.trim(); if (extra) { $("#tutorInput").value = ""; syncClear($("#tutorInput")); }
  const notes = [...(QA.notes || []), extra].filter(Boolean);      // 대기에 올려 둔 피드백 + 지금 칸에 적힌 것 — 이번 수정에 같이 보낸다
  if (QA.notes?.length) { QA.notes = []; if (typeof qaNotesTakeImgs === "function") QA.pendingImgs = [...(QA.pendingImgs || []), ...qaNotesTakeImgs()]; if (typeof qaNotesPaint === "function") qaNotesPaint(); }
  if (notes.length) problem += "\n[사용자가 적어 둔 피드백 — 눈으로 본 사실이다. 이번 수정에서 반드시 다룰 것]\n" + notes.map((n) => "- " + n).join("\n");
  extra = notes.join(" / ");
  /* 모든 'AI에게 고치게'는 도구를 쥔 AI(items.js qaAgentAsk)로 간다 — 아래의 예전 길(수정안만 받아 적용: design_fix)은 태그 잇기·실험·장면 고치기를 못 해
     사용자가 "앱에서 아무리 해달라고 해도 안 되더라"고 했다. 스스로 묻는 경우(qaItemAuto)는 한 번의 시도로 센다. */
  if (typeof qaAgentAsk === "function") {
    if (QA.itemKey) { (QA.itemTries[QA.itemKey] ||= []).push({ cause: "", summary: "(AI에게 시킴)", applied: true }); QA.itemKey = null; }
    QA.itemAuto = false; QA.click = null;
    return qaAgentAsk(problem + (probe ? "\n" + probe : ""), shown + (extra ? ` · ${extra}` : ""));
  }
  QA.fix = { state: "asking", shown: shown + (extra ? ` · 본 것: ${extra}` : ""), problem, probe }; qaPaint();
  const s = await api("design_fix_start", { problem, focus: Tutor.focus?.text, answers: [], click: QA.click || null });
  QA.click = null;
  let r = s;
  while (r?.ok && s?.id) { r = await api("design_fix_poll", s.id); if (!r?.ok || r.state !== "working") break; await new Promise((res) => setTimeout(res, 600)); }
  if (!QA.on) return;
  if (!r?.ok || r.state === "error") { QA.fix = { state: "error", error: r?.error || "실패했습니다", problem, shown }; qaPaint(); return; }
  QA.fix = { state: "ready", id: s.id, plan: r.plan, problem, shown, probe }; qaPaint();
  if (($("#fixAuto").checked || QA.itemAuto) && r.plan.can_apply) qaFixApply();   // [자동 적용] 또는 '멈추면 AI가 자동으로': 오는 대로 넣고 처음부터 다시
  else if (QA.itemAuto && typeof qaItemTried === "function") qaItemTried(r.plan, false);   // 적용할 수정이 없었다 — 한 번의 시도로 센다(되풀이하지 않게)
}
async function qaFixApply() {
  const f = QA.fix; if (f.state !== "ready" || !f.plan.can_apply || QA.busy) return;
  QA.busy = "수정안을 래더와 설계에 넣는 중…"; qaPaint();
  let r = null; try { r = await api("design_fix_apply", f.id); } finally { QA.busy = ""; }
  if (!r?.ok) { QA.fix = { ...f, state: "error", error: r?.error || "적용하지 못했습니다" }; qaPaint(); return; }
  $("#fixUndo").disabled = false; await fixRefresh();
  if (!(await sceneSetAfter(r))) await qaReset();              // 장면 설정을 넣었으면 Factory IO를 다시 열고(새로 고침이 연결·실행까지), 아니면 그냥 처음부터
  if (QA.target) { QA.target.fixes++; QA.target.passes = 0; QA.target.prevK = 0; (QA.target.tries ||= []).push({ cause: String(f.plan.cause || "").slice(0, 500), summary: String(f.plan.summary || "").slice(0, 500) }); }
  if (typeof qaItemTried === "function") qaItemTried(f.plan, true);
  QA.fix = { state: "applied", summary: f.plan.summary }; qaPaint();
}
function qaSend() {                                          // QA 입력칸에서 Enter·[AI에게 고치게]: 적은 문제를 고른 범위(설비·구역)로, 고른 것이 없으면 범위 없이
  const input = $("#tutorInput"), note = input.value.trim(), x = qaTargetZone(QA.st);
  if (AGENT.on || QA.fix.state === "asking" || Tutor.busy || QA.busy) {   // AI가 하는 중 → 버리지 않고 대기에 올린다(끝나면 이어서 시킨다)
    if (note && typeof qaNoteAdd === "function") { input.value = ""; syncClear(input); qaNoteAdd(note); }
    return;
  }
  QA.typed = !!note;                                         // 사용자가 채팅 칸에 직접 적은 피드백이다 → 그 답·보고 위에 "↳ '…'에 대한 답"을 붙인다(단추로 시킨 일에는 안 붙인다)
  if (typeof qaItemSend === "function" && QA.item != null) { input.value = ""; syncClear(input); qaItemSend(note); return; }   // 아이템을 짚었다 → 그 아이템의 문제로
  if (!note) { toast("무엇을 할지 적으세요 — 본 문제(컨베이어가 멈춰서 부품이 서 있다) · 바꿀 것(초록 베이스는 푸셔 0으로 밀어 내 줘) · 조건 추가", true, 6000); input.focus(); return; }
  input.value = ""; syncClear(input);
  // 적은 글이 요청 그 자체다(본 문제 · 래더를 이렇게 바꿔 달라 · 조건 추가). 배치도에서 고른 범위·멈춘 줄은 참고로만 붙인다.
  if (x) return qaFixAsk(`${note}\n\n[사용자가 배치도에서 고른 범위 — 요청이 이곳 이야기일 가능성이 높다]\n${qaTargetProblem(x, "")}`, `${note} (${x.z.part != null ? `설비 ${x.z.name}` : `${x.l.name} · ${x.z.name} 구역`})`);
  const stalls = (QA.st?.lines || []).filter(qaStalled);
  qaFixAsk(note + (stalls.length ? "\n\n[참고 — 지금 멈춰 있는 줄]\n" + stalls.map(qaProblem).join("\n") : ""), note);
}
function qaFixAll() {
  const r = QA.st, f = QA.fix; if (!r) return;
  if (f.state === "error" && f.problem) return qaFixAsk(f.problem, f.shown || "");
  const stalls = r.lines.filter(qaStalled); if (!stalls.length) return;
  qaFixAsk(stalls.map(qaProblem).join("\n"), stalls.map((l) => `${l.name} ${l.k}단계`).join(" · "));
}
function qaBoardAct(e) {
  if (e.target.closest("[data-qastall], summary, .design-diff")) return;
  const ln = e.target.closest("[data-qaline]");
  const go = (d) => { const q = d && FVMAP.partOf(d); if (q) { FVMAP.select(q.i, true); fvPart(q.i); } };
  if (e.target.closest("[data-qareset]")) qaReset();
  else if (e.target.closest("[data-qaend]")) qaEnd();
  else if (e.target.closest("[data-qapress]")) qaPressStart();
  else if (e.target.closest("[data-qarestart]")) qaStart().then(runStart);
  else if (e.target.closest("[data-qafixone]")) {
    const x = qaTargetZone(QA.st); if (!x) return;
    const note = $("#tutorInput").value.trim(), inZone = x.l && x.z.from <= x.l.k && x.l.k <= x.z.to;
    if (!note && !(inZone && qaStalled(x.l)) && !x.z.unused) { toast(`${x.z.part != null ? "이 설비" : "이 구역"}는 지금 멈춰 있지 않습니다 — 무엇이 잘못됐는지 아래 칸에 적고 다시 누르세요`, true, 6000); $("#tutorInput").focus(); return; }
    $("#tutorInput").value = ""; syncClear($("#tutorInput"));
    qaFixAsk(qaTargetProblem(x, note), (x.z.part != null ? `설비 ${x.z.name}` : `${x.l.name} · ${x.z.name} 구역`) + (note ? ` · 본 것: ${note}` : ""));
  }
  else if (e.target.closest("[data-qaqclear]")) qaClearSel();
  else if (e.target.closest("[data-qanext]")) qaNextZone();
  else if (e.target.closest("[data-qaq]")) { qaQueueGo(+e.target.closest("[data-qaq]").dataset.qaq); const q = FVMAP.L?.parts?.[QA.queue[QA.qi]]; if (q) { FVMAP.select(q.i, true); fvPart(q.i); } }
  else if (e.target.closest("[data-qapick]")) { const [a, b2] = e.target.closest("[data-qapick]").dataset.qapick.split("."); qaSetTarget(+a, +b2); }
  else if (e.target.closest("[data-qazone]")) { const [a, b2] = e.target.closest("[data-qazone]").dataset.qazone.split("."); qaSetTarget(+a, +b2); }
  else if (e.target.closest("[data-qafixall]")) qaFixAll();
  else if (e.target.closest("[data-qafixapply]")) qaFixApply();
  else if (e.target.closest("[data-qafixdrop]")) { QA.fix = { state: "idle" }; qaPaint(); }
  else if (e.target.closest("[data-qaundo]")) api("fix_undo").then(async (r) => { if (r?.ok) { await fixRefresh(); QA.fix = { state: "idle" }; qaPaint(); toast("방금 수정을 되돌렸습니다"); } });
  else if (e.target.closest("[data-qaemfix]")) qaFixAsk(`운전 중인데 다음 Emitter가 꺼져 있어 부품이 나오지 않는다: ${QA.st.emitters.filter((x) => (x.bad ?? !x.on) && !x.unused).map((x) => `${x.dev}(${x.name})`).join(", ")}. 이 Emitter들이 켜져야 할 때 켜지게 고쳐 줘(다른 Emitter의 내보내는 방식은 건드리지 말 것).`, "꺼진 Emitter 켜기");
  else if (ln) go(QA.st.lines[+ln.dataset.qaline]?.wait?.dev);
}
// 머리·'지금 할 일'의 단추는 보통의 click으로 받는다(예전엔 전부 pointerdown — 사용자 PC에서 "눌러도 작동을 안 함"). 계속 다시 그리는 줄 표(.qa2-lines)만 pointerdown.
$("#qaBoard").addEventListener("click", (e) => { if (!e.target.closest(".qa2-lines")) qaBoardAct(e); });
// QA 머리 줄은 제목 줄로 옮겼다 — 그 단추도 같은 처리(처음부터 다시는 아래 전역 처리기가 한다)
$("#tutorPane .pane-title").addEventListener("click", (e) => { if (e.target.closest(".qa2-head") && !e.target.closest("[data-qareset]")) qaBoardAct(e); });
$("#tutorPane .pane-title").addEventListener("change", (e) => { const a = e.target.closest("[data-qastall]"); if (a) { QA.stallSec = Math.max(5, +a.value || 25); lsSet("gx_qa_stall", String(QA.stallSec)); } });
$("#qaBoard").addEventListener("pointerdown", (e) => { if (e.target.closest(".qa2-lines")) qaBoardAct(e); });

$("#qaBoard").addEventListener("change", (e) => { const a = e.target.closest("[data-qastall]"); if (a) { QA.stallSec = Math.max(5, +a.value || 25); lsSet("gx_qa_stall", String(QA.stallSec)); } });
$("#tutorList").addEventListener("click", async (e) => {
  const card = TR.card; if (!card || !card.el.contains(e.target)) return;
  if (e.target.closest("[data-trclose]")) { card.el.remove(); TR.card = null; return; }
  if (e.target.closest("[data-trstop]")) { e.target.closest("[data-trstop]").disabled = true; await api("trial_stop"); return; }
  if (e.target.closest("[data-tragain]")) { card.el.remove(); TR.card = null; trialOpen(); return; }
  if (e.target.closest("[data-trrevert]")) {
    const r = await api("trial_revert");
    if (r?.ok) { toast(`처음 래더로 되돌렸습니다 (수정 ${r.undone}개)`); fixRefresh(); card.sig = ""; trialWatch(card); }
    return;
  }
  if (e.target.closest("[data-trgo]")) {
    const cfg = { spec_text: card.info?.spec_text || "" };
    $$("[data-tr]", card.body).forEach((el) => (cfg[el.dataset.tr] = el.value));
    if (!cfg.end) { toast("끝 지점을 고르세요", true); return; }
    const b = e.target.closest("[data-trgo]"); b.disabled = true; b.innerHTML = `<span class="spin"></span> 시작하는 중…`;
    const r = await api("trial_start", cfg);
    if (!r?.ok) { b.disabled = false; b.textContent = "시운전 시작"; return; }
    card.sig = ""; card.applied = 0;
    if ($("#fioView").hidden) fvToggle(true);                // 돌아가는 것을 볼 수 있게 화면 창을 띄운다
    trialWatch(card);
  }
});

$("#fixUndo").addEventListener("click", async () => {
  const r = await api("fix_undo");
  if (!r?.ok) { toast(r?.error || "되돌리지 못했습니다", true); return; }
  $("#fixUndo").disabled = !r.can_undo; fixRefresh(); toast(`되돌렸습니다: ${r.summary || "마지막 수정"}`);
});
$("#fixAuto").addEventListener("change", (e) => saveSettings({ fix_auto: e.target.checked }));
$("#fixRecord").addEventListener("click", async () => {
  const r = await api("recent_events", 60);
  if (!r?.ok) { toast(r?.error || "기록이 없습니다"); return; }
  const card = { el: tutorCard("기록 — 장치가 바뀐 순간", "최근 60초"), topic: "process", turns: [] };
  const a = document.createElement("div"); a.className = "tutor-a"; a.style.fontFamily = "var(--mono)"; a.textContent = r.text; card.el.append(a);
  Tutor.cards.unshift(card);
});

$("#pyBtn").addEventListener("click", () => codeToggle());
$("#tutorBtn").addEventListener("click", () => ($("#tutorPane").hidden ? openTutor() : closeTutor()));
$("#tutorClose").addEventListener("click", () => closeTutor());
$("#tutorTopics").addEventListener("click", (e) => { const b = e.target.closest("[data-topic]"); if (b && !b.disabled) tutorAsk(b.dataset.topic); });
$("#tutorSend").addEventListener("click", () => tutorFollow());
$("#tutorNew").addEventListener("click", () => tutorFollow(true));
/* 해설 패널 크기: 왼쪽 가장자리를 끌어 폭, 가−/가+로 글자 크기, [넓게]로 화면 절반 — 이 PC에 기억 */
function tutorSize(w, fs) {
  const pane = $("#tutorPane");
  if (w != null) { w = Math.round(Math.min(innerWidth * 0.8, Math.max(260, w))); const r = w / innerWidth; document.body.style.setProperty("--tutor-w", (r * 100).toFixed(2) + "vw"); lsSet("gx_tutor_wr", r.toFixed(4)); lsSet("gx_tutor_w", ""); }   // 폭은 창 폭의 비율로 기억(창 크기가 바뀌어도 화면을 차지하는 비율 그대로)
  if (fs != null) { fs = Math.round(Math.min(1.8, Math.max(0.8, fs)) * 10) / 10; pane.style.setProperty("--tutor-fs", fs); lsSet("gx_tutor_fs", fs); }
  $("#tutorWide").textContent = $("#tutorPane").offsetWidth > innerWidth * 0.45 ? "기본 폭" : "넓게";
}
const tutorFs = () => +getComputedStyle($("#tutorPane")).getPropertyValue("--tutor-fs") || 1;
dragSize($("#tutorGrip"), (m) => { $("#tutorGrip").classList.add("drag"); tutorSize(innerWidth - m.clientX); });
addEventListener("mouseup", () => $("#tutorGrip").classList.remove("drag"));
$("#tutorGrip").addEventListener("dblclick", () => tutorSize(380));
$("#tutorFontUp").addEventListener("click", () => tutorSize(null, tutorFs() + 0.1));
$("#tutorFontDown").addEventListener("click", () => tutorSize(null, tutorFs() - 0.1));
$("#tutorWide").addEventListener("click", () => tutorSize($("#tutorPane").offsetWidth > innerWidth * 0.45 ? 380 : innerWidth * 0.5));
(() => { const r = +lsGet("gx_tutor_wr") || 0, w = +lsGet("gx_tutor_w") || 0, fs = lsGet("gx_tutor_fs"); if (r) document.body.style.setProperty("--tutor-w", (r * 100).toFixed(2) + "vw"); else if (w) tutorSize(w); if (fs) $("#tutorPane").style.setProperty("--tutor-fs", fs); })();
$("#tutorStop").addEventListener("click", () => { if (Tutor.busy && Tutor.busy !== "pending") api("ask_stop", Tutor.busy); });
$("#tutorInput").addEventListener("keydown", (e) => {
  if (e.key !== "Enter" || e.isComposing) return;
  if (QA.on) { if (!e.shiftKey) { e.preventDefault(); qaSend(); } return; }   // QA 세션 = 공장을 고치는 AI에게
  if (!e.shiftKey) { e.preventDefault(); tutorFollow(e.altKey); }   // 해설 = 학습용 — 고치는 일은 QA 세션에서
});
$("#tutorList").addEventListener("click", (e) => {
  const s = e.target.closest(".steplink"), d = e.target.closest(".devlink");
  if (s) tutorGoStep(+s.dataset.step); else if (d) tutorGoInstr(+d.dataset.i);
});
$("#tutorLevel").addEventListener("click", () => $("#levelChip").click());

/* ================================================================ PLC 실행 · 상태 ================================================================ */
async function setRun(run) { await api("plc_run", run); pollState(true); }
$("#runBtn").addEventListener("click", () => setRun(!P.state?.running));
$("#plcChip").addEventListener("click", () => (P.proj ? setRun(!P.state?.running) : openFile()));
$("#resetBtn").addEventListener("click", async () => { await api("plc_reset"); pollState(true); toast("모든 장치를 0으로 돌렸습니다"); });

let pollTimer = 0;
async function pollState(once = false) {
  clearTimeout(pollTimer);
  if (window.pywebview?.api?.plc_state && !document.hidden) {
    try {
      const r = await window.pywebview.api.plc_state();
      if (r?.ok) {
        P.state = r.state; paintState();
        if (r.rev !== undefined && P.rev !== undefined && r.rev !== P.rev) aiChanged();   // AI(조작 창구)가 뭔가 바꿨다 → 화면을 다시 읽는다
        P.rev = r.rev;
        if (r.tutor_rev !== undefined && r.tutor_rev !== Tutor.rev) { Tutor.rev = r.tutor_rev; if (r.tutor_rev) tutorIncoming(); }
      }
    } catch (e) { /* 다음에 다시 */ }
  }
  if (!once) pollTimer = setTimeout(pollState, P.state?.running || P.state?.link || P.state?.mbserver ? 150 : 500);
  else pollTimer = setTimeout(pollState, 150);
}
const STOP_KIND = { need: "필요해서 멈춤", fix: "수정 중", user: "직접 세움", unknown: "까닭 없음 — 곧 RUN" };
function stopReasonHTML(w) {                                  // 멈춘 까닭 띠 — 고장이 아님을 분명히
  if (!w) return "";
  const ic = { need: "⏸", fix: "🔧", user: "✋", unknown: "⚠" }[w.kind] || "■";
  return `<div class="stop-why ${esc(w.kind)}"><span class="sw-ic">${ic}</span><div><b>PLC STOP — ${esc(w.title)}</b><div class="sw-d">${esc(w.detail)}${w.since ? ` · ${w.since}초째` : ""}</div></div></div>`;
}
function paintState() {
  const st = P.state;
  const running = !!st?.running;
  $("#plcDot").className = "dot " + (running ? "on" : "off");
  const why = !running ? st?.stop_reason : null;          // 왜 멈췄나 — 필요해서 · 수정 중 · 직접 · 까닭 없음(사용자: "확실하게 보이게")
  $("#plcLabel").textContent = !st ? "STOP" : st.stopped ? "STOP (명령)" : running ? "RUN" : why ? `STOP · ${STOP_KIND[why.kind] || ""}` : "STOP";
  $("#plcChip").dataset.why = why?.kind || "";
  $("#plcChip").title = why ? `${why.title}\n${why.detail}` : "PLC RUN/STOP (F5)";
  $("#runIcon").textContent = running ? "■" : "▶";
  $("#runText").textContent = running ? "STOP" : "RUN";
  $("#runBtn").classList.toggle("running", running);
  $("#plcChip").classList.toggle("live", running);
  tabTitles(); connPaint();
  $("#aiCtlChip").hidden = !st?.ai; $("#aiCtlChip").textContent = st?.ai ? `AI: ${MCP_LEVELS[st.ai] || ""}` : "";
  const fc = st?.forced?.length || 0;
  $("#forcedChip").hidden = !fc; $("#forcedChip").textContent = fc ? `강제 ${fc}개` : "";

  const link = st?.link;
  $("#fioDot").className = "dot " + (!link ? "off" : link.connected ? "on" : "warn");
  const opc = st?.opc;
  const mbs = st?.mbserver;
  const parts = [link && (link.connected ? (link.role === "rtu_master" ? "RTU 마스터" : "Modbus 연결") : "Modbus 다시 연결 중"),
    mbs && (mbs.role === "rtu_slave" ? "RTU 슬레이브" : "Modbus 서버"), opc?.running && "OPC UA 서버"].filter(Boolean);
  $("#fioLabel").textContent = parts.length ? parts.join(" + ") : "연결 없음";
  if (opc?.running || mbs) $("#fioDot").className = "dot on";
  const os = $("#oStatus");
  const otags = (opc?.tags || 0) + (opc?.aliases || 0);           // 장치 태그 + 이름 붙은 태그(opc_tags)
  os.innerHTML = `<span class="dot ${opc?.running ? "on" : "off"}"></span> ${opc?.running ? `켜짐 · 태그 ${otags}개${opc.clients != null ? ` · 붙은 클라이언트 ${opc.clients}` : ""}` : "꺼짐"}`;
  const onote = $("#oTagNote");
  const named = !!(opc?.aliases || P.proj?.mapping?.opc_tags?.length);
  const od = $("#oDelay");                                         // OPC 신호 지연(이 프로젝트) — 고치는 중이 아니면 지금 값으로
  if (od && document.activeElement !== od && !od.dataset.dirty) od.value = P.proj?.mapping?.opc_delay_ms || 0;
  if (od) od.closest(".o-delay").hidden = !named;
  const osc = $("#oScale");                                        // PLC 시간 배율(이 프로젝트)
  if (osc && document.activeElement !== osc) osc.value = String(Math.round(+(P.proj?.mapping?.plc_time_scale || 1)));
  const hnote = $("#oHelpNote");
  if (hnote) hnote.innerHTML = named
    ? "이 프로젝트는 OPC 태그 표(아래)가 정해져 있어, Factory IO 장면의 OPC 항목 이름이 그 태그 이름과 같습니다 — 장면을 열고 CONNECT만 누르면 됩니다(끌어 놓을 필요 없음)."
    : "OPC는 매핑 표가 필요 없습니다 — 프로그램이 쓰는 모든 장치가 태그로 나옵니다. 아래 표의 이름(메모)은 태그 설명으로 들어갑니다.";
  if (onote) onote.innerHTML = named
    ? `태그: 이 프로젝트의 OPC 태그 표(아래) 그대로 <code>ns=2;s=이름</code> — 예 <code>ns=2;s=Z1_EMIT</code>. 비트는 Boolean, 값은 Int32, 실수 태그는 Float(장치 값 ÷ 배율). Factory IO가 쓴 값은 PLC로, PLC 값은 태그로 갑니다.`
    : `태그: <code>Objects / PLC / X0</code> … (NodeId <code>ns=2;s=X0</code>). 비트는 Boolean, D는 Int16. 클라이언트가 쓴 값은 PLC로, PLC 값은 태그로 갑니다.`;
  $("#oEndpoint").hidden = !opc?.running; $("#oUrl").textContent = opc?.endpoint || "";
  $("#oError").hidden = !opc?.error; $("#oError").textContent = opc?.error || "";
  const fs = $("#fStatus"), fe = $("#fError");
  if (typeof mbIsServer === "function" && mbIsServer()) {            // 슬레이브 쪽 역할의 상태
    const mine = mbs && mbs.role === MBR.role;
    fs.innerHTML = `<span class="dot ${mine ? "on" : "off"}"></span> ${mine ? `켜짐 (${esc(mbs.info)}) · 요청 ${mbs.requests.toLocaleString()}번` : mbs ? `다른 역할로 켜져 있음 (${esc(mbs.info)})` : "꺼짐"}`;
    fe.hidden = !mbs?.error; fe.textContent = mbs?.error ? `오류: ${mbs.error}` : "";
  } else {
    const mine = link && (link.role || "tcp_client") === (MBR.role);
    fs.innerHTML = `<span class="dot ${!link ? "off" : !mine ? "off" : link.connected ? "on" : "warn"}"></span> ${!link ? "연결 안 됨" : !mine ? "다른 역할로 연결돼 있음" : link.connected ? `연결됨 (${esc(link.role === "rtu_master" ? link.host : `${link.host}:${link.port}`)})` : "다시 연결 중…"}`;
    fe.hidden = !link?.error; fe.textContent = link?.error ? `연결 오류: ${link.error} — 2초마다 다시 시도합니다` : "";
  }
  if (!st) return;
  $("#scanInfo").textContent = `스캔 ${st.scan.toLocaleString()} · ${st.scan_ms} ms`;
  // 래더 모니터
  $$("#ladder .contact").forEach((g) => {
    const i = g.dataset.i, v = st.contacts[i];
    let on = v === true;
    if (v === undefined && g.dataset.dev) {               // 아직 한 번도 안 돈 접점은 장치 값으로
      const b = !!st.bits[g.dataset.dev];
      on = g.dataset.neg ? !b : b;
    }
    g.classList.toggle("on", on);
  });
  $$("#ladder .coil").forEach((g) => {
    const dev = g.dataset.dev;
    g.classList.toggle("on", dev ? !!st.bits[dev] : st.power[g.dataset.i] === true);
  });
  $$("#ladder .feed").forEach((w) => w.classList.toggle("on", st.power[w.dataset.coil] === true));
  $$("#ladder [data-mdev]").forEach((t) => {
    const d = t.dataset.mdev, m = d.match(/^(T|ST|C)(\d+)$/);
    const key = m ? ({ T: "TN", ST: "SN", C: "CN" })[m[1]] + m[2] : d;
    const v = st.words[key];
    t.textContent = v === undefined ? "" : String(v);
  });
  paintDevices(st);
  paintMapValues(st);
}
/* 워치 창: 프로그램이 쓰는 장치 표 (GX Works2 워치처럼 — 장치 · 현재값 · 형식 · 코멘트) */
function paintDevices(st) {
  const box = $("#devList");
  const bits = Object.keys(st.bits).filter((k) => !/^SM(40[0-3]|409|41[0-3])$/.test(k)).sort(devSort);
  const words = Object.keys(st.words).filter((k) => !/^SD(21[0-6]|520)$/.test(k)).sort(devSort);
  const sig = bits.join() + "|" + words.join();
  if (box.dataset.sig !== sig) {
    box.dataset.sig = sig;
    box.innerHTML = `<table class="wt"><thead><tr><th>장치</th><th>현재값</th><th>강제</th><th>형식</th><th>코멘트</th></tr></thead><tbody>`
      + bits.map((b) => `<tr class="bit" data-bit="${b}"><td class="dev">${b}</td><td class="val" title="더블클릭: ON/OFF">OFF</td>
          <td class="frc"><button data-force="${b}" data-v="1" title="ON으로 고정">ON</button> <button data-force="${b}" data-v="0" title="OFF로 고정">OFF</button> <button data-unforce="${b}" title="강제 풀기">풀기</button></td>
          <td class="typ">비트</td><td class="cmt">${esc(devName(b))}</td></tr>`).join("")
      + words.map((w) => `<tr class="word" data-wdev="${w}"><td class="dev">${w}</td><td class="val"><input type="number" data-word="${w}" title="값을 넣고 Enter"></td>
          <td class="frc"><button data-forcew="${w}" title="지금 칸의 값으로 고정">이 값 고정</button> <button data-unforce="${w}" title="강제 풀기">풀기</button></td>
          <td class="typ">워드(10진)</td><td class="cmt">${esc(devName(w))}</td></tr>`).join("")
      + `</tbody></table>`;
    wtRefreshFind();
  }
  const F = new Set(st.forced || []);
  $$("tr.bit", box).forEach((tr) => {
    const d = tr.dataset.bit, on = !!st.bits[d], f = F.has(d);
    tr.classList.toggle("on", on); tr.classList.toggle("forced", f); tr.cells[1].textContent = on ? "ON" : "OFF";
    tr.querySelector('[data-v="1"]').classList.toggle("on", f && on); tr.querySelector('[data-v="0"]').classList.toggle("on", f && !on);
  });
  $$("tr.word", box).forEach((tr) => { const f = F.has(tr.dataset.wdev); tr.classList.toggle("forced", f); tr.querySelector("[data-forcew]").classList.toggle("on", f); });
  $$("#ladder .el").forEach((g) => g.classList.toggle("forced", !!g.dataset.dev && F.has(g.dataset.dev)));
  $$("input[data-word]", box).forEach((inp) => { if (document.activeElement !== inp) inp.value = st.words[inp.dataset.word] ?? 0; });
  $("#warnList").innerHTML = st.warnings?.length ? `<h4>알림</h4>` + st.warnings.map((w) => `<p class="note bad-note">${esc(w)}</p>`).join("") : "";
}
const devSort = (a, b) => {
  const [, da, na] = a.match(/^([A-Z]+)([0-9A-F]+)$/) || [, a, "0"], [, db, nb] = b.match(/^([A-Z]+)([0-9A-F]+)$/) || [, b, "0"];
  const order = ["X", "Y", "M", "L", "B", "F", "S", "SM", "TS", "SS", "CS", "D", "W", "R", "ZR", "Z", "TN", "SN", "CN", "SD"];
  const oa = order.indexOf(da), ob = order.indexOf(db);
  if (da !== db) return (oa < 0 ? 99 : oa) - (ob < 0 ? 99 : ob) || da.localeCompare(db);
  const hex = ["X", "Y", "B", "W"].includes(da);
  return parseInt(na, hex ? 16 : 10) - parseInt(nb, hex ? 16 : 10);
};
$("#devList").addEventListener("click", async (e) => {
  const fb = e.target.closest("[data-force]"), fw = e.target.closest("[data-forcew]"), uf = e.target.closest("[data-unforce]");
  if (fb) await api("plc_force", fb.dataset.force, fb.dataset.v === "1", true);
  else if (fw) { const inp = $(`input[data-word="${fw.dataset.forcew}"]`); await api("plc_force", fw.dataset.forcew, Math.trunc(+inp.value || 0), true); }
  else if (uf) await api("plc_force", uf.dataset.unforce, null, false);
  else return;
  pollState(true);
});
async function unforceAll() {
  if (!P.state?.forced?.length) return;
  await api("plc_force", null, null, false); toast("강제를 모두 풀었습니다"); pollState(true);
}
$("#unforceAll").addEventListener("click", unforceAll);
$("#forcedChip").addEventListener("click", unforceAll);
$("#devList").addEventListener("dblclick", async (e) => {
  const tr = e.target.closest("tr.bit");
  if (tr) { await api("plc_write", tr.dataset.bit, !tr.classList.contains("on")); pollState(true); }
});
/* 워치 찾기: 장치는 정확히 같은 이름(T1 → 워치의 TS1·TN1, C1 → CS1·CN1, ST1 → SS1·SN1), 코멘트는 일부.
   Enter = 다음, Shift+Enter = 이전(돌아감). 찾은 줄 = 노랑, 지금 줄 = 진한 노랑, n/m.
   워치를 마지막으로 누른 상태면 Ctrl+F가 이 칸으로 온다 */
const WTF = { q: "", hits: [], k: -1, at: "" };
const wtRows = () => $$("#devList tbody tr");
const wtDev = (tr) => tr.dataset.bit || tr.dataset.wdev;
function wtHits(q) {
  if (!q) return [];
  const dq = devKey(q), m = dq.match(/^(T|ST|C)(\d+)$/);
  const keys = new Set([dq, ...(m ? { T: ["TS", "TN"], ST: ["SS", "SN"], C: ["CS", "CN"] }[m[1]].map((p) => p + m[2]) : [])]);
  return wtRows().map(wtDev).filter((d) => keys.has(devKey(d)) || devName(d).toUpperCase().includes(q));
}
function wtPaint() {
  wtRows().forEach((tr) => { const d = wtDev(tr); tr.classList.toggle("found", WTF.hits.includes(d)); tr.classList.toggle("cur", !!WTF.q && d === WTF.at); });
  const c = $("#wtFindCount");
  c.hidden = !WTF.q;
  c.textContent = !WTF.hits.length ? "0/0" : WTF.k < 0 ? `${WTF.hits.length}개` : `${WTF.k + 1}/${WTF.hits.length}`;
  c.classList.toggle("none", !!WTF.q && !WTF.hits.length);
}
function wtFindGo(dir) {        // dir: 0 = 지금 줄부터 첫 곳, 1 = 다음, -1 = 이전
  const q = $("#wtFind").value.trim().toUpperCase();
  if (q !== WTF.q) { WTF.q = q; WTF.hits = wtHits(q); WTF.k = -1; }
  if (!WTF.hits.length) { wtPaint(); return; }
  const n = WTF.hits.length;
  if (WTF.k < 0) {
    const order = wtRows().map(wtDev), from = order.indexOf(WTF.at);
    const before = WTF.hits.filter((d) => order.indexOf(d) < from).length;
    WTF.k = dir < 0 ? (before - 1 + n) % n : before % n;
  } else WTF.k = (WTF.k + (dir || 1) + n) % n;
  WTF.at = WTF.hits[WTF.k];
  wtPaint();
  wtRows().find((tr) => wtDev(tr) === WTF.at)?.scrollIntoView({ block: "nearest" });
}
function wtRefreshFind() {      // 표를 다시 짠 뒤
  if (WTF.q) { WTF.hits = wtHits(WTF.q); WTF.k = WTF.hits.indexOf(WTF.at); }
  wtPaint();
}
$("#wtFind").addEventListener("input", (e) => {
  WTF.q = ""; WTF.k = -1;
  if (!e.target.value.trim()) { WTF.hits = []; wtPaint(); return; }
  wtFindGo(0);
});
$("#devList").addEventListener("click", (e) => {
  const tr = e.target.closest("tbody tr");
  if (!tr || e.target.closest("button, input")) return;
  WTF.at = wtDev(tr); WTF.k = WTF.hits.indexOf(WTF.at); wtPaint();
});
/* 떠 있는 찾기 상자(명령 목록·워치 공통): ↑·↓·✕, 입력칸에서 Enter 다음 · Shift+Enter 이전 · Esc 닫기.
   닫으면 찾은 표시를 지우고(clear) 글은 남겨 둔다 — 다시 열면 그 글로 다시 칠한다(reopen) */
function findBox(boxSel, inputSel, { go, clear, reopen, before }) {
  const b = $(boxSel), f = $(inputSel);
  const close = () => { if (b.hidden) return false; b.hidden = true; clear(); if (b.contains(document.activeElement)) document.activeElement.blur(); return true; };
  const open = () => {
    if (before && before() === false) return;
    if (b.hidden) { b.hidden = false; if (f.value.trim()) reopen(f.value.trim().toUpperCase()); }
    f.focus(); f.select();
  };
  b.querySelector("[data-fprev]").addEventListener("click", () => go(-1));
  b.querySelector("[data-fnext]").addEventListener("click", () => go(1));
  b.querySelector("[data-fclose]").addEventListener("click", close);
  b.addEventListener("mousedown", (e) => { if (e.target.closest("button")) e.preventDefault(); });
  f.addEventListener("keydown", (e) => {
    if (e.isComposing) return;
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); return; }
    if (e.key === "Enter") { e.preventDefault(); go(e.shiftKey ? -1 : 1); }
  });
  return { open, close, toggle: () => (b.hidden ? open() : close()), isOpen: () => !b.hidden };
}
const WTBOX = findBox("#wtFindBox", "#wtFind", {
  go: (d) => wtFindGo(d),
  clear: () => { WTF.q = ""; WTF.hits = []; WTF.k = -1; wtPaint(); },
  reopen: (q) => { WTF.q = q; wtRefreshFind(); },
  before: () => { if ($("#devPanel").hidden) togglePane("watch"); },
});
$("#wtFindBtn").addEventListener("click", () => WTBOX.toggle());
$("#devPanel").addEventListener("keydown", (e) => { if (e.key === "Escape" && !typing(e.target) && WTBOX.close()) e.preventDefault(); });
/* Ctrl+F가 어느 찾기 칸으로 갈지: 마지막으로 누른 곳이 워치면 워치, 아니면 지금 화면 */
let lastPane = "";
document.addEventListener("mousedown", (e) => { lastPane = e.target.closest("#devPanel") ? "watch" : e.target.closest("main, .toolbar, #navPane") ? "" : lastPane; }, true);
function ctrlF(view) {
  if (typeof mapFindWants === "function" && mapFindWants()) return mapFindOpen();      // 배치도(Factory IO 화면 창)를 보고 있었다 → 배치도 찾기(mapfind.js)
  if (lastPane === "watch" || document.activeElement?.closest?.("#devPanel")) return WTBOX.open();
  if (view === "il") return ILBOX.open();
  findFocus();
}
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
  $("#mHost").value = s.mb_srv_host || "127.0.0.1"; $("#mPort").value = s.mb_srv_port ?? 502; $("#mUnit").value = s.mb_srv_unit ?? 1;
  $("#mSerial").value = s.mb_serial || ""; $("#mSerialS").value = s.mb_serial_slave || "";
  $("#mBaud").value = String(s.mb_baud ?? 9600); $("#mParity").value = s.mb_parity || "N"; $("#mStop").value = String(s.mb_stopbits ?? 1);
  mbRole(s.mb_role || "tcp_client", false);
  initClearables($("#view-io"));
}
/* Modbus 네 역할 (ModbusHD처럼): 마스터 쪽 = TCP 클라이언트 · RTU 마스터(fio_connect), 슬레이브 쪽 = TCP 서버 · RTU 슬레이브(mb_server_start).
   마스터 쪽 하나와 슬레이브 쪽 하나는 같이 켜 둘 수 있다. */
const MBR = { role: "tcp_client" };
const MB_HELP = {
  tcp_client: "이 앱이 클라이언트 — Factory IO(Modbus TCP/IP Server)나 다른 서버에 붙어, 매 스캔마다 센서를 읽고 출력을 씁니다.",
  rtu_master: "이 앱이 마스터 — 직렬 포트(RS-232/485 변환기)에 달린 슬레이브 장치를 매 스캔마다 읽고 씁니다. 표의 뜻은 TCP 클라이언트와 같습니다.",
  tcp_server: "이 앱(PLC)이 서버 — SCADA·HMI·다른 PLC·ModbusHD 같은 마스터가 붙습니다. 아래 표를 거울처럼 씁니다: 센서 표(X) = 코일(마스터가 쓰면 X로), 출력 표(Y) = Discrete Input(읽기), 아날로그 센서 표 = Holding Register(쓰면 D로), 아날로그 출력 표 = Input Register(읽기).",
  rtu_slave: "이 앱(PLC)이 슬레이브 — 직렬 포트의 마스터가 묻는 것에 답합니다. 표의 뜻은 TCP 서버와 같습니다(센서 표 = 코일, 출력 표 = Discrete Input …).",
};
const mbIsServer = () => MBR.role === "tcp_server" || MBR.role === "rtu_slave";
function mbRole(role, save = true) {
  MBR.role = MB_HELP[role] ? role : "tcp_client";
  $$("#mbRoles button").forEach((b) => b.classList.toggle("on", b.dataset.role === MBR.role));
  $$("#view-io [data-mb]").forEach((el) => (el.hidden = !el.dataset.mb.split(" ").includes(MBR.role)));
  $("#mbHelp").textContent = MB_HELP[MBR.role];
  $("#fConnect").textContent = mbIsServer() ? "켜기" : "연결";
  $("#fDisconnect").textContent = mbIsServer() ? "끄기" : "끊기";
  if (MBR.role.startsWith("rtu")) mbSerialPorts();
  if (save && S.settings.mb_role !== MBR.role) { S.settings.mb_role = MBR.role; api("save_settings", { mb_role: MBR.role }); }
  if (P.state) paintState();
}
async function mbSerialPorts() {
  const r = await api("serial_ports");
  if (r?.ok) $("#serialList").innerHTML = r.ports.map((p) => `<option value="${esc(p.port)}">${esc(p.name)}</option>`).join("");
}
$("#mbRoles").addEventListener("click", (e) => { const b = e.target.closest("[data-role]"); if (b) mbRole(b.dataset.role); });
const mbSerialCfg = () => ({ mb_baud: +$("#mBaud").value || 9600, mb_parity: $("#mParity").value, mb_stopbits: +$("#mStop").value || 1 });
$("#fConnect").addEventListener("click", async () => {
  if (!P.proj) { toast("먼저 프로젝트를 여세요", true); return; }
  if (P.mapDirty) { const ok = await saveMap(); if (!ok) return; }
  const b = $("#fConnect"), label = b.textContent;
  b.disabled = true; b.innerHTML = `<span class="spin"></span> ${mbIsServer() ? "켜는 중…" : "연결하는 중…"}`;
  const scan = { scan_ms: +$("#fScan").value || 20 };
  let r;
  if (MBR.role === "tcp_client") r = await api("fio_connect", { mb_master: "tcp", fio_host: $("#fHost").value.trim() || "127.0.0.1", fio_port: +$("#fPort").value || 502, fio_unit: +$("#fUnit").value || 1, ...scan });
  else if (MBR.role === "rtu_master") r = await api("fio_connect", { mb_master: "rtu", mb_serial: $("#mSerial").value.trim(), fio_unit: +$("#fUnit").value || 1, ...mbSerialCfg(), ...scan });
  else if (MBR.role === "tcp_server") r = await api("mb_server_start", { mb_slave: "tcp", mb_srv_host: $("#mHost").value, mb_srv_port: +$("#mPort").value || 502 });
  else r = await api("mb_server_start", { mb_slave: "rtu", mb_serial_slave: $("#mSerialS").value.trim(), mb_srv_unit: +$("#mUnit").value || 1, ...mbSerialCfg() });
  b.disabled = false; b.textContent = label;
  if (r?.ok) {
    S.settings = r.settings;
    toast(({ tcp_client: "Factory IO에 연결했습니다. RUN(F5)을 누르면 PLC가 돕니다.", rtu_master: "직렬 포트를 열었습니다 — 슬레이브 장치를 매 스캔마다 읽고 씁니다.",
      tcp_server: `Modbus TCP 서버를 켰습니다 (${r.mbserver?.info}) — 마스터가 붙기를 기다립니다.`, rtu_slave: `Modbus RTU 슬레이브로 켰습니다 (${r.mbserver?.info}).` })[MBR.role], false, 4500);
  }
  pollState(true);
});
$("#fDisconnect").addEventListener("click", async () => { await api(mbIsServer() ? "mb_server_stop" : "fio_disconnect"); pollState(true); });
$("#fioChip").addEventListener("click", () => show("io"));

function renderMap() {
  const grid = $("#mapGrid");
  if (!P.proj) { grid.innerHTML = `<p class="note">프로젝트를 열면 프로그램에서 쓰는 장치로 매핑 표를 자동으로 채웁니다.</p>`; return; }
  const m = P.mapDraft || JSON.parse(JSON.stringify(P.proj.mapping));
  P.mapDraft = m;
  m.names ||= {};
  const opcHTML = opcTagsHTML(P.proj.mapping);
  if (opcHTML && !P.opcTabShown) {                         // OPC로 붙는 프로젝트면 연결 칸도 OPC 탭으로(한 번만 — 사용자가 바꾸면 그대로)
    P.opcTabShown = true;
    $$("#connTabs button").forEach((x) => x.classList.toggle("on", x.dataset.conn === "opc"));
    $$("[data-connpane]").forEach((el) => (el.hidden = el.dataset.connpane !== "opc"));
  }
  // 표는 위의 연결 탭을 따른다(사용자: "opc 연결 상태인데 modbus 매핑표라고 되어 있다"): OPC 탭 = 이 프로젝트의 OPC 태그 표, Modbus 탭 = Modbus 주소 표.
  // OPC 태그 표가 없는 프로젝트는 OPC 탭에서도 Modbus 표를 그대로 둔다(그때 OPC는 장치 이름 그대로 태그가 되어 표가 필요 없다).
  const opcView = !!opcHTML && ($("#connTabs .on")?.dataset.conn || "opc") === "opc";
  $("#mapTitle").textContent = opcView ? "OPC 태그" : opcHTML ? "Modbus 매핑 (이 프로젝트는 OPC로 붙습니다 — Modbus로 붙일 때만 씀)" : "I/O 매핑";
  for (const id of ["mapAuto", "mapSave", "autoSetupBtn"]) { const b = $("#" + id); if (b) b.hidden = opcView; }
  if (opcView) { grid.innerHTML = opcHTML; $("#mapDirty").hidden = true; return; }
  grid.innerHTML = MAP_SECTS.map(([k, title, addrH, devH]) => {
    const rows = Object.entries(m[k] || {}).sort((a, b) => a[1] - b[1]);
    return `<div class="panel map" data-sect="${k}"><h3>${title} <small>${rows.length}개</small></h3>
      <table><thead><tr><th>${devH}</th><th>${addrH}</th><th>이름(메모)</th><th>지금 값</th><th></th></tr></thead><tbody>
      ${rows.map(([dev, addr]) => `<tr data-dev="${esc(dev)}"><td><input type="text" data-f="dev" value="${esc(dev)}"></td><td><input type="number" data-f="addr" min="0" value="${addr}"></td><td><input type="text" data-f="name" value="${esc(m.names[dev] || "")}" placeholder="예: 시작 버튼"></td><td class="val" data-val="${esc(dev)}">-</td><td><button class="btn ghost small" data-del title="빼기">✕</button></td></tr>`).join("")}
      </tbody></table><button class="btn small" data-add>+ 줄 추가</button></div>`;
  }).join("");
  $("#mapDirty").hidden = !P.mapDirty;
}
/* 이름 붙은 OPC 태그(매핑의 opc_tags — 다른 브리지에 맞춘 장면): 장면이 붙는 이름 그대로 네 묶음으로(사용자: "opc io 연결 내역들 여기 다 떠야 하는 거 아닌가").
   방향은 태그의 dir(to_plc = Factory IO → PLC), 없으면 장치로 어림(X = 센서). 읽기 전용 — 태그는 팀의 태그 표(io/tag_list.csv)에서 만든 것이라 여기서 고치지 않는다. */
function opcTagsHTML(map) {
  const tags = map?.opc_tags || [];
  if (!tags.length) return "";
  const names = map.names || {};
  const inbound = (t) => (t.dir ? t.dir === "to_plc" : /^X/i.test(t.dev));
  const groups = [["센서 → PLC (디지털)", (t) => inbound(t) && t.type === "bit"], ["PLC → 액추에이터 (디지털)", (t) => !inbound(t) && t.type === "bit"],
                  ["아날로그·값 → PLC", (t) => inbound(t) && t.type !== "bit"], ["PLC → 아날로그·값", (t) => !inbound(t) && t.type !== "bit"]];
  const kind = (t) => (t.type === "float" ? `실수 ÷${t.scale || 1}` : t.type === "word" ? "정수" : "비트");
  return `<div class="panel map-opc-head"><h3>OPC UA 태그 <small>${tags.length}개 — Factory IO는 <code>ns=2;s=이름</code>으로 붙습니다</small></h3></div>` + groups.map(([title, f]) => {
    const rows = tags.filter(f);
    return `<div class="panel map map-opc"><h3>${title} <small>${rows.length}개</small></h3>
      <table><thead><tr><th>OPC 태그</th><th>PLC 장치</th><th>형식</th><th>이름(메모)</th><th>지금 값</th></tr></thead><tbody>
      ${rows.map((t) => `<tr><td><code>${esc(t.name)}</code></td><td>${esc(t.dev)}</td><td>${kind(t)}</td><td>${esc(names[t.dev] || "")}</td><td class="val" data-val="${esc(t.dev)}"${t.type === "float" ? ` data-scale="${t.scale || 1}"` : ""}>-</td></tr>`).join("")}
      </tbody></table></div>`;
  }).join("");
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
    else if (d in st.words) { const sc = +td.dataset.scale || 0; td.textContent = sc ? `${(st.words[d] / sc).toFixed(2)} (${st.words[d]})` : st.words[d]; td.className = "val"; }
    else if (/^[XYMLBF][0-9A-F]+$/i.test(d)) { td.textContent = "OFF"; td.className = "val"; }     // 상태에는 켜진 비트·0 아닌 워드만 온다
    else if (/^[DWR]\d+$/i.test(d)) { td.textContent = td.dataset.scale ? "0.00 (0)" : "0"; td.className = "val"; }
  });
}

/* ---------------- 자동 세팅: 조사 → 안(규칙 + AI) → 확인 → 적용 ---------------- */
const AS = { plan: null, chosen: {} };   // chosen = 사용자가 고른 선택지(장면·매핑 방식) — 고르면 그 값으로 안을 다시 만든다
const AS_TABLE = { inputs: "센서 → PLC", outputs: "PLC → 액추에이터", input_registers: "아날로그 센서 → PLC", holding_registers: "PLC → 아날로그" };
function openAutoSetup() {
  if (!P.proj) { toast("먼저 프로젝트를 여세요", true); return; }
  AS.plan = null; AS.chosen = {};
  $("#asPlan").hidden = $("#asOpts").hidden = true; $("#asApply").disabled = true; $("#asBusy").textContent = "";
  $("#asAiLabel").textContent = $("#aiLabel").textContent ? `— ${$("#aiLabel").textContent} (연결이 안 되면 규칙으로 만든 안)` : "";
  $("#autoDlg").showModal();
}
$("#autoSetupBtn").addEventListener("click", openAutoSetup);
$("#asGo").addEventListener("click", async () => {
  const b = $("#asGo"); b.disabled = true; $("#asApply").disabled = true;
  const useAi = $("#asUseAi").checked;
  $("#asBusy").innerHTML = `<span class="spin"></span> ${useAi ? "조사하고 AI에게 묻는 중… (몇 초~1분)" : "조사하는 중…"}`;
  if (useAi) AI_PENDING++;
  const r = await api("auto_setup_plan", $("#asHint").value, useAi, AS.chosen);
  if (useAi) AI_PENDING--;
  b.disabled = false; $("#asBusy").textContent = "";
  if (!r?.ok) return;
  AS.plan = r.plan;
  const d = r.diff, li = (a) => a.map((x) => `<li>${esc(x)}</li>`).join("");
  const fio = r.found.factoryio;
  const choices = (r.plan.choices || []).map((c) => `<label>${esc(c.label)} <select data-aschoice="${esc(c.id)}">${c.options.map((o) =>
    `<option value="${esc(o.value)}"${o.value === c.value ? " selected" : ""}>${esc(o.label)}${o.hint ? ` — ${esc(o.hint)}` : ""}</option>`).join("")}</select></label>`).join("");
  const found = (fio ? `<li>Factory IO: ${fio.running ? "켜져 있음" : "꺼져 있음"}${fio.server ? ` · Modbus 서버 <code>${esc(fio.server.host)}:${fio.server.port}</code>` : ""}${fio.scene ? ` · 장면 <b>${esc(fio.scene)}</b>${fio.guess ? " (추정)" : ""}` : ""}</li>` : "")
    + r.found.tcp.map((t) => `<li><code>${esc(t.host)}:${t.port}</code> ${!t.open ? "닫힘" : typeof t.modbus === "object" ? `<b class="okc">Modbus 서버 응답</b>` : t.port === 4840 ? "열림 (OPC UA)" : "열림 · Modbus 응답 없음"}</li>`).join("")
    + (r.found.serial.length ? `<li>직렬 포트: ${r.found.serial.map(esc).join(", ")}</li>` : `<li>직렬 포트 없음</li>`);
  const val = (v) => (v === null || v === undefined || v === "" ? "—" : esc(String(v)));
  $("#asPlan").innerHTML = `
    <div class="as-head"><span class="conf ${r.plan.source === "ai" ? "high" : "medium"}">${r.plan.source === "ai" ? "AI가 다듬은 안" : "규칙으로 만든 안"}</span> <b>${esc(r.role_label)}</b></div>
    ${r.ai_error ? `<p class="note bad-note">AI를 쓰지 못했습니다: ${esc(r.ai_error)} — 설정에서 AI 도우미를 '보임'으로 하면 AI 연결을 고를 수 있습니다.</p>` : ""}
    <p>${esc(r.plan.summary)}</p>
    ${choices ? `<h4>고를 것</h4><div class="form as-choices">${choices}</div><p class="note">바꾸면 그 값으로 안을 다시 만듭니다.</p>` : ""}
    <h4>조사 결과</h4><ul>${found}</ul>
    ${r.plan.reasons.length ? `<h4>이유</h4><ul>${li(r.plan.reasons)}</ul>` : ""}
    <h4>바뀌는 것</h4>
    ${!d.settings.length && !d.mapping.length && !d.names.length ? `<p class="note">설정·매핑은 지금 그대로입니다${r.plan.role !== "none" ? " — [적용]하면 연결만 켭니다" : ""}.</p>` : ""}
    ${d.settings.length ? `<table class="as-t"><tr><th>설정</th><th>지금</th><th>새 값</th></tr>${d.settings.map((x) => `<tr><td><code>${esc(x.key)}</code></td><td>${val(x.old)}</td><td><b>${val(x.new)}</b></td></tr>`).join("")}</table>` : ""}
    ${d.mapping.length ? `<table class="as-t"><tr><th>표</th><th>장치</th><th>지금 주소</th><th>새 주소</th></tr>${d.mapping.map((x) => `<tr><td>${AS_TABLE[x.table]}</td><td><code>${esc(x.dev)}</code></td><td>${val(x.old)}</td><td><b>${x.new === null || x.new === undefined ? "뺌" : x.new}</b></td></tr>`).join("")}</table>` : ""}
    ${d.names.length ? `<table class="as-t"><tr><th>장치</th><th>지금 이름</th><th>새 이름</th></tr>${d.names.map((x) => `<tr><td><code>${esc(x.dev)}</code></td><td>${val(x.old)}</td><td><b>${val(x.new)}</b></td></tr>`).join("")}</table>` : ""}
    ${r.plan.questions.length ? `<h4>확인할 것</h4><ul class="as-q">${li(r.plan.questions)}</ul>` : ""}`;
  $("#asPlan").hidden = $("#asOpts").hidden = false;
  $("#asConnect").disabled = r.plan.role === "none"; $("#asConnect").checked = r.plan.role !== "none";
  $("#asApply").disabled = false;
});
$("#asPlan").addEventListener("change", (e) => {
  const sel = e.target.closest("[data-aschoice]");
  if (!sel) return;
  AS.chosen = { ...(AS.plan?.chosen || {}), ...AS.chosen, [sel.dataset.aschoice]: sel.value };
  if (sel.dataset.aschoice === "scene") delete AS.chosen.mapping;      // 장면이 바뀌면 매핑 방식은 다시 정한다
  $("#asGo").click();
});
$("#asApply").addEventListener("click", async () => {
  if (!AS.plan) return;
  if ($("#asRun").checked && !confirm("연결되면 PLC를 RUN 합니다 — 붙어 있는 장비의 출력이 움직일 수 있습니다. 계속할까요?")) return;
  const b = $("#asApply"); b.disabled = true;
  const r = await api("auto_setup_apply", AS.plan, $("#asConnect").checked, $("#asRun").checked);
  b.disabled = false;
  if (!r?.ok) return;
  S.settings = r.settings; P.mapDraft = null; P.mapDirty = false;
  refreshProject(r.project); fillFio(); pollState(true);
  if (r.connect_error) { toast(`설정과 매핑은 적용했지만 연결하지 못했습니다 — ${r.connect_error}`, true, 8000); return; }
  $("#autoDlg").close();
  toast(`자동 세팅을 적용했습니다${r.connected ? " · 연결됨" : ""}${r.running ? " · RUN" : ""}`, false, 4500);
});

/* ---------------- OPC UA ---------------- */
$("#connTabs").addEventListener("click", (e) => {
  const b = e.target.closest("[data-conn]");
  if (!b) return;
  $$("#connTabs button").forEach((x) => x.classList.toggle("on", x === b));
  $$("[data-connpane]").forEach((el) => (el.hidden = el.dataset.connpane !== b.dataset.conn));
  if (P.proj?.mapping?.opc_tags?.length) { if (P.mapDirty && $("#mapGrid .map[data-sect]")) P.mapDraft = readMapDraft(); renderMap(); }   // 아래 표도 그 탭의 것으로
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
  $("#ilInfo").textContent = `${pr.step_total}스텝 · 회로 ${pr.rungs.length}개${pr.unknown.length ? ` · 해석 못 한 명령 ${pr.unknown.length}종` : ""}`;
  const starts = new Set(pr.rungs.map((r) => r.first));
  const unsup = new Set((pr.unsupported || []).map((u) => u.i));
  tb.innerHTML = `<thead><tr><th>스텝</th><th>명령</th><th>장치</th><th>이름</th></tr></thead><tbody>` + pr.instructions.map((ins, i) =>
    `<tr class="${starts.has(i) ? "rstart" : ""} ${ins.known === false ? "unknown" : ""} ${unsup.has(i) && ins.known !== false ? "unsup" : ""}" data-i="${i}"><td>${pr.steps[i]}</td><td>${esc(ins.op)}</td><td>${esc(ins.args.join("  "))}</td><td class="note">${ins.known === false ? `<button class="btn small soft" data-teach="${i}">알려 주기</button>` : unsup.has(i) ? "시뮬레이터가 모르는 명령 — 건너뜀" : esc(ins.args.map(devName).filter(Boolean).join(", "))}</td></tr>`).join("") + "</tbody>";
  ilRefreshFind();
}
/* 명령 목록 찾기 (Ctrl+F): 래더 찾기와 같은 규칙(장치는 정확히 같은 이름, 명령 앞부분, 코멘트 일부) + 숫자만 치면 그 스텝, 설명문은 글 일부.
   Enter = 다음, Shift+Enter = 이전(돌아감). 찾은 줄 = 노랑, 지금 줄 = 진한 노랑, 칸 오른쪽에 n/m. 줄을 누르면 거기서부터 찾는다 */
const ILF = { q: "", hits: [], k: -1, at: -1 };
function ilHits(q) {
  const pr = P.proj;
  if (!q || !pr) return [];
  const dq = devKey(q), step = /^\d+$/.test(q) ? +q : null, hits = [];
  pr.instructions.forEach((ins, i) => {
    const hit = ins.kind === "note" ? ins.args.join(" ").toUpperCase().includes(q) : insMatch(ins, q, dq) || pr.steps[i] === step;
    if (hit) hits.push(i);
  });
  return hits;
}
function ilPaint() {
  $$("#ilTable tr.found, #ilTable tr.cur").forEach((tr) => tr.classList.remove("found", "cur"));
  for (const i of ILF.hits) $(`#ilTable tr[data-i="${i}"]`)?.classList.add("found");
  if (ILF.q && ILF.at >= 0) $(`#ilTable tr[data-i="${ILF.at}"]`)?.classList.add("cur");
  const c = $("#ilFindCount");
  c.hidden = !ILF.q;
  c.textContent = !ILF.hits.length ? "0/0" : ILF.k < 0 ? `${ILF.hits.length}개` : `${ILF.k + 1}/${ILF.hits.length}`;
  c.classList.toggle("none", !!ILF.q && !ILF.hits.length);
}
function ilFindGo(dir) {        // dir: 0 = 지금 줄부터 첫 곳, 1 = 다음, -1 = 이전
  const q = $("#ilFind").value.trim().toUpperCase();
  if (q !== ILF.q) { ILF.q = q; ILF.hits = ilHits(q); ILF.k = -1; }
  if (!ILF.hits.length) { ilPaint(); return; }
  const n = ILF.hits.length;
  if (ILF.k < 0) {
    const before = ILF.hits.filter((i) => i < ILF.at).length;
    ILF.k = dir < 0 ? (before - 1 + n) % n : before % n;
  } else ILF.k = (ILF.k + (dir || 1) + n) % n;
  ILF.at = ILF.hits[ILF.k];
  ilPaint();
  $(`#ilTable tr[data-i="${ILF.at}"]`)?.scrollIntoView({ block: "center" });
}
function ilRefreshFind() {      // 목록을 다시 그린 뒤
  if (ILF.q) { ILF.hits = ilHits(ILF.q); ILF.k = ILF.hits.indexOf(ILF.at); }
  ilPaint();
}
$("#ilFind").addEventListener("input", (e) => {
  ILF.q = ""; ILF.k = -1;
  if (!e.target.value.trim()) { ILF.hits = []; ilPaint(); return; }
  ilFindGo(0);
});
const ILBOX = findBox("#ilFindBox", "#ilFind", {
  go: (d) => ilFindGo(d),
  clear: () => { ILF.q = ""; ILF.hits = []; ILF.k = -1; ilPaint(); },
  reopen: (q) => { ILF.q = q; ilRefreshFind(); },
  before: () => { if (!P.proj || $("#ilArea").hidden) return false; },   // 편집기가 열려 있으면 그쪽 글
});
$("#ilFindBtn").addEventListener("click", () => ILBOX.toggle());
$("#ilTable").addEventListener("click", (e) => {
  const tr = e.target.closest("tbody tr[data-i]");
  if (!tr || e.target.closest("button")) return;
  ILF.at = +tr.dataset.i; ILF.k = ILF.hits.indexOf(ILF.at); ilPaint();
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
  $("#ilArea").hidden = true; $("#editor").hidden = false; $("#editBtn").hidden = true;
  $("#edText").focus();
  checkEditor(); loadInsList();
}
function closeEditor(force = false) {
  if (!force && edDirty && !confirm("적용하지 않은 편집이 있습니다. 닫을까요?")) return;
  $("#ilArea").hidden = false; $("#editor").hidden = true; $("#editBtn").hidden = false; edDirty = false;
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
  toast(`적용했습니다 — ${r.project.step_total}스텝으로 시뮬레이션 중${r.project.edit_saved ? "" : " (저장하려면 [편집본 저장])"}`);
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

/* ---------------- 모르는 명령 코드 — 추정 검토 ---------------- */
async function openSuggest() {
  const r = await api("suggest_opcodes");
  if (!r?.ok) return;
  $("#sgCpu").textContent = r.cpu ? `— ${r.cpu}` : "";
  const CONF = { high: "확실", medium: "아마", low: "모름", none: "추정 없음" };
  $("#sgTable").innerHTML = `<tr><th></th><th>코드</th><th>처음 나온 곳</th><th>명령</th><th>확신</th><th>근거</th></tr>` + r.items.map((s, k) =>
    `<tr data-k="${k}"><td><input type="checkbox" ${s.confidence === "high" ? "checked" : ""} ${s.op ? "" : "disabled"}></td>
     <td class="code">${esc(s.code)}</td><td class="code">스텝 ${s.step}${s.count > 1 ? ` 외 ${s.count - 1}곳` : ""}<br><small>${esc(s.example || "(장치 없음)")}</small></td>
     <td><input type="text" value="${esc(s.op)}" placeholder="명령" list="mnList"></td>
     <td><span class="conf ${s.confidence}">${CONF[s.confidence] || ""}</span></td><td class="why">${esc(s.reason)}</td></tr>`).join("");
  $("#sgTable").dataset.items = JSON.stringify(r.items);
  $("#suggestDlg").showModal();
}
$("#sgTable").addEventListener("input", (e) => {           // 명령을 직접 쓰면 그 줄을 체크
  const tr = e.target.closest("tr[data-k]");
  if (tr && e.target.type === "text") { const cb = tr.querySelector("input[type=checkbox]"); cb.disabled = !e.target.value.trim(); cb.checked = !!e.target.value.trim(); }
});
$("#sgApply").addEventListener("click", async () => {
  const items = JSON.parse($("#sgTable").dataset.items || "[]");
  const pick = $$("#sgTable tr[data-k]").filter((tr) => tr.querySelector("input[type=checkbox]").checked)
    .map((tr) => ({ code: items[+tr.dataset.k].code, op: tr.querySelector("input[type=text]").value.trim() })).filter((x) => x.op);
  if (!pick.length) { toast("체크한 줄이 없습니다"); return; }
  const r = await api("apply_opcodes", pick);
  if (!r?.ok) return;
  $("#suggestDlg").close();
  refreshProject(r.project);
  toast(`기억했습니다: ${Object.entries(r.learned).map(([k, v]) => `${k}=${v}`).join(", ")}${r.project.unknown?.length ? ` · 남은 코드 ${r.project.unknown.length}종` : " · 모든 코드를 압니다"}`, false, 6000);
});
$("#sgCsv").addEventListener("click", () => { $("#suggestDlg").close(); $("#learnCsv").click(); });
$("#suggestBtn").addEventListener("click", openSuggest);

/* ---------------- .gxw로 저장 ---------------- */
async function gxwPlanShow(template) {
  const r = template ? await api("gxw_plan_for", template) : await api("gxw_plan");
  if (!r?.ok) return null;
  const pl = r.plan, box = $("#gxwPlan");
  const items = [...pl.errors.map((e) => `<li class="bad">${esc(e)}</li>`), ...pl.notes.map((e) => `<li class="warn">${esc(e)}</li>`)];
  box.innerHTML = `<div class="ed-stat">${pl.ok ? `<span class="okc">쓸 수 있음</span>` : `<span class="warnc">아직 쓸 수 없음</span>`} · 코드 ${pl.bytes}바이트${pl.notes.length ? ` · 확인 안 된 점 ${pl.notes.length}` : ""}</div>` + (items.length ? `<ul>${items.join("")}</ul>` : "");
  $("#gxwGo").disabled = !pl.ok;
  return r;
}
$("#gxwExport").addEventListener("click", async () => {
  if (!P.proj) { toast("먼저 프로젝트를 여세요", true); return; }
  const r = await gxwPlanShow($("#gxwTemplate").value);          // 전에 고른 본 파일이 있으면 그것으로 검사
  if (!r) return;
  if (!$("#gxwTemplate").value) $("#gxwTemplate").value = r.template || "";
  $("#gxwProgram").value = r.program || "MAIN";
  $("#gxwDlg").showModal();
});
$("#gxwPick").addEventListener("click", async () => { const r = await api("pick_template"); if (r?.template) { $("#gxwTemplate").value = r.template; gxwPlanShow(r.template); } });   // 본 파일이 바뀌면 다시 검사
$("#gxwGo").addEventListener("click", async () => {
  const b = $("#gxwGo"); b.disabled = true; b.innerHTML = `<span class="spin"></span> 저장하는 중…`;
  const r = await api("export_gxw", $("#gxwTemplate").value, $("#gxwProgram").value.trim() || "MAIN", null, typeof optOn === "function" && optOn());
  b.disabled = false; b.textContent = "새 .gxw 저장";
  if (r?.ok && r.path) { $("#gxwDlg").close(); toast(`저장했습니다: ${r.path} (${r.opt ? "최적화 판 · " : ""}${r.steps}스텝, 다시 읽어 확인함)${r.notes?.length ? " — " + r.notes[0] : ""}`, !!r.notes?.length, r.notes?.length ? 9000 : 6000); }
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
Keys.on("*", "`", () => S.settings.ai_enabled && AskBox.open());
Keys.on("*", "alt+1", () => show("home"));
Keys.on("*", "alt+2", () => show("ladder"));
Keys.on("*", "alt+3", () => show("io"));
Keys.on("*", "alt+4", () => show("il"));
Keys.on("*", "alt+h", () => show("home"));
Keys.on("*", "f1", () => $("#guideDlg").showModal());
Keys.on("*", "shift+f1", () => ($("#tutorPane").hidden ? openTutor() : closeTutor()));
Keys.on("ladder", "alt+e", () => openTutor("rung"));
Keys.on("ladder", "alt+w", () => openTutor("why"));
Keys.on("*", "ctrl+o", () => openFile());                    // 이름으로 부른다 — worksave.js가 '불러오기 창'으로 바꿔 끼운다
Keys.on("*", "f5", () => P.proj && setRun(!P.state?.running));
Keys.on("*", "alt+i", () => (AskBox.isOpen() ? AskBox.focusInput() : Keys.mode() === "ladder" ? findFocus() : AskBox.open()));
Keys.on("ladder", "alt+q", askRung);
Keys.on("*", "ctrl+f", () => ctrlF());
Keys.on("*", "ctrl+shift+p", () => codeToggle());
Keys.on("ladder", "ctrl+f", () => ctrlF("ladder"));
Keys.on("il", "ctrl+f", () => ctrlF("il"));
Keys.on("*", "ctrl+e", () => { if (P.proj) { show("il"); openEditor(); } });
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
  renderTop(r); aiStatusPaint();
  initClearables();
  renderRecent(); renderMap(); fillFio();
  applyAiVisible(); renderMenubar(); renderNav();
  if (r.project) refreshProject(r.project);
  show(S.settings.start_view === "last" ? S.settings.last_view : r.project ? "ladder" : "home");
  pollState();
  if (r.project) setTimeout(() => qaResume("앱을 다시 켰습니다"), 800);   // 앱을 다시 켜도 QA 중이던 프로젝트면 곧바로 QA 세션
  if (!r.keyring) toast("keyring이 없어 API 키를 안전하게 저장할 수 없습니다 — run.bat으로 실행하세요", true, 6000);
});

/* AI 해설 창을 단계 막대 높이까지(app.css body.tp-up) — 열려 있을 때만, 위·아래 자리는 단계 막대·상태 막대를 재서 */
(function tpLift() {
  const pane = $("#tutorPane"), bar = $("#flowBar"), foot = document.querySelector(".statusbar");
  const fit = () => {
    const on = !!pane && !pane.hidden && !!bar && bar.offsetParent !== null;
    document.body.classList.toggle("tp-up", on);
    if (!on) return;
    document.body.style.setProperty("--tp-top", Math.round(bar.getBoundingClientRect().top) + "px");
    document.body.style.setProperty("--tp-bot", Math.round(foot ? innerHeight - foot.getBoundingClientRect().top : 0) + "px");
  };
  new MutationObserver(fit).observe(pane, { attributes: true, attributeFilter: ["hidden"] });
  addEventListener("resize", fit); setInterval(fit, 1000); fit();
})();

/* OPC 신호 지연(app.py opc_delay_set — 이 프로젝트의 매핑에 저장, 다음 주고받기부터 바로) */
document.addEventListener("input", (e) => { if (e.target.id === "oDelay") e.target.dataset.dirty = "1"; });
document.addEventListener("click", async (e) => {
  if (!e.target.closest("#oDelaySave")) return;
  const od = $("#oDelay"), r = await api("opc_delay_set", +od.value || 0);
  delete od.dataset.dirty;
  if (!r?.ok) { toast(r?.error || "적용하지 못했습니다", true); return; }
  if (P.proj?.mapping) P.proj.mapping.opc_delay_ms = r.opc_delay_ms;
  $("#oDelayNote").textContent = r.opc_delay_ms ? `한 방향 ${r.opc_delay_ms} ms로 늦춥니다` : "늦추지 않습니다";
  toast(r.opc_delay_ms ? `OPC 신호를 한 방향 ${r.opc_delay_ms} ms 늦춥니다 — 바로 적용` : "OPC 신호 지연을 껐습니다");
});

/* PLC 시간 배율(app.py plc_time_scale_set — Factory IO 배속과 같게: 타이머·시계 릴레이가 공장의 시간으로, OPC 신호 지연도 ÷ 배율) */
document.addEventListener("change", async (e) => {
  if (e.target.id !== "oScale") return;
  const r = await api("plc_time_scale_set", +e.target.value || 1);
  if (!r?.ok) { toast(r?.error || "적용하지 못했습니다", true); return; }
  if (P.proj?.mapping) P.proj.mapping.plc_time_scale = r.plc_time_scale;
  $("#oScaleNote").textContent = r.plc_time_scale !== 1 ? `타이머가 ${r.plc_time_scale}배 빨리 갑니다` : "";
  toast(r.plc_time_scale !== 1 ? `PLC 시간 ${r.plc_time_scale}배 — Factory IO도 ${r.plc_time_scale}배속으로 돌리세요` : "PLC 시간을 실제 시간으로 되돌렸습니다");
});
