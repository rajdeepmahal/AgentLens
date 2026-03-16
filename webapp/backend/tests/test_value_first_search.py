"""
Tests for GroundedEvaluator._value_first_search() — the fallback pipeline
that scans all GT cells when attribute-based resolution fails.
"""
import pytest
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.grounded_evaluator import GroundedEvaluator


class TestValueFirstSearchFlatGT:
    """Tests for value-first search against flat (non-pivoted) ground truth."""

    def test_flat_gt_exact_string_match(self):
        """
        Given a flat GT with a 'Title' column containing 'Q1 Earnings Call',
        When _value_first_search is called with attribute='Activity 1 Title'
            and value='Q1 Earnings Call',
        Then it should find the match via value_first_search and return pass.
        """
        gt_rows = [
            {"Title": "Q1 Earnings Call", "Type": "Webcast", "Date": "2025-01-15"},
            {"Title": "Board Meeting", "Type": "Meeting", "Date": "2025-02-01"},
        ]
        gt_columns = ["Title", "Type", "Date"]

        result = GroundedEvaluator._value_first_search(
            claim_type="categorical",
            attribute="Activity 1 Title",
            extracted_value="Q1 Earnings Call",
            period_context=None,
            gt_rows=gt_rows,
            gt_columns=gt_columns,
            tolerance=1.0,
            tolerance_mode="percent",
            is_pivoted=False,
            metric_col=None,
            value_col=None,
        )

        assert result is not None
        assert result["verdict"] == "pass"
        assert result["match_method"] == "value_first_search"
        assert result["matched_gt_value"] == "Q1 Earnings Call"
        assert result["matched_column"] == "Title"
        assert result["matched_row_index"] == 0

    def test_flat_gt_numeric_match(self):
        """
        Given a flat GT with an 'Amount' column containing 1234.56,
        When _value_first_search is called with attribute='Total Amount'
            and value=1234.56,
        Then it should find the numeric match and return pass.
        """
        gt_rows = [
            {"Description": "Invoice A", "Amount": 1234.56, "Status": "Paid"},
            {"Description": "Invoice B", "Amount": 999.00, "Status": "Pending"},
        ]
        gt_columns = ["Description", "Amount", "Status"]

        result = GroundedEvaluator._value_first_search(
            claim_type="numeric",
            attribute="Total Amount",
            extracted_value=1234.56,
            period_context=None,
            gt_rows=gt_rows,
            gt_columns=gt_columns,
            tolerance=1.0,
            tolerance_mode="percent",
            is_pivoted=False,
            metric_col=None,
            value_col=None,
        )

        assert result is not None
        assert result["verdict"] == "pass"
        assert result["matched_gt_value"] == 1234.56
        assert result["matched_column"] == "Amount"
        assert result["matched_row_index"] == 0
        assert result.get("delta") is not None
        assert result["delta"] == 0.0

    def test_flat_gt_boolean_match(self):
        """
        Given a flat GT with a 'Virtual' column containing 'TRUE',
        When _value_first_search is called with attribute='Is Virtual Event'
            and value=True (boolean claim),
        Then it should find the boolean match and return pass.
        """
        gt_rows = [
            {"Event": "Earnings Call", "Virtual": "TRUE", "Attendees": 150},
            {"Event": "Offsite", "Virtual": "FALSE", "Attendees": 50},
        ]
        gt_columns = ["Event", "Virtual", "Attendees"]

        result = GroundedEvaluator._value_first_search(
            claim_type="boolean",
            attribute="Is Virtual Event",
            extracted_value=True,
            period_context=None,
            gt_rows=gt_rows,
            gt_columns=gt_columns,
            tolerance=1.0,
            tolerance_mode="percent",
            is_pivoted=False,
            metric_col=None,
            value_col=None,
        )

        assert result is not None
        assert result["verdict"] == "pass"
        assert result["match_method"] == "value_first_search"
        assert result["matched_column"] == "Virtual"
        assert result["matched_row_index"] == 0


class TestValueFirstSearchMultiRow:
    """Tests for value-first search with multi-row GT data."""

    def test_multi_row_finds_correct_row(self):
        """
        Given GT with 3 rows where the claim value matches row 2 (index 1),
        When _value_first_search is called,
        Then matched_row_index should be 1 (0-based).
        """
        gt_rows = [
            {"Name": "Alpha", "Revenue": 500},
            {"Name": "Beta", "Revenue": 750},
            {"Name": "Gamma", "Revenue": 1000},
        ]
        gt_columns = ["Name", "Revenue"]

        result = GroundedEvaluator._value_first_search(
            claim_type="categorical",
            attribute="Company Name",
            extracted_value="Beta",
            period_context=None,
            gt_rows=gt_rows,
            gt_columns=gt_columns,
            tolerance=1.0,
            tolerance_mode="percent",
            is_pivoted=False,
            metric_col=None,
            value_col=None,
        )

        assert result is not None
        assert result["verdict"] == "pass"
        assert result["matched_row_index"] == 1
        assert result["matched_gt_value"] == "Beta"


