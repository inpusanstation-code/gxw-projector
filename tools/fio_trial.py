"""래더를 Factory IO에 붙여 실제로 돌려 본다 (pymodbus) — AI가 만든 래더를 앱에 올리기 전에 공장이 움직이는지 확인하는 도구.

    uv run --with pymodbus python tools/fio_trial.py <명령 목록.il.txt> --seconds 120 --watch D120,D122
    uv run --with pymodbus python tools/fio_trial.py <명령 목록.il.txt> --check          (붙지 않고 문법만)
    uv run --with pymodbus python tools/fio_trial.py <명령 목록.il.txt> --register 이름    (돌려 보지 않고 앱에 올리기만: --seconds 0)

- Factory IO는 gxw_ladder.factoryio가 찾는다(프로세스가 연 포트, 장면 파일의 태그). --scene / --host / --port로 바꿀 수 있다.
- 매핑은 장면 그대로: 센서 n → X(16진 n), 액추에이터 n → Y(20+n), 아날로그 센서 → D n, 아날로그 출력 → D(100+n).
- 돌리는 동안 센서가 바뀔 때마다(이름으로), --watch 장치가 바뀔 때마다 한 줄. 끝나면 센서별 켜진 횟수와 PLC 알림.
- 시작할 때 시뮬레이션이 돌고 있으면 코일을 모두 꺼서 멈춘다(Run 코일이 꺼지면 Factory IO가 장면을 처음 상태로 되돌린다 — 이 PC에서 확인). --keep이면 그대로 이어서.
- 끝낼 때 코일을 모두 끈다. Ctrl+C로도 같다.
- --register: 같은 폴더의 <이름>.names.json(안쪽 장치 메모)이 있으면 함께 올린다. 앱의 AI 조작 창구가 '세팅' 이상으로 켜져 있으면
  그쪽으로(gxw_new_project → 화면이 바로 바뀜), 아니면 data/projects·data/maps에 써 둔다(앱에서 파일 → 열기 / 최근 파일).
"""
from __future__ import annotations

import argparse
import inspect
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
except (AttributeError, ValueError):
    pass

from gxw_ladder import factoryio  # noqa: E402
from gxw_ladder.ilcsv import parse_il_text  # noqa: E402
from gxw_ladder.ladder import build_ladder  # noqa: E402
from gxw_ladder.plc import PLC, unsupported  # noqa: E402


def check(ins) -> list[str]:
    errs = []
    for r in build_ladder(ins):
        errs += r.errors
    errs += [f"시뮬레이터가 모르는 명령: {op} (명령 {n}번째)" for n, op in unsupported(ins)]
    return errs


def register(name: str, il_text: str, scene: dict, names: dict, server: dict | None) -> str:
    import newproject
    mapping = factoryio.scene_mapping(scene)
    mapping["names"].update(names)
    via = newproject.via_mcp(ROOT / "data", name, il_text, scene["path"], names, server)
    if via:
        return via
    path = newproject.write_project(ROOT / "data", name, il_text, mapping, server)
    return f"앱의 AI 조작 창구가 꺼져 있어 파일로 올렸습니다: {path}\n  앱을 다시 켜면 최근 파일 맨 위에 있고, 켜져 있는 앱에서는 파일 → 열기로 이 파일을 고르면 됩니다."


