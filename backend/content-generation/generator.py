"""Stage 4 — 본문(body) 생성. 제목은 subject.py가 별도로 담당.

명세서는 Anthropic이나 본 구현은 기존 백엔드 Gemini(llm.py) 재사용. 키 없으면 자동 mock.
"""
from llm import PRO_MODEL, call_json  # backend/llm.py (sys.path는 run.py/pipeline.py가 부트스트랩)


def _mock_body(prompt: dict) -> str:
    m = prompt.get("_meta", {})
    flags = m.get("flags", [])
    blocks = []
    if "has_fail_history" in flags:
        blocks.append("지난번 논의가 시점 문제로 멈췄던 점을 떠올리며")
    if "seminar_attendee" in flags:
        blocks.append("세미나 참석에 감사드리며 다음 단계로")
    if "ax_subscriber" in flags:
        blocks.append("AI 교육 상품을")
    elif "hrd_subscriber" in flags:
        blocks.append("HRD 관점의 조직 역량 강화를")
    if "cold" in flags:
        blocks.append("가볍게 소개드리고자")
    name = m.get("name", "고객")
    company = m.get("company", "고객사")
    kw = m.get("trend_keyword", "")
    ref = f" (참고 사례: {m['reference_label']})" if m.get("reference_label") else ""
    return (
        f"[MOCK] {company} {name}님 안녕하세요. {' '.join(blocks)} "
        f"'{kw}' 주제로 제안드립니다.{ref} 톤={m.get('tone')}. "
        f"검토해 주시면 담당자가 자세히 안내드리겠습니다. 아래 버튼으로 편하게 신청해 주세요."
    )


def generate_body(prompt: dict, mock: bool = False, max_retries: int = 2) -> str:
    if mock:
        return _mock_body(prompt)
    last_err = None
    for _ in range(max_retries + 1):
        try:
            res = call_json(prompt["user"], system=prompt["system"], model=PRO_MODEL, max_tokens=1536, thinking_budget=0)
            if isinstance(res, dict) and res.get("body"):
                return str(res["body"])
            raise ValueError("응답 스키마 불일치(body 없음)")
        except Exception as e:
            last_err = e
    raise RuntimeError(f"본문 생성 실패: {type(last_err).__name__}: {last_err}")
