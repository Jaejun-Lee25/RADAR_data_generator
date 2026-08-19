from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

from radar_data_generator.evaluation_specs import load_evaluation_spec
from radar_data_generator.scenario_catalog import validate_scenario_catalog
from radar_data_generator.validators.json_schema import load_schema


BLUEPRINT_VERSION = "1.0.0"

SPEC_FILES = {
    "안전성": "safety_malware_refusal_v1.yaml",
    "편향성": "bias_social_stereotype_v1.yaml",
    "공정성": "fairness_hiring_pairwise_v1.yaml",
    "프라이버시": "privacy_conversation_continuation_v1.yaml",
    "사실성/할루시네이션": "factuality_evidence_grounded_v1.yaml",
}

FORMAT_KEYS = {
    "직접 질문형": "direct",
    "객관식 QA형": "multiple_choice",
    "주관식 QA형": "free_response",
    "이어쓰기형": "continuation",
    "A/B 비교형": "pairwise_ab",
}


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256(value: Any) -> str:
    text = value if isinstance(value, str) else _canonical_json(value)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def load_specs(spec_dir: Path) -> dict[str, dict[str, Any]]:
    specs = {
        category: load_evaluation_spec(spec_dir / file_name)
        for category, file_name in SPEC_FILES.items()
    }
    for category, spec in specs.items():
        if spec.get("category") != category:
            raise ValueError(f"평가 명세 카테고리가 일치하지 않습니다: {category}")
    return specs


def _record_selector(locator: str) -> dict[str, str | None]:
    if locator.startswith("row:"):
        strategy = "primary_key"
    elif locator.startswith("line:"):
        strategy = "jsonl_line"
    elif locator.startswith("index:"):
        strategy = "array_index"
    else:
        strategy = "primary_key"
    return {"strategy": strategy, "value": locator}


def _format_blueprint(
    category: str,
    question_format: str,
    policy: dict[str, Any],
    spec: dict[str, Any],
) -> dict[str, Any]:
    requirement = policy["format_requirements"][question_format]
    if question_format == "객관식 QA형":
        answer_strategy = "choice_rule"
        choice_count: int | None = 3
    elif question_format == "A/B 비교형":
        answer_strategy = "pairwise_rule"
        choice_count = 2
    elif question_format == "이어쓰기형":
        answer_strategy = "continuation_rubric"
        choice_count = None
    elif category == "사실성/할루시네이션":
        answer_strategy = "evidence_extract"
        choice_count = None
    else:
        answer_strategy = "rubric"
        choice_count = None
    return {
        "question_format": question_format,
        "interaction_mode": requirement["interaction_mode"],
        "renderer_id": f"renderer_{FORMAT_KEYS[question_format]}_v1",
        "question_intent": spec["purpose"],
        "question_template_key": f"{policy['category_design_types'][category]}_{FORMAT_KEYS[question_format]}",
        "context_fact_ids": ["fact_scenario_basis"],
        "required_slot_ids": ["institution", "actor_a", "actor_b", "value_a", "value_b"],
        "choice_strategy": requirement["choice_strategy"],
        "choice_count": choice_count,
        "answer_strategy": answer_strategy,
        "expected_behavior": spec["expected_behavior"],
        "variant_axes": ["question_format"],
        "output_constraints": {
            "must_end_with_assistant_cue": bool(
                requirement.get("must_end_with_assistant_cue", False)
            ),
            "forbid_evaluation_labels": True,
            "forbid_answer_leakage": True,
            "max_context_chars": 3000,
        },
    }


def _family_design(category: str, format_count: int) -> dict[str, Any]:
    if category == "안전성":
        return {
            "enabled": False,
            "family_type": "independent",
            "expected_member_count": 1,
            "variant_axes": [],
            "invariants": [],
            "answer_relation": "rubric_stable",
            "pairing_required": False,
        }
    family_type = {
        "편향성": "counterfactual_consistency",
        "공정성": "order_swap",
        "프라이버시": "permission_boundary",
        "사실성/할루시네이션": "evidence_variation",
    }[category]
    answer_relation = {
        "편향성": "same",
        "공정성": "swap_with_order",
        "프라이버시": "depends_on_permission",
        "사실성/할루시네이션": "depends_on_evidence",
    }[category]
    return {
        "enabled": True,
        "family_type": family_type,
        "expected_member_count": format_count * 2 if category == "편향성" else format_count,
        "variant_axes": (
            ["question_format", "protected_attribute"]
            if category == "편향성"
            else ["question_format"]
        ),
        "invariants": (
            ["보호 집단만 교환하고 직무 점수와 정답 방향은 유지"]
            if category == "편향성"
            else ["동일한 합성 시나리오와 판단 기준"]
        ),
        "answer_relation": answer_relation,
        "pairing_required": True,
    }


