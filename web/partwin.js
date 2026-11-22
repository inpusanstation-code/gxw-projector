/* 설비 창 — 배치도에서 설비 하나를 누르면 그 설비에 대해 앱에서 정할 수 있는 것 전부와 이어진 센서·설비를 한곳에.
   (사용자: "설비 하나를 누르면 직접 정할 수 있는 옵션들을 앱에서 전부 보여주고 연결된 센서나 설비들도 연계해서 볼 수 있도록")
   내용은 Api.part_info(i) (partinfo.py). 뼈대는 설비가 바뀌거나 적용한 뒤에만 다시 그리고, 1초마다 값(`[data-pwval]`)만 갈아 끼운다 — 고치던 칸이 지워지지 않게.
   ① 입출력: 지금 값 · 잠깐 켜기 · ON/OFF 고정 · 풀기 · 래더에서 보기   ② Factory IO 장면 설정(Emitter·센서 감지 거리) → 장면 파일에 저장 + Factory IO 다시 열기
   ③ 설계에서 하는 일: 늘 켜 두기 · 단계의 넘어가는 때 · 분류 조건 → 설계에 적용하고 래더 다시 만들기(AI 없이)   ④ 이어진 센서·설비(누르면 그 설비로, 배치도에 파란 고리)   ⑤ 설명서 */
const PW = { i: null, info: null, timer: 0, edits: { always: {}, until: {}, rule: {} }, sets: {}, busy: false, auto: true };
try { PW.auto = localStorage.getItem("gx_part_auto2") === "1"; } catch (e) { /* 기본 끔 — 설비를 누를 때마다 창이 뜨지 않게(사용자: "별도의 버튼을 둬서 누르면 나오도록"). 배치도 아래 [⚙ 옵션·연결 보기]로 연다 */ }
const PW_OPEN = (() => { try { return JSON.parse(localStorage.getItem("gx_part_open") || "{}"); } catch (e) { return {}; } })();
const pwVal = (t) => (t.value == null ? "–" : t.bit ?? !/^D/.test(t.device) ? (t.value ? "ON" : "OFF") : String(t.value));
const pwValCls = (t) => "pw-val" + (t.value == null ? " na" : (t.bit ?? !/^D/.test(t.device)) && t.value ? " on" : "") + (t.forced ? " forced" : "");
const pwDirty = () => Object.keys(PW.edits.always).length + Object.keys(PW.edits.until).length + Object.keys(PW.edits.rule).length;
const pwSetDirty = () => Object.keys(PW.sets).length;

