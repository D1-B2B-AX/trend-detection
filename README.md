# 트렌드 동향 파악 모듈 — 구현 & 대시보드

[`trend-detection-spec.md`](./trend-detection-spec.md) 명세서에 정의된 4-서브모듈 파이프라인을 구현한 데모.
직군·산업군 태그를 선택하면 **Fetch → Parse → Extract → Discover** 가 SSE로 스트리밍되며
실행 과정과 결과(관심분야 셋·신규 발굴 채널)를 실시간으로 보여준다.

```
[ 태그 선택 ]
    │
    ▼
[1. Fetch  ] 시드 채널(가중치순) 증분 수집      ─┐
[2. Parse  ] 정제·구조화 → 표준 스키마          │ SSE
[3. Extract] LLM 주제 태깅 + 빈도/확산도 집계   │ stream
[4. Discover] 빈약 신호 주제 → 신규 채널 발굴   ─┘
    │
    ▼
[ 관심분야 셋 + 신규 채널(낮은 가중치) ]
```

## 디렉터리

```
trend-detection/
├── trend-detection-spec.md   # 원본 명세
├── backend/                  # FastAPI + SSE 파이프라인
│   ├── main.py               # /api/health, /api/tags, /api/channels, /api/run (SSE)
│   ├── pipeline.py           # 사이클 오케스트레이터 (이벤트 스트림)
│   ├── modules/
│   │   ├── fetch.py          # 모듈 1 (mock + RSS 양쪽)
│   │   ├── parse.py          # 모듈 2
│   │   ├── extract.py        # 모듈 3 (LLM 태깅 + 가중치 반영 집계)
│   │   └── discover.py       # 모듈 4 (관련성 게이트 + 자율 탐색 제어)
│   ├── llm.py                # Anthropic Claude 호출 + mock fallback
│   ├── storage.py            # JSON 영속화 (채널 상태)
│   ├── data/                 # 시드 데이터
│   │   ├── tags.json         # 직군/산업군 태그 정의
│   │   ├── channels.json     # 시드 채널 (§4 매핑 테이블 기반)
│   │   └── mock_docs.json    # 사전 수집된 샘플 문서
│   └── storage/              # 런타임 채널 상태 (자동 생성)
└── frontend/                 # Next.js 14 대시보드
    ├── app/                  # 메인 페이지 (3-step: 태그 → 실행 → 결과)
    ├── components/
    │   ├── TagSelector.tsx   # 다중 선택 칩 (직군/산업군)
    │   ├── ChannelList.tsx   # 매칭된 시드 채널 미리보기 (가중치 바)
    │   ├── StageCard.tsx     # 4단계 진행 카드 + 라이브 로그 콘솔
    │   └── ResultsView.tsx   # 관심분야 셋 테이블 + 신규 채널
    └── lib/api.ts            # SSE 스트림 클라이언트
```

## 실행 방법

### 최초 1회 셋업

```bash
# 백엔드 의존성
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# (선택) 실제 Claude 호출하려면:
cp .env.example .env
# .env 안에 ANTHROPIC_API_KEY 값을 채워 넣음

# 프론트엔드 의존성
cd ../frontend
npm install
```

키가 없으면 `llm_mode=mock`으로 자동 폴백한다 — 데모는 그대로 굴러간다.

### 평소 개발: 한 줄로 백엔드+프론트엔드

```bash
cd frontend
npm run dev
```

`concurrently`가 `uvicorn`(8000)과 `next dev`(3000)를 동시에 띄운다.
한쪽이 죽으면 다른 쪽도 같이 내려간다(`-k`).

개별 실행이 필요하면:

```bash
npm run dev:backend    # uvicorn만
npm run dev:frontend   # next dev만
```

**모델 분리:** LLM 호출은 두 곳뿐이며 각각 별도로 설정한다.

| 호출 위치 | 호출 빈도 | 기본 모델 | env 변수 |
|---|---|---|---|
| 모듈 3 주제 태깅 | 사이클당 N (문서 수) | Sonnet 4.6 | `ANTHROPIC_TAG_MODEL` |
| 모듈 4 관련성 게이트 | 사이클당 ≤ 예산 | Opus 4.7 | `ANTHROPIC_GATE_MODEL` |

대량 호출인 태깅은 Sonnet이면 충분, 판정 품질이 중요한 게이트는 Opus.

### 2) 프론트엔드

```bash
cd frontend
npm install
npm run dev    # http://localhost:3000
```

## 대시보드 사용 흐름

1. **STEP 1 — 태그 선택**
   - 직군(HRD 담당자·팀장 / CHO·CHRO / CDO·혁신부서 / 전략기획)
   - 산업군(제조·반도체 / 금융·보험 / IT·소프트웨어 / 유통·소비재 / 제약·바이오)
   - 데이터 소스: `샘플(mock)` 또는 `실시간 RSS` 토글
   - 선택과 동시에 매칭된 시드 채널 목록·가중치 바 표시
