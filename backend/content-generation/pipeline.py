"""오케스트레이션 (명세서 §9 + 제목 agent·검증·재생성).

load → select → 각 contact:
  classify → match_reference → choose_variant(제목 knob) →
  [본문 생성(generator) + 제목 생성(subject agent)] → 검증(validator) → 실패 시 재생성(MAX_REGEN) →
  CTA(mock) + chatbot_ctx(content 챗봇 재사용용) 부착 → 기록.
"""
import concurrent.futures
import datetime as dt
import json
import os
import re
import sys
import threading
from collections import Counter

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.dirname(_HERE)):  # HERE=형제 모듈, parent=backend(llm.py·content)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import classifier  # noqa: E402
import config  # noqa: E402
import generator  # noqa: E402
import loader  # noqa: E402
import prompt_builder  # noqa: E402
import selector  # noqa: E402
import subject as subject_agent  # noqa: E402
import validator  # noqa: E402
from llm import llm_mode  # noqa: E402

DATA_DIR = os.path.join(_HERE, "data")
OUT_PATH = os.path.join(_HERE, "output", "personalized_emails.json")

# CTA generation은 범위 외 → 앵글별 '구체 실행형' CTA 매핑(추후 CTA agent로 교체 가능).
# 막연한 미팅요청 대신 바로 실행 가능한 행동으로. 각 CTA는 행동 유형(cta_type)을 가지며
# 랜딩이 type에 따라 다른 웹폼으로 분기한다:
#   material  — 자료(PDF) 제공 + 문의 폼
#   diagnosis — AI 스킬 진단 신청 웹폼
#   demo      — 체험형 데모 계정 신청 웹폼
CTA_BY_ANGLE = {
    "trend":     {"label": "우리 조직 AI 스킬 진단 신청", "type": "diagnosis"},
    "reference": {"label": "동종업계 도입 사례집 받기",   "type": "material"},
    "fail":      {"label": "체험형 데모 계정 신청",       "type": "demo"},
    "material":  {"label": "맞춤형 커리큘럼 제안서 받기", "type": "material"},
}
_DEFAULT_CTA = {"label": "맞춤형 커리큘럼 제안서 받기", "type": "material"}


def _strip_closing(body: str) -> str:
    """LLM이 실수로 넣은 맺음말(마지막 줄의 '~~ 드림' 등)을 제거한다.

    마무리 서명은 본문이 아니라 CTA 링크 뒤에 별도 closing 으로 부착하므로,
    본문은 CTA 문장으로 끝나야 한다(드림이 CTA 링크 앞에 오지 않도록).
    """
    return re.sub(r"\s*\n[^\n]*드림\s*$", "", body.rstrip()).rstrip()


def _dedupe_name(body: str, name: str) -> str:
    """이름 서두-only 보장 — 첫 등장만 남기고 이후 '{name}님(조사)'·'{name}'를 제거(LLM이 가끔 반복)."""
    if not name or body.count(name) <= 1:
        return body
    first = body.find(name)
    head, tail = body[: first + len(name)], body[first + len(name):]
    tail = re.sub(re.escape(name) + r"님(께서는|께서|께|은|는|이|가|에게|,)?\s*", "", tail)
    tail = re.sub(re.escape(name) + r"\s*", "", tail)
    return head + tail


def _chatbot_ctx(trend, reference, cta):
    """content/chatbot_qa.answer_question 가 grounding에 쓰는 ctx (랜딩 챗봇은 content 모듈 재사용)."""
    qa = trend.get("summary", "")
    if reference:
        qa += f"\n참고 사례: {reference.get('summary')} (성과 {reference.get('outcome_metric')})"
    return {
        "product": "Day1 직무별 AI 교육 / 리더십·PBL·AX 진단",
        "curriculum": "",
        "topic": trend.get("keyword", ""),
        "cta": cta,
        "qa_context": qa,
    }


