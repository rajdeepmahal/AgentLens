"""
Tests for TokenManager JWT caching and fetch retry logic.

Covers:
  1. _is_jwt_expired — valid, expired, within buffer, no exp, invalid format
  2. TokenManager cache — deterministic key, cache hit, TTL expiry, JWT expiry,
     invalidate, clear_all
  3. TokenManager fetch — force_refresh, retries on failure, returns None after max retries
"""
import asyncio
import base64
import json
import os
import sys
import time
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch, MagicMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.token_manager import TokenManager, _is_jwt_expired, _get_jwt_expiry


def _build_jwt(payload: dict) -> str:
    """Build a fake JWT with the given payload (header and signature are placeholders)."""
    header = base64.urlsafe_b64encode(json.dumps({"alg": "RS256"}).encode()).rstrip(b"=").decode()
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    sig = "fakesig"
    return f"{header}.{body}.{sig}"


# ═══════════════════════════════════════════════════════════════
# 1. _is_jwt_expired
# ═══════════════════════════════════════════════════════════════


class TestIsJwtExpired:
    """Given a JWT string, _is_jwt_expired should detect expiry correctly."""

    def test_valid_not_expired(self):
        """When exp is far in the future, then returns False."""
        token = _build_jwt({"exp": time.time() + 3600})
        assert _is_jwt_expired(token) is False

    def test_expired_token(self):
        """When exp is in the past, then returns True."""
        token = _build_jwt({"exp": time.time() - 100})
        assert _is_jwt_expired(token) is True

    def test_within_buffer_returns_true(self):
        """When exp is within buffer_seconds, then returns True."""
        token = _build_jwt({"exp": time.time() + 100})
        assert _is_jwt_expired(token, buffer_seconds=300) is True

    def test_no_exp_claim_returns_true(self):
        """When no exp claim exists, then returns True."""
        token = _build_jwt({"sub": "user"})
        assert _is_jwt_expired(token) is True

    def test_invalid_payload_returns_false(self):
        """When token has parts but payload is unparseable, then returns False (fail-safe)."""
        assert _is_jwt_expired("header.!!!invalid-base64!!!.sig") is False

    def test_single_part_returns_true(self):
        """When token has fewer than 2 parts, then returns True."""
        assert _is_jwt_expired("onlyonepart") is True


# ═══════════════════════════════════════════════════════════════
# 1b. _get_jwt_expiry
# ═══════════════════════════════════════════════════════════════


class TestGetJwtExpiry:
    """Given a JWT string, _get_jwt_expiry should extract the expiry correctly."""

    def test_valid_token_returns_datetime(self):
        """When token has exp claim, then returns datetime adjusted by buffer."""
        exp_ts = time.time() + 3600
        token = _build_jwt({"exp": exp_ts})
        result = _get_jwt_expiry(token, buffer_seconds=300)
        assert result is not None
        # Should be exp - buffer (5 min)
        from datetime import datetime
        expected = datetime.utcfromtimestamp(exp_ts - 300)
        assert abs((result - expected).total_seconds()) < 1

    def test_no_exp_returns_none(self):
        """When token has no exp claim, then returns None."""
        token = _build_jwt({"sub": "user"})
        assert _get_jwt_expiry(token) is None

    def test_invalid_token_returns_none(self):
        """When token is unparseable, then returns None."""
        assert _get_jwt_expiry("not.a.valid.jwt") is None

    def test_single_part_returns_none(self):
        """When token has fewer than 2 parts, then returns None."""
        assert _get_jwt_expiry("onlyonepart") is None

    def test_expired_token_returns_past_datetime(self):
        """When token exp is in the past, then returns a datetime in the past."""
        exp_ts = time.time() - 100
        token = _build_jwt({"exp": exp_ts})
        result = _get_jwt_expiry(token, buffer_seconds=300)
        assert result is not None
        from datetime import datetime
        assert result < datetime.utcnow()


# ═══════════════════════════════════════════════════════════════
# 2. TOKEN MANAGER — CACHE
# ═══════════════════════════════════════════════════════════════


