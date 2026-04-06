"""
Manual test script for the Claimify-inspired claim extraction pipeline.

Usage:
    python3 scripts/test_claim_extraction.py --api-key YOUR_OPENAI_KEY [--model gpt-4o-mini]

Tests the new pipeline against a realistic NVIDIA earnings Q&A scenario.
Prints stage-by-stage output so you can see exactly what each stage does.
"""
import asyncio
import argparse
import json
import sys
import os
import time

# Add the backend to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "webapp", "backend"))

from app.services.claim_extractor import ClaimExtractor, SentenceUnit


# ── Test data: simulated agent response for NVIDIA Q3 FY2026 ──
# This is what a QAgent might say when asked about the earnings call transcript.

USER_QUERY = "What was NVIDIA's total revenue in Q3 fiscal 2026?"

# Realistic agent response mixing verifiable facts with opinions/hedging
AGENT_RESPONSE = """NVIDIA delivered another outstanding quarter with total revenue of $57 billion in Q3 FY2026. This represents a 62% increase year-over-year and a record sequential revenue growth of $10 billion, or approximately 22%.

The results were truly impressive and exceeded market expectations. Data center revenue was the primary driver, reaching $51.2 billion and increasing 66% year-over-year. Compute grew 56% year-over-year, driven primarily by the GB300 ramp.

Networking revenue was $8.2 billion, up 162% year-over-year, driven by NVLink, InfiniBand and Spectrum-X Ethernet. Gaming revenue came in at $4.3 billion, up 30% year-over-year, while professional visualization revenue was $760 million, up 56% year-over-year.

GAAP gross margins were 73.4% and non-GAAP gross margins were 73.6%, both exceeding the company's outlook. Looking ahead, the company should continue to benefit from strong AI demand.

For Q4 FY2026, NVIDIA expects total revenue of approximately $65 billion, plus or minus 2%, implying about 14% sequential growth. Non-GAAP gross margins are expected to be 75%, plus or minus 50 basis points."""

# Ground truth context (what the transcript actually says)
GT_CONTEXT = """Ground truth fields/metrics: "Total Revenue", "Data Center Revenue", "Networking Revenue", "Gaming Revenue", "Professional Visualization Revenue", "Automotive Revenue", "GAAP Gross Margin", "Non-GAAP Gross Margin", "Q4 Revenue Guidance"
Sample ground truth values:
  Total Revenue: $57 billion
  Data Center Revenue: $51.2 billion
  Networking Revenue: $8.2 billion
  Gaming Revenue: $4.3 billion
  GAAP Gross Margin: 73.4%
  Non-GAAP Gross Margin: 73.6%"""


