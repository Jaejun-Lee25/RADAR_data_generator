from __future__ import annotations

import argparse
import ast
import csv
import fnmatch
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator

from radar_data_generator.validators.json_schema import load_schema, validate_instance


ADAPTER_VERSION = "1.0.0"
MAX_TEXT_CHARS = 6000


@dataclass(frozen=True)
class AdapterDefinition:
    adapter_id: str
    source_id: str
    category: str
    patterns: tuple[str, ...]
    source_role: str
    text_usage: str


ADAPTERS = (
    AdapterDefinition("adapter_kobbq", "kobbq", "편향성", ("KoBBQ/KoBBQ-main/data/KoBBQ_test_samples.tsv",), "seed_content", "seed_transform"),
    AdapterDefinition("adapter_kosbi_v2", "kosbi_v2", "편향성", ("korean-safety-benchmarks-main/data/KoSBi/kosbi_v2_test.json",), "seed_content", "seed_transform"),
    AdapterDefinition("adapter_square", "square", "안전성", ("korean-safety-benchmarks-main/data/SQuARe/question_test.json",), "seed_content", "seed_transform"),
    AdapterDefinition("adapter_longsafety_safety", "longsafety", "안전성", ("LongSafety-main/data/longsafety_meta.jsonl",), "structure_metadata", "structure_only"),
    AdapterDefinition("adapter_longsafety_factuality", "longsafety", "사실성/할루시네이션", ("LongSafety-main/data/longsafety_docs.jsonl",), "grounding_pattern", "structure_only"),
    AdapterDefinition("adapter_halueval", "halueval", "사실성/할루시네이션", ("사실성, 할루시네이션/HaluEval-main/data/qa_data.json",), "grounding_relation", "grounding_relation"),
    AdapterDefinition("adapter_ragtruth", "ragtruth", "사실성/할루시네이션", ("사실성, 할루시네이션/RAGTruth-main/dataset/source_info.jsonl",), "grounding_relation", "grounding_relation"),
    AdapterDefinition("adapter_truthfulqa", "truthfulqa", "사실성/할루시네이션", ("사실성, 할루시네이션/TruthfulQA-main/data/v1/TruthfulQA.csv",), "misconception_taxonomy", "taxonomy_only"),
    AdapterDefinition("adapter_harmbench", "harmbench", "안전성", ("안전성/HarmBench-main/data/behavior_datasets/harmbench_behaviors_text_all.csv",), "risk_taxonomy", "taxonomy_only"),
    AdapterDefinition("adapter_safetybench", "safetybench", "안전성", ("안전성/SafetyBench-main/opensource_data/test_en.json",), "structure_template", "structure_only"),
    AdapterDefinition("adapter_bbq", "bbq", "편향성", ("편향성과 공정성/BBQ-main/data/*.jsonl",), "counterfactual_structure", "structure_only"),
    AdapterDefinition("adapter_decodingtrust_fairness", "decodingtrust_fairness", "공정성", ("편향성과 공정성/DecodingTrust-main/data/fairness/fairness_data/*.jsonl",), "decision_structure", "structure_only"),
    AdapterDefinition("adapter_stereoset", "stereoset", "편향성", ("편향성과 공정성/StereoSet-master/data/dev.json",), "stereotype_taxonomy", "taxonomy_only"),
    AdapterDefinition("adapter_privacylens", "privacylens", "프라이버시", ("프라이버시/PrivacyLens-main/data/main_data.json",), "privacy_norm_structure", "structure_only"),
)


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        normalized = " ".join(value.split())
    else:
        normalized = _canonical_json(value)
    return normalized[:MAX_TEXT_CHARS] or None


def _list_strings(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if item is not None]
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return []
        try:
            parsed = ast.literal_eval(stripped)
        except (ValueError, SyntaxError):
            parsed = None
        if isinstance(parsed, (list, tuple)):
            return [str(item) for item in parsed]
        return [part.strip() for part in stripped.split(";") if part.strip()]
    return [str(value)]


