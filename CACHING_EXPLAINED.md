# Scenario Caching - How It Makes Tests Deterministic

## Overview

The Scenario framework supports caching to make tests **deterministic** and **fast**. This is especially important for tests with exact numeric assertions like the Vanguard MSFT holdings test.

## How Caching Works

### 1. **Does Caching Prevent LLM Calls?**

**YES** - After the first run:
- **First Run**: Real LLM API calls are made → Results are cached
- **Subsequent Runs**: Cached results are returned → **NO LLM calls**

### 2. **What Gets Cached?**

The framework caches:
- LLM responses (from Claude/GPT/etc.)
- Agent outputs
- Tool call results
- All non-deterministic operations

### 3. **Cache Configuration**

In your `.env` file:
```bash
# Enable caching
SCENARIO_CACHE_KEY=my-cache-v1

# Disable caching
SCENARIO_CACHE_KEY=
```

**Cache Location**: `~/.scenario/cache/`

### 4. **Cache Keys**

The `cache_key` acts as a namespace:
- Same cache key = reuse cached results
- Different cache key = separate cache
- Change cache key when you want fresh results

Example cache keys:
```python
# Per environment
cache_key="dev-v1"
cache_key="stage-v1"
cache_key="prod-v1"

# Per test suite
cache_key="financial-tests-v1"
cache_key="crm-tests-v1"

# Versioned (invalidate when test logic changes)
cache_key="vanguard-msft-v1"
cache_key="vanguard-msft-v2"  # Different cache
```

## Making Tests Deterministic

### The Problem: LLM Non-Determinism

LLMs are non-deterministic. Even with the same prompt:
- Run 1: Returns "630,701,488 shares"
- Run 2: Returns "630.7 million shares"
- Run 3: Returns "approximately 631 million shares"

This breaks tests with exact assertions:
```python
# This will fail randomly without caching
criteria=[
    "QAgent must provide number of shares as 630,701,488 (exactly this value)"
]
```

### The Solution: Caching

With caching enabled:
1. **First Run**: LLM returns "630,701,488 shares" → Cached
2. **All Future Runs**: Same cached response → **Always "630,701,488 shares"**

Result: **Deterministic test** ✅

## Proving Cache Behavior

### Method 1: Execution Time

```bash
# Run 1 (populates cache): ~30 seconds
pytest --dev tests/scenarios/test_vanguard_msft_holdings.py -v

# Run 2 (uses cache): ~2 seconds
pytest --dev tests/scenarios/test_vanguard_msft_holdings.py -v
```

**15x speedup = Cache is working**

### Method 2: Use the Proof Script

```bash
cd /Users/rajdeepmahal/Desktop/qa-tools/q-agent-scenario-test
python test_cache_proof.py
```

This script will:
1. Run test without caching (baseline)
2. Run test with caching (1st time - populates cache)
3. Run test with caching (2nd time - uses cache)
4. Compare execution times
5. Prove whether LLM calls are made

### Method 3: Inspect Cache Directory

```bash
# View cache files
ls -la ~/.scenario/cache/

# Clear cache to force fresh LLM calls
rm -rf ~/.scenario/cache/

# Run test again - will make real LLM calls
pytest --dev tests/scenarios/test_vanguard_msft_holdings.py -v
```

## Vanguard MSFT Holdings Test

Your test requires exact numbers:
```python
criteria=[
    "QAgent must provide number of shares as 630,701,488 (exactly this value)"
]
```

### With Caching:
✅ **First run**: LLM returns result → Cached
✅ **All future runs**: Same cached result → **Always deterministic**
✅ **Fast**: ~2s instead of ~30s
✅ **Reliable**: Won't fail due to LLM variability

### Without Caching:
❌ **Every run**: Makes fresh LLM call
❌ **Non-deterministic**: Different responses each time
❌ **Slow**: ~30s per run
❌ **Flaky**: May fail randomly if LLM formats number differently

## Best Practices

### 1. Use Caching for Deterministic Tests

```python
# test_vanguard_msft_holdings.py
scenario.configure(
    cache_key=settings.SCENARIO_CACHE_KEY,  # ✅ Uses cache
)
```

### 2. Version Your Cache Keys

When test logic changes, increment cache key:
```bash
# .env
SCENARIO_CACHE_KEY=my-tests-v1  # Old version
SCENARIO_CACHE_KEY=my-tests-v2  # New version - fresh cache
```

### 3. Clear Cache When Needed

```bash
# When API behavior changes
rm -rf ~/.scenario/cache/

# When test expectations change
# (or just increment cache key)
```

### 4. CI/CD Considerations

For CI/CD pipelines:
- **Option 1**: Disable caching (fresh runs every time)
  ```bash
  export SCENARIO_CACHE_KEY=""
  ```

- **Option 2**: Cache between runs (faster, but less fresh)
  ```bash
  # Persist ~/.scenario/cache/ across runs
  export SCENARIO_CACHE_KEY="ci-v1"
  ```

## Verification Checklist

Run this to verify caching is working:

```bash
# 1. Check cache is enabled
grep SCENARIO_CACHE_KEY .env

# 2. Clear cache
rm -rf ~/.scenario/cache/

# 3. First run (slow, populates cache)
time pytest --dev tests/scenarios/test_vanguard_msft_holdings.py -v
# Expected: ~20-30 seconds

# 4. Second run (fast, uses cache)
time pytest --dev tests/scenarios/test_vanguard_msft_holdings.py -v
# Expected: ~2-5 seconds

# 5. Verify cache exists
ls -la ~/.scenario/cache/
```

If step 4 is 10x+ faster than step 3, **caching is working** ✅

## Summary

**Question**: Does caching prevent LLM calls?
**Answer**: **YES** - Cached runs use stored results, no LLM API calls

**Question**: Does caching make tests deterministic?
**Answer**: **YES** - Same input always returns same cached output

**Question**: How do I prove it?
**Answer**: Run test twice, observe 10x+ speedup on second run

**For your Vanguard MSFT test**:
- Caching makes the exact number (630,701,488) deterministic
- First run caches the LLM response
- All future runs return the same cached response
- No more flaky test failures due to LLM formatting variations
