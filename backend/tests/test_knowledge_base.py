"""Tests for knowledge base files, loader validation, and cache immutability."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.knowledge_base import (
    clear_kb_cache,
    load_kb_file,
    load_kb_file_from_dir,
    validate_kb_integrity,
)

EXPECTED_PARAMETER_IDS = {
    "project_objective",
    "target_audience",
    "website_type",
    "pages_and_scope",
    "features",
    "user_authentication",
    "payment_gateway",
    "design_direction",
    "responsive_requirements",
    "integrations",
    "content_responsibility",
    "technology_constraints",
    "hosting_and_deployment",
    "timeline",
    "budget",
    "maintenance",
}


def test_all_four_kb_files_load_and_pass_integrity() -> None:
    clear_kb_cache()
    domains = load_kb_file("domains.json")
    params = load_kb_file("website_parameters.json")
    vague = load_kb_file("vague_terms.json")
    rules = load_kb_file("validation_rules.json")

    assert domains["version"]
    assert params["version"]
    assert vague["version"]
    assert rules["version"]
    validate_kb_integrity()


def test_parameter_id_consistency_and_payment_gateway_not_compulsory() -> None:
    params_kb = load_kb_file("website_parameters.json")
    loaded_ids = {p["id"] for p in params_kb["parameters"]}
    assert loaded_ids == EXPECTED_PARAMETER_IDS

    by_id = {p["id"]: p for p in params_kb["parameters"]}
    assert by_id["payment_gateway"]["default_priority"] == "Optional"


def test_vague_terms_mappings_and_unmapped_safeguards() -> None:
    vague_kb = load_kb_file("vague_terms.json")
    by_term = {entry["term"]: entry for entry in vague_kb["vague_terms"]}

    for expected in ("modern", "user-friendly", "fast", "attractive", "secure", "professional", "easy to use", "clean", "simple", "minimal", "scalable", "SEO-friendly", "soon", "ASAP", "affordable", "reasonable"):
        assert expected in by_term

    # Verify fast and secure are no longer forced onto inaccurate parameters
    assert by_term["fast"]["related_parameter_id"] is None
    assert by_term["secure"]["related_parameter_id"] is None
    assert by_term["soon"]["related_parameter_id"] == "timeline"
    assert by_term["ASAP"]["related_parameter_id"] == "timeline"
    assert by_term["affordable"]["related_parameter_id"] == "budget"


def test_loader_cache_mutation_protection() -> None:
    clear_kb_cache()
    first = load_kb_file("website_parameters.json")
    original_count = len(first["parameters"])
    first["parameters"].clear()
    first["version"] = "mutated"

    second = load_kb_file("website_parameters.json")
    assert len(second["parameters"]) == original_count
    assert second["version"] != "mutated"


def test_loader_missing_file_raises_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_kb_file_from_dir("nonexistent.json", tmp_path)


def test_loader_malformed_json_raises_value_error(tmp_path: Path) -> None:
    bad_file = tmp_path / "domains.json"
    bad_file.write_text("{invalid json", encoding="utf-8")

    with pytest.raises(ValueError, match="Malformed JSON"):
        load_kb_file_from_dir("domains.json", tmp_path)


def test_loader_missing_required_fields_raises_value_error(tmp_path: Path) -> None:
    incomplete = tmp_path / "website_parameters.json"
    incomplete.write_text(json.dumps({"version": "1.0.0", "parameters": [{"id": "x"}]}), encoding="utf-8")

    with pytest.raises(ValueError, match="schema validation failed"):
        load_kb_file_from_dir("website_parameters.json", tmp_path)


def test_integrity_check_rejects_invalid_parameter_references(tmp_path: Path) -> None:
    for fname in ("domains.json", "website_parameters.json", "validation_rules.json"):
        (tmp_path / fname).write_text(json.dumps(load_kb_file(fname)), encoding="utf-8")

    bad_vague = load_kb_file("vague_terms.json")
    bad_vague["vague_terms"][0]["related_parameter_id"] = "nonexistent_param"
    (tmp_path / "vague_terms.json").write_text(json.dumps(bad_vague), encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid related_parameter_id"):
        validate_kb_integrity(tmp_path)


def test_validation_rules_conflict_pairs_generates_conflict_flags() -> None:
    from app.knowledge_base import _ValidationRulesKB

    rules_data = load_kb_file("validation_rules.json")
    parsed = _ValidationRulesKB.model_validate(rules_data)
    by_id = {pair.id: pair for pair in parsed.conflict_pairs}

    assert by_id["static_vs_ecommerce_or_auth"].generates_conflict is True
    assert by_id["no_login_vs_auth_required"].generates_conflict is True
    assert by_id["no_payments_vs_online_checkout"].generates_conflict is True
    assert by_id["low_budget_vs_enterprise_scope"].generates_conflict is False
    assert by_id["urgent_timeline_vs_large_custom_build"].generates_conflict is False
