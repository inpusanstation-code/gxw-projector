/* 아이템 추적 QA (사용자: "아이템의 흐름 자체를 추적 … 특정 아이템을 클릭해서 그 아이템과 관련된 문제를 지적하면 그에 맞춰 고치게 — 설비를 일일이 클릭해 봐야 제대로 하지도 못한다")
   Factory IO는 아이템 위치를 알려 주지 않는다 → 파이썬(itemtrack.py)이 센서가 바뀐 순간으로 "아이템 #3은 A 센서를 지나 B 센서 앞"을 추정해 qa_state의 items로 준다.
   · 배치도: 아이템 = 주황 점(멈춘 것은 빨강) — 누르면 그 아이템을 짚는다(LayoutMap.setItems / cb.onItem)
   · Factory IO 화면: 그림을 그냥 누르면 그 자리(카메라 자리로 어림)에 가장 가까운 아이템, 없으면 가장 가까운 설비(qa_click) — 누른 자리 주변 그림도 AI에게 간다
   · 짚으면 '지금 할 일'에 그 아이템 카드: 지나온 센서 · 멈춘 구간 · [이 아이템 문제를 AI에게 고치게] — 입력칸에 적은 글은 그 아이템의 문제로 간다
   AI에게는 qa_item이 만든 글(지나온 길 · 멈춘 구간 · 그 구간의 단계 · 곁 설비의 지금 ON/OFF)이 간다 → 래더(설계) + Factory IO 설비 설정을 고친다. */
QA.item = null;                                              // 짚은 아이템 번호
QA.click = null;                                             // 화면에서 누른 자리 {u, v} — 다음 질문에 그 주변 그림을 붙인다

/* 카메라가 짚은 아이템을 위에서 따라간다(사용자: "카메라는 아이템을 위에서 찍는 구도로 따라가게 할 수는 없나?").
   Factory IO의 카메라는 밖에서 자유롭게 못 움직인다 → 아이템의 어림 자리에 가장 가까운 **저장된 구역 카메라의 '위에서'(t)**로 바꾼다 — 구역이 바뀔 때만 넘어간다.
   구역 카메라(방향마다 저장)가 없으면 가장 가까운 저장 카메라로. */
function qaFollowOn() { return lsGet("gx_item_follow") !== "0"; }
function qaFollowCam(it, force) {
  const L = FVMAP.L; if (!L?.cameras?.length || !qaFollowOn()) return;
  const a = FVMAP.partOf(it.at.dev) || (it.next && FVMAP.partOf(it.next.dev)), b = (it.next && FVMAP.partOf(it.next.dev)) || a;
  if (!a) return;
  const p = { x: a.x + (b.x - a.x) * it.frac, z: a.z + (b.z - a.z) * it.frac };
  const hasSeg = L.cameras.some((c) => /^TOP S/.test(c.name));
  if ((camTopOld(L) || !hasSeg) && !TOPCAM.askedOld) { TOPCAM.askedOld = true; setTimeout(() => camTopMake(L.path, true), 50); }   // 예전 높이이거나 구간 카메라가 없다 → 다시 만들지 한 번 묻는다
  // **아이템이 있는 구간의 카메라**(TOP S줄-번호): 지난 센서와 다음 센서가 둘 다 들어오는 구도 → 그 사이의 아이템이 화면 안에 있다
  const tag = `TOP S${it.line}-${String(it.idx).padStart(2, "0")} `;
  let cam = L.cameras.findIndex((c) => c.name.startsWith(tag));
  if (cam < 0) cam = camTopOf(L, p);                         // 구간 카메라가 없으면 가장 가까운 설비 위 카메라
  if (cam < 0) {
    let best = -1, bd = 1e9;
    L.cameras.forEach((c, i) => { if (camIsVar(c)) return; const d = (c.x - p.x) ** 2 + (c.z - p.z) ** 2; if (d < bd) { bd = d; best = i; } });
    if (best < 0) return;
    const k = camVar(L.cameras[best].name), top = k ? camFind(L, k.n, "t") : -1;
    cam = top >= 0 ? top : best;
  }
  const now = Date.now();
  if (cam !== MAPVIEW.cam && (force || now - (QA.followAt || 0) > 1500)) { QA.followAt = now; fioCamera(cam, true); }
}
/* 배치도 오른쪽의 아이템 목록(사용자: "배치도에서 겹쳐 있을 때 누르기가 힘들다") — 멈춘 것 먼저, 누르면 그 아이템을 짚는다 */
(function () {
  const svg = $("#fvMap"), row = document.createElement("div"), list = document.createElement("div");
  row.className = "fv-maprow"; list.className = "fv-items view-scroll"; list.id = "fvItems"; list.hidden = true;
  svg.replaceWith(row); row.append(svg, list);
  list.addEventListener("click", (e) => { const b = e.target.closest("[data-qaitem]"); if (b) qaPickItem(+b.dataset.qaitem); });
  list.addEventListener("change", (e) => { const c = e.target.closest("[data-qaitemauto]"); if (c) { lsSet("gx_item_auto", c.checked ? "1" : "0"); list.dataset.h = ""; } });
})();
function qaItemListPaint(items) {
  const el = $("#fvItems"), live = QA.on ? items.filter((it) => !it.done) : [], fin = QA.on ? items.filter((it) => it.done && !it.merged) : [], mer = QA.on ? items.filter((it) => it.merged) : [];
  const short = (x) => esc(((x || {}).name || "").split(" | ").pop() || (x || {}).dev || "");
  const html = !live.length && !fin.length && !mer.length ? "" : `<div class="fi-head">아이템 ${live.length}개${live.some((x) => x.stuck) ? ` · <b>멈춤 ${live.filter((x) => x.stuck).length}</b>` : ""}${fin.length ? ` · <span class="fi-ok">완료 ${fin.length}</span>` : ""}</div>`
    + `<label class="fi-auto" title="멈춘 아이템이 생기면 AI가 스스로 원인을 찾아 고치고(래더 + Factory IO 설비 설정) 처음부터 다시 돌립니다 — 같은 구간은 ${QA_ITEM_MAX}번까지"><input type="checkbox" data-qaitemauto ${qaItemAutoOn() ? "checked" : ""}> 멈추면 AI가 자동으로 고치기</label>`
    + [...live].sort((a, b) => (b.stuck - a.stuck) || (a.line - b.line) || (b.idx - a.idx) || (a.id - b.id)).map((it) =>
      `<button class="fi${it.stuck ? " stuck" : ""}${it.id === QA.item ? " sel" : ""}" data-qaitem="${it.id}" title="${esc(it.line_name)} — 누르면 이 아이템을 짚습니다"><span class="fi-n">${it.short ?? it.id}</span><span class="fi-t">${short(it.at)}${it.next ? ` → ${short(it.next)}` : ""}<small>${esc(it.line_name)} · ${Math.round(it.secs)}초${it.stuck ? " · 멈춤" : ""}</small></span></button>`).join("")
    + fin.map((it) => `<div class="fi done"><span class="fi-n">✓</span><span class="fi-t">#${it.id} 완료<small>${esc(it.line_name)} · 공정의 끝 지점까지 감</small></span></div>`).join("")
    + mer.map((it) => `<div class="fi merged"><span class="fi-n">→</span><span class="fi-t">#${it.id} 본 흐름으로 넘어감<small>${esc(it.line_name)}의 끝 — 아직 완료가 아닙니다</small></span></div>`).join("");
  if (el.dataset.h !== html) { el.dataset.h = html; el.innerHTML = html; }
  if (el.hidden !== !html) { el.hidden = !html; if (typeof qaDockFit === "function") qaDockFit(); }
}
/* 멈추면 AI가 스스로(사용자: "아이템이 멈추면 AI가 자동으로 문제점을 파악하게 만들어서 수정하도록"):
   멈춘 아이템이 생기면 그 아이템을 짚어 AI에게 묻고, 수정안이 오면 바로 적용해 처음부터 다시 돌린다. 같은 구간(줄 + 다음 센서)은 QA_ITEM_MAX번까지 —
   지난 시도(진단·고친 것)를 다음 질문에 같이 줘서 같은 것을 되풀이하지 않게 한다. 그래도 안 풀리면 멈추고 사용자에게 알린다. */
