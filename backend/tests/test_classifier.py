"""Unit tests for Stage 1 Classifier canonical normalization, retries, and fallbacks."""

from __future__ import annotations

import asyncio
import inspect

import pytest

from app.pipeline.classifier import ClassificationOutput, classify_request
from app.services.llm_client import (
    LLMInvalidResponseError,
    LLMModelNotFoundError,
    LLMTimeoutError,
    LLMUnavailableError,
)


class _StubClassifierLLM:
    """Deterministic stub LLM for testing classify_request."""

    def __init__(self, responses: list[ClassificationOutput | Exception]) -> None:
        self._responses = list(responses)
        self.calls = 0
        self.last_prompt = ""

    async def generate_json(self, prompt: str, schema, system_prompt: str = ""):
        assert schema is ClassificationOutput
        self.calls += 1
        self.last_prompt = prompt
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_public_classifier_interface_and_enriched_prompt_usage() -> None:
    sig = inspect.signature(classify_request)
    assert list(sig.parameters.keys()) == ["text", "llm_client"]

    llm = _StubClassifierLLM(
        [
            ClassificationOutput(
                domain="software_technology",
                project_type="Website",
                confidence=0.92,
                rationale="Company website.",
            )
        ]
    )
    result, warnings = asyncio.run(classify_request("Need a 5-page company website.", llm))
    assert warnings == []
    assert result.domain == "Software & Technology"
    assert result.project_type == "Website"
    assert "<untrusted_client_request>" in llm.last_prompt
    assert "Supported MVP Categories:" in llm.last_prompt


def test_canonical_website_output_preserved() -> None:
    llm = _StubClassifierLLM(
        [
            ClassificationOutput(
                domain="Software & Technology",
                project_type="Website",
                confidence=0.94,
                rationale="Standard website request.",
            )
        ]
    )
    result, warnings = asyncio.run(classify_request("Build a marketing site.", llm))
    assert llm.calls == 1
    assert warnings == []
    assert result.domain == "Software & Technology"
    assert result.project_type == "Website"
    assert result.confidence == 0.94


@pytest.mark.parametrize(
    "raw_type",
    [
        "Website Development",
        "website_development",
        "E-commerce Website",
        "Online Storefront",
        "Web Application",
        "web app",
    ],
)
def test_website_variations_normalize_to_canonical_website(raw_type: str) -> None:
    llm = _StubClassifierLLM(
        [
            ClassificationOutput(
                domain=None,
                project_type=raw_type,
                confidence=0.88,
                rationale=f"Matched {raw_type}.",
            )
        ]
    )
    result, warnings = asyncio.run(classify_request("Need an online platform.", llm))
    assert llm.calls == 1
    assert warnings == []
    assert result.project_type == "Website"
    assert result.domain == "Software & Technology"


@pytest.mark.parametrize(
    ("raw_type", "expected_canonical"),
    [
        ("Mobile App", "Mobile App"),
        ("iOS App", "Mobile App"),
        ("Android Application", "Mobile App"),
        ("Mobile Web App", "Mobile App"),
        ("Desktop Software", "Desktop Software"),
        ("Desktop Application", "Desktop Software"),
        ("Windows App", "Desktop Software"),
    ],
)
def test_unsupported_project_types_never_map_to_website(
    raw_type: str,
    expected_canonical: str,
) -> None:
    llm = _StubClassifierLLM(
        [
            ClassificationOutput(
                domain="Software & Technology",
                project_type=raw_type,
                confidence=0.91,
                rationale=f"Classified as {raw_type}.",
            )
        ]
    )
    result, warnings = asyncio.run(classify_request("Build an app.", llm))
    assert llm.calls == 1
    assert warnings == []
    assert result.project_type == expected_canonical
    assert result.project_type != "Website"


def test_non_website_unrecognized_requests_retry_once_and_never_become_website() -> None:
    llm = _StubClassifierLLM(
        [
            ClassificationOutput(
                domain="Hardware",
                project_type="Embedded PCB Firmware",
                confidence=0.9,
                rationale="Hardware project.",
            ),
            ClassificationOutput(
                domain="Hardware",
                project_type="Hardware Device",
                confidence=0.9,
                rationale="Still hardware.",
            ),
        ]
    )
    result, warnings = asyncio.run(
        classify_request("Design custom embedded PCB hardware.", llm)
    )
    assert llm.calls == 2
    assert result.project_type is None
    assert result.project_type != "Website"
    assert result.confidence == 0.0
    assert len(warnings) == 1
    assert "undetermined" in warnings[0].lower()


