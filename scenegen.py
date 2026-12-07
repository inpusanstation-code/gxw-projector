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
    # 같은 출력에 OUT을 여러 번 쓰면 스캔마다 마지막 것만 남는다(이중 코일) — AI가 단계마다 OUT을 따로 써서 앞 단계에서 켠 것이 꺼지는 일이 있었다
    # (사용자의 Twin-Cell: `LD= D200 K1 / OUT Y20` … `LD= D200 K2 / OUT Y20` → 1단계에서 Y20이 안 켜진다). 타이머·카운터의 OUT은 세지 않는다.
    seen_out: dict[str, int] = {}
    for i in ins:
        if i.op == "OUT" and i.operands and i.operands[0].text[:1].upper() in "YMLBF":
            d = i.operands[0].text.upper()
            seen_out[d] = seen_out.get(d, 0) + 1
    dup = [d for d, n in seen_out.items() if n > 1]
    if dup:
        errors.append(f"같은 출력에 OUT을 여러 번 썼습니다 — 스캔마다 마지막 OUT만 남아 앞에서 켠 것이 꺼집니다. 장치마다 OUT은 하나로 하고 조건을 OR로 묶을 것: "
                      + ", ".join(f"{d}({seen_out[d]}번)" for d in dup[:14]) + (f" 외 {len(dup) - 14}개" if len(dup) > 14 else ""))
    import humanize                                          # 사람이 안 쓸 큰 번호(D13305 …) — AI에게 되물어 구역의 번호대로
    tags = {x.get("device") for t in scene["tags"].values() for x in t}
    odd = sorted({t for i in ins for o in i.operands if humanize.odd(t := o.text.upper()) and t not in tags})
    if odd and not any("단계 복사" in str(i) for i in ins):   # 규칙으로 만든 래더(flowgen)는 줄마다 정해진 자리를 쓴다 — AI가 쓴 것만
        errors.append("사람이 쓰지 않는 큰 번호를 썼습니다 — 구역마다 100 단위의 작은 번호(M300 · T300 · D300대)로: " + ", ".join(odd[:10]))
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


