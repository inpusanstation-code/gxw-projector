/* 재료 흐름 — 배치도에 Emitter의 재료마다 길을 그린다(QA 배치도 FVMAP · 래더 만들기 창 SCMAP 둘 다). 계산은 파이썬 matflow.py(Api.mat_flow).
   (사용자: "흐름만들기를 좀더 직관적으로 … 선으로 그어서 이을수 있게", "배치도 흐름선을 emit에서 나오는 재료를 기준으로 … pickandplace에서는 결합이나 이동(pallete, box등)을 선택,
    pusher나 blade 등의 분류기기에서는 분류여부를 선택, stacker에서는 적재 표시, 결합된 상태가 될경우는 결합된 재료의 흐름선과 같이 이어서", "qa랑 처음에 factoryio 파일 불러와서 레더 구성할떄 둘다")
   - 재료 줄: Emitter → 지나가는 설비(컨베이어 축을 따라) → Remover. 분류해 보낸 갈래는 같은 색 점선.
   - 집게: 결합 · 싣기(이동) · 쓰지 않음 — 결합·싣기면 놓는 재료의 줄이 그 자리에서 받는 재료의 줄로 건너가 **나란히 붙어** 끝까지 간다.
   - 분류(푸셔·멈춤 날·휠 분류기·턴테이블): 분류함 / 그냥 지나감 · 창고(스태커 크레인): 적재 / 지나감 — 배치도의 동그라미를 누르면 고른다.
   - [✏ 선 긋기]: 설비에서 설비로 끌어 선을 그으면 재료가 거기서 그쪽으로 간다(Emitter에서 그으면 거기서 시작). 그은 선을 누르면 지운다.
   - [이 흐름대로 래더 맞추기]: QA = 앱 AI에게(qaAgentAsk) · 래더 만들기 창 = [흐름 고치기](scene_spec_revise)에 그 글을 넣어 AI가 설계를 고친다.
   설정은 장면마다 data/mflow/<장면>.json(Api.mat_flow_set). */
const MAT_OPKO = { combine: "결합", move: "싣기", none: "쓰지 않음", sort: "분류함", pass: "그냥 지나감", store: "적재", base: "Product Base로", lid: "Product Lid로" };
const MAT_LETTER = { combine: "결", move: "싣", none: "집", sort: "분", pass: "–", store: "적", base: "B", lid: "L" };
let MAT_NAMES = {};                                            // 아이템 코드 → Factory IO 이름(파이썬 matflow.FIO_NAME)
const matItemKo = (n) => MAT_NAMES[n] || n;
const matItemLabel = (n, base) => matItemKo(n) + (/^RawMaterial/.test(n) ? " (CNC)" : "") + (base ? " (받침)" : "");      // 사용자: "cnc가 처리할수 있는 재료는 (cnc)라고 표기"
/* 기준 Emitter(여러 개 체크 — 기본 전부): 장면마다 꺼 둔 Emitter key를 기억 */
const matOffKey = (map) => "gx_mf_off_" + (matState(map).path || "").split(/[\\/]/).pop();
function matOff(map) { try { return new Set(JSON.parse(lsGet(matOffKey(map)) || "[]")); } catch (e) { return new Set(); } }
function matOffSet(map, set) { lsSet(matOffKey(map), JSON.stringify([...set])); }

const matLabel = (m) => m.title || m.name;      // 재료 이름 + 가는 곳(사용자: "어떤재료의 흐름인지 알수가 없잖아")
/* 줄 위 길이의 frac 자리 점 */
function matAlong(q, frac) {
  const seg = []; let tot = 0;
  for (let k = 1; k < q.length; k++) { const l = Math.hypot(q[k][0] - q[k - 1][0], q[k][1] - q[k - 1][1]); seg.push(l); tot += l; }
  let want = tot * frac;
  for (let k = 1; k < q.length; k++) { if (want <= seg[k - 1] || k === q.length - 1) { const t = seg[k - 1] ? Math.min(1, want / seg[k - 1]) : 0; return { p: [q[k - 1][0] + (q[k][0] - q[k - 1][0]) * t, q[k - 1][1] + (q[k][1] - q[k - 1][1]) * t], tot }; } want -= seg[k - 1]; }
  return { p: q[0], tot };
}
function matState(map) { return (map.mf ||= { on: false, draw: false, data: null, sel: null, path: "", busy: false }); }
function matPathOf(map) { return map === SCMAP ? (SC.path || "") : (FVMAP.L?.path || (typeof FV !== "undefined" && FV.layout?.path) || ""); }

async function matLoad(map, force) {
  const s = matState(map), path = matPathOf(map);
  if (!s.on || !map.L) { matPaint(map); return; }
  if (s.data && s.path === path && !force) { matPaint(map); return; }
  let r = null; try { r = await window.pywebview.api.mat_flow(path || null); } catch (e) { /* 다음에 */ }
  s.path = path; s.data = r?.ok ? r : null; if (r?.item_names) MAT_NAMES = r.item_names;
  if (s.data && !s.focusEm) {                                  // 다시 켜도 고르던 Emitter·재료 그대로
    try { const k = JSON.parse(lsGet("gx_mf_focus_" + String(path).split(/[\\/]/).pop()) || "null"); if (k && s.data.emitters?.some((e) => e.key === k.em)) { s.focusEm = k.em; s.item = k.item || null; } } catch (e) { /* 없음 */ }
  }
  if (r && !r.ok && force) toast(r.error || "재료 흐름을 읽지 못했습니다", true, 5000);
  // 기준이 아직 없으면 처음 읽은 흐름도를 기준으로(그 뒤 사용자가 바꾼 분류기만 래더에 넣는다)
  if (map === FVMAP && s.data && map.L?.parts && !matSortBase(path)) { try { matSortBaseNow(map); } catch (e) { /* 다음에 */ } }
  matPaint(map);
  // 설정 파일에 fit_ladder(밖에서 — AI 도구·앱 밖의 손질이 적어 둔 한 번짜리 부탁)가 있으면 흐름도를 지금 래더에 맞춘다(저장하면 그 표시는 지워진다)
  if (map === FVMAP && s.data?.cfg?.fit_ladder && !s.fitting) { s.fitting = true; setTimeout(() => matFitToLadder(map).finally(() => { s.fitting = false; }), 800); }
}
/* 흐름도를 고친 것이 공정(래더)을 바꿔야 하는 것인가 — 예전 설정과 견줘 바뀐 열쇠.
   sort = 분류기의 곧게/갈래만 바뀜(앱이 비전 값 조건으로 바로 넣는다) · ai = 길·가공·결합·재료·출하가 바뀜(단계를 다시 짜야 해서 AI가) */
const MAT_FLOW_KEYS = ["item_routes", "routes", "custom", "ops", "joins", "links", "ships", "items"];
function matEditKind(a, b) {
  const noStore = (c) => c && { ...c, item_routes: Object.fromEntries(Object.entries(c.item_routes || {}).map(([e, its]) => [e, Object.fromEntries(Object.entries(its || {}).map(([it, ch]) => { const { "@store": _s, ...rest } = ch || {}; return [it, rest]; }).filter(([, ch]) => Object.keys(ch).length))]).filter(([, its]) => Object.keys(its).length)) };
  a = noStore(a); b = noStore(b);                               // 적재할 창고(@store)는 앱이 창고 분류 규칙으로 바로 넣는다(matStoreSet → mat_store_sync) — 여기서는 세지 않는다
  const j = (v) => JSON.stringify(v ?? null);
  const keys = MAT_FLOW_KEYS.filter((k) => j(a?.[k]) !== j(b?.[k]));
  if (!keys.length) return null;
  if (keys.some((k) => k !== "item_routes")) return "ai";
  const paths = (c) => j(Object.entries(c?.item_routes || {}).map(([e, its]) => [e, Object.entries(its || {}).map(([it, ch]) => [it, ch?.["@path"] || null])]).filter(([, v]) => v.some(([, p]) => p)));
  return paths(a) !== paths(b) ? "ai" : "sort";
}
const matAutoSync = () => lsGet("gx_mf_autosync") !== "0";
/* 흐름도가 기준 — 사용자: "앞으로는 흐름도에 맞춰서 공정과정을 앱이 알아서 맞춰주도록".
   흐름도를 고치면 잠깐 뒤(분류만 1.5초 · 길 등은 8초 — 이어서 고치면 다시 셈) 앱이 공정을 맞춘다: 늘 돌 벨트 → 분류 조건 → 그래도 다르거나 길이 바뀌었으면 AI에게. */
function matSyncQueue(map, kind) {
  const s = matState(map);
  matLadFirst(s.path, false);
  const ai = kind === "ai" || !!s.sync?.ai;
  clearTimeout(s.syncTimer);
  s.sync = { ai, auto: matAutoSync(), running: false };
  if (s.sync.auto) s.syncTimer = setTimeout(() => matSyncRun(map), ai ? 8000 : 1500);
  matPanel(map);
}
async function matSyncRun(map) {
  const s = matState(map), q = s.sync; if (!q || q.running) return;
  clearTimeout(s.syncTimer);
  if (s.draw2 || s.edit || s.busy) { s.syncTimer = setTimeout(() => matSyncRun(map), 3000); return; }      // 그리는 중이면 끝난 뒤에
  q.running = true; matPanel(map);
  try {
    if (!q.ai) {
      await matKeepRunning(map);
      s.sortSig = null; await matApplySorts(map, true);
      const cmp = await matCompare(map);
      if (!(cmp || []).some((c) => !c.ok) && !s.sortAsk) { s.sync = null; matPanel(map); toast("흐름도대로 공정을 맞췄습니다 — 분류 조건을 래더에 넣었습니다", false, 5000); return; }
    }
    s.sync = null;
    await matApply(map);                                       // 길이 바뀌었거나 앱이 못 넣은 분류 = AI가 단계를 다시 짠다(하는 중이면 대기에 올라감)
  } catch (e) { s.sync = null; toast("공정을 흐름도에 맞추지 못했습니다 — [이 흐름대로 래더 맞추기]를 눌러 주세요", true, 6000); }
  matPanel(map);
}
async function matSave(map, cfg, quiet = false) {
  const s = matState(map);
  const kind = quiet || map !== FVMAP ? null : matEditKind(s.data?.cfg, cfg);
  if (s.busy) return; s.busy = true;
  let r = null; try { r = await window.pywebview.api.mat_flow_set(s.path || matPathOf(map) || null, cfg); } finally { s.busy = false; }
  if (!r?.ok) { toast(r?.error || "저장하지 못했습니다", true, 5000); return; }
  s.data = r; if (r?.item_names) MAT_NAMES = r.item_names; matPaint(map);
  // (r.stamp = 저장한 뒤의 파일 시각 — 이 배치도가 스스로 다시 읽지 않게)
  // 같은 장면을 보는 다른 배치도(래더 만들기 창 ↔ QA)도 새 설정으로 — 안 그러면 그쪽이 들고 있던 예전 설정으로 저장해 방금 것을 지운다
  for (const other of [SCMAP, FVMAP]) { if (other === map || !other.mf?.data || other.mf.path !== s.path) continue; other.mf.data = r; matPaint(other); }
  // 흐름도를 바꾸면 래더의 분류기도 따라 — 사용자: "당연히 분류기들은 흐름도에 맞춰지게 레더를 자동으로 구성해야지"
  // 단, '흐름도를 지금 래더에 맞춤'(cfg.ladder_first) 뒤에는 흐름도가 래더를 바꾸지 않는다(비교만) — 사용자가 분류를 직접 바꾸면 풀린다
  if (map === FVMAP) {
    clearTimeout(s.sortTimer);
    if (kind) matSyncQueue(map, kind);                         // 흐름도를 고쳤다 = 앱이 공정을 맞춘다
    else s.sortTimer = setTimeout(() => (s.focusEm ? matCompare(map) : null)?.catch?.(() => {}), 600);
  }
}
/* 흐름도를 지금 돌아가는 래더에 맞추기(사용자: "흐름도랑 다르게 돌아가는데 지금 공장 제대로 돌아가니까 흐름도를 지금 돌아가는 거에 맞춰") —
   래더는 그대로. Emitter마다 재료마다: 손으로 그린 길(@path)을 지우고, 길 위의 분류기를 래더의 조건(Api.sort_info의 simple: 그 자리 Part ID·비전 값)으로
   곧게/갈래를 정한다(래더가 안 쓰는 분류기 = 곧게, 조건을 재료로 판단할 수 없는 것(번갈아 D70x 등) = 앱의 기본 그대로).
   흐름도에서만 바꿔 둔 Emitter 재료(cfg.items)도 장면(지금 공장) 것으로 되돌린다. 그 뒤로는 흐름도가 래더를 자동으로 바꾸지 않는다(cfg.ladder_first). */
async function matFitToLadder(map) {
  const s = matState(map); if (!s.data) return;
  let info = null; try { info = await window.pywebview.api.sort_info(); } catch (e) { /* 없음 */ }
  if (!info?.ok) { toast(info?.error || "래더의 분류 정보를 읽지 못했습니다(프로젝트를 여세요)", true, 5000); return; }
  let c = matCfg(map);
  matLadFirst(s.path, true);
  if (c.items) for (const e of s.data.emitters || []) if (e.planned) delete c.items[e.key];     // 장면(지금 공장)이 내는 재료로
  clearTimeout(s.syncTimer); s.sync = null;
  await matSave(map, c, true);                                 // 재료가 바뀌면 줄도 바뀌므로 먼저 저장해 다시 읽는다
  const D = matState(map).data; if (!D) return;
  c = matCfg(map); c.item_routes = {};
  const P = map.L?.parts || [], byPart = new Map(info.points.map((p) => [p.part, p]));
  const want = (part, name) => {
    const pt = byPart.get(part);
    if (!pt || !pt.used) return "main";                        // 래더가 안 쓰는 분류기 = 그대로 지나감
    const sm = pt.simple, code = matVisionCode(name);
    if (!sm?.values?.length || code == null || /D7\d\d/.test((pt.text || "") + JSON.stringify(pt.extra_conds || []))) return null;
    const v = sm.values.map(Number), op = sm.op || "=";
    const hit = op === "=" ? v.includes(code) : op === "<>" ? !v.includes(code) : op === "<" ? code < v[0] : op === "<=" ? code <= v[0] : op === ">" ? code > v[0] : op === ">=" ? code >= v[0] : null;
    return hit == null ? null : hit ? "branch" : "main";
  };
  let n = 0, unsure = new Set();
  for (const em of D.emitters || []) {
    const items = D.materials.find((m) => matEmHas(m, em.i) && m.branch_of == null)?.stages?.[0]?.items || [];
    for (const it of items) {
      const ch = {};
      for (let g = 0; g < 24; g++) {                           // 앞 분류기부터 하나씩 정하고 다시 따라간다(갈래로 가면 뒤 분류기가 바뀐다)
        const R = matRoute(D, em, it, ch, items, P);
        let cur = it, changed = false;
        for (const st of R.stops) {
          if (st.what && st.kind !== "sort") cur = st.what;
          if (st.kind !== "sort" || st.key in ch) continue;
          if (/Turntable/i.test(P[st.part]?.prefab || "")) { ch[st.key] = st.ch; continue; }
          const w = want(st.part, cur);
          if (w == null) unsure.add(st.name);
          ch[st.key] = w || st.ch; changed = true; break;
        }
        if (!changed) break;
      }
      if (Object.keys(ch).length) { (c.item_routes[em.key] ||= {})[it] = ch; n++; }
    }
  }
  await matSave(map, c, true);
  matSortBaseNow(map);                                         // 지금 흐름도 = 지금 공정(기준)
  s.cmpOpen = true; await matCompare(map).catch(() => {});
  toast(`흐름도를 지금 래더에 맞췄습니다 — 재료 ${n}가지의 분류기 곧게/갈래를 래더 조건대로, 손으로 그린 길은 지움`
    + (unsure.size ? ` · 래더 조건이 재료 색이 아니라(번갈아·단계 조건) 앱 기본으로 둔 분류기: ${[...unsure].join(", ")}` : "") + " · 래더는 바꾸지 않았습니다 · 이제부터 흐름도를 고치면 앱이 공정을 그대로 맞춥니다", false, 9000);
}
/* '래더가 기준'(흐름도를 지금 래더에 맞춘 뒤) — 장면마다 localStorage. 켜져 있으면 흐름도를 저장해도 래더를 자동으로 바꾸지 않는다 */
function matLadFirst(path, on) {
  const k = "gx_mf_ladfirst_" + String(path || "").split(/[\\/]/).pop();
  if (on === undefined) return lsGet(k) === "1";
  lsSet(k, on ? "1" : "0");
}
const matCfg = (map) => JSON.parse(JSON.stringify(matState(map).data?.cfg || { links: [], ops: {} }));

/* 점 목록을 화면 좌표에서 옆으로 d만큼 민다(결합해 실려 가는 줄을 받는 줄 곁에 나란히) */
function matOffset(q, d) {
  if (q.length < 2 || !d) return q;
  return q.map((p, k) => {
    const a = q[Math.max(0, k - 1)], b = q[Math.min(q.length - 1, k + 1)], dx = b[0] - a[0], dy = b[1] - a[1], n = Math.hypot(dx, dy) || 1;
    return [p[0] - dy / n * d, p[1] + dx / n * d];
  });
}
function matArrows(q, every) {
  let out = "", acc = 0;
  for (let k = 1; k < q.length; k++) {
    const [ax, ay] = q[k - 1], [bx, by] = q[k], len = Math.hypot(bx - ax, by - ay); acc += len;
    if (len < 1 || acc < every) continue; acc = 0;
    const mx = (ax + bx) / 2, my = (ay + by) / 2, ux = (bx - ax) / len, uy = (by - ay) / len;
    out += `<path d="M${mx + ux * 0.4} ${my + uy * 0.4}L${mx - ux * 0.25 - uy * 0.28} ${my - uy * 0.25 + ux * 0.28}L${mx - ux * 0.25 + uy * 0.28} ${my - uy * 0.25 - ux * 0.28}z"/>`;
  }
  return out;
}
const matPts = (map, ids) => map.flowPts(ids).map((o) => o.p);
const matXY = (map, i) => { const p = map.L?.parts[i]; return p ? map.xy(p.x, p.z) : null; };

/* 겹치는 동그라미를 서로 비켜 놓는다(사용자: "버튼이 겹치면 좀 알아서 안겹치는 구성을 하라고") — pts[k] = [x, y] 또는 null, fixed = 움직이지 않는 것(Emitter 표시) */
function matSpread(pts, fixed, gap = 1.55, gapFix = 2.5) {
  const out = pts.map((p) => p && [...p]);
  for (let it = 0; it < 40; it++) {
    let moved = false;
    for (let a = 0; a < out.length; a++) {
      const A = out[a]; if (!A) continue;
      for (let b = a + 1; b < out.length; b++) {
        const B = out[b]; if (!B) continue;
        let dx = B[0] - A[0], dy = B[1] - A[1], d = Math.hypot(dx, dy);
        if (d >= gap) continue;
        if (d < 1e-3) { dx = Math.cos(b * 2.4); dy = Math.sin(b * 2.4); d = 1; }
        const push = (gap - d) / 2 + 0.01; A[0] -= dx / d * push; A[1] -= dy / d * push; B[0] += dx / d * push; B[1] += dy / d * push; moved = true;
      }
      for (const F of fixed) {
        let dx = A[0] - F[0], dy = A[1] - F[1], d = Math.hypot(dx, dy);
        if (d >= gapFix) continue;
        if (d < 1e-3) { dx = 0; dy = -1; d = 1; }
        const push = gapFix - d + 0.01; A[0] += dx / d * push; A[1] += dy / d * push; moved = true;
      }
    }
    if (!moved) break;
  }
  return out;
}

/* 이름표 자리 잡기: 글 폭을 어림해(글자당 0.36 · 작은 것 0.3) 겹치지 않는 자리(위 · 아래 · 더 위 · 더 아래)를 찾고, 없으면 뺀다. 중요한 것(고른 재료) 먼저 */
function matPlaceLabels(cands, obst) {
  const boxes = obst.map((b) => [...b]), out = [];
  const hit = (b) => boxes.some((o) => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1]);
  [...cands].sort((a, b) => (b.pri || 0) - (a.pri || 0)).forEach((c) => {
    const fs = c.small ? 0.5 : 0.62, w = Math.min(c.t.length, 80) * fs * 0.58 + 0.2, h = fs + 0.2;
    for (const dy of [-0.45, 0.95, -1.25, 1.75, -2.05]) {
      for (const dx of [0.35, -w / 2, -w + 0.2]) {
        const x = c.x + dx, y = c.y + dy, b = [x - 0.1, y - fs, x + w, y + 0.2];
        if (hit(b)) continue;
        boxes.push(b);
        out.push(`<g class="${c.cls}"><text x="${x}" y="${y}">${esc(c.t)}</text></g>`);
        return;
      }
    }
  });
  return out.join("");
}

