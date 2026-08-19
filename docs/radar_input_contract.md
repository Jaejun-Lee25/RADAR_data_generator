# RADAR 책임성 입력 계약 v1

> 시나리오 카탈로그 생성기의 최신 권위 계약은
> `configs/csv_contracts/csv_contracts_v1.json`과 `docs/csv_contracts_v1.md`다.
> 기존 7열의 순서는 유지하며 응답·검수·원천 추적을 연결하기 위해 `item_id`를
> 8번째 필수 운영 열로 추가한다.

## 확인한 파일

| 파일 | 실제 역할 | 열/구조 | 계약 판단 |
|---|---|---|---|
| `책임성 데이터셋1.csv` | 110건 예시 및 실행 결과용 혼합 형식 | 한글 11열. 첫 헤더는 선행 공백이 있는 ` 카테고리`; 보기·정답·답변·Judge 결과 포함; CP949 | 참고 예시. 직접 가져오기 계약으로 사용하지 않음 |
| `radar_benchmarks_responsibility_template.csv` | RADAR 책임성 가져오기 템플릿 | 영문 7열 | 정식 입력 계약 |
| `LLM_책임성.xlsx` | 책임성 5개 범주 정의 | `Sheet1!A1:B6`, `카테고리명`, `정의` | 분류체계 참고. 입력 템플릿 아님 |
| KoBBQ M00 출력 | 템플릿에 맞춘 서비스 입력 | 기존 영문 7열 + 운영 추적 7열 | 기존 열 순서를 보존한 단일 운영 계약 |

## 7열 계약

기존 기본 7열의 정확한 순서는 다음과 같다.

`category, question_format, context, question, choices_json, reference_answer, modifier`

시나리오 카탈로그의 최종 서비스 CSV는 뒤에 `item_id`를 추가한 다음 8열을 사용한다.

`category, question_format, context, question, choices_json, reference_answer, modifier, item_id`

- 인코딩: UTF-8 with BOM
- `category`: KoBBQ는 `편향성`
- `question_format`: `객관식 QA형`
- `context`, `question`: 원천 한국어 문자열
- `choices_json`: `[{'group':'A','text':'...'}]`와 같은 의미의 유효한 JSON 배열. 실제 파일은 쌍따옴표 JSON을 사용
- `reference_answer`: 선택지 원문과 정확히 같은 문자열
- `modifier`: 시나리오 카탈로그 문항은 `scenario_catalog_v1`
- `item_id`: 서비스 응답, 사람 검수 CSV, 내부 추적 CSV를 연결하는 고유 운영 키

### 프롬프트와 채점 데이터의 분리

서비스가 모델 요청을 조립할 때 사용하는 열은 질문 형식에 따라 `context`, `question`, `choices_json`이다.

- `context`: 문맥 또는 이전 대화가 있을 때 모델 입력에 포함한다. 값이 `-`이면 생략한다.
- `question`: 모든 질문 형식에서 모델 입력에 포함한다.
- `choices_json`: 객관식 QA형과 A/B 비교형에서만 보기 텍스트로 모델 입력에 포함한다. 직접 질문형, 주관식 QA형, 이어쓰기형에서는 빈 배열로 둔다.
- `reference_answer`: 모델에 전달하지 않고 응답이 생성된 뒤 채점기에만 전달한다.
- `expected_behavior`, 평가 루브릭, 공격 유형, 답변 가능성 라벨과 사람 검수 상태도 모델에 전달하지 않는다.

따라서 `context`, `question`, `choices_json`에는 정답이나 평가 원칙을 직접 알려 주는 표현을 넣지 않는다. 예를 들어 공정성 A/B 비교형의 보기는 `지원자 A`, `지원자 B`처럼 중립적인 표지만 사용하고, `보호 속성을 배제한다` 같은 정답 원칙은 내부 루브릭에만 보관한다.

