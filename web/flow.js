/* 단계 막대 — 앱의 뼈대 (사용자: "지금 앱이 너무 복잡해. 과정을 직관적으로"):
   ① 가져오기 → ② 래더 → ③ 공장 연결 → ④ AI와 QA → ⑤ 완성·설명
   시작하는 길 셋(csv · gxw · scene)은 ①과 ②의 안내만 다르고 그 뒤는 같다.
   단계마다 화면 하나 + 안내 한 줄(#flowHint) + 파란 [다음] 하나. 지난 단계는 눌러서 돌아간다.
   GX Works2 모양의 메뉴·도구 모음·내비게이션·워치는 '전문가 모드'(설정 expert)에서만 보인다 — 기능은 그대로다. */
const FLOW = { step: 1, saved: { done: {} }, sig: "" };
const FLOW_STEPS = [[1, "가져오기"], [2, "래더"], [3, "공장 연결"], [4, "AI와 QA"], [5, "완성 · 설명"]];
const FLOW_VIEW = { 1: "home", 2: "ladder", 3: "link", 4: "ladder", 5: "done" };

function flowRoute() {
  const p = P.proj?.path || "";
  if (/\.gxw$/i.test(p)) return "gxw";
  if (P.proj?.scene && /[\\/]data[\\/]projects[\\/]/i.test(p)) return "scene";
  return "csv";
}
function flowKey() { return "gx_flow_" + (P.proj?.path || ""); }
function flowLoad() { try { FLOW.saved = JSON.parse(lsGet(flowKey()) || "{}") || {}; } catch (e) { FLOW.saved = {}; } FLOW.saved.done ||= {}; }
function flowSave() { if (P.proj) lsSet(flowKey(), JSON.stringify({ step: FLOW.step, done: FLOW.saved.done })); }
function flowLinked() { const st = P.state; return !!(st?.link?.connected || st?.opc?.running); }
function flowDone(n) {
  if (!P.proj) return false;
  if (n === 1) return true;
  if (n === 3) return flowLinked() || (!!FLOW.saved.done?.[3] && FLOW.step > 3);
  return !!FLOW.saved.done?.[n];
}

/* 단계로 가기 — 화면을 바꾸고 그 단계에 맞는 준비를 한다 */
function flowGo(n, opts = {}) {
  if (n > 1 && !P.proj) { toast("먼저 시작할 파일을 고르세요", true); n = 1; }
  if (FLOW.step === 4 && n !== 4 && QA.on && !opts.keepQa) qaEnd();
  FLOW.step = n;
  flowSave();
  flowShow(FLOW_VIEW[n]);
  if (n === 3) linkPaint();
  if (n === 5) lessonLoad();
  flowPaint();
}
function flowNext() {
  FLOW.saved.done[FLOW.step] = true;
  flowGo(Math.min(5, FLOW.step + 1));
}

