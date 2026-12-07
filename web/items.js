/* 아이템 추적 QA (사용자: "아이템의 흐름 자체를 추적 … 특정 아이템을 클릭해서 그 아이템과 관련된 문제를 지적하면 그에 맞춰 고치게 — 설비를 일일이 클릭해 봐야 제대로 하지도 못한다")
   Factory IO는 아이템 위치를 알려 주지 않는다 → 파이썬(itemtrack.py)이 센서가 바뀐 순간으로 "아이템 #3은 A 센서를 지나 B 센서 앞"을 추정해 qa_state의 items로 준다.
   · 배치도: 아이템 = 주황 점(멈춘 것은 빨강) — 누르면 그 아이템을 짚는다(LayoutMap.setItems / cb.onItem)
   · Factory IO 화면: 그림을 그냥 누르면 그 자리(카메라 자리로 어림)에 가장 가까운 아이템, 없으면 가장 가까운 설비(qa_click) — 누른 자리 주변 그림도 AI에게 간다
   · 짚으면 '지금 할 일'에 그 아이템 카드: 지나온 센서 · 멈춘 구간 · [이 아이템 문제를 AI에게 고치게] — 입력칸에 적은 글은 그 아이템의 문제로 간다
   AI에게는 qa_item이 만든 글(지나온 길 · 멈춘 구간 · 그 구간의 단계 · 곁 설비의 지금 ON/OFF)이 간다 → 래더(설계) + Factory IO 설비 설정을 고친다. */
QA.item = null;                                              // 짚은 아이템 번호
QA.click = null;                                             // 화면에서 누른 자리 {u, v} — 다음 질문에 그 주변 그림을 붙인다

/* 카메라가 짚은 아이템을 위에서 따라간다(사용자: "카메라는 아이템을 위에서 찍는 구도로 따라가게 할 수는 없나?").
   Factory IO의 카메라는 밖에서 자유롭게 못 움직인다 → 아이템의 어림 자리에 가장 가까운 **저장된 구역 카메라의 '위에서'(t)**로 바꾼다 — 구역이 바뀔 때만 넘어간다.
   구역 카메라(방향마다 저장)가 없으면 가장 가까운 저장 카메라로. */
function qaFollowOn() { return lsGet("gx_item_follow") !== "0"; }
function qaFollowCam(it, force) {
  const L = FVMAP.L; if (!L?.cameras?.length || !qaFollowOn()) return;
  const a = FVMAP.partOf(it.at.dev) || (it.next && FVMAP.partOf(it.next.dev)), b = (it.next && FVMAP.partOf(it.next.dev)) || a;
  if (!a) return;
  const p = { x: a.x + (b.x - a.x) * it.frac, z: a.z + (b.z - a.z) * it.frac };
  const hasSeg = L.cameras.some((c) => /^TOP S/.test(c.name));
  if ((camTopOld(L) || !hasSeg) && !TOPCAM.askedOld) { TOPCAM.askedOld = true; setTimeout(() => camTopMake(L.path, true), 50); }   // 예전 높이이거나 구간 카메라가 없다 → 다시 만들지 한 번 묻는다
  // **아이템이 있는 구간의 카메라**(TOP S줄-번호): 지난 센서와 다음 센서가 둘 다 들어오는 구도 → 그 사이의 아이템이 화면 안에 있다
  const tag = `TOP S${it.line}-${String(it.idx).padStart(2, "0")} `;
  let cam = L.cameras.findIndex((c) => c.name.startsWith(tag));
  if (cam < 0) cam = camTopOf(L, p);                         // 구간 카메라가 없으면 가장 가까운 설비 위 카메라
  if (cam < 0) {
    let best = -1, bd = 1e9;
    L.cameras.forEach((c, i) => { if (camIsVar(c)) return; const d = (c.x - p.x) ** 2 + (c.z - p.z) ** 2; if (d < bd) { bd = d; best = i; } });
    if (best < 0) return;
    const k = camVar(L.cameras[best].name), top = k ? camFind(L, k.n, "t") : -1;
    cam = top >= 0 ? top : best;
  }
  const now = Date.now();
  if (cam !== MAPVIEW.cam && (force || now - (QA.followAt || 0) > 1500)) { QA.followAt = now; fioCamera(cam, true); }
}
/* 배치도 오른쪽의 아이템 목록(사용자: "배치도에서 겹쳐 있을 때 누르기가 힘들다") — 멈춘 것 먼저, 누르면 그 아이템을 짚는다 */
(function () {
  const svg = $("#fvMap"), row = document.createElement("div"), list = document.createElement("div");
  row.className = "fv-maprow"; list.className = "fv-items view-scroll"; list.id = "fvItems"; list.hidden = true;
  svg.replaceWith(row); row.append(svg, list);
  list.addEventListener("click", (e) => { const b = e.target.closest("[data-qaitem]"); if (b) qaPickItem(+b.dataset.qaitem); });
  list.addEventListener("change", (e) => { const c = e.target.closest("[data-qaitemauto]"); if (c) { lsSet("gx_item_auto", c.checked ? "1" : "0"); list.dataset.h = ""; } });
})();
function qaItemListPaint(items) {
  // 아이템 목록 = **나온 아이템 하나하나의 상태와 자리**(사용자: "멈춘 장비를 보여주지 말고 나온 아이템의 상태와 위치를 따라가게") — 번호(나온 순서)대로 제자리에 두고,
  // 줄(순서 회로)이 만들어 보이는 가짜 아이템(synthetic)은 넣지 않는다(멈춘 줄은 상황판이 보여 준다).
  items = items.filter((it) => !it.synthetic);
  const el = $("#fvItems"), live = QA.on ? items.filter((it) => !it.done) : [], fin = QA.on ? items.filter((it) => it.done && !it.merged) : [], mer = QA.on ? items.filter((it) => it.merged) : [];
  const short = (x) => esc(((x || {}).name || "").split(" | ").pop() || (x || {}).dev || "");
  const html = !live.length && !fin.length && !mer.length ? "" : `<div class="fi-head">아이템 ${live.length}개${live.some((x) => x.stuck && !x.lost) ? ` · <b>멈춤 ${live.filter((x) => x.stuck && !x.lost).length}</b>` : ""}${live.some((x) => x.lost) ? ` · <span class="fi-lostn" title="순서 회로가 컨베이어를 계속 돌리는데 다음 센서에 안 닿음 — 화면에 없을 수 있습니다">없을 수 있음 ${live.filter((x) => x.lost).length}</span>` : ""}${fin.length ? ` · <span class="fi-ok">완료 ${fin.length}</span>` : ""}</div>`
    + `<label class="fi-auto" title="멈춘 아이템이 생기면 AI가 스스로 원인을 찾아 고치고(래더 + Factory IO 설비 설정) 처음부터 다시 돌립니다 — 같은 구간은 ${QA_ITEM_MAX}번까지"><input type="checkbox" data-qaitemauto ${qaItemAutoOn() ? "checked" : ""}> 멈추면 AI가 자동으로 고치기</label>`
    + [...live].sort((a, b) => a.id - b.id).map((it) => {
      const sec = Math.round(it.secs), st = it.state || (it.stuck ? "stopped" : it.next ? "moving" : "waiting");
      const what = st === "lost" ? `보이지 않을 수 있음 · ${sec}초` : st === "stopped" ? `${sec}초째 서 있음` : st === "waiting" ? `다음 구간을 기다림 · ${sec}초` : `가는 중 · ${sec}초`;
      const where = it.next ? `${short(it.at)} → ${short(it.next)} 사이` : `${short(it.at)}까지 옴`;
      const pos = it.pos || [it.idx, 1], pct = Math.round(100 * Math.min(1, (pos[0] + (it.next ? it.frac || 0 : 0)) / pos[1]));
      const tip = `아이템 #${it.id} — 지금 구간: ${it.line_name}${it.lost_why ? `\n${it.lost_why}` : ""}${(it.path || []).length ? `\n지나온 구간: ${it.path.join(" → ")}` : ""}\n나온 지 ${Math.round(it.age)}초\n누르면 이 아이템을 짚고 화면이 따라갑니다`;
      return `<button class="fi fi-${st}${it.id === QA.item ? " sel" : ""}" data-qaitem="${it.id}" title="${esc(tip)}"><span class="fi-n">${it.id}</span><span class="fi-t"><b class="fi-st">${what}</b><small>${where}</small><small class="fi-line">${esc(it.line_name)}</small><i class="fi-bar"><i style="width:${pct}%"></i></i></span></button>`;
    }).join("")
    + fin.map((it) => `<div class="fi done"><span class="fi-n">✓</span><span class="fi-t">#${it.id} 완료<small>${esc(it.line_name)} · 공정의 끝 지점까지 감</small></span></div>`).join("")
    + mer.map((it) => `<div class="fi merged"><span class="fi-n">→</span><span class="fi-t">#${it.id} 본 흐름으로 넘어감<small>${esc(it.line_name)}의 끝 — 아직 완료가 아닙니다</small></span></div>`).join("");
  if (el.dataset.h !== html) { el.dataset.h = html; el.innerHTML = html; }
  if (el.hidden !== !html) { el.hidden = !html; if (typeof qaDockFit === "function") qaDockFit(); }
}
/* 멈추면 AI가 스스로(사용자: "아이템이 멈추면 AI가 자동으로 문제점을 파악하게 만들어서 수정하도록"):
   멈춘 아이템이 생기면 그 아이템을 짚어 AI에게 묻고, 수정안이 오면 바로 적용해 처음부터 다시 돌린다. 같은 구간(줄 + 다음 센서)은 QA_ITEM_MAX번까지 —
   지난 시도(진단·고친 것)를 다음 질문에 같이 줘서 같은 것을 되풀이하지 않게 한다. 그래도 안 풀리면 멈추고 사용자에게 알린다. */
const QA_ITEM_MAX = 3;
QA.itemTries = {};                                           // 구간 열쇠 → [{cause, summary, applied}]
function qaItemAutoOn() { return lsGet("gx_item_auto") !== "0"; }      // 기본 켬(사용자: "AI 연결하면 당연히 기본으로 체크돼 있는 게 정상") — 사용자가 직접 끈 것("0")만 끔
function qaItemKey(it) { return `${it.line}:${it.next ? it.next.dev : "end"}`; }
function qaItemTried(plan, applied) {                        // app.js가 부른다: 수정안을 적용했거나(applied) 적용할 것이 없었다
  const k = QA.itemKey; if (!k) return;
  (QA.itemTries[k] ||= []).push({ cause: String(plan?.cause || "").slice(0, 500), summary: String(plan?.summary || "").slice(0, 500) || "(적용할 수정을 내지 못함)", applied });
  QA.itemKey = null; QA.itemAuto = false; QA.autoAt = Date.now();
  if (applied) QA.phaseBase = null;                          // 고쳤다 — 이 단계의 성공 횟수는 다시 센다
  if (applied) { QA.item = null; QA.itemInfo = null; FVMAP.setFocus([]); }      // 처음부터 다시 돌린다 — 아이템도 새로
}
function qaItemTriesText(k) {
  const t = (QA.itemTries[k] || []).slice(-3); if (!t.length) return "";
  return "\n[앞서 적용했지만 풀리지 않은 수정 — 이 구간에서]\n" + t.map((x, i) => `  ${i + 1}) 진단: ${x.cause || "-"}\n     고친 것: ${x.summary || "-"}`).join("\n")
    + "\n→ 위 진단은 틀렸을 가능성이 높다. 같은 것을 다시 내지 말고 다른 원인을 찾을 것.";
}
// ---- AI 자율 QA: AI가 조작 창구를 직접 쥐고 끝까지 돌 때까지 스스로(사용자: "앱에서 연결된 AI가 … 스스로 하게끔") — 도는 동안 다른 자동 고치기는 쉰다
const AGENT = { on: false, n: 0, timer: null };
const AGENT_KIND = { say: "AI", tool: "도구", result: "보고", error: "오류", info: "알림", me: "나", did: "한 일" };
/* AI의 말·보고를 읽기 좋게(사용자: "보고를 가독성 있게 명료하게 핵심만"): 첫 줄(결론)은 굵게, "머리말:" 줄은 작은 표지 + 내용, "- " 줄은 들여 쓴 점, **굵게**는 굵게(기호는 지움) */
/* "…"라고 적어 주세요 → [승인 · 실행](사용자: "뭔가를 써 달라고 하지 말고 옆에 승인 버튼을 별도로 달아서 유저가 누르면 해당 프롬프트가 입력되고 실행되도록"):
   AI가 사용자에게 시킬 말을 따옴표로 적고 "라고 적어/말해/입력해/시켜 주세요"로 끝내면, 그 요청 글을 칩으로 보이고 옆에 단추 — 누르면 채팅 칸에 적고 Enter와 같이 보낸다(AI가 하는 중이면 대기에). */
const RP_ASK = /["“'‘]([^"”'’]{2,240})["”'’]\s*(?:이?라고|고|을|를)?\s*(?:채팅\s*칸에\s*|QA\s*창에\s*)?(?:적어|말해|입력해|써|시켜|요청해|보내)\s*주(?:세요|십시오)\.?/;
function rpAskHTML(l, b) {
  const m = RP_ASK.exec(l); if (!m) return null;
  const before = l.slice(0, m.index), after = l.slice(m.index + m[0].length).trim();
  return `${b(before.trim())} <span class="rp-ask"><q>${b(m[1])}</q><button class="rp-go" data-rpgo="${esc(m[1])}" title="이 요청을 AI에게 보냅니다(채팅 칸에 적고 Enter와 같이 — AI가 하는 중이면 대기에)">승인 · 실행</button></span>${after ? " " + b(after) : ""}`;
}
document.addEventListener("click", (e) => {
  const g = e.target.closest("[data-rpgo]"); if (!g || g.disabled) return;
  e.preventDefault(); e.stopPropagation();
  const input = $("#tutorInput"); if (!input) return;
  input.value = g.dataset.rpgo; if (typeof syncClear === "function") syncClear(input);
  if (typeof qaSend === "function" && QA.on) qaSend(); else input.focus();
  g.disabled = true; g.textContent = AGENT.on ? "대기에 올림" : "보냄";
});
function qaReportHTML(text) {
  const bf = (s) => esc(s).replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/\*\*/g, "");
  const b0 = (s) => typeof refLinks === "function" ? refLinks(s, bf) : bf(s);     // [[이름|대상]]·장치 번호 → 누르면 그 설비·래더·코드로(reflink.js)
  const b = (s) => rpAskHTML(s, b0) ?? b0(s);                 // "…"라고 적어 주세요 → [승인 · 실행]
  const lines = String(text || "").split(/\r?\n/).map((l) => l.replace(/\s+$/, ""));
  let out = "", first = true;
  for (const raw of lines) {
    const l = raw.trim(); if (!l) continue;
    const head = /^(?:\*\*)?([^:：*]{1,14})(?:\*\*)?\s*[:：]\s*(?:\*\*)?(.*)$/.exec(l);
    if (/^[-·•]\s+/.test(l)) out += `<div class="rp-li">${b(l.replace(/^[-·•]\s+/, ""))}</div>`;
    else if (head && !/^https?$/i.test(head[1])) out += `<div class="rp-row${/결론/.test(head[1]) ? " rp-top" : ""}"><span class="rp-h">${esc(head[1].trim())}</span><span class="rp-b">${b(head[2])}</span></div>`;
    else if (/^\*\*[^*]+\*\*$/.test(l)) out += `<div class="rp-row"><span class="rp-h">${esc(l.replace(/\*/g, ""))}</span><span class="rp-b"></span></div>`;
    else out += `<div class="${first ? "rp-top" : "rp-p"}">${b(l)}</div>`;
    first = false;
  }
  return out;
}
/* 기록 줄 앞의 시각 = 그 일이 있었던 시계 시각(15:58) — 예전엔 'AI가 일을 시작한 지 m:ss'와 1970년부터 센 초(앱이 넣은 줄 — "29929235:51.95…")가 섞여 읽을 수 없었다(사용자: "앞에 숫자들 의미가 없는거면 없애고").
   t = 시계 시각(초, Date.now()/1000 · 파이썬 기록의 at) | 작은 수 = 예전 기록의 'AI 시작 뒤 초'(시각을 몰라 "+3분"으로) | null = 지금 */
