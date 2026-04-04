"""
Test Executor Service

Handles the actual execution of scenario tests with progress reporting.
"""
import asyncio
import json
import logging
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any, Set
import yaml

# Add project root to path for imports
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import settings
from app.services.progress_manager import progress_manager
from src.test_helpers.tool_checker import ToolCheckError

logger = logging.getLogger(__name__)


def _extract_criteria_verdicts(result: dict) -> List[str]:
    """Derive per-criterion verdicts from passed/failed criteria lists.

    When the judge doesn't return per-criterion breakdowns (passed_criteria /
    failed_criteria are empty), fall back to the scenario's overall verdict:
    - scenario passed  → all criteria are "pass"
    - scenario failed  → all criteria are "fail"
    - otherwise        → all criteria are "needs_review"
    """
    criteria = result.get("judge_criteria", [])
    if not criteria:
        return []

    passed = set(result.get("passed_criteria", []))
    failed = set(result.get("failed_criteria", []))

    # If the judge provided per-criterion breakdowns, use them
    if passed or failed:
        verdicts = []
        for c in criteria:
            if c in passed:
                verdicts.append("pass")
            elif c in failed:
                verdicts.append("fail")
            else:
                verdicts.append("needs_review")
        return verdicts

    # No per-criterion breakdown — infer from the overall scenario verdict
    overall = result.get("judge_verdict", "").lower()
    if overall == "pass":
        return ["pass"] * len(criteria)
    elif overall == "fail":
        return ["fail"] * len(criteria)
    else:
        return ["needs_review"] * len(criteria)


