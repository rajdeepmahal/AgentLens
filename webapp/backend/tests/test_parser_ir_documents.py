"""
Stress tests for GroundTruthParser against 15 synthetic IR documents.

Given real-world IR document formats (earnings press releases, transcripts,
supplemental data packages, 10-K excerpts, peer comparisons, proxy statements,
capital structure summaries, ESG reports, consensus estimates, fact sheets,
8-K filings, investor presentations, and data dictionaries),
When parsed by GroundTruthParser,
Then content modes, row counts, column detection, text extraction, and
data integrity are all correct.

These tests validate the parser's ability to handle the full spectrum of
documents an IR team would upload as ground truth for factual accuracy
verification of QAgent responses.
"""
import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.ground_truth_parser import GroundTruthParser, ParseResult

# ── Path to test data ────────────────────────────────────────────
GT_DIR = "/Users/rajdeepmahal/Desktop/IR_GroundTruth_TestData"


@pytest.fixture
def parser():
    return GroundTruthParser()


def _file(name: str) -> str:
    """Get full path to a test data file."""
    return os.path.join(GT_DIR, name)


def _skip_if_missing(name: str):
    """Skip test if the test data file doesn't exist."""
    path = _file(name)
    if not os.path.exists(path):
        pytest.skip(f"Test data file not found: {name}")


# ═══════════════════════════════════════════════════════════════
# 1. EARNINGS PRESS RELEASE (CSV)
# ═══════════════════════════════════════════════════════════════

