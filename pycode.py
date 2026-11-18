"""pymodbus 코드 보기 — 지금 앱이 Factory IO와 주고받는 것을 그대로 하는 파이썬 스크립트를 글로 만든다(학습용).

사용자: "pymodbus 코드 보는 버튼도". 앱의 Modbus 연결(runtime.FactoryIOLink)이 스캔마다 하는 일 —
센서 읽기(FC02) · 아날로그 읽기(FC04) → 제어 → 코일 쓰기(FC15) · 레지스터 쓰기(FC16) — 을 pymodbus로 옮긴 것.
주소·이름은 **지금 설정과 I/O 매핑**에서만 온다(지어내지 않는다). 래더는 옮기지 않는다 — `control()`에 학생이 직접 쓴다.
pymodbus는 앱 의존성이 아니다: `uv run --with pymodbus python <파일>`.
"""
from __future__ import annotations

TABLES = (("inputs", "SENSORS", "센서 (Discrete Input, FC 02) — Factory IO → PLC 비트"),
          ("outputs", "ACTUATORS", "액추에이터 (Coil, FC 15) — PLC 비트 → Factory IO"),
          ("input_registers", "ANALOG_IN", "아날로그 센서 (Input Register, FC 04) — Factory IO → PLC 워드"),
          ("holding_registers", "ANALOG_OUT", "아날로그 출력 (Holding Register, FC 16) — PLC 워드 → Factory IO"))


def _table(var: str, title: str, rows: dict, names: dict) -> str:
    out = [f"# {title}", f"{var} = {{"]
    for dev, addr in sorted(rows.items(), key=lambda kv: kv[1]):
        note = f"   # {names[dev]}" if names.get(dev) else ""
        out.append(f'    "{dev}": {int(addr)},{note}')
    return "\n".join(out + ["}"])


def pymodbus_script(settings: dict, mapping: dict, title: str = "") -> str:
    names = mapping.get("names") or {}
    tables = "\n\n".join(_table(var, label, mapping.get(key) or {}, names) for key, var, label in TABLES)
    ins, outs = mapping.get("inputs") or {}, mapping.get("outputs") or {}
    x0 = min(ins, key=ins.get) if ins else None
    y0 = min(outs, key=outs.get) if outs else None
    example = (f'    # 예: {x0}{"(" + names[x0] + ")" if names.get(x0) else ""}이 켜져 있는 동안 '
               f'{y0}{"(" + names[y0] + ")" if names.get(y0) else ""}을 켠다\n    # y["{y0}"] = x["{x0}"]'
               if x0 and y0 else "    # (매핑된 센서·액추에이터가 없다)")
    return f'''"""{title or "GXW Ladder"} — Factory IO를 pymodbus로 직접 읽고 쓰는 예

GXW Ladder가 스캔마다 하는 일을 그대로 옮긴 것:
  1) 센서 읽기      read_discrete_inputs (FC 02), read_input_registers (FC 04)
  2) 제어 논리      control()  ← 앱에서는 래더 프로그램이 이 자리에 있다
  3) 출력 쓰기      write_coils (FC 15), write_registers (FC 16)
주소는 0부터. 아래 표는 앱의 [연결 대상 · I/O] 매핑과 같다.

실행:  uv run --with pymodbus python 이_파일.py     (또는 pip install pymodbus)
Factory IO: FILE → DRIVERS → Modbus TCP/IP Server → CONNECT, 그리고 ▶ 실행.
앱이 같은 Factory IO에 붙어 RUN 중이면 서로 다른 값을 쓰게 되니 앱은 STOP 하거나 연결을 끊고 돌릴 것.
"""
import time

from pymodbus.client import ModbusTcpClient

HOST, PORT, UNIT = "{settings.get("fio_host", "127.0.0.1")}", {int(settings.get("fio_port", 502))}, {int(settings.get("fio_unit", 1))}
SCAN = {max(0.01, float(settings.get("scan_ms", 50)) / 1000):g}          # 초 — 한 바퀴 도는 주기

{tables}


def call(fn, *args, **kw):
    """pymodbus는 판마다 유닛 번호 인자 이름이 다르다(device_id / slave / unit) — 되는 것으로 부른다."""
    for key in ("device_id", "slave", "unit"):
        try:
            r = fn(*args, **{{key: UNIT}}, **kw)
        except TypeError:
            continue
        if r.isError():
            raise IOError(f"{{fn.__name__}}{{args}}: {{r}}")
        return r
    raise TypeError("이 pymodbus 판의 인자 이름을 모르겠습니다")


def read_bits(client, table):
    """표의 주소를 한 번에 읽어 {{장치: True/False}}"""
    if not table:
        return {{}}
    lo, hi = min(table.values()), max(table.values())
    bits = call(client.read_discrete_inputs, lo, count=hi - lo + 1).bits
    return {{dev: bool(bits[addr - lo]) for dev, addr in table.items()}}


def read_words(client, table):
    if not table:
        return {{}}
    lo, hi = min(table.values()), max(table.values())
    regs = call(client.read_input_registers, lo, count=hi - lo + 1).registers
    return {{dev: regs[addr - lo] for dev, addr in table.items()}}


def write_bits(client, table, values):
    """주소가 이어진 덩어리마다 write_coils 한 번(매핑에 없는 주소는 건드리지 않는다)"""
    for lo, vals in runs(table, values, False):
        call(client.write_coils, lo, vals)


def write_words(client, table, values):
    for lo, vals in runs(table, values, 0):
        call(client.write_registers, lo, vals)


def runs(table, values, default):
    out = []
    for dev, addr in sorted(table.items(), key=lambda kv: kv[1]):
        v = values.get(dev, default)
        if out and addr == out[-1][0] + len(out[-1][1]):
            out[-1][1].append(v)
        else:
            out.append((addr, [v]))
    return out


def control(x, d, y, w):
    """제어 논리 — x: 센서 비트, d: 아날로그 입력, y: 액추에이터 비트(여기에 쓴다), w: 아날로그 출력(여기에 쓴다)
    스캔마다 한 번 불린다. y·w는 지난 스캔의 값이 남아 있다(자기유지를 만들 수 있다)."""
{example}
    pass


def main():
    client = ModbusTcpClient(HOST, port=PORT)
    if not client.connect():
        raise SystemExit(f"{{HOST}}:{{PORT}}에 붙지 못했습니다 — Factory IO의 드라이버가 CONNECT 됐는지, 포트가 맞는지 확인")
    y = {{dev: False for dev in ACTUATORS}}
    w = {{dev: 0 for dev in ANALOG_OUT}}
    last = {{}}
    try:
        while True:
            x, d = read_bits(client, SENSORS), read_words(client, ANALOG_IN)      # 1) 읽기
            control(x, d, y, w)                                                   # 2) 논리
            write_bits(client, ACTUATORS, y)                                      # 3) 쓰기
            write_words(client, ANALOG_OUT, w)
            now = {{**x, **d, **y, **w}}
            for dev, v in now.items():                                            # 바뀐 것만 한 줄씩
                if last.get(dev) != v:
                    print(f"{{time.strftime('%H:%M:%S')}}  {{dev}} = {{v}}")
            last = now
            time.sleep(SCAN)
    except KeyboardInterrupt:
        pass
    finally:
        write_bits(client, ACTUATORS, {{}})                                       # 끝낼 때 출력은 모두 끈다
        client.close()


if __name__ == "__main__":
    main()
'''
