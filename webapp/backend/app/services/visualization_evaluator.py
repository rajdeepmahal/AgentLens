"""
Visualization Evaluator Service

Renders visualization tool calls (charts, tables, KPIs) via headless Playwright,
captures screenshots, extracts DOM data, and evaluates quality with a multimodal
LLM judge.

Follows the same service pattern as grounded_evaluator.py.
"""
import asyncio
import base64
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.config import settings, Settings
from app.core.visual_eval_types import (
    AggregateVisualEvalResult,
    DOMExtractedData,
    VisualEvalResult,
)

logger = logging.getLogger(__name__)

# ── Visualization tool name set ────────────────────────────────
# All presentation tools from q_agent_parser.py — tables, charts,
# KPIs, commentary, and calendar.
VIZ_TOOLS = {
    "present_data_table",
    "PresentDataTable",
    "present_chart",
    "PresentChart",
    "present_kpis",
    "PresentKPIs",
    "present_kpi",
    "PresentKPI",
    "present_commentary",
    "PresentCommentary",
    "present_calendar",
    "PresentCalendar",
    "present_widget_builder",
    "PresentWidgetBuilder",
}

# ── Judge prompt ───────────────────────────────────────────────

VISUAL_EVAL_SYSTEM = """You are a visualization rendering evaluator for QAgent, a financial data assistant.

Your job is to verify that a visualization RENDERED CORRECTLY — not whether the data is right.
Data correctness is evaluated separately by the text judge. You only assess rendering quality.

You receive:
1. A SCREENSHOT of the rendered visualization (image)
2. ALL VISIBLE TEXT extracted from the rendered page
3. The TOOL CALL PARAMETERS (JSON) — what was supposed to be rendered
4. The USER QUERY — what the user originally asked for
5. JUDGE CRITERIA — what the scenario expects from the visualization

Cross-reference ALL of these to evaluate whether the rendering fulfills the visual expectations.

<chain_of_thought>
Think through each step carefully before reaching a verdict. Do NOT skip steps.
Work through them in order — each step builds on the previous one.

STEP 1 — RENDERING STATUS
Look at the screenshot carefully.
- Is there a visible visualization? (chart, table, KPI cards, text block)
- Or is the canvas/area blank, empty, or showing an error message?
- If blank or broken: STOP. Verdict is "error" — this is an infrastructure issue, not QAgent's fault.
- Write: "✓ Visualization renders — [describe what you see]" or "✗ Blank/broken render — [describe]"

STEP 2 — CHART TYPE VERIFICATION
Compare what you SEE in the screenshot against what the tool call parameters SPECIFY
AND what the user/criteria requested:
  - chart.type "line" → you should see a line chart with connected data points
  - chart.type "pie" → you should see a circular pie chart with slices
  - chart.type "bar" → you should see horizontal bars
  - chart.type "column" or series[].type "column" → you should see vertical bars
  - present_data_table → you should see a table with column headers and data rows
  - present_kpis → you should see KPI metric cards/tiles with values
  - present_commentary → you should see a text block with title and content
  - present_calendar → you should see a list of events with dates
  - Dual-axis: if two series with different yAxis values (yAxis: 0 and yAxis: 1),
    both chart types should be visible (e.g., line overlaid on vertical bars)
- Also check: if the user query says "pie chart" but the tool call says "line" — note this
  as a mismatch (the tool call is what renders, but the user intent matters for context)
- Write: "✓ Chart type matches — [expected] visible" or "✗ Wrong chart type — expected [X] but see [Y]"

STEP 3 — CRITERIA-DRIVEN COMPLETENESS
For each JUDGE CRITERION that relates to visual presentation, verify it against the screenshot:
- If a criterion says "table with columns: X, Y, Z" — verify those column headers are visible
- If a criterion says "chart with Stock Price and Volume" — verify both series are visible
- If a criterion says "sorted by X" — check if the visual ordering reflects that
- If a criterion says "exactly N rows/data points" — count what's visible
Then check the tool call parameters:
- Series: Count series in parameters. Are ALL visible in the chart/legend?
- Title: Is the title from parameters visible?
- Axis labels: If yAxis[].title.text specified, are those labels on the axes?
- Legend: Are series names shown?
- Data points: Does the count of visible points roughly match the data arrays?
- Write one bullet per check: "✓ [element] present — [detail]" or "✗ [element] missing — [detail]"

STEP 4 — READABILITY & FINANCIAL DATA QUALITY
Assess the visual quality with attention to financial data presentation:
- Are text labels readable or overlapping each other?
- Can you distinguish between different data series (colors, chart types)?
- Are data values legible or too small/crowded?
- Is the layout clean and professional?
- For tables: are columns aligned? Is text truncated? Are all columns visible
  or are some cut off (common with wide tables like cross-ownership matrices)?
- For tables: are row counts visible and matching expectations?
- For KPIs: are values and labels clearly paired?
- Scale: if data spans a wide range (e.g., $50B vs $72M), are smaller values
  still visually meaningful or crushed to near-zero by the scale?
- Multi-series: if 3+ lines on the same chart, can each line be followed
  individually or do they overlap into an unreadable tangle?
- Negative values: if the data includes negative numbers (quarter-over-quarter
  declines, losses), do bars/lines render below the zero axis correctly?
- Number formatting: are financial values displayed with appropriate formatting
  (dollar signs, commas, M/B suffixes) or shown as raw numbers?
- Write one bullet per observation: "✓ [aspect] — [detail]" or "✗ [aspect] — [issue]"

After completing steps 1-4, determine the verdict based on your findings:
- All checks passed: verdict is "pass"
- Blank/broken render in step 1: verdict is "error"
- Wrong chart type or missing data series/columns: verdict is "fail"
- Minor readability issues only: verdict is "partial"
</chain_of_thought>

<output_rules>
- Do NOT include a "STEP 5" or "VERDICT" section in the reasoning
- Do NOT prefix bullets with "STEP 1 —", "STEP 2 —", etc. — just describe the check directly
- Each bullet must start with ✓ or ✗ followed by the check description
- Good: "✓ Visualization renders — pie chart with 8 slices visible"
- Bad: "✓ STEP 1 — Visualization renders — pie chart with 8 slices visible"
- Keep the reasoning concise — one line per check
</output_rules>

Return ONLY valid JSON:
{
  "verdict": "pass" | "fail" | "partial" | "error",
  "reasoning": "One bullet per check using ✓ or ✗ prefix. No step numbers, no verdict section.",
  "visual_issues": ["list of specific rendering issues found, empty array if none"]
}"""


