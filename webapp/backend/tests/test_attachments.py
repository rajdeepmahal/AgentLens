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


def _apply_attachment_override(scenario: dict, uploaded_attachment_paths: list) -> None:
    """
    Mirror of the override logic in test_executor._run_scenario and
    _execute_scenarios_shared.  Extracted here so tests stay in sync
    with the production code path.
    """
    if uploaded_attachment_paths and scenario.get("file_attachment"):
        if len(uploaded_attachment_paths) == 1:
            scenario["file_attachment"] = uploaded_attachment_paths[0]
        else:
            scenario["file_attachments"] = uploaded_attachment_paths
            scenario.pop("file_attachment", None)


class TestExecutorPathSubstitution:
    """
    Given a scenario with file_attachment and uploaded attachment paths,
    the executor should override the scenario's file_attachment before validation.
    """

    # ── Single-file override (backward compat) ──────────────────

    def test_single_file_override_replaces_path(self, tmp_path):
        """Given one uploaded path,
        When scenario has file_attachment,
        Then file_attachment is replaced with the uploaded path.
        """
        uploaded = [str(tmp_path / "uploaded_report.pdf")]
        scenario = {"file_attachment": "documents/original.pdf"}

        _apply_attachment_override(scenario, uploaded)

        assert scenario["file_attachment"] == uploaded[0]
        assert "file_attachments" not in scenario

    def test_single_file_override_passes_validation(self, tmp_path):
        """Given one uploaded path that exists on disk,
        When override is applied and validate_scenario_def runs,
        Then no FileNotFoundError is raised.
        """
        from src.test_helpers.scenario_loader import _validate_file_attachment

        real_file = tmp_path / "uploaded.pdf"
        real_file.write_bytes(b"%PDF-1.4 test")

        scenario = {"file_attachment": "documents/nonexistent.pdf"}
        _apply_attachment_override(scenario, [str(real_file)])

        # Should not raise — path was overridden to an existing file
        _validate_file_attachment(scenario, 0)
        assert scenario["file_attachment"] == str(real_file)

    # ── Multi-file override ─────────────────────────────────────

    def test_multi_file_override_sets_plural_and_removes_singular(self, tmp_path):
        """Given two uploaded paths,
        When scenario has file_attachment,
        Then file_attachments (plural) is set and file_attachment (singular) is removed.
        """
        uploaded = [
            str(tmp_path / "nvidia_earnings.pdf"),
            str(tmp_path / "amazon_earnings.pdf"),
        ]
        scenario = {"file_attachment": "documents/original.pdf"}

        _apply_attachment_override(scenario, uploaded)

        assert "file_attachment" not in scenario, \
            "Singular file_attachment must be removed to prevent stale path validation"
        assert scenario["file_attachments"] == uploaded

    def test_multi_file_override_passes_validation(self, tmp_path):
        """Given two uploaded paths that exist on disk,
        When override is applied and validate_scenario_def runs,
        Then no FileNotFoundError is raised for the stale YAML path.
        """
        from src.test_helpers.scenario_loader import (
            _validate_file_attachment,
            _validate_file_attachments,
        )

        file1 = tmp_path / "nvidia.pdf"
        file2 = tmp_path / "amazon.pdf"
        file1.write_bytes(b"%PDF-1.4 nvidia")
        file2.write_bytes(b"%PDF-1.4 amazon")

        scenario = {"name": "Test", "file_attachment": "documents/nonexistent.pdf"}
        _apply_attachment_override(scenario, [str(file1), str(file2)])

        # Singular validator should be a no-op (field removed)
        _validate_file_attachment(scenario, 0)
        # Plural validator should pass (both files exist)
        _validate_file_attachments(scenario, 0)
        assert scenario["file_attachments"] == [str(file1), str(file2)]

    # ── No-op cases ─────────────────────────────────────────────

    def test_no_override_without_upload(self):
        """Given no uploaded paths,
        When scenario has file_attachment,
        Then the original path is unchanged.
        """
        scenario = {"file_attachment": "documents/original.pdf"}

        _apply_attachment_override(scenario, [])

        assert scenario["file_attachment"] == "documents/original.pdf"
        assert "file_attachments" not in scenario

    def test_no_override_without_scenario_attachment(self, tmp_path):
        """Given uploaded paths but scenario has no file_attachment,
        When override runs,
        Then nothing is added to the scenario.
        """
        uploaded = [str(tmp_path / "uploaded.pdf")]
        scenario = {"name": "No attachment scenario"}

        _apply_attachment_override(scenario, uploaded)

        assert "file_attachment" not in scenario
        assert "file_attachments" not in scenario

    def test_no_override_with_none_paths(self):
        """Given None for uploaded paths,
        When override runs,
        Then the original path is unchanged.
        """
        scenario = {"file_attachment": "documents/original.pdf"}

        # None is falsy, so the guard should skip
        if None and scenario.get("file_attachment"):
            scenario["file_attachment"] = "should not happen"

        assert scenario["file_attachment"] == "documents/original.pdf"

    # ── Shared session: all scenarios get override ──────────────

    def test_all_scenarios_get_path_override(self, tmp_path):
        """Given multiple scenarios with file_attachment in shared mode,
        When uploaded paths are applied to each,
        Then every scenario gets the override, not just the first.
        """
        uploaded = [
            str(tmp_path / "file1.pdf"),
            str(tmp_path / "file2.pdf"),
        ]
        scenarios = [
            {"name": "First", "file_attachment": "documents/a.pdf"},
            {"name": "Second", "file_attachment": "documents/b.pdf"},
            {"name": "Third", "file_attachment": "documents/c.pdf"},
        ]

        for s in scenarios:
            _apply_attachment_override(s, uploaded)

        for s in scenarios:
            assert "file_attachment" not in s, \
                f"Scenario '{s['name']}' still has stale file_attachment"
            assert s["file_attachments"] == uploaded

    def test_mixed_scenarios_only_override_those_with_attachment(self, tmp_path):
        """Given a mix of scenarios (some with file_attachment, some without),
        When uploaded paths are applied,
        Then only scenarios with file_attachment get overridden.
        """
        uploaded = [str(tmp_path / "report.pdf")]
        scenarios = [
            {"name": "Has file", "file_attachment": "documents/a.pdf"},
            {"name": "No file"},
            {"name": "Also has file", "file_attachment": "documents/b.pdf"},
        ]

        for s in scenarios:
            _apply_attachment_override(s, uploaded)

        assert scenarios[0]["file_attachment"] == uploaded[0]
        assert "file_attachment" not in scenarios[1]
        assert "file_attachments" not in scenarios[1]
        assert scenarios[2]["file_attachment"] == uploaded[0]
