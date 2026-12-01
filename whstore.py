"""흐름도에서 고른 '적재할 창고' ↔ 설계의 창고 분류 지점(RFID 등으로 크레인을 나누는 곳 — ui.sorts, routines.sort_ops).

사용자: "중간에 rfid로 warehouse 적재위치를 다르게 하는 부분도 있는데 그것도 앱이 자동으로 처리하게 해줘야지".
흐름도의 선택(cfg.item_routes[Emitter][재료]["@store"] = 창고 key | "none")은 그림일 뿐이었고, 실제로 어느 크레인으로 갈지는 설계의 분류 지점(D700+s)이 정한다.
  info(spec, cranes)  = 그 분류 지점을 읽는다 → 흐름도가 '래더는 지금 이렇게 나눈다'를 보여 준다(규칙 글 · 보낼 곳마다 어느 창고인지 · 모두 한 곳이면 uniform).
  plan(spec, inf, wants) = 흐름도의 선택을 분류 규칙으로:
     · 고른 것이 없다 → 앱이 '모두 한 곳'으로 바꿔 둔 적이 있으면 예전 규칙(RFID)으로 되돌린다
     · 고른 창고가 하나뿐 → **모든 팔레트를 그 창고로**(규칙 없음 · 기본 = 그 창고) — 앱이 바로 넣는다(AI 없이, 되돌리기 가능)
     · 재료마다 다른 창고 → RFID 번호(팔레트 일련번호)로는 재료를 구별할 수 없다 → AI에게(재료를 알아보는 신호를 붙잡아 규칙으로)
     · "none"(적재하지 않음) → 분류 지점에 출고(Remover) 쪽 보낼 곳이 있으면 모두 그리로, 없으면 AI에게
앱이 '모두 한 곳'으로 바꿀 때 예전 규칙을 ui.wh_auto에 적어 둔다(자동으로 되돌릴 때 쓴다).
"""
from __future__ import annotations

import re

import routines

OUT = re.compile(r"remover|출고|출하|dispatch|ship", re.I)


def info(spec: dict, cranes: list[dict], names: dict | None = None) -> dict | None:
    """cranes = [{key(창고 place key), name, devs{그 크레인의 PLC 장치}}] → 창고 분류 지점 하나
    {s, name, text, targets[{label, line, crane(key)|None, out(출고 쪽)}], default, rules(수), uniform(key | "none" | None), reader} · 없으면 None"""
    ui = (routines.with_sort_ui(spec, names).get("ui") or {})
    cfgs = list(ui.get("sorts") or [])
    if not cfgs and ui.get("wh_sort") and len(ui["wh_sort"].get("targets") or []) == 2:
        cfgs = [routines.sort_from_wh(ui["wh_sort"])]
    stk = {}                                                  # 크레인 key → 설계가 부르는 이름(stackers[].name)
    for c in cranes:
        for st in spec.get("stackers") or []:
            if str(st.get("target") or "").upper() in {str(d).upper() for d in c.get("devs") or []}:
                stk[c["key"]] = str(st.get("name") or "")
    best = None
    for s, cfg in enumerate(cfgs):
        if not cfg or len(cfg.get("targets") or []) < 2:
            continue
        tg = []
        for t in cfg["targets"]:
            txt = f"{t.get('label') or ''} {t.get('line') or ''}"
            crane = next((k for k, nm in stk.items() if nm and nm in txt), None)
            tg.append({"label": t.get("label") or t.get("line"), "line": t.get("line"), "crane": crane, "out": crane is None and bool(OUT.search(txt))})
        n = sum(1 for t in tg if t["crane"])
        if n and (best is None or n > best[0]):
            best = (n, s, cfg, tg)
    if not best:
        return None
    _, s, cfg, tg = best
    d = int(cfg.get("default") or 0)
    uniform = None
    if not cfg.get("rules") and 0 <= d < len(tg):
        uniform = tg[d]["crane"] or ("none" if tg[d]["out"] else None)
    out = {"s": s, "name": cfg.get("name") or "창고 분류", "text": routines.sort_text(cfg, names or {}), "targets": tg, "default": d, "rules": len(cfg.get("rules") or []),
           "uniform": uniform, "reader": cfg.get("reader") or "", "cfg": cfg}
    info_colors(out)
    return out


COLORS = {"Blue": (1, 3), "Green": (4, 6), "Metal": (7, 9)}      # 비전 센서의 값: 파랑 1~3 · 초록 4~6 · 금속 7~9 (원료 · 뚜껑 · 베이스 차례 — Factory IO 설명서)


