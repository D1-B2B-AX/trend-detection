"""상수·임계값·규칙 테이블 (명세서 §3)."""
import os

# ── 실행 기준일 (테스트 고정; 운영 전환 시 datetime.now()로 교체) ──
RUN_DATE = "2026-05-27"

# ── Stage 1: 주기성 필터 ──
MIN_GAP_DAYS = 14          # 최근 발송 후 최소 14일 경과해야 후보 (2주~한 달+ 대상)
MAX_GAP_DAYS = 999999      # 상한 없음 (오래될수록 우선순위만 ↑)
TARGET_COUNT = 200         # 최종 추출 인원

# ── Stage 1: 우선순위 점수 가중치 ("유효 리드 가능성" 신호) ──
SCORE_WEIGHTS = {
    "has_fail_reason": 30,      # 이탈 사유 기록 = 과거 영업 접점 = 재타겟 가치 높음
    "seminar_attended": 25,     # 세미나 참석 = 관심도 입증
    "subscribes_ax": 15,        # AX레터 구독 = AI 교육 관심
    "subscribes_hrd": 8,        # HRD레터 구독 = 일반 관심
    "recency_bonus_max": 22,    # 발송 공백이 길수록 가산
}
# recency_bonus = min(경과일수 / 90, 1.0) * recency_bonus_max

# ── Stage 2: 뉴스레터 → 본문 콘셉트 매핑 ──
NEWSLETTER_RULES = {
    "AX_letter":  "ai_education_recommend",   # AI 교육 추천 톤
    "HRD_letter": "hrd_general_insight",      # HRD 전반 인사이트 톤
}

# ── Stage 3: 직급 → 메일 톤 매핑 ──
SENIORITY_TONE = {
    "staff":     "실무자 톤. 구체적 활용 시나리오와 실습 중심. 친근하되 정중하게.",
    "manager":   "팀 단위 의사결정자 톤. 팀 성과/공수 절감 관점. 간결하고 논리적으로.",
    "executive": "경영진 톤. 조직 역량/리스크/투자 관점. 짧고 임팩트 있게, 디테일은 첨부로.",
}

# ── 발송 담당자(서명) — 본문 마지막 서명에 사용 ──
# 추후 로그인 기능에서 받은 로그인 사용자 이름/이메일로 대체. 지금은 env/기본값 placeholder.
SENDER_NAME = os.getenv("SENDER_NAME", "김도현")
SENDER_EMAIL = os.getenv("SENDER_EMAIL", "hello@day1company.co.kr")
SENDER_TITLE = os.getenv("SENDER_TITLE", "Day1 Company · B2B 교육 컨설턴트")

# ── 제목(subject) agent ──
# 학습 가능한 knob 3종. 열람/클릭 데이터가 쌓이면 variant별 성과로 정책을 학습한다.
# 학습 전(SUBJECT_EXPLORE=True)에는 contact_id 해시로 variant를 탐색적으로 분산해 A/B 데이터를 모은다.
N_SUBJECT_CANDIDATES = 5          # 프롬프트가 만들 '이목 끄는' 제목 후보 수 (그 중 1개 선택)
SUBJECT_EXPLORE = True            # True=탐색(분산), False=학습된 정책(data/subject_policy.json) 사용
LEAD_ANGLES = ["trend", "reference", "fail", "material"]  # 메인 앵글 후보
LEAD_ANGLE_LABEL = {
    "trend": "트렌드 키워드",
    "reference": "동종업계 레퍼런스 사례",
    "fail": "지난 논의(이탈) 맥락의 재연결",
    "material": "자료/가이드 제공",
}

# ── 검증·재생성 ──
MAX_REGEN = 3                     # 제목·본문 검증 실패 시 최대 재생성 횟수
AGENT_POOL = int(os.getenv("CONTENTGEN_AGENT_POOL", "4"))  # 사람별 생성 병렬 워커(에이전트) 수
BODY_MIN_LEN = 400               # 본문 권장 하한(LLM 검수 기준; 규칙 하드게이트는 아님)
BODY_MAX_LEN = 700               # 본문 권장 상한
