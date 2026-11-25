/* 설비 설정 창 — 분류 기준 창(items.js sortOpen, #sortDlg)을 한곳으로 삼아 탭을 더한다.
   (사용자: "설비의 분류 기준을 선택할 수 있는 옵션이 너무 제한적 … factory io 설비들의 설정 옵션들을 쉽게 정리해서 유저가 설정할 수 있도록",
    "pusher의 기능은 아이템을 센서의 기준을 바탕으로 신호를 받아서 밀어내는 게 기본이니까, 그런 기본적인 세팅 루틴을 고려해서 옵션을 제공",
    "설비의 위치가 안 맞거나 할 때 자동으로 맞춰 주고")
   탭: sort = 설비별 분류 기준(items.js의 카드 + [자세히 설정] = 루틴: 조건 여럿 → 기다림 → 켤 출력 → 얼마나 → 돌아오기 — Api.equip_routine_set)
        multi = 여러 곳으로 나누기(규칙을 위에서부터, 처음 맞는 곳으로 — Api.equip_sort_set; 예전 창고 분류 창을 대신한다)
        scene = Factory IO 장면 설정(Emitter · Remover · 센서 감지 거리 — Api.part_settings_apply → Factory IO 다시 열기)
        align = 자리 맞추기(틈 · 중심 줄 어긋남 · 푸셔 같은 설비의 자리 — Api.align_plan / align_apply → Factory IO 다시 열기)
   색은 CSS 토큰만(app.css .eq-*). */
const EQ = { tab: "trig", info: null, sets: {}, plan: null, multi: null };
const EQ_TABS = [["trig", "움직이는 조건"], ["sort", "설비별 분류 · 동작"], ["multi", "여러 곳으로 나누기"], ["stk", "창고 칸"], ["tpl", "공정 복사"], ["scene", "Factory IO 설정"], ["align", "자리 맞추기"]];
const PART_KO = { BoxS: "상자 소", BoxM: "상자 중", BoxL: "상자 대", PalletizingBox: "적재 상자", RawMaterialBlue: "원료 파랑", RawMaterialGreen: "원료 초록", RawMaterialMetal: "원료 금속",
  ProductBaseBlue: "베이스 파랑", ProductBaseGreen: "베이스 초록", ProductBaseMetal: "베이스 금속", ProductLidBlue: "뚜껑 파랑", ProductLidGreen: "뚜껑 초록", ProductLidMetal: "뚜껑 금속",
  StackableBox: "쌓는 상자", Pallet: "팔레트", SquarePallet: "정사각 팔레트" };
const EQ_TEST = { bit: [["on", "켜지면"], ["off", "꺼지면"]], num: [["=", "= 같으면"], ["<>", "≠ 다르면"], ["<", "< 작으면"], ["<=", "≤ 이하"], [">", "> 크면"], [">=", "≥ 이상"], ["range", "범위 안"], ["even", "짝수"], ["odd", "홀수"]] };
const eqShort = (n) => String(n || "").split(" | ").pop();

function eqTabsHTML() {
  return `<nav class="eq-tabs">` + EQ_TABS.map(([k, t]) => `<button data-eqtab="${k}" class="${k === EQ.tab ? "on" : ""}">${t}</button>`).join("") + `</nav>`;
}
function eqPanesHTML() { return EQ_TABS.filter(([k]) => k !== "sort").map(([k]) => `<div class="eq-pane" data-eqpane="${k}" hidden></div>`).join(""); }
async function eqInfo(force) {
  if (!EQ.info || force) { const r = await api("equip_info"); EQ.info = r?.ok ? r : null; }
  return EQ.info;
}
function eqAfter() { EQ.info = null; eqShow(EQ.tab); }            // sortOpen이 창을 다시 그린 뒤
async function eqShow(tab) {
  const d = $("#sortDlg"); if (!d) return;
  EQ.tab = tab;
  $$("[data-eqtab]", d).forEach((b) => b.classList.toggle("on", b.dataset.eqtab === tab));
  $$("[data-eqpane]", d).forEach((p) => { p.hidden = p.dataset.eqpane !== tab; });
  if (tab === "trig") await eqTrigRender();                     // trig.js — 설비마다 무엇이 켜고 끄는가 · 투입 속도
  if (tab === "multi") await eqMultiRender();
  if (tab === "stk" && typeof stkRender === "function") await stkRender();       // stackerui.js — 창고 칸 번호 · 칸 표 · 구역 · 넣기/꺼내기
  if (tab === "tpl" && typeof tplRender === "function") await tplRender();       // tplui.js — 공정 템플릿: 배우기 · 입히기 · 키우기
  if (tab === "scene") await eqSceneRender();
  if (tab === "align") await eqAlignRender();
}
async function eqOpen(tab) { EQ.tab = tab || EQ.tab; await sortOpen(); }

