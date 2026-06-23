"""JSON-backed persistence for the trend module (channels, tags, mock docs, topic filter)."""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

from storage import _read_json, _write_json  # shared JSON helpers

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
STORAGE_DIR = BASE_DIR / "storage_state"
STORAGE_DIR.mkdir(exist_ok=True)

_LOCK = threading.RLock()


def _live_path() -> Path:
    return STORAGE_DIR / "channels.json"


def load_channels() -> list[dict]:
    """seed(data/)와 live(storage_state/)를 매번 머지해서 반환.

    seed는 진실의 원천 — channels.json이 바뀌면 채널 정의(태그·URL·메서드 등)는 즉시 반영.
    live는 두 가지를 보존:
      1) **discovered 채널** (origin != "seed", 보통 Module 4가 발견한 신규 채널)
      2) seed 채널의 **runtime state** (`last_fetched_at`, `performance_history`)

    이 머지 패턴이 없으면 — 이전 storage_state/channels.json이 한 번 만들어진 다음에는
    seed 업데이트가 절대 live에 반영되지 않아서, 다른 PC/오래된 환경에서 채널 매핑이
    옛 ID(예: hrd-manager)에 묶여 새 tags.json(hrd/hr/...)과 매칭이 0이 됨.
    """
    with _LOCK:
        seed = _read_json(DATA_DIR / "channels.json")
        live_path = _live_path()
        live_by_id: dict[str, dict] = {}
        if live_path.exists():
            try:
                existing = _read_json(live_path)
                if isinstance(existing, list):
                    live_by_id = {c["channel_id"]: c for c in existing if isinstance(c, dict) and c.get("channel_id")}
            except Exception:
                live_by_id = {}

        seed_ids = {c["channel_id"] for c in seed if isinstance(c, dict) and c.get("channel_id")}

        # seed 채널: 정의는 seed에서, runtime state만 live에서 복사
        for sch in seed:
            live_ch = live_by_id.get(sch["channel_id"])
            if not live_ch:
                continue
            if live_ch.get("last_fetched_at"):
                sch["last_fetched_at"] = live_ch["last_fetched_at"]
            if live_ch.get("performance_history"):
                sch["performance_history"] = live_ch["performance_history"]

        # discovered 채널만 보존 — live에 있고 seed에 없고 origin이 "discovered"인 것.
        # origin이 누락된/seed인 옛 채널은 사용자가 seed에서 의도적으로 뺀 것 → drop.
        discovered = [
            c for cid, c in live_by_id.items()
            if cid not in seed_ids and (c.get("origin") == "discovered")
        ]

        merged = seed + discovered
        # 머지 결과를 live에 다시 써둠 — 다음 호출·save_channels 호출이 일관된 상태로 보게
        _write_json(live_path, merged)
        return merged


def save_channels(channels: list[dict]) -> None:
    """전체 채널 상태 저장 (seed 채널의 runtime state 갱신 + discovered 채널 보존)."""
    with _LOCK:
        _write_json(_live_path(), channels)


def reset_channels() -> None:
    """Live를 seed로 강제 리셋 — discovered 채널·runtime state 전부 삭제."""
    with _LOCK:
        seed = _read_json(DATA_DIR / "channels.json")
        _write_json(_live_path(), seed)


def load_tags() -> dict:
    return _read_json(DATA_DIR / "tags.json")


def load_mock_docs() -> list[dict]:
    return _read_json(DATA_DIR / "mock_docs.json")


def load_topic_filter() -> dict:
    """Global domain gate (education/HRD keywords). Returns {} if file missing."""
    path = DATA_DIR / "topic_filter.json"
    if not path.exists():
        return {}
    return _read_json(path)
