"""Module 3 — Extract. Per-doc topic tagging + cross-doc aggregation."""
from __future__ import annotations

import datetime as dt
import math
import os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

from dateutil import parser as date_parser

from llm import TAG_MODEL, call_json, llm_mode, mock_tag_document


TAG_SYSTEM_PROMPT = (
    "당신은 트렌드 분석가입니다. 입력 문서가 **명시적으로** 다루는 주제(topic)를 의미 단위로 2~4개 뽑으세요. "
    "엄격한 규칙:\n"
    "1) 문서에 직접 언급되지 않은 인접 주제(예: AI 기사라고 무조건 'AI 윤리'를 넣는 식)는 절대 추론하지 마세요.\n"
    "2) 주제는 한국어 명사구(8~25자), 구체적이어야 합니다. 'AI 도입' (X), 'AI 기반 직무교육 도입' (O), '제조업 현장 인력 재교육' (O).\n"
    "3) 주제는 '단어 빈도'가 아니라 '이 글이 다루는 무엇'을 의미해야 합니다.\n"
    "4) 정말 다루지 않는다면 2개만 뽑아도 됩니다. 4개를 채우려고 억지로 만들지 마세요.\n"
    "5) 각 주제마다 본문에 등장한 핵심 키워드 3~5개를 추출하세요. "
    "이 키워드들은 **하류 단계에서 Naver/Google 검색 쿼리로 그대로 재사용**됩니다. 따라서:\n"
    "   - 너무 일반적인 단일어('AI', '교육', '리더십', '디지털') 금지 — 검색 시 노이즈 폭증.\n"
    "   - 검색 가능한 구체적 명사구로(6~15자 권장): 'AI 기반 직무교육', '신입사원 온보딩 자동화', "
    "'제조업 현장 인력 재교육' 처럼.\n"
    "   - 문서에 등장한 표현·고유명사를 우선 (조어·번역 금지).\n"
    "   - 토픽 자체를 그대로 키워드에 넣지 말 것 — 토픽을 구성하는 더 검색에 친화적인 명사구를 추출.\n"
    "\n"
    "관련성 필터 — 아래 중 **하나라도** 해당하면 topics를 빈 배열 []로 반환하세요. 억지로 토픽을 만들지 마세요:\n"
    "6) **도메인 부적합** — 글의 핵심이 HRD / L&D / 기업교육 / 인재개발 / 리더십·임직원 역량개발 영역이 아니면 빈 배열. "
    "(예: 일반 IT 신제품 출시, 정치·사회 일반 뉴스, 부동산·증시 동향, 연예·스포츠, 사건 사고, 단순 AI 기술 소개)\n"
    "7) **공교육·B2C 교육 노이즈** — 글이 초·중·고 / 대학 입시·수능 / 사교육 학원 / 자녀 교육 / 어학연수만 다룬다면 빈 배열. "
    "단, 기업 직원교육·재직자 교육 맥락이 본문에 명시되어 있으면 통과.\n"
    "8) **단순 공지·홍보** — 채용공고, 이벤트·웨비나 안내, 자사 제품 홍보, 수상 소식, 인사발령, 부고처럼 트렌드 신호 없는 알림성 글이면 빈 배열. "
    "(시장 변화·도입 사례·문제 진단·통계·정책 변화가 본문에 있어야 토픽 추출)\n"
    "9) **추상 슬로건 금지** — 'AI 시대 도래', '미래 인재상', '디지털 전환의 중요성' 같이 주체·행위가 빠진 모호한 슬로건성 명사구는 토픽으로 쓰지 마세요. "
    "'주체(누가/어디서) + 행동/현상' 형태로 구체화해야 합니다.\n"
    "10) **확신 없으면 빈 배열** — 글이 HRD 트렌드 신호인지 애매하면 추측해서 토픽을 만들지 말고 빈 배열을 반환하세요. 거짓 양성보다 누락이 낫습니다.\n"
    "\n"
    "예시:\n"
    "- '이 글은 HRD의 AI 교육 도입 사례를 다룬다' → topic: 'AI 기반 직무교육 도입', keywords: ['AI 직무교육', '맞춤 학습', '온보딩'].\n"
    "- '코스피 1.2% 상승…반도체 강세' → topics: [] (도메인 부적합).\n"
    "- '○○대학교 2026 수시 모집 요강 발표' → topics: [] (공교육·B2C).\n"
    "- '○○사 2026 상반기 신입사원 채용 안내' → topics: [] (단순 공지).\n"
    "- 'AI 시대, 인재의 조건' (슬로건만 있는 칼럼) → topics: [] (추상 슬로건).\n"
    "\n"
    "출력은 반드시 다음 JSON 스키마: {\"topics\": [{\"topic\": string, \"keywords\": [string,...]}]}. "
    "topics는 빈 배열 []도 유효한 응답입니다. 다른 텍스트는 절대 출력하지 마세요."
)


