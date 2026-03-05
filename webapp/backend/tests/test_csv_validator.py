"""
Tests for CSV Scenario File Validator.

Covers:
  1. Basic validation (required columns, empty file, no data rows)
  2. Row-level validation (empty prompt, empty criteria)
  3. FilePath column support (optional file attachment column)
  4. YAML conversion output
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
