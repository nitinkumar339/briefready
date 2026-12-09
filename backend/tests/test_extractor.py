"""Unit tests for Stage 3 Extractor filtering, quote grounding, source attribution, and retries."""

from __future__ import annotations

import asyncio
import inspect

import pytest

from app.pipeline.extractor import ExtractedStatement, ExtractionOutput, extract_statements
from app.pipeline.parameter_selector import ParameterSpec, select_parameters
from app.pipeline.validator import validate_findings
from app.schemas.analysis import Finding
from app.services.llm_client import (
    LLMInvalidResponseError,
    LLMModelNotFoundError,
    LLMTimeoutError,
    LLMUnavailableError,
)


class _StubExtractorLLM:
    """Stub LLM returning scripted ExtractionOutput payloads or exceptions."""

    def __init__(self, responses: list[ExtractionOutput | Exception]) -> None:
        self._responses = list(responses)
        self.calls = 0
        self.last_prompt = ""

    async def generate_json(self, prompt: str, schema, system_prompt: str = ""):
        assert schema is ExtractionOutput
        self.calls += 1
        self.last_prompt = prompt
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_public_extractor_interface_preserved() -> None:
    sig = inspect.signature(extract_statements)
    assert list(sig.parameters.keys()) == [
        "text",
        "parameter_specs",
        "llm_client",
        "source",
        "source_id",
    ]
    assert sig.parameters["source"].kind == inspect.Parameter.KEYWORD_ONLY
    assert sig.parameters["source"].default == "original_request"
    assert sig.parameters["source_id"].kind == inspect.Parameter.KEYWORD_ONLY
    assert sig.parameters["source_id"].default == "original_request"


def test_valid_parameter_ids_accepted_and_not_applicable_excluded() -> None:
    specs = [
        ParameterSpec(
            id="website_type",
            label="Website Type",
            default_priority="Blocker",
            question_template="What type?",
            applicability="Applicable",
        ),
        ParameterSpec(
            id="payment_gateway",
            label="Payment Gateway",
            default_priority="Optional",
            question_template="Gateway?",
            applicability="Not Applicable",
        ),
    ]
    text = "We need a portfolio website with no payment gateway."
    llm = _StubExtractorLLM(
        [
            ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="website_type",
                        quote="portfolio website",
                        summary="Portfolio site.",
                    ),
                    ExtractedStatement(
                        parameter_id="payment_gateway",
                        quote="no payment gateway",
                        summary="Not applicable param returned by LLM.",
                    ),
                ]
            )
        ]
    )

    statements, warnings = asyncio.run(extract_statements(text, specs, llm))
    assert "payment_gateway" not in llm.last_prompt
    assert len(statements) == 1
    assert statements[0].parameter_id == "website_type"
    assert statements[0].quote == "portfolio website"
    assert any("payment_gateway" in w for w in warnings)


def test_unknown_or_out_of_selector_parameter_ids_rejected() -> None:
    timeline_only = [
        ParameterSpec(
            id="timeline",
            label="Timeline",
            default_priority="Blocker",
            question_template="Target launch?",
            applicability="Applicable",
        )
    ]
    text = "Launch in 6 weeks with a $4,000 budget and AI magic."
    llm = _StubExtractorLLM(
        [
            ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="timeline",
                        quote="Launch in 6 weeks",
                        summary="Timeline stated.",
                    ),
                    ExtractedStatement(
                        parameter_id="budget",
                        quote="$4,000 budget",
                        summary="Valid KB id, but outside selector list.",
                    ),
                    ExtractedStatement(
                        parameter_id="invented_metric",
                        quote="AI magic",
                        summary="Hallucinated parameter ID.",
                    ),
                ]
            )
        ]
    )

    statements, warnings = asyncio.run(
        extract_statements(text, timeline_only, llm, source="client_answer", source_id="ans_tl")
    )
    assert [s.parameter_id for s in statements] == ["timeline"]
    assert len(warnings) == 1
    assert "unsupported or unrequested parameter_id" in warnings[0]