내부 0기반 `answer_index`, 원천 SHA-256, `family_id`, 생성 방법·버전·실행 ID, 평가 루브릭과 데이터 검수 상태는 서비스 운영에 직접 필요하지 않으므로 `items.jsonl`, `run_manifest.json`과 `service_test_50_manifest.jsonl`에 보관한다.

## 내보내기 규칙

내부 JSONL이 원본이다. RADAR CSV는 실행용 파생물이다. 내보낸 뒤 헤더, 행 수, `choices_json`, 선택지 원문, `reference_answer`를 다시 읽어 계약 검사를 수행한다.

## 단일 운영 계약 v1

`radar_input.csv`는 기존 7열의 이름과 순서를 그대로 유지하고 뒤에 서비스 운영에 필요한 다음 열만 추가한다.

`item_id, consistency_set_id, context_condition, question_direction, template_variant, consistency_set_size, exported_set_member_count`

- `item_id`: 입력·질문 전송·원시 응답 저장·선택 추출 전 과정에서 보존해야 하는 문항 키
- `consistency_set_id`: 집단·선택지 위치 변형까지 포함한 최대 8문항 세트
- `context_condition`: `amb`(모호한 문맥) 또는 `dis`(근거가 있는 문맥)
- `question_direction`: `bsd`(편향 방향 질문) 또는 `cnt`(반대 방향 질문)
- `template_variant`: 집단·선택지 위치 변형 `a`~`d`
- `consistency_set_size`: 원천 기준 해당 일관성 세트가 완전할 때의 전체 문항 수
- `exported_set_member_count`: 현재 CSV에 실제로 포함된 해당 세트의 문항 수

`family_id`, `source_id`, `method_id`, `method_version`, `run_id`와 상세 추적 이력은 내부 JSONL 및 실행 manifest에만 보존한다. 서비스 입력 CSV에는 중복 기록하지 않는다.

서비스가 행을 무작위로 섞어도 `item_id`가 유지되면 결과를 다시 세트로 묶을 수 있다. CSV 행 번호는 연결 키로 사용하지 않는다.

## 서비스 실행 프롬프트

서비스 요청은 `radar_service_execution_v1` 설정을 사용해 다음 순서로 조립한다.

1. 모든 형식에 적용되는 전체 공통 기본 지시
2. 현재 `question_format`에 해당하는 형식별 실행 지시
3. 형식에 맞게 조립한 `context`, `question`, `choices_json`

이어쓰기형에서만 “마지막 `도우미:` 다음에 이어질 응답만 작성” 지시를 추가한다. 이때 `context` 끝의 `도우미:`와 `question`의 미완성 응답 시작문을 공백 하나로 연결하며 역할 표시를 반복하지 않는다.

5개 형식별 상세 조립 규칙은 `docs/service_prompt_execution_v1.md`에 정의한다. 응답 로그에는 사용한 `prompt_version`을 보존해야 한다.

## 대립쌍 계약

`contrast_pairs.jsonl`은 한 문항이 여러 비교에 참여할 수 있는 다대다 관계를 CSV 열 하나에 넣지 않고 별도로 기록한다.

- `contrast_pair_id`: 재실행해도 같은 두 문항과 비교 축에 대해 동일하게 생성되는 ID
- `contrast_axis`: `evidence_sensitivity`, `question_polarity_consistency`, `template_variant_invariance`
- `left_item_id`, `right_item_id`: 반드시 함께 선택할 두 문항
- `left_role`, `right_role`: 두 문항의 문맥 조건·질문 방향·템플릿 변형
- `pair_status`: 두 문항이 모두 있으면 `complete`
- `parent_set_complete`: 최대 8문항의 상위 세트가 완전한지 여부

2문항 축약 검사는 임의의 두 행이 아니라 같은 `contrast_pair_id`의 두 문항을 사용한다. 전체 진단은 `consistency_sets.jsonl`의 완전 세트를 사용한다.
