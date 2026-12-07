/* 작업 세이브 파일(.gxwsave) — 하던 작업을 파일 하나로 저장하고, 고르면 한 번에 되살린다 (파이썬 worksave.py).
   사용자: "이 앱 자체적인 세이브 파일을 만들어서 한꺼번에 이전 작업하던거 한번에 불러오고 저장하고 하게",
           "유저가 일일이 factoryio켜고, modus opc 다시 연결하고 레더파일 다시 로드하고, 그걸 일일이 매번 다하라고?"
   불러오기 = 래더 · I/O 매핑 · 장면 · 공정 설계 · 흐름도 · 연결 설정 · 화면 상태를 되돌리고 → Factory IO를 그 장면으로 다시 열어 → 연결 → PLC RUN → ▶ 까지.
   · 시작 화면 맨 위 '하던 작업 불러오기' 목록(#workHome) · Ctrl+O / 프로젝트 메뉴 = 같은 목록의 창(#workDlg) · Ctrl+S = 작업 저장 · 1분마다 자동 저장. */
const WORK = { list: [], pending: null, busy: false };

/* 이 작업의 화면 상태(localStorage) — 열쇠에 파일 경로·제목·장면 이름이 든 gx_* 만 */
function workUi() {
  const out = {};
  if (!P.proj) return out;
  const marks = [P.proj.path, (P.proj.title || "").split("/")[0].trim(), (P.proj.scene || "").split(/[\\/]/).pop()].filter((s) => s && s.length > 2);
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (k && k.startsWith("gx_") && marks.some((m) => k.includes(m))) { const v = localStorage.getItem(k); if (v != null && v.length < 20000) out[k] = v; }
    }
  } catch (e) { /* 저장소를 못 읽어도 저장은 한다 */ }
  return out;
}
function workUiPut(ui, oldSrc, src) {
  for (const [k, v] of Object.entries(ui || {})) {
    try { localStorage.setItem(oldSrc && src && oldSrc !== src ? k.split(oldSrc).join(src) : k, v); } catch (e) { /* 넘어감 */ }
  }
}

async function workSave(ask) {
  if (!P.proj) { toast("먼저 작업을 여세요", true); return; }
  if (typeof L !== "undefined" && L.changed && typeof convertLadder === "function" && !(await convertLadder())) return;
  const r = await api("work_save", workUi(), !!ask);
  if (!r || r.cancel) return;
  if (!r.ok) { toast(r.error || "저장하지 못했습니다", true, 6000); return; }
  const h = r.has || {}, got = ["래더", "I/O 매핑·연결 설정", h.scene && "Factory IO 장면", h.design && "공정 설계", h.flow && "흐름도"].filter(Boolean).join(" · ");
  toast(`작업을 저장했습니다 (${got}) — ${r.path}`, false, 6000);
  workRefresh();
}

