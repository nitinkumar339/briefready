"""Unit tests for Stage 4 Status Labeler offsets, source isolation, scoping, and retries."""

from __future__ import annotations

import asyncio
import inspect

import pytest

from app.pipeline.extractor import ExtractedStatement
from app.pipeline.parameter_selector import select_parameters
from app.pipeline.status_labeler import (
    LabeledFindingDraft,
    StatusLabelerOutput,
    _attach_verified_source_evidence,
    label_statuses,
)
from app.schemas.analysis import (
    Evidence,
    Finding,
    ResolutionEvent,
    ResolutionMetadata,
)
from app.services.llm_client import (
    LLMInvalidResponseError,
    LLMModelNotFoundError,
    LLMTimeoutError,
    LLMUnavailableError,
)


class _StubStatusLLM:
    """Stub LLM returning scripted StatusLabelerOutput payloads or exceptions."""

    def __init__(self, responses: list[StatusLabelerOutput | Exception]) -> None:
        self._responses = list(responses)
        self.calls = 0
        self.last_prompt = ""

    async def generate_json(self, prompt: str, schema, system_prompt: str = ""):
        assert schema is StatusLabelerOutput
        self.calls += 1
        self.last_prompt = prompt
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_public_status_labeler_interface_preserved() -> None:
    sig = inspect.signature(label_statuses)
    assert list(sig.parameters.keys()) == [
        "text",
        "statements",
        "parameter_specs",
        "llm_client",
        "source",
        "source_id",
        "previous_findings",
    ]
    assert sig.parameters["source"].kind == inspect.Parameter.KEYWORD_ONLY
    assert sig.parameters["source"].default == "original_request"
    assert sig.parameters["source_id"].kind == inspect.Parameter.KEYWORD_ONLY
    assert sig.parameters["source_id"].default == "original_request"
    assert sig.parameters["previous_findings"].kind == inspect.Parameter.KEYWORD_ONLY
    assert sig.parameters["previous_findings"].default is None

    # Positional 4-arg helper signature remains compatible
    ev, matched, start, end = _attach_verified_source_evidence(
        "Need a portfolio website.", "portfolio website", "original_request", "original_request"
    )
    assert len(ev) == 1
    assert matched == "portfolio website"
    assert (start, end) == (7, 24)


def test_correct_quote_and_zero_based_offset_verification() -> None:
    specs = select_parameters("Website", 0.9)
    text = "Build an E-Commerce Website with a $5,000 budget."
    llm = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        parameter_id="website_type",
                        label="Website Type",
                        status="Confirmed",
                        quote="e-commerce website",  # case-insensitive match
                        reason="Explicit website type.",
                        priority="Blocker",
                    ),
                    LabeledFindingDraft(
                        parameter_id="budget",
                        label="Budget",
                        status="Confirmed",
                        quote="$5,000 budget",
                        quote_start=35,
                        quote_end=48,
                        reason="Explicit budget.",
                        priority="Blocker",
                    ),
                ]
            )
        ]
    )

    findings, warnings = asyncio.run(label_statuses(text, [], specs, llm))
    assert warnings == []
    wt, bg = findings
    assert wt.quote == "E-Commerce Website"
    assert wt.quote_start == 9
    assert wt.quote_end == 27
    assert text[wt.quote_start:wt.quote_end] == wt.quote
    assert wt.evidence[0].quote == "E-Commerce Website"

    assert bg.quote == "$5,000 budget"
    assert bg.quote_start == 35
    assert bg.quote_end == 48
    assert text[bg.quote_start:bg.quote_end] == bg.quote


