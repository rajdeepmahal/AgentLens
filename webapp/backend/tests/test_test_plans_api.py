"""
Tests for Test Plans API router.

Covers:
  1. GET /api/test-plans — list plans with correct structure
  2. GET /api/test-plans — categories from subdirectories
  3. GET /api/test-plans/{filename} — load real CSV, prompt structure
  4. GET /api/test-plans/{filename} — 404 for nonexistent / non-csv
  5. GET /api/test-plans/{filename} — path traversal blocked (400)
  6. GET /api/test-plans — empty directory returns {"plans": []}
  7. _derive_category() — prefix matching and subdirectory logic
  8. _clean_name() — prefix stripping
"""
import csv
import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient
from app.main import app
from app.api.test_plans import _derive_category, _clean_name, TEST_PLANS_DIR

client = TestClient(app)


# ═══════════════════════════════════════════════════════════════
# 1. Helper: write a minimal test plan CSV
# ═══════════════════════════════════════════════════════════════

def _write_csv(directory: Path, filename: str, rows: list[dict]) -> Path:
    """Write a CSV file into the given directory and return its path."""
    filepath = directory / filename
    filepath.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys()) if rows else ["Prompt"]
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return filepath


# ═══════════════════════════════════════════════════════════════
# 2. _derive_category unit tests
# ═══════════════════════════════════════════════════════════════

class TestDeriveCategory:
    """Unit tests for the _derive_category helper function."""

    def test_subdir_takes_precedence(self):
        """Given a subdirectory name, When _derive_category is called,
        Then it returns the subdirectory name with separators replaced by spaces."""
        assert _derive_category("golden-prompts.csv", "fundamentals") == "Fundamentals"

    def test_subdir_with_hyphens(self):
        """Given a subdirectory with hyphens, When _derive_category is called,
        Then hyphens are replaced with spaces."""
        assert _derive_category("test.csv", "master-prompts") == "Master Prompts"

    def test_subdir_with_underscores(self):
        """Given a subdirectory with underscores, When _derive_category is called,
        Then underscores are replaced with spaces."""
        assert _derive_category("test.csv", "my_plans") == "My Plans"

    def test_prefix_gic(self):
        """Given a filename starting with 'GIC-', When no subdirectory,
        Then category is 'GIC Fundamentals'."""
        assert _derive_category("GIC-something.csv", None) == "GIC Fundamentals"

    def test_prefix_ratio_prompts(self):
        """Given a filename starting with 'Ratio_Prompts_', When no subdirectory,
        Then category is 'Ratio Analysis'."""
        assert _derive_category("Ratio_Prompts_Apple.csv", None) == "Ratio Analysis"

    def test_prefix_golden(self):
        """Given a filename starting with 'golden-', When no subdirectory,
        Then category is 'General'."""
        assert _derive_category("golden-prompts.csv", None) == "General"

    def test_prefix_simone(self):
        """Given a filename starting with 'Simone-', When no subdirectory,
        Then category is 'Simone Prompts'."""
        assert _derive_category("Simone-test.csv", None) == "Simone Prompts"

    def test_no_prefix_no_subdir(self):
        """Given a filename with no recognized prefix and no subdirectory,
        When _derive_category is called, Then it returns 'General'."""
        assert _derive_category("unknown-file.csv", None) == "General"


# ═══════════════════════════════════════════════════════════════
# 3. _clean_name unit tests
# ═══════════════════════════════════════════════════════════════

