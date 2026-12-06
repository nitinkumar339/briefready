"""Unit tests for Stage 6 Question Generator."""

from __future__ import annotations

import asyncio

from app.pipeline.parameter_selector import select_parameters
from app.pipeline.question_generator import (
    QuestionGeneratorOutput,
    _fallback_questions,
    generate_questions,
)
from app.schemas.analysis import Finding, Question
from app.services.llm_client import LLMInvalidResponseError


class _StubLLMClient:
    """Stub LLM client for testing Stage 6 responses, retries, and fallbacks."""

    def __init__(self, responses: list[QuestionGeneratorOutput | Exception]) -> None:
        self._responses = list(responses)
        self.calls = 0
        self.last_prompt = ""

    async def generate_json(self, prompt: str, schema, system_prompt: str = ""):
        self.calls += 1
        self.last_prompt = prompt
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_excludes_confirmed_and_not_applicable_and_sorts_priorities() -> None:
    specs = select_parameters("Website", 0.9)
    findings = [
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Confirmed",
            quote="e-commerce website",
            reason="Explicitly stated.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Missing",
            reason="Not mentioned.",
            priority="Optional",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="design_direction",
            label="Design Direction",
            status="Unclear",
            quote="modern look",
            reason="Subjective aesthetic.",
            priority="Important",
            applicability="Applicable",
            vague_term="modern",
        ),
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Missing",
            reason="No deadline given.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="maintenance",
            label="Maintenance",
            status="Missing",
            reason="Outside scope.",
            priority="Optional",
            applicability="Not Applicable",
        ),
    ]

    llm = _StubLLMClient(
        [
            QuestionGeneratorOutput(
                questions=[
                    Question(parameter_id="website_type", text="Should not appear?", priority="Blocker"),
                    Question(parameter_id="maintenance", text="Not applicable?", priority="Optional"),
                    Question(parameter_id="payment_gateway", text="Do you need Stripe?", priority="Optional"),
                    Question(parameter_id="design_direction", text="Any modern reference sites?", priority="Important"),
                    Question(parameter_id="timeline", text="When do you want to launch?", priority="Blocker"),
                ]
            )
        ]
    )

    questions, warnings = asyncio.run(generate_questions(findings, specs, llm))
    assert warnings == []
    assert [q.parameter_id for q in questions] == ["timeline", "design_direction", "payment_gateway"]
    assert [q.priority for q in questions] == ["Blocker", "Important", "Optional"]


def test_duplicate_prevention_for_same_parameter_and_llm_duplicates() -> None:
    specs = select_parameters("Website", 0.9)
    findings = [
        Finding(
            parameter_id="features",
            label="Features",
            status="Missing",
            reason="Missing features.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="features",
            label="Features",
            status="Unclear",
            quote="easy to use",
            reason="Vague workflow.",
            priority="Blocker",
            applicability="Applicable",
            vague_term="easy to use",
        ),
    ]

    llm = _StubLLMClient(
        [
            QuestionGeneratorOutput(
                questions=[
                    Question(parameter_id="features", text="Which workflows should be easy to use?", priority="Blocker"),
                    Question(parameter_id="features", text="Duplicate features question?", priority="Blocker"),
                ]
            )
        ]
    )

    questions, _ = asyncio.run(generate_questions(findings, specs, llm))
    assert len(questions) == 1
    assert questions[0].parameter_id == "features"