/* ───────── 조건 한 줄(센서 · 비교 · 값) ───────── */
function eqTermHTML(t, sens, canDel) {
  const s = sens.find((x) => x.dev === t.dev) || sens[0]; if (!s) return `<span class="eq-sub">고를 센서가 없습니다</span>`;
  const kind = s.kind || "bit", tests = EQ_TEST[kind], test = tests.some(([k]) => k === t.test) ? t.test : tests[0][0];
  const noVal = kind === "bit" || test === "even" || test === "odd";
  const val = (f, v) => s.values && test !== "range" && ["=", "<>"].includes(test)
    ? `<select data-tf="${f}">${s.values.map(([n, nm]) => `<option value="${n}" ${+v === n ? "selected" : ""}>${esc(nm)} (${n})</option>`).join("")}</select>`
    : `<input type="number" data-tf="${f}" value="${esc(v ?? 0)}">`;
  return `<div class="eq-term"><select data-tf="dev" title="가까운 순">${sens.map((x) => `<option value="${esc(x.dev)}" ${x.dev === s.dev ? "selected" : ""}>${esc(eqShort(x.name) || x.dev)} · ${esc(x.dev)}${x.dist != null ? ` · ${x.dist} m` : ""}${x.kind === "num" ? " · 값" : ""}</option>`).join("")}</select>`
    + `<select data-tf="test">${tests.map(([k, nm]) => `<option value="${k}" ${k === test ? "selected" : ""}>${nm}</option>`).join("")}</select>`
    + (noVal ? "" : val("value", t.value) + (test === "range" ? `<span>~</span>` + val("value2", t.value2 ?? t.value) : ""))
    + (canDel ? `<button class="eq-x" data-termdel title="이 조건 빼기">✕</button>` : "") + `</div>`;
}
function eqTermRead(el) {
  const g = (f) => $(`[data-tf="${f}"]`, el)?.value;
  const t = { dev: g("dev"), test: g("test") };
  if (g("value") != null) t.value = +g("value") || 0;
  if (g("value2") != null) t.value2 = +g("value2") || 0;
  return t;
}

