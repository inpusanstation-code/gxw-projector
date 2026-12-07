/* ⑤ 완성 · 설명의 두 번째 문서: 발표 브리핑 (파이썬 briefing.py)
   사용자: "발표 브리핑용 문서도 만들어지도록 — 어떤 설비·기술을 어떤 용도로 썼고 어떤 어려움이 있었고 어떻게 해결했는지"
   [구현 방법 설명 | 발표 브리핑]으로 바꿔 본다. 부분마다 만들고(↻ 다시), [발표 문서로 저장] = 슬라이드 + 대본이 든 HTML 한 장. */
const BRF = { doc: null, timer: null, tab: lsGet("gx_done_tab") === "brief" ? "brief" : "lesson" };
const BRF_PARTS = [["overview", "1. 프로젝트 소개"], ["equipment", "2. 사용한 설비"], ["tech", "3. 사용한 기술"], ["problems", "4. 어려웠던 점과 해결"], ["closing", "5. 결과와 예상 질문"], ["report", "6. 보고서 글"], ["shots", "7. 그림"]];
const BRF_REPORT = [["abstract", "요약"], ["purpose", "목적"], ["system", "시스템 구성"], ["process", "공정 흐름"], ["equipment", "설비"], ["tech", "제어 기술"], ["problems", "문제 해결"], ["conclusion", "결론"]];
const BRF_KIND = { actual: "실제 겪은 문제", expected: "예상 문제" };

(function brfBuild() {
  const head = $("#view-done .dn-head"), doc = $("#lsDoc");
  const seg = document.createElement("div");
  seg.className = "br-seg"; seg.id = "brSeg";
  seg.innerHTML = `<button data-brtab="lesson">구현 방법 설명</button><button data-brtab="brief">발표 브리핑</button>`;
  head.before(seg);
  const box = document.createElement("div");
  box.id = "brBox";
  box.innerHTML = `<div class="dn-head"><h2>발표 브리핑 <small id="brAi"></small></h2><span class="grow"></span><span class="note" id="brBusy"></span>
      <button class="btn primary" id="brMake">브리핑 만들기</button><button class="btn" id="brStop" hidden>멈춤</button>
      <button class="btn" id="brExport" title="슬라이드 — PowerPoint · PDF · HTML, 발표 대본은 Word">발표 자료 저장 ▾</button>
      <button class="btn" id="brReport" title="표지 · 본문 · 표 · I/O 부록이 든 보고서 — Word · PDF · HTML">보고서 저장 ▾</button></div>
    <div class="br-opt"><label>발표 시간 <select id="brMin"><option value="5">5분</option><option value="10">10분</option><option value="15">15분</option></select></label>
      <label class="br-notes">실제로 겪은 어려움 <small>(적으면 '실제 겪은 문제'로 들어갑니다 — 비워 두면 작업 기록과 흔한 문제로 만듭니다)</small>
      <textarea id="brNotes" rows="2" placeholder="예: 집게가 제품을 자꾸 놓쳤다. 리셋하면 창고 재고가 실제와 달라졌다."></textarea></label></div>
    <div class="ls-doc" id="brDoc"></div>`;
  doc.after(box);
  seg.addEventListener("click", (e) => { const b = e.target.closest("[data-brtab]"); if (b) brfTab(b.dataset.brtab); });
})();

function brfTab(t) {
  BRF.tab = t; lsSet("gx_done_tab", t);
  $$("#brSeg [data-brtab]").forEach((b) => b.classList.toggle("on", b.dataset.brtab === t));
  $("#view-done > .stepage > .dn-head").hidden = t === "brief"; $("#lsDoc").hidden = t === "brief"; $("#brBox").hidden = t !== "brief";
  if (t === "brief") brfLoad();
}

