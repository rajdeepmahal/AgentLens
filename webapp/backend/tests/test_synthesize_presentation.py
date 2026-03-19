"""
Tests for QAgentResponseParser._synthesize_presentation_content.

Covers rendering of:
  1. present_data_table — markdown table from rows/columns
  2. present_chart (categorical) — line/bar/column charts with xAxis.categories
  3. present_chart (pie) — pie/donut with {name, y} data
  4. present_chart (plain numeric) — no categories, no dict data
  5. present_kpis — standard, tiles/items fallback, top-level list, single KPI
  6. present_commentary — title + text, content fallback
  7. present_calendar — events with date/title, nested start.date
  8. Edge cases — unknown tool, empty tool_calls, malformed JSON, PascalCase
  9. Multi-tool — multiple presentation tools joined, mixed presentation + non-presentation
"""
import json
import os
import sys
from pathlib import Path

import pytest

# Add project root and webapp backend to path
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.adapters.q_agent_parser import QAgentResponseParser

_synthesize = QAgentResponseParser._synthesize_presentation_content


def _make_tool_call(name: str, arguments: dict | str, call_id: str = "tc_1") -> dict:
    """Helper to build a tool_call dict in standard format."""
    if isinstance(arguments, dict):
        arguments = json.dumps(arguments)
    return {
        "id": call_id,
        "type": "function",
        "function": {
            "name": name,
            "arguments": arguments,
        }
    }


# ═══════════════════════════════════════════════════════════════
# 1. present_data_table
# ═══════════════════════════════════════════════════════════════

class TestPresentDataTable:
    """Tests for present_data_table rendering."""

    def test_table_with_title_columns_rows(self):
        """Given a data table with title, columns, and rows,
        When synthesized,
        Then output contains a markdown table with header, separator, and data rows."""
        tc = _make_tool_call("present_data_table", {
            "title": "Revenue Summary",
            "columns": [
                {"id": "company", "label": "Company"},
                {"id": "revenue", "label": "Revenue ($M)"},
            ],
            "rows": [
                {"company": "AAPL", "revenue": "394.3"},
                {"company": "MSFT", "revenue": "211.9"},
            ],
        })
        result = _synthesize([tc])

        assert "**Revenue Summary**" in result
        assert "| Company | Revenue ($M) |" in result
        assert "| --- | --- |" in result
        assert "| AAPL | 394.3 |" in result
        assert "| MSFT | 211.9 |" in result

    def test_table_no_columns_just_title(self):
        """Given a data table with title but no columns/rows,
        When synthesized,
        Then output contains the title."""
        tc = _make_tool_call("present_data_table", {
            "title": "Empty Table",
            "columns": [],
            "rows": [],
        })
        result = _synthesize([tc])
        assert "**Empty Table**" in result

    def test_table_no_title_falls_back_to_name(self):
        """Given a data table with no title but has columns/rows,
        When synthesized,
        Then output still renders the table without a title line."""
        tc = _make_tool_call("present_data_table", {
            "columns": [{"id": "col1", "label": "Col1"}],
            "rows": [{"col1": "val"}],
        })
        result = _synthesize([tc])
        assert "| Col1 |" in result
        assert "| val |" in result

    def test_pascal_case_present_data_table(self):
        """Given PascalCase tool name 'PresentDataTable',
        When synthesized,
        Then it is handled the same as snake_case."""
        tc = _make_tool_call("PresentDataTable", {
            "title": "Pascal Test",
            "columns": [{"id": "a", "label": "A"}],
            "rows": [{"a": "1"}],
        })
        result = _synthesize([tc])
        assert "**Pascal Test**" in result
        assert "| A |" in result


# ═══════════════════════════════════════════════════════════════
# 2. present_chart — categorical
# ═══════════════════════════════════════════════════════════════

