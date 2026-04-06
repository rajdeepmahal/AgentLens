"""
Tests for startup purge and periodic cleanup in main.py.

Covers:
  1. _purge_upload_dir — removes files, ignores subdirs, handles empty dir
  2. _periodic_cleanup — calls cleanup_completed_runs on interval
  3. Lifespan — wires purge + periodic task on startup, cancels on shutdown
"""
import asyncio
import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch, MagicMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.main import _purge_upload_dir, _periodic_cleanup


# ═══════════════════════════════════════════════════════════════
# 1. _purge_upload_dir
# ═══════════════════════════════════════════════════════════════


class TestPurgeUploadDir:
    """Given an upload directory, _purge_upload_dir should remove orphaned files."""

    def test_removes_files(self, tmp_path):
        """When files exist, then they are deleted."""
        (tmp_path / "file1.yaml").write_text("a")
        (tmp_path / "file2.csv").write_text("b")

        _purge_upload_dir(tmp_path)

        remaining = list(tmp_path.iterdir())
        assert remaining == []

    def test_ignores_subdirectories(self, tmp_path):
        """When subdirectories exist, then they are not deleted."""
        sub = tmp_path / "subdir"
        sub.mkdir()
        (tmp_path / "file.yaml").write_text("a")

        _purge_upload_dir(tmp_path)

        remaining = list(tmp_path.iterdir())
        assert len(remaining) == 1
        assert remaining[0].is_dir()

    def test_empty_dir_no_error(self, tmp_path):
        """When directory is empty, then no error is raised."""
        _purge_upload_dir(tmp_path)


# ═══════════════════════════════════════════════════════════════
# 2. _periodic_cleanup
# ═══════════════════════════════════════════════════════════════


class TestPeriodicCleanup:
    """Given _periodic_cleanup, it should call cleanup_completed_runs periodically."""

    @pytest.mark.asyncio
    async def test_calls_cleanup_on_interval(self):
        """When interval elapses, then cleanup_completed_runs is called."""
        call_count = 0

        async def mock_cleanup(max_age_hours=24):
            nonlocal call_count
            call_count += 1

        with patch("app.main.app_state") as mock_state, \
             patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            mock_state.cleanup_completed_runs = mock_cleanup

            # Make sleep raise after 2 calls to break the infinite loop
            mock_sleep.side_effect = [None, None, asyncio.CancelledError()]

            with pytest.raises(asyncio.CancelledError):
                await _periodic_cleanup(interval_seconds=10)

        assert call_count == 2
        assert mock_sleep.await_count == 3

    @pytest.mark.asyncio
    async def test_survives_cleanup_exception(self):
        """When cleanup_completed_runs raises, then loop continues."""
        call_count = 0

        async def failing_cleanup(max_age_hours=24):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise RuntimeError("transient error")

        with patch("app.main.app_state") as mock_state, \
             patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            mock_state.cleanup_completed_runs = failing_cleanup

            # First iteration: exception caught. Second: success. Third: cancel.
            mock_sleep.side_effect = [None, None, asyncio.CancelledError()]

            with pytest.raises(asyncio.CancelledError):
                await _periodic_cleanup(interval_seconds=10)

        assert call_count == 2  # Both iterations ran despite first error


# ═══════════════════════════════════════════════════════════════
# 3. LIFESPAN INTEGRATION
# ═══════════════════════════════════════════════════════════════


class TestLifespan:
    """Given the app lifespan, startup should purge and schedule cleanup."""

    def test_lifespan_purges_on_startup(self, tmp_path):
        """When app starts, then orphaned upload files are purged."""
        from fastapi.testclient import TestClient

        (tmp_path / "orphan.yaml").write_text("old data")

        with patch("app.main.settings") as mock_settings:
            mock_settings.UPLOAD_DIR = str(tmp_path)
            mock_settings.CORS_ORIGINS = ["http://localhost:3000"]

            from app.main import app
            with TestClient(app):
                # During startup, the file should have been purged
                assert not (tmp_path / "orphan.yaml").exists()

    def test_health_check_still_works(self):
        """When app is running, then health check returns healthy."""
        from fastapi.testclient import TestClient
        from app.main import app

        with TestClient(app) as client:
            response = client.get("/api/health")
            assert response.status_code == 200
            assert response.json()["status"] == "healthy"

    def test_health_returns_boot_id(self):
        """Given the server is running,
        when /api/health is called,
        then the response contains a valid UUID boot_id."""
        import uuid
        from fastapi.testclient import TestClient
        from app.main import app

        with TestClient(app) as client:
            response = client.get("/api/health")
            data = response.json()
            assert "boot_id" in data, "boot_id field missing from health response"
            # Validate it's a proper UUID string
            uuid.UUID(data["boot_id"])

    def test_boot_id_is_stable_across_requests(self):
        """Given the server is running,
        when /api/health is called multiple times,
        then the boot_id remains the same (no regeneration per request)."""
        from fastapi.testclient import TestClient
        from app.main import app

        with TestClient(app) as client:
            r1 = client.get("/api/health").json()["boot_id"]
            r2 = client.get("/api/health").json()["boot_id"]
            assert r1 == r2, "boot_id should be stable within the same server process"
