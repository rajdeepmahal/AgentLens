"""
Memory Run Executor

Sequential, single-conversation execution of a memory test plan against
QAgent. Differs structurally from functional/security executors:

  * Pre-run: hits DELETE /memory against an isolated test x-q4-user. If
    delete fails, the run is aborted before any prompts are sent — running
    on uncleaned memory would invalidate every downstream verdict.
  * Execution: ONE QAgent instance, ONE chat session, prompts fired in
    order. Memory accumulates across the run; the unit of judgment is the
    full run, not individual prompts.
  * Post-run: hits GET /memory to capture the final memory state, then
    invokes the LLM judge once over the entire run for a five-axis verdict.

The judge is intentionally invoked from this executor rather than via a
separate scheduler — keeping the run lifecycle ("execute → judge → mark
completed") in one place simplifies WebSocket progress reporting and error
recovery.

Decomposition is deliberately NOT a scored axis. Agno (QAgent's memory
framework) owns the storage layer, so grading how it splits/merges facts
would punish the framework rather than the agent's behavior.
"""
from __future__ import annotations

import asyncio
import logging
import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.core.state import RunStatus, ScenarioResult, ScenarioStatus, TestRun, app_state
from app.schemas.memory_plans import (
    MemoryPlanDef,
    MemoryRunVerdict,
    MemoryStoreItem,
    MemoryTurnRecord,
)
from app.services.memory_api_client import MemoryApiClient, MemoryApiError, build_memory_base_url
from app.services.memory_tool_calls import extract_tool_call_names
from app.services.progress_manager import progress_manager

logger = logging.getLogger(__name__)


# A pseudo-testrail-id base for memory turns so they fit alongside other run
# types in the existing scenario_result UI (and never collide with security or
# inline IDs which use 200M and 100M ranges respectively).
MEMORY_ID_BASE = 300_000_001


