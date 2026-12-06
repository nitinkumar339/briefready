"""Unit tests for Stage 2 Parameter Selector confidence and applicability rules."""

from __future__ import annotations

from app.pipeline.parameter_selector import (
    is_supported_project_type,
    select_parameters,
)


def test_website_confidence_below_threshold_is_undetermined() -> None:
    assert is_supported_project_type("Website", 0.54) is False
    specs = select_parameters("Website", 0.54)
    assert len(specs) == 16
    assert all(spec.applicability == "Undetermined" for spec in specs)


def test_website_confidence_at_threshold_is_applicable() -> None:
    assert is_supported_project_type("Website", 0.55) is True
    specs = select_parameters("Website", 0.55)
    assert len(specs) == 16
    assert all(spec.applicability == "Applicable" for spec in specs)


def test_website_confidence_above_threshold_is_applicable() -> None:
    assert is_supported_project_type("Website", 0.91) is True
    specs = select_parameters("Website", 0.91)
    assert len(specs) == 16
    assert all(spec.applicability == "Applicable" for spec in specs)


def test_none_project_type_is_undetermined() -> None:
    assert is_supported_project_type(None, 0.95) is False
    specs = select_parameters(None, 0.95)
    assert len(specs) == 16
    assert all(spec.applicability == "Undetermined" for spec in specs)


def test_unsupported_desktop_software_is_not_applicable() -> None:
    assert is_supported_project_type("Desktop Software", 0.95) is False
    specs = select_parameters("Desktop Software", 0.95)
    assert len(specs) == 16
    assert all(spec.applicability == "Not Applicable" for spec in specs)


def test_case_insensitive_project_type_matching() -> None:
    assert is_supported_project_type("  website ", 0.80) is True
    specs = select_parameters("  website ", 0.80)
    assert all(spec.applicability == "Applicable" for spec in specs)

    assert is_supported_project_type("desktop software", 0.90) is False
    desktop_specs = select_parameters("desktop software", 0.90)
    assert all(spec.applicability == "Not Applicable" for spec in desktop_specs)
