"""
Test Runs API Router

Handles test execution, status, and results.
"""
import csv
import io
import unicodedata
import uuid
from datetime import datetime
from typing import List

from fastapi import APIRouter, HTTPException, BackgroundTasks
from fastapi.responses import Response


def _safe_text(text: str) -> str:
    """Sanitize text for PDF output (Latin-1 safe for built-in Helvetica font)."""
    if not text:
        return ""
    replacements = {
        "\u2714": "Y", "\u2717": "X", "\u2713": "Y",
        "\u2192": "->", "\u2014": "-", "\u2013": "-",
        "\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'",
        "\u2022": "*", "\u2026": "...", "\u00d7": "x",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    text = unicodedata.normalize("NFKD", text)
    return text.encode("latin-1", errors="replace").decode("latin-1")

from app.core.config import settings
from app.core.state import app_state, TestRun, RunStatus
from app.schemas.runs import (
    StartTestRunRequest,
    TestRunResponse,
    TestRunDetailResponse,
    ScenarioResultResponse,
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
        "legacy",
    ]
    
    return {
        "environments": environments,
        "llm_models": llm_models,
        "q_agent_versions": q_agent_versions,
    }


@router.post("/start", response_model=TestRunResponse)
async def start_test_run(
    request: StartTestRunRequest,
    background_tasks: BackgroundTasks,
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
    
    # Validate required config fields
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
    
    # Get environment URLs
    environment = request.environment or "dev"
    env_urls = settings.ENV_URLS.get(environment, settings.ENV_URLS["dev"])
    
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
        "llm_model": request.llm_model or "gpt-4o-mini",
        "q_agent_version": request.q_agent_version,
        "stream_enabled": request.stream_enabled or False,
        "parallel_workers": request.parallel_workers or 3,
        "max_retries": request.max_retries or 0,
        "timeout_seconds": request.timeout_seconds or 300,
    }
    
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
        data_dictionary_file_id=request.data_dictionary_file_id,
        tolerance_value=request.tolerance_value or 1.0,
        tolerance_mode=request.tolerance_mode or "percent",
        has_grounding=bool(request.ground_truth_file_id),
    )
    
    await app_state.add_run(test_run)
    
    # Start execution in background
    background_tasks.add_task(
        test_executor.execute_test_run,
        run_id=run_id,
        scenario_file_path=scenario_file.file_path,
        config=config_data,
        password=request.password,
        llm_api_key=request.llm_api_key,
        markers=request.markers,
        scenario_ids=request.scenario_ids,
        ground_truth_file_id=request.ground_truth_file_id,
        data_dictionary_file_id=request.data_dictionary_file_id,
        tolerance_value=request.tolerance_value or 1.0,
        tolerance_mode=request.tolerance_mode or "percent",
        run_count=request.run_count or 1,
        file_attachment_id=request.file_attachment_id,
    )

    return _run_to_response(test_run)


@router.get("/", response_model=List[TestRunResponse])
async def list_test_runs(
    limit: int = 20,
    offset: int = 0,
):
    """List all test runs, most recent first."""
    runs = await app_state.list_runs(limit=limit + offset)
    
    # Apply offset
    runs = runs[offset:offset + limit]
    
    return [_run_to_response(r) for r in runs]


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
    
    return TestRunDetailResponse(
        run=_run_to_response(test_run),
        results=results,
    )


