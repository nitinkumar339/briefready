"""Unit tests for Task 4 Pydantic schemas and backward-compatible exports."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas import (
    DRAFT_NOTICE,
    TO_BE_CONFIRMED,
    AnalysisResult,
    AnalyzeRequest,
    BriefExportRequest,
    BriefExportResponse,
    ClientAnswer,
    ErrorResponse,
    Evidence,
    Finding,
    ProjectBrief,
    Question,
    ResolutionEvent,
    ResolutionMetadata,
)


def test_client_answer_valid_creation() -> None:
    ans = ClientAnswer(
        answer_id="  ans_01  ",
        parameter_id=" timeline ",
        text=" Launch in 6 weeks ",
    )
    assert ans.answer_id == "ans_01"
    assert ans.parameter_id == "timeline"
    assert ans.text == "Launch in 6 weeks"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"answer_id": "", "parameter_id": "timeline", "text": "6 weeks"},
        {"answer_id": "   ", "parameter_id": "timeline", "text": "6 weeks"},
        {"answer_id": "ans_01", "parameter_id": "   ", "text": "6 weeks"},
        {"answer_id": "ans_01", "parameter_id": "timeline", "text": ""},
        {"answer_id": "ans_01", "parameter_id": "timeline", "text": "  \n\t "},
    ],
)
def test_client_answer_rejects_blank_fields(kwargs: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        ClientAnswer(**kwargs)


def test_analyze_request_rejects_duplicate_answer_ids() -> None:
    with pytest.raises(ValidationError, match="Duplicate answer_id"):
        AnalyzeRequest(
            text="Need a bakery website.",
            client_answers=[
                ClientAnswer(answer_id="ans_1", parameter_id="timeline", text="4 weeks"),
                ClientAnswer(answer_id="ans_1", parameter_id="budget", text="$2,000"),
            ],
        )


def test_evidence_valid_creation() -> None:
    text = "I need e-commerce website with online payments."
    quote = "e-commerce website"
    ev_req = Evidence(
        source="original_request",
        source_id="original_request",
        quote=quote,
        quote_start=7,
        quote_end=25,
    )
    assert text[ev_req.quote_start : ev_req.quote_end] == ev_req.quote

    ev_ans = Evidence(
        source="client_answer",
        source_id="ans_timeline_01",
        quote="Launch in 6 weeks",
        quote_start=0,
        quote_end=17,
    )
    assert ev_ans.source == "client_answer"
    assert ev_ans.source_id == "ans_timeline_01"


@pytest.mark.parametrize(
    "kwargs",
    [
        # quote_end <= quote_start
        {
            "source": "original_request",
            "source_id": "original_request",
            "quote": "abc",
            "quote_start": 5,
            "quote_end": 5,
        },
        {
            "source": "original_request",
            "source_id": "original_request",
            "quote": "abc",
            "quote_start": 6,
            "quote_end": 3,
        },
        # negative start
        {
            "source": "original_request",
            "source_id": "original_request",
            "quote": "abc",
            "quote_start": -1,
            "quote_end": 2,
        },
        # span length != len(quote)
        {
            "source": "client_answer",
            "source_id": "ans_01",
            "quote": "6 weeks",
            "quote_start": 0,
            "quote_end": 10,
        },
        # empty quote
        {
            "source": "original_request",
            "source_id": "original_request",
            "quote": "",
            "quote_start": 0,
            "quote_end": 1,
        },
    ],
)
def test_evidence_rejects_invalid_offsets(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Evidence(**kwargs)  # type: ignore[arg-type]


def test_resolution_event_and_metadata_valid() -> None:
    ev_transition = ResolutionEvent(
        previous_status="Missing",
        new_status="Confirmed",
        source="client_answer",
        source_id="ans_01",
        evidence_index=0,
        explanation="Resolved via verified client answer.",
    )
    sys_transition = ResolutionEvent(
        previous_status="Confirmed",
        new_status="Conflict",
        source="conflict_rule",
        source_id="no_login_vs_auth_required",
        evidence_index=None,
        explanation="Contradictory auth requirement detected.",
    )
    meta = ResolutionMetadata(state="reopened", history=[ev_transition, sys_transition])
    assert meta.state == "reopened"
    assert len(meta.history) == 2
    assert meta.history[0].evidence_index == 0
    assert meta.history[1].evidence_index is None


def test_finding_creation_with_new_fields() -> None:
    finding = Finding(
        finding_id="finding:timeline",
        parameter_id="timeline",
        label="Timeline",
        status="Confirmed",
        evidence=[
            Evidence(
                source="client_answer",
                source_id="ans_01",
                quote="Launch in 6 weeks",
                quote_start=0,
                quote_end=17,
            )
        ],
        resolution=ResolutionMetadata(
            state="resolved",
            history=[
                ResolutionEvent(
                    previous_status="Missing",
                    new_status="Confirmed",
                    source="client_answer",
                    source_id="ans_01",
                    evidence_index=0,
                    explanation="Verified clarification.",
                )
            ],
        ),
        quote="Launch in 6 weeks",
        quote_start=0,
        quote_end=17,
        reason="Confirmed via client clarification.",
        priority="Blocker",
        applicability="Applicable",
    )
    assert finding.finding_id == "finding:timeline"
    assert len(finding.evidence) == 1
    assert finding.resolution is not None
    assert finding.resolution.state == "resolved"
    assert finding.quote == "Launch in 6 weeks"


def test_finding_creation_without_finding_id_backward_compatible() -> None:
    finding = Finding(
        parameter_id="website_type",
        label="Website Type",
        status="Confirmed",
        quote="bakery website",
        quote_start=10,
        quote_end=24,
        reason="Explicitly stated.",
        priority="Blocker",
        applicability="Applicable",
    )
    assert finding.finding_id == ""
    assert finding.evidence == []
    assert finding.resolution is None
    assert finding.quote == "bakery website"


def test_analyze_request_with_structured_client_answers() -> None:
    req = AnalyzeRequest(
        text="Need an e-commerce website.",
        client_answers=[
            ClientAnswer(answer_id="ans_1", parameter_id="features", text="Include wishlists"),
            ClientAnswer(answer_id="ans_2", parameter_id="features", text="Include order tracking"),
        ],
    )
    assert len(req.client_answers) == 2
    assert all(a.parameter_id == "features" for a in req.client_answers)
    assert req.previous_findings == []


def test_analyze_request_with_previous_findings() -> None:
    prev = Finding(
        finding_id="finding:timeline",
        parameter_id="timeline",
        label="Timeline",
        status="Missing",
        reason="Not specified.",
        priority="Blocker",
        applicability="Applicable",
    )
    req = AnalyzeRequest(
        text="Need a website.",
        previous_findings=[prev],
    )
    assert len(req.previous_findings) == 1
    assert req.previous_findings[0].finding_id == "finding:timeline"


def test_analyze_request_defaults_empty_lists() -> None:
    req = AnalyzeRequest(text="  Build a portfolio site.  ")
    assert req.text == "Build a portfolio site."
    assert req.client_answers == []
    assert req.previous_findings == []


def test_existing_schema_behavior_and_backward_compatibility() -> None:
    with pytest.raises(ValidationError):
        AnalyzeRequest(text="   ")
    with pytest.raises(ValidationError):
        AnalyzeRequest(text="x" * 5001)

    brief = ProjectBrief()
    assert brief.draft_notice == DRAFT_NOTICE
    assert brief.timeline == TO_BE_CONFIRMED
    assert brief.features == [TO_BE_CONFIRMED]

    result = AnalysisResult(
        project_type="Website",
        classification_confidence=0.9,
        findings=[],
        questions=[Question(parameter_id="budget", text="What is your budget?", priority="Blocker")],
        brief=brief,
        warnings=[],
    )
    assert result.project_type == "Website"

    export_req = BriefExportRequest(brief=brief)
    export_resp = BriefExportResponse(formatted_text="# Brief", format=export_req.format)
    err = ErrorResponse(detail="Bad gateway", error_code="UPSTREAM_AI_ERROR")
    assert export_resp.format == "markdown"
    assert err.error_code == "UPSTREAM_AI_ERROR"