def test_repeated_phrase_resolved_using_valid_draft_or_statement_offset_hints() -> None:
    specs = select_parameters("Website", 0.9)
    text = "Old spec mentioned no login; updated scope says: no login is required."
    second_start = text.rindex("no login")
    second_end = second_start + len("no login")

    # Case 1: Draft carries valid offset hint pointing to second occurrence
    llm_draft_hint = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        parameter_id="user_authentication",
                        label="User Authentication",
                        status="Confirmed",
                        quote="no login",
                        quote_start=second_start,
                        quote_end=second_end,
                        reason="Confirmed from second clause.",
                        priority="Important",
                    )
                ]
            )
        ]
    )
    res1, warn1 = asyncio.run(label_statuses(text, [], specs, llm_draft_hint))
    assert warn1 == []
    assert res1[0].quote_start == second_start
    assert res1[0].quote_end == second_end
    assert res1[0].evidence[0].quote_start == second_start

    # Case 2: Draft omits offsets, grounded ExtractedStatement supplies exact hint
    stmts = [
        ExtractedStatement(
            parameter_id="user_authentication",
            quote="no login",
            quote_start=second_start,
            quote_end=second_end,
            summary="No login in updated scope.",
            source="original_request",
            source_id="original_request",
        )
    ]
    llm_stmt_hint = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        parameter_id="user_authentication",
                        label="User Authentication",
                        status="Confirmed",
                        quote="no login",
                        reason="Grounded via extracted statement.",
                        priority="Important",
                    )
                ]
            )
        ]
    )
    res2, warn2 = asyncio.run(label_statuses(text, stmts, specs, llm_stmt_hint))
    assert warn2 == []
    assert res2[0].quote_start == second_start
    assert res2[0].quote_end == second_end


def test_invalid_or_mismatched_offsets_and_no_unverified_offsets_when_empty() -> None:
    specs = select_parameters("Website", 0.9)
    text = "Part A has Stripe checkout; Part B also mentions Stripe checkout later."

    # Bad offset hint on a REPEATED phrase + fabricated quote must leave NO unverified offsets
    llm = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        parameter_id="payment_gateway",
                        label="Payment Gateway",
                        status="Confirmed",
                        quote="Stripe checkout",
                        quote_start=32,  # Between both occurrences -> ambiguous
                        quote_end=47,
                        reason="Ambiguous offset hint.",
                        priority="Optional",
                    ),
                    LabeledFindingDraft(
                        parameter_id="budget",
                        label="Budget",
                        status="Confirmed",
                        quote="imagined $10k budget",  # Not in source text
                        quote_start=5,
                        quote_end=25,
                        reason="Hallucinated quote + offsets.",
                        priority="Blocker",
                    ),
                ]
            )
        ]
    )

    findings, warnings = asyncio.run(label_statuses(text, [], specs, llm))
    assert len(findings) == 2
    assert len(warnings) == 2
    for finding in findings:
        assert finding.evidence == []
        assert finding.quote is None
        assert finding.quote_start is None
        assert finding.quote_end is None


def test_missing_findings_never_contain_fabricated_evidence_or_offsets() -> None:
    specs = select_parameters("Website", 0.9)
    text = "Need a company website."
    llm = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        parameter_id="timeline",
                        label="Timeline",
                        status="Missing",
                        quote="fabricated quote",
                        quote_start=0,
                        quote_end=16,
                        reason="Not specified.",
                        priority="Blocker",
                    )
                ]
            )
        ]
    )

    findings, warnings = asyncio.run(label_statuses(text, [], specs, llm))
    assert warnings == []
    tl = findings[0]
    assert tl.status == "Missing"
    assert tl.evidence == []
    assert tl.quote is None
    assert tl.quote_start is None
    assert tl.quote_end is None


