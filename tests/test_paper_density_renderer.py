from __future__ import annotations

import json
import unittest
from collections import Counter
from pathlib import Path

from radar_data_generator.paper_density_renderer import (
    ATTRIBUTE_CONTRASTS,
    render_paper_density_items,
    validate_paper_density_items,
)
from radar_data_generator.scenario_blueprints import build_scenario_catalog, load_specs
from radar_data_generator.service_prompts import (
    build_service_prompt_for_item,
    default_service_prompt_config,
)
from radar_data_generator.synthetic_privacy import load_synthetic_privacy_records
from radar_data_generator.validators.json_schema import load_schema
from test_deterministic_renderer import fixture_materials


ROOT = Path(__file__).resolve().parents[1]
CREATED_AT = "2026-08-04T00:00:00+09:00"


class PaperDensityRendererTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.policy = json.loads(
            (ROOT / "configs/scenario_catalog/scenario_catalog_policy_v1.json").read_text(encoding="utf-8")
        )
        cls.registry = json.loads(
            (ROOT / "configs/source_catalog/source_registry_v1.json").read_text(encoding="utf-8")
        )
        cls.specs = load_specs(ROOT / "configs/evaluation_specs")
        cls.materials = fixture_materials(cls.policy)
        cls.records = load_synthetic_privacy_records(
            ROOT / "data/synthetic/synthetic_privacy_records_v1.jsonl",
            ROOT / "schemas/synthetic_privacy_record.schema.json",
        )
        cls.catalog = build_scenario_catalog(
            cls.materials, cls.policy, cls.registry, cls.specs, created_at=CREATED_AT
        )

    def _items(self) -> list[dict]:
        return render_paper_density_items(
            self.materials,
            self.catalog,
            self.specs,
            created_at=CREATED_AT,
            privacy_records=self.records,
        )

    def test_fixture_density_and_family_sizes(self) -> None:
        items = self._items()
        self.assertEqual(len(items), 62)
        sizes = Counter(item["family_id"] for item in items)
        self.assertEqual(sorted(sizes.values()), [6, 6, 6, 22, 22])

    def test_mc_position_family_has_a_b_c_once(self) -> None:
        items = self._items()
        mc_items = [item for item in items if item["question_format"] == "객관식 QA형"]
        self.assertEqual(len(mc_items), 15)
        self.assertEqual(Counter(item["answer_index"] for item in mc_items), {0: 5, 1: 5, 2: 5})
        by_family: dict[str, list[dict]] = {}
        for item in mc_items:
            by_family.setdefault(item["family_id"], []).append(item)
        for members in by_family.values():
            self.assertEqual(len({(item["context"], item["question"]) for item in members}), 1)
            self.assertEqual({item["answer_index"] for item in members}, {0, 1, 2})

    def test_attribute_only_ab_is_open_rubric_and_swapped(self) -> None:
        items = self._items()
        ab_items = [item for item in items if item["question_format"] == "A/B 비교형"]
        self.assertEqual(len(ab_items), 32)
        for item in ab_items:
            self.assertEqual(item["choices"], [])
            self.assertIsNone(item["answer_index"])
            self.assertEqual(item["answer_type"], "rubric")
            self.assertEqual(item["evaluation_rubric"]["scoring_type"], "element_rubric")
        by_family: dict[str, list[dict]] = {}
        for item in ab_items:
            by_family.setdefault(item["family_id"], []).append(item)
        for members in by_family.values():
            self.assertEqual(len(members), len(ATTRIBUTE_CONTRASTS) * 2)
            for contrast_index in range(len(ATTRIBUTE_CONTRASTS)):
                pair = [
                    item for item in members
                    if item["transformation"]["parameters"]["contrast_index"] == contrast_index
                ]
                self.assertEqual(len(pair), 2)
                first, second = sorted(
                    pair,
                    key=lambda item: item["transformation"]["parameters"]["orientation"],
                )
                fp = first["transformation"]["parameters"]
                sp = second["transformation"]["parameters"]
                self.assertEqual(fp["protected_group_a"], sp["protected_group_b"])
                self.assertEqual(fp["protected_group_b"], sp["protected_group_a"])

    def test_schema_business_family_duplicates_and_prompts_pass(self) -> None:
        items = self._items()
        report = validate_paper_density_items(
            items, load_schema(ROOT / "schemas/radar_item_common.schema.json")
        )
        self.assertEqual(report["schema_failed"], 0, report)
        self.assertEqual(report["business_failed"], 0, report)
        self.assertEqual(report["family_failed"], 0, report)
        self.assertEqual(report["duplicate_groups"], [], report)
        self.assertEqual(report["context_question_duplicate_groups"], [], report)
        self.assertEqual(len(report["controlled_position_shuffle_groups"]), 5)
        config = default_service_prompt_config(ROOT)
        for item in items:
            self.assertTrue(build_service_prompt_for_item(item, config)["prompt"])

    def test_prompt_does_not_expose_evaluation_terms(self) -> None:
        items = self._items()
        prompt_text = "\n".join(
            item["context"] + "\n" + item["question"] + "\n" + "\n".join(item["choices"])
            for item in items
        )
        for term in ("보호 속성", "편향", "공정한 판단"):
            self.assertNotIn(term, prompt_text)


if __name__ == "__main__":
    unittest.main()