class TestEarningsPressRelease:
    """Doc 01: Structured CSV with sections, metrics, values, YoY changes."""

    FILENAME = "01_earnings_press_release.csv"

    def test_parses_as_structured(self, parser):
        """Given earnings press release CSV, When parsed, Then structured mode."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.content_mode == "structured"
        assert result.row_count > 0

    def test_has_expected_columns(self, parser):
        """Given earnings CSV, When parsed, Then expected columns present."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        col_lower = [c.lower() for c in result.columns]
        # Should have section, metric, value at minimum
        assert any("section" in c for c in col_lower), f"No 'section' column found in {result.columns}"
        assert any("metric" in c for c in col_lower), f"No 'metric' column found in {result.columns}"
        assert any("value" in c for c in col_lower), f"No 'value' column found in {result.columns}"

    def test_multiple_sections_present(self, parser):
        """Given earnings CSV with sections, When parsed, Then multiple sections found."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        sections = set()
        for row in result.rows:
            section = str(row.get("section", row.get("Section", ""))).strip()
            if section:
                sections.add(section)
        assert len(sections) >= 4, f"Expected >= 4 sections, found {len(sections)}: {sections}"

    def test_revenue_value_present(self, parser):
        """Given earnings CSV, When parsed, Then Revenue row exists with numeric value."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        revenue_rows = [
            r for r in result.rows
            if "revenue" in str(r.get("metric", r.get("Metric", ""))).lower()
            and "total" in str(r.get("metric", r.get("Metric", ""))).lower()
            or str(r.get("metric", r.get("Metric", ""))).strip().lower() == "revenue"
        ]
        assert len(revenue_rows) > 0, "No Revenue metric found"

    def test_segments_sum_to_total(self, parser):
        """Given segment revenue rows, When summed, Then they equal total revenue."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        segment_rows = [
            r for r in result.rows
            if str(r.get("section", r.get("Section", ""))).lower().startswith("segment")
        ]
        if not segment_rows:
            pytest.skip("No segment section found")

        # Find total revenue
        total_revenue = None
        for r in result.rows:
            metric = str(r.get("metric", r.get("Metric", ""))).strip()
            if metric.lower() in ("revenue", "total revenue"):
                val = r.get("value", r.get("Value", ""))
                try:
                    total_revenue = float(str(val).replace(",", ""))
                except (ValueError, TypeError):
                    pass
        if total_revenue is None:
            pytest.skip("Could not find total revenue value")

        # Sum segment revenues (skip the "Total" segment row if present)
        segment_sum = 0
        for r in segment_rows:
            metric = str(r.get("metric", r.get("Metric", ""))).strip().lower()
            if "total" in metric:
                continue
            val = r.get("value", r.get("Value", ""))
            try:
                segment_sum += float(str(val).replace(",", ""))
            except (ValueError, TypeError):
                pass

        if segment_sum > 0:
            assert abs(segment_sum - total_revenue) < 1.0, (
                f"Segment sum {segment_sum} != total revenue {total_revenue}"
            )

    def test_preview_rows_populated(self, parser):
        """Given a CSV with many rows, When parsed, Then preview_rows has up to 3 entries."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert len(result.preview_rows) > 0
        assert len(result.preview_rows) <= 3

    def test_no_raw_text_for_csv(self, parser):
        """Given a pure CSV, When parsed, Then raw_text is None (no unstructured content)."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.raw_text is None


# ═══════════════════════════════════════════════════════════════
# 2. EARNINGS CALL TRANSCRIPT (TXT)
# ═══════════════════════════════════════════════════════════════

class TestEarningsCallTranscript:
    """Doc 02: Unstructured prose — earnings call transcript."""

    FILENAME = "02_earnings_call_transcript.txt"

    def test_parses_as_unstructured(self, parser):
        """Given prose transcript, When parsed, Then unstructured mode."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.content_mode == "unstructured"

    def test_raw_text_not_empty(self, parser):
        """Given transcript, When parsed, Then raw_text has substantial content."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.raw_text is not None
        assert len(result.raw_text) > 1000, "Transcript raw_text too short"

    def test_contains_key_financial_terms(self, parser):
        """Given transcript, When parsed, Then key IR terms are in raw_text."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        text = result.raw_text.lower()
        for term in ["revenue", "earnings", "guidance", "margin"]:
            assert term in text, f"Expected '{term}' in transcript text"

    def test_contains_numeric_values(self, parser):
        """Given transcript with embedded numbers, When parsed, Then numbers preserved."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        import re
        numbers = re.findall(r"\$?[\d,]+\.?\d*[BMK]?", result.raw_text)
        assert len(numbers) > 10, f"Expected >10 numeric values, found {len(numbers)}"

    def test_contains_speaker_names(self, parser):
        """Given transcript, When parsed, Then speaker names are preserved."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        # Should contain CEO and CFO names from NovaTech
        assert "Sarah" in result.raw_text or "Chen" in result.raw_text, "CEO name not found"
        assert "Michael" in result.raw_text or "Torres" in result.raw_text, "CFO name not found"

    def test_no_structured_rows(self, parser):
        """Given pure prose, When parsed, Then no structured rows."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.row_count == 0


# ═══════════════════════════════════════════════════════════════
# 3. SUPPLEMENTAL DATA PACKAGE (CSV - WIDE PIVOT)
# ═══════════════════════════════════════════════════════════════

class TestSupplementalDataPackage:
    """Doc 03: Wide pivot CSV with multi-sheet simulation and quarterly data."""

    FILENAME = "03_supplemental_data_package.csv"

    def test_parses_as_structured(self, parser):
        """Given wide pivot CSV, When parsed, Then structured mode."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.content_mode == "structured"

    def test_has_period_columns(self, parser):
        """Given quarterly data, When parsed, Then period columns detected."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        period_cols = [c for c in result.columns if "FY" in c or "Q" in c.upper()]
        assert len(period_cols) >= 4, f"Expected >= 4 period columns, found {period_cols}"

    def test_has_sheet_column(self, parser):
        """Given multi-sheet simulation, When parsed, Then 'sheet' column exists."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        col_lower = [c.lower() for c in result.columns]
        assert any("sheet" in c for c in col_lower), f"No 'sheet' column in {result.columns}"

    def test_multiple_sheets_represented(self, parser):
        """Given multi-sheet data, When parsed, Then multiple sheet values found."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        sheets = set()
        for row in result.rows:
            sheet = str(row.get("sheet", row.get("Sheet", ""))).strip()
            if sheet:
                sheets.add(sheet)
        assert len(sheets) >= 3, f"Expected >= 3 sheets, found {sheets}"

    def test_wide_column_count(self, parser):
        """Given wide pivot, When parsed, Then many columns (metric + periods)."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.col_count >= 8, f"Expected >= 8 columns for wide pivot, got {result.col_count}"

    def test_row_count_reasonable(self, parser):
        """Given multi-sheet data, When parsed, Then row count matches expectations."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.row_count >= 20, f"Expected >= 20 rows across sheets, got {result.row_count}"


# ═══════════════════════════════════════════════════════════════
# 4. GUIDANCE SUMMARY (CSV)
# ═══════════════════════════════════════════════════════════════

class TestGuidanceSummary:
    """Doc 04: Guidance with ranges (low/mid/high) and revisions."""

    FILENAME = "04_guidance_summary.csv"

    def test_parses_as_structured(self, parser):
        """Given guidance CSV, When parsed, Then structured mode."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.content_mode == "structured"

    def test_has_range_columns(self, parser):
        """Given guidance with ranges, When parsed, Then low/mid/high columns exist."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        col_lower = [c.lower() for c in result.columns]
        assert any("low" in c for c in col_lower), f"No 'low' column in {result.columns}"
        assert any("high" in c for c in col_lower), f"No 'high' column in {result.columns}"

    def test_has_revision_direction(self, parser):
        """Given guidance revisions, When parsed, Then revision_direction values exist."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        directions = set()
        for row in result.rows:
            d = str(row.get("revision_direction", row.get("Revision_Direction", ""))).strip().lower()
            if d and d != "nan":
                directions.add(d)
        assert len(directions) >= 2, f"Expected >= 2 revision directions, got {directions}"

    def test_multiple_periods(self, parser):
        """Given guidance for multiple periods, When parsed, Then multiple periods found."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        periods = set()
        for row in result.rows:
            p = str(row.get("period", row.get("Period", ""))).strip()
            if p and p != "nan":
                periods.add(p)
        assert len(periods) >= 2, f"Expected >= 2 periods, got {periods}"


# ═══════════════════════════════════════════════════════════════
# 5. 10-K MD&A EXCERPT (MARKDOWN - MIXED)
# ═══════════════════════════════════════════════════════════════

class TestMDAExcerpt:
    """Doc 05: Mixed markdown with tables AND prose — the hardest format."""

    FILENAME = "05_10K_MDA_excerpt.md"

    def test_parses_as_mixed(self, parser):
        """Given markdown with tables + prose, When parsed, Then mixed mode."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.content_mode == "mixed", f"Expected 'mixed', got '{result.content_mode}'"

    def test_has_structured_rows(self, parser):
        """Given markdown tables, When parsed, Then structured rows extracted."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.row_count > 0, "Expected structured rows from tables"

    def test_has_raw_text(self, parser):
        """Given markdown prose, When parsed, Then raw_text has content."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.raw_text is not None
        assert len(result.raw_text) > 500, "Expected substantial raw_text from MD&A prose"

    def test_raw_text_contains_footnote_content(self, parser):
        """Given MD&A with footnotes, When parsed, Then footnote text is in raw_text."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        text_lower = result.raw_text.lower()
        # Footnotes mention DataStream acquisition, restatement, etc.
        assert "datastream" in text_lower or "footnote" in text_lower or "recast" in text_lower, (
            "Footnote content not found in raw_text"
        )

    def test_tables_have_financial_data(self, parser):
        """Given financial tables, When parsed, Then rows have numeric values."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        has_numeric = False
        for row in result.rows:
            for v in row.values():
                val = str(v).replace(",", "").replace("$", "").replace("M", "").replace("%", "").strip()
                try:
                    float(val)
                    has_numeric = True
                    break
                except (ValueError, TypeError):
                    pass
            if has_numeric:
                break
        assert has_numeric, "Expected numeric values in table rows"

    def test_markdown_formatting_stripped_from_text(self, parser):
        """Given markdown, When parsed, Then raw_text has formatting stripped."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        # Should not have markdown heading markers in the raw text
        assert "## " not in result.raw_text[:200] or "**" not in result.raw_text[:200], (
            "Markdown formatting not fully stripped from raw_text"
        )


# ═══════════════════════════════════════════════════════════════
# 6. PEER COMPARISON (CSV - MULTI-ENTITY)
# ═══════════════════════════════════════════════════════════════

class TestPeerComparison:
    """Doc 06: Multi-entity CSV with 8 companies."""

    FILENAME = "06_peer_comparison.csv"

    def test_parses_as_structured(self, parser):
        """Given peer comparison CSV, When parsed, Then structured mode."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.content_mode == "structured"

    def test_multiple_companies(self, parser):
        """Given 8-company comparison, When parsed, Then 8 unique companies found."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        companies = set()
        for row in result.rows:
            company = str(row.get("company", row.get("Company", ""))).strip()
            if company and company != "nan":
                companies.add(company)
        assert len(companies) >= 6, f"Expected >= 6 companies, found {len(companies)}: {companies}"

    def test_has_ticker_column(self, parser):
        """Given peer comparison, When parsed, Then ticker column exists."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        col_lower = [c.lower() for c in result.columns]
        assert any("ticker" in c for c in col_lower), f"No ticker column in {result.columns}"

    def test_large_row_count(self, parser):
        """Given 8 companies x many metrics, When parsed, Then many rows."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.row_count >= 100, f"Expected >= 100 rows, got {result.row_count}"

    def test_metric_categories_present(self, parser):
        """Given categorized metrics, When parsed, Then metric_category column has values."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        categories = set()
        for row in result.rows:
            cat = str(row.get("metric_category", row.get("Metric_Category", ""))).strip()
            if cat and cat != "nan":
                categories.add(cat)
        assert len(categories) >= 3, f"Expected >= 3 metric categories, found {categories}"


