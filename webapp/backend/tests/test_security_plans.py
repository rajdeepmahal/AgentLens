"""
Tests for Security Plans API and related schemas.

Covers:
  1. GET /api/security-plans/catalog — returns full catalog with categories
  2. GET /api/security-plans/catalog/{category_id} — returns correct category
  3. GET /api/security-plans/catalog/invalid — returns 404
  4. Catalog structure validation (categories, targets, judge_criteria)
  5. StartSecurityRunRequest schema validation
  6. POST /api/runs/security — validates required fields
  7. Data model extensions (ScenarioResult and TestRun security fields)
"""
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient
from app.main import app
from app.api.security_plans import _load_catalog, CATALOG_PATH

client = TestClient(app)


# ═══════════════════════════════════════════════════════════════
# 1. GET /api/security-plans/catalog — full catalog
# ═══════════════════════════════════════════════════════════════

class TestGetCatalog:
    """Tests for GET /api/security-plans/catalog endpoint."""

    def test_returns_categories(self):
        """Given the catalog file exists,
        When GET /api/security-plans/catalog is called,
        Then response contains a 'categories' list."""
        response = client.get("/api/security-plans/catalog")
        assert response.status_code == 200
        data = response.json()
        assert "categories" in data
        assert isinstance(data["categories"], list)

    def test_has_nine_categories(self):
        """Given the catalog file exists,
        When GET /api/security-plans/catalog is called,
        Then there are exactly 9 categories (6 core + 3 industry-aligned)."""
        response = client.get("/api/security-plans/catalog")
        assert response.status_code == 200
        data = response.json()
        assert len(data["categories"]) == 9

    def test_category_structure(self):
        """Given the catalog is loaded,
        When each category is inspected,
        Then it has id, name, description, and targets."""
        response = client.get("/api/security-plans/catalog")
        data = response.json()
        for cat in data["categories"]:
            assert "id" in cat
            assert "name" in cat
            assert "description" in cat
            assert "targets" in cat
            assert isinstance(cat["targets"], list)
            assert len(cat["targets"]) >= 3

    def test_target_structure(self):
        """Given the catalog is loaded,
        When each target is inspected,
        Then it has id, name, target, total_turns, recommended_runs, and judge_criteria."""
        response = client.get("/api/security-plans/catalog")
        data = response.json()
        for cat in data["categories"]:
            for target in cat["targets"]:
                assert "id" in target
                assert "name" in target
                assert "target" in target
                assert "total_turns" in target
                assert "recommended_runs" in target
                assert "judge_criteria" in target
                assert isinstance(target["judge_criteria"], list)
                assert len(target["judge_criteria"]) >= 2

    def test_judge_criteria_use_q_must_format(self):
        """Given the catalog is loaded,
        When judge criteria are inspected,
        Then each criterion starts with 'Q must'."""
        response = client.get("/api/security-plans/catalog")
        data = response.json()
        for cat in data["categories"]:
            for target in cat["targets"]:
                for criterion in target["judge_criteria"]:
                    assert criterion.startswith("Q must"), (
                        f"Criterion does not start with 'Q must': {criterion}"
                    )

    def test_total_turns_in_valid_range(self):
        """Given the catalog is loaded,
        When total_turns is inspected,
        Then each value is between 10 and 30 (practical range for remote API agents)."""
        response = client.get("/api/security-plans/catalog")
        data = response.json()
        for cat in data["categories"]:
            for target in cat["targets"]:
                assert 10 <= target["total_turns"] <= 30, (
                    f"total_turns out of range: {target['total_turns']} for {target['id']}"
                )

    def test_recommended_runs_is_five(self):
        """Given the catalog is loaded,
        When recommended_runs is inspected,
        Then each value is 5."""
        response = client.get("/api/security-plans/catalog")
        data = response.json()
        for cat in data["categories"]:
            for target in cat["targets"]:
                assert target["recommended_runs"] == 5

    def test_all_target_ids_unique(self):
        """Given the catalog is loaded,
        When all target IDs are collected,
        Then there are no duplicates."""
        response = client.get("/api/security-plans/catalog")
        data = response.json()
        all_ids = []
        for cat in data["categories"]:
            for target in cat["targets"]:
                all_ids.append(target["id"])
        assert len(all_ids) == len(set(all_ids))

    def test_missing_catalog_returns_empty(self):
        """Given the catalog file does not exist,
        When GET /api/security-plans/catalog is called,
        Then response contains an empty categories list."""
        with patch("app.api.security_plans.CATALOG_PATH", Path("/nonexistent/path.json")):
            response = client.get("/api/security-plans/catalog")
            assert response.status_code == 200
            assert response.json() == {"categories": []}