/* 문서에 넣을 그림 — 꼭 필요한 것만 AI가 고르고, 여기서 빼거나 방향을 바꾸거나 지금 화면으로 다시 찍는다 (파이썬 docshots.py) */
function brfShotsHTML(p) {
  const G = BRF.pics || {}, slots = BRF.slots || {};
  const one = (it) => {
    const g = G[it.id] || {}, fio = it.kind === "fio";
    return `<article class="br-pic" data-pic="${it.id}"><div class="br-pimg">${g.src ? `<img src="${g.src}" alt="">` : `<p class="note">${it.choose ? "아래에서 쓸 사진을 고르세요" : "그림이 없습니다"}</p>`}
      ${fio && g.views?.length > 1 ? `<div class="br-views">${g.views.map((s, k) => `<button data-picview="${k + 1}" class="${it.view === k + 1 ? "on" : ""}" title="이 방향의 사진으로"><img src="${s}" alt="${k + 1}번 방향"></button>`).join("")}</div>` : ""}</div>
      <div class="br-pside"><small>${fio ? "Factory IO 사진" : `래더 회로 — 스텝 ${it.step}`}</small>
      <label>들어갈 자리 <select data-picslot>${Object.entries(slots).map(([k, t]) => `<option value="${esc(k)}"${k === it.slot ? " selected" : ""}>${esc(t)}</option>`).join("")}</select></label>
      <label>그림 설명 <textarea rows="2" data-piccap>${esc(it.caption)}</textarea></label>
      <div class="br-pbtn">${fio ? `<button class="btn small" data-picnow title="Factory IO에서 마음에 드는 구도로 돌려 놓고 누르세요">지금 화면으로 바꾸기</button>` : ""}<button class="btn small" data-picdel>빼기</button></div></div></article>`;
  };
  return `<div class="br-body"><p class="note">문서를 저장할 때 해당 자리에 들어갑니다.</p>${(p?.items || []).map(one).join("")}
    ${p?.dropped?.length ? `<p class="note">넣지 않은 것: ${p.dropped.map(esc).join(" · ")}</p>` : ""}
    <div class="br-pbtn"><button class="btn small" data-picadd="now" title="지금 Factory IO에 보이는 화면을 그대로 넣습니다">＋ 지금 Factory IO 화면</button><button class="btn small" data-picadd="ladder" title="래더 화면에서 골라 둔 회로를 그려 넣습니다">＋ 래더에서 고른 회로</button></div></div>`;
}
async function brfPics() { const r = await api("briefing_pics"); if (r?.ok) { BRF.pics = r.pics; BRF.slots = r.slots; } }
async function brfPic(req) {
  const r = await api("briefing_pic", req);
  if (!r?.ok) return;
  if (req.op === "edit" && "caption" in req) { BRF.doc = r.doc; return; }
  await brfPics(); brfRender(r.doc, null);
}
$("#brDoc").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  const id = b.closest("[data-pic]")?.dataset.pic;
  if (b.dataset.picview) brfPic({ op: "view", id, n: +b.dataset.picview });
  else if (b.hasAttribute("data-picnow")) brfPic({ op: "now", id });
  else if (b.hasAttribute("data-picdel")) brfPic({ op: "remove", id });
  else if (b.dataset.picadd === "now") brfPic({ op: "add_now" });
  else if (b.dataset.picadd === "ladder") {
    const step = L.doc?.blocks?.[L.cur?.b]?.step;
    if (step == null) toast("② 래더에서 넣을 회로를 눌러 고른 뒤 다시 누르세요", true, 5000); else brfPic({ op: "add_ladder", step });
  }
});
$("#brDoc").addEventListener("change", (e) => {
  const id = e.target.closest("[data-pic]")?.dataset.pic; if (!id) return;
  if (e.target.hasAttribute("data-picslot")) brfPic({ op: "edit", id, slot: e.target.value });
  else if (e.target.hasAttribute("data-piccap")) brfPic({ op: "edit", id, caption: e.target.value });
});

