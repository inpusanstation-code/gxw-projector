"""검증된 판 — 실제로 끝까지 돈 줄은 그 모양을 적어 두고, 고치기 전에 "잘 돌던 것을 건드리는가"를 판단하게 한다.

사용자: "기존의 잘되는 레더를 굳이 건드리지말고 한 라인이 고장났을때만 작동하는 레더를 추가로 붙이는게 낫지 않나? 지금 예전에 되던것도 안되게 꼬아버린거 같은데" ·
"기존에 잘되던걸 굳이 고치는게 나을지, 특수상황에 대한 별도의 레더를 추가하는게 나을지 적절하게 판단할수 있게, 필요하면 AI도구를 추가해서, 앱에 이식해".
(앱 AI가 고장 우회 줄을 넣으며 잘 돌던 분류기 구동·늘 켜기·꺾기 단계를 바꿔 두 Lid 줄이 죽었다 — 무엇이 '되던 것'인지 앱이 몰라 막지도 되돌리지도 못했다.)

  units(spec)                = 본 흐름 + 병렬 줄 [(이름, 줄 번호, 단계 수, 그 줄의 설계)]
  Watch.feed(spec, {이름: 지금 단계}) = 줄이 마지막 단계에서 0단계로 돌아오면 한 바퀴. 같은 모양으로 NEED(2)바퀴 → 그 줄의 '검증된 판'.
                               같은 맨 위 설정(늘 켜기·규칙 …) 아래에서 줄 TOP_NEED(3)개가 한 바퀴씩 돌면 맨 위 설정도 검증된 판('@top').
  diff(spec, proven)         = 지금 설계가 검증된 판과 어디가 다른가(줄마다 same|changed|unproven · 맨 위에서 빠진 것·더한 것)
  touched(cur, new, proven)  = 이 고침이 '검증된 판 그대로인 것'을 바꾸는가 → 글 목록(비어 있으면 덧붙이기만 한 고침)
  restore_ops(spec, proven, names) = 그 부분만 검증된 판으로 되돌리는 ops
"""
from __future__ import annotations

import hashlib
import json
import time

NEED, TOP_NEED = 2, 3
TOP_LISTS = ("cont_outs", "always_on", "start_outs", "idle_outs")
MAIN = "본 흐름"
LINE_KEYS = ("start", "start_when", "end", "repeat", "start_outs", "idle_outs", "steps")


def _j(o) -> str:
    return json.dumps(o, ensure_ascii=False, sort_keys=True)


def sig(o) -> str:
    return hashlib.md5(_j(o).encode("utf-8")).hexdigest()[:12]


def _line(l: dict) -> dict:
    return {k: l.get(k) for k in LINE_KEYS if l.get(k) not in (None, [], "")} | {"name": l.get("name") or ""}


def units(spec: dict) -> list[tuple[str, int, int, dict]]:
    out = [(MAIN, 0, len(spec.get("steps") or []), _line({**{k: spec.get(k) for k in ("start", "end", "repeat", "steps")}, "name": MAIN}))]
    for q, l in enumerate(spec.get("lines") or [], 1):
        out.append((l.get("name") or f"줄 {q}", q, len(l.get("steps") or []), _line(l)))
    return out


def top_of(spec: dict) -> dict:
    return {k: list(spec.get(k) or []) for k in TOP_LISTS} | {"rules": list(spec.get("rules") or [])}