function workChips(s) {
  const h = s.has || {}, c = [];
  c.push(`<span class="wk-chip">래더${s.step_total ? ` ${s.step_total}스텝` : ""}${s.edited ? " · 고친 것 포함" : ""}</span>`);
  if (s.io) c.push(`<span class="wk-chip">I/O ${s.io}개</span>`);
  c.push(s.scene_name ? `<span class="wk-chip ${h.scene ? "" : "miss"}" title="${esc(s.scene)}">장면 ${esc(s.scene_name)}${h.scene ? "" : " (파일은 안 들어 있음)"}</span>` : `<span class="wk-chip miss">장면 없음</span>`);
  if (h.design) c.push(`<span class="wk-chip ok">공정 설계 ${h.lines}줄 · ${h.steps}단계</span>`);
  else if (s.scene_name) c.push(`<span class="wk-chip miss">공정 설계 없음</span>`);
  if (h.flow) c.push(`<span class="wk-chip ok">흐름도</span>`);
  const cn = { modbus: "Modbus", opc: "OPC UA", both: "Modbus + OPC UA" }[s.connect];
  c.push(`<span class="wk-chip">${cn ? `연결 ${cn}${s.port && s.connect !== "opc" ? ` :${s.port}` : ""}` : "자동 연결 안 함"}</span>`);
  if (s.ai) c.push(`<span class="wk-chip">AI ${esc(s.ai)}</span>`);
  return c.join("");
}
function workListHTML(list, empty) {
  if (!list.length) return `<li class="wk-empty">${empty}</li>`;
  return list.map((s, i) => `<li class="wk ${s.current ? "cur" : ""}">
    <div class="wk-main"><div class="wk-t"><b>${esc(s.name)}</b>${s.current ? `<span class="wk-now">지금 열려 있음</span>` : ""}<span class="wk-time">${s.legacy ? "마지막 작업" : "저장"} ${esc((s.saved_at || "").slice(5, 16))}</span></div>
      <div class="wk-chips">${workChips(s)}</div><small title="${esc(s.path)}">${esc(s.app ? s.source : s.path)}</small></div>
    <div class="wk-acts"><button class="btn primary" data-wkload="${i}" title="이 작업의 래더 · I/O 매핑 · 설계 · 흐름도 · 연결 설정을 되돌리고, Factory IO를 이 장면으로 다시 열어 연결 · 실행까지 합니다">불러오기</button>
      ${s.older?.length ? `<select class="wk-older" data-wkolder="${i}" title="이 작업의 예전 시점 — 자동 저장이 한 시간마다 남긴 것 · 다른 작업을 불러오기 직전의 것"><option value="">예전 시점…</option>${s.older.map((o) => `<option value="${esc(o.path)}">${esc(o.at)} (${esc(o.why)})</option>`).join("")}</select>` : ""}
      <button class="btn ghost small" data-wkdel="${i}" title="목록에서 빼기">✕</button></div></li>`).join("");
}
async function workRefresh() {
  const r = await api("work_list");
  if (!r?.ok) return;
  WORK.list = r.saves || []; WORK.folder = r.folder;
  const empty = "아직 저장된 작업이 없습니다 — 작업을 열어 두면 1분마다 자동으로 저장되고, Ctrl+S로 바로 저장합니다.";
  for (const ul of $$("[data-wklist]")) ul.innerHTML = workListHTML(WORK.list, empty);
}
async function workLoad(path, sceneMode) {
  if (WORK.busy) return;
  if (typeof L !== "undefined" && L.changed && !confirm("변환하지 않은 래더 편집이 있습니다 — 버리고 불러올까요?")) return;
  WORK.busy = true;
  let r = null;
  try { r = await api("work_load", path || null, sceneMode || null); } finally { WORK.busy = false; }
  if (!r || r.cancel) return;
  if (!r.ok) { toast(r.error || "불러오지 못했습니다", true, 8000); return; }
  if (r.need_scene) {                                        // 사용자의 장면 파일이 세이브 때와 다르다 — 묻는다(되돌리면 지금 것은 백업)
    const back = confirm(`'${r.name}' 세이브(${r.saved_at})의 Factory IO 장면과 지금 장면 파일(${r.scene_at}에 바뀜)이 다릅니다.\n\n[확인] 세이브 때의 장면으로 되돌립니다 — 지금 장면 파일은 옆에 백업(.bak-gxwsave-…)으로 남습니다.\n[취소] 지금 장면 파일을 그대로 쓰고, 나머지(래더 · 설계 · 흐름도 · 연결)만 되돌립니다.`);
    return workLoad(r.path, back ? "restore" : "keep");
  }
  const w = r.work || {};
  workUiPut(w.ui, w.old_source, w.source);
  $("#workDlg")?.close();
  if (typeof QA !== "undefined" && QA.on && typeof qaEnd === "function") { try { qaEnd(false); } catch (e) { /* 닫는 중 */ } }   // 떠나는 작업의 'QA 중' 표시는 그대로 둔다
  loadedProject(r);
  toast(`'${w.name}' 작업을 불러왔습니다 — ${(w.restored || []).join(" · ")}${w.scene_note ? ` · ${w.scene_note}` : ""}${w.ai ? ` · AI 연결도 ${w.ai}(으)로` : ""}`, false, 8000);
  workRefresh();
  if (w.scene) {                                             // Factory IO를 이 장면으로 다시 열고 → Modbus 연결 → 실행 까지 이어서
    WORK.pending = { name: w.name, connect: w.connect };
    fioRefresh(true, true, w.scene);
  } else { await api("plc_run", true); if (typeof pollState === "function") pollState(true); }
}
/* 세이브 파일이 생기기 전에 하던 작업 — 래더 편집본 · 매핑 · 설계 · 흐름도는 앱 데이터에 그대로 있다: 그 파일을 열고 Factory IO를 그 장면으로 다시 연다 */
async function workLoadLegacy(s) {
  if (typeof L !== "undefined" && L.changed && !confirm("변환하지 않은 래더 편집이 있습니다 — 버리고 불러올까요?")) return;
  const r = await api("open_project", s.path);
  if (!r?.ok || !r.project) { toast(r?.error || "열지 못했습니다", true, 7000); return; }
  $("#workDlg")?.close();
  if (typeof QA !== "undefined" && QA.on && typeof qaEnd === "function") { try { qaEnd(false); } catch (e) { /* 닫는 중 */ } }
  loadedProject(r);
  toast(`'${s.name}' 작업을 불러왔습니다 — 래더 · I/O 매핑${s.has?.design ? " · 공정 설계" : ""}${s.has?.flow ? " · 흐름도" : ""}`, false, 7000);
  api("work_autosave", workUi()).then(workRefresh);          // 이제 세이브 파일이 생긴다
  if (s.scene && s.has?.scene) { WORK.pending = { name: s.name }; fioRefresh(true, true, s.scene); }
  else { await api("plc_run", true); if (typeof pollState === "function") pollState(true); }
}
async function workAfterRefresh(v) {
  const p = WORK.pending; if (!p) return;
  WORK.pending = null;
  await api("plc_run", true);
  if (typeof pollState === "function") await pollState(true);
  if (v?.state === "done") {
    await runStart();                                        // 불러오면 PLC 메모리가 비어 있다 → 래더의 운전 신호(가동 · 자동 생산)까지
    toast(`'${p.name}' — Factory IO 열기 · 연결 · PLC RUN · 실행(▶)까지 끝났습니다. 하던 곳에서 이어 가세요`, false, 7000);
    if (typeof qaResume === "function") qaResume(`'${p.name}' 세이브를 불러왔습니다`);   // QA 중이던 세이브면 곧바로 QA 세션
  } else toast(`'${p.name}' 작업은 불러왔지만 Factory IO 연결이 끝까지 가지 못했습니다 — 진행 카드의 안내를 보고 [처음부터 다시]를 누르세요`, true, 9000);
}
if (typeof linkAfterRefresh === "function") {                // app.js의 fioRefreshWatch가 새로 고침이 끝나면 부른다 — 그 뒤에 잇는다
  const prev = linkAfterRefresh;
  linkAfterRefresh = async (v) => { try { await prev(v); } finally { workAfterRefresh(v); } };   // eslint-disable-line no-func-assign
}

