/* 앱이 스스로 Factory IO 장면 파일을 고치려 할 때 묻기 · 고친 기록과 [되돌리기] (파이썬 Api._scene_auto · scene_edit_answer · scene_auto_apply · scene_edits · scene_edit_undo, gxw_ladder/sceneguard.py)
   설정 scene_edit = ask(장면마다 한 번 묻기, 기본) | auto | never. 파이썬이 결과에 scene_ask {path, name, items}를 붙이면 common.js의 api()가 sceneAsk를 부른다.
   (2026-11-30: 다른 사람의 OPC 장면을 열어 QA를 켜자 앱이 묻지 않고 위 카메라 110대 · Modbus 제어 태그를 넣었다) */
const SCASK = { asked: {} };
const SCASK_WHO = { user: "단추", auto: "앱(자동)", ai: "AI" };

async function sceneAsk(a, name, args) {
  if (!a?.path || SCASK.asked[a.path]) return;
  SCASK.asked[a.path] = true;
  const yes = confirm(`앱이 이 Factory IO 장면 파일을 고치려고 합니다:\n${a.name}\n\n${(a.items || []).map((x) => "· " + x).join("\n")}\n\n`
    + "· 고치기 전 모습은 같은 폴더에 백업(.gxw-orig-…)으로 남고, 설정 → Factory IO 장면 파일 → [최근 장면 고침]에서 되돌릴 수 있습니다.\n"
    + "· Factory IO에 그 장면이 열려 있으면 다시 열어야 반영됩니다(Factory IO에서 저장하지 않은 변경은 사라집니다).\n\n"
    + "이 장면은 앱이 고쳐도 될까요?\n[확인] 고쳐도 됨   [취소] 이 장면은 고치지 않음   (장면마다 한 번만 묻습니다)");
  try { await window.pywebview.api.scene_edit_answer(a.path, yes); } catch (e) { return; }
  if (name === "fio_refresh_start") {                       // 새로 고침은 대답을 기억한 뒤 그대로 다시(아니오면 드라이버는 그대로 두고 연다)
    const rt = (args && args[0]) || {};
    fioRefresh(rt.reopen !== false, false, a.path);
    return;
  }
  if (!yes) { toast("이 장면 파일은 앱이 고치지 않습니다 — 설정 → Factory IO 장면 파일에서 바꿀 수 있습니다", false, 6000); return; }
  const r = await api("scene_auto_apply", a.path);
  if (!r?.ok || !r.need_reopen) return;
  toast(`${r.done.join(" · ")}을(를) 장면 파일에 넣었습니다(백업을 남김)` + (name === "scene_info" ? "" : " — Factory IO가 장면을 다시 엽니다"), false, 7000);
  if (name !== "scene_info") { lsSet("gx_fr_ok", "1"); fioRefresh(true, false, a.path); }
}

async function sceneEditsPaint() {
  const box = $("#sceneEditsList");
  if (!box) return;
  const r = await api("scene_edits", null, 60);
  const list = r?.edits || [];
  if (!list.length) { box.innerHTML = `<p class="note">앱이 고친 장면 파일이 없습니다.</p>`; return; }
  box.innerHTML = `<table class="se-table"><tr><th>때</th><th>장면</th><th>무엇</th><th>누가</th><th></th></tr>`
    + list.map((e) => `<tr><td>${esc(e.t || "")}</td><td title="${esc(e.path || "")}">${esc(e.name || "")}</td><td>${esc(e.label || e.what || "")}${e.detail ? ` <small>${esc(e.detail)}</small>` : ""}</td>`
      + `<td>${esc(SCASK_WHO[e.who] || e.who || "")}</td><td>${e.can_undo ? `<button type="button" class="btn small" data-seundo="${esc(e.id)}" title="${esc(e.backup || "")}">되돌리기</button>` : ""}</td></tr>`).join("")
    + `</table><p class="note">[되돌리기] = 그 장면을 앱이 이번에 처음 고치기 전 모습(백업)으로 — 그 뒤의 고침도 함께 돌아갑니다. 지금 모습은 따로 백업해 둡니다. Factory IO는 장면을 다시 열어야 봅니다.</p>`;
}

document.addEventListener("click", async (e) => {
  if (e.target.closest("#sceneEditsBtn")) { const b = $("#sceneEditsList"); if (b) { b.hidden = !b.hidden; if (!b.hidden) sceneEditsPaint(); } return; }
  if (e.target.closest("#sceneEditForget")) {
    const r = await api("scene_edit_forget");
    if (r?.ok) { SCASK.asked = {}; toast("장면마다 한 대답을 지웠습니다 — 다음에 다시 묻습니다"); }
    return;
  }
  const u = e.target.closest("[data-seundo]");
  if (!u) return;
  if (!confirm("그 장면 파일을 앱이 고치기 전 모습(백업)으로 되돌릴까요?\n\n· 지금 모습도 백업으로 남깁니다.\n· Factory IO에 그 장면이 열려 있으면 저장하지 말고 다시 여세요.")) return;
  const r = await api("scene_edit_undo", u.dataset.seundo);
  if (r?.ok) { toast("되돌렸습니다 — Factory IO에서 장면을 다시 열면 반영됩니다", false, 6000); sceneEditsPaint(); }
});
