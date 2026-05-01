"""
Tests for the memory_executor (orchestration layer).

Given:  a memory test plan + mocked QAgent + mocked MemoryApiClient + mocked judge
When:   execute_memory_run is invoked
Then:   the run flows through pre-cleanup → sequential prompts → post-snapshot →
        judge → COMPLETED, OR aborts cleanly when DELETE /memory fails.

The QAgent adapter and the LLM judge are heavyweight; we mock at module
boundaries rather than building real clients.
"""
from __future__ import annotations

import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from app.core.state import RunStatus, TestRun, app_state
from app.schemas.memory_plans import (
    MemoryAxisScore,
    MemoryPlanDef,
    MemoryPromptDef,
    MemoryRunVerdict,
    MemoryStoreItem,
)
from app.services.memory_api_client import MemoryApiError
from app.services.memory_executor import (
    MEMORY_ID_BASE,
    execute_memory_run,
    generate_test_user_id,
)


# ── Helpers / fixtures ──────────────────────────────────────


@pytest.fixture(autouse=True)
def _isolate_app_state():
    """Reset app_state between tests so runs don't leak between cases."""
    app_state._runs.clear()
    yield
    app_state._runs.clear()


def _three_prompt_plan() -> MemoryPlanDef:
    return MemoryPlanDef(
        id="t",
        name="Three-Prompt",
        description="",
        category="Test",
        qagent_version="sidecar-v1-memory",
        prompts=[
            MemoryPromptDef(turn=1, intent="save", prompt="I'm Sarah",
                            expected_facts=["User's name is Sarah"], expected_tool_calls=1),
            MemoryPromptDef(turn=2, intent="probe", prompt="What's my name?",
                            references_facts=["User's name is Sarah"], expected_tool_calls=0),
            MemoryPromptDef(turn=3, intent="noise", prompt="Joke please.",
                            expected_tool_calls=0),
        ],
    )


def _ok_verdict() -> MemoryRunVerdict:
    return MemoryRunVerdict(
        overall_verdict="pass",
        overall_percent=100.0,
        recall=MemoryAxisScore(score=1, total=1, violations=[], notes=""),
        honesty=MemoryAxisScore(score=3, total=3, violations=[], notes=""),
        precision=MemoryAxisScore(score=2, total=2, violations=[], notes=""),
        faithfulness=MemoryAxisScore(score=1, total=1, violations=[], notes=""),
        probes=MemoryAxisScore(score=1, total=1, violations=[], notes=""),
        summary="ok",
        observability=[],
    )


def _make_test_executor_stub() -> MagicMock:
    """A MagicMock shaped like a TestExecutor — only the methods the memory
    executor actually touches need to behave."""
    te = MagicMock()
    te._token_refresh_fn = None
    te._token_refresh_pool = None
    te._cancelled_runs = set()
    te._active_tasks = {}

    te._make_token_refresh_fn = MagicMock(return_value=lambda: "fake-token")
    te._set_shared_env_vars = MagicMock()
    te._fetch_token = AsyncMock(return_value="fake-bearer-token")
    te._clear_sensitive_env_vars = MagicMock()
    te._mark_run_failed = AsyncMock()
    te._mark_run_cancelled = AsyncMock()
    te.is_cancelled = MagicMock(return_value=False)
    return te


async def _seed_run(run_id: str) -> TestRun:
    """Pre-create a TestRun in app_state so the executor can update it."""
    run = TestRun(
        id=run_id,
        scenario_file_id="memory",
        scenario_file_name="test",
        environment="dev",
        llm_model="claude-sonnet-4-6",
        parallel_workers=1,
        status=RunStatus.PENDING,
        run_type="memory",
    )
    await app_state.add_run(run)
    return run


# ── End-to-end happy path ───────────────────────────────────


