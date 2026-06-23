"""발송·추적 데이터 접근 계층 (단일 진입점).

DATABASE_URL 이 있으면 Postgres, 없으면 기존 sqlite(tracking_log.db) + landing/*.json.
send.py(쓰기)와 tracking_server.py(읽기/쓰기)가 공유. 두 모드의 컬럼명이 달라(전체 분기) —
sqlite: email_send_log/behavior_event_log/sender(+landing 파일), PG: email_send/behavior_event/sender/generated_content/customer.

PG 의존성(sqlalchemy)은 PG 모드에서만 lazy import → sqlite 데모는 추가 설치 불필요.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).parent
SQLITE_DB = HERE / "tracking_log.db"
LANDING_DIR = HERE / "landing"

import os

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

# sqlite 테이블 보장용 (init_db.py 와 동일 스키마)
_SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS sender (
    sender_id TEXT PRIMARY KEY, name TEXT, email TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS email_send_log (
    send_id TEXT PRIMARY KEY, people_id TEXT, sender_id TEXT, archetype TEXT,
    subject TEXT, to_email TEXT, sent_at TEXT, status TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS behavior_event_log (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT, send_id TEXT, people_id TEXT,
    event_type TEXT, event_detail TEXT, occurred_at TEXT);
"""

_LANDING_KEYS = ("company", "contact_name", "matched_product", "matched_curriculum",
                 "topic", "cta", "archetype", "chatbot_context", "chatbot_tree", "subject")


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


# ── Postgres 엔진 (lazy) ──────────────────────────────────────────────────
_engine = None
_tried = False


def _pg():
    global _engine, _tried
    if _tried:
        return _engine
    _tried = True
    if not DATABASE_URL:
        return None
    try:
        from sqlalchemy import create_engine

        url = DATABASE_URL
        if url.startswith("postgres://"):
            url = "postgresql+psycopg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://") and "+psycopg" not in url:
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        _engine = create_engine(url, pool_pre_ping=True)
    except Exception as e:
        print(f"[store] PG 엔진 초기화 실패 → sqlite fallback: {e}", file=sys.stderr)
        _engine = None
    return _engine


def pg_enabled() -> bool:
    return _pg() is not None


def _sql(s: str):
    from sqlalchemy import text

    return text(s)


# ── sqlite 헬퍼 ───────────────────────────────────────────────────────────
def _scon() -> sqlite3.Connection:
    con = sqlite3.connect(SQLITE_DB)
    con.row_factory = sqlite3.Row
    con.executescript(_SQLITE_SCHEMA)  # 없으면 생성(IF NOT EXISTS)
    return con


def _customer_exists(conn, pid: str | None) -> bool:
    if not pid:
        return False
    return conn.execute(_sql("SELECT 1 FROM customer WHERE id=:id"), {"id": pid}).first() is not None


# ── 발송자 ────────────────────────────────────────────────────────────────
def get_sender(sender_id: str | None = None) -> dict | None:
    if pg_enabled():
        with _pg().connect() as c:
            if sender_id:
                r = c.execute(_sql("SELECT * FROM sender WHERE id=:i"), {"i": sender_id}).mappings().first()
            else:
                r = c.execute(_sql("SELECT * FROM sender ORDER BY created_at DESC LIMIT 1")).mappings().first()
            return dict(r) if r else None
    con = _scon()
    if sender_id:
        row = con.execute("SELECT * FROM sender WHERE sender_id=?", (sender_id,)).fetchone()
    else:
        row = con.execute("SELECT * FROM sender ORDER BY created_at DESC LIMIT 1").fetchone()
    con.close()
    if not row:
        return None
    d = dict(row)
    d["sender_id"] = d.get("sender_id")  # sqlite 키 그대로
    return d


def ensure_default_sender(name: str, email: str) -> str:
    """발송자 미등록 시 기본 발송자 자동 등록. sender_id(=PG는 id) 반환."""
    existing = get_sender()
    if existing:
        return existing.get("id") or existing.get("sender_id")
    sid = "SENDER-" + uuid.uuid4().hex[:8]
    if pg_enabled():
        with _pg().begin() as c:
            c.execute(_sql("INSERT INTO sender(id,name,email,created_at) VALUES(:i,:n,:e,now())"),
                      {"i": sid, "n": name, "e": email})
    else:
        con = _scon()
        con.execute("INSERT INTO sender(sender_id,name,email,created_at) VALUES(?,?,?,?)",
                    (sid, name, email, _now()))
        con.commit()
        con.close()
    return sid


# ── 발송 기록 ─────────────────────────────────────────────────────────────
def record_send(send_id: str, item: dict, sender_id: str, status: str, detail: str = "") -> None:
    if pg_enabled():
        with _pg().begin() as c:
            cid = item.get("people_id") if _customer_exists(c, item.get("people_id")) else None
            c.execute(_sql(
                "INSERT INTO email_send(id,customer_id,sender_id,archetype,subject,to_email,status,detail,sent_at)"
                " VALUES(:id,:cid,:sid,:a,:sub,:to,:st,:d,now())"),
                {"id": send_id, "cid": cid, "sid": sender_id, "a": item.get("archetype"),
                 "sub": item.get("subject"), "to": item.get("to_email"), "st": status, "d": detail})
        return
    con = _scon()
    con.execute(
        "INSERT INTO email_send_log(send_id,people_id,sender_id,archetype,subject,to_email,sent_at,status,detail)"
        " VALUES(?,?,?,?,?,?,?,?,?)",
        (send_id, item.get("people_id"), sender_id, item.get("archetype"), item.get("subject"),
         item.get("to_email"), _now(), status, detail))
    con.commit()
    con.close()