const QA_ITEM_MAX = 3;
QA.itemTries = {};                                           // 구간 열쇠 → [{cause, summary, applied}]
function qaItemAutoOn() { return lsGet("gx_item_auto") === "1"; }      // 기본 끔 — 스스로 묻는 것은 사용자가 켰을 때만(시키지 않은 수정이 쌓였다)
function qaItemKey(it) { return `${it.line}:${it.next ? it.next.dev : "end"}`; }
function qaItemTried(plan, applied) {                        // app.js가 부른다: 수정안을 적용했거나(applied) 적용할 것이 없었다
  const k = QA.itemKey; if (!k) return;
  (QA.itemTries[k] ||= []).push({ cause: String(plan?.cause || "").slice(0, 500), summary: String(plan?.summary || "").slice(0, 500) || "(적용할 수정을 내지 못함)", applied });
  QA.itemKey = null; QA.itemAuto = false; QA.autoAt = Date.now();
  if (applied) QA.phaseBase = null;                          // 고쳤다 — 이 단계의 성공 횟수는 다시 센다
  if (applied) { QA.item = null; QA.itemInfo = null; FVMAP.setFocus([]); }      // 처음부터 다시 돌린다 — 아이템도 새로
}
function qaItemTriesText(k) {
  const t = (QA.itemTries[k] || []).slice(-3); if (!t.length) return "";
  return "\n[앞서 적용했지만 풀리지 않은 수정 — 이 구간에서]\n" + t.map((x, i) => `  ${i + 1}) 진단: ${x.cause || "-"}\n     고친 것: ${x.summary || "-"}`).join("\n")
    + "\n→ 위 진단은 틀렸을 가능성이 높다. 같은 것을 다시 내지 말고 다른 원인을 찾을 것.";
}
// ---- AI 자율 QA: AI가 조작 창구를 직접 쥐고 끝까지 돌 때까지 스스로(사용자: "앱에서 연결된 AI가 … 스스로 하게끔") — 도는 동안 다른 자동 고치기는 쉰다
const AGENT = { on: false, n: 0, timer: null };
const AGENT_KIND = { say: "AI", tool: "도구", result: "보고", error: "오류", info: "알림", me: "나" };
function qaAgentLine(kind, text, t) {
  const box = $("#qaAgentLog"); box.hidden = false; $("#qaAgentBox").classList.add("live");
  const stick = box.scrollTop + box.clientHeight >= box.scrollHeight - 30;
  box.insertAdjacentHTML("beforeend", `<div class="al al-${kind}"><span class="al-t">${t == null ? "" : `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`}</span><span class="al-k">${AGENT_KIND[kind] || kind}</span><span class="al-x">${esc(text)}</span></div>`);
  if (stick || kind === "me") box.scrollTop = box.scrollHeight;
}
function qaAgentPaint(a) {
  const run = a && ["starting", "running"].includes(a.state);
  AGENT.on = !!run;
  $("#qaAgent").disabled = !!run; $("#qaAgentStop").hidden = !run;
  $("#qaAsk").textContent = run ? "대기에 올리기" : "AI에게 시키기"; $("#qaAsk").classList.toggle("primary", !run);
  $("#qaUndo2").disabled = $("#qaRerun2").disabled = !!run;
  $("#qaAgentState").innerHTML = !a ? "" : run ? `<span class="spin"></span> AI가 하는 중 · ${Math.floor(a.sec / 60)}분 ${a.sec % 60}초 · 도구 ${a.calls}번` :
    a.state === "done" ? `끝 · ${Math.floor(a.sec / 60)}분 ${a.sec % 60}초` : a.state === "stopped" ? "멈춤" : `실패 — ${esc(a.error || "")}`;
  for (const l of a?.log || []) qaAgentLine(l.kind, l.text, l.t);
  if (a) AGENT.n = a.n;
}
async function qaAgentTick() {
  clearTimeout(AGENT.timer);
  const r = await window.pywebview.api.qa_agent_poll(AGENT.n);
  qaAgentPaint(r.agent);
  if (r.agent && ["starting", "running"].includes(r.agent.state)) { AGENT.timer = setTimeout(qaAgentTick, 1000); return; }
  if (r.agent && AGENT.started) {                             // 끝났다 — 바뀐 래더를 다시 읽고, 대기에 올려 둔 글이 있으면 이어서 시킨다
    AGENT.started = false; QA.autoAt = Date.now();
    toast(r.agent.state === "done" ? "AI가 끝냈습니다 — 보고를 보세요" : r.agent.error || "AI가 멈췄습니다", r.agent.state !== "done", 6000);
    if (typeof fixRefresh === "function") { try { await fixRefresh(); } catch (e) { /* 다음에 */ } }
    if (QA.notes.length && r.agent.state !== "stopped") { const n = QA.notes.splice(0); qaNotesPaint(); qaAgentAsk(n.join("\n"), n.join(" / ")); }
  }
}
/* QA 칸의 요청 하나(본 문제 · 래더 수정 · 조건 추가)를 도구를 쥔 AI에게 — 예전의 '수정안만 내는 AI'(design_fix)는 태그 잇기·실험을 못 해 "아무리 해달라고 해도 안 됐다"(사용자).
   AI가 하는 중이면 대기에 올리고 끝나면 이어서 시킨다. */
async function qaAgentSync() {                               // 화면을 다시 읽었거나 패널을 열었을 때: AI가 이미 일하는 중이면 그 기록을 이어서 보인다
  if (AGENT.on || AGENT.started) return;
  let r = null; try { r = await window.pywebview.api.qa_agent_poll(AGENT.n); } catch (e) { return; }
  if (!r?.agent || !["starting", "running"].includes(r.agent.state)) return;
  AGENT.started = true; qaAgentPaint(r.agent); qaAgentTick();
}
async function qaAgentAsk(goal, shown, full) {
  goal = (goal || "").trim();
  if ($("#tutorPane").hidden && typeof openTutor === "function") await openTutor();      // 기록·보고가 보이게
  await qaAgentSync();
  if (AGENT.on) { if (goal) qaNoteAdd(shown || goal); return; }
  if (!full && !goal) { toast("무엇을 할지 아래 칸에 적으세요 — 예: 초록 베이스는 푸셔 0으로 밀어 내 줘 / 컨베이어가 멈춰서 부품이 서 있다", true, 6000); $("#tutorInput").focus(); return; }
  AGENT.on = true; AGENT.n = 0;
  const imgs = typeof shotsTake === "function" ? shotsTake() : [];      // 입력칸에 붙여 둔 그림(paste.js) — AI가 gxw_user_images로 본다
  qaAgentLine("me", (shown || goal || "공장 전체를 맡김") + (imgs.length ? ` 🖼 그림 ${imgs.length}장` : ""));
  const r = await window.pywebview.api.qa_agent_start(full ? { goal, images: imgs } : { goal, mode: "ask", images: imgs });
  if (!r.ok) { AGENT.on = false; qaAgentLine("error", r.error || "시작하지 못했습니다"); return; }
  AGENT.started = true;
  qaAgentPaint(r.agent); qaAgentTick();
}
function qaAgentStart() {
  if (!confirm("공장 전체를 AI에게 맡길까요? 시작부터 끝까지 돌 때까지 스스로 실험하고 고칩니다 — 오래 걸리고(수십 분) 공장이 여러 번 다시 시작됩니다. 한 가지만 고치려면 아래 칸에 적고 [AI에게 시키기]를 쓰세요.")) return;
  const input = $("#tutorInput"), goal = (input.value || "").trim(); input.value = "";
  qaAgentAsk(goal, goal ? `공장 전체 맡김 · ${goal}` : "", true);
}
document.addEventListener("click", (e) => {
  if (e.target.closest("#qaAgent")) qaAgentStart();
  else if (e.target.closest("#qaAsk")) qaSend();
  else if (e.target.closest("#qaAgentStop")) api("qa_agent_stop");
  else if (e.target.closest("#qaRerun2")) qaReset();
  else if (e.target.closest("#qaUndo2")) api("fix_undo").then(async (r) => {
    if (!r?.ok) return;
    await fixRefresh(); qaAgentLine("info", "마지막 수정을 되돌렸습니다(래더 · 설계)"); toast("마지막 수정을 되돌렸습니다");
  });
});

