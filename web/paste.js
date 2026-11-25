/* 채팅 입력칸에 그림 붙여넣기(사용자: "앱 채팅 입력창에서도 스크린샷 이미지를 붙여넣어서 AI와 qa나 질문을 할 수 있게").
   #tutorInput에 Ctrl+V(또는 그림 파일을 끌어다 놓기) → 입력칸 위 #tutorShots에 작은 그림(✕로 뺌, 4장까지) → 보낼 때 같이 간다:
   QA·요청(qaAgentAsk → Api.qa_agent_start의 images — 도구를 쥔 AI가 gxw_user_images로 본다) · 질문·해설(tutorRunFirst → Api.tutor_start의 images).
   큰 그림은 긴 변 1600px로 줄여 JPEG로(보내는 양을 줄인다). */
const SHOTS = { list: [], max: 4 };
function shotsPaint() {
  let box = $("#tutorShots");
  if (!box) { box = document.createElement("div"); box.id = "tutorShots"; box.className = "tutor-shots"; $("#tutorInput").before(box); }
  box.hidden = !SHOTS.list.length;
  box.innerHTML = SHOTS.list.map((u, i) => `<span class="shot"><img src="${u}" alt="붙인 그림 ${i + 1}"><button data-shotdel="${i}" title="이 그림 빼기">✕</button></span>`).join("")
    + (SHOTS.list.length ? `<small>그림 ${SHOTS.list.length}장 — 보낼 때 AI에게 같이 갑니다</small>` : "");
}
function shotsTake() { const l = SHOTS.list; SHOTS.list = []; shotsPaint(); return l; }
async function shotAdd(file) {
  if (!file || !/^image\//.test(file.type)) return;
  if (SHOTS.list.length >= SHOTS.max) { toast(`그림은 ${SHOTS.max}장까지 붙일 수 있습니다`, true, 4000); return; }
  try {
    const bmp = await createImageBitmap(file), k = Math.min(1, 1600 / Math.max(bmp.width, bmp.height));
    const c = document.createElement("canvas"); c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
    c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
    SHOTS.list.push(c.toDataURL("image/jpeg", 0.88)); shotsPaint();
  } catch (e) { toast("그 그림을 읽지 못했습니다", true, 4000); }
}
/* Factory IO 화면을 바로 붙이기(사용자: "유저가 화면을 조정해서 버튼을 누르면 그 화면이 곧바로 ai qa채팅창 입력창으로 넘어가도록" — Windows 캡처 도구로 찍어 붙여넣던 일을 단추 하나로):
   화면 창의 [📷 이 화면을 AI에게] `#fvShotBtn` → 지금 보이는 Factory IO 화면(진짜 화면으로 붙어 있어도 그 창을 그대로 찍는다 — Api.fio_view)을 입력칸의 그림으로 → 입력칸에 커서. 4장까지 여러 각도를 이어 붙일 수 있다. */
async function shotFromFio() {
  if (SHOTS.list.length >= SHOTS.max) { toast(`그림은 ${SHOTS.max}장까지 붙일 수 있습니다 — 입력칸 위의 그림을 ✕로 빼고 다시 누르세요`, true, 5000); return; }
  const btn = $("#fvShotBtn"); if (btn) btn.disabled = true;
  let r = null; try { r = await api("fio_view", 1600); } finally { if (btn) btn.disabled = false; }
  if (!r?.ok || !r.src) return;                               // 못 찍은 이유는 api()가 알림으로
  SHOTS.list.push(r.src); shotsPaint();
  if ($("#tutorPane").hidden && typeof openTutor === "function") await openTutor();
  const input = $("#tutorInput"); input.focus();
  $("#tutorShots")?.scrollIntoView({ block: "nearest" });
  toast(`지금 화면을 입력칸에 붙였습니다 (${SHOTS.list.length}/${SHOTS.max}) — 본 문제를 적고 Enter`, false, 3500);
}
document.addEventListener("click", (e) => { if (e.target.closest("#fvShotBtn")) shotFromFio(); });
(function shotsInit() {
  const input = $("#tutorInput"); if (!input) return;
  input.addEventListener("paste", (e) => {
    const files = [...(e.clipboardData?.items || [])].filter((it) => it.kind === "file" && /^image\//.test(it.type)).map((it) => it.getAsFile());
    if (!files.length) return;
    e.preventDefault(); files.forEach(shotAdd);
  });
  const foot = input.closest(".tutor-foot") || input.parentElement;
  foot.addEventListener("dragover", (e) => { if ([...(e.dataTransfer?.types || [])].includes("Files")) e.preventDefault(); });
  foot.addEventListener("drop", (e) => { const fs = [...(e.dataTransfer?.files || [])].filter((f) => /^image\//.test(f.type)); if (fs.length) { e.preventDefault(); fs.forEach(shotAdd); } });
  foot.addEventListener("click", (e) => { const b = e.target.closest("[data-shotdel]"); if (b) { SHOTS.list.splice(+b.dataset.shotdel, 1); shotsPaint(); } });
  input.addEventListener("keydown", (e) => {                    // 글 없이 그림만 붙이고 Enter → 그림을 보라는 말을 채워 보낸다
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing && SHOTS.list.length && !input.value.trim()) input.value = "붙인 그림을 보고, 보이는 문제를 찾아 알려 줘";
  }, true);
})();