function qaLogTime(t) {
  if (t != null && t < 1e8) {
    const s = Math.round(t);
    return `<span class="al-t" title="AI가 이 일을 시작한 지 ${Math.floor(s / 60)}분 ${s % 60}초">+${Math.floor(s / 60)}분</span>`;
  }
  const d = t == null ? new Date() : new Date(t * 1000), p = (n) => String(n).padStart(2, "0");
  return `<span class="al-t" title="${d.getMonth() + 1}월 ${d.getDate()}일 ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}">${p(d.getHours())}:${p(d.getMinutes())}</span>`;
}
function qaAgentLine(kind, text, t, imgs, typed) {
  const box = $("#qaAgentLog"); box.hidden = false; $("#qaAgentBox").classList.add("live");
  // AI가 사용자의 말에 **직접 답한 말**은 "[답]"으로 시작한다(지침·피드백 글이 그렇게 시킨다) — 그 말에만 "↳ '…'에 대한 답"을 붙인다.
  // (사용자: "질문에 맞지 않은 답변들을 연결시켜 놓고 마치 질문에 답을 한 것처럼 넘어가는데" — 예전엔 피드백 뒤의 첫 AI 말이면 무엇이든 답으로 묶었다)
  // 끝 보고(result)도 같은 글이 "[답]"으로 시작할 수 있다 — 표시를 떼야 바로 앞 AI 줄과 같은 글인지 견줄 수 있고(아래 — 예전엔 "[답]" 하나 차이로 같은 답이 두 번 보였다) 화면에도 "[답]"이 남지 않는다
  // "[답 #2]" = 하는 중에 보낸 말 #2에 대한 답(사용자: "요구사항과 전혀 맞지 않는 답변을 서로 매칭" — 예전엔 가장 최근 말에 붙였다). 번호는 앱이 피드백마다 붙여 AI에게 준다(Api.agent_note_text)
  const ansM = kind === "say" || kind === "result" ? /^\s*\**\[답(?:\s*#\s*(\d+))?\]\**[\s:：-]*/.exec(text || "") : null, isAns = kind === "say" && !!ansM, ansNo = ansM?.[1] ? +ansM[1] : null;
  if (ansM) text = text.slice(ansM[0].length);
  qaLogPin(box);
  if (kind === "result") {                                    // AI의 마지막 말과 끝 보고가 같은 글이면 한 번만(사용자: "똑같은 답변이 2개가 나온다") — 앞의 AI 줄을 지우고 보고로
    const norm = (s) => String(s || "").replace(/\s+/g, " ").trim();
    const prev = [...box.querySelectorAll(".al-say")].pop();
    if (prev && norm(prev._raw) === norm(text) && !prev.nextElementSibling?.matches(".al-me")) prev.remove();
  }
  if (imgs?.length) setTimeout(() => {                        // 그 글에 붙인 그림 — 작은 그림으로 보이고 누르면 크게(shotView)
    const row = [...box.querySelectorAll(".al")].reverse().find((r) => r._imgs === imgs); if (!row) return;
    $(".al-x", row).insertAdjacentHTML("beforeend", `<span class="al-imgs">${imgs.map((u, i) => `<img src="${u}" data-shotview alt="붙인 그림 ${i + 1}" title="누르면 크게 봅니다">`).join("")}</span>`);
    qaLogStick(box);
  }, 0);
  box.insertAdjacentHTML("beforeend", `<div class="al al-${kind}">${qaLogTime(t)}<span class="al-k">${AGENT_KIND[kind] || kind}</span><span class="al-x${kind === "result" || kind === "say" ? " rp" : ""}">${kind === "me" && typeof mentionLinks === "function" ? mentionLinks(esc(text)) : kind === "result" || kind === "say" ? qaReportHTML(text) : esc(text)}</span></div>`);
  /* 어느 피드백에 대한 답인지 보이게(사용자: "유저 피드백에 대한 답변은 채팅창에서 해당 피드백에 대한 답변이라는 걸 직관적으로"):
     '나' 줄마다 묶음이 새로 시작하고(위에 간격 + 왼쪽 색 띠가 그 묶음의 끝까지), 보고와 그 피드백 뒤의 첫 AI 말 위에는 "↳ '피드백 글'에 대한 답"이 붙는다. */
  const subM = kind === "me" ? /^\(하는 중에 보냄(?:\s*#(\d+))?[^)]*\)\s*/.exec(text) : null, sub = !!subM;
  const row = box.lastElementChild;
  row._raw = text;
  if (kind === "me" && !sub) { box._th = (box._th || 0) + 1; row.classList.add("th-start"); }
  row.classList.add(`th-${(box._th || 0) % 2 ? "a" : "b"}`);
  /* 어느 말에 대한 답인지는 **번호로만** 짝짓는다(사용자: "요구사항과 전혀 맞지 않는 답변을 서로 매칭 … 유저 요청사항도 충분히 다 보여지게 — AI 답변이 느려서 어떤 질문·요구였는지 확인이 꼭 필요"):
     한 번의 요청(묶음) = 처음 요청(box._main — 채팅 칸에 적은 것만) + 하는 중에 보낸 말 #1, #2 …(box._notes). AI는 "[답 #n]"으로 그 말에, 번호 없는 첫 "[답]"은 처음 요청에 답한다.
     번호 없는 [답]이 또 오면 기다리는 말이 하나일 때만 그 말에 붙이고, 여럿이면 어느 말인지 모른다고 적는다(엉뚱한 말에 붙이지 않는다). 끝 보고에는 이번 요청을 모두(글 전체) 보인다. */
  const quote = (s) => `<q>${esc(String(s).replace(/\s+/g, " ").slice(0, 600))}</q>`;
  const waitOff = (r) => r?.querySelectorAll(".al-wait").forEach((w) => w.remove());
  if (kind === "me" && !sub) {
    box._main = typed ? { text, row, answered: false } : null;      // 단추로·앱이 스스로 시킨 일에는 "↳ …"을 안 붙인다(사용자: "공장 전체를 맡김 같은 건 채팅 피드백이 아니잖아")
    box._notes = new Map();
    if (typed) $(".al-x", row).insertAdjacentHTML("beforeend", `<span class="al-wait">AI의 답을 기다리는 중…</span>`);
  } else if (sub) {
    const no = subM[1] ? +subM[1] : ((box._notes?.size || 0) + 1);
    (box._notes ||= new Map()).set(no, { text: text.slice(subM[0].length), row, answered: false });
    $(".al-x", row).insertAdjacentHTML("afterbegin", `<span class="al-no">#${no}</span>`);
    $(".al-x", row).insertAdjacentHTML("beforeend", `<span class="al-wait">AI의 답을 기다리는 중…</span>`);
  } else if (isAns) {
    const notes = [...(box._notes || new Map()).entries()], open = notes.filter(([, n]) => !n.answered);
    let tgt = null, label = "";
    if (ansNo != null && box._notes?.has(ansNo)) { tgt = box._notes.get(ansNo); label = `↳ #${ansNo} ${quote(tgt.text)}에 대한 답`; }
    else if (ansNo == null && box._main && !box._main.answered) { tgt = box._main; label = `↳ ${quote(tgt.text)}에 대한 답`; }
    else if (ansNo == null && open.length === 1) { tgt = open[0][1]; label = `↳ #${open[0][0]} ${quote(tgt.text)}에 대한 답`; }
    else if (open.length || box._main) label = `↳ 하는 중에 보낸 말에 대한 답 <small>(AI가 어느 말인지 번호를 붙이지 않았습니다)</small>`;
    if (tgt) { tgt.answered = true; waitOff(tgt.row); }
    if (label) { $(".al-x", row).insertAdjacentHTML("afterbegin", `<span class="al-re">${label}</span>`); row.classList.add("al-reply"); }
  } else if (kind === "result") {
    const notes = [...(box._notes || new Map()).entries()];
    if (box._main) { box._main.answered = true; waitOff(box._main.row); }
    for (const [, n] of notes) n.row?.querySelectorAll(".al-wait").forEach((w) => { w.textContent = n.answered ? "" : "AI가 이 말에 따로 답하지 않았습니다 — 아래 끝 보고를 보세요"; w.classList.add("no"); if (n.answered) w.remove(); });
    if (box._main || notes.length) {
      const items = (box._main ? [`<li><b>처음 요청</b> ${quote(box._main.text)}</li>`] : [])
        + notes.map(([no, n]) => `<li><b>#${no} 하는 중에 보냄</b> ${quote(n.text)} <small>${n.answered ? "— 따로 답함" : "— 따로 답 없음(이 보고로)"}</small></li>`).join("");
      $(".al-x", row).insertAdjacentHTML("afterbegin", `<details class="al-reqs" open><summary>↳ 이번 요청에 대한 보고 · 요청 ${(box._main ? 1 : 0) + notes.length}개</summary><ul>${[].concat(items).join("")}</ul></details>`);
      row.classList.add("al-reply");
    }
    box.querySelectorAll(".al-wait:not(.no)").forEach((w) => w.remove());
  }
  if (imgs?.length) row._imgs = imgs;
  if (kind === "me") box._pin = true;
  qaLogStick(box);
}
/* 붙인 그림 크게 보기(사용자: "스크린샷을 첨부한 피드백은 채팅창에서 썸네일을 볼 수 있게 하고, 누르면 해당 이미지를 볼 수 있게") — 기록·대기 줄·입력칸 위의 그림 어디서나 */
/* [직접 위치 보정](사용자: "유저가 직접 위치 보정하겠다고 알리는 버튼 — 누르면 factory io가 멈추고 factory io 화면으로 넘어가고, 다시 앱으로 돌아와서 완료했다고 다시 그 버튼을 누르면
   AI가 변화를 인식하고 피드백하고 논의"): 시작 = Api.manual_fix_begin(멈춤 + Factory IO 창 앞으로 + 지금 배치 기억) → 끝 = manual_fix_end(장면 파일을 다시 읽어 바뀐 설비) → 그 목록으로 AI에게 시킨다. */
const MANUAL = { on: false };
function manualPaint() {
  const b = $("#manualFix"); if (!b) return;
  b.textContent = MANUAL.on ? "✔ 보정 끝 — AI에게 알리기" : "직접 위치 보정";
  // 아래 도구 줄의 단추는 'ghost'(바탕 없음)라 primary(흰 글자)를 더하면 흰 바탕 위 흰 글자로 사라졌다(사용자: "보정 끝 버튼이 대체 어디 있나") — 보정 중에는 ghost를 뗀다
  if (MANUAL.on) { if (b.classList.contains("ghost")) b.dataset.ghost = "1"; b.classList.remove("ghost"); }
  else if (b.dataset.ghost) b.classList.add("ghost");
  b.classList.toggle("primary", MANUAL.on);
  let bar = $("#manualBar");
  if (!bar) { bar = document.createElement("div"); bar.id = "manualBar"; bar.className = "manual-bar"; $("#qaAgentLog").before(bar); }
  bar.hidden = !MANUAL.on;
  if (MANUAL.on) bar.innerHTML = `<b>직접 위치 보정 중</b> — Factory IO를 멈췄습니다. ① Factory IO에서 설비를 옮기고 ② <b>Ctrl+S로 저장</b>한 뒤 ③ 아래 단추를 누르세요. 그동안 앱과 AI는 공장을 건드리지 않습니다.`
    + `<div class="manual-acts"><button class="btn primary" data-manualdone>✔ 보정 끝 — AI에게 알리기</button><button class="btn small" id="manualCancel">그만두기</button></div>`;
}
async function manualToggle(cancel) {
  if (!MANUAL.on) {
    if ($("#tutorPane").hidden && typeof openTutor === "function") await openTutor();
    const r = await api("manual_fix_begin");
    if (!r?.ok) { toast(r?.error || "시작하지 못했습니다", true, 7000); return; }
    MANUAL.on = true; manualPaint();
    qaAgentLine("info", `직접 위치 보정을 시작했습니다 — ${r.halted ? "하던 AI를 멈췄습니다 · " : ""}${r.stopped ? "Factory IO를 멈췄습니다" : "Factory IO를 멈추지 못했습니다(직접 정지 ■를 누르세요)"}${r.focused ? "" : " · Factory IO 창으로 직접 넘어가세요"}`);
    return;
  }
  const r = await api("manual_fix_end", !!cancel);
  if (!r?.ok) { toast(r?.error || "읽지 못했습니다", true, 9000); if (r?.need_save) qaAgentLine("info", "아직 저장되지 않았습니다 — Factory IO에서 Ctrl+S로 저장한 뒤 [보정 끝]을 다시 누르세요"); return; }
  MANUAL.on = false; manualPaint();
  if (cancel || !r.changes.length) { qaAgentLine("info", cancel ? "직접 위치 보정을 그만두었습니다 — 공장을 다시 돌립니다" : "바뀐 설비를 찾지 못했습니다 — 공장을 다시 돌립니다"); return; }
  const shown = `Factory IO에서 직접 고쳤습니다 — 바뀐 설비 ${r.changes.length}개: ` + r.changes.slice(0, 6).map((c) => `${c.name}(${c.text})`).join(" / ") + (r.changes.length > 6 ? " …" : "");
  const extra = $("#tutorInput").value.trim();              // 입력칸에 적어 둔 말(왜 옮겼는지)이 있으면 같이
  if (extra) { $("#tutorInput").value = ""; if (typeof syncClear === "function") syncClear($("#tutorInput")); }
  qaAgentAsk(r.text + (extra ? `\n\n사용자가 덧붙인 말: ${extra}` : ""), shown + (extra ? ` — ${extra}` : ""));
}
document.addEventListener("click", (e) => {
  if (e.target.closest("#manualCancel")) manualToggle(true);
  else if (e.target.closest("#manualFix, [data-manualdone]")) manualToggle(false);
});
function shotView(src) {
  let d = $("#shotView");
  if (!d) {
    d = document.createElement("dialog"); d.id = "shotView"; d.className = "shot-view"; document.body.append(d);
    d.addEventListener("click", () => d.close());
  }
  // 그림을 다 읽은 뒤 찍은 비율 그대로 창에 맞는 크기를 정해 연다(사용자: "찍어 올린 이미지를 다시 클릭했을 때 세로로 나온다 — 가로로 유저가 찍은 구도대로").
  // 예전엔 그림을 읽기 전에 창을 열어 창 폭이 빈 그림(0 px)에 맞춰 정해졌고, 그 뒤 그림이 높이에 맞춰 커지며 옆이 잘려 세로로 좁은 조각만 보였다.
  const im = new Image();
  im.onload = () => {
    const s = Math.min(1, (innerWidth * 0.9) / im.naturalWidth, (innerHeight * 0.86) / im.naturalHeight);
    d.innerHTML = `<img src="${src}" alt="붙인 그림" style="width:${Math.round(im.naturalWidth * s)}px;height:${Math.round(im.naturalHeight * s)}px"><small>아무 데나 누르거나 Esc로 닫습니다</small>`;
    if (!d.open) d.showModal();
  };
  im.onerror = () => toast("그림을 열지 못했습니다", true, 3000);
  im.src = src;
}
document.addEventListener("click", (e) => {
  const im = e.target.closest("img[data-shotview], .qa-notes .qn img, #tutorShots .shot img");
  if (im && !e.target.closest("button")) { e.preventDefault(); shotView(im.src); }
});
/* 기록 창은 맨 아래에 붙어 있으면 새 글을 따라 내려간다(사용자: "맨 아래로 내린 상태면 알아서 최신 메시지를 맨 아래로 뜨게 — 일일이 내려서 확인하게 하지 말고").
   '붙어 있음'은 사용자가 스크롤한 것으로만 바뀐다: 위로 올리면 풀리고, 맨 아래로 내리면 다시 붙는다. 창 높이가 바뀌어도(위의 띠·대기 줄이 생기거나 사라짐) 붙어 있으면 다시 맨 아래로
   — 예전엔 글이 올 때의 스크롤 자리만 봐서, 높이가 한 번 바뀌면 그 뒤로는 따라 내려가지 않았다. */
function qaLogPin(box) {
  if (box._pinSet) return;
  box._pinSet = true; box._pin = true;
  // 붙어 있음은 **사용자가 직접 굴렸을 때만** 바뀐다(휠·끌기·키) — 앱이 내린 스크롤이나 높이 변화로 생긴 scroll 사건으로는 안 바뀐다
  // (사용자: "아직 최근 메시지의 글씨가 가려지잖아" — 아래 단추 줄이 두 줄이 되며 창이 줄었을 때 마지막 줄이 가려졌다).
  const at = () => { box._pin = box.scrollTop + box.clientHeight >= box.scrollHeight - 60; };
  const user = () => { box._user = Date.now(); setTimeout(at, 120); setTimeout(at, 500); };      // 굴린 뒤의 자리로 정한다(scroll 사건은 화면이 가려져 있으면 늦게 온다)
  box.addEventListener("wheel", user, { passive: true }); box.addEventListener("pointerdown", user); box.addEventListener("pointermove", (e) => { if (e.buttons) user(); }); box.addEventListener("keydown", user); box.addEventListener("touchmove", user, { passive: true });
  box.addEventListener("scroll", () => { if (Date.now() - (box._user || 0) < 1500) at(); });
  if (window.ResizeObserver) new ResizeObserver(() => qaLogStick(box)).observe(box);
}
function qaLogStick(box) {                                    // 붙어 있으면 맨 아래로 — 지금 한 번, 그림이 다시 그려진 뒤 한 번 더(줄 높이가 나중에 정해지는 경우)
  box = box || $("#qaAgentLog"); if (!box || box.hidden || box._pin === false) return;
  box.scrollTop = box.scrollHeight;
  requestAnimationFrame(() => { if (box._pin !== false) box.scrollTop = box.scrollHeight; });
}
/* 진행 기록은 사람 말로(사용자: "알 수도 없는 도구들 나열하는 게 중요한 게 아니라 문제를 해결하는 게 중요한 건데"):
   AI가 부른 도구 이름은 줄로 쌓지 않는다 — 지금 하는 일은 상태 줄에 한 마디로(AGENT.now), 공장·래더·장면을 **바꾼 일**만 기록에 '한 일'로 남긴다.
   도구가 거절된 것은 AI가 알아서 다른 길을 찾는 일이라 보이지 않는다. [자세히]를 켜면 도구 이름·인자·거절까지 그대로 보인다(gx_agent_detail). */
const AGENT_NOW = [
  [/^gxw_continuity$/, "공장이 이유 없이 서는 곳을 찾는 중"], [/^gxw_station$/, "조립 스테이션 순서를 살피는 중"], [/^gxw_crane$/, "크레인의 넣기·꺼내기·출하 순서를 살피는 중"], [/^gxw_route$/, "설비에서 설비로 옮기는 단계를 앱에서 받는 중"], [/^gxw_shared$/, "같은 설비를 쓰는 줄끼리 부딪치는 곳을 찾는 중"], [/^gxw_block_sensors$/, "입고·출고를 더 촘촘히 나눌 센서를 살피는 중"], [/^gxw_proven$/, "예전에 잘 돌던 모양과 견주는 중"], [/^gxw_failover$/, "고장 대체 공정을 짜는 중"], [/^gxw_transfer_test$/, "새 길로 원료가 넘어가는지 세는 중"], [/^gxw_scene_reversible$/, "컨베이어를 양방향으로 바꾸는 중"], [/^gxw_agent_hold$/, "앱 AI를 잠시 멈춰 두는 중"], [/^gxw_scene_install$/, "장면에 놓을 설비를 살피는 중"], [/^gxw_unit_setup$/, "설비를 목적대로 맞추는 중"], [/^gxw_units$/, "설비·센서마다 할 일을 읽는 중"], [/^gxw_flow_rebuild$/, "바뀐 배치로 흐름을 처음부터 다시 짜는 중"], [/^gxw_(watch|repeat|takt|lost|pace)$/, "공장을 지켜보는 중"], [/^gxw_(screenshot|burst|views|cameras|app_view|user_images|camera_mouse)$/, "화면을 보는 중"],
  [/^gxw_(pulse|try|selfcheck|force|write_device)$/, "설비를 직접 움직여 보는 중"], [/^gxw_(start|run|reset)$/, "공장을 다시 돌리는 중"],
  [/^gxw_(design_apply|apply_program|routine|sort|sort_rules|split_line|revert_program|triggers)$/, "래더·설계를 고치는 중"],
  [/^gxw_(scene_|align|fit_part|gaps)/, "Factory IO 장면을 살피는 중"], [/^gxw_fio_/, "Factory IO를 다시 여는 중"],
  [/^gxw_(connect|disconnect|set_|open_project|new_project|auto_mapping)/, "연결·설정을 맞추는 중"], [/./, "상태를 읽는 중"]];
const AGENT_DID = {                                           // 바꾼 일만 — 인자를 보고 사람 말로(바꾸지 않은 호출이면 null)
  gxw_design_apply: (a) => `래더·설계를 고쳤습니다${a.note ? ` — ${a.note}` : a.ops?.length ? ` — ${a.ops.length}곳` : ""}`,
  gxw_apply_program: () => "래더를 바꿔 넣었습니다", gxw_revert_program: () => "래더를 원래대로 되돌렸습니다",
  gxw_routine: (a) => (a.opts || a.set ? "설비 동작(루틴)을 바꿨습니다" : null), gxw_sort: (a) => (a.simple || a.set ? "분류 기준을 바꿨습니다" : null),
  gxw_sort_rules: (a) => (a.cfg || a.rules ? "나누기 규칙을 바꿨습니다" : null), gxw_split_line: () => "줄을 구간으로 나눴습니다",
  gxw_scene_settings: (a) => (a.changes ? "Factory IO 장면 설정을 바꿨습니다" : null), gxw_scene_move: () => "Factory IO 장면에서 설비 자리를 옮겼습니다",
  gxw_scene_add: () => "Factory IO 장면에 설비를 넣었습니다", gxw_scene_remove: () => "Factory IO 장면에서 설비를 뺐습니다",
  gxw_scene_wire: () => "Factory IO 장면의 태그를 이었습니다", gxw_scene_link: (a) => (a.path || a.name ? "이어진 Factory IO 장면을 바꿨습니다" : null), gxw_align: (a) => (a.apply || a.ids ? "설비 자리를 맞췄습니다" : null),
  gxw_fit_part: (a) => (a.apply ? "설비 자리를 맞췄습니다" : null), gxw_align_entry: () => "입구 가이드 자리를 맞췄습니다",
  gxw_takt: (a) => (a.apply ? "원료 투입 간격을 맞췄습니다" : null), gxw_pace: (a) => (a.apply ? "원료 투입 간격을 맞췄습니다" : null),
  gxw_triggers: (a) => (a.path || a.auto ? "설비가 움직이는 조건을 바꿨습니다" : null), gxw_fio_refresh: () => "Factory IO를 다시 열었습니다",
  gxw_stacker: (a) => (a.set ? "창고 칸 설정(구역·넣기/꺼내기)을 바꿨습니다" : a.op ? "창고 칸 표를 고쳤습니다" : null),
  gxw_template: (a) => (a.action === "apply" ? "템플릿을 설비에 입혔습니다" : a.action === "learn" ? `줄을 템플릿으로 배웠습니다${a.name ? ` — ${a.name}` : ""}` : null),
  gxw_flow_rebuild: () => "바뀐 배치로 흐름을 처음부터 다시 짰습니다(설비마다 할 일대로)",
  gxw_units: (a) => (a.apply ? `설비 '${a.name || ""}'을 할 일대로 이었습니다` : null),
  gxw_unit_setup: (a) => (a.apply ? "설비를 목적대로 맞췄습니다(조립 · 옮겨 싣기 · 벨트 · 연속 투입)" : null),
  gxw_scene_install: (a) => (a.prefab ? `장면에 설비를 새로 놓았습니다 — ${a.name || a.prefab}` : null),
  gxw_failover: (a) => (a.action === "build" ? "고장 대체 공정 래더를 만들어 넣었습니다" : a.action === "remove" ? "고장 대체 공정을 걷어 냈습니다" : a.action === "panel" ? "시연 패널을 장면에 놓았습니다" : null),
  gxw_scene_reversible: () => "컨베이어를 그 자리에서 양방향으로 바꿨습니다",
  gxw_proven: (a) => (a.restore ? "예전에 잘 돌던 모양으로 그 부분을 되돌렸습니다" : null),
  gxw_block_sensors: (a) => (a.apply ? (a.test ? "사본 장면에 구간 센서를 넣어 봤습니다" : "장면에 구간 센서를 넣거나 옮기고 감지 거리를 맞췄습니다") : a.use ? "새 센서에서 단계를 나누고 구간 잠금을 다시 맞췄습니다" : null),
  gxw_shared: (a) => (a.refine ? "한쪽이 다 끝나야 움직이던 조건을, 같은 설비를 쓰는 동안만 기다리는 구간 잠금으로 바꿨습니다" : a.apply ? "같은 컨베이어·턴테이블을 쓰는 줄끼리 겹치지 않게 구역 잠금을 넣었습니다" : null),
  gxw_crane: (a) => (a.apply ? `크레인 ${a.name || ""}의 넣기·꺼내기를 앱의 표준 순서로 바꿨습니다` : a.ship ? `크레인 ${a.name || ""}의 출하 길(턴테이블·컨베이어)을 앱의 표준 단계로 바꿨습니다` : null),
  gxw_station: (a) => (a.apply ? "조립 스테이션을 표준 순서(맞추기 → 부품 기다림 → 붙잡기 → 집어 얹기 → 풀고 내보내기)로 바꿨습니다" : null),
  gxw_continuity: (a) => (a.fix ? "공장이 끊김 없이 돌게 고쳤습니다(연속 투입 · 흐르기만 하는 컨베이어는 늘 돎)" : null),
  gxw_fio_speed: () => "Factory IO 배속을 맞췄습니다", gxw_start: (a) => (a.from_beginning === false ? "공장을 다시 돌렸습니다" : "공장을 처음부터 다시 돌렸습니다"),
};
/* 지금 AI가 무엇을 하는지 — 크게, 구체적으로(사용자: "유저가 AI가 뭘 하고 있는지 모르니까 계속 뭔가 안 된다고 피드백을 주게 된다. 래더 수정 중이면 래더 수정 중이다 … 그래야 기다리든 뭘 하든 하지").
   기록 창 위의 띠 #qaAgentNow: 지금 하는 일(도구와 인자에서) · 단계(살펴보기 → 고치기 → 다시 돌리기 → 확인) · 무엇을 시켰는지 · 지난 시간 · 기다리면 된다는 안내. */
const AGENT_DOING = {
  gxw_ref: () => "보고에 넣을 링크(설비·래더 자리)를 찾는 중",
  gxw_stacker: (a) => (a.set ? "창고 칸 설정을 바꾸는 중" : a.op ? "창고 칸 표를 고치는 중" : "창고 칸 표를 읽는 중"),
  gxw_template: (a) => ({ learn: "잘 도는 줄을 템플릿으로 배우는 중", plan: "템플릿을 입힐 설비를 찾는 중", apply: "템플릿을 설비에 입히는 중" }[a.action] || "템플릿 목록을 읽는 중"),
  gxw_design_apply: (a) => `래더·설계를 고치는 중${a.note ? ` — ${a.note}` : a.ops?.length ? ` (${a.ops.length}곳)` : ""}`,
  gxw_apply_program: () => "래더를 바꿔 넣는 중", gxw_routine: (a) => (a.opts || a.set ? "설비 동작(루틴)을 설정하는 중" : "설비 동작(루틴)을 읽는 중"),
  gxw_sort: (a) => (a.part != null && a.dev ? "분류 기준을 설정하는 중" : "분류 기준을 읽는 중"), gxw_sort_rules: (a) => (a.cfg || a.rules ? "나누기 규칙을 설정하는 중" : "나누기 규칙을 읽는 중"),
  gxw_triggers: (a) => (a.path || a.auto ? "설비가 움직이는 조건을 설정하는 중" : "설비마다 무엇으로 움직이는지 읽는 중"),
  gxw_scene_settings: (a) => (a.changes ? "Factory IO 설비 설정을 바꾸는 중" : "Factory IO 설비 설정을 읽는 중"),
  gxw_scene_move: () => "Factory IO 장면에서 설비 자리를 옮기는 중", gxw_scene_add: () => "Factory IO 장면에 설비를 넣는 중", gxw_scene_wire: () => "Factory IO 태그를 잇는 중", gxw_scene_link: () => "이어진 장면을 확인하는 중",
  gxw_fio_refresh: () => "Factory IO를 다시 여는 중 — 1~3분 걸립니다", gxw_start: () => "공장을 처음부터 다시 돌리는 중",
  gxw_watch: (a) => `공장을 지켜보는 중${a.until?.device ? ` — ${a.until.device}가 바뀔 때까지` : ""}${a.seconds ? ` (길어야 ${a.seconds}초)` : ""}`,
  gxw_takt: (a) => `구간마다 걸리는 시간을 재는 중 (${a.seconds || 180}초)`, gxw_pace: (a) => (a.apply ? "원료 투입 간격을 맞추는 중" : "아이템이 뭉치는지 보는 중"),
  gxw_repeat: () => "같은 동작을 여러 번 되풀이해 보는 중", gxw_lost: () => "넘어지거나 떨어진 아이템을 찾는 중",
  gxw_screenshot: () => "Factory IO 화면을 찍어 보는 중", gxw_burst: () => "움직이는 순간을 연속으로 찍어 보는 중", gxw_views: () => "설비를 여러 각도에서 보는 중", gxw_camera_mouse: () => "카메라를 돌려 다른 각도에서 보는 중", gxw_photo: () => "설비를 보기 좋은 구도로 찍는 중", gxw_user_images: () => "붙여 주신 그림을 보는 중",
  gxw_try: () => "PLC를 세우고 설비를 하나씩 켜 보는 중", gxw_pulse: (a) => `설비를 잠깐 켜 보는 중${a.device ? ` — ${a.device}` : ""}`, gxw_selfcheck: () => "설비가 신호를 따르는지 하나씩 점검하는 중",
  gxw_flow_state: () => "어느 줄이 어디서 서 있는지 읽는 중", gxw_design_get: () => "지금 설계를 읽는 중", gxw_layout: () => "설비 배치를 읽는 중", gxw_recent_events: () => "최근 센서 기록을 읽는 중",
};
/* 지금 하는 **시험이 무엇이고 · 왜 하고 · 얼마나 걸리고 · 공장에 어떻게 보이는지**(사용자: "구체적으로 ai가 어떤 목적으로 어떤 시험을 하고 있는지 얼마나 걸릴지 … ai가 시험중인것뿐이고, 공장이 잘못된것은 아니라는 것을 알수 있는 문구").
   도구와 인자에서 → {what(무엇을), why(목적), eta(초), effect(공장에는), stops(공장이 멈춰 보이는 시험인가)}. 목적은 AI가 그 직전에 한 말(AGENT.say)이 있으면 그것이 먼저다. */
const agentDevs = (a) => [a.device, ...(a.devices || []), ...((a.steps || []).map((s) => s.device || s.dev)), a.until?.device].filter(Boolean).map((d) => { const nm = (P.proj?.names || {})[d]; return nm ? `${nm}(${d})` : d; });
const AGENT_TEST = {
  gxw_transfer_test: (a) => ({ what: "컨베이어·분류기를 다르게 켜서 원료가 새 길로 넘어가는지 세는 중", why: "고장 대체 길이 되는지(몇 개 중 몇 개가 넘어가나) 확인", eta: (+a.seconds || 90) + (a.start ? 5 : 0), stops: true,
    effect: "일부 컨베이어가 거꾸로 돌거나 원료가 평소와 다른 쪽으로 갑니다. AI가 일부러 하는 시험이고, 끝나면 풀립니다." }),
  gxw_try: (a) => ({ what: `PLC를 세우고 설비 ${(a.steps || []).length || "몇"}개를 차례로 켜 보는 중`, why: "어느 동작에서 신호가 안 돌아오는지 한 동작씩 확인", eta: Math.max(8, (a.steps || []).reduce((s, x) => s + (+x.wait || +x.seconds || 3), 3)), stops: true,
    effect: "이 시험 동안 공장 전체가 멈춥니다(PLC 정지). 시험하는 설비만 혼자 움직이고, 끝나면 다시 돕니다." }),
  gxw_pulse: (a) => ({ what: `설비 하나를 ${a.seconds || 2}초 켜 보는 중`, why: "그 설비가 신호대로 움직이고 곁의 센서가 반응하는지 확인", eta: (+a.seconds || 2) + 3, effect: "그 설비만 잠깐 혼자 움직입니다. 나머지 줄은 평소대로 돕니다." }),
  gxw_selfcheck: (a) => ({ what: "설비마다 켜 보고 되돌림 신호가 오는지 점검하는 중", why: "막혀 있거나 신호가 안 이어진 설비 찾기", eta: Math.max(10, ((a.pairs || []).length || 6) * 5), stops: true, effect: "설비가 하나씩 혼자 움직입니다. 그동안 흐름이 잠깐 어긋나 보일 수 있습니다." }),
  gxw_force: () => ({ what: "출력 하나를 붙잡아 켜거나 끄는 중", why: "그 설비를 직접 움직여 원인을 가리기", eta: 5, effect: "그 설비가 래더와 다르게 움직입니다(AI가 붙잡은 것 — 시험 뒤 풉니다)." }),
  gxw_write_device: () => ({ what: "PLC 값 하나를 직접 쓰는 중", why: "그 값에 따라 설비가 움직이는지 확인", eta: 3, effect: "그 값에 걸린 설비가 잠깐 다르게 움직일 수 있습니다." }),
  gxw_watch: (a) => ({ what: `손대지 않고 지켜보는 중${a.until?.device ? " — 어떤 신호가 바뀌는 순간까지" : ""}`, why: a.stop_plc ? "물건이 그 자리에 오면 세워서 자세히 보기" : "어느 줄이 어디서 서는지, 고친 것이 통하는지 보기", eta: +a.seconds || 60, stops: !!a.stop_plc,
    effect: a.stop_plc ? "그 신호가 오면 AI가 일부러 PLC를 세워 공장이 멈춥니다." : "공장은 평소대로 돕니다 — AI는 지켜보기만 합니다. 문제가 보이면 더 빨리 끝납니다." }),
  gxw_takt: (a) => ({ what: "구간마다 한 바퀴 시간을 재는 중", why: "가장 느린 구간에 맞춰 원료 투입 간격 정하기", eta: +a.seconds || 180, effect: "공장은 평소대로 돕니다 — 재기만 합니다." }),
  gxw_pace: (a) => ({ what: a.apply ? "원료 투입 간격을 맞추는 중" : "아이템이 뭉치는지 보는 중", why: "컨베이어 위에 물건이 쌓이지 않게", eta: 5, effect: "읽기만 합니다." }),
  gxw_repeat: (a) => ({ what: `같은 동작을 ${a.times || a.n || "여러"}번 되풀이해 보는 중`, why: "가끔만 실패하는지(몇 번 중 몇 번) 확인", eta: (+a.times || +a.n || 4) * (+a.seconds || 20), effect: "공장은 평소대로 돕니다 — 횟수만 셉니다." }),
  gxw_lost: (a) => ({ what: "넘어지거나 떨어진 물건을 찾는 중", why: "센서에 안 닿는 물건이 어디서 사라졌는지 찾기", eta: (+a.seconds || 6) + 6, effect: "사진만 찍습니다(카메라 구도가 잠깐 바뀔 수 있음)." }),
  gxw_burst: (a) => ({ what: "움직이는 순간을 연속으로 찍어 보는 중", why: "한 장으로는 안 보이는 움직임(끼임 · 떨어짐 · 엇갈림) 보기", eta: Math.max(6, Math.round((+a.frames || +a.n || 8) * (+a.every || +a.interval || 0.6)) + 4), effect: "사진만 찍습니다 — 공장은 그대로 돕니다(카메라 구도가 잠깐 바뀔 수 있음)." }),
  gxw_screenshot: () => ({ what: "Factory IO 화면을 찍어 보는 중", why: "설비·물건의 실제 모습 확인", eta: 4, effect: "사진만 찍습니다(카메라 구도가 잠깐 바뀔 수 있음)." }),
  gxw_views: () => ({ what: "설비를 여러 각도에서 찍어 보는 중", why: "가려진 곳 · 높이 · 방향 확인", eta: 10, effect: "사진만 찍습니다 — 화면이 여러 구도로 잠깐씩 넘어갑니다." }),
  gxw_photo: () => ({ what: "설비를 여러 구도로 찍는 중", why: "문서에 넣을 사진", eta: 12, effect: "화면 구도만 바뀝니다." }),
  gxw_camera_mouse: () => ({ what: "카메라를 돌려 다른 각도에서 보는 중", why: "가려진 곳 보기", eta: 5, effect: "화면 구도만 바뀝니다." }),
  gxw_start: () => ({ what: "공장을 처음부터 다시 돌리는 중", why: "고친 것을 깨끗한 상태에서 확인", eta: 12, stops: true, effect: "모든 설비가 잠깐 멈추고 물건이 치워진 뒤 다시 시작합니다." }),
  gxw_fio_refresh: () => ({ what: "Factory IO를 닫았다 다시 여는 중", why: "장면 파일에 넣은 변경(설비 자리 · 새 설비 · 설정)을 적용", eta: 120, stops: true, effect: "Factory IO 화면이 사라졌다 다시 뜨고, 그동안 공장은 멈춥니다." }),
  gxw_design_apply: (a) => ({ what: `래더·설계를 고쳐 넣는 중${a.note ? ` — ${String(a.note).slice(0, 60)}` : ""}`, why: "찾은 원인을 래더에 반영", eta: 6, stops: true, effect: "래더가 바뀌는 순간 일부 줄이 처음 단계로 돌아가 잠깐 서거나 어긋나 보입니다. 곧 처음부터 다시 돌려 확인합니다." }),
};
function agentTest(name, args) {
  const f = AGENT_TEST[name];
  if (f) { try { return f(args || {}); } catch (e) { /* 인자가 잘렸다 */ } }
  if (/^gxw_(scene_|align|fit_part|block_sensors)/.test(name) && AGENT_DID[name]?.(args)) return { what: "Factory IO 장면 파일을 고치는 중", why: "설비 자리 · 새 설비 · 설정을 맞추기", eta: 5, effect: "파일만 고칩니다 — 다시 열기 전까지 화면의 공장은 그대로입니다." };
  return { what: "", why: "", eta: 3, effect: "읽기만 합니다 — 공장에는 아무 영향이 없습니다." };
}
function agentTestLines() {                                   // 띠 아래에 붙는 줄들: 목적 · 걸리는 시간 · 공장에는
  const T = AGENT.test; if (!T) return [];
  const el = Math.max(0, Math.round((Date.now() - T.t0) / 1000)), left = T.eta - el;
  const devs = T.devs?.length ? ` — ${T.devs.slice(0, 4).join(", ")}${T.devs.length > 4 ? " …" : ""}` : "";
  const out = [];
  if (T.what) out.push(`지금 하는 시험: ${T.what}${devs}`);
  const why = AGENT.say || T.why; if (why) out.push(`목적: ${why}`);
  out.push(`걸리는 시간: 약 ${T.eta >= 90 ? Math.round(T.eta / 60) + "분" : T.eta + "초"} · ` + (left > 0 ? `${left >= 90 ? Math.round(left / 60) + "분" : left + "초"}쯤 남음` : `예상보다 ${-left}초 더 걸리는 중(AI가 결과를 읽고 다음 일을 정하는 시간 포함)`));
  out.push(`공장에는: ${T.effect}` + (T.stops ? " 공장이 잘못된 것이 아니라 AI가 일부러 하는 시험입니다." : ""));
  return out;
}
/* 띠에는 **한 줄만**(사용자: "문구가 너무 길고 문구 길이가 변할때마다 화면 레이아웃이 변해서 번잡스럽다") — 줄 수·높이는 늘 같고 넘치면 …, 자세한 것은 마우스를 올리면(title).
   한 줄 = 공장이 멈추는 시험인가 · 남은 시간 · 목적. */
function agentTestBrief() {
  const T = AGENT.test; if (!T) return { line: "", tip: "" };
  const el = Math.max(0, Math.round((Date.now() - T.t0) / 1000)), left = T.eta - el;
  const fmt = (s) => (s >= 90 ? Math.round(s / 60) + "분" : s + "초");
  const time = left > 0 ? `약 ${fmt(Math.ceil(left / 5) * 5)} 남음` : "곧 끝남";      // 5초 단위로만 바뀐다(1초마다 글이 바뀌어 눈에 걸리지 않게)
  const why = AGENT.say || T.why;
  return { line: [T.stops ? "AI의 시험 — 고장 아님" : "공장은 그대로 돕니다", time, why].filter(Boolean).join(" · "), tip: agentTestLines().join("\n") };
}
const AGENT_PHASES = [["look", "살펴보기"], ["fix", "고치기"], ["run", "다시 돌리기"], ["check", "확인"]];
function qaAgentPhase(name, args) {
  if (/^gxw_(start|fio_refresh|run)$/.test(name)) return "run";
  if (AGENT_DID[name]?.(args)) return "fix";
  if (/^gxw_(watch|takt|repeat|pace|lost|burst)$/.test(name)) return AGENT.fixed ? "check" : "look";
  return AGENT.fixed && /^gxw_(screenshot|views|flow_state)$/.test(name) ? "check" : "look";
}
/* AI가 고치는 중에는 공장이 멈추거나 부품이 어긋나 보이는 것이 정상이다 — 고장으로 오해하지 않게(사용자: "앱이 레더 수정중에 공장이 맛이 가는걸 유저가 오해하지 않도록").
   지금 무엇을 하는 중인지 한 마디 [짧은 글, 풀어 쓴 글] — AI가 안 돌면 null. dirty = 고쳐 넣었는데 아직 처음부터 다시 돌리기 전. */
function qaAgentWork() {
  if (typeof AGENT === "undefined" || !AGENT.on) return null;
  // 사용자: "오해를 막기 위한 메시지를 좀 더 눈에 띄게, 깔끔한 문장으로 — 너무 강한 색은 말고" → 제목 한 줄 + 짧은 설명 한 줄(qaAgentWorkHTML)
  if (AGENT.phase === "run") return ["고친 래더로 처음부터 다시 돌리는 중", "잠깐 모든 설비가 멈춥니다."];
  if (AGENT.dirty) return ["AI가 래더를 고치는 중", "설비가 멈추거나 어긋나 보여도 고장이 아닙니다. 곧 처음부터 다시 돌려 확인합니다."];
  if (AGENT.fixed) return ["AI가 고친 결과를 확인하는 중", "끝 보고가 나오기 전까지는 중간 모습입니다. 멈추는 곳이 있으면 이어서 고칩니다."];
  return ["AI가 원인을 살펴보는 중", "설비를 하나씩 켜 보거나 PLC를 잠깐 세울 수 있습니다. 멈춰 보이는 것은 AI의 시험입니다."];
}
function qaAgentWorkHTML(w) {                                  // 두 곳(Factory IO 화면 위 · QA 상황판)이 같은 모양
  const T = AGENT.test, br = agentTestBrief();
  const head = T?.what ? `AI가 ${T.what}` : w[0];
  return `<span class="aw-ic" aria-hidden="true"></span><span class="aw-tx" title="${esc([w[0], w[1], br.tip].filter(Boolean).join("\n"))}"><b>${esc(head)}</b><span>${esc(br.line || w[1])}</span></span>`;
}
function qaAgentNotePaint() {                                 // Factory IO 화면 창(배치도·영상) 위의 띠
  const body = $("#fioView .fv-body"); if (!body) return;
  let n = $("#fvAgentNote"); const w = qaAgentWork();
  if (!w) { if (n && !n.hidden) n.hidden = true; }
  else {
    if (!n) { n = document.createElement("div"); n.id = "fvAgentNote"; n.className = "fv-agent-note"; body.before(n); }
    const h = qaAgentWorkHTML(w);
    if (n.dataset.h !== h) { n.dataset.h = h; n.innerHTML = h; }
    n.hidden = false;
  }
  $("#tutorPane")?.classList.toggle("agent-busy", !!w);
}
setInterval(qaAgentNotePaint, 1000);
function qaAgentNowPaint(a) {
  const log = $("#qaAgentLog"); if (!log) return;
  let box = $("#qaAgentNow");
  if (!box) { box = document.createElement("div"); box.id = "qaAgentNow"; box.className = "qa-agent-now"; log.before(box); }
  const run = a && ["starting", "running"].includes(a.state);
  box.hidden = !run; if (!run) return;
  const now = AGENT.now || (AGENT.seen ? "다음에 할 일을 정하는 중" : "상황을 파악하는 중");
  const ph = AGENT.phase || "look", pi = AGENT_PHASES.findIndex(([k]) => k === ph);
  const html = `<div class="an-top"><span class="spin"></span><b>${esc(now)}</b><span class="grow"></span><small>${Math.floor(a.sec / 60)}분 ${String(a.sec % 60).padStart(2, "0")}초</small></div>`
    + `<div class="an-ph">` + AGENT_PHASES.map(([k, t], i) => `<span class="${i < pi ? "done" : i === pi ? "cur" : ""}">${i < pi ? "✔ " : ""}${t}</span>`).join("<i>›</i>") + `</div>`
    + (AGENT.goal ? `<div class="an-goal" title="${esc(AGENT.goal)}">시킨 일: ${esc(AGENT.goal.slice(0, 120))}</div>` : "")
    + `<div class="an-test" title="${esc(agentTestBrief().tip + "\n\nAI가 직접 고치고 돌려서 확인한 뒤 보고합니다 — 기다리시면 됩니다. 그사이 적은 글은 대기에 올라가 이 일이 끝나면 이어서 봅니다.")}">${esc(agentTestBrief().line || "기다리시면 됩니다 — AI가 고치고 돌려 확인한 뒤 보고합니다")}${AGENT.fixes ? ` · 고친 것 ${AGENT.fixes}번` : ""}</div>`;
  if (box.dataset.h !== html) { box.dataset.h = html; box.innerHTML = html; }
}
function qaAgentDetail() { return lsGet("gx_agent_detail") === "1"; }
function qaAgentLog(l) {                                      // 파이썬이 준 기록 한 줄 → 화면
  l = { ...l, t: l.at ?? l.t };                               // 시계 시각(at)이 있으면 그것으로(qaLogTime)
  if (l.kind === "tool") {
    const m = /^(\S+)\s*([\s\S]*)$/.exec(l.text) || [], name = m[1] || "";
    let args = {}; try { args = JSON.parse(m[2] || "{}"); } catch (e) { /* 잘린 인자 */ }
    AGENT.now = AGENT_DOING[name]?.(args) || (AGENT_NOW.find(([re]) => re.test(name)) || [])[1] || "";
    AGENT.seen = true; AGENT.phase = qaAgentPhase(name, args);
    AGENT.test = { ...agentTest(name, args), t0: Date.now(), devs: agentDevs(args) };
    const did = AGENT_DID[name]?.(args);
    if (did && !/^gxw_(start|fio_refresh)$/.test(name)) { AGENT.fixed = true; AGENT.dirty = true; AGENT.fixes = (AGENT.fixes || 0) + 1; }
    else if (/^gxw_(start|fio_refresh)$/.test(name)) AGENT.dirty = false;          // 처음부터 다시 돌렸다 = 고친 래더로 깨끗이 시작
    if (did) qaAgentLine("did", did, l.t);
    if (qaAgentDetail()) qaAgentLine("tool", l.text, l.t);
    return;
  }
  if (l.kind === "error" && /^도구가 거절·실패/.test(l.text)) { if (qaAgentDetail()) qaAgentLine("error", l.text, l.t); return; }
  if (l.kind === "info" && /도구를 부르는 대로/.test(l.text)) { qaAgentLine("info", "AI가 공장을 붙잡았습니다 — 찾은 것과 고친 것이 여기에 적힙니다", l.t); return; }
  if (l.kind === "say") { AGENT.now = ""; AGENT.say = String(l.text || "").replace(/^\s*\[답[^\]]*\]\s*/, "").replace(/\[\[([^\]|]+)(?:\|[^\]]*)?\]\]/g, "$1").replace(/\*\*/g, "").split(/\n/)[0].slice(0, 160); if (AGENT.test) AGENT.test = null; }
  if (l.kind === "say" || l.kind === "result") AGENT.lastText = String(l.text || "");
  qaAgentLine(l.kind, l.text, l.t);
}
function qaAgentPaint(a) {
  const run = a && ["starting", "running"].includes(a.state);
  AGENT.on = !!run;
  $("#qaAgent").disabled = !!run; $("#qaAgentStop").hidden = !run;
  $("#qaAsk").textContent = run ? "대기에 올리기" : "AI에게 시키기"; $("#qaAsk").classList.toggle("primary", !run);
  $("#qaUndo2").disabled = $("#qaRerun2").disabled = !!run;
  $("#qaAgentState").innerHTML = !a ? "" : run ? `<span class="spin"></span> AI가 하는 중 · ${Math.floor(a.sec / 60)}분 ${a.sec % 60}초` :
    a.state === "done" ? `끝 · ${Math.floor(a.sec / 60)}분 ${a.sec % 60}초` : a.state === "stopped" ? "멈춤" : `실패 — ${esc(a.error || "")}`;
  for (const l of a?.log || []) qaAgentLog(l);
  if (a) AGENT.n = a.n;
  if (run && AGENT.now) $("#qaAgentState").insertAdjacentHTML("beforeend", ` · <b>${esc(AGENT.now)}</b>`);
  qaAgentNowPaint(a);
  qaLogStick();                                               // 1초마다 한 번 더(위의 띠·상태 줄·단추 줄의 높이가 바뀌어 기록 창이 줄어든 경우)
  if (a?.model) $("#qaAgentState").insertAdjacentHTML("beforeend", ` <small class="qa-agent-model" title="이번에 답하는 AI 모델 — 바꾸려면 설정 → AI 연결 → 모델">${esc(a.model)}</small>`);
}
/* 끝난 일이 '찾기만 하고 고친 것 없음'인가: 고친 도구가 한 번도 없고(AGENT.fixes) · 마지막 말이 빠진 것·안 되는 것을 말하고 · 물어보기만 한 요청이 아니고 · 이 요청에 이미 한 번 이어서 시키지 않았을 때
   (사용자: AI가 "턴테이블을 돌리는 단계와 꺾이는 컨베이어가 설계에 아예 없습니다"로 끝낸 화면 — "단계가 없으면 래더 수정해서 단계를 맞추겠다고까지 진행해야지 여기서 끝내는 게 맞냐") */
function qaAgentDiagOnly(a) {
  if (!a || a.state !== "done" || AGENT.fixes || !AGENT.lastText || AGENT.pushedFor === AGENT.goal || /^\(앱이 이어서\)/.test(AGENT.goal || "")) return false;   // 이어서 시킨 일은 다시 잇지 않는다
  if (/[?？]\s*$|알려|뭐야|무엇|왜 |설명|고치지는 마|고치지 마|확인만/.test(AGENT.goal || "")) return false;
  return /없습니다|없다|없어|없음|빠져|빠진|안 돕|안 돌|쓰지 않|안 씀|안 맞|멈춰|막혀|못 갑|못 감/.test(AGENT.lastText);
}
async function qaAgentTick() {
  clearTimeout(AGENT.timer);
  const r = await window.pywebview.api.qa_agent_poll(AGENT.n);
  qaAgentPaint(r.agent);
  qaNotesRead(r.notes_read);
  if (!(r.agent && ["starting", "running"].includes(r.agent.state)) && QA.noteIds) QA.noteIds = QA.noteIds.map(() => null);      // 끝났다 — 못 읽힌 것은 보통 대기로(끝난 뒤 이어서 시킨다)
  if (r.agent && ["starting", "running"].includes(r.agent.state)) { AGENT.timer = setTimeout(qaAgentTick, 1000); return; }
  if (r.agent && AGENT.started) {                             // 끝났다 — 바뀐 래더를 다시 읽고, 대기에 올려 둔 글이 있으면 이어서 시킨다
    AGENT.started = false; QA.autoAt = Date.now();
    toast(r.agent.state === "done" ? "AI가 끝냈습니다 — 보고를 보세요" : r.agent.error || "AI가 멈췄습니다", r.agent.state !== "done", 6000);
    if (typeof fixRefresh === "function") { try { await fixRefresh(); } catch (e) { /* 다음에 */ } }
    if (QA.notes.length && r.agent.state !== "stopped") { QA.typed = true; const n = QA.notes.splice(0); QA.pendingImgs = [...(QA.pendingImgs || []), ...qaNotesTakeImgs()]; qaNotesPaint(); qaAgentAsk(n.join("\n"), n.join(" / ")); }
    else if (QA.on && !MANUAL.on && qaAgentDiagOnly(r.agent) && qaAutoBudget()) {
      qaAutoSpend();                     // 진단만 하고 끝냄("○○ 단계가 없습니다")·고친 것 없음 → 앱이 한 번 이어서 시킨다
      AGENT.pushedFor = AGENT.goal;
      const found = AGENT.lastText.replace(/\s+/g, " ").slice(0, 600);
      qaAgentLine("info", "앱: AI가 찾기만 하고 고치지 않아 이어서 고치게 합니다", Date.now() / 1000);
      qaAgentAsk(`방금 찾은 것을 그대로 고쳐라 — 진단만 하고 끝내지 말 것. 찾은 것: "${found}". 빠진 단계·설비·컨베이어는 gxw_units로 그 설비의 할 일·센서·컨베이어를 보고 설계에 넣고(gxw_design_apply 또는 gxw_units apply · gxw_unit_setup), gxw_start로 돌려 확인한 뒤 보고할 것.`,
        "(앱이 이어서) 찾은 것을 고치고 돌려 확인");
    }
  }
}
/* QA 칸의 요청 하나(본 문제 · 래더 수정 · 조건 추가)를 도구를 쥔 AI에게 — 예전의 '수정안만 내는 AI'(design_fix)는 태그 잇기·실험을 못 해 "아무리 해달라고 해도 안 됐다"(사용자).
   AI가 하는 중이면 대기에 올리고 끝나면 이어서 시킨다. */
async function qaAgentSync() {                               // 화면을 다시 읽었거나 패널을 열었을 때: AI가 이미 일하는 중이면 그 기록을 이어서 보인다
  if (AGENT.on || AGENT.started) return;
  let r = null; try { r = await window.pywebview.api.qa_agent_poll(AGENT.n); } catch (e) { return; }
  if (!r?.agent || !["starting", "running"].includes(r.agent.state)) return;
  AGENT.started = true; qaAgentPaint(r.agent); qaAgentTick();
}
async function qaAgentAsk(goal, shown, full) {
  goal = (goal || "").trim();
  if (!QA.on) { await qaStart(); if (!QA.on) return; }           // 공장을 고치는 일은 QA 세션에서만(해설 패널은 학습용 — 역할을 겹치지 않는다)
  if ($("#tutorPane").hidden && typeof openTutor === "function") await openTutor();      // 기록·보고가 보이게
  await qaAgentSync();
  if (AGENT.on) { if (goal) qaNoteAdd(shown || goal); return; }
  if (!full && !goal) { toast("무엇을 할지 아래 칸에 적으세요 — 예: 초록 베이스는 푸셔 0으로 밀어 내 줘 / 컨베이어가 멈춰서 부품이 서 있다", true, 6000); $("#tutorInput").focus(); return; }
  AGENT.on = true; AGENT.n = 0;
  Object.assign(AGENT, { now: "", seen: false, phase: "look", fixed: false, dirty: false, fixes: 0, lastText: "", goal: shown || goal || (full ? "공장 전체를 끝까지 돌게 맞추기" : "") });
  if (typeof mentionDetail === "function") {                  // 배치도에서 언급한 설비(@[이름]) → 그 설비의 종류·자리·장치를 글 끝에(mention.js)
    const md = mentionDetail(goal);
    if (md) { if (!shown) shown = goal; goal += md; }
    const fl = typeof matFlowAttach === "function" && !goal.includes("[사용자가 배치도에서 정한 재료 흐름") ? matFlowAttach(goal) : "";
    if (fl) { if (!shown) shown = goal; goal += fl; }          // "흐름도대로" 같은 말이면 화면의 흐름도 내용을 같이(matflow.js)
    setTimeout(mentionPaint, 0);
  }
  // 대기에 올려 둔 피드백에 붙어 있던 그림(QA.pendingImgs) + 입력칸에 붙여 둔 그림(paste.js) — AI가 gxw_user_images로 본다
  const imgs = [...(QA.pendingImgs || []), ...(typeof shotsTake === "function" ? shotsTake() : [])].slice(0, 4);
  QA.pendingImgs = [];
  const typed = !!QA.typed && !full; QA.typed = false;
  qaAgentLine("me", shown || goal || "공장 전체를 맡김", null, imgs, typed);
  const r = await window.pywebview.api.qa_agent_start(full ? { goal, images: imgs } : { goal, mode: "ask", images: imgs });
  if (!r.ok) { AGENT.on = false; qaAgentLine("error", r.error || "시작하지 못했습니다"); return; }
  AGENT.started = true;
  qaAgentPaint(r.agent); qaAgentTick();
}
function qaAgentStart() {
  if (!confirm("공장 전체를 AI에게 맡길까요? 시작부터 끝까지 돌 때까지 스스로 실험하고 고칩니다 — 오래 걸리고(수십 분) 공장이 여러 번 다시 시작됩니다. 한 가지만 고치려면 아래 칸에 적고 [AI에게 시키기]를 쓰세요.")) return;
  const input = $("#tutorInput"), goal = (input.value || "").trim(); input.value = "";
  qaAgentAsk(goal, goal ? `공장 전체 맡김 · ${goal}` : "", true);
}
document.addEventListener("click", (e) => {
  if (e.target.closest("#qaAgent")) qaAgentStart();
  else if (e.target.closest("#qaAsk")) qaSend();
  else if (e.target.closest("#qaAgentStop")) api("qa_agent_stop");
  else if (e.target.closest("#qaRerun2")) qaReset();
  else if (e.target.closest("#qaUndo2")) api("fix_undo").then(async (r) => {
    if (!r?.ok) return;
    await fixRefresh(); qaAgentLine("info", "마지막 수정을 되돌렸습니다(래더 · 설계)"); toast("마지막 수정을 되돌렸습니다");
  });
});

/* 자동으로 띄우는 AI는 한 시간에 몇 번까지(2026-12-06 사용자: "앱이 토큰을 너무 무식하게 많이 먹는다") — 자동 고치기 한 번이 AI 대화 하나(수십 차례 · 차례마다 지침·도구 목록을 다시 읽음)라,
   아이템·구간마다 3번씩 따로 세던 예전엔 멈춘 곳이 많으면 끝없이 돌았다. 사용자가 직접 시킨 것은 세지 않는다. localStorage gx_auto_hour(기본 4, 0 = 자동 안 함). */
function qaAutoBudget() {
  const max = Number(lsGet("gx_auto_hour") ?? 4);
  const now = Date.now(); QA.autoRuns = (QA.autoRuns || []).filter((t) => now - t < 3600e3);
  if (QA.autoRuns.length < max) return true;
  if (!QA.autoCapToast || now - QA.autoCapToast > 600e3) {
    QA.autoCapToast = now;
    toast(max ? `자동 고치기는 한 시간에 ${max}번까지만 합니다(토큰 절약) — 더 고치려면 아래 칸에 적어 직접 시키세요` : "자동 고치기가 꺼져 있습니다(gx_auto_hour = 0)", true, 8000);
  }
  return false;
}
function qaAutoSpend() { (QA.autoRuns ||= []).push(Date.now()); }
function qaItemAuto(items) {
  if (AGENT.on) return;
  if (!QA.on || !qaItemAutoOn() || QA.busy || Tutor.busy || QA.itemAuto) return;
  if (!(QA.st?.lines || []).some(qaStalled) && !items.some((x) => x.stuck && !x.done) && !(QA.st?.timing || []).length) return;
  if (!["idle", "applied"].includes(QA.fix.state) || Date.now() - (QA.autoAt || 0) < 20000) return;   // 방금 고쳐 다시 돌렸으면 잠깐 지켜본다
  if (!qaAutoBudget()) return;
  const stuck = items.filter((x) => x.stuck && !x.done).sort((a, b) => b.secs - a.secs);
  for (const it of stuck) {
    const k = qaItemKey(it), n = (QA.itemTries[k] || []).length;
    if (n >= QA_ITEM_MAX) { if (!(QA.gaveUp ||= {})[k]) { QA.gaveUp[k] = true; toast(`아이템 #${it.id}의 구간은 AI가 ${n}번 고쳐도 풀리지 않았습니다 — 무엇이 보이는지 적어서 다시 시키거나 설비 위치를 확인하세요`, true, 9000); } continue; }
    QA.itemAuto = true; qaAutoSpend();
    qaPickItem(it.id, true).then(() => { if (QA.item === it.id) qaItemSend("", true); else QA.itemAuto = false; });
    return;
  }
  if (stuck.length) return;
  /* 멈춘 것은 없지만 헛도는 설비가 있다(timing.py — 집게가 빈손으로 오르내림 · 고정 장치가 부품 없이 닫힘 · 멈춤 날·팔레트가 어긋남) → 그것도 스스로 고치게 */
  for (const f of QA.st?.timing || []) {
    const k = "timing:" + f.dev, n = (QA.itemTries[k] || []).length;
    if (n >= QA_ITEM_MAX) continue;
    QA.itemAuto = true; QA.itemKey = k; qaAutoSpend();
    qaFixAsk("앱이 기록에서 헛도는 설비를 찾았다(줄은 멈추지 않았지만 부품과 어긋나게 움직인다):\n" + (QA.st.timing || []).map((x) => "- " + x.text).join("\n")
      + "\n이 설비가 움직이는 때를 부품이 실제로 와 있을 때로 고쳐라(그 단계의 until을 부품을 보는 센서로, 집기 전에 기다리는 단계, 집은 뒤 '집힌 것 있음'을 기다리기). 기록에서 센서가 켜지는 때를 확인하고 고칠 것."
      + qaItemTriesText(k), `자동 · 헛도는 설비 · ${(f.name || f.dev).split(" | ").pop()}`);
    if (FVMAP.L && f.part != null) FVMAP.setFocus([f.part], ["헛돎"]);
    return;
  }
  /* 아이템으로는 못 잡았지만 줄이 멈춰 있다(추적이 놓친 아이템 · 센서를 못 지난 아이템) → 그 줄의 멈춘 단계를 */
  for (const l of (QA.st?.lines || []).filter(qaStalled).sort((a, b) => b.secs - a.secs)) {
    const k = `line:${l.name}:${l.k}`, n = (QA.itemTries[k] || []).length;
    if (n >= QA_ITEM_MAX) continue;
    QA.itemAuto = true; QA.itemKey = k; qaAutoSpend();
    qaFixAsk(qaProblem(l) + "\n앱이 이 줄이 멈춘 것을 알아채고 스스로 묻는다. 목표는 부품이 흐름대로 끝까지 가는 것 — 고침 없이 끝내지 말 것." + qaItemTriesText(k), `자동 · 멈춘 줄 · ${l.name} ${l.k}/${l.n}단계`);
    return;
  }
}
/* QA의 세 단계(사용자: "하나씩 보내면서 성공하는지 확인 > 연속으로 보내서 성공 및 잘못되는 것 QA > 최종 래더 및 공장 설비 확정" · "하나씩 보내는 시험 중이라는 걸 알 수 있게"):
   ① 하나씩 — Emitter가 앞선 아이템이 줄을 다 지나간 뒤에만 다음 것을 낸다(설계의 start_outs, 래더의 M998 = 0). 본 흐름이 QA_PHASE_OK번 끝까지 가면 스스로 ②로.
   ② 연속 — M998 = 1(래더는 그대로, 비트만). 쌓임·부딪힘·짝 안 맞음을 본다. 멈추면 AI가 고친다. QA_PHASE_OK2번 끝까지 가고 멈춘 것이 없으면 ③을 누를 수 있다.
   ③ 확정 — QA를 끝내고 ⑤ 완성·설명으로(래더 저장 · 설명서).
   고친 뒤에는 그 단계의 성공 횟수를 다시 센다. 설계가 Emitter를 늘 켜 두는 예전 것이면 먼저 [하나씩 보내는 시험으로 바꾸기](qa_feed_setup — AI 없이). */
const QA_PHASE_OK = 2, QA_PHASE_OK2 = 3;
(function () {
  const el = document.createElement("div"); el.id = "qaPhase"; el.className = "qa-phase"; el.hidden = true;
  $("#qaBoard").before(el);
  el.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-qaphase]"); if (!b) return;
    const a = b.dataset.qaphase;
    if (a === "setup") { b.disabled = true; const r = await api("qa_feed_setup"); if (r?.ok) { toast(`Emitter를 한 번에 하나씩 보내게 바꿨습니다 (${r.notes.join(", ")}) — 처음부터 다시 돌립니다`, false, 6000); await fixRefresh(); $("#fixUndo").disabled = false; QA.phaseBase = null; if (typeof qaReset === "function") await qaReset(); } }
    else if (a === "cont") { await api("qa_feed", true); QA.phaseBase = null; toast("연속 투입으로 넘어갑니다 — 아이템이 잇달아 나옵니다"); }
    else if (a === "single") { await api("qa_feed", false); QA.phaseBase = null; toast("한 번에 하나씩 보내는 시험으로 돌아갑니다"); }
    else if (a === "final") { if (!confirm("지금 래더와 공장 설정으로 확정할까요?\nQA를 끝내고 [완성 · 설명] 단계로 갑니다(래더 저장 · 학생용 설명 만들기).")) return; qaEnd(); FLOW.saved.done[4] = true; flowGo(5); }
    QA.phaseHtml = "";
  });
})();
function qaPhasePaint(r) {
  const el = $("#qaPhase"), f = r?.feed;
  if (!QA.on || !r?.design || !f) { el.hidden = true; return; }
  const done = r.lines?.[0]?.done || 0, stuck = (r.items || []).filter((x) => x.stuck && !x.done).length;
  const ph = !f.can ? 0 : f.cont ? 2 : 1;
  if (QA.phaseNow !== ph || QA.phaseBase == null || done < QA.phaseBase) { QA.phaseNow = ph; QA.phaseBase = done; }
  const ok = done - QA.phaseBase;
  if (ph === 1 && ok >= QA_PHASE_OK && !stuck && !QA.phaseBusy && r.run && r.m0 && !r.agent_hold) {       // 하나씩이 됐다 → 스스로 연속으로
    QA.phaseBusy = true;
    api("qa_feed", true).then(() => { QA.phaseBusy = false; QA.phaseBase = null; toast(`하나씩 보내는 시험 통과(${ok}번 끝까지 감) — 이제 연속으로 보내며 시험합니다`, false, 7000); });
  }
  const step = (n, t, cls) => `<span class="ph ${cls}"><b>${n}</b>${t}</span>`;
  const bar = step("①", "하나씩 보내기", ph === 1 ? "now" : ph === 2 ? "done" : "todo") + `<span class="ph-arrow">›</span>` + step("②", "연속으로 보내기", ph === 2 ? "now" : "todo")
    + `<span class="ph-arrow">›</span>` + step("③", "래더 · 설비 확정", "todo");
  let msg, acts;
  if (ph === 0) {
    msg = `지금 설계는 Emitter를 <b>늘 켜 둡니다</b>${f.always?.length ? ` (${f.always.map((x) => esc((x.name || x.dev).split(" | ").pop())).join(", ")})` : ""} — 래더는 줄마다 아이템 하나만 따라가서, 계속 나오는 아이템이 입구에 쌓여 서 있게 됩니다.`;
    acts = `<button class="btn primary small" data-qaphase="setup">하나씩 보내는 시험으로 바꾸기</button>`;
  } else if (ph === 1) {
    msg = `<b>하나씩 보내는 시험 중입니다</b> — 앞선 아이템이 끝까지 간 뒤에 다음 아이템이 나옵니다. 끝까지 간 횟수 <b>${ok} / ${QA_PHASE_OK}</b>${stuck ? ` · 멈춘 아이템 ${stuck}개(AI가 고치는 중이거나 고칠 차례)` : ""}. ${QA_PHASE_OK}번 되면 연속 투입으로 넘어갑니다.`;
    acts = `<button class="btn small" data-qaphase="cont" title="기다리지 않고 지금 연속 투입으로">연속으로 넘어가기</button>`;
  } else {
    const ready = ok >= QA_PHASE_OK2 && !stuck && !(r.timing || []).length;
    msg = `<b>연속으로 보내는 시험 중입니다</b> — 아이템이 잇달아 나옵니다. 쌓임 · 부딪힘 · 삐뚤게 고정 · 짝이 안 맞는 것을 봅니다. 끝까지 간 횟수 <b>${ok}</b>${stuck ? ` · <b class="bad-note">멈춘 아이템 ${stuck}개</b>` : " · 멈춘 것 없음"}.`
      + (ready ? " 이대로 확정해도 됩니다." : ` ${QA_PHASE_OK2}번 넘게 끝까지 가고 멈춘 것이 없으면 확정할 수 있습니다.`);
    acts = `<button class="btn small" data-qaphase="single">하나씩으로 돌아가기</button><button class="btn small" data-qalook title="지금 Factory IO 화면을 AI가 보고 삐뚤게 고정된 아이템 · 짝이 안 맞는 조립을 찾아 고칩니다(멈춘 것이 없어도)">화면 보고 점검</button>`
      + `<button class="btn ${ready ? "primary" : ""} small" data-qaphase="final">③ 래더 · 설비 확정 →</button>`;
  }
  if (r.missing?.length) {                                   // 빠진 것으로 보이는 설비(combos.py — 설비 세트 추론): 앱이 그 장면의 같은 설비를 본떠 넣는다
    const ko = { sensor: "센서", emitter: "Emitter", remover: "Remover" };
    msg += `<br><b class="bad-note">빠진 것으로 보이는 설비 ${r.missing.length}개</b> — 앱이 알아서 넣을 수 있습니다(이 장면의 같은 설비를 본뜸).`
      + `<details class="ph-miss"><summary>무엇을 왜 넣는지 보기</summary>${r.missing.map((o) => `<div class="ph-m" data-qamiss="${o.on}"><b>${ko[o.kind]} · ${esc(o.name)}</b><span>${esc(o.why)}</span></div>`).join("")}</details>`;
    acts += `<button class="btn small" data-qamissshow title="넣을 자리 곁의 설비를 배치도에 표시합니다">배치도에서 자리 보기</button>`
      + `<button class="btn small" data-qacombo="test" title="원본은 그대로 두고 사본 장면에 넣습니다 — Factory IO에서 열어 먼저 봅니다">사본 장면에 넣어 시험</button>`
      + (S.settings.scene_install_ok ? `<button class="btn primary small" data-qacombo="real">빠진 설비 ${r.missing.length}개 설치</button>` : `<span class="qa2-sub">원본 장면에 넣는 것은 사본이 Factory IO에서 열리는 것을 확인할 때까지 막아 두었습니다</span>`);
  }
  if (r.timing?.length) msg += `<br><b class="bad-note">헛도는 설비 ${r.timing.length}개</b> — ${r.timing.slice(0, 3).map((x) => esc((x.name || x.dev).split(" | ").pop()) + `(${x.bad}/${x.acts}번)`).join(", ")}: 부품과 어긋나게 움직입니다${qaItemAutoOn() ? " (AI가 고칩니다)" : ""}.`;
  if (r.wh_sort) {                                           // 창고 분류 기준(whsort.py): 어느 스태커 크레인으로 보낼지 — 사용자가 바꾼다
    const w = r.wh_sort, t = w.targets || [];
    msg += `<br><b>창고 분류</b>: ${esc(w.text)} · 보낸 팔레트 ${t.map((x, i) => `${esc(x.label)} ${w.sent?.[i] ?? 0}개`).join(", ")}`;
    acts += `<button class="btn small" data-whsort title="팔레트를 어느 크레인으로 보낼지 기준을 바꿉니다(래더를 다시 만듭니다)">창고 분류 기준 바꾸기</button>`;
  }
  const html = `<div class="ph-bar">${bar}</div><div class="ph-msg">${msg}</div><div class="ph-acts">${acts}</div>`;
  if (QA.phaseHtml !== html) { QA.phaseHtml = html; el.innerHTML = html; }
  el.hidden = false;
}
/* 빠진 설비 한 번에 설치(사용자: "서로 combination으로 잘 엮이는 설비들 세트가 있잖아. 그 정도 추론하고 필요한 부분에 알아서 설치하게"):
   combos.suggest가 찾은 것(움직이는 설비 앞의 센서 · 센서 없는 긴 컨베이어 · 팔레트 줄 맨 앞의 Emitter · 줄 끝의 Remover)을 장면 파일에 넣는다 → Factory IO가 다시 연다.
   Factory IO가 본떠 넣은 설비를 받아 주는지는 확인 전 → [사본 장면에 넣어 시험]으로 먼저 볼 수 있다. */