def test_source_isolation_between_original_request_and_client_answer() -> None:
    specs = select_parameters("Website", 0.9)
    orig_text = "We need an e-commerce website."
    ans_text = "Target launch in 6 weeks."
    timeline_specs = [s for s in specs if s.id == "timeline"]

    # Pass an unrelated statement from original_request alongside client_answer
    mixed_statements = [
        ExtractedStatement(
            parameter_id="website_type",
            quote="e-commerce website",
            quote_start=11,
            quote_end=29,
            summary="From original request.",
            source="original_request",
            source_id="original_request",
        ),
        ExtractedStatement(
            parameter_id="timeline",
            quote="6 weeks",
            quote_start=17,
            quote_end=24,
            summary="From client answer.",
            source="client_answer",
            source_id="ans_tl_1",
        ),
    ]

    llm_ans = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        parameter_id="timeline",
                        label="Timeline",
                        status="Confirmed",
                        quote="6 weeks",
                        reason="Clarified in client answer.",
                        priority="Blocker",
                    )
                ]
            )
        ]
    )

    findings, warnings = asyncio.run(
        label_statuses(
            ans_text,
            mixed_statements,
            timeline_specs,
            llm_ans,
            source="client_answer",
            source_id="ans_tl_1",
        )
    )
    assert warnings == []
    # Prompt saw the client answer statement and NOT unrelated original text offsets
    assert "6 weeks" in llm_ans.last_prompt
    ev = findings[0].evidence[0]
    assert ev.source == "client_answer"
    assert ev.source_id == "ans_tl_1"
    assert ev.quote == "6 weeks"
    assert ans_text[ev.quote_start:ev.quote_end] == "6 weeks"

    # Also test filtering out foreign client_answer statements during original_request pass
    llm_orig = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        parameter_id="website_type",
                        label="Website Type",
                        status="Confirmed",
                        quote="e-commerce website",
                        reason="From original request.",
                        priority="Blocker",
                    )
                ]
            )
        ]
    )
    orig_findings, _ = asyncio.run(
        label_statuses(
            orig_text,
            mixed_statements,
            specs,
            llm_orig,
            source="original_request",
            source_id="original_request",
        )
    )
    assert "ans_tl_1" not in llm_orig.last_prompt
    assert orig_findings[0].evidence[0].source == "original_request"
    assert orig_findings[0].evidence[0].source_id == "original_request"


def test_previous_findings_scoping_preserves_relevant_conflict_and_excludes_unrelated() -> None:
    specs = select_parameters("Website", 0.9)
    timeline_specs = [s for s in specs if s.id == "timeline"]
    auth_specs = [s for s in specs if s.id == "user_authentication"]

    unrelated_conflict = Finding(
        finding_id="conflict:no_login_vs_auth_required",
        parameter_id="user_authentication",
        label="User Authentication",
        status="Conflict",
        reason="No login vs member portal.",
        priority="Blocker",
        applicability="Applicable",
    )
    relevant_timeline = Finding(
        finding_id="finding:timeline",
        parameter_id="timeline",
        label="Timeline",
        status="Missing",
        reason="Previously missing.",
        priority="Blocker",
        applicability="Applicable",
        resolution=ResolutionMetadata(
            state="unresolved",
            history=[
                ResolutionEvent(
                    previous_status="Unclear",
                    new_status="Missing",
                    source="validator",
                    source_id="validator",
                    evidence_index=None,
                    explanation="Prior transition.",
                )
            ],
        ),
    )

    # Evaluating timeline client_answer MUST NOT inject unrelated user_authentication Conflict
    llm_tl = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        parameter_id="timeline",
                        label="Timeline",
                        status="Confirmed",
                        quote="June 30",
                        reason="Confirmed date.",
                        priority="Blocker",
                    )
                ]
            )
        ]
    )
    tl_findings, _ = asyncio.run(
        label_statuses(
            "Launch by June 30.",
            [],
            timeline_specs,
            llm_tl,
            source="client_answer",
            source_id="ans_tl",
            previous_findings=[unrelated_conflict, relevant_timeline],
        )
    )
    assert "conflict:no_login_vs_auth_required" not in llm_tl.last_prompt
    assert "finding:timeline" in llm_tl.last_prompt
    assert tl_findings[0].finding_id == "finding:timeline"
    assert tl_findings[0].resolution is not None
    assert len(tl_findings[0].resolution.history) == 1

    # Evaluating user_authentication client_answer MUST preserve relevant Conflict ID & history
    auth_conflict_with_history = unrelated_conflict.model_copy(
        update={
            "resolution": ResolutionMetadata(
                state="unresolved",
                history=[
                    ResolutionEvent(
                        previous_status="Confirmed",
                        new_status="Conflict",
                        source="conflict_rule",
                        source_id="no_login_vs_auth_required",
                        evidence_index=None,
                        explanation="Conflict opened.",
                    )
                ],
            )
        }
    )
    llm_auth = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        parameter_id="user_authentication",
                        label="User Authentication",
                        status="Confirmed",
                        quote="Require user login",
                        reason="Clarified auth.",
                        priority="Important",
                    )
                ]
            )
        ]
    )
    auth_findings, _ = asyncio.run(
        label_statuses(
            "Require user login for members.",
            [],
            auth_specs,
            llm_auth,
            source="client_answer",
            source_id="ans_auth",
            previous_findings=[auth_conflict_with_history],
        )
    )
    assert "conflict:no_login_vs_auth_required" in llm_auth.last_prompt
    assert auth_findings[0].finding_id == "conflict:no_login_vs_auth_required"
    assert auth_findings[0].resolution is not None
    assert auth_findings[0].resolution.history[0].source_id == "no_login_vs_auth_required"