class TestCleanName:
    """Unit tests for the _clean_name helper function."""

    def test_strips_csv_extension(self):
        """Given a filename with .csv, When _clean_name is called,
        Then the extension is removed."""
        result = _clean_name("my-test-plan.csv")
        assert ".csv" not in result

    def test_strips_gic_fundamentals_prefix(self):
        """Given a filename starting with 'GIC-Fundamentals-', When _clean_name is called,
        Then the prefix is stripped and hyphens become spaces."""
        result = _clean_name("GIC-Fundamentals-Current-Ratio-PE-Ratio.csv")
        assert result == "Current Ratio PE Ratio"

    def test_strips_ratio_prompts_prefix(self):
        """Given a filename starting with 'Ratio_Prompts_', When _clean_name is called,
        Then the prefix is stripped."""
        result = _clean_name("Ratio_Prompts_Alphabet.csv")
        assert result == "Alphabet"

    def test_strips_ratios_prefix(self):
        """Given a filename starting with 'ratios-', When _clean_name is called,
        Then the prefix is stripped."""
        result = _clean_name("ratios-nvidia.csv")
        assert result == "Nvidia"

    def test_replaces_hyphens_and_underscores(self):
        """Given a filename with hyphens and underscores, When _clean_name is called,
        Then both are replaced with spaces."""
        result = _clean_name("my-test_plan.csv")
        assert result == "My Test Plan"

    def test_no_matching_prefix(self):
        """Given a filename with no recognized prefix, When _clean_name is called,
        Then only .csv is stripped and separators become spaces."""
        result = _clean_name("basicmetrics.csv")
        assert result == "Basicmetrics"


# ═══════════════════════════════════════════════════════════════
# 4. GET /api/test-plans — list plans
# ═══════════════════════════════════════════════════════════════

class TestListTestPlans:
    """Tests for GET /api/test-plans endpoint."""

    def test_returns_plans_with_correct_structure(self):
        """Given test plan CSVs exist in the directory,
        When GET /api/test-plans is called,
        Then each plan has id, name, filename, category, and promptCount."""
        response = client.get("/api/test-plans")
        assert response.status_code == 200
        data = response.json()
        assert "plans" in data

        if data["plans"]:
            plan = data["plans"][0]
            assert "id" in plan
            assert "name" in plan
            assert "filename" in plan
            assert "category" in plan
            assert "promptCount" in plan
            assert isinstance(plan["promptCount"], int)

    def test_categories_from_subdirectories(self):
        """Given CSVs are in subdirectories 'fundamentals' and 'master-prompts',
        When GET /api/test-plans is called,
        Then categories include 'fundamentals' and 'master-prompts'."""
        response = client.get("/api/test-plans")
        assert response.status_code == 200
        data = response.json()
        categories = {p["category"] for p in data["plans"]}
        assert "Fundamentals" in categories
        assert "Master Prompts" in categories

    def test_empty_directory_returns_empty_list(self):
        """Given the test plans directory is empty,
        When GET /api/test-plans is called,
        Then response is {"plans": []}."""
        with tempfile.TemporaryDirectory() as tmpdir:
            from unittest.mock import patch
            with patch("app.api.test_plans.TEST_PLANS_DIR", Path(tmpdir)):
                response = client.get("/api/test-plans")
                assert response.status_code == 200
                assert response.json() == {"plans": []}

    def test_nonexistent_directory_returns_empty_list(self):
        """Given the test plans directory does not exist,
        When GET /api/test-plans is called,
        Then response is {"plans": []}."""
        from unittest.mock import patch
        with patch("app.api.test_plans.TEST_PLANS_DIR", Path("/nonexistent/path")):
            response = client.get("/api/test-plans")
            assert response.status_code == 200
            assert response.json() == {"plans": []}

    def test_subdirectory_plans_include_subdir_in_filename(self):
        """Given CSVs in subdirectories,
        When GET /api/test-plans is called,
        Then the filename field includes the subdirectory prefix."""
        response = client.get("/api/test-plans")
        data = response.json()
        subdir_plans = [p for p in data["plans"] if "/" in p["filename"]]
        assert len(subdir_plans) > 0
        # Verify format: "SubdirName/file.csv"
        for plan in subdir_plans:
            parts = plan["filename"].split("/")
            assert len(parts) == 2
            assert parts[1].endswith(".csv")


# ═══════════════════════════════════════════════════════════════
# 5. GET /api/test-plans/{filename} — load plan
# ═══════════════════════════════════════════════════════════════