function qaItemAuto(items) {
  if (AGENT.on) return;
  if (!QA.on || !qaItemAutoOn() || QA.busy || Tutor.busy || QA.itemAuto) return;
  if (!["idle", "applied"].includes(QA.fix.state) || Date.now() - (QA.autoAt || 0) < 20000) return;   // 방금 고쳐 다시 돌렸으면 잠깐 지켜본다
  const stuck = items.filter((x) => x.stuck && !x.done).sort((a, b) => b.secs - a.secs);
  for (const it of stuck) {
    const k = qaItemKey(it), n = (QA.itemTries[k] || []).length;
    if (n >= QA_ITEM_MAX) { if (!(QA.gaveUp ||= {})[k]) { QA.gaveUp[k] = true; toast(`아이템 #${it.id}의 구간은 AI가 ${n}번 고쳐도 풀리지 않았습니다 — 무엇이 보이는지 적어서 다시 시키거나 설비 위치를 확인하세요`, true, 9000); } continue; }
    QA.itemAuto = true;
    qaPickItem(it.id).then(() => { if (QA.item === it.id) qaItemSend("", true); else QA.itemAuto = false; });
    return;
  }
  if (stuck.length) return;
  /* 멈춘 것은 없지만 헛도는 설비가 있다(timing.py — 집게가 빈손으로 오르내림 · 고정 장치가 부품 없이 닫힘 · 멈춤 날·팔레트가 어긋남) → 그것도 스스로 고치게 */
  for (const f of QA.st?.timing || []) {
    const k = "timing:" + f.dev, n = (QA.itemTries[k] || []).length;
    if (n >= QA_ITEM_MAX) continue;
    QA.itemAuto = true; QA.itemKey = k;
    qaFixAsk("앱이 기록에서 헛도는 설비를 찾았다(줄은 멈추지 않았지만 부품과 어긋나게 움직인다):\n" + (QA.st.timing || []).map((x) => "- " + x.text).join("\n")
      + "\n이 설비가 움직이는 때를 부품이 실제로 와 있을 때로 고쳐라(그 단계의 until을 부품을 보는 센서로, 집기 전에 기다리는 단계, 집은 뒤 '집힌 것 있음'을 기다리기). 기록에서 센서가 켜지는 때를 확인하고 고칠 것."
      + qaItemTriesText(k), `자동 · 헛도는 설비 · ${(f.name || f.dev).split(" | ").pop()}`);
    if (FVMAP.L && f.part != null) FVMAP.setFocus([f.part], ["헛돎"]);
    return;
  }
  /* 아이템으로는 못 잡았지만 줄이 멈춰 있다(추적이 놓친 아이템 · 센서를 못 지난 아이템) → 그 줄의 멈춘 단계를 */
  for (const l of (QA.st?.lines || []).filter(qaStalled).sort((a, b) => b.secs - a.secs)) {
    const k = `line:${l.name}:${l.k}`, n = (QA.itemTries[k] || []).length;
    if (n >= QA_ITEM_MAX) continue;
    QA.itemAuto = true; QA.itemKey = k;
    qaFixAsk(qaProblem(l) + "\n앱이 이 줄이 멈춘 것을 알아채고 스스로 묻는다. 목표는 부품이 흐름대로 끝까지 가는 것 — 고침 없이 끝내지 말 것." + qaItemTriesText(k), `자동 · 멈춘 줄 · ${l.name} ${l.k}/${l.n}단계`);
    return;
  }
}
/* QA의 세 단계(사용자: "하나씩 보내면서 성공하는지 확인 > 연속으로 보내서 성공 및 잘못되는 것 QA > 최종 래더 및 공장 설비 확정" · "하나씩 보내는 시험 중이라는 걸 알 수 있게"):
   ① 하나씩 — Emitter가 앞선 아이템이 줄을 다 지나간 뒤에만 다음 것을 낸다(설계의 start_outs, 래더의 M998 = 0). 본 흐름이 QA_PHASE_OK번 끝까지 가면 스스로 ②로.
   ② 연속 — M998 = 1(래더는 그대로, 비트만). 쌓임·부딪힘·짝 안 맞음을 본다. 멈추면 AI가 고친다. QA_PHASE_OK2번 끝까지 가고 멈춘 것이 없으면 ③을 누를 수 있다.
   ③ 확정 — QA를 끝내고 ⑤ 완성·설명으로(래더 저장 · 설명서).
   고친 뒤에는 그 단계의 성공 횟수를 다시 센다. 설계가 Emitter를 늘 켜 두는 예전 것이면 먼저 [하나씩 보내는 시험으로 바꾸기](qa_feed_setup — AI 없이). */