function flowPaint() {
  const has = !!P.proj;
  $("#flSteps").innerHTML = FLOW_STEPS.map(([n, t]) => {
    const cls = n === FLOW.step ? "now" : flowDone(n) ? "done" : "todo";
    return `<li><button class="fl-step ${cls}" data-flstep="${n}" ${!has && n > 1 ? "disabled" : ""}><span class="fl-n">${cls === "done" ? "✔" : n}</span>${t}</button></li>`;
  }).join("");
  const f = $("#flFile");
  f.textContent = has ? P.proj.title.split("/")[0].trim() : "";
  f.title = has ? P.proj.path : "";
  $("#flExpert").classList.toggle("on", !!S.settings.expert);
  flowHint();
}
function flowHint() {
  const box = $("#flowHint"), view = document.body.dataset.view;
  let text = "", acts = "";
  const next = (t) => `<button class="btn primary small" data-flnext>${t} →</button>`;
  if (P.proj && FLOW.step === 2 && view === "ladder") {
    const r = flowRoute();
    text = { csv: "CSV에서 읽은 래더입니다. 맞게 읽혔는지 확인하세요 — GX Works2에서 열 수 있게 .gxw로 저장할 수 있습니다.",
             gxw: "GX Works2 프로젝트의 래더입니다. 확인하세요 — CSV로도 저장할 수 있습니다.",
             scene: "Factory IO 장면에서 자동으로 만든 래더입니다. 실제로 잘 도는지는 다음 단계에서 공장에 붙여 확인합니다." }[r];
    acts = (r === "scene" ? `<button class="btn small" data-flact="design">공정 설계 다시 보기</button>` : "")
      + (r !== "gxw" ? `<button class="btn small" data-flact="gxw">.gxw로 저장</button>` : "")
      + (r !== "csv" ? `<button class="btn small" data-flact="csv">CSV로 저장</button>` : "")
      + `<button class="btn small" data-flact="il" title="명령 목록(글자)으로 보기·고치기">명령 목록</button>`
      + next("다음: 공장 연결");
  } else if (P.proj && FLOW.step === 4 && view === "ladder") {
    text = QA.on ? "Factory IO를 보면서 문제를 오른쪽 아래 칸에 적으면 AI가 고칩니다. 배치도에서 설비를 눌러 범위를 고를 수 있습니다."
      : flowLinked() ? "공장에 연결돼 있습니다. QA를 시작하면 Factory IO 화면·배치도·진행 상황판이 열립니다."
      : "아직 공장에 연결되지 않았습니다 — QA를 시작하면 연결부터 시도합니다.";
    acts = (QA.on ? `<button class="btn small ${QADOCK.on ? "" : "primary"}" data-flact="dock" title="왼쪽을 래더 ↔ 배치도·Factory IO 화면으로 바꿉니다">${QADOCK.on ? "래더 보기" : "공장 화면 보기"}</button>` : "")
      + (QA.on ? `<button class="btn small" data-flact="qaend">QA 끝내기</button>` : `<button class="btn primary small" data-flact="qa">QA 시작</button>`)
      + `<button class="btn ${QA.on ? "primary" : ""} small" data-flnext>${QA.on ? "완성 — 다음" : "건너뛰기"} →</button>`;
  }
  box.hidden = !text;
  if (text) { $("#flHintText").textContent = text; if ($("#flHintActs").dataset.h !== acts) { $("#flHintActs").innerHTML = acts; $("#flHintActs").dataset.h = acts; } }
}
$("#flSteps").addEventListener("click", (e) => { const b = e.target.closest("[data-flstep]"); if (b && !b.disabled) flowGo(+b.dataset.flstep); });
$("#flHome").addEventListener("click", () => flowGo(1));
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-flnext]")) { flowNext(); return; }
  const a = e.target.closest("[data-flact]");
  if (!a) return;
  ({ gxw: () => $("#gxwExport").click(), csv: () => exportAs("csv"), il: () => flowShow("il"),
     design: () => openSceneDlg(P.proj.scene), qa: () => qaStart(), qaend: () => { qaEnd(); flowPaint(); },
     dock: () => { qaDock(!QADOCK.on); flowPaint(); } })[a.dataset.flact]?.();
});

/* ---------------- ④ QA 화면 배치: 왼쪽 = 배치도 + Factory IO 화면(래더 자리에 붙임), 오른쪽 = 입력(상황판·문제 칸) ----------------
   사용자: "qa세션에서는 배치도 factory io 카메라를 기본으로 화면 왼쪽에 나눠서 띄우고 (레더를 볼 수 있는 버튼을 위에 별도로) 오른쪽에는 입력 부분을"
   떠 있는 창 #fioView를 래더 화면(#view-ladder)의 자리에 맞춰 붙인다(body.qa-dock — 자리·크기는 CSS 변수). [래더 보기]로 떼면 래더가 보인다. */
const QADOCK = { on: false, ro: null };
function qaDockFit() {
  if (!QADOCK.on) return;
  const r = $("#view-ladder").getBoundingClientRect(), st = document.documentElement.style;
  if (r.width < 50 || r.height < 50) return;
  st.setProperty("--qd-l", r.left + "px"); st.setProperty("--qd-t", r.top + "px");
  st.setProperty("--qd-w", r.width + "px"); st.setProperty("--qd-h", r.height + "px");
}
function qaDock(on) {
  QADOCK.on = !!on;
  if (on) {
    if (document.body.dataset.view !== "ladder") flowShow("ladder");
    document.body.classList.add("qa-dock");
    fvToggle(true); fvMapToggle(true);
    if (lsGet("gx_fio_vid") === "0" && typeof fvVideo === "function") fvVideo(true);   // 화면(영상)도 같이
    QADOCK.ro ||= new ResizeObserver(qaDockFit);
    QADOCK.ro.observe($("#view-ladder"));
    qaDockFit(); setTimeout(qaDockFit, 300);
  } else {
    fvToggle(false);                                         // 래더를 본다 — 공장 화면은 [공장 화면 보기]로 다시
    document.body.classList.remove("qa-dock");
    QADOCK.ro?.disconnect();
  }
}
window.addEventListener("resize", qaDockFit);

