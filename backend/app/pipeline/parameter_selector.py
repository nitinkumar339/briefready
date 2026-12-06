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


def _lookup_supported_project_type(
    project_type: str | None,
) -> tuple[bool, float]:
    """Return `(is_supported_mvp_type, min_confidence)` for `project_type`."""
    if not project_type or not project_type.strip():
        return False, 0.55

    target = project_type.strip().lower()
    domains_kb = load_kb_file("domains.json")
    for domain in domains_kb.get("domains", []):
        if not domain.get("supported_in_mvp", False):
            continue
        for ptype in domain.get("project_types", []):
            if (
                ptype.get("label", "").strip().lower() == target
                and ptype.get("supported_in_mvp", False)
            ):
                min_conf = float(ptype.get("min_confidence", 0.55))
                return True, min_conf
    return False, 0.55


def is_supported_project_type(project_type: str | None, confidence: float) -> bool:
    """Return True if the classified project type is supported in the MVP and meets threshold."""
    is_mvp_type, min_conf = _lookup_supported_project_type(project_type)
    return is_mvp_type and confidence >= min_conf


def select_parameters(
    project_type: str | None,
    confidence: float,
) -> list[ParameterSpec]:
    """Return parameter specs with rules-based ApplicabilityStatus from the KB."""
    kb = load_kb_file("website_parameters.json")
    is_mvp_type, min_conf = _lookup_supported_project_type(project_type)
    sufficient_confidence = is_mvp_type and confidence >= min_conf
    target_type = project_type.strip().lower() if project_type and project_type.strip() else None

    specs: list[ParameterSpec] = []
    for raw in kb.get("parameters", []):
        applicable_types = [t.strip().lower() for t in raw.get("applicable_project_types", [])]

        if target_type is None:
            applicability: ApplicabilityStatus = "Undetermined"
        elif is_mvp_type and not sufficient_confidence:
            applicability = "Undetermined"
        elif sufficient_confidence and target_type in applicable_types:
            applicability = "Applicable"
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
