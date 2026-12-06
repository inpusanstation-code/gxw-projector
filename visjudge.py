"""공장을 다시 시작할지 — 시간이 아니라 Factory IO 화면을 AI가 보고 정한다.
(사용자 2026-12-06: "시간을 기준으로 하지 말고 factory io에서 컨베이어가 막히거나 pallet이 엎어지거나 item들이 삐뚤어져서 길을 막거나
 clamper가 작동을 안 하거나 pusher가 걸리거나 엉뚱한 걸 밀거나 하는 식의 시각적인 정보를 기준으로 공장 재가동을 판단하게" ·
 "잘못된 게 나오면 래더를 수정하고 장비 위치를 수정하고 공장을 재가동하라는 거지 plc를 왜 멈춰 놓고 가만히 있는 거임?")

신호(한 구역이 오래 같은 단계 · 센서가 오래 켜짐 · 뭉침)는 '볼 까닭'일 뿐이다 → 화면 두 장(조금 간격)을 AI에게 보여
고장의 모습(아래 KINDS)이 보이는지 묻는다. 보이면 restart = true + 무엇이 어디서 → 앱이 앱 AI에게 '고치고(래더·설비 자리) 다시 시작'을 시킨다.
안 보이면(정상 대기 · 판단 못 함) 아무것도 하지 않는다 — PLC를 세우지 않는다."""
import json
import re

KINDS = {
    "conveyor_jam": "컨베이어 위에서 물건이 막혀 쌓이거나 밀려 붙음",
    "pallet_tipped": "팔레트·상자가 엎어지거나 크게 비뚤어짐",
    "item_skewed": "물건이 비뚤어지거나 돌아가 길(가이드·입구·분류기)을 막음",
    "fallen": "물건이 바닥에 떨어지거나 설비 밖으로 빠짐",
    "clamp_fail": "클램프·위치 결정기가 물건을 못 잡거나 엉뚱한 자리를 잡음",
    "pusher_stuck": "푸셔·멈춤 날이 걸리거나 나간 채 안 돌아옴",
    "pusher_wrong": "푸셔·분류기가 엉뚱한 물건을 밀거나 엉뚱한 쪽으로 보냄",
    "gripper_fail": "집게가 빈손으로 움직이거나 물건을 떨어뜨림",
    "machine_stuck": "가공기·크레인·엘리베이터 입구에 물건이 끼어 멈춤",
    "other": "그 밖에 흐름을 막는 것",
}

SYSTEM = (
    "You inspect screenshots of a Factory IO simulation (an automated factory: conveyors, sorters, pushers, clamps, grippers, CNC machines, "
    "stacker cranes, pallets and parts). Decide ONLY from what you can SEE whether the factory is physically broken so that the flow cannot "
    "continue and the scene must be fixed and restarted.\n"
    "Count as broken only clear visual evidence of one of these kinds: " + "; ".join(f"{k} = {v}" for k, v in KINDS.items()) + ".\n"
    "NOT broken: an empty conveyor, a part waiting in front of a stop/sensor, a machine working, a station waiting for its next part, "
    "slight normal spacing, or anything you cannot see clearly. If the view does not show the area mentioned, say so and set restart false. "
    "The two images are taken a moment apart: identical positions of a jammed pile in both strengthens 'broken'; parts that moved mean it is flowing.\n"
    "Reply with JSON only: {\"restart\": true|false, \"confidence\": 0..1, \"problems\": [{\"kind\": one of the kinds, \"where\": "
    "\"short place description as seen\", \"what\": \"what is wrong, in Korean\", \"fix_hint\": \"ladder or equipment change that would prevent it, in Korean\"}], "
    "\"summary\": \"one Korean sentence\", \"visible\": true|false}"
)


def ask_text(reason: str, extra: str = "") -> str:
    t = "앱이 신호에서 이상을 느꼈다(시간·센서 기준 — 아직 확인 안 됨): " + (reason or "없음")
    if extra:
        t += "\n" + extra
    return t + "\n그림에서 실제로 고장의 모습이 보이는지 판단하라. 안 보이면 restart false."


def parse(raw: str) -> dict:
    """AI의 답(JSON 또는 글 속 JSON) → {restart, confidence, problems[], summary, visible}"""
    s = str(raw or "")
    m = re.search(r"\{[\s\S]*\}", s)
    d = {}
    if m:
        try:
            d = json.loads(m.group(0))
        except ValueError:
            d = {}
    probs = []
    for p in d.get("problems") or []:
        if not isinstance(p, dict):
            continue
        k = str(p.get("kind") or "other")
        probs.append({"kind": k if k in KINDS else "other", "where": str(p.get("where") or "")[:160],
                      "what": str(p.get("what") or "")[:240], "fix_hint": str(p.get("fix_hint") or "")[:240]})
    try:
        conf = max(0.0, min(1.0, float(d.get("confidence", 0) or 0)))
    except (TypeError, ValueError):
        conf = 0.0
    restart = bool(d.get("restart")) and bool(probs) and conf >= 0.5      # 무엇이 어디서 잘못됐는지 못 대면 다시 시작하지 않는다
    return {"restart": restart, "confidence": conf, "problems": probs, "summary": str(d.get("summary") or "")[:300],
            "visible": bool(d.get("visible", True)), "parsed": bool(d)}


def judge(llm, images, reason: str, extra: str = "", timeout: int = 180) -> dict:
    """images = [(bytes, mime)] → parse()의 결과 + raw. AI가 못 보거나 실패하면 restart False"""
    if not images:
        return {"restart": False, "problems": [], "summary": "화면을 찍지 못해 판단하지 않았다", "visible": False, "error": "no image"}
    try:
        raw = llm.chat(SYSTEM, ask_text(reason, extra), max_tokens=900, temperature=0.1, timeout=timeout, want_json=True, images=images)
    except Exception as e:  # noqa: BLE001
        return {"restart": False, "problems": [], "summary": f"AI가 화면을 판단하지 못했다: {e}"[:300], "visible": False, "error": str(e)[:300]}
    out = parse(raw)
    if getattr(llm, "vision_error", ""):                    # 그 모델이 그림을 못 받아 그림 없이 답했다 — 믿지 않는다
        out.update(restart=False, visible=False, summary="연결한 AI가 그림을 받지 못했다 — 화면으로 판단하지 못함")
    out["raw"] = str(raw or "")[:1200]
    return out


def task_text(v: dict, reason: str) -> str:
    """앱 AI에게 시킬 글 — 고치고(래더 · 설비 자리) 다시 시작"""
    lines = [f"- {KINDS.get(p['kind'], p['kind'])} — {p['where']}: {p['what']}" + (f" (고칠 방향: {p['fix_hint']})" if p.get("fix_hint") else "")
             for p in v.get("problems") or []]
    return ("[앱이 화면을 보고 찾은 고장 — 고치고 다시 시작할 것]\n" + (v.get("summary") or "") + "\n" + "\n".join(lines)
            + f"\n(앱이 먼저 느낀 신호: {reason})\n"
            "할 일: ① gxw_screenshot/gxw_burst로 그 자리를 직접 확인 ② 원인을 고친다 — 래더(gxw_ladder_edit · 설계 프로젝트면 gxw_design_apply)와 "
            "설비 자리·방향·가이드(gxw_scene_move · gxw_align · gxw_fit_part) ③ gxw_start로 공장을 처음부터 다시 돌린다(PLC는 RUN) "
            "④ gxw_watch {expect}로 그 구간이 지나가는지 확인 ⑤ 짧게 보고. PLC를 세워 둔 채 끝내지 말 것.")