/* 목록의 단추(시작 화면 · 창 공통) */
document.addEventListener("click", async (e) => {
  const ld = e.target.closest("[data-wkload]"), del = e.target.closest("[data-wkdel]");
  if (ld) { const s = WORK.list[+ld.dataset.wkload]; if (s) (s.legacy ? workLoadLegacy(s) : workLoad(s.path)); return; }
  if (del) {
    const s = WORK.list[+del.dataset.wkdel]; if (!s) return;
    if (s.legacy) { const r = await api("forget_recent", s.path); if (r?.settings) { S.settings = r.settings; renderRecent(); } workRefresh(); return; }
    if (!confirm(s.app ? `'${s.name}' 세이브를 목록에서 뺄까요?\n\n파일은 지우지 않고 세이브 폴더의 '지움' 폴더로 옮깁니다(래더 원본 · 장면 파일은 그대로).` : `'${s.file}'을 목록에서만 뺍니다(파일은 그대로).`)) return;
    await api("work_forget", s.path, !!s.app); workRefresh(); return;
  }
  const a = e.target.closest("[data-wkact]");
  if (!a) return;
  const act = a.dataset.wkact;
  if (act === "file") workLoad(null);
  else if (act === "save") workSave(false);
  else if (act === "saveas") workSave(true);
  else if (act === "export") workExportOpen();
  else if (act === "raw") { $("#workDlg")?.close(); const r = await api("open_dialog"); if (r?.ok && r.project) loadedProject(r); else if (r?.ok && r.scene) openSceneDlg(r.scene); }
  else if (act === "scene") { $("#workDlg")?.close(); openSceneDlg(); }
});
document.addEventListener("change", (e) => {
  const o = e.target.closest("[data-wkolder]"); if (!o || !o.value) return;
  const p = o.value; o.value = "";
  if (confirm("이 작업을 그 시점으로 되돌릴까요?\n\n지금 열려 있는 작업은 '불러오기 전' 시점으로 남으니 다시 돌아올 수 있습니다.")) workLoad(p);
});

