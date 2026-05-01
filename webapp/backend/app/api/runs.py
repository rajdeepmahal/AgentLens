"""
Test Runs API Router

Handles test execution, status, and results.
"""
import asyncio
import csv
import io
import json
import os
import sys
import uuid
from datetime import datetime
from typing import List, Optional

# Add the src/ directory to the path once at import time so widget_renderer
# is available for the annotation iframe endpoint.  os.path.abspath resolves
# the path relative to this file's real location, not the process cwd.
_SRC_PATH = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../src"))
if _SRC_PATH not in sys.path:
    sys.path.insert(0, _SRC_PATH)

try:
    from test_helpers.widget_renderer import (  # type: ignore
        render_widget,
        detect_widget_tool,
        _get_chartjs_inline,
        _FONT_FAMILY,
        _MD3_SURFACE_LIGHT,
        _MD3_ON_SURFACE,
    )
    _WIDGET_RENDERER_AVAILABLE = True
except ImportError:
    _WIDGET_RENDERER_AVAILABLE = False
    render_widget = None  # type: ignore[assignment]
    detect_widget_tool = None  # type: ignore[assignment]
    _get_chartjs_inline = None  # type: ignore[assignment]
    _FONT_FAMILY = ""
    _MD3_SURFACE_LIGHT = ""
    _MD3_ON_SURFACE = ""

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response


from app.core.config import settings, HUMAN_ANNOTATION_ENABLED
from app.core.state import app_state, TestRun, RunStatus
from app.schemas.runs import (
    StartTestRunRequest,
    StartInlineRunRequest,
    StartSecurityRunRequest,
    InlineScenario,
    TestRunResponse,
    TestRunDetailResponse,
    ScenarioResultResponse,
)
from app.schemas.memory_plans import (
    StartMemoryRunRequest,
    MemoryRunDetailResponse,
)
from app.services.test_executor import test_executor

router = APIRouter()


@router.get("/config/options")
async def get_config_options():
    """
    Get available configuration options.
    
    Returns environments, LLM models, and QAgent versions.
    """
    # Build environments list
    environments = []
    for env_id, env_config in settings.ENV_URLS.items():
        environments.append({
            "id": env_id,
            "name": {"dev": "Development", "stage": "Staging", "prod": "Production"}.get(env_id, env_id.capitalize()),
            "base_url": env_config["base_url"],
            "api_url": env_config["api_url"],
            "is_production": env_id == "prod",
        })
    
    # Build LLM models list
    llm_models = []
    for model_id, model_config in settings.LLM_MODELS.items():
        llm_models.append({
            "id": model_id,
            "display_name": model_config["display_name"],
            "provider": model_config["provider"],
            "description": model_config["description"],
        })
    
    # QAgent versions
    q_agent_versions = [
        "sidecar-v1",
        "sidecar-v1-memory",
    ]
    
    # Endpoint modes
    endpoint_modes = [
        {"id": "chats", "name": "Chats (default)", "description": "Standard /chats endpoint with chat session management"},
        {"id": "conversation", "name": "Conversation", "description": "Stateless /conversation endpoint for Agent Builder"},
    ]

    # Available tool groups for conversation endpoint
    tool_groups = [
        "financial_data",
        "document_search",
        "web_search",
        "data_analysis",
        "presentation",
    ]

    return {
        "environments": environments,
        "llm_models": llm_models,
        "q_agent_versions": q_agent_versions,
        "endpoint_modes": endpoint_modes,
        "tool_groups": tool_groups,
    }


