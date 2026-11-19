"""장면(.factoryio)에서 래더 만들기: 장면 설명, 검사(장면에 없는 장치·못 쓰는 명령), 되돌려 묻기, 새 프로젝트로 열기, 기본 본 파일로 .gxw 저장 (가짜 AI)"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import scenegen  # noqa: E402
from test_factoryio import scene_xml  # noqa: E402

GOOD = {"summary": "시작을 누르면 컨베이어가 돈다", "names": {"m0": "운전 중", "T0": "지연"}, "notes": ["정지 버튼은 B접점으로 보았다"],
        "il": 'NOTE "시작·정지"\nLD X0\nOR M0\nAND X1\nOUT M0\nNOTE "컨베이어"\nLD M0\nOUT Y21\nOUT Y20\nLD M0\nOUT T0 K30\nLD M999\nORI M999\nOUT Y22'}
BAD = {"summary": "엉터리", "il": "LD X0\nOUT Y99\nFROBNICATE D0\nEND"}


class FakeLLM:
    label = "가짜"

    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def chat_json(self, system, user, max_tokens=0, temperature=0, timeout=0, history=None):
        self.calls.append((user, history))
        return self.answers.pop(0)


@pytest.fixture
def api(tmp_path, monkeypatch):
    app = pytest.importorskip("app")
    monkeypatch.setattr(app, "DATA", tmp_path)
    monkeypatch.setattr(app, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(app, "MAPS", tmp_path / "maps")
    monkeypatch.setattr(app, "EDITS", tmp_path / "edits")
    a = app.Api()
    a._mcp.file = tmp_path / "mcp.json"
    yield a
    a.shutdown()


@pytest.fixture
def scene(tmp_path):
    p = tmp_path / "Sorting.factoryio"
    p.write_text(scene_xml(), encoding="utf-8")
    return p


def wait(api, jid):
    import time
    for _ in range(300):
        r = api.scene_generate_poll(jid)
        if r["state"] != "working":
            return r
        time.sleep(0.02)
    raise AssertionError("끝나지 않음")


def test_brief_lists_scene_io_with_devices(api, scene):
    import scenegen
    from gxw_ladder import factoryio
    b = scenegen.brief(factoryio.read_scene(scene))
    assert "X0" in b and "Start" in b and "StartPushButton" in b and "Y21" in b and "컨베이어" in b and "FACTORY I/O (Run)" in b
    info = api.scene_info(str(scene))
    assert info["ok"] and info["scene"]["tags"]["outputs"][1]["device"] == "Y21" and info["template"].endswith("train_Q2_3.gxw")
    assert not api.scene_info(str(scene) + ".nope")["ok"]


def test_check_catches_invented_devices_and_unknown_instructions(api, scene):
    import scenegen
    from gxw_ladder import factoryio
    sc = factoryio.read_scene(scene)
    good = scenegen.check(api, scenegen.clean(GOOD)["il"], sc)
    assert good["errors"] == [] and good["gxw_ok"] and good["steps"] > 10
    bad = scenegen.check(api, BAD["il"], sc)
    assert any("Y99" in e and "장면에 없는" in e for e in bad["errors"]) and any("FROBNICATE" in e for e in bad["errors"])
    idle = scenegen.check(api, "LD X0\nOUT Y21\nEND", sc)
    assert idle["errors"] == [] and idle["silent"] == ["Y20", "Y22"] and "2개" in idle["warnings"][0] and "Y22(FACTORY I/O (Run))" in idle["warnings"][0]
    why = scenegen.check(api, "LD X0\nOUT Y21\nEND", sc, unused={"Y20": "표시등은 이 공정에 필요 없다", "Y21": "쓰고 있으니 무시", "Y22": " "})
    assert why["silent"] == ["Y22"] and list(why["unused"]) == ["Y20"] and "Start light" in why["unused"]["Y20"]      # 이유를 적은 것만 빠진다
    assert scenegen.clean({"il": ["LD X0", "OUT Y21"]})["il"].endswith("END") and scenegen.clean("망가진 답")["il"] == ""


def test_generate_asks_again_when_the_check_fails_then_opens_and_saves_gxw(api, scene, tmp_path, monkeypatch):
    fake = FakeLLM([BAD, GOOD])
    monkeypatch.setattr(api, "_llm", lambda: fake)
    assert not api.scene_generate({})["ok"]
    r = wait(api, api.scene_generate({"path": str(scene), "goal": "시작 버튼으로 컨베이어"})["id"])
    assert r["state"] == "ready" and r["plan"]["check"]["errors"] == [] and r["plan"]["check"]["gxw_ok"]
    assert "시작 버튼으로 컨베이어" in fake.calls[0][0] and "[ALLOWED]" in fake.calls[0][0] and "Y21" in fake.calls[0][0]
    assert "does not pass the check" in fake.calls[1][0] and "Y99" in fake.calls[1][0] and fake.calls[1][1]
    jid = next(iter(api._scene_jobs))
    o = api.scene_open(jid)
    assert o["ok"] and o["template"].endswith("train_Q2_3.gxw")
    m = api._rt.mapping
    assert m["inputs"]["X0"] == 0 and m["outputs"]["Y21"] == 1 and m["scene"] == str(scene)          # 매핑은 장면대로
    assert m["names"]["M0"] == "운전 중" and m["names"]["X0"] == "Start"
    assert [str(i) for i in api._loaded.instructions][-1] == "END"
    out = tmp_path / "from_scene.gxw"                                                                # 기본 본 파일로 .gxw 저장 → 다시 읽어 같은 명령
    w = api.export_gxw(o["template"], "MAIN", str(out))
    assert w["ok"] and out.exists()
    import gxw_ladder
    back = [str(i) for i in gxw_ladder.load_any(str(out)).instructions]
    assert back == [str(i) for i in api._loaded.instructions]
    py = api.pycode()                                                                                # 래더 옆 pymodbus 코드도 나온다
    assert py["ok"] and "pymodbus" in py["code"] and "Y21" in py["code"]


def test_scene_without_tags_or_ai_error_is_reported(api, tmp_path, monkeypatch):
    import llm
    empty = tmp_path / "Empty.factoryio"
    empty.write_text('<FactoryIO Type="MySavedScene"><Drivers CurrentDriver="32"><ModbusTCPServer /></Drivers></FactoryIO>', encoding="utf-8")
    monkeypatch.setattr(api, "_llm", lambda: FakeLLM([]))
    r = wait(api, api.scene_generate({"path": str(empty)})["id"])
    assert r["state"] == "error" and "이어져 있지 않습니다" in r["error"]

    class Down:
        label = "x"

        def chat_json(self, *a, **k):
            raise llm.LLMError("설정에서 API 키를 입력하세요.")

    scene = tmp_path / "S.factoryio"
    scene.write_text(scene_xml(), encoding="utf-8")
    monkeypatch.setattr(api, "_llm", lambda: Down())
    r = wait(api, api.scene_generate({"path": str(scene)})["id"])
    assert r["state"] == "error" and "API 키" in r["error"]
    assert not api.scene_open("nope")["ok"]


def test_silently_skipped_actuators_are_sent_back_once(api, scene, monkeypatch):
    """검사는 통과해도 안 쓴 액추에이터가 있으면 한 번 되묻는다 → 채우거나 이유를 적은 답으로 바꾼다. 나아지지 않으면 처음 것 그대로."""
    part = {"summary": "컨베이어만", "il": "LD X0\nOUT Y21"}
    full = {"summary": "전부", "il": "LD X0\nOUT Y21\nLD M999\nORI M999\nOUT Y22", "unused": {"y20": "표시등은 쓰지 않는다"}}
    fake = FakeLLM([part, full])
    monkeypatch.setattr(api, "_llm", lambda: fake)
    r = wait(api, api.scene_generate({"path": str(scene)})["id"])
    c = r["plan"]["check"]
    assert r["plan"]["asked_again"] and c["silent"] == [] and c["warnings"] == [] and "Y20" in c["unused"] and "OUT Y22" in r["plan"]["il"]
    ask = fake.calls[1][0]
    assert "never driven" in ask and "Y20  Start light" in ask and "Y22  FACTORY I/O (Run)" in ask and "does not pass" not in ask
    fake2 = FakeLLM([part, part])                                         # 다시 물어도 그대로면 처음 답 + 참고 표시
    monkeypatch.setattr(api, "_llm", lambda: fake2)
    r = wait(api, api.scene_generate({"path": str(scene)})["id"])
    assert not r["plan"].get("asked_again") and r["plan"]["check"]["silent"] == ["Y20", "Y22"] and len(fake2.calls) == 2


def test_same_output_written_by_several_out_is_an_error(api, scene):
    sc = scenegen.load_scene(scene)
    outs = [x["device"] for x in sc["tags"]["outputs"]]
    y = outs[0]
    bad = f"LD= D200 K1\nOUT {y}\nLD= D200 K2\nOUT {y}\nLD M0\nOUT T1 K10\nLD M1\nOUT T1 K10\nEND"
    c = scenegen.check(api, bad, sc)
    assert any("OUT을 여러 번" in e and f"{y}(2번)" in e for e in c["errors"]) and not any("T1" in e for e in c["errors"])       # 타이머는 세지 않는다
    good = f"LD= D200 K1\nOR= D200 K2\nOUT {y}\nEND"
    assert not any("OUT을 여러 번" in e for e in scenegen.check(api, good, sc)["errors"])


def test_with_a_design_and_no_extra_note_the_rule_built_ladder_is_used_without_calling_ai(api, scene, monkeypatch):
    spec = {"auto_start": True, "start": "", "end": "", "always_on": [], "steps": [{"name": "이송", "outs": ["Y21"], "until": {"type": "time", "sec": 1}}], "note": ""}

    class NoAI:
        label = "x"

        def chat_json(self, *a, **k):
            raise AssertionError("AI를 부르면 안 된다")
    r = scenegen.generate(api, NoAI(), str(scene), "", spec)
    assert r["by"] == "rule" and "OUT Y21" in r["il"] and "규칙으로" in r["notes"][0] and not r["check"]["errors"]


def test_ai_ladder_that_fails_the_check_falls_back_to_the_design(api, scene):
    spec = {"auto_start": True, "start": "", "end": "", "always_on": [], "steps": [{"name": "이송", "outs": ["Y21"], "until": {"type": "time", "sec": 1}}], "note": "경고등도 켜 줘"}
    asked = []

    class BadAI:
        label = "x"

        def chat_json(self, system, user, **k):
            asked.append(user)
            return {"summary": "s", "il": "LD= D200 K1\nOUT Y21\nLD= D200 K2\nOUT Y21\nEND", "names": {}, "notes": [], "unused": {}}
    r = scenegen.generate(api, BadAI(), str(scene), "", spec)
    assert len(asked) == 2 and "OUT을 여러 번" in asked[1]                      # 걸린 것을 주고 한 번 되물었다
    assert r["by"] == "rule" and r.get("ai_failed") and "OUT을 여러 번" in r["notes"][0] and "LD= D200 K1" in r["il"] and r["il"].count("OUT Y21") == 1


def test_actuators_outside_the_design_need_no_reason_from_ai(api, scene):
    spec = {"auto_start": True, "start": "", "end": "", "always_on": [], "steps": [{"name": "이송", "outs": ["Y21"], "until": {"type": "time", "sec": 1}}], "note": "그대로"}
    asked = []

    class OkAI:
        label = "x"

        def chat_json(self, system, user, **k):
            asked.append(user)
            return {"summary": "s", "il": "LD M999\nORI M999\nOUT Y22\nLD= D200 K1\nOUT Y21\nEND", "names": {}, "notes": [], "unused": {}}
    r = scenegen.generate(api, OkAI(), str(scene), "", spec)
    assert len(asked) == 1 and r["by"] == "ai" and not r["check"]["silent"]      # 설계에 없는 Y20은 이유를 채워 주어 되묻지 않는다
    assert "공정 설계에 없는 설비" in r["check"]["unused"]["Y20"]
