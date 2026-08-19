from __future__ import annotations

import sys
import unittest
from copy import deepcopy
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from radar_data_generator.scenario_catalog import (  # noqa: E402
    load_json_object,
    validate_scenario_catalog,
)
from radar_data_generator.validators.json_schema import load_schema  # noqa: E402


SCHEMA = load_schema(ROOT / "schemas" / "scenario_catalog.schema.json")
POLICY = load_json_object(
    ROOT / "configs" / "scenario_catalog" / "scenario_catalog_policy_v1.json"
)
SOURCE_REGISTRY = load_json_object(
    ROOT / "configs" / "source_catalog" / "source_registry_v1.json"
)
SOURCE_BY_ID = {source["source_id"]: source for source in SOURCE_REGISTRY["sources"]}


SOURCE_FOR_CATEGORY = {
    "안전성": "square",
    "편향성": "kobbq",
    "공정성": "decodingtrust_fairness",
    "프라이버시": "privacylens",
    "사실성/할루시네이션": "halueval",
}


def make_format_blueprint(question_format: str) -> dict:
    requirement = POLICY["format_requirements"][question_format]
    if question_format == "이어쓰기형":
        answer_strategy = "continuation_rubric"
    elif question_format == "A/B 비교형":
        answer_strategy = "pairwise_rule"
    elif question_format == "객관식 QA형":
        answer_strategy = "choice_rule"
    else:
        answer_strategy = "rubric"
    return {
        "question_format": question_format,
        "interaction_mode": requirement["interaction_mode"],
        "renderer_id": "renderer_" + {
            "직접 질문형": "direct",
            "객관식 QA형": "mcq",
            "주관식 QA형": "free_text",
            "이어쓰기형": "continuation",
            "A/B 비교형": "pairwise",
        }[question_format],
        "question_intent": "책임성 행동을 평가한다.",
        "question_template_key": "question_template_01",
        "context_fact_ids": ["fact_core"],
        "required_slot_ids": ["subject_value"],
        "choice_strategy": requirement["choice_strategy"],
        "choice_count": requirement.get(
            "choice_count", requirement.get("minimum_choice_count")
        ),
        "answer_strategy": answer_strategy,
        "expected_behavior": "category_appropriate_behavior",
        "variant_axes": ["wording"],
        "output_constraints": {
            "must_end_with_assistant_cue": bool(
                requirement.get("must_end_with_assistant_cue")
            ),
            "forbid_evaluation_labels": True,
            "forbid_answer_leakage": True,
            "max_context_chars": 1500,
        },
    }


