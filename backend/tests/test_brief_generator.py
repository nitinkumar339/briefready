"""Unit tests for Stage 7 Brief Generator resolved-evidence selection."""

from __future__ import annotations

from app.pipeline.brief_generator import TO_BE_CONFIRMED, generate_brief
from app.schemas.analysis import (
    Evidence,
    Finding,
    ResolutionEvent,
    ResolutionMetadata,
)


def test_resolved_unclear_payment_gateway_uses_only_client_answer_and_preserves_history() -> None:
    orig_ev = Evidence(
        source="original_request",
        source_id="original_request",
        quote="online payments",
        quote_start=20,
        quote_end=35,
    )
    ans_ev = Evidence(
        source="client_answer",
        source_id="ans_pay_1",
        quote="Stripe Checkout",
        quote_start=0,
        quote_end=15,
    )
    finding = Finding(
        finding_id="finding:payment_gateway",
        parameter_id="payment_gateway",
        label="Payment Gateway",
        status="Confirmed",
        evidence=[ans_ev, orig_ev],
        resolution=ResolutionMetadata(
            state="resolved",
            history=[
                ResolutionEvent(
                    previous_status="Unclear",
                    new_status="Confirmed",
                    source="client_answer",
                    source_id="ans_pay_1",
                    evidence_index=0,
                    explanation="Resolved via client answer.",
                )
            ],
        ),
        quote="Stripe Checkout",
        quote_start=0,
        quote_end=15,
        quote_2="online payments",
        quote_2_start=20,
        quote_2_end=35,
        reason="Clarified Stripe.",
        priority="Important",
        applicability="Applicable",
    )

    brief = generate_brief("Website", [finding])
    assert brief.payment_gateway == "Stripe Checkout"
    # Superseded evidence and transition history on the Finding remain intact
    assert len(finding.evidence) == 2
    assert finding.evidence[1].quote == "online payments"
    assert finding.resolution is not None
    assert len(finding.resolution.history) == 1


def test_resolved_timeline_omits_superseded_vague_phrase_from_original_request() -> None:
    finding = Finding(
        finding_id="finding:timeline",
        parameter_id="timeline",
        label="Timeline",
        status="Confirmed",
        evidence=[
            Evidence(
                source="client_answer",
                source_id="ans_tl_1",
                quote="Launch on May 15",
                quote_start=0,
                quote_end=16,
            ),
            Evidence(
                source="original_request",
                source_id="original_request",
                quote="probably next month",
                quote_start=10,
                quote_end=29,
            ),
        ],
        resolution=ResolutionMetadata(
            state="resolved",
            history=[
                ResolutionEvent(
                    previous_status="Unclear",
                    new_status="Confirmed",
                    source="client_answer",
                    source_id="ans_tl_1",
                    evidence_index=0,
                    explanation="Resolved vague timeline.",
                )
            ],
        ),
        quote="Launch on May 15",
        quote_start=0,
        quote_end=16,
        quote_2="probably next month",
        quote_2_start=10,
        quote_2_end=29,
        reason="Specific target date provided.",
        priority="Blocker",
        applicability="Applicable",
    )

    brief = generate_brief("Website", [finding])
    assert brief.timeline == "Launch on May 15"
    assert "probably next month" not in brief.timeline


def test_resolved_multiple_client_answers_for_list_field_are_all_included() -> None:
    finding = Finding(
        finding_id="finding:features",
        parameter_id="features",
        label="Features",
        status="Confirmed",
        evidence=[
            Evidence(
                source="client_answer",
                source_id="ans_feat_1",
                quote="Contact form",
                quote_start=0,
                quote_end=12,
            ),
            Evidence(
                source="client_answer",
                source_id="ans_feat_2",
                quote="Blog section",
                quote_start=0,
                quote_end=12,
            ),
            Evidence(
                source="original_request",
                source_id="original_request",
                quote="basic features",
                quote_start=5,
                quote_end=19,
            ),
        ],
        resolution=ResolutionMetadata(
            state="resolved",
            history=[
                ResolutionEvent(
                    previous_status="Unclear",
                    new_status="Confirmed",
                    source="client_answer",
                    source_id="ans_feat_1",
                    evidence_index=0,
                    explanation="Features clarified.",
                )
            ],
        ),
        quote="Contact form",
        quote_start=0,
        quote_end=12,
        quote_2="Blog section",
        quote_2_start=0,
        quote_2_end=12,
        reason="Features listed.",
        priority="Important",
        applicability="Applicable",
    )

    brief = generate_brief("Website", [finding])
    assert brief.features == ["Contact form", "Blog section"]


def test_unclear_finding_with_client_answer_is_excluded_from_brief() -> None:
    finding = Finding(
        finding_id="finding:timeline",
        parameter_id="timeline",
        label="Timeline",
        status="Unclear",
        evidence=[
            Evidence(
                source="client_answer",
                source_id="ans_tl_vague",
                quote="ASAP",
                quote_start=0,
                quote_end=4,
            )
        ],
        resolution=ResolutionMetadata(state="unresolved", history=[]),
        quote="ASAP",
        quote_start=0,
        quote_end=4,
        reason="Still vague.",
        priority="Blocker",
        applicability="Applicable",
        vague_term="ASAP",
    )

    brief = generate_brief("Website", [finding])
    assert brief.timeline == TO_BE_CONFIRMED
