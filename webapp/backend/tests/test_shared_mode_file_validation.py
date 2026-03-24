"""
Tests for shared session mode + file attachment validation.

Covers:
  1. Shared mode with different files across prompts → 400 error
  2. Shared mode with same file across prompts → allowed
  3. Shared mode with only one prompt having files → allowed
  4. Shared mode with no files → allowed
  5. Isolated mode with different files → allowed (no restriction)
  6. Edge cases: legacy attachmentId, mixed legacy+new, empty arrays
"""
import os
import sys
from pathlib import Path
from unittest.mock import patch, AsyncMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from app.core.state import UploadedAttachment


# ═══════════════════════════════════════════════════════════════
# FIXTURES
# ═══════════════════════════════════════════════════════════════


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from app.api.runs import router
    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(router, prefix="/api/runs")
    return TestClient(app)


@pytest.fixture(autouse=True)
def reset_state():
    from app.core.state import app_state
    app_state._runs.clear()
    app_state._files.clear()
    app_state._attachments.clear()
    yield
    app_state._runs.clear()
    app_state._files.clear()
    app_state._attachments.clear()


@pytest.fixture
def mock_executor_and_settings():
    """Patch test_executor and settings for all run tests."""
    with patch("app.api.runs.test_executor") as mock_exec, \
         patch("app.api.runs.settings") as mock_settings:
        mock_settings.ENV_URLS = {
            "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
        }
        mock_exec.execute_inline_run = AsyncMock()
        yield mock_exec, mock_settings


@pytest.fixture
def two_attachments():
    """Register two different file attachments in app state."""
    from app.core.state import app_state
    app_state._attachments["att-nvidia"] = UploadedAttachment(
        id="att-nvidia", filename="nvidia_transcript.pdf",
        file_path="/tmp/nvidia_transcript.pdf",
        file_size=200_000, content_type="application/pdf",
    )
    app_state._attachments["att-amazon"] = UploadedAttachment(
        id="att-amazon", filename="amazon_transcript.pdf",
        file_path="/tmp/amazon_transcript.pdf",
        file_size=190_000, content_type="application/pdf",
    )
    return "att-nvidia", "att-amazon"


