/* AI 팀 모드(aiteam.py) — 요청 여러 개를 AI 여러 명이 동시에, 부딪치지 않게.
   (사용자: "동시에 여러 업무를, 유저의 요구를 처리할 수 있도록 … 조작도 전부 다 되게 … 업무의 분담을 너무 칼같이 나누지 말고 한꺼번에 충돌 없이")
   QA 입력칸 위 상태 줄의 [AI 팀] 단추로 켠다(gx_team_on). 켜면 기존 기록 창(#qaAgentLog) **안에서**(창을 따로 두지 않는다):
     · 기록 창 위 #teamBox — 일 목록 #teamTasks(일마다 번호 · 상태 · 맡은 팀원 · 글 / 끝난 일은 결과 첫 줄, ■ = 그 일만 멈춤) ·
       팀원 칩 #teamMembers(지금 하는 일) · 잡힌 자리 #teamLeases(누가 공장 전체 · 장치 · 설계 줄 · 장면을 잡고 있는지, 남은 초)
     · 보내기 단추 옆 '받는 사람' #teamTo — 기본 '누구나'(쉬는 팀원 가운데 잘 맞는 사람이 맡음), 팀원을 고르면 그 팀원에게(일하는 중이면 그 일에 덧붙임)
     · AI가 일하는 중에도 계속 보낼 수 있다 — 보낼 때마다 새 일(동시에 돈다).
   팀원(이름 · 잘 맞는 범위 · 조율)과 동시에 일하는 AI 수는 ⚙ 팀 구성 창에서 — 설정 ai_team · ai_team_max. */
const TEAM = { on: false, last: 0, timer: null, members: [], busy: false, cfg: null, tasks: [], leases: [] };
const TEAM_STATE = { idle: "쉬는 중", starting: "켜는 중", running: "일하는 중", done: "끝냄", failed: "실패", stopped: "멈춤" };
const TASK_STATE = { queued: "기다림", running: "하는 중", waiting: "맡긴 결과 기다림", done: "끝", failed: "실패", stopped: "멈춤" };
const TEAM_KIND = { user: "", msg: "", report: "보고", notice: "알림" };
if (typeof AGENT_NOW !== "undefined") AGENT_NOW.unshift([/^gxw_team_(lock|unlock)/, "자리를 잡거나 푸는 중"], [/^gxw_team_/, "팀원과 일을 나누는 중"]);

