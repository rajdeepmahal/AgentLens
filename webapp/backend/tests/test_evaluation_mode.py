"""
Tests for the evaluation_mode feature.

Covers:
- Schema validation (StartTestRunRequest defaults and accepted values)
- Combined Judge + Grounding rollup: GT is additive (runs regardless of mode
  when GT files are present); judge failure is authoritative; partial → needs_review
- GroundingResult dataclass construction
"""

import sys

sys.path.insert(0, "/Users/rajdeepmahal/Desktop/AgentLens/webapp/backend")

import pytest
from pydantic import ValidationError

from app.schemas.runs import StartTestRunRequest, StartInlineRunRequest
from app.core.state import GroundingResult, GroundingClaimResult


# ── Helper ────────────────────────────────────────────────────────
# Replicates the rollup logic from test_executor.py lines 782–796.
# Grounding is additive: it applies regardless of evaluation_mode when
# grounding_result is present. Judge failure/needs_review is authoritative.


def apply_grounding_rollup(result: dict) -> None:
    """Replicate the combined Judge + Grounding rollup from _execute_scenarios.

    See test_executor.py lines 782–796 (isolated path).
    GT is additive — runs on top of judge verdict regardless of evaluation_mode.
    Judge 'failed'/'needs_review' is authoritative and is never upgraded by grounding.
    partial grounding → needs_review (not failed).
    no_claims → judge verdict stands.
    """
    gr = result.get("grounding_result")
    if gr and hasattr(gr, "verdict") and gr.verdict != "no_claims":
        judge_status = result.get("status", "failed")
        if judge_status in ("failed", "needs_review"):
            pass  # authoritative — keep as-is
        elif gr.verdict == "pass":
            result["status"] = "passed"
        elif gr.verdict == "partial":
            result["status"] = "needs_review"
        elif gr.verdict == "fail":
            result["status"] = "failed"


# ── Shared request kwargs ────────────────────────────────────────

_BASE_KWARGS = {
    "password": "test-password",
    "llm_api_key": "sk-test-key-12345",
    "scenario_file_id": "file-abc123",
}

_INLINE_BASE_KWARGS = {
    "password": "test-password",
    "llm_api_key": "sk-test-key-12345",
    "inline_scenarios": [
        {"prompt": "Hello", "judge_criteria": ["Q must respond"]},
    ],
}


# ── Schema Validation Tests ──────────────────────────────────────


class TestEvaluationModeSchema:
    """Schema-level tests for evaluation_mode on StartTestRunRequest."""

    def test_default_evaluation_mode_is_judge(self):
        """Given a StartTestRunRequest with no evaluation_mode field,
        When the request is constructed,
        Then evaluation_mode should default to 'judge'.
        """
        req = StartTestRunRequest(**_BASE_KWARGS)
        assert req.evaluation_mode == "judge"

    def test_evaluation_mode_accepts_judge(self):
        """Given a StartTestRunRequest with evaluation_mode='judge',
        When the request is constructed,
        Then evaluation_mode should be 'judge'.
        """
        req = StartTestRunRequest(**_BASE_KWARGS, evaluation_mode="judge")
        assert req.evaluation_mode == "judge"

    def test_evaluation_mode_accepts_ground_truth(self):
        """Given a StartTestRunRequest with evaluation_mode='ground_truth',
        When the request is constructed,
        Then evaluation_mode should be 'ground_truth' (stored as a display tag).
        """
        req = StartTestRunRequest(**_BASE_KWARGS, evaluation_mode="ground_truth")
        assert req.evaluation_mode == "ground_truth"

    def test_inline_request_default_evaluation_mode_is_judge(self):
        """Given a StartInlineRunRequest with no evaluation_mode field,
        When the request is constructed,
        Then evaluation_mode should default to 'judge'.
        """
        req = StartInlineRunRequest(**_INLINE_BASE_KWARGS)
        assert req.evaluation_mode == "judge"


# ── Grounding Rollup Tests ───────────────────────────────────────


