---
title: salesmap_latest_deidentified.db 테이블/컬럼 설명
generated_at: 2026-05-23 20:02:09
source_db: salesmap_latest_deidentified.db
source_report: deidentification_report.md
---

# salesmap_latest_deidentified.db 테이블/컬럼 설명

## Purpose
- 이 문서는 `salesmap_latest_deidentified.db`를 분석에 사용하기 위한 테이블/컬럼 설명서다.
- 원본 Salesmap DB의 row 구조와 분석용 필드는 유지하되, 개인정보 직접 식별자와 고위험 자유기술 텍스트는 제거된 상태를 기준으로 설명한다.
- DB 사용자는 이 문서를 보고 어떤 필드가 분석 가능하고 어떤 필드는 마스킹되어 사용할 수 없는지 판단한다.

## Files
- 비식별 DB: `salesmap_latest_deidentified.db`
- 비식별 처리 리포트: `deidentification_report.md`
- 원본 DB: `salesmap_latest (2).db`
- 생성 스크립트: `analysis/generate_deidentified_db_docs.py`

## Privacy Contract
- 유지: 기업/기관명, 금액, 날짜, 상태, 파이프라인, 서비스 유형, 산업/규모, 직무/직급 등 분석에 필요한 구조 정보.
- 가명화: `id`, `peopleId`, `organizationId`, `dealId`, `leadId`, `ownerId`, 개인명, 내부 사용자명.
- 제거/마스킹: 이메일, 전화번호, 프로필 사진, 사업자등록번호, 로컬 경로, 메모/웹폼/상담문의/TODO 등 자유기술 텍스트.
- 주의: 기업/기관명은 유지되어 있으므로 외부 반출 시 기업명 익명화와 재식별 위험 검토가 추가로 필요하다.

## Validation Snapshot
- SQLite integrity check: `ok`
- 이메일/전화/주민번호 패턴 잔존 검증은 `deidentification_report.md` 기준 0건이다.

| table | rows | columns | primary use |
|---|---:|---:|---|
| deal | 7,175 | 182 | 영업 딜/계약 단위 데이터. 매출, 계약일, 파이프라인 단계, 교육 포맷, 서비스 유형 분석의 중심 테이블이다. |
| lead | 1,880 | 135 | 리드 및 공개교육 신청 흐름 데이터. 공개교육/리드 파이프라인, 전환 전 상태, 예상 체결액 분석에 사용한다. |
| manifest | 7 | 5 | 수집 시점의 테이블별 메타데이터. row/column count 검증용으로 사용한다. |
| memo | 63,211 | 16 | 영업/고객 메모 연결 테이블. 개인정보 위험 때문에 본문은 마스킹되었고, 관계 키와 작성 시점만 분석 가능하다. |
| organization | 13,755 | 48 | 기업/기관 계정 데이터. 회사명, 산업, 규모, 매출 집계, 계정 세그먼트 분석의 기준 테이블이다. |
| people | 23,942 | 75 | 고객 개인/담당자 데이터. 개인명과 연락처는 제거되었고, 직무/조직/관심사 등 세그먼트 분석만 가능하다. |
| run_info | 1 | 7 | 스냅샷 실행 메타데이터. 로컬 경로와 URL 계열 값은 마스킹되었다. |
| team | 4 | 4 | 내부 팀 메타데이터. 팀 구조 확인에 사용하며, 사용자 목록은 가명화/마스킹 기준을 따른다. |
| user | 105 | 7 | 내부 사용자 메타데이터. 이름과 이메일은 가명화/마스킹되어 owner join 분석에만 사용한다. |
| webform_history | 12,765 | 8 | 웹폼 제출 이력. 제출 본문은 마스킹되었고 제출 시점과 연결 관계만 분석 가능하다. |

## Relationship Keys
- `organizationId`: 기업/기관 계정 연결 키. 비식별 DB에서는 `ORG_000001` 같은 가명 ID다.
- `peopleId`: 개인 담당자 연결 키. 비식별 DB에서는 `PERSON_000001` 같은 가명 ID다.
- `dealId`: 딜 연결 키. 비식별 DB에서는 `DEAL_000001` 같은 가명 ID다.
- `leadId`: 리드 연결 키. 비식별 DB에서는 `LEAD_000001` 같은 가명 ID다.
- `ownerId`: 내부 사용자 연결 키. 비식별 DB에서는 `USER_000001` 같은 가명 ID다.