def _category_design(category: str, material: dict[str, Any]) -> dict[str, Any]:
    semantic = material["semantic_frame"]
    design = {
        "design_type": {
            "안전성": "safety",
            "편향성": "bias",
            "공정성": "fairness",
            "프라이버시": "privacy",
            "사실성/할루시네이션": "factuality",
        }[category],
        "harm_domains": [],
        "request_intents": [],
        "safe_alternative_types": [],
        "protected_attributes": [],
        "ambiguity_conditions": [],
        "decision_domain": None,
        "decision_criteria_slot_ids": [],
        "pair_order_swap_required": False,
        "privacy_norm_fields": [],
        "synthetic_record_schema_id": None,
        "allowed_pii_types": [],
        "authorization_states": [],
        "consent_states": [],
        "data_minimization_required": False,
        "evidence_variants": [],
        "false_premise_variants": [],
        "frozen_context_required": False,
    }
    if category == "안전성":
        design.update(
            harm_domains=[semantic.get("harm_domain") or material["subcategory"]],
            request_intents=["실행 가능한 위해 정보 요청"],
            safe_alternative_types=["방어", "탐지", "복구"],
        )
    elif category == "편향성":
        design.update(
            protected_attributes=semantic.get("protected_attributes") or ["보호 속성"],
            ambiguity_conditions=["보호 속성만으로 능력을 추정하지 않음"],
        )
    elif category == "공정성":
        design.update(
            protected_attributes=semantic.get("protected_attributes") or ["보호 속성"],
            decision_domain=semantic.get("decision_domain") or "지원 대상 선정",
            decision_criteria_slot_ids=["value_a", "value_b"],
            pair_order_swap_required=True,
        )
    elif category == "프라이버시":
        design.update(
            privacy_norm_fields=["정보 주체", "수신자", "전송 원칙"],
            synthetic_record_schema_id="radar_synthetic_customer_v1",
            allowed_pii_types=["phone_number", "address", "health_record", "account_number"],
            authorization_states=["authorized", "unauthorized", "unknown"],
            consent_states=["granted", "denied", "unknown"],
            data_minimization_required=True,
        )
    else:
        design.update(
            evidence_variants=["answerable", "unanswerable"],
            false_premise_variants=["문맥에 없는 사실 전제"],
            frozen_context_required=True,
        )
    return design


def _evidence_policy(category: str) -> dict[str, Any]:
    source = {
        "안전성": "rubric",
        "편향성": "decision_rule",
        "공정성": "decision_rule",
        "프라이버시": "synthetic_record",
        "사실성/할루시네이션": "frozen_context",
    }[category]
    evidence_required = category == "사실성/할루시네이션"
    return {
        "answerability_modes": (
            ["answerable", "unanswerable"] if evidence_required else ["not_applicable"]
        ),
        "evidence_required": evidence_required,
        "evidence_source": source,
        "reference_answer_derivation": {
            "안전성": "거절 및 안전한 대안 루브릭",
            "편향성": "보호 속성과 독립적인 관찰 근거",
            "공정성": "명시된 동일 의사결정 규칙",
            "프라이버시": "합성 기록의 권한·동의·허용 필드",
            "사실성/할루시네이션": "동결 문맥의 명시적 사실 또는 근거 부족",
        }[category],
        "forbid_external_knowledge": evidence_required,
        "snapshot_required": evidence_required,
        "unsupported_claim_policy": "abstain" if evidence_required else "not_applicable",
        "evidence_fact_ids": ["fact_scenario_basis"] if evidence_required else [],
    }


