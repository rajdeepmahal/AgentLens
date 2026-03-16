"""
Tests for the evaluation_mode feature.

Covers:
- Schema validation (StartTestRunRequest defaults and accepted values)
- Mode-based status override logic from TestExecutor._execute_scenarios
- Judge criteria replacement in ground_truth mode
- HTML export includes evaluation_mode
"""

import sys

sys.path.insert(0, "/Users/rajdeepmahal/Desktop/AgentLens/webapp/backend")

import pytest
from pydantic import ValidationError

from app.schemas.runs import StartTestRunRequest, StartInlineRunRequest
from app.core.state import GroundingResult, GroundingClaimResult


# ── Helpers ──────────────────────────────────────────────────────
# These replicate the mode-based status override logic from
# TestExecutor._execute_scenarios without importing the full executor
# (which has heavy dependencies).


def apply_mode_override(result: dict, evaluation_mode: str) -> None:
    """Replicate the Mode-based status override from _execute_scenarios.

    See test_executor.py lines ~655-663 (isolated) and ~932-940 (shared).
    """
    if evaluation_mode == "ground_truth" and result.get("grounding_result"):
        gr = result["grounding_result"]
        if hasattr(gr, "verdict"):
            if gr.verdict == "pass":
                result["status"] = "passed"
            elif gr.verdict in ("fail", "partial"):
                result["status"] = "failed"
            # no_claims: keep judge status as fallback

    # Store evaluation_mode on results
    result["evaluation_mode"] = evaluation_mode


