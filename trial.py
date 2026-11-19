"""자동 시운전 — 래더를 Factory IO에 붙여 돌려 보고, 시작 지점에서 끝 지점까지 가는지 확인해서, 안 되면 AI가 고치고 다시 돌린다.

사용자: "돌려 보고 시작→끝 확인해서 고치기 되풀이도 만들어줘" (앞서: "유저가 정한 시작과 끝지점 … AI가 레더 짜게 하고 공장을 돌려보게").
한 번(round)의 흐름 — `Trial.run`:
  ① 처음 상태로: 장면에 FACTORY I/O (Run) 태그가 이어져 있으면 껐다 켜서 장면을 리셋하고 PLC 장치도 0으로. 없으면 그대로 이어서 돌린다(그렇다고 적는다).
  ② PLC RUN, 시작 버튼이 정해져 있으면 0.5초 눌러 준다(PLC의 그 입력을 잠깐 강제 — Factory IO의 버튼을 대신 누를 길은 없다).
  ③ 기록(fixer.Recorder)을 보며 기다린다: 시작 지점 센서가 켜진 뒤 끝 지점 센서가 켜지면 성공. 제한 시간이 지나면 실패.
  ④ 실패면 그동안의 기록·화면 캡처·설계 글을 AI에게 주고(fixer.propose) 수정안을 받아 바로 적용(Api.fix_apply — [되돌리기]에 쌓인다) → 다음 번.
끝나는 경우: 성공 · 횟수를 다 씀 · AI가 고칠 것을 못 냄(사람이 봐야 함) · 사용자가 멈춤 · 오류.
시운전이 끝나면 처음 래더로 되돌릴 수 있다(`applied` = 이 시운전이 적용한 횟수).
"""
from __future__ import annotations

import threading
import time

import fixer
import llm as llm_mod

POLL = 0.1