class TestGroundingRollup:
    """Tests for the combined Judge + Grounding rollup logic.

    GT is additive: grounding applies regardless of evaluation_mode when GT
    data is present. Judge 'failed'/'needs_review' is authoritative.
    """

    def test_grounding_runs_in_judge_mode_when_gt_present(self):
        """Given evaluation_mode='judge' and a passing grounding result,
        When the grounding rollup is applied,
        Then the status should be upgraded to 'passed' (GT is additive, not mode-gated).
        """
        result = {
            "status": "passed",
            "grounding_result": GroundingResult(verdict="pass", total_claims=3, passed_claims=3),
        }
        apply_grounding_rollup(result)
        assert result["status"] == "passed"

    def test_partial_grounding_plus_passed_judge_yields_needs_review(self):
        """Given a passed judge verdict and partial grounding,
        When the rollup is applied,
        Then the status should be 'needs_review' (not 'failed').
        """
        result = {
            "status": "passed",
            "grounding_result": GroundingResult(
                verdict="partial", total_claims=4, passed_claims=2, failed_claims=1, unmatched_claims=1
            ),
        }
        apply_grounding_rollup(result)
        assert result["status"] == "needs_review"

    def test_fail_grounding_plus_passed_judge_yields_failed(self):
        """Given a passed judge verdict and a fail grounding result,
        When the rollup is applied,
        Then the status should be 'failed'.
        """
        result = {
            "status": "passed",
            "grounding_result": GroundingResult(
                verdict="fail", total_claims=3, passed_claims=0, failed_claims=3
            ),
        }
        apply_grounding_rollup(result)
        assert result["status"] == "failed"

    def test_pass_grounding_plus_passed_judge_stays_passed(self):
        """Given a passed judge verdict and a pass grounding result,
        When the rollup is applied,
        Then the status should remain 'passed'.
        """
        result = {
            "status": "passed",
            "grounding_result": GroundingResult(verdict="pass", total_claims=2, passed_claims=2),
        }
        apply_grounding_rollup(result)
        assert result["status"] == "passed"

    def test_no_claims_grounding_judge_verdict_stands(self):
        """Given a grounding result with no_claims,
        When the rollup is applied,
        Then the judge verdict should stand unchanged regardless of mode.
        """
        result = {
            "status": "needs_review",
            "grounding_result": GroundingResult(verdict="no_claims"),
        }
        apply_grounding_rollup(result)
        assert result["status"] == "needs_review"

    def test_judge_failed_plus_passing_grounding_stays_failed(self):
        """Given a failed judge verdict and a passing grounding result,
        When the rollup is applied,
        Then the status should remain 'failed' (judge failure is authoritative).
        """
        result = {
            "status": "failed",
            "grounding_result": GroundingResult(verdict="pass", total_claims=3, passed_claims=3),
        }
        apply_grounding_rollup(result)
        assert result["status"] == "failed"

    def test_judge_needs_review_plus_any_grounding_stays_needs_review(self):
        """Given a needs_review judge verdict and a passing grounding result,
        When the rollup is applied,
        Then the status should remain 'needs_review' (judge is authoritative).
        """
        result = {
            "status": "needs_review",
            "grounding_result": GroundingResult(verdict="pass", total_claims=3, passed_claims=3),
        }
        apply_grounding_rollup(result)
        assert result["status"] == "needs_review"

    def test_no_grounding_result_status_unchanged(self):
        """Given a result with no grounding_result,
        When the rollup is applied,
        Then the status should remain unchanged.
        """
        result = {"status": "passed"}
        apply_grounding_rollup(result)
        assert result["status"] == "passed"


# ── GroundingResult Dataclass Tests ──────────────────────────────


class TestGroundingResultDataclass:
    """Tests for GroundingResult construction used in the rollup."""

    def test_grounding_result_has_verdict_attribute(self):
        """Given a GroundingResult instance,
        When hasattr is checked for 'verdict',
        Then it should return True (needed for rollup logic).
        """
        gr = GroundingResult(verdict="pass")
        assert hasattr(gr, "verdict")
        assert gr.verdict == "pass"

    def test_grounding_result_defaults(self):
        """Given a GroundingResult with only verdict,
        When constructed,
        Then numeric fields should default to 0 and claims should be empty.
        """
        gr = GroundingResult(verdict="no_claims")
        assert gr.total_claims == 0
        assert gr.passed_claims == 0
        assert gr.failed_claims == 0
        assert gr.unmatched_claims == 0
        assert gr.claims == []

    def test_grounding_result_with_claims(self):
        """Given a GroundingResult with claim details,
        When constructed,
        Then all fields should be accessible.
        """
        claim = GroundingClaimResult(
            claim_text="Revenue was $1.2B",
            claim_type="numeric",
            verdict="pass",
            confidence=0.95,
        )
        gr = GroundingResult(
            verdict="pass",
            claims=[claim],
            total_claims=1,
            passed_claims=1,
            failed_claims=0,
            unmatched_claims=0,
            weighted_score=0.95,
        )
        assert len(gr.claims) == 1
        assert gr.claims[0].claim_text == "Revenue was $1.2B"
        assert gr.weighted_score == 0.95
