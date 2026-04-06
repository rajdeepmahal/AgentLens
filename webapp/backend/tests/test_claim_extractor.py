"""
Tests for the Claimify-inspired claim extraction pipeline.

Covers sentence splitting, fast mode detection, entailment heuristics,
context windows, batched selection/disambiguation/decomposition,
MaxClarifiedSentence step, claim typing, and full pipeline integration.
"""
import json
import os
import sys
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.claim_extractor import (
    ClaimExtractor,
    SentenceUnit,
    _sentence_split,
    _check_abbreviated_number,
    _BATCH_SIZE,
)


# ── Helpers ────────────────────────────────────────────────────

def _make_sentence(text: str, index: int = 0, char_offset: int = 0) -> SentenceUnit:
    return SentenceUnit(text=text, index=index, char_offset=char_offset)


# ══════════════════════════════════════════════════════════════
# Sentence splitting tests
# ══════════════════════════════════════════════════════════════


class TestSentenceSplitting:
    """Tests for ClaimExtractor._split_sentences."""

    def test_plain_text_with_periods(self):
        """Given plain text with multiple sentences
        When split
        Then each sentence becomes a separate unit.
        """
        text = "Revenue was $10 billion. Net income grew 15%. The CEO is Tim Cook."
        units = ClaimExtractor._split_sentences(text)
        assert len(units) == 3
        assert "Revenue was $10 billion." in units[0].text
        assert "Net income grew 15%." in units[1].text
        assert "The CEO is Tim Cook." in units[2].text

    def test_markdown_bullet_list_dash(self):
        """Given markdown bullet list with dashes
        When split
        Then each bullet is a separate unit.
        """
        text = "Key metrics:\n- Revenue: $10B\n- Net income: $2B\n- EPS: $1.50"
        units = ClaimExtractor._split_sentences(text)
        texts = [u.text for u in units]
        assert any("Revenue: $10B" in t for t in texts)
        assert any("Net income: $2B" in t for t in texts)
        assert any("EPS: $1.50" in t for t in texts)

    def test_markdown_bullet_list_asterisk(self):
        """Given markdown bullet list with asterisks
        When split
        Then each bullet is a separate unit.
        """
        text = "Results:\n* Revenue grew 10%\n* Margins expanded"
        units = ClaimExtractor._split_sentences(text)
        texts = [u.text for u in units]
        assert any("Revenue grew 10%" in t for t in texts)
        assert any("Margins expanded" in t for t in texts)

    def test_numbered_list(self):
        """Given a numbered list
        When split
        Then each numbered item is a separate unit.
        """
        text = "Top findings:\n1. Revenue was $50B\n2. EPS was $3.20\n3. Debt was low"
        units = ClaimExtractor._split_sentences(text)
        texts = [u.text for u in units]
        assert any("Revenue was $50B" in t for t in texts)
        assert any("EPS was $3.20" in t for t in texts)

    def test_markdown_table_grouped(self):
        """Given a markdown table
        When split
        Then the entire table is kept as a single unit.
        """
        text = (
            "Financial summary:\n"
            "| Metric | Value |\n"
            "| Revenue | $10B |\n"
            "| EPS | $1.50 |"
        )
        units = ClaimExtractor._split_sentences(text)
        # The table lines should be grouped
        table_units = [u for u in units if "|" in u.text]
        assert len(table_units) == 1
        assert "Revenue" in table_units[0].text
        assert "EPS" in table_units[0].text

    def test_markdown_headers(self):
        """Given markdown headers
        When split
        Then headers are separate units.
        """
        text = "# Financial Overview\nRevenue was $10B.\n## Margins\nGross margin was 75%."
        units = ClaimExtractor._split_sentences(text)
        texts = [u.text for u in units]
        assert any("# Financial Overview" in t for t in texts)
        assert any("## Margins" in t for t in texts)

    def test_abbreviations_not_split(self):
        """Given text with abbreviations like e.g. and i.e.
        When split
        Then abbreviation periods do not cause splits.
        """
        text = "Common metrics, e.g. revenue and EPS, showed growth."
        units = ClaimExtractor._split_sentences(text)
        assert len(units) == 1
        assert "e.g." in units[0].text

    def test_decimal_numbers_not_split(self):
        """Given text with decimal numbers
        When split
        Then decimal points do not cause sentence splits.
        """
        text = "Revenue was $10.5 billion. That represents 12.3% growth."
        units = ClaimExtractor._split_sentences(text)
        assert len(units) == 2
        assert "10.5" in units[0].text
        assert "12.3%" in units[1].text

    def test_fiscal_periods_not_split(self):
        """Given fiscal period references like Q1 FY2025
        When split
        Then the period reference stays intact.
        """
        text = "In Q1 FY2025, revenue was $10B."
        units = ClaimExtractor._split_sentences(text)
        assert len(units) == 1
        assert "Q1" in units[0].text

    def test_empty_input(self):
        """Given empty or whitespace-only input
        When split
        Then returns empty list.
        """
        assert ClaimExtractor._split_sentences("") == []
        assert ClaimExtractor._split_sentences("   ") == []
        assert ClaimExtractor._split_sentences(None) == []

    def test_short_fragments_merged(self):
        """Given short fragments (<15 chars)
        When split
        Then they are merged with the preceding sentence.
        """
        text = "Revenue was $10 billion in Q2 FY2025. Yes. Margins also improved significantly."
        units = ClaimExtractor._split_sentences(text)
        # "Yes." is <15 chars, should be merged
        texts = [u.text for u in units]
        # "Yes" should NOT be a standalone unit
        assert not any(t.strip() == "Yes." for t in texts)

    def test_indices_sequential(self):
        """Given multiple sentences
        When split
        Then indices are sequential starting from 0.
        """
        text = "First sentence here. Second sentence here. Third sentence here."
        units = ClaimExtractor._split_sentences(text)
        for i, u in enumerate(units):
            assert u.index == i

    def test_single_sentence(self):
        """Given a single sentence
        When split
        Then returns one unit.
        """
        text = "Revenue was $10 billion."
        units = ClaimExtractor._split_sentences(text)
        assert len(units) == 1


# ══════════════════════════════════════════════════════════════
# _sentence_split helper tests
# ══════════════════════════════════════════════════════════════


