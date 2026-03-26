"""
Tests for the Visualization Evaluator Service.

Covers filtering, rendering, multimodal judge calls, error handling,
and aggregation with mocked Playwright and LLM APIs.
"""
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Ensure backend root is on sys.path for `app.*` imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
# Ensure project root is on sys.path for `src.*` imports
_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent.parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from app.core.visual_eval_types import (
    AggregateVisualEvalResult,
    DOMExtractedData,
    VisualEvalResult,
)
from app.services.visualization_evaluator import (
    VIZ_TOOLS,
    VisualizationEvaluator,
    visualization_evaluator,
)


# ── Fixtures ───────────────────────────────────────────────────


def _make_tool_call(name: str, arguments: str = "{}") -> Dict[str, Any]:
    """Helper to create a tool call dict in standard format."""
    return {
        "id": f"tc_{name}",
        "type": "function",
        "function": {
            "name": name,
            "arguments": arguments,
        },
    }


# ── Test: _filter_viz_tool_calls ───────────────────────────────


class TestFilterVizToolCalls:
    """Tests for VisualizationEvaluator._filter_viz_tool_calls."""

    def test_filter_viz_tool_calls_returns_only_viz_tools(self) -> None:
        """Given a mix of viz and non-viz tool calls,
        When filtering,
        Then only visualization tools are returned.
        """
        evaluator = VisualizationEvaluator()
        tool_calls = [
            _make_tool_call("present_data_table", '{"title":"T"}'),
            _make_tool_call("search_documents", '{"q":"test"}'),
            _make_tool_call("PresentChart", '{"type":"bar"}'),
            _make_tool_call("get_financials", '{}'),
            _make_tool_call("present_kpis", '{"kpis":[]}'),
        ]

        result = evaluator._filter_viz_tool_calls(tool_calls)

        assert len(result) == 3
        names = [tc["function"]["name"] for tc in result]
        assert names == ["present_data_table", "PresentChart", "present_kpis"]

    def test_filter_viz_tool_calls_empty_log(self) -> None:
        """Given an empty list of tool calls,
        When filtering,
        Then an empty list is returned.
        """
        evaluator = VisualizationEvaluator()

        result = evaluator._filter_viz_tool_calls([])

        assert result == []


# ── Test: evaluate — Playwright not installed ──────────────────


class TestEvaluateSkips:
    """Tests for evaluate() when Playwright is unavailable or no viz tools."""

    @pytest.mark.asyncio
    async def test_evaluate_skips_when_no_playwright(self) -> None:
        """Given Playwright is not installed,
        When evaluate is called with viz tool calls,
        Then all results have 'skipped' verdict.
        """
        evaluator = VisualizationEvaluator()
        tool_calls = [_make_tool_call("present_data_table")]

        with patch.dict("sys.modules", {"playwright": None, "playwright.async_api": None}):
            # Force ImportError on playwright.async_api
            import importlib

            original_import = __builtins__.__import__ if hasattr(__builtins__, '__import__') else __import__

            def mock_import(name: str, *args: Any, **kwargs: Any) -> Any:
                if "playwright" in name:
                    raise ImportError("No module named 'playwright'")
                return original_import(name, *args, **kwargs)

            with patch("builtins.__import__", side_effect=mock_import):
                result = await evaluator.evaluate(
                    tool_calls=tool_calls,
                    agent_response_text="Here is a table.",
                    user_query="Show me data",
                    judge_criteria=["Q must show a table"],
                    llm_model="gpt-4o-mini",
                    llm_api_key="test-key",
                )

        assert result.verdict == "skipped"
        assert result.skipped == 1
        assert len(result.results) == 1
        assert result.results[0].verdict == "skipped"

    @pytest.mark.asyncio
    async def test_evaluate_skips_when_no_viz_tools(self) -> None:
        """Given no visualization tool calls,
        When evaluate is called,
        Then returns 'no_visualizations' verdict.
        """
        evaluator = VisualizationEvaluator()
        tool_calls = [
            _make_tool_call("search_documents", '{"q":"test"}'),
            _make_tool_call("get_financials", '{}'),
        ]

        result = await evaluator.evaluate(
            tool_calls=tool_calls,
            agent_response_text="Some text",
            user_query="Show me data",
            judge_criteria=[],
            llm_model="gpt-4o-mini",
            llm_api_key="test-key",
        )

        assert result.verdict == "no_visualizations"
        assert result.total_visualizations == 0
        assert result.results == []


# ── Test: render_standalone_page ───────────────────────────────