async function qaComboApply(test) {
  const n = QA.st?.missing?.length || 0; if (!n) return;
  if (test) {
    const r = await api("scene_combo_apply", { test: true });
    if (!r?.ok) return;
    if (confirm(`사본 장면에 설비 ${r.n}대를 넣었습니다.\n${r.path}\n\nFactory IO에서 이 사본을 열어 볼까요? (자리·방향이 맞는지 확인용 — 지금 장면은 닫힙니다)`)) { lsSet("gx_fr_ok", "1"); await fioRefresh(true, false, r.path); }
    return;
  }
  if (!confirm(`이 프로젝트의 장면에 빠진 설비 ${n}대를 넣을까요?\n\n· 장면 파일을 고칩니다(원본은 백업). 새 태그를 I/O에 넣고, 새 Emitter·Remover는 설계·래더에도 넣습니다([되돌리기]로 래더·설계는 되돌립니다).\n· Factory IO에서 장면을 다시 엽니다 — 저장하지 않은 변경은 사라집니다.\n· Factory IO가 받아 주지 않으면 백업 파일로 되돌리세요. 걱정되면 [사본 장면에 넣어 시험]을 먼저 하세요.`)) return;
  const r = await api("scene_combo_apply", {});
  if (!r?.ok) return;
  const devs = r.added.flatMap((a) => a.tags.map((t) => `${t.device} ${t.name}`));
  toast(r.note || `설비 ${r.n}대를 넣었습니다 (${devs.slice(0, 4).join(", ")}${devs.length > 4 ? " …" : ""}) — Factory IO에서 장면을 다시 엽니다. 새 센서는 QA에서 AI가 쓰게 됩니다`, !!r.note, 10000);
  await fixRefresh(); if (r.can_undo) $("#fixUndo").disabled = false;
  QA.phaseHtml = ""; lsSet("gx_fr_ok", "1");
  QA.installed = { path: r.path, backup: r.backup };          // 다시 연 뒤 Factory IO가 정말 열었는지 본다(못 열었으면 백업으로)
  await fioRefresh(true, false, r.path);
}
/* 설비를 넣고 Factory IO를 다시 연 뒤: Factory IO가 그 장면을 못 열었으면(Player.log) 백업으로 되돌리고 다시 연다 — 사용자의 장면이 망가진 채 남지 않게 */
async function installAfterRefresh() {
  const it = QA.installed; if (!it) return;
  QA.installed = null;
  const r = await api("scene_open_check", it.path, it.backup);
  if (!r?.ok || !r.failed) return;
  alert(`Factory IO가 설비를 넣은 장면을 열지 못했습니다.\n${r.error || ""}\n\n` + (r.restored ? "장면 파일을 넣기 전의 백업으로 되돌렸습니다. Factory IO에서 다시 엽니다." : `백업으로 되돌리지 못했습니다 — 이 파일로 직접 되돌리세요:\n${it.backup}`));
  if (r.restored) { await fixRefresh(); QA.phaseHtml = ""; await fioRefresh(true, false, it.path); }
}
/* 창고 분류 기준 창(사용자: "RFID 인식으로 분류 기준을 나누고 stacker 2개에 분배 … 나중에 유저가 그 기준을 변경할 수 있도록") */
async function whSortOpen() {
  let w = QA.st?.wh_sort;
  if (!w) { const st = await window.pywebview.api.qa_state(); w = st?.ok && st.wh_sort; }      // QA를 켜지 않아도 연다
  if (!w) { toast("이 프로젝트의 공정 설계에는 창고 분류(두 크레인으로 나누기) 설정이 없습니다", true, 6000); return; }
  const t = w.targets || [], A = esc(t[0]?.label || "첫째"), B = esc(t[1]?.label || "둘째");
  const OPT = {                                              // 방식마다 제목 · 어디로 가는지(whsort.MODES와 같은 열쇠)
    parity: ["번호 짝수 / 홀수로 나누기", `짝수 → <b>${A}</b> · 홀수 → <b>${B}</b>`],
    parity_swap: ["짝수 / 홀수 거꾸로", `홀수 → <b>${A}</b> · 짝수 → <b>${B}</b>`],
    below: ["번호 기준값으로 나누기", `N보다 작으면 → <b>${A}</b> · N 이상 → <b>${B}</b>`],
    free: ["분류 없이 비어 있는 크레인으로", `${B}의 길이 비어 있으면 ${B}, 아니면 ${A}`],
    only0: [`모두 ${A}로`, `${B}는 쓰지 않음`],
    only1: [`모두 ${B}로`, `${A}는 쓰지 않음`],
  };
  let d = $("#whSortDlg");
  if (!d) { d = document.createElement("dialog"); d.id = "whSortDlg"; d.className = "wh-sort"; document.body.append(d); }
  d.innerHTML = `<header class="wh-head"><h3>창고 분류 기준</h3><button class="wh-x" id="whClose" title="닫기">✕</button></header>`
    + `<p class="wh-desc">팔레트가 입고 RFID 리더를 지날 때 읽은 일련번호로 어느 크레인에 쌓을지 정합니다.</p>`
    + `<div class="wh-now"><div><span>지금 기준</span><b>${OPT[w.mode]?.[0] || esc(w.text)}</b></div><div><span>보낸 팔레트</span><b>${t.map((x, i) => `${esc(x.label)}: ${w.sent?.[i] ?? 0}개`).join("<br>")}</b></div>`
    + `<div><span>마지막 RFID 번호</span><b>${w.rfid || "아직 없음"}</b></div></div>`
    + `<div class="wh-list">` + Object.keys(w.modes || OPT).filter((k) => OPT[k]).map((k) => `<label class="wh-opt${k === w.mode ? " on" : ""}">`
      + `<input type="radio" name="whm" value="${k}" ${k === w.mode ? "checked autofocus" : ""}><span class="wh-txt"><b>${OPT[k][0]}</b><small>${OPT[k][1]}</small>`
      + (k === "below" ? `<span class="wh-n">N = <input type="number" id="whVal" value="${+w.value || (w.rfid || 0)}"></span>` : "") + `</span></label>`).join("") + `</div>`
    + `<footer class="wh-foot"><span class="wh-note">적용하면 래더를 다시 만들어 바로 넣습니다 · [되돌리기] 가능</span><button class="btn small" id="whCancel">닫기</button><button class="btn primary small" id="whApply">적용</button></footer>`;
  d.querySelectorAll("input[name=whm]").forEach((r) => r.onchange = () => d.querySelectorAll(".wh-opt").forEach((l) => l.classList.toggle("on", l.contains(r) && r.checked)));
  d.querySelector("#whClose").onclick = d.querySelector("#whCancel").onclick = () => d.close();
  d.querySelector("#whApply").onclick = async () => {
    const m = d.querySelector("input[name=whm]:checked")?.value; if (!m) return;
    const r = await api("wh_sort_set", m, +d.querySelector("#whVal").value || 0);
    if (r?.ok) { toast(`창고 분류 기준을 바꿨습니다 — ${r.text}`, false, 6000); d.close(); QA.phaseHtml = ""; await fixRefresh(); $("#fixUndo").disabled = false; }
    else alert(r?.error || "바꾸지 못했습니다");
  };
  d.showModal();
}
/* 분류 기준 창 — 분류에 쓰이는 설비 모두(사용자: "분류는 창고만 하는 게 아니잖아. pusher나 blade, turn table, pickandplace, wheel sorter, arm sorter, positioner … 그 설비와 센서들의 연관관계를 구성해서 유저가 분류 기준을 설정할 수 있게").
   설비마다 카드: 지금 기준 · 기준으로 쓸 센서(곁의 것, 무엇인지 알려 주는 센서 먼저) · 조건 → [적용] = Api.sort_set.
   설계가 그 설비를 이미 움직이고 있으면 조건만 바꿔 래더를 다시 만들고, 아니면(안 쓰는 설비 · 태그가 안 이어진 설비) 그 기준을 도구를 쥔 AI에게 넘긴다. */