# ── 랜딩 콘텐츠 (CTA 클릭 시 /landing 이 렌더) ─────────────────────────────
def save_landing(send_id: str, item: dict) -> None:
    if pg_enabled():
        gc_id = uuid.uuid4()
        with _pg().begin() as c:
            cid = item.get("people_id") if _customer_exists(c, item.get("people_id")) else None
            c.execute(_sql(
                "INSERT INTO generated_content(id,customer_id,archetype,subject,cta,chatbot_context,"
                "matched_product,matched_curriculum,topic,created_at)"
                " VALUES(:id,:cid,:a,:sub,:cta,:ctx,:p,:cur,:t,now())"),
                {"id": gc_id, "cid": cid, "a": item.get("archetype"), "sub": item.get("subject"),
                 "cta": item.get("cta"), "ctx": item.get("chatbot_context"),
                 "p": item.get("matched_product"), "cur": item.get("matched_curriculum"), "t": item.get("topic")})
            c.execute(_sql("UPDATE email_send SET content_id=:gc WHERE id=:sid"), {"gc": gc_id, "sid": send_id})
        return
    LANDING_DIR.mkdir(exist_ok=True)
    payload = {"send_id": send_id, "people_id": item.get("people_id"), "email": item.get("contact_email"), **{k: item.get(k) for k in _LANDING_KEYS}}
    (LANDING_DIR / f"{send_id}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def get_landing(send_id: str) -> dict | None:
    if pg_enabled():
        with _pg().connect() as c:
            r = c.execute(_sql(
                "SELECT gc.matched_product, gc.matched_curriculum, gc.topic, gc.cta, gc.chatbot_context,"
                " gc.archetype, gc.subject, cu.name AS contact_name, cu.email AS email, o.name AS company"
                " FROM email_send es"
                " LEFT JOIN generated_content gc ON gc.id = es.content_id"
                " LEFT JOIN customer cu ON cu.id = es.customer_id"
                " LEFT JOIN organization o ON o.id = cu.organization_id"
                " WHERE es.id = :sid"), {"sid": send_id}).mappings().first()
            return dict(r) if r else None
    f = LANDING_DIR / f"{send_id}.json"
    if not f.exists():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return None


# ── 행동 이벤트 ───────────────────────────────────────────────────────────
def log_event(send_id: str, event_type: str, detail: str = "") -> None:
    if pg_enabled():
        with _pg().begin() as c:
            row = c.execute(_sql("SELECT customer_id FROM email_send WHERE id=:s"), {"s": send_id}).first()
            cid = row[0] if row else None
            c.execute(_sql(
                "INSERT INTO behavior_event(send_id,customer_id,event_type,event_detail,occurred_at)"
                " VALUES(:s,:c,:t,:d,now())"),
                {"s": send_id, "c": cid, "t": event_type, "d": detail[:200]})
        return
    con = _scon()
    row = con.execute("SELECT people_id FROM email_send_log WHERE send_id=?", (send_id,)).fetchone()
    pid = row["people_id"] if row else None
    con.execute("INSERT INTO behavior_event_log(send_id,people_id,event_type,event_detail,occurred_at) VALUES(?,?,?,?,?)",
                (send_id, pid, event_type, detail[:200], _now()))
    con.commit()
    con.close()


def log_chatbot(people_id: str, question: str, answer: str = "") -> str | None:
    """챗봇 질의응답을 그 사람의 최신 발송 건에 연결해 기록. send_id(없으면 None) 반환.

    event_detail 에 '질문 → 답' 을 함께 저장 (요구사항: 모든 질의응답 DB 저장)."""
    q = (question or "").strip()
    a = (answer or "").strip()
    q = (f"{q} → {a}" if a else q)[:300]
    if pg_enabled():
        with _pg().begin() as c:
            row = c.execute(_sql("SELECT id FROM email_send WHERE customer_id=:p ORDER BY sent_at DESC LIMIT 1"),
                            {"p": people_id}).first()
            send_id = row[0] if row else None
            cid = people_id if _customer_exists(c, people_id) else None
            c.execute(_sql(
                "INSERT INTO behavior_event(send_id,customer_id,event_type,event_detail,occurred_at)"
                " VALUES(:s,:c,'chatbot_query',:d,now())"), {"s": send_id, "c": cid, "d": q})
            return send_id
    con = _scon()
    row = con.execute("SELECT send_id FROM email_send_log WHERE people_id=? ORDER BY sent_at DESC LIMIT 1",
                      (people_id,)).fetchone()
    send_id = row[0] if row else None
    con.execute("INSERT INTO behavior_event_log(send_id,people_id,event_type,event_detail,occurred_at) VALUES(?,?,?,?,?)",
                (send_id, people_id, "chatbot_query", q, _now()))
    con.commit()
    con.close()
    return send_id


def events_payload() -> list[dict]:
    """4단계 행동 이력 — 발송별 + 이벤트 목록. (프론트 TrackingSend 형식)"""
    if pg_enabled():
        with _pg().connect() as c:
            sends = c.execute(_sql(
                "SELECT id AS send_id, customer_id AS people_id, archetype, subject, status"
                " FROM email_send ORDER BY sent_at DESC")).mappings().all()
            out = []
            for s in sends:
                evs = c.execute(_sql(
                    "SELECT event_type, event_detail, occurred_at FROM behavior_event"
                    " WHERE send_id=:s ORDER BY occurred_at"), {"s": s["send_id"]}).mappings().all()
                d = dict(s)
                d["occurred_at"] = None
                d["events"] = [{"event_type": e["event_type"], "event_detail": e["event_detail"],
                                "occurred_at": e["occurred_at"].isoformat() if e["occurred_at"] else None} for e in evs]
                out.append(d)
            return out
    con = _scon()
    sends = con.execute("SELECT * FROM email_send_log ORDER BY sent_at DESC").fetchall()
    out = []
    for s in sends:
        evs = con.execute("SELECT event_type,event_detail,occurred_at FROM behavior_event_log WHERE send_id=? ORDER BY occurred_at",
                          (s["send_id"],)).fetchall()
        out.append({"send_id": s["send_id"], "people_id": s["people_id"], "archetype": s["archetype"],
                    "subject": s["subject"], "status": s["status"], "events": [dict(e) for e in evs]})
    con.close()
    return out


# ── 피드백 루프 신호 출처 — 공통 스키마 정규화 (명세서 §5) ─────────────────
# DB event_type(4단계 UI가 쓰는 원본) → 명세 event_type. DB는 그대로 두고 여기서만 정규화한다.
_SPEC_EVENT = {
    "open": "open",
    "click": "click",
    "form_submit": "inquiry",
    "seminar_apply": "inquiry",
    "chatbot_query": "chatbot",
    "unsubscribe": "unsubscribe",
    "spam": "spam",
}


def _spec_payload(db_type: str, detail: str | None) -> dict:
    detail = detail or ""
    if db_type == "click":
        return {"block": detail or None}     # link_id('cta'/'L{n}') → 클릭 블록 귀인(§5b)
    if db_type == "chatbot_query":
        return {"text": detail}              # '질문 → 답'
    if db_type == "seminar_apply":
        return {"source": "seminar", "detail": detail} if detail else {"source": "seminar"}
    return {"detail": detail} if detail else {}


def export_raw_events(include_unknown: bool = False) -> list[dict]:
    """행동 이벤트를 명세 §5 공통 스키마로 정규화해 반환 — 피드백 루프 collector의 신호 입력.

    반환: [{contact_id, event_type, timestamp, payload}]
          event_type ∈ open / click / inquiry / chatbot / unsubscribe / spam.
    collector가 tracking_log.db를 직접 읽는 게 기본이지만, "어떤 신호를 내보내는가"의
    정규화 규칙은 신호 출처인 이 모듈에 둔다(단일 진실 출처).
    """
    def _norm(rows, id_key: str) -> list[dict]:
        out: list[dict] = []
        for r in rows:
            spec = _SPEC_EVENT.get(r["event_type"])
            if not spec:
                if not include_unknown:
                    continue
                spec = r["event_type"]
            ts = r["occurred_at"]
            out.append({
                "contact_id": r[id_key],
                "event_type": spec,
                "timestamp": ts.isoformat() if hasattr(ts, "isoformat") else ts,
                "payload": _spec_payload(r["event_type"], r["event_detail"]),
            })
        return out

    if pg_enabled():
        with _pg().connect() as c:
            rows = c.execute(_sql(
                "SELECT customer_id, event_type, event_detail, occurred_at"
                " FROM behavior_event ORDER BY occurred_at")).mappings().all()
            return _norm(rows, "customer_id")
    con = _scon()
    rows = con.execute(
        "SELECT people_id, event_type, event_detail, occurred_at"
        " FROM behavior_event_log ORDER BY occurred_at").fetchall()
    con.close()
    return _norm(rows, "people_id")


def clear_events() -> int:
    """행동 이력 초기화 — 발송/행동 로그 비움. 삭제된 발송 건수 반환."""
    if pg_enabled():
        with _pg().begin() as c:
            n = c.execute(_sql("SELECT count(*) FROM email_send")).scalar() or 0
            c.execute(_sql("DELETE FROM behavior_event"))
            c.execute(_sql("UPDATE email_send SET content_id=NULL"))
            c.execute(_sql("DELETE FROM email_send"))
        return int(n)
    con = _scon()
    n = con.execute("SELECT COUNT(*) FROM email_send_log").fetchone()[0]
    con.execute("DELETE FROM behavior_event_log")
    con.execute("DELETE FROM email_send_log")
    con.commit()
    con.close()
    return int(n)
