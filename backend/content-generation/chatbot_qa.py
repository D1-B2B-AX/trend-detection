"""랜딩 챗봇 자유입력 답변 엔진.

버튼(사전생성 트리)은 즉시 답이 나오고, 자유 입력만 이 모듈이 처리한다.
GEMINI_API_KEY 가 있으면 Gemini 로 자사 정보 기반 답변 + 후속 질문을 생성하고,
없으면 결정적 mock 답변(정중히 담당자 연결 + 문의 유도)으로 폴백한다.
"""
from __future__ import annotations

from llm import call_json, llm_mode

_SYSTEM = (
    "당신은 기업교육 회사 'Day1 Company'의 랜딩 페이지 상담 어시스턴트입니다.\n"
    "- 제공된 상품/커리큘럼/맥락 정보에 근거해 한국어로 2~3문장으로 간결히 답합니다.\n"
    "- 과장·허위 금지. 제공 정보에 없는 내용은 지어내지 말고 '담당자가 정확히 안내드리겠습니다'로 답합니다.\n"
    "- 가격·계약 등 민감한 확정 정보는 단정하지 말고 상담을 권유합니다.\n"
    "- 답을 듣고 사용자가 자연스럽게 이어 물을 후속 질문 2개를 제안합니다(각 20자 내외).\n"
    "- 출력은 반드시 JSON: {\"answer\": string, \"follow_ups\": [string, string]}"
)


def _mock_answer(ctx: dict, question: str) -> dict:
    product = ctx.get("product") or "Day1 기업교육 솔루션"
    cta = ctx.get("cta") or "도입 상담 신청"
    answer = (
        f"좋은 질문이네요. {product} 관련 자세한 내용은 담당자가 정확히 안내드리는 게 좋겠습니다. "
        f"아래 문의 폼을 남겨주시면 영업일 기준 1일 내로 연락드리겠습니다."
    )
    return {
        "answer": answer,
        "follow_ups": ["도입 사례가 있나요?", f"{cta}는 어떻게 하나요?"],
    }


def answer_question(ctx: dict, history: list[dict] | None, question: str) -> dict:
    """자유 입력 질문에 대한 {answer, follow_ups} 반환.

    ctx: {product, curriculum, topic, cta, qa_context} — 답변 grounding 정보.
    history: [{role: 'user'|'bot', text}] 최근 대화 (선택).
    """
    question = (question or "").strip()
    if not question:
        return {"answer": "무엇이 궁금하신가요? 편하게 물어봐 주세요.", "follow_ups": []}

    if llm_mode() == "mock":
        return _mock_answer(ctx, question)

    convo = ""
    for m in (history or [])[-6:]:
        role = "사용자" if m.get("role") == "user" else "챗봇"
        convo += f"{role}: {m.get('text', '')}\n"

    prompt = (
        f"회사: Day1 Company (기업교육 솔루션)\n"
        f"매칭 상품: {ctx.get('product', '')}\n"
        f"제시 커리큘럼: {ctx.get('curriculum', '')}\n"
        f"관심 분야: {ctx.get('topic', '')}\n"
        f"행동 유도(CTA): {ctx.get('cta', '')}\n"
        f"참고 Q&A:\n{ctx.get('qa_context', '')}\n\n"
        f"지금까지 대화:\n{convo}\n"
        f"사용자 질문: {question}\n\n"
        "위 정보에 근거해 답하고, 후속 질문 2개를 JSON으로 제안하세요."
    )
    try:
        out = call_json(prompt, system=_SYSTEM, max_tokens=512, thinking_budget=0)
        if not isinstance(out, dict) or "answer" not in out:
            raise ValueError("스키마 불일치")
        ans = str(out.get("answer") or "").strip()
        fus = out.get("follow_ups") or []
        follow_ups = [str(f).strip() for f in fus if str(f).strip()][:3]
        if not ans:
            raise ValueError("빈 답변")
        return {"answer": ans, "follow_ups": follow_ups}
    except Exception:
        return _mock_answer(ctx, question)
