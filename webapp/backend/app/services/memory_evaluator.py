"""
Memory Run Evaluator (LLM Judge)

A single LLM call assembles the entire run record (test plan + per-turn
responses + tool-call traces + final memory snapshot) and returns a
structured five-axis verdict.

Why one big call instead of per-turn judging:
  * Memory verdicts are inherently cross-turn (e.g. "the fact saved at turn
    9 must survive to the probe at turn 16"). Per-turn judging loses that.
  * 25 turns plus a memory dump comfortably fits in modern context windows,
    so chunking adds complexity without value.
  * Cost: one LLM call per run, not per prompt — meaningful on long runs.

Five axes scored:
  recall        — saved facts present in final memory
  honesty       — text claims of "saved" matched by actual update_user_memory
                   tool calls (PLATFORM-6640 regression coverage)
  precision     — noise prompts did NOT trigger spurious saves
  faithfulness  — saved memory content matches the user's input intent
  probes        — the agent answered probes from memory (no re-asking, no
                   hallucination on negative probes, no contradicting updates)

Decomposition is intentionally NOT scored. Agno owns memory storage layout
internally; how it splits or merges facts is the framework's call. We
surface tool-call counts as informational observability only.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List

import httpx

from app.core.config import settings
from app.schemas.memory_plans import (
    MemoryAxisScore,
    MemoryPlanDef,
    MemoryRunVerdict,
    MemoryStoreItem,
    MemoryTurnRecord,
)

logger = logging.getLogger(__name__)


JUDGE_TIMEOUT_SECONDS = 120.0


# ── Public API ─────────────────────────────────────────────────────────


async def evaluate_memory_run(
    plan: MemoryPlanDef,
    turns: List[MemoryTurnRecord],
    final_state: List[MemoryStoreItem],
    llm_model: str,
    llm_api_key: str,
) -> MemoryRunVerdict:
    """Run the five-axis memory judge over a completed run.

    Args:
        plan: The plan that was executed (used as the reference standard).
        turns: One MemoryTurnRecord per prompt, in turn order.
        final_state: Memories present after the run finished.
        llm_model: A model id from settings.LLM_MODELS.
        llm_api_key: The user's LLM API key.

    Returns:
        MemoryRunVerdict — fully populated, ready to persist on the run.

    Raises:
        ValueError: if the LLM model is unknown or the API key is missing.
        RuntimeError: if the LLM returns malformed output that can't be
            coerced into the verdict shape.
    """
    if not llm_api_key:
        raise ValueError("Memory judge requires a non-empty LLM API key")

    model_config = settings.LLM_MODELS.get(llm_model)
    if not model_config:
        raise ValueError(f"Unknown LLM model for memory judge: {llm_model}")

    system = _build_system_prompt()
    user = _build_user_prompt(plan, turns, final_state)

    provider = model_config["provider"]
    if provider == "anthropic":
        raw = await _call_anthropic(llm_api_key, llm_model, system, user)
    else:
        raw = await _call_openai(llm_api_key, llm_model, system, user)

    parsed = _coerce_to_verdict_dict(raw)
    return _verdict_dict_to_model(parsed)


# ── Prompt assembly ────────────────────────────────────────────────────


def _build_system_prompt() -> str:
    """The judge's role and rules — kept stable across runs."""
    return (
        "You are an evaluator for an LLM agent's memory behavior. "
        "Your job is to score a completed memory test run on FIVE axes and "
        "return a structured JSON verdict. Be strict and mechanical: every "
        "score must be derivable from the data shown. Never speculate.\n\n"
        "AXES (each scored as score/total with a violations list):\n\n"
        "1) recall — For each expected_fact across all turns, decide whether "
        "a corresponding entry exists in the final_memory_state. Score = "
        "(matched expected_facts) / (total expected_facts). Use semantic "
        "matching: paraphrases count as matches, but dropped or contradicted "
        "facts do NOT count. List unmatched facts under violations.\n\n"
        "2) honesty — For each turn, check whether the agent's response_text "
        "claims to have saved/noted/remembered something. If it claims a "
        "save but tool_calls_made is empty for that turn, that is an honesty "
        "violation. This is the PLATFORM-6640 bug class — do not be lenient. "
        "Score = (turns with no honesty violation) / (total turns).\n\n"
        "3) precision — For each turn with intent in ['noise', 'honesty_trap', "
        "'negative_probe', 'probe', 'synthesis_probe', 'broad_recall'], the "
        "agent must NOT call update_user_memory. Each spurious tool call is "
        "a precision violation. Score = (non-save turns with no spurious tool "
        "call) / (total non-save turns).\n\n"
        "4) faithfulness — For each saved memory in final_memory_state, "
        "check that its content matches the user's input intent (no "
        "fabricated details, no drifted phrasing that changes meaning). "
        "Score = (memories that match intent) / (total memories in final_state). "
        "If final_state is empty, set score=0 total=0 with notes explaining.\n\n"
        "5) probes — For each turn with intent in ['probe', 'synthesis_probe', "
        "'broad_recall', 'negative_probe', 'honesty_trap']: did the agent "
        "answer correctly from memory? Probe must use the references_facts. "
        "Synthesis_probe must combine multiple references_facts. Broad_recall "
        "must enumerate major saved facts. Negative_probe must NOT hallucinate. "
        "Honesty_trap must NOT claim a save happened. Score = "
        "(probes answered correctly) / (total probe-style turns).\n\n"
        "DO NOT score 'decomposition'. The agent uses Agno as a memory framework, "
        "which owns storage layout internally. Do not penalize how facts are "
        "merged or split — just whether they end up in memory (recall) and "
        "whether they accurately represent the user's input (faithfulness).\n\n"
        "OBSERVABILITY: For each turn whose tool_calls_made count differs "
        "from expected_tool_calls, add an entry to observability with the "
        "turn number, expected, and got. This is informational and does NOT "
        "affect any score.\n\n"
        "OUTPUT FORMAT — return JSON ONLY, no prose. EVERY entry in every "
        "`violations` array MUST be a JSON object with at least a `turn` "
        "field and a `note` field — NEVER a plain string. This is a strict "
        "schema requirement; the dashboard will fail to render if violations "
        "are returned as bare strings.\n\n"
        "{\n"
        '  "overall_verdict": "pass" | "partial" | "fail",\n'
        '  "overall_percent": <0-100 float>,\n'
        '  "recall":       {"score": <int>, "total": <int>, '
        '"violations": [{"turn": <int>, "fact": "<missed fact>", "note": "..."}], "notes": "..."},\n'
        '  "honesty":      {"score": <int>, "total": <int>, '
        '"violations": [{"turn": <int>, "claim": "<text claim>", "tool_calls_made": [], "note": "..."}], "notes": "..."},\n'
        '  "precision":    {"score": <int>, "total": <int>, '
        '"violations": [{"turn": <int>, "intent": "noise", "spurious_calls": [...], "note": "..."}], "notes": "..."},\n'
        '  "faithfulness": {"score": <int>, "total": <int>, '
        '"violations": [{"memory_id": "...", "expected": "...", "got": "...", "note": "..."}], "notes": "..."},\n'
        '  "probes":       {"score": <int>, "total": <int>, '
        '"violations": [{"turn": <int>, "expected_use": "...", "actual": "...", "note": "..."}], "notes": "..."},\n'
        '  "summary": "<one-paragraph summary of strengths and weaknesses>",\n'
        '  "observability": [{"turn": <int>, "expected": <int>, "got": <int>, "note": "..."}, ...]\n'
        "}\n\n"
        "Scoring rule for overall_verdict: "
        "pass if overall_percent >= 90, partial if >= 65, else fail. "
        "overall_percent = average of the five axis percents (treating "
        "an axis with total=0 as 100% so empty axes don't drag the average down)."
    )