class TestSentenceSplitHelper:
    """Tests for the _sentence_split helper function."""

    def test_basic_split(self):
        """Given two sentences
        When split
        Then returns two parts.
        """
        parts = _sentence_split("Hello world. Goodbye world.")
        assert len(parts) == 2

    def test_abbreviation_protection(self):
        """Given abbreviations within a sentence
        When split
        Then abbreviation periods do not cause splits.
        """
        parts = _sentence_split("Common metrics, e.g. revenue and EPS, showed growth. Another sentence.")
        assert len(parts) == 2
        assert "e.g." in parts[0]

    def test_decimal_protection(self):
        """Given decimal numbers
        When split
        Then decimal points are preserved.
        """
        parts = _sentence_split("The value was 3.14 percent. Next point.")
        assert len(parts) == 2
        assert "3.14" in parts[0]


# ══════════════════════════════════════════════════════════════
# Fast mode detection tests
# ══════════════════════════════════════════════════════════════


class TestFastModeDetection:
    """Tests for ClaimExtractor._should_use_fast_mode."""

    def test_short_numeric_response(self):
        """Given <=5 sentences where >80% contain numbers
        When checked
        Then returns True.
        """
        sentences = [
            _make_sentence("Revenue was $10 billion", 0),
            _make_sentence("EPS was $1.50", 1),
            _make_sentence("Net income was $2 billion", 2),
        ]
        assert ClaimExtractor._should_use_fast_mode(sentences) is True

    def test_long_narrative_response(self):
        """Given >5 sentences
        When checked
        Then returns False regardless of content.
        """
        sentences = [_make_sentence(f"Sentence {i} with $100", i) for i in range(10)]
        assert ClaimExtractor._should_use_fast_mode(sentences) is False

    def test_mixed_short_below_threshold(self):
        """Given <=5 sentences where <=80% contain numbers
        When checked
        Then returns False.
        """
        sentences = [
            _make_sentence("Revenue was $10 billion", 0),
            _make_sentence("The company is doing well overall", 1),
            _make_sentence("In summary, results were positive", 2),
            _make_sentence("EPS grew significantly", 3),
            _make_sentence("Margins improved across all segments", 4),
        ]
        assert ClaimExtractor._should_use_fast_mode(sentences) is False

    def test_single_numeric_sentence(self):
        """Given a single numeric sentence
        When checked
        Then returns True (1/1 = 100% > 80%).
        """
        sentences = [_make_sentence("Revenue was $10 billion", 0)]
        assert ClaimExtractor._should_use_fast_mode(sentences) is True

    def test_empty_list(self):
        """Given no sentences
        When checked
        Then returns False.
        """
        assert ClaimExtractor._should_use_fast_mode([]) is False


# ══════════════════════════════════════════════════════════════
# Entailment heuristic tests
# ══════════════════════════════════════════════════════════════


class TestEntailmentCheck:
    """Tests for ClaimExtractor._entailment_check."""

    def test_numeric_value_present(self):
        """Given a numeric claim with value present in source sentence
        When checked
        Then confidence is unchanged.
        """
        sentences = [_make_sentence("Revenue was $10 billion in Q2", 0)]
        claims = [{
            "claim_type": "numeric",
            "value": 10,
            "confidence": 0.95,
            "source_sentence_index": 0,
        }]
        result = ClaimExtractor._entailment_check(claims, sentences)
        assert result[0]["confidence"] == 0.95

    def test_numeric_value_absent(self):
        """Given a numeric claim with value NOT in source sentence
        When checked
        Then confidence is reduced by 0.3.
        """
        sentences = [_make_sentence("Revenue grew significantly in Q2", 0)]
        claims = [{
            "claim_type": "numeric",
            "value": 42.5,
            "confidence": 0.9,
            "source_sentence_index": 0,
        }]
        result = ClaimExtractor._entailment_check(claims, sentences)
        assert result[0]["confidence"] == 0.6

    def test_categorical_value_present(self):
        """Given a categorical claim with value present in source
        When checked
        Then confidence is unchanged.
        """
        sentences = [_make_sentence("The CEO is Tim Cook", 0)]
        claims = [{
            "claim_type": "categorical",
            "value": "Tim Cook",
            "confidence": 1.0,
            "source_sentence_index": 0,
        }]
        result = ClaimExtractor._entailment_check(claims, sentences)
        assert result[0]["confidence"] == 1.0

    def test_categorical_value_absent(self):
        """Given a categorical claim with value NOT in source
        When checked
        Then confidence is reduced by 0.3.
        """
        sentences = [_make_sentence("The company leadership changed", 0)]
        claims = [{
            "claim_type": "categorical",
            "value": "Satya Nadella",
            "confidence": 0.85,
            "source_sentence_index": 0,
        }]
        result = ClaimExtractor._entailment_check(claims, sentences)
        assert result[0]["confidence"] == 0.55

    def test_confidence_floor_at_zero(self):
        """Given a claim with low confidence that fails entailment
        When checked
        Then confidence does not go below 0.
        """
        sentences = [_make_sentence("Some text", 0)]
        claims = [{
            "claim_type": "numeric",
            "value": 999,
            "confidence": 0.1,
            "source_sentence_index": 0,
        }]
        result = ClaimExtractor._entailment_check(claims, sentences)
        assert result[0]["confidence"] == 0.0

    def test_abbreviated_number_found(self):
        """Given a large numeric value that appears abbreviated in text
        When checked
        Then confidence is unchanged (abbreviation detected).
        """
        sentences = [_make_sentence("Revenue was 10.5 billion dollars", 0)]
        claims = [{
            "claim_type": "numeric",
            "value": 10500000000,
            "confidence": 0.9,
            "source_sentence_index": 0,
        }]
        result = ClaimExtractor._entailment_check(claims, sentences)
        assert result[0]["confidence"] == 0.9

    def test_list_claim_partial_match(self):
        """Given a list claim where some items appear in source
        When checked
        Then confidence is unchanged (any item match suffices).
        """
        sentences = [_make_sentence("Top products include iPhone, Mac, and iPad", 0)]
        claims = [{
            "claim_type": "list",
            "value": ["iPhone", "Mac", "iPad"],
            "confidence": 0.9,
            "source_sentence_index": 0,
        }]
        result = ClaimExtractor._entailment_check(claims, sentences)
        assert result[0]["confidence"] == 0.9

    def test_missing_source_sentence(self):
        """Given a claim referencing a non-existent sentence index
        When checked
        Then claim is returned unchanged (no crash).
        """
        sentences = [_make_sentence("Only sentence", 0)]
        claims = [{
            "claim_type": "numeric",
            "value": 42,
            "confidence": 0.9,
            "source_sentence_index": 99,
        }]
        result = ClaimExtractor._entailment_check(claims, sentences)
        assert result[0]["confidence"] == 0.9

    def test_none_value(self):
        """Given a claim with None value
        When checked
        Then claim is returned unchanged (no crash).
        """
        sentences = [_make_sentence("Some text", 0)]
        claims = [{
            "claim_type": "text",
            "value": None,
            "confidence": 0.9,
            "source_sentence_index": 0,
        }]
        result = ClaimExtractor._entailment_check(claims, sentences)
        assert result[0]["confidence"] == 0.9