const SORT = { pts: [] };
function sortEditHTML(pt, simple) {
  const s = pt.sensors.find((x) => x.dev === simple?.dev) || pt.sensors[0];
  if (!s) return `<span class="so-sub">곁(5 m 안)에 기준으로 쓸 센서가 없습니다 — 아래 칸에서 AI에게 말로 시키세요.</span>`;
  const same = simple && simple.dev === s.dev, vals = same ? (simple.values || []).map(String) : [];
  const sel = `<select data-sodev title="기준으로 쓸 센서 — 이 설비에서 가까운 순(무엇인지 알려 주는 센서가 먼저)">` + pt.sensors.map((x) =>
    `<option value="${esc(x.dev)}" ${x.dev === s.dev ? "selected" : ""}>${esc(x.name || x.dev)} · ${esc(x.dev)} · ${x.dist} m${x.now == null ? "" : ` · 지금 ${x.word ? x.now : x.now ? "켜짐" : "꺼짐"}`}</option>`).join("") + `</select>`;
  let cond;
  if (!s.word) cond = `<select data-soop><option value="on" ${same && simple.op === "off" ? "" : "selected"}>켜지면</option><option value="off" ${same && simple.op === "off" ? "selected" : ""}>꺼지면</option></select>`;
  else if (s.values) cond = `<span class="so-vals">` + Object.entries(s.values).map(([v, nm]) => `<label><input type="checkbox" data-soval value="${v}" ${vals.includes(v) ? "checked" : ""}> ${esc(nm)} <small>${v}</small></label>`).join("") + `</span>`;
  else cond = `<select data-soop>${["=", "<>", ">", ">=", "<", "<="].map((o) => `<option ${same && simple.op === o ? "selected" : ""}>${o}</option>`).join("")}</select><input type="number" data-sonum value="${vals[0] ?? (s.now ?? 0)}">`;
  return `<div class="so-row"><span class="so-lab">센서</span>${sel}</div><div class="so-row"><span class="so-lab">${s.word ? (s.values ? "이것일 때" : "값이") : "신호가"}</span>${cond}</div>`;
}
/* 적용 단추는 창에 하나(사용자: "적용은 저 전체 창에 하나만 있으면 되잖아", "선택 해제했을 때도 적용되게 — 변경점이 생긴 거잖아"):
   카드마다 처음 값(data-base)과 지금 값을 견줘 달라진 카드를 세고, 아래의 [적용]이 달라진 것 모두를 차례로 넣는다. 값을 모두 해제한 것도 변경이다(= 어느 값에도 움직이지 않음). */