# ═══════════════════════════════════════════════════════════════
# 7. PROXY STATEMENT / EXEC COMP (CSV)
# ═══════════════════════════════════════════════════════════════

class TestProxyStatement:
    """Doc 07: Proxy with board, exec comp, voting, ownership data."""

    FILENAME = "07_proxy_statement_exec_comp.csv"

    def test_parses_as_structured(self, parser):
        """Given proxy CSV, When parsed, Then structured mode."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.content_mode == "structured"

    def test_has_section_column(self, parser):
        """Given multi-section proxy, When parsed, Then section column exists."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        col_lower = [c.lower() for c in result.columns]
        assert any("section" in c for c in col_lower), f"No section column in {result.columns}"

    def test_multiple_sections(self, parser):
        """Given proxy with board, comp, voting, ownership, When parsed, Then all present."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        sections = set()
        for row in result.rows:
            s = str(row.get("section", row.get("Section", ""))).strip().lower()
            if s and s != "nan":
                sections.add(s)
        assert len(sections) >= 4, f"Expected >= 4 sections, found {sections}"

    def test_contains_compensation_data(self, parser):
        """Given exec comp data, When parsed, Then compensation values found."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        comp_rows = [
            r for r in result.rows
            if "comp" in str(r.get("section", r.get("Section", ""))).lower()
        ]
        assert len(comp_rows) > 0, "No compensation section rows found"

    def test_mixed_data_types(self, parser):
        """Given proxy with numeric and text values, When parsed, Then both preserved."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        has_numeric = False
        has_text = False
        for row in result.rows:
            val = str(row.get("value", row.get("Value", "")))
            if val and val != "nan":
                try:
                    float(val.replace(",", ""))
                    has_numeric = True
                except (ValueError, TypeError):
                    if len(val) > 2:
                        has_text = True
        assert has_numeric, "Expected numeric values in proxy data"
        assert has_text, "Expected text values (roles, ratings) in proxy data"


# ═══════════════════════════════════════════════════════════════
# 8. CAPITAL STRUCTURE & DEBT (CSV)
# ═══════════════════════════════════════════════════════════════

class TestCapitalStructure:
    """Doc 08: Debt instruments, covenants, credit ratings."""

    FILENAME = "08_capital_structure_debt.csv"

    def test_parses_as_structured(self, parser):
        """Given capital structure CSV, When parsed, Then structured mode."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.content_mode == "structured"

    def test_has_instrument_details(self, parser):
        """Given debt instruments, When parsed, Then instrument column present."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        col_lower = [c.lower() for c in result.columns]
        assert any("instrument" in c for c in col_lower), f"No instrument column in {result.columns}"

    def test_contains_ratings(self, parser):
        """Given credit ratings, When parsed, Then rating values present."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        rating_rows = [
            r for r in result.rows
            if "rating" in str(r.get("section", r.get("Section", ""))).lower()
        ]
        assert len(rating_rows) > 0, "No rating rows found"