/* 개별 파일로 내보내기 — 불러오기는 세이브 파일로 하지만, 장면 · .gxw · CSV · 연결 설정 등을 따로 꺼내 쓸 수 있게(파이썬 work_export).
   고른 폴더 안에 '<이름>_export_월일-시분' 폴더를 새로 만들어 넣는다. */
async function workExportOpen() {
  if (!P.proj) { toast("먼저 작업을 여세요", true); return; }
  if (typeof L !== "undefined" && L.changed && typeof convertLadder === "function" && !(await convertLadder())) return;
  const r = await api("work_export_info");
  if (!r?.ok) { toast(r?.error || "내보낼 수 없습니다", true); return; }
  let d = $("#exportDlg");
  if (!d) {
    d = document.createElement("dialog"); d.id = "exportDlg";
    document.body.append(d);
    d.addEventListener("click", async (e) => {
      if (e.target.closest("[data-close]")) { d.close(); return; }
      const all = e.target.closest("[data-exall]");
      if (all) { $$("[data-exkind]:not(:disabled)", d).forEach((c) => (c.checked = all.dataset.exall === "1")); return; }
      const f = e.target.closest("[data-exfolder]");
      if (f) { api("open_folder", f.dataset.exfolder); return; }
      if (e.target.closest("[data-exgxw]")) { d.close(); $("#gxwExport").click(); return; }
      const go = e.target.closest("[data-exgo]");
      if (!go) return;
      const kinds = $$("[data-exkind]:checked", d).map((c) => c.dataset.exkind);
      if (!kinds.length) { toast("내보낼 것을 고르세요", true); return; }
      go.disabled = true;
      const x = await api("work_export", kinds, null);
      go.disabled = false;
      if (!x || x.cancel) return;
      const out = $(".ex-out", d);
      if (!x.ok) { out.innerHTML = `<p class="ex-bad">${esc(x.error || "내보내지 못했습니다")}</p>`; return; }
      out.innerHTML = `<p class="ex-sum"><b>${x.done}개를 내보냈습니다</b>${x.failed ? ` · <span class="ex-bad">${x.failed}개는 못 했습니다</span>` : ""} — <small>${esc(x.folder)}</small> <button class="btn small" data-exfolder="${esc(x.folder)}">폴더 열기</button></p>
        <ul class="ex-files">${x.files.map((f) => `<li class="${f.ok ? "ok" : "bad"}"><span>${f.ok ? "✔" : "✖"}</span><b>${esc(f.label)}</b><small>${esc(f.ok ? f.path.split(/[\\/]/).pop() + (f.note ? ` — ${f.note}` : "") : f.note)}</small></li>`).join("")}</ul>`;
    });
  }
  d.innerHTML = `<div class="dlg-head"><h2>개별 파일로 내보내기 — ${esc(r.name)}</h2><button class="btn ghost small" data-close aria-label="닫기">✕</button></div>
    <div class="dlg-body ex-dlg">
      <p class="wk-lead">고른 것을 한 폴더에 따로따로 저장합니다. 다시 불러올 때는 <b>작업 세이브(.gxwsave)</b> 하나면 됩니다 — 여기는 다른 프로그램(GX Works2 · Factory IO · 파이썬)에서 쓰거나 제출할 파일을 꺼내는 곳입니다.</p>
      <div class="wk-bar"><button class="btn small" data-exall="1">모두 고르기</button><button class="btn small" data-exall="0">모두 해제</button></div>
      <ul class="ex-kinds">${r.kinds.map((k) => `<li class="${k.can ? "" : "off"}"><label><input type="checkbox" data-exkind="${k.kind}" ${k.can ? "checked" : "disabled"}> ${esc(k.label)}</label>${k.why ? `<small>${esc(k.why)}</small>` : ""}</li>`).join("")}</ul>
      <div class="wk-bar"><button class="btn primary" data-exgo>폴더 고르고 내보내기</button><span class="grow"></span><button class="btn small ghost" data-exgxw title=".gxw의 본(템플릿) 파일을 직접 고르거나 최적화 판으로 저장할 때">.gxw 본 파일 직접 고르기…</button></div>
      <div class="ex-out"></div>
    </div>`;
  if (!d.open) d.showModal();
}