function sortRead(card) {
  const dev = $("[data-sodev]", card)?.value || "", op = $("[data-soop]", card)?.value || "=";
  const values = $("[data-sonum]", card) ? [$("[data-sonum]", card).value] : [...card.querySelectorAll("[data-soval]:checked")].map((c) => c.value);
  return { dev, op, values };
}
function sortDirtyCards() {
  return $$("#sortDlg .so-list [data-sopart]").filter((c) => sortSimpleDirty(c) || (typeof eqRtDirty === "function" && eqRtDirty(c)));
}
function sortSimpleDirty(c) { return !!$("[data-sodev]", c) && c.dataset.base !== undefined && JSON.stringify(sortRead(c)) !== c.dataset.base; }
function sortDirtyPaint() {
  const d = $("#sortDlg"); if (!d) return;
  $$(".so-list [data-sopart]", d).forEach((c) => c.classList.remove("so-dirty"));
  const dirty = sortDirtyCards(); dirty.forEach((c) => c.classList.add("so-dirty"));
  const b = $("[data-soapplyall]", d), n = $("#soDirtyN", d); if (!b) return;
  b.disabled = !dirty.length; b.textContent = dirty.length ? `바꾼 ${dirty.length}곳 적용` : "적용";
  if (n) n.textContent = dirty.length ? `바꾼 설비 ${dirty.length}대 — 적용하면 래더를 다시 만들어 넣습니다` : "바꾼 것이 없습니다";
}
async function sortApplyAll() {
  const d = $("#sortDlg"), dirty = sortDirtyCards(); if (!dirty.length) return;
  const b = $("[data-soapplyall]", d); b.disabled = true; b.textContent = "적용하는 중…";
  const ok = [], asks = [], errs = [];
  for (const card of dirty) {
    const pt = SORT.pts.find((p) => p.part === +card.dataset.sopart);
    if (typeof eqRtDirty === "function" && eqRtDirty(card)) {   // [자세히 설정]을 고쳤으면 그것이 그 설비의 기준이다(위의 간단한 칸보다 먼저)
      const rr = await eqRtApply(card);
      if (rr.ok) { ok.push(`${rr.name}: ${rr.text}`); (SORT.applied ||= {})[pt.part] = rr.text; SORT.lastApplied = pt.part; } else errs.push(`${pt.name} — ${rr.error}`);
      continue;
    }
    const res = await api("sort_set", pt.part, sortRead(card));
    if (res?.ok) { ok.push(`${res.name}: ${res.text}`); (SORT.applied ||= {})[pt.part] = `분류 기준: ${res.text}`; SORT.lastApplied = pt.part; }
    else if (res?.ask) asks.push({ ask: res.ask, name: pt.name, text: res.text });
    else errs.push(`${pt.name} — ${res?.error || "바꾸지 못했습니다"}`);
  }
  if (typeof EQ !== "undefined") EQ.info = null;
  if (ok.length) { toast(`${ok.length}곳을 바꿨습니다 — ${ok.slice(0, 3).join(" / ")}${ok.length > 3 ? " …" : ""}`, false, 7000); await fixRefresh(); if ($("#fixUndo")) $("#fixUndo").disabled = false; }
  if (errs.length) alert("적용하지 못한 것:\n" + errs.join("\n"));
  if (asks.length) {
    d.close(); toast("설계에 새로 넣어야 하는 설비는 AI에게 맡겼습니다 — AI 해설 창의 기록을 보세요", false, 7000);
    qaAgentAsk(asks.map((a) => a.ask).join("\n\n"), "분류 기준: " + asks.map((a) => `${a.name} — ${a.text}`).join(" / "));
    return;
  }
  sortOpen();
}
function sortCardHTML(pt) {
  const u = pt.used, outs = pt.outs.map((o) => `${o.dev}`).join(" · ");
  const now = pt.unwired ? `<b class="so-warn">출력 태그가 드라이버에 안 이어져 있습니다</b> — 기준을 정해 [적용]하면 AI가 태그를 잇고 설계에 넣습니다`
    : u ? `<b>${pt.simple?.dev === "D200" && +pt.simple.values?.[0] === -1 ? "움직이지 않음 — 고른 값이 없습니다" : esc(pt.text || "조건 없음")}</b> <span class="so-sub">(${esc(u.label)})</span>` : `<b class="so-warn">설계가 아직 이 설비를 쓰지 않습니다</b> — 기준을 정해 [적용]하면 AI가 순서·시간을 맞춰 넣습니다`;
  return `<section class="so-card" data-sopart="${pt.part}"><div class="so-h"><span class="so-kind">${esc(pt.kind)}</span><b>${esc(pt.name)}</b><small>${esc(outs)}</small><span class="grow"></span><button class="pane-btn" data-eqrt title="조건을 여럿 걸고, 기다리는 시간·켤 출력·얼마나 켤지·돌아오기까지 정합니다">자세히 설정</button><button class="pane-btn" data-soshow title="배치도와 Factory IO 화면이 이 설비로">위치 보기</button></div>`
    + `<div class="so-now"><span class="so-lab">지금 기준</span>${now}</div>${SORT.applied?.[pt.part] ? `<div class="so-applied">✔ 방금 적용함 — ${esc(SORT.applied[pt.part])}</div>` : ""}<div class="so-edit">${sortEditHTML(pt, pt.simple)}</div>${(pt.extra || []).length ? `<div class="eq-keep">함께 걸린 조건(그대로 둡니다): ${pt.extra.map((t) => `<b>${esc(t)}</b>`).join(" · ")}</div>` : ""}<div class="eq-rt" hidden></div></section>`;
}
async function sortOpen() {
  const r = await api("sort_info"); if (!r?.ok) return;
  SORT.pts = r.points; EQ.ladder = !!r.ladder;                  // 래더를 그대로 돌리는 프로젝트 — 설비 설정은 래더로(web/ladequip.js)
  let d = $("#sortDlg");
  /* 적용한 뒤 다시 그려도 보던 자리 그대로(사용자: "적용하면 포커스가 저 자리에 계속 있어야지 왜 자꾸 창 맨 위로"): 스크롤 · 펼쳐 둔 [자세히 설정] · 방금 적용한 것 표시(SORT.applied) */
  const was = d?.open ? { top: $('[data-eqpane="sort"]', d)?.scrollTop || 0, rt: $$(".so-list .eq-rt", d).filter((x) => !x.hidden).map((x) => +x.closest("[data-sopart]").dataset.sopart) } : null;
  if (!was) SORT.applied = {};
  if (!d) {
    d = document.createElement("dialog"); d.id = "sortDlg"; d.className = "wh-sort so-dlg"; document.body.append(d);
    d.addEventListener("change", (e) => {                     // 센서를 바꾸면 그 센서에 맞는 조건 칸으로
      const sel = e.target.closest("[data-sodev]"); if (!sel) return;
      const card = sel.closest("[data-sopart]"), pt = SORT.pts.find((p) => p.part === +card.dataset.sopart);
      $(".so-edit", card).innerHTML = sortEditHTML(pt, { dev: sel.value, op: "", values: [] });
    });
    const repaint = (e) => { if (e.target.closest(".so-list .so-edit, .so-list .eq-rt, [data-eqrt]")) setTimeout(sortDirtyPaint, 0); };
    d.addEventListener("change", repaint); d.addEventListener("input", repaint); d.addEventListener("click", repaint);
    d.addEventListener("click", async (e) => {
      if (e.target.closest("#soClose")) { d.close(); return; }
      const card = e.target.closest("[data-sopart]"); if (!card || e.target.closest(".eq-rt")) return;      // 루틴 칸(자세히 설정)은 equip.js가 받는다
      const pt = SORT.pts.find((p) => p.part === +card.dataset.sopart);
      if (e.target.closest("[data-soshow]")) { d.close(); if (!FVMAP.L) { fvToggle(true); await fvMapToggle(true); } if (FVMAP.L) { FVMAP.select(pt.part, true); FVMAP.setFocus([pt.part], [pt.kind]); camGoPart(FVMAP, FVMAP.L.parts[pt.part]); } return; }
    });
    d.addEventListener("click", (e) => { if (e.target.closest("[data-soapplyall]")) sortApplyAll(); });
  }
  // 탭(equip.js): 설비별 분류·동작(이 카드들) · 여러 곳으로 나누기 · Factory IO 설정 · 자리 맞추기
  d.innerHTML = `<header class="wh-head"><h3>설비 설정</h3><button class="wh-x" id="soClose" title="닫기">✕</button></header>` + eqTabsHTML()
    + `<div class="eq-pane" data-eqpane="sort"><p class="wh-desc" title="한 가지 기준이면 카드의 칸에서 바로, 조건을 여럿 걸거나 시간·출력까지 정하려면 [자세히 설정]. 값을 모두 해제하면 그 설비는 움직이지 않습니다. 적용하면 래더를 다시 만듭니다([되돌리기] 가능).">분류 설비마다 <b>어느 센서를 기준으로 움직일지</b> 고르고, 맨 아래 [적용]을 누릅니다.</p>`
    + `<div class="so-list">` + (r.points.length ? r.points.map(sortCardHTML).join("") : `<p class="so-sub">이 장면에는 분류에 쓰는 설비(푸셔 · 멈춤 날 · 턴테이블 · 집게 · 휠/암 분류기 · 위치 결정기)가 없습니다.</p>`) + `</div>`
    + (r.points.length ? `<div class="eq-acts eq-foot"><span class="eq-sub" id="soDirtyN"></span><span class="grow"></span><button class="btn primary small" data-soapplyall disabled>적용</button></div>` : "") + `</div>` + eqPanesHTML();
  $$(".so-list [data-sopart]", d).forEach((c) => { if ($("[data-sodev]", c)) c.dataset.base = JSON.stringify(sortRead(c)); });
  sortDirtyPaint();
  if (!d.open) d.showModal();
  eqAfter();
  if (was) {
    const pane = $('[data-eqpane="sort"]', d);
    for (const part of was.rt) { const c = $(`.so-list [data-sopart="${part}"]`, d); if (c && typeof eqRtToggle === "function") await eqRtToggle(c); }
    pane.scrollTop = was.top;
    const last = SORT.lastApplied != null && $(`.so-list [data-sopart="${SORT.lastApplied}"]`, d);
    if (last) { const a = last.getBoundingClientRect(), b = pane.getBoundingClientRect(); if (a.top < b.top || a.top > b.bottom - 80) last.scrollIntoView({ block: "nearest" }); }
  }
}
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-whsort]")) { sortOpen(); return; }
  const b = e.target.closest("[data-qacombo]"); if (b) { qaComboApply(b.dataset.qacombo === "test"); return; }
  const ms = QA.st?.missing || [];
  if (e.target.closest("[data-qamissshow]") && ms.length && FVMAP.L) { FVMAP.setFocus(ms.map((o) => o.on), ms.map((o) => `＋${o.id}`)); FVMAP.fit?.(); return; }
  const one = e.target.closest("[data-qamiss]");
  if (one && FVMAP.L) { const i = +one.dataset.qamiss; FVMAP.setFocus([i], ["여기"]); FVMAP.select(i, true); FVMAP.clear(); camGoPart(FVMAP, FVMAP.L.parts[i]); }
});

