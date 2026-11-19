"""Factory IO 장면(.factoryio) → 래더 자동 만들기 → (새 프로젝트로 열고) .gxw로 저장.

사용자: ".factoryio 확장자 파일을 열어서 자동으로 pymodbus로 레더 구현하고, gxw로 저장되게".
흐름: `brief`(장면 파일에서 읽은 태그 — 센서·액추에이터의 주소·이름·설비 종류·래더에서 쓸 장치 이름)
  → `generate`(앱의 AI 연결이 명령 목록을 쓴다: prompts.SCENEGEN_SYSTEM, JSON {summary, il, names, notes})
  → `check`(시뮬레이터가 읽는지 + **기본 본 파일로 .gxw에 쓸 수 있는지** — 걸리면 AI에게 한 번 되돌려 묻는다)
  → 화면에서 보고 [프로젝트로 열기](`Api.new_project` — 매핑·이름이 장면대로) → pymodbus 코드는 래더 옆 코드 창(gxw_ladder/pycode.py) → `.gxw`로 저장.
AI가 지어내지 않게: 센서·액추에이터 장치는 장면 파일의 태그에서 온 것만(`brief`의 device), 명령은 `ALLOWED`(시뮬레이터가 돌리고 Q02 표로 .gxw에 써지는 것)만.
AI가 만든 래더가 공장을 한 번에 제대로 돌린다는 보장은 없다 — 돌려 보고 [문제 고치기]로 다듬는 것이 다음 단계.
"""
from __future__ import annotations

import json
from pathlib import Path

import prompts
from gxw_ladder import factoryio
from gxw_ladder.ilcsv import parse_il_text

BASE = Path(__file__).resolve().parent
# 기본 본 파일: 사용자가 GX Works2에서 만들어 준 Q02/Q02H 프로젝트 — 이 본으로 저장한 파일이 GX Works2에서 끝까지 열리는 것을 확인(test11·test12)
DEFAULT_TEMPLATE = BASE / "examples" / "train_Q2_3.gxw"
ALLOWED = ("LD LDI AND ANI OR ORI ANB ORB MPS MRD MPP OUT SET RST PLS PLF LDP LDF ANDP ANDF ORP ORF "
           "MOV INC DEC INCP DECP + - LD= LD<> LD> LD>= LD< LD<= AND= AND<> AND> AND>= AND< AND<= OR= OR<> OR> OR>= OR< OR<= END NOTE").split()
OPTIONAL = ("FACTORY I/O (Pause)", "FACTORY I/O (Reset)")      # 안 써도 되는 것 — '안 쓴 액추에이터'로 세지 않는다
KIND = {"inputs": "센서 (비트 입력)", "outputs": "액추에이터 (비트 출력)", "input_registers": "아날로그 센서 (워드 입력)", "holding_registers": "아날로그 출력 (워드 출력)"}


def brief(scene: dict) -> str:
    """AI에게 줄 장면 설명: 표마다 '장치  주소  태그 이름 · 설비 종류'"""
    out = [f"장면: {scene.get('name')}" + (f" — {scene['description'][:300]}" if scene.get("description") else ""),
           f"드라이버: {scene.get('driver') or '모름'}"]
    for t, label in KIND.items():
        rows = scene["tags"].get(t) or []
        out.append(f"[{label}] {len(rows)}개")
        out += [f"  {x['device']:<6} 주소 {x['addr']:<3} {x['name']}" + (f" · {x['part']}" if x.get("part") else "") for x in rows]
    out += [f"주의: {n}" for n in scene.get("notes") or []]
    return "\n".join(out)


def scene_devices(scene: dict) -> dict:
    """{장치: 태그 이름} — 장면에서 온 장치 전부"""
    return {x["device"]: x["name"] for t in KIND for x in scene["tags"].get(t) or []}


