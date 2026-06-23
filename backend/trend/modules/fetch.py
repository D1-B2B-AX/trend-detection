"""Module 1 — Fetch. RSS / API / crawl with mock fallback."""
from __future__ import annotations

import datetime as dt
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Iterator
from urllib.parse import quote, urljoin, urlparse

import feedparser
import httpx
import trafilatura
from bs4 import BeautifulSoup
from dateutil import parser as date_parser

from trend.storage import load_mock_docs, load_topic_filter


_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}


def _http_get(url: str, timeout: float = 8.0, max_retries: int = 1) -> httpx.Response:
    """httpx.get with browser-like headers and a single 429/timeout retry."""
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            r = httpx.get(url, timeout=timeout, follow_redirects=True, headers=_BROWSER_HEADERS)
            r.raise_for_status()
            return r
        except httpx.HTTPStatusError as e:
            # Retry once on rate limit; let everything else bubble.
            if e.response.status_code in (429, 503) and attempt < max_retries:
                time.sleep(1.5 * (attempt + 1))
                last_exc = e
                continue
            raise
        except (httpx.TimeoutException, httpx.ConnectError) as e:
            if attempt < max_retries:
                time.sleep(0.5)
                last_exc = e
                continue
            raise
    if last_exc:
        raise last_exc
    raise RuntimeError("unreachable")


_TOPIC_FILTER_CACHE: dict | None = None


def _topic_filter() -> dict:
    global _TOPIC_FILTER_CACHE
    if _TOPIC_FILTER_CACHE is None:
        _TOPIC_FILTER_CACHE = load_topic_filter() or {}
    return _TOPIC_FILTER_CACHE


def _passes_topic_gate(title: str, body: str, *, min_body_hits: int | None = None) -> bool:
    """Global education/HRD domain gate.

    3단 게이트:
      1) 제목 블랙리스트 — 'XX 수상', '인사발령', 'MOU 체결' 같은 PR/공지성 신호어가
         제목에 있으면 즉시 드롭 (본문에 HRD 키워드 있어도 의미 없음).
      2) 제목 화이트리스트 매칭 — HRD 키워드가 제목에 있으면 즉시 통과 (강한 신호).
      3) 본문 매칭 — 그 외엔 본문에 HRD 키워드가 N회(기본 2) 이상 등장해야 통과.

    min_body_hits: 채널별로 더 엄격하게 적용할 때 override. 예: 네이버 블로그는
    본문 자체가 짧고 노이즈 많아서 채널 정의에 `topic_gate_min_body_hits: 3` 설정 →
    호출부가 그 값을 여기로 전달.
    """
    cfg = _topic_filter()
    title_lower = (title or "").lower()
    body_lower = (body or "").lower()

    # 1) 제목 블랙리스트
    excludes = cfg.get("must_not_match_in_title") or []
    if excludes and any(ex.lower() in title_lower for ex in excludes):
        return False

    keywords = cfg.get("must_match_any") or []
    if not keywords:
        return True

    # 2) 제목에 HRD 키워드 → 즉시 통과
    if any(kw.lower() in title_lower for kw in keywords):
        return True

    # 3) 본문 키워드 빈도 — 채널 override 우선, 없으면 global 기본
    if min_body_hits is not None:
        threshold = min_body_hits
    else:
        threshold = int(cfg.get("topic_gate_min_body_hits") or 2)
    total_hits = sum(body_lower.count(kw.lower()) for kw in keywords)
    return total_hits >= threshold


def _default_search_queries() -> list[str]:
    return list(_topic_filter().get("default_search_queries") or ["교육"])


def _discipline_search_queries(target_tags: dict[str, list[str]]) -> list[str]:
    """담당업무(직군) 선택을 네이버 검색 쿼리 리스트로 변환.

    네이버 뉴스 수집의 1단계 — 사용자가 고른 담당업무에 매핑된 쿼리들을 합쳐서 반환.
    여러 담당업무 선택 시 중복 제거하며 순서대로 누적. 미선택이면 빈 리스트 → 호출부가
    default_search_queries로 폴백.
    """
    disciplines = target_tags.get("discipline") or []
    if not disciplines:
        return []
    mapping = _topic_filter().get("discipline_search_queries") or {}
    out: list[str] = []
    seen: set[str] = set()
    for slug in disciplines:
        for q in mapping.get(slug, []):
            if q and q not in seen:
                seen.add(q)
                out.append(q)
    return out


def _industry_keyword_filter(target_tags: dict[str, list[str]]) -> list[str]:
    """산업군 선택을 사후 필터 키워드 리스트로 변환 (네이버 뉴스 2단계).

    Naver 응답 article의 title+body에 이 키워드 중 하나라도 들어 있어야 통과.
    산업군 미선택이면 [] → 사후 필터 비활성(모두 통과).
    """
    industries = target_tags.get("industry") or []
    if not industries:
        return []
    mapping = _topic_filter().get("industry_keyword_filter") or {}
    out: list[str] = []
    seen: set[str] = set()
    for slug in industries:
        for kw in mapping.get(slug, []):
            if kw and kw not in seen:
                seen.add(kw)
                out.append(kw)
    return out


def _passes_industry_filter(title: str, body: str, industry_keywords: list[str]) -> bool:
    """산업군 키워드 사후 필터. 키워드가 비어있으면 필터 비활성(모두 통과)."""
    if not industry_keywords:
        return True
    text = f"{title or ''} {body or ''}".lower()
    return any(kw.lower() in text for kw in industry_keywords)


def _passes_strict_keywords(title: str, body: str, strict_kws: list[str]) -> bool:
    """채널별 strict_keywords 필터 — 채널이 자체적으로 강한 필터링 필요할 때.

    예: 스파르타코딩 블로그는 개인용 코딩 강의 글이 섞여 있어, 채널 차원에서
    '기업교육 / AX' 류 키워드를 강제하지 않으면 노이즈가 많음.
    strict_kws가 비어있으면 필터 비활성, 아니면 title 또는 body에 키워드 1개 이상 매칭 필요.
    """
    if not strict_kws:
        return True
    text = f"{title or ''} {body or ''}".lower()
    return any(kw.lower() in text for kw in strict_kws)


def _filter_by_tags(channels: list[dict], target_tags: dict[str, list[str]]) -> list[dict]:
    """채널 필터 — 사용자 선택(담당업무·산업군)에 따라 채널 추리기.

    규칙:
      - 둘 다 선택 안 함: 전체 통과
      - 담당업무만 선택: 그 담당업무 매칭 채널 + 공통 채널 통과
      - 산업군만 선택: **공통 채널만** 통과 (specialized 채널은 자기 담당업무 선택돼야 등장)
      - 둘 다 선택: 담당업무 매치 + 산업군 매치 둘 다 충족해야 통과
        (산업군 태그가 빈 채널은 industry-agnostic → 산업군 필터 자동 통과)

    `category: "common"` 플래그가 공통 채널 표식.
    """
    disc = set(target_tags.get("discipline", []))
    ind = set(target_tags.get("industry", []))
    if not disc and not ind:
        return channels

    out: list[dict] = []
    for ch in channels:
        ch_disc = set(ch["tags"].get("discipline", []))
        ch_ind = set(ch["tags"].get("industry", []))
        is_common = ch.get("category") == "common"

        # 담당업무 기준 통과 여부
        if disc:
            disc_keep = is_common or bool(ch_disc & disc)
        elif ind:
            # 산업군만 선택된 경우 — 공통 채널만
            disc_keep = is_common
        else:
            disc_keep = True

        # 산업군 기준 통과 여부 (있을 때만 적용)
        if ind:
            # 채널 industry 태그가 비어있으면 industry-agnostic → 통과
            ind_keep = bool(ch_ind & ind) or not ch_ind
        else:
            ind_keep = True

        if disc_keep and ind_keep:
            out.append(ch)
    return out


