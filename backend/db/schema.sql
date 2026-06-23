-- ============================================================================
-- Day1 콜드메일 파이프라인 — Product DB 스키마 (PostgreSQL)
-- ============================================================================
-- 데이터 2층 구조:
--   ① System of Record = CRM(Salesmap)        … 고객 마스터의 권위 원본. 우리가 만들지 않음.
--   ② Product DB (이 스키마)                   … 사이클이 만들어내는 운영/파생 데이터.
--
-- 원칙:
--   - 고객 마스터를 복제하지 않는다. organization/customer 는 CRM에서 동기화된 "읽기 모델(projection)".
--     CRM 이 쓰기의 권위 원본이고, 우리는 derived 신호만 만들어 CRM 에 환류(write-back)한다.
--   - 사이클 산출물(트렌드·타깃 추천·생성 콘텐츠·발송·추적)은 CRM 에 없는 우리 고유 데이터 → 여기 저장.
--   - 닫힌 루프: behavior_event 를 집계해 customer.last_* 컬럼을 갱신하고, 그 값을 CRM 으로 환류.
--
-- 적용: PostgreSQL 13+ (gen_random_uuid() 내장). ORM 은 SQLModel/SQLAlchemy+Alembic 권장.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- ① CRM 동기화 읽기 모델 (organization, customer) — CRM 이 SoR, 여기는 projection
-- ----------------------------------------------------------------------------

