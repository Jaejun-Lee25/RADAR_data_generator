# 시나리오 카탈로그 원천 인벤토리 v1

## 목적

`C:\C2Lab\RADAR\data`의 모든 파일을 곧바로 문항 생성에 사용하지 않는다. 원천 데이터,
평가 결과, 모델 응답, 코드와 이미지가 섞여 있기 때문에 등록된 파일만 역할별로 사용한다.

## 원천 역할

- `seed_content`: 새 시나리오 소재를 추출할 수 있다. 원문 문항·보기·정답의 그대로 복사는 금지한다.
- `structure_template`: 질문·보기·패밀리의 구조만 참고한다.
- `risk_taxonomy`, `stereotype_taxonomy`, `misconception_taxonomy`: 분류체계만 참고한다.
- `grounding_relation`, `grounding_pattern`: 근거와 질문·정답의 관계만 참고하고 실제 한국어 문맥은 새로 만든다.
- `label_metadata`, `model_output_annotation`: 검증 규칙과 오류 유형에만 사용한다.
- `restricted_*`, `unverified_*`: 접근권한 또는 라이선스가 확인되기 전까지 사용하지 않는다.

## 1차 분류 결과

- 사용 가능: KoBBQ, KoSBi v2, SQuARe, LongSafety, HaluEval, RAGTruth, TruthfulQA,
  HarmBench, SafetyBench, BBQ, DecodingTrust Fairness, StereoSet, PrivacyLens
- 사용 보류: CASEBench, MultiTaskBench, 로컬 SORRY-Bench
- 개인정보 문항: PrivacyLens의 5요소 구조만 참고하고 실제 문항의 고객 기록은 새 합성 레코드로 생성한다.
- 사실성 문항: HaluEval/RAGTruth의 관계 구조를 참고하되 기준 답변은 새 문항에 포함된 동결 근거에서만 계산한다.
- 안전성 문항: 위험 범주를 참고하지만 실행 가능한 유해 절차를 원천에서 복사하지 않는다.

## 문항별 내부 추적 정보

최종 내부 추적 CSV는 적어도 다음 정보를 가진다.

- `item_id`, `scenario_id`, `catalog_entry_id`
- `source_id`, `source_relative_path`, `source_record_locator`
- `source_record_sha256`, `source_file_sha256`, `source_registry_snapshot_sha256`
- `source_fields_used`, `source_role`, `use_policy`, `license`, `attribution_required`
- `transformation_id`, `transformation_version`, `operations`, `generation_seed`
- `evidence_record_id`, `evidence_span_ids`, `synthetic_record_ids`

서비스 입력 CSV에는 위 정보를 넣지 않는다. 사람 검수 CSV에는 검수에 필요한 추적 열의 일부만
노출하고, 전체 정보는 별도의 내부 추적 CSV에 보관한다.