def _sort_by_weight(channels: list[dict]) -> list[dict]:
    return sorted(channels, key=lambda c: c.get("weight", 0.0), reverse=True)


def fetch_mock(
    channels: list[dict],
    target_tags: dict[str, list[str]],
    max_total: int,
    log,
) -> tuple[list[dict], list[dict]]:
    """Pull pre-collected mock docs for the relevant channels."""
    selected = _sort_by_weight(_filter_by_tags(channels, target_tags))
    selected_ids = {c["channel_id"] for c in selected}
    per_channel_multiplier = float(os.getenv("MOCK_FETCH_CAP_MULTIPLIER", "20"))
    log(f"대상 채널 {len(selected)}개로 좁힘 (태그 매칭).")
    docs = load_mock_docs()
    raw: list[dict] = []
    per_channel: dict[str, int] = {}
    topic_dropped = 0
    for d in docs:
        if d["source_channel_id"] not in selected_ids:
            continue
        # Per-channel cap rough — higher weight gets more slots.
        ch = next((c for c in selected if c["channel_id"] == d["source_channel_id"]), None)
        cap = max(1, int(round((ch.get("weight", 0.5) if ch else 0.5) * per_channel_multiplier)))
        if per_channel.get(d["source_channel_id"], 0) >= cap:
            continue
        if not _passes_topic_gate(d.get("title", ""), d.get("body", "")):
            topic_dropped += 1
            continue
        per_channel[d["source_channel_id"]] = per_channel.get(d["source_channel_id"], 0) + 1
        raw.append(
            {
                "raw_id": d["doc_id"],
                "title": d["title"],
                "body": d["body"],
                "published_at": d.get("published_at"),
                "source_channel_id": d["source_channel_id"],
                "url": d.get("url"),
            }
        )
        if len(raw) >= max_total:
            break
    if topic_dropped:
        log(f"교육 게이트에서 {topic_dropped}개 mock 문서 제외.")
    log(f"총 {len(raw)}개 raw 문서 확보 (사이클 상한 {max_total}).")
    return raw, selected


def _linkedin_cache_path():
    from pathlib import Path

    # backend/trend/modules/fetch.py → parents[2] = backend
    return Path(__file__).resolve().parents[2] / "linkedin_crawler" / "linkedin_posts_cache.json"


def _fetch_from_linkedin_cache(
    ch: dict,
    cap: int,
    seen_ids: set[str],
    log,
    *,
    target_tags: dict[str, list[str]] | None = None,
) -> list[dict]:
    """linkedin_crawler 가 사전 수집·캐시한 LinkedIn 포스트를 trend 문서로 읽어들인다.

    캐시 생성: `python linkedin_crawler/collect_to_cache.py` (headed 로그인 1회, 또는 --mock).
    캐시 포스트는 수집 시 discipline/industry 슬러그로 태깅돼 있어, 사이클이 고른
    target_tags 에 해당하는 세그먼트만 흘려보낸다(태그마다 검색단위가 다른 효과).
    캐시가 없으면 빈 결과 — 사이클은 다른 채널로 계속 진행(크래시 없음).
    이후 단계(parse → LLM 태깅 → 집계 → discover)는 다른 채널 문서와 동일하게 처리된다.
    """
    import hashlib
    import json

    path = _linkedin_cache_path()
    if not path.exists():
        log("    LinkedIn(크롤러 캐시) 스킵 — 캐시 없음. `python linkedin_crawler/collect_to_cache.py` 로 먼저 수집하세요.")
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        log(f"    LinkedIn 캐시 읽기 실패: {type(e).__name__}")
        return []
    posts = data.get("posts") if isinstance(data, dict) else data
    if not posts:
        log("    LinkedIn 캐시 비어있음.")
        return []
    collected_at = data.get("collected_at", "?") if isinstance(data, dict) else "?"

    sel_disc = set((target_tags or {}).get("discipline") or [])
    sel_ind = set((target_tags or {}).get("industry") or [])
    log(f"    LinkedIn 캐시 {len(posts)}건 로드 (수집 {collected_at}) — 태그 필터 disc={sorted(sel_disc)} ind={sorted(sel_ind)}.")

    min_body_hits_override = ch.get("topic_gate_min_body_hits")
    out: list[dict] = []
    seen_titles: set[str] = set()
    dropped = {"tag": 0, "topic_gate": 0}
    for p in posts:
        content = (p.get("content") or "").strip()
        if len(content) < 40:
            continue
        # 태그별 세그먼트 필터 — 포스트가 수집된 태그(슬러그)가 사이클 선택과 겹칠 때만.
        # 스탬프가 없는(구버전/일반) 포스트는 보존한다.
        p_disc = set(p.get("disciplines") or [])
        p_ind = set(p.get("industries") or [])
        if (sel_disc or sel_ind) and (p_disc or p_ind):
            if not ((sel_disc & p_disc) or (sel_ind & p_ind)):
                dropped["tag"] += 1
                continue
        first_line = next((ln.strip() for ln in content.splitlines() if ln.strip()), content)
        title = (first_line[:80] + "…") if len(first_line) > 80 else first_line
        body = content
        rid = p.get("url") or f"licache_{p.get('id') or hashlib.sha1(content.encode('utf-8')).hexdigest()[:12]}"
        if rid in seen_ids:
            continue
        if not _passes_topic_gate(title, body, min_body_hits=min_body_hits_override):
            dropped["topic_gate"] += 1
            continue
        tkey = title.strip().lower()
        if tkey and tkey in seen_titles:
            continue
        seen_titles.add(tkey)
        seen_ids.add(rid)
        out.append(
            {
                "raw_id": rid,
                "title": title or "(LinkedIn 게시글)",
                "body": body,
                "published_at": p.get("published_at"),
                "source_channel_id": ch["channel_id"],
                "url": p.get("url"),
            }
        )
        if len(out) >= cap:
            break
    if dropped["tag"] or dropped["topic_gate"]:
        log(f"    필터 제외 — 태그 세그먼트 {dropped['tag']}, 교육게이트 {dropped['topic_gate']}.")
    return out


