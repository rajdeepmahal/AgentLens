"""
Tests for Inline Runs API.

Covers:
  1. Start inline run (success, single prompt, multiple prompts)
  2. Validation (missing criteria, empty prompt, missing config, exceeds limit)
  3. Inline scenarios appear in run list and detail
  4. Existing start endpoint remains unchanged
  5. Inline-to-scenario-dict conversion
"""
import os
import sys
from pathlib import Path
from unittest.mock import patch, AsyncMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
# Add project root so src.test_helpers can be imported by test_executor
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from app.core.state import (
    TestRun,
    RunStatus,
    UploadedFile,
    UploadedAttachment,
)


# ═══════════════════════════════════════════════════════════════
# 1. START INLINE RUN
# ═══════════════════════════════════════════════════════════════


class TestStartInlineRun:
    """Given the start-inline endpoint, inline run creation should work."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.api.runs import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router, prefix="/api/runs")
        return TestClient(app)

    @pytest.fixture(autouse=True)
    def reset_state(self):
        from app.core.state import app_state
        app_state._runs.clear()
        app_state._files.clear()
        app_state._attachments.clear()
        yield
        app_state._runs.clear()
        app_state._files.clear()
        app_state._attachments.clear()

    def _valid_inline_request(self) -> dict:
        return {
            "inline_scenarios": [
                {
                    "prompt": "What is Apple's stock price?",
                    "judge_criteria": ["Response must include a numeric value"],
                }
            ],
            "password": "secret",
            "llm_api_key": "sk-test",
            "environment": "dev",
            "user_email": "user@test.com",
            "organization_id": "org-1",
            "user_id_q4": "user-1",
            "llm_model": "gpt-4o-mini",
        }

    def test_start_inline_run_single_prompt(self, client):
        """Given a single inline prompt, when start-inline is called, then a PENDING run is created."""
        with patch("app.api.runs.test_executor") as mock_exec, \
             patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            mock_exec.execute_inline_run = AsyncMock()

            response = client.post("/api/runs/start-inline", json=self._valid_inline_request())

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "pending"
        assert data["total_scenarios"] == 1

    def test_start_inline_run_multiple_prompts(self, client):
        """Given 3 inline prompts, when start-inline is called, then total_scenarios is 3."""
        request = self._valid_inline_request()
        request["inline_scenarios"] = [
            {"prompt": f"Prompt {i}", "judge_criteria": [f"Criterion {i}"]}
            for i in range(3)
        ]

        with patch("app.api.runs.test_executor") as mock_exec, \
             patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            mock_exec.execute_inline_run = AsyncMock()

            response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 200
        assert response.json()["total_scenarios"] == 3

    def test_start_inline_run_with_run_count(self, client):
        """Given run_count=3 and 2 prompts, when start-inline is called, then total_scenarios is 6."""
        request = self._valid_inline_request()
        request["inline_scenarios"] = [
            {"prompt": "Prompt 1", "judge_criteria": ["Criterion 1"]},
            {"prompt": "Prompt 2", "judge_criteria": ["Criterion 2"]},
        ]
        request["run_count"] = 3

        with patch("app.api.runs.test_executor") as mock_exec, \
             patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            mock_exec.execute_inline_run = AsyncMock()

            response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 200
        assert response.json()["total_scenarios"] == 6

    def test_start_inline_run_with_attachment(self, client):
        """Given a prompt with file_attachment_id, when attachment exists, then run starts."""
        from app.core.state import app_state

        app_state._attachments["att-1"] = UploadedAttachment(
            id="att-1", filename="report.pdf", file_path="/tmp/report.pdf",
            file_size=1000, content_type="application/pdf",
        )

        request = self._valid_inline_request()
        request["inline_scenarios"][0]["file_attachment_id"] = "att-1"

        with patch("app.api.runs.test_executor") as mock_exec, \
             patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            mock_exec.execute_inline_run = AsyncMock()

            response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 200

    def test_start_inline_run_invalid_attachment_returns_404(self, client):
        """Given a prompt with non-existent file_attachment_id, then 404 is returned."""
        request = self._valid_inline_request()
        request["inline_scenarios"][0]["file_attachment_id"] = "att-nonexistent"

        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }

            response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 404
        assert "attachment" in response.json()["detail"].lower()


# ═══════════════════════════════════════════════════════════════
# 2. VALIDATION
# ═══════════════════════════════════════════════════════════════


class TestInlineRunValidation:
    """Given invalid inline run requests, proper errors should be returned."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.api.runs import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router, prefix="/api/runs")
        return TestClient(app)

    @pytest.fixture(autouse=True)
    def reset_state(self):
        from app.core.state import app_state
        app_state._runs.clear()
        yield
        app_state._runs.clear()

    def _valid_inline_request(self) -> dict:
        return {
            "inline_scenarios": [
                {
                    "prompt": "Test prompt",
                    "judge_criteria": ["Valid criterion"],
                }
            ],
            "password": "secret",
            "llm_api_key": "sk-test",
            "environment": "dev",
            "user_email": "user@test.com",
            "organization_id": "org-1",
            "user_id_q4": "user-1",
            "llm_model": "gpt-4o-mini",
        }

    def test_missing_criteria_returns_422(self, client):
        """Given a prompt with empty criteria list, then 422 is returned."""
        request = self._valid_inline_request()
        request["inline_scenarios"][0]["judge_criteria"] = []

        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {"dev": {"base_url": "", "api_url": ""}}
            response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 422

    def test_whitespace_only_criteria_returns_422(self, client):
        """Given criteria with only whitespace strings, then 422 is returned."""
        request = self._valid_inline_request()
        request["inline_scenarios"][0]["judge_criteria"] = ["  ", "\t"]

        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {"dev": {"base_url": "", "api_url": ""}}
            response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 422

    def test_empty_prompt_returns_422(self, client):
        """Given an empty prompt string, then 422 is returned."""
        request = self._valid_inline_request()
        request["inline_scenarios"][0]["prompt"] = ""

        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {"dev": {"base_url": "", "api_url": ""}}
            response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 422

    def test_missing_config_fields_returns_400(self, client):
        """Given missing required config fields, then 400 is returned."""
        request = self._valid_inline_request()
        request["user_email"] = ""

        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {"dev": {"base_url": "", "api_url": ""}}
            response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 400
        assert "missing" in response.json()["detail"].lower()

    def test_no_scenarios_returns_422(self, client):
        """Given empty inline_scenarios list, then 422 is returned."""
        request = self._valid_inline_request()
        request["inline_scenarios"] = []

        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {"dev": {"base_url": "", "api_url": ""}}
            response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 422

    def test_too_many_scenarios_returns_422(self, client):
        """Given more than 50 inline scenarios, then 422 is returned."""
        request = self._valid_inline_request()
        request["inline_scenarios"] = [
            {"prompt": f"Prompt {i}", "judge_criteria": [f"Criterion {i}"]}
            for i in range(51)
        ]

        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {"dev": {"base_url": "", "api_url": ""}}
            response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 422