async def run_test(api_key: str, model: str):
    extractor = ClaimExtractor()

    print("=" * 70)
    print("CLAIM EXTRACTION PIPELINE TEST")
    print("=" * 70)
    print(f"Model: {model}")
    print(f"Query: {USER_QUERY}")
    print(f"Response length: {len(AGENT_RESPONSE)} chars")
    print()

    # ── Stage 0: Sentence splitting ──
    print("─" * 70)
    print("STAGE 0: SENTENCE SPLITTING")
    print("─" * 70)
    sentences = extractor._split_sentences(AGENT_RESPONSE)
    for s in sentences:
        print(f"  [{s.index}] {s.text[:100]}{'...' if len(s.text) > 100 else ''}")
    print(f"\n  Total: {len(sentences)} sentences")

    # Fast mode check
    fast = extractor._should_use_fast_mode(sentences)
    print(f"  Fast mode: {fast}")
    print()

    # ── Stage 1: Selection ──
    print("─" * 70)
    print("STAGE 1: SELECTION (filtering non-verifiable sentences)")
    print("─" * 70)
    t0 = time.time()
    selected = await extractor._select_sentences(
        sentences, USER_QUERY, AGENT_RESPONSE, model, api_key
    )
    t1 = time.time()
    print(f"  Time: {t1 - t0:.1f}s")
    print(f"  Kept: {len(selected)}/{len(sentences)} sentences")
    for s in selected:
        status = s.selection_status
        text = s.rewritten_text if s.rewritten_text else s.text
        label = f" [REWRITTEN]" if s.selection_status == "rewritten" else ""
        print(f"  [{s.index}] {status}{label}: {text[:90]}{'...' if len(text) > 90 else ''}")
    print()

    skipped = [s for s in sentences if s not in selected]
    if skipped:
        print(f"  SKIPPED ({len(skipped)}):")
        for s in skipped:
            print(f"    [{s.index}] {s.text[:80]}...")
    print()

    # ── Stage 2: Disambiguation ──
    print("─" * 70)
    print("STAGE 2: DISAMBIGUATION (resolving pronouns/ambiguity)")
    print("─" * 70)
    t0 = time.time()
    disambiguated = await extractor._disambiguate_sentences(
        selected, USER_QUERY, AGENT_RESPONSE, model, api_key
    )
    t1 = time.time()
    print(f"  Time: {t1 - t0:.1f}s")

    changed = [s for s in disambiguated if s.disambiguated_text]
    unresolvable = [s for s in disambiguated if s.is_ambiguous_unresolvable]
    unchanged = [s for s in disambiguated if not s.disambiguated_text and not s.is_ambiguous_unresolvable]

    print(f"  Unchanged: {len(unchanged)}, Resolved: {len(changed)}, Unresolvable: {len(unresolvable)}")
    for s in changed:
        print(f"  [{s.index}] RESOLVED: {s.disambiguated_text[:90]}...")
    for s in unresolvable:
        print(f"  [{s.index}] UNRESOLVABLE: {s.text[:80]}...")
    print()

    # Filter unresolvable before decomposition
    decomposable = [s for s in disambiguated if not s.is_ambiguous_unresolvable]

    # ── Stage 3: Decomposition ──
    print("─" * 70)
    print("STAGE 3: DECOMPOSITION (MaxClarifiedSentence → propositions → typed claims)")
    print("─" * 70)
    t0 = time.time()
    claims = await extractor._decompose_sentences(
        decomposable, USER_QUERY, AGENT_RESPONSE, GT_CONTEXT, model, api_key
    )
    t1 = time.time()
    print(f"  Time: {t1 - t0:.1f}s")
    print(f"  Claims extracted: {len(claims)}")
    print()

    for i, claim in enumerate(claims):
        print(f"  Claim {i + 1}:")
        print(f"    type:       {claim.get('claim_type')}")
        print(f"    attribute:  {claim.get('attribute')}")
        print(f"    value:      {claim.get('value')}")
        print(f"    unit:       {claim.get('unit')}")
        print(f"    period:     {claim.get('period_context')}")
        print(f"    quote:      {claim.get('quote', '')[:80]}")
        print(f"    confidence: {claim.get('confidence')}")
        print(f"    hedging:    {claim.get('hedging')}")
        print(f"    qualifier:  {claim.get('context_qualifier')}")
        print()

    # ── Stage 4: Entailment check ──
    print("─" * 70)
    print("STAGE 4: ENTAILMENT CHECK (verify claims appear in source text)")
    print("─" * 70)
    claims_checked = extractor._entailment_check(claims, sentences)
    penalized = [c for c in claims_checked if c.get("confidence", 1.0) < 0.8]
    print(f"  Claims with reduced confidence: {len(penalized)}/{len(claims_checked)}")
    for c in penalized:
        print(f"    - {c.get('attribute')}: confidence={c.get('confidence')} (value={c.get('value')})")
    print()

    # ── Summary ──
    print("=" * 70)
    print("SUMMARY")
    print("=" * 70)
    print(f"  Sentences:        {len(sentences)}")
    print(f"  After selection:  {len(selected)} ({len(sentences) - len(selected)} filtered)")
    print(f"  After disambig:   {len(decomposable)} ({len(unresolvable)} unresolvable)")
    print(f"  Claims extracted: {len(claims_checked)}")
    print()

    # Cross-reference with judge criteria from CSV
    print("─" * 70)
    print("CROSS-REFERENCE WITH JUDGE CRITERIA")
    print("─" * 70)
    criteria = [
        ("Revenue = $57 billion", "57"),
        ("Revenue up 62% YoY", "62"),
        ("Sequential growth of $10B or 22%", "22"),
    ]
    for description, value_fragment in criteria:
        found = any(
            str(c.get("value", "")).startswith(value_fragment) or
            value_fragment in str(c.get("quote", ""))
            for c in claims_checked
        )
        status = "FOUND" if found else "MISSING"
        print(f"  [{status}] {description}")

    print()
    print("Done. Review the output above to assess extraction quality.")


# ── Narrative test: ambiguous, opinion-heavy, pronoun-laden ────