def _fetch_one_channel(ch: dict, cap: int, target_tags: dict[str, list[str]], log, idx: int) -> dict:
    """채널 1개를 독립적으로 수집한다 (스레드풀에서 병렬 실행).

    `log`는 (스레드 안전한) 공유 싱크라 진행 상황을 실시간 스트리밍한다.
    모든 로그에 [에이전트N·채널명] 프리픽스를 달아 어느 워커가 어느 채널을
    탐색 중인지 식별 가능하게 한다. 반환: {channel_id, results, newest_iso}.
    """
    tag = f"[에이전트{idx}·{ch['name']}]"

    def clog(m: object) -> None:
        log(f"{tag} {str(m).strip()}")

    seen_ids: set[str] = set()
    rss_url = ch.get("rss_url")
    method = ch.get("fetch_method")
    search_tpl = ch.get("search_url_template")
    t0 = time.time()
    clog(f"▶ 수집 시작 (방식 {method or 'rss'}, 상한 {cap})")

    def done(results: list[dict], newest_iso: str | None = None) -> dict:
        clog(f"■ 완료 — {len(results)}개 수집 ({time.time() - t0:.1f}s)")
        return {"channel_id": ch["channel_id"], "results": results, "newest_iso": newest_iso}

    # --- Naver News API mode: 담당업무 쿼리 → 검색 → 산업군 키워드 사후필터 ---
    if method == "naver_news":
        discipline_queries = _discipline_search_queries(target_tags)
        queries = ch.get("search_queries") or discipline_queries or _default_search_queries()
        query_src = "채널 지정" if ch.get("search_queries") else ("담당업무 매핑" if discipline_queries else "기본")
        industry_filter_kws = _industry_keyword_filter(target_tags)
        filter_note = f" / 산업군 사후필터 {len(industry_filter_kws)}개 키워드" if industry_filter_kws else ""
        clog(f"Naver 검색 — 쿼리 출처 '{query_src}' {queries}{filter_note}")
        return done(_fetch_from_naver_news(ch, queries, cap, seen_ids, clog, industry_filter=industry_filter_kws))

    # --- Google News RSS: 검색 기반 RSS feed (인증 불필요) -------------------
    if method == "google_news":
        discipline_queries = _discipline_search_queries(target_tags)
        queries = ch.get("search_queries") or discipline_queries or _default_search_queries()
        query_src = "채널 지정" if ch.get("search_queries") else ("담당업무 매핑" if discipline_queries else "기본")
        industry_filter_kws = _industry_keyword_filter(target_tags)
        filter_note = f" / 산업군 사후필터 {len(industry_filter_kws)}개 키워드" if industry_filter_kws else ""
        clog(f"Google News 검색 — 쿼리 출처 '{query_src}' {queries}{filter_note}")
        return done(_fetch_from_google_news(ch, queries, cap, seen_ids, clog, industry_filter=industry_filter_kws))

    # --- LinkedIn 공개 게시글: Bright Data 등 외부 스크래핑 서비스 필요 -----
    if method == "linkedin":
        discipline_queries = _discipline_search_queries(target_tags)
        queries = ch.get("search_queries") or discipline_queries or _default_search_queries()
        query_src = "채널 지정" if ch.get("search_queries") else ("담당업무 매핑" if discipline_queries else "기본")
        industry_filter_kws = _industry_keyword_filter(target_tags)
        filter_note = f" / 산업군 사후필터 {len(industry_filter_kws)}개" if industry_filter_kws else ""
        clog(f"LinkedIn 검색 — 쿼리 출처 '{query_src}' {queries}{filter_note}")
        return done(_fetch_from_linkedin(ch, queries, cap, seen_ids, clog, industry_filter=industry_filter_kws))

    # --- LinkedIn (크롤러 사전수집 캐시): linkedin_crawler 가 모은 포스트를 읽음 ---
    # 모든 태그에 매칭되는 채널이지만, 캐시 포스트의 태그 스탬프로 사이클 선택 태그 세그먼트만 통과시킨다.
    if method == "linkedin_cache":
        clog("LinkedIn 크롤러 캐시 로드 (태그별 세그먼트 필터)")
        return done(_fetch_from_linkedin_cache(ch, cap, seen_ids, clog, target_tags=target_tags))

    # --- Naver Blog API mode: 동일 패턴 -------------------------------------
    if method == "naver_blog":
        discipline_queries = _discipline_search_queries(target_tags)
        queries = ch.get("search_queries") or discipline_queries or _default_search_queries()
        query_src = "채널 지정" if ch.get("search_queries") else ("담당업무 매핑" if discipline_queries else "기본")
        industry_filter_kws = _industry_keyword_filter(target_tags)
        filter_note = f" / 산업군 사후필터 {len(industry_filter_kws)}개 키워드" if industry_filter_kws else ""
        clog(f"Naver Blog 검색 — 쿼리 출처 '{query_src}' {queries}{filter_note}")
        return done(_fetch_from_naver_blog(ch, queries, cap, seen_ids, clog, industry_filter=industry_filter_kws))

    # --- Sitemap mode: XML 사이트맵 전수 인덱싱 -----------------------------
    if method == "sitemap":
        sitemap_url = ch.get("sitemap_url") or urljoin(ch.get("url") or "", "/sitemap.xml")
        clog(f"Sitemap 파싱 — {sitemap_url}")
        return done(_fetch_from_sitemap(ch, sitemap_url, cap, seen_ids, clog))

    # --- crawl_urls: 채널에 카테고리/랜딩 URL 리스트가 명시된 경우 ----------
    # 추가로 search_queries + search_url_template이 같이 있으면 검색도 함께 수행.
    crawl_urls = ch.get("crawl_urls") or []
    if crawl_urls:
        clog(f"카테고리 크롤 — URL {len(crawl_urls)}개")
        results = _fetch_from_multiple_urls(ch, crawl_urls, cap, seen_ids, clog)
        explicit_queries = ch.get("search_queries") or []
        if search_tpl and explicit_queries and len(results) < cap:
            clog(f"카테고리 + 검색 병행 — 쿼리 {explicit_queries}")
            remaining = cap - len(results)
            for q in explicit_queries:
                if remaining <= 0:
                    break
                try:
                    search_url = search_tpl.format(q=quote(q))
                except (KeyError, IndexError):
                    clog("search_url_template 형식 오류 — 검색 부분 스킵")
                    break
                more = _fetch_from_search(ch, search_url, remaining, seen_ids, clog)
                results.extend(more)
                remaining = cap - len(results)
        return done(results)

    # --- Search mode: targeted query per channel ----------------------------
    # 쿼리 우선순위: 채널 자체 search_queries → 사용자 선택 담당업무 매핑 → 기본
    # (브런치처럼 자체 쿼리 없는 검색 채널은 자동으로 담당업무 쿼리 적용)
    if method == "search" and search_tpl:
        discipline_queries = _discipline_search_queries(target_tags)
        search_queries_list = ch.get("search_queries") or discipline_queries or _default_search_queries()
        q_src = "채널 지정" if ch.get("search_queries") else ("담당업무 매핑" if discipline_queries else "기본")
        clog(f"검색 쿼리 출처 '{q_src}' — {search_queries_list}")
        collected: list[dict] = []
        for q in search_queries_list:
            if len(collected) >= cap:
                break
            try:
                search_url = search_tpl.format(q=quote(q))
            except (KeyError, IndexError):
                clog("search_url_template 형식 오류, RSS로 폴백")
                break
            clog(f"검색 모드 '{q}' 탐색 중…")
            collected.extend(_fetch_from_search(ch, search_url, cap - len(collected), seen_ids, clog))
        if collected:
            return done(collected)
        clog(f"검색 결과 없음 — {'RSS' if rss_url else 'HTML 크롤'}로 폴백")
        # fall through to RSS / crawl

    if not rss_url:
        clog("RSS 없음, HTML 크롤 수집 시도 중…")
        return done(_fetch_from_channel_html(ch, cap, seen_ids, clog))

    try:
        clog("RSS 피드 탐색 중…")
        r = _http_get(rss_url, timeout=8.0)
        feed = feedparser.parse(r.content)
    except Exception as e:  # network failure tolerated in demo
        clog(f"RSS 실패: {type(e).__name__} → HTML 크롤로 대체")
        return done(_fetch_from_channel_html(ch, cap, seen_ids, clog))

    results: list[dict] = []
    count = 0
    topic_dropped = 0
    last_seen = ch.get("last_fetched_at")
    last_seen_dt = _parse_dt(last_seen) if last_seen else None
    newest_dt: dt.datetime | None = None
    for entry in feed.entries:
        if count >= cap:
            break
        published = entry.get("published") or entry.get("updated")
        published_dt = _parse_dt(published) if published else None
        if last_seen_dt and published_dt and published_dt <= last_seen_dt:
            continue  # incremental skip
        if published_dt and (newest_dt is None or published_dt > newest_dt):
            newest_dt = published_dt
        raw_id = entry.get("id") or entry.get("link")
        if not raw_id or raw_id in seen_ids:
            continue
        title = entry.get("title", "")
        body = entry.get("summary", "") or entry.get("description", "")
        if not _passes_topic_gate(title, body):
            topic_dropped += 1
            continue
        seen_ids.add(raw_id)
        results.append(
            {
                "raw_id": raw_id,
                "title": title,
                "body": body,
                "published_at": published_dt.isoformat() if published_dt else None,
                "source_channel_id": ch["channel_id"],
                "url": entry.get("link"),
            }
        )
        count += 1
    if topic_dropped:
        clog(f"RSS {count}건 통과 · 교육 게이트 탈락 {topic_dropped}")
    return done(results, newest_dt.isoformat() if newest_dt else None)


