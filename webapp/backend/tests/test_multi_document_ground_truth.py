"""
Tests for Multi-Document Ground Truth feature.

Given the ability to upload multiple ground truth documents,
When they are merged, indexed, and used for evaluation,
Then rows are tagged with provenance, columns are unioned,
content modes are correctly determined, and source documents
propagate through claim results.
"""
import csv
import os
import sys
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.state import (
    GroundingClaimResult,
    TestRun,
    UploadedGroundTruth,
    app_state,
)
from app.services.gt_index import GTIndexBuilder, TextChunk


# ═══════════════════════════════════════════════════════════════
# 1. _merge_gt_file_ids HELPER
# ═══════════════════════════════════════════════════════════════


class TestMergeGtFileIds:
    """Unit tests for the _merge_gt_file_ids helper in the runs API."""

    @pytest.fixture(autouse=True)
    def _import_helper(self):
        from app.api.runs import _merge_gt_file_ids
        self.merge = _merge_gt_file_ids

    def test_singular_only(self):
        """Given only ground_truth_file_id (singular),
        When merged, Then returns a single-element list."""
        result = self.merge("gt-1", None)
        assert result == ["gt-1"]

    def test_plural_only(self):
        """Given only ground_truth_file_ids (plural),
        When merged, Then returns the list unchanged."""
        result = self.merge(None, ["gt-1", "gt-2"])
        assert result == ["gt-1", "gt-2"]

    def test_both_singular_and_plural_deduped(self):
        """Given both singular and plural with overlap,
        When merged, Then returns deduplicated list with singular first."""
        result = self.merge("gt-1", ["gt-1", "gt-2"])
        assert result == ["gt-1", "gt-2"]

    def test_both_singular_and_plural_no_overlap(self):
        """Given both singular and plural with no overlap,
        When merged, Then singular is prepended."""
        result = self.merge("gt-0", ["gt-1", "gt-2"])
        assert result == ["gt-0", "gt-1", "gt-2"]

    def test_neither_returns_empty(self):
        """Given neither singular nor plural,
        When merged, Then returns empty list."""
        result = self.merge(None, None)
        assert result == []

    def test_empty_singular_treated_as_none(self):
        """Given empty string singular,
        When merged, Then it is filtered out."""
        result = self.merge("", None)
        assert result == []

    def test_empty_plural_treated_as_none(self):
        """Given empty list plural,
        When merged, Then returns empty list."""
        result = self.merge(None, [])
        assert result == []


# ═══════════════════════════════════════════════════════════════
# 2. _load_ground_truth_bundle MERGE LOGIC
# ═══════════════════════════════════════════════════════════════