def check(api, il: str, scene: dict, template: Path | None = None, unused: dict | None = None) -> dict:
    """만든 명령 목록 검사 → {errors(고쳐야 하는 것), warnings, steps, gxw_ok, idle(안 쓴 액추에이터), silent(그중 이유도 없는 것), unused(이유)}
    unused = AI가 '일부러 안 쓴다'고 이유를 적은 액추에이터 {장치: 이유}"""
    from gxw_ladder.gxwwrite import plan, template_cpu
    from gxw_ladder.plc import parse_operand
    errors, warnings = [], []
    try:
        ins = parse_il_text(il or "")
    except Exception as e:  # noqa: BLE001
        return {"errors": [f"명령 목록을 읽지 못했습니다: {e}"], "warnings": [], "steps": 0, "gxw_ok": False, "idle": [], "silent": [], "unused": {}}
    if not ins:
        return {"errors": ["명령이 하나도 없습니다"], "warnings": [], "steps": 0, "gxw_ok": False, "idle": [], "silent": [], "unused": {}}
    bad_ops = sorted({i.op for i in ins if i.op not in ALLOWED and not (i.op[:1] in "PI" and i.op[1:].isdigit())})
    if bad_ops:
        errors.append("쓰면 안 되는 명령: " + ", ".join(bad_ops))
    chk = api.check_il(il)
    errors += [e for e in chk["errors"] if "END가 없습니다" not in e]
    errors += [f"시뮬레이터가 못 돌리는 명령 — {u}" for u in chk["unsupported"]]
    known = scene_devices(scene)
    used_io = set()
    for i in ins:
        for o in i.operands:
            t = o.text.upper()
            if t[:1] in "XY" and t[1:2].isalnum():
                used_io.add(t)
                if t not in known:
                    errors.append(f"{t}는 이 장면에 없는 입출력 장치입니다 (장면의 장치만 쓸 것)")
            try:
                parse_operand(t)
            except Exception:  # noqa: BLE001 — check_il이 이미 적었다
                pass
    outs = [x["device"] for x in scene["tags"].get("outputs") or [] if x["name"] not in OPTIONAL]
    idle = [d for d in outs if d not in used_io]             # 래더가 한 번도 안 쓰는 액추에이터 (주소 순)
    reasons = {d: r for d, r in (unused or {}).items() if d in idle and str(r).strip()}
    silent = [d for d in idle if d not in reasons]           # 이유도 없이 빠진 것
    if silent:
        warnings.append(f"래더가 쓰지 않는 액추에이터 {len(silent)}개 — 이 설비들은 움직이지 않습니다: " + ", ".join(f"{d}({known[d]})" for d in silent))
    tmpl = Path(template or DEFAULT_TEMPLATE)
    gxw_ok = False
    if tmpl.exists():
        full = ins if ins[-1].op == "END" else ins + parse_il_text("END")
        p = plan(full, template_cpu(tmpl), tmpl)
        gxw_ok = p["ok"]
        errors += [f".gxw로 쓸 수 없음 — {e}" for e in p["errors"][:8]]
    else:
        warnings.append("기본 본 파일(examples/train_Q2_3.gxw)이 없어 .gxw 저장 가능 여부를 확인하지 못했습니다")
    return {"errors": list(dict.fromkeys(errors))[:30], "warnings": warnings, "steps": chk["steps"], "gxw_ok": gxw_ok,
            "idle": idle, "silent": silent, "unused": {d: f"{known[d]} — {str(r)[:200]}" for d, r in reasons.items()}}


def clean(out) -> dict:
    get = out.get if isinstance(out, dict) else (lambda k, d=None: d)
    il = get("il") or ""
    if isinstance(il, list):
        il = "\n".join(str(x) for x in il)
    il = "\n".join(line.strip() for line in str(il).replace("\r", "").split("\n") if line.strip())
    if il and not il.rstrip().upper().endswith("END"):
        il += "\nEND"
    names = {str(k).upper(): str(v)[:40] for k, v in (get("names") or {}).items()} if isinstance(get("names"), dict) else {}
    notes = [str(n)[:300] for n in (get("notes") or [])][:10] if isinstance(get("notes"), list) else []
    unused = {str(k).upper(): str(v)[:300] for k, v in (get("unused") or {}).items()} if isinstance(get("unused"), dict) else {}
    return {"summary": str(get("summary") or "")[:1500], "il": il, "names": names, "notes": notes, "unused": unused}


