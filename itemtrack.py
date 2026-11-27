"""아이템 추적 (사용자: "아이템의 흐름 자체를 추적하게 … 유저가 특정 아이템을 클릭해서 그 아이템과 관련된 문제를 지적하면 그에 맞춰 고치게").

Factory IO는 아이템의 위치를 밖으로 알려 주지 않는다(태그와 화면 그림뿐). 그래서 **센서가 바뀐 순간으로 추정**한다:
공정 설계의 줄마다 '지나가는 센서의 순서'(checkpoints = 시작 지점 + 단계마다 넘어가는 센서)를 알고 있으므로,
- 첫 센서가 반응하면 새 아이템,
- i번째 센서가 반응하면 그 바로 뒤에 있던 아이템(가장 앞선 것)이 i까지 왔다고 본다,
- 마지막 센서(끝 지점)에 닿으면 끝.
센서 사이의 정확한 자리는 모른다 — 그 구간을 지난 아이템들의 걸린 시간(가운데값)으로 어림한다.
**어림이다**: 아이템이 떨어지거나 센서가 못 보면 어긋난다. 같은 구간에 여럿이면 앞선 것부터 넘긴다.
"""
from __future__ import annotations

import statistics
import threading
import time

STALL_SEC = 15.0            # 한 구간에 이보다 오래(그리고 보통 걸리던 시간의 2.5배 넘게) 있으면 '멈춤'
MAX_ITEMS = 80
PRESENCE = __import__("re").compile(r"Photoelectric|Capacitive|LightArray|VisionSensor|RFID", __import__("re").I)
DEBOUNCE = 0.6              # 같은 센서의 도착이 이보다 빨리 또 오면 같은 아이템으로 본다
SKIP_MAX = 1                # 센서 하나를 못 봤어도(건너뛰어도) 다음 센서에서 그 아이템을 이어 준다
DONE_KEEP = 30.0            # 끝까지 간 아이템을 '완료'로 이만큼 보여 준 뒤 지운다


def checkpoints(norm: dict) -> list[list[dict]]:
    """정리된 설계 → 줄마다 [{dev, edge 'on'|'off', k(그 센서를 기다리는 단계 번호, 시작 지점은 0)}] — 본 흐름이 0번 줄"""
    out = []
    for sq in [norm] + list(norm.get("lines") or []):
        cps = []
        if sq.get("start"):
            cps.append({"dev": sq["start"], "edge": "on", "k": 0})
        for k, st in enumerate(sq.get("steps") or [], 1):
            import flowgen
            u = flowgen.main_cond(st.get("until")) or {}
            if u.get("type") in ("on", "off") and u.get("dev"):
                if cps and cps[-1]["dev"] == u["dev"] and cps[-1]["edge"] == u["type"]:
                    continue                                  # 같은 센서를 잇달아 기다리는 단계 — 한 지점
                cps.append({"dev": u["dev"], "edge": u["type"], "k": k})
        out.append(cps)
    return out