2. **STEP 2 — 파이프라인 실행**
   - "사이클 실행" → 4단계 카드가 순차적으로 활성화/완료 상태 변경
   - 하단 로그 콘솔에 단계별 로그가 라이브로 흐름 (LLM 호출, 게이트 판정 결과 등)
3. **STEP 3 — 결과**
   - 관심분야 셋: 주제별 **빈도·확산·우선순위**(채널 가중치 + 최근성 가중) 및 근거 문서
   - 신규 발굴 채널: 모듈 4가 관련성 게이트를 통과시킨 채널, **낮은 초기 가중치 0.35** 로 시드에 자동 편입

## 점수 산식 (모듈 3)

- `recency_weight = 0.5^(age_days / 14)`  — 14일 반감기
- `frequency_score = Σ (channel_weight × recency_weight)` — 가중치 곱 누적
- `spread_score`   = 해당 주제가 등장한 **서로 다른 채널 수**
- `priority = frequency_score × log(1 + spread_score)` — 단일 채널 편향 패널티

확산도가 낮으면 priority가 자동으로 깎인다 — 명세 §2.3 "생존편향 방지" 그대로.

## 자율 탐색 제어 (모듈 4)

환경변수로 튜닝:

| 변수 | 기본 | 의미 |
|---|---|---|
| `MAX_FETCH_PER_CYCLE` | 40 | 한 사이클 총 수집 상한 |
| `MAX_NEW_CHANNELS_PER_CYCLE` | 3 | 사이클당 신규 편입 채널 예산 |
| `RELEVANCE_THRESHOLD` | 0.6 | LLM 관련성 점수 통과 임계값 |

## API 엔드포인트

| Method · Path | 용도 |
|---|---|
| `GET  /api/health` | 헬스 + LLM 모드 |
| `GET  /api/tags` | 태그 정의 (직군/산업군) |
| `GET  /api/channels` | 현재 시드 채널 (자가 보정 결과 반영) |
| `POST /api/channels/reset` | 시드로 초기화 |
| `POST /api/run` (SSE) | 사이클 실행 — 이벤트 스트림 |

SSE 이벤트 타입: `meta · stage_start · log · stage_done · cycle_done · error`.

## 배포 (권장: Render + Vercel)

이 프로젝트는 프론트(Next.js)와 백엔드(FastAPI)를 분리 배포하는 것이 안정적이다.
특히 `/api/run`은 SSE 스트리밍이므로 상시 서버(백엔드)가 필요하다.

### 1) 백엔드(Render)

- Root Directory: `backend`
- Build Command: `pip install -r requirements.txt`
- Start Command: `uvicorn main:app --host 0.0.0.0 --port $PORT --log-level info`
- `render.yaml`을 루트에 포함했으므로 Blueprint로 바로 생성 가능
- 필수 환경변수:
  - `GEMINI_API_KEY` (수동 입력)
  - `CORS_ALLOW_ORIGINS` (예: `https://<vercel-domain>`)

배포 후 확인:

```bash
curl https://<render-domain>/api/health
```

### 2) 프론트(Vercel)

- Root Directory: `frontend`
- Framework: Next.js (자동 인식)
- 환경변수:
  - `NEXT_PUBLIC_API_BASE=https://<render-domain>`

### 3) CORS 운영값

백엔드는 `CORS_ALLOW_ORIGINS`를 쉼표 구분으로 읽는다.

예시:

```bash
CORS_ALLOW_ORIGINS=https://your-app.vercel.app,https://www.your-domain.com
```

## 배포 (Render만 사용: 백엔드 + 프론트)

`render.yaml`에 두 서비스(`trend-detection-backend`, `trend-detection-frontend`)가 함께 정의돼 있다.

1. Render Blueprint로 생성
2. 백엔드 서비스 env에 `GEMINI_API_KEY` 입력
3. 프론트 서비스 env에 `NEXT_PUBLIC_API_BASE=https://<backend-render-domain>` 입력
4. 백엔드 `CORS_ALLOW_ORIGINS`를 프론트 Render 도메인으로 변경
   - 예: `https://trend-detection-frontend.onrender.com`

## Git 미연결 상태에서 시작

아직 GitHub 연결 전이면 아래 순서로 진행:

```bash
cd /Users/iseojin/Desktop/MSK/26S_CaseCompetition/product/trend-detection
git init
git add .
git commit -m "Initialize trend detection app"
git branch -M main
git remote add origin <YOUR_GITHUB_REPO_URL>
git push -u origin main
```

이후 Render/Vercel에서 해당 GitHub repo를 선택해 연결하면 된다.