def main() -> int:
    ap = argparse.ArgumentParser(description="래더를 Factory IO에 붙여 돌려 본다 (pymodbus)")
    ap.add_argument("il")
    ap.add_argument("--scene", help="장면 파일(.factoryio) — 안 주면 지금 값과 가장 맞는 최근 장면")
    ap.add_argument("--host")
    ap.add_argument("--port", type=int)
    ap.add_argument("--unit", type=int, default=1)
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--scan-ms", type=int, default=30)
    ap.add_argument("--watch", default="", help="바뀔 때마다 보여 줄 장치 (쉼표로)")
    ap.add_argument("--status", type=float, default=15, help="상태 출력 주기(초)")
    ap.add_argument("--quiet", default="", help="바뀌어도 줄을 찍지 않을 센서 이름에 든 글 (쉼표로)")
    ap.add_argument("--keep", action="store_true", help="돌고 있는 시뮬레이션을 멈추지 않고 그 상태에서 이어서")
    ap.add_argument("--check", action="store_true", help="붙지 않고 검사만")
    ap.add_argument("--register", metavar="이름", help="앱에 새 프로젝트로 올린다")
    a = ap.parse_args()

    text = Path(a.il).read_text(encoding="utf-8")
    ins = parse_il_text(text)
    errs = check(ins)
    print(f"명령 {len(ins)}개" + (f" — 문제 {len(errs)}개" if errs else " — 문법 문제 없음"))
    for e in errs[:20]:
        print("  ", e)
    if a.check or (errs and not a.register):
        return 1 if errs else 0

    sv = factoryio.survey({"fio_host": a.host or "127.0.0.1", "fio_port": a.port or 502, "fio_unit": a.unit}, a.scene)
    scene, server = sv["scene"], sv["server"]
    if a.host and a.port:
        server = {"host": a.host, "port": a.port}
    if not scene:
        print("장면 파일을 찾지 못했습니다 — --scene으로 알려 주세요")
        return 2
    print(f"장면: {scene['name']}" + (" (추정 — 다르면 --scene)" if sv["scene_guess"] else "") + f"   Factory IO: {server or '응답 없음'}")
    mapping = factoryio.scene_mapping(scene)
    names_file = Path(a.il).with_suffix("").with_suffix(".names.json")
    names = json.loads(names_file.read_text(encoding="utf-8")) if names_file.exists() else {}

    code = 0
    if a.seconds > 0:
        if not server:
            print("Factory IO의 Modbus 서버가 응답하지 않습니다 — FILE → DRIVERS → Modbus TCP/IP Server → CONNECT")
            return 2
        code = trial(a, ins, mapping, server)
    if a.register:
        print(register(a.register, text, scene, names, server))
    return code