def code_reader(cfg: dict) -> str | None:
    """분류 규칙이 **재료를 알려 주는 값 센서 하나**(비전 — 값 0~9)만 보고 있으면 그 장치, 아니면(RFID 짝/홀 · 비어 있으면 · 여러 조건 …) None"""
    devs = set()
    for r in cfg.get("rules") or []:
        ts = r.get("terms") or []
        if r.get("kind") or len(ts) != 1 or ts[0].get("test") in ("even", "odd", "on", "off"):
            return None
        vals = [ts[0].get("value"), ts[0].get("value2")] if ts[0].get("test") == "range" else [ts[0].get("value")]
        if not all(isinstance(v, (int, float)) and 0 <= v <= 9 for v in vals if v is not None):
            return None
        devs.add(str(ts[0].get("dev") or "").upper())
    return devs.pop() if len(devs) == 1 else None


def _hit(t: dict, v: int) -> bool:
    a, b, test = t.get("value") or 0, t.get("value2") or 0, t.get("test")
    return {"=": v == a, "<>": v != a, "<": v < a, "<=": v <= a, ">": v > a, ">=": v >= a, "range": a <= v <= b}.get(test, False)


def code_targets(cfg: dict) -> list[int]:
    """값 1~9마다 보낼 곳(위 규칙부터 처음 맞는 것, 없으면 기본)"""
    out = []
    for v in range(1, 10):
        to = next((int(r.get("to") or 0) for r in cfg.get("rules") or [] if _hit((r.get("terms") or [{}])[0], v)), int(cfg.get("default") or 0))
        out.append(to)
    return out


def info_colors(inf: dict) -> None:
    """info에 재료 색마다 지금 래더가 보내는 창고를 붙인다(값 센서로 나눌 때) — by_color{Blue|Green|Metal: 창고 key | "none" | None(색 안에서 갈림)}"""
    cfg, tg = inf["cfg"], inf["targets"]
    rd = code_reader(cfg) if cfg.get("rules") else None
    inf["codes"] = rd
    inf["by_color"] = {}
    if not rd:
        return
    ct = code_targets(cfg)
    for c, (lo, hi) in COLORS.items():
        tos = {ct[v - 1] for v in range(lo, hi + 1)}
        to = tos.pop() if len(tos) == 1 else None
        inf["by_color"][c] = None if to is None or not 0 <= to < len(tg) else (tg[to]["crane"] or ("none" if tg[to]["out"] else None))


