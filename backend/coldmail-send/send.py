"""콘텐츠 JSON(§3 형식)을 받아 추적 주입 후 Gmail SMTP로 발송한다.

  python send.py <content.json>

- 발송 전 사전 점검: to_email 유효 / opt_out / marketing_consent / approved
  → 위반 시 발송하지 않고 email_send_log에 status=excluded 기록
- 본문의 모든 <a href>는 /click 추적 링크로 래핑, </body> 앞에 /open 픽셀 삽입
- GMAIL_USER / GMAIL_APP_PASSWORD 없으면 DRY-RUN (실제 발송 X, 추적 HTML을 out/에 저장)

env: GMAIL_USER, GMAIL_APP_PASSWORD, TRACKING_BASE_URL, SENDER_ID(선택)
"""
import json
import os
import re
import smtplib
import ssl
import sys
import uuid
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import quote, urlencode

import store  # 발송·추적 데이터 접근(단일 진입점) — sqlite 기본 / DATABASE_URL 있으면 Postgres

BASE_URL = os.getenv("TRACKING_BASE_URL", "http://localhost:5050").strip().rstrip("/")
GMAIL_USER = (os.getenv("GMAIL_USER") or "").replace("\xa0", " ").strip() or None
# 앱비번: 모든 공백(\xa0 포함) 제거 — 복붙 시 섞이는 비ASCII 공백 방지
GMAIL_PW = "".join((os.getenv("GMAIL_APP_PASSWORD") or "").split()) or None
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _inject_tracking(html: str, send_id: str, lead: dict | None = None) -> str:
    """__LANDING__ 토큰을 실제 랜딩 URL로 치환, href를 /click 으로 래핑, /open 픽셀·수신거부 링크 삽입.

    lead(수신자 이름·이메일·회사)를 랜딩 URL 쿼리파라미터로 실어 보내 문의폼이 자동입력되게 한다
    (PG에선 customer 미연결 발송이라 DB로는 못 끌어옴 → URL로 전달).
    """
    params = {"send_id": send_id}
    lead = lead or {}
    if lead.get("name"):
        params["name"] = lead["name"]
    if lead.get("email"):
        params["email"] = lead["email"]
    if lead.get("company"):
        params["company"] = lead["company"]
    landing = f"{BASE_URL}/landing?{urlencode(params)}"
    html = (html or "").replace("__LANDING__", landing)
    counter = {"n": 0}

    def repl(m: re.Match) -> str:
        original = m.group(1)
        # CTA(랜딩) 링크는 의미있는 link_id(cta)로 태깅 → 클릭 블록 귀인. 나머지는 위치 기반 L{n}.
        if original == landing:
            link_id = "cta"
        else:
            counter["n"] += 1
            link_id = f"L{counter['n']}"
        return f'href="{BASE_URL}/click?send_id={send_id}&link_id={link_id}&to={quote(original, safe="")}"'

    wrapped = re.sub(r'href="([^"]+)"', repl, html or "")
    # 추적 픽셀 + 수신거부 링크 — href 래핑 뒤에 주입(직링크 유지: /click으로 감싸이지 않음).
    # 수신거부는 발신 평판 보호용 필수 신호(명세 §2.5) → 푸터 링크 + List-Unsubscribe 헤더.
    pixel = f'<img src="{BASE_URL}/open?send_id={send_id}" width="1" height="1" alt="" style="width:1px;height:1px;border:0;">'
    unsub = (
        f'<p style="margin-top:24px;font-size:12px;color:#94A3B8;text-align:center">'
        f'더 이상 받지 않으시려면 <a href="{BASE_URL}/unsubscribe?send_id={send_id}" '
        f'style="color:#94A3B8">수신거부</a></p>'
    )
    footer = unsub + pixel
    if "</body>" in wrapped:
        wrapped = wrapped.replace("</body>", footer + "</body>")
    else:
        wrapped = wrapped + footer
    return wrapped


