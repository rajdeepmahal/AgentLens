"""
Post-processing normalizer for judge reasoning output.

Reformats raw free-form reasoning into a structured format that both
the HTML viewer (formatReasoning JS) and the webapp (JudgeReasoning.tsx)
can reliably parse into numbered sections, bullet points, and badges.

On by default. Opt-out via NORMALIZE_REASONING=false env var.
Model configurable via NORMALIZER_MODEL env var (default: gpt-4o-mini).
"""

from __future__ import annotations

import logging
import os
from typing import List, Optional

import litellm

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gpt-4o-mini"  # fallback only — prefers the user's configured model

SYSTEM_PROMPT = """\
You are a formatting assistant. Rewrite the judge's reasoning into the exact structure below.
Do NOT change the meaning, add opinions, or invent facts. Only restructure the existing content.

CRITICAL: Every bullet in sections 1 AND 2 MUST start with ✓ or ✗. No exceptions. No plain bullets.

Output format (use exactly this structure):

1. RELEVANCE & COMPLETENESS
- ✓ Criterion text — short explanation (for criteria that passed)
- ✗ Criterion text — short explanation (for criteria that failed)

2. FAITHFULNESS
- ✓ Data point or claim — short explanation (for verified/traceable items)
- ✗ Data point or claim — short explanation (for inaccurate/flagged items)

3. VERDICT
PASS or FAIL — one-line summary
FAILURE_TYPE: OBJECTIVE or SUBJECTIVE (only include this line if the verdict is FAIL)

Example output:

1. RELEVANCE & COMPLETENESS
- ✓ QAgent must list peer companies — Retrieved 3 peer securities with names and symbols
- ✓ Completeness — All requested data fields provided

2. FAITHFULNESS
- ✓ Data traceable to get_peers tool response — Names and symbols match API output
- ✓ Dates match ISO timestamps from tool response — No fabrication detected
- ✗ Revenue figure does not match source — Agent stated $144M but tool returned $148M

3. VERDICT
PASS — QAgent fulfilled the request with accurate, traceable data

Rules:
- EVERY bullet in sections 1 and 2 MUST begin with ✓ or ✗ — never a plain bullet
- Each bullet must start with - (hyphen + space), then ✓ or ✗
- Section headers must be numbered (1. TITLE, 2. TITLE, 3. TITLE)
- Keep explanations concise
- If criteria lists are not provided, infer pass/fail from the reasoning text
- Do NOT add any title, heading, or preamble before section 1 (no "# FORMATTED ASSESSMENT", no "## Assessment", no introductory text)
- Start your response directly with "1. RELEVANCE & COMPLETENESS"
"""


async def normalize_reasoning(
    raw_reasoning: str,
    passed_criteria: Optional[List[str]] = None,
    failed_criteria: Optional[List[str]] = None,
    verdict: str = "success",
) -> str:
    """
    Reformat raw judge reasoning into a consistent numbered-section structure.

    Uses a cheap/fast LLM to restructure free-form prose into a format that
    both renderers (HTML viewer and webapp) can reliably parse.

    Falls back to raw reasoning unchanged if the LLM call fails.

    Args:
        raw_reasoning: The free-form reasoning text from the judge
        passed_criteria: List of criteria that passed (may be None)
        failed_criteria: List of criteria that failed (may be None)
        verdict: "success" or "failure"

    Returns:
        Formatted reasoning string, or the original raw_reasoning on error
    """
    if not raw_reasoning:
        return ""

    # Use the same model the user configured for judging.
    # SCENARIO_MODEL is set by test_executor before each run.
    # NORMALIZER_MODEL is an explicit override if someone wants a different model.
    model = os.getenv("NORMALIZER_MODEL") or os.getenv("SCENARIO_MODEL") or DEFAULT_MODEL

    # Build user message with context
    parts = [f"Raw reasoning:\n{raw_reasoning}"]
    if passed_criteria:
        parts.append(
            "\nPassed criteria:\n" + "\n".join(f"- {c}" for c in passed_criteria)
        )
    if failed_criteria:
        parts.append(
            "\nFailed criteria:\n" + "\n".join(f"- {c}" for c in failed_criteria)
        )
    parts.append(f"\nVerdict: {'PASS' if verdict == 'success' else 'FAIL'}")

    user_message = "\n".join(parts)

    try:
        response = await litellm.acompletion(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0,
            max_tokens=1024,
        )
        content = response.choices[0].message.content
        if content and content.strip():
            normalized = content.strip()
            # Strip any title/header the model may prepend before "1."
            # e.g., "# FORMATTED ASSESSMENT\n\n1. RELEVANCE..."
            idx = normalized.find("1. ")
            if idx > 0 and idx < 80:
                normalized = normalized[idx:]
            return normalized
        logger.warning("Normalizer returned empty content, falling back to raw reasoning")
        return raw_reasoning
    except Exception:
        logger.warning("Reasoning normalization failed, using raw reasoning", exc_info=True)
        return raw_reasoning