# ═══════════════════════════════════════════════════════════════
# 3. INLINE RUN IN LIST AND DETAIL
# ═══════════════════════════════════════════════════════════════


class TestInlineRunInList:
    """Given an inline run in state, list and detail endpoints should work."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.api.runs import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router, prefix="/api/runs")
        return TestClient(app)

    @pytest.fixture(autouse=True)
    def reset_state(self):
        from app.core.state import app_state
        app_state._runs.clear()
        yield
        app_state._runs.clear()

    def _make_inline_run(self) -> TestRun:
        return TestRun(
            id="inline-run-1",
            scenario_file_id="inline",
            scenario_file_name="Inline Prompts",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=3,
            status=RunStatus.COMPLETED,
            total_scenarios=2,
            passed=1,
            failed=1,
        )

    def test_inline_run_appears_in_list(self, client):
        """Given an inline run, when listing runs, then it appears in the response."""
        from app.core.state import app_state
        run = self._make_inline_run()
        app_state._runs[run.id] = run

        response = client.get("/api/runs/")

        assert response.status_code == 200
        runs = response.json()
        assert len(runs) == 1
        assert runs[0]["id"] == "inline-run-1"

    def test_inline_run_detail(self, client):
        """Given an inline run, when getting detail, then it returns correctly."""
        from app.core.state import app_state
        run = self._make_inline_run()
        app_state._runs[run.id] = run

        response = client.get("/api/runs/inline-run-1")

        assert response.status_code == 200
        data = response.json()
        assert data["run"]["id"] == "inline-run-1"


# ═══════════════════════════════════════════════════════════════
# 4. EXISTING START ENDPOINT UNCHANGED
# ═══════════════════════════════════════════════════════════════


class TestExistingStartUnchanged:
    """Given the existing /start endpoint, it still requires scenario_file_id."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.api.runs import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router, prefix="/api/runs")
        return TestClient(app)

    def test_existing_start_requires_scenario_file_id(self, client):
        """Given a request without scenario_file_id, then 422 is returned."""
        request = {
            "password": "secret",
            "llm_api_key": "sk-test",
            "environment": "dev",
            "user_email": "user@test.com",
            "organization_id": "org-1",
            "user_id_q4": "user-1",
            "llm_model": "gpt-4o-mini",
        }
        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {"dev": {"base_url": "", "api_url": ""}}
            response = client.post("/api/runs/start", json=request)

        assert response.status_code == 422