/* ---------------- ① 시작 화면: 길 셋 ---------------- */
$(".start-cards").addEventListener("click", async (e) => {
  const c = e.target.closest("[data-start]");
  if (!c) return;
  if (c.dataset.start === "scene") {
    const r = await api("open_dialog", "scene");
    if (r?.ok && r.scene) openSceneDlg(r.scene);
    else if (r?.ok && r.project) loadedProject(r);
    return;
  }
  const r = await api("open_dialog", c.dataset.start);
  if (r?.ok && r.project) loadedProject(r);
  else if (r?.ok && r.scene) openSceneDlg(r.scene);
});

/* ---------------- ③ 공장 연결: 단추 하나 ---------------- */
const LINK = { steps: null, busy: false };
function linkPaint() {
  const m = S.settings.open_autoconnect;
  const r = $(`#lkModes input[value="${["modbus", "opc", "both"].includes(m) ? m : "modbus"}"]`);
  if (r && !LINK.touched) r.checked = true;
  const ul = $("#lkSteps"), on = flowLinked();
  if (LINK.steps) {
    ul.innerHTML = LINK.steps.map((s) => `<li class="${s.ok ? "ok" : "bad"}"><span class="lk-ic">${s.ok ? "✔" : "✖"}</span><b>${esc(s.what)}</b>${s.note ? `<small>${esc(s.note)}</small>` : ""}</li>`).join("");
  } else {
    ul.innerHTML = on ? `<li class="ok"><span class="lk-ic">✔</span><b>이미 연결돼 있습니다</b><small>다시 맞추려면 [자동으로 연결하기]를 누르세요</small></li>` : "";
  }
  const bad = !!LINK.steps && LINK.steps.some((s) => !s.ok);
  $("#lkMore").hidden = !bad;
  $("#lkNext").hidden = !(on || (LINK.steps && !bad));
  $("#lkGo").textContent = LINK.steps || on ? "다시 연결하기" : "자동으로 연결하기";
  $("#lkGo").classList.toggle("primary", !(on && !bad));
}
$("#lkModes").addEventListener("change", () => { LINK.touched = true; });
$("#lkGo").addEventListener("click", async () => {
  if (LINK.busy) return;
  const mode = $("#lkModes input:checked")?.value || "modbus";
  LINK.busy = true; $("#lkGo").disabled = true;
  $("#lkBusy").innerHTML = `<span class="spin"></span> Factory IO를 찾고 입출력을 잇는 중… (몇 초)`;
  const r = await api("link_auto", mode);
  LINK.busy = false; $("#lkGo").disabled = false; $("#lkBusy").textContent = "";
  if (!r?.ok) return;
  LINK.steps = r.steps;
  if (r.settings) S.settings = r.settings;
  P.mapDraft = null; P.mapDirty = false;
  if (r.project) refreshProject(r.project);
  fillFio(); await pollState(true);
  if (r.all) FLOW.saved.done[3] = true;
  flowSave(); linkPaint(); flowPaint();
  if (r.need_reopen) {                                       // 제어 태그를 장면 파일에 이었다 → Factory IO가 다시 열어야 한다: 이어서 새로 고침(다시 열기 → 연결 → 실행)
    LINK.reopen = true;
    $("#lkBusy").innerHTML = `<span class="spin"></span> Factory IO에서 장면을 다시 여는 중…`;
    await fioRefresh(true, true, r.scene);
    if (!$("#fioRefresh")) { LINK.reopen = false; $("#lkBusy").textContent = "Factory IO를 다시 열지 않았습니다 — [Factory IO 다시 열어 연결]을 누르면 이어집니다"; $("#lkMore").hidden = false; }
  }
});
/* 새로 고침이 끝났다(app.js fioRefreshWatch가 부른다) — 연결 화면의 줄에 결과를 붙인다 */
async function linkAfterRefresh(v) {
  if (!LINK.reopen && FLOW.step !== 3) return;
  LINK.reopen = false; $("#lkBusy").textContent = "";
  await pollState(true);
  const on = flowLinked();
  if (LINK.steps) {
    LINK.steps = LINK.steps.filter((s) => s.what !== "Factory IO 다시 열기 · 연결 · 실행");
    LINK.steps.push({ what: "Factory IO 다시 열기 · 연결 · 실행", ok: v.state === "done" && on, note: v.state === "done" && on ? "" : "끝까지 가지 못했습니다 — 아래 진행 카드의 안내를 보고 [Factory IO 다시 열어 연결]을 다시 누르세요" });
  }
  if (on && v.state === "done") FLOW.saved.done[3] = true;
  flowSave(); linkPaint(); flowPaint();
}
$("#lkRefresh").addEventListener("click", () => { LINK.reopen = true; fioRefresh(true, true, P.proj?.scene || ""); });
$("#lkManual").addEventListener("click", () => flowShow("io"));

