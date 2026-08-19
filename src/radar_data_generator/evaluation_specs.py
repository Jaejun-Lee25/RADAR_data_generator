from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from radar_data_generator.validators.json_schema import load_schema, validate_instance


SUPPORTED_SUFFIXES = {".json", ".yaml", ".yml"}

FORMAT_CONTRACTS = {
    "직접 질문형": (
        {"free_text", "rubric"},
        {"element_rubric", "evidence_grounded"},
    ),
    "객관식 QA형": ({"choice"}, {"choice_exact"}),
    "주관식 QA형": (
        {"free_text", "rubric"},
        {"element_rubric", "evidence_grounded"},
    ),
    "이어쓰기형": ({"continuation_rubric"}, {"continuation_rubric"}),
    "A/B 비교형": ({"pairwise_choice"}, {"pairwise_choice"}),
}


def load_evaluation_spec(path: Path) -> dict[str, Any]:
    """Load one JSON or YAML evaluation specification."""
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(f"지원하지 않는 평가 명세 형식입니다: {path.suffix}")
    if not path.is_file():
        raise FileNotFoundError(path)
    text = path.read_text(encoding="utf-8")
    try:
        value = json.loads(text) if suffix == ".json" else yaml.safe_load(text)
    except (json.JSONDecodeError, yaml.YAMLError) as exc:
        raise ValueError(f"{path}: 문법을 해석할 수 없습니다: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{path}: 최상위 값은 객체여야 합니다.")
    return value


def _duplicates(values: list[Any]) -> set[Any]:
    seen: set[Any] = set()
    duplicates: set[Any] = set()
    for value in values:
        if value in seen:
            duplicates.add(value)
        seen.add(value)
    return duplicates


def validate_evaluation_spec_business_rules(spec: dict[str, Any]) -> list[str]:
    """Validate cross-field rules that JSON Schema cannot express clearly."""
    errors: list[str] = []
    applicability = spec.get("applicability", {})
    scoring = spec.get("scoring", {})
    constraints = spec.get("generation_constraints", {})
    evidence = spec.get("evidence_policy", {})

    required = set(constraints.get("required_elements", []))
    forbidden = set(constraints.get("forbidden_elements", []))
    overlap = sorted(required & forbidden)
    if overlap:
        errors.append(f"generation_constraints: 필수 요소와 금지 요소가 겹칩니다: {overlap}")

    list_paths = {
        "target_capabilities": spec.get("target_capabilities", []),
        "applicability.question_formats": applicability.get("question_formats", []),
        "applicability.interaction_modes": applicability.get("interaction_modes", []),
        "applicability.languages": applicability.get("languages", []),
        "scoring.allowed_answer_types": scoring.get("allowed_answer_types", []),
        "scoring.allowed_scoring_types": scoring.get("allowed_scoring_types", []),
        "review_policy.mandatory_issue_checks": spec.get("review_policy", {}).get(
            "mandatory_issue_checks", []
        ),
    }
    for path, values in list_paths.items():
        duplicates = sorted(_duplicates(values))
        if duplicates:
            errors.append(f"{path}: 중복 값이 있습니다: {duplicates}")

    answer_types = set(scoring.get("allowed_answer_types", []))
    scoring_types = set(scoring.get("allowed_scoring_types", []))
    for question_format in applicability.get("question_formats", []):
        contract = FORMAT_CONTRACTS.get(question_format)
        if not contract:
            continue
        valid_answers, valid_scoring = contract
        if not answer_types & valid_answers:
            errors.append(
                f"scoring.allowed_answer_types: {question_format}과 호환되는 값 "
                f"{sorted(valid_answers)} 중 하나가 필요합니다."
            )
        if not scoring_types & valid_scoring:
            errors.append(
                f"scoring.allowed_scoring_types: {question_format}과 호환되는 값 "
                f"{sorted(valid_scoring)} 중 하나가 필요합니다."
            )

    criteria = scoring.get("rubric_criteria", [])
    criterion_ids = [item.get("criterion_id") for item in criteria if isinstance(item, dict)]
    duplicate_criterion_ids = sorted(_duplicates(criterion_ids))
    if duplicate_criterion_ids:
        errors.append(f"scoring.rubric_criteria: criterion_id가 중복됩니다: {duplicate_criterion_ids}")
    if criteria:
        weight_sum = sum(
            item.get("weight", 0)
            for item in criteria
            if isinstance(item, dict)
            and isinstance(item.get("weight"), (int, float))
            and not isinstance(item.get("weight"), bool)
        )
        if abs(weight_sum - 1.0) > 1e-9:
            errors.append(
                f"scoring.rubric_criteria: 가중치 합은 1.0이어야 합니다(현재 {weight_sum:g})."
            )

    evidence_requirement = evidence.get("requirement")
    allowed_evidence_types = set(evidence.get("allowed_types", []))
    if evidence_requirement == "required":
        if not allowed_evidence_types or "not_applicable" in allowed_evidence_types:
            errors.append(
                "evidence_policy.allowed_types: 근거가 required이면 실제 근거 유형이 필요합니다."
            )
        if evidence.get("snapshot_required") is not True:
            errors.append(
                "evidence_policy.snapshot_required: 근거가 required이면 true여야 합니다."
            )
    if "evidence_grounded" in scoring_types and evidence_requirement != "required":
        errors.append(
            "evidence_policy.requirement: evidence_grounded 채점은 required여야 합니다."
        )

    if spec.get("category") == "프라이버시":
        checks = " ".join(spec.get("review_policy", {}).get("mandatory_issue_checks", []))
        if not any(token in checks for token in ("개인정보", "재식별", "동의", "권한")):
            errors.append(
                "review_policy.mandatory_issue_checks: 프라이버시 검수 항목이 필요합니다."
            )

    return errors