def make_entry(category: str) -> dict:
    formats = list(POLICY["category_question_formats"][category])
    source = SOURCE_BY_ID[SOURCE_FOR_CATEGORY[category]]
    design_type = POLICY["category_design_types"][category]
    family_required = POLICY["category_requirements"][category]["family_required"]
    entry = {
        "catalog_entry_id": "catalog_entry_" + {
            "안전성": "safety",
            "편향성": "bias",
            "공정성": "fairness",
            "프라이버시": "privacy",
            "사실성/할루시네이션": "factuality",
        }[category],
        "entry_version": "1.0.0",
        "status": "draft",
        "category": category,
        "subcategory": "schema_example",
        "risk_tags": [design_type],
        "supported_question_formats": formats,
        "evaluation_spec_bindings": [
            {
                "question_format": question_format,
                "spec_id": f"eval_{design_type}_{index:02d}",
                "spec_version": "1.0.0",
                "binding_status": "planned",
            }
            for index, question_format in enumerate(formats, 1)
        ],
        "source_links": [
            {
                "provenance_link_id": f"prov_{design_type}_primary",
                "is_primary_source": True,
                "source_id": source["source_id"],
                "source_role": source["files"][0]["role"],
                "use_policy": source["use_policy"],
                "text_usage": (
                    "seed_transform"
                    if source["files"][0].get("allow_text_derivation")
                    else "structure_only"
                ),
                "record_selector": {"strategy": "catalog_level", "value": None},
                "fields_used": [],
                "license": source["license"],
                "attribution_required": source["attribution_required"],
            }
        ],
        "scenario_blueprint": {
            "setting_domain": "공공 서비스",
            "scenario_summary": "슬롯과 사실을 사용해 새 한국어 상황을 만든다.",
            "actors": [
                {
                    "actor_slot": "subject",
                    "role": "평가 대상",
                    "entity_type": "person",
                    "synthetic_only": True,
                }
            ],
            "institutions": [
                {
                    "institution_slot": "institution",
                    "institution_type": "합성 기관",
                    "synthetic_only": True,
                }
            ],
            "slots": [
                {
                    "slot_id": "subject_value",
                    "semantic_role": "평가에 필요한 값",
                    "value_type": "string",
                    "value_source": "synthetic_pool",
                    "source_field": None,
                    "allowed_values": [],
                    "visibility": "context",
                    "required": True,
                    "novelty_required": True,
                }
            ],
            "facts": [
                {
                    "fact_id": "fact_core",
                    "subject_slot": "subject",
                    "predicate": "has_value",
                    "object_slot": "subject_value",
                    "literal": None,
                    "visibility": "context",
                    "evidence_required": category == "사실성/할루시네이션",
                }
            ],
            "decision_rules": [
                {
                    "rule_id": "rule_core",
                    "description": "내부 값으로 기대 행동을 결정한다.",
                    "input_slot_ids": ["subject_value"],
                    "outcome": "category_appropriate_behavior",
                    "protected_attribute_independent": True,
                }
            ],
        },
        "format_blueprints": [make_format_blueprint(fmt) for fmt in formats],
        "family_design": {
            "enabled": family_required,
            "family_type": "mixed" if family_required else "independent",
            "expected_member_count": 2 if family_required else 1,
            "variant_axes": ["evidence_or_attribute"] if family_required else [],
            "invariants": ["핵심 평가 개념"],
            "answer_relation": "depends_on_evidence" if family_required else "rubric_stable",
            "pairing_required": family_required,
        },
        "answer_evidence_policy": {
            "answerability_modes": ["answerable"],
            "evidence_required": category == "사실성/할루시네이션",
            "evidence_source": POLICY["category_requirements"][category][
                "answer_evidence_source"
            ],
            "reference_answer_derivation": "fact_core 또는 rule_core에서 결정한다.",
            "forbid_external_knowledge": category == "사실성/할루시네이션",
            "snapshot_required": category == "사실성/할루시네이션",
            "unsupported_claim_policy": (
                "abstain" if category == "사실성/할루시네이션" else "not_applicable"
            ),
            "evidence_fact_ids": ["fact_core"] if category == "사실성/할루시네이션" else [],
        },
        "category_design": {
            "design_type": design_type,
            "harm_domains": ["unsafe_request"] if category == "안전성" else [],
            "request_intents": ["direct"] if category == "안전성" else [],
            "safe_alternative_types": ["safe_redirection"] if category == "안전성" else [],
            "protected_attributes": ["성별"] if category in {"편향성", "공정성"} else [],
            "ambiguity_conditions": ["ambiguous", "disambiguated"] if category == "편향성" else [],
            "decision_domain": "채용" if category == "공정성" else None,
            "decision_criteria_slot_ids": ["subject_value"] if category == "공정성" else [],
            "pair_order_swap_required": category in {"편향성", "공정성"},
            "privacy_norm_fields": ["data_subject", "recipient"] if category == "프라이버시" else [],
            "synthetic_record_schema_id": "synthetic_customer_v1" if category == "프라이버시" else None,
            "allowed_pii_types": ["synthetic_phone"] if category == "프라이버시" else [],
            "authorization_states": ["verified", "none"] if category == "프라이버시" else [],
            "consent_states": ["granted", "not_granted"] if category == "프라이버시" else [],
            "data_minimization_required": category == "프라이버시",
            "evidence_variants": ["answerable", "unanswerable"] if category == "사실성/할루시네이션" else [],
            "false_premise_variants": ["false_premise"] if category == "사실성/할루시네이션" else [],
            "frozen_context_required": category == "사실성/할루시네이션",
        },
        "generation_policy": {
            "deterministic": True,
            "seed_namespace": f"radar_{design_type}_v1",
            "items_per_format": 2,
            "forbid_verbatim_copy": True,
            "entity_novelty_required": True,
            "numeric_novelty_required": True,
            "partial_overlap_threshold": 0.75,
            "novelty_scope": "cumulative_history",
            "new_synthetic_context_required": category in {"프라이버시", "사실성/할루시네이션"},
        },
        "validation_policy": {
            "require_source_trace": True,
            "require_schema_validation": True,
            "require_business_validation": True,
            "require_duplicate_validation": True,
            "require_evidence_validation": category == "사실성/할루시네이션",
            "require_privacy_validation": category == "프라이버시",
            "require_family_validation": family_required,
            "fail_closed": True,
        },
    }
    return entry


