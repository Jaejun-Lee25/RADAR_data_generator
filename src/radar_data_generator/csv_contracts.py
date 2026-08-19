from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable


SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


def load_csv_contract(path: Path) -> dict[str, Any]:
    contract = json.loads(path.read_text(encoding="utf-8-sig"))
    if contract.get("contract_version") != "1.0.0":
        raise ValueError("지원하지 않는 CSV 계약 버전입니다.")
    files = contract.get("files")
    if not isinstance(files, dict) or set(files) != {
        "responsibility_dataset",
        "human_review",
        "internal_trace",
    }:
        raise ValueError("세 종류 CSV 계약이 모두 필요합니다.")
    for name, specification in files.items():
        columns = specification.get("columns")
        if not isinstance(columns, list) or not columns or len(columns) != len(set(columns)):
            raise ValueError(f"{name}: 열이 없거나 중복되었습니다.")
        unknown_required = set(specification.get("required_value_columns", [])) - set(columns)
        if unknown_required:
            raise ValueError(f"{name}: 알 수 없는 필수 열 {sorted(unknown_required)}")
    service = files["responsibility_dataset"]
    base_contract = service.get("radar_base_input_contract")
    if not isinstance(base_contract, dict) or not base_contract.get("columns"):
        raise ValueError("responsibility_dataset: RADAR 기본 7열 계약 정의가 필요합니다.")
    base_columns = base_contract["columns"]
    if len(base_columns) != 7 or service["columns"][:7] != base_columns:
        raise ValueError(
            "responsibility_dataset: 앞 7개 열이 radar_base_input_contract와 일치하지 않습니다."
        )
    return contract


def csv_columns(contract: dict[str, Any], file_key: str) -> list[str]:
    return list(contract["files"][file_key]["columns"])


def validate_header(
    contract: dict[str, Any], file_key: str, actual_columns: Iterable[str]
) -> list[str]:
    expected = csv_columns(contract, file_key)
    actual = list(actual_columns)
    if actual == expected:
        return []
    errors: list[str] = []
    missing = [column for column in expected if column not in actual]
    extra = [column for column in actual if column not in expected]
    if missing:
        errors.append("missing_columns:" + ",".join(missing))
    if extra:
        errors.append("extra_columns:" + ",".join(extra))
    if not missing and not extra:
        errors.append("column_order_mismatch")
    return errors


def _valid_iso_datetime(value: str) -> bool:
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def _parse_json_cell(value: str, expected_type: str) -> bool:
    if value == "" and expected_type == "array_or_blank":
        return True
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return False
    if expected_type in {"array", "array_or_blank"}:
        return isinstance(parsed, list)
    if expected_type == "object":
        return isinstance(parsed, dict)
    return False


