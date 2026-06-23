"""추적 서버 (Flask) — 열람·클릭·폼 이벤트 수집 + 행동 이력 뷰.

  python tracking_server.py        # http://localhost:5050 (macOS 5000=AirPlay 충돌 회피)
  (외부 공개가 필요하면) ngrok http 5050  → 그 URL을 send.py의 TRACKING_BASE_URL로

엔드포인트:
  GET /open?send_id=                     열람 픽셀 (메일에 자동 삽입)
  GET /click?send_id=&link_id=&to=       클릭 추적 후 to 로 리다이렉트
  GET /form?send_id=&kind=form|seminar   랜딩 폼 제출/세미나 신청 (3단계 랜딩 연동)
  GET /events                            인물별 행동 이력 (HTML)
  GET /api/events                        행동 이력 (JSON, §5.3)
"""
import html as html_mod
import json
import re
from urllib.parse import unquote

from flask import Flask, Response, jsonify, redirect, request

import store  # 발송·추적 데이터 접근(단일 진입점) — sqlite 기본 / DATABASE_URL 있으면 Postgres

app = Flask(__name__)


def _parse_qa(ctx: str) -> list[dict]:
    """embedded_chatbot_context → [{q,a}] (프론트 parseQA와 동일 규칙)."""
    if not ctx:
        return []
    out: list[dict] = []
    for m in re.finditer(
        r"Q\s*\d*\s*[.:)]\s*(.+?)\s*A\s*\d*\s*[.:)]\s*(.+?)(?=Q\s*\d*\s*[.:)]|$)", ctx, re.S
    ):
        out.append({"q": m.group(1).strip(), "a": m.group(2).strip()})
    return out


def _ensure_tree(nodes: object, depth: int = 0) -> list[dict]:
    """저장된 트리를 {q,a,follow_ups[]} 형태로 정규화(방어적). 최대 깊이 3."""
    out: list[dict] = []
    if not isinstance(nodes, list):
        return out
    for n in nodes:
        if not isinstance(n, dict):
            continue
        q = str(n.get("q") or "").strip()
        if not q:
            continue
        children = _ensure_tree(n.get("follow_ups"), depth + 1) if depth < 3 else []
        out.append({"q": q, "a": str(n.get("a") or "").strip(), "follow_ups": children})
    return out


def _flatten_qa(tree: list[dict]) -> str:
    """트리 → 평문 Q&A (자유입력 답변 grounding 용)."""
    lines: list[str] = []

    def walk(ns: list[dict]) -> None:
        for n in ns:
            if n.get("a"):
                lines.append(f"Q. {n['q']} A. {n['a']}")
            walk(n.get("follow_ups") or [])

    walk(tree)
    return "\n".join(lines)

# 1x1 투명 GIF
_PIXEL = bytes.fromhex(
    "47494638396101000100800000ffffff00000021f90401000000002c00000000010001000002024401003b"
)


