"""
Tests for Ground Truth API router.

Covers:
  1. Dataset upload (CSV, XLSX, no filename, wrong ext, oversize, parse failure)
  2. Dictionary upload (CSV success, wrong ext)
  3. Ground truth file CRUD (list, get, get missing, delete, delete missing)
"""
import os
import sys
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.state import UploadedGroundTruth


# ═══════════════════════════════════════════════════════════════
# 1. DATASET UPLOAD
# ═══════════════════════════════════════════════════════════════


class TestUploadDataset:
    """Given the dataset upload endpoint, file parsing and storage should work."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.api.ground_truth import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router, prefix="/api/ground-truth")
        return TestClient(app)

    @pytest.fixture(autouse=True)
    def reset_state(self):
        from app.core.state import app_state
        app_state._ground_truth.clear()
        yield
        app_state._ground_truth.clear()

    def _mock_parse_result(self):
        return SimpleNamespace(
            row_count=5,
            col_count=3,
            columns=["col1", "col2", "col3"],
            preview_rows=[{"col1": "a", "col2": "b", "col3": "c"}],
        )

    def test_csv_upload_success(self, client, tmp_path):
        """When a valid CSV is uploaded, then it is parsed and stored."""
        with patch("app.api.ground_truth.ground_truth_parser") as mock_parser, \
             patch("app.api.ground_truth.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = str(tmp_path)
            mock_settings.MAX_UPLOAD_SIZE_MB = 10
            mock_parser.parse.return_value = self._mock_parse_result()

            response = client.post(
                "/api/ground-truth/upload/dataset",
                files={"file": ("data.csv", b"col1,col2\na,b", "text/csv")},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["filename"] == "data.csv"
        assert data["row_count"] == 5
        assert data["file_type"] == "csv"

    def test_xlsx_upload_success(self, client, tmp_path):
        """When a valid XLSX is uploaded, then it is parsed and stored."""
        with patch("app.api.ground_truth.ground_truth_parser") as mock_parser, \
             patch("app.api.ground_truth.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = str(tmp_path)
            mock_settings.MAX_UPLOAD_SIZE_MB = 10
            mock_parser.parse.return_value = self._mock_parse_result()

            response = client.post(
                "/api/ground-truth/upload/dataset",
                files={"file": ("data.xlsx", b"fake xlsx content", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            )

        assert response.status_code == 200
        assert response.json()["file_type"] == "xlsx"

    def test_no_filename_returns_400(self, client, tmp_path):
        """When upload has no filename, then 400 is returned."""
        response = client.post(
            "/api/ground-truth/upload/dataset",
            files={"file": ("", b"content", "application/octet-stream")},
        )
        assert response.status_code in (400, 422)

    def test_wrong_extension_returns_400(self, client, tmp_path):
        """When file has unsupported extension, then 400 is returned."""
        with patch("app.api.ground_truth.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = str(tmp_path)
            mock_settings.MAX_UPLOAD_SIZE_MB = 10

            response = client.post(
                "/api/ground-truth/upload/dataset",
                files={"file": ("data.mp4", b"\x00\x00", "video/mp4")},
            )

        assert response.status_code == 400

    def test_oversized_returns_400(self, client, tmp_path):
        """When file exceeds size limit, then 400 is returned."""
        with patch("app.api.ground_truth.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = str(tmp_path)
            mock_settings.MAX_UPLOAD_SIZE_MB = 0

            response = client.post(
                "/api/ground-truth/upload/dataset",
                files={"file": ("data.csv", b"content", "text/csv")},
            )

        assert response.status_code == 400
        assert "exceeds" in response.json()["detail"].lower()

    def test_parse_failure_returns_400(self, client, tmp_path):
        """When parser raises exception, then 400 is returned."""
        with patch("app.api.ground_truth.ground_truth_parser") as mock_parser, \
             patch("app.api.ground_truth.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = str(tmp_path)
            mock_settings.MAX_UPLOAD_SIZE_MB = 10
            mock_parser.parse.side_effect = ValueError("Cannot parse")

            response = client.post(
                "/api/ground-truth/upload/dataset",
                files={"file": ("data.csv", b"bad,data", "text/csv")},
            )

        assert response.status_code == 400
        assert "parse" in response.json()["detail"].lower()


# ═══════════════════════════════════════════════════════════════
# 2. DICTIONARY UPLOAD
# ═══════════════════════════════════════════════════════════════


class TestUploadDictionary:
    """Given the dictionary upload endpoint, file handling should work."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.api.ground_truth import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router, prefix="/api/ground-truth")
        return TestClient(app)

    @pytest.fixture(autouse=True)
    def reset_state(self):
        from app.core.state import app_state
        app_state._ground_truth.clear()
        yield
        app_state._ground_truth.clear()

    def test_csv_dictionary_success(self, client, tmp_path):
        """When a valid CSV dictionary is uploaded, then it is stored."""
        mock_result = SimpleNamespace(
            row_count=3, col_count=2,
            columns=["term", "synonym"],
            preview_rows=[{"term": "revenue", "synonym": "sales"}],
        )

        with patch("app.api.ground_truth.ground_truth_parser") as mock_parser, \
             patch("app.api.ground_truth.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = str(tmp_path)
            mock_settings.MAX_UPLOAD_SIZE_MB = 10
            mock_parser.parse.return_value = mock_result

            response = client.post(
                "/api/ground-truth/upload/dictionary",
                files={"file": ("dict.csv", b"term,synonym\nrev,sales", "text/csv")},
            )

        assert response.status_code == 200
        assert response.json()["row_count"] == 3

    def test_wrong_ext_for_dictionary_returns_400(self, client, tmp_path):
        """When a PDF is uploaded as dictionary, then 400 is returned."""
        with patch("app.api.ground_truth.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = str(tmp_path)
            mock_settings.MAX_UPLOAD_SIZE_MB = 10

            response = client.post(
                "/api/ground-truth/upload/dictionary",
                files={"file": ("dict.pdf", b"%PDF-1.4", "application/pdf")},
            )

        assert response.status_code == 400


# ═══════════════════════════════════════════════════════════════
# 3. GROUND TRUTH FILE CRUD
# ═══════════════════════════════════════════════════════════════


class TestGroundTruthCRUD:
    """Given ground truth files in state, CRUD endpoints should work."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.api.ground_truth import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router, prefix="/api/ground-truth")
        return TestClient(app)

    @pytest.fixture(autouse=True)
    def reset_state(self):
        from app.core.state import app_state
        app_state._ground_truth.clear()
        yield
        app_state._ground_truth.clear()

    def _make_gt(self, gt_id="gt-1") -> UploadedGroundTruth:
        return UploadedGroundTruth(
            id=gt_id,
            filename="data.csv",
            file_path="/tmp/data.csv",
            file_size=1024,
            row_count=5,
            column_count=3,
            columns=["c1", "c2", "c3"],
            preview_rows=[{"c1": "a"}],
            file_type="csv",
        )

    def test_list_empty(self, client):
        """When no ground truth files exist, then empty list is returned."""
        response = client.get("/api/ground-truth/files")
        assert response.status_code == 200
        assert response.json() == []

    def test_list_with_items(self, client):
        """When files exist, then they are listed."""
        from app.core.state import app_state
        app_state._ground_truth["gt-1"] = self._make_gt()

        response = client.get("/api/ground-truth/files")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == "gt-1"

    def test_get_by_id(self, client):
        """When a ground truth file exists, then get returns it."""
        from app.core.state import app_state
        app_state._ground_truth["gt-1"] = self._make_gt()

        response = client.get("/api/ground-truth/files/gt-1")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == "gt-1"
        assert data["row_count"] == 5

    def test_get_missing_returns_404(self, client):
        """When file does not exist, then 404 is returned."""
        response = client.get("/api/ground-truth/files/nonexistent")
        assert response.status_code == 404

    def test_delete_success(self, client, tmp_path):
        """When a file is deleted, then it is removed from state and disk."""
        from app.core.state import app_state

        real_file = tmp_path / "data.csv"
        real_file.write_text("col1,col2\na,b")

        gt = self._make_gt()
        gt.file_path = str(real_file)
        app_state._ground_truth["gt-1"] = gt

        response = client.delete("/api/ground-truth/files/gt-1")
        assert response.status_code == 200
        assert "deleted" in response.json()["message"].lower()
        assert not real_file.exists()

    def test_delete_missing_returns_200(self, client):
        """When deleting a missing file, then 200 is returned (idempotent — file already gone)."""
        response = client.delete("/api/ground-truth/files/nonexistent")
        assert response.status_code == 200
        assert "deleted" in response.json()["message"].lower()
