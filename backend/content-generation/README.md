# content-generation — 개인화 이메일 콘텐츠 generation 파이프라인

`콘텐츠_generation_명세서.md`(명세서) 구현. trend-detection 출력 + 자사 고객 DB를 결합해
사람별 개인화 이메일을 생성한다. 기존 `backend/content/`(4모듈·SSE)와 **별개**의 독립 모듈.

## 실행
```bash
cd backend/content-generation
../.venv/bin/python run.py --mock          # mock (API 키 불필요)
../.venv/bin/python run.py --limit 20       # 상위 N명만
../.venv/bin/python run.py                   # 실모드 (GEMINI_API_KEY 있으면 Gemini, 없으면 자동 mock)
```
산출물: `output/personalized_emails.json`

## 파이프라인 (명세서 §0)
load(loader) → select(selector: 태그매칭+주기성+우선순위 → 상위 200) →
각 contact: classify(flag 누적) → match_reference(산업 일치 시만) → build_prompt(flag별 블록 조립) →
generate(generator).

## LLM
명세서는 Anthropic이지만, 본 구현은 **기존 백엔드 Gemini(`backend/llm.py`)를 재사용**한다
(`generator.py` → `llm.call_json`). 키 없으면 자동 mock. (하이픈 디렉터리라 패키지 import 불가 →
`run.py`/`pipeline.py`가 sys.path를 부트스트랩.)

## 데이터 (`data/`)
- `contacts.json` — **자사 고객 JSON DB**. 실제 비식별 DB(`database/salesmap_latest_deidentified.db`)에서
  **자격고객**을 추출해 명세서 스키마로 변환(1회성, 생성 스크립트는 미커밋).
  - 자격고객 정의: people ⋈ organization 중 **① 기업규모≠중소기업** · **② 진행중 딜 0(영업중 아님)** · **③ 수신거부 안 함**
  - universe 11,066명 → 직무군 층화추출 500명. 회사명·업종은 실명, 이름·이메일은 비식별이라 합성.
  - `tags`는 trend `tags.json` 슬러그(hrd/hr/strategy-mgmt/it-dx + 산업)와 동일 → 태그 기반 매칭.
  - `deal_fail_reason`: deal."이탈 사유" 기록자에 한해, 텍스트는 비식별이라 추정 원인 6종(예산/시기/임원진 반대/불만족 대응/니즈 상품 부재/담당자 교체)으로 합성.
- `references.json` — Day1 익명화 사례. `industry`는 산업 슬러그, `job_function_fit`은 직무 코드.
- `trend_input.json` — trend-detection 출력(현재 mock). `target_tags`가 contacts.tags와 교집합.
- `send_log.json` — 발송 이력(주기성 판단). contacts의 최근 발송일에서 파생.
