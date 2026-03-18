"""
Tests for the widget_renderer module.

Covers detect_widget_tool, render_data_table, render_chart, render_kpis,
and the render_widget dispatcher.
"""

import json
import pytest

from src.test_helpers.widget_renderer import (
    detect_widget_tool,
    render_chart,
    render_data_table,
    render_kpis,
    render_widget,
)


# ---------------------------------------------------------------------------
# detect_widget_tool
# ---------------------------------------------------------------------------

class TestDetectWidgetTool:
    """Tests for detect_widget_tool mapping."""

    def test_present_data_table_snake_case(self) -> None:
        """Given 'present_data_table', should return 'data_table'."""
        assert detect_widget_tool("present_data_table") == "data_table"

    def test_present_data_table_pascal_case(self) -> None:
        """Given 'PresentDataTable', should return 'data_table'."""
        assert detect_widget_tool("PresentDataTable") == "data_table"

    def test_present_chart_pascal_case(self) -> None:
        """Given 'PresentChart', should return 'chart'."""
        assert detect_widget_tool("PresentChart") == "chart"

    def test_present_chart_snake_case(self) -> None:
        """Given 'present_chart', should return 'chart'."""
        assert detect_widget_tool("present_chart") == "chart"

    def test_present_kpis_pascal_case(self) -> None:
        """Given 'PresentKPIs', should return 'kpis'."""
        assert detect_widget_tool("PresentKPIs") == "kpis"

    def test_present_kpis_snake_case(self) -> None:
        """Given 'present_kpis', should return 'kpis'."""
        assert detect_widget_tool("present_kpis") == "kpis"

    def test_present_kpi_singular(self) -> None:
        """Given 'PresentKPI', should return 'kpis'."""
        assert detect_widget_tool("PresentKPI") == "kpis"

    def test_unknown_tool_returns_none(self) -> None:
        """Given an unknown tool name, should return None."""
        assert detect_widget_tool("get_stock_price") is None
        assert detect_widget_tool("") is None
        assert detect_widget_tool("PresentSomethingElse") is None


# ---------------------------------------------------------------------------
# render_data_table
# ---------------------------------------------------------------------------

class TestRenderDataTable:
    """Tests for render_data_table."""

    VALID_TABLE = json.dumps({
        "title": "Top 10 Shareholders",
        "columns": [
            {"id": "rank", "label": "Rank", "align": "right"},
            {"id": "name", "label": "Name", "align": "left"},
            {"id": "currentPos", "label": "Current Pos", "align": "right"},
        ],
        "rows": [
            {"id": "1", "rank": "1", "name": "The Vanguard Group, Inc.", "currentPos": "144,053,147"},
            {"id": "2", "rank": "2", "name": "BlackRock Fund Advisors", "currentPos": "90,968,945"},
        ],
    })

    def test_valid_table_renders_html(self) -> None:
        """Given valid table JSON, should produce HTML with title, thead, and tbody."""
        html = render_data_table(self.VALID_TABLE)
        assert "<h3" in html
        assert "Top 10 Shareholders" in html
        assert "<thead>" in html
        assert "<tbody>" in html
        assert "The Vanguard Group, Inc." in html
        assert "BlackRock Fund Advisors" in html
        assert "144,053,147" in html

    def test_column_alignment(self) -> None:
        """Given columns with align attributes, should set text-align styles."""
        html = render_data_table(self.VALID_TABLE)
        assert 'text-align:right' in html
        assert 'text-align:left' in html

    def test_empty_rows(self) -> None:
        """Given columns but no rows, should render an empty tbody."""
        data = json.dumps({
            "title": "Empty Table",
            "columns": [{"id": "a", "label": "A"}],
            "rows": [],
        })
        html = render_data_table(data)
        assert "Empty Table" in html
        assert "<thead>" in html
        assert "<tbody>" in html

    def test_no_columns(self) -> None:
        """Given no columns, should show a placeholder message."""
        data = json.dumps({"title": "No Cols", "columns": [], "rows": []})
        html = render_data_table(data)
        assert "No columns defined" in html

    def test_malformed_json(self) -> None:
        """Given invalid JSON, should return an error placeholder."""
        html = render_data_table("{not valid json}")
        assert "Invalid JSON" in html

    def test_non_object_json(self) -> None:
        """Given a JSON array instead of object, should return an error."""
        html = render_data_table("[]")
        assert "Expected a JSON object" in html

    def test_html_escaping_in_values(self) -> None:
        """Given cell values with HTML chars, they should be escaped."""
        data = json.dumps({
            "title": "<script>alert(1)</script>",
            "columns": [{"id": "a", "label": "A"}],
            "rows": [{"id": "1", "a": "<b>bold</b>"}],
        })
        html = render_data_table(data)
        assert "&lt;script&gt;" in html
        assert "&lt;b&gt;bold&lt;/b&gt;" in html


# ---------------------------------------------------------------------------
# render_chart
# ---------------------------------------------------------------------------

