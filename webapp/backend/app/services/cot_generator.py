"""
Chain-of-Thought (CoT) Evaluation Step Generator

Generates detailed evaluation sub-steps for judge criteria using an LLM,
inspired by the G-Eval framework (EMNLP 2023). When Deep Eval mode is
enabled, these sub-steps are injected into the judge system prompt to
improve evaluation accuracy and consistency.
"""
import json
import logging
import re
from typing import Dict, List

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

COT_SYSTEM_PROMPT = """You are an expert evaluation designer for AI agent assessment in the investor relations (IR) domain.

Given a list of judge criteria, generate 3-5 specific evaluation sub-steps for EACH criterion. These sub-steps will guide a judge LLM in determining whether the criterion is met.

Each sub-step must:
- Be concrete and actionable (what specifically to check in the agent's response)
- Reference observable evidence (text content, numerical values, tool call parameters)
- Clarify what constitutes PASS vs FAIL for that sub-check

Respond with a JSON object mapping each criterion index (as a string) to its sub-steps array:
{"0": ["Step 1: ...", "Step 2: ..."], "1": ["Step 1: ...", "Step 2: ..."], ...}"""


async def generate_cot_steps(
    criteria: List[str],
    llm_api_key: str,
    llm_model: str,
) -> Dict[str, List[str]]:
    """Generate evaluation sub-steps for a list of criteria.

    Returns a dict mapping criterion text -> list of evaluation sub-steps.
    On failure, returns an empty dict (graceful degradation).
    """
    if not criteria:
        return {}

    model_info = settings.LLM_MODELS.get(llm_model)
    if not model_info:
        logger.warning(f"Unknown model for CoT generation: {llm_model}")
        return {}

    provider = model_info["provider"]

    # Build user message with all criteria numbered
    criteria_lines = [f"{i}. {c}" for i, c in enumerate(criteria)]
    user_message = "Generate evaluation sub-steps for each criterion:\n\n" + "\n".join(criteria_lines)

    try:
        if provider == "openai":
            raw = await _call_openai(llm_api_key, llm_model, COT_SYSTEM_PROMPT, user_message)
        else:
            raw = await _call_anthropic(llm_api_key, llm_model, COT_SYSTEM_PROMPT, user_message)

        logger.info(f"CoT generator raw response (first 500 chars): {raw[:500] if raw else '(empty)'}")
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("Response is not a dict")

        # Map index-based response back to criterion text
        result: Dict[str, List[str]] = {}
        for i, criterion in enumerate(criteria):
            steps = parsed.get(str(i), [])
            if isinstance(steps, list) and steps:
                result[criterion] = [str(s) for s in steps[:5]]

        logger.info(f"Generated CoT steps for {len(result)}/{len(criteria)} criteria")
        return result

    except httpx.HTTPStatusError as e:
        logger.warning(f"CoT generation LLM API error: {e.response.status_code}")
        return {}
    except (json.JSONDecodeError, ValueError, KeyError) as e:
        logger.warning(f"Failed to parse CoT generation response: {e}")
        return {}
    except Exception as e:
        logger.warning(f"CoT generation error: {e}")
        return {}


async def _call_openai(api_key: str, model: str, system: str, user: str) -> str:
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "response_format": {"type": "json_object"},
                "temperature": 0.4,
            },
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


async def _call_anthropic(api_key: str, model: str, system: str, user: str) -> str:
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": model,
                "max_tokens": 2048,
                "system": system + "\n\nYou MUST respond with valid JSON only.",
                "messages": [{"role": "user", "content": user}],
                "temperature": 0.4,
            },
        )
        resp.raise_for_status()
        content = resp.json()["content"][0]["text"]
        # Strip markdown code fences if present
        if "```" in content:
            match = re.search(r"```(?:json)?\s*(.*?)```", content, re.DOTALL)
            if match:
                content = match.group(1).strip()
        return content
