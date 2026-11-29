/* AI 팀 모드(aiteam.py) — 지휘 1 + 작업 팀원 N.
   (사용자: "앱에서도 유저가 AI연결해서 쓸때 지금처럼 여러개의 세션을 여러개로 연결해서 쓸수 있게 만들어줘. 지휘감독 보고 하는 세션이랑, 밑에서 작업하고 속한 세션에 보고하는 세션으로 나눠서")
   QA 입력칸 위 상태 줄의 [AI 팀] 단추로 켠다(gx_team_on). 켜면:
     · 기록 창 자리에 팀 상자 #teamBox — 팀원 카드(이름 · 지휘/작업 · 맡은 범위 · 지금 하는 일 · 상태 · [멈춤]) + 팀 기록(누가 누구에게 무엇을: 사용자 ↔ 지휘 ↔ 작업)
     · 보내기 단추 옆 '받는 사람' #teamTo(기본 지휘 — 특정 팀원에게 바로 보낼 수도)
     · 입력칸의 Enter·[AI에게 시키기]는 팀에게(team_send). AI 한 명 모드(qaSend)는 그대로 — 끄면 예전대로.
   팀 구성(이름 · 맡은 범위 · 공장 조작 권한)은 ⚙ 팀 구성 창에서 고치고 설정 ai_team에 저장한다. */
const TEAM = { on: false, last: 0, timer: null, members: [], busy: false, cfg: null };
const TEAM_STATE = { idle: "쉬는 중", starting: "켜는 중", running: "일하는 중", done: "끝냄", failed: "실패", stopped: "멈춤" };
const TEAM_KIND = { user: "", msg: "", report: "보고", notice: "알림" };
if (typeof AGENT_NOW !== "undefined") AGENT_NOW.unshift([/^gxw_team_/, "팀원과 말을 주고받는 중"]);

