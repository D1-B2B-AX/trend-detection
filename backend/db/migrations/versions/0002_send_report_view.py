"""발송 현황 뷰 v_send_report (이름·회사·제목·행동 집계)

Revision ID: 0002_send_report_view
Revises: 0001_initial
Create Date: 2026-05-25
"""
from alembic import op

revision = "0002_send_report_view"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

VIEW = """
CREATE OR REPLACE VIEW v_send_report AS
SELECT es.id AS send_id, es.customer_id, cu.name AS name, o.name AS company,
       es.subject, es.archetype, es.status, es.to_email, es.sent_at,
       count(be.*) FILTER (WHERE be.event_type = 'open')          AS opens,
       count(be.*) FILTER (WHERE be.event_type = 'click')         AS clicks,
       count(be.*) FILTER (WHERE be.event_type = 'form_submit')   AS form_submits,
       count(be.*) FILTER (WHERE be.event_type = 'chatbot_query') AS chatbot_queries,
       max(be.occurred_at) AS last_activity_at
FROM email_send es
LEFT JOIN customer cu       ON cu.id = es.customer_id
LEFT JOIN organization o    ON o.id = cu.organization_id
LEFT JOIN behavior_event be ON be.send_id = es.id
GROUP BY es.id, cu.name, o.name
"""


def upgrade() -> None:
    op.execute(VIEW)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS v_send_report")