class TestTokenManagerCache:
    """Given a TokenManager, caching should work correctly."""

    @pytest.fixture
    def tm(self) -> TokenManager:
        return TokenManager()

    def test_deterministic_cache_key(self, tm):
        """When same inputs are provided, then same cache key is returned."""
        k1 = tm._make_cache_key("https://a.com", "user@test.com", "dev")
        k2 = tm._make_cache_key("https://a.com", "user@test.com", "dev")
        assert k1 == k2
        assert len(k1) == 32

    def test_different_inputs_different_keys(self, tm):
        """When different inputs are provided, then different keys are returned."""
        k1 = tm._make_cache_key("https://a.com", "user@test.com", "dev")
        k2 = tm._make_cache_key("https://b.com", "user@test.com", "dev")
        assert k1 != k2

    @pytest.mark.asyncio
    async def test_get_token_caches_result(self, tm):
        """When token is fetched, then second call uses cache."""
        valid_token = _build_jwt({"exp": time.time() + 3600})

        with patch.object(tm, "_fetch_token", new_callable=AsyncMock) as mock_fetch, \
             patch("app.services.token_manager.settings") as mock_settings:
            mock_settings.TOKEN_CACHE_DURATION_MINUTES = 60
            mock_fetch.return_value = valid_token

            # First call fetches
            t1 = await tm.get_token("https://a.com", "u@t.com", "pass", "dev")
            # Second call uses cache
            t2 = await tm.get_token("https://a.com", "u@t.com", "pass", "dev")

        assert t1 == valid_token
        assert t2 == valid_token
        mock_fetch.assert_awaited_once()  # Only called once

    @pytest.mark.asyncio
    async def test_cache_uses_jwt_expiry(self, tm):
        """When token has valid exp claim, then cache expiry is derived from JWT exp."""
        exp_ts = time.time() + 7200  # 2 hours from now
        valid_token = _build_jwt({"exp": exp_ts})

        with patch.object(tm, "_fetch_token", new_callable=AsyncMock) as mock_fetch, \
             patch("app.services.token_manager.settings") as mock_settings:
            mock_settings.TOKEN_CACHE_DURATION_MINUTES = 60  # fallback = 1 hour
            mock_fetch.return_value = valid_token

            await tm.get_token("https://a.com", "u@t.com", "pass", "dev")

        cache_key = tm._make_cache_key("https://a.com", "u@t.com", "dev")
        _, expires_at = tm._cache[cache_key]
        # Cache expiry should be ~exp - 5min buffer = ~115 min from now
        # NOT the fallback 60 min
        expected = datetime.utcfromtimestamp(exp_ts - 300)
        assert abs((expires_at - expected).total_seconds()) < 2

    @pytest.mark.asyncio
    async def test_cache_falls_back_to_ttl_for_unparseable_jwt(self, tm):
        """When JWT exp cannot be extracted, then cache uses static TTL fallback."""
        # A token that's not a real JWT but passes through fetch
        fake_token = "not-a-jwt"

        with patch.object(tm, "_fetch_token", new_callable=AsyncMock) as mock_fetch, \
             patch("app.services.token_manager.settings") as mock_settings:
            mock_settings.TOKEN_CACHE_DURATION_MINUTES = 60
            mock_fetch.return_value = fake_token

            await tm.get_token("https://a.com", "u@t.com", "pass", "dev")

        cache_key = tm._make_cache_key("https://a.com", "u@t.com", "dev")
        _, expires_at = tm._cache[cache_key]
        # Should use fallback: ~60 min from now
        diff_minutes = (expires_at - datetime.utcnow()).total_seconds() / 60
        assert 59 < diff_minutes < 61

    @pytest.mark.asyncio
    async def test_cache_ttl_expired_triggers_refetch(self, tm):
        """When cache TTL has expired, then a new token is fetched."""
        valid_token = _build_jwt({"exp": time.time() + 3600})

        with patch.object(tm, "_fetch_token", new_callable=AsyncMock) as mock_fetch, \
             patch("app.services.token_manager.settings") as mock_settings:
            mock_settings.TOKEN_CACHE_DURATION_MINUTES = 60
            mock_fetch.return_value = valid_token

            # First fetch
            await tm.get_token("https://a.com", "u@t.com", "pass", "dev")

            # Expire the cache entry manually
            cache_key = tm._make_cache_key("https://a.com", "u@t.com", "dev")
            token, _ = tm._cache[cache_key]
            tm._cache[cache_key] = (token, datetime.utcnow() - timedelta(minutes=1))

            # Second call should refetch
            await tm.get_token("https://a.com", "u@t.com", "pass", "dev")

        assert mock_fetch.await_count == 2

    @pytest.mark.asyncio
    async def test_jwt_expired_triggers_refetch(self, tm):
        """When cached JWT is expired, then a new token is fetched."""
        expired_token = _build_jwt({"exp": time.time() - 100})
        fresh_token = _build_jwt({"exp": time.time() + 3600})

        with patch.object(tm, "_fetch_token", new_callable=AsyncMock) as mock_fetch, \
             patch("app.services.token_manager.settings") as mock_settings:
            mock_settings.TOKEN_CACHE_DURATION_MINUTES = 60
            mock_fetch.side_effect = [expired_token, fresh_token]

            # First fetch returns expired token — gets cached
            t1 = await tm.get_token("https://a.com", "u@t.com", "pass", "dev")
            # Second call sees JWT is expired, refetches
            t2 = await tm.get_token("https://a.com", "u@t.com", "pass", "dev")

        assert t1 == expired_token
        assert t2 == fresh_token
        assert mock_fetch.await_count == 2

    @pytest.mark.asyncio
    async def test_invalidate_removes_cache_entry(self, tm):
        """When invalidate is called, then next get_token refetches."""
        valid_token = _build_jwt({"exp": time.time() + 3600})

        with patch.object(tm, "_fetch_token", new_callable=AsyncMock) as mock_fetch, \
             patch("app.services.token_manager.settings") as mock_settings:
            mock_settings.TOKEN_CACHE_DURATION_MINUTES = 60
            mock_fetch.return_value = valid_token

            await tm.get_token("https://a.com", "u@t.com", "pass", "dev")
            await tm.invalidate("https://a.com", "u@t.com", "dev")
            await tm.get_token("https://a.com", "u@t.com", "pass", "dev")

        assert mock_fetch.await_count == 2

    @pytest.mark.asyncio
    async def test_clear_all_empties_cache(self, tm):
        """When clear_all is called, then cache is empty."""
        valid_token = _build_jwt({"exp": time.time() + 3600})

        with patch.object(tm, "_fetch_token", new_callable=AsyncMock) as mock_fetch, \
             patch("app.services.token_manager.settings") as mock_settings:
            mock_settings.TOKEN_CACHE_DURATION_MINUTES = 60
            mock_fetch.return_value = valid_token

            await tm.get_token("https://a.com", "u@t.com", "pass", "dev")
            await tm.clear_all()

        assert len(tm._cache) == 0