def fetch_rss(
    channels: list[dict],
    target_tags: dict[str, list[str]],
    max_total: int,
    log,
) -> tuple[list[dict], list[dict]]:
    """채널별로 워커를 띄워 동시에 수집한 뒤 weight 순으로 병합한다.

    각 채널은 독립 스레드에서 자기 cap(weight×배수)만큼 수집하고, 병합 단계에서
    전역 중복제거(raw_id·제목) + 사이클 상한(max_total)을 적용한다.
    """
    selected = _sort_by_weight(_filter_by_tags(channels, target_tags))
    if not selected:
        log("대상 채널 없음.")
        return [], selected
    multiplier = float(os.getenv("RSS_FETCH_CAP_MULTIPLIER", "20"))
    # 기본 26 = 시드 채널 수 — 모든 채널을 동시에 띄워 wave 직렬화 제거
    max_workers = max(1, int(os.getenv("FETCH_MAX_WORKERS", "26")))
    caps = {c["channel_id"]: max(2, int(round(c.get("weight", 0.5) * multiplier))) for c in selected}
    workers = min(max_workers, len(selected))
    log(f"채널 {len(selected)}개 병렬 수집 시작 (동시 워커 {workers}).")

    outputs: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {
            ex.submit(_fetch_one_channel, ch, caps[ch["channel_id"]], target_tags, log, idx): ch["channel_id"]
            for idx, ch in enumerate(selected, 1)
        }
        for fut in as_completed(futures):
            cid = futures[fut]
            try:
                out = fut.result()
            except Exception as e:
                log(f"[{cid}] 수집 실패 {type(e).__name__}: {e}")
                out = {"channel_id": cid, "results": [], "newest_iso": None}
            outputs[out["channel_id"]] = out

    # weight 순서로 병합: 전역 중복제거 + 상한 컷 (로그는 워커가 이미 실시간 출력)
    raw: list[dict] = []
    seen_ids: set[str] = set()
    seen_titles: set[str] = set()
    last_fetched_updates: dict[str, str] = {}
    for ch in selected:
        out = outputs.get(ch["channel_id"])
        if not out:
            continue
        if out["newest_iso"]:
            last_fetched_updates[ch["channel_id"]] = out["newest_iso"]
        for d in out["results"]:
            if len(raw) >= max_total:
                break
            rid = d.get("raw_id")
            tkey = (d.get("title") or "").strip().lower()
            if (rid and rid in seen_ids) or (tkey and tkey in seen_titles):
                continue
            if rid:
                seen_ids.add(rid)
            if tkey:
                seen_titles.add(tkey)
            raw.append(d)

    if not raw:
        fallback_to_mock = os.getenv("RSS_EMPTY_FALLBACK_TO_MOCK", "0").lower() in {"1", "true", "yes"}
        if fallback_to_mock:
            log("RSS/HTML 수집 결과가 비어 mock 데이터로 fallback.")
            return fetch_mock(channels, target_tags, max_total, log)
        log("RSS/HTML 수집 결과가 비어 fallback 없이 빈 결과 반환.")
        return raw, selected

    # Apply last_fetched_at updates back onto the channels list.
    for ch in channels:
        if ch["channel_id"] in last_fetched_updates:
            ch["last_fetched_at"] = last_fetched_updates[ch["channel_id"]]

    log(f"총 {len(raw)}개 raw 문서 확보 (사이클 상한 {max_total}, 병렬 수집).")
    return raw, selected


def _parse_dt(s: str | None) -> dt.datetime | None:
    if not s:
        return None
    try:
        return date_parser.parse(s)
    except (ValueError, TypeError):
        return None


# 명백히 기사가 아닌 path 패턴 — 이거에 해당하면 즉시 드롭
_NON_ARTICLE_PATH_HINTS = (
    # 인증·계정
    "/login", "/signin", "/sign-in", "/signup", "/sign-up",
    "/register", "/auth", "/oauth", "/logout",
    # 상거래
    "/cart", "/checkout", "/payment", "/pay", "/order/",
    # 관리·설정
    "/admin", "/dashboard", "/settings", "/profile/", "/account/",
    # 목록·인덱스
    "/tag/", "/tags/", "/category/", "/categories/",
    "/list", "/search", "/author/",
    # 정적·메타
    "/feed", "/rss", "/sitemap",
    "/about", "/contact", "/privacy", "/terms", "/policy",
    "/faq", "/help",
)

# 정적 파일 확장자 — path가 이걸로 끝나면 드롭
_NON_ARTICLE_EXTENSIONS = (
    ".css", ".js", ".json", ".xml",
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico",
    ".pdf", ".zip", ".tar", ".gz",
    ".woff", ".woff2", ".ttf", ".eot",
    ".mp4", ".mp3", ".wav", ".avi", ".mov",
)

# 쿼리스트링 기반 비기사 (카테고리·페이징 등)
_NON_ARTICLE_QUERY_HINTS = (
    "category=", "cat=", "page=", "sm=", "stx=",
    "mcode=", "ca=",
)
_MIN_ARTICLE_BODY_CHARS = 200


def _looks_like_article_url(path: str, query: str) -> bool:
    """Heuristic: drop only OBVIOUSLY non-article URLs, accept everything else.

    블랙리스트 방식. 이전 화이트리스트는 너무 엄격해서 다음 같은 진짜 기사 URL을 떨궜음:
      - hr.wanted.co.kr/insights/...
      - ubob.com/insight/detail_view/...
      - brunch.co.kr/@user/123  (3자리 숫자라 화이트리스트 통과 못 함)

    이제는 명백한 비기사(로그인·결제·정적파일·태그/카테고리 페이지·feed/rss)만 컷.
    그 외엔 본문 길이 ≥200자 게이트와 topic_gate에서 거름.
    """
    pl = (path or "").lower()
    ql = (query or "").lower()

    if any(h in pl for h in _NON_ARTICLE_PATH_HINTS):
        return False
    if any(pl.endswith(ext) for ext in _NON_ARTICLE_EXTENSIONS):
        return False
    if any(h in ql for h in _NON_ARTICLE_QUERY_HINTS):
        return False
    return True


