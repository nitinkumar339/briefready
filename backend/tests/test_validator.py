"""Comprehensive unit tests for Stage 2 Parameter Selector and Stage 5 Validator."""

from __future__ import annotations

from app.pipeline.parameter_selector import select_parameters
from app.pipeline.validator import find_quote_offsets, validate_findings
from app.schemas.analysis import Finding


def test_parameter_selector_supported_website() -> None:
    specs = select_parameters("Website", 0.92)
    assert len(specs) == 16
    assert all(s.applicability == "Applicable" for s in specs)


def test_parameter_selector_unsupported_project_type() -> None:
    specs = select_parameters("Mobile App", 0.90)
    assert len(specs) == 16
    assert all(s.applicability == "Not Applicable" for s in specs)


def test_exact_quote_verification_and_offsets() -> None:
    text = "We need a marketing website for our bakery."
    located = find_quote_offsets("marketing website", text)
    assert located is not None
    matched, start, end = located
    assert matched == "marketing website"
    assert text[start:end] == "marketing website"


def test_reject_unsupported_confirmed_and_unclear() -> None:
    text = "I need a simple bakery website."
    specs = select_parameters("Website", 0.9)
    raw = [
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Confirmed",
            quote="simple bakery website",
            reason="Explicitly requested.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="budget",
            label="Budget",
            status="Confirmed",
            quote="$10,000 budget",
            reason="Hallucinated budget.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="timeline",
            label="Timeline",
            status="Unclear",
            quote="launch next Tuesday",
            reason="Hallucinated timeline.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]

    validated, warnings = validate_findings(text, raw, specs)
    by_id = {f.parameter_id: f for f in validated if f.status != "Conflict"}

    assert by_id["website_type"].status == "Confirmed"
    assert by_id["website_type"].quote == "simple bakery website"
    assert by_id["website_type"].quote_start is not None
    # Rejected budget and timeline become Missing (because they are Applicable) with no quotes
    assert by_id["budget"].status == "Missing"
    assert by_id["budget"].quote is None
    assert by_id["timeline"].status == "Missing"
    assert by_id["timeline"].quote is None
    assert len(warnings) == 2


def test_vague_term_detection_and_context_exception() -> None:
    text = "We want a modern website that works on modern browsers."
    specs = select_parameters("Website", 0.9)
    raw = [
        Finding(
            parameter_id="design_direction",
            label="Design Direction",
            status="Confirmed",
            quote="modern website",
            reason="Client wants a modern look.",
            priority="Important",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="responsive_requirements",
            label="Responsive Requirements",
            status="Confirmed",
            quote="modern browsers",
            reason="Browser compatibility.",
            priority="Important",
            applicability="Applicable",
        ),
    ]

    validated, _ = validate_findings(text, raw, specs)
    by_id = {f.parameter_id: f for f in validated}

    assert by_id["design_direction"].status == "Unclear"
    assert by_id["design_direction"].vague_term == "modern"
    assert by_id["responsive_requirements"].status == "Confirmed"
    assert by_id["responsive_requirements"].vague_term is None


def test_conflict_detection_preserves_both_quotes() -> None:
    text = "We need a static website with no login, but customers must have user login and online payments."
    specs = select_parameters("Website", 0.9)
    validated, _ = validate_findings(text, [], specs)

    conflicts = [f for f in validated if f.status == "Conflict"]
    assert len(conflicts) >= 2
    for conflict in conflicts:
        assert conflict.quote is not None and conflict.quote_start is not None and conflict.quote_end is not None
        assert conflict.quote_2 is not None and conflict.quote_2_start is not None and conflict.quote_2_end is not None
        assert text[conflict.quote_start:conflict.quote_end] == conflict.quote
        assert text[conflict.quote_2_start:conflict.quote_2_end] == conflict.quote_2


def test_duplicate_finding_merging() -> None:
    text = "We need a contact form and a blog section on the website."
    specs = select_parameters("Website", 0.9)
    raw = [
        Finding(
            parameter_id="features",
            label="Features",
            status="Confirmed",
            quote="contact form",
            reason="Needs contact form.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="features",
            label="Features",
            status="Confirmed",
            quote="blog section",
            reason="Needs blog.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]

    validated, _ = validate_findings(text, raw, specs)
    feature_findings = [f for f in validated if f.parameter_id == "features"]
    assert len(feature_findings) == 1
    assert feature_findings[0].quote == "contact form"
    assert feature_findings[0].quote_2 == "blog section"


def test_llm_conflict_status_is_rejected() -> None:
    text = "We need a simple portfolio website."
    specs = select_parameters("Website", 0.9)
    raw = [
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Conflict",
            quote="simple portfolio website",
            reason="LLM tried to emit Conflict.",
            priority="Blocker",
            applicability="Applicable",
        )
    ]

    validated, warnings = validate_findings(text, raw, specs)
    assert all(f.status != "Conflict" for f in validated)
    assert any("Conflict" in w for w in warnings)
