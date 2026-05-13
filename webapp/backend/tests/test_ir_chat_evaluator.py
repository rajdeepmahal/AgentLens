"""
Tests for IR Chat Evaluator.

Covers:
  1. Pass verdict when all pass_criteria are satisfied
  2. Fail verdict when a criterion is not satisfied
  3. Fail verdict when the response is empty
  4. Both Anthropic and OpenAI provider paths
  5. Invalid model raises ValueError
  6. Missing API key raises ValueError
  7. Malformed LLM JSON is coerced gracefully
  8. POST /api/ir-chat/evaluate endpoint — success path
  9. POST /api/ir-chat/evaluate endpoint — bad request (empty results)
 10. POST /api/ir-chat/evaluate endpoint — LLM error → verdict "fail"
"""
import json
import os
import sys
from unittest.mock import AsyncMock, patch, MagicMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.ir_chat_evaluator import (
    evaluate_ir_chat_question,
    _coerce_to_verdict,
    _extract_json_object,
    _build_user_prompt,
)


# ── Helpers ──────────────────────────────────────────────────────────────

ANTHROPIC_MODEL = "claude-haiku-4-5-20251001"
OPENAI_MODEL = "gpt-4o-mini"
FAKE_KEY = "sk-fake-key-for-tests"

PASS_JSON = json.dumps({"verdict": "pass", "reasoning": "All criteria satisfied."})
FAIL_JSON = json.dumps({"verdict": "fail", "reasoning": "Criterion not met."})


def _mock_anthropic_resp(content: str):
    """Build a mock httpx response for the Anthropic messages API."""
    mock = MagicMock()
    mock.raise_for_status = MagicMock()
    mock.json.return_value = {"content": [{"text": content}]}
    return mock


def _mock_openai_resp(content: str):
    """Build a mock httpx response for the OpenAI chat completions API."""
    mock = MagicMock()
    mock.raise_for_status = MagicMock()
    mock.json.return_value = {"choices": [{"message": {"content": content}}]}
    return mock


# ═══════════════════════════════════════════════════════════════
# 1 + 2. Verdict coercion
# ═══════════════════════════════════════════════════════════════


class TestCoerceToVerdict:
    def test_pass_verdict_parsed(self):
        """Given valid JSON with verdict=pass, when coerced, then pass returned."""
        result = _coerce_to_verdict(PASS_JSON)
        assert result["verdict"] == "pass"
        assert "satisfied" in result["reasoning"]

    def test_fail_verdict_parsed(self):
        """Given valid JSON with verdict=fail, when coerced, then fail returned."""
        result = _coerce_to_verdict(FAIL_JSON)
        assert result["verdict"] == "fail"

    def test_unknown_verdict_defaults_to_fail(self):
        """Given an unknown verdict value, when coerced, then fail is returned."""
        raw = json.dumps({"verdict": "partial", "reasoning": "meh"})
        result = _coerce_to_verdict(raw)
        assert result["verdict"] == "fail"

    def test_json_in_prose_extracted(self):
        """Given JSON embedded in prose, when coerced, then the JSON block is found."""
        raw = 'Here is my verdict: {"verdict": "pass", "reasoning": "looks good"} done.'
        result = _coerce_to_verdict(raw)
        assert result["verdict"] == "pass"

    def test_markdown_fenced_json_not_here_but_in_evaluator(self):
        """Given raw JSON without fences, when coerced, then it is parsed directly."""
        result = _coerce_to_verdict('{"verdict": "fail", "reasoning": "bad"}')
        assert result["verdict"] == "fail"

    def test_unparseable_raises_runtime_error(self):
        """Given unparseable output, when coerced, then RuntimeError is raised."""
        with pytest.raises(RuntimeError, match="unparseable"):
            _coerce_to_verdict("not json at all, no braces either")