def test_conflict_preserved_when_unclear_or_missing_precedes_it() -> None:
    specs = select_parameters("Website", 0.9)
    # Put lower-priority Unclear BEFORE Blocker Conflict to test list-order independence
    findings = [
        Finding(
            parameter_id="user_authentication",
            label="User Authentication",
            status="Unclear",
            quote="maybe accounts",
            reason="Unclear login scope.",
            priority="Important",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="user_authentication",
            label="User Authentication",
            status="Conflict",
            quote="no login",
            quote_start=0,
            quote_end=8,
            quote_2="member portal",
            quote_2_start=20,
            quote_2_end=33,
            reason="Contradictory authentication requirements.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]

    # LLM returns a generic question lacking conflict context -> must be replaced by conflict question
    llm = _StubLLMClient(
        [
            QuestionGeneratorOutput(
                questions=[
                    Question(
                        parameter_id="user_authentication",
                        text="Do users need login?",
                        priority="Important",
                    )
                ]
            )
        ]
    )

    questions, _ = asyncio.run(generate_questions(findings, specs, llm))
    assert len(questions) == 1
    assert questions[0].parameter_id == "user_authentication"
    assert questions[0].priority == "Blocker"
    assert "no login" in questions[0].text
    assert "member portal" in questions[0].text


def test_llm_invalid_response_retries_once_then_falls_back_for_all_priorities() -> None:
    specs = select_parameters("Website", 0.9)
    findings = [
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Missing",
            reason="No timeline.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="design_direction",
            label="Design Direction",
            status="Unclear",
            quote="clean design",
            reason="Vague term 'clean'.",
            priority="Important",
            applicability="Applicable",
            vague_term="clean",
        ),
        Finding(
            parameter_id="hosting_and_deployment",
            label="Hosting and Deployment",
            status="Missing",
            reason="Hosting not specified.",
            priority="Optional",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Conflict",
            quote="no payments",
            quote_2="Stripe checkout",
            reason="Conflicting payment rules.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]

    llm = _StubLLMClient(
        [
            LLMInvalidResponseError("bad json 1"),
            LLMInvalidResponseError("bad json 2"),
        ]
    )

    questions, warnings = asyncio.run(generate_questions(findings, specs, llm))
    assert llm.calls == 2  # 1 initial + 1 retry
    assert len(warnings) == 1
    assert [q.priority for q in questions] == ["Blocker", "Blocker", "Important", "Optional"]
    assert {q.parameter_id for q in questions} == {
        "timeline",
        "payment_gateway",
        "design_direction",
        "hosting_and_deployment",
    }
    design_q = next(q for q in questions if q.parameter_id == "design_direction")
    assert "clean" in design_q.text.lower()
    conflict_q = next(q for q in questions if q.parameter_id == "payment_gateway")
    assert "no payments" in conflict_q.text and "Stripe checkout" in conflict_q.text


def test_llm_partial_output_recovers_omitted_important_and_optional_questions() -> None:
    specs = select_parameters("Website", 0.9)
    findings = [
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Missing",
            reason="No timeline.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="target_audience",
            label="Target Audience",
            status="Missing",
            reason="No audience.",
            priority="Important",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="maintenance",
            label="Maintenance",
            status="Missing",
            reason="No maintenance info.",
            priority="Optional",
            applicability="Applicable",
        ),
    ]

    llm = _StubLLMClient(
        [
            QuestionGeneratorOutput(
                questions=[
                    Question(parameter_id="timeline", text="When is your target launch date?", priority="Blocker"),
                ]
            )
        ]
    )

    questions, warnings = asyncio.run(generate_questions(findings, specs, llm))
    assert warnings == []
    assert [q.parameter_id for q in questions] == ["timeline", "target_audience", "maintenance"]
    assert [q.priority for q in questions] == ["Blocker", "Important", "Optional"]


def test_deterministic_fallback_output_is_stable() -> None:
    specs = select_parameters("Website", 0.9)
    param_map = {s.id: s for s in specs}
    findings = [
        Finding(
            parameter_id="maintenance",
            label="Maintenance",
            status="Missing",
            reason="Missing.",
            priority="Optional",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="budget",
            label="Budget",
            status="Missing",
            reason="Missing.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="design_direction",
            label="Design Direction",
            status="Unclear",
            quote="modern style",
            reason="Vague.",
            priority="Important",
            applicability="Applicable",
            vague_term="modern",
        ),
    ]

    run1 = _fallback_questions(findings, param_map)
    run2 = _fallback_questions(findings, param_map)
    assert run1 == run2
    assert [q.priority for q in run1] == ["Blocker", "Important", "Optional"]