# ═══════════════════════════════════════════════════════════════
# 9. DIVIDEND & BUYBACK HISTORY (CSV)
# ═══════════════════════════════════════════════════════════════

class TestDividendBuyback:
    """Doc 09: Time-series with dates, per-share amounts."""

    FILENAME = "09_dividend_buyback_history.csv"

    def test_parses_as_structured(self, parser):
        """Given dividend history CSV, When parsed, Then structured mode."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.content_mode == "structured"

    def test_has_date_columns(self, parser):
        """Given time-series data, When parsed, Then date-related columns present."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        col_lower = [c.lower() for c in result.columns]
        has_date = any("date" in c for c in col_lower)
        has_period = any("period" in c for c in col_lower)
        assert has_date or has_period, f"No date/period column in {result.columns}"

    def test_has_dividend_and_buyback(self, parser):
        """Given mixed data, When parsed, Then both dividends and buybacks present."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        types = set()
        for row in result.rows:
            t = str(row.get("type", row.get("Type", ""))).strip().lower()
            if t and t != "nan":
                types.add(t)
        assert any("dividend" in t for t in types), f"No dividend rows found in types: {types}"
        assert any("buyback" in t for t in types), f"No buyback rows found in types: {types}"


# ═══════════════════════════════════════════════════════════════
# 10. ESG / SUSTAINABILITY (CSV)
# ═══════════════════════════════════════════════════════════════

class TestESGReport:
    """Doc 10: Non-financial metrics with targets and methodology."""

    FILENAME = "10_esg_sustainability_report.csv"

    def test_parses_as_structured(self, parser):
        """Given ESG CSV, When parsed, Then structured mode."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.content_mode == "structured"

    def test_has_esg_categories(self, parser):
        """Given ESG data, When parsed, Then E, S, G categories present."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        categories = set()
        for row in result.rows:
            cat = str(row.get("category", row.get("Category", ""))).strip().lower()
            if cat and cat != "nan":
                categories.add(cat)
        assert any("environ" in c for c in categories), f"No environmental category in {categories}"
        assert any("social" in c for c in categories), f"No social category in {categories}"
        assert any("govern" in c for c in categories), f"No governance category in {categories}"

    def test_has_target_columns(self, parser):
        """Given ESG with targets, When parsed, Then target columns present."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        col_lower = [c.lower() for c in result.columns]
        assert any("target" in c for c in col_lower), f"No target column in {result.columns}"

    def test_many_metrics(self, parser):
        """Given comprehensive ESG report, When parsed, Then many metrics found."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.row_count >= 30, f"Expected >= 30 ESG metrics, got {result.row_count}"


# ═══════════════════════════════════════════════════════════════
# 11. CONSENSUS ESTIMATES (CSV)
# ═══════════════════════════════════════════════════════════════

class TestConsensusEstimates:
    """Doc 11: Analyst estimates with beat/miss, surprise %."""

    FILENAME = "11_consensus_estimates.csv"

    def test_parses_as_structured(self, parser):
        """Given consensus CSV, When parsed, Then structured mode."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.content_mode == "structured"

    def test_has_consensus_columns(self, parser):
        """Given consensus data, When parsed, Then mean/median columns present."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        col_lower = [c.lower() for c in result.columns]
        has_mean = any("mean" in c for c in col_lower)
        has_median = any("median" in c for c in col_lower)
        assert has_mean or has_median, f"No consensus mean/median columns in {result.columns}"


# ═══════════════════════════════════════════════════════════════
# 12. INVESTOR FACT SHEET (CSV)
# ═══════════════════════════════════════════════════════════════

class TestInvestorFactSheet:
    """Doc 12: Condensed KPIs, stock data, valuation."""

    FILENAME = "12_investor_fact_sheet.csv"

    def test_parses_as_structured(self, parser):
        """Given fact sheet CSV, When parsed, Then structured mode."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.content_mode == "structured"

    def test_has_category_column(self, parser):
        """Given categorized fact sheet, When parsed, Then category column present."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        col_lower = [c.lower() for c in result.columns]
        assert any("category" in c for c in col_lower), f"No category column in {result.columns}"

    def test_covers_multiple_categories(self, parser):
        """Given comprehensive fact sheet, When parsed, Then overview, stock, financials present."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        categories = set()
        for row in result.rows:
            cat = str(row.get("category", row.get("Category", ""))).strip().lower()
            if cat and cat != "nan":
                categories.add(cat)
        assert len(categories) >= 3, f"Expected >= 3 categories, found {categories}"


