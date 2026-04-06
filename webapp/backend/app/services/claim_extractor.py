"""
Claim Extractor — Multi-stage per-sentence claim extraction pipeline.

Faithfully implements the Claimify methodology (Appendix D and N):

  Stage 0: Sentence splitting + context windows
  Stage 1: Selection — filter non-verifiable sentences (batches of 5)
  Stage 2: Disambiguation — resolve pronouns/ambiguity (single batch)
  Stage 3: Decomposition — extract MaxClarifiedSentence + propositions,
           then type them into structured claims (batches of 5)
  Stage 4: Entailment heuristic — substring check (no LLM call)

Context windows per Appendix D:
  - Selection:      p=5, f=5 (preceding AND following)
  - Disambiguation: p=5, f=0
  - Decomposition:  p=5, f=0

The output is compatible with the existing claim schema used by
claim_normalizer, claim_verifiers, and the grounding dashboard.
"""
import asyncio
import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import httpx

logger = logging.getLogger(__name__)

# ── Module-level compiled regexes ─────────────────────────────

# Detects sentences containing numeric/financial content (used by fast mode).
_FAST_MODE_NUMERIC = re.compile(
    r'\b\d+(?:[.,]\d+)?\s*(?:%|percent|million|billion|trillion|USD|EUR|GBP|CAD|bps)'
    r'|\$[\d,]+|\b\d[\d,]{2,}\b',
    re.IGNORECASE,
)

# Batch size for selection and decomposition stages
_BATCH_SIZE = 5


# ── Data structures ────────────────────────────────────────────

@dataclass
class SentenceUnit:
    """A single sentence (or markdown block) from the agent response."""
    text: str
    index: int
    char_offset: int
    context_before: str = ""
    context_after: str = ""
    selection_status: str = "pending"  # "verifiable" | "rewritten" | "skipped" | "pending"
    rewritten_text: Optional[str] = None
    disambiguated_text: Optional[str] = None
    is_ambiguous_unresolvable: bool = False


# ── Prompts ────────────────────────────────────────────────────

SELECTION_SYSTEM = """You are an assistant to a fact-checker. You will be given a question, an excerpt from a response to the question, and a batch of sentences of interest. For each sentence, your task is to determine whether it contains at least one specific and verifiable proposition, and if so, to return a complete sentence that only contains verifiable information.

Rules:
- If the sentence is about a lack of information (e.g., "the dataset does not contain information about X"), it does NOT contain a verifiable proposition.
- It does NOT matter whether the proposition is true or false.
- It does NOT matter whether the proposition is relevant to the question.
- It does NOT matter whether the proposition contains ambiguous terms. Assume the fact-checker has the necessary information to resolve all ambiguities.
- You will NOT consider whether a sentence contains a citation when determining if it has a verifiable proposition.

You must consider the preceding and following sentences when determining if the sentence has a verifiable proposition. For example:
- If preceding sentence = "Who is the CEO of Company X?" and sentence = "John" then the sentence contains a specific and verifiable proposition.
- If sentence = "Guests interviewed on the podcast suggest several strategies for fostering innovation" and the following sentences expand on this point, then the sentence is an introduction and does NOT contain a verifiable proposition.
- If sentence = "In summary, a wide range of topics..." and the preceding sentences provide details on these topics, then the sentence is a conclusion and does NOT contain a verifiable proposition.

The following are examples of sentences that do NOT contain a specific and verifiable proposition:
1. "The company should consider diversifying its revenue streams." — This is a recommendation/opinion.
2. "Overall, the financial results were mixed." — This is a subjective interpretation.
3. "Let me walk you through the key findings." — This is meta-commentary.
4. "It seems like the market is shifting toward renewables." — This is speculation ("seems like").
5. "Investors may want to keep an eye on these trends." — This is a recommendation with hedging.
6. "Here are the most important takeaways from the report." — This is an introduction.
7. "In conclusion, the company faces both opportunities and challenges." — This is a generic conclusion.
8. "The data suggests several interesting patterns." — This is a vague observation without specific content.
9. "Based on the above analysis, the outlook appears cautiously optimistic." — This is interpretation.
10. "These factors could potentially impact future performance." — This is speculation ("could potentially").

The following are examples of sentences that DO contain a specific and verifiable proposition, along with how they should be rewritten to contain only verifiable information:
1. "Revenue was $10.5 billion, which was an impressive result." → "Revenue was $10.5 billion." (Remove subjective "impressive result")
2. "Apple's CEO Tim Cook announced the new iPhone 15 at the September event." → Remains unchanged (fully verifiable).
3. "The company's gross margin was 45.2%, suggesting strong pricing power." → "The company's gross margin was 45.2%." (Remove interpretive clause)
4. "EPS grew 12% year-over-year to $2.18." → Remains unchanged (fully verifiable).
5. "Net income of $23 billion exceeded expectations, which is encouraging for investors." → "Net income was $23 billion." (Remove subjective and comparative-to-unspecified-expectations)
6. "The debt-to-equity ratio stood at 1.73 as of December 2023." → Remains unchanged (fully verifiable).
7. "Services revenue reached an all-time high of $23.1 billion, which should please shareholders." → "Services revenue reached $23.1 billion." (Remove opinion; "all-time high" is verifiable but relative — keep it simple)
8. "Interestingly, operating expenses declined 3% to $14.2 billion." → "Operating expenses declined 3% to $14.2 billion." (Remove editorializing "Interestingly")

For each sentence in the batch, perform the following 4-step thought process:
1. Reflect on the criteria at a high level.
2. Provide an objective description of the excerpt context, the sentence, and its surrounding sentences.
3. Consider all possible perspectives on whether the sentence explicitly or implicitly contains a specific and verifiable proposition, or if it is just an introduction, conclusion, broad statement, opinion, interpretation, or speculation.
4. Only if it contains a verifiable proposition: reflect on whether any changes are needed to ensure the sentence only contains verifiable information.

Return your analysis as a JSON object:
{"sentences": [
  {
    "index": <sentence index>,
    "reasoning": "<your 4-step reasoning>",
    "verdict": "verifiable" | "not_verifiable",
    "rewritten": "<sentence with only verifiable info, or 'unchanged' if no changes needed, or null if not verifiable>"
  }
]}"""