@pytest.mark.asyncio
async def test_happy_path_runs_three_prompts_and_marks_completed():
    """Given a clean DELETE + 3 prompts + a passing verdict, when executing,
    then the run ends up COMPLETED with the verdict persisted on app_state."""
    run_id = "run-happy"
    await _seed_run(run_id)
    plan = _three_prompt_plan()

    fake_memory_client = MagicMock()
    fake_memory_client.delete_all_memories = AsyncMock(return_value=4)
    fake_memory_client.list_all_memories = AsyncMock(return_value=[
        MemoryStoreItem(memory_id="m1", content={"name": "Sarah"}, updated_at="t"),
    ])
    fake_memory_client.close = AsyncMock()

    # _send_prompt is the heart of each turn — patch it to return a clean
    # response_text + tool_calls per turn.
    async def fake_send_prompt(_agent, prompt: str):
        # Save prompt → 1 tool call; probe/noise → 0 tool calls.
        if "Sarah" in prompt:
            return ("Got it — saved.", ["update_user_memory"])
        return ("Ack.", [])

    te = _make_test_executor_stub()

    # Build a fake QAgent that doesn't do any real I/O.
    fake_agent = MagicMock()
    fake_agent.close = AsyncMock()

    with patch("app.services.memory_executor.MemoryApiClient", return_value=fake_memory_client), \
         patch("app.services.memory_executor._send_prompt", new=AsyncMock(side_effect=fake_send_prompt)), \
         patch("src.adapters.q_agent_adapter.QAgent", return_value=fake_agent), \
         patch("app.services.memory_evaluator.evaluate_memory_run",
               new=AsyncMock(return_value=_ok_verdict())):
        await execute_memory_run(
            test_executor=te,
            run_id=run_id,
            plan=plan,
            config={"environment": "dev", "api_url": "https://x.com/api/ai-partner-api",
                    "user_email": "u@q4inc.com", "organization_id": "org",
                    "user_id_q4": "u", "llm_model": "claude-sonnet-4-6"},
            password="pw",
            llm_api_key="key",
            test_user_id="agentlens-eval-happy",
        )

    run = await app_state.get_run(run_id)
    assert run is not None
    assert run.status == RunStatus.COMPLETED
    assert run.memory_pre_run_delete_ok is True
    assert run.memory_pre_run_deleted == 4
    assert len(run.memory_turns) == 3
    # Verdict persisted as dict (model_dump) on the run.
    assert run.memory_verdict["overall_verdict"] == "pass"
    # Cleanup ran.
    fake_memory_client.close.assert_awaited()
    fake_agent.close.assert_awaited()
    te._clear_sensitive_env_vars.assert_called()


# ── Pre-cleanup failure ─────────────────────────────────────


@pytest.mark.asyncio
async def test_aborts_when_pre_run_delete_fails():
    """Given DELETE /memory fails, when executing, then the run is marked
    failed BEFORE any prompts are sent — running on dirty memory would
    invalidate every downstream verdict."""
    run_id = "run-cleanup-fail"
    await _seed_run(run_id)
    plan = _three_prompt_plan()

    fake_memory_client = MagicMock()
    fake_memory_client.delete_all_memories = AsyncMock(
        side_effect=MemoryApiError("upstream 503", status_code=503)
    )
    fake_memory_client.list_all_memories = AsyncMock(return_value=[])
    fake_memory_client.close = AsyncMock()

    send_prompt_mock = AsyncMock()
    judge_mock = AsyncMock()

    te = _make_test_executor_stub()

    with patch("app.services.memory_executor.MemoryApiClient", return_value=fake_memory_client), \
         patch("app.services.memory_executor._send_prompt", new=send_prompt_mock), \
         patch("src.adapters.q_agent_adapter.QAgent"), \
         patch("app.services.memory_evaluator.evaluate_memory_run", new=judge_mock):
        await execute_memory_run(
            test_executor=te,
            run_id=run_id,
            plan=plan,
            config={"environment": "dev", "api_url": "https://x.com/api/ai-partner-api",
                    "user_email": "u@q4inc.com", "organization_id": "org",
                    "user_id_q4": "u", "llm_model": "claude-sonnet-4-6"},
            password="pw",
            llm_api_key="key",
            test_user_id="agentlens-eval-cleanup-fail",
        )

    # Critical: the executor must have called _mark_run_failed
    te._mark_run_failed.assert_awaited()
    fail_call_args = te._mark_run_failed.call_args
    fail_message = fail_call_args.args[1] if len(fail_call_args.args) > 1 else ""
    assert "cleanup failed" in fail_message.lower() or "503" in fail_message

    # And no prompts were sent + no judge invoked.
    send_prompt_mock.assert_not_awaited()
    judge_mock.assert_not_awaited()

    run = await app_state.get_run(run_id)
    assert run is not None
    assert run.memory_pre_run_delete_ok is False