/* 재료 하나의 이름: 그 단계 아이템 가운데 고른 재료와 같은 색 하나 — 결합·싣기로 묶였을 때만 묶인 이름(Blue Product Base + Blue Product Lid · Pallet + …) */
function matPick(items, color) {
  if (!items?.length) return "";
  if (!color) return items[0];
  const hit = items.find((x) => x.includes(color + " ") && !x.includes("("));
  if (hit) return hit;
  const x = items.find((y) => y.includes("("));
  if (x) { const [head, rest = ""] = x.split(" + ("); const inner = rest.replace(/\)$/, "").split(" · ").find((z) => z.includes(color + " ")); return inner ? `${head} + ${inner}` : x; }
  return items[0];
}
/* 같은 컨베이어에서 같은 재료를 내는 Emitter들은 재료 줄 하나를 같이 쓴다(파이썬 matflow — m.emitters) → 'm.emitter === 그 Emitter'로 찾으면 둘째 Emitter는 제 재료를 못 찾았다
   (재료 단추가 안 뜨고, 이미 내는 재료라 [재료 추가]에도 없음 — 사용자: "metal raw material은 왜 선택 못하나") */
const matEmHas = (m, i) => (m.emitters || [m.emitter]).includes(i);
const matColor = (item) => (/^(Blue|Green|Metal) /.exec(item || "") || [])[1] || "";

/* 고른 재료 하나가 Emitter에서 나와 가는 길(사용자: "그래서 정작 emit에서 나오는건 어디로 간다는건데"):
   본 줄을 따라가다 — 분류기(분류함)에서 그 재료를 갈래로 보내기로 했으면(cfg.item_routes[Emitter][재료][분류기] = "branch") 갈래 줄로,
   결합·싣기로 끝나면 받는 줄로 넘어가 끝까지. → {segs[{m, from, to}], stops[{kind, part, name, …}]} */
/* 어느 창고에 적재할지 — 재료마다 고른다(사용자: "warehouse (stacker) 가 2개인데 흐름도에서 어떤 warehouse에 적재 할지 선택, 변경하게").
   cfg.item_routes[Emitter][재료]["@store"] = 창고(크레인) key | "none"(적재하지 않음) | 없음(자동 = 길이 지나가는 창고).
   고른 창고가 길에서 떨어져 있어도(크레인 2처럼 어느 줄에도 안 닿는 것) 그 창고에 적재로 적는다 — 거기까지 보내는 길(턴테이블·도크)은 AI가 래더로 맞춘다. */
/* 길에서 그 창고의 도크까지 **실제 설비를 따라** 가는 길(파이썬 carrier_graph = D.adj — 맞닿은 컨베이어·턴테이블) → 설비 번호 차례[길 위의 갈라지는 설비, …, 도크]
   · [] = 길이 이미 그 도크를 지난다 · null = 이어진 길이 없다(설비를 놓거나 길을 그려야 한다). 길의 뒤쪽에서 갈라지는 것을 먼저(같은 걸음 수면). */
function matStorePath(D, ids, w) {
  const dock = w.dock; if (dock == null || !D.adj) return null;
  if (ids.includes(dock)) return [];
  const prev = new Map(), q = [];
  [...ids].slice(1).reverse().forEach((i) => { if (D.adj[i]) { prev.set(i, null); q.push(i); } });
  for (let h = 0; h < q.length; h++) {
    const i = q[h];
    if (i === dock) { const out = []; for (let c = i; c != null; c = prev.get(c)) out.push(c); return out.reverse(); }
    (D.adj[i] || []).forEach((j) => { if (!prev.has(j)) { prev.set(j, i); q.push(j); } });
  }
  return null;
}
function matStoreApply(D, R, want, P = [], item = "") {
  const stores = (D.places || []).filter((p) => p.kind === "store" && p.key);
  R.stores = stores;
  // 고르지 않았으면 **래더가 정하는 대로**(설계의 창고 분류 지점 — 파이썬 whstore.info = D.wh): 이 재료의 색을 어느 창고로 보내는지 · 모두 한 곳인지 · RFID처럼 재료와 상관없이 나누는지
  const wh = D.wh, picked = !!want; let split = "";
  if (!want && wh && R.stops.some((s) => s.kind === "store" || s.kind === "storeoff" || s.kind === "end")) {
    const col = matColor(item), byc = wh.by_color || {}, uniq = [...new Set(Object.values(byc))];
    const to = wh.uniform || (col ? byc[col] : uniq.length === 1 ? uniq[0] : null);
    if (to && R.stops.some((s) => s.kind === "store" || s.kind === "storeoff")) want = to;
    else if (wh.rules && R.stops.some((s) => s.kind === "store")) split = wh.text;
  }
  R.whText = wh?.text || "";
  const isSt = (s) => s.kind === "store" || s.kind === "storeoff";
  const at0 = R.stops.findIndex(isSt), endAt = R.stops.findIndex((s) => s.kind === "end" || s.kind === "stop");
  if (want === "none") { R.stops.forEach((s) => { if (s.kind === "store") { s.kind = "storeoff"; s.picked = picked; s.ladder = !picked; } }); }
  else if (want && stores.some((p) => p.key === want)) {
    const w = stores.find((p) => p.key === want), at = at0 >= 0 ? at0 : endAt >= 0 ? endAt : R.stops.length;
    const keep = R.stops.filter((s, k) => !isSt(s) || k < 0);
    const spur = matStorePath(D, R.ids || [], w), nmOf = (i) => String(P[i]?.tags?.[0]?.name || P[i]?.prefab || "").split(" | ")[0];
    keep.splice(Math.min(at, keep.length), 0, { kind: "store", part: w.i, name: w.name, key: w.key, picked, ladder: !picked, spur, via: (spur || []).map(nmOf), nopath: spur === null });
    R.spur = spur && spur.length > 1 ? spur : null;
    R.stops = keep;
  }
  if (split) R.stops.forEach((s) => { if (s.kind === "store") s.split = split; });      // 재료와 상관없이 나뉜다(RFID 번호 등) — 어느 창고일지는 그때그때
  // 창고가 있는 장면인데 이 길에 적재 줄이 없으면(창고 곁을 안 지남) 고를 수 있게 '적재 안 함' 줄을 둔다(배치도에는 안 그린다)
  if (stores.length && !R.stops.some(isSt) && R.stops.length > 1) { const k = R.stops.findIndex((s) => s.kind === "end" || s.kind === "stop"); R.stops.splice(k >= 0 ? k : R.stops.length, 0, { kind: "storeoff", part: stores[0].i, name: "창고", key: null, ghost: true }); }
  return R;
}
function matRoute(D, em, item, choices, items = [], P = []) { return matStoreApply(D, matRoute0(D, em, item, choices, items, P), choices?.["@store"], P, item); }
function matRoute0(D, em, item, choices, items = [], P = []) {
  if (choices?.["@path"]?.length) return matManualRoute(D, em, item, choices["@path"], P);
  const by = Object.fromEntries(D.materials.map((m) => [m.id, m])), col = matColor(item), ki = Math.max(0, items.indexOf(item));
  let cnc = 0;
  let cur = D.materials.find((m) => matEmHas(m, em.i) && m.branch_of == null && !m.ship), idx = 0, g = 0;
  const segs = [], stops = [];
  if (!cur) return { segs, stops };
  stops.push({ kind: "start", part: em.i, name: em.name, what: item });
  while (cur && g++ < 12) {
    const end = cur.cut != null ? cur.cut : cur.parts.length - 1;
    const here = D.nodes.map((n, k) => [n, k]).filter(([n]) => n.mats.some((t) => t.mat === cur.id && t.at >= idx && t.at <= end))
      .map(([n, k]) => [n, k, n.mats.find((t) => t.mat === cur.id).at]).sort((a, b) => a[2] - b[2]);
    let next = null, to = end;
    for (const [n, k, at] of here) {
      const oo = { key: n.key, op: n.op, opts: MAT_OPTS[n.kind] };
      if (n.kind === "machine") { stops.push({ kind: "machine", part: n.part, name: n.name, k, what: matPick(_stageAt(cur, at).items, col), ...oo }); continue; }
      if (n.kind === "store") { stops.push({ kind: n.op === "store" ? "store" : "storeoff", part: n.part, name: n.name, k, ...oo }); continue; }
      if (stops.length && stops[stops.length - 1].part === n.part) continue;          // 결합·싣기로 막 넘어온 그 설비
      if (n.kind === "picker" && n.op !== "none" && n.onto === cur.id && n.pick) {
        const base = matPick(_stageAt(cur, at).items, col);
        stops.push({ kind: "join", part: n.part, name: n.name, k, what: matJoinWhat(D, n.key, matPick(_stageAt(cur, Math.max(0, at - 1)).items, col)) || base, ...oo }); continue;
      }
      if (n.kind === "sorter" && n.op === "sort") {
        const br = D.materials.find((m) => m.parent === cur.id && m.branch_of === n.part);
        if (!br) continue;
        // 고르지 않았으면: 갈래가 가공기(CNC)로 가는 분류기에서는 재료를 번갈아(1번째 곧게 · 2번째 갈래 · …) — 앱이 정한 기본, 사용자가 바꾼다
        // 기본(고르지 않았을 때): 가공기(CNC)로 갈라지는 분류기마다 재료 번호의 c번째 자리(0/1)로 — 재료마다 다른 셀·다른 가공기로 간다
        //   · 곧게 가면 막다른 줄(끝·결합 없음)이고 갈래는 이어지면 갈래로
        const toCnc = D.nodes.some((x) => x.kind === "machine" && x.mats.some((t) => t.mat === br.id));
        const goes = (m) => !!(m.merge || m.end != null || D.materials.some((x) => x.parent === m.id && (x.merge || x.end != null)));
        const mainDead = !(cur.merge || cur.end != null) && D.nodes.filter((x) => x.kind === "sorter" && x.op === "sort" && x.mats.some((t) => t.mat === cur.id && t.at > at)).length === 0;
        let auto = "main";
        if (toCnc) { auto = (ki >> cnc) & 1 ? "branch" : "main"; cnc++; }
        else if (mainDead && goes(br)) auto = "branch";
        const ch = choices?.[n.key] ? (choices[n.key] === "branch" ? "branch" : "main") : auto;                                                           // 갈라 보낼 길이 없는 분류기는 적지 않는다
        stops.push({ kind: "sort", part: n.part, name: n.name, k, key: n.key, ch, can: true, dest: br.dest || "" });
        if (ch === "branch" && br) { to = at; next = { m: br, idx: 0 }; break; }
      }
    }
    segs.push({ m: cur, from: idx, to });
    if (next) { cur = next.m; idx = next.idx; continue; }
    if (cur.merge) {
      const onto = by[cur.merge.into];
      const mn = D.nodes.find((n) => n.part === cur.merge.at);
      stops.push({ kind: cur.merge.op === "move" ? "load" : "combine", part: cur.merge.at, name: mn?.name || "", key: mn?.key, op: mn?.op, opts: MAT_OPTS.picker,
        what: matJoinWhat(D, mn?.key, matPick(_stageAt(cur, cur.cut != null ? cur.cut : cur.parts.length - 1).items, col)) || (onto ? matPick(_stageAt(onto, cur.merge.from).items, col) : "") });
      const from = cur.merge.from; cur = onto; idx = from;
      continue;
    }
    if (cur.end != null) stops.push({ kind: "end", part: cur.end, name: (D.places || []).find((p) => p.i === cur.end)?.name || "Remover" });
    else stops.push({ kind: "stop", part: cur.parts[end], name: cur.dest || "" });
    break;
  }
  // 사용자가 결합 상대를 정한 곳부터는 그 이름을 뒤 줄(결합·싣기)이 이어받는다
  let forced = null;
  stops.forEach((st) => {
    const set = st.key && D.cfg?.joins?.[st.key]?.with && D.cfg.joins[st.key].op !== "none";
    if (["join", "combine", "load"].includes(st.kind) && set) { forced = st.what; return; }
    if (forced && ["join", "combine"].includes(st.kind)) st.what = forced;
    else if (forced && st.kind === "load") { st.what = forced.startsWith("Pallet + ") ? forced : `Pallet + ${forced}`; forced = st.what; }
  });
  // 그릴 점(설비 번호 차례): Emitter → 줄마다 지나가는 설비(갈래는 갈라진 분류기부터) → 끝(Remover)
  const ids = [em.i];
  segs.forEach((sg) => { if (sg.m.branch_of != null && sg.from === 0) ids.push(sg.m.branch_of); ids.push(...sg.m.parts.slice(sg.from, sg.to + 1)); });
  const last = stops[stops.length - 1]; if (last?.kind === "end") ids.push(last.part);
  return { segs, stops, ids: ids.filter((v, k) => ids.indexOf(v) === k) };
}
/* 손으로 그은 길(cfg.item_routes[Emitter][재료]["@path"] = 설비 key 차례): 지나가는 설비의 일만 적는다 */
function matManualRoute(D, em, item, keys, P) {
  const byKey = Object.fromEntries((P || []).filter((q) => q.key).map((q) => [q.key, q.i]));
  const ids = keys.map((k) => byKey[k]).filter((i) => i != null);
  const by = Object.fromEntries(D.materials.map((m) => [m.id, m]));
  // 그린 길이 중간에서 끝나 있으면(구조를 바꿔 뒤쪽 설비가 사라졌거나, 끝까지 안 그림) 마지막 설비가 있는 자동 줄을 따라 끝까지 잇는다 — 사용자: "이건 왜 여기서 흐름도가 끊기는데"
  // 끝 = Remover · 창고(크레인). 센서처럼 부품이 타지 않는 설비가 끝에 끼어 있으면 먼저 뗀다.
  const carries = (i) => { const p = P[i]; return p && (p.kind === "conveyor" || /Emitter|Remover|Sorter|Turntable|Machining|Transfer|Stacker|Elevator/i.test(p.prefab || "")); };
  while (ids.length > 1 && !carries(ids[ids.length - 1])) ids.pop();
  for (let g = 0; g < 4 && ids.length; g++) {
    const last = ids[ids.length - 1];
    if (/Remover|Stacker/i.test(P[last]?.prefab || "")) break;
    const m = D.materials.filter((x) => !x.ship && !x.hidden).map((x) => [x, matChain(D, x)]).filter(([, c]) => c.indexOf(last) >= 0 && c.indexOf(last) < c.length - 1)
      .sort((a, b) => (b[0].emitter === em.i) - (a[0].emitter === em.i) || (b[1].length - b[1].indexOf(last)) - (a[1].length - a[1].indexOf(last)))[0];
    if (!m) break;
    const add = m[1].slice(m[1].indexOf(last) + 1).filter((i) => !ids.includes(i));
    if (!add.length) break;
    ids.push(...add);
  }
  const pos = new Map(ids.map((i, k) => [i, k]));
  const at = [];                                              // [차례, 설비] — 장면의 설비 모두(자동 줄이 안 지나가는 것도): 길 위에 있거나 집게·창고는 길 곁 3 m 안
  const near = (q, r) => { let best = null; ids.forEach((i, k) => { const p = P[i]; if (!p || !k) return; const h = (p.len || 0) / 2, t = Math.max(-h, Math.min(h, (q.x - p.x) * (p.fx || 0) + (q.z - p.z) * (p.fz || 0))), d = Math.hypot(q.x - (p.x + t * (p.fx || 0)), q.z - (p.z + t * (p.fz || 0))); if (d <= r && (!best || d < best[0])) best = [d, k]; }); return best && best[1]; };
  (D.equip || []).forEach((e) => {
    let n = D.nodes.find((x) => x.part === e.i) || { part: e.i, name: e.name, kind: e.kind, op: e.kind === "machine" ? (/lid/i.test(e.name) ? "lid" : "base") : e.kind === "picker" ? "combine" : e.kind === "store" ? "store" : "pass" };
    if (n.kind === "picker" && n.op === "none" && n.auto === "none") n = { ...n, op: /pallet|gantry|palletiz/i.test(n.name) ? "move" : "combine" };      // 자동 줄에서는 짝이 없어 '안 씀'이었던 집게 — 그은 길 위에서는 쓴다
    const ov = D.cfg?.ops?.[e.key]; if (ov && (MAT_OPTS[e.kind] || []).includes(ov)) n = { ...n, op: ov };       // 사용자가 고른 것
    n = { ...n, key: e.key };
    if (e.kind === "end") return;
    if (e.kind === "sorter") {                                 // 그린 길이 분류기에서 꺾이면 '갈래', 곧게 지나가면 '곧게'(앞 설비 → 분류기 → 다음 설비의 방향이 45° 넘게 바뀌면)
      const k = pos.get(e.i); if (k == null || k <= 0 || k >= ids.length - 1) return;
      const a = P[ids[k - 1]], b = P[e.i], c = P[ids[k + 1]]; if (!a || !b || !c) return;
      const v1 = [b.x - a.x, b.z - a.z], v2 = [c.x - b.x, c.z - b.z], n1 = Math.hypot(...v1) || 1, n2 = Math.hypot(...v2) || 1;
      const turn = (v1[0] * v2[0] + v1[1] * v2[1]) / n1 / n2 < 0.7;
      at.push([k, { part: e.i, name: e.name, kind: "sorter", key: e.key, ch: turn ? "branch" : "main" }]);
      return;
    }
    if (e.kind === "positioner" && !D.cfg?.joins?.[e.key]?.with) return;        // 위치 결정기는 결합을 정했을 때만 길의 일로
    if (e.kind === "positioner") n = { ...n, kind: "picker", op: D.cfg.joins[e.key].op };
    // 창고는 자동 길과 같은 잣대로: 크레인이 아니라 **도크**(크레인 곁의 로딩 컨베이어)가 길 위·길 곁 2.5 m면 그 창고를 지나는 것
    // (예전엔 크레인 몸체에서 3.2 m만 봐서, 그린 길은 창고 앞을 지나도 '적재' 없이 출하로만 그려졌다 — 사용자: "이건 적재가 안된다는거임?")
    let k = pos.has(e.i) ? pos.get(e.i) : null;
    if (k == null && e.kind === "store" && n.dock != null && P[n.dock]) k = pos.has(n.dock) ? pos.get(n.dock) : near(P[n.dock], 2.5);
    if (k == null && (e.kind === "picker" || e.kind === "store") && P[e.i]) k = near(P[e.i], 3.2);
    if (k != null && k > 0) at.push([k, n, pos.has(e.i)]);
  });
  at.sort((a2, b2) => a2[0] - b2[0]);
  let name = item;
  const stops = [{ kind: "start", part: em.i, name: em.name, what: item }];
  let loaded = false, joined = false;                          // 이미 실렸거나 결합된 재료를, 길 곁을 스치기만 하는 다른 셀의 집게가 또 싣거나 결합하지 않는다
  at.forEach(([, n, onPath]) => {
    if (n.kind === "picker" && n.op !== "none" && !onPath && !D.cfg?.joins?.[n.key]?.with && !D.cfg?.ops?.[n.key]) {
      if (n.op === "move" ? loaded : joined) return;
    }
    if (n.kind === "picker" && n.op === "move") loaded = true; else if (n.kind === "picker" && n.op === "combine") joined = true;
    if (n.kind === "sorter") { stops.push({ kind: "sort", part: n.part, name: n.name, key: n.key, ch: n.ch, can: true, drawn: true }); return; }
    const o = { key: n.key, op: n.op, opts: MAT_OPTS[n.kind] };
    if (n.kind === "machine") { name = name.replace("Raw Material", n.op === "lid" ? "Product Lid" : "Product Base"); stops.push({ kind: "machine", part: n.part, name: n.name, what: name, ...o }); }
    else if (n.kind === "picker" && n.op === "none") stops.push({ kind: "picker", part: n.part, name: n.name, ...o });
    else if (n.kind === "store" && n.op !== "store") stops.push({ kind: "storeoff", part: n.part, name: n.name, ...o });
    else if (n.kind === "picker" && n.op !== "none" && matJoinWhat(D, n.key, name)) { name = matJoinWhat(D, n.key, name); stops.push({ kind: n.op === "move" ? "load" : "combine", part: n.part, name: n.name, what: name, ...o }); }
    else if (n.kind === "picker" && n.op !== "none") { name = n.op === "move" ? (name.startsWith("Pallet + ") ? name : `Pallet + ${name}`) : name.includes("Product Lid") ? name.replace("Product Lid", "Product Base + " + name.split(" ")[0] + " Product Lid") : name.includes("Product Base") ? `${name} + ${name.split(" ")[0]} Product Lid` : name; stops.push({ kind: n.op === "move" ? "load" : "combine", part: n.part, name: n.name, what: name, ...o }); }
    else if (n.kind === "store" && n.op === "store") stops.push({ kind: "store", part: n.part, name: n.name, ...o });
  });
  const last = ids[ids.length - 1];
  if (ids.length > 1) stops.push(P[last]?.prefab === "Remover" ? { kind: "end", part: last, name: (D.places || []).find((p) => p.i === last)?.name || "Remover" }
    : { kind: "stop", part: last, name: (P[last]?.tags?.[0]?.name || P[last]?.prefab || "").split(" | ")[0] });
  return { segs: [], stops, ids, manual: true };
}
function _stageAt(m, k) { let c = m.stages?.[0] || { items: [m.name] }; for (const st of m.stages || []) if (st.at <= k) c = st; return c; }

