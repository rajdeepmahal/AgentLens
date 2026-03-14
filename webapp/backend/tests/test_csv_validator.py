"""
Tests for CSV Scenario File Validator.

Covers:
  1. Basic validation (required columns, empty file, no data rows)
  2. Row-level validation (empty prompt, empty criteria)
  3. FilePath column support (optional file attachment column)
  4. YAML conversion output
  5. Multiple Judge-Criteria columns (Judge-Criteria-1, Judge-Criteria-2, ...)
  6. Expected-Tool column (comma-separated tool names)
  7. Full format backward compatibility
  8. Max-Turns column (conversation turn limit)
  9. Unscripted column (UserSimulatorAgent-driven scenarios)
"""
import os
import sys

import pytest
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.csv_validator import CSVValidator


@pytest.fixture
def validator():
    return CSVValidator()


# ═══════════════════════════════════════════════════════════════
# 1. BASIC VALIDATION
# ═══════════════════════════════════════════════════════════════


class TestCSVBasicValidation:
    """Given CSV content, basic structural validation should work."""

    def test_empty_content_returns_error(self, validator):
        """Given empty content, then validation fails."""
        result, yaml_out = validator.validate("")
        assert not result.valid
        assert any("empty" in e.message.lower() for e in result.errors)

    def test_missing_required_columns(self, validator):
        """Given CSV without required columns, then validation fails."""
        result, yaml_out = validator.validate("Name,Value\nfoo,bar\n")
        assert not result.valid
        assert any("missing required columns" in e.message.lower() for e in result.errors)

    def test_no_data_rows(self, validator):
        """Given CSV with only a header, then validation fails."""
        result, yaml_out = validator.validate("Prompt,Judge-Criteria\n")
        assert not result.valid
        assert any("no data rows" in e.message.lower() for e in result.errors)

    def test_valid_two_column_csv(self, validator):
        """Given valid CSV with Prompt and Judge-Criteria, then validation passes."""
        csv = "Prompt,Judge-Criteria\nWhat is 2+2?,Must answer 4\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        assert result.scenario_count == 1
        assert len(result.scenarios) == 1

    def test_empty_prompt_returns_error(self, validator):
        """Given a row with empty Prompt, then validation fails."""
        csv = "Prompt,Judge-Criteria\n,Must answer something\n"
        result, yaml_out = validator.validate(csv)
        assert not result.valid
        assert any("prompt column is empty" in e.message.lower() for e in result.errors)

    def test_empty_criteria_returns_error(self, validator):
        """Given a row with empty Judge-Criteria, then validation fails."""
        csv = "Prompt,Judge-Criteria\nWhat is 2+2?,\n"
        result, yaml_out = validator.validate(csv)
        assert not result.valid
        assert any("judge-criteria column is empty" in e.message.lower() for e in result.errors)


# ═══════════════════════════════════════════════════════════════
# 2. FILEPATH COLUMN SUPPORT
# ═══════════════════════════════════════════════════════════════