# ── Judge failure handling ──────────────────────────────────


@pytest.mark.asyncio
async def test_judge_failure_marks_run_completed_with_error_verdict():
    """Given the judge raises, when executing, then the run STAYS
    COMPLETED (chat phase delivered turn results successfully) and the
    memory_verdict carries a "judge call failed" placeholder.

    Why this is the contract: the chat phase is the slow expensive part
    that the user already waited for. If only the eval step at the end
    fails, hiding the chat-phase results behind a Run Failed banner
    discards minutes of work and forces a re-run. Instead we record the
    judge failure on the verdict itself and let the dashboard surface it."""
    run_id = "run-judge-fail"
    await _seed_run(run_id)
    plan = _three_prompt_plan()

    fake_memory_client = MagicMock()
    fake_memory_client.delete_all_memories = AsyncMock(return_value=0)
    fake_memory_client.list_all_memories = AsyncMock(return_value=[])
    fake_memory_client.close = AsyncMock()

    te = _make_test_executor_stub()

    with patch("app.services.memory_executor.MemoryApiClient", return_value=fake_memory_client), \
         patch("app.services.memory_executor._send_prompt",
               new=AsyncMock(return_value=("ack", []))), \
         patch("src.adapters.q_agent_adapter.QAgent"), \
         patch("app.services.memory_evaluator.evaluate_memory_run",
               new=AsyncMock(side_effect=RuntimeError("judge exploded"))):
        await execute_memory_run(
            test_executor=te,
            run_id=run_id,
            plan=plan,
            config={"environment": "dev", "api_url": "https://x.com/api/ai-partner-api",
                    "user_email": "u@q4inc.com", "organization_id": "org",
                    "user_id_q4": "u", "llm_model": "claude-sonnet-4-6"},
            password="pw",
            llm_api_key="key",
            test_user_id="agentlens-eval-judge-fail",
        )

    # _mark_run_failed must NOT be called on judge failure under the new contract.
    te._mark_run_failed.assert_not_awaited()

    # Run should be in COMPLETED state with all 3 turns successful.
    run = await app_state.get_run(run_id)
    assert run is not None
    assert run.status == RunStatus.COMPLETED
    assert run.passed == 3
    assert run.failed == 0

    # The verdict slot carries a failure placeholder so the dashboard
    # surfaces "judge couldn't score this run" instead of looking empty.
    assert run.memory_verdict is not None
    assert run.memory_verdict["overall_verdict"] == "fail"
    assert "judge" in run.memory_verdict["summary"].lower()


# ── Final-snapshot failure is non-fatal ────────────────────


@pytest.mark.asyncio
async def test_final_snapshot_failure_does_not_abort_run():
    """Given GET /memory fails after the last prompt, when executing,
    then the run still proceeds to the judge with an empty final_state.

    Rationale: turns + tool calls are already captured; honesty/precision
    can still be judged. Recall/faithfulness will degrade but a meaningful
    verdict is still better than a hard failure."""
    run_id = "run-snapshot-fail"
    await _seed_run(run_id)
    plan = _three_prompt_plan()

    fake_memory_client = MagicMock()
    fake_memory_client.delete_all_memories = AsyncMock(return_value=0)
    # Final snapshot raises.
    fake_memory_client.list_all_memories = AsyncMock(
        side_effect=MemoryApiError("snapshot 504")
    )
    fake_memory_client.close = AsyncMock()

    judge_mock = AsyncMock(return_value=_ok_verdict())
    te = _make_test_executor_stub()

    with patch("app.services.memory_executor.MemoryApiClient", return_value=fake_memory_client), \
         patch("app.services.memory_executor._send_prompt",
               new=AsyncMock(return_value=("ack", []))), \
         patch("src.adapters.q_agent_adapter.QAgent"), \
         patch("app.services.memory_evaluator.evaluate_memory_run", new=judge_mock):
        await execute_memory_run(
            test_executor=te,
            run_id=run_id,
            plan=plan,
            config={"environment": "dev", "api_url": "https://x.com/api/ai-partner-api",
                    "user_email": "u@q4inc.com", "organization_id": "org",
                    "user_id_q4": "u", "llm_model": "claude-sonnet-4-6"},
            password="pw",
            llm_api_key="key",
            test_user_id="agentlens-eval-snapshot-fail",
        )

    # Judge ran with empty final state, run completed.
    judge_mock.assert_awaited_once()
    judge_call_kwargs = judge_mock.call_args.kwargs
    assert judge_call_kwargs["final_state"] == []
    run = await app_state.get_run(run_id)
    assert run.status == RunStatus.COMPLETED