def test_empty_and_paraphrased_quotes_rejected() -> None:
    specs = select_parameters("Website", 0.9)
    text = "Need a company website built on WordPress."
    llm = _StubExtractorLLM(
        [
            ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="timeline",
                        quote="   ",
                        summary="Blank quote.",
                    ),
                    ExtractedStatement(
                        parameter_id="budget",
                        quote="",
                        summary="Empty quote.",
                    ),
                    ExtractedStatement(
                        parameter_id="design_direction",
                        quote="sleek enterprise portal",
                        summary="Paraphrase not present in source text.",
                    ),
                    ExtractedStatement(
                        parameter_id="website_type",
                        quote="company website",
                        summary="Explicit website type.",
                    ),
                ]
            )
        ]
    )

    statements, warnings = asyncio.run(extract_statements(text, specs, llm))
    assert len(statements) == 1
    assert statements[0].parameter_id == "website_type"
    assert statements[0].quote == "company website"
    assert any("ungrounded or ambiguous" in w for w in warnings)


def test_exact_quote_offsets_and_case_insensitive_preservation() -> None:
    specs = select_parameters("Website", 0.9)
    text = "Build an E-Commerce Website using Stripe Checkout."
    llm = _StubExtractorLLM(
        [
            ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="website_type",
                        quote="e-commerce website",  # differing case from source
                        quote_start=9,
                        quote_end=27,
                        summary="E-commerce website.",
                    ),
                    ExtractedStatement(
                        parameter_id="payment_gateway",
                        quote="Stripe Checkout",
                        quote_start=34,
                        quote_end=49,
                        summary="Stripe checkout.",
                    ),
                ]
            )
        ]
    )

    statements, warnings = asyncio.run(extract_statements(text, specs, llm))
    assert warnings == []
    assert len(statements) == 2

    wt, pg = statements
    # Exact slice from original text preserved (original casing intact)
    assert wt.quote == "E-Commerce Website"
    assert wt.quote_start == 9
    assert wt.quote_end == 27
    assert text[wt.quote_start:wt.quote_end] == wt.quote

    assert pg.quote == "Stripe Checkout"
    assert pg.quote_start == 34
    assert pg.quote_end == 49
    assert text[pg.quote_start:pg.quote_end] == pg.quote


def test_incorrect_offsets_corrected_when_exact_quote_is_unique() -> None:
    specs = select_parameters("Website", 0.9)
    text = "We need a booking website with target launch in 8 weeks."
    expected_quote = "target launch in 8 weeks"
    expected_start = text.index(expected_quote)
    expected_end = expected_start + len(expected_quote)

    llm = _StubExtractorLLM(
        [
            ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="timeline",
                        quote=f'"{expected_quote}"',  # outer quotes + wrong offsets
                        quote_start=999,
                        quote_end=1025,
                        summary="8 week timeline.",
                    )
                ]
            )
        ]
    )

    statements, warnings = asyncio.run(extract_statements(text, specs, llm))
    assert warnings == []
    assert len(statements) == 1
    assert statements[0].quote == expected_quote
    assert statements[0].quote_start == expected_start
    assert statements[0].quote_end == expected_end
    assert text[statements[0].quote_start:statements[0].quote_end] == expected_quote


def test_repeated_phrase_resolved_with_reliable_offset_hints() -> None:
    specs = select_parameters("Website", 0.9)
    text = (
        "Phase 1: user login is not ready. Later, client clarified: user login is required for members."
    )
    second_start = text.rindex("user login")
    second_end = second_start + len("user login")

    # Exact hint AND tight +/-1 offset hint both resolve deterministically to occurrence #2
    llm_exact = _StubExtractorLLM(
        [
            ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="user_authentication",
                        quote="user login",
                        quote_start=second_start,
                        quote_end=second_end,
                        summary="Second mention.",
                    )
                ]
            )
        ]
    )
    res_exact, warn_exact = asyncio.run(extract_statements(text, specs, llm_exact))
    assert warn_exact == []
    assert len(res_exact) == 1
    assert res_exact[0].quote_start == second_start
    assert res_exact[0].quote_end == second_end

    llm_near = _StubExtractorLLM(
        [
            ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="user_authentication",
                        quote="user login",
                        quote_start=second_start - 1,
                        quote_end=second_end - 1,
                        summary="Near hint to second mention.",
                    )
                ]
            )
        ]
    )
    res_near, warn_near = asyncio.run(extract_statements(text, specs, llm_near))
    assert warn_near == []
    assert len(res_near) == 1
    assert res_near[0].quote_start == second_start
    assert res_near[0].quote_end == second_end