class TestCSVFilePathColumn:
    """Given CSV with optional FilePath column, file attachment scenarios should work."""

    def test_filepath_column_sets_has_file_attachment(self, validator):
        """Given a row with FilePath value, then has_file_attachment is True."""
        csv = "Prompt,Judge-Criteria,FilePath\nAnalyze this PDF,Must summarize,documents/report.pdf\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        assert result.scenarios[0].has_file_attachment is True

    def test_empty_filepath_sets_no_attachment(self, validator):
        """Given a row with empty FilePath, then has_file_attachment is False."""
        csv = "Prompt,Judge-Criteria,FilePath\nWhat is 2+2?,Must answer 4,\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        assert result.scenarios[0].has_file_attachment is False

    def test_mixed_filepath_rows(self, validator):
        """Given rows where some have FilePath and some don't, then attachments are set correctly."""
        csv = (
            "Prompt,Judge-Criteria,FilePath\n"
            "What is 2+2?,Must answer 4,\n"
            "Analyze this PDF,Must summarize,documents/report.pdf\n"
            "What is the capital of France?,Must say Paris,\n"
        )
        result, yaml_out = validator.validate(csv)
        assert result.valid
        assert result.scenario_count == 3
        assert result.scenarios[0].has_file_attachment is False
        assert result.scenarios[1].has_file_attachment is True
        assert result.scenarios[2].has_file_attachment is False

    def test_filepath_included_in_yaml_output(self, validator):
        """Given a row with FilePath, then generated YAML includes file_attachment field."""
        csv = "Prompt,Judge-Criteria,FilePath\nAnalyze this PDF,Must summarize,documents/report.pdf\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        scenario = data["scenarios"][0]
        assert scenario["file_attachment"] == "documents/report.pdf"

    def test_no_filepath_omits_file_attachment_in_yaml(self, validator):
        """Given a row without FilePath, then generated YAML has no file_attachment field."""
        csv = "Prompt,Judge-Criteria,FilePath\nWhat is 2+2?,Must answer 4,\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        scenario = data["scenarios"][0]
        assert "file_attachment" not in scenario

    def test_no_filepath_column_still_works(self, validator):
        """Given CSV without FilePath column, then validation still works (backward compat)."""
        csv = "Prompt,Judge-Criteria\nWhat is 2+2?,Must answer 4\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        assert result.scenarios[0].has_file_attachment is False
        data = yaml.safe_load(yaml_out)
        assert "file_attachment" not in data["scenarios"][0]

    def test_filepath_column_case_insensitive(self, validator):
        """Given FilePath column with different casing, then it is still recognized."""
        csv = "prompt,judge-criteria,filepath\nAnalyze PDF,Must summarize,docs/file.pdf\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        assert result.scenarios[0].has_file_attachment is True


# ═══════════════════════════════════════════════════════════════
# 3. FILEPATH BOOLEAN FLAG SUPPORT (Y/Yes/true/1)
# ═══════════════════════════════════════════════════════════════


class TestCSVFilePathBooleanFlag:
    """Given FilePath column with Y/Yes/true flags, file attachment should be detected."""

    @pytest.mark.parametrize("flag", ["Y", "y", "Yes", "yes", "YES", "true", "True", "TRUE", "1"])
    def test_truthy_flag_marks_file_attachment(self, validator, flag):
        """Given a truthy flag value in FilePath, then has_file_attachment is True."""
        csv = f"Prompt,Judge-Criteria,FilePath\nAnalyze this,Must summarize,{flag}\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        assert result.scenarios[0].has_file_attachment is True

    @pytest.mark.parametrize("flag", ["Y", "y", "Yes", "yes", "true", "1"])
    def test_truthy_flag_uses_placeholder_in_yaml(self, validator, flag):
        """Given a truthy flag, then YAML gets 'upload-required' placeholder."""
        csv = f"Prompt,Judge-Criteria,FilePath\nAnalyze this,Must summarize,{flag}\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["file_attachment"] == "upload-required"

    def test_real_path_preserved_in_yaml(self, validator):
        """Given a real file path, then YAML keeps the actual path."""
        csv = "Prompt,Judge-Criteria,FilePath\nAnalyze this,Must summarize,documents/report.pdf\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["file_attachment"] == "documents/report.pdf"

    @pytest.mark.parametrize("flag", ["N", "n", "No", "no", "false", "False", "0"])
    def test_falsy_flag_means_no_attachment(self, validator, flag):
        """Given a falsy flag value in FilePath, then has_file_attachment is False."""
        csv = f"Prompt,Judge-Criteria,FilePath\nWhat is 2+2?,Must answer 4,{flag}\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        assert result.scenarios[0].has_file_attachment is False
        data = yaml.safe_load(yaml_out)
        assert "file_attachment" not in data["scenarios"][0]

    def test_mixed_flags_and_paths(self, validator):
        """Given a mix of Y flags, paths, and empty values, then each is handled correctly."""
        csv = (
            "Prompt,Judge-Criteria,FilePath\n"
            "Q1,Criteria 1,\n"
            "Q2,Criteria 2,Y\n"
            "Q3,Criteria 3,documents/file.pdf\n"
            "Q4,Criteria 4,N\n"
        )
        result, yaml_out = validator.validate(csv)
        assert result.valid
        assert result.scenario_count == 4
        assert result.scenarios[0].has_file_attachment is False
        assert result.scenarios[1].has_file_attachment is True
        assert result.scenarios[2].has_file_attachment is True
        assert result.scenarios[3].has_file_attachment is False

        data = yaml.safe_load(yaml_out)
        assert "file_attachment" not in data["scenarios"][0]
        assert data["scenarios"][1]["file_attachment"] == "upload-required"
        assert data["scenarios"][2]["file_attachment"] == "documents/file.pdf"
        assert "file_attachment" not in data["scenarios"][3]


