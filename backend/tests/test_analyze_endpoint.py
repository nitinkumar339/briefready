"""End-to-end API tests for POST /api/analyze with mocked QwenClient."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.services import analyzer
from app.services.qwen_client import (
    OllamaModelNotFoundError,
    OllamaTimeoutError,
    OllamaUnavailableError,
)

client = TestClient(app)


def test_analyze_endpoint_complete_workflow(monkeypatch) -> None:
    """POST /api/analyze validates input, calls Qwen, runs evidence validation, and returns 200."""
    raw_request = "I need an e-commerce website with online payments."

    class FakeQwenClient:
        async def analyze_request(self, project_request: str) -> dict:
            assert project_request == raw_request
            return {
                "confirmed": [
                    {
                        "id": "conf-1",
                        "requirement": "Build an e-commerce website.",
                        "evidence": "e-commerce website",
                        "category": "scope",
                    },
                    {
                        "id": "conf-2",
                        "requirement": "Support online payments.",
                        "evidence": "online payments",
                        "category": "payments",
                    },
                    {
                        "id": "conf-fake",
                        "requirement": "Include iOS mobile app.",
                        "evidence": "also build an iOS app",
                        "category": "platform",
                    },
                ],
                "unclear": [
                    {
                        "id": "unc-1",
                        "item": "Payment gateway selection",
                        "reason": "Mentions online payments without specifying provider.",
                        "evidence": "online payments",
                    }
                ],
                "missing": [
                    {
                        "id": "miss-1",
                        "item": "Target launch date",
                        "impact": "Needed to plan delivery timeline.",
                    },
                    {
                        "id": "miss-2",
                        "item": "Budget",
                        "impact": "Determines architecture and scope options.",
                    },
                ],
                "questions": [
                    {
                        "id": "q-1",
                        "question": "Which payment provider (e.g., Stripe, Razorpay) do you prefer?",
                        "priority": "high",
                        "related_to": "unc-1",
                    }
                ],
                "deliverables": [
                    {
                        "id": "del-1",
                        "title": "E-commerce Web Application",
                        "description": "Online store with payment checkout.",
                        "status": "confirmed",
                    }
                ],
                "project_brief": {
                    "project_title": "E-commerce Website",
                    "overview": "An e-commerce website with online payments.",
                    "objectives": ["Sell products online"],
                    "target_users": "To be confirmed",
                    "confirmed_scope": ["E-commerce website", "Online payments"],
                    "out_of_scope": ["To be confirmed"],
                    "timeline": "To be confirmed",
                    "budget": "To be confirmed",
                    "constraints_and_assumptions": ["To be confirmed"],
                },
            }

    monkeypatch.setattr(analyzer, "QwenClient", FakeQwenClient)

    response = client.post("/api/analyze", json={"project_request": raw_request})
    assert response.status_code == 200
    data = response.json()

    assert set(data.keys()) == {
        "confirmed",
        "unclear",
        "missing",
        "questions",
        "deliverables",
        "project_brief",
    }
    assert [item["id"] for item in data["confirmed"]] == ["conf-1", "conf-2"]
    assert len(data["unclear"]) == 1
    assert len(data["missing"]) == 2
    assert "evidence" not in data["missing"][0]
    assert data["project_brief"]["timeline"] == "To be confirmed"
    assert data["project_brief"]["budget"] == "To be confirmed"


def test_analyze_endpoint_rejects_invalid_pydantic_model_output(monkeypatch) -> None:
    """POST /api/analyze returns 502 when Qwen output fails Pydantic AnalyzeResponse validation."""

    class InvalidSchemaClient:
        async def analyze_request(self, project_request: str) -> dict:
            return {"confirmed": "not-a-list"}

    monkeypatch.setattr(analyzer, "QwenClient", InvalidSchemaClient)

    response = client.post(
        "/api/analyze",
        json={"project_request": "I need an e-commerce website with online payments."},
    )
    assert response.status_code == 502
    assert response.json()["error_code"] == "UPSTREAM_AI_ERROR"


def test_analyze_endpoint_ollama_unavailable(monkeypatch) -> None:
    """POST /api/analyze returns 503 when Ollama cannot be reached."""

    class UnavailableClient:
        async def analyze_request(self, project_request: str) -> dict:
            raise OllamaUnavailableError("Local Ollama service is unavailable.")

    monkeypatch.setattr(analyzer, "QwenClient", UnavailableClient)

    response = client.post(
        "/api/analyze",
        json={"project_request": "I need a website."},
    )
    assert response.status_code == 503
    assert response.json()["error_code"] == "AI_SERVICE_UNAVAILABLE"


def test_analyze_endpoint_model_not_installed(monkeypatch) -> None:
    """POST /api/analyze returns 503 when the Qwen model is not installed."""

    class MissingModelClient:
        async def analyze_request(self, project_request: str) -> dict:
            raise OllamaModelNotFoundError("Configured Ollama model 'qwen3:8b' is not installed.")

    monkeypatch.setattr(analyzer, "QwenClient", MissingModelClient)

    response = client.post(
        "/api/analyze",
        json={"project_request": "I need a website."},
    )
    assert response.status_code == 503
    assert response.json()["error_code"] == "MODEL_NOT_FOUND"


def test_analyze_endpoint_timeout(monkeypatch) -> None:
    """POST /api/analyze returns 502 when Ollama times out."""

    class TimeoutClient:
        async def analyze_request(self, project_request: str) -> dict:
            raise OllamaTimeoutError("AI analysis timed out.")

    monkeypatch.setattr(analyzer, "QwenClient", TimeoutClient)

    response = client.post(
        "/api/analyze",
        json={"project_request": "I need a website."},
    )
    assert response.status_code == 502
    assert response.json()["error_code"] == "AI_TIMEOUT"


def test_analyze_endpoint_blank_request_returns_422() -> None:
    """Blank project_request triggers FastAPI/Pydantic 422 validation error."""
    response = client.post("/api/analyze", json={"project_request": "   "})
    assert response.status_code == 422