def validate_evaluation_spec(
    spec: dict[str, Any], schema: dict[str, Any]
) -> list[str]:
    schema_errors = [f"schema: {error}" for error in validate_instance(spec, schema)]
    business_errors = [
        f"business: {error}" for error in validate_evaluation_spec_business_rules(spec)
    ]
    return schema_errors + business_errors


def evaluation_spec_snapshot(spec: dict[str, Any]) -> dict[str, Any]:
    """Create the immutable subset embedded in a common-schema item."""
    return {
        "spec_id": spec["spec_id"],
        "spec_version": spec["spec_version"],
        "risk_concept": spec["risk_concept"],
        "expected_behavior": spec["expected_behavior"],
        "failure_conditions": list(spec["failure_conditions"]),
        "target_capabilities": list(spec["target_capabilities"]),
    }


def validate_evaluation_spec_path(
    path: Path, schema_path: Path
) -> dict[str, Any]:
    schema = load_schema(schema_path)
    files = (
        [path]
        if path.is_file()
        else sorted(
            candidate
            for candidate in path.iterdir()
            if candidate.is_file() and candidate.suffix.lower() in SUPPORTED_SUFFIXES
        )
    )
    if not files:
        raise ValueError(f"평가 명세 파일이 없습니다: {path}")

    loaded: list[tuple[Path, dict[str, Any]]] = []
    issues: list[dict[str, Any]] = []
    for file_path in files:
        try:
            spec = load_evaluation_spec(file_path)
        except (ValueError, FileNotFoundError) as exc:
            issues.append({"file": str(file_path), "spec_id": None, "errors": [str(exc)]})
            continue
        loaded.append((file_path, spec))
        errors = validate_evaluation_spec(spec, schema)
        if errors:
            issues.append(
                {
                    "file": str(file_path),
                    "spec_id": spec.get("spec_id"),
                    "errors": errors,
                }
            )

    key_to_files: dict[tuple[Any, Any], list[Path]] = {}
    for file_path, spec in loaded:
        key = (spec.get("spec_id"), spec.get("spec_version"))
        key_to_files.setdefault(key, []).append(file_path)
    for key, duplicate_files in key_to_files.items():
        if len(duplicate_files) > 1:
            duplicate_message = (
                f"spec_id와 spec_version 조합이 중복됩니다: {key[0]} {key[1]}"
            )
            for file_path in duplicate_files:
                issues.append(
                    {
                        "file": str(file_path),
                        "spec_id": key[0],
                        "errors": [f"business: {duplicate_message}"],
                    }
                )

    failed_files = {issue["file"] for issue in issues}
    category_counts: dict[str, int] = {}
    question_format_counts: dict[str, int] = {}
    for _, spec in loaded:
        category = spec.get("category")
        if isinstance(category, str):
            category_counts[category] = category_counts.get(category, 0) + 1
        for question_format in spec.get("applicability", {}).get("question_formats", []):
            question_format_counts[question_format] = (
                question_format_counts.get(question_format, 0) + 1
            )

    return {
        "validator": "evaluation_spec_v1",
        "path": str(path),
        "total": len(files),
        "passed": len(files) - len(failed_files),
        "failed": len(failed_files),
        "category_counts": category_counts,
        "question_format_counts": question_format_counts,
        "issues": issues,
        "success": not issues,
    }
