"""FastAPI app: REST endpoints + SSE stream for pipeline."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

load_dotenv()

from llm import llm_mode, models_in_use  # noqa: E402  (load_dotenv first)
from trend.pipeline import run_cycle  # noqa: E402
from trend.storage import load_channels, load_tags, reset_channels  # noqa: E402


app = FastAPI(title="Trend Detection Module", version="0.1.0")


def _cors_origins_from_env() -> list[str]:
    raw = os.getenv("CORS_ALLOW_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    origins = [o.strip() for o in raw.split(",") if o.strip()]
    return origins or ["http://localhost:3000"]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins_from_env(),
    # 배포 프론트(onrender 서브도메인) 전부 허용 — env(CORS_ALLOW_ORIGINS) 설정이 안 먹어도 동작.
    allow_origin_regex=r"https://.*\.onrender\.com",
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "llm_mode": llm_mode(), **models_in_use()}


@app.get("/api/tags")
def get_tags() -> dict:
    return load_tags()


@app.get("/api/channels")
def get_channels() -> list[dict]:
    return load_channels()


@app.post("/api/channels/reset")
def post_reset_channels() -> dict:
    reset_channels()
    return {"ok": True, "channels": len(load_channels())}


class RunRequest(BaseModel):
    discipline: list[str] = []
    industry: list[str] = []
    data_source: str = "rss"  # 'mock' | 'rss'
    persist: bool = True
    demo_mode: bool = False


@app.post("/api/run")
async def run(req: RunRequest):
    if req.data_source not in {"mock", "rss"}:
        raise HTTPException(400, "data_source must be 'mock' or 'rss'")
    target_tags = {"discipline": req.discipline, "industry": req.industry}

    async def event_gen():
        async for ev in run_cycle(
            target_tags,
            data_source=req.data_source,
            persist=req.persist,
            demo_mode=req.demo_mode,
        ):
            yield {"event": ev["type"], "data": json.dumps(ev, ensure_ascii=False)}

    return EventSourceResponse(event_gen())


# ---- 발송 · 추적 (4단계) — content-generation 결과를 coldmail-send로 발송 -------
# 콘텐츠 생성은 content-generation 모듈(/api/content-gen)에서 처리한다.
# 여기서는 그 결과를 발송 어댑터(coldmail-send) 입력으로 내보내고 추적 로그를 중계한다.


def _send_body_html(c: dict) -> str:
    """발송용 완성 HTML — content-generation 이메일(body 텍스트 + CTA)을 HTML로.

    CTA href는 __LANDING__ 토큰. send.py가 발송 시점에 추적 서버의 실제 랜딩
    (`{BASE_URL}/landing?send_id=...`)으로 치환 → 클릭하면 우리가 만든 랜딩이 뜬다.
    """
    # 미리보기(cold-email)와 동일한 룩으로 맞춤 — 이메일 클라이언트는 클래스 미지원이라 인라인 CSS.
    # 미리보기: renderRich(**굵게**만 처리) + sans-serif·여유 줄간격. 여기서 동일 규칙을 인라인으로 재현.
    FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif"
    raw = c.get("body") or c.get("body_html") or ""
    body = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", raw).replace("\n", "<br>")  # **굵게** + 줄바꿈
    wrap = f"max-width:600px;margin:0 auto;color:#18181b;font-size:15px;line-height:1.7;font-family:{FONT};"
    parts = [f'<div style="{wrap}">', f"<div>{body}</div>"]
    if c.get("cta"):
        btn = (
            f"display:inline-block;background:#18181b;color:#ffffff;text-decoration:none;"
            f"padding:12px 22px;border-radius:6px;font-weight:600;font-size:15px;font-family:{FONT}"
        )
        parts.append(f'<p style="margin:22px 0;"><a href="__LANDING__" style="{btn}">{c["cta"]} →</a></p>')
    if c.get("closing"):  # 마무리 서명은 CTA 링크 '뒤'에 (드림은 CTA 다음)
        parts.append(f'<div style="margin-top:18px;color:#6b7280;">{c["closing"].replace(chr(10), "<br>")}</div>')
    parts.append("</div>")
    return '<body style="margin:0;padding:16px;background:#ffffff;">' + "".join(parts) + "</body>"


class ContentExportRequest(BaseModel):
    # 프론트 3단계 생성 결과: [{person_id, content}]
    items: list[dict]


def _coldmail_dir() -> Path:
    return Path(__file__).resolve().parent / "coldmail-send"


_store_mod = None


def _load_store():
    """coldmail-send/store.py 를 importlib로 1회 로드(하이픈 폴더라 일반 import 불가).

    백엔드와 추적 서버가 같은 DB(DATABASE_URL/sqlite)를 공유하므로, 행동 이력 읽기는
    추적 서버를 거치지 않고 store 로 직접 조회한다(추적 서버 미가동에도 동작).
    """
    global _store_mod
    if _store_mod is None:
        import importlib.util

        spec = importlib.util.spec_from_file_location("coldmail_store", _coldmail_dir() / "store.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _store_mod = mod
    return _store_mod


def _tracking_sends() -> tuple[list[dict] | None, str | None]:
    """행동 이력(발송별+이벤트) 조회 — 공유 DB 직접 읽기 우선, 실패 시 추적 서버 프록시."""
    try:
        return _load_store().events_payload(), None
    except Exception:
        base = os.getenv("TRACKING_BASE_URL", "http://localhost:5050")
        try:
            import httpx

            r = httpx.get(f"{base}/api/events", timeout=5.0)
            r.raise_for_status()
            return r.json(), None
        except Exception as e:
            return None, f"추적 데이터를 읽을 수 없습니다: {type(e).__name__}"


_seed_demo_mod = None


def _demo_events() -> list[dict]:
    """시연 모드 행동이력 — seed_demo.demo_payload()(발송20+퍼널, in-memory). DB 상태와 무관하게 항상 동일.

    시연 모드에선 DB 시드(초기화/재배포로 사라질 수 있음) 대신 이 in-memory 페이로드를 쓴다.
    """
    global _seed_demo_mod
    if _seed_demo_mod is None:
        import importlib.util
        import sys as _sys

        cs = str(_coldmail_dir())
        if cs not in _sys.path:
            _sys.path.append(cs)  # seed_demo 의 `import store` 해석용
        spec = importlib.util.spec_from_file_location("coldmail_seed_demo_ro", _coldmail_dir() / "seed_demo.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _seed_demo_mod = mod
    return _seed_demo_mod.demo_payload()


def _tunnel_url() -> str | None:
    """cloudflared 터널 공개 URL (dev-tunnel.js가 기록). 없으면 None."""
    f = _coldmail_dir() / "tunnel_url.txt"
    if f.exists():
        u = f.read_text(encoding="utf-8").strip()
        return u or None
    return None


def _build_content_out(items: list[dict]) -> list[dict]:
    out = []
    for it in items:
        c = it.get("content") or {}
        ctx = c.get("chatbot_ctx") or {}
        out.append(
            {
                "people_id": it.get("person_id") or c.get("contact_id"),
                "archetype": None,  # content-generation은 아키타입 대신 subject_variant 사용
                "subject": c.get("subject"),
                "body_html": _send_body_html(c),
                "cta": c.get("cta"),
                "approved": bool(it.get("approved", True)),  # 사람 검수 결과
                "to_email": it.get("to_email"),  # 타깃 본인 이메일 (프론트에서 전달)
                # 랜딩 문의폼 자동입력용 — 콘텐츠(생성 결과)의 이름·회사를 그대로 전달.
                # (데모 contact는 people.json에 없어 adapter의 people 조회로는 못 잡힘 → 여기서 직접 넘김)
                "contact_name": c.get("name"),
                "company": c.get("company"),
                # 랜딩 페이지(추적 서버 /landing)에서 쓸 콘텐츠 — CTA 클릭 시 노출
                "matched_product": ctx.get("product"),
                "matched_curriculum": None,
                "topic": ctx.get("topic"),
                "chatbot_context": ctx.get("qa_context"),
                "chatbot_tree": None,
            }
        )
    return out


def _write_content_out(out: list[dict]) -> Path:
    path = _coldmail_dir() / "content_out.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


@app.post("/api/send/export")
def content_export(req: ContentExportRequest) -> dict:
    """3단계 생성 결과를 발송 어댑터 입력(content_out.json)으로 내보낸다(파일만)."""
    out = _build_content_out(req.items)
    path = _write_content_out(out)
    return {"ok": True, "count": len(out), "path": str(path)}


class ContentSendRequest(BaseModel):
    items: list[dict]
    # UI에서 입력받는 발송 설정 (.env 대신). 비우면 .env 값/DRY-RUN.
    gmail_user: str | None = None
    gmail_app_password: str | None = None
    tracking_base_url: str | None = None  # ngrok 공개 URL (메일 속 추적 링크용)
    to_email: str | None = None  # 모든 발송을 이 주소로 (데모)
    sender_name: str | None = None  # 발송자 표시명 (로그인 프로필 이름) → 메일 From


@app.post("/api/send/send")
def content_send(req: ContentSendRequest) -> dict:
    """발송 전체 체인을 UI에서 실행 — export → adapter → send.py (서브프로세스).

    발송 설정(gmail_user/password/tracking_base_url/to_email)을 UI에서 받아 서브프로세스
    env로 주입. Gmail 자격이 없으면 send.py가 DRY-RUN(추적 HTML만 생성).
    """
    cs = _coldmail_dir()
    _write_content_out(_build_content_out(req.items))
    def _clean(s: str | None) -> str:
        # \xa0(줄바꿈 없는 공백) 등 비ASCII 공백까지 정리
        return (s or "").replace("\xa0", " ").strip()

    env = {**os.environ}
    if req.gmail_user:
        env["GMAIL_USER"] = _clean(req.gmail_user)
    if req.gmail_app_password:
        # 앱비번: 모든 공백 제거(일반 공백·\xa0·탭 등 — split()이 전부 처리)
        env["GMAIL_APP_PASSWORD"] = "".join((req.gmail_app_password or "").split())
    # 추적 URL: UI 입력 우선, 없으면 cloudflared 터널 자동 사용
    tracking = _clean(req.tracking_base_url).rstrip("/") if req.tracking_base_url else (_tunnel_url() or "")
    if tracking:
        env["TRACKING_BASE_URL"] = tracking
    if req.to_email:
        env["RECIPIENT_OVERRIDE"] = _clean(req.to_email)
    if req.sender_name:
        env["SENDER_NAME"] = _clean(req.sender_name)
    py = sys.executable  # 백엔드 venv python (adapter/send 는 표준 라이브러리)
    a = subprocess.run([py, "adapter.py", "content_out.json", "--out", "send_in.json"], cwd=cs, env=env, capture_output=True, text=True)
    s = subprocess.run([py, "send.py", "send_in.json"], cwd=cs, env=env, capture_output=True, text=True)
    dry = not (env.get("GMAIL_USER") and env.get("GMAIL_APP_PASSWORD"))
    return {
        "ok": s.returncode == 0,
        "dry_run": dry,
        "adapter": (a.stdout + a.stderr).strip(),
        "send": (s.stdout + s.stderr).strip(),
    }


class SimulateEventRequest(BaseModel):
    send_id: str
    event_type: str  # "open" | "click"


@app.post("/api/send/simulate-event")
def content_simulate_event(req: SimulateEventRequest) -> dict:
    """데모용 — 특정 발송 건에 열람/클릭 1건 발생. 공유 DB에 직접 기록(추적 서버 불필요)."""
    etype = "click" if req.event_type == "click" else "open"
    try:
        _load_store().log_event(req.send_id, etype, "cta" if etype == "click" else "")
        return {"ok": True}
    except Exception:
        # 폴백 — 추적 서버 프록시
        base = os.getenv("TRACKING_BASE_URL", "http://localhost:5050")
        try:
            import httpx

            with httpx.Client(timeout=5.0) as cl:
                if etype == "click":
                    cl.get(f"{base}/click", params={"send_id": req.send_id, "link_id": "L1", "to": "https://day1company.co.kr"})
                else:
                    cl.get(f"{base}/open", params={"send_id": req.send_id})
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": f"기록 실패: {type(e).__name__}"}


@app.post("/api/send/simulate")
def content_simulate() -> dict:
    """데모용 — 최근 발송 건에 열람/클릭을 시뮬레이션(추적 서버 /open·/click 호출)."""
    import sqlite3

    import httpx

    base = os.getenv("TRACKING_BASE_URL", "http://localhost:5050")
    db = _coldmail_dir() / "tracking_log.db"
    if not db.exists():
        return {"ok": False, "error": "tracking_log.db 없음 — 먼저 발송하세요.", "fired": 0}
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    sends = con.execute("SELECT send_id FROM email_send_log WHERE status='sent' ORDER BY sent_at DESC LIMIT 20").fetchall()
    con.close()
    fired = 0
    try:
        with httpx.Client(timeout=5.0) as cl:
            for r in sends:
                cl.get(f"{base}/open", params={"send_id": r["send_id"]})
                cl.get(f"{base}/click", params={"send_id": r["send_id"], "link_id": "L1", "to": "https://day1company.co.kr"})
                fired += 1
    except Exception as e:
        return {"ok": False, "error": f"추적 서버({base}) 연결 실패: {type(e).__name__}", "fired": fired}
    return {"ok": True, "fired": fired}


@app.get("/api/send/events")
def content_events(demo: bool = False) -> dict:
    """행동 이력 — 공유 DB에서 직접 조회(추적 서버 불필요). demo=true면 시연용 in-memory 데모 이력."""
    if demo:
        return {"ok": True, "events": _demo_events(), "demo": True}
    sends, err = _tracking_sends()
    if err:
        return {"ok": False, "error": err, "events": []}
    return {"ok": True, "events": sends}


class ChatbotEventRequest(BaseModel):
    people_id: str
    question: str
    answer: str = ""


@app.post("/api/send/chatbot-event")
def content_chatbot_event(req: ChatbotEventRequest) -> dict:
    """랜딩 챗봇 질의응답을 행동 시그널로 기록 — 추적 서버 /chatbot 으로 프록시.

    해당 people_id의 최신 발송 건에 연결(있으면) — 4단계 행동 이력에 질문+답이 표시됨.
    """
    base = os.getenv("TRACKING_BASE_URL", "http://localhost:5050")
    try:
        import httpx

        r = httpx.post(
            f"{base}/chatbot",
            json={"people_id": req.people_id, "question": req.question, "answer": req.answer},
            timeout=5.0,
        )
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"ok": False, "error": f"추적 서버({base}) 연결 실패: {type(e).__name__}"}


class ChatbotAskRequest(BaseModel):
    question: str
    product: str = ""
    curriculum: str = ""
    topic: str = ""
    cta: str = ""
    qa_context: str = ""
    history: list[dict] = []


_chatbot_qa_fn = None  # content-generation/chatbot_qa.answer_question 캐시


def _load_chatbot_qa():
    """content-generation/chatbot_qa.py 의 answer_question 을 1회 로드해 캐시.

    content-generation 은 하이픈 폴더라 일반 import가 안 되므로 importlib로 파일 로드.
    chatbot_qa 는 최상위 llm 모듈만 의존(이미 sys.path에 있음).
    """
    global _chatbot_qa_fn
    if _chatbot_qa_fn is None:
        import importlib.util

        path = _contentgen_dir() / "chatbot_qa.py"
        spec = importlib.util.spec_from_file_location("contentgen_chatbot_qa", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _chatbot_qa_fn = mod.answer_question
    return _chatbot_qa_fn


@app.post("/api/content-gen/chatbot-ask")
def content_chatbot_ask(req: ChatbotAskRequest) -> dict:
    """랜딩 챗봇 자유 입력 답변 — Gemini(키 없으면 mock)로 답변+후속질문 생성.

    답변 엔진은 content-generation/chatbot_qa.py. (하이픈 폴더라 importlib로 로드)
    저장은 별도(/api/send/chatbot-event)에서 처리 — 이 엔드포인트는 답변만 계산한다.
    """
    answer_question = _load_chatbot_qa()

    ctx = {
        "product": req.product,
        "curriculum": req.curriculum,
        "topic": req.topic,
        "cta": req.cta,
        "qa_context": req.qa_context,
    }
    out = answer_question(ctx, req.history, req.question)
    return {"ok": True, **out}


@app.get("/api/send/tunnel")
def content_tunnel() -> dict:
    """현재 cloudflared 공개 터널 URL (없으면 빈 문자열)."""
    return {"url": _tunnel_url() or ""}


@app.post("/api/send/clear-events")
def content_clear_events() -> dict:
    """행동 이력 초기화 — 추적 서버 /clear 으로 프록시 (발송/행동 로그 비움)."""
    base = os.getenv("TRACKING_BASE_URL", "http://localhost:5050")
    try:
        import httpx

        r = httpx.post(f"{base}/clear", timeout=5.0)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"ok": False, "error": f"추적 서버({base}) 연결 실패: {type(e).__name__}", "deleted": 0}


# ── 주간 리포트 (피드백 결과 집계 → PDF → 담당자 메일) ──────────────────────
class WeeklyReportRequest(BaseModel):
    sender_name: str = ""
    sender_email: str = ""        # 발송 계정 + 리포트 수신 주소(담당자)
    smtp_app_password: str = ""   # 비우면 DRY-RUN(파일 저장만)
    days: int = 7
    demo: bool = False            # 시연 모드 — 실 DB 대신 in-memory 데모 이력으로 리포트 생성


def _aggregate_events(sends: list[dict], days: int) -> tuple[dict, list[dict]]:
    from collections import Counter

    ev: Counter = Counter()
    per = []
    for s in sends:
        c = Counter(e.get("event_type") for e in s.get("events", []))
        ev.update(c)
        per.append({
            "people_id": s.get("people_id") or "-",
            "subject": s.get("subject") or "",
            "opens": c.get("open", 0),
            "clicks": c.get("click", 0),
            "inquiry": c.get("form_submit", 0) + c.get("seminar_apply", 0),
            "chatbot": c.get("chatbot_query", 0),
        })
    summary = {
        "period_days": days,
        "sends": len(sends),
        "opens": ev.get("open", 0),
        "clicks": ev.get("click", 0),
        "inquiries": ev.get("form_submit", 0) + ev.get("seminar_apply", 0),
        "chatbot": ev.get("chatbot_query", 0),
        "unsubscribes": ev.get("unsubscribe", 0),
        "spam": ev.get("spam", 0),
    }
    return summary, per


def _load_gen_emails() -> list[dict]:
    p = _contentgen_dir() / "output" / "personalized_emails.json"
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("emails", []) if p.exists() else []
    except Exception:
        return []


def _compute_breakdowns(sends: list[dict], emails: list[dict]) -> dict:
    """추적 이벤트(발송별)와 생성 이메일 메타(앵글·CTA·세그먼트)를 join해 세그먼트별 성과 산출."""
    from collections import Counter, defaultdict

    by_id = {e.get("contact_id"): e for e in emails}
    angle = defaultdict(lambda: {"sent": 0, "open": 0, "click": 0})
    cta = defaultdict(lambda: {"sent": 0, "click": 0, "inquiry": 0})
    seg = defaultdict(lambda: {"sent": 0, "open": 0, "click": 0})
    for s in sends:
        em = by_id.get(s.get("people_id"))
        if not em:
            continue
        c = Counter(e.get("event_type") for e in s.get("events", []))
        opened = 1 if c.get("open", 0) else 0
        clicked = 1 if c.get("click", 0) else 0
        inq = 1 if (c.get("form_submit", 0) + c.get("seminar_apply", 0)) else 0
        a = (em.get("subject_variant") or {}).get("lead_angle", "?")
        angle[a]["sent"] += 1; angle[a]["open"] += opened; angle[a]["click"] += clicked
        ct = em.get("cta_type") or "?"
        cta[ct]["sent"] += 1; cta[ct]["click"] += clicked; cta[ct]["inquiry"] += inq
        for f in em.get("segment_flags", []):
            seg[f]["sent"] += 1; seg[f]["open"] += opened; seg[f]["click"] += clicked
    return {"angle": dict(angle), "cta": dict(cta), "segment": dict(seg)}


def _rule_insights(summary: dict, bd: dict) -> dict:
    """LLM이 없을 때(mock/실패) 규칙 기반 인사이트·액션."""
    s = summary
    pct = lambda a, b: (100 * a / b) if b else 0  # noqa: E731
    ins, act = [], []
    if s["sends"]:
        ins.append(f"발송 {s['sends']}건 중 열람 {s['opens']}건(열람률 {pct(s['opens'], s['sends']):.0f}%) — 제목 단계 성과 지표.")
    if s["opens"]:
        ins.append(f"열람자 중 CTA 클릭 {s['clicks']}건(CTOR {pct(s['clicks'], s['opens']):.0f}%), 문의 {s['inquiries']}건 — 본문·CTA 전환 지표.")
    if bd["angle"]:
        b = max(bd["angle"].items(), key=lambda kv: pct(kv[1]["open"], kv[1]["sent"]))
        ins.append(f"제목 앵글 '{b[0]}' 열람률 {pct(b[1]['open'], b[1]['sent']):.0f}%로 최고 — 해당 앵글 노출 비중 확대 검토.")
    if bd["cta"]:
        b = max(bd["cta"].items(), key=lambda kv: pct(kv[1]["inquiry"], max(kv[1]["click"], 1)))
        ins.append(f"CTA 유형 '{b[0]}'의 클릭→문의 전환이 가장 높음 — 유사 세그먼트에 우선 적용.")
    if s["unsubscribes"] or s["spam"]:
        ins.append(f"부정신호: 수신거부 {s['unsubscribes']} · 스팸 {s['spam']} — 발송 빈도/타깃 적합도 점검(발신 평판 보호).")
        act.append("부정신호 발생 세그먼트는 발송 간격을 늘리고(휴면 60일) 콘텐츠 적합도를 재점검.")
    act.append("열람률 낮은 앵글은 제목 variant 교체, CTOR 낮으면 본문 첫 문장·CTA 문구 조정.")
    if s["inquiries"]:
        act.append(f"문의 {s['inquiries']}건은 영업 핸드오프 큐로 즉시 이관.")
    if not ins:
        ins = ["아직 행동 데이터가 충분치 않습니다. 발송 후 열람·클릭이 쌓이면 인사이트가 생성됩니다."]
    return {"insights": ins[:5], "actions": act[:4], "by": "rule"}


def _report_insights(summary: dict, bd: dict) -> dict:
    """LLM(Gemini)으로 데이터 근거 인사이트·액션 도출. 키 없거나 실패 시 규칙 기반 폴백."""
    try:
        from llm import PRO_MODEL, call_json, llm_mode

        if llm_mode() != "mock":
            data = {"summary": summary, "by_angle": bd["angle"], "by_cta": bd["cta"], "by_segment": bd["segment"]}
            prompt = (
                "다음은 B2B 콜드메일 사이클 주간 성과 데이터(JSON)다.\n"
                + json.dumps(data, ensure_ascii=False)
                + "\n\n이 데이터에 근거해 마케팅 담당자가 바로 활용할 '인사이트' 3~4개와 '다음 주 액션' 2~3개를 한국어로 도출하라. "
                "각 항목은 한 문장이고, 데이터 수치를 인용해 구체적으로. 데이터에 없는 내용은 추측하지 말 것. "
                '출력은 JSON: {"insights": [string], "actions": [string]}'
            )
            # 인사이트 도출은 추론 품질이 결과물 → Pro 사용(정책: 분석리포트=Pro).
            out = call_json(prompt, system="당신은 B2B 마케팅 그로스 분석가다. 데이터 근거로 간결하고 실행가능한 인사이트를 제시한다.",
                            model=PRO_MODEL, max_tokens=800, thinking_budget=0)
            if isinstance(out, dict) and out.get("insights"):
                return {
                    "insights": [str(x).strip() for x in out.get("insights", []) if str(x).strip()][:5],
                    "actions": [str(x).strip() for x in out.get("actions", []) if str(x).strip()][:4],
                    "by": "AI",
                }
    except Exception:
        pass
    return _rule_insights(summary, bd)


def _metric_scores(s: dict) -> tuple[list[dict], float, str]:
    """퍼널 지표를 0~1 점수로 환산(목표 대비) + 종합 등급. 게이지바·레이더·평가항목 공용."""
    rate = lambda a, b: (a / b) if b else 0.0  # noqa: E731
    neg = rate(s["unsubscribes"] + s["spam"], s["sends"])
    raw = [
        ("인지", "열람률 (open/sent)", rate(s["opens"], s["sends"]), 0.40),
        ("리드", "클릭 전환 CTOR (click/open)", rate(s["clicks"], s["opens"]), 0.30),
        ("유효리드", "문의 전환 (inquiry/click)", rate(s["inquiries"], s["clicks"]), 0.20),
        ("관심", "챗봇 참여 (chatbot/sent)", rate(s["chatbot"], s["sends"]), 0.25),
    ]
    metrics = [{"cat": c, "name": n, "value": v, "score": min(v / t, 1.0) if t else 0.0} for c, n, v, t in raw]
    metrics.append({"cat": "관계", "name": "발신 평판 (1−부정/sent)", "value": 1 - neg, "score": max(0.0, 1 - neg / 0.10)})
    overall = sum(m["score"] for m in metrics) / len(metrics) if metrics else 0.0
    grade = "A" if overall >= 0.75 else "B" if overall >= 0.55 else "C" if overall >= 0.35 else "D"
    return metrics, overall, grade


# 뮤트 팔레트 (톤다운) — 게이지/파이/등급 공용
_MUTE_LOW = (0.816, 0.529, 0.439)   # #D08770 (테라코타)
_MUTE_MID = (0.922, 0.796, 0.545)   # #EBCB8B (앰버)
_MUTE_HIGH = (0.639, 0.745, 0.549)  # #A3BE8C (세이지)
_PIE_PALETTE = ["#5E81AC", "#A3BE8C", "#EBCB8B", "#D08770", "#B48EAD", "#88C0D0", "#9CA3AF"]


def _score_bar(score: float):
    """나쁨→좋음 뮤트 그라데이션 게이지 바 + 현재 위치 마커(Drawing)."""
    from reportlab.graphics.shapes import Circle, Drawing, Rect
    from reportlab.lib import colors
    from reportlab.lib.units import mm

    def _lerp(a, b, t):
        return tuple(a[k] + (b[k] - a[k]) * t for k in range(3))

    W, H = 46 * mm, 4.6 * mm
    d = Drawing(W, H)
    n = 24
    for i in range(n):
        f = i / (n - 1)
        rgb = _lerp(_MUTE_LOW, _MUTE_MID, f * 2) if f < 0.5 else _lerp(_MUTE_MID, _MUTE_HIGH, (f - 0.5) * 2)
        d.add(Rect(i * W / n, 0, W / n + 0.6, H, fillColor=colors.Color(*rgb), strokeColor=None))
    mx = max(0.0, min(1.0, score)) * W
    d.add(Circle(mx, H / 2, H / 2 + 0.6, fillColor=colors.white, strokeColor=colors.HexColor("#475569"), strokeWidth=1.1))
    return d


def _pie(items: list[tuple], font: str):
    """카테고리 분포 파이차트(Drawing). items=[(label, value)], 값 0은 제외."""
    try:
        from reportlab.graphics.charts.piecharts import Pie
        from reportlab.graphics.shapes import Drawing
        from reportlab.lib import colors
        from reportlab.lib.units import mm

        items = [(k, v) for k, v in items if v]
        if not items:
            return None
        d = Drawing(82 * mm, 50 * mm)
        pie = Pie()
        pie.x, pie.y = 6 * mm, 5 * mm
        pie.width = pie.height = 40 * mm
        pie.data = [v for _, v in items]
        pie.labels = [f"{k} {v}" for k, v in items]
        pie.sideLabels = 1
        pie.slices.fontName = font
        pie.slices.fontSize = 7
        pie.slices.strokeColor = colors.white
        pie.slices.strokeWidth = 1
        for i in range(len(items)):
            pie.slices[i].fillColor = colors.HexColor(_PIE_PALETTE[i % len(_PIE_PALETTE)])
        d.add(pie)
        return d
    except Exception:
        return None


def _radar(metrics: list[dict], font: str):
    """퍼널 레이더(SpiderChart). 폰트/그리기 문제 시 None 반환 → 리포트는 계속 생성."""
    try:
        from reportlab.graphics.charts.spider import SpiderChart
        from reportlab.graphics.shapes import Drawing
        from reportlab.lib import colors
        from reportlab.lib.units import mm

        d = Drawing(72 * mm, 58 * mm)
        sp = SpiderChart()
        sp.x, sp.y, sp.width, sp.height = 14 * mm, 6 * mm, 44 * mm, 44 * mm
        sp.data = [[round(m["score"] * 100) for m in metrics]]
        sp.labels = [m["cat"] for m in metrics]
        sp.strands[0].strokeColor = colors.HexColor("#4F46E5")
        sp.strands[0].fillColor = colors.Color(0.31, 0.27, 0.9, 0.22)
        sp.strands[0].strokeWidth = 1.4
        for attr in ("strandLabels", "spokeLabels"):
            try:
                getattr(sp, attr).fontName = font
                getattr(sp, attr).fontSize = 7
            except Exception:
                pass
        d.add(sp)
        return d
    except Exception:
        return None


_ANGLE_KR = {"trend": "트렌드", "reference": "레퍼런스", "fail": "이탈재연결", "material": "자료제공"}
_GRADE_COLOR = {"A": "#2E7D5B", "B": "#3B5BA9", "C": "#B7791F", "D": "#C0432F"}  # 톤다운
_GRADE_NOTE = {"A": "우수 — 현 전략 유지·확대", "B": "양호 — 일부 단계 개선 여지",
               "C": "개선 필요 — 제목·CTA 점검", "D": "주의 — 타깃·콘텐츠 재설계"}


def _build_weekly_pdf(summary: dict, per: list[dict], bd: dict, insights: dict, sender_name: str) -> bytes:
    """주간 성과 리포트 PDF — 핵심 인사이트(최상단)·등급·레이더·게이지·파이차트. 뮤트 톤."""
    import io

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    pdfmetrics.registerFont(UnicodeCIDFont("HYSMyeongJo-Medium"))
    F = "HYSMyeongJo-Medium"
    INK, MUTE, LINE = colors.HexColor("#334155"), colors.HexColor("#64748B"), colors.HexColor("#E2E8F0")
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=18 * mm, bottomMargin=18 * mm)
    h = ParagraphStyle("h", fontName=F, fontSize=17, textColor=INK, spaceAfter=2, leading=21)
    sub = ParagraphStyle("s", fontName=F, fontSize=9, textColor=MUTE, spaceAfter=2, leading=13)
    sec = ParagraphStyle("sec", fontName=F, fontSize=12.5, textColor=colors.HexColor("#475569"), spaceBefore=15, spaceAfter=7, leading=16)
    body = ParagraphStyle("b", fontName=F, fontSize=10, textColor=INK, leading=16)
    li = ParagraphStyle("li", fontName=F, fontSize=10, textColor=INK, leading=15, spaceAfter=4)
    small = ParagraphStyle("sm", fontName=F, fontSize=9, textColor=MUTE, leading=13)

    metrics, overall, grade = _metric_scores(summary)
    gc = _GRADE_COLOR[grade]
    engine = "AI 분석(Gemini Pro)" if insights.get("by") == "AI" else "규칙 기반 분석"

    def bullets(items, color):
        return ListFlowable(
            [ListItem(Paragraph(x, ParagraphStyle("x", parent=li, textColor=colors.HexColor(color))), leftIndent=4, value="•") for x in items],
            bulletType="bullet", bulletColor=colors.HexColor(color), leftIndent=14, spaceBefore=2,
        )

    story = [
        Paragraph("Day1 콜드메일 주간 성과 리포트", h),
        Paragraph(f"담당자 {sender_name or '-'} · 최근 {summary['period_days']}일 누적 · 인사이트 {engine}", sub),
    ]

    # ── 1) 핵심 인사이트 (최상단) + 다음 주 액션 ──
    story += [Paragraph("핵심 인사이트", sec), bullets(insights["insights"], "#334155")]
    if insights.get("actions"):
        story += [Paragraph("다음 주 액션 (개선제안)", sec), bullets(insights["actions"], "#8C6D1F")]

    # ── 2) 종합 등급 + 퍼널 레이더 ──
    story += [Paragraph("종합 진단", sec)]
    grade_cell = [
        Paragraph("종합 등급", small),
        Paragraph(f'<font size="44" color="{gc}">{grade}</font>', ParagraphStyle("g", fontName=F, leading=48)),
        Paragraph(f'종합 점수 <font color="{gc}"><b>{overall*100:.0f}</b></font> / 100', body),
        Paragraph(_GRADE_NOTE[grade], small),
    ]
    radar = _radar(metrics, F)
    top = Table([[grade_cell, radar if radar is not None else Paragraph("", small)]], colWidths=[78 * mm, 92 * mm])
    top.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOX", (0, 0), (0, 0), 0.6, LINE), ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#F8FAFC")),
        ("LEFTPADDING", (0, 0), (0, 0), 12), ("RIGHTPADDING", (0, 0), (0, 0), 12),
        ("TOPPADDING", (0, 0), (0, 0), 10), ("BOTTOMPADDING", (0, 0), (0, 0), 10),
    ]))
    story.append(top)

    # ── 3) 평가항목 — 단계별 게이지 바(뮤트 그라데이션) ──
    story += [Paragraph("평가항목", sec)]

    def _verdict(sc):
        return ("양호", "#2E7D5B") if sc >= 0.66 else ("주의", "#B7791F") if sc >= 0.33 else ("미흡", "#C0432F")

    rows = [["단계", "지표", "나쁨 → 좋음", "값", "진단"]]
    for m in metrics:
        label, color = _verdict(m["score"])
        rows.append([
            Paragraph(m["cat"], small), Paragraph(m["name"], ParagraphStyle("n", parent=body, fontSize=9)),
            _score_bar(m["score"]), f"{m['value']*100:.0f}%",
            Paragraph(f'<font color="{color}"><b>{label}</b></font>', ParagraphStyle("v", fontName=F, fontSize=9)),
        ])
    tbl = Table(rows, colWidths=[20 * mm, 56 * mm, 50 * mm, 16 * mm, 16 * mm])
    tbl.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), F), ("FONTSIZE", (0, 0), (-1, 0), 9), ("TEXTCOLOR", (0, 0), (-1, 0), MUTE),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor("#CBD5E1")),
        ("LINEBELOW", (0, 1), (-1, -2), 0.3, colors.HexColor("#EEF1F5")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (3, 0), (4, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(tbl)

    # ── 4) 분포 파이차트 (행동 구성 + 제목 앵글) ──
    sends, opens, clicks, inq = summary["sends"], summary["opens"], summary["clicks"], summary["inquiries"]
    funnel_pie = _pie([("미열람", sends - opens), ("열람", opens - clicks), ("클릭", clicks - inq), ("문의", inq)], F)
    angle_pie = _pie([(_ANGLE_KR.get(k, k), v["sent"]) for k, v in bd.get("angle", {}).items()], F)
    pies = [c for c in (funnel_pie, angle_pie) if c is not None]
    if pies:
        story += [Paragraph("분포", sec)]
        caption = ParagraphStyle("cap", parent=small, alignment=1)
        labels = ["행동 구성", "제목 앵글"]
        head = [Paragraph(labels[i], caption) for i in range(len(pies))]
        ptbl = Table([head, list(pies)], colWidths=[85 * mm] * len(pies))
        ptbl.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, 0), 0)]))
        story.append(ptbl)

    # ── 5) 발송별 행동 (상위 8) ──
    story += [Paragraph("발송별 행동 (상위 8건)", sec)]
    rows = [["수신자", "제목", "열람", "클릭", "문의", "챗봇"]]
    for p in per[:8]:
        rows.append([p["people_id"], (p["subject"] or "")[:18], str(p["opens"]), str(p["clicks"]), str(p["inquiry"]), str(p["chatbot"])])
    t2 = Table(rows, colWidths=[26 * mm, 60 * mm, 15 * mm, 15 * mm, 15 * mm, 15 * mm])
    t2.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), F), ("FONTSIZE", (0, 0), (-1, -1), 8), ("TEXTCOLOR", (0, 0), (-1, 0), MUTE),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.HexColor("#CBD5E1")),
        ("LINEBELOW", (0, 1), (-1, -2), 0.3, colors.HexColor("#EEF1F5")),
        ("ALIGN", (2, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(t2)

    doc.build(story)
    return buf.getvalue()


def _email_pdf(to_email: str, app_pw: str, sender_name: str, pdf: bytes) -> None:
    import smtplib
    import ssl
    from email.message import EmailMessage

    msg = EmailMessage()
    msg["Subject"] = "[Day1] 콜드메일 주간 리포트"
    msg["From"] = f"{sender_name or 'Day1'} <{to_email}>"
    msg["To"] = to_email
    msg.set_content("이번 주 콜드메일 성과 리포트를 PDF로 첨부합니다. — Day1 Company")
    msg.add_attachment(pdf, maintype="application", subtype="pdf", filename="day1_weekly_report.pdf")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context()) as smtp:
        smtp.login(to_email, app_pw)
        smtp.send_message(msg)


@app.post("/api/send/weekly-report")
def weekly_report(req: WeeklyReportRequest) -> dict:
    """추적 피드백을 집계해 PDF 주간 리포트를 만들고 담당자(로그인 이메일)에게 발송.

    SMTP 앱비번이 없으면 DRY-RUN — PDF를 coldmail-send/out/ 에 저장만 한다.
    """
    if req.demo:
        sends, err = _demo_events(), None
    else:
        sends, err = _tracking_sends()
    if err:
        return {"ok": False, "error": err}

    summary, per = _aggregate_events(sends, req.days)
    breakdowns = _compute_breakdowns(sends, _load_gen_emails())
    insights = _report_insights(summary, breakdowns)  # Gemini Pro(키 없으면 규칙 기반)
    try:
        pdf = _build_weekly_pdf(summary, per, breakdowns, insights, req.sender_name)
    except Exception as e:
        return {"ok": False, "error": f"PDF 생성 실패(reportlab): {type(e).__name__}: {e}", "summary": summary}

    pw = "".join((req.smtp_app_password or "").split())
    if req.sender_email and pw:
        try:
            _email_pdf(req.sender_email, pw, req.sender_name, pdf)
            return {"ok": True, "sent": True, "to": req.sender_email, "summary": summary,
                    "insights": insights["insights"], "actions": insights.get("actions", []), "engine": insights.get("by")}
        except Exception as e:
            return {"ok": False, "error": f"메일 발송 실패: {type(e).__name__}: {e}", "summary": summary}

    out = _coldmail_dir() / "out"
    out.mkdir(parents=True, exist_ok=True)
    import datetime as _dt

    path = out / f"weekly_report_{_dt.date.today().isoformat()}.pdf"
    path.write_bytes(pdf)
    return {"ok": True, "sent": False, "dry_run": True, "path": str(path), "summary": summary,
            "insights": insights["insights"], "actions": insights.get("actions", []), "engine": insights.get("by")}


@app.get("/api/send/report-summary")
def report_summary(demo: bool = False) -> dict:
    """허브 미리보기용 경량 리포트 데이터 — 등급·지표 게이지·규칙 인사이트(PDF·메일·Pro 호출 없음)."""
    if demo:
        sends, err = _demo_events(), None
    else:
        sends, err = _tracking_sends()
    if err:
        return {"ok": False, "error": err}

    summary, _per = _aggregate_events(sends, 7)
    bd = _compute_breakdowns(sends, _load_gen_emails())
    metrics, overall, grade = _metric_scores(summary)
    ins = _rule_insights(summary, bd)  # 미리보기는 규칙 기반(Pro 미사용)
    return {
        "ok": True,
        "summary": summary,
        "grade": grade,
        "overall": round(overall * 100),
        "metrics": [
            {"cat": m["cat"], "name": m["name"], "value": round(m["value"] * 100), "score": round(m["score"], 3)}
            for m in metrics
        ],
        "insights": ins["insights"][:3],
    }


# ── content-generation (별도 모듈) — frontend 3단계가 붙는 백엔드 ─────────────
# content-generation 은 하이픈 폴더라 import 불가 → send.py 처럼 subprocess(run.py)로 실행.
def _contentgen_dir() -> Path:
    return Path(__file__).resolve().parent / "content-generation"


class ContentGenRunRequest(BaseModel):
    mock: bool = False
    limit: int | None = 30
    trends: list[dict] | None = None   # trend-detection cycle_done trends (출력 매핑용, 선택)
    target_tags: dict | None = None    # 그 trend 실행에 쓴 태그 (모든 trend에 적용)
    target_ids: list[str] | None = None  # 2단계에서 발송일 기준 샘플링한 명단 → 이들+데모만 생성
    exact: bool = False                # True면 데모 자동 포함 없이 target_ids만 생성 (시연 모드)
    sender: dict | None = None         # 로그인 프로필 {name, email, title} → 콜드메일 서명에 반영


def _targets_arg(req: "ContentGenRunRequest") -> list[str]:
    """run.py 에 넘길 --targets / --exact 인자."""
    if not req.target_ids:
        return []
    args = ["--targets", ",".join(req.target_ids)]
    if req.exact:
        args.append("--exact")
    return args


def _sender_env(req: "ContentGenRunRequest", env: dict) -> None:
    """로그인 프로필을 run.py 서브프로세스 env로 주입 → config.SENDER_* 가 읽어 서명에 사용."""
    s = req.sender or {}
    if s.get("name"):
        env["SENDER_NAME"] = str(s["name"])
    if s.get("email"):
        env["SENDER_EMAIL"] = str(s["email"])
    if s.get("title"):
        env["SENDER_TITLE"] = str(s["title"])


@app.post("/api/content-gen/run")
def content_gen_run(req: ContentGenRunRequest) -> dict:
    """트렌드 결과(선택)를 입력으로 매핑한 뒤 content-generation 파이프라인 실행.

    trends 가 오면 trend_adapter 로 trend_input.json 을 갱신(= trend-detection 결과가 다음 단계로 넘어감).
    trend 파이프라인을 재실행하지 않으며 trend 코드를 건드리지 않는다.
    """
    cg = _contentgen_dir()
    env = {**os.environ}
    _sender_env(req, env)
    if req.trends:
        export = cg / "data" / "_trends_export.json"
        export.write_text(
            json.dumps({"trends": req.trends, "target_tags": req.target_tags or {}}, ensure_ascii=False),
            encoding="utf-8",
        )
        subprocess.run([sys.executable, "trend_adapter.py", str(export)], cwd=cg, env=env,
                       capture_output=True, text=True)
    cmd = [sys.executable, "run.py"]
    if req.mock:
        cmd.append("--mock")
    if req.limit:
        cmd += ["--limit", str(req.limit)]
    cmd += _targets_arg(req)
    p = subprocess.run(cmd, cwd=cg, env=env, capture_output=True, text=True, timeout=600)
    out_path = cg / "output" / "personalized_emails.json"
    payload = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {"emails": [], "summary": {}}
    return {"ok": p.returncode == 0, "log": (p.stdout + p.stderr)[-2000:], **payload}


@app.post("/api/content-gen/stream")
async def content_gen_stream(req: ContentGenRunRequest):
    """라이브 스트리밍 — run.py(subprocess) stdout을 NDJSON으로 실시간 중계.

    {"type":"log","line":...} 진행로그 · {"type":"email","email":{...}} 사람별 생성 즉시 ·
    {"type":"done","result":{...}} 최종(요약 포함). 프론트가 사람별로 카드를 실시간 렌더한다.
    """
    import asyncio

    from fastapi.responses import StreamingResponse

    cg = _contentgen_dir()
    env = {**os.environ}
    _sender_env(req, env)
    if req.trends:
        export = cg / "data" / "_trends_export.json"
        export.write_text(
            json.dumps({"trends": req.trends, "target_tags": req.target_tags or {}}, ensure_ascii=False),
            encoding="utf-8",
        )
        subprocess.run([sys.executable, "trend_adapter.py", str(export)], cwd=cg, env=env, capture_output=True, text=True)
    cmd = [sys.executable, "-u", "run.py"]  # -u: 무버퍼 → 실시간
    if req.mock:
        cmd.append("--mock")
    if req.limit:
        cmd += ["--limit", str(req.limit)]
    cmd += _targets_arg(req)

    async def gen():
        proc = await asyncio.create_subprocess_exec(
            *cmd, cwd=str(cg), env=env,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )
        try:
            assert proc.stdout is not None
            async for raw in proc.stdout:
                line = raw.decode("utf-8", "replace").rstrip("\n")
                if not line:
                    continue
                if line.startswith("EMAIL::"):
                    try:
                        yield json.dumps({"type": "email", "email": json.loads(line[7:])}, ensure_ascii=False) + "\n"
                    except Exception:
                        pass
                else:
                    yield json.dumps({"type": "log", "line": line}, ensure_ascii=False) + "\n"
            await proc.wait()
            out_path = cg / "output" / "personalized_emails.json"
            result = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {"emails": [], "summary": {}}
            yield json.dumps({"type": "done", "result": result}, ensure_ascii=False) + "\n"
        except asyncio.CancelledError:
            try:
                proc.kill()
            except Exception:
                pass
            raise

    return StreamingResponse(gen(), media_type="application/x-ndjson")


@app.get("/api/content-gen/result")
def content_gen_result() -> dict:
    """마지막 생성 결과(personalized_emails.json) 반환."""
    out_path = _contentgen_dir() / "output" / "personalized_emails.json"
    if not out_path.exists():
        return {"emails": [], "summary": {}}
    return json.loads(out_path.read_text(encoding="utf-8"))


class SampleTargetsRequest(BaseModel):
    discipline: list[str] = []
    industry: list[str] = []
    n: int = 20
    min_gap_days: int = 30  # 발송 후 N일 미만이면 가중치 크게 낮춤(완전 제외는 아님)


@app.post("/api/content-gen/sample-targets")
def content_gen_sample_targets(req: SampleTargetsRequest) -> dict:
    """2단계 타깃 선정 — 선택 태그에 맞는 사람 중 '이메일 발송일 기준' 가중 랜덤 N명.

    발송 후 오래될수록(미발송이면 최대) 뽑힐 가중치가 높다. 최근(<min_gap_days일) 발송자는
    제외하진 않되 가중치를 크게 낮춘다. 데모 3인(is_demo)은 샘플에서 제외(4단계 발송에서만 등장).
    """
    import datetime as _dt
    import random

    cpath = _contentgen_dir() / "data" / "contacts.json"
    contacts = json.loads(cpath.read_text(encoding="utf-8")).get("contacts", []) if cpath.exists() else []
    sel = set(req.discipline) | set(req.industry)
    today = _dt.date.today()

    def _gap(last: str | None) -> int | None:
        if not last:
            return None
        try:
            return (today - _dt.date.fromisoformat(last[:10])).days
        except ValueError:
            return None

    pool, weights = [], []
    for c in contacts:
        if c.get("is_demo"):
            continue  # 데모는 4단계 발송에서만
        if sel and not (set(c.get("tags", [])) & sel):
            continue
        gap = _gap(c.get("last_email_sent_at"))
        if gap is None:
            w = 365.0                      # 미발송 = 최고 가중
        elif gap < req.min_gap_days:
            w = 1.0                        # 최근(<기준일) 발송 = 매우 낮게
        else:
            w = float(min(gap, 365))       # 발송일 오래될수록 ↑
        pool.append(c)
        weights.append(w)

    # 가중 비복원 샘플링(Efraimidis-Spirakis): key = rand^(1/w), 큰 key N개 선택
    keyed = sorted(
        ((random.random() ** (1.0 / w), c) for c, w in zip(pool, weights)),
        key=lambda x: x[0], reverse=True,
    )
    picked = [c for _, c in keyed[: max(1, req.n)]]
    targets = [
        {
            "contact_id": c["contact_id"],
            "name": c.get("name"),
            "company": c.get("company"),
            "job_title": c.get("job_title"),
            "tags": c.get("tags", []),
            "last_email_sent_at": c.get("last_email_sent_at"),
            "gap_days": _gap(c.get("last_email_sent_at")),
        }
        for c in picked
    ]
    return {"ok": True, "count": len(targets), "pool": len(pool), "min_gap_days": req.min_gap_days, "targets": targets}


@app.post("/api/admin/seed-demo")
def admin_seed_demo() -> dict:
    """데모 발송·추적 이력 시드 — 행동 로그가 비어 있을 때만(기존 데이터 보호).

    배포 PG를 preDeploy/Render Shell 없이 1회 채우기 위함. seed_demo.py(store 경유, PG/sqlite
    자동)를 그대로 실행한다. 이미 발송 데이터가 있으면 건드리지 않고 skip.
    """
    store = _load_store()
    try:
        existing = store.events_payload()
    except Exception as e:
        return {"ok": False, "error": f"조회 실패: {type(e).__name__}: {e}"}
    if existing:
        return {"ok": False, "skipped": True, "reason": "이미 발송 데이터 있음", "count": len(existing)}
    try:
        import importlib.util
        import sys as _sys

        cs = str(_coldmail_dir())
        if cs not in _sys.path:
            _sys.path.append(cs)  # seed_demo 의 `import store` 해석용
        spec = importlib.util.spec_from_file_location("coldmail_seed_demo", _coldmail_dir() / "seed_demo.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.main()
        return {"ok": True, "seeded": len(store.events_payload())}
    except Exception as e:
        return {"ok": False, "error": f"시드 실패: {type(e).__name__}: {e}"}


# ── LinkedIn 크롤러 — 허브에서 실행해 trend 파이프라인이 읽는 캐시를 갱신 ──────
# linkedin_crawler/collect_to_cache.py 를 서브프로세스로 돌려 linkedin_posts_cache.json 을
# 만든다(태그별 검색 → 슬러그 스탬프). trend 사이클의 `linkedin_cache` 채널이 그 캐시를 읽는다.
# 실수집은 playwright+chromium 이 깔린 크롤러 전용 venv 로, mock 은 백엔드 venv 로 실행한다.
_LINKEDIN_DISC = ["HRD", "HR", "전략경영", "IT-DX"]
_LINKEDIN_IND = ["IT/정보통신업", "제조생산/건설업", "서비스업", "유통/공급업", "금융/보험업"]


def _linkedin_dir() -> Path:
    return Path(__file__).resolve().parent / "linkedin_crawler"


def _linkedin_python() -> str:
    """크롤러 전용 venv python(playwright 포함) 우선, 없으면 백엔드 python."""
    venv_py = _linkedin_dir() / ".venv" / "bin" / "python"
    return str(venv_py) if venv_py.exists() else sys.executable


def _linkedin_cache_status() -> dict:
    """linkedin_posts_cache.json 요약 — 수집시각·소스·건수·태그 분포."""
    from collections import Counter

    path = _linkedin_dir() / "linkedin_posts_cache.json"
    if not path.exists():
        return {"exists": False, "count": 0}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return {"exists": True, "count": 0, "error": f"{type(e).__name__}"}
    posts = data.get("posts") or []
    dc, ic = Counter(), Counter()
    for p in posts:
        for s in p.get("disciplines", []):
            dc[s] += 1
        for s in p.get("industries", []):
            ic[s] += 1
    return {
        "exists": True,
        "count": len(posts),
        "source": data.get("source"),
        "collected_at": data.get("collected_at"),
        "disciplines": dict(dc),
        "industries": dict(ic),
    }


@app.get("/api/linkedin/status")
def linkedin_status() -> dict:
    return {"ok": True, **_linkedin_cache_status()}


class LinkedInCrawlRequest(BaseModel):
    mock: bool = False          # True면 playwright 없이 내장 mock 포스트로 캐시(빠른 데모)
    headless: bool = False      # 실수집 시 headless(저장된 linkedin_state.json 필요)
    per_tag: int = 10           # 태그(직군/산업)당 수집 상한
    disciplines: list[str] | None = None
    industries: list[str] | None = None


@app.post("/api/linkedin/crawl/stream")
async def linkedin_crawl_stream(req: LinkedInCrawlRequest):
    """collect_to_cache.py 를 서브프로세스로 실행하고 stdout 로그를 NDJSON으로 중계.

    {"type":"log","line":...} 진행로그 · {"type":"done","status":{...}} 최종(캐시 요약).
    실수집(mock=False)은 headed 브라우저가 뜨며 LinkedIn 로그인이 필요할 수 있다(로컬 데모).
    """
    import asyncio

    from fastapi.responses import StreamingResponse

    ld = _linkedin_dir()
    py = sys.executable if req.mock else _linkedin_python()
    cmd = [py, "-u", "collect_to_cache.py", "--per-tag", str(max(1, req.per_tag))]
    if req.mock:
        cmd.append("--mock")
    elif req.headless:
        cmd.append("--headless")
    cmd += ["--disciplines", *(req.disciplines or _LINKEDIN_DISC)]
    cmd += ["--industries", *(req.industries or _LINKEDIN_IND)]
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}

    async def gen():
        proc = await asyncio.create_subprocess_exec(
            *cmd, cwd=str(ld), env=env,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )
        try:
            assert proc.stdout is not None
            async for raw in proc.stdout:
                line = raw.decode("utf-8", "replace").rstrip("\n")
                if line:
                    yield json.dumps({"type": "log", "line": line}, ensure_ascii=False) + "\n"
            await proc.wait()
            yield json.dumps(
                {"type": "done", "code": proc.returncode, "status": _linkedin_cache_status()},
                ensure_ascii=False,
            ) + "\n"
        except asyncio.CancelledError:
            try:
                proc.kill()
            except Exception:
                pass
            raise

    return StreamingResponse(gen(), media_type="application/x-ndjson")


# ── 추적 서버(Flask)를 백엔드에 인프로세스 마운트 ────────────────────────────
# 별도 Render 서비스 없이 메일 추적(/open·/click·/landing·/unsubscribe·/form·
# /chatbot·/chatbot-ask)을 백엔드와 같은 도메인에서 처리한다.
#   → TRACKING_BASE_URL 을 백엔드 자기 URL로 두면 발송 메일의 추적 링크가 그대로 동작.
# 라우트 매칭은 등록 순서대로 — FastAPI 라우트(/api/*, /api/health 등)가 먼저 등록돼
# 우선 매칭되고, 미매칭 경로만 마지막에 등록된 이 Flask 마운트로 폴백된다.
# 추적 서버와 백엔드가 같은 프로세스 → 같은 store(=같은 DB)를 공유하므로
# 발송→추적→리포트 루프에 별도 Postgres 동기화가 필요 없다.
def _mount_tracking() -> None:
    import sys as _sys

    cs = str(_coldmail_dir())
    if cs not in _sys.path:
        _sys.path.append(cs)  # tracking_server 의 `import store` 해석용
    try:
        from a2wsgi import WSGIMiddleware  # WSGI(Flask) → ASGI 어댑터

        import tracking_server  # coldmail-send/tracking_server.py (Flask app)

        app.mount("/", WSGIMiddleware(tracking_server.app))
        print("[tracking] Flask 추적 라우트 마운트 완료 (/open·/click·/landing·/unsubscribe·…)")
    except Exception as e:  # 마운트 실패해도 백엔드 본체(API)는 계속 동작
        print(f"[tracking] 마운트 실패 — 추적 라우트 비활성: {type(e).__name__}: {e}")


_mount_tracking()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=int(os.getenv("PORT", "8000")), reload=True)