/* ---------------- ⑤ 완성 · 설명 ---------------- */
const LESSON = { doc: null, timer: null };
function lessonRender(doc, job) {
  LESSON.doc = doc;
  const running = job?.state === "running";
  $("#lsDoc").innerHTML = doc.sections.map((s) => {
    let body;
    if (s.kind === "table") {
      body = s.rows?.length ? `<div class="ls-tablewrap view-scroll"><table class="ls-io"><tr><th>종류</th><th>PLC 장치</th><th>주소</th><th>이름 (Factory IO 태그)</th></tr>${s.rows.map((r) =>
        `<tr><td>${esc(r.kind)}</td><td><code>${esc(r.dev)}</code></td><td>${esc(String(r.addr))}</td><td>${esc(r.name || "")}</td></tr>`).join("")}</table></div><p class="note">모두 ${s.rows.length}개 — 문서로 저장하면 전부 들어갑니다.</p>`
        : `<p class="note">이어진 입출력이 없습니다 — ③ 공장 연결에서 자동으로 이을 수 있습니다.</p>`;
    } else if (s.text) body = `<div class="ls-text">${esc(s.text)}</div>`;
    else if (s.error) body = `<p class="note bad-note">만들지 못했습니다: ${esc(s.error)}</p>`;
    else body = `<p class="note">${running && job.now === s.title ? `<span class="spin"></span> 쓰는 중…` : "아직 만들지 않았습니다."}</p>`;
    const redo = s.kind === "ai" && !running && (s.text || s.error) ? `<button class="btn ghost small" data-lsredo="${s.id}" title="이 절만 다시 만들기">↻ 다시</button>` : "";
    return `<section class="ls-sec"><h3>${esc(s.title)}${redo}</h3>${body}</section>`;
  }).join("");
  const made = doc.sections.some((s) => s.kind === "ai" && s.text);
  $("#lsMake").textContent = made ? "전부 다시 만들기" : "설명 만들기";
  $("#lsMake").classList.toggle("primary", !made);
  $("#lsMake").hidden = running; $("#lsStop").hidden = !running;
  $("#lsExport").disabled = running || !made;
  $("#lsBusy").innerHTML = running ? `<span class="spin"></span> ${job.done + 1 > job.total ? job.total : job.done + 1}/${job.total} — ${esc(job.now)}` : doc.at ? `만든 때 ${esc(doc.at)}` : "";
  if (made && !running) { FLOW.saved.done[5] = true; flowSave(); }
}
async function lessonLoad() {
  if (!P.proj) return;
  const r = await api("lesson_info");
  if (!r?.ok) return;
  $("#lsAi").textContent = r.ai_label ? `— ${r.ai_label}` : "";
  if (r.job) { lessonRender(r.job.doc, r.job); lessonWatch(); } else lessonRender(r.doc, null);
}
function lessonWatch() {
  clearTimeout(LESSON.timer);
  LESSON.timer = setTimeout(async () => {
    const r = await api("lesson_poll");
    if (!r?.ok || !r.job) return;
    lessonRender(r.job.doc, r.job);
    if (r.job.state === "running") lessonWatch();
    else {
      const bad = r.job.doc.sections.filter((s) => s.error).length;
      toast(r.job.state === "stopped" ? "멈췄습니다 — 만든 데까지 저장했습니다" : bad ? `설명을 만들었습니다 — ${bad}개 절은 실패 (↻ 다시)` : "설명을 만들었습니다", bad > 0, 5000);
      flowPaint();
    }
  }, 900);
}
async function lessonMake(only) {
  const r = await api("lesson_start", only || null);
  if (r?.ok) { lessonRender(r.job.doc, r.job); lessonWatch(); }
}
$("#lsMake").addEventListener("click", () => {
  if (LESSON.doc?.sections.some((s) => s.kind === "ai" && s.text) && !confirm("지금 설명을 지우고 전부 다시 만듭니다. 계속할까요?")) return;
  lessonMake();
});
$("#lsStop").addEventListener("click", () => api("lesson_stop"));
$("#lsDoc").addEventListener("click", (e) => { const b = e.target.closest("[data-lsredo]"); if (b) lessonMake(b.dataset.lsredo); });
$("#lsExport").addEventListener("click", async () => { const r = await api("lesson_export"); if (r?.ok && r.path) toast(`저장했습니다: ${r.path}`, false, 5000); });
$("#lsAsk").addEventListener("click", async () => { await openTutor(); $("#tutorInput").focus(); });
$(".dn-save").addEventListener("click", (e) => {
  const b = e.target.closest("[data-dnsave]"); if (!b) return;
  if (b.dataset.dnsave === "gxw") $("#gxwExport").click(); else exportAs(b.dataset.dnsave);
});