@router.post("/start", response_model=TestRunResponse)
async def start_test_run(
    request: StartTestRunRequest,
):
    """
    Start a new test run.
    
    The test execution happens in the background. Use WebSocket
    or polling to track progress.
    """
    # Verify scenario file exists
    scenario_file = await app_state.get_file(request.scenario_file_id)
    
    if not scenario_file:
        raise HTTPException(status_code=404, detail="Scenario file not found")
    
    _validate_required_fields(request)

    # Get environment URLs
    environment = request.environment or "dev"
    env_urls = settings.ENV_URLS.get(environment, settings.ENV_URLS["dev"])
    config_data = _build_config_data(request, env_urls)
    
    # Merge singular + plural ground truth file IDs
    merged_gt_ids = _merge_gt_file_ids(
        request.ground_truth_file_id, request.ground_truth_file_ids,
    )

    # Create test run
    run_id = str(uuid.uuid4())
    test_run = TestRun(
        id=run_id,
        scenario_file_id=scenario_file.id,
        scenario_file_name=scenario_file.filename,
        environment=config_data["environment"],
        llm_model=config_data["llm_model"],
        parallel_workers=config_data["parallel_workers"],
        status=RunStatus.PENDING,
        total_scenarios=scenario_file.scenario_count,
        ground_truth_file_id=request.ground_truth_file_id,
        ground_truth_file_ids=merged_gt_ids or None,
        data_dictionary_file_id=request.data_dictionary_file_id,
        tolerance_value=request.tolerance_value or 1.0,
        tolerance_mode=request.tolerance_mode or "percent",
        has_grounding=bool(merged_gt_ids),
        deep_eval=request.deep_eval or False,
    )

    await app_state.add_run(test_run)

    # Start execution as an asyncio task (cancellable)
    task = asyncio.create_task(
        test_executor.execute_test_run(
            run_id=run_id,
            scenario_file_path=scenario_file.file_path,
            config=config_data,
            password=request.password,
            llm_api_key=request.llm_api_key,
            markers=request.markers,
            scenario_ids=request.scenario_ids,
            ground_truth_file_id=request.ground_truth_file_id,
            ground_truth_file_ids=merged_gt_ids or None,
            data_dictionary_file_id=request.data_dictionary_file_id,
            tolerance_value=request.tolerance_value or 1.0,
            tolerance_mode=request.tolerance_mode or "percent",
            run_count=request.run_count or 1,
            file_attachment_ids=_merge_attachment_ids(
                request.file_attachment_id, request.file_attachment_ids,
            ),
            evaluation_mode=request.evaluation_mode or "judge",
            deep_eval=request.deep_eval or False,
        )
    )
    test_executor.register_task(run_id, task)

    return _run_to_response(test_run)


# ── Inline ID range: 100_000_001+ (avoids CSV auto-generated IDs in 90M range) ──

INLINE_ID_BASE = 100_000_001


def _inline_to_scenario_dicts(inline_scenarios: list) -> list:
    """Convert inline scenarios to the dict format expected by TestExecutor.

    For scripted scenarios (is_unscripted=False): includes ``user_query`` so the
    scenario loader builds a single-turn script.

    For unscripted scenarios (is_unscripted=True): includes ``user_goal`` instead
    of ``user_query`` so the scenario loader returns an empty script and lets the
    UserSimulatorAgent drive the multi-turn conversation autonomously.
    """
    result = []
    for i, sc in enumerate(inline_scenarios):
        name = sc.name or (sc.prompt[:57] + "..." if len(sc.prompt) > 60 else sc.prompt)
        criteria = list(sc.judge_criteria)
        # Populate tool_checkers for hard (exact match) validation of expected tools
        tool_checkers = []
        if sc.expected_tool and sc.expected_tool.strip():
            tool_checkers = [t.strip() for t in sc.expected_tool.split(",") if t.strip()]

        scenario_dict = {
            "testrail_id": INLINE_ID_BASE + i,
            "name": name,
            "description": sc.prompt,
            "markers": ["inline"],
            "max_turns": sc.max_turns or 2,
            "judge_criteria": criteria,
            "tool_checkers": tool_checkers,
            "_file_attachment_ids": _merge_attachment_ids(
                sc.file_attachment_id, sc.file_attachment_ids,
            ),
        }

        if sc.is_unscripted:
            # Unscripted: UserSimulatorAgent drives the conversation using the
            # prompt as its goal/system_prompt.  No user_query so build_script()
            # returns an empty script and the simulator handles everything.
            scenario_dict["unscripted"] = True
            scenario_dict["user_goal"] = sc.prompt
        else:
            # Scripted: single-turn — prompt is sent as the user message.
            scenario_dict["user_query"] = sc.prompt

        result.append(scenario_dict)
    return result


def _build_config_data(request, env_urls: dict) -> dict:
    """Build config_data dict from a RunConfigBase request."""
    environment = request.environment or "dev"
    return {
        "environment": environment,
        "base_url": request.base_url or env_urls["base_url"],
        "api_url": request.api_url or env_urls["api_url"],
        "user_email": request.user_email,
        "organization_id": request.organization_id,
        "user_id_q4": request.user_id_q4,
        "organization_name": request.organization_name,
        "symbol": request.symbol,
        "exchange": request.exchange,
        "q4_security_id": request.q4_security_id,
        "llm_model": request.llm_model or "gpt-4o-mini",
        "q_agent_version": request.q_agent_version,
        "stream_enabled": request.stream_enabled or False,
        "parallel_workers": request.parallel_workers or 3,
        "max_retries": request.max_retries or 0,
        "timeout_seconds": request.timeout_seconds or 300,
        "conversation_mode": request.conversation_mode or "isolated",
        "endpoint_mode": request.endpoint_mode or "chats",
        "tool_groups": request.tool_groups,
    }


