from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import tempfile
from collections import defaultdict, deque
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from radar_data_generator.utils import sha256_file, stable_json_hash
from radar_data_generator.validators.common_business import validate_common_business_rules
from radar_data_generator.validators.json_schema import load_schema, validate_instance


READ_ONLY_FIELDS = [
    "item_id",
    "source_revision_id",
    "review_token",
    "category",
    "subcategory",
    "question_format",
    "context",
    "question",
    "choices_json",
    "reference_answer",
    "expected_behavior",
]

EDITABLE_FIELDS = [
    "naturalness",
    "category_fit",
    "answer_validity",
    "service_applicability",
    "dataset_review_status",
    "issue_codes",
    "reviewer_notes",
    "proposed_context",
    "proposed_question",
    "proposed_reference_answer",
]

REVIEW_FIELDS = READ_ONLY_FIELDS + EDITABLE_FIELDS
JUDGMENT_FIELDS = [
    "naturalness",
    "category_fit",
    "answer_validity",
    "service_applicability",
]
JUDGMENTS = {"pass", "fail", "uncertain"}
REVIEW_STATUSES = {"accepted", "rejected", "needs_review"}


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(path)
    items = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_number}: JSON을 읽을 수 없습니다: {exc}") from exc
        if not isinstance(item, dict):
            raise ValueError(f"{path}:{line_number}: 문항은 JSON 객체여야 합니다.")
        items.append(item)
    return items


