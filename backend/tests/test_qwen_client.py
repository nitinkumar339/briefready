"""Unit tests for QwenClient using mocked httpx transports."""

from __future__ import annotations

import json
import asyncio

import httpx
import pytest

from app.services.qwen_client import (
    OllamaModelNotFoundError,
    OllamaTimeoutError,
    OllamaUnavailableError,
    QwenClient,
    QwenInvalidResponseError,
)


def _valid_model_payload() -> dict:
    return {
        "confirmed": [
            {
                "id": "conf-1",
                "requirement": "Build an e-commerce website with online payments.",
                "evidence": "e-commerce website with online payments",
                "category": "scope",
            }
        ],
        "unclear": [],
        "missing": [
            {
                "id": "miss-1",
                "item": "Target launch date",
                "impact": "Cannot schedule milestones without a deadline.",
            }
        ],
        "questions": [
            {
                "id": "q-1",
                "question": "What is your target launch date?",
                "priority": "high",
                "related_to": "miss-1",
            }
        ],
        "deliverables": [
            {
                "id": "del-1",
                "title": "E-commerce Storefront",
                "description": "Web store with online payment integration.",
                "status": "confirmed",
            }
        ],
        "project_brief": {
            "project_title": "E-commerce Website",
            "overview": "An e-commerce website supporting online payments.",
            "objectives": ["Launch an online store with payment processing"],
            "target_users": "To be confirmed",
            "confirmed_scope": ["E-commerce website", "Online payments"],
            "out_of_scope": ["To be confirmed"],
            "timeline": "To be confirmed",
            "budget": "To be confirmed",
            "constraints_and_assumptions": ["To be confirmed"],
        },
    }


def test_ollama_connection_success() -> None:
    """QwenClient parses a valid structured JSON response from Ollama /api/chat."""
    expected = _valid_model_payload()

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        body = json.loads(request.content.decode("utf-8"))
        assert body["model"] == "qwen3:8b"
        assert body["stream"] is False
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": json.dumps(expected)}},
        )

    async def run() -> dict:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            client = QwenClient(
                base_url="http://localhost:11434",
                model="qwen3:8b",
                timeout=30.0,
                http_client=http_client,
            )
            return await client.analyze_request("I need an e-commerce website with online payments.")

    result = asyncio.run(run())
    assert result == expected


def test_ollama_unavailable() -> None:
    """QwenClient raises OllamaUnavailableError on connection failure."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            client = QwenClient(http_client=http_client)
            await client.analyze_request("I need a website.")

    with pytest.raises(OllamaUnavailableError):
        asyncio.run(run())


def test_ollama_model_not_installed() -> None:
    """QwenClient raises OllamaModelNotFoundError when Ollama returns 404."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "model 'qwen3:8b' not found"})

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            client = QwenClient(http_client=http_client)
            await client.analyze_request("I need a website.")

    with pytest.raises(OllamaModelNotFoundError):
        asyncio.run(run())


def test_ollama_request_timeout() -> None:
    """QwenClient raises OllamaTimeoutError when Ollama exceeds timeout."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out", request=request)

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            client = QwenClient(http_client=http_client)
            await client.analyze_request("I need a website.")

    with pytest.raises(OllamaTimeoutError):
        asyncio.run(run())


def test_qwen_returns_invalid_json() -> None:
    """QwenClient raises QwenInvalidResponseError when model content is not valid JSON."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": "Here is your brief: {invalid json"}},
        )

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            client = QwenClient(http_client=http_client)
            await client.analyze_request("I need a website.")

    with pytest.raises(QwenInvalidResponseError):
        asyncio.run(run())
