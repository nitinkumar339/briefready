"""Stage 7 — Deterministic Brief Generator (Ordinary Python).

Builds the draft project brief strictly from validated Confirmed findings.
Never calls an LLM. Unresolved fields always display 'To be confirmed'.
"""

from __future__ import annotations

from app.knowledge_base import load_kb_file
from app.schemas.analysis import (
    DRAFT_NOTICE,
    Finding,
    ProjectBrief,
    Question,
    TO_BE_CONFIRMED,
)

SUPPORTED_EXPORT_FORMATS = ("markdown", "plain")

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


def _is_supported_brief_project_type(project_type: str | None) -> bool:
    """Return True only if `project_type` is supported in the MVP domains KB."""
    if not project_type or not project_type.strip():
        return False

    target = project_type.strip().lower()
    domains_kb = load_kb_file("domains.json")
    for domain in domains_kb.get("domains", []):
        if not domain.get("supported_in_mvp", False):
            continue
        for ptype in domain.get("project_types", []):
            if (
                str(ptype.get("label", "")).strip().lower() == target
                and ptype.get("supported_in_mvp", False)
            ):
                return True
    return False


def _extract_confirmed_quotes(finding: Finding) -> list[str]:
    """Select brief quotes for a Confirmed finding, omitting superseded evidence on resolution."""
    resolved_via_client = finding.resolution is not None and any(
        ev.new_status == "Confirmed" and ev.source == "client_answer"
        for ev in finding.resolution.history
    )
    if resolved_via_client and finding.evidence:
        client_quotes = [
            ev.quote.strip()
            for ev in finding.evidence
            if ev.source == "client_answer" and ev.quote.strip()
        ]
        if client_quotes:
            return client_quotes

    if finding.evidence:
        evidence_quotes = [ev.quote.strip() for ev in finding.evidence if ev.quote.strip()]
        if evidence_quotes:
            return evidence_quotes

    quotes: list[str] = []
    if finding.quote and finding.quote.strip():
        quotes.append(finding.quote.strip())
    if finding.quote_2 and finding.quote_2.strip():
        quotes.append(finding.quote_2.strip())
    return quotes


def generate_brief(
    project_type: str | None,
    validated_findings: list[Finding],
) -> ProjectBrief:
    """Assemble a template-based ProjectBrief from Confirmed findings only."""
    if not _is_supported_brief_project_type(project_type):
        return ProjectBrief(
            draft_notice=DRAFT_NOTICE,
            project_type=TO_BE_CONFIRMED,
        )

    confirmed_by_param: dict[str, list[str]] = {}
    for finding in validated_findings:
        if finding.status != "Confirmed" or finding.applicability != "Applicable":
            continue

        quotes = _extract_confirmed_quotes(finding)
        if quotes:
            confirmed_by_param.setdefault(finding.parameter_id, []).extend(quotes)

    data: dict[str, object] = {
        "draft_notice": DRAFT_NOTICE,
        "project_type": project_type.strip() if project_type else TO_BE_CONFIRMED,
    }

    for field in _STRING_FIELDS:
        values = confirmed_by_param.get(field)
        data[field] = "; ".join(dict.fromkeys(values)) if values else TO_BE_CONFIRMED

    for field in _LIST_FIELDS:
        values = confirmed_by_param.get(field)
        data[field] = list(dict.fromkeys(values)) if values else [TO_BE_CONFIRMED]

    return ProjectBrief(**data)


def _format_list_field(values: list[str]) -> str:
    cleaned = [item.strip() for item in values if item and item.strip()]
    return ", ".join(cleaned) if cleaned else TO_BE_CONFIRMED


def _format_string_field(value: str) -> str:
    cleaned = value.strip()
    return cleaned if cleaned else TO_BE_CONFIRMED


def format_brief_for_export(
    brief: ProjectBrief,
    questions: list[Question] | None = None,
    export_format: str = "markdown",
) -> str:
    """Format an edited ProjectBrief (and optional questions) for copy/export."""
    if export_format not in SUPPORTED_EXPORT_FORMATS:
        raise ValueError(
            "Unsupported export format. Supported formats are 'markdown' and 'plain'."
        )

    draft_notice = _format_string_field(brief.draft_notice)
    if draft_notice == TO_BE_CONFIRMED:
        draft_notice = DRAFT_NOTICE

    sections: list[tuple[str, str]] = [
        ("Project Type", _format_string_field(brief.project_type)),
        ("Project Objective", _format_string_field(brief.project_objective)),
        ("Target Audience", _format_string_field(brief.target_audience)),
        ("Website Type", _format_string_field(brief.website_type)),
        ("Pages and Scope", _format_list_field(brief.pages_and_scope)),
        ("Features", _format_list_field(brief.features)),
        ("User Authentication", _format_string_field(brief.user_authentication)),
        ("Payment Gateway", _format_string_field(brief.payment_gateway)),
        ("Design Direction", _format_string_field(brief.design_direction)),
        ("Responsive Requirements", _format_string_field(brief.responsive_requirements)),
        ("Integrations", _format_list_field(brief.integrations)),
        ("Content Responsibility", _format_string_field(brief.content_responsibility)),
        ("Technology Constraints", _format_string_field(brief.technology_constraints)),
        ("Hosting and Deployment", _format_string_field(brief.hosting_and_deployment)),
        ("Timeline", _format_string_field(brief.timeline)),
        ("Budget", _format_string_field(brief.budget)),
        ("Maintenance", _format_string_field(brief.maintenance)),
    ]

    if export_format == "plain":
        lines = [f"PROJECT BRIEF ({draft_notice})", "=" * 40]
        for label, value in sections:
            lines.append(f"{label}: {value}")
        if questions:
            lines.append("")
            lines.append("CLARIFICATION QUESTIONS")
            lines.append("-" * 24)
            for idx, q in enumerate(questions, start=1):
                lines.append(f"{idx}. [{q.priority}] ({q.parameter_id}) {q.text}")
        return "\n".join(lines)

    lines = [f"# Project Brief ({draft_notice})", ""]
    for label, value in sections:
        lines.append(f"- **{label}:** {value}")
    if questions:
        lines.extend(["", "## Clarification Questions", ""])
        for idx, q in enumerate(questions, start=1):
            lines.append(f"{idx}. **[{q.priority}]** `{q.parameter_id}` — {q.text}")
    return "\n".join(lines)