class TestGetTestPlan:
    """Tests for GET /api/test-plans/{filename} endpoint."""

    def test_loads_real_csv_returns_prompts(self):
        """Given a real CSV like fundamentals/golden-prompts.csv exists,
        When GET /api/test-plans/fundamentals/golden-prompts.csv is called,
        Then response contains prompts list."""
        response = client.get("/api/test-plans/fundamentals/golden-prompts.csv")
        assert response.status_code == 200
        data = response.json()
        assert "prompts" in data
        assert "filename" in data
        assert data["filename"] == "fundamentals/golden-prompts.csv"
        assert len(data["prompts"]) > 0

    def test_prompt_structure(self):
        """Given a loaded test plan CSV,
        When the prompts are returned,
        Then each prompt has 'prompt', 'criteria' (list), and 'expectedTool'."""
        response = client.get("/api/test-plans/fundamentals/golden-prompts.csv")
        assert response.status_code == 200
        data = response.json()
        for prompt in data["prompts"]:
            assert "prompt" in prompt
            assert "criteria" in prompt
            assert "expectedTool" in prompt
            assert isinstance(prompt["criteria"], list)
            assert len(prompt["criteria"]) >= 1

    def test_requires_attachment_flag(self):
        """Given the Master Prompts CSV has a prompt with FilePath=Y,
        When GET /api/test-plans/master-prompts/Master-Prompts.csv is called,
        Then that prompt has requiresAttachment=True and others do not."""
        response = client.get("/api/test-plans/master-prompts/Master-Prompts.csv")
        assert response.status_code == 200
        data = response.json()
        prompts_with_attachment = [p for p in data["prompts"] if p.get("requiresAttachment")]
        prompts_without = [p for p in data["prompts"] if not p.get("requiresAttachment")]
        assert len(prompts_with_attachment) >= 1, "At least one prompt should require an attachment"
        assert len(prompts_without) >= 1, "Most prompts should not require an attachment"
        # The attachment prompt mentions 'attached file'
        for p in prompts_with_attachment:
            assert "attach" in p["prompt"].lower() or "file" in p["prompt"].lower()

    def test_404_for_nonexistent_file(self):
        """Given a filename that does not exist,
        When GET /api/test-plans/{filename} is called,
        Then response is 404."""
        response = client.get("/api/test-plans/nonexistent-plan.csv")
        assert response.status_code == 404

    def test_404_for_non_csv_extension(self):
        """Given a filename with non-.csv extension,
        When GET /api/test-plans/{filename} is called,
        Then response is 404."""
        response = client.get("/api/test-plans/fundamentals/golden-prompts.txt")
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_path_traversal_blocked_via_function(self):
        """Given a path with '..' components,
        When get_test_plan is called directly (bypassing HTTP normalization),
        Then it raises HTTPException with 400."""
        from fastapi import HTTPException
        from app.api.test_plans import get_test_plan

        with pytest.raises(HTTPException) as exc_info:
            await get_test_plan("../../etc/passwd")
        assert exc_info.value.status_code == 400
        assert "Invalid filename" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_path_traversal_with_subdir_via_function(self):
        """Given a subdirectory path with '..' components,
        When get_test_plan is called directly,
        Then it raises HTTPException with 400."""
        from fastapi import HTTPException
        from app.api.test_plans import get_test_plan

        with pytest.raises(HTTPException) as exc_info:
            await get_test_plan("fundamentals/../../etc/passwd")
        assert exc_info.value.status_code == 400

    def test_criteria_populated_from_csv_columns(self):
        """Given a CSV with Judge-Criteria-1 through Judge-Criteria-4,
        When the plan is loaded,
        Then criteria list contains the non-empty values."""
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_csv(Path(tmpdir), "test-multi-criteria.csv", [
                {
                    "Prompt": "Test prompt",
                    "Judge-Criteria-1": "Criterion A",
                    "Judge-Criteria-2": "Criterion B",
                    "Judge-Criteria-3": "",
                    "Judge-Criteria-4": "Criterion D",
                    "Expected-Tool": "search",
                }
            ])
            from unittest.mock import patch
            with patch("app.api.test_plans.TEST_PLANS_DIR", Path(tmpdir)):
                response = client.get("/api/test-plans/test-multi-criteria.csv")
                assert response.status_code == 200
                prompts = response.json()["prompts"]
                assert len(prompts) == 1
                assert prompts[0]["criteria"] == ["Criterion A", "Criterion B", "Criterion D"]
                assert prompts[0]["expectedTool"] == "search"

    def test_empty_prompt_rows_skipped(self):
        """Given a CSV where some rows have blank Prompt fields,
        When the plan is loaded,
        Then those rows are skipped."""
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_csv(Path(tmpdir), "test-blanks.csv", [
                {"Prompt": "Valid prompt", "Judge-Criteria-1": "C1"},
                {"Prompt": "", "Judge-Criteria-1": "C2"},
                {"Prompt": "  ", "Judge-Criteria-1": "C3"},
                {"Prompt": "Another valid", "Judge-Criteria-1": "C4"},
            ])
            from unittest.mock import patch
            with patch("app.api.test_plans.TEST_PLANS_DIR", Path(tmpdir)):
                response = client.get("/api/test-plans/test-blanks.csv")
                assert response.status_code == 200
                prompts = response.json()["prompts"]
                assert len(prompts) == 2
                assert prompts[0]["prompt"] == "Valid prompt"
                assert prompts[1]["prompt"] == "Another valid"

    def test_no_criteria_defaults_to_empty_string_list(self):
        """Given a CSV row with no Judge-Criteria columns populated,
        When the plan is loaded,
        Then criteria defaults to [""]."""
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_csv(Path(tmpdir), "test-no-criteria.csv", [
                {"Prompt": "No criteria prompt", "Judge-Criteria-1": "", "Expected-Tool": ""},
            ])
            from unittest.mock import patch
            with patch("app.api.test_plans.TEST_PLANS_DIR", Path(tmpdir)):
                response = client.get("/api/test-plans/test-no-criteria.csv")
                assert response.status_code == 200
                prompts = response.json()["prompts"]
                assert prompts[0]["criteria"] == [""]


