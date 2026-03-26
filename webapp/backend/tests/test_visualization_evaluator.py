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


# ── Test: Deduplication in _filter_viz_tool_calls ──────────────


class TestDeduplication:
    """Tests for deduplication logic in _filter_viz_tool_calls."""

    def test_dedup_same_tool_same_title_keeps_last(self) -> None:
        """Given two present_chart calls with the same title,
        When filtering,
        Then only the last occurrence is kept.
        """
        evaluator = VisualizationEvaluator()
        tool_calls = [
            _make_tool_call("PresentChart", json.dumps({"title": "Revenue", "series": [{"data": [1]}]})),
            _make_tool_call("PresentChart", json.dumps({"title": "Revenue", "series": [{"data": [1, 2, 3]}]})),
        ]

        result = evaluator._filter_viz_tool_calls(tool_calls)

        assert len(result) == 1
        # The kept call should be the second one (last wins)
        args = json.loads(result[0]["function"]["arguments"])
        assert args["series"][0]["data"] == [1, 2, 3]

    def test_dedup_different_tools_preserved(self) -> None:
        """Given present_chart and present_data_table with the same title,
        When filtering,
        Then both are preserved because tool names differ.
        """
        evaluator = VisualizationEvaluator()
        tool_calls = [
            _make_tool_call("PresentChart", json.dumps({"title": "Revenue"})),
            _make_tool_call("present_data_table", json.dumps({"title": "Revenue"})),
        ]

        result = evaluator._filter_viz_tool_calls(tool_calls)

        assert len(result) == 2
        names = [tc["function"]["name"] for tc in result]
        assert "PresentChart" in names
        assert "present_data_table" in names

    def test_dedup_same_tool_different_titles_preserved(self) -> None:
        """Given two present_chart calls with different titles,
        When filtering,
        Then both are preserved because titles differ.
        """
        evaluator = VisualizationEvaluator()
        tool_calls = [
            _make_tool_call("PresentChart", json.dumps({"title": "Revenue"})),
            _make_tool_call("PresentChart", json.dumps({"title": "EPS"})),
        ]

        result = evaluator._filter_viz_tool_calls(tool_calls)

        assert len(result) == 2
        titles = [json.loads(tc["function"]["arguments"])["title"] for tc in result]
        assert "Revenue" in titles
        assert "EPS" in titles

    def test_dedup_with_malformed_arguments(self) -> None:
        """Given a tool call with invalid JSON arguments,
        When filtering,
        Then it doesn't crash and the call is still included.
        """
        evaluator = VisualizationEvaluator()
        tool_calls = [
            _make_tool_call("PresentChart", "not valid json {{{"),
            _make_tool_call("PresentChart", json.dumps({"title": "Revenue"})),
        ]

        result = evaluator._filter_viz_tool_calls(tool_calls)

        # Malformed gets title="" key, the second gets title="Revenue" — different keys, both kept
        assert len(result) == 2


# ── Test: render_standalone_page chart types ──────────────────