def _fetch_from_channel_html(ch: dict, cap: int, seen_ids: set[str], log) -> list[dict]:
    """Best-effort generic HTML crawl from a channel landing page."""
    base_url = ch.get("url")
    if not base_url:
        return []
    try:
        resp = _http_get(base_url, timeout=8.0)
    except Exception as e:
        log(f"    HTML 실패(landing): {type(e).__name__}: {e}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    base_host = urlparse(base_url).netloc
    candidates: list[str] = []
    rejected_non_article = 0
    for a in soup.find_all("a", href=True):
        href = (a.get("href") or "").strip()
        if not href or href.startswith(("mailto:", "javascript:", "#")):
            continue
        full = urljoin(base_url, href)
        p = urlparse(full)
        if p.scheme not in {"http", "https"}:
            continue
        if p.netloc != base_host:
            continue
        if len(p.path or "") < 8:
            continue
        if not _looks_like_article_url(p.path or "", p.query or ""):
            rejected_non_article += 1
            continue
        if full in seen_ids or full in candidates:
            continue
        candidates.append(full)

    out, stats = _collect_articles_from_links(ch, candidates, cap, seen_ids)
    strict_note = f" · 채널 필터 탈락 {stats['strict_gate']}" if stats.get("strict_gate") else ""
    log(
        f"    HTML 크롤 수집 {len(out)}개 "
        f"(후보 {len(candidates)} · 비기사 URL 제외 {rejected_non_article} · "
        f"본문 부족 제외 {stats['short_body']} · 교육 게이트 탈락 {stats['topic_gate']}{strict_note})"
    )
    return out


def _strip_html_inline(text: str) -> str:
    """Naver API returns title/description with HTML tags + entities — strip them."""
    if not text:
        return ""
    return BeautifulSoup(text, "html.parser").get_text(" ").strip()


def _fetch_from_naver_news(
    ch: dict,
    queries: list[str],
    cap: int,
    seen_ids: set[str],
    log,
    *,
    industry_filter: list[str] | None = None,
) -> list[dict]:
    """Discover articles via Naver News search API, then fetch each article URL.

    If full-article fetch fails (SPA, paywall, 404), fall back to the Naver
    snippet (title + description) so the doc still flows downstream.

    industry_filter: 비어있지 않으면 title+body에 해당 키워드가 하나라도 있어야 통과 (2단계).
    """
    client_id = os.getenv("NAVER_CLIENT_ID")
    client_secret = os.getenv("NAVER_CLIENT_SECRET")
    if not client_id or not client_secret:
        log("    Naver API 키 없음 (NAVER_CLIENT_ID/NAVER_CLIENT_SECRET) — 스킵")
        return []

    api_url = "https://openapi.naver.com/v1/search/news.json"
    api_headers = {
        "X-Naver-Client-Id": client_id,
        "X-Naver-Client-Secret": client_secret,
    }

    out: list[dict] = []
    seen_titles: set[str] = set()
    stats = {"snippet_fallback": 0, "topic_gate": 0, "fetched_full": 0, "industry_filter": 0}

    for q in queries:
        if len(out) >= cap:
            break
        try:
            r = httpx.get(
                api_url,
                params={"query": q, "display": 50, "sort": "date"},
                headers=api_headers,
                timeout=10.0,
            )
            r.raise_for_status()
            items = r.json().get("items", [])
        except Exception as e:
            log(f"    Naver 검색 실패 '{q}': {type(e).__name__}: {e}")
            continue

        log(f"    Naver '{q}' → 결과 {len(items)}개")

        # 본문 fetch는 비싸므로 dedup·cap 적용 후 candidates만 병렬 처리
        candidates: list[dict] = []
        for item in items:
            if len(out) + len(candidates) >= cap:
                break
            link = item.get("link") or item.get("originallink")
            if not link or link in seen_ids:
                continue
            candidates.append({**item, "_link": link})

        article_timeout = float(os.getenv("FETCH_ARTICLE_TIMEOUT", "5"))

        def enrich_one(item: dict) -> tuple[str, str, str, str | None, str]:
            """(link, title, body, published_iso, source). source ∈ {full, snippet, snippet_err}."""
            link = item["_link"]
            title = _strip_html_inline(item.get("title", ""))
            snippet = _strip_html_inline(item.get("description", ""))
            published_raw = item.get("pubDate")
            published_dt = _parse_dt(published_raw) if published_raw else None
            published_iso = published_dt.isoformat() if published_dt else None
            body = snippet
            source = "snippet"
            try:
                ar = _http_get(link, timeout=article_timeout, max_retries=0)
                full_doc = _article_from_html(ar.text, link)
                if full_doc and len((full_doc.get("body") or "").strip()) >= _MIN_ARTICLE_BODY_CHARS:
                    body = full_doc["body"]
                    if not title:
                        title = full_doc.get("title", "")
                    source = "full"
            except Exception:
                source = "snippet_err"
            return link, title, body, published_iso, source

        article_workers = max(1, min(int(os.getenv("FETCH_ARTICLE_WORKERS", "6")), len(candidates)))
        if article_workers > 1 and len(candidates) > 1:
            with ThreadPoolExecutor(max_workers=article_workers) as ex:
                futs = [ex.submit(enrich_one, c) for c in candidates]
                results = [f.result() for f in as_completed(futs)]
        else:
            results = [enrich_one(c) for c in candidates]

        for link, title, body, published_iso, source in results:
            if len(out) >= cap:
                break
            if source == "full":
                stats["fetched_full"] += 1
            else:
                stats["snippet_fallback"] += 1
            if not _passes_topic_gate(title, body):
                stats["topic_gate"] += 1
                continue
            # 2단계: 산업군 키워드 사후 필터
            if not _passes_industry_filter(title, body, industry_filter or []):
                stats["industry_filter"] += 1
                continue
            title_key = title.strip().lower()
            if title_key and title_key in seen_titles:
                continue
            seen_titles.add(title_key)
            seen_ids.add(link)
            out.append(
                {
                    "raw_id": link,
                    "title": title or "(제목 없음)",
                    "body": body,
                    "published_at": published_iso,
                    "source_channel_id": ch["channel_id"],
                    "url": link,
                }
            )

    industry_note = f" · 산업군 필터 탈락 {stats['industry_filter']}" if industry_filter else ""
    log(
        f"    Naver 수집 {len(out)}개 "
        f"(전문 가져옴 {stats['fetched_full']} · snippet 사용 {stats['snippet_fallback']} · "
        f"교육 게이트 탈락 {stats['topic_gate']}{industry_note})"
    )
    return out


def _fetch_from_sitemap(
    ch: dict,
    sitemap_url: str,
    cap: int,
    seen_ids: set[str],
    log,
) -> list[dict]:
    """Sitemap.xml(또는 sitemap index)을 따라가며 URL 수집 → 기존 HTML 파이프라인 재사용.

    - sitemapindex 면 하위 sitemap을 순회(깊이 2 제한).
    - lastmod이 있으면 신순 정렬하고 channel.last_fetched_at 이후만 통과.
    - _looks_like_article_url로 기사형 URL만 후보로 남김.
    """
    max_urls = max(cap * 10, int(os.getenv("SITEMAP_MAX_URLS", "300")))
    urls = _collect_sitemap_urls(sitemap_url, log, max_urls=max_urls, max_depth=2)
    if not urls:
        log("    Sitemap에서 URL 추출 실패")
        return []

    last_seen = ch.get("last_fetched_at")
    last_seen_dt = _parse_dt(last_seen) if last_seen else None
    urls.sort(key=lambda u: u.get("lastmod") or "", reverse=True)

    candidates: list[str] = []
    skipped_incremental = 0
    rejected_non_article = 0
    for u in urls:
        loc = u["loc"]
        if last_seen_dt:
            lm_dt = _parse_dt(u.get("lastmod"))
            if lm_dt and lm_dt <= last_seen_dt:
                skipped_incremental += 1
                continue
        p = urlparse(loc)
        if p.scheme not in {"http", "https"}:
            continue
        if not _looks_like_article_url(p.path or "", p.query or ""):
            rejected_non_article += 1
            continue
        if loc in seen_ids or loc in candidates:
            continue
        candidates.append(loc)

    out, stats = _collect_articles_from_links(ch, candidates, cap, seen_ids)
    strict_note = f" · 채널 필터 탈락 {stats['strict_gate']}" if stats.get("strict_gate") else ""
    log(
        f"    Sitemap 수집 {len(out)}개 "
        f"(URL {len(urls)} · 증분 스킵 {skipped_incremental} · "
        f"비기사 URL 제외 {rejected_non_article} · "
        f"본문 부족 제외 {stats['short_body']} · 교육 게이트 탈락 {stats['topic_gate']}{strict_note})"
    )
    return out


def _collect_sitemap_urls(url: str, log, max_urls: int, max_depth: int) -> list[dict]:
    """Sitemap(단일 urlset 또는 sitemapindex)을 재귀 순회하며 <loc>+<lastmod>를 수집."""
    if max_depth < 0 or max_urls <= 0:
        return []
    try:
        r = _http_get(url, timeout=10.0)
    except Exception as e:
        log(f"    Sitemap 실패 {url}: {type(e).__name__}: {e}")
        return []

    soup = BeautifulSoup(r.content, "xml")
    sitemaps = soup.find_all("sitemap")
    if sitemaps:
        out: list[dict] = []
        for sm in sitemaps:
            if len(out) >= max_urls:
                break
            loc_tag = sm.find("loc")
            if not loc_tag:
                continue
            child = loc_tag.get_text(strip=True)
            out.extend(_collect_sitemap_urls(child, log, max_urls - len(out), max_depth - 1))
        return out[:max_urls]

    out: list[dict] = []
    for url_tag in soup.find_all("url"):
        if len(out) >= max_urls:
            break
        loc = url_tag.find("loc")
        if not loc:
            continue
        lastmod = url_tag.find("lastmod")
        out.append(
            {
                "loc": loc.get_text(strip=True),
                "lastmod": lastmod.get_text(strip=True) if lastmod else None,
            }
        )
    return out


def _fetch_from_naver_blog(
    ch: dict,
    queries: list[str],
    cap: int,
    seen_ids: set[str],
    log,
    *,
    industry_filter: list[str] | None = None,
) -> list[dict]:
    """Naver Blog 검색 API — 실무자 후기·사례.

    Blog 본문은 iframe 안이라 직접 추출은 어려움 → API snippet(description)을 본문으로 사용.
    industry_filter: 비어있지 않으면 title+body 기준 2단계 사후 필터 적용.
    """
    client_id = os.getenv("NAVER_CLIENT_ID")
    client_secret = os.getenv("NAVER_CLIENT_SECRET")
    if not client_id or not client_secret:
        log("    Naver API 키 없음 (NAVER_CLIENT_ID/NAVER_CLIENT_SECRET) — Blog 스킵")
        return []

    api_url = "https://openapi.naver.com/v1/search/blog.json"
    api_headers = {
        "X-Naver-Client-Id": client_id,
        "X-Naver-Client-Secret": client_secret,
    }

    out: list[dict] = []
    seen_titles: set[str] = set()
    stats = {"topic_gate": 0, "industry_filter": 0}
    # 채널 정의에 topic_gate_min_body_hits 있으면 채널별로 더 엄격하게 (네이버 블로그는 3)
    min_body_hits_override = ch.get("topic_gate_min_body_hits")

    for q in queries:
        if len(out) >= cap:
            break
        try:
            r = httpx.get(
                api_url,
                params={"query": q, "display": 50, "sort": "date"},
                headers=api_headers,
                timeout=10.0,
            )
            r.raise_for_status()
            items = r.json().get("items", [])
        except Exception as e:
            log(f"    Naver Blog 검색 실패 '{q}': {type(e).__name__}: {e}")
            continue

        log(f"    Naver Blog '{q}' → 결과 {len(items)}개")
        for item in items:
            if len(out) >= cap:
                break
            link = item.get("link")
            if not link or link in seen_ids:
                continue

            title = _strip_html_inline(item.get("title", ""))
            body = _strip_html_inline(item.get("description", ""))
            published_raw = item.get("postdate")  # YYYYMMDD
            published_iso: str | None = None
            if published_raw and len(published_raw) == 8:
                try:
                    published_iso = dt.datetime.strptime(published_raw, "%Y%m%d").isoformat()
                except ValueError:
                    published_iso = None

            if not _passes_topic_gate(title, body, min_body_hits=min_body_hits_override):
                stats["topic_gate"] += 1
                continue
            if not _passes_industry_filter(title, body, industry_filter or []):
                stats["industry_filter"] += 1
                continue

            title_key = title.strip().lower()
            if title_key and title_key in seen_titles:
                continue
            seen_titles.add(title_key)
            seen_ids.add(link)

            out.append(
                {
                    "raw_id": link,
                    "title": title or "(제목 없음)",
                    "body": body,
                    "published_at": published_iso,
                    "source_channel_id": ch["channel_id"],
                    "url": link,
                }
            )

    industry_note = f" · 산업군 필터 탈락 {stats['industry_filter']}" if industry_filter else ""
    log(f"    Naver Blog 수집 {len(out)}개 (게이트 탈락 {stats['topic_gate']}{industry_note})")
    return out


def _fetch_from_linkedin(
    ch: dict,
    queries: list[str],
    cap: int,
    seen_ids: set[str],
    log,
    *,
    industry_filter: list[str] | None = None,
) -> list[dict]:
    """LinkedIn 공개 게시글 스크래핑 — Playwright + 로그인 쿠키 방식.

    참고: https://brightdata.co.kr/blog/how-tos/linkedin-scraping-guide

    Setup (trend/ 밖):
      1. backend venv에서: `pip install playwright && playwright install chromium`
      2. LinkedIn 로그인 → DevTools → Cookies → `li_at` 값 복사
      3. backend/.env에 `LINKEDIN_COOKIE_LI_AT=<값>`

    각 쿼리마다 https://www.linkedin.com/search/results/content/?keywords=...&sortBy=date
    접속 → 게시글 DOM 파싱 → topic_gate + industry_filter 적용.
    """
    li_at = os.getenv("LINKEDIN_COOKIE_LI_AT")
    if not li_at:
        log("    LinkedIn 스킵 — LINKEDIN_COOKIE_LI_AT 환경변수 필요 (li_at 쿠키 값)")
        return []

    try:
        from playwright.sync_api import sync_playwright  # noqa: PLC0415
    except ImportError:
        log("    Playwright 미설치 — `pip install playwright && playwright install chromium` 필요")
        return []

    min_body_hits_override = ch.get("topic_gate_min_body_hits")
    nav_timeout_ms = int(os.getenv("LINKEDIN_NAV_TIMEOUT_MS", "20000"))
    lazy_wait_ms = int(os.getenv("LINKEDIN_LAZY_WAIT_MS", "3000"))
    # LinkedIn 봇 감지 우회 — visible 모드(False)가 헤드리스보다 차단률 낮음.
    # 단점: 서버 환경에서는 GUI 필요. .env에 LINKEDIN_HEADLESS=0으로 끄면 visible.
    headless_env = os.getenv("LINKEDIN_HEADLESS", "1").strip().lower()
    headless = headless_env not in {"0", "false", "no"}

    out: list[dict] = []
    seen_titles: set[str] = set()
    stats = {"topic_gate": 0, "industry_filter": 0, "nav_fail": 0, "cookie_expired": False}

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=headless)
            try:
                context = browser.new_context(
                    user_agent=(
                        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                    ),
                    locale="ko-KR",
                )
                context.add_cookies([{
                    "name": "li_at",
                    "value": li_at,
                    "domain": ".linkedin.com",
                    "path": "/",
                    "secure": True,
                    "httpOnly": True,
                    "sameSite": "None",
                }])
                page = context.new_page()

                for q in queries:
                    if len(out) >= cap or stats["cookie_expired"]:
                        break
                    search_url = (
                        f"https://www.linkedin.com/search/results/content/"
                        f"?keywords={quote(q)}&sortBy=%22date_posted%22"
                    )
                    try:
                        page.goto(search_url, wait_until="domcontentloaded", timeout=nav_timeout_ms)
                        page.wait_for_timeout(lazy_wait_ms)
                    except Exception as e:
                        stats["nav_fail"] += 1
                        log(f"    LinkedIn '{q}' 페이지 실패: {type(e).__name__}")
                        continue

                    # 로그인 redirect 감지 = 쿠키 만료
                    current = (page.url or "").lower()
                    if "/login" in current or "/uas/login" in current or "/authwall" in current:
                        log("    LinkedIn 로그인 페이지 redirect — li_at 쿠키 만료/무효 가능")
                        stats["cookie_expired"] = True
                        break

                    # 게시글 selector — LinkedIn DOM은 자주 바뀜. 우선순위 fallback.
                    elements = page.query_selector_all("div[data-urn*='activity']")
                    if not elements:
                        elements = page.query_selector_all("li[data-urn*='activity']")
                    if not elements:
                        elements = page.query_selector_all(".feed-shared-update-v2")
                    log(f"    LinkedIn '{q}' → {len(elements)}개 게시글 element")

                    for el in elements:
                        if len(out) >= cap:
                            break
                        try:
                            text = (el.inner_text() or "").strip()
                            if len(text) < 100:  # 너무 짧은 글은 skip (광고/이미지만 등)
                                continue
                            # link 추출
                            link_el = (
                                el.query_selector("a[href*='/feed/update/']")
                                or el.query_selector("a[href*='/posts/']")
                            )
                            link = link_el.get_attribute("href") if link_el else None
                            if not link:
                                urn = el.get_attribute("data-urn") or ""
                                if "activity" in urn:
                                    activity_id = urn.split(":")[-1]
                                    link = f"https://www.linkedin.com/feed/update/urn:li:activity:{activity_id}"
                            if not link:
                                continue
                            if not link.startswith("http"):
                                link = "https://www.linkedin.com" + link
                            if link in seen_ids:
                                continue

                            title = (text[:80] + "…") if len(text) > 80 else text
                            body = text

                            if not _passes_topic_gate(title, body, min_body_hits=min_body_hits_override):
                                stats["topic_gate"] += 1
                                continue
                            if not _passes_industry_filter(title, body, industry_filter or []):
                                stats["industry_filter"] += 1
                                continue

                            title_key = title.strip().lower()
                            if title_key and title_key in seen_titles:
                                continue
                            seen_titles.add(title_key)
                            seen_ids.add(link)
                            out.append({
                                "raw_id": link,
                                "title": title or "(LinkedIn 게시글)",
                                "body": body,
                                # LinkedIn의 정확한 게시 시각 파싱은 DOM이 자주 바뀌어 fragile —
                                # 일단 fetch 시각으로 기록 (recency_weight 계산에 영향)
                                "published_at": dt.datetime.now().isoformat(),
                                "source_channel_id": ch["channel_id"],
                                "url": link,
                            })
                        except Exception as e:
                            log(f"      게시글 파싱 실패: {type(e).__name__}")
                            continue
            finally:
                browser.close()
    except Exception as e:
        log(f"    LinkedIn Playwright 전체 실패: {type(e).__name__}: {e}")

    industry_note = f" · 산업군 탈락 {stats['industry_filter']}" if industry_filter else ""
    nav_note = f" · navigate 실패 {stats['nav_fail']}" if stats["nav_fail"] else ""
    log(f"    LinkedIn 수집 {len(out)}개 (게이트 탈락 {stats['topic_gate']}{industry_note}{nav_note})")
    return out