/* ───────── 설비 루틴(자세히 설정) ───────── */
function eqWaitHTML(key, c, ins, none) {                          // 시간 / 센서 켜질(꺼질) 때까지 / (없음)
  const ty = !c ? "none" : c.type;
  const o = (v, t) => `<option value="${v}" ${ty === v ? "selected" : ""}>${t}</option>`;
  return `<span class="eq-wait" data-wait="${key}"><select data-wf="type">${none ? o("none", "기다리지 않음") : ""}${o("time", "정한 시간 동안")}${ins.length ? o("on", "센서가 켜질 때까지") + o("off", "센서가 꺼질 때까지") : ""}</select>`
    + `<input type="number" data-wf="sec" min="0.1" step="0.1" value="${esc(c?.sec ?? 1)}" ${ty === "time" ? "" : "hidden"}><span data-wf="secl" ${ty === "time" ? "" : "hidden"}>초</span>`
    + `<select data-wf="dev" ${ty === "on" || ty === "off" ? "" : "hidden"}>${ins.map((x) => `<option value="${esc(x.dev)}" ${c?.dev === x.dev ? "selected" : ""}>${esc(x.name)} · ${esc(x.dev)}</option>`).join("")}</select></span>`;
}
function eqWaitRead(el) {
  const g = (f) => $(`[data-wf="${f}"]`, el), ty = g("type").value;
  g("sec").hidden = g("secl").hidden = ty !== "time"; g("dev").hidden = !(ty === "on" || ty === "off");
  return ty === "none" ? null : ty === "time" ? { type: "time", sec: Math.max(0.1, +g("sec").value || 1) } : { type: ty, dev: g("dev").value };
}
function eqRtHTML(rt, pt) {
  const o = rt.opts || {}, terms = o.terms?.length ? o.terms : [{ dev: rt.sens[0]?.dev, test: "on" }];
  const mine = pt?.used?.where === "line" && String(pt.used.label || "").includes("루틴 · ");
  const warn = pt?.used && !mine ? `<p class="eq-warn">설계가 이미 이 설비를 움직이고 있습니다(${esc(pt.used.label)}). 루틴을 넣으면 그것과 함께 켜집니다`
    + (pt.used.where === "rule" ? ` — <label><input type="checkbox" data-rtreplace="${pt.used.n}" checked> 그 '늘 보는 분류'는 빼고 이 루틴으로 바꾸기</label>` : " — 겹치면 위의 간단한 기준만 쓰거나 AI에게 정리를 시키세요.") + `</p>` : "";
  return `<p class="eq-sub"><b>${esc(rt.kind_ko)}의 기본 동작</b> — ${esc(rt.why)}. 아래 순서대로 움직입니다.${rt.edited ? ` <span class="eq-edited">AI나 다른 곳에서 고친 내용이 반영돼 있습니다 — 아래가 지금 설계 그대로입니다</span>` : ""}</p>${warn}`
    + `<div class="eq-flow">`
    + `<div class="eq-step"><b>① 언제</b><div><div class="eq-terms">${terms.map((t, i) => eqTermHTML(t, rt.sens, i > 0)).join("")}</div><button class="pane-btn" data-termadd>＋ 조건 추가 (그리고)</button>${(rt.keep_text || []).length ? `<div class="eq-keep">함께 걸린 조건(그대로 둡니다): ${rt.keep_text.map((t) => `<b>${esc(t)}</b>`).join(" · ")}</div>` : ""}<small>모두 맞을 때 시작합니다 — 예: 도착 센서 켜짐 + 비전 값 = 초록 원료</small></div></div>`
    + `<div class="eq-step"><b>② 기다림</b><div><input type="number" data-rt="delay" min="0" step="0.1" value="${esc(o.delay ?? 0)}"> 초 <small>센서에서 설비 앞까지 가는 시간(0 = 바로)</small></div></div>`
    + `<div class="eq-step"><b>③ 켤 출력</b><div class="eq-chips">${rt.outs.map((x) => `<label><input type="checkbox" data-rtout value="${esc(x.dev)}" ${(o.outs || []).includes(x.dev) ? "checked" : ""}>${esc(x.name)} <small>${esc(x.dev)}</small></label>`).join("")}</div></div>`
    + `<div class="eq-step"><b>④ 얼마나</b><div>${eqWaitHTML("hold", o.hold || { type: "time", sec: 1 }, rt.ins, false)}<small>푸셔는 '앞 한계 센서가 켜질 때까지'가 가장 확실합니다</small></div></div>`
    + `<div class="eq-step"><b>⑤ 돌아오기</b><div>${eqWaitHTML("back", o.back, rt.ins, true)}<small>출력을 끄고 제자리로 돌아올 때까지</small></div></div>`
    + `<div class="eq-step"><b>⑥ 다음 부품</b><div><label><input type="checkbox" data-rt="rearm" ${o.rearm ? "checked" : ""}> ①의 센서가 풀릴 때까지 기다렸다가 다음 부품을 받기</label><small>같은 부품에 두 번 움직이지 않게</small></div></div>`
    + `</div><div class="eq-acts">${rt.saved ? `<span class="eq-sub">지금: ${esc(rt.text)}</span>` : `<span class="eq-sub">아직 루틴 없음 — 위는 이 설비에 맞춘 첫 값입니다</span>`}<span class="grow"></span>`
    + (rt.saved ? `<button class="btn small" data-rtoff>루틴 끄기</button>` : "") + `<button class="btn small" data-rtfit title="이 설비가 컨베이어에 맞게 놓였는지 봅니다(허공을 밀면 자리가 틀린 것)">자리 점검</button>${rt.saved ? "" : '<label class="tg-chk eq-rtuse" title="체크하고 창 아래의 [적용]을 누르면 이 동작을 설계에 넣습니다"><input type="checkbox" data-rtuse> 이 동작을 넣기</label>'}</div>`;
}
function eqRtRead(box) {
  const hold = eqWaitRead($('[data-wait="hold"]', box)), back = eqWaitRead($('[data-wait="back"]', box));
  return { terms: $$(".eq-term", box).map(eqTermRead), delay: Math.max(0, +$('[data-rt="delay"]', box).value || 0), outs: $$("[data-rtout]:checked", box).map((c) => c.value),
    hold, back, rearm: $('[data-rt="rearm"]', box).checked };
}
async function eqRtToggle(card) {
  const box = $(".eq-rt", card); if (!box) return;
  if (!box.hidden) { box.hidden = true; return; }
  const info = await eqInfo(), part = +card.dataset.sopart, rt = info?.routines.find((r) => r.part === part), pt = SORT.pts.find((p) => p.part === part);
  box.hidden = false;
  delete box.dataset.off; delete box.dataset.base;
  setTimeout(() => { if (rt && !box.hidden) { box.dataset.base = JSON.stringify(eqRtRead(box)); if (typeof sortDirtyPaint === "function") sortDirtyPaint(); } }, 0);
  box.innerHTML = rt ? eqRtHTML(rt, pt) : `<p class="eq-sub">이 설비는 켜고 끄는 출력이 없거나(값으로 움직이는 설비) 아직 이어져 있지 않아 여기서 루틴을 만들 수 없습니다 — 위 기준을 정해 [적용]하면 AI가 넣습니다.</p>`;
}
async function eqRtClick(e, card) {
  const box = $(".eq-rt", card), part = +card.dataset.sopart, rt = EQ.info?.routines.find((r) => r.part === part); if (!rt) return;
  if (e.target.closest("[data-termadd]")) { $(".eq-terms", box).insertAdjacentHTML("beforeend", eqTermHTML({ dev: rt.sens.find((s) => s.kind === "num")?.dev || rt.sens[0]?.dev }, rt.sens, true)); return; }
  if (e.target.closest("[data-termdel]")) { e.target.closest(".eq-term").remove(); return; }
  if (e.target.closest("[data-rtfit]")) { EQ.fitPart = part; eqShow("align"); return; }
  const off = e.target.closest("[data-rtoff]");             // 끄기도 바로 넣지 않는다 — 표시만 하고 창 아래의 [적용] 하나로(사용자: "하나만 넣으라고 … 적용 하나만 누르면 되잖아")
  if (off) { if (box.dataset.off) delete box.dataset.off; else box.dataset.off = "1"; off.textContent = box.dataset.off ? "끄기 취소" : "루틴 끄기"; off.classList.toggle("on", !!box.dataset.off); }
}
function eqRtDirty(card) {                                    // 펼쳐 둔 [자세히 설정]에 적용할 것이 있는가
  const box = $(".eq-rt", card); if (!box || box.hidden || box.dataset.base === undefined) return false;
  if (box.dataset.off) return true;
  const use = $("[data-rtuse]", box);
  return use ? use.checked : JSON.stringify(eqRtRead(box)) !== box.dataset.base;
}
async function eqRtApply(card) {                              // → {ok, text} | {error}
  const box = $(".eq-rt", card), part = +card.dataset.sopart, rt = EQ.info?.routines.find((r) => r.part === part);
  if (!rt) return { error: "설비를 찾지 못했습니다" };
  const off = !!box.dataset.off, opts = off ? { ...rt.opts, on: false } : { ...eqRtRead(box), kind: rt.kind, keep: rt.opts?.keep || [] };
  const rep = $("[data-rtreplace]:checked", box);
  if (rep) opts.replace_rule = +rep.dataset.rtreplace;
  const r = await api("equip_routine_set", rt.key, opts);
  if (!r?.ok) return { error: r?.error || "넣지 못했습니다" };
  return { ok: true, name: rt.name, text: off ? "동작을 껐습니다" : `동작: ${r.text}` };
}

