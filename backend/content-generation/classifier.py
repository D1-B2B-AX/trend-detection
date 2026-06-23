"""Stage 2 — 규칙 기반 분류: segment_flags 누적 (명세서 §6). 배타적 아님."""


def classify(contact: dict) -> dict:
    flags: list[str] = []
    detail: dict = {}

    if contact.get("deal_fail_reason"):
        flags.append("has_fail_history")
        detail["has_fail_history"] = contact["deal_fail_reason"]

    sem = contact.get("seminar")
    if sem and sem.get("attended"):
        flags.append("seminar_attendee")
        detail["seminar_attendee"] = sem.get("date")

    subs = contact.get("newsletter_subscriptions", []) or []
    if "AX_letter" in subs:
        flags.append("ax_subscriber")
        detail["ax_subscriber"] = True
    if "HRD_letter" in subs:
        flags.append("hrd_subscriber")
        detail["hrd_subscriber"] = True

    if not flags:  # 다른 flag가 하나도 없을 때만
        flags.append("cold")

    return {"contact_id": contact["contact_id"], "segment_flags": flags, "flag_detail": detail}
