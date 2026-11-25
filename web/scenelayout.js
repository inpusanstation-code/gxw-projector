/* 'Factory IO 장면에서 래더 만들기' 창(#sceneDlg)의 오른쪽을 흐름 위주로 다시 놓는다.
   (사용자: "레더 생성 단계도 좀 직관적으로 버튼 정리 좀 하고, 흐름 위주로 레더를 생성·조정할 수 있도록 메뉴를 정리해줘")
   켤 때 한 번 요소를 옮긴다 — id·처리기는 그대로라 app.js는 그대로 돈다(qacompose.js와 같은 방식):
   맨 위 = 장면 파일 + 걸음 띠(① 흐름 잡기 → ② 흐름 고치기 → ③ 래더 만들기 → ④ 열고 QA, 지금 걸음을 칠함 · 누르면 그 자리로)
   탭 = 흐름(자동으로 잡기 · 앱이 잡은 흐름 · 말로 고치기 · AI에게 덧붙일 말) / 단계(줄마다 단계 카드) / 분기·옮기는 설비 / 입출력 / 만든 래더(만들면 저절로 이 탭)
   아래 줄 = [래더 만들기: AI로 채워서 | 설계 그대로] · [열고 QA 시작 | 열기만] · 닫기. 탭은 gx_sc_tab에 기억. */
