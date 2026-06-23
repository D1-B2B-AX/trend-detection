"""Gemini LLM wrapper with deterministic mock fallback when GEMINI_API_KEY is absent."""
from __future__ import annotations

import json
import os
import re
import threading
import time
from collections import deque
from typing import Any

try:
    from google import genai as google_genai  # google-genai SDK
    _GEMINI_AVAILABLE = True
except ImportError:
    _GEMINI_AVAILABLE = False


# 모델 정책 (용도별 분리):
#   Flash — 판별·분류·실시간(고volume·구조적·속도): 태깅 · 게이트 · 검증 · 챗봇
#   Pro   — 생성·창작·추론(저volume·품질이 결과물·사람이 읽음): 본문 · 제목 · 카피변형 · 분석리포트
FLASH_MODEL = os.getenv("GEMINI_FLASH_MODEL", "gemini-2.5-flash")
PRO_MODEL = os.getenv("GEMINI_PRO_MODEL", "gemini-2.5-pro")
TAG_MODEL = os.getenv("GEMINI_TAG_MODEL", FLASH_MODEL)    # 태깅 (Flash)
GATE_MODEL = os.getenv("GEMINI_GATE_MODEL", FLASH_MODEL)  # 관련성 게이트 (Flash)


def _has_real_key() -> bool:
    return _GEMINI_AVAILABLE and bool(os.getenv("GEMINI_API_KEY", "").strip())


def llm_mode() -> str:
    return "gemini" if _has_real_key() else "mock"


def models_in_use() -> dict[str, str]:
    return {
        "provider": "gemini" if llm_mode() == "gemini" else "mock",
        "tag_model": TAG_MODEL,
        "gate_model": GATE_MODEL,
        "gen_model": PRO_MODEL,  # 본문·제목·카피변형·분석리포트
    }


_CLIENT: Any = None
_REQ_TS: deque[float] = deque()
_RPM_LOCK = threading.Lock()  # 병렬 태깅 시 RPM 스로틀을 스레드 안전하게


def _client() -> Any:
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = google_genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    return _CLIENT


def _extract_json(text: str) -> Any:
    """Extract first JSON value from a model response, tolerating fences and prose."""
    fence = re.search(r"```(?:json)?\s*([\s\S]+?)```", text)
    candidate = (fence.group(1) if fence else text).strip()
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        for opener, closer in [("{", "}"), ("[", "]")]:
            start = candidate.find(opener)
            end = candidate.rfind(closer)
            if start != -1 and end != -1 and end > start:
                try:
                    return json.loads(candidate[start : end + 1])
                except json.JSONDecodeError:
                    continue
    raise ValueError(f"Could not parse JSON from LLM output: {text[:200]}")


def _rpm_limit() -> int:
    return max(1, int(os.getenv("GEMINI_RPM_LIMIT", "5")))


def _throttle_by_rpm() -> None:
    # 락으로 admission을 직렬화해 병렬 호출에서도 RPM 한도를 정확히 지킨다.
    with _RPM_LOCK:
        limit = _rpm_limit()
        now = time.monotonic()
        while _REQ_TS and now - _REQ_TS[0] >= 60.0:
            _REQ_TS.popleft()
        if len(_REQ_TS) >= limit:
            wait_s = 60.0 - (now - _REQ_TS[0]) + 0.05
            if wait_s > 0:
                time.sleep(wait_s)
                now = time.monotonic()
                while _REQ_TS and now - _REQ_TS[0] >= 60.0:
                    _REQ_TS.popleft()
        _REQ_TS.append(time.monotonic())


def _is_retryable(exc: Exception) -> bool:
    """일시적 오류 — 레이트리밋(429)·서버 과부하(503/UNAVAILABLE)뿐 아니라
    일시적 네트워크/TLS 오류(연결 리셋·SSL 핸드셰이크 깨짐·읽기 타임아웃 등)도 재시도.

    503은 요청량과 무관한 Google 측 과부하라 backoff 재시도가 정답(RPM 증가는 역효과).
    병렬 에이전트가 동시에 커넥션을 열면 httpx 풀에서 산발적으로 ReadError/SSL
    'WRONG_VERSION_NUMBER' 가 나는데, 이는 일시적이라 재시도로 대부분 해소된다.
    (타입명까지 함께 매칭 — httpx.ReadError 등은 메시지에 키워드가 없을 수 있음)"""
    blob = f"{type(exc).__name__} {exc}".upper()
    return any(
        k in blob
        for k in (
            # API 측 일시 오류
            "RESOURCE_EXHAUSTED", "429", "503", "UNAVAILABLE", "OVERLOADED",
            "500", "INTERNAL", "502", "504", "DEADLINE",
            # 전송/TLS 계층 일시 오류 (httpx / ssl)
            "READERROR", "WRITEERROR", "CONNECTERROR", "CONNECTTIMEOUT",
            "READTIMEOUT", "WRITETIMEOUT", "POOLTIMEOUT", "REMOTEPROTOCOLERROR",
            "TRANSPORTERROR", "WRONG_VERSION_NUMBER", "SSL", "EOF OCCURRED",
            "CONNECTION RESET", "CONNECTION ABORTED", "CONNECTION REFUSED", "BROKEN PIPE",
        )
    )


def _retry_after_seconds(exc: Exception) -> float | None:
    msg = str(exc)
    patterns = [
        r"retry in\s*([0-9]+(?:\.[0-9]+)?)s",
        r"'retryDelay':\s*'([0-9]+)s'",
        r"retryDelay:\s*'([0-9]+)s'",
    ]
    for p in patterns:
        m = re.search(p, msg, flags=re.IGNORECASE)
        if m:
            try:
                return float(m.group(1))
            except ValueError:
                return None
    return None


