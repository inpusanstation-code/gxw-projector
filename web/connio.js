/* 연결 대상 · I/O: Modbus · OPC UA 설정 내보내기 · 가져오기 (파이썬 connio.py)
   사용자: "modbus opcua 설정사항도 export import할수 있도록" — 전체(.json) · 엑셀 표(.csv) · 미쓰비시 MX OPC Server 설정(.mdb) */
(function connIoBuild() {
  const grid = $("#view-io .io-grid"); if (!grid) return;
  const row = document.createElement("div");
  row.className = "row gap cio-row";
  row.innerHTML = `<b>연결 설정</b><span class="note">Modbus · OPC UA의 주소와 태그 표</span><span class="grow"></span>
    <button class="btn" id="cioOut">설정 내보내기 ▾</button><button class="btn" id="cioIn" title=".json · .csv · .mdb (MX OPC Server)">설정 가져오기…</button>`;
  grid.before(row);
  $("#cioOut").addEventListener("click", () => {
    if (!P.proj) { toast("먼저 프로젝트를 여세요", true); return; }
    const q = $("#cioOut").getBoundingClientRect();
    ctxMenu(q.left, q.bottom + 2, [["json", "전체 설정 (.json) — 다른 PC의 이 앱으로 옮기기"], ["io", "Modbus 주소표 (.csv) — 엑셀에서 고치기"], ["opc", "OPC UA 태그표 (.csv) — 엑셀에서 고치기"],
      ["mdb", "MX OPC Server 설정 (.mdb) — MX OPC Configurator에서 열기"]].map(([k, label]) => ({ label, run: () => connOut(k) })));
  });
  $("#cioIn").addEventListener("click", connIn);
})();

async function connOut(kind) {
  if (P.mapDirty && !confirm("저장하지 않은 매핑이 있습니다. 저장된 것만 내보냅니다. 계속할까요?")) return;
  const r = await api("conn_export", kind);
  if (r?.ok && r.path) toast(`내보냈습니다: ${r.path}${r.note ? ` — ${r.note}` : ""}`, false, 9000);
}
async function connIn() {
  if (!P.proj) { toast("먼저 프로젝트를 여세요", true); return; }
  const r = await api("conn_import_pick");
  if (!r?.ok || r.cancel) return;
  if (!r.diff.length) { toast(`${r.kind}: 지금 설정과 같습니다 — 바꿀 것이 없습니다`, false, 5000); return; }
  const drop = P.mapDirty ? "\n\n저장하지 않은 매핑 고침은 사라집니다." : "";
  if (!confirm(`${r.kind}을(를) 가져와 이렇게 바꿉니다:\n\n· ${r.diff.join("\n· ")}${r.notes.length ? `\n\n${r.notes.join("\n")}` : ""}${drop}\n\n지금 설정은 백업해 둡니다. 계속할까요?`)) return;
  const a = await api("conn_import_apply", r.path);
  if (!a?.ok) return;
  S.settings = a.settings; P.mapDraft = null; P.mapDirty = false; P.opcTabShown = false;
  refreshProject(a.project); fillFio(); connPaint(); renderMap();
  toast(`가져왔습니다${a.note ? ` — ${a.note}` : ""}`, false, 8000);
}

