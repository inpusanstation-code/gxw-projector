/* QA 화면 칸의 비율을 기억(사용자: "qa 세션에서 각 label의 크기를 저장해서 앱을 껐다가 켜거나 다른 파일을 열어도 화면을 차지하는 비율이 유지되게").
   모두 비율로 localStorage에 둔다 — 프로젝트와 상관없이 하나(다른 파일을 열어도 같음), 창 크기가 바뀌어도 같은 비율:
   · 해설(QA) 패널 폭 gx_tutor_wr (app.js tutorSize) · 배치도/화면 높이 gx_fio_mapr (app.js fvMapHeight)
   · 배치도/아이템 목록 폭 gx_qa_itemsr (여기 — 둘 사이 손잡이) · 상황판/AI 기록 높이 gx_qa_boardr (여기 — 둘 사이 손잡이, QA 중에만 보임)
   손잡이를 두 번 누르면 처음대로. */
function qaSplitter(cls, title, before, onDrag, onReset) {
  const h = document.createElement("div");
  h.className = cls; h.title = title + " · 두 번 누르면 처음대로";
  before.before(h);
  let on = false;
  h.addEventListener("pointerdown", (e) => { if (e.button !== 0) return; e.preventDefault(); e.stopPropagation(); on = true; h.setPointerCapture(e.pointerId); h.classList.add("drag"); document.body.classList.add("fv-resizing"); });
  h.addEventListener("pointermove", (e) => { if (on) onDrag(e); });
  const end = () => { on = false; h.classList.remove("drag"); document.body.classList.remove("fv-resizing"); };
  h.addEventListener("pointerup", end); h.addEventListener("pointercancel", end);
  h.addEventListener("mousedown", (e) => e.stopPropagation());   // 창 끌기·배치도 끌기로 번지지 않게
  h.addEventListener("dblclick", onReset);
  return h;
}
/* 배치도 | 아이템 목록 — 목록 폭 = 줄 폭의 비율 */
function qaItemsWidth(r) {
  const list = $("#fvItems"); if (!list) return;
  if (r !== undefined) lsSet("gx_qa_itemsr", r ? r.toFixed(4) : "");
  const v = +lsGet("gx_qa_itemsr") || 0;
  list.style.width = v ? `${(v * 100).toFixed(2)}%` : "";
  list.style.minWidth = v ? "140px" : "";
}
/* 상황판 | AI 기록 — 상황판 높이 = 해설 패널 높이의 비율 */
function qaBoardHeight(r) {
  const pane = $("#tutorPane");
  if (r !== undefined) lsSet("gx_qa_boardr", r ? r.toFixed(4) : "");
  const v = +lsGet("gx_qa_boardr") || 0;
  pane.classList.toggle("qa-bsized", !!v);
  pane.style.setProperty("--qa-board-h", v ? `${(v * 100).toFixed(2)}%` : "");
}
(() => {
  const list = $("#fvItems");
  if (list) {
    qaSplitter("qa-itsplit", "끌어서 배치도와 아이템 목록의 폭 나누기", list, (e) => {
      const row = list.parentElement.getBoundingClientRect();
      if (row.width < 200) return;
      qaItemsWidth(Math.max(0.12, Math.min(0.7, (row.right - e.clientX) / row.width)));
    }, () => qaItemsWidth(0));
    qaItemsWidth();
  }
  const pane = $("#tutorPane"), agent = $("#qaAgentBox");
  if (agent) {
    qaSplitter("qa-bsplit qa-only", "끌어서 상황판과 AI 기록의 높이 나누기", agent, (e) => {
      const b = $("#qaBoard").getBoundingClientRect(), p = pane.getBoundingClientRect();
      if (p.height < 200) return;
      qaBoardHeight(Math.max(0.06, Math.min(0.75, (e.clientY - b.top) / p.height)));
    }, () => qaBoardHeight(0));
    qaBoardHeight();
  }
})();
