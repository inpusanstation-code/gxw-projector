/* 흐름 편집 창(사용자: "흐름 편집을 시작하면 floating box로 별도의 편집 창을 만들어서 유저가 좀 더 자세하게 흐름을 편집할 수 있도록").
   moveflow.js의 [이 흐름 고치기]가 MV.edit를 만들면 이 창이 뜬다(떠 있는 창 — 머리를 끌어 옮기고 모서리로 크기, 자리는 gx_fe_pos).
   ① 차례 표: 설비마다 이름 · 종류 · 구역 · 장치, 앞 설비와 이어져 있는지(끝과 끝 사이 거리 — 1.2 m 넘으면 ⚠), ↑ ↓ ✕, 줄을 누르면 고르고 배치도가 그리로
   ② 넣기: [배치도에서 골라 넣기](MV.edit.add — mvFlowPick이 받는다) · 고른 설비 곁에 이어진 설비 제안(눌러서 바로 넣기)
   ③ 이 줄의 지금 단계(설계 — QA 상황판의 zones) · ④ AI에게 덧붙일 말(#feNote — 적용할 때 같이 간다)
   ⑤ [처음 차례로] · [그만두기] · [적용하고 AI에게 맡기기](mvFlowApply). 흐름 띠는 짧은 안내만 남긴다. */
