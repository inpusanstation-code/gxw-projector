"""장면만 바꿀 때 — 태그의 주소가 달라진 것을 **설비(태그의 고유 Key)로 따라가** 설계·래더·매핑의 장치를 옮겨 적는다.

사용자: "주소 밀린 장면도 다룰 수 있게 만들면, 일부러 주소를 변경한 경우는 어떻게 되는 거임?" → "그렇게 만들어"
(주소가 달라진 태그가 있을 때만 한 번 묻는다: 설비를 따라가기(기본) | 주소 그대로 두기).

이 앱은 장치 이름을 주소에서 만든다(센서 n → X(16진 n) · 액추에이터 n → Y(20+n) …). 다른 곳에서 설비를 빼거나 주소를 고친 장면에서는
같은 설비의 주소가 달라져, 예전 장치 이름이 **다른 설비**를 가리킨다. 장면 파일의 태그마다 변하지 않는 Key가 있으므로:
  moves(old, new, mapping)  = 같은 Key인데 주소가 달라진 태그 [{key, name, table, old_addr, new_addr, old_dev, new_dev}] · 없어진 태그 gone[{dev, name}]
  rename_map(mv, gone)      = 장치 옮겨 적기 표(동시에 — 서로 자리를 바꾼 것도) · 없어진 태그의 장치는 '없는 이름'으로(뒤에 flowauto.prune_missing이 걷어 낸다)
  rename_obj / rename_il    = 설계(JSON) · 명령 목록 글에 그 표를 입힌다
  rename_mapping            = 매핑 표(장치 → 주소 · 이름)를 새 주소로
"""
from __future__ import annotations

import re

TABLES = ("inputs", "outputs", "input_registers", "holding_registers")
_DEV = re.compile(r"^(?:[XY][0-9A-F]+|D\d+)$")


def _by_key(scene: dict) -> dict:
    out = {}
    for t in TABLES:
        for x in (scene.get("tags") or {}).get(t) or []:
            k = x.get("key")
            if k and x.get("addr") is not None:
                out[(t, str(k))] = x
    return out


def moves(old: dict, new: dict, mapping: dict | None = None) -> dict:
    """→ {moved[…], gone[{dev, name, table, addr}], same(그대로인 수)} — old_dev는 이 프로젝트의 매핑이 그 주소에 준 장치(없으면 장면의 기본 이름), new_dev는 새 주소의 기본 이름"""
    inv = {t: {int(a): str(d).upper() for d, a in ((mapping or {}).get(t) or {}).items()} for t in TABLES}
    A, B = _by_key(old), _by_key(new)
    moved, gone, same = [], [], 0
    for (t, k), x in A.items():
        od = inv[t].get(int(x["addr"])) or str(x.get("device") or "").upper()
        y = B.get((t, k))
        if y is None:
            gone.append({"dev": od, "name": str(x.get("name") or ""), "table": t, "addr": int(x["addr"])})
        elif int(y["addr"]) != int(x["addr"]):
            moved.append({"key": k, "name": str(y.get("name") or x.get("name") or ""), "table": t, "old_addr": int(x["addr"]), "new_addr": int(y["addr"]),
                          "old_dev": od, "new_dev": str(y.get("device") or "").upper()})
        else:
            same += 1
    return {"moved": moved, "gone": gone, "same": same}


def rename_map(mv: dict, mapping: dict | None = None) -> tuple[dict, list[str]]:
    """장치 옮겨 적기 표 {예전 장치: 새 장치} + 알림. 새 이름을 이미 다른(안 옮겨지는) 장치가 쓰고 있으면 그 태그는 이름을 그대로 두고 주소만 바꾼다.
    없어진 태그의 장치는 그 이름을 새 주인이 쓰게 될 때만 '없는 이름'(…FFFn)으로 비켜 둔다."""
    ren, notes = {}, []
    leaving = {m["old_dev"] for m in mv["moved"]} | {g["dev"] for g in mv["gone"]}
    used = {str(d).upper() for t in TABLES for d in ((mapping or {}).get(t) or {})}
    for m in mv["moved"]:
        if not m["old_dev"] or not m["new_dev"] or m["old_dev"] == m["new_dev"]:
            continue
        if m["new_dev"] in used and m["new_dev"] not in leaving:
            notes.append(f"{m['name']}: 새 이름 {m['new_dev']}을(를) 다른 장치가 쓰고 있어 {m['old_dev']} 그대로 두고 주소만 바꿨습니다")
            continue
        ren[m["old_dev"]] = m["new_dev"]
    taken = set(ren.values())
    n = 0
    for g in mv["gone"]:
        if g["dev"] in taken and g["dev"] not in ren:           # 없어진 설비의 이름을 다른 설비가 물려받는다 → 예전 것은 비켜 둔다
            ren[g["dev"]] = f"{g['dev'][0]}FFF{n:X}" if g["dev"][0] in "XY" else f"D9{900 + n}"
            n += 1
    return ren, notes


