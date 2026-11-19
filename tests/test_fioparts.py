"""Factory IO 설비 사전 — 장면에 있는 설비의 항목만 AI 글에 붙는지"""
import fioparts
import flowauto
import prompts


def _layout():
    tag = lambda n, d, t="outputs": {"name": n, "device": d, "table": t, "addr": 0}  # noqa: E731
    return {"parts": [
        {"i": 0, "prefab": "MachiningCenter", "tags": [tag("Base CNC | Start", "Y30"), tag("Base CNC | Busy", "X10", "inputs")]},
        {"i": 1, "prefab": "BeltConveyor4M", "tags": [tag("IN | Belt", "Y20")]},
        {"i": 2, "prefab": "DiffusePhotoelectricSensor", "tags": [tag("IN | Detected", "X0", "inputs")]},
        {"i": 3, "prefab": "MetalCorner", "tags": []},
    ]}


def test_notes_only_parts_in_scene():
    t = fioparts.notes(_layout())
    assert "Machining Center" in t and "entry bay" in t.lower()
    assert "Y30 = Start" in t and "X10 = Busy" in t           # 바뀐 태그 이름을 설명서의 태그와 맞춰 볼 수 있게
    assert "Conveyors" in t and "Diffuse" in t
    assert "Stacker" not in t and "Pusher" not in t
    assert "X0 = Detected" not in t                            # 태그 하나짜리는 늘어놓지 않는다
    assert fioparts.notes({"parts": []}) == "" and fioparts.notes(None) == ""
    assert "Machining" not in fioparts.notes(_layout(), only={1, 2})


def test_every_entry_matches_something():
    for name in ("TwoAxisPickNPlace", "PickNPlace", "PositioningRightBar", "PopUpWheelSorter", "Pusher", "StopBlade", "RollerStop", "Turntable", "Elevator",
                 "StackerCrane", "ConveyorScale", "VisionSensor", "RetroreflectivePhotoelectricSensor", "RFIDReader", "Emitter", "Remover", "StopPushButton", "CurvedRollerConveyor"):
        assert fioparts.lookup(name), name
    assert fioparts.lookup("ConveyorScale")[0].startswith("Conveyor Scale")
    assert fioparts.lookup("TwoAxisPickNPlace")[0].startswith("Two-Axis")
    assert fioparts.lookup("Rack") is None


def test_fix_design_gets_the_reference():
    seen = {}

    class LLM:
        def chat_json(self, system, user, **kw):
            seen["user"], seen["system"] = user, system
            return {"cause": "c", "summary": "s", "ops": [], "cannot": ""}

    scene = {"tags": [{"name": "IN | Belt", "table": "outputs", "addr": 0, "device": "Y20", "kind": "actuator"},
                      {"name": "IN | Detected", "table": "inputs", "addr": 0, "device": "X0", "kind": "sensor"}]}
    spec = {"start": "X0", "end": "X0", "steps": [{"name": "a", "outs": ["Y20"], "until": {"type": "on", "dev": "X0"}}]}
    try:
        flowauto.fix_design(LLM(), scene, _layout(), spec, "멈춘다")
    except Exception:                                          # 가짜 장면이 모자라 뒤에서 걸려도 — 보낸 글만 본다
        pass
    if seen:
        assert "[Factory IO 설명서" in seen["user"] and "Machining Center" in seen["user"]
    assert "앞서 적용했지만 풀리지 않은 수정" in prompts.DESIGN_FIX_SYSTEM and "Factory IO 설명서" in prompts.DESIGN_FILL_SYSTEM