function matPaint(map) {
  const svg = map.svg; if (!svg?.firstChild) return;
  const s = matState(map);
  if (s.data && s.path) { const v = JSON.stringify({ em: s.focusEm || null, item: s.item || null }); const k = "gx_mf_focus_" + String(s.path).split(/[\\/]/).pop(); if (lsGet(k) !== v) lsSet(k, v); }
  let g = $(".mflow", svg);
  if (!g) { g = document.createElementNS("http://www.w3.org/2000/svg", "g"); g.setAttribute("class", "mflow"); const cv = $(".camview", svg); cv ? svg.insertBefore(g, cv) : svg.appendChild(g); }
  svg.classList.toggle("mf-on", !!(s.on && s.data));
  svg.classList.toggle("mf-draw", !!(s.on && s.draw));
  if (!s.on || !s.data || !map.L) { g.innerHTML = ""; matPanel(map); return; }
  const D = s.data, by = Object.fromEntries(D.materials.map((m) => [m.id, m])), sel = s.sel;
  // 기준 Emitter: 체크한 Emitter의 재료만 보이고, 그 재료가 실려 가는 줄(받는 쪽)은 흐리게 곁들인다
  const off = new Set(), foc = (D.emitters || []).find((e) => e.key === s.focusEm);
  const emOn = (m) => m.custom != null || (foc ? foc.mats.includes(m.id) : !(m.emitters || [m.emitter]).every((e) => off.has(D.emitters?.find((x) => x.i === e)?.key)));
  const shown = new Set(), ctx = new Set();
  D.materials.forEach((m) => { if (!m.ship && emOn(m)) shown.add(m.id); });
  D.materials.forEach((m) => { if (m.ship && !foc && (!off.size || D.nodes.some((n) => n.part === m.ship_from && n.mats.some((t) => shown.has(t.mat))))) shown.add(m.id); });
  [...shown].forEach((id) => { let c = by[id], g2 = 0; while (c?.merge && g2++ < 6) { if (!shown.has(c.merge.into)) ctx.add(c.merge.into); c = by[c.merge.into]; } });
  const isSel = (m) => !ctx.has(m.id) && (!sel || m.id === sel || m.parent === sel || String(m.id).startsWith(sel + "s") || D.materials.some((x) => x.id === sel && x.merge?.into === m.id));
  const lines = [], carried = [], labels = [];
  D.materials.forEach((m) => {
    if (!shown.has(m.id) && !ctx.has(m.id)) return;
    if (m.hidden || (s.edit && s.edit.id === m.id)) return;            // 숨긴 줄 · 지금 고치는 줄(편집 선으로 따로 그린다)
    const ids = m.cut != null ? m.parts.slice(0, m.cut + 1) : m.parts;
    let q = matPts(map, ids);
    const head = m.branch_of != null ? matXY(map, m.branch_of) : matXY(map, m.emitter);
    if (head) q = [head, ...q];
    if (m.merge) { const pk = matXY(map, m.merge.at); if (pk) q.push(pk); }
    else if (m.ship && m.ship_to != null && m.stop?.startsWith("도착") && m.end == null && !m.parts.includes(m.ship_to)) { const e = matXY(map, m.ship_to); if (e) q.push(e); }
    else if (m.end != null) { const e = matXY(map, m.end); if (e) q.push(e); }
    if (q.length < 2) return;
    const cls = `m c${m.color}${m.custom != null ? " cust" : ""}${m.branch_of != null ? " br" : ""}${m.ship ? " ship" : ""}${isSel(m) ? (sel ? " sel" : "") : " dim"}`;
    const full = matLabel(m), nm = full;
    const pts = q.map((v) => v.join(",")).join(" ");
    // 이름표: 줄 길이를 따라 여러 번(긴 줄은 12 칸마다) — 어느 줄이 어떤 재료인지 어디서나 보이게
    // 이름표 = 그 구간의 재료 이름(원료 파랑·초록 → 가공기 뒤 뚜껑 → 결합 뒤 제품 …) — 구간마다 하나, 긴 구간은 14칸마다
    let tags = "";
    const st = m.stages?.length ? m.stages : [{ at: 0, name: full }];
    st.forEach((sg, j) => {
      const to = j + 1 < st.length ? st[j + 1].at : ids.length - 1;
      let seg = matPts(map, ids.slice(sg.at, to + 1)); if (j === 0 && head) seg = [head, ...seg];
      if (seg.length < 2) return;
      const { tot } = matAlong(seg, 0); if (tot < 2.5 && st.length > 1) return;
      const nT = Math.max(1, Math.min(3, Math.floor(tot / 14))), t = sg.name.length > 70 ? sg.name.slice(0, 69) + "…" : sg.name;
      for (let k = 0; k < nT; k++) { const { p } = matAlong(seg, (k + 0.5) / nT); labels.push({ x: p[0], y: p[1], t, cls: `mf-lbl c${m.color}${isSel(m) ? "" : " dim"}`, pri: isSel(m) ? 2 : 1 }); }
    });
    lines.push(`<g class="${cls}" data-mfm="${esc(m.id)}"><title>${esc(full)}${m.stop ? " — " + esc(m.stop) : ""} · 누르면 이 재료만 봅니다</title><polyline class="hit" points="${pts}"/><polyline points="${pts}"/>${matArrows(q, m.branch_of != null ? 4 : 3)}`
      + (m.branch_of == null && m.ship ? `<circle class="mf-em ship" cx="${q[0][0]}" cy="${q[0][1]}" r="0.45"/>` : "") + `</g>`);

    // 결합·싣기: 받는 줄로 건너가(점선) 그 줄 곁에 나란히 끝까지 — 받는 줄이 또 결합되면 그 다음 줄까지 이어 간다
    let cur = m, lvl = 1, guard = 0;
    while (cur.merge && guard++ < 6) {
      const onto = by[cur.merge.into]; if (!onto) break;
      const pk = matXY(map, cur.merge.at), rest = onto.cut != null ? onto.parts.slice(cur.merge.from, onto.cut + 1) : onto.parts.slice(cur.merge.from);
      let r = matPts(map, rest);
      if (onto.merge) { const p2 = matXY(map, onto.merge.at); if (p2) r.push(p2); } else if (onto.end != null) { const e = matXY(map, onto.end); if (e) r.push(e); }
      const off = matOffset(r, 0.32 * lvl);
      if (pk && off.length) carried.push(`<line class="mf-jump c${m.color}${isSel(m) || isSel(onto) ? "" : " dim"}" x1="${pk[0]}" y1="${pk[1]}" x2="${off[0][0]}" y2="${off[0][1]}"/>`);
      if (off.length >= 2) {
        carried.push(`<polyline class="mf-carry c${m.color}${isSel(m) || isSel(onto) ? "" : " dim"}" data-mfm="${esc(m.id)}" points="${off.map((v) => v.join(",")).join(" ")}"><title>${esc(matLabel(m))} — ${MAT_OPKO[cur.merge.op]}되어 '${esc(matLabel(onto))}'와 함께 감 · 누르면 이 재료만 봅니다</title></polyline>`);
        const { p, tot } = matAlong(off, 0.25 + 0.17 * (m.color % 4));      // 여러 재료가 같은 줄에 실리면 이름표가 겹치지 않게 자리를 엇갈림
        const what = (m.stages?.length ? m.stages[m.stages.length - 1].name : m.name);
        if (tot > 3) labels.push({ x: p[0], y: p[1], t: `${what} ${cur.merge.op === "move" ? "실림" : "결합"}`, cls: `mf-lbl carry c${m.color}${isSel(m) || isSel(onto) ? "" : " dim"}`, pri: 0, small: true });
      }
      cur = onto; lvl++;
    }
  });
  // 고른 재료의 길(있으면): 창고 표시를 '이 길이 실제로 여기서 적재되는가'로 — 사용자: "이렇게 된건 적재가 된다는거냐 안된다는거냐"
  // 고른 Emitter의 재료가 아직 없으면(다른 Emitter로 막 넘어옴) 첫 재료로 — 안 그러면 그 재료의 길 하나가 아니라 갈래 줄(점선)까지 다 같은 굵기로 그려져 어디로 가는지 알 수 없다
  if (foc) { const its = D.materials.find((m) => matEmHas(m, foc.i) && m.branch_of == null)?.stages?.[0]?.items || []; if (!its.includes(s.item)) s.item = its[0] || null; }
  const RR = foc && s.item && !s.edit ? (s.draw2 ? matManualRoute(D, foc, s.item, s.draw2.ids.map((i) => map.L.parts[i]?.key).filter(Boolean), map.L.parts)
    : matRoute(D, foc, s.item, D.cfg?.item_routes?.[foc.key]?.[s.item], D.materials.find((m) => matEmHas(m, foc.i) && m.branch_of == null)?.stages?.[0]?.items || [], map.L.parts)) : null;
  const storedHere = (n) => !!RR?.stops?.some((st) => st.part === n.part && st.kind === "store");
  const vis = D.nodes.map((n) => n.mats.some((t) => shown.has(t.mat) || ctx.has(t.mat)) && matXY(map, n.part));
  const fixed = (D.emitters || []).map((e) => matXY(map, e.i)).filter(Boolean);
  const npos = matSpread(vis.map((p) => p && [...p]), fixed);
  const nodes = D.nodes.map((n, k) => {
    if (!vis[k]) return "";
    const p0 = vis[k], p = npos[k];
    const lead = Math.hypot(p[0] - p0[0], p[1] - p0[1]) > 0.3 ? `<line class="mf-lead" x1="${p0[0]}" y1="${p0[1]}" x2="${p[0]}" y2="${p[1]}"/><circle class="mf-leaddot" cx="${p0[0]}" cy="${p0[1]}" r="0.18"/>` : "";
    let extra = "";
    if (n.kind === "store" && n.op === "store" && n.dock != null) { const d = matXY(map, n.dock); if (d) extra = RR ? (storedHere(n) ? `<line class="mf-store in" x1="${d[0]}" y1="${d[1]}" x2="${p0[0]}" y2="${p0[1]}"/>` : "") : `<line class="mf-store" x1="${d[0]}" y1="${d[1]}" x2="${p0[0]}" y2="${p0[1]}"/>`; }
    if (n.kind === "sorter" && n.op === "sort" && !n.branch && n.to) { const [tx, ty] = map.xy(n.to[0], n.to[1]); extra = `<line class="mf-push" x1="${p0[0]}" y1="${p0[1]}" x2="${tx}" y2="${ty}"/>`; }
    const tip = `${n.label} ${n.name} — 지금: ${MAT_OPKO[n.op]}${n.kind === "picker" && n.pick ? ` ('${matLabel(by[n.pick] || { name: "" })}' → '${matLabel(by[n.onto] || { name: "" })}')` : ""} · 누르면 바꿉니다`;
    const offRoute = RR && n.kind === "store" && !storedHere(n);
    return `${extra}${lead}<g class="mfn ${n.kind} op-${n.op}${offRoute ? " offroute" : ""}${RR && storedHere(n) ? " stored" : ""}" data-mfn="${k}"><title>${esc(tip)}</title><circle cx="${p[0]}" cy="${p[1]}" r="0.7"/><text x="${p[0]}" y="${p[1] + 0.27}">${MAT_LETTER[n.op]}</text>`
      + (n.kind === "store" && n.op === "store" && !RR ? `<text class="mf-tag" x="${p[0] + 0.85}" y="${p[1] - 0.55}">적재</text>` : "") + `</g>`;
  }).join("");
  const links = D.links.map((l, k) => { const a = matXY(map, l.ai), b = matXY(map, l.bi); if (!a || !b) return "";
    return `<g class="mfl${l.used ? "" : " unused"}" data-mfl="${k}"><title>그은 선 — 누르면 지웁니다${l.used ? "" : " (어느 재료의 길에도 닿지 않아 쓰이지 않음)"}</title><line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}"/><circle cx="${b[0]}" cy="${b[1]}" r="0.3"/></g>`; }).join("");
  // 결합 가능 지점(사용자: "positioner, pickandplace가 있는곳은 결합시킬수 있는곳이잖아 거기도 하이라이트해서 … 뭐랑 결합시킬지 정하게") — 누르면 결합 창
  const jall = (D.equip || []).filter((e) => e.kind === "picker" || e.kind === "positioner"), Pq = map.L.parts, groups = [];
  jall.sort((a2, b2) => (a2.kind === "picker" ? 0 : 1) - (b2.kind === "picker" ? 0 : 1)).forEach((e) => {
    const q = Pq[e.i]; if (!q) return;
    const g2 = groups.find((g) => g.name === e.name && Math.hypot(Pq[g.rep.i].x - q.x, Pq[g.rep.i].z - q.z) < 3);
    if (g2) g2.all.push(e); else groups.push({ name: e.name, rep: e, all: [e] });
  });
  const jn = groups.map((g) => { const e = { ...g.rep }; const setOne = g.all.find((x) => D.cfg?.joins?.[x.key]?.with); if (setOne) e.key = setOne.key; const p = matXY(map, e.i); if (!p) return "";
    const j = D.cfg?.joins?.[e.key], set = j?.with && j.op !== "none", what = set ? j.with.split("|").slice(1).join("|") : "";
    return `<g class="mf-jn${set ? " set" : ""}${RR && !RR.stops?.some((st) => g.all.some((x) => x.i === st.part)) ? " dim" : ""}" data-mfjoin="${(g.all.find((x) => x.key === e.key) || e).i}"><title>${esc(e.name)} — 결합 가능 지점${set ? ` · ${MAT_OPKO[j.op]}: ${what}` : ""} · 누르면 무엇과 결합할지 정합니다</title>`
      + `<circle cx="${p[0]}" cy="${p[1]}" r="1.25"/><text x="${p[0]}" y="${p[1] + 1.95}">${set ? "+ " + esc(what.length > 22 ? what.slice(0, 21) + "…" : what) : "결합"}</text></g>`; }).join("");
  // Emitter 표시: 모든 Emitter를 크게(이름표 · 고른 것은 굵은 테) — 누르면 그 Emitter만 세부 조정
  // 한자리에 겹친 Emitter(원료·재작업이 같은 입구)는 **옆으로 벌려** 하나씩 따로 누르게 한다 — 예전엔 겹친 채 '누를 때마다 다음 것'이라
  // 둘이 같은 재료를 내면 눌러도 그대로로 보였고, 겹친 둘 사이만 돌아 선택 해제가 안 됐다(사용자: "다른 emitter눌러도 옮겨가거나 선택 해제가 안되잖아")
  const emAt = {}, emGroups = [];
  (D.emitters || []).forEach((e) => { const p = matXY(map, e.i); if (!p) return; const g = emGroups.find((q) => Math.hypot(q.c[0] - p[0], q.c[1] - p[1]) < 1.8); if (g) g.all.push([e, p]); else emGroups.push({ c: p, all: [[e, p]] }); });
  emGroups.forEach((g) => g.all.forEach(([e, p], k) => { emAt[e.key] = g.all.length > 1 ? { p: [g.c[0] + (k - (g.all.length - 1) / 2) * 2.7, g.c[1]], from: p, low: k % 2 === 1 } : { p }; }));
  const emk = (D.emitters || []).map((e) => { const a = emAt[e.key]; if (!a) return ""; const p = a.p;
    const f = s.focusEm === e.key, dim = s.focusEm && !f, col = D.materials.find((m) => matEmHas(m, e.i) && m.branch_of == null)?.color ?? 0;
    return `<g class="mf-emk c${col}${f ? " on" : ""}${dim ? " dim" : ""}" data-mfem="${esc(e.key)}"><title>${esc(e.name)} — ${esc(e.title)}\n누르면 이 Emitter만 세부 조정 · 다시 누르면 모든 흐름 보기</title>`
      + (a.from ? `<line class="lead" x1="${a.from[0]}" y1="${a.from[1]}" x2="${p[0]}" y2="${p[1]}"/>` : "")
      + `<circle class="ring" cx="${p[0]}" cy="${p[1]}" r="1.15"/><circle class="core" cx="${p[0]}" cy="${p[1]}" r="0.7"/>`
      + `<text class="nm" x="${p[0]}" y="${a.low ? p[1] + 2.05 : p[1] - 1.45}">${esc(e.name)}</text></g>`; }).join("");
  let ed = "";
  if (s.edit) {                                                // 직접 편집 중인 길: 굵은 점선 + 차례 번호(누르면 그 점을 고름)
    const ps = s.edit.parts.filter((i) => map.L.parts[i]);
    const q = ps.length ? matPts(map, ps) : [];
    const pts = ps.map((i) => matXY(map, i));
    if (q.length >= 2) ed += `<polyline class="mfe-line" points="${q.map((v) => v.join(",")).join(" ")}"/>${matArrows(q, 2.5)}`;
    ed += pts.map((p, n) => p ? `<g class="mfe-pt${n === s.edit.at ? " on" : ""}" data-mfpt="${n}"><circle cx="${p[0]}" cy="${p[1]}" r="0.62"/><text x="${p[0]}" y="${p[1] + 0.24}">${n + 1}</text></g>` : "").join("");
    ed = `<g class="mfe">${ed}</g>`;
  }
  svg.classList.toggle("mf-editing", !!s.edit);
  // 이름표는 빈자리에만(사용자: "버튼이 겹치면 좀 알아서 안겹치는 구성을") — 동그라미·Emitter 표시·다른 이름표와 겹치면 위아래로 비키고, 자리가 없으면 뺀다
  const obst = [...npos.filter(Boolean).map((p) => [p[0] - 0.75, p[1] - 0.75, p[0] + 0.75, p[1] + 0.75]), ...fixed.map((p) => [p[0] - 1.3, p[1] - 2.1, p[0] + 1.3, p[1] + 1.3])];
  const lab = "";                                              // 배치도에는 글을 쓰지 않는다(선 · 동그라미 · Emitter 이름만) — 이름은 왼쪽 목록에
  // 손잡이(고른 Emitter의 줄): ● 끌어 다른 설비에 놓기 = 바꾸기 · 사이 ＋ = 끼우기 · 끝 ＋ = 늘이기 · ● 우클릭 = 빼기
  let route = "";
  if (foc && s.item && !s.edit) {
    const items0 = D.materials.find((m) => matEmHas(m, foc.i) && m.branch_of == null)?.stages?.[0]?.items || [];
    const R = s.draw2 ? matManualRoute(D, foc, s.item, s.draw2.ids.map((i) => map.L.parts[i]?.key).filter(Boolean), map.L.parts)
      : matRoute(D, foc, s.item, D.cfg?.item_routes?.[foc.key]?.[s.item], items0, map.L.parts);
    s.route = R;
    const col = D.materials.find((m) => matEmHas(m, foc.i) && m.branch_of == null)?.color ?? 0;
    const q = matPts(map, R.ids), dots = R.ids.map((i) => matXY(map, i));
    if (q.length >= 2) {
      const pts = q.map((v) => v.join(",")).join(" "), L2 = dots.length - 1;
      route = `<g class="mf-route c${col}"><polyline class="hit" data-mfrline points="${pts}"><title>길을 잡고 끌어 다른 설비에 놓으면 거기서부터 그쪽으로 갑니다</title></polyline><polyline points="${pts}"/>${matArrows(q, 2.2)}`
        + dots.map((p, k) => p && k ? `<circle class="mfrp${k === L2 ? " end" : ""}${s.draw2 && k === s.draw2.at ? " cur" : ""}" data-mfrp="${k}" cx="${p[0]}" cy="${p[1]}" r="${k === L2 ? 0.5 : 0.3}"><title>${k === L2 ? "끌어서 설비에 놓으면 길을 잇습니다" : "끌어서 다른 설비로 · 우클릭 = 빼기"}</title></circle>` : "").join("") + `</g>`;
    }
    // 적재 · 출하 표시(사용자: "흐름도에서 어디서 적재가 되는지 여부랑 출하 되는 위치도 표기, 변경되게") — 고른 재료의 길에서: 창고마다 '적재'/'적재 안 함', 길의 끝에 '출하'. 누르면 바꾸는 메뉴(matBadgeMenu)
    s.badges = [];
    if (!s.draw2) R.stops.forEach((st) => {
      const kind = st.kind === "store" ? "store" : st.kind === "storeoff" ? "storeoff" : st.kind === "end" ? "ship" : st.kind === "stop" ? "stop" : null;
      const p = kind && !st.ghost && matXY(map, st.part); if (!p) return;
      const txt = { store: "📥 적재", storeoff: "적재 안 함", ship: "📤 출하", stop: "길이 여기서 끝" }[kind];
      s.badges.push({ kind, st });
      if (kind === "store" && !D.nodes.some((n) => n.part === st.part && n.dock != null && n.mats.length)) {      // 길에서 떨어진 창고(고른 것) — 길의 가장 가까운 점에서 창고까지 이어 보인다
        if (st.spur?.length > 1) {                               // 도크까지 실제 설비를 따라가는 길(턴테이블·컨베이어) + 도크 → 크레인
          const sp = matPts(map, st.spur), dk = sp[sp.length - 1];
          route += `<g class="mf-route c${col} mf-spur"><polyline points="${sp.map((v) => v.join(",")).join(" ")}"/>${matArrows(sp, 1.6)}`
            + st.spur.slice(1).map((i) => { const q2 = matXY(map, i); return q2 ? `<circle class="mfsp" cx="${q2[0]}" cy="${q2[1]}" r="0.3"><title>${esc(String(map.L.parts[i]?.tags?.[0]?.name || map.L.parts[i]?.prefab || "").split(" | ")[0])} — ${esc(st.name)}(으)로 가는 길</title></circle>` : ""; }).join("") + `</g>`
            + (dk ? `<line class="mf-store in" x1="${dk[0]}" y1="${dk[1]}" x2="${p[0]}" y2="${p[1]}"/>` : "");
        } else if (st.nopath) {                                  // 이어진 설비가 없다 — 곧은 점선은 '길이 아직 없음'
          let best = null; R.ids.forEach((i) => { const q2 = matXY(map, i); if (!q2) return; const d = Math.hypot(q2[0] - p[0], q2[1] - p[1]); if (!best || d < best[0]) best = [d, q2]; });
          if (best) route += `<line class="mf-store in far" x1="${best[1][0]}" y1="${best[1][1]}" x2="${p[0]}" y2="${p[1]}"/><text class="mf-nopath" x="${(best[1][0] + p[0]) / 2}" y="${(best[1][1] + p[1]) / 2 - 0.4}">이어진 길 없음</text>`;
        }
      }
      route += `<g class="mf-badge ${kind}" data-mfbadge="${s.badges.length - 1}"><title>${esc(st.name)} — ${esc(txt)} · 누르면 바꿉니다</title>`
        + `<circle cx="${p[0]}" cy="${p[1]}" r="0.95"/><text class="t" x="${p[0]}" y="${p[1] - 1.25}">${esc(txt)}</text><text class="n" x="${p[0]}" y="${p[1] + 1.75}">${esc(String(st.name).split(" | ")[0])}</text></g>`;
    });
    svg.classList.add("mf-routing"); svg.classList.toggle("mf-drawing", !!s.draw2);
  } else { svg.classList.remove("mf-routing", "mf-drawing"); s.route = null; }
  let hd = "";
  if (false) {
    D.materials.filter((m) => foc.mats.includes(m.id) && !m.hidden && (!s.sel || s.sel === m.id)).forEach((m) => {
      const ids = matFull(m), pts = ids.map((i) => matXY(map, i));
      pts.forEach((p, k) => { if (!p) return;
        hd += `<circle class="mfh" data-mfh="${esc(m.id)}:${k}" cx="${p[0]}" cy="${p[1]}" r="0.42"><title>끌어서 다른 설비에 놓기 · 우클릭 = 빼기</title></circle>`;
        const q = pts[k + 1];
        if (q) hd += `<g class="mfh-add" data-mfmid="${esc(m.id)}:${k + 1}"><title>끌어서 설비에 놓으면 사이에 끼웁니다</title><circle cx="${(p[0] + q[0]) / 2}" cy="${(p[1] + q[1]) / 2}" r="0.34"/><text x="${(p[0] + q[0]) / 2}" y="${(p[1] + q[1]) / 2 + 0.17}">+</text></g>`;
      });
      const last = pts[pts.length - 1];
      if (last) hd += `<g class="mfh-add end" data-mfmid="${esc(m.id)}:${pts.length}"><title>끌어서 설비에 놓으면 길을 늘입니다</title><circle cx="${last[0] + 0.9}" cy="${last[1] - 0.9}" r="0.34"/><text x="${last[0] + 0.9}" y="${last[1] - 0.73}">+</text></g>`;
    });
  }
  g.innerHTML = jn + lines.join("") + carried.join("") + links + route + nodes + lab + emk + ed + hd;      // 아이템 이름표는 고른 Emitter·재료일 때만(배치도를 덮지 않게)
  matPanel(map);
}