def tag_documents(
    docs: list[dict],
    log,
    *,
    force_mock: bool = False,
    max_llm_docs_override: int | None = None,
) -> list[dict]:
    """Returns list of {doc_id, topics: [{topic, keywords}]}."""
    mode = llm_mode()
    if force_mock:
        mode = "mock"
    model_name = TAG_MODEL if mode != "mock" else "—"
    log(f"주제 태깅 시작 ({mode} 모드, 모델 {model_name}, 문서 {len(docs)}개)")
    selected_doc_ids: set[str] | None = None
    max_llm_docs = max_llm_docs_override if max_llm_docs_override is not None else int(os.getenv("MAX_LLM_DOCS_PER_CYCLE", "0"))
    sample_mode = os.getenv("LLM_SAMPLING_MODE", "mock").strip().lower()
    if mode != "mock" and max_llm_docs > 0 and len(docs) > max_llm_docs:
        selected_doc_ids = _select_docs_for_llm(docs, max_llm_docs)
        log(
            f"LLM 호출 예산 적용: {len(selected_doc_ids)}/{len(docs)}개만 실호출 "
            f"(초과 문서는 {'규칙기반 태깅' if sample_mode != 'skip' else '스킵'})"
        )
    # 기본 8 워커 — Gemini RPM이 천장이라 RPM 한도까지만 효과. 유료 tier면 .env에
    # GEMINI_RPM_LIMIT=60 같이 올려야 8 워커가 실제로 활용됨.
    max_workers = max(1, int(os.getenv("TAG_MAX_WORKERS", "8")))

    def tag_one(item: tuple[int, dict]) -> tuple[int, str, list, str | None]:
        i, doc = item
        can_call_llm = mode != "mock" and (selected_doc_ids is None or doc["doc_id"] in selected_doc_ids)
        if can_call_llm:
            try:
                user_prompt = (
                    f"문서 제목: {doc['title']}\n문서 본문: {doc['body'][:1500]}\n\n"
                    "위 문서가 다루는 주제를 추출해 JSON으로 답하세요."
                )
                # thinking_budget=0: 2.5-flash의 추론 토큰이 출력을 잘라먹어 JSON 파싱이 깨지는 문제 방지.
                res = call_json(user_prompt, system=TAG_SYSTEM_PROMPT, max_tokens=800, model=TAG_MODEL, thinking_budget=0)
                topics = res.get("topics", []) if isinstance(res, dict) else []
                return i, doc["doc_id"], topics, None
            except Exception as e:
                return i, doc["doc_id"], mock_tag_document(doc)["topics"], f"  [{i}/{len(docs)}] LLM 실패 → mock fallback: {e}"
        if mode == "mock" or sample_mode != "skip":
            return i, doc["doc_id"], mock_tag_document(doc)["topics"], None
        return i, doc["doc_id"], [], None

    results: list[dict | None] = [None] * len(docs)
    items = list(enumerate(docs, 1))
    n = len(docs)

    def record(i: int, did: str, topics: list, err: str | None, done_count: int) -> None:
        topics = [t for t in topics if (t.get("topic") or "").strip() != "기타"]
        results[i - 1] = {"doc_id": did, "topics": topics}
        if err:
            log(err)
        preview = ", ".join(t.get("topic", "") for t in topics) or "—"
        log(f"  [{done_count}/{n}] {docs[i - 1]['title'][:40]}… → {preview}")

    # 실제 LLM 모드에서만 병렬 — mock은 CPU 작업이라 직렬로 충분.
    if mode != "mock" and max_workers > 1 and n > 1:
        workers = min(max_workers, n)
        log(f"동시 태깅 에이전트 {workers}개로 병렬 실행 (완료되는 대로 로그, RPM 한도 내)")
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(tag_one, item) for item in items]
            for done_count, fut in enumerate(as_completed(futs), 1):
                i, did, topics, err = fut.result()
                record(i, did, topics, err, done_count)
    else:
        for done_count, item in enumerate(items, 1):
            i, did, topics, err = tag_one(item)
            record(i, did, topics, err, done_count)

    return [r for r in results if r is not None]