function teamDoing(d) {                                       // 팀원의 마지막 기록 한 줄 → 사람 말
  if (!d) return "";
  if (d.kind === "say") return String(d.text || "").replace(/^\s*\[답[^\]]*\]\s*/, "").replace(/\*\*/g, "").split(/\n/)[0].slice(0, 90);
  const name = (/^(\S+)/.exec(d.text || "") || [])[1] || "";
  return (typeof AGENT_NOW !== "undefined" && (AGENT_NOW.find(([re]) => re.test(name)) || [])[1]) || name;
}
function teamMembersPaint(t) {
  const box = $("#teamMembers"); if (!box) return;
  const html = (t?.members || TEAM.members).map((m) => {
    const st = m.state || "idle", run = st === "starting" || st === "running";
    return `<div class="tm-card ${m.role === "lead" ? "lead" : ""} st-${st}" data-tm="${esc(m.name)}" title="${esc(m.scope || "")}">
      <div class="tm-top"><span class="tm-dot"></span><b>${esc(m.name)}</b><span class="tm-role">${m.role === "lead" ? "지휘" : "작업"}</span>${m.control ? `<span class="tm-ctl" title="공장 조작(처음부터 다시 · 강제 · Factory IO 새로 고침 · 장면 고치기)은 이 팀원만 합니다">조작 권한</span>` : ""}</div>
      <div class="tm-scope">${esc(m.scope || "")}</div>
      <div class="tm-now">${run ? `<span class="spin"></span>` : ""}<span class="tm-st">${TEAM_STATE[st] || st}${run && m.sec ? ` ${Math.floor(m.sec / 60)}분` : ""}</span>${run && m.doing ? `<span class="tm-do">· ${esc(teamDoing(m.doing))}</span>` : ""}<span class="grow"></span>${run ? `<button class="btn ghost small" data-tmstop="${esc(m.name)}" title="이 팀원만 멈춥니다">멈춤</button>` : ""}</div>
    </div>`;
  }).join("");
  if (box.dataset.h !== html) { box.dataset.h = html; box.innerHTML = html; }
}
function teamToPaint() {
  const sel = $("#teamTo"); if (!sel) return;
  const keep = sel.value, lead = TEAM.members.find((m) => m.role === "lead");
  const html = TEAM.members.map((m) => `<option value="${m.role === "lead" ? "" : esc(m.name)}">${esc(m.name)}${m.role === "lead" ? " (지휘 · 기본)" : ""}</option>`).join("");
  if (sel.dataset.h !== html) { sel.dataset.h = html; sel.innerHTML = html; sel.value = TEAM.members.some((m) => m.name === keep) ? keep : ""; }
  sel.title = `받는 사람 — 보통은 ${lead?.name || "지휘"}에게 말하면 일을 나눠 맡깁니다. 특정 팀원에게 바로 보낼 수도 있습니다`;
}
function teamLogLine(m) {
  const box = $("#teamLog"); if (!box) return;
  qaLogPin?.(box);
  const me = m.frm === "사용자", app = m.frm === "앱", toUser = m.to === "사용자";
  const cls = me ? "me" : app ? "app" : m.kind === "notice" ? "notice" : m.kind === "report" ? "report" : toUser ? "toUser" : "msg";
  const tag = TEAM_KIND[m.kind] ? `<span class="tl-tag">${TEAM_KIND[m.kind]}</span>` : "";
  const body = m.kind === "report" && typeof qaReportHTML === "function" ? qaReportHTML(m.text) : esc(m.text);
  box.insertAdjacentHTML("beforeend", `<div class="tl tl-${cls}">${typeof qaLogTime === "function" ? qaLogTime(m.at) : ""}<span class="tl-who"><b>${esc(m.frm)}</b> → ${esc(m.to)}</span>${tag}<span class="tl-x rp">${body}</span></div>`);
  qaLogStick?.(box);
}
function teamPaint(t) {
  if (!t) { teamMembersPaint(null); return; }
  TEAM.members = t.members || TEAM.members;
  TEAM.busy = !!t.busy;
  teamMembersPaint(t);
  teamToPaint();
  for (const m of t.msgs || []) { if (m.id > TEAM.last) { teamLogLine(m); TEAM.last = m.id; } }
  const st = $("#teamState");
  if (st) st.innerHTML = t.busy ? `<span class="spin"></span> 팀이 일하는 중 · 일한 횟수 ${t.runs}/${t.budget}${t.design_by ? ` · <b>${esc(t.design_by)}</b>이 설계를 넣는 중` : ""}` : (t.msgs?.length || TEAM.last ? "팀이 쉬는 중 — 지휘에게 말하면 일을 나눠 맡깁니다" : "");
  const stop = $("#teamStopAll"); if (stop) stop.hidden = !t.busy;
}
async function teamTick() {
  clearTimeout(TEAM.timer);
  if (!TEAM.on) return;
  let r = null; try { r = await window.pywebview.api.team_poll(TEAM.last); } catch (e) { /* 다음에 */ }
  if (r?.team) teamPaint(r.team);
  const was = TEAM.wasBusy; TEAM.wasBusy = !!r?.team?.busy;
  if (was && !TEAM.wasBusy) { toast("AI 팀이 일을 마쳤습니다 — 보고를 보세요", false, 5000); if (typeof fixRefresh === "function") { try { await fixRefresh(); } catch (e) { /* 다음에 */ } } }
  TEAM.timer = setTimeout(teamTick, TEAM.wasBusy ? 1000 : 2500);
}
async function teamLoadMembers() {
  const r = await api("team_info");
  if (r?.ok) { TEAM.members = r.members.map((m) => ({ ...m, state: "idle" })); teamMembersPaint(null); teamToPaint(); }
}
function teamSet(on) {
  TEAM.on = !!on; lsSet?.("gx_team_on", on ? "1" : "0");
  $("#qaAgentBox")?.classList.toggle("team-on", TEAM.on);
  $("#teamBox").hidden = !TEAM.on;
  $("#teamTo").hidden = !TEAM.on;
  const b = $("#teamToggle"); if (b) { b.classList.toggle("on", TEAM.on); b.setAttribute("aria-pressed", TEAM.on ? "true" : "false"); }
  const ask = $("#qaAsk"); if (ask) ask.textContent = TEAM.on ? "팀에게 보내기" : (AGENT?.on ? "대기에 올리기" : "AI에게 시키기");
  if (TEAM.on) { teamLoadMembers(); teamTick(); } else clearTimeout(TEAM.timer);
}
async function teamSend() {
  const input = $("#tutorInput"); let text = (input.value || "").trim();
  if (!text) { toast("팀에게 할 말을 적으세요 — 예: 창고 크레인 2가 칸에 못 넣는다, 원인 찾아서 고쳐 줘", true, 5000); input.focus(); return; }
  if (typeof AGENT !== "undefined" && AGENT.on) { toast("AI 한 명이 일하는 중입니다 — 끝난 뒤(또는 멈춘 뒤) 팀에게 보내세요", true, 5000); return; }
  const shown = text;
  if (typeof mentionDetail === "function") text += mentionDetail(text) || "";
  const imgs = typeof shotsTake === "function" ? shotsTake() : [];
  input.value = ""; if (typeof syncClear === "function") syncClear(input);
  const to = $("#teamTo")?.value || "";
  const r = await api("team_send", { text, to, images: imgs });
  if (!r?.ok) { input.value = shown; return; }
  if (r.team) teamPaint(r.team);
  TEAM.wasBusy = true; teamTick();
}
/* ---- 팀 구성 창 ---- */
function teamCfgRow(m) {
  return `<div class="tc-row" data-tcrow>
    <input class="tc-name" value="${esc(m.name || "")}" maxlength="20" placeholder="이름" aria-label="팀원 이름">
    <select class="tc-role" aria-label="역할"><option value="worker"${m.role !== "lead" ? " selected" : ""}>작업</option><option value="lead"${m.role === "lead" ? " selected" : ""}>지휘</option></select>
    <label class="tc-ctl" title="공장 조작(처음부터 다시 돌리기 · 강제 · 장치 쓰기 · Factory IO 새로 고침 · 장면 고치기)을 이 팀원만 하게 합니다 — 한 명만"><input type="checkbox" class="tc-ctlx"${m.control ? " checked" : ""}> 조작 권한</label>
    <button class="btn ghost small" data-tcdel title="이 팀원 빼기">✕</button>
    <textarea class="tc-scope" rows="2" maxlength="600" placeholder="맡은 범위 — 예: 창고(스태커 크레인 · RFID 분류 · 입고·출하 길)" aria-label="맡은 범위">${esc(m.scope || "")}</textarea>
  </div>`;
}
async function teamCfgOpen() {
  const r = await api("team_info"); if (!r?.ok) return;
  TEAM.cfg = r;
  let dlg = $("#teamDlg");
  if (!dlg) {
    dlg = document.createElement("dialog"); dlg.id = "teamDlg"; dlg.className = "team-dlg";
    dlg.innerHTML = `<div class="dlg-head"><h2>AI 팀 구성 <small>지휘 1명 + 작업 팀원</small></h2><button class="btn ghost small" data-close aria-label="닫기">✕</button></div>
      <div class="dlg-body"><p class="note">지휘는 사용자의 말을 받아 일을 나누고 팀원의 보고를 모아 보고합니다(직접 고치지 않음). 작업 팀원은 맡은 범위만 하고 끝나면 지휘에게 보고합니다.
        공장 조작 권한은 한 명만 — 다른 팀원은 그 팀원에게 부탁합니다. 설계 넣기는 한 번에 한 팀원만 됩니다.</p><div id="teamCfgRows"></div>
        <button class="btn small" data-tcadd>＋ 팀원 더하기</button> <button class="btn ghost small" data-tcdefault>기본 팀으로</button></div>
      <div class="dlg-foot"><button class="btn" data-close>닫기</button><button class="btn primary" data-tcsave>저장</button></div>`;
    document.body.append(dlg);
  }
  $("#teamCfgRows").innerHTML = r.members.map(teamCfgRow).join("");
  dlg.showModal();
}
function teamCfgRead() {
  return [...document.querySelectorAll("#teamCfgRows [data-tcrow]")].map((row) => ({
    name: $(".tc-name", row).value.trim(), role: $(".tc-role", row).value, control: $(".tc-ctlx", row).checked, scope: $(".tc-scope", row).value.trim() }));
}
document.addEventListener("click", async (e) => {
  if (e.target.closest("#teamToggle")) { teamSet(!TEAM.on); return; }
  if (e.target.closest("#teamCfgBtn")) { teamCfgOpen(); return; }
  if (e.target.closest("#teamStopAll")) { await api("team_stop", ""); teamTick(); return; }
  const one = e.target.closest("[data-tmstop]"); if (one) { await api("team_stop", one.dataset.tmstop); teamTick(); return; }
  const card = e.target.closest("[data-tm]");
  if (card && TEAM.on) { const sel = $("#teamTo"), m = TEAM.members.find((x) => x.name === card.dataset.tm); if (sel && m) { sel.value = m.role === "lead" ? "" : m.name; $("#tutorInput").focus(); } return; }
  if (e.target.closest("[data-tcadd]")) { $("#teamCfgRows").insertAdjacentHTML("beforeend", teamCfgRow({ name: "", role: "worker", scope: "" })); return; }
  if (e.target.closest("[data-tcdefault]")) { $("#teamCfgRows").innerHTML = (TEAM.cfg?.default || []).map(teamCfgRow).join(""); return; }
  const del = e.target.closest("[data-tcdel]"); if (del) { del.closest("[data-tcrow]").remove(); return; }
  if (e.target.closest("[data-tcsave]")) {
    const rows = teamCfgRead();
    if (rows.filter((m) => m.role === "lead").length > 1) { toast("지휘는 한 명만 둘 수 있습니다", true); return; }
    if (rows.filter((m) => m.control).length > 1) { toast("공장 조작 권한은 한 명만 둘 수 있습니다", true); return; }
    const r = await api("team_save", rows);
    if (r?.ok) { TEAM.members = r.members.map((m) => ({ ...m, state: "idle" })); teamMembersPaint(null); teamToPaint(); $("#teamDlg").close(); toast("팀 구성을 저장했습니다"); }
  }
});
document.addEventListener("change", (e) => {                 // 지휘·조작 권한은 한 명 — 하나를 고르면 다른 줄은 푼다
  if (e.target.matches?.("#teamCfgRows .tc-ctlx") && e.target.checked)
    document.querySelectorAll("#teamCfgRows .tc-ctlx").forEach((c) => { if (c !== e.target) c.checked = false; });
  if (e.target.matches?.("#teamCfgRows .tc-role") && e.target.value === "lead")
    document.querySelectorAll("#teamCfgRows .tc-role").forEach((s) => { if (s !== e.target) s.value = "worker"; });
});
/* 팀이 켜져 있으면 입력칸의 보내기는 팀에게 — AI 한 명 모드의 qaSend는 그대로 둔다 */
(() => {
  if (typeof qaSend !== "function") return;
  const one = qaSend;
  qaSend = function () { return TEAM.on ? teamSend() : one.apply(this, arguments); };     // eslint-disable-line no-global-assign
})();
/* 자리 만들기: 상태 줄에 [AI 팀] · ⚙ / 기록 창 위에 팀 상자 / 보내기 단추 옆에 받는 사람 */
(() => {
  const status = $(".qc-status") || $(".qa-agent-head"), log = $("#qaAgentLog"), ask = $("#qaAsk");
  if (!status || !log || !ask) return;
  const tg = document.createElement("span"); tg.className = "team-tg";
  tg.innerHTML = `<button class="btn ghost small" id="teamToggle" aria-pressed="false" title="AI 팀 모드: 지휘 1명이 사용자의 말을 받아 작업 팀원들(공장 조작 · 창고 · 조립·QC …)에게 나눠 맡기고, 팀원의 보고를 모아 보고합니다">AI 팀</button><button class="btn ghost small" id="teamCfgBtn" title="팀 구성 — 팀원 이름 · 맡은 범위 · 공장 조작 권한">⚙</button>`;
  status.prepend(tg);
  const box = document.createElement("div"); box.id = "teamBox"; box.className = "team-box"; box.hidden = true;
  box.innerHTML = `<div class="team-head"><span class="team-state" id="teamState"></span><span class="grow"></span><button class="btn ghost small" id="teamStopAll" hidden title="팀원 모두를 멈춥니다">팀 멈추기</button></div>
    <div class="team-members" id="teamMembers"></div><div class="team-log view-scroll" id="teamLog"><p class="team-empty">아래 칸에 적으면 지휘에게 갑니다 — 지휘가 일을 나눠 맡기고, 팀원들의 보고를 모아 여기에 보고합니다. 팀원 카드를 누르면 그 팀원에게 바로 보냅니다.</p></div>`;
  log.before(box);
  const sel = document.createElement("select"); sel.id = "teamTo"; sel.className = "team-to"; sel.hidden = true; sel.setAttribute("aria-label", "받는 사람");
  ask.before(sel);
  if (lsGet?.("gx_team_on") === "1") setTimeout(() => teamSet(true), 0);
})();