/* 팔레트 Emitter 만들기(사용자: "pallete emitter가 없어서 진행을 못하면 ai가 직접 적절한 곳에 생성해서 작동하게") — 장면 파일에 넣으므로 Factory IO가 다시 열어야 한다.
   Factory IO가 복제한 설비·'Pallet' 받침을 받아 주는지는 확인 전 → [사본 장면에 넣어 시험]으로 먼저 볼 수 있다. */
async function qaAddEmitter(test, at) {
  if (test) {
    const r = await api("scene_add_emitter", { test: true, ...(at || {}) });
    if (!r?.ok) return;
    if (confirm(`사본 장면에 팔레트 Emitter를 넣었습니다.\n${r.path}\n\nFactory IO에서 이 사본을 열어 볼까요? (팔레트가 나오는지 · 자리가 맞는지 확인용 — 지금 장면은 닫힙니다)`)) { lsSet("gx_fr_ok", "1"); await fioRefresh(true, false, r.path); }
    return;
  }
  if (!confirm("이 프로젝트의 장면에 팔레트 Emitter를 만들어 넣을까요?\n\n· 장면 파일을 고칩니다(원본은 백업). 새 태그를 I/O와 설계·래더에도 넣습니다(해설 패널의 [되돌리기]로 래더·설계는 되돌립니다).\n· Factory IO에서 장면을 다시 엽니다 — 저장하지 않은 변경은 사라집니다.\n· Factory IO가 받아 주지 않으면 백업 파일로 되돌리세요. 걱정되면 [사본 장면에 넣어 시험]을 먼저 하세요.")) return;
  const r = await api("scene_add_emitter", at || {});
  if (!r?.ok) return;
  toast(r.note || `팔레트 Emitter ${r.device}(${r.name})를 넣었습니다 — Factory IO에서 장면을 다시 엽니다`, !!r.note, 9000);
  await fixRefresh(); if (r.can_undo) $("#fixUndo").disabled = false;
  QA.phaseHtml = ""; lsSet("gx_fr_ok", "1");
  QA.installed = { path: r.path, backup: r.backup };
  await fioRefresh(true, false, r.path);
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-qaemit]"); if (b) { qaAddEmitter(b.dataset.qaemit === "test"); return; }
  const sp = QA.st?.need_emitter?.spot;
  if (e.target.closest("[data-qaemitshow]") && sp && FVMAP.L) { FVMAP.setFocus([sp.part], ["팔레트 Emitter 자리"]); FVMAP.select(sp.part, true); FVMAP.clear(); camGoPart(FVMAP, FVMAP.L.parts[sp.part]); }
});