class TestLoadGroundTruthBundle:
    """Tests for the ground truth bundle merge logic in TestExecutor."""

    @pytest.fixture
    def executor(self):
        from app.services.test_executor import test_executor
        return test_executor

    @pytest.fixture(autouse=True)
    def reset_state(self):
        app_state._ground_truth.clear()
        yield
        app_state._ground_truth.clear()

    def _make_gt_file(
        self, file_id: str, filename: str, file_path: str, columns: list
    ) -> UploadedGroundTruth:
        return UploadedGroundTruth(
            id=file_id,
            filename=filename,
            file_path=file_path,
            file_size=100,
            row_count=0,
            column_count=len(columns),
            columns=columns,
            preview_rows=[],
            file_type=filename.rsplit(".", 1)[-1],
        )

    @pytest.mark.asyncio
    async def test_two_csvs_different_columns_merged(self, executor, tmp_path):
        """Given two CSV files with different columns,
        When bundle is loaded,
        Then merged result has all columns and rows tagged with _source_doc."""
        # Create CSV 1
        f1 = tmp_path / "revenue.csv"
        f1.write_text("metric,value\nRevenue,100\nProfit,20\n")
        gt1 = self._make_gt_file("gt-1", "revenue.csv", str(f1), ["metric", "value"])
        app_state._ground_truth["gt-1"] = gt1

        # Create CSV 2
        f2 = tmp_path / "growth.csv"
        f2.write_text("metric,value,year\nGrowth,15,2024\n")
        gt2 = self._make_gt_file("gt-2", "growth.csv", str(f2), ["metric", "value", "year"])
        app_state._ground_truth["gt-2"] = gt2

        gt_data, synonym_map = await executor._load_ground_truth_bundle(
            ["gt-1", "gt-2"], None
        )

        assert gt_data is not None
        # All rows present
        assert len(gt_data["rows"]) == 3
        # All rows tagged
        for row in gt_data["rows"]:
            assert "_source_doc" in row
        # First two from revenue.csv
        assert gt_data["rows"][0]["_source_doc"] == "revenue.csv"
        assert gt_data["rows"][2]["_source_doc"] == "growth.csv"
        # Columns are union
        assert "metric" in gt_data["columns"]
        assert "value" in gt_data["columns"]
        assert "year" in gt_data["columns"]

    @pytest.mark.asyncio
    async def test_csv_and_txt_gives_mixed_mode(self, executor, tmp_path):
        """Given one CSV and one TXT file,
        When bundle is loaded,
        Then content_mode is 'mixed'."""
        f1 = tmp_path / "data.csv"
        f1.write_text("metric,value\nRevenue,100\n")
        gt1 = self._make_gt_file("gt-1", "data.csv", str(f1), ["metric", "value"])
        app_state._ground_truth["gt-1"] = gt1

        f2 = tmp_path / "notes.txt"
        f2.write_text("The company was founded in 2003. Revenue is growing.\n")
        gt2 = self._make_gt_file("gt-2", "notes.txt", str(f2), [])
        app_state._ground_truth["gt-2"] = gt2

        gt_data, _ = await executor._load_ground_truth_bundle(["gt-1", "gt-2"], None)

        assert gt_data is not None
        assert gt_data["content_mode"] == "mixed"

    @pytest.mark.asyncio
    async def test_two_csvs_gives_structured_mode(self, executor, tmp_path):
        """Given two CSV files,
        When bundle is loaded,
        Then content_mode is 'structured'."""
        f1 = tmp_path / "a.csv"
        f1.write_text("x,y\n1,2\n")
        gt1 = self._make_gt_file("gt-1", "a.csv", str(f1), ["x", "y"])
        app_state._ground_truth["gt-1"] = gt1

        f2 = tmp_path / "b.csv"
        f2.write_text("x,z\n3,4\n")
        gt2 = self._make_gt_file("gt-2", "b.csv", str(f2), ["x", "z"])
        app_state._ground_truth["gt-2"] = gt2

        gt_data, _ = await executor._load_ground_truth_bundle(["gt-1", "gt-2"], None)

        assert gt_data is not None
        assert gt_data["content_mode"] == "structured"

    @pytest.mark.asyncio
    async def test_two_txts_gives_unstructured_mode(self, executor, tmp_path):
        """Given two TXT files with prose content,
        When bundle is loaded,
        Then content_mode is 'unstructured'."""
        f1 = tmp_path / "doc1.txt"
        f1.write_text("The company grew significantly in 2024.\n")
        gt1 = self._make_gt_file("gt-1", "doc1.txt", str(f1), [])
        app_state._ground_truth["gt-1"] = gt1

        f2 = tmp_path / "doc2.txt"
        f2.write_text("Revenue reached $500M in the fiscal year.\n")
        gt2 = self._make_gt_file("gt-2", "doc2.txt", str(f2), [])
        app_state._ground_truth["gt-2"] = gt2

        gt_data, _ = await executor._load_ground_truth_bundle(["gt-1", "gt-2"], None)

        assert gt_data is not None
        assert gt_data["content_mode"] == "unstructured"

    @pytest.mark.asyncio
    async def test_empty_file_skipped_gracefully(self, executor, tmp_path):
        """Given an empty file in the bundle,
        When bundle is loaded,
        Then the empty file is skipped and valid file is still loaded."""
        f1 = tmp_path / "good.csv"
        f1.write_text("metric,value\nRevenue,100\n")
        gt1 = self._make_gt_file("gt-1", "good.csv", str(f1), ["metric", "value"])
        app_state._ground_truth["gt-1"] = gt1

        f2 = tmp_path / "empty.csv"
        f2.write_text("metric,value\n")
        gt2 = self._make_gt_file("gt-2", "empty.csv", str(f2), ["metric", "value"])
        app_state._ground_truth["gt-2"] = gt2

        gt_data, _ = await executor._load_ground_truth_bundle(["gt-1", "gt-2"], None)

        assert gt_data is not None
        # Only good.csv has data rows
        assert len(gt_data["rows"]) >= 1
        assert gt_data["rows"][0]["_source_doc"] == "good.csv"

    @pytest.mark.asyncio
    async def test_single_file_backward_compat(self, executor, tmp_path):
        """Given a single file (backward compat),
        When bundle is loaded,
        Then it works the same as the old single-file path."""
        f = tmp_path / "data.csv"
        f.write_text("metric,value\nRevenue,100\nProfit,20\n")
        gt = self._make_gt_file("gt-1", "data.csv", str(f), ["metric", "value"])
        app_state._ground_truth["gt-1"] = gt

        gt_data, _ = await executor._load_ground_truth_bundle(["gt-1"], None)

        assert gt_data is not None
        assert len(gt_data["rows"]) == 2
        assert gt_data["content_mode"] == "structured"
        assert gt_data["rows"][0]["_source_doc"] == "data.csv"

    @pytest.mark.asyncio
    async def test_raw_text_contains_document_separators(self, executor, tmp_path):
        """Given two text files in bundle,
        When bundle is loaded,
        Then raw text contains document separator markers."""
        f1 = tmp_path / "doc1.txt"
        f1.write_text("First document content about revenue.\n")
        gt1 = self._make_gt_file("gt-1", "doc1.txt", str(f1), [])
        app_state._ground_truth["gt-1"] = gt1

        f2 = tmp_path / "doc2.txt"
        f2.write_text("Second document content about profit.\n")
        gt2 = self._make_gt_file("gt-2", "doc2.txt", str(f2), [])
        app_state._ground_truth["gt-2"] = gt2

        gt_data, _ = await executor._load_ground_truth_bundle(["gt-1", "gt-2"], None)

        assert gt_data is not None
        raw = gt_data["raw_text"]
        assert raw is not None
        assert "[Document: doc1.txt]" in raw
        assert "[Document: doc2.txt]" in raw
        assert "---" in raw

    @pytest.mark.asyncio
    async def test_missing_file_id_skipped(self, executor, tmp_path):
        """Given a bundle with a missing file ID,
        When bundle is loaded,
        Then the missing ID is skipped and valid files are loaded."""
        f = tmp_path / "valid.csv"
        f.write_text("metric,value\nRevenue,100\n")
        gt = self._make_gt_file("gt-1", "valid.csv", str(f), ["metric", "value"])
        app_state._ground_truth["gt-1"] = gt

        gt_data, _ = await executor._load_ground_truth_bundle(
            ["gt-1", "nonexistent-id"], None
        )

        assert gt_data is not None
        assert len(gt_data["rows"]) == 1

    @pytest.mark.asyncio
    async def test_all_files_missing_returns_none(self, executor):
        """Given all file IDs are missing,
        When bundle is loaded,
        Then returns (None, None)."""
        gt_data, synonym_map = await executor._load_ground_truth_bundle(
            ["missing-1", "missing-2"], None
        )

        assert gt_data is None
        assert synonym_map is None


