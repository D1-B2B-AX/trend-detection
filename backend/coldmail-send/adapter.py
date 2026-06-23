"""어댑터 — 콘텐츠 생성 출력 + 타깃 정보 → 발송 모듈 입력(§3) JSON.

  python adapter.py <content_out.json> [--out send_in.json]

- 콘텐츠 생성 모듈은 수정하지 않는다 (회귀 위험 회피).
- people_id로 타깃 정보(backend/data/people.json, 읽기 전용)에서
  opt_out / marketing_consent 를 조회해 붙인다.
- to_email 은 recipients.demo.json(사전 동의된 본인·동료 주소) 매핑에서 가져온다.
  (실 Salesmap DB의 이메일은 redacted이므로 데모용 별도 매핑.)
- approved 는 데모 단계에서 검수 완료분에 true 부여 (입력에 값이 있으면 그대로).
- 원본 DB는 어디서도 쓰지(write) 않는다.
"""
import argparse
import json
import os
from pathlib import Path

HERE = Path(__file__).parent
PEOPLE_JSON = HERE.parent / "data" / "people.json"
ORGS_JSON = HERE.parent / "data" / "organizations.json"
RECIPIENTS_JSON = HERE / "recipients.demo.json"


def _truthy(v: object) -> bool:
    return str(v).strip().upper() in {"Y", "TRUE", "1", "예", "동의"}


def adapt(
    items: list[dict],
    people: dict[str, dict],
    recipients: dict[str, str],
    orgs: dict[str, dict] | None = None,
) -> list[dict]:
    orgs = orgs or {}
    # UI에서 넘어온 단일 수신주소 오버라이드(있으면 모든 타깃을 이 주소로 — 데모용)
    override = os.getenv("RECIPIENT_OVERRIDE", "").strip()
    out: list[dict] = []
    for it in items:
        pid = it.get("people_id") or it.get("person_id")
        person = people.get(pid, {})
        org = orgs.get(person.get("organizationId", ""), {}) if person else {}
        out.append(
            {
                "people_id": pid,
                # 오버라이드(UI 수신주소) > 타깃 본인 이메일 > people_id 매핑 > "*" > 빈값(제외)
                "to_email": override or it.get("to_email") or recipients.get(pid) or recipients.get("*", ""),
                "archetype": it.get("archetype"),
                "subject": it.get("subject") or it.get("title"),          # 필드명 보정
                "body_html": it.get("body_html") or it.get("html"),       # 필드명 보정
                "cta": it.get("cta"),
                "approved": bool(it.get("approved", True)),               # 데모: 검수 완료분 true
                "opt_out": _truthy(person.get("수신 거부 여부")) if person else False,
                "marketing_consent": _truthy(person.get("마케팅 수신 동의")) if person else True,
                # 랜딩 페이지(추적 서버 /landing)용 콘텐츠 — CTA 클릭 시 노출.
                # 콘텐츠(생성 결과)가 직접 넘긴 값 우선 → people.json 조회 폴백(데모 contact 대응).
                "company": it.get("company") or org.get("이름") or person.get("이름") or "고객사",
                "contact_name": it.get("contact_name") or person.get("이름"),
                "contact_email": it.get("contact_email") or person.get("이메일"),  # 랜딩 문의폼 자동채움용
                "matched_product": it.get("matched_product"),
                "matched_curriculum": it.get("matched_curriculum"),
                "topic": it.get("topic"),
                "chatbot_context": it.get("chatbot_context"),
                "chatbot_tree": it.get("chatbot_tree"),
            }
        )
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("content", help="콘텐츠 생성 출력 JSON")
    ap.add_argument("--out", default=str(HERE / "send_in.json"))
    args = ap.parse_args()

    content = json.load(open(args.content, encoding="utf-8"))
    items = content if isinstance(content, list) else [content]
    people = {p["id"]: p for p in json.load(open(PEOPLE_JSON, encoding="utf-8"))["people"]}
    orgs = {}
    if ORGS_JSON.exists():
        orgs = {o["id"]: o for o in json.load(open(ORGS_JSON, encoding="utf-8")).get("organizations", [])}
    recipients = {}
    if RECIPIENTS_JSON.exists():
        recipients = {k: v for k, v in json.load(open(RECIPIENTS_JSON, encoding="utf-8")).items() if not k.startswith("_")}

    out = adapt(items, people, recipients, orgs)
    json.dump(out, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    missing = [o["people_id"] for o in out if not o["to_email"]]
    print(f"발송 입력 {len(out)}건 → {args.out}")
    if missing:
        print(f"  ⚠ to_email 매핑 없음(발송 시 제외됨): {missing}  → recipients.demo.json 에 추가하세요")


if __name__ == "__main__":
    main()
