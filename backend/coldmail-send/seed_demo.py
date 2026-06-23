"""데모용 발송·추적 이력 시드 — store 모듈 경유로 sqlite/Postgres 양쪽에 적재.

DATABASE_URL 이 있으면 Postgres(email_send/behavior_event), 없으면 sqlite(tracking_log.db).
재실행 가능 — store.clear_events() 로 기존 발송/행동을 비우고 다시 채운다(idempotent).
배포 preDeployCommand 에서 자동 실행 → 4단계 행동 이력 + 주간 인사이트 리포트 데모 데이터.
이름·회사는 content-generation/data/contacts.json(비식별 Salesmap 모델) 기반.

  python seed_demo.py                    # 로컬 sqlite
  DATABASE_URL=... python seed_demo.py   # 배포 Postgres

주의(PG): 발송이 customer 와 연결되려면 contact_id 가 customer.id 에 존재해야 한다(없으면
customer_id NULL — 발송·행동 카운트/리포트는 정상이나 수신자 이름은 비어 보일 수 있음).
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))  # 같은 폴더의 store 모듈 import (하이픈 폴더라 패키지 import 불가)
import store  # noqa: E402

CONTACTS = HERE.parent / "content-generation" / "data" / "contacts.json"

SUBJECTS = [
    "[트렌드 키워드] 생성형 AI 도입 확대 — {company} 맞춤 제안",
    "{name}님, 동종업계 AI 교육 도입 사례 보내드립니다",
    "[자료/가이드] 직무별 AI 활용 커리큘럼 제안서",
    "{company} AI 스킬 진단, 무료로 받아보세요",
    "AX 전환 어디서부터? {name}님을 위한 가이드",
    "[체험] 생성형 AI 실무 워크숍 데모 계정 안내",
]

# 퍼널(결정적) — 발송 20: 열람 13 · 클릭 7 · 문의 3 · 챗봇 4 · 수신거부 1
OPEN = {0, 1, 2, 3, 5, 6, 8, 9, 11, 12, 14, 16, 17}
CLICK = {0, 2, 3, 6, 9, 12, 16}
INQUIRY = {0, 3, 12}
CHATBOT = {1, 2, 7, 14}
UNSUB = {18}

CHAT_Q = [
    "도입 사례가 있나요? → 동종업계 적용 사례를 안내드렸습니다.",
    "교육 기간과 비용은? → 담당자가 정확히 안내드리겠습니다.",
    "데모 계정 받을 수 있나요? → 신청 폼을 안내드렸습니다.",
    "AX 진단은 어떻게 진행되나요? → 진단 절차를 안내드렸습니다.",
]


def demo_people() -> list[dict]:
    cs = json.load(open(CONTACTS, encoding="utf-8"))["contacts"]
    demo = [c for c in cs if c.get("is_demo")]
    rest = [c for c in cs if not c.get("is_demo")][: 20 - len(demo)]
    return (demo + rest)[:20]


def demo_payload() -> list[dict]:
    """store.events_payload()와 동일한 형식의 데모 행동이력(발송20+퍼널) — DB 없이 in-memory 생성.

    시연 모드에서 4단계/리포트가 DB 상태와 무관하게 항상 같은 mock 이력을 보여주기 위함.
    (DB 시드는 초기화/재배포로 사라질 수 있어 시연용으로는 in-memory가 안전.)
    """
    import datetime as _dt

    now = _dt.datetime.now()
    out, n_chat = [], 0
    for i, c in enumerate(demo_people()):
        base = now - _dt.timedelta(days=6 - (i % 7), hours=(i * 7) % 24, minutes=(i * 13) % 60)
        evs: list[dict] = []

        def ev(etype: str, detail: str, delay: int) -> None:
            evs.append({"event_type": etype, "event_detail": detail,
                        "occurred_at": (base + _dt.timedelta(minutes=delay)).isoformat(timespec="seconds")})

        if i in OPEN:
            ev("open", "", 55 + (i % 30))
        if i in CLICK:
            ev("click", "cta", 130 + (i % 40))
        if i in INQUIRY:
            ev("form_submit", "스킬 진단 신청", 200 + (i % 30))
        if i in CHATBOT:
            ev("chatbot_query", CHAT_Q[n_chat % len(CHAT_Q)], 150 + (i % 25))
            n_chat += 1
        if i in UNSUB:
            ev("unsubscribe", "", 300)
        out.append({"send_id": f"SEND-DEMO-{i:02d}", "people_id": c["contact_id"], "archetype": None,
                    "subject": SUBJECTS[i % len(SUBJECTS)].format(name=c["name"], company=c["company"]),
                    "status": "sent", "events": evs})
    return out


def main() -> None:
    people = demo_people()

    backend = "Postgres" if store.pg_enabled() else "sqlite"
    store.clear_events()  # 기존 발송/행동 전부 비움(재실행 가능)
    sid = store.ensure_default_sender("Day1 데모 발송자", "hello@day1company.co.kr")

    n_chat = 0
    for i, c in enumerate(people):
        send_id = f"SEND-DEMO-{i:02d}"
        subject = SUBJECTS[i % len(SUBJECTS)].format(name=c["name"], company=c["company"])
        to_email = f"{c['contact_id'].replace('-', '').lower()}@example.co.kr"
        item = {"people_id": c["contact_id"], "archetype": None, "subject": subject, "to_email": to_email}
        store.record_send(send_id, item, sid, "sent")
        if i in OPEN:
            store.log_event(send_id, "open", "")
        if i in CLICK:
            store.log_event(send_id, "click", "cta")
        if i in INQUIRY:
            store.log_event(send_id, "form_submit", "스킬 진단 신청")
        if i in CHATBOT:
            store.log_event(send_id, "chatbot_query", CHAT_Q[n_chat % len(CHAT_Q)])
            n_chat += 1
        if i in UNSUB:
            store.log_event(send_id, "unsubscribe", "")

    print(f"시드 완료 ({backend}): 발송 {len(people)} · 열람 {len(OPEN)} · 클릭 {len(CLICK)} "
          f"· 문의 {len(INQUIRY)} · 챗봇 {len(CHATBOT)} · 수신거부 {len(UNSUB)}")


if __name__ == "__main__":
    main()
