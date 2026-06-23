"""trend-detection '출력'을 content-generation 입력(trend_input.json)으로 매핑하는 순수 변환기.

※ trend 파이프라인을 재실행하지 않는다(= trend 로직 무수정·무의존). trend 대시보드/실행이
   내놓은 cycle_done trends(또는 동일 구조 JSON)를 받아 스키마만 변환한다.

사용:
  - 코드:  from trend_adapter import map_trends_to_input
           payload = map_trends_to_input(trends, target_tags_by_trend)   # trends=cycle_done의 trends
  - CLI:   python trend_adapter.py trends_export.json   # 파일을 읽어 data/trend_input.json 생성
"""
import datetime as dt
import hashlib
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(_HERE, "data", "trend_input.json")


def _evidence(ev_list):
    out = []
    for e in (ev_list or [])[:3]:
        if not isinstance(e, dict):
            continue
        out.append({
            "title": e.get("title") or e.get("source") or "근거자료",
            "source": e.get("source") or e.get("channel") or e.get("channel_name") or "",
            "url": e.get("url") or "",
            "published": e.get("published_at") or e.get("published") or "",
        })
    return out


def _flatten(tags):
    if isinstance(tags, dict):  # {discipline:[],industry:[]} → 평탄화
        return [s for v in tags.values() for s in (v or [])]
    return list(tags or [])


def map_trends_to_input(trends, target_tags_by_trend=None, default_tags=None) -> dict:
    """cycle_done trends([{topic, keywords, evidence, priority, ...}]) → trend_input 페이로드.

    target_tags_by_trend: {topic 또는 trend_id: [슬러그,...]} 우선.
    default_tags: 위가 없을 때 모든 trend에 적용(보통 trend 실행에 쓴 cycle target_tags).
    cycle_done trends 는 trend별 태그가 없으므로, 실행 태그를 default_tags로 넘기는 게 일반적.
    """
    tmap = target_tags_by_trend or {}
    default_tags = _flatten(default_tags)
    entries = []
    for t in trends or []:
        topic = (t.get("topic") or t.get("keyword") or "").strip()
        if not topic:
            continue
        tid = t.get("trend_id") or ("TRD-" + hashlib.sha1(topic.encode("utf-8")).hexdigest()[:8])
        tags = tmap.get(topic) or tmap.get(tid) or _flatten(t.get("target_tags") or t.get("tags")) or default_tags
        kws = [k for k in (t.get("keywords") or []) if k]
        entries.append({
            "trend_id": tid,
            "keyword": topic,
            "target_tags": list(dict.fromkeys(tags)),
            "summary": t.get("summary") or (topic + (" — " + ", ".join(kws[:5]) if kws else "")),
            "evidence": _evidence(t.get("evidence")),
        })
    return {"generated_at": dt.datetime.now().isoformat(timespec="seconds"), "trends": entries}


def write_trend_input(trends, target_tags_by_trend=None, default_tags=None) -> int:
    payload = map_trends_to_input(trends, target_tags_by_trend, default_tags)
    if not payload["trends"]:
        return 0
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return len(payload["trends"])


def main():
    if len(sys.argv) < 2:
        print("usage: python trend_adapter.py <trends_export.json>  ({trends:[...], target_tags:{...}} 형식)")
        sys.exit(1)
    data = json.load(open(sys.argv[1], encoding="utf-8"))
    trends = data.get("trends") if isinstance(data, dict) else data
    default_tags = data.get("target_tags") if isinstance(data, dict) else None
    n = write_trend_input(trends, default_tags=default_tags)
    print(f"trend_input.json 갱신 — {n}개 trend" if n else "매핑된 trend 0건 — 기존 trend_input.json 보존")


if __name__ == "__main__":
    main()
