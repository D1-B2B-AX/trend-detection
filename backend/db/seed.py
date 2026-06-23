"""시드 — backend/data/{people,organizations}.json → Postgres(customer/organization).

  python -m db.seed        # backend/ 에서 실행 (DATABASE_URL 필요)

- raw JSONB 에 원본 레코드를 그대로 보존(읽기 경로 정합성), 정규화 컬럼은 best-effort 매핑.
- PK(merge) 업서트라 여러 번 돌려도 안전. 테이블이 없으면 schema.sql 로 자동 생성.
- 원본 Salesmap DB 는 건드리지 않는다(이건 모사 시드 데이터).
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from db import db_enabled, init_schema, session
from db.models import Customer, Organization

DATA = Path(__file__).resolve().parent.parent / "data"


def _truthy(v: object) -> bool:
    return str(v).strip().upper() in {"Y", "TRUE", "1", "예", "동의"}


def _int(v: object) -> int:
    try:
        return int(str(v).strip())
    except Exception:
        return 0


def _date(v: object):
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v))
    except Exception:
        return None


def seed() -> None:
    if not db_enabled():
        print("DATABASE_URL 없음 — 시드 건너뜀(JSON fallback 사용 중).")
        return
    created = init_schema()
    print(f"스키마: {'생성함' if created else '이미 존재'}")

    orgs = json.loads((DATA / "organizations.json").read_text(encoding="utf-8"))["organizations"]
    people = json.loads((DATA / "people.json").read_text(encoding="utf-8"))["people"]
    now = datetime.now()

    with session() as s:
        for o in orgs:
            s.merge(Organization(
                id=o["id"], name=o.get("이름") or o["id"], industry_slug=o.get("industry_slug"),
                industry_major=o.get("업종 구분(대)"), company_size=o.get("기업 규모"),
                raw=o, synced_at=now,
            ))
        s.commit()
        for p in people:
            s.merge(Customer(
                id=p["id"], organization_id=p.get("organizationId"), name=p.get("이름"), email=p.get("이메일"),
                journey_stage=p.get("고객 여정 단계"), customer_status=p.get("고객 상태"),
                title=p.get("직급/직책"), position=p.get("포지션"), responsibility=p.get("담당 업무"),
                education_area=p.get("담당 교육 영역"), interests=p.get("관심사") or [],
                marketing_consent=_truthy(p.get("마케팅 수신 동의")), opt_out=_truthy(p.get("수신 거부 여부")),
                last_email_open_at=_date(p.get("최근 이메일 오픈일")),
                last_webform_submit_at=_date(p.get("최근 웹폼 제출 날짜")),
                last_activity_at=_date(p.get("최근 고객 활동일")),
                open_deals=_int(p.get("진행중 딜 개수")), deals=_int(p.get("딜 개수")),
                won_deals=_int(p.get("성사된 딜 개수")), sequence_enrollments=_int(p.get("누적 시퀀스 등록수")),
                raw=p, synced_at=now,
            ))
        s.commit()

    print(f"시드 완료 — organization {len(orgs)} · customer {len(people)}")


if __name__ == "__main__":
    seed()
