"""
Grounded Evaluator Service

Verifies agent responses against ground truth data of ANY form:
  - Structured (tabular): numeric tolerance, exact string match
  - Unstructured (free-text): LLM-based semantic verification
  - Mixed: both pipelines

Claims are typed (numeric, categorical, date, boolean, list, text) and
compared with type-appropriate methods.
"""
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.state import GroundingClaimResult, GroundingResult

logger = logging.getLogger(__name__)

# ── Claim extraction prompt (content-type agnostic) ──────────

CLAIM_EXTRACTION_SYSTEM = """You are a precise fact-extraction assistant.
Your job is to extract ALL verifiable factual claims from the agent's response.

Claim types to extract:
  - "numeric": Numbers, percentages, currency amounts, ratios
  - "categorical": Named entities, categories, labels (e.g., "CEO is Tim Cook", "Headquarters in Cupertino")
  - "date": Dates, time periods (e.g., "Founded on April 1, 1976", "IPO in December 1980")
  - "boolean": Yes/no, true/false assertions (e.g., "The company is profitable")
  - "list": Ordered or unordered lists of items (e.g., "Top products: iPhone, Mac, iPad")
  - "text": Longer factual statements that don't fit other categories

Rules:
  - Extract EVERY distinct verifiable fact the agent states.
  - For numeric values: normalize shorthand ($10B → 10000000000, 75.15% → 75.15 with unit "%").
  - For categorical values: use the exact string value stated.
  - For dates: use ISO format when possible (YYYY-MM-DD), otherwise keep as stated.
  - For booleans: normalize to true/false.
  - For lists: return as JSON array of strings.
  - Set "attribute" to what the fact is about (e.g., "CEO", "Revenue", "Headquarters").
  - Set "period_context" if a time period is mentioned.
  - Set "quote" to the exact verbatim text from the response.
  - Do NOT extract meta-commentary, hedging, or opinions — only stated facts.
  - If there are NO verifiable claims, return {"claims": []}.

Return ONLY valid JSON:
{"claims": [
  {"claim_type": "numeric", "attribute": "Gross profit margin", "value": 75.15, "unit": "%", "period_context": "Q2 FY2025", "quote": "..."},
  {"claim_type": "categorical", "attribute": "CEO", "value": "Tim Cook", "unit": null, "period_context": null, "quote": "..."},
  {"claim_type": "date", "attribute": "IPO date", "value": "1980-12-12", "unit": null, "period_context": null, "quote": "..."},
  {"claim_type": "boolean", "attribute": "Is profitable", "value": true, "unit": null, "period_context": null, "quote": "..."},
  {"claim_type": "list", "attribute": "Top products", "value": ["iPhone", "Mac", "iPad"], "unit": null, "period_context": null, "quote": "..."}
]}"""

CLAIM_EXTRACTION_USER = """Extract all verifiable factual claims from this agent response.

User query: {user_query}

Agent response:
{agent_response}

{gt_context}"""

# ── Semantic verification prompt (for unstructured GT) ───────

SEMANTIC_VERIFY_SYSTEM = """You are a precise fact-checking assistant.
Given a claim from an agent and a reference ground truth document, determine
whether the claim is SUPPORTED by the ground truth.

Rules:
- "pass": The ground truth clearly supports this claim (values match, facts align).
- "fail": The ground truth clearly contradicts this claim (different value, wrong fact).
- "unmatched": The ground truth does not contain information about this claim.
- For numeric claims, allow minor rounding differences (e.g., 75.15% vs 75.1464% is acceptable).
- For categorical claims, match the substance not exact wording ("Tim Cook" matches "Timothy Donald Cook").
- For dates, match within reasonable precision (year matches if day isn't in GT).
- Be strict about factual accuracy but lenient about phrasing.

Return ONLY valid JSON:
{"verdict": "pass"|"fail"|"unmatched", "matched_gt_value": <the GT value if found, null otherwise>, "reasoning": "brief explanation"}"""


