/* QA·요청 입력칸 정리(사용자: "qa 입력부분이 너무 작고 정리되어 있지 않으니 uiux를 보기좋고 직관적이게").
   예전: 입력칸 위에 [AI에게 시키기]·[멈추기]·상태 글·[자세히]·[직접 위치 보정]·[되돌리기]·[처음부터 다시]·[공장 전체 맡기기]가 한 줄에 뒤섞여 줄바꿈되고, 입력칸은 두 줄.
   지금(도구를 쥔 AI 모드 — QA 중이거나 설계가 있는 프로젝트, `#tutorPane.qa-on` / `.agent-ok`):
     ① 상태 줄 .qc-status — AI가 하는 일·시간·모델 · [자세히]
     ② 입력 카드 .qc-card — 큰 입력칸(글이 길면 늘어남) + 그 안 아래 줄: 도움말(Enter 보내기 · Shift+Enter 줄바꿈 · Ctrl+V 그림 · 배치도 우클릭 = 설비 언급) · [멈추기] [AI에게 시키기]
     ③ 공장 도구 줄 .qc-tools — 직접 위치 보정 · 되돌리기 · 처음부터 다시 | 공장 전체 맡기기
   요소는 옮기기만 한다(id·처리기는 그대로). 그 밖의 모드(예전 해설)는 입력칸 + 단추 묶음 그대로. */
(() => {
  const foot = $(".tutor-foot"), input = $("#tutorInput"), head = $(".qa-agent-head");
  if (!foot || !input || !head) return;
  const div = (cls) => { const d = document.createElement("div"); d.className = cls; return d; };
  const status = div("qc-status qc-only"), card = div("qc-card"), send = div("qc-send qc-only"), tools = div("qc-tools qc-only");
  // ① 상태
  status.append($("#qaAgentState"), Object.assign(document.createElement("span"), { className: "grow" }), $(".qa-agent-detail"));
  // ② 입력 카드: 입력칸을 감싸고, 그 아래 줄에 도움말 + 보내기
  input.before(card); card.append(input, send);
  const hint = div("qc-hint");
  hint.innerHTML = "<kbd>Enter</kbd> 보내기 · <kbd>Shift</kbd>+<kbd>Enter</kbd> 줄바꿈 · <kbd>Ctrl</kbd>+<kbd>V</kbd> 그림 붙이기 · 배치도 우클릭 = 설비 언급";
  send.append(hint, $("#qaAgentStop"), $("#qaAsk"));
  // ③ 공장 도구
  const g = Object.assign(document.createElement("span"), { className: "grow" });
  tools.append($("#manualFix"), $("#qaUndo2"), $("#qaRerun2"), g, $("#qaAgent"));
  for (const b of tools.querySelectorAll(".btn")) b.classList.add("ghost");
  foot.prepend(status); foot.append(tools);
  head.remove();
  // 입력칸은 글 길이만큼 늘어난다(도구 AI 모드에서만 — 예전 해설은 그대로)
  const grow = () => {
    const pane = $("#tutorPane");
    if (!(pane.classList.contains("qa-on") || pane.classList.contains("agent-ok"))) { input.style.height = ""; return; }
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight + 2, Math.round(innerHeight * 0.3)) + "px";
  };
  input.addEventListener("input", grow);
  new MutationObserver(grow).observe($("#tutorPane"), { attributes: true, attributeFilter: ["class"] });
  // 보내면 비워지므로(값을 코드가 바꿈 — input 이벤트가 안 난다) 잠깐 뒤 다시 잰다
  $("#qaAsk").addEventListener("click", () => setTimeout(grow, 50));
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") setTimeout(grow, 50); });
})();
