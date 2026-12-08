/* 래더 문서(격자) · 그리기 · 키보드 편집 — GX Works2처럼.
   파이썬(_project_json의 blocks)이 회로마다 격자를 준다: rows[y].cells[x] = null | {t:"h"} | {t:"c",op,args,w,i} | {t:"x"},
   rows[y].out = {op,args,i}, v = [[x,y]…](x칸 왼쪽 경계에서 y줄↔y+1줄 세로선). 설명문·포인터 블록은 글 한 줄(text).
   모니터 모드(읽기): 화살표로 커서, Shift+Enter = 비트 ON/OFF.   쓰기 모드(F2): F5~F9·글자 입력으로 고치고 F4(변환)로 시뮬레이터에 적용.
   고친 블록은 dirty(회색) — 변환 때 그 블록만 파이썬(ladedit.compile_grid)이 명령으로 바꾸고, 나머지는 원래 명령 그대로 둔다. */
const L = { doc: null, of: null, cur: { b: 0, y: 0, x: 0 }, mode: "read", undo: [], redo: [], geo: [], changed: false, dim: null, anchor: null, clip: null };
const BIT_RE = /^(X|Y|M|L|B|F|SM|V|S)[0-9A-F]+$/i;
const CONTACT_RE = /^(LD|AND|OR)(I|P|F|PI|FI)?$|^(ANI|ORI)$/;
const INLINE_RE = /^(INV|MEP|MEF|EGP|EGF)$/;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

function buildDoc(pr) {
  L.of = pr; L.undo = []; L.redo = []; L.changed = false; L.anchor = null;
  L.doc = { cols: pr.grid_cols, blocks: JSON.parse(JSON.stringify(pr.blocks || [])) };
  clampCur();
}
const curBlock = () => L.doc.blocks[L.cur.b];
const blockRows = (blk) => (blk.grid ? blk.grid.rows.length : 1);
const emptyRow = () => ({ cells: Array(L.doc.cols).fill(null), out: null });
const newBlock = () => ({ kind: "rung", first: null, n: 0, dirty: true, grid: { cols: L.doc.cols, rows: [emptyRow()], v: [] } });
function elemStart(row, x) { while (x > 0 && row.cells[x]?.t === "x") x--; return x; }
function clampCur() {
  const c = L.cur, d = L.doc;
  if (!d || !d.blocks.length) return;
  c.b = clamp(c.b, 0, d.blocks.length - 1);
  const blk = d.blocks[c.b];
  c.y = clamp(c.y, 0, blockRows(blk) - 1);
  c.x = clamp(c.x, 0, d.cols);
  if (blk.grid && c.x < d.cols) c.x = elemStart(blk.grid.rows[c.y], c.x);
}

/* ---------------- FB 접기 ----------------
   레이블·FB를 쓰는 .gxw는 앱이 FB 본문을 부르는 자리마다 펼친다(gxw_ladder/fbflat.py) — 그 사이를 설명문 "FB fb (inst) - 본문" … "FB fb (inst) - 출력"이 감싼다.
   사용자: "fb는 앱에서 폈다 접었다 할 수 있게". 기본은 접힘(인쇄본처럼 FB 상자 하나), 본문 줄을 누르면 펼침/접힘, 펼친 인스턴스는 localStorage gx_fb_open.
   접힌 블록은 그리지 않고(높이 0) 커서가 건너뛴다 — 찾기·장치로 가기가 접힌 곳을 가리키면 저절로 펼친다. 실행·변환에는 아무 영향이 없다(보기만). */
const FB_HEAD = /^FB (\S+) \((\S+)\) - 본문$/, FB_TAIL = /^FB (\S+) \((\S+)\) - 출력$/, FB_IN = /^FB (\S+) \((\S+)\) - 입력$/;
/* FB 상자(사용자: "gxworks2처럼 fb라도 입출력 연결점을 보여 줄 수 있도록, 펼쳤을 때 fb 부분에 옅은 색깔 차이를") —
   app.py가 보내는 P.proj.fbcalls[인스턴스] = {fb, ins: [[핀, [이어진 것]]], outs} (gxw_ladder/fbflat.py가 핀 연결을 읽음)로
   '- 입력' 표시 자리에 상자를 그린다: 왼쪽 = 핀에 들어가는 접점·값, 오른쪽 = 핀에서 나가는 코일·값, 위 = 인스턴스 이름. 상자를 누르면 본문 펼침/접힘.
   펼치면 본문 회로 뒤에 옅은 바탕(.fb-bg)과 끝 줄. '- 입력'·'- 출력' 설명문 줄은 상자가 대신한다. */