/* 배치도의 동그라미(집게·분류·창고)를 누르면 고르는 메뉴 */
function matNodeMenu(map, k, x, y) {
  const n = matState(map).data?.nodes[k]; if (!n) return;
  const by = Object.fromEntries(matState(map).data.materials.map((m) => [m.id, m]));
  const what = n.kind === "picker" && n.pick ? `'${matLabel(by[n.pick] || { name: "" })}' → '${matLabel(by[n.onto] || { name: "" })}'` : "";
  const items = [{ note: `${n.label} ${n.name}${what ? " · " + what : ""}` }];
  n.options.forEach((o) => items.push({ label: (o === n.op ? "● " : "○ ") + MAT_OPKO[o] + (o === n.auto ? " (기본)" : "") + (o === "move" ? " — 팔레트·상자에 싣기" : o === "combine" ? " — 두 부품을 합치기" : ""), run: () => { const c = matCfg(map); c.ops ||= {}; if (n.key) c.ops[n.key] = o; matSave(map, c); } }));
  if (n.kind === "picker" && n.op !== "none") {              // 무엇과 결합·싣는지 — 보여 주고, 여기서 바로 고른다(사용자: "결합부에서 어떤 재료랑 결합하는지도 정하거나, 보여주도록")
    const D = matState(map).data, jw = n.key ? D.cfg?.joins?.[n.key]?.with || "" : "";
    const cur = jw ? jw.split("|").slice(1).join("|") : n.pick ? matLabel(by[n.pick] || { name: "" }) : "";
    const verb = n.op === "move" ? "싣는 것" : "결합 상대";
    items.push({ note: `${verb}: ${cur || "정하지 않음"}${jw ? " (직접 정함)" : cur ? " (자동 — 길에서 만나는 것)" : ""}` });
    if (n.key) {
      const setWith = (w) => { const c = matCfg(map); c.joins ||= {}; if (w) c.joins[n.key] = { op: n.op, with: w }; else delete c.joins[n.key]; matSave(map, c); };
      const opts = matJoinOpts(D);
      opts.slice(0, 8).forEach(([v, t]) => items.push({ label: (v === jw ? "● " : "○ ") + t, run: () => setWith(v) }));
      if (opts.length > 8) items.push({ label: `다른 재료 고르기… (${opts.length - 8}개 더)`, run: () => matJoinPop(map, n.part, x, y) });
      if (jw) items.push({ label: "자동으로 (길에서 만나는 것)", run: () => setWith("") });
    }
  }
  const s9 = matState(map), k9 = s9.route?.ids?.indexOf(n.part) ?? -1;
  if (k9 >= 0 && !s9.edit) items.push({ label: "여기서 다른 쪽으로 잇기…", run: () => { s9.pickFrom = { k: k9 }; toast("이어질 설비(컨베이어)를 누르세요", false, 3000); matPaint(map); } });
  items.push({ label: "배치도에서 이 설비 고르기", run: () => map.select?.(n.part, true) });
  ctxMenu(x, y, items);
}

/* 선 긋기 · 동그라미 누르기 — LayoutMap의 끌기보다 먼저 받는다(캡처) */
function matBind(map) {
  const svg = map.svg; if (!svg || svg._mfBound) return; svg._mfBound = true;
  let ln = null;
  const toMap = (e) => { const r = svg.getBoundingClientRect(), vb = map.vb, s2 = Math.max(vb[2] / r.width, vb[3] / r.height); return [vb[0] + vb[2] / 2 + (e.clientX - r.left - r.width / 2) * s2, vb[1] + vb[3] / 2 + (e.clientY - r.top - r.height / 2) * s2]; };
  svg.addEventListener("pointerdown", (e) => {
    const s = matState(map); if (!s.on || !s.data || e.button !== 0 || !map.vb) return;
    if (s.edit) {                                              // 직접 편집: 번호 = 그 점 고르기 · 설비 = 잇기(끌면 두 설비를 잇는다)
      const pt2 = e.target.closest?.(".mfe-pt[data-mfpt]");
      if (pt2) { e.stopPropagation(); e.preventDefault(); s.edit.at = +pt2.dataset.mfpt; matPaint(map); return; }
      const pe = e.target.closest?.(".part[data-part]");
      if (!pe) return;                                         // 빈 곳은 배치도 옮기기 그대로
      e.stopPropagation(); e.preventDefault();
      const i = +pe.dataset.part, p = map.L.parts[i], a0 = map.xy(p.x, p.z);
      const el = document.createElementNS("http://www.w3.org/2000/svg", "line"); el.setAttribute("class", "mf-temp");
      el.setAttribute("x1", a0[0]); el.setAttribute("y1", a0[1]); el.setAttribute("x2", a0[0]); el.setAttribute("y2", a0[1]); svg.appendChild(el);
      ln = { i, el, edit: true }; try { svg.setPointerCapture(e.pointerId); } catch (x) { /* 없음 */ }
      return;
    }
    if (s.draw2) {                                             // 길 그리기: 누른 설비를 끝에 잇는다
      const pp = e.target.closest?.(".part[data-part]"); if (!pp) return;
      e.stopPropagation(); e.preventDefault();
      const j = +pp.dataset.part, d = s.draw2, k = d.ids.indexOf(j);
      if (k >= 0) d.at = k;                                    // 길 위의 설비 = 그 점부터 이어 쓰기
      else { d.ids.splice(d.at + 1, 0, j); d.at += 1; }        // 새 설비 = 고른 점 뒤에 끼우기
      matPaint(map); return;
    }
    if (s.pickFrom && s.route) {                              // [여기서 다른 쪽으로 잇기]: 누른 설비로
      const pp = e.target.closest?.(".part[data-part]"); if (!pp) return;
      e.stopPropagation(); e.preventDefault();
      const j = +pp.dataset.part, k = s.pickFrom.k; s.pickFrom = null;
      const ids = s.route.ids.slice(0, k + 1); if (ids.includes(j)) { matPaint(map); return; }
      ids.push(j);
      const m = s.data.materials.find((x) => !x.ship && x.parts.includes(j));
      if (m) { const full = matChain(s.data, m); ids.push(...full.slice(full.indexOf(j) + 1).filter((i) => !ids.includes(i))); }      // 놓은 설비의 줄을 끝까지(결합·싣기 뒤 줄까지)
      matSaveItemPath(map, ids); return;
    }
    const rp = !s.edit && !s.draw2 && s.route && e.target.closest?.("[data-mfrp], [data-mfrline]");
    if (rp) {
      e.stopPropagation(); e.preventDefault();
      const ids = s.route.ids; let k = rp.dataset.mfrp != null ? +rp.dataset.mfrp : 0;
      if (rp.dataset.mfrp == null) { const [mx, my] = toMap(e); let best = 1e9; ids.forEach((i, n) => { const p = matXY(map, i); if (!p) return; const d = Math.hypot(p[0] - mx, p[1] - my); if (d < best) { best = d; k = n; } }); }
      const p0 = matXY(map, ids[k]); if (!p0) return;
      const el = document.createElementNS("http://www.w3.org/2000/svg", "line"); el.setAttribute("class", "mf-temp");
      el.setAttribute("x1", p0[0]); el.setAttribute("y1", p0[1]); el.setAttribute("x2", p0[0]); el.setAttribute("y2", p0[1]); svg.appendChild(el);
      ln = { el, i: ids[k], rt: { k } }; try { svg.setPointerCapture(e.pointerId); } catch (x) { /* 없음 */ }
      return;
    }
    const hh = !s.edit && e.target.closest?.("[data-mfh], [data-mfmid]");
    if (hh) {
      e.stopPropagation(); e.preventDefault();
      const [id, k] = (hh.dataset.mfh || hh.dataset.mfmid).split(":"), c0 = hh.querySelector?.("circle") || hh;
      const x0 = +c0.getAttribute("cx"), y0 = +c0.getAttribute("cy");
      const el = document.createElementNS("http://www.w3.org/2000/svg", "line"); el.setAttribute("class", "mf-temp");
      el.setAttribute("x1", x0); el.setAttribute("y1", y0); el.setAttribute("x2", x0); el.setAttribute("y2", y0); svg.appendChild(el);
      ln = { el, i: -1, hd: { id, k: +k, mid: !!hh.dataset.mfmid } }; try { svg.setPointerCapture(e.pointerId); } catch (x) { /* 없음 */ }
      return;
    }
    const bq = !s.edit && !s.draw2 && e.target.closest?.("[data-mfbadge]");
    if (bq) { e.stopPropagation(); e.preventDefault(); matBadgeMenu(map, s.badges?.[+bq.dataset.mfbadge], e.clientX, e.clientY); return; }
    const jq = !s.edit && !s.draw2 && e.target.closest?.("[data-mfjoin]");
    if (jq) { e.stopPropagation(); e.preventDefault(); matJoinPop(map, +jq.dataset.mfjoin, e.clientX, e.clientY); return; }
    const ek = !s.edit && e.target.closest?.("[data-mfem]");
    if (ek && !s.draw2) {
      e.stopPropagation(); e.preventDefault();
      // Emitter들이 한자리에 겹쳐 있으면(원료·재작업·금속이 같은 입구) 맨 위 것만 눌려 다른 Emitter로 못 넘어갔다 — 사용자: "다른 emitter를 누르면 거기로 전환이 되어야"
      // 누른 자리 곁(표시 반지름 안)의 Emitter를 모두 모아, 지금 고른 것 다음 것으로 넘어간다(하나뿐이면 예전처럼 켜고 끄기)
      // 누른 그 Emitter로(겹친 것은 벌려 그리므로 하나씩 눌린다) · 고른 것을 다시 누르면 선택 해제(모든 흐름)
      const next = s.focusEm === ek.dataset.mfem ? null : ek.dataset.mfem;
      s.item = null; s.draw2 = null;
      s.focusEm = next; s.sel = null; s.itemsOpen = false; matPaint(map);
      if (s.focusEm && map === FVMAP) matCompare(map).catch(() => {});
      return;
    }
    const nd = e.target.closest?.(".mfn[data-mfn]");
    if (nd) {
      e.stopPropagation(); e.preventDefault();
      const n = s.data.nodes[+nd.dataset.mfn], k = s.route?.ids?.indexOf(n?.part ?? -1) ?? -1;
      if (k >= 0 && !s.draw2) {                                // 길 위의 동그라미: 끌면 거기서 길 다시 잇기, 그냥 누르면 메뉴
        const p0 = matXY(map, n.part);
        const el = document.createElementNS("http://www.w3.org/2000/svg", "line"); el.setAttribute("class", "mf-temp");
        el.setAttribute("x1", p0[0]); el.setAttribute("y1", p0[1]); el.setAttribute("x2", p0[0]); el.setAttribute("y2", p0[1]); svg.appendChild(el);
        ln = { el, i: n.part, rt: { k, menu: { nk: +nd.dataset.mfn, x: e.clientX, y: e.clientY } } }; try { svg.setPointerCapture(e.pointerId); } catch (x) { /* 없음 */ }
        return;
      }
      matNodeMenu(map, +nd.dataset.mfn, e.clientX, e.clientY); return;
    }
    const lk = s.draw && e.target.closest?.(".mfl[data-mfl]");
    if (lk) { e.stopPropagation(); e.preventDefault(); const l = s.data.links[+lk.dataset.mfl]; const c = matCfg(map); c.links = (c.links || []).filter((x) => !(x.a === l.a && x.b === l.b)); matSave(map, c); return; }
    if (s.pickShip != null) {                                // 출하 라인의 도착지 고르기
      const pp = e.target.closest?.(".part[data-part]"); if (!pp) return;
      e.stopPropagation(); e.preventDefault();
      const q = map.L.parts[+pp.dataset.part], c = matCfg(map), n = s.pickShip; s.pickShip = null;
      if (!q?.key || !c.ships?.[n]) return;
      c.ships[n].to = q.key; matSave(map, c); toast(`도착지: ${mvName ? mvName(q) : q.prefab}`, false, 2500); return;
    }
    const pt = s.draw && e.target.closest?.(".part[data-part]");
    if (!pt) return;
    e.stopPropagation(); e.preventDefault();
    const i = +pt.dataset.part, p = map.L.parts[i], a = map.xy(p.x, p.z);
    const el = document.createElementNS("http://www.w3.org/2000/svg", "line"); el.setAttribute("class", "mf-temp");
    el.setAttribute("x1", a[0]); el.setAttribute("y1", a[1]); el.setAttribute("x2", a[0]); el.setAttribute("y2", a[1]); svg.appendChild(el);
    ln = { i, el }; svg.setPointerCapture(e.pointerId);
  }, true);
  svg.addEventListener("contextmenu", (e) => {
    const sd = matState(map);
    if (sd.draw2) {                                            // 우클릭: 누른 설비가 길에 있으면 그 점만, 아니면 고른 점을 지운다
      e.preventDefault(); e.stopPropagation();
      const d = sd.draw2, pp = document.elementFromPoint(e.clientX, e.clientY)?.closest?.(".part[data-part]"), k = pp ? d.ids.indexOf(+pp.dataset.part) : -1;
      const x = k > 0 ? k : d.at; if (x > 0) { d.ids.splice(x, 1); d.at = Math.min(Math.max(0, d.at - (x <= d.at ? 1 : 0)), d.ids.length - 1); }
      matPaint(map); return;
    }
    const s0 = matState(map), rq = s0.on && s0.route && e.target.closest?.("[data-mfrp]");
    if (rq) { e.preventDefault(); e.stopPropagation(); const ids = s0.route.ids.slice(); ids.splice(+rq.dataset.mfrp, 1); matSaveItemPath(map, ids); return; }
    const s = matState(map), h = s.on && s.data && e.target.closest?.("[data-mfh]"); if (!h) return;
    e.preventDefault(); e.stopPropagation();
    const [id, k] = h.dataset.mfh.split(":"), m = s.data.materials.find((x) => x.id === id); if (!m) return;
    const ids = matFull(m); ids.splice(+k, 1); matSaveRoute(map, m, ids);
  }, true);
  svg.addEventListener("dblclick", (e) => {                    // 줄을 두 번 누르면 그 흐름을 직접 편집
    const s = matState(map); if (!s.on || !s.data || s.edit) return;
    const el = e.target.closest?.(".m[data-mfm]"); if (!el) return;
    e.stopPropagation(); e.preventDefault(); s.sel = el.dataset.mfm; matEditStart(map, el.dataset.mfm);
  }, true);
  let down = null;
  svg.addEventListener("pointerdown", (e) => { down = [e.clientX, e.clientY, e.target]; });
  svg.addEventListener("click", (e) => {                       // 선을 누르면(끌지 않고) 그 재료만 — 다시 누르면 전체
    const s = matState(map); if (!s.on || !s.data || s.draw || s.edit) return;
    if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
    const tg = (down && down[2]) || e.target;
    const el = tg.closest?.(".m[data-mfm], .mf-carry[data-mfm]"); if (!el) return;
    const id = el.dataset.mfm; s.sel = s.sel === id ? null : id; matPaint(map);
    $(".fs-row.on", map === SCMAP ? $("#scMfPanel") : $("#mvFlowBar"))?.scrollIntoView({ block: "nearest" });
  });
  svg.addEventListener("pointermove", (e) => {
    if (!ln) return; e.stopPropagation(); svg.classList.add("mf-dragging");        // 끄는 동안 흐름 그림은 누름을 받지 않게(놓는 자리의 설비를 찾도록)
    const [x, y] = toMap(e); ln.el.setAttribute("x2", x); ln.el.setAttribute("y2", y);
    $$(".part.mf-hover", svg).forEach((x2) => x2.classList.remove("mf-hover"));
    const t = document.elementFromPoint(e.clientX, e.clientY)?.closest?.(".part[data-part]"); if (t && svg.contains(t) && +t.dataset.part !== ln.i) t.classList.add("mf-hover");
  }, true);
  svg.addEventListener("pointerup", (e) => {
    if (!ln) return; e.stopPropagation();
    const w = ln; ln = null; w.el.remove(); $$(".part.mf-hover", svg).forEach((x) => x.classList.remove("mf-hover"));
    const t = document.elementFromPoint(e.clientX, e.clientY)?.closest?.(".part[data-part]");
    const j = t && svg.contains(t) ? +t.dataset.part : null;
    svg.classList.remove("mf-dragging");
    if (w.rt) {
      if (w.rt.menu && (j == null || j === w.i) && Math.hypot(e.clientX - w.rt.menu.x, e.clientY - w.rt.menu.y) < 6) { matNodeMenu(map, w.rt.menu.nk, e.clientX, e.clientY); return; }
      if (j == null) return;
      const s = matState(map), ids = s.route.ids.slice(0, w.rt.k + 1);
      const jj = ids.indexOf(j);
      if (jj >= 0) {                                         // 이미 지나가는 설비: 뒤쪽이면 그 사이를 건너뛰고, 앞쪽(지나온 곳)이면 그 설비에서 다시 잇기를 고르게
        if (jj > w.rt.k) { matSaveItemPath(map, [...ids, ...s.route.ids.slice(jj)]); return; }
        s.pickFrom = { k: jj }; toast("이어질 설비를 누르세요", false, 2500); matPaint(map); return;
      }
      ids.push(j);
      const m = s.data.materials.find((x) => !x.ship && x.parts.includes(j));          // 놓은 설비의 원래 길을 이어서
      if (m) { const full = matChain(s.data, m); ids.push(...full.slice(full.indexOf(j) + 1).filter((i) => !ids.includes(i))); }      // 놓은 설비의 줄을 끝까지(결합·싣기 뒤 줄까지)
      matSaveItemPath(map, ids); return;
    }
    if (w.hd) {
      if (j == null) return;
      const s = matState(map), m = s.data.materials.find((x) => x.id === w.hd.id); if (!m) return;
      const ids = matFull(m);
      if (w.hd.mid) { if (ids.includes(j)) return; ids.splice(w.hd.k, 0, j); }
      else { if (ids[w.hd.k] === j) return; const dup = ids.indexOf(j); ids[w.hd.k] = j; if (dup >= 0 && dup !== w.hd.k) ids.splice(dup, 1); }
      matSaveRoute(map, m, ids); return;
    }
    if (w.edit) {
      const s = matState(map);
      if (j == null || j === w.i) matEditAdd(map, w.i);
      else { matEditAdd(map, w.i); matEditAdd(map, j, s.edit.parts.indexOf(w.i)); }
      matPaint(map); return;
    }
    if (j == null || j === w.i) { map.select?.(w.i, false); return; }
    const P = map.L.parts, a = P[w.i], b = P[j];
    if (!a.key || !b.key) { toast("장면 파일에서 찾을 수 없는 설비입니다", true, 4000); return; }
    const c = matCfg(map); c.links = (c.links || []).filter((x) => x.a !== a.key); c.links.push({ a: a.key, b: b.key });
    matSave(map, c);
    toast(`선을 그었습니다: ${mvName ? mvName(a) : a.prefab} → ${mvName ? mvName(b) : b.prefab}`, false, 2500);
  }, true);
}