DISAMBIGUATION_SYSTEM = """You are an assistant to a fact-checker. You will be given a question, an excerpt, and a batch of sentences. For each sentence, your task is to "decontextualize" it:
1. Determine whether it is possible to resolve partial names and undefined acronyms/abbreviations using the question and context.
2. Determine whether the sentence contains linguistic ambiguity that has a clear resolution using the question and context.

Rules:
- "Linguistic ambiguity" means the presence of multiple possible meanings. Vagueness and generality are NOT linguistic ambiguity.
- Linguistic ambiguity includes referential ambiguity (pronouns like "it", "they", "this"; demonstratives like "the company"), structural ambiguity (sentences with multiple valid parses), and temporal ambiguity (relative time references like "last quarter", "the same period").
- If it is unclear whether the sentence is directly answering the question, do NOT count this as linguistic ambiguity.
- If a name is only partially given but the full name is in the context, use the full name.
- Do NOT include citations in the decontextualized sentence.
- Do NOT use any external knowledge beyond what is stated in the question, context, and sentence.

Examples:

Example 1 — Referential ambiguity (pronoun):
Context: "Apple reported Q1 revenue of $94.8 billion."
Sentence: "Its gross margin was 45.2%."
Analysis: "Its" refers to Apple (clear from context).
DecontextualizedSentence: "Apple's gross margin was 45.2%."

Example 2 — Temporal ambiguity:
Question: "What were the Q2 2024 results?"
Sentence: "Revenue increased 5% from the prior quarter."
Analysis: "the prior quarter" = Q1 2024 (resolvable from question).
DecontextualizedSentence: "Revenue increased 5% from Q1 2024."

Example 3 — Partial name resolution:
Context: "Satya Nadella, CEO of Microsoft, presented the earnings."
Sentence: "Nadella highlighted the growth in Azure."
Analysis: "Nadella" can be expanded to "Satya Nadella" from context.
DecontextualizedSentence: "Satya Nadella highlighted the growth in Azure."

Example 4 — No ambiguity:
Sentence: "Apple's revenue was $94.8 billion in Q1 FY2024."
Analysis: No ambiguous terms, no partial names. Sentence is already self-contained.
Classification: unnecessary.

Example 5 — Structural ambiguity with consensus:
Sentence: "The manager told the analyst the model was wrong."
Analysis: Could mean (1) the manager told the analyst that the model was wrong, or (2) the manager told the analyst-model was wrong. A group of readers would overwhelmingly choose interpretation (1).
DecontextualizedSentence: "The manager told the analyst that the model was wrong."

Example 6 — Cannot be decontextualized:
Sentence: "It increased significantly."
Context: No preceding context provides a clear referent for "It".
Analysis: "It" has no resolvable referent in the question or context. A group of readers would NOT reach consensus on what "It" refers to.
DecontextualizedSentence: Cannot be decontextualized.

For each sentence, perform the following analysis:
1. Incomplete Names, Acronyms, Abbreviations: Identify any partial names, acronyms, or abbreviations and whether they can be resolved from context.
2. Referential Ambiguity: Identify pronouns, demonstratives, or other references that could have multiple interpretations.
3. Structural Ambiguity: Consider if the sentence has multiple valid parses. Would a group of readers reach consensus?
4. Resolution: If all ambiguities are resolvable, provide the decontextualized sentence. If any critical ambiguity cannot be resolved, mark as "cannot_decontextualize".

Return your analysis as a JSON object:
{"sentences": [
  {
    "index": <sentence index>,
    "reasoning": "<your analysis of names/acronyms, referential ambiguity, and structural ambiguity>",
    "classification": "unnecessary" | "feasible" | "infeasible",
    "rewritten": "<decontextualized sentence, or null if unnecessary/infeasible>"
  }
]}"""