_LANDING_TMPL = """<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Day1 Company · [[PRODUCT]]</title>
<style>
:root{--accent:#18181b;--ink:#18181b;--mute:#64748B;--line:#E2E8F0;--soft:#F8FAFC}
*{box-sizing:border-box}body{margin:0;font:15px/1.6 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;color:var(--ink);background:var(--soft)}
header{background:#fff;border-bottom:1px solid var(--line);padding:14px 24px;display:flex;align-items:center;gap:10px}
.logo{font-weight:800;color:var(--accent);font-size:18px}.logo span{color:var(--ink)}
.wrap{max-width:960px;margin:0 auto;padding:32px 24px 80px}
.hero{background:linear-gradient(135deg,#18181b,#3f3f46);color:#fff;border-radius:18px;padding:36px 32px;margin-bottom:24px}
.hero .tag{display:inline-block;background:rgba(255,255,255,.18);padding:4px 12px;border-radius:999px;font-size:12px;margin-bottom:12px}
.hero h1{margin:0 0 10px;font-size:26px;line-height:1.35}.hero p{margin:0;opacity:.92}
.grid{display:grid;grid-template-columns:1fr 1.05fr;gap:20px;align-items:stretch}
@media(max-width:820px){.grid{grid-template-columns:1fr}}
.card{background:#fff;border:1px solid var(--line);border-radius:14px;padding:22px}
.card h2{margin:0 0 12px;font-size:16px}
.intro{background:#fff;border:1px solid var(--line);border-radius:14px;padding:14px 22px;margin-bottom:20px;display:flex;flex-wrap:wrap;align-items:center;gap:8px 18px}
.intro .h{font-size:14px;font-weight:700}
.bullet{display:flex;gap:8px;margin:8px 0;font-size:14px;color:#334155}.bullet::before{content:'✓';color:var(--accent);font-weight:700}
.intro .bullet{margin:0;font-size:13px}
label{display:block;font-size:13px;color:var(--mute);margin:12px 0 4px}
input,textarea{width:100%;border:1px solid var(--line);border-radius:9px;padding:10px;font:inherit}
textarea{min-height:72px;resize:vertical}
button.cta{width:100%;margin-top:16px;background:var(--accent);color:#fff;border:0;border-radius:10px;padding:13px;font-weight:700;font-size:15px;cursor:pointer}
button.cta:hover{filter:brightness(1.07)}
.ok{background:#ECFDF5;border:1px solid #A7F3D0;color:#047857;border-radius:10px;padding:16px;font-size:14px}
.botpanel{background:#fff;border:1px solid var(--line);border-radius:14px;overflow:hidden;display:flex;flex-direction:column;min-height:520px}
.botpanel .bar{background:var(--accent);color:#fff;padding:12px 16px;font-size:14px;font-weight:600;display:flex;align-items:center;gap:8px}
.botpanel .ai{width:22px;height:22px;border-radius:50%;background:rgba(255,255,255,.25);display:inline-flex;align-items:center;justify-content:center;font-size:11px}
.botpanel .body{padding:14px;overflow:auto;background:var(--soft);flex:1}
.msg{max-width:85%;padding:8px 11px;border-radius:11px;font-size:13px;margin:6px 0}
.msg.bot{background:#fff;border:1px solid var(--line)}.msg.user{background:var(--accent);color:#fff;margin-left:auto}
.qbtns{padding:10px 10px 4px;display:flex;flex-wrap:wrap;gap:6px}
.qbtns .lbl{flex-basis:100%;font-size:11px;color:var(--mute);margin-bottom:2px}
.qbtns button{font-size:12px;border:1px solid var(--line);background:#fff;border-radius:999px;padding:5px 10px;cursor:pointer;text-align:left}
.qbtns button:hover{border-color:var(--accent);color:var(--accent)}
.qbtns button.nudge{background:var(--accent);color:#fff;border-color:var(--accent);font-weight:600}
.askrow{border-top:1px solid var(--line);padding:8px;display:flex;gap:6px}
.askrow input{flex:1;border:1px solid var(--line);border-radius:999px;padding:7px 12px;font-size:13px}
.askrow input:focus{outline:none;border-color:var(--accent)}
.askrow button{border:0;background:var(--accent);color:#fff;border-radius:50%;width:32px;height:32px;cursor:pointer;font-size:15px;flex-shrink:0}
.askrow button:disabled{opacity:.5;cursor:default}
.typing{font-size:12px;color:var(--mute);font-style:italic}
</style></head><body>
<header><span class="logo">Day1 <span>Company</span></span><span style="color:var(--mute);font-size:13px">기업교육 솔루션</span></header>
<div class="wrap">
  <div class="hero">
    <span class="tag">[[TOPIC]]</span>
    <h1>[[PRODUCT]]</h1>
    <p>[[COMPANY]] 담당자님을 위한 맞춤 제안 — 도입 상담을 신청해 주세요.</p>
  </div>
  <div class="intro">
    <span class="h">이런 점을 도와드립니다</span>
    <span class="bullet">[[CURRICULUM]]</span>
    <span class="bullet">현업 적용 중심 실습</span>
    <span class="bullet">도입 효과 측정·사후 리포트</span>
  </div>
  <div class="grid">
    <div class="card" id="formCard">
      <h2>[[CTA]]</h2>
      <form id="inq">
        <label>이름</label><input name="name" value="[[CONTACT]]" required>
        <label>회사</label><input name="company" value="[[COMPANY]]" required>
        <label>이메일</label><input name="email" type="email" value="[[EMAIL]]" placeholder="name@company.com" required>
        <label>연락처</label><input name="phone" placeholder="010-0000-0000">
        <label>문의 내용</label><textarea name="msg" placeholder="도입 시기, 인원, 관심 주제 등을 적어주세요"></textarea>
        <button class="cta" type="submit">[[CTA]]</button>
      </form>
    </div>
    <div class="botpanel">
      <div class="bar"><span class="ai">AI</span>Day1 도우미 챗봇 · 무엇이든 물어보세요</div>
      <div class="body" id="chat"><div class="msg bot">안녕하세요 [[COMPANY]] 담당자님 👋 [[PRODUCT]] 관련해 궁금한 점을 물어보세요. 아래 질문을 누르거나 직접 입력하셔도 됩니다.</div></div>
      <div class="qbtns" id="qbtns"></div>
      <form class="askrow" id="askform"><input id="askin" placeholder="직접 질문해 보세요…" autocomplete="off"><button type="submit" title="보내기">↑</button></form>
    </div>
  </div>
</div>
<script>
var SID="[[SID]]", TREE=[[TREE_JSON]], CTX=[[CTX_JSON]];
var chat=document.getElementById("chat"),qb=document.getElementById("qbtns"),askform=document.getElementById("askform"),askin=document.getElementById("askin");
var chatHist=[], turns=0, nudged=false;
function track(kind,detail){try{fetch("/form?send_id="+encodeURIComponent(SID)+"&kind="+kind+(detail?"&detail="+encodeURIComponent(detail):""));}catch(e){}}
document.getElementById("inq").addEventListener("submit",function(ev){ev.preventDefault();track("form","문의폼 제출");document.getElementById("formCard").innerHTML='<h2>접수 완료</h2><div class="ok">문의가 접수되었습니다. 담당자가 영업일 기준 1일 내 연락드리겠습니다.</div>';});
function add(role,text){var d=document.createElement("div");d.className="msg "+role;d.textContent=text;chat.appendChild(d);chat.scrollTop=chat.scrollHeight;chatHist.push({role:role,text:text});return d;}
function goForm(){var c=document.getElementById("formCard");if(c){c.scrollIntoView({behavior:"smooth",block:"center"});var i=c.querySelector("input");if(i)i.focus();}}
function maybeNudge(){if(nudged||turns<3)return;nudged=true;add("bot","더 자세한 내용은 담당자가 정확히 안내드릴 수 있어요. 문의를 남겨주시면 빠르게 연락드릴게요.");var b=document.createElement("button");b.className="nudge";b.textContent="📝 문의 남기기";b.onclick=goForm;qb.appendChild(b);}
// nodes: [{q, a?, follow_ups?}] — a 있으면 트리 노드(즉답), 없으면 자유입력 후속질문 제안.
function showCandidates(nodes){qb.querySelectorAll("button:not(.nudge)").forEach(function(x){x.remove();});var lbl=qb.querySelector(".lbl");if(!nodes||!nodes.length){if(lbl)lbl.remove();return;}if(!lbl){lbl=document.createElement("span");lbl.className="lbl";qb.insertBefore(lbl,qb.firstChild);}lbl.textContent="이어서 물어보기";var anchor=qb.querySelector("button.nudge");nodes.forEach(function(p){var b=document.createElement("button");b.textContent=p.q.length>28?p.q.slice(0,28)+"…":p.q;b.onclick=function(){p.a?pickNode(p):askText(p.q);};qb.insertBefore(b,anchor);});}
function pickNode(p){add("user",p.q);add("bot",p.a);track("chatbot",p.q+" → "+p.a);turns++;showCandidates(p.follow_ups&&p.follow_ups.length?p.follow_ups:TREE);maybeNudge();}
function suggest(arr){return (arr||[]).map(function(q){return {q:q};});}
function askText(q){q=(q||"").trim();if(!q)return;askin.value="";add("user",q);turns++;var t=add("bot","…");t.className="msg bot typing";var btn=askform.querySelector("button");btn.disabled=true;
  fetch("/chatbot-ask",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({send_id:SID,question:q,ctx:CTX,history:chatHist.slice(-7,-1)})})
  .then(function(r){return r.json();}).then(function(d){t.className="msg bot";t.textContent=d.answer||"담당자가 안내드리겠습니다. 문의를 남겨주세요.";chatHist[chatHist.length-1]={role:"bot",text:t.textContent};var fu=suggest(d.follow_ups);showCandidates(fu.length?fu:TREE);maybeNudge();})
  .catch(function(){t.className="msg bot";t.textContent="일시적으로 답변이 어려워요. 문의를 남겨주시면 담당자가 안내드립니다.";goForm();})
  .finally(function(){btn.disabled=false;});}
askform.addEventListener("submit",function(ev){ev.preventDefault();askText(askin.value);});
showCandidates(TREE);
</script>
</body></html>"""


