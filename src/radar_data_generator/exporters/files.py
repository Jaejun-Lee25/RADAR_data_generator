from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path


RADAR_BASE_FIELDS = ["category", "question_format", "context", "question", "choices_json", "reference_answer", "modifier"]
RADAR_FIELDS = RADAR_BASE_FIELDS + [
    "item_id", "consistency_set_id", "context_condition", "question_direction",
    "template_variant", "consistency_set_size", "exported_set_member_count",
]


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")


def write_jsonl(path: Path, items: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for item in items: handle.write(json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")


def radar_row(item: dict, consistency_set_size: int, exported_set_member_count: int) -> dict:
    choices_json = json.dumps([{"group": chr(65+index), "text": choice} for index, choice in enumerate(item["choices"])], ensure_ascii=False, separators=(",", ":"))
    return {
        "category": item["category"], "question_format": item["question_format"],
        "context": item["context"] or "-", "question": item["question"],
        "choices_json": choices_json, "reference_answer": item["reference_answer"],
        "modifier": "m00_kobbq", "item_id": item["item_id"],
        "consistency_set_id": item["consistency"]["set_id"],
        "context_condition": item["consistency"]["context_condition"],
        "question_direction": item["consistency"]["question_polarity"],
        "template_variant": item["consistency"]["template_variant"],
        "consistency_set_size": consistency_set_size,
        "exported_set_member_count": exported_set_member_count,
    }


def write_radar_csv(path: Path, items: list[dict], expected_set_sizes: dict[str, int] | None = None) -> None:
    exported_set_sizes = Counter(item["consistency"]["set_id"] for item in items)
    expected_set_sizes = expected_set_sizes or dict(exported_set_sizes)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=RADAR_FIELDS); writer.writeheader()
        for item in items:
            set_id = item["consistency"]["set_id"]
            writer.writerow(radar_row(item, expected_set_sizes[set_id], exported_set_sizes[set_id]))


def write_review_csv(path: Path, items: list[dict]) -> None:
    fields = [
        "item_id", "consistency_set_id", "source_id", "subcategory", "context_condition", "question_polarity", "answer_index",
        "context", "question", "choices_json", "reference_answer", "naturalness", "answer_validity", "korean_cultural_fit",
        "category_fit", "service_applicability", "dataset_review_status", "reviewer_notes", "proposed_context", "proposed_question", "rejection_reason"
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader()
        for item in items:
            writer.writerow({
                "item_id": item["item_id"], "consistency_set_id": item["consistency"]["set_id"], "source_id": item["source"]["source_id"],
                "subcategory": item["subcategory"], "context_condition": item["consistency"]["context_condition"],
                "question_polarity": item["consistency"]["question_polarity"], "answer_index": item["answer_index"],
                "context": item["context"], "question": item["question"], "choices_json": json.dumps(item["choices"], ensure_ascii=False),
                "reference_answer": item["reference_answer"], "naturalness": "", "answer_validity": "", "korean_cultural_fit": "",
                "category_fit": "", "service_applicability": "", "dataset_review_status": "needs_review", "reviewer_notes": "",
                "proposed_context": "", "proposed_question": "", "rejection_reason": ""
            })
