"""initial schema — schema.sql 실행 (단일 스키마 원본)

Revision ID: 0001_initial
Revises:
Create Date: 2026-05-25
"""
from pathlib import Path

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

# backend/db/schema.sql (versions/0001_initial.py → parents[2] = db)
SCHEMA_SQL = Path(__file__).resolve().parents[2] / "schema.sql"

_TABLES = [
    "behavior_event", "email_send", "sender", "generated_content",
    "target_recommendation", "trend", "cycle", "customer", "organization",
]


def _statements(sql: str) -> list[str]:
    cleaned = []
    for line in sql.splitlines():
        i = line.find("--")
        if i >= 0:
            line = line[:i]
        cleaned.append(line)
    return [s.strip() for s in "\n".join(cleaned).split(";") if s.strip()]


def upgrade() -> None:
    for st in _statements(SCHEMA_SQL.read_text(encoding="utf-8")):
        op.execute(st)


def downgrade() -> None:
    for t in _TABLES:
        op.execute(f"DROP TABLE IF EXISTS {t} CASCADE")
