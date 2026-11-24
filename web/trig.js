/* 설비 설정 창의 첫 탭 '움직이는 조건' + 투입 속도 맞추기.
   (사용자: "어떤 센서나 어떤 스위치, 어떤 트리거에 의해 움직일지 자동적으로 판단해서 공장을 돌아가게 만드는 게 기본이고, 유저에게도 어떤 트리거나 분류 기준으로
    해당 설비가 움직이고 있는지 직관적으로 알게 해 주고, 유저가 수정할 수도 있게", "컨베이어 위에 여러 아이템이 뭉쳐 있지 않는 타이밍을 알아서 찾아서 emitter의 배출 주기를 알아서")
   설비마다 카드: 출력마다 '무엇이 켜고 → 무엇이 끄는가'(Api.trigger_info — triggers.py가 설계에서 뽑는다). 조건 옆 ✎ = 그 자리에서 센서·시간을 바꿔 적용(Api.trigger_set → 래더 다시).
   설계가 안 쓰는 설비 = [자동으로 정하기](Api.trigger_auto — 곁의 센서로 기본 루틴) · 못 잡으면 도구를 쥔 AI에게(qaAgentAsk).
   맨 위 = 투입 속도(Api.pace_info / pace_apply — pace.py): 가장 느린 구간에 원료 Emitter의 간격을 맞춘다. QA 중에는 qaPaceAuto가 잰 값으로 스스로 맞춘다(한 번, 끌 수 있다). */
const TRG = { info: null, only: false, q: "", edit: null, pace: null };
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
function trgCardHTML(r) {
  const outs = r.outs.map((o) => `<div class="tg-out"><div class="tg-oh"><i class="tg-dot" data-trgval="${esc(o.dev)}"></i><b>${esc(o.name)}</b><small>${esc(o.dev)}</small></div>`
    + (o.ways.length ? o.ways.map((w) => trgWayHTML(w, r)).join("") : `<div class="tg-way"><span class="tg-none">설계가 이 출력을 켜지 않습니다 — 움직이지 않는 설비</span></div>`) + `</div>`).join("");
  return `<div class="so-card tg-card${r.unused ? " tg-unused" : ""}" data-trgcard="${r.part}"><div class="so-h"><b>${esc(r.name)}</b>${r.kind ? `<span class="so-kind">${esc(r.kind)}</span>` : ""}<small>${esc(r.prefab)}</small><span class="grow"></span>`
    + (r.unused ? (r.can_auto ? `<button class="btn small" data-trgauto="${r.part}">곁의 센서로 자동으로 정하기</button>` : "") + `<button class="btn small" data-trgai="${r.part}">AI에게 정하게</button>` : "")
    + `<button class="pane-btn" data-eqgo="${r.part}">위치 보기</button></div>${outs}</div>`;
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
  if (!keep || !TRG.info) {
    pane.innerHTML = `<p class="eq-sub">읽는 중…</p>`;
    const [r, p] = await Promise.all([api("trigger_info"), api("pace_info")]);
    TRG.info = r; TRG.pace = p;
  }
  const r = TRG.info;
  if (!r?.ok) { pane.innerHTML = `<p class="eq-sub">${esc(r?.error || "읽지 못했습니다")}</p>`; return; }
  const q = TRG.q.trim().toLowerCase();
  const rows = r.rows.filter((x) => (!TRG.only || x.unused) && (!q || (x.name + " " + x.prefab + " " + x.kind + " " + x.outs.map((o) => o.dev + " " + o.name).join(" ")).toLowerCase().includes(q)));
  pane.innerHTML = paceHTML(TRG.pace)
    + `<p class="wh-desc">설비마다 <b>무엇이 켜고 무엇이 끄는지</b>입니다. 조건 옆 ✎로 센서나 시간을 바꾸면 래더를 다시 만들어 넣습니다(해설 창의 [되돌리기]로 취소).${r.has_design ? "" : " <b>이 프로젝트에는 공정 설계가 없어 조건을 보여 줄 수 없습니다.</b>"}</p>`
    + `<div class="eq-acts tg-bar"><input type="search" class="tg-q" data-trgq placeholder="설비 · 장치 찾기" value="${esc(TRG.q)}">`
    + `<label class="tg-chk"><input type="checkbox" data-trgonly ${TRG.only ? "checked" : ""}> 움직이지 않는 설비만 (${r.unused})</label><span class="grow"></span>`
    + (r.unused ? `<button class="btn small primary" data-trgauto="all">움직이지 않는 설비 ${r.unused}대 자동으로 정하기</button>` : `<span class="eq-sub">모든 설비에 움직이는 조건이 있습니다</span>`) + `</div>`
    + `<div class="so-list">` + (rows.map(trgCardHTML).join("") || `<p class="so-sub">맞는 설비가 없습니다.</p>`) + `</div>`;
  trgVals(r.values);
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
async function paceGo(val, quiet) {
  const r = await api("pace_apply", val || null);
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
  try { await paceGo(null, true); } finally { QA.paceBusy = false; }
}
document.addEventListener("click", async (e) => {
  if (!e.target.closest("#sortDlg")) return;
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
document.addEventListener("change", (e) => {
  if (!e.target.closest("#sortDlg")) return;
  if (e.target.matches("[data-trgonly]")) { TRG.only = e.target.checked; eqTrigRender(true); }
  else if (e.target.matches("[data-paceauto]")) lsSet("gx_pace_auto", e.target.checked ? "1" : "0");
  else if (e.target.matches('[data-tgf="type"]')) trgEditSync(e.target.closest(".tg-edit"));
});
document.addEventListener("input", (e) => {
  if (!e.target.matches?.("#sortDlg [data-trgq]")) return;
  TRG.q = e.target.value; clearTimeout(TRG.t);
  TRG.t = setTimeout(async () => { await eqTrigRender(true); const i = $("#sortDlg [data-trgq]"); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }, 250);
});
