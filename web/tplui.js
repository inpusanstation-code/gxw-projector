/* 설비 설정 창의 [공정 템플릿] 탭(templates.py — 사용자: "유저가 지정한 개수에 맞는 템플릿을 앱이 앱 내에서 학습", "같은 라인에서 입고와 출고가 동시에 … 템플릿 형식을 만들고 발전시켜 나가는").
   ① 템플릿 목록 — 카드마다: 이름 · 판 · 기준 설비 · 설비 · 줄 · 공유 가드 · 입힌 횟수 · [입힐 곳 보기](개수 → 이 장면에서 맞는 설비마다 묶어 보기: 이미 씀 · 못 찾은 설비와 예상 자리)
   ② 줄에서 배우기 — 설계의 줄을 골라 새 템플릿 / 있던 템플릿의 새 판
   ③ 입힌 곳 — 입힌 뒤 고쳐졌는지 · 끝까지 간 횟수 → [템플릿에 반영](그 줄들로 새 판)
   적용(입히기)은 탭 아래 [적용] 하나 — 고른 설비들에. Api.template_list / template_plan / template_apply / template_learn. */
const TPL = { info: null, plan: null, open: null };
/* 글은 사람 말로(사용자: "좀 인간이 알아먹는 언어로 써놔라 대체 뭘 하는 곳인지 알 수가 없다. uiux도 산만하지 않게"):
   템플릿 → 저장한 공정 · 배우기 → 저장하기 · 입히기 → 복사하기 · 공유 가드 → 같은 설비를 번갈아 씀 · 판(v2) → 2번째로 고쳐 저장 · 자리 숫자·레지스터는 [자세히] 안.
   화면은 세 덩이: ① 저장한 공정(카드 — 한 줄 요약 + [복사할 곳 찾기], 나머지는 접음) ② 복사해 쓴 곳 ③ 새로 저장하기(접어 둠 — 저장한 것이 없을 때만 펼침). */