const QA_PHASE_OK = 2, QA_PHASE_OK2 = 3;
(function () {
  const el = document.createElement("div"); el.id = "qaPhase"; el.className = "qa-phase"; el.hidden = true;
  $("#qaBoard").before(el);
  el.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-qaphase]"); if (!b) return;
    const a = b.dataset.qaphase;
    if (a === "setup") { b.disabled = true; const r = await api("qa_feed_setup"); if (r?.ok) { toast(`Emitter를 한 번에 하나씩 보내게 바꿨습니다 (${r.notes.join(", ")}) — 처음부터 다시 돌립니다`, false, 6000); await fixRefresh(); $("#fixUndo").disabled = false; QA.phaseBase = null; if (typeof qaReset === "function") await qaReset(); } }
    else if (a === "cont") { await api("qa_feed", true); QA.phaseBase = null; toast("연속 투입으로 넘어갑니다 — 아이템이 잇달아 나옵니다"); }
    else if (a === "single") { await api("qa_feed", false); QA.phaseBase = null; toast("한 번에 하나씩 보내는 시험으로 돌아갑니다"); }
    else if (a === "final") { if (!confirm("지금 래더와 공장 설정으로 확정할까요?\nQA를 끝내고 [완성 · 설명] 단계로 갑니다(래더 저장 · 학생용 설명 만들기).")) return; qaEnd(); FLOW.saved.done[4] = true; flowGo(5); }
    QA.phaseHtml = "";
  });
})();
function qaPhasePaint(r) {
  const el = $("#qaPhase"), f = r?.feed;
  if (!QA.on || !r?.design || !f) { el.hidden = true; return; }
  const done = r.lines?.[0]?.done || 0, stuck = (r.items || []).filter((x) => x.stuck && !x.done).length;
  const ph = !f.can ? 0 : f.cont ? 2 : 1;
  if (QA.phaseNow !== ph || QA.phaseBase == null || done < QA.phaseBase) { QA.phaseNow = ph; QA.phaseBase = done; }
  const ok = done - QA.phaseBase;
  if (ph === 1 && ok >= QA_PHASE_OK && !stuck && !QA.phaseBusy && r.run && r.m0 && !r.agent_hold) {       // 하나씩이 됐다 → 스스로 연속으로
    QA.phaseBusy = true;
    api("qa_feed", true).then(() => { QA.phaseBusy = false; QA.phaseBase = null; toast(`하나씩 보내는 시험 통과(${ok}번 끝까지 감) — 이제 연속으로 보내며 시험합니다`, false, 7000); });
  }
  const step = (n, t, cls) => `<span class="ph ${cls}"><b>${n}</b>${t}</span>`;
  const bar = step("①", "하나씩 보내기", ph === 1 ? "now" : ph === 2 ? "done" : "todo") + `<span class="ph-arrow">›</span>` + step("②", "연속으로 보내기", ph === 2 ? "now" : "todo")
    + `<span class="ph-arrow">›</span>` + step("③", "래더 · 설비 확정", "todo");
  let msg, acts;
  if (ph === 0) {
    msg = `지금 설계는 Emitter를 <b>늘 켜 둡니다</b>${f.always?.length ? ` (${f.always.map((x) => esc((x.name || x.dev).split(" | ").pop())).join(", ")})` : ""} — 래더는 줄마다 아이템 하나만 따라가서, 계속 나오는 아이템이 입구에 쌓여 서 있게 됩니다.`;
    acts = `<button class="btn primary small" data-qaphase="setup">하나씩 보내는 시험으로 바꾸기</button>`;
  } else if (ph === 1) {
    msg = `<b>하나씩 보내는 시험 중입니다</b> — 앞선 아이템이 끝까지 간 뒤에 다음 아이템이 나옵니다. 끝까지 간 횟수 <b>${ok} / ${QA_PHASE_OK}</b>${stuck ? ` · 멈춘 아이템 ${stuck}개(AI가 고치는 중이거나 고칠 차례)` : ""}. ${QA_PHASE_OK}번 되면 연속 투입으로 넘어갑니다.`;
    acts = `<button class="btn small" data-qaphase="cont" title="기다리지 않고 지금 연속 투입으로">연속으로 넘어가기</button>`;
  } else {
    const ready = ok >= QA_PHASE_OK2 && !stuck && !(r.timing || []).length;
    msg = `<b>연속으로 보내는 시험 중입니다</b> — 아이템이 잇달아 나옵니다. 쌓임 · 부딪힘 · 삐뚤게 고정 · 짝이 안 맞는 것을 봅니다. 끝까지 간 횟수 <b>${ok}</b>${stuck ? ` · <b class="bad-note">멈춘 아이템 ${stuck}개</b>` : " · 멈춘 것 없음"}.`
      + (ready ? " 이대로 확정해도 됩니다." : ` ${QA_PHASE_OK2}번 넘게 끝까지 가고 멈춘 것이 없으면 확정할 수 있습니다.`);
    acts = `<button class="btn small" data-qaphase="single">하나씩으로 돌아가기</button><button class="btn small" data-qalook title="지금 Factory IO 화면을 AI가 보고 삐뚤게 고정된 아이템 · 짝이 안 맞는 조립을 찾아 고칩니다(멈춘 것이 없어도)">화면 보고 점검</button>`
      + `<button class="btn ${ready ? "primary" : ""} small" data-qaphase="final">③ 래더 · 설비 확정 →</button>`;
  }
  if (r.missing?.length) {                                   // 빠진 것으로 보이는 설비(combos.py — 설비 세트 추론): 앱이 그 장면의 같은 설비를 본떠 넣는다
    const ko = { sensor: "센서", emitter: "Emitter", remover: "Remover" };
    msg += `<br><b class="bad-note">빠진 것으로 보이는 설비 ${r.missing.length}개</b> — 앱이 알아서 넣을 수 있습니다(이 장면의 같은 설비를 본뜸).`
      + `<details class="ph-miss"><summary>무엇을 왜 넣는지 보기</summary>${r.missing.map((o) => `<div class="ph-m" data-qamiss="${o.on}"><b>${ko[o.kind]} · ${esc(o.name)}</b><span>${esc(o.why)}</span></div>`).join("")}</details>`;
    acts += `<button class="btn small" data-qamissshow title="넣을 자리 곁의 설비를 배치도에 표시합니다">배치도에서 자리 보기</button>`
      + `<button class="btn small" data-qacombo="test" title="원본은 그대로 두고 사본 장면에 넣습니다 — Factory IO에서 열어 먼저 봅니다">사본 장면에 넣어 시험</button>`
      + (S.settings.scene_install_ok ? `<button class="btn primary small" data-qacombo="real">빠진 설비 ${r.missing.length}개 설치</button>` : `<span class="qa2-sub">원본 장면에 넣는 것은 사본이 Factory IO에서 열리는 것을 확인할 때까지 막아 두었습니다</span>`);
  }
  if (r.timing?.length) msg += `<br><b class="bad-note">헛도는 설비 ${r.timing.length}개</b> — ${r.timing.slice(0, 3).map((x) => esc((x.name || x.dev).split(" | ").pop()) + `(${x.bad}/${x.acts}번)`).join(", ")}: 부품과 어긋나게 움직입니다${qaItemAutoOn() ? " (AI가 고칩니다)" : ""}.`;
  if (r.wh_sort) {                                           // 창고 분류 기준(whsort.py): 어느 스태커 크레인으로 보낼지 — 사용자가 바꾼다
    const w = r.wh_sort, t = w.targets || [];
    msg += `<br><b>창고 분류</b>: ${esc(w.text)} · 보낸 팔레트 ${t.map((x, i) => `${esc(x.label)} ${w.sent?.[i] ?? 0}개`).join(", ")}`;
    acts += `<button class="btn small" data-whsort title="팔레트를 어느 크레인으로 보낼지 기준을 바꿉니다(래더를 다시 만듭니다)">창고 분류 기준 바꾸기</button>`;
  }
  const html = `<div class="ph-bar">${bar}</div><div class="ph-msg">${msg}</div><div class="ph-acts">${acts}</div>`;
  if (QA.phaseHtml !== html) { QA.phaseHtml = html; el.innerHTML = html; }
  el.hidden = false;
}
/* 빠진 설비 한 번에 설치(사용자: "서로 combination으로 잘 엮이는 설비들 세트가 있잖아. 그 정도 추론하고 필요한 부분에 알아서 설치하게"):
   combos.suggest가 찾은 것(움직이는 설비 앞의 센서 · 센서 없는 긴 컨베이어 · 팔레트 줄 맨 앞의 Emitter · 줄 끝의 Remover)을 장면 파일에 넣는다 → Factory IO가 다시 연다.
   Factory IO가 본떠 넣은 설비를 받아 주는지는 확인 전 → [사본 장면에 넣어 시험]으로 먼저 볼 수 있다. */