class TestRenderChart:
    """Tests for render_chart."""

    VALID_CHART = json.dumps({
        "title": "Revenue Trend",
        "type": "bar",
        "data": {
            "labels": ["Q1", "Q2", "Q3"],
            "datasets": [{"label": "Revenue", "data": [100, 200, 150]}],
        },
    })

    def test_valid_chart_renders_canvas(self) -> None:
        """Given valid chart config, should produce HTML with a canvas element."""
        html = render_chart(self.VALID_CHART)
        assert "<canvas" in html
        assert "Revenue Trend" in html
        assert "chart.js" in html

    def test_chart_with_nested_config(self) -> None:
        """Given chart config in a 'config' key, should still render."""
        data = json.dumps({
            "title": "Nested Config",
            "config": {"type": "line", "data": {"labels": [], "datasets": []}},
        })
        html = render_chart(data)
        assert "<canvas" in html
        assert "Nested Config" in html

    def test_malformed_json(self) -> None:
        """Given invalid JSON, should return an error."""
        html = render_chart("not json")
        assert "Invalid JSON" in html

    def test_non_object_json(self) -> None:
        """Given non-object JSON, should return an error."""
        html = render_chart('"just a string"')
        assert "Expected a JSON object" in html

    def test_chart_loads_cdn_script(self) -> None:
        """The rendered HTML should include Chart.js CDN reference."""
        html = render_chart(self.VALID_CHART)
        assert "cdn.jsdelivr.net/npm/chart.js" in html


# ---------------------------------------------------------------------------
# render_kpis
# ---------------------------------------------------------------------------

class TestRenderKpis:
    """Tests for render_kpis."""

    VALID_KPIS = json.dumps({
        "title": "Financial Summary",
        "kpis": [
            {"label": "Revenue", "value": "$1.2B", "change": "+5%"},
            {"label": "Net Income", "value": "$300M", "change": "-2%"},
            {"label": "EPS", "value": "$3.45"},
        ],
    })

    def test_valid_kpis_renders_cards(self) -> None:
        """Given valid KPI data, should render labeled value cards."""
        html = render_kpis(self.VALID_KPIS)
        assert "Financial Summary" in html
        assert "Revenue" in html
        assert "$1.2B" in html
        assert "+5%" in html
        assert "Net Income" in html
        assert "$3.45" in html

    def test_positive_change_color(self) -> None:
        """Positive changes should use green color."""
        html = render_kpis(self.VALID_KPIS)
        assert "#386A20" in html  # MD3 success green

    def test_negative_change_color(self) -> None:
        """Negative changes should use red color."""
        html = render_kpis(self.VALID_KPIS)
        assert "#B3261E" in html  # MD3 error red

    def test_top_level_list(self) -> None:
        """Given a bare list of KPI objects, should still render."""
        data = json.dumps([
            {"label": "Users", "value": "1,234"},
            {"label": "Revenue", "value": "$5M"},
        ])
        html = render_kpis(data)
        assert "Users" in html
        assert "1,234" in html

    def test_empty_kpis(self) -> None:
        """Given an empty kpis array, should show a placeholder."""
        data = json.dumps({"title": "Empty", "kpis": []})
        html = render_kpis(data)
        assert "No KPIs defined" in html

    def test_malformed_json(self) -> None:
        """Given invalid JSON, should return an error."""
        html = render_kpis("{bad}")
        assert "Invalid JSON" in html

    def test_single_kpi_object(self) -> None:
        """Given a dict with label/value at top level and no kpis key, treat as single KPI."""
        data = json.dumps({"label": "Market Cap", "value": "$2T"})
        html = render_kpis(data)
        assert "Market Cap" in html
        assert "$2T" in html

    def test_alternative_keys(self) -> None:
        """Given KPIs using 'name' and 'delta' keys, should still render."""
        data = json.dumps({
            "kpis": [{"name": "Metric A", "value": "42", "delta": "+10%"}],
        })
        html = render_kpis(data)
        assert "Metric A" in html
        assert "+10%" in html


# ---------------------------------------------------------------------------
# render_widget (dispatcher)
# ---------------------------------------------------------------------------

class TestRenderWidget:
    """Tests for the render_widget dispatcher."""

    def test_routes_to_data_table(self) -> None:
        """Given 'present_data_table', should call render_data_table."""
        data = json.dumps({
            "title": "Test Table",
            "columns": [{"id": "a", "label": "A"}],
            "rows": [{"id": "1", "a": "val"}],
        })
        result = render_widget("present_data_table", data)
        assert result is not None
        assert "Test Table" in result
        assert "<table" in result

    def test_routes_to_chart(self) -> None:
        """Given 'PresentChart', should call render_chart."""
        data = json.dumps({
            "type": "pie",
            "data": {"labels": ["A"], "datasets": [{"data": [1]}]},
        })
        result = render_widget("PresentChart", data)
        assert result is not None
        assert "<canvas" in result

    def test_routes_to_kpis(self) -> None:
        """Given 'PresentKPIs', should call render_kpis."""
        data = json.dumps({"kpis": [{"label": "X", "value": "1"}]})
        result = render_widget("PresentKPIs", data)
        assert result is not None
        assert "X" in result

    def test_unknown_tool_returns_none(self) -> None:
        """Given an unrecognised tool name, should return None."""
        result = render_widget("get_weather", "{}")
        assert result is None

    def test_empty_tool_name_returns_none(self) -> None:
        """Given an empty tool name, should return None."""
        result = render_widget("", "{}")
        assert result is None