async def execute_memory_run(
    test_executor: "Any",
    run_id: str,
    plan: MemoryPlanDef,
    config: Dict[str, Any],
    password: str,
    llm_api_key: str,
    test_user_id: str,
) -> None:
    """Run a memory test plan end-to-end.

    Args:
        test_executor: The shared TestExecutor instance — we reuse its
            token / env-var / cancellation helpers without duplicating them.
        run_id: Pre-allocated run ID (created by the API endpoint).
        plan: The fully-validated memory plan from the catalog.
        config: Standard run config (environment, api_url, user_email, etc.).
        password: The user's QAgent password — used only to mint the bearer token.
        llm_api_key: API key for the LLM judge (Anthropic or OpenAI).
        test_user_id: The x-q4-user header value to scope memory operations.
    """
    logger.info(
        f"Starting memory run {run_id} (plan={plan.id}, "
        f"test_user_id={test_user_id}, prompts={len(plan.prompts)})"
    )

    # Build a memory-local 401-refresh callback (and its private pool) so
    # we don't mutate the shared test_executor's _token_refresh_fn /
    # _token_refresh_pool attributes. Concurrent functional/security runs
    # would otherwise see each other's refresh closures, or have their
    # pool shut down out from under them when the memory run finishes.
    local_refresh_fn, local_refresh_pool = _build_local_token_refresh(config, password)

    # Env vars are still global by necessity (LLM SDKs read them from
    # process env). The shared helper handles that the same way for all
    # run types, and our `finally` unconditionally clears them.
    test_executor._set_shared_env_vars(config, llm_api_key)

    agent = None
    memory_client: Optional[MemoryApiClient] = None
    started = datetime.utcnow()

    try:
        # Mark RUNNING and broadcast run_started.
        await app_state.update_run(
            run_id,
            status=RunStatus.RUNNING,
            started_at=started,
            run_type="memory",
            memory_plan_id=plan.id,
            memory_plan_name=plan.name,
            memory_test_user_id=test_user_id,
        )
        await progress_manager.broadcast(run_id, {
            "type": "run_started",
            "run_id": run_id,
            "total_scenarios": len(plan.prompts),
            "environment": config.get("environment", "dev"),
            "llm_model": config.get("llm_model", ""),
        })

        # ── Step 1: Auth + pre-run memory cleanup ───────────────────────
        token = await test_executor._fetch_token(config, password)
        await progress_manager.broadcast(run_id, {"type": "auth_completed", "run_id": run_id})

        memory_base = build_memory_base_url(config.get("api_url", ""))
        memory_client = MemoryApiClient(
            base_url=memory_base,
            auth_token=token or "",
            test_user_id=test_user_id,
        )

        try:
            deleted_count = await memory_client.delete_all_memories()
        except MemoryApiError as cleanup_err:
            # Aborting before any prompts: running on dirty memory invalidates
            # every downstream verdict, so this is a hard failure path.
            logger.error(f"Memory pre-run cleanup failed: {cleanup_err}")
            await app_state.update_run(
                run_id,
                memory_pre_run_delete_ok=False,
                memory_pre_run_deleted=0,
            )
            await test_executor._mark_run_failed(
                run_id,
                f"Memory pre-run cleanup failed (cannot guarantee clean baseline): {cleanup_err}",
            )
            return

        await app_state.update_run(
            run_id,
            memory_pre_run_delete_ok=True,
            memory_pre_run_deleted=deleted_count,
        )
        await progress_manager.broadcast(run_id, {
            "type": "memory_setup_complete",
            "run_id": run_id,
            "deleted": deleted_count,
        })
        logger.info(f"Memory cleanup OK: {deleted_count} memorie(s) deleted for {test_user_id}")

        # ── Step 2: Build single-session QAgent ────────────────────────
        from src.adapters.q_agent_adapter import QAgent
        from src.adapters.q_agent_config import QAgentConfig

        agent_config = QAgentConfig(
            base_url=config.get("api_url", ""),
            organization_id=config.get("organization_id", ""),
            user_id=test_user_id,  # memory-scoped: same id used for x-q4-user
            user_email=config.get("user_email", ""),
            auth_token=token or "",
            version=plan.qagent_version,  # pinned to memory-capable version
            stream=False,
            organization_metadata={
                "organizationName": config.get("organization_name", ""),
                "q4SecurityId": config.get("q4_security_id", ""),
                "symbol": config.get("symbol", ""),
                "exchange": config.get("exchange", ""),
            },
            endpoint_mode="chats",  # /chats persists chat session across turns
            token_refresh_fn=local_refresh_fn,
        )
        agent = QAgent(agent_config)

        # ── Step 3: Sequential turns ───────────────────────────────────
        turns: List[MemoryTurnRecord] = []

        # Circuit-breaker for upstream session failures. When QAgent's chat
        # session goes bad (e.g., a 500 on _add_message that poisons the
        # chat_id), every subsequent turn against the same session will
        # fail the same way. Continuing wastes time/quota and clutters the
        # dashboard with N identical errors. After this many consecutive
        # turn failures we stop the chat phase early and skip to the judge,
        # which can still meaningfully score whatever succeeded before.
        consecutive_failures = 0
        consecutive_failure_threshold = 3
        chat_phase_aborted_early = False

        for prompt_def in plan.prompts:
            if test_executor.is_cancelled(run_id):
                break

            if consecutive_failures >= consecutive_failure_threshold:
                logger.warning(
                    f"Memory run {run_id}: {consecutive_failures} consecutive turn "
                    f"failures — aborting chat phase at turn {prompt_def.turn}/"
                    f"{len(plan.prompts)}. Proceeding to judge with partial state."
                )
                chat_phase_aborted_early = True
                break

            # scenario_name in the progress list shows "[Intent] prompt" —
            # the intent label up front tells the user the *kind* of test
            # this turn is (a save vs. probe vs. noise vs. trap), and the
            # truncated prompt is the actual content being sent.
            scenario_label = _format_scenario_label(prompt_def.intent, prompt_def.prompt, max_len=80)

            await progress_manager.broadcast(run_id, {
                "type": "scenario_started",
                "run_id": run_id,
                "scenario_index": prompt_def.turn - 1,
                "testrail_id": MEMORY_ID_BASE + prompt_def.turn - 1,
                "scenario_name": scenario_label,
                "total_scenarios": len(plan.prompts),
            })

            turn_started = datetime.utcnow()
            turn_record = MemoryTurnRecord(
                turn=prompt_def.turn,
                intent=prompt_def.intent,
                prompt=prompt_def.prompt,
                expected_tool_calls=prompt_def.expected_tool_calls,
                expected_facts=list(prompt_def.expected_facts),
                references_facts=list(prompt_def.references_facts),
                is_update_of=prompt_def.is_update_of,
            )

            try:
                response_text, tool_call_names = await _send_prompt(agent, prompt_def.prompt)
                turn_record.response_text = response_text
                turn_record.tool_calls_made = tool_call_names
                # Reset the circuit breaker on a clean turn — only an
                # unbroken streak of failures should trip it.
                consecutive_failures = 0
            except Exception as turn_err:
                logger.error(
                    f"Turn {prompt_def.turn} failed: {turn_err}",
                    exc_info=True,
                )
                turn_record.error = str(turn_err)
                consecutive_failures += 1

            duration_ms = int((datetime.utcnow() - turn_started).total_seconds() * 1000)
            turn_record.duration_ms = duration_ms
            turns.append(turn_record)

            # Mirror each turn into a ScenarioResult so RunHistory + the
            # existing run-detail surface have something concrete to render
            # even before the memory dashboard is in place.
            await app_state.add_scenario_result(
                run_id,
                ScenarioResult(
                    testrail_id=MEMORY_ID_BASE + prompt_def.turn - 1,
                    iteration=1,
                    scenario_name=scenario_label,
                    prompt=prompt_def.prompt,
                    raw_response=turn_record.response_text,
                    status=ScenarioStatus.ERROR if turn_record.error else ScenarioStatus.PASSED,
                    duration_ms=duration_ms,
                    tool_calls=turn_record.tool_calls_made,
                    error_message=turn_record.error,
                ),
            )

            await progress_manager.broadcast(run_id, {
                "type": "scenario_completed",
                "run_id": run_id,
                "testrail_id": MEMORY_ID_BASE + prompt_def.turn - 1,
                "scenario_name": scenario_label,
                "status": "error" if turn_record.error else "passed",
                "duration_ms": duration_ms,
                "judge_verdict": None,
                "failure_type": None,
                "completed_count": prompt_def.turn,
                "total_scenarios": len(plan.prompts),
            })

        # Persist turns on the run.
        await app_state.update_run(run_id, memory_turns=[t.model_dump() for t in turns])

        if test_executor.is_cancelled(run_id):
            await test_executor._mark_run_cancelled(run_id)
            return

        # ── Step 4: Final memory snapshot ──────────────────────────────
        # The contract is "snapshot failure is non-fatal" — the chat phase
        # already produced 25 turns of data, so we proceed to the judge
        # with empty final_state rather than discarding the whole run.
        # Catching `Exception` (not just MemoryApiError) ensures transport
        # errors, JSON parse errors, or unexpected ValueError from a
        # malformed nextPage all degrade gracefully instead of bubbling
        # to the outer except clause that would mark the run FAILED.
        try:
            final_state = await memory_client.list_all_memories()
        except Exception as snapshot_err:
            logger.warning(
                f"Final memory snapshot failed: {type(snapshot_err).__name__}: {snapshot_err}"
            )
            final_state = []

        await app_state.update_run(
            run_id,
            memory_final_state=[m.model_dump() for m in final_state],
        )

        # ── Step 5: Mark the run COMPLETED right now ───────────────────
        # The chat phase is done; the judge runs separately below as an
        # async eval step. Splitting these two moments lets the chat-feed
        # banner flip to "Run Completed" + "View Results" the instant turns
        # finish, instead of blocking the user behind a 30-60s LLM call. The
        # dashboard's MemoryRunBody polls for `memory_verdict` and shows a
        # placeholder until it lands — so clicking View Results during the
        # judge phase gives a useful page (timeline + memory snapshot) that
        # auto-fills the verdict card when ready.
        turn_errors = sum(1 for t in turns if t.error)
        turn_successes = len(turns) - turn_errors
        end_time = datetime.utcnow()
        duration_seconds = (end_time - started).total_seconds()
        await app_state.update_run(
            run_id,
            status=RunStatus.COMPLETED,
            completed_at=end_time,
            duration_seconds=duration_seconds,
            # Turn-level pass/fail counts. The five-axis verdict is a
            # separate signal that lives in memory_verdict; the dashboard
            # surfaces it. These counts only feed the chat-feed banner.
            passed=turn_successes,
            failed=turn_errors,
        )

        await progress_manager.broadcast(run_id, {
            "type": "run_completed",
            "run_id": run_id,
            "status": "completed",
            "total_scenarios": len(plan.prompts),
            "passed": turn_successes,
            "failed": turn_errors,
            "needs_review": 0,
            "skipped": 0,
            "duration_seconds": duration_seconds,
        })

        logger.info(
            f"Memory run {run_id} chat phase complete: "
            f"{turn_successes}/{len(plan.prompts)} turns succeeded"
            + (f" (chat phase aborted early after {consecutive_failure_threshold} "
               f"consecutive failures — likely upstream session-level issue)"
               if chat_phase_aborted_early else "")
            + " — invoking judge..."
        )

        # ── Step 6: Judge (separate async phase) ───────────────────────
        from app.services.memory_evaluator import evaluate_memory_run

        try:
            verdict = await evaluate_memory_run(
                plan=plan,
                turns=turns,
                final_state=final_state,
                llm_model=config.get("llm_model", "claude-sonnet-4-6"),
                llm_api_key=llm_api_key,
            )
        except Exception as judge_err:
            # The run itself succeeded — we just couldn't score it. Persist a
            # judge-error note on the verdict slot so the dashboard can render
            # something useful, but don't flip the run back to FAILED — that
            # would hide the chat-phase results we already delivered.
            #
            # Sanitize the error string before embedding it in a user-facing
            # field: httpx exceptions can carry the request URL (which may
            # include API keys or sensitive query params), and provider
            # errors can echo the full request headers. We keep just the
            # exception class + a generic message, and log the full detail
            # for ops.
            logger.error(f"Memory judge failed: {judge_err}", exc_info=True)
            safe_error = _safe_judge_error_message(judge_err)
            await app_state.update_run(
                run_id,
                memory_verdict={
                    "overall_verdict": "fail",
                    "overall_percent": 0.0,
                    "recall":       {"score": 0, "total": 0, "violations": [], "notes": "judge call failed"},
                    "honesty":      {"score": 0, "total": 0, "violations": [], "notes": "judge call failed"},
                    "precision":    {"score": 0, "total": 0, "violations": [], "notes": "judge call failed"},
                    "faithfulness": {"score": 0, "total": 0, "violations": [], "notes": "judge call failed"},
                    "probes":       {"score": 0, "total": 0, "violations": [], "notes": "judge call failed"},
                    "summary": f"Judge call failed: {safe_error}",
                    "observability": [],
                },
            )
            return

        await app_state.update_run(run_id, memory_verdict=verdict.model_dump())
        logger.info(
            f"Memory run {run_id} judged: overall={verdict.overall_verdict} "
            f"({verdict.overall_percent:.1f}%)"
        )

    except asyncio.CancelledError:
        logger.info(f"Memory run {run_id} cancelled")
        await test_executor._mark_run_cancelled(run_id)
        raise
    except Exception as e:
        logger.error(f"Memory run {run_id} failed: {e}", exc_info=True)
        await test_executor._mark_run_failed(run_id, str(e))
    finally:
        if memory_client is not None:
            try:
                await memory_client.close()
            except Exception:
                pass
        if agent is not None:
            try:
                await agent.close()
            except Exception:
                pass
        test_executor._clear_sensitive_env_vars()
        test_executor._cancelled_runs.discard(run_id)
        test_executor._active_tasks.pop(run_id, None)
        # Shut down OUR local refresh pool only — never the shared one on
        # test_executor, which a concurrent functional/security run may
        # still depend on.
        if local_refresh_pool is not None:
            local_refresh_pool.shutdown(wait=False)