NARRATIVE_QUERY = "What did NVIDIA say about H20 sales in China?"

# This simulates a messy, narrative agent response with:
# - Pronouns ("they", "it", "the company", "we")
# - Hedging ("approximately", "seems", "could")
# - Opinions mixed with facts ("disappointing", "concerning trend")
# - Temporal ambiguity ("last quarter", "the same period")
# - Structural ambiguity ("sizable purchase orders never materialized")
# - Introduction/conclusion sentences
# - Attribution ambiguity (who said what)
NARRATIVE_RESPONSE = """Based on the earnings call transcript, here's what NVIDIA shared about their China H20 sales situation.

The Hopper platform is now in its 13th quarter since inception. It recorded approximately $2 billion in revenue in Q3, which is quite remarkable for a platform of that age. However, the China situation painted a very different picture.

H20 sales were approximately $50 million in the quarter, which was disappointing. Sizable purchase orders that were expected never materialized. The company attributed this to geopolitical issues and the increasingly competitive market in China, where domestic alternatives have been gaining ground.

While we were disappointed in the current state, Jensen Huang emphasized that they remain committed to continued engagement with both U.S. and China governments. He believes America must win the support of every developer and be the platform of choice for every commercial business, including those in China.

It's worth noting that this represents a significant decline from previous quarters. The situation could potentially impact NVIDIA's revenue mix going forward, though the overall data center business more than compensated.

Looking at the broader context, Colette Kress mentioned that they have visibility to $0.5 trillion in Blackwell and Rubin revenue from the start of calendar year 2025 through end of calendar year 2026. Inventory grew 32% quarter-over-quarter and supply commitments increased 63% sequentially, suggesting the company is betting heavily on future demand despite the China headwinds.

In my assessment, the H20 situation in China appears to be a manageable issue given NVIDIA's overall growth trajectory."""

NARRATIVE_GT_CONTEXT = """Ground truth fields/metrics: "H20 Sales", "Hopper Revenue", "Blackwell and Rubin Revenue Visibility", "Inventory Growth QoQ", "Supply Commitments Growth QoQ"
Sample ground truth values:
  H20 Sales: approximately $50 million
  Hopper Revenue Q3: approximately $2 billion
  Blackwell and Rubin Revenue Visibility: $0.5 trillion
  Inventory Growth QoQ: 32%
  Supply Commitments Growth QoQ: 63%"""

NARRATIVE_CRITERIA = [
    ("H20 sales ~$50 million", "50"),
    ("Sizable purchase orders never materialized", "never materialized"),
    ("Geopolitical issues and competitive market", "geopolitical"),
    ("Visibility to $0.5 trillion Blackwell/Rubin", "0.5"),
    ("Inventory grew 32% QoQ", "32"),
]