# ═══════════════════════════════════════════════════════════════
# 3. SOURCE DOCUMENT PROVENANCE
# ═══════════════════════════════════════════════════════════════


class TestSourceDocumentProvenance:
    """Tests that source document info propagates through evaluation."""

    def test_find_source_doc_pivoted(self):
        """Given merged GT data with _source_doc tags (pivoted),
        When _find_source_doc is called,
        Then correct source document is returned."""
        from app.services.grounded_evaluator import GroundedEvaluator

        evaluator = GroundedEvaluator()
        rows = [
            {"metric": "Revenue", "value": 100, "_source_doc": "earnings.csv"},
            {"metric": "Profit", "value": 20, "_source_doc": "financials.csv"},
        ]
        columns = ["metric", "value"]

        result = evaluator._find_source_doc(
            attribute="Revenue",
            matched_value=100,
            gt_rows=rows,
            gt_columns=columns,
            synonym_map={},
            metric_resolution_map={},
            is_pivoted=True,
            metric_col="metric",
            value_col="value",
        )
        assert result == "earnings.csv"

    def test_find_source_doc_flat(self):
        """Given merged GT data with _source_doc tags (flat layout),
        When _find_source_doc is called,
        Then correct source document is returned."""
        from app.services.grounded_evaluator import GroundedEvaluator

        evaluator = GroundedEvaluator()
        rows = [
            {"revenue": 100, "profit": 20, "_source_doc": "q1.csv"},
            {"revenue": 200, "profit": 40, "_source_doc": "q2.csv"},
        ]
        columns = ["revenue", "profit"]

        result = evaluator._find_source_doc(
            attribute="revenue",
            matched_value=200,
            gt_rows=rows,
            gt_columns=columns,
            synonym_map={},
            metric_resolution_map={},
            is_pivoted=False,
            metric_col=None,
            value_col=None,
        )
        assert result == "q2.csv"

    def test_find_source_doc_no_tags_returns_none(self):
        """Given GT data without _source_doc tags (single-doc),
        When _find_source_doc is called,
        Then returns None."""
        from app.services.grounded_evaluator import GroundedEvaluator

        evaluator = GroundedEvaluator()
        rows = [
            {"metric": "Revenue", "value": 100},
        ]

        result = evaluator._find_source_doc(
            attribute="Revenue",
            matched_value=100,
            gt_rows=rows,
            gt_columns=["metric", "value"],
            synonym_map={},
            metric_resolution_map={},
            is_pivoted=True,
            metric_col="metric",
            value_col="value",
        )
        assert result is None

    def test_find_source_doc_empty_attribute_returns_none(self):
        """Given an empty attribute,
        When _find_source_doc is called,
        Then returns None."""
        from app.services.grounded_evaluator import GroundedEvaluator

        evaluator = GroundedEvaluator()
        result = evaluator._find_source_doc(
            attribute="",
            matched_value=100,
            gt_rows=[{"metric": "Revenue", "value": 100, "_source_doc": "a.csv"}],
            gt_columns=["metric", "value"],
            synonym_map={},
            metric_resolution_map={},
            is_pivoted=True,
            metric_col="metric",
            value_col="value",
        )
        assert result is None

    def test_grounding_claim_result_has_source_document_field(self):
        """Given the GroundingClaimResult dataclass,
        When created with source_document,
        Then the field is populated."""
        claim = GroundingClaimResult(
            claim_text="Revenue was $100M",
            source_document="earnings.pdf",
        )
        assert claim.source_document == "earnings.pdf"

    def test_grounding_claim_result_source_document_default_none(self):
        """Given the GroundingClaimResult dataclass,
        When created without source_document,
        Then the field defaults to None."""
        claim = GroundingClaimResult(claim_text="Revenue was $100M")
        assert claim.source_document is None


