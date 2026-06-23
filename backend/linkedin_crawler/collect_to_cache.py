"""linkedin_crawler 로 LinkedIn 포스트를 수집해 trend 파이프라인이 읽을 캐시로 저장.

trend/modules/fetch.py 의 `linkedin_cache` 채널이 이 캐시(linkedin_posts_cache.json)를 읽어
parse → LLM 태깅 → 집계 → discover 를 거쳐 대시보드 트렌드에 LinkedIn 시그널을 반영한다.

태그별 검색단위:
  실수집 모드는 **태그(직군/산업)마다 별도 검색**을 돌리고, 각 포스트에 그 태그의 슬러그를
  스탬프(disciplines/industries)한다. 트렌드 사이클은 자신이 고른 태그 세그먼트만 흘려보낸다.

사용:
  python collect_to_cache.py                 # 태그별 LinkedIn 실수집(headed 로그인 1회) → 캐시
  python collect_to_cache.py --headless      # headless(저장된 linkedin_state.json 필요)
  python collect_to_cache.py --mock          # playwright 없이 내장 mock 포스트로 캐시(데모)

전제(실수집): `pip install playwright && playwright install chromium`
"""
import argparse
import hashlib
import json
import os
from datetime import datetime

from crawler import LinkedInTrendCrawler

CACHE = os.path.join(os.path.dirname(__file__), "linkedin_posts_cache.json")

# 크롤러 라벨 → 트렌드 슬러그 (trend/data/tags.json 기준)
DISC_SLUG = {"HRD": "hrd", "HR": "hr", "전략경영": "strategy-mgmt", "IT-DX": "it-dx", "IT·DX": "it-dx", "기타": "etc"}
IND_SLUG = {
    "IT/정보통신업": "it-telecom", "제조생산/건설업": "manufacturing-construction", "서비스업": "service",
    "유통/공급업": "distribution-supply", "금융/보험업": "finance-insurance", "기타": "etc",
}
DEFAULT_DISC = ["HRD", "HR", "전략경영", "IT-DX"]
DEFAULT_IND = ["IT/정보통신업", "제조생산/건설업", "서비스업", "유통/공급업", "금융/보험업"]


def _key(post: dict) -> str:
    return post.get("url") or "h_" + hashlib.sha1((post.get("content") or "").encode("utf-8")).hexdigest()[:12]


def _merge(acc: dict, posts: list, disc_slug=None, ind_slug=None) -> None:
    """포스트를 누적하며 태그 슬러그를 합친다(여러 태그 검색에 걸린 포스트는 스탬프 누적)."""
    for p in posts:
        k = _key(p)
        e = acc.get(k)
        if not e:
            e = dict(p)
            e["disciplines"] = []
            e["industries"] = []
            acc[k] = e
        if disc_slug and disc_slug not in e["disciplines"]:
            e["disciplines"].append(disc_slug)
        if ind_slug and ind_slug not in e["industries"]:
            e["industries"].append(ind_slug)


def main() -> None:
    ap = argparse.ArgumentParser(description="태그별 LinkedIn 수집 → trend 캐시 저장")
    ap.add_argument("--mock", action="store_true", help="playwright 없이 mock 포스트로 캐시(데모)")
    ap.add_argument("--headless", action="store_true", help="headless 수집(저장된 세션 필요)")
    ap.add_argument("--per-tag", type=int, default=10, dest="per_tag", help="태그(직군/산업)당 수집 상한 (기본 10)")
    ap.add_argument("--disciplines", nargs="*", default=DEFAULT_DISC)
    ap.add_argument("--industries", nargs="*", default=DEFAULT_IND)
    args = ap.parse_args()

    c = LinkedInTrendCrawler()
    c.linkedin_max_posts = args.per_tag  # 태그별 검색마다 이 개수에서 멈춤
    acc: dict = {}

    if args.mock:
        # mock 포스트는 자체 disciplines/industries 라벨을 갖고 있음 → 슬러그로 변환해 스탬프.
        posts = c.get_mock_data(args.disciplines, args.industries, count=30)
        for p in posts:
            p["disciplines"] = [DISC_SLUG[x] for x in p.get("disciplines", []) if x in DISC_SLUG]
            p["industries"] = [IND_SLUG[x] for x in p.get("industries", []) if x in IND_SLUG]
            acc[_key(p)] = p
        source = "mock"
        print(f"[mock] 내장 포스트 {len(acc)}건 (태그 스탬프 완료)")
    else:
        source = "linkedin"
        # 태그마다 별도 검색 → 검색단위 분리. storage_state 재사용으로 로그인은 최초 1회.
        for d in args.disciplines:
            print(f"\n=== 직군 검색: {d} (상한 {args.per_tag}) ===")
            res = c.run_playwright_crawl([d], [], use_headed=not args.headless)
            for line in res.get("logs", []):
                print(line)
            _merge(acc, res.get("posts", [])[: args.per_tag], disc_slug=DISC_SLUG.get(d))
        for ind in args.industries:
            print(f"\n=== 산업 검색: {ind} (상한 {args.per_tag}) ===")
            res = c.run_playwright_crawl([], [ind], use_headed=not args.headless)
            for line in res.get("logs", []):
                print(line)
            _merge(acc, res.get("posts", [])[: args.per_tag], ind_slug=IND_SLUG.get(ind))

    posts = list(acc.values())

    # 빈 수집 보호 — 실수집이 0건이면(세션 만료/playwright 미설치 등) 기존 캐시를 덮지 않는다.
    if source == "linkedin" and not posts and os.path.exists(CACHE):
        print("⚠ 실수집 0건 — 기존 캐시 보존(덮어쓰지 않음). LinkedIn 세션 만료 또는 playwright 미설치 가능.")
        return
    payload = {
        "collected_at": datetime.now().isoformat(timespec="seconds"),
        "source": source,
        "disciplines": args.disciplines,
        "industries": args.industries,
        "posts": posts,
    }
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    # 태그별 분포 요약
    from collections import Counter
    dc, ic = Counter(), Counter()
    for p in posts:
        for s in p.get("disciplines", []):
            dc[s] += 1
        for s in p.get("industries", []):
            ic[s] += 1
    print(f"\n캐시 저장: {CACHE}  ({len(posts)}건, source={source})")
    print(f"  직군 분포: {dict(dc)}")
    print(f"  산업 분포: {dict(ic)}")
    if not posts:
        print("⚠ 수집 0건 — headed 로그인이 필요하거나(--mock 으로 데모), 태그를 넓혀보세요.")


if __name__ == "__main__":
    main()