/* Ctrl+F — 연결 탭의 표(OPC 태그 · Modbus 주소)와 설정 칸에서 찾기. 태그 이름 · 장치 · 주소 · 이름(메모) · 형식, 낱말이 여럿이면 모두 든 줄만 */
const CIOF = { q: "", k: -1 };
const CIOBOX = (() => {
  const holder = document.createElement("div");
  holder.className = "cio-find";
  holder.innerHTML = `<div class="find-box" id="cioFindBox" role="search" hidden><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6"/><path d="M20 20l-4.5-4.5"/></svg><input type="search" id="cioFind" placeholder="찾기 X40, Z1_EMIT, 수위" title="태그 이름·장치·주소·이름 — Enter 다음, Shift+Enter 이전, Esc 닫기" autocomplete="off" spellcheck="false"><span class="fcount" id="cioFindCount" hidden></span><button data-fprev title="이전 (Shift+Enter)">↑</button><button data-fnext title="다음 (Enter)">↓</button><button data-fclose title="닫기 (Esc)">✕</button></div>`;
  $("#view-io").prepend(holder);
  const btn = document.createElement("button");
  btn.className = "btn"; btn.id = "cioFindBtn"; btn.textContent = "찾기"; btn.title = "찾기 (Ctrl+F)";
  $("#cioOut").before(btn);
  const box = findBox("#cioFindBox", "#cioFind", {
    go: (d) => cioGo(d),
    clear: () => { CIOF.q = ""; CIOF.k = -1; cioPaint([]); },
    reopen: () => cioSearch(),
  });
  btn.addEventListener("click", () => box.toggle());
  $("#cioFind").addEventListener("input", () => cioSearch());
  return box;
})();
function cioHits() {
  const words = CIOF.q.split(/\s+/).filter(Boolean), pane = "#view-io [data-connpane]:not([hidden])";
  if (!words.length) return [];
  const rows = [...$$(`${pane} label, ${pane} .endpoint, ${pane} p`), ...$$("#mapGrid tbody tr")].filter((x) => x.getClientRects().length);
  const text = (x) => {                                      // 지금 값 칸은 계속 바뀌니 뺀다
    const own = x.matches("tr") ? [...x.cells].filter((c) => !c.classList.contains("val")).map((c) => c.textContent) : [x.textContent];
    return [...own, ...[...x.querySelectorAll("input, select")].map((i) => i.selectedOptions?.[0]?.textContent ?? i.value)].join(" ").toLowerCase();
  };
  return rows.filter((x) => { const t = text(x); return words.every((w) => t.includes(w)); });
}
function cioPaint(hits) {
  $$("#view-io .cio-hit").forEach((x) => x.classList.remove("cio-hit", "cio-cur"));
  hits.forEach((x, i) => { x.classList.add("cio-hit"); if (i === CIOF.k) x.classList.add("cio-cur"); });
  const c = $("#cioFindCount");
  c.hidden = !CIOF.q; c.textContent = hits.length ? `${CIOF.k + 1}/${hits.length}` : "0/0"; c.classList.toggle("none", !!CIOF.q && !hits.length);
}
function cioSearch() { CIOF.q = $("#cioFind").value.trim().toLowerCase(); CIOF.k = -1; if (CIOF.q) cioGo(1); else cioPaint([]); }
function cioGo(dir) {
  const hits = cioHits(), n = hits.length;
  CIOF.k = !n ? -1 : CIOF.k < 0 ? (dir < 0 ? n - 1 : 0) : (CIOF.k + dir + n) % n;
  cioPaint(hits);
  hits[CIOF.k]?.scrollIntoView({ block: "center" });
}
const cioCtrlF = ctrlF;
ctrlF = function (view) {                                    // 연결 탭을 보고 있으면 이 찾기로 (워치 · 떠 있는 배치도를 마지막에 눌렀으면 예전대로)
  const fio = typeof mapFindWants === "function" && mapFindWants() && $("#fioView").getClientRects().length && getComputedStyle($("#fioView")).visibility !== "hidden";
  if (!$("#view-io").hidden && lastPane !== "watch" && !fio) return CIOBOX.open();
  return cioCtrlF(view);
};
const cioRenderMap = renderMap;
renderMap = function () { cioRenderMap(); if (CIOBOX.isOpen() && CIOF.q) { const h = cioHits(); CIOF.k = Math.min(CIOF.k, h.length - 1); cioPaint(h); } };      // 표를 다시 그려도 찾은 표시는 그대로
$("#connTabs").addEventListener("click", () => { if (CIOBOX.isOpen()) setTimeout(cioSearch, 0); });