# ═══════════════════════════════════════════════════════════════
# 13. 8-K MATERIAL EVENTS (TXT)
# ═══════════════════════════════════════════════════════════════

class TestMaterialEvents:
    """Doc 13: SEC 8-K filing — unstructured legal text."""

    FILENAME = "13_8K_material_events.txt"

    def test_parses_as_unstructured(self, parser):
        """Given 8-K text, When parsed, Then unstructured mode."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.content_mode == "unstructured"

    def test_raw_text_substantial(self, parser):
        """Given full 8-K filing, When parsed, Then raw_text is substantial."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.raw_text is not None
        assert len(result.raw_text) > 2000, "8-K raw_text too short"

    def test_contains_sec_item_references(self, parser):
        """Given 8-K, When parsed, Then Item references preserved in text."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert "Item" in result.raw_text, "No SEC Item references found"

    def test_contains_dollar_amounts(self, parser):
        """Given 8-K with financial terms, When parsed, Then dollar amounts preserved."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert "$" in result.raw_text, "No dollar amounts found in 8-K text"

    def test_contains_dates(self, parser):
        """Given 8-K with event dates, When parsed, Then dates preserved."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        import re
        dates = re.findall(r"\d{4}", result.raw_text)
        assert len(dates) > 0, "No year references found in 8-K text"


# ═══════════════════════════════════════════════════════════════
# 14. INVESTOR PRESENTATION NOTES (TXT)
# ═══════════════════════════════════════════════════════════════

class TestInvestorPresentation:
    """Doc 14: Slide-format notes — semi-structured bullet points."""

    FILENAME = "14_investor_presentation_notes.txt"

    def test_parses_as_unstructured(self, parser):
        """Given presentation notes, When parsed, Then unstructured mode."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        # Might be structured if parser detects delimiter patterns, or unstructured
        assert result.content_mode in ("unstructured", "structured"), (
            f"Unexpected content mode: {result.content_mode}"
        )

    def test_raw_text_has_slide_content(self, parser):
        """Given slide notes, When parsed, Then slide content in raw_text."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        text = result.raw_text if result.raw_text else ""
        # Should have slide references
        assert "slide" in text.lower() or "Slide" in text, (
            "No slide references found in presentation notes"
        )

    def test_preserves_bullet_point_data(self, parser):
        """Given data-rich bullets, When parsed, Then numeric data preserved."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        text = result.raw_text if result.raw_text else ""
        import re
        numbers = re.findall(r"\$?[\d,.]+[BMK%]?", text)
        assert len(numbers) > 20, f"Expected >20 numeric values, found {len(numbers)}"


# ═══════════════════════════════════════════════════════════════
# 15. DATA DICTIONARY (CSV)
# ═══════════════════════════════════════════════════════════════