# ═══════════════════════════════════════════════════════════════
# 4. TEXT CHUNK SOURCE DOCUMENT
# ═══════════════════════════════════════════════════════════════


class TestTextChunkSourceDocument:
    """Tests for source_document propagation in text chunking."""

    @pytest.fixture
    def builder(self):
        return GTIndexBuilder()

    def test_chunk_text_with_source_document(self, builder):
        """Given _chunk_text called with source_document='earnings.pdf',
        When text is chunked,
        Then all chunks have that field set."""
        text = "Revenue was $100M. Profit was $20M."
        chunks = builder._chunk_text(text, source_document="earnings.pdf")
        assert len(chunks) >= 1
        for chunk in chunks:
            assert chunk.source_document == "earnings.pdf"

    def test_chunk_text_without_source_document(self, builder):
        """Given _chunk_text called without source_document,
        When text is chunked,
        Then chunks have source_document=None."""
        text = "Revenue was $100M. Profit was $20M."
        chunks = builder._chunk_text(text)
        assert len(chunks) >= 1
        for chunk in chunks:
            assert chunk.source_document is None

    def test_multiple_chunks_all_tagged(self, builder):
        """Given long text that produces multiple chunks,
        When chunked with source_document,
        Then every chunk carries the tag."""
        paragraphs = [f"Paragraph {i} content. " * 30 for i in range(15)]
        text = "\n\n".join(paragraphs)
        chunks = builder._chunk_text(
            text, chunk_size=200, overlap=50, source_document="annual_report.pdf"
        )
        assert len(chunks) > 1
        for chunk in chunks:
            assert chunk.source_document == "annual_report.pdf"

    def test_text_chunk_dataclass_has_source_document(self):
        """Given a TextChunk created with source_document,
        When accessed,
        Then the field is populated."""
        chunk = TextChunk(
            text="Test content",
            start_offset=0,
            end_offset=12,
            keywords=["test"],
            source_document="report.csv",
        )
        assert chunk.source_document == "report.csv"

    def test_text_chunk_dataclass_default_none(self):
        """Given a TextChunk created without source_document,
        When accessed,
        Then the field defaults to None."""
        chunk = TextChunk(
            text="Test content",
            start_offset=0,
            end_offset=12,
            keywords=["test"],
        )
        assert chunk.source_document is None