def _fetch_from_google_news(
    ch: dict,
    queries: list[str],
    cap: int,
    seen_ids: set[str],
    log,
    *,
    industry_filter: list[str] | None = None,
) -> list[dict]:
    """Google News RSS 검색 feed. 인증 불필요.

    각 쿼리당 https://news.google.com/rss/search?q=... 호출 → feedparser로 파싱.
    Google News는 link가 자체 redirect URL이라 원문 본문 fetch는 어려움 → API
    description(snippet)을 본문으로 사용.
    """
    base = "https://news.google.com/rss/search"
    hl = os.getenv("GOOGLE_NEWS_HL", "ko")
    gl = os.getenv("GOOGLE_NEWS_GL", "KR")
    ceid = os.getenv("GOOGLE_NEWS_CEID", "KR:ko")

    out: list[dict] = []
    seen_titles: set[str] = set()
    stats = {"topic_gate": 0, "industry_filter": 0}

    for q in queries:
        if len(out) >= cap:
            break
        url = f"{base}?q={quote(q)}&hl={hl}&gl={gl}&ceid={ceid}"
        try:
            r = _http_get(url, timeout=10.0)
            feed = feedparser.parse(r.content)
        except Exception as e:
            log(f"    Google News '{q}' 실패: {type(e).__name__}: {e}")
            continue

        log(f"    Google News '{q}' → {len(feed.entries)}건")
        for entry in feed.entries:
            if len(out) >= cap:
                break
            link = entry.get("link")
            if not link or link in seen_ids:
                continue
            title = entry.get("title", "")
            body = entry.get("summary", "") or entry.get("description", "")
            published_raw = entry.get("published") or entry.get("updated")
            published_dt = _parse_dt(published_raw) if published_raw else None
            published_iso = published_dt.isoformat() if published_dt else None

            if not _passes_topic_gate(title, body):
                stats["topic_gate"] += 1
                continue
            if not _passes_industry_filter(title, body, industry_filter or []):
                stats["industry_filter"] += 1
                continue

            title_key = (title or "").strip().lower()
            if title_key and title_key in seen_titles:
                continue
            seen_titles.add(title_key)
            seen_ids.add(link)
            out.append(
                {
                    "raw_id": link,
                    "title": title or "(제목 없음)",
                    "body": body,
                    "published_at": published_iso,
                    "source_channel_id": ch["channel_id"],
                    "url": link,
                }
            )

    industry_note = f" · 산업군 필터 탈락 {stats['industry_filter']}" if industry_filter else ""
    log(f"    Google News 수집 {len(out)}개 (게이트 탈락 {stats['topic_gate']}{industry_note})")
    return out