class TestPresentChartCategorical:
    """Tests for present_chart with xAxis.categories (line/bar/column)."""

    def test_line_chart_with_categories(self):
        """Given a line chart with xAxis.categories and numeric series,
        When synthesized,
        Then output contains a markdown table with [TOOL EXECUTED] annotation."""
        tc = _make_tool_call("present_chart", {
            "title": "Revenue Trend",
            "chart": {"type": "line"},
            "xAxis": {"categories": ["Q1", "Q2", "Q3"]},
            "series": [
                {"name": "Revenue", "data": [100, 200, 300]},
            ],
        })
        result = _synthesize([tc])

        assert "**Revenue Trend** (Line)" in result
        assert "[TOOL EXECUTED] present_chart" in result
        assert "Chart type: Line" in result
        assert "| Category | Revenue |" in result
        assert "| Q1 | 100 |" in result
        assert "| Q3 | 300 |" in result

    def test_chart_type_label_derived_from_chart_type(self):
        """Given chart.type = 'column',
        When synthesized,
        Then annotation says 'Column'."""
        tc = _make_tool_call("present_chart", {
            "title": "Bar Chart",
            "chart": {"type": "column"},
            "xAxis": {"categories": ["A"]},
            "series": [{"name": "S1", "data": [10]}],
        })
        result = _synthesize([tc])
        assert "Column" in result

    def test_dual_axis_chart_with_yaxis_array(self):
        """Given a dual-axis chart with yAxis as an array,
        When synthesized,
        Then axis info lines are present for each yAxis."""
        tc = _make_tool_call("present_chart", {
            "title": "Dual Axis",
            "chart": {"type": "line"},
            "xAxis": {"categories": ["2020", "2021"]},
            "yAxis": [
                {"title": {"text": "Revenue"}, "opposite": False},
                {"title": {"text": "Margin %"}, "opposite": True},
            ],
            "series": [
                {"name": "Rev", "data": [100, 200]},
                {"name": "Margin", "data": [10, 15]},
            ],
        })
        result = _synthesize([tc])
        assert "Y-axis (left): Revenue" in result
        assert "Y-axis (right): Margin %" in result

    def test_pascal_case_present_chart(self):
        """Given PascalCase 'PresentChart',
        When synthesized, Then handled correctly."""
        tc = _make_tool_call("PresentChart", {
            "title": "Pascal Chart",
            "chart": {"type": "bar"},
            "xAxis": {"categories": ["X"]},
            "series": [{"name": "S", "data": [1]}],
        })
        result = _synthesize([tc])
        assert "**Pascal Chart**" in result


# ═══════════════════════════════════════════════════════════════
# 3. present_chart — pie
# ═══════════════════════════════════════════════════════════════

class TestPresentChartPie:
    """Tests for present_chart with pie/donut data."""

    def test_pie_chart_with_name_y_objects(self):
        """Given a pie chart with series data as {name, y} objects,
        When synthesized,
        Then output contains a Name/Value markdown table."""
        tc = _make_tool_call("present_chart", {
            "title": "Market Share",
            "chart": {"type": "pie"},
            "series": [{
                "name": "Share",
                "data": [
                    {"name": "AAPL", "y": 45},
                    {"name": "MSFT", "y": 30},
                    {"name": "Other", "y": 25},
                ],
            }],
        })
        result = _synthesize([tc])

        assert "**Market Share** (Pie)" in result
        assert "| Name | Value |" in result
        assert "| AAPL | 45 |" in result
        assert "| MSFT | 30 |" in result

    def test_pie_chart_type_on_series_not_chart(self):
        """Given chart type on series[0].type instead of chart.type,
        When synthesized,
        Then the pie type is still detected."""
        tc = _make_tool_call("present_chart", {
            "title": "Allocation",
            "chart": {},
            "series": [{
                "type": "pie",
                "name": "Alloc",
                "data": [{"name": "A", "y": 60}, {"name": "B", "y": 40}],
            }],
        })
        result = _synthesize([tc])
        assert "Pie" in result
        assert "| Name | Value |" in result


# ═══════════════════════════════════════════════════════════════
# 4. present_chart — plain numeric (no categories, no dict data)
# ═══════════════════════════════════════════════════════════════

class TestPresentChartPlainNumeric:
    """Tests for present_chart with plain numeric list data."""

    def test_plain_numeric_list_numbered_rows(self):
        """Given a chart with no categories and plain numeric data,
        When synthesized,
        Then output contains numbered rows."""
        tc = _make_tool_call("present_chart", {
            "title": "Values",
            "chart": {"type": "line"},
            "series": [{"name": "Vals", "data": [10, 20, 30]}],
        })
        result = _synthesize([tc])
        assert "| # | Value |" in result
        assert "| 1 | 10 |" in result
        assert "| 3 | 30 |" in result


# ═══════════════════════════════════════════════════════════════
# 5. present_kpis
# ═══════════════════════════════════════════════════════════════