# ═══════════════════════════════════════════════════════════════
# 5. DATA MODEL
# ═══════════════════════════════════════════════════════════════


class TestDataModel:
    """Tests for multi-doc ground truth fields on the data model."""

    def test_testrun_has_ground_truth_file_ids(self):
        """Given a TestRun with ground_truth_file_ids,
        When accessed,
        Then the field is a list of IDs."""
        run = TestRun(
            id="run-1",
            scenario_file_id="file-1",
            scenario_file_name="test.yaml",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=3,
            ground_truth_file_ids=["gt-1", "gt-2"],
        )
        assert run.ground_truth_file_ids == ["gt-1", "gt-2"]

    def test_testrun_ground_truth_file_ids_default_none(self):
        """Given a TestRun without ground_truth_file_ids,
        When accessed,
        Then the field defaults to None."""
        run = TestRun(
            id="run-1",
            scenario_file_id="file-1",
            scenario_file_name="test.yaml",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=3,
        )
        assert run.ground_truth_file_ids is None

    def test_testrun_backward_compat_singular_field(self):
        """Given a TestRun with only singular ground_truth_file_id,
        When accessed,
        Then both singular and plural fields coexist."""
        run = TestRun(
            id="run-1",
            scenario_file_id="file-1",
            scenario_file_name="test.yaml",
            environment="dev",
            llm_model="gpt-4o-mini",
            parallel_workers=3,
            ground_truth_file_id="gt-1",
        )
        assert run.ground_truth_file_id == "gt-1"
        assert run.ground_truth_file_ids is None


# ═══════════════════════════════════════════════════════════════
# 6. GROUND TRUTH BUNDLE API (integration-level)
# ═══════════════════════════════════════════════════════════════


