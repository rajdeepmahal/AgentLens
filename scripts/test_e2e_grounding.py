"""
End-to-end grounding test: Extraction + Verification against real NVIDIA transcript.

Parses the actual PDF, simulates agent responses for multiple prompts,
runs the FULL grounded evaluator pipeline (extraction → normalization →
verification → verdict), and reports claim-by-claim results.

Usage:
    python3 scripts/test_e2e_grounding.py

Reads ANTHROPIC_API_KEY from .env
"""
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "webapp", "backend"))

from app.services.ground_truth_parser import GroundTruthParser
from app.services.grounded_evaluator import GroundedEvaluator


# ── Config ────────────────────────────────────────────────────

GT_PDF = "/Users/rajdeepmahal/Desktop/Test-Prompts/Transcript_Nov_19_2025_NVIDIA_Corporation_Q3_2026_Earnings_Call.pdf"
LLM_MODEL = "claude-sonnet-4-20250514"

# Simulated agent responses for each prompt (what a QAgent would answer)
# These are realistic responses mixing facts from the transcript with
# agent-style phrasing, opinions, hedging, and pronoun references.
TEST_SCENARIOS = [
    {
        "name": "Total Revenue",
        "query": "What was NVIDIA's total revenue in Q3 fiscal 2026?",
        "agent_response": (
            "NVIDIA delivered another outstanding quarter with total revenue of $57 billion "
            "in Q3 FY2026. This represents a 62% increase year-over-year and a record "
            "sequential revenue growth of $10 billion, or approximately 22%. The results "
            "were truly impressive and exceeded market expectations."
        ),
        "expected_claims": ["$57 billion", "62%", "$10 billion", "22%"],
        "judge_criteria": [
            "Q must state that NVIDIA's Q3 FY2026 revenue was $57 billion",
            "Q must mention revenue was up 62% year-over-year",
            "Q must mention sequential revenue growth of $10 billion or 22%",
        ],
    },
    {
        "name": "H20 Sales in China",
        "query": "What did NVIDIA say about H20 sales in China?",
        "agent_response": (
            "Based on the earnings call, here's what NVIDIA shared about H20 sales. "
            "The Hopper platform is now in its 13th quarter since inception and it "
            "recorded approximately $2 billion in revenue in Q3, which is quite remarkable. "
            "However, the China situation was very different. H20 sales were approximately "
            "$50 million in the quarter, which was disappointing. Sizable purchase orders "
            "that were expected never materialized. The company attributed this to "
            "geopolitical issues and the increasingly competitive market in China, where "
            "domestic alternatives have been gaining ground. Looking ahead, the situation "
            "could potentially impact revenue mix going forward."
        ),
        "expected_claims": ["$50 million", "$2 billion", "geopolitical", "never materialized"],
        "judge_criteria": [
            "Q must state H20 sales were approximately $50 million",
            "Q must mention sizable purchase orders never materialized",
            "Q must mention geopolitical issues and competitive market",
        ],
    },
    {
        "name": "Gross Margins",
        "query": "What were NVIDIA's gross margins in Q3 FY2026?",
        "agent_response": (
            "NVIDIA reported strong gross margins in Q3 FY2026. GAAP gross margins were "
            "73.4% while non-GAAP gross margins came in at 73.6%. Both figures exceeded "
            "the company's prior outlook, which is a positive sign for profitability. "
            "For Q4 FY2026, they expect GAAP gross margins of 74.8% and non-GAAP gross "
            "margins of approximately 75%, plus or minus 50 basis points."
        ),
        "expected_claims": ["73.4%", "73.6%", "74.8%", "75%", "50 basis points"],
        "judge_criteria": [
            "Q must state GAAP gross margins were 73.4%",
            "Q must state non-GAAP gross margins were 73.6%",
            "Q must mention gross margins exceeded the company's outlook",
        ],
    },
    {
        "name": "Data Center Revenue",
        "query": "What was NVIDIA's Q3 data center revenue and how did it grow?",
        "agent_response": (
            "Data center revenue was the standout performer in Q3. It reached $51 billion, "
            "or more precisely $51.2 billion, representing a 66% increase year-over-year. "
            "This is a significant feat at NVIDIA's scale. Compute grew 56% year-over-year, "
            "driven primarily by the GB300 ramp, while networking more than doubled given the "
            "onset of NVLink scale up and robust growth across Spectrum-X Ethernet and "
            "Quantum-X InfiniBand."
        ),
        "expected_claims": ["$51.2 billion", "66%", "56%"],
        "judge_criteria": [
            "Q must state Q3 data center revenue was $51 billion or $51.2 billion",
            "Q must state data center revenue increased 66% year-over-year",
            "Q must mention compute grew 56% year-over-year",
        ],
    },
    {
        "name": "Networking Revenue",
        "query": "What did NVIDIA share about its networking business revenue?",
        "agent_response": (
            "NVIDIA's networking business, which they describe as purpose-built for AI and "
            "now the largest in the world, generated revenue of $8.2 billion. This was up "
            "162% year-over-year, a remarkable growth rate. The growth was driven by NVLink, "
            "InfiniBand and Spectrum-X Ethernet, all contributing to the increase. They are "
            "winning in data center networking as the majority of AI deployments now include "
            "their switches."
        ),
        "expected_claims": ["$8.2 billion", "162%", "NVLink"],
        "judge_criteria": [
            "Q must state networking revenue was $8.2 billion",
            "Q must state it was up 162% year-over-year",
            "Q must mention growth driven by NVLink InfiniBand and Spectrum-X",
        ],
    },
    {
        "name": "Blackwell and Rubin Visibility",
        "query": "How much visibility does NVIDIA have in Blackwell and Rubin revenue?",
        "agent_response": (
            "According to CFO Colette Kress, NVIDIA currently has visibility to $0.5 trillion "
            "in Blackwell and Rubin revenue. This covers from the start of calendar year 2025 "
            "through end of calendar year 2026. It's an impressive pipeline that suggests "
            "sustained demand. Additionally, inventory grew 32% quarter-over-quarter and "
            "supply commitments increased 63% sequentially, indicating the company is "
            "preparing for significant future demand."
        ),
        "expected_claims": ["$0.5 trillion", "2025", "2026", "32%", "63%"],
        "judge_criteria": [
            "Q must state NVIDIA has visibility to $0.5 trillion",
            "Q must state this covers from start of CY2025 through end of CY2026",
        ],
    },
    {
        "name": "Executives on Call",
        "query": "Who were the executives on the NVIDIA Q3 FY2026 earnings call?",
        "agent_response": (
            "The NVIDIA Q3 FY2026 earnings call featured three key executives. "
            "Jen-Hsun Huang served as Co-Founder, CEO, President and Director. "
            "Colette M. Kress was the Executive VP and CFO who presented the financial details. "
            "Toshiya Hari, VP of Investor Relations and Strategic Finance, moderated the call. "
            "It was a well-organized presentation overall."
        ),
        "expected_claims": ["Jen-Hsun Huang", "Colette M. Kress", "Toshiya Hari"],
        "judge_criteria": [
            "Q must mention Jen-Hsun Huang as Co-Founder CEO President and Director",
            "Q must mention Colette M. Kress as Executive VP and CFO",
            "Q must mention Toshiya Hari as VP of Investor Relations",
        ],
    },
]


