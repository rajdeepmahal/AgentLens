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

# ── New module imports (graceful degradation if missing) ─────
try:
    from app.services.claim_normalizer import claim_normalizer as _claim_normalizer
except ImportError:
    _claim_normalizer = None  # type: ignore[assignment]

try:
    from app.services.gt_index import GTIndexBuilder as _GTIndexBuilder, ConfidenceScorer as _ConfidenceScorer
except ImportError:
    _GTIndexBuilder = None  # type: ignore[assignment]
    _ConfidenceScorer = None  # type: ignore[assignment]

try:
    from app.services.period_normalizer import period_match_score as _period_match_score
except ImportError:
    _period_match_score = None  # type: ignore[assignment]

# NOTE: claim_verifiers imports GroundedEvaluator, so we must defer
# its import to avoid a circular dependency. Imported lazily inside
# _try_extended_verifiers() and _get_detect_unit_from_header().

logger = logging.getLogger(__name__)


def _get_claim_verifiers():
    """Lazy import of claim_verifiers to avoid circular dependency."""
    try:
        from app.services.claim_verifiers import claim_verifiers
        return claim_verifiers
    except ImportError:
        return None


def _get_detect_unit_from_header():
    """Lazy import of detect_unit_from_header to avoid circular dependency."""
    try:
        from app.services.claim_verifiers import detect_unit_from_header
        return detect_unit_from_header
    except ImportError:
        return None

def _split_by_document_markers(text: str) -> List[Tuple[Optional[str], str]]:
    """Split merged GT raw text by document separator markers.

    The merged text contains markers like ``\\n\\n---\\n[Document: filename]\\n\\n``.
    Returns a list of (source_document, segment_text) tuples.
    If no markers are found, returns [(None, text)].
    """
    marker_pattern = re.compile(r'\n*---\n\[Document:\s*(.+?)\]\n\n?')
    parts = marker_pattern.split(text)

    if len(parts) <= 1:
        # No markers found
        return [(None, text)]

    results: List[Tuple[Optional[str], str]] = []
    # parts[0] is text before the first marker (may be empty)
    if parts[0].strip():
        results.append((None, parts[0].strip()))
    # After the first marker, pairs of (filename, text)
    for i in range(1, len(parts), 2):
        filename = parts[i].strip()
        segment = parts[i + 1].strip() if i + 1 < len(parts) else ""
        if segment:
            results.append((filename, segment))

    return results if results else [(None, text)]


def _infer_source_from_text(matched_value: str, gt_raw_text: str) -> Optional[str]:
    """Infer the source document for a matched value by searching document sections.

    Scans each ``[Document: filename]`` section for the matched_value string.
    Returns the filename of the first section containing the value, or None.
    """
    segments = _split_by_document_markers(gt_raw_text)
    for source_doc, segment_text in segments:
        if source_doc and matched_value in segment_text:
            return source_doc
    return None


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
  - "comparative": Claims comparing two values (e.g., "Revenue grew 15% YoY", "EPS exceeded consensus")
  - "range": Claims stating a value range or threshold (e.g., "Revenue between $10B and $12B")
  - "trend": Claims about directional movement over time (e.g., "Revenue has increased for 5 quarters")
  - "ordinal": Claims about ranking or position (e.g., "largest revenue contributor", "2nd highest margin")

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
  - Set "polarity" to "positive" (default) or "negative" for absence claims (e.g., "no debt", "zero revenue").
  - Set "confidence" to a 0-1 score reflecting how clearly the claim is stated (1.0 = definitive, 0.5 = hedged).
  - Set "hedging" to true if the claim uses approximate language ("approximately", "about", "roughly", "around", "nearly", "estimated").
  - Set "context_qualifier" to the accounting/reporting context if applicable: "GAAP", "non-GAAP", "adjusted", "pro forma", "as reported", "organic", "normalized", or null.
  - Do NOT extract meta-commentary, hedging, or opinions — only stated facts.
  - Do NOT extract document metadata, PDF headers, table of contents entries, page numbers,
    filenames, stock ticker symbols, or boilerplate text (e.g., "NasdaqGS:NVDA", "CALL PARTICIPANTS 2",
    "PRESENTATION 3", "QUESTION AND ANSWER 9"). Only extract substantive factual claims from the
    agent's actual answer to the user's question.
  - If there are NO verifiable claims, return {"claims": []}.

