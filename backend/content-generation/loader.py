"""Stage 0 — 입력 로드 + 스키마 검증 (명세서 §4)."""
import json
import os


def _load(data_dir: str, fname: str, key: str):
    path = os.path.join(data_dir, fname)
    if not os.path.exists(path):
        raise FileNotFoundError(f"입력 파일 없음: {path}")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or key not in data:
        raise ValueError(f"{fname}: 필수 키 '{key}' 없음 (스키마 확인)")
    return data[key]


def load_inputs(data_dir: str) -> dict:
    """4개 입력을 읽고 검증, send_log를 {contact_id: 최신 sent_at}로 인덱싱."""
    trends = _load(data_dir, "trend_input.json", "trends")
    contacts = _load(data_dir, "contacts.json", "contacts")
    references = _load(data_dir, "references.json", "references")
    logs = _load(data_dir, "send_log.json", "logs")

    send_index: dict[str, str] = {}
    for log in logs:
        cid, sent = log.get("contact_id"), log.get("sent_at")
        if not cid or not sent:
            continue
        if cid not in send_index or sent > send_index[cid]:
            send_index[cid] = sent

    if not contacts:
        raise ValueError("contacts.json 비어있음")
    if not trends:
        raise ValueError("trend_input.json 비어있음")
    return {"trends": trends, "contacts": contacts, "references": references, "send_index": send_index}