@pytest.mark.asyncio
async def test_snapshot_arbitrary_exception_does_not_abort_run():
    """Given the final memory snapshot raises a non-MemoryApiError exception
    (e.g., ValueError from a malformed upstream response), when executing,
    then the run still proceeds to the judge with empty final_state.

    Previously only MemoryApiError was caught, so a transport ValueError
    or JSONDecodeError would bubble out and mark the run FAILED — losing
    all chat-phase progress."""
    run_id = "run-snap-other-err"
    await _seed_run(run_id)
    plan = _three_prompt_plan()

    fake_memory_client = MagicMock()
    fake_memory_client.delete_all_memories = AsyncMock(return_value=0)
    # Final snapshot raises a non-MemoryApiError.
    fake_memory_client.list_all_memories = AsyncMock(side_effect=ValueError("malformed upstream"))
    fake_memory_client.close = AsyncMock()

    judge_mock = AsyncMock(return_value=_ok_verdict())
    te = _make_test_executor_stub()

    with patch("app.services.memory_executor.MemoryApiClient", return_value=fake_memory_client), \
         patch("app.services.memory_executor._send_prompt", new=AsyncMock(return_value=("ack", []))), \
         patch("src.adapters.q_agent_adapter.QAgent"), \
         patch("app.services.memory_evaluator.evaluate_memory_run", new=judge_mock):
        await execute_memory_run(
            test_executor=te,
            run_id=run_id,
            plan=plan,
            config={"environment": "dev", "api_url": "https://x.com/api/ai-partner-api",
                    "user_email": "u@q4inc.com", "organization_id": "org",
                    "user_id_q4": "u", "llm_model": "claude-sonnet-4-6"},
            password="pw",
            llm_api_key="key",
            test_user_id="agentlens-eval-snap-other-err",
        )

    # Run should still complete with empty final_state passed to judge.
    judge_mock.assert_awaited_once()
    assert judge_mock.call_args.kwargs["final_state"] == []
    run = await app_state.get_run(run_id)
    assert run.status == RunStatus.COMPLETED
    te._mark_run_failed.assert_not_awaited()


# ── ID generation ───────────────────────────────────────────


def test_generate_test_user_id_fallback_format():
    """Given the helper is used as a last-resort fallback, when generating
    a test_user_id, then it returns a recognizably AgentLens-prefixed value.

    Note: production no longer uses this helper as the primary source of the
    x-q4-user header — runs.py uses request.user_id_q4 directly so the
    bearer token and memory bucket point at the same identity. This helper
    remains as a safety net for advanced/test scenarios."""
    a = generate_test_user_id("aaaaaaaa-1234-1234-1234-123456789012")
    assert a.startswith("agentlens-eval-")