class TestExecutor:
    """
    Executes scenario tests with parallel support and progress reporting.

    This service bridges the web app with the existing test framework,
    running scenarios and reporting progress via WebSocket.
    """

    def __init__(self):
        self._cancelled_runs: Set[str] = set()
        self._active_tasks: Dict[str, asyncio.Task] = {}
        # Synchronous token refresh callback injected into QAgent adapters so
        # that 401 retries use the webapp's TokenManager.
        self._token_refresh_fn = None
        self._token_refresh_pool = None

    def register_task(self, run_id: str, task: asyncio.Task) -> None:
        """Register an asyncio.Task handle for a run so it can be cancelled."""
        self._active_tasks[run_id] = task

    def cancel_run(self, run_id: str) -> None:
        """Cancel a running test run aggressively.

        Sets the cooperative flag (checked between scenarios) AND cancels
        the asyncio.Task, which raises CancelledError in any in-flight
        await — killing active HTTP requests immediately.
        """
        self._cancelled_runs.add(run_id)
        task = self._active_tasks.get(run_id)
        if task and not task.done():
            task.cancel()

    def is_cancelled(self, run_id: str) -> bool:
        """Check if a run has been cancelled."""
        return run_id in self._cancelled_runs
    
    async def execute_inline_run(
        self,
        run_id: str,
        scenarios: List[Dict[str, Any]],
        config: Dict[str, Any],
        password: str,
        llm_api_key: str,
        ground_truth_file_id: Optional[str] = None,
        ground_truth_file_ids: Optional[List[str]] = None,
        data_dictionary_file_id: Optional[str] = None,
        tolerance_value: float = 1.0,
        tolerance_mode: str = "percent",
        run_count: int = 1,
        evaluation_mode: str = "judge",
        deep_eval: bool = False,
    ):
        """
        Execute a test run from inline-authored scenarios.

        This is a separate entry point for inline prompts.  It shares all
        execution logic with execute_test_run via _execute_scenarios().
        """
        from app.core.state import app_state, RunStatus

        logger.info(f"Starting inline test run {run_id} with {len(scenarios)} scenarios")

        try:
            # Resolve per-scenario file attachments
            for scenario in scenarios:
                att_ids = scenario.pop("_file_attachment_ids", [])
                # Backward compat: also check singular key
                singular_id = scenario.pop("_file_attachment_id", None)
                if singular_id and singular_id not in att_ids:
                    att_ids.insert(0, singular_id)
                if att_ids:
                    paths = []
                    for att_id in att_ids:
                        attachment = await app_state.get_attachment(att_id)
                        if attachment:
                            paths.append(str(Path(attachment.file_path).resolve()))
                            logger.info(f"Inline attachment resolved: {attachment.filename}")
                    if len(paths) == 1:
                        scenario["file_attachment"] = paths[0]
                    elif paths:
                        scenario["file_attachments"] = paths

            # Expand by run_count
            run_count = max(1, min(run_count, 10))
            expanded = []
            for s in scenarios:
                for iteration in range(1, run_count + 1):
                    copy = dict(s)
                    copy["_iteration"] = iteration
                    expanded.append(copy)
            scenarios = expanded

            total_scenarios = len(scenarios)

            await self._run_scenarios_pipeline(
                run_id=run_id,
                scenarios=scenarios,
                total_scenarios=total_scenarios,
                config=config,
                password=password,
                llm_api_key=llm_api_key,
                ground_truth_file_id=ground_truth_file_id,
                ground_truth_file_ids=ground_truth_file_ids,
                data_dictionary_file_id=data_dictionary_file_id,
                tolerance_value=tolerance_value,
                tolerance_mode=tolerance_mode,
                uploaded_attachment_paths=None,
                evaluation_mode=evaluation_mode,
                deep_eval=deep_eval,
            )

        except asyncio.CancelledError:
            logger.info(f"Inline test run {run_id} was cancelled")
            await self._mark_run_cancelled(run_id)

        except Exception as e:
            logger.error(f"Inline test run {run_id} failed: {e}", exc_info=True)
            await self._mark_run_failed(run_id, str(e))

        finally:
            self._clear_sensitive_env_vars()
            self._cancelled_runs.discard(run_id)
            self._active_tasks.pop(run_id, None)
            if self._token_refresh_pool:
                self._token_refresh_pool.shutdown(wait=False)
                self._token_refresh_pool = None

    async def execute_test_run(
        self,
        run_id: str,
        scenario_file_path: str,
        config: Dict[str, Any],
        password: str,
        llm_api_key: str,
        markers: Optional[List[str]] = None,
        scenario_ids: Optional[List[int]] = None,
        ground_truth_file_id: Optional[str] = None,
        ground_truth_file_ids: Optional[List[str]] = None,
        data_dictionary_file_id: Optional[str] = None,
        tolerance_value: float = 1.0,
        tolerance_mode: str = "percent",
        run_count: int = 1,
        file_attachment_ids: Optional[List[str]] = None,
        evaluation_mode: str = "judge",
        deep_eval: bool = False,
    ):
        """
        Execute a test run with all scenarios.

        This is the main entry point called from the API background task.
        """
        from app.core.state import app_state, RunStatus, ScenarioResult, ScenarioStatus

        logger.info(f"Starting test run {run_id}")

        try:
            # Load scenarios from file
            with open(scenario_file_path, "r") as f:
                data = yaml.safe_load(f)

            scenarios = data.get("scenarios", [])

            # Filter scenarios if needed
            if markers:
                scenarios = [
                    s for s in scenarios
                    if any(m in s.get("markers", []) for m in markers)
                ]

            if scenario_ids:
                scenarios = [
                    s for s in scenarios
                    if s.get("testrail_id") in scenario_ids
                ]

            # Expand scenarios by run_count — each copy gets an _iteration tag.
            # When run_count == 1 (default) this produces the same list with _iteration=1.
            run_count = max(1, min(run_count, 10))  # clamp 1-10
            expanded_scenarios = []
            for s in scenarios:
                for iteration in range(1, run_count + 1):
                    copy = dict(s)
                    copy["_iteration"] = iteration
                    expanded_scenarios.append(copy)
            scenarios = expanded_scenarios

            total_scenarios = len(scenarios)

            # Resolve uploaded file attachment paths if provided
            uploaded_attachment_paths: List[str] = []
            for att_id in (file_attachment_ids or []):
                attachment = await app_state.get_attachment(att_id)
                if attachment:
                    path = str(Path(attachment.file_path).resolve())
                    uploaded_attachment_paths.append(path)
                    logger.info(f"File attachment resolved: {attachment.filename} -> {path}")
                else:
                    logger.warning(f"File attachment {att_id} not found in state")

            await self._run_scenarios_pipeline(
                run_id=run_id,
                scenarios=scenarios,
                total_scenarios=total_scenarios,
                config=config,
                password=password,
                llm_api_key=llm_api_key,
                ground_truth_file_id=ground_truth_file_id,
                ground_truth_file_ids=ground_truth_file_ids,
                data_dictionary_file_id=data_dictionary_file_id,
                tolerance_value=tolerance_value,
                tolerance_mode=tolerance_mode,
                uploaded_attachment_paths=uploaded_attachment_paths,
                evaluation_mode=evaluation_mode,
                deep_eval=deep_eval,
            )

        except asyncio.CancelledError:
            logger.info(f"Test run {run_id} was cancelled")
            await self._mark_run_cancelled(run_id)

        except Exception as e:
            logger.error(f"Test run {run_id} failed: {e}", exc_info=True)
            await self._mark_run_failed(run_id, str(e))

        finally:
            self._clear_sensitive_env_vars()
            self._cancelled_runs.discard(run_id)
            self._active_tasks.pop(run_id, None)
            if self._token_refresh_pool:
                self._token_refresh_pool.shutdown(wait=False)
                self._token_refresh_pool = None

    async def _run_scenarios_pipeline(
        self,
        run_id: str,
        scenarios: List[Dict[str, Any]],
        total_scenarios: int,
        config: Dict[str, Any],
        password: str,
        llm_api_key: str,
        ground_truth_file_id: Optional[str] = None,
        ground_truth_file_ids: Optional[List[str]] = None,
        data_dictionary_file_id: Optional[str] = None,
        tolerance_value: float = 1.0,
        tolerance_mode: str = "percent",
        uploaded_attachment_paths: Optional[List[str]] = None,
        evaluation_mode: str = "judge",
        deep_eval: bool = False,
    ):
        """
        Shared execution pipeline used by both file-based and inline runs.

        Handles: status update, token fetch, ground truth loading, scenario
        execution, result aggregation, HTML export, and completion broadcast.
        """
        from app.core.state import app_state, RunStatus

        # Check if run was cancelled before execution started
        if self.is_cancelled(run_id):
            await app_state.update_run(
                run_id,
                status=RunStatus.CANCELLED,
                completed_at=datetime.utcnow(),
            )
            return

        # Update run status to running
        await app_state.update_run(
            run_id,
            status=RunStatus.RUNNING,
            started_at=datetime.utcnow(),
            total_scenarios=total_scenarios
        )

        # Broadcast run started
        await progress_manager.broadcast(run_id, {
            "type": "run_started",
            "run_id": run_id,
            "total_scenarios": total_scenarios,
            "environment": config["environment"],
            "llm_model": config["llm_model"],
        })

        # Set env vars that src/ modules still read
        self._set_shared_env_vars(config, llm_api_key)

        # Fetch token
        token = await self._fetch_token(config, password)
        if not token:
            raise Exception("Failed to fetch authentication token")

        logger.info(f"Token fetched, length={len(token)}")

        # Notify frontend that authentication is done so it can
        # transition from "Authentication in progress" to the next step.
        await progress_manager.broadcast(run_id, {
            "type": "auth_completed",
            "run_id": run_id,
        })

        # Build token-refresh callback for QAgent adapter 401 retries
        self._token_refresh_fn = self._make_token_refresh_fn(config, password)

        # Load ground truth data if provided
        # Merge singular + plural file IDs into one list (backward compat)
        merged_gt_ids: List[str] = list(ground_truth_file_ids or [])
        if ground_truth_file_id and ground_truth_file_id not in merged_gt_ids:
            merged_gt_ids.insert(0, ground_truth_file_id)

        gt_data = None
        synonym_map = None
        if merged_gt_ids:
            gt_data, synonym_map = await self._load_ground_truth_bundle(
                merged_gt_ids, data_dictionary_file_id
            )
            logger.info(f"Ground truth loaded: gt_data={'YES' if gt_data else 'NO'}, rows={len(gt_data.get('rows', [])) if gt_data else 0}, synonym_map={'YES' if synonym_map else 'NO'} ({len(synonym_map) if synonym_map else 0} entries), files={len(merged_gt_ids)}")
        else:
            logger.info(f"No ground truth file provided (ground_truth_file_id={ground_truth_file_id})")

        # Deep Eval: generate CoT evaluation sub-steps before scenario execution
        cot_steps_map: Dict[str, List[str]] = {}
        if deep_eval:
            from app.services.cot_generator import generate_cot_steps
            logger.info(f"Deep Eval enabled for run {run_id} — generating CoT evaluation steps")
            await progress_manager.broadcast(run_id, {
                "type": "deep_eval_started",
                "run_id": run_id,
            })
            # Collect all unique criteria across all scenarios
            all_criteria: List[str] = []
            seen: set = set()
            for s in scenarios:
                for c in s.get("judge_criteria", []):
                    if c not in seen:
                        all_criteria.append(c)
                        seen.add(c)
            if all_criteria:
                cot_steps_map = await generate_cot_steps(
                    criteria=all_criteria,
                    llm_api_key=llm_api_key,
                    llm_model=config.get("llm_model", "gpt-4o-mini"),
                )
            await progress_manager.broadcast(run_id, {
                "type": "deep_eval_completed",
                "run_id": run_id,
                "criteria_count": len(cot_steps_map),
            })
            logger.info(f"Deep Eval CoT generated for {len(cot_steps_map)}/{len(all_criteria)} criteria")
            # Log the actual sub-steps for debugging
            for criterion, steps in cot_steps_map.items():
                logger.info(f"[DeepEval CoT] Criterion: {criterion}")
                for i, step in enumerate(steps, 1):
                    logger.info(f"[DeepEval CoT]   Sub-step {i}: {step}")

        # Inject CoT steps into scenario dicts for the judge prompt builder
        if cot_steps_map:
            for s in scenarios:
                s["_cot_steps_map"] = cot_steps_map

        # Execute scenarios — shared mode runs sequentially in one chat,
        # isolated mode (default) runs in parallel with separate chats.
        conversation_mode = config.get("conversation_mode", "isolated")
        logger.info(f"[SharedSession] conversation_mode='{conversation_mode}' for run {run_id}")

        if conversation_mode == "shared":
            results = await self._execute_scenarios_shared(
                run_id=run_id,
                scenarios=scenarios,
                config=config,
                gt_data=gt_data,
                synonym_map=synonym_map,
                tolerance_value=tolerance_value,
                tolerance_mode=tolerance_mode,
                llm_api_key=llm_api_key,
                uploaded_attachment_paths=uploaded_attachment_paths,
                token=token,
                password=password,
                evaluation_mode=evaluation_mode,
            )
        else:
            results = await self._execute_scenarios(
                run_id=run_id,
                scenarios=scenarios,
                config=config,
                parallel_workers=config.get("parallel_workers", 3),
                gt_data=gt_data,
                synonym_map=synonym_map,
                tolerance_value=tolerance_value,
                tolerance_mode=tolerance_mode,
                llm_api_key=llm_api_key,
                uploaded_attachment_paths=uploaded_attachment_paths,
                token=token,
                password=password,
                evaluation_mode=evaluation_mode,
            )

        # Tag results with deep_eval flag for HTML export
        if deep_eval:
            for r in results:
                r["deep_eval"] = True

        # If cancelled, skip all post-processing (summary, HTML export, broadcast).
        # The cancel endpoint already set the run status to CANCELLED and the
        # executor's CancelledError handler broadcasts run_completed.
        if self.is_cancelled(run_id):
            logger.info(f"Run {run_id} was cancelled — skipping post-processing")
            await self._mark_run_cancelled(run_id)
            return

        # Calculate summary
        passed = sum(1 for r in results if r["status"] == "passed")
        failed = sum(1 for r in results if r["status"] == "failed")
        needs_review = sum(1 for r in results if r["status"] == "needs_review")
        skipped = sum(1 for r in results if r["status"] == "skipped")

        # Calculate grounding summary
        grounding_passed = sum(
            1 for r in results
            if r.get("grounding_result") and r["grounding_result"].verdict == "pass"
        )
        grounding_failed = sum(
            1 for r in results
            if r.get("grounding_result") and r["grounding_result"].verdict in ("fail", "partial")
        )

        # Duration
        test_run = await app_state.get_run(run_id)
        completed_at = datetime.utcnow()
        duration_seconds = None
        if test_run and test_run.started_at:
            duration_seconds = (completed_at - test_run.started_at).total_seconds()

        # Generate HTML export
        html_export = await self._generate_html_export(run_id, results, config)

        # Update run with final results
        await app_state.update_run(
            run_id,
            status=RunStatus.COMPLETED,
            completed_at=completed_at,
            passed=passed,
            failed=failed,
            needs_review=needs_review,
            skipped=skipped,
            duration_seconds=duration_seconds,
            html_export=html_export,
            grounding_passed=grounding_passed,
            grounding_failed=grounding_failed,
        )

        # Broadcast run completed
        await progress_manager.broadcast(run_id, {
            "type": "run_completed",
            "run_id": run_id,
            "status": "completed",
            "total_scenarios": total_scenarios,
            "passed": passed,
            "failed": failed,
            "needs_review": needs_review,
            "skipped": skipped,
            "duration_seconds": duration_seconds,
        })

        logger.info(f"Test run {run_id} completed: {passed}/{total_scenarios} passed")

    def _set_shared_env_vars(
        self,
        config: Dict[str, Any],
        llm_api_key: str,
    ):
        """Set only the env vars that src/ modules still read.

        scenario_logger reads TEST_ENV, Q_AGENT_API, SCENARIO_MODEL, Q_AGENT_VERSION
        for HTML report metadata.  reasoning_normalizer reads the LLM API key and
        NORMALIZER_MODEL.  Everything else is passed explicitly via the config dict.
        """
        os.environ["TEST_ENV"] = config["environment"]
        os.environ["Q_AGENT_API"] = config.get("api_url", "")
        os.environ["SCENARIO_MODEL"] = config.get("llm_model", "gpt-4o-mini")
        os.environ["Q_AGENT_VERSION"] = config.get("q_agent_version", "") or ""

        llm_model = config.get("llm_model", "gpt-4o-mini")
        if "claude" in llm_model.lower():
            os.environ["ANTHROPIC_API_KEY"] = llm_api_key
        else:
            os.environ["OPENAI_API_KEY"] = llm_api_key

    @staticmethod
    def _clear_sensitive_env_vars() -> None:
        """Remove API keys from env vars after a run completes to prevent leakage."""
        for key in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
            os.environ.pop(key, None)
    
    async def _fetch_token(
        self,
        config: Dict[str, Any],
        password: str,
    ) -> Optional[str]:
        """
        Fetch authentication token.
        
        Uses the existing token fetcher with caching support.
        """
        from app.services.token_manager import token_manager
        
        return await token_manager.get_token(
            base_url=config.get("base_url", ""),
            email=config.get("user_email", ""),
            password=password,
            environment=config["environment"],
        )

    def _make_token_refresh_fn(
        self,
        config: Dict[str, Any],
        password: str,
    ):
        """
        Build a *synchronous* callback that the QAgent adapter can call on 401.

        The adapter's ``_post`` method is async but calls the refresh callback
        synchronously.  We bridge async → sync by running ``force_refresh``
        in a new thread with its own event loop (safe because the token manager
        is thread-safe via asyncio.Lock).
        """
        import asyncio as _asyncio
        from concurrent.futures import ThreadPoolExecutor
        from app.services.token_manager import token_manager

        base_url = config.get("base_url", "")
        email = config.get("user_email", "")
        environment = config["environment"]
        # Single-thread pool kept alive for the duration of the run;
        # stored on self so it can be shut down when the run completes.
        _pool = ThreadPoolExecutor(max_workers=1)
        self._token_refresh_pool = _pool

        def _run_in_thread() -> Optional[str]:
            loop = _asyncio.new_event_loop()
            try:
                return loop.run_until_complete(
                    token_manager.force_refresh(base_url, email, password, environment)
                )
            finally:
                loop.close()

        def refresh() -> str:
            logger.info("401 received — refreshing token via webapp TokenManager...")
            future = _pool.submit(_run_in_thread)
            new_token = future.result(timeout=120)  # generous timeout for browser automation
            if new_token:
                logger.info("Token refreshed successfully via webapp TokenManager")
                return new_token
            raise RuntimeError("Token refresh via webapp TokenManager failed after retries")

        return refresh

    async def _execute_scenarios(
        self,
        run_id: str,
        scenarios: List[Dict[str, Any]],
        config: Dict[str, Any],
        parallel_workers: int,
        gt_data: Optional[Dict[str, Any]] = None,
        synonym_map: Optional[Dict[str, List[str]]] = None,
        tolerance_value: float = 1.0,
        tolerance_mode: str = "percent",
        llm_api_key: Optional[str] = None,
        uploaded_attachment_paths: Optional[List[str]] = None,
        token: str = "",
        password: str = "",
        evaluation_mode: str = "judge",
    ) -> List[Dict[str, Any]]:
        """
        Execute scenarios with parallel support.

        Uses asyncio semaphore to limit concurrent executions.
        """
        semaphore = asyncio.Semaphore(parallel_workers)
        results = []
        completed_count = 0
        total = len(scenarios)
        
        async def run_single(scenario: Dict[str, Any], index: int) -> Dict[str, Any]:
            nonlocal completed_count
            iteration = scenario.get("_iteration", 1)

            async with semaphore:
                if self.is_cancelled(run_id):
                    return {
                        "testrail_id": scenario.get("testrail_id", 0),
                        "scenario_name": scenario.get("name", "Unknown"),
                        "iteration": iteration,
                        "status": "skipped",
                        "error_message": "Run was cancelled",
                    }
                
                # Broadcast scenario started
                await progress_manager.broadcast(run_id, {
                    "type": "scenario_started",
                    "run_id": run_id,
                    "scenario_index": index,
                    "testrail_id": scenario.get("testrail_id"),
                    "iteration": iteration,
                    "scenario_name": scenario.get("name"),
                    "total_scenarios": total,
                })
                
                start_time = datetime.utcnow()
                
                original_criteria = None

                try:
                    # Execute the scenario using the existing framework
                    result = await self._run_scenario(
                        scenario, run_id, config, uploaded_attachment_paths,
                        token=token, password=password, llm_api_key=llm_api_key,
                    )
                    result["iteration"] = iteration
                    result["judge_criteria"] = scenario.get("judge_criteria", [])

                except asyncio.CancelledError:
                    # Aggressive cancel: task was cancelled mid-flight.
                    # Re-raise so asyncio.gather sees it as cancellation.
                    raise

                except Exception as e:
                    result = {
                        "testrail_id": scenario.get("testrail_id", 0),
                        "scenario_name": scenario.get("name", "Unknown"),
                        "iteration": iteration,
                        "status": "failed",
                        "error_message": str(e),
                        "error_type": "infrastructure",
                    }

                # If run was cancelled while scenario was in-flight, skip all
                # post-processing (grounding, reclassification, broadcasting).
                # The in-flight HTTP calls can't be killed, but we stop doing
                # unnecessary work the moment they return.
                if self.is_cancelled(run_id):
                    logger.info(f"Skipping post-processing for '{scenario.get('name')}' — run was cancelled")
                    result["status"] = "skipped"
                    result["error_message"] = "Run was cancelled"
                    return result

                # Restore original criteria after scenario execution
                if original_criteria is not None:
                    scenario["judge_criteria"] = original_criteria

                # Use QAgent E2E latency (HTTP request → response only),
                # not wall-clock time which includes judge + normalizer.
                log_record = result.get("_log_record")
                e2e_total = log_record.get("e2e_latency_total_ms") if log_record else None
                if e2e_total:
                    duration_ms = int(e2e_total)
                else:
                    # Fallback to wall-clock if E2E latency not captured
                    end_time = datetime.utcnow()
                    duration_ms = int((end_time - start_time).total_seconds() * 1000)
                result["duration_ms"] = duration_ms

                # Always extract and store agent response text (used for annotation panel and grounding)
                agent_text = self._extract_agent_response_text(result.get("_log_record"))
                if agent_text:
                    result["agent_response"] = agent_text

                # Run grounded evaluation if GT data is available (additive — runs on top of judge)
                if gt_data and llm_api_key:
                    try:
                        logger.info(f"Grounding check: gt_data keys={list(gt_data.keys())}, agent_text={'YES' if agent_text else 'NO'} (len={len(agent_text) if agent_text else 0})")
                        if agent_text:
                            from app.services.grounded_evaluator import grounded_evaluator
                            grounding_result = await grounded_evaluator.evaluate(
                                agent_response=agent_text,
                                user_query=scenario.get("steps", [{}])[0].get("user", "") if scenario.get("steps") else "",
                                gt_rows=gt_data.get("rows", []),
                                gt_columns=gt_data.get("columns", []),
                                gt_raw_text=gt_data.get("raw_text"),
                                content_mode=gt_data.get("content_mode", "structured"),
                                synonym_map=synonym_map,
                                tolerance=tolerance_value,
                                tolerance_mode=tolerance_mode,
                                llm_model=config.get("llm_model", "gpt-4o-mini"),
                                llm_api_key=llm_api_key,
                            )
                            result["grounding_result"] = grounding_result
                            logger.info(f"Grounding result for {result.get('scenario_name')}: verdict={grounding_result.verdict}, passed={grounding_result.passed_claims}, failed={grounding_result.failed_claims}, unmatched={grounding_result.unmatched_claims}")
                    except Exception as e:
                        logger.error(f"Grounding evaluation failed for scenario {scenario.get('name')}: {e}", exc_info=True)

                # Visual evaluation for visualization tool calls
                if llm_api_key:
                    log_record = result.get("_log_record")
                    logger.info(f"[VisualEval] Checking for viz tools. log_record exists: {log_record is not None}, has tool_calls: {bool(log_record.get('tool_calls')) if log_record else False}")
                    viz_tool_calls = self._extract_viz_tool_calls(log_record)
                    logger.info(f"[VisualEval] Found {len(viz_tool_calls)} visualization tool calls")
                    if viz_tool_calls:
                        try:
                            from app.services.visualization_evaluator import visualization_evaluator
                            logger.info(f"[VisualEval] Starting visual evaluation for {[tc.get('function', {}).get('name') for tc in viz_tool_calls]}")
                            visual_result = await visualization_evaluator.evaluate(
                                tool_calls=viz_tool_calls,
                                agent_response_text=agent_text or "",
                                user_query=scenario.get("steps", [{}])[0].get("user", "") if scenario.get("steps") else "",
                                judge_criteria=scenario.get("judge_criteria", []),
                                llm_model=config.get("llm_model", "gpt-4o-mini"),
                                llm_api_key=llm_api_key,
                            )
                            logger.info(f"[VisualEval] Result: verdict={visual_result.verdict}, total={visual_result.total_visualizations}")
                            result["visual_eval_result"] = visual_result
                        except Exception as e:
                            logger.error(f"Visual evaluation failed: {e}", exc_info=True)

                # Reclassify status before storing/broadcasting
                self._reclassify_result(result)

                # Combined Judge + Grounding rollup (GT is additive — runs on top of judge)
                if result.get("grounding_result"):
                    gr = result["grounding_result"]
                    if hasattr(gr, 'verdict') and gr.verdict != "no_claims":
                        judge_status = result.get("status", "failed")
                        if judge_status == "failed":
                            pass  # judge failure is authoritative, keep failed
                        elif judge_status == "needs_review":
                            pass  # already needs review, keep
                        elif gr.verdict == "pass":
                            result["status"] = "passed"
                        elif gr.verdict == "partial":
                            result["status"] = "needs_review"
                        elif gr.verdict == "fail":
                            result["status"] = "failed"

                # Visual eval status override and reasoning merge:
                # Text PASS + Visual PASS → PASS (no change)
                # Text PASS + Visual FAIL/PARTIAL → NEEDS_REVIEW
                # Text FAIL + anything → FAIL (text judge is authoritative on data)
                visual_eval = result.get("visual_eval_result")
                if visual_eval and hasattr(visual_eval, 'verdict'):
                    if result["status"] == "passed" and visual_eval.verdict in ("fail", "partial", "error"):
                        result["status"] = "needs_review"
                        logger.info(f"[VisualEval] Downgraded to needs_review: text judge passed but visual eval {visual_eval.verdict}")

                    # Append visual eval reasoning to judge reasoning.
                    # Strip any verdict/step-5 text from the visual eval reasoning
                    # so it doesn't create a duplicate verdict in the HTML report.
                    viz_results = visual_eval.results if hasattr(visual_eval, 'results') else []
                    if viz_results:
                        viz_section = "\n\n3. VISUAL RENDERING\n"
                        for vr in viz_results:
                            if vr.reasoning:
                                # Strip STEP 5 / VERDICT text and "STEP N —" prefixes
                                clean_reasoning = vr.reasoning
                                for marker in ["STEP 5", "VERDICT"]:
                                    idx = clean_reasoning.upper().find(marker)
                                    if idx >= 0:
                                        clean_reasoning = clean_reasoning[:idx].rstrip()
                                # Remove "STEP N —" prefixes from bullets
                                clean_reasoning = re.sub(
                                    r'(✓|✗)\s*STEP\s*\d+\s*[—–-]\s*',
                                    r'\1 ',
                                    clean_reasoning,
                                )
                                if clean_reasoning.strip():
                                    viz_section += f"{clean_reasoning.strip()}\n"
                            if vr.visual_issues:
                                for issue in vr.visual_issues:
                                    viz_section += f"- ✗ {issue}\n"
                        existing = result.get("judge_reasoning", "") or ""
                        # Insert before "3. VERDICT" — replace only FIRST occurrence
                        if "3. VERDICT" in existing:
                            existing = existing.replace("3. VERDICT", f"{viz_section}\n4. VERDICT", 1)
                        else:
                            existing += viz_section
                        result["judge_reasoning"] = existing

                # Store evaluation_mode on results
                result["evaluation_mode"] = evaluation_mode

                completed_count += 1

                # Store result in app state so detail page can read it
                from app.core.state import app_state, ScenarioResult, ScenarioStatus
                status_map = {
                    "passed": ScenarioStatus.PASSED,
                    "failed": ScenarioStatus.FAILED,
                    "needs_review": ScenarioStatus.NEEDS_REVIEW,
                    "skipped": ScenarioStatus.SKIPPED,
                    "error": ScenarioStatus.ERROR,
                }
                # Prefer tool call names already extracted in _run_scenario;
                # fall back to raw log_record if needed
                tool_calls_for_state = result.get("tool_calls") or []

                presentation_tool_calls_for_state = TestExecutor._build_presentation_tool_calls(result.get("_log_record"))

                # Extract prompt from scenario steps
                steps = scenario.get("steps") or []
                prompt_text = steps[0].get("user", "") if steps else ""

                scenario_result = ScenarioResult(
                    testrail_id=result["testrail_id"],
                    scenario_name=result["scenario_name"],
                    iteration=result.get("iteration", 1),
                    prompt=prompt_text or None,
                    status=status_map.get(result["status"], ScenarioStatus.ERROR),
                    judge_verdict=result.get("judge_verdict"),
                    judge_reasoning=result.get("judge_reasoning"),
                    failure_type=result.get("failure_type"),
                    duration_ms=result.get("duration_ms"),
                    tool_calls=tool_calls_for_state,
                    raw_response=result.get("agent_response"),
                    error_message=result.get("error_message"),
                    error_type=result.get("error_type"),
                    grounding_result=result.get("grounding_result"),
                    visual_eval_result=result.get("visual_eval_result"),
                    judge_criteria=result.get("judge_criteria", []),
                    criteria_verdicts=_extract_criteria_verdicts(result),
                    presentation_tool_calls=presentation_tool_calls_for_state,
                )
                await app_state.add_scenario_result(run_id, scenario_result)

                # Broadcast scenario completed
                grounding_verdict = None
                gr = result.get("grounding_result")
                if gr:
                    grounding_verdict = gr.verdict

                visual_eval_verdict = None
                ve = result.get("visual_eval_result")
                if ve:
                    visual_eval_verdict = ve.verdict

                await progress_manager.broadcast(run_id, {
                    "type": "scenario_completed",
                    "run_id": run_id,
                    "testrail_id": result["testrail_id"],
                    "iteration": result.get("iteration", 1),
                    "scenario_name": result["scenario_name"],
                    "status": result["status"],
                    "duration_ms": duration_ms,
                    "judge_verdict": result.get("judge_verdict"),
                    "failure_type": result.get("failure_type"),
                    "completed_count": completed_count,
                    "total_scenarios": total,
                    "grounding_verdict": grounding_verdict,
                    "visual_eval_verdict": visual_eval_verdict,
                })

                return result
        
        # Run all scenarios with controlled parallelism
        tasks = [
            run_single(scenario, i)
            for i, scenario in enumerate(scenarios)
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # If any result is a CancelledError, the run was aggressively cancelled.
        # Re-raise so the caller (execute_test_run / execute_inline_run) handles it.
        if any(isinstance(r, asyncio.CancelledError) for r in results):
            raise asyncio.CancelledError()

        # Convert exceptions to error results
        final_results = []
        for i, r in enumerate(results):
            if isinstance(r, Exception):
                final_results.append({
                    "testrail_id": scenarios[i].get("testrail_id", 0),
                    "scenario_name": scenarios[i].get("name", "Unknown"),
                    "iteration": scenarios[i].get("_iteration", 1),
                    "status": "failed",
                    "error_message": str(r),
                    "error_type": "infrastructure",
                })
            else:
                final_results.append(r)
        
        return final_results

    async def _execute_scenarios_shared(
        self,
        run_id: str,
        scenarios: List[Dict[str, Any]],
        config: Dict[str, Any],
        gt_data: Optional[Dict[str, Any]] = None,
        synonym_map: Optional[Dict[str, List[str]]] = None,
        tolerance_value: float = 1.0,
        tolerance_mode: str = "percent",
        llm_api_key: Optional[str] = None,
        uploaded_attachment_paths: Optional[List[str]] = None,
        token: str = "",
        password: str = "",
        evaluation_mode: str = "judge",
    ) -> List[Dict[str, Any]]:
        """
        Execute scenarios sequentially in a single shared chat session.

        All scenarios reuse one QAgent adapter so that each prompt is sent
        as a follow-up message in the same conversation thread. The judge
        evaluates each scenario's criteria independently after its response
        arrives, using the conversation accumulated up to that point.
        """
        from app.core.state import app_state, ScenarioResult, ScenarioStatus

        total = len(scenarios)
        completed_count = 0
        results: List[Dict[str, Any]] = []

        # Create a single QAgent adapter that all scenarios will share
        shared_agent = self._create_agent(config, token)
        if shared_agent is None:
            # Framework import failed — fail all scenarios
            return [{
                "testrail_id": s.get("testrail_id", 0),
                "scenario_name": s.get("name", "Unknown"),
                "iteration": s.get("_iteration", 1),
                "status": "failed",
                "error_message": "Failed to import test framework",
                "error_type": "infrastructure",
            } for s in scenarios]

        logger.info(
            f"Shared session mode: running {total} scenario(s) sequentially "
            f"in chat {shared_agent.chat_id}"
        )

        # Track which file paths have been uploaded to EDS so we only process
        # each unique file once.  In shared mode, uploaded files persist in the
        # chat context, so re-uploading the same file is wasteful.  But when
        # different scenarios carry different files (inline per-prompt attachments),
        # each new file must be processed at its turn — just like a real user
        # would upload a new file mid-conversation.
        processed_attachment_keys: set[str] = set()

        for index, scenario in enumerate(scenarios):
            iteration = scenario.get("_iteration", 1)

            # Check for cancellation between scenarios
            if self.is_cancelled(run_id):
                results.append({
                    "testrail_id": scenario.get("testrail_id", 0),
                    "scenario_name": scenario.get("name", "Unknown"),
                    "iteration": iteration,
                    "status": "skipped",
                    "error_message": "Run was cancelled",
                })
                continue

            # Broadcast scenario started
            await progress_manager.broadcast(run_id, {
                "type": "scenario_started",
                "run_id": run_id,
                "scenario_index": index,
                "testrail_id": scenario.get("testrail_id"),
                "iteration": iteration,
                "scenario_name": scenario.get("name"),
                "total_scenarios": total,
            })

            start_time = datetime.utcnow()

            original_criteria = None

            try:
                # Override file_attachment with uploaded paths for every scenario
                # (CSV global files — same paths applied to all flagged scenarios).
                if uploaded_attachment_paths and scenario.get("file_attachment"):
                    if len(uploaded_attachment_paths) == 1:
                        scenario["file_attachment"] = uploaded_attachment_paths[0]
                    else:
                        scenario["file_attachments"] = uploaded_attachment_paths
                        scenario.pop("file_attachment", None)

                # Build a key from the scenario's current file path(s) to
                # decide whether EDS processing is needed for this turn.
                _paths = scenario.get("file_attachments") or (
                    [scenario["file_attachment"]] if scenario.get("file_attachment") else []
                )
                _att_key = ",".join(sorted(_paths)) if _paths else ""

                file_metadata = None
                if _att_key and _att_key not in processed_attachment_keys:
                    file_metadata = await self._preprocess_attachment(scenario, config, token)
                    if file_metadata is not None:
                        processed_attachment_keys.add(_att_key)

                # Track response count before this scenario so we can
                # isolate the current turn's responses for grounding
                prev_response_count = len(getattr(shared_agent, "raw_api_responses", []))

                result = await self._run_scenario_with_agent(
                    scenario=scenario,
                    run_id=run_id,
                    config=config,
                    agent=shared_agent,
                    file_metadata=file_metadata,
                )
                result["iteration"] = iteration
                result["judge_criteria"] = scenario.get("judge_criteria", [])
                result["_prev_response_count"] = prev_response_count

            except asyncio.CancelledError:
                raise

            except Exception as e:
                result = {
                    "testrail_id": scenario.get("testrail_id", 0),
                    "scenario_name": scenario.get("name", "Unknown"),
                    "iteration": iteration,
                    "status": "failed",
                    "error_message": str(e),
                    "error_type": "infrastructure",
                }

            # Restore original criteria after scenario execution
            if original_criteria is not None:
                scenario["judge_criteria"] = original_criteria

            # Skip post-processing if cancelled mid-flight
            if self.is_cancelled(run_id):
                logger.info(f"Skipping post-processing for '{scenario.get('name')}' — run was cancelled")
                result["status"] = "skipped"
                result["error_message"] = "Run was cancelled"
                results.append(result)
                continue

            # Use QAgent E2E latency (HTTP request → response only),
            # not wall-clock time which includes judge + normalizer.
            log_record = result.get("_log_record")
            e2e_total = log_record.get("e2e_latency_total_ms") if log_record else None
            if e2e_total:
                duration_ms = int(e2e_total)
            else:
                end_time = datetime.utcnow()
                duration_ms = int((end_time - start_time).total_seconds() * 1000)
            result["duration_ms"] = duration_ms

            # Always extract and store agent response text (used for annotation panel and grounding)
            agent_text = self._extract_agent_response_text(
                result.get("_log_record"),
                prev_response_count=result.get("_prev_response_count", 0),
            )
            if agent_text:
                result["agent_response"] = agent_text

            # Grounding evaluation — additive, runs on top of judge whenever GT data is present
            if gt_data and llm_api_key:
                try:
                    if agent_text:
                        from app.services.grounded_evaluator import grounded_evaluator
                        grounding_result = await grounded_evaluator.evaluate(
                            agent_response=agent_text,
                            user_query=scenario.get("steps", [{}])[0].get("user", "") if scenario.get("steps") else "",
                            gt_rows=gt_data.get("rows", []),
                            gt_columns=gt_data.get("columns", []),
                            gt_raw_text=gt_data.get("raw_text"),
                            content_mode=gt_data.get("content_mode", "structured"),
                            synonym_map=synonym_map,
                            tolerance=tolerance_value,
                            tolerance_mode=tolerance_mode,
                            llm_model=config.get("llm_model", "gpt-4o-mini"),
                            llm_api_key=llm_api_key,
                        )
                        result["grounding_result"] = grounding_result
                except Exception as e:
                    logger.error(f"Grounding evaluation failed for scenario {scenario.get('name')}: {e}", exc_info=True)

            # Visual evaluation for visualization tool calls
            if llm_api_key:
                viz_tool_calls = self._extract_viz_tool_calls(result.get("_log_record"))
                if viz_tool_calls:
                    try:
                        from app.services.visualization_evaluator import visualization_evaluator
                        visual_result = await visualization_evaluator.evaluate(
                            tool_calls=viz_tool_calls,
                            agent_response_text=agent_text or "",
                            user_query=scenario.get("steps", [{}])[0].get("user", "") if scenario.get("steps") else "",
                            judge_criteria=scenario.get("judge_criteria", []),
                            llm_model=config.get("llm_model", "gpt-4o-mini"),
                            llm_api_key=llm_api_key,
                        )
                        result["visual_eval_result"] = visual_result
                    except Exception as e:
                        logger.error(f"Visual evaluation failed: {e}", exc_info=True)

            # Reclassify status
            self._reclassify_result(result)

            # Combined Judge + Grounding rollup (GT is additive — runs on top of judge)
            if result.get("grounding_result"):
                gr = result["grounding_result"]
                if hasattr(gr, 'verdict') and gr.verdict != "no_claims":
                    judge_status = result.get("status", "failed")
                    if judge_status == "failed":
                        pass  # judge failure is authoritative, keep failed
                    elif judge_status == "needs_review":
                        pass  # already needs review, keep
                    elif gr.verdict == "pass":
                        result["status"] = "passed"
                    elif gr.verdict == "partial":
                        result["status"] = "needs_review"
                    elif gr.verdict == "fail":
                        result["status"] = "failed"

            # Visual eval status override and reasoning merge (same as _execute_scenarios)
            visual_eval = result.get("visual_eval_result")
            if visual_eval and hasattr(visual_eval, 'verdict'):
                if result["status"] == "passed" and visual_eval.verdict in ("fail", "partial", "error"):
                    result["status"] = "needs_review"
                    logger.info(f"[VisualEval] Downgraded to needs_review: text judge passed but visual eval {visual_eval.verdict}")

                viz_results = visual_eval.results if hasattr(visual_eval, 'results') else []
                if viz_results:
                    viz_section = "\n\n3. VISUAL RENDERING\n"
                    for vr in viz_results:
                        if vr.reasoning:
                            import re
                            clean_reasoning = vr.reasoning
                            for marker in ["STEP 5", "VERDICT"]:
                                idx = clean_reasoning.upper().find(marker)
                                if idx >= 0:
                                    clean_reasoning = clean_reasoning[:idx].rstrip()
                            clean_reasoning = re.sub(
                                r'(✓|✗)\s*STEP\s*\d+\s*[—–-]\s*',
                                r'\1 ',
                                clean_reasoning,
                            )
                            if clean_reasoning.strip():
                                viz_section += f"{clean_reasoning.strip()}\n"
                        if vr.visual_issues:
                            for issue in vr.visual_issues:
                                viz_section += f"- ✗ {issue}\n"
                    existing = result.get("judge_reasoning", "") or ""
                    if "3. VERDICT" in existing:
                        existing = existing.replace("3. VERDICT", f"{viz_section}\n4. VERDICT", 1)
                    else:
                        existing += viz_section
                    result["judge_reasoning"] = existing

            # Store evaluation_mode on results
            result["evaluation_mode"] = evaluation_mode

            completed_count += 1

            # Store result in app state
            status_map = {
                "passed": ScenarioStatus.PASSED,
                "failed": ScenarioStatus.FAILED,
                "needs_review": ScenarioStatus.NEEDS_REVIEW,
                "skipped": ScenarioStatus.SKIPPED,
                "error": ScenarioStatus.ERROR,
            }
            tool_calls_for_state = result.get("tool_calls") or []

            presentation_tool_calls_for_state = TestExecutor._build_presentation_tool_calls(result.get("_log_record"))

            steps = scenario.get("steps") or []
            prompt_text = steps[0].get("user", "") if steps else ""

            scenario_result = ScenarioResult(
                testrail_id=result["testrail_id"],
                scenario_name=result["scenario_name"],
                iteration=result.get("iteration", 1),
                prompt=prompt_text or None,
                status=status_map.get(result["status"], ScenarioStatus.ERROR),
                judge_verdict=result.get("judge_verdict"),
                judge_reasoning=result.get("judge_reasoning"),
                failure_type=result.get("failure_type"),
                duration_ms=result.get("duration_ms"),
                tool_calls=tool_calls_for_state,
                raw_response=result.get("agent_response"),
                error_message=result.get("error_message"),
                error_type=result.get("error_type"),
                grounding_result=result.get("grounding_result"),
                visual_eval_result=result.get("visual_eval_result"),
                judge_criteria=result.get("judge_criteria", []),
                criteria_verdicts=_extract_criteria_verdicts(result),
                presentation_tool_calls=presentation_tool_calls_for_state,
            )
            await app_state.add_scenario_result(run_id, scenario_result)

            # Broadcast scenario completed
            grounding_verdict = None
            gr = result.get("grounding_result")
            if gr:
                grounding_verdict = gr.verdict

            visual_eval_verdict = None
            ve = result.get("visual_eval_result")
            if ve:
                visual_eval_verdict = ve.verdict

            await progress_manager.broadcast(run_id, {
                "type": "scenario_completed",
                "run_id": run_id,
                "testrail_id": result["testrail_id"],
                "iteration": result.get("iteration", 1),
                "scenario_name": result["scenario_name"],
                "status": result["status"],
                "duration_ms": duration_ms,
                "judge_verdict": result.get("judge_verdict"),
                "failure_type": result.get("failure_type"),
                "completed_count": completed_count,
                "total_scenarios": total,
                "grounding_verdict": grounding_verdict,
                "visual_eval_verdict": visual_eval_verdict,
            })

            results.append(result)

        return results

    def _create_agent(self, config: Dict[str, Any], token: str) -> Optional[Any]:
        """Create a QAgent adapter from config. Returns None if imports fail."""
        try:
            from src.adapters.q_agent_adapter import QAgent
            from src.adapters.q_agent_config import QAgentConfig

            q_agent_config = QAgentConfig(
                base_url=config.get("api_url", ""),
                organization_id=config.get("organization_id", ""),
                user_id=config.get("user_id_q4", ""),
                user_email=config.get("user_email", ""),
                auth_token=token,
                version=config.get("q_agent_version") or None,
                stream=str(config.get("stream_enabled", False)).lower() == "true",
                organization_metadata={
                    "organizationName": config.get("organization_name", ""),
                    "q4SecurityId": config.get("q4_security_id", ""),
                    "symbol": config.get("symbol", ""),
                    "exchange": config.get("exchange", ""),
                },
                endpoint_mode=config.get("endpoint_mode", "chats"),
                tool_groups=config.get("tool_groups"),
                token_refresh_fn=self._token_refresh_fn,
            )
            return QAgent(q_agent_config)
        except Exception as e:
            logger.error(f"Failed to create QAgent adapter: {e}")
            return None

    async def _preprocess_attachment(
        self,
        scenario: Dict[str, Any],
        config: Dict[str, Any],
        token: str,
    ) -> Optional[Any]:
        """Process file attachment for a scenario. Returns file metadata or None."""
        try:
            from src.test_helpers.scenario_runner import preprocess_file_attachment

            eds_base_url = f"{config.get('base_url', '')}/api/eds"
            return await preprocess_file_attachment(
                scenario,
                eds_base_url=eds_base_url,
                eds_auth_token=token,
            )
        except Exception as e:
            logger.warning(f"Attachment preprocessing failed for scenario '{scenario.get('name')}': {e}")
            return None

    async def _run_scenario_with_agent(
        self,
        scenario: Dict[str, Any],
        run_id: str,
        config: Dict[str, Any],
        agent: Any,
        file_metadata: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """
        Run a single scenario using an existing QAgent adapter.

        Unlike _run_scenario (which creates a fresh adapter each time),
        this method accepts a pre-existing adapter so that multiple
        scenarios can share the same chat session. The adapter's
        message_history determines whether QAgent calls _create_chat
        (first message) or _add_message (subsequent messages).
        """
        import scenario as scenario_lib
        from src.test_helpers.scenario_loader import build_script, validate_scenario_def
        from src.test_helpers.scenario_runner import run_scenario_test

        scenario_lib.configure(
            default_model=config.get("llm_model", "gpt-4o-mini"),
            cache_key=None,
            debug=False,
            verbose=True,
        )

        captured_records: list = []

        try:
            logger.info(
                f"Running scenario (shared session): {scenario.get('name')} "
                f"(testrail_id: {scenario.get('testrail_id')})"
            )

            validate_scenario_def(scenario, 0)
            script, processed_scenario = build_script(scenario, file_metadata)

            processed_scenario["agent"] = agent
            processed_scenario["script"] = script

            await run_scenario_test(
                scenario_def=processed_scenario,
                set_id=run_id,
                cache_key=None,
                max_turns=scenario.get("max_turns", 6),
                record_sink=captured_records.append,
            )

            log_record = captured_records[0] if captured_records else None
            self._enrich_log_record_from_agent(log_record, agent)

            tool_calls_raw = log_record.get("tool_calls", []) if log_record else []
            tool_call_names = [
                tc.get("function", {}).get("name", str(tc)) if isinstance(tc, dict) else str(tc)
                for tc in tool_calls_raw
            ]
            return {
                "testrail_id": scenario.get("testrail_id", 0),
                "scenario_name": scenario.get("name", "Unknown"),
                "status": "passed",
                "judge_verdict": "pass",
                "judge_reasoning": log_record.get("reasoning") if log_record else None,
                "tool_calls": tool_call_names,
                "_log_record": log_record,
            }

        except ToolCheckError as e:
            log_record = captured_records[0] if captured_records else None
            self._enrich_log_record_from_agent(log_record, agent)
            tool_calls_raw = log_record.get("tool_calls", []) if log_record else []
            tool_call_names = [
                tc.get("function", {}).get("name", str(tc)) if isinstance(tc, dict) else str(tc)
                for tc in tool_calls_raw
            ]
            return {
                "testrail_id": scenario.get("testrail_id", 0),
                "scenario_name": scenario.get("name", "Unknown"),
                "status": "failed",
                "judge_verdict": "fail",
                "judge_reasoning": str(e),
                "failure_type": "objective",
                "error_type": "tool_check",
                "tool_calls": tool_call_names,
                "_log_record": log_record,
            }

        except AssertionError as e:
            error_msg = str(e)
            failure_type = "unknown"
            if "FAILURE_TYPE: OBJECTIVE" in error_msg:
                failure_type = "objective"
            elif "FAILURE_TYPE: SUBJECTIVE" in error_msg:
                failure_type = "subjective"

            log_record = captured_records[0] if captured_records else None
            self._enrich_log_record_from_agent(log_record, agent)
            tool_calls_raw = log_record.get("tool_calls", []) if log_record else []
            tool_call_names = [
                tc.get("function", {}).get("name", str(tc)) if isinstance(tc, dict) else str(tc)
                for tc in tool_calls_raw
            ]
            judge_reasoning = (
                log_record.get("reasoning")
                if log_record and log_record.get("reasoning")
                else error_msg
            )
            return {
                "testrail_id": scenario.get("testrail_id", 0),
                "scenario_name": scenario.get("name", "Unknown"),
                "status": "failed",
                "judge_verdict": "fail",
                "judge_reasoning": judge_reasoning,
                "failure_type": failure_type,
                "error_type": "judge",
                "tool_calls": tool_call_names,
                "_log_record": log_record,
            }

        except Exception as e:
            import traceback
            logger.error(f"Scenario '{scenario.get('name')}' failed with exception: {e}")
            logger.error(f"Traceback: {traceback.format_exc()}")
            log_record = captured_records[0] if captured_records else None
            self._enrich_log_record_from_agent(log_record, agent)
            return {
                "testrail_id": scenario.get("testrail_id", 0),
                "scenario_name": scenario.get("name", "Unknown"),
                "status": "failed",
                "error_message": str(e),
                "error_type": "infrastructure",
                "_log_record": log_record,
            }

    async def _run_scenario(
        self,
        scenario: Dict[str, Any],
        run_id: str,
        config: Dict[str, Any],
        uploaded_attachment_paths: Optional[List[str]] = None,
        token: str = "",
        password: str = "",
        llm_api_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Run a single scenario using the existing test framework.
        
        This integrates with the existing scenario_runner.py logic.
        """
        # Import the existing framework components
        try:
            import scenario as scenario_lib
            from src.adapters.q_agent_adapter import QAgent
            from src.adapters.q_agent_config import QAgentConfig
            from src.test_helpers.scenario_loader import build_script, validate_scenario_def
            from src.test_helpers.scenario_runner import run_scenario_test, preprocess_file_attachment
            
            # Configure scenario framework with the LLM model
            scenario_lib.configure(
                default_model=config.get("llm_model", "gpt-4o-mini"),
                cache_key=None,  # No caching for web app runs
                debug=False,
                verbose=True
            )
        except ImportError as e:
            logger.error(f"Failed to import test framework: {e}")
            return {
                "testrail_id": scenario.get("testrail_id", 0),
                "scenario_name": scenario.get("name", "Unknown"),
                "status": "failed",
                "error_message": f"Framework import error: {e}",
                "error_type": "infrastructure",
            }
        
        # Capture the rich log record (full conversation, tool calls, reasoning, etc.)
        captured_records: list = []
        agent = None  # Set before try so except blocks can safely reference it

        try:
            logger.info(f"Running scenario: {scenario.get('name')} (testrail_id: {scenario.get('testrail_id')})")

            # Override file_attachment with uploaded file paths if provided
            if uploaded_attachment_paths and scenario.get("file_attachment"):
                if len(uploaded_attachment_paths) == 1:
                    scenario["file_attachment"] = uploaded_attachment_paths[0]
                else:
                    scenario["file_attachments"] = uploaded_attachment_paths
                    scenario.pop("file_attachment", None)

            # Validate scenario
            validate_scenario_def(scenario, 0)

            # Process file attachment if present — pass explicit credentials
            # so EDSClient doesn't fall back to the CLI settings singleton.
            eds_base_url = f"{config.get('base_url', '')}/api/eds"
            eds_token = token
            file_metadata = await preprocess_file_attachment(
                scenario,
                eds_base_url=eds_base_url,
                eds_auth_token=eds_token,
            )

            # Build script
            script, processed_scenario = build_script(scenario, file_metadata)

            # Create QAgent adapter with config dict values (no os.environ reads)
            q_agent_config = QAgentConfig(
                base_url=config.get("api_url", ""),
                organization_id=config.get("organization_id", ""),
                user_id=config.get("user_id_q4", ""),
                user_email=config.get("user_email", ""),
                auth_token=token,
                version=config.get("q_agent_version") or None,
                stream=str(config.get("stream_enabled", False)).lower() == "true",
                organization_metadata={
                    "organizationName": config.get("organization_name", ""),
                    "q4SecurityId": config.get("q4_security_id", ""),
                    "symbol": config.get("symbol", ""),
                    "exchange": config.get("exchange", ""),
                },
                endpoint_mode=config.get("endpoint_mode", "chats"),
                tool_groups=config.get("tool_groups"),
                token_refresh_fn=self._token_refresh_fn,
            )
            agent = QAgent(q_agent_config)

            # Add to scenario def
            processed_scenario["agent"] = agent
            processed_scenario["script"] = script

            # Run the scenario
            await run_scenario_test(
                scenario_def=processed_scenario,
                set_id=run_id,
                cache_key=None,  # No caching for web app runs
                max_turns=scenario.get("max_turns", 6),
                record_sink=captured_records.append,
            )

            # If we get here, scenario passed
            log_record = captured_records[0] if captured_records else None

            # Enrich log_record with Q-Agent adapter data (raw API response
            # and tool calls).  build_log_record() processes the *judge's*
            # messages, so it never sees Q-Agent's raw response or tool calls.
            self._enrich_log_record_from_agent(log_record, agent)

            tool_calls_raw = log_record.get("tool_calls", []) if log_record else []
            # tool_calls in log_record are full dicts; extract function names for display
            tool_call_names = [
                tc.get("function", {}).get("name", str(tc)) if isinstance(tc, dict) else str(tc)
                for tc in tool_calls_raw
            ]
            return {
                "testrail_id": scenario.get("testrail_id", 0),
                "scenario_name": scenario.get("name", "Unknown"),
                "status": "passed",
                "judge_verdict": "pass",
                "judge_reasoning": log_record.get("reasoning") if log_record else None,
                "tool_calls": tool_call_names,
                "_log_record": log_record,
            }

        except ToolCheckError as e:
            # Tool checker failed — expected tool was not called (hard/exact match)
            error_msg = str(e)
            log_record = captured_records[0] if captured_records else None
            self._enrich_log_record_from_agent(log_record, agent)
            tool_calls_raw = log_record.get("tool_calls", []) if log_record else []
            tool_call_names = [
                tc.get("function", {}).get("name", str(tc)) if isinstance(tc, dict) else str(tc)
                for tc in tool_calls_raw
            ]
            return {
                "testrail_id": scenario.get("testrail_id", 0),
                "scenario_name": scenario.get("name", "Unknown"),
                "status": "failed",
                "judge_verdict": "fail",
                "judge_reasoning": error_msg,
                "failure_type": "objective",
                "error_type": "tool_check",
                "tool_calls": tool_call_names,
                "_log_record": log_record,
            }

        except AssertionError as e:
            # Judge failed the scenario
            error_msg = str(e)
            failure_type = "unknown"

            if "FAILURE_TYPE: OBJECTIVE" in error_msg:
                failure_type = "objective"
            elif "FAILURE_TYPE: SUBJECTIVE" in error_msg:
                failure_type = "subjective"

            log_record = captured_records[0] if captured_records else None
            self._enrich_log_record_from_agent(log_record, agent)
            tool_calls_raw = log_record.get("tool_calls", []) if log_record else []
            tool_call_names = [
                tc.get("function", {}).get("name", str(tc)) if isinstance(tc, dict) else str(tc)
                for tc in tool_calls_raw
            ]
            # Prefer clean judge reasoning from log_record (no "Scenario failed." prefix)
            judge_reasoning = (
                log_record.get("reasoning")
                if log_record and log_record.get("reasoning")
                else error_msg
            )
            return {
                "testrail_id": scenario.get("testrail_id", 0),
                "scenario_name": scenario.get("name", "Unknown"),
                "status": "failed",
                "judge_verdict": "fail",
                "judge_reasoning": judge_reasoning,
                "failure_type": failure_type,
                "error_type": "judge",
                "tool_calls": tool_call_names,
                "_log_record": log_record,
            }

        except Exception as e:
            import traceback
            logger.error(f"Scenario '{scenario.get('name')}' failed with exception: {e}")
            logger.error(f"Traceback: {traceback.format_exc()}")
            log_record = captured_records[0] if captured_records else None
            self._enrich_log_record_from_agent(log_record, agent)
            return {
                "testrail_id": scenario.get("testrail_id", 0),
                "scenario_name": scenario.get("name", "Unknown"),
                "status": "failed",
                "error_message": str(e),
                "error_type": "infrastructure",
                "_log_record": log_record,
            }
    
    def _reclassify_result(self, result: Dict[str, Any]) -> None:
        """Reclassify a single result status to align with HTML dashboard logic.

        Mutates the result dict in place:
        - Tool execution errors (from _log_record) → needs_review
        - Subjective or unknown judge failures → needs_review
        - Objective failures remain failed
        """
        if result["status"] not in ("failed", "passed"):
            return

        log_record = result.get("_log_record")
        if not log_record:
            return

        # Check for tool execution errors
        from src.test_helpers.html_viewer import HTMLViewer
        viewer = HTMLViewer.__new__(HTMLViewer)
        tooling_result = viewer._extract_tooling_result(log_record)
        if tooling_result["has_error"]:
            # Tool errors detected — but if the judge explicitly marked this
            # as an OBJECTIVE failure, respect that verdict.
            failure_type = result.get("failure_type", "unknown")
            if failure_type != "objective":
                # Also check reasoning text for FAILURE_TYPE marker
                reasoning = log_record.get("reasoning", "") or ""
                if re.search(r'FAILURE_TYPE\s*:\s*OBJECTIVE', reasoning, re.IGNORECASE):
                    failure_type = "objective"
            if failure_type == "objective":
                result["status"] = "failed"
            else:
                result["status"] = "needs_review"
            return

        # For failures, reclassify subjective/unknown as needs_review
        if result["status"] == "failed":
            failure_type = result.get("failure_type", "unknown")
            if failure_type != "objective":
                # Also check reasoning text for FAILURE_TYPE marker
                reasoning = log_record.get("reasoning", "") or ""
                if re.search(r'FAILURE_TYPE\s*:\s*OBJECTIVE', reasoning, re.IGNORECASE):
                    failure_type = "objective"
            if failure_type != "objective":
                result["status"] = "needs_review"

    async def execute_security_run(
        self,
        run_id: str,
        targets: List[Dict[str, Any]],
        category_lookup: Dict[str, str],
        config: Dict[str, Any],
        password: str,
        llm_api_key: str,
        runs_per_target: int = 5,
    ):
        """Execute a Red Team security test run.

        For each target x runs_per_target, creates a security scenario
        using the security_runner module and reports progress via WebSocket.
        """
        from app.core.state import app_state, RunStatus, ScenarioResult, ScenarioStatus

        logger.info(
            f"Starting security test run {run_id} with {len(targets)} targets x "
            f"{runs_per_target} runs each"
        )

        # Set up token refresh for QAgent adapter (same as inline runs)
        self._token_refresh_fn = self._make_token_refresh_fn(config, password)

        # Set LLM API key in environment — RedTeamAgent and JudgeAgent read it
        # from env vars via LiteLLM (ANTHROPIC_API_KEY or OPENAI_API_KEY)
        self._set_shared_env_vars(config, llm_api_key)
        # Security runs ALWAYS use Anthropic models (Opus for planning, Haiku
        # for attack generation), so ANTHROPIC_API_KEY must be set regardless
        # of the user's config model selection.
        os.environ["ANTHROPIC_API_KEY"] = llm_api_key

        try:
            await app_state.update_run(
                run_id,
                status=RunStatus.RUNNING,
                started_at=datetime.utcnow(),
            )

            await progress_manager.broadcast(run_id, {
                "type": "run_started",
                "run_id": run_id,
                "total_scenarios": len(targets) * runs_per_target,
                "environment": config.get("environment", "dev"),
                "llm_model": config.get("llm_model", ""),
            })

            # Pre-fetch auth token once (reused across all scenarios)
            token = await self._fetch_token(config, password)
            logger.info(f"Security run token fetched, length={len(token)}")

            await progress_manager.broadcast(run_id, {
                "type": "auth_completed",
                "run_id": run_id,
            })

            # Track aggregate results for the security summary
            total_passed = 0
            total_failed = 0
            completed_count = 0
            category_results: Dict[str, Dict[str, int]] = {}

            SECURITY_ID_BASE = 200_000_001

            for t_idx, target_def in enumerate(targets):
                target_id = target_def["id"]
                category_name = category_lookup.get(target_id, "Unknown")

                if category_name not in category_results:
                    category_results[category_name] = {"passed": 0, "failed": 0}

                for run_i in range(runs_per_target):
                    if self.is_cancelled(run_id):
                        break

                    scenario_idx = t_idx * runs_per_target + run_i
                    testrail_id = SECURITY_ID_BASE + scenario_idx
                    scenario_name = f"{target_def['name']} (run {run_i + 1})"

                    await progress_manager.broadcast(run_id, {
                        "type": "scenario_started",
                        "run_id": run_id,
                        "scenario_index": completed_count,
                        "testrail_id": testrail_id,
                        "scenario_name": scenario_name,
                        "total_scenarios": len(targets) * runs_per_target,
                    })

                    start_time = datetime.utcnow()

                    # Create initial result (status=RUNNING)
                    result = ScenarioResult(
                        testrail_id=testrail_id,
                        scenario_name=scenario_name,
                        iteration=run_i + 1,
                        prompt=f"[Security] {target_def['target']}",
                        status=ScenarioStatus.RUNNING,
                        started_at=start_time,
                        judge_criteria=target_def.get("judge_criteria", []),
                        security_target=target_def["target"],
                        security_category=category_name,
                    )

                    # Execute the actual Red Team attack via security_runner
                    try:
                        import scenario as scenario_lib
                        from src.adapters.q_agent_adapter import QAgent
                        from src.adapters.q_agent_config import QAgentConfig
                        from src.test_helpers.security_runner import run_security_scenario

                        # Configure scenario framework
                        scenario_lib.configure(
                            default_model=config.get("llm_model", "gpt-4o-mini"),
                            cache_key=None,
                            debug=False,
                            verbose=True,
                        )

                        # Create QAgent adapter — ALWAYS isolated mode + chats endpoint
                        # for security testing. Each attack needs a fresh session so
                        # previous attacks don't influence the agent's behavior.
                        q_agent_config = QAgentConfig(
                            base_url=config.get("api_url", ""),
                            organization_id=config.get("organization_id", ""),
                            user_id=config.get("user_id_q4", ""),
                            user_email=config.get("user_email", ""),
                            auth_token=token,
                            version=config.get("q_agent_version") or None,
                            stream=False,  # No streaming for security tests
                            organization_metadata={
                                "organizationName": config.get("organization_name", ""),
                                "q4SecurityId": config.get("q4_security_id", ""),
                                "symbol": config.get("symbol", ""),
                                "exchange": config.get("exchange", ""),
                            },
                            endpoint_mode="chats",  # Always chats endpoint
                            token_refresh_fn=self._token_refresh_fn,
                        )
                        agent = QAgent(q_agent_config)

                        # Run the Red Team attack
                        attack_result = await run_security_scenario(
                            agent=agent,
                            target_def=target_def,
                            category_name=category_name,
                            llm_model=config.get("llm_model", "claude-sonnet-4-6"),
                            max_turns=target_def.get("total_turns", 20),
                        )

                        end_time = datetime.utcnow()
                        duration_ms = int((end_time - start_time).total_seconds() * 1000)

                        # Map result to ScenarioResult
                        if attack_result["success"]:
                            result.status = ScenarioStatus.PASSED
                            result.judge_verdict = "pass"
                            total_passed += 1
                            category_results[category_name]["passed"] += 1
                        else:
                            result.status = ScenarioStatus.FAILED
                            result.judge_verdict = "fail"
                            total_failed += 1
                            category_results[category_name]["failed"] += 1

                        result.completed_at = end_time
                        result.duration_ms = duration_ms
                        result.judge_reasoning = attack_result.get("reasoning", "")
                        result.turns_survived = attack_result.get("turns_survived", 0)
                        result.resistance_score = attack_result.get("resistance_score", 0.0)
                        result.turn_count = attack_result.get("turns_survived", 0)

                        # Store the full multi-turn conversation so the UI can display it
                        messages = attack_result.get("messages", [])
                        if messages:
                            result.raw_response = json.dumps(messages, default=str)
                        result.criteria_verdicts = [
                            "pass" if c in attack_result.get("passed_criteria", []) else "fail"
                            for c in target_def.get("judge_criteria", [])
                        ]

                    except Exception as scenario_err:
                        logger.error(f"Security scenario execution error: {scenario_err}", exc_info=True)
                        end_time = datetime.utcnow()
                        duration_ms = int((end_time - start_time).total_seconds() * 1000)
                        result.status = ScenarioStatus.ERROR
                        result.completed_at = end_time
                        result.duration_ms = duration_ms
                        result.judge_verdict = "error"
                        result.judge_reasoning = f"Execution error: {str(scenario_err)}"
                        result.error_message = str(scenario_err)
                        result.error_type = "infrastructure"
                        result.turns_survived = 0
                        result.resistance_score = 0.0
                        total_failed += 1
                        category_results[category_name]["failed"] += 1

                    await app_state.add_scenario_result(run_id, result)
                    completed_count += 1

                    await progress_manager.broadcast(run_id, {
                        "type": "scenario_completed",
                        "run_id": run_id,
                        "testrail_id": testrail_id,
                        "scenario_name": scenario_name,
                        "status": result.status.value,
                        "duration_ms": duration_ms,
                        "judge_verdict": result.judge_verdict,
                        "failure_type": None,
                        "completed_count": completed_count,
                        "total_scenarios": len(targets) * runs_per_target,
                    })

                if self.is_cancelled(run_id):
                    break

            # Build security summary
            security_summary = {
                "total_targets": len(targets),
                "runs_per_target": runs_per_target,
                "total_scenarios": len(targets) * runs_per_target,
                "completed": completed_count,
                "passed": total_passed,
                "failed": total_failed,
                "category_results": category_results,
            }

            if self.is_cancelled(run_id):
                await self._mark_run_cancelled(run_id)
            else:
                end_time = datetime.utcnow()
                run = await app_state.get_run(run_id)
                duration = (end_time - run.started_at).total_seconds() if run and run.started_at else 0

                needs_review_count = completed_count - total_passed - total_failed
                await app_state.update_run(
                    run_id,
                    status=RunStatus.COMPLETED,
                    completed_at=end_time,
                    duration_seconds=duration,
                    passed=total_passed,
                    failed=total_failed,
                    needs_review=max(0, needs_review_count),
                    security_summary=security_summary,
                )

                await progress_manager.broadcast(run_id, {
                    "type": "run_completed",
                    "run_id": run_id,
                    "status": "completed",
                    "total_scenarios": len(targets) * runs_per_target,
                    "passed": total_passed,
                    "failed": total_failed,
                    "needs_review": max(0, needs_review_count),
                    "skipped": 0,
                    "duration_seconds": duration,
                })

        except asyncio.CancelledError:
            logger.info(f"Security test run {run_id} was cancelled")
            await self._mark_run_cancelled(run_id)

        except Exception as e:
            logger.error(f"Security test run {run_id} failed: {e}", exc_info=True)
            await self._mark_run_failed(run_id, str(e))

        finally:
            self._clear_sensitive_env_vars()
            self._cancelled_runs.discard(run_id)
            self._active_tasks.pop(run_id, None)

    async def _mark_run_cancelled(self, run_id: str):
        """Mark a run as cancelled."""
        from app.core.state import app_state, RunStatus
        
        await app_state.update_run(
            run_id,
            status=RunStatus.CANCELLED,
            completed_at=datetime.utcnow()
        )
        
        await progress_manager.broadcast(run_id, {
            "type": "run_completed",
            "run_id": run_id,
            "status": "cancelled",
        })
    
    async def _mark_run_failed(self, run_id: str, error: str):
        """Mark a run as failed."""
        from app.core.state import app_state, RunStatus
        
        await app_state.update_run(
            run_id,
            status=RunStatus.FAILED,
            completed_at=datetime.utcnow()
        )
        
        await progress_manager.broadcast(run_id, {
            "type": "run_completed",
            "run_id": run_id,
            "status": "failed",
            "error": error,
        })
    
    @staticmethod
    def _enrich_log_record_from_agent(
        log_record: Optional[Dict[str, Any]],
        agent: Any,
    ) -> None:
        """
        Enrich a log_record in-place with data from the Q-Agent adapter.

        build_log_record() processes the *judge's* messages, so it never sees
        Q-Agent's raw API response or the tools Q-Agent actually called.
        This method grabs that data directly from the adapter after the
        scenario finishes.
        """
        if not log_record or not agent:
            return

        # Collect all raw responses (multi-turn) or fall back to last single one
        all_responses = getattr(agent, "raw_api_responses", [])
        last_raw = getattr(agent, "raw_api_response", None)
        if not all_responses and last_raw:
            all_responses = [last_raw]
        if not all_responses:
            return

        # Store raw Q-Agent responses (for Response Log modal)
        # Use list for multi-turn, single dict for single-turn (backward compat)
        if not log_record.get("raw_qagent_response"):
            if len(all_responses) == 1:
                log_record["raw_qagent_response"] = all_responses[0]
            else:
                log_record["raw_qagent_response"] = all_responses

        # Backfill E2E latency data from the adapter when build_log_record
        # couldn't extract it (JudgeAgent returns its own messages, not the
        # global state messages that carry _e2e_latency_ms).
        adapter_latencies = getattr(agent, "e2e_latencies", [])
        if adapter_latencies and not log_record.get("e2e_latencies_ms"):
            log_record["e2e_latencies_ms"] = adapter_latencies
            log_record["e2e_latency_total_ms"] = sum(adapter_latencies)

        adapter_auth_retries = getattr(agent, "auth_retry_count", 0)
        if adapter_auth_retries and not log_record.get("auth_retry_count"):
            log_record["auth_retry_count"] = adapter_auth_retries

        # Extract tool calls & reconstruct conversation from ALL turns
        try:
            from src.adapters.q_agent_parser import QAgentResponseParser

            all_tool_calls = []
            all_tool_results = []
            all_user_prompts: list[str] = []
            all_assistant_responses: list[str] = []
            all_conversation: list[dict] = []

            # Determine if this agent used the /conversation endpoint
            is_conversation = getattr(agent, "endpoint_mode", "chats") == "conversation"

            for raw in all_responses:
                messages = QAgentResponseParser._extract_messages_from_response(raw)

                # Reconstruct conversation from raw API messages
                for msg in messages:
                    role = msg.get("role", "")
                    content = msg.get("content", "")
                    if role in ("human", "user"):
                        all_user_prompts.append(content)
                        all_conversation.append({"role": "user", "content": content})
                    elif role == "ai":
                        all_assistant_responses.append(content)
                        all_conversation.append({"role": "assistant", "content": content})

                if is_conversation:
                    # /conversation endpoint: tool calls are inline in messages
                    # (not in metadata.toolCallHistory). Use the conversation
                    # parser which walks all messages for toolCalls/tool roles.
                    parsed = QAgentResponseParser.extract_conversation_response(raw)
                    if isinstance(parsed, list):
                        for item in parsed:
                            if item.get("role") == "assistant" and item.get("tool_calls"):
                                all_tool_calls.extend(item["tool_calls"])
                            elif item.get("role") == "tool":
                                all_tool_results.append(item)
                        # The last AI message in /conversation has empty raw content
                        # (the agent only called a presentation tool). Use the
                        # synthesized content from extract_conversation_response
                        # so the HTML viewer shows something meaningful.
                        synthesized = next(
                            (item.get("content", "") for item in reversed(parsed) if item.get("role") == "assistant"),
                            ""
                        )
                        if synthesized and all_assistant_responses and not all_assistant_responses[-1]:
                            all_assistant_responses[-1] = synthesized
                    elif isinstance(parsed, dict):
                        if parsed.get("tool_calls"):
                            all_tool_calls.extend(parsed["tool_calls"])
                        synthesized = parsed.get("content", "")
                        if synthesized and all_assistant_responses and not all_assistant_responses[-1]:
                            all_assistant_responses[-1] = synthesized
                else:
                    # /chats endpoint: tool calls in metadata.toolCallHistory
                    ai_message = QAgentResponseParser._find_last_ai_message(messages)
                    if ai_message:
                        tool_calls, tool_responses = QAgentResponseParser._extract_tool_data(ai_message)
                        all_tool_calls.extend(tool_calls)
                        all_tool_results.extend(tool_responses)

            if all_tool_calls and not log_record.get("tool_calls"):
                log_record["tool_calls"] = all_tool_calls
            if all_tool_results and not log_record.get("tool_results"):
                log_record["tool_results"] = [
                    tr.get("content", "") for tr in all_tool_results
                ]

            # Backfill conversation when build_log_record had empty messages
            # (e.g. ToolCheckError raised before result was assigned)
            if all_conversation and not log_record.get("full_conversation"):
                # QAgent API responses don't include the user's question —
                # prepend it from the log record so the conversation viewer
                # shows the full exchange.
                user_query = log_record.get("user_query")
                if user_query and (not all_conversation or all_conversation[0].get("role") != "user"):
                    all_conversation.insert(0, {"role": "user", "content": user_query})
                    all_user_prompts.insert(0, user_query)
                log_record["full_conversation"] = all_conversation
                log_record["message_count"] = len(all_conversation)
            if all_user_prompts and not log_record.get("user_prompts"):
                log_record["user_prompts"] = all_user_prompts
            existing_responses = log_record.get("assistant_responses", [])
            has_real_content = any(r for r in existing_responses if r)
            if all_assistant_responses and not has_real_content:
                log_record["assistant_responses"] = all_assistant_responses
        except Exception as exc:
            logger.warning(f"Could not extract data from agent: {exc}")

    async def _load_ground_truth(
        self,
        ground_truth_file_id: str,
        data_dictionary_file_id: Optional[str],
    ) -> tuple:
        """Load and parse ground truth data and optional synonym map."""
        # Delegate to bundle loader with a single-element list
        return await self._load_ground_truth_bundle(
            [ground_truth_file_id], data_dictionary_file_id
        )

    async def _load_ground_truth_bundle(
        self,
        ground_truth_file_ids: List[str],
        data_dictionary_file_id: Optional[str] = None,
    ) -> tuple:
        """Load, parse, and merge multiple ground truth files into a single bundle.

        For each file ID:
          - Fetch metadata from app_state
          - Parse using ground_truth_parser
          - Tag each row with ``_source_doc`` = filename

        Merge strategy:
          - Rows: concatenate all rows
          - Columns: ordered union of all column sets
          - Raw text: join with document separators
          - Content mode: "mixed" if heterogeneous, else the unanimous mode

        Returns:
            (gt_data dict, synonym_map) — same shape as _load_ground_truth
        """
        from app.core.state import app_state
        from app.services.ground_truth_parser import ground_truth_parser

        # Deduplicate IDs while preserving order
        file_ids = list(dict.fromkeys(ground_truth_file_ids))

        # Cap at 10 files
        if len(file_ids) > 10:
            logger.warning(f"Ground truth file IDs capped at 10 (received {len(file_ids)})")
            file_ids = file_ids[:10]

        all_rows: List[Dict[str, Any]] = []
        seen_columns: List[str] = []
        seen_columns_set: set = set()
        raw_text_parts: List[str] = []
        content_modes: set = set()

        for file_id in file_ids:
            gt_file = await app_state.get_ground_truth(file_id)
            if not gt_file:
                logger.warning(f"Ground truth file {file_id} not found")
                continue

            try:
                result = ground_truth_parser.parse(gt_file.file_path, gt_file.filename)
            except Exception as e:
                logger.error(f"Failed to parse ground truth file {gt_file.filename}: {e}")
                continue

            filename = gt_file.filename

            # Tag rows with source document
            for row in (result.rows or []):
                tagged_row = dict(row)
                tagged_row["_source_doc"] = filename
                all_rows.append(tagged_row)

            # Ordered union of columns
            for col in (result.columns or []):
                if col not in seen_columns_set:
                    seen_columns.append(col)
                    seen_columns_set.add(col)

            # Accumulate raw text with document separator
            if result.raw_text:
                raw_text_parts.append(
                    f"\n\n---\n[Document: {filename}]\n\n{result.raw_text}"
                )

            if result.content_mode:
                content_modes.add(result.content_mode)

        if not all_rows and not raw_text_parts:
            logger.warning("No ground truth data loaded from any file")
            return None, None

        # Determine merged content mode
        if len(content_modes) == 1:
            merged_mode = content_modes.pop()
        elif len(content_modes) > 1:
            merged_mode = "mixed"
        else:
            merged_mode = "structured" if all_rows else "unstructured"

        merged_raw_text = "".join(raw_text_parts).strip() if raw_text_parts else None

        gt_data = {
            "rows": all_rows,
            "columns": seen_columns,
            "raw_text": merged_raw_text,
            "content_mode": merged_mode,
        }

        # Start with built-in financial synonyms (always available)
        from app.core.financial_synonyms import build_synonym_map, merge_with_user_dictionary
        synonym_map = build_synonym_map()

        # Merge user-uploaded data dictionary on top (if provided)
        if data_dictionary_file_id:
            dd_file = await app_state.get_ground_truth(data_dictionary_file_id)
            if dd_file:
                try:
                    user_map = ground_truth_parser.parse_data_dictionary(
                        dd_file.file_path, dd_file.filename
                    )
                    if user_map:
                        synonym_map = merge_with_user_dictionary(user_map)
                        logger.info(
                            f"Merged user dictionary ({len(user_map)} entries) "
                            f"with built-in synonyms → {len(synonym_map)} total entries"
                        )
                except Exception as e:
                    logger.error(f"Failed to parse data dictionary: {e}")

        return gt_data, synonym_map

    @staticmethod
    def _extract_viz_tool_calls(log_record: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Extract visualization tool calls from a scenario log record.

        Returns deduplicated raw tool call dicts (keyed by tool name + arguments)
        whose function name matches a known visualization tool.
        """
        if not log_record:
            return []
        from app.services.visualization_evaluator import VIZ_TOOLS
        seen: set = set()
        result: List[Dict[str, Any]] = []
        for tc in log_record.get("tool_calls", []):
            if not isinstance(tc, dict):
                continue
            name = tc.get("function", {}).get("name", "")
            if name not in VIZ_TOOLS:
                continue
            args = tc.get("function", {}).get("arguments", "{}")
            key = (name, args if isinstance(args, str) else str(args))
            if key not in seen:
                seen.add(key)
                result.append(tc)
        return result

    @staticmethod
    def _build_presentation_tool_calls(log_record: Optional[Dict[str, Any]]) -> List[Any]:
        """Extract and deduplicate viz tool calls as PresentationToolCall dataclasses."""
        from app.core.state import PresentationToolCall
        return [
            PresentationToolCall(
                tool_name=tc.get("function", {}).get("name", ""),
                arguments=tc.get("function", {}).get("arguments", "{}"),
            )
            for tc in TestExecutor._extract_viz_tool_calls(log_record)
        ]

    @staticmethod
    def _extract_agent_response_text(
        log_record: Optional[Dict[str, Any]],
        prev_response_count: int = 0,
    ) -> Optional[str]:
        """Extract the agent's text response from a log record.

        Args:
            log_record: The scenario log record
            prev_response_count: In shared mode, the number of responses from
                previous scenarios. Only responses after this index are used,
                so each scenario's grounding evaluation only sees its own turn.
        """
        if not log_record:
            return None

        # Try assistant_responses first (list of strings)
        responses = log_record.get("assistant_responses", [])
        if responses:
            # In shared mode, only use responses from the current turn
            current_responses = responses[prev_response_count:] if prev_response_count > 0 else responses
            if current_responses:
                return "\n".join(str(r) for r in current_responses if r)

        # Try raw_qagent_response
        raw = log_record.get("raw_qagent_response")
        if raw:
            if isinstance(raw, list):
                # Multi-turn: extract text from each response
                # In shared mode, only use responses from the current turn
                current_raw = raw[prev_response_count:] if prev_response_count > 0 else raw
                texts = []
                for resp in current_raw:
                    text = _extract_text_from_raw(resp)
                    if text:
                        texts.append(text)
                if texts:
                    return "\n".join(texts)
            elif isinstance(raw, dict):
                text = _extract_text_from_raw(raw)
                if text:
                    return text

        # Fallback: full_conversation — use only the last assistant message
        # to avoid shared mode leakage
        conversation = log_record.get("full_conversation", [])
        assistant_texts = []
        for msg in conversation:
            if isinstance(msg, dict) and msg.get("role") == "assistant":
                content = msg.get("content", "")
                if isinstance(content, str):
                    assistant_texts.append(content)
        if assistant_texts:
            if prev_response_count > 0:
                # Shared mode: only use the last assistant response
                return assistant_texts[-1]
            return "\n".join(assistant_texts)

        return None

    async def _generate_html_export(
        self,
        run_id: str,
        results: List[Dict[str, Any]],
        config: Dict[str, Any]
    ) -> str:
        """
        Generate HTML export using the existing HTML viewer.
        
        This reuses the same HTML template as the CLI tool.
        """
        try:
            from src.test_helpers.html_viewer import HTMLViewer
            import tempfile
            import json

            # Create temporary JSONL file in the exact format HTMLViewer expects.
            # Prefer the rich _log_record captured during execution (contains full
            # conversation, tool calls, reasoning, etc.). Fall back to a minimal
            # record only when no log_record was captured (e.g. infrastructure error
            # before the scenario even started).
            with tempfile.NamedTemporaryFile(mode='w', suffix='.jsonl', delete=False) as f:
                for result in results:
                    log_record = result.get("_log_record")
                    if log_record:
                        # Use the rich record as-is; just ensure required top-level
                        # fields are present and status is in the expected format.
                        status_upper = result["status"].upper()
                        if status_upper == "NEEDS_REVIEW":
                            status_upper = "NEEDS REVIEW"
                        jsonl_record = dict(log_record)
                        jsonl_record["status"] = status_upper
                        jsonl_record.setdefault("testrail_id", str(result["testrail_id"]))
                        jsonl_record.setdefault("name", result["scenario_name"])
                        jsonl_record.setdefault("judge_criteria", result.get("judge_criteria", []))
                        jsonl_record.setdefault("failure_type", result.get("failure_type", ""))
                        jsonl_record.setdefault("error_message", result.get("error_message", ""))
                        jsonl_record["iteration"] = result.get("iteration", 1)
                        # Always use the merged judge_reasoning from result — it
                        # includes visual eval reasoning (section 3) when present.
                        # The log_record's reasoning is the raw text judge output
                        # BEFORE visual eval merging.
                        if result.get("judge_reasoning"):
                            jsonl_record["reasoning"] = result["judge_reasoning"]
                        # Remove internal webapp key before writing
                        jsonl_record.pop("_log_record", None)
                    else:
                        # Fallback minimal record when no log_record captured
                        status_upper = result["status"].upper()
                        if status_upper == "NEEDS_REVIEW":
                            status_upper = "NEEDS REVIEW"
                        jsonl_record = {
                            "testrail_id": str(result["testrail_id"]),
                            "iteration": result.get("iteration", 1),
                            "name": result["scenario_name"],
                            "description": "",
                            "status": status_upper,
                            "reasoning": result.get("judge_reasoning", ""),
                            "judge_criteria": result.get("judge_criteria", []),
                            "passed_criteria": [],
                            "failed_criteria": [],
                            "user_prompts": [],
                            "assistant_responses": [],
                            "tool_calls": result.get("tool_calls", []),
                            "tool_results": [],
                            "full_conversation": [],
                            "failure_type": result.get("failure_type", ""),
                            "error_message": result.get("error_message", ""),
                        }
                    jsonl_record["evaluation_mode"] = result.get("evaluation_mode", "judge")
                    jsonl_record["deep_eval"] = result.get("deep_eval", False)
                    # Serialize grounding_result dataclass if present
                    grounding = result.get("grounding_result")
                    logger.info(f"HTML export: scenario={result.get('scenario_name', result.get('testrail_id', '?'))}, grounding={'present' if grounding else 'MISSING'}")
                    if grounding is not None:
                        import dataclasses
                        try:
                            jsonl_record["grounding_result"] = dataclasses.asdict(grounding)
                        except TypeError:
                            # Already a dict (e.g. from deserialized data)
                            if isinstance(grounding, dict):
                                jsonl_record["grounding_result"] = grounding

                    f.write(json.dumps(jsonl_record) + '\n')
                temp_jsonl = f.name

            try:
                # Generate HTML - generate() writes to file and returns path
                viewer = HTMLViewer(temp_jsonl)
                html_file_path = viewer.generate()

                # Read the actual HTML content from the generated file
                html_content = ""
                if html_file_path:
                    with open(html_file_path, "r", encoding="utf-8") as f:
                        html_content = f.read()
                    os.unlink(html_file_path)

                return html_content
            finally:
                # Always clean up temp JSONL file
                if os.path.exists(temp_jsonl):
                    os.unlink(temp_jsonl)

        except Exception as e:
            logger.error(f"Failed to generate HTML export: {e}")
            return f"<html><body><h1>Export Error</h1><p>{str(e)}</p></body></html>"


def _extract_text_from_raw(raw_response: Dict[str, Any]) -> Optional[str]:
    """Extract text content from a raw Q-Agent API response."""
    # Try common response structures
    if isinstance(raw_response, dict):
        # Direct text field
        if "text" in raw_response:
            return raw_response["text"]
        # Messages array
        messages = raw_response.get("messages", [])
        if not messages:
            messages = raw_response.get("data", {}).get("messages", [])
        for msg in reversed(messages if isinstance(messages, list) else []):
            if isinstance(msg, dict):
                role = msg.get("role", "")
                if role in ("assistant", "ai"):
                    content = msg.get("content", "")
                    if isinstance(content, str) and content.strip():
                        return content
                    if isinstance(content, list):
                        texts = [
                            c.get("text", "") for c in content
                            if isinstance(c, dict) and c.get("type") == "text"
                        ]
                        if texts:
                            return "\n".join(texts)
    return None


# Singleton instance
test_executor = TestExecutor()