async function qaComboApply(test) {
  const n = QA.st?.missing?.length || 0; if (!n) return;
  if (test) {
    const r = await api("scene_combo_apply", { test: true });
    if (!r?.ok) return;
    if (confirm(`사본 장면에 설비 ${r.n}대를 넣었습니다.\n${r.path}\n\nFactory IO에서 이 사본을 열어 볼까요? (자리·방향이 맞는지 확인용 — 지금 장면은 닫힙니다)`)) { lsSet("gx_fr_ok", "1"); await fioRefresh(true, false, r.path); }
    return;
  }
  if (!confirm(`이 프로젝트의 장면에 빠진 설비 ${n}대를 넣을까요?\n\n· 장면 파일을 고칩니다(원본은 백업). 새 태그를 I/O에 넣고, 새 Emitter·Remover는 설계·래더에도 넣습니다([되돌리기]로 래더·설계는 되돌립니다).\n· Factory IO에서 장면을 다시 엽니다 — 저장하지 않은 변경은 사라집니다.\n· Factory IO가 받아 주지 않으면 백업 파일로 되돌리세요. 걱정되면 [사본 장면에 넣어 시험]을 먼저 하세요.`)) return;
  const r = await api("scene_combo_apply", {});
  if (!r?.ok) return;
  const devs = r.added.flatMap((a) => a.tags.map((t) => `${t.device} ${t.name}`));
  toast(r.note || `설비 ${r.n}대를 넣었습니다 (${devs.slice(0, 4).join(", ")}${devs.length > 4 ? " …" : ""}) — Factory IO에서 장면을 다시 엽니다. 새 센서는 QA에서 AI가 쓰게 됩니다`, !!r.note, 10000);
  await fixRefresh(); if (r.can_undo) $("#fixUndo").disabled = false;
  QA.phaseHtml = ""; lsSet("gx_fr_ok", "1");
  QA.installed = { path: r.path, backup: r.backup };          // 다시 연 뒤 Factory IO가 정말 열었는지 본다(못 열었으면 백업으로)
  await fioRefresh(true, false, r.path);
}
/* 설비를 넣고 Factory IO를 다시 연 뒤: Factory IO가 그 장면을 못 열었으면(Player.log) 백업으로 되돌리고 다시 연다 — 사용자의 장면이 망가진 채 남지 않게 */
async function installAfterRefresh() {
  const it = QA.installed; if (!it) return;
  QA.installed = null;
  const r = await api("scene_open_check", it.path, it.backup);
  if (!r?.ok || !r.failed) return;
  alert(`Factory IO가 설비를 넣은 장면을 열지 못했습니다.\n${r.error || ""}\n\n` + (r.restored ? "장면 파일을 넣기 전의 백업으로 되돌렸습니다. Factory IO에서 다시 엽니다." : `백업으로 되돌리지 못했습니다 — 이 파일로 직접 되돌리세요:\n${it.backup}`));
  if (r.restored) { await fixRefresh(); QA.phaseHtml = ""; await fioRefresh(true, false, it.path); }
}
/* 창고 분류 기준 창(사용자: "RFID 인식으로 분류 기준을 나누고 stacker 2개에 분배 … 나중에 유저가 그 기준을 변경할 수 있도록") */
async function whSortOpen() {
  let w = QA.st?.wh_sort;
  if (!w) { const st = await window.pywebview.api.qa_state(); w = st?.ok && st.wh_sort; }      // QA를 켜지 않아도 연다
  if (!w) { toast("이 프로젝트의 공정 설계에는 창고 분류(두 크레인으로 나누기) 설정이 없습니다", true, 6000); return; }
  const t = w.targets || [], A = esc(t[0]?.label || "첫째"), B = esc(t[1]?.label || "둘째");
  const OPT = {                                              // 방식마다 제목 · 어디로 가는지(whsort.MODES와 같은 열쇠)
    parity: ["번호 짝수 / 홀수로 나누기", `짝수 → <b>${A}</b> · 홀수 → <b>${B}</b>`],
    parity_swap: ["짝수 / 홀수 거꾸로", `홀수 → <b>${A}</b> · 짝수 → <b>${B}</b>`],
    below: ["번호 기준값으로 나누기", `N보다 작으면 → <b>${A}</b> · N 이상 → <b>${B}</b>`],
    free: ["분류 없이 비어 있는 크레인으로", `${B}의 길이 비어 있으면 ${B}, 아니면 ${A}`],
    only0: [`모두 ${A}로`, `${B}는 쓰지 않음`],
    only1: [`모두 ${B}로`, `${A}는 쓰지 않음`],
  };
  let d = $("#whSortDlg");
  if (!d) { d = document.createElement("dialog"); d.id = "whSortDlg"; d.className = "wh-sort"; document.body.append(d); }
  d.innerHTML = `<header class="wh-head"><h3>창고 분류 기준</h3><button class="wh-x" id="whClose" title="닫기">✕</button></header>`
    + `<p class="wh-desc">팔레트가 입고 RFID 리더를 지날 때 읽은 일련번호로 어느 크레인에 쌓을지 정합니다.</p>`
    + `<div class="wh-now"><div><span>지금 기준</span><b>${OPT[w.mode]?.[0] || esc(w.text)}</b></div><div><span>보낸 팔레트</span><b>${t.map((x, i) => `${esc(x.label)}: ${w.sent?.[i] ?? 0}개`).join("<br>")}</b></div>`
    + `<div><span>마지막 RFID 번호</span><b>${w.rfid || "아직 없음"}</b></div></div>`
    + `<div class="wh-list">` + Object.keys(w.modes || OPT).filter((k) => OPT[k]).map((k) => `<label class="wh-opt${k === w.mode ? " on" : ""}">`
      + `<input type="radio" name="whm" value="${k}" ${k === w.mode ? "checked autofocus" : ""}><span class="wh-txt"><b>${OPT[k][0]}</b><small>${OPT[k][1]}</small>`
      + (k === "below" ? `<span class="wh-n">N = <input type="number" id="whVal" value="${+w.value || (w.rfid || 0)}"></span>` : "") + `</span></label>`).join("") + `</div>`
    + `<footer class="wh-foot"><span class="wh-note">적용하면 래더를 다시 만들어 바로 넣습니다 · [되돌리기] 가능</span><button class="btn small" id="whCancel">닫기</button><button class="btn primary small" id="whApply">적용</button></footer>`;
  d.querySelectorAll("input[name=whm]").forEach((r) => r.onchange = () => d.querySelectorAll(".wh-opt").forEach((l) => l.classList.toggle("on", l.contains(r) && r.checked)));
  d.querySelector("#whClose").onclick = d.querySelector("#whCancel").onclick = () => d.close();
  d.querySelector("#whApply").onclick = async () => {
    const m = d.querySelector("input[name=whm]:checked")?.value; if (!m) return;
    const r = await api("wh_sort_set", m, +d.querySelector("#whVal").value || 0);
    if (r?.ok) { toast(`창고 분류 기준을 바꿨습니다 — ${r.text}`, false, 6000); d.close(); QA.phaseHtml = ""; await fixRefresh(); $("#fixUndo").disabled = false; }
    else alert(r?.error || "바꾸지 못했습니다");
  };
  d.showModal();
}
/* 분류 기준 창 — 분류에 쓰이는 설비 모두(사용자: "분류는 창고만 하는 게 아니잖아. pusher나 blade, turn table, pickandplace, wheel sorter, arm sorter, positioner … 그 설비와 센서들의 연관관계를 구성해서 유저가 분류 기준을 설정할 수 있게").
   설비마다 카드: 지금 기준 · 기준으로 쓸 센서(곁의 것, 무엇인지 알려 주는 센서 먼저) · 조건 → [적용] = Api.sort_set.
   설계가 그 설비를 이미 움직이고 있으면 조건만 바꿔 래더를 다시 만들고, 아니면(안 쓰는 설비 · 태그가 안 이어진 설비) 그 기준을 도구를 쥔 AI에게 넘긴다. */