# ══════════════════════════════════════════════════════════════
# _check_abbreviated_number tests
# ══════════════════════════════════════════════════════════════


class TestCheckAbbreviatedNumber:
    """Tests for the _check_abbreviated_number helper."""

    def test_billion(self):
        assert _check_abbreviated_number(10_500_000_000, "revenue was 10.5 billion") is True

    def test_million(self):
        assert _check_abbreviated_number(5_000_000, "costs were 5.0 million") is True

    def test_suffix_b(self):
        assert _check_abbreviated_number(10_500_000_000, "revenue was $10.5b") is True

    def test_no_match(self):
        assert _check_abbreviated_number(42, "no numbers here") is False

    def test_zero(self):
        assert _check_abbreviated_number(0, "zero") is False


# ══════════════════════════════════════════════════════════════
# Context window tests
# ══════════════════════════════════════════════════════════════


class TestContextWindow:
    """Tests for ClaimExtractor._build_context_window."""

    def test_middle_sentence(self):
        """Given a sentence in the middle of a list
        When building context with p=2, f=0
        Then returns preceding 2 sentences and no following.
        """
        sentences = [_make_sentence(f"Sentence {i}", i) for i in range(5)]
        before, after = ClaimExtractor._build_context_window(sentences, 3, 2, 0)
        assert "Sentence 1" in before
        assert "Sentence 2" in before
        assert after == ""

    def test_first_sentence(self):
        """Given the first sentence
        When building context with p=2, f=0
        Then returns empty before.
        """
        sentences = [_make_sentence(f"Sentence {i}", i) for i in range(3)]
        before, after = ClaimExtractor._build_context_window(sentences, 0, 2, 0)
        assert before == ""

    def test_with_following(self):
        """Given a sentence with following context requested
        When building context with p=0, f=2
        Then returns following sentences.
        """
        sentences = [_make_sentence(f"Sentence {i}", i) for i in range(5)]
        before, after = ClaimExtractor._build_context_window(sentences, 1, 0, 2)
        assert before == ""
        assert "Sentence 2" in after
        assert "Sentence 3" in after

    def test_selection_context_p5_f5(self):
        """Given a sentence in the middle of a list
        When building context with p=5, f=5 (selection window per Claimify Appendix D)
        Then returns up to 5 preceding and 5 following sentences.
        """
        sentences = [_make_sentence(f"Sentence {i}", i) for i in range(12)]
        before, after = ClaimExtractor._build_context_window(sentences, 6, 5, 5)
        # Should include sentences 1-5 before and 7-11 after
        assert "Sentence 1" in before
        assert "Sentence 5" in before
        assert "Sentence 7" in after
        assert "Sentence 11" in after

    def test_disambiguation_context_p5_f0(self):
        """Given a sentence in the middle
        When building context with p=5, f=0 (disambiguation window)
        Then returns preceding only.
        """
        sentences = [_make_sentence(f"Sentence {i}", i) for i in range(10)]
        before, after = ClaimExtractor._build_context_window(sentences, 7, 5, 0)
        assert "Sentence 2" in before
        assert "Sentence 6" in before
        assert after == ""


# ══════════════════════════════════════════════════════════════
# Selection stage tests (mocked LLM)
# ══════════════════════════════════════════════════════════════


class TestSelectionBatch:
    """Tests for selection with mocked LLM using new Claimify prompts."""

    @pytest.mark.asyncio
    async def test_selection_filters_not_verifiable(self):
        """Given 3 sentences where LLM marks the middle as not_verifiable
        When selection runs (per-sentence, 2 completions each)
        Then only 2 sentences are returned.
        """
        extractor = ClaimExtractor()
        sentences = [
            _make_sentence("Revenue was $10B", 0),
            _make_sentence("In summary, here are the results", 1),
            _make_sentence("EPS was $1.50", 2),
        ]

        # Per-sentence processing: detect which sentence from the user prompt
        async def mock_call_llm(model, key, system, user, temperature=None):
            if '"index": 1' in user:
                return json.dumps({"sentences": [
                    {"index": 1, "reasoning": "This is a summary intro.", "verdict": "not_verifiable", "rewritten": None},
                ]})
            elif '"index": 0' in user:
                return json.dumps({"sentences": [
                    {"index": 0, "reasoning": "Contains numeric claim.", "verdict": "verifiable", "rewritten": "unchanged"},
                ]})
            else:
                return json.dumps({"sentences": [
                    {"index": 2, "reasoning": "Contains numeric claim.", "verdict": "verifiable", "rewritten": "unchanged"},
                ]})

        with patch.object(extractor, "_call_llm", side_effect=mock_call_llm):
            result = await extractor._select_sentences(
                sentences, "query", "full response", "gpt-4o", "key"
            )

        assert len(result) == 2
        assert result[0].selection_status == "verifiable"
        assert result[1].selection_status == "verifiable"
        assert sentences[1].selection_status == "skipped"

    @pytest.mark.asyncio
    async def test_selection_rewrite(self):
        """Given a sentence that needs rewriting to remove non-verifiable parts
        When selection runs
        Then rewritten_text is set.
        """
        extractor = ClaimExtractor()
        sentences = [
            _make_sentence("Revenue was $10B and the outlook is positive", 0),
        ]

        llm_response = json.dumps({
            "sentences": [
                {"index": 0, "reasoning": "Mixed verifiable and opinion.", "verdict": "verifiable", "rewritten": "Revenue was $10B"},
            ]
        })

        with patch.object(extractor, "_call_llm", new_callable=AsyncMock, return_value=llm_response):
            result = await extractor._select_sentences(
                sentences, "query", "full response", "gpt-4o", "key"
            )

        assert len(result) == 1
        assert result[0].selection_status == "rewritten"
        assert result[0].rewritten_text == "Revenue was $10B"

    @pytest.mark.asyncio
    async def test_selection_llm_failure_passes_all(self):
        """Given an LLM call that fails
        When selection runs
        Then all sentences pass through.
        """
        extractor = ClaimExtractor()
        sentences = [
            _make_sentence("Revenue was $10B", 0),
            _make_sentence("EPS was $1.50", 1),
        ]

        with patch.object(extractor, "_call_llm", new_callable=AsyncMock, side_effect=Exception("API error")):
            result = await extractor._select_sentences(
                sentences, "query", "full response", "gpt-4o", "key"
            )

        assert len(result) == 2
        assert all(s.selection_status == "verifiable" for s in result)

    @pytest.mark.asyncio
    async def test_selection_per_sentence_call_count(self):
        """Given 8 sentences
        When selection runs (per-sentence, 2 completions each)
        Then 16 LLM calls are made (2 per sentence).
        """
        extractor = ClaimExtractor()
        sentences = [_make_sentence(f"Sentence {i} has $100", i) for i in range(8)]

        call_count = 0

        async def mock_call_llm(model, key, system, user, temperature=None):
            nonlocal call_count
            call_count += 1
            # Detect which sentence from the user prompt
            for s in sentences:
                if f'"index": {s.index}' in user:
                    return json.dumps({
                        "sentences": [
                            {"index": s.index, "reasoning": "ok", "verdict": "verifiable", "rewritten": "unchanged"}
                        ]
                    })
            return json.dumps({"sentences": [{"index": 0, "reasoning": "ok", "verdict": "verifiable", "rewritten": "unchanged"}]})

        with patch.object(extractor, "_call_llm", side_effect=mock_call_llm):
            result = await extractor._select_sentences(
                sentences, "query", "full response", "gpt-4o", "key"
            )

        assert call_count == 16  # 8 sentences * 2 completions each
        assert len(result) == 8