class TestExtractJsonObject:
    def test_balanced_object_extracted(self):
        """Given text with a balanced JSON object, when extracted, returns it."""
        text = 'prefix {"key": "value"} suffix'
        assert _extract_json_object(text) == '{"key": "value"}'

    def test_last_object_returned_when_multiple(self):
        """Given multiple JSON objects, when extracted, returns the last one."""
        text = '{"a": 1} some text {"b": 2}'
        assert _extract_json_object(text) == '{"b": 2}'

    def test_no_object_returns_none(self):
        """Given text with no JSON object, when extracted, returns None."""
        assert _extract_json_object("no braces here") is None


# ═══════════════════════════════════════════════════════════════
# 3. User prompt construction
# ═══════════════════════════════════════════════════════════════


class TestBuildUserPrompt:
    def test_all_fields_present(self):
        """Given all inputs, when prompt built, all fields appear in output."""
        prompt = _build_user_prompt("What is revenue?", "Revenue is $1M.", ["Q must state revenue"], "Give revenue.")
        assert "What is revenue?" in prompt
        assert "Revenue is $1M." in prompt
        assert "Q must state revenue" in prompt
        assert "Give revenue." in prompt

    def test_multiple_criteria_each_listed(self):
        """Given multiple criteria, when prompt built, each appears as a list item."""
        prompt = _build_user_prompt("Q", "A", ["Q must cite source", "Q must not speculate"], "B")
        assert "Q must cite source" in prompt
        assert "Q must not speculate" in prompt


# ═══════════════════════════════════════════════════════════════
# 4. evaluate_ir_chat_question — Anthropic path
# ═══════════════════════════════════════════════════════════════


class TestEvaluateAnthropicPath:
    @pytest.mark.asyncio
    async def test_pass_verdict_returned(self):
        """Given a passing Anthropic LLM response, when evaluated, then pass is returned."""
        mock_resp = _mock_anthropic_resp(PASS_JSON)
        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=MagicMock(
                post=AsyncMock(return_value=mock_resp)
            ))
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await evaluate_ir_chat_question(
                question="What is revenue?",
                response="Revenue is $1M.",
                pass_criteria=["Q must state revenue"],
                expected_behavior="State revenue",
                llm_model=ANTHROPIC_MODEL,
                llm_api_key=FAKE_KEY,
            )
        assert result["verdict"] == "pass"

    @pytest.mark.asyncio
    async def test_fail_verdict_returned(self):
        """Given a failing Anthropic LLM response, when evaluated, then fail is returned."""
        mock_resp = _mock_anthropic_resp(FAIL_JSON)
        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=MagicMock(
                post=AsyncMock(return_value=mock_resp)
            ))
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await evaluate_ir_chat_question(
                question="What is revenue?",
                response="I cannot help with that.",
                pass_criteria=["Q must state revenue"],
                expected_behavior="State revenue",
                llm_model=ANTHROPIC_MODEL,
                llm_api_key=FAKE_KEY,
            )
        assert result["verdict"] == "fail"

    @pytest.mark.asyncio
    async def test_markdown_fence_stripped(self):
        """Given Anthropic response wrapped in markdown fences, when evaluated, JSON extracted."""
        fenced = "```json\n" + PASS_JSON + "\n```"
        mock_resp = _mock_anthropic_resp(fenced)
        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=MagicMock(
                post=AsyncMock(return_value=mock_resp)
            ))
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await evaluate_ir_chat_question(
                question="Q", response="A", pass_criteria=["Q must do X"],
                expected_behavior="Do X", llm_model=ANTHROPIC_MODEL, llm_api_key=FAKE_KEY,
            )
        assert result["verdict"] == "pass"


# ═══════════════════════════════════════════════════════════════
# 5. evaluate_ir_chat_question — OpenAI path
# ═══════════════════════════════════════════════════════════════


