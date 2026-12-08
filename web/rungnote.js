/* 회로 설명(파이썬 rungnote.py): 회로마다 '어떤 장비의 · 어떤 기능'을 래더 오른쪽에.
   (사용자: "덩어리 회로가 어떤 장비의 어떤 기능을 하는 회로인지 … 레더 오른쪽에 추가적으로 보여주는 옵션")
   래더 도구 모음의 [회로 설명] #rnBtn으로 켜고 끈다(gx_rungnote, 기본 끔). 켜면 래더가 그 폭만큼 줄고(ladedit.js ldFit) 회로 옆마다 한 칸.
   처음엔 앱이 장치 이름·설비로 만든 설명(AI 없음), 위 줄의 단추를 눌렀을 때만 AI가 다듬는다(보이는 회로 / 전체 — 한 번 만든 것은 저장). */
const RN = { on: lsGet("gx_rungnote") === "1", proj: null, notes: {}, devs: {}, batch: 15, job: null, busy: false };
function rnWidth() { return RN.on && P.proj && L.mode === "read" ? Math.round(clamp((L.vw || 1000) * 0.3, 180, 380)) : 0; }      // 쓰기 모드에서는 칸을 놓을 자리가 필요해 쉰다
function rnToggle(on) {
  RN.on = on ?? !RN.on; lsSet("gx_rungnote", RN.on ? "1" : "0");
  $("#rnBtn").classList.toggle("on", RN.on);
  if (P.proj) ldRelayout(); else rnPaint();
}
async function rnLoad() {
  if (RN.busy) return;
  RN.busy = true; RN.proj = P.proj;
  const r = await api("rung_notes");
  let h = HMI.def; if (!h) try { h = (await window.pywebview.api.hmi_get())?.def; } catch (e) { /* HMI 화면이 없으면 메뉴 이름 없이 */ }
  RN.hmi = hmiPlaces(h); RN.busy = false;
  if (r?.ok) { RN.notes = r.notes; RN.devs = r.devs || {}; RN.batch = r.batch; }
  if (RN.proj === P.proj) rnPaint();
}
function rnPaint() {
  const box = $("#rungNotes"), bar = $("#rnBar"), w = rnWidth();
  box.hidden = bar.hidden = !w;
  if (!w || !L.doc) { box.innerHTML = ""; return; }
  if (RN.proj !== P.proj) { RN.notes = {}; rnLoad(); }       // 파일을 열었거나 래더가 바뀌었다
  rnBar();
  const svg = $("#ladder"), k = (+svg.getAttribute("width") || 1) / (+svg.dataset.w || 1), wrap = $("#ladderWrap"), s = svg.getBoundingClientRect(), o = wrap.getBoundingClientRect(), x = s.left - o.left + wrap.scrollLeft + (L.dim.railR + 10) * k, y = s.top - o.top + wrap.scrollTop;
  box.innerHTML = L.doc.blocks.map((blk, b) => {
    const g = L.geo[b], n = !blk.dirty && blk.first != null && RN.notes[blk.first];
    if (!n || !blk.grid || !g || g.hidden || !g.rh) return "";
    return `<div class="rn ${n.by}${blk.first === RN.open ? " open" : ""}${blk.first === P.sel ? " sel" : ""}" data-rn="${b}" data-first="${blk.first}" style="left:${Math.round(x)}px;top:${Math.round(y + g.y0 * k + 2)}px;width:${w - 14}px;--h:${Math.round(g.rh * k - 4)}px"><b>${esc(n.unit)}</b><span>${esc(n.func)}</span>${rnDevs(n)}</div>`;
  }).join("");
  rnLive();
  const cut = $$(".rn", box).map((e) => [e, e.scrollHeight > e.clientHeight + 2]);      // 다 안 보이는 칸에는 "더 보기"
  for (const [e, c] of cut) e.classList.toggle("more", c);
  findNotes();                                                // 찾기 중이면 설명 속 같은 낱말에도 노란 바탕
}
/* 설명을 누르면 펼쳐진 채로 있고, 설명 밖을 누르면 접힌다(사용자: "누르면 설명이 열린채로 있다가 설명 외부 부분을 누르면 collapse") — 다시 그려도 그대로 */
function rnOpen(first) {
  if (RN.open === first) return;
  RN.open = first;
  $$("#rungNotes .rn").forEach((x) => x.classList.toggle("open", +x.dataset.first === first));
}
document.addEventListener("pointerdown", (e) => { if (RN.open != null && !e.target.closest?.("#rungNotes .rn")) rnOpen(null); }, true);
/* 그 회로에 나오는 M·D·T·C의 뜻(사용자: "d레지스터 같은 값에 대한 의미" · "M 릴레이에 대한 설명도") — 지금 켜져 있는지 · 지금 값의 뜻은 rnLive가 보이는 칸만 0.5초마다 */
function rnDevs(n) {
  const rows = (n.devs || []).filter(([d]) => RN.devs[d]).map(([d, ks]) => {
    const v = RN.devs[d], vals = ks.filter((k) => v.vals[k]).map((k) => `${k} = ${v.vals[k]}`).join(" · ");
    return `<div class="rn-d" data-rd="${esc(d)}"><i>${esc(d)}</i><p>${esc(v.name)}${v.sec ? ` (${v.sec}초)` : ""}<em></em>${vals ? `<small>${esc(vals)}</small>` : ""}${rnHmi(d)}</p></div>`;
  });
  return rows.length ? `<div class="rn-devs">${rows.join("")}</div>` : "";
}
/* 그 장치가 HMI · SCADA 화면의 어느 메뉴에 있는지(화면마다 하나, 누르면 그 메뉴로) */
function rnHmi(d) {
  const all = RN.hmi?.get(d) || [];
  return ["hmi", "scada"].map((k) => all.findIndex((p) => p.kind === k)).filter((i) => i >= 0).map((i) => `<a class="rn-hmi" data-rnhmi="${i}" title="누르면 HMI · SCADA 화면의 그 메뉴를 엽니다">${esc(all[i].text)}</a>`).join("");
}
function rnLive() {
  const st = P.state, box = $("#rungNotes"); if (!st || box.hidden || document.hidden) return;
  const r = $("#ladderWrap").getBoundingClientRect();
  for (const n of $$(".rn", box)) {
    const b = n.getBoundingClientRect(); if (b.bottom < r.top || b.top > r.bottom) continue;
    for (const e of $$(".rn-d", n)) {
      const d = e.dataset.rd, bit = /^[MLBXY][0-9A-F]/.test(d), t = /^(T|ST|C)(\d+)$/.exec(d), em = $("em", e);
      if (bit) { const on = !!st.bits[d]; e.classList.toggle("on", on); if (em.textContent !== (on ? " ● 지금 켜짐" : "")) em.textContent = on ? " ● 지금 켜짐" : ""; continue; }
      const v = st.words[t ? ({ T: "TN", ST: "SN", C: "CN" })[t[1]] + t[2] : d], mean = RN.devs[d]?.vals?.[v];
      const tm = RN.devs[d]?.sec, s = v === undefined ? "" : tm ? (v > 0 ? (v * RN.devs[d].tick >= tm ? " ● 시간이 다 됨" : ` 지금 ${(v * RN.devs[d].tick).toFixed(1)}초째`) : "") : ` 지금 ${v}${mean ? ` — ${mean}` : ""}`;
      if (em.textContent !== s) em.textContent = s;
    }
  }
}
setInterval(() => { if (RN.on && document.body.dataset.view === "ladder") rnLive(); }, 500);
function rnVisible() {                                        // 지금 보이는 회로의 첫 명령 번호들
  const r = $("#ladderWrap").getBoundingClientRect();
  return $$("#rungNotes .rn").filter((e) => { const b = e.getBoundingClientRect(); return b.bottom > r.top && b.top < r.bottom; }).map((e) => +e.dataset.first);
}
function rnBar() {
  const all = Object.values(RN.notes), ai = all.filter((n) => n.by === "ai").length, j = RN.job;
  const html = RN.busy && !all.length ? `<span class="spin"></span><span>회로 설명을 만드는 중…</span><span class="grow"></span><button class="btn small ghost" data-rnoff title="회로 설명 끄기">✕</button>` : j ?`<span class="spin"></span><span>AI가 회로 설명을 쓰는 중 — ${j.done}/${j.total}</span><button class="btn small" data-rnstop>멈추기</button>`
    : `<b>회로 설명</b><span title="앱이 장치 이름과 이어진 설비로 만든 설명입니다. AI가 쓴 것은 왼쪽 줄이 파랗습니다">${all.length}개 · AI가 쓴 것 ${ai}개</span><span class="grow"></span><button class="btn small" data-rnai="view" title="지금 화면에 보이는 회로만 AI가 알기 쉽게 다시 씁니다(한 번 쓰면 저장)">보이는 회로를 AI가 쉽게 쓰기</button><button class="btn small ghost" data-rnai="all" title="남은 회로를 모두">전체</button><button class="btn small ghost" data-rnoff title="회로 설명 끄기">✕</button>`;
  const bar = $("#rnBar"); if (bar.dataset.h !== html) { bar.dataset.h = html; bar.innerHTML = html; }
}
async function rnAi(all) {
  if (RN.job) return;
  const left = Object.values(RN.notes).filter((n) => n.by !== "ai").length, firsts = all ? null : rnVisible().filter((f) => RN.notes[f]?.by !== "ai");
  if (all ? !left : !firsts.length) { toast(all ? "모든 회로를 이미 AI가 썼습니다" : "보이는 회로는 이미 AI가 썼습니다"); return; }
  if (all && !confirm(`남은 회로 ${left}개를 AI가 씁니다 — AI를 ${Math.ceil(left / RN.batch)}번쯤 부르고 오래 걸립니다(도중에 멈출 수 있고, 쓴 데까지 저장됩니다).\n\n모두 쓸까요?`)) return;
  const r = await api("rung_notes_ai", firsts); if (!r?.ok) return;
  if (!r.total) { rnLoad(); return; }
  RN.job = { done: 0, total: r.total }; rnBar(); rnPoll(P.proj);
}
async function rnPoll(proj) {
  let r = null; try { r = await window.pywebview.api.rung_notes_poll(); } catch (e) { /* 다음에 */ }
  if (r?.ok) {
    if (proj === P.proj) Object.assign(RN.notes, r.fresh);
    else if (Object.keys(r.fresh).length || r.state !== "working") rnLoad();      // 쓰는 동안 화면이 프로젝트를 다시 읽었다 — 저장된 것을 다시 가져온다
    RN.job = r.state === "working" ? { done: r.done, total: r.total } : null;
    if (Object.keys(r.fresh).length || !RN.job) rnPaint(); else rnBar();
    if (!RN.job) { rnLoad(); if (r.state === "error") toast("회로 설명을 쓰다 멈췄습니다 — " + r.error, true, 8000); return; }
  }
  setTimeout(() => rnPoll(proj), 1200);
}
$("#rnBtn").classList.toggle("on", RN.on);
$("#rnBtn").addEventListener("click", () => { if (L.mode !== "read" && !RN.on) toast("회로 설명은 모니터 모드(F3)에서 보입니다"); rnToggle(); });
$("#rnBar").addEventListener("click", (e) => {
  const a = e.target.closest("[data-rnai]");
  if (a) rnAi(a.dataset.rnai === "all");
  else if (e.target.closest("[data-rnoff]")) rnToggle(false);
  else if (e.target.closest("[data-rnstop]")) api("rung_notes_poll", true).then((r) => { if (r?.ok && RN.proj === P.proj) Object.assign(RN.notes, r.fresh); });
});
$("#rungNotes").addEventListener("click", (e) => { const h = e.target.closest("[data-rnhmi]"); if (h) { hmiGo(RN.hmi.get(h.closest("[data-rd]").dataset.rd)[+h.dataset.rnhmi]); return; } const n = e.target.closest("[data-rn]"); if (n) { rnOpen(+n.dataset.first); setCur(+n.dataset.rn, 0, 0, false); $$("#rungNotes .rn").forEach((x) => x.classList.toggle("sel", x === n)); } });      // 설명을 누르면 그 회로를 고른다