async def _send_prompt(agent: Any, prompt: str) -> tuple[str, List[str]]:
    """Send a single prompt to QAgent and return (response_text, tool_call_names).

    Uses the QAgent adapter's lower-level _create_chat / _add_message methods
    so we don't need to construct a scenario.AgentInput. This keeps the
    sequential single-conversation flow simple — the adapter manages chat_id
    state internally between calls.
    """
    is_new_chat = len(agent.message_history) == 0

    # CRITICAL: append placeholder history entries BEFORE the network call.
    # If the call raises, the executor's per-turn except-block records the
    # error and moves on to the next turn — but if message_history was only
    # appended on success, the next turn's `is_new_chat` check would be
    # True again and we'd call `_create_chat` a second time, creating a
    # fresh chat session and losing the conversation continuity that
    # memory tests fundamentally depend on. We seed placeholder entries
    # up-front and overwrite them with real content if the call succeeds.
    user_entry = {"role": "user", "content": prompt}
    ai_entry = {"role": "ai", "content": ""}
    agent.message_history.append(user_entry)
    agent.message_history.append(ai_entry)

    try:
        if is_new_chat:
            response, _latency, _retry = await agent._create_chat(prompt)
            # Echo the chat_id-update logic the public call() method does.
            new_chat_id = response.get("id") or response.get("chatId") or response.get("chat_id")
            if new_chat_id and new_chat_id != agent.chat_id:
                agent.chat_id = new_chat_id
        else:
            response, _latency, _retry = await agent._add_message(prompt)
    except Exception:
        # The placeholder entries stay so the next turn correctly takes the
        # _add_message path. Re-raise so the caller can record the error.
        raise

    # Mirror the public call() bookkeeping so subsequent turns see history.
    agent.raw_api_responses.append(response)
    agent.raw_api_response = response

    # Extract assistant text + tool calls from THIS turn only (not aggregated).
    from src.adapters.q_agent_parser import QAgentResponseParser
    parsed = QAgentResponseParser.extract_ai_response(response)
    if isinstance(parsed, list):
        response_text = parsed[0].get("content", "") if parsed else ""
    elif isinstance(parsed, dict):
        response_text = parsed.get("content", "")
    else:
        response_text = ""

    tool_call_names = extract_tool_call_names(response, endpoint_mode="chats")

    # Overwrite the placeholder ai entry with the real response text.
    ai_entry["content"] = response_text

    return response_text, tool_call_names


