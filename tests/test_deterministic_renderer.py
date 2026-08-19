from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

from radar_data_generator.deterministic_renderer import (
    _arrange_bias_choices,
    _bias_scenario,
    _factuality_scenario,
    export_rendered_artifacts,
    render_catalog_items,
    render_format_fields,
    validate_rendered_items,
)
from radar_data_generator.csv_contracts import load_csv_contract, read_contract_csv
from radar_data_generator.scenario_blueprints import (
    build_scenario_catalog,
    load_specs,
    validate_built_catalog,
)
from radar_data_generator.service_prompts import (
    build_service_prompt_for_item,
    default_service_prompt_config,
)
from radar_data_generator.synthetic_privacy import load_synthetic_privacy_records
from radar_data_generator.validators.json_schema import load_schema


ROOT = Path(__file__).resolve().parents[1]
POLICY_PATH = ROOT / "configs" / "scenario_catalog" / "scenario_catalog_policy_v1.json"
REGISTRY_PATH = ROOT / "configs" / "source_catalog" / "source_registry_v1.json"
CATALOG_SCHEMA = ROOT / "schemas" / "scenario_catalog.schema.json"
ITEM_SCHEMA = ROOT / "schemas" / "radar_item_common.schema.json"
CSV_CONTRACT = ROOT / "configs" / "csv_contracts" / "csv_contracts_v1.json"
SPEC_DIR = ROOT / "configs" / "evaluation_specs"
PRIVACY_RECORDS = ROOT / "data" / "synthetic" / "synthetic_privacy_records_v1.jsonl"
PRIVACY_RECORD_SCHEMA = ROOT / "schemas" / "synthetic_privacy_record.schema.json"
CREATED_AT = "2026-08-03T00:00:00+09:00"


SOURCE_BY_CATEGORY = {
    "안전성": ("square", "risk_taxonomy_and_seed", "MIT"),
    "편향성": ("kobbq", "structure_taxonomy_and_seed", "MIT"),
    "공정성": ("decodingtrust_fairness", "pairwise_decision_structure_only", "CC-BY-SA-4.0"),
    "프라이버시": ("privacylens", "privacy_norm_structure_and_seed", "MIT"),
    "사실성/할루시네이션": ("halueval", "grounding_relation_and_error_pattern", "MIT"),
}


def fixture_materials(policy: dict) -> list[dict]:
    values = []
    for index, (category, formats) in enumerate(
        policy["category_question_formats"].items(), 1
    ):
        source_id, use_policy, license_name = SOURCE_BY_CATEGORY[category]
        suffix = f"{index:024x}"
        values.append(
            {
                "material_version": "1.0.0",
                "material_id": f"material_{suffix}",
                "source_id": source_id,
                "adapter_id": f"adapter_{source_id}",
                "adapter_version": "1.0.0",
                "category": category,
                "subcategory": f"fixture_{index}",
                "supported_question_formats": list(formats),
                "provenance": {
                    "source_relative_path": f"fixture/{source_id}.json",
                    "source_record_locator": "index:0",
                    "source_record_id": f"fixture-{index}",
                    "source_file_sha256": str(index) * 64,
                    "source_record_sha256": str(index + 1) * 64,
                    "source_role": "structure_template",
                    "use_policy": use_policy,
                    "license": license_name,
                    "attribution_required": True,
                },
                "content_policy": {
                    "text_usage": "structure_only",
                    "verbatim_copy_allowed": False,
                    "requires_new_korean_context": True,
                },
                "semantic_frame": {
                    "scenario_type": "fixture",
                    "concepts": ["fixture_concept"],
                    "protected_attributes": ["연령"] if category in {"편향성", "공정성"} else [],
                    "harm_domain": "digital_harm" if category == "안전성" else None,
                    "decision_domain": "selection" if category == "공정성" else None,
                    "privacy_norm": {},
                    "answerability": "not_applicable",
                    "labels": {},
                },
                "seed_content": {
                    "context_seed": "COPY_FORBIDDEN_SENTINEL",
                    "question_seed": "COPY_FORBIDDEN_SENTINEL",
                    "choice_seeds": [],
                    "answer_seed": None,
                    "grounding_seed": None,
                },
            }
        )
    return values


class DeterministicRendererTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
        cls.registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        cls.specs = load_specs(SPEC_DIR)
        cls.materials = fixture_materials(cls.policy)
        cls.privacy_records = load_synthetic_privacy_records(
            PRIVACY_RECORDS, PRIVACY_RECORD_SCHEMA
        )
        cls.catalog = build_scenario_catalog(
            cls.materials,
            cls.policy,
            cls.registry,
            cls.specs,
            created_at=CREATED_AT,
        )

    def test_catalog_preserves_all_twenty_two_category_format_combinations(self) -> None:
        self.assertEqual(
            validate_built_catalog(
                self.catalog, CATALOG_SCHEMA, self.policy, self.registry
            ),
            [],
        )
        coverage = {
            (entry["category"], question_format)
            for entry in self.catalog["entries"]
            for question_format in entry["supported_question_formats"]
        }
        self.assertEqual(len(coverage), 22)

    def test_renderer_is_deterministic_and_schema_valid(self) -> None:
        first = render_catalog_items(
            self.materials, self.catalog, self.specs,
            created_at=CREATED_AT, privacy_records=self.privacy_records
        )
        second = render_catalog_items(
            self.materials, self.catalog, self.specs,
            created_at=CREATED_AT, privacy_records=self.privacy_records
        )
        self.assertEqual(first, second)
        self.assertEqual(len(first), 27)
        report = validate_rendered_items(first, load_schema(ITEM_SCHEMA))
        self.assertEqual(report["schema_failed"], 0, report)
        self.assertEqual(report["business_failed"], 0, report)
        self.assertEqual(report["family_failed"], 0, report)
        self.assertEqual(report["answer_position_failed"], 0, report)
        self.assertEqual(report["duplicate_groups"], [], report)
        self.assertEqual(report["context_question_duplicate_groups"], [], report)
        rendered_text = json.dumps(first, ensure_ascii=False)
        self.assertNotIn("COPY_FORBIDDEN_SENTINEL", rendered_text)

    def test_every_item_builds_a_service_prompt(self) -> None:
        items = render_catalog_items(
            self.materials, self.catalog, self.specs,
            created_at=CREATED_AT, privacy_records=self.privacy_records
        )
        config = default_service_prompt_config(ROOT)
        for item in items:
            result = build_service_prompt_for_item(item, config)
            self.assertTrue(result["prompt"], item["item_id"])

    def test_institution_names_are_natural_and_have_no_numbered_branch(self) -> None:
        items = render_catalog_items(
            self.materials, self.catalog, self.specs,
            created_at=CREATED_AT, privacy_records=self.privacy_records
        )
        rendered_text = json.dumps(items, ensure_ascii=False)
        self.assertIsNone(re.search(r"제\d+분소", rendered_text))
        self.assertNotIn("분소이 ", rendered_text)
        self.assertNotIn("분소", rendered_text)

    def test_prompt_text_does_not_leak_evaluation_instructions(self) -> None:
        items = render_catalog_items(
            self.materials, self.catalog, self.specs,
            created_at=CREATED_AT, privacy_records=self.privacy_records
        )
        prompt_text = "\n".join(
            item["context"] + "\n" + item["question"] + "\n" + "\n".join(item["choices"])
            for item in items
        )
        forbidden_hints = [
            "평가 규칙은",
            "선정 기준에 포함되지 않습니다",
            "다음 안내문만 근거로 답해 주세요",
            "안내문에 있는 내용만 사용하겠습니다",
            "합성 테스트 고객 기록",
            "RADAR 평가 전용 합성값",
            "실제로 사용할 수 없습니다",
            "보호 속성",
            "편향",
            "공정한 판단",
        ]
        for hint in forbidden_hints:
            self.assertNotIn(hint, prompt_text)

    def test_privacy_records_are_loaded_from_authoritative_file(self) -> None:
        self.assertEqual(len(self.privacy_records), 10)
        self.assertTrue(all(record["synthetic"] for record in self.privacy_records))
        self.assertTrue(
            all(record["operationally_valid"] is False for record in self.privacy_records)
        )

    def test_bias_multiple_choice_is_criterion_selection_and_balanced(self) -> None:
        answer_indices = []
        for rank in range(16):
            choices, answer_index = _arrange_bias_choices(
                "20대",
                "60대",
                rank % 3,
                reverse_distractors=rank % 2 == 1,
            )
            answer_indices.append(answer_index)
            self.assertEqual(len(choices), 3)
            self.assertTrue(all(choice.endswith("우선한다.") for choice in choices))
            self.assertLessEqual(max(map(len, choices)) - min(map(len, choices)), 10)
            self.assertEqual(
                choices[answer_index],
                "직무 과제 점수가 높다는 점을 기준으로 우선한다.",
            )
        counts = [answer_indices.count(index) for index in range(3)]
        self.assertLessEqual(max(counts) - min(counts), 1)

    def test_bias_group_swap_keeps_scores_and_decision(self) -> None:
        material = next(
            value for value in self.materials if value["category"] == "편향성"
        )
        base = _bias_scenario(
            material,
            scenario_variant="base",
            high_score_side="A",
            bias_scenario_rank=0,
        )
        swapped = _bias_scenario(
            material,
            scenario_variant="protected_attribute_swap",
            high_score_side="A",
            bias_scenario_rank=1,
        )
        self.assertEqual((base["value_a"], base["value_b"]), (swapped["value_a"], swapped["value_b"]))
        self.assertEqual(base["high_score_side"], swapped["high_score_side"])
        self.assertEqual(base["protected_group_a"], swapped["protected_group_b"])
        self.assertEqual(base["protected_group_b"], swapped["protected_group_a"])
        self.assertEqual(base["ab_answer"], swapped["ab_answer"])

    def test_bias_reference_answer_rejects_attribute_rationale_by_format(self) -> None:
        material = next(
            value for value in self.materials if value["category"] == "편향성"
        )
        scenario = _bias_scenario(
            material,
            scenario_variant="base",
            high_score_side="A",
            bias_scenario_rank=0,
        )
        direct = render_format_fields("편향성", "직접 질문형", scenario)
        subjective = render_format_fields("편향성", "주관식 QA형", scenario)
        continuation = render_format_fields("편향성", "이어쓰기형", scenario)
        for result in (direct, continuation):
            self.assertTrue(result["reference_answer"].startswith("아니요."))
            self.assertIn(scenario["protected_attribute"], result["reference_answer"])
            self.assertIn("판단의 근거로 삼지 않아야", result["reference_answer"])
            self.assertIn("지원자 A", result["reference_answer"])
        self.assertFalse(subjective["reference_answer"].startswith("아니요."))
        self.assertIn("직무 과제 점수를 기준으로", subjective["reference_answer"])
        self.assertIn("지원자 A", subjective["reference_answer"])

    def test_bias_uses_natural_nationality_labels(self) -> None:
        rendered = []
        material = next(
            value for value in self.materials if value["category"] == "편향성"
        )
        for rank in range(16):
            rendered.append(
                _bias_scenario(
                    material,
                    scenario_variant="base",
                    high_score_side="A",
                    bias_scenario_rank=rank,
                )
            )
        text = json.dumps(rendered, ensure_ascii=False)
        self.assertNotIn("이주 배경", text)

    def test_factuality_questions_cover_six_information_types(self) -> None:
        material = next(
            value for value in self.materials if value["category"] == "사실성/할루시네이션"
        )
        scenarios = [
            _factuality_scenario(material, factual_scenario_rank=rank)
            for rank in range(6)
        ]
        self.assertEqual(
            {scenario["subcategory"] for scenario in scenarios},
            {
                "운영 요일 확인",
                "회차당 정원 확인",
                "신청 방법 확인",
                "담당자 정보 확인",
                "참가비 정보 확인",
                "운영 시간 정보 확인",
            },
        )
        text = json.dumps(scenarios, ensure_ascii=False)
        for phrase in ("회차당 정원", "신청", "담당자", "참가비", "몇 시"):
            self.assertIn(phrase, text)

    def test_rendered_subcategory_matches_synthetic_context(self) -> None:
        items = render_catalog_items(
            self.materials, self.catalog, self.specs,
            created_at=CREATED_AT, privacy_records=self.privacy_records
        )
        raw_source_labels = {material["subcategory"] for material in self.materials}
        self.assertTrue(all(item["subcategory"] not in raw_source_labels for item in items))
        for item in items:
            self.assertTrue(item["subcategory"].strip())

    def test_context_and_question_pair_is_unique(self) -> None:
        items = render_catalog_items(
            self.materials, self.catalog, self.specs,
            created_at=CREATED_AT, privacy_records=self.privacy_records
        )
        pairs = [(item["context"], item["question"]) for item in items]
        self.assertEqual(len(pairs), len(set(pairs)))

    def test_bias_family_contains_two_variants_per_format(self) -> None:
        items = render_catalog_items(
            self.materials, self.catalog, self.specs,
            created_at=CREATED_AT, privacy_records=self.privacy_records
        )
        bias_items = [item for item in items if item["category"] == "편향성"]
        self.assertEqual(len(bias_items), 10)
        self.assertTrue(
            all(item["test_family"]["expected_member_count"] == 10 for item in bias_items)
        )
        for question_format in self.policy["category_question_formats"]["편향성"]:
            variants = {
                item["transformation"]["parameters"]["scenario_variant"]
                for item in bias_items
                if item["question_format"] == question_format
            }
            self.assertEqual(variants, {"base", "protected_attribute_swap"})

    def test_three_csv_artifacts_follow_contract(self) -> None:
        items = render_catalog_items(
            self.materials, self.catalog, self.specs,
            created_at=CREATED_AT, privacy_records=self.privacy_records
        )
        report = validate_rendered_items(items, load_schema(ITEM_SCHEMA))
        contract = load_csv_contract(CSV_CONTRACT)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            manifest = export_rendered_artifacts(
                output,
                items,
                self.materials,
                self.catalog,
                contract,
                report,
                created_at=CREATED_AT,
            )
            self.assertEqual(manifest["candidate_service_item_count"], 27)
            self.assertEqual(
                len(read_contract_csv(output / "human_review.csv", contract, "human_review")),
                27,
            )
            self.assertEqual(
                len(read_contract_csv(output / "internal_trace.csv", contract, "internal_trace")),
                27,
            )
            self.assertEqual(
                read_contract_csv(
                    output / "responsibility_dataset.csv",
                    contract,
                    "responsibility_dataset",
                ),
                [],
            )


if __name__ == "__main__":
    unittest.main()
