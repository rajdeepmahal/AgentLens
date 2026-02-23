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
  - Set "period_context" if a time period is mentioned (e.g., "Q2 2025", "LTM", "FY2025", "as of 2025-10-26").
    Include the period type (quarterly/LTM/annual), quarter number, and year when available.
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
Given a LIST of claims from an agent and a reference ground truth document,
determine whether EACH claim is SUPPORTED by the ground truth.

Rules:
- "pass": The ground truth clearly supports this claim (values match, facts align).
- "fail": The ground truth clearly contradicts this claim (different value, wrong fact).
- "unmatched": The ground truth does not contain information about this claim.
- For numeric claims, allow minor rounding differences (e.g., 75.15% vs 75.1464% is acceptable).
- For categorical claims, match the substance not exact wording ("Tim Cook" matches "Timothy Donald Cook").
- For dates, match within reasonable precision (year matches if day isn't in GT).
- Be strict about factual accuracy but lenient about phrasing.

Return ONLY valid JSON — an array with one result per claim (same order):
{"results": [
  {"claim_index": 0, "verdict": "pass"|"fail"|"unmatched", "matched_gt_value": <GT value or null>, "reasoning": "brief explanation"},
  {"claim_index": 1, "verdict": "unmatched", "matched_gt_value": null, "reasoning": "..."},
  ...
]}"""


# ── Metric resolution prompt (dictionary→GT mapping) ──────

METRIC_RESOLUTION_SYSTEM = """You are a data matching expert.

Your task: match each dictionary entry to its semantically equivalent ground truth (GT) field name.

Rules:
- Match entries that refer to the SAME concept, even if named differently.
- Use the SYNONYMS provided — if any synonym is semantically equivalent to a GT name, that's a match.
- Do NOT match entries that refer to DIFFERENT concepts, even if they share words.
- Do NOT match a derived/computed measure to a raw/absolute value of a different kind.
- If a dictionary entry has NO equivalent in the GT list, map it to null.
- Each GT field can be matched to at most ONE dictionary entry.

Return ONLY valid JSON — a flat object mapping each dictionary entry to its GT match or null:
{"Dictionary Entry 1": "GT Field Name", "Dictionary Entry 2": null, ...}"""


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

        # Build LLM-powered metric resolution map (one call, covers all metrics)
        metric_resolution_map: Dict[str, Optional[str]] = {}
        logger.info(
            f"Grounding evaluate: gt_metric_names={len(gt_metric_names)}, "
            f"synonym_map={'None' if synonym_map is None else len(synonym_map)}, "
            f"content_mode={content_mode}"
        )
        if gt_metric_names and synonym_map:
            metric_resolution_map = await self._build_metric_resolution_map(
                synonym_map, gt_metric_names, llm_model, llm_api_key,
            )
            logger.info(f"Resolution map: {metric_resolution_map}")
        else:
            logger.info("Skipping resolution map (no GT metrics or no synonym map)")

        # Extract claims
        claims_raw = await self._extract_claims(
            agent_response, user_query, llm_model, llm_api_key,
            "\n".join(gt_context_parts),
        )

        if not claims_raw:
            return GroundingResult(verdict="no_claims")

        # Evaluate each claim (structured first, then batch semantic)
        claim_results: List[GroundingClaimResult] = []
        for claim in claims_raw:
            result = await self._evaluate_claim(
                claim=claim,
                gt_rows=gt_rows,
                gt_columns=gt_columns,
                content_mode=content_mode,
                synonym_map=synonym_map or {},
                metric_resolution_map=metric_resolution_map,
                tolerance=tolerance,
                tolerance_mode=tolerance_mode,
                is_pivoted=is_pivoted,
                metric_col=metric_col,
                value_col=value_col,
            )
            claim_results.append(result)

        # Batch semantic verification for unmatched claims (ONE LLM call)
        needs_semantic = (
            gt_raw_text
            and content_mode in ("unstructured", "mixed")
            and any(r.verdict == "unmatched" for r in claim_results)
        )
        if needs_semantic:
            # Collect unmatched claims with their indices
            unmatched_indices = [
                i for i, r in enumerate(claim_results) if r.verdict == "unmatched"
            ]
            unmatched_claims = [claims_raw[i] for i in unmatched_indices]

            semantic_results = await self._verify_semantic_batch(
                unmatched_claims, gt_raw_text, llm_model, llm_api_key,
            )

            # Apply semantic results back
            for idx, sem_result in zip(unmatched_indices, semantic_results):
                if sem_result:
                    claim_results[idx].matched_gt_value = sem_result.get("matched_gt_value")
                    claim_results[idx].verdict = sem_result["verdict"]
                    claim_results[idx].match_method = "semantic"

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

    # ── Metric resolution map (one LLM call per run) ───────

    async def _build_metric_resolution_map(
        self,
        synonym_map: Dict[str, List[str]],
        gt_metric_names: List[str],
        llm_model: str,
        llm_api_key: str,
    ) -> Dict[str, Optional[str]]:
        """
        Use one LLM call to map ALL dictionary canonical names to their
        best-matching GT metric names. This replaces fragile string heuristics
        with semantic understanding.

        Returns: {"Cash Ratio": null, "Operating Cash Flow Ratio": "Operating Cash Flow to Current Liabilities", ...}
        """
        if not synonym_map or not gt_metric_names:
            return {}

        # Build the user prompt — show ALL synonyms so the LLM can match properly
        dict_lines = []
        for i, (canonical, syns) in enumerate(synonym_map.items(), 1):
            syn_str = ", ".join(f'"{s}"' for s in syns)
            dict_lines.append(f'{i}. "{canonical}" (synonyms: {syn_str})')

        gt_lines = "\n".join(f'- "{name}"' for name in gt_metric_names)

        user_prompt = (
            f"Dictionary metrics ({len(synonym_map)} entries):\n"
            + "\n".join(dict_lines)
            + f"\n\nGround truth metric names ({len(gt_metric_names)} entries):\n"
            + gt_lines
            + "\n\nMap each dictionary metric to its GT equivalent or null."
        )

        try:
            if "claude" in llm_model.lower():
                result = await self._call_anthropic(
                    llm_api_key, llm_model, METRIC_RESOLUTION_SYSTEM, user_prompt
                )
            else:
                result = await self._call_openai(
                    llm_api_key, llm_model, METRIC_RESOLUTION_SYSTEM, user_prompt
                )

            parsed = json.loads(result)
            if isinstance(parsed, dict):
                logger.info(
                    f"Metric resolution map built: "
                    f"{sum(1 for v in parsed.values() if v)} matched, "
                    f"{sum(1 for v in parsed.values() if not v)} unmatched"
                )
                return parsed
            return {}

        except Exception as e:
            logger.error(f"Metric resolution map failed: {e}")
            return {}

    # ── Per-claim evaluation ─────────────────────────────────

    async def _evaluate_claim(
        self,
        claim: Dict[str, Any],
        gt_rows: List[Dict[str, Any]],
        gt_columns: List[str],
        content_mode: str,
        synonym_map: Dict[str, List[str]],
        metric_resolution_map: Dict[str, Optional[str]],
        tolerance: float,
        tolerance_mode: str,
        is_pivoted: bool,
        metric_col: Optional[str],
        value_col: Optional[str],
    ) -> GroundingClaimResult:
        """
        Evaluate a single claim using structured verification only.
        Semantic verification (for unstructured GT) is done in batch after all
        claims are evaluated, to minimize LLM calls.
        """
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

        # Try structured verification (if we have tabular GT)
        if content_mode in ("structured", "mixed") and gt_rows:
            structured_result = self._verify_structured(
                claim_type=claim_type,
                attribute=attribute,
                extracted_value=extracted_value,
                period_context=period_context,
                gt_rows=gt_rows,
                gt_columns=gt_columns,
                synonym_map=synonym_map,
                metric_resolution_map=metric_resolution_map,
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
        metric_resolution_map: Dict[str, Optional[str]],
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
            resolved = self._resolve_synonym(
                attribute, synonym_map, metric_values, metric_resolution_map,
            )
        else:
            resolved = self._resolve_synonym(
                attribute, synonym_map, gt_columns, metric_resolution_map,
            )

        if not resolved:
            # Fallback: for pivoted data, check if the claim matches a metadata
            # column value (e.g., dates, period types, fiscal quarters).
            # The agent may claim "fiscal quarter ending 2024-07-28" which is
            # PERIOD_END_DATE, not a metric name.
            if is_pivoted and gt_rows:
                return self._verify_metadata_claim(
                    attribute, extracted_value, claim_type, gt_rows,
                    metric_col, value_col,
                )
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

    # ── Metadata claim verification (dates, periods, etc.) ──

    @staticmethod
    def _verify_metadata_claim(
        attribute: str,
        extracted_value: Any,
        claim_type: str,
        gt_rows: List[Dict[str, Any]],
        metric_col: Optional[str],
        value_col: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        """
        Verify a claim against metadata columns in pivoted GT data.

        Two-step approach:
        1. Match the claim's attribute to a specific GT column by name similarity
        2. Compare the claim's value against that column's values only

        This prevents false positives like "2" matching "2025" in an unrelated column.
        """
        if not gt_rows or extracted_value is None:
            return None

        # Skip the metric name and value columns
        skip_cols = set()
        if metric_col:
            skip_cols.add(metric_col)
        if value_col:
            skip_cols.add(value_col)

        extracted_str = str(extracted_value).strip()
        if not extracted_str:
            return None

        # Metadata columns available (excluding metric name/value)
        metadata_cols = [
            c for c in gt_rows[0].keys() if c not in skip_cols
        ] if gt_rows else []

        if not metadata_cols:
            return None

        # Step 1: Match attribute name to a specific metadata column
        attr_norm = GroundedEvaluator._normalize_metric_name(attribute)
        attr_tokens = set(attr_norm.split()) - {"the", "a", "an", "of", "to", "and", "for", "in", "on", "is"}

        matched_col = None
        best_score = 0

        for col in metadata_cols:
            col_norm = col.lower().strip().replace("_", " ").replace("-", " ")
            col_norm = re.sub(r'\s+', ' ', col_norm).strip()
            col_tokens = set(col_norm.split()) - {"the", "a", "an", "of", "to", "and", "for", "in", "on", "is"}

            if not col_tokens or not attr_tokens:
                continue

            overlap = attr_tokens & col_tokens
            if not overlap:
                continue

            # Score: fraction of attribute tokens that match column tokens
            score = len(overlap) / len(attr_tokens)
            if score > best_score:
                best_score = score
                matched_col = col

        # Require at least 50% token overlap to match a column
        if not matched_col or best_score < 0.5:
            return None

        # Step 2: Compare extracted value against the matched column's values
        extracted_lower = extracted_str.lower()

        for row in gt_rows:
            gt_val = row.get(matched_col)
            if gt_val is None:
                continue
            gt_str = str(gt_val).strip()
            gt_lower = gt_str.lower()
            if not gt_lower or gt_lower in ("nan", "none", ""):
                continue

            # Exact match
            if extracted_lower == gt_lower:
                return {
                    "verdict": "pass",
                    "matched_gt_value": gt_str,
                    "match_method": "metadata",
                }

            # Date containment: "2024-07-28" in "2024-07-28 00:00:00.000"
            # Only if extracted value is specific enough (≥ 8 chars for dates)
            if len(extracted_str) >= 8:
                if extracted_lower in gt_lower or gt_lower in extracted_lower:
                    return {
                        "verdict": "pass",
                        "matched_gt_value": gt_str,
                        "match_method": "metadata",
                    }

            # Numeric exact match (e.g., fiscal quarter 2 vs 2.0)
            if claim_type == "numeric":
                try:
                    if float(extracted_str) == float(gt_str):
                        return {
                            "verdict": "pass",
                            "matched_gt_value": gt_str,
                            "match_method": "metadata",
                        }
                except (ValueError, TypeError):
                    pass

            # Date normalization: extract date portion from both sides
            if claim_type == "date":
                ext_date = re.search(r'(\d{4}-\d{2}-\d{2})', extracted_str)
                gt_date = re.search(r'(\d{4}-\d{2}-\d{2})', gt_str)
                if ext_date and gt_date and ext_date.group(1) == gt_date.group(1):
                    return {
                        "verdict": "pass",
                        "matched_gt_value": gt_str,
                        "match_method": "metadata",
                    }

        # Value not found in matched column — it's a verifiable FAIL, not unmatched
        # (we found the right column but the value doesn't match any row)
        # Collect unique values in this column for reporting
        col_values = sorted({
            str(row.get(matched_col, "")).strip()
            for row in gt_rows
            if str(row.get(matched_col, "")).strip()
            and str(row.get(matched_col, "")).strip().lower() not in ("nan", "none", "")
        })
        if col_values:
            return {
                "verdict": "fail",
                "matched_gt_value": f"Column '{matched_col}' has: {', '.join(col_values[:5])}",
                "match_method": "metadata",
            }

        return None

    # ── Semantic verification (unstructured GT) ──────────────

    async def _verify_semantic_batch(
        self,
        claims: List[Dict[str, Any]],
        gt_raw_text: str,
        llm_model: str,
        llm_api_key: str,
    ) -> List[Optional[Dict[str, Any]]]:
        """
        Verify ALL claims against unstructured GT text in ONE LLM call.
        Returns a list of results (same order as input claims).
        """
        if not claims:
            return []

        # Truncate GT text if too long
        max_gt_len = 6000
        if len(gt_raw_text) > max_gt_len:
            half = max_gt_len // 2
            gt_text_trimmed = gt_raw_text[:half] + "\n\n[...middle truncated...]\n\n" + gt_raw_text[-half:]
        else:
            gt_text_trimmed = gt_raw_text

        # Build claims list
        claims_text = []
        for i, claim in enumerate(claims):
            claims_text.append(
                f"Claim {i}:\n"
                f"  Type: {claim.get('claim_type', 'text')}\n"
                f"  Attribute: {claim.get('attribute', 'N/A')}\n"
                f"  Value: {claim.get('value')}\n"
                f"  Quote: \"{claim.get('quote', 'N/A')}\""
            )

        user_prompt = (
            f"Claims to verify ({len(claims)} total):\n\n"
            + "\n\n".join(claims_text)
            + f"\n\nGround truth document:\n{gt_text_trimmed}"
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
            results_list = parsed.get("results", [])

            # Build indexed results
            indexed: Dict[int, Dict[str, Any]] = {}
            for item in results_list:
                idx = item.get("claim_index", -1)
                verdict = item.get("verdict", "unmatched")
                if verdict not in ("pass", "fail", "unmatched"):
                    verdict = "unmatched"
                indexed[idx] = {
                    "verdict": verdict,
                    "matched_gt_value": item.get("matched_gt_value"),
                }

            # Return in order, None for any missing
            return [indexed.get(i) for i in range(len(claims))]

        except Exception as e:
            logger.error(f"Semantic batch verification failed: {e}")
            return [None] * len(claims)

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
        metric_resolution_map: Optional[Dict[str, Optional[str]]] = None,
    ) -> Optional[str]:
        """
        Resolve agent's attribute name to a GT column/metric name.

        Resolution order:
        1. Exact match against GT names
        2. Normalized match against GT names
        3. Dictionary lookup → canonical name → LLM resolution map → GT name
        4. Guarded fuzzy substring (no dictionary)
        """
        attr_norm = GroundedEvaluator._normalize_metric_name(attribute)

        # 1. Exact match
        for gt in gt_names:
            if gt.lower().strip() == attribute.lower().strip():
                return gt

        # 2. Normalized match
        for gt in gt_names:
            if GroundedEvaluator._normalize_metric_name(gt) == attr_norm:
                return gt

        # 3. Dictionary → canonical → LLM resolution map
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
            logger.info(f"_resolve_synonym: '{attribute}' → canonical '{resolved_canonical}'")

            # Try exact/normalized match of canonical against GT
            rc_norm = GroundedEvaluator._normalize_metric_name(resolved_canonical)
            for gt in gt_names:
                if GroundedEvaluator._normalize_metric_name(gt) == rc_norm:
                    logger.info(f"  → exact/normalized match to GT '{gt}'")
                    return gt

            # Use LLM resolution map (built once per run)
            if metric_resolution_map:
                gt_match = metric_resolution_map.get(resolved_canonical)
                logger.info(f"  → resolution map lookup: '{resolved_canonical}' → {gt_match}")
                if gt_match:
                    # Verify the mapped GT name actually exists
                    for gt in gt_names:
                        if gt.lower().strip() == gt_match.lower().strip():
                            return gt
                    # Normalized fallback
                    gt_match_norm = GroundedEvaluator._normalize_metric_name(gt_match)
                    for gt in gt_names:
                        if GroundedEvaluator._normalize_metric_name(gt) == gt_match_norm:
                            return gt
                # LLM map said null or mapped name not found in GT —
                # don't bail out yet, fall through to substring matching
                # as a safety net (LLM may have incorrectly returned null).

            # Substring matching: try canonical + all synonyms against GT
            all_names = [resolved_canonical] + list(synonym_map.get(resolved_canonical, []))
            for name in all_names:
                name_norm = GroundedEvaluator._normalize_metric_name(name)
                for gt in gt_names:
                    gt_norm = GroundedEvaluator._normalize_metric_name(gt)
                    if name_norm == gt_norm:
                        return gt
                    if name_norm and gt_norm:
                        shorter = min(len(name_norm), len(gt_norm))
                        longer = max(len(name_norm), len(gt_norm))
                        if shorter > 0 and shorter / longer >= 0.5:
                            if name_norm in gt_norm or gt_norm in name_norm:
                                return gt
            return resolved_canonical

        # 4. Guarded fuzzy substring (no dictionary available)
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
        """Find ground truth value — picks the best-matching row by context."""
        if is_pivoted and metric_col and value_col:
            # Collect ALL rows matching this metric
            matching_rows = [
                row for row in gt_rows
                if str(row.get(metric_col, "")).strip().lower() == resolved.lower()
            ]
            if not matching_rows:
                return None

            # Single row — no ambiguity
            if len(matching_rows) == 1:
                return matching_rows[0].get(value_col)

            # Multiple rows — score by context (domain-agnostic)
            if period_context:
                skip_cols = {metric_col, value_col}
                scored = [
                    (
                        GroundedEvaluator._context_score(row, period_context, skip_cols),
                        i,
                        row,
                    )
                    for i, row in enumerate(matching_rows)
                ]
                scored.sort(key=lambda x: (-x[0], x[1]))
                best_score = scored[0][0]
                if best_score > 0:
                    return scored[0][2].get(value_col)
                # All scores ≤ 0: no good context match, fall through

            # No context or no good match — return first row
            return matching_rows[0].get(value_col)
        else:
            for row in gt_rows:
                val = row.get(resolved)
                if val is not None:
                    return val
        return None

    # ── Context-based row disambiguation ──────────────────────

    @staticmethod
    def _context_score(
        row: Dict[str, Any],
        context: str,
        skip_cols: set,
    ) -> int:
        """
        Score how well a GT row matches the claim's context string.

        Domain-agnostic: extracts tokens, compound values, and numbers from
        the context string and checks how many appear in the row's non-metric
        columns.

        This works for any dataset:
        - Financial: "Q2 2025 Quarterly" matches rows with quarter=2, year=2025
        - Medical:   "Phase 3 2024" matches rows with phase=3, year=2024
        - Retail:    "Store 42 January" matches rows with store_id=42, month=January
        """
        if not context:
            return 0

        ctx_lower = context.lower().strip()

        # ── Extract context signals ──

        # 1. Compound alphanumeric tokens: "q2", "fy2025", "phase3", "h1"
        #    These are treated as atomic values that must match cell content.
        ctx_compounds = set(re.findall(r'[a-z]+\d+|\d+[a-z]+', ctx_lower))

        # 2. Pure word tokens (excluding stop words)
        ctx_words = set(re.findall(r'\b[a-z]{2,}\b', ctx_lower))
        ctx_words -= {
            "the", "an", "of", "to", "and", "for", "in", "on", "is",
            "as", "at", "by", "or", "it", "be", "was", "from", "with",
        }
        # Remove words that are part of compounds (e.g., "fy" from "fy2025")
        for c in ctx_compounds:
            word_part = re.match(r'[a-z]+', c)
            if word_part:
                ctx_words.discard(word_part.group())

        # 3. Standalone numbers (not part of dates or compounds)
        ctx_dates = set(re.findall(r'\d{4}-\d{2}-\d{2}', ctx_lower))
        # Remove date components from the string before extracting numbers
        ctx_no_dates = ctx_lower
        for d in ctx_dates:
            ctx_no_dates = ctx_no_dates.replace(d, "")
        # Remove compound tokens before extracting standalone numbers
        ctx_no_compounds = ctx_no_dates
        for c in ctx_compounds:
            ctx_no_compounds = ctx_no_compounds.replace(c, "")
        ctx_numbers = set(re.findall(r'\b\d+(?:\.\d+)?\b', ctx_no_compounds))

        score = 0

        for col, val in row.items():
            if col in skip_cols:
                continue

            val_str = str(val).strip()
            val_lower = val_str.lower()
            if not val_lower or val_lower in ("nan", "none", ""):
                continue

            # ── Date match (highest priority: +8) ──
            for d in ctx_dates:
                if d in val_lower:
                    score += 8

            # ── Compound match (e.g., "q2" in cell "2", "phase3" in cell "Phase 3") ──
            for compound in ctx_compounds:
                # Extract the numeric part of the compound
                num_part = re.search(r'\d+', compound)
                word_part = re.search(r'[a-z]+', compound)
                if not num_part:
                    continue

                # Direct containment: "q2" in "q2 2025" or cell value
                if compound in val_lower:
                    score += 8
                    continue

                # Check if the cell is a single numeric value matching the
                # compound's number (e.g., compound "q2" → number "2",
                # cell FISCAL_QUARTER=2)
                try:
                    cell_num = float(val_lower)
                    compound_num = float(num_part.group())
                    if cell_num == compound_num:
                        # Only match if this looks like the right kind of column
                        # (cell is a small number, not a year or large ID)
                        if compound_num < 100:
                            score += 6
                except (ValueError, TypeError):
                    pass

            # ── Standalone number match ──
            # Match context numbers against cell values. Two modes:
            # (a) Cell is a pure number (e.g., FISCAL_YEAR=2025): +5
            # (b) Cell is a string containing the number (e.g., "Phase 3"): +4
            val_is_pure_number = False
            try:
                float(val_lower)
                val_is_pure_number = True
            except (ValueError, TypeError):
                pass

            for num in ctx_numbers:
                if val_is_pure_number:
                    try:
                        if float(num) == float(val_lower):
                            score += 5
                    except (ValueError, TypeError):
                        pass
                else:
                    # Check if the number appears as a word boundary in the string
                    # e.g., "3" in "Phase 3" but not "3" in "NCT3001"
                    if re.search(r'\b' + re.escape(num) + r'\b', val_lower):
                        score += 4

            # ── Word token match (+3 per matching word) ──
            val_words = set(re.findall(r'\b[a-z]{2,}\b', val_lower))
            common_words = ctx_words & val_words
            if common_words:
                score += 3 * len(common_words)

        return score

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