const SORT = { pts: [] };
function sortEditHTML(pt, simple) {
  const s = pt.sensors.find((x) => x.dev === simple?.dev) || pt.sensors[0];
  if (!s) return `<span class="so-sub">곁(5 m 안)에 기준으로 쓸 센서가 없습니다 — 아래 칸에서 AI에게 말로 시키세요.</span>`;
  const same = simple && simple.dev === s.dev, vals = same ? (simple.values || []).map(String) : [];
  const sel = `<select data-sodev title="기준으로 쓸 센서 — 이 설비에서 가까운 순(무엇인지 알려 주는 센서가 먼저)">` + pt.sensors.map((x) =>
    `<option value="${esc(x.dev)}" ${x.dev === s.dev ? "selected" : ""}>${esc(x.name || x.dev)} · ${esc(x.dev)} · ${x.dist} m${x.now == null ? "" : ` · 지금 ${x.word ? x.now : x.now ? "켜짐" : "꺼짐"}`}</option>`).join("") + `</select>`;
  let cond;
  if (!s.word) cond = `<select data-soop><option value="on" ${same && simple.op === "off" ? "" : "selected"}>켜지면</option><option value="off" ${same && simple.op === "off" ? "selected" : ""}>꺼지면</option></select>`;
  else if (s.values) cond = `<span class="so-vals">` + Object.entries(s.values).map(([v, nm]) => `<label><input type="checkbox" data-soval value="${v}" ${vals.includes(v) ? "checked" : ""}> ${esc(nm)} <small>${v}</small></label>`).join("") + `</span>`;
  else cond = `<select data-soop>${["=", "<>", ">", ">=", "<", "<="].map((o) => `<option ${same && simple.op === o ? "selected" : ""}>${o}</option>`).join("")}</select><input type="number" data-sonum value="${vals[0] ?? (s.now ?? 0)}">`;
  return `<div class="so-row"><span class="so-lab">센서</span>${sel}</div><div class="so-row"><span class="so-lab">${s.word ? (s.values ? "이것일 때" : "값이") : "신호가"}</span>${cond}<span class="grow"></span><button class="btn primary small" data-soapply>적용</button></div>`;
}
function sortCardHTML(pt) {
  const u = pt.used, outs = pt.outs.map((o) => `${o.dev}`).join(" · ");
  const now = pt.unwired ? `<b class="so-warn">출력 태그가 드라이버에 안 이어져 있습니다</b> — 기준을 정해 [적용]하면 AI가 태그를 잇고 설계에 넣습니다`
    : u ? `<b>${esc(pt.text || "조건 없음")}</b> <span class="so-sub">(${esc(u.label)})</span>` : `<b class="so-warn">설계가 아직 이 설비를 쓰지 않습니다</b> — 기준을 정해 [적용]하면 AI가 순서·시간을 맞춰 넣습니다`;
  return `<section class="so-card" data-sopart="${pt.part}"><div class="so-h"><span class="so-kind">${esc(pt.kind)}</span><b>${esc(pt.name)}</b><small>${esc(outs)}</small><span class="grow"></span><button class="pane-btn" data-eqrt title="조건을 여럿 걸고, 기다리는 시간·켤 출력·얼마나 켤지·돌아오기까지 정합니다">자세히 설정</button><button class="pane-btn" data-soshow title="배치도와 Factory IO 화면이 이 설비로">위치 보기</button></div>`
    + `<div class="so-now"><span class="so-lab">지금 기준</span>${now}</div><div class="so-edit">${sortEditHTML(pt, pt.simple)}</div><div class="eq-rt" hidden></div></section>`;
}
async function sortOpen() {
  const r = await api("sort_info"); if (!r?.ok) return;
  SORT.pts = r.points;
  let d = $("#sortDlg");
  if (!d) {
    d = document.createElement("dialog"); d.id = "sortDlg"; d.className = "wh-sort so-dlg"; document.body.append(d);
    d.addEventListener("change", (e) => {                     // 센서를 바꾸면 그 센서에 맞는 조건 칸으로
      const sel = e.target.closest("[data-sodev]"); if (!sel) return;
      const card = sel.closest("[data-sopart]"), pt = SORT.pts.find((p) => p.part === +card.dataset.sopart);
      $(".so-edit", card).innerHTML = sortEditHTML(pt, { dev: sel.value, op: "", values: [] });
    });
    d.addEventListener("click", async (e) => {
      if (e.target.closest("#soClose")) { d.close(); return; }
      const card = e.target.closest("[data-sopart]"); if (!card || e.target.closest(".eq-rt")) return;      // 루틴 칸(자세히 설정)은 equip.js가 받는다
      const pt = SORT.pts.find((p) => p.part === +card.dataset.sopart);
      if (e.target.closest("[data-soshow]")) { d.close(); if (!FVMAP.L) { fvToggle(true); await fvMapToggle(true); } if (FVMAP.L) { FVMAP.select(pt.part, true); FVMAP.setFocus([pt.part], [pt.kind]); camGoPart(FVMAP, FVMAP.L.parts[pt.part]); } return; }
      if (!e.target.closest("[data-soapply]")) return;
      const dev = $("[data-sodev]", card)?.value, op = $("[data-soop]", card)?.value || "=";
      const values = $("[data-sonum]", card) ? [$("[data-sonum]", card).value] : [...card.querySelectorAll("[data-soval]:checked")].map((c) => c.value);
      const res = await api("sort_set", pt.part, { dev, op, values });
      if (res?.ok) { toast(`분류 기준을 바꿨습니다 — ${res.name}: ${res.text}`, false, 6000); await fixRefresh(); sortOpen(); return; }
      if (res?.ask) { d.close(); toast("이 설비는 설계에 새로 넣어야 해서 AI에게 맡겼습니다 — AI 해설 창의 기록을 보세요", false, 7000); qaAgentAsk(res.ask, `분류 기준: ${pt.name} — ${res.text}`); }
    });
  }
  // 탭(equip.js): 설비별 분류·동작(이 카드들) · 여러 곳으로 나누기 · Factory IO 설정 · 자리 맞추기
  d.innerHTML = `<header class="wh-head"><h3>설비 설정</h3><button class="wh-x" id="soClose" title="닫기">✕</button></header>` + eqTabsHTML()
    + `<div class="eq-pane" data-eqpane="sort"><p class="wh-desc">분류에 쓰이는 설비마다, 곁의 센서 가운데 무엇을 기준으로 움직일지 정합니다. 한 가지 기준이면 아래 칸에서 바로, 조건을 여럿 걸거나 시간·출력까지 정하려면 [자세히 설정]. 적용하면 래더를 다시 만들어 바로 넣습니다([되돌리기] 가능).</p>`
    + (r.wh ? `<div class="so-whrow"><span>창고(스태커 크레인)처럼 여러 곳으로 나눠 보내는 기준은 따로 있습니다</span><button class="btn small" data-eqtab="multi">여러 곳으로 나누기…</button></div>` : "")
    + `<div class="so-list">` + (r.points.length ? r.points.map(sortCardHTML).join("") : `<p class="so-sub">이 장면에는 분류에 쓰는 설비(푸셔 · 멈춤 날 · 턴테이블 · 집게 · 휠/암 분류기 · 위치 결정기)가 없습니다.</p>`) + `</div></div>` + eqPanesHTML();
  if (!d.open) d.showModal();
  eqAfter();
}
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-whsort]")) { sortOpen(); return; }
  const b = e.target.closest("[data-qacombo]"); if (b) { qaComboApply(b.dataset.qacombo === "test"); return; }
  const ms = QA.st?.missing || [];
  if (e.target.closest("[data-qamissshow]") && ms.length && FVMAP.L) { FVMAP.setFocus(ms.map((o) => o.on), ms.map((o) => `＋${o.id}`)); FVMAP.fit?.(); return; }
  const one = e.target.closest("[data-qamiss]");
  if (one && FVMAP.L) { const i = +one.dataset.qamiss; FVMAP.setFocus([i], ["여기"]); FVMAP.select(i, true); FVMAP.clear(); camGoPart(FVMAP, FVMAP.L.parts[i]); }
});

/* 팔레트 Emitter 만들기(사용자: "pallete emitter가 없어서 진행을 못하면 ai가 직접 적절한 곳에 생성해서 작동하게") — 장면 파일에 넣으므로 Factory IO가 다시 열어야 한다.
   Factory IO가 복제한 설비·'Pallet' 받침을 받아 주는지는 확인 전 → [사본 장면에 넣어 시험]으로 먼저 볼 수 있다. */
async function qaAddEmitter(test, at) {
  if (test) {
    const r = await api("scene_add_emitter", { test: true, ...(at || {}) });
    if (!r?.ok) return;
    if (confirm(`사본 장면에 팔레트 Emitter를 넣었습니다.\n${r.path}\n\nFactory IO에서 이 사본을 열어 볼까요? (팔레트가 나오는지 · 자리가 맞는지 확인용 — 지금 장면은 닫힙니다)`)) { lsSet("gx_fr_ok", "1"); await fioRefresh(true, false, r.path); }
    return;
  }
  if (!confirm("이 프로젝트의 장면에 팔레트 Emitter를 만들어 넣을까요?\n\n· 장면 파일을 고칩니다(원본은 백업). 새 태그를 I/O와 설계·래더에도 넣습니다(해설 패널의 [되돌리기]로 래더·설계는 되돌립니다).\n· Factory IO에서 장면을 다시 엽니다 — 저장하지 않은 변경은 사라집니다.\n· Factory IO가 받아 주지 않으면 백업 파일로 되돌리세요. 걱정되면 [사본 장면에 넣어 시험]을 먼저 하세요.")) return;
  const r = await api("scene_add_emitter", at || {});
  if (!r?.ok) return;
  toast(r.note || `팔레트 Emitter ${r.device}(${r.name})를 넣었습니다 — Factory IO에서 장면을 다시 엽니다`, !!r.note, 9000);
  await fixRefresh(); if (r.can_undo) $("#fixUndo").disabled = false;
  QA.phaseHtml = ""; lsSet("gx_fr_ok", "1");
  QA.installed = { path: r.path, backup: r.backup };
  await fioRefresh(true, false, r.path);
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-qaemit]"); if (b) { qaAddEmitter(b.dataset.qaemit === "test"); return; }
  const sp = QA.st?.need_emitter?.spot;
  if (e.target.closest("[data-qaemitshow]") && sp && FVMAP.L) { FVMAP.setFocus([sp.part], ["팔레트 Emitter 자리"]); FVMAP.select(sp.part, true); FVMAP.clear(); camGoPart(FVMAP, FVMAP.L.parts[sp.part]); }
});

/* WASD로 카메라(사용자: "카메라를 wasd로 컨트롤이 되는 것 같은데 그걸 기본으로 어디서나"):
   Factory IO 창이 앞에 있을 때의 WASD(자유 비행)는 밖에서 흉내 낼 수 없다 — 키를 받게 하려면 Factory IO 창이 앞에 와야 하고, 전체 화면이면 앱을 덮는다.
   그래서 앱 안에서는 **저장된 카메라 사이를 WASD로 옮긴다**: W 위쪽(멀리) · S 아래쪽 · A 왼쪽 · D 오른쪽의 가장 가까운 카메라로, Q/E 돌려 보기.
   설비 위 카메라(TOP)가 있으면 그것들 사이를 촘촘히 다닌다. 글을 치는 중이거나 래더 쓰기 모드에서는 가로채지 않는다. Factory IO 화면이 보일 때만. */