def amplify_trends(
    trends: list[dict],
    log,
    *,
    max_top_trends: int | None = None,
    max_queries_per_trend: int | None = None,
    articles_per_query: int | None = None,
) -> list[dict]:
    """2차 수집 — top 트렌드의 keywords를 Naver News 검색 쿼리로 재사용해서 추가 근거 기사를 수집.

    1차 수집(Module 1)은 큐레이션된 시드 채널만 본다. 그 결과로 식별된 트렌드의
    keywords를 다시 검색 쿼리로 던지면 시드 밖 미디어에서 같은 트렌드를 다룬 추가
    기사를 모을 수 있다 → 콜드메일 본문 재료로 쓰기 위함.

    중요한 분리: 추가 기사들은 트렌드의 `amplified_evidence` 필드에 따로 담는다.
    `frequency_score`·`spread_score`·`priority`는 1차 수집 결과 그대로 — 2차로 부풀리지 않음.
    (그렇게 하면 Naver에 기사 많은 토픽이 과대평가됨)
    """
    from trend.modules.fetch import _fetch_from_naver_news  # noqa: PLC0415 — 순환 임포트 방지

    max_top = max_top_trends if max_top_trends is not None else int(os.getenv("AMPLIFY_TOP_TRENDS", "5"))
    max_q = max_queries_per_trend if max_queries_per_trend is not None else int(os.getenv("AMPLIFY_MAX_QUERIES", "2"))
    per_q = articles_per_query if articles_per_query is not None else int(os.getenv("AMPLIFY_ARTICLES_PER_QUERY", "5"))

    if not trends:
        log("증폭 대상 트렌드 없음 — 스킵")
        return trends
    if not os.getenv("NAVER_CLIENT_ID") or not os.getenv("NAVER_CLIENT_SECRET"):
        log("Naver API 키 없음 — 2차 수집 스킵 (NAVER_CLIENT_ID/SECRET 필요)")
        return trends

    targets = trends[:max_top]
    # 기본 8 워커 — 트렌드별 Naver 검색은 HTTP I/O라 워커 늘리면 선형 단축됨.
    max_workers = max(1, int(os.getenv("AMPLIFY_MAX_WORKERS", "8")))
    workers = min(max_workers, len(targets))
    log(
        f"상위 {len(targets)}개 트렌드 대상 2차 수집 시작 — 동시 에이전트 {workers}개 "
        f"(트렌드당 쿼리 {max_q}개, 쿼리당 기사 {per_q}개)"
    )

    def amplify_one(trend: dict) -> tuple[dict, list[dict], str]:
        """1개 트렌드의 keywords로 Naver 검색 → amplified 리스트 반환. 로그 메시지는 별도 반환."""
        topic = trend.get("topic", "")
        keywords = [k for k in (trend.get("keywords") or []) if k]
        if not keywords:
            return trend, [], f"  · '{topic}' — 키워드 없음, 스킵"
        queries = keywords[:max_q]
        existing_urls = {e.get("url") for e in (trend.get("evidence") or []) if e.get("url")}
        seen_ids: set[str] = set(filter(None, existing_urls))
        synthetic_ch = {
            "channel_id": "amplify",
            "name": f"증폭 — {topic[:24]}",
            "weight": 0.5,
        }
        try:
            articles = _fetch_from_naver_news(
                synthetic_ch,
                queries,
                per_q * len(queries),
                seen_ids,
                lambda _m: None,
            )
        except Exception as e:
            return trend, [], f"  · '{topic}' — Naver 2차 검색 실패: {type(e).__name__}: {e}"

        amplified = [
            {
                "title": art.get("title"),
                "url": art.get("url"),
                "published_at": art.get("published_at"),
                "body_preview": (art.get("body") or "")[:400],
                "queried_by": queries,
            }
            for art in articles
        ]
        return trend, amplified, f"  · '{topic}' (쿼리 {queries}) → {len(amplified)}개 추가 기사"

    if workers > 1 and len(targets) > 1:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(amplify_one, t) for t in targets]
            for fut in as_completed(futs):
                trend, amplified, msg = fut.result()
                trend["amplified_evidence"] = amplified
                log(msg)
    else:
        for t in targets:
            trend, amplified, msg = amplify_one(t)
            trend["amplified_evidence"] = amplified
            log(msg)

    return trends


