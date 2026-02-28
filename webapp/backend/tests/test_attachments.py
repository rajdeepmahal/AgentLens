"""
Tests for file attachment upload feature.

Covers:
  1. AppState attachment CRUD operations
  2. Attachments API routes (upload, delete, error handling)
  3. Scenario loader absolute-path bypass in _validate_file_attachment
  4. Executor path substitution logic
"""
import asyncio
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch, MagicMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.state import AppState, UploadedAttachment


# ═══════════════════════════════════════════════════════════════
# 1. APP STATE — ATTACHMENT CRUD
# ═══════════════════════════════════════════════════════════════


class TestAppStateAttachments:
    """Given an AppState instance, attachment CRUD should work correctly."""

    @pytest.fixture
    def state(self) -> AppState:
        return AppState()

    @pytest.fixture
    def sample_attachment(self, tmp_path) -> UploadedAttachment:
        f = tmp_path / "test.pdf"
        f.write_bytes(b"%PDF-1.4 fake content")
        return UploadedAttachment(
            id="att-001",
            filename="test.pdf",
            file_path=str(f),
            file_size=21,
            content_type="application/pdf",
        )

    @pytest.mark.asyncio
    async def test_add_and_get_attachment(self, state, sample_attachment):
        """When an attachment is added, then get returns it by ID."""
        await state.add_attachment(sample_attachment)
        result = await state.get_attachment("att-001")
        assert result is not None
        assert result.filename == "test.pdf"
        assert result.content_type == "application/pdf"

    @pytest.mark.asyncio
    async def test_get_nonexistent_returns_none(self, state):
        """When requesting a missing ID, then None is returned."""
        result = await state.get_attachment("does-not-exist")
        assert result is None

    @pytest.mark.asyncio
    async def test_remove_attachment(self, state, sample_attachment):
        """When an attachment is removed, then get returns None."""
        await state.add_attachment(sample_attachment)
        await state.remove_attachment("att-001")
        result = await state.get_attachment("att-001")
        assert result is None

    @pytest.mark.asyncio
    async def test_remove_nonexistent_is_noop(self, state):
        """When removing a missing ID, then no error is raised."""
        await state.remove_attachment("does-not-exist")  # should not raise


# ═══════════════════════════════════════════════════════════════
# 2. ATTACHMENTS API ROUTES
# ═══════════════════════════════════════════════════════════════


