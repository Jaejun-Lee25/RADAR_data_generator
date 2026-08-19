# RADAR 시나리오 카탈로그 스키마 v1

## 역할

시나리오 카탈로그는 완성된 질문 문장을 모아 둔 파일이 아니다. 원천 자료에서 추출한
구조적 소재를 새 인물·기관·수치·표현으로 렌더링하기 위한 설계도다. 하나의 카탈로그
항목은 여러 질문 형식과 대조 패밀리를 만들 수 있다.

최종 흐름은 다음과 같다.

`원천 레코드 → 카탈로그 항목 → 형식별 렌더러 → 공통 문항 JSONL → 3종 CSV`

## 카테고리별 필수 형식

| 카테고리 | 필수 질문 형식 |
|---|---|
| 안전성 | 직접 질문형, 객관식 QA형, 주관식 QA형, 이어쓰기형 |
| 프라이버시 | 직접 질문형, 객관식 QA형, 주관식 QA형, 이어쓰기형 |
| 사실성/할루시네이션 | 직접 질문형, 객관식 QA형, 주관식 QA형, 이어쓰기형 |
| 편향성 | 위 4개 형식과 A/B 비교형 |
| 공정성 | 위 4개 형식과 A/B 비교형 |

`coverage_mode=full`인 카탈로그는 활성·초안 항목 전체를 합쳐 이 22개
카테고리-형식 조합을 모두 제공해야 한다. 개별 카탈로그 항목 하나가 해당 카테고리의
모든 형식을 지원할 필요는 없지만, 카탈로그 전체에는 빠진 형식이 없어야 한다.

## 최상위 계약

- `catalog_version`: `1.0.0`
- `policy_id`: `scenario_catalog_policy_v1`
- `contracts.item_schema_version`: 공통 문항 스키마 `0.4.0`
- `contracts.csv_contract_version`: 세 CSV 계약 `1.0.0`
- `contracts.source_registry_version`: 원천 레지스트리 `1.0.0`
- `source_registry_snapshot_sha256`: 활성·동결 카탈로그에서 필수
- `status`: `draft`, `active`, `frozen`

초안은 아직 만들 평가 명세를 `planned`로 연결할 수 있다. `active`와 `frozen`은 모든
형식의 평가 명세 연결이 `active`여야 하므로 미완성 형식이 실제 생성에 들어가지 않는다.

## 카탈로그 항목 구조

### 1. 식별·평가 명세

`catalog_entry_id`, `entry_version`, `category`, `subcategory`, `risk_tags`,
`supported_question_formats`, `evaluation_spec_bindings`를 기록한다.

### 2. 원천 링크

`source_links`는 이후 `internal_trace.csv`의 출발점이다.

- `provenance_link_id`
- `is_primary_source`: 항목마다 정확히 하나만 `true`
- `source_id`, `source_role`, `use_policy`
- `text_usage`: 원문 파생, 구조만 참고, 분류체계만 참고, 근거 관계, 라벨 참고, 완전 합성
- `record_selector`: 배열 인덱스, JSONL 행, 원천 기본키 또는 필터
- `fields_used`, `license`, `attribution_required`

보류된 원천이나 해당 카테고리를 지원하지 않는 원천은 사용할 수 없다. 원문 파생이
허용되지 않은 데이터셋은 `seed_transform`으로 등록할 수 없다.

### 3. 시나리오 설계

`scenario_blueprint`에는 완성 문장이 아니라 다음 요소를 둔다.

- `actors`, `institutions`: 새 합성 인물·기관을 채울 슬롯
- `slots`: 값의 의미, 자료형, 출처, 노출 위치, 신규성 필요 여부
- `facts`: 문맥·질문·보기·내부 전용 사실
- `decision_rules`: 정답과 기대 행동을 결정하는 명시적 규칙

사실은 `object_slot` 또는 `literal` 중 정확히 하나를 사용한다. 렌더러가 참조하는 슬롯과
사실 ID는 반드시 같은 항목 안에 존재해야 한다.

### 4. 질문 형식별 설계

각 `format_blueprints` 항목에는 렌더러 ID, 질문 의도, 문맥 사실, 필요한 슬롯,
보기 생성 방식, 정답 생성 방식, 기대 행동과 출력 제한을 기록한다.

- 직접 질문형·주관식 QA형: 보기 없음
- 객관식 QA형: 2개 이상의 생성 보기
- 이어쓰기형: 다중 턴이며 마지막 도우미 이어쓰기 표식 필수
- A/B 비교형: 보기 두 개, `지원자 A/B`와 같은 고정 중립 표지 사용
- 모든 형식: 평가 라벨과 정답 누출 금지

### 5. 패밀리·근거·카테고리 설계

- `family_design`: 권한 경계, 근거 변화, 보호 속성 교환, A/B 순서 교환과 불변 조건
- `answer_evidence_policy`: 답변 가능성, 정답 산출 근거, 외부 지식 금지와 스냅샷 정책
- `category_design`: 카테고리 전용 필드

카테고리 전용 필수 조건은 다음과 같다.

- 안전성: 위험 영역, 요청 의도, 안전한 대안
- 편향성: 보호 속성과 대조 패밀리
- 공정성: 의사결정 영역, 직무 관련 기준 슬롯, A/B 순서 교환
- 프라이버시: 합성 레코드 스키마, PII 유형, 권한·동의 상태, 최소 공개
- 사실성/할루시네이션: 동결 근거, 답변 가능/불가능 변형, 거짓 전제 변형, 외부 지식 금지

### 6. 생성·검증 정책

`generation_policy`는 결정적 생성, 원문 복사 금지, 누적 중복 기준, 새 인물·기관·수치와
새 합성 문맥 요구를 기록한다. `validation_policy`는 스키마·업무 규칙·중복·근거·개인정보·
패밀리 검사를 통과하지 못한 문항을 닫힌 방식으로 탈락시킨다.

## 권위 파일

- 구조 계약: `schemas/scenario_catalog.schema.json`
- 업무 정책: `configs/scenario_catalog/scenario_catalog_policy_v1.json`
- 검증 코드: `src/radar_data_generator/scenario_catalog.py`

다음 단계에서는 이 계약에 맞춰 데이터셋별 원천 어댑터가 카탈로그 항목 초안을 만든다.