Return ONLY valid JSON:
{"claims": [
  {"claim_type": "numeric", "attribute": "Gross profit margin", "value": 75.15, "unit": "%", "period_context": "Q2 FY2025", "quote": "...", "polarity": "positive", "confidence": 0.95, "hedging": false, "context_qualifier": "non-GAAP"},
  {"claim_type": "categorical", "attribute": "CEO", "value": "Tim Cook", "unit": null, "period_context": null, "quote": "...", "polarity": "positive", "confidence": 1.0, "hedging": false, "context_qualifier": null},
  {"claim_type": "date", "attribute": "IPO date", "value": "1980-12-12", "unit": null, "period_context": null, "quote": "...", "polarity": "positive", "confidence": 0.9, "hedging": false, "context_qualifier": null},
  {"claim_type": "boolean", "attribute": "Is profitable", "value": true, "unit": null, "period_context": null, "quote": "...", "polarity": "positive", "confidence": 0.85, "hedging": false, "context_qualifier": null},
  {"claim_type": "comparative", "attribute": "Revenue growth", "value": 15, "unit": "%", "period_context": "Q2 FY2025 vs Q2 FY2024", "quote": "...", "polarity": "positive", "confidence": 0.9, "hedging": false, "context_qualifier": null},
  {"claim_type": "range", "attribute": "Revenue guidance", "value": [10000000000, 12000000000], "unit": "USD", "period_context": "FY2025", "quote": "...", "polarity": "positive", "confidence": 0.8, "hedging": false, "context_qualifier": null},
  {"claim_type": "trend", "attribute": "Revenue", "value": "increasing", "unit": null, "period_context": "last 5 quarters", "quote": "...", "polarity": "positive", "confidence": 0.7, "hedging": true, "context_qualifier": null},
  {"claim_type": "ordinal", "attribute": "iPhone revenue share", "value": "largest", "unit": null, "period_context": "Q2 FY2025", "quote": "...", "polarity": "positive", "confidence": 0.85, "hedging": false, "context_qualifier": null}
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
- CRITICAL: For every "pass" or "fail" verdict you MUST provide a non-empty relevant_excerpt — copy
  the verbatim sentence(s) from the ground truth that support or contradict the claim. If you cannot
  find relevant text in the ground truth, use "unmatched" instead of guessing.

Return ONLY valid JSON — an array with one result per claim (same order):
{"results": [
  {"claim_index": 0, "verdict": "pass"|"fail"|"unmatched", "matched_gt_value": <GT value or null>, "reasoning": "brief explanation", "relevant_excerpt": "verbatim text from GT, or null if unmatched"},
  {"claim_index": 1, "verdict": "unmatched", "matched_gt_value": null, "reasoning": "...", "relevant_excerpt": null},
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

    def __init__(self):
        pass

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

        # Auto-upgrade: if GT has BOTH structured rows and raw text, always run both
        # paths so unmatched structured claims get a semantic fallback. This cannot
        # cause regressions — it only adds a backstop for claims that would otherwise
        # stay unmatched at the end of the pipeline.
        if gt_rows and gt_raw_text and content_mode == "structured":
            logger.info(
                "content_mode auto-upgraded 'structured' → 'mixed': "
                f"GT has {len(gt_rows)} rows AND {len(gt_raw_text)} chars raw text"
            )
            content_mode = "mixed"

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

        # Multi-doc provenance: list source document names
        source_doc_names = sorted({
            row.get("_source_doc", "")
            for row in gt_rows
            if row.get("_source_doc")
        })
        if source_doc_names:
            gt_context_parts.append(
                "Source documents: " + ", ".join(f'"{d}"' for d in source_doc_names)
            )

        if gt_metric_names:
            sample = gt_metric_names[:30]
            gt_context_parts.append(
                "Ground truth fields/metrics: "
                + ", ".join(f'"{c}"' for c in sample)
                + (f" (+{len(gt_metric_names) - 30} more)" if len(gt_metric_names) > 30 else "")
            )
        if gt_raw_text and content_mode in ("unstructured", "mixed"):
            preview = gt_raw_text[:2000]
            gt_context_parts.append(
                f"Ground truth document preview: \"{preview}{'...' if len(gt_raw_text) > 2000 else ''}\""
            )
        # Add sample values from GT for better claim alignment
        if gt_rows and gt_columns:
            sample_lines = []
            for col in gt_columns[:10]:
                if col.startswith("_"):
                    continue
                vals = [str(row.get(col, "")).strip() for row in gt_rows[:3] if row.get(col) and str(row.get(col, "")).strip()]
                if vals:
                    sample_lines.append(f"  {col}: {', '.join(vals[:3])}")
            if sample_lines:
                gt_context_parts.append(
                    "Sample ground truth values:\n" + "\n".join(sample_lines)
                )

        if gt_context_parts:
            gt_context_parts.append(
                "IMPORTANT: Use the ground truth field names as attribute names in your claims. "
                "For multi-row data, use the column name as the attribute (e.g., 'Title' not 'Activity 1 Title')."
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

        # Extract claims via multi-stage pipeline (Claimify methodology)
        from app.services.claim_extractor import ClaimExtractor
        extractor = ClaimExtractor()
        claims_raw, verifiable_sentence_count = await extractor.extract(
            agent_response=agent_response,
            user_query=user_query,
            llm_model=llm_model,
            llm_api_key=llm_api_key,
            gt_context="\n".join(gt_context_parts),
        )
        # Safety net: filter document artifacts (PDF headers, tickers, TOC)
        claims_raw = self._filter_junk_claims(claims_raw)

        if not claims_raw:
            return GroundingResult(verdict="no_claims")

        # Compute extraction coverage before deduplication so the verifiable
        # sentence count is compared against the full (pre-dedup) extraction.
        extraction_coverage, coverage_warning = self._compute_extraction_coverage(
            agent_response, claims_raw, verifiable_sentence_count
        )

        # ── New: Build column unit map from GT headers ────────────
        gt_column_units: Dict[str, Any] = {}
        _detect_unit = _get_detect_unit_from_header()
        if _detect_unit and gt_columns:
            for col in gt_columns:
                unit_info = _detect_unit(col)
                if unit_info:
                    gt_column_units[col] = unit_info

        # ── New: Normalize claims (units, percentages, dates, qualifiers, dedup) ──
        dedup_count = 0
        if _claim_normalizer is not None:
            claims_raw, dedup_count = _claim_normalizer.normalize(claims_raw, gt_column_units)
        else:
            # Fallback: original inline dedup if normalizer module is unavailable
            seen_keys: set = set()
            unique_claims: List[Dict[str, Any]] = []
            for claim in claims_raw:
                attr_norm = self._normalize_metric_name(str(claim.get("attribute", "")))
                c_type = claim.get("claim_type", "text")
                val_norm = str(claim.get("value", "")).strip().lower()
                dedup_key = (attr_norm, c_type, val_norm)
                if dedup_key in seen_keys:
                    dedup_count += 1
                    continue
                seen_keys.add(dedup_key)
                unique_claims.append(claim)
            claims_raw = unique_claims

        # ── SQL verifier: build once, use for all claims ──────────
        # Only for flat (non-pivoted) structured tables. Pivoted financial
        # data stays on the existing attribute-resolution path.
        # Quality gate: skip SQL when structured data is clearly PDF/DOCX noise
        # (e.g., table of contents extracted as a "table"). Signs of junk:
        # - Column names containing newlines (PDF formatting artifacts)
        # - Mostly empty/unnamed columns
        # - Very few rows with very large raw text (prose document with noise tables)
        sql_verifier = None
        entity_context = None
        gt_rows_are_meaningful = bool(gt_rows)
        if gt_rows and gt_columns:
            empty_cols = sum(1 for c in gt_columns if not c.strip())
            newline_cols = sum(1 for c in gt_columns if "\n" in c)
            has_junk_columns = (empty_cols > len(gt_columns) / 2) or (newline_cols > 0)
            text_dominates = gt_raw_text and len(gt_raw_text) > len(gt_rows) * 5000
            if has_junk_columns or (text_dominates and len(gt_rows) <= 10):
                gt_rows_are_meaningful = False
                logger.info(
                    "SQL verifier SKIPPED: GT rows appear to be PDF/document noise "
                    f"(empty_cols={empty_cols}/{len(gt_columns)}, newline_cols={newline_cols}, "
                    f"rows={len(gt_rows)}, text_len={len(gt_raw_text) if gt_raw_text else 0})"
                )
        if content_mode in ("structured", "mixed") and gt_rows_are_meaningful and not is_pivoted:
            try:
                from app.services.gt_sql_verifier import GTSQLVerifier
                sql_verifier = GTSQLVerifier(gt_rows, gt_columns)
                entity_context = sql_verifier.detect_entity_context(user_query)
                if entity_context:
                    logger.info(
                        f"SQL verifier: entity context detected — "
                        f'{entity_context["col"]}="{entity_context["value"]}"'
                    )
                else:
                    logger.info("SQL verifier: no entity context detected in user query")
            except Exception as _sql_init_err:
                logger.warning(f"GTSQLVerifier init failed (will use fuzzy path): {_sql_init_err}")
                sql_verifier = None

        # When GT rows are noise (PDF artifacts), downgrade content_mode to "unstructured"
        # so claims skip structured verification and go straight to semantic batch.
        effective_content_mode = content_mode
        effective_gt_rows = gt_rows
        effective_gt_columns = gt_columns
        if not gt_rows_are_meaningful and gt_raw_text:
            effective_content_mode = "unstructured"
            effective_gt_rows = []
            effective_gt_columns = []
            logger.info(
                "Downgraded content_mode to 'unstructured' — "
                "GT rows are noise, semantic verification will handle all claims"
            )

        # Evaluate each claim (SQL first, then structured fuzzy, then batch semantic)
        claim_results: List[GroundingClaimResult] = []
        try:
            for claim in claims_raw:
                result = await self._evaluate_claim(
                    claim=claim,
                    gt_rows=effective_gt_rows,
                    gt_columns=effective_gt_columns,
                    content_mode=effective_content_mode,
                    synonym_map=synonym_map or {},
                    metric_resolution_map=metric_resolution_map,
                    tolerance=tolerance,
                    tolerance_mode=tolerance_mode,
                    is_pivoted=is_pivoted,
                    metric_col=metric_col,
                    value_col=value_col,
                    sql_verifier=sql_verifier,
                    entity_context=entity_context,
                )
                claim_results.append(result)
        finally:
            if sql_verifier is not None:
                sql_verifier.close()

        # Batch semantic verification for unmatched claims (ONE LLM call)
        needs_semantic = (
            gt_raw_text
            and effective_content_mode in ("unstructured", "mixed")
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

            # Apply semantic results back — overwrite ALL stale fields from the
            # structured step that failed before semantic took over.
            for idx, sem_result in zip(unmatched_indices, semantic_results):
                if sem_result:
                    claim_results[idx].matched_gt_value = sem_result.get("matched_gt_value")
                    claim_results[idx].verdict = sem_result["verdict"]
                    claim_results[idx].match_method = "semantic"
                    # Update explanation and resolution_path to reflect the FINAL
                    # verification step, not the failed intermediate one.
                    sem_explanation = sem_result.get("explanation", "")
                    if sem_explanation:
                        claim_results[idx].explanation = sem_explanation
                    else:
                        gt_val = sem_result.get("matched_gt_value", "")
                        claim_results[idx].explanation = (
                            f"Verified against ground truth document via semantic comparison."
                            + (f" Matched: \"{gt_val}\"" if gt_val else "")
                        )
                    prev_path = claim_results[idx].resolution_path or ""
                    claim_results[idx].resolution_path = (
                        f"{prev_path} -> semantic" if prev_path else "semantic"
                    )
                    if sem_result.get("relevant_excerpt"):
                        claim_results[idx].relevant_excerpt = sem_result["relevant_excerpt"]
                    # Multi-doc provenance from semantic verification
                    if sem_result.get("source_document"):
                        claim_results[idx].source_document = sem_result["source_document"]

        # Stamp final unmatched_reason on every still-unmatched claim
        for cr in claim_results:
            if cr.verdict == "unmatched" and cr.unmatched_reason is None:
                cr.unmatched_reason = "semantic_not_found" if needs_semantic else "all_paths_exhausted"

        # ── New: Compute confidence scores for all claims ─────
        if _ConfidenceScorer is not None:
            scorer = _ConfidenceScorer()
            for cr in claim_results:
                cr.confidence = scorer.score(
                    match_method=cr.match_method,
                    delta_percent=cr.delta_percent,
                    tolerance=tolerance,
                )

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

        # Compute confidence-weighted score
        weighted_score: Optional[float] = None
        if total > 0:
            # Weighted score: average confidence of passing claims
            passing_confidences = [
                c.confidence for c in claim_results
                if c.verdict == "pass" and c.confidence is not None
            ]
            if passing_confidences:
                weighted_score = round(
                    sum(passing_confidences) / len(passing_confidences), 4
                )
            else:
                # Fallback: original weight-based computation
                weight_sum = 0.0
                score_sum = 0.0
                for c in claim_results:
                    w = c.confidence if c.confidence is not None else 1.0
                    weight_sum += w
                    if c.verdict == "pass":
                        score_sum += w
                weighted_score = round(score_sum / weight_sum, 4) if weight_sum > 0 else 0.0

        return GroundingResult(
            verdict=verdict,
            claims=claim_results,
            total_claims=total,
            passed_claims=passed,
            failed_claims=failed,
            unmatched_claims=unmatched,
            weighted_score=weighted_score,
            dedup_count=dedup_count,
            extraction_coverage=extraction_coverage,
            coverage_warning=coverage_warning,
        )

    # ── Extraction coverage estimation ──────────────────────

    @staticmethod
    def _compute_extraction_coverage(
        agent_response: str,
        extracted_claims: List[Dict[str, Any]],
        verifiable_sentence_count: Optional[int] = None,
    ) -> Tuple[float, Optional[str]]:
        """
        Estimate how thoroughly claims were extracted from the agent response.

        When verifiable_sentence_count is provided (from the Claimify pipeline),
        it is used directly as the denominator. Otherwise, falls back to the
        regex heuristic that counts sentences containing numbers, currencies,
        dates, or fiscal period references.

        Returns (coverage_ratio 0-1, warning_message or None).
        This is purely informational — it never affects claim verdicts.
        """
        if not agent_response or not extracted_claims:
            return 1.0, None

        # If the Claimify pipeline provided a verifiable sentence count, use it
        if verifiable_sentence_count is not None:
            if verifiable_sentence_count == 0:
                return 1.0, None
            n_claims = len(extracted_claims)
            coverage = min(1.0, n_claims / verifiable_sentence_count)
            warning: Optional[str] = None
            if coverage < 0.5 and verifiable_sentence_count >= 3:
                warning = (
                    f"Low extraction coverage: {n_claims} claim(s) extracted for "
                    f"~{verifiable_sentence_count} verifiable sentence(s). "
                    "Some facts in the agent response may not have been checked."
                )
                logger.warning(warning)
            return round(coverage, 3), warning

        # Split on sentence-ending punctuation
        sentences = re.split(r'[.!?\n]+', agent_response)
        sentences = [s.strip() for s in sentences if len(s.strip()) > 15]

        if not sentences:
            return 1.0, None

        # Patterns that signal a verifiable fact.
        # Note: no trailing \b after the unit group — % and currency symbols are
        # non-word chars, so \b would fail at end-of-string or before whitespace.
        _NUMERIC = re.compile(
            r'\b\d+(?:[.,]\d+)?\s*(?:%|percent|million|billion|trillion|USD|EUR|GBP|CAD|bps)'
            r'|\$[\d,]+',
            re.IGNORECASE,
        )
        _DATE_PERIOD = re.compile(
            r'\bQ[1-4]\b|\bFY\s*\d{2,4}\b|\bH[12]\s+\d{4}\b'
            r'|\b20\d{2}\b|\b19\d{2}\b'
            r'|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}\b',
            re.IGNORECASE,
        )
        _LARGE_NUMBER = re.compile(r'\b\d[\d,]{4,}\b')

        verifiable_count = 0
        for sentence in sentences:
            if _NUMERIC.search(sentence) or _DATE_PERIOD.search(sentence) or _LARGE_NUMBER.search(sentence):
                verifiable_count += 1

        if verifiable_count == 0:
            return 1.0, None

        n_claims = len(extracted_claims)
        # Coverage: extracted claims / verifiable sentences (capped at 1.0)
        coverage = min(1.0, n_claims / verifiable_count)

        warning: Optional[str] = None
        if coverage < 0.5 and verifiable_count >= 3:
            warning = (
                f"Low extraction coverage: {n_claims} claim(s) extracted for "
                f"~{verifiable_count} verifiable sentence(s). "
                "Some facts in the agent response may not have been checked."
            )
            logger.warning(warning)

        return round(coverage, 3), warning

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
            claims = parsed.get("claims", [])
            # Post-extraction filter: remove junk claims from PDF/document artifacts
            claims = self._filter_junk_claims(claims)
            return claims

        except Exception as e:
            logger.error(f"Claim extraction failed: {e}")
            return []

    @staticmethod
    def _filter_junk_claims(claims: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Remove claims that are clearly document metadata, not factual assertions.

        Catches PDF headers, TOC entries, filenames, ticker symbols, etc.
        that the LLM extraction sometimes picks up as "claims".
        """
        _JUNK_PATTERNS = [
            # PDF table of contents entries
            r"^CALL PARTICIPANTS",
            r"^PRESENTATION\s+\d",
            r"^QUESTION AND ANSWER\s+\d",
            # Stock tickers as standalone claims
            r"^NasdaqGS:",
            r"^NYSE:",
            # Filenames
            r"\.pdf$",
            r"\.docx?$",
            r"\.xlsx?$",
            # Page numbers
            r"^Page\s+\d+\s+of\s+\d+$",
        ]
        import re
        filtered = []
        for claim in claims:
            quote = str(claim.get("quote", "")).strip()
            attr = str(claim.get("attribute", "")).strip()
            val = str(claim.get("value", "")).strip()
            # Check against junk patterns
            is_junk = False
            for pattern in _JUNK_PATTERNS:
                if re.search(pattern, quote, re.IGNORECASE) or \
                   re.search(pattern, val, re.IGNORECASE) or \
                   re.search(pattern, attr, re.IGNORECASE):
                    is_junk = True
                    break
            if is_junk:
                logger.info(f"Filtered junk claim: attr='{attr}', value='{val[:50]}'")
                continue
            filtered.append(claim)
        return filtered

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
        sql_verifier: Optional[Any] = None,
        entity_context: Optional[Dict[str, Any]] = None,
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
            polarity=claim.get("polarity", "positive"),
            hedging=bool(claim.get("hedging", False)),
            context_qualifier=claim.get("context_qualifier"),
        )

        if extracted_value is None:
            result.verdict = "unmatched"
            result.resolution_path = "no_value"
            result.explanation = f"Claim '{attribute}' has no extracted value."
            return result

        # Hedging-aware tolerance: claims using approximate language ("approximately",
        # "roughly", "around", "estimated", etc.) are compared with a wider tolerance
        # band to prevent false failures when the agent is correctly conveying
        # a ballpark figure. Multiplier 2.5× gives enough room for genuine hedges
        # without letting wild mismatches through.
        effective_tolerance = tolerance * 2.5 if result.hedging else tolerance

        # Build GT field name list for suggestions
        if is_pivoted and metric_col:
            all_gt_field_names = sorted({
                str(row.get(metric_col, "")).strip()
                for row in gt_rows
                if row.get(metric_col) and str(row.get(metric_col, "")).strip()
            })
        elif gt_columns:
            all_gt_field_names = gt_columns
        else:
            all_gt_field_names = []

        resolution_steps: List[str] = []

        # ── SQL fast-path (flat structured tables only) ────────────
        # Runs before fuzzy matching. Returns None when it can't handle
        # the claim — execution falls through to the existing path.
        if sql_verifier is not None:
            try:
                sql_result = sql_verifier.verify(claim, entity_context)
                if sql_result is not None:
                    result.verdict = sql_result["verdict"]
                    result.matched_gt_value = sql_result.get("matched_gt_value")
                    result.match_method = sql_result["match_method"]
                    result.explanation = sql_result.get("explanation", "")
                    result.sql_query = sql_result.get("sql_query")
                    result.resolution_path = f"sql_verify -> {sql_result['match_method']}"
                    return result
            except Exception as _sql_err:
                logger.warning(f"SQL verifier error for claim '{attribute}': {_sql_err}")

        # Try structured verification (if we have tabular GT)
        if content_mode in ("structured", "mixed") and gt_rows:
            resolution_steps.append("structured_verify")
            structured_result = self._verify_structured(
                claim_type=claim_type,
                attribute=attribute,
                extracted_value=extracted_value,
                period_context=period_context,
                gt_rows=gt_rows,
                gt_columns=gt_columns,
                synonym_map=synonym_map,
                metric_resolution_map=metric_resolution_map,
                tolerance=effective_tolerance,
                tolerance_mode=tolerance_mode,
                is_pivoted=is_pivoted,
                metric_col=metric_col,
                value_col=value_col,
                unit=unit,
            )
            if structured_result:
                result.matched_gt_value = structured_result["matched_gt_value"]
                result.verdict = structured_result["verdict"]
                result.match_method = structured_result["match_method"]
                result.delta = structured_result.get("delta")
                result.delta_percent = structured_result.get("delta_percent")
                result.matched_row_index = structured_result.get("matched_row_index")
                result.matched_column = structured_result.get("matched_column")

                # Multi-doc provenance: find _source_doc from matched GT row
                result.source_document = self._find_source_doc(
                    attribute=attribute,
                    matched_value=structured_result["matched_gt_value"],
                    gt_rows=gt_rows,
                    gt_columns=gt_columns,
                    synonym_map=synonym_map or {},
                    metric_resolution_map=metric_resolution_map,
                    is_pivoted=is_pivoted,
                    metric_col=metric_col,
                    value_col=value_col,
                )

                # Fallback: if _find_source_doc couldn't resolve (e.g., value-first match
                # where attribute name doesn't resolve), use the matched row directly
                if result.source_document is None and result.matched_row_index is not None:
                    try:
                        source_doc = gt_rows[result.matched_row_index].get("_source_doc")
                        if source_doc:
                            result.source_document = source_doc
                    except (IndexError, TypeError):
                        pass

                # GT-005: Build resolution path and explanation
                method = structured_result["match_method"]
                resolution_steps.append(f"lookup({attribute}, {period_context})")
                resolution_steps.append(f"{claim_type}_compare({method})")
                if result.verdict == "pass":
                    if result.delta is not None:
                        result.explanation = (
                            f"Claim '{attribute}' = {extracted_value} matches GT "
                            f"value {result.matched_gt_value} via {method} "
                            f"(delta={result.delta}, delta%={result.delta_percent}%)."
                        )
                    else:
                        result.explanation = (
                            f"Claim '{attribute}' = {extracted_value} matches GT "
                            f"value {result.matched_gt_value} via {method}."
                        )
                elif result.verdict == "fail":
                    result.explanation = (
                        f"Claim '{attribute}' = {extracted_value} does NOT match GT "
                        f"value {result.matched_gt_value} via {method}."
                    )
                    if result.delta is not None:
                        result.explanation += (
                            f" Delta={result.delta}, delta%={result.delta_percent}%."
                        )

        # ── New: Try extended verifiers for unmatched claims ─────
        if result.verdict == "unmatched" and content_mode in ("structured", "mixed") and gt_rows:
            ext_result = self._try_extended_verifiers(
                claim=claim,
                gt_rows=gt_rows,
                gt_columns=gt_columns,
                synonym_map=synonym_map or {},
                metric_resolution_map=metric_resolution_map,
                tolerance=effective_tolerance,
                tolerance_mode=tolerance_mode,
                is_pivoted=is_pivoted,
                metric_col=metric_col,
                value_col=value_col,
            )
            if ext_result is not None:
                result.matched_gt_value = ext_result.get("matched_gt_value")
                result.verdict = ext_result.get("verdict", "unmatched")
                result.match_method = ext_result.get("match_method")
                result.delta = ext_result.get("delta")
                result.delta_percent = ext_result.get("delta_percent")
                result.explanation = ext_result.get("explanation")
                resolution_steps.append(f"extended_verifier({result.match_method})")

        # GT-005: Populate resolution_path
        result.resolution_path = " -> ".join(resolution_steps) if resolution_steps else None

        # GT-006: For unmatched claims, compute suggestions from GT field names
        if result.verdict == "unmatched" and attribute and all_gt_field_names:
            suggestions = self._compute_suggestions(attribute, all_gt_field_names)
            if suggestions:
                result.suggestions = suggestions
                result.explanation = (
                    f"Claim '{attribute}' could not be matched to any ground truth field. "
                    f"Did you mean: {', '.join(suggestions)}?"
                )
            else:
                result.explanation = (
                    f"Claim '{attribute}' could not be matched to any ground truth field."
                )

        # Diagnose WHY a claim is unmatched so users can act on it.
        # We distinguish attribute-resolution failure (wrong column name) from value-not-found
        # (column resolved but value absent) — these require different fixes.
        if result.verdict == "unmatched":
            if not (content_mode in ("structured", "mixed") and gt_rows):
                result.unmatched_reason = "no_structured_gt"
            else:
                # Quick re-check of attribute resolution to determine failure mode.
                # _resolve_synonym is CPU-only and O(n_columns) — fast enough here.
                if is_pivoted and metric_col:
                    _metric_vals = list({
                        str(row.get(metric_col, "")).strip()
                        for row in gt_rows if row.get(metric_col)
                    })
                    _resolved = self._resolve_synonym(
                        attribute, synonym_map, _metric_vals, metric_resolution_map
                    )
                else:
                    _resolved = self._resolve_synonym(
                        attribute, synonym_map, gt_columns, metric_resolution_map
                    )
                result.unmatched_reason = (
                    "value_not_in_gt" if _resolved else "attribute_not_resolved"
                )

        return result

    # ── Extended verifiers (new module integration) ────────

    def _try_extended_verifiers(
        self,
        claim: Dict[str, Any],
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
        Try extended verifiers from claim_verifiers module for unmatched claims.

        Attempts verifiers in order of specificity:
        1. Negative/absence claims (polarity: "negative")
        2. Comparative claims (claim_type: "comparative")
        3. Range claims (claim_type: "range")
        4. Trend claims (claim_type: "trend")
        5. Ordinal claims (claim_type: "ordinal")
        6. Qualified claims (has context_qualifier)
        7. Derived claims (catch-all for computed metrics)

        Returns the first successful verifier result, or None.
        """
        verifiers = _get_claim_verifiers()
        if verifiers is None:
            return None

        claim_type = claim.get("claim_type", "text")
        polarity = claim.get("polarity", "positive")
        context_qualifier = claim.get("context_qualifier")
        attribute = claim.get("attribute", "")

        # Resolve the attribute to a GT field for verifiers that need it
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

        result: Optional[Dict[str, Any]] = None

        try:
            # 1. Negative/absence claims
            if polarity == "negative" and result is None:
                result = verifiers.verify_negative_claim(
                    claim, gt_rows, gt_columns, resolved,
                )

            # 2. Comparative claims
            if claim_type == "comparative" and result is None:
                result = verifiers.verify_comparative_claim(
                    claim, gt_rows, gt_columns, synonym_map,
                    tolerance, tolerance_mode, is_pivoted, metric_col, value_col,
                )

            # 3. Range claims
            if claim_type == "range" and result is None:
                # Range verifier needs a gt_value — look it up
                gt_value = None
                if resolved:
                    gt_value = self._lookup_ground_truth(
                        resolved, claim.get("period_context"),
                        gt_rows, is_pivoted, metric_col, value_col,
                    )
                if gt_value is not None:
                    result = verifiers.verify_range_claim(
                        claim, gt_value, tolerance, tolerance_mode,
                    )

            # 4. Trend claims
            if claim_type == "trend" and result is None:
                result = verifiers.verify_trend_claim(
                    claim, gt_rows, gt_columns,
                    is_pivoted, metric_col, value_col, tolerance,
                )

            # 5. Ordinal claims
            if claim_type == "ordinal" and result is None:
                result = verifiers.verify_ordinal_claim(
                    claim, gt_rows, gt_columns,
                    is_pivoted, metric_col, value_col,
                )

            # 6. Qualified claims (GAAP/non-GAAP)
            if context_qualifier and result is None:
                result = verifiers.verify_qualified_claim(
                    claim, gt_rows, gt_columns,
                    resolved, is_pivoted, metric_col,
                )

            # 7. Derived claims (catch-all)
            if result is None:
                result = verifiers.verify_derived_claim(
                    claim, gt_rows, gt_columns, synonym_map,
                    tolerance, tolerance_mode, is_pivoted, metric_col, value_col,
                )

        except Exception:
            logger.exception(
                "Extended verifier error for claim '%s'", attribute,
            )

        return result

    # ── Multi-doc source document lookup ────────────────────

    def _find_source_doc(
        self,
        attribute: str,
        matched_value: Any,
        gt_rows: List[Dict[str, Any]],
        gt_columns: List[str],
        synonym_map: Dict[str, List[str]],
        metric_resolution_map: Dict[str, Optional[str]],
        is_pivoted: bool,
        metric_col: Optional[str],
        value_col: Optional[str],
    ) -> Optional[str]:
        """Find the _source_doc tag from the GT row that produced matched_value.

        Returns the source document filename or None if not tagged (single-doc GT).
        """
        if not attribute:
            return None

        # Resolve attribute to GT column/metric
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
            return None

        def _normalize_for_compare(val: Any) -> Any:
            try:
                return float(val)
            except (ValueError, TypeError):
                return str(val).strip().lower()

        # Scan rows for the one that matches resolved attribute + matched value
        if is_pivoted and metric_col and value_col:
            resolved_lower = resolved.strip().lower()
            normalized_matched = _normalize_for_compare(matched_value)
            for row in gt_rows:
                if str(row.get(metric_col, "")).strip().lower() == resolved_lower:
                    row_val = row.get(value_col)
                    if row_val is not None and _normalize_for_compare(row_val) == normalized_matched:
                        return row.get("_source_doc")
            # Fallback: return first matching row's source
            for row in gt_rows:
                if str(row.get(metric_col, "")).strip().lower() == resolved_lower:
                    return row.get("_source_doc")
        else:
            resolved_stripped = resolved.strip()
            normalized_matched = _normalize_for_compare(matched_value)
            for row in gt_rows:
                val = row.get(resolved) or row.get(resolved_stripped)
                if val is not None and _normalize_for_compare(val) == normalized_matched:
                    return row.get("_source_doc")
            # Fallback
            for row in gt_rows:
                if row.get(resolved) is not None or row.get(resolved_stripped) is not None:
                    return row.get("_source_doc")

        return None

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
        unit: Optional[str] = None,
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
            # Fallback 1: metadata column check (existing, for pivoted data)
            if is_pivoted and gt_rows:
                meta_result = self._verify_metadata_claim(
                    attribute, extracted_value, claim_type, gt_rows,
                    metric_col, value_col,
                )
                if meta_result is not None:
                    return meta_result

            # Fallback 2: value-first search (search GT cells for the claim's value)
            return GroundedEvaluator._value_first_search(
                claim_type=claim_type,
                attribute=attribute,
                extracted_value=extracted_value,
                period_context=period_context,
                gt_rows=gt_rows,
                gt_columns=gt_columns,
                tolerance=tolerance,
                tolerance_mode=tolerance_mode,
                is_pivoted=is_pivoted,
                metric_col=metric_col,
                value_col=value_col,
            )

        # Lookup the GT value
        gt_value_raw = self._lookup_ground_truth(
            resolved, period_context, gt_rows, is_pivoted, metric_col, value_col
        )

        if gt_value_raw is None:
            # Attribute resolved but value not in expected location — try value-first
            return GroundedEvaluator._value_first_search(
                claim_type=claim_type,
                attribute=attribute,
                extracted_value=extracted_value,
                period_context=period_context,
                gt_rows=gt_rows,
                gt_columns=gt_columns,
                tolerance=tolerance,
                tolerance_mode=tolerance_mode,
                is_pivoted=is_pivoted,
                metric_col=metric_col,
                value_col=value_col,
            )

        # Type-aware comparison
        if claim_type == "numeric":
            compare_result = self._compare_numeric(
                extracted_value, gt_value_raw, tolerance, tolerance_mode, unit=unit,
            )
        elif claim_type == "boolean":
            compare_result = self._compare_boolean(extracted_value, gt_value_raw)
        elif claim_type == "date":
            compare_result = self._compare_date(extracted_value, gt_value_raw)
        elif claim_type == "list":
            compare_result = self._compare_list(extracted_value, gt_value_raw)
        else:
            # categorical, text — string comparison
            compare_result = self._compare_string(extracted_value, gt_value_raw)

        # For multi-row GT with list claims: if the LLM extracted a list of values
        # (e.g., Title = ['Q1 Earnings Call', 'Investor Meeting', 'Annual Conference']),
        # verify each item exists in the resolved column across all GT rows.
        if (
            compare_result
            and compare_result.get("verdict") == "fail"
            and claim_type == "list"
            and resolved
            and len(gt_rows) > 1
            and isinstance(extracted_value, list)
        ):
            all_gt_vals = set()
            for row in gt_rows:
                val = row.get(resolved)
                if val is not None:
                    all_gt_vals.add(str(val).strip().lower())
            ext_items = [str(v).strip().lower() for v in extracted_value]
            if ext_items and all(item in all_gt_vals for item in ext_items):
                all_gt_display = [str(row.get(resolved, "")) for row in gt_rows if row.get(resolved)]
                compare_result = {
                    "verdict": "pass",
                    "matched_gt_value": "; ".join(all_gt_display),
                    "match_method": "list_multi_row",
                }

        # For multi-row GT: if comparison failed, the resolved column may have
        # the right value in a different row. Fall back to value-first search
        # which scans all rows.
        if compare_result and compare_result.get("verdict") == "fail" and len(gt_rows) > 1:
            vfs_result = GroundedEvaluator._value_first_search(
                claim_type=claim_type,
                attribute=attribute,
                extracted_value=extracted_value,
                period_context=period_context,
                gt_rows=gt_rows,
                gt_columns=gt_columns,
                tolerance=tolerance,
                tolerance_mode=tolerance_mode,
                is_pivoted=is_pivoted,
                metric_col=metric_col,
                value_col=value_col,
            )
            if vfs_result and vfs_result.get("verdict") == "pass":
                return vfs_result

        return compare_result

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

    # ── Value-first search (fallback: scan all GT cells) ─────

    @staticmethod
    def _value_first_search(
        claim_type: str,
        attribute: str,
        extracted_value: Any,
        period_context: Optional[str],
        gt_rows: List[Dict[str, Any]],
        gt_columns: List[str],
        tolerance: float,
        tolerance_mode: str,
        is_pivoted: bool,
        metric_col: Optional[str],
        value_col: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        """
        Fallback search: scan every cell in the GT for the claim's value.

        Used when attribute-based resolution fails. Finds cells matching the
        extracted value, then disambiguates using column-name affinity and
        period context scoring.

        Returns a result dict with verdict/matched_gt_value/match_method or None.
        """
        from datetime import datetime as _dt

        if extracted_value is None or not gt_rows:
            return None

        extracted_str = str(extracted_value).strip()
        if not extracted_str:
            return None

        # Guard: for very short strings or common numerics, require column affinity
        is_short_or_common = False
        if len(extracted_str) <= 2:
            is_short_or_common = True
        else:
            try:
                fval = float(extracted_str)
                if fval in (0, 1, -1, 0.0, 1.0, -1.0):
                    is_short_or_common = True
            except (ValueError, TypeError):
                pass

        # Boolean claims are inherently common (True/False appear in many columns)
        # — require column affinity to avoid false positives
        if claim_type == "boolean":
            is_short_or_common = True

        attr_norm = GroundedEvaluator._normalize_metric_name(attribute) if attribute else ""
        attr_tokens = set(attr_norm.split()) - {
            "the", "a", "an", "of", "to", "and", "for", "in", "on", "is",
        }

        # Precompute extracted value in different forms
        ext_float = GroundedEvaluator._to_float(extracted_value)
        ext_str_lower = extracted_str.lower()
        ext_bool: Optional[bool] = None
        truthy = {"true", "yes", "1", "y"}
        falsy = {"false", "no", "0", "n"}
        if ext_str_lower in truthy:
            ext_bool = True
        elif ext_str_lower in falsy:
            ext_bool = False

        # Scan all cells
        hits: List[Tuple[int, str, Any, str]] = []  # (row_idx, col_name, cell_value, match_quality)

        for row_idx, row in enumerate(gt_rows):
            for col in gt_columns:
                # Skip internal columns
                if col.startswith("_"):
                    continue
                # For pivoted GT, don't match against the metric name column
                if is_pivoted and metric_col and col == metric_col:
                    continue

                cell_val = row.get(col)
                if cell_val is None:
                    continue

                cell_str = str(cell_val).strip()
                if not cell_str or cell_str.lower() in ("nan", "none", ""):
                    continue

                match_quality: Optional[str] = None

                # Try numeric match
                if ext_float is not None and claim_type in ("numeric", "text", "categorical"):
                    cell_float = GroundedEvaluator._to_float(cell_val)
                    if cell_float is not None:
                        if cell_float == 0 and ext_float == 0:
                            match_quality = "numeric_exact"
                        elif cell_float != 0:
                            delta = ext_float - cell_float
                            if tolerance_mode == "percent":
                                delta_pct = abs(delta / abs(cell_float)) * 100
                                if delta_pct <= tolerance:
                                    match_quality = "numeric_exact" if delta == 0 else "numeric_tolerance"
                            else:
                                if abs(delta) <= tolerance:
                                    match_quality = "numeric_exact" if delta == 0 else "numeric_tolerance"

                # Try boolean match
                if match_quality is None and ext_bool is not None and claim_type in ("boolean", "text"):
                    cell_lower = cell_str.lower()
                    cell_bool: Optional[bool] = None
                    if cell_lower in truthy:
                        cell_bool = True
                    elif cell_lower in falsy:
                        cell_bool = False
                    if cell_bool is not None and cell_bool == ext_bool:
                        match_quality = "boolean"

                # Try string match
                if match_quality is None:
                    cell_lower = cell_str.lower()
                    if ext_str_lower == cell_lower:
                        match_quality = "string_exact"
                    else:
                        # Normalized match
                        ext_norm = re.sub(r'[^a-z0-9\s]', '', ext_str_lower).strip()
                        cell_norm = re.sub(r'[^a-z0-9\s]', '', cell_lower).strip()
                        if ext_norm and cell_norm and ext_norm == cell_norm:
                            match_quality = "string_normalized"

                # Try date match
                if match_quality is None and claim_type == "date":
                    date_fmts = (
                        "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%B %d, %Y",
                        "%b %d, %Y", "%Y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
                    )

                    def _try_parse(v: str) -> Optional[Any]:
                        v = v.strip()
                        for fmt in date_fmts:
                            try:
                                return _dt.strptime(v, fmt)
                            except ValueError:
                                continue
                        return None

                    ext_date = _try_parse(extracted_str)
                    cell_date = _try_parse(cell_str)
                    if ext_date is not None and cell_date is not None:
                        if ext_date.date() == cell_date.date():
                            match_quality = "date_exact"

                if match_quality is not None:
                    hits.append((row_idx, col, cell_val, match_quality))

        if not hits:
            return None

        # Guard: for short/common values, require column affinity
        if is_short_or_common and attr_tokens:
            filtered_hits = []
            for row_idx, col_name, cell_val, mq in hits:
                col_norm = GroundedEvaluator._normalize_metric_name(col_name)
                col_tokens = set(col_norm.split()) - {
                    "the", "a", "an", "of", "to", "and", "for", "in", "on", "is",
                }
                if attr_tokens & col_tokens:
                    filtered_hits.append((row_idx, col_name, cell_val, mq))
            if not filtered_hits:
                return None
            hits = filtered_hits
        elif is_short_or_common and not attr_tokens:
            return None

        # Disambiguation: score each hit
        def _score_hit(hit: Tuple[int, str, Any, str]) -> float:
            row_idx, col_name, cell_val, mq = hit
            score = 0.0

            # Column-name affinity: token overlap with attribute
            if attr_tokens:
                col_norm = GroundedEvaluator._normalize_metric_name(col_name)
                col_tokens = set(col_norm.split()) - {
                    "the", "a", "an", "of", "to", "and", "for", "in", "on", "is",
                }
                if col_tokens:
                    overlap = len(attr_tokens & col_tokens)
                    score += overlap * 10

            # Match quality bonus
            quality_scores = {
                "numeric_exact": 5, "string_exact": 5, "date_exact": 5,
                "boolean": 4, "numeric_tolerance": 3, "string_normalized": 3,
            }
            score += quality_scores.get(mq, 0)

            # Context scoring for row
            if period_context and gt_rows:
                skip_cols: set = set()
                if metric_col:
                    skip_cols.add(metric_col)
                if value_col:
                    skip_cols.add(value_col)
                ctx_score = GroundedEvaluator._context_score(
                    gt_rows[row_idx], period_context, skip_cols,
                )
                score += ctx_score

            return score

        scored_hits = [(h, _score_hit(h)) for h in hits]
        scored_hits.sort(key=lambda x: -x[1])
        best_hit = scored_hits[0][0]
        row_idx, col_name, cell_val, mq = best_hit

        # Build result
        result: Dict[str, Any] = {
            "verdict": "pass",
            "matched_gt_value": cell_val,
            "match_method": "value_first_search",
            "matched_row_index": row_idx,
            "matched_column": col_name,
        }

        # Add delta info for numeric matches
        if ext_float is not None and mq in ("numeric_exact", "numeric_tolerance"):
            cell_float = GroundedEvaluator._to_float(cell_val)
            if cell_float is not None:
                delta = ext_float - cell_float
                result["delta"] = round(delta, 6)
                result["delta_percent"] = round(abs(delta / cell_float) * 100, 4) if cell_float != 0 else None

        return result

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

        max_gt_len = 120000

        # ── New: RAG chunking for large documents ─────────────
        use_rag = (
            _GTIndexBuilder is not None
            and len(gt_raw_text) > max_gt_len
        )

        if use_rag:
            # Use RAG-style chunking: split by document markers, chunk each
            # segment with its source_document, then combine for retrieval
            builder = _GTIndexBuilder()
            doc_segments = _split_by_document_markers(gt_raw_text)
            all_chunks: list = []
            for seg_doc, seg_text in doc_segments:
                seg_chunks = builder._chunk_text(seg_text, source_document=seg_doc)
                all_chunks.extend(seg_chunks)
            # Fallback: if no markers found, chunk without source tagging
            if not all_chunks:
                all_chunks = builder._chunk_text(gt_raw_text)

            per_claim_gt: List[str] = []
            per_claim_source_docs: List[Optional[str]] = []
            for claim in claims:
                relevant = builder.retrieve_relevant_chunks(all_chunks, claim, top_k=3)
                per_claim_gt.append(
                    "\n\n---\n\n".join(chunk.text for chunk in relevant)
                )
                # Extract source_document from the top relevant chunk
                source_docs = [
                    c.source_document for c in relevant
                    if c.source_document
                ]
                per_claim_source_docs.append(source_docs[0] if source_docs else None)
        else:
            per_claim_gt = None  # type: ignore[assignment]
            per_claim_source_docs = []  # type: ignore[assignment]

        if not use_rag:
            if len(gt_raw_text) > max_gt_len:
                gt_text_trimmed = gt_raw_text[:max_gt_len] + "\n\n[...truncated at 120K chars...]"
            else:
                gt_text_trimmed = gt_raw_text

        # Build claims list
        claims_text = []
        for i, claim in enumerate(claims):
            claim_block = (
                f"Claim {i}:\n"
                f"  Type: {claim.get('claim_type', 'text')}\n"
                f"  Attribute: {claim.get('attribute', 'N/A')}\n"
                f"  Value: {claim.get('value')}\n"
                f"  Quote: \"{claim.get('quote', 'N/A')}\""
            )
            if use_rag:
                # Append per-claim relevant GT context
                claim_block += f"\n  Relevant GT context:\n{per_claim_gt[i]}"
            claims_text.append(claim_block)

        if use_rag:
            user_prompt = (
                f"Claims to verify ({len(claims)} total):\n\n"
                + "\n\n".join(claims_text)
                + "\n\nNote: Each claim includes its most relevant ground truth excerpts above."
            )
        else:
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

                # Hallucination guard: a pass/fail verdict with no cited excerpt means the
                # LLM couldn't actually find supporting text and is guessing. Downgrade to
                # unmatched so it falls back to the "not found in GT" path rather than a
                # fabricated confirmation.
                relevant_excerpt = str(item.get("relevant_excerpt") or "").strip()
                if verdict in ("pass", "fail") and not relevant_excerpt:
                    logger.warning(
                        f"Semantic claim {idx}: verdict='{verdict}' with no relevant_excerpt "
                        f"— downgrading to 'unmatched' to prevent hallucination"
                    )
                    verdict = "unmatched"
                    relevant_excerpt = ""

                result_entry: Dict[str, Any] = {
                    "verdict": verdict,
                    "matched_gt_value": item.get("matched_gt_value"),
                    "relevant_excerpt": relevant_excerpt or None,
                    "explanation": item.get("reasoning") or None,
                }
                # Multi-doc provenance: attach source_document
                if use_rag and per_claim_source_docs and 0 <= idx < len(per_claim_source_docs):
                    result_entry["source_document"] = per_claim_source_docs[idx]
                elif not use_rag:
                    # Non-RAG path: infer source from matched_gt_value
                    matched_val = item.get("matched_gt_value")
                    if matched_val is not None:
                        inferred = _infer_source_from_text(str(matched_val), gt_raw_text)
                        if inferred:
                            result_entry["source_document"] = inferred
                indexed[idx] = result_entry

            # Return in order, None for any missing
            return [indexed.get(i) for i in range(len(claims))]

        except Exception as e:
            logger.error(f"Semantic batch verification failed: {e}")
            return [None] * len(claims)

    # ── Type-aware comparators ───────────────────────────────

    @staticmethod
    def _compare_numeric(
        extracted: Any, gt_raw: Any, tolerance: float, mode: str,
        unit: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Compare numeric values with tolerance, handling %/decimal collisions."""
        ext_float = GroundedEvaluator._to_float(extracted)
        gt_float = GroundedEvaluator._to_float(gt_raw)

        if ext_float is None or gt_float is None:
            return None

        # GT-024: Percentage/Decimal collision resolution
        # Case 1: extracted has unit % and GT is between -1 and 1 (exclusive)
        #   → GT is likely a decimal (e.g., 0.7515 meaning 75.15%), multiply GT by 100
        if unit == "%" and -1 < gt_float < 1 and gt_float != 0:
            gt_float = gt_float * 100

        # Case 2: extracted has no unit, is between 0 and 1, and GT is > 1 and < 100
        #   → extracted is likely a decimal (e.g., 0.7515), GT is percentage (75.15)
        #   → multiply extracted by 100
        if not unit and 0 < ext_float < 1 and gt_float > 1 and gt_float < 100:
            ext_float = ext_float * 100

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

        # Token overlap: if most meaningful words match, it's the same fact
        # (handles "discussing Q1 results" vs "Discussed Q1 results")
        ext_tokens = set(ext_norm.split()) - {"the", "a", "an", "of", "to", "and", "for", "in", "on", "is", "it", "was", "were", "are", "be"}
        gt_tokens = set(gt_norm.split()) - {"the", "a", "an", "of", "to", "and", "for", "in", "on", "is", "it", "was", "were", "are", "be"}
        if ext_tokens and gt_tokens:
            overlap = ext_tokens & gt_tokens
            union = ext_tokens | gt_tokens
            if len(overlap) / len(union) >= 0.6:
                return {"verdict": "pass", "matched_gt_value": gt_raw, "match_method": "token_overlap"}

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
        async with httpx.AsyncClient(timeout=120) as client:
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
        async with httpx.AsyncClient(timeout=120) as client:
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

    # ── Confusion guards (GT-050) ────────────────────────────

    # Pairs of metrics that must NOT be cross-matched.
    # Each tuple: (metric_a_normalized, metric_b_normalized)
    _CONFUSION_PAIRS = {
        ("gross margin", "gross profit"),
        ("ebit", "ebitda"),
        ("ebitda", "adjusted ebitda"),
        ("basic eps", "diluted eps"),
        ("eps", "diluted eps"),
        ("revenue", "net revenue"),
        ("revenue", "gross revenue"),
        ("total revenue", "net revenue"),
        ("operating income", "adjusted operating income"),
        ("net income", "adjusted net income"),
        ("operating margin", "ebitda margin"),
    }

    @staticmethod
    def _is_confused_pair(name_a: str, name_b: str) -> bool:
        """Check if two metric names form a known confusion pair."""
        a_norm = GroundedEvaluator._normalize_metric_name(name_a)
        b_norm = GroundedEvaluator._normalize_metric_name(name_b)
        for pair_a, pair_b in GroundedEvaluator._CONFUSION_PAIRS:
            # Check if one name matches pair_a and the other matches pair_b
            if (pair_a in a_norm and pair_b in b_norm) or \
               (pair_b in a_norm and pair_a in b_norm):
                return True
            # Also check exact matches
            if (a_norm == pair_a and b_norm == pair_b) or \
               (a_norm == pair_b and b_norm == pair_a):
                return True
        return False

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
                        # GT-050: confusion guard
                        if GroundedEvaluator._is_confused_pair(attribute, gt):
                            continue
                        return gt
                    if name_norm and gt_norm:
                        shorter = min(len(name_norm), len(gt_norm))
                        longer = max(len(name_norm), len(gt_norm))
                        if shorter > 0 and shorter / longer >= 0.5:
                            if name_norm in gt_norm or gt_norm in name_norm:
                                # GT-050: confusion guard
                                if GroundedEvaluator._is_confused_pair(attribute, gt):
                                    continue
                                return gt
            return resolved_canonical

        # 4. Guarded fuzzy substring (no dictionary available)
        for gt in gt_names:
            gt_norm = GroundedEvaluator._normalize_metric_name(gt)
            if not gt_norm or not attr_norm:
                continue
            # GT-050: confusion guard
            if GroundedEvaluator._is_confused_pair(attribute, gt):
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

    # ── Suggestion computation (GT-006) ─────────────────────

    @staticmethod
    def _compute_suggestions(
        attribute: str, gt_field_names: List[str], top_n: int = 3, threshold: float = 0.4,
    ) -> List[str]:
        """
        Compute top N GT field name suggestions for an unmatched claim attribute
        using token overlap similarity.
        """
        attr_tokens = set(GroundedEvaluator._normalize_metric_name(attribute).split())
        if not attr_tokens:
            return []

        scored: List[Tuple[float, str]] = []
        for gt_name in gt_field_names:
            gt_tokens = set(GroundedEvaluator._normalize_metric_name(gt_name).split())
            if not gt_tokens:
                continue
            overlap = attr_tokens & gt_tokens
            # Jaccard-like similarity: overlap / union
            union = attr_tokens | gt_tokens
            similarity = len(overlap) / len(union) if union else 0
            if similarity >= threshold:
                scored.append((similarity, gt_name))

        scored.sort(key=lambda x: -x[0])
        return [name for _, name in scored[:top_n]]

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
            # Collect ALL rows matching this metric (whitespace-tolerant)
            resolved_lower = resolved.strip().lower()
            matching_rows = [
                row for row in gt_rows
                if str(row.get(metric_col, "")).strip().lower() == resolved_lower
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

            # GT-044: Instead of returning arbitrary first row, try to find
            # the most recent period by looking for date-like values in metadata columns
            skip_cols = {metric_col, value_col}
            best_date_row = GroundedEvaluator._pick_most_recent_row(
                matching_rows, skip_cols,
            )
            if best_date_row is not None:
                return best_date_row.get(value_col)

            # No date column found — return None to let semantic fallback handle it
            return None
        else:
            # Try exact key match first
            for row in gt_rows:
                val = row.get(resolved)
                if val is not None:
                    return val
            # Fallback: try whitespace-stripped column name matching
            # (handles "Revenue " vs "Revenue" from sloppy CSVs)
            resolved_stripped = resolved.strip()
            for row in gt_rows:
                for col_key, col_val in row.items():
                    if col_key.strip() == resolved_stripped and col_val is not None:
                        return col_val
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

            # ── Period normalization bonus ─────────────────────────
            # When the claim's context string and a cell value both parse to
            # the same normalized period (e.g., "Q2 FY25" == "Q2 2025"),
            # grant a bonus so the right GT row wins the disambiguation race.
            # This is purely additive — returns 0 when either side can't be
            # parsed, so existing token-based scoring is unaffected.
            if _period_match_score is not None:
                period_bonus = _period_match_score(context, val_str)
                if period_bonus > 0:
                    score += period_bonus

        return score

    @staticmethod
    def _pick_most_recent_row(
        rows: List[Dict[str, Any]],
        skip_cols: set,
    ) -> Optional[Dict[str, Any]]:
        """
        GT-044: Among multiple matching rows, pick the one with the most recent
        date-like value in any metadata column. Returns None if no date column found.
        """
        from datetime import datetime as _dt

        date_formats = (
            "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f",
            "%B %d, %Y", "%b %d, %Y", "%Y/%m/%d",
        )

        def try_parse_date(val_str: str) -> Optional[_dt]:
            val_str = val_str.strip()
            if not val_str or val_str.lower() in ("nan", "none", ""):
                return None
            for fmt in date_formats:
                try:
                    return _dt.strptime(val_str, fmt)
                except ValueError:
                    continue
            # Try extracting a date substring (e.g., "2024-07-28 00:00:00.000")
            m = re.search(r'(\d{4}-\d{2}-\d{2})', val_str)
            if m:
                try:
                    return _dt.strptime(m.group(1), "%Y-%m-%d")
                except ValueError:
                    pass
            return None

        # Find any metadata column that contains parseable dates
        if not rows:
            return None

        all_cols = [c for c in rows[0].keys() if c not in skip_cols]

        for col in all_cols:
            # Check if this column has date-like values
            parsed_dates: List[Tuple[Optional[_dt], Dict[str, Any]]] = []
            has_any_date = False
            for row in rows:
                val = row.get(col)
                if val is None:
                    parsed_dates.append((None, row))
                    continue
                d = try_parse_date(str(val))
                if d is not None:
                    has_any_date = True
                parsed_dates.append((d, row))

            if not has_any_date:
                continue

            # This column has dates — pick the row with the most recent one
            best_date = None
            best_row = None
            for d, row in parsed_dates:
                if d is not None and (best_date is None or d > best_date):
                    best_date = d
                    best_row = row

            if best_row is not None:
                return best_row

        return None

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
        if not s or s.lower() in ("nan", "none", "n/a", "na", "-", "\u2014", "\u2013", "", "nm", "n.m.", "n.m",
                                    "not meaningful", "not applicable", "n/m", "#n/a", "#value!",
                                    "#div/0!", "#ref!", "null"):
            return None

        is_negative = False
        if s.startswith("(") and s.endswith(")"):
            s = s[1:-1].strip()
            is_negative = True
        elif s.endswith(")") and "(" not in s:
            # Handle trailing ) without opening ( more leniently — just strip it
            s = s.rstrip(")").strip()
        if s.startswith("-"):
            s = s[1:].strip()
            is_negative = True
        elif s.startswith("(") and not s.endswith(")"):
            # Opening paren without close — treat as negative
            s = s[1:].strip()
            is_negative = True

        s = re.sub(r'[\u20ac$\u00a3\u00a5\u20b9\u20a9\u20ab\u0e3f\u20ae\u20b1\u20b2\u20b4\u20b5\u20b8\u20ba\u20bc\u20bd\ufdfc\s]', '', s)
        s = s.rstrip('%')
        s = s.replace(",", "")

        multiplier = 1.0

        # Extended suffix parsing: multi-char suffixes first, then single-char
        # Case-insensitive: mn → 1e6, bn → 1e9
        # Case-sensitive: MM → 1e6, BN → 1e9
        # Multiples suffix: x (strip and return number)
        # Basis points: bps, bp (parse as number, no conversion)
        multi_suffix_match = re.match(
            r'^([\d.]+)\s*(mn|MM|bn|BN|bps|bp|x)\s*$', s
        )
        if not multi_suffix_match:
            # Also try case-insensitive for mn/bn
            multi_suffix_match = re.match(
                r'^([\d.]+)\s*(mn|bn)\s*$', s, re.IGNORECASE
            )

        if multi_suffix_match:
            s = multi_suffix_match.group(1)
            sfx = multi_suffix_match.group(2)
            sfx_lower = sfx.lower()
            if sfx_lower == "mn" or sfx == "MM":
                multiplier = 1e6
            elif sfx_lower == "bn" or sfx == "BN":
                multiplier = 1e9
            elif sfx_lower in ("bps", "bp"):
                multiplier = 1.0  # basis points: just the number
            elif sfx_lower == "x":
                multiplier = 1.0  # multiples: strip x, return number
        else:
            # Single-char suffixes: K, M, B, T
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
