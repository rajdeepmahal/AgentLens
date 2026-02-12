"""
YAML Scenario File Validator

Validates uploaded scenario YAML files against the expected schema.
Provides detailed error messages with line numbers where possible.
"""
import re
from typing import List, Tuple, Optional, Any
import yaml

from app.schemas.scenarios import (
    ValidationResult,
    ValidationError,
    ValidationWarning,
    ScenarioSummary,
)


class YAMLValidator:
    """
    Validates scenario YAML files.
    
    Performs structural validation, field type checking, and semantic validation
    to ensure uploaded files can be executed by the test framework.
    """
    
    REQUIRED_FIELDS = [
        "testrail_id",
        "name", 
        "description",
        "markers",
        "tool_checkers",
        "judge_criteria",
        "max_turns",
    ]
    
    def validate(self, content: str) -> ValidationResult:
        """
        Validate YAML content and return detailed results.
        
        Args:
            content: Raw YAML file content as string
            
        Returns:
            ValidationResult with errors, warnings, and parsed scenarios
        """
        errors: List[ValidationError] = []
        warnings: List[ValidationWarning] = []
        scenarios: List[ScenarioSummary] = []
        
        # Check for empty content
        if not content or not content.strip():
            errors.append(ValidationError(
                scenario_index=-1,
                message="File is empty",
            ))
            return ValidationResult(valid=False, errors=errors)
        
        # Parse YAML
        try:
            data = yaml.safe_load(content)
        except yaml.YAMLError as e:
            line_num = getattr(e, 'problem_mark', None)
            line_number = line_num.line + 1 if line_num else None
            errors.append(ValidationError(
                scenario_index=-1,
                message=f"Invalid YAML syntax: {str(e)}",
                line_number=line_number,
            ))
            return ValidationResult(valid=False, errors=errors)
        
        # Check for None result (empty YAML)
        if data is None:
            errors.append(ValidationError(
                scenario_index=-1,
                message="File contains no valid YAML content",
            ))
            return ValidationResult(valid=False, errors=errors)
        
        # Check for root "scenarios" key
        if not isinstance(data, dict):
            errors.append(ValidationError(
                scenario_index=-1,
                message="YAML must be a dictionary with a 'scenarios' key",
            ))
            return ValidationResult(valid=False, errors=errors)
        
        if "scenarios" not in data:
            errors.append(ValidationError(
                scenario_index=-1,
                message="Missing required 'scenarios' key at root level",
            ))
            return ValidationResult(valid=False, errors=errors)
        
        # Check scenarios is a list
        scenarios_data = data["scenarios"]
        if not isinstance(scenarios_data, list):
            errors.append(ValidationError(
                scenario_index=-1,
                message="'scenarios' must be a list/array",
            ))
            return ValidationResult(valid=False, errors=errors)
        
        # Check for empty scenarios list
        if len(scenarios_data) == 0:
            errors.append(ValidationError(
                scenario_index=-1,
                message="'scenarios' list cannot be empty - at least one scenario is required",
            ))
            return ValidationResult(valid=False, errors=errors)
        
        # Track testrail_ids for duplicate detection
        seen_testrail_ids: dict[int, int] = {}  # testrail_id -> first index
        
        # Validate each scenario
        for index, scenario in enumerate(scenarios_data):
            scenario_errors, scenario_warnings, summary = self._validate_scenario(
                scenario, index, content
            )
            errors.extend(scenario_errors)
            warnings.extend(scenario_warnings)
            
            if summary:
                scenarios.append(summary)
                
                # Check for duplicate testrail_id
                if summary.testrail_id in seen_testrail_ids:
                    first_index = seen_testrail_ids[summary.testrail_id]
                    warnings.append(ValidationWarning(
                        scenario_index=index,
                        scenario_name=summary.name,
                        message=f"Duplicate testrail_id {summary.testrail_id} (first seen at index {first_index})",
                    ))
                else:
                    seen_testrail_ids[summary.testrail_id] = index
        
        return ValidationResult(
            valid=len(errors) == 0,
            scenario_count=len(scenarios),
            errors=errors,
            warnings=warnings,
            scenarios=scenarios,
        )
    
    def _validate_scenario(
        self,
        scenario: Any,
        index: int,
        raw_content: str,
    ) -> Tuple[List[ValidationError], List[ValidationWarning], Optional[ScenarioSummary]]:
        """
        Validate a single scenario definition.
        
        Returns:
            Tuple of (errors, warnings, summary or None if invalid)
        """
        errors: List[ValidationError] = []
        warnings: List[ValidationWarning] = []
        
        # Check scenario is a dict
        if not isinstance(scenario, dict):
            errors.append(ValidationError(
                scenario_index=index,
                message=f"Scenario at index {index} must be a dictionary, got {type(scenario).__name__}",
            ))
            return errors, warnings, None
        
        scenario_name = scenario.get("name", "UNNAMED")
        
        # Check required fields
        missing_fields = [f for f in self.REQUIRED_FIELDS if f not in scenario]
        if missing_fields:
            errors.append(ValidationError(
                scenario_index=index,
                scenario_name=scenario_name,
                message=f"Missing required fields: {', '.join(missing_fields)}",
            ))
            # Continue validation to catch more errors
        
        # Validate testrail_id
        if "testrail_id" in scenario:
            testrail_id = scenario["testrail_id"]
            if not isinstance(testrail_id, int):
                errors.append(ValidationError(
                    scenario_index=index,
                    scenario_name=scenario_name,
                    field="testrail_id",
                    message=f"testrail_id must be an integer, got {type(testrail_id).__name__}",
                ))
            elif testrail_id < 1:
                errors.append(ValidationError(
                    scenario_index=index,
                    scenario_name=scenario_name,
                    field="testrail_id",
                    message=f"testrail_id must be a positive integer, got {testrail_id}",
                ))
        
        # Validate name
        if "name" in scenario:
            name = scenario["name"]
            if not isinstance(name, str) or not name.strip():
                errors.append(ValidationError(
                    scenario_index=index,
                    scenario_name=scenario_name,
                    field="name",
                    message="name must be a non-empty string",
                ))
        
        # Validate description
        if "description" in scenario:
            desc = scenario["description"]
            if not isinstance(desc, str) or not str(desc).strip():
                errors.append(ValidationError(
                    scenario_index=index,
                    scenario_name=scenario_name,
                    field="description",
                    message="description must be a non-empty string",
                ))
        
        # Validate markers
        if "markers" in scenario:
            markers = scenario["markers"]
            if not isinstance(markers, list):
                errors.append(ValidationError(
                    scenario_index=index,
                    scenario_name=scenario_name,
                    field="markers",
                    message=f"markers must be a list, got {type(markers).__name__}",
                ))
            elif len(markers) == 0:
                errors.append(ValidationError(
                    scenario_index=index,
                    scenario_name=scenario_name,
                    field="markers",
                    message="markers must have at least 1 marker",
                ))
        
        # Validate tool_checkers
        if "tool_checkers" in scenario:
            tool_checkers = scenario["tool_checkers"]
            if not isinstance(tool_checkers, list):
                errors.append(ValidationError(
                    scenario_index=index,
                    scenario_name=scenario_name,
                    field="tool_checkers",
                    message=f"tool_checkers must be a list, got {type(tool_checkers).__name__}",
                ))
        
        # Validate judge_criteria
        if "judge_criteria" in scenario:
            criteria = scenario["judge_criteria"]
            if not isinstance(criteria, list):
                errors.append(ValidationError(
                    scenario_index=index,
                    scenario_name=scenario_name,
                    field="judge_criteria",
                    message=f"judge_criteria must be a list, got {type(criteria).__name__}",
                ))
            elif len(criteria) == 0:
                errors.append(ValidationError(
                    scenario_index=index,
                    scenario_name=scenario_name,
                    field="judge_criteria",
                    message="judge_criteria must have at least 1 criterion",
                ))
        
        # Validate max_turns
        if "max_turns" in scenario:
            max_turns = scenario["max_turns"]
            if not isinstance(max_turns, int):
                errors.append(ValidationError(
                    scenario_index=index,
                    scenario_name=scenario_name,
                    field="max_turns",
                    message=f"max_turns must be an integer, got {type(max_turns).__name__}",
                ))
            elif max_turns < 1:
                errors.append(ValidationError(
                    scenario_index=index,
                    scenario_name=scenario_name,
                    field="max_turns",
                    message=f"max_turns must be a positive integer, got {max_turns}",
                ))
        
        # Validate query fields (at least one required unless unscripted)
        is_unscripted = scenario.get("unscripted", False)
        has_user_query = "user_query" in scenario
        has_user_queries = "user_queries" in scenario
        has_user_goal = "user_goal" in scenario
        
        if not is_unscripted and not any([has_user_query, has_user_queries, has_user_goal]):
            errors.append(ValidationError(
                scenario_index=index,
                scenario_name=scenario_name,
                message="Must have either 'user_query', 'user_queries', 'user_goal', or 'unscripted: true'",
            ))
        
        # Validate user_query if present
        if has_user_query:
            user_query = scenario["user_query"]
            if not isinstance(user_query, str) or not user_query.strip():
                errors.append(ValidationError(
                    scenario_index=index,
                    scenario_name=scenario_name,
                    field="user_query",
                    message="user_query must be a non-empty string",
                ))
        
        # Validate user_queries if present
        if has_user_queries:
            user_queries = scenario["user_queries"]
            if not isinstance(user_queries, list):
                errors.append(ValidationError(
                    scenario_index=index,
                    scenario_name=scenario_name,
                    field="user_queries",
                    message=f"user_queries must be a list, got {type(user_queries).__name__}",
                ))
            elif len(user_queries) == 0:
                errors.append(ValidationError(
                    scenario_index=index,
                    scenario_name=scenario_name,
                    field="user_queries",
                    message="user_queries must have at least 1 query",
                ))
        
        # Validate file_attachment if present
        if "file_attachment" in scenario:
            file_attachment = scenario["file_attachment"]
            if not isinstance(file_attachment, str):
                errors.append(ValidationError(
                    scenario_index=index,
                    scenario_name=scenario_name,
                    field="file_attachment",
                    message=f"file_attachment must be a string path, got {type(file_attachment).__name__}",
                ))
            # Note: File existence check is done at runtime, not during upload validation
            # because the file paths are relative to the test framework, not the webapp
        
        # Build summary if no critical errors
        summary = None
        if len(errors) == 0 or all(e.scenario_index != index for e in errors):
            try:
                summary = ScenarioSummary(
                    testrail_id=scenario.get("testrail_id", 0),
                    name=scenario.get("name", "UNNAMED"),
                    description=str(scenario.get("description", ""))[:200],  # Truncate for summary
                    markers=scenario.get("markers", []),
                    max_turns=scenario.get("max_turns", 2),
                    is_unscripted=is_unscripted,
                    has_file_attachment="file_attachment" in scenario,
                )
            except Exception:
                # If we can't build summary, scenario has errors
                pass
        
        return errors, warnings, summary


# Singleton instance
yaml_validator = YAMLValidator()
