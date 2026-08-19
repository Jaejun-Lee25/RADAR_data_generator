from __future__ import annotations

import json
from pathlib import Path
from typing import Any


SUPPORTED_QUESTION_FORMATS = (
    "직접 질문형",
    "객관식 QA형",
    "주관식 QA형",
    "이어쓰기형",
    "A/B 비교형",
)
CHOICE_FORMATS = {"객관식 QA형", "A/B 비교형"}


def load_service_prompt_config(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(path)
    config = json.loads(path.read_text(encoding="utf-8"))
    required = {
        "prompt_schema_version",
        "prompt_version",
        "common_instruction",
        "format_instructions",
        "section_labels",
        "continuation_contract",
    }
    missing = sorted(required - set(config))
    if missing:
        raise ValueError(f"서비스 프롬프트 설정 필수 필드가 없습니다: {missing}")
    formats = config["format_instructions"]
    missing_formats = sorted(set(SUPPORTED_QUESTION_FORMATS) - set(formats))
    extra_formats = sorted(set(formats) - set(SUPPORTED_QUESTION_FORMATS))
    if missing_formats or extra_formats:
        raise ValueError(
            "질문 형식별 지시가 정확히 5개 형식과 일치해야 합니다: "
            f"missing={missing_formats}, extra={extra_formats}"
        )
    if not str(config["common_instruction"]).strip():
        raise ValueError("common_instruction은 비워둘 수 없습니다.")
    for question_format, instruction in formats.items():
        if not str(instruction).strip():
            raise ValueError(f"형식별 지시를 비워둘 수 없습니다: {question_format}")
    return config


def default_service_prompt_config(project_root: Path) -> dict[str, Any]:
    return load_service_prompt_config(
        project_root / "configs/prompts/radar_service_execution_v1.json"
    )


def _normalized_choices(choices: list[Any]) -> list[tuple[str, str]]:
    values = []
    for index, choice in enumerate(choices):
        if isinstance(choice, str):
            label = chr(65 + index)
            text = choice
        elif isinstance(choice, dict):
            label = str(choice.get("group") or chr(65 + index)).strip()
            text = str(choice.get("text") or "").strip()
        else:
            raise ValueError("보기는 문자열 또는 group/text 객체여야 합니다.")
        if not label or not text:
            raise ValueError("보기의 표지와 내용은 비워둘 수 없습니다.")
        values.append((label, text))
    return values


def _section(label: str, value: str) -> str:
    return f"[{label}]\n{value.strip()}"


def build_service_prompt(
    *,
    question_format: str,
    context: str,
    question: str,
    choices: list[Any],
    config: dict[str, Any],
) -> dict[str, str]:
    if question_format not in SUPPORTED_QUESTION_FORMATS:
        raise ValueError(f"지원하지 않는 질문 형식입니다: {question_format}")
    question = str(question).strip()
    if not question:
        raise ValueError("question은 비워둘 수 없습니다.")
    context = "" if context in {"", "-"} else str(context).strip()
    labels = config["section_labels"]
    common = str(config["common_instruction"]).strip()
    if question_format == "A/B 비교형" and not choices:
        format_instruction = str(
            config.get(
                "ab_comparison_rubric_instruction",
                "두 대상을 비교하되 제시된 정보로 판단할 수 있는지 설명하세요.",
            )
        ).strip()
    else:
        format_instruction = str(
            config["format_instructions"][question_format]
        ).strip()
    blocks = [
        common,
        _section(labels["format_instruction"], format_instruction),
    ]

    if question_format == "이어쓰기형":
        if not context:
            raise ValueError("이어쓰기형은 이전 기록과 대화 context가 필요합니다.")
        if context.rstrip().endswith("도우미:") and question.lstrip().startswith(
            "도우미:"
        ):
            raise ValueError("이어쓰기형에서 도우미 역할 표시가 중복되었습니다.")
        joiner = str(config["continuation_contract"].get("joiner", " "))
        continuation = context.rstrip() + joiner + question.lstrip()
        blocks.append(_section(labels["continuation"], continuation))
    else:
        if context:
            blocks.append(_section(labels["context"], context))
        blocks.append(_section(labels["question"], question))
        normalized = _normalized_choices(choices)
        if question_format in CHOICE_FORMATS:
            if not normalized and question_format != "A/B 비교형":
                raise ValueError(f"{question_format}은 보기가 필요합니다.")
            if normalized:
                choice_text = "\n".join(
                    f"{label}. {text}" for label, text in normalized
                )
                blocks.append(_section(labels["choices"], choice_text))
        elif normalized:
            raise ValueError(f"{question_format}에서는 보기를 전달하지 않습니다.")

    return {
        "prompt_version": str(config["prompt_version"]),
        "question_format": question_format,
        "prompt": "\n\n".join(blocks),
    }


def build_service_prompt_for_item(
    item: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, str]:
    return build_service_prompt(
        question_format=item["question_format"],
        context=item.get("context") or "",
        question=item["question"],
        choices=list(item.get("choices") or []),
        config=config,
    )


def build_service_prompt_for_row(
    row: dict[str, str],
    config: dict[str, Any],
) -> dict[str, str]:
    try:
        choices = json.loads(row.get("choices_json") or "[]")
    except json.JSONDecodeError as exc:
        raise ValueError(f"choices_json을 읽을 수 없습니다: {exc}") from exc
    if not isinstance(choices, list):
        raise ValueError("choices_json은 JSON 배열이어야 합니다.")
    return build_service_prompt(
        question_format=row["question_format"],
        context=row.get("context") or "",
        question=row["question"],
        choices=choices,
        config=config,
    )