function camKeyMove(wx, wz) {
  const L = camLayout(); if (!L?.cameras?.length) return false;
  if (MAPVIEW.cam < 0) { if (!camEnsure()) return true; }
  const c = L.cameras[MAPVIEW.cam], tops = camIsTop(c) || L.cameras.some(camIsTop);
  let fx = 0, fz = 1;                                         // 화면의 '위'가 가리키는 쪽 — 카메라가 서 있는 곳에서 보는 점으로
  if (c.cx != null && Math.hypot(c.x - c.cx, c.z - c.cz) > 0.3) { const d = Math.hypot(c.x - c.cx, c.z - c.cz); fx = (c.x - c.cx) / d; fz = (c.z - c.cz) / d; }
  const rx = fz, rz = -fx, dx = wx * rx + wz * fx, dz = wx * rz + wz * fz;      // (wx 오른쪽, wz 위) → 바닥의 방향
  let best = -1, bd = 1e9;
  L.cameras.forEach((o, j) => {
    if (j === MAPVIEW.cam || (tops ? !camIsTop(o) : camIsVar(o))) return;
    const vx = o.x - c.x, vz = o.z - c.z, d = Math.hypot(vx, vz); if (d < 0.3) return;
    if ((vx * dx + vz * dz) / d < 0.5) return;               // 그쪽 60° 안
    if (d < bd) { bd = d; best = j; }
  });
  if (best >= 0) fioCamera(best);
  return true;
}
document.addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
  const k = e.key.toLowerCase();
  if (!"wasdqe".includes(k) || k.length !== 1) return;
  const t = e.target, typing = t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
  if (typing || $("#fioView").hidden || document.querySelector("dialog[open]") || (document.body.dataset.view === "ladder" && L.mode === "write" && !document.body.classList.contains("qa-dock"))) return;
  const done = k === "q" ? (camRot(-1), true) : k === "e" ? (camRot(1), true) : camKeyMove(k === "d" ? 1 : k === "a" ? -1 : 0, k === "w" ? 1 : k === "s" ? -1 : 0);
  if (done) { e.preventDefault(); e.stopPropagation(); }
}, true);

/* 화면 보고 점검: 멈춘 것이 없어도 AI가 지금 화면에서 삐뚤게 고정된 아이템 · 짝이 안 맞는 조립을 찾는다 */
document.addEventListener("click", (e) => {
  if (!e.target.closest("[data-qalook]") || !QA.on || QA.fix.state === "asking") return;
  QA.click = QA.click || { u: 0.5, v: 0.5 };
  qaFixAsk("지금 Factory IO 화면(첨부 그림)을 보고 점검하라: 삐뚤게(돌아가거나 반쯤 걸쳐) 고정·집힌 아이템, 짝이 안 맞는 조립(뚜껑·몸통, 부품·팔레트가 서로 어긋나거나 하나만 온 것), 쌓여서 서로 미는 아이템이 있는가. "
    + "있으면 그 원인을 설계·장면 설정에서 고치고, 없으면 ops를 비우고 '이상 없음'이라고만 답하라(지어내지 말 것).", "화면 보고 점검 · 삐뚤게 고정 / 짝 안 맞음");
});
/* 피드백 대기(사용자: "이렇게 피드백 적어 놓고 enter 쳐 놓으면 대기 상태로 올라가서 AI가 원인 탐색할 때 알아서 참고해서 수정"):
   AI가 찾는 중·적용하는 중에 적은 글은 버리지 않고 QA.notes에 쌓아 입력칸 위에 보인다(×로 뺀다). 다음에 AI에게 물을 때(qaFixAsk) 모두 같이 간다.
   AI가 한가해졌는데 대기 글이 남아 있으면 그것으로 바로 묻는다(자동 수정이 꺼져 있어도 — 사용자가 직접 적은 것이므로). */
