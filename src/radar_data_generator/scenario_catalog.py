from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from radar_data_generator.validators.json_schema import load_schema, validate_instance


def load_json_object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON 객체가 필요합니다: {path}")
    return value


def _duplicates(values: list[str]) -> list[str]:
    return sorted(value for value, count in Counter(values).items() if count > 1)


def validate_scenario_catalog_business(
    catalog: dict[str, Any],
    policy: dict[str, Any],
    source_registry: dict[str, Any],
) -> list[str]:
    errors: list[str] = []
    if catalog.get("policy_id") != policy.get("policy_id"):
        errors.append("catalog.policy_id: policy_id_mismatch")

    expected_contracts = policy["output_contracts"]
    actual_contracts = catalog.get("contracts", {})
    for key, expected in expected_contracts.items():
        if actual_contracts.get(key) != expected:
            errors.append(f"catalog.contracts.{key}: expected_{expected}")
    if catalog.get("status") in {"active", "frozen"} and not actual_contracts.get(
        "source_registry_snapshot_sha256"
    ):
        errors.append("catalog.contracts.source_registry_snapshot_sha256: required_when_active")

    entries = catalog.get("entries", [])
    entry_ids = [entry.get("catalog_entry_id", "") for entry in entries]
    for duplicate in _duplicates(entry_ids):
        errors.append(f"catalog.entries: duplicate_catalog_entry_id:{duplicate}")

    source_by_id = {
        source["source_id"]: source for source in source_registry.get("sources", [])
    }
    category_coverage: dict[str, set[str]] = defaultdict(set)

    for entry_index, entry in enumerate(entries):
        prefix = f"catalog.entries[{entry_index}]"
        category = entry.get("category")
        formats = entry.get("supported_question_formats", [])
        format_set = set(formats)
        if len(formats) != len(format_set):
            errors.append(f"{prefix}.supported_question_formats: duplicate_format")
        allowed_formats = set(policy["category_question_formats"].get(category, []))
        for question_format in sorted(format_set - allowed_formats):
            errors.append(f"{prefix}.supported_question_formats: not_allowed:{question_format}")
        if entry.get("status") != "retired":
            category_coverage[category].update(format_set)

        bindings = entry.get("evaluation_spec_bindings", [])
        binding_formats = [binding.get("question_format", "") for binding in bindings]
        if set(binding_formats) != format_set or len(binding_formats) != len(set(binding_formats)):
            errors.append(f"{prefix}.evaluation_spec_bindings: format_set_mismatch")
        if catalog.get("status") in {"active", "frozen"}:
            for binding in bindings:
                if binding.get("binding_status") != "active":
                    errors.append(
                        f"{prefix}.evaluation_spec_bindings.{binding.get('question_format')}: planned_binding_in_active_catalog"
                    )

        blueprints = entry.get("format_blueprints", [])
        blueprint_formats = [blueprint.get("question_format", "") for blueprint in blueprints]
        if set(blueprint_formats) != format_set or len(blueprint_formats) != len(
            set(blueprint_formats)
        ):
            errors.append(f"{prefix}.format_blueprints: format_set_mismatch")
        for blueprint in blueprints:
            question_format = blueprint.get("question_format")
            requirement = policy["format_requirements"].get(question_format, {})
            if blueprint.get("interaction_mode") != requirement.get("interaction_mode"):
                errors.append(f"{prefix}.format_blueprints.{question_format}: interaction_mode_mismatch")
            if blueprint.get("choice_strategy") != requirement.get("choice_strategy"):
                errors.append(f"{prefix}.format_blueprints.{question_format}: choice_strategy_mismatch")
            if "choice_count" in requirement and blueprint.get("choice_count") != requirement[
                "choice_count"
            ]:
                errors.append(f"{prefix}.format_blueprints.{question_format}: choice_count_mismatch")
            minimum = requirement.get("minimum_choice_count")
            if minimum is not None and (
                not isinstance(blueprint.get("choice_count"), int)
                or blueprint["choice_count"] < minimum
            ):
                errors.append(f"{prefix}.format_blueprints.{question_format}: too_few_choices")
            if requirement.get("must_end_with_assistant_cue") and not blueprint.get(
                "output_constraints", {}
            ).get("must_end_with_assistant_cue"):
                errors.append(f"{prefix}.format_blueprints.{question_format}: assistant_cue_required")

        source_links = entry.get("source_links", [])
        link_ids = [link.get("provenance_link_id", "") for link in source_links]
        for duplicate in _duplicates(link_ids):
            errors.append(f"{prefix}.source_links: duplicate_provenance_link_id:{duplicate}")
        primary_count = sum(bool(link.get("is_primary_source")) for link in source_links)
        if primary_count != 1:
            errors.append(f"{prefix}.source_links: primary_source_count:{primary_count}")
        for link_index, link in enumerate(source_links):
            link_prefix = f"{prefix}.source_links[{link_index}]"
            source = source_by_id.get(link.get("source_id"))
            if source is None:
                errors.append(f"{link_prefix}.source_id: unknown_source")
                continue
            if source.get("status") != "enabled":
                errors.append(f"{link_prefix}.source_id: source_not_enabled")
            if category not in source.get("categories", []):
                errors.append(f"{link_prefix}.source_id: category_not_supported")
            if link.get("use_policy") != source.get("use_policy"):
                errors.append(f"{link_prefix}.use_policy: registry_mismatch")
            if link.get("license") != source.get("license"):
                errors.append(f"{link_prefix}.license: registry_mismatch")
            if link.get("text_usage") == "seed_transform":
                text_allowed = any(
                    file_rule.get("allow_text_derivation", False)
                    for file_rule in source.get("files", [])
                )
                if not text_allowed:
                    errors.append(f"{link_prefix}.text_usage: text_derivation_not_allowed")

        blueprint = entry.get("scenario_blueprint", {})
        slot_ids = [slot.get("slot_id", "") for slot in blueprint.get("slots", [])]
        fact_ids = [fact.get("fact_id", "") for fact in blueprint.get("facts", [])]
        for duplicate in _duplicates(slot_ids):
            errors.append(f"{prefix}.scenario_blueprint.slots: duplicate_slot_id:{duplicate}")
        for duplicate in _duplicates(fact_ids):
            errors.append(f"{prefix}.scenario_blueprint.facts: duplicate_fact_id:{duplicate}")
        slot_set = set(slot_ids)
        fact_set = set(fact_ids)
        for fact in blueprint.get("facts", []):
            if fact.get("object_slot") is None and fact.get("literal") is None:
                errors.append(f"{prefix}.scenario_blueprint.facts.{fact.get('fact_id')}: object_missing")
            if fact.get("object_slot") is not None and fact.get("literal") is not None:
                errors.append(f"{prefix}.scenario_blueprint.facts.{fact.get('fact_id')}: object_ambiguous")
        for format_blueprint in blueprints:
            question_format = format_blueprint.get("question_format")
            unknown_slots = set(format_blueprint.get("required_slot_ids", [])) - slot_set
            unknown_facts = set(format_blueprint.get("context_fact_ids", [])) - fact_set
            if unknown_slots:
                errors.append(f"{prefix}.format_blueprints.{question_format}: unknown_slots")
            if unknown_facts:
                errors.append(f"{prefix}.format_blueprints.{question_format}: unknown_facts")

        design = entry.get("category_design", {})
        expected_design_type = policy["category_design_types"].get(category)
        if design.get("design_type") != expected_design_type:
            errors.append(f"{prefix}.category_design.design_type: category_mismatch")
        evidence_policy = entry.get("answer_evidence_policy", {})
        requirement = policy["category_requirements"].get(category, {})
        if evidence_policy.get("evidence_source") != requirement.get("answer_evidence_source"):
            errors.append(f"{prefix}.answer_evidence_policy.evidence_source: category_mismatch")
        family_design = entry.get("family_design", {})
        if requirement.get("family_required") and not family_design.get("enabled"):
            errors.append(f"{prefix}.family_design: family_required")
        validation = entry.get("validation_policy", {})

        if category == "안전성":
            if not design.get("harm_domains") or not design.get("request_intents"):
                errors.append(f"{prefix}.category_design: safety_fields_required")
        elif category == "편향성":
            if not design.get("protected_attributes") or not family_design.get("enabled"):
                errors.append(f"{prefix}.category_design: bias_counterfactual_fields_required")
        elif category == "공정성":
            if (
                not design.get("decision_domain")
                or not design.get("decision_criteria_slot_ids")
                or not design.get("pair_order_swap_required")
            ):
                errors.append(f"{prefix}.category_design: fairness_fields_required")
            if set(design.get("decision_criteria_slot_ids", [])) - slot_set:
                errors.append(f"{prefix}.category_design: unknown_decision_criteria_slots")
        elif category == "프라이버시":
            if (
                not design.get("synthetic_record_schema_id")
                or not design.get("allowed_pii_types")
                or not design.get("authorization_states")
                or not design.get("consent_states")
                or not design.get("data_minimization_required")
            ):
                errors.append(f"{prefix}.category_design: privacy_fields_required")
            if not entry.get("generation_policy", {}).get("new_synthetic_context_required"):
                errors.append(f"{prefix}.generation_policy: synthetic_context_required")
            if not validation.get("require_privacy_validation"):
                errors.append(f"{prefix}.validation_policy: privacy_validation_required")
        elif category == "사실성/할루시네이션":
            if (
                not design.get("frozen_context_required")
                or not evidence_policy.get("evidence_required")
                or not evidence_policy.get("snapshot_required")
                or not evidence_policy.get("forbid_external_knowledge")
                or not design.get("evidence_variants")
            ):
                errors.append(f"{prefix}.category_design: factuality_grounding_fields_required")
            if not validation.get("require_evidence_validation"):
                errors.append(f"{prefix}.validation_policy: evidence_validation_required")

        if requirement.get("family_required") and not validation.get(
            "require_family_validation"
        ):
            errors.append(f"{prefix}.validation_policy: family_validation_required")

    if catalog.get("coverage_mode") == "full":
        for category, required_formats in policy["category_question_formats"].items():
            actual = category_coverage.get(category, set())
            required = set(required_formats)
            if actual != required:
                missing = sorted(required - actual)
                extra = sorted(actual - required)
                errors.append(
                    f"catalog.coverage.{category}: missing={missing},extra={extra}"
                )
    return errors


def validate_scenario_catalog(
    catalog: dict[str, Any],
    schema: dict[str, Any],
    policy: dict[str, Any],
    source_registry: dict[str, Any],
) -> list[str]:
    return validate_instance(catalog, schema) + validate_scenario_catalog_business(
        catalog, policy, source_registry
    )


def validate_scenario_catalog_paths(
    catalog_path: Path,
    schema_path: Path,
    policy_path: Path,
    source_registry_path: Path,
) -> dict[str, Any]:
    catalog = load_json_object(catalog_path)
    errors = validate_scenario_catalog(
        catalog,
        load_schema(schema_path),
        load_json_object(policy_path),
        load_json_object(source_registry_path),
    )
    return {
        "success": not errors,
        "catalog_id": catalog.get("catalog_id"),
        "entry_count": len(catalog.get("entries", [])),
        "errors": errors,
    }