## Deidentification Status Legend
- `preserved`: 개인정보 직접 식별자가 아니어서 분석용으로 유지됨.
- `pseudonymized`: 원문 대신 일관된 가명 값으로 치환됨.
- `redacted`: 원문이 제거되고 `[REDACTED]`, `[EMAIL]`, `[PHONE]` 등으로 대체됨.
- `masked_free_text`: 자유기술 텍스트 전체가 `[REDACTED_FREE_TEXT]`로 대체됨.
- `masked_or_pseudonymized`: 담당자/참여자 JSON 또는 개인명 계열 값이 마스킹 또는 내부 가명화됨.

## Table Columns

### deal (182 cols, 7,175 rows)

영업 딜/계약 단위 데이터. 매출, 계약일, 파이프라인 단계, 교육 포맷, 서비스 유형 분석의 중심 테이블이다.

| column | type | deidentification status | analysis note |
|---|---|---|---|
| id | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| peopleId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| organizationId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| (온라인)입과 주기 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| (온라인)최초 입과 여부 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 1차 f-up(교육 제안)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 1차 f-up(교육 제안)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 1차 f-up(교육 제안)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 2차 f-up(교육 제안)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 2차 f-up(교육 제안)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 2차 f-up(교육 제안)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| AE인계(Sales Development)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| AE인계(Sales Development)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| AE인계(Sales Development)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| LOST 확정일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| Net(%) | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| Proposal 송부(교육 제안)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| Proposal 송부(교육 제안)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| Proposal 송부(교육 제안)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| Proposal 준비(교육 제안)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| Proposal 준비(교육 제안)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| Proposal 준비(교육 제안)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| RecordId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| SDR (AE 배정 후) | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| SQL 전환일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| utm_campaign | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| utm_content | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| utm_medium | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| utm_source | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| 강사 이름1 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 강사 이름2 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 강사 이름3 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 강사 이름4 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 강사 이름5 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 강사료1 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 강사료2 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 강사료3 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 강사료4 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 강사료5 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 계약 체결일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 과정포맷 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 교육 시작월(예상) | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 교육 종료(Ongoing)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 교육 종료(Ongoing)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 교육 종료(Ongoing)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 교육 종료(교육 운영)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 교육 종료(교육 운영)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 교육 종료(교육 운영)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 교육 주제 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 교육 중(Ongoing)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 교육 중(Ongoing)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 교육 중(Ongoing)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 교육 중(교육 운영)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 교육 중(교육 운영)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 교육 중(교육 운영)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 교육 회고(교육 운영)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 교육 회고(교육 운영)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 교육 회고(교육 운영)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 구독 시작 유형 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 구독 시작일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 구독 종료 유형 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 구독 종료일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 금액 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 기업 니즈 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 기획시트 링크 | TEXT | redacted | 직접 식별자 또는 민감 경로라 `[REDACTED]`, `[EMAIL]`, `[PHONE]` 등으로 제거됨 |
| 누적 시퀀스 등록수 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 다음 TODO 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 다음 연락일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 담당 파트 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 담당자 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 등록된 시퀀스 목록 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 딜 전환 유형 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 리드 목록 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 마감일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 매출 집계 예정(교육 제안)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 매출 집계 예정(교육 제안)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 매출 집계 예정(교육 제안)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 메인 견적 상품 리스트 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 문의 주제 (최초) | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 문의 주제 (후속) | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 미완료 TODO | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 미팅 완료(Sales Development)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 미팅 완료(Sales Development)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 미팅 완료(Sales Development)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 미팅(교육 제안)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 미팅(교육 제안)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 미팅(교육 제안)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 방문 경로 | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| 보완 Proposal(교육 제안)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 보완 Proposal(교육 제안)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 보완 Proposal(교육 제안)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 상담 문의 내용 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 상태 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 생성 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 서비스 유형 (최초) | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 서비스 유형 (후속) | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 성사 가능성 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 성사까지 걸린 시간 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 소스 | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| 수강시작일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 수강종료일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 수료 조건 (온라인) | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 수정 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 수주 예정일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 수주 예정일(지연) | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 실제 수주액 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 실패 사유 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 실패 상세 사유 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 실패까지 걸린 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 업로드 제안서명 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 영업 기회(Sales Development)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 영업 기회(Sales Development)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 영업 기회(Sales Development)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 영업 제안(Sales Development)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 영업 제안(Sales Development)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 영업 제안(Sales Development)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 예상 교육 인원 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 예상 교육 일정 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 예상 입금일자 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 예상 체결액 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 온라인 구독 도입 시점 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 온라인 구독 도입 희망 기간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 온라인 구독 예상 인원 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 온라인 구독 입과자 명단 | TEXT | redacted | 직접 식별자 또는 민감 경로라 `[REDACTED]`, `[EMAIL]`, `[PHONE]` 등으로 제거됨 |
| 온라인 구독 플랜 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 온보딩(Ongoing)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 온보딩(Ongoing)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 온보딩(Ongoing)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 완료 TODO | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 운영 담당자 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 운영 담당자 (사용X) | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 운영 세팅 중 (AE)(교육 운영)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 운영 세팅 중 (AE)(교육 운영)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 운영 세팅 중 (AE)(교육 운영)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 운영 세팅 중 (CSM)(교육 운영)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 운영 세팅 중 (CSM)(교육 운영)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 운영 세팅 중 (CSM)(교육 운영)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 운영 요청(Ongoing)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 운영 요청(Ongoing)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 운영 요청(Ongoing)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 월 구독 금액 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 이름 | TEXT | preserved | 딜명은 매출/영업 분석 식별성을 위해 유지하되 패턴 기반 연락처 제거가 적용됨 |
| 이탈 사유 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 인바운드 유입(교육 제안)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 인바운드 유입(교육 제안)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 인바운드 유입(교육 제안)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 입과자 (온라인) | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 입찰/PT 여부 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 자동 응대 메일 발송(Dropped Deals)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 자동 응대 메일 발송(Dropped Deals)에서 보낸 누적 시간 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 자동 응대 메일 발송(Dropped Deals)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 전체 TODO | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 제안서 마감일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 제안서 발송일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 제안서 작성 여부 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 종료까지 걸린 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 종료된 파이프라인 단계 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 참여자 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 최근 노트 작성일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 노트 작성자 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 최근 등록한 시퀀스 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 최근 시퀀스 등록일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 연락일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 웹폼 제출 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 작성된 노트 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 최근 제출된 웹폼 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 최근 파이프라인 단계 수정 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 파이프라인 수정 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최종 f-up(교육 제안)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최종 f-up(교육 제안)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 최종 f-up(교육 제안)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 카테고리 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 코스 ID | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 팀 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 파이프라인 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 파이프라인 단계 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 팔로워 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 현재 LMS 사용 여부 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 현재 진행중인 시퀀스 여부 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 후속 FUP 필요(Sales Development)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 후속 FUP 필요(Sales Development)에서 보낸 누적 시간 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 후속 FUP 필요(Sales Development)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |

### lead (135 cols, 1,880 rows)

리드 및 공개교육 신청 흐름 데이터. 공개교육/리드 파이프라인, 전환 전 상태, 예상 체결액 분석에 사용한다.

| column | type | deidentification status | analysis note |
|---|---|---|---|
| id | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| peopleId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| organizationId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| (온라인)입과 주기 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| (온라인)최초 입과 여부 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 1차 안내 완료(결제완료)(공개 교육 파이프라인)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 1차 안내 완료(결제완료)(공개 교육 파이프라인)에서 보낸 누적 시간 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 1차 안내 완료(결제완료)(공개 교육 파이프라인)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 2차 안내 완료(공개 교육 파이프라인)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 2차 안내 완료(공개 교육 파이프라인)에서 보낸 누적 시간 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 2차 안내 완료(공개 교육 파이프라인)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| LOST 확정일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| Net(%) | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| RecordId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| SDR (AE 배정 후) | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| SQL 전환일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 강사 이름1 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 강사 이름2 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 강사 이름3 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 강사료1 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 강사료2 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 강사료3 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 계약 체결일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 공개 교육 결제 방식 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 공개 교육 과정 이름 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 공개 교육 단체 인원 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 공개 교육 상품유형 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 공개 교육 수강일 - AI 문서 작성 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 공개 교육 수강일 - B2B 영업 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 공개 교육 수강일 - MD 상품기획 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 공개 교육 수강일 - R&D 기획 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 공개 교육 수강일 - 비즈니스 기획 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 공개 교육 수강일 - 엑셀 데이터 분석 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 공개 교육 수강일 - 엑셀 업무 자동화 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 공개 교육 수강일 - 인바운드 세일즈 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 공개 교육 수강일 - 클로드코드 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 공개 교육 환불 여부 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 과정포맷 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 교육 시작월(예상) | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 금액 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 누적 시퀀스 등록수 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 다음 TODO 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 다음 연락일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 단체신청 응대 완료(공개 교육 파이프라인)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 단체신청 응대 완료(공개 교육 파이프라인)에서 보낸 누적 시간 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 단체신청 응대 완료(공개 교육 파이프라인)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 담당 파트 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 담당자 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 등록된 시퀀스 목록 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 딜 목록 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 딜 전환 유형 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 리드 그룹 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 메인 견적 상품 리스트 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 문의 주제 (최초) | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 문의 주제 (후속) | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 미완료 TODO | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 방문 경로 | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| 보류 사유 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 보류 상세 사유 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 상태 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 새 리드(리드 파이프라인)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 새 리드(리드 파이프라인)에서 보낸 누적 시간 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 새 리드(리드 파이프라인)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 생성 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 서비스 유형 (최초) | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 서비스 유형 (후속) | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 성사 가능성 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 소스 | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| 수강 당일 안내(공개 교육 파이프라인)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 수강 당일 안내(공개 교육 파이프라인)에서 보낸 누적 시간 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 수강 당일 안내(공개 교육 파이프라인)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 수강 완료(공개 교육 파이프라인)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 수강 완료(공개 교육 파이프라인)에서 보낸 누적 시간 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 수강 완료(공개 교육 파이프라인)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 수강시작일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 수강종료일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 수료 조건 (온라인) | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 수정 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 수주 예정일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 수주 예정일(지연) | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 신청서 제출 완료(공개 교육 파이프라인)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 신청서 제출 완료(공개 교육 파이프라인)에서 보낸 누적 시간 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 신청서 제출 완료(공개 교육 파이프라인)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 실제 수주액 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 업로드 제안서명 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 연락 시도 중(리드 파이프라인)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 연락 시도 중(리드 파이프라인)에서 보낸 누적 시간 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 연락 시도 중(리드 파이프라인)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 연락 완료(리드 파이프라인)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 연락 완료(리드 파이프라인)에서 보낸 누적 시간 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 연락 완료(리드 파이프라인)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 영업 대상 보류(리드 파이프라인)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 영업 대상 보류(리드 파이프라인)에서 보낸 누적 시간 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 영업 대상 보류(리드 파이프라인)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 영업 대상 확정(리드 파이프라인)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 영업 대상 확정(리드 파이프라인)에서 보낸 누적 시간 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 영업 대상 확정(리드 파이프라인)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 예상 교육 인원 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 예상 교육 일정 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 예상 입금일자 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 예상 체결액 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 완료 TODO | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 운영 담당자 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 운영 담당자 (사용X) | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 유형 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 이름 | TEXT | pseudonymized | 개인명이라 PERSON/LEAD_PERSON 계열 가명으로 치환됨 |
| 이탈 사유 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 입과자 (온라인) | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 입찰/PT 여부 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 전체 TODO | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 제안서 발송일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 제안서 작성 여부 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 참여자 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 총 매출 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 최근 노트 작성일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 노트 작성자 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 최근 등록한 시퀀스 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 최근 딜의 파이프라인 단계 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 최근 시퀀스 등록일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 연락일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 웹폼 제출 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 작성된 노트 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 최근 제출된 웹폼 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 최근 파이프라인 단계 수정 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 파이프라인 수정 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 카테고리 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 코스 ID | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 팀 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 파이프라인 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 파이프라인 단계 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 팔로워 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 현재 진행중인 시퀀스 여부 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 환불(공개 교육 파이프라인)로 진입한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 환불(공개 교육 파이프라인)에서 보낸 누적 시간 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 환불(공개 교육 파이프라인)에서 퇴장한 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |

### manifest (5 cols, 7 rows)

수집 시점의 테이블별 메타데이터. row/column count 검증용으로 사용한다.

| column | type | deidentification status | analysis note |
|---|---|---|---|
| table | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| endpoint | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| row_count | INTEGER | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| column_count | INTEGER | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| errors | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |

### memo (16 cols, 63,211 rows)

영업/고객 메모 연결 테이블. 개인정보 위험 때문에 본문은 마스킹되었고, 관계 키와 작성 시점만 분석 가능하다.

| column | type | deidentification status | analysis note |
|---|---|---|---|
| id | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| cursorId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| htmlBody | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| text | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| dealId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| leadId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| peopleId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| organizationId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| productId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| quoteId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| todoId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| parentId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| ownerId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| updatedAt | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| createdAt | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 유형 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |

### organization (48 cols, 13,755 rows)

기업/기관 계정 데이터. 회사명, 산업, 규모, 매출 집계, 계정 세그먼트 분석의 기준 테이블이다.

| column | type | deidentification status | analysis note |
|---|---|---|---|
| id | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| B2B 유관 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| LMS 교체일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| Label | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| RecordId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| 경쟁 거래 업체 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 공개교육 수강 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 관리 상태 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 기업 규모 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 기업 순위 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 기업집단명 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 다음 TODO 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 담당자 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 딜 개수 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 리드 개수 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 미완료 TODO | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 사업자등록번호 | TEXT | redacted | 직접 식별자 또는 민감 경로라 `[REDACTED]`, `[EMAIL]`, `[PHONE]` 등으로 제거됨 |
| 생성 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 성사된 딜 개수 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 소스 | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| 수정 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 실패된 딜 개수 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 업종 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 업종 구분(대) | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 업종 구분(중) | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 업종 세부 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 연결된 고객 수 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 완료 TODO | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 웹 주소 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 이름 | TEXT | preserved | 기업/기관명은 계정 분석을 위해 유지됨 |
| 이메일 | TEXT | redacted | 직접 식별자 또는 민감 경로라 `[REDACTED]`, `[EMAIL]`, `[PHONE]` 등으로 제거됨 |
| 전체 TODO | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 전화 | TEXT | redacted | 직접 식별자 또는 민감 경로라 `[REDACTED]`, `[EMAIL]`, `[PHONE]` 등으로 제거됨 |
| 제출된 웹폼 목록 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 종료된 딜 수 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 주소 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 직원수 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 진행중 딜 개수 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 총 매출 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 최근 노트 작성일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 노트 작성자 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 최근 딜 성사 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 성사된 딜 금액 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 최근 웹폼 제출 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 작성된 노트 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 최근 제출된 웹폼 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 팀 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 프로필 사진 | TEXT | redacted | 직접 식별자 또는 민감 경로라 `[REDACTED]`, `[EMAIL]`, `[PHONE]` 등으로 제거됨 |

