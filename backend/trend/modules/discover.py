"""Module 4 — Discover. Find new channels for weak-spread topics.

The discovery mechanism in production would crawl external links and search
results. For the demo we operate on a curated 'candidate pool' that simulates
that crawl output, so the demo runs without external network and is reproducible.
"""
from __future__ import annotations

import os
import re

from llm import GATE_MODEL, call_json, llm_mode, mock_relevance_score


# Candidate channels the discover step "finds" in the wild. Some are clearly
# relevant; some are decoys for the relevance gate to reject.
#
# 선정 근거 (seed 26개 채널 커버리지 갭 기반):
#   - seed가 강한 영역: hrd·it-dx 담당업무 / it-telecom·manufacturing-construction·
#     finance-insurance 산업군은 이미 다수 시드 채널이 다룸.
#   - seed의 갭 (이 풀에서 메움):
#       · 직급 exec(임원급) 전용 매체 — 시드의 HBR·DBR 외 글로벌 컨설팅 보강
#       · 산업군 service / distribution-supply — seed에 전담 채널 없음 → 리테일매거진·
#         서비스산업총연합회 추가 (콜드메일 도입부 공감 포인트로 명시된 산업군)
#       · 글로벌 HR 정책·법규 (SHRM) — ATD가 L&D 중심이면 SHRM은 HR 전반
#       · 국내 HR 통계 reference (잡플래닛) — 콜드메일 통계 인용
#   - 의도적으로 제외:
#       · Josh Bersin → seed에 이미 `josh-bersin` 존재. dedup으로 차단되어 슬롯 낭비.
#       · Deloitte Human Capital → McKinsey와 동일 niche 중복.
#       · 삼성 반도체 뉴스룸 → tag `manufacturing-semiconductor`가 tags.json에 없어
#         산업군 매칭 자체가 불가능. 게다가 사내 PR성 콘텐츠.
#       · 파이낸셜뉴스 금융 → seed의 `mk-finance`·`kif` 중복.
#       · 헬로디디 바이오 → tag `pharma-bio` 부재 + seed의 `yakup`(약업닷컴) 중복.
CANDIDATE_POOL: list[dict] = [
    # ---- A. 글로벌 HR/HRD 리서치 — 임원·전략 직군 보강 -----------------------
    {
        "channel_id": "shrm-insights",
        "name": "SHRM — Society for Human Resource Management",
        "url": "https://www.shrm.org/topics-tools/news",
        "fetch_method": "crawl",
        "tags_hint": {"discipline": ["hr"], "industry": []},
        "rationale_hint": "글로벌 HR 정책·법규·컴플라이언스 (ATD가 L&D 중심이면 SHRM은 HR 전반)",
    },
    {
        "channel_id": "mckinsey-people-org",
        "name": "McKinsey — People & Organizational Performance",
        "url": "https://www.mckinsey.com/capabilities/people-and-organizational-performance/our-insights",
        "fetch_method": "crawl",
        "tags_hint": {"discipline": ["strategy-mgmt", "hr"], "industry": []},
        "rationale_hint": "글로벌 컨설팅 임원급 인사·조직 어젠다 — 콜드메일 임원 메시지 신뢰도",
    },
    {
        "channel_id": "mit-sloan-korea",
        "name": "MIT Sloan Management Review Korea",
        "url": "https://www.mitsloanreview.kr",
        "fetch_method": "crawl",
        "tags_hint": {"discipline": ["strategy-mgmt"], "industry": []},
        "rationale_hint": "임원·전략 학술 인사이트 (HBR Korea와 다른 학술 톤)",
    },
    # ---- B. 디지털 혁신·실무 보강 ----------------------------------------
    {
        "channel_id": "aitimes-kr",
        "name": "인공지능신문 (AI Times)",
        "url": "https://www.aitimes.kr",
        "fetch_method": "rss",
        "tags_hint": {"discipline": ["it-dx"], "industry": ["it-telecom"]},
        "rationale_hint": "AI·DX 도입 사례 — IT/DX 담당자 대상 PBL 워크숍 연결 트렌드",
    },
    {
        "channel_id": "linkedin-talent-blog",
        "name": "LinkedIn Talent Blog",
        "url": "https://www.linkedin.com/business/talent/blog",
        "fetch_method": "crawl",
        "tags_hint": {"discipline": ["hr", "hrd"], "industry": []},
        "rationale_hint": "글로벌 채용·인재 트렌드 + 한국 데이터 (linkedin-learning-report와 별개 매체)",
    },
    # ---- C. 시드 미커버 산업군 (콜드메일 도입부 공감 포인트) ----------------
    {
        "channel_id": "retail-magazine-kr",
        "name": "리테일매거진 (한국체인스토어협회)",
        "url": "https://www.retailing.co.kr",
        "fetch_method": "crawl",
        "tags_hint": {"discipline": ["strategy-mgmt"], "industry": ["distribution-supply"]},
        "rationale_hint": "유통/공급업 — seed에 전담 채널 없음. 콜드메일 도입부 공감 포인트",
    },
    {
        "channel_id": "korea-service-industry",
        "name": "서비스산업총연합회 — 정책·동향",
        "url": "https://www.kosfa.org",
        "fetch_method": "crawl",
        "tags_hint": {"discipline": ["strategy-mgmt"], "industry": ["service"]},
        "rationale_hint": "서비스업 — seed에 전담 채널 없음. 콜드메일 도입부 공감 포인트",
    },
    # ---- D. 국내 HR 통계 reference (콜드메일 통계 인용) ---------------------
    {
        "channel_id": "jobplanet-hr",
        "name": "잡플래닛 — HR 인사이트",
        "url": "https://www.jobplanet.co.kr/contents",
        "fetch_method": "crawl",
        "tags_hint": {"discipline": ["hr", "hrd"], "industry": []},
        "rationale_hint": "국내 이직률·기업 만족도 데이터 — 콜드메일 통계 reference",
    },
    # ---- E. 디코이 (관련성 게이트 false-positive 방지 테스트) ---------------
    {
        "channel_id": "cat-blog-decoy",
        "name": "취미 — 고양이 일기",
        "url": "https://example.com/cat-blog",
        "fetch_method": "crawl",
        "tags_hint": {"discipline": [], "industry": []},
        "rationale_hint": "관련성 게이트 false-positive 방지 테스트용 노이즈",
    },
]