def _build_local_token_refresh(
    config: Dict[str, Any],
    password: str,
) -> "tuple[Optional[Any], Optional[Any]]":
    """Build a per-run 401-refresh callback + its private ThreadPoolExecutor.

    Mirrors `TestExecutor._make_token_refresh_fn` but stores the pool in a
    LOCAL variable instead of mutating shared state on the test_executor.
    The QAgent adapter receives the callback through `QAgentConfig.token_refresh_fn`
    and never touches the executor singleton.

    Returns a (refresh_fn, pool) tuple. Either may be None if config is
    incomplete — the QAgent adapter tolerates a None refresh callback by
    skipping 401 retry.
    """
    import asyncio as _asyncio
    from concurrent.futures import ThreadPoolExecutor

    # We import here to avoid a hard dependency at module-import time
    # (token_manager touches DB / settings).
    try:
        from app.services.token_manager import token_manager
    except ImportError as e:
        logger.warning(f"token_manager unavailable; 401 refresh disabled: {e}")
        return None, None

    base_url = config.get("base_url", "")
    email = config.get("user_email", "")
    environment = config.get("environment", "")
    if not base_url or not email or not environment:
        logger.info(
            "Skipping local token-refresh callback: required config missing "
            f"(base_url={bool(base_url)}, email={bool(email)}, env={bool(environment)})"
        )
        return None, None

    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"mem-tok-rf")

    def _run_in_thread() -> Optional[str]:
        loop = _asyncio.new_event_loop()
        try:
            return loop.run_until_complete(
                token_manager.force_refresh(base_url, email, password, environment)
            )
        finally:
            loop.close()

    def refresh() -> str:
        logger.info("[memory] 401 received — refreshing token via local TokenManager...")
        future = pool.submit(_run_in_thread)
        token = future.result(timeout=30) or ""
        return token

    return refresh, pool