const SCX = { tab: lsGet("gx_sc_tab") || "flow" };
const SCX_TABS = [["flow", "흐름"], ["steps", "단계"], ["branch", "분기·옮기는 설비"], ["io", "입출력"], ["result", "만든 래더"]];
(function scxInit() {
  const dlg = $("#sceneDlg"), side = dlg && $(".sc-side", dlg); if (!side || side.dataset.scx) return;
  side.dataset.scx = "1";
  const fileForm = side.querySelector(":scope > .form"), ioBox = side.querySelector(":scope > details.sc-box"), specBox = $("#scSpecBox");
  const autoRow = specBox && specBox.querySelector(":scope > .sc-auto"), fix = specBox && specBox.querySelector(":scope > .sc-fix");
  const goalLbl = $("#scGoal")?.closest("label"), note = side.querySelector(":scope > p.note");
  const head = document.createElement("div"); head.className = "scx-head";
  if (fileForm) head.append(fileForm);
  head.insertAdjacentHTML("beforeend", `<ol class="scx-steps">${[["flow", "흐름 잡기"], ["fix", "흐름 고치기"], ["make", "래더 만들기"], ["qa", "열고 QA"]].map(([k, t], i) => `<li data-scxstep="${k}"><b>${i + 1}</b>${t}</li>`).join("")}</ol>`
    + `<nav class="scx-tabs">${SCX_TABS.map(([k, t]) => `<button type="button" data-scxtab="${k}">${t}<small data-scxn="${k}"></small></button>`).join("")}</nav>`);
  const pane = (k) => { const d = document.createElement("div"); d.className = "scx-pane"; d.dataset.scxpane = k; return d; };
  const flow = pane("flow"), steps = pane("steps"), branch = pane("branch"), io = pane("io"), result = pane("result");
  // 흐름: 자동으로 잡기 → 앱이 잡은 흐름 → 말로 고치기 → AI에게 덧붙일 말(접음) → 이 창 설명(접음)
  if (autoRow) { autoRow.classList.add("scx-auto"); flow.append(autoRow); }
  flow.append($("#scAutoWhy"));
  if ($("#scCont")) flow.append($("#scCont"));                // 끊김 점검(이유 없이 서는 곳) — 말로 고치기 바로 위
  if (fix) { fix.classList.add("scx-fix"); flow.append(fix); }
  flow.append($("#scFixOut"));
  if (goalLbl) {
    const d = document.createElement("details"); d.className = "scx-more";
    d.innerHTML = `<summary>AI로 만들 때 덧붙일 말 <small>— 선택. 분류 기준·경고등처럼 흐름에 안 보이는 것</small></summary>`;
    goalLbl.firstChild && goalLbl.firstChild.nodeType === 3 && (goalLbl.firstChild.textContent = "");
    d.append(goalLbl); flow.append(d);
  }
  if (note) { const d = document.createElement("details"); d.className = "scx-more"; d.innerHTML = `<summary>이 창은 무엇을 하나요</summary>`; d.append(note); flow.append(d); }
  // 단계 · 분기 · 입출력 · 만든 래더
  steps.insertAdjacentHTML("beforeend", `<p class="scx-tip">줄(본 흐름 · 병렬 줄)마다 단계가 차례로 돕니다 — 단계마다 <b>켤 설비</b>와 <b>다음 단계로 넘어가는 때</b>. 흐름을 말로 고치면 여기가 바뀝니다.</p>`);
  steps.append($("#scSpec"));
  branch.insertAdjacentHTML("beforeend", `<p class="scx-tip">흐름에서 갈라지는 곳과 부품을 옮기는 설비(푸셔·집게·분류기·멈춤)입니다. 앱이 못 찾은 분기는 배치도에서 그 컨베이어를 우클릭 → [여기서 갈라지는 분기로 넣기].</p>`);
  branch.append($("#scBranches"));
  if (ioBox) { ioBox.open = true; ioBox.classList.add("scx-io"); io.append(ioBox); }
  result.append($("#scResult"));
  if (specBox) specBox.remove();
  side.querySelectorAll(":scope > .form").forEach((f) => { if (!f.children.length) f.remove(); });
  side.prepend(head);
  side.append(flow, steps, branch, io, result);
  // 아래 줄: 단계 표시와 묶음
  const foot = $(".dlg-foot", dlg), rule = $("#scRule"), make = $("#scMake"), qa = $("#scOpenQa"), open = $("#scOpen");
  if (foot && rule && make) {
    make.textContent = "AI로 채워서 만들기"; rule.textContent = "설계 그대로 만들기";

    const g1 = document.createElement("span"); g1.className = "scx-grp"; g1.innerHTML = `<b class="scx-gl">③ 래더 만들기</b>`; g1.append(make, rule);
    const g2 = document.createElement("span"); g2.className = "scx-grp"; g2.innerHTML = `<b class="scx-gl">④</b>`; if (qa) g2.append(qa); if (open) { open.textContent = "열기만"; g2.append(open); }
    const grow = $(".grow", foot); (grow ? grow.after(g1) : foot.append(g1)); g1.after(g2);
  }
  scxShow(SCX.tab);
  // 만든 래더 칸이 보이게 되면(만들기 끝 · 이어서 열 프로젝트가 있음) 그 탭으로
  const res = $("#scResult");
  new MutationObserver(() => { if (!res.hidden && res.innerHTML.trim() && res.dataset.scxSeen !== res.innerHTML.length + "") { res.dataset.scxSeen = res.innerHTML.length + ""; scxShow("result"); } scxPaint(); })
    .observe(res, { attributes: true, attributeFilter: ["hidden"], childList: true });
  setInterval(() => { if (dlg.open) scxPaint(); }, 1000);
})();
function scxShow(k) {
  if (!SCX_TABS.some(([t]) => t === k)) k = "flow";
  SCX.tab = k; lsSet("gx_sc_tab", k === "result" ? "flow" : k);
  $$("#sceneDlg [data-scxtab]").forEach((b) => b.classList.toggle("on", b.dataset.scxtab === k));
  $$("#sceneDlg [data-scxpane]").forEach((p) => (p.hidden = p.dataset.scxpane !== k));
  scxPaint();
}
function scxPaint() {                                          // 탭의 개수와 걸음 띠
  const sp = typeof SC !== "undefined" ? SC.spec : null, n = (k, v) => { const el = $(`#sceneDlg [data-scxn="${k}"]`); if (el) el.textContent = v ? ` ${v}` : ""; };
  const lines = sp?.lines?.length || 0, nsteps = (sp?.steps?.length || 0) + (sp?.lines || []).reduce((a, l) => a + (l.steps?.length || 0), 0);
  n("steps", nsteps ? `${1 + lines}줄·${nsteps}` : "");
  n("branch", (SC?.route?.branches?.length || 0) + (SC?.route?.handlers?.length || 0) || "");
  n("io", $$("#scTags .io").length || "");
  const res = $("#scResult"), made = !!(res && !res.hidden && res.innerHTML.trim() && !$(".sc-resume", res));
  $("#sceneDlg [data-scxtab='result']")?.classList.toggle("dim", !(res && !res.hidden && res.innerHTML.trim()));
  const cur = made ? "qa" : nsteps ? (SCX.fixed ? "make" : "fix") : "flow";
  const order = ["flow", "fix", "make", "qa"];
  $$("#sceneDlg [data-scxstep]").forEach((li) => { const i = order.indexOf(li.dataset.scxstep), c = order.indexOf(cur); li.classList.toggle("done", i < c); li.classList.toggle("cur", i === c); });
}
document.addEventListener("click", (e) => {
  if (!e.target.closest("#sceneDlg")) return;
  const t = e.target.closest("[data-scxtab]"); if (t) { scxShow(t.dataset.scxtab); return; }
  const s = e.target.closest("[data-scxstep]");
  if (s) {
    const k = s.dataset.scxstep;
    if (k === "flow") { scxShow("flow"); $("#scAutoBtn")?.focus(); }
    else if (k === "fix") { scxShow("flow"); $("#scFix")?.focus(); }
    else if (k === "make") { $("#scMake")?.focus(); toast("아래 [AI로 채워서 만들기](빠진 동작을 AI가 채움) 또는 [설계 그대로 만들기](AI 없이)를 누르세요", false, 4000); }
    else if (k === "qa") { scxShow("result"); $("#scOpenQa")?.focus(); }
    return;
  }
  if (e.target.closest("#scFixBtn, #scRule, #scMake")) SCX.fixed = true;     // 고치기를 한 번 했거나 만들기로 넘어감 → 걸음 띠가 다음으로
});