class TestRenderStandalonePageChartTypes:
    """Tests for render_standalone_page with various chart types."""

    def test_render_pie_chart(self) -> None:
        """Given a pie chart with series[].data[].name/y format,
        When rendering standalone page,
        Then valid HTML with canvas is returned.
        """
        from src.test_helpers.widget_renderer import render_standalone_page

        args = json.dumps({
            "title": "Market Share",
            "chart": {"type": "pie"},
            "series": [{"name": "Share", "data": [
                {"name": "Company A", "y": 45},
                {"name": "Company B", "y": 30},
                {"name": "Company C", "y": 25},
            ]}],
        })

        html = render_standalone_page("PresentChart", args)

        assert html is not None
        assert "<!DOCTYPE html>" in html
        assert "<canvas" in html
        assert "Market Share" in html

    def test_render_line_chart_with_xaxis(self) -> None:
        """Given a line chart with xAxis.categories,
        When rendering standalone page,
        Then valid HTML with canvas is returned.
        """
        from src.test_helpers.widget_renderer import render_standalone_page

        args = json.dumps({
            "title": "Stock Price",
            "chart": {"type": "line"},
            "xAxis": {"categories": ["Jan", "Feb", "Mar"]},
            "series": [{"name": "Price", "data": [100, 110, 105]}],
        })

        html = render_standalone_page("PresentChart", args)

        assert html is not None
        assert "<!DOCTYPE html>" in html
        assert "<canvas" in html
        assert "Stock Price" in html

    def test_render_dual_axis_chart(self) -> None:
        """Given two series with different yAxis values,
        When rendering standalone page,
        Then valid HTML with canvas is returned.
        """
        from src.test_helpers.widget_renderer import render_standalone_page

        args = json.dumps({
            "title": "Price vs Volume",
            "chart": {"type": "line"},
            "xAxis": {"categories": ["Q1", "Q2", "Q3"]},
            "yAxis": [
                {"title": {"text": "Price ($)"}},
                {"title": {"text": "Volume"}},
            ],
            "series": [
                {"name": "Price", "type": "line", "yAxis": 0, "data": [50, 55, 60]},
                {"name": "Volume", "type": "column", "yAxis": 1, "data": [1000, 1200, 900]},
            ],
        })

        html = render_standalone_page("PresentChart", args)

        assert html is not None
        assert "<!DOCTYPE html>" in html
        assert "<canvas" in html
        assert "Price vs Volume" in html

    def test_render_bar_chart(self) -> None:
        """Given a chart with type 'bar',
        When rendering standalone page,
        Then valid HTML with canvas is returned.
        """
        from src.test_helpers.widget_renderer import render_standalone_page

        args = json.dumps({
            "title": "Top Companies",
            "chart": {"type": "bar"},
            "xAxis": {"categories": ["AAPL", "MSFT", "GOOG"]},
            "series": [{"name": "Revenue", "data": [394, 211, 282]}],
        })

        html = render_standalone_page("PresentChart", args)

        assert html is not None
        assert "<!DOCTYPE html>" in html
        assert "<canvas" in html
        assert "Top Companies" in html

    def test_render_column_chart_no_chart_type(self) -> None:
        """Given series with type 'column' but no chart.type,
        When rendering standalone page,
        Then valid HTML with canvas is returned.
        """
        from src.test_helpers.widget_renderer import render_standalone_page

        args = json.dumps({
            "title": "Quarterly Revenue",
            "xAxis": {"categories": ["Q1", "Q2", "Q3", "Q4"]},
            "series": [{"name": "Revenue", "type": "column", "data": [100, 120, 130, 150]}],
        })

        html = render_standalone_page("PresentChart", args)

        assert html is not None
        assert "<!DOCTYPE html>" in html
        assert "<canvas" in html
        assert "Quarterly Revenue" in html

    def test_render_commentary(self) -> None:
        """Given a present_commentary tool call,
        When rendering standalone page,
        Then valid HTML with text content is returned.
        """
        from src.test_helpers.widget_renderer import render_standalone_page

        args = json.dumps({
            "title": "Market Analysis",
            "commentary": "The market showed strong growth in Q3 2024.",
        })

        html = render_standalone_page("present_commentary", args)

        assert html is not None
        assert "<!DOCTYPE html>" in html
        assert "Market Analysis" in html
        assert "strong growth" in html

    def test_render_calendar(self) -> None:
        """Given a present_calendar tool call,
        When rendering standalone page,
        Then valid HTML with events is returned.
        """
        from src.test_helpers.widget_renderer import render_standalone_page

        args = json.dumps({
            "title": "Earnings Calendar",
            "events": [
                {"title": "AAPL Earnings", "date": "2024-10-31", "description": "Q4 FY2024"},
                {"title": "MSFT Earnings", "date": "2024-10-29"},
            ],
        })

        html = render_standalone_page("present_calendar", args)

        assert html is not None
        assert "<!DOCTYPE html>" in html
        assert "Earnings Calendar" in html
        assert "AAPL Earnings" in html
        assert "2024-10-31" in html

    def test_render_unknown_tool_returns_none(self) -> None:
        """Given an unknown tool name,
        When rendering standalone page,
        Then None is returned.
        """
        from src.test_helpers.widget_renderer import render_standalone_page

        html = render_standalone_page("search_documents", '{"q":"test"}')

        assert html is None