const tplKind = (t) => `${t.anchor.prefab === "StackerCrane" ? "스태커 크레인" : t.anchor.prefab === "Turntable" ? "턴테이블" : t.anchor.prefab === "MachiningCenter" ? "가공기" : t.anchor.prefab} 1대`;
async function tplRender() {
  const pane = $('#sortDlg [data-eqpane="tpl"]'); if (!pane) return;
  const r = await api("template_list"); TPL.info = r?.ok ? r : null;
  if (!TPL.info) { pane.innerHTML = `<div class="eq-sub">${esc(r?.error || "저장한 공정을 읽지 못했습니다")}</div>`; return; }
  const T = TPL.info.templates, L = TPL.info.lines, I = TPL.info.instances;
  pane.innerHTML = `<div class="tpl-intro"><b>잘 도는 공정을 저장해 두었다가, 같은 종류의 다른 설비에 그대로 복사해 쓰는 곳입니다.</b>`
    + `<div class="tpl-how"><span><em>1</em> 잘 도는 공정을 저장</span><i>→</i><span><em>2</em> 같은 종류의 설비를 찾아 복사</span><i>→</i><span><em>3</em> 고쳐서 더 잘 돌면 저장한 것도 새로 고침</span></div>`
    + `<small>예: 크레인 1번의 입고·출고가 잘 돌면 저장해 두고, 크레인 2번·3번에 복사합니다. 설비가 돌려 놓였거나 좌우가 뒤집혀 있어도 알아서 맞춥니다.</small></div>`
    + `<h4 class="tpl-h">저장한 공정 <small>${T.length}개</small></h4>`
    + (T.length ? T.map(tplCardHTML).join("") : `<div class="eq-sub">아직 저장한 공정이 없습니다 — 아래 [새로 저장하기]에서 잘 도는 공정을 골라 저장하세요.</div>`)
    + (I.length ? `<h4 class="tpl-h">복사해 쓴 곳 <small>${I.length}곳</small></h4>` + I.map((it) => `<div class="tpl-inst"><b>${esc(it.name)}</b> <small>'${esc(it.template)}'에서 복사</small>`
      + `<span class="grow"></span>${it.changed ? `<span class="tpl-chg">복사한 뒤 고쳤음</span>` : ""}<small>끝까지 간 횟수 ${it.done}</small>`
      + (it.suggest ? `<button class="btn small primary" data-tplfold="${esc(it.template)}" data-lines="${(it.lines || []).join(",")}" title="여기서 고친 내용이 잘 돌고 있습니다 — 저장한 공정을 이 내용으로 새로 고칩니다(다음에 복사하는 곳은 고친 내용으로 시작)">고친 내용을 저장한 공정에 반영</button>` : "") + `</div>`).join("") : "")
    + `<details class="tpl-new" ${T.length ? "" : "open"}><summary>＋ 새로 저장하기 <small>잘 도는 공정을 골라 저장합니다</small></summary><div class="tpl-learn">`
    + `<div class="tpl-lab">① 저장할 공정을 고르세요 <small>함께 움직이는 것은 같이 고릅니다(예: 입고 + 출고)</small></div>`
    + `<div class="tpl-lines">${L.map((l) => `<label><input type="checkbox" data-tplq="${l.q}"> ${esc(l.name)} <small>${l.steps}단계</small></label>`).join("") || `<span class="eq-sub">설계에 따로 도는 공정(병렬 줄)이 없습니다</span>`}</div>`
    + `<div class="tpl-lab">② 이름을 붙이고 저장</div>`
    + `<div class="tpl-row"><input data-tplname placeholder="이름 (예: 창고 입고·출고)"><select data-tplupd title="새로 저장할지, 이미 저장한 공정을 이 내용으로 바꿀지"><option value="">새로 저장</option>${T.map((t) => `<option value="${esc(t.id)}">'${esc(t.name)}'을(를) 이 내용으로 바꿔 저장</option>`).join("")}</select>`
    + `<button class="btn small primary" data-tpllearn>저장</button></div></div></details>`
    + `<div class="stk-foot"><span class="eq-sub" data-tplsel>저장한 공정에서 [복사할 곳 찾기]를 누르고, 복사할 곳을 고르세요</span><span class="grow"></span><button class="btn primary" data-tplapply disabled>복사하기</button></div>`;
  if (TPL.open) tplPlan(TPL.open, TPL.count);
}
function tplCardHTML(t) {
  const eq = t.equipment.map((e) => `<div>${esc(e.name)} <small>${e.id === "E0" ? "기준이 되는 설비" : `기준에서 앞으로 ${e.rel[0]} m · 옆으로 ${e.rel[1]} m`}</small></div>`).join("");
  const sum = [`${tplKind(t)} 기준`, `공정 ${t.lines.length}개`, `설비 ${t.equipment.length}대`, t.applied ? `복사해 쓴 곳 ${t.applied}` : "아직 복사해 쓴 곳 없음", t.version > 1 ? `${t.version}번째로 고쳐 저장` : ""].filter(Boolean).join(" · ");
  return `<section class="tpl-card${TPL.open === t.id ? " open" : ""}" data-tpl="${esc(t.id)}"><header><div class="tpl-tt"><b>${esc(t.name)}</b><small>${esc(sum)}</small></div>`
    + `<span class="grow"></span><label class="tpl-cnt" title="몇 곳에 복사할지 — 비워 두면 맞는 곳을 모두 찾습니다">몇 곳<input type="number" min="1" max="20" data-tplcount value="${TPL.open === t.id ? TPL.count || "" : ""}" placeholder="모두"></label><button class="btn small primary" data-tplplan>복사할 곳 찾기</button></header>`
    + `<details class="tpl-more"><summary>무엇이 들어 있나</summary><div class="tpl-body"><div><div class="tpl-lab">공정</div>${t.lines.map((l) => `<div>${esc(l.name || "")} <small>${l.steps}단계</small></div>`).join("")}`
    + (t.shared.length ? `<div class="tpl-shared">같은 설비를 번갈아 씁니다 — 한쪽이 쉬는 동안에만 다른 쪽이 시작해 서로 부딪히지 않습니다</div>` : "")
    + (t.stacker ? `<div class="tpl-shared">창고 칸(어느 칸에 넣고 뺄지) 설정도 같이 복사됩니다</div>` : "")
    + (t.external.length ? `<div class="tpl-warn" title="${esc(t.external.join(", "))}">다른 공정과 차례를 맞추는 부분은 복사되지 않습니다 — 복사한 뒤 AI에게 맞춰 달라고 하세요</div>` : "") + `</div>`
    + `<div><div class="tpl-lab">쓰는 설비 ${t.equipment.length}대</div><div class="tpl-eq">${eq}</div></div></div></details><div class="tpl-plan" data-tplplanbox></div></section>`;
}
async function tplPlan(id, count) {
  const card = $(`#sortDlg .tpl-card[data-tpl="${CSS.escape(id)}"]`); if (!card) return;
  const box = $("[data-tplplanbox]", card); box.innerHTML = `<span class="spin"></span> 이 공장에서 같은 종류의 설비를 찾는 중…`;
  const r = await api("template_plan", id, count || null, null); TPL.plan = r?.ok ? r : null;
  if (!TPL.plan) { box.innerHTML = `<div class="tpl-warn">${esc(r?.error || "찾지 못했습니다")}</div>`; return; }
  const pick = new Set(TPL.plan.pick), A = TPL.plan.anchors, ok = A.filter((a) => !a.busy && !a.missing.length).length;
  box.innerHTML = `<div class="tpl-lab">복사할 수 있는 곳 ${ok}곳${A.length > ok ? ` <small>· 지금은 안 되는 곳 ${A.length - ok}곳</small>` : ""}</div>`
    + (TPL.plan.note ? `<div class="tpl-warn">${esc(TPL.plan.note)}</div>` : "")
    + A.map((a) => `<label class="tpl-anc${a.busy || a.missing.length ? " no" : ""}"><input type="checkbox" data-tplanc="${a.part}" ${pick.has(a.part) && !a.busy && !a.missing.length ? "checked" : ""} ${a.busy || a.missing.length ? "disabled" : ""}>`
      + `<b>${esc(a.name)}</b>` + (a.busy ? ` <span class="tpl-chg">이미 다른 공정이 쓰는 설비</span>` : a.missing.length ? ` <span class="tpl-chg">설비가 모자람</span>` : ` <small>필요한 설비 ${a.bound}대를 모두 찾음${a.side < 0 ? " · 좌우가 뒤집힌 배치(알아서 맞춤)" : ""}</small>`)
      + (a.missing.length ? `<div class="tpl-miss">${a.missing.map((m) => `빠진 설비: ${esc(m.name)}${m.at ? ` <small>— (${m.at[0]}, ${m.at[1]}) 쯤에 있어야 합니다</small>` : ""}${m.why ? ` <small>(${esc(m.why)})</small>` : ""}`).join("<br>")}</div>` : "") + `</label>`).join("")
    + (A.length > ok ? `<div class="eq-sub">이미 다른 공정이 쓰는 설비에는 복사하지 않습니다. 빠진 설비는 그 자리에 놓으면(AI에게 시키거나 Factory IO에서) 다시 찾아볼 수 있습니다.</div>` : "");
  tplSelPaint();
}
function tplSelPaint() {
  const sel = $$("#sortDlg [data-tplanc]:checked"), b = $("#sortDlg [data-tplapply]"), n = $("#sortDlg [data-tplsel]"); if (!b) return;
  b.disabled = !sel.length || !TPL.open; b.textContent = sel.length ? `${sel.length}곳에 복사하기` : "복사하기";
  if (n) n.textContent = sel.length ? `'${TPL.info.templates.find((t) => t.id === TPL.open)?.name}'을(를) ${sel.length}곳에 복사합니다 — 그 설비들이 같은 방식으로 움직이게 래더를 다시 만듭니다([되돌리기] 가능)` : "저장한 공정에서 [복사할 곳 찾기]를 누르고, 복사할 곳을 고르세요";
}
document.addEventListener("click", async (e) => {
  if (!e.target.closest('#sortDlg [data-eqpane="tpl"]')) return;
  const card = e.target.closest(".tpl-card");
  if (e.target.closest("[data-tplplan]") && card) { TPL.open = card.dataset.tpl; TPL.count = +$("[data-tplcount]", card).value || null; $$("#sortDlg .tpl-card").forEach((c) => c.classList.toggle("open", c === card)); tplPlan(TPL.open, TPL.count); return; }
  if (e.target.closest("[data-tplapply]")) {
    const ids = $$("#sortDlg [data-tplanc]:checked").map((x) => +x.dataset.tplanc); if (!ids.length) return;
    const b = e.target.closest("[data-tplapply]"); b.disabled = true; b.textContent = "복사하는 중…";
    const r = await api("template_apply", TPL.open, ids);
    if (r?.ok) { toast(`${r.applied.length}곳에 복사했습니다 — ${r.applied.map((a) => a.name).join(", ")}${r.skipped?.length ? ` · 건너뛴 곳 ${r.skipped.length}` : ""}. 처음부터 돌려 확인해 보세요`, false, 7000); if (typeof fixRefresh === "function") await fixRefresh(); if ($("#fixUndo")) $("#fixUndo").disabled = false; }
    else alert((r?.error || "복사하지 못했습니다") + (r?.skipped?.length ? "\n" + r.skipped.map((s) => `${s.part}: ${s.why}`).join("\n") : ""));
    tplRender(); return;
  }
  if (e.target.closest("[data-tpllearn]")) {
    const qs = $$("#sortDlg [data-tplq]:checked").map((x) => +x.dataset.tplq), name = $("#sortDlg [data-tplname]").value.trim(), upd = $("#sortDlg [data-tplupd]").value;
    if (!qs.length) { toast("저장할 공정을 고르세요", true, 3000); return; }
    const r = await api("template_learn", qs, name, "", upd);
    if (r?.ok) { toast(`'${r.template.name}'을(를) 저장했습니다 — 공정 ${r.template.lines.length}개 · 설비 ${r.template.equipment.length}대. 이제 [복사할 곳 찾기]로 다른 설비에 복사할 수 있습니다`, false, 7000); TPL.open = r.template.id; }
    tplRender(); return;
  }
  const fold = e.target.closest("[data-tplfold]");
  if (fold) {
    const r = await api("template_learn", fold.dataset.lines.split(",").map(Number), "", "", fold.dataset.tplfold);
    if (r?.ok) toast(`'${r.template.name}'을(를) 고친 내용으로 새로 저장했습니다 — 다음에 복사하는 곳은 고친 내용으로 시작합니다`, false, 7000);
    tplRender();
  }
});
document.addEventListener("change", (e) => { if (e.target.closest("[data-tplanc]")) tplSelPaint(); });
