/* 래더 우클릭 = 학습 메뉴(사용자: "ladder에서 우클릭해서 해당 부분에 대한 설명을 자세하게" · "우클릭으로 해당하는 설비의 factoryio로 이동시켜 보면서 학습").
   ① 이 회로(고른 범위)·이 명령 자세히 설명 → AI 해설(학습용 AI — tutor.py 주제 detail). QA 중이면 QA를 끝내고 연다(두 AI의 역할을 섞지 않는다).
   ② Factory IO에서 보기 → 그 장치가 달린 설비로 배치도와 카메라가 간다. 래더는 그대로 두고 Factory IO 화면 창을 띄운다. */
const LEARN_DEV = /^[A-Z]{1,2}[0-9A-F]+$/;
const learnDevs = (el) => (el?.args || []).filter((a) => LEARN_DEV.test(a) && !/^[KHE]/.test(a));
function learnBlockDevs(blk) {                                // 회로에 나오는 장치(차례대로, 겹치지 않게)
  const out = [];
  for (const row of blk?.grid?.rows || []) for (const c of [...row.cells, row.out]) if (c?.args) for (const d of learnDevs(c)) if (!out.includes(d)) out.push(d);
  return out;
}
const learnName = (dev) => { const n = typeof devName === "function" ? devName(dev) : ""; return n ? `${dev} ${n}` : dev; };
function learnPart(dev) {                                     // 장치 → 배치도의 설비 번호(-1 = 설비에 안 달린 안쪽 장치)
  const k = devKey(dev);
  return (FVMAP.L?.parts || []).findIndex((p) => (p.devs || (p.tags || []).map((t) => t.device)).some((d) => d && devKey(d) === k));
}
async function learnLayout() {                                // 배치도를 안 열어 두었어도 어느 설비인지 알 수 있게 한 번 읽는다
  if (FVMAP.L || !P.proj) return;
  let r = null; try { r = await window.pywebview.api.project_layout(); } catch (e) { /* 없음 */ }
  if (r?.ok && !FVMAP.L) { FV.layout = r.layout; FV.stamp = r.stamp || 0; FVMAP.set(r.layout); }
}
async function learnExplain(topic, question = "", to = null, shown = "") {
  if (QA.on) qaEnd();
  await openTutor();
  if (Tutor.busy) { toast("앞 해설을 만드는 중입니다 — 끝난 뒤 다시 누르세요", true); return; }
  await tutorAsk(topic, question, to, shown);
}
function learnPlace(fresh) {                                       // 사용자가 맞춘 창 자리·크기는 그대로 둔다(사용자: "창 사이즈 조절한거 그대로 유지되게") — 한 번도 맞춘 적이 없을 때만 래더 자리의 아래쪽에
  const el = $("#fioView"), st = fvSaved(), r = $("#view-ladder").getBoundingClientRect();
  if (!fresh && st.w && st.h) {
    const b = el.getBoundingClientRect();                     // 앱 창이 작아져 화면 밖으로 나갔으면 크기는 두고 안으로만 들인다
    const x = Math.max(0, Math.min(b.left, innerWidth - b.width)), y = Math.max(0, Math.min(b.top, innerHeight - b.height));
    if (x !== b.left || y !== b.top) Object.assign(el.style, { left: x + "px", top: y + "px", right: "auto", bottom: "auto" });
  } else if (r.height >= 300) {
    const h = Math.round(r.height * 0.62);
    Object.assign(el.style, { left: r.left + "px", top: r.bottom - h + "px", width: r.width + "px", height: h + "px", right: "auto", bottom: "auto" });
    fvSave();
  }
  const c = $("#ladder .cursor"), k = c?.getBoundingClientRect(), f = el.getBoundingClientRect();
  if (k && k.right > f.left && k.left < f.right && k.bottom > f.top && k.top < f.bottom) c.scrollIntoView({ block: "start", inline: "nearest" });      // 고른 자리가 창에 가릴 때만 래더를 올린다
}
/* 옮겨 간 설비를 배치도에서 한눈에(사용자: "어디부분인지 직관적으로 확인하기 힘들다" — 옅은 고리가 재료 흐름 그림 밑에 깔려 있었다):
   그 설비를 가운데에 크게(세로 9 m) · 나머지는 조금 흐리게 · 맨 위에 파란 설비 모양 + 얇은 고리 + 작은 이름표(빨강·큰 이름표는 "너무 강하잖아"). 크기는 화면 픽셀 기준이라 확대를 바꿔도 같다. 배치도를 누르거나 [강조 끄기]로 지운다. */