@app.get("/open")
def open_pixel() -> Response:
    sid = request.args.get("send_id")
    if sid:
        store.log_event(sid, "open")
    return Response(_PIXEL, mimetype="image/gif")


@app.get("/click")
def click():
    sid = request.args.get("send_id")
    link_id = request.args.get("link_id", "")
    to = unquote(request.args.get("to", ""))
    if sid:
        store.log_event(sid, "click", link_id)
    return redirect(to or "/", code=302)


_KIND_EVENT = {"form": "form_submit", "seminar": "seminar_apply", "chatbot": "chatbot_query"}


@app.get("/form")
def form():
    """랜딩 행동 적재 — 문의 폼 / 세미나 신청 / 챗봇 질문 → 4단계 행동 신호."""
    sid = request.args.get("send_id")
    kind = request.args.get("kind", "form")
    event_type = _KIND_EVENT.get(kind, "form_submit")
    if sid:
        store.log_event(sid, event_type, request.args.get("detail", "")[:200])
    return jsonify({"ok": True, "event": event_type})


@app.get("/unsubscribe")
def unsubscribe() -> Response:
    """수신거부 — 메일 푸터 링크로 도달. event_type=unsubscribe 기록 (명세 §2.5 필수 부정신호).

    실제 status 전환(unsubscribed → 영구 제외)은 피드백 루프의 profile_updater가 처리한다.
    여기서는 신호만 적재한다.
    """
    sid = request.args.get("send_id")
    if sid:
        store.log_event(sid, "unsubscribe")
    page = (
        "<html><head><meta charset='utf-8'><title>수신거부 완료</title>"
        "<style>body{font:15px -apple-system,sans-serif;padding:48px;color:#0F172A;text-align:center}</style>"
        "</head><body><h2>수신거부가 접수되었습니다</h2>"
        "<p>앞으로 마케팅 메일을 보내지 않겠습니다. 그동안 관심 가져주셔서 감사합니다.</p></body></html>"
    )
    return Response(page, mimetype="text/html")