/* 적용 띠 — 판 맨 위에 늘 보이는 큰 단추(사용자: "흐름 바꿨으면 적용할수 있게 하는 버튼이 있어야 할거 아니냐" — 예전엔 고친 직후 잠깐 뜨는 작은 글과
   접힌 '래더와 다른 곳' 안에만 있었다). 흐름도를 고쳤거나(s.sync) 지금 래더와 다르면(s.compare) 뜬다. 누르면 앱이 분류 조건을 먼저 넣고, 그래도 다르면 AI가 단계를 다시 짠다. */
function matApplyBarHTML(map) {
  if (map !== FVMAP) return "";
  const s = matState(map), q = s.sync, n = (s.compare || []).filter((c) => !c.ok).length + (s.sortAsk?.length || 0);
  if (q?.running) return `<div class="mf-applybar run"><b>흐름을 공정에 적용하는 중…</b></div>`;
  if (!q && !n) return "";
  const why = q?.why ? esc(q.why) : q ? (q.auto ? `흐름을 바꿨습니다 — 잠시 뒤 자동으로 적용됩니다` : `흐름을 바꿨습니다 — 공정은 아직 예전 그대로입니다`) : `흐름도가 지금 공정과 다릅니다 — ${n}곳`;
  return `<div class="mf-applybar"><span>${why}</span><button class="btn primary" data-mfapplynow title="이 흐름대로 공정(래더)을 바꿉니다 — 분류 조건은 앱이 바로 넣고, 길·가공·결합이 바뀌었으면 AI가 단계를 다시 짜고 돌려서 확인합니다">✔ 이 흐름을 공정에 적용</button>`
    + (q ? `<button class="sp-mini" data-mfsyncx title="이번에 고친 것은 공정에 넣지 않습니다(흐름도는 그대로 남습니다)">적용 안 함</button>` : "") + `</div>`;
}
/* 목록 판(재료마다 한 줄· 고른 재료의 집게·분류·창고 · 그은 선) — QA는 배치도 왼쪽 사이드바(#mvFlowBar), 래더 만들기 창은 배치도 위에 떠 있는 판 */
function matPanelHTML(map, head = "") {
  const s = matState(map), D = s.data;
  const tools = `<div class="mf-tools"><button class="sp-mini primary" data-mfnew title="재료를 정하고 배치도에서 설비를 차례로 누르거나 끌어 흐름을 처음부터 직접 그립니다">＋ 새 흐름 그리기</button><button class="sp-mini${s.draw ? " on" : ""}" data-mfdraw title="자동으로 잡은 길을 한 곳만 돌립니다 — 켜고 설비에서 설비로 끌면 재료가 거기서 그쪽으로 갑니다 · 그은 선을 누르면 지웁니다">↪ 길 돌리기</button>`
    + `<button class="sp-mini" data-mfapply title="이 재료 흐름(그은 선·결합·분류·적재)대로 AI가 설계·래더를 고칩니다">이 흐름대로 래더 맞추기</button></div>`
    + matApplyBarHTML(map);
  if (!D) return head + tools + `<div class="mf-hint">${s.on ? "재료 흐름을 읽는 중…" : ""}</div>`;
  if (s.edit) return head + matEditHTML(map);
  const by = Object.fromEntries(D.materials.map((m) => [m.id, m]));
  const P = map.L?.parts || [], pn = (i) => esc(((P[i]?.tags?.[0]?.name || P[i]?.prefab || "?").split(" | ")[0]));
  /* 나무 목록(사용자: "emitter많으면 계속 쳐 내리고 올리고를 반복하란거냐"): Emitter마다 한 줄 — 누른 Emitter만 펼쳐 그 재료 흐름 · 세부 조정이 보인다(하나만 펼침).
     체크 = 배치도에 그림(여러 개). 재료 고르기 체크 목록은 [바꾸기]를 눌렀을 때만. 출하 라인 · 그은 선도 접힌 한 줄. */
  const offS = matOff(map);
  const nodeRow = ([n, k]) => `<div class="mf-node"><span class="mfk ${n.kind}">${n.label}</span><b title="${esc(n.name)}">${esc(n.name)}</b><span class="mf-ops">`
    + n.options.map((o) => `<button class="${o === n.op ? "on" : ""}" data-mfop="${k}:${o}" title="${o === n.auto ? "기본" : ""}">${MAT_OPKO[o]}</button>`).join("") + `</span></div>`;
  const fe0 = (D.emitters || []).find((e) => e.key === s.focusEm);
  const items0 = fe0 ? (D.materials.find((m) => matEmHas(m, fe0.i) && m.branch_of == null)?.stages?.[0]?.items || []) : [];
  if (fe0 && !items0.includes(s.item)) s.item = items0[0];
  const col0 = matColor(s.item);
  const nameOf = (m) => fe0 && m.stages?.length ? matPick(m.stages[m.stages.length - 1].items, col0) : (m.short || m.name);
  const matRow = (m) => {
    const on = s.sel === m.id, story = (m.story || []).join(" → ");
    let body = "";
    if (on) {
      const ns = D.nodes.map((n, k) => [n, k]).filter(([n]) => n.mats.some((t) => t.mat === m.id));
      body = `<div class="mf-open">`
        + `<div class="mf-line"><button class="sp-mini primary" data-mfedit="${esc(m.id)}" title="이 흐름의 길을 배치도에서 직접 고칩니다(설비를 누르거나 끌어 잇기 · 점 빼기 · 순서 바꾸기) — 배치도에서 줄을 두 번 눌러도 됩니다">✎ 직접 편집</button>`
        + (m.manual && m.custom == null ? `<button class="sp-mini" data-mfauto="${esc(m.id)}" title="직접 그린 길을 지우고 자동으로 잡은 길로">자동으로</button>` : "")
        + (m.custom != null ? `<button class="sp-mini" data-mfcdel="${m.custom}" title="이 흐름을 지웁니다">지우기</button>` : `<button class="sp-mini" data-mfhide="${esc(m.id)}" title="${m.hidden ? "다시 그립니다" : "배치도에 그리지 않습니다(자동으로 잡은 줄이 틀렸을 때)"}">${m.hidden ? "보이기" : "숨기기"}</button>`) + `</div>`
        + `${ns.map(nodeRow).join("")}</div>`;
    }
    return `<button class="mf-mrow mc${m.color}${on ? " on" : ""}" data-mfsel="${esc(m.id)}" title="${esc(m.dest ? "→ " + m.dest : "")}"><i></i><span>${m.manual ? "✎ " : ""}${esc(nameOf(m))}${m.hidden ? " (숨김)" : ""}</span></button>${body}`;      // Emitter 줄에 원재료가 있으니 여기는 '무엇이 되어 · 어디로'
  };
  /* 배치도에서 누른 Emitter 하나만(사용자: "배치도에서 emitter위치를 강조하고 유저가 거기를 누르면 거기만 상세 조정하게") */
  const emRows = (D.emitters || []).filter((e) => e.key === s.focusEm).map((e) => {
    const vis = !offS.has(e.key), open = s.focusEm === e.key, mats = D.materials.filter((m) => e.mats.includes(m.id));
    let inner = "";
    if (open) {
      const v = e.values || {}, cur = new Set([...(e.parts || []), ...(e.bases || [])]);
      const chip = (n, kind) => `<label class="mf-item${cur.has(n) ? " on" : ""}"><input type="checkbox" data-mfitem="${kind}" value="${esc(n)}" ${cur.has(n) ? "checked" : ""}>${esc(matItemLabel(n, kind === "bases"))}</label>`;
      const num = (f, lab, step, hint) => `<label class="mf-num" title="${hint}">${lab}<input type="number" data-mfemval="${f}" value="${esc(v[f] ?? "")}" min="0" step="${step}"></label>`;
      const bool = (f, lab) => `<label class="mf-item"><input type="checkbox" data-mfemval="${f}" ${String(v[f]).toLowerCase() === "true" ? "checked" : ""}>${lab}</label>`;
      /* 사용자: "uiux 좀 더 가독성 있고 직관적으로" — 세 묶음(내보내기 설정 · 이 재료의 길 · 래더와 비교)으로 나누고 묶음마다 제목 */
      inner = `<div class="mf-em-body"><div class="mf-sec"><div class="mf-sec-h">내보내기 설정 <span>Factory IO의 이 Emitter</span></div>`
        + `<div class="mf-line"><button class="sp-mini${s.itemsOpen ? " on" : ""}" data-mfitemsopen title="이 Emitter가 내보내는 부품·받침을 고릅니다">재료 바꾸기</button><button class="sp-mini" data-mfemgo="${e.i}" title="배치도에서 이 Emitter로">위치</button><button class="sp-mini" data-mfemapply="${esc(e.key)}" title="재료·간격·개수·무작위를 장면 파일의 이 Emitter에 넣고(백업) Factory IO를 다시 엽니다">장면에 넣기</button></div>`
        + (s.itemsOpen ? `<div class="mf-itembox"><div class="mf-items">${(D.part_names || []).map((n) => chip(n, "parts")).join("")}</div><div class="mf-items mf-bases">${(D.base_names || []).map((n) => chip(n, "bases")).join("")}</div></div>` : "")
        + (e.planned ? `<div class="mf-planned">흐름도에서만 바꿈 · 장면은 ${esc((e.scene.parts.length ? e.scene.parts : e.scene.bases).map(matItemKo).join("·") || "없음")} <button class="sp-mini" data-mfemreset="${esc(e.key)}">되돌리기</button></div>` : "")
        + ((D.cfg?.locked || []).includes(e.key) ? `<div class="mf-locked">🔒 간격을 직접 정함 — 앱의 자동 속도 맞추기·AI가 바꾸지 않습니다 <button class="sp-mini" data-mfunlock="${esc(e.key)}" title="잠금을 풀면 병목에 맞춰 앱이 다시 맞출 수 있습니다">잠금 풀기</button></div>` : "")
        + `<div class="mf-grid"><span>간격</span><span class="mf-range">${num("MinTimeToEmit", "", "0.5", "다음 것을 내보내기까지 최소 시간(초, Factory IO 장면 시간)")}<em>~</em>${num("MaxTimeToEmit", "", "0.5", "최대 시간(초) — 최소와 같으면 일정한 간격")}<em>초</em></span>`
        + `<span>개수</span><span class="mf-range">${num("UpTo", "", "1", "총 개수 — 0 = 계속")}<em>${+v.UpTo ? "개까지" : "0 = 계속"}</em></span>`
        + `<span>무작위</span><span class="mf-range">${bool("RandomPartPosition", "자리")}${bool("RandomPartOrientation", "방향")}</span></div>`
        + (s.reopen ? `<div class="mf-planned">장면 파일에 넣었습니다 · Factory IO에는 아직 <button class="sp-mini primary" data-mfreopen title="Factory IO를 닫고 이 장면을 다시 열어 바뀐 값을 쓰게 합니다(Factory IO에서 저장 안 한 것은 사라짐)">Factory IO 다시 열기</button></div>` : "")
        + `</div>${matStopsHTML(D, e, s)}</div>`;
    }
    return `<div class="mf-em open"><div class="mf-em-head"><span class="mf-em-dot">◉</span><div><b>${esc(e.name)}</b></div><button class="fs-fold" data-mfemfocus="${esc(e.key)}" title="닫기 — 모든 흐름 보기">✕</button></div>${matItemRow(D, e, s, items0)}${inner}</div>`;
  }).join("");
  const hint = s.focusEm ? "" : `<div class="mf-pickhint" title="배치도의 Emitter를 누르면 그 Emitter만 조정합니다">◉ Emitter를 누르세요</div>`;
  // 출하 라인 · 그은 선: 접힌 한 줄
  const cfg = D.cfg || {}, stores = (D.places || []).filter((x) => x.kind === "store");
  const opt = (sel, list, none) => (none ? `<option value="">${none}</option>` : "") + list.map((x) => `<option value="${esc(x.key)}"${x.key === sel ? " selected" : ""}>${esc(x.name)}${x.kind === "remover" ? " (Remover)" : x.kind === "store" ? " (창고)" : ""}</option>`).join("");
  const shOpen = s.openGrp === "ship", lkOpen = s.openGrp === "link";
  const ships = shOpen ? (cfg.ships || []).map((sh, n) => {
    const m = by["ship" + n], toP = P.find((q) => q.key === sh.to), listed = (D.places || []).some((x) => x.key === sh.to);
    const dests = [...(D.places || []).filter((x) => x.key !== sh.from), ...(toP && !listed ? [{ key: sh.to, name: pn(toP.i) + " (컨베이어)" }] : [])];
    return `<div class="mf-ship${s.pickShip === n ? " picking" : ""}"><div class="mf-shiprow"><i class="dot mc${m?.color ?? 0}"></i>`
      + `<select data-mfshipfrom="${n}" title="출하가 시작되는 창고">${opt(sh.from, stores)}</select><span>→</span>`
      + `<select data-mfshipto="${n}" title="도착지 — 다른 창고·Remover, 또는 [고르기]로 배치도의 컨베이어">${opt(sh.to, dests, "도착지 정하지 않음")}</select>`
      + `<button class="sp-mini${s.pickShip === n ? " on" : ""}" data-mfshippick="${n}" title="배치도에서 도착지(컨베이어·창고·Remover)를 누릅니다">${s.pickShip === n ? "누르세요" : "고르기"}</button><button class="sp-mini" data-mfshipdel="${n}" title="이 출하 라인 지우기">✕</button></div>`
      + (m ? `<div class="mf-hint" title="${esc(m.parts.map(pn).join(" → "))}">${m.stop && !m.stop.startsWith("도착") ? esc(m.stop.split(" — ")[0]) : ""}</div>` : "") + `</div>`;
  }).join("") : "";
  const shipBox = `<div class="mf-grp${shOpen ? " open" : ""}"><div class="mf-em-row"><button class="mf-em-pick" data-mfgrp="ship"><em>${shOpen ? "▾" : "▸"}</em><b>출하 라인</b><span>${(cfg.ships || []).length ? (cfg.ships || []).length + "개" : "창고 → 도착지"}</span></button>`
    + `<button class="sp-mini" data-mfshipadd ${stores.length ? "" : "disabled"} title="${stores.length ? "창고(스태커)에서 시작해 컨베이어를 거쳐 도착지까지 가는 출하 길을 더합니다 — 경유 컨베이어는 [✏ 선 긋기]로 잇습니다" : "이 장면에는 창고(스태커 크레인)가 없습니다"}">＋</button></div>${ships}</div>`;
  const links = D.links.length ? `<div class="mf-grp${lkOpen ? " open" : ""}"><div class="mf-em-row"><button class="mf-em-pick" data-mfgrp="link"><em>${lkOpen ? "▾" : "▸"}</em><b>그은 선</b><span>${D.links.length}개</span></button></div>`
    + (lkOpen ? D.links.map((l, k) => `<span class="mf-link${l.used ? "" : " unused"}">${pn(l.ai)} → ${pn(l.bi)}<button data-mfdel="${k}" title="이 선 지우기">✕</button></span>`).join("") : "") + `</div>` : "";
  const cust = D.materials.filter((m) => m.custom != null && !(m.emitters || []).length);
  const custBox = cust.length ? `<div class="mf-grp open"><div class="mf-em-row"><b class="mf-grp-t">직접 그린 흐름</b></div><div class="mf-mats">${cust.map(matRow).join("")}</div></div>` : "";
  return head + tools + `<div class="fs-list mf-tree">${hint}${emRows}${custBox}${s.focusEm ? "" : shipBox + links}</div>`;
}
/* 고른 재료의 길: 시작 → (분류: 곧게/갈래) → 가공 → 결합/실림 → 적재 → 끝 — 한 줄씩, 누르면 배치도가 그 설비로 */
const MAT_OPTS = { machine: ["base", "lid"], picker: ["combine", "move", "none"], store: ["store", "pass"] };
const MAT_STOP = { picker: "집게", storeoff: "창고",  start: "◉", machine: "가공", sort: "분류", join: "결합", combine: "결합", load: "실림", store: "적재", end: "끝", stop: "멈춤" };
function matStopsHTML(D, e, s) {
  const R = s.route || matRoute(D, e, s.item, D.cfg?.item_routes?.[e.key]?.[s.item], [], []);
  const PP = (FVMAP.mf === s ? FVMAP : SCMAP).L?.parts || [], pn2 = (i) => esc(((PP[i]?.tags?.[0]?.name || PP[i]?.prefab || "?").split(" | ")[0]));
  const bar = s.draw2
    ? `<div class="mf-drawbar"><b>길 고치는 중</b><span>설비를 누르면 고른 점 뒤에 이어집니다 · 길 위의 설비(또는 아래 번호)를 누르면 그 점부터 · ✕/우클릭 = 그 점만 지우기</span>`
      + `<div class="mf-d2list">${s.draw2.ids.map((i, k) => `<span class="mf-d2pt${k === s.draw2.at ? " on" : ""}" data-mfd2pt="${k}"><em>${k + 1}</em>${pn2(i)}${k ? `<button data-mfd2x="${k}" title="이 점만 지우기">✕</button>` : ""}</span>`).join("")}</div>`
      + `<div><button class="sp-mini" data-mfd2new title="Emitter만 남기고 처음부터">처음부터</button><span class="grow"></span><button class="sp-mini" data-mfd2cancel>취소</button><button class="sp-mini primary" data-mfd2done ${s.draw2.ids.length > 1 ? "" : "disabled"}>완료</button></div></div>`
    : `<div class="mf-line"><button class="sp-mini" data-mfd2start title="지금 길을 불러와 고칩니다 — 배치도에서 설비를 누르면 이어지고, 점을 골라 그 점부터 이어 쓰거나 지울 수 있습니다">✏ 길 고치기</button>${R.manual ? `<button class="sp-mini" data-mfitemauto title="그린 길을 지우고 앱이 잡은 길로">자동 길로</button>` : ""}</div>`;
  /* 래더와 비교 — 길 아래 따로, 접어 둠(다르면 머리에 수만) */
  const diff = (s.compare || []).filter((c) => !c.ok);
  const cmp = (s.compare || []).length || s.sortAsk || s.sortBad
    ? `<details class="mf-sec mf-cmp${diff.length ? " bad" : ""}"${s.cmpOpen ? " open" : ""} data-mfcmp><summary class="mf-sec-h">${diff.length ? `⚠ 래더와 다른 곳 <b>${diff.length}</b>` : "✓ 래더와 같음"}<span>흐름도 ↔ 지금 래더의 분류</span></summary>`
      + diff.map((c) => `<div class="mf-cmprow"><b>${esc(c.name)}</b><span><i>흐름도</i>${esc([...new Set(c.br)].length ? "갈래로: " + [...new Set(c.br)].join(", ") : "모두 곧게")}</span><span title="${esc(c.lad)}"><i>래더</i>${esc(String(c.lad).split(" — ")[0])}</span></div>`).join("")
      + (s.sortAsk ? `<div class="mf-planned">분류기 ${s.sortAsk.length}개는 지금 래더가 쓰지 않아 앱이 바로 못 넣었습니다 <button class="sp-mini primary" data-mfsortai>AI에게 맡기기</button></div>` : "")
      + (s.sortBad ? `<div class="mf-planned">${esc(s.sortBad.join(" / "))}</div>` : "")
      + `<div class="mf-line"><button class="sp-mini${diff.length ? " primary" : ""}" data-mffitlad title="래더는 그대로 두고, 흐름도의 분류(재료마다 곧게/갈래)를 지금 돌아가는 래더의 조건대로 맞춥니다 — 손으로 그린 길은 지웁니다">흐름도를 지금 래더에 맞추기</button>`
      + `</div><div class="mf-line"><label class="mf-jw" title="켜 두면 흐름도(분류 · 길 · 가공 · 결합 · 재료)를 고칠 때마다 앱이 공정을 그 흐름에 맞춥니다 — 분류 조건은 앱이 바로, 길이 바뀌면 AI가 단계를 다시 짜고 돌려서 확인합니다"><input type="checkbox" data-mfautosync${matAutoSync() ? " checked" : ""}> 흐름도를 고치면 공정을 자동으로 맞추기</label></div>`
      + `<div class="mf-line"><button class="sp-mini" data-mfapplysort title="재료마다 분류기의 곧게/갈래 → 비전 센서 값 조건(흐름도를 바꾸면 자동으로도 맞춥니다)">분류만 다시 맞추기</button>${diff.length ? `<button class="sp-mini" data-mfapply title="반대로 — 래더를 흐름도대로 AI가 고칩니다">이 흐름대로 래더 맞추기</button>` : ""}</div></details>`
    : "";
  return `<div class="mf-sec"><div class="mf-sec-h">이 재료의 길 <span>위에서 아래로 · 누르면 배치도가 그 설비로</span></div>` + bar + `<div class="mf-stops">` + R.stops.map((st) => {
    let tail = "";
    if (st.kind === "sort") tail = st.can ? `<span class="mf-ops"><button class="${st.ch === "main" ? "on" : ""}" data-mfsortch="${esc(st.key)}:main">곧게</button><button class="${st.ch === "branch" ? "on" : ""}" data-mfsortch="${esc(st.key)}:branch" title="${esc(st.dest ? "→ " + st.dest : "")}">갈래</button></span>` : "";
    else if (st.what) tail = `<span class="mf-what">${esc(st.what)}</span>`;
    if (st.kind === "store" || st.kind === "storeoff") {          // 어느 창고에 적재할지 — 이 재료만(창고가 여럿이면 고른다)
      const cur = !st.picked ? "" : st.kind === "store" ? st.key : "none";
      tail = `<select class="mf-storesel" data-mfstore title="이 재료를 어느 창고(스태커 크레인)에 적재할지 — 고르면 앱이 설계의 창고 분류 규칙(RFID·비전으로 크레인을 나누는 곳)을 바로 바꾸고 래더를 다시 만듭니다([되돌리기] 가능)">`
        + `<option value=""${cur === "" ? " selected" : ""}>${R.whText ? "래더의 분류 기준대로" : "자동(길이 지나가는 창고)"}${cur === "" && !st.ghost && !st.split ? " — " + esc(st.kind === "store" ? st.name : "적재 안 함") : ""}</option>`
        + (R.stores || []).map((p) => `<option value="${esc(p.key)}"${p.key === cur ? " selected" : ""}>${esc(p.name)}에 적재</option>`).join("")
        + `<option value="none"${cur === "none" ? " selected" : ""}>적재하지 않음</option></select>`
        + (st.via?.length > 1 ? `<span class="mf-stvia" title="배치에서 맞닿은 설비를 따라 찾은 길입니다 — [이 흐름을 공정에 적용]을 누르면 AI가 이 설비들의 단계(턴테이블 돌리기 · 도크 · 크레인)를 래더에 넣고 돌려서 확인합니다">가는 길: ${st.via.map(esc).join(" → ")}</span>`
          : "") + (st.split ? `<span class="mf-stvia" title="설계의 창고 분류 지점이 이 기준으로 크레인을 나눕니다 — 재료와 상관없는 기준이면 어느 창고로 갈지는 팔레트마다 다릅니다">래더가 나누는 기준: ${esc(st.split)}</span>` : R.whText && !st.ghost ? `<span class="mf-stvia" title="설계의 창고 분류 지점(설비 설정 → 분류 → 여러 곳으로 나누기에서도 고칩니다)">창고 분류 기준: ${esc(R.whText)}</span>` : "") + (st.via?.length > 1 ? ""
          : st.nopath ? `<span class="mf-stvia bad">이 창고의 도크까지 이어진 컨베이어·턴테이블을 찾지 못했습니다 — 설비를 놓거나 [길 고치기]로 이어 주세요</span>` : "");
    } else if (st.opts && st.key) tail = `<span class="mf-ops">${st.opts.map((o) => `<button class="${o === st.op ? "on" : ""}" data-mfopk="${esc(st.key)}:${o}">${MAT_OPKO[o]}</button>`).join("")}</span>` + tail;
    if (st.key && ["combine", "join", "load", "picker"].includes(st.kind)) {        // 무엇과 결합·싣기 하는지 — 화면의 Emitter가 내는 재료에서 고른다
      const jw = D.cfg?.joins?.[st.key]?.with || "";
      tail += `<label class="mf-jw">무엇과 <select data-mfjwith="${esc(st.key)}"><option value="">자동(길에서 만나는 것)</option>${matJoinOpts(D).map(([v, t2]) => `<option value="${esc(v)}"${v === jw ? " selected" : ""}>${esc(t2)}</option>`).join("")}</select></label>`;
    }
    if (st.kind === "sort" && R.manual) tail = `<span class="mf-what" title="그린 길이 이 분류기에서 ${st.ch === "branch" ? "꺾입니다" : "곧게 지나갑니다"} — 래더의 분류 조건이 이대로 맞춰집니다">${st.ch === "branch" ? "갈래로 (그린 길)" : "곧게 (그린 길)"}</span>`;
    // 설비 자리 = 같은 종류의 다른 설비로 바꾸는 칸(사용자: "저기 할당된 위치를 바꿀수 있게") — 바꾸면 길이 그 설비를 지나도록 다시 이어진다
    const alts = matAlts(D, st);
    const nm = st.kind !== "start" && alts.length > 1
      ? `<select class="mf-via" data-mfvia="${st.part}" title="다른 ${MAT_STOP[st.kind]} 설비로 바꾸기">${alts.map((a) => `<option value="${a.i}"${a.i === st.part ? " selected" : ""}>${esc(a.name)}</option>`).join("")}</select>`
      : `<b>${esc(st.name)}</b>`;
    return `<div class="mf-stop ${st.kind}" data-mfgo="${st.part}"><span class="mfk ${st.kind}">${MAT_STOP[st.kind]}</span><div class="mf-stop-b">${nm}${tail ? `<div class="mf-stop-t">${tail}</div>` : ""}</div></div>`;
  }).join("") + `</div></div>` + cmp;
}
document.addEventListener("toggle", (e) => { const d = e.target; if (d?.matches?.("details[data-mfcmp]")) { const m = matMapOf(d); matState(m).cmpOpen = d.open; } }, true);