const LEARN_HI = { key: null, dev: "", at: 0 };
const learnHiPart = () => (LEARN_HI.key == null ? null : (FVMAP.L?.parts || []).find((p) => p.key === LEARN_HI.key) || null);
function learnShow(i, dev) {
  const p = FVMAP.L.parts[i];
  Object.assign(LEARN_HI, { key: p.key, dev, at: Date.now() });
  FVMAP.sel = i; FVMAP.focus = []; learnSeek(); FVMAP.render();
  const at = LEARN_HI.at; for (const t of [500, 1500]) setTimeout(() => { if (LEARN_HI.key === p.key && LEARN_HI.at === at) { learnSeek(); learnPaint(); } }, t);      // 창 크기·안내 글이 자리 잡은 뒤 한 번 더
}
function learnSeek() {
  const p = learnHiPart(), r = FVMAP.svg.getBoundingClientRect(); if (!p || !FVMAP.vb || !r.height) return;
  const h = 9, w = h * r.width / r.height, [x, y] = FVMAP.xy(p.x, p.z);
  FVMAP.vb = [x - w / 2, y - h / 2, w, h]; FVMAP.view();
}
function learnClear() { if (LEARN_HI.key == null) return; LEARN_HI.key = null; learnPaint(); $("#fvPart").textContent = FV_PART_HINT; }
function learnPaint() {
  const svg = FVMAP.svg, p = learnHiPart(), r = svg.getBoundingClientRect();
  $(".learn-hi", svg)?.remove(); svg.classList.toggle("learn-on", !!p);
  if (!p || !FVMAP.vb || !r.height) return;
  const u = Math.max(FVMAP.vb[2] / r.width, FVMAP.vb[3] / r.height), [x, y] = FVMAP.xy(p.x, p.z);      // u = 화면 1픽셀이 배치도에서 몇 m인가
  const t1 = `${LEARN_HI.dev} ${devName(LEARN_HI.dev)}`.trim(), t2 = p.group || p.prefab, em = (t) => [...t].reduce((n, c) => n + (c.charCodeAt(0) > 255 ? 1 : 0.62), 0);
  const R = Math.max(0.6, 17 * u), w = em(t1) * 12 * u + 16 * u, h = 22 * u, top = y - R - 6 * u - h;
  const body = $(`.part[data-part="${p.i}"] > :not(title)`, svg)?.cloneNode(true);
  if (body) body.setAttribute("class", "hi-body");
  const g = svgEl("g", { class: "learn-hi" });
  const wave = Date.now() - LEARN_HI.at < 3000 ? `<circle class="hi-wave" cx="${x}" cy="${y}" r="${R}"/>` : "";      // 옮겨 간 직후에만 두 번 퍼진다(계속 움직이면 거슬린다)
  g.innerHTML = wave + `<circle class="hi-ring" cx="${x}" cy="${y}" r="${R}"/><rect class="hi-tag" x="${x - w / 2}" y="${top}" width="${w}" height="${h}" rx="${4 * u}"/>`
    + `<text x="${x}" y="${top + 15.5 * u}" style="font-size:${12 * u}px;font-weight:600">${esc(t1)}</text>`;
  if (body) g.prepend(body);
  svg.append(g);
  $("#fvPart").innerHTML = `<b class="learn-at">지금 보는 곳: ${esc(t1)}</b><small>${esc(t2)}</small><button class="ask" data-learnoff>강조 끄기</button>`;
}
(() => {
  const render = FVMAP.render, view = FVMAP.view;             // 배치도가 다시 그려지거나 확대·이동해도 강조가 따라간다
  FVMAP.render = function (...a) { const r = render.apply(this, a); if (LEARN_HI.key != null && Date.now() - LEARN_HI.at < 5000) learnSeek(); learnPaint(); return r; };
  FVMAP.view = function (...a) { const r = view.apply(this, a); if (LEARN_HI.key != null) learnPaint(); return r; };
  let down = null;
  FVMAP.svg.addEventListener("pointerdown", (e) => { down = [e.clientX, e.clientY]; }, true);
  FVMAP.svg.addEventListener("pointerup", (e) => { if (down && e.button === 0 && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 4 && Date.now() - LEARN_HI.at > 500) learnClear(); }, true);      // 누름(끌기 말고) = 강조 끝
  document.addEventListener("click", (e) => { if (e.target.closest("[data-learnoff]")) learnClear(); });
})();
async function learnGo(dev) {
  const fresh = !fvSaved().w;                                 // 창을 맞춘 적이 없다(아래 fvToggle이 처음 자리를 저장하기 전에 본다)
  if (QA.on && typeof QADOCK !== "undefined" && !QADOCK.on) { qaDock(true); if (typeof flowPaint === "function") flowPaint(); }
  if ($("#fioView").hidden) fvToggle(true); else fvFront();
  if ($("#fioView").classList.contains("novid")) fvVideo(true);
  if ($("#fvMapBox").hidden) fvMapToggle(true);
  if (typeof HMIMAP !== "undefined" && HMIMAP.on) hmiInMap(false);      // 배치도 자리에 HMI 패널이 떠 있으면 배치도로
  if (!QA.on) learnPlace(fresh);
  await fvMapLoad();                                          // 창을 열며 따로 읽던 배치도가 나중에 와 고른 설비를 지우지 않게 끝까지 기다린다
  const i = learnPart(dev), p = FVMAP.L?.parts?.[i];
  if (!p) { toast(`${learnName(dev)} — 이어진 Factory IO 설비를 찾지 못했습니다`, true, 5000); return; }
  learnShow(i, dev);
  const r = await camGoPart(FVMAP, p);
  if (r && !r.ok) toast(`배치도에 ${learnName(dev)}의 자리를 표시했습니다. Factory IO 카메라는 옮기지 못했습니다 — ${P.proj?.mapping?.opc_tags?.length ? "OPC로 붙은 장면이라 앱이 카메라를 바꿀 수 없습니다. Factory IO 화면에서 마우스로 돌려 보세요" : r.error || "Factory IO 연결을 확인하세요"}`, true, 8000);
}
$("#ladder").addEventListener("contextmenu", async (e) => {
  if (DS.eatMenu) return;                                     // 오른쪽 단추로 끌어 스크롤한 것
  const c = cellFromEvent(e); if (!c) return;
  e.preventDefault();
  const s = selRange(), inSel = s?.blocks && c.b >= s.blocks[0] && c.b <= s.blocks[1];      // 여러 회로를 골라 둔 범위 안이면 그 범위를 통째로
  const blocks = inSel ? L.doc.blocks.slice(s.blocks[0], s.blocks[1] + 1) : null;
  if (!inSel) setCur(c.b, c.y, c.x, false);
  const x = e.clientX, y = e.clientY, blk = L.doc.blocks[c.b], el = inSel ? null : elemAtCursor(), items = [], end = QA.on ? " (QA를 끝내고 AI 해설로)" : "";
  await learnLayout();
  for (const [d, n] of learnCmts(el?.args)) items.push({ note: `${d} — ${n}` });      // 잘린 주석 전체
  if (inSel) {
    const a = blocks[0], z = blocks[blocks.length - 1];
    if (blocks.some((k) => k.dirty || k.first == null)) items.push({ note: "고친 회로는 변환(F4)한 뒤 설명할 수 있습니다" });
    else items.push({ label: `고른 회로 ${blocks.length}개 자세히 설명${end}`, run: () => { P.sel = a.first; learnExplain("detail", `고른 회로 ${blocks.length}개(스텝 ${a.step}부터)를 이어서 자세히 설명해 줘`, z.first, `고른 회로 ${blocks.length}개 자세히 설명 — 스텝 ${a.step}부터`); } });
  } else if (P.sel == null) items.push({ note: "고친 회로는 변환(F4)한 뒤 설명할 수 있습니다" });
  else {
    const first = P.sel, at = (fn) => () => { P.sel = first; fn(); };
    if (el) { const t = el.t === "c" ? `${el.args.join(" ")} 접점` : [el.op, ...el.args].join(" ");      /* 격자의 접점은 OR·AND도 LD로 적혀 있다 — 명령 이름은 쓰지 않는다 */ items.push({ label: `'${t}' 자세히 설명${end}`, run: at(() => learnExplain("detail", `이 회로 안의 명령 '${t}'를 중심으로 자세히 설명해 줘 — 이 명령의 뜻, 여기서 하는 일, 이 장치가 실제 공장의 무엇인지`, null, `'${t}' 자세히 설명${blk.step != null ? ` — 스텝 ${blk.step}` : ""}`)) }); }
    items.push({ label: `이 회로 자세히 설명${blk.step != null ? ` — 스텝 ${blk.step}` : ""}${end}`, run: at(() => learnExplain("detail")) });
    items.push({ label: "지금 왜 켜졌나 / 안 켜지나", run: at(() => learnExplain("why")) });
  }
  const all = inSel ? [...new Set(blocks.flatMap(learnBlockDevs))] : [...new Set([...learnDevs(el), ...learnBlockDevs(blk.grid ? blk : L.doc.blocks.slice(c.b).find((k) => k.grid))])];
  const seen = new Set(), go = all.filter((d) => { const i = learnPart(d); if (i < 0 || seen.has(d)) return false; seen.add(d); return true; }).slice(0, 8);
  items.push(...(go.length ? [{ note: "Factory IO에서 보기" }, ...go.map((d) => ({ label: learnName(d), run: () => learnGo(d) }))]
    : [{ note: FVMAP.L ? "이 자리에는 Factory IO 설비에 이어진 장치가 없습니다" : "이어진 Factory IO 장면이 없습니다" }]));
  ctxMenu(x, y, items);
});
/* 잘린 주석 전체 보기(사용자: "주석이 잘릴때는 우클릭하거나 마우스 hover가 되면 전체 주석이 다 보이도록"):
   접점·코일에 마우스를 올리면 그 명령의 장치마다 주석 전체를 — 주석이 안 잘리고 다 보이는 자리에는 띄우지 않는다(비교·MOV는 주석을 그리지 않으므로 늘). 우클릭하면 메뉴 맨 위에. */