@app.route("/spam", methods=["GET", "POST"])
def spam():
    """스팸 신고 — ESP 피드백 루프(FBL) 웹훅 대용. event_type=spam 기록 (명세 §2.5).

    status=blocked 전환은 profile_updater가 처리. 여기서는 신호만 적재한다.
    """
    sid = request.args.get("send_id") or (request.get_json(silent=True) or {}).get("send_id")
    if sid:
        store.log_event(sid, "spam")
    return jsonify({"ok": True, "event": "spam"})


@app.get("/landing")
def landing() -> Response:
    """CTA 클릭 시 도착하는 실제 랜딩 페이지 (문의 폼 + 챗봇). send_id별 콘텐츠 렌더."""
    sid = request.args.get("send_id", "")
    data: dict = store.get_landing(sid) or {}
    e = html_mod.escape
    # 수신자 정보 — URL 쿼리(발송 시 send.py가 실어 보냄) 우선, 없으면 DB(get_landing).
    # PG에선 customer 미연결 발송이라 DB로는 비므로 URL 파라미터가 폼 자동입력의 핵심 경로.
    company = e(request.args.get("company") or data.get("company") or "고객사")
    contact = e(request.args.get("name") or data.get("contact_name") or "담당자")
    email = e(request.args.get("email") or data.get("email") or "")
    product = e(data.get("matched_product") or "Day1 기업교육 솔루션")
    curriculum = e(data.get("matched_curriculum") or product)
    topic = e(data.get("topic") or "")
    cta = e(data.get("cta") or "도입 상담 신청")
    # 트리 우선 — 없으면(구버전/PG) 평문 Q&A 를 1단 트리로 폴백.
    tree = _ensure_tree(data.get("chatbot_tree"))
    if not tree:
        tree = [{"q": p["q"], "a": p["a"], "follow_ups": []} for p in _parse_qa(data.get("chatbot_context") or "")]
    if not tree:
        # 저장된 챗봇 콘텐츠가 없는 발송(미연결/구버전)이라도 기본 추천질문은 노출 — 클릭 시 라이브 답변.
        tree = [{"q": "도입 사례가 있나요?"}, {"q": "교육 기간과 비용은 어떻게 되나요?"}, {"q": data.get("cta") or "도입 상담 신청"}]
    ctx = {
        "product": data.get("matched_product") or product,
        "curriculum": data.get("matched_curriculum") or "",
        "topic": data.get("topic") or "",
        "cta": data.get("cta") or "도입 상담 신청",
        "qa_context": _flatten_qa(tree) or (data.get("chatbot_context") or ""),
    }
    page = (
        _LANDING_TMPL.replace("[[SID]]", e(sid))
        .replace("[[COMPANY]]", company)
        .replace("[[CONTACT]]", contact)
        .replace("[[EMAIL]]", email)
        .replace("[[PRODUCT]]", product)
        .replace("[[CURRICULUM]]", curriculum)
        .replace("[[TOPIC]]", topic)
        .replace("[[CTA]]", cta)
        .replace("[[TREE_JSON]]", json.dumps(tree, ensure_ascii=False))
        .replace("[[CTX_JSON]]", json.dumps(ctx, ensure_ascii=False))
    )
    return Response(page, mimetype="text/html")