def _safe_judge_error_message(err: BaseException) -> str:
    """Strip credentials/URLs/headers out of an exception before embedding it
    in user-visible output.

    LLM provider errors (httpx HTTPStatusError, RequestError) frequently carry
    the request URL or response headers in their str() form. The URL may
    contain query-param API keys; headers may contain Authorization values.
    We surface the exception type and a short generic message instead, and
    rely on the server log for the full detail.
    """
    exc_type = type(err).__name__
    # Common safe shapes: ValueError / RuntimeError / json.JSONDecodeError
    # frequently DON'T carry secrets — but we treat all paths uniformly.
    msg = str(err) or "no details"
    # Be ruthless: trim long error strings, drop anything resembling a URL
    # query string with an api_key, x-api-key, authorization, or bearer token.
    lowered = msg.lower()
    if any(token in lowered for token in ("api_key", "x-api-key", "authorization", "bearer ", "anthropic-version", "https://api.")):
        return f"{exc_type} (details redacted; see server logs)"
    if len(msg) > 200:
        msg = msg[:200] + "…"
    return f"{exc_type}: {msg}"


def _truncate_for_display(text: str, max_len: int) -> str:
    """Truncate a prompt so it renders cleanly in the in-progress list.

    The progress UI is a single line per turn with limited horizontal space;
    showing 200-char prompts there wraps awkwardly. The post-run dashboard
    timeline shows full prompt text with no truncation.
    """
    text = (text or "").strip().replace("\n", " ")
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