# ══════════════════════════════════════════════════════════════
# Disambiguation stage tests (mocked LLM)
# ══════════════════════════════════════════════════════════════


class TestDisambiguationBatch:
    """Tests for disambiguation with mocked LLM using new Claimify prompts."""

    @pytest.mark.asyncio
    async def test_disambiguation_resolves_pronoun(self):
        """Given a sentence with a pronoun
        When disambiguation runs (per-sentence, 2 completions each)
        Then disambiguated_text is set.
        """
        extractor = ClaimExtractor()
        sentences = [
            _make_sentence("Apple reported revenue.", 0),
            _make_sentence("Its revenue grew 15%.", 1),
        ]
        sentences[0].selection_status = "verifiable"
        sentences[1].selection_status = "verifiable"

        # Per-sentence processing: detect which sentence from the user prompt
        async def mock_call_llm(model, key, system, user, temperature=None):
            if '"index": 0' in user:
                return json.dumps({"sentences": [
                    {"index": 0, "reasoning": "No ambiguity.", "classification": "unnecessary", "rewritten": None},
                ]})
            else:
                return json.dumps({"sentences": [
                    {"index": 1, "reasoning": "'Its' refers to Apple.", "classification": "feasible", "rewritten": "Apple's revenue grew 15%."},
                ]})

        with patch.object(extractor, "_call_llm", side_effect=mock_call_llm):
            result = await extractor._disambiguate_sentences(
                sentences, "What is Apple's revenue?", "full response", "gpt-4o", "key"
            )

        assert result[1].disambiguated_text == "Apple's revenue grew 15%."
        assert result[0].disambiguated_text is None

    @pytest.mark.asyncio
    async def test_disambiguation_infeasible(self):
        """Given a sentence where disambiguation is infeasible
        When disambiguation runs
        Then is_ambiguous_unresolvable is set to True.
        """
        extractor = ClaimExtractor()
        sentences = [_make_sentence("It increased significantly.", 0)]
        sentences[0].selection_status = "verifiable"

        llm_response = json.dumps({
            "sentences": [{"index": 0, "reasoning": "No clear referent.", "classification": "infeasible", "rewritten": None}]
        })

        with patch.object(extractor, "_call_llm", new_callable=AsyncMock, return_value=llm_response):
            result = await extractor._disambiguate_sentences(
                sentences, "query", "full response", "gpt-4o", "key"
            )

        assert result[0].is_ambiguous_unresolvable is True

    @pytest.mark.asyncio
    async def test_disambiguation_llm_failure_keeps_originals(self):
        """Given an LLM call that fails
        When disambiguation runs
        Then original sentences are returned unchanged.
        """
        extractor = ClaimExtractor()
        sentences = [_make_sentence("Revenue grew.", 0)]
        sentences[0].selection_status = "verifiable"

        with patch.object(extractor, "_call_llm", new_callable=AsyncMock, side_effect=Exception("API error")):
            result = await extractor._disambiguate_sentences(
                sentences, "query", "full response", "gpt-4o", "key"
            )

        assert len(result) == 1
        assert result[0].disambiguated_text is None

    @pytest.mark.asyncio
    async def test_disambiguation_empty_list(self):
        """Given an empty sentence list
        When disambiguation runs
        Then returns empty list.
        """
        extractor = ClaimExtractor()
        result = await extractor._disambiguate_sentences(
            [], "query", "full response", "gpt-4o", "key"
        )
        assert result == []


# ══════════════════════════════════════════════════════════════
# Decomposition stage tests (mocked LLM)
# ══════════════════════════════════════════════════════════════