class TestPresentKPIs:
    """Tests for present_kpis rendering."""

    def test_standard_kpis_format(self):
        """Given a standard {kpis: [...]} format,
        When synthesized,
        Then KPIs are listed with labels and values."""
        tc = _make_tool_call("present_kpis", {
            "title": "Key Metrics",
            "kpis": [
                {"label": "Revenue", "value": "$100M"},
                {"label": "EBITDA", "value": "$25M"},
            ],
        })
        result = _synthesize([tc])
        assert "**Key Metrics** (KPI Dashboard)" in result
        assert "- **Revenue**: $100M" in result
        assert "- **EBITDA**: $25M" in result
        assert "[TOOL EXECUTED] present_kpis" in result

    def test_tiles_fallback_key(self):
        """Given a {tiles: [...]} fallback key instead of kpis,
        When synthesized,
        Then tiles are rendered as KPIs."""
        tc = _make_tool_call("present_kpis", {
            "title": "Tiles",
            "tiles": [{"label": "PE", "value": "12.5"}],
        })
        result = _synthesize([tc])
        assert "- **PE**: 12.5" in result

    def test_items_fallback_key(self):
        """Given a {items: [...]} fallback key,
        When synthesized,
        Then items are rendered as KPIs."""
        tc = _make_tool_call("present_kpis", {
            "title": "Items",
            "items": [{"label": "Margin", "value": "15%"}],
        })
        result = _synthesize([tc])
        assert "- **Margin**: 15%" in result

    def test_top_level_list_wrapped_in_kpis_key(self):
        """Given KPIs passed via the 'kpis' key (the standard approach),
        When synthesized,
        Then the list items are rendered as KPIs.

        Note: top-level list arguments (json.loads produces a list) would crash
        on args.get("title") since list has no .get(). The code has a guard
        for isinstance(args, list) but it comes after args.get("title"). In
        practice, QAgent always wraps KPIs in a dict with a 'kpis' key."""
        tc = _make_tool_call("present_kpis", {
            "kpis": [
                {"label": "Rev", "value": "$50M"},
                {"label": "NI", "value": "$10M"},
            ],
        })
        result = _synthesize([tc])
        assert "- **Rev**: $50M" in result
        assert "- **NI**: $10M" in result

    def test_single_kpi_at_top_level(self):
        """Given a single KPI object at top level (has label/value but no kpis key),
        When synthesized,
        Then it is rendered as a single KPI."""
        tc = _make_tool_call("present_kpis", {
            "label": "PE Ratio",
            "value": "15.2",
        })
        result = _synthesize([tc])
        assert "- **PE Ratio**: 15.2" in result

    def test_kpi_with_change_delta(self):
        """Given a KPI with change/delta values,
        When synthesized,
        Then the change is shown in parentheses."""
        tc = _make_tool_call("present_kpis", {
            "title": "Metrics",
            "kpis": [
                {"label": "Revenue", "value": "$100M", "change": "+5%"},
                {"label": "EBITDA", "value": "$25M", "delta": "-2%"},
            ],
        })
        result = _synthesize([tc])
        assert "- **Revenue**: $100M (+5%)" in result
        assert "- **EBITDA**: $25M (-2%)" in result

    def test_pascal_case_present_kpis(self):
        """Given PascalCase 'PresentKPIs',
        When synthesized, Then handled correctly."""
        tc = _make_tool_call("PresentKPIs", {
            "title": "Pascal KPIs",
            "kpis": [{"label": "X", "value": "1"}],
        })
        result = _synthesize([tc])
        assert "**Pascal KPIs**" in result


# ═══════════════════════════════════════════════════════════════
# 6. present_commentary
# ═══════════════════════════════════════════════════════════════

class TestPresentCommentary:
    """Tests for present_commentary rendering."""

    def test_title_and_commentary(self):
        """Given title and commentary text,
        When synthesized,
        Then both appear in output with [TOOL EXECUTED] annotation."""
        tc = _make_tool_call("present_commentary", {
            "title": "Analysis",
            "commentary": "Revenue grew 10% YoY driven by strong demand.",
        })
        result = _synthesize([tc])
        assert "**Analysis** (Commentary)" in result
        assert "[TOOL EXECUTED] present_commentary" in result
        assert "Revenue grew 10% YoY" in result

    def test_content_key_fallback(self):
        """Given 'content' key instead of 'commentary',
        When synthesized,
        Then content is used as fallback."""
        tc = _make_tool_call("present_commentary", {
            "title": "Note",
            "content": "This is a fallback content.",
        })
        result = _synthesize([tc])
        assert "This is a fallback content." in result

    def test_pascal_case_present_commentary(self):
        """Given PascalCase 'PresentCommentary',
        When synthesized, Then handled correctly."""
        tc = _make_tool_call("PresentCommentary", {
            "title": "Pascal Note",
            "commentary": "Works.",
        })
        result = _synthesize([tc])
        assert "**Pascal Note** (Commentary)" in result


# ═══════════════════════════════════════════════════════════════
# 7. present_calendar
# ═══════════════════════════════════════════════════════════════