CREATE TABLE organization (
    id              TEXT PRIMARY KEY,            -- CRM organization id
    name            TEXT NOT NULL,
    industry_slug   TEXT,                        -- 트렌드 모듈 산업군 매핑 파생 키
    industry_major  TEXT,                        -- 업종 구분(대) — 실 DB 분포 기준
    company_size    TEXT,                        -- 기업 규모
    raw             JSONB NOT NULL DEFAULT '{}'::jsonb,  -- CRM 동기화 원본 페이로드 보존(정합성)
    synced_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_org_industry ON organization (industry_slug);

CREATE TABLE customer (
    id                  TEXT PRIMARY KEY,        -- CRM person/contact id
    organization_id     TEXT REFERENCES organization (id) ON DELETE SET NULL,
    name                TEXT,                    -- CRM 에선 가명화됨
    email               TEXT,                    -- CRM 에선 redacted; 발송엔 동의된 주소 사용
    -- 세그먼트/단계
    journey_stage       TEXT,                    -- 고객 여정 단계
    is_new_mql          BOOLEAN,                 -- 신규 MQL
    customer_status     TEXT,                    -- 고객 상태
    title               TEXT,                    -- 직급/직책
    position            TEXT,                    -- 포지션
    responsibility      TEXT,                    -- 담당 업무
    education_area      TEXT,                    -- 담당 교육 영역
    interests           JSONB NOT NULL DEFAULT '[]'::jsonb,  -- 관심사
    -- 동의/수신 (발송 사전 점검에 사용)
    marketing_consent   BOOLEAN NOT NULL DEFAULT TRUE,       -- 마케팅 수신 동의
    opt_out             BOOLEAN NOT NULL DEFAULT FALSE,      -- 수신 거부 여부
    -- 참여 이력 (※ last_* 는 behavior 환류 대상 = 닫힌 루프)
    seminar_attended    BOOLEAN,                 -- 세미나참석
    webinar             BOOLEAN,                 -- 웨비나
    last_email_open_at   TIMESTAMPTZ,            -- 최근 이메일 오픈일   ← open 환류
    last_webform_submit_at TIMESTAMPTZ,          -- 최근 웹폼 제출 날짜  ← form_submit 환류
    last_activity_at     TIMESTAMPTZ,            -- 최근 고객 활동일     ← 모든 행동 환류
    -- 딜/시퀀스 지표
    open_deals          INTEGER DEFAULT 0,       -- 진행중 딜 개수
    deals               INTEGER DEFAULT 0,       -- 딜 개수
    won_deals           INTEGER DEFAULT 0,       -- 성사된 딜 개수
    sequence_enrollments INTEGER DEFAULT 0,      -- 누적 시퀀스 등록수
    raw                 JSONB NOT NULL DEFAULT '{}'::jsonb,  -- CRM 동기화 원본(people.json 레코드 그대로) — read 경로 정합성 보장
    synced_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_customer_org   ON customer (organization_id);
CREATE INDEX idx_customer_email ON customer (email);
CREATE INDEX idx_customer_stage ON customer (journey_stage);

-- ----------------------------------------------------------------------------
-- ② 사이클 산출물 — 우리 프로덕트 고유 데이터
-- ----------------------------------------------------------------------------

-- 파이프라인 1회 실행 단위 (2단계 트렌드 → 3단계 콘텐츠 → 4단계 발송)
CREATE TABLE cycle (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    industry_slug  TEXT,                         -- 이번 사이클 대상 산업군
    discipline     TEXT,
    status         TEXT NOT NULL DEFAULT 'running'  -- running | done | failed
                   CHECK (status IN ('running','done','failed')),
    params         JSONB NOT NULL DEFAULT '{}'::jsonb,
    started_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at    TIMESTAMPTZ
);

-- 2단계: 사이클에서 감지된 트렌드 (태그/근거 포함)
CREATE TABLE trend (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cycle_id       UUID NOT NULL REFERENCES cycle (id) ON DELETE CASCADE,
    topic          TEXT NOT NULL,
    industry_slug  TEXT,
    priority       REAL,                         -- 0..1
    spread         INTEGER,                      -- 교차 채널 출현 수
    keywords       JSONB NOT NULL DEFAULT '[]'::jsonb,
    evidence       JSONB NOT NULL DEFAULT '[]'::jsonb,  -- [{title, channel_name, url}]
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_trend_cycle ON trend (cycle_id);

-- 3단계 입력의 핵심 산출물: 누구에게 어떤 트렌드/상품을 추천하는가
CREATE TABLE target_recommendation (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cycle_id           UUID NOT NULL REFERENCES cycle (id) ON DELETE CASCADE,
    customer_id        TEXT NOT NULL REFERENCES customer (id) ON DELETE CASCADE,
    trend_id           UUID REFERENCES trend (id) ON DELETE SET NULL,
    topic              TEXT,
    matched_product    TEXT,
    matched_curriculum TEXT,
    archetype          CHAR(1) CHECK (archetype IN ('A','B','C')),  -- 자료형/진단형/체험형
    segment            TEXT,
    match_score        REAL,                     -- 트렌드↔상품 적합도
    target_fit         REAL,                     -- 상품↔타깃 적합도
    priority           REAL,
    rationale          TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_rec_cycle    ON target_recommendation (cycle_id);
CREATE INDEX idx_rec_customer ON target_recommendation (customer_id);
CREATE INDEX idx_rec_priority ON target_recommendation (priority DESC);

-- 3단계: 추천에 대해 생성된 콘텐츠 (버전 관리)
CREATE TABLE generated_content (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    recommendation_id  UUID REFERENCES target_recommendation (id) ON DELETE CASCADE,
    customer_id        TEXT REFERENCES customer (id) ON DELETE SET NULL,  -- 데모 발송은 실 고객 미연결(NULL) 허용
    version            INTEGER NOT NULL DEFAULT 1,
    archetype          CHAR(1) CHECK (archetype IN ('A','B','C')),
    subject            TEXT,
    subject_candidates JSONB NOT NULL DEFAULT '[]'::jsonb,
    body_html          TEXT,
    cta                TEXT,
    closing            TEXT,
    chatbot_context    TEXT,                     -- embedded_chatbot_context (랜딩 챗봇 Q&A)
    matched_product    TEXT,
    matched_curriculum TEXT,
    topic              TEXT,
    validation         JSONB,                    -- {checks, overall_pass, failed}
    approved           BOOLEAN NOT NULL DEFAULT FALSE,  -- 사람 검수 결과
    approved_by        TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_content_rec      ON generated_content (recommendation_id);
CREATE INDEX idx_content_customer ON generated_content (customer_id);

-- ----------------------------------------------------------------------------
-- ③ 발송·추적 (현재 sqlite tracking_log.db 의 자리)
-- ----------------------------------------------------------------------------

CREATE TABLE sender (
    id          TEXT PRIMARY KEY,                -- "SENDER-xxxx" (앱 생성)
    name        TEXT,
    email       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE email_send (
    id          TEXT PRIMARY KEY,                -- "SEND-xxxx" (앱 생성, 메일 추적 링크에 박힘)
    content_id  UUID REFERENCES generated_content (id) ON DELETE SET NULL,
    customer_id TEXT REFERENCES customer (id) ON DELETE SET NULL,
    sender_id   TEXT REFERENCES sender (id) ON DELETE SET NULL,
    archetype   CHAR(1),
    subject     TEXT,
    to_email    TEXT,
    status      TEXT NOT NULL                    -- sent | failed | excluded
                CHECK (status IN ('sent','failed','excluded')),
    detail      TEXT,                            -- 실패/제외 사유
    sent_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_send_customer ON email_send (customer_id);
CREATE INDEX idx_send_content  ON email_send (content_id);
CREATE INDEX idx_send_sent_at  ON email_send (sent_at DESC);

CREATE TABLE behavior_event (
    id           BIGSERIAL PRIMARY KEY,
    send_id      TEXT REFERENCES email_send (id) ON DELETE CASCADE,   -- 챗봇 등은 NULL 가능
    customer_id  TEXT REFERENCES customer (id) ON DELETE SET NULL,
    event_type   TEXT NOT NULL                    -- open|click|form_submit|seminar_apply|chatbot_query
                 CHECK (event_type IN ('open','click','form_submit','seminar_apply','chatbot_query')),
    event_detail TEXT,
    occurred_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_event_send     ON behavior_event (send_id);
CREATE INDEX idx_event_customer ON behavior_event (customer_id, occurred_at DESC);
CREATE INDEX idx_event_type     ON behavior_event (event_type);

-- ----------------------------------------------------------------------------
-- 발송 현황 뷰 — "누구한테 / 어떤 제목으로 / 어떤 행동" 한눈에 (이름·회사 조인 + 행동 집계)
--   SELECT * FROM v_send_report ORDER BY sent_at DESC;
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_send_report AS
SELECT es.id                                                   AS send_id,
       es.customer_id,
       cu.name                                                 AS name,
       o.name                                                  AS company,
       es.subject,
       es.archetype,
       es.status,
       es.to_email,
       es.sent_at,
       count(be.*) FILTER (WHERE be.event_type = 'open')          AS opens,
       count(be.*) FILTER (WHERE be.event_type = 'click')         AS clicks,
       count(be.*) FILTER (WHERE be.event_type = 'form_submit')   AS form_submits,
       count(be.*) FILTER (WHERE be.event_type = 'chatbot_query') AS chatbot_queries,
       max(be.occurred_at)                                     AS last_activity_at
FROM email_send es
LEFT JOIN customer cu       ON cu.id = es.customer_id
LEFT JOIN organization o    ON o.id = cu.organization_id
LEFT JOIN behavior_event be ON be.send_id = es.id
GROUP BY es.id, cu.name, o.name;


-- ----------------------------------------------------------------------------
-- 닫힌 루프 헬퍼 — behavior_event 집계를 customer.last_* 로 환류(=CRM 동기화 대상)
-- ----------------------------------------------------------------------------
-- 예시: 최근 행동을 customer 에 반영 (배치/트리거로 주기 실행 후 CRM 으로 write-back)
--   UPDATE customer c SET
--     last_email_open_at     = agg.last_open,
--     last_webform_submit_at = agg.last_form,
--     last_activity_at       = agg.last_any
--   FROM (
--     SELECT customer_id,
--            max(occurred_at) FILTER (WHERE event_type='open')        AS last_open,
--            max(occurred_at) FILTER (WHERE event_type='form_submit') AS last_form,
--            max(occurred_at)                                          AS last_any
--     FROM behavior_event GROUP BY customer_id
--   ) agg
--   WHERE c.id = agg.customer_id;
