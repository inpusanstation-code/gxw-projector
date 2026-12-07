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
async function learnExplain(topic, question = "", to = null) {
  if (QA.on) qaEnd();
  await openTutor();
  if (Tutor.busy) { toast("앞 해설을 만드는 중입니다 — 끝난 뒤 다시 누르세요", true); return; }
  await tutorAsk(topic, question, to);
}
function learnPlace() {                                       // 래더(위) · Factory IO(아래) · 해설(오른쪽)이 한눈에 — 창이 화면 밖이나 래더 위에 있던 것을 래더 자리의 아래쪽으로
  const r = $("#view-ladder").getBoundingClientRect(); if (r.height < 300) return;
  const h = Math.round(r.height * 0.62);
  Object.assign($("#fioView").style, { left: r.left + "px", top: r.bottom - h + "px", width: r.width + "px", height: h + "px", right: "auto", bottom: "auto" });
  const c = $("#ladder .cursor"); c?.scrollIntoView({ block: "start", inline: "nearest" });
}
async function learnGo(dev) {
  if (QA.on && typeof QADOCK !== "undefined" && !QADOCK.on) { qaDock(true); if (typeof flowPaint === "function") flowPaint(); }
  if ($("#fioView").hidden) fvToggle(true);
  if ($("#fioView").classList.contains("novid")) fvVideo(true);
  const small = !QA.on && $("#view-ladder").getBoundingClientRect().height < 900;      // 창이 작으면 배치도를 접고 영상을 크게(카메라를 못 옮기면 다시 편다)
  if ($("#fvMapBox").hidden !== small) fvMapToggle(!small);
  if (typeof HMIMAP !== "undefined" && HMIMAP.on) hmiInMap(false);      // 배치도 자리에 HMI 패널이 떠 있으면 배치도로
  if (!QA.on) learnPlace();
  if (small) await learnLayout(); else await fvMapLoad();                                          // 창을 열며 따로 읽던 배치도가 나중에 와 고른 설비를 지우지 않게 끝까지 기다린다
  const i = learnPart(dev), p = FVMAP.L?.parts?.[i];
  if (!p) { toast(`${learnName(dev)} — 이어진 Factory IO 설비를 찾지 못했습니다`, true, 5000); return; }
  const seek = () => {                                        // 배치도에서 그 설비가 크게(가로 18 m) 가운데 오게
    if (!FVMAP.vb || !FVMAP.L?.parts?.[i]) return;
    const k = Math.min(1, 18 / FVMAP.vb[2]); FVMAP.vb[2] *= k; FVMAP.vb[3] *= k;
    FVMAP.select(i, true); FVMAP.setFocus([i], [dev]);
  };
  seek();
  for (const t of [600, 1500, 3000]) setTimeout(() => { if (FVMAP.sel == null) seek(); }, t);      // 창을 막 열었으면 배치도·흐름이 뒤늦게 다시 그려져 고른 것이 풀린다
  const r = await camGoPart(FVMAP, p);
  if (small && !r?.ok) { fvMapToggle(true); await fvMapLoad(); seek(); }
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
  if (inSel) {
    const a = blocks[0], z = blocks[blocks.length - 1];
    if (blocks.some((k) => k.dirty || k.first == null)) items.push({ note: "고친 회로는 변환(F4)한 뒤 설명할 수 있습니다" });
    else items.push({ label: `고른 회로 ${blocks.length}개 자세히 설명${end}`, run: () => { P.sel = a.first; learnExplain("detail", `고른 회로 ${blocks.length}개(스텝 ${a.step}부터)를 이어서 자세히 설명해 줘`, z.first); } });
  } else if (P.sel == null) items.push({ note: "고친 회로는 변환(F4)한 뒤 설명할 수 있습니다" });
  else {
    const first = P.sel, at = (fn) => () => { P.sel = first; fn(); };
    if (el) { const t = el.t === "c" ? `${el.args.join(" ")} 접점` : [el.op, ...el.args].join(" ");      /* 격자의 접점은 OR·AND도 LD로 적혀 있다 — 명령 이름은 쓰지 않는다 */ items.push({ label: `'${t}' 자세히 설명${end}`, run: at(() => learnExplain("detail", `이 회로 안의 명령 '${t}'를 중심으로 자세히 설명해 줘 — 이 명령의 뜻, 여기서 하는 일, 이 장치가 실제 공장의 무엇인지`)) }); }
    items.push({ label: `이 회로 자세히 설명${blk.step != null ? ` — 스텝 ${blk.step}` : ""}${end}`, run: at(() => learnExplain("detail")) });
    items.push({ label: "지금 왜 켜졌나 / 안 켜지나", run: at(() => learnExplain("why")) });
  }
  const all = inSel ? [...new Set(blocks.flatMap(learnBlockDevs))] : [...new Set([...learnDevs(el), ...learnBlockDevs(blk.grid ? blk : L.doc.blocks.slice(c.b).find((k) => k.grid))])];
  const seen = new Set(), go = all.filter((d) => { const i = learnPart(d); if (i < 0 || seen.has(d)) return false; seen.add(d); return true; }).slice(0, 8);
  items.push(...(go.length ? [{ note: "Factory IO에서 보기" }, ...go.map((d) => ({ label: learnName(d), run: () => learnGo(d) }))]
    : [{ note: FVMAP.L ? "이 자리에는 Factory IO 설비에 이어진 장치가 없습니다" : "이어진 Factory IO 장면이 없습니다" }]));
  ctxMenu(x, y, items);
});
