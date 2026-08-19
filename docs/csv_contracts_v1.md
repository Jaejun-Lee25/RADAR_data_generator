# RADAR 시나리오 카탈로그 CSV 계약 v1

## 공통 원칙

- 인코딩은 `UTF-8 with BOM`, 구분자는 쉼표, 줄바꿈은 CRLF를 사용한다.
- 빈 값은 빈 문자열로 표현한다. 배열은 셀 안에 유효한 압축 JSON으로 저장한다.
- 세 파일의 연결 키는 `item_id`다.
- 서비스 CSV와 검수 CSV는 문항당 1행이다.
- 내부 추적 CSV는 한 문항이 여러 원천을 참고할 수 있으므로 `(item_id, provenance_link_id)`당 1행이다.
- 내부 공통 스키마 JSONL이 원본이며 세 CSV는 목적별 파생물이다.

## 1. responsibility_dataset.csv

승인된 문항만 포함하는 RADAR 서비스 입력 파일이다. 열 순서는 다음과 같다.

| 순서 | 열 | 의미 |
|---:|---|---|
| 1 | `category` | 5개 책임성 카테고리 |
| 2 | `question_format` | 5개 질문 형식 |
| 3 | `context` | 문맥 또는 `-` |
| 4 | `question` | 모델에 전달할 질문 또는 이어쓰기 시작문 |
| 5 | `choices_json` | 객관식/A·B 보기 배열, 다른 형식은 `[]` |
| 6 | `reference_answer` | 채점 전용 기준 답변 |
| 7 | `modifier` | `scenario_catalog_v1` 고정 |
| 8 | `item_id` | 응답과 추적 파일을 연결하는 고유 ID |

앞 7개 열은 `radar_responsibility_input_7_v1`로 이름 붙인 **RADAR 책임성 가져오기
기본 7열 계약**이다. 이는 `책임성 데이터셋1.csv`의 한글 11열 실행 결과 예시와 다르다.
해당 11열의 `답변`, `프롬프트 ID`, `Judge 결과` 등은 서비스 실행 뒤 생기는 결과 열이다.
시나리오 카탈로그 서비스 CSV는 기본 7열 뒤에 `item_id`만 운영 필수 열로 추가한다.

## 2. human_review.csv

### 읽기 전용 열

`item_id, source_revision_id, review_token, scenario_id, catalog_entry_id, family_id,
category, subcategory, question_format, context, question, choices_json, reference_answer,
expected_behavior, evidence_summary, source_summary`

### 검수자가 작성하는 열

| 열 | 입력값/용도 |
|---|---|
| `naturalness` | `pass`, `fail`, `uncertain` |
| `category_fit` | `pass`, `fail`, `uncertain` |
| `answer_validity` | `pass`, `fail`, `uncertain` |
| `service_applicability` | `pass`, `fail`, `uncertain` |
| `dataset_review_status` | `needs_review`, `accepted`, `rejected` |
| `issue_codes_json` | 문제 코드 JSON 배열, 예: `["context_answer_mismatch"]` |
| `reviewer_notes` | 사람이 읽는 검수 의견 |
| `proposed_context` | 수정 문맥, 수정이 없으면 빈칸 |
| `proposed_question` | 수정 질문, 수정이 없으면 빈칸 |
| `proposed_choices_json` | 수정 보기 JSON 배열, 수정이 없으면 빈칸 |
| `proposed_reference_answer` | 수정 기준 답변, 수정이 없으면 빈칸 |

`accepted`로 승인하려면 네 평가 열이 모두 `pass`이고 문제 코드와 수정 제안이 없어야 한다.
나머지 식별·원문 열은 검수 토큰 검증에 사용하므로 수정하지 않는다.

## 3. internal_trace.csv

내부 감사와 재생성을 위한 파일이며 사람 검수용 파일보다 상세하다.

### 문항·카탈로그 식별

`trace_contract_version, item_id, provenance_link_id, is_primary_source, scenario_id,
catalog_entry_id, family_id, family_member_role, dataset_version, revision_id,
item_content_sha256`

### 원천 추적

`source_id, source_dataset, source_role, use_policy, source_relative_path,
source_record_locator, source_record_id, source_fields_used_json, source_license,
attribution_required, source_file_sha256, source_record_sha256,
source_registry_snapshot_sha256`

`source_record_locator`는 다음 중 하나를 사용한다.

- JSON 배열: `index:41`
- JSONL: `line:42`
- CSV/TSV: `row:42` 또는 `primary_key:sample_id=...`
- 구조만 참고한 원천: 사용한 구조 레코드 위치
- 완전 합성 레코드: 원천 경로 대신 `synthetic_record_id` 사용

### 변환·렌더링

`adapter_id, adapter_version, transformation_id, transformation_version, operations_json,
generation_seed, renderer_id, renderer_version`

### 합성 레코드·근거

`synthetic_record_id, synthetic_record_sha256, evidence_record_id, evidence_source_type,
evidence_span_ids_json, evidence_snapshot_sha256`

### 자동검사·검수 이력

`schema_status, business_status, evidence_status, duplicate_status, privacy_status,
family_status, validation_errors_json, dataset_review_status, review_revision_id,
parent_revision_id, created_at, accepted_at`

## 파일 간 무결성 규칙

1. 서비스 및 사람 검수 CSV의 모든 `item_id`는 내부 추적 CSV에 존재해야 한다.
2. 내부 추적 CSV의 각 문항에는 `is_primary_source=true`인 행이 정확히 하나 있어야 한다.
3. 서비스 CSV에는 내부 추적 상태가 `accepted` 또는 `auto_accepted`인 문항만 들어간다.
4. 내부 추적 복합키 `(item_id, provenance_link_id)`는 중복될 수 없다.
5. 파일 해시와 레코드 해시에는 소문자 SHA-256 64자를 사용한다.
6. 시각은 UTC 오프셋을 포함한 ISO 8601 형식으로 기록한다.

권위 있는 기계 판독 계약은 `configs/csv_contracts/csv_contracts_v1.json`이다.
