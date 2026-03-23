"""
Tests for Runs API router.

Covers:
  1. Config options endpoint
  2. Start test run (success, missing file, missing fields)
  3. Run CRUD (list, list with limit/offset, get detail, get missing, status, status missing)
  4. Export HTML (success, not available, missing run)
  5. Cancel and delete (cancel running, cancel completed, cancel missing,
     delete completed, delete running, delete missing)
"""
import os
import sys
from datetime import datetime
from unittest.mock import patch, MagicMock, AsyncMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.state import (
    TestRun,
    RunStatus,
    UploadedFile,
    ScenarioResult,
    ScenarioStatus,
)


# ═══════════════════════════════════════════════════════════════
# 1. CONFIG OPTIONS
# ═══════════════════════════════════════════════════════════════


class TestConfigOptions:
    """Given the config options endpoint, available configs should be returned."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.api.runs import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router, prefix="/api/runs")
        return TestClient(app)

    def test_config_returns_environments_and_models(self, client):
        """When config options requested, then environments, models, and versions are returned."""
        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            mock_settings.LLM_MODELS = {
                "gpt-4o-mini": {
                    "display_name": "GPT-4o Mini",
                    "provider": "openai",
                    "description": "Fast",
                },
            }

            response = client.get("/api/runs/config/options")

        assert response.status_code == 200
        data = response.json()
        assert len(data["environments"]) == 1
        assert data["environments"][0]["id"] == "dev"
        assert len(data["llm_models"]) == 1
        assert data["llm_models"][0]["id"] == "gpt-4o-mini"
        assert "q_agent_versions" in data


# ═══════════════════════════════════════════════════════════════
# 2. START TEST RUN
# ═══════════════════════════════════════════════════════════════


class TestStartRun:
    """Given the start run endpoint, run creation should work."""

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
        yield
        app_state._runs.clear()
        app_state._files.clear()

    def _valid_request(self) -> dict:
        return {
            "scenario_file_id": "file-1",
            "password": "secret",
            "llm_api_key": "sk-test",
            "environment": "dev",
            "user_email": "user@test.com",
            "organization_id": "org-1",
            "user_id_q4": "user-1",
            "llm_model": "gpt-4o-mini",
        }

    def test_start_run_success(self, client):
        """When valid request is sent, then a PENDING run is created."""
        from app.core.state import app_state

        app_state._files["file-1"] = UploadedFile(
            id="file-1", filename="test.yaml", file_path="/tmp/test.yaml",
            file_size=100, scenario_count=3, scenarios_summary=[],
        )

        with patch("app.api.runs.test_executor") as mock_exec, \
             patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            mock_exec.execute_test_run = AsyncMock()

            response = client.post("/api/runs/start", json=self._valid_request())

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "pending"
        assert data["total_scenarios"] == 3

    def test_start_run_missing_scenario_file_returns_404(self, client):
        """When scenario file does not exist, then 404 is returned."""
        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {"dev": {"base_url": "", "api_url": ""}}

            response = client.post("/api/runs/start", json=self._valid_request())

        assert response.status_code == 404

    def test_start_run_missing_required_fields_returns_400(self, client):
        """When required fields are missing, then 400 is returned."""
        from app.core.state import app_state

        app_state._files["file-1"] = UploadedFile(
            id="file-1", filename="test.yaml", file_path="/tmp/test.yaml",
            file_size=100, scenario_count=3, scenarios_summary=[],
        )

        request = self._valid_request()
        request["user_email"] = ""  # Empty required field

        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {"dev": {"base_url": "", "api_url": ""}}

            response = client.post("/api/runs/start", json=request)

        assert response.status_code == 400
        assert "missing" in response.json()["detail"].lower()


# ═══════════════════════════════════════════════════════════════
# 3. RUN CRUD
# ═══════════════════════════════════════════════════════════════


class TestRunCRUD:
    """Given runs in state, CRUD endpoints should work."""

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

    def _make_run(self, run_id="run-1", **overrides) -> TestRun:
        defaults = dict(
            id=run_id,
            scenario_file_id="file-1",
            scenario_file_name="test.yaml",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=3,
        )
        defaults.update(overrides)
        return TestRun(**defaults)

    def test_list_runs_empty(self, client):
        """When no runs exist, then empty list is returned."""
        response = client.get("/api/runs/")
        assert response.status_code == 200
        assert response.json() == []

    def test_list_runs_with_items(self, client):
        """When runs exist, then they are returned."""
        from app.core.state import app_state
        app_state._runs["run-1"] = self._make_run()

        response = client.get("/api/runs/")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == "run-1"

    def test_list_runs_with_limit_and_offset(self, client):
        """When limit and offset are set, then correct slice is returned."""
        from app.core.state import app_state

        for i in range(5):
            run = self._make_run(
                f"run-{i}",
                created_at=datetime(2025, 1, 1 + i),
            )
            app_state._runs[f"run-{i}"] = run

        response = client.get("/api/runs/?limit=2&offset=1")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2

    def test_get_run_detail_with_results(self, client):
        """When a run has results, then detail endpoint includes them."""
        from app.core.state import app_state

        run = self._make_run()
        run.results["100_1"] = ScenarioResult(
            testrail_id=100, scenario_name="Test", iteration=1,
            status=ScenarioStatus.PASSED,
        )
        app_state._runs["run-1"] = run

        response = client.get("/api/runs/run-1")
        assert response.status_code == 200
        data = response.json()
        assert len(data["results"]) == 1
        assert data["results"][0]["testrail_id"] == 100

    def test_get_missing_run_returns_404(self, client):
        """When run does not exist, then 404 is returned."""
        response = client.get("/api/runs/nonexistent")
        assert response.status_code == 404

    def test_get_run_status(self, client):
        """When run exists, then status endpoint returns its status."""
        from app.core.state import app_state
        app_state._runs["run-1"] = self._make_run(status=RunStatus.RUNNING)

        response = client.get("/api/runs/run-1/status")
        assert response.status_code == 200
        assert response.json()["status"] == "running"

    def test_get_status_missing_run_returns_404(self, client):
        """When run does not exist, then status endpoint returns 404."""
        response = client.get("/api/runs/nonexistent/status")
        assert response.status_code == 404


# ═══════════════════════════════════════════════════════════════
# 4. EXPORT HTML
# ═══════════════════════════════════════════════════════════════


class TestRunExport:
    """Given a completed run, HTML export should work."""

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

    def _make_run(self, run_id="run-1", **overrides) -> TestRun:
        defaults = dict(
            id=run_id,
            scenario_file_id="file-1",
            scenario_file_name="test.yaml",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=3,
        )
        defaults.update(overrides)
        return TestRun(**defaults)

    def test_export_html_success(self, client):
        """When run has html_export, then HTML content is returned."""
        from app.core.state import app_state

        run = self._make_run(html_export="<html><body>Report</body></html>")
        app_state._runs["run-1"] = run

        response = client.get("/api/runs/run-1/export")
        assert response.status_code == 200
        assert "Report" in response.text
        assert "content-disposition" in response.headers

    def test_export_no_html_returns_400(self, client):
        """When run has no html_export, then 400 is returned."""
        from app.core.state import app_state
        app_state._runs["run-1"] = self._make_run()

        response = client.get("/api/runs/run-1/export")
        assert response.status_code == 400

    def test_export_missing_run_returns_404(self, client):
        """When run does not exist, then 404 is returned."""
        response = client.get("/api/runs/nonexistent/export")
        assert response.status_code == 404


# ═══════════════════════════════════════════════════════════════
# 4b. EXPORT CSV
# ═══════════════════════════════════════════════════════════════


class TestRunExportCSV:
    """Given a completed run, CSV export should work."""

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

    def _make_run(self, run_id="run-1", **overrides) -> TestRun:
        defaults = dict(
            id=run_id,
            scenario_file_id="file-1",
            scenario_file_name="test.yaml",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=3,
        )
        defaults.update(overrides)
        return TestRun(**defaults)

    def test_export_csv_success(self, client):
        """Given a completed run with results, when CSV export is requested, then correct CSV is returned."""
        from app.core.state import app_state

        run = self._make_run(status=RunStatus.COMPLETED)
        run.results["100_1"] = ScenarioResult(
            testrail_id=100, scenario_name="Test Scenario", iteration=1,
            prompt="Show top 5 shareholders",
            status=ScenarioStatus.PASSED, judge_verdict="pass",
            duration_ms=1500, tool_calls=["search", "summarize"],
        )
        run.results["101_1"] = ScenarioResult(
            testrail_id=101, scenario_name="Failing Scenario", iteration=1,
            status=ScenarioStatus.FAILED, judge_verdict="fail",
            failure_type="wrong_answer", judge_reasoning="Incorrect data",
            duration_ms=2000,
        )
        app_state._runs["run-1"] = run

        response = client.get("/api/runs/run-1/export/csv")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/csv")
        assert "content-disposition" in response.headers

        lines = response.text.strip().split("\n")
        assert len(lines) == 3  # header + 2 data rows
        # Verify header matches HTML dashboard columns
        assert "Scenario ID" in lines[0]
        assert "Prompt" in lines[0]
        assert "Tools Called" in lines[0]
        assert "Judge Reasoning" in lines[0]
        assert "Factual Grounding Status" in lines[0]
        assert "E2E Latency" in lines[0]
        # Verify data rows contain prompt and scenario info
        assert "Test Scenario" in lines[1]
        assert "Show top 5 shareholders" in lines[1]
        assert "search, summarize" in lines[1]
        assert "Failing Scenario" in lines[2]

    def test_export_csv_not_found(self, client):
        """Given no run exists, when CSV export is requested, then 404 is returned."""
        response = client.get("/api/runs/nonexistent/export/csv")
        assert response.status_code == 404

    def test_export_csv_not_completed(self, client):
        """Given a pending run, when CSV export is requested, then 400 is returned."""
        from app.core.state import app_state
        app_state._runs["run-1"] = self._make_run(status=RunStatus.RUNNING)

        response = client.get("/api/runs/run-1/export/csv")
        assert response.status_code == 400


# ═══════════════════════════════════════════════════════════════
# 5. CANCEL AND DELETE
# ═══════════════════════════════════════════════════════════════


class TestCancelAndDelete:
    """Given runs in various states, cancel and delete should enforce rules."""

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

    def _make_run(self, run_id="run-1", **overrides) -> TestRun:
        defaults = dict(
            id=run_id,
            scenario_file_id="file-1",
            scenario_file_name="test.yaml",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=3,
        )
        defaults.update(overrides)
        return TestRun(**defaults)

    def test_cancel_running_run(self, client):
        """When a RUNNING run is cancelled, then status becomes CANCELLED."""
        from app.core.state import app_state
        app_state._runs["run-1"] = self._make_run(status=RunStatus.RUNNING)

        with patch("app.api.runs.test_executor") as mock_exec:
            mock_exec.cancel_run = MagicMock()
            response = client.post("/api/runs/run-1/cancel")

        assert response.status_code == 200
        assert app_state._runs["run-1"].status == RunStatus.CANCELLED

    def test_cancel_completed_run_returns_400(self, client):
        """When a COMPLETED run is cancelled, then 400 is returned."""
        from app.core.state import app_state
        app_state._runs["run-1"] = self._make_run(status=RunStatus.COMPLETED)

        response = client.post("/api/runs/run-1/cancel")
        assert response.status_code == 400

    def test_cancel_missing_run_returns_404(self, client):
        """When cancelling a missing run, then 404 is returned."""
        response = client.post("/api/runs/nonexistent/cancel")
        assert response.status_code == 404

    def test_delete_completed_run(self, client):
        """When a COMPLETED run is deleted, then it is removed."""
        from app.core.state import app_state
        app_state._runs["run-1"] = self._make_run(status=RunStatus.COMPLETED)

        response = client.delete("/api/runs/run-1")
        assert response.status_code == 200
        assert "run-1" not in app_state._runs

    def test_delete_running_run_returns_400(self, client):
        """When a RUNNING run is deleted, then 400 is returned."""
        from app.core.state import app_state
        app_state._runs["run-1"] = self._make_run(status=RunStatus.RUNNING)

        response = client.delete("/api/runs/run-1")
        assert response.status_code == 400

    def test_delete_missing_run_returns_404(self, client):
        """When deleting a missing run, then 404 is returned."""
        response = client.delete("/api/runs/nonexistent")
        assert response.status_code == 404


# ═══════════════════════════════════════════════════════════════
# 6. AGENT RESPONSE IN RUN DETAIL
# ═══════════════════════════════════════════════════════════════


class TestAgentResponseField:
    """Given scenario results with agent responses, the detail endpoint should expose them."""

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

    def _make_run(self, run_id="run-1", **overrides) -> TestRun:
        defaults = dict(
            id=run_id,
            scenario_file_id="file-1",
            scenario_file_name="test.yaml",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=3,
            status=RunStatus.COMPLETED,
        )
        defaults.update(overrides)
        return TestRun(**defaults)

    def test_agent_response_included_in_result(self, client):
        """Given a result with raw_response, when detail is fetched, then agent_response is returned."""
        from app.core.state import app_state

        run = self._make_run()
        run.results["100_1"] = ScenarioResult(
            testrail_id=100,
            scenario_name="Who are my top 5 shareholders?",
            iteration=1,
            status=ScenarioStatus.NEEDS_REVIEW,
            raw_response="Here are the top 5 shareholders by position size: 1. Vanguard Group 8.2%...",
            judge_reasoning="Response lists shareholders but does not rank by current position size.",
            judge_criteria=["QAgent must provide top 5 ranked by position size"],
            criteria_verdicts=["needs_review"],
        )
        app_state._runs["run-1"] = run

        response = client.get("/api/runs/run-1")
        assert response.status_code == 200
        data = response.json()
        result = data["results"][0]

        assert result["agent_response"] == "Here are the top 5 shareholders by position size: 1. Vanguard Group 8.2%..."

    def test_agent_response_none_when_not_available(self, client):
        """Given a result without raw_response, when detail is fetched, then agent_response is null."""
        from app.core.state import app_state

        run = self._make_run()
        run.results["100_1"] = ScenarioResult(
            testrail_id=100,
            scenario_name="Test Scenario",
            iteration=1,
            status=ScenarioStatus.PASSED,
        )
        app_state._runs["run-1"] = run

        response = client.get("/api/runs/run-1")
        assert response.status_code == 200
        result = response.json()["results"][0]
        assert result["agent_response"] is None

    def test_agent_response_and_judge_reasoning_both_present(self, client):
        """Given a result with both fields, when fetched, then both are returned correctly."""
        from app.core.state import app_state

        agent_text = "The stock closed at $182.50 yesterday."
        reasoning = "The response provides the closing price but omits the date context."

        run = self._make_run()
        run.results["200_1"] = ScenarioResult(
            testrail_id=200,
            scenario_name="What is the latest closed stock price of NVIDIA?",
            iteration=1,
            status=ScenarioStatus.FAILED,
            raw_response=agent_text,
            judge_reasoning=reasoning,
            judge_criteria=["QAgent must provide the current closing stock price with date"],
            criteria_verdicts=["fail"],
        )
        app_state._runs["run-1"] = run

        response = client.get("/api/runs/run-1")
        assert response.status_code == 200
        result = response.json()["results"][0]

        assert result["agent_response"] == agent_text
        assert result["judge_reasoning"] == reasoning