/* WASD로 카메라(사용자: "카메라를 wasd로 컨트롤이 되는 것 같은데 그걸 기본으로 어디서나"):
   Factory IO 창이 앞에 있을 때의 WASD(자유 비행)는 밖에서 흉내 낼 수 없다 — 키를 받게 하려면 Factory IO 창이 앞에 와야 하고, 전체 화면이면 앱을 덮는다.
   그래서 앱 안에서는 **저장된 카메라 사이를 WASD로 옮긴다**: W 위쪽(멀리) · S 아래쪽 · A 왼쪽 · D 오른쪽의 가장 가까운 카메라로, Q/E 돌려 보기.
   설비 위 카메라(TOP)가 있으면 그것들 사이를 촘촘히 다닌다. 글을 치는 중이거나 래더 쓰기 모드에서는 가로채지 않는다. Factory IO 화면이 보일 때만. */
function camKeyMove(wx, wz) {
  const L = camLayout(); if (!L?.cameras?.length) return false;
  if (MAPVIEW.cam < 0) { if (!camEnsure()) return true; }
  const c = L.cameras[MAPVIEW.cam], tops = camIsTop(c) || L.cameras.some(camIsTop);
  let fx = 0, fz = 1;                                         // 화면의 '위'가 가리키는 쪽 — 카메라가 서 있는 곳에서 보는 점으로
  if (c.cx != null && Math.hypot(c.x - c.cx, c.z - c.cz) > 0.3) { const d = Math.hypot(c.x - c.cx, c.z - c.cz); fx = (c.x - c.cx) / d; fz = (c.z - c.cz) / d; }
  const rx = fz, rz = -fx, dx = wx * rx + wz * fx, dz = wx * rz + wz * fz;      // (wx 오른쪽, wz 위) → 바닥의 방향
  let best = -1, bd = 1e9;
  L.cameras.forEach((o, j) => {
    if (j === MAPVIEW.cam || (tops ? !camIsTop(o) : camIsVar(o))) return;
    const vx = o.x - c.x, vz = o.z - c.z, d = Math.hypot(vx, vz); if (d < 0.3) return;
    if ((vx * dx + vz * dz) / d < 0.5) return;               // 그쪽 60° 안
    if (d < bd) { bd = d; best = j; }
  });
  if (best >= 0) fioCamera(best);
  return true;
}
document.addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
  const k = e.key.toLowerCase();
  if (!"wasdqe".includes(k) || k.length !== 1) return;
  const t = e.target, typing = t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
  if (typing || $("#fioView").hidden || document.body.classList.contains("fv-embedded") || document.querySelector("dialog[open]") || (document.body.dataset.view === "ladder" && L.mode === "write" && !document.body.classList.contains("qa-dock"))) return;      // fv-embedded = 진짜 화면이면 WASD는 Factory IO 창이 직접 받는다(앱의 저장 카메라 건너뛰기는 쉰다)
  const done = k === "q" ? (camRot(-1), true) : k === "e" ? (camRot(1), true) : camKeyMove(k === "d" ? 1 : k === "a" ? -1 : 0, k === "w" ? 1 : k === "s" ? -1 : 0);
  if (done) { e.preventDefault(); e.stopPropagation(); }
}, true);

/* 화면 보고 점검: 멈춘 것이 없어도 AI가 지금 화면에서 삐뚤게 고정된 아이템 · 짝이 안 맞는 조립을 찾는다 */
document.addEventListener("click", (e) => {
  if (!e.target.closest("[data-qalook]") || !QA.on || QA.fix.state === "asking") return;
  QA.click = QA.click || { u: 0.5, v: 0.5 };
  qaFixAsk("지금 Factory IO 화면(첨부 그림)을 보고 점검하라: 삐뚤게(돌아가거나 반쯤 걸쳐) 고정·집힌 아이템, 짝이 안 맞는 조립(뚜껑·몸통, 부품·팔레트가 서로 어긋나거나 하나만 온 것), 쌓여서 서로 미는 아이템이 있는가. "
    + "있으면 그 원인을 설계·장면 설정에서 고치고, 없으면 ops를 비우고 '이상 없음'이라고만 답하라(지어내지 말 것).", "화면 보고 점검 · 삐뚤게 고정 / 짝 안 맞음");
});
/* 피드백 대기(사용자: "이렇게 피드백 적어 놓고 enter 쳐 놓으면 대기 상태로 올라가서 AI가 원인 탐색할 때 알아서 참고해서 수정"):
   AI가 찾는 중·적용하는 중에 적은 글은 버리지 않고 QA.notes에 쌓아 입력칸 위에 보인다(×로 뺀다). 다음에 AI에게 물을 때(qaFixAsk) 모두 같이 간다.
   AI가 한가해졌는데 대기 글이 남아 있으면 그것으로 바로 묻는다(자동 수정이 꺼져 있어도 — 사용자가 직접 적은 것이므로). */
QA.notes = [];
QA.noteImgs = [];                                             // QA.notes와 같은 순서 — 그 피드백을 올릴 때 입력칸에 붙어 있던 그림(사용자: "업로드한 이미지가 피드백이랑 따로 논다")
QA.pendingImgs = [];                                          // 대기에서 꺼낸 그림 — 다음 qaAgentAsk가 같이 보낸다
function qaNotesTakeImgs() { const l = (QA.noteImgs || []).flat(); QA.noteImgs = []; QA.noteIds = []; return l; }
(function () {
  const el = document.createElement("div"); el.id = "qaNotes"; el.className = "qa-notes"; el.hidden = true;
  $("#tutorInput").closest(".tutor-foot").before(el);
  el.addEventListener("click", (e) => { const b = e.target.closest("[data-qanote]"); if (b) { QA.notes.splice(+b.dataset.qanote, 1); QA.noteImgs.splice(+b.dataset.qanote, 1); QA.noteIds?.splice(+b.dataset.qanote, 1); qaNotesPaint(); } });
})();
function qaNotesPaint() {
  const el = $("#qaNotes"), n = QA.notes;
  el.hidden = !n.length;
  el.innerHTML = n.length ? `<div class="qn-head">${AGENT.on ? `보낸 피드백 ${n.length}개 — AI가 하던 동작을 마치는 대로 읽습니다(끊지 않습니다)` : `대기 중인 피드백 ${n.length}개 — AI가 다음에 고칠 때 같이 봅니다`}</div>` + n.map((t, i) => `<div class="qn">${(QA.noteImgs[i] || []).map((u) => `<img src="${u}" alt="이 피드백에 붙인 그림">`).join("")}<span>${QA.noteIds?.[i] != null ? `<em class="qn-sent">전달됨 · 곧 읽음</em> ` : ""}${esc(t)}</span><button data-qanote="${i}" title="이 피드백${(QA.noteImgs[i] || []).length ? "과 그림" : ""} 빼기">×</button></div>`).join("") : "";
}
function qaNoteAdd(text) {
  const imgs = typeof shotsTake === "function" ? shotsTake() : [];      // 그때 붙어 있던 그림은 이 피드백의 것 — 입력칸에서 빼 여기로
  QA.notes.push(text.slice(0, 600)); QA.notes = QA.notes.slice(-8);
  QA.noteImgs.push(imgs); QA.noteImgs = QA.noteImgs.slice(-8);
  (QA.noteIds ||= []).push(null); QA.noteIds = QA.noteIds.slice(-8);
  qaNotesPaint();
  if (AGENT.on) qaNoteSend(text, imgs);                       // AI가 하는 중 — 끊지 않고 다음 동작 사이에 읽힌다(Api.qa_agent_note)
  else toast("피드백을 대기에 올렸습니다 — AI가 한가해지면 이것을 보고 고칩니다", false, 3500);
}
/* 하는 중인 AI에게 바로 전달(사용자: "유저 피드백을 곧바로 읽게" → 끊지 않고, AI가 다음에 부르는 도구의 답에 붙어 간다 — 보통 30초 안).
   대기 줄에는 '전달됨 — 곧 읽습니다'로 남고, 읽히면(qa_agent_poll의 notes_read) 줄에서 빠져 기록에 '나'로 들어간다. AI가 읽기 전에 끝나면 그대로 남아 끝난 뒤에 이어서 시킨다(예전 방식). */
async function qaNoteSend(text, imgs) {
  const mention = typeof mentionDetail === "function" ? mentionDetail(text) : "";
  const flow = typeof matFlowAttach === "function" ? matFlowAttach(text) : "";       // "흐름도대로" 같은 말이면 화면의 흐름도 내용을 같이
  const r = await api("qa_agent_note", text + mention + flow, imgs || []);
  const i = QA.notes.lastIndexOf(text.slice(0, 600));
  if (r?.ok && i >= 0) { QA.noteIds[i] = r.id; qaNotesPaint(); toast("AI에게 전달했습니다 — 하던 동작이 끝나는 대로(보통 30초 안) 읽고 반영합니다", false, 4000); }
  else toast("피드백을 대기에 올렸습니다 — AI가 지금 하는 일을 마치면 이것을 보고 고칩니다", false, 3500);
}
function qaNotesRead(ids) {                                   // AI가 읽은 피드백 → 대기 줄에서 빼고 기록에
  if (!ids?.length || !QA.noteIds?.length) return;
  let hit = false;
  for (let i = QA.notes.length - 1; i >= 0; i--) {
    if (QA.noteIds[i] == null || !ids.includes(QA.noteIds[i])) continue;
    qaAgentLine("me", `(하는 중에 보냄 #${QA.noteIds[i]} · AI가 읽음) ${QA.notes[i]}`, null, QA.noteImgs[i] || []);    // 번호 = AI에게 준 피드백 번호 — "[답 #n]"과 짝짓는다
    QA.notes.splice(i, 1); QA.noteImgs.splice(i, 1); QA.noteIds.splice(i, 1); hit = true;
  }
  if (hit) qaNotesPaint();
}
function qaNotesFlush(r) {                                   // 대기 글이 있고 AI가 한가하면 그것으로 묻는다
  if (AGENT.on || AGENT.started) return;                     // 도구를 쥔 AI가 하는 중 — 끝나면 qaAgentTick이 이어서 시킨다
  if (!QA.on || !QA.notes.length || QA.busy || Tutor.busy || QA.itemAuto || MANUAL.on) return;      // 직접 위치 보정 중에는 AI를 다시 부르지 않는다
  const f = QA.fix, free = ["idle", "applied", "error"].includes(f.state) || (f.state === "ready" && !f.plan?.can_apply);
  if (!free || Date.now() - (QA.autoAt || 0) < 4000) return;
  const stuck = (r?.items || []).filter((x) => x.stuck && !x.done).sort((a, b) => b.secs - a.secs)[0];
  if (QA.item != null) { qaItemSend("", false); return; }
  if (stuck) { qaPickItem(stuck.id).then(() => { if (QA.item === stuck.id) qaItemSend("", false); }); return; }
  const x = qaTargetZone(r), stalls = (r?.lines || []).filter(qaStalled);
  if (x) { qaFixAsk(qaTargetProblem(x, ""), (x.z.part != null ? `설비 ${x.z.name}` : `${x.l.name} · ${x.z.name} 구역`)); return; }
  qaFixAsk("사용자가 적어 둔 피드백을 보고 고친다(범위는 고르지 않았다 — 기록에서 그 문제와 관련된 곳을 찾을 것. 목표는 부품이 흐름대로 끝까지 가는 것)."
    + (stalls.length ? "\n지금 멈춰 있는 줄:\n" + stalls.map(qaProblem).join("\n") : ""), "피드백");
}
function qaItemsPaint(r) {                                   // 0.7초마다: 배치도에 점 + 짚은 아이템이 사라졌으면 풀기
  const items = r?.items || [];
  qaNotesFlush(r);
  qaPhasePaint(r);
  qaItemListPaint(items);
  // 구조가 바뀌었다(설비를 옮김·넣음·뺌 — 장면 파일) → AI에게 흐름을 처음부터 다시 짜게(한 번만). AI가 일하는 중이면 끝난 뒤에.
  // (사용자: "구조를 조금 바꾸니까 흐름도가 완전히 망가졌다 — QA에서 구조를 바꾸면 다시 흐름도를 AI가 짜도록")
  if (r?.repair_note) { toast(r.repair_note, false, 8000); qaAgentLine("info", "앱: " + r.repair_note, Date.now() / 1000); }
  const sc = r?.structure_changed;
  if (sc && sc.id !== QA.structDone && r.agent_hold) {          // 밖의 AI가 조작 중(그쪽이 장면을 고쳤다) — 앱 AI를 따로 부르지 않는다(둘이 같은 설계를 서로 덮어썼다)
    QA.structDone = sc.id;
    qaAgentLine("info", `앱: 공장 구조가 바뀌었습니다(설비 ${sc.n}개) — 밖에서 조작 중이라 앱 AI는 부르지 않았습니다`, Date.now() / 1000);
  } else if (sc && sc.id !== QA.structDone && !AGENT.on && !AGENT.started) {
    QA.structDone = sc.id;
    qaAgentLine("info", `앱: 공장 구조가 바뀌었습니다(설비 ${sc.n}개) — AI가 바뀐 배치로 흐름을 다시 짭니다`, Date.now() / 1000);
    qaAgentAsk(sc.text, `구조가 바뀜(설비 ${sc.n}개) — 흐름을 처음부터 다시 짜기`);
  }
  if (r?.run && r?.m0 && !r.agent_hold) qaItemAuto(items);     // 밖의 AI가 조작 중이면 자동 고치기는 쉰다
  if (r?.run && r?.m0 && typeof qaPaceAuto === "function") qaPaceAuto(r);      // 원료가 공정보다 빨라 아이템이 쌓이면 Emitter 간격을 스스로 맞춘다(trig.js)
  const cur = QA.item != null && items.find((it) => it.id === QA.item && !it.done);
  // 카메라 따라가기는 **사용자가 직접 짚은 아이템**만, 그리고 AI가 일하는 중·밖의 AI가 조작 중·직접 위치 보정 중에는 쉰다
  // (사용자: "지금 카메라 미친듯이 움직이고 난리났는데" — '멈추면 AI가 자동으로'가 아이템을 스스로 짚을 때마다 카메라가 그리로 갔고, AI가 화면을 찍으려고 바꾼 카메라와 서로 다퉜다)
  if (cur && QA.itemByUser && !AGENT.on && !AGENT.started && !r.agent_hold && !(typeof MANUAL !== "undefined" && MANUAL.on)) qaFollowCam(cur);
  if (QA.item != null && !items.some((it) => it.id === QA.item && !it.done)) { if (!QA.itemGone && QA.item < 900) { QA.itemGone = true; toast(`아이템 #${QA.item}이 끝 지점에 닿았습니다`, false, 4000); }   /* 900번대 = 순서 회로에서 만든 표시 — 추적된 아이템이 생기면 조용히 바뀐다 */ QA.item = null; FVMAP.setFocus([]); }
  FVMAP.setItems(QA.on ? items : [], QA.item);
}
async function qaPickItem(id, auto) {                         // auto = 앱이 스스로 짚음(멈춘 아이템 자동 고치기) — 카메라는 건드리지 않는다
  QA.itemByUser = !auto;
  QA.item = id; QA.itemGone = false; QA.target = null; QA.queue = []; QA.html = {};
  const r = await api("qa_item", id);
  if (!r?.ok) { QA.item = null; qaPaint(); return; }
  QA.itemInfo = r;
  FVMAP.setFocus(r.parts.slice(0, 2), ["지난 센서", "다음 센서"]);
  if (FVMAP.L && r.parts.length) { FVMAP.select(r.parts[r.parts.length > 1 ? 1 : 0], true); FVMAP.clear(); }
  FVMAP.setItems(QA.st?.items || [], QA.item);
  if (!auto) qaFollowCam(r.item, true);                      // 사용자가 누른 것이면 즉시 그 아이템이 보이는 카메라로
  qaPaint(); $("#tutorInput").focus();
}
function qaItemClear() { QA.item = null; QA.itemInfo = null; QA.click = null; QA.html = {}; FVMAP.setFocus([]); FVMAP.setItems(QA.st?.items || [], null); qaPaint(); }
/* 래더 정보(사용자: "정지되어 있는 설비나 아이템을 눌렀을 때 설비의 이름과 래더상에서 할당된 레지스터 정보 등도 직관적으로"):
   설비마다 이름 · 종류 · 구역 + 이어진 PLC 장치(X·Y·D) 칩, 그리고 맡은 순서 회로의 레지스터(단계 D200+20n · 완료 D210+20n) · 그 구간 단계가 켜는 출력 · 넘어가는 조건 · 단계 타이머.
   값은 `qa_devs`로 1초마다 새로(`LAD.vals`), 칩을 누르면 래더에서 그 장치를 쓰는 자리로. */
