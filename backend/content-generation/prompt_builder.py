"""Stage 3 — 프롬프트 동적 조립 + reference 매칭 (명세서 §7).

flag에 따라 user 프롬프트 블록이 조건부로 켜진다. system은 전역 규칙(모든 메일 공통).
"""
import config

SYSTEM = """당신은 Day1 Company B2B 사업부의 마케팅 카피라이터다.
B2B 교육 상품(직무별 AI 교육, 리더십 교육, PBL 워크숍, AX 진단)을 다룬다.
아래 규칙을 반드시 지킨다:
1. 수신자 이름은 **맨 첫 인사 문장에서 딱 한 번만** 쓴다. 그 이후 본문 어디에서도 수신자 이름을 다시 쓰지 않는다(둘째 문장부터는 이름 없이, 필요하면 '귀사'·생략으로 자연스럽게). 회사명은 포함 가능. 호칭은 '{이름}님' 기본, '실무자' 같은 내부 직급 코드는 호칭으로 쓰지 않는다(팀장급은 '팀장님', 임원급은 '대표님/이사님' 정도만).
2. 메일 톤은 주어진 [직급 톤]을 따른다.
3. 과장·허위 성과를 쓰지 않는다. 제공된 근거자료와 reference 사례 범위 안에서만 쓴다.
4. reference 사례 블록이 주어졌을 때만 사례를 언급한다. 없으면 사례를 지어내지 않는다.
5. 본문은 한국어, 400~700자, 1개의 명확한 CTA로 끝낸다. 핵심 근거·사례를 충분히 풀어 설득력 있게 쓰되 장황하지 않게. (제목은 별도 에이전트가 생성하므로 본문만 작성)
6. 가독성을 위해 본문을 2~4개 문단으로 나누고 **문단 사이를 빈 줄(\\n\\n)로 구분**한다(한 덩어리로 쓰지 말 것). 가장 중요한 문구 1~2개는 마크다운 굵게(**문구**)로 강조한다(남발 금지).
7. 본문(body)을 JSON으로만 출력한다. 줄바꿈은 \\n 으로 넣는다: {"body": "...\\n\\n..."}"""


def match_reference(contact: dict, references: list[dict]) -> dict | None:
    """산업군이 일치하는 reference만 후보. 직무 적합 시 가산. 산업 불일치는 절대 끼워맞추지 않음."""
    industry = contact.get("industry")
    cands = [r for r in references if r.get("industry") == industry]
    if not cands:
        return None
    jf = contact.get("job_function")

    def score(r):
        return 1 if jf and jf in r.get("job_function_fit", []) else 0

    return max(cands, key=score)


def build_body_prompt(contact, classification, trend, reference, cta, cfg=config) -> dict:
    flags = classification["segment_flags"]
    detail = classification["flag_detail"]
    tone = cfg.SENIORITY_TONE.get(contact.get("seniority", "staff"), cfg.SENIORITY_TONE["staff"])

    ev = trend.get("evidence", []) or []
    ev_lines = "; ".join(f"{e.get('title')}({e.get('source')})" for e in ev) or "(근거자료 없음)"

    parts = [
        "[수신자 정보]",
        f"- 이름: {contact.get('name')}",
        f"- 회사: {contact.get('company')}",
        f"- 직책: {contact.get('job_title')}",
        f"- 직급 톤: {tone}",
        "",
        "[이번 메일 주제]",
        f"- 키워드: {trend.get('keyword')}",
        f"- 트렌드 요약: {trend.get('summary')}",
        f"- 근거자료: {ev_lines}",
        "",
    ]

    if "has_fail_history" in flags:
        parts += [
            "[서두 작성 지시]",
            f'이 수신자는 과거 영업 과정에서 다음 이유로 도입이 멈췄다: "{detail.get("has_fail_history")}".',
            "이 맥락을 비난조 없이 자연스럽게 인정하며 서두를 연다. 그 부분이 이번엔 어떻게 해소될 수 있는지로 연결한다.",
            "",
        ]
    if "seminar_attendee" in flags:
        parts += [
            "[후속 언급 지시]",
            f"이 수신자는 {detail.get('seminar_attendee')}에 Day1 세미나에 참석했다.",
            "참석에 대한 감사와, 세미나 주제의 다음 단계로 이번 제안을 연결한다.",
            "",
        ]
    if "ax_subscriber" in flags:
        parts += [
            "[콘텐츠 콘셉트: AI 교육 추천]",
            "이 수신자는 AX 레터(AI 교육 사례) 구독자다. 본문 핵심을 'AI 교육 상품 추천'으로 잡고,",
            "직무별 AI 교육 또는 AX 진단을 키워드와 연결해 제안한다.",
            "",
        ]
    if "hrd_subscriber" in flags and "ax_subscriber" not in flags:
        parts += [
            "[콘텐츠 콘셉트: HRD 인사이트]",
            "이 수신자는 HRD 레터 구독자다. HRD 담당자 관점의 조직 역량 강화 인사이트로 본문을 잡고,",
            "자연스럽게 Day1 상품으로 연결한다.",
            "",
        ]
    if "cold" in flags:
        parts += [
            "[콘텐츠 콘셉트: 일반 소개]",
            "이 수신자는 분류 신호가 없다. 트렌드 키워드 중심의 가벼운 소개 톤으로 작성하고,",
            "부담 없는 CTA(자료 다운로드/세미나 안내)로 끝낸다.",
            "",
        ]
    if reference is not None:
        parts += [
            "[reference 사례]",
            f"다음 사례가 이 수신자의 산업군({contact.get('industry')})과 일치한다. 본문에 1문장으로",
            "자연스럽게 녹여라. 억지로 들어맞지 않으면 생략해도 된다:",
            f"- {reference.get('company_label')}: {reference.get('summary')} (성과: {reference.get('outcome_metric')})",
            "",
        ]
    parts += [
        "[CTA — 반드시 이 구체적 행동으로 마무리]",
        f"이 메일의 행동 유도(CTA)는 '{cta}'다.",
        "'편하신 시간에 잠시 이야기 나눌 수 있을까요' 같은 막연한 미팅 요청으로 끝내지 말 것.",
        f"수신자가 바로 '{cta}'를 실행하도록, 그 행동이 왜 지금 유용한지 한 문장으로 짚으며 구체적으로 제안한다.",
        "",
        # 마무리 서명('{직급}\n{이름} 드림')은 파이프라인이 규칙기반으로 덧붙이므로 본문에는 넣지 않는다.
        "서명·맺음말(‘드림’ 등)은 쓰지 말고 CTA 문장으로 본문을 끝낸다. 서명은 시스템이 자동으로 덧붙인다.",
        "",
    ]
    parts.append("위 지시를 종합해 이메일 본문(body)을 JSON으로 작성하라. 제목은 만들지 않는다.")

    return {
        "system": SYSTEM,
        "user": "\n".join(parts),
        "_meta": {
            "name": contact.get("name"),
            "company": contact.get("company"),
            "flags": flags,
            "trend_keyword": trend.get("keyword"),
            "reference_label": reference.get("company_label") if reference else None,
            "tone": contact.get("seniority"),
        },
    }
