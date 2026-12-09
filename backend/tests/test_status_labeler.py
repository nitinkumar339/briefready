"""Unit tests for Stage 4 Status Labeler statement-ID attribution, offsets, isolation, and retries."""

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

    ev, matched, start, end = _attach_verified_source_evidence(
        "Need a portfolio website.", "portfolio website", "original_request", "original_request"
    )
    assert len(ev) == 1
    assert matched == "portfolio website"
    assert (start, end) == (7, 24)


def test_statement_id_attribution_verifies_stage3_quote_and_offsets_without_echoing_quote() -> None:
    specs = select_parameters("Website", 0.9)
    text = "Build an E-Commerce Website with a $5,000 budget; updated scope: no login."
    second_no_login = text.index("no login")
    stmts = [
        ExtractedStatement(
            parameter_id="website_type",
            quote="e-commerce website",  # case-insensitive match recovered from source text
            summary="Wants e-commerce site.",
        ),
        ExtractedStatement(
            parameter_id="budget",
            quote="$5,000 budget",
            quote_start=35,
            quote_end=48,
            summary="Budget is $5,000.",
        ),
        ExtractedStatement(
            parameter_id="user_authentication",
            quote="no login",
            quote_start=second_no_login,
            quote_end=second_no_login + len("no login"),
            summary="No login needed.",
        ),
    ]

    llm = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        statement_id="stmt_1",
                        status="Confirmed",
                        reason="Explicit website type.",
                    ),
                    LabeledFindingDraft(
                        statement_id="stmt_2",
                        status="Confirmed",
                        reason="Explicit budget.",
                    ),
                    LabeledFindingDraft(
                        statement_id="stmt_3",
                        status="Confirmed",
                        reason="Explicit auth policy.",
                    ),
                ]
            )
        ]
    )

    findings, warnings = asyncio.run(label_statuses(text, stmts, specs, llm))
    assert warnings == []
    assert "stmt_1" in llm.last_prompt
    assert "stmt_2" in llm.last_prompt
    assert len(findings) == 3

    wt, bg, auth = findings
    assert wt.parameter_id == "website_type"
    assert wt.label == "Website Type"
    assert wt.priority == "Blocker"
    assert wt.quote == "E-Commerce Website"
    assert wt.quote_start == 9
    assert wt.quote_end == 27
    assert text[wt.quote_start:wt.quote_end] == wt.quote
    assert wt.evidence[0].quote == "E-Commerce Website"

    assert bg.parameter_id == "budget"
    assert bg.quote == "$5,000 budget"
    assert (bg.quote_start, bg.quote_end) == (35, 48)
    assert text[bg.quote_start:bg.quote_end] == bg.quote

    assert auth.parameter_id == "user_authentication"
    assert auth.quote == "no login"
    assert (auth.quote_start, auth.quote_end) == (second_no_login, second_no_login + len("no login"))


def test_unknown_duplicate_and_ineligible_statement_ids_rejected() -> None:
    specs = [s for s in select_parameters("Website", 0.9) if s.id == "website_type"]
    text = "Build an e-commerce website."
    stmts = [
        ExtractedStatement(
            parameter_id="website_type",
            quote="e-commerce website",
            summary="Site type.",
        ),
        ExtractedStatement(
            parameter_id="timeline",  # not in filtered applicable specs
            quote="website",
            summary="Wrong param.",
        ),
    ]
    llm = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        statement_id="stmt_1",
                        status="Confirmed",
                        reason="Valid first draft.",
                    ),
                    LabeledFindingDraft(
                        statement_id="stmt_1",
                        status="Unclear",
                        reason="Duplicate statement ID.",
                    ),
                    LabeledFindingDraft(
                        statement_id="stmt_99",
                        status="Confirmed",
                        reason="Unknown statement ID.",
                    ),
                    LabeledFindingDraft(
                        statement_id="stmt_2",
                        status="Confirmed",
                        reason="Ineligible parameter.",
                    ),
                ]
            )
        ]
    )

    findings, warnings = asyncio.run(label_statuses(text, stmts, specs, llm))
    assert len(findings) == 1
    assert findings[0].status == "Confirmed"
    assert len(warnings) == 3
    assert any("duplicate" in w.lower() for w in warnings)
    assert any("unknown" in w.lower() for w in warnings)
    assert any("ineligible" in w.lower() for w in warnings)


