/* AI 보고 속 설비·센서·래더·코드 링크(사용자: "보고에서 '가공기 앞 센서'나 '셀 1,2 가공기' '줄의 원료 투입기' 같은 특정 설비나 센서, 래더의 특정 부분, 코드 등을 지칭하는 부분은 링크를 둬서 누르면 곧바로 확인").
   AI는 `[[보이는 이름|대상]]`으로 쓴다(qaagent.PLAYBOOK [보고 쓰는 법]). 대상:
   · 장치 번호 하나 또는 여럿("X25,X73") → 그 장치가 달린 설비를 배치도·Factory IO 화면에서 짚는다(여럿이면 모두 고리, 첫 것으로). 설비가 없거나 Shift+클릭이면 래더의 그 자리
   · "스텝 N" → 래더의 그 회로(QA 중이면 [래더 보기]로 바꿔서) · "코드 스텝 N" → pymodbus 코드 창을 열고 그 회로
   · "@x,z" → 그 자리에 가장 가까운 설비 · 그 밖의 글 → 배치도에서 태그 이름·구역 이름이 맞는 설비
   풀 수 없는 대상은 링크 없이 이름만. 표시 없이 글에 장치 번호(X25 등)가 섞여 있어도 프로그램에 있는 장치면 링크로 만든다. */
const REF_DEV = /^(SM|SD|X|Y|M|L|B|F|D|W|R|T|C|ZR)[0-9A-F]+$/i;
const REF_MARK = /\[\[([^\[\]|\n]{1,80})(?:\|([^\[\]\n]{1,120}))?\]\]/g;
function refParts() { return (typeof FVMAP !== "undefined" && FVMAP.L?.parts) || []; }
function refDevKey(d) { return typeof devKey === "function" ? devKey(d) : String(d).toUpperCase(); }
function refProgHas(d) { try { return !!(P.proj && tutorIndex().byDev.get(refDevKey(d))?.length); } catch (e) { return false; } }
function refPartsOfDevs(devs) {
  const ks = new Set(devs.map(refDevKey)), out = [];
  refParts().forEach((p, i) => { if ((p.tags || []).some((t) => t.device && ks.has(refDevKey(t.device)))) out.push(i); });
  return out;
}
function refPartsOfName(name) {
  const n = name.trim().toLowerCase(); if (n.length < 2) return [];
  const exact = [], part = [];
  refParts().forEach((p, i) => {
    const names = [p.group, ...(p.tags || []).flatMap((t) => [t.name, (t.name || "").split(" | ")[0], (t.name || "").split(" | ").pop()])].filter(Boolean).map((s) => s.toLowerCase());
    if (names.includes(n)) exact.push(i); else if (names.some((s) => s.includes(n))) part.push(i);
  });
  return exact.length ? exact : part.slice(0, 12);
}
/* 표시 없이 쓴 설비 이름도 링크로(사용자: 보고 속 "Table 2" · "Dispatch 1~4" · "Remover" · "크레인 2"에 링크가 안 달림 — AI가 [[ ]]를 처음 한 번만 달거나 줄여 썼다).
   배치도의 이름(구역 · 태그의 "구역 |" 앞 · 개체 이름 — 영문이 든 것만)과 그 뒤쪽 두 낱말 이상(WH Table 2 → "Table 2"), 번호 범위("Dispatch 1~4"),
   설비 종류("Remover"), 한글 별칭("크레인 2" → 스태커 크레인 중 이름이 2로 끝나는 것, 1은 번호 없는 것). 배치도가 바뀌면 다시 만든다. */