class TestDecompositionBatch:
    """Tests for decomposition with MaxClarifiedSentence and claim typing."""

    @pytest.mark.asyncio
    async def test_decomposition_extracts_claims(self):
        """Given verifiable sentences
        When decomposition runs (propositions + typing)
        Then returns properly structured claims.
        """
        extractor = ClaimExtractor()
        sentences = [
            _make_sentence("Revenue was $10 billion in Q2 FY2025.", 0),
            _make_sentence("EPS was $1.50.", 1),
        ]

        decomposition_response = json.dumps({
            "sentences": [
                {
                    "index": 0,
                    "referential_terms": "None",
                    "max_clarified_sentence": "Revenue was $10 billion in Q2 FY2025.",
                    "propositions": ["Revenue was $10 billion in Q2 FY2025."],
                },
                {
                    "index": 1,
                    "referential_terms": "None",
                    "max_clarified_sentence": "EPS was $1.50.",
                    "propositions": ["EPS was $1.50."],
                },
            ]
        })

        typing_response = json.dumps({
            "claims": [
                {
                    "proposition_index": 0,
                    "claim_type": "numeric",
                    "attribute": "Revenue",
                    "value": 10000000000,
                    "unit": "USD",
                    "period_context": "Q2 FY2025",
                    "quote": "Revenue was $10 billion in Q2 FY2025.",
                    "polarity": "positive",
                    "confidence": 0.95,
                    "hedging": False,
                    "context_qualifier": None,
                },
                {
                    "proposition_index": 1,
                    "claim_type": "numeric",
                    "attribute": "EPS",
                    "value": 1.50,
                    "unit": "USD",
                    "period_context": None,
                    "quote": "EPS was $1.50.",
                    "polarity": "positive",
                    "confidence": 0.9,
                    "hedging": False,
                    "context_qualifier": None,
                },
            ]
        })

        call_count = 0

        async def mock_call_llm(model, key, system, user, temperature=None):
            nonlocal call_count
            call_count += 1
            if "MaxClarifiedSentence" in system or "decontextualized" in system.lower():
                return decomposition_response
            else:
                return typing_response

        with patch.object(extractor, "_call_llm", side_effect=mock_call_llm):
            result = await extractor._decompose_sentences(
                sentences, "query", "full response", "", "gpt-4o", "key"
            )

        assert len(result) == 2
        assert result[0]["claim_type"] == "numeric"
        assert result[0]["attribute"] == "Revenue"
        assert result[0]["source_sentence_index"] == 0
        assert result[1]["source_sentence_index"] == 1
        # 2 calls: 1 decomposition batch + 1 typing batch
        assert call_count == 2

    @pytest.mark.asyncio
    async def test_decomposition_max_clarified_sentence(self):
        """Given a sentence with referential terms
        When decomposition runs
        Then MaxClarifiedSentence resolves them before proposition extraction.
        """
        extractor = ClaimExtractor()
        sentences = [_make_sentence("Its revenue grew 15%.", 0)]

        decomposition_response = json.dumps({
            "sentences": [{
                "index": 0,
                "referential_terms": "'Its' refers to Apple (from context)",
                "max_clarified_sentence": "Apple's revenue grew 15%.",
                "propositions": ["Apple's revenue grew 15%."],
            }]
        })

        typing_response = json.dumps({
            "claims": [{
                "proposition_index": 0,
                "claim_type": "comparative",
                "attribute": "Revenue growth",
                "value": 15,
                "unit": "%",
                "period_context": None,
                "quote": "Apple's revenue grew 15%.",
                "polarity": "positive",
                "confidence": 0.9,
                "hedging": False,
                "context_qualifier": None,
            }]
        })

        async def mock_call_llm(model, key, system, user, temperature=None):
            if "MaxClarifiedSentence" in system or "decontextualized" in system.lower():
                return decomposition_response
            else:
                return typing_response

        with patch.object(extractor, "_call_llm", side_effect=mock_call_llm):
            result = await extractor._decompose_sentences(
                sentences, "What is Apple's revenue?", "full response", "", "gpt-4o", "key"
            )

        assert len(result) == 1
        assert result[0]["quote"] == "Apple's revenue grew 15%."

    @pytest.mark.asyncio
    async def test_decomposition_empty_claims(self):
        """Given a sentence with no propositions
        When decomposition runs
        Then returns empty list.
        """
        extractor = ClaimExtractor()
        sentences = [_make_sentence("No verifiable claims here.", 0)]

        decomposition_response = json.dumps({
            "sentences": [{
                "index": 0,
                "referential_terms": "None",
                "max_clarified_sentence": "No verifiable claims here.",
                "propositions": [],
            }]
        })

        async def mock_call_llm(model, key, system, user, temperature=None):
            return decomposition_response

        with patch.object(extractor, "_call_llm", side_effect=mock_call_llm):
            result = await extractor._decompose_sentences(
                sentences, "query", "full response", "", "gpt-4o", "key"
            )

        assert result == []

    @pytest.mark.asyncio
    async def test_decomposition_llm_failure_returns_empty(self):
        """Given an LLM call that fails
        When decomposition runs
        Then returns empty list.
        """
        extractor = ClaimExtractor()
        sentences = [_make_sentence("Revenue was $10B.", 0)]

        with patch.object(extractor, "_call_llm", new_callable=AsyncMock, side_effect=Exception("API error")):
            result = await extractor._decompose_sentences(
                sentences, "query", "full response", "", "gpt-4o", "key"
            )

        assert result == []

    @pytest.mark.asyncio
    async def test_decomposition_batches_of_5(self):
        """Given 7 sentences
        When decomposition runs
        Then 2 decomposition batches (5+2) plus 1 typing call = 3 LLM calls.
        """
        extractor = ClaimExtractor()
        sentences = [_make_sentence(f"Revenue {i} was ${i}B.", i) for i in range(7)]

        call_count = 0

        async def mock_call_llm(model, key, system, user, temperature=None):
            nonlocal call_count
            call_count += 1
            if "MaxClarifiedSentence" in system or "decontextualized" in system.lower():
                # Decomposition batch - return propositions for each sentence found
                results = []
                for s in sentences:
                    if f'"index": {s.index}' in user:
                        results.append({
                            "index": s.index,
                            "referential_terms": "None",
                            "max_clarified_sentence": s.text,
                            "propositions": [s.text],
                        })
                return json.dumps({"sentences": results})
            else:
                # Typing call
                claims = []
                for i in range(7):
                    claims.append({
                        "proposition_index": i,
                        "claim_type": "numeric",
                        "attribute": f"Revenue {i}",
                        "value": i * 1000000000,
                        "unit": "USD",
                        "period_context": None,
                        "quote": f"Revenue {i} was ${i}B.",
                        "polarity": "positive",
                        "confidence": 0.9,
                        "hedging": False,
                        "context_qualifier": None,
                    })
                return json.dumps({"claims": claims})

        with patch.object(extractor, "_call_llm", side_effect=mock_call_llm):
            result = await extractor._decompose_sentences(
                sentences, "query", "full response", "", "gpt-4o", "key"
            )

        # 2 decomposition batches (5+2) + 1 typing call = 3
        assert call_count == 3
        assert len(result) == 7

    @pytest.mark.asyncio
    async def test_decomposition_empty_sentences(self):
        """Given no sentences
        When decomposition runs
        Then returns empty list.
        """
        extractor = ClaimExtractor()
        result = await extractor._decompose_sentences(
            [], "query", "full response", "", "gpt-4o", "key"
        )
        assert result == []


# ══════════════════════════════════════════════════════════════
# Integration test: full pipeline
# ══════════════════════════════════════════════════════════════


