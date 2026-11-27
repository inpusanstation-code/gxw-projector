"""창고 분류 기준 — 팔레트를 어느 스태커 크레인(내보내기 줄)으로 보낼지.

사용자: "RFID 인식으로 분류 기준을 나누고 stacker 2개에 분류 기준대로 분배 … 기준은 니가 임의로 우선 나누고 나중에 유저가 그 기준을 변경할 수 있도록 앱에".
설정은 설계의 ui.wh_sort에 둔다:
  {reader: RFID '읽은 값' 레지스터(D16) · targets: [{line: 내보내기 줄 이름, label: "크레인 1", base: [그 줄이 시작하려면 늘 맞아야 하는 조건]}, …(2개)],
   mode: parity(짝수 → 첫째) | parity_swap(홀수 → 첫째) | below(번호 < value → 첫째) | free(비어 있는 쪽, 둘째 먼저) | only0 | only1, value}
apply()가 두 줄의 start_when을 base + 분류 조건으로 다시 쓴다(설계 ops). 팔레트의 RFID 일련번호는 Factory IO가 매기는 수(6414, 6420 …)라 짝수·홀수가 고르게 섞인다.
"""
from __future__ import annotations

import flowgen

MODES = {
    "parity": "RFID 번호가 짝수 → {0}, 홀수 → {1}",
    "parity_swap": "RFID 번호가 홀수 → {0}, 짝수 → {1}",
    "below": "RFID 번호가 {v}보다 작으면 → {0}, 크거나 같으면 → {1}",
    "free": "분류 없이 비어 있는 크레인으로({1} 먼저)",
    "only0": "모두 {0}로",
    "only1": "모두 {1}로",
}


def describe(cfg: dict) -> str:
    t = cfg.get("targets") or [{}, {}]
    return MODES.get(cfg.get("mode") or "parity", MODES["parity"]).format(t[0].get("label", "첫째"), t[1].get("label", "둘째"), v=cfg.get("value", 0))


def _cls(cfg: dict, i: int) -> list | None:
    """i번 크레인으로 보낼 분류 조건(리스트), 그 크레인으로 절대 안 보내면 None"""
    mode, rd = cfg.get("mode") or "parity", cfg.get("reader") or "D16"
    if mode in ("parity", "parity_swap"):
        even_to = 0 if mode == "parity" else 1
        f = lambda d: {"type": "bit", "dev": d, "bit": 0, "value": 0 if i == even_to else 1}      # noqa: E731
    elif mode == "below":
        f = lambda d: {"type": "cmp", "dev": d, "op": "<" if i == 0 else ">=", "value": int(cfg.get("value") or 0)}      # noqa: E731
    else:
        f = None
    if f:
        alt = cfg.get("alt")                 # {status, data, status2}: 리더가 둘 — 첫째가 못 읽으면(상태 ≠ 0) 둘째 리더의 번호로
        if alt:                              # (Twin-Cell: 셀 2 팔레트는 Inbound table에서 돌아 들어와 태그가 반대쪽 리더 쪽에 온다)
            st = alt["status"]
            return [{"type": "any", "conds": [{"type": "all", "conds": [{"type": "cmp", "dev": st, "op": "=", "value": 0}, f(rd)]},
                                              {"type": "all", "conds": [{"type": "cmp", "dev": st, "op": "<>", "value": 0}, f(alt["data"])]}]}]
        return [f(rd)]
    if mode == "only0":
        return [] if i == 0 else None
    if mode == "only1":
        return [] if i == 1 else None
    return []                                                 # free


def ops(spec: dict, cfg: dict) -> list[dict]:
    """두 내보내기 줄의 start_when을 다시 쓰는 설계 ops + ui.wh_sort 저장"""
    if cfg.get("mode") not in MODES:
        raise ValueError(f"분류 방식은 {', '.join(MODES)} 가운데 하나")
    names = [l.get("name") for l in spec.get("lines") or []]
    out = []
    t = cfg.get("targets") or []
    if len(t) != 2:
        raise ValueError("크레인(내보내기 줄)은 두 개여야 합니다")
    idx = []
    for tg in t:
        if tg.get("line") not in names:
            raise ValueError(f"설계에 '{tg.get('line')}' 줄이 없습니다")
        idx.append(names.index(tg["line"]))
    other = lambda i: flowgen.seq_devs(idx[1 - i] + 1)["step"]      # noqa: E731 — 다른 내보내기 줄의 단계 레지스터
    for i, q in enumerate(idx):
        c = _cls(cfg, i)
        base = list(t[i].get("base") or [])
        if c is None:
            conds = base + [{"type": "cmp", "dev": other(i), "op": "<", "value": -1}]      # 결코 맞지 않음(단계는 0 이상)
        else:
            conds = base + c
            if cfg.get("mode") == "free" and i == 0:            # 비어 있는 쪽: 둘째 길이 차 있을 때만 첫째로
                conds.append({"type": "cmp", "dev": flowgen.seq_devs(idx[1] + 1)["step"], "op": ">", "value": 0})
        conds = conds or [{"type": "cmp", "dev": other(i), "op": ">=", "value": 0}]          # 늘 맞음(조건이 하나도 없을 때)
        out.append({"op": "set", "path": f"lines.{q}.start_when", "value": {"type": "all", "conds": conds}})
    ui = dict(spec.get("ui") or {})
    ui["wh_sort"] = {k: cfg.get(k) for k in ("reader", "alt", "targets", "mode", "value")}
    out.append({"op": "set", "path": "ui", "value": ui})
    return out
