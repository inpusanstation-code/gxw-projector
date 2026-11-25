/* 배치도의 설비를 QA 채팅에 '언급'으로 보내기(사용자: "배치도에서 설비를 선택해서 우클릭으로 qa 채팅창에 쉽게 언급하게 링크로 보낼 수 있게 … 채팅창에서 해당 장비에 대해 이야기").
   배치도(Factory IO 화면 창)에서 설비를 우클릭 → [QA 채팅에 언급] → 입력칸의 커서 자리에 `@[이름]`이 들어가고 입력칸 위에 칩이 생긴다(칩을 누르면 배치도가 그 설비로, ✕는 글에서도 뺀다).
   보낼 때(items.js qaAgentAsk가 mentionDetail을 부른다) 글에 남아 있는 언급마다 그 설비의 종류·자리·장치(이름)를 글 끝에 붙여 AI가 어느 설비인지 정확히 안다.
   기록의 '나' 줄에서는 `@[이름]`이 링크가 된다(mentionLinks — 누르면 배치도가 그 설비로). 한 번 언급한 설비는 이 세션 동안 기억한다(대기에 올린 글이 나중에 가도 풀리게). */
const MENTION = { reg: new Map() };                             // 토큰 "@[이름]" → 설비 번호(배치도의 parts 순서)
function mentionLabel(p) {
  const t = (p.tags || []).map((x) => x.name || "").find(Boolean) || "";
  const area = t.includes(" | ") ? t.split(" | ")[0] : "";
  let s = (p.group || area || t || p.prefab || "설비").replace(/[\[\]\n]/g, " ").trim().slice(0, 40);
  if (!area && !p.group && t && (p.tags || []).length > 1) s = `${p.prefab} · ${s}`.slice(0, 40);      // 태그 이름 하나로는 어느 설비인지 모호할 때 종류를 앞에
  return s;
}
function mentionToken(i) {
  const p = FVMAP.L?.parts?.[i]; if (!p) return null;
  let tok = `@[${mentionLabel(p)}]`;
  if (MENTION.reg.has(tok) && MENTION.reg.get(tok) !== i) tok = `@[${mentionLabel(p)} #${i}]`;      // 같은 이름의 다른 설비
  MENTION.reg.set(tok, i);
  return tok;
}
function mentionIn(text) { return [...MENTION.reg.keys()].filter((t) => (text || "").includes(t)); }
function mentionPaint() {
  const input = $("#tutorInput");
  let box = $("#tutorMentions");
  if (!box) { box = document.createElement("div"); box.id = "tutorMentions"; box.className = "tutor-mentions"; input.before(box); }
  const toks = mentionIn(input.value);
  box.hidden = !toks.length;
  const flows = toks.filter((t) => MENTION.reg.get(t)?.flow != null).length, parts = toks.length - flows;
  box.innerHTML = toks.map((t) => mentionAttr(t, "mchip", `${esc(t.slice(2, -1))}<button data-mdel="${esc(t)}" title="이 언급 빼기">✕</button>`)).join("")
    + (toks.length ? `<small>${[parts ? `언급한 설비 ${parts}개` : "", flows ? `흐름 ${flows}개` : ""].filter(Boolean).join(" · ")} — 보낼 때 AI에게 ${flows ? "흐름의 차례·단계" : ""}${flows && parts ? "와 " : ""}${parts ? "설비의 종류·자리·장치" : ""}가 같이 갑니다</small>` : "");
}
/* 흐름도 언급(사용자: "각 흐름 중 선택해서 우클릭하면 qa 채팅창으로 보내서 AI에게 피드백이나 요청사항을 수월하게") — 값이 {flow: 줄 번호}(flow_lines의 line = 0 본 흐름 · n 병렬 줄 n) */
function mentionAttr(t, cls, inner) {                           // 칩·기록의 링크 하나 — 설비면 data-mention, 흐름이면 data-mflow
  const v = MENTION.reg.get(t);
  return v?.flow != null ? `<${cls === "mention" ? "a" : "span"} class="${cls} mflow" data-mflow="${v.flow}" title="누르면 배치도가 이 흐름만 보여 줍니다">${inner}</${cls === "mention" ? "a" : "span"}>`
    : `<${cls === "mention" ? "a" : "span"} class="${cls}" data-mention="${mentionFirst(v)}" title="누르면 배치도가 이 설비로 갑니다">${inner}</${cls === "mention" ? "a" : "span"}>`;
}
async function mentionFlow(line) {                              // 흐름 띠의 칩 우클릭 → 입력칸에 @[흐름: 이름]
  const l = (typeof MV !== "undefined" ? MV.lines || [] : []).find((x) => x.line === line); if (!l) return;
  let tok = `@[흐름: ${l.name.replace(/[\[\]\n]/g, " ").slice(0, 50)}]`;
  if (MENTION.reg.has(tok) && MENTION.reg.get(tok)?.flow !== line) tok = tok.slice(0, -1) + ` #${line}]`;
  MENTION.reg.set(tok, { flow: line });
  await mentionInsert([tok]);
  toast(`QA 입력칸에 넣었습니다: 흐름 ${l.name}`, false, 2500);
}
function mentionFlowGo(line) {
  if (typeof MV === "undefined") return;
  if (!MV.flow) { MV.flow = true; lsSet("gx_map_flow", "1"); if (typeof mvButtons === "function") mvButtons(); }
  MV.sel = line; if (typeof mvFlowLoad === "function") mvFlowLoad(!MV.lines);
}
function mentionFlowText(t, line) {                             // AI에게: 이름 · 설계의 어느 줄 · 부품이 타고 가는 차례 · 지금 단계 · 단계 목록
  const l = (MV?.lines || []).find((x) => x.line === line), P = FVMAP.L?.parts || [];
  if (!l) return `- ${t}: (흐름을 찾지 못함 — 줄 ${line})`;
  const nm = (i) => (P[i]?.tags?.[0]?.name || P[i]?.group || P[i]?.prefab || "?").split(" | ")[0];
  const q = QA.st?.lines?.[line], steps = (q?.zones || []).flatMap((z) => z.steps || []);
  return `- ${t}: '${l.name}' — 설계의 ${line === 0 ? "본 흐름(최상위 steps)" : `병렬 줄 lines.${line - 1}`}${l.user ? " · 사용자가 직접 고친 차례" : ""}\n`
    + `  부품이 타고 가는 차례: ${l.parts.map(nm).join(" → ")}\n`
    + (q ? `  지금: ${q.k}/${q.n}단계 '${q.step || ""}'${q.secs != null ? ` (${Math.round(q.secs)}초째)` : ""} · 완료 ${q.done ?? 0}번\n` : "")
    + (steps.length ? `  단계: ` + steps.slice(0, 30).map((s) => `${s.k}) ${s.name || ""} [${(s.outs || []).join(", ") || "켜는 것 없음"} → ${s.wait || ""}]`).join(" / ") : "");
}
async function mentionAdd(list) {                               // 배치도 우클릭 → 입력칸의 커서 자리에 언급을 넣는다
  list = (Array.isArray(list) ? list : [list]).filter((i) => FVMAP.L?.parts?.[i]);
  if (!list.length) return;
  await mentionInsert(list.map(mentionToken));
}
const mentionFirst = (v) => (Array.isArray(v) ? v[0] : v);      // 언급 하나가 설비 여럿(셀 1·2)을 가리킬 수 있다 — AI 보고의 링크에서 온 것
async function mentionInsert(toks) {                             // 글 조각들을 입력칸의 커서 자리에(이미 든 것은 빼고)
  if ($("#tutorPane").hidden && typeof openTutor === "function") await openTutor();
  const input = $("#tutorInput");
  toks = toks.filter((t) => t && !input.value.includes(t));
  if (toks.length) {
    const a = input.selectionStart ?? input.value.length, b = input.selectionEnd ?? a, v = input.value;
    const ins = (a > 0 && !/\s$/.test(v.slice(0, a)) ? " " : "") + toks.join(" ") + " ";
    input.value = v.slice(0, a) + ins + v.slice(b);
    input.selectionStart = input.selectionEnd = a + ins.length;
    if (typeof syncClear === "function") syncClear(input);
  }
  mentionPaint(); input.focus();
}
function mentionGo(i) {                                         // 칩·기록의 링크 → 배치도와 화면이 그 설비로
  if (!FVMAP.L?.parts?.[i]) { toast("배치도가 열려 있지 않습니다 — [Factory IO 화면]에서 배치도를 여세요", true, 4000); return; }
  FVMAP.select(i, true);
  if (typeof camGoPart === "function" && typeof camAuto === "function" && camAuto()) camGoPart(FVMAP, FVMAP.L.parts[i]);
}
function mentionDetail(text) {                                  // 보낼 글에 든 언급 → AI에게 붙일 글("" = 없음)
  const toks = mentionIn(text); if (!toks.length) return "";
  const one = (t, i) => {
    const p = FVMAP.L?.parts?.[i]; if (!p) return `- ${t}: (배치도에서 찾지 못함)`;
    const tags = (p.tags || []).map((x) => `${x.device || "(매핑 안 됨)"} ${x.name}`).join(", ") || "태그 없음";
    return `- ${t}: 종류 ${p.prefab} · 자리 (x ${p.x}, z ${p.z}) · 장치: ${tags}`;
  };
  const pt = toks.filter((t) => MENTION.reg.get(t)?.flow == null), ft = toks.filter((t) => MENTION.reg.get(t)?.flow != null);
  const rows = pt.flatMap((t) => { const v = MENTION.reg.get(t); return Array.isArray(v) ? v.map((i, n) => one(`${t} (${n + 1}/${v.length})`, i)) : [one(t, v)]; });
  return (rows.length ? "\n\n[사용자가 배치도에서 짚어 언급한 설비 — 글의 @[이름]이 가리키는 것이다. 이 설비를 두고 하는 말이니 다른 설비와 헷갈리지 말 것]\n" + rows.join("\n") : "")
    + (ft.length ? "\n\n[사용자가 흐름 띠에서 짚어 언급한 흐름 — 글의 @[흐름: 이름]이 가리키는 줄이다. 그 줄(설계의 그 줄 · 그 줄의 단계·설비)을 두고 하는 말이니 다른 줄과 헷갈리지 말 것]\n" + ft.map((t) => mentionFlowText(t, MENTION.reg.get(t).flow)).join("\n") : "");
}
function mentionLinks(html) {                                   // esc()를 거친 글에서 @[이름]을 링크로
  for (const [t] of MENTION.reg) { const e = esc(t); if (html.includes(e)) html = html.split(e).join(mentionAttr(t, "mention", `@${esc(t.slice(2, -1))}`)); }
  return html;
}
(function mentionInit() {
  const input = $("#tutorInput"); if (!input) return;
  input.addEventListener("input", mentionPaint);
  document.addEventListener("click", (e) => {
    const del = e.target.closest("[data-mdel]");
    if (del) { const t = del.dataset.mdel; input.value = input.value.split(t).join("").replace(/ {2,}/g, " "); mentionPaint(); e.stopPropagation(); return; }
    const f = e.target.closest("[data-mflow]");
    if (f) { e.preventDefault(); mentionFlowGo(+f.dataset.mflow); return; }
    const m = e.target.closest("[data-mention]");
    if (m) { e.preventDefault(); mentionGo(+m.dataset.mention); }
  });
  document.addEventListener("contextmenu", (e) => {             // 흐름 띠: 칩(전체 말고) · 고른 흐름의 이름 줄 → QA 입력칸에 흐름 언급
    const c = e.target.closest("#mvFlowBar [data-flsel]:not([data-flsel='all']), #mvFlowBar .fl-row b");
    if (!c) return;
    const line = c.dataset.flsel != null ? +c.dataset.flsel : (typeof MV !== "undefined" ? MV.sel : null);
    if (line == null || Number.isNaN(line)) return;
    e.preventDefault(); e.stopPropagation(); mentionFlow(line);
  }, true);
})();