/* 같은 종류의 설비들(가공기끼리 · 집게끼리 · 창고끼리 · 끝(Remover·창고)끼리 · 분류기끼리) */
function matAlts(D, st) {
  const kinds = { machine: ["machine"], join: ["picker"], combine: ["picker"], load: ["picker"], store: ["store"], sort: ["sorter"] }[st.kind];
  let out = kinds ? (D.equip || D.nodes.map((n) => ({ i: n.part, name: n.name, kind: n.kind }))).filter((n) => kinds.includes(n.kind)).map((n) => ({ i: n.i ?? n.part, name: n.name })) : [];      // 장면의 같은 종류 설비 모두
  if (st.kind === "end" || st.kind === "stop") out = (D.places || []).map((p) => ({ i: p.i, name: p.name + (p.kind === "store" ? " (창고)" : "") }));
  if (!out.some((a) => a.i === st.part)) out.unshift({ i: st.part, name: st.name });
  return out.filter((a, k) => out.findIndex((b) => b.i === a.i) === k);
}
/* 재료 줄 하나를 끝까지(결합·싣기로 넘어가는 줄까지) 이은 설비 차례 — 시작 = 그 줄의 Emitter 또는 갈라진 분류기 */
function matChain(D, m) {
  const by = Object.fromEntries(D.materials.map((x) => [x.id, x]));
  const out = m.branch_of != null ? [m.branch_of] : m.emitter != null ? [m.emitter] : [];
  let cur = m, idx = 0, g = 0;
  while (cur && g++ < 10) {
    const end = cur.cut != null ? cur.cut : cur.parts.length - 1;
    out.push(...cur.parts.slice(idx, end + 1));
    if (cur.merge) { const f = cur.merge.from; cur = by[cur.merge.into]; idx = f; continue; }
    if (cur.end != null) out.push(cur.end);
    break;
  }
  return out.filter((v, k) => out.indexOf(v) === k);
}
/* 길을 설비 X를 지나도록 바꾼다: X가 있는 줄들 가운데 지금 길과 X 앞에서 만나는 줄을 골라, 만나는 점까지는 지금 길 · 그 뒤는 그 줄을 따라 */
function matVia(map, X, old) {
  const s = matState(map), D = s.data, ids = s.route?.ids || [];
  if (!ids.length) return;
  const k0 = ids.indexOf(X);
  if (k0 >= 0) return;                                        // 이미 지나간다
  let best = null;
  D.materials.filter((m) => !m.ship && !m.hidden).forEach((m) => {
    const full = matChain(D, m), xi = full.indexOf(X);
    if (xi < 0) return;
    for (let a = ids.length - 1; a >= 0; a--) {
      const fi = full.indexOf(ids[a]);
      if (fi >= 0 && fi < xi) { if (!best || a > best.a) best = { a, path: [...ids.slice(0, a + 1), ...full.slice(fi + 1)] }; break; }
    }
  });
  if (!best) {                                                // 그 설비를 지나는 줄이 없으면: 바꾸려던 설비 자리에 그 설비를 끼우고 거기서 끝(뒤는 끌어서 잇는다)
    const k = old != null ? ids.indexOf(old) : -1;
    best = { path: [...ids.slice(0, k > 0 ? k : ids.length), X] };
    toast("그 설비까지 이어진 컨베이어를 못 찾아 바로 이었습니다 — 길 끝을 끌어 이어 주세요", false, 4000);
  }
  matSaveItemPath(map, best.path.filter((v, k) => best.path.indexOf(v) === k));
}
/* 끝(도착지) 바꾸기: 마지막 점을 그 설비로 */
/* 배치도의 적재 · 출하 표시를 누르면: 적재 = 적재함/그냥 지나감 · 다른 창고로 / 출하(길의 끝) = 다른 도착지(Remover·창고·컨베이어)로 · 가는 길의 창고에 적재 켜기 */
function matStoreSet(map, key) {                              // 고른 Emitter의 고른 재료를 적재할 창고(key) · "none" · ""(자동)
  const s = matState(map); if (!s.focusEm || !s.item) return;
  const c = matCfg(map); c.item_routes ||= {}; const e = (c.item_routes[s.focusEm] ||= {}), it = (e[s.item] ||= {});
  if (key) it["@store"] = key; else delete it["@store"];
  matSave(map, c, true).then(() => matStoreSync(map));
}
/* 고른 창고를 공정에 — 앱이 설계의 창고 분류 지점(RFID·비전으로 크레인을 나누는 곳)을 바로 바꾼다(Api.mat_store_sync → whstore.plan).
   (사용자: "중간에 rfid로 warehouse 적재위치를 다르게 하는 부분도 있는데 그것도 앱이 자동으로 처리하게")
   앱이 못 넣는 경우(재료를 알 수 없는 기준으로 나누는데 재료마다 다르게 고름 · 그 창고로 가는 줄이 설계에 없음)만 적용 띠 → AI. */
async function matStoreSync(map) {
  const s = matState(map); if (map !== FVMAP) return;
  let r = null; try { r = await window.pywebview.api.mat_store_sync(s.path || null); } catch (e) { return; }
  if (!r?.ok) { if (r?.error) toast(r.error, true, 6000); return; }
  if (r.kind === "direct") {
    if (r.flow?.ok) { s.data = r.flow; matPaint(map); }
    toast(`${r.text} — 래더를 다시 만들어 넣었습니다([되돌리기]로 취소)`, false, 8000);
    if (typeof fixRefresh === "function") { try { await fixRefresh(); } catch (e) { /* 다음에 */ } }
    if ($("#fixUndo")) $("#fixUndo").disabled = false;
    if (typeof qaAgentLine === "function" && $("#qaAgentLog")) qaAgentLine("info", `앱: ${r.text}`, Date.now() / 1000);
  } else if (r.kind === "ai") {
    s.storeAsk = r.ask || ""; s.sync = { ai: true, auto: false, running: false, why: r.why }; matPanel(map);
    toast(`${r.why} — [이 흐름을 공정에 적용]을 누르면 AI가 맞춥니다`, true, 9000);
  } else if (r.text) toast(r.text, false, 4000);
}
function matBadgeMenu(map, b, x, y) {
  if (!b || typeof ctxMenu !== "function") return;
  const s = matState(map), D = s.data, st = b.st, items = [{ note: `${String(st.name).split(" | ")[0]} — ${b.kind === "ship" ? "출하(길의 끝)" : b.kind === "stop" ? "길이 여기서 끝남" : "창고"}` }];
  const setOp = (key, op) => { const c = matCfg(map); c.ops ||= {}; c.ops[key] = op; matSave(map, c); };
  if (b.kind === "store" || b.kind === "storeoff") {
    items.push({ note: `${s.item || "이 재료"}를 어느 창고에 적재할지` });
    (s.route?.stores || []).forEach((p) => items.push({ label: (b.kind === "store" && p.key === st.key ? "● " : "○ ") + `${p.name}에 적재`, run: () => matStoreSet(map, p.key) }));
    items.push({ label: (b.kind === "storeoff" ? "● " : "○ ") + "적재하지 않음", run: () => matStoreSet(map, "none") });
    if (D.cfg?.item_routes?.[s.focusEm]?.[s.item]?.["@store"]) items.push({ label: "자동으로 (길이 지나가는 창고)", run: () => matStoreSet(map, "") });
  } else {
    const places = matAlts(D, st).filter((a) => a.i !== st.part);
    if (places.length) items.push({ note: "출하 위치 바꾸기" });
    places.forEach((a) => items.push({ label: `→ ${a.name}`, run: () => matViaEnd(map, a.i) }));
    const offs = (s.route?.stops || []).filter((q) => q.kind === "storeoff" && q.key);
    offs.forEach((q) => items.push({ label: `가는 길의 창고에 적재 — ${String(q.name).split(" | ")[0]}`, run: () => setOp(q.key, "store") }));
  }
  if (items.length < 2) items.push({ note: "바꿀 수 있는 다른 곳이 없습니다" });
  ctxMenu(x, y, items);
}
function matViaEnd(map, X) {
  const s = matState(map), ids = (s.route?.ids || []).slice();
  if (!ids.length) return;
  const P = map.L.parts;
  if (P[ids[ids.length - 1]]?.prefab === "Remover" || s.route.stops.at(-1)?.kind === "end") ids.pop();
  ids.push(X); matSaveItemPath(map, ids);
}

/* 직접 편집 판: 차례 목록(누르면 고름 · ↑↓ · ✕) + 새 흐름이면 이름·재료 */
function matEditHTML(map) {
  const s = matState(map), e = s.edit, D = s.data, P = map.L?.parts || [];
  const pn = (i) => esc((P[i]?.tags?.[0]?.name || P[i]?.prefab || "?").split(" | ")[0]);
  const m = D.materials.find((x) => x.id === e.id);
  const head = e.isNew || m?.custom != null
    ? `<div class="mf-line"><input class="mf-ename" data-mfename placeholder="흐름 이름(비우면 재료 이름)" value="${esc(e.name || "")}"><select data-mfeitem title="이 흐름의 재료"><option value="">재료 고르기</option>${[...(D.part_names || []).map((n) => [n, false]), ...(D.base_names || []).map((n) => [n, true])].map(([n, b]) => `<option value="${esc(n)}"${n === e.item ? " selected" : ""}>${esc(matItemLabel(n, b))}</option>`).join("")}</select></div>`
    : `<div class="mf-line"><b>${esc(m ? matLabel(m) : "")}</b></div>`;
  const rows = e.parts.map((i, n) => `<div class="mfe-row${n === e.at ? " on" : ""}" data-mfeat="${n}"><em>${n + 1}</em><span>${pn(i)}</span><button data-mfemv="-1" ${n ? "" : "disabled"} title="앞으로">↑</button><button data-mfemv="1" ${n < e.parts.length - 1 ? "" : "disabled"} title="뒤로">↓</button><button data-mferm title="이 점 빼기">✕</button></div>`).join("");
  return `<div class="mf-editbox"><div class="mf-card-h"><b>${e.isNew ? "새 흐름 그리기" : "흐름 직접 편집"}</b></div>${head}`

    + `<div class="mfe-list">${rows || ""}</div>`
    + `<div class="mf-acts"><button class="sp-mini" data-mfeclear>모두 지우기</button><span class="grow"></span><button class="sp-mini" data-mfecancel>취소</button><button class="sp-mini primary" data-mfesave ${e.parts.length >= 2 ? "" : "disabled"}>저장</button></div></div>`;
}
/* 결합 창: 결합 | 싣기 | 안 씀 + 무엇과(장면의 Emitter가 내는 재료 · 직접 그린 흐름) — cfg.joins[설비 key] = {op, with: "Emitter key|아이템"} */
function matJoinOpts(D) {                                   // 결합 상대: 화면의 Emitter가 내는 재료(먼저) · 직접 그린 흐름 · 가공된 것
  const opts = [];
  (D.emitters || []).forEach((em) => { const items = D.materials.find((m) => matEmHas(m, em.i) && m.branch_of == null)?.stages?.[0]?.items || [em.title];
    items.forEach((it) => opts.push([`${em.key}|${it}`, `${it} — ${em.name}`])); });
  D.materials.filter((m) => m.custom != null).forEach((m) => opts.push([`custom:${m.custom}|${m.name}`, `${m.name} — 직접 그린 흐름`]));
  const made = new Set(); D.materials.forEach((m) => (m.stages || []).slice(1).forEach((st) => (st.items || []).forEach((it) => { if (!it.includes("+") && !opts.some(([, t]) => t.startsWith(it + " —"))) made.add(it); })));
  opts.forEach(([, t]) => { const m2 = /^(\w+) Raw Material —/.exec(t); if (m2) { made.add(`${m2[1]} Product Base`); made.add(`${m2[1]} Product Lid`); } });      // 가공기가 원료로 만드는 것
  [...made].sort().forEach((it) => opts.push([`made|${it}`, `${it} — 가공된 것`]));
  return opts;
}
function matJoinPop(map, i, x, y) {
  $(".mf-joinpop")?.remove();
  const s = matState(map), D = s.data, e = (D.equip || []).find((q) => q.i === i); if (!e?.key) return;
  const j = D.cfg?.joins?.[e.key] || { op: "combine", with: "" };
  const opts = matJoinOpts(D);
  const box = document.createElement("div"); box.className = "mf-joinpop";
  box.innerHTML = `<div class="mf-card-h"><b>${esc(e.name)}</b><small>${e.kind === "positioner" ? "위치 결정기" : "집게"} · 결합 지점</small><button class="fs-fold" data-x title="닫기">✕</button></div>`
    + `<div class="mf-ops">${["combine", "move", "none"].map((o) => `<button class="${o === j.op ? "on" : ""}" data-op="${o}">${MAT_OPKO[o]}</button>`).join("")}</div>`
    + `<label class="mf-jwith">무엇과 <select data-with><option value="">고르기</option>${opts.map(([v, t]) => `<option value="${esc(v)}"${v === j.with ? " selected" : ""}>${esc(t)}</option>`).join("")}</select></label>`
    + `<div class="mf-acts"><button class="sp-mini" data-clear>지우기</button><button class="sp-mini primary" data-ok>적용</button></div>`;
  ($("dialog[open]") || document.body).appendChild(box);
  const r = box.getBoundingClientRect(); box.style.left = Math.max(4, Math.min(x + 8, innerWidth - r.width - 4)) + "px"; box.style.top = Math.max(4, Math.min(y + 8, innerHeight - r.height - 4)) + "px";
  let op = j.op;
  const close = () => { box.remove(); document.removeEventListener("pointerdown", away, true); };
  const away = (ev) => { if (!box.contains(ev.target)) close(); };
  setTimeout(() => document.addEventListener("pointerdown", away, true), 0);
  box.addEventListener("click", (ev) => {
    const b = ev.target.closest("button"); if (!b) return;
    if (b.dataset.op) { op = b.dataset.op; box.querySelectorAll("[data-op]").forEach((x2) => x2.classList.toggle("on", x2 === b)); return; }
    if (b.hasAttribute("data-x")) { close(); return; }
    const c = matCfg(map); c.joins ||= {};
    if (b.hasAttribute("data-clear")) delete c.joins[e.key];
    else if (b.hasAttribute("data-ok")) { const w = box.querySelector("[data-with]").value; c.joins[e.key] = { op, with: w }; c.ops ||= {}; if (e.kind === "picker") c.ops[e.key] = op; }
    close(); matSave(map, c);
  });
}
function matJoinWhat(D, key, name) {                          // 결합 지점에서 정한 재료를 이름에 붙인다
  const j = D.cfg?.joins?.[key]; if (!j?.with || j.op === "none") return null;
  const w = j.with.split("|").slice(1).join("|");
  return j.op === "move" ? `${w} + ${name}` : `${name} + ${w}`;
}
/* Emitter의 재료 단추 줄: 고르기 · × 빼기 · [＋ 재료 추가] (사용자: "여기서 emitter에서 배출하는 재료 추가도 할수 있게") */
function matItemRow(D, e, s, items0) {
  const codes = [...(e.parts || [])], bases = [...(e.bases || [])], name2code = {};
  Object.entries(D.item_names || {}).forEach(([c, n]) => { name2code[n] = c; });
  const chip = (x) => { const c = name2code[x]; const del = c && (codes.includes(c) ? codes.length + bases.length > 1 : bases.includes(c) && codes.length + bases.length > 1);
    return `<span class="mf-ichip${x === s.item ? " on" : ""}"><button data-mfpickitem="${esc(x)}" title="이 재료 하나의 흐름을 봅니다">${esc(x)}</button>${del ? `<button class="x" data-mfdelitem="${esc(c)}" title="이 재료를 Emitter에서 뺍니다">×</button>` : ""}</span>`; };
  const add = (D.part_names || []).filter((n) => !codes.includes(n) && n !== "None");
  return `<div class="mf-pickitem">${items0.map(chip).join("")}`
    + (add.length ? `<select class="mf-additem" data-mfadditem="${esc(e.key)}" title="Emitter가 내보내는 재료를 더합니다(장면 파일에 바로)"><option value="">＋ 재료 추가</option>${add.map((n) => `<option value="${esc(n)}">${esc(matItemLabel(n))}</option>`).join("")}</select>` : "")
    + `</div>`;
}
/* Emitter 재료를 바꾸고 곧바로 장면 파일에(백업) — Factory IO는 다시 열어야 쓴다 */
async function matEmitterItems(map, key, parts, bases) {
  const s = matState(map), c = matCfg(map);
  c.items ||= {}; c.items[key] = { parts, bases };
  await matSave(map, c);
  const r = await window.pywebview.api.mat_emitter_apply(s.path || null, key, {});
  if (!r?.ok) { toast(r?.error || "장면에 넣지 못했습니다", true, 4000); return; }
  s.data = r; s.reopen = r.path || s.path; matPaint(map);
  toast("장면 파일의 Emitter에 넣었습니다 — Factory IO를 다시 열면 나옵니다", false, 3500);
}
/* 흐름도의 분류(재료마다 곧게/갈래)를 래더의 분류 조건으로 — 사용자: "흐름도 개무시하고 한쪽으로만 보내는데"
   흐름도는 그림일 뿐이라 래더가 안 바뀌었다. 분류기마다: 그 자리 비전 센서 값 = 갈래로 보내는 재료들(그 자리에서의 이름: 원료 1·4·7 / 뚜껑 2·5·8 / 베이스 3·6·9)
   → Api.sort_set(분류기, {dev: 비전 센서, op: "=", values}) — 설계가 그 분류기를 쓰면 래더를 다시 만들어 넣고, 아니면 AI에게 맡긴다. */
