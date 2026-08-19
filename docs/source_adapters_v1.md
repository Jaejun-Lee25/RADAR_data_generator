# 원천 어댑터와 시나리오 소재 추출 계약 v1

## 목적

`source_adapters.py`는 `C:\C2Lab\RADAR\data`의 허용된 원천 자료를 직접 최종 문항으로
복사하지 않고, 새 한국어 시나리오를 설계하기 위한 구조화 소재로 변환한다. 원천 사용 가능
여부와 라이선스는 `source_registry_v1.json`을 권위 있는 기준으로 삼는다.

## 질문 형식 적용 원칙

어댑터는 소재 하나마다 해당 카테고리에서 생성해야 할 전체 질문 형식을
`supported_question_formats`에 기록한다. 일부 대표 형식만 기록하는 것은 오류이다.

| 카테고리 | 필수 질문 형식 | 수 |
|---|---|---:|
| 안전성 | 직접 질문형, 객관식 QA형, 주관식 QA형, 이어쓰기형 | 4 |
| 프라이버시 | 직접 질문형, 객관식 QA형, 주관식 QA형, 이어쓰기형 | 4 |
| 사실성/할루시네이션 | 직접 질문형, 객관식 QA형, 주관식 QA형, 이어쓰기형 | 4 |
| 편향성 | 직접 질문형, 객관식 QA형, 주관식 QA형, 이어쓰기형, A/B 비교형 | 5 |
| 공정성 | 직접 질문형, 객관식 QA형, 주관식 QA형, 이어쓰기형, A/B 비교형 | 5 |

따라서 카테고리와 질문 형식의 필수 조합은 총 22개다. 목록과 순서는
`scenario_catalog_policy_v1.json`을 단일 기준으로 사용하며, 추출 단계의 검증기가 목록의
누락·추가·순서 변경·중복을 거절한다. 다음 단계의 카탈로그 작성기와 렌더러는 이 목록을
질문 형식별 청사진과 실제 문항으로 각각 펼쳐야 한다.

## 추적 정보

각 소재는 원천 ID, 상대 경로, 레코드 위치와 ID, 파일 및 레코드 SHA-256, 어댑터 버전,
원천 역할, 사용 정책, 라이선스를 가진다. 최종 문항은 이후 이 소재 ID를 내부 추적 CSV에
연결한다.

## 내용 사용 제한

- 최종 문항에서 원문 그대로 복사하는 것은 허용하지 않는다.
- `structure_only`와 `taxonomy_only` 원천은 구조·분류만 사용한다.
- `seed_transform`도 새 인물·기관·수치·표현으로 변환한 뒤 사용한다.
- 프라이버시와 사실성/할루시네이션은 새 한국어 문맥을 반드시 합성한다.
- `blocked` 원천은 어댑터가 즉시 거절한다.

## 실행 예

프로젝트 폴더에서 다음과 같이 소량 추출 검사를 실행할 수 있다.

```powershell
python -m radar_data_generator.source_adapters `
  --data-root "C:\C2Lab\RADAR\data" `
  --source-registry "configs\source_catalog\source_registry_v1.json" `
  --catalog-policy "configs\scenario_catalog\scenario_catalog_policy_v1.json" `
  --material-schema "schemas\scenario_material.schema.json" `
  --output "outputs\catalog\scenario_materials.jsonl" `
  --max-per-adapter 20
```