function brfPartHTML(id, p) {
  const ul = (x) => (x?.length ? `<ul>${x.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : "");
  const table = (head, items) => `<table class="ls-io"><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr>${items.map((x) => `<tr><td><b>${esc(x.name)}</b></td><td>${esc(x.use)}</td><td>${esc(x.why)}</td></tr>`).join("")}</table>`;
  let h = "";
  if (id === "overview") h = `<p class="br-title">${esc(p.title)}</p><p class="note">${esc(p.subtitle)}</p>${ul(p.summary)}<ol class="br-flow">${p.flow.map((f) => `<li><b>${esc(f.step)}</b> ${esc(f.what)}</li>`).join("")}</ol>`;
  else if (id === "equipment") h = table(["설비", "어디에 썼나", "왜 · 어떻게"], p.items);
  else if (id === "tech") h = table(["기술", "어디에 썼나", "없다면 생기는 문제"], p.items);
  else if (id === "problems") h = p.items.map((x, k) => `<article class="br-pb"><h4>${k + 1}. ${esc(x.title)} <span class="br-tag ${x.kind}">${BRF_KIND[x.kind]}</span> <small>${esc(x.where)}</small></h4><dl>
      <dt>문제</dt><dd>${esc(x.situation)}</dd><dt>원인</dt><dd>${esc(x.cause)}</dd><dt>해결</dt><dd>${esc(x.solution)}</dd>${x.lesson ? `<dt>배운 점</dt><dd>${esc(x.lesson)}</dd>` : ""}</dl></article>`).join("");
  else if (id === "report") h = BRF_REPORT.filter(([k]) => p[k]).map(([k, t]) => `<p class="br-rep"><b>${t}</b><br>${esc(p[k]).replace(/\n+/g, "<br>")}</p>`).join("");
  else h = `${ul(p.results)}${p.improve?.length ? `<p><b>앞으로 고칠 점</b></p>${ul(p.improve)}` : ""}${p.qa?.length ? `<p><b>예상 질문과 답</b></p><dl class="br-qa">${p.qa.map((x) => `<dt>Q. ${esc(x.q)}</dt><dd>${esc(x.a)}</dd>`).join("")}</dl>` : ""}`;
  return `<div class="br-body">${h}${p.say ? `<details class="br-say"><summary>발표 대본</summary><div>${esc(p.say)}</div></details>` : ""}</div>`;
}

function brfRender(doc, job) {
  BRF.doc = doc;
  const running = job?.state === "running", made = Object.keys(doc.parts || {}).length > 0;
  $("#brDoc").innerHTML = BRF_PARTS.map(([id, title]) => {
    const p = doc.parts?.[id], err = doc.errors?.[id], now = running && job.now === title, pics = id === "shots" && !now && !running;
    const body = now ? `<p class="note"><span class="spin"></span> ${id === "shots" ? esc(job.note || "그림을 고르는 중") + " — 사진을 찍는 동안 마우스를 잠시 움직이지 마세요" : "쓰는 중…"}</p>` : pics && (p || !err) ? (p ? "" : `<p class="note">아직 고르지 않았습니다 — [그림 고르기]를 누르면 AI가 꼭 필요한 자리만 골라 래더를 그리고 사진을 찍습니다.</p>`) + brfShotsHTML(p) : p ? brfPartHTML(id, p) : err ? `<p class="note bad-note">만들지 못했습니다: ${esc(err)}</p>` : `<p class="note">아직 만들지 않았습니다.</p>`;
    return `<section class="ls-sec"><h3>${title}${!running && (p || err || id === "shots") ? `<button class="btn ghost small" data-brredo="${id}" title="이 부분만 다시 만들기">${id === "shots" && !p ? "그림 고르기" : "↻ 다시"}</button>` : ""}</h3>${body}</section>`;
  }).join("");
  $("#brMake").textContent = made ? "전부 다시 만들기" : "브리핑 만들기"; $("#brMake").classList.toggle("primary", !made);
  $("#brMake").hidden = running; $("#brStop").hidden = !running; $("#brExport").disabled = $("#brReport").disabled = running || !made; $("#brExport").classList.toggle("primary", made && !running);
  $("#brMin").disabled = $("#brNotes").disabled = running;
  $("#brBusy").innerHTML = running ? `<span class="spin"></span> ${Math.min(job.done + 1, job.total)}/${job.total} — ${esc(job.now)}` : doc.at ? `만든 때 ${esc(doc.at)}` : "";
}
async function brfLoad() {
  if (!P.proj) return;
  const r = await api("briefing_info");
  if (!r?.ok) return;
  $("#brAi").textContent = r.ai_label ? `— ${r.ai_label}` : "";
  const doc = r.job?.doc || r.doc;
  $("#brMin").value = String(doc.minutes || 10); if (document.activeElement !== $("#brNotes")) $("#brNotes").value = doc.notes || "";
  await brfPics();
  brfRender(doc, r.job || null);
  if (r.job) brfWatch();
}
function brfWatch() {
  clearTimeout(BRF.timer);
  BRF.timer = setTimeout(async () => {
    const r = await api("briefing_poll");
    if (!r?.ok || !r.job) return;
    if (r.job.state !== "running") await brfPics();
    brfRender(r.job.doc, r.job);
    if (r.job.state === "running") { brfWatch(); return; }
    const bad = Object.keys(r.job.doc.errors || {}).length;
    toast(r.job.state === "stopped" ? "멈췄습니다 — 만든 데까지 저장했습니다" : r.job.state === "error" ? `만들지 못했습니다 — ${r.job.now}` : bad ? `브리핑을 만들었습니다 — ${bad}개 부분은 실패 (↻ 다시)` : "발표 브리핑을 만들었습니다", bad > 0 || r.job.state === "error", 5000);
  }, 900);
}
async function brfMake(only) {
  const r = await api("briefing_start", { only: only || null, minutes: +$("#brMin").value, notes: $("#brNotes").value });
  if (r?.ok) { if (!only || only === "shots") toast("Factory IO 사진을 찍을 때 화면이 잠시 움직입니다 — 그동안 마우스를 움직이지 마세요", false, 6000); brfRender(r.job.doc, r.job); brfWatch(); } else if (r?.error) toast(r.error, true);
}
$("#brMake").addEventListener("click", () => { if (Object.keys(BRF.doc?.parts || {}).length && !confirm("지금 브리핑을 지우고 전부 다시 만듭니다. 계속할까요?")) return; brfMake(); });
$("#brStop").addEventListener("click", () => api("briefing_stop"));
$("#brDoc").addEventListener("click", (e) => { const b = e.target.closest("[data-brredo]"); if (b) brfMake(b.dataset.brredo); });
/* 문서를 원하는 형식으로 저장 — 단추를 누르면 형식을 고른다 (파이썬 docexport.py) */
const DOCFMT = { docx: "Word (.docx) — 고쳐 쓰기", pdf: "PDF (.pdf) — 제출 · 인쇄", html: "HTML (.html) — 브라우저에서 보기", pptx: "PowerPoint (.pptx) — 대본은 슬라이드 노트에" };
async function docExport(kind, fmt) {
  if (fmt === "pdf") toast("저장할 곳을 고르면 PDF를 만듭니다 (몇 초 걸립니다)", false, 4000);
  const r = await api("doc_export", kind, fmt);
  if (r?.ok && r.path) toast(`${r.name} 저장: ${r.path}`, false, 7000); else if (r && !r.ok && r.error) toast(r.error, true, 6000);
}
function docMenu(btn, kind, list) {
  btn.addEventListener("click", () => { const q = btn.getBoundingClientRect(); ctxMenu(q.left, q.bottom + 2, list.map(([f, t]) => ({ label: t || DOCFMT[f], run: () => docExport(kind, f) }))); });
}
docMenu($("#brExport"), "slides", [["pptx"], ["pdf"], ["html", "HTML (.html) — 전체 화면 발표 + 대본"], ["docx", "Word (.docx) — 발표 대본 · 예상 질문"]]);
docMenu($("#brReport"), "report", [["docx"], ["pdf"], ["html"]]);
docMenu($("#lsExport"), "lesson", [["docx"], ["pdf"], ["html"]]);
const brfLessonWas = lessonLoad;
lessonLoad = async function () { await brfLessonWas(); brfTab(BRF.tab); };   // ⑤로 올 때마다 보던 쪽으로
brfTab(BRF.tab);