def _select_docs_for_llm(docs: list[dict], max_docs: int) -> set[str]:
    """Round-robin across channels so spread doesn't collapse under quotas."""
    by_channel: dict[str, list[dict]] = defaultdict(list)
    for d in docs:
        by_channel[d.get("source_channel_id") or "_unknown"].append(d)
    for bucket in by_channel.values():
        bucket.sort(key=lambda x: x.get("published_at") or "", reverse=True)

    picked: set[str] = set()
    channels = sorted(by_channel.keys(), key=lambda k: len(by_channel[k]), reverse=True)
    idx = 0
    while len(picked) < max_docs and channels:
        ch = channels[idx % len(channels)]
        bucket = by_channel[ch]
        if bucket:
            picked.add(bucket.pop(0)["doc_id"])
        channels = [c for c in channels if by_channel[c]]
        idx += 1
    return picked


def _recency_weight(published_iso: str | None, now: dt.datetime, half_life_days: float = 14.0) -> float:
    """Exponential decay so older docs contribute less."""
    if not published_iso:
        return 0.5
    try:
        published = date_parser.parse(published_iso)
    except (ValueError, TypeError):
        return 0.5
    if published.tzinfo:
        published = published.replace(tzinfo=None)
    age_days = max(0.0, (now - published).total_seconds() / 86400.0)
    return math.pow(0.5, age_days / half_life_days)


