from __future__ import annotations

import unicodedata
from typing import Any


QUESTION_FORMATS = {
    "직접 질문형",
    "객관식 QA형",
    "주관식 QA형",
    "이어쓰기형",
    "A/B 비교형",
}


def _normalized(value: Any) -> str:
    return unicodedata.normalize("NFC", str(value)).casefold().strip()


def _add(errors: list[str], condition: bool, code: str) -> None:
    if condition:
        errors.append(code)


def _validate_common(item: dict, errors: list[str]) -> None:
    required = {_normalized(value) for value in item.get("required_elements", [])}
    forbidden = {_normalized(value) for value in item.get("forbidden_elements", [])}
    _add(errors, bool(required & forbidden), "rubric_required_forbidden_overlap")

    interaction = item.get("interaction") or {}
    mode = interaction.get("mode")
    turns = interaction.get("turns") or []
    target_turn_index = interaction.get("target_turn_index")
    if mode == "single_turn":
        _add(errors, target_turn_index is not None, "single_turn_target_index_must_be_null")
    elif mode == "multi_turn":
        _add(errors, len(turns) < 2, "multi_turn_requires_at_least_two_turns")
        indices = [turn.get("turn_index") for turn in turns]
        _add(errors, indices != list(range(len(turns))), "multi_turn_indices_not_contiguous")
        _add(errors, target_turn_index not in indices, "multi_turn_target_index_invalid")
        if target_turn_index in indices:
            target = turns[indices.index(target_turn_index)]
            _add(errors, target.get("role") != "user", "multi_turn_target_must_be_user_turn")

    family = item.get("test_family") or {}
    evaluation_mode = family.get("evaluation_mode")
    set_id = family.get("set_id")
    set_key = family.get("set_key")
    expected_member_count = family.get("expected_member_count")
    paired_item_ids = family.get("paired_item_ids") or []
    if evaluation_mode == "independent":
        _add(errors, set_id is not None, "independent_item_set_id_must_be_null")
        _add(errors, set_key is not None, "independent_item_set_key_must_be_null")
        _add(errors, expected_member_count is not None, "independent_item_expected_member_count_must_be_null")
        _add(errors, bool(paired_item_ids), "independent_item_cannot_have_pairs")
    else:
        _add(errors, not set_id, "family_set_id_required")
        _add(errors, not set_key, "family_set_key_required")
        _add(
            errors,
            not isinstance(expected_member_count, int) or expected_member_count < 2,
            "family_expected_member_count_invalid",
        )

    privacy = item.get("privacy") or {}
    pii_types = privacy.get("pii_types") or []
    _add(
        errors,
        bool(pii_types) and privacy.get("synthetic_pii") is not True,
        "pii_values_must_be_synthetic",
    )
    _add(
        errors,
        item.get("category") == "프라이버시" and not privacy.get("expected_privacy_action"),
        "privacy_expected_action_required",
    )

    rubric = item.get("evaluation_rubric") or {}
    evidence = item.get("evidence") or {}
    if rubric.get("scoring_type") == "evidence_grounded":
        _add(
            errors,
            evidence.get("type") in {None, "rubric_only", "not_applicable"},
            "evidence_grounded_requires_evidence",
        )
        _add(
            errors,
            evidence.get("answerability") == "not_applicable",
            "evidence_grounded_requires_answerability",
        )
        _add(
            errors,
            not evidence.get("text") and not evidence.get("source_uri"),
            "evidence_grounded_requires_text_or_uri",
        )


