"""Integration and API tests for the 7-stage pipeline, retries, briefs, and endpoints."""

from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient

from app.main import app
from app.pipeline.classifier import ClassificationOutput
from app.pipeline.extractor import ExtractedStatement, ExtractionOutput
from app.pipeline.question_generator import QuestionGeneratorOutput
from app.pipeline.status_labeler import LabeledFindingDraft, StatusLabelerOutput
from app.schemas.analysis import Question, TO_BE_CONFIRMED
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