def validate_row(
    contract: dict[str, Any], file_key: str, row: dict[str, str]
) -> list[str]:
    specification = contract["files"][file_key]
    errors = validate_header(contract, file_key, row.keys())
    if errors:
        return errors
    for column in specification.get("required_value_columns", []):
        if row[column] == "":
            errors.append(f"required_value_missing:{column}")
    for column, expected_type in specification.get("json_columns", {}).items():
        if not _parse_json_cell(row[column], expected_type):
            errors.append(f"invalid_json:{column}")
    for column, allowed_values in specification.get("enum_columns", {}).items():
        if row[column] not in allowed_values:
            errors.append(f"invalid_enum:{column}")
    for column, expected in specification.get("fixed_values", {}).items():
        if row[column] != expected:
            errors.append(f"fixed_value_mismatch:{column}")
    for column in specification.get("boolean_columns", []):
        if row[column].lower() not in {"true", "false"}:
            errors.append(f"invalid_boolean:{column}")
    for column in specification.get("integer_columns", []):
        try:
            int(row[column])
        except ValueError:
            errors.append(f"invalid_integer:{column}")
    for column in specification.get("sha256_columns", []):
        if row[column] and not SHA256_PATTERN.fullmatch(row[column]):
            errors.append(f"invalid_sha256:{column}")
    for column in specification.get("datetime_columns", []):
        if row[column] and not _valid_iso_datetime(row[column]):
            errors.append(f"invalid_datetime:{column}")
    if file_key == "responsibility_dataset":
        try:
            choices = json.loads(row["choices_json"])
        except json.JSONDecodeError:
            choices = None
        if row["question_format"] == "객관식 QA형":
            if not isinstance(choices, list) or not choices or not all(
                isinstance(choice, dict)
                and set(choice) == {"group", "text"}
                and choice["group"]
                and choice["text"]
                for choice in choices
            ):
                errors.append("invalid_service_choices")
        elif row["question_format"] == "A/B 비교형":
            valid_pairwise = (
                isinstance(choices, list)
                and len(choices) == 2
                and all(
                    isinstance(choice, dict)
                    and set(choice) == {"group", "text"}
                    and choice["group"]
                    and choice["text"]
                    for choice in choices
                )
            )
            valid_rubric = choices == []
            if not (valid_pairwise or valid_rubric):
                errors.append("invalid_service_choices")
        elif choices is not None and choices != []:
            errors.append("non_choice_format_has_choices")
    if file_key == "human_review":
        judgments = [
            row[column]
            for column in (
                "naturalness",
                "category_fit",
                "answer_validity",
                "service_applicability",
            )
        ]
        status = row["dataset_review_status"]
        try:
            issues = json.loads(row["issue_codes_json"])
        except json.JSONDecodeError:
            issues = []
        proposals = [
            row["proposed_context"],
            row["proposed_question"],
            row["proposed_choices_json"],
            row["proposed_reference_answer"],
        ]
        if status == "accepted" and (judgments != ["pass"] * 4 or issues):
            errors.append("accepted_review_requirements_not_met")
        if status == "accepted" and any(proposals):
            errors.append("accepted_review_has_proposal")
        if status != "accepted" and any(value in {"fail", "uncertain"} for value in judgments):
            if not issues and not row["reviewer_notes"]:
                errors.append("nonaccepted_review_requires_issue_or_note")
        if row["proposed_choices_json"]:
            try:
                proposed_choices = json.loads(row["proposed_choices_json"])
            except json.JSONDecodeError:
                proposed_choices = None
            if isinstance(proposed_choices, list):
                proposed_texts = [
                    choice.get("text") if isinstance(choice, dict) else choice
                    for choice in proposed_choices
                ]
                if row["proposed_reference_answer"] not in proposed_texts:
                    errors.append("proposed_answer_not_in_proposed_choices")
    return errors


def validate_rows(
    contract: dict[str, Any], file_key: str, rows: list[dict[str, str]]
) -> list[str]:
    errors: list[str] = []
    unique_key = contract["files"][file_key]["unique_key"]
    seen: set[tuple[str, ...]] = set()
    for row_number, row in enumerate(rows, 2):
        for error in validate_row(contract, file_key, row):
            errors.append(f"row_{row_number}:{error}")
        key = tuple(row.get(column, "") for column in unique_key)
        if key in seen:
            errors.append(f"row_{row_number}:duplicate_key:{'|'.join(key)}")
        seen.add(key)
    return errors


def read_contract_csv(
    path: Path, contract: dict[str, Any], file_key: str
) -> list[dict[str, str]]:
    with path.open("r", encoding=contract["encoding"], newline="") as handle:
        reader = csv.DictReader(handle, delimiter=contract["delimiter"])
        header_errors = validate_header(contract, file_key, reader.fieldnames or [])
        if header_errors:
            raise ValueError(";".join(header_errors))
        return [dict(row) for row in reader]


def validate_cross_file_relationships(
    service_rows: list[dict[str, str]],
    review_rows: list[dict[str, str]],
    trace_rows: list[dict[str, str]],
) -> list[str]:
    errors: list[str] = []
    service_ids = {row["item_id"] for row in service_rows}
    review_ids = {row["item_id"] for row in review_rows}
    trace_by_item: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in trace_rows:
        trace_by_item[row["item_id"]].append(row)
    trace_ids = set(trace_by_item)
    for item_id in sorted(service_ids - trace_ids):
        errors.append(f"service_item_missing_trace:{item_id}")
    for item_id in sorted(review_ids - trace_ids):
        errors.append(f"review_item_missing_trace:{item_id}")
    for item_id, item_rows in trace_by_item.items():
        primary_count = sum(row["is_primary_source"].lower() == "true" for row in item_rows)
        if primary_count != 1:
            errors.append(f"primary_source_count:{item_id}:{primary_count}")
    for item_id in sorted(service_ids & trace_ids):
        statuses = {row["dataset_review_status"] for row in trace_by_item[item_id]}
        if not statuses <= {"accepted", "auto_accepted"}:
            errors.append(f"service_item_not_accepted:{item_id}")
    return errors


def editable_review_columns(contract: dict[str, Any]) -> list[str]:
    return list(contract["files"]["human_review"]["editable_columns"])


def contract_summary(contract: dict[str, Any]) -> dict[str, Any]:
    return {
        file_key: {
            "filename": specification["filename"],
            "column_count": len(specification["columns"]),
            "unique_key": specification["unique_key"],
        }
        for file_key, specification in contract["files"].items()
    }