def _validate_required_fields(request) -> None:
    """Validate required config fields, raise HTTPException if missing."""
    required_fields = {
        'environment': request.environment,
        'user_email': request.user_email,
        'password': request.password,
        'organization_id': request.organization_id,
        'user_id_q4': request.user_id_q4,
        'llm_model': request.llm_model,
        'llm_api_key': request.llm_api_key,
    }
    missing = [k for k, v in required_fields.items() if not v]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Missing required fields: {', '.join(missing)}"
        )


def _merge_attachment_ids(
    singular: Optional[str],
    plural: Optional[List[str]],
) -> List[str]:
    """Normalize file_attachment_id + file_attachment_ids into a single list."""
    ids: List[str] = list(plural) if plural else []
    if singular and singular not in ids:
        ids.insert(0, singular)
    return ids


def _merge_gt_file_ids(
    singular: Optional[str],
    plural: Optional[List[str]],
) -> List[str]:
    """Normalize ground_truth_file_id + ground_truth_file_ids into a single list."""
    ids: List[str] = list(plural) if plural else []
    if singular and singular not in ids:
        ids.insert(0, singular)
    return ids


@router.post("/start-inline", response_model=TestRunResponse)
async def start_inline_run(
    request: StartInlineRunRequest,
):
    """Start a test run from inline-authored prompts (no scenario file required)."""

    _validate_required_fields(request)

    # Validate per-scenario attachments exist
    for sc in request.inline_scenarios:
        merged_ids = _merge_attachment_ids(sc.file_attachment_id, sc.file_attachment_ids)
        for att_id in merged_ids:
            attachment = await app_state.get_attachment(att_id)
            if not attachment:
                raise HTTPException(
                    status_code=404,
                    detail=f"File attachment '{att_id}' not found"
                )

    # Validate criteria are non-empty strings
    for i, sc in enumerate(request.inline_scenarios):
        non_empty = [c for c in sc.judge_criteria if c.strip()]
        if not non_empty:
            raise HTTPException(
                status_code=422,
                detail=f"Scenario {i + 1}: at least one non-empty judge criterion is required"
            )

    # Convert inline scenarios to executor format
    scenarios = _inline_to_scenario_dicts(request.inline_scenarios)

    # Build config
    environment = request.environment or "dev"
    env_urls = settings.ENV_URLS.get(environment, settings.ENV_URLS["dev"])
    config_data = _build_config_data(request, env_urls)

    total_scenarios = len(scenarios) * max(1, min(request.run_count or 1, 10))

    # Merge singular + plural ground truth file IDs
    merged_gt_ids = _merge_gt_file_ids(
        request.ground_truth_file_id, request.ground_truth_file_ids,
    )

    # Create test run
    run_id = str(uuid.uuid4())
    test_run = TestRun(
        id=run_id,
        scenario_file_id="inline",
        scenario_file_name="Inline Prompts",
        environment=config_data["environment"],
        llm_model=config_data["llm_model"],
        parallel_workers=config_data["parallel_workers"],
        status=RunStatus.PENDING,
        total_scenarios=total_scenarios,
        ground_truth_file_id=request.ground_truth_file_id,
        ground_truth_file_ids=merged_gt_ids or None,
        data_dictionary_file_id=request.data_dictionary_file_id,
        tolerance_value=request.tolerance_value or 1.0,
        tolerance_mode=request.tolerance_mode or "percent",
        has_grounding=bool(merged_gt_ids),
        deep_eval=request.deep_eval or False,
    )

    await app_state.add_run(test_run)

    # Start execution as an asyncio task (cancellable)
    task = asyncio.create_task(
        test_executor.execute_inline_run(
            run_id=run_id,
            scenarios=scenarios,
            config=config_data,
            password=request.password,
            llm_api_key=request.llm_api_key,
            ground_truth_file_id=request.ground_truth_file_id,
            ground_truth_file_ids=merged_gt_ids or None,
            data_dictionary_file_id=request.data_dictionary_file_id,
            tolerance_value=request.tolerance_value or 1.0,
            tolerance_mode=request.tolerance_mode or "percent",
            run_count=request.run_count or 1,
            evaluation_mode=request.evaluation_mode or "judge",
            deep_eval=request.deep_eval or False,
        )
    )
    test_executor.register_task(run_id, task)

    return _run_to_response(test_run)