const REF_KO = { "스태커 크레인": "StackerCrane", "크레인": "StackerCrane", "턴테이블": "Turntable", "엘리베이터": "Elevator", "리프트": "Elevator" };
const REF_PREFAB = ["Remover", "Emitter", "StackerCrane", "Turntable"];
const REF_IDX = { L: null, map: null, re: null };
const refEsc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
function refIndex() {
  const L = typeof FVMAP !== "undefined" ? FVMAP.L : null;
  if (REF_IDX.L === L && REF_IDX.re) return REF_IDX;
  const full = new Set();
  for (const p of refParts()) for (const n of [p.group, ...(p.names || []), ...(p.tags || []).map((t) => (t.name || "").split(" | ")[0])]) if (n && /[A-Za-z]/.test(n) && n.trim().length >= 3) full.add(n.trim());
  const map = new Map();                                        // 낮춘 글 → 대상(이름 여럿이면 ;로)
  const put = (k, n) => { const c = map.get(k); if (!c) map.set(k, n); else if (!c.split(";").includes(n)) map.set(k, c + ";" + n); };
  for (const n of full) put(n.toLowerCase(), n);
  for (const n of full) {                                       // 뒤쪽 두 낱말 이상 — 이미 다른 설비의 이름 그대로인 것은 그대로 둔다
    const w = n.split(/\s+/);
    for (let k = 1; k <= w.length - 2; k++) { const s = w.slice(k).join(" "); if (s.length >= 6 && w[k].length >= 3 && !full.has(s)) put(s.toLowerCase(), n); }
  }
  const bases = [...new Set([...full].map((n) => /^(.*[A-Za-z])\s+\d+$/.exec(n)?.[1]).filter(Boolean))];
  const keys = [...map.keys()].sort((a, b) => b.length - a.length);
  const B = "(?<![A-Za-z0-9_])", E = "(?![A-Za-z0-9_])";
  // 이름이 없는 설비(태그가 안 이어져 구역·태그 이름이 없는 것 — 예: 장면에 놓기만 한 Tank)는 종류 이름으로 부른다 → 그 종류 이름도 링크로
  // (사용자: 보고의 "셀 1 Tank"에 링크가 안 달림 — 태그가 없는 탱크라 배치도 이름이 없었다)
  const pfs = new Set(REF_PREFAB);
  for (const p of refParts()) { const pf = p.prefab || ""; if (!p.group && !(p.tags || []).length && /^[A-Za-z]{4,}$/.test(pf) && !full.has(pf)) pfs.add(pf); }
  const alts = [
    bases.length ? `${B}(?<rb>${bases.sort((a, b) => b.length - a.length).map(refEsc).join("|")})\\s*(?<ra>\\d+)\\s*[~∼\\-–]\\s*(?<rz>\\d+)${E}` : null,
    `(?<ko>${Object.keys(REF_KO).map(refEsc).join("|")})(?:\\s*(?<kn>\\d+)(?!\\d))?`,
    keys.length ? `${B}(?<nm>${keys.map(refEsc).join("|")})${E}` : null,
    `${B}(?<pf>${[...pfs].sort((a, b) => b.length - a.length).map(refEsc).join("|")})${E}`,
    `${B}(?<dev>(?:SM|SD|X|Y|M|D|T|C)[0-9A-F]*\\d[0-9A-F]*)${E}`,
  ].filter(Boolean);
  Object.assign(REF_IDX, { L, map, full, re: new RegExp(alts.join("|"), "gi") });
  return REF_IDX;
}
function refPrefabParts(pf, n) {                               // 그 종류의 설비들 — n이면 이름이 n으로 끝나는 것(1은 번호 없는 것도)
  const ps = []; refParts().forEach((p, i) => { if ((p.prefab || "").toLowerCase() === pf.toLowerCase()) ps.push([i, (p.tags?.[0]?.name || p.group || "").split(" | ")[0]]); });
  if (n == null) return ps.map((x) => x[0]);
  const hit = ps.filter(([, nm]) => new RegExp(`\\s${n}$`).test(nm));
  return (hit.length ? hit : n === 1 ? ps.filter(([, nm]) => !/\d$/.test(nm)) : []).map((x) => x[0]);
}
/* 대상 글 → {kind, devs, parts, step, code} (null = 풀 수 없음) */
function refResolve(target) {
  const t = String(target || "").trim();
  let pm = /^prefab:([A-Za-z]+)(?:#(\d+))?$/.exec(t);
  if (pm) { const parts = refPrefabParts(pm[1], pm[2] ? +pm[2] : null); return parts.length ? { kind: "part", parts, devs: [] } : null; }
  if (t.includes(";")) {                                      // 이름 여럿(번호 범위 · 같은 줄임말의 설비 여럿)
    const parts = [...new Set(t.split(";").flatMap((n) => refPartsOfName(n)))];
    return parts.length ? { kind: "part", parts, devs: [] } : null;
  }
  let m = /^(코드\s*)?(?:스텝|step)\s*(\d+)$/i.exec(t);
  if (m) return P.proj ? { kind: "step", step: +m[2], code: !!m[1] } : null;
  m = /^@?\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)$/.exec(t);
  if (m) {
    const x = +m[1], z = +m[2], ps = refParts(); if (!ps.length) return null;
    let b = 0; ps.forEach((p, i) => { if (Math.hypot(p.x - x, p.z - z) < Math.hypot(ps[b].x - x, ps[b].z - z)) b = i; });
    return { kind: "part", parts: [b], devs: [] };
  }
  const devs = t.split(/[,\s·/]+/).filter(Boolean);
  if (devs.length && devs.every((d) => REF_DEV.test(d))) {
    const parts = refPartsOfDevs(devs), inProg = devs.filter(refProgHas);
    return parts.length || inProg.length ? { kind: "dev", devs, parts, inProg } : null;
  }
  const parts = refPartsOfName(t);
  return parts.length ? { kind: "part", parts, devs: [] } : null;
}
function refAnchor(label, target, r) {
  const tip = r.kind === "step" ? (r.code ? `코드 창에서 스텝 ${r.step}의 회로 보기` : `래더의 스텝 ${r.step} 회로로 가기`)
    : r.parts?.length ? `배치도·Factory IO 화면에서 이 설비로 가기${r.parts.length > 1 ? ` (${r.parts.length}곳 — 누를 때마다 다음)` : ""}${r.kind === "dev" && r.inProg?.length ? ` (Shift+클릭 = 래더에서 ${r.devs.join(", ")})` : ""}`
    : `래더에서 ${r.devs.join(", ")}를 쓰는 곳으로 가기`;
  return `<a class="reflink ref-${r.kind}" data-ref="${esc(target)}" title="${esc(tip + "\n우클릭 = QA 입력칸에 넣기(이 설비·장치를 두고 피드백)")}">${label}</a>`;
}
/* 글(날것) → HTML. fmt = 링크가 아닌 조각을 HTML로(esc + 굵게 등) */
function refLinks(text, fmt = esc) {
  let out = "", pos = 0;
  const ix = refIndex();
  let last = null;                                            // 바로 앞에 링크한 설비(하나일 때) — 종류만 쓴 말을 그 곁의 것으로
  // 붙여 쓴 번호도 따로(사용자: "Table 2·3처럼 두 요소를 붙여 놓았으면 2, 3 부분에 링크를 따로") — "Table 2·3" · "Dispatch 1, 2" · "크레인 1/2" · "Table 2와 3"
  // 링크(target = 번호로 끝나는 설비 이름 하나 · prefab:X#n) 바로 뒤의 ·,/와 + 숫자를 같은 이름의 그 번호 설비로. 단위가 붙은 숫자(3초 · 2개)는 건너뛴다. → [HTML, 새 자리]
  const more = (s, k, target) => {
    const nextOf = (n) => {
      const pm = /^prefab:([A-Za-z]+)#\d+$/.exec(target);
      if (pm) return `prefab:${pm[1]}#${n}`;
      const full = ix.map.get(String(target).toLowerCase()) || target;      // 줄여 쓴 대상("Table 2")은 온 이름("WH Table 2")으로
      const base = !full.includes(";") && /^(.*\S)\s+\d+$/.exec(full)?.[1];
      return base ? [...ix.full].find((x) => x.toLowerCase() === `${base} ${n}`.toLowerCase()) || null : null;
    };
    let h = "";
    for (let guard = 0; guard < 8; guard++) {
      const t = /^(\s*[·,/、]\s*|\s*(?:와|과|및|and|or)\s+)(\d+)(?![\d.]|\s*(?:초|개|번|분|%|m\b|단계|칸|장|대))/.exec(s.slice(k));
      const nt = t && nextOf(+t[2]), r3 = nt && refResolve(nt);
      if (!r3) break;
      h += fmt(t[1]) + refAnchor(esc(t[2]), nt, r3).replace('class="reflink', 'class="reflink ref-num'); k += t[0].length;      // 따로 누를 수 있게 보이도록(ref-num)
      if (r3.parts?.length === 1) last = r3.parts[0];
    }
    return [h, k];
  };
  const plain = (s) => {                                      // 표시 없이 적힌 장치 번호 · 설비 이름 · 번호 범위 · 종류 · 한글 별칭도 링크로(refIndex)
    let h = "", k = 0;
    for (const m of s.matchAll(ix.re)) {
      const g = m.groups || {};
      let target = null;
      if (g.rb) {                                             // Dispatch 1~4
        const a = +g.ra, z = +g.rz, names = [];
        for (let n = Math.min(a, z); n <= Math.max(a, z) && names.length < 12; n++) { const nm = [...ix.full].find((x) => x.toLowerCase() === `${g.rb} ${n}`.toLowerCase()); if (nm) names.push(nm); }
        target = names.length ? names.join(";") : null;
      } else if (g.ko) target = `prefab:${REF_KO[g.ko]}` + (g.kn ? `#${g.kn}` : "");
      else if (g.nm) target = ix.map.get(g.nm.toLowerCase()) || null;
      else if (g.pf) target = `prefab:${g.pf}`;
      else if (g.dev) target = g.dev !== g.dev.toUpperCase() ? null : refProgHas(g.dev) || refPartsOfDevs([g.dev]).length ? g.dev : null;
      let r = target && refResolve(target); if (!r) continue;
      if (g.pf && r.parts?.length > 1 && !REF_PREFAB.some((x) => x.toLowerCase() === g.pf.toLowerCase())) {      // 종류 이름으로만 부른 것 = 이름 없는(태그 안 이어진) 쪽 — 이름 있는 것은 제 이름으로 부른다
        const P0 = refParts(), bare = r.parts.filter((i) => !P0[i].group && !(P0[i].tags || []).length);
        if (bare.length) { r = { ...r, parts: bare }; if (bare.length === 1) target = `@${P0[bare[0]].x},${P0[bare[0]].z}`; }      // 눌러도 그 설비로 가게 자리로 적어 둔다
      }
      if ((g.pf || (g.ko && !g.kn)) && r.parts?.length > 1 && last != null) {      // "Dispatch 4 끝의 Remover" — 종류만 쓴 것은 바로 앞에 말한 설비에서 가장 가까운 것(5 m 안)
        const P = refParts(), a = P[last], near = r.parts.map((i) => [Math.hypot(P[i].x - a.x, P[i].z - a.z), i]).sort((x, y) => x[0] - y[0])[0];
        const nm = near && near[0] <= 5 ? (P[near[1]].tags?.[0]?.name || P[near[1]].group || "").split(" | ")[0] : "";
        const r2 = nm && refResolve(nm);
        if (r2?.parts?.length === 1) { target = nm; r = r2; }
      }
      if (r.parts?.length === 1) last = r.parts[0];
      h += fmt(s.slice(k, m.index)) + refAnchor(esc(m[0]), target, r); k = m.index + m[0].length;
      const [mh, mk] = more(s, k, target); h += mh; k = mk;
    }
    return h + fmt(s.slice(k));
  };
  for (const m of String(text || "").matchAll(REF_MARK)) {
    const label = m[1].trim(), target = (m[2] ?? m[1]).trim(), r = refResolve(target);
    out += plain(text.slice(pos, m.index)) + (r ? refAnchor(fmt(label), target, r) : fmt(label));
    if (r?.parts?.length === 1) last = r.parts[0];
    pos = m.index + m[0].length;
    if (r) { const [mh, mk] = more(text, pos, target); out += mh; pos = mk; }       // [[Table 2]]·3
  }
  return out + plain(String(text || "").slice(pos));
}
async function refGo(target, e) {
  const r = refResolve(target);
  if (!r) { toast("이 대상을 찾지 못했습니다 — 배치도가 열려 있는지 보세요", true, 4000); return; }
  const qa = typeof QA !== "undefined" && QA.on && typeof QADOCK !== "undefined";
  const toLadder = () => { if (qa && QADOCK.on) { qaDock(false); if (typeof flowPaint === "function") flowPaint(); } };
  const toFactory = () => { if (qa && !QADOCK.on) { qaDock(true); if (typeof flowPaint === "function") flowPaint(); } };
  if (r.kind === "step") {
    if (r.code) { if (typeof codeToggle === "function" && $("#codePane").hidden) codeToggle(true); }
    else toLadder();
    tutorGoStep(r.step);
    if (typeof codeSync === "function") codeSync(true);
    return;
  }
  if (r.parts.length && !(e?.shiftKey && r.inProg?.length)) {
    toFactory();
    if (!FVMAP.L && typeof fvMapToggle === "function") fvMapToggle(true);
    const a = e?.target?.closest?.("a.reflink"), k = a ? (+a.dataset.k || 0) % r.parts.length : 0;   // 설비가 여럿(셀 1·2)이면 누를 때마다 다음 설비로
    if (a) a.dataset.k = k + 1;
    mentionGo(r.parts[k]);
    if (r.parts.length > 1) toast(`${k + 1}/${r.parts.length} — 한 번 더 누르면 다음 설비`, false, 2500);
    return;
  }
  const d = r.inProg?.[0]; if (!d) return;
  toLadder();
  const i = tutorPickInstr(d, "", null);
  if (i != null) tutorGoInstr(i);
}
document.addEventListener("click", (e) => {
  const a = e.target.closest("a.reflink[data-ref]"); if (!a) return;
  e.preventDefault(); e.stopPropagation(); refGo(a.dataset.ref, e);
});
/* 우클릭 = QA 입력칸에 곧바로 넣기(사용자: "링크가 붙은 부분은 우클릭해서 qa 입력창에 곧바로 옮겨 넣을 수 있게 — 해당 설비나 센서 등에 관한 피드백을 수월하게").
   설비로 풀리는 링크 → 언급 `@[보이는 이름]`(mention.js — 보낼 때 그 설비의 종류·자리·장치가 AI에게 같이 간다; 셀 1·2처럼 여럿이면 모두),
   래더 스텝 → "이름(스텝 N)", 장치만 → "이름(X25)". 래더 정보 칩(items.js `.lad-chip`)도 같은 방식으로 "X25 이름". */
