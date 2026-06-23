"""tracking_log.db 초기화 — 3개 테이블 생성 (최초 1회).

원본 Salesmap DB는 읽기 전용. 발송·추적 결과는 이 별도 DB에만 적재한다.
"""
import sqlite3
from pathlib import Path

DB = Path(__file__).parent / "tracking_log.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS sender (
    sender_id  TEXT PRIMARY KEY,
    name       TEXT,
    email      TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS email_send_log (
    send_id    TEXT PRIMARY KEY,
    people_id  TEXT,
    sender_id  TEXT,
    archetype  TEXT,
    subject    TEXT,
    to_email   TEXT,
    sent_at    TEXT,
    status     TEXT,          -- sent | failed | excluded
    detail     TEXT           -- 실패/제외 사유
);

CREATE TABLE IF NOT EXISTS behavior_event_log (
    event_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    send_id      TEXT,
    people_id    TEXT,
    event_type   TEXT,        -- open | click | form_submit | seminar_apply
    event_detail TEXT,
    occurred_at  TEXT
);
"""


def main() -> None:
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    con.commit()
    con.close()
    print(f"초기화 완료: {DB} (sender, email_send_log, behavior_event_log)")


if __name__ == "__main__":
    main()
