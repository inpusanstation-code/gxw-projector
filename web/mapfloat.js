/* 배치도 크게 보기 — Factory IO 화면 창의 배치도(#fvMapBox: 머리 줄 · 흐름 목록 · 배치도 · 아이템 목록)를 통째로 떼어 큰 떠 있는 창(#mapFloat)으로.
   (사용자: "배치도는 따로 floating box로 떼어서 좀 더 넓게 보면서 흐름도 설정할수 있게")
   요소를 옮기기만 하므로 처리기·상태는 그대로다. 머리를 끌어 옮기고 오른쪽 아래를 끌어 크기를 바꾼다 — 자리·크기는 창 크기의 비율로 gx_map_float.
   ✕ 또는 [제자리로] = 원래 자리(Factory IO 화면 창 안)로. (Esc로는 닫지 않는다 — 편집 중 Esc와 겹친다) */
const MAPF = { on: false, home: null };

function mapFloatBtn() {
  const bar = $("#fvMapBox .sc-mapbar"); if (!bar || $("#fvMapPop2")) return;
  const b = document.createElement("button");
  b.className = "sp-mini"; b.id = "fvMapPop2"; b.textContent = "⧉ 크게 보기";
  b.title = "배치도를 떼어 큰 창으로 봅니다 — 흐름을 넓게 보며 설정합니다(다시 누르면 제자리로)";
  const fit = $("#fvMapFit", bar); fit ? bar.insertBefore(b, fit) : bar.appendChild(b);
}

function mapFloat(on) {
  const box = $("#fvMapBox"); if (!box) return;
  if (on === MAPF.on) return;
  if (on) {
    MAPF.home = document.createComment("fvMapBox home"); box.before(MAPF.home);
    let w = $("#mapFloat");
    if (!w) {
      w = document.createElement("div"); w.id = "mapFloat"; w.className = "map-float";
      w.innerHTML = `<div class="mapf-head"><b>배치도 · 흐름 설정</b><span class="grow"></span><button class="sp-mini" data-mapfback title="Factory IO 화면 창 안으로 돌려놓기">제자리로</button><button class="fs-fold" data-mapfback title="닫기(제자리로)">✕</button></div><div class="mapf-body"></div>`;
      document.body.appendChild(w);
      mapFloatDrag(w);
    }
    const g = (() => { try { return JSON.parse(lsGet("gx_map_float") || "null"); } catch (e) { return null; } })() || { l: 0.05, t: 0.06, w: 0.9, h: 0.86 };
    Object.assign(w.style, { left: g.l * innerWidth + "px", top: g.t * innerHeight + "px", width: g.w * innerWidth + "px", height: g.h * innerHeight + "px" });
    $(".mapf-body", w).appendChild(box);
    box.hidden = false; w.hidden = false;
    document.body.classList.add("map-floating");
  } else {
    const w = $("#mapFloat");
    if (MAPF.home?.parentNode) { MAPF.home.after(box); MAPF.home.remove(); }
    if (w) w.hidden = true;
    document.body.classList.remove("map-floating");
  }
  MAPF.on = on;
  const b = $("#fvMapPop2"); if (b) { b.textContent = on ? "⧉ 제자리로" : "⧉ 크게 보기"; b.classList.toggle("on", on); }
  setTimeout(() => { if (FVMAP.L) { FVMAP.view(); if (typeof matPaint === "function") matPaint(FVMAP); } if (typeof qaDockFit === "function") qaDockFit(); }, 30);
}

function mapFloatSave(w) {
  const r = w.getBoundingClientRect();
  lsSet("gx_map_float", JSON.stringify({ l: r.left / innerWidth, t: r.top / innerHeight, w: r.width / innerWidth, h: r.height / innerHeight }));
}
function mapFloatDrag(w) {
  const head = $(".mapf-head", w);
  head.addEventListener("pointerdown", (e) => {
    if (e.target.closest("button")) return;
    const r = w.getBoundingClientRect(), dx = e.clientX - r.left, dy = e.clientY - r.top;
    head.setPointerCapture(e.pointerId);
    const mv = (ev) => { w.style.left = Math.max(0, Math.min(innerWidth - 80, ev.clientX - dx)) + "px"; w.style.top = Math.max(0, Math.min(innerHeight - 40, ev.clientY - dy)) + "px"; };
    const up = () => { head.removeEventListener("pointermove", mv); head.removeEventListener("pointerup", up); mapFloatSave(w); };
    head.addEventListener("pointermove", mv); head.addEventListener("pointerup", up);
  });
  new ResizeObserver(() => { if (!w.hidden && MAPF.on) { mapFloatSave(w); if (FVMAP.L) FVMAP.view(); } }).observe(w);
}

document.addEventListener("click", (e) => {
  if (e.target.closest("#fvMapPop2")) { const on = !MAPF.on; mapFloat(on); if (!on) mapFloatRestore(); return; }
  if (e.target.closest("[data-mapfback]")) { mapFloat(false); mapFloatRestore(); return; }
  /* 화면 머리 줄의 [⧉ 배치도 크게](사용자: "화면 전체보기 창에서 배치도 전체보기(floating box) 버튼도 나오게") —
     배치도를 꺼 두고 화면만 크게 보고 있어도 바로 떠 있는 큰 배치도로. 닫으면 꺼 두었던 상태로 돌아간다. */
  if (e.target.closest("#fvMapFloatBtn")) {
    if (MAPF.on) { mapFloat(false); mapFloatRestore(); return; }
    const box = $("#fvMapBox");
    MAPF.wasHidden = !!box?.hidden;
    if (MAPF.wasHidden && typeof fvMapToggle === "function") fvMapToggle(true);
    mapFloat(true);
  }
});
function mapFloatRestore() {                                   // 꺼 두었던 배치도는 제자리로 돌아온 뒤 다시 끈다
  if (MAPF.wasHidden && typeof fvMapToggle === "function") fvMapToggle(false);
  MAPF.wasHidden = false;
}
setInterval(() => { const b = $("#fvMapFloatBtn"); if (b) { b.classList.toggle("on", MAPF.on); b.textContent = MAPF.on ? "⧉ 배치도 제자리로" : "⧉ 배치도 크게"; } }, 500);
setInterval(mapFloatBtn, 1000); mapFloatBtn();
