"""읽기 모델 접근 — DB 의 raw JSONB 를 그대로 돌려줘 기존 JSON 소비부와 100% 동일한 형태 유지.

db_enabled() 가 True 일 때만 호출. 실패/빈 결과면 호출부(storage.py)가 JSON 으로 fallback.
"""
from __future__ import annotations

from sqlmodel import select

from db import session
from db.models import Customer, Organization


def load_people_db() -> list[dict]:
    with session() as s:
        rows = s.exec(select(Customer.raw)).all()
    return [r for r in rows if r]


def load_organizations_db() -> list[dict]:
    with session() as s:
        rows = s.exec(select(Organization.raw)).all()
    return [r for r in rows if r]