# ═══════════════════════════════════════════════════════════════
# 4. MULTIPLE JUDGE-CRITERIA COLUMNS
# ═══════════════════════════════════════════════════════════════


class TestCSVMultipleCriteriaColumns:
    """Given CSV with one or more Judge-Criteria columns, criteria should be collected into a list."""

    def test_single_judge_criteria_column_still_works(self, validator):
        """
        Given a CSV with the original 'Judge-Criteria' column (no number suffix),
        When the CSV is validated,
        Then judge_criteria is a list with that single criterion.
        """
        csv_content = "Prompt,Judge-Criteria\nWhat is 2+2?,Q must answer 4\n"
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["judge_criteria"] == ["Q must answer 4"]

    def test_numbered_criteria_columns(self, validator):
        """
        Given a CSV with Judge-Criteria-1 and Judge-Criteria-2 both populated,
        When the CSV is validated,
        Then judge_criteria contains both criteria in order.
        """
        csv_content = (
            "Prompt,Judge-Criteria-1,Judge-Criteria-2\n"
            "What is 2+2?,Q must answer 4,Q must show work\n"
        )
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["judge_criteria"] == [
            "Q must answer 4",
            "Q must show work",
        ]

    def test_three_criteria_columns_with_some_empty(self, validator):
        """
        Given a CSV with Judge-Criteria-1, Judge-Criteria-2, Judge-Criteria-3
            where only the 1st and 3rd are filled,
        When the CSV is validated,
        Then judge_criteria contains only the non-empty criteria (2 items).
        """
        csv_content = (
            "Prompt,Judge-Criteria-1,Judge-Criteria-2,Judge-Criteria-3\n"
            "What is 2+2?,Q must answer 4,,Q must be concise\n"
        )
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        criteria = data["scenarios"][0]["judge_criteria"]
        assert len(criteria) == 2
        assert "Q must answer 4" in criteria
        assert "Q must be concise" in criteria

    def test_all_criteria_empty_returns_error(self, validator):
        """
        Given a CSV with Judge-Criteria-1 and Judge-Criteria-2 both empty,
        When the CSV is validated,
        Then validation fails with an error about empty criteria.
        """
        csv_content = (
            "Prompt,Judge-Criteria-1,Judge-Criteria-2\n"
            "What is 2+2?,,\n"
        )
        result, yaml_out = validator.validate(csv_content)
        assert not result.valid
        assert any(
            "judge-criteria" in e.message.lower() and "empty" in e.message.lower()
            for e in result.errors
        )

    def test_criteria_whitespace_stripped(self, validator):
        """
        Given a criteria value with leading/trailing whitespace,
        When the CSV is validated,
        Then the criteria value is stripped.
        """
        csv_content = (
            "Prompt,Judge-Criteria\n"
            "What is 2+2?,  Q must do X  \n"
        )
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["judge_criteria"] == ["Q must do X"]

    def test_mixed_numbered_and_unnumbered(self, validator):
        """
        Given a CSV with both 'Judge-Criteria' and 'Judge-Criteria-1' columns,
        When the CSV is validated,
        Then both criteria are collected into judge_criteria list.
        """
        csv_content = (
            "Prompt,Judge-Criteria,Judge-Criteria-1\n"
            "What is 2+2?,Q must answer 4,Q must be polite\n"
        )
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        criteria = data["scenarios"][0]["judge_criteria"]
        assert len(criteria) == 2
        assert "Q must answer 4" in criteria
        assert "Q must be polite" in criteria

    def test_criteria_in_yaml_output(self, validator):
        """
        Given a CSV with multiple criteria columns,
        When the CSV is validated,
        Then the YAML output has judge_criteria as a list with all non-empty values.
        """
        csv_content = (
            "Prompt,Judge-Criteria-1,Judge-Criteria-2,Judge-Criteria-3\n"
            "Explain gravity,Q must mention Newton,Q must mention mass,\n"
        )
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        criteria = data["scenarios"][0]["judge_criteria"]
        assert isinstance(criteria, list)
        assert len(criteria) == 2
        assert criteria[0] == "Q must mention Newton"
        assert criteria[1] == "Q must mention mass"

    def test_case_insensitive_criteria_columns(self, validator):
        """
        Given criteria columns with mixed casing like 'JUDGE-CRITERIA-1' and 'judge-criteria-2',
        When the CSV is validated,
        Then both are recognized and collected.
        """
        csv_content = (
            "Prompt,JUDGE-CRITERIA-1,judge-criteria-2\n"
            "What is 2+2?,Q must answer 4,Q must show steps\n"
        )
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        criteria = data["scenarios"][0]["judge_criteria"]
        assert len(criteria) == 2
        assert "Q must answer 4" in criteria
        assert "Q must show steps" in criteria


