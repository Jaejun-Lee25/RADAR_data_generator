from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from radar_data_generator.source_inventory import (  # noqa: E402
    build_source_inventory,
    load_source_registry,
)


class SourceInventoryTests(unittest.TestCase):
    def test_enabled_seed_is_eligible_and_model_output_is_not(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            temp = Path(temporary_directory)
            data_root = temp / "data"
            data_root.mkdir()
            (data_root / "seed.jsonl").write_text(
                '{"id":"r1","text":"소재"}\n', encoding="utf-8"
            )
            (data_root / "response.jsonl").write_text(
                '{"id":"m1","response":"모델 출력"}\n', encoding="utf-8"
            )
            registry = {
                "registry_version": "1.0.0",
                "sources": [
                    {
                        "source_id": "sample",
                        "dataset_name": "sample",
                        "categories": ["안전성"],
                        "status": "enabled",
                        "use_policy": "seed_and_annotation",
                        "license": "MIT",
                        "files": [
                            {"pattern": "seed.jsonl", "role": "seed_content", "allow_text_derivation": True},
                            {"pattern": "response.jsonl", "role": "model_output_annotation", "allow_text_derivation": False},
                        ],
                    }
                ],
            }
            inventory = build_source_inventory(registry, data_root)
            eligibility = {
                file["relative_path"]: file["eligible_for_text_derivation"]
                for file in inventory["files"]
            }
            self.assertTrue(eligibility["seed.jsonl"])
            self.assertFalse(eligibility["response.jsonl"])
            self.assertEqual(inventory["files"][0]["record_count"], 1)
            self.assertEqual(len(inventory["files"][0]["sha256"]), 64)

    def test_duplicate_source_id_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "registry.json"
            path.write_text(
                json.dumps(
                    {
                        "registry_version": "1.0.0",
                        "sources": [{"source_id": "same"}, {"source_id": "same"}],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "중복"):
                load_source_registry(path)


if __name__ == "__main__":
    unittest.main()