function teamDoing(d) {                                       // 팀원의 마지막 기록 한 줄 → 사람 말
  if (!d) return "";
  if (d.kind === "say") return String(d.text || "").replace(/^\s*\[답[^\]]*\]\s*/, "").replace(/\*\*/g, "").split(/\n/)[0].slice(0, 90);
  const name = (/^(\S+)/.exec(d.text || "") || [])[1] || "";
  return (typeof AGENT_NOW !== "undefined" && (AGENT_NOW.find(([re]) => re.test(name)) || [])[1]) || name;
}
function teamSetHTML(box, html) { if (box && box.dataset.h !== html) { box.dataset.h = html; box.innerHTML = html; } }
function teamMembersPaint(t) {
  const html = (t?.members || TEAM.members).map((m) => {
    const st = m.state || "idle", run = st === "starting" || st === "running";
    const tip = `${m.role === "coord" ? "조율 — 큰 요청을 나눠 맡기기 좋음" : "작업"}${m.helper ? " · 일이 몰려 앱이 더 띄운 도우미" : ""} — 잘 맞는 범위: ${m.scope || "무엇이든"}\n누르면 이 팀원에게 바로 보냅니다`;
    const what = run ? (m.doing ? esc(teamDoing(m.doing)) : TEAM_STATE[st]) + (m.task ? ` · 일 #${m.task}` : "") + (m.sec ? ` · ${Math.floor(m.sec / 60)}분` : "") : (st === "idle" ? "" : TEAM_STATE[st] || st);
    return `<span class="tm-chip ${m.role === "coord" ? "lead" : ""} ${m.helper ? "helper" : ""} st-${st}" data-tm="${esc(m.name)}" title="${esc(tip)}">
      ${run ? `<span class="spin"></span>` : `<span class="tm-dot"></span>`}<b>${esc(m.name)}</b><span class="tm-st">${what}</span>${run ? `<button class="tm-x" data-tmstop="${esc(m.name)}" title="이 팀원만 멈춥니다" aria-label="${esc(m.name)} 멈춤">■</button>` : ""}
    </span>`;
  }).join("");
  teamSetHTML($("#teamMembers"), html);
}
function teamTasksPaint() {
  const all = TEAM.tasks || [];
  const open = all.filter((x) => ["queued", "running", "waiting"].includes(x.state));
  const done = all.filter((x) => !["queued", "running", "waiting"].includes(x.state)).slice(-3);
  const row = (x) => {
    const live = ["queued", "running", "waiting"].includes(x.state);
    const who = x.owner || (x.to ? `${x.to} 앞` : "누구나");
    const res = !live && x.result ? String(x.result).split(/\n/)[0].slice(0, 120) : "";
    const tip = `일 #${x.id}${x.parent ? ` (일 #${x.parent}에서 나눠 맡김)` : ""} — ${x.frm === "사용자" ? "사용자의 요청" : x.frm + "이(가) 맡김"}\n${x.text}${x.result ? "\n\n결과: " + x.result : ""}`;
    return `<div class="tt-row st-${x.state}${x.parent ? " sub" : ""}" title="${esc(tip)}">
      <span class="tt-id">#${x.id}</span><span class="tt-st">${x.state === "running" ? `<span class="spin"></span>` : ""}${TASK_STATE[x.state] || x.state}</span>
      <b class="tt-who">${esc(who)}</b><span class="tt-x">${esc(res || x.text.split(/\n/)[0].slice(0, 120))}</span>${x.sec ? `<span class="tt-sec">${x.sec >= 60 ? Math.floor(x.sec / 60) + "분" : x.sec + "초"}</span>` : ""}
      ${live ? `<button class="tm-x" data-ttstop="#${x.id}" title="이 일만 멈춥니다" aria-label="일 #${x.id} 멈춤">■</button>` : ""}
    </div>`;
  };
  teamSetHTML($("#teamTasks"), open.length || done.length ? open.map(row).join("") + done.map(row).join("") : `<div class="tt-empty">아직 맡긴 일이 없습니다 — 적어 보내면 일 하나가 되고, 여러 개를 보내면 동시에 처리합니다</div>`);
}
function teamLeasesPaint() {
  const ls = TEAM.leases || [];
  const html = ls.length ? `<span class="tl-lab">잡힌 자리</span>` + ls.map((x) => `<span class="tl-lease ${x.kind}" title="${esc(`${x.who}이(가) ${x.label}을(를) ${x.kind === "hold" ? "잡아 둠" : "쓰는 중"} — ${x.why || ""}\n다른 팀원이 이 자리를 쓰려면 풀릴 때까지 기다립니다(저절로 풀림)`)}">🔒 <b>${esc(x.who)}</b> ${esc(x.label)}${x.kind === "hold" && x.left ? ` · ${x.left}초` : ""}</span>`).join("") : "";
  const box = $("#teamLeases"); if (box) box.hidden = !ls.length;
  teamSetHTML(box, html);
}
function teamToPaint() {
  const sel = $("#teamTo"); if (!sel) return;
  const keep = sel.value;
  const html = `<option value="">누구나 (기본)</option>` + TEAM.members.filter((m) => !m.helper).map((m) => `<option value="${esc(m.name)}">${esc(m.name)}</option>`).join("");
  if (sel.dataset.h !== html) { sel.dataset.h = html; sel.innerHTML = html; sel.value = TEAM.members.some((m) => m.name === keep) ? keep : ""; }
  sel.title = "받는 사람 — '누구나'면 쉬는 팀원 가운데 잘 맞는 사람이 맡습니다(모두 바쁘면 도우미를 더 띄움). 팀원을 고르면 그 팀원에게 — 일하는 중이면 지금 하는 일에 덧붙입니다";
}
function teamLogLine(m) {
  const box = $("#qaAgentLog"); if (!box) return;                 // 기존 기록 창에 이어 쌓는다(따로 창을 두지 않음)
  box.hidden = false; $("#qaAgentBox")?.classList.add("live");
  qaLogPin?.(box);
  const me = m.frm === "사용자", app = m.frm === "앱", toUser = m.to === "사용자";
  const cls = me ? "me" : app ? "app" : m.kind === "notice" ? "notice" : m.kind === "report" ? "report" : toUser ? "toUser" : "msg";
  const tag = (TEAM_KIND[m.kind] ? `<span class="tl-tag">${TEAM_KIND[m.kind]}</span>` : "") + (m.task ? `<span class="tl-tag">일 #${m.task}</span>` : "");
  const body = m.kind === "report" && typeof qaReportHTML === "function" ? qaReportHTML(m.text) : esc(m.text);
  box.insertAdjacentHTML("beforeend", `<div class="al tl tl-${cls}">${typeof qaLogTime === "function" ? qaLogTime(m.at) : ""}<span class="tl-who"><b>${esc(m.frm)}</b> → ${esc(m.to)}</span>${tag}<span class="tl-x rp">${body}</span></div>`);
  qaLogStick?.(box);
}
function teamPaint(t) {
  if (!t) { teamMembersPaint(null); return; }
  TEAM.members = t.members || TEAM.members;
  TEAM.tasks = t.tasks || TEAM.tasks;
  TEAM.leases = t.leases || [];
  TEAM.busy = !!t.busy;
  teamMembersPaint(t); teamTasksPaint(); teamLeasesPaint(); teamToPaint();
  for (const m of t.msgs || []) { if (m.id > TEAM.last) { teamLogLine(m); TEAM.last = m.id; } }
  const open = (t.tasks || []).filter((x) => ["queued", "running", "waiting"].includes(x.state)).length;
  const st = $("#teamState");
  if (st) st.innerHTML = t.busy ? `<span class="spin"></span> 일 ${open}개 처리 중 · AI ${t.running || 0}/${t.max_parallel || "?"}명이 동시에` : "AI 팀 — 적어 보내면 일 하나 · 여러 개를 보내면 동시에 · 칩을 누르면 그 팀원에게";
  const stop = $("#teamStopAll"); if (stop) stop.hidden = !t.busy;
}
async function teamTick() {
  clearTimeout(TEAM.timer);
  if (!TEAM.on) return;
  let r = null; try { r = await window.pywebview.api.team_poll(TEAM.last); } catch (e) { /* 다음에 */ }
  if (r?.team) teamPaint(r.team);
  const was = TEAM.wasBusy; TEAM.wasBusy = !!r?.team?.busy;
  if (was && !TEAM.wasBusy) { toast("AI 팀이 맡은 일을 모두 마쳤습니다 — 일마다 보고를 보세요", false, 5000); if (typeof fixRefresh === "function") { try { await fixRefresh(); } catch (e) { /* 다음에 */ } } }
  TEAM.timer = setTimeout(teamTick, TEAM.wasBusy ? 1000 : 2500);
}
async function teamLoadMembers() {
  const r = await api("team_info");
  if (r?.ok) { TEAM.members = r.members.map((m) => ({ ...m, state: "idle" })); teamMembersPaint(null); teamTasksPaint(); teamToPaint(); }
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
  if (!text) { toast("팀에게 할 일을 적으세요 — 예: 창고 크레인 2가 칸에 못 넣는다, 원인 찾아서 고쳐 줘 (여러 개를 따로 보내면 동시에 처리합니다)", true, 5000); input.focus(); return; }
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
    <select class="tc-role" aria-label="잘 하는 일"><option value="worker"${m.role !== "coord" && m.role !== "lead" ? " selected" : ""}>작업</option><option value="coord"${m.role === "coord" || m.role === "lead" ? " selected" : ""}>조율(큰 요청 나누기)</option></select>
    <button class="btn ghost small" data-tcdel title="이 팀원 빼기">✕</button>
    <textarea class="tc-scope" rows="2" maxlength="600" placeholder="잘 맞는 범위 — 예: 창고(스태커 크레인 · RFID 분류 · 입고·출하 길). 벽이 아니라 '누구나'로 온 일을 나눌 때의 힌트입니다" aria-label="잘 맞는 범위">${esc(m.scope || "")}</textarea>
  </div>`;
}
async function teamCfgOpen() {
  const r = await api("team_info"); if (!r?.ok) return;
  TEAM.cfg = r;
  let dlg = $("#teamDlg");
  if (!dlg) {
    dlg = document.createElement("dialog"); dlg.id = "teamDlg"; dlg.className = "team-dlg";
    dlg.innerHTML = `<div class="dlg-head"><h2>AI 팀 구성 <small>요청마다 일 하나 · 여럿이 동시에</small></h2><button class="btn ghost small" data-close aria-label="닫기">✕</button></div>
      <div class="dlg-body"><p class="note">보낸 말 하나가 일 하나가 됩니다. '누구나'로 보내면 쉬는 팀원 가운데 범위가 잘 맞는 사람이 맡고, 모두 바쁘면 앱이 도우미를 더 띄웁니다(아래 최대 수까지).
        모든 팀원이 공장 조작·설계 넣기를 할 수 있습니다 — 대신 앱이 쓰는 자리(공장 전체 · 장치 · 설계 줄 · 장면)를 잠가, 같은 자리를 둘이 동시에 건드리면 뒤에 온 쪽이 기다리거나 누가 쓰는 중인지 듣고 물러납니다.
        조율 팀원은 큰 요청을 나눠 맡기는 일을 잘 하는 사람일 뿐, 꼭 거쳐야 하는 곳이 아닙니다.</p>
        <label class="tc-max">동시에 일하는 AI 최대 <input type="number" id="teamMax" min="1" max="8" step="1"> 명</label>
        <div id="teamCfgRows"></div>
        <button class="btn small" data-tcadd>＋ 팀원 더하기</button> <button class="btn ghost small" data-tcdefault>기본 팀으로</button></div>
      <div class="dlg-foot"><button class="btn" data-close>닫기</button><button class="btn primary" data-tcsave>저장</button></div>`;
    document.body.append(dlg);
  }
  $("#teamCfgRows").innerHTML = r.members.map(teamCfgRow).join("");
  $("#teamMax").value = r.max || 4;
  dlg.showModal();
}
function teamCfgRead() {
  return [...document.querySelectorAll("#teamCfgRows [data-tcrow]")].map((row) => ({
    name: $(".tc-name", row).value.trim(), role: $(".tc-role", row).value, scope: $(".tc-scope", row).value.trim() }));
}
document.addEventListener("click", async (e) => {
  if (e.target.closest("#teamToggle")) { teamSet(!TEAM.on); return; }
  if (e.target.closest("#teamCfgBtn")) { teamCfgOpen(); return; }
  if (e.target.closest("#teamStopAll")) { await api("team_stop", ""); teamTick(); return; }
  const one = e.target.closest("[data-tmstop]"); if (one) { await api("team_stop", one.dataset.tmstop); teamTick(); return; }
  const job = e.target.closest("[data-ttstop]"); if (job) { await api("team_stop", job.dataset.ttstop); teamTick(); return; }
  const card = e.target.closest("[data-tm]");
  if (card && TEAM.on) { const sel = $("#teamTo"), m = TEAM.members.find((x) => x.name === card.dataset.tm); if (sel && m && !m.helper) { sel.value = m.name; $("#tutorInput").focus(); } return; }
  if (e.target.closest("[data-tcadd]")) { $("#teamCfgRows").insertAdjacentHTML("beforeend", teamCfgRow({ name: "", role: "worker", scope: "" })); return; }
  if (e.target.closest("[data-tcdefault]")) { $("#teamCfgRows").innerHTML = (TEAM.cfg?.default || []).map(teamCfgRow).join(""); return; }
  const del = e.target.closest("[data-tcdel]"); if (del) { del.closest("[data-tcrow]").remove(); return; }
  if (e.target.closest("[data-tcsave]")) {
    const rows = teamCfgRead().filter((m) => m.name);
    if (!rows.length) { toast("팀원을 한 명 이상 두세요", true); return; }
    const r = await api("team_save", { members: rows, max: Number($("#teamMax").value) || 4 });
    if (r?.ok) { TEAM.members = r.members.map((m) => ({ ...m, state: "idle" })); teamMembersPaint(null); teamToPaint(); $("#teamDlg").close(); toast(`팀 구성을 저장했습니다 — 동시에 최대 ${r.max}명`); }
  }
});
/* 팀이 켜져 있으면 입력칸의 보내기는 팀에게 — AI 한 명 모드의 qaSend는 그대로 둔다 */
(() => {
  if (typeof qaSend !== "function") return;
  const one = qaSend;
  qaSend = function () { return TEAM.on ? teamSend() : one.apply(this, arguments); };     // eslint-disable-line no-global-assign
})();
/* 자리 만들기: 상태 줄에 [AI 팀] · ⚙ / 기록 창 위에 팀 상자(일 목록 · 팀원 · 잡힌 자리) / 보내기 단추 옆에 받는 사람 */
(() => {
  const status = $(".qc-status") || $(".qa-agent-head"), log = $("#qaAgentLog"), ask = $("#qaAsk");
  if (!status || !log || !ask) return;
  const tg = document.createElement("span"); tg.className = "team-tg";
  tg.innerHTML = `<button class="btn ghost small" id="teamToggle" aria-pressed="false" title="AI 팀 모드: 보낸 말마다 일 하나 — AI 여러 명이 동시에 처리합니다. 모두 공장 조작까지 하고, 같은 자리(공장 전체 · 장치 · 설계 줄 · 장면)는 앱이 잠가 부딪치지 않게 합니다">AI 팀</button><button class="btn ghost small" id="teamCfgBtn" title="팀 구성 — 팀원 이름 · 잘 맞는 범위 · 동시에 일하는 AI 수">⚙</button>`;
  status.prepend(tg);
  const box = document.createElement("div"); box.id = "teamBox"; box.className = "team-box"; box.hidden = true;
  box.innerHTML = `<div class="team-head"><span class="team-state" id="teamState"></span><span class="grow"></span><button class="btn ghost small" id="teamStopAll" hidden title="모든 일과 팀원을 멈춥니다">팀 멈추기</button></div>
    <div class="team-members" id="teamMembers"></div>
    <div class="team-tasks" id="teamTasks" aria-label="맡긴 일"></div>
    <div class="team-leases" id="teamLeases" hidden aria-label="잡힌 자리"></div>`;
  log.before(box);
  const sel = document.createElement("select"); sel.id = "teamTo"; sel.className = "team-to"; sel.hidden = true; sel.setAttribute("aria-label", "받는 사람");
  ask.before(sel);
  if (lsGet?.("gx_team_on") === "1") setTimeout(() => teamSet(true), 0);
})();