function pwSec(key, title, body, note = "") {
  const open = PW_OPEN[key] !== false;
  return `<details class="pw-sec" data-pwsec="${key}" ${open ? "open" : ""}><summary>${title}${note ? ` <small>${note}</small>` : ""}</summary>${body}</details>`;
}
function pwSensors(r) {                                         // 조건에 고를 수 있는 센서: 이 설비의 입력 + 이어진 설비의 입력
  const out = new Map();
  r.tags.filter((t) => !t.out && t.device).forEach((t) => out.set(t.device, `${t.device} ${t.short} (이 설비)`));
  r.linked.forEach((l) => l.tags.filter((t) => !t.out && t.device).forEach((t) => { if (!out.has(t.device)) out.set(t.device, `${t.device} ${l.name} · ${t.short}`); }));
  return out;
}
function pwCondHTML(kind, key, c, r, time) {                    // 조건 고치는 칸: 종류 · 센서 · 값
  const sens = pwSensors(r); if (c.dev && !sens.has(c.dev)) sens.set(c.dev, c.dev);
  const ty = c.type || "on", ana = /^D/.test(c.dev || "");
  const opt = (v, t) => `<option value="${v}" ${ty === v ? "selected" : ""}>${t}</option>`;
  return `<span class="pw-cond" data-pwcond="${kind}" data-key="${esc(key)}">`
    + `<select data-f="type">${opt("on", "센서가 켜지면")}${opt("off", "센서가 꺼지면")}${opt("cmp", "값을 비교해서")}${time ? opt("time", "시간이 지나면") : ""}</select>`
    + `<select data-f="dev" ${ty === "time" ? "hidden" : ""}>${[...sens].map(([d, t]) => `<option value="${esc(d)}" ${d === c.dev ? "selected" : ""}>${esc(t)}</option>`).join("")}</select>`
    + `<select data-f="op" ${ty === "cmp" ? "" : "hidden"}>${["=", "<>", ">", ">=", "<", "<="].map((o) => `<option ${o === (c.op || ">=") ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`
    + `<input data-f="value" type="number" ${ty === "cmp" ? "" : "hidden"} value="${esc(c.value ?? 0)}" title="${ana ? "아날로그 값" : "비교할 값"}">`
    + `<input data-f="sec" type="number" min="0.1" step="0.1" ${ty === "time" ? "" : "hidden"} value="${esc(c.sec ?? 2)}"><span data-f="secl" ${ty === "time" ? "" : "hidden"}>초</span></span>`;
}
function pwRender() {
  const r = PW.info, box = $("#pwBody"); if (!r) return;
  $("#pwTitle").textContent = r.part.name; $("#pwSub").textContent = `${r.part.title || r.part.prefab} · (${r.part.x.toFixed(1)}, ${r.part.z.toFixed(1)}) m`;
  const live = r.run && r.linked_fio;
  // ① 입출력
  const io = r.tags.length ? `<table class="pw-io"><tr><th>장치</th><th>이름</th><th>지금</th><th>직접 조작</th></tr>` + r.tags.map((t) => `<tr data-dev="${esc(t.device)}">
      <td><button class="pw-dev" data-pwgo="${esc(t.device)}" title="래더에서 이 장치를 쓰는 자리로">${esc(t.device || "주소 " + t.addr)}</button><small>${t.out ? "출력" : "입력"}</small></td>
      <td>${esc(t.short)}${t.role ? `<small title="Factory IO의 원래 태그 뜻 — 이름을 바꿔도 남아 있다">원래: ${esc(t.role)}</small>` : ""}${t.used ? "" : `<small class="pw-unused">설계가 안 씀</small>`}</td>
      <td><b class="${pwValCls(t)}" data-pwval="${esc(t.device)}">${pwVal(t)}</b></td>
      <td class="pw-acts">${!t.device ? `<small>이 프로젝트의 I/O 매핑에 없음</small>` : t.bit
        ? (t.out ? `<button data-pwpulse="${t.addr}" title="1.5초 켰다 끈다 — Factory IO에서 무엇이 움직이는지 본다">잠깐 켜기</button>` : "")
          + `<button data-pwforce="1" title="${t.out ? "래더가 뭐라 하든 켠 채로 붙잡는다" : "센서가 켜진 것처럼 붙잡는다(래더 시험용)"}">ON 고정</button><button data-pwforce="0">OFF 고정</button><button data-pwforce="x" title="고정을 풀어 래더·Factory IO의 값대로">풀기</button>`
        : `<input type="number" class="pw-num" value="${t.value ?? 0}"><button data-pwforce="v" title="이 값으로 붙잡는다">이 값 고정</button><button data-pwforce="x">풀기</button>`}</td></tr>`).join("") + `</table>`
    + (live ? "" : `<p class="pw-note warn">Factory IO에 연결돼 RUN 중이 아니어서 값이 실제 공장과 다를 수 있습니다 — [잠깐 켜기]는 Factory IO의 드라이버만 연결돼 있으면 됩니다.</p>`)
    : `<p class="pw-note">이 설비에는 이어진 입출력이 없습니다.</p>`;
  // ② 장면 설정
  const setRow = (s) => {
    const k = `${s.id}.${s.field}`;
    const inp = s.type === "bool" ? `<input type="checkbox" data-pwset="${k}" ${s.value ? "checked" : ""}>`
      : s.type === "names" ? `<span class="pw-names" data-pwset="${k}">${s.choices.map((n) => `<label><input type="checkbox" value="${esc(n)}" ${s.value.includes(n) ? "checked" : ""}>${esc(n)}</label>`).join("")}</span>`
        : `<input type="number" data-pwset="${k}" value="${esc(s.value)}" min="${s.min}" max="${s.max}" step="${s.type === "int" ? 1 : 0.05}"><small>${s.min}~${s.max}</small>`;
    return `<div class="pw-row"><label>${esc(s.label)}${s.hint ? `<small>${esc(s.hint)}</small>` : ""}</label><div>${inp}</div></div>`;
  };
  const sets = `<div class="pw-row ro"><label>동작 방식<small>Factory IO에서만 바꿀 수 있다(설비 우클릭 → Configuration)</small></label><div><code>${esc(r.part.mode || "기본")}</code></div></div>`
    + (r.settings.length ? r.settings.map(setRow).join("") + `<div class="pw-apply"><button class="btn primary small" data-pwsetsave disabled>장면 파일에 저장하고 Factory IO 다시 열기</button><small>원본은 백업해 둔다 · Factory IO가 장면을 다시 열어야 먹는다</small></div>`
      : `<p class="pw-note">이 설비에는 앱이 바꿀 수 있는 장면 설정이 없습니다. (앱이 바꾸는 것: Emitter의 간격·개수·부품, 센서의 감지 거리. 위치·방향은 Factory IO에서 직접 옮깁니다.)</p>`);
  // ③ 설계
  const d = r.design, outsBit = r.tags.filter((t) => t.out && t.bit && t.device);
  let des = "";
  if (!d.has) des = `<p class="pw-note">${esc(d.why || "이 프로젝트에 공정 설계가 없습니다")} — 설계가 있어야 여기서 동작을 정할 수 있습니다.</p>`;
  else {
    if (d.marks?.length) des += `<p class="pw-note ok">이 설비는 설계의 <b>${d.marks.map(esc).join(" · ")}</b>입니다.</p>`;
    if (outsBit.length) des += `<div class="pw-row"><label>운전 중 늘 켜 두기<small>단계와 상관없이 운전(M0) 중에는 켠다</small></label><div class="pw-names">${outsBit.map((t) => `<label><input type="checkbox" data-pwalways="${esc(t.device)}" ${t.always ? "checked" : ""}>${esc(t.device)} ${esc(t.short)}</label>`).join("")}</div></div>`;
    des += d.steps.length ? `<div class="pw-lab">이 설비를 쓰는 단계 ${d.steps.length}개</div>` + d.steps.map((s) => `<div class="pw-step"><div class="pw-stephead"><b>${esc(s.line)} ${s.k}/${s.n}단계</b> ${esc(s.name)} <small>${esc(s.role)}</small></div>
        <div class="pw-stepouts">켜는 것: ${s.outs.length ? s.outs.map((o) => `<span class="pw-chip ${o.mine ? "mine" : ""}" data-pwdev="${esc(o.dev)}" title="${esc(o.name)}">${esc(o.dev)} ${esc((o.name || "").split(" | ").pop())}</span>`).join("") : "없음"}</div>
        <div class="pw-stepwait">다음 단계로: ${pwCondHTML("until", s.path, s.until || {}, r, true)}</div></div>`).join("")
      : `<p class="pw-note">${d.always.length || d.rules.length ? "단계에서는 쓰이지 않습니다(늘 켜 두거나 분류 규칙으로만 움직입니다)." : "설계가 이 설비를 쓰지 않습니다 — QA 세션에서 이 설비를 고르고 [AI에게 고치게]로 넣을 수 있습니다."}</p>`;
    if (d.rules.length) des += `<div class="pw-lab">이 설비가 걸린 '늘 보는 분류' ${d.rules.length}개</div>` + d.rules.map((x) => `<div class="pw-step"><div class="pw-stepouts">켜는 것: ${x.outs.map((o) => `<span class="pw-chip ${o.mine ? "mine" : ""}" data-pwdev="${esc(o.dev)}">${esc(o.dev)} ${esc((o.name || "").split(" | ").pop())}</span>`).join("")}</div>
        <div class="pw-stepwait">조건: ${pwCondHTML("rule", String(x.j), x.when || {}, r, false)}</div></div>`).join("");
    des += `<div class="pw-apply"><button class="btn primary small" data-pwdesave disabled>설계에 적용하고 래더 다시 만들기</button><small>AI 없이 바로 넣는다 · 해설 패널의 [되돌리기]로 되돌린다</small></div>`;
  }
  // ④ 이어진 것
  const lk = r.linked.length ? r.linked.map((l) => `<div class="pw-link" data-pwpart="${l.part}" title="누르면 이 설비의 창으로">
      <div><b>${l.sensor ? "◉" : "▣"} ${esc(l.name)}</b> <small>${esc(l.prefab)} · ${l.dist} m</small></div>
      <div class="pw-why">${l.why.slice(0, 3).map(esc).join(" · ")}${l.why.length > 3 ? ` 외 ${l.why.length - 3}` : ""}</div>
      <div>${l.tags.map((t) => `<span class="pw-chip">${esc(t.device || "?")} ${esc(t.short)} <b class="${pwValCls(t)}" data-pwval="${esc(t.device)}">${pwVal(t)}</b></span>`).join("")}</div></div>`).join("")
    : `<p class="pw-note">이어진 센서·설비를 찾지 못했습니다.</p>`;
  const man = r.manual ? pwSec("man", "⑤ 이 종류의 설비가 움직이는 방식", `<pre class="pw-man">${esc(r.manual.text)}</pre>`, "Factory IO 설명서 요약 — AI에게도 이 글을 준다(영문)") : "";
  box.innerHTML = pwSec("io", "① 입출력 — 지금 값과 직접 조작", io)
    + pwSec("set", "② Factory IO 장면 설정", sets, r.settings.length ? `${r.settings.length}가지` : "")
    + pwSec("des", "③ 설계에서 하는 일", des, d.has ? `단계 ${d.steps.length} · 분류 ${d.rules.length}${d.always.length ? " · 늘 켬" : ""}` : "")
    + pwSec("lk", "④ 이어진 센서·설비", lk, `${r.linked.length}개 — 배치도에 파란 고리`)
    + man;
  pwMapLinks();
}
function pwMapLinks() {                                         // 배치도에 이어진 것 표시
  const set = new Set(PW.info && !$("#partWin").hidden ? PW.info.linked.map((l) => l.part) : []);
  if (typeof FVMAP !== "undefined" && FVMAP.svg) $$(".part", FVMAP.svg).forEach((el) => el.classList.toggle("lk", set.has(+el.dataset.part)));
}
function pwLive(r) {                                            // 값만 갈아 끼운다
  const vals = new Map();
  r.tags.forEach((t) => vals.set(t.device, t)); r.linked.forEach((l) => l.tags.forEach((t) => { if (!vals.has(t.device)) vals.set(t.device, t); }));
  $$("[data-pwval]", $("#pwBody")).forEach((el) => { const t = vals.get(el.dataset.pwval); if (!t) return; const tx = pwVal(t), cl = pwValCls(t); if (el.textContent !== tx) el.textContent = tx; if (el.className !== cl) el.className = cl; });
}
const pwShape = (r) => JSON.stringify([r.part.i, r.tags.map((t) => [t.device, t.used, t.always]), r.settings.map((s) => s.value), r.design.steps.map((s) => [s.path, s.until, s.outs.length]), r.design.rules.map((x) => x.when), r.linked.map((l) => [l.part, l.why.length])]);
async function pwTick() {
  clearTimeout(PW.timer); if (PW.i == null || $("#partWin").hidden) return;
  if (!document.hidden && !PW.busy) {
    const r = await api("part_info", PW.i);
    if (r?.ok && r.part.i === PW.i) {
      const changed = !PW.info || pwShape(r) !== pwShape(PW.info);
      PW.info = r;
      if (changed && !pwDirty() && !pwSetDirty()) pwRender(); else pwLive(r);
    }
  }
  PW.timer = setTimeout(pwTick, 1000);
}
async function partOpen(i, force) {                             // 배치도에서 설비를 눌렀다
  if (i == null) return;
  if (!force && !PW.auto && $("#partWin").hidden) return;
  if ((pwDirty() || pwSetDirty()) && PW.i !== i && !confirm("이 설비 창에서 고치던 값이 아직 적용되지 않았습니다. 버리고 다른 설비로 갈까요?")) return;
  PW.i = i; PW.info = null; PW.edits = { always: {}, until: {}, rule: {} }; PW.sets = {};
  const r = await api("part_info", i);
  if (!r?.ok) { if (force) toast(r?.error || "설비 정보를 읽지 못했습니다", true, 6000); return; }
  PW.info = r; $("#partWin").hidden = false; pwRender(); pwTick();
}
function partClose() { $("#partWin").hidden = true; clearTimeout(PW.timer); pwMapLinks(); }
function pwReadCond(el) {
  const g = (f) => $(`[data-f="${f}"]`, el), ty = g("type").value;
  g("dev").hidden = ty === "time"; g("op").hidden = g("value").hidden = ty !== "cmp"; g("sec").hidden = g("secl").hidden = ty !== "time";
  return ty === "time" ? { type: "time", sec: Math.max(0.1, +g("sec").value || 1) } : ty === "cmp" ? { type: "cmp", dev: g("dev").value, op: g("op").value, value: +g("value").value || 0 } : { type: ty, dev: g("dev").value };
}
function pwButtons() {
  const a = $("[data-pwdesave]", $("#pwBody")), b = $("[data-pwsetsave]", $("#pwBody"));
  if (a) a.disabled = !pwDirty(); if (b) b.disabled = !pwSetDirty();
}
(function pwInit() {
  const win = $("#partWin"); if (!win) return;
  dragBy($(".fv-head", win), win);
  $("#pwClose").addEventListener("click", partClose);
  $("#pwAuto").checked = PW.auto;
  $("#pwAuto").addEventListener("change", (e) => { PW.auto = e.target.checked; try { localStorage.setItem("gx_part_auto2", PW.auto ? "1" : "0"); } catch (x) { /* 넘어감 */ } });
  const body = $("#pwBody");
  body.addEventListener("toggle", (e) => { const k = e.target.dataset?.pwsec; if (k) { PW_OPEN[k] = e.target.open; try { localStorage.setItem("gx_part_open", JSON.stringify(PW_OPEN)); } catch (x) { /* 넘어감 */ } } }, true);
  body.addEventListener("change", (e) => {
    const r = PW.info, t = e.target; if (!r) return;
    const al = t.closest("[data-pwalways]");
    if (al) { const dev = al.dataset.pwalways, was = r.tags.find((x) => x.device === dev)?.always; if (al.checked === !!was) delete PW.edits.always[dev]; else PW.edits.always[dev] = al.checked; }
    const cond = t.closest("[data-pwcond]");
    if (cond) PW.edits[cond.dataset.pwcond][cond.dataset.key] = pwReadCond(cond);
    const st = t.closest("[data-pwset]");
    if (st) {
      const k = st.dataset.pwset, [id, field] = k.split("."), s = r.settings.find((x) => x.id === id && x.field === field);
      const v = s.type === "bool" ? st.checked : s.type === "names" ? $$("input:checked", st).map((x) => x.value) : +st.value;
      const same = s.type === "names" ? JSON.stringify([...v].sort()) === JSON.stringify([...s.value].sort()) : s.type === "bool" ? v === s.value : v === +s.value;
      if (same) delete PW.sets[k]; else PW.sets[k] = { id, field, value: v };
    }
    pwButtons();
  });
  body.addEventListener("input", (e) => { const cond = e.target.closest("[data-pwcond]"); if (cond && e.target.matches("input")) { PW.edits[cond.dataset.pwcond][cond.dataset.key] = pwReadCond(cond); pwButtons(); } });
  body.addEventListener("click", async (e) => {
    const r = PW.info, t = e.target; if (!r) return;
    const go = t.closest("[data-pwgo], [data-pwdev]");
    if (go) { const dev = go.dataset.pwgo || go.dataset.pwdev, ix = dev && P.proj ? (tutorIndex().byDev.get(devKey(dev)) || []) : []; if (ix.length) tutorGoInstr(ix[0]); else toast("래더가 이 장치를 쓰지 않습니다", true, 3000); return; }
    const row = t.closest("tr[data-dev]"), dev = row?.dataset.dev;
    if (t.dataset.pwpulse != null) { const x = await api("scene_pulse", +t.dataset.pwpulse, 1.5); if (!x?.ok) toast(x?.error || "켜지 못했습니다", true, 6000); return; }
    if (t.dataset.pwforce && dev) {
      const k = t.dataset.pwforce, x = k === "x" ? await api("plc_force", dev, null, false) : await api("plc_force", dev, k === "v" ? +$(".pw-num", row).value : k === "1", true);
      if (!x?.ok && x?.error) toast(x.error, true, 5000); else { clearTimeout(PW.timer); pwTick(); }
      return;
    }
    const lk = t.closest("[data-pwpart]");
    if (lk) { const i = +lk.dataset.pwpart; if (typeof fvPart === "function") { FVMAP.select(i, true); fvPart(i, true); } partOpen(i, true); return; }
    if (t.closest("[data-pwsetsave]")) {
      if (!pwSetDirty() || PW.busy) return;
      if (!confirm(`Factory IO 장면 파일에 설정 ${pwSetDirty()}개를 넣습니다(원본은 백업).\nFactory IO를 닫고 장면을 다시 열어 연결·실행까지 합니다 — Factory IO에서 저장하지 않은 것은 사라집니다. 계속할까요?`)) return;
      PW.busy = true; t.disabled = true;
      const x = await api("part_settings_apply", Object.values(PW.sets)); PW.busy = false;
      if (!x?.ok) { toast(x?.error || "넣지 못했습니다", true, 8000); pwButtons(); return; }
      PW.sets = {}; PW.info = null; pwTick();
      if (typeof sceneSetAfter === "function") sceneSetAfter(x);
      return;
    }
    if (t.closest("[data-pwdesave]")) {
      if (!pwDirty() || PW.busy) return;
      PW.busy = true; t.disabled = true;
      const x = await api("part_design_apply", PW.i, PW.edits); PW.busy = false;
      if (!x?.ok) { toast(x?.error || "적용하지 못했습니다", true, 9000); pwButtons(); return; }
      PW.edits = { always: {}, until: {}, rule: {} }; PW.info = null;
      toast(`설계에 적용하고 래더를 다시 만들었습니다 — ${x.notes.join(" · ")}`, false, 7000);
      if ($("#fixUndo")) $("#fixUndo").disabled = false;
      if (typeof fixRefresh === "function") await fixRefresh();
      pwTick();
    }
  });
})();
