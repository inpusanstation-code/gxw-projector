"""하는 중에 보낸 피드백: AI에게 '[답]'으로 직접 답하라고 시키고, 답하지 않으면 다음 도구의 답에 다시 일러 준다"""
import time
from types import SimpleNamespace

import app


def _api(agent):
    return SimpleNamespace(_agent=agent, _agent_notes=[{"id": 1, "text": "컨베이어가 안 돈다", "read": False}], _note_due=None)


def test_feedback_asks_for_a_direct_answer_and_nags_until_answered():
    log = []
    agent = SimpleNamespace(state="running", t0=time.time(), log=log, _add=lambda k, t: log.append({"t": 0, "kind": k, "text": t}))
    api = _api(agent)
    first = app.Api.agent_note_text(api)
    # 번호를 붙여 주고 "[답 #번호]"로 답하라고 한다 — 화면이 그 번호로 말과 답을 짝짓는다(엉뚱한 말에 붙지 않게)
    assert "- #1 컨베이어가 안 돈다" in first and "`[답 #번호]`로 시작" in first and api._agent_notes[0]["read"]
    log.append({"t": 1, "kind": "say", "text": "팔레트에 놓인 제품이 어느 쪽으로 치우쳤는지 찍어 봅니다."})      # 피드백과 상관없는 말 — 답이 아니다
    nag = app.Api.agent_note_text(api)
    assert "아직 사용자의 피드백에 답하지 않았다" in nag and "#1" in nag and "컨베이어가 안 돈다" in nag
    log.append({"t": 2, "kind": "say", "text": "[답 #1] 컨베이어가 서 있다는 말씀으로 알아들었습니다. 제가 고친 단계를 먼저 확인하겠습니다."})
    assert app.Api.agent_note_text(api) == "" and api._note_due is None                       # 답했으면 더 일러 주지 않는다


def test_nagging_stops_after_three_times():
    agent = SimpleNamespace(state="running", t0=time.time(), log=[], _add=lambda k, t: None)
    api = _api(agent)
    app.Api.agent_note_text(api)
    assert [bool(app.Api.agent_note_text(api)) for _ in range(5)] == [True, True, True, False, False]