const FE = { orig: null, line: null };
const FE_CARRY = /Turntable|Sorter|Transfer|Elevator|MachiningCenter|Crane|Pusher|PickNPlace|Palletizer|Conveyor|Roller|Curve|Scale|Lift/i;
function feParts() { return FVMAP.L?.parts || []; }
function feName(p) { return (p?.tags?.[0]?.name || p?.names?.[0] || p?.group || p?.prefab || "?"); }
function feEnds(p) {                                          // 부품이 타는 설비의 양 끝(길이를 모르면 가운데)
  const h = (p.len || 0) / 2;
  return h ? [[p.x - p.fx * h, p.z - p.fz * h], [p.x + p.fx * h, p.z + p.fz * h]] : [[p.x, p.z]];
}
function feSeg(pt, p) {                                       // 점 → 설비 축(선분)까지의 거리
  const e = feEnds(p); if (e.length < 2) return Math.hypot(pt[0] - e[0][0], pt[1] - e[0][1]);
  const [[ax, az], [bx, bz]] = e, L2 = (bx - ax) ** 2 + (bz - az) ** 2, t = Math.max(0, Math.min(1, ((pt[0] - ax) * (bx - ax) + (pt[1] - az) * (bz - az)) / L2));
  return Math.hypot(pt[0] - ax - t * (bx - ax), pt[1] - az - t * (bz - az));
}
function feGap(a, b) {                                        // 두 설비 사이 틈(m): 한쪽 끝에서 다른 쪽 축까지(끝끼리 맞닿음 · 옆구리로 들어감 둘 다) − 벨트 반 폭 0.5, 길이를 모르는 설비는 반지름 0.6
  let d = Infinity;
  for (const u of feEnds(a)) d = Math.min(d, feSeg(u, b));
  for (const v of feEnds(b)) d = Math.min(d, feSeg(v, a));
  return Math.max(0, d - 0.5 - (a.len ? 0 : 0.6) - (b.len ? 0 : 0.6));
}
function feCarrier(p) { return p && (p.kind === "conveyor" || FE_CARRY.test(p.prefab || "")); }
function feNear(i, have) {                                    // 고른 설비 곁에 이어진(1.5 m 안) 부품이 타는 설비 — 아직 차례에 없는 것
  const P = feParts(), a = P[i]; if (!a) return [];
  return P.filter((q) => q.i !== i && !have.includes(q.i) && feCarrier(q)).map((q) => [feGap(a, q), q]).filter(([d]) => d <= 1.5).sort((x, y) => x[0] - y[0]).slice(0, 6);
}
function feOpen() {
  let w = $("#flowEd");
  if (!w) {
    w = document.createElement("section"); w.id = "flowEd"; w.setAttribute("aria-label", "흐름 편집");
    w.innerHTML = `<div class="fv-head"><b id="feTitle">흐름 고치기</b><small id="feSub"></small><span class="grow"></span><button data-feclose title="그만두기(고친 것을 버림)">×</button></div><div class="fe-body" id="feBody"></div>`
      + `<div class="fe-foot"><button class="btn small" data-feorig title="이 창을 연 때의 차례로">처음 차례로</button><span class="grow"></span><button class="btn small" data-feclose>그만두기</button>`
      + `<button class="btn small primary" data-feapply title="이 차례를 설계에 적어 두고, AI가 이 줄의 단계·래더를 새 차례대로 다시 짜서 돌려 확인합니다">적용하고 AI에게 맡기기</button></div>`;
    document.body.appendChild(w);
    dragBy($(".fv-head", w), w);
    try { const s = JSON.parse(lsGet("gx_fe_pos") || "null"); if (s) Object.assign(w.style, { left: s.l, top: s.t, width: s.w, height: s.h, right: "auto", bottom: "auto" }); } catch (e) { /* 처음 자리 */ }
    const save = () => lsSet("gx_fe_pos", JSON.stringify({ l: w.style.left, t: w.style.top, w: w.offsetWidth + "px", h: w.offsetHeight + "px" }));
    w.addEventListener("mouseup", save);
  }
  w.hidden = false;
}
function feClose() { const w = $("#flowEd"); if (w) w.hidden = true; FE.orig = null; FE.line = null; }
function feRender() {
  const e = MV.edit;
  if (!e) { feClose(); return; }
  if (FE.line !== e.line || !FE.orig) { FE.line = e.line; FE.orig = [...e.parts]; }
  feOpen();
  const P = feParts(), cur = (MV.lines || []).find((l) => l.line === e.line);
  $("#feTitle").textContent = `흐름 고치기 — ${cur?.name || "줄 " + e.line}`;
  const changed = JSON.stringify(e.parts) !== JSON.stringify(FE.orig);
  $("#feSub").textContent = ` 설비 ${e.parts.length}개${changed ? " · 고침" : ""}`;
  const rows = e.parts.map((i, n) => {
    const p = P[i] || {}, nm = feName(p), [area, tail] = nm.includes(" | ") ? nm.split(" | ") : [p.group || "", nm];
    const gap = n ? feGap(P[e.parts[n - 1]] || p, p) : null;
    const link = n ? `<div class="fe-link ${gap > 1.2 ? "bad" : gap > 0.3 ? "near" : "ok"}">${gap > 1.2 ? `⚠ 앞 설비와 ${gap.toFixed(1)} m 떨어져 있습니다 — 부품이 이어서 갈 수 없을 수 있습니다` : gap > 0.3 ? `↓ ${gap.toFixed(1)} m 틈` : "↓ 이어짐"}</div>` : "";
    const devs = (p.tags || []).filter((t) => t.device).slice(0, 6).map((t) => `<span class="fe-dev" title="${esc(t.name || "")}"><b>${esc(t.device)}</b> ${esc((t.name || "").split(" | ").pop())}</span>`).join("");
    return link + `<div class="fe-row${e.at === n ? " on" : ""}" data-ferow="${n}"><em>${n + 1}</em><div class="fe-what"><b>${esc(area || tail || nm)}</b> <small>${esc([area ? tail : "", p.prefab].filter(Boolean).join(" · "))}</small><div class="fe-devs">${devs || `<small class="fe-mut">장치 없음</small>`}</div></div>`
      + `<span class="fe-btns"><button data-femv="-1" title="앞으로" ${n ? "" : "disabled"}>↑</button><button data-femv="1" title="뒤로" ${n < e.parts.length - 1 ? "" : "disabled"}>↓</button><button data-fedel title="이 흐름에서 빼기">✕</button></span></div>`;
  }).join("");
  const at = e.at == null ? e.parts.length - 1 : e.at, near = at >= 0 ? feNear(e.parts[at], e.parts) : [];
  const steps = (QA.st?.lines?.[e.line]?.zones || []).flatMap((z) => z.steps || []);
  const html = `<div class="fe-sec">부품이 타고 갈 차례 <small>줄을 누르면 고르고 배치도가 그 설비로 갑니다</small></div><div class="fe-seq">${rows || `<div class="fe-mut">차례가 비었습니다</div>`}</div>`
    + `<div class="fe-sec">설비 넣기 <small>${at >= 0 ? `${at + 1}번 뒤에 들어갑니다` : "맨 앞에 들어갑니다"}</small></div>`
    + `<div class="fe-add"><button class="btn small${e.add ? " primary" : ""}" data-feadd>${e.add ? "배치도에서 고르는 중… (끝내기)" : "＋ 배치도에서 골라 넣기"}</button>`
    + (near.length ? `<div class="fe-near"><small>${esc(feName(P[e.parts[at]]).split(" | ").pop())} 곁에 이어진 설비:</small>${near.map(([d, q]) => `<button class="fe-cand" data-feins="${q.i}" title="${esc(feName(q))} — ${d.toFixed(1)} m">＋ ${esc(feName(q).split(" | ").pop())} <small>${esc(q.prefab)}</small></button>`).join("")}</div>`
      : `<small class="fe-mut">고른 설비 곁(1.5 m 안)에 아직 차례에 없는 설비가 없습니다</small>`) + `</div>`
    + `<details class="fe-steps"${lsGet("gx_fe_steps") === "1" ? " open" : ""}><summary>이 줄의 지금 단계 (설계 ${steps.length}단계)</summary>`
    + (steps.length ? `<table><tbody>${steps.map((s) => `<tr><td>${s.k}</td><td>${esc(s.name || "")}<div class="fe-mut">${esc((s.outs || []).join(", ") || "켜는 것 없음")} → ${esc(s.wait || "")}</div></td></tr>`).join("")}</tbody></table>` : `<div class="fe-mut">QA 세션을 켜면 이 줄의 단계가 보입니다</div>`)
    + `</details>`
    + `<div class="fe-sec">AI에게 덧붙일 말 <small>왜 이렇게 바꾸는지, 지켜야 할 것 — 적용할 때 같이 갑니다</small></div><textarea id="feNote" rows="3" placeholder="예: 셀 2 팔레트는 Table 2를 거치지 말고 바로 Dispatch 4로">${esc(FE.note || "")}</textarea>`;
  const body = $("#feBody"), keepNote = $("#feNote")?.value;
  if (body.dataset.h !== html) { const st = body.scrollTop; body.dataset.h = html; body.innerHTML = html; body.scrollTop = st; if (keepNote != null) $("#feNote").value = keepNote; }
  $("[data-feapply]", $("#flowEd")).disabled = e.parts.length < 2;
}
document.addEventListener("click", (ev) => {
  const w = ev.target.closest("#flowEd"); if (!w) return;
  const e = MV.edit;
  if (ev.target.closest("[data-feclose]")) { if (e && JSON.stringify(e.parts) !== JSON.stringify(FE.orig) && !confirm("고친 차례를 버리고 닫을까요?")) return; MV.edit = null; FE.note = ""; mvFlowDraw(); return; }
  if (!e) return;
  if (ev.target.closest("[data-feapply]")) { FE.note = ""; mvFlowApply(false); return; }
  if (ev.target.closest("[data-feorig]")) { e.parts = [...FE.orig]; e.at = e.parts.length - 1; mvFlowDraw(); return; }
  if (ev.target.closest("[data-feadd]")) { e.add = !e.add; mvFlowDraw(); return; }
  const ins = ev.target.closest("[data-feins]");
  if (ins) { const i = +ins.dataset.feins, k = e.at == null ? e.parts.length : e.at + 1; e.parts.splice(k, 0, i); e.at = k; mvFlowDraw(); if (FVMAP.L) FVMAP.select(i, true); return; }
  const row = ev.target.closest("[data-ferow]"); if (!row) return;
  const n = +row.dataset.ferow, mv = ev.target.closest("[data-femv]");
  if (mv) { const k = n + +mv.dataset.femv; if (k >= 0 && k < e.parts.length) { [e.parts[n], e.parts[k]] = [e.parts[k], e.parts[n]]; e.at = k; mvFlowDraw(); } return; }
  if (ev.target.closest("[data-fedel]")) { e.parts.splice(n, 1); e.at = Math.min(n, e.parts.length - 1); mvFlowDraw(); return; }
  e.at = n; mvFlowDraw(); if (FVMAP.L) FVMAP.select(e.parts[n], true);
});
document.addEventListener("input", (ev) => { if (ev.target.id === "feNote") FE.note = ev.target.value; });
document.addEventListener("toggle", (ev) => { if (ev.target.matches?.(".fe-steps")) lsSet("gx_fe_steps", ev.target.open ? "1" : "0"); }, true);
{ const draw = mvFlowDraw; mvFlowDraw = function () { draw(); feRender(); }; }        // 차례가 바뀔 때마다(띠·배치도와 같이) 창도