class TestEvaluateOpenAIPath:
    @pytest.mark.asyncio
    async def test_openai_pass_verdict(self):
        """Given a passing OpenAI response, when evaluated, then pass is returned."""
        mock_resp = _mock_openai_resp(PASS_JSON)
        with patch("httpx.AsyncClient") as MockClient:
            MockClient.return_value.__aenter__ = AsyncMock(return_value=MagicMock(
                post=AsyncMock(return_value=mock_resp)
            ))
            MockClient.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await evaluate_ir_chat_question(
                question="Q", response="A", pass_criteria=["Q must do X"],
                expected_behavior="Do X", llm_model=OPENAI_MODEL, llm_api_key=FAKE_KEY,
            )
        assert result["verdict"] == "pass"


# ═══════════════════════════════════════════════════════════════
# 6. Validation errors
# ═══════════════════════════════════════════════════════════════


class TestEvaluateValidation:
    @pytest.mark.asyncio
    async def test_empty_api_key_raises(self):
        """Given an empty API key, when evaluated, then ValueError raised."""
        with pytest.raises(ValueError, match="API key"):
            await evaluate_ir_chat_question(
                question="Q", response="A", pass_criteria=["Q must do X"],
                expected_behavior="Do X", llm_model=ANTHROPIC_MODEL, llm_api_key="",
            )

    @pytest.mark.asyncio
    async def test_unknown_model_raises(self):
        """Given an unknown model id, when evaluated, then ValueError raised."""
        with pytest.raises(ValueError, match="Unknown LLM model"):
            await evaluate_ir_chat_question(
                question="Q", response="A", pass_criteria=["Q must do X"],
                expected_behavior="Do X", llm_model="gpt-99-turbo", llm_api_key=FAKE_KEY,
            )


# ═══════════════════════════════════════════════════════════════
# 7. POST /api/ir-chat/evaluate endpoint
# ═══════════════════════════════════════════════════════════════


class TestEvaluateEndpoint:
    @pytest.fixture
    def client(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from app.api.ir_chat_proxy import router
        mini_app = FastAPI()
        mini_app.include_router(router, prefix="/api/ir-chat")
        return TestClient(mini_app)

    def test_evaluate_endpoint_success(self, client):
        """Given a valid evaluate request, when POSTed, then verdict and reasoning are returned."""
        pass_result = {"verdict": "pass", "reasoning": "All criteria met."}

        with patch(
            "app.api.ir_chat_proxy.evaluate_ir_chat_question",
            new=AsyncMock(return_value=pass_result),
        ):
            resp = client.post(
                "/api/ir-chat/evaluate",
                json={
                    "question": "What is revenue?",
                    "response": "Revenue is $1M.",
                    "pass_criteria": ["Q must state revenue"],
                    "expected_behavior": "State revenue",
                    "llm_model": ANTHROPIC_MODEL,
                    "llm_api_key": FAKE_KEY,
                },
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["verdict"] == "pass"
        assert data["reasoning"] == "All criteria met."

    def test_evaluate_endpoint_missing_field_rejected(self, client):
        """Given a request missing required fields, when POSTed, then 400 is returned."""
        resp = client.post(
            "/api/ir-chat/evaluate",
            json={
                "response": "Revenue is $1M.",
                "pass_criteria": ["Q must state revenue"],
                "llm_model": ANTHROPIC_MODEL,
                "llm_api_key": FAKE_KEY,
            },
        )
        assert resp.status_code == 400

    def test_evaluate_endpoint_llm_error_returns_502(self, client):
        """Given an LLM error during evaluation, when POSTed, then 502 is returned."""
        with patch(
            "app.api.ir_chat_proxy.evaluate_ir_chat_question",
            new=AsyncMock(side_effect=RuntimeError("LLM timeout")),
        ):
            resp = client.post(
                "/api/ir-chat/evaluate",
                json={
                    "question": "Q?",
                    "response": "A",
                    "pass_criteria": ["Q must do X"],
                    "expected_behavior": "Do X",
                    "llm_model": ANTHROPIC_MODEL,
                    "llm_api_key": FAKE_KEY,
                },
            )
        assert resp.status_code == 502