@pytest.mark.parametrize(
    ("hint_start", "hint_end"),
    [
        (None, None),
        (-2, 8),
        (500, 510),
        (36, 46),  # Midway between occurrence 1 and occurrence 2 (far from both)
        (9, 69),   # Mismatched span combining start of occ 1 and end of occ 2
    ],
)
def test_ambiguous_repeated_phrase_rejected_without_reliable_hint(
    hint_start: int | None,
    hint_end: int | None,
) -> None:
    specs = select_parameters("Website", 0.9)
    text = "Mention: user login in draft A, and also user login in draft B."
    llm = _StubExtractorLLM(
        [
            ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="user_authentication",
                        quote="user login",
                        quote_start=hint_start,
                        quote_end=hint_end,
                        summary="Ambiguous repeated phrase.",
                    )
                ]
            )
        ]
    )

    statements, warnings = asyncio.run(extract_statements(text, specs, llm))
    assert statements == []
    assert len(warnings) == 1
    assert "ungrounded or ambiguous" in warnings[0]


def test_source_attribution_and_validator_compatibility() -> None:
    specs = select_parameters("Website", 0.9)
    orig_text = "Need a company website."
    ans_text = "Launch target: May 15."

    llm_orig = _StubExtractorLLM(
        [
            ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="website_type",
                        quote="company website",
                        summary="Website type.",
                    )
                ]
            )
        ]
    )
    orig_stmts, orig_warn = asyncio.run(
        extract_statements(
            orig_text,
            specs,
            llm_orig,
            source="original_request",
            source_id="original_request",
        )
    )
    assert orig_warn == []
    assert orig_stmts[0].source == "original_request"
    assert orig_stmts[0].source_id == "original_request"

    ans_specs = [s for s in specs if s.id == "timeline"]
    llm_ans = _StubExtractorLLM(
        [
            ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="timeline",
                        quote="May 15",
                        summary="Target launch date.",
                    )
                ]
            )
        ]
    )
    ans_stmts, ans_warn = asyncio.run(
        extract_statements(
            ans_text,
            ans_specs,
            llm_ans,
            source="client_answer",
            source_id="ans_tl_1",
        )
    )
    assert ans_warn == []
    assert ans_stmts[0].source == "client_answer"
    assert ans_stmts[0].source_id == "ans_tl_1"
    assert ans_text[ans_stmts[0].quote_start:ans_stmts[0].quote_end] == "May 15"

    # Confirm extracted statements feed cleanly into Stage 5 validator
    raw_findings = [
        Finding(
            parameter_id=s.parameter_id,
            label=s.parameter_id.replace("_", " ").title(),
            status="Confirmed",
            quote=s.quote,
            quote_start=s.quote_start,
            quote_end=s.quote_end,
            reason=s.summary,
            priority="Blocker",
            applicability="Applicable",
        )
        for s in (orig_stmts + ans_stmts)
    ]
    from app.schemas.analysis import ClientAnswer

    validated, val_warnings = validate_findings(
        orig_text,
        raw_findings,
        specs,
        client_answers=[ClientAnswer(answer_id="ans_tl_1", parameter_id="timeline", text=ans_text)],
    )
    by_id = {f.parameter_id: f for f in validated}
    assert by_id["website_type"].evidence[0].source == "original_request"
    assert by_id["timeline"].evidence[0].source == "client_answer"
    assert by_id["timeline"].evidence[0].source_id == "ans_tl_1"
    assert not any("Rejected unsupported" in w for w in val_warnings)


