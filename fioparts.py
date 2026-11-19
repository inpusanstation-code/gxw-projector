"""Factory IO 설비 사전 — AI가 설비의 동작 규칙을 알고 설계를 채우고 고치게.

사용자: "도무지 AI를 붙여도 문제점 해결을 못하는데 개선 방안 없나?" — 원인 하나: AI는 장면의 태그 이름('Base CNC | Start')만 보고
그 설비가 어떻게 움직이는지를 짐작했다(가공기가 무엇을 기다리는지, 집게의 Moving이 언제 켜지는지, 분류기의 세 태그가 무엇인지).

여기 적은 것은 **Factory IO 설명서(docs.factoryio.com/manual/parts — stations · heavy-load · light-load · sensors · operators · items)에서
읽은 것**이다(2026-11-19). 항목마다 앞부분(태그·수치)은 설명서 그대로이고, "Consequences:" 뒤는 **그 사실에서 끌어낸 것**(설명서에 그 문장이 있는 것이 아니다 —
실제 Factory IO에서 확인하면 여기 적을 것). 설명서에 없는 설비는 적지 않는다. 장면의 태그 이름은 사용자가 바꿔 둔 것일 수 있어, 설명서의 원래 태그 이름(`#` 자리가 번호)과
뜻을 같이 준다 — AI가 이름·종류(입력/출력)·개수로 맞춰 본다.

`notes(layout)` = 그 장면에 있는 설비(prefab)의 항목만 골라 한 덩이 글로(없으면 "").
"""
from __future__ import annotations

import re