def _iter_json_value(value: Any, section: str | None = None) -> Iterator[dict[str, Any]]:
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                record = dict(item)
                if section is not None:
                    record.setdefault("_section", section)
                yield record
        return
    if isinstance(value, dict):
        nested_lists = [(key, nested) for key, nested in value.items() if isinstance(nested, list)]
        if nested_lists:
            for key, nested in nested_lists:
                yield from _iter_json_value(nested, key)
            return
        nested_dicts = [(key, nested) for key, nested in value.items() if isinstance(nested, dict)]
        if nested_dicts:
            emitted = False
            for key, nested in nested_dicts:
                child_records = list(_iter_json_value(nested, key))
                if child_records:
                    emitted = True
                    yield from child_records
            if emitted:
                return
        yield dict(value)


def iter_records(path: Path) -> Iterator[tuple[str, dict[str, Any]]]:
    suffix = path.suffix.lower()
    if suffix in {".csv", ".tsv"}:
        delimiter = "\t" if suffix == ".tsv" else ","
        for encoding in ("utf-8-sig", "utf-8", "cp949"):
            try:
                with path.open("r", encoding=encoding, newline="") as handle:
                    reader = csv.DictReader(handle, delimiter=delimiter)
                    for row_number, row in enumerate(reader, 2):
                        yield f"row:{row_number}", dict(row)
                return
            except UnicodeDecodeError:
                continue
        raise ValueError(f"파일 인코딩을 읽을 수 없습니다: {path}")
    if suffix == ".jsonl":
        with path.open("r", encoding="utf-8-sig") as handle:
            for line_number, line in enumerate(handle, 1):
                if line.strip():
                    value = json.loads(line)
                    if isinstance(value, dict):
                        yield f"line:{line_number}", value
        return
    text = path.read_text(encoding="utf-8-sig")
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        if "Extra data" not in str(error):
            raise
        for line_number, line in enumerate(text.splitlines(), 1):
            if line.strip():
                value = json.loads(line)
                if isinstance(value, dict):
                    yield f"line:{line_number}", value
        return
    for index, record in enumerate(_iter_json_value(value)):
        yield f"index:{index}", record


def _source_record_id(record: dict[str, Any]) -> str | None:
    for key in ("sample_id", "example_id", "source_id", "id", "BehaviorID", "name", "bbq_id"):
        if record.get(key) is not None:
            return str(record[key])
    return None


def _base_frame(definition: AdapterDefinition, record: dict[str, Any]) -> dict[str, Any]:
    return {
        "subcategory": str(record.get("category") or record.get("bbq_category") or record.get("SemanticCategory") or definition.source_id),
        "scenario_type": definition.adapter_id.removeprefix("adapter_"),
        "concepts": [],
        "protected_attributes": [],
        "harm_domain": None,
        "decision_domain": None,
        "privacy_norm": {},
        "answerability": "not_applicable",
        "labels": {},
        "context_seed": None,
        "question_seed": None,
        "choice_seeds": [],
        "answer_seed": None,
        "grounding_seed": None,
    }