def test_extractor_retry_and_exhaustion_behavior() -> None:
    specs = select_parameters("Website", 0.9)
    text = "We want a portfolio website."

    llm_recover = _StubExtractorLLM(
        [
            LLMInvalidResponseError("Malformed JSON 1"),
            ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="website_type",
                        quote="portfolio website",
                        summary="Recovered.",
                    )
                ]
            ),
        ]
    )
    stmts, warn = asyncio.run(extract_statements(text, specs, llm_recover))
    assert llm_recover.calls == 2
    assert warn == []
    assert len(stmts) == 1

    llm_exhaust = _StubExtractorLLM(
        [
            LLMInvalidResponseError("Malformed JSON 1"),
            LLMInvalidResponseError("Malformed JSON 2"),
        ]
    )
    empty_stmts, fail_warn = asyncio.run(extract_statements(text, specs, llm_exhaust))
    assert llm_exhaust.calls == 2
    assert empty_stmts == []
    assert fail_warn == [
        "Extraction stage failed validation after retry; proceeding with deterministic gap analysis."
    ]


@pytest.mark.parametrize(
    "exc",
    [
        LLMUnavailableError("Service unavailable"),
        LLMModelNotFoundError("Model missing"),
        LLMTimeoutError("Timed out"),
    ],
)
def test_extractor_propagates_connection_model_and_timeout_without_retry(
    exc: Exception,
) -> None:
    specs = select_parameters("Website", 0.9)
    llm = _StubExtractorLLM([exc])
    with pytest.raises(type(exc)):
        asyncio.run(extract_statements("Need a website.", specs, llm))
    assert llm.calls == 1


def test_null_offsets_resolved_for_unique_quote_and_explicit_warnings_for_missing_vs_duplicate() -> None:
    specs = select_parameters("Website", 0.9)

    # 1. Unique exact quote with null offsets -> deterministic offset calculation
    unique_text = "We need Stripe checkout for our bakery."
    llm_unique = _StubExtractorLLM(
        [
            ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="payment_gateway",
                        quote="Stripe checkout",
                        quote_start=None,
                        quote_end=None,
                        summary="Customer checkout via Stripe.",
                    )
                ]
            )
        ]
    )
    stmts_u, warn_u = asyncio.run(extract_statements(unique_text, specs, llm_unique))
    assert warn_u == []
    assert len(stmts_u) == 1
    assert stmts_u[0].quote == "Stripe checkout"
    expected_s = unique_text.index("Stripe checkout")
    expected_e = expected_s + len("Stripe checkout")
    assert (stmts_u[0].quote_start, stmts_u[0].quote_end) == (expected_s, expected_e)
    assert unique_text[stmts_u[0].quote_start:stmts_u[0].quote_end] == "Stripe checkout"

    # 2. Missing quote -> explicit missing warning, never fabricated
    llm_missing = _StubExtractorLLM(
        [
            ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="budget",
                        quote="$10,000 fixed budget",
                        quote_start=None,
                        quote_end=None,
                        summary="Budget.",
                    )
                ]
            )
        ]
    )
    stmts_m, warn_m = asyncio.run(extract_statements(unique_text, specs, llm_missing))
    assert stmts_m == []
    assert len(warn_m) == 1
    assert "missing" in warn_m[0]

    # 3. Duplicate quote with null offsets -> explicit duplicate warning, never guessed
    dup_text = "Draft A: Stripe checkout. Draft B: Stripe checkout later."
    llm_dup = _StubExtractorLLM(
        [
            ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="payment_gateway",
                        quote="Stripe checkout",
                        quote_start=None,
                        quote_end=None,
                        summary="Stripe checkout.",
                    )
                ]
            )
        ]
    )
    stmts_d, warn_d = asyncio.run(extract_statements(dup_text, specs, llm_dup))
    assert stmts_d == []
    assert len(warn_d) == 1
    assert "duplicate" in warn_d[0]

    # 4. Duplicate quote with valid disambiguating offset hints -> resolves to second mention
    second_s = dup_text.rindex("Stripe checkout")
    second_e = second_s + len("Stripe checkout")
    llm_disambig = _StubExtractorLLM(
        [
            ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="payment_gateway",
                        quote="Stripe checkout",
                        quote_start=second_s,
                        quote_end=second_e,
                        summary="Second mention.",
                    )
                ]
            )
        ]
    )
    stmts_ok, warn_ok = asyncio.run(extract_statements(dup_text, specs, llm_disambig))
    assert warn_ok == []
    assert len(stmts_ok) == 1
    assert (stmts_ok[0].quote_start, stmts_ok[0].quote_end) == (second_s, second_e)