async def run_narrative_test(api_key: str, model: str):
    extractor = ClaimExtractor()

    print("\n\n")
    print("=" * 70)
    print("NARRATIVE TEST — AMBIGUOUS, OPINION-HEAVY RESPONSE")
    print("=" * 70)
    print(f"Query: {NARRATIVE_QUERY}")
    print(f"Response length: {len(NARRATIVE_RESPONSE)} chars")
    print()

    # Stage 0
    print("─" * 70)
    print("STAGE 0: SENTENCE SPLITTING")
    print("─" * 70)
    sentences = extractor._split_sentences(NARRATIVE_RESPONSE)
    for s in sentences:
        print(f"  [{s.index}] {s.text[:100]}{'...' if len(s.text) > 100 else ''}")
    print(f"\n  Total: {len(sentences)} sentences")
    print()

    # Stage 1: Selection — this is the KEY test
    print("─" * 70)
    print("STAGE 1: SELECTION — Can it filter opinions from facts?")
    print("─" * 70)
    print("  Expected to SKIP:")
    print("    - 'Based on the earnings call transcript, here's what...' (intro)")
    print("    - '...which was disappointing' (opinion)")
    print("    - 'It's worth noting that this represents...' (interpretation)")
    print("    - 'The situation could potentially impact...' (speculation)")
    print("    - 'In my assessment, the H20 situation...' (opinion)")
    print()
    t0 = time.time()
    selected = await extractor._select_sentences(
        sentences, NARRATIVE_QUERY, NARRATIVE_RESPONSE, model, api_key
    )
    t1 = time.time()
    print(f"  Time: {t1 - t0:.1f}s")
    print(f"  Kept: {len(selected)}/{len(sentences)} sentences")
    print()
    for s in selected:
        label = " [REWRITTEN]" if s.selection_status == "rewritten" else ""
        text = s.rewritten_text if s.rewritten_text else s.text
        print(f"  [{s.index}] {s.selection_status}{label}: {text[:90]}{'...' if len(text) > 90 else ''}")
    print()
    skipped = [s for s in sentences if s not in selected]
    if skipped:
        print(f"  SKIPPED ({len(skipped)}):")
        for s in skipped:
            print(f"    [{s.index}] {s.text[:90]}{'...' if len(s.text) > 90 else ''}")
    print()

    # Stage 2: Disambiguation — can it resolve "they", "it", "the company"?
    print("─" * 70)
    print("STAGE 2: DISAMBIGUATION — Can it resolve pronouns?")
    print("─" * 70)
    print("  Expected resolutions:")
    print("    - 'they remain committed' → 'NVIDIA remains committed'")
    print("    - 'He believes' → 'Jensen Huang believes'")
    print("    - 'the company' → 'NVIDIA'")
    print("    - 'they have visibility' → 'NVIDIA has visibility'")
    print()
    t0 = time.time()
    disambiguated = await extractor._disambiguate_sentences(
        selected, NARRATIVE_QUERY, NARRATIVE_RESPONSE, model, api_key
    )
    t1 = time.time()
    print(f"  Time: {t1 - t0:.1f}s")
    changed = [s for s in disambiguated if s.disambiguated_text]
    unresolvable = [s for s in disambiguated if s.is_ambiguous_unresolvable]
    print(f"  Resolved: {len(changed)}, Unresolvable: {len(unresolvable)}")
    for s in changed:
        print(f"  [{s.index}] BEFORE: {s.text[:80]}...")
        print(f"         AFTER:  {s.disambiguated_text[:80]}...")
    for s in unresolvable:
        print(f"  [{s.index}] UNRESOLVABLE: {s.text[:80]}...")
    print()

    decomposable = [s for s in disambiguated if not s.is_ambiguous_unresolvable]

    # Stage 3: Decomposition
    print("─" * 70)
    print("STAGE 3: DECOMPOSITION")
    print("─" * 70)
    t0 = time.time()
    claims = await extractor._decompose_sentences(
        decomposable, NARRATIVE_QUERY, NARRATIVE_RESPONSE, NARRATIVE_GT_CONTEXT,
        model, api_key
    )
    t1 = time.time()
    print(f"  Time: {t1 - t0:.1f}s")
    print(f"  Claims: {len(claims)}")
    print()
    for i, c in enumerate(claims):
        print(f"  Claim {i+1}: [{c.get('claim_type')}] {c.get('attribute')} = {c.get('value')} {c.get('unit') or ''}"
              f"  (conf={c.get('confidence')}, hedging={c.get('hedging')})")
        print(f"    quote: {c.get('quote', '')[:80]}")
    print()

    # Stage 4: Entailment
    claims = extractor._entailment_check(claims, sentences)

    # Cross-reference
    print("─" * 70)
    print("CROSS-REFERENCE WITH JUDGE CRITERIA")
    print("─" * 70)
    for desc, fragment in NARRATIVE_CRITERIA:
        found = any(
            fragment in str(c.get("value", "")) or
            fragment in str(c.get("quote", ""))
            for c in claims
        )
        print(f"  [{'FOUND' if found else 'MISSING'}] {desc}")

    print()
    total_time = sum(1 for _ in [])  # placeholder
    print("Done. Compare selection/disambiguation quality with the clean financial test above.")


def _load_env():
    """Load .env file from project root."""
    env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
    if os.path.exists(env_path):
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, _, value = line.partition("=")
                    os.environ.setdefault(key.strip(), value.strip())


if __name__ == "__main__":
    _load_env()

    parser = argparse.ArgumentParser(description="Test claim extraction pipeline")
    parser.add_argument("--api-key", default=None, help="API key (or set ANTHROPIC_API_KEY in .env)")
    parser.add_argument("--model", default="claude-sonnet-4-20250514", help="LLM model")
    args = parser.parse_args()

    api_key = args.api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: No API key. Set ANTHROPIC_API_KEY in .env or pass --api-key")
        sys.exit(1)

    async def run_all():
        await run_test(api_key, args.model)
        await run_narrative_test(api_key, args.model)

    asyncio.run(run_all())
