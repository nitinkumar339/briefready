"""Stage 2 — Rules-based Parameter Selector.

Determines which requirement parameters are applicable to the classified
project type using the versioned JSON knowledge base. Never delegates
applicability decisions to an LLM.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.knowledge_base import load_kb_file
from app.schemas.analysis import ApplicabilityStatus, PriorityLevel


@dataclass(frozen=True)
class ParameterSpec:
    """Knowledge-base specification for a requirement parameter."""

    id: str
    label: str
    default_priority: PriorityLevel
    question_template: str
    applicability: ApplicabilityStatus


def is_supported_project_type(project_type: str | None, confidence: float) -> bool:
    """Return True if the classified project type is supported in the MVP."""
    if not project_type:
        return False

    domains_kb = load_kb_file("domains.json")
    for domain in domains_kb.get("domains", []):
        if not domain.get("supported_in_mvp", False):
            continue
        for ptype in domain.get("project_types", []):
            if (
                ptype.get("label", "").lower() == project_type.strip().lower()
                and ptype.get("supported_in_mvp", False)
            ):
                min_conf = float(ptype.get("min_confidence", 0.55))
                return confidence >= min_conf
    return False


def select_parameters(
    project_type: str | None,
    confidence: float,
) -> list[ParameterSpec]:
    """Return applicable parameter specs from the JSON knowledge base."""
    kb = load_kb_file("website_parameters.json")
    supported = is_supported_project_type(project_type, confidence)

    specs: list[ParameterSpec] = []
    for raw in kb.get("parameters", []):
        applicable_types = [t.lower() for t in raw.get("applicable_project_types", [])]
        if supported and project_type and project_type.strip().lower() in applicable_types:
            applicability: ApplicabilityStatus = "Applicable"
        elif project_type is None or not supported:
            applicability = "Undetermined" if project_type is None else "Not Applicable"
        else:
            applicability = "Not Applicable"

        specs.append(
            ParameterSpec(
                id=raw["id"],
                label=raw["label"],
                default_priority=raw["default_priority"],
                question_template=raw["question_template"],
                applicability=applicability,
            )
        )
    return specs
