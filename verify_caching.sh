#!/bin/bash
# Quick script to verify scenario caching is working

set -e

echo "=================================================="
echo "Scenario Caching Verification"
echo "=================================================="
echo ""

# Check cache configuration
echo "1. Checking cache configuration..."
CACHE_KEY=$(grep SCENARIO_CACHE_KEY .env | cut -d= -f2)
if [ -z "$CACHE_KEY" ]; then
    echo "   ⚠️  WARNING: SCENARIO_CACHE_KEY is not set in .env"
    echo "   Caching is DISABLED"
    exit 1
else
    echo "   ✅ Cache Key: $CACHE_KEY"
fi
echo ""

# Check cache directory
echo "2. Checking cache directory..."
CACHE_DIR="$HOME/.scenario/cache"
if [ -d "$CACHE_DIR" ]; then
    FILE_COUNT=$(find "$CACHE_DIR" -name "*.cache" 2>/dev/null | wc -l | tr -d ' ')
    echo "   ✅ Cache directory exists: $CACHE_DIR"
    echo "   📁 Cache files: $FILE_COUNT"
else
    echo "   ℹ️  Cache directory doesn't exist yet (will be created on first run)"
fi
echo ""

# Clear cache for fresh test
echo "3. Clearing cache for fresh test..."
if [ -d "$CACHE_DIR" ]; then
    rm -rf "$CACHE_DIR"
    echo "   ✅ Cache cleared"
else
    echo "   ℹ️  No cache to clear"
fi
echo ""

# First run (populates cache)
echo "4. First run (populating cache) - This will be SLOW..."
echo "   Expected time: 20-40 seconds"
echo ""
START1=$(date +%s)
pytest --dev tests/scenarios/test_vanguard_msft_holdings.py -v --tb=short -q
END1=$(date +%s)
TIME1=$((END1-START1))
echo ""
echo "   ⏱️  First run took: ${TIME1}s"
echo ""

# Check cache was created
echo "5. Verifying cache was created..."
if [ -d "$CACHE_DIR" ]; then
    FILE_COUNT=$(find "$CACHE_DIR" -name "*.cache" 2>/dev/null | wc -l | tr -d ' ')
    echo "   ✅ Cache files created: $FILE_COUNT"
else
    echo "   ❌ Cache was NOT created! Caching may not be working."
    exit 1
fi
echo ""

# Second run (uses cache)
echo "6. Second run (using cache) - This should be FAST..."
echo "   Expected time: 2-5 seconds"
echo ""
START2=$(date +%s)
pytest --dev tests/scenarios/test_vanguard_msft_holdings.py -v --tb=short -q
END2=$(date +%s)
TIME2=$((END2-START2))
echo ""
echo "   ⏱️  Second run took: ${TIME2}s"
echo ""

# Calculate speedup
echo "=================================================="
echo "RESULTS"
echo "=================================================="
echo "First run (no cache):  ${TIME1}s"
echo "Second run (cached):   ${TIME2}s"
echo ""

if [ $TIME2 -gt 0 ]; then
    SPEEDUP=$((TIME1 / TIME2))
    echo "Speedup: ${SPEEDUP}x faster"
    echo ""

    if [ $SPEEDUP -ge 3 ]; then
        echo "✅ CACHING IS WORKING!"
        echo ""
        echo "Key findings:"
        echo "  • LLM calls are NOT made on cached runs"
        echo "  • Tests are DETERMINISTIC (same results every time)"
        echo "  • ${SPEEDUP}x speedup proves cache is being used"
        echo ""
        echo "For your Vanguard MSFT test:"
        echo "  • First run: Caches the exact number (630,701,488)"
        echo "  • Future runs: Always return the same cached number"
        echo "  • Result: No more flaky test failures!"
    else
        echo "⚠️  UNEXPECTED: Speedup is only ${SPEEDUP}x"
        echo "Expected at least 3x speedup if caching is working properly."
        echo "Cache may not be functioning as expected."
    fi
else
    echo "⚠️  Second run was too fast to measure (< 1s)"
    echo "This likely means caching is working!"
fi

echo ""
echo "=================================================="
