"""
Suggest Criteria API Router

Uses an LLM to suggest judge criteria for a given prompt.
"""
import json
import logging
from typing import List

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.config import settings

logger = logging.getLogger(__name__)

router = APIRouter()

SYSTEM_PROMPT = """You are an expert in investor relations (IR) and financial communications. You specialize in evaluating AI agents that answer IR-domain questions — earnings, revenue, guidance, SEC filings, stock performance, dividends, shareholder meetings, analyst consensus, and corporate governance.

Given a user prompt that will be sent to QAgent (an IR-specialist AI), suggest 5-8 judge criteria to evaluate the agent's response.

Each criterion MUST:
- Start with "Q must" (always use this exact prefix, never "QAgent must", "Response must", or any other format)
- Be specific and measurable
- Be grounded in IR domain expectations (e.g., correct financial figures, proper fiscal period references, accurate ticker/company identification, appropriate sourcing of SEC filings or earnings transcripts)
- Reference the specific company/ticker when user context is provided (e.g., "Q must report Apple's revenue" not "Q must report the company's revenue")

Respond with a JSON object: {"criteria": ["Q must ...", "Q must ...", ...]}"""


class SuggestCriteriaRequest(BaseModel):
    prompt: str = Field(..., min_length=5, max_length=10000)
    llm_model: str = Field(default="gpt-4o-mini")
    llm_api_key: str = Field(..., min_length=1)
    existing_criteria: List[str] = Field(default_factory=list)
    organization_name: str = Field(default="")
    symbol: str = Field(default="")
    exchange: str = Field(default="")


class SuggestCriteriaResponse(BaseModel):
    criteria: List[str]


@router.post("", response_model=SuggestCriteriaResponse)
async def suggest_criteria(req: SuggestCriteriaRequest) -> SuggestCriteriaResponse:
    """Suggest judge criteria for a given prompt using an LLM."""
    model_info = settings.LLM_MODELS.get(req.llm_model)
    if not model_info:
        raise HTTPException(status_code=400, detail=f"Unknown model: {req.llm_model}")

    provider = model_info["provider"]
    existing = [c for c in req.existing_criteria if c.strip()]

    # Build user context from org config (same fields the judge system prompt uses)
    context_parts = []
    if req.organization_name:
        context_parts.append(f"Organization: {req.organization_name}")
    if req.symbol:
        context_parts.append(f"Ticker: {req.symbol}")
    if req.exchange:
        context_parts.append(f"Exchange: {req.exchange}")

    user_message = f"Prompt: {req.prompt}"
    if context_parts:
        user_message += "\n\nUser context (the organization QAgent is configured for):\n" + "\n".join(context_parts)
    if existing:
        user_message += "\n\nThe following criteria already exist — do NOT suggest these or anything semantically similar:\n" + "\n".join(f"- {c}" for c in existing)

    try:
        if provider == "openai":
            raw = await _call_openai(req.llm_api_key, req.llm_model, SYSTEM_PROMPT, user_message)
        else:
            raw = await _call_anthropic(req.llm_api_key, req.llm_model, SYSTEM_PROMPT, user_message)

        parsed = json.loads(raw)
        criteria = parsed.get("criteria", [])
        if not isinstance(criteria, list):
            raise ValueError("criteria is not a list")
        return SuggestCriteriaResponse(criteria=[str(c) for c in criteria[:8]])

    except httpx.HTTPStatusError as e:
        logger.warning(f"LLM API error: {e.response.status_code}")
        raise HTTPException(status_code=502, detail="LLM API returned an error")
    except (json.JSONDecodeError, ValueError, KeyError) as e:
        logger.warning(f"Failed to parse LLM response: {e}")
        raise HTTPException(status_code=502, detail="Could not parse LLM suggestions")
    except Exception as e:
        logger.warning(f"Suggest criteria error: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate suggestions")


async def _call_openai(api_key: str, model: str, system: str, user: str) -> str:
    async with httpx.AsyncClient(timeout=30) as client:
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
                "temperature": 0.7,
            },
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


async def _call_anthropic(api_key: str, model: str, system: str, user: str) -> str:
    async with httpx.AsyncClient(timeout=30) as client:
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
                "system": system + "\n\nYou MUST respond with valid JSON only.",
                "messages": [{"role": "user", "content": user}],
                "temperature": 0.7,
            },
        )
        resp.raise_for_status()
        content = resp.json()["content"][0]["text"]
        # Strip markdown code fences if present
        if "```" in content:
            import re
            match = re.search(r"```(?:json)?\s*(.*?)```", content, re.DOTALL)
            if match:
                content = match.group(1).strip()
        return content