DECOMPOSITION_SYSTEM = """You are an assistant for a group of fact-checkers. You will be given a question, an excerpt, and a batch of sentences. For each sentence, your task is to:
1. Create a "MaxClarifiedSentence" — a fully decontextualized version of the sentence where all referential terms are resolved using the question and context.
2. Extract all specific and verifiable propositions from the MaxClarifiedSentence, ensuring each proposition is fully self-contained (can be understood without the question, context, or other propositions).

The propositions should be the simplest possible discrete units of information.

Rules:
- Do NOT extract opinions, recommendations, speculation, hedging, meta-commentary, introductions, or conclusions.
- Sometimes a verifiable proposition is buried in a mostly generic sentence. Extract ONLY the verifiable part.
- If the sentence indicates a specific entity said or did something, retain that attribution in the propositions (who said/did what matters for verification).
- If the context contains "[...]", we cannot see all preceding statements, so only assume the sentence is directly answering the question if this is strongly implied.
- Do NOT include citations in propositions.
- Do NOT use any external knowledge beyond what is stated in the question, context, and sentence.

Examples:

Example 1:
Question: "What were Apple's Q1 FY2024 results?"
Sentence: "Revenue was $94.8 billion, up 2% year-over-year."
MaxClarifiedSentence: "Apple's Q1 FY2024 revenue was $94.8 billion, up 2% year-over-year."
Propositions: ["Apple's Q1 FY2024 revenue was $94.8 billion.", "Apple's Q1 FY2024 revenue increased 2% year-over-year."]

Example 2:
Question: "What is Microsoft's cloud business performance?"
Sentence: "Azure revenue grew 29% and now represents over 50% of total intelligent cloud revenue."
MaxClarifiedSentence: "Microsoft Azure revenue grew 29% and now represents over 50% of Microsoft's total intelligent cloud revenue."
Propositions: ["Microsoft Azure revenue grew 29%.", "Microsoft Azure represents over 50% of Microsoft's total intelligent cloud revenue."]

Example 3:
Question: "Summarize Tesla's Q3 earnings."
Sentence: "The company delivered 435,059 vehicles and produced 430,488 in the quarter."
MaxClarifiedSentence: "Tesla delivered 435,059 vehicles and produced 430,488 vehicles in Q3."
Propositions: ["Tesla delivered 435,059 vehicles in Q3.", "Tesla produced 430,488 vehicles in Q3."]

Example 4:
Question: "What is the company's debt situation?"
Sentence: "Long-term debt stood at $110 billion as of September 2023, with a debt-to-equity ratio of 1.73."
MaxClarifiedSentence: "Long-term debt stood at $110 billion as of September 2023, with a debt-to-equity ratio of 1.73."
Propositions: ["Long-term debt was $110 billion as of September 2023.", "The debt-to-equity ratio was 1.73 as of September 2023."]

Example 5:
Question: "What did the CEO say about guidance?"
Sentence: "Tim Cook said the company expects revenue between $89 billion and $93 billion next quarter."
MaxClarifiedSentence: "Tim Cook said Apple expects revenue between $89 billion and $93 billion next quarter."
Propositions: ["Tim Cook said Apple expects revenue between $89 billion and $93 billion next quarter."]

Example 6:
Question: "What are the segment results?"
Sentence: "Services revenue hit a record $23.1 billion while Mac revenue declined 7% to $7.6 billion."
MaxClarifiedSentence: "Apple Services revenue reached $23.1 billion while Apple Mac revenue declined 7% to $7.6 billion."
Propositions: ["Apple Services revenue was $23.1 billion.", "Apple Mac revenue declined 7%.", "Apple Mac revenue was $7.6 billion."]

Example 7:
Sentence: "The results were impressive, with EPS of $2.18 beating estimates."
MaxClarifiedSentence: "EPS was $2.18, beating estimates."
Propositions: ["EPS was $2.18."]
(Note: "beating estimates" is comparative to unspecified expectations — not independently verifiable without knowing the estimates.)

For each sentence, output:
1. "referential_terms" — overview of all terms whose referents must be clarified.
2. "max_clarified_sentence" — the fully decontextualized version.
3. "propositions" — a JSON array of proposition strings (simple, self-contained, verifiable).

Return your analysis as a JSON object:
{"sentences": [
  {
    "index": <sentence index>,
    "referential_terms": "<terms needing resolution>",
    "max_clarified_sentence": "<fully decontextualized sentence>",
    "propositions": ["proposition 1", "proposition 2"]
  }
]}"""

CLAIM_TYPING_SYSTEM = """You are a structured data extraction assistant. You will be given a list of plain-text propositions extracted from a financial/data Q&A response, along with optional ground truth context.

For each proposition, convert it into a structured claim object with these fields:
- "claim_type": One of "numeric", "categorical", "date", "boolean", "list", "text", "comparative", "range", "trend", "ordinal"
- "attribute": What the fact is about (e.g., "Revenue", "CEO", "Headquarters"). If you infer the attribute from external context rather than the proposition itself, wrap it in brackets: "[Revenue]" not "Revenue".
- "value": The core value. For numeric: normalize shorthand ($10B → 10000000000, 75.15% → 75.15 with unit "%"). For dates: use ISO when possible. For date RANGES (e.g., "from CY2025 through CY2026"), use claim_type "range" with value as an array: ["2025-01-01", "2026-12-31"]. For booleans: true/false. For lists: JSON array of strings.
- "unit": The unit of measurement (e.g., "USD", "%", "vehicles", null if not applicable).
- "period_context": Time period if mentioned (e.g., "Q1 FY2024", "FY2023", null).
- "quote": The exact proposition text verbatim.
- "polarity": "positive" (default) or "negative" for absence/decline claims.
- "confidence": 0-1 score (1.0 = definitive assertion, 0.5 = hedged). Use lower confidence (0.5-0.7) when the claim relies on inferred [bracketed] context.
- "hedging": true if approximate language is used ("approximately", "about", "roughly"), false otherwise.
- "context_qualifier": One of "GAAP", "non-GAAP", "adjusted", "pro forma", "as reported", "organic", "normalized", or null.

Rules:
- Extract EVERY distinct verifiable fact from each proposition.
- CRITICAL: Only extract claims that are directly ENTAILED by the proposition text. Do NOT infer, calculate, or generate facts not stated.
- Do NOT extract meta-commentary, opinions, or document metadata.

Return ONLY valid JSON:
{"claims": [
  {"proposition_index": 0, "claim_type": "numeric", "attribute": "Revenue", "value": 10500000000, "unit": "USD", "period_context": "Q2 FY2025", "quote": "Revenue was $10.5 billion in Q2 FY2025", "polarity": "positive", "confidence": 0.95, "hedging": false, "context_qualifier": null},
  {"proposition_index": 1, "claim_type": "range", "attribute": "Revenue Visibility Period", "value": ["2025-01-01", "2026-12-31"], "unit": null, "period_context": "CY2025-CY2026", "quote": "NVIDIA has visibility from start of CY2025 through end of CY2026", "polarity": "positive", "confidence": 1.0, "hedging": false, "context_qualifier": null}
]}"""