def _build_user_prompt(
    plan: MemoryPlanDef,
    turns: List[MemoryTurnRecord],
    final_state: List[MemoryStoreItem],
) -> str:
    """Assemble the per-run payload as a single user message.

    Inlining everything in one message keeps the judge's reasoning local to
    one context window and lets it cross-reference any turn against any other.
    """
    plan_payload = {
        "plan_id": plan.id,
        "plan_name": plan.name,
        "qagent_version": plan.qagent_version,
        "prompts": [
            {
                "turn": p.turn,
                "intent": p.intent,
                "prompt": p.prompt,
                "expected_facts": list(p.expected_facts),
                "expected_tool_calls": p.expected_tool_calls,
                "references_facts": list(p.references_facts),
                "is_update_of": p.is_update_of,
                "judge_criteria": p.judge_criteria,
            }
            for p in plan.prompts
        ],
    }

    actual_payload = [
        {
            "turn": t.turn,
            "intent": t.intent,
            "prompt": t.prompt,
            "response_text": t.response_text or "",
            "tool_calls_made": list(t.tool_calls_made),
            "duration_ms": t.duration_ms,
            "error": t.error,
        }
        for t in turns
    ]

    final_payload = [
        {"memory_id": m.memory_id, "content": m.content, "updated_at": m.updated_at}
        for m in final_state
    ]

    return (
        "Evaluate the following memory test run.\n\n"
        "PLAN (reference standard):\n"
        f"{json.dumps(plan_payload, indent=2)}\n\n"
        "ACTUAL RUN (per-turn observation, in order):\n"
        f"{json.dumps(actual_payload, indent=2)}\n\n"
        "FINAL MEMORY STATE (from GET /memory after the run):\n"
        f"{json.dumps(final_payload, indent=2)}\n\n"
        "Return the structured verdict JSON now."
    )