/* ───────── 여러 곳으로 나누기(분류 규칙) ───────── */
function eqRuleHTML(r, c, i) {
  const kind = r.kind || "value", tg = c.targets || [];
  const o = (v, t) => `<option value="${v}" ${kind === v ? "selected" : ""}>${t}</option>`;
  const sens = EQ.info.nums.map((x) => ({ ...x, kind: "num" }));
  const term = (r.terms || [])[0] || { dev: c.reader || sens[0]?.dev, test: "even" };
  return `<div class="eq-rule" data-rule="${i}"><span class="eq-no">${i + 1}</span><select data-rf="kind">${o("value", "센서 값이")}${o("fewer", "덜 보낸 쪽이면")}${o("idle", "길이 비어 있으면")}${r.when ? o("raw", "AI가 정한 조건") : ""}</select>`
    + (kind === "value" ? eqTermHTML(term, sens, false) : kind === "raw" ? `<span class="eq-sub grow" title="AI가 임의로 정한 기준입니다 — 왼쪽에서 다른 종류를 고르면 바꿀 수 있습니다">${esc(r.text || "AI가 정한 조건")}</span>` : `<span class="eq-sub grow">${kind === "fewer" ? "보낸 수가 가장 적은 곳이 오른쪽이면 (번갈아 보내기)" : "오른쪽 줄이 쉬고 있으면"}</span>`)
    + `<span class="eq-arrow">→</span><select data-rf="to">${tg.map((t, k) => `<option value="${k}" ${+r.to === k ? "selected" : ""}>${esc(t.label || t.line)}</option>`).join("")}</select>`
    + `<button class="eq-x" data-ruleup title="위로">↑</button><button class="eq-x" data-ruledel title="이 규칙 빼기">✕</button></div>`;
}
function eqMultiCardHTML(c, s) {
  const tg = c.targets || [];
  return `<section class="so-card eq-multi" data-multi="${s}"><div class="so-h"><span class="so-kind">분류 지점 ${s + 1}</span><input class="eq-name" data-mf="name" value="${esc(c.name || "")}" placeholder="이름"><span class="grow"></span>`
    + (c.applied ? "" : `<small class="eq-new">아직 적용 안 됨</small>`) + `</div>`
    + `<div class="eq-stats">${tg.map((t, k) => `<div><span>보낼 곳 ${k + 1}</span><input data-tlabel="${k}" value="${esc(t.label || t.line)}"><small>${esc(t.line)}${c.sent ? ` · 보낸 수 ${c.sent[k] ?? 0}` : ""}</small></div>`).join("")}`
    + (c.reader ? `<div><span>마지막으로 읽은 값</span><b>${c.last ?? "–"}</b><small>${esc(eqShort(EQ.info.names[c.reader]) || c.reader)}</small></div>` : "") + `</div>`
    + `<div class="eq-lab">규칙 — 위에서부터 보고 처음 맞는 곳으로 보냅니다</div><div class="eq-rules">${(c.rules || []).map((r, i) => eqRuleHTML(r, c, i)).join("") || `<p class="eq-sub">규칙이 없습니다 — 모두 '그 밖에는'의 곳으로 갑니다.</p>`}</div>`
    + `<div class="eq-rule eq-default"><span class="eq-no">·</span><span class="grow">그 밖에는 (어느 규칙에도 안 맞으면)</span><span class="eq-arrow">→</span><select data-mf="default">${tg.map((t, k) => `<option value="${k}" ${+c.default === k ? "selected" : ""}>${esc(t.label || t.line)}</option>`).join("")}</select></div>`
    + `<div class="eq-acts"><button class="pane-btn" data-ruleadd>＋ 규칙 추가</button><span class="eq-sub">빠른 설정:</span><button class="pane-btn" data-preset="parity">짝수 / 홀수</button><button class="pane-btn" data-preset="fewer">번갈아</button><button class="pane-btn" data-preset="idle">비어 있는 쪽</button>`
    + `<span class="grow"></span><button class="btn primary small" data-multiapply>적용</button></div></section>`;
}
function eqMultiRead(card, c) {                                   // 화면 → 설정
  c.name = $('[data-mf="name"]', card).value; c.default = +$('[data-mf="default"]', card).value || 0;
  $$("[data-tlabel]", card).forEach((el) => { c.targets[+el.dataset.tlabel].label = el.value; });
  c.rules = $$("[data-rule]", card).map((row) => {
    const kind = $('[data-rf="kind"]', row).value, to = +$('[data-rf="to"]', row).value || 0, tm = $(".eq-term", row), old = c.rules?.[+row.dataset.rule];
    if (kind === "raw" && old?.when) return { kind, when: old.when, text: old.text, to };       // AI가 정한 조건은 그대로
    return kind === "value" ? { terms: [tm ? eqTermRead(tm) : { dev: c.reader || EQ.info.nums[0]?.dev, test: "even" }], to } : { kind, to };
  });
  return c;
}
async function eqMultiRender(keep) {
  const pane = $('#sortDlg [data-eqpane="multi"]'), info = await eqInfo(); if (!pane) return;
  if (!info) { pane.innerHTML = `<p class="eq-sub">설정을 읽지 못했습니다.</p>`; return; }
  if (!keep || !EQ.multi) EQ.multi = JSON.parse(JSON.stringify(info.sorts));
  const head = `<p class="wh-desc">한 곳에서 부품을 여러 줄(크레인 둘 · 출구 셋 …)로 나눠 보낼 때의 기준입니다. 규칙은 몇 개든 쌓을 수 있고, 위에 있는 규칙이 먼저입니다.</p>`;
  const mk = info.lines.length >= 2 ? `<details class="eq-mk"><summary>＋ 새 분류 지점 만들기</summary><p class="eq-sub">보낼 곳이 될 줄(모듈)을 둘 이상 고르세요 — 그 줄들이 지금 시작하는 조건에 '이곳으로 보낼 차례'가 더해집니다.</p>`
    + `<div class="eq-chips">${info.lines.map((l) => `<label><input type="checkbox" data-mkline value="${esc(l)}">${esc(l)}</label>`).join("")}</div><div class="eq-acts"><input class="eq-name" data-mkname placeholder="이름 (예: 출구 나누기)"><button class="btn small" data-mkgo>만들기</button></div></details>` : "";
  pane.innerHTML = head + (EQ.multi.length ? EQ.multi.map(eqMultiCardHTML).join("") : `<p class="eq-sub">이 설계에는 여러 곳으로 나누는 분류 지점이 아직 없습니다.</p>`) + (info.design ? mk : `<p class="eq-warn">${esc(info.why || "공정 설계가 없습니다")}</p>`);
}
async function eqMultiClick(e) {
  const pane = e.target.closest('[data-eqpane="multi"]'); if (!pane) return false;
  if (e.target.closest("[data-mkgo]")) {
    const lines = $$("[data-mkline]:checked", pane).map((c) => c.value);
    if (lines.length < 2) { toast("보낼 곳이 될 줄을 둘 이상 고르세요", true, 4000); return true; }
    EQ.multi.push({ s: EQ.multi.length, name: $("[data-mkname]", pane).value || "분류", targets: lines.map((l) => ({ line: l, label: l })), rules: [], default: 0, reader: EQ.info.nums[0]?.dev || "", applied: false });
    eqMultiRender(true); return true;
  }
  const card = e.target.closest("[data-multi]"); if (!card) return true;
  const s = +card.dataset.multi, c = eqMultiRead(card, EQ.multi[s]), row = e.target.closest("[data-rule]"), i = row ? +row.dataset.rule : -1;
  const rd = c.reader || EQ.info.nums[0]?.dev;
  if (e.target.closest("[data-ruleadd]")) c.rules.push({ terms: [{ dev: rd, test: "=", value: 0 }], to: 0 });
  else if (e.target.closest("[data-ruledel]")) c.rules.splice(i, 1);
  else if (e.target.closest("[data-ruleup]")) { if (i > 0) c.rules.splice(i - 1, 0, c.rules.splice(i, 1)[0]); }
  else if (e.target.closest("[data-preset]")) {
    const k = e.target.closest("[data-preset]").dataset.preset;
    c.rules = k === "parity" ? [{ terms: [{ dev: rd, test: "even" }], to: 0 }] : k === "fewer" ? [{ kind: "fewer", to: 0 }] : [{ kind: "idle", to: Math.min(1, c.targets.length - 1) }];
    c.default = k === "idle" ? 0 : Math.min(1, c.targets.length - 1);
  } else if (e.target.closest("[data-multiapply]")) {
    const r = await api("equip_sort_set", s, { name: c.name, targets: c.targets.map((t) => ({ line: t.line, label: t.label })), rules: c.rules, default: c.default, reader: c.reader, alts: c.alts });
    if (!r?.ok) { if (r?.error) alert(r.error); return true; }
    toast(`분류 규칙을 넣고 래더를 다시 만들었습니다 — ${r.text}`, false, 8000);
    await fixRefresh(); if ($("#fixUndo")) $("#fixUndo").disabled = false;
    if (typeof QA !== "undefined") QA.phaseHtml = "";
    EQ.info = null; EQ.multi = null; eqMultiRender(); return true;
  } else return true;
  eqMultiRender(true); return true;
}