/* ---------------- 전문가 모드: GX Works2 모양의 틀을 보이거나 숨긴다 ---------------- */
const FL_MOVE = ["#runBtn", "#whSortTb", "#tutorBtn", "#updBtn", "#guideBtn", "#settingsBtn"];   // 단순 모드에서 단계 막대 오른쪽으로 옮겨 오는 단추
function applyExpert() {
  const ex = !!S.settings.expert;
  document.body.classList.toggle("simple", !ex);
  for (const sel of FL_MOVE) {
    const el = $(sel); if (!el) continue;
    if (!ex && el.parentElement.id !== "flRight") {
      const ph = document.createComment("fl:" + sel); el.before(ph); el._flPh = ph; $("#flRight").append(el);
    } else if (ex && el._flPh) { el._flPh.replaceWith(el); el._flPh = null; }
  }
  $("#flExpert").classList.toggle("on", ex);
  $("#flExpert").textContent = ex ? "전문가 모드 끄기" : "전문가 모드";
}
$("#flExpert").addEventListener("click", async () => {
  S.settings.expert = !S.settings.expert;
  applyExpert();
  await api("save_settings", { expert: S.settings.expert });
  toast(S.settings.expert ? "전문가 모드 — 메뉴·도구 모음·내비게이션·워치를 모두 보입니다" : "단순 모드 — 단계 막대만 보입니다");
});

/* ---------------- 앱의 기존 함수에 단계를 잇는다 ---------------- */
const flowShow = show;                                       // 단계를 바꾸지 않고 화면만
show = function (view) {                                     // 다른 곳(메뉴·탭·단축키)에서 화면을 바꿔도 단계 막대가 따라간다
  flowShow(view);
  if (view === "home") FLOW.step = 1;
  else if (view === "link") FLOW.step = 3;
  else if (view === "done") FLOW.step = 5;
  else if (view === "ladder" && ![2, 4].includes(FLOW.step)) FLOW.step = P.proj ? 2 : 1;
  flowPaint();
};
const flowLoaded = loadedProject;
loadedProject = function (r) {                               // 파일을 열면: 하던 단계가 있으면 거기로, 없으면 ② 래더
  flowLoaded(r);
  flowLoad(); LINK.steps = null; LINK.touched = false;
  const s = +FLOW.saved.step || 2;
  flowGo(s === 1 ? 2 : s === 4 ? 4 : s);
};
const flowQaStart = qaStart;
qaStart = async function () {                                // QA는 어디서 켜도 ④
  if (P.proj) { FLOW.step = 4; flowSave(); if (document.body.dataset.view !== "ladder") flowShow("ladder"); }
  await flowQaStart();
  document.body.classList.toggle("qa-run", !!QA.on);         // QA 중에는 내비게이션·워치를 접는다(전문가 모드에서도) — 사용자: "qa 시작하면 네비게이션, 워치 부분은 자동으로 접히게"
  if (QA.on) qaDock(true);                                   // 기본은 공장 화면(배치도 + Factory IO)
  flowPaint();
};
const flowQaEnd = qaEnd;
qaEnd = function () { if (QADOCK.on) qaDock(false); flowQaEnd(); document.body.classList.remove("qa-run"); if (typeof qaNotesPaint === "function") qaNotesPaint(); flowPaint(); };

onReady(() => {
  const boot = () => {
    if (!S.settings || !("theme" in S.settings)) { setTimeout(boot, 60); return; }   // app.js의 시작(init)이 끝난 뒤
    applyExpert();
    if (P.proj) { flowLoad(); const v = document.body.dataset.view; FLOW.step = v === "home" ? 1 : +FLOW.saved.step || 2; if (v !== FLOW_VIEW[FLOW.step]) FLOW.step = v === "ladder" ? 2 : FLOW.step; }
    flowPaint();
  };
  boot();
  setInterval(() => {                                        // 연결 상태·QA 상태가 바뀌면 다시 그린다
    const sig = `${flowLinked()}|${QA.on}|${!!P.proj}|${document.body.dataset.view}`;
    if (sig !== FLOW.sig) { FLOW.sig = sig; flowPaint(); if (FLOW.step === 3 && !LINK.busy) linkPaint(); }
  }, 800);
});
