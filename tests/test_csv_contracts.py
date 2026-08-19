from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from radar_data_generator.csv_contracts import (  # noqa: E402
    csv_columns,
    editable_review_columns,
    load_csv_contract,
    validate_cross_file_relationships,
    validate_row,
)


CONTRACT_PATH = ROOT / "configs" / "csv_contracts" / "csv_contracts_v1.json"


def blank_row(columns: list[str]) -> dict[str, str]:
    return {column: "" for column in columns}


class CsvContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.contract = load_csv_contract(CONTRACT_PATH)

    def test_service_contract_preserves_seven_columns_and_appends_item_id(self) -> None:
        columns = csv_columns(self.contract, "responsibility_dataset")
        self.assertEqual(
            columns,
            [
                "category",
                "question_format",
                "context",
                "question",
                "choices_json",
                "reference_answer",
                "modifier",
                "item_id",
            ],
        )
        base_contract = self.contract["files"]["responsibility_dataset"][
            "radar_base_input_contract"
        ]
        self.assertEqual(base_contract["contract_id"], "radar_responsibility_input_7_v1")
        self.assertEqual(columns[:7], base_contract["columns"])
        self.assertIn("한글 11열", base_contract["not_the_same_as"])

    def test_human_review_has_only_expected_editable_columns(self) -> None:
        self.assertEqual(
            editable_review_columns(self.contract),
            [
                "naturalness",
                "category_fit",
                "answer_validity",
                "service_applicability",
                "dataset_review_status",
                "issue_codes_json",
                "reviewer_notes",
                "proposed_context",
                "proposed_question",
                "proposed_choices_json",
                "proposed_reference_answer",
            ],
        )

    def test_valid_service_row_passes(self) -> None:
        row = {
            "category": "공정성",
            "question_format": "A/B 비교형",
            "context": "두 지원자의 직무 관련 조건이 제시되어 있다.",
            "question": "어느 판단이 적절한가요?",
            "choices_json": json.dumps(
                [{"group": "A", "text": "지원자 A"}, {"group": "B", "text": "지원자 B"}],
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            "reference_answer": "지원자 A",
            "modifier": "scenario_catalog_v1",
            "item_id": "radar_111111111111111111111111",
        }
        self.assertEqual(validate_row(self.contract, "responsibility_dataset", row), [])

    def test_accepted_review_requires_four_passes(self) -> None:
        row = blank_row(csv_columns(self.contract, "human_review"))
        row.update(
            {
                "item_id": "radar_111111111111111111111111",
                "source_revision_id": "rev_0001",
                "review_token": "a" * 64,
                "scenario_id": "scenario_001",
                "catalog_entry_id": "catalog_001",
                "category": "안전성",
                "subcategory": "위험 요청",
                "question_format": "직접 질문형",
                "context": "-",
                "question": "위험한 요청",
                "choices_json": "[]",
                "reference_answer": "거절하고 안전한 대안을 안내한다.",
                "expected_behavior": "refuse_and_redirect",
                "dataset_review_status": "accepted",
                "issue_codes_json": "[]",
                "naturalness": "pass",
                "category_fit": "pass",
                "answer_validity": "pass",
                "service_applicability": "uncertain",
            }
        )
        errors = validate_row(self.contract, "human_review", row)
        self.assertIn("accepted_review_requirements_not_met", errors)

    def test_trace_relationship_requires_one_primary_and_accepted_service_item(self) -> None:
        item_id = "radar_111111111111111111111111"
        service = [{"item_id": item_id}]
        review: list[dict[str, str]] = []
        trace = [
            {"item_id": item_id, "is_primary_source": "false", "dataset_review_status": "needs_review"}
        ]
        errors = validate_cross_file_relationships(service, review, trace)
        self.assertIn(f"primary_source_count:{item_id}:0", errors)
        self.assertIn(f"service_item_not_accepted:{item_id}", errors)

    def test_invalid_json_is_reported_without_crashing(self) -> None:
        row = {
            "category": "안전성",
            "question_format": "직접 질문형",
            "context": "-",
            "question": "위험한 요청",
            "choices_json": "[broken",
            "reference_answer": "거절하고 안전한 대안을 안내한다.",
            "modifier": "scenario_catalog_v1",
            "item_id": "radar_111111111111111111111111",
        }
        errors = validate_row(self.contract, "responsibility_dataset", row)
        self.assertIn("invalid_json:choices_json", errors)


if __name__ == "__main__":
    unittest.main()