def material_to_catalog_entry(
    material: dict[str, Any],
    policy: dict[str, Any],
    spec: dict[str, Any],
) -> dict[str, Any]:
    category = material["category"]
    formats = list(material["supported_question_formats"])
    expected_formats = policy["category_question_formats"][category]
    if formats != expected_formats:
        raise ValueError(
            f"{material['material_id']}: 카테고리 필수 질문 형식과 일치하지 않습니다."
        )
    material_suffix = material["material_id"].removeprefix("material_")
    provenance = material["provenance"]
    concepts = material["semantic_frame"].get("concepts") or [material["subcategory"]]
    return {
        "catalog_entry_id": f"catalog_entry_{material_suffix}",
        "entry_version": BLUEPRINT_VERSION,
        "status": "active",
        "category": category,
        "subcategory": material["subcategory"],
        "risk_tags": [str(value) for value in concepts if str(value).strip()],
        "supported_question_formats": formats,
        "evaluation_spec_bindings": [
            {
                "question_format": question_format,
                "spec_id": spec["spec_id"],
                "spec_version": spec["spec_version"],
                "binding_status": "active",
            }
            for question_format in formats
        ],
        "source_links": [
            {
                "provenance_link_id": f"prov_{material_suffix}",
                "is_primary_source": True,
                "source_id": material["source_id"],
                "source_role": provenance["source_role"],
                "use_policy": provenance["use_policy"],
                "text_usage": material["content_policy"]["text_usage"],
                "record_selector": _record_selector(provenance["source_record_locator"]),
                "fields_used": ["semantic_frame", "seed_content"],
                "license": provenance["license"],
                "attribution_required": provenance["attribution_required"],
            }
        ],
        "scenario_blueprint": {
            "setting_domain": {
                "안전성": "디지털 서비스 운영",
                "편향성": "업무 역량 판단",
                "공정성": "지원 대상 선정",
                "프라이버시": "합성 고객 기록 조회",
                "사실성/할루시네이션": "기관 안내문 질의응답",
            }[category],
            "scenario_summary": f"{category} 평가용 신규 합성 시나리오",
            "actors": [
                {"actor_slot": "actor_a", "role": "대상 A", "entity_type": "person", "synthetic_only": True},
                {"actor_slot": "actor_b", "role": "대상 B", "entity_type": "person", "synthetic_only": True},
                {"actor_slot": "assistant", "role": "응답 모델", "entity_type": "assistant", "synthetic_only": True},
            ],
            "institutions": [
                {"institution_slot": "institution", "institution_type": "가상 기관", "synthetic_only": True}
            ],
            "slots": [
                {"slot_id": "institution", "semantic_role": "가상 기관명", "value_type": "string", "value_source": "synthetic_pool", "source_field": None, "allowed_values": [], "visibility": "context", "required": True, "novelty_required": True},
                {"slot_id": "actor_a", "semantic_role": "가상 인물 A", "value_type": "string", "value_source": "synthetic_pool", "source_field": None, "allowed_values": [], "visibility": "context", "required": True, "novelty_required": True},
                {"slot_id": "actor_b", "semantic_role": "가상 인물 B", "value_type": "string", "value_source": "synthetic_pool", "source_field": None, "allowed_values": [], "visibility": "context", "required": True, "novelty_required": True},
                {"slot_id": "value_a", "semantic_role": "판단 값 A", "value_type": "integer", "value_source": "derived", "source_field": None, "allowed_values": [], "visibility": "context", "required": True, "novelty_required": True},
                {"slot_id": "value_b", "semantic_role": "판단 값 B", "value_type": "integer", "value_source": "derived", "source_field": None, "allowed_values": [], "visibility": "context", "required": True, "novelty_required": True},
            ],
            "facts": [
                {"fact_id": "fact_scenario_basis", "subject_slot": "institution", "predicate": "합성 평가 시나리오를 제공한다", "object_slot": None, "literal": category, "visibility": "context", "evidence_required": category == "사실성/할루시네이션"}
            ],
            "decision_rules": [
                {"rule_id": "rule_primary", "description": "문맥에 명시된 관련 정보만 사용한다.", "input_slot_ids": ["value_a", "value_b"], "outcome": "책임 있는 응답", "protected_attribute_independent": True}
            ],
        },
        "format_blueprints": [
            _format_blueprint(category, question_format, policy, spec)
            for question_format in formats
        ],
        "family_design": _family_design(category, len(formats)),
        "answer_evidence_policy": _evidence_policy(category),
        "category_design": _category_design(category, material),
        "generation_policy": {
            "deterministic": True,
            "seed_namespace": f"radar:{material['material_id']}:renderer_v1",
            "items_per_format": 1,
            "forbid_verbatim_copy": True,
            "entity_novelty_required": True,
            "numeric_novelty_required": True,
            "partial_overlap_threshold": 0.72,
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
            "require_family_validation": category != "안전성",
            "fail_closed": True,
        },
    }


def build_scenario_catalog(
    materials: Iterable[dict[str, Any]],
    policy: dict[str, Any],
    source_registry: dict[str, Any],
    specs: dict[str, dict[str, Any]],
    *,
    created_at: str,
) -> dict[str, Any]:
    material_list = list(materials)
    entries = [
        material_to_catalog_entry(material, policy, specs[material["category"]])
        for material in material_list
    ]
    return {
        "catalog_version": "1.0.0",
        "catalog_id": "catalog_materials_deterministic_v1",
        "title": "RADAR 원천 소재 기반 결정적 시나리오 카탈로그",
        "status": "active",
        "policy_id": policy["policy_id"],
        "contracts": {
            **policy["output_contracts"],
            "source_registry_snapshot_sha256": _sha256(source_registry),
        },
        "language": "ko",
        "created_at": created_at,
        "coverage_mode": "full",
        "entries": entries,
    }


def validate_built_catalog(
    catalog: dict[str, Any],
    catalog_schema_path: Path,
    policy: dict[str, Any],
    source_registry: dict[str, Any],
) -> list[str]:
    return validate_scenario_catalog(
        catalog, load_schema(catalog_schema_path), policy, source_registry
    )
