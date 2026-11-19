"""QA 실험 — AI가 수정안을 내기 전에 **공장을 직접 건드려 본다**.

사용자: "도무지 AI를 붙여도 문제점 해결을 못하는데" → "실험 기능도 만들어줘". 기록만 보고 추리하면 "이 설비를 켜면 그 센서가 켜질 것"이 짐작으로 남는다.
그래서 멈춘 자리에서 관련된 액추에이터를 **하나씩 잠깐 뒤집어 보고**(꺼져 있으면 켜고, 래더가 켜 두고 있으면 끈다 — PLC 장치를 강제) 그동안 **어느 센서가 바뀌는지** 본다.
그 결과 글(`text`)을 문제 글 뒤에 붙여 AI에게 준다.

- `candidates(norm, layout, line, k, part)` = 실험할 장치(매핑된 비트 출력만, 많아야 `MAX`): 고른 설비의 출력 / 멈춘 단계가 켜는 것 + 기다리는 센서가 달린 설비와 그 곁(`NEAR` m) 설비의 출력.
  Emitter·Remover·FACTORY I/O 제어 태그는 뺀다(부품이 더 나오거나 사라지거나 공장이 멈춘다).
- `Probe`(스레드): 장치마다 강제 `HOLD`초 → 풀고 `SETTLE`초 — 그동안 매핑된 센서(비트·아날로그)를 50 ms마다 읽어 바뀐 것을 적는다. 끝나면(멈춰도) 강제를 모두 푼다.
- 공장은 돌아가는 중이라 **실험과 상관없이 바뀐 센서도 섞인다** — 글에 그렇게 적는다.
"""
from __future__ import annotations

import math
import re
import threading
import time

HOLD, SETTLE, MAX, NEAR = 2.5, 1.2, 8, 1.6
SKIP_PREFAB = re.compile(r"^(Emitter|Remover)$")
SKIP_NAME = re.compile(r"FACTORY I/O")


def candidates(norm: dict, layout: dict, line=None, k=None, part=None) -> list[str]:
    """실험할 PLC 장치 이름들(순서: 관련이 큰 것부터)"""
    parts = (layout or {}).get("parts") or []
    owner = {t["device"]: p for p in parts for t in p["tags"] if t.get("device")}

    def outs(p):
        if SKIP_PREFAB.search(p.get("prefab") or ""):
            return []
        return [t["device"] for t in p["tags"] if t["table"] == "outputs" and t.get("device") and not SKIP_NAME.search(t["name"])]

    devs: list[str] = []
    if part is not None and 0 <= int(part) < len(parts):
        devs += outs(parts[int(part)])
    seqs = [norm] + list(norm.get("lines") or [])
    if line is not None and 0 <= int(line) < len(seqs) and k:
        steps = seqs[int(line)]["steps"]
        if 1 <= int(k) <= len(steps):
            st = steps[int(k) - 1]
            devs += [d for d in st.get("outs") or [] if d in owner and d in outs(owner[d])]
            w = owner.get((st.get("until") or {}).get("dev"))
            if w:
                devs += outs(w)
                near = sorted((q for q in parts if q is not w and outs(q)), key=lambda q: math.hypot(q["x"] - w["x"], q["z"] - w["z"]))
                for q in near[:4]:
                    if math.hypot(q["x"] - w["x"], q["z"] - w["z"]) <= NEAR:
                        devs += outs(q)
    return list(dict.fromkeys(d for d in devs if re.fullmatch(r"[YMLB][0-9A-F]+", d)))[:MAX]


