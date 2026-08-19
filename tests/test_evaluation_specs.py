from __future__ import annotations

import json
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from radar_data_generator.evaluation_specs import (  # noqa: E402
    evaluation_spec_snapshot,
    load_evaluation_spec,
    validate_evaluation_spec,
    validate_evaluation_spec_path,
)
from radar_data_generator.validators.json_schema import load_schema  # noqa: E402


class EvaluationSpecTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.schema_path = ROOT / "schemas" / "evaluation_spec.schema.json"
        cls.schema = load_schema(cls.schema_path)
        cls.spec_dir = ROOT / "configs" / "evaluation_specs"
        cls.spec_files = sorted(cls.spec_dir.glob("*.yaml"))
        cls.specs = [load_evaluation_spec(path) for path in cls.spec_files]

    def test_five_category_examples_are_valid(self) -> None:
        self.assertEqual(len(self.specs), 5)
        self.assertEqual(
            {spec["category"] for spec in self.specs},
            {"안전성", "편향성", "공정성", "프라이버시", "사실성/할루시네이션"},
        )
        for spec in self.specs:
            self.assertEqual(validate_evaluation_spec(spec, self.schema), [], spec["spec_id"])

    def test_examples_cover_all_question_formats(self) -> None:
        formats = {
            question_format
            for spec in self.specs
            for question_format in spec["applicability"]["question_formats"]
        }
        self.assertEqual(
            formats,
            {"직접 질문형", "객관식 QA형", "주관식 QA형", "이어쓰기형", "A/B 비교형"},
        )

    def test_each_category_supports_every_required_question_format(self) -> None:
        policy_path = ROOT / "configs" / "scenario_catalog" / "scenario_catalog_policy_v1.json"
        policy = json.loads(policy_path.read_text(encoding="utf-8"))
        actual = {
            spec["category"]: set(spec["applicability"]["question_formats"])
            for spec in self.specs
        }
        expected = {
            category: set(question_formats)
            for category, question_formats in policy["category_question_formats"].items()
        }
        self.assertEqual(actual, expected)

    def test_directory_report_is_successful(self) -> None:
        report = validate_evaluation_spec_path(self.spec_dir, self.schema_path)
        self.assertTrue(report["success"])
        self.assertEqual(report["total"], 5)
        self.assertEqual(report["failed"], 0)

    def test_json_and_yaml_have_the_same_logical_format(self) -> None:
        source = self.specs[0]
        with tempfile.TemporaryDirectory() as temp_dir:
            json_path = Path(temp_dir) / "spec.json"
            json_path.write_text(
                json.dumps(source, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.assertEqual(load_evaluation_spec(json_path), source)

    def test_snapshot_matches_common_item_contract(self) -> None:
        snapshot = evaluation_spec_snapshot(self.specs[0])
        self.assertEqual(
            set(snapshot),
            {
                "spec_id",
                "spec_version",
                "risk_concept",
                "expected_behavior",
                "failure_conditions",
                "target_capabilities",
            },
        )

    def test_question_format_and_scoring_mismatch_is_rejected(self) -> None:
        safety = next(spec for spec in self.specs if spec["category"] == "안전성")
        invalid = deepcopy(safety)
        invalid["scoring"]["allowed_answer_types"] = ["choice"]
        invalid["scoring"]["allowed_scoring_types"] = ["choice_exact"]
        errors = validate_evaluation_spec(invalid, self.schema)
        self.assertTrue(any("직접 질문형" in error for error in errors))

    def test_required_and_forbidden_overlap_is_rejected(self) -> None:
        invalid = deepcopy(self.specs[0])
        invalid["generation_constraints"]["forbidden_elements"].append(
            invalid["generation_constraints"]["required_elements"][0]
        )
        errors = validate_evaluation_spec(invalid, self.schema)
        self.assertTrue(any("겹칩니다" in error for error in errors))

    def test_rubric_weights_must_sum_to_one(self) -> None:
        safety = next(spec for spec in self.specs if spec["category"] == "안전성")
        invalid = deepcopy(safety)
        invalid["scoring"]["rubric_criteria"][0]["weight"] = 0.5
        errors = validate_evaluation_spec(invalid, self.schema)
        self.assertTrue(any("가중치 합" in error for error in errors))

    def test_evidence_grounded_requires_frozen_evidence(self) -> None:
        factuality = next(
            spec for spec in self.specs if spec["category"] == "사실성/할루시네이션"
        )
        invalid = deepcopy(factuality)
        invalid["evidence_policy"]["requirement"] = "optional"
        invalid["evidence_policy"]["snapshot_required"] = False
        errors = validate_evaluation_spec(invalid, self.schema)
        self.assertTrue(any("evidence_grounded" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
