"""
IR Chat LLM Judge Evaluator

Evaluates a single question-response pair against its pass_criteria list.
Each criterion is a "Q must ..." string; the response must satisfy ALL of
them to receive a "pass" verdict.

The judge is intentionally lightweight — one call per question, returning
only verdict + reasoning.  Concurrency is handled by the caller
(POST /api/ir-chat/evaluate runs all questions via asyncio.gather).
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List

import httpx

logger = logging.getLogger(__name__)

JUDGE_TIMEOUT_SECONDS = 60.0

_SYSTEM_PROMPT = (
    "You are a QA judge evaluating an IR Chat (investor-relations chatbot) response. "
    "You will be given a question, the chatbot's response, a list of pass criteria, "
    "and the expected behavior description.\n\n"
    "TASK: Decide whether the response satisfies ALL of the pass criteria.\n\n"
    "RULES:\n"
    "- Each criterion is written as 'Q must ...' — 'Q' refers to the chatbot response.\n"
    "- The response must satisfy EVERY criterion to receive a 'pass' verdict.\n"
    "- If the response is empty, an error message, or a refusal, verdict is 'fail'.\n"
    "- Be strict but fair. Semantic equivalence counts; exact wording does not.\n"
    "- Do NOT pass a response that hallucinates financial figures or fabricates sources.\n\n"
    "OUTPUT FORMAT — return JSON ONLY, no prose:\n"
    '{"verdict": "pass" | "fail", "reasoning": "<one paragraph explaining the decision>"}\n\n'
    "You MUST respond with valid JSON only."
)


async def evaluate_ir_chat_question(
    question: str,
    response: str,
    pass_criteria: List[str],
    expected_behavior: str,
    llm_model: str,
    llm_api_key: str,
) -> Dict[str, Any]:
    """Run the LLM judge for a single IR Chat question-response pair.

    Returns:
        {"verdict": "pass" | "fail", "reasoning": str}

    Raises:
        ValueError: if the model is unknown or api_key is missing.
        RuntimeError: if the LLM returns unparseable output.
    """
    if not llm_api_key:
        raise ValueError("IR Chat evaluator requires a non-empty LLM API key")

    from app.core.config import settings
    if llm_model not in settings.LLM_MODELS:
        raise ValueError(f"Unknown LLM model: {llm_model!r}. Must be one of: {list(settings.LLM_MODELS)}")

    user = _build_user_prompt(question, response, pass_criteria, expected_behavior)
    provider = "anthropic" if llm_model.startswith("claude") else "openai"

    if provider == "anthropic":
        raw = await _call_anthropic(llm_api_key, llm_model, user)
    else:
        raw = await _call_openai(llm_api_key, llm_model, user)

    return _coerce_to_verdict(raw)


# ── Prompt assembly ──────────────────────────────────────────────────────


def _build_user_prompt(
    question: str,
    response: str,
    pass_criteria: List[str],
    expected_behavior: str,
) -> str:
    criteria_text = "\n".join(f"  - {c}" for c in pass_criteria)
    return (
        f"QUESTION:\n{question}\n\n"
        f"EXPECTED BEHAVIOR:\n{expected_behavior}\n\n"
        f"PASS CRITERIA (ALL must be satisfied):\n{criteria_text}\n\n"
        f"CHATBOT RESPONSE:\n{response}\n\n"
        "Evaluate the response against ALL pass criteria and return the JSON verdict."
    )


# ── LLM client wrappers ──────────────────────────────────────────────────


async def _call_anthropic(api_key: str, model: str, user: str) -> str:
    async with httpx.AsyncClient(timeout=JUDGE_TIMEOUT_SECONDS) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": model,
                "max_tokens": 1024,
                "system": _SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": user}],
                "temperature": 0,
            },
        )
        if not resp.is_success:
            body = resp.text[:500]
            logger.error(f"Anthropic API error {resp.status_code} for model {model!r}: {body}")
            raise RuntimeError(f"Anthropic API {resp.status_code}: {body}")
        content = resp.json()["content"][0]["text"]
        if "```" in content:
            match = re.search(r"```(?:json)?\s*(.*?)```", content, re.DOTALL)
            if match:
                content = match.group(1).strip()
        return content


async def _call_openai(api_key: str, model: str, user: str) -> str:
    async with httpx.AsyncClient(timeout=JUDGE_TIMEOUT_SECONDS) as client:
        resp = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": user},
                ],
                "response_format": {"type": "json_object"},
                "temperature": 0,
            },
        )
        if not resp.is_success:
            body = resp.text[:500]
            logger.error(f"OpenAI API error {resp.status_code} for model {model!r}: {body}")
            raise RuntimeError(f"OpenAI API {resp.status_code}: {body}")
        return resp.json()["choices"][0]["message"]["content"]


# ── Response coercion ────────────────────────────────────────────────────


def _coerce_to_verdict(raw: str) -> Dict[str, Any]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        extracted = _extract_json_object(raw)
        if extracted is None:
            raise RuntimeError(
                f"IR Chat evaluator returned unparseable output. First 300 chars: {raw[:300]}"
            )
        try:
            data = json.loads(extracted)
        except json.JSONDecodeError as e:
            raise RuntimeError(f"IR Chat evaluator JSON parse failed: {e}. Raw: {raw[:300]}")

    verdict = str(data.get("verdict") or "fail").strip().lower()
    if verdict not in ("pass", "fail"):
        verdict = "fail"

    return {
        "verdict": verdict,
        "reasoning": str(data.get("reasoning") or ""),
    }


def _extract_json_object(text: str) -> str | None:
    """Return the last balanced top-level {...} block from text."""
    last = None
    depth = 0
    start = -1
    in_string = False
    escape = False

    for i, ch in enumerate(text):
        if escape:
            escape = False
            continue
        if ch == "\\" and in_string:
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            if depth == 0:
                continue
            depth -= 1
            if depth == 0 and start != -1:
                last = text[start: i + 1]
                start = -1
    return last
