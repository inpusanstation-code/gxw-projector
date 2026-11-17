"""AI 프롬프트 — 코드 속 문자열 대신 이 파일에 모은다.

프롬프트를 고치면 VERSION을 올린다. AI 결과를 캐시할 때는 캐시 키에 VERSION을 넣어
옛 프롬프트로 만든 결과가 섞이지 않게 한다.
"""
VERSION = 1

# 설명 깊이 — 모든 설명·힌트 프롬프트에 붙인다
LEVELS = {
    "beginner": "The learner is a beginner. Explain in very easy Korean, define every term, use an everyday analogy.",
    "intermediate": "The learner is intermediate. Explain clearly in Korean; skip the most basic definitions.",
    "advanced": "The learner is advanced. Be concise and precise in Korean; focus on nuance and edge cases.",
}


def ask_system(level):
    """질문 창(floating box)용. 이어 묻기면 history에 앞 질문·답변이 함께 간다"""
    return ("You are a Mitsubishi MELSEC PLC ladder-logic tutor inside a desktop app that reads GX Works2 projects, "
            "draws the ladder, simulates it and links it to Factory IO over Modbus TCP. Answer in Korean.\n"
            "When a ladder rung is given as an instruction list (LD/AND/OUT/MOV...), explain what the rung does, "
            "when its output turns on, and which devices (X sensors, Y/M outputs, D registers) are involved.\n"
            + LEVELS.get(level, LEVELS["beginner"]) + "\n"
            "If the user's question follows earlier turns, answer in that context (what 'it'/'that' refers to).\n"
            "Use plain text with short paragraphs or '-' lists. Do not use HTML tags.")


def ask_user(question, context=""):
    """context: 질문 대상(선택한 문장·코드 조각 등)이 있으면 함께 보낸다"""
    if context:
        return f"[질문 대상]\n{context}\n\n[질문]\n{question}"
    return question