def test_invalid_stage3_quote_or_ambiguous_offsets_rejected_without_unverified_evidence() -> None:
    specs = select_parameters("Website", 0.9)
    text = "Part A has Stripe checkout; Part B also mentions Stripe checkout later."
    stmts = [
        ExtractedStatement(
            parameter_id="payment_gateway",
            quote="Stripe checkout",
            quote_start=32,  # Wrong offset hint on repeated phrase -> ambiguous
            quote_end=47,
            summary="Stripe checkout mentioned.",
        ),
        ExtractedStatement(
            parameter_id="budget",
            quote="imagined $10k budget",  # Fabricated Stage 3 quote
            quote_start=5,
            quote_end=25,
            summary="Budget imagined.",
        ),
    ]
    llm = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        statement_id="stmt_1",
                        status="Confirmed",
                        reason="Ambiguous repeated phrase.",
                    ),
                    LabeledFindingDraft(
                        statement_id="stmt_2",
                        status="Confirmed",
                        reason="Fabricated quote.",
                    ),
                ]
            )
        ]
    )

    findings, warnings = asyncio.run(label_statuses(text, stmts, specs, llm))
    assert findings == []
    assert len(warnings) == 2
    assert all("Rejected ungrounded statement" in w for w in warnings)


def test_missing_findings_never_contain_fabricated_evidence_or_offsets() -> None:
    specs = select_parameters("Website", 0.9)
    text = "Need a company website."
    stmts = [
        ExtractedStatement(
            parameter_id="timeline",
            quote="company website",
            summary="Timeline missing.",
        )
    ]
    llm = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        statement_id="stmt_1",
                        status="Missing",
                        reason="Not specified.",
                        vague_term="soon",
                    )
                ]
            )
        ]
    )

    findings, warnings = asyncio.run(label_statuses(text, stmts, specs, llm))
    assert warnings == []
    tl = findings[0]
    assert tl.status == "Missing"
    assert tl.evidence == []
    assert tl.quote is None
    assert tl.quote_start is None
    assert tl.quote_end is None
    assert tl.vague_term is None


def test_source_isolation_between_original_request_and_client_answer() -> None:
    specs = select_parameters("Website", 0.9)
    orig_text = "We need an e-commerce website."
    ans_text = "Target launch in 6 weeks."
    timeline_specs = [s for s in specs if s.id == "timeline"]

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
                        statement_id="stmt_1",
                        status="Confirmed",
                        reason="Clarified in client answer.",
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
    assert "6 weeks" in llm_ans.last_prompt
    assert "e-commerce website" not in llm_ans.last_prompt
    ev = findings[0].evidence[0]
    assert ev.source == "client_answer"
    assert ev.source_id == "ans_tl_1"
    assert ev.quote == "6 weeks"
    assert ans_text[ev.quote_start:ev.quote_end] == "6 weeks"

    llm_orig = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        statement_id="stmt_1",
                        status="Confirmed",
                        reason="From original request.",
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

    llm_tl = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        statement_id="stmt_1",
                        status="Confirmed",
                        reason="Confirmed date.",
                    )
                ]
            )
        ]
    )
    tl_stmts = [
        ExtractedStatement(
            parameter_id="timeline",
            quote="June 30",
            summary="Launch June 30.",
            source="client_answer",
            source_id="ans_tl",
        )
    ]
    tl_findings, _ = asyncio.run(
        label_statuses(
            "Launch by June 30.",
            tl_stmts,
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
                        statement_id="stmt_1",
                        status="Confirmed",
                        reason="Clarified auth.",
                    )
                ]
            )
        ]
    )
    auth_stmts = [
        ExtractedStatement(
            parameter_id="user_authentication",
            quote="Require user login",
            summary="Require login.",
            source="client_answer",
            source_id="ans_auth",
        )
    ]
    auth_findings, _ = asyncio.run(
        label_statuses(
            "Require user login for members.",
            auth_stmts,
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
    stmts = [
        ExtractedStatement(
            parameter_id="user_authentication",
            quote="user login",
            summary="User login mentioned.",
        )
    ]
    llm = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        statement_id="stmt_1",
                        status="Confirmed",
                        reason="Picked one side.",
                    )
                ]
            )
        ]
    )

    findings, _ = asyncio.run(
        label_statuses(
            text,
            stmts,
            specs,
            llm,
            source="original_request",
            source_id="original_request",
            previous_findings=[prev_conflict],
        )
    )
    assert findings[0].status == "Unclear"
    assert findings[0].finding_id == "conflict:no_login_vs_auth_required"