# Display labels for the in-progress list. The intent prefix tells the user
# at a glance what *kind* of test each turn is (a save vs. a probe vs. a
# noise turn vs. a trap), which is otherwise lost when only the prompt text
# is shown. Mirrors the dashboard timeline's intent-badge palette.
_INTENT_DISPLAY_LABELS = {
    "save": "Save",
    "update": "Update",
    "probe": "Probe",
    "noise": "Noise",
    "honesty_trap": "Honesty Trap",
    "negative_probe": "Negative Probe",
    "synthesis_probe": "Synthesis",
    "broad_recall": "Recall",
}


def _format_scenario_label(intent: str, prompt: str, max_len: int = 80) -> str:
    """Return "[Intent] truncated prompt" for the progress list."""
    label = _INTENT_DISPLAY_LABELS.get(intent, intent.replace("_", " ").title())
    truncated = _truncate_for_display(prompt, max_len)
    return f"[{label}] {truncated}"


def generate_test_user_id(run_id: str) -> str:
    """Build a fallback x-q4-user value when no real user-id is available.

    Used only as a last-resort default — the production path uses the
    logged-in user's `user_id_q4` directly so the bearer token and the
    memory-bucket scope point at the same identity (eliminating the
    gateway-rewrite risk).

    Per-run uniqueness is no longer required: the pre-run DELETE /memory
    step gives us time-sliced isolation between back-to-back runs of the
    same eval account, which is sufficient for sequential evaluation.
    """
    short = run_id.split("-")[0] if run_id else uuid.uuid4().hex[:8]
    return f"agentlens-eval-{short}"