@router.get("/{run_id}/status", response_model=TestRunResponse)
async def get_test_run_status(run_id: str):
    """Get current status of a test run (for polling)."""
    test_run = await app_state.get_run(run_id)
    
    if not test_run:
        raise HTTPException(status_code=404, detail="Test run not found")
    
    return _run_to_response(test_run)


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
    """
    test_run = await app_state.get_run(run_id)

    if not test_run:
        raise HTTPException(status_code=404, detail="Test run not found")

    if test_run.status not in [RunStatus.COMPLETED, RunStatus.FAILED]:
        raise HTTPException(
            status_code=400,
            detail="CSV export not available. Run must be completed first."
        )

    output = io.StringIO()
    writer = csv.writer(output)

    headers = [
        "Scenario ID", "Iteration", "Scenario Name", "Status",
        "Tools Called", "Tool Errors", "Judge Reasoning",
        "Grounding Verdict", "Grounding Claims", "E2E Latency (ms)",
    ]
    writer.writerow(headers)

    for result in sorted(
        test_run.results.values(),
        key=lambda r: (r.testrail_id, r.iteration),
    ):
        gr = result.grounding_result
        grounding_claims = ""
        if gr:
            grounding_claims = f"{gr.passed_claims}/{gr.total_claims}"
        writer.writerow([
            result.testrail_id,
            result.iteration,
            result.scenario_name,
            result.status.value,
            ", ".join(result.tool_calls) if result.tool_calls else "",
            result.error_message or "",
            result.judge_reasoning or "",
            gr.verdict if gr else "",
            grounding_claims,
            result.duration_ms or "",
        ])

    csv_content = output.getvalue()
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=test-run-{run_id}.csv"
        },
    )


@router.get("/{run_id}/export/pdf")
async def export_test_run_pdf(run_id: str):
    """
    Export test run results as PDF.

    Returns a downloadable PDF with summary, scenario table, and detail pages.
    """
    from fpdf import FPDF

    test_run = await app_state.get_run(run_id)

    if not test_run:
        raise HTTPException(status_code=404, detail="Test run not found")

    if test_run.status not in [RunStatus.COMPLETED, RunStatus.FAILED]:
        raise HTTPException(
            status_code=400,
            detail="PDF export not available. Run must be completed first."
        )

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)

    # ── Page 1: Summary ──────────────────────────────────────
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(0, 12, "Test Run Results", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    pdf.set_font("Helvetica", "", 11)
    total_executed = test_run.passed + test_run.failed + test_run.needs_review + test_run.skipped
    pass_rate = (
        f"{test_run.passed / total_executed * 100:.1f}%"
        if total_executed > 0 else "N/A"
    )
    meta_lines = [
        f"Environment: {test_run.environment}",
        f"LLM Model: {test_run.llm_model}",
        f"Started: {test_run.started_at.strftime('%Y-%m-%d %H:%M:%S') if test_run.started_at else 'N/A'}",
        f"Duration: {test_run.duration_seconds:.1f}s" if test_run.duration_seconds else "Duration: N/A",
        "",
        f"Total Scenarios: {test_run.total_scenarios}",
        f"Passed: {test_run.passed}",
        f"Failed: {test_run.failed}",
        f"Needs Review: {test_run.needs_review}",
        f"Skipped: {test_run.skipped}",
        f"Pass Rate: {pass_rate}",
    ]
    for line in meta_lines:
        pdf.cell(0, 7, line, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(6)

    # ── Scenario Table ────────────────────────────────────────
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 10, "Scenario Results", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    col_widths = [18, 62, 22, 24, 22, 28, 20]
    table_headers = ["ID", "Name", "Status", "Verdict", "Duration", "Failure Type", "Grounding"]

    status_colors = {
        "passed": (34, 139, 34),
        "failed": (220, 20, 20),
        "needs_review": (218, 165, 32),
        "error": (220, 20, 20),
        "skipped": (128, 128, 128),
    }

    def draw_table_header():
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_fill_color(240, 240, 240)
        for w, h in zip(col_widths, table_headers):
            pdf.cell(w, 7, h, border=1, fill=True)
        pdf.ln()

    draw_table_header()
    pdf.set_font("Helvetica", "", 7)

    sorted_results = sorted(
        test_run.results.values(),
        key=lambda r: (r.testrail_id, r.iteration),
    )

    for result in sorted_results:
        if pdf.get_y() > 265:
            pdf.add_page()
            draw_table_header()
            pdf.set_font("Helvetica", "", 7)

        status_val = result.status.value
        r, g, b = status_colors.get(status_val, (0, 0, 0))

        name = result.scenario_name
        if len(name) > 38:
            name = name[:35] + "..."

        duration_str = f"{result.duration_ms}ms" if result.duration_ms else ""
        grounding_str = ""
        if result.grounding_result:
            gr = result.grounding_result
            grounding_str = f"{gr.passed_claims}/{gr.total_claims}"

        pdf.cell(col_widths[0], 6, str(result.testrail_id), border=1)
        pdf.cell(col_widths[1], 6, _safe_text(name), border=1)
        pdf.set_text_color(r, g, b)
        pdf.cell(col_widths[2], 6, status_val, border=1)
        pdf.set_text_color(0, 0, 0)
        pdf.cell(col_widths[3], 6, _safe_text(result.judge_verdict or ""), border=1)
        pdf.cell(col_widths[4], 6, duration_str, border=1)
        pdf.cell(col_widths[5], 6, _safe_text(result.failure_type or ""), border=1)
        pdf.cell(col_widths[6], 6, grounding_str, border=1)
        pdf.ln()

    # ── Appendix: Detail pages for failed/needs_review ────────
    detail_results = [
        r for r in sorted_results
        if r.status.value in ("failed", "needs_review", "error")
    ]

    if detail_results:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 16)
        pdf.cell(0, 10, "Appendix: Scenario Details", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

        for result in detail_results:
            if pdf.get_y() > 230:
                pdf.add_page()

            pdf.set_font("Helvetica", "B", 11)
            pdf.cell(
                0, 8,
                _safe_text(f"[{result.testrail_id}] {result.scenario_name}"),
                new_x="LMARGIN", new_y="NEXT",
            )

            pdf.set_font("Helvetica", "", 9)
            pdf.cell(0, 6, _safe_text(f"Status: {result.status.value}  |  Verdict: {result.judge_verdict or 'N/A'}"), new_x="LMARGIN", new_y="NEXT")

            if result.judge_reasoning:
                pdf.ln(2)
                pdf.set_font("Helvetica", "B", 9)
                pdf.cell(0, 6, "Judge Reasoning:", new_x="LMARGIN", new_y="NEXT")
                pdf.set_font("Helvetica", "", 8)
                pdf.multi_cell(0, 5, _safe_text(result.judge_reasoning))

            if result.tool_calls:
                pdf.ln(2)
                pdf.set_font("Helvetica", "B", 9)
                pdf.cell(0, 6, "Tool Calls:", new_x="LMARGIN", new_y="NEXT")
                pdf.set_font("Helvetica", "", 8)
                pdf.multi_cell(0, 5, _safe_text(", ".join(result.tool_calls)))

            if result.error_message:
                pdf.ln(2)
                pdf.set_font("Helvetica", "B", 9)
                pdf.cell(0, 6, "Error:", new_x="LMARGIN", new_y="NEXT")
                pdf.set_font("Helvetica", "", 8)
                pdf.multi_cell(0, 5, _safe_text(result.error_message))

            if result.grounding_result and result.grounding_result.claims:
                pdf.ln(2)
                pdf.set_font("Helvetica", "B", 9)
                pdf.cell(0, 6, "Grounding Claims:", new_x="LMARGIN", new_y="NEXT")
                pdf.set_font("Helvetica", "", 7)
                claim_cols = [70, 35, 35, 20]
                pdf.set_fill_color(240, 240, 240)
                pdf.set_font("Helvetica", "B", 7)
                for w, h in zip(claim_cols, ["Claim", "Extracted", "GT Value", "Verdict"]):
                    pdf.cell(w, 6, h, border=1, fill=True)
                pdf.ln()
                pdf.set_font("Helvetica", "", 7)
                for claim in result.grounding_result.claims:
                    claim_text = claim.claim_text
                    if len(claim_text) > 42:
                        claim_text = claim_text[:39] + "..."
                    pdf.cell(claim_cols[0], 5, _safe_text(claim_text), border=1)
                    pdf.cell(claim_cols[1], 5, _safe_text(str(claim.extracted_value or "")), border=1)
                    pdf.cell(claim_cols[2], 5, _safe_text(str(claim.matched_gt_value or "")), border=1)
                    pdf.cell(claim_cols[3], 5, claim.verdict, border=1)
                    pdf.ln()

            pdf.ln(6)

    pdf_bytes = pdf.output()
    return Response(
        content=bytes(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=test-run-{run_id}.pdf"
        },
    )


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
    
    await app_state.delete_run(run_id)
    
    return {"message": "Test run deleted"}


def _run_to_response(run: TestRun) -> TestRunResponse:
    """Convert TestRun to response schema."""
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
        started_at=run.started_at.isoformat() if run.started_at else None,
        completed_at=run.completed_at.isoformat() if run.completed_at else None,
        duration_seconds=run.duration_seconds,
        created_at=run.created_at.isoformat(),
        has_grounding=run.has_grounding,
        grounding_passed=run.grounding_passed,
        grounding_failed=run.grounding_failed,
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
                    verdict=c.verdict,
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
    )