/* ───────── Factory IO 장면 설정 ───────── */
function eqSetInput(row) {
  const k = `${row.id}.${row.field}`, cur = EQ.sets[k]?.value;
  if (row.type === "bool") return `<input type="checkbox" data-eqset="${k}" ${(cur ?? row.value) ? "checked" : ""}>`;
  if (row.type === "names") {                                 // 원료(가공기가 받는 것)에는 표시를 단다(사용자: "emitter에 cnc에 넣을 수 있는 아이템이 뭔지 표기")
    const parts = row.field === "Parts";
    return `<span class="eq-chips" data-eqset="${k}">${row.choices.map((n) => `<label class="${parts && EQ_RAW.test(n) ? "cnc-ok" : ""}" title="${parts ? (EQ_RAW.test(n) ? "가공기(CNC)가 받는 원료입니다" : n === "None" ? "" : "가공기(CNC)는 이것을 받지 않습니다 — 입구에 오면 오류(Has Error)") : ""}"><input type="checkbox" value="${esc(n)}" ${(cur ?? row.value).includes(n) ? "checked" : ""}>${esc(PART_KO[n] || n)}${parts && EQ_RAW.test(n) ? `<i class="cnc-tag">CNC</i>` : ""}</label>`).join("")}</span>`;
  }
  return `<input type="number" data-eqset="${k}" value="${esc(cur ?? row.value)}" min="${row.min}" max="${row.max}" step="${row.type === "int" ? 1 : 0.05}"><small>${row.min}~${row.max}</small>`;
}
const EQ_RAW = /^RawMaterial/;                               // 가공기(Machining Center)가 받는 것은 원료뿐 — 설명서(docs.factoryio.com/manual/parts/stations)
function eqSetCardHTML(it) {
  return `<section class="so-card"><div class="so-h"><span class="so-kind">${{ emitter: "Emitter", remover: "Remover", sensor: "센서" }[it.kind]}</span><b>${esc(it.name)}</b><span class="grow"></span>`
    + (it.part != null ? `<button class="pane-btn" data-eqgo="${it.part}">위치 보기</button>` : "") + `</div>`
    + (() => {
      const rows = it.rows.map((r) => `<div class="eq-row"><label>${esc(r.label)}${r.hint ? `<small>${esc(r.hint)}</small>` : ""}</label><div>${eqSetInput(r)}</div></div>`).join("");
      if (it.kind !== "remover") return rows;    // Remover는 모두 지우는 것이 기본 — 그때는 한 줄로 접어 둔다(사용자: "remover는 모두 remove하는 게 기본 아닌가?")
      const all = it.rows.every((r) => r.value.length === r.choices.length) && !it.rows.some((r) => EQ.sets[`${r.id}.${r.field}`]);
      return all ? `<details class="eq-rmall"><summary><b>모든 부품·받침을 지웁니다</b> <small>(기본) — 일부만 지우게 하려면 펼치기</small></summary>${rows}</details>` : rows;
    })() + `</section>`;
}
async function eqSceneRender() {
  const pane = $('#sortDlg [data-eqpane="scene"]'), info = await eqInfo(); if (!pane) return;
  if (!info) { pane.innerHTML = `<p class="eq-sub">설정을 읽지 못했습니다.</p>`; return; }
  const by = (k) => info.settings.filter((x) => x.kind === k), sens = by("sensor");
  pane.innerHTML = `<p class="wh-desc">Factory IO 장면 파일에 들어 있는 설비 설정입니다. 저장하면 원본을 백업하고 Factory IO가 장면을 다시 엽니다(Factory IO에서 저장하지 않은 것은 사라집니다).</p>`
    + `<div class="eq-lab">부품을 내보내는 곳 — Emitter ${by("emitter").length}대</div>` + by("emitter").map(eqSetCardHTML).join("")
    + `<div class="eq-lab">부품을 지우는 곳 — Remover ${by("remover").length}대</div>` + by("remover").map(eqSetCardHTML).join("")
    + `<details class="eq-sens"><summary>센서 감지 거리 — ${sens.length}개</summary><table class="eq-tbl"><tr><th>센서</th><th>종류</th><th>감지 거리 (m)</th><th></th></tr>`
    + sens.map((it) => `<tr><td>${esc(it.name)}</td><td><small>${esc(it.prefab.replace(/Sensor|Photoelectric/g, ""))}</small></td><td>${eqSetInput(it.rows[0])}</td><td>${it.part != null ? `<button class="pane-btn" data-eqgo="${it.part}">위치</button>` : ""}</td></tr>`).join("") + `</table></details>`
    + `<p class="eq-sub">동작 방식(디지털 ↔ 아날로그 등)·속도는 Factory IO에서만 바꿀 수 있습니다(설비 우클릭 → Configuration). 자리·방향은 [자리 맞추기] 탭에서.</p>`
    + `<div class="eq-acts eq-foot"><span class="eq-sub" id="eqSetN"></span><span class="grow"></span><button class="btn primary small" data-eqsetsave disabled>저장하고 Factory IO 다시 열기</button></div>`;
  eqSetButtons();
}
function eqSetButtons() {
  const n = Object.keys(EQ.sets).length, b = $("#sortDlg [data-eqsetsave]"); if (!b) return;
  b.disabled = !n; $("#eqSetN").textContent = n ? `바꾼 값 ${n}개` : "";
}
function eqSetChange(e) {
  const st = e.target.closest("[data-eqset]"); if (!st || !EQ.info) return false;
  const k = st.dataset.eqset, [id, field] = k.split("."), row = EQ.info.settings.find((x) => x.id === id)?.rows.find((x) => x.field === field); if (!row) return true;
  const v = row.type === "bool" ? st.checked : row.type === "names" ? $$("input:checked", st).map((x) => x.value) : +st.value;
  const same = row.type === "names" ? JSON.stringify([...v].sort()) === JSON.stringify([...row.value].sort()) : row.type === "bool" ? v === row.value : v === +row.value;
  if (same) delete EQ.sets[k]; else EQ.sets[k] = { id, field, value: v };
  eqSetButtons(); return true;
}
async function eqSetSave() {
  const n = Object.keys(EQ.sets).length; if (!n) return;
  if (!confirm(`Factory IO 장면 파일에 설정 ${n}개를 넣습니다(원본은 백업).\nFactory IO를 닫고 장면을 다시 열어 연결·실행까지 합니다 — Factory IO에서 저장하지 않은 것은 사라집니다. 계속할까요?`)) return;
  const x = await api("part_settings_apply", Object.values(EQ.sets));
  if (!x?.ok) { if (x?.error) alert(x.error); return; }
  EQ.sets = {}; EQ.info = null; $("#sortDlg").close();
  if (typeof sceneSetAfter === "function") sceneSetAfter(x);
}