# (prefab 이름에 맞출 정규식, 제목, 글) — 위에서부터 처음 맞는 것 하나
PARTS: list[tuple[str, str, str]] = [
    (r"^MachiningCenter", "Machining Center (가공기)",
     "A station: the articulated robot WAITS for raw material at the ENTRY BAY; when new material is detected the robot loads it into the CNC by itself, "
     "machines it (lid 6 s, base 3 s) and puts the item on the EXIT BAY. You do not move the robot.\n"
     "Outputs: (Start) = starts the station · (Stop) = stops robot and CNC — to restart press Start or Reset · (Reset) = resets the station · "
     "(Produce Lids) = True → lids, False → bases.\n"
     "Inputs: (Is Busy) = an item is being processed (only while one is inside — it does NOT turn on just because Start is on) · "
     "(Has Error) = an INVALID item at the entry bay (only RAW MATERIAL is valid — a lid/base/pallet/box there is an error) · (Opened) = door open · (Progress) 0-100.\n"
     "Consequences: Busy can only turn on after a raw material actually reached the entry bay with the station started. A step that waits for 'Busy on' while no part "
     "can reach the entry bay stalls forever — check that the feeding conveyor ends AT the entry bay and that the item is raw material. "
     "The item leaves on the exit bay — the next conveyor must start there. Never hold Stop on."),
    (r"^TwoAxisPickNPlace", "Two-Axis Pick & Place (2축 집게)",
     "Digital configuration — outputs: Z = 'move along Z-axis' · X = 'move along X-axis' (one bool each: on = moved out, off = back) · Rotate CW / Rotate CCW (arm, 90° steps) · "
     "Gripper CW / Gripper CCW · (Grab) = suction cup on.\n"
     "Inputs: (Moving X) / (Moving Z) / (Rotating) / (Gripper rotating) = True ONLY WHILE that axis is moving · (Detected) = the suction cup sees an item.\n"
     "X stroke 1.125 m, Z stroke 0.625 m, speed 2 m/s — a full stroke takes well under 1 s.\n"
     "Consequences: 'Moving' is a short pulse — do not wait for 'Moving on' in a step (it may already be over); wait for 'Detected on' after lowering Z, or use a short time (≈1 s) per move. "
     "Keep (Grab) on in EVERY step from picking until releasing. A usual cycle: Z on → until Detected on → +Grab, Z off (time 1 s) → +X on (time 1.5 s) → +Z on (time 1 s) → Grab off (time 0.5 s) → Z off → X off. "
     "The manual says bases and lids should be aligned by Positioning Bars before assembling."),
    (r"^PickNPlace", "Pick & Place (3축 갠트리)",
     "Digital configuration: X(+)/X(-)/Y(+)/Y(-)/Z(+)/Z(-) each take ONE STEP of 0.125 m on every RISING EDGE (holding the output on does not keep moving). "
     "C(+) rotates the gripper, (Grab) = suction cups. Inputs: (Moving-Z), (Moving-XY) while moving, (Box Detected), (C Limit).\n"
     "Analog configuration: X/Y/Z Set Point (V) 0-10 = target position.\n"
     "Consequence: with digital tags a move of several steps needs several pulses — a design step that just holds X(+) on moves 0.125 m once."),
    (r"^Positioning(Left|Right)Bar", "Positioning Bars (위치 결정기)",
     "Clamps an item at a fixed place (commonly before a Pick & Place). Outputs: (Clamp) = clamp · (Raise) = raise the bar out of the way. "
     "Inputs: (Clamped) = item clamped OR limit reached (so it also turns on with nothing there) · (Limit) = vertical limit reached.\n"
     "Consequences: while clamped and down, the item cannot move on — release the clamp and RAISE the bar before the conveyor carries the item away; lower it again for the next item."),
    (r"^PopUpWheelSorter", "Pop-Up Wheel Sorter (팝업 휠 분류기)",
     "Diverts items to three directions; normally centred. Outputs: (+) = raise the wheels and rotate them (this is the drive — without it the item is not driven) · "
     "(Left) = turn wheels left, off = back to centre · (Right) = turn wheels right, off = back to centre.\n"
     "Consequences: straight through = (+) only. Divert = (+) AND (Left) or (Right) held on until the item has left the sorter. If only Left/Right is on without (+), nothing moves."),
    (r"^Pusher", "Pusher (푸셔)",
     "Pneumatic pusher, stroke 0.9 m. Monostable: one output = move forward while on (returns when off). Bistable: (+) forward, (-) backward. "
     "Inputs: (Front Limit) = fully extended · (Back Limit) = at home — Back Limit is ON AT REST.\n"
     "Consequences: never wait for 'Back Limit on' as proof that something happened (it is already on). Push = output on until Front Limit on (or ≈1 s), then off."),
    (r"^StopBlade", "Stop Blade (멈춤 날)",
     "Normally DOWN (items pass). Output = Raise (blocks/accumulates items while on)."),
    (r"^RollerStop", "Roller Stop (롤러 멈춤)",
     "Normally DOWN (pallets pass). Output = Raise (stops the pallet while on). A raised stop in a step that waits for a sensor BEYOND it stalls the line."),
    (r"^Turntable", "Turntable (턴테이블)",
     "Outputs: Roll (+) = load (rolls in the arrow direction) · Roll (-) = unload · Turn = turn the table (monostable: one bool; bistable has (+) counterclockwise / (-) clockwise). "
     "Inputs: (Front Limit) / (Back Limit) = the table's front / back sensor (capacitive, range 0.1 m) · (Limit 0) = table rotation at minimum · (Limit 90) = table rotation at maximum.\n"
     "Consequences: (Limit 0) is on at rest. Straight through = Roll (+) only. To send sideways: Roll (+) until the item is on the table → Turn on until Limit 90 → roll out (keep Turn on) → Turn off until Limit 0 before the next item."),
    (r"^ChainTransfer", "Chain Transfer",
     "Outputs: (+) / (-) = roll · (Left) / (Right) = raise the platform and run the chain left/right (transfers the pallet sideways)."),
    (r"^Elevator", "Elevator (엘리베이터)",
     "Outputs: (Up) / (Down) = move the platform while on · (Slow) = 20 % speed · (+) / (-) = roll the platform's rollers. Inputs: (Left Limit) / (Right Limit) = retroreflective sensors at each end of the platform (item detected). "
     "Platform stroke 7 m at 0.68 m/s (≈10 s end to end). Analog configuration: Set Point (V) 0-10 = target height, Position (V) = current."),
    (r"^StackerCrane", "Stacker Crane and Rack (스태커 크레인)",
     "Numerical configuration: Target Position (integer) = cell 1-54 to move to; 0 = stop where it is; a value above 54 = rest position (55). "
     "Outputs: (Left) / (Right) = move forks left/right · Lift = slightly raise the platform (to take the load off the conveyor / rack). "
     "Inputs: Moving-X / Moving-Z = True while moving · Left Limit / Middle Limit / Right Limit = forks at left / middle / right.\n"
     "Consequences: Middle Limit is on at rest. A usual store cycle: Target 55 (rest, at the loading conveyor) → forks toward the conveyor until that side's limit → Lift on → forks back until Middle Limit → Target = cell (wait: Moving-X and Moving-Z off, or time) → forks toward the rack until limit → Lift off → forks back until Middle → Target 55. "
     "Which side (Left/Right) the loading conveyor and the rack are on is not in the scene file. The rack is single-deep (one pallet deep)."),
    (r"^ConveyorScale", "Conveyor Scale (저울 컨베이어)",
     "Outputs (+) / (-) = run the belt. Input Weight (V) = 0-10 V over the scale's capacity (20 kg or 100 kg configuration — which one is not in the tag list). "
     "Item weights from the manual: raw material blue 8 / green 8 / metal 10 kg · product lid 5 / 5 / 7 kg · product base 7 / 7 / 9 kg."),
    (r"^VisionSensor", "Vision Sensor (비전 센서)",
     "Recognises raw materials, product lids and product bases and their colour, range 0.3-2 m. 'All Numerical' value: 0 none · 1 blue raw · 2 blue lid · 3 blue base · "
     "4 green raw · 5 green lid · 6 green base · 7 metal raw · 8 metal lid · 9 metal base. 'All Digital' = the same number in bits 0-3. "
     "'All ID' = a unique random ID per item (NOT a type — do not compare it with 1-9). A single-bool configuration = detecting that one kind.\n"
     "It reads 0 when no item is in view — compare only while a presence sensor at the same place is on, or use '<> 0'."),
    (r"^Retroreflective", "Retroreflective Sensor (반사형 센서)",
     "Needs a reflector; range up to 6 m. (The manual's tag description says 'light beam interrupted', but on the user's PC the value was ON at rest and went OFF when an item blocked the beam.) "
     "Consequences: check the current value in the record — if it is ON with nothing there, wait with until 'off' for arrival."),
    (r"^Diffuse", "Diffuse Sensor (확산형 센서)",
     "ON while it detects any solid object within its range (0-1.6 m). OFF at rest."),
    (r"^LightArray", "Light Array",
     "8 parallel beams. Numerical: each bit = one beam; Analog: 10 × interrupted beams / 8 (V) — used to measure height."),
    (r"^RFIDReader", "RFID Reader",
     "Command (int): 0 = is a tag available? · 1 = read serial number · 2 = read data · 3 = write data · 4 = clear. Set Command (and Memory Index / Write Data), then a rising edge on Execute Command. "
     "Status: 0 = success, 1 = no tag, 2 = too many tags, 3 = invalid index, 4 = invalid command. Command ID counts executed commands. Range 0.5 m. "
     "Raw materials, product lids and bases carry NO RFID tag (pallets and boxes do)."),
    (r"^Emitter", "Emitter",
     "Output = emit while on. How many and how often are SCENE SETTINGS (see the scene settings list): 'UpTo' = total number it will ever emit (0 = no limit)."),
    (r"^Remover", "Remover",
     "Output = remove items that enter its volume while on."),
    (r"^StopPushButton|^EmergencyStop", "Stop button / Emergency stop",
     "Normally CLOSED contact: ON at rest, OFF while pressed/activated."),
    (r"^Selector", "Selector",
     "One input per position: the input of the selected position is ON."),
    (r"^Tank", "Tank",
     "Fill Valve / Discharge Valve (V) 0-10 = valve opening; Level Meter (V) 0-10; Flow Meter (V) 0-10."),
]