QA.notes = [];
(function () {
  const el = document.createElement("div"); el.id = "qaNotes"; el.className = "qa-notes"; el.hidden = true;
  $("#tutorInput").closest(".tutor-foot").before(el);
  el.addEventListener("click", (e) => { const b = e.target.closest("[data-qanote]"); if (b) { QA.notes.splice(+b.dataset.qanote, 1); qaNotesPaint(); } });
})();
function qaNotesPaint() {
  const el = $("#qaNotes"), n = QA.notes;
  el.hidden = !n.length;
  el.innerHTML = n.length ? `<div class="qn-head">대기 중인 피드백 ${n.length}개 — AI가 다음에 고칠 때 같이 봅니다</div>` + n.map((t, i) => `<div class="qn"><span>${esc(t)}</span><button data-qanote="${i}" title="이 피드백 빼기">×</button></div>`).join("") : "";
}
function qaNoteAdd(text) {
  QA.notes.push(text.slice(0, 600)); QA.notes = QA.notes.slice(-8);
  qaNotesPaint();
  toast("피드백을 대기에 올렸습니다 — AI가 지금 하는 일을 마치면 이것을 보고 고칩니다", false, 3500);
}
function qaNotesFlush(r) {                                   // 대기 글이 있고 AI가 한가하면 그것으로 묻는다
  if (AGENT.on || AGENT.started) return;                     // 도구를 쥔 AI가 하는 중 — 끝나면 qaAgentTick이 이어서 시킨다
  if (!QA.on || !QA.notes.length || QA.busy || Tutor.busy || QA.itemAuto) return;
  const f = QA.fix, free = ["idle", "applied", "error"].includes(f.state) || (f.state === "ready" && !f.plan?.can_apply);
  if (!free || Date.now() - (QA.autoAt || 0) < 4000) return;
  const stuck = (r?.items || []).filter((x) => x.stuck && !x.done).sort((a, b) => b.secs - a.secs)[0];
  if (QA.item != null) { qaItemSend("", false); return; }
  if (stuck) { qaPickItem(stuck.id).then(() => { if (QA.item === stuck.id) qaItemSend("", false); }); return; }
  const x = qaTargetZone(r), stalls = (r?.lines || []).filter(qaStalled);
  if (x) { qaFixAsk(qaTargetProblem(x, ""), (x.z.part != null ? `설비 ${x.z.name}` : `${x.l.name} · ${x.z.name} 구역`)); return; }
  qaFixAsk("사용자가 적어 둔 피드백을 보고 고친다(범위는 고르지 않았다 — 기록에서 그 문제와 관련된 곳을 찾을 것. 목표는 부품이 흐름대로 끝까지 가는 것)."
    + (stalls.length ? "\n지금 멈춰 있는 줄:\n" + stalls.map(qaProblem).join("\n") : ""), "피드백");
}
function qaItemsPaint(r) {                                   // 0.7초마다: 배치도에 점 + 짚은 아이템이 사라졌으면 풀기
  const items = r?.items || [];
  qaNotesFlush(r);
  qaPhasePaint(r);
  qaItemListPaint(items);
  if (r?.run && r?.m0 && !r.agent_hold) qaItemAuto(items);     // 밖의 AI가 조작 중이면 자동 고치기는 쉰다
  const cur = QA.item != null && items.find((it) => it.id === QA.item && !it.done);
  if (cur) qaFollowCam(cur);
  if (QA.item != null && !items.some((it) => it.id === QA.item && !it.done)) { if (!QA.itemGone && QA.item < 900) { QA.itemGone = true; toast(`아이템 #${QA.item}이 끝 지점에 닿았습니다`, false, 4000); }   /* 900번대 = 순서 회로에서 만든 표시 — 추적된 아이템이 생기면 조용히 바뀐다 */ QA.item = null; FVMAP.setFocus([]); }
  FVMAP.setItems(QA.on ? items : [], QA.item);
}
async function qaPickItem(id) {
  QA.item = id; QA.itemGone = false; QA.target = null; QA.queue = []; QA.html = {};
  const r = await api("qa_item", id);
  if (!r?.ok) { QA.item = null; qaPaint(); return; }
  QA.itemInfo = r;
  FVMAP.setFocus(r.parts.slice(0, 2), ["지난 센서", "다음 센서"]);
  if (FVMAP.L && r.parts.length) { FVMAP.select(r.parts[r.parts.length > 1 ? 1 : 0], true); FVMAP.clear(); }
  FVMAP.setItems(QA.st?.items || [], QA.item);
  qaFollowCam(r.item, true);                                 // 누르는 즉시 그 아이템이 보이는 카메라로
  qaPaint(); $("#tutorInput").focus();
}
function qaItemClear() { QA.item = null; QA.itemInfo = null; QA.click = null; QA.html = {}; FVMAP.setFocus([]); FVMAP.setItems(QA.st?.items || [], null); qaPaint(); }
function qaItemName(x) { return x ? `${esc((x.name || "").split(" | ").pop() || x.dev)} <span class="qa2-sub">${esc(x.dev)}</span>` : "?"; }
function qaItemCard(r, box) {                                // '지금 할 일' 자리의 카드 — 짚은 아이템이 먼저, 없으면 멈춘 아이템 목록
  const items = (r.items || []).filter((it) => !it.done), it = items.find((x) => x.id === QA.item);
  if (it) {
    const hist = it.hist.map((h) => `<span class="it-h">${qaItemName(h)} <i>${Math.round(h.ago)}초 전</i></span>`).join(`<span class="it-arrow">→</span>`);
    return box(it.stuck ? "bad" : "todo", "●", `${esc(it.label || ("아이템 #" + it.id + " — " + it.line_name))}${it.stuck ? " · 멈춤" : ""}`,
      `<div class="qa2-sub">${it.next ? `${qaItemName(it.at)}를 지난 뒤 <b>${Math.round(it.secs)}초째</b> ${qaItemName(it.next)}에 닿지 못했습니다${it.typical ? ` (이 구간은 보통 ${it.typical}초)` : ""}` : "이 줄의 마지막 센서까지 왔습니다"}</div>`
      + `<div class="it-hist">${hist || "지나온 기록이 없습니다"}</div>`
      + `<div class="qa2-sub">센서 기록으로 추정한 위치입니다. 무엇이 잘못됐는지 아래 칸에 적어도 되고(Enter), 적지 않아도 됩니다.</div>`
      + `<label class="it-follow" title="아이템이 있는 구역의 저장 카메라 가운데 '위에서' 보는 것으로 Factory IO 화면을 바꿉니다 — 구역이 바뀔 때 넘어갑니다. 구역 카메라가 없으면 가장 가까운 저장 카메라로."><input type="checkbox" data-qafollow ${qaFollowOn() ? "checked" : ""}> 카메라가 이 아이템을 위에서 따라가기${qaFollowHint()}</label>`
      + `<div class="qa2-acts"><button class="btn primary" data-qaitemfix>이 아이템의 문제를 AI에게 고치게</button><button class="btn small" data-qaitemclear>선택 해제</button></div>`);
  }
  const stuck = items.filter((x) => x.stuck);
  if (!stuck.length || QA.target) return "";
  return box("bad", "●", `멈춘 아이템 ${stuck.length}개`, `<div class="qa2-sub">배치도의 빨간 점입니다. 하나를 누르면 그 아이템이 왜 멈췄는지 AI에게 고치게 할 수 있습니다. Factory IO 화면에서 그 아이템을 바로 눌러도 됩니다.</div>`
    + `<div class="it-list">${stuck.slice(0, 6).map((x) => `<button class="it-pick" data-qaitem="${x.id}"><b>#${x.id}</b> ${esc(x.line_name)} · ${esc((x.at.name || "").split(" | ").pop() || x.at.dev)} → ${esc(((x.next || {}).name || "").split(" | ").pop() || (x.next || {}).dev || "")} · ${Math.round(x.secs)}초째</button>`).join("")}</div>`);
}
async function qaItemSend(note, auto) {                      // 짚은 아이템의 문제를 AI에게 — 아이템 이력은 지금 것으로 다시 받는다 (auto = 멈춰서 앱이 스스로 보냄)
  if (QA.item == null || QA.fix.state === "asking") { QA.itemAuto = false; return false; }
  const r = await api("qa_item", QA.item);
  if (!r?.ok) { QA.itemAuto = false; qaItemClear(); return true; }
  QA.itemKey = qaItemKey(r.item); QA.itemAuto = !!auto;
  if (!QA.click && qaFollowOn() && camIsTop(FVMAP.L?.cameras?.[MAPVIEW.cam])) QA.click = { u: 0.5, v: 0.5 };   // 위 카메라가 이 아이템을 따라가는 중 → 화면 가운데를 크게 자른 그림도(삐뚤게 고정·짝 안 맞음을 보게)
  const tries = qaItemTriesText(QA.itemKey);
  qaFixAsk(r.text + (QA.click ? "\n(사용자가 Factory IO 화면에서 이 아이템을 직접 눌렀다 — 둘째 그림이 누른 자리 주변이다.)" : "")
    + (note ? `\n사용자가 본 것: ${note}` : auto ? "\n앱이 이 아이템이 멈춘 것을 알아채고 스스로 묻는다(사용자는 아직 아무 말도 하지 않았다)." : "\n사용자는 이 아이템이 여기서 멈춰 있다고 짚었다.") + tries,
    (auto ? "자동 · " : "") + r.shown + (note ? ` · 본 것: ${note}` : ""));
  return true;
}
function qaFollowHint() {                                    // 위에서 보는 구역 카메라가 없으면 그 사실을
  const L = FVMAP.L; if (!L) return "";
  if (!(L.cameras || []).some((c) => camIsTop(c) || camVar(c.name)?.v === "t")) return ` <span class="qa2-sub">— 위에서 보는 카메라가 아직 없습니다 <button class="sp-mini" data-qatopmake>설비마다 위 카메라 만들기</button></span>`;
  return "";
}
$("#qaBoard").addEventListener("change", (e) => { const c = e.target.closest("[data-qafollow]"); if (c) { lsSet("gx_item_follow", c.checked ? "1" : "0"); QA.html = {}; } });
$("#qaBoard").addEventListener("click", (e) => {
  const p = e.target.closest("[data-qaitem]");
  if (p) { qaPickItem(+p.dataset.qaitem); return; }
  if (e.target.closest("[data-qaitemfix]")) { const input = $("#tutorInput"), note = input.value.trim(); input.value = ""; syncClear(input); qaItemSend(note); return; }
  if (e.target.closest("[data-qatopmake]")) { e.preventDefault(); camTopMake(FVMAP.L?.path); return; }
  if (e.target.closest("[data-qaitemclear]")) qaItemClear();
});

/* Factory IO 화면을 누름(끌지 않고) → 그 자리의 아이템 */
async function qaVideoClick(e, img) {
  if (!QA.on || img.id !== "fvImg") return;
  const b = img.getBoundingClientRect(), nw = img.naturalWidth || b.width, nh = img.naturalHeight || b.height;
  const s = Math.min(b.width / nw, b.height / nh), w = nw * s, h = nh * s, x0 = b.left + (b.width - w) / 2, y0 = b.top + (b.height - h) / 2;   // object-fit: contain 안의 그림 자리
  const u = (e.clientX - x0) / w, v = (e.clientY - y0) / h;
  if (u < 0 || u > 1 || v < 0 || v > 1) return;
  const mark = document.createElement("div"); mark.className = "it-click"; mark.style.left = e.clientX + "px"; mark.style.top = e.clientY + "px"; document.body.appendChild(mark); setTimeout(() => mark.remove(), 900);
  const r = await api("qa_click", u, v, MAPVIEW.cam, nw / nh);
  if (!r?.ok) { if (r?.error) toast(r.error, true, 6000); return; }
  QA.click = { u, v };
  if (r.item != null) { await qaPickItem(r.item); QA.click = { u, v }; toast(`아이템 #${r.item}을 짚었습니다 — 다른 것이면 배치도에서 주황 점을 누르세요`, false, 4000); }
  else if (r.part != null) { fvPart(r.part); qaPickPart(r.part, e); toast("그 자리 근처에서 추적 중인 아이템을 찾지 못해 가장 가까운 설비를 골랐습니다 — 아이템은 배치도의 주황 점으로도 고를 수 있습니다", false, 6000); }
}