def _process_contact(c: dict, references: list, use_mock: bool, cfg, slog) -> dict:
    """한 사람(=한 에이전트)의 전체 생성: 분류→매칭→variant→본문·제목 생성→검증→재생성.

    병렬 워커로 호출된다. 진행 로그는 slog(thread-safe)로 emit. 반환은 집계용 결과 dict.
    """
    # 어느 워커(에이전트)가 처리하는지 — 로그에 [Agent N] 라벨로 표시.
    _tn = threading.current_thread().name.rsplit("_", 1)[-1]
    tag = f"[Agent {int(_tn) + 1}]" if _tn.isdigit() else "[Agent]"

    cls = classifier.classify(c)
    ref = prompt_builder.match_reference(c, references)
    trend = c["primary_trend"]
    variant = subject_agent.choose_variant(c, cls, ref, cfg)
    cta_def = CTA_BY_ANGLE.get(variant["lead_angle"], _DEFAULT_CTA)
    cta, cta_type = cta_def["label"], cta_def["type"]
    demo_tag = " ·실발송데모" if c.get("is_demo") else ""
    slog(f"{tag} ▶ {c['name']}·{c['company']}{demo_tag} — "
         f"분류 {'·'.join(cls['segment_flags'])} · reference {ref.get('ref_id') if ref else '없음'} · "
         f"앵글 {variant['lead_angle']} · CTA {cta_type}")
    body_prompt = prompt_builder.build_body_prompt(c, cls, trend, ref, cta, cfg)
    _silent = lambda *a, **k: None  # noqa: E731

    try:
        report = {"overall_pass": False, "failed": ["init"]}
        body = subj = None
        for attempt in range(cfg.MAX_REGEN + 1):
            body = generator.generate_body(body_prompt, mock=use_mock)
            subj = subject_agent.generate_subject(c, trend, ref, cls, variant, mock=use_mock, cfg=cfg)
            report = validator.validate(c, subj["chosen"], body, variant, cfg, log=_silent)
            if report["overall_pass"]:
                break
            slog(f"{tag}   ↻ {c['name']} 검증 반려({', '.join(report['failed'])}) → 재생성")
        attempts = attempt + 1
        slog(f"{tag}   ↳ {c['name']} 제목 \"{subj['chosen']}\" · 시도 {attempts}회 · "
             f"검증 {'✓ 통과' if report['overall_pass'] else '✗ 반려'}")
    except Exception as e:
        slog(f"{tag}   ✗ {c['name']} 에러: {type(e).__name__}: {e}")
        return {"error": {"contact_id": c["contact_id"], "error": f"{type(e).__name__}: {e}"}}

    body = _dedupe_name(body, c["name"])  # 이름 서두-only 보장(LLM 반복 방어)
    body = _strip_closing(body)           # 혹시 LLM이 넣은 서명 제거 — 드림은 CTA 뒤에 별도 부착
    email = {
        "contact_id": c["contact_id"],
        "name": c["name"],
        "company": c["company"],
        "is_demo": bool(c.get("is_demo")),
        "segment_flags": cls["segment_flags"],
        "matched_trend": trend.get("trend_id"),
        "matched_reference": ref.get("ref_id") if ref else None,
        "subject": subj["chosen"],
        "subject_candidates": subj["candidates"],
        "subject_variant": variant,
        "prompts": {
            "subject_system": subj.get("prompt_system", ""),
            "subject_user": subj.get("prompt_user", ""),
            "body_system": body_prompt["system"],
            "body_user": body_prompt["user"],
        },
        "body": body,
        "cta": cta,
        "cta_type": cta_type,
        "closing": f"{cfg.SENDER_TITLE}\n{cfg.SENDER_NAME} 드림",
        "chatbot_ctx": _chatbot_ctx(trend, ref, cta),
        "validation": {"overall_pass": report["overall_pass"], "failed": report["failed"]},
        "attempts": attempts,
    }
    return {"email": email, "attempts": attempts, "flags": cls["segment_flags"],
            "angle": variant["lead_angle"], "ref": bool(ref), "passed": report["overall_pass"]}


def run_pipeline(mock: bool = False, limit: int | None = None, target_ids: list[str] | None = None, exact: bool = False, log=print) -> dict:
    use_mock = mock or llm_mode() == "mock"
    log(f"[load] 입력 로드 ({DATA_DIR})")
    inp = loader.load_inputs(DATA_DIR)
    log(f"  trends={len(inp['trends'])} contacts={len(inp['contacts'])} references={len(inp['references'])} send_log={len(inp['send_index'])}명")

    log("[select] 태그매칭 + 주기성 + 우선순위" + (f" · 지정 타깃 {len(target_ids)}명" if target_ids else ""))
    cands = selector.select_contacts(inp["contacts"], inp["trends"], inp["send_index"], config, log=log, target_ids=target_ids, exact=exact)
    if limit and not target_ids:  # 지정 타깃 모드는 명단 전원 생성(limit 무시)
        cands = cands[:limit]
    log(f"  생성 대상 {len(cands)}명 (mode={'mock' if use_mock else 'gemini'})")

    flagdist: Counter = Counter()
    angle_dist: Counter = Counter()
    ref_matched = 0
    val_passed = 0
    regen_total = 0
    emails: list[dict] = []
    errors: list[dict] = []

    # 여러 '에이전트'(워커)를 병렬로 돌린다 — 사람별 생성이 동시에 진행되며 로그가 섞여 흐른다.
    # 로그/스트리밍 출력은 stdout 한 줄 단위 — lock으로 줄이 깨지지 않게 보호.
    pool = max(1, getattr(config, "AGENT_POOL", 4))
    _lock = threading.Lock()

    def slog(msg: str) -> None:
        with _lock:
            log(msg)

    log(f"  에이전트 {pool}개 병렬 생성 시작 ({len(cands)}명)")
    with concurrent.futures.ThreadPoolExecutor(max_workers=pool, thread_name_prefix="agent") as ex:
        futs = [ex.submit(_process_contact, c, inp["references"], use_mock, config, slog) for c in cands]
        for fut in concurrent.futures.as_completed(futs):
            r = fut.result()
            if "error" in r:
                errors.append(r["error"])
                continue
            for f in r["flags"]:
                flagdist[f] += 1
            angle_dist[r["angle"]] += 1
            if r["ref"]:
                ref_matched += 1
            if r["passed"]:
                val_passed += 1
            regen_total += r["attempts"] - 1
            emails.append(r["email"])
            slog("EMAIL::" + json.dumps(r["email"], ensure_ascii=False))  # 완료되는 대로 즉시 emit

    # 최종 결과 파일은 데모 3인을 앞으로 정렬(스트리밍 순서는 완료 순 = 병렬이라 무작위).
    emails.sort(key=lambda e: not e.get("is_demo"))

    payload = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "mode": "mock" if use_mock else "gemini",
        "summary": {
            "total_candidates": len(cands),
            "generated": len(emails),
            "validation_passed": val_passed,
            "regenerations": regen_total,
            "flag_distribution": dict(flagdist),
            "subject_angle_distribution": dict(angle_dist),
            "reference_matched": ref_matched,
            "errors": len(errors),
        },
        "emails": emails,
        "errors": errors,
    }
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    log(f"[done] {OUT_PATH} — 생성 {len(emails)} · 검증통과 {val_passed} · 재생성 {regen_total} · 에러 {len(errors)}")
    return payload