def _one(s: str, ren: dict) -> str:
    """글 하나가 장치(또는 비트 지정 D16.0)면 옮겨 적는다"""
    u = s.upper()
    if u in ren:
        return ren[u]
    if "." in u:
        b, r = u.split(".", 1)
        if b in ren and _DEV.match(b):
            return ren[b] + "." + r
    return s


def rename_obj(o, ren: dict):
    """설계(dict·list·글)를 훑어 장치 이름인 글을 한꺼번에 옮겨 적는다(서로 자리를 바꾼 것도 안전 — 한 번에 본다). 사전의 열쇠가 장치여도 같이."""
    if not ren:
        return o
    if isinstance(o, dict):
        return {(_one(k, ren) if isinstance(k, str) and _DEV.match(k.upper().split(".")[0]) else k): rename_obj(v, ren) for k, v in o.items()}
    if isinstance(o, list):
        return [rename_obj(v, ren) for v in o]
    if isinstance(o, str) and _DEV.match(o.upper().split(".")[0]):
        return _one(o, ren)
    return o


_TOK = re.compile(r"(?<![0-9A-Za-z_])((?:K\d+)?)((?:[XY][0-9A-F]+)|(?:D\d+))(?=$|[.Z\s,])")


def rename_il(text: str, ren: dict) -> str:
    """명령 목록 글의 피연산자에서 장치를 옮겨 적는다 — 줄의 첫 낱말(명령)과 설명문(NOTE …)은 건드리지 않는다. K4Y30 · D16.0 · D100Z1 모양도."""
    if not ren:
        return text
    out = []
    for line in str(text or "").splitlines():
        s = line.strip()
        if not s or s.upper().startswith("NOTE") or s.startswith(";") or s.startswith("#"):
            out.append(line)
            continue
        head, sep, rest = s.partition(" ")
        if not sep:
            out.append(line)
            continue
        rest = _TOK.sub(lambda m: m.group(1) + ren.get(m.group(2).upper(), m.group(2)), rest)
        out.append(head + " " + rest)
    return "\n".join(out) + ("\n" if str(text or "").endswith("\n") else "")


def rename_mapping(mapping: dict, mv: dict, ren: dict) -> dict:
    """매핑(장치 → 주소 · names)을 새 주소로: 옮겨진 태그의 장치는 새 이름·새 주소, 이름을 못 바꾼 것은 주소만. 없어진 태그의 칸은 뺀다."""
    m = {k: (dict(v) if isinstance(v, dict) else v) for k, v in mapping.items()}
    names = dict(m.get("names") or {})
    gone = {(g["table"], g["addr"]) for g in mv["gone"]}
    to = {(x["table"], x["old_addr"]): x for x in mv["moved"]}
    for t in TABLES:
        cur, new = dict(m.get(t) or {}), {}
        for d, a in cur.items():
            du = str(d).upper()
            if (t, int(a)) in gone:
                continue
            x = to.get((t, int(a)))
            if x:
                nd = ren.get(du, d)
                new[nd] = x["new_addr"]
            else:
                new[d] = a
        m[t] = new
    gone_dev = {g["dev"] for g in mv["gone"]}
    if names:                                                     # 이름표는 한꺼번에 옮긴다(서로 자리를 바꾼 것도 섞이지 않게) · 없어진 설비의 이름표는 뺀다
        m["names"] = {ren.get(str(k).upper(), k): v for k, v in names.items() if str(k).upper() not in gone_dev or str(k).upper() in ren}
    return m


def text(mv: dict, limit: int = 14) -> str:
    ko = {"inputs": "센서", "outputs": "액추에이터", "input_registers": "아날로그 센서", "holding_registers": "아날로그 출력"}
    rows = [f"· {x['name'] or x['old_dev']}  ({ko[x['table']]} {x['old_addr']} → {x['new_addr']})" for x in mv["moved"][:limit]]
    return "\n".join(rows) + (f"\n… 모두 {len(mv['moved'])}개" if len(mv["moved"]) > limit else "")