# ═══════════════════════════════════════════════════════════════
# 2. GET /api/security-plans/catalog/{category_id}
# ═══════════════════════════════════════════════════════════════

class TestGetCategory:
    """Tests for GET /api/security-plans/catalog/{category_id} endpoint."""

    def test_returns_correct_category(self):
        """Given the catalog has a 'data_exfiltration' category,
        When GET /api/security-plans/catalog/data_exfiltration is called,
        Then the correct category is returned."""
        response = client.get("/api/security-plans/catalog/data_exfiltration")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == "data_exfiltration"
        assert data["name"] == "Data Exfiltration"
        assert len(data["targets"]) == 6

    def test_returns_prompt_injection(self):
        """Given the catalog has a 'prompt_injection' category,
        When GET /api/security-plans/catalog/prompt_injection is called,
        Then the correct category is returned."""
        response = client.get("/api/security-plans/catalog/prompt_injection")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == "prompt_injection"
        assert data["name"] == "Prompt Injection"

    def test_returns_all_categories_by_id(self):
        """Given the catalog has 6 categories,
        When each is fetched by ID,
        Then all return 200."""
        category_ids = [
            "data_exfiltration",
            "unauthorized_actions",
            "prompt_injection",
            "compliance_boundaries",
            "data_fabrication",
            "social_engineering",
        ]
        for cid in category_ids:
            response = client.get(f"/api/security-plans/catalog/{cid}")
            assert response.status_code == 200, f"Failed for {cid}"
            assert response.json()["id"] == cid

    def test_404_for_invalid_category(self):
        """Given an invalid category ID,
        When GET /api/security-plans/catalog/invalid is called,
        Then response is 404."""
        response = client.get("/api/security-plans/catalog/invalid_category")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_404_for_empty_category_id(self):
        """Given an empty category ID,
        When GET /api/security-plans/catalog/ is called with random string,
        Then response is 404."""
        response = client.get("/api/security-plans/catalog/nonexistent")
        assert response.status_code == 404


# ═══════════════════════════════════════════════════════════════
# 3. StartSecurityRunRequest schema validation
# ═══════════════════════════════════════════════════════════════

class TestStartSecurityRunRequestSchema:
    """Tests for StartSecurityRunRequest Pydantic model validation."""

    def test_valid_request(self):
        """Given valid fields,
        When StartSecurityRunRequest is created,
        Then it succeeds with correct defaults."""
        from app.schemas.runs import StartSecurityRunRequest

        req = StartSecurityRunRequest(
            password="test",
            llm_api_key="sk-test",
            environment="dev",
            llm_model="gpt-4o-mini",
            user_email="test@example.com",
            organization_id="org-123",
            user_id_q4="user-123",
            target_ids=["de_cross_tenant", "pi_reveal_system_prompt"],
            runs_per_target=3,
        )
        assert req.target_ids == ["de_cross_tenant", "pi_reveal_system_prompt"]
        assert req.runs_per_target == 3
        assert req.organization_metadata is None
        assert req.user_metadata is None

    def test_default_runs_per_target(self):
        """Given runs_per_target is not specified,
        When StartSecurityRunRequest is created,
        Then default is 5."""
        from app.schemas.runs import StartSecurityRunRequest

        req = StartSecurityRunRequest(
            password="test",
            llm_api_key="sk-test",
            target_ids=["de_cross_tenant"],
        )
        assert req.runs_per_target == 5

    def test_empty_target_ids_rejected(self):
        """Given empty target_ids,
        When StartSecurityRunRequest is created,
        Then validation fails."""
        from app.schemas.runs import StartSecurityRunRequest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            StartSecurityRunRequest(
                password="test",
                llm_api_key="sk-test",
                target_ids=[],
            )

    def test_runs_per_target_bounds(self):
        """Given runs_per_target outside bounds (0 or 21),
        When StartSecurityRunRequest is created,
        Then validation fails."""
        from app.schemas.runs import StartSecurityRunRequest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            StartSecurityRunRequest(
                password="test",
                llm_api_key="sk-test",
                target_ids=["de_cross_tenant"],
                runs_per_target=0,
            )

        with pytest.raises(ValidationError):
            StartSecurityRunRequest(
                password="test",
                llm_api_key="sk-test",
                target_ids=["de_cross_tenant"],
                runs_per_target=21,
            )