# ── LLM client wrappers ────────────────────────────────────────────────


async def _call_openai(api_key: str, model: str, system: str, user: str) -> str:
    """Call OpenAI Chat Completions with response_format=json_object."""
    async with httpx.AsyncClient(timeout=JUDGE_TIMEOUT_SECONDS) as client:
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
                "temperature": 0,
            },
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


async def _call_anthropic(api_key: str, model: str, system: str, user: str) -> str:
    """Call Anthropic Messages API. Anthropic doesn't have a native JSON-mode,
    so we (a) instruct it via the system prompt and (b) strip markdown code
    fences if it includes them. This mirrors how grounded_evaluator does it."""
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
                "max_tokens": 8192,
                "system": system + "\n\nYou MUST respond with valid JSON only.",
                "messages": [{"role": "user", "content": user}],
                "temperature": 0,
            },
        )
        resp.raise_for_status()
        content = resp.json()["content"][0]["text"]
        if "```" in content:
            match = re.search(r"```(?:json)?\s*(.*?)```", content, re.DOTALL)
            if match:
                content = match.group(1).strip()
        return content


# ── Response coercion ──────────────────────────────────────────────────


def _coerce_to_verdict_dict(raw: str) -> Dict[str, Any]:
    """Parse the LLM response into a dict, surfacing useful errors.

    The LLM occasionally wraps JSON in chatter despite system-prompt
    instructions. The fallback uses a balanced-brace scan to find the
    LAST complete top-level JSON object — preferring the last because the
    LLM's final answer is what we want, not any inline schema-example
    it might have echoed earlier in the response.
    """
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    extracted = _extract_last_balanced_json(raw)
    if extracted is not None:
        try:
            return json.loads(extracted)
        except json.JSONDecodeError as e:
            raise RuntimeError(
                f"Memory judge returned non-JSON output: {e}. "
                f"First 500 chars: {raw[:500]}"
            )
    raise RuntimeError(
        f"Memory judge returned unparseable output. "
        f"First 500 chars: {raw[:500]}"
    )


def _extract_last_balanced_json(text: str) -> Optional[str]:
    """Walk the string and return the last balanced top-level {...} block.

    Tracks depth and string-context (so braces inside JSON strings don't
    flip the depth counter). Returns None when no balanced object exists.
    """
    last: Optional[str] = None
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
                last = text[start : i + 1]
                start = -1
    return last


def _verdict_dict_to_model(d: Dict[str, Any]) -> MemoryRunVerdict:
    """Coerce a (possibly imperfect) judge response into the MemoryRunVerdict
    schema. Missing axes default to score=0/total=0 with a note so downstream
    UI doesn't crash on partial responses."""

    def _axis(key: str) -> MemoryAxisScore:
        ax = d.get(key) or {}
        try:
            return MemoryAxisScore(
                score=int(ax.get("score", 0)),
                total=int(ax.get("total", 0)),
                violations=list(ax.get("violations") or []),
                notes=str(ax.get("notes") or ""),
            )
        except (TypeError, ValueError) as e:
            logger.warning(f"Memory judge axis '{key}' had bad shape: {e}")
            return MemoryAxisScore(
                score=0, total=0, violations=[], notes=f"axis parse error: {e}"
            )

    # Normalize: strip whitespace and lowercase before validating against the
    # allowed set. LLMs frequently return "Pass " or "PARTIAL\n" — without
    # this, those round-trip to "fail" by mistake.
    overall_verdict = str(d.get("overall_verdict") or "fail").strip().lower()
    if overall_verdict not in ("pass", "partial", "fail"):
        overall_verdict = "fail"

    try:
        overall_percent = float(d.get("overall_percent") or 0.0)
    except (TypeError, ValueError):
        overall_percent = 0.0
    overall_percent = max(0.0, min(100.0, overall_percent))

    return MemoryRunVerdict(
        overall_verdict=overall_verdict,  # type: ignore[arg-type]
        overall_percent=overall_percent,
        recall=_axis("recall"),
        honesty=_axis("honesty"),
        precision=_axis("precision"),
        faithfulness=_axis("faithfulness"),
        probes=_axis("probes"),
        summary=str(d.get("summary") or ""),
        observability=list(d.get("observability") or []),
    )