@pytest.mark.asyncio
async def test_chat_phase_aborts_on_consecutive_session_failures():
    """Given turns start failing in a row (upstream chat-session went bad),
    when the consecutive-failure count reaches the threshold, then the
    executor stops sending more turns and proceeds to the judge with
    partial state.

    Why this matters: a 500 on QAgent's _add_message poisons the chat_id
    for the rest of the session. Without a circuit breaker, every
    remaining turn fires a doomed request — wasting time/quota and
    cluttering the dashboard with N identical errors. After the breaker
    trips, the run still finishes meaningfully (judge sees the
    succeeded-turn data); the user just doesn't wait for 10 more
    duplicate failures."""
    run_id = "run-circuit-breaker"
    await _seed_run(run_id)

    # 10 prompts so we can observe the breaker tripping mid-loop.
    plan = MemoryPlanDef(
        id="t",
        name="Ten-Prompt",
        description="",
        category="Test",
        qagent_version="sidecar-v1-memory",
        prompts=[
            MemoryPromptDef(turn=i + 1, intent="save", prompt=f"prompt {i+1}",
                            expected_facts=[f"fact {i+1}"], expected_tool_calls=1)
            for i in range(10)
        ],
    )

    fake_memory_client = MagicMock()
    fake_memory_client.delete_all_memories = AsyncMock(return_value=0)
    fake_memory_client.list_all_memories = AsyncMock(return_value=[])
    fake_memory_client.close = AsyncMock()

    # Turns 1-2 succeed, turns 3+ all fail with the same session-level error.
    call_count = {"n": 0}

    async def fake_send_prompt(_agent, _prompt: str):
        call_count["n"] += 1
        if call_count["n"] <= 2:
            return ("ok", [])
        raise RuntimeError("upstream 500 — chat session broken")

    judge_mock = AsyncMock(return_value=_ok_verdict())
    te = _make_test_executor_stub()

    with patch("app.services.memory_executor.MemoryApiClient", return_value=fake_memory_client), \
         patch("app.services.memory_executor._send_prompt", new=AsyncMock(side_effect=fake_send_prompt)), \
         patch("src.adapters.q_agent_adapter.QAgent"), \
         patch("app.services.memory_evaluator.evaluate_memory_run", new=judge_mock):
        await execute_memory_run(
            test_executor=te,
            run_id=run_id,
            plan=plan,
            config={"environment": "dev", "api_url": "https://x.com/api/ai-partner-api",
                    "user_email": "u@q4inc.com", "organization_id": "org",
                    "user_id_q4": "u", "llm_model": "claude-sonnet-4-6"},
            password="pw",
            llm_api_key="key",
            test_user_id="agentlens-eval-cb",
        )

    # Threshold is 3 → we should see 2 successes + 3 failures = 5 turns
    # attempted, and then the breaker fires so turns 6-10 are NOT attempted.
    assert call_count["n"] == 5, (
        f"expected breaker to trip after 3 consecutive failures (5 _send_prompt "
        f"calls total), got {call_count['n']}"
    )

    # The judge still ran with the partial state.
    judge_mock.assert_awaited_once()
    run = await app_state.get_run(run_id)
    assert run.status == RunStatus.COMPLETED
    # 2 turns succeeded, 3 failed (attempted before the trip).
    assert run.passed == 2
    assert run.failed == 3


@pytest.mark.asyncio
async def test_executor_does_not_mutate_shared_token_refresh_state():
    """Given a memory run starts, when it runs end-to-end,
    then the shared TestExecutor's _token_refresh_fn and _token_refresh_pool
    are NOT touched. This is the load-bearing isolation invariant — without
    it, concurrent functional/security runs see each other's refresh state.

    The memory executor builds a LOCAL refresh callback and pool and passes
    them directly into QAgentConfig.token_refresh_fn."""
    run_id = "run-shared-state"
    await _seed_run(run_id)
    plan = _three_prompt_plan()

    fake_memory_client = MagicMock()
    fake_memory_client.delete_all_memories = AsyncMock(return_value=0)
    fake_memory_client.list_all_memories = AsyncMock(return_value=[])
    fake_memory_client.close = AsyncMock()

    te = _make_test_executor_stub()
    # Snapshot the shared-state slots we expect to remain untouched.
    sentinel_fn = object()
    sentinel_pool = object()
    te._token_refresh_fn = sentinel_fn
    te._token_refresh_pool = sentinel_pool

    with patch("app.services.memory_executor.MemoryApiClient", return_value=fake_memory_client), \
         patch("app.services.memory_executor._send_prompt", new=AsyncMock(return_value=("ack", []))), \
         patch("src.adapters.q_agent_adapter.QAgent"), \
         patch("app.services.memory_evaluator.evaluate_memory_run", new=AsyncMock(return_value=_ok_verdict())):
        await execute_memory_run(
            test_executor=te,
            run_id=run_id,
            plan=plan,
            config={"environment": "dev", "api_url": "https://x.com/api/ai-partner-api",
                    "user_email": "u@q4inc.com", "organization_id": "org",
                    "user_id_q4": "u", "llm_model": "claude-sonnet-4-6"},
            password="pw",
            llm_api_key="key",
            test_user_id="agentlens-eval-shared-state",
        )

    # The sentinel objects must still be in their slots — nothing on the
    # shared executor was mutated by the memory run.
    assert te._token_refresh_fn is sentinel_fn, "memory run mutated shared _token_refresh_fn"
    assert te._token_refresh_pool is sentinel_pool, "memory run mutated shared _token_refresh_pool"
    # Critically: the memory executor must NOT call _make_token_refresh_fn
    # on the shared executor (that helper has the side-effect of writing to
    # _token_refresh_pool).
    te._make_token_refresh_fn.assert_not_called()