# ── Main class ─────────────────────────────────────────────────

class ClaimExtractor:
    """Multi-stage per-sentence claim extraction pipeline (Claimify methodology)."""

    async def extract(
        self,
        agent_response: str,
        user_query: str,
        llm_model: str,
        llm_api_key: str,
        gt_context: str = "",
        fast_mode: bool = False,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """Run the full extraction pipeline.

        Per Claimify methodology: Selection and Disambiguation run per-sentence
        with 2 completions requiring consensus. Decomposition runs in batches.
        All per-sentence calls run concurrently via asyncio.gather.

        Args:
            agent_response: The text to extract claims from.
            user_query: The user's original question.
            llm_model: LLM model identifier.
            llm_api_key: API key for the LLM provider.
            gt_context: Optional ground truth context for claim typing.
            fast_mode: Skip selection + disambiguation.

        Returns:
            Tuple of (claims list, verifiable_sentence_count).
            Claims use the same schema as the existing _extract_claims.
        """
        if not agent_response or not agent_response.strip():
            return [], 0

        # Stage 0: Sentence splitting
        sentences = self._split_sentences(agent_response)
        if not sentences:
            return [], 0

        # Auto-detect fast mode
        if not fast_mode:
            fast_mode = self._should_use_fast_mode(sentences)

        if fast_mode:
            logger.info(
                f"ClaimExtractor: fast mode — skipping selection + disambiguation "
                f"({len(sentences)} sentences)"
            )
            for s in sentences:
                s.selection_status = "verifiable"
            selected = sentences
        else:
            # Stage 1: Selection (per-sentence with 2-completion voting)
            selected = await self._select_sentences(
                sentences, user_query, agent_response, llm_model, llm_api_key,
            )
            logger.info(
                f"ClaimExtractor: selection kept {len(selected)}/{len(sentences)} sentences"
            )

            if not selected:
                return [], 0

            # Stage 2: Disambiguation (per-sentence with voting)
            # Pass the full original sentence list for context building
            selected = await self._disambiguate_sentences(
                selected, user_query, agent_response, llm_model, llm_api_key,
                all_sentences=sentences,
            )

        # Filter out sentences flagged as unresolvably ambiguous.
        decomposable = [s for s in selected if not s.is_ambiguous_unresolvable]
        if len(decomposable) < len(selected):
            logger.info(
                f"ClaimExtractor: filtered {len(selected) - len(decomposable)} "
                "unresolvably ambiguous sentence(s) before decomposition"
            )

        verifiable_count = len(selected)

        # Stage 3: Decomposition (batches of 5)
        claims = await self._decompose_sentences(
            decomposable, user_query, agent_response, gt_context,
            llm_model, llm_api_key,
        )

        if not claims:
            return [], verifiable_count

        # Stage 4: Entailment heuristic
        claims = self._entailment_check(claims, sentences)

        logger.info(
            f"ClaimExtractor: extracted {len(claims)} claims from "
            f"{verifiable_count} verifiable sentences"
        )

        return claims, verifiable_count

    # ── Stage 0: Sentence splitting ────────────────────────────

    @staticmethod
    def _split_sentences(text: str) -> List[SentenceUnit]:
        """Split text into sentence units, handling markdown constructs.

        - Markdown tables are kept as single units.
        - Bullet/numbered list items are individual units.
        - Headers are individual units.
        - Short fragments (<15 chars) are merged with the preceding sentence.
        - Abbreviations and decimal numbers are not split.
        """
        if not text or not text.strip():
            return []

        lines = text.split("\n")
        blocks: List[str] = []
        current_table: List[str] = []
        current_offset = 0
        offsets: List[int] = []

        char_pos = 0
        for line in lines:
            stripped = line.strip()
            is_table_row = bool(stripped) and stripped.startswith("|") and stripped.endswith("|")

            if is_table_row:
                current_table.append(line)
            else:
                # Flush any accumulated table as a single block
                if current_table:
                    table_text = "\n".join(current_table)
                    blocks.append(table_text)
                    # Offset of first line of the table
                    offsets.append(char_pos - sum(len(l) + 1 for l in current_table))
                    current_table = []

                if stripped:
                    # Check if it's a header or list item — keep as single unit
                    is_header = stripped.startswith("#")
                    is_bullet = bool(re.match(r'^[-*]\s+', stripped))
                    is_numbered = bool(re.match(r'^\d+[.)]\s+', stripped))

                    if is_header or is_bullet or is_numbered:
                        blocks.append(stripped)
                        offsets.append(char_pos)
                    else:
                        # Regular paragraph line — will be sentence-split
                        sub_sentences = _sentence_split(stripped)
                        for ss in sub_sentences:
                            ss_stripped = ss.strip()
                            if ss_stripped:
                                blocks.append(ss_stripped)
                                idx_in_line = stripped.find(ss_stripped)
                                offsets.append(char_pos + max(0, idx_in_line))

            char_pos += len(line) + 1  # +1 for newline

        # Flush trailing table
        if current_table:
            table_text = "\n".join(current_table)
            blocks.append(table_text)
            offsets.append(char_pos - sum(len(l) + 1 for l in current_table))

        if not blocks:
            return []

        # Merge short fragments with preceding sentence
        merged: List[Tuple[str, int]] = []
        for i, (block, offset) in enumerate(zip(blocks, offsets)):
            if len(block) < 15 and merged:
                prev_text, prev_offset = merged[-1]
                merged[-1] = (prev_text + " " + block, prev_offset)
            else:
                merged.append((block, offset))

        return [
            SentenceUnit(text=text, index=i, char_offset=offset)
            for i, (text, offset) in enumerate(merged)
        ]

    # ── Context window builder ─────────────────────────────────

    @staticmethod
    def _build_context_window(
        sentences: List[SentenceUnit],
        idx: int,
        preceding: int,
        following: int,
    ) -> Tuple[str, str]:
        """Build context strings from surrounding sentences.

        Returns (context_before, context_after).
        """
        start = max(0, idx - preceding)
        end = min(len(sentences), idx + following + 1)

        before_parts = [sentences[i].text for i in range(start, idx)]
        after_parts = [sentences[i].text for i in range(idx + 1, end)]

        return " ".join(before_parts), " ".join(after_parts)

    # ── Stage 1: Selection ─────────────────────────────────────

    async def _select_sentences(
        self,
        sentences: List[SentenceUnit],
        user_query: str,
        agent_response: str,
        llm_model: str,
        llm_api_key: str,
        self_consistency: bool = False,
    ) -> List[SentenceUnit]:
        """Classify sentences as verifiable/not_verifiable.

        Per Claimify methodology: processes per-sentence with 2 completions
        requiring consensus. Calls run concurrently for latency.
        Per Appendix D: Selection uses p=5, f=5 context windows.
        """
        if not sentences:
            return sentences

        # Run 2 completions per sentence concurrently (Claimify uses 3, min 2)
        async def classify_one(s: SentenceUnit) -> Tuple[int, Dict, Dict]:
            ctx_before, ctx_after = self._build_context_window(
                sentences, s.index, 5, 5
            )
            user_prompt = (
                f"Question: {user_query}\n\n"
                f"Full response excerpt:\n{agent_response[:2000]}\n\n"
                f"Sentences to classify:\n"
                + json.dumps([{
                    "index": s.index,
                    "sentence": s.text,
                    "preceding_context": ctx_before if ctx_before else None,
                    "following_context": ctx_after if ctx_after else None,
                }], indent=2)
            )
            try:
                r1_raw = await self._call_llm(
                    llm_model, llm_api_key, SELECTION_SYSTEM, user_prompt,
                    temperature=0.2,
                )
                r1 = json.loads(r1_raw).get("sentences", [{}])[0]
            except Exception:
                r1 = {"verdict": "verifiable"}
            try:
                r2_raw = await self._call_llm(
                    llm_model, llm_api_key, SELECTION_SYSTEM, user_prompt,
                    temperature=0.2,
                )
                r2 = json.loads(r2_raw).get("sentences", [{}])[0]
            except Exception:
                r2 = {"verdict": "verifiable"}
            return s.index, r1, r2

        # Run all sentences concurrently
        tasks = [classify_one(s) for s in sentences]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Apply consensus: both completions must agree on verdict
        selected = []
        for result in results:
            if isinstance(result, Exception):
                # On error, keep the sentence
                logger.warning(f"Selection failed for a sentence: {result}")
                continue
            idx, r1, r2 = result
            s = next((s for s in sentences if s.index == idx), None)
            if not s:
                continue

            v1 = r1.get("verdict", "verifiable") != "not_verifiable"
            v2 = r2.get("verdict", "verifiable") != "not_verifiable"

            if v1 and v2:
                # Both say verifiable — check for rewrite
                rewritten = r1.get("rewritten")
                if rewritten and rewritten != "unchanged" and rewritten is not None:
                    s.selection_status = "rewritten"
                    s.rewritten_text = rewritten
                else:
                    s.selection_status = "verifiable"
                selected.append(s)
            elif v1 or v2:
                # Split decision — keep the sentence (conservative)
                s.selection_status = "verifiable"
                selected.append(s)
                logger.info(
                    f"Selection split decision for [{idx}], keeping (conservative)"
                )
            else:
                # Both say not verifiable — skip
                s.selection_status = "skipped"

        return selected

    # ── Stage 2: Disambiguation ────────────────────────────────

    async def _disambiguate_sentences(
        self,
        sentences: List[SentenceUnit],
        user_query: str,
        agent_response: str,
        llm_model: str,
        llm_api_key: str,
        all_sentences: Optional[List[SentenceUnit]] = None,
    ) -> List[SentenceUnit]:
        """Resolve pronouns and ambiguous references per-sentence with voting.

        Per Claimify methodology: processes per-sentence with 2 completions
        requiring consensus. Uses the FULL original sentence list for context
        (not the filtered subset) so disambiguation sees complete context.
        Per Appendix D: Disambiguation uses p=5, f=0 context windows.
        """
        if not sentences:
            return sentences

        # Use the full original sentence list for context building,
        # NOT the filtered subset. Skipped sentences (opinions, intros)
        # still provide useful context for resolving references.
        context_source = all_sentences if all_sentences else sentences

        # Build index-to-position map for context_source
        idx_to_pos = {s.index: pos for pos, s in enumerate(context_source)}

        async def disambiguate_one(s: SentenceUnit) -> Tuple[int, Dict, Dict]:
            pos = idx_to_pos.get(s.index, 0)
            ctx_before, _ = self._build_context_window(context_source, pos, 5, 0)
            effective_text = s.rewritten_text if s.rewritten_text else s.text
            user_prompt = (
                f"Question: {user_query}\n\n"
                f"Full response excerpt:\n{agent_response[:2000]}\n\n"
                f"Sentences to decontextualize:\n"
                + json.dumps([{
                    "index": s.index,
                    "sentence": effective_text,
                    "preceding_context": ctx_before if ctx_before else None,
                }], indent=2)
            )
            try:
                r1_raw = await self._call_llm(
                    llm_model, llm_api_key, DISAMBIGUATION_SYSTEM, user_prompt,
                    temperature=0.2,
                )
                r1 = json.loads(r1_raw).get("sentences", [{}])[0]
            except Exception:
                r1 = {"classification": "unnecessary"}
            try:
                r2_raw = await self._call_llm(
                    llm_model, llm_api_key, DISAMBIGUATION_SYSTEM, user_prompt,
                    temperature=0.2,
                )
                r2 = json.loads(r2_raw).get("sentences", [{}])[0]
            except Exception:
                r2 = {"classification": "unnecessary"}
            return s.index, r1, r2

        # Run all sentences concurrently
        tasks = [disambiguate_one(s) for s in sentences]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Apply consensus
        for result in results:
            if isinstance(result, Exception):
                logger.warning(f"Disambiguation failed for a sentence: {result}")
                continue
            idx, r1, r2 = result
            s = next((s for s in sentences if s.index == idx), None)
            if not s:
                continue

            c1 = r1.get("classification", "unnecessary")
            c2 = r2.get("classification", "unnecessary")

            if c1 == "infeasible" and c2 == "infeasible":
                # Both agree it cannot be decontextualized — exclude
                s.is_ambiguous_unresolvable = True
                logger.info(f"Disambiguation: [{idx}] flagged unresolvable (consensus)")
            elif c1 == "feasible" or c2 == "feasible":
                # At least one says it CAN be resolved — use the resolution
                rewritten = (
                    r1.get("rewritten") if c1 == "feasible"
                    else r2.get("rewritten")
                )
                if rewritten:
                    s.disambiguated_text = rewritten
            # If both say "unnecessary" — no changes needed, sentence is clear

        return sentences

    # ── Stage 3: Decomposition ─────────────────────────────────

    async def _decompose_sentences(
        self,
        sentences: List[SentenceUnit],
        user_query: str,
        agent_response: str,
        gt_context: str,
        llm_model: str,
        llm_api_key: str,
    ) -> List[Dict[str, Any]]:
        """Extract propositions via MaxClarifiedSentence, then type into claims.

        Per Claimify Appendix D: Decomposition uses p=5, f=0 context windows.
        Runs in batches of _BATCH_SIZE.
        """
        if not sentences:
            return []

        # Step 1: Extract propositions in batches
        all_propositions: List[Dict[str, Any]] = []  # {index, proposition, source_text}

        for batch_start in range(0, len(sentences), _BATCH_SIZE):
            batch = sentences[batch_start:batch_start + _BATCH_SIZE]
            props = await self._decompose_batch(
                batch, sentences, user_query, agent_response, llm_model, llm_api_key
            )
            all_propositions.extend(props)

        if not all_propositions:
            return []

        # Step 2: Type propositions into structured claims
        claims = await self._type_propositions(
            all_propositions, user_query, gt_context, llm_model, llm_api_key
        )

        return claims

    async def _decompose_batch(
        self,
        batch: List[SentenceUnit],
        all_sentences: List[SentenceUnit],
        user_query: str,
        agent_response: str,
        llm_model: str,
        llm_api_key: str,
    ) -> List[Dict[str, Any]]:
        """Extract propositions from a single batch. Returns list of
        {index, proposition, source_text} dicts."""
        # Build per-sentence entries with context (p=5, f=0)
        # Use all_sentences for context building since batch is a subset.
        # We need the list position (not s.index) for _build_context_window.
        index_to_pos = {s.index: pos for pos, s in enumerate(all_sentences)}
        sentence_entries = []
        for s in batch:
            pos = index_to_pos.get(s.index, 0)
            ctx_before, _ = self._build_context_window(all_sentences, pos, 5, 0)
            effective = s.disambiguated_text or s.rewritten_text or s.text
            entry = {
                "index": s.index,
                "sentence": effective,
                "preceding_context": ctx_before if ctx_before else None,
            }
            sentence_entries.append(entry)

        user_prompt = (
            f"Question: {user_query}\n\n"
            f"Full response excerpt:\n{agent_response[:2000]}\n\n"
            f"Sentences to decompose:\n{json.dumps(sentence_entries, indent=2)}"
        )

        try:
            raw = await self._call_llm(
                llm_model, llm_api_key, DECOMPOSITION_SYSTEM, user_prompt
            )
            parsed = json.loads(raw)
            sentence_results = parsed.get("sentences", [])
        except Exception as e:
            logger.error(f"Decomposition LLM call failed: {e}")
            return []

        # Collect propositions with their source info
        propositions = []
        for sr in sentence_results:
            src_idx = sr.get("index", -1)
            props = sr.get("propositions", [])
            source_text = ""
            for s in batch:
                if s.index == src_idx:
                    source_text = s.text
                    break

            for prop in props:
                propositions.append({
                    "source_sentence_index": src_idx,
                    "proposition": prop,
                    "source_text": source_text,
                })

        return propositions

    async def _type_propositions(
        self,
        propositions: List[Dict[str, Any]],
        user_query: str,
        gt_context: str,
        llm_model: str,
        llm_api_key: str,
    ) -> List[Dict[str, Any]]:
        """Convert plain-text propositions into typed claim schema."""
        if not propositions:
            return []

        # Build the proposition list for the prompt
        prop_list = []
        for i, p in enumerate(propositions):
            prop_list.append({
                "index": i,
                "proposition": p["proposition"],
            })

        user_prompt = f"Question: {user_query}\n\n"
        if gt_context:
            user_prompt += f"Ground truth context:\n{gt_context}\n\n"
        user_prompt += f"Propositions to type:\n{json.dumps(prop_list, indent=2)}"

        try:
            raw = await self._call_llm(
                llm_model, llm_api_key, CLAIM_TYPING_SYSTEM, user_prompt
            )
            parsed = json.loads(raw)
            typed_claims = parsed.get("claims", [])
        except Exception as e:
            logger.error(f"Claim typing LLM call failed: {e}")
            return []

        # Map typed claims back to their source sentences
        all_claims: List[Dict[str, Any]] = []
        typed_map = {}
        for tc in typed_claims:
            prop_idx = tc.get("proposition_index", -1)
            typed_map[prop_idx] = tc

        for i, prop in enumerate(propositions):
            tc = typed_map.get(i)
            if not tc:
                continue

            claim = {
                "claim_type": tc.get("claim_type", "text"),
                "attribute": tc.get("attribute", ""),
                "value": tc.get("value"),
                "unit": tc.get("unit"),
                "period_context": tc.get("period_context"),
                "quote": tc.get("quote", prop["proposition"]),
                "polarity": tc.get("polarity", "positive"),
                "confidence": tc.get("confidence", 0.9),
                "hedging": tc.get("hedging", False),
                "context_qualifier": tc.get("context_qualifier"),
                "source_sentence_index": prop["source_sentence_index"],
            }

            # Ensure the quote field is populated
            if not claim.get("quote"):
                claim["quote"] = prop.get("source_text", prop["proposition"])

            all_claims.append(claim)

        return all_claims

    # ── Stage 4: Entailment heuristic ──────────────────────────

    @staticmethod
    def _entailment_check(
        claims: List[Dict[str, Any]],
        sentences: List[SentenceUnit],
    ) -> List[Dict[str, Any]]:
        """Deterministic entailment check — verify claim values appear in source.

        For numeric claims: check if the value appears in the source sentence
        or its immediate context.
        For categorical: check if the value string appears in source.

        Claims failing the check get confidence reduced by 0.3 (NOT dropped).
        """
        sentence_map = {s.index: s for s in sentences}

        for claim in claims:
            src_idx = claim.get("source_sentence_index", -1)
            source = sentence_map.get(src_idx)
            if not source:
                continue

            # Build search text: the sentence + context
            search_text = source.text.lower()
            if source.context_before:
                search_text = source.context_before.lower() + " " + search_text
            if source.context_after:
                search_text = search_text + " " + source.context_after.lower()

            value = claim.get("value")
            if value is None:
                continue

            found = False
            claim_type = claim.get("claim_type", "text")

            if claim_type in ("numeric", "comparative", "range", "trend"):
                # For numeric: check if the numeric value or its string representation appears
                value_str = str(value).lower()
                if value_str in search_text:
                    found = True
                else:
                    # Try common formatting variations
                    try:
                        num = float(value)
                        # Check integer form
                        if num == int(num) and str(int(num)) in search_text:
                            found = True
                        # Check with comma formatting
                        elif f"{num:,.0f}" in search_text or f"{num:,.2f}" in search_text:
                            found = True
                        # Check abbreviated forms (e.g., 10.5 for 10500000000)
                        elif _check_abbreviated_number(num, search_text):
                            found = True
                    except (ValueError, TypeError):
                        # Non-numeric value in a numeric claim type — just do string check
                        if str(value).lower() in search_text:
                            found = True
            elif isinstance(value, list):
                # For list claims, check if any list item appears
                found = any(str(v).lower() in search_text for v in value)
            else:
                # Categorical, boolean, date, text — string containment
                found = str(value).lower() in search_text

            if not found:
                original_conf = claim.get("confidence", 1.0)
                claim["confidence"] = max(0.0, round(original_conf - 0.3, 2))
                logger.debug(
                    f"Entailment check: value '{value}' not found in source sentence "
                    f"{src_idx}; confidence {original_conf} → {claim['confidence']}"
                )

            # Bracket penalty: if the attribute was inferred from context (marked
            # with [brackets] by the decomposition prompt), reduce confidence by
            # 0.15. Inferred attributes are less reliable than explicitly stated
            # ones — matching Claimify's principle that bracketed content should
            # be treated with lower certainty.
            attribute = str(claim.get("attribute", ""))
            if attribute.startswith("[") and attribute.endswith("]"):
                original_conf = claim.get("confidence", 1.0)
                claim["confidence"] = max(0.0, round(original_conf - 0.15, 2))

        return claims

    # ── Fast mode detection ────────────────────────────────────

    @staticmethod
    def _should_use_fast_mode(sentences: List[SentenceUnit]) -> bool:
        """Detect if fast mode should be used.

        Returns True if <=5 sentences AND >80% contain numbers.
        """
        if len(sentences) > 5:
            return False

        numeric_count = sum(1 for s in sentences if _FAST_MODE_NUMERIC.search(s.text))
        return numeric_count / max(1, len(sentences)) > 0.8

    # ── LLM calling ────────────────────────────────────────────

    async def _call_llm(
        self,
        llm_model: str,
        llm_api_key: str,
        system: str,
        user: str,
        temperature: Optional[float] = None,
    ) -> str:
        """Route to the appropriate LLM provider."""
        if "claude" in llm_model.lower():
            return await self._call_anthropic(
                llm_api_key, llm_model, system, user, temperature=temperature
            )
        else:
            return await self._call_openai(
                llm_api_key, llm_model, system, user, temperature=temperature
            )

    @staticmethod
    async def _call_openai(
        api_key: str, model: str, system: str, user: str,
        temperature: Optional[float] = None,
    ) -> str:
        temp = temperature if temperature is not None else 0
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
                    "temperature": temp,
                },
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]

    @staticmethod
    async def _call_anthropic(
        api_key: str, model: str, system: str, user: str,
        temperature: Optional[float] = None,
    ) -> str:
        temp = temperature if temperature is not None else 0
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
                    "temperature": temp,
                },
            )
            resp.raise_for_status()
            content = resp.json()["content"][0]["text"]
            if "```" in content:
                match = re.search(r"```(?:json)?\s*(.*?)```", content, re.DOTALL)
                if match:
                    content = match.group(1).strip()
            return content


