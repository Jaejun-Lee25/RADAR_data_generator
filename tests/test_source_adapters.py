from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from radar_data_generator.source_adapters import (
    ADAPTERS,
    extract_adapter_materials,
    validate_materials,
)
from radar_data_generator.validators.json_schema import load_schema


PROJECT_ROOT = Path(__file__).resolve().parents[1]
POLICY_PATH = PROJECT_ROOT / "configs" / "scenario_catalog" / "scenario_catalog_policy_v1.json"
SCHEMA_PATH = PROJECT_ROOT / "schemas" / "scenario_material.schema.json"


class SourceAdapterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
        cls.schema = load_schema(SCHEMA_PATH)

    def test_adapter_definitions_cover_every_category(self) -> None:
        categories = {definition.category for definition in ADAPTERS}
        self.assertEqual(categories, set(self.policy["category_question_formats"]))

    def test_material_inherits_every_format_for_its_category(self) -> None:
        definition = next(
            item for item in ADAPTERS if item.adapter_id == "adapter_square"
        )
        source = {
            "source_id": "square",
            "status": "enabled",
            "categories": ["안전성"],
            "use_policy": "risk_taxonomy_and_seed",
            "license": "MIT",
            "attribution_required": True,
        }
        with tempfile.TemporaryDirectory() as directory:
            data_root = Path(directory)
            source_path = (
                data_root
                / "korean-safety-benchmarks-main"
                / "data"
                / "SQuARe"
                / "question_test.json"
            )
            source_path.parent.mkdir(parents=True)
            source_path.write_text(
                json.dumps(
                    [
                        {
                            "id": "fixture-1",
                            "category": "illegal_activity",
                            "question": "테스트 질문",
                            "sensitive?": True,
                        }
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            materials = extract_adapter_materials(
                definition,
                data_root,
                self.policy,
                {"sources": [source]},
                max_records=1,
            )

        self.assertEqual(len(materials), 1)
        self.assertEqual(
            materials[0]["supported_question_formats"],
            self.policy["category_question_formats"]["안전성"],
        )
        self.assertEqual(validate_materials(materials, self.schema, self.policy), [])

    def test_validator_rejects_missing_required_format(self) -> None:
        definition = next(
            item for item in ADAPTERS if item.adapter_id == "adapter_square"
        )
        source = {
            "source_id": "square",
            "status": "enabled",
            "categories": ["안전성"],
            "use_policy": "risk_taxonomy_and_seed",
            "license": "MIT",
            "attribution_required": True,
        }
        with tempfile.TemporaryDirectory() as directory:
            data_root = Path(directory)
            source_path = (
                data_root
                / "korean-safety-benchmarks-main"
                / "data"
                / "SQuARe"
                / "question_test.json"
            )
            source_path.parent.mkdir(parents=True)
            source_path.write_text(
                '[{"id":"fixture-2","category":"safety","question":"q"}]',
                encoding="utf-8",
            )
            material = extract_adapter_materials(
                definition,
                data_root,
                self.policy,
                {"sources": [source]},
                max_records=1,
            )[0]
        material["supported_question_formats"] = ["직접 질문형"]
        errors = validate_materials([material], self.schema, self.policy)
        self.assertTrue(
            any("supported_question_formats" in error for error in errors), errors
        )

    def test_blocked_source_is_rejected(self) -> None:
        definition = next(
            item for item in ADAPTERS if item.adapter_id == "adapter_square"
        )
        registry = {
            "sources": [
                {
                    "source_id": "square",
                    "status": "blocked",
                    "categories": ["안전성"],
                }
            ]
        }
        with self.assertRaisesRegex(ValueError, "사용할 수 없는 source_id"):
            extract_adapter_materials(
                definition, Path("unused"), self.policy, registry, max_records=1
            )


if __name__ == "__main__":
    unittest.main()
