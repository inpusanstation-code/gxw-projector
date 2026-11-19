"""QA 실험 — 액추에이터를 하나씩 뒤집어 보고 바뀐 센서를 적는다(가짜 PLC)"""
import threading
import types

import probe


def _layout():
    tag = lambda n, d, t="outputs": {"name": n, "device": d, "table": t, "addr": 0}  # noqa: E731
    return {"parts": [
        {"i": 0, "prefab": "BeltConveyor4M", "x": 0, "z": 0, "tags": [tag("IN | Belt", "Y20")]},
        {"i": 1, "prefab": "DiffusePhotoelectricSensor", "x": 1, "z": 0, "tags": [tag("IN | At end", "X1", "inputs")]},
        {"i": 2, "prefab": "Pusher", "x": 1.5, "z": 0.5, "tags": [tag("QC | Extend", "Y21"), tag("QC | Extended", "X2", "inputs")]},
        {"i": 3, "prefab": "Emitter", "x": 1.2, "z": 0, "tags": [tag("IN | Emit", "Y22")]},
        {"i": 4, "prefab": "BeltConveyor4M", "x": 30, "z": 0, "tags": [tag("Far | Belt", "Y23")]},
    ]}


NORM = {"steps": [{"name": "a", "outs": ["Y20"], "until": {"type": "on", "dev": "X1"}}], "lines": []}


def test_candidates():
    assert probe.candidates(NORM, _layout(), 0, 1) == ["Y20", "Y21"]        # 단계가 켜는 것 + 기다리는 센서 곁의 설비 — Emitter·먼 설비는 뺀다
    assert probe.candidates(NORM, _layout(), None, None, 2) == ["Y21"]      # 고른 설비
    assert probe.candidates(NORM, _layout(), 0, 0) == []


class PLC:
    """Y20을 켜면 X1이 켜지고, Y21은 래더가 켜 두고 있다(끄면 X2가 꺼진다)"""

    def __init__(self):
        self.v, self.forced, self.lock = {"Y20": False, "Y21": True, "X1": 0, "X2": 1, "D5": 100}, {}, threading.Lock()

    def read(self, d):
        if d == "X1":
            return bool(self.forced.get("Y20"))
        if d == "X2":
            return self.forced.get("Y21", True)
        return self.forced.get(d, self.v[d])

    def force(self, d, v):
        self.forced[d] = v

    def unforce(self, d=None):
        self.forced.pop(d, None)

    def write(self, d, v):
        self.v[d] = v


def test_probe_runs_and_releases():
    plc = PLC()
    api = types.SimpleNamespace(_rt=types.SimpleNamespace(plc=plc, mapping={"inputs": {"X1": 0, "X2": 1}, "input_registers": {"D5": 0}}))
    names = {"Y20": "IN | Belt", "Y21": "QC | Extend", "X1": "IN | At end", "X2": "QC | Extended"}
    p = probe.Probe(api, ["Y20", "Y21"], names, hold=0.15, settle=0.1).start()
    p.thread.join(5)
    assert p.state == "done" and not plc.forced
    a, b = p.results
    assert a["to"] == 1 and [(c["dev"], c["a"], c["b"], c["phase"]) for c in a["changes"]] == [("X1", 0, 1, "hold"), ("X1", 1, 0, "release")]
    assert b["to"] == 0 and b["changes"][0]["dev"] == "X2" and b["changes"][0]["b"] == 0     # 켜져 있던 것은 꺼 본다
    t = probe.text(p.results, 0.15)
    assert "[실험 결과" in t and "X1(IN | At end) OFF→ON" in t and "끔" in t
    assert probe.text([{"dev": "Y9", "name": "", "to": 1, "was": 0, "changes": []}]).endswith("바뀐 센서 없음")