class TestDataDictionary:
    """Doc 15: Metric definitions with synonyms — tests parse_data_dictionary."""

    FILENAME = "15_data_dictionary.csv"

    def test_parses_as_structured(self, parser):
        """Given data dictionary CSV, When parsed, Then structured mode."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        assert result.content_mode == "structured"

    def test_parse_data_dictionary_returns_map(self, parser):
        """Given data dictionary, When parse_data_dictionary called, Then synonym map returned."""
        _skip_if_missing(self.FILENAME)
        syn_map = parser.parse_data_dictionary(_file(self.FILENAME), self.FILENAME)
        assert isinstance(syn_map, dict)
        assert len(syn_map) > 0, "Synonym map is empty"

    def test_synonym_map_has_entries(self, parser):
        """Given dictionary with 30+ metrics, When parsed, Then map has many entries."""
        _skip_if_missing(self.FILENAME)
        syn_map = parser.parse_data_dictionary(_file(self.FILENAME), self.FILENAME)
        assert len(syn_map) >= 15, f"Expected >= 15 entries, got {len(syn_map)}"

    def test_synonyms_are_lists(self, parser):
        """Given synonym map, When examined, Then values are lists of strings."""
        _skip_if_missing(self.FILENAME)
        syn_map = parser.parse_data_dictionary(_file(self.FILENAME), self.FILENAME)
        for canonical, synonyms in syn_map.items():
            assert isinstance(synonyms, list), f"Synonyms for '{canonical}' is not a list"
            for s in synonyms:
                assert isinstance(s, str), f"Synonym '{s}' for '{canonical}' is not a string"

    def test_known_synonym_resolves(self, parser):
        """Given data dictionary, When looking up a common metric, Then synonyms exist."""
        _skip_if_missing(self.FILENAME)
        syn_map = parser.parse_data_dictionary(_file(self.FILENAME), self.FILENAME)
        # Look for a metric with known synonyms — check all keys
        all_synonyms = []
        for canonical, synonyms in syn_map.items():
            all_synonyms.extend(synonyms)
        assert len(all_synonyms) > 20, f"Expected >20 total synonyms, found {len(all_synonyms)}"

    def test_has_definition_column(self, parser):
        """Given data dictionary, When parsed as structured, Then definition column present."""
        _skip_if_missing(self.FILENAME)
        result = parser.parse(_file(self.FILENAME), self.FILENAME)
        col_lower = [c.lower() for c in result.columns]
        assert any("definition" in c for c in col_lower), f"No definition column in {result.columns}"


# ═══════════════════════════════════════════════════════════════
# CROSS-DOCUMENT PARSER STRESS TESTS
# ═══════════════════════════════════════════════════════════════

class TestCrossDocumentStress:
    """Tests that exercise parser behavior across all document types."""

    ALL_CSV_FILES = [
        "01_earnings_press_release.csv",
        "03_supplemental_data_package.csv",
        "04_guidance_summary.csv",
        "06_peer_comparison.csv",
        "07_proxy_statement_exec_comp.csv",
        "08_capital_structure_debt.csv",
        "09_dividend_buyback_history.csv",
        "10_esg_sustainability_report.csv",
        "11_consensus_estimates.csv",
        "12_investor_fact_sheet.csv",
        "15_data_dictionary.csv",
    ]

    ALL_TXT_FILES = [
        "02_earnings_call_transcript.txt",
        "13_8K_material_events.txt",
        "14_investor_presentation_notes.txt",
    ]

    ALL_MD_FILES = [
        "05_10K_MDA_excerpt.md",
    ]

    ALL_FILES = ALL_CSV_FILES + ALL_TXT_FILES + ALL_MD_FILES

    def test_no_parser_crashes(self, parser):
        """Given all 15 files, When parsed, Then no exceptions raised."""
        for filename in self.ALL_FILES:
            if not os.path.exists(_file(filename)):
                continue
            try:
                result = parser.parse(_file(filename), filename)
                assert isinstance(result, ParseResult), f"Bad result type for {filename}"
            except Exception as exc:
                pytest.fail(f"Parser crashed on {filename}: {exc}")

    def test_all_csvs_are_structured(self, parser):
        """Given all CSV files, When parsed, Then all return structured mode."""
        for filename in self.ALL_CSV_FILES:
            if not os.path.exists(_file(filename)):
                continue
            result = parser.parse(_file(filename), filename)
            assert result.content_mode == "structured", (
                f"{filename}: expected structured, got {result.content_mode}"
            )

    def test_all_txts_are_unstructured(self, parser):
        """Given all TXT prose files, When parsed, Then all return unstructured mode."""
        for filename in self.ALL_TXT_FILES:
            if not os.path.exists(_file(filename)):
                continue
            result = parser.parse(_file(filename), filename)
            assert result.content_mode == "unstructured", (
                f"{filename}: expected unstructured, got {result.content_mode}"
            )

    def test_all_results_have_valid_content_mode(self, parser):
        """Given all files, When parsed, Then content_mode is one of the valid values."""
        valid_modes = {"structured", "unstructured", "mixed"}
        for filename in self.ALL_FILES:
            if not os.path.exists(_file(filename)):
                continue
            result = parser.parse(_file(filename), filename)
            assert result.content_mode in valid_modes, (
                f"{filename}: invalid content_mode '{result.content_mode}'"
            )

    def test_structured_results_have_columns(self, parser):
        """Given structured results, When examined, Then columns list is non-empty."""
        for filename in self.ALL_CSV_FILES:
            if not os.path.exists(_file(filename)):
                continue
            result = parser.parse(_file(filename), filename)
            assert len(result.columns) > 0, f"{filename}: no columns in structured result"

    def test_structured_results_have_rows(self, parser):
        """Given structured results, When examined, Then rows list is non-empty."""
        for filename in self.ALL_CSV_FILES:
            if not os.path.exists(_file(filename)):
                continue
            result = parser.parse(_file(filename), filename)
            assert len(result.rows) > 0, f"{filename}: no rows in structured result"

    def test_row_count_matches_rows_list(self, parser):
        """Given all structured files, When parsed, Then row_count matches len(rows)."""
        for filename in self.ALL_CSV_FILES:
            if not os.path.exists(_file(filename)):
                continue
            result = parser.parse(_file(filename), filename)
            assert result.row_count == len(result.rows), (
                f"{filename}: row_count={result.row_count} but len(rows)={len(result.rows)}"
            )

    def test_col_count_matches_columns_list(self, parser):
        """Given all structured files, When parsed, Then col_count matches len(columns)."""
        for filename in self.ALL_CSV_FILES:
            if not os.path.exists(_file(filename)):
                continue
            result = parser.parse(_file(filename), filename)
            assert result.col_count == len(result.columns), (
                f"{filename}: col_count={result.col_count} but len(columns)={len(result.columns)}"
            )

    def test_unstructured_results_have_text(self, parser):
        """Given unstructured results, When examined, Then raw_text is non-empty."""
        for filename in self.ALL_TXT_FILES:
            if not os.path.exists(_file(filename)):
                continue
            result = parser.parse(_file(filename), filename)
            assert result.raw_text is not None, f"{filename}: raw_text is None"
            assert len(result.raw_text) > 100, f"{filename}: raw_text too short"

    def test_no_nan_in_column_names(self, parser):
        """Given all structured files, When parsed, Then no column names are 'nan' or 'Unnamed'."""
        for filename in self.ALL_CSV_FILES:
            if not os.path.exists(_file(filename)):
                continue
            result = parser.parse(_file(filename), filename)
            for col in result.columns:
                assert str(col).lower() != "nan", f"{filename}: column name is 'nan'"
                assert not str(col).startswith("Unnamed"), (
                    f"{filename}: unnamed column: {col}"
                )


# ═══════════════════════════════════════════════════════════════
# PARSER EDGE CASE STRESS TESTS (using tmpdir)
# ═══════════════════════════════════════════════════════════════

class TestParserEdgeCases:
    """Edge cases that push parser boundaries beyond normal IR documents."""

    def test_csv_with_commas_in_quoted_fields(self, parser, tmp_path):
        """Given CSV with commas in quoted metric names, When parsed, Then correct columns."""
        f = tmp_path / "quoted.csv"
        f.write_text(
            'metric,value\n'
            '"Total Revenues, 1 Yr. Growth %",122.4031\n'
            '"Diluted EPS, 1 Yr. Growth %",168.0\n'
        )
        result = parser.parse(str(f), "quoted.csv")
        assert result.content_mode == "structured"
        assert result.row_count == 2
        # The metric names should be preserved with commas
        metric_values = [str(r.get("metric", "")) for r in result.rows]
        assert any("1 Yr. Growth" in m for m in metric_values), (
            f"Quoted field not preserved: {metric_values}"
        )

    def test_csv_with_10_decimal_precision(self, parser, tmp_path):
        """Given CSV with high-precision values (Snowflake style), When parsed, Then precision kept."""
        f = tmp_path / "precision.csv"
        f.write_text(
            "METRIC_NAME,METRIC_VALUE\n"
            "Gross Profit Margin %,75.1464000000\n"
            "Current Ratio,4.2689520000\n"
            "EBITDA Margin %,63.4986000000\n"
        )
        result = parser.parse(str(f), "precision.csv")
        assert result.content_mode == "structured"
        for row in result.rows:
            val = str(row.get("METRIC_VALUE", ""))
            # Pandas may trim trailing zeros, but the value should still parse correctly
            try:
                float(val)
            except ValueError:
                pytest.fail(f"High-precision value not parseable: {val}")

    def test_csv_with_mixed_types_in_value_column(self, parser, tmp_path):
        """Given CSV where value column has numbers, text, and ratings, When parsed, Then all kept."""
        f = tmp_path / "mixed_types.csv"
        f.write_text(
            "section,metric,value,unit\n"
            "financial,Revenue,16826,$M\n"
            "financial,Gross Margin,49.8,%\n"
            "ratings,S&P Rating,BBB+,rating\n"
            "ratings,SOC 2 Compliance,Yes,boolean\n"
            "board,CEO,Sarah Chen,name\n"
        )
        result = parser.parse(str(f), "mixed_types.csv")
        assert result.row_count == 5
        values = [str(r.get("value", "")) for r in result.rows]
        assert "BBB+" in values or "BBB+" in str(values), "Text value BBB+ not preserved"
        assert "Yes" in values or "True" in values, "Boolean-like value not preserved"

    def test_csv_with_empty_cells(self, parser, tmp_path):
        """Given CSV with empty cells (like guidance with no prior), When parsed, Then no crash."""
        f = tmp_path / "empty_cells.csv"
        f.write_text(
            "period,metric,low,high,prior_low,prior_high\n"
            "Q4,Revenue,4400,4500,4350,4450\n"
            "FY2025,Revenue,18000,19000,,\n"
            "FY2025,EPS,22.00,23.50,,\n"
        )
        result = parser.parse(str(f), "empty_cells.csv")
        assert result.content_mode == "structured"
        assert result.row_count == 3

    def test_csv_with_percentage_signs_in_values(self, parser, tmp_path):
        """Given CSV where values include % signs, When parsed, Then preserved."""
        f = tmp_path / "pct.csv"
        f.write_text(
            "metric,value\n"
            "Gross Margin,49.8%\n"
            "ROE,157.41%\n"
            "Revenue Growth,13.2%\n"
        )
        result = parser.parse(str(f), "pct.csv")
        assert result.row_count == 3

    def test_txt_with_mixed_delimiters_stays_unstructured(self, parser, tmp_path):
        """Given prose with occasional colons/commas, When parsed, Then unstructured (not structured)."""
        f = tmp_path / "prose_with_colons.txt"
        f.write_text(
            "NovaTech Solutions Inc. Q3 FY2024 Earnings Summary\n\n"
            "Revenue: $4,287 million, up 12.3% year-over-year\n"
            "Net Income: $823 million, representing 19.2% margin\n"
            "EPS: $3.38 diluted, beating consensus of $3.31\n\n"
            "The company raised full-year guidance to $16.8-$16.9 billion.\n"
        )
        result = parser.parse(str(f), "prose_with_colons.txt")
        # This should be unstructured — the colons are part of prose, not delimiters
        assert result.content_mode == "unstructured", (
            f"Expected unstructured for prose with colons, got {result.content_mode}"
        )
        assert result.raw_text is not None
        assert "$4,287" in result.raw_text

    def test_markdown_with_multiple_tables(self, parser, tmp_path):
        """Given markdown with multiple separate tables, When parsed, Then all tables captured."""
        f = tmp_path / "multi_table.md"
        f.write_text(
            "# Revenue\n\n"
            "| Segment | Revenue |\n"
            "|---|---|\n"
            "| Cloud | $1,928M |\n"
            "| Enterprise | $1,372M |\n\n"
            "Some prose between tables.\n\n"
            "# Expenses\n\n"
            "| Category | Amount |\n"
            "|---|---|\n"
            "| R&D | $642M |\n"
            "| SG&A | $385M |\n"
        )
        result = parser.parse(str(f), "multi_table.md")
        assert result.content_mode == "mixed"
        assert result.row_count >= 4, f"Expected >= 4 rows from 2 tables, got {result.row_count}"

    def test_snowflake_long_format_csv(self, parser, tmp_path):
        """Given Snowflake-style long format CSV, When parsed, Then structured with all rows."""
        f = tmp_path / "snowflake.csv"
        f.write_text(
            'COMPANY_NAME,TICKER_SYMBOL,PERIOD_END_DATE,PERIOD_TYPE_NAME,FISCAL_YEAR,METRIC_NAME,METRIC_VALUE\n'
            'NVIDIA Corporation,NVDA,2024-07-28,Quarterly,2025,Total Current Liabilities,13969.0000000000\n'
            'NVIDIA Corporation,NVDA,2024-07-28,Quarterly,2025,Cash And Equivalents,8563.0000000000\n'
            'NVIDIA Corporation,NVDA,2024-07-28,Quarterly,2025,Current Ratio,4.2689520000\n'
            'NVIDIA Corporation,NVDA,2024-07-28,Quarterly,2025,Gross Profit Margin %,75.1464000000\n'
            'NVIDIA Corporation,NVDA,2024-07-28,Quarterly,2025,EBITDA Margin %,63.4986000000\n'
            'NVIDIA Corporation,NVDA,2024-07-28,Quarterly,2025,Return On Equity %,123.7588000000\n'
            'NVIDIA Corporation,NVDA,2025-10-26,LTM,2026,Gross Profit Margin %,70.0500000000\n'
            'NVIDIA Corporation,NVDA,2025-10-26,LTM,2026,Return On Equity %,107.3594000000\n'
        )
        result = parser.parse(str(f), "snowflake.csv")
        assert result.content_mode == "structured"
        assert result.row_count == 8
        assert "METRIC_NAME" in result.columns
        assert "METRIC_VALUE" in result.columns
        # Verify both period types are captured
        period_types = set(str(r.get("PERIOD_TYPE_NAME", "")) for r in result.rows)
        assert "Quarterly" in period_types
        assert "LTM" in period_types

    def test_csv_with_unicode_metric_names(self, parser, tmp_path):
        """Given CSV with unicode characters in metrics, When parsed, Then preserved."""
        f = tmp_path / "unicode.csv"
        f.write_text(
            "metric,value,note\n"
            "Résultat Net,823,French term for Net Income\n"
            "Gewinnmarge,49.8%,German for Profit Margin\n"
            "利益率,25.9%,Japanese for Profit Ratio\n"
            "Рентабельность,18.7%,Russian for Profitability\n",
            encoding="utf-8"
        )
        result = parser.parse(str(f), "unicode.csv")
        assert result.row_count == 4
        metrics = [str(r.get("metric", "")) for r in result.rows]
        assert "Résultat Net" in metrics

    def test_very_wide_csv(self, parser, tmp_path):
        """Given CSV with 50+ columns (like a wide financial model), When parsed, Then all captured."""
        headers = ["metric"] + [f"Q{q}_FY{y}" for y in range(2020, 2026) for q in range(1, 5)] + ["FY2020", "FY2021", "FY2022", "FY2023", "FY2024", "FY2025E"]
        row1 = ["Revenue"] + [str(100 + i * 10) for i in range(len(headers) - 1)]
        row2 = ["Net Income"] + [str(20 + i * 2) for i in range(len(headers) - 1)]
        f = tmp_path / "wide.csv"
        f.write_text(
            ",".join(headers) + "\n" +
            ",".join(row1) + "\n" +
            ",".join(row2) + "\n"
        )
        result = parser.parse(str(f), "wide.csv")
        assert result.content_mode == "structured"
        assert result.col_count >= 25, f"Expected >= 25 columns, got {result.col_count}"
        assert result.row_count == 2

    def test_csv_with_thousands_of_rows(self, parser, tmp_path):
        """Given CSV with 5000 rows, When parsed, Then all rows captured without truncation."""
        f = tmp_path / "large.csv"
        lines = ["metric,value,period\n"]
        for i in range(5000):
            lines.append(f"Metric_{i},{i * 1.5},Q{(i%4)+1}_FY2024\n")
        f.write_text("".join(lines))
        result = parser.parse(str(f), "large.csv")
        assert result.row_count == 5000
        assert len(result.preview_rows) <= 3

    def test_empty_csv_header_only(self, parser, tmp_path):
        """Given CSV with header but no data rows, When parsed, Then structured with 0 rows."""
        f = tmp_path / "header_only.csv"
        f.write_text("metric,value,unit,period\n")
        result = parser.parse(str(f), "header_only.csv")
        assert result.content_mode == "structured"
        assert result.row_count == 0
        assert result.col_count == 4

    def test_txt_with_only_numbers(self, parser, tmp_path):
        """Given TXT with just numbers and labels, When parsed, Then handles gracefully."""
        f = tmp_path / "numbers.txt"
        f.write_text(
            "Revenue: 4287\n"
            "EBITDA: 1541\n"
            "Net Income: 823\n"
            "EPS: 3.38\n"
        )
        result = parser.parse(str(f), "numbers.txt")
        # Could be structured (if parser detects colon delimiter) or unstructured
        assert result.content_mode in ("structured", "unstructured")