GATE_SYSTEM = (
    "당신은 B2B 기업교육·HRD 도메인의 채널 큐레이터입니다. 새 채널 후보가 주어진 타깃(직군/산업군)에게 "
    "유의미한 트렌드 신호를 제공할지 판단하세요. 최종 용도는 '타깃 직군 임직원에게 보낼 콜드메일 본문 재료'입니다.\n"
    "\n"
    "판단 기준 (가점/감점):\n"
    "1) [+] HRD / L&D / 기업교육 / 인재개발 / 임직원 역량개발 도메인과 직접 관련, "
    "또는 해당 산업군의 시장·정책·인력 동향을 다룸.\n"
    "2) [+] 콜드메일 본문에 인용·도입부로 쓸 만한 1차 정보(통계·도입 사례·정책 변화·시장 진단)가 정기적으로 나옴.\n"
    "3) [+] 기존 트렌드 채널이 다루지 않는 새로운 관점·산업군을 보강함.\n"
    "4) [−] 단순 사내 PR·보도자료·자사 제품 홍보 출처 (신호 가치 낮음).\n"
    "5) [−] 콘텐츠가 K-12 / 대학 입시 / 사교육 등 B2C 교육 위주 (B2B 기업교육 맥락 부재).\n"
    "6) [−] 타깃과 무관한 도메인 (취미·연예·스포츠 등).\n"
    "\n"
    "score 가이드:\n"
    "  0.0–0.3 = 무관 또는 PR성 출처\n"
    "  0.4–0.5 = 약한 신호 (도메인 일부만 겹침)\n"
    "  0.6–0.75 = 명확한 신호 (통과 권장)\n"
    "  0.8–1.0 = 핵심 채널 (시드에 즉시 편입 가치)\n"
    "\n"
    "출력은 정확히 다음 JSON 스키마: {\"score\": number(0~1), \"rationale\": string}. "
    "rationale은 한국어 1~2문장으로 가점·감점 근거를 명시. 다른 텍스트는 출력하지 마세요."
)


def _weak_topics(trends: list[dict], min_priority_quantile: float = 0.5, max_spread: int = 2) -> list[dict]:
    """High-priority topics that only show up in <= max_spread channels."""
    if not trends:
        return []
    sorted_p = sorted(t["priority"] for t in trends)
    cut = sorted_p[int(len(sorted_p) * min_priority_quantile)] if sorted_p else 0
    return [t for t in trends if t["priority"] >= cut and t["spread_score"] <= max_spread]