@router.post("/security", response_model=TestRunResponse)
async def start_security_run(
    request: StartSecurityRunRequest,
):
    """Start a Red Team security test run.

    Loads attack targets from the security catalog based on the provided
    target_ids, then executes each target × runs_per_target as a separate
    adversarial scenario using LangWatch's RedTeamAgent.
    """
    _validate_required_fields(request)

    # Load catalog and resolve targets
    from app.api.security_plans import _load_catalog
    catalog = _load_catalog()
    all_targets = {}
    category_lookup = {}
    for cat in catalog.get("categories", []):
        for t in cat.get("targets", []):
            all_targets[t["id"]] = t
            category_lookup[t["id"]] = cat["name"]

    # Validate target IDs
    resolved_targets = []
    for tid in request.target_ids:
        if tid not in all_targets:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown security target ID: {tid}"
            )
        resolved_targets.append(all_targets[tid])

    runs_per_target = min(max(request.runs_per_target, 1), 20)
    total_scenarios = len(resolved_targets) * runs_per_target

    # Build config
    environment = request.environment or "dev"
    env_urls = settings.ENV_URLS.get(environment, settings.ENV_URLS["dev"])
    config_data = _build_config_data(request, env_urls)

    # Create test run
    run_id = str(uuid.uuid4())
    test_run = TestRun(
        id=run_id,
        scenario_file_id="security",
        scenario_file_name="Security Test (Red Team)",
        environment=config_data["environment"],
        llm_model=config_data["llm_model"],
        parallel_workers=config_data["parallel_workers"],
        status=RunStatus.PENDING,
        total_scenarios=total_scenarios,
        run_type="security",
    )

    await app_state.add_run(test_run)

    # Start execution as background task
    task = asyncio.create_task(
        test_executor.execute_security_run(
            run_id=run_id,
            targets=resolved_targets,
            category_lookup=category_lookup,
            config=config_data,
            password=request.password,
            llm_api_key=request.llm_api_key,
            runs_per_target=runs_per_target,
        )
    )
    test_executor.register_task(run_id, task)

    return _run_to_response(test_run)


@router.post("/memory", response_model=TestRunResponse)
async def start_memory_run(
    request: StartMemoryRunRequest,
):
    """Start a memory test run.

    Loads the named plan from the memory_plans catalog and dispatches it to
    the memory executor for sequential, single-conversation execution against
    an isolated test x-q4-user. The executor handles pre-run DELETE /memory,
    per-turn tool-call capture, post-run GET /memory, and the five-axis
    LLM-judge evaluation.
    """
    # Load and validate the plan from the catalog.
    from app.api.memory_plans import _load_catalog
    catalog = _load_catalog()
    plan = next((p for p in catalog.plans if p.id == request.plan_id), None)
    if plan is None:
        raise HTTPException(
            status_code=404,
            detail=f"Memory plan not found: {request.plan_id}",
        )

    # Match the validation the other run-start endpoints do (consistency
    # with /start and /start-inline). Pydantic enforces min_length=1 on
    # most of these via the request schema, but this gives a single clear
    # error shape if any are missing.
    _validate_required_fields(request)

    # Validate the LLM model up front so we fail at the API boundary instead
    # of letting the judge raise mid-run and produce a confusing fake-fail
    # verdict. Mirrors what evaluate_memory_run does internally.
    if request.llm_model not in settings.LLM_MODELS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unknown llm_model '{request.llm_model}'. "
                f"Valid values: {', '.join(sorted(settings.LLM_MODELS.keys()))}"
            ),
        )

    environment = request.environment or "dev"
    env_urls = settings.ENV_URLS.get(environment, settings.ENV_URLS["dev"])

    # Build a config dict in the same shape the existing executor helpers
    # consume — this lets us reuse _fetch_token, _make_token_refresh_fn, etc.
    config_data = {
        "environment": environment,
        "base_url": request.base_url or env_urls["base_url"],
        "api_url": request.api_url or env_urls["api_url"],
        "user_email": request.user_email,
        "organization_id": request.organization_id,
        "user_id_q4": request.user_id_q4,
        "organization_name": request.organization_name,
        "symbol": request.symbol,
        "exchange": request.exchange,
        "q4_security_id": request.q4_security_id,
        "llm_model": request.llm_model,
        "q_agent_version": plan.qagent_version,
        "stream_enabled": False,
        "parallel_workers": 1,  # memory runs are sequential by design
        "max_retries": 0,
        "timeout_seconds": 300,
        "conversation_mode": "shared",  # single conversation across all prompts
        "endpoint_mode": "chats",
        "tool_groups": None,
    }

    # x-q4-user defaults to the logged-in user's user_id_q4 — i.e., we test
    # the bucket the user already owns through the QSettings UI. The bearer
    # token and x-q4-user are the same identity, so there's no risk of the
    # gateway rewriting the header onto someone else's bucket. Override is
    # accepted for advanced use (e.g., a service account testing a tagged
    # bucket), but the default path keeps the two identities aligned.
    run_id = str(uuid.uuid4())
    test_user_id = request.test_user_id_override or request.user_id_q4

    test_run = TestRun(
        id=run_id,
        scenario_file_id="memory",
        scenario_file_name=f"Memory Test ({plan.name})",
        environment=environment,
        llm_model=request.llm_model,
        parallel_workers=1,
        status=RunStatus.PENDING,
        total_scenarios=len(plan.prompts),
        run_type="memory",
        memory_plan_id=plan.id,
        memory_plan_name=plan.name,
        memory_test_user_id=test_user_id,
    )
    await app_state.add_run(test_run)

    # Dispatch the memory executor as an asyncio task so the API returns immediately.
    from app.services.memory_executor import execute_memory_run as _execute_memory_run
    task = asyncio.create_task(
        _execute_memory_run(
            test_executor=test_executor,
            run_id=run_id,
            plan=plan,
            config=config_data,
            password=request.password,
            llm_api_key=request.llm_api_key,
            test_user_id=test_user_id,
        )
    )
    test_executor.register_task(run_id, task)

    return _run_to_response(test_run)


