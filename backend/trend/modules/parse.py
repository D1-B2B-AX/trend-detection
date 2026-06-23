"""Module 2 — Parse / Normalize raw documents."""
from __future__ import annotations

import hashlib
import re

from bs4 import BeautifulSoup
from dateutil import parser as date_parser


_WS = re.compile(r"\s+")


def _clean_html(text: str) -> str:
    if not text:
        return ""
    if "<" in text and ">" in text:
        soup = BeautifulSoup(text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "aside"]):
            tag.decompose()
        text = soup.get_text(" ")
    return _WS.sub(" ", text).strip()


def _doc_id(raw: dict) -> str:
    seed = raw.get("raw_id") or raw.get("url") or raw.get("title") or ""
    if seed:
        return hashlib.sha1(seed.encode("utf-8")).hexdigest()[:16]
    return hashlib.sha1(repr(raw).encode("utf-8")).hexdigest()[:16]


def parse_documents(raw_docs: list[dict], log) -> tuple[list[dict], list[dict]]:
    """Return (parsed, dropped). Drops docs with no extractable date."""
    parsed: list[dict] = []
    dropped: list[dict] = []
    for raw in raw_docs:
        title = _clean_html(raw.get("title", ""))
        body = _clean_html(raw.get("body", ""))
        published = raw.get("published_at")
        published_iso: str | None = None
        if published:
            try:
                published_iso = date_parser.parse(published).isoformat()
            except (ValueError, TypeError):
                published_iso = None

        doc = {
            "doc_id": _doc_id(raw),
            "title": title,
            "body": body,
            "published_at": published_iso,
            "source_channel_id": raw.get("source_channel_id"),
            "url": raw.get("url"),
        }
        if not body and not title:
            dropped.append({**doc, "reason": "본문/제목 모두 비어있음"})
            continue
        if not published_iso:
            dropped.append({**doc, "reason": "발행일 추출 실패"})
            continue
        parsed.append(doc)

    log(f"정규화 완료: {len(parsed)}개 통과, {len(dropped)}개 제외")
    return parsed, dropped
