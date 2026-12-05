"""Unit tests for deterministic evidence validation."""

from __future__ import annotations

from app.schemas.analysis import (
    AnalyzeResponse,
    ConfirmedItem,
    DeliverableItem,
    MissingItem,
    ProjectBrief,
    QuestionItem,
    TO_BE_CONFIRMED,
    UnclearItem,
)
from app.services.evidence_validator import (
    is_evidence_in_request,
    validate_evidence,
)


def test_evidence_substring_validation() -> None:
    """Exact and whitespace-normalized quotes match; fabricated quotes fail."""
    request = "We need an e-commerce website\nwith online payments."
    assert is_evidence_in_request("e-commerce website with online payments", request) is True
    assert is_evidence_in_request("mobile app with Apple Pay", request) is False


def test_fabricated_evidence_detection_and_to_be_confirmed() -> None:
    """Items with fabricated evidence are stripped and unresolved brief fields default to 'To be confirmed'."""
    request = "I need a simple portfolio site."

    unvalidated = AnalyzeResponse(
        confirmed=[
            ConfirmedItem(
                id="conf-1",
                requirement="Build a simple portfolio site.",
                evidence="simple portfolio site",
                category="scope",
            ),
            ConfirmedItem(
                id="conf-2",
                requirement="Integrate Stripe payments.",
                evidence="must integrate Stripe checkout",
                category="payments",
            ),
        ],
        unclear=[
            UnclearItem(
                id="unc-1",
                item="Hosting provider",
                reason="Not specified.",
                evidence="hosted on AWS",
            )
        ],
        missing=[
            MissingItem(
                id="miss-1",
                item="Target launch date",
                impact="Needed for scheduling.",
            )
        ],
        questions=[
            QuestionItem(
                id="q-1",
                question="When do you want to launch?",
                priority="high",
                related_to="miss-1",
            )
        ],
        deliverables=[
            DeliverableItem(
                id="del-1",
                title="Portfolio Website",
                description="Static portfolio site.",
                status="confirmed",
            )
        ],
        project_brief=ProjectBrief(
            project_title="Portfolio Website",
            overview="A simple portfolio website.",
            objectives=["Showcase portfolio work"],
            target_users="N/A",
            confirmed_scope=["Portfolio website"],
            out_of_scope=[],
            timeline="TBD",
            budget="",
            constraints_and_assumptions=["none"],
        ),
    )

    validated = validate_evidence(request, unvalidated)

    assert len(validated.confirmed) == 1
    assert validated.confirmed[0].id == "conf-1"
    assert validated.unclear == []
    assert len(validated.missing) == 1
    assert validated.project_brief.target_users == TO_BE_CONFIRMED
    assert validated.project_brief.timeline == TO_BE_CONFIRMED
    assert validated.project_brief.budget == TO_BE_CONFIRMED
    assert validated.project_brief.out_of_scope == [TO_BE_CONFIRMED]
    assert validated.project_brief.constraints_and_assumptions == [TO_BE_CONFIRMED]


def test_all_confirmed_fabricated_downgrades_brief_and_deliverables() -> None:
    """If zero confirmed items survive evidence checks, brief scope and deliverables are downgraded."""
    request = "Looking for help with a project."

    unvalidated = AnalyzeResponse(
        confirmed=[
            ConfirmedItem(
                id="conf-1",
                requirement="Build a CRM dashboard.",
                evidence="need a custom CRM dashboard",
            )
        ],
        unclear=[],
        missing=[],
        questions=[],
        deliverables=[
            DeliverableItem(
                id="del-1",
                title="CRM Dashboard",
                description="Custom CRM.",
                status="confirmed",
            )
        ],
        project_brief=ProjectBrief(
            project_title="CRM Dashboard",
            overview="A CRM dashboard.",
            objectives=["Build CRM"],
            confirmed_scope=["CRM Dashboard"],
        ),
    )

    validated = validate_evidence(request, unvalidated)

    assert validated.confirmed == []
    assert validated.deliverables[0].status == "to_be_confirmed"
    assert validated.project_brief.project_title == TO_BE_CONFIRMED
    assert validated.project_brief.overview == TO_BE_CONFIRMED
    assert validated.project_brief.objectives == [TO_BE_CONFIRMED]
    assert validated.project_brief.confirmed_scope == [TO_BE_CONFIRMED]