/* 불러오기 창 (Ctrl+O · 프로젝트 메뉴 · 도구 모음의 열기 · 상태 막대의 파일 이름) */
function workOpenList() {
  let d = $("#workDlg");
  if (!d) {
    d = document.createElement("dialog"); d.id = "workDlg";
    d.innerHTML = `<div class="dlg-head"><h2>불러오기</h2><button class="btn ghost small" data-close aria-label="닫기">✕</button></div>
      <div class="dlg-body wk-dlg">
        <p class="wk-lead"><b>하던 작업</b> — 고르면 래더 · I/O 매핑 · 공정 설계 · 흐름도 · 연결 설정을 되돌리고, Factory IO를 그 장면으로 다시 열어 연결 · 실행까지 한 번에 합니다.</p>
        <ul class="wk-list" data-wklist></ul>
        <div class="wk-bar"><button class="btn" data-wkact="file">세이브 파일 찾기… (.gxwsave)</button><button class="btn" data-wkact="save">지금 작업 저장</button><span class="grow"></span>
          <span class="wk-new">새로 시작:</span><button class="btn" data-wkact="raw">래더 파일 열기 (.gxw · CSV)…</button><button class="btn" data-wkact="scene">Factory IO 장면에서 만들기…</button></div>
      </div>`;
    document.body.append(d);
    d.addEventListener("click", (e) => { if (e.target.closest("[data-close]")) d.close(); });
  }
  workRefresh();
  if (!d.open) d.showModal();
}
/* 예전의 '파일 열기'(Ctrl+O · 열기 단추 · 파일 이름 칩)는 모두 이 창으로 — 파일을 직접 여는 것은 창 안의 [래더 파일 열기] */
openFile = workOpenList;                                      // eslint-disable-line no-func-assign
$("#fileChip").addEventListener("click", (e) => { e.stopImmediatePropagation(); workOpenList(); }, true);
/* Ctrl+S = 작업 저장(편집본만이 아니라 통째로) */
saveLadder = () => workSave(false);                           // eslint-disable-line no-func-assign

/* 시작 화면의 목록 + 자동 저장(1분마다 — 바뀐 것이 있을 때만 파일을 쓴다) */
setTimeout(workRefresh, 800);
setInterval(() => { if (P.proj && !document.hidden) api("work_autosave", workUi()).then(() => { if (document.body.dataset.view === "home") workRefresh(); }); }, 60000);
window.addEventListener("beforeunload", () => { try { if (P.proj) window.pywebview.api.work_autosave(workUi()); } catch (e) { /* 끄는 중 */ } });