# ═══════════════════════════════════════════════════════════════
# Max-Turns and Unscripted column tests
# ═══════════════════════════════════════════════════════════════

class TestMaxTurnsAndUnscripted:
    """Tests for Max-Turns and Unscripted CSV column parsing."""

    def test_max_turns_parsed_as_integer(self):
        """Given a CSV with Max-Turns=5, When loaded, Then maxTurns is 5."""
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_csv(Path(tmpdir), "test-turns.csv", [
                {"Prompt": "Multi-turn test", "Judge-Criteria-1": "C1", "Max-Turns": "5"},
            ])
            from unittest.mock import patch
            with patch("app.api.test_plans.TEST_PLANS_DIR", Path(tmpdir)):
                response = client.get("/api/test-plans/test-turns.csv")
                assert response.status_code == 200
                prompts = response.json()["prompts"]
                assert prompts[0]["maxTurns"] == 5

    def test_unscripted_true_parsed(self):
        """Given a CSV with Unscripted=true, When loaded, Then isUnscripted is True."""
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_csv(Path(tmpdir), "test-unscripted.csv", [
                {"Prompt": "Unscripted test", "Judge-Criteria-1": "C1", "Unscripted": "true"},
            ])
            from unittest.mock import patch
            with patch("app.api.test_plans.TEST_PLANS_DIR", Path(tmpdir)):
                response = client.get("/api/test-plans/test-unscripted.csv")
                assert response.status_code == 200
                prompts = response.json()["prompts"]
                assert prompts[0]["isUnscripted"] is True

    def test_unscripted_yes_and_one_accepted(self):
        """Given Unscripted=yes or 1, When loaded, Then isUnscripted is True."""
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_csv(Path(tmpdir), "test-unscripted-variants.csv", [
                {"Prompt": "Yes variant", "Judge-Criteria-1": "C1", "Unscripted": "YES"},
                {"Prompt": "One variant", "Judge-Criteria-1": "C1", "Unscripted": "1"},
            ])
            from unittest.mock import patch
            with patch("app.api.test_plans.TEST_PLANS_DIR", Path(tmpdir)):
                response = client.get("/api/test-plans/test-unscripted-variants.csv")
                assert response.status_code == 200
                prompts = response.json()["prompts"]
                assert prompts[0]["isUnscripted"] is True
                assert prompts[1]["isUnscripted"] is True

    def test_non_numeric_max_turns_omitted(self):
        """Given Max-Turns=abc, When loaded, Then maxTurns is absent."""
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_csv(Path(tmpdir), "test-bad-turns.csv", [
                {"Prompt": "Bad turns", "Judge-Criteria-1": "C1", "Max-Turns": "abc"},
            ])
            from unittest.mock import patch
            with patch("app.api.test_plans.TEST_PLANS_DIR", Path(tmpdir)):
                response = client.get("/api/test-plans/test-bad-turns.csv")
                assert response.status_code == 200
                prompts = response.json()["prompts"]
                assert "maxTurns" not in prompts[0]

    def test_zero_max_turns_omitted(self):
        """Given Max-Turns=0, When loaded, Then maxTurns is absent (0 is invalid)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_csv(Path(tmpdir), "test-zero-turns.csv", [
                {"Prompt": "Zero turns", "Judge-Criteria-1": "C1", "Max-Turns": "0"},
            ])
            from unittest.mock import patch
            with patch("app.api.test_plans.TEST_PLANS_DIR", Path(tmpdir)):
                response = client.get("/api/test-plans/test-zero-turns.csv")
                assert response.status_code == 200
                prompts = response.json()["prompts"]
                assert "maxTurns" not in prompts[0]

    def test_missing_columns_omits_fields(self):
        """Given a CSV without Max-Turns/Unscripted columns,
        When loaded, Then those fields are absent from the response."""
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_csv(Path(tmpdir), "test-no-columns.csv", [
                {"Prompt": "No extra columns", "Judge-Criteria-1": "C1"},
            ])
            from unittest.mock import patch
            with patch("app.api.test_plans.TEST_PLANS_DIR", Path(tmpdir)):
                response = client.get("/api/test-plans/test-no-columns.csv")
                assert response.status_code == 200
                prompts = response.json()["prompts"]
                assert "maxTurns" not in prompts[0]
                assert "isUnscripted" not in prompts[0]

    def test_unscripted_false_omitted(self):
        """Given Unscripted=false, When loaded, Then isUnscripted is absent."""
        with tempfile.TemporaryDirectory() as tmpdir:
            _write_csv(Path(tmpdir), "test-unscripted-false.csv", [
                {"Prompt": "Not unscripted", "Judge-Criteria-1": "C1", "Unscripted": "false"},
            ])
            from unittest.mock import patch
            with patch("app.api.test_plans.TEST_PLANS_DIR", Path(tmpdir)):
                response = client.get("/api/test-plans/test-unscripted-false.csv")
                assert response.status_code == 200
                prompts = response.json()["prompts"]
                assert "isUnscripted" not in prompts[0]


# ═══════════════════════════════════════════════════════════════
# Template download tests
# ═══════════════════════════════════════════════════════════════

class TestTemplateDownload:
    """Tests for GET /api/test-plans/template.csv"""

    def test_download_template_returns_csv(self):
        """Given the template file exists,
        When GET /api/test-plans/template.csv is called,
        Then it returns a CSV file with correct headers."""
        response = client.get("/api/test-plans/template.csv")
        assert response.status_code == 200
        assert "text/csv" in response.headers.get("content-type", "")
        content = response.text
        assert "Prompt" in content
        assert "Judge-Criteria-1" in content
        assert "Expected-Tool" in content

    def test_download_template_has_example_rows(self):
        """Given the template file exists,
        When downloaded,
        Then it contains example data rows."""
        response = client.get("/api/test-plans/template.csv")
        assert response.status_code == 200
        lines = response.text.strip().split("\n")
        assert len(lines) >= 2  # header + at least 1 example row