# ── Helper functions ───────────────────────────────────────────

def _sentence_split(text: str) -> List[str]:
    """Split a paragraph into sentences, avoiding false splits on
    abbreviations (e.g., i.e., Q1, FY2025) and decimal numbers.
    """
    # Protect known abbreviations and decimal numbers from splitting
    # by temporarily replacing their periods with a placeholder.
    _PLACEHOLDER = "\x00"

    # Abbreviations: e.g., i.e., etc., vs., Dr., Mr., Mrs., Ms., Sr., Jr.
    protected = re.sub(
        r'\b(e\.g|i\.e|etc|vs|Dr|Mr|Mrs|Ms|Sr|Jr|Inc|Corp|Ltd|Co|No)\.',
        lambda m: m.group(0).replace(".", _PLACEHOLDER),
        text,
    )
    # Decimal numbers: 10.5, 3.14, $10.5B
    protected = re.sub(
        r'(\d)\.(\d)',
        lambda m: m.group(1) + _PLACEHOLDER + m.group(2),
        protected,
    )
    # Fiscal periods: FY2025, Q1.FY2025
    protected = re.sub(
        r'(FY|Q\d)\.',
        lambda m: m.group(0).replace(".", _PLACEHOLDER),
        protected,
        flags=re.IGNORECASE,
    )

    # Now split on sentence-ending punctuation
    parts = re.split(r'(?<=[.!?])\s+', protected)

    # Restore placeholders
    return [p.replace(_PLACEHOLDER, ".") for p in parts if p.strip()]


def _check_abbreviated_number(value: float, text: str) -> bool:
    """Check if a large number appears in abbreviated form in the text.

    E.g., 10500000000 might appear as "10.5 billion" or "$10.5B".
    """
    if value == 0:
        return False

    abs_val = abs(value)

    abbreviations = [
        (1_000_000_000_000, ["trillion", "T"]),
        (1_000_000_000, ["billion", "B", "bn"]),
        (1_000_000, ["million", "M", "mn", "mm"]),
        (1_000, ["thousand", "K"]),
    ]

    for divisor, suffixes in abbreviations:
        if abs_val >= divisor:
            abbreviated = abs_val / divisor
            for suffix in suffixes:
                # Check patterns like "10.5 billion", "$10.5B", "10.5B"
                patterns = [
                    f"{abbreviated:.1f} {suffix}".lower(),
                    f"{abbreviated:.1f}{suffix}".lower(),
                    f"{abbreviated:.0f} {suffix}".lower(),
                    f"{abbreviated:.0f}{suffix}".lower(),
                    f"{abbreviated:.2f} {suffix}".lower(),
                    f"{abbreviated:.2f}{suffix}".lower(),
                ]
                for p in patterns:
                    if p in text:
                        return True
    return False