const FB_PIN_H = 48, FB_TOP = 34;
const fbIsBit = (d) => /^\/?(X|Y|M|L|B|F|SM|SB|V|S)[0-9A-F]+$/i.test(d);
function fbBoxH(call) { return FB_TOP + Math.max(1, call.ins.length, call.outs.length) * FB_PIN_H + 12; }
function fbDrawBox(g, fh, call, y0, fullR) {
  const open = FBV.open.has(fh.key), n = Math.max(1, call.ins.length, call.outs.length);
  const bx = LEFT + 3 * CW, bw = Math.max(3 * CW, 180), top = y0 + FB_TOP - 8, h = n * FB_PIN_H + 12;
  const pinY = (k) => top + 10 + FB_PIN_H * k + FB_PIN_H / 2;
  const R = Math.max(fullR, bx + bw + 3 * CW);
  const hd = svgEl("g", { class: "fb-head", "data-fb": fh.key });     // 상자 · 제목만 누르면 펼침/접힘(접점·코일은 보통 래더처럼) — 먼저 그려야 핀 글이 상자 위에 보인다
  hd.append(svgEl("rect", { class: "fb-rect" + (open ? " open" : ""), x: bx, y: top, width: bw, height: h, rx: 2 }));
  hd.append(svgEl("text", { class: "fb-inst", x: bx + bw / 2, y: top - 4, "text-anchor": "middle" }, fh.key));
  hd.append(svgEl("text", { class: "fb-txt", x: LEFT + 6, y: y0 + 14 }, `${open ? "▼" : "▶"} FB ${fh.fb} — 본문 회로 ${fh.n}개 · ${open ? "눌러서 접기" : "눌러서 펼치기"}`));
  hd.append(svgEl("rect", { class: "rung-hit", x: LEFT, y: y0, width: 360, height: 20, opacity: 0 }));
  g.append(hd);
  call.ins.forEach(([pin, src], k) => {
    const y = pinY(k);
    const bits = src.filter(fbIsBit), words = src.filter((s) => !fbIsBit(s));
    if (bits.length && !words.length) {                     // 접점(여럿이면 차례로) → 핀
      bits.slice(0, 2).forEach((d, j) => g.append(drawContact({ op: d.startsWith("/") ? "LDI" : "LD", args: [d.replace(/^\//, "")] }, null, LEFT + j * CW, y, 1)));
      const x0 = LEFT + Math.min(bits.length, 2) * CW;
      g.append(svgEl("line", { class: "wire", x1: x0, y1: y, x2: bx, y2: y }));
    } else {                                                // 값(장치·상수)이 핀으로 들어간다 — 모선에는 잇지 않는다
      const txt = src.join(" · ") || "—";
      g.append(svgEl("line", { class: "wire", x1: bx - 1.3 * CW, y1: y, x2: bx, y2: y }));
      g.append(svgEl("text", { class: "op fb-val", x: bx - 1.3 * CW - 6, y: y + TXT_DY, "text-anchor": "end" }, fit(txt, 2 * CW)));
      const m = mval(src[0] || "", bx - 1.3 * CW - 6, y + MVAL_DY, "end"); if (m) g.append(m);
    }
    g.append(svgEl("text", { class: "fb-pin", x: bx + 8, y: y + 4 }, fit(pin, bw / 2 - 10)));
  });
  call.outs.forEach(([pin, dst], k) => {
    const y = pinY(k), d = dst[0] || "";
    g.append(svgEl("text", { class: "fb-pin", x: bx + bw - 8, y: y + 4, "text-anchor": "end" }, fit(pin, bw / 2 - 10)));
    if (fbIsBit(d)) g.append(drawOutput({ op: "OUT", args: [d] }, null, bx + bw, R, y));
    else {
      g.append(svgEl("line", { class: "wire", x1: bx + bw, y1: y, x2: bx + bw + 1.3 * CW, y2: y }));
      g.append(svgEl("text", { class: "op fb-val", x: bx + bw + 1.3 * CW + 6, y: y + TXT_DY }, fit(d, 2 * CW)));
      const m = mval(d, bx + bw + 1.3 * CW + 6, y + MVAL_DY, "start"); if (m) g.append(m);
    }
  });
  return { h: FB_TOP + h + 4, R };
}
const FBV = { open: new Set(JSON.parse(lsGet("gx_fb_open") || "[]")), hidden: [], head: [] };
function fbScan() {
  const blocks = L.doc?.blocks || [];
  FBV.hidden = new Array(blocks.length).fill(null); FBV.head = new Array(blocks.length).fill(null);
  FBV.mark = new Array(blocks.length).fill(null);          // '- 입력'·'- 출력' 설명문 줄(상자가 대신한다) · 입력 핀 회로(상수 넣기 — 상자에 보이므로 접으면 숨김)
  const calls = P.proj?.fbcalls || {};
  let pre = null;
  const stack = [];                                       // FB 안에서 또 FB를 부르면(겹친 FB) 바깥 것이 접히면 안쪽도 같이 숨는다
  blocks.forEach((blk, b) => {
    const t = blk.kind === "note" ? noteText(blk.text) : "";
    const h = t.match(FB_HEAD), e = t.match(FB_TAIL), i = t.match(FB_IN);
    if (i && calls[i[2]]) { FBV.mark[b] = { key: i[2], what: "in" }; pre = i[2]; if (stack.length) FBV.hidden[b] = (stack.find((s) => !FBV.open.has(s.key)) || stack[stack.length - 1]).key; return; }
    if (pre && !h && blk.grid) FBV.mark[b] = { key: pre, what: "pre" };
    if (h) pre = null;
    if (e && calls[e[2]]) FBV.mark[b] = { key: e[2], what: "out" };
    const shut = stack.find((s) => !FBV.open.has(s.key)) || stack[stack.length - 1];
    if (h) {
      if (stack.length) { FBV.hidden[b] = shut.key; stack.forEach((s) => s.n++); }
      const cur = { key: h[2], fb: h[1], at: b, n: 0 }; FBV.head[b] = cur; stack.push(cur); return;
    }
    if (e && stack.length) { stack.pop(); if (stack.length) FBV.hidden[b] = (stack.find((s) => !FBV.open.has(s.key)) || stack[stack.length - 1]).key; return; }
    if (stack.length) { FBV.hidden[b] = shut.key; if (blk.grid) stack.forEach((s) => s.n++); }
  });
}
const fbHidden = (b) => { const k = FBV.hidden[b]; return k != null && !FBV.open.has(k); };
function fbSet(key, open) {
  if (open) FBV.open.add(key); else FBV.open.delete(key);
  lsSet("gx_fb_open", JSON.stringify([...FBV.open]));
}
function fbToggle(key, open) {
  fbSet(key, open ?? !FBV.open.has(key));
  drawLadder();
}
function fbAll(open) {
  for (const h of FBV.head) if (h) fbSet(h.key, open);
  drawLadder();
}

/* ---------------- 그리기 ---------------- */
function drawLadder() {
  const svg = $("#ladder"), pr = P.proj;
  $("#ladderEmpty").hidden = !!pr; svg.toggleAttribute("hidden", !pr);
  svg.innerHTML = ""; FIND.els = null;
  if (!pr) { L.doc = null; L.of = null; paintLMode(); return; }
  if (L.of !== pr) buildDoc(pr);
  const doc = L.doc, cols = doc.cols;
  /* 화면 폭에 맞춘 배치(사용자: "레더를 좀 화면에 상식적으로 맞게 배치", "화면을 줄이면 responsive하게"): 오른쪽 모선(railR)은 늘 보이는 폭 안에 하나,
     한 줄에 안 들어가는 회로는 GX Works2처럼 다음 줄로 접는다(ldBands). 칸 폭은 회로마다 내용만큼(ldColW), 쓰기 모드는 칸을 놓아야 하니 화면에 드는 만큼 빈 칸을 남긴다. */
  const railR = ldFit(), outX = railR - OUTC * CW, W = railR + 24;
  L.dim = { outX, railR, cols };
  L.geo = [];
  const fullR = railR;                                     // 설명문·포인터 줄의 폭
  let y0 = TOPPAD;
  fbScan();
  doc.blocks.forEach((blk, b) => {
    const mk = FBV.mark[b];
    const skip = fbHidden(b) || (mk && (mk.what === "in" || !FBV.open.has(mk.key)));     // '- 입력' 줄은 늘 상자가 대신 · 입력 핀 회로와 끝 줄은 펼쳤을 때만
    if (skip) { L.geo.push({ y0, rh: 0, rows: blockRows(blk), used: cols, outX: fullR - OUTC * CW, railR: fullR, hidden: true }); return; }
    const g = svgEl("g", { class: "rung" + (blk.dirty ? " dirty" : ""), "data-b": b, "data-first": blk.first ?? "" });
    const fh = FBV.head[b], call = fh && (P.proj?.fbcalls || {})[fh.key];
    if (FBV.hidden[b] != null || mk?.what === "pre") {      // 펼친 FB의 안쪽: 옅은 바탕으로 구분
      const hh = blk.grid ? blk.grid.rows.length * RH : (blk.kind === "note" ? STMT_H : 24);
      g.append(svgEl("rect", { class: "fb-bg", x: LEFT + 1, y: y0, width: fullR - LEFT - 2, height: hh }));
    }
    if (mk?.what === "out") {                              // 펼친 FB의 끝 줄
      g.append(svgEl("rect", { class: "fb-bg", x: LEFT + 1, y: y0, width: fullR - LEFT - 2, height: STMT_H }));
      g.append(svgEl("text", { class: "fb-end", x: LEFT + 8, y: y0 + 14 }, `└ FB ${noteText(blk.text).match(FB_TAIL)[1]} (${mk.key}) 끝`));
      L.geo.push({ y0, rh: STMT_H, rows: 1, used: cols, outX: fullR - OUTC * CW, railR: fullR }); svg.append(g); y0 += STMT_H; return;
    }
    if (fh && call) {                                      // GX Works2처럼 FB 상자: 입출력 연결점 + 누르면 본문 펼침/접힘
      const r = fbDrawBox(g, fh, call, y0, fullR);
      L.geo.push({ y0, rh: r.h, rows: 1, used: cols, outX: fullR - OUTC * CW, railR: fullR }); svg.append(g); y0 += r.h; return;
    }
    if (fh) {                                              // FB 본문 머리: 누르면 펼침/접힘
      const open = FBV.open.has(fh.key), h = STMT_H + 6;
      g.classList.add("fb-head"); g.dataset.fb = fh.key;
      g.append(svgEl("rect", { class: "rung-hit fb-box" + (open ? " open" : ""), x: LEFT + 4, y: y0 + 2, width: Math.min(fullR - LEFT - 8, 520), height: h - 4, rx: 3 }));
      g.append(svgEl("text", { class: "fb-txt", x: LEFT + 12, y: y0 + 16 },
        `${open ? "▼" : "▶"} FB ${fh.fb} (${fh.key}) — 본문 회로 ${fh.n}개 ${open ? "· 눌러서 접기" : "· 눌러서 펼치기"}`));
      L.geo.push({ y0, rh: h, rows: 1, used: cols, outX: fullR - OUTC * CW, railR: fullR }); svg.append(g); y0 += h; return;
    }
    if (!blk.grid) {                                       // 회로 설명문(초록) · 포인터 P10
      const h = blk.kind === "note" ? STMT_H : 24;
      g.append(svgEl("rect", { class: "rung-hit", x: LEFT, y: y0, width: fullR - LEFT, height: h }));
      if (blk.kind === "note") g.append(svgEl("text", { class: "stmt", x: LEFT + 8, y: y0 + 14 }, noteText(blk.text)));
      else g.append(svgEl("text", { class: "label-txt", x: LEFT - 8, y: y0 + 16, "text-anchor": "end" }, blk.text.replace(/:$/, "")));
      L.geo.push({ y0, rh: h, rows: 1, used: cols, outX: fullR - OUTC * CW, railR: fullR }); svg.append(g); y0 += h; return;
    }
    const rows = blk.grid.rows, { bands, h } = ldBands(blk, y0, railR);
    g.append(svgEl("rect", { class: "rung-hit", x: LEFT, y: y0, width: railR - LEFT, height: h }));
    g.append(svgEl("text", { class: "step", x: LEFT - 8, y: y0 + RH * MID + 4, "text-anchor": "end" }, blk.dirty ? "*" : blk.step ?? blk.first));
    bands.forEach((bd, k) => {
      const midY = (y) => bd.ys.get(y) + RH * MID, wire = (x1, y1, x2, y2) => svgEl("line", { class: "wire", x1, y1, x2, y2 });
      const turn = (x, y, t) => g.append(svgEl("text", { class: "ld-turn", x, y: y + 4, "text-anchor": "middle" }, t));
      for (const y of bd.ys.keys()) {
        const row = rows[y], yy = midY(y);
        let lastEl = 0;
        row.cells.forEach((c, x) => { if (c && c.t !== "h") lastEl = x + 1; });
        if (k && (bd.s >= cols ? row.out : row.cells[bd.s])) { g.append(wire(LEFT + 20, yy, bd.X(bd.s), yy)); turn(LEFT + 11, yy, "↳" + (y + 1)); }   // 위 줄에서 이어짐
        for (let x = bd.s; x < bd.e; x++) {
          const c = row.cells[x];
          if (!c) continue;
          if (c.t === "h") {
            const feed = row.out && x >= lastEl && !blk.dirty;
            const ln = svgEl("line", { class: "wire" + (feed ? " feed" : ""), x1: bd.X(x), y1: yy, x2: bd.X(x + 1), y2: yy });
            if (feed) ln.dataset.coil = row.out.i;
            g.append(ln);
          } else if (c.t === "c") g.append(drawContact({ op: c.op, args: c.args }, blk.dirty ? null : c.i, bd.X(x), yy, c.w || 1, bd.X(x + (c.w || 1)) - bd.X(x)));
        }
        if (bd.last) { if (row.out) g.append(drawOutput({ op: row.out.op, args: row.out.args, known: !row.out.op.startsWith("?") }, blk.dirty ? null : row.out.i, outX, railR, yy)); }
        else if (bd.e >= cols ? row.out : row.cells[bd.e]) { g.append(wire(bd.X(bd.e), yy, railR - 22, yy)); turn(railR - 11, yy, (y + 1) + "↵"); }      // 다음 줄로 이어짐
      }
      for (const [x, y] of blk.grid.v) if (x > bd.s && x <= bd.e) g.append(wire(bd.X(x), midY(y), bd.X(x), midY(y + 1)));
    });
    for (const e of blk.errors || []) g.append(svgEl("text", { class: "bad-txt", x: LEFT + 6, y: y0 + h - 4 }, "⚠ " + e));
    L.geo.push({ y0, rh: h, rows: 1, bands, outX, railR }); svg.append(g); y0 += h;
  });
  svg.prepend(svgEl("line", { class: "rail", x1: LEFT, y1: 0, x2: LEFT, y2: y0 + TOPPAD }));
  svg.append(svgEl("line", { class: "rail", x1: railR, y1: 0, x2: railR, y2: y0 + TOPPAD }));
  svg.setAttribute("viewBox", `0 0 ${W} ${y0 + TOPPAD * 2}`);
  applyZoom(W, y0 + TOPPAD * 2);
  markSelected();
  paintLMode();
  if (P.state) paintState();
  refreshFind();
  if (typeof rnPaint === "function") rnPaint();
}
/* 보이는 폭 → 오른쪽 모선의 자리(래더 좌표). 넓은 화면은 조금 키워 채우고(1.5배까지) 좁으면 조금 줄인다(L.fit — 확대 %와 곱함) */
function ldFit() {
  const cw = $("#ladderWrap").clientWidth;
  if (cw) L.vw = cw;
  const vw = (L.vw || 1000) - (typeof rnWidth === "function" ? rnWidth() : 0);      // 오른쪽에 회로 설명 칸(rungnote.js)을 켰으면 그만큼 비운다
  L.fit = vw >= 1000 ? Math.min(1.5, vw / 1000) : Math.max(0.65, Math.min(1, vw / 800));
  return clamp(Math.floor(vw / (L.fit * P.zoom)) - 26, LEFT + 9 * CW, 1250);
}
/* 칸마다의 폭: 접점 = CW, 비교 접점(3칸) = 칸마다 54, 선만 있는 칸 = 18 · 마지막 접점 뒤는 0(출력까지 늘어나는 선) */
function ldColW(blk, railR) {
  const cols = L.doc.cols, w = Array(cols).fill(0), write = L.mode !== "read" || blk.dirty;
  let u = 1;
  for (const row of blk.grid.rows) row.cells.forEach((c, x) => {
    if (!c || c.t === "h") return;
    u = Math.max(u, x + 1);
    if (c.t === "c") for (let k = 0; k < (c.w || 1); k++) w[x + k] = Math.max(w[x + k] || 0, (c.w || 1) > 1 ? 54 : CW);
  });
  for (const [x] of blk.grid.v) u = Math.max(u, x);
  if (write) u = Math.max(u + 1, Math.floor((railR - OUTC * CW - LEFT - 20) / CW));
  u = Math.min(cols, u);
  for (let x = 0; x < u; x++) w[x] = write ? CW : w[x] || 18;
  return { w, u };
}
/* 회로를 화면 폭에 맞는 줄(band)들로: {s, e(칸 범위), X(칸 → x), ys(행 → 위쪽 y), last} */
function ldBands(blk, y0, railR) {
  const { w, u } = ldColW(blk, railR), cols = L.doc.cols, rows = blk.grid.rows, outX = railR - OUTC * CW;
  const bands = [];
  let s = 0, top = y0;
  for (;;) {
    const x0 = s ? LEFT + 30 : LEFT, sum = (e) => { let t = 0; for (let x = s; x < e; x++) t += w[x]; return t; };
    let last = x0 + sum(u) + 16 <= outX, e = cols;
    if (!last) {
      const okCut = (c) => !rows.some((r) => r.cells[c]?.t === "x");
      let c = Math.max(s + 1, u - 1);                      // 출력 앞에 접점 하나는 같이 내려간다
      while (c > s + 1 && (x0 + sum(c) > railR - 34 || !okCut(c))) c--;
      if (c <= s + 1) { c = s + 1; while (c < u && !okCut(c)) c++; }
      e = Math.min(c, cols);
    }
    const xs = [x0];
    for (let x = s; x < e; x++) xs.push(xs[xs.length - 1] + w[x]);
    if (last) { const a = xs[u - s], n = cols - u; for (let x = u; x <= cols; x++) xs[x - s] = n ? a + (outX - a) * (x - u) / n : outX; }
    const a = s, X = (x) => xs[clamp(x - a, 0, xs.length - 1)], need = new Set();
    rows.forEach((r, y) => { if ((last && r.out) || r.cells.slice(s, e).some(Boolean)) need.add(y); });
    for (const [x, y] of blk.grid.v) if (x > s && x <= e) { need.add(y); need.add(y + 1); }
    if (!need.size || L.mode !== "read" || blk.dirty) rows.forEach((_, y) => need.add(y));
    const ys = new Map();
    for (const y of [...need].sort((a, b) => a - b)) { ys.set(y, top); top += RH; }
    bands.push({ s, e, X, ys, last });
    if (last) break;
    s = e;
  }
  return { bands, h: top - y0 };
}
/* 칸 (b, y, x)의 네모 — x = cols면 출력 칸 */
function cellRect(b, y, x, w = 1) {
  const geo = L.geo[b], out = x >= L.dim.cols, bs = geo.bands;
  const bd = out ? bs[bs.length - 1] : bs.find((k) => x >= k.s && x < k.e) || bs[bs.length - 1];
  const x0 = out ? geo.outX : bd.X(x), x1 = out ? geo.railR : bd.X(Math.min(x + w, bd.e));
  return { x: x0 + 1, y: (bd.ys.get(y) ?? [...bd.ys.values()][0]) + 1, width: Math.max(6, x1 - x0 - 2), height: CELL_UP + CELL_DN };
}
/* 폭이 바뀌면(창 크기 · 해설 칸 · 코드 창 · 확대) 다시 배치 — 보던 회로를 그 자리에 */
function ldRelayout() {
  if (!L.doc || !P.proj) return;
  const wrap = $("#ladderWrap"), k = (+$("#ladder").getAttribute("width") || 1) / (+$("#ladder").dataset.w || 1), top = wrap.scrollTop / k;
  const b = Math.max(0, L.geo.findIndex((g) => !g.hidden && g.y0 + g.rh > top));
  const off = top - (L.geo[b]?.y0 || 0);
  drawLadder();
  if (L.geo[b]) wrap.scrollTop = (L.geo[b].y0 + Math.min(off, L.geo[b].rh)) * P.zoom * L.fit;
}
let ldTimer = 0;
new ResizeObserver(() => {
  const cw = $("#ladderWrap").clientWidth;
  if (!cw || Math.abs(cw - (L.vw || 0)) < 2) return;
  clearTimeout(ldTimer); ldTimer = setTimeout(ldRelayout, 80);
}).observe($("#ladderWrap"));
const noteText = (t) => t.replace(/^NOTE\s*/i, "").replace(/^"|"$/g, "");

function markSelected(scroll = false) {
  $$("#ladder .rung").forEach((g) => g.classList.toggle("sel", g.dataset.first !== "" && +g.dataset.first === P.sel));
  $("#askRung").disabled = P.sel == null;
  if (typeof tutorButtons === "function") tutorButtons();
  if (typeof codeSync === "function") codeSync();
  $("#ladder .cursor")?.remove();
  $$("#ladder .selbox").forEach((r) => r.remove());
  if (!L.doc || !L.dim) return;
  clampCur();
  const s = selRange();
  if (s) {
    const box = (x, y, w, h) => $("#ladder").append(svgEl("rect", { class: "selbox", x, y, width: w, height: h }));
    if (s.blocks) for (let k = s.blocks[0]; k <= s.blocks[1]; k++) { const g = L.geo[k]; if (g) box(LEFT, g.y0, g.railR - LEFT, g.rh * g.rows); }
    else for (let y = s.y1; y <= s.y2; y++) for (let x = s.x1; x <= Math.min(s.x2, L.dim.cols); x++) {
      if (L.doc.blocks[s.b].grid?.rows[y]?.cells[x]?.t === "x") continue;
      const c = cellRect(s.b, y, x, L.doc.blocks[s.b].grid?.rows[y]?.cells[x]?.w || 1); box(c.x - 1, c.y, c.width + 2, c.height);
    }
  }
  const { b, y, x } = L.cur, geo = L.geo[b], blk = L.doc.blocks[b], d = L.dim;
  if (!geo) return;
  let r;
  if (!blk.grid) r = { x: LEFT + 1, y: geo.y0 + 1, width: geo.railR - LEFT - 2, height: Math.max(0, geo.rh - 2) };
  else if (!geo.bands) return;
  else r = cellRect(b, y, x, x >= d.cols ? 1 : blk.grid.rows[y].cells[x]?.w || 1);
  const rect = svgEl("rect", { class: "cursor", ...r });
  $("#ladder").append(rect);
  if (scroll) rect.scrollIntoView({ block: "nearest", inline: "nearest" });
}
function setCur(b, y, x, scroll = true, extend = false) {
  if (L.doc && fbHidden(b)) { for (let n = 0; n < 8 && fbHidden(b); n++) { fbSet(FBV.hidden[b], true); fbScan(); } L.cur = { b, y, x }; drawLadder(); }   // 겹친 FB는 바깥부터 차례로     // 접힌 FB 안을 가리키면 펼친다(찾기·장치로 가기)
  if (extend) L.anchor ||= { ...L.cur }; else L.anchor = null;         // Shift+화살표·Shift+클릭 = 범위 선택
  L.cur = { b, y, x }; clampCur();
  const blk = curBlock();
  P.sel = blk && !blk.dirty && blk.first != null ? blk.first : null;
  markSelected(scroll);
}
/* 명령 번호 i가 그려진 칸으로 커서 (장치 찾기) */
function curToInstr(i) {
  const d = L.doc;
  if (!d) return;
  for (let b = 0; b < d.blocks.length; b++) {
    const blk = d.blocks[b];
    if (blk.dirty || blk.first == null || i < blk.first || i >= blk.first + blk.n) continue;
    if (!blk.grid) return setCur(b, 0, 0);
    for (let y = 0; y < blk.grid.rows.length; y++) {
      const row = blk.grid.rows[y];
      if (row.out?.i === i) return setCur(b, y, d.cols);
      const x = row.cells.findIndex((c) => c?.i === i);
      if (x >= 0) return setCur(b, y, x);
    }
  }
}

/* ---------------- 마우스: 클릭 = 커서 · 더블클릭 = 비트 ON/OFF(모니터) / 회로 입력(쓰기) ---------------- */
function cellFromEvent(e) {
  const g = e.target.closest(".rung");
  if (!g || !L.dim) return null;
  const svg = $("#ladder"), pt = svg.createSVGPoint();
  pt.x = e.clientX; pt.y = e.clientY;
  const p = pt.matrixTransform(svg.getScreenCTM().inverse());
  const b = +g.dataset.b, geo = L.geo[b];
  if (!geo.bands) return { b, y: 0, x: 0 };
  let hit = null;
  for (const bd of geo.bands) for (const [y, t] of bd.ys) { const d = p.y < t ? t - p.y : Math.max(0, p.y - t - RH); if (!hit || d < hit.d) hit = { bd, y, d }; }
  const { bd, y } = hit;
  let x = bd.s;
  if (bd.last && p.x >= geo.outX) x = L.dim.cols; else while (x < bd.e - 1 && p.x >= bd.X(x + 1)) x++;
  return { b, y, x };
}
$("#ladder").addEventListener("click", (e) => {
  const fh = e.target.closest(".fb-head");
  if (fh) { fbToggle(fh.dataset.fb); return; }
  const c = cellFromEvent(e);
  if (!c) return;
  if (typing(document.activeElement)) document.activeElement.blur();
  setCur(c.b, c.y, c.x, false, e.shiftKey);
});
$("#ladder").addEventListener("dblclick", (e) => {
  const c = cellFromEvent(e);
  if (!c) return;
  setCur(c.b, c.y, c.x, false);
  if (L.mode === "write") openEntry(null); else toggleAtCursor(true);
});
function elemAtCursor() {
  const blk = curBlock();
  if (!blk?.grid) return null;
  const row = blk.grid.rows[L.cur.y];
  if (L.cur.x >= L.doc.cols) return row.out;
  const c = row.cells[L.cur.x];
  return c?.t === "c" ? c : null;
}
async function toggleAtCursor(quiet = false) {
  if (!L.doc) return;
  const el = elemAtCursor(), dev = el?.args?.[0];
  if (!dev || !BIT_RE.test(dev) || (el.t !== "c" && !/^(OUT|SET|RST|PLS|PLF|FF)$/.test(el.op))) { if (!quiet) toast("커서 자리에 ON/OFF 할 비트 장치가 없습니다"); return; }
  await api("plc_write", dev, !P.state?.bits?.[dev]);
  pollState(true);
}

/* ---------------- 찾기 (Ctrl+F) ----------------
   장치(이름이 정확히 같은 것), 명령(INCP 앞부분), 디바이스 코멘트 이름(글 일부). 찾기 칸에서 Enter = 다음, Shift+Enter = 이전(끝에서 처음으로).
   F3은 GX Works2처럼 모니터 모드라 쓰지 않는다. 찾은 곳 = 빨간 글, 지금 곳 = 커서, 칸 오른쪽에 n/m */
const FIND = { q: "", hits: [], k: -1, els: null, done: null, cur: null, timer: 0 };
/* 명령 번호 → 그려진 요소들. 다시 그릴 때까지 기억한다 — 예전엔 글자를 칠 때마다 명령 수천 개를 하나씩 래더 전체에서 찾아(querySelector) 버벅거렸다 */
function findEls() {
  if (FIND.els) return FIND.els;
  FIND.els = new Map();
  for (const el of $$("#ladder .el[data-i]")) { const i = el.dataset.i; if (i === "") continue; if (FIND.els.has(+i)) FIND.els.get(+i).push(el); else FIND.els.set(+i, [el]); }
  return FIND.els;
}
/* 장치는 이름이 정확히 같을 때만(X1은 X10·X1A를 찾지 않음). 앞의 0은 무시: X01 = X1 */
const devKey = (a) => a.toUpperCase().replace(/^([A-Z]+)0*([0-9A-F]+)$/, "$1$2");
/* 래더·명령 목록 찾기가 같이 쓰는 맞춤 규칙 (q는 대문자, dq = devKey(q)) */
const insMatch = (ins, q, dq) => ins.args.some((a) => devKey(a) === dq || devName(a).toUpperCase().includes(q)) || ins.op.toUpperCase().startsWith(q);
function findHits(q) {
  if (!q || !P.proj) return [];
  const hits = [], dq = devKey(q), els = findEls();
  P.proj.instructions.forEach((ins, i) => {
    if (ins.kind === "note" || !els.has(i)) return;
    if (insMatch(ins, q, dq)) hits.push(i);
  });
  return hits;
}
function paintFind() {
  if (FIND.done !== FIND.hits) findMarks();
  const now = FIND.k >= 0 ? findEls().get(FIND.hits[FIND.k]) || [] : [];
  for (const el of FIND.cur || []) el.classList.remove("found-cur");
  for (const el of now) el.classList.add("found-cur");
  FIND.cur = now;
  const c = $("#ldFindCount");
  c.hidden = !FIND.q;
  c.textContent = !FIND.hits.length ? "0/0" : FIND.k < 0 ? `${FIND.hits.length}개` : `${FIND.k + 1}/${FIND.hits.length}`;
  c.classList.toggle("none", !!FIND.q && !FIND.hits.length);
}
/* 찾은 말에 노란 바탕(지금 곳은 주황): 래더의 장치·명령·주석 글 바로 뒤에 네모를 깐다(주석은 그 낱말만, 잘려서 안 보이면 주석 전체) · 오른쪽 회로 설명의 같은 낱말도 */
function findMarks() {
  FIND.done = FIND.hits;
  $$("#ladder .find-bg").forEach((r) => r.remove());
  $$("#ladder .el.found").forEach((el) => el.classList.remove("found"));
  const q = FIND.q, dq = devKey(q), els = findEls(), put = [];
  for (const i of FIND.hits) for (const el of els.get(i) || []) {
    el.classList.add("found");
    const texts = [...el.querySelectorAll("text.dev, text.op, text.mn, text.cmt")], args = P.proj.instructions[i].args, named = args.some((a) => devName(a).toUpperCase().includes(q));
    for (const t of texts) {
      const s = t.textContent.toUpperCase(), c = t.classList;
      if (c.contains("cmt")) { if (named) put.push([t, s.indexOf(q)]); } else if (c.contains("mn")) { if (s.startsWith(q)) put.push([t, -1]); } else if (devKey(s) === dq || devName(t.textContent).toUpperCase().includes(q)) put.push([t, -1]);
    }
  }
  const box = put.map(([t, at]) => {                          // 자리를 모두 잰 뒤에 한꺼번에 넣는다(재고 넣고를 되풀이하면 느리다)
    const b = t.getBBox(); if (at < 0) return b;
    const x1 = t.getStartPositionOfChar(at).x, x2 = t.getEndPositionOfChar(at + q.length - 1).x;
    return { x: x1, y: b.y, width: x2 - x1, height: b.height };
  });
  put.forEach(([t], k) => { const b = box[k]; if (b.width) t.before(svgEl("rect", { class: "find-bg", x: b.x - 2, y: b.y, width: b.width + 4, height: b.height, rx: 2 })); });
  findNotes();
}
function findNotes() {
  if (!window.CSS?.highlights) return;
  CSS.highlights.delete("ld-find");
  const q = FIND.q, box = $("#rungNotes"); if (!q || !box || box.hidden || $("#ldFindBox").hidden) return;
  const ranges = [], w = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
  for (let n; (n = w.nextNode());) { const s = n.data.toUpperCase(); for (let k = s.indexOf(q); k >= 0; k = s.indexOf(q, k + q.length)) { const r = new Range(); r.setStart(n, k); r.setEnd(n, k + q.length); ranges.push(r); } }
  if (ranges.length) CSS.highlights.set("ld-find", new Highlight(...ranges));
}
function findGo(dir) {          // dir: 0 = 커서 자리부터 첫 곳, 1 = 다음, -1 = 이전
  clearTimeout(FIND.timer);
  const q = $("#ldFind").value.trim().toUpperCase();
  if (q !== FIND.q) { FIND.q = q; FIND.hits = findHits(q); FIND.k = -1; }
  if (!FIND.hits.length) { paintFind(); return; }
  if (document.body.dataset.view !== "ladder") show("ladder");
  const n = FIND.hits.length;
  if (FIND.k < 0) {
    const from = (L.doc && elemAtCursor()?.i) ?? -1, before = FIND.hits.filter((i) => i < from).length;
    FIND.k = dir < 0 ? (before - 1 + n) % n : before % n;
  } else FIND.k = (FIND.k + (dir || 1) + n) % n;
  curToInstr(FIND.hits[FIND.k]);
  paintFind();
  findEls().get(FIND.hits[FIND.k])?.[0].scrollIntoView({ block: "center", inline: "nearest" });
}
/* 찾기 상자: Ctrl+F(또는 도구 모음의 돋보기)로 래더 화면 오른쪽 위에 뜬다. Esc·✕로 닫으면 찾은 표시도 지운다(글은 남겨 두어 다시 열면 그대로) */
function findFocus() {
  if (!P.proj) return;
  show("ladder");
  const box = $("#ldFindBox"), f = $("#ldFind");
  if (box.hidden) {
    box.hidden = false;
    if (f.value.trim()) { FIND.q = f.value.trim().toUpperCase(); refreshFind(); }
  }
  f.focus(); f.select();
}
function closeFind() {
  const box = $("#ldFindBox");
  if (box.hidden) return false;
  box.hidden = true; clearTimeout(FIND.timer);
  FIND.q = ""; FIND.hits = []; FIND.k = -1; paintFind();
  if (box.contains(document.activeElement)) document.activeElement.blur();
  return true;
}
$("#ldFindPrev").addEventListener("click", () => findGo(-1));
$("#ldFindNext").addEventListener("click", () => findGo(1));
$("#ldFindClose").addEventListener("click", closeFind);
$("#ldFindBox").addEventListener("mousedown", (e) => { if (e.target.closest("button")) e.preventDefault(); });   // 단추를 눌러도 입력칸 초점 유지
$("#findBtn").addEventListener("click", () => ($("#ldFindBox").hidden || document.body.dataset.view !== "ladder" ? findFocus() : closeFind()));
function refreshFind() {        // 다시 그린 뒤: 찾은 표시를 다시 칠한다
  if (!FIND.q) return;
  FIND.hits = findHits(FIND.q); FIND.k = L.doc ? FIND.hits.indexOf(elemAtCursor()?.i) : -1; paintFind();
}
$("#ldFind").addEventListener("input", (e) => {
  clearTimeout(FIND.timer);
  if (!e.target.value.trim()) { FIND.q = ""; FIND.k = -1; FIND.hits = []; paintFind(); return; }
  FIND.timer = setTimeout(() => { FIND.q = ""; FIND.k = -1; findGo(0); }, 160);      // 한글은 자모마다 불린다 — 치는 동안은 기다렸다 한 번만
});
$("#ldFind").addEventListener("keydown", (e) => {
  if (e.isComposing) return;
  if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeFind(); return; }
  if (e.key !== "Enter") return;
  e.preventDefault(); findGo(e.shiftKey ? -1 : 1);
});

/* ---------------- 모드 (GX Works2: F2 쓰기 · Shift+F2 읽기 · F3 모니터) ---------------- */
async function setLMode(m) {
  if (!P.proj) { toast("먼저 프로젝트를 여세요", true); return; }
  if (m === L.mode) return;
  if (m === "read" && L.changed && !(await convertLadder())) return;    // 변환 안 된 채로는 모니터로 못 감
  L.mode = m;
  drawLadder(); tabTitles(); renderMenubar();              // 모니터는 좁게, 쓰기는 격자 그대로 — 다시 그린다(drawLadder가 paintLMode를 부른다)
  if (m === "write") toast("쓰기 모드 — F5 a접점 · F6 b접점 · F7 코일 · F8 명령 · F9 가로선 · 글자를 치면 회로 입력 · F4 변환", false, 5000);
}
function paintLMode() {
  document.body.dataset.lmode = L.mode;
  const chip = $("#modeChip");
  chip.hidden = !P.proj;
  chip.textContent = L.mode === "write" ? (L.changed ? "쓰기 모드 · 미변환(F4)" : "쓰기 모드") : "모니터 모드";
  chip.classList.toggle("warn", L.mode === "write" && L.changed);
  $$("#ldTools [data-lk]").forEach((b) => b.classList.toggle("on", (b.dataset.lk === "f2" && L.mode === "write") || (b.dataset.lk === "f3" && L.mode === "read")));
  $("#runBtn").title = L.mode === "write" ? "PLC RUN / STOP (Ctrl+F5 — 쓰기 모드에서 F5는 a접점)" : "PLC RUN / STOP (F5)";
}
$("#modeChip").addEventListener("click", () => setLMode(L.mode === "write" ? "read" : "write"));

/* ---------------- 편집의 틀: 실행 취소 · 다시 그리기 ---------------- */
function edit(fn) {
  if (!L.doc) return false;
  if (L.mode !== "write") { toast("쓰기 모드(F2)에서 편집합니다 — 지금은 모니터 모드"); return false; }
  const snap = JSON.stringify({ doc: L.doc, cur: L.cur, changed: L.changed });
  if (fn() === false) { Object.assign(L, JSON.parse(snap)); return false; }
  L.undo.push(snap); if (L.undo.length > 200) L.undo.shift();
  L.redo = []; L.changed = true; L.anchor = null;
  drawLadder(); markSelected(true);
  return true;
}
function undoRedo(from, to) {
  if (L.mode !== "write" || !from.length) return;
  to.push(JSON.stringify({ doc: L.doc, cur: L.cur, changed: L.changed }));
  Object.assign(L, JSON.parse(from.pop())); L.anchor = null;
  drawLadder(); markSelected(true);
}
const fail = (msg) => { toast(msg, true, 4000); return false; };
const hasV = (g, x, y) => g.v.some(([a, b]) => a === x && b === y);
const addV = (g, x, y) => { if (x > 0 && y >= 0 && !hasV(g, x, y)) g.v.push([x, y]); };
const delV = (g, x, y) => { g.v = g.v.filter(([a, b]) => !(a === x && b === y)); };

/* 커서가 설명문·포인터·END 위면 새 빈 회로를 만들어 거기에 넣는다 (END 위 / 설명문·포인터 아래) */
const LOCK_MSG = "모르는 명령 코드(빨간 ?코드)나 오류가 있는 회로는 래더에서 고칠 수 없습니다 — 도구 → 모르는 명령 코드 검토로 먼저 알려 주세요 (회로 통째 지우기는 Shift+Del)";
function editableBlock() {
  const blk = curBlock();
  if (blk.locked) { toast(LOCK_MSG, true, 6000); return null; }
  if (blk.kind === "rung") { blk.dirty = true; return blk; }
  const at = blk.kind === "end" ? L.cur.b : L.cur.b + 1;
  const nb = newBlock();
  L.doc.blocks.splice(at, 0, nb);
  L.cur = { b: at, y: 0, x: blk.kind === "end" ? L.cur.x : 0 };
  return nb;
}
function growCols() {
  L.doc.cols++;
  for (const k of L.doc.blocks) if (k.grid) { k.grid.cols = L.doc.cols; for (const r of k.grid.rows) r.cells.push(r.out && r.cells[r.cells.length - 1] ? { t: "h" } : null); }
}
function clearElem(row, x) {                    // 접점을 지운다(넓은 접점은 통째로) → 지운 칸 범위
  x = elemStart(row, x);
  const w = row.cells[x]?.w || 1;
  for (let k = 0; k < w; k++) row.cells[x + k] = null;
  return [x, w];
}
function insertRow(blk, r) {                    // r번째 줄 자리에 빈 줄 — 그 자리를 지나던 세로선은 이어 준다
  const g = blk.grid, cross = g.v.filter(([, y]) => y === r - 1).map(([x]) => [x, r]);
  g.v = g.v.map(([x, y]) => (y >= r ? [x, y + 1] : [x, y]));
  if (r > 0 && r < g.rows.length) g.v.push(...cross);
  g.rows.splice(r, 0, emptyRow());
}
function mergeUp(b) {                           // b 블록을 위 회로 블록에 붙인다 → 붙인 뒤 줄 번호의 밀림
  const up = L.doc.blocks[b - 1], blk = L.doc.blocks[b], n = up.grid.rows.length;
  up.grid.rows.push(...blk.grid.rows);
  up.grid.v.push(...blk.grid.v.map(([x, y]) => [x, y + n]));
  up.dirty = true;
  L.doc.blocks.splice(b, 1);
  return n;
}

/* ---------------- 요소 놓기 ---------------- */
function placeContact(op, args, parallel) {
  let blk = editableBlock();
  if (!blk) return false;
  let { y, x } = L.cur;
  const w = isCmp(op) ? 3 : 1;
  if (x >= L.doc.cols) return fail("접점은 출력 칸에 둘 수 없습니다 — ←로 옮기세요");
  let row = blk.grid.rows[y];
  if (parallel) {
    const c = row.cells[x];
    if (c && c.t !== "h") {                               // 접점 위에서 → 바로 아래에 줄을 넣고 그 밑에 병렬로
      x = elemStart(row, x);
      insertRow(blk, y + 1); y++;
    } else if (y === 0) {                                 // 빈 줄의 첫 줄 → 위 회로에 붙인다
      if (row.out || row.cells.some((k) => k)) return fail("병렬 접점은 접점 위에서 누르거나(그 아래에 줄이 생김) 빈 줄에서 넣습니다");
      const up = L.doc.blocks[L.cur.b - 1];
      if (!up || up.kind !== "rung") return fail("위에 병렬로 붙일 회로가 없습니다 — 접점 위에 커서를 두고 누르면 그 아래에 병렬 줄을 만듭니다");
      if (up.locked) return fail(LOCK_MSG);
      y = mergeUp(L.cur.b); L.cur.b--; blk = up;
    }
    row = blk.grid.rows[y];
  }
  if (row.cells[x] && row.cells[x].t !== "h") clearElem(row, x);        // 덮어쓰기
  while (x + w > L.doc.cols) growCols();
  for (let k = 0; k < w; k++) { const c = row.cells[x + k]; if (c && c.t !== "h") return fail("자리가 모자랍니다 — Ctrl+Insert로 칸을 넣거나 옆 접점을 먼저 지우세요"); }
  row.cells[x] = { t: "c", op, args, w };
  for (let k = 1; k < w; k++) row.cells[x + k] = { t: "x" };
  if (parallel) { addV(blk.grid, x, y - 1); addV(blk.grid, x + w, y - 1); }
  L.cur.y = y; L.cur.x = Math.min(x + w, L.doc.cols);
}
function placeOutput(op, args) {
  const blk = editableBlock();
  if (!blk) return false;
  const { y, x } = L.cur, cols = L.doc.cols, row = blk.grid.rows[y];
  let lastEl = 0;
  row.cells.forEach((c, k) => { if (c && c.t !== "h") lastEl = k + 1; });
  const start = Math.max(x < cols ? x : 0, lastEl);
  if (start > 0 && y > 0 && row.cells.slice(0, start).every((c) => !c)) addV(blk.grid, start, y - 1);   // 윗줄에서 갈라져 내려오는 출력
  for (let k = start; k < cols; k++) if (!row.cells[k]) row.cells[k] = { t: "h" };
  row.out = { op, args };
  if (y + 1 < blk.grid.rows.length) L.cur = { b: L.cur.b, y: y + 1, x: 0 };
  else if (L.cur.b + 1 < L.doc.blocks.length) L.cur = { b: L.cur.b + 1, y: 0, x: 0 };
}
function placeText(kind, text) {                 // 설명문·포인터: 커서 블록 위에 (그 블록이 같은 종류면 고쳐 쓰기)
  const blk = curBlock();
  if (!blk.grid && blk.kind === kind) { blk.text = text; blk.dirty = true; return; }
  L.doc.blocks.splice(L.cur.b, 0, { kind, first: null, n: 0, dirty: true, text });
  L.cur.b++;
}
const LINE = {
  /* Ctrl+화살표: 커서가 지나가는 자리에 선을 긋고, 이미 선이 있던 자리를 다시 지나가면 지운다 (GX Works2의 선 긋기).
     가로 = 지나가는 칸(→는 커서 칸, ←는 왼쪽 칸), 세로 = 커서 칸 왼쪽 경계(↓는 이 줄↔아랫줄, ↑는 윗줄↔이 줄). 접점이 있는 칸은 그냥 지나간다. */
  draw(dx, dy) {
    const blk = editableBlock();
    if (!blk) return false;
    const g = blk.grid, cols = L.doc.cols;
    let { y, x } = L.cur;
    if (dx) {
      const cx = dx > 0 ? x : x - 1;
      if (cx < 0 || cx >= cols) return fail(dx > 0 ? "출력 칸에는 선을 그을 수 없습니다" : "더 왼쪽은 모선입니다");
      const row = g.rows[y], c = row.cells[cx];
      if (!c) row.cells[cx] = { t: "h" };
      else if (c.t === "h") row.cells[cx] = null;
      L.cur.x = dx > 0 ? (c && c.t === "c" ? cx + (c.w || 1) : cx + 1) : elemStart(row, cx);
      return;
    }
    if (x === 0) return fail("왼쪽 모선에는 세로선이 필요 없습니다");
    const vy = dy > 0 ? y : y - 1;
    if (vy < 0) return fail("회로의 첫 줄입니다 — 위로는 그을 수 없습니다");
    if (hasV(g, x, vy)) delV(g, x, vy);
    else { if (vy + 1 >= g.rows.length) g.rows.push(emptyRow()); addV(g, x, vy); }
    L.cur.y = clamp(y + dy, 0, g.rows.length - 1);
  },
  h() { const blk = editableBlock(); if (!blk) return false; const { y, x } = L.cur, row = blk.grid.rows[y]; if (x >= L.doc.cols) return fail("출력 칸에는 선을 그을 수 없습니다"); if (row.cells[x] && row.cells[x].t !== "h") return fail("접점이 있는 칸입니다"); row.cells[x] = { t: "h" }; L.cur.x++; },
  hDel() { const blk = curBlock(), { y, x } = L.cur; if (blk.locked) return fail(LOCK_MSG); if (!blk.grid || blk.kind === "end" || blk.grid.rows[y].cells[x]?.t !== "h") return fail("지울 가로선이 없습니다"); blk.dirty = true; blk.grid.rows[y].cells[x] = null; L.cur.x++; },
  v() { const blk = editableBlock(); if (!blk) return false; const { y, x } = L.cur; if (x === 0) return fail("왼쪽 모선에는 세로선이 필요 없습니다"); if (y + 1 >= blk.grid.rows.length) blk.grid.rows.push(emptyRow()); addV(blk.grid, x, y); },
  vDel() { const blk = curBlock(), { y, x } = L.cur; if (blk.locked) return fail(LOCK_MSG); if (!blk.grid || !hasV(blk.grid, x, y)) return fail("커서 왼쪽 아래에 지울 세로선이 없습니다"); blk.dirty = true; delV(blk.grid, x, y); },
};
function deleteCell() {
  const blk = curBlock(), { y, x } = L.cur;
  if (!blk.grid) return deleteRow();
  if (blk.kind === "end") return fail("END는 지울 수 없습니다");
  if (blk.locked) return fail(LOCK_MSG);
  const row = blk.grid.rows[y];
  if (x >= L.doc.cols) { if (!row.out) return false; row.out = null; }
  else if (!row.cells[x]) return false;
  else if (row.cells[x].t === "h") row.cells[x] = null;
  else { const [s, w] = clearElem(row, x); for (let k = 0; k < w; k++) row.cells[s + k] = { t: "h" }; }   // 접점 → 선(이어진 채로), 한 번 더 누르면 빈칸
  blk.dirty = true;
}
function deleteRow() {
  const blk = curBlock(), { b, y } = L.cur;
  if (blk.kind === "end") return fail("END는 지울 수 없습니다");
  if (!blk.grid || blk.grid.rows.length === 1 || blk.locked) { L.doc.blocks.splice(b, 1); L.cur.y = 0; return; }
  const g = blk.grid;
  g.rows.splice(y, 1);
  g.v = g.v.filter(([x, yy]) => yy !== y && (yy !== y - 1 || hasV(g, x, y))).map(([x, yy]) => (yy > y ? [x, yy - 1] : [x, yy]));
  g.v = g.v.filter(([, yy]) => yy < g.rows.length - 1);
  blk.dirty = true;
}
function insertRowAtCursor() {
  const blk = curBlock(), { b, y } = L.cur;
  if (!blk.grid || blk.kind === "end" || y === 0) { L.doc.blocks.splice(b, 0, newBlock()); L.cur = { b, y: 0, x: 0 }; return; }
  if (blk.locked) return fail(LOCK_MSG);
  insertRow(blk, y); blk.dirty = true;
}
function insertCol() {
  const blk = curBlock(), x = L.cur.x, cols = L.doc.cols;
  if (blk.kind !== "rung" || x >= cols) return fail("회로의 접점 칸에서 누르세요");
  if (blk.locked) return fail(LOCK_MSG);
  const g = blk.grid;
  if (g.rows.some((r) => r.cells[x]?.t === "x")) return fail("넓은 접점 한가운데에는 칸을 넣을 수 없습니다");
  if (g.rows.some((r) => r.cells[cols - 1] && r.cells[cols - 1].t !== "h")) growCols();
  for (const r of g.rows) { r.cells.splice(x, 0, r.cells[x] ? { t: "h" } : null); r.cells.pop(); }
  g.v = g.v.map(([a, y]) => (a > x ? [a + 1, y] : [a, y]));
  blk.dirty = true;
}
function deleteCol() {
  const blk = curBlock(), x = L.cur.x, cols = L.doc.cols;
  if (blk.kind !== "rung" || x >= cols) return fail("회로의 접점 칸에서 누르세요");
  if (blk.locked) return fail(LOCK_MSG);
  const g = blk.grid;
  if (g.rows.some((r) => r.cells[x]?.t === "x" || (r.cells[x]?.w || 1) > 1)) return fail("넓은 접점이 있는 칸입니다 — 먼저 지우세요(Delete)");
  for (const r of g.rows) { r.cells.splice(x, 1); r.cells.push(r.out && r.cells[cols - 2] ? { t: "h" } : null); }
  const seen = new Set();
  g.v = g.v.map(([a, y]) => (a > x ? [a - 1, y] : [a, y])).filter(([a, y]) => a > 0 && !seen.has(a + "," + y) && seen.add(a + "," + y));
  blk.dirty = true;
}

/* ---------------- 범위 선택 · 복사 · 잘라내기 · 붙여넣기 ----------------
   Shift+화살표(Shift+클릭)로 고른다. 한 회로 안이면 칸 네모(출력 칸 포함 가능), 여러 회로에 걸치면 회로 통째.
   고르지 않았으면 커서 한 칸(설명문·포인터는 그 줄). 클립보드(L.clip)는 변환·파일을 바꿔도 남는다. */
function selRange() {
  const a = L.anchor, c = L.cur, d = L.doc;
  if (!a || !d || !d.blocks[a.b]) return null;
  if (a.b !== c.b || !d.blocks[c.b].grid) return { blocks: [Math.min(a.b, c.b), Math.max(a.b, c.b)] };
  const rows = d.blocks[c.b].grid.rows;
  const s = { b: c.b, y1: Math.min(a.y, c.y), y2: Math.min(Math.max(a.y, c.y), rows.length - 1), x1: Math.min(a.x, c.x), x2: Math.max(a.x, c.x) };
  for (let y = s.y1; y <= s.y2; y++) {                    // 넓은 접점은 통째로
    s.x1 = Math.min(s.x1, elemStart(rows[y], Math.min(s.x1, d.cols - 1)));
    if (s.x2 < d.cols) { const st = elemStart(rows[y], s.x2); s.x2 = Math.max(s.x2, st + (rows[y].cells[st]?.w || 1) - 1); }
  }
  return s;
}
const bare = (c) => c && (c.t === "c" ? { t: "c", op: c.op, args: [...c.args], w: c.w || 1 } : { t: c.t });
const bareOut = (o) => o && { op: o.op, args: [...o.args] };
function curRange() {
  const s = selRange();
  if (s) return s;
  const blk = curBlock(), { b, y, x } = L.cur;
  if (!blk.grid) return { blocks: [b, b] };
  return { b, y1: y, y2: y, x1: x, x2: x < L.doc.cols ? x + (blk.grid.rows[y].cells[x]?.w || 1) - 1 : x };
}
function copySel() {
  if (!L.doc) return false;
  const s = curRange(), cols = L.doc.cols;
  if (s.blocks) {
    const src = L.doc.blocks.slice(s.blocks[0], s.blocks[1] + 1).filter((k) => k.kind !== "end" && !k.locked);
    if (!src.length) return fail("복사할 회로가 없습니다 (END·모르는 명령 코드가 있는 회로는 복사하지 않습니다)");
    L.clip = { cols, blocks: src.map((k) => (k.grid ? { kind: "rung", grid: { rows: k.grid.rows.map((r) => ({ cells: r.cells.map(bare), out: bareOut(r.out) })), v: k.grid.v.map((p) => [...p]) } } : { kind: k.kind, text: k.text })) };
    toast(`회로 ${src.length}개를 복사했습니다 — Ctrl+V: 커서 회로 위에 넣기`);
    return true;
  }
  const blk = L.doc.blocks[s.b];
  if (blk.locked) return fail("모르는 명령 코드가 있는 회로는 복사하지 않습니다");
  const xe = Math.min(s.x2, cols - 1), w = Math.max(0, xe - s.x1 + 1);
  L.clip = { w, hasOut: s.x2 >= cols,
    rows: blk.grid.rows.slice(s.y1, s.y2 + 1).map((r) => ({ cells: r.cells.slice(s.x1, s.x1 + w).map(bare), out: s.x2 >= cols ? bareOut(r.out) : null })),
    v: blk.grid.v.filter(([x, y]) => x >= s.x1 && x <= xe + 1 && y >= s.y1 && y < s.y2).map(([x, y]) => [x - s.x1, y - s.y1]) };
  toast(`${s.y2 - s.y1 + 1}줄 × ${w + (L.clip.hasOut ? 1 : 0)}칸을 복사했습니다 — Ctrl+V: 커서 자리에 덮어쓰기`);
  return true;
}
function deleteSel() {                           // 고른 범위 지우기 (Delete · 잘라내기)
  const s = curRange();
  if (s.blocks) {
    const keep = (k, n) => n < s.blocks[0] || n > s.blocks[1] || k.kind === "end";
    if (L.doc.blocks.every(keep)) return fail("END는 지울 수 없습니다");
    L.doc.blocks = L.doc.blocks.filter(keep);
    L.cur = { b: s.blocks[0], y: 0, x: 0 };
    return;
  }
  const blk = L.doc.blocks[s.b], cols = L.doc.cols;
  if (blk.kind === "end") return fail("END는 지울 수 없습니다");
  if (blk.locked) return fail(LOCK_MSG);
  for (let y = s.y1; y <= s.y2; y++) {
    const r = blk.grid.rows[y];
    for (let x = s.x1; x <= Math.min(s.x2, cols - 1); x++) r.cells[x] = null;
    if (s.x2 >= cols) r.out = null;
  }
  blk.grid.v = blk.grid.v.filter(([x, y]) => !(x > s.x1 && x <= Math.min(s.x2, cols - 1) && y >= s.y1 && y < s.y2));
  blk.dirty = true;
  L.cur = { b: s.b, y: s.y1, x: s.x1 };
}
function pasteClip() {
  const c = L.clip;
  if (!c) return fail("복사한 것이 없습니다 (Ctrl+C)");
  if (c.blocks) {                                 // 회로 통째: 커서 회로 위에 끼운다
    while (L.doc.cols < c.cols) growCols();
    const fresh = JSON.parse(JSON.stringify(c.blocks)).map((k) => {
      if (!k.grid) return { ...k, first: null, n: 0, dirty: true };
      for (const r of k.grid.rows) while (r.cells.length < L.doc.cols) r.cells.push(r.out && r.cells[r.cells.length - 1] ? { t: "h" } : null);
      return { kind: "rung", first: null, n: 0, dirty: true, grid: { cols: L.doc.cols, ...k.grid } };
    });
    L.doc.blocks.splice(L.cur.b, 0, ...fresh);
    L.cur = { b: L.cur.b, y: 0, x: 0 };
    return;
  }
  const blk = editableBlock();
  if (!blk) return false;
  const { y, x } = L.cur, g = blk.grid;
  if (c.w && x >= L.doc.cols) return fail("접점은 출력 칸에 붙일 수 없습니다 — ←로 옮기세요");
  while (x + c.w > L.doc.cols) growCols();
  while (y + c.rows.length > g.rows.length) g.rows.push(emptyRow());
  c.rows.forEach((src, dy) => {
    const r = g.rows[y + dy];
    for (let k = 0; k < c.w; k++) if (r.cells[x + k] && r.cells[x + k].t !== "h") clearElem(r, x + k);   // 겹치는 접점은 통째로 치운다
    for (let k = 0; k < c.w; k++) r.cells[x + k] = bare(src.cells[k]);
    if (src.out) r.out = bareOut(src.out);
  });
  for (const [dx, dy] of c.v) addV(g, x + dx, y + dy);
}

/* ---------------- 회로 입력 상자 (GX Works2의 '회로 입력' 창) ---------------- */
const HANGUL = (() => {                           // 한글 상태로 친 글자 → 영문 키 (ㅣㅇ → LD)
  const J = { ㅂ: "q", ㅈ: "w", ㄷ: "e", ㄱ: "r", ㅅ: "t", ㅛ: "y", ㅕ: "u", ㅑ: "i", ㅐ: "o", ㅔ: "p", ㅁ: "a", ㄴ: "s", ㅇ: "d", ㄹ: "f", ㅎ: "g", ㅗ: "h", ㅓ: "j", ㅏ: "k", ㅣ: "l",
    ㅋ: "z", ㅌ: "x", ㅊ: "c", ㅍ: "v", ㅠ: "b", ㅜ: "n", ㅡ: "m", ㅃ: "q", ㅉ: "w", ㄸ: "e", ㄲ: "r", ㅆ: "t", ㅒ: "o", ㅖ: "p",
    ㅘ: "hk", ㅙ: "ho", ㅚ: "hl", ㅝ: "nj", ㅞ: "np", ㅟ: "nl", ㅢ: "ml", ㄳ: "rt", ㄵ: "sw", ㄶ: "sg", ㄺ: "fr", ㄻ: "fa", ㄼ: "fq", ㄽ: "ft", ㄾ: "fx", ㄿ: "fv", ㅀ: "fg", ㅄ: "qt" };
  const Ls = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ", Vs = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ", Ts = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ";
  return (s) => s.replace(/[가-힣ㄱ-ㅣ]/g, (ch) => {
    const n = ch.charCodeAt(0) - 0xAC00;
    if (n < 0) return J[ch] || "";
    return [Ls[Math.floor(n / 588)], Vs[Math.floor((n % 588) / 28)], Ts[n % 28]].map((j) => J[j] || "").join("");
  });
})();
function parseEntry(text) {
  text = text.trim();
  if (!text) return null;
  if (text[0] === ";" || /^NOTE\b/i.test(text)) {
    const t = text.replace(/^;|^NOTE\s*/i, "").replace(/"/g, "").trim();
    return t ? { type: "note", text: `NOTE "${t}"` } : { type: "error", msg: "설명 글이 비었습니다" };
  }
  const tok = (HANGUL(text).match(/"[^"]*"|\S+/g) || []).map((t) => (t[0] === '"' ? t : t.toUpperCase()));
  let op = tok[0], args = tok.slice(1);
  if (/^[PI]\d+:?$/.test(op) && !args.length) return { type: "label", text: op.replace(/:$/, "") };
  if (/^(ANB|ORB|MPS|MRD|MPP)$/.test(op)) return { type: "error", msg: `${op}는 래더에서는 선으로 그립니다 (세로선 Shift+F9 · 병렬 접점 Shift+F5)` };
  if (/^(D|E|ED|\$)?(=|<>|>=|<=|>|<)$/.test(op)) op = "LD" + op;                    // "= D0 K5" → 비교 접점
  if (CONTACT_RE.test(op) || isCmp(op)) {
    const need = isCmp(op) ? 2 : 1;
    if (args.length !== need) return { type: "error", msg: need === 2 ? "비교 접점은 값 둘이 필요합니다 (예: = D0 K5)" : "장치 하나를 적으세요 (예: X0)" };
    return { type: "contact", op: op === "ANI" || op === "ORI" ? "LDI" : op.replace(/^(AND|OR)/, "LD"), args, parallel: /^OR/.test(op) };
  }
  if (INLINE_RE.test(op)) return { type: "contact", op, args, parallel: false };
  if (!args.length && (BIT_RE.test(op) || /^(T|ST|C)\d+$|^[A-Z]+\d+\.[0-9A-F]$/.test(op)))      // 장치만 치면: 접점 칸이면 a접점, 출력 칸이면 코일
    return L.cur.x >= L.doc.cols && curBlock().grid ? { type: "out", op: "OUT", args: [op] } : { type: "contact", op: "LD", args: [op], parallel: false };
  return { type: "out", op, args };
}
function applyEntry(r) {
  if (r.type === "note" || r.type === "label") return placeText(r.type, r.text);
  if (r.type === "contact") return placeContact(r.op, r.args, r.parallel);
  return placeOutput(r.op, r.args);
}
function openEntry(text) {
  if (!L.doc) return;
  if (L.mode !== "write") { toast("쓰기 모드(F2)에서 편집합니다 — 지금은 모니터 모드"); return; }
  const box = $("#ldEntry"), inp = $("#ldEntryIn"), cur = $("#ladder .cursor");
  if (!cur) return;
  let select = false;
  if (text == null) {                                   // Enter·더블클릭: 지금 요소를 고친다
    const el = elemAtCursor(), blk = curBlock();
    text = !blk.grid ? (blk.kind === "note" ? ";" + noteText(blk.text) : blk.text) : el ? [el.op, ...el.args].join(" ") : "";
    select = true;
  }
  const r = cur.getBoundingClientRect();
  box.hidden = false;
  box.style.left = clamp(r.left, 4, innerWidth - box.offsetWidth - 8) + "px";
  box.style.top = (r.bottom + box.offsetHeight + 6 > innerHeight ? r.top - box.offsetHeight - 4 : r.bottom + 4) + "px";
  inp.value = text; inp.focus();
  if (select) inp.select(); else inp.setSelectionRange(text.length, text.length);
}
function closeEntry() { $("#ldEntry").hidden = true; }
$("#ldEntryIn").addEventListener("keydown", (e) => {
  if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeEntry(); e.target.blur(); return; }
  if (e.key !== "Enter" || e.isComposing) return;
  e.preventDefault();
  const r = parseEntry(e.target.value);
  if (!r) { closeEntry(); e.target.blur(); return; }
  if (r.type === "error") { toast(r.msg, true, 4000); return; }
  if (edit(() => applyEntry(r))) { closeEntry(); e.target.blur(); }
});
$("#ldEntryIn").addEventListener("blur", closeEntry);
/* 쓰기 모드에서 글자를 치기 시작하면 회로 입력 상자가 뜬다 */
document.addEventListener("keydown", (e) => {
  if (Keys.mode() !== "ladder" || !L.doc || e.ctrlKey || e.altKey || e.metaKey || typing(e.target) || document.querySelector("dialog[open]") || AskBox.isOpen() || e.code.startsWith("Numpad")) return;
  const ime = e.key === "Process" && /^Key[A-Z]$/.test(e.code);
  if (!ime && !/^[a-z0-9=<>;$]$/i.test(e.key)) return;
  if (L.mode !== "write") { toast("쓰기 모드(F2)에서 편집합니다 — 지금은 모니터 모드"); return; }
  if (!ime) e.preventDefault();
  openEntry(ime ? "" : e.key);
});

/* ---------------- 변환 (F4): 고친 블록만 명령으로 바꿔 시뮬레이터에 바로 적용 ---------------- */
function ladderSegments() {
  return L.doc.blocks.map((blk) => !blk.dirty ? { keep: [blk.first, blk.first + blk.n] }
    : !blk.grid ? { il: blk.text }
    : { grid: { cols: L.doc.cols, v: blk.grid.v,
        rows: blk.grid.rows.map((r) => ({ cells: r.cells.map((c) => c && (c.t === "c" ? { t: "c", op: c.op, args: c.args, w: c.w || 1 } : { t: c.t })), out: r.out && { op: r.out.op, args: r.out.args } })) } });
}
async function convertLadder() {
  if (!L.doc) return false;
  if (!L.changed) { toast("변환할 것이 없습니다 (고친 곳 없음)"); return true; }
  const cur = { ...L.cur };
  const r = await api("apply_ladder", ladderSegments(), P.proj.instructions.length);
  if (!r?.ok) {
    if (r?.stale && r.project) refreshProject(r.project);
    else if (r?.seg != null) setCur(r.seg, 0, 0);
    return false;
  }
  const first = r.firsts[cur.b] ?? 0;
  P.sel = null;
  refreshProject(r.project);
  let b = L.doc.blocks.findIndex((k) => k.first >= first);
  if (b < 0) b = L.doc.blocks.length - 1;
  setCur(b, cur.y, cur.x);
  const warn = r.check?.errors?.[0];
  toast(`변환했습니다 — ${r.project.step_total}스텝${P.state?.running ? " · RUN 중 그대로 적용" : ""}${warn ? ` · 확인: ${warn}` : ""}${r.project.edit_saved ? "" : " · 저장은 Ctrl+S"}`, !!warn, warn ? 6000 : 3500);
  return true;
}
async function saveLadder() {
  if (!P.proj) return;
  if (L.changed && !(await convertLadder())) return;
  if (!P.proj.edited) { toast("고친 것이 없습니다"); return; }
  const r = await api("save_edit");
  if (r?.ok) { refreshProject(r.project); toast("편집본을 저장했습니다 — 다음에 이 파일을 열면 편집본으로 열립니다 (원본 .gxw는 그대로)", false, 5000); }
}

/* ---------------- 키 (GX Works2와 같은 자리) ---------------- */
function moveCur(dx, dy, extend = false) {
  if (!L.doc) return;
  let { b, y, x } = L.cur;
  const blocks = L.doc.blocks;
  if (dx) {
    const row = blocks[b].grid?.rows[y];
    const w = row && x < L.doc.cols ? row.cells[x]?.w || 1 : 1;
    x = clamp(dx > 0 ? x + w : x - 1, 0, L.doc.cols);
  }
  for (let n = Math.abs(dy); n > 0; n--) {
    if (dy > 0) {
      if (y + 1 < blockRows(blocks[b])) y++;
      else { let k = b + 1; while (k < blocks.length && fbHidden(k)) k++; if (k < blocks.length) { b = k; y = 0; } }   // 접힌 FB는 건너뛴다
    } else if (y > 0) y--;
    else { let k = b - 1; while (k >= 0 && fbHidden(k)) k--; if (k >= 0) { b = k; y = blockRows(blocks[b]) - 1; } }
  }
  setCur(b, y, x, true, extend);
}
const contactKey = (pre) => () => openEntry(pre);
const LK = {
  "f2": () => setLMode("write"),
  "shift+f2": () => setLMode("read"),
  "f3": () => setLMode("read"),
  "f4": () => convertLadder(),
  "f5": () => (L.mode === "write" ? openEntry("LD ") : P.proj && setRun(!P.state?.running)),
  "shift+f5": contactKey("OR "), "f6": contactKey("LDI "), "shift+f6": contactKey("ORI "),
  "f7": contactKey("OUT "), "f8": contactKey(""),
  "shift+f7": contactKey("LDP "), "shift+f8": contactKey("LDF "), "alt+f7": contactKey("ORP "), "alt+f8": contactKey("ORF "),
  "f9": () => edit(LINE.h), "shift+f9": () => edit(LINE.v), "ctrl+f9": () => edit(LINE.hDel), "ctrl+f10": () => edit(LINE.vDel),
  "ctrl+alt+f10": () => edit(() => placeContact("INV", [], false)),
  "ctrl+arrowright": () => edit(() => LINE.draw(1, 0)), "ctrl+arrowleft": () => edit(() => LINE.draw(-1, 0)),
  "ctrl+arrowdown": () => edit(() => LINE.draw(0, 1)), "ctrl+arrowup": () => edit(() => LINE.draw(0, -1)),
  "delete": () => edit(L.anchor ? deleteSel : deleteCell),
  "ctrl+c": () => copySel(),
  "ctrl+x": () => { if (L.mode !== "write") toast("쓰기 모드(F2)에서 편집합니다 — 지금은 모니터 모드"); else if (copySel()) edit(deleteSel); },
  "ctrl+v": () => edit(pasteClip),
  "escape": () => { if (L.anchor) setCur(L.cur.b, L.cur.y, L.cur.x, false); else closeFind(); },
  "shift+arrowleft": () => moveCur(-1, 0, true), "shift+arrowright": () => moveCur(1, 0, true), "shift+arrowup": () => moveCur(0, -1, true), "shift+arrowdown": () => moveCur(0, 1, true),
  "shift+home": () => setCur(L.cur.b, L.cur.y, 0, true, true), "shift+end": () => setCur(L.cur.b, L.cur.y, L.doc?.cols ?? 0, true, true),
  "backspace": () => { if (L.mode === "write" && L.cur.x > 0) { moveCur(-1, 0); edit(deleteCell); } },
  "shift+insert": () => edit(insertRowAtCursor), "shift+delete": () => edit(deleteRow),
  "ctrl+insert": () => edit(insertCol), "ctrl+delete": () => edit(deleteCol),
  "ctrl+z": () => undoRedo(L.undo, L.redo), "ctrl+y": () => undoRedo(L.redo, L.undo),
  "ctrl+s": () => saveLadder(),
  "enter": () => (L.mode === "write" ? openEntry(null) : toast("모니터 모드 — Shift+Enter: 비트 ON/OFF · F2: 쓰기 모드")),
  "shift+enter": () => toggleAtCursor(),
  "arrowleft": () => moveCur(-1, 0), "arrowright": () => moveCur(1, 0), "arrowup": () => moveCur(0, -1), "arrowdown": () => moveCur(0, 1),
  "home": () => setCur(L.cur.b, L.cur.y, 0), "end": () => setCur(L.cur.b, L.cur.y, L.doc?.cols ?? 0),
  "ctrl+home": () => setCur(0, 0, 0), "ctrl+end": () => L.doc && setCur(L.doc.blocks.length - 1, 0, 0),
  "pageup": () => moveCur(0, -8), "pagedown": () => moveCur(0, 8),
};
for (const [k, fn] of Object.entries(LK)) Keys.on("ladder", k, () => { if (P.proj) fn(); }, { notTyping: !/^((shift|alt|ctrl|ctrl\+alt)\+)?f\d+$|^ctrl\+s$/.test(k) });
Keys.on("*", "ctrl+f5", () => P.proj && setRun(!P.state?.running));
$("#ldTools").addEventListener("mousedown", (e) => { if (e.target.closest("[data-lk]")) e.preventDefault(); });   // 커서·입력 상자의 초점을 빼앗지 않게
$("#ldTools").addEventListener("click", (e) => { const b = e.target.closest("[data-lk]"); if (b && P.proj) LK[b.dataset.lk]?.(); });

/* 장치 번호 정리 — GX Works2가 FB 안쪽 변수에 자동으로 매긴 큰 번호를 구역의 번호대로(파이썬 humanize.py — 같은 동작일 때만 넣는다) */
async function ladderTidy() {
  if (L.changed && !(await convertLadder())) return;
  toast("장치 번호를 살펴보고 같은 동작인지 시험하는 중…", false, 8000);
  const r = await api("ladder_tidy", false);
  if (!r?.ok) { toast(r?.error || "정리하지 못했습니다", true, 8000); return; }
  if (!r.n) { toast("정리할 큰 번호가 없습니다"); return; }
  const ex = r.groups.flatMap((g) => Object.entries(g.devices)).slice(0, 6).map(([a, b]) => `${a} → ${b}`).join("\n");
  const note = r.cleared?.length ? `\n\n이 가운데 ${r.cleared.length}개는 [공장 리셋]을 누를 때 함께 0으로 지워지게 됩니다.` : "";
  if (!confirm(`장치 ${r.n}개의 번호를 바꿉니다.\n\n${ex}\n…${note}\n\n시험한 결과 동작은 같습니다. 넣을까요? (편집 되돌리기로 되돌릴 수 있습니다)`)) return;
  const a = await api("ladder_tidy", true);
  if (!a?.ok) { toast(a?.error || "넣지 못했습니다", true, 8000); return; }
  loadedProject(a);
  toast(`장치 번호 ${a.n}개를 정리했습니다`, false, 6000);
}