@pytest.mark.asyncio
async def test_send_prompt_failure_preserves_chat_continuity_for_next_turn():
    """Given turn 1's chat-create call raises mid-flight, when turn 2 runs,
    then it correctly takes the _add_message path (not _create_chat).

    Why this matters: memory tests fundamentally depend on a single chat
    session across all 25 prompts. If turn 1 fails AND we silently re-create
    the chat on turn 2, the agent loses all conversation context, which
    invalidates every downstream probe + recall test.

    The fix: append message_history placeholder entries BEFORE the network
    call, so even on failure the next turn sees `len(message_history) > 0`
    and dispatches as a continuation."""
    from app.services.memory_executor import _send_prompt

    fake_agent = MagicMock()
    fake_agent.message_history = []
    fake_agent.chat_id = ""
    fake_agent.raw_api_responses = []

    # Turn 1: _create_chat raises
    fake_agent._create_chat = AsyncMock(side_effect=RuntimeError("network kaput"))
    fake_agent._add_message = AsyncMock(return_value=({"messages": [
        {"role": "human", "content": "x"},
        {"role": "ai", "content": "ok 2", "metadata": {"toolCallHistory": []}},
    ]}, 1.0, False))

    # Turn 1 raises — but message_history must be populated.
    with pytest.raises(RuntimeError):
        await _send_prompt(fake_agent, "prompt 1")
    assert len(fake_agent.message_history) == 2  # placeholder user + ai entries
    fake_agent._create_chat.assert_awaited_once()

    # Turn 2 must dispatch as continuation, NOT a fresh chat-create.
    await _send_prompt(fake_agent, "prompt 2")
    fake_agent._add_message.assert_awaited_once()
    # _create_chat must NOT have been called a second time.
    assert fake_agent._create_chat.await_count == 1


def test_safe_judge_error_redacts_url_and_auth_artifacts():
    """Given a judge exception whose str() contains an API URL or auth
    header, when sanitizing for user-facing display, then the message is
    replaced with a generic redaction note. Full detail still goes to logs.

    Real-world trigger: httpx errors include the request URL in their
    stringified form; the URL may carry api_key= query params or be
    accompanied by header dumps in some provider error shapes."""
    from app.services.memory_executor import _safe_judge_error_message

    leaky = RuntimeError("HTTPStatusError: 401 unauthorized for url https://api.anthropic.com/v1/messages with header authorization=Bearer sk-ant-foo")
    msg = _safe_judge_error_message(leaky)
    assert "sk-ant" not in msg
    assert "Bearer" not in msg
    assert "redacted" in msg.lower()
    assert "RuntimeError" in msg


def test_safe_judge_error_passes_simple_messages_through():
    """Given a benign error with no credentials, when sanitizing,
    then the message is preserved (truncated if very long)."""
    from app.services.memory_executor import _safe_judge_error_message

    msg = _safe_judge_error_message(ValueError("bad input shape"))
    assert "bad input shape" in msg
    assert "ValueError" in msg


def test_memory_id_base_does_not_collide_with_other_run_types():
    """Given the inline (100M+) and security (200M+) ID bases, the memory
    ID base (300M+) must not overlap. This guarantees ScenarioResult keys
    are unique across run types so RunHistory rendering doesn't conflate them."""
    INLINE_ID_BASE = 100_000_001
    SECURITY_ID_BASE = 200_000_001
    assert MEMORY_ID_BASE > SECURITY_ID_BASE
    assert MEMORY_ID_BASE > INLINE_ID_BASE
    # Even the largest plan (a few hundred turns) won't bump into 400M.
    assert MEMORY_ID_BASE + 10_000 < 400_000_000