const LAD = { vals: {}, devs: [], t: 0, cache: {} };
function ladOpen() { return lsGet("gx_lad_open") !== "0"; }
function ladVal(d) { const v = LAD.vals[d]; return v === undefined || v === null ? null : v; }
function ladChip(d, name, kind) {                            // kind: bit | word
  LAD.devs.push(d);
  const v = ladVal(d), bit = kind !== "word" && /^[XYMLBSFT]/i.test(d) && !/^TN/i.test(d);
  const val = v == null ? "" : bit ? `<i class="lad-v ${v ? "on" : ""}">${v ? "ON" : "OFF"}</i>` : `<i class="lad-v w">${esc(String(v))}</i>`;
  return `<button class="lad-chip ${bit && v ? "on" : ""}" data-laddev="${esc(d)}" data-ladname="${esc(name || "")}" title="누르면 래더에서 ${esc(d)}를 쓰는 자리로 · 우클릭 = QA 입력칸에 넣기"><b>${esc(d)}</b>${name ? ` ${esc(name)}` : ""}${val}</button>`;
}
function ladEquipHTML(eq) {
  if (!eq?.length) return "";
  return `<div class="lad-sec">설비</div>` + eq.map((e) => `<div class="lad-eq"><div class="lad-eqh">${e.role ? `<span class="lad-role">${esc(e.role)}</span>` : ""}${e.i != null ? `<a class="lad-go" data-ladpart="${e.i}" title="누르면 배치도·Factory IO 화면이 이 설비로 · 우클릭 = QA 입력칸에 넣기">${esc(e.name || e.prefab)}</a>` : `<b>${esc(e.name || e.prefab)}</b>`} <span class="lad-meta">${esc([e.prefab, e.group, e.dist ? e.dist + " m" : ""].filter(Boolean).join(" · "))}</span></div>`
    + `<div class="lad-chips">${(e.tags || []).map((t) => ladChip(t.dev, t.name, /register/.test(t.table) ? "word" : "bit")).join("") || `<span class="lad-meta">래더에 이어진 장치 없음</span>`}</div></div>`).join("");
}
function ladSeqHTML(lad, title) {
  if (!lad) return "";
  const st = lad.regs?.[0], cur = st ? ladVal(st.dev) : null;
  let h = `<div class="lad-sec">${esc(title || "순서 회로")}</div><table class="lad-tbl"><tbody>`
    + (lad.regs || []).slice(0, 2).map((r, j) => { LAD.devs.push(r.dev); const v = ladVal(r.dev); return `<tr><td>${ladChip(r.dev, "", "word")}</td><td>${esc(r.what)}${j === 0 && v != null ? ` — <b>${v} / ${lad.n}단계</b>` : ""}</td></tr>`; }).join("");
  if (lad.k) {
    h += `<tr class="lad-step ${cur === lad.k ? "now" : ""}"><td><b>${lad.k}단계</b></td><td>${esc(lad.step)}${cur != null && cur !== lad.k ? ` <span class="lad-meta">(지금은 ${cur}단계 — 이 단계가 안 돌고 있어 출력이 꺼져 있습니다)</span>` : ""}</td></tr>`
      + `<tr><td>켜는 출력</td><td><div class="lad-chips">${lad.outs.map((o) => ladChip(o.dev, o.name)).join("") || `<span class="lad-meta">없음</span>`}${(lad.sets || []).map((o) => ladChip(o.dev, `${o.name} ← ${o.value}`, "word")).join("")}</div></td></tr>`
      + `<tr><td>넘어가는 때</td><td>${lad.conds.length ? `<div class="lad-chips">${lad.conds.map((o) => ladChip(o.dev, o.name)).join("")}</div>` : ""}<span class="lad-meta">${esc(lad.cond || "")}</span></td></tr>`
      + (lad.timer ? `<tr><td>타이머</td><td><div class="lad-chips">${ladChip(lad.timer.dev, "", "bit")}${ladChip(lad.timer.cur, "", "word")}</div><span class="lad-meta">${esc(lad.timer.what)}</span></td></tr>` : "");
  }
  return h + `</tbody></table>`;
}
function ladBlockHTML(eq, lad, title) {
  const body = ladEquipHTML(eq) + ladSeqHTML(lad, title);
  return body ? `<details class="lad" ${ladOpen() ? "open" : ""} data-ladbox><summary>설비 · 래더 장치 정보</summary>${body}</details>` : "";
}
function ladPartLad(li, k) {                                 // 설비 카드용 — 그 줄·단계의 레지스터를 한 번 받아 둔다
  if (li == null || li < 0) return null;
  const key = `${li}:${k}`, c = LAD.cache[key], now = Date.now();
  if (!c || now - c.t > 10000) {                             // 설계가 고쳐지면 단계가 바뀐다 — 10초마다 다시
    LAD.cache[key] = { r: c?.r || null, t: now };
    api("qa_ladder", li, k).then((r) => { LAD.cache[key] = { r, t: Date.now() }; if (JSON.stringify(r) !== JSON.stringify(c?.r)) { QA.html = {}; qaPaint(); } });
  }
  return LAD.cache[key].r;
}
function ladPartEquip(i) {
  const q = FVMAP.L?.parts?.[i]; if (!q) return [];
  const tags = (q.tags || []).filter((t) => t.device).map((t) => ({ dev: t.device, name: (t.name || "").split(" | ").pop(), table: t.table || "" }));
  return [{ i, name: (q.names || [])[0] || (q.tags?.[0]?.name || "").split(" | ").pop() || q.prefab, prefab: q.prefab, group: q.group || "", tags }];
}
setInterval(async () => {                                    // 보이는 장치들의 값만 1초마다
  if (!QA.on || !LAD.devs.length || document.hidden) return;
  const devs = [...new Set(LAD.devs)]; LAD.devs = [];
  const r = await api("qa_devs", devs);
  if (r && typeof r === "object") { const ch = devs.some((d) => r[d] !== LAD.vals[d]); Object.assign(LAD.vals, r); if (ch) { QA.html = {}; qaPaint(); } }
}, 1000);
document.addEventListener("click", (e) => {                   // 설비 이름 → 배치도·Factory IO 화면이 그 설비로(QA에서 래더를 보고 있었으면 공장 화면으로 바꿔서)
  const g = e.target.closest("[data-ladpart]"); if (!g) return;
  e.preventDefault(); e.stopPropagation();
  if (typeof QADOCK !== "undefined" && QA.on && !QADOCK.on && typeof qaDock === "function") { qaDock(true); if (typeof flowPaint === "function") flowPaint(); }
  if (!FVMAP.L && typeof fvMapToggle === "function") fvMapToggle(true);
  mentionGo(+g.dataset.ladpart);
}, true);
document.addEventListener("contextmenu", (e) => {             // 우클릭 = QA 입력칸에 그 설비 언급
  const g = e.target.closest("[data-ladpart]"); if (!g || typeof mentionAdd !== "function") return;
  e.preventDefault(); e.stopPropagation();
  mentionAdd([+g.dataset.ladpart]); toast(`QA 입력칸에 넣었습니다: ${g.textContent}`, false, 2500);
}, true);
document.addEventListener("click", (e) => {
  const c = e.target.closest("[data-laddev]"); if (!c) return;
  e.preventDefault(); e.stopPropagation();
  const ix = P.proj ? (tutorIndex().byDev.get(devKey(c.dataset.laddev)) || []) : [];
  if (!ix.length) { toast(`래더가 ${c.dataset.laddev}를 쓰지 않습니다`, true, 3000); return; }
  if (typeof QADOCK !== "undefined" && QADOCK.on && typeof qaDock === "function") qaDock(false);
  tutorGoInstr(ix[0]);
}, true);
document.addEventListener("toggle", (e) => { if (e.target.matches?.("[data-ladbox]")) lsSet("gx_lad_open", e.target.open ? "1" : "0"); }, true);
function qaItemName(x) { return x ? `${esc((x.name || "").split(" | ").pop() || x.dev)} <span class="qa2-sub">${esc(x.dev)}</span>` : "?"; }
function qaItemCard(r, box) {                                // '지금 할 일' 자리의 카드 — 짚은 아이템이 먼저, 없으면 멈춘 아이템 목록
  const items = (r.items || []).filter((it) => !it.done), it = items.find((x) => x.id === QA.item);
  if (it) {
    const hist = it.hist.map((h) => `<span class="it-h">${qaItemName(h)} <i>${Math.round(h.ago)}초 전</i></span>`).join(`<span class="it-arrow">→</span>`);
    const lost = it.lost ? `<div class="it-lost"><b>⚠ 화면에 이 아이템이 없을 수 있습니다</b><div>${esc(it.lost_why || "")}</div>`
      + `<div class="it-lost-q">Factory IO 화면에 정말 없으면: 목록에서 지우거나, 이 줄을 처음으로 되돌려 막힌 뒤쪽 줄들이 다시 움직이게 하세요. 있다면(끼어 있음) AI에게 고치게 하세요.</div>`
      + `<div class="qa2-acts"><button class="btn small" data-qaitemdrop="${it.id}" title="추적 목록에서만 지웁니다 — 래더는 그대로">목록에서 지우기</button>`
      + `<button class="btn small primary" data-qaitemdrop="${it.id}" data-reset="1" title="이 줄의 순서 회로를 0단계(부품을 기다림)로 — 이 줄을 기다리던 다른 줄이 다시 움직입니다">${esc(it.line_name)} 줄을 처음으로</button></div></div>` : "";
    return box(it.stuck ? "bad" : "todo", "●", `${esc(it.label || ("아이템 #" + it.id + " — " + it.line_name))}${it.lost ? " · 보이지 않을 수 있음" : it.stuck ? " · 멈춤" : ""}`,
      lost + `<div class="qa2-sub">${it.next ? `${qaItemName(it.at)}를 지난 뒤 <b>${Math.round(it.secs)}초째</b> ${qaItemName(it.next)}에 닿지 못했습니다${it.typical ? ` (이 구간은 보통 ${it.typical}초)` : ""}` : "이 줄의 마지막 센서까지 왔습니다"}</div>`
      + `<div class="it-hist">${hist || "지나온 기록이 없습니다"}</div>`
      + (QA.itemInfo?.item?.id === it.id ? ladBlockHTML(QA.itemInfo.equip, QA.itemInfo.ladder, `맡은 순서 회로 — ${it.line_name}`) : "")
      + `<div class="qa2-sub">센서 기록으로 추정한 위치입니다. 무엇이 잘못됐는지 아래 칸에 적어도 되고(Enter), 적지 않아도 됩니다.</div>`
      + `<label class="it-follow" title="아이템이 있는 구역의 저장 카메라 가운데 '위에서' 보는 것으로 Factory IO 화면을 바꿉니다 — 구역이 바뀔 때 넘어갑니다. 구역 카메라가 없으면 가장 가까운 저장 카메라로."><input type="checkbox" data-qafollow ${qaFollowOn() ? "checked" : ""}> 카메라가 이 아이템을 위에서 따라가기${qaFollowHint()}</label>`
      + `<div class="qa2-acts"><button class="btn primary" data-qaitemfix>이 아이템의 문제를 AI에게 고치게</button><button class="btn small" data-qaitemclear>선택 해제</button></div>`);
  }
  const stuck = items.filter((x) => x.stuck);
  if (!stuck.length || QA.target) return "";
  return box("bad", "●", `멈춘 아이템 ${stuck.length}개 <small class="qa2-hint">— 누르면 그 아이템을 AI에게 고치게</small>`, `<div class="qa2-sub">배치도의 빨간 점입니다. 하나를 누르면 그 아이템이 왜 멈췄는지 AI에게 고치게 할 수 있습니다. Factory IO 화면에서 그 아이템을 바로 눌러도 됩니다.</div>`
    + `<div class="it-list">${stuck.slice(0, 6).map((x) => `<button class="it-pick" data-qaitem="${x.id}"><b>#${x.id}</b> ${esc(x.line_name)} · ${esc((x.at.name || "").split(" | ").pop() || x.at.dev)} → ${esc(((x.next || {}).name || "").split(" | ").pop() || (x.next || {}).dev || "")} · ${Math.round(x.secs)}초째</button>`).join("")}</div>`);
}
async function qaItemSend(note, auto) {                      // 짚은 아이템의 문제를 AI에게 — 아이템 이력은 지금 것으로 다시 받는다 (auto = 멈춰서 앱이 스스로 보냄)
  if (QA.item == null || QA.fix.state === "asking") { QA.itemAuto = false; return false; }
  const r = await api("qa_item", QA.item);
  if (!r?.ok) { QA.itemAuto = false; qaItemClear(); return true; }
  QA.itemKey = qaItemKey(r.item); QA.itemAuto = !!auto;
  if (!QA.click && qaFollowOn() && camIsTop(FVMAP.L?.cameras?.[MAPVIEW.cam])) QA.click = { u: 0.5, v: 0.5 };   // 위 카메라가 이 아이템을 따라가는 중 → 화면 가운데를 크게 자른 그림도(삐뚤게 고정·짝 안 맞음을 보게)
  const tries = qaItemTriesText(QA.itemKey);
  qaFixAsk(r.text + (QA.click ? "\n(사용자가 Factory IO 화면에서 이 아이템을 직접 눌렀다 — 둘째 그림이 누른 자리 주변이다.)" : "")
    + (note ? `\n사용자가 본 것: ${note}` : auto ? "\n앱이 이 아이템이 멈춘 것을 알아채고 스스로 묻는다(사용자는 아직 아무 말도 하지 않았다)." : "\n사용자는 이 아이템이 여기서 멈춰 있다고 짚었다.") + tries,
    (auto ? "자동 · " : "") + r.shown + (note ? ` · 본 것: ${note}` : ""));
  return true;
}
function qaFollowHint() {                                    // 위에서 보는 구역 카메라가 없으면 그 사실을
  const L = FVMAP.L; if (!L) return "";
  if (!(L.cameras || []).some((c) => camIsTop(c) || camVar(c.name)?.v === "t")) return ` <span class="qa2-sub">— 위에서 보는 카메라가 아직 없습니다 <button class="sp-mini" data-qatopmake>설비마다 위 카메라 만들기</button></span>`;
  return "";
}
$("#qaBoard").addEventListener("change", (e) => { const c = e.target.closest("[data-qafollow]"); if (c) { lsSet("gx_item_follow", c.checked ? "1" : "0"); QA.html = {}; } });
$("#qaBoard").addEventListener("click", (e) => {
  const p = e.target.closest("[data-qaitem]");
  if (p) { qaPickItem(+p.dataset.qaitem); return; }
  if (e.target.closest("[data-qaitemfix]")) { const input = $("#tutorInput"), note = input.value.trim(); input.value = ""; syncClear(input); qaItemSend(note); return; }
  if (e.target.closest("[data-qatopmake]")) { e.preventDefault(); camTopMake(FVMAP.L?.path); return; }
  const dr = e.target.closest("[data-qaitemdrop]");
  if (dr) {
    const reset = !!dr.dataset.reset;
    api("qa_item_drop", +dr.dataset.qaitemdrop, reset).then((r) => {
      if (!r?.ok) { toast(r?.error || "지우지 못했습니다", true, 4000); return; }
      toast(r.note || `아이템 #${dr.dataset.qaitemdrop}을 목록에서 지웠습니다`, false, 4000); qaItemClear();
    });
    return;
  }
  if (e.target.closest("[data-qaitemclear]")) qaItemClear();
});

/* Factory IO 화면을 누름(끌지 않고) → 그 자리의 아이템 */
async function qaVideoClick(e, img) {
  if (!QA.on || img.id !== "fvImg") return;
  const b = img.getBoundingClientRect(), nw = img.naturalWidth || b.width, nh = img.naturalHeight || b.height;
  const s = Math.min(b.width / nw, b.height / nh), w = nw * s, h = nh * s, x0 = b.left + (b.width - w) / 2, y0 = b.top + (b.height - h) / 2;   // object-fit: contain 안의 그림 자리
  const u = (e.clientX - x0) / w, v = (e.clientY - y0) / h;
  if (u < 0 || u > 1 || v < 0 || v > 1) return;
  const mark = document.createElement("div"); mark.className = "it-click"; mark.style.left = e.clientX + "px"; mark.style.top = e.clientY + "px"; document.body.appendChild(mark); setTimeout(() => mark.remove(), 900);
  const r = await api("qa_click", u, v, MAPVIEW.cam, nw / nh);
  if (!r?.ok) { if (r?.error) toast(r.error, true, 6000); return; }
  QA.click = { u, v };
  if (r.item != null) { await qaPickItem(r.item); QA.click = { u, v }; toast(`아이템 #${r.item}을 짚었습니다 — 다른 것이면 배치도에서 주황 점을 누르세요`, false, 4000); }
  else if (r.part != null) { fvPart(r.part); qaPickPart(r.part, e); toast("그 자리 근처에서 추적 중인 아이템을 찾지 못해 가장 가까운 설비를 골랐습니다 — 아이템은 배치도의 주황 점으로도 고를 수 있습니다", false, 6000); }
}

(function () {                                                // [자세히]: 도구 이름·인자·거절까지 보기 — 기본 끔
  const c = $("#qaAgentDetail"); if (!c) return;
  c.checked = qaAgentDetail();
  c.addEventListener("change", () => lsSet("gx_agent_detail", c.checked ? "1" : "0"));
})();