def load_scene(scene_path: str) -> dict:
    try:
        scene = factoryio.read_scene(scene_path)
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"장면 파일을 읽지 못했습니다 ({type(e).__name__}: {e})") from None
    if not any(scene["tags"].get(t) for t in KIND):
        raise ValueError("이 장면의 Modbus TCP Server 드라이버에 태그가 하나도 이어져 있지 않습니다 — Factory IO의 DRIVERS 화면에서 센서·액추에이터를 주소에 끌어 놓고 저장하세요")
    return scene


def from_spec(api, scene_path: str, spec) -> dict:
    """공정 설계 → 규칙으로 만든 래더(AI 없이, flowgen.build_il). 설계가 틀리면 ValueError(사용자에게 보일 글)."""
    import flowgen
    scene = load_scene(scene_path)
    norm = flowgen.normalize(spec, scene)
    r = flowgen.build_il(norm, scene)
    plan = {"summary": r["summary"], "il": r["il"], "names": r["names"], "notes": [], "unused": {}, "by": "rule", "spec": norm}
    plan["check"] = check(api, plan["il"], scene)
    plan["scene"] = {**factoryio.scene_summary(scene), "tags": scene["tags"]}
    plan["template"] = str(DEFAULT_TEMPLATE) if DEFAULT_TEMPLATE.exists() else ""
    return plan


def generate(api, llm, scene_path: str, goal: str = "", spec=None) -> dict:
    """장면 파일 → {summary, il, names, notes, check, scene(요약), template}. 장면을 못 읽으면 ValueError.
    spec(공정 설계)이 있으면 그 글을 [사용자가 바라는 공정]으로 주고, 설계에 적힌 설비는 래더가 꼭 쓰게 한다."""
    scene = load_scene(scene_path)
    norm = None
    if spec:
        import flowgen
        norm = flowgen.normalize(spec, scene)
        goal = ("아래 설계를 그대로 구현할 것 — 단계 번호 레지스터 하나(D200)로 도는 순서 회로로, 단계마다 적힌 설비만 그 단계에서 켜고, 적힌 조건으로 다음 단계로 넘어간다. "
                "한 스캔에 한 단계만 넘어가게 할 것.\n" + flowgen.spec_text(norm, scene))
    lv = api._settings.get().get("level")
    user = prompts.scenegen_user(brief(scene), goal, ALLOWED)
    raw = llm.chat_json(prompts.SCENEGEN_SYSTEM, user, max_tokens=8000, temperature=0.2, timeout=300)
    plan = clean(raw)
    plan["check"] = check(api, plan["il"], scene, unused=plan["unused"])
    c = plan["check"]
    if c["errors"] or c["silent"]:                           # 한 번 되돌려 묻는다 — 검사에 걸린 것과, 이유 없이 빠진 액추에이터
        known = scene_devices(scene)
        parts = []
        if c["errors"]:
            parts.append("Your ladder does not pass the check:\n" + "\n".join(c["errors"][:12]))
        if c["silent"]:
            parts.append("These actuators are never driven by your ladder, so those machines will not move:\n"
                         + "\n".join(f"  {d}  {known[d]}" for d in c["silent"])
                         + "\nFor EACH of them: either add the rungs that drive it (decide when from the tag names, part kinds and the user's goal), "
                           "or put it in \"unused\" with a concrete reason. Do not leave any of them out silently.")
        again = "\n\n".join(parts) + "\n\nReturn the corrected JSON in the same format (the whole program again)."
        hist = [{"role": "user", "content": user}, {"role": "assistant", "content": json.dumps(raw, ensure_ascii=False)}]
        plan2 = clean(llm.chat_json(prompts.SCENEGEN_SYSTEM, again, max_tokens=8000, temperature=0.1, timeout=300, history=hist))
        plan2["check"] = check(api, plan2["il"], scene, unused=plan2["unused"])
        c2 = plan2["check"]
        if plan2["il"] and (len(c2["errors"]), len(c2["silent"])) < (len(c["errors"]), len(c["silent"])):
            plan2["asked_again"] = True
            plan = plan2
    plan["scene"] = {**factoryio.scene_summary(scene), "tags": scene["tags"]}
    plan["template"] = str(DEFAULT_TEMPLATE) if DEFAULT_TEMPLATE.exists() else ""
    plan["level"], plan["by"], plan["spec"] = lv, "ai", norm
    return plan