# ═══════════════════════════════════════════════════════════════
# 5. EXPECTED-TOOL COLUMN
# ═══════════════════════════════════════════════════════════════


class TestCSVExpectedToolColumn:
    """Given CSV with an optional Expected-Tool column, tool_checkers should be populated."""

    def test_expected_tool_sets_tool_checkers(self, validator):
        """
        Given a CSV with Expected-Tool column containing a single tool name,
        When the CSV is validated,
        Then tool_checkers contains that tool name.
        """
        csv_content = (
            "Prompt,Judge-Criteria,Expected-Tool\n"
            "Get AAPL price,Q must return price,get_stock_quote\n"
        )
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["tool_checkers"] == ["get_stock_quote"]

    def test_multiple_tools_comma_separated(self, validator):
        """
        Given a CSV with Expected-Tool containing comma-separated tool names,
        When the CSV is validated,
        Then tool_checkers contains all tool names as separate list items.
        """
        csv_content = (
            "Prompt,Judge-Criteria,Expected-Tool\n"
            "Get AAPL info,Q must return data,\"get_stock_quote, search_securities\"\n"
        )
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["tool_checkers"] == [
            "get_stock_quote",
            "search_securities",
        ]

    def test_empty_expected_tool_produces_empty_list(self, validator):
        """
        Given a CSV with Expected-Tool column but the cell is empty,
        When the CSV is validated,
        Then tool_checkers is an empty list.
        """
        csv_content = (
            "Prompt,Judge-Criteria,Expected-Tool\n"
            "What is 2+2?,Q must answer 4,\n"
        )
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["tool_checkers"] == []

    def test_no_expected_tool_column_backward_compat(self, validator):
        """
        Given a CSV without the Expected-Tool column,
        When the CSV is validated,
        Then tool_checkers defaults to an empty list (backward compatibility).
        """
        csv_content = "Prompt,Judge-Criteria\nWhat is 2+2?,Q must answer 4\n"
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["tool_checkers"] == []

    def test_tool_names_whitespace_stripped(self, validator):
        """
        Given Expected-Tool values with extra whitespace around tool names,
        When the CSV is validated,
        Then each tool name is trimmed.
        """
        csv_content = (
            "Prompt,Judge-Criteria,Expected-Tool\n"
            "Get AAPL info,Q must return data,\" get_stock_quote , search_securities \"\n"
        )
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["tool_checkers"] == [
            "get_stock_quote",
            "search_securities",
        ]

    def test_expected_tool_in_yaml_output(self, validator):
        """
        Given a CSV with Expected-Tool populated,
        When the CSV is validated,
        Then the YAML dict has tool_checkers with the correct tool names.
        """
        csv_content = (
            "Prompt,Judge-Criteria,Expected-Tool\n"
            "Get AAPL price,Q must return price,get_stock_quote\n"
        )
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        scenario = data["scenarios"][0]
        assert "tool_checkers" in scenario
        assert scenario["tool_checkers"] == ["get_stock_quote"]

    def test_case_insensitive_column_name(self, validator):
        """
        Given Expected-Tool column with mixed casing like 'EXPECTED-TOOL' or 'Expected-tool',
        When the CSV is validated,
        Then the column is still recognized.
        """
        csv_content = (
            "Prompt,Judge-Criteria,EXPECTED-TOOL\n"
            "Get AAPL price,Q must return price,get_stock_quote\n"
        )
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["tool_checkers"] == ["get_stock_quote"]