def _normalize(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").lower())


def discover(
    trends: list[dict],
    channels: list[dict],
    target_tags: dict[str, list[str]],
    log,
) -> list[dict]:
    """Run the relevance gate over CANDIDATE_POOL, return induct-ready entries."""
    weak_spread_cutoff = int(os.getenv("DISCOVER_WEAK_TOPIC_MAX_SPREAD", "4"))
    weak = _weak_topics(trends, max_spread=weak_spread_cutoff)
    log(f"확산도 부족 주제 {len(weak)}개 식별 (priority 상위, spread ≤ {weak_spread_cutoff})")
    if not weak:
        log("탐색 트리거 없음 — 모듈 4 종료")
        return []

    existing_ids = {c["channel_id"] for c in channels}
    existing_domains = {_normalize(c.get("url", "")) for c in channels}
    threshold = float(os.getenv("RELEVANCE_THRESHOLD", "0.6"))
    budget = int(os.getenv("MAX_NEW_CHANNELS_PER_CYCLE", "3"))
    mode = llm_mode()

    inducted: list[dict] = []
    model_name = GATE_MODEL if mode != "mock" else "—"
    log(f"관련성 게이트 시작 ({mode} 모드, 모델 {model_name}, 임계값 {threshold}, 신규 채널 예산 {budget})")
    target_label = _describe_tags(target_tags)

    for cand in CANDIDATE_POOL:
        if len(inducted) >= budget:
            log(f"예산 상한({budget}) 도달, 탐색 종료")
            break
        if cand["channel_id"] in existing_ids:
            continue
        if _normalize(cand["url"]) in existing_domains:
            continue

        # Score via LLM or mock.
        if mode != "mock":
            try:
                prompt = (
                    f"타깃: {target_label}\n"
                    f"후보 채널 이름: {cand['name']}\n"
                    f"후보 채널 URL: {cand['url']}\n"
                    f"후보 채널 설명(힌트): {cand['rationale_hint']}\n\n"
                    "이 채널이 타깃에게 유의미한가? JSON으로 답하세요."
                )
                res = call_json(prompt, system=GATE_SYSTEM, max_tokens=250, model=GATE_MODEL)
                score = float(res.get("score", 0.0))
                rationale = res.get("rationale", "")
            except Exception as e:
                log(f"  · {cand['name']}: LLM 실패 → mock fallback ({e})")
                res = mock_relevance_score(cand["name"], target_tags)
                score, rationale = res["score"], res["rationale"]
        else:
            res = mock_relevance_score(cand["name"], target_tags)
            score, rationale = res["score"], res["rationale"]
            # Honour the hint so the mock picks plausible channels.
            disc_overlap = set(cand["tags_hint"].get("discipline", [])) & set(target_tags.get("discipline", []))
            ind_overlap = set(cand["tags_hint"].get("industry", [])) & set(target_tags.get("industry", []))
            if disc_overlap or ind_overlap:
                score = min(1.0, score + 0.35)
                rationale = f"태그 매칭 ({', '.join(disc_overlap | ind_overlap)})"
            if "cat-blog" in cand["channel_id"]:
                score = 0.05
                rationale = "타깃과 무관"

        verdict = "통과" if score >= threshold else "탈락"
        log(f"  · {cand['name']}: score={score:.2f} → {verdict} ({rationale})")

        if score < threshold:
            continue

        new_ch = {
            "channel_id": cand["channel_id"],
            "name": cand["name"],
            "url": cand["url"],
            "rss_url": None,
            "fetch_method": cand["fetch_method"],
            "weight": 0.35,  # low initial weight per spec §3.1
            "tags": cand["tags_hint"],
            "origin": "discovered",
            "purpose": "trend",
            "last_fetched_at": None,
            "performance_history": [{"cycle": 0, "signal_confirmed": False, "delta": 0.0, "note": f"relevance={score:.2f}"}],
            "relevance_score": round(score, 3),
            "rationale": rationale,
        }
        inducted.append(new_ch)

    log(f"최종 편입: {len(inducted)}개 (낮은 초기 가중치 0.35)")
    return inducted


def _describe_tags(target_tags: dict[str, list[str]]) -> str:
    from trend.storage import load_tags
    tags = load_tags()
    disc_lbl = ", ".join(t["label"] for t in tags["discipline"] if t["id"] in target_tags.get("discipline", []))
    ind_lbl = ", ".join(t["label"] for t in tags["industry"] if t["id"] in target_tags.get("industry", []))
    out = []
    if disc_lbl:
        out.append(f"직군: {disc_lbl}")
    if ind_lbl:
        out.append(f"산업군: {ind_lbl}")
    return " / ".join(out) or "(태그 없음)"