class Trial:
    def __init__(self, api, cfg: dict):
        self.api, self.cfg = api, cfg
        self.state = "running"          # running | success | gave_up | need_user | stopped | error
        self.rounds: list[dict] = []
        self.message = ""
        self.applied = 0
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._main, daemon=True)

    # ------------------------------------------------------------ 바깥에서
    def start(self):
        self.thread.start()
        return self

    def view(self) -> dict:
        return {"state": self.state, "message": self.message, "applied": self.applied, "cfg": {k: v for k, v in self.cfg.items() if k != "spec_text"},
                "rounds": [{k: v for k, v in r.items() if k != "il"} for r in self.rounds]}

    # ------------------------------------------------------------ 안에서
    def _wait(self, sec: float) -> bool:
        """sec 동안 기다린다 — 멈추라고 하면 False"""
        return not self.stop.wait(sec)

    def _prepare(self, r: dict) -> None:
        api, cfg = self.api, self.cfg
        if cfg["reset"] and api._fio_ctl and "run" in api._fio_ctl.get("ctl", {}):
            api.fio_control("run", False)                    # 장면을 멈추면 처음 상태로 돌아간다
            self._wait(1.2)
            api.plc_reset()
            api.fio_control("run", True)
            self._wait(1.0)
            r["reset"] = True
        else:
            r["reset"] = False                               # 리셋할 길이 없다 — 지금 상태에서 이어서
        api.plc_run(True)

    def _press_start(self) -> None:
        dev = self.cfg.get("start_btn")
        if not dev:
            return
        plc = self.api._rt.plc
        plc.force(dev, True)
        self._wait(0.5)
        plc.unforce(dev)

    def _watch(self, r: dict, t0: float) -> bool:
        """시작 지점 → 끝 지점을 기다린다. 성공이면 True (r에 본 것을 적는다)"""
        rec, cfg = self.api._rec, self.cfg
        start, end = cfg.get("start") or "", cfg["end"]
        start_at = t0 if (not start or rec.last.get(start) is True) else None
        r["start_seen"] = start_at is not None and bool(start)
        while time.time() - t0 < cfg["timeout"]:
            if not self._wait(POLL):
                return False
            for t, d, v in list(rec.events):
                if t < t0 or v is not True:
                    continue
                if start_at is None and d == start:
                    start_at, r["start_seen"] = t, True
                    r["start_sec"] = round(t - t0, 1)
                elif start_at is not None and d == end and t > start_at:
                    r["sec"] = round(t - start_at, 1)
                    return True
        return False

    def _problem(self, r: dict) -> str:
        cfg, names = self.cfg, fixer.tutor._names(self.api)
        nm = lambda d: f"{d}({names[d]})" if d in names else d  # noqa: E731
        goal = (f"시작 지점 {nm(cfg['start'])}에 부품이 온 뒤 " if cfg.get("start") else "운전을 시작한 뒤 ") + f"{cfg['timeout']:g}초 안에 끝 지점 {nm(cfg['end'])}가 켜져야 한다."
        seen = []
        if cfg.get("start"):
            seen.append(f"시작 지점 {nm(cfg['start'])}: " + (f"켜짐 ({r.get('start_sec', 0)}초에)" if r.get("start_seen") else "한 번도 켜지지 않음 — 부품이 시작 지점까지 오지 못했다"))
        seen.append(f"끝 지점 {nm(cfg['end'])}: 제한 시간 안에 켜지지 않음")
        return ("[자동 시운전 " + str(r["round"]) + "번째 — 실패]\n목표: " + goal + "\n본 것: " + " / ".join(seen)
                + ("\n장면을 처음 상태로 돌린 뒤 돌렸다." if r.get("reset") else "\n장면을 리셋하지 못해 앞선 상태에서 이어서 돌렸다(설비 위에 부품이 남아 있을 수 있다).")
                + (f"\n시작 버튼 {nm(cfg['start_btn'])}은 시운전이 0.5초 눌러 주었다." if cfg.get("start_btn") else "")
                + ("\n\n[사용자가 정한 공정 설계]\n" + cfg["spec_text"] if cfg.get("spec_text") else "")
                + "\n\n아래 기록은 이번 시운전을 시작한 때부터다. 부품이 어디까지 갔다가 멈췄는지(마지막으로 바뀐 센서)를 근거로, 끝 지점까지 가게 래더를 고쳐라.")

    def _main(self):
        api, cfg = self.api, self.cfg
        history = None
        try:
            for n in range(1, cfg["rounds"] + 1):
                if self.stop.is_set():
                    break
                r = {"round": n, "state": "running", "note": "처음 상태로 돌리는 중"}
                self.rounds.append(r)
                self._prepare(r)
                t0 = time.time()
                r["note"] = "돌리는 중 — 끝 지점을 기다립니다"
                self._press_start()
                ok = self._watch(r, t0)
                if self.stop.is_set():
                    r.update(state="stopped", note="멈춤")
                    break
                if ok:
                    r.update(state="ok", note=f"성공 — 끝 지점까지 {r['sec']:g}초")
                    self.state, self.message = "success", f"{n}번째 시운전에서 시작 지점 → 끝 지점이 확인됐습니다 ({r['sec']:g}초)."
                    return
                r["fail"] = "제한 시간 안에 끝 지점이 켜지지 않았습니다" + ("" if r.get("start_seen") or not cfg.get("start") else " (시작 지점도 켜지지 않음)")
                r.update(state="failed", note="실패 — " + r["fail"])
                if n == cfg["rounds"]:
                    break
                r["note"] += " · AI가 원인을 찾는 중"
                plan, history = fixer.propose(api, api._llm(), api._rec, self._problem(r), history, record_since=t0, images=api._fio_shot())
                r.update(cause=plan["cause"], summary=plan["summary"], diff=plan["diff"], scene_advice=plan["scene_advice"], errors=plan["errors"])
                if self.stop.is_set():
                    break
                if not plan["can_apply"]:
                    r["note"] = "실패 · AI가 적용할 수 있는 수정을 내지 못했습니다"
                    self.state, self.message = "need_user", "AI가 고칠 것을 내지 못했습니다 — 원인 설명을 보고 공정 설계나 장면을 손봐야 합니다."
                    return
                fid = "trial" + str(id(self))[-6:] + str(n)
                api._fixes[fid] = {"state": "ready", "plan": plan, "problem": "자동 시운전", "round": 0, "base": "\n".join(str(i) for i in api._loaded.instructions)}
                a = api.fix_apply(fid)
                if not a.get("ok"):
                    r["note"] = "실패 · 수정을 적용하지 못했습니다: " + str(a.get("error"))
                    self.state, self.message = "error", str(a.get("error"))
                    return
                self.applied += 1
                r.update(applied=True, note="실패 → AI가 고쳐서 적용했습니다: " + (plan["summary"] or "수정"))
            if self.stop.is_set():
                self.state, self.message = "stopped", "멈췄습니다."
            else:
                self.state, self.message = "gave_up", f"{cfg['rounds']}번 돌렸지만 끝 지점까지 가지 못했습니다 — 마지막 원인 설명과 기록을 보고 공정 설계를 손보거나 [문제 고치기]로 이어 가세요."
        except llm_mod.LLMError as e:
            self.state, self.message = "error", str(e)
        except Exception as e:  # noqa: BLE001 — 화면이 기다리지 않게
            self.state, self.message = "error", f"{type(e).__name__}: {e}"


def normalize(cfg, inputs: set[str]) -> dict:
    """화면에서 온 시운전 설정을 검사 — 틀리면 ValueError(사용자에게 보일 글)"""
    cfg = cfg or {}

    def dev(key, label, need):
        d = str(cfg.get(key) or "").upper()
        if not d and not need:
            return ""
        if d not in inputs:
            raise ValueError(f"{label}을(를) 고르세요" if not d else f"{label} '{d}'는 이 프로젝트의 I/O 매핑에 있는 센서가 아닙니다")
        return d

    out = {"start": dev("start", "시작 지점", False), "end": dev("end", "끝 지점", True), "start_btn": dev("start_btn", "시작 버튼", False),
           "reset": bool(cfg.get("reset", True)), "spec_text": str(cfg.get("spec_text") or "")[:6000]}
    if out["start"] and out["start"] == out["end"]:
        raise ValueError("시작 지점과 끝 지점이 같습니다")
    try:
        out["timeout"] = min(900.0, max(3.0, float(cfg.get("timeout") or 60)))
        out["rounds"] = min(10, max(1, int(cfg.get("rounds") or 5)))
    except (TypeError, ValueError):
        raise ValueError("제한 시간과 횟수는 숫자로 적으세요") from None
    return out