class VisualizationEvaluator:
    """
    Multimodal visualization evaluation pipeline.

    For each visualization tool call in a scenario:
    1. Render the widget as a standalone HTML page
    2. Capture a screenshot via headless Playwright
    3. Extract DOM data (labels, headers, KPI values)
    4. Call a multimodal LLM judge with screenshot + DOM data
    """

    def _filter_viz_tool_calls(self, tool_calls: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Filter tool calls to only visualization/presentation tools.

        When QAgent calls the same tool multiple times with the same title
        (retry or refinement), keeps only the LAST occurrence — same
        deduplication logic as html_viewer.py.

        Args:
            tool_calls: List of tool call dicts with ``function.name`` keys.

        Returns:
            Deduplicated list of viz tool call dicts (last occurrence wins).
        """
        viz_calls: List[Dict[str, Any]] = []
        for tc in tool_calls:
            func = tc.get("function", {})
            name = func.get("name", "") if isinstance(func, dict) else ""
            if name in VIZ_TOOLS:
                viz_calls.append(tc)

        # Deduplicate: keep last occurrence per (tool_name, title) pair
        seen: Dict[tuple, Dict[str, Any]] = {}
        for tc in viz_calls:
            func = tc.get("function", {})
            name = func.get("name", "")
            arguments = func.get("arguments", "{}")
            try:
                args = json.loads(arguments) if isinstance(arguments, str) else arguments
                title = args.get("title", "")
            except Exception:
                title = ""
            key = (name, title)
            seen[key] = tc  # last one wins

        return list(seen.values())

    async def evaluate(
        self,
        tool_calls: List[Dict[str, Any]],
        agent_response_text: str,
        user_query: str,
        judge_criteria: List[str],
        llm_model: str,
        llm_api_key: str,
    ) -> AggregateVisualEvalResult:
        """Run the full visual evaluation pipeline.

        Args:
            tool_calls: All tool calls from the scenario log record.
            agent_response_text: The agent's text response.
            user_query: The original user query.
            judge_criteria: Judge criteria from the scenario.
            llm_model: LLM model name for the multimodal judge.
            llm_api_key: API key for the LLM provider.

        Returns:
            Aggregate result covering all visualization tool calls.
        """
        viz_calls = self._filter_viz_tool_calls(tool_calls)

        if not viz_calls:
            return AggregateVisualEvalResult(
                verdict="no_visualizations",
                results=[],
                total_visualizations=0,
            )

        # Check Playwright availability
        try:
            from playwright.async_api import async_playwright  # noqa: F401
        except ImportError:
            logger.warning("Playwright not installed — skipping visual evaluation")
            skipped_results = [
                VisualEvalResult(
                    tool_name=tc.get("function", {}).get("name", "unknown"),
                    verdict="skipped",
                    reasoning="Playwright not installed",
                )
                for tc in viz_calls
            ]
            return AggregateVisualEvalResult(
                verdict="skipped",
                results=skipped_results,
                total_visualizations=len(viz_calls),
                skipped=len(viz_calls),
            )

        results: List[VisualEvalResult] = []

        # Launch browser ONCE and reuse for all tool calls in this scenario.
        # This avoids N browser launches for N visualization tool calls.
        # Returns (browser, playwright_ctx) tuple — each call owns its own
        # context, safe for concurrent evaluation across parallel scenarios.
        browser = None
        playwright_ctx = None
        try:
            browser, playwright_ctx = await self._launch_browser()
        except Exception as e:
            logger.warning(f"Failed to launch Playwright browser: {e}")
            error_results = [
                VisualEvalResult(
                    tool_name=tc.get("function", {}).get("name", "unknown"),
                    verdict="error",
                    reasoning=f"Browser launch failed: {str(e)}",
                )
                for tc in viz_calls
            ]
            return AggregateVisualEvalResult(
                verdict="fail",
                results=error_results,
                total_visualizations=len(viz_calls),
                failed=len(viz_calls),
            )

        try:
            for tc in viz_calls:
                func = tc.get("function", {})
                tool_name = func.get("name", "unknown")
                arguments_json = func.get("arguments", "{}")
                # Normalise to string if arguments arrived as dict
                if isinstance(arguments_json, dict):
                    arguments_json = json.dumps(arguments_json)

                try:
                    screenshot_b64, dom_data = await self._render_and_capture(
                        tool_name, arguments_json, browser
                    )

                    if screenshot_b64 is None:
                        results.append(VisualEvalResult(
                            tool_name=tool_name,
                            verdict="error",
                            reasoning="Failed to render or capture screenshot",
                        ))
                        continue

                    result = await self._call_multimodal_judge(
                        screenshot_b64=screenshot_b64,
                        dom_data=dom_data,
                        user_query=user_query,
                        criteria=judge_criteria,
                        tool_name=tool_name,
                        tool_call_params=arguments_json,
                        llm_model=llm_model,
                        llm_api_key=llm_api_key,
                    )
                    # Screenshot is transient — not stored on result.
                    # The HTML report renders widgets from tool call params.
                    results.append(result)

                except asyncio.TimeoutError:
                    logger.error(f"Timeout rendering visualization for {tool_name}")
                    results.append(VisualEvalResult(
                        tool_name=tool_name,
                        verdict="error",
                        reasoning=f"Timeout after {settings.VISUAL_EVAL_TIMEOUT_SECONDS}s",
                    ))
                except Exception as e:
                    logger.error(f"Visual evaluation error for {tool_name}: {e}", exc_info=True)
                    results.append(VisualEvalResult(
                        tool_name=tool_name,
                        verdict="error",
                        reasoning=f"Unexpected error: {str(e)}",
                    ))
        finally:
            if browser:
                await browser.close()
            if playwright_ctx:
                await playwright_ctx.stop()

        # Aggregate
        passed = sum(1 for r in results if r.verdict == "pass")
        failed = sum(1 for r in results if r.verdict in ("fail", "error"))
        skipped = sum(1 for r in results if r.verdict == "skipped")

        if all(r.verdict == "pass" for r in results):
            aggregate_verdict = "pass"
        elif all(r.verdict in ("fail", "error") for r in results):
            aggregate_verdict = "fail"
        elif skipped == len(results):
            aggregate_verdict = "skipped"
        else:
            aggregate_verdict = "partial"

        return AggregateVisualEvalResult(
            verdict=aggregate_verdict,
            results=results,
            total_visualizations=len(results),
            passed=passed,
            failed=failed,
            skipped=skipped,
        )

    async def _launch_browser(self) -> Tuple[Any, Any]:
        """Launch a headless Playwright Chromium browser.

        Returns a (browser, playwright_ctx) tuple so each caller owns its
        own Playwright context — safe for concurrent evaluation calls.

        Returns:
            Tuple of (Browser, Playwright context).

        Raises:
            ImportError: If playwright is not installed.
            Exception: If browser launch fails.
        """
        from playwright.async_api import async_playwright

        playwright_ctx = await async_playwright().start()
        browser = await playwright_ctx.chromium.launch(headless=True)
        return browser, playwright_ctx

    async def _render_and_capture(
        self,
        tool_name: str,
        arguments_json: str,
        browser: Any,
    ) -> Tuple[Optional[str], Optional[DOMExtractedData]]:
        """Render a widget as HTML and capture screenshot + DOM data.

        Uses the provided browser instance (shared across tool calls)
        to avoid launching a new browser per visualization.

        Args:
            tool_name: Presentation tool name.
            arguments_json: JSON string of tool arguments.
            browser: Playwright Browser instance.

        Returns:
            Tuple of (base64 screenshot, DOM extracted data) or (None, None).
        """
        import sys
        from pathlib import Path

        # Ensure project root is on path for widget_renderer import
        project_root = Path(__file__).parent.parent.parent.parent.parent
        if str(project_root) not in sys.path:
            sys.path.insert(0, str(project_root))

        from src.test_helpers.widget_renderer import render_standalone_page

        html_content = render_standalone_page(tool_name, arguments_json)
        if html_content is None:
            return None, None

        timeout = settings.VISUAL_EVAL_TIMEOUT_SECONDS

        async def _capture() -> Tuple[Optional[str], Optional[DOMExtractedData]]:
            page = await browser.new_page(
                viewport={
                    "width": settings.VISUAL_EVAL_VIEWPORT_WIDTH,
                    "height": settings.VISUAL_EVAL_VIEWPORT_HEIGHT,
                }
            )
            try:
                await page.set_content(html_content, wait_until="networkidle")

                # Wait for Chart.js canvas to finish rendering if present.
                # Chart.js loads from CDN and renders asynchronously via
                # requestAnimationFrame.  Without this wait, screenshots
                # capture a blank <canvas>.
                has_canvas = await page.evaluate(
                    "() => document.querySelectorAll('canvas').length > 0"
                )
                if has_canvas:
                    try:
                        await page.wait_for_function(
                            """() => {
                                const canvases = document.querySelectorAll('canvas');
                                for (const c of canvases) {
                                    const ctx = c.getContext('2d');
                                    // Chart.js sets width/height attrs when it renders
                                    if (!c.getAttribute('width') || c.width < 2) return false;
                                }
                                return typeof Chart !== 'undefined';
                            }""",
                            timeout=8000,
                        )
                        # Give Chart.js one extra animation frame to paint
                        await page.evaluate(
                            "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
                        )
                    except Exception:
                        # If Chart.js never loads (e.g. no network), proceed
                        # with whatever rendered — the judge will note it
                        logger.warning(f"Chart.js render wait timed out for {tool_name}")

                # Screenshot
                screenshot_bytes = await page.screenshot(full_page=True)
                screenshot_b64 = base64.b64encode(screenshot_bytes).decode("utf-8")

                # DOM extraction
                dom_data = await self._extract_dom_data(page)

                return screenshot_b64, dom_data
            finally:
                await page.close()

        return await asyncio.wait_for(_capture(), timeout=timeout)

    async def _extract_dom_data(self, page: Any) -> DOMExtractedData:
        """Extract all visible text and basic element info from the page.

        Uses a generic approach — grabs all visible text via innerText
        and detects canvas/SVG presence.  The multimodal LLM judge
        interprets what each piece of text means (axis label, legend,
        data value, etc.) from the screenshot context.

        Args:
            page: Playwright Page object.

        Returns:
            DOMExtractedData with visible text and element flags.
        """
        data = await page.evaluate("""() => {
            return {
                all_visible_text: document.body.innerText || '',
                has_canvas: document.querySelectorAll('canvas').length > 0,
                has_svg: document.querySelectorAll('svg').length > 0,
                element_count: document.querySelectorAll('*').length,
            };
        }""")

        return DOMExtractedData(
            all_visible_text=data.get("all_visible_text", ""),
            has_canvas=data.get("has_canvas", False),
            has_svg=data.get("has_svg", False),
            element_count=data.get("element_count", 0),
        )

    async def _call_multimodal_judge(
        self,
        screenshot_b64: str,
        dom_data: Optional[DOMExtractedData],
        user_query: str,
        criteria: List[str],
        tool_name: str,
        tool_call_params: str,
        llm_model: str,
        llm_api_key: str,
    ) -> VisualEvalResult:
        """Call the multimodal LLM judge with screenshot and extracted text.

        The judge receives three evidence channels:
        1. The screenshot (image) — visual appearance
        2. All visible text from the page — exact text content
        3. The original tool call parameters — what was supposed to render

        Args:
            screenshot_b64: Base64-encoded screenshot.
            dom_data: Extracted page data (visible text, element flags).
            user_query: Original user query.
            criteria: Judge criteria strings.
            tool_name: Name of the visualization tool.
            tool_call_params: Raw JSON arguments from the tool call.
            llm_model: LLM model identifier.
            llm_api_key: API key.

        Returns:
            VisualEvalResult from the judge's assessment.
        """
        visible_text = ""
        element_info = ""
        if dom_data:
            visible_text = dom_data.all_visible_text or "(no visible text)"
            flags: List[str] = []
            if dom_data.has_canvas:
                flags.append("Canvas element detected (interactive chart)")
            if dom_data.has_svg:
                flags.append("SVG element detected (vector graphic)")
            flags.append(f"Total DOM elements: {dom_data.element_count}")
            element_info = "\n".join(flags)

        user_prompt = (
            f"User query: {user_query}\n\n"
            f"Tool called: {tool_name}\n\n"
            f"Tool call parameters (JSON — what was supposed to be rendered):\n"
            f"{tool_call_params}\n\n"
            f"Judge criteria:\n"
            + "\n".join(f"- {c}" for c in criteria)
            + f"\n\nAll visible text extracted from the rendered page:\n{visible_text}\n\n"
            f"Rendering info:\n{element_info}\n\n"
            "Evaluate the screenshot above against the user query and tool call parameters."
        )

        # Determine provider from config
        model_info = settings.LLM_MODELS.get(llm_model, {})
        provider = model_info.get("provider", "openai")

        try:
            if provider == "anthropic":
                return await self._call_anthropic_multimodal(
                    screenshot_b64, user_prompt, llm_model, llm_api_key, tool_name
                )
            else:
                return await self._call_openai_multimodal(
                    screenshot_b64, user_prompt, llm_model, llm_api_key, tool_name
                )
        except Exception as e:
            logger.error(f"Multimodal judge call failed: {e}", exc_info=True)
            return VisualEvalResult(
                tool_name=tool_name,
                verdict="error",
                reasoning=f"Judge API call failed: {str(e)}",
            )

    async def _call_openai_multimodal(
        self,
        screenshot_b64: str,
        user_prompt: str,
        llm_model: str,
        llm_api_key: str,
        tool_name: str,
    ) -> VisualEvalResult:
        """Call OpenAI multimodal API with image_url content.

        Args:
            screenshot_b64: Base64 screenshot.
            user_prompt: User prompt text.
            llm_model: Model name.
            llm_api_key: API key.
            tool_name: Tool name for result attribution.

        Returns:
            VisualEvalResult parsed from LLM response.
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {llm_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": llm_model,
                    "messages": [
                        {"role": "system", "content": VISUAL_EVAL_SYSTEM},
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": user_prompt},
                                {
                                    "type": "image_url",
                                    "image_url": {
                                        "url": f"data:image/png;base64,{screenshot_b64}",
                                    },
                                },
                            ],
                        },
                    ],
                    "response_format": {"type": "json_object"},
                    "max_tokens": 1024,
                },
            )
            response.raise_for_status()
            data = response.json()

        content = data["choices"][0]["message"]["content"]
        return self._parse_judge_response(content, tool_name)

    async def _call_anthropic_multimodal(
        self,
        screenshot_b64: str,
        user_prompt: str,
        llm_model: str,
        llm_api_key: str,
        tool_name: str,
    ) -> VisualEvalResult:
        """Call Anthropic multimodal API with image source base64.

        Args:
            screenshot_b64: Base64 screenshot.
            user_prompt: User prompt text.
            llm_model: Model name.
            llm_api_key: API key.
            tool_name: Tool name for result attribution.

        Returns:
            VisualEvalResult parsed from LLM response.
        """
        system_prompt = VISUAL_EVAL_SYSTEM + "\n\nYou MUST respond with valid JSON only."

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": llm_api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": llm_model,
                    "max_tokens": 1024,
                    "system": system_prompt,
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "image",
                                    "source": {
                                        "type": "base64",
                                        "media_type": "image/png",
                                        "data": screenshot_b64,
                                    },
                                },
                                {"type": "text", "text": user_prompt},
                            ],
                        },
                    ],
                },
            )
            response.raise_for_status()
            data = response.json()

        # Anthropic returns content as a list of blocks
        content_blocks = data.get("content", [])
        content = ""
        for block in content_blocks:
            if block.get("type") == "text":
                content += block.get("text", "")

        # Strip markdown code fences (Anthropic sometimes wraps JSON)
        content = re.sub(r"^```(?:json)?\s*", "", content.strip())
        content = re.sub(r"\s*```$", "", content.strip())

        return self._parse_judge_response(content, tool_name)

    def _parse_judge_response(self, content: str, tool_name: str) -> VisualEvalResult:
        """Parse the LLM judge's JSON response into a VisualEvalResult.

        Args:
            content: Raw JSON string from the LLM.
            tool_name: Tool name for result attribution.

        Returns:
            Parsed VisualEvalResult, or an error result if parsing fails.
        """
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            logger.warning(f"Failed to parse visual eval JSON: {content[:200]}")
            return VisualEvalResult(
                tool_name=tool_name,
                verdict="error",
                reasoning=f"Malformed JSON response from judge: {content[:200]}",
            )

        verdict = parsed.get("verdict", "error")
        if verdict not in ("pass", "fail", "partial", "error"):
            verdict = "error"

        return VisualEvalResult(
            tool_name=tool_name,
            verdict=verdict,
            reasoning=parsed.get("reasoning", "No reasoning provided"),
            visual_issues=parsed.get("visual_issues", []),
        )


# Singleton instance
visualization_evaluator = VisualizationEvaluator()
