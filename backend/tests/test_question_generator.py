"""Unit tests for Stage 6 Question Generator."""

from __future__ import annotations

import asyncio
import inspect

import pytest

from app.pipeline.parameter_selector import select_parameters
from app.pipeline import question_generator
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


def test_llm_invalid_response_retries_once_then_falls_back_for_all_priorities(monkeypatch) -> None:
    monkeypatch.setattr(question_generator.settings, "question_llm_phrasing_enabled", True)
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


def test_public_question_generator_interface_and_unknown_param_rejection() -> None:
    sig = inspect.signature(generate_questions)
    assert list(sig.parameters.keys()) == [
        "validated_findings",
        "parameter_specs",
        "llm_client",
    ]

    specs = select_parameters("Website", 0.9)
    findings = [
        Finding(
            parameter_id="hallucinated_param",
            label="Hallucinated Param",
            status="Missing",
            reason="Invented parameter.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="budget",
            label="Budget",
            status="Missing",
            reason="Missing budget.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]
    llm = _StubLLMClient(
        [
            QuestionGeneratorOutput(
                questions=[
                    Question(
                        parameter_id="hallucinated_param",
                        text="Should not appear for unknown param?",
                        priority="Blocker",
                    ),
                    Question(
                        parameter_id="other_unknown",
                        text="Also unknown?",
                        priority="Important",
                    ),
                    Question(
                        parameter_id="budget",
                        text="What is your approved budget range?",
                        priority="Blocker",
                    ),
                ]
            )
        ]
    )

    questions, warnings = asyncio.run(generate_questions(findings, specs, llm))
    assert warnings == []
    assert [q.parameter_id for q in questions] == ["budget"]


def test_empty_questions_redundant_duplicates_and_confirmed_reask_rejected(monkeypatch) -> None:
    monkeypatch.setattr(question_generator.settings, "question_llm_phrasing_enabled", True)
    specs = select_parameters("Website", 0.9)
    findings = [
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Confirmed",
            quote="company website",
            reason="Explicitly confirmed.",
            priority="Blocker",
            applicability="Applicable",
        ),
        # Stale Missing on same parameter should never trigger a question
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Missing",
            reason="Stale missing.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Missing",
            reason="No timeline.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="budget",
            label="Budget",
            status="Missing",
            reason="No budget.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]
    llm = _StubLLMClient(
        [
            QuestionGeneratorOutput(
                questions=[
                    Question(parameter_id="website_type", text="What website type?", priority="Blocker"),
                    Question(parameter_id="timeline", text="   ", priority="Blocker"),
                    Question(parameter_id="budget", text="What is your budget range?", priority="Blocker"),
                    Question(parameter_id="budget", text="  what is your budget range  ", priority="Blocker"),
                ]
            )
        ]
    )

    questions, _ = asyncio.run(generate_questions(findings, specs, llm))
    assert len(questions) == 2
    assert {q.parameter_id for q in questions} == {"timeline", "budget"}
    timeline_q = next(q for q in questions if q.parameter_id == "timeline")
    assert timeline_q.text.strip() != ""
    budget_q = next(q for q in questions if q.parameter_id == "budget")
    assert budget_q.text == "What is your budget range?"


def test_conflict_requires_both_sides_preserved_and_supports_evidence_list() -> None:
    from app.schemas.analysis import Evidence

    specs = select_parameters("Website", 0.9)
    findings = [
        Finding(
            parameter_id="payment_gateway",
            label="Payment Gateway",
            status="Conflict",
            evidence=[
                Evidence(
                    source="original_request",
                    source_id="original_request",
                    quote="no payments",
                    quote_start=0,
                    quote_end=11,
                ),
                Evidence(
                    source="client_answer",
                    source_id="ans_1",
                    quote="Stripe checkout",
                    quote_start=5,
                    quote_end=20,
                ),
            ],
            reason="Contradiction across sources.",
            priority="Blocker",
            applicability="Applicable",
        )
    ]

    # LLM returns generic conflict text mentioning only one side -> must be rejected & replaced
    llm = _StubLLMClient(
        [
            QuestionGeneratorOutput(
                questions=[
                    Question(
                        parameter_id="payment_gateway",
                        text="There is a conflict about Stripe checkout.",
                        priority="Blocker",
                    )
                ]
            )
        ]
    )

    questions, _ = asyncio.run(generate_questions(findings, specs, llm))
    assert len(questions) == 1
    assert "no payments" in questions[0].text
    assert "Stripe checkout" in questions[0].text


@pytest.mark.parametrize(
    "exc_cls_name",
    ["LLMUnavailableError", "LLMModelNotFoundError", "LLMTimeoutError"],
)
def test_question_generator_propagates_service_exceptions_without_retry(
    exc_cls_name: str,
    monkeypatch,
) -> None:
    from app.services import llm_client as llm_mod

    monkeypatch.setattr(question_generator.settings, "question_llm_phrasing_enabled", True)
    exc_cls = getattr(llm_mod, exc_cls_name)
    specs = select_parameters("Website", 0.9)
    findings = [
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Missing",
            reason="Missing.",
            priority="Blocker",
            applicability="Applicable",
        )
    ]
    llm = _StubLLMClient([exc_cls("Boom")])

    with pytest.raises(exc_cls):
        asyncio.run(generate_questions(findings, specs, llm))
    assert llm.calls == 1


def test_parameter_aware_deduplication_preserves_shared_vague_term_across_distinct_parameters(
    monkeypatch,
) -> None:
    specs = select_parameters("Website", 0.9)
    param_map = {s.id: s for s in specs}
    findings = [
        Finding(
            parameter_id="design_direction",
            label="Design Direction",
            status="Unclear",
            quote="modern look",
            reason="Vague term 'modern'.",
            priority="Important",
            applicability="Applicable",
            vague_term="modern",
        ),
        Finding(
            parameter_id="responsive_requirements",
            label="Responsive Requirements",
            status="Unclear",
            quote="modern mobile experience",
            reason="Vague term 'modern'.",
            priority="Important",
            applicability="Applicable",
            vague_term="modern",
        ),
    ]

    # Deterministic fallback: shared 'modern' template text must NOT drop responsive_requirements
    fb_questions = _fallback_questions(findings, param_map)
    assert [q.parameter_id for q in fb_questions] == [
        "design_direction",
        "responsive_requirements",
    ]
    assert fb_questions[0].text == fb_questions[1].text

    # LLM path (when explicitly enabled) with identical text for both distinct parameters + a duplicate for the same parameter
    monkeypatch.setattr(question_generator.settings, "question_llm_phrasing_enabled", True)
    shared_text = fb_questions[0].text
    llm = _StubLLMClient(
        [
            QuestionGeneratorOutput(
                questions=[
                    Question(
                        parameter_id="design_direction",
                        text=shared_text,
                        priority="Important",
                    ),
                    Question(
                        parameter_id="design_direction",
                        text=shared_text.upper(),  # Same parameter + same normalized text -> dedupe
                        priority="Important",
                    ),
                    Question(
                        parameter_id="responsive_requirements",
                        text=shared_text,  # Distinct parameter -> must survive
                        priority="Important",
                    ),
                ]
            )
        ]
    )

    questions, _ = asyncio.run(generate_questions(findings, specs, llm))
    assert [q.parameter_id for q in questions] == [
        "design_direction",
        "responsive_requirements",
    ]


def test_kb_first_questions_default_skips_llm_completely() -> None:
    specs = select_parameters("Website", 0.9)
    findings = [
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Confirmed",
            quote="e-commerce website",
            reason="Confirmed.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="design_direction",
            label="Design Direction",
            status="Unclear",
            quote="modern design",
            reason="Vague term 'modern'.",
            priority="Important",
            applicability="Applicable",
            vague_term="modern",
        ),
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Missing",
            reason="No deadline.",
            priority="Blocker",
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
            quote_2_start=15,
            quote_2_end=28,
            reason="Contradiction.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]
    llm = _StubLLMClient([RuntimeError("LLM should not be called when phrasing is disabled")])
    questions, warnings = asyncio.run(generate_questions(findings, specs, llm))

    assert llm.calls == 0
    assert warnings == []
    assert [q.priority for q in questions] == ["Blocker", "Blocker", "Important"]
    assert {q.parameter_id for q in questions} == {
        "user_authentication",
        "timeline",
        "design_direction",
    }
    auth_q = next(q for q in questions if q.parameter_id == "user_authentication")
    assert "no login" in auth_q.text and "member portal" in auth_q.text


def test_config_defaults_and_env_example_for_kb_first_and_zero_temperature(monkeypatch) -> None:
    from pathlib import Path
    from app.core.config import Settings

    monkeypatch.delenv("LLM_TEMPERATURE", raising=False)
    monkeypatch.delenv("QUESTION_LLM_PHRASING_ENABLED", raising=False)
    defaults = Settings(_env_file=None)
    assert defaults.llm_temperature == 0.0
    assert defaults.question_llm_phrasing_enabled is False

    env_example = (Path(__file__).resolve().parents[1] / ".env.example").read_text(encoding="utf-8")
    assert "LLM_TEMPERATURE=0" in env_example
    assert "QUESTION_LLM_PHRASING_ENABLED=false" in env_example


def test_context_aware_timeline_and_bakery_tradeoff_questions(monkeypatch) -> None:
    from app.core import config as core_config

    monkeypatch.setattr(core_config.settings, "question_llm_phrasing_enabled", False)
    specs = select_parameters("Website", 0.9)
    findings = [
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Unclear",
            quote="simple static site",
            quote_2="online payments",
            reason="You mentioned both a simple static site and online payments for your bakery menu.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Unclear",
            quote="Looking to launch next month",
            reason="Target month is mentioned without a specific date.",
            priority="Important",
            applicability="Applicable",
        ),
    ]
    llm = _StubLLMClient([])
    questions, _ = asyncio.run(generate_questions(findings, specs, llm))

    wt_q = next(q for q in questions if q.parameter_id == "website_type")
    assert (
        wt_q.text
        == "Would you like customers to place orders and pay directly on your website, or should the website only display your bakery's products and menu?"
    )

    tl_q = next(q for q in questions if q.parameter_id == "timeline")
    assert (
        tl_q.text
        == "You mentioned launching next month. Do you have a specific launch date in mind?"
    )