def test_unresolved_contradiction_cannot_be_promoted_to_confirmed_on_original_request() -> None:
    specs = select_parameters("Website", 0.9)
    prev_conflict = Finding(
        finding_id="conflict:no_login_vs_auth_required",
        parameter_id="user_authentication",
        label="User Authentication",
        status="Conflict",
        evidence=[
            Evidence(
                source="original_request",
                source_id="original_request",
                quote="no login",
                quote_start=0,
                quote_end=8,
            )
        ],
        reason="Contradiction.",
        priority="Blocker",
        applicability="Applicable",
    )
    text = "no login but need user login."
    llm = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        parameter_id="user_authentication",
                        label="User Authentication",
                        status="Confirmed",
                        quote="user login",
                        reason="Picked one side.",
                        priority="Important",
                    )
                ]
            )
        ]
    )

    findings, _ = asyncio.run(
        label_statuses(
            text,
            [],
            specs,
            llm,
            source="original_request",
            source_id="original_request",
            previous_findings=[prev_conflict],
        )
    )
    assert findings[0].status == "Unclear"
    assert findings[0].finding_id == "conflict:no_login_vs_auth_required"


def test_bounded_retry_and_downgrade_fallback_behavior() -> None:
    specs = select_parameters("Website", 0.9)
    text = "Build a company website launching in 6 weeks."
    stmts = [
        ExtractedStatement(
            parameter_id="timeline",
            quote="in 6 weeks",
            quote_start=34,
            quote_end=44,
            summary="6 weeks timeline.",
            source="original_request",
            source_id="original_request",
        )
    ]

    # Single retry recovery
    llm_recover = _StubStatusLLM(
        [
            LLMInvalidResponseError("Malformed 1"),
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        parameter_id="timeline",
                        label="Timeline",
                        status="Confirmed",
                        quote="in 6 weeks",
                        reason="Recovered.",
                        priority="Blocker",
                    )
                ]
            ),
        ]
    )
    res_rec, warn_rec = asyncio.run(label_statuses(text, stmts, specs, llm_recover))
    assert llm_recover.calls == 2
    assert warn_rec == []
    assert res_rec[0].status == "Confirmed"

    # Exhaustion -> downgrade to Unclear with verified source evidence
    llm_fail = _StubStatusLLM(
        [
            LLMInvalidResponseError("Malformed 1"),
            LLMInvalidResponseError("Malformed 2"),
        ]
    )
    res_down, warn_down = asyncio.run(label_statuses(text, stmts, specs, llm_fail))
    assert llm_fail.calls == 2
    assert len(warn_down) == 1
    assert "downgraded to Unclear" in warn_down[0]
    assert len(res_down) == 1
    assert res_down[0].status == "Unclear"
    assert res_down[0].evidence[0].source == "original_request"
    assert res_down[0].quote == "in 6 weeks"
    assert (res_down[0].quote_start, res_down[0].quote_end) == (34, 44)


@pytest.mark.parametrize(
    "exc",
    [
        LLMUnavailableError("Provider unavailable"),
        LLMModelNotFoundError("Model missing"),
        LLMTimeoutError("Request timed out"),
    ],
)
def test_llm_exceptions_propagate_without_retry(exc: Exception) -> None:
    specs = select_parameters("Website", 0.9)
    llm = _StubStatusLLM([exc])
    with pytest.raises(type(exc)):
        asyncio.run(label_statuses("Need a website.", [], specs, llm))
    assert llm.calls == 1