def _precheck(item: dict) -> str | None:
    if item.get("approved") is not True:
        return "미승인(approved≠true)"
    if item.get("opt_out") is True:
        return "수신 거부"
    if item.get("marketing_consent") is False:
        return "마케팅 미동의"
    to = (item.get("to_email") or "").strip()
    if not to or not EMAIL_RE.match(to):
        return "이메일 형식 오류/공란"
    return None


def main() -> None:
    if len(sys.argv) < 2:
        print("usage: python send.py <content.json>")
        sys.exit(1)
    data = json.load(open(sys.argv[1], encoding="utf-8"))
    items = data if isinstance(data, list) else [data]

    sender = store.get_sender(os.getenv("SENDER_ID"))
    if not sender:
        # 데모 편의: 발송자 미등록 시 기본 발송자 자동 등록
        sid = store.ensure_default_sender("Day1 데모 발송자", GMAIL_USER or "demo@day1company.co.kr")
        print(f"발송자 미등록 → 기본 발송자 자동 등록: {sid}")
        sender = store.get_sender(sid)
    sender_id = sender.get("id") or sender.get("sender_id")
    # 발송자 표시명 — 로그인 프로필(SENDER_NAME) 우선, 없으면 DB 발송자명.
    sender_name = (os.getenv("SENDER_NAME") or "").strip() or sender.get("name") or "Day1"

    dry = not (GMAIL_USER and GMAIL_PW)
    if dry:
        print("⚠ GMAIL_USER/GMAIL_APP_PASSWORD 없음 → DRY-RUN (실제 발송 안 함, 추적 HTML을 out/에 저장)")
    out_dir = Path(__file__).parent / "out"
    out_dir.mkdir(exist_ok=True)

    sent = excluded = failed = 0
    for item in items:
        reason = _precheck(item)
        send_id = "SEND-" + uuid.uuid4().hex[:8]
        if reason:
            store.record_send(send_id, item, sender_id, "excluded", reason)
            excluded += 1
            print(f"  제외: {item.get('people_id')} — {reason}")
            continue

        lead = {
            "name": item.get("contact_name"),
            "email": item.get("contact_email") or item.get("to_email"),
            "company": item.get("company"),
        }
        html = _inject_tracking(item.get("body_html", ""), send_id, lead)
        if dry:
            (out_dir / f"{send_id}.html").write_text(html, encoding="utf-8")
            store.record_send(send_id, item, sender_id, "sent", "dry-run")
            store.save_landing(send_id, item)  # CTA 클릭 시 보여줄 랜딩 콘텐츠 저장
            sent += 1
            print(f"  (dry) {item['to_email']} ← {send_id} · out/{send_id}.html")
            continue
        try:
            # 한글 제목/본문 자동 UTF-8 인코딩 (\xa0 등 비ASCII 안전)
            msg = EmailMessage()
            msg["Subject"] = (item.get("subject") or "").replace("\xa0", " ")
            msg["From"] = f'{sender_name} <{GMAIL_USER}>'
            msg["To"] = item["to_email"]
            # 원클릭 수신거부 — 실인박스 발신 평판 보호 + 부정신호 수집(명세 §2.5)
            msg["List-Unsubscribe"] = f"<{BASE_URL}/unsubscribe?send_id={send_id}>"
            msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
            msg.set_content("이 메일은 HTML 형식입니다. HTML을 지원하는 클라이언트에서 확인하세요.")
            msg.add_alternative(html, subtype="html")
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context()) as smtp:
                smtp.login(GMAIL_USER, GMAIL_PW)
                smtp.send_message(msg)
            store.record_send(send_id, item, sender_id, "sent")
            store.save_landing(send_id, item)  # CTA 클릭 시 보여줄 랜딩 콘텐츠 저장
            sent += 1
            print(f"  발송: {item['to_email']} ← {send_id}")
        except Exception as e:
            store.record_send(send_id, item, sender_id, "failed", str(e)[:200])
            failed += 1
            print(f"  실패: {item.get('to_email')} — {type(e).__name__}: {e}")

    print(f"완료 — 발송 {sent} · 제외 {excluded} · 실패 {failed}")


if __name__ == "__main__":
    main()