class TestFullPipeline:
    """Integration test for the complete extract() pipeline with mocked LLM."""

    @pytest.mark.asyncio
    async def test_full_pipeline_normal_mode(self):
        """Given a multi-sentence response
        When the full pipeline runs (selection + disambiguation + decomposition + typing)
        Then returns claims in the expected schema with verifiable_sentence_count.
        """
        extractor = ClaimExtractor()

        agent_response = (
            "Apple reported revenue of $94.8 billion for Q1 FY2024. "
            "This represents a 2% year-over-year increase. "
            "In summary, the quarter was solid. "
            "EPS was $2.18, beating analyst estimates. "
            "The company returned $25 billion to shareholders. "
            "Tim Cook expressed optimism about the future. "
            "Services revenue reached an all-time high of $23.1 billion."
        )

        # Per-sentence selection responses (keyed by index)
        selection_by_index = {
            0: {"index": 0, "reasoning": "numeric", "verdict": "verifiable", "rewritten": "unchanged"},
            1: {"index": 1, "reasoning": "numeric", "verdict": "verifiable", "rewritten": "unchanged"},
            2: {"index": 2, "reasoning": "summary intro", "verdict": "not_verifiable", "rewritten": None},
            3: {"index": 3, "reasoning": "numeric", "verdict": "verifiable", "rewritten": "EPS was $2.18."},
            4: {"index": 4, "reasoning": "numeric", "verdict": "verifiable", "rewritten": "unchanged"},
            5: {"index": 5, "reasoning": "opinion", "verdict": "not_verifiable", "rewritten": None},
            6: {"index": 6, "reasoning": "numeric", "verdict": "verifiable", "rewritten": "unchanged"},
        }

        # Per-sentence disambiguation responses (keyed by index)
        disambiguation_by_index = {
            0: {"index": 0, "reasoning": "no ambiguity", "classification": "unnecessary", "rewritten": None},
            1: {"index": 1, "reasoning": "'This' refers to Apple's revenue", "classification": "feasible", "rewritten": "Apple's revenue represents a 2% year-over-year increase."},
            3: {"index": 3, "reasoning": "no ambiguity", "classification": "unnecessary", "rewritten": None},
            4: {"index": 4, "reasoning": "'The company' = Apple", "classification": "feasible", "rewritten": "Apple returned $25 billion to shareholders."},
            6: {"index": 6, "reasoning": "no ambiguity", "classification": "unnecessary", "rewritten": None},
        }

        decomposition_response = json.dumps({"sentences": [
            {"index": 0, "referential_terms": "None", "max_clarified_sentence": "Apple reported revenue of $94.8 billion for Q1 FY2024.",
             "propositions": ["Apple's Q1 FY2024 revenue was $94.8 billion."]},
            {"index": 1, "referential_terms": "'This' resolved to Apple's revenue", "max_clarified_sentence": "Apple's revenue represents a 2% year-over-year increase in Q1 FY2024.",
             "propositions": ["Apple's Q1 FY2024 revenue increased 2% year-over-year."]},
            {"index": 3, "referential_terms": "None", "max_clarified_sentence": "EPS was $2.18.",
             "propositions": ["EPS was $2.18."]},
            {"index": 4, "referential_terms": "'The company' resolved to Apple", "max_clarified_sentence": "Apple returned $25 billion to shareholders.",
             "propositions": ["Apple returned $25 billion to shareholders."]},
            {"index": 6, "referential_terms": "None", "max_clarified_sentence": "Services revenue reached an all-time high of $23.1 billion.",
             "propositions": ["Services revenue was $23.1 billion."]},
        ]})

        typing_response = json.dumps({"claims": [
            {"proposition_index": 0, "claim_type": "numeric", "attribute": "Revenue",
             "value": 94800000000, "unit": "USD", "period_context": "Q1 FY2024",
             "quote": "Apple's Q1 FY2024 revenue was $94.8 billion.",
             "polarity": "positive", "confidence": 0.95, "hedging": False,
             "context_qualifier": None},
            {"proposition_index": 1, "claim_type": "comparative", "attribute": "Revenue growth",
             "value": 2, "unit": "%", "period_context": "Q1 FY2024 YoY",
             "quote": "Apple's Q1 FY2024 revenue increased 2% year-over-year.",
             "polarity": "positive", "confidence": 0.9, "hedging": False,
             "context_qualifier": None},
            {"proposition_index": 2, "claim_type": "numeric", "attribute": "EPS",
             "value": 2.18, "unit": "USD", "period_context": None,
             "quote": "EPS was $2.18.",
             "polarity": "positive", "confidence": 0.95, "hedging": False,
             "context_qualifier": None},
            {"proposition_index": 3, "claim_type": "numeric", "attribute": "Shareholder returns",
             "value": 25000000000, "unit": "USD", "period_context": None,
             "quote": "Apple returned $25 billion to shareholders.",
             "polarity": "positive", "confidence": 0.9, "hedging": False,
             "context_qualifier": None},
            {"proposition_index": 4, "claim_type": "numeric", "attribute": "Services revenue",
             "value": 23100000000, "unit": "USD", "period_context": None,
             "quote": "Services revenue was $23.1 billion.",
             "polarity": "positive", "confidence": 0.95, "hedging": False,
             "context_qualifier": None},
        ]})

        call_count = 0
        # Pipeline calls: selection (7 sentences * 2 completions = 14),
        # disambiguation (5 selected * 2 completions = 10),
        # decomposition (1 batch), typing (1 call)

        async def mock_call_llm(model, key, system, user, temperature=None):
            nonlocal call_count
            call_count += 1
            if "verifiable proposition" in system.lower() and "fact-checker" in system.lower() and "decontextualize" not in system.lower() and "MaxClarifiedSentence" not in system:
                # Selection: per-sentence, detect index from user prompt
                for idx, resp in selection_by_index.items():
                    if f'"index": {idx}' in user:
                        return json.dumps({"sentences": [resp]})
                return json.dumps({"sentences": [{"index": 0, "verdict": "verifiable", "rewritten": "unchanged"}]})
            elif "decontextualize" in system.lower() and "MaxClarifiedSentence" not in system:
                # Disambiguation: per-sentence, detect index from user prompt
                for idx, resp in disambiguation_by_index.items():
                    if f'"index": {idx}' in user:
                        return json.dumps({"sentences": [resp]})
                return json.dumps({"sentences": [{"index": 0, "classification": "unnecessary", "rewritten": None}]})
            elif "MaxClarifiedSentence" in system:
                return decomposition_response
            else:
                return typing_response

        with patch.object(extractor, "_call_llm", side_effect=mock_call_llm):
            claims, verifiable_count = await extractor.extract(
                agent_response=agent_response,
                user_query="What were Apple's Q1 FY2024 results?",
                llm_model="gpt-4o",
                llm_api_key="test-key",
            )

        # Should have 5 claims from 5 verifiable sentences
        assert len(claims) == 5
        assert verifiable_count == 5

        # Verify claim schema compatibility
        required_fields = {"claim_type", "attribute", "value", "unit", "period_context",
                          "quote", "polarity", "confidence", "hedging", "context_qualifier"}
        for claim in claims:
            for field in required_fields:
                assert field in claim, f"Missing field: {field}"
            assert "source_sentence_index" in claim

    @pytest.mark.asyncio
    async def test_full_pipeline_fast_mode(self):
        """Given a short numeric response
        When the pipeline runs in fast mode
        Then only decomposition + typing LLM calls are made (no selection/disambiguation).
        """
        extractor = ClaimExtractor()

        agent_response = "Revenue: $10B. EPS: $1.50. Net income: $2B."

        decomposition_response = json.dumps({"sentences": [
            {"index": 0, "referential_terms": "None", "max_clarified_sentence": "Revenue: $10B.",
             "propositions": ["Revenue was $10 billion."]},
            {"index": 1, "referential_terms": "None", "max_clarified_sentence": "EPS: $1.50.",
             "propositions": ["EPS was $1.50."]},
            {"index": 2, "referential_terms": "None", "max_clarified_sentence": "Net income: $2B.",
             "propositions": ["Net income was $2 billion."]},
        ]})

        typing_response = json.dumps({"claims": [
            {"proposition_index": 0, "claim_type": "numeric", "attribute": "Revenue",
             "value": 10000000000, "unit": "USD", "period_context": None,
             "quote": "Revenue was $10 billion.",
             "polarity": "positive", "confidence": 0.95, "hedging": False,
             "context_qualifier": None},
            {"proposition_index": 1, "claim_type": "numeric", "attribute": "EPS",
             "value": 1.50, "unit": "USD", "period_context": None,
             "quote": "EPS was $1.50.",
             "polarity": "positive", "confidence": 0.95, "hedging": False,
             "context_qualifier": None},
            {"proposition_index": 2, "claim_type": "numeric", "attribute": "Net income",
             "value": 2000000000, "unit": "USD", "period_context": None,
             "quote": "Net income was $2 billion.",
             "polarity": "positive", "confidence": 0.95, "hedging": False,
             "context_qualifier": None},
        ]})

        call_count = 0

        async def mock_call_llm(model, key, system, user, temperature=None):
            nonlocal call_count
            call_count += 1
            if "MaxClarifiedSentence" in system:
                return decomposition_response
            else:
                return typing_response

        with patch.object(extractor, "_call_llm", side_effect=mock_call_llm):
            claims, verifiable_count = await extractor.extract(
                agent_response=agent_response,
                user_query="Financial summary",
                llm_model="gpt-4o",
                llm_api_key="test-key",
            )

        # Fast mode: 1 decomposition batch + 1 typing call = 2
        assert call_count == 2
        assert len(claims) == 3

    @pytest.mark.asyncio
    async def test_empty_response(self):
        """Given an empty agent response
        When extract runs
        Then returns empty claims and 0 verifiable count.
        """
        extractor = ClaimExtractor()
        claims, count = await extractor.extract("", "query", "gpt-4o", "key")
        assert claims == []
        assert count == 0

    @pytest.mark.asyncio
    async def test_whitespace_only_response(self):
        """Given whitespace-only agent response
        When extract runs
        Then returns empty claims and 0 verifiable count.
        """
        extractor = ClaimExtractor()
        claims, count = await extractor.extract("   \n\n  ", "query", "gpt-4o", "key")
        assert claims == []
        assert count == 0