def call_json(
    prompt: str,
    *,
    system: str | None = None,
    max_tokens: int = 1024,
    model: str | None = None,
    thinking_budget: int | None = None,
) -> Any:
    """Run a single JSON-returning call against Gemini. Raises if no key.

    thinking_budget: when set (e.g. 0), caps Gemini 2.5 "thinking" tokens. For
    simple JSON extraction, 0 disables thinking so a small max_output_tokens
    budget isn't eaten by reasoning — otherwise the visible JSON gets truncated
    and fails to parse (the cause of every doc falling back to "기타").
    """
    if not _has_real_key():
        raise RuntimeError("GEMINI_API_KEY not set")
    from google.genai import types as genai_types

    model_name = model or TAG_MODEL
    is_pro = "pro" in model_name.lower()

    # gemini-2.5-pro 는 thinking 전용 모델 → budget 0(생각 끄기)이 400 에러.
    # 또한 thinking 이 max_output_tokens 를 잠식해 본문 JSON 이 빈 문자열로 잘릴 수 있으므로,
    # pro 는 thinking budget 을 고정하고 출력 토큰에 그만큼 여유를 더해 출력이 굶지 않게 한다.
    tb = thinking_budget
    if is_pro:
        if not tb or tb <= 0:
            tb = 2048
        max_tokens = max(max_tokens, 1024) + tb + 512

    cfg_kwargs: dict[str, Any] = dict(
        system_instruction=system or "You return only valid JSON, no commentary.",
        response_mime_type="application/json",
        max_output_tokens=max_tokens,
        temperature=0.2,
    )
    if tb is not None:
        cfg_kwargs["thinking_config"] = genai_types.ThinkingConfig(thinking_budget=tb)
    cfg = genai_types.GenerateContentConfig(**cfg_kwargs)
    max_retries = max(0, int(os.getenv("GEMINI_MAX_RETRIES", "2")))
    base_backoff = max(0.5, float(os.getenv("GEMINI_BACKOFF_BASE_SECONDS", "1.5")))

    for attempt in range(max_retries + 1):
        _throttle_by_rpm()
        try:
            resp = _client().models.generate_content(
                model=model_name,
                contents=prompt,
                config=cfg,
            )
            return _extract_json(resp.text or "")
        except Exception as e:
            if not _is_retryable(e) or attempt >= max_retries:
                raise
            retry_s = _retry_after_seconds(e)
            if retry_s is None:
                retry_s = base_backoff * (2**attempt)
            time.sleep(min(90.0, retry_s + 0.2))

    raise RuntimeError("unreachable")


# ---- Mock fallback (used only when GEMINI_API_KEY is absent) ---------------
_MOCK_TOPIC_RULES = [
    ("AI 기반 직무교육 도입", ["AI 기반 직무교육", "맞춤 직무교육", "적응형 학습", "AI 활용 교육", "AI 활용 직업훈련", "AI·반도체 과정", "AI 활용 능력"]),
    ("생성형 AI 도입 확대", ["생성형 AI", "Generative AI", "기업용 LLM", "LLM 시장", "AI 도입률", "AI 활용이"]),
    ("AI 에이전트·운영 인재", ["AI 에이전트", "운영 인력", "운영자 중심", "운영·검증"]),
    ("AX 진단·DX→AX 전환", ["AX 진단", "AX 도입", "AI Transformation", "DX에서 AX", "AI 전환"]),
    ("AI 시대의 조직·직무 재설계", ["조직 재설계", "직무 재설계", "직무·조직 재설계", "CHRO 어젠다"]),
    ("PBL·현업 문제해결 워크숍", ["PBL", "프로젝트 기반 학습", "현업 문제 해결", "워크숍"]),
    ("리더십 교육 — 생성형 AI 시뮬레이션", ["시뮬레이션 기반 리더십", "리더십 교육"]),
    ("산업안전 교육 의무화", ["산업안전 교육", "안전 교육", "중대재해"]),
    ("반도체 산업 정책·인력", ["반도체 보조금", "반도체 특별법", "첨단 패키징", "반도체 라인 작업자", "반도체 산업"]),
    ("제조업 디지털 전환·재교육", ["스마트팩토리", "제조업 디지털", "현장 인력", "작업자 재교육"]),
    ("금융권 AI·디지털 자산 규제", ["디지털 자산", "가상자산", "금융권 AI", "리스크 거버넌스"]),
    ("제약·바이오 AI 도입", ["신약 개발 AI", "임상시험", "융합형 교육과정", "바이오 인력"]),
]


def mock_tag_document(doc: dict) -> dict:
    text = (doc.get("title", "") + " " + doc.get("body", ""))
    topics: list[dict] = []
    for topic, kws in _MOCK_TOPIC_RULES:
        for kw in kws:
            if kw in text:
                topics.append({"topic": topic, "keywords": [kw]})
                break
    if not topics:
        topics.append({"topic": "기타", "keywords": []})
    return {"doc_id": doc["doc_id"], "topics": topics}


def mock_relevance_score(channel_name: str, target_tags: dict) -> dict:
    name = channel_name.lower()
    hits = 0
    notes: list[str] = []
    for kw, label in [
        ("hr", "HR/HRD 관련 시그널"),
        ("learn", "L&D 관련 시그널"),
        ("교육", "교육 키워드"),
        ("산업", "산업 시그널"),
        ("ai", "AI 시그널"),
        ("디지털", "디지털 시그널"),
    ]:
        if kw in name:
            hits += 1
            notes.append(label)
    score = min(1.0, 0.35 + 0.15 * hits)
    return {"score": score, "rationale": ", ".join(notes) or "이름 기반 근거 부족"}