class TestGroundTruthBundleAPI:
    """Integration tests for run start endpoints with multi-doc GT."""

    @pytest.fixture
    def client(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from app.api.runs import router

        app = FastAPI()
        app.include_router(router, prefix="/api/runs")
        return TestClient(app)

    @pytest.fixture(autouse=True)
    def reset_state(self):
        from app.core.state import UploadedFile, app_state

        app_state._runs.clear()
        app_state._files.clear()
        app_state._ground_truth.clear()
        yield
        app_state._runs.clear()
        app_state._files.clear()
        app_state._ground_truth.clear()

    def _base_request(self) -> dict:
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

    def test_start_run_with_plural_gt_ids(self, client):
        """Given a run start request with ground_truth_file_ids: [id1, id2],
        When the run is created,
        Then has_grounding is True and both IDs are stored."""
        from app.core.state import UploadedFile, app_state

        app_state._files["file-1"] = UploadedFile(
            id="file-1", filename="test.yaml", file_path="/tmp/test.yaml",
            file_size=100, scenario_count=3, scenarios_summary=[],
        )

        request = self._base_request()
        request["ground_truth_file_ids"] = ["gt-1", "gt-2"]

        with patch("app.api.runs.test_executor") as mock_exec, \
             patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            mock_exec.execute_test_run = AsyncMock()
            mock_exec.register_task = MagicMock()

            response = client.post("/api/runs/start", json=request)

        assert response.status_code == 200
        data = response.json()
        assert data["has_grounding"] is True

    def test_start_run_with_singular_gt_id(self, client):
        """Given a backward-compat request with only ground_truth_file_id,
        When the run is created,
        Then has_grounding is True."""
        from app.core.state import UploadedFile, app_state

        app_state._files["file-1"] = UploadedFile(
            id="file-1", filename="test.yaml", file_path="/tmp/test.yaml",
            file_size=100, scenario_count=3, scenarios_summary=[],
        )

        request = self._base_request()
        request["ground_truth_file_id"] = "gt-1"

        with patch("app.api.runs.test_executor") as mock_exec, \
             patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            mock_exec.execute_test_run = AsyncMock()
            mock_exec.register_task = MagicMock()

            response = client.post("/api/runs/start", json=request)

        assert response.status_code == 200
        data = response.json()
        assert data["has_grounding"] is True

    def test_start_run_with_both_fields_merged(self, client):
        """Given both singular and plural GT fields,
        When the run is created,
        Then they are merged (deduplicated)."""
        from app.core.state import UploadedFile, app_state

        app_state._files["file-1"] = UploadedFile(
            id="file-1", filename="test.yaml", file_path="/tmp/test.yaml",
            file_size=100, scenario_count=3, scenarios_summary=[],
        )

        request = self._base_request()
        request["ground_truth_file_id"] = "gt-1"
        request["ground_truth_file_ids"] = ["gt-2", "gt-3"]

        with patch("app.api.runs.test_executor") as mock_exec, \
             patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            mock_exec.execute_test_run = AsyncMock()
            mock_exec.register_task = MagicMock()

            response = client.post("/api/runs/start", json=request)

        assert response.status_code == 200
        data = response.json()
        assert data["has_grounding"] is True

        # Verify the run was stored with merged IDs
        run = list(app_state._runs.values())[0]
        assert run.ground_truth_file_ids == ["gt-1", "gt-2", "gt-3"]

    def test_start_run_without_gt_no_grounding(self, client):
        """Given no ground truth fields,
        When the run is created,
        Then has_grounding is False."""
        from app.core.state import UploadedFile, app_state

        app_state._files["file-1"] = UploadedFile(
            id="file-1", filename="test.yaml", file_path="/tmp/test.yaml",
            file_size=100, scenario_count=3, scenarios_summary=[],
        )

        request = self._base_request()

        with patch("app.api.runs.test_executor") as mock_exec, \
             patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            mock_exec.execute_test_run = AsyncMock()
            mock_exec.register_task = MagicMock()

            response = client.post("/api/runs/start", json=request)

        assert response.status_code == 200
        data = response.json()
        assert data["has_grounding"] is False


# ═══════════════════════════════════════════════════════════════
# 7. ADDITIONAL COVERAGE (L10)
# ═══════════════════════════════════════════════════════════════


class TestLoadGroundTruthBundleEdgeCases:
    """Additional tests for _load_ground_truth_bundle edge cases."""

    @pytest.fixture
    def executor(self):
        from app.services.test_executor import test_executor
        return test_executor

    @pytest.fixture(autouse=True)
    def reset_state(self):
        app_state._ground_truth.clear()
        yield
        app_state._ground_truth.clear()

    def _make_gt_file(
        self, file_id: str, filename: str, file_path: str, columns: list
    ) -> UploadedGroundTruth:
        return UploadedGroundTruth(
            id=file_id,
            filename=filename,
            file_path=file_path,
            file_size=100,
            row_count=0,
            column_count=len(columns),
            columns=columns,
            preview_rows=[],
            file_type=filename.rsplit(".", 1)[-1],
        )

    @pytest.mark.asyncio
    async def test_duplicate_ids_are_deduplicated(self, executor, tmp_path):
        """Given duplicate IDs in the list,
        When bundle is loaded,
        Then duplicates are removed and file is loaded only once."""
        f = tmp_path / "data.csv"
        f.write_text("metric,value\nRevenue,100\n")
        gt = self._make_gt_file("gt-1", "data.csv", str(f), ["metric", "value"])
        app_state._ground_truth["gt-1"] = gt

        gt_data, _ = await executor._load_ground_truth_bundle(
            ["gt-1", "gt-1", "gt-1"], None
        )

        assert gt_data is not None
        # Should only have 1 row (not 3)
        assert len(gt_data["rows"]) == 1

    @pytest.mark.asyncio
    async def test_boundary_ten_files(self, executor, tmp_path):
        """Given exactly 10 files (the maximum),
        When bundle is loaded,
        Then all 10 files are processed."""
        for i in range(10):
            f = tmp_path / f"file{i}.csv"
            f.write_text(f"metric,value\nMetric{i},{i}\n")
            gt = self._make_gt_file(f"gt-{i}", f"file{i}.csv", str(f), ["metric", "value"])
            app_state._ground_truth[f"gt-{i}"] = gt

        file_ids = [f"gt-{i}" for i in range(10)]
        gt_data, _ = await executor._load_ground_truth_bundle(file_ids, None)

        assert gt_data is not None
        assert len(gt_data["rows"]) == 10

    @pytest.mark.asyncio
    async def test_corrupt_file_skipped_gracefully(self, executor, tmp_path):
        """Given a bundle with a corrupt/unparseable file,
        When bundle is loaded,
        Then the corrupt file is skipped and valid files still load."""
        # Good file
        f1 = tmp_path / "good.csv"
        f1.write_text("metric,value\nRevenue,100\n")
        gt1 = self._make_gt_file("gt-1", "good.csv", str(f1), ["metric", "value"])
        app_state._ground_truth["gt-1"] = gt1

        # Corrupt file (binary garbage)
        f2 = tmp_path / "corrupt.csv"
        f2.write_bytes(b"\x00\x01\x02\x03\x04\x05")
        gt2 = self._make_gt_file("gt-2", "corrupt.csv", str(f2), [])
        app_state._ground_truth["gt-2"] = gt2

        gt_data, _ = await executor._load_ground_truth_bundle(
            ["gt-1", "gt-2"], None
        )

        # Should still load the good file
        assert gt_data is not None
        assert len(gt_data["rows"]) >= 1
        assert gt_data["rows"][0]["_source_doc"] == "good.csv"

    @pytest.mark.asyncio
    async def test_empty_file_ids_returns_none(self, executor):
        """Given empty ground_truth_file_ids=[],
        When bundle is loaded,
        Then returns (None, None)."""
        gt_data, synonym_map = await executor._load_ground_truth_bundle([], None)

        assert gt_data is None
        assert synonym_map is None


class TestFindSourceDocTypeMismatch:
    """Tests for _find_source_doc with float/int type mismatches."""

    def test_find_source_doc_float_int_mismatch(self):
        """Given GT row with int value 100 and matched_value as float 100.0,
        When _find_source_doc is called,
        Then correct source document is returned (normalized comparison)."""
        from app.services.grounded_evaluator import GroundedEvaluator

        evaluator = GroundedEvaluator()
        rows = [
            {"metric": "Revenue", "value": 100, "_source_doc": "earnings.csv"},
            {"metric": "Profit", "value": 20, "_source_doc": "financials.csv"},
        ]

        result = evaluator._find_source_doc(
            attribute="Revenue",
            matched_value=100.0,  # float vs int in row
            gt_rows=rows,
            gt_columns=["metric", "value"],
            synonym_map={},
            metric_resolution_map={},
            is_pivoted=True,
            metric_col="metric",
            value_col="value",
        )
        assert result == "earnings.csv"

    def test_find_source_doc_string_number_mismatch(self):
        """Given GT row with string '100' and matched_value as int 100,
        When _find_source_doc is called,
        Then correct source document is returned (normalized comparison)."""
        from app.services.grounded_evaluator import GroundedEvaluator

        evaluator = GroundedEvaluator()
        rows = [
            {"metric": "Revenue", "value": "100", "_source_doc": "earnings.csv"},
        ]

        result = evaluator._find_source_doc(
            attribute="Revenue",
            matched_value=100,
            gt_rows=rows,
            gt_columns=["metric", "value"],
            synonym_map={},
            metric_resolution_map={},
            is_pivoted=True,
            metric_col="metric",
            value_col="value",
        )
        assert result == "earnings.csv"


class TestInferSourceFromText:
    """Tests for the _infer_source_from_text helper."""

    def test_infer_from_multi_doc_text(self):
        """Given merged text with document markers,
        When matched_value exists in second document,
        Then returns second document's filename."""
        from app.services.grounded_evaluator import _infer_source_from_text

        gt_text = (
            "\n\n---\n[Document: earnings.pdf]\n\n"
            "Revenue was $100M in Q1 2024.\n"
            "\n\n---\n[Document: growth.txt]\n\n"
            "YoY growth was 15% driven by new markets."
        )

        result = _infer_source_from_text("15%", gt_text)
        assert result == "growth.txt"

    def test_infer_from_first_doc(self):
        """Given matched_value in first document,
        When inferred,
        Then returns first document's filename."""
        from app.services.grounded_evaluator import _infer_source_from_text

        gt_text = (
            "\n\n---\n[Document: q1_report.pdf]\n\n"
            "Revenue reached $500M.\n"
            "\n\n---\n[Document: q2_report.pdf]\n\n"
            "Revenue reached $600M."
        )

        result = _infer_source_from_text("$500M", gt_text)
        assert result == "q1_report.pdf"

    def test_infer_no_markers_returns_none(self):
        """Given text without document markers,
        When inferred,
        Then returns None."""
        from app.services.grounded_evaluator import _infer_source_from_text

        result = _infer_source_from_text("some value", "Just plain text content.")
        assert result is None

    def test_infer_value_not_found_returns_none(self):
        """Given matched_value not present in any segment,
        When inferred,
        Then returns None."""
        from app.services.grounded_evaluator import _infer_source_from_text

        gt_text = (
            "\n\n---\n[Document: doc1.txt]\n\nSome content.\n"
            "\n\n---\n[Document: doc2.txt]\n\nOther content."
        )

        result = _infer_source_from_text("nonexistent value", gt_text)
        assert result is None


class TestSplitByDocumentMarkers:
    """Tests for the _split_by_document_markers helper."""

    def test_multiple_documents(self):
        """Given text with multiple document markers,
        When split,
        Then returns correct (filename, text) pairs."""
        from app.services.grounded_evaluator import _split_by_document_markers

        gt_text = (
            "\n\n---\n[Document: doc1.txt]\n\n"
            "Content of doc1.\n"
            "\n\n---\n[Document: doc2.pdf]\n\n"
            "Content of doc2."
        )

        result = _split_by_document_markers(gt_text)
        assert len(result) == 2
        assert result[0][0] == "doc1.txt"
        assert "Content of doc1" in result[0][1]
        assert result[1][0] == "doc2.pdf"
        assert "Content of doc2" in result[1][1]

    def test_no_markers(self):
        """Given plain text without markers,
        When split,
        Then returns [(None, text)]."""
        from app.services.grounded_evaluator import _split_by_document_markers

        result = _split_by_document_markers("Just plain text.")
        assert len(result) == 1
        assert result[0][0] is None
        assert result[0][1] == "Just plain text."

    def test_single_document(self):
        """Given text with a single document marker,
        When split,
        Then returns one (filename, text) pair."""
        from app.services.grounded_evaluator import _split_by_document_markers

        gt_text = "\n\n---\n[Document: only.pdf]\n\nThe only content."
        result = _split_by_document_markers(gt_text)
        assert len(result) == 1
        assert result[0][0] == "only.pdf"
        assert "The only content" in result[0][1]