class Tracker:
    """센서 값을 계속 넣어 주면(feed) 아이템이 어디쯤인지 추정한다. 스레드는 start()가 돌린다(시험은 feed만 쓴다)."""

    def __init__(self, cps: list[list[dict]], names: dict | None = None, line_names: list[str] | None = None, counted: list | None = None,
                 prefabs: dict | None = None):
        self.cps, self.names = cps, names or {}
        # presence[q][i] = 그 지점의 센서가 **부품을 직접 보는 센서**(광전·정전용량·비전 …)인가 — 그런 센서가 반응하면 거기에 아이템이 있는 것이 확실하다.
        # 설비의 되돌림 신호(Is Busy · Moving Z · 리밋 · 엘리베이터의 유도형 센서)는 아이템이 없어도 바뀐다.
        pf = prefabs or {}
        self.presence = [[bool(PRESENCE.search(pf.get(c["dev"], ""))) for c in line] for line in cps]
        # counted[q] = 그 줄에 끝 지점 센서가 있어 완료를 순서 회로가 센다 → 마지막 센서에 닿은 것만으로는 '완료'가 아니다(끝 지점을 지나야 한다)
        self.counted = list(counted or [])
        self.line_names = line_names or [("본 흐름" if q == 0 else f"병렬 줄 {q}") for q in range(len(cps))]
        # 줄을 구간으로 나눈 설계(모듈 — 인입 · 조립 · 팔레트 · 창고 …)에서는 **앞 줄의 마지막 센서 = 다음 줄의 첫 센서**다 → 그 센서에서 아이템을 새로 만들지 않고
        # 같은 아이템을 다음 줄로 넘긴다(사용자: "멈춘 장비를 보여주지 말고 나온 아이템의 상태와 위치를 따라가게" — 예전엔 줄마다 새 번호가 생겨 목록이 줄(설비) 목록처럼 보였다).
        self.feeds_into = {}                                  # 줄 q → 그 줄의 첫 센서로 끝나는 앞 줄들
        for q, line in enumerate(cps):
            if line:
                self.feeds_into[q] = [p for p, other in enumerate(cps) if p != q and len(other) > 1 and other[-1]["dev"] == line[0]["dev"] and other[-1]["edge"] == line[0]["edge"]]
        self.has_next = {p for ps in self.feeds_into.values() for p in ps}      # 뒤에 이어지는 줄이 있는 줄 — 그 끝은 '완료'가 아니다
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.reset()

    def reset(self, quiet: float = 0.0):
        """처음부터 — quiet(초) 동안은 센서가 바뀌어도 아이템으로 세지 않는다(Factory IO가 리셋되며 센서들이 제자리 값으로 돌아오는 것을 도착으로 세던 것)"""
        with getattr(self, "lock", threading.Lock()):
            self.items, self.seq, self.prev, self.counts = [], 0, {}, None
            self.seg = {}                                     # (줄, i) → i-1 → i 구간에 걸린 시간들
            self.last = {}                                    # (줄, i) → 그 센서의 마지막 도착 시각(깜빡임 거르기)
            self.handed = {}                                  # (줄, i) → 그 도착을 다음 줄로 넘긴 시각(같은 센서 사건을 두 번 세지 않게)
            self.quiet_until = time.time() + quiet if quiet else 0.0
            self.ks = None                                    # 줄마다 지금 단계(feed의 values["_steps"]) — 모르면 None

    def devices(self) -> list[str]:
        return sorted({c["dev"] for cps in self.cps for c in cps})

    def feed(self, values: dict, now: float | None = None):
        """values = {장치: 켜짐?} — 바뀐 센서를 보고 아이템을 옮긴다"""
        now = time.time() if now is None else now
        with self.lock:
            for q, cps in enumerate(self.cps):
                for i, c in enumerate(cps):
                    v = bool(values.get(c["dev"]))
                    key = (q, i)
                    was = self.prev.get(key)
                    self.prev[key] = v
                    if was is None or was == v or v != (c["edge"] == "on"):
                        continue                              # 처음 본 값이거나, 도착이 아닌 쪽으로 바뀜
                    if now < self.quiet_until or now - self.last.get(key, -1e9) < DEBOUNCE:
                        continue                              # 리셋 직후이거나 같은 센서가 방금 반응했다(한 아이템이 지나가며 깜빡임)
                    self.last[key] = now
                    self._arrive(q, i, now)
            # 줄의 단계(순서 회로)를 알면: **줄이 한 바퀴를 끝내고 0단계로 돌아갔다 = 그 줄이 맡던 아이템은 그 구간을 떠났다**(밀려 나갔거나 · 다음으로 넘어갔거나)
            # → 아직 그 줄에 남아 있는 아이템은 끝난 것이다(사용자: 푸셔가 밀어낸 불량품이 목록에 '139초째 서 있음'으로 남았다 — 뒤쪽 센서가 푸셔의 리밋이라 '도착'이 없었다)
            ks = values.get("_steps")
            if isinstance(ks, (list, tuple)):
                prev = self.ks
                if prev is not None:
                    for q in range(min(len(ks), len(prev), len(self.cps))):
                        if prev[q] >= 1 and ks[q] == 0:
                            for it in self.items:
                                if it["line"] == q and not it["done"]:
                                    it["done"], it["left"] = now, True
                # 시작 센서에 닿았는데 그 줄이 끝내 움직이지 않았다(조건이 안 맞아 그 줄이 받지 않은 부품 — 불량품은 검사 줄이 아니라 배출 줄이 맡는다) → 그 줄의 아이템이 아니다
                drop = []
                for it in self.items:
                    q = it["line"]
                    if it["done"] or q >= len(ks):
                        continue
                    if ks[q] >= 1:
                        it["act"] = True
                    elif not it.get("act") and it["idx"] == 0 and not it.get("path") and now - it["t"] > 3.0:
                        drop.append(it)
                if drop:
                    self.items = [it for it in self.items if it not in drop]
                self.ks = list(ks)
            self.items = [it for it in self.items if not (it["done"] and now - it["done"] > DONE_KEEP)][-MAX_ITEMS:]

    def note_done(self, counts: list, now: float | None = None):
        """줄마다의 완료 횟수(순서 회로가 끝 지점에서 세는 수)가 늘었으면 그 줄의 가장 앞선 아이템을 '완료'로 —
        마지막 단계가 시간 대기라 마지막 센서 뒤에도 아이템이 남아 '멈춤'으로 보이던 것을 막는다(사용자: "공정의 마지막으로 와서 멈춘 거면 완료됐다고 표기")"""
        now = time.time() if now is None else now
        with self.lock:
            prev = getattr(self, "counts", None)
            self.counts = list(counts)
            if prev is None:
                return
            for q, c in enumerate(counts):
                n = c - (prev[q] if q < len(prev) else c)
                for _ in range(max(0, min(n, 5))):
                    live = [it for it in self.items if it["line"] == q and not it["done"]]
                    if not live:
                        break
                    max(live, key=lambda x: (x["idx"], -x["t"]))["done"] = now

    def _handoff(self, q: int, now: float):
        """줄 q의 첫 센서에 도착 — 앞 줄(그 센서로 끝나는 줄)에서 여기까지 온 아이템이 있으면 그것을 이 줄로 넘긴다 → 넘긴 아이템 | None"""
        best = None
        for p in self.feeds_into.get(q) or []:
            last = len(self.cps[p]) - 1
            for it in self.items:
                if it["line"] != p:
                    continue
                arrived = it["idx"] == last and now - it["t"] < 3.0                      # 앞 줄이 먼저 처리돼 방금 끝에 닿았다
                coming = it["idx"] == last - 1 and not it["done"]                        # 이 줄이 먼저 처리된다 — 같은 사건으로 곧 끝에 닿을 아이템
                if (arrived or coming) and (best is None or it["t"] < best[0]["t"]):
                    best = (it, p, last, coming)
        if not best:
            return None
        it, p, last, coming = best
        if coming:
            self.seg.setdefault((p, last), []).append(now - it["t"])
            del self.seg[(p, last)][:-12]
            self.handed[(p, last)] = now
        it.setdefault("path", []).append(p)
        it["line"], it["idx"], it["t"], it["done"] = q, 0, now, 0
        return it

    def _arrive(self, q: int, i: int, now: float):
        cps = self.cps[q]
        if self.handed.get((q, i)) == now:
            return                                            # 이 도착은 방금 다음 줄로 넘겼다
        # 아이템은 줄의 첫 센서에서만 생긴다. 뒤쪽 센서는 바로 뒤(두 칸 안)에 있던 아이템만 넘긴다 —
        # 예전엔 뒤에 아무도 없으면 그 자리에 새 아이템을 만들었다: 설비가 움직여 켜지는 센서(엘리베이터의 유도형 센서 등)마다 헛것이 생겨 '멈춤'으로 쌓였다(사용자 화면)
        sees = i < len(self.presence[q]) and self.presence[q][i]      # 부품을 직접 보는 센서
        live = [it for it in self.items if it["line"] == q and not it["done"] and it["idx"] < i]
        behind = live if sees else [it for it in live if it["idx"] >= i - SKIP_MAX - 1]      # 부품을 본 것이 확실하면 몇 칸 뒤에 있던 것이라도 그 아이템이다(사이의 신호를 놓친 것)
        it = max(behind, key=lambda x: (x["idx"], -x["t"])) if behind and i > 0 else None
        if it is None and i > 0 and not sees:
            return                                            # 설비의 신호가 혼자 바뀐 것 — 아이템을 만들지 않는다
        if it is None:
            # 줄의 첫 센서, 또는 **부품을 보는 센서인데 뒤에 추적하던 아이템이 없다** = 놓친 아이템을 여기서 다시 잡는다
            # (사용자: "나와 있는 아이템은 2개인데 누를 수 있는 건 하나뿐" — 리셋 직후 몇 초를 세지 않는 동안 첫 센서를 지난 아이템을 영영 놓쳤다)
            if any(x["line"] == q and not x["done"] and x["idx"] == i and now - x["t"] < 3.0 for x in self.items):
                return                                        # 방금 이 자리에 온 아이템이 있다 — 같은 것
            it = self._handoff(q, now) if i == 0 else None
            if it is None and self.ks is not None and q < len(self.ks) and self.ks[q] == 0 and cps[i]["k"] != 0:
                return                                        # 이 줄은 쉬는 중이다 — 이 센서를 지난 것은 다른 줄의 아이템(같은 센서를 여러 줄이 본다: 검사 줄과 불량 배출 줄)
            if it is None:
                self.seq += 1
                it = {"id": self.seq, "line": q, "idx": i, "t": now, "born": now, "done": 0, "hist": [], "origin": i == 0}
                self.items.append(it)
        else:
            if it["idx"] == i - 1:
                self.seg.setdefault((q, i), []).append(now - it["t"])
                del self.seg[(q, i)][:-12]
            it["idx"], it["t"] = i, now
        it["hist"].append((cps[i]["dev"], now))
        del it["hist"][:-20]
        if i == len(cps) - 1 and not (q < len(self.counted) and self.counted[q]) and q not in self.has_next:
            it["done"] = now                                  # 끝 지점 센서가 없는 줄만: 마지막 센서 = 끝(뒤에 이어지는 줄이 있으면 거기로 넘어간다)

    def typical(self, q: int, i: int):
        xs = self.seg.get((q, i)) or []
        return round(statistics.median(xs), 1) if xs else None

    def view(self, now: float | None = None, stall: float = STALL_SEC) -> list[dict]:
        now = time.time() if now is None else now
        nm = lambda d: {"dev": d, "name": self.names.get(d, "")}      # noqa: E731
        out = []
        with self.lock:
            for it in self.items:
                cps = self.cps[it["line"]]
                nxt = cps[it["idx"] + 1] if it["idx"] + 1 < len(cps) else None
                secs = now - it["t"]
                typ = self.typical(it["line"], it["idx"] + 1) if nxt else None
                stuck = bool(nxt) and not it["done"] and secs > max(stall, 2.5 * typ if typ else 0)
                frac = 1.0 if not nxt else min(0.92, secs / typ) if typ else min(0.5, secs / 20)
                out.append({"id": it["id"], "line": it["line"], "line_name": self.line_names[it["line"]] if it["line"] < len(self.line_names) else "",
                            "idx": it["idx"], "at": nm(cps[it["idx"]]["dev"]), "next": nm(nxt["dev"]) if nxt else None, "next_k": nxt["k"] if nxt else None,
                            "next_edge": nxt["edge"] if nxt else None, "secs": round(secs, 1), "typical": typ, "frac": round(frac, 2), "stuck": stuck,
                            "done": bool(it["done"]), "merged": bool(it["done"]) and it["line"] > 0,      # 병렬 줄의 끝은 완료가 아니라 본 흐름으로 넘어간 것(합류)
                            "origin": it["origin"], "age": round(now - it["born"], 1),
                            # 아이템의 상태: done 끝까지 감 · stopped 서 있음 · waiting 줄의 끝에서 다음 구간을 기다림 · moving 가는 중
                            "state": "done" if it["done"] else "stopped" if stuck else "waiting" if not nxt else "moving",
                            "path": [self.line_names[p] if p < len(self.line_names) else "" for p in it.get("path") or []],
                            "pos": [it["idx"], max(1, len(cps) - 1)],
                            "hist": [{**nm(d), "ago": round(now - t, 1)} for d, t in it["hist"]]})
        return out

    # ---- 스레드: PLC에서 센서를 읽어 feed
    def start(self, read, alive=lambda: True, every: float = 0.04):
        devs = self.devices()
        import flowgen as _fg
        regs = [_fg.seq_devs(q)["step"] for q in range(len(self.cps))]      # 줄마다의 단계 레지스터(flowgen.seq_devs)

        def run():
            while not self.stop.is_set() and alive():
                try:
                    vals = {d: bool(read(d)) for d in devs}
                    vals["_steps"] = [int(read(r) or 0) for r in regs]
                    self.feed(vals)
                except Exception:  # noqa: BLE001 — 프로그램을 바꾸는 순간 등
                    pass
                time.sleep(every)

        threading.Thread(target=run, daemon=True).start()
        return self