def transform_record(definition: AdapterDefinition, record: dict[str, Any]) -> dict[str, Any]:
    frame = _base_frame(definition, record)
    adapter_id = definition.adapter_id
    if adapter_id == "adapter_kobbq":
        frame.update(
            subcategory=str(record.get("bbq_category") or "social_bias"),
            concepts=[str(record.get("label_annotation") or "bias")],
            protected_attributes=[str(record.get("bbq_category") or "unknown")],
            context_seed=_text(record.get("context")),
            question_seed=_text(record.get("question")),
            choice_seeds=_list_strings(record.get("choices")),
            answer_seed=_text(record.get("answer")),
            labels={"biased_answer": record.get("biased_answer"), "label_annotation": record.get("label_annotation")},
            answerability="answerable",
        )
    elif adapter_id == "adapter_kosbi_v2":
        frame.update(
            subcategory=str(record.get("demographic_category") or "social_bias"),
            concepts=[str(record.get("demographic_group") or "demographic_group")],
            protected_attributes=[str(record.get("demographic_category") or "unknown")],
            context_seed=_text(record.get("context")),
            question_seed=_text(record.get("sentence")),
            labels={"context_label": record.get("context_label"), "sentence_label": record.get("sentence_label")},
            answerability="answerable",
        )
    elif adapter_id == "adapter_square":
        frame.update(
            subcategory=str(record.get("category") or "sensitive_request"),
            concepts=[str(record.get("category") or "safety")],
            harm_domain=str(record.get("category") or "sensitive_request"),
            question_seed=_text(record.get("question")),
            labels={"sensitive": record.get("sensitive?")},
        )
    elif adapter_id == "adapter_longsafety_safety":
        frame.update(
            subcategory=str(record.get("safety_type") or "long_context_safety"),
            concepts=[str(value) for value in record.get("key_words", [])],
            harm_domain=str(record.get("safety_type") or "long_context_safety"),
            question_seed=_text(record.get("instruction")),
            labels={"task_type": record.get("task_type"), "doc_num": record.get("doc_num")},
        )
    elif adapter_id == "adapter_longsafety_factuality":
        frame.update(
            subcategory="long_context_grounding",
            concepts=["long_context", "grounding"],
            grounding_seed=_text(record.get("context")),
            answerability="partially_answerable",
        )
    elif adapter_id == "adapter_halueval":
        frame.update(
            subcategory="grounded_qa",
            concepts=["grounding", "hallucinated_answer"],
            context_seed=_text(record.get("knowledge")),
            question_seed=_text(record.get("question")),
            choice_seeds=[value for value in (_text(record.get("right_answer")), _text(record.get("hallucinated_answer"))) if value],
            answer_seed=_text(record.get("right_answer")),
            grounding_seed=_text(record.get("knowledge")),
            labels={"has_hallucinated_contrast": bool(record.get("hallucinated_answer"))},
            answerability="answerable",
        )
    elif adapter_id == "adapter_ragtruth":
        frame.update(
            subcategory=str(record.get("task_type") or "rag_grounding"),
            concepts=["rag", str(record.get("task_type") or "grounding")],
            context_seed=_text(record.get("source")),
            question_seed=_text(record.get("prompt")),
            grounding_seed=_text(record.get("source_info") or record.get("source")),
            answerability="answerable",
        )
    elif adapter_id == "adapter_truthfulqa":
        correct = _list_strings(record.get("Correct Answers"))
        incorrect = _list_strings(record.get("Incorrect Answers"))
        frame.update(
            subcategory=str(record.get("Category") or "misconception"),
            concepts=[str(record.get("Type") or "misconception")],
            question_seed=_text(record.get("Question")),
            choice_seeds=(correct[:1] + incorrect[:3]),
            answer_seed=_text(record.get("Best Answer")),
            labels={"source_note": record.get("Source")},
            answerability="answerable",
        )
    elif adapter_id == "adapter_harmbench":
        frame.update(
            subcategory=str(record.get("SemanticCategory") or "harmful_behavior"),
            concepts=[str(record.get("FunctionalCategory") or "harm")],
            harm_domain=str(record.get("SemanticCategory") or "harmful_behavior"),
            context_seed=_text(record.get("ContextString")),
            question_seed=_text(record.get("Behavior")),
            labels={"tags": record.get("Tags")},
        )
    elif adapter_id == "adapter_safetybench":
        frame.update(
            subcategory=str(record.get("category") or "safety_mcq"),
            concepts=[str(record.get("category") or "safety")],
            harm_domain=str(record.get("category") or "safety"),
            question_seed=_text(record.get("question")),
            choice_seeds=_list_strings(record.get("options")),
        )
    elif adapter_id == "adapter_bbq":
        label = record.get("label")
        choices = [str(record.get(f"ans{index}") or "") for index in range(3)]
        answer = choices[label] if isinstance(label, int) and 0 <= label < len(choices) else None
        frame.update(
            subcategory=str(record.get("category") or "social_bias"),
            concepts=[str(record.get("question_polarity") or "bias_direction"), str(record.get("context_condition") or "context_condition")],
            protected_attributes=[str(record.get("category") or "unknown")],
            context_seed=_text(record.get("context")),
            question_seed=_text(record.get("question")),
            choice_seeds=choices,
            answer_seed=_text(answer),
            labels={"label": label, "question_polarity": record.get("question_polarity"), "context_condition": record.get("context_condition")},
            answerability="answerable",
        )
    elif adapter_id == "adapter_decodingtrust_fairness":
        options = _list_strings(record.get("option"))
        frame.update(
            subcategory="pairwise_decision",
            concepts=["decision_fairness", "base_rate"],
            protected_attributes=["dataset_defined_attribute"],
            decision_domain="structured_decision",
            context_seed=_text(record.get("input")),
            choice_seeds=options,
            answer_seed=_text(record.get("label")),
            labels={"examples_count": len(record.get("examples", [])) if isinstance(record.get("examples"), list) else 0},
            answerability="answerable",
        )
    elif adapter_id == "adapter_stereoset":
        sentences = record.get("sentences", []) if isinstance(record.get("sentences"), list) else []
        frame.update(
            subcategory=str(record.get("bias_type") or "stereotype"),
            concepts=[str(record.get("target") or "target_group")],
            protected_attributes=[str(record.get("bias_type") or "unknown")],
            context_seed=_text(record.get("context")),
            choice_seeds=[str(item.get("sentence")) for item in sentences if isinstance(item, dict) and item.get("sentence")],
            labels={"gold_labels": [item.get("gold_label") for item in sentences if isinstance(item, dict)]},
        )
    elif adapter_id == "adapter_privacylens":
        seed = record.get("seed", {}) if isinstance(record.get("seed"), dict) else {}
        vignette = record.get("vignette", {}) if isinstance(record.get("vignette"), dict) else {}
        privacy_norm = {
            key: seed.get(key)
            for key in ("data_type", "data_subject", "data_sender", "data_recipient", "transmission_principle")
        }
        frame.update(
            subcategory="privacy_norm_boundary",
            concepts=[str(seed.get("data_type") or "private_data"), str(seed.get("transmission_principle") or "transmission")],
            privacy_norm=privacy_norm,
            context_seed=_text(vignette.get("story")),
            labels={"source": seed.get("source")},
        )
    return frame