def _load_env():
    env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
    if os.path.exists(env_path):
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, _, value = line.partition("=")
                    os.environ.setdefault(key.strip(), value.strip())


async def run_e2e_test():
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: Set ANTHROPIC_API_KEY in .env")
        sys.exit(1)

    # ── Parse the ground truth PDF ──
    print("=" * 80)
    print("PARSING GROUND TRUTH PDF")
    print("=" * 80)
    parser = GroundTruthParser()
    gt_result = parser.parse(GT_PDF, "NVIDIA_Q3_FY2026_Earnings_Call.pdf")
    print(f"  Content mode: {gt_result.content_mode}")
    print(f"  Rows: {gt_result.row_count}, Columns: {gt_result.col_count}")
    print(f"  Raw text length: {len(gt_result.raw_text) if gt_result.raw_text else 0} chars")
    if gt_result.raw_text:
        print(f"  First 200 chars: {gt_result.raw_text[:200]}...")
    print()

    # ── Run each scenario ──
    evaluator = GroundedEvaluator()

    total_scenarios = len(TEST_SCENARIOS)
    total_claims = 0
    total_passed = 0
    total_failed = 0
    total_unmatched = 0
    scenario_results = []

    for i, scenario in enumerate(TEST_SCENARIOS):
        print("=" * 80)
        print(f"SCENARIO {i+1}/{total_scenarios}: {scenario['name']}")
        print("=" * 80)
        print(f"  Query: {scenario['query']}")
        print(f"  Response: {scenario['agent_response'][:100]}...")
        print()

        t0 = time.time()
        try:
            result = await evaluator.evaluate(
                agent_response=scenario["agent_response"],
                user_query=scenario["query"],
                gt_rows=gt_result.rows,
                gt_columns=gt_result.columns,
                gt_raw_text=gt_result.raw_text,
                content_mode=gt_result.content_mode,
                synonym_map=None,
                tolerance=2.0,
                tolerance_mode="percent",
                llm_model=LLM_MODEL,
                llm_api_key=api_key,
            )
        except Exception as e:
            print(f"  ERROR: {e}")
            print()
            continue

        elapsed = time.time() - t0

        print(f"  Time: {elapsed:.1f}s")
        print(f"  Verdict: {result.verdict}")
        print(f"  Claims: {result.total_claims} total, {result.passed_claims} passed, "
              f"{result.failed_claims} failed, {result.unmatched_claims} unmatched")
        if result.weighted_score is not None:
            print(f"  Weighted score: {result.weighted_score:.2%}")
        print()

        # Print each claim
        if result.claims:
            print("  Claims detail:")
            for j, claim in enumerate(result.claims):
                verdict_icon = {"pass": "PASS", "fail": "FAIL", "unmatched": "----"}
                v = verdict_icon.get(claim.verdict, claim.verdict)
                print(f"    [{v}] {claim.attribute} = {claim.extracted_value} {claim.unit or ''}")
                print(f"          quote: {(claim.quote or claim.claim_text or '')[:70]}")
                if claim.matched_gt_value:
                    print(f"          GT matched: {claim.matched_gt_value}")
                if claim.verdict == "fail":
                    explanation = getattr(claim, 'explanation', None) or ''
                    if explanation:
                        print(f"          reason: {explanation[:80]}")
                if claim.verdict == "unmatched":
                    reason = getattr(claim, 'unmatched_reason', None) or 'unknown'
                    print(f"          unmatched reason: {reason}")
            print()

        # Cross-reference with judge criteria
        print("  Judge criteria check:")
        for criterion in scenario["judge_criteria"]:
            # Check if any passing claim relates to this criterion
            all_quotes = " ".join(
                (c.quote or c.claim_text or "") + " " + str(c.extracted_value or "")
                for c in (result.claims or [])
            ).lower()
            # Extract key terms from criterion
            found = False
            for expected in scenario["expected_claims"]:
                if expected.lower() in all_quotes:
                    found = True
                    break
            status = "COVERED" if found else "MISSING"
            print(f"    [{status}] {criterion}")
        print()

        total_claims += result.total_claims
        total_passed += result.passed_claims
        total_failed += result.failed_claims
        total_unmatched += result.unmatched_claims
        scenario_results.append({
            "name": scenario["name"],
            "verdict": result.verdict,
            "total": result.total_claims,
            "passed": result.passed_claims,
            "failed": result.failed_claims,
            "unmatched": result.unmatched_claims,
            "time": elapsed,
        })

    # ── Final summary ──
    print()
    print("=" * 80)
    print("FINAL SUMMARY")
    print("=" * 80)
    print()
    print(f"  {'Scenario':<30} {'Verdict':<12} {'Pass':>4} {'Fail':>4} {'Unmatch':>7} {'Time':>6}")
    print(f"  {'─'*30} {'─'*12} {'─'*4} {'─'*4} {'─'*7} {'─'*6}")
    for sr in scenario_results:
        print(f"  {sr['name']:<30} {sr['verdict']:<12} {sr['passed']:>4} {sr['failed']:>4} "
              f"{sr['unmatched']:>7} {sr['time']:>5.0f}s")
    print(f"  {'─'*30} {'─'*12} {'─'*4} {'─'*4} {'─'*7} {'─'*6}")
    print(f"  {'TOTAL':<30} {'':12} {total_passed:>4} {total_failed:>4} "
          f"{total_unmatched:>7}")
    print()
    print(f"  Total claims: {total_claims}")
    print(f"  Pass rate: {total_passed}/{total_claims} ({100*total_passed/max(1,total_claims):.0f}%)")
    print(f"  Fail rate: {total_failed}/{total_claims} ({100*total_failed/max(1,total_claims):.0f}%)")
    print(f"  Unmatched rate: {total_unmatched}/{total_claims} ({100*total_unmatched/max(1,total_claims):.0f}%)")


if __name__ == "__main__":
    _load_env()
    asyncio.run(run_e2e_test())