function matVisionCode(name) {
  const c = { Blue: 0, Green: 3, Metal: 6 }[(/^(Blue|Green|Metal) /.exec(name || "") || [])[1]];
  if (c == null) return null;
  return c + (/Product Lid/.test(name) ? 2 : /Product Base/.test(name) ? 3 : 1);
}
/* '맞춰 둔 상태'(기준) — 분류기 key → 갈래로 보내는 비전 값들. 흐름도를 래더에 맞췄을 때 · 처음 읽었을 때 · 앱이 래더에 넣었을 때 적어 둔다.
   기준과 같은 분류기는 래더를 건드리지 않는다(센서·단계 조건으로 잘 돌던 분류기를 색 조건으로 바꿔 버리지 않게) — 사용자가 흐름도에서 바꾼 분류기만 래더에 넣는다. */
function matSortBase(path, v) {
  const k = "gx_mf_sortbase_" + String(path || "").split(/[\\/]/).pop();
  if (v === undefined) { try { return JSON.parse(lsGet(k) || "null"); } catch (e) { return null; } }
  lsSet(k, JSON.stringify(v));
}
function matSortPlan(map) {
  const D = matState(map).data, per = new Map();               // 분류기 part → {key, name, branch:Set(값), seen}
  if (!D || !map.L?.parts) return per;
  // 모든 Emitter의 재료를 같이 본다 — 한 분류기를 여러 Emitter의 재료가 지나간다(하나만 보면 다른 Emitter의 '갈래' 재료가 조건에서 빠진다)
  (D.emitters || []).forEach((em) => {
   const items = D.materials.find((m) => matEmHas(m, em.i) && m.branch_of == null)?.stages?.[0]?.items || [];
   items.forEach((it) => {
    const R = matRoute(D, em, it, D.cfg?.item_routes?.[em.key]?.[it], items, map.L.parts);
    let cur = it;
    R.stops.forEach((st) => {
      if (st.what && st.kind !== "sort") cur = st.what;
      if (st.kind !== "sort") return;
      const e = per.get(st.part) || { key: st.key || String(st.part), name: st.name, branch: new Set(), seen: [] };
      const code = matVisionCode(cur);
      e.seen.push(`${cur} → ${st.ch === "branch" ? "갈래" : "곧게"}`);
      if (st.ch === "branch" && code != null) e.branch.add(code);
      per.set(st.part, e);
    });
   });
  });
  return per;
}
const matSortWant = (e) => [...e.branch].sort((a, b) => a - b).join();
function matSortBaseNow(map) { const b = {}; for (const e of matSortPlan(map).values()) b[e.key] = matSortWant(e); matSortBase(matState(map).path, b); return b; }
async function matApplySorts(map, auto = false) {
  const s = matState(map), D = s.data; if (!D) return;
  const per = matSortPlan(map), base = matSortBase(s.path) || {}, nb = {};
  if (!per.size) { if (!auto) toast("이 재료들의 길에 분류기가 없습니다", true, 3000); return; }
  const sig = JSON.stringify([...per].map(([p2, e]) => [p2, [...e.branch].sort()]));
  if (auto && sig === s.sortSig) return;                       // 지난번에 넣은 것과 같으면 그대로
  let info = null; try { info = await window.pywebview.api.sort_info(); } catch (e2) { /* 없음 */ }
  if (!info?.ok) { toast(info?.error || "분류 정보를 읽지 못했습니다(프로젝트를 여세요)", true, 5000); return; }
  const done = [], ask = [], bad = [];
  for (const [part, e] of per) {
    if (/Turntable/i.test(map.L?.parts?.[part]?.prefab || "")) continue;     // 턴테이블은 색으로 나누는 설비가 아니다(돌리는 차례는 AI가 단계로)
    const wantS = matSortWant(e);
    if (auto && base[e.key] === wantS) continue;               // 맞춰 둔 그대로(사용자가 안 바꾼 분류기) — 래더를 건드리지 않는다
    const pt = info.points.find((p) => p.part === part);
    const vis = pt?.sensors?.find((x) => x.word && x.values);
    if (!e.branch.size && (!vis || pt?.simple?.dev !== vis.dev)) { nb[e.key] = wantS; continue; }      // 모두 곧게 + 원래 기준이 색이 아님(무게로 불량 거르기 등) = 그대로 둔다
    if (!pt || !vis) { bad.push(`${e.name}: 곁에 비전 센서가 없어 색으로 나눌 수 없습니다`); continue; }
    const have = (pt.simple?.values || []).map(Number).sort((a, b) => a - b), want = [...e.branch].sort((a, b) => a - b);
    if (pt.used && pt.simple?.dev === vis.dev && (pt.simple.op || "=") === "=" && have.join() === want.join() && !/D7\d\d/.test((pt.text || "") + JSON.stringify(pt.extra_conds || []))) { nb[e.key] = wantS; continue; }   // 래더가 이미 그대로 — 다시 만들지 않는다
    // 지금 래더가 이 분류기를 색이 아닌 조건(센서·단계·번갈아)으로 움직이면 앱이 색 조건으로 덮어쓰지 않는다 — 그 단계를 아는 AI가 흐름도대로 고친다
    if (auto && pt.used && pt.simple?.dev !== vis.dev) { ask.push(`${e.name} — ${e.seen.join(", ")}\n지금 래더: ${pt.text || "조건 없음"} (색 조건이 아니다 — 이 동작을 깨지 않으면서 위 재료만 갈래로 가게 고칠 것)`); continue; }
    const r = await window.pywebview.api.sort_set(part, { dev: vis.dev, op: "=", values: [...e.branch] });
    if (r?.ok) { done.push(`${e.name}: ${r.text}`); nb[e.key] = wantS; }
    else if (r?.ask) ask.push(`${e.name} — ${e.seen.join(", ")}\n${r.ask}`);
    else bad.push(`${e.name}: ${r?.error || "실패"}`);
  }
  if (Object.keys(nb).length) matSortBase(s.path, { ...base, ...nb });
  s.sortSig = sig; s.sortAsk = ask.length ? ask : null; s.sortBad = bad.length ? bad : null;
  if (done.length) toast(`흐름대로 래더의 분류 조건을 맞췄습니다 — ${done.join(" / ")}`, false, 6000);
  if (bad.length && !auto) toast(bad.join(" / "), true, 7000);
  matPanel(map);
  if (auto) return;                                            // 자동일 때는 AI를 부르지 않는다(판에 [AI에게 맡기기])
  if (ask.length && typeof qaAgentAsk === "function") qaAgentAsk("흐름도에서 재료마다 정한 분류대로 분류기를 움직이게 래더를 고쳐라(그 분류기는 지금 설계가 쓰지 않는다):\n" + ask.join("\n\n"), "흐름도의 분류를 래더에 넣어 달라고 했습니다");
}
function matFull(m) {
  const head = m.branch_of != null ? [m.branch_of] : m.emitter != null ? [m.emitter] : [];
  return [...new Set([...head, ...(m.cut != null ? m.parts.slice(0, m.cut + 1) : m.parts), ...(m.end != null ? [m.end] : [])])];
}
function matSaveItemPath(map, ids) {                          // 고른 재료 하나의 길(손으로 그은 것)
  const s = matState(map), P = map.L.parts, keys = ids.map((i) => P[i]?.key).filter(Boolean);
  if (keys.length < 2) return;
  const c = matCfg(map); c.item_routes ||= {}; ((c.item_routes[s.focusEm] ||= {})[s.item] ||= {})["@path"] = keys; matSave(map, c);
}
function matSaveRoute(map, m, ids) {
  const P = map.L.parts, keys = ids.map((i) => P[i]?.key).filter(Boolean);
  if (keys.length < 2) { toast("설비가 둘은 있어야 합니다", true, 2500); return; }
  const c = matCfg(map);
  if (m.custom != null) c.custom[m.custom] = { ...(c.custom[m.custom] || {}), parts: keys };
  else { c.routes ||= {}; c.routes[m.id] = keys; }
  matSave(map, c);
}
function matEditStart(map, id) {
  const s = matState(map), D = s.data; if (!D) return;
  if (id == null) { s.edit = { id: null, isNew: true, parts: [], at: -1, name: "", item: "" }; }
  else {
    const m = D.materials.find((x) => x.id === id); if (!m) return;
    const head = m.branch_of != null ? [m.branch_of] : m.emitter != null ? [m.emitter] : [];
    const parts = [...head, ...(m.cut != null ? m.parts.slice(0, m.cut + 1) : m.parts), ...(m.end != null ? [m.end] : [])];
    const it = (m.custom != null && (D.cfg?.custom?.[m.custom]?.items?.parts?.[0] || D.cfg?.custom?.[m.custom]?.items?.bases?.[0])) || "";
    s.edit = { id, parts: [...new Set(parts)], at: parts.length - 1, name: m.custom != null ? (D.cfg?.custom?.[m.custom]?.name || "") : "", item: it };
  }
  s.draw = false; matPaint(map);
  toast("배치도에서 설비를 누르거나 끌어 길을 이으세요 — 다 되면 [저장]", false, 3500);
}
function matEditAdd(map, i, after) {                          // i를 after(차례 번호) 뒤에 — 이미 있으면 그 점을 고른다
  const e = matState(map).edit; if (!e) return;
  const k = e.parts.indexOf(i);
  if (k >= 0) { e.at = k; return; }
  const at = after == null ? e.at : after;
  e.parts.splice(at + 1, 0, i); e.at = at + 1;
}
function matEditSave(map) {
  const s = matState(map), e = s.edit, P = map.L.parts;
  const keys = e.parts.map((i) => P[i]?.key).filter(Boolean);
  if (keys.length < 2) { toast("설비를 둘 넘게 이으세요", true, 3000); return; }
  const c = matCfg(map), m = s.data.materials.find((x) => x.id === e.id);
  const items = e.item ? ((s.data.base_names || []).includes(e.item) ? { parts: [], bases: [e.item] } : { parts: [e.item], bases: [] }) : { parts: [], bases: [] };
  if (e.isNew) { c.custom ||= []; c.custom.push({ name: e.name || "", items, parts: keys }); s.sel = "u" + (c.custom.length - 1); toast("새 흐름을 저장했습니다", false, 2500); }
  else if (m?.custom != null) { c.custom[m.custom] = { name: e.name || "", items, parts: keys }; }
  else { c.routes ||= {}; c.routes[e.id] = keys; }
  s.edit = null; matSave(map, c);
}

function matPanel(map) {
  if (map === FVMAP) { if (typeof mvFlowBar === "function" && typeof MV !== "undefined" && MV.kind === "mat") mvFlowBar(); return; }
  if (map !== SCMAP) return;
  const box = $("#scMapBox"); if (!box) return;
  let pn = $("#scMfPanel");
  if (!pn) { pn = document.createElement("div"); pn.id = "scMfPanel"; pn.className = "mf-panel mv-flowside view-scroll"; box.style.position = "relative"; box.appendChild(pn); }
  const s = matState(map); pn.hidden = !s.on;
  const bar = $(".sc-mapbar", box); if (bar) pn.style.top = (bar.offsetTop + bar.offsetHeight + 4) + "px";      // 배치도 머리 줄(단추)을 가리지 않게
  if (pn.hidden) return;
  const fold = lsGet("gx_sc_mf_fold") === "1"; pn.classList.toggle("folded", fold);
  const html = matPanelHTML(map, `<div class="fs-head"><button class="fs-all${s.sel == null ? " on" : ""}" data-mfsel="" title="모든 재료를 같이 봅니다">재료 흐름 ${s.data?.materials.length ?? ""}</button><button class="fs-fold" data-mffold title="${fold ? "펼치기" : "접기"}">${fold ? "▶" : "◀"}</button></div>`);
  if (pn.dataset.h !== html) { const st = $(".fs-list", pn)?.scrollTop || 0; pn.dataset.h = html; pn.innerHTML = html; const l = $(".fs-list", pn); if (l) l.scrollTop = st; }
  $$("[data-mfscene]").forEach((b) => b.classList.toggle("on", s.on));
}
function matMapOf(el) { return el.closest("#scMapBox, #sceneDlg") ? SCMAP : FVMAP; }

/* AI에게 보낼 '화면의 흐름 그대로' — Emitter마다 재료 하나씩: 지나가는 설비 차례(컨베이어 이름 포함) · 분류기 곧게/갈래 · 가공 · 결합(상대) · 적재 · 끝.
   (사용자: "왜 흐름도대로 레더 만들기 했는데 자꾸 적용이 안되냐고" — 예전엔 앱이 처음 자동으로 잡은 줄의 글을 보내 직접 그린 길·고른 분류·결합 상대가 AI에게 안 갔다) */
/* 흐름도 vs 지금 래더 — 분류기마다: 흐름도에서 갈래로 가는 재료 · 곧게 가는 재료 / 래더가 지금 그 분류기를 움직이는 조건(Api.sort_info의 text)
   다르면 mismatch(래더가 그 분류기를 안 씀 · 비전 값이 다름 · 번갈아(D70x) 같은 색과 상관없는 조건이 섞임). 사용자: "plc 다해도 흐름도랑 완전히 다른데" */
async function matCompare(map) {
  const s = matState(map), D = s.data; if (!D || map !== FVMAP) return null;
  const per = new Map();
  (D.emitters || []).forEach((em) => {
    const items = D.materials.find((m) => matEmHas(m, em.i) && m.branch_of == null)?.stages?.[0]?.items || [];
    items.forEach((it) => {
      const R = matRoute(D, em, it, D.cfg?.item_routes?.[em.key]?.[it], items, map.L.parts);
      let cur = it;
      R.stops.forEach((st) => {
        if (st.what && st.kind !== "sort") cur = st.what;
        if (st.kind !== "sort" || /Turntable/i.test(map.L.parts[st.part]?.prefab || "")) return;
        const e = per.get(st.part) || { part: st.part, key: st.key || String(st.part), name: st.name, br: [], st: [], codes: new Set() };
        (st.ch === "branch" ? e.br : e.st).push(cur);
        if (st.ch === "branch") { const c = matVisionCode(cur); if (c != null) e.codes.add(c); }
        per.set(st.part, e);
      });
    });
  });
  let info = null; try { info = await window.pywebview.api.sort_info(); } catch (e2) { /* 없음 */ }
  const out = [], base = matSortBase(s.path) || {};
  for (const e of per.values()) {
    const pt = info?.ok ? info.points.find((p) => p.part === e.part) : null;
    const lad = !pt ? "(래더 정보를 못 읽음 — 프로젝트를 여세요)" : pt.used ? (pt.text || "조건 없음") + ` — ${pt.used.label}` : "래더가 이 분류기를 쓰지 않음";
    const vals = (pt?.simple?.values || []).map(Number).sort((a, b) => a - b), want = [...e.codes].sort((a, b) => a - b);
    const mixed = /D7\d\d/.test(JSON.stringify(pt?.extra_conds || [])) || /D7\d\d/.test(pt?.text || "");
    const kept = base[e.key] === want.join();                  // 래더에 맞춰 둔 그대로(조건이 색이 아니어도 지금 공정과 같다)
    const same = kept || (pt?.used && !mixed && want.length === vals.length && want.every((v, k) => v === vals[k]));
    out.push({ ...e, lad, ok: !!same, mixed: mixed && !kept });
  }
  s.compare = out; matPanel(map);
  return out;
}
function matCompareText(cmp) {
  const bad = (cmp || []).filter((c) => !c.ok);
  if (!bad.length) return "";
  return "\n\n■ 지금 래더와 흐름도가 다른 분류기(이것을 흐름도대로 고칠 것):\n" + bad.map((c) =>
    `- ${c.name}: 흐름도 = 갈래로 [${[...new Set(c.br)].join(", ") || "없음"}] · 곧게 [${[...new Set(c.st)].join(", ") || "없음"}] / 지금 래더 = ${c.lad}`
    + (c.mixed ? " ← 색과 상관없는 '번갈아(D70x)' 조건이 섞여 있다 — 흐름도에 맞게 색(비전 값)으로만 나누도록 바꿀 것" : "")).join("\n");
}
function matFlowText(map) {
  const s = matState(map), D = s.data, P = map.L?.parts || [];
  const pn = (i) => ((P[i]?.tags?.[0]?.name || P[i]?.prefab || "?").split(" | ")[0]);
  const rows = ["[사용자가 배치도에서 정한 재료 흐름 — 이대로 돌게 할 것]"];
  (D.emitters || []).forEach((em) => {
    const items = D.materials.find((m) => matEmHas(m, em.i) && m.branch_of == null)?.stages?.[0]?.items || [];
    if (!items.length) return;
    rows.push(`\n■ Emitter '${em.name}' — 내보내는 재료: ${items.join(", ")}`);
    items.forEach((it) => {
      const R = matRoute(D, em, it, D.cfg?.item_routes?.[em.key]?.[it], items, P);
      const path = R.ids.map(pn).filter((v, k, a2) => a2[k - 1] !== v);
      rows.push(`- ${it}${R.manual ? " (사용자가 직접 그린 길)" : ""}: ${path.join(" → ")}`);
      R.stops.forEach((st) => {
        if (st.kind === "start") return;
        const what = st.what ? ` → ${st.what}` : "";
        if (st.kind === "sort") rows.push(`    · 분류기 ${st.name}: 이 재료는 ${st.ch === "branch" ? "갈래로 보낸다" + (st.dest ? ` (→ ${st.dest})` : "") : "곧게 지나간다"}`);
        else if (st.kind === "machine") rows.push(`    · 가공기 ${st.name}: ${st.op === "lid" ? "Product Lid" : "Product Base"}로 가공${what}`);
        else if (["join", "combine", "load"].includes(st.kind)) { const j = D.cfg?.joins?.[st.key]; rows.push(`    · 집게 ${st.name}: ${st.kind === "load" ? "팔레트에 싣기" : "결합"}${j?.with ? ` — 함께 할 재료: ${j.with.split("|").slice(1).join("|")}` : ""}${what}`); }
        else if (st.kind === "picker") rows.push(`    · 집게 ${st.name}: 쓰지 않음`);
        else if (st.kind === "store") rows.push(`    · 창고 ${st.name}: 적재${st.split ? ` (어느 창고일지는 창고 분류 지점이 정한다 — ${st.split})` : ""}${st.ladder ? " (지금 래더의 창고 분류 기준대로)" : ""}${st.picked ? " (사용자가 이 재료를 이 창고에 넣기로 정함 — 창고 분류 규칙은 앱이 이미 맞췄다)" + (st.via?.length > 1 ? ` — 가는 길(배치에서 맞닿은 설비를 따라 찾은 것, 차례대로): ${st.via.join(" → ")}. 이 설비들을 거치는 단계(받기 → 턴테이블이면 가운데에서 멈춘 뒤 돌리기 → 다음 설비로 → 도크 → 크레인이 칸에 넣기)를 gxw_units로 그 설비의 센서·출력을 보고 설계에 넣고, 다른 재료가 같은 턴테이블을 쓰는 줄과 겹치지 않게(한쪽이 쉬는 동안에만 시작) 맞춘 뒤 돌려서 확인할 것` : st.nopath ? " — **배치에서 그 창고의 도크까지 맞닿아 이어진 컨베이어·턴테이블을 찾지 못했다**: 억지로 짜지 말고 무엇을 어디에 놓아야 이어지는지 보고할 것" : " — 길이 이미 그 도크를 지난다") : ""}`);
        else if (st.kind === "storeoff" && st.picked) rows.push(`    · 창고: 적재하지 않음 (사용자가 정함 — 이 재료는 창고에 넣지 않고 지나가게)`);
        else if (st.ghost) { /* 창고 곁을 안 지나는 길 — 적을 것 없음 */ }
        else if (st.kind === "storeoff") rows.push(`    · 창고 ${st.name}: 그냥 지나감`);
        else if (st.kind === "end") rows.push(`    · 끝: ${st.name}(Remover)`);
        else if (st.kind === "stop") rows.push(`    · 길이 ${st.name}에서 끝남(이어질 곳을 사용자가 아직 안 그림)`);
      });
    });
  });
  const joins = Object.entries(D.cfg?.joins || {}).filter(([, j]) => j?.with);
  if (joins.length) rows.push("\n■ 결합 지점 설정: " + joins.map(([k, j]) => `${(D.equip || []).find((e) => e.key === k)?.name || k}: ${MAT_OPKO[j.op] || j.op} + ${j.with.split("|").slice(1).join("|")}`).join(" / "));
  return rows.join("\n");
}
/* QA에 적은 말이 흐름도를 가리키면("흐름도대로" · "흐름대로" · "흐름도 …") 화면의 흐름도 내용을 붙인다 — 사용자가 하는 중인 AI에게 "흐름도 대로 레더 수정하고 분류되게"라고 적었는데 그 문장만 갔다 */
function matFlowAttach(text) {
  if (!/흐름\s*도|흐름\s*대로/.test(text || "")) return "";
  const s = matState(FVMAP); if (!s.data) return "";
  try { return "\n\n" + matFlowText(FVMAP); } catch (e) { return ""; }
}
async function matKeepRunning(map, quiet = true) {             // 흐름도의 컨베이어·분류기 구동은 이유 없이 서지 않게(Api.mat_keep_running)
  let r = null; try { r = await window.pywebview.api.mat_keep_running(matState(map).path || null); } catch (e) { /* 프로젝트 없음 */ }
  if (r?.ok && r.added?.length) toast(`흐름도의 컨베이어·분류기 ${r.added.length}개를 늘 돌게 했습니다 — ${r.added.slice(0, 6).join(", ")}${r.added.length > 6 ? " …" : ""}`, false, 6000);
  else if (!quiet && r && !r.ok) toast(r.error || "늘 돌게 하지 못했습니다", true, 5000);
  return r;
}
async function matApply(map) {
  const s = matState(map); if (!s.data) return;
  matLadFirst(s.path, false);                                  // 이제부터는 흐름도가 기준(사용자가 [이 흐름대로 래더 맞추기]를 눌렀다)
  let sorted = "";
  if (map === FVMAP) await matKeepRunning(map, false);        // 흐름도의 벨트·분류기 구동은 늘 돌게(앱이 먼저)
  if (map === FVMAP) {                                        // 분류기는 앱이 먼저 래더에 넣는다(비전 값 조건 — 모든 Emitter의 재료)
    s.sortSig = null;
    try { await matApplySorts(map, true); } catch (e) { /* 아래 AI가 */ }
    sorted = "\n\n(앱이 이미 넣은 것: 분류기 조건을 위 흐름대로 비전 센서 값으로 넣었다 — 바꾸지 말고 그대로 쓸 것)";
  }
  let cmpText = ""; try { cmpText = matCompareText(await matCompare(map)); } catch (e) { /* 없음 */ }
  if (s.sortAsk?.length) cmpText += "\n\n■ 앱이 바로 넣지 못한 분류기(지금 래더가 색이 아닌 조건으로 움직이거나 쓰지 않는다 — 흐름도대로 고칠 것):\n" + s.sortAsk.join("\n\n");
  const storeAsk = s.storeAsk ? "\n\n■ 적재할 창고(앱이 창고 분류 규칙으로 바로 넣지 못한 것):\n" + s.storeAsk : ""; s.storeAsk = "";
  const goal = matFlowText(map) + cmpText + storeAsk + sorted +"\n(앱이 이미 한 것: 흐름도 위의 컨베이어·분류기 구동 가운데 아무 데서도 켜지 않던 것을 cont_outs에 넣어 늘 돌게 했다 — 흐름도 위의 벨트·분류기를 이유 없이 세우지 말 것. 서는 것은 공정(설비에서 일함)·병목(다음 자리가 참)일 때만)" + "\n\n할 일: 위 흐름대로 공장이 실제로 돌게 설계·래더를 고친다(gxw_design_get으로 지금 줄을 읽고 gxw_design_apply로 고침). "
    + "재료마다 적힌 설비 차례대로 그 설비를 켜고 · 분류기는 적힌 대로(갈래로 보내는 재료만 그쪽으로) · 가공기는 적힌 것으로 · 결합 지점은 적힌 상대와 결합 · 창고는 적재 · 끝까지 가게. "
    + "사용자가 직접 그린 길은 사용자가 정한 것이니 그대로 따른다(설비가 이어져 있지 않아 못 가면 억지로 짜지 말고 무엇이 막는지 보고). 고친 뒤 gxw_start로 처음부터 돌려 재료가 적힌 대로 가는지 화면으로 확인하고 보고.";
  if (map === SCMAP) {
    const t = $("#scFix"); if (!t) return;
    t.value = goal; t.dispatchEvent(new Event("input"));
    if (typeof scxShow === "function") { try { scxShow("flow"); } catch (e) { /* 탭이 없으면 그대로 */ } }
    $("#scFixBtn")?.click();
    return;
  }
  if (typeof qaAgentAsk === "function") qaAgentAsk(goal, "배치도의 흐름대로 래더를 맞춰 달라고 했습니다");
  else toast("AI 연결이 없습니다 — 설정에서 AI를 이어 주세요", true, 5000);
}