function refMentionText(label, target) {
  label = String(label || "").replace(/[\[\]\n]/g, " ").replace(/\s+/g, " ").trim().slice(0, 40);
  const r = refResolve(target);
  if (r?.parts?.length && typeof MENTION !== "undefined") {
    const val = r.parts.length > 1 ? r.parts.slice(0, 6) : r.parts[0], same = (v) => JSON.stringify(v) === JSON.stringify(val);
    let tok = `@[${label}]`;
    if (MENTION.reg.has(tok) && !same(MENTION.reg.get(tok))) tok = `@[${label} #${r.parts[0]}]`;     // 같은 이름이 다른 설비를 가리키던 적이 있다
    MENTION.reg.set(tok, val);
    return tok;
  }
  if (r?.kind === "step") return label.includes(String(r.step)) ? label : `${label}(${r.code ? "코드 " : ""}스텝 ${r.step})`;
  if (r?.devs?.length) return r.devs.every((d) => label.toUpperCase().includes(d.toUpperCase())) ? label : `${label}(${r.devs.join(", ")})`;
  return label;
}
document.addEventListener("contextmenu", async (e) => {
  const a = e.target.closest("a.reflink[data-ref], [data-laddev]"); if (!a || typeof mentionInsert !== "function") return;
  e.preventDefault(); e.stopPropagation();
  const text = a.dataset.ref != null ? refMentionText(a.textContent, a.dataset.ref) : `${a.dataset.laddev}${a.dataset.ladname ? " " + a.dataset.ladname : ""}`;
  if (!text) return;
  await mentionInsert([text]);
  toast(`QA 입력칸에 넣었습니다: ${text.replace(/^@\[|\]$/g, "")}`, false, 2500);
}, true);