# ── Test: Chart.js inline injection ───────────────────────────


class TestChartJsInline:
    """Tests for Chart.js inline bundling in render_standalone_page."""

    def test_chartjs_inline_present_for_charts(self) -> None:
        """Given a chart tool call,
        When rendering standalone page,
        Then the HTML includes inline Chart.js script.
        """
        from src.test_helpers.widget_renderer import render_standalone_page

        args = json.dumps({
            "type": "bar",
            "title": "Revenue",
            "data": {"labels": ["Q1"], "datasets": [{"data": [100]}]},
        })

        html = render_standalone_page("PresentChart", args)

        assert html is not None
        # Chart.js inline script should be present (the bundled file content)
        assert "<script>" in html
        # The inline Chart.js is loaded from chart.min.js — it contains "Chart" constructor
        assert "Chart" in html

    def test_chartjs_inline_not_present_for_tables(self) -> None:
        """Given a table tool call,
        When rendering standalone page,
        Then the HTML does NOT include inline Chart.js.
        """
        from src.test_helpers.widget_renderer import render_standalone_page, _get_chartjs_inline

        args = json.dumps({
            "title": "Companies",
            "columns": [{"id": "name", "label": "Name"}],
            "rows": [{"id": "1", "name": "Acme"}],
        })

        html = render_standalone_page("present_data_table", args)

        assert html is not None
        # The inline Chart.js content should NOT be in table HTML
        chartjs_content = _get_chartjs_inline()
        assert chartjs_content not in html

    def test_chartjs_cache_works(self) -> None:
        """Given Chart.js has been loaded once,
        When calling _get_chartjs_inline again,
        Then it returns the cached value without re-reading disk.
        """
        from src.test_helpers import widget_renderer
        from src.test_helpers.widget_renderer import _get_chartjs_inline

        # First call to ensure cache is populated
        first_result = _get_chartjs_inline()
        assert first_result is not None
        assert "<script>" in first_result

        # Second call should return the same object (cached)
        second_result = _get_chartjs_inline()
        assert second_result is first_result


# ── Test: Highcharts→Chart.js conversion ──────────────────────


class TestHighchartsConversion:
    """Tests for Highcharts-to-Chart.js conversion in rendered HTML."""

    def test_conversion_triggers_for_series_data(self) -> None:
        """Given chart arguments with Highcharts-style series data,
        When rendering,
        Then the HTML includes _convertHCtoChartJS call.
        """
        from src.test_helpers.widget_renderer import render_chart

        args = json.dumps({
            "title": "Revenue",
            "chart": {"type": "line"},
            "xAxis": {"categories": ["Q1", "Q2"]},
            "series": [{"name": "Rev", "data": [100, 200]}],
        })

        html = render_chart(args)

        assert "_convertHCtoChartJS" in html

    def test_pie_chart_uses_specified_colors(self) -> None:
        """Given pie chart data with explicit color fields,
        When rendering,
        Then the HTML contains those color values.
        """
        from src.test_helpers.widget_renderer import render_chart

        args = json.dumps({
            "title": "Market Share",
            "chart": {"type": "pie"},
            "series": [{"name": "Share", "data": [
                {"name": "A", "y": 60, "color": "#FF0000"},
                {"name": "B", "y": 40, "color": "#00FF00"},
            ]}],
        })

        html = render_chart(args)

        # The raw data JSON is embedded in the script — colors should be there
        assert "#FF0000" in html
        assert "#00FF00" in html

    def test_conversion_handles_no_series(self) -> None:
        """Given chart data without a series array,
        When rendering,
        Then no _convertHCtoChartJS call is made (Chart.js config used directly).
        """
        from src.test_helpers.widget_renderer import render_chart

        args = json.dumps({
            "type": "bar",
            "title": "Simple",
            "data": {"labels": ["A", "B"], "datasets": [{"data": [10, 20]}]},
        })

        html = render_chart(args)

        # The conversion function definition is always present, but
        # the conditional call `if(rawData.series)` should not trigger
        # because there's no series key in the raw data
        assert "if(rawData.series)" in html
        # rawData should NOT contain "series"
        assert '"series"' not in html


