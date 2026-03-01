"""
Tests for Scenarios API router.

Covers:
  1. Validate endpoint (YAML, CSV, bad extension, no filename, oversize)
  2. Upload endpoint (success, invalid content, CSV conversion)
  3. File CRUD (list, get, get missing, delete, delete missing)
"""
import os
import sys
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.state import UploadedFile


# ═══════════════════════════════════════════════════════════════
# 1. VALIDATE ENDPOINT
# ═══════════════════════════════════════════════════════════════


class TestValidateEndpoint:
    """Given the scenarios validate endpoint, validation logic should work."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.api.scenarios import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router, prefix="/api/scenarios")
        return TestClient(app)

    def test_validate_yaml_success(self, client):
        """When a valid YAML file is uploaded, then validation result is returned."""
        from app.schemas.scenarios import ValidationResult

        mock_result = ValidationResult(valid=True, scenario_count=2, scenarios=[])

        with patch("app.api.scenarios.yaml_validator") as mock_val, \
             patch("app.api.scenarios.settings") as mock_settings:
            mock_settings.MAX_UPLOAD_SIZE_MB = 10
            mock_val.validate.return_value = mock_result

            response = client.post(
                "/api/scenarios/validate",
                files={"file": ("test.yaml", b"scenarios:\n  - name: test", "text/yaml")},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True
        assert data["scenario_count"] == 2

    def test_validate_csv_delegates_to_csv_validator(self, client):
        """When a CSV file is uploaded, then csv_validator is called."""
        from app.schemas.scenarios import ValidationResult

        mock_result = ValidationResult(valid=True, scenario_count=1, scenarios=[])

        with patch("app.api.scenarios.csv_validator") as mock_csv, \
             patch("app.api.scenarios.settings") as mock_settings:
            mock_settings.MAX_UPLOAD_SIZE_MB = 10
            mock_csv.validate.return_value = (mock_result, "yaml_content")

            response = client.post(
                "/api/scenarios/validate",
                files={"file": ("test.csv", b"col1,col2\nval1,val2", "text/csv")},
            )

        assert response.status_code == 200
        mock_csv.validate.assert_called_once()

    def test_validate_no_filename_returns_400(self, client):
        """When upload has no filename, then 400 is returned."""
        response = client.post(
            "/api/scenarios/validate",
            files={"file": ("", b"content", "application/octet-stream")},
        )
        assert response.status_code in (400, 422)

    def test_validate_wrong_extension_returns_400(self, client):
        """When file has wrong extension, then 400 is returned."""
        with patch("app.api.scenarios.settings") as mock_settings:
            mock_settings.MAX_UPLOAD_SIZE_MB = 10

            response = client.post(
                "/api/scenarios/validate",
                files={"file": ("test.txt", b"content", "text/plain")},
            )

        assert response.status_code == 400
        assert "YAML" in response.json()["detail"] or "yaml" in response.json()["detail"].lower()

    def test_validate_oversized_returns_400(self, client):
        """When file exceeds size limit, then 400 is returned."""
        with patch("app.api.scenarios.settings") as mock_settings:
            mock_settings.MAX_UPLOAD_SIZE_MB = 0  # 0 MB — any file is too large

            response = client.post(
                "/api/scenarios/validate",
                files={"file": ("test.yaml", b"some content", "text/yaml")},
            )

        assert response.status_code == 400
        assert "exceeds" in response.json()["detail"].lower()


# ═══════════════════════════════════════════════════════════════
# 2. UPLOAD ENDPOINT
# ═══════════════════════════════════════════════════════════════


class TestUploadEndpoint:
    """Given the scenarios upload endpoint, file saving should work."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.api.scenarios import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router, prefix="/api/scenarios")
        return TestClient(app)

    @pytest.fixture(autouse=True)
    def reset_state(self):
        from app.core.state import app_state
        app_state._files.clear()
        yield
        app_state._files.clear()

    def test_upload_yaml_success(self, client, tmp_path):
        """When a valid YAML file is uploaded, then it is saved and state is populated."""
        from app.schemas.scenarios import ValidationResult, ScenarioSummary

        scenario = ScenarioSummary(
            testrail_id=100, name="Test", description="desc",
            markers=[], max_turns=5,
        )
        mock_result = ValidationResult(
            valid=True, scenario_count=1, scenarios=[scenario],
        )

        with patch("app.api.scenarios.yaml_validator") as mock_val, \
             patch("app.api.scenarios.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = str(tmp_path)
            mock_settings.MAX_UPLOAD_SIZE_MB = 10
            mock_val.validate.return_value = mock_result

            response = client.post(
                "/api/scenarios/upload",
                files={"file": ("test.yaml", b"scenarios:\n  - name: test", "text/yaml")},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["filename"] == "test.yaml"
        assert data["scenario_count"] == 1
        assert "id" in data

    def test_upload_invalid_content_returns_400(self, client, tmp_path):
        """When YAML validation fails, then 400 is returned."""
        from app.schemas.scenarios import ValidationResult, ValidationError

        mock_result = ValidationResult(
            valid=False, scenario_count=0,
            errors=[ValidationError(scenario_index=0, message="bad yaml")],
        )

        with patch("app.api.scenarios.yaml_validator") as mock_val, \
             patch("app.api.scenarios.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = str(tmp_path)
            mock_settings.MAX_UPLOAD_SIZE_MB = 10
            mock_val.validate.return_value = mock_result

            response = client.post(
                "/api/scenarios/upload",
                files={"file": ("test.yaml", b"invalid: yaml", "text/yaml")},
            )

        assert response.status_code == 400

    def test_upload_csv_converts_to_yaml(self, client, tmp_path):
        """When a CSV is uploaded, then it is converted and saved as .yaml."""
        from app.schemas.scenarios import ValidationResult, ScenarioSummary

        scenario = ScenarioSummary(
            testrail_id=101, name="CSV Test", description="desc",
            markers=[], max_turns=3,
        )
        mock_result = ValidationResult(
            valid=True, scenario_count=1, scenarios=[scenario],
        )

        with patch("app.api.scenarios.csv_validator") as mock_csv, \
             patch("app.api.scenarios.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = str(tmp_path)
            mock_settings.MAX_UPLOAD_SIZE_MB = 10
            mock_csv.validate.return_value = (mock_result, "converted: yaml")

            response = client.post(
                "/api/scenarios/upload",
                files={"file": ("test.csv", b"col1,col2\nv1,v2", "text/csv")},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["filename"].endswith(".yaml")


# ═══════════════════════════════════════════════════════════════
# 3. FILES CRUD
# ═══════════════════════════════════════════════════════════════


class TestFilesCRUD:
    """Given scenario files in state, CRUD endpoints should work."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.api.scenarios import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router, prefix="/api/scenarios")
        return TestClient(app)

    @pytest.fixture(autouse=True)
    def reset_state(self):
        from app.core.state import app_state
        app_state._files.clear()
        yield
        app_state._files.clear()

    def test_list_files_empty(self, client):
        """When no files exist, then empty list is returned."""
        response = client.get("/api/scenarios/files")
        assert response.status_code == 200
        assert response.json() == []

    def test_list_files_with_items(self, client):
        """When files exist, then they are returned."""
        from app.core.state import app_state

        app_state._files["f1"] = UploadedFile(
            id="f1", filename="a.yaml", file_path="/tmp/a.yaml",
            file_size=100, scenario_count=2,
            scenarios_summary=[{"testrail_id": 1, "name": "s1"}],
        )

        response = client.get("/api/scenarios/files")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == "f1"

    def test_get_file_by_id(self, client):
        """When a file exists, then get returns it."""
        from app.core.state import app_state

        app_state._files["f1"] = UploadedFile(
            id="f1", filename="a.yaml", file_path="/tmp/a.yaml",
            file_size=100, scenario_count=1,
            scenarios_summary=[
                {"testrail_id": 1, "name": "s1", "description": "d",
                 "markers": [], "max_turns": 5, "is_unscripted": False,
                 "has_file_attachment": False},
            ],
        )

        response = client.get("/api/scenarios/files/f1")
        assert response.status_code == 200
        assert response.json()["id"] == "f1"

    def test_get_missing_file_returns_404(self, client):
        """When file does not exist, then 404 is returned."""
        response = client.get("/api/scenarios/files/nonexistent")
        assert response.status_code == 404

    def test_delete_file_success(self, client, tmp_path):
        """When a file is deleted, then it is removed from state and disk."""
        from app.core.state import app_state

        real_file = tmp_path / "test.yaml"
        real_file.write_text("content")

        app_state._files["f1"] = UploadedFile(
            id="f1", filename="test.yaml", file_path=str(real_file),
            file_size=7, scenario_count=1, scenarios_summary=[],
        )

        response = client.delete("/api/scenarios/files/f1")
        assert response.status_code == 200
        assert "deleted" in response.json()["message"].lower()
        assert not real_file.exists()

    def test_delete_missing_file_returns_404(self, client):
        """When deleting a missing file, then 404 is returned."""
        response = client.delete("/api/scenarios/files/nonexistent")
        assert response.status_code == 404
