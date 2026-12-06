"""Versioned JSON knowledge base loader and validation utilities."""

from __future__ import annotations

import copy
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

_KB_DIR = Path(__file__).resolve().parent

PriorityLiteral = Literal["Blocker", "Important", "Optional"]


class _ProjectTypeEntry(BaseModel):
    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    supported_in_mvp: bool
    min_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    description: str = Field(min_length=1)


class _DomainEntry(BaseModel):
    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    supported_in_mvp: bool
    project_types: list[_ProjectTypeEntry] = Field(min_length=1)


class _DomainsKB(BaseModel):
    version: str = Field(min_length=1)
    domains: list[_DomainEntry] = Field(min_length=1)


class _ParameterEntry(BaseModel):
    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    applicable_project_types: list[str] = Field(min_length=1)
    default_priority: PriorityLiteral
    question_template: str = Field(min_length=1)
    description: str | None = None
    conditional_note: str | None = None
    extraction_hints: list[str] | None = None
    examples: list[str] | None = None


class _WebsiteParametersKB(BaseModel):
    version: str = Field(min_length=1)
    parameters: list[_ParameterEntry] = Field(min_length=1)


class _VagueTermEntry(BaseModel):
    term: str = Field(min_length=1)
    definition: str = Field(min_length=1)
    trigger_condition: str = Field(min_length=1)
    context_exceptions: list[str] = Field(default_factory=list)
    related_parameter_id: str | None = None
    mapping_note: str | None = None
    question_template: str = Field(min_length=1)


class _VagueTermsKB(BaseModel):
    version: str = Field(min_length=1)
    vague_terms: list[_VagueTermEntry] = Field(min_length=1)


class _ConflictPairEntry(BaseModel):
    id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    issue_type: str | None = None
    generates_conflict: bool = True
    parameter_a: str = Field(min_length=1)
    keywords_a: list[str] = Field(min_length=1)
    parameter_b: str = Field(min_length=1)
    keywords_b: list[str] = Field(min_length=1)
    reason: str = Field(min_length=1)


class _PaymentSeparationRules(BaseModel):
    description: str = Field(min_length=1)
    freelancer_billing_phrases: list[str] = Field(min_length=1)
    customer_gateway_phrases: list[str] = Field(min_length=1)


class _VagueTermForcesUnclearScope(BaseModel):
    scope: str = Field(min_length=1)
    requires_context_evaluation: bool
    respects_vague_terms_context_exceptions: bool
    independent_findings_remain_eligible_for_confirmed: bool


class _StatusRules(BaseModel):
    vague_term_forces_unclear_scope: _VagueTermForcesUnclearScope
    allow_llm_conflict: bool
    unresolved_brief_value: str = Field(min_length=1)


class _ValidationRulesKB(BaseModel):
    version: str = Field(min_length=1)
    conflict_pairs: list[_ConflictPairEntry]
    payment_separation: _PaymentSeparationRules
    status_rules: _StatusRules


_KB_VALIDATORS: dict[str, type[BaseModel]] = {
    "domains.json": _DomainsKB,
    "website_parameters.json": _WebsiteParametersKB,
    "vague_terms.json": _VagueTermsKB,
    "validation_rules.json": _ValidationRulesKB,
}


def load_kb_file_from_dir(filename: str, kb_dir: Path) -> dict[str, Any]:
    """Load and validate a knowledge base JSON file from a specific directory."""
    path = kb_dir / filename
    if not path.is_file():
        raise FileNotFoundError(f"Knowledge base file not found: '{path}'.")

    try:
        raw_text = path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed JSON in knowledge base file '{filename}': {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError(f"Knowledge base file '{filename}' must contain a top-level JSON object.")

    validator = _KB_VALIDATORS.get(filename)
    if validator is not None:
        try:
            validator.model_validate(data)
        except ValidationError as exc:
            raise ValueError(
                f"Knowledge base schema validation failed for '{filename}': {exc}"
            ) from exc

    return data


@lru_cache(maxsize=8)
def _load_cached_kb_file(filename: str) -> dict[str, Any]:
    """Load, validate, and cache a KB JSON file from backend/app/knowledge_base/."""
    return load_kb_file_from_dir(filename, _KB_DIR)


def load_kb_file(filename: str) -> dict[str, Any]:
    """Return a deep copy of a validated knowledge base JSON file.

    Returning a deep copy prevents callers from mutating the cached payload.
    """
    return copy.deepcopy(_load_cached_kb_file(filename))


def clear_kb_cache() -> None:
    """Clear the internal knowledge-base file cache."""
    _load_cached_kb_file.cache_clear()


def validate_kb_integrity(kb_dir: Path | None = None) -> None:
    """Validate all four KB files and verify cross-file parameter_id references."""
    target_dir = kb_dir or _KB_DIR
    load_kb_file_from_dir("domains.json", target_dir)
    params_kb = load_kb_file_from_dir("website_parameters.json", target_dir)
    vague_kb = load_kb_file_from_dir("vague_terms.json", target_dir)
    rules_kb = load_kb_file_from_dir("validation_rules.json", target_dir)

    valid_ids = [p["id"] for p in params_kb["parameters"]]
    if len(valid_ids) != len(set(valid_ids)):
        raise ValueError("Duplicate parameter id detected in website_parameters.json.")
    valid_id_set = set(valid_ids)

    for entry in vague_kb["vague_terms"]:
        rel_id = entry.get("related_parameter_id")
        if rel_id is not None and rel_id not in valid_id_set:
            raise ValueError(
                f"Invalid related_parameter_id '{rel_id}' for vague term '{entry['term']}'."
            )

    for pair in rules_kb["conflict_pairs"]:
        for key in ("parameter_a", "parameter_b"):
            param_id = pair[key]
            if param_id not in valid_id_set:
                raise ValueError(
                    f"Invalid {key} '{param_id}' in conflict pair '{pair['id']}'."
                )