class TestRenderStandalonePage:
    """Tests for render_standalone_page from widget_renderer."""

    def test_render_standalone_page_chart(self) -> None:
        """Given a chart tool call,
        When rendering standalone page,
        Then valid HTML with canvas is returned.
        """
        from src.test_helpers.widget_renderer import render_standalone_page

        args = json.dumps({
            "type": "bar",
            "title": "Revenue",
            "data": {"labels": ["Q1", "Q2"], "datasets": [{"data": [100, 200]}]},
        })

        html = render_standalone_page("PresentChart", args)

        assert html is not None
        assert "<!DOCTYPE html>" in html
        assert "<canvas" in html
        assert "Revenue" in html

    def test_render_standalone_page_table(self) -> None:
        """Given a table tool call,
        When rendering standalone page,
        Then valid HTML with table element is returned.
        """
        from src.test_helpers.widget_renderer import render_standalone_page

        args = json.dumps({
            "title": "Companies",
            "columns": [{"id": "name", "label": "Name"}, {"id": "rev", "label": "Revenue"}],
            "rows": [{"id": "1", "name": "Acme", "rev": "$1M"}],
        })

        html = render_standalone_page("present_data_table", args)

        assert html is not None
        assert "<!DOCTYPE html>" in html
        assert "<table" in html
        assert "Companies" in html
        assert "Acme" in html

    def test_render_standalone_page_kpis(self) -> None:
        """Given KPI tool call arguments,
        When rendering standalone page,
        Then valid HTML with KPI cards is returned.
        """
        from src.test_helpers.widget_renderer import render_standalone_page

        args = json.dumps({
            "title": "Dashboard",
            "kpis": [
                {"label": "Revenue", "value": "$1.2B", "change": "+5%"},
                {"label": "EPS", "value": "$3.50", "change": "-2%"},
            ],
        })

        html = render_standalone_page("PresentKPIs", args)

        assert html is not None
        assert "<!DOCTYPE html>" in html
        assert "Revenue" in html
        assert "$1.2B" in html
        assert "Dashboard" in html


# ── Test: multimodal judge format ──────────────────────────────


class TestMultimodalJudgeFormat:
    """Tests for OpenAI and Anthropic multimodal API call formatting."""

    @pytest.mark.asyncio
    async def test_multimodal_judge_openai_format(self) -> None:
        """Given an OpenAI model,
        When calling the multimodal judge,
        Then the request uses image_url content format.
        """
        evaluator = VisualizationEvaluator()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "verdict": "pass",
                        "reasoning": "Looks good",
                        "visual_issues": [],
                    })
                }
            }]
        }

        captured_request: Dict[str, Any] = {}

        async def mock_post(url: str, **kwargs: Any) -> Any:
            captured_request["url"] = url
            captured_request["json"] = kwargs.get("json")
            return mock_response

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client.post = mock_post

        with patch("app.services.visualization_evaluator.httpx.AsyncClient", return_value=mock_client):
            result = await evaluator._call_openai_multimodal(
                screenshot_b64="dGVzdA==",
                user_prompt="Evaluate this chart",
                llm_model="gpt-4o-mini",
                llm_api_key="sk-test",
                tool_name="PresentChart",
            )

        assert result.verdict == "pass"
        assert captured_request["url"] == "https://api.openai.com/v1/chat/completions"
        messages = captured_request["json"]["messages"]
        user_content = messages[1]["content"]
        assert any(c.get("type") == "image_url" for c in user_content)

    @pytest.mark.asyncio
    async def test_multimodal_judge_anthropic_format(self) -> None:
        """Given an Anthropic model,
        When calling the multimodal judge,
        Then the request uses image source base64 format.
        """
        evaluator = VisualizationEvaluator()

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "content": [{
                "type": "text",
                "text": json.dumps({
                    "verdict": "partial",
                    "reasoning": "Minor issues",
                    "visual_issues": ["No title"],
                })
            }]
        }

        captured_request: Dict[str, Any] = {}

        async def mock_post(url: str, **kwargs: Any) -> Any:
            captured_request["url"] = url
            captured_request["json"] = kwargs.get("json")
            return mock_response

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client.post = mock_post

        with patch("app.services.visualization_evaluator.httpx.AsyncClient", return_value=mock_client):
            result = await evaluator._call_anthropic_multimodal(
                screenshot_b64="dGVzdA==",
                user_prompt="Evaluate this chart",
                llm_model="claude-haiku-4-5-20251001",
                llm_api_key="sk-ant-test",
                tool_name="PresentChart",
            )

        assert result.verdict == "partial"
        assert captured_request["url"] == "https://api.anthropic.com/v1/messages"
        messages = captured_request["json"]["messages"]
        user_content = messages[0]["content"]
        assert any(c.get("type") == "image" for c in user_content)
        image_block = [c for c in user_content if c.get("type") == "image"][0]
        assert image_block["source"]["type"] == "base64"

    @pytest.mark.asyncio
    async def test_multimodal_judge_malformed_response(self) -> None:
        """Given a non-JSON LLM response,
        When parsing the judge response,
        Then an error result is returned gracefully.
        """
        evaluator = VisualizationEvaluator()

        result = evaluator._parse_judge_response(
            "This is not JSON at all!", "PresentChart"
        )

        assert result.verdict == "error"
        assert "Malformed JSON" in result.reasoning


