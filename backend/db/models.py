"""SQLModel 모델 — backend/db/schema.sql 과 1:1 대응.

테이블 DDL 은 Alembic 초기 마이그레이션(schema.sql 실행)이 소유한다.
이 모델들은 ORM 접근(조회/삽입)용 매핑. 컬럼명·타입을 schema.sql 과 일치시킨다.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Column
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlmodel import Field, SQLModel


def _ts() -> Column:
    return Column(TIMESTAMP(timezone=True))


# ── ① CRM 동기화 읽기 모델 ───────────────────────────────────────────────
class Organization(SQLModel, table=True):
    __tablename__ = "organization"
    id: str = Field(primary_key=True)
    name: str
    industry_slug: str | None = None
    industry_major: str | None = None
    company_size: str | None = None
    raw: dict = Field(default_factory=dict, sa_column=Column(JSONB))
    synced_at: datetime | None = Field(default=None, sa_column=_ts())


class Customer(SQLModel, table=True):
    __tablename__ = "customer"
    id: str = Field(primary_key=True)
    organization_id: str | None = Field(default=None, foreign_key="organization.id")
    name: str | None = None
    email: str | None = None
    journey_stage: str | None = None
    is_new_mql: bool | None = None
    customer_status: str | None = None
    title: str | None = None
    position: str | None = None
    responsibility: str | None = None
    education_area: str | None = None
    interests: list = Field(default_factory=list, sa_column=Column(JSONB))
    marketing_consent: bool = True
    opt_out: bool = False
    seminar_attended: bool | None = None
    webinar: bool | None = None
    last_email_open_at: datetime | None = Field(default=None, sa_column=_ts())
    last_webform_submit_at: datetime | None = Field(default=None, sa_column=_ts())
    last_activity_at: datetime | None = Field(default=None, sa_column=_ts())
    open_deals: int | None = 0
    deals: int | None = 0
    won_deals: int | None = 0
    sequence_enrollments: int | None = 0
    raw: dict = Field(default_factory=dict, sa_column=Column(JSONB))
    synced_at: datetime | None = Field(default=None, sa_column=_ts())


# ── ② 사이클 산출물 ──────────────────────────────────────────────────────
class Cycle(SQLModel, table=True):
    __tablename__ = "cycle"
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    industry_slug: str | None = None
    discipline: str | None = None
    status: str = "running"
    params: dict = Field(default_factory=dict, sa_column=Column(JSONB))
    started_at: datetime | None = Field(default=None, sa_column=_ts())
    finished_at: datetime | None = Field(default=None, sa_column=_ts())


class Trend(SQLModel, table=True):
    __tablename__ = "trend"
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    cycle_id: uuid.UUID = Field(foreign_key="cycle.id")
    topic: str
    industry_slug: str | None = None
    priority: float | None = None
    spread: int | None = None
    keywords: list = Field(default_factory=list, sa_column=Column(JSONB))
    evidence: list = Field(default_factory=list, sa_column=Column(JSONB))
    created_at: datetime | None = Field(default=None, sa_column=_ts())


class TargetRecommendation(SQLModel, table=True):
    __tablename__ = "target_recommendation"
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    cycle_id: uuid.UUID = Field(foreign_key="cycle.id")
    customer_id: str = Field(foreign_key="customer.id")
    trend_id: uuid.UUID | None = Field(default=None, foreign_key="trend.id")
    topic: str | None = None
    matched_product: str | None = None
    matched_curriculum: str | None = None
    archetype: str | None = None
    segment: str | None = None
    match_score: float | None = None
    target_fit: float | None = None
    priority: float | None = None
    rationale: str | None = None
    created_at: datetime | None = Field(default=None, sa_column=_ts())


class GeneratedContent(SQLModel, table=True):
    __tablename__ = "generated_content"
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    recommendation_id: uuid.UUID | None = Field(default=None, foreign_key="target_recommendation.id")
    customer_id: str | None = Field(default=None, foreign_key="customer.id")
    version: int = 1
    archetype: str | None = None
    subject: str | None = None
    subject_candidates: list = Field(default_factory=list, sa_column=Column(JSONB))
    body_html: str | None = None
    cta: str | None = None
    closing: str | None = None
    chatbot_context: str | None = None
    matched_product: str | None = None
    matched_curriculum: str | None = None
    topic: str | None = None
    validation: dict | None = Field(default=None, sa_column=Column(JSONB))
    approved: bool = False
    approved_by: str | None = None
    created_at: datetime | None = Field(default=None, sa_column=_ts())


# ── ③ 발송·추적 ──────────────────────────────────────────────────────────
class Sender(SQLModel, table=True):
    __tablename__ = "sender"
    id: str = Field(primary_key=True)
    name: str | None = None
    email: str | None = None
    created_at: datetime | None = Field(default=None, sa_column=_ts())


class EmailSend(SQLModel, table=True):
    __tablename__ = "email_send"
    id: str = Field(primary_key=True)
    content_id: uuid.UUID | None = Field(default=None, foreign_key="generated_content.id")
    customer_id: str | None = Field(default=None, foreign_key="customer.id")
    sender_id: str | None = Field(default=None, foreign_key="sender.id")
    archetype: str | None = None
    subject: str | None = None
    to_email: str | None = None
    status: str = "sent"
    detail: str | None = None
    sent_at: datetime | None = Field(default=None, sa_column=_ts())


class BehaviorEvent(SQLModel, table=True):
    __tablename__ = "behavior_event"
    id: int | None = Field(default=None, sa_column=Column(BigInteger, primary_key=True, autoincrement=True))
    send_id: str | None = Field(default=None, foreign_key="email_send.id")
    customer_id: str | None = Field(default=None, foreign_key="customer.id")
    event_type: str
    event_detail: str | None = None
    occurred_at: datetime | None = Field(default=None, sa_column=_ts())
