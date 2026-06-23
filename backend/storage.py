"""Shared JSON persistence helpers + cross-module data (people, organizations).

Module-specific loaders live in their own package:
  - trend/storage.py   (channels, tags, mock docs, topic filter)
  - content/storage.py (curriculum, sample interests, prompts)
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"


def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _write_json(path: Path, data: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load_people() -> list[dict]:
    """Shared sample target records (Salesmap people, slim). Used by the content module.

    DATABASE_URL 이 설정돼 있으면 Postgres(customer.raw)에서, 아니면 people.json 에서 읽는다.
    DB 경로가 비거나 실패하면 JSON 으로 fallback.
    """
    try:
        from db import db_enabled

        if db_enabled():
            from db.repo import load_people_db

            data = load_people_db()
            if data:
                return data
    except Exception:
        pass
    return _read_json(DATA_DIR / "people.json")["people"]


def load_organizations() -> list[dict]:
    """Shared org records — join target via people.organizationId. (DB → JSON fallback)"""
    try:
        from db import db_enabled

        if db_enabled():
            from db.repo import load_organizations_db

            data = load_organizations_db()
            if data:
                return data
    except Exception:
        pass
    return _read_json(DATA_DIR / "organizations.json")["organizations"]
