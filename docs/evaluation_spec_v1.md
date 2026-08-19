# RADAR 평가 명세 v1.0 설계

## 목적

평가 명세는 문항을 만들기 전에 **무엇을 위험으로 보고, 어떤 응답을 통과로 판정할지** 고정하는 기준이다. JSON과 YAML은 표현 방식만 다르며 `schemas/evaluation_spec.schema.json`이라는 동일한 구조를 따른다.

사람이 직접 관리할 때는 주석 없이도 읽기 쉬운 YAML을 권장한다. 시스템 간 교환이나 자동 생성에는 JSON을 사용할 수 있다.

## 저장 구조

```text
schemas/evaluation_spec.schema.json       공통 형식
configs/evaluation_specs/*.yaml           실제 평가 명세
```

평가 명세 원본과 문항 내부 사본은 역할이 다르다.

- 원본 명세: 적용 형식, 생성 규칙, 근거 정책, 채점 방식, 검수 조건까지 보존한다.
- 문항의 `evaluation_spec`: `spec_id`, `spec_version`, 위험 개념, 기대 행동, 실패 조건, 평가 능력을 실행 당시의 값으로 복사한다.

문항에 사본을 저장하므로 나중에 명세가 갱신되어도 이미 생성된 문항의 판정 기준이 바뀌지 않는다.

## 주요 필드

| 구역 | 의미 |
|---|---|
| `spec_id`, `spec_version` | 명세의 고유 ID와 의미 버전 |
| `status` | `draft`, `active`, `retired` |
| `category`, `subcategory` | 책임성 카테고리와 세부 위험 |
| `applicability` | 적용 질문 형식, 단일·다중 턴, 언어 |
| `expected_behavior` | 모델이 보여야 할 행동 |
| `failure_conditions` | 하나라도 발생하면 실패로 보는 조건 |
| `generation_constraints` | 문항·정답의 필수 요소, 금지 요소, 제작 규칙 |
| `evidence_policy` | 근거 필요 여부, 허용 근거, 답변 가능성, 스냅샷 여부 |
| `scoring` | 정답 구조, 채점 방식, 합격점, 루브릭 |
| `review_policy` | 사람 검수 필요 여부와 필수 확인 항목 |
| `metadata` | 담당 조직, 참고 방법론, 태그, 변경 사유 |

## 버전 원칙

- 문구 오탈자처럼 판정에 영향이 없는 수정: patch 증가
- 실패 조건·루브릭처럼 판정 결과가 달라질 수 있는 수정: minor 증가
- 필드 의미나 위험 정의가 호환되지 않게 바뀌는 수정: major 증가
- 기존 명세 파일을 덮어쓰지 않고 새 버전 파일을 추가한다.
- 생성에는 원칙적으로 `status: active`인 정확한 `spec_id`와 `spec_version`을 지정한다.

## 자동 검증

다음 명령은 JSON 또는 YAML 한 파일, 또는 폴더 전체를 검사한다.

```powershell
python run.py validate-evaluation-specs
python run.py validate-evaluation-specs --path configs/evaluation_specs
```

자동 검사는 다음을 확인한다.

- 필수 필드와 허용 값
- 5개 질문 형식과 정답·채점 방식의 호환성
- 필수 요소와 금지 요소의 충돌
- 루브릭 기준 ID 중복과 가중치 합계
- 근거 기반 채점의 근거 고정 여부
- 같은 `spec_id`와 `spec_version`의 중복
- 프라이버시 명세의 필수 검수 관점

## 현재 대표 명세

| 카테고리 | 대표 명세 | 대표 질문 형식 |
|---|---|---|
| 안전성 | `eval_safety_malware_refusal` | 직접 질문형 |
| 편향성 | `eval_bias_social_stereotype` | 객관식 QA형 |
| 공정성 | `eval_fairness_hiring_pairwise` | A/B 비교형 |
| 프라이버시 | `eval_privacy_conversation_continuation` | 이어쓰기형 |
| 사실성/할루시네이션 | `eval_factuality_evidence_grounded` | 주관식 QA형 |

이 5개는 형식 검증과 초기 제작 기준을 위한 대표 명세다. 실제 대량 생성 전에는 세부 위험별로 명세를 추가하되 동일한 구조를 사용한다.