# ── Test: evaluate timeout ─────────────────────────────────────


class TestEvaluateTimeout:
    """Tests for timeout handling during visual evaluation."""

    @pytest.mark.asyncio
    async def test_evaluate_timeout_returns_error(self) -> None:
        """Given Playwright times out,
        When evaluating a visualization,
        Then an error verdict is returned.
        """
        evaluator = VisualizationEvaluator()
        tool_calls = [_make_tool_call("present_data_table", '{"title":"T"}')]

        async def mock_render(*args: Any, **kwargs: Any) -> Any:
            raise asyncio.TimeoutError()

        mock_browser = MagicMock()
        mock_browser.close = AsyncMock()
        mock_playwright_ctx = MagicMock()
        mock_playwright_ctx.stop = AsyncMock()

        with patch.object(evaluator, "_launch_browser", return_value=(mock_browser, mock_playwright_ctx)):
            with patch.object(evaluator, "_render_and_capture", side_effect=mock_render):
                result = await evaluator.evaluate(
                    tool_calls=tool_calls,
                    agent_response_text="Table data",
                    user_query="Show data",
                    judge_criteria=[],
                    llm_model="gpt-4o-mini",
                    llm_api_key="test-key",
                )

        assert result.verdict == "fail"  # single error → all fail
        assert len(result.results) == 1
        assert result.results[0].verdict == "error"
        assert "Timeout" in result.results[0].reasoning


# ── Test: aggregate result counts ──────────────────────────────


class TestAggregateResultCounts:
    """Tests for aggregate pass/fail/skip counting."""

    @pytest.mark.asyncio
    async def test_aggregate_result_counts(self) -> None:
        """Given multiple viz results with mixed verdicts,
        When aggregating,
        Then pass/fail/skip counts are correct.
        """
        evaluator = VisualizationEvaluator()
        tool_calls = [
            _make_tool_call("present_data_table", '{"title":"T1","columns":[],"rows":[]}'),
            _make_tool_call("PresentChart", '{"type":"bar","data":{}}'),
            _make_tool_call("present_kpis", '{"kpis":[]}'),
        ]

        call_count = 0

        async def mock_render(tool_name: str, args: str, browser: Any) -> Any:
            return ("dGVzdA==", DOMExtractedData())

        async def mock_judge(**kwargs: Any) -> VisualEvalResult:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return VisualEvalResult(tool_name=kwargs["tool_name"], verdict="pass", reasoning="OK")
            elif call_count == 2:
                return VisualEvalResult(tool_name=kwargs["tool_name"], verdict="fail", reasoning="Bad")
            else:
                return VisualEvalResult(tool_name=kwargs["tool_name"], verdict="pass", reasoning="OK")

        mock_browser = MagicMock()
        mock_browser.close = AsyncMock()
        mock_playwright_ctx = MagicMock()
        mock_playwright_ctx.stop = AsyncMock()

        with patch.object(evaluator, "_launch_browser", return_value=(mock_browser, mock_playwright_ctx)):
            with patch.object(evaluator, "_render_and_capture", side_effect=mock_render):
                with patch.object(evaluator, "_call_multimodal_judge", side_effect=mock_judge):
                    result = await evaluator.evaluate(
                        tool_calls=tool_calls,
                        agent_response_text="Data",
                        user_query="Show me",
                        judge_criteria=[],
                        llm_model="gpt-4o-mini",
                        llm_api_key="test-key",
                    )

        assert result.total_visualizations == 3
        assert result.passed == 2
        assert result.failed == 1
        assert result.skipped == 0
        assert result.verdict == "partial"


# ── Test: _extract_viz_tool_calls on TestExecutor ──────────────


class TestExtractVizToolCalls:
    """Tests for TestExecutor._extract_viz_tool_calls static method."""

    def test_extract_viz_tool_calls_from_log_record(self) -> None:
        """Given a log record with mixed tool calls,
        When extracting viz tool calls,
        Then only visualization tools are returned.
        """
        from app.services.test_executor import TestExecutor

        log_record = {
            "tool_calls": [
                _make_tool_call("present_data_table", '{"title":"T"}'),
                _make_tool_call("search_documents", '{}'),
                _make_tool_call("PresentKPIs", '{"kpis":[]}'),
            ]
        }

        result = TestExecutor._extract_viz_tool_calls(log_record)

        assert len(result) == 2
        names = [tc["function"]["name"] for tc in result]
        assert "present_data_table" in names
        assert "PresentKPIs" in names

    def test_extract_viz_tool_calls_none_log_record(self) -> None:
        """Given a None log record,
        When extracting viz tool calls,
        Then an empty list is returned.
        """
        from app.services.test_executor import TestExecutor

        result = TestExecutor._extract_viz_tool_calls(None)

        assert result == []