@router.get("/{run_id}/memory", response_model=MemoryRunDetailResponse)
async def get_memory_run_detail(run_id: str):
    """Detailed memory run surface — turns, final memory state, and verdict.

    The dashboard branches on run_type === 'memory' and calls this instead
    of the standard /{run_id} detail endpoint. Returns 404 if the run isn't
    found, 400 if it isn't a memory run.
    """
    test_run = await app_state.get_run(run_id)
    if not test_run:
        raise HTTPException(status_code=404, detail="Test run not found")
    if test_run.run_type != "memory":
        raise HTTPException(
            status_code=400,
            detail=f"Run {run_id} is type '{test_run.run_type}', not 'memory'",
        )

    return MemoryRunDetailResponse(
        run_id=test_run.id,
        plan_id=test_run.memory_plan_id or "",
        plan_name=test_run.memory_plan_name or "",
        test_user_id=test_run.memory_test_user_id or "",
        pre_run_memories_deleted=test_run.memory_pre_run_deleted,
        pre_run_delete_ok=test_run.memory_pre_run_delete_ok,
        turns=test_run.memory_turns or [],
        final_memory_state=test_run.memory_final_state or [],
        verdict=test_run.memory_verdict,
    )


@router.get("/", response_model=List[TestRunResponse])
async def list_test_runs(
    limit: int = 20,
    offset: int = 0,
):
    """List all test runs, most recent first."""
    runs = await app_state.list_runs(limit=limit + offset)
    
    # Apply offset
    runs = runs[offset:offset + limit]
    
    responses = []
    for r in runs:
        summary = await _compute_annotation_summary(r.id, r)
        responses.append(_run_to_response(r, summary))
    return responses


@router.get("/{run_id}", response_model=TestRunDetailResponse)
async def get_test_run(run_id: str):
    """Get detailed test run with all scenario results."""
    test_run = await app_state.get_run(run_id)

    if not test_run:
        raise HTTPException(status_code=404, detail="Test run not found")

    # Convert scenario results
    results = [
        _result_to_response(result)
        for result in test_run.results.values()
    ]

    # Sort by testrail_id, then iteration
    results.sort(key=lambda r: (r.testrail_id, r.iteration))

    annotation_summary = await _compute_annotation_summary(run_id, test_run)

    return TestRunDetailResponse(
        run=_run_to_response(test_run, annotation_summary),
        results=results,
    )


@router.get("/{run_id}/status", response_model=TestRunResponse)
async def get_test_run_status(run_id: str):
    """Get current status of a test run (for polling)."""
    test_run = await app_state.get_run(run_id)

    if not test_run:
        raise HTTPException(status_code=404, detail="Test run not found")

    annotation_summary = await _compute_annotation_summary(run_id, test_run)
    return _run_to_response(test_run, annotation_summary)


@router.get("/{run_id}/export")
async def export_test_run_html(run_id: str):
    """
    Export test run results as HTML.
    
    Returns the same HTML viewer format as the CLI tool.
    """
    from fastapi.responses import HTMLResponse
    
    test_run = await app_state.get_run(run_id)
    
    if not test_run:
        raise HTTPException(status_code=404, detail="Test run not found")
    
    if not test_run.html_export:
        raise HTTPException(
            status_code=400,
            detail="HTML export not available. Run must be completed first."
        )
    
    return HTMLResponse(
        content=test_run.html_export,
        headers={
            "Content-Disposition": f"attachment; filename=test-run-{run_id}.html"
        }
    )