# ═══════════════════════════════════════════════════════════════
# 6. FULL FORMAT BACKWARD COMPATIBILITY
# ═══════════════════════════════════════════════════════════════


class TestCSVFullFormatBackwardCompat:
    """Given CSVs in old or new format, backward compatibility is maintained."""

    def test_minimal_csv_still_works(self, validator):
        """
        Given a CSV with only Prompt and Judge-Criteria (no new columns),
        When the CSV is validated,
        Then it works exactly as before with judge_criteria list and empty tool_checkers.
        """
        csv_content = "Prompt,Judge-Criteria\nWhat is 2+2?,Q must answer 4\n"
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        assert result.scenario_count == 1
        data = yaml.safe_load(yaml_out)
        scenario = data["scenarios"][0]
        assert scenario["judge_criteria"] == ["Q must answer 4"]
        assert scenario["tool_checkers"] == []
        assert scenario["user_query"] == "What is 2+2?"

    def test_all_columns_together(self, validator):
        """
        Given a CSV with Prompt, Judge-Criteria-1, Judge-Criteria-2, Expected-Tool,
            and FilePath all populated,
        When the CSV is validated,
        Then everything is parsed correctly into the scenario dict.
        """
        csv_content = (
            "Prompt,Judge-Criteria-1,Judge-Criteria-2,Expected-Tool,FilePath\n"
            "Analyze report,Q must summarize,Q must identify risks,"
            "\"get_document, analyze_text\",documents/report.pdf\n"
        )
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        assert result.scenario_count == 1

        data = yaml.safe_load(yaml_out)
        scenario = data["scenarios"][0]
        assert scenario["user_query"] == "Analyze report"
        assert scenario["judge_criteria"] == [
            "Q must summarize",
            "Q must identify risks",
        ]
        assert scenario["tool_checkers"] == ["get_document", "analyze_text"]
        assert scenario["file_attachment"] == "documents/report.pdf"

    def test_scenario_summary_populated(self, validator):
        """
        Given a CSV with enhanced format columns,
        When the CSV is validated,
        Then ScenarioSummary objects have correct name and has_file_attachment.
        """
        csv_content = (
            "Prompt,Judge-Criteria-1,Judge-Criteria-2,Expected-Tool,FilePath\n"
            "Analyze report,Q must summarize,Q must identify risks,"
            "get_document,documents/report.pdf\n"
            "Simple question,Q must answer,,get_info,\n"
        )
        result, yaml_out = validator.validate(csv_content)
        assert result.valid
        assert result.scenario_count == 2
        assert len(result.scenarios) == 2

        # First scenario has file attachment
        assert result.scenarios[0].name == "Analyze report"
        assert result.scenarios[0].has_file_attachment is True

        # Second scenario has no file attachment
        assert result.scenarios[1].name == "Simple question"
        assert result.scenarios[1].has_file_attachment is False


