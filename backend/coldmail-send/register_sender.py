"""발송자(담당자) 등록 — 최초 1회.

  python register_sender.py "홍길동" "hong@day1company.co.kr"
"""
import datetime as dt
import sqlite3
import sys
import uuid
from pathlib import Path

DB = Path(__file__).parent / "tracking_log.db"


def main() -> None:
    if len(sys.argv) < 3:
        print('usage: python register_sender.py "<이름>" "<이메일>"')
        sys.exit(1)
    name, email = sys.argv[1], sys.argv[2]
    sender_id = "SENDER-" + uuid.uuid4().hex[:8]
    con = sqlite3.connect(DB)
    con.execute(
        "INSERT INTO sender(sender_id, name, email, created_at) VALUES(?,?,?,?)",
        (sender_id, name, email, dt.datetime.now().isoformat(timespec="seconds")),
    )
    con.commit()
    con.close()
    print(f"등록 완료: {sender_id} · {name} <{email}>")


if __name__ == "__main__":
    main()