def enforce(api, scene_path: str, scene: dict | None, spec):
    """설계를 래더로 만들거나 저장하기 전에 앱이 늘 지키는 것(사용자: "진짜 컨베이어 무지성으로 멈추는 건 알아서 수정하게 못 하냐?"):
    flowrules.continuous_ops(연속 투입 · 흐르기만 하는 벨트는 늘 · 흐름의 벨트는 서야 할 센서까지 늘) + turntable_guard(가운데에서 멈춘 뒤에만 돌림).
    AI가 고치든 사용자가 고치든 설계 고치기가 고치든 — 래더를 만드는 길은 모두 여기를 지나므로 빠질 수 없다. 설정 `enforce_flow`(기본 켬)로 끈다. 실패하면 설계 그대로."""
    if not isinstance(spec, dict):
        return spec
    try:
        if api is not None and getattr(api, "_settings", None) and api._settings.get().get("enforce_flow") is False:
            return spec
        import flowauto
        import flowrules
        lay = factoryio.read_layout(scene_path, scene or load_scene(scene_path))
        ops, _ = flowrules.continuous_ops(spec, lay)
        new = flowauto.apply_ops(spec, ops) if ops else spec
        ts = float((api._settings.get().get("fio_speed", 4) if api is not None and getattr(api, "_settings", None) else 4) or 4)
        new, _ = flowrules.turntable_guard(new, lay, ts)      # 턴테이블: 정중앙까지 올리고 → 멈춘 뒤에만 돌린다
        new, _ = flowrules.crane_hold(new, lay)               # 크레인 목표 값은 0으로 떨어지지 않게(0이면 Lift가 안 먹는다)
        try:                                                  # 흐름도(배치도에서 정한 재료 흐름)에 걸친 컨베이어·분류기 구동도 이유 없이 서지 않게 — matflow
            import matflow
            from pathlib import Path as _P
            cfg = matflow.load_cfg(_P(__file__).resolve().parent / "data", scene_path)
            if cfg.get("item_routes") or cfg.get("routes") or cfg.get("custom") or cfg.get("links"):
                ids = matflow.flow_parts(lay, factoryio.read_settings(scene_path), cfg)
                ops2, _ = matflow.keep_running_ops(new, lay, ids)
                if ops2:
                    new = flowauto.apply_ops(new, ops2)
        except Exception:  # noqa: BLE001
            pass
        # ui.step_only = '단계에서만 켜는 출력' — 앱이 늘 켬(cont_outs)·벨트 규칙을 스스로 더하지 않는다. 고장 때만 쓰는 우회·연결 컨베이어처럼 평소엔 서 있어야 하는 것
        # (앱 AI가 연결 컨베이어의 '늘 켜기'를 빼도 앱이 말없이 되살려 한 요청을 통째로 날렸다 — 마주 오는 줄의 원료를 반대로 밀어냈다).
        pin = {str(d).upper() for d in ((spec.get("ui") or {}).get("step_only") or [])}
        if pin and (new is not spec or any(str(d).upper() in pin for d in spec.get("cont_outs") or [])):
            new = dict(new)
            # 단계에서만 켜는 출력은 '늘 돌리기'에 이미 들어 있어도 뺀다 — 흐름도 맞추기(mat_keep_running)가 연결 컨베이어의 정방향을 다시 넣어
            # 고장 때 역방향과 같이 켜져 벨트가 섰다(2026-11-27, 사용자: "belt conveyer4m가 멈춰서")
            new["cont_outs"] = [d for d in new.get("cont_outs") or [] if str(d).upper() not in pin]
            old_rules = [json.dumps(r, sort_keys=True, ensure_ascii=False) for r in spec.get("rules") or []]
            new["rules"] = [r for r in new.get("rules") or [] if json.dumps(r, sort_keys=True, ensure_ascii=False) in old_rules
                            or not ({str(o).upper() for o in r.get("outs") or []} & pin)]
        return new
    except Exception:  # noqa: BLE001 — 지키기를 못 해도 래더는 만든다
        return spec


def enforce_diff(before: dict, after: dict) -> dict:
    """enforce가 설계에 스스로 더한 것(AI·사용자에게 보여 줄 것) — 늘 돌리는 출력 · 규칙 · 끼워 넣은 단계. 없으면 {}"""
    out = {}
    try:
        b = {str(d).upper() for d in before.get("cont_outs") or []}
        add = [d for d in after.get("cont_outs") or [] if str(d).upper() not in b]
        if add:
            out["cont_outs_added"] = add
        old = [json.dumps(r, sort_keys=True, ensure_ascii=False) for r in before.get("rules") or []]
        rs = [r for r in after.get("rules") or [] if json.dumps(r, sort_keys=True, ensure_ascii=False) not in old]
        if rs:
            out["rules_added"] = [{"outs": r.get("outs"), "when": r.get("when")} for r in rs[:8]]
        ln = []
        if len(after.get("steps") or []) != len(before.get("steps") or []):
            ln.append({"line": "본 흐름", "steps": [len(before.get("steps") or []), len(after.get("steps") or [])]})
        for q, (x, y) in enumerate(zip(before.get("lines") or [], after.get("lines") or [])):
            if len(x.get("steps") or []) != len(y.get("steps") or []):
                ln.append({"line": y.get("name") or f"lines.{q}", "steps": [len(x.get("steps") or []), len(y.get("steps") or [])]})
        if ln:
            out["steps_inserted"] = ln
        if out:
            out["why"] = ("앱이 래더를 만들 때 늘 지키는 것(흐름의 벨트는 이유 없이 서지 않게 · 턴테이블은 가운데에서 멈춘 뒤 돌림)으로 스스로 더한 것이다. "
                          "평소엔 서 있어야 하는 출력(고장 때만 쓰는 우회·연결 컨베이어 등)이 여기 들어갔으면 설계의 ui.step_only(출력 목록)에 넣을 것 — 그러면 앱이 그 출력을 늘 켬·벨트 규칙에 더하지 않는다.")
    except Exception:  # noqa: BLE001
        return {}
    return out