# ═══════════════════════════════════════════════════════════════
# 7. MAX-TURNS COLUMN
# ═══════════════════════════════════════════════════════════════


class TestCSVMaxTurnsColumn:
    """Given CSV with optional Max-Turns column, max_turns should be parsed correctly."""

    def test_max_turns_sets_value(self, validator):
        """Given a row with Max-Turns=6, then scenario max_turns is 6."""
        csv = "Prompt,Judge-Criteria,Max-Turns\nSchedule meeting,Q must confirm,6\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["max_turns"] == 6
        assert result.scenarios[0].max_turns == 6

    def test_max_turns_default_is_2(self, validator):
        """Given a row without Max-Turns column, then max_turns defaults to 2."""
        csv = "Prompt,Judge-Criteria\nWhat is 2+2?,Q must answer 4\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["max_turns"] == 2
        assert result.scenarios[0].max_turns == 2

    def test_max_turns_empty_cell_uses_default(self, validator):
        """Given Max-Turns column with empty cell, then max_turns defaults to 2."""
        csv = "Prompt,Judge-Criteria,Max-Turns\nWhat is 2+2?,Q must answer 4,\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["max_turns"] == 2

    def test_max_turns_invalid_value_warns(self, validator):
        """Given invalid Max-Turns value, then a warning is generated and default is used."""
        csv = "Prompt,Judge-Criteria,Max-Turns\nWhat is 2+2?,Q must answer 4,abc\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        assert len(result.warnings) == 1
        assert "max-turns" in result.warnings[0].message.lower()
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["max_turns"] == 2

    def test_max_turns_less_than_1_uses_default(self, validator):
        """Given Max-Turns=0 or negative, then default of 2 is used."""
        csv = "Prompt,Judge-Criteria,Max-Turns\nWhat is 2+2?,Q must answer 4,0\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["max_turns"] == 2

    def test_max_turns_case_insensitive(self, validator):
        """Given Max-Turns column with different casing, then it is recognized."""
        csv = "Prompt,Judge-Criteria,MAX-TURNS\nWhat is 2+2?,Q must answer 4,5\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["max_turns"] == 5

    def test_mixed_max_turns_values(self, validator):
        """Given rows with different Max-Turns values, each is set correctly."""
        csv = (
            "Prompt,Judge-Criteria,Max-Turns\n"
            "Q1,Criteria 1,2\n"
            "Q2,Criteria 2,8\n"
            "Q3,Criteria 3,\n"
        )
        result, yaml_out = validator.validate(csv)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert data["scenarios"][0]["max_turns"] == 2
        assert data["scenarios"][1]["max_turns"] == 8
        assert data["scenarios"][2]["max_turns"] == 2  # default


# ═══════════════════════════════════════════════════════════════
# 8. UNSCRIPTED COLUMN
# ═══════════════════════════════════════════════════════════════