/* ───────── 자리 맞추기 ───────── */
async function eqAlignRender() {
  const pane = $('#sortDlg [data-eqpane="align"]'); if (!pane) return;
  pane.innerHTML = `<p class="eq-sub">배치를 점검하는 중…</p>`;
  const r = await api("align_plan");
  if (!r?.ok) { pane.innerHTML = `<p class="eq-warn">${esc(r?.error || "점검하지 못했습니다")}</p>`; return; }
  EQ.plan = r.issues;
  const fit = EQ.fitPart; EQ.fitPart = null;
  const KO = { gap: "틈", side: "어긋남", fit: "자리" };
  const list = r.issues.map((it) => `<label class="eq-issue${it.fixable ? "" : " no"}${fit != null && it.parts[0] === fit ? " hot" : ""}"><input type="checkbox" data-alid="${esc(it.id)}" ${it.fixable ? "checked" : "disabled"}>`
    + `<span class="so-kind">${KO[it.kind]}</span><span class="eq-itxt"><b>${esc(it.title)}</b> ${esc(it.why)}<small>${esc(it.note)}${it.fixable ? ` · 설비 ${it.moves.length}개` : ""}</small></span>`
    + `<button class="pane-btn" data-eqgo="${it.parts[0]}">위치 보기</button></label>`).join("");
  const nfix = r.issues.filter((x) => x.fixable).length;
  pane.innerHTML = `<p class="wh-desc">컨베이어 사이의 틈, 중심 줄이 어긋난 곳, 컨베이어에 맞지 않게 놓인 푸셔·멈춤 날·위치 결정기를 찾아 Factory IO 기본 장면의 같은 설비 자리(1/8 m 칸)로 옮깁니다. `
    + `푸셔가 허공에서 헛돌면 대개 여기에 나옵니다.</p>`
    + (fit != null && !r.issues.some((x) => x.parts[0] === fit && x.kind === "fit") ? `<p class="eq-ok">방금 본 설비의 자리는 기본 장면과 맞습니다 — 헛돌면 ①의 조건·②의 기다림 시간을 보세요.</p>` : "")
    + (r.issues.length ? `<div class="eq-issues">${list}</div>` : `<p class="eq-ok">어긋난 자리를 찾지 못했습니다.</p>`)
    + `<div class="eq-acts eq-foot"><button class="pane-btn" data-alre>↻ 다시 점검</button><span class="grow"></span>`
    + (nfix ? `<button class="btn small" data-algo="test" title="원본은 그대로 두고 사본 장면에만 옮겨 Factory IO에서 먼저 봅니다">사본에 시험</button><button class="btn primary small" data-algo="real">고른 것 자동으로 맞추기</button>` : "") + `</div>`;
}
async function eqAlignGo(test) {
  const ids = $$("#sortDlg [data-alid]:checked").map((c) => c.dataset.alid); if (!ids.length) { toast("맞출 것을 고르세요", true, 3000); return; }
  if (!confirm(test ? `사본 장면에 ${ids.length}곳을 맞춰 넣고 Factory IO에서 그 사본을 엽니다(지금 장면은 닫힙니다). 계속할까요?`
    : `장면 파일에서 ${ids.length}곳의 설비를 옮깁니다(원본은 백업).\nFactory IO를 닫고 장면을 다시 엽니다 — Factory IO에서 저장하지 않은 것은 사라집니다. 계속할까요?`)) return;
  const r = await api("align_apply", ids, test);
  if (!r?.ok) { if (r?.error) alert(r.error); return; }
  $("#sortDlg").close();
  toast(`설비 ${r.n}대를 옮겼습니다${test ? " (사본)" : ""} — Factory IO에서 장면을 다시 엽니다`, false, 7000);
  lsSet("gx_fr_ok", "1");
  if (!test && typeof QA !== "undefined") QA.installed = { path: r.path, backup: r.backup };   // 다시 연 뒤 Factory IO가 정말 열었는지 본다(못 열었으면 백업으로)
  await fioRefresh(true, false, r.path);
}
async function eqGoPart(i) {
  $("#sortDlg").close();
  if (!FVMAP.L) { fvToggle(true); await fvMapToggle(true); }
  if (FVMAP.L) { FVMAP.select(i, true); FVMAP.setFocus([i], ["여기"]); camGoPart(FVMAP, FVMAP.L.parts[i]); }
}