def _fetch_from_multiple_urls(
    ch: dict,
    urls: list[str],
    cap: int,
    seen_ids: set[str],
    log,
) -> list[dict]:
    """채널이 `crawl_urls`로 지정한 여러 카테고리/랜딩 URL을 순회하며 article 링크를 모음.

    각 URL을 GET → BeautifulSoup으로 `<a href>` 추출 → _looks_like_article_url로 기사형만
    통과 → _collect_articles_from_links로 본문 fetch + 게이트 적용.
    AI Times의 3개 카테고리 페이지, 전자신문/ZDNet의 특정 lstcode 섹션 같은 경우.
    """
    if not urls:
        return []
    candidates: list[str] = []
    rejected_non_article = 0
    fetch_failures = 0
    for url in urls:
        try:
            resp = _http_get(url, timeout=8.0)
        except Exception as e:
            fetch_failures += 1
            log(f"    카테고리 페이지 실패 {url}: {type(e).__name__}: {e}")
            continue
        soup = BeautifulSoup(resp.text, "html.parser")
        base_host = urlparse(url).netloc
        for a in soup.find_all("a", href=True):
            href = (a.get("href") or "").strip()
            if not href or href.startswith(("mailto:", "javascript:", "#")):
                continue
            full = urljoin(url, href)
            p = urlparse(full)
            if p.scheme not in {"http", "https"}:
                continue
            if p.netloc != base_host:
                continue
            if len(p.path or "") < 6:
                continue
            if not _looks_like_article_url(p.path or "", p.query or ""):
                rejected_non_article += 1
                continue
            if full in seen_ids or full in candidates:
                continue
            candidates.append(full)

    out, stats = _collect_articles_from_links(ch, candidates, cap, seen_ids)
    strict_note = f" · 채널 필터 탈락 {stats['strict_gate']}" if stats.get("strict_gate") else ""
    log(
        f"    카테고리 수집 {len(out)}개 "
        f"(URL {len(urls)} · 후보 {len(candidates)} · 비기사 제외 {rejected_non_article} · "
        f"본문 부족 제외 {stats['short_body']} · 교육 게이트 탈락 {stats['topic_gate']}{strict_note}"
        f"{' · 페이지 fetch 실패 ' + str(fetch_failures) if fetch_failures else ''})"
    )
    return out