class GroundedEvaluator:
    """
    Content-type-agnostic grounding pipeline.

    For structured GT: extract claims → resolve to GT fields → type-aware compare.
    For unstructured GT: extract claims → LLM semantic verification against raw text.
    For mixed GT: try structured first, fall back to semantic for unmatched.
    """

    async def evaluate(
        self,
        agent_response: str,
        user_query: str,
        gt_rows: List[Dict[str, Any]],
        gt_columns: List[str],
        gt_raw_text: Optional[str],
        content_mode: str,
        synonym_map: Optional[Dict[str, List[str]]],
        tolerance: float,
        tolerance_mode: str,
        llm_model: str,
        llm_api_key: str,
    ) -> GroundingResult:
        """Run the full grounding evaluation pipeline."""

        # Detect GT format for structured data
        is_pivoted, metric_col, value_col = self._detect_gt_format(gt_columns)

        # Build metric name list for LLM context
        if is_pivoted and metric_col:
            gt_metric_names = sorted({
                str(row.get(metric_col, "")).strip()
                for row in gt_rows
                if row.get(metric_col) and str(row.get(metric_col, "")).strip()
            })
        elif gt_columns:
            gt_metric_names = gt_columns
        else:
            gt_metric_names = []

        # Build GT context for the extraction prompt
        gt_context_parts = []
        if gt_metric_names:
            sample = gt_metric_names[:30]
            gt_context_parts.append(
                "Ground truth fields/metrics: "
                + ", ".join(f'"{c}"' for c in sample)
                + (f" (+{len(gt_metric_names) - 30} more)" if len(gt_metric_names) > 30 else "")
            )
        if gt_raw_text and content_mode in ("unstructured", "mixed"):
            # Give a preview of the GT text so the LLM knows what domain we're in
            preview = gt_raw_text[:500]
            gt_context_parts.append(
                f"Ground truth document preview: \"{preview}{'...' if len(gt_raw_text) > 500 else ''}\""
            )
        if gt_context_parts:
            gt_context_parts.append(
                "When possible, use attribute names that align with the ground truth."
            )

        # Extract claims
        claims_raw = await self._extract_claims(
            agent_response, user_query, llm_model, llm_api_key,
            "\n".join(gt_context_parts),
        )

        if not claims_raw:
            return GroundingResult(verdict="no_claims")

        # Evaluate each claim
        claim_results: List[GroundingClaimResult] = []
        for claim in claims_raw:
            result = await self._evaluate_claim(
                claim=claim,
                gt_rows=gt_rows,
                gt_columns=gt_columns,
                gt_raw_text=gt_raw_text,
                content_mode=content_mode,
                synonym_map=synonym_map or {},
                tolerance=tolerance,
                tolerance_mode=tolerance_mode,
                is_pivoted=is_pivoted,
                metric_col=metric_col,
                value_col=value_col,
                llm_model=llm_model,
                llm_api_key=llm_api_key,
            )
            claim_results.append(result)

        # Aggregate
        passed = sum(1 for c in claim_results if c.verdict == "pass")
        failed = sum(1 for c in claim_results if c.verdict == "fail")
        unmatched = sum(1 for c in claim_results if c.verdict == "unmatched")
        total = len(claim_results)

        if failed > 0:
            verdict = "fail" if passed == 0 else "partial"
        elif passed > 0:
            verdict = "pass"
        elif unmatched > 0:
            verdict = "unmatched"
        else:
            verdict = "no_claims"

        return GroundingResult(
            verdict=verdict,
            claims=claim_results,
            total_claims=total,
            passed_claims=passed,
            failed_claims=failed,
            unmatched_claims=unmatched,
        )

    # ── Claim extraction ─────────────────────────────────────

    async def _extract_claims(
        self,
        agent_response: str,
        user_query: str,
        llm_model: str,
        llm_api_key: str,
        gt_context: str = "",
    ) -> List[Dict[str, Any]]:
        """Call LLM to extract typed, structured claims."""
        user_prompt = CLAIM_EXTRACTION_USER.format(
            user_query=user_query,
            agent_response=agent_response,
            gt_context=gt_context,
        )

        try:
            if "claude" in llm_model.lower():
                result = await self._call_anthropic(
                    llm_api_key, llm_model, CLAIM_EXTRACTION_SYSTEM, user_prompt
                )
            else:
                result = await self._call_openai(
                    llm_api_key, llm_model, CLAIM_EXTRACTION_SYSTEM, user_prompt
                )

            parsed = json.loads(result)
            return parsed.get("claims", [])

        except Exception as e:
            logger.error(f"Claim extraction failed: {e}")
            return []

    # ── Per-claim evaluation ─────────────────────────────────

    async def _evaluate_claim(
        self,
        claim: Dict[str, Any],
        gt_rows: List[Dict[str, Any]],
        gt_columns: List[str],
        gt_raw_text: Optional[str],
        content_mode: str,
        synonym_map: Dict[str, List[str]],
        tolerance: float,
        tolerance_mode: str,
        is_pivoted: bool,
        metric_col: Optional[str],
        value_col: Optional[str],
        llm_model: str,
        llm_api_key: str,
    ) -> GroundingClaimResult:
        """Evaluate a single claim using the appropriate method."""
        claim_type = claim.get("claim_type", "text")
        attribute = claim.get("attribute", "")
        extracted_value = claim.get("value")
        unit = claim.get("unit")
        period_context = claim.get("period_context")
        quote = claim.get("quote")

        # Build a readable claim_text
        claim_text = quote or f"{attribute}: {extracted_value}"
        if len(claim_text) > 200:
            claim_text = claim_text[:200] + "..."

        result = GroundingClaimResult(
            claim_text=claim_text,
            claim_type=claim_type,
            extracted_value=extracted_value,
            unit=unit,
            attribute=attribute,
            period_context=period_context,
            quote=quote,
        )

        if extracted_value is None:
            result.verdict = "unmatched"
            return result

        # Try structured verification first (if we have tabular GT)
        structured_done = False
        if content_mode in ("structured", "mixed") and gt_rows:
            structured_result = self._verify_structured(
                claim_type=claim_type,
                attribute=attribute,
                extracted_value=extracted_value,
                period_context=period_context,
                gt_rows=gt_rows,
                gt_columns=gt_columns,
                synonym_map=synonym_map,
                tolerance=tolerance,
                tolerance_mode=tolerance_mode,
                is_pivoted=is_pivoted,
                metric_col=metric_col,
                value_col=value_col,
            )
            if structured_result:
                result.matched_gt_value = structured_result["matched_gt_value"]
                result.verdict = structured_result["verdict"]
                result.match_method = structured_result["match_method"]
                result.delta = structured_result.get("delta")
                result.delta_percent = structured_result.get("delta_percent")
                structured_done = True

        # If structured didn't match (or we have unstructured GT), try semantic
        if not structured_done or (result.verdict == "unmatched" and content_mode in ("unstructured", "mixed")):
            if gt_raw_text:
                semantic_result = await self._verify_semantic(
                    claim=claim,
                    gt_raw_text=gt_raw_text,
                    llm_model=llm_model,
                    llm_api_key=llm_api_key,
                )
                if semantic_result:
                    result.matched_gt_value = semantic_result.get("matched_gt_value")
                    result.verdict = semantic_result["verdict"]
                    result.match_method = "semantic"

        return result

    # ── Structured verification ──────────────────────────────

    def _verify_structured(
        self,
        claim_type: str,
        attribute: str,
        extracted_value: Any,
        period_context: Optional[str],
        gt_rows: List[Dict[str, Any]],
        gt_columns: List[str],
        synonym_map: Dict[str, List[str]],
        tolerance: float,
        tolerance_mode: str,
        is_pivoted: bool,
        metric_col: Optional[str],
        value_col: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        """
        Verify a claim against structured (tabular) GT.
        Returns dict with verdict/matched_gt_value/match_method or None if not found.
        """
        if not attribute:
            return None

        # Resolve attribute name to GT column/metric
        if is_pivoted and metric_col:
            metric_values = list({
                str(row.get(metric_col, "")).strip()
                for row in gt_rows if row.get(metric_col)
            })
            resolved = self._resolve_synonym(attribute, synonym_map, metric_values)
        else:
            resolved = self._resolve_synonym(attribute, synonym_map, gt_columns)

        if not resolved:
            return None

        # Lookup the GT value
        gt_value_raw = self._lookup_ground_truth(
            resolved, period_context, gt_rows, is_pivoted, metric_col, value_col
        )

        if gt_value_raw is None:
            return None

        # Type-aware comparison
        if claim_type == "numeric":
            return self._compare_numeric(extracted_value, gt_value_raw, tolerance, tolerance_mode)
        elif claim_type == "boolean":
            return self._compare_boolean(extracted_value, gt_value_raw)
        elif claim_type == "date":
            return self._compare_date(extracted_value, gt_value_raw)
        elif claim_type == "list":
            return self._compare_list(extracted_value, gt_value_raw)
        else:
            # categorical, text — string comparison
            return self._compare_string(extracted_value, gt_value_raw)

    # ── Semantic verification (unstructured GT) ──────────────

    async def _verify_semantic(
        self,
        claim: Dict[str, Any],
        gt_raw_text: str,
        llm_model: str,
        llm_api_key: str,
    ) -> Optional[Dict[str, Any]]:
        """Verify a claim against unstructured GT text using LLM."""
        # Truncate GT text if too long (keep first + last portions for context)
        max_gt_len = 6000
        if len(gt_raw_text) > max_gt_len:
            half = max_gt_len // 2
            gt_text_trimmed = gt_raw_text[:half] + "\n\n[...middle truncated...]\n\n" + gt_raw_text[-half:]
        else:
            gt_text_trimmed = gt_raw_text

        user_prompt = (
            f"Claim to verify:\n"
            f"  Type: {claim.get('claim_type', 'text')}\n"
            f"  Attribute: {claim.get('attribute', 'N/A')}\n"
            f"  Value: {claim.get('value')}\n"
            f"  Quote: \"{claim.get('quote', 'N/A')}\"\n\n"
            f"Ground truth document:\n{gt_text_trimmed}"
        )

        try:
            if "claude" in llm_model.lower():
                raw = await self._call_anthropic(
                    llm_api_key, llm_model, SEMANTIC_VERIFY_SYSTEM, user_prompt
                )
            else:
                raw = await self._call_openai(
                    llm_api_key, llm_model, SEMANTIC_VERIFY_SYSTEM, user_prompt
                )

            parsed = json.loads(raw)
            verdict = parsed.get("verdict", "unmatched")
            if verdict not in ("pass", "fail", "unmatched"):
                verdict = "unmatched"

            return {
                "verdict": verdict,
                "matched_gt_value": parsed.get("matched_gt_value"),
            }

        except Exception as e:
            logger.error(f"Semantic verification failed: {e}")
            return None

    # ── Type-aware comparators ───────────────────────────────

    @staticmethod
    def _compare_numeric(
        extracted: Any, gt_raw: Any, tolerance: float, mode: str
    ) -> Optional[Dict[str, Any]]:
        """Compare numeric values with tolerance."""
        ext_float = GroundedEvaluator._to_float(extracted)
        gt_float = GroundedEvaluator._to_float(gt_raw)

        if ext_float is None or gt_float is None:
            return None

        delta = ext_float - gt_float
        delta_percent = None
        if gt_float != 0:
            delta_percent = (delta / abs(gt_float)) * 100

        if mode == "percent":
            passed = delta_percent is not None and abs(delta_percent) <= tolerance
        else:
            passed = abs(delta) <= tolerance

        return {
            "verdict": "pass" if passed else "fail",
            "matched_gt_value": gt_float,
            "match_method": "tolerance",
            "delta": round(delta, 6),
            "delta_percent": round(delta_percent, 4) if delta_percent is not None else None,
        }

    @staticmethod
    def _compare_string(extracted: Any, gt_raw: Any) -> Optional[Dict[str, Any]]:
        """Compare string/categorical values (case-insensitive, whitespace-normalized)."""
        ext_str = str(extracted).strip().lower()
        gt_str = str(gt_raw).strip().lower()

        if not ext_str or not gt_str:
            return None

        # Exact match
        if ext_str == gt_str:
            return {"verdict": "pass", "matched_gt_value": gt_raw, "match_method": "exact"}

        # Containment (one contains the other — handles "Tim Cook" vs "Timothy Donald Cook")
        if ext_str in gt_str or gt_str in ext_str:
            return {"verdict": "pass", "matched_gt_value": gt_raw, "match_method": "substring"}

        # Normalized comparison (remove punctuation, articles)
        ext_norm = re.sub(r'[^a-z0-9\s]', '', ext_str).strip()
        gt_norm = re.sub(r'[^a-z0-9\s]', '', gt_str).strip()
        if ext_norm == gt_norm:
            return {"verdict": "pass", "matched_gt_value": gt_raw, "match_method": "normalized"}

        return {"verdict": "fail", "matched_gt_value": gt_raw, "match_method": "exact"}

    @staticmethod
    def _compare_boolean(extracted: Any, gt_raw: Any) -> Optional[Dict[str, Any]]:
        """Compare boolean values."""
        truthy = {"true", "yes", "1", "y", "correct", "affirmative"}
        falsy = {"false", "no", "0", "n", "incorrect", "negative"}

        ext_str = str(extracted).strip().lower()
        gt_str = str(gt_raw).strip().lower()

        ext_bool = True if ext_str in truthy else False if ext_str in falsy else None
        gt_bool = True if gt_str in truthy else False if gt_str in falsy else None

        if ext_bool is None or gt_bool is None:
            return None

        passed = ext_bool == gt_bool
        return {
            "verdict": "pass" if passed else "fail",
            "matched_gt_value": gt_raw,
            "match_method": "boolean",
        }

    @staticmethod
    def _compare_date(extracted: Any, gt_raw: Any) -> Optional[Dict[str, Any]]:
        """Compare date values with flexible parsing."""
        from datetime import datetime

        def parse_date(val: Any) -> Optional[datetime]:
            s = str(val).strip()
            for fmt in (
                "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%B %d, %Y", "%b %d, %Y",
                "%Y", "%m/%Y", "%B %Y", "%b %Y", "%d %B %Y", "%d %b %Y",
                "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
            ):
                try:
                    return datetime.strptime(s, fmt)
                except ValueError:
                    continue
            return None

        ext_date = parse_date(extracted)
        gt_date = parse_date(gt_raw)

        if ext_date is None or gt_date is None:
            # Fall back to string comparison
            return GroundedEvaluator._compare_string(extracted, gt_raw)

        # Dates match if same day, or same month if day wasn't in one, or same year
        if ext_date.date() == gt_date.date():
            return {"verdict": "pass", "matched_gt_value": str(gt_raw), "match_method": "date_exact"}

        # Year+month match
        if ext_date.year == gt_date.year and ext_date.month == gt_date.month:
            return {"verdict": "pass", "matched_gt_value": str(gt_raw), "match_method": "date_month"}

        # Year match only
        if ext_date.year == gt_date.year:
            return {"verdict": "pass", "matched_gt_value": str(gt_raw), "match_method": "date_year"}

        return {"verdict": "fail", "matched_gt_value": str(gt_raw), "match_method": "date_exact"}

    @staticmethod
    def _compare_list(extracted: Any, gt_raw: Any) -> Optional[Dict[str, Any]]:
        """Compare list values (order-insensitive, element-level matching)."""
        # Normalize both to lists
        def to_list(val: Any) -> List[str]:
            if isinstance(val, list):
                return [str(v).strip().lower() for v in val]
            s = str(val).strip()
            # Try JSON parse
            try:
                parsed = json.loads(s)
                if isinstance(parsed, list):
                    return [str(v).strip().lower() for v in parsed]
            except (json.JSONDecodeError, TypeError):
                pass
            # Split on commas/semicolons
            return [p.strip().lower() for p in re.split(r'[,;]', s) if p.strip()]

        ext_list = to_list(extracted)
        gt_list = to_list(gt_raw)

        if not ext_list or not gt_list:
            return None

        ext_set = set(ext_list)
        gt_set = set(gt_list)

        if ext_set == gt_set:
            return {"verdict": "pass", "matched_gt_value": gt_raw, "match_method": "list_exact"}

        # Check if extracted is a subset (partial match counts as pass)
        if ext_set <= gt_set:
            return {"verdict": "pass", "matched_gt_value": gt_raw, "match_method": "list_subset"}

        # Check overlap
        overlap = ext_set & gt_set
        if len(overlap) / max(len(ext_set), len(gt_set)) > 0.5:
            return {"verdict": "pass", "matched_gt_value": gt_raw, "match_method": "list_overlap"}

        return {"verdict": "fail", "matched_gt_value": gt_raw, "match_method": "list_exact"}

    # ── LLM API calls ────────────────────────────────────────

    async def _call_openai(
        self, api_key: str, model: str, system: str, user: str
    ) -> str:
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
                    "temperature": 0,
                },
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]

    async def _call_anthropic(
        self, api_key: str, model: str, system: str, user: str
    ) -> str:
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
                    "max_tokens": 4096,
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

    # ── GT format detection ──────────────────────────────────

    _METRIC_NAME_KEYWORDS = {
        "metric", "indicator", "ratio", "kpi", "measure", "field",
        "parameter", "variable", "item", "attribute", "factor",
        "data_point", "datapoint", "stat", "statistic", "label",
    }
    _METRIC_VALUE_KEYWORDS = {
        "value", "val", "amount", "result", "score", "figure",
        "number", "data", "actual", "reported", "observed",
        "measurement", "reading", "output", "answer",
    }

    @staticmethod
    def _detect_gt_format(
        gt_columns: List[str],
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        """Detect pivoted (name+value columns) vs flat GT layout."""
        metric_col: Optional[str] = None
        value_col: Optional[str] = None

        for orig in gt_columns:
            normalized = orig.lower().replace(" ", "_").replace("-", "_")
            tokens = set(normalized.split("_"))

            if not metric_col:
                has_name_qual = tokens & {"name", "label", "description", "title", "key", "identifier"}
                has_metric_root = tokens & GroundedEvaluator._METRIC_NAME_KEYWORDS
                if has_metric_root and has_name_qual:
                    metric_col = orig
                    continue
                if normalized in GroundedEvaluator._METRIC_NAME_KEYWORDS:
                    metric_col = orig
                    continue

            if not value_col:
                has_value_qual = tokens & GroundedEvaluator._METRIC_VALUE_KEYWORDS
                has_metric_prefix = tokens & GroundedEvaluator._METRIC_NAME_KEYWORDS
                if has_metric_prefix and has_value_qual:
                    value_col = orig
                    continue
                if normalized in GroundedEvaluator._METRIC_VALUE_KEYWORDS:
                    value_col = orig
                    continue

        if metric_col and value_col:
            return True, metric_col, value_col
        return False, None, None

    # ── Synonym resolution ───────────────────────────────────

    @staticmethod
    def _normalize_metric_name(name: str) -> str:
        s = name.lower().strip()
        s = re.sub(r'\s*\([^)]*\)\s*$', '', s)
        s = s.rstrip('%$')
        s = re.sub(r'[_\-/]+', ' ', s)
        # Strip remaining punctuation (commas, periods, etc.)
        s = re.sub(r'[,.:;!?\'"]+', ' ', s)
        s = re.sub(r'\s+', ' ', s).strip()
        return s

    @staticmethod
    def _resolve_synonym(
        attribute: str,
        synonym_map: Dict[str, List[str]],
        gt_names: List[str],
    ) -> Optional[str]:
        """Resolve agent's attribute name to canonical GT column/value."""
        attr_norm = GroundedEvaluator._normalize_metric_name(attribute)

        # Exact
        for gt in gt_names:
            if gt.lower().strip() == attribute.lower().strip():
                return gt

        # Normalized
        for gt in gt_names:
            if GroundedEvaluator._normalize_metric_name(gt) == attr_norm:
                return gt

        # Dictionary
        resolved_canonical = None
        for canonical, synonyms in synonym_map.items():
            if GroundedEvaluator._normalize_metric_name(canonical) == attr_norm:
                resolved_canonical = canonical
                break
            for syn in synonyms:
                if GroundedEvaluator._normalize_metric_name(syn) == attr_norm:
                    resolved_canonical = canonical
                    break
            if resolved_canonical:
                break

        if resolved_canonical:
            # Try matching the canonical name against GT
            rc_norm = GroundedEvaluator._normalize_metric_name(resolved_canonical)
            for gt in gt_names:
                if GroundedEvaluator._normalize_metric_name(gt) == rc_norm:
                    return gt
            # Also try matching each synonym against GT names
            # (e.g. canonical "Net Profit Margin" with synonym "Net income margin"
            #  should match GT "Net Income Margin %")
            all_names = [resolved_canonical] + list(synonym_map.get(resolved_canonical, []))
            for name in all_names:
                name_norm = GroundedEvaluator._normalize_metric_name(name)
                for gt in gt_names:
                    gt_norm = GroundedEvaluator._normalize_metric_name(gt)
                    # Exact normalized
                    if name_norm == gt_norm:
                        return gt
                    # Substring containment
                    if name_norm and gt_norm:
                        if name_norm in gt_norm or gt_norm in name_norm:
                            return gt
                    # Token overlap: if >50% of meaningful tokens overlap
                    if name_norm and gt_norm:
                        name_tokens = set(name_norm.split())
                        gt_tokens = set(gt_norm.split())
                        # Remove very common filler words
                        stop = {"the", "a", "an", "of", "to", "and", "for", "in", "on", "is"}
                        name_tokens -= stop
                        gt_tokens -= stop
                        if name_tokens and gt_tokens:
                            overlap = name_tokens & gt_tokens
                            smaller = min(len(name_tokens), len(gt_tokens))
                            if smaller > 0 and len(overlap) / smaller >= 0.5:
                                return gt
            return resolved_canonical

        # Guarded fuzzy substring
        for gt in gt_names:
            gt_norm = GroundedEvaluator._normalize_metric_name(gt)
            if not gt_norm or not attr_norm:
                continue
            shorter = min(len(attr_norm), len(gt_norm))
            longer = max(len(attr_norm), len(gt_norm))
            if shorter == 0 or longer == 0:
                continue
            if shorter / longer < 0.6:
                continue
            if attr_norm in gt_norm or gt_norm in attr_norm:
                return gt

        return None

    # ── GT value lookup ──────────────────────────────────────

    @staticmethod
    def _lookup_ground_truth(
        resolved: str,
        period_context: Optional[str],
        gt_rows: List[Dict[str, Any]],
        is_pivoted: bool,
        metric_col: Optional[str],
        value_col: Optional[str],
    ) -> Optional[Any]:
        """Find ground truth value — returns raw value (any type)."""
        if is_pivoted and metric_col and value_col:
            for row in gt_rows:
                row_metric = str(row.get(metric_col, "")).strip()
                if row_metric.lower() == resolved.lower():
                    if period_context and not GroundedEvaluator._period_matches(row, period_context):
                        continue
                    return row.get(value_col)

            if period_context:
                for row in gt_rows:
                    row_metric = str(row.get(metric_col, "")).strip()
                    if row_metric.lower() == resolved.lower():
                        return row.get(value_col)
        else:
            for row in gt_rows:
                val = row.get(resolved)
                if val is not None:
                    return val
        return None

    _PERIOD_COL_KEYWORDS = {
        "year", "quarter", "period", "date", "fiscal", "fy", "fq",
        "month", "semester", "half", "ytd", "ttm", "ltm",
        "as_of", "reporting", "time", "interval", "term",
        "calendar", "cy", "cq", "annual", "quarterly",
    }

    @staticmethod
    def _period_matches(row: Dict[str, Any], period_context: str) -> bool:
        period_lower = period_context.lower().strip()
        if not period_lower:
            return False

        for col, val in row.items():
            col_norm = col.lower().replace("-", "_").replace(" ", "_")
            col_tokens = set(col_norm.split("_"))
            if not col_tokens & GroundedEvaluator._PERIOD_COL_KEYWORDS:
                continue

            val_str = str(val).lower().strip()
            if not val_str or val_str in ("nan", "none"):
                continue

            if val_str in period_lower or period_lower in val_str:
                return True

            period_years = set(re.findall(r'\b(19|20)\d{2}\b', period_lower))
            val_years = set(re.findall(r'\b(19|20)\d{2}\b', val_str))
            if period_years and val_years and period_years & val_years:
                return True

        return False

    @staticmethod
    def _to_float(val: Any) -> Optional[float]:
        if val is None:
            return None
        if isinstance(val, (int, float)):
            return float(val)
        if not isinstance(val, str):
            try:
                return float(val)
            except (ValueError, TypeError):
                return None

        s = val.strip()
        if not s or s.lower() in ("nan", "none", "n/a", "-", "\u2014", ""):
            return None

        is_negative = False
        if s.startswith("(") and s.endswith(")"):
            s = s[1:-1].strip()
            is_negative = True
        elif s.startswith("-"):
            s = s[1:].strip()
            is_negative = True

        s = re.sub(r'[\u20ac$\u00a3\u00a5\u20b9\u20a9\u20ab\u0e3f\u20ae\u20b1\u20b2\u20b4\u20b5\u20b8\u20ba\u20bc\u20bd\ufdfc\s]', '', s)
        s = s.rstrip('%')
        s = s.replace(",", "")

        multiplier = 1.0
        suffix_match = re.match(r'^([\d.]+)\s*([KkMmBbTt])$', s)
        if suffix_match:
            s = suffix_match.group(1)
            suffix = suffix_match.group(2).upper()
            multiplier = {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}[suffix]

        try:
            result = float(s) * multiplier
            return -result if is_negative else result
        except (ValueError, TypeError):
            return None


# Singleton
grounded_evaluator = GroundedEvaluator()
