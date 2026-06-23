"""선택적 Postgres 백엔드.

DATABASE_URL 이 있으면 Postgres 엔진을 만들고, 없거나 초기화에 실패하면 None 을 돌려준다.
호출부(storage.py / coldmail-send)는 db_enabled() 가 False 면 기존 JSON/sqlite 경로로 fallback.
→ 로컬 데모는 DATABASE_URL 없이 그대로 동작하고, 배포/도커에선 Postgres 를 쓴다.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
SCHEMA_SQL = Path(__file__).parent / "schema.sql"

_engine = None
_tried = False


def _normalize(url: str) -> str:
    """SQLAlchemy(psycopg3) 드라이버 명시. Render 는 postgres:// 형태로 줌."""
    if url.startswith(("postgresql+psycopg://", "postgresql+psycopg2://")):
        return url
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def get_engine():
    global _engine, _tried
    if _tried:
        return _engine
    _tried = True
    if not DATABASE_URL:
        return None
    try:
        from sqlmodel import create_engine

        _engine = create_engine(_normalize(DATABASE_URL), pool_pre_ping=True)
    except Exception as e:  # 드라이버 미설치/URL 오류 등 → fallback
        print(f"[db] 엔진 초기화 실패 → JSON/sqlite fallback 사용: {e}", file=sys.stderr)
        _engine = None
    return _engine


def db_enabled() -> bool:
    """Postgres 사용 가능 여부. False 면 호출부가 기존 경로로 fallback."""
    return get_engine() is not None


def session():
    """SQLModel Session 컨텍스트. db_enabled() 가 True 일 때만 호출할 것."""
    from sqlmodel import Session

    return Session(get_engine())


def _statements(sql: str) -> list[str]:
    """schema.sql → 실행 가능한 문장 목록. 인라인/블록 '--' 주석 제거 후 ';' 분리."""
    cleaned = []
    for line in sql.splitlines():
        i = line.find("--")
        if i >= 0:
            line = line[:i]
        cleaned.append(line)
    return [s.strip() for s in "\n".join(cleaned).split(";") if s.strip()]


def init_schema() -> bool:
    """customer 테이블이 없으면 schema.sql 을 실행해 전체 테이블 생성. 생성했으면 True."""
    eng = get_engine()
    if eng is None:
        return False
    from sqlalchemy import inspect, text

    if inspect(eng).has_table("customer"):
        return False
    stmts = _statements(SCHEMA_SQL.read_text(encoding="utf-8"))
    with eng.begin() as c:
        for st in stmts:
            c.execute(text(st))
    return True

