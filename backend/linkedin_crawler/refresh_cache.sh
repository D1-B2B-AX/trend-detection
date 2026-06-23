#!/bin/bash
# 하루 1회 LinkedIn 캐시 갱신 — launchd(com.day1.linkedin-cache)가 호출.
# 실수집(headless, 태그당 10건). 세션 만료/playwright 미설치 시 0건이면 기존 캐시 보존.
# 로그: refresh_cache.log
cd "$(dirname "$0")" || exit 1
echo "=== $(date '+%Y-%m-%d %H:%M:%S') refresh start ===" >> refresh_cache.log
.venv/bin/python collect_to_cache.py --headless --per-tag 10 >> refresh_cache.log 2>&1
echo "=== done (exit $?) ===" >> refresh_cache.log