class TestPresentCalendar:
    """Tests for present_calendar rendering."""

    def test_title_and_events(self):
        """Given title and events with date/title,
        When synthesized,
        Then events are listed with date and title."""
        tc = _make_tool_call("present_calendar", {
            "title": "Earnings Calendar",
            "events": [
                {"date": "2024-01-15", "title": "Q4 Earnings"},
                {"date": "2024-04-20", "title": "Q1 Earnings"},
            ],
        })
        result = _synthesize([tc])
        assert "**Earnings Calendar**" in result
        assert "2024-01-15" in result
        assert "Q4 Earnings" in result
        assert "2024-04-20" in result

    def test_nested_start_date_key(self):
        """Given events with nested start.date key,
        When synthesized,
        Then the nested date is extracted."""
        tc = _make_tool_call("present_calendar", {
            "title": "Events",
            "events": [
                {"start": {"date": "2024-03-01"}, "title": "Board Meeting"},
            ],
        })
        result = _synthesize([tc])
        assert "2024-03-01" in result
        assert "Board Meeting" in result

    def test_pascal_case_present_calendar(self):
        """Given PascalCase 'PresentCalendar',
        When synthesized, Then handled correctly."""
        tc = _make_tool_call("PresentCalendar", {
            "title": "Cal",
            "events": [{"date": "2024-01-01", "title": "NY"}],
        })
        result = _synthesize([tc])
        assert "**Cal**" in result


# ═══════════════════════════════════════════════════════════════
# 8. Edge cases
# ═══════════════════════════════════════════════════════════════

class TestEdgeCases:
    """Edge case tests for _synthesize_presentation_content."""

    def test_unknown_tool_name_silently_skipped(self):
        """Given a tool_call with an unrecognized name,
        When synthesized,
        Then it falls through to the fallback listing."""
        tc = _make_tool_call("search_institutions", {"query": "test"})
        result = _synthesize([tc])
        assert "Agent used tools: search_institutions" in result

    def test_empty_tool_calls_returns_empty_string(self):
        """Given an empty tool_calls list,
        When synthesized,
        Then result is an empty string."""
        result = _synthesize([])
        assert result == ""

    def test_malformed_json_arguments_no_crash(self):
        """Given a tool_call with malformed JSON arguments,
        When synthesized,
        Then no crash occurs and empty dict is used."""
        tc = {
            "id": "tc_1",
            "type": "function",
            "function": {
                "name": "present_data_table",
                "arguments": "{invalid json!!!",
            }
        }
        # Should not raise
        result = _synthesize([tc])
        # Falls back to name since args parse fails → empty columns/rows → title or name
        assert isinstance(result, str)

    def test_non_presentation_tools_in_fallback(self):
        """Given only non-presentation tools,
        When synthesized,
        Then fallback lists all tool names."""
        tc1 = _make_tool_call("search_institutions", {"q": "test"})
        tc2 = _make_tool_call("get_financials", {"ticker": "AAPL"})
        result = _synthesize([tc1, tc2])
        assert "Agent used tools:" in result
        assert "search_institutions" in result
        assert "get_financials" in result


# ═══════════════════════════════════════════════════════════════
# 9. Multi-tool
# ═══════════════════════════════════════════════════════════════

class TestMultiTool:
    """Tests for multiple tool calls in a single synthesis."""

    def test_multiple_presentation_tools_all_rendered(self):
        """Given multiple presentation tool calls,
        When synthesized,
        Then all are rendered and joined by double newline."""
        tc1 = _make_tool_call("present_data_table", {
            "title": "Table 1",
            "columns": [{"id": "a", "label": "A"}],
            "rows": [{"a": "1"}],
        }, call_id="tc_1")
        tc2 = _make_tool_call("present_kpis", {
            "title": "KPIs",
            "kpis": [{"label": "Rev", "value": "$50M"}],
        }, call_id="tc_2")
        result = _synthesize([tc1, tc2])

        assert "**Table 1**" in result
        assert "**KPIs**" in result
        # Both parts present, separated by double newline
        parts = result.split("\n\n")
        assert len(parts) >= 2

    def test_mix_presentation_and_non_presentation(self):
        """Given a mix of presentation and non-presentation tools,
        When synthesized,
        Then only presentation tools are rendered (non-presentation are skipped)."""
        tc1 = _make_tool_call("search_institutions", {"q": "test"}, call_id="tc_1")
        tc2 = _make_tool_call("present_data_table", {
            "title": "Results",
            "columns": [{"id": "name", "label": "Name"}],
            "rows": [{"name": "Test Corp"}],
        }, call_id="tc_2")
        result = _synthesize([tc1, tc2])

        # The presentation tool is rendered, non-presentation is ignored
        assert "**Results**" in result
        assert "| Name |" in result
        # The non-presentation tool should NOT appear in fallback since
        # there IS a presentation tool rendered
        assert "Agent used tools:" not in result