# ── Test: Status Downgrade (integration-style) ────────────────


class TestStatusDowngrade:
    """Tests for visual eval status downgrade logic from test_executor."""

    @staticmethod
    def _apply_status_downgrade(result: Dict[str, Any]) -> Dict[str, Any]:
        """Apply the same status downgrade logic as TestExecutor.

        Extracted from test_executor.py lines 800-803 to test in isolation.
        """
        visual_eval = result.get("visual_eval_result")
        if visual_eval and hasattr(visual_eval, 'verdict'):
            if result["status"] == "passed" and visual_eval.verdict in ("fail", "partial", "error"):
                result["status"] = "needs_review"
        return result

    def test_text_pass_visual_pass_stays_passed(self) -> None:
        """Given text judge passed and visual eval passed,
        When applying status downgrade,
        Then result status stays 'passed'.
        """
        visual_eval = AggregateVisualEvalResult(
            verdict="pass", results=[], total_visualizations=1, passed=1
        )
        result = {"status": "passed", "visual_eval_result": visual_eval}

        self._apply_status_downgrade(result)

        assert result["status"] == "passed"

    def test_text_pass_visual_fail_becomes_needs_review(self) -> None:
        """Given text judge passed and visual eval failed,
        When applying status downgrade,
        Then result status becomes 'needs_review'.
        """
        visual_eval = AggregateVisualEvalResult(
            verdict="fail", results=[], total_visualizations=1, failed=1
        )
        result = {"status": "passed", "visual_eval_result": visual_eval}

        self._apply_status_downgrade(result)

        assert result["status"] == "needs_review"

    def test_text_pass_visual_partial_becomes_needs_review(self) -> None:
        """Given text judge passed and visual eval partial,
        When applying status downgrade,
        Then result status becomes 'needs_review'.
        """
        visual_eval = AggregateVisualEvalResult(
            verdict="partial", results=[], total_visualizations=2, passed=1, failed=1
        )
        result = {"status": "passed", "visual_eval_result": visual_eval}

        self._apply_status_downgrade(result)

        assert result["status"] == "needs_review"

    def test_text_fail_visual_pass_stays_failed(self) -> None:
        """Given text judge failed and visual eval passed,
        When applying status downgrade,
        Then result status stays 'failed' (text judge is authoritative).
        """
        visual_eval = AggregateVisualEvalResult(
            verdict="pass", results=[], total_visualizations=1, passed=1
        )
        result = {"status": "failed", "visual_eval_result": visual_eval}

        self._apply_status_downgrade(result)

        assert result["status"] == "failed"

    def test_text_pass_no_visual_eval_stays_passed(self) -> None:
        """Given text judge passed and no visual eval result,
        When applying status downgrade,
        Then result status stays 'passed' (no downgrade).
        """
        result: Dict[str, Any] = {"status": "passed"}

        self._apply_status_downgrade(result)

        assert result["status"] == "passed"


# ── Test: Reasoning Merge (section injection) ─────────────────


