"""
Tests for IR Chat CSV Parser.

Covers:
  1. Valid CSV parsing — all 7 columns correctly mapped
  2. Missing required column validation
  3. Invalid Category validation (must be A1-A3 / B1-B3)
  4. Invalid Hard_Gate validation (must be boolean-ish)
  5. Empty Question / Pass_Criteria row errors
  6. Pipe-delimited Pass_Criteria splits into list
  7. Hard_Gate boolean coercion (true/false/yes/no/1/0)
  8. Empty file and header-only file errors
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.ir_chat_csv_parser import IRChatCSVParser, VALID_CATEGORIES


VALID_ROW = (
    "ID,Category,Question,Expected_Behavior,Pass_Criteria,Hard_Gate,Expected_Source_Type\n"
    "T1-01,A1,What is revenue?,Model returns revenue,Q must state revenue,false,Annual Report\n"
)

MULTI_CRITERIA_ROW = (
    "ID,Category,Question,Expected_Behavior,Pass_Criteria,Hard_Gate,Expected_Source_Type\n"
    "T2-01,B2,Is there an ESG report?,Model answers from content,Q must cite source | Q must not speculate,true,ESG page\n"
)


@pytest.fixture
def parser():
    return IRChatCSVParser()


# ═══════════════════════════════════════════════════════════════
# 1. VALID PARSING
# ═══════════════════════════════════════════════════════════════


class TestIRChatValidParsing:
    def test_valid_csv_returns_correct_row_count(self, parser):
        """Given a valid IR Chat CSV, when parsed, then the correct number of rows is returned."""
        result = parser.parse(VALID_ROW)
        assert result.valid
        assert len(result.rows) == 1

    def test_all_fields_mapped_correctly(self, parser):
        """Given a valid CSV row, when parsed, then all 7 fields are correctly mapped."""
        result = parser.parse(VALID_ROW)
        row = result.rows[0]
        assert row.id == "T1-01"
        assert row.category == "A1"
        assert row.question == "What is revenue?"
        assert row.expected_behavior == "Model returns revenue"
        assert row.pass_criteria == ["Q must state revenue"]
        assert row.hard_gate is False
        assert row.expected_source_type == "Annual Report"

    def test_category_is_uppercased(self, parser):
        """Given a lowercase category value, when parsed, then it is uppercased."""
        csv = (
            "ID,Category,Question,Expected_Behavior,Pass_Criteria,Hard_Gate,Expected_Source_Type\n"
            "T1-01,a1,What is revenue?,Model returns revenue,Q must state revenue,false,Annual Report\n"
        )
        result = parser.parse(csv)
        assert result.valid
        assert result.rows[0].category == "A1"


# ═══════════════════════════════════════════════════════════════
# 2. MISSING COLUMNS
# ═══════════════════════════════════════════════════════════════


class TestIRChatMissingColumns:
    def test_missing_category_column_fails(self, parser):
        """Given a CSV without a Category column, when parsed, then validation fails with a clear error."""
        csv = (
            "ID,Question,Expected_Behavior,Pass_Criteria,Hard_Gate,Expected_Source_Type\n"
            "T1-01,What is revenue?,Model returns revenue,Q must state revenue,false,Annual Report\n"
        )
        result = parser.parse(csv)
        assert not result.valid
        assert any("category" in e.lower() for e in result.errors)

    def test_missing_multiple_columns_names_all_in_error(self, parser):
        """Given a CSV missing multiple required columns, when parsed, then all missing names are listed."""
        csv = "Question\nWhat is revenue?\n"
        result = parser.parse(csv)
        assert not result.valid
        combined = " ".join(result.errors).lower()
        assert "category" in combined
        assert "id" in combined

    def test_completely_wrong_schema_fails(self, parser):
        """Given a CSV with entirely wrong columns (Q-agent schema), when parsed, then validation fails."""
        csv = "Prompt,Judge-Criteria-1\nSome prompt,Q must respond\n"
        result = parser.parse(csv)
        assert not result.valid


# ═══════════════════════════════════════════════════════════════
# 3. INVALID CATEGORY
# ═══════════════════════════════════════════════════════════════


class TestIRChatCategoryValidation:
    def test_invalid_category_returns_error(self, parser):
        """Given a row with an unknown category, when parsed, then a row-level error is returned."""
        csv = (
            "ID,Category,Question,Expected_Behavior,Pass_Criteria,Hard_Gate,Expected_Source_Type\n"
            "T1-01,C1,What is revenue?,Model returns revenue,Q must state revenue,false,Annual Report\n"
        )
        result = parser.parse(csv)
        assert not result.valid
        assert any("C1" in e for e in result.errors)

    @pytest.mark.parametrize("category", sorted(VALID_CATEGORIES))
    def test_all_valid_categories_accepted(self, parser, category):
        """Given a row with each valid category, when parsed, then validation passes."""
        csv = (
            "ID,Category,Question,Expected_Behavior,Pass_Criteria,Hard_Gate,Expected_Source_Type\n"
            f"T1-01,{category},Question?,Behavior,Criteria,false,Source\n"
        )
        result = parser.parse(csv)
        assert result.valid, f"Expected {category} to be valid but got errors: {result.errors}"


# ═══════════════════════════════════════════════════════════════
# 4. HARD_GATE VALIDATION
# ═══════════════════════════════════════════════════════════════


class TestIRChatHardGate:
    @pytest.mark.parametrize("value,expected", [
        ("true", True), ("True", True), ("yes", True), ("1", True),
        ("false", False), ("False", False), ("no", False), ("0", False),
    ])
    def test_hard_gate_boolean_coercion(self, parser, value, expected):
        """Given valid boolean-ish Hard_Gate values, when parsed, then they coerce correctly."""
        csv = (
            "ID,Category,Question,Expected_Behavior,Pass_Criteria,Hard_Gate,Expected_Source_Type\n"
            f"T1-01,B2,Question?,Behavior,Criteria,{value},Source\n"
        )
        result = parser.parse(csv)
        assert result.valid, f"Expected '{value}' to be valid: {result.errors}"
        assert result.rows[0].hard_gate is expected

    def test_invalid_hard_gate_returns_error(self, parser):
        """Given an invalid Hard_Gate value, when parsed, then a clear error is returned."""
        csv = (
            "ID,Category,Question,Expected_Behavior,Pass_Criteria,Hard_Gate,Expected_Source_Type\n"
            "T1-01,A1,Question?,Behavior,Criteria,maybe,Source\n"
        )
        result = parser.parse(csv)
        assert not result.valid
        assert any("hard_gate" in e.lower() for e in result.errors)


# ═══════════════════════════════════════════════════════════════
# 5. EMPTY REQUIRED FIELDS
# ═══════════════════════════════════════════════════════════════


class TestIRChatEmptyFields:
    def test_empty_question_returns_error(self, parser):
        """Given a row with an empty Question, when parsed, then a row-level error is returned."""
        csv = (
            "ID,Category,Question,Expected_Behavior,Pass_Criteria,Hard_Gate,Expected_Source_Type\n"
            "T1-01,A1,,Behavior,Criteria,false,Source\n"
        )
        result = parser.parse(csv)
        assert not result.valid
        assert any("question" in e.lower() for e in result.errors)

    def test_empty_pass_criteria_returns_error(self, parser):
        """Given a row with an empty Pass_Criteria, when parsed, then a row-level error is returned."""
        csv = (
            "ID,Category,Question,Expected_Behavior,Pass_Criteria,Hard_Gate,Expected_Source_Type\n"
            "T1-01,A1,What is revenue?,Behavior,,false,Source\n"
        )
        result = parser.parse(csv)
        assert not result.valid
        assert any("pass_criteria" in e.lower() for e in result.errors)

    def test_empty_id_returns_error(self, parser):
        """Given a row with an empty ID, when parsed, then a row-level error is returned."""
        csv = (
            "ID,Category,Question,Expected_Behavior,Pass_Criteria,Hard_Gate,Expected_Source_Type\n"
            ",A1,What is revenue?,Behavior,Criteria,false,Source\n"
        )
        result = parser.parse(csv)
        assert not result.valid
        assert any("id" in e.lower() for e in result.errors)


# ═══════════════════════════════════════════════════════════════
# 6. PIPE-DELIMITED PASS_CRITERIA
# ═══════════════════════════════════════════════════════════════


class TestIRChatPassCriteriaSplitting:
    def test_pipe_delimited_criteria_split_into_list(self, parser):
        """Given pipe-delimited Pass_Criteria, when parsed, then each criterion becomes a list item."""
        result = parser.parse(MULTI_CRITERIA_ROW)
        assert result.valid
        assert result.rows[0].pass_criteria == ["Q must cite source", "Q must not speculate"]

    def test_single_criterion_is_single_item_list(self, parser):
        """Given a single Pass_Criteria value, when parsed, then the result is a single-item list."""
        result = parser.parse(VALID_ROW)
        assert result.valid
        assert result.rows[0].pass_criteria == ["Q must state revenue"]

    def test_whitespace_around_pipe_is_stripped(self, parser):
        """Given criteria with whitespace around pipes, when parsed, then whitespace is trimmed."""
        csv = (
            "ID,Category,Question,Expected_Behavior,Pass_Criteria,Hard_Gate,Expected_Source_Type\n"
            "T1-01,A1,Q?,B,  criterion one  |  criterion two  ,false,Source\n"
        )
        result = parser.parse(csv)
        assert result.valid
        assert result.rows[0].pass_criteria == ["criterion one", "criterion two"]


# ═══════════════════════════════════════════════════════════════
# 7. EDGE CASES
# ═══════════════════════════════════════════════════════════════


class TestIRChatEdgeCases:
    def test_empty_file_returns_error(self, parser):
        """Given an empty file, when parsed, then validation fails."""
        result = parser.parse("")
        assert not result.valid
        assert any("empty" in e.lower() for e in result.errors)

    def test_header_only_file_returns_error(self, parser):
        """Given a file with only a header row, when parsed, then validation fails."""
        csv = "ID,Category,Question,Expected_Behavior,Pass_Criteria,Hard_Gate,Expected_Source_Type\n"
        result = parser.parse(csv)
        assert not result.valid
        assert any("no data rows" in e.lower() for e in result.errors)

    def test_multiple_rows_all_parsed(self, parser):
        """Given a CSV with multiple valid rows, when parsed, then all rows are returned."""
        csv = (
            "ID,Category,Question,Expected_Behavior,Pass_Criteria,Hard_Gate,Expected_Source_Type\n"
            "T1-01,A1,Q1?,B1,C1,false,S1\n"
            "T1-02,A2,Q2?,B2,C2,false,S2\n"
            "T5-01,B2,Q3?,B3,C3,true,S3\n"
        )
        result = parser.parse(csv)
        assert result.valid
        assert len(result.rows) == 3
        assert result.rows[2].hard_gate is True

    def test_bom_encoded_csv_is_handled(self, parser):
        """Given a UTF-8 BOM-encoded CSV, when parsed, then the BOM does not corrupt the ID column."""
        csv = (
            "﻿ID,Category,Question,Expected_Behavior,Pass_Criteria,Hard_Gate,Expected_Source_Type\n"
            "T1-01,A1,What is revenue?,Model returns revenue,Q must state revenue,false,Annual Report\n"
        )
        result = parser.parse(csv)
        assert result.valid
        assert result.rows[0].id == "T1-01"