# ═══════════════════════════════════════════════════════════════
# 3. TOKEN MANAGER — FETCH
# ═══════════════════════════════════════════════════════════════


class TestTokenManagerFetch:
    """Given a TokenManager, fetch retry and force_refresh should work."""

    @pytest.fixture
    def tm(self) -> TokenManager:
        return TokenManager()

    @pytest.mark.asyncio
    async def test_force_refresh_bypasses_cache(self, tm):
        """When force_refresh is called, then cache is evicted and token refetched."""
        old_token = _build_jwt({"exp": time.time() + 3600})
        new_token = _build_jwt({"exp": time.time() + 7200})

        with patch.object(tm, "_fetch_token", new_callable=AsyncMock) as mock_fetch, \
             patch("app.services.token_manager.settings") as mock_settings:
            mock_settings.TOKEN_CACHE_DURATION_MINUTES = 60
            mock_fetch.side_effect = [old_token, new_token]

            await tm.get_token("https://a.com", "u@t.com", "pass", "dev")
            result = await tm.force_refresh("https://a.com", "u@t.com", "pass", "dev")

        assert result == new_token
        assert mock_fetch.await_count == 2

    @pytest.mark.asyncio
    async def test_retries_on_failure(self, tm):
        """When _sync_fetch_token fails then succeeds, then token is returned."""
        valid_token = _build_jwt({"exp": time.time() + 3600})

        with patch.object(tm, "_sync_fetch_token") as mock_sync, \
             patch("asyncio.sleep", new_callable=AsyncMock), \
             patch("app.services.token_manager.settings") as mock_settings:
            mock_settings.TOKEN_CACHE_DURATION_MINUTES = 60
            mock_sync.side_effect = [Exception("timeout"), Exception("timeout"), valid_token]

            result = await tm._fetch_token("https://a.com", "u@t.com", "pass")

        assert result == valid_token
        assert mock_sync.call_count == 3

    @pytest.mark.asyncio
    async def test_returns_none_after_max_retries(self, tm):
        """When all retry attempts fail, then None is returned."""
        with patch.object(tm, "_sync_fetch_token") as mock_sync, \
             patch("asyncio.sleep", new_callable=AsyncMock):
            mock_sync.side_effect = Exception("always fails")

            result = await tm._fetch_token("https://a.com", "u@t.com", "pass")

        assert result is None
        assert mock_sync.call_count == 3  # _MAX_FETCH_RETRIES
