"""제목+본문 검증 — content 폴더의 validate agent 패턴(규칙 하드게이트 + LLM '콘텐츠 젠' 검수)을
새 스키마(subject/body)에 맞춰 적용. 실패 시 pipeline이 재생성한다.

(content/modules/validate.py 는 구버전 스키마 — body_html·archetype·matched_curriculum 가 자사 DB에
실재하는지까지 검사 — 라 새 모델에 직접 호출하면 항상 실패한다. 동일한 '규칙+LLM 검수' 철학만 계승.)
"""
import json

import config
from llm import call_json, llm_mode

_SYSTEM = (
    "당신은 B2B 콜드메일 발송 전 품질 검수자입니다(시니어 암묵지를 인코딩한 '콘텐츠 젠').\n"
    "제목과 본문을 항목별로 통과/실패 판정합니다.\n"
    "- tone: B2B 콜드메일에 맞는 톤인가, 과장·낚시성·스팸 표현은 없는가\n"
    "- consistency: 제목과 본문이 서로 모순되지 않는가(제목이 본문 내용을 대표하는가)\n"
    "- length: 본문이 너무 짧거나 길지 않은가(한국어 400~700자 권장, 다소 길어도 내용이 충실하면 통과)\n"
    "각 항목 pass(boolean)와 한국어 한 줄 사유. 하나라도 false면 overall_pass=false.\n"
    "출력 JSON만: {\"checks\": {\"tone\": {\"pass\": bool, \"note\": str}, "
    "\"consistency\": {\"pass\": bool, \"note\": str}, \"length\": {\"pass\": bool, \"note\": str}}, "
    "\"overall_pass\": bool}"
)


def _rule_checks(contact: dict, subject: str, body: str) -> dict:
    body = body or ""
    subject = subject or ""
    # 개인화는 '이름'만 필수(회사명은 선택). 회사명 미포함만으로는 반려하지 않는다.
    name_ok = contact["name"] in body
    company_ok = contact["company"] in body
    return {
        "personalization": {
            "pass": name_ok,
            "note": ("이름 본문 포함" + ("·회사명 포함" if company_ok else "(회사명 미포함)"))
                    if name_ok else "이름 누락",
        },
        "subject_present": {"pass": bool(subject.strip()), "note": "제목 존재" if subject.strip() else "제목 없음"},
    }


def validate(contact, subject, body, variant, cfg=config, log=print) -> dict:
    checks = _rule_checks(contact, subject, body)
    checks.setdefault("tone", {"pass": True, "note": "규칙 점검 생략(LLM 모드에서 판정)"})
    checks.setdefault("consistency", {"pass": True, "note": "규칙 점검 생략(LLM 모드에서 판정)"})
    checks.setdefault("length", {"pass": True, "note": "규칙 점검 생략(LLM 모드에서 판정)"})

    if llm_mode() != "mock":
        try:
            prompt = (
                f"제목: {subject}\n본문: {body[:1800]}\n\n"
                "위 콜드메일을 점검 항목별로 판정해 JSON으로 답하세요."
            )
            res = call_json(prompt, system=_SYSTEM, max_tokens=700, thinking_budget=0)
            llm_checks = res.get("checks", {}) if isinstance(res, dict) else {}
            for k in ("tone", "consistency", "length"):
                if k in llm_checks:
                    checks[k] = llm_checks[k]
        except Exception as e:
            log(f"  검증 LLM 실패 → 규칙 점검만 적용: {e}")

    overall = all(c.get("pass", False) for c in checks.values())
    failed = [k for k, c in checks.items() if not c.get("pass", False)]
    return {"checks": checks, "overall_pass": overall, "failed": failed}