class TestCSVUnscriptedColumn:
    """Given CSV with optional Unscripted column, unscripted scenarios should be generated."""

    @pytest.mark.parametrize("flag", ["Y", "y", "Yes", "yes", "true", "True", "1"])
    def test_unscripted_truthy_creates_unscripted_scenario(self, validator, flag):
        """Given Unscripted=Y, then scenario has unscripted=True, user_goal, and no user_query."""
        csv = f"Prompt,Judge-Criteria,Unscripted,Max-Turns\nSchedule a meeting with John,Q must confirm,{flag},6\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        scenario = data["scenarios"][0]
        assert scenario["unscripted"] is True
        assert scenario["description"] == "Schedule a meeting with John"
        assert scenario["user_goal"] == "Schedule a meeting with John"
        assert "user_query" not in scenario
        assert scenario["max_turns"] == 6
        assert result.scenarios[0].is_unscripted is True

    def test_unscripted_false_creates_scripted_scenario(self, validator):
        """Given Unscripted column with empty/falsy value, then scenario is scripted."""
        csv = "Prompt,Judge-Criteria,Unscripted\nWhat is 2+2?,Q must answer 4,\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        scenario = data["scenarios"][0]
        assert "unscripted" not in scenario
        assert scenario["user_query"] == "What is 2+2?"
        assert result.scenarios[0].is_unscripted is False

    def test_no_unscripted_column_backward_compat(self, validator):
        """Given CSV without Unscripted column, then all scenarios are scripted."""
        csv = "Prompt,Judge-Criteria\nWhat is 2+2?,Q must answer 4\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert "unscripted" not in data["scenarios"][0]
        assert data["scenarios"][0]["user_query"] == "What is 2+2?"
        assert result.scenarios[0].is_unscripted is False

    def test_unscripted_scenario_name_truncated(self, validator):
        """Given an unscripted scenario with a long prompt, name is truncated to 100 chars."""
        long_prompt = "A" * 150
        csv = f"Prompt,Judge-Criteria,Unscripted\n{long_prompt},Q must respond,Y\n"
        result, yaml_out = validator.validate(csv)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        assert len(data["scenarios"][0]["name"]) == 100
        assert data["scenarios"][0]["description"] == long_prompt

    def test_mixed_scripted_and_unscripted(self, validator):
        """Given rows with mixed scripted and unscripted, each is handled correctly."""
        csv = (
            "Prompt,Judge-Criteria,Unscripted,Max-Turns\n"
            "What is 2+2?,Q must answer 4,,2\n"
            "Schedule a meeting with John,Q must confirm,Y,6\n"
            "Show me news,Q must show news,,2\n"
        )
        result, yaml_out = validator.validate(csv)
        assert result.valid
        assert result.scenario_count == 3
        data = yaml.safe_load(yaml_out)

        # First: scripted
        assert data["scenarios"][0]["user_query"] == "What is 2+2?"
        assert "unscripted" not in data["scenarios"][0]
        assert result.scenarios[0].is_unscripted is False

        # Second: unscripted
        assert data["scenarios"][1]["description"] == "Schedule a meeting with John"
        assert data["scenarios"][1]["unscripted"] is True
        assert data["scenarios"][1]["max_turns"] == 6
        assert "user_query" not in data["scenarios"][1]
        assert result.scenarios[1].is_unscripted is True

        # Third: scripted
        assert data["scenarios"][2]["user_query"] == "Show me news"
        assert "unscripted" not in data["scenarios"][2]
        assert result.scenarios[2].is_unscripted is False

    def test_all_enhanced_columns_together(self, validator):
        """Given a CSV with all enhanced columns, everything is parsed correctly."""
        csv = (
            "Prompt,Judge-Criteria-1,Judge-Criteria-2,Expected-Tool,FilePath,Max-Turns,Unscripted\n"
            "Schedule meeting with John from Vanguard,Q must search contacts,Q must confirm scheduled,"
            "search_contacts,documents/brief.pdf,8,Y\n"
        )
        result, yaml_out = validator.validate(csv)
        assert result.valid
        data = yaml.safe_load(yaml_out)
        scenario = data["scenarios"][0]
        assert scenario["unscripted"] is True
        assert scenario["description"] == "Schedule meeting with John from Vanguard"
        assert "user_query" not in scenario
        assert scenario["max_turns"] == 8
        assert scenario["judge_criteria"] == ["Q must search contacts", "Q must confirm scheduled"]
        assert scenario["tool_checkers"] == ["search_contacts"]
        assert scenario["file_attachment"] == "documents/brief.pdf"
        assert result.scenarios[0].is_unscripted is True
        assert result.scenarios[0].max_turns == 8
        assert result.scenarios[0].has_file_attachment is True