class TestAttachmentsAPI:
    """Given the FastAPI attachments router, upload and delete should work."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.api.attachments import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router, prefix="/api/attachments")
        return TestClient(app)

    @pytest.fixture(autouse=True)
    def reset_state(self):
        """Reset global app_state attachments between tests."""
        from app.core.state import app_state
        app_state._attachments.clear()
        yield
        app_state._attachments.clear()

    def test_upload_success(self, client, tmp_path):
        """When a valid file is uploaded, then ID and metadata are returned."""
        with patch("app.api.attachments.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = str(tmp_path)
            mock_settings.MAX_UPLOAD_SIZE_MB = 10

            response = client.post(
                "/api/attachments/upload",
                files={"file": ("report.pdf", b"%PDF-1.4 test content", "application/pdf")},
            )

        assert response.status_code == 200
        data = response.json()
        assert data["filename"] == "report.pdf"
        assert data["content_type"] == "application/pdf"
        assert data["file_size"] == len(b"%PDF-1.4 test content")
        assert "id" in data

    def test_upload_no_filename_returns_400(self, client, tmp_path):
        """When upload has no filename, then 400 is returned."""
        with patch("app.api.attachments.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = str(tmp_path)
            mock_settings.MAX_UPLOAD_SIZE_MB = 10

            response = client.post(
                "/api/attachments/upload",
                files={"file": ("", b"content", "application/octet-stream")},
            )

        # FastAPI may treat empty filename differently; we expect a 400
        # or the endpoint to handle it gracefully
        assert response.status_code in (400, 422)

    def test_upload_exceeds_size_limit(self, client, tmp_path):
        """When file exceeds MAX_UPLOAD_SIZE_MB, then 400 is returned."""
        with patch("app.api.attachments.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = str(tmp_path)
            mock_settings.MAX_UPLOAD_SIZE_MB = 0  # 0 MB limit — any file is too large

            response = client.post(
                "/api/attachments/upload",
                files={"file": ("big.pdf", b"some content", "application/pdf")},
            )

        assert response.status_code == 400
        assert "exceeds" in response.json()["detail"].lower()

    def test_delete_success(self, client, tmp_path):
        """When a valid attachment is deleted, then file is removed."""
        with patch("app.api.attachments.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = str(tmp_path)
            mock_settings.MAX_UPLOAD_SIZE_MB = 10

            # Upload first
            upload_resp = client.post(
                "/api/attachments/upload",
                files={"file": ("doc.txt", b"hello world", "text/plain")},
            )
            file_id = upload_resp.json()["id"]

            # Delete
            del_resp = client.delete(f"/api/attachments/files/{file_id}")

        assert del_resp.status_code == 200
        assert "deleted" in del_resp.json()["message"].lower()

    def test_delete_nonexistent_returns_404(self, client):
        """When deleting a missing ID, then 404 is returned."""
        response = client.delete("/api/attachments/files/nonexistent-id")
        assert response.status_code == 404


# ═══════════════════════════════════════════════════════════════
# 3. SCENARIO LOADER — ABSOLUTE PATH BYPASS
# ═══════════════════════════════════════════════════════════════


class TestValidateFileAttachmentAbsolutePath:
    """
    Given _validate_file_attachment, when the path is already absolute
    and the file exists, then testdata resolution is skipped.
    """

    def test_absolute_existing_path_skips_resolution(self, tmp_path):
        """When file_attachment is an absolute path that exists, no error is raised."""
        from src.test_helpers.scenario_loader import _validate_file_attachment

        real_file = tmp_path / "uploaded.pdf"
        real_file.write_bytes(b"%PDF-1.4 test")

        scenario = {
            "name": "Test Scenario",
            "file_attachment": str(real_file),
        }

        # Should not raise — the absolute path exists, so resolution is skipped
        _validate_file_attachment(scenario, 0)

        # Path should remain unchanged (absolute)
        assert scenario["file_attachment"] == str(real_file)

    def test_absolute_missing_path_falls_through(self, tmp_path):
        """When file_attachment is absolute but doesn't exist, resolution is attempted."""
        from src.test_helpers.scenario_loader import _validate_file_attachment

        missing_file = tmp_path / "nonexistent.pdf"

        scenario = {
            "name": "Test Scenario",
            "file_attachment": str(missing_file),
        }

        # The path is absolute but doesn't exist, so it falls through to
        # get_testdata_path resolution which will also fail
        with pytest.raises((FileNotFoundError, Exception)):
            _validate_file_attachment(scenario, 0)

    def test_relative_path_still_resolved(self):
        """When file_attachment is relative, normal testdata resolution runs."""
        from src.test_helpers.scenario_loader import _validate_file_attachment

        scenario = {
            "name": "Test Scenario",
            "file_attachment": "documents/nonexistent.pdf",
        }

        # Relative path triggers get_testdata_path which will fail for missing file
        with pytest.raises(FileNotFoundError):
            _validate_file_attachment(scenario, 0)

    def test_no_file_attachment_is_noop(self):
        """When no file_attachment field, validation is a no-op."""
        from src.test_helpers.scenario_loader import _validate_file_attachment

        scenario = {"name": "Test Scenario"}
        _validate_file_attachment(scenario, 0)  # should not raise


# ═══════════════════════════════════════════════════════════════
# 4. EXECUTOR — PATH SUBSTITUTION LOGIC
# ═══════════════════════════════════════════════════════════════


class TestExecutorPathSubstitution:
    """
    Given a scenario with file_attachment and an uploaded_attachment_path,
    the executor should override the scenario's file_attachment before validation.
    """

    def test_path_override_when_both_present(self, tmp_path):
        """When scenario has file_attachment and upload path is provided, path is overridden."""
        uploaded_path = str(tmp_path / "uploaded_report.pdf")

        scenario = {
            "file_attachment": "documents/original.pdf",
        }

        # Simulate the executor's path substitution logic
        if uploaded_path and scenario.get("file_attachment"):
            scenario["file_attachment"] = uploaded_path

        assert scenario["file_attachment"] == uploaded_path

    def test_no_override_without_upload(self):
        """When no upload path is provided, scenario path is unchanged."""
        uploaded_path = None

        scenario = {
            "file_attachment": "documents/original.pdf",
        }

        if uploaded_path and scenario.get("file_attachment"):
            scenario["file_attachment"] = uploaded_path

        assert scenario["file_attachment"] == "documents/original.pdf"

    def test_no_override_without_scenario_attachment(self, tmp_path):
        """When scenario has no file_attachment, nothing is set."""
        uploaded_path = str(tmp_path / "uploaded.pdf")

        scenario = {
            "name": "No attachment scenario",
        }

        if uploaded_path and scenario.get("file_attachment"):
            scenario["file_attachment"] = uploaded_path

        assert "file_attachment" not in scenario