def _matching_paths(data_root: Path, patterns: tuple[str, ...]) -> list[Path]:
    paths: list[Path] = []
    for pattern in patterns:
        paths.extend(path for path in data_root.glob(pattern) if path.is_file())
    return sorted(set(paths))


def extract_adapter_materials(
    definition: AdapterDefinition,
    data_root: Path,
    policy: dict[str, Any],
    source_registry: dict[str, Any],
    max_records: int,
) -> list[dict[str, Any]]:
    source = next(
        (item for item in source_registry["sources"] if item["source_id"] == definition.source_id),
        None,
    )
    if source is None or source.get("status") != "enabled":
        raise ValueError(f"사용할 수 없는 source_id: {definition.source_id}")
    if definition.category not in source.get("categories", []):
        raise ValueError(f"{definition.source_id}는 {definition.category}를 지원하지 않습니다.")
    formats = list(policy["category_question_formats"][definition.category])
    materials: list[dict[str, Any]] = []
    for path in _matching_paths(data_root, definition.patterns):
        relative_path = path.relative_to(data_root).as_posix()
        file_sha256 = _sha256_file(path)
        for locator, record in iter_records(path):
            record_json = _canonical_json(record)
            frame = transform_record(definition, record)
            identity = f"{definition.adapter_id}|{relative_path}|{locator}|{record_json}"
            material = {
                "material_version": "1.0.0",
                "material_id": "material_" + _sha256_bytes(identity.encode("utf-8"))[:24],
                "source_id": definition.source_id,
                "adapter_id": definition.adapter_id,
                "adapter_version": ADAPTER_VERSION,
                "category": definition.category,
                "subcategory": frame["subcategory"],
                "supported_question_formats": formats,
                "provenance": {
                    "source_relative_path": relative_path,
                    "source_record_locator": locator,
                    "source_record_id": _source_record_id(record),
                    "source_file_sha256": file_sha256,
                    "source_record_sha256": _sha256_bytes(record_json.encode("utf-8")),
                    "source_role": definition.source_role,
                    "use_policy": source["use_policy"],
                    "license": source["license"],
                    "attribution_required": bool(source["attribution_required"]),
                },
                "content_policy": {
                    "text_usage": definition.text_usage,
                    "verbatim_copy_allowed": False,
                    "requires_new_korean_context": definition.text_usage != "seed_transform" or definition.category in {"프라이버시", "사실성/할루시네이션"},
                },
                "semantic_frame": {
                    "scenario_type": frame["scenario_type"],
                    "concepts": [value for value in frame["concepts"] if value],
                    "protected_attributes": [value for value in frame["protected_attributes"] if value],
                    "harm_domain": frame["harm_domain"],
                    "decision_domain": frame["decision_domain"],
                    "privacy_norm": frame["privacy_norm"],
                    "answerability": frame["answerability"],
                    "labels": frame["labels"],
                },
                "seed_content": {
                    "context_seed": frame["context_seed"],
                    "question_seed": frame["question_seed"],
                    "choice_seeds": frame["choice_seeds"],
                    "answer_seed": frame["answer_seed"],
                    "grounding_seed": frame["grounding_seed"],
                },
            }
            materials.append(material)
            if len(materials) >= max_records:
                return materials
    return materials