document.addEventListener("click", async (e) => {
  const d = e.target.closest("#sortDlg"); if (!d) return;
  const tab = e.target.closest("[data-eqtab]"); if (tab) { eqShow(tab.dataset.eqtab); return; }
  const go = e.target.closest("[data-eqgo]"); if (go) { eqGoPart(+go.dataset.eqgo); return; }
  if (e.target.closest("[data-eqsetsave]")) { eqSetSave(); return; }
  if (e.target.closest("[data-alre]")) { eqAlignRender(); return; }
  const al = e.target.closest("[data-algo]"); if (al) { eqAlignGo(al.dataset.algo === "test"); return; }
  if (await eqMultiClick(e)) return;
  const card = e.target.closest("[data-sopart]");
  if (card && e.target.closest("[data-eqrt]")) { eqRtToggle(card); return; }
  if (card && e.target.closest(".eq-rt")) eqRtClick(e, card);
});
document.addEventListener("change", (e) => {
  if (!e.target.closest("#sortDlg")) return;
  if (eqSetChange(e)) return;
  const w = e.target.closest("[data-wait]"); if (w) { eqWaitRead(w); return; }
  const term = e.target.closest(".eq-term");
  if (term && e.target.matches('[data-tf="dev"], [data-tf="test"]')) {            // 센서·비교를 바꾸면 그에 맞는 값 칸으로
    const rule = term.closest("[data-rule]"), rtBox = term.closest(".eq-rt");
    const sens = rule ? EQ.info.nums.map((x) => ({ ...x, kind: "num" })) : EQ.info?.routines.find((r) => r.part === +rtBox.closest("[data-sopart]").dataset.sopart)?.sens || [];
    const canDel = !!$("[data-termdel]", term);
    term.outerHTML = eqTermHTML(eqTermRead(term), sens, canDel);
    return;
  }
  const mc = e.target.closest("[data-multi]");
  if (mc && e.target.matches('[data-rf="kind"]')) { eqMultiRead(mc, EQ.multi[+mc.dataset.multi]); eqMultiRender(true); }
});
