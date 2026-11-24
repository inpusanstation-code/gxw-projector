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
  box.innerHTML = toks.map((t) => `<span class="mchip" data-mention="${MENTION.reg.get(t)}" title="누르면 배치도가 이 설비로 갑니다">${esc(t.slice(2, -1))}<button data-mdel="${esc(t)}" title="이 언급 빼기">✕</button></span>`).join("")
    + (toks.length ? `<small>언급한 설비 ${toks.length}개 — 보낼 때 AI에게 이 설비의 종류·자리·장치가 같이 갑니다</small>` : "");
}
async function mentionAdd(list) {                               // 배치도 우클릭 → 입력칸의 커서 자리에 언급을 넣는다
  list = (Array.isArray(list) ? list : [list]).filter((i) => FVMAP.L?.parts?.[i]);
  if (!list.length) return;
  if ($("#tutorPane").hidden && typeof openTutor === "function") await openTutor();
  const input = $("#tutorInput"), toks = list.map(mentionToken).filter((t) => t && !input.value.includes(t));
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
  const rows = toks.map((t) => {
    const p = FVMAP.L?.parts?.[MENTION.reg.get(t)]; if (!p) return `- ${t}: (배치도에서 찾지 못함)`;
    const tags = (p.tags || []).map((x) => `${x.device || "(매핑 안 됨)"} ${x.name}`).join(", ") || "태그 없음";
    return `- ${t}: 종류 ${p.prefab} · 자리 (x ${p.x}, z ${p.z}) · 장치: ${tags}`;
  });
  return "\n\n[사용자가 배치도에서 짚어 언급한 설비 — 글의 @[이름]이 가리키는 것이다. 이 설비를 두고 하는 말이니 다른 설비와 헷갈리지 말 것]\n" + rows.join("\n");
}
function mentionLinks(html) {                                   // esc()를 거친 글에서 @[이름]을 링크로
  for (const [t, i] of MENTION.reg) { const e = esc(t); if (html.includes(e)) html = html.split(e).join(`<a class="mention" data-mention="${i}" title="누르면 배치도가 이 설비로 갑니다">@${esc(t.slice(2, -1))}</a>`); }
  return html;
}
(function mentionInit() {
  const input = $("#tutorInput"); if (!input) return;
  input.addEventListener("input", mentionPaint);
  document.addEventListener("click", (e) => {
    const del = e.target.closest("[data-mdel]");
    if (del) { const t = del.dataset.mdel; input.value = input.value.split(t).join("").replace(/ {2,}/g, " "); mentionPaint(); e.stopPropagation(); return; }
    const m = e.target.closest("[data-mention]");
    if (m) { e.preventDefault(); mentionGo(+m.dataset.mention); }
  });
})();