def test_empty_source_statements_short_circuits_without_calling_llm() -> None:
    specs = select_parameters("Website", 0.9)
    llm = _StubStatusLLM([])
    findings, warnings = asyncio.run(label_statuses("Need a website.", [], specs, llm))
    assert llm.calls == 0
    assert findings == []
    assert warnings == []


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

    llm_recover = _StubStatusLLM(
        [
            LLMInvalidResponseError("Malformed 1"),
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        statement_id="stmt_1",
                        status="Confirmed",
                        reason="Recovered.",
                    )
                ]
            ),
        ]
    )
    res_rec, warn_rec = asyncio.run(label_statuses(text, stmts, specs, llm_recover))
    assert llm_recover.calls == 2
    assert warn_rec == []
    assert res_rec[0].status == "Confirmed"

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
    stmts = [
        ExtractedStatement(
            parameter_id="website_type",
            quote="website",
            summary="Needs website.",
        )
    ]
    llm = _StubStatusLLM([exc])
    with pytest.raises(type(exc)):
        asyncio.run(label_statuses("Need a website.", stmts, specs, llm))
    assert llm.calls == 1


def test_status_labeler_vague_term_kb_presence_case_and_status_preservation() -> None:
    specs = select_parameters("Website", 0.9)
    text = (
        "Build a company website supporting modern browsers, with a MODERN layout, "
        "custom features, and target launch TBD."
    )
    stmts = [
        ExtractedStatement(
            parameter_id="responsive_requirements",
            quote="modern browsers",
            summary="Browser support.",
        ),
        ExtractedStatement(
            parameter_id="design_direction",
            quote="MODERN layout",
            summary="Layout style.",
        ),
        ExtractedStatement(
            parameter_id="features",
            quote="custom features",
            summary="Features unclear.",
        ),
        ExtractedStatement(
            parameter_id="timeline",
            quote="target launch TBD",
            summary="Timeline TBD.",
        ),
    ]

    llm = _StubStatusLLM(
        [
            StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        statement_id="stmt_1",
                        status="Confirmed",
                        reason="Browser target.",
                        vague_term="modern",  # context exception "modern browsers" -> cleared
                    ),
                    LabeledFindingDraft(
                        statement_id="stmt_2",
                        status="Unclear",
                        reason="Subjective look.",
                        vague_term="modern",  # valid KB term present (case-insensitive) -> kept
                    ),
                    LabeledFindingDraft(
                        statement_id="stmt_3",
                        status="Unclear",
                        reason="Features need details.",
                        vague_term="made_up_term",  # unknown term -> cleared, Unclear preserved
                    ),
                    LabeledFindingDraft(
                        statement_id="stmt_4",
                        status="Unclear",
                        reason="No date given.",
                        vague_term="ASAP",  # valid KB term NOT in quote -> cleared, Unclear preserved
                    ),
                ]
            )
        ]
    )

    findings, warnings = asyncio.run(label_statuses(text, stmts, specs, llm))
    assert warnings == []
    by_param = {f.parameter_id: f for f in findings}

    assert by_param["responsive_requirements"].status == "Confirmed"
    assert by_param["responsive_requirements"].vague_term is None

    assert by_param["design_direction"].status == "Unclear"
    assert by_param["design_direction"].vague_term == "modern"

    assert by_param["features"].status == "Unclear"
    assert by_param["features"].vague_term is None

    assert by_param["timeline"].status == "Unclear"
    assert by_param["timeline"].vague_term is None