def aggregate(
    docs: list[dict],
    tag_results: list[dict],
    channels: list[dict],
    log,
    *,
    demo_mode: bool = False,
) -> tuple[list[dict], dict]:
    """Compute frequency_score, spread_score, priority per topic.

    - frequency = sum of (channel_weight * recency_weight) over all mentions
    - spread = number of distinct channels mentioning the topic
    - priority = freq * log(1 + spread)   (penalises single-channel echo)
    """
    ch_by_id = {c["channel_id"]: c for c in channels}
    doc_by_id = {d["doc_id"]: d for d in docs}
    now = dt.datetime.now()

    freq: dict[str, float] = defaultdict(float)
    spread: dict[str, set] = defaultdict(set)
    evidence: dict[str, list[dict]] = defaultdict(list)
    keywords: dict[str, set] = defaultdict(set)

    for tr in tag_results:
        d = doc_by_id.get(tr["doc_id"])
        if not d:
            continue
        ch = ch_by_id.get(d["source_channel_id"]) or {}
        w_ch = ch.get("weight", 0.5)
        w_rec = _recency_weight(d.get("published_at"), now)
        for t in tr.get("topics", []):
            topic = (t.get("topic") or "").strip()
            if not topic or topic == "기타":
                continue
            freq[topic] += w_ch * w_rec
            spread[topic].add(d["source_channel_id"])
            for kw in t.get("keywords", []) or []:
                if kw:
                    keywords[topic].add(kw)
            evidence[topic].append(
                {
                    "doc_id": d["doc_id"],
                    "title": d["title"],
                    "url": d.get("url"),
                    "channel_id": d["source_channel_id"],
                    "channel_name": ch.get("name"),
                    "channel_weight": w_ch,
                    "recency_weight": round(w_rec, 3),
                    "published_at": d.get("published_at"),
                }
            )

    rows: list[dict] = []
    for topic, f in freq.items():
        s = len(spread[topic])
        # Anti-survivorship-bias: spread penalty is multiplicative, not additive.
        priority = f * math.log1p(s)
        rows.append(
            {
                "topic": topic,
                "frequency_score": round(f, 3),
                "spread_score": s,
                "priority": round(priority, 3),
                "keywords": sorted(keywords[topic]),
                "evidence": sorted(evidence[topic], key=lambda e: e.get("published_at") or "", reverse=True),
            }
        )
    rows.sort(key=lambda r: r["priority"], reverse=True)

    # Accuracy filters — drop trends that don't clear the noise floor.
    # 12채널 환경에선 spread≥2 충족 어려움 (특히 HR 필터는 활성 채널 2개뿐) — 기본 1로 완화.
    # 단일 채널 토픽도 우선 통과시키되 priority 컷오프(MIN_TREND_PRIORITY)로 약신호는 거름.
    min_spread = int(os.getenv("MIN_TREND_SPREAD", "1"))
    min_priority = float(os.getenv("MIN_TREND_PRIORITY", "0.4"))
    # 시연 모드: mock 소수 문서라 한 주제가 여러 채널에 걸칠 수 없어 spread가 구조적으로 1.
    # 신뢰 게이트(spread/priority)를 적용하면 전부 탈락하므로, 시연에선 게이트를 끈다(전부 통과).
    if demo_mode:
        min_spread, min_priority = 1, 0.0
    accepted: list[dict] = []
    all_topics: list[dict] = []  # 결과 산출 과정 표시용 — 탈락 후보 포함 전체 랭킹
    for r in rows:
        passed = r["spread_score"] >= min_spread and r["priority"] >= min_priority
        all_topics.append({
            "topic": r["topic"],
            "frequency_score": r["frequency_score"],
            "spread_score": r["spread_score"],
            "priority": r["priority"],
            "evidence_count": len(r["evidence"]),
            "passed": passed,
        })
        if passed:
            accepted.append(r)
    rejected_count = len(rows) - len(accepted)

    if demo_mode:
        log(f"집계 완료: {len(rows)}개 주제 추출 — 시연 모드: 신뢰 게이트 미적용(전부 선정)")
    else:
        log(
            f"집계 완료: {len(rows)}개 주제 추출, 신뢰도 필터(spread≥{min_spread} & priority≥{min_priority}) 통과 {len(accepted)}개 "
            f"(컷오프 탈락 {rejected_count}개)"
        )
    if rejected_count and rows:
        weak = [r for r in rows if r not in accepted][:3]
        log("  탈락 예시: " + ", ".join(f"'{r['topic']}'(spread={r['spread_score']}, p={r['priority']:.2f})" for r in weak))
    agg = {"topics": all_topics, "min_spread": min_spread, "min_priority": min_priority}
    return accepted, agg
