"""Integration and API tests for the 7-stage pipeline, retries, briefs, and endpoints."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import config as core_config
from app.main import app
from app.pipeline.brief_generator import format_brief_for_export, generate_brief
from app.pipeline.classifier import ClassificationOutput
from app.pipeline.extractor import ExtractedStatement, ExtractionOutput
from app.pipeline.question_generator import QuestionGeneratorOutput
from app.pipeline.status_labeler import LabeledFindingDraft, StatusLabelerOutput
from app.schemas.analysis import (
    ClientAnswer,
    DRAFT_NOTICE,
    Evidence,
    Finding,
    ProjectBrief,
    Question,
    ResolutionEvent,
    ResolutionMetadata,
    TO_BE_CONFIRMED,
)
from app.services import analysis_service
from app.services.llm_client import (
    LLMInvalidResponseError,
    LLMModelNotFoundError,
    LLMTimeoutError,
    LLMUnavailableError,
)

client = TestClient(app)


class _FakeLLMClient:
    """Deterministic stage-aware mock for LLMClient.generate_json."""

    def __init__(self, fail_status_labeler: bool = False) -> None:
        self.fail_status_labeler = fail_status_labeler
        self.status_attempts = 0
        self.prompts_seen: list[tuple[str, str]] = []

    async def generate_json(self, prompt: str, schema, system_prompt: str = ""):
        self.prompts_seen.append((schema.__name__, prompt))
        if schema is ClassificationOutput:
            return ClassificationOutput(
                domain="Software & Technology",
                project_type="Website",
                confidence=0.92,
                rationale="Website project request.",
            )

        if schema is ExtractionOutput:
            if "Launch in 6 weeks" in prompt:
                return ExtractionOutput(
                    statements=[
                        ExtractedStatement(
                            parameter_id="timeline",
                            quote="Launch in 6 weeks",
                            summary="Client answered 6 weeks.",
                        )
                    ]
                )
            if "Contact form" in prompt:
                return ExtractionOutput(
                    statements=[
                        ExtractedStatement(
                            parameter_id="features",
                            quote="Contact form",
                            summary="Needs contact form.",
                        )
                    ]
                )
            if "Blog section" in prompt:
                return ExtractionOutput(
                    statements=[
                        ExtractedStatement(
                            parameter_id="features",
                            quote="Blog section",
                            summary="Needs blog section.",
                        )
                    ]
                )

            return ExtractionOutput(
                statements=[
                    ExtractedStatement(
                        parameter_id="website_type",
                        quote="e-commerce website",
                        summary="Client wants an e-commerce website.",
                    ),
                    ExtractedStatement(
                        parameter_id="payment_gateway",
                        quote="online payments",
                        summary="Needs online payments.",
                    ),
                ]
            )

        if schema is StatusLabelerOutput:
            self.status_attempts += 1
            if self.fail_status_labeler:
                raise LLMInvalidResponseError("Malformed status labeler output.")

            if "Launch in 6 weeks" in prompt:
                return StatusLabelerOutput(
                    findings=[
                        LabeledFindingDraft(
                            parameter_id="timeline",
                            label="Timeline",
                            status="Confirmed",
                            quote="Launch in 6 weeks",
                            reason="Confirmed via client clarification.",
                            priority="Blocker",
                        )
                    ]
                )
            if "Contact form" in prompt:
                return StatusLabelerOutput(
                    findings=[
                        LabeledFindingDraft(
                            parameter_id="features",
                            label="Features",
                            status="Confirmed",
                            quote="Contact form",
                            reason="Feature clarified.",
                            priority="Blocker",
                        )
                    ]
                )
            if "Blog section" in prompt:
                return StatusLabelerOutput(
                    findings=[
                        LabeledFindingDraft(
                            parameter_id="features",
                            label="Features",
                            status="Confirmed",
                            quote="Blog section",
                            reason="Feature clarified.",
                            priority="Blocker",
                        )
                    ]
                )

            return StatusLabelerOutput(
                findings=[
                    LabeledFindingDraft(
                        parameter_id="website_type",
                        label="Website Type",
                        status="Confirmed",
                        quote="e-commerce website",
                        reason="Explicitly requested.",
                        priority="Blocker",
                    ),
                    LabeledFindingDraft(
                        parameter_id="payment_gateway",
                        label="Payment Gateway",
                        status="Unclear",
                        quote="online payments",
                        reason="Payment provider not specified.",
                        priority="Important",
                    ),
                ]
            )

        if schema is QuestionGeneratorOutput:
            return QuestionGeneratorOutput(
                questions=[
                    Question(
                        parameter_id="timeline",
                        text="What is your target launch date?",
                        priority="Blocker",
                    ),
                    Question(
                        parameter_id="payment_gateway",
                        text="Which payment gateway do you prefer?",
                        priority="Important",
                    ),
                ]
            )

        raise AssertionError(f"Unexpected schema: {schema}")


def test_complete_seven_stage_workflow_and_client_answers(monkeypatch) -> None:
    fake_client = _FakeLLMClient()
    monkeypatch.setattr(analysis_service, "LLMClient", lambda: fake_client)

    original_text = "I need an e-commerce website with online payments."

    # First pass without client answers or previous findings
    resp1 = client.post(
        "/api/analyze",
        json={"text": original_text, "client_answers": [], "previous_findings": []},
    )
    assert resp1.status_code == 200
    data1 = resp1.json()
    assert data1["project_type"] == "Website"
    assert data1["classification_confidence"] == 0.92
    assert data1["brief"]["draft_notice"] == "Draft, not agreed"
    assert data1["brief"]["website_type"] == "e-commerce website"
    assert data1["brief"]["timeline"] == TO_BE_CONFIRMED
    assert data1["brief"]["budget"] == TO_BE_CONFIRMED

    # Re-analysis with structured client_answers and previous_findings
    fake_client.prompts_seen.clear()
    resp2 = client.post(
        "/api/analyze",
        json={
            "text": original_text,
            "client_answers": [
                {
                    "answer_id": "ans_tl_1",
                    "parameter_id": "timeline",
                    "text": "Target: Launch in 6 weeks.",
                },
                {
                    "answer_id": "ans_feat_1",
                    "parameter_id": "features",
                    "text": "Contact form on home page.",
                },
                {
                    "answer_id": "ans_feat_2",
                    "parameter_id": "features",
                    "text": "Blog section for updates.",
                },
            ],
            "previous_findings": data1["findings"],
        },
    )
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert data2["brief"]["timeline"] == "Launch in 6 weeks"
    assert data2["brief"]["features"] == ["Contact form", "Blog section"]
    assert data2["brief"]["budget"] == TO_BE_CONFIRMED

    # Confirm original request text was never concatenated with client answers
    classifier_prompts = [p for name, p in fake_client.prompts_seen if name == "ClassificationOutput"]
    assert len(classifier_prompts) == 1
    assert "Launch in 6 weeks" not in classifier_prompts[0]
    assert "[Client Clarification Answers]" not in classifier_prompts[0]
    assert all("[Client Clarification Answers]" not in p for _, p in fake_client.prompts_seen)

    by_param = {f["parameter_id"]: f for f in data2["findings"]}
    tl = by_param["timeline"]
    assert tl["finding_id"] == "finding:timeline"
    assert tl["status"] == "Confirmed"
    assert tl["evidence"] == [
        {
            "source": "client_answer",
            "source_id": "ans_tl_1",
            "quote": "Launch in 6 weeks",
            "quote_start": 8,
            "quote_end": 25,
        }
    ]
    assert tl["resolution"]["state"] == "resolved"
    assert tl["resolution"]["history"][0]["source"] == "client_answer"
    assert tl["resolution"]["history"][0]["source_id"] == "ans_tl_1"

    feat = by_param["features"]
    assert feat["finding_id"] == "finding:features"
    assert len(feat["evidence"]) == 2
    assert [e["source_id"] for e in feat["evidence"]] == ["ans_feat_1", "ans_feat_2"]
    assert feat["resolution"]["state"] == "resolved"


def test_status_labeler_retry_and_downgrade_to_unclear() -> None:
    fake_client = _FakeLLMClient(fail_status_labeler=True)
    result = asyncio.run(
        analysis_service.analyze_project_request(
            text="I need an e-commerce website with online payments.",
            llm_client=fake_client,
        )
    )
    assert fake_client.status_attempts == 2  # initial + 1 retry
    assert any("downgraded to Unclear" in w for w in result.warnings)
    # Never silently preserve Confirmed when Stage 4 failed
    assert all(f.status != "Confirmed" for f in result.findings)
    assert result.brief.website_type == TO_BE_CONFIRMED


def test_briefs_export_endpoint() -> None:
    resp = client.post(
        "/api/briefs",
        json={
            "brief": {
                "draft_notice": "Draft, not agreed",
                "project_type": "Website",
                "website_type": "e-commerce website",
                "timeline": "To be confirmed",
            },
            "questions": [
                {
                    "parameter_id": "timeline",
                    "text": "What is your target launch date?",
                    "priority": "Blocker",
                }
            ],
            "format": "markdown",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["format"] == "markdown"
    assert "Draft, not agreed" in body["formatted_text"]
    assert "e-commerce website" in body["formatted_text"]
    assert "To be confirmed" in body["formatted_text"]


def test_api_validation_and_error_responses(monkeypatch) -> None:
    # Blank text -> 422
    assert client.post("/api/analyze", json={"text": "   "}).status_code == 422
    # Over 5000 chars -> 422
    assert client.post("/api/analyze", json={"text": "a" * 5001}).status_code == 422
    # Legacy dict client_answers -> 422
    assert (
        client.post(
            "/api/analyze",
            json={"text": "Need a website.", "client_answers": {"timeline": "6 weeks"}},
        ).status_code
        == 422
    )
    # Duplicate answer_id -> 422
    assert (
        client.post(
            "/api/analyze",
            json={
                "text": "Need a website.",
                "client_answers": [
                    {"answer_id": "dup", "parameter_id": "timeline", "text": "6 weeks"},
                    {"answer_id": "dup", "parameter_id": "budget", "text": "$2k"},
                ],
            },
        ).status_code
        == 422
    )

    class _Unavailable:
        async def generate_json(self, *args, **kwargs):
            raise LLMUnavailableError("LLM unavailable")

    monkeypatch.setattr(analysis_service, "LLMClient", lambda: _Unavailable())
    r_unavail = client.post("/api/analyze", json={"text": "Need a website."})
    assert r_unavail.status_code == 503
    assert r_unavail.json()["error_code"] == "AI_SERVICE_UNAVAILABLE"

    class _MissingModel:
        async def generate_json(self, *args, **kwargs):
            raise LLMModelNotFoundError("Model missing")

    monkeypatch.setattr(analysis_service, "LLMClient", lambda: _MissingModel())
    r_model = client.post("/api/analyze", json={"text": "Need a website."})
    assert r_model.status_code == 503
    assert r_model.json()["error_code"] == "MODEL_NOT_FOUND"

    class _Timeout:
        async def generate_json(self, *args, **kwargs):
            raise LLMTimeoutError("Timed out")

    monkeypatch.setattr(analysis_service, "LLMClient", lambda: _Timeout())
    r_timeout = client.post("/api/analyze", json={"text": "Need a website."})
    assert r_timeout.status_code == 502
    assert r_timeout.json()["error_code"] == "AI_TIMEOUT"


def test_health_endpoint_does_not_require_llm(monkeypatch) -> None:
    class _Unavailable:
        async def generate_json(self, *args, **kwargs):
            raise LLMUnavailableError("LLM unavailable")

    monkeypatch.setattr(analysis_service, "LLMClient", lambda: _Unavailable())
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_openapi_422_matches_fastapi_validation_schema() -> None:
    schema = app.openapi()
    post_analyze = schema["paths"]["/api/analyze"]["post"]
    resp_422_ref = post_analyze["responses"]["422"]["content"]["application/json"]["schema"]["$ref"]
    assert resp_422_ref == "#/components/schemas/HTTPValidationError"

    actual_422 = client.post("/api/analyze", json={"text": "   "})
    assert actual_422.status_code == 422
    body = actual_422.json()
    assert isinstance(body["detail"], list)
    assert {"type", "loc", "msg", "input"}.issubset(body["detail"][0].keys())


def test_settings_env_path_and_cors_configuration(tmp_path, monkeypatch) -> None:
    expected_backend_dir = Path(__file__).resolve().parents[1]
    assert core_config._BACKEND_ENV_FILE == expected_backend_dir / ".env"

    env_file = tmp_path / ".env"
    env_file.write_text(
        "APP_ENV=production\nALLOWED_ORIGINS=https://briefready.vercel.app/,*\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)

    loaded = core_config.Settings(_env_file=(core_config._BACKEND_ENV_FILE, ".env"))
    assert loaded.app_env == "production"
    assert loaded.cors_origins == ["https://briefready.vercel.app"]

    monkeypatch.setenv("ALLOWED_ORIGINS", "https://override.example.com")
    overridden = core_config.Settings(_env_file=(core_config._BACKEND_ENV_FILE, ".env"))
    assert overridden.cors_origins == ["https://override.example.com"]


def test_cors_preflight_allows_configured_origin_without_wildcard() -> None:
    resp = client.options(
        "/api/analyze",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert resp.headers.get("access-control-allow-origin") != "*"


def test_unsupported_project_type_skips_website_stages(monkeypatch) -> None:
    class _MobileAppLLM:
        async def generate_json(self, prompt: str, schema, system_prompt: str = ""):
            if schema is ClassificationOutput:
                return ClassificationOutput(
                    domain="Software & Technology",
                    project_type="Mobile App",
                    confidence=0.95,
                    rationale="Native iOS and Android app.",
                )
            raise AssertionError(f"Unsupported project type should not invoke stage schema {schema}")

    monkeypatch.setattr(analysis_service, "LLMClient", lambda: _MobileAppLLM())
    resp = client.post(
        "/api/analyze",
        json={"text": "We need an iOS mobile app with online payments and no login."},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert set(body.keys()) == {
        "project_type",
        "classification_confidence",
        "findings",
        "questions",
        "brief",
        "warnings",
    }
    assert body["project_type"] == "Mobile App"
    assert body["classification_confidence"] == 0.95
    assert body["findings"] == []
    assert body["questions"] == []
    assert body["brief"]["draft_notice"] == "Draft, not agreed"
    assert body["brief"]["project_type"] == TO_BE_CONFIRMED
    assert body["brief"]["payment_gateway"] == TO_BE_CONFIRMED
    assert any("outside the supported MVP scope" in w for w in body["warnings"])


def test_low_confidence_website_treated_as_unsupported() -> None:
    class _LowConfidenceLLM:
        async def generate_json(self, prompt: str, schema, system_prompt: str = ""):
            if schema is ClassificationOutput:
                return ClassificationOutput(
                    domain="Software & Technology",
                    project_type="Website",
                    confidence=0.30,
                    rationale="Ambiguous request.",
                )
            raise AssertionError(f"Low-confidence request should not invoke stage schema {schema}")

    result = asyncio.run(
        analysis_service.analyze_project_request(
            text="Maybe something online later.",
            llm_client=_LowConfidenceLLM(),
        )
    )
    assert result.project_type == "Website"
    assert result.classification_confidence == 0.30
    assert result.findings == []
    assert result.questions == []
    assert result.brief.project_type == TO_BE_CONFIRMED
    assert any("outside the supported MVP scope" in w for w in result.warnings)


def test_warnings_are_deduplicated_and_blank_entries_removed(monkeypatch) -> None:
    async def _fake_classify(text, client):
        return (
            ClassificationOutput(
                domain="Software & Technology",
                project_type="Website",
                confidence=0.9,
            ),
            ["  Shared warning  ", ""],
        )

    async def _fake_extract(text, specs, client, **kwargs):
        return [], ["Shared warning", "   "]

    async def _fake_label(text, statements, specs, client, **kwargs):
        return [], ["Labeler warning", "Shared warning"]

    async def _fake_questions(findings, specs, client):
        return [], ["Labeler warning", "Question warning"]

    monkeypatch.setattr(analysis_service, "classify_request", _fake_classify)
    monkeypatch.setattr(analysis_service, "extract_statements", _fake_extract)
    monkeypatch.setattr(analysis_service, "label_statuses", _fake_label)
    monkeypatch.setattr(analysis_service, "generate_questions", _fake_questions)

    result = asyncio.run(
        analysis_service.analyze_project_request(
            text="We need a company website.",
            llm_client=_FakeLLMClient(),
        )
    )
    assert result.warnings == [
        "Shared warning",
        "Labeler warning",
        "Question warning",
    ]


def test_original_request_offsets_preserved_with_client_answers() -> None:
    raw_text = "  I need an e-commerce website with online payments."
    result = asyncio.run(
        analysis_service.analyze_project_request(
            text=raw_text,
            client_answers=[
                ClientAnswer(
                    answer_id="ans_tl_1",
                    parameter_id="timeline",
                    text="Launch in 6 weeks",
                )
            ],
            llm_client=_FakeLLMClient(),
        )
    )
    website_finding = next(f for f in result.findings if f.parameter_id == "website_type")
    assert website_finding.quote_start is not None
    assert website_finding.quote_end is not None
    assert raw_text[website_finding.quote_start:website_finding.quote_end] == website_finding.quote


def test_brief_generator_populates_only_confirmed_applicable_findings() -> None:
    findings = [
        Finding(
            parameter_id="website_type",
            label="Website Type",
            status="Confirmed",
            quote="company marketing site",
            reason="Explicitly stated.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="features",
            label="Features",
            status="Confirmed",
            quote="contact form",
            quote_2="blog section",
            reason="Explicit features.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="unexpected_param",
            label="Unexpected",
            status="Confirmed",
            quote="should be ignored",
            reason="Not in schema.",
            priority="Optional",
            applicability="Applicable",
        ),
    ]
    brief = generate_brief("Website", findings)
    assert brief.draft_notice == DRAFT_NOTICE
    assert brief.project_type == "Website"
    assert brief.website_type == "company marketing site"
    assert brief.features == ["contact form", "blog section"]
    assert brief.timeline == TO_BE_CONFIRMED
    assert not hasattr(brief, "unexpected_param")


def test_brief_generator_excludes_missing_unclear_and_conflict_findings() -> None:
    findings = [
        Finding(
            parameter_id="design_direction",
            label="Design Direction",
            status="Unclear",
            quote="modern design",
            reason="Vague.",
            priority="Important",
            applicability="Applicable",
            vague_term="modern",
        ),
        Finding(
            parameter_id="budget",
            label="Budget",
            status="Missing",
            quote=None,
            reason="Not mentioned.",
            priority="Blocker",
            applicability="Applicable",
        ),
        Finding(
            parameter_id="user_authentication",
            label="User Authentication",
            status="Conflict",
            quote="no login",
            quote_2="user login",
            reason="Contradiction.",
            priority="Blocker",
            applicability="Applicable",
        ),
    ]
    brief = generate_brief("Website", findings)
    assert brief.design_direction == TO_BE_CONFIRMED
    assert brief.budget == TO_BE_CONFIRMED
    assert brief.user_authentication == TO_BE_CONFIRMED


def test_brief_generator_unsupported_project_type_and_empty_findings() -> None:
    confirmed_finding = Finding(
        parameter_id="payment_gateway",
        label="Payment Gateway",
        status="Confirmed",
        quote="Stripe checkout",
        reason="Stated.",
        priority="Important",
        applicability="Applicable",
    )
    unsupported_brief = generate_brief("Mobile App", [confirmed_finding])
    assert unsupported_brief.draft_notice == DRAFT_NOTICE
    assert unsupported_brief.project_type == TO_BE_CONFIRMED
    assert unsupported_brief.payment_gateway == TO_BE_CONFIRMED

    not_applicable_finding = confirmed_finding.model_copy(
        update={"applicability": "Not Applicable"}
    )
    inapplicable_brief = generate_brief("Website", [not_applicable_finding])
    assert inapplicable_brief.payment_gateway == TO_BE_CONFIRMED

    empty_brief = generate_brief("Website", [])
    assert empty_brief.draft_notice == DRAFT_NOTICE
    assert empty_brief.project_type == "Website"
    assert empty_brief.website_type == TO_BE_CONFIRMED
    assert empty_brief.pages_and_scope == [TO_BE_CONFIRMED]
    assert empty_brief.features == [TO_BE_CONFIRMED]
    assert empty_brief.integrations == [TO_BE_CONFIRMED]


def test_briefs_export_preserves_edited_brief_and_supports_plain_format() -> None:
    edited = ProjectBrief(
        draft_notice=DRAFT_NOTICE,
        project_type="Website",
        website_type="Custom B2B portal",
        features=["SSO login", "Invoice download"],
        timeline="8 weeks",
    )
    resp = client.post(
        "/api/briefs",
        json={
            "brief": edited.model_dump(),
            "questions": [],
            "format": "plain",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["format"] == "plain"
    assert f"PROJECT BRIEF ({DRAFT_NOTICE})" in body["formatted_text"]
    assert "Website Type: Custom B2B portal" in body["formatted_text"]
    assert "Features: SSO login, Invoice download" in body["formatted_text"]
    assert "Timeline: 8 weeks" in body["formatted_text"]
    assert f"Budget: {TO_BE_CONFIRMED}" in body["formatted_text"]


def test_briefs_export_rejects_unsupported_format() -> None:
    resp = client.post(
        "/api/briefs",
        json={
            "brief": ProjectBrief().model_dump(),
            "format": "pdf",
        },
    )
    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert isinstance(detail, list)

    with pytest.raises(ValueError, match="Unsupported export format"):
        format_brief_for_export(ProjectBrief(), export_format="pdf")


def test_briefs_export_unexpected_error_returns_safe_500(monkeypatch) -> None:
    from app.api import briefs as briefs_api

    def _boom(*args, **kwargs):
        raise RuntimeError("sensitive internal detail")

    monkeypatch.setattr(briefs_api, "format_brief_for_export", _boom)
    resp = client.post(
        "/api/briefs",
        json={"brief": ProjectBrief().model_dump(), "format": "markdown"},
    )
    assert resp.status_code == 500
    body = resp.json()
    assert body["error_code"] == "INTERNAL_ERROR"
    assert "sensitive internal detail" not in body["detail"]


def test_settings_centralized_input_and_client_answer_limits() -> None:
    defaults = core_config.Settings(_env_file=None)
    assert defaults.max_input_chars == 5000
    assert defaults.max_client_answers == 20
    assert defaults.max_client_answer_chars == 2000
    assert defaults.max_total_client_answer_chars == 10000


def test_error_responses_sanitize_internal_details_and_client_text(monkeypatch, caplog) -> None:
    raw_request = "UNIQUE_CLIENT_SECRET_REQUEST_TEXT_12345"
    secret_answer = "SECRET_CLIENT_ANSWER_XYZ"
    leaked_msg = (
        f"Connection failed to http://secret:token@internal:11434/C:/private/key "
        f"for input {raw_request}"
    )

    async def _always_invalid(*args, **kwargs):
        raise LLMInvalidResponseError(leaked_msg)

    # Test UPSTREAM_AI_ERROR (502) and safe logging
    caplog.set_level(logging.INFO)
    caplog.clear()
    monkeypatch.setattr(analysis_service, "classify_request", _always_invalid)
    r_invalid = client.post(
        "/api/analyze",
        json={
            "text": raw_request,
            "client_answers": [
                {"answer_id": "ans_1", "parameter_id": "timeline", "text": secret_answer}
            ],
        },
    )
    assert r_invalid.status_code == 502
    body_invalid = r_invalid.json()
    assert set(body_invalid.keys()) == {"detail", "error_code"}
    assert body_invalid["error_code"] == "UPSTREAM_AI_ERROR"
    assert raw_request not in body_invalid["detail"]
    assert "secret:token" not in body_invalid["detail"]
    assert "C:/private/key" not in body_invalid["detail"]

    # Test unexpected internal exception (500) on /api/analyze
    async def _crash(*args, **kwargs):
        raise RuntimeError(leaked_msg)

    monkeypatch.setattr(analysis_service, "classify_request", _crash)
    r_500 = client.post(
        "/api/analyze",
        json={
            "text": raw_request,
            "client_answers": [
                {"answer_id": "ans_1", "parameter_id": "timeline", "text": secret_answer}
            ],
        },
    )
    assert r_500.status_code == 500
    body_500 = r_500.json()
    assert set(body_500.keys()) == {"detail", "error_code"}
    assert body_500["error_code"] == "INTERNAL_ERROR"
    assert raw_request not in body_500["detail"]
    assert "RuntimeError" not in body_500["detail"]
    assert "secret:token" not in body_500["detail"]

    # Verify logs contain safe operational metadata without raw client text, answers, or secrets
    log_text = caplog.text
    assert raw_request not in log_text
    assert secret_answer not in log_text
    assert "secret:token" not in log_text
    assert "C:/private/key" not in log_text
    assert "UPSTREAM_AI_ERROR" in log_text
    assert "exception_type=RuntimeError" in log_text
    # Each failure should log once at the API boundary, not at multiple layers
    assert sum(1 for r in caplog.records if r.levelno >= logging.WARNING) == 2


def test_llm_error_responses_never_leak_exception_text(monkeypatch) -> None:
    for exc, expected_status, expected_code in (
        (LLMUnavailableError("http://internal-ollama:11434/secret"), 503, "AI_SERVICE_UNAVAILABLE"),
        (LLMModelNotFoundError("/var/models/secret-path"), 503, "MODEL_NOT_FOUND"),
        (LLMTimeoutError("Bearer sk-secret-token"), 502, "AI_TIMEOUT"),
    ):
        class _RaisingLLM:
            def __init__(self, to_raise):
                self._to_raise = to_raise

            async def generate_json(self, *args, **kwargs):
                raise self._to_raise

        monkeypatch.setattr(analysis_service, "LLMClient", lambda e=exc: _RaisingLLM(e))
        resp = client.post("/api/analyze", json={"text": "Need a company website."})
        assert resp.status_code == expected_status
        body = resp.json()
        assert set(body.keys()) == {"detail", "error_code"}
        assert body["error_code"] == expected_code
        assert "secret" not in body["detail"].lower()
        assert "/var/models" not in body["detail"]
        assert "11434" not in body["detail"]


def test_briefs_export_error_never_logs_brief_content(monkeypatch, caplog) -> None:
    from app.api import briefs as briefs_api

    secret_objective = "CONFIDENTIAL_BRIEF_OBJECTIVE_98765"

    def _boom(*args, **kwargs):
        raise ValueError(f"Failed formatting {secret_objective}")

    caplog.set_level(logging.INFO)
    caplog.clear()
    monkeypatch.setattr(briefs_api, "format_brief_for_export", _boom)
    brief = ProjectBrief(project_objective=secret_objective)
    resp = client.post(
        "/api/briefs",
        json={"brief": brief.model_dump(), "format": "markdown"},
    )
    assert resp.status_code == 500
    body = resp.json()
    assert set(body.keys()) == {"detail", "error_code"}
    assert body["error_code"] == "INTERNAL_ERROR"
    assert secret_objective not in body["detail"]
    assert secret_objective not in caplog.text
    assert "exception_type=ValueError" in caplog.text
    assert sum(1 for r in caplog.records if r.levelno >= logging.WARNING) == 1


def test_existing_422_validation_behavior_preserved() -> None:
    missing_text = client.post("/api/analyze", json={})
    assert missing_text.status_code == 422
    assert isinstance(missing_text.json()["detail"], list)

    blank_text = client.post("/api/analyze", json={"text": "   \n\t  "})
    assert blank_text.status_code == 422
    assert isinstance(blank_text.json()["detail"], list)

    too_long = client.post("/api/analyze", json={"text": "x" * 5001})
    assert too_long.status_code == 422
    assert isinstance(too_long.json()["detail"], list)


def test_knowledge_base_loads_independently_of_cwd(tmp_path, monkeypatch) -> None:
    from app.knowledge_base import clear_kb_cache, load_kb_file

    monkeypatch.chdir(tmp_path)
    clear_kb_cache()
    domains = load_kb_file("domains.json")
    params = load_kb_file("website_parameters.json")
    assert len(domains.get("domains", [])) >= 1
    assert len(params.get("parameters", [])) == 16


def test_startup_fails_clearly_when_required_kb_missing(monkeypatch) -> None:
    from app import main as app_main

    def _missing_kb(filename: str):
        raise FileNotFoundError(filename)

    monkeypatch.setattr(app_main, "load_kb_file", _missing_kb)
    with pytest.raises(RuntimeError, match="Required knowledge-base file"):
        app_main.validate_startup_state()


def test_production_config_validation_rejects_dev_defaults_and_wildcards() -> None:
    valid_prod = core_config.Settings(
        _env_file=None,
        app_env="production",
        llm_provider="ollama",
        llm_base_url="https://ollama.internal.example.com",
        llm_model="qwen3:8b",
        allowed_origins="https://briefready.vercel.app/",
    )
    valid_prod.validate_production_config()
    assert valid_prod.cors_origins == ["https://briefready.vercel.app"]

    with pytest.raises(ValueError, match="localhost"):
        core_config.Settings(
            _env_file=None,
            app_env="production",
            llm_base_url="http://localhost:11434",
            allowed_origins="https://briefready.vercel.app",
        ).validate_production_config()

    with pytest.raises(ValueError, match="wildcards"):
        core_config.Settings(
            _env_file=None,
            app_env="production",
            llm_base_url="https://ollama.internal.example.com",
            allowed_origins="*",
        ).validate_production_config()

    with pytest.raises(ValueError, match="localhost"):
        core_config.Settings(
            _env_file=None,
            app_env="production",
            llm_base_url="https://ollama.internal.example.com",
            allowed_origins="http://localhost:3000",
        ).validate_production_config()


def test_app_lifespan_starts_and_health_succeeds() -> None:
    with TestClient(app) as lifespan_client:
        resp = lifespan_client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


def test_task4_input_limits_from_settings_enforced(monkeypatch) -> None:
    from app.schemas import analysis as analysis_schemas

    monkeypatch.setattr(analysis_schemas.settings, "max_input_chars", 25)
    too_long_dynamic = client.post("/api/analyze", json={"text": "x" * 26})
    assert too_long_dynamic.status_code == 422

    monkeypatch.setattr(analysis_schemas.settings, "max_input_chars", 5000)

    # More than 20 answers -> 422
    too_many = [
        {"answer_id": f"ans_{i}", "parameter_id": "features", "text": "Feature"}
        for i in range(21)
    ]
    assert (
        client.post(
            "/api/analyze",
            json={"text": "Need a company website.", "client_answers": too_many},
        ).status_code
        == 422
    )

    # Answer exceeding 2,000 characters -> 422
    assert (
        client.post(
            "/api/analyze",
            json={
                "text": "Need a company website.",
                "client_answers": [
                    {"answer_id": "ans_big", "parameter_id": "features", "text": "a" * 2001}
                ],
            },
        ).status_code
        == 422
    )

    # Combined answers exceeding 10,000 characters -> 422
    combined_over = [
        {"answer_id": f"ans_{i}", "parameter_id": "features", "text": "a" * 1800}
        for i in range(6)
    ]
    assert (
        client.post(
            "/api/analyze",
            json={"text": "Need a company website.", "client_answers": combined_over},
        ).status_code
        == 422
    )

    # Blank answer text -> 422
    assert (
        client.post(
            "/api/analyze",
            json={
                "text": "Need a company website.",
                "client_answers": [
                    {"answer_id": "ans_blank", "parameter_id": "features", "text": "   "}
                ],
            },
        ).status_code
        == 422
    )


def test_brief_generator_uses_resolving_client_answer_for_resolved_conflict() -> None:
    finding = Finding(
        finding_id="conflict:no_login_vs_auth_required",
        parameter_id="user_authentication",
        label="User Authentication",
        status="Confirmed",
        evidence=[
            Evidence(
                source="client_answer",
                source_id="ans_auth_1",
                quote="Require customer login",
                quote_start=0,
                quote_end=22,
            ),
            Evidence(
                source="original_request",
                source_id="original_request",
                quote="no login",
                quote_start=10,
                quote_end=18,
            ),
        ],
        resolution=ResolutionMetadata(
            state="resolved",
            history=[
                ResolutionEvent(
                    previous_status="Conflict",
                    new_status="Confirmed",
                    source="client_answer",
                    source_id="ans_auth_1",
                    evidence_index=0,
                    explanation="Resolved contradiction.",
                )
            ],
        ),
        quote="Require customer login",
        quote_start=0,
        quote_end=22,
        reason="Clarified.",
        priority="Important",
        applicability="Applicable",
    )
    brief = generate_brief("Website", [finding])
    assert brief.user_authentication == "Require customer login"


def test_end_to_end_api_conflict_resolution_and_nlp_source_attribution(monkeypatch) -> None:
    class _ConflictResolveLLM:
        async def generate_json(self, prompt: str, schema, system_prompt: str = ""):
            if schema is ClassificationOutput:
                return ClassificationOutput(
                    domain="Software & Technology",
                    project_type="Website",
                    confidence=0.95,
                )
            if schema is ExtractionOutput:
                if "Require user accounts and user login" in prompt:
                    return ExtractionOutput(
                        statements=[
                            ExtractedStatement(
                                parameter_id="user_authentication",
                                quote="Require user accounts and user login",
                                summary="Client confirmed auth.",
                            )
                        ]
                    )
                return ExtractionOutput(
                    statements=[
                        ExtractedStatement(
                            parameter_id="website_type",
                            quote="e-commerce website",
                            summary="E-commerce website.",
                        )
                    ]
                )
            if schema is StatusLabelerOutput:
                if "Require user accounts and user login" in prompt:
                    assert "conflict:no_login_vs_auth_required" in prompt
                    return StatusLabelerOutput(
                        findings=[
                            LabeledFindingDraft(
                                parameter_id="user_authentication",
                                label="User Authentication",
                                status="Confirmed",
                                quote="Require user accounts and user login",
                                reason="Clarified auth requirement.",
                                priority="Important",
                            )
                        ]
                    )
                return StatusLabelerOutput(
                    findings=[
                        LabeledFindingDraft(
                            parameter_id="website_type",
                            label="Website Type",
                            status="Confirmed",
                            quote="e-commerce website",
                            reason="Website type stated.",
                            priority="Blocker",
                        )
                    ]
                )
            if schema is QuestionGeneratorOutput:
                return QuestionGeneratorOutput(questions=[])
            raise AssertionError(f"Unexpected schema {schema}")

    monkeypatch.setattr(analysis_service, "LLMClient", lambda: _ConflictResolveLLM())
    req_text = "We need an e-commerce website with no login, plus user login for members."

    pass1 = client.post("/api/analyze", json={"text": req_text})
    assert pass1.status_code == 200
    d1 = pass1.json()
    assert any(f["status"] == "Conflict" and f["finding_id"] == "conflict:no_login_vs_auth_required" for f in d1["findings"])
    assert d1["brief"]["user_authentication"] == TO_BE_CONFIRMED

    pass2 = client.post(
        "/api/analyze",
        json={
            "text": req_text,
            "client_answers": [
                {
                    "answer_id": "ans_auth_1",
                    "parameter_id": "user_authentication",
                    "text": "Require user accounts and user login for members.",
                }
            ],
            "previous_findings": d1["findings"],
        },
    )
    assert pass2.status_code == 200
    d2 = pass2.json()
    assert all(f["status"] != "Conflict" for f in d2["findings"])
    auth = next(f for f in d2["findings"] if f["parameter_id"] == "user_authentication")
    assert auth["status"] == "Confirmed"
    assert auth["resolution"]["state"] == "resolved"
    assert auth["evidence"][0]["source"] == "client_answer"
    assert auth["evidence"][0]["source_id"] == "ans_auth_1"
    assert d2["brief"]["user_authentication"] == "Require user accounts and user login"