# ══════════════════════════════════════════════════════════════
# Unresolvable sentence filtering
# ══════════════════════════════════════════════════════════════


class TestUnresolvableSentenceFiltering:
    """Tests that unresolvably ambiguous sentences are excluded from decomposition."""

    @pytest.mark.asyncio
    async def test_unresolvable_sentences_excluded_from_decomposition(self):
        """Given disambiguation flags a sentence as infeasible
        When decomposition runs
        Then that sentence is NOT included in the decomposition batch.
        """
        extractor = ClaimExtractor()

        # Track which prompts reach decomposition
        decomposition_prompts_seen = []

        async def mock_llm(llm_model, llm_api_key, system, user, temperature=None):
            if "verifiable proposition" in system.lower() and "decontextualize" not in system.lower() and "MaxClarifiedSentence" not in system:
                # Selection: per-sentence, detect index from user prompt
                if '"index": 0' in user:
                    return json.dumps({"sentences": [
                        {"index": 0, "reasoning": "ok", "verdict": "verifiable", "rewritten": "unchanged"},
                    ]})
                else:
                    return json.dumps({"sentences": [
                        {"index": 1, "reasoning": "ok", "verdict": "verifiable", "rewritten": "unchanged"},
                    ]})
            elif "decontextualize" in system.lower() and "MaxClarifiedSentence" not in system:
                # Disambiguation: per-sentence, detect index from user prompt
                if '"index": 0' in user:
                    return json.dumps({"sentences": [
                        {"index": 0, "reasoning": "ok", "classification": "unnecessary", "rewritten": None},
                    ]})
                else:
                    return json.dumps({"sentences": [
                        {"index": 1, "reasoning": "no referent", "classification": "infeasible", "rewritten": None},
                    ]})
            elif "MaxClarifiedSentence" in system:
                decomposition_prompts_seen.append(user)
                return json.dumps({"sentences": [
                    {"index": 0, "referential_terms": "None",
                     "max_clarified_sentence": "Revenue was $10B.",
                     "propositions": ["Revenue was $10 billion."]}
                ]})
            else:
                # Typing
                return json.dumps({"claims": [
                    {"proposition_index": 0, "claim_type": "numeric", "attribute": "Revenue",
                     "value": 10000000000, "unit": "USD", "quote": "Revenue was $10 billion.",
                     "polarity": "positive", "confidence": 0.9,
                     "hedging": False, "context_qualifier": None,
                     "period_context": None}
                ]})

        with patch.object(extractor, "_call_llm", side_effect=mock_llm):
            claims, count = await extractor.extract(
                agent_response="Revenue was $10B. They increased significantly.",
                user_query="Financial summary",
                llm_model="gpt-4o",
                llm_api_key="test-key",
            )

        # The decomposition prompt should only have sentence 0, not sentence 1
        assert len(decomposition_prompts_seen) == 1
        decomp_prompt = decomposition_prompts_seen[0]
        # Sentence 1 should NOT appear as a sentence entry in the JSON
        # (it may appear in the full response excerpt, which is expected)
        import re as _re
        # Check the JSON entries section — sentence entries are after "Sentences to decompose:"
        entries_section = decomp_prompt.split("Sentences to decompose:")[-1] if "Sentences to decompose:" in decomp_prompt else ""
        assert '"index": 1' not in entries_section

        assert len(claims) == 1
        assert claims[0]["attribute"] == "Revenue"