const learnCmts = (args) => [...new Set(args || [])].map((a) => [a, devName(a)]).filter(([, n]) => n);
(() => {
  const tip = document.createElement("div"); tip.className = "ld-tip"; tip.hidden = true; document.body.append(tip);
  let cur = null, timer = 0;
  const hide = () => { clearTimeout(timer); cur = null; tip.hidden = true; };
  $("#ladder").addEventListener("pointerover", (e) => {
    const el = e.target.closest(".el"); if (el === cur) return;
    hide(); if (!el || e.buttons) return;
    const c = $(".cmt", el), list = learnCmts((el.dataset.args || "").split(" "));
    if (!list.length || (c && !c.textContent.endsWith("…") && list.length === 1)) return;
    cur = el;
    timer = setTimeout(() => {
      if (cur !== el || !el.isConnected || $(".ctx-menu")) return;
      tip.innerHTML = list.map(([d, n]) => `<div><b>${esc(d)}</b> ${esc(n)}</div>`).join(""); tip.hidden = false;
      const r = el.getBoundingClientRect(), t = tip.getBoundingClientRect();
      tip.style.left = Math.max(4, Math.min(r.left + r.width / 2 - t.width / 2, innerWidth - t.width - 4)) + "px";
      tip.style.top = (r.top - t.height - 4 > 4 ? r.top - t.height - 4 : r.bottom + 4) + "px";
    }, 200);
  });
  $("#ladder").addEventListener("pointerleave", hide);
  addEventListener("pointerdown", hide, true); addEventListener("wheel", hide, { capture: true, passive: true }); addEventListener("keydown", hide, true);
})();