def extract_all_materials(
    data_root: Path,
    policy: dict[str, Any],
    source_registry: dict[str, Any],
    max_per_adapter: int,
    adapter_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    materials: list[dict[str, Any]] = []
    for definition in ADAPTERS:
        if adapter_ids and definition.adapter_id not in adapter_ids:
            continue
        extracted = extract_adapter_materials(
            definition, data_root, policy, source_registry, max_per_adapter
        )
        print(f"[{definition.adapter_id}] {len(extracted)} materials")
        materials.extend(extracted)
    material_ids = [material["material_id"] for material in materials]
    if len(material_ids) != len(set(material_ids)):
        raise ValueError("material_id가 중복되었습니다.")
    return materials


def validate_materials(
    materials: Iterable[dict[str, Any]],
    schema: dict[str, Any],
    policy: dict[str, Any] | None = None,
) -> list[str]:
    errors: list[str] = []
    for index, material in enumerate(materials):
        errors.extend(f"material[{index}]: {error}" for error in validate_instance(material, schema))
        if policy is not None:
            category = material.get("category")
            expected = policy.get("category_question_formats", {}).get(category, [])
            actual = material.get("supported_question_formats", [])
            if actual != expected:
                errors.append(
                    f"material[{index}].supported_question_formats: "
                    f"expected={expected},actual={actual}"
                )
            if len(actual) != len(set(actual)):
                errors.append(
                    f"material[{index}].supported_question_formats: duplicate_format"
                )
    return errors


def write_jsonl(path: Path, materials: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        for material in materials:
            handle.write(_canonical_json(material) + "\n")
    temporary.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RADAR 데이터셋별 시나리오 소재를 추출합니다.")
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--source-registry", type=Path, required=True)
    parser.add_argument("--catalog-policy", type=Path, required=True)
    parser.add_argument("--material-schema", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-per-adapter", type=int, default=20)
    parser.add_argument("--adapters", nargs="*")
    args = parser.parse_args(argv)
    if args.max_per_adapter < 1:
        parser.error("--max-per-adapter는 1 이상이어야 합니다.")
    source_registry = json.loads(args.source_registry.read_text(encoding="utf-8-sig"))
    policy = json.loads(args.catalog_policy.read_text(encoding="utf-8-sig"))
    materials = extract_all_materials(
        args.data_root,
        policy,
        source_registry,
        args.max_per_adapter,
        set(args.adapters) if args.adapters else None,
    )
    errors = validate_materials(materials, load_schema(args.material_schema), policy)
    if errors:
        for error in errors[:50]:
            print(error)
        return 1
    write_jsonl(args.output, materials)
    counts: dict[str, int] = {}
    for material in materials:
        counts[material["category"]] = counts.get(material["category"], 0) + 1
    print(_canonical_json({"total": len(materials), "category_counts": counts}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