class TestBracketPenalty:
    """Tests that bracketed (inferred) attributes get reduced confidence."""

    def test_bracketed_attribute_confidence_reduced(self):
        """Given a claim with a bracketed attribute
        When entailment check runs
        Then confidence is reduced by 0.15.
        """
        sentences = [SentenceUnit(text="It grew 15%.", index=0, char_offset=0)]
        claims = [{
            "claim_type": "numeric",
            "attribute": "[Revenue]",
            "value": 15,
            "unit": "%",
            "quote": "It grew 15%",
            "source_sentence_index": 0,
            "confidence": 0.9,
        }]
        result = ClaimExtractor._entailment_check(claims, sentences)
        # 15 is in the text so no -0.3 penalty, but bracket → -0.15
        assert result[0]["confidence"] == 0.75

    def test_non_bracketed_attribute_no_penalty(self):
        """Given a claim with a non-bracketed attribute
        When entailment check runs
        Then confidence is NOT reduced by bracket penalty.
        """
        sentences = [SentenceUnit(text="Revenue grew 15%.", index=0, char_offset=0)]
        claims = [{
            "claim_type": "numeric",
            "attribute": "Revenue",
            "value": 15,
            "unit": "%",
            "quote": "Revenue grew 15%",
            "source_sentence_index": 0,
            "confidence": 0.9,
        }]
        result = ClaimExtractor._entailment_check(claims, sentences)
        assert result[0]["confidence"] == 0.9


# ══════════════════════════════════════════════════════════════
# Self-consistency tests
# ══════════════════════════════════════════════════════════════


class TestSelfConsistency:
    """Tests for the per-sentence voting (2 completions) in selection."""

    @pytest.mark.asyncio
    async def test_split_decision_keeps_sentence(self):
        """Given 2 sentences where completions split on sentence 1
        When selection runs (per-sentence, 2 completions)
        Then sentence 1 is kept (conservative: split = keep).
        """
        extractor = ClaimExtractor()
        sentences = [
            _make_sentence("Revenue was $10B", 0),
            _make_sentence("The outlook seems positive", 1),
        ]

        call_count_by_index = {0: 0, 1: 0}

        async def mock_call_llm(model, key, system, user, temperature=None):
            if '"index": 0' in user:
                call_count_by_index[0] += 1
                # Both completions agree: verifiable
                return json.dumps({"sentences": [
                    {"index": 0, "reasoning": "ok", "verdict": "verifiable", "rewritten": "unchanged"},
                ]})
            else:
                call_count_by_index[1] += 1
                if call_count_by_index[1] == 1:
                    # First completion: verifiable
                    return json.dumps({"sentences": [
                        {"index": 1, "reasoning": "ok", "verdict": "verifiable", "rewritten": "unchanged"},
                    ]})
                else:
                    # Second completion: not_verifiable
                    return json.dumps({"sentences": [
                        {"index": 1, "reasoning": "speculation", "verdict": "not_verifiable", "rewritten": None},
                    ]})

        with patch.object(extractor, "_call_llm", side_effect=mock_call_llm):
            result = await extractor._select_sentences(
                sentences, "query", "full response", "gpt-4o", "key",
            )

        # Both sentences kept: sentence 0 (both agree verifiable),
        # sentence 1 (split decision → kept conservatively)
        assert len(result) == 2
        assert result[0].index == 0
        assert result[1].index == 1

    @pytest.mark.asyncio
    async def test_self_consistency_passes_temperature(self):
        """Given self_consistency=True
        When selection runs
        Then temperature=0.2 is passed to LLM calls.
        """
        extractor = ClaimExtractor()
        sentences = [_make_sentence("Revenue was $10B", 0)]

        temperatures_seen = []

        async def mock_call_llm(model, key, system, user, temperature=None):
            temperatures_seen.append(temperature)
            return json.dumps({"sentences": [
                {"index": 0, "reasoning": "ok", "verdict": "verifiable", "rewritten": "unchanged"},
            ]})

        with patch.object(extractor, "_call_llm", side_effect=mock_call_llm):
            await extractor._select_sentences(
                sentences, "query", "full response", "gpt-4o", "key",
                self_consistency=True,
            )

        assert all(t == 0.2 for t in temperatures_seen)


# ══════════════════════════════════════════════════════════════
# GroundedEvaluator integration: feature flag
# ══════════════════════════════════════════════════════════════


class TestGroundedEvaluatorUsesClaimExtractor:
    """Tests that GroundedEvaluator uses ClaimExtractor for extraction."""

    @pytest.mark.asyncio
    async def test_evaluate_uses_claim_extractor(self):
        """Given a GroundedEvaluator instance
        When evaluate() is called
        Then ClaimExtractor.extract() is invoked.
        """
        from unittest.mock import AsyncMock, patch, MagicMock
        from app.services.grounded_evaluator import GroundedEvaluator

        evaluator = GroundedEvaluator()
        mock_extractor = MagicMock()
        mock_extractor.extract = AsyncMock(return_value=([], 0))

        with patch("app.services.claim_extractor.ClaimExtractor", return_value=mock_extractor):
            result = await evaluator.evaluate(
                agent_response="Revenue was $10B.",
                user_query="What is the revenue?",
                gt_rows=[], gt_columns=[], gt_raw_text=None,
                content_mode="structured", synonym_map=None,
                tolerance=1.0, tolerance_mode="percent",
                llm_model="gpt-4o-mini", llm_api_key="test-key",
            )

        mock_extractor.extract.assert_called_once()
        assert result.verdict == "no_claims"


# ══════════════════════════════════════════════════════════════
# _compute_extraction_coverage with verifiable_sentence_count
# ══════════════════════════════════════════════════════════════


class TestExtractionCoverageWithCount:
    """Tests for _compute_extraction_coverage when verifiable_sentence_count is provided."""

    def test_coverage_with_count(self):
        """Given a verifiable_sentence_count
        When computing coverage
        Then uses it as denominator instead of regex heuristic.
        """
        from app.services.grounded_evaluator import GroundedEvaluator
        evaluator = GroundedEvaluator()

        # 5 claims from 5 verifiable sentences → 100% coverage
        claims = [{"quote": f"claim {i}"} for i in range(5)]
        coverage, warning = evaluator._compute_extraction_coverage(
            "Some agent response with multiple sentences.",
            claims,
            verifiable_sentence_count=5,
        )
        assert coverage == 1.0
        assert warning is None