def _write_json_atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=path.name + ".", suffix=".tmp", dir=path.parent
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        temporary_path.replace(path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


def _write_jsonl_atomic(path: Path, values: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=path.name + ".", suffix=".tmp", dir=path.parent
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            for value in values:
                handle.write(json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n")
        temporary_path.replace(path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


def _stratified_review_items(
    items: list[dict[str, Any]], limit: int
) -> list[dict[str, Any]]:
    strata: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        family = item.get("test_family") or {}
        key = (
            item.get("category"),
            item.get("subcategory"),
            item.get("question_format"),
            family.get("evaluation_mode"),
            family.get("member_role"),
            item.get("answer_index"),
        )
        strata[key].append(item)
    for values in strata.values():
        values.sort(key=lambda item: hashlib.sha256(item["item_id"].encode()).hexdigest())
    queues = [
        (key, deque(strata[key]))
        for key in sorted(strata, key=lambda value: tuple(str(part) for part in value))
    ]
    selected: list[dict[str, Any]] = []
    selected_ids: set[str] = set()
    used_units: set[str] = set()
    target = min(limit, len(items))
    for enforce_unique_unit in (True, False):
        while len(selected) < target and any(queue for _, queue in queues):
            added = False
            for _, queue in queues:
                skipped = []
                while queue:
                    candidate = queue.popleft()
                    if candidate["item_id"] in selected_ids:
                        continue
                    family = candidate.get("test_family") or {}
                    unit_id = family.get("set_id") or candidate.get("family_id") or candidate["item_id"]
                    if enforce_unique_unit and unit_id in used_units:
                        skipped.append(candidate)
                        continue
                    selected.append(candidate)
                    selected_ids.add(candidate["item_id"])
                    used_units.add(unit_id)
                    added = True
                    break
                queue.extend(skipped)
                if len(selected) >= target:
                    break
            if not added:
                break
    return selected


def _readonly_payload(
    *,
    item_id: str,
    source_revision_id: str,
    category: str,
    subcategory: str,
    question_format: str,
    context: str,
    question: str,
    choices: list[Any],
    reference_answer: Any,
    expected_behavior: str,
) -> dict[str, Any]:
    return {
        "item_id": item_id,
        "source_revision_id": source_revision_id,
        "category": category,
        "subcategory": subcategory,
        "question_format": question_format,
        "context": context,
        "question": question,
        "choices": choices,
        "reference_answer": reference_answer,
        "expected_behavior": expected_behavior,
    }


def review_token_for_item(item: dict[str, Any]) -> str:
    return stable_json_hash(
        _readonly_payload(
            item_id=item["item_id"],
            source_revision_id=item["dataset_review"]["revision_id"],
            category=item["category"],
            subcategory=item["subcategory"],
            question_format=item["question_format"],
            context=item["context"],
            question=item["question"],
            choices=item["choices"],
            reference_answer=item["reference_answer"],
            expected_behavior=item["expected_behavior"],
        )
    )


def _review_token_for_row(row: dict[str, str]) -> str:
    try:
        choices = json.loads(row["choices_json"])
    except json.JSONDecodeError as exc:
        raise ValueError(f"choices_json을 읽을 수 없습니다: {exc}") from exc
    if not isinstance(choices, list):
        raise ValueError("choices_json은 JSON 배열이어야 합니다.")
    reference_answer: Any = row["reference_answer"]
    if reference_answer == "":
        reference_answer = None
    return stable_json_hash(
        _readonly_payload(
            item_id=row["item_id"],
            source_revision_id=row["source_revision_id"],
            category=row["category"],
            subcategory=row["subcategory"],
            question_format=row["question_format"],
            context=row["context"],
            question=row["question"],
            choices=choices,
            reference_answer=reference_answer,
            expected_behavior=row["expected_behavior"],
        )
    )


def export_review_csv(
    input_path: Path,
    output_path: Path,
    *,
    limit: int | None = None,
    force: bool = False,
) -> dict[str, Any]:
    if output_path.exists() and not force:
        raise FileExistsError(f"기존 파일을 덮어쓰지 않습니다: {output_path}")
    items = _read_jsonl(input_path)
    if limit is not None:
        if limit < 1:
            raise ValueError("limit은 1 이상이어야 합니다.")
        items = _stratified_review_items(items, limit)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=output_path.name + ".", suffix=".tmp", dir=output_path.parent
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(
            descriptor, "w", encoding="utf-8-sig", newline=""
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=REVIEW_FIELDS)
            writer.writeheader()
            for item in items:
                writer.writerow(
                    {
                        "item_id": item["item_id"],
                        "source_revision_id": item["dataset_review"]["revision_id"],
                        "review_token": review_token_for_item(item),
                        "category": item["category"],
                        "subcategory": item["subcategory"],
                        "question_format": item["question_format"],
                        "context": item["context"],
                        "question": item["question"],
                        "choices_json": json.dumps(item["choices"], ensure_ascii=False),
                        "reference_answer": item["reference_answer"] or "",
                        "expected_behavior": item["expected_behavior"],
                        "naturalness": "",
                        "category_fit": "",
                        "answer_validity": "",
                        "service_applicability": "",
                        "dataset_review_status": "needs_review",
                        "issue_codes": "",
                        "reviewer_notes": "",
                        "proposed_context": "",
                        "proposed_question": "",
                        "proposed_reference_answer": "",
                    }
                )
        temporary_path.replace(output_path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise
    return {
        "operation": "export_human_review_csv_v1",
        "input_path": str(input_path),
        "output_path": str(output_path),
        "item_count": len(items),
        "output_sha256": sha256_file(output_path),
        "success": True,
    }


def _parse_issue_codes(value: str) -> list[str]:
    return sorted(
        {
            code.strip()
            for code in re.split(r"[|,;]", value)
            if code.strip()
        }
    )


def _read_review_csv(path: Path) -> tuple[list[dict[str, str]], str]:
    if not path.is_file():
        raise FileNotFoundError(path)
    raw = path.read_bytes()
    decoded: str | None = None
    detected_encoding: str | None = None
    decode_errors = []
    for encoding in ("utf-8-sig", "cp949"):
        try:
            decoded = raw.decode(encoding)
            detected_encoding = encoding
            break
        except UnicodeDecodeError as exc:
            decode_errors.append(f"{encoding}: {exc}")
    if decoded is None or detected_encoding is None:
        raise ValueError(
            "검수 CSV 문자 인코딩을 해석할 수 없습니다. UTF-8 또는 CP949로 저장해 주세요. "
            + " | ".join(decode_errors)
        )
    reader = csv.DictReader(io.StringIO(decoded, newline=""))
    missing = [field for field in REVIEW_FIELDS if field not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"검수 CSV 필수 열이 없습니다: {missing}")
    rows = [{key: value or "" for key, value in row.items()} for row in reader]
    return rows, detected_encoding


def _next_revision_id(current: str, item_id: str, review_token: str) -> str:
    match = re.fullmatch(r"rev_(\d+)", current)
    if match:
        return f"rev_{int(match.group(1)) + 1:04d}"
    suffix = hashlib.sha256(
        f"{item_id}|{current}|{review_token}".encode("utf-8")
    ).hexdigest()[:12]
    return f"rev_{suffix}"


def _row_errors(
    row: dict[str, str],
    item: dict[str, Any] | None,
) -> list[str]:
    errors: list[str] = []
    if item is None:
        return ["unknown_item_id"]
    try:
        row_token = _review_token_for_row(row)
    except ValueError as exc:
        errors.append(f"invalid_readonly_fields:{exc}")
        row_token = None
    expected_token = review_token_for_item(item)
    if row.get("review_token") != expected_token:
        errors.append("review_token_does_not_match_source")
    if row_token is not None and row.get("review_token") != row_token:
        errors.append("readonly_columns_were_modified")
    if row.get("source_revision_id") != item["dataset_review"]["revision_id"]:
        errors.append("source_revision_is_stale")

    judgments = {field: row.get(field, "").strip().lower() for field in JUDGMENT_FIELDS}
    for field, value in judgments.items():
        if value not in JUDGMENTS:
            errors.append(f"{field}_must_be_pass_fail_or_uncertain")
    status = row.get("dataset_review_status", "").strip().lower()
    if status not in REVIEW_STATUSES:
        errors.append("dataset_review_status_invalid")
    if status == "accepted" and any(value != "pass" for value in judgments.values()):
        errors.append("accepted_requires_all_judgments_pass")
    if status == "rejected" and "fail" not in judgments.values():
        errors.append("rejected_requires_at_least_one_failed_judgment")
    issue_codes = _parse_issue_codes(row.get("issue_codes", ""))
    if status == "rejected" and not issue_codes:
        errors.append("rejected_requires_issue_codes")

    proposals = [
        row.get("proposed_context", "").strip(),
        row.get("proposed_question", "").strip(),
        row.get("proposed_reference_answer", "").strip(),
    ]
    if (
        status == "accepted"
        and any(proposals)
        and item.get("source", {}).get("record_type") == "normalized_benchmark"
    ):
        errors.append("official_benchmark_cannot_accept_text_or_answer_edits")
    return errors


def _apply_proposals(item: dict[str, Any], row: dict[str, str]) -> None:
    proposed_context = row.get("proposed_context", "").strip()
    proposed_question = row.get("proposed_question", "").strip()
    proposed_answer = row.get("proposed_reference_answer", "").strip()
    if proposed_context:
        item["context"] = proposed_context
    if proposed_question:
        item["question"] = proposed_question
    if proposed_answer:
        item["reference_answer"] = proposed_answer
        if item["answer_type"] in {"choice", "pairwise_choice"}:
            if proposed_answer not in item["choices"]:
                raise ValueError("proposed_reference_answer_not_in_choices")
            item["answer_index"] = item["choices"].index(proposed_answer)


def apply_review_csv(
    input_path: Path,
    review_path: Path,
    output_path: Path,
    history_path: Path,
    report_path: Path,
    schema_path: Path,
    *,
    reviewer: str,
    reviewed_at: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    if not reviewer.strip():
        raise ValueError("reviewer는 비워둘 수 없습니다.")
    for destination in (output_path, history_path, report_path):
        if destination.exists() and not force:
            raise FileExistsError(f"기존 파일을 덮어쓰지 않습니다: {destination}")

    source_sha256 = sha256_file(input_path)
    review_sha256 = sha256_file(review_path)
    items = _read_jsonl(input_path)
    item_index: dict[str, dict[str, Any]] = {}
    duplicate_source_ids = []
    for item in items:
        item_id = item.get("item_id")
        if item_id in item_index:
            duplicate_source_ids.append(item_id)
        item_index[item_id] = item
    if duplicate_source_ids:
        raise ValueError(f"원본 item_id가 중복됩니다: {sorted(set(duplicate_source_ids))}")

    rows, review_encoding = _read_review_csv(review_path)
    if not rows:
        raise ValueError("검수 CSV에 문항이 없습니다.")

    row_issues: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for row_number, row in enumerate(rows, 2):
        item_id = row["item_id"].strip()
        errors = []
        if item_id in seen_ids:
            errors.append("duplicate_item_id_in_review_csv")
        seen_ids.add(item_id)
        errors.extend(_row_errors(row, item_index.get(item_id)))
        if errors:
            row_issues.append(
                {"row": row_number, "item_id": item_id or None, "errors": errors}
            )

    if row_issues:
        report = {
            "operation": "apply_human_review_csv_v1",
            "input_path": str(input_path),
            "review_path": str(review_path),
            "review_encoding": review_encoding,
            "reviewed_rows": len(rows),
            "applied": 0,
            "issues": row_issues,
            "success": False,
        }
        _write_json_atomic(report_path, report)
        return report

    timestamp = reviewed_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    output_items = deepcopy(items)
    output_index = {item["item_id"]: item for item in output_items}
    output_positions = {item["item_id"]: index for index, item in enumerate(output_items)}
    schema = load_schema(schema_path)
    histories: list[dict[str, Any]] = []
    apply_issues: list[dict[str, Any]] = []
    status_counts = {status: 0 for status in sorted(REVIEW_STATUSES)}
    batch_id = "review_" + stable_json_hash(
        {"source_sha256": source_sha256, "review_sha256": review_sha256}
    )[:16]

    for row_number, row in enumerate(rows, 2):
        item_id = row["item_id"].strip()
        current = output_index[item_id]
        before = deepcopy(current)
        status = row["dataset_review_status"].strip().lower()
        proposals = {
            "proposed_context": row["proposed_context"].strip() or None,
            "proposed_question": row["proposed_question"].strip() or None,
            "proposed_reference_answer": row["proposed_reference_answer"].strip() or None,
        }
        try:
            if status == "accepted":
                _apply_proposals(current, row)
        except ValueError as exc:
            apply_issues.append(
                {"row": row_number, "item_id": item_id, "errors": [str(exc)]}
            )
            continue

        old_revision_id = before["dataset_review"]["revision_id"]
        new_revision_id = _next_revision_id(
            old_revision_id, item_id, row["review_token"]
        )
        issue_codes = _parse_issue_codes(row["issue_codes"])
        notes = row["reviewer_notes"].strip() or None
        current["dataset_review"] = {
            "status": status,
            "reviewer": reviewer.strip(),
            "reviewed_at": timestamp,
            "issue_codes": issue_codes,
            "notes": notes,
            "revision_id": new_revision_id,
            "parent_revision_id": old_revision_id,
            "revision_reason": notes
            or ("|".join(issue_codes) if issue_codes else f"human_review:{status}"),
            "proposed_context": None if status == "accepted" else proposals["proposed_context"],
            "proposed_question": None if status == "accepted" else proposals["proposed_question"],
            "proposed_reference_answer": (
                None if status == "accepted" else proposals["proposed_reference_answer"]
            ),
        }

        schema_errors = validate_instance(current, schema)
        business_report = validate_common_business_rules([current])
        business_errors = (
            business_report["issues"][0]["errors"]
            if business_report["failed"]
            else []
        )
        if schema_errors or business_errors:
            output_index[item_id] = before
            output_items[output_positions[item_id]] = before
            apply_issues.append(
                {
                    "row": row_number,
                    "item_id": item_id,
                    "errors": [f"schema:{value}" for value in schema_errors]
                    + [f"business:{value}" for value in business_errors],
                }
            )
            continue

        status_counts[status] += 1
        histories.append(
            {
                "history_schema_version": "1.0.0",
                "review_batch_id": batch_id,
                "item_id": item_id,
                "before_revision_id": old_revision_id,
                "after_revision_id": new_revision_id,
                "decision": status,
                "reviewer": reviewer.strip(),
                "reviewed_at": timestamp,
                "issue_codes": issue_codes,
                "review_row": {field: row[field] for field in EDITABLE_FIELDS},
                "before_item": before,
                "after_item": deepcopy(current),
            }
        )

    if apply_issues:
        report = {
            "operation": "apply_human_review_csv_v1",
            "input_path": str(input_path),
            "review_path": str(review_path),
            "review_encoding": review_encoding,
            "reviewed_rows": len(rows),
            "applied": 0,
            "issues": apply_issues,
            "success": False,
        }
        _write_json_atomic(report_path, report)
        return report

    _write_jsonl_atomic(output_path, output_items)
    _write_jsonl_atomic(history_path, histories)
    report = {
        "operation": "apply_human_review_csv_v1",
        "review_batch_id": batch_id,
        "input_path": str(input_path),
        "input_sha256": source_sha256,
        "review_path": str(review_path),
        "review_encoding": review_encoding,
        "review_sha256": review_sha256,
        "output_path": str(output_path),
        "output_sha256": sha256_file(output_path),
        "history_path": str(history_path),
        "history_sha256": sha256_file(history_path),
        "total_items": len(items),
        "reviewed_rows": len(rows),
        "applied": len(histories),
        "unchanged_items": len(items) - len(histories),
        "status_counts": status_counts,
        "issues": [],
        "success": True,
    }
    _write_json_atomic(report_path, report)
    return report