# ═══════════════════════════════════════════════════════════════
# 5. INLINE-TO-SCENARIO CONVERSION
# ═══════════════════════════════════════════════════════════════


class TestInlineToScenarioDicts:
    """Given inline scenarios, conversion to scenario dicts should work correctly."""

    def test_conversion_produces_valid_dicts(self):
        """Given inline scenarios, when converted, then dicts have all required fields."""
        from app.api.runs import _inline_to_scenario_dicts, INLINE_ID_BASE
        from app.schemas.runs import InlineScenario

        scenarios = [
            InlineScenario(
                prompt="What is Apple's stock price?",
                judge_criteria=["Must include numeric value"],
            )
        ]
        result = _inline_to_scenario_dicts(scenarios)

        assert len(result) == 1
        d = result[0]
        assert d["testrail_id"] == INLINE_ID_BASE
        assert d["user_query"] == "What is Apple's stock price?"
        assert d["judge_criteria"] == ["Must include numeric value"]
        assert "unscripted" not in d  # scripted by default
        assert d["markers"] == ["inline"]
        assert d["tool_checkers"] == []
        assert d["max_turns"] == 2

    def test_testrail_ids_are_sequential(self):
        """Given 3 inline scenarios, when converted, then IDs are sequential from base."""
        from app.api.runs import _inline_to_scenario_dicts, INLINE_ID_BASE
        from app.schemas.runs import InlineScenario

        scenarios = [
            InlineScenario(prompt=f"Prompt {i}", judge_criteria=[f"C{i}"])
            for i in range(3)
        ]
        result = _inline_to_scenario_dicts(scenarios)

        ids = [d["testrail_id"] for d in result]
        assert ids == [INLINE_ID_BASE, INLINE_ID_BASE + 1, INLINE_ID_BASE + 2]

    def test_name_auto_generated_from_prompt(self):
        """Given a prompt without name, when converted, then name is truncated prompt."""
        from app.api.runs import _inline_to_scenario_dicts
        from app.schemas.runs import InlineScenario

        long_prompt = "A" * 100
        scenarios = [
            InlineScenario(prompt=long_prompt, judge_criteria=["Criterion"])
        ]
        result = _inline_to_scenario_dicts(scenarios)

        assert len(result[0]["name"]) == 60
        assert result[0]["name"].endswith("...")

    def test_explicit_name_preserved(self):
        """Given a scenario with explicit name, when converted, then name is preserved."""
        from app.api.runs import _inline_to_scenario_dicts
        from app.schemas.runs import InlineScenario

        scenarios = [
            InlineScenario(
                prompt="Some prompt",
                judge_criteria=["Criterion"],
                name="My Custom Name",
            )
        ]
        result = _inline_to_scenario_dicts(scenarios)

        assert result[0]["name"] == "My Custom Name"

    def test_file_attachment_id_carried_through(self):
        """Given a scenario with file_attachment_id, when converted, then it's in the dict."""
        from app.api.runs import _inline_to_scenario_dicts
        from app.schemas.runs import InlineScenario

        scenarios = [
            InlineScenario(
                prompt="Analyze this PDF",
                judge_criteria=["Must reference the document"],
                file_attachment_id="att-123",
            )
        ]
        result = _inline_to_scenario_dicts(scenarios)

        assert result[0]["_file_attachment_ids"] == ["att-123"]

    def test_file_attachment_ids_plural_carried_through(self):
        """Given a scenario with file_attachment_ids (plural), when converted, then list is in the dict."""
        from app.api.runs import _inline_to_scenario_dicts
        from app.schemas.runs import InlineScenario

        scenarios = [
            InlineScenario(
                prompt="Compare these two earnings calls",
                judge_criteria=["Must reference both documents"],
                file_attachment_ids=["att-nvidia", "att-amazon"],
            )
        ]
        result = _inline_to_scenario_dicts(scenarios)

        assert result[0]["_file_attachment_ids"] == ["att-nvidia", "att-amazon"]

    def test_file_attachment_ids_merged_with_singular(self):
        """Given both file_attachment_id and file_attachment_ids, when converted, then they are merged."""
        from app.api.runs import _inline_to_scenario_dicts
        from app.schemas.runs import InlineScenario

        scenarios = [
            InlineScenario(
                prompt="Analyze these documents",
                judge_criteria=["Must reference documents"],
                file_attachment_id="att-old",
                file_attachment_ids=["att-new-1", "att-new-2"],
            )
        ]
        result = _inline_to_scenario_dicts(scenarios)

        # Singular ID should be merged into the list (inserted at front if not already present)
        ids = result[0]["_file_attachment_ids"]
        assert "att-old" in ids
        assert "att-new-1" in ids
        assert "att-new-2" in ids

    def test_expected_tool_populates_tool_checkers(self):
        """Given a scenario with expected_tool, when converted, then tool_checkers contains the tool name."""
        from app.api.runs import _inline_to_scenario_dicts
        from app.schemas.runs import InlineScenario

        scenarios = [
            InlineScenario(
                prompt="What is Apple's stock price?",
                judge_criteria=["Must include numeric value"],
                expected_tool="get_stock_quote",
            )
        ]
        result = _inline_to_scenario_dicts(scenarios)

        assert result[0]["tool_checkers"] == ["get_stock_quote"]
        assert result[0]["judge_criteria"] == ["Must include numeric value"]

    def test_multiple_expected_tools_populate_tool_checkers(self):
        """Given comma-separated expected tools, when converted, then tool_checkers contains all tool names."""
        from app.api.runs import _inline_to_scenario_dicts
        from app.schemas.runs import InlineScenario

        scenarios = [
            InlineScenario(
                prompt="What is Apple's stock price and market cap?",
                judge_criteria=["Must include numeric value"],
                expected_tool="get_stock_quote, get_market_cap",
            )
        ]
        result = _inline_to_scenario_dicts(scenarios)

        assert result[0]["tool_checkers"] == ["get_stock_quote", "get_market_cap"]
        assert result[0]["judge_criteria"] == ["Must include numeric value"]

    def test_no_expected_tool_empty_tool_checkers(self):
        """Given a scenario without expected_tool, when converted, then tool_checkers is empty."""
        from app.api.runs import _inline_to_scenario_dicts
        from app.schemas.runs import InlineScenario

        scenarios = [
            InlineScenario(
                prompt="What is Apple's stock price?",
                judge_criteria=["Must include numeric value"],
            )
        ]
        result = _inline_to_scenario_dicts(scenarios)

        assert result[0]["tool_checkers"] == []
        assert result[0]["judge_criteria"] == ["Must include numeric value"]

    def test_empty_expected_tool_empty_tool_checkers(self):
        """Given a scenario with whitespace-only expected_tool, when converted, then tool_checkers is empty."""
        from app.api.runs import _inline_to_scenario_dicts
        from app.schemas.runs import InlineScenario

        scenarios = [
            InlineScenario(
                prompt="What is Apple's stock price?",
                judge_criteria=["Must include numeric value"],
                expected_tool="  ",
            )
        ]
        result = _inline_to_scenario_dicts(scenarios)

        assert result[0]["tool_checkers"] == []
        assert result[0]["judge_criteria"] == ["Must include numeric value"]

    def test_inline_id_base_is_100m(self):
        """Given the INLINE_ID_BASE constant, it should be 100_000_001 to avoid CSV ID collisions."""
        from app.api.runs import INLINE_ID_BASE
        assert INLINE_ID_BASE == 100_000_001

    def test_unscripted_scenario_uses_user_goal_not_user_query(self):
        """Given an unscripted inline scenario, when converted, then user_goal is set and user_query is absent."""
        from app.api.runs import _inline_to_scenario_dicts
        from app.schemas.runs import InlineScenario

        scenarios = [
            InlineScenario(
                prompt="Schedule a meeting with John for next Tuesday at 2pm",
                judge_criteria=["Must confirm meeting scheduled"],
                is_unscripted=True,
                max_turns=6,
            )
        ]
        result = _inline_to_scenario_dicts(scenarios)

        d = result[0]
        assert d["unscripted"] is True
        assert d["user_goal"] == "Schedule a meeting with John for next Tuesday at 2pm"
        assert "user_query" not in d
        assert d["max_turns"] == 6

    def test_scripted_scenario_uses_user_query_not_user_goal(self):
        """Given a scripted inline scenario (default), when converted, then user_query is set and unscripted is absent."""
        from app.api.runs import _inline_to_scenario_dicts
        from app.schemas.runs import InlineScenario

        scenarios = [
            InlineScenario(
                prompt="What is Apple's stock price?",
                judge_criteria=["Must include numeric value"],
            )
        ]
        result = _inline_to_scenario_dicts(scenarios)

        d = result[0]
        assert d["user_query"] == "What is Apple's stock price?"
        assert "unscripted" not in d
        assert "user_goal" not in d

    def test_mixed_scripted_and_unscripted(self):
        """Given a mix of scripted and unscripted scenarios, each is converted correctly."""
        from app.api.runs import _inline_to_scenario_dicts
        from app.schemas.runs import InlineScenario

        scenarios = [
            InlineScenario(
                prompt="What is 2+2?",
                judge_criteria=["Must answer 4"],
            ),
            InlineScenario(
                prompt="Schedule meeting with A. Gryglas",
                judge_criteria=["Must confirm scheduled"],
                is_unscripted=True,
                max_turns=6,
            ),
        ]
        result = _inline_to_scenario_dicts(scenarios)

        # First: scripted
        assert "user_query" in result[0]
        assert "unscripted" not in result[0]

        # Second: unscripted
        assert "user_goal" in result[1]
        assert result[1]["unscripted"] is True
        assert "user_query" not in result[1]
        assert result[1]["max_turns"] == 6