def _base_request(**overrides) -> dict:
    """Build a valid inline run request with sensible defaults."""
    req = {
        "inline_scenarios": [
            {
                "prompt": "What is NVIDIA's revenue?",
                "judge_criteria": ["Q must provide the revenue figure"],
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
    req.update(overrides)
    return req


# ═══════════════════════════════════════════════════════════════
# 1. SHARED MODE + DIFFERENT FILES → BLOCKED
# ═══════════════════════════════════════════════════════════════


class TestSharedModeDifferentFilesBlocked:
    """Given shared session mode with different file attachments across prompts,
    the API should return 400 to prevent silent file-processing failures."""

    def test_two_prompts_different_files_shared_mode_returns_400(
        self, client, two_attachments
    ):
        """Given 2 prompts with different files in shared mode,
        when start-inline is called, then 400 is returned."""
        att_nvidia, att_amazon = two_attachments
        request = _base_request(
            conversation_mode="shared",
            inline_scenarios=[
                {
                    "prompt": "What is NVIDIA's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_ids": [att_nvidia],
                },
                {
                    "prompt": "What is Amazon's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_ids": [att_amazon],
                },
            ],
        )

        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 400
        detail = response.json()["detail"]
        assert "Single chat session" in detail
        assert "Separate chats" in detail

    def test_three_prompts_mixed_files_shared_mode_returns_400(
        self, client, two_attachments
    ):
        """Given 3 prompts where 2 have different files in shared mode,
        when start-inline is called, then 400 is returned."""
        att_nvidia, att_amazon = two_attachments
        request = _base_request(
            conversation_mode="shared",
            inline_scenarios=[
                {
                    "prompt": "What is NVIDIA's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_ids": [att_nvidia],
                },
                {
                    "prompt": "Who are my shareholders?",
                    "judge_criteria": ["Q must list shareholders"],
                },
                {
                    "prompt": "What is Amazon's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_ids": [att_amazon],
                },
            ],
        )

        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 400

    def test_legacy_attachment_id_different_files_shared_mode_returns_400(
        self, client, two_attachments
    ):
        """Given 2 prompts using legacy file_attachment_id with different files in shared mode,
        when start-inline is called, then 400 is returned."""
        att_nvidia, att_amazon = two_attachments
        request = _base_request(
            conversation_mode="shared",
            inline_scenarios=[
                {
                    "prompt": "What is NVIDIA's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_id": att_nvidia,
                },
                {
                    "prompt": "What is Amazon's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_id": att_amazon,
                },
            ],
        )

        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 400


# ═══════════════════════════════════════════════════════════════
# 2. SHARED MODE + SAME FILES → ALLOWED
# ═══════════════════════════════════════════════════════════════


class TestSharedModeSameFilesAllowed:
    """Given shared session mode with the same file on multiple prompts,
    the API should allow the run (file persists in chat context)."""

    def test_two_prompts_same_file_shared_mode_succeeds(
        self, client, two_attachments, mock_executor_and_settings
    ):
        """Given 2 prompts with the same file in shared mode,
        when start-inline is called, then 200 is returned."""
        att_nvidia, _ = two_attachments
        request = _base_request(
            conversation_mode="shared",
            inline_scenarios=[
                {
                    "prompt": "What is NVIDIA's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_ids": [att_nvidia],
                },
                {
                    "prompt": "Summarize the NVIDIA transcript",
                    "judge_criteria": ["Q must provide summary"],
                    "file_attachment_ids": [att_nvidia],
                },
            ],
        )

        response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 200

    def test_same_files_different_order_shared_mode_succeeds(
        self, client, two_attachments, mock_executor_and_settings
    ):
        """Given 2 prompts with the same files in different order in shared mode,
        when start-inline is called, then 200 is returned (sort-stable comparison)."""
        att_nvidia, att_amazon = two_attachments
        request = _base_request(
            conversation_mode="shared",
            inline_scenarios=[
                {
                    "prompt": "Compare the two transcripts",
                    "judge_criteria": ["Q must compare both"],
                    "file_attachment_ids": [att_nvidia, att_amazon],
                },
                {
                    "prompt": "Which company had higher revenue?",
                    "judge_criteria": ["Q must compare revenue"],
                    "file_attachment_ids": [att_amazon, att_nvidia],
                },
            ],
        )

        response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 200


# ═══════════════════════════════════════════════════════════════
# 3. SHARED MODE + SINGLE FILE PROMPT → ALLOWED
# ═══════════════════════════════════════════════════════════════


class TestSharedModeSingleFileAllowed:
    """Given shared session mode with only one prompt having a file,
    the API should allow the run."""

    def test_one_prompt_with_file_one_without_shared_mode_succeeds(
        self, client, two_attachments, mock_executor_and_settings
    ):
        """Given 1 prompt with file and 1 without in shared mode,
        when start-inline is called, then 200 is returned."""
        att_nvidia, _ = two_attachments
        request = _base_request(
            conversation_mode="shared",
            inline_scenarios=[
                {
                    "prompt": "What is NVIDIA's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_ids": [att_nvidia],
                },
                {
                    "prompt": "Who are my shareholders?",
                    "judge_criteria": ["Q must list shareholders"],
                },
            ],
        )

        response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 200


# ═══════════════════════════════════════════════════════════════
# 4. SHARED MODE + NO FILES → ALLOWED
# ═══════════════════════════════════════════════════════════════


class TestSharedModeNoFilesAllowed:
    """Given shared session mode with no file attachments,
    the API should allow the run."""

    def test_no_files_shared_mode_succeeds(
        self, client, mock_executor_and_settings
    ):
        """Given prompts without any file attachments in shared mode,
        when start-inline is called, then 200 is returned."""
        request = _base_request(
            conversation_mode="shared",
            inline_scenarios=[
                {
                    "prompt": "Who are my shareholders?",
                    "judge_criteria": ["Q must list shareholders"],
                },
                {
                    "prompt": "Show me revenue data",
                    "judge_criteria": ["Q must show revenue"],
                },
            ],
        )

        response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 200


# ═══════════════════════════════════════════════════════════════
# 5. ISOLATED MODE → ALWAYS ALLOWED
# ═══════════════════════════════════════════════════════════════


class TestIsolatedModeAlwaysAllowed:
    """Given isolated (separate chats) mode, different file attachments
    should always be allowed since each prompt gets its own agent."""

    def test_different_files_isolated_mode_succeeds(
        self, client, two_attachments, mock_executor_and_settings
    ):
        """Given 2 prompts with different files in isolated mode,
        when start-inline is called, then 200 is returned."""
        att_nvidia, att_amazon = two_attachments
        request = _base_request(
            conversation_mode="isolated",
            inline_scenarios=[
                {
                    "prompt": "What is NVIDIA's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_ids": [att_nvidia],
                },
                {
                    "prompt": "What is Amazon's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_ids": [att_amazon],
                },
            ],
        )

        response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 200

    def test_different_files_default_mode_succeeds(
        self, client, two_attachments, mock_executor_and_settings
    ):
        """Given 2 prompts with different files and no conversation_mode specified,
        when start-inline is called, then 200 (default is isolated)."""
        att_nvidia, att_amazon = two_attachments
        request = _base_request(
            inline_scenarios=[
                {
                    "prompt": "What is NVIDIA's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_ids": [att_nvidia],
                },
                {
                    "prompt": "What is Amazon's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_ids": [att_amazon],
                },
            ],
        )
        # Ensure conversation_mode is not set (defaults to isolated)
        request.pop("conversation_mode", None)

        response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 200


# ═══════════════════════════════════════════════════════════════
# 6. EDGE CASES
# ═══════════════════════════════════════════════════════════════


class TestSharedModeEdgeCases:
    """Edge cases for the shared mode file attachment validation."""

    def test_mixed_legacy_and_new_attachment_fields_same_file_allowed(
        self, client, two_attachments, mock_executor_and_settings
    ):
        """Given one prompt using file_attachment_id and another using file_attachment_ids
        with the same file in shared mode, when start-inline is called, then 200."""
        att_nvidia, _ = two_attachments
        request = _base_request(
            conversation_mode="shared",
            inline_scenarios=[
                {
                    "prompt": "What is NVIDIA's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_id": att_nvidia,
                },
                {
                    "prompt": "Summarize the NVIDIA transcript",
                    "judge_criteria": ["Q must provide summary"],
                    "file_attachment_ids": [att_nvidia],
                },
            ],
        )

        response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 200

    def test_empty_attachment_arrays_not_counted(
        self, client, two_attachments, mock_executor_and_settings
    ):
        """Given prompts with empty file_attachment_ids arrays in shared mode,
        when start-inline is called, then 200 (empty arrays are not files)."""
        att_nvidia, _ = two_attachments
        request = _base_request(
            conversation_mode="shared",
            inline_scenarios=[
                {
                    "prompt": "What is NVIDIA's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_ids": [att_nvidia],
                },
                {
                    "prompt": "Who are my shareholders?",
                    "judge_criteria": ["Q must list shareholders"],
                    "file_attachment_ids": [],
                },
            ],
        )

        response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 200

    def test_single_prompt_with_file_shared_mode_allowed(
        self, client, two_attachments, mock_executor_and_settings
    ):
        """Given a single prompt with a file in shared mode,
        when start-inline is called, then 200 (only 1 prompt = no conflict)."""
        att_nvidia, _ = two_attachments
        request = _base_request(
            conversation_mode="shared",
            inline_scenarios=[
                {
                    "prompt": "What is NVIDIA's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_ids": [att_nvidia],
                },
            ],
        )

        response = client.post("/api/runs/start-inline", json=request)

        assert response.status_code == 200

    def test_error_message_is_user_friendly(self, client, two_attachments):
        """Given the validation triggers, the error message should use
        UI-facing labels (Separate chats, Single chat session)."""
        att_nvidia, att_amazon = two_attachments
        request = _base_request(
            conversation_mode="shared",
            inline_scenarios=[
                {
                    "prompt": "What is NVIDIA's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_ids": [att_nvidia],
                },
                {
                    "prompt": "What is Amazon's revenue?",
                    "judge_criteria": ["Q must provide revenue"],
                    "file_attachment_ids": [att_amazon],
                },
            ],
        )

        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            response = client.post("/api/runs/start-inline", json=request)

        detail = response.json()["detail"]
        assert "Single chat session" in detail
        assert "Separate chats" in detail
        assert "file attachment" in detail.lower()
