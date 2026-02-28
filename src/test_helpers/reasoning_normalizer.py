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

DEFAULT_MODEL = "gpt-4o-mini"

SYSTEM_PROMPT = """\
You are a formatting assistant. Rewrite the judge's reasoning into the exact structure below.
Do NOT change the meaning, add opinions, or invent facts. Only restructure the existing content.

Output format (use exactly this structure):

1. RELEVANCE & COMPLETENESS
- ✓ Criterion text — short explanation (for criteria that passed)
- ✗ Criterion text — short explanation (for criteria that failed)

2. FAITHFULNESS
- Assessment of data accuracy vs sources
- Specific values verified or flagged

3. VERDICT
PASS or FAIL — one-line summary
FAILURE_TYPE: OBJECTIVE or SUBJECTIVE (only include this line if the verdict is FAIL)

Rules:
- Use ✓ for passed criteria and ✗ for failed criteria
- Each bullet must start with - (hyphen + space)
- Section headers must be numbered (1. TITLE, 2. TITLE, 3. TITLE)
- Keep explanations concise
- If criteria lists are not provided, infer pass/fail from the reasoning text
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

    model = os.getenv("NORMALIZER_MODEL", DEFAULT_MODEL)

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
            max_tokens=512,
        )
        content = response.choices[0].message.content
        if content and content.strip():
            return content.strip()
        logger.warning("Normalizer returned empty content, falling back to raw reasoning")
        return raw_reasoning
    except Exception:
        logger.warning("Reasoning normalization failed, using raw reasoning", exc_info=True)
        return raw_reasoning
