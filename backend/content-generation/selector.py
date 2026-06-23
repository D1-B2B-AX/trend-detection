"""Stage 1 — 대상자 추출: 태그 매칭 + 주기성 필터 + 우선순위 점수 → 상위 N (명세서 §5)."""
from datetime import datetime

import config


def _days_between(later: str, earlier: str) -> int:
    return (datetime.strptime(later, "%Y-%m-%d") - datetime.strptime(earlier, "%Y-%m-%d")).days


def select_contacts(contacts, trends, send_index, cfg=config, log=print, target_ids=None, exact=False) -> list[dict]:
    run_date = cfg.RUN_DATE
    out: list[dict] = []
    dropped = {"no_tag_match": 0, "too_recent": 0}

    # target_ids 가 오면(2단계에서 발송일 기준 샘플링) 그 명단 + 데모만 생성(필터 우회).
    # exact=True 면 데모 자동 포함 없이 '지정 명단만' 생성한다(시연 모드: 1명만).
    target_set = set(target_ids or [])
    restrict = bool(target_set)

    for c in contacts:
        # forced = 지정 타깃, 또는 데모(exact 아닐 때만 항상 포함) → 매칭·주기성 필터 우회.
        is_demo = bool(c.get("is_demo"))
        forced = (c["contact_id"] in target_set) or (is_demo and not exact)
        if restrict and not forced:
            continue  # 지정 명단 (+ exact 아니면 데모)

        ctags = set(c.get("tags", []))
        matched = [t for t in trends if ctags & set(t.get("target_tags", []))]
        if not matched:
            if forced and trends:
                matched = trends[:1]  # 매칭 트렌드 없으면 첫 트렌드로 연결(지정/데모 항상 노출)
            else:
                dropped["no_tag_match"] += 1
                continue

        # 주기성: 마지막 발송일 = contact.last_email_sent_at > send_index > None(미발송)
        last = c.get("last_email_sent_at") or send_index.get(c["contact_id"])
        gap = None
        if last:
            try:
                gap = _days_between(run_date, last)
            except ValueError:
                gap = None
            if gap is not None and gap < cfg.MIN_GAP_DAYS and not forced:
                dropped["too_recent"] += 1
                continue

        primary = max(matched, key=lambda t: len(ctags & set(t.get("target_tags", []))))
        e = dict(c)
        e["matched_trends"] = [t["trend_id"] for t in matched]
        e["primary_trend"] = primary
        e["_gap_days"] = gap if gap is not None else 10**9  # 미발송 = 최우선(가장 오래됨)
        e["is_demo"] = is_demo
        out.append(e)

    # 데모 핀(항상 최상단) → 발송일 오래된 순(우선순위 점수는 사용하지 않음)
    out.sort(key=lambda x: (x.get("is_demo", False), x["_gap_days"]), reverse=True)
    log(f"  태그매칭 제외 {dropped['no_tag_match']} · 너무최근(<{cfg.MIN_GAP_DAYS}일) 제외 {dropped['too_recent']} · 통과 {len(out)}")
    if restrict:
        log(f"  지정 타깃 모드 — 지정 {len(target_set)}명 + 데모 = {len(out)}명 전원 생성")
        return out  # 2단계 지정 명단은 limit 없이 전원 생성
    if len(out) < cfg.TARGET_COUNT:
        log(f"  ⚠ 통과자({len(out)})가 목표({cfg.TARGET_COUNT}) 미만 — 전원 반환")
    return out[: cfg.TARGET_COUNT]
