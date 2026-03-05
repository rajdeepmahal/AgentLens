"""
CSV Scenario File Validator

Parses CSV files with Prompt and Judge-Criteria columns,
auto-generates full scenario objects with sensible defaults,
and converts to YAML format for the test executor.
"""
import csv
import io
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


class CSVValidator:
    """
    Validates CSV scenario files and converts them to YAML.

    Expects two columns: Prompt and Judge-Criteria (case-insensitive).
    Generates full scenario dicts with defaults for all technical fields.
    """

    REQUIRED_COLUMNS = {"prompt", "judge-criteria"}
    OPTIONAL_COLUMNS = {"filepath"}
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
        missing = self.REQUIRED_COLUMNS - set(col_map.keys())
        if missing:
            errors.append(ValidationError(
                scenario_index=-1,
                message=f"CSV is missing required columns: {', '.join(sorted(missing))}. "
                        f"Found columns: {', '.join(fieldnames)}",
            ))
            return ValidationResult(valid=False, errors=errors), ""

        prompt_col = col_map["prompt"]
        criteria_col = col_map["judge-criteria"]
        filepath_col = col_map.get("filepath")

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
            criteria = (row.get(criteria_col) or "").strip()
            filepath_raw = (row.get(filepath_col) or "").strip() if filepath_col else ""
            # Treat Y/Yes/true/1 as a boolean flag; anything else is a real path
            needs_file = filepath_raw.lower() in self._TRUTHY_VALUES or (
                bool(filepath_raw) and filepath_raw.lower() not in {"n", "no", "false", "0", ""}
            )

            if not prompt:
                errors.append(ValidationError(
                    scenario_index=index,
                    message=f"Row {index + 1}: Prompt column is empty",
                ))
                continue

            if not criteria:
                errors.append(ValidationError(
                    scenario_index=index,
                    message=f"Row {index + 1}: Judge-Criteria column is empty",
                ))
                continue

            testrail_id = _TESTRAIL_ID_START + index

            scenario_dict = {
                "testrail_id": testrail_id,
                "name": prompt,
                "description": prompt,
                "markers": ["full"],
                "user_query": prompt,
                "tool_checkers": [],
                "judge_criteria": [criteria],
                "max_turns": 2,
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
                max_turns=2,
                is_unscripted=False,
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
