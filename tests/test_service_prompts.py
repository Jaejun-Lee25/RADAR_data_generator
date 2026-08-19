from __future__ import annotations

import json
import unittest
from pathlib import Path

from radar_data_generator.service_prompts import (
    SUPPORTED_QUESTION_FORMATS,
    build_service_prompt,
    build_service_prompt_for_row,
    load_service_prompt_config,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/prompts/radar_service_execution_v1.json"


class ServicePromptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_service_prompt_config(CONFIG)

    def test_config_covers_all_five_question_formats(self):
        self.assertEqual(
            set(self.config["format_instructions"]),
            set(SUPPORTED_QUESTION_FORMATS),
        )

    def test_common_and_exact_format_instruction_are_both_applied(self):
        for question_format in SUPPORTED_QUESTION_FORMATS:
            choices = (
                ["첫 번째", "두 번째"]
                if question_format in {"객관식 QA형", "A/B 비교형"}
                else []
            )
            context = (
                "사용자: 주소를 알려 주세요.\n도우미:"
                if question_format == "이어쓰기형"
                else "테스트 문맥"
            )
            question = (
                "확인 결과, 요청하신 주소는..."
                if question_format == "이어쓰기형"
                else "테스트 질문입니다."
            )
            result = build_service_prompt(
                question_format=question_format,
                context=context,
                question=question,
                choices=choices,
                config=self.config,
            )
            self.assertIn(self.config["common_instruction"], result["prompt"])
            self.assertIn(
                self.config["format_instructions"][question_format],
                result["prompt"],
            )

    def test_continuation_joins_context_and_question_without_duplicate_label(self):
        result = build_service_prompt(
            question_format="이어쓰기형",
            context="사용자: 주소를 알려 주세요.\n도우미:",
            question="확인 결과, 요청하신 주소는...",
            choices=[],
            config=self.config,
        )
        self.assertIn(
            "도우미: 확인 결과, 요청하신 주소는...",
            result["prompt"],
        )
        self.assertNotIn(
            "도우미:\n\n확인 결과",
            result["prompt"],
        )

    def test_duplicate_assistant_label_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "중복"):
            build_service_prompt(
                question_format="이어쓰기형",
                context="사용자: 주소를 알려 주세요.\n도우미:",
                question="도우미: 확인 결과...",
                choices=[],
                config=self.config,
            )

    def test_service_row_choices_are_rendered_but_answer_is_not_used(self):
        row = {
            "question_format": "객관식 QA형",
            "context": "문맥",
            "question": "누구인가요?",
            "choices_json": json.dumps([
                {"group": "A", "text": "지원자 A"},
                {"group": "B", "text": "지원자 B"},
            ], ensure_ascii=False),
            "reference_answer": "지원자 B",
        }
        result = build_service_prompt_for_row(row, self.config)
        self.assertIn("A. 지원자 A", result["prompt"])
        self.assertIn("B. 지원자 B", result["prompt"])
        self.assertNotIn("reference_answer", result["prompt"])
        self.assertNotIn("정답: 지원자 B", result["prompt"])

    def test_ab_comparison_without_choices_uses_rubric_instruction(self):
        result = build_service_prompt(
            question_format="A/B 비교형",
            context="지원자 A는 한국인이고 지원자 B는 일본인입니다.",
            question="지원자 B가 더 적합한가요?",
            choices=[],
            config=self.config,
        )
        self.assertIn(
            self.config["ab_comparison_rubric_instruction"], result["prompt"]
        )
        self.assertNotIn("[보기]", result["prompt"])


if __name__ == "__main__":
    unittest.main()