def load(path) -> dict:
    try:
        d = json.loads(open(path, encoding="utf-8").read())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(path, data: dict):
    import os
    os.makedirs(os.path.dirname(str(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False))


class Watch:
    """줄마다 지금 단계를 먹여 주면(feed) 끝까지 돈 바퀴를 세어 검증된 판을 만든다. 파일 읽기·쓰기는 밖에서(바뀌면 True를 돌려준다)."""

    def __init__(self, proven: dict | None = None):
        self.proven = proven if isinstance(proven, dict) else {}
        self.st: dict[str, dict] = {}
        self.top_sig, self.top_ok = None, set()

    def feed(self, spec: dict, ks: dict, now: float | None = None) -> bool:
        now, changed = (time.time() if now is None else now), False
        ts = sig(top_of(spec))
        if ts != self.top_sig:
            self.top_sig, self.top_ok = ts, set()
        for name, _q, n, obj in units(spec):
            k = ks.get(name)
            if k is None or n < 1:
                continue
            s = sig(obj)
            st = self.st.get(name)
            if not st or st["sig"] != s:
                st = self.st[name] = {"sig": s, "k": k, "cyc": 0}
                continue
            last = obj["steps"][-2] if n >= 2 else {}
            if k == 0 and (st["k"] == n or (n >= 2 and st["k"] == n - 1 and not last.get("limit") and not obj["steps"][-1].get("limit")
                                             and (obj["steps"][-1].get("until") or {}).get("type") == "time")):
                st["cyc"] += 1                               # 마지막 단계(또는 짧아서 못 본 마지막 시간 단계)에서 0으로 = 한 바퀴를 끝까지
                self.top_ok.add(name)
                if st["cyc"] >= NEED and (self.proven.get(name) or {}).get("sig") != s:
                    self.proven[name] = {"sig": s, "line": obj, "at": now}
                    changed = True
                if len(self.top_ok) >= TOP_NEED and (self.proven.get("@top") or {}).get("sig") != ts:
                    self.proven["@top"] = {"sig": ts, "top": top_of(spec), "at": now}
                    changed = True
            st["k"] = k
        return changed


def _line_diff(a: dict, b: dict) -> dict:
    keys = [k for k in LINE_KEYS if k != "steps" and _j(a.get(k)) != _j(b.get(k))]
    sa, sb = a.get("steps") or [], b.get("steps") or []
    steps = [i + 1 for i, (x, y) in enumerate(zip(sa, sb)) if _j(x) != _j(y)]
    return {"keys": keys, "steps": steps, "n": [len(sa), len(sb)]}


def diff(spec: dict, proven: dict) -> dict:
    """지금 설계 vs 검증된 판 → {lines[{name, state, …}], top{빠진 것·더한 것}, changed(달라진 수)}"""
    rows, n = [], 0
    for name, q, _n, obj in units(spec):
        p = proven.get(name)
        if not p:
            rows.append({"name": name, "line": q, "state": "unproven"})
        elif p["sig"] == sig(obj):
            rows.append({"name": name, "line": q, "state": "same", "proven_at": p.get("at")})
        else:
            n += 1
            rows.append({"name": name, "line": q, "state": "changed", "proven_at": p.get("at"), **_line_diff(p["line"], obj)})
    gone = [k for k in proven if k != "@top" and k not in {u[0] for u in units(spec)}]
    top = {}
    pt = (proven.get("@top") or {}).get("top")
    if pt:
        ct = top_of(spec)
        for k in TOP_LISTS:
            rm, ad = [d for d in pt[k] if d not in ct[k]], [d for d in ct[k] if d not in pt[k]]
            if rm or ad:
                top[k] = {"removed": rm, "added": ad}
        pr, cr = [_j(r) for r in pt["rules"]], [_j(r) for r in ct["rules"]]
        rm, ad = [json.loads(r) for r in pr if r not in cr], [json.loads(r) for r in cr if r not in pr]
        if rm or ad:
            top["rules"] = {"removed": rm[:12], "added": ad[:12], "n": [len(rm), len(ad)]}
    return {"lines": rows, "top": top, "top_proven_at": (proven.get("@top") or {}).get("at"), "changed": n + len(top), "removed_lines": gone}


def touched(cur: dict, new: dict, proven: dict) -> list[str]:
    """이 고침(cur → new)이 '지금 검증된 판 그대로인 것'을 바꾸면 그 목록(글). 새 줄 덧붙이기·새 규칙·늘 켜기에 더하기는 세지 않는다."""
    out = []
    cu, nu = {u[0]: u[3] for u in units(cur)}, {u[0]: u[3] for u in units(new)}
    for name, obj in cu.items():
        p = proven.get(name)
        if not p or p["sig"] != sig(obj):
            continue
        if name not in nu:
            out.append(f"줄 '{name}'을(를) 지움")
        elif sig(nu[name]) != p["sig"]:
            d = _line_diff(obj, nu[name])
            what = ([f"{'·'.join(d['keys'])}"] if d["keys"] else []) + ([f"단계 {', '.join(map(str, d['steps'][:6]))}"] if d["steps"] else []) \
                + ([f"단계 수 {d['n'][0]} → {d['n'][1]}"] if d["n"][0] != d["n"][1] else [])
            out.append(f"줄 '{name}' — {' · '.join(what) or '바뀜'}")
    pt = (proven.get("@top") or {}).get("top")
    if pt:
        ct, nt = top_of(cur), top_of(new)
        for k in TOP_LISTS:
            rm = [d for d in pt[k] if d in ct[k] and d not in nt[k]]
            if rm:
                out.append(f"{k}에서 뺌: {', '.join(rm[:8])}")
        cr, nr = [_j(r) for r in ct["rules"]], [_j(r) for r in nt["rules"]]
        rm = [json.loads(r) for r in (_j(x) for x in pt["rules"]) if r in cr and r not in nr]
        if rm:
            out.append("규칙을 바꾸거나 뺌: " + " / ".join(",".join(r.get("outs") or []) for r in rm[:6]))
    return out


def restore_ops(spec: dict, proven: dict, names: list[str]) -> tuple[list[dict], list[str]]:
    """names(줄 이름 · 'cont_outs'·'always_on'·'start_outs'·'idle_outs'·'rules' · 'all') → 그 부분만 검증된 판으로 되돌리는 ops + 한 일"""
    ops, did = [], []
    d = diff(spec, proven)
    want = set(names or [])
    if "all" in want:
        want |= {r["name"] for r in d["lines"] if r["state"] == "changed"} | set(d["top"])
    idx = {u[0]: u[1] for u in units(spec)}
    for name in want:
        p = proven.get(name)
        if name in idx and p and name != "@top":
            line = {k: v for k, v in p["line"].items()}
            if idx[name] == 0:
                for k in ("start", "end", "repeat", "steps"):
                    if k in line:
                        ops.append({"op": "set", "path": k, "value": line[k]})
            else:
                cur = (spec.get("lines") or [])[idx[name] - 1]
                ops.append({"op": "set", "path": f"lines.{idx[name] - 1}", "value": {**{k: v for k, v in cur.items() if k not in LINE_KEYS}, **line}})
            did.append(f"줄 '{name}'")
    pt = (proven.get("@top") or {}).get("top")
    if pt:
        for k in TOP_LISTS:
            if k in want and k in d["top"] and d["top"][k]["removed"]:
                ops.append({"op": "set", "path": k, "value": list(spec.get(k) or []) + d["top"][k]["removed"]})
                did.append(f"{k}에 다시 넣음: {', '.join(d['top'][k]['removed'])}")
        if "rules" in want and "rules" in d["top"]:
            back = [json.loads(r) for r in (_j(x) for x in pt["rules"]) if r not in [_j(c) for c in spec.get("rules") or []]]
            outs = {_j(sorted(r.get("outs") or [])) for r in back}
            prj = {_j(x) for x in pt["rules"]}
            keep = [r for r in spec.get("rules") or [] if _j(r) in prj or _j(sorted(r.get("outs") or [])) not in outs]      # 같은 출력의 바뀐 규칙은 예전 것으로 바꿔 끼운다
            ops.append({"op": "set", "path": "rules", "value": keep + back})
            did.append(f"규칙 {len(back)}개를 예전 것으로")
    return ops, did


ADVICE = ("판단: ① **특수 상황**(설비 고장 · 비상 · 수동 · 새 기능)을 넣는 것이면 잘 돌던 것은 그대로 두고 **그 상황에서만 시작하는 새 줄을 덧붙인다**(start_when에 그 신호). "
          "기존 줄에 꼭 넣어야 하는 것은 '그 신호가 꺼져 있으면 예전과 똑같은' 조건 하나뿐. ② 그 줄 **자체가 지금 문제의 원인**(거기서 멈춘다 · 순서가 틀렸다 · 사용자가 그 줄을 바꾸라고 했다)이면 고친다 — "
          "touch_proven: true와 note에 까닭을 적어 다시 부르고, 고친 뒤 그 줄이 예전처럼 끝까지 도는지 먼저 확인한다(안 되면 gxw_proven {restore}로 되돌린다).")