CONVEYOR = ("Conveyors (belt / roller / curved / loading)",
            "Digital: one output = run in the ARROW direction. Digital (+/-): (+) = arrow direction, (-) = reverse. Analog (V): -10..10 = speed both ways. "
            "Speeds: belt 0.6 m/s, roller 0.45 m/s (digital) — a 4 m belt takes ≈7 s, a 6 m roller conveyor ≈13 s to cross. "
            "A conveyor that is not on does not carry the item to the next sensor.")


def lookup(prefab: str):
    """prefab 이름 → (제목, 글) 또는 None"""
    for pat, title, text in PARTS:
        if re.search(pat, prefab or ""):
            return title, text
    if "Conveyor" in (prefab or "") and "Scale" not in prefab:
        return CONVEYOR
    return None


def notes(layout: dict | None, only: set | None = None) -> str:
    """이 장면에 있는 설비의 설명서 항목 → AI에게 줄 글(없으면 ""). only = 설비 번호들 — 주면 그 설비의 것만.
    항목마다 이 장면에서 그 설비가 무엇인지(구역 이름 · 장치)를 붙여, 바뀐 태그 이름과 설명서의 태그를 맞춰 볼 수 있게 한다."""
    seen: dict[str, dict] = {}
    for p in (layout or {}).get("parts") or []:
        if only is not None and p.get("i") not in only:
            continue
        hit = lookup(p.get("prefab") or "")
        if not hit or not p.get("tags"):
            continue
        e = seen.setdefault(hit[0], {"text": hit[1], "units": []})
        if hit is not CONVEYOR and len(p["tags"]) >= 2 and len(e["units"]) < 6:    # 태그가 하나뿐인 것(센서·Emitter)은 태그 목록으로 충분
            devs = ", ".join(f"{t['device']} = {t['name'].split(' | ')[-1]}" + (f" (원래 태그: {t['role']})" if t.get("role") else "") for t in p["tags"] if t.get("device"))
            name = p["tags"][0]["name"].split(" | ")[0]
            if devs:
                e["units"].append(f"    이 장면: [{name}]" + (f" 동작 방식 {p['mode']} ·" if p.get("mode") and "Default" not in p["mode"] else "") + f" {devs}")
    if not seen:
        return ""
    rows = []
    for title, e in seen.items():
        rows.append(f"■ {title}\n  " + e["text"].replace("\n", "\n  ") + ("\n" + "\n".join(e["units"]) if e["units"] else ""))
    return ("[Factory IO 설명서 — 이 장면에 있는 설비가 실제로 움직이는 방식. 태그 이름은 사용자가 바꿨을 수 있으니 뜻·종류(입력/출력)로 맞춰 볼 것. "
            "'Consequences:' 뒤는 설명서의 사실에서 끌어낸 것이다. 여기 적힌 것과 어긋나는 설계(예: 켜질 수 없는 신호를 기다림)가 멈춤의 흔한 원인이다]\n" + "\n".join(rows))