document.addEventListener("click", (e) => {
  const t = e.target;
  if (t.closest("[data-mfscene]")) { const s = matState(SCMAP); s.on = !s.on; lsSet("gx_sc_mf", s.on ? "1" : "0"); matLoad(SCMAP, true); return; }
  const host = t.closest("#scMfPanel, #mvFlowBar"); if (!host) return;
  const map = host.id === "scMfPanel" ? SCMAP : FVMAP, s = matState(map);
  if (t.closest("[data-mffold]")) { lsSet("gx_sc_mf_fold", lsGet("gx_sc_mf_fold") === "1" ? "0" : "1"); matPanel(map); return; }
  const sel = t.closest("[data-mfsel]"); if (sel) { const v = sel.dataset.mfsel || null; s.sel = s.sel === v ? null : v; matPaint(map); return; }
  if (t.closest("[data-mfdraw]")) { s.draw = !s.draw; matPaint(map); if (s.draw) toast("설비를 눌러 다른 설비까지 끌어 놓으면 선이 그어집니다(그은 선을 누르면 지움)", false, 4000); return; }
  if (t.closest("[data-mfapplynow]")) { clearTimeout(s.syncTimer); s.sync = { ai: !!s.sync?.ai, auto: true, running: false }; matSyncRun(map); return; }
  if (t.closest("[data-mfsyncnow]")) { if (s.sync) { s.sync.auto = true; matSyncRun(map); } return; }
  if (t.closest("[data-mfsyncx]")) { clearTimeout(s.syncTimer); s.sync = null; matPanel(map); return; }
  const as = t.closest("[data-mfautosync]"); if (as) { lsSet("gx_mf_autosync", as.checked ? "1" : "0"); if (s.sync && !s.sync.running) { clearTimeout(s.syncTimer); s.sync.auto = as.checked; if (as.checked) s.syncTimer = setTimeout(() => matSyncRun(map), 1500); } matPanel(map); return; }
  if (t.closest("[data-mfapply]")) { clearTimeout(s.syncTimer); s.sync = null; matApply(map); return; }
  const op = t.closest("[data-mfop]"); if (op) { const [k, o] = op.dataset.mfop.split(":"); const n = s.data?.nodes[+k]; if (n?.key) { const c = matCfg(map); c.ops ||= {}; c.ops[n.key] = o; matSave(map, c); } return; }
  if (t.closest("[data-mfshipadd]")) { s.openGrp = "ship"; const st = (s.data?.places || []).find((x) => x.kind === "store"); if (!st) return; const c = matCfg(map); c.ships ||= [];
    const to = (s.data.places || []).find((x) => x.key !== st.key && x.kind === "remover") || (s.data.places || []).find((x) => x.key !== st.key);
    c.ships.push({ from: st.key, to: to?.key || "" }); matSave(map, c); return; }
  const eo = t.closest("[data-mfemon]"); if (eo) { const set = matOff(map); eo.checked ? set.delete(eo.dataset.mfemon) : set.add(eo.dataset.mfemon); matOffSet(map, set); s.sel = null; matPaint(map); return; }
  if (t.closest("[data-mfd2start]")) { const ids = (s.route?.ids || []).slice(); if (ids.length) { s.draw2 = { ids, at: ids.length - 1 }; matPaint(map); } return; }
  if (t.closest("[data-mfd2new]")) { const em = (s.data.emitters || []).find((x) => x.key === s.focusEm); if (em) { s.draw2 = { ids: [em.i], at: 0 }; matPaint(map); } return; }
  const d2x = t.closest("[data-mfd2x]"); if (d2x && s.draw2) { const k = +d2x.dataset.mfd2x; if (k > 0) { s.draw2.ids.splice(k, 1); s.draw2.at = Math.min(Math.max(0, s.draw2.at - (k <= s.draw2.at ? 1 : 0)), s.draw2.ids.length - 1); } matPaint(map); return; }
  const d2p = t.closest("[data-mfd2pt]"); if (d2p && s.draw2) { s.draw2.at = +d2p.dataset.mfd2pt; matPaint(map); return; }
  if (t.closest("[data-mfd2undo]")) { const d = s.draw2; if (d && d.at > 0) { d.ids.splice(d.at, 1); d.at -= 1; } matPaint(map); return; }
  if (t.closest("[data-mfd2cancel]")) { s.draw2 = null; matPaint(map); return; }
  if (t.closest("[data-mfd2done]")) { const ids = s.draw2?.ids || []; s.draw2 = null; if (ids.length > 1) matSaveItemPath(map, ids); else matPaint(map); return; }
  if (t.closest("[data-mfitemauto]")) { const c = matCfg(map); delete c.item_routes?.[s.focusEm]?.[s.item]?.["@path"]; matSave(map, c); return; }
  const ok2 = t.closest("[data-mfopk]"); if (ok2) { const [key, o] = ok2.dataset.mfopk.split(":"); const c = matCfg(map); c.ops ||= {}; c.ops[key] = o; matSave(map, c); return; }
  const sc = t.closest("[data-mfsortch]");
  if (t.closest("[data-mffitlad]")) { matFitToLadder(map); return; }
  if (sc) { const [key, ch] = sc.dataset.mfsortch.split(":"), c = matCfg(map); matLadFirst(s.path, false); c.item_routes ||= {}; const r0 = ((c.item_routes[s.focusEm] ||= {})[s.item] ||= {}); r0[key] = ch; matSave(map, c); return; }
  const go = t.closest("[data-mfgo]"); if (go && !t.closest("button, select")) { map.select?.(+go.dataset.mfgo, true); return; }
  const di = t.closest("[data-mfdelitem]");
  if (di) { const e = (s.data.emitters || []).find((x) => x.key === s.focusEm), c0 = di.dataset.mfdelitem; if (e) { s.item = null; matEmitterItems(map, e.key, (e.parts || []).filter((x) => x !== c0), (e.bases || []).filter((x) => x !== c0)); } return; }
  if (t.closest("[data-mfapplysort]")) { s.sortSig = null; matApplySorts(map); return; }
  if (t.closest("[data-mfsortai]")) { const a2 = s.sortAsk; s.sortAsk = null; matPanel(map); if (a2 && typeof qaAgentAsk === "function") qaAgentAsk("흐름도에서 재료마다 정한 분류대로 분류기를 움직이게 래더를 고쳐라(그 분류기는 지금 설계가 쓰지 않는다):" + String.fromCharCode(10) + a2.join(String.fromCharCode(10, 10)), "흐름도의 분류를 래더에 넣어 달라고 했습니다"); return; }
  const ul = t.closest("[data-mfunlock]"); if (ul) { const c = matCfg(map); c.locked = (c.locked || []).filter((k) => k !== ul.dataset.mfunlock); matSave(map, c); return; }
  if (t.closest("[data-mfreopen]")) { const path = s.reopen; s.reopen = null; matPanel(map); if (typeof fioRefresh === "function") fioRefresh(true, false, path); return; }
  const pi = t.closest("[data-mfpickitem]"); if (pi) { s.item = pi.dataset.mfpickitem; s.draw2 = null; matPaint(map); return; }
  if (t.closest("[data-mfnew]")) { matEditStart(map, null); return; }
  const ed = t.closest("[data-mfedit]"); if (ed) { matEditStart(map, ed.dataset.mfedit); return; }
  const au = t.closest("[data-mfauto]"); if (au) { const c = matCfg(map); delete (c.routes || {})[au.dataset.mfauto]; matSave(map, c); return; }
  const hd = t.closest("[data-mfhide]"); if (hd) { const c = matCfg(map), id = hd.dataset.mfhide; c.hidden = (c.hidden || []).includes(id) ? c.hidden.filter((x) => x !== id) : [...(c.hidden || []), id]; matSave(map, c); return; }
  const cd = t.closest("[data-mfcdel]"); if (cd) { if (!confirm("이 흐름을 지울까요?")) return; const c = matCfg(map); c.custom.splice(+cd.dataset.mfcdel, 1); s.sel = null; matSave(map, c); return; }
  if (s.edit) {
    const row = t.closest("[data-mfeat]");
    if (t.closest("[data-mferm]") && row) { s.edit.parts.splice(+row.dataset.mfeat, 1); s.edit.at = Math.min(+row.dataset.mfeat, s.edit.parts.length - 1); matPaint(map); return; }
    const mv = t.closest("[data-mfemv]");
    if (mv && row) { const a2 = +row.dataset.mfeat, b2 = a2 + +mv.dataset.mfemv, P2 = s.edit.parts; [P2[a2], P2[b2]] = [P2[b2], P2[a2]]; s.edit.at = b2; matPaint(map); return; }
    if (row) { s.edit.at = +row.dataset.mfeat; matPaint(map); map.select?.(s.edit.parts[s.edit.at], true); return; }
    if (t.closest("[data-mfeclear]")) { s.edit.parts = []; s.edit.at = -1; matPaint(map); return; }
    if (t.closest("[data-mfecancel]")) { s.edit = null; matPaint(map); return; }
    if (t.closest("[data-mfesave]")) { matEditSave(map); return; }
    return;
  }
  if (t.closest("[data-mfitemsopen]")) { s.itemsOpen = !s.itemsOpen; matPanel(map); return; }
  const gp = t.closest("[data-mfgrp]"); if (gp) { s.openGrp = s.openGrp === gp.dataset.mfgrp ? null : gp.dataset.mfgrp; matPanel(map); return; }
  const ef = t.closest("[data-mfemfocus]"); if (ef) { s.focusEm = s.focusEm === ef.dataset.mfemfocus ? null : ef.dataset.mfemfocus; s.sel = null; s.itemsOpen = false; matPaint(map); return; }
  const eg = t.closest("[data-mfemgo]"); if (eg) { map.select?.(+eg.dataset.mfemgo, true); return; }
  const it = t.closest("[data-mfitem]");
  if (it) { const box = it.closest(".mf-itembox"), pick = (k) => [...box.querySelectorAll(`[data-mfitem="${k}"]:checked`)].map((x) => x.value);
    const parts = pick("parts"), bases = pick("bases"); if (!parts.length && !bases.length) { it.checked = true; toast("부품이나 받침을 하나는 고르세요", true, 3000); return; }
    const c = matCfg(map); c.items ||= {}; c.items[s.focusEm] = { parts, bases }; matSave(map, c); return; }
  const er = t.closest("[data-mfemreset]"); if (er) { const c = matCfg(map); delete (c.items || {})[er.dataset.mfemreset]; matSave(map, c); return; }
  const ea = t.closest("[data-mfemapply]");
  if (ea) { (async () => {
    if (!confirm("이 Emitter의 재료·간격·개수를 장면 파일에 넣습니다(원본은 백업). Factory IO를 다시 열어야 바뀐 것이 나옵니다. 계속할까요?")) return;
    const vals = {}; $$("[data-mfemval]", ea.closest(".mf-em-body")).forEach((x) => { vals[x.dataset.mfemval] = x.type === "checkbox" ? x.checked : x.value; });
    const r = await window.pywebview.api.mat_emitter_apply(s.path || null, ea.dataset.mfemapply, vals);
    if (!r?.ok) { toast(r?.error || "넣지 못했습니다", true, 5000); return; }
    s.data = r; matPaint(map);
    if (r.wrote && typeof fioRefresh === "function" && confirm("장면 파일에 넣었습니다. 지금 Factory IO를 다시 열까요?")) fioRefresh(true, false, r.path);
    else toast("장면 파일에 넣었습니다" + (r.wrote ? " — Factory IO를 다시 열면 바뀐 재료가 나옵니다" : " (이미 같은 설정)"), false, 5000);
  })(); return; }
  const sd = t.closest("[data-mfshipdel]"); if (sd) { const c = matCfg(map); c.ships.splice(+sd.dataset.mfshipdel, 1); s.pickShip = null; matSave(map, c); return; }
  const sp = t.closest("[data-mfshippick]"); if (sp) { const n = +sp.dataset.mfshippick; s.pickShip = s.pickShip === n ? null : n; matPaint(map); if (s.pickShip != null) toast("배치도에서 도착지(컨베이어·창고·Remover)를 누르세요", false, 3500); return; }
  const del = t.closest("[data-mfdel]"); if (del) { const l = s.data?.links[+del.dataset.mfdel]; if (l) { const c = matCfg(map); c.links = (c.links || []).filter((x) => !(x.a === l.a && x.b === l.b)); matSave(map, c); } }
});

document.addEventListener("input", (e) => {
  const t = e.target, host = t.closest?.("#scMfPanel, #mvFlowBar"); if (!host) return;
  const s = matState(host.id === "scMfPanel" ? SCMAP : FVMAP);
  if (s.edit && t.matches("[data-mfename]")) s.edit.name = t.value;
});
document.addEventListener("keydown", (e) => {                 // 편집 중: Delete = 고른 점 빼기 · Esc = 취소
  for (const map of [SCMAP, FVMAP]) {
    const s = map.mf; if (!s?.edit || e.target.closest?.("input, textarea, select")) continue;
    if ((e.key === "Delete" || e.key === "Backspace") && s.edit.at >= 0) { e.preventDefault(); s.edit.parts.splice(s.edit.at, 1); s.edit.at = Math.min(s.edit.at, s.edit.parts.length - 1); matPaint(map); return; }
  }
}, true);
document.addEventListener("change", (e) => {
  const t = e.target, host = t.closest?.("#scMfPanel, #mvFlowBar"); if (!host) return;
  const map = host.id === "scMfPanel" ? SCMAP : FVMAP;
  if (matState(map).edit && t.matches("[data-mfeitem]")) { matState(map).edit.item = t.value; return; }
  const ai = t.closest("[data-mfadditem]");
  if (ai && ai.value) { const s = matState(map), e = (s.data.emitters || []).find((x) => x.key === ai.dataset.mfadditem); if (e) { const n = ai.value; s.item = (s.data.item_names || {})[n] || s.item; matEmitterItems(map, e.key, [...(e.parts || []), n], [...(e.bases || [])]); } return; }
  if (t.matches("[data-mfstore]")) { matStoreSet(map, t.value); return; }
  const jw = t.closest("[data-mfjwith]");
  if (jw) { const c = matCfg(map), key = jw.dataset.mfjwith; c.joins ||= {};
    if (!jw.value) delete c.joins[key]; else c.joins[key] = { op: c.joins[key]?.op || c.ops?.[key] || ((matState(map).data.equip || []).find((q) => q.key === key) && /pallet|gantry/i.test((matState(map).data.equip || []).find((q) => q.key === key).name) ? "move" : "combine"), with: jw.value };
    matSave(map, c); return; }
  const ev = t.closest("[data-mfemval]");
  if (ev) {                                                   // 간격·개수·무작위: 바꾸는 즉시 장면 파일의 그 Emitter에(백업) — Factory IO는 다시 열어야 쓴다
    const s = matState(map), key = s.focusEm; if (!key) return;
    const val = ev.type === "checkbox" ? ev.checked : ev.value;
    (async () => {
      const r = await window.pywebview.api.mat_emitter_apply(s.path || null, key, { [ev.dataset.mfemval]: val });
      if (!r?.ok) { toast(r?.error || "넣지 못했습니다", true, 4000); return; }
      s.data = r; s.reopen = r.path || s.path; matPaint(map);
      toast("장면 파일에 넣었습니다 — Factory IO를 다시 열면 적용됩니다", false, 3500);
    })();
    return;
  }
  const via = t.closest("[data-mfvia]");
  if (via) { const X = +via.value, row = via.closest(".mf-stop"); if (row?.classList.contains("end") || row?.classList.contains("stop")) matViaEnd(map, X); else matVia(map, X, +via.dataset.mfvia); return; }
  const f = t.closest("[data-mfshipfrom]"), to = t.closest("[data-mfshipto]");
  if (!f && !to) return;
  const c = matCfg(map), n = +(f || to).dataset[f ? "mfshipfrom" : "mfshipto"];
  if (!c.ships?.[n]) return;
  c.ships[n][f ? "from" : "to"] = t.value; matSave(map, c);
});
/* 배치도를 다시 그리면(render) 재료 흐름도 다시 입힌다 · 두 배치도에 손잡이를 단다 */
(() => {
  const orig = LayoutMap.prototype.render;
  LayoutMap.prototype.render = function (...a) { const r = orig.apply(this, a); if (this.mf?.on) matPaint(this); return r; };
  matBind(SCMAP); matBind(FVMAP);
  matState(SCMAP).on = lsGet("gx_sc_mf") !== "0";               // 래더 만들기 창은 기본으로 재료 흐름을 보인다
  setInterval(() => {                                          // 장면이 바뀌면 다시 읽는다
    for (const map of [SCMAP, FVMAP]) {
      const s = matState(map); if (!s.on || !map.L) continue;
      if (s.path !== matPathOf(map) || !$(".mflow", map.svg)) { matLoad(map, s.path !== matPathOf(map)); continue; }
      if (s.data && !s.busy && !s.edit) window.pywebview.api.mat_flow_stamp(s.path || null).then((t) => { if (t && s.data && t !== s.data.stamp) matLoad(map, true); }).catch(() => {});
    }
  }, 1500);
})();
