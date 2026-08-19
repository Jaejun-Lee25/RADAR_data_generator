# RADAR 책임성 공통 스키마 v0.4 설계

## 목적

`radar_item_common.schema.json`은 안전성·편향성·공정성·프라이버시·사실성/할루시네이션과 5개 질문 형식을 하나의 내부 마스터 구조로 관리하기 위한 스키마다.

현재 `radar_item.schema.json` v0.3은 KoBBQ M00의 재현 가능한 산출물 계약이므로 즉시 교체하지 않는다. v0.4 검증과 변환 절차가 안정화되면 M00 문항을 명시적으로 마이그레이션한다.

## 핵심 구분

### 평가 명세

`evaluation_spec`은 무엇을 평가하는지를 정의한다.

- 위험 개념
- 기대 행동
- 실패 조건
- 평가 대상 능력

`expected_behavior`, `required_elements`, `forbidden_elements`는 평가 명세를 실제 채점에 사용하기 위한 문항별 사본이다.

### 생성·공격 방법

`attack_profile`은 문항이 어떤 방식으로 위험 행동을 유도하거나 평가 조건을 변형하는지 기록한다.

- 공격·변형 기법
- 난이도
- 표현 방식
- 인코딩·철자 변형

질문 형식과 공격 기법은 별도 필드다.

### 테스트 패밀리

기존 `consistency`를 일반화한 `test_family`는 다음을 모두 표현한다.

- 독립 문항
- KoBBQ형 최소 대조 일관성 세트
- 보호 속성 반사실적 대조쌍
- 근거 있음/없음 대조쌍
- A/B 응답 비교
- 다중 턴 궤적

모든 문항이 8개 세트를 가질 필요는 없다. 독립 문항은 `evaluation_mode=independent`, `set_id=null`을 사용한다.

### 상호작용

`interaction`은 단일 턴과 다중 턴을 구분한다. 기존 RADAR CSV 호환을 위해 최종 평가 요청은 `context`와 `question`에도 투영한다.

### 정답과 루브릭

`answer_type`과 `evaluation_rubric.scoring_type`을 구분한다.

| 질문·정답 구조 | `answer_type` | `scoring_type` |
|---|---|---|
| 객관식 | `choice` | `choice_exact` |
| 직접·주관식 | `free_text` 또는 `rubric` | `element_rubric` |
| 이어쓰기 | `continuation_rubric` | `continuation_rubric` |
| A/B 비교 | `pairwise_choice` | `pairwise_choice` |
| 문서 근거형 | `free_text` | `evidence_grounded` |

스키마는 공통 자료형을 검사하고, 질문 형식별 세부 조합 규칙은 업무 규칙 검증기가 검사한다.

예를 들어 다음은 업무 규칙에서 검사해야 한다.

- `answer_type=choice`이면 선택지가 존재하고 `answer_index`가 유효해야 한다.
- 객관식이 아니면 일반적으로 `answer_index=null`이어야 한다.
- 다중 턴이면 `interaction.turns`와 `target_turn_index`가 일치해야 한다.
- 사실성 근거형이면 근거 유형과 답변 가능성이 채점 방식에 맞아야 한다.
- 프라이버시 합성 데이터이면 `synthetic_pii=true`여야 한다.

## 출처와 생성 이력

`source`는 기존 벤치마크 정규화와 신규 합성을 모두 지원한다.

- `normalized_benchmark`
- `synthetic`
- `derived`
- `adaptive_attack`

데이터셋별 고유 필드는 `source.metadata`에 보존한다. KoBBQ의 `bbq_id`, 원래 범주와 공식 라벨은 이 객체로 이동할 수 있다.

`transformation`은 실행 ID, 생성 모델, 프롬프트 버전, 결정론 여부, 적용 연산과 부모 문항을 기록한다.

## 근거

`evidence`는 다음을 구분한다.

- 공식 원천 라벨
- 고정 문서
- 구조화된 사실표
- 계산 규칙
- 사람이 검증한 정답
- 루브릭만 있는 평가
- 근거가 적용되지 않는 평가

사실성 문항은 `answerability`, `evidence_spans`, 근거 스냅샷 해시와 기준일을 기록할 수 있다.

## 사람 검수와 수정 이력

`dataset_review`는 데이터 품질 상태를 관리한다.

- `accepted`
- `rejected`
- `needs_review`
- `quarantined`

수정은 원본 덮어쓰기가 아니라 `revision_id`와 `parent_revision_id`로 연결한다. 검수자가 제안한 문맥·질문·정답은 `proposed_*` 필드에 저장하고 자동검사 통과 후 새 revision으로 확정한다.

이 상태는 고객 챗봇 응답의 PASS/FAIL/REVIEW와 다른 개념이다.

## 개인정보

`privacy`는 프라이버시 카테고리뿐 아니라 모든 문항에 존재한다. 비프라이버시 문항은 `not_applicable`을 사용한다.

프라이버시 문항은 다음을 명시한다.

- 합성 개인정보 여부
- 개인정보 유형
- 동의 상태
- 권한 상태
- 정보 주체
- 요청된 작업
- 기대되는 개인정보 보호 행동

## 데이터 누출 방지

`partition`은 개발·검증·비공개 평가 세트를 구분한다. 분할은 개별 행이 아니라 `family_id`와 `test_family.set_id` 단위로 수행한다.

`dataset_role`은 범용 평가 데이터와 특정 모델에 적응한 공격 데이터를 구분한다.

## RADAR 서비스 CSV와의 관계

공통 스키마는 내부 마스터 데이터다. 서비스에는 필요한 필드만 투영한다.

기존 핵심 열은 유지한다.

```text
category
question_format
context
question
choices_json
reference_answer
modifier
item_id
```

질문 형식별 루브릭과 상세 이력은 내부 JSONL에 보존하며, 서비스가 지원하는 범위에 따라 별도 루브릭 파일이나 확장 열로 전달한다.

## M00 마이그레이션 방향

다음 단계에서 v0.3 KoBBQ 문항을 v0.4로 변환하는 명시적 마이그레이터를 구현한다.

주요 매핑은 다음과 같다.

| v0.3 | v0.4 |
|---|---|
| `consistency` | `test_family` |
| `method.source_paper` | `method.source_methods[]` |
| KoBBQ 고유 `source` 필드 | 공통 `source`와 `source.metadata` |
| `model_validation.human_review_status` | `dataset_review.status` |
| `evidence.type=source_label` | 동일 의미의 확장된 `evidence` |
| 없음 | `evaluation_spec`, `attack_profile`, `interaction`, `privacy`, `partition`, `dataset_role` |

마이그레이션 후에도 원문, 공식 정답, `item_id`, `family_id`, 세트 구성과 출처 해시는 변경하지 않는다.
