# 발송·추적 시스템 (coldmail-send)

콜드메일 파이프라인 4단계 — 콘텐츠를 실제 발송하고 열람·클릭·문의 행동을 수집한다.
원본 Salesmap DB는 읽기 전용. 발송·추적 결과는 이 폴더의 `tracking_log.db`에만 적재한다.

## 파일
| 파일 | 역할 |
|---|---|
| `init_db.py` | `tracking_log.db` 3개 테이블 생성 (최초 1회) |
| `register_sender.py` | 발송자(이름·이메일) 등록 (최초 1회) |
| `tracking_server.py` | 추적 서버(Flask) — 열람/클릭/폼 수집, 행동 이력 뷰 (상시 구동) |
| `send.py` | 콘텐츠 JSON(§3) 받아 추적 주입 후 Gmail 발송 |
| `adapter.py` | 콘텐츠 생성 출력 + 타깃 정보 → 발송 입력 JSON 변환 |
| `recipients.demo.json` | 데모 수신 주소 매핑 (people_id → 동의된 실제 이메일) |
| `content.sample.json` | 발송 입력 JSON 형식 예시 |

## 설치
```bash
pip install -r requirements.txt   # 추적 서버용 Flask (나머지는 표준 라이브러리)
```

## 실행 순서
```bash
# 1) 로그 DB 초기화 (1회)
python init_db.py

# 2) 발송자 등록 (1회)
python register_sender.py "홍길동" "hong@day1company.co.kr"

# 3) 추적 서버 구동 (상시) — 기본 포트 5050 (macOS의 5000은 AirPlay Receiver가 점유)
python tracking_server.py        # 포트 변경: TRACKING_PORT=5060 python tracking_server.py
#   필요 시: ngrok http 5050  → 받은 https URL 을 아래 TRACKING_BASE_URL 로

# 4) 콘텐츠 생성(3단계) → 발송용 JSON 내보내기
#    백엔드 POST /api/send/export 로 coldmail-send/content_out.json 생성
#    (또는 content.sample.json 형식의 파일 직접 준비)

# 5) 어댑터: 콘텐츠 출력 + 타깃 정보 → 발송 입력
python adapter.py content_out.json --out send_in.json
#    recipients.demo.json 에 people_id → 동의된 이메일을 채워둘 것

# 6) 발송
export TRACKING_BASE_URL="https://<ngrok>.ngrok.io"   # 미설정 시 localhost:5050
export GMAIL_USER="you@gmail.com"
export GMAIL_APP_PASSWORD="<앱 비밀번호>"               # 미설정 시 DRY-RUN
python send.py send_in.json

# 7) 행동 확인
open http://localhost:5050/events          # HTML 뷰
curl http://localhost:5050/api/events      # JSON
```

## DRY-RUN
`GMAIL_USER`/`GMAIL_APP_PASSWORD`가 없으면 실제 발송 대신 추적이 주입된 HTML을
`out/<send_id>.html`로 저장한다. 그 파일을 브라우저로 열면 `/open` 픽셀·`/click`
링크가 동작해 추적 서버에 이벤트가 쌓이는 것을 로컬에서 확인할 수 있다.

## 발송 입력 형식 (§3)
`content.sample.json` 참조. 사전 점검(미승인/수신거부/미동의/이메일 오류) 위반 시
발송하지 않고 `email_send_log`에 `status=excluded`로 기록된다.

## 피드백 루프 신호 출처
이 모듈은 피드백 루프(`피드백_루프_명세서.md` Stage 5~7)의 **신호 출처**다. 추적 서버가
행동을 `tracking_log.db`(`behavior_event_log`)에 적재하면, content-generation 의
collector 가 그 DB를 직접 읽어 개인/규칙 층위를 갱신한다(루프 구현은 별도 작업).

### 수집 이벤트
| 추적 엔드포인트 | DB event_type | 명세 event_type |
|---|---|---|
| `GET /open?send_id=` | `open` | `open` (인지) |
| `GET /click?send_id=&link_id=&to=` | `click` | `click` (리드) — `link_id`로 블록 귀인(CTA=`cta`) |
| `GET /form?kind=form\|seminar` | `form_submit` / `seminar_apply` | `inquiry` (유효리드) |
| `POST /chatbot`, `POST /chatbot-ask` | `chatbot_query` | `chatbot` (전 단계 횡단) |
| `GET /unsubscribe?send_id=` | `unsubscribe` | `unsubscribe` (부정신호) |
| `GET\|POST /spam?send_id=` | `spam` | `spam` (부정신호) |

> 4단계 UI는 DB 원본 이름(`form_submit`/`chatbot_query` 등)을 쓰므로 DB는 바꾸지 않는다.
> 명세 이름으로의 정규화는 `store.export_raw_events()` 한 곳에서만 한다.

### 공통 스키마 (collector 입력)
`store.export_raw_events()` → `[{contact_id, event_type, timestamp, payload}]`
- `event_type ∈ open / click / inquiry / chatbot / unsubscribe / spam`
- `payload`: click→`{block}`(=link_id), chatbot→`{text}`, 그 외 `{detail}` 또는 `{}`

### 부정신호 (명세 §2.5 — 필수)
- **수신거부**: 메일 푸터 `수신거부` 링크 + `List-Unsubscribe` 헤더 → `/unsubscribe` → `unsubscribe` 이벤트.
- **스팸신고**: ESP 피드백 루프(FBL) 웹훅 대용 `/spam` → `spam` 이벤트.
- `status` 전환(`unsubscribed`/`blocked` 영구 제외)은 피드백 루프의 `profile_updater`가 처리. 여기서는 신호만 적재한다.