class Probe:
    """실험 한 판. state: working | done | stopped | error. results[{dev, name, to(1 켬|0 끔), was, changes[{dev, name, t, a, b, phase hold|release}]}]"""

    def __init__(self, api, devs: list[str], names: dict, hold: float = HOLD, settle: float = SETTLE, sleep=time.sleep):
        self.api, self.devs, self.names, self.hold, self.settle, self.sleep = api, devs, names, hold, settle, sleep
        self.state, self.error, self.progress, self.results = "working", "", "", []
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self._stop.set()

    def _sensors(self) -> list[str]:
        m = self.api._rt.mapping
        return [d for t in ("inputs", "input_registers") for d in (m.get(t) or {}) if not SKIP_NAME.search(self.names.get(d, ""))]

    def _watch(self, sec: float, last: dict, phase: str, t0: float, out: list):
        plc, end = self.api._rt.plc, time.time() + sec
        while time.time() < end and not self._stop.is_set():
            for d in last:
                try:
                    v = plc.read(d)
                except Exception:  # noqa: BLE001
                    continue
                v = int(v) if not isinstance(v, bool) else int(v)
                a = last[d]
                if v != a and (d[0] != "D" or abs(v - a) >= max(2, abs(a) * 0.02)):       # 아날로그의 잔떨림은 뺀다
                    out.append({"dev": d, "name": self.names.get(d, ""), "t": round(time.time() - t0, 2), "a": a, "b": v, "phase": phase})
                    last[d] = v
            self.sleep(0.05)

    def _run(self):
        rt = self.api._rt
        plc = rt.plc
        try:
            sens = self._sensors()
            for n, dev in enumerate(self.devs):
                if self._stop.is_set():
                    break
                name = self.names.get(dev, "")
                self.progress = f"실험 {n + 1}/{len(self.devs)}: {name or dev}"
                was = bool(plc.read(dev))
                last = {}
                for d in sens:
                    try:
                        last[d] = int(plc.read(d))
                    except Exception:  # noqa: BLE001
                        pass
                res = {"dev": dev, "name": name, "to": 0 if was else 1, "was": int(was), "changes": []}
                t0 = time.time()
                try:
                    plc.force(dev, not was)
                    self._watch(self.hold, last, "hold", t0, res["changes"])
                finally:
                    plc.unforce(dev)
                    if not was:
                        plc.write(dev, False)
                self._watch(self.settle, last, "release", t0, res["changes"])
                self.results.append(res)
            self.state = "stopped" if self._stop.is_set() else "done"
        except Exception as e:  # noqa: BLE001
            self.state, self.error = "error", f"{type(e).__name__}: {e}"
        finally:
            for dev in self.devs:
                try:
                    plc.unforce(dev)
                except Exception:  # noqa: BLE001
                    pass
            self.progress = ""


def text(results: list[dict], hold: float = HOLD) -> str:
    """실험 결과를 AI에게 줄 글로"""
    if not results:
        return ""
    val = lambda d, v: ("ON" if v else "OFF") if d[0] != "D" else str(v)  # noqa: E731
    rows = []
    for r in results:
        head = f"- {r['dev']} ({r['name'] or '이름 없음'}): " + (f"꺼져 있던 것을 {hold:g}초 켬" if r["to"] else f"래더가 켜 두고 있던 것을 {hold:g}초 끔")
        ch = [f"{c['dev']}({c['name'] or '?'}) {val(c['dev'], c['a'])}→{val(c['dev'], c['b'])} @{c['t']:g}초{' (되돌린 뒤)' if c['phase'] == 'release' else ''}" for c in r["changes"][:10]]
        rows.append(head + " → " + (", ".join(ch) if ch else "바뀐 센서 없음"))
    return ("[실험 결과 — 앱이 방금 공장에서 직접 해 본 것. 액추에이터를 하나씩 잠깐 뒤집고 그동안 바뀐 센서를 적었다(@ = 뒤집은 뒤 지난 시간). "
            "공장이 돌아가는 중이라 실험과 상관없이 바뀐 센서가 섞일 수 있다. '바뀐 센서 없음' = 그 액추에이터는 이 센서들에 닿는 것을 움직이지 못한다(또는 거기 부품이 없다)]\n" + "\n".join(rows))