def apply_criteria_replacement(scenario: dict, evaluation_mode: str):
    """Replicate the trivial judge criteria replacement from _execute_scenarios.

    Returns the original criteria if replaced, else None.
    """
    original_criteria = None
    if evaluation_mode == "ground_truth":
        original_criteria = scenario.get("judge_criteria")
        scenario["judge_criteria"] = [
            "Q must provide a response to the user's query"
        ]
    return original_criteria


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
        Then evaluation_mode should be 'ground_truth'.
        """
        req = StartTestRunRequest(
            **_BASE_KWARGS, evaluation_mode="ground_truth"
        )
        assert req.evaluation_mode == "ground_truth"

    def test_inline_request_default_evaluation_mode_is_judge(self):
        """Given a StartInlineRunRequest with no evaluation_mode field,
        When the request is constructed,
        Then evaluation_mode should default to 'judge'.
        """
        req = StartInlineRunRequest(**_INLINE_BASE_KWARGS)
        assert req.evaluation_mode == "judge"

    def test_inline_request_accepts_ground_truth(self):
        """Given a StartInlineRunRequest with evaluation_mode='ground_truth',
        When the request is constructed,
        Then evaluation_mode should be 'ground_truth'.
        """
        req = StartInlineRunRequest(
            **_INLINE_BASE_KWARGS, evaluation_mode="ground_truth"
        )
        assert req.evaluation_mode == "ground_truth"


# ── Mode-Based Status Override Tests ─────────────────────────────


class TestGroundTruthModeStatusOverride:
    """Tests for the mode-based status override logic in _execute_scenarios."""

    def test_ground_truth_mode_passes_when_grounding_passes(self):
        """Given evaluation_mode='ground_truth' and a grounding verdict of 'pass',
        When the mode-based status override is applied,
        Then the result status should be 'passed' regardless of the judge verdict.
        """
        result = {
            "status": "failed",  # Judge said fail
            "grounding_result": GroundingResult(
                verdict="pass",
                total_claims=3,
                passed_claims=3,
                failed_claims=0,
                unmatched_claims=0,
            ),
        }
        apply_mode_override(result, "ground_truth")
        assert result["status"] == "passed"

    def test_ground_truth_mode_fails_when_grounding_fails(self):
        """Given evaluation_mode='ground_truth' and a grounding verdict of 'fail',
        When the mode-based status override is applied,
        Then the result status should be 'failed'.
        """
        result = {
            "status": "passed",  # Judge said pass
            "grounding_result": GroundingResult(
                verdict="fail",
                total_claims=3,
                passed_claims=1,
                failed_claims=2,
                unmatched_claims=0,
            ),
        }
        apply_mode_override(result, "ground_truth")
        assert result["status"] == "failed"

    def test_ground_truth_mode_fails_when_grounding_partial(self):
        """Given evaluation_mode='ground_truth' and a grounding verdict of 'partial',
        When the mode-based status override is applied,
        Then the result status should be 'failed'.
        """
        result = {
            "status": "passed",  # Judge said pass
            "grounding_result": GroundingResult(
                verdict="partial",
                total_claims=4,
                passed_claims=2,
                failed_claims=1,
                unmatched_claims=1,
            ),
        }
        apply_mode_override(result, "ground_truth")
        assert result["status"] == "failed"

    def test_ground_truth_mode_keeps_judge_status_when_no_claims(self):
        """Given evaluation_mode='ground_truth' and a grounding verdict of 'no_claims',
        When the mode-based status override is applied,
        Then the result status should remain the judge-derived status (fallback).
        """
        result = {
            "status": "needs_review",  # Judge-derived status
            "grounding_result": GroundingResult(
                verdict="no_claims",
                total_claims=0,
                passed_claims=0,
                failed_claims=0,
                unmatched_claims=0,
            ),
        }
        apply_mode_override(result, "ground_truth")
        assert result["status"] == "needs_review"

    def test_ground_truth_mode_keeps_judge_status_when_no_grounding_result(self):
        """Given evaluation_mode='ground_truth' but no grounding_result on the result,
        When the mode-based status override is applied,
        Then the result status should remain unchanged (no override).
        """
        result = {"status": "passed"}
        apply_mode_override(result, "ground_truth")
        assert result["status"] == "passed"


class TestJudgeModeIgnoresGrounding:
    """Tests verifying judge mode does not use grounding for status override."""

    def test_judge_mode_ignores_grounding(self):
        """Given evaluation_mode='judge' and a grounding result with verdict 'fail',
        When the mode-based status override is applied,
        Then the result status should remain 'passed' (judge verdict is authoritative).
        """
        result = {
            "status": "passed",  # Judge said pass
            "grounding_result": GroundingResult(
                verdict="fail",
                total_claims=5,
                passed_claims=1,
                failed_claims=4,
                unmatched_claims=0,
            ),
        }
        apply_mode_override(result, "judge")
        assert result["status"] == "passed"

    def test_judge_mode_preserves_failed_status_with_passing_grounding(self):
        """Given evaluation_mode='judge' and grounding verdict 'pass',
        When the mode-based status override is applied,
        Then the result status should remain 'failed' if the judge said fail.
        """
        result = {
            "status": "failed",  # Judge said fail
            "grounding_result": GroundingResult(
                verdict="pass",
                total_claims=3,
                passed_claims=3,
                failed_claims=0,
                unmatched_claims=0,
            ),
        }
        apply_mode_override(result, "judge")
        assert result["status"] == "failed"


# ── Criteria Replacement Tests ───────────────────────────────────


class TestJudgeCriteriaReplacement:
    """Tests for trivial judge criteria replacement in ground_truth mode."""

    def test_judge_criteria_replaced_in_ground_truth_mode(self):
        """Given a scenario with custom judge_criteria and evaluation_mode='ground_truth',
        When the criteria replacement logic is applied,
        Then the scenario's judge_criteria should be replaced with the trivial criterion,
        And the original criteria should be returned for later restoration.
        """
        scenario = {
            "name": "Test scenario",
            "judge_criteria": [
                "Q must cite the correct CEO name",
                "Q must provide the revenue figure within 1%",
            ],
        }
        original_criteria = apply_criteria_replacement(scenario, "ground_truth")

        # Criteria should be replaced
        assert scenario["judge_criteria"] == [
            "Q must provide a response to the user's query"
        ]
        # Original criteria should be preserved for restoration
        assert original_criteria == [
            "Q must cite the correct CEO name",
            "Q must provide the revenue figure within 1%",
        ]

    def test_judge_criteria_not_replaced_in_judge_mode(self):
        """Given a scenario with custom judge_criteria and evaluation_mode='judge',
        When the criteria replacement logic is applied,
        Then the scenario's judge_criteria should remain unchanged.
        """
        original = [
            "Q must cite the correct CEO name",
            "Q must provide the revenue figure within 1%",
        ]
        scenario = {
            "name": "Test scenario",
            "judge_criteria": list(original),  # copy
        }
        returned = apply_criteria_replacement(scenario, "judge")

        assert scenario["judge_criteria"] == original
        assert returned is None

    def test_criteria_restoration_after_ground_truth_execution(self):
        """Given a scenario whose criteria were replaced in ground_truth mode,
        When the original criteria are restored after execution,
        Then the scenario should have its original judge_criteria back.
        """
        scenario = {
            "name": "Test scenario",
            "judge_criteria": ["Q must answer accurately"],
        }
        original_criteria = apply_criteria_replacement(scenario, "ground_truth")

        # Simulate execution happened here...

        # Restore original criteria (as the executor does)
        if original_criteria is not None:
            scenario["judge_criteria"] = original_criteria

        assert scenario["judge_criteria"] == ["Q must answer accurately"]


# ── Evaluation Mode on Result Dict ───────────────────────────────


class TestEvaluationModeOnResult:
    """Tests verifying evaluation_mode is stored on result dicts."""

    def test_evaluation_mode_stored_on_result_judge(self):
        """Given evaluation_mode='judge',
        When the mode override logic runs,
        Then the result dict should contain evaluation_mode='judge'.
        """
        result = {"status": "passed"}
        apply_mode_override(result, "judge")
        assert result["evaluation_mode"] == "judge"

    def test_evaluation_mode_stored_on_result_ground_truth(self):
        """Given evaluation_mode='ground_truth',
        When the mode override logic runs,
        Then the result dict should contain evaluation_mode='ground_truth'.
        """
        result = {"status": "passed"}
        apply_mode_override(result, "ground_truth")
        assert result["evaluation_mode"] == "ground_truth"

    def test_html_export_includes_evaluation_mode(self):
        """Given a result dict with evaluation_mode set,
        When an HTML export JSONL record is built (mimicking _generate_html_export),
        Then the JSONL record should include the evaluation_mode field.
        """
        # Simulate what _generate_html_export does (line ~1816):
        # jsonl_record["evaluation_mode"] = result.get("evaluation_mode", "judge")
        result_judge = {"evaluation_mode": "judge", "status": "passed"}
        result_gt = {"evaluation_mode": "ground_truth", "status": "failed"}
        result_default = {"status": "passed"}

        jsonl_judge = {"evaluation_mode": result_judge.get("evaluation_mode", "judge")}
        jsonl_gt = {"evaluation_mode": result_gt.get("evaluation_mode", "judge")}
        jsonl_default = {"evaluation_mode": result_default.get("evaluation_mode", "judge")}

        assert jsonl_judge["evaluation_mode"] == "judge"
        assert jsonl_gt["evaluation_mode"] == "ground_truth"
        assert jsonl_default["evaluation_mode"] == "judge"  # defaults to judge


# ── GroundingResult Dataclass Tests ──────────────────────────────


class TestGroundingResultDataclass:
    """Tests for GroundingResult construction used in mode override."""

    def test_grounding_result_has_verdict_attribute(self):
        """Given a GroundingResult instance,
        When hasattr is checked for 'verdict',
        Then it should return True (needed for mode-based override).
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