def trial(a, ins, mapping, server) -> int:
    from pymodbus.client import ModbusTcpClient
    client = ModbusTcpClient(server["host"], port=server["port"], timeout=2)
    if not client.connect():
        print("연결 실패")
        return 2
    kw = "device_id" if "device_id" in inspect.signature(client.read_coils).parameters else "slave"   # pymodbus 3.10부터 이름이 바뀜
    unit = {kw: a.unit}
    di, co, ir, hr = (mapping[k] for k in ("inputs", "outputs", "input_registers", "holding_registers"))
    n_di, n_co, n_ir, n_hr = (max(m.values()) + 1 if m else 0 for m in (di, co, ir, hr))
    name = mapping["names"]
    plc = PLC(ins)
    watch = [w.strip().upper() for w in a.watch.split(",") if w.strip()]
    quiet = [q for q in a.quiet.split(",") if q]
    prev_i, prev_w, rises = {}, {}, {}
    # 깨끗한 상태에서 시작: 시뮬레이션이 돌고 있으면 코일을 모두 꺼서(Run 포함) 멈춘다 — Factory IO가 장면을 처음 상태로 되돌린다
    running = next((addr for dev, addr in di.items() if name.get(dev) == factoryio.SPECIAL["RunInputKey"]), None)
    if running is not None and not a.keep and client.read_discrete_inputs(running, count=1, **unit).bits[0]:
        client.write_coils(0, [False] * n_co, **unit)
        for _ in range(50):
            time.sleep(0.1)
            if not client.read_discrete_inputs(running, count=1, **unit).bits[0]:
                break
        time.sleep(1.0)
        print("[준비] 돌고 있던 시뮬레이션을 멈춰 장면을 처음 상태로 되돌렸습니다")
    t0 = last_status = time.monotonic()
    print(f"[시작] {a.seconds:.0f}초 동안 돌립니다 (센서 {n_di}, 코일 {n_co}, 입력 레지스터 {n_ir}, 보유 레지스터 {n_hr})")
    try:
        while time.monotonic() - t0 < a.seconds:
            ts = time.monotonic()
            r1 = client.read_discrete_inputs(0, count=n_di, **unit)
            r2 = client.read_input_registers(0, count=n_ir, **unit) if n_ir else None
            if r1.isError() or (r2 is not None and r2.isError()):
                print("읽기 오류:", r1, r2)
                return 3
            el = ts - t0
            for dev, addr in di.items():
                v = bool(r1.bits[addr])
                plc.write(dev, v)
                if prev_i.get(dev) is not None and prev_i[dev] != v:
                    if v:
                        rises[dev] = rises.get(dev, 0) + 1
                    if not any(q in name.get(dev, "") for q in quiet):
                        print(f"{el:7.1f}s  {dev:<4} {name.get(dev, ''):<28} {'ON' if v else 'off'}")
                prev_i[dev] = v
            for dev, addr in ir.items():
                v = r2.registers[addr]
                v = v - 65536 if v > 32767 else v
                plc.write(dev, v)
                if prev_i.get(dev) is not None and prev_i[dev] != v and not any(q in name.get(dev, "") for q in quiet):
                    print(f"{el:7.1f}s  {dev:<4} {name.get(dev, ''):<28} = {v}")
                prev_i[dev] = v
            plc.scan()
            if n_co:
                client.write_coils(0, [bool(plc.read(d)) for d in _by_addr(co, n_co)], **unit)
            if n_hr:
                vals = [0] * n_hr
                for dev, addr in hr.items():
                    vals[addr] = int(plc.read(dev)) & 0xFFFF
                client.write_registers(0, vals, **unit)
            for w in watch:
                v = plc.read(w)
                if prev_w.get(w) != v:
                    print(f"{el:7.1f}s  >> {w} {names_of(w, a)} = {v}")
                    prev_w[w] = v
            if ts - last_status >= a.status:
                last_status = ts
                on = [name.get(d, d) for d in co if plc.read(d)]
                print(f"{el:7.1f}s  [상태] 켜진 출력 {len(on)}개: {', '.join(on)}")
            time.sleep(max(0.0, a.scan_ms / 1000 - (time.monotonic() - ts)))
    except KeyboardInterrupt:
        print("(중단)")
    finally:
        try:
            if n_co:
                client.write_coils(0, [False] * n_co, **unit)
        except Exception:  # noqa: BLE001
            pass
        client.close()
    print("[끝] 코일을 모두 껐습니다")
    print("센서가 켜진 횟수:", ", ".join(f"{name.get(d, d)} {n}" for d, n in sorted(rises.items(), key=lambda x: -x[1])) or "(변화 없음)")
    if watch:
        print("마지막 값:", ", ".join(f"{w}={plc.read(w)}" for w in watch))
    warns = sorted(plc.warnings)
    if warns:
        print("PLC 알림:")
        for w in warns[:15]:
            print("  ", w)
    return 0


_ORDER: dict[int, list] = {}


def _by_addr(co: dict, n: int) -> list:
    """코일 주소 순서의 장치 목록 (빈 주소는 늘 꺼진 SM401)"""
    key = id(co)
    if key not in _ORDER:
        order = ["SM401"] * n
        for dev, addr in co.items():
            order[addr] = dev
        _ORDER[key] = order
    return _ORDER[key]


_NAMES: dict = {}


def names_of(dev: str, a) -> str:
    if not _NAMES:
        f = Path(a.il).with_suffix("").with_suffix(".names.json")
        _NAMES.update(json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"": ""})
    return f"({_NAMES[dev]})" if dev in _NAMES else ""


if __name__ == "__main__":
    sys.exit(main())
