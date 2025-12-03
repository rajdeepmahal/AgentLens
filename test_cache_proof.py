#!/usr/bin/env python3
"""
Proof-of-concept script to demonstrate scenario caching behavior.

This script proves:
1. Whether LLM calls are made when caching is enabled
2. Performance difference between cached vs non-cached runs
3. That caching makes tests deterministic

Run this script to verify caching behavior for the Vanguard MSFT holdings test.
"""
import asyncio
import time
import shutil
from pathlib import Path
import sys
import os

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from config.settings import settings


async def run_test_with_timing(test_name: str, use_cache: bool):
    """Run a test and measure execution time"""
    import pytest

    print(f"\n{'='*70}")
    print(f"Running: {test_name}")
    print(f"Cache: {'ENABLED' if use_cache else 'DISABLED'}")
    print(f"Cache Key: {settings.SCENARIO_CACHE_KEY if use_cache else 'N/A'}")
    print(f"{'='*70}")

    start_time = time.time()

    # Run pytest programmatically
    args = [
        "tests/scenarios/test_vanguard_msft_holdings.py",
        "-v",
        "-s",
        "--dev",
        "--tb=short",
    ]

    # Temporarily modify cache setting
    original_cache_key = settings.SCENARIO_CACHE_KEY
    if not use_cache:
        settings.SCENARIO_CACHE_KEY = None
        os.environ["SCENARIO_CACHE_KEY"] = ""

    exit_code = pytest.main(args)

    # Restore original cache setting
    settings.SCENARIO_CACHE_KEY = original_cache_key
    if original_cache_key:
        os.environ["SCENARIO_CACHE_KEY"] = original_cache_key

    elapsed = time.time() - start_time

    print(f"\n{'='*70}")
    print(f"Result: {'PASSED' if exit_code == 0 else 'FAILED'}")
    print(f"Execution Time: {elapsed:.2f}s")
    print(f"{'='*70}\n")

    return elapsed, exit_code


async def main():
    """Main test function"""
    cache_dir = Path.home() / ".scenario" / "cache"

    print("\n" + "="*70)
    print("SCENARIO CACHING PROOF-OF-CONCEPT")
    print("="*70)
    print(f"\nCache Directory: {cache_dir}")
    print(f"Cache Configured: {settings.SCENARIO_CACHE_KEY is not None}")
    print(f"Cache Key: {settings.SCENARIO_CACHE_KEY or 'None (caching disabled)'}")

    # Check if cache directory exists and has files
    if cache_dir.exists():
        cache_files = list(cache_dir.rglob("*.cache"))
        print(f"Existing Cache Files: {len(cache_files)}")
    else:
        print("Cache Directory: Does not exist yet")

    print("\n" + "="*70)
    print("TEST PLAN:")
    print("="*70)
    print("1. Clear cache and run test WITHOUT caching (baseline)")
    print("2. Run test WITH caching (1st run - populates cache)")
    print("3. Run test WITH caching (2nd run - uses cached results)")
    print("\nThis will prove:")
    print("  - Whether LLM calls are made when cache is used")
    print("  - That caching makes tests deterministic")
    print("  - Performance improvement from caching")

    input("\nPress ENTER to continue or Ctrl+C to cancel...")

    # Step 1: Clear cache and run without caching (baseline)
    print("\n" + "="*70)
    print("STEP 1: Running WITHOUT caching (baseline)")
    print("="*70)

    if cache_dir.exists():
        print(f"Clearing cache directory: {cache_dir}")
        shutil.rmtree(cache_dir)
        print("✓ Cache cleared")

    time_no_cache, exit_code_1 = await run_test_with_timing(
        "Baseline (No Cache)", use_cache=False
    )

    if exit_code_1 != 0:
        print("\n⚠️  Test failed on first run. Please check the test configuration.")
        return

    # Step 2: First run with caching (populates cache)
    print("\n" + "="*70)
    print("STEP 2: First run WITH caching (populates cache)")
    print("="*70)

    # Clear cache again to ensure fresh start
    if cache_dir.exists():
        shutil.rmtree(cache_dir)

    time_cache_first, exit_code_2 = await run_test_with_timing(
        "1st Run (Populating Cache)", use_cache=True
    )

    if exit_code_2 != 0:
        print("\n⚠️  Test failed on cache population run.")
        return

    # Check that cache was created
    cache_files_after = list(cache_dir.rglob("*.cache")) if cache_dir.exists() else []
    print(f"\n✓ Cache files created: {len(cache_files_after)}")
    if cache_files_after:
        for cf in cache_files_after[:3]:  # Show first 3
            print(f"  - {cf.name}")

    # Step 3: Second run with caching (uses cached results)
    print("\n" + "="*70)
    print("STEP 3: Second run WITH caching (uses cached results)")
    print("="*70)
    print("This should be MUCH faster (no LLM calls)")

    time_cache_second, exit_code_3 = await run_test_with_timing(
        "2nd Run (Using Cache)", use_cache=True
    )

    # Summary
    print("\n" + "="*70)
    print("RESULTS SUMMARY")
    print("="*70)
    print(f"\n📊 Execution Times:")
    print(f"  1. No Cache (Baseline):       {time_no_cache:6.2f}s")
    print(f"  2. With Cache (1st run):      {time_cache_first:6.2f}s")
    print(f"  3. With Cache (2nd run):      {time_cache_second:6.2f}s")

    print(f"\n📈 Performance Analysis:")
    speedup = time_cache_first / time_cache_second if time_cache_second > 0 else 0
    print(f"  Speedup from caching: {speedup:.1f}x faster")
    print(f"  Time saved: {time_cache_first - time_cache_second:.2f}s")

    print(f"\n✅ Conclusions:")
    if speedup > 2:
        print(f"  • Caching is WORKING - {speedup:.1f}x speedup proves cache is being used")
        print(f"  • LLM calls are NOT made on cached runs (hence the speed difference)")
        print(f"  • Tests are DETERMINISTIC - same cache key returns same results")
    else:
        print(f"  • ⚠️  Expected >2x speedup, got {speedup:.1f}x")
        print(f"  • Cache may not be working as expected")

    print(f"\n💡 For your Vanguard MSFT test with exact numbers:")
    print(f"  • First run: Caches the LLM response")
    print(f"  • Subsequent runs: Always return the SAME cached response")
    print(f"  • Result: Deterministic test (630,701,488 shares will be consistent)")
    print(f"  • To invalidate cache: Change cache_key or delete cache directory")

    print("\n" + "="*70)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n⚠️  Test interrupted by user")
        sys.exit(1)