@app.post("/chatbot")
def chatbot():
    """랜딩/대시보드 챗봇 질의응답 기록 (event_type=chatbot_query). body: {people_id, question, answer?}."""
    body = request.get_json(silent=True) or {}
    pid = body.get("people_id") or request.args.get("people_id")
    q = body.get("question") or request.args.get("question", "")
    a = body.get("answer") or ""
    if not pid:
        return jsonify({"ok": False, "error": "people_id 필요"}), 400
    send_id = store.log_chatbot(pid, q, a)
    return jsonify({"ok": True, "send_id": send_id})


@app.post("/chatbot-ask")
def chatbot_ask():
    """실제 랜딩 자유입력 답변 — 콘텐츠 백엔드(FastAPI)에 위임해 답변 생성 + 질의응답 DB 저장.

    body: {send_id, question, ctx:{product,curriculum,topic,cta,qa_context}, history}.
    백엔드 미가동 시에도 정중한 폴백 답변을 반환(데모 안전)."""
    import os

    body = request.get_json(silent=True) or {}
    sid = body.get("send_id", "")
    q = (body.get("question") or "").strip()
    ctx = body.get("ctx") or {}
    if not q:
        return jsonify({"ok": False, "answer": "무엇이 궁금하신가요?", "follow_ups": []})

    content_base = os.getenv("CONTENT_BASE_URL", "http://localhost:8000")
    answer, follow_ups = "", []
    try:
        import urllib.request

        payload = json.dumps({
            "question": q,
            "product": ctx.get("product", ""),
            "curriculum": ctx.get("curriculum", ""),
            "topic": ctx.get("topic", ""),
            "cta": ctx.get("cta", ""),
            "qa_context": ctx.get("qa_context", ""),
            "history": body.get("history") or [],
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{content_base}/api/content-gen/chatbot-ask",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            d = json.loads(resp.read().decode("utf-8"))
        answer = d.get("answer", "")
        follow_ups = d.get("follow_ups", [])
    except Exception:
        answer = (
            f"{ctx.get('product') or 'Day1 기업교육 솔루션'} 관련 자세한 내용은 담당자가 정확히 안내드리겠습니다. "
            "아래 문의 폼을 남겨주시면 영업일 기준 1일 내 연락드립니다."
        )
        follow_ups = ["도입 사례가 있나요?", ctx.get("cta") or "도입 상담 신청"]

    # 자유입력 질의응답도 행동 신호로 저장 (요구: 모든 질의응답 DB 저장).
    if sid:
        store.log_event(sid, "chatbot_query", (f"{q} → {answer}")[:200])
    return jsonify({"ok": True, "answer": answer, "follow_ups": follow_ups})


@app.post("/clear")
def clear():
    """행동 이력 초기화 — 발송/행동 로그 비움."""
    return jsonify({"ok": True, "deleted": store.clear_events()})


@app.get("/api/events")
def api_events():
    return jsonify(store.events_payload())


@app.get("/events")
def events_view() -> str:
    rows = store.events_payload()
    body = [
        "<html><head><meta charset='utf-8'><title>행동 이력</title>",
        "<style>body{font:14px -apple-system,sans-serif;padding:24px;color:#0F172A}"
        "table{border-collapse:collapse;width:100%}th,td{border:1px solid #E2E8F0;padding:8px;text-align:left}"
        "th{background:#F1F5F9}.ev{color:#4F46E5}.x{color:#DC2626}</style></head><body>",
        "<h2>인물별 행동 이력</h2>",
        f"<p>총 발송 {len(rows)}건</p>",
        "<table><tr><th>send_id</th><th>people_id</th><th>아키타입</th><th>제목</th><th>상태</th><th>행동</th></tr>",
    ]
    for r in rows:
        evs = " · ".join(
            f"{html_mod.escape(e['event_type'])}"
            + (f"({html_mod.escape(e['event_detail'])})" if e["event_detail"] else "")
            for e in r["events"]
        ) or "—"
        status_cls = "x" if r["status"] != "sent" else "ev"
        body.append(
            f"<tr><td>{html_mod.escape(r['send_id'])}</td><td>{html_mod.escape(r['people_id'] or '')}</td>"
            f"<td>{html_mod.escape(r['archetype'] or '')}</td><td>{html_mod.escape(r['subject'] or '')}</td>"
            f"<td class='{status_cls}'>{html_mod.escape(r['status'] or '')}</td><td class='ev'>{evs}</td></tr>"
        )
    body.append("</table></body></html>")
    return "\n".join(body)


if __name__ == "__main__":
    import os

    # macOS는 5000을 AirPlay Receiver가 점유 → 기본 5050 사용 (env로 변경 가능)
    app.run(host="0.0.0.0", port=int(os.getenv("TRACKING_PORT", "5050")))