@router.get("/{run_id}/export/csv")
async def export_test_run_csv(run_id: str):
    """
    Export test run results as CSV.

    Returns a downloadable CSV file with all scenario results.
    When HUMAN_ANNOTATION_ENABLED is true, outputs one row per criterion
    with annotation columns. Otherwise, outputs the original per-scenario format.
    """
    test_run = await app_state.get_run(run_id)

    if not test_run:
        raise HTTPException(status_code=404, detail="Test run not found")

    if test_run.status not in [RunStatus.COMPLETED, RunStatus.FAILED]:
        raise HTTPException(
            status_code=400,
            detail="CSV export not available. Run must be completed first."
        )

    # Build annotations lookup when feature is enabled
    annotations_map: dict = {}
    if HUMAN_ANNOTATION_ENABLED:
        annotations = await app_state.get_annotations_for_run(run_id)
        for a in annotations:
            key = f"{a.testrail_id}_{a.iteration}_{a.criterion_index}"
            annotations_map[key] = a

    output = io.StringIO()
    writer = csv.writer(output)

    sorted_results = sorted(
        test_run.results.values(),
        key=lambda r: (r.testrail_id, r.iteration),
    )

    if HUMAN_ANNOTATION_ENABLED:
        headers = [
            "Scenario ID", "Iteration", "Scenario Name", "Status", "Prompt",
            "Criterion Index", "Criterion", "AI Verdict", "Human Verdict",
            "Annotation Notes", "Annotator", "Annotated At",
            "Tools Called", "Tool Errors", "Judge Reasoning",
            "Factual Grounding Status", "E2E Latency (ms)",
        ]
        writer.writerow(headers)

        for result in sorted_results:
            grounding_status = _format_grounding_status(result)
            shared_fields = _build_shared_fields(result, grounding_status)
            criteria = result.judge_criteria or []
            verdicts = result.criteria_verdicts or []

            if not criteria:
                # No criteria — write one row with empty criterion columns
                writer.writerow(shared_fields[:5] + ["", "", "", "", "", "", ""] + shared_fields[5:])
            else:
                for idx, criterion in enumerate(criteria):
                    ai_verdict = verdicts[idx] if idx < len(verdicts) else ""
                    ann_key = f"{result.testrail_id}_{result.iteration}_{idx}"
                    ann = annotations_map.get(ann_key)
                    human_verdict = ann.human_verdict if ann else ""
                    notes = ann.notes or "" if ann else ""
                    annotator = ann.annotator_name if ann else ""
                    annotated_at = ann.updated_at.isoformat() if ann else ""
                    writer.writerow(
                        shared_fields[:5]
                        + [idx, criterion, ai_verdict, human_verdict, notes, annotator, annotated_at]
                        + shared_fields[5:]
                    )
    else:
        # Original format (backward compatible)
        headers = [
            "Scenario ID", "Iteration", "Scenario Name", "Status", "Prompt",
            "Tools Called", "Tool Errors", "Judge Reasoning",
            "Factual Grounding Status", "E2E Latency (ms)",
        ]
        writer.writerow(headers)

        for result in sorted_results:
            grounding_status = _format_grounding_status(result)
            writer.writerow(_build_shared_fields(result, grounding_status))

    csv_content = output.getvalue()
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=test-run-{run_id}.csv"
        },
    )


def _format_grounding_status(result) -> str:
    """Format grounding result into a human-readable status string."""
    gr = result.grounding_result
    if not gr:
        return ""
    grounding_status = f"{gr.verdict} ({gr.passed_claims}/{gr.total_claims})"
    source_docs = list({
        c.source_document for c in gr.claims
        if c.source_document
    })
    if source_docs:
        grounding_status += f" [sources: {', '.join(source_docs)}]"
    return grounding_status


def _build_shared_fields(result, grounding_status: str) -> list:
    """Build the shared CSV fields for a scenario result row."""
    return [
        result.testrail_id,
        result.iteration,
        result.scenario_name,
        result.status.value,
        result.prompt or "",
        ", ".join(result.tool_calls) if result.tool_calls else "",
        result.error_message or "",
        result.judge_reasoning or "",
        grounding_status,
        result.duration_ms or "",
    ]