class TestReasoningMerge:
    """Tests for visual reasoning injection into judge reasoning."""

    @staticmethod
    def _apply_reasoning_merge(result: Dict[str, Any]) -> Dict[str, Any]:
        """Apply the same reasoning merge logic as TestExecutor.

        Extracted from test_executor.py lines 809-832 to test in isolation.
        """
        visual_eval = result.get("visual_eval_result")
        if visual_eval and hasattr(visual_eval, 'results'):
            viz_results = visual_eval.results if hasattr(visual_eval, 'results') else []
            if viz_results:
                viz_section = "\n\n3. VISUAL RENDERING\n"
                for vr in viz_results:
                    if vr.reasoning:
                        clean_reasoning = vr.reasoning
                        for marker in ["STEP 5", "VERDICT"]:
                            idx = clean_reasoning.upper().find(marker)
                            if idx >= 0:
                                clean_reasoning = clean_reasoning[:idx].rstrip()
                        if clean_reasoning.strip():
                            viz_section += f"{clean_reasoning.strip()}\n"
                    if vr.visual_issues:
                        for issue in vr.visual_issues:
                            viz_section += f"- ✗ {issue}\n"
                existing = result.get("judge_reasoning", "") or ""
                if "3. VERDICT" in existing:
                    existing = existing.replace("3. VERDICT", f"{viz_section}\n4. VERDICT", 1)
                else:
                    existing += viz_section
                result["judge_reasoning"] = existing
        return result

    def test_visual_reasoning_injected_before_verdict(self) -> None:
        """Given reasoning with '3. VERDICT' marker,
        When merging visual reasoning,
        Then visual section is inserted as '3. VISUAL RENDERING' and verdict is renumbered to '4. VERDICT'.
        """
        visual_eval = AggregateVisualEvalResult(
            verdict="pass",
            results=[
                VisualEvalResult(
                    tool_name="PresentChart",
                    verdict="pass",
                    reasoning="✓ Chart renders correctly\n✓ All data visible",
                ),
            ],
            total_visualizations=1,
            passed=1,
        )
        result: Dict[str, Any] = {
            "judge_reasoning": "1. FACTUAL\nAll facts correct.\n\n2. COMPLETENESS\nAll covered.\n\n3. VERDICT\nPass.",
            "visual_eval_result": visual_eval,
        }

        self._apply_reasoning_merge(result)

        reasoning = result["judge_reasoning"]
        assert "3. VISUAL RENDERING" in reasoning
        assert "4. VERDICT" in reasoning
        # Original "3. VERDICT" should be replaced
        assert reasoning.count("3. VERDICT") == 0
        assert "Chart renders correctly" in reasoning

    def test_visual_reasoning_appended_when_no_verdict_marker(self) -> None:
        """Given reasoning without '3. VERDICT' marker,
        When merging visual reasoning,
        Then visual section is appended at the end.
        """
        visual_eval = AggregateVisualEvalResult(
            verdict="pass",
            results=[
                VisualEvalResult(
                    tool_name="PresentChart",
                    verdict="pass",
                    reasoning="✓ Chart renders correctly",
                ),
            ],
            total_visualizations=1,
            passed=1,
        )
        result: Dict[str, Any] = {
            "judge_reasoning": "Some basic reasoning without numbered sections.",
            "visual_eval_result": visual_eval,
        }

        self._apply_reasoning_merge(result)

        reasoning = result["judge_reasoning"]
        assert reasoning.startswith("Some basic reasoning")
        assert "3. VISUAL RENDERING" in reasoning
        assert "Chart renders correctly" in reasoning

    def test_verdict_text_stripped_from_visual_reasoning(self) -> None:
        """Given visual reasoning containing 'STEP 5' or 'VERDICT',
        When merging visual reasoning,
        Then those parts are stripped from the visual section.
        """
        visual_eval = AggregateVisualEvalResult(
            verdict="pass",
            results=[
                VisualEvalResult(
                    tool_name="PresentChart",
                    verdict="pass",
                    reasoning="✓ Chart looks good\n\nSTEP 5 - VERDICT\nOverall pass.",
                ),
            ],
            total_visualizations=1,
            passed=1,
        )
        result: Dict[str, Any] = {
            "judge_reasoning": "Prior reasoning.\n\n3. VERDICT\nPass.",
            "visual_eval_result": visual_eval,
        }

        self._apply_reasoning_merge(result)

        reasoning = result["judge_reasoning"]
        assert "3. VISUAL RENDERING" in reasoning
        assert "Chart looks good" in reasoning
        # The STEP 5 / VERDICT text from visual reasoning should be stripped
        assert "STEP 5" not in reasoning
        assert "Overall pass" not in reasoning

    def test_no_visual_section_for_text_only_scenarios(self) -> None:
        """Given no visual eval result on the result dict,
        When applying reasoning merge,
        Then reasoning is unchanged and no 'VISUAL RENDERING' section added.
        """
        result: Dict[str, Any] = {
            "judge_reasoning": "1. FACTUAL\nOK.\n\n2. COMPLETENESS\nOK.\n\n3. VERDICT\nPass.",
        }

        self._apply_reasoning_merge(result)

        reasoning = result["judge_reasoning"]
        assert "VISUAL RENDERING" not in reasoning
        # Original reasoning preserved exactly
        assert "3. VERDICT" in reasoning