def test_invalid_response_and_unrecognized_output_recover_on_single_retry() -> None:
    llm_schema_retry = _StubClassifierLLM(
        [
            LLMInvalidResponseError("Malformed JSON on attempt 1"),
            ClassificationOutput(
                domain="Software & Technology",
                project_type="Website Development",
                confidence=0.89,
                rationale="Recovered on retry.",
            ),
        ]
    )
    res1, warn1 = asyncio.run(classify_request("Build our company site.", llm_schema_retry))
    assert llm_schema_retry.calls == 2
    assert warn1 == []
    assert res1.project_type == "Website"
    assert res1.confidence == 0.89

    llm_norm_retry = _StubClassifierLLM(
        [
            ClassificationOutput(
                domain=None,
                project_type="Custom Digital Experience",
                confidence=0.8,
                rationale="Uncanonical first pass.",
            ),
            ClassificationOutput(
                domain="Software & Technology",
                project_type="E-commerce Website",
                confidence=0.91,
                rationale="Normalized after retry.",
            ),
        ]
    )
    res2, warn2 = asyncio.run(classify_request("Online shoe store.", llm_norm_retry))
    assert llm_norm_retry.calls == 2
    assert warn2 == []
    assert res2.project_type == "Website"


def test_retry_exhaustion_uses_safe_fallback_and_explicit_none_needs_no_retry() -> None:
    llm_fail = _StubClassifierLLM(
        [
            LLMInvalidResponseError("Bad JSON 1"),
            LLMInvalidResponseError("Bad JSON 2"),
        ]
    )
    fallback_res, fallback_warnings = asyncio.run(
        classify_request("Need a website.", llm_fail)
    )
    assert llm_fail.calls == 2
    assert fallback_res.domain is None
    assert fallback_res.project_type is None
    assert fallback_res.confidence == 0.0
    assert fallback_warnings == [
        "Classification output could not be parsed; project type marked undetermined."
    ]

    llm_null = _StubClassifierLLM(
        [
            ClassificationOutput(
                domain=None,
                project_type=None,
                confidence=0.2,
                rationale="Too vague to tell.",
            )
        ]
    )
    null_res, null_warnings = asyncio.run(classify_request("Help with tech.", llm_null))
    assert llm_null.calls == 1
    assert null_res.project_type is None
    assert null_res.confidence == 0.2
    assert null_warnings == []


@pytest.mark.parametrize(
    "exc",
    [
        LLMUnavailableError("Ollama connection refused"),
        LLMModelNotFoundError("Model missing"),
        LLMTimeoutError("Timed out"),
    ],
)
def test_unavailable_missing_model_and_timeout_propagate_without_retry(
    exc: Exception,
) -> None:
    llm = _StubClassifierLLM([exc])
    with pytest.raises(type(exc)):
        asyncio.run(classify_request("Need a company website.", llm))
    assert llm.calls == 1


def test_supported_website_confidence_threshold_is_loaded_dynamically_from_kb(monkeypatch) -> None:
    from app.pipeline import classifier as classifier_mod

    # Default KB min_confidence for Website is 0.55: 0.54 warns, 0.55 succeeds cleanly
    llm_below = _StubClassifierLLM(
        [
            ClassificationOutput(
                domain="Software & Technology",
                project_type="Website",
                confidence=0.54,
                rationale="Borderline confidence.",
            )
        ]
    )
    res_below, warn_below = asyncio.run(classify_request("Maybe an online site.", llm_below))
    assert res_below.project_type == "Website"
    assert res_below.confidence == 0.54
    assert len(warn_below) == 1
    assert "0.55" in warn_below[0]

    llm_exact = _StubClassifierLLM(
        [
            ClassificationOutput(
                domain="Software & Technology",
                project_type="Website",
                confidence=0.55,
                rationale="Meets threshold.",
            )
        ]
    )
    res_exact, warn_exact = asyncio.run(classify_request("Need a company website.", llm_exact))
    assert res_exact.project_type == "Website"
    assert warn_exact == []

    # Monkeypatch KB min_confidence to 0.70 to verify dynamic KB-driven enforcement
    monkeypatch.setattr(
        classifier_mod,
        "load_kb_file",
        lambda name: {
            "domains": [
                {
                    "id": "software_technology",
                    "label": "Software & Technology",
                    "supported_in_mvp": True,
                    "project_types": [
                        {
                            "id": "website",
                            "label": "Website",
                            "supported_in_mvp": True,
                            "min_confidence": 0.70,
                        }
                    ],
                }
            ]
        },
    )
    llm_dynamic = _StubClassifierLLM(
        [
            ClassificationOutput(
                domain="Software & Technology",
                project_type="Website",
                confidence=0.65,
                rationale="Below dynamic threshold.",
            )
        ]
    )
    res_dyn, warn_dyn = asyncio.run(classify_request("Website request.", llm_dynamic))
    assert res_dyn.project_type == "Website"
    assert len(warn_dyn) == 1
    assert "0.70" in warn_dyn[0]


def test_unsupported_project_type_with_zero_confidence_handled_cleanly_without_retry() -> None:
    llm = _StubClassifierLLM(
        [
            ClassificationOutput(
                domain="Software & Technology",
                project_type="Mobile App",
                confidence=0.0,
                rationale="iOS/Android app is outside Website MVP scope.",
            )
        ]
    )
    result, warnings = asyncio.run(
        classify_request("Build a native iOS and Android mobile app.", llm)
    )
    assert llm.calls == 1
    assert result.project_type == "Mobile App"
    assert result.confidence == 0.0
    assert len(warnings) == 1
    assert "outside supported MVP scope" in warnings[0]