def from_spec(api, scene_path: str, spec) -> dict:
    """공정 설계 → 규칙으로 만든 래더(AI 없이, flowgen.build_il). 설계가 틀리면 ValueError(사용자에게 보일 글)."""
    import flowgen
    scene = load_scene(scene_path)
    spec = enforce(api, scene_path, scene, spec)             # 누가 고쳤든 래더를 만들기 전에: 흐름의 벨트는 이유 없이 서지 않게 · 턴테이블은 가운데에서 멈춘 뒤에만
    norm = flowgen.normalize(spec, scene)
    r = flowgen.build_il(norm, scene)
    plan = {"summary": r["summary"], "il": r["il"], "names": r["names"], "notes": [], "unused": {}, "by": "rule", "spec": norm}
    plan["check"] = check(api, plan["il"], scene)
    plan["scene"] = {**factoryio.scene_summary(scene), "tags": scene["tags"]}
    plan["template"] = str(DEFAULT_TEMPLATE) if DEFAULT_TEMPLATE.exists() else ""
    return plan


def generate(api, llm, scene_path: str, goal: str = "", spec=None, progress=None) -> dict:
    """장면 파일 → {summary, il, names, notes, check, scene(요약), template}. 장면을 못 읽으면 ValueError.
    spec(공정 설계)이 있으면 그 글을 [사용자가 바라는 공정]으로 주고, 설계에 적힌 설비는 래더가 꼭 쓰게 한다."""
    scene = load_scene(scene_path)
    norm = None
    if spec:
        import flowgen
        norm = flowgen.normalize(spec, scene)
        # 설계가 있으면 AI는 **래더를 쓰지 않는다** — 설계의 빠진 곳(가공기 시작·집게·분류기·푸셔·멈춤, 그리고 추가 설명)을 채우고, 래더는 그 설계에서 규칙으로 만든다.
        # (AI가 래더를 통째로 쓰면 같은 출력에 OUT을 여러 번 써서 틀렸다. 그렇다고 AI 없이 만든 것과 똑같이 돌려주면 [AI로 래더 만들기]를 누른 보람이 없다 —
        #  사용자: "AI로 래더 만들기 했더니 이젠 이러는데?")
        import flowauto
        from llm import LLMError
        try:
            layout = factoryio.read_layout(scene_path, scene)
            try:
                hs = flowauto.suggest(scene, layout).get("handlers") or []
            except Exception:  # noqa: BLE001 — 옮기는 설비 목록은 도움말일 뿐
                hs = []
            r = flowauto.fill_design(llm, scene, layout, spec, norm["note"], hs, progress=progress,
                                     verify=lambda sp: from_spec(api, scene_path, sp)["check"]["errors"])      # 차례마다 래더로 만들어 검사 — 걸린 차례만 버린다
            import flowrules                                 # AI가 채운 뒤에도 설비의 목적대로가 기본(조립 · 옮겨 싣기 · 벨트 · 연속 투입) — 앱이 표준으로 맞춘다
            unit_did = []
            try:
                r["spec"], unit_did = flowrules.unit_setup(r["spec"], layout, float(api._settings.get().get("fio_speed", 4) or 1))
            except ValueError:
                pass
            if progress:
                progress("채운 설계로 래더를 만들어 검사하는 중")
            plan = from_spec(api, scene_path, r["spec"])
            if plan["check"]["errors"]:
                raise ValueError("채운 설계로 만든 래더가 검사에 걸렸습니다: " + " / ".join(plan["check"]["errors"][:3]))
            plan["by"], plan["design"] = "design", r["spec"]
            plan["ai"] = {"summary": r["summary"], "ops": len(r["ops"]), "cannot": r["cannot"], "asked_again": r["asked_again"], "questions": r.get("questions") or [],
                          "rounds": r.get("rounds", 1), "failed": r.get("failed") or []}
            plan["notes"] = ([] if r["ops"] else ["AI가 설계에 더할 것을 찾지 못해, 설계 그대로 만들었습니다."])
            if unit_did:
                plan["notes"].append("설비의 목적대로 앱이 맞춘 것: " + " · ".join(unit_did))
            if r.get("failed"):                              # 일부 차례만 실패 — 된 것은 살렸다
                plan["notes"].append(f"{r['rounds']}차례 가운데 {len(r['failed'])}차례는 채우지 못했습니다(나머지는 반영됨) — [AI로 래더 만들기]를 다시 누르면 지금 설계에서 이어서 채웁니다:\n" + "\n".join("· " + x[:300] for x in r["failed"]))
            return plan
        except (ValueError, LLMError) as e:                  # AI가 못 채웠다 → 설계 그대로(돌아가는 것이 먼저다)
            plan = from_spec(api, scene_path, spec)
            plan["notes"] = [f"AI로 설계를 채우지 못해 공정 설계 그대로 규칙으로 만들었습니다 — {e}"]
            plan["ai_failed"] = True
            return plan
    lv = api._settings.get().get("level")
    user = prompts.scenegen_user(brief(scene), goal, ALLOWED)
    raw = llm.chat_json(prompts.SCENEGEN_SYSTEM, user, max_tokens=8000, temperature=0.2, timeout=300)
    plan = clean(raw)
    in_spec = _spec_devices(norm) if norm else None

    def fill(pl):                                            # 설계에 없는 액추에이터는 AI가 일일이 이유를 적지 않아도 된다
        if in_spec is not None:
            for x in scene["tags"].get("outputs") or []:
                if x["device"] not in in_spec:
                    pl["unused"].setdefault(x["device"], "공정 설계에 없는 설비")
        return pl
    fill(plan)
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
        plan2 = fill(clean(llm.chat_json(prompts.SCENEGEN_SYSTEM, again, max_tokens=8000, temperature=0.1, timeout=300, history=hist)))
        plan2["check"] = check(api, plan2["il"], scene, unused=plan2["unused"])
        c2 = plan2["check"]
        if plan2["il"] and (len(c2["errors"]), len(c2["silent"])) < (len(c["errors"]), len(c["silent"])):
            plan2["asked_again"] = True
            plan = plan2
    if norm and plan["check"]["errors"]:                     # 설계가 있는데 AI가 쓴 것이 검사에 걸린다 → 설계대로 규칙으로 만든 래더를 준다(돌아가는 것이 먼저다)
        failed = plan["check"]["errors"][:4]
        plan = from_spec(api, scene_path, spec)
        plan["notes"] = ["AI가 쓴 래더가 검사에 걸려, 공정 설계대로 규칙으로 만든 래더로 바꿨습니다('추가 설명'의 내용은 들어 있지 않습니다). AI의 래더에서 걸린 것: " + " / ".join(failed)]
        plan["ai_failed"] = True
        return plan
    plan["scene"] = {**factoryio.scene_summary(scene), "tags": scene["tags"]}
    plan["template"] = str(DEFAULT_TEMPLATE) if DEFAULT_TEMPLATE.exists() else ""
    plan["level"], plan["by"], plan["spec"] = lv, "ai", norm
    return plan


def _spec_devices(norm: dict) -> set:
    """공정 설계에 나오는 액추에이터(늘 켜 둘 설비 · 늘 보는 분류 · 모든 줄의 단계와 분류)"""
    out = set(norm["always_on"]) | {d for r in norm.get("rules") or [] for d in r["outs"]}
    for q in [norm] + list(norm.get("lines") or []):
        for st in q["steps"]:
            out |= set(st["outs"]) | {d for r in st["sort"] for d in r["outs"]}
    return out