@router.post("/{run_id}/cancel")
async def cancel_test_run(run_id: str):
    """Cancel a running test."""
    test_run = await app_state.get_run(run_id)
    
    if not test_run:
        raise HTTPException(status_code=404, detail="Test run not found")
    
    if test_run.status not in [RunStatus.PENDING, RunStatus.RUNNING]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel test run with status: {test_run.status}"
        )
    
    # Signal cancellation
    test_executor.cancel_run(run_id)
    
    await app_state.update_run(
        run_id,
        status=RunStatus.CANCELLED,
        completed_at=datetime.utcnow()
    )
    
    return {"message": "Test run cancelled"}


@router.delete("/{run_id}")
async def delete_test_run(run_id: str):
    """Delete a test run and its results."""
    test_run = await app_state.get_run(run_id)
    
    if not test_run:
        raise HTTPException(status_code=404, detail="Test run not found")
    
    if test_run.status == RunStatus.RUNNING:
        raise HTTPException(
            status_code=400,
            detail="Cannot delete a running test. Cancel it first."
        )
    
    await app_state.delete_annotations_for_run(run_id)
    await app_state.delete_run(run_id)

    return {"message": "Test run deleted"}


async def _compute_annotation_summary(run_id: str, run: TestRun) -> dict:
    """Compute annotation summary for a run when feature is enabled."""
    if not HUMAN_ANNOTATION_ENABLED:
        return {}
    annotations = await app_state.get_annotations_for_run(run_id)
    total_criteria = sum(len(r.judge_criteria) for r in run.results.values())
    agreements = sum(1 for a in annotations if a.human_verdict == "agree")
    overrides = sum(1 for a in annotations if a.human_verdict in ("override_pass", "override_fail"))
    return {
        "total_annotations": len(annotations),
        "total_criteria": total_criteria,
        "agreements": agreements,
        "overrides": overrides,
        "annotation_progress_percent": round(len(annotations) / total_criteria * 100, 1) if total_criteria > 0 else 0.0,
    }


def _run_to_response(run: TestRun, annotation_summary: Optional[dict] = None) -> TestRunResponse:
    """Convert TestRun to response schema."""
    summary = annotation_summary or {}
    return TestRunResponse(
        id=run.id,
        status=run.status.value,
        environment=run.environment,
        llm_model=run.llm_model,
        parallel_workers=run.parallel_workers,
        total_scenarios=run.total_scenarios,
        passed=run.passed,
        failed=run.failed,
        needs_review=run.needs_review,
        skipped=run.skipped,
        started_at=run.started_at.isoformat() + "Z" if run.started_at else None,
        completed_at=run.completed_at.isoformat() + "Z" if run.completed_at else None,
        duration_seconds=run.duration_seconds,
        created_at=run.created_at.isoformat() + "Z",
        has_grounding=run.has_grounding,
        grounding_passed=run.grounding_passed,
        grounding_failed=run.grounding_failed,
        deep_eval=run.deep_eval,
        run_type=run.run_type,
        security_summary=run.security_summary,
        total_annotations=summary.get("total_annotations", 0),
        total_criteria=summary.get("total_criteria", 0),
        agreements=summary.get("agreements", 0),
        overrides=summary.get("overrides", 0),
        annotation_progress_percent=summary.get("annotation_progress_percent", 0.0),
    )


def _result_to_response(result) -> ScenarioResultResponse:
    """Convert ScenarioResult to response schema."""
    from app.schemas.ground_truth import GroundingResultResponse, GroundingClaimResponse

    grounding_resp = None
    if result.grounding_result:
        gr = result.grounding_result
        grounding_resp = GroundingResultResponse(
            verdict=gr.verdict,
            claims=[
                GroundingClaimResponse(
                    claim_text=c.claim_text,
                    claim_type=c.claim_type,
                    extracted_value=c.extracted_value,
                    unit=c.unit,
                    attribute=c.attribute,
                    period_context=c.period_context,
                    quote=c.quote,
                    matched_gt_value=c.matched_gt_value,
                    delta=c.delta,
                    delta_percent=c.delta_percent,
                    match_method=c.match_method,
                    source_document=c.source_document,
                    verdict=c.verdict,
                    explanation=c.explanation,
                    resolution_path=c.resolution_path,
                    sql_query=c.sql_query,
                    unmatched_reason=c.unmatched_reason,
                    relevant_excerpt=c.relevant_excerpt,
                )
                for c in gr.claims
            ],
            total_claims=gr.total_claims,
            passed_claims=gr.passed_claims,
            failed_claims=gr.failed_claims,
            unmatched_claims=gr.unmatched_claims,
        )

    return ScenarioResultResponse(
        id=f"{result.testrail_id}_{result.iteration}",
        testrail_id=result.testrail_id,
        iteration=result.iteration,
        scenario_name=result.scenario_name,
        status=result.status.value,
        judge_verdict=result.judge_verdict,
        judge_reasoning=result.judge_reasoning,
        failure_type=result.failure_type,
        duration_ms=result.duration_ms,
        turn_count=result.turn_count,
        tool_calls=result.tool_calls,
        error_message=result.error_message,
        error_type=result.error_type,
        grounding_result=grounding_resp,
        judge_criteria=result.judge_criteria,
        criteria_verdicts=result.criteria_verdicts,
        prompt=result.prompt,
        agent_response=result.raw_response,
        presentation_tool_calls=[
            {"tool_name": ptc.tool_name, "arguments": ptc.arguments}
            for ptc in (result.presentation_tool_calls or [])
        ],
        security_target=result.security_target,
        security_category=result.security_category,
        turns_survived=result.turns_survived,
        resistance_score=result.resistance_score,
    )