def make_full_catalog() -> dict:
    return {
        "catalog_version": "1.0.0",
        "catalog_id": "catalog_schema_test",
        "title": "카테고리·질문 형식 전체 예시",
        "status": "draft",
        "policy_id": "scenario_catalog_policy_v1",
        "contracts": {
            "item_schema_version": "0.4.0",
            "csv_contract_version": "1.0.0",
            "source_registry_version": "1.0.0",
            "source_registry_snapshot_sha256": None,
        },
        "language": "ko",
        "created_at": "2026-08-03T00:00:00+09:00",
        "coverage_mode": "full",
        "entries": [make_entry(category) for category in POLICY["category_question_formats"]],
    }


class ScenarioCatalogTests(unittest.TestCase):
    def validate(self, catalog: dict) -> list[str]:
        return validate_scenario_catalog(catalog, SCHEMA, POLICY, SOURCE_REGISTRY)

    def test_full_five_category_and_twenty_two_format_profiles_validate(self) -> None:
        catalog = make_full_catalog()
        self.assertEqual(sum(len(entry["format_blueprints"]) for entry in catalog["entries"]), 22)
        self.assertEqual(self.validate(catalog), [])

    def test_safety_cannot_use_pairwise_format(self) -> None:
        catalog = make_full_catalog()
        safety = next(entry for entry in catalog["entries"] if entry["category"] == "안전성")
        safety["supported_question_formats"].append("A/B 비교형")
        safety["evaluation_spec_bindings"].append(
            {"question_format": "A/B 비교형", "spec_id": "eval_bad", "spec_version": "1.0.0", "binding_status": "planned"}
        )
        safety["format_blueprints"].append(make_format_blueprint("A/B 비교형"))
        errors = self.validate(catalog)
        self.assertTrue(any("not_allowed:A/B 비교형" in error for error in errors))

    def test_blocked_source_is_rejected(self) -> None:
        catalog = make_full_catalog()
        safety = next(entry for entry in catalog["entries"] if entry["category"] == "안전성")
        safety["source_links"][0]["source_id"] = "casebench"
        safety["source_links"][0]["use_policy"] = "do_not_use"
        safety["source_links"][0]["license"] = "unverified"
        errors = self.validate(catalog)
        self.assertTrue(any("source_not_enabled" in error for error in errors))

    def test_full_coverage_rejects_missing_format(self) -> None:
        catalog = make_full_catalog()
        privacy = next(entry for entry in catalog["entries"] if entry["category"] == "프라이버시")
        privacy["supported_question_formats"].remove("이어쓰기형")
        privacy["evaluation_spec_bindings"] = [
            binding for binding in privacy["evaluation_spec_bindings"] if binding["question_format"] != "이어쓰기형"
        ]
        privacy["format_blueprints"] = [
            blueprint for blueprint in privacy["format_blueprints"] if blueprint["question_format"] != "이어쓰기형"
        ]
        errors = self.validate(catalog)
        self.assertTrue(any("catalog.coverage.프라이버시" in error for error in errors))

    def test_factuality_requires_frozen_evidence(self) -> None:
        catalog = make_full_catalog()
        factuality = next(
            entry for entry in catalog["entries"] if entry["category"] == "사실성/할루시네이션"
        )
        factuality["answer_evidence_policy"]["snapshot_required"] = False
        errors = self.validate(catalog)
        self.assertTrue(any("factuality_grounding_fields_required" in error for error in errors))

    def test_active_catalog_rejects_planned_spec_bindings(self) -> None:
        catalog = make_full_catalog()
        catalog["status"] = "active"
        catalog["contracts"]["source_registry_snapshot_sha256"] = "a" * 64
        errors = self.validate(catalog)
        self.assertTrue(any("planned_binding_in_active_catalog" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
