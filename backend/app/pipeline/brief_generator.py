"""Stage 7 — Deterministic Brief Generator (Ordinary Python).

Builds the draft project brief strictly from validated Confirmed findings.
Never calls an LLM. Unresolved fields always display 'To be confirmed'.
"""

from __future__ import annotations

from app.schemas.analysis import (
    DRAFT_NOTICE,
    Finding,
    ProjectBrief,
    Question,
    TO_BE_CONFIRMED,
)

_LIST_FIELDS = {"pages_and_scope", "features", "integrations"}
_STRING_FIELDS = {
    "project_objective",
    "target_audience",
    "website_type",
    "user_authentication",
    "payment_gateway",
    "design_direction",
    "responsive_requirements",
    "content_responsibility",
    "technology_constraints",
    "hosting_and_deployment",
    "timeline",
    "budget",
    "maintenance",
}


def generate_brief(
    project_type: str | None,
    validated_findings: list[Finding],
) -> ProjectBrief:
    """Assemble a template-based ProjectBrief from Confirmed findings only."""
    confirmed_by_param: dict[str, list[str]] = {}
    for finding in validated_findings:
        if finding.status != "Confirmed" or not finding.quote:
            continue
        quotes = [finding.quote]
        if finding.quote_2:
            quotes.append(finding.quote_2)
        confirmed_by_param.setdefault(finding.parameter_id, []).extend(quotes)

    data: dict[str, object] = {
        "draft_notice": DRAFT_NOTICE,
        "project_type": project_type or TO_BE_CONFIRMED,
    }

    for field in _STRING_FIELDS:
        values = confirmed_by_param.get(field)
        data[field] = "; ".join(dict.fromkeys(values)) if values else TO_BE_CONFIRMED

    for field in _LIST_FIELDS:
        values = confirmed_by_param.get(field)
        data[field] = list(dict.fromkeys(values)) if values else [TO_BE_CONFIRMED]

    return ProjectBrief(**data)


def format_brief_for_export(
    brief: ProjectBrief,
    questions: list[Question] | None = None,
    export_format: str = "markdown",
) -> str:
    """Format an edited ProjectBrief (and optional questions) for copy/export."""
    sections: list[tuple[str, str]] = [
        ("Project Type", brief.project_type),
        ("Project Objective", brief.project_objective),
        ("Target Audience", brief.target_audience),
        ("Website Type", brief.website_type),
        ("Pages and Scope", ", ".join(brief.pages_and_scope)),
        ("Features", ", ".join(brief.features)),
        ("User Authentication", brief.user_authentication),
        ("Payment Gateway", brief.payment_gateway),
        ("Design Direction", brief.design_direction),
        ("Responsive Requirements", brief.responsive_requirements),
        ("Integrations", ", ".join(brief.integrations)),
        ("Content Responsibility", brief.content_responsibility),
        ("Technology Constraints", brief.technology_constraints),
        ("Hosting and Deployment", brief.hosting_and_deployment),
        ("Timeline", brief.timeline),
        ("Budget", brief.budget),
        ("Maintenance", brief.maintenance),
    ]

    if export_format == "plain":
        lines = [f"PROJECT BRIEF ({brief.draft_notice})", "=" * 40]
        for label, value in sections:
            lines.append(f"{label}: {value}")
        if questions:
            lines.append("")
            lines.append("CLARIFICATION QUESTIONS")
            lines.append("-" * 24)
            for idx, q in enumerate(questions, start=1):
                lines.append(f"{idx}. [{q.priority}] ({q.parameter_id}) {q.text}")
        return "\n".join(lines)

    lines = [f"# Project Brief ({brief.draft_notice})", ""]
    for label, value in sections:
        lines.append(f"- **{label}:** {value}")
    if questions:
        lines.extend(["", "## Clarification Questions", ""])
        for idx, q in enumerate(questions, start=1):
            lines.append(f"{idx}. **[{q.priority}]** `{q.parameter_id}` — {q.text}")
    return "\n".join(lines)
