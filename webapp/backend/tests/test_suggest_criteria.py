"""
Tests for the Suggest Criteria API endpoint.

Tests cover:
- Successful suggestions from OpenAI and Anthropic providers
- Validation errors (missing/short prompt, missing API key)
- Unknown model handling
- LLM API failure handling
- Malformed LLM response handling
"""
import json
import os
import sys
from unittest.mock import AsyncMock, patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

VALID_PAYLOAD = {
    "prompt": "What is NVIDIA's current stock price?",
    "llm_model": "gpt-4o-mini",
    "llm_api_key": "sk-test-key-12345",
}


class TestSuggestCriteriaValidation:
    """Given invalid input, the endpoint should return 422."""

    def test_missing_prompt(self):
        """Given a request without a prompt, When POST is sent, Then 422 is returned."""
        resp = client.post("/api/suggest-criteria", json={
            "llm_model": "gpt-4o-mini",
            "llm_api_key": "sk-test",
        })
        assert resp.status_code == 422

    def test_prompt_too_short(self):
        """Given a prompt shorter than 5 chars, When POST is sent, Then 422 is returned."""
        resp = client.post("/api/suggest-criteria", json={
            "prompt": "Hi",
            "llm_model": "gpt-4o-mini",
            "llm_api_key": "sk-test",
        })
        assert resp.status_code == 422

    def test_missing_api_key(self):
        """Given a request without an API key, When POST is sent, Then 422 is returned."""
        resp = client.post("/api/suggest-criteria", json={
            "prompt": "What is the stock price of NVIDIA?",
            "llm_model": "gpt-4o-mini",
        })
        assert resp.status_code == 422

    def test_unknown_model(self):
        """Given an unknown model ID, When POST is sent, Then 400 is returned."""
        resp = client.post("/api/suggest-criteria", json={
            "prompt": "What is the stock price of NVIDIA?",
            "llm_model": "unknown-model-xyz",
            "llm_api_key": "sk-test",
        })
        assert resp.status_code == 400
        assert "Unknown model" in resp.json()["detail"]


class TestSuggestCriteriaOpenAI:
    """Given a valid request with an OpenAI model."""

    @patch("app.api.suggest_criteria._call_openai", new_callable=AsyncMock)
    def test_success(self, mock_call):
        """Given the LLM returns valid JSON, When POST is sent, Then criteria are returned."""
        mock_call.return_value = json.dumps({
            "criteria": [
                "QAgent must include a numeric stock price",
                "Response must mention NVIDIA or NVDA ticker",
                "QAgent must provide a recent date for the price",
            ]
        })
        resp = client.post("/api/suggest-criteria", json=VALID_PAYLOAD)
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["criteria"]) == 3
        assert "numeric stock price" in data["criteria"][0]

    @patch("app.api.suggest_criteria._call_openai", new_callable=AsyncMock)
    def test_caps_at_eight(self, mock_call):
        """Given the LLM returns more than 8 criteria, When POST is sent, Then only 8 are returned."""
        mock_call.return_value = json.dumps({
            "criteria": [f"Criterion {i}" for i in range(12)]
        })
        resp = client.post("/api/suggest-criteria", json=VALID_PAYLOAD)
        assert resp.status_code == 200
        assert len(resp.json()["criteria"]) == 8

    @patch("app.api.suggest_criteria._call_openai", new_callable=AsyncMock)
    def test_existing_criteria_passed_to_llm(self, mock_call):
        """Given existing criteria are provided, When POST is sent, Then the user message includes them."""
        mock_call.return_value = json.dumps({
            "criteria": ["Q must provide new insight"]
        })
        payload = {
            **VALID_PAYLOAD,
            "existing_criteria": ["Q must include a numeric value", "Q must mention NVDA"],
        }
        resp = client.post("/api/suggest-criteria", json=payload)
        assert resp.status_code == 200
        call_args = mock_call.call_args
        user_message = call_args[0][3]  # 4th positional arg is user message
        assert "Q must include a numeric value" in user_message
        assert "Q must mention NVDA" in user_message



class TestSuggestCriteriaAnthropic:
    """Given a valid request with an Anthropic model."""

    @patch("app.api.suggest_criteria._call_anthropic", new_callable=AsyncMock)
    def test_success(self, mock_call):
        """Given the LLM returns valid JSON, When POST is sent, Then criteria are returned."""
        mock_call.return_value = json.dumps({
            "criteria": [
                "QAgent must include a numeric value",
                "Response must be relevant to the query",
            ]
        })
        payload = {**VALID_PAYLOAD, "llm_model": "claude-haiku-4-5-20251001"}
        resp = client.post("/api/suggest-criteria", json=payload)
        assert resp.status_code == 200
        assert len(resp.json()["criteria"]) == 2


class TestSuggestCriteriaErrors:
    """Given LLM API failures or malformed responses."""

    @patch("app.api.suggest_criteria._call_openai", new_callable=AsyncMock)
    def test_llm_api_error(self, mock_call):
        """Given the LLM API returns an HTTP error, When POST is sent, Then 502 is returned."""
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_call.side_effect = httpx.HTTPStatusError(
            "Rate limited", request=MagicMock(), response=mock_response
        )
        resp = client.post("/api/suggest-criteria", json=VALID_PAYLOAD)
        assert resp.status_code == 502

    @patch("app.api.suggest_criteria._call_openai", new_callable=AsyncMock)
    def test_malformed_json(self, mock_call):
        """Given the LLM returns invalid JSON, When POST is sent, Then 502 is returned."""
        mock_call.return_value = "This is not JSON at all"
        resp = client.post("/api/suggest-criteria", json=VALID_PAYLOAD)
        assert resp.status_code == 502

    @patch("app.api.suggest_criteria._call_openai", new_callable=AsyncMock)
    def test_missing_criteria_key(self, mock_call):
        """Given the LLM returns JSON without criteria key, When POST is sent, Then empty list returned."""
        mock_call.return_value = json.dumps({"suggestions": ["a", "b"]})
        resp = client.post("/api/suggest-criteria", json=VALID_PAYLOAD)
        assert resp.status_code == 200
        assert resp.json()["criteria"] == []