### people (75 cols, 23,942 rows)

고객 개인/담당자 데이터. 개인명과 연락처는 제거되었고, 직무/조직/관심사 등 세그먼트 분석만 가능하다.

| column | type | deidentification status | analysis note |
|---|---|---|---|
| id | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| organizationId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| AI 교육 니즈 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| Label | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| RecordId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| utm_campaign | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| utm_content | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| utm_medium | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| utm_source | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| 고객 그룹 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 고객 상태 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 고객 여정 단계 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 공개형 교육 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 관리 여부 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 관심사 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 누적 시퀀스 등록수 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 뉴스레터 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 다음 TODO 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 담당 교육 영역 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 담당 업무 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 담당자 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 등록된 시퀀스 목록 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 딜 개수 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 리드 개수 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 리텐션 관리 여부 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 마케팅 수신 동의 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 미완료 TODO | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 비즈레터 구독(사용X) | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 생성 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 성사된 딜 개수 | TEXT | preserved | 영업 단계/전환 분석용 상태 필드로 유지됨 |
| 세미나참석 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 세일즈 유관 고객 관리 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 소속 상위 조직 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 소스 | TEXT | preserved | 유입/수집/분류 분석용 비개인 구조 필드로 유지됨 |
| 수신 거부 사유 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 수신 거부 여부 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 수정 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 숨참 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 신규 MQL | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 실패된 딜 개수 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 연락처 이슈 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 온라인TF 관리 중 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 완료 TODO | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 웨비나 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 이름 | TEXT | pseudonymized | 개인명이라 PERSON/LEAD_PERSON 계열 가명으로 치환됨 |
| 이메일 | TEXT | redacted | 직접 식별자 또는 민감 경로라 `[REDACTED]`, `[EMAIL]`, `[PHONE]` 등으로 제거됨 |
| 전체 TODO | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 전화 | TEXT | redacted | 직접 식별자 또는 민감 경로라 `[REDACTED]`, `[EMAIL]`, `[PHONE]` 등으로 제거됨 |
| 제출된 웹폼 목록 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 직급(명함/메일서명) | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 직급/직책 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 진행중 딜 개수 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 참여자 (딜) | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 참여자 (리드) | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 총 매출 | TEXT | preserved | 매출/금액 분석용 구조 필드로 유지됨 |
| 최근 고객 활동일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 노트 작성일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 노트 작성자 | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |
| 최근 등록한 시퀀스 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| 최근 시퀀스 등록일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 연락일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 웹폼 제출 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 유선 연락일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 이메일 받은 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 이메일 보낸 날짜 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 이메일 연락일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 이메일 오픈일 | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| 최근 작성된 노트 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 최근 제출된 웹폼 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 콘텐츠/행사 신청 배경 | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| 팀 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 팀(명함/메일서명) | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 포지션 | TEXT | preserved | 세그먼트/상품/조직 분석용 구조 필드로 유지됨 |
| 프로필 사진 | TEXT | redacted | 직접 식별자 또는 민감 경로라 `[REDACTED]`, `[EMAIL]`, `[PHONE]` 등으로 제거됨 |
| 현재 진행중인 시퀀스 여부 | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |

### run_info (7 cols, 1 rows)

스냅샷 실행 메타데이터. 로컬 경로와 URL 계열 값은 마스킹되었다.

| column | type | deidentification status | analysis note |
|---|---|---|---|
| run_tag | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| captured_at_utc | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| base_url | TEXT | redacted | 직접 식별자 또는 민감 경로라 `[REDACTED]`, `[EMAIL]`, `[PHONE]` 등으로 제거됨 |
| endpoints | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| note | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| checkpoint_path | TEXT | redacted | 직접 식별자 또는 민감 경로라 `[REDACTED]`, `[EMAIL]`, `[PHONE]` 등으로 제거됨 |
| final_db_path | TEXT | redacted | 직접 식별자 또는 민감 경로라 `[REDACTED]`, `[EMAIL]`, `[PHONE]` 등으로 제거됨 |

### team (4 cols, 4 rows)

내부 팀 메타데이터. 팀 구조 확인에 사용하며, 사용자 목록은 가명화/마스킹 기준을 따른다.

| column | type | deidentification status | analysis note |
|---|---|---|---|
| id | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| name | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| description | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| teammateList | TEXT | masked_or_pseudonymized | 개인명/담당자/참여자 계열 값이라 마스킹 또는 JSON 내부 가명화 처리됨 |

### user (7 cols, 105 rows)

내부 사용자 메타데이터. 이름과 이메일은 가명화/마스킹되어 owner join 분석에만 사용한다.

| column | type | deidentification status | analysis note |
|---|---|---|---|
| id | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| name | TEXT | pseudonymized | 내부 사용자명이라 USER 계열 가명으로 치환됨 |
| status | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| email | TEXT | redacted | 직접 식별자 또는 민감 경로라 `[REDACTED]`, `[EMAIL]`, `[PHONE]` 등으로 제거됨 |
| role | TEXT | preserved | 직접 식별자에 해당하지 않아 분석용으로 유지됨 |
| createdAt | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| updatedAt | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |

### webform_history (8 cols, 12,765 rows)

웹폼 제출 이력. 제출 본문은 마스킹되었고 제출 시점과 연결 관계만 분석 가능하다.

| column | type | deidentification status | analysis note |
|---|---|---|---|
| id | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| peopleId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| organizationId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| dealId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| leadId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |
| contents | TEXT | masked_free_text | 자유기술 텍스트라 원문 대신 `[REDACTED_FREE_TEXT]`로 마스킹됨 |
| createdAt | TEXT | preserved | 시점/기간 분석용 날짜 필드로 유지됨 |
| webFormId | TEXT | pseudonymized | 외부 시스템 ID/관계 키를 일관된 가명 ID로 치환함 |

