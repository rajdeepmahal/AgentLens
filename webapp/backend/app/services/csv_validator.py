"""
CSV Scenario File Validator

Parses CSV files with Prompt and Judge-Criteria columns,
auto-generates full scenario objects with sensible defaults,
and converts to YAML format for the test executor.

Supports multiple judge-criteria columns (Judge-Criteria-1, Judge-Criteria-2, etc.)
and optional columns: Expected-Tool (tool checker assertions), FilePath (file attachments),
Max-Turns (conversation turn limit), and Unscripted (UserSimulatorAgent-driven scenarios).
"""
import csv
import io
import re
from typing import List, Tuple

import yaml

from app.schemas.scenarios import (
    ValidationResult,
    ValidationError,
    ValidationWarning,
    ScenarioSummary,
)

# High range to avoid collisions with real testrail IDs
_TESTRAIL_ID_START = 90_000_001

# Matches column names like "judge-criteria", "judge-criteria-1",
# "judgecriteria", "judgecriteria2", etc. (case-insensitive)
_CRITERIA_COL_RE = re.compile(r"^judge-?criteria(?:[- ]?\d+)?$", re.IGNORECASE)


class CSVValidator:
    """
    Validates CSV scenario files and converts them to YAML.

    Expects columns: Prompt and at least one Judge-Criteria column
    (case-insensitive). Supports multiple criteria columns like
    Judge-Criteria-1, Judge-Criteria-2, etc.
    Generates full scenario dicts with defaults for all technical fields.
    """

    OPTIONAL_COLUMNS = {"filepath", "expected-tool", "max-turns", "unscripted"}
    # Values in the FilePath column that mean "this scenario needs a file upload"
    _TRUTHY_VALUES = {"y", "yes", "true", "1"}

    def validate(self, content: str) -> Tuple[ValidationResult, str]:
        """
        Validate CSV content and return validation results plus generated YAML.

        Args:
            content: Raw CSV file content as string

        Returns:
            Tuple of (ValidationResult, yaml_string).
            yaml_string is empty if validation fails.
        """
        errors: List[ValidationError] = []
        warnings: List[ValidationWarning] = []
        scenarios: List[ScenarioSummary] = []

        # Check for empty content
        if not content or not content.strip():
            errors.append(ValidationError(
                scenario_index=-1,
                message="CSV file is empty",
            ))
            return ValidationResult(valid=False, errors=errors), ""

        # Parse CSV
        try:
            reader = csv.DictReader(io.StringIO(content))
            fieldnames = reader.fieldnames
        except Exception as e:
            errors.append(ValidationError(
                scenario_index=-1,
                message=f"Failed to parse CSV: {str(e)}",
            ))
            return ValidationResult(valid=False, errors=errors), ""

        # Validate columns exist
        if not fieldnames:
            errors.append(ValidationError(
                scenario_index=-1,
                message="CSV file has no header row",
            ))
            return ValidationResult(valid=False, errors=errors), ""

        # Build case-insensitive column mapping
        col_map = {col.strip().lower(): col for col in fieldnames}

        # Check for required "prompt" column
        if "prompt" not in col_map:
            errors.append(ValidationError(
                scenario_index=-1,
                message=f"CSV is missing required columns: prompt. "
                        f"Found columns: {', '.join(fieldnames)}",
            ))
            return ValidationResult(valid=False, errors=errors), ""

        # Find ALL judge-criteria columns (supports Judge-Criteria,
        # Judge-Criteria-1, JudgeCriteria2, etc.)
        criteria_cols: List[str] = []
        for lower_name, original_name in col_map.items():
            if _CRITERIA_COL_RE.match(lower_name):
                criteria_cols.append(original_name)

        if not criteria_cols:
            errors.append(ValidationError(
                scenario_index=-1,
                message=f"CSV is missing required columns: judge-criteria. "
                        f"Found columns: {', '.join(fieldnames)}",
            ))
            return ValidationResult(valid=False, errors=errors), ""

        prompt_col = col_map["prompt"]
        filepath_col = col_map.get("filepath")
        expected_tool_col = col_map.get("expected-tool")
        max_turns_col = col_map.get("max-turns")
        unscripted_col = col_map.get("unscripted")

        # Parse rows
        rows = list(reader)
        if len(rows) == 0:
            errors.append(ValidationError(
                scenario_index=-1,
                message="CSV file has no data rows (only a header)",
            ))
            return ValidationResult(valid=False, errors=errors), ""

        scenario_dicts = []
        for index, row in enumerate(rows):
            prompt = (row.get(prompt_col) or "").strip()

            # Collect non-empty criteria from ALL criteria columns
            judge_criteria: List[str] = []
            for cc in criteria_cols:
                val = (row.get(cc) or "").strip()
                if val:
                    judge_criteria.append(val)

            filepath_raw = (row.get(filepath_col) or "").strip() if filepath_col else ""
            # Treat Y/Yes/true/1 as a boolean flag; anything else is a real path
            needs_file = filepath_raw.lower() in self._TRUTHY_VALUES or (
                bool(filepath_raw) and filepath_raw.lower() not in {"n", "no", "false", "0", ""}
            )

            # Parse expected-tool column into tool_checkers list
            tool_checkers: List[str] = []
            if expected_tool_col:
                raw_tools = (row.get(expected_tool_col) or "").strip()
                if raw_tools:
                    tool_checkers = [
                        t.strip() for t in raw_tools.split(",") if t.strip()
                    ]

            # Parse max-turns column (default: 2)
            max_turns = 2
            if max_turns_col:
                raw_turns = (row.get(max_turns_col) or "").strip()
                if raw_turns:
                    try:
                        max_turns = int(raw_turns)
                        if max_turns < 1:
                            max_turns = 2
                    except ValueError:
                        warnings.append(ValidationWarning(
                            scenario_index=index,
                            message=f"Row {index + 1}: Invalid Max-Turns value '{raw_turns}', using default 2",
                        ))

            # Parse unscripted column (default: False)
            is_unscripted = False
            if unscripted_col:
                raw_unscripted = (row.get(unscripted_col) or "").strip().lower()
                is_unscripted = raw_unscripted in self._TRUTHY_VALUES

            if not prompt:
                errors.append(ValidationError(
                    scenario_index=index,
                    message=f"Row {index + 1}: Prompt column is empty",
                ))
                continue

            if not judge_criteria:
                errors.append(ValidationError(
                    scenario_index=index,
                    message=f"Row {index + 1}: Judge-Criteria column is empty",
                ))
                continue

            testrail_id = _TESTRAIL_ID_START + index

            # For unscripted scenarios, the prompt becomes the description/user_goal
            # and the UserSimulatorAgent drives the conversation autonomously.
            # user_goal is passed as the system_prompt for the UserSimulatorAgent.
            if is_unscripted:
                scenario_dict = {
                    "testrail_id": testrail_id,
                    "name": prompt[:100],
                    "description": prompt,
                    "user_goal": prompt,
                    "markers": ["full"],
                    "unscripted": True,
                    "tool_checkers": tool_checkers,
                    "judge_criteria": judge_criteria,
                    "max_turns": max_turns,
                }
            else:
                scenario_dict = {
                    "testrail_id": testrail_id,
                    "name": prompt,
                    "description": prompt,
                    "markers": ["full"],
                    "user_query": prompt,
                    "tool_checkers": tool_checkers,
                    "judge_criteria": judge_criteria,
                    "max_turns": max_turns,
                }

            if needs_file:
                # Use the raw value if it looks like a path, otherwise use a
                # placeholder — the webapp UI will prompt the user to upload
                # the actual file which overrides this at runtime.
                is_flag = filepath_raw.lower() in self._TRUTHY_VALUES
                scenario_dict["file_attachment"] = "upload-required" if is_flag else filepath_raw

            scenario_dicts.append(scenario_dict)

            scenarios.append(ScenarioSummary(
                testrail_id=testrail_id,
                name=prompt,
                description=prompt[:200],
                markers=["full"],
                max_turns=max_turns,
                is_unscripted=is_unscripted,
                has_file_attachment=needs_file,
            ))

        if errors:
            return ValidationResult(
                valid=False,
                errors=errors,
                warnings=warnings,
            ), ""

        # Convert to YAML
        yaml_content = yaml.dump(
            {"scenarios": scenario_dicts},
            default_flow_style=False,
            allow_unicode=True,
            sort_keys=False,
        )

        return ValidationResult(
            valid=True,
            scenario_count=len(scenarios),
            errors=errors,
            warnings=warnings,
            scenarios=scenarios,
        ), yaml_content


# Singleton instance
csv_validator = CSVValidator()