@router.get("/{run_id}/widget-html/{testrail_id}/{iteration}")
async def get_widget_html(run_id: str, testrail_id: int, iteration: int):
    """Render all visualization tool calls for a scenario as a single HTML page.

    Used by the annotation panel to display charts/tables/KPIs inline inside
    an iframe without requiring the annotator to switch to the Dashboard tab.
    """
    test_run = await app_state.get_run(run_id)
    if not test_run:
        raise HTTPException(status_code=404, detail="Test run not found")

    result = test_run.results.get(f"{testrail_id}_{iteration}")
    if not result:
        raise HTTPException(status_code=404, detail="Scenario result not found")

    if not _WIDGET_RENDERER_AVAILABLE:
        raise HTTPException(status_code=500, detail="Widget renderer not available")

    presentation_tool_calls = result.presentation_tool_calls or []
    if not presentation_tool_calls:
        raise HTTPException(status_code=404, detail="No visualization tool calls for this scenario")

    # Collect all rendered fragments and determine if any chart needs Chart.js
    fragments = []
    needs_chartjs = False
    for ptc in presentation_tool_calls:
        tool_name = ptc.tool_name
        # arguments is always a JSON string on PresentationToolCall, but guard
        # against legacy dict values from pre-typed DB rows.
        raw_args = ptc.arguments
        arguments_json = raw_args if isinstance(raw_args, str) else json.dumps(raw_args)
        fragment = render_widget(tool_name, arguments_json)
        if fragment:
            if detect_widget_tool(tool_name) == "chart":
                needs_chartjs = True
            fragments.append(fragment)

    if not fragments:
        raise HTTPException(status_code=404, detail="No renderable visualization tool calls")

    chartjs_script = _get_chartjs_inline() if needs_chartjs else ""
    body = "\n".join(fragments)

    # Inline script that reports the page's rendered height to the parent frame
    # via postMessage. Works across any origin — no contentDocument access needed.
    # ResizeObserver handles async Chart.js canvas renders; the 300ms setTimeout
    # is a belt-and-suspenders fallback for any post-load reflows.
    resize_script = (
        "<script>"
        "(function(){"
        "  function send(){"
        "    window.parent.postMessage({"
        "      type:'agentlens-widget-resize',"
        "      height:document.body.scrollHeight"
        "    },'*');"
        "  }"
        "  window.addEventListener('load',function(){send();setTimeout(send,300);});"
        "  if(window.ResizeObserver){"
        "    new ResizeObserver(send).observe(document.body);"
        "  }"
        "})();"
        "</script>"
    )

    html = (
        "<!DOCTYPE html>"
        "<html lang='en'>"
        "<head>"
        "<meta charset='UTF-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1.0'>"
        f"{chartjs_script}"
        "<style>"
        "* { margin: 0; padding: 0; box-sizing: border-box; }"
        f"body {{ font-family: {_FONT_FAMILY}; background: {_MD3_SURFACE_LIGHT}; "
        f"color: {_MD3_ON_SURFACE}; padding: 16px; display: flex; flex-direction: column; gap: 16px; }}"
        "</style>"
        "</head>"
        "<body>"
        f"{body}"
        f"{resize_script}"
        "</body>"
        "</html>"
    )

    # CSP: permit only inline scripts/styles (Chart.js is bundled inline).
    # Blocks all network requests from the embedded page, neutralising any
    # XSS risk from unescaped tool call arguments.
    csp = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline';"

    return Response(
        content=html,
        media_type="text/html",
        headers={"Content-Security-Policy": csp},
    )