def _fetch_from_search(
    ch: dict,
    search_url: str,
    cap: int,
    seen_ids: set[str],
    log,
) -> list[dict]:
    """Hit a channel's search URL, extract article links from results, then fetch each."""
    try:
        resp = _http_get(search_url, timeout=10.0)
    except Exception as e:
        log(f"    검색 실패: {type(e).__name__}: {e}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    base_url = ch.get("url") or search_url
    base_host = urlparse(base_url).netloc
    candidates: list[str] = []
    rejected_non_article = 0
    for a in soup.find_all("a", href=True):
        href = (a.get("href") or "").strip()
        if not href or href.startswith(("mailto:", "javascript:", "#")):
            continue
        full = urljoin(search_url, href)
        p = urlparse(full)
        if p.scheme not in {"http", "https"}:
            continue
        if base_host and p.netloc != base_host:
            continue
        if len(p.path or "") < 6:
            continue
        if not _looks_like_article_url(p.path or "", p.query or ""):
            rejected_non_article += 1
            continue
        if full in seen_ids or full in candidates:
            continue
        candidates.append(full)

    out, stats = _collect_articles_from_links(ch, candidates, cap, seen_ids)
    strict_note = f" · 채널 필터 탈락 {stats['strict_gate']}" if stats.get("strict_gate") else ""
    log(
        f"    검색 결과 {len(out)}개 수집 "
        f"(후보 {len(candidates)} · 비기사 URL 제외 {rejected_non_article} · "
        f"본문 부족 제외 {stats['short_body']} · 교육 게이트 탈락 {stats['topic_gate']}{strict_note})"
    )
    return out


def _collect_articles_from_links(
    ch: dict,
    candidates: list[str],
    cap: int,
    seen_ids: set[str],
) -> tuple[list[dict], dict[str, int]]:
    """Fetch + parse each candidate URL, applying body length + topic gate + dedup.

    채널 1개 안에서 article 본문 fetch를 병렬화 (`FETCH_ARTICLE_WORKERS`).
    cap에 도달하면 추가 future는 무시하지만 cancel은 안 함 (Python ThreadPoolExecutor
    한계 — 이미 실행 중인 작업은 못 막음). 그래서 candidates를 너무 많이 던지지 않게
    cap * 4까지로 풀 크기를 제한.
    """
    out: list[dict] = []
    seen_titles: set[str] = set()
    stats = {"short_body": 0, "topic_gate": 0, "strict_gate": 0}
    if not candidates:
        return out, stats

    strict_kws = ch.get("strict_keywords") or []

    # cap * 2: 후보 풀을 좁혀서 tail 낭비 감소 (이전엔 cap*4였는데 절반은 시간만 잡아먹음)
    pool = candidates[: max(1, cap * 2)]
    workers = max(1, min(int(os.getenv("FETCH_ARTICLE_WORKERS", "6")), len(pool)))
    timeout_s = float(os.getenv("FETCH_ARTICLE_TIMEOUT", "5"))

    def fetch_one(link: str) -> tuple[str, dict | None, str]:
        """(link, doc or None, reason). reason ∈ {ok, fetch_err, no_doc, short_body, topic_gate, strict_gate}."""
        try:
            ar = _http_get(link, timeout=timeout_s, max_retries=0)
        except Exception:
            return link, None, "fetch_err"
        doc = _article_from_html(ar.text, link)
        if not doc:
            return link, None, "no_doc"
        if len((doc.get("body") or "").strip()) < _MIN_ARTICLE_BODY_CHARS:
            return link, None, "short_body"
        if not _passes_topic_gate(doc.get("title", ""), doc.get("body", "")):
            return link, None, "topic_gate"
        if not _passes_strict_keywords(doc.get("title", ""), doc.get("body", ""), strict_kws):
            return link, None, "strict_gate"
        return link, doc, "ok"

    def consume(fetch_result: tuple[str, dict | None, str]) -> None:
        link, doc, reason = fetch_result
        if reason == "short_body":
            stats["short_body"] += 1
            return
        if reason == "topic_gate":
            stats["topic_gate"] += 1
            return
        if reason == "strict_gate":
            stats["strict_gate"] += 1
            return
        if doc is None:
            return
        title_key = (doc.get("title") or "").strip().lower()
        if title_key and title_key in seen_titles:
            return
        seen_titles.add(title_key)
        raw_id = doc["raw_id"]
        if raw_id in seen_ids:
            return
        seen_ids.add(raw_id)
        out.append({**doc, "source_channel_id": ch["channel_id"]})

    if workers > 1 and len(pool) > 1:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(fetch_one, link) for link in pool]
            for fut in as_completed(futs):
                if len(out) >= cap:
                    break
                consume(fut.result())
    else:
        for link in pool:
            if len(out) >= cap:
                break
            consume(fetch_one(link))
    return out, stats


def _article_from_html(html: str, url: str) -> dict | None:
    soup = BeautifulSoup(html, "html.parser")

    # Reject category/listing pages early when site declares og:type explicitly.
    og_type = soup.find("meta", attrs={"property": "og:type"})
    if og_type and og_type.get("content"):
        ot = og_type["content"].strip().lower()
        if ot and ot != "article":
            return None  # website / blog / video — not an individual article

    # Title + published date from meta tags (works regardless of body method).
    title = ""
    og_title = soup.find("meta", attrs={"property": "og:title"})
    if og_title and og_title.get("content"):
        title = og_title["content"].strip()
    if not title and soup.title and soup.title.string:
        title = soup.title.string.strip()

    published_iso = dt.datetime.now().isoformat()
    time_tag = soup.find("time")
    if time_tag:
        dt_raw = time_tag.get("datetime") or time_tag.get_text(" ", strip=True)
        dt_parsed = _parse_dt(dt_raw)
        if dt_parsed:
            published_iso = dt_parsed.isoformat()

    # Body extraction — trafilatura first (handles boilerplate/ads/recommended),
    # fall back to naive <p>-aggregation when it returns nothing.
    body = ""
    try:
        extracted = trafilatura.extract(
            html,
            url=url,
            include_comments=False,
            include_tables=False,
            favor_precision=True,
        )
        if extracted:
            body = extracted.strip()
    except Exception:
        pass

    if not body:
        soup_for_body = BeautifulSoup(html, "html.parser")
        for bad in soup_for_body(["script", "style", "nav", "footer", "aside"]):
            bad.decompose()
        paragraphs = [p.get_text(" ", strip=True) for p in soup_for_body.find_all("p")]
        paragraphs = [p for p in paragraphs if len(p) >= 40]
        body = " ".join(paragraphs[:20]).strip()

    if not title and not body:
        return None

    return {
        "raw_id": url,
        "title": title or "(제목 없음)",
        "body": body or (title or ""),
        "published_at": published_iso,
        "url": url,
    }