class TestValueFirstSearchGuards:
    """Tests for false-positive guards in value-first search."""

    def test_no_false_positive_short_value(self):
        """
        Given a GT where '1' appears in many cells,
        When _value_first_search is called with value='1' and an attribute
            that has NO token overlap with any column name,
        Then it should return None (no match) to avoid false positives.
        """
        gt_rows = [
            {"ID": 1, "Score": 1, "Rating": 1},
            {"ID": 2, "Score": 1, "Rating": 3},
        ]
        gt_columns = ["ID", "Score", "Rating"]

        result = GroundedEvaluator._value_first_search(
            claim_type="numeric",
            attribute="Completely Unrelated Metric",
            extracted_value="1",
            period_context=None,
            gt_rows=gt_rows,
            gt_columns=gt_columns,
            tolerance=1.0,
            tolerance_mode="percent",
            is_pivoted=False,
            metric_col=None,
            value_col=None,
        )

        assert result is None

    def test_boolean_false_positive_guard(self):
        """Given a boolean claim with no column affinity, value-first search should not match.

        When: claim attribute 'Is the event recurring' with value True
        And: GT has columns Virtual=TRUE, All Day=TRUE but no 'recurring' column
        Then: should return None (no false positive match)
        """
        gt_rows = [
            {"Title": "Earnings Call", "Virtual": "TRUE", "All Day": "TRUE"},
            {"Title": "Board Meeting", "Virtual": "FALSE", "All Day": "FALSE"},
        ]
        gt_columns = ["Title", "Virtual", "All Day"]

        result = GroundedEvaluator._value_first_search(
            claim_type="boolean",
            attribute="Is the event recurring",
            extracted_value=True,
            period_context=None,
            gt_rows=gt_rows,
            gt_columns=gt_columns,
            tolerance=1.0,
            tolerance_mode="percent",
            is_pivoted=False,
            metric_col=None,
            value_col=None,
        )

        assert result is None

    def test_column_affinity_disambiguation(self):
        """
        Given GT where 'call' appears in both 'Type' and 'Description' columns,
        When _value_first_search is called with attribute='Activity Type',
        Then it should prefer the 'Type' column due to token overlap with the attribute.
        """
        gt_rows = [
            {"Type": "call", "Description": "This is a call about earnings"},
        ]
        gt_columns = ["Type", "Description"]

        result = GroundedEvaluator._value_first_search(
            claim_type="categorical",
            attribute="Activity Type",
            extracted_value="call",
            period_context=None,
            gt_rows=gt_rows,
            gt_columns=gt_columns,
            tolerance=1.0,
            tolerance_mode="percent",
            is_pivoted=False,
            metric_col=None,
            value_col=None,
        )

        assert result is not None
        assert result["verdict"] == "pass"
        assert result["matched_column"] == "Type"

    def test_returns_none_when_value_not_in_gt(self):
        """
        Given a GT that does not contain the claim's value anywhere,
        When _value_first_search is called,
        Then it should return None.
        """
        gt_rows = [
            {"Name": "Alpha", "Revenue": 500},
            {"Name": "Beta", "Revenue": 750},
        ]
        gt_columns = ["Name", "Revenue"]

        result = GroundedEvaluator._value_first_search(
            claim_type="categorical",
            attribute="Company Name",
            extracted_value="Nonexistent Corp",
            period_context=None,
            gt_rows=gt_rows,
            gt_columns=gt_columns,
            tolerance=1.0,
            tolerance_mode="percent",
            is_pivoted=False,
            metric_col=None,
            value_col=None,
        )

        assert result is None


class TestValueFirstSearchEdgeCases:
    """Edge case tests for value-first search."""

    def test_skips_internal_columns(self):
        """
        Given a GT with internal columns (starting with '_'),
        When _value_first_search is called,
        Then it should not match values in internal columns.
        """
        gt_rows = [
            {"_source_doc": "report.csv", "Name": "Alpha", "Revenue": 500},
        ]
        gt_columns = ["_source_doc", "Name", "Revenue"]

        result = GroundedEvaluator._value_first_search(
            claim_type="categorical",
            attribute="Source Document",
            extracted_value="report.csv",
            period_context=None,
            gt_rows=gt_rows,
            gt_columns=gt_columns,
            tolerance=1.0,
            tolerance_mode="percent",
            is_pivoted=False,
            metric_col=None,
            value_col=None,
        )

        assert result is None

    def test_none_extracted_value_returns_none(self):
        """
        Given a None extracted value,
        When _value_first_search is called,
        Then it should return None immediately.
        """
        result = GroundedEvaluator._value_first_search(
            claim_type="text",
            attribute="Something",
            extracted_value=None,
            period_context=None,
            gt_rows=[{"A": 1}],
            gt_columns=["A"],
            tolerance=1.0,
            tolerance_mode="percent",
            is_pivoted=False,
            metric_col=None,
            value_col=None,
        )

        assert result is None

    def test_empty_gt_rows_returns_none(self):
        """
        Given empty GT rows,
        When _value_first_search is called,
        Then it should return None immediately.
        """
        result = GroundedEvaluator._value_first_search(
            claim_type="text",
            attribute="Something",
            extracted_value="test",
            period_context=None,
            gt_rows=[],
            gt_columns=["A"],
            tolerance=1.0,
            tolerance_mode="percent",
            is_pivoted=False,
            metric_col=None,
            value_col=None,
        )

        assert result is None