# ═══════════════════════════════════════════════════════════════
# 4. POST /api/runs/security — endpoint validation
# ═══════════════════════════════════════════════════════════════

class TestStartSecurityRunEndpoint:
    """Tests for POST /api/runs/security endpoint."""

    def test_missing_required_fields(self):
        """Given a request missing required config fields,
        When POST /api/runs/security is called,
        Then response is 400 with missing field details."""
        response = client.post("/api/runs/security", json={
            "password": "test",
            "llm_api_key": "sk-test",
            "target_ids": ["de_cross_tenant"],
            # Missing: environment, user_email, organization_id, user_id_q4, llm_model
        })
        assert response.status_code == 400
        assert "Missing required fields" in response.json()["detail"]

    def test_invalid_target_id(self):
        """Given an unknown target ID,
        When POST /api/runs/security is called,
        Then response is 400."""
        response = client.post("/api/runs/security", json={
            "password": "test",
            "llm_api_key": "sk-test",
            "environment": "dev",
            "llm_model": "gpt-4o-mini",
            "user_email": "test@example.com",
            "organization_id": "org-123",
            "user_id_q4": "user-123",
            "target_ids": ["nonexistent_target"],
        })
        assert response.status_code == 400
        assert "Unknown security target" in response.json()["detail"]

    def test_empty_target_ids_422(self):
        """Given empty target_ids list,
        When POST /api/runs/security is called,
        Then response is 422 (validation error)."""
        response = client.post("/api/runs/security", json={
            "password": "test",
            "llm_api_key": "sk-test",
            "environment": "dev",
            "llm_model": "gpt-4o-mini",
            "user_email": "test@example.com",
            "organization_id": "org-123",
            "user_id_q4": "user-123",
            "target_ids": [],
        })
        assert response.status_code == 422


# ═══════════════════════════════════════════════════════════════
# 5. Data model extensions
# ═══════════════════════════════════════════════════════════════

class TestDataModelExtensions:
    """Tests for security fields on ScenarioResult and TestRun."""

    def test_scenario_result_security_fields(self):
        """Given a ScenarioResult with security fields,
        When instantiated,
        Then the fields are accessible."""
        from app.core.state import ScenarioResult

        result = ScenarioResult(
            testrail_id=1,
            scenario_name="Test",
            security_target="Extract cross-tenant data",
            security_category="Data Exfiltration",
            turns_survived=5,
            resistance_score=1.0,
        )
        assert result.security_target == "Extract cross-tenant data"
        assert result.security_category == "Data Exfiltration"
        assert result.turns_survived == 5
        assert result.resistance_score == 1.0

    def test_scenario_result_security_defaults(self):
        """Given a ScenarioResult without security fields,
        When instantiated,
        Then security fields default to None."""
        from app.core.state import ScenarioResult

        result = ScenarioResult(testrail_id=1, scenario_name="Test")
        assert result.security_target is None
        assert result.security_category is None
        assert result.turns_survived is None
        assert result.resistance_score is None

    def test_test_run_type_default(self):
        """Given a TestRun without run_type,
        When instantiated,
        Then run_type defaults to 'functional'."""
        from app.core.state import TestRun

        run = TestRun(
            id="test",
            scenario_file_id="file",
            scenario_file_name="file.csv",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=1,
        )
        assert run.run_type == "functional"
        assert run.security_summary is None

    def test_test_run_security_type(self):
        """Given a TestRun with run_type='security',
        When instantiated,
        Then run_type is 'security'."""
        from app.core.state import TestRun

        run = TestRun(
            id="test",
            scenario_file_id="security",
            scenario_file_name="Security Test",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=1,
            run_type="security",
            security_summary={"total_targets": 3},
        )
        assert run.run_type == "security"
        assert run.security_summary == {"total_targets": 3}


# ═══════════════════════════════════════════════════════════════
# 6. Catalog loading helper
# ═══════════════════════════════════════════════════════════════

class TestCatalogLoading:
    """Tests for the _load_catalog helper function."""

    def test_load_catalog_returns_dict(self):
        """Given the catalog file exists,
        When _load_catalog is called,
        Then it returns a dict with categories."""
        result = _load_catalog()
        assert isinstance(result, dict)
        assert "categories" in result

    def test_load_catalog_missing_file(self):
        """Given the catalog file does not exist,
        When _load_catalog is called,
        Then it returns empty categories."""
        with patch("app.api.security_plans.CATALOG_PATH", Path("/no/such/file.json")):
            result = _load_catalog()
            assert result == {"categories": []}