def plan(spec: dict, inf: dict | None, wants: list) -> dict:
    """wants = [{color: "Blue"|"Green"|"Metal"|None(색 없는 재료 — 팔레트·상자: 고르지 않은 색 모두에), want: 창고 key | "none"}]
    → {kind: "none"(바꿀 것 없음) | "direct"(앱이 바로 — ops · text) | "ai"(AI에게 — why · ask), …}"""
    wants = [w for w in wants or [] if isinstance(w, dict) and w.get("want")]
    if not inf:
        return ({"kind": "none"} if not wants else
                {"kind": "ai", "why": "설계에 창고를 나누는 분류 지점이 없습니다", "ask": "흐름도에서 재료를 적재할 창고를 골랐는데 설계에 창고를 나누는 분류 지점이 없다. 그 창고의 도크로 가는 길과 크레인 줄을 설계에 넣고 돌려서 확인할 것."})
    s, cur, tg = inf["s"], dict(inf["cfg"]), inf["targets"]
    ui = dict(spec.get("ui") or {})
    auto = ui.get("wh_auto") if isinstance(ui.get("wh_auto"), dict) and ui["wh_auto"].get("s") == s else None
    base = {**cur, "rules": auto.get("rules") or [], "default": int(auto.get("default") or 0)} if auto else cur      # 앱이 손대기 전의 기준(사용자·AI가 정한 것)

    def commit(new, text, keep_auto):
        ops = routines.sort_ops(spec, s, new)
        u = dict(ops[-1]["value"])                            # sort_ops의 마지막 op = ui
        if keep_auto:
            u["wh_auto"] = keep_auto
        else:
            u.pop("wh_auto", None)
        ops[-1] = {**ops[-1], "value": u}
        return {"kind": "direct", "ops": ops, "text": text, "s": s}

    same = lambda a, b: (a.get("rules") or []) == (b.get("rules") or []) and int(a.get("default") or 0) == int(b.get("default") or 0)      # noqa: E731
    if not wants:                                             # 고른 것이 없다 = 자동(앱이 손대기 전의 기준으로)
        if auto and not same(cur, base):
            return commit(base, "창고 분류를 예전 기준으로 되돌렸습니다 — " + routines.sort_text(base, {}), None)
        return {"kind": "none"}

    def target_of(w):
        return next((i for i, t in enumerate(tg) if (t["out"] if w == "none" else t["crane"] == w)), None)

    miss = next((w["want"] for w in wants if target_of(w["want"]) is None), None)
    if miss:
        return {"kind": "ai", "why": "설계의 분류 지점에 그 창고로 보내는 줄이 없습니다" if miss != "none" else "설계의 분류 지점에 창고를 거치지 않고 내보내는 줄이 없습니다",
                "ask": f"흐름도에서 {'적재하지 않고 내보내기' if miss == 'none' else '적재할 창고'}를 골랐는데 창고 분류 지점 '{inf['name']}'에 그쪽으로 보내는 줄이 없다. 그 길(턴테이블·컨베이어·도크·크레인)을 설계에 넣고 분류 지점의 보낼 곳으로 더한 뒤 돌려서 확인할 것."}
    keep = auto or {"s": s, "rules": cur.get("rules") or [], "default": int(cur.get("default") or 0)}
    by = {w["color"]: target_of(w["want"]) for w in wants if w.get("color") in COLORS}
    rest = [target_of(w["want"]) for w in wants if w.get("color") not in COLORS]       # 색 없는 재료(팔레트 …)에서 고른 것 = 고르지 않은 색 모두에
    every = set(by.values()) | set(rest)
    rd = code_reader(base)
    if len(every) == 1 and (rest or not rd or len(by) == len(COLORS)):                # 모두 한 곳으로
        to = every.pop()
        new = {**cur, "rules": [], "default": to}
        if same(cur, new):
            return {"kind": "none", "text": f"이미 모두 {tg[to]['label']}(으)로 갑니다"}
        return commit(new, f"창고 분류를 '모두 {tg[to]['label']}(으)로'로 바꿨습니다", keep)
    if not rd:                                                # 재료마다 다른데 재료를 알려 주는 센서가 규칙에 없다(RFID 번호는 팔레트 일련번호)
        labs = ", ".join(t["label"] for t in tg if t["crane"])
        return {"kind": "ai", "why": "재료마다 다른 창고를 골랐는데, 지금 분류 지점은 재료를 알 수 없는 기준(RFID 번호 = 팔레트 일련번호 등)으로 나눕니다",
                "ask": f"흐름도에서 재료마다 적재할 창고를 다르게 골랐다. 지금 설계의 창고 분류 지점 '{inf['name']}'(보낼 곳: {labs})은 '{inf['text']}'로 나누는데 그 기준으로는 팔레트에 실린 재료를 알 수 없다. "
                       "재료를 알아볼 수 있는 신호(팔레트에 싣는 자리·그 앞의 비전 센서 값을 팔레트가 분류 지점에 올 때까지 레지스터에 붙잡아 두기, 또는 어느 셀에서 온 팔레트인지)를 정해 "
                       "그 값으로 분류 규칙(gxw_sort_rules)을 바꾸고, 처음부터 돌려 재료마다 고른 창고로 가는지 확인할 것. 무엇으로 구별했는지 보고에 '임의로 정한 기준:'으로 적을 것."}
    ct = code_targets(base)                                   # 값 1~9마다: 고른 색은 고른 곳, 색 없는 재료에서 고른 것이 있으면 나머지 색은 그곳, 아니면 예전 기준 그대로
    for c, (lo, hi) in COLORS.items():
        to = by.get(c, rest[0] if rest else None)
        if to is not None:
            for v in range(lo, hi + 1):
                ct[v - 1] = to
    default = int(base.get("default") or 0) if not rest else rest[0]
    rules, v = [], 1
    while v <= 9:                                             # 같은 곳으로 가는 이웃 값을 범위 하나로
        e = v
        while e < 9 and ct[e] == ct[v - 1]:
            e += 1
        if ct[v - 1] != default:
            rules.append({"terms": [{"dev": rd, "test": "range", "value": v, "value2": e} if e > v else {"dev": rd, "test": "=", "value": v}], "to": ct[v - 1]})
        v = e + 1
    new = {**cur, "rules": rules, "default": default}
    if same(cur, new) or (code_reader(cur) == rd and code_targets(cur) == ct and int(cur.get("default") or 0) == default):      # 모양만 다르고 같은 나눔이면 래더를 다시 만들지 않는다
        return {"kind": "none", "text": "이미 그렇게 나누고 있습니다 — " + routines.sort_text(new, {})}
    return commit(new, "창고 분류를 바꿨습니다 — " + routines.sort_text(new, {}), keep)