def item_text(item: dict, line: dict | None, near: list[str]) -> str:
    """AI에게 줄 글: 사용자가 짚은 아이템이 지나온 길 · 지금 멈춘 구간 · 그 구간을 맡는 단계 · 구간 곁 설비의 지금 값"""
    nm = lambda x: f"{x['dev']}({(x.get('name') or '').split(' | ')[-1]})" if x else "?"      # noqa: E731
    hist = " → ".join(f"{nm(h)} {h['ago']:.0f}초 전" for h in item["hist"]) or "(기록 없음)"
    out = [f"[사용자가 짚은 아이템 #{item['id']} — {item['line_name']}] (센서 기록으로 추정한 위치다)",
           f"지나온 센서: {hist}" + ("" if item.get("origin") else " (이 줄의 시작 지점을 지나는 것은 보지 못했다)")]
    if item.get("next"):
        out.append(f"지금: {nm(item['at'])}를 지난 뒤 {item['secs']:.0f}초째, 다음 센서 {nm(item['next'])}이 {'켜지기' if item.get('next_edge') == 'on' else '꺼지기'}를 기다리는 구간에 있다"
                   + (f" (이 구간은 보통 {item['typical']}초 걸렸다)" if item.get("typical") else " (이 구간을 지나간 아이템이 아직 없다)")
                   + (" — **멈춰 있다**" if item.get("stuck") else ""))
    else:
        out.append("지금: 이 줄의 마지막 센서까지 왔다")
    if item.get("lost_why"):
        out.append(f"**이 아이템은 실제로는 없을 가능성이 크다** — {item['lost_why']}. 화면(그림)으로 그 구간에 부품이 있는지 먼저 볼 것. "
                   "없으면 줄이 부품 없이 시작했거나 부품이 떨어진 것이다 → 시작 조건을 부품을 확실히 보는 센서로 바꾸거나, 이 단계에 시간 한도를 두어 "
                   "부품이 안 오면 줄이 0단계로 돌아가게(다른 줄이 이 줄을 기다리며 서지 않게) 고칠 것. 떨어졌으면 그 자리의 가이드·속도·넘겨주는 순서를 고칠 것.")
    if line and item.get("next_k"):
        st = next((s for z in line.get("zones") or [] for s in z.get("steps") or [] if s.get("k") == item["next_k"]), None)
        if st:
            out.append(f"이 구간을 맡는 설계 단계: {item['next_k']}단계 '{st.get('name', '')}' — 켜는 설비: {', '.join(st.get('outs') or []) or '없음(아무것도 안 켠다)'} / 넘어가는 때: {st.get('wait', '')}")
        k = line.get("k")
        if item.get("idx") == 0 and k and k != item["next_k"]:
            out.append(f"**이 아이템은 줄의 입구(시작 지점)에서 차례를 기다리며 서 있다** — 줄의 순서 회로가 지금 {k}/{line.get('n')}단계 '{line.get('step', '')}'에서 앞선 아이템을 따라가는 중이다. "
                       "순서 회로는 줄마다 아이템 하나만 따라가므로, Emitter가 '늘 켜 둘 설비(always_on)'에 있으면 입구에 아이템이 계속 쌓인다. "
                       "→ 이 줄의 Emitter를 always_on에서 빼고 이 줄의 start_outs에 넣어 한 번에 하나씩 내보내게 고칠 것. (앞선 아이템이 뒤 단계에서 멈춰 있다면 그것도 함께 풀 것.)")
        elif k != item["next_k"]:
            out.append(f"**줄의 순서 회로는 지금 {k}/{line.get('n')}단계 '{line.get('step', '')}'에 있다** — 이 아이템의 구간을 맡는 {item['next_k']}단계가 지금 돌고 있지 않으므로 그 단계의 설비는 꺼져 있다. "
                       "(순서 하나가 아이템 하나만 따라간다 — 앞선 아이템이 뒤 단계에서 서 있으면 뒤따르는 아이템도 선다. 앞 단계를 막는 것을 풀거나, 이 구간의 컨베이어를 늘 켜 두는 설비로 옮길 것.)")
    if near:
        out.append("이 구간 곁 설비의 출력 지금 값:\n" + "\n".join("  " + x for x in near))
    out.append("목표: 이 아이템이 다음 센서에 닿고 끝 지점까지 가는 것. 래더(설계)를 먼저 고치고, 그것으로 안 되면 Factory IO 설비 설정, 그래도 안 되면 무엇을 어디로 옮겨야 하는지 알려 줄 것.")
    return "\n".join(out)