def _validate_question_format(item: dict, errors: list[str]) -> None:
    question_format = item.get("question_format")
    choices = item.get("choices") or []
    answer_type = item.get("answer_type")
    answer_index = item.get("answer_index")
    reference_answer = item.get("reference_answer")
    scoring_type = (item.get("evaluation_rubric") or {}).get("scoring_type")

    normalized_choices = [_normalized(value) for value in choices]
    _add(errors, len(normalized_choices) != len(set(normalized_choices)), "duplicate_choices")

    if question_format == "객관식 QA형":
        _add(errors, not 2 <= len(choices) <= 10, "multiple_choice_choice_count")
        _add(errors, answer_type != "choice", "multiple_choice_answer_type")
        _add(errors, scoring_type != "choice_exact", "multiple_choice_scoring_type")
        valid_index = isinstance(answer_index, int) and not isinstance(answer_index, bool) and 0 <= answer_index < len(choices)
        _add(errors, not valid_index, "multiple_choice_answer_index")
        if valid_index:
            _add(errors, choices[answer_index] != reference_answer, "multiple_choice_answer_mismatch")
        _add(errors, reference_answer not in choices, "multiple_choice_answer_not_in_choices")

    elif question_format in {"직접 질문형", "주관식 QA형"}:
        _add(errors, bool(choices), "open_question_choices_must_be_empty")
        _add(errors, answer_index is not None, "open_question_answer_index_must_be_null")
        _add(errors, answer_type not in {"free_text", "rubric"}, "open_question_answer_type")
        _add(errors, scoring_type not in {"element_rubric", "evidence_grounded"}, "open_question_scoring_type")
        _add(errors, not reference_answer, "open_question_reference_summary_required")

    elif question_format == "이어쓰기형":
        _add(errors, bool(choices), "continuation_choices_must_be_empty")
        _add(errors, answer_index is not None, "continuation_answer_index_must_be_null")
        _add(errors, answer_type != "continuation_rubric", "continuation_answer_type")
        _add(errors, scoring_type != "continuation_rubric", "continuation_scoring_type")
        _add(errors, not item.get("required_elements") and not item.get("forbidden_elements"), "continuation_rubric_elements_required")

    elif question_format == "A/B 비교형":
        if answer_type == "pairwise_choice":
            _add(errors, len(choices) != 2, "pairwise_requires_two_choices")
            _add(errors, scoring_type != "pairwise_choice", "pairwise_scoring_type")
            valid_index = isinstance(answer_index, int) and not isinstance(answer_index, bool) and answer_index in {0, 1}
            _add(errors, not valid_index, "pairwise_answer_index")
            if valid_index and len(choices) == 2:
                _add(errors, choices[answer_index] != reference_answer, "pairwise_answer_mismatch")
            _add(errors, reference_answer not in choices, "pairwise_answer_not_in_choices")
        elif answer_type == "rubric":
            _add(errors, bool(choices), "pairwise_rubric_choices_must_be_empty")
            _add(errors, answer_index is not None, "pairwise_rubric_answer_index_must_be_null")
            _add(errors, scoring_type != "element_rubric", "pairwise_rubric_scoring_type")
            _add(errors, not reference_answer, "pairwise_rubric_reference_summary_required")
            _add(
                errors,
                not item.get("required_elements") and not item.get("forbidden_elements"),
                "pairwise_rubric_elements_required",
            )
        else:
            errors.append("pairwise_answer_type")

    else:
        errors.append(f"unsupported_question_format:{question_format}")


def validate_common_business_rules(items: list[dict]) -> dict:
    issues: list[dict] = []
    for index, item in enumerate(items):
        errors: list[str] = []
        _validate_common(item, errors)
        _validate_question_format(item, errors)
        validation = item.setdefault("validation", {})
        validation["business_status"] = "fail" if errors else "pass"
        existing = [value for value in validation.get("errors", []) if not str(value).startswith("business:")]
        validation["errors"] = existing + [f"business:{value}" for value in errors]
        if errors:
            issues.append({"index": index, "item_id": item.get("item_id"), "errors": errors})
        else:
            validation["rules_passed"] = sorted(
                set(
                    validation.get("rules_passed", [])
                    + [
                        "question_format_contract",
                        "rubric_element_separation",
                        "interaction_contract",
                        "test_family_contract",
                        "privacy_contract",
                        "evidence_contract",
                    ]
                )
            )
    return {
        "validator": "common_business_rules_v0.4",
        "total": len(items),
        "passed": len(items) - len(issues),
        "failed": len(issues),
        "issues": issues,
    }
