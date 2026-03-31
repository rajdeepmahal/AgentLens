"""
Token Manager Service

Handles authentication token fetching and caching.
"""
import asyncio
import hashlib
import logging
import time
from datetime import datetime, timedelta
from typing import Optional, Dict

from app.core.config import settings

logger = logging.getLogger(__name__)

# Maximum number of Playwright retry attempts on transient failure
_MAX_FETCH_RETRIES = 3
_RETRY_DELAY_SECONDS = 2


def _get_jwt_expiry(token: str, buffer_seconds: int = 300) -> Optional[datetime]:
    """
    Extract the expiry from a JWT and return it as a datetime, adjusted by buffer.

    Returns None if the token cannot be parsed or has no ``exp`` claim.
    The returned datetime is ``exp - buffer_seconds`` so callers can treat it
    as the latest safe-to-use deadline.
    """
    try:
        import base64
        import json as _json

        parts = token.split(".")
        if len(parts) < 2:
            return None

        payload_b64 = parts[1]
        payload_b64 += "=" * (-len(payload_b64) % 4)
        payload = _json.loads(base64.urlsafe_b64decode(payload_b64))

        exp = payload.get("exp")
        if exp is None:
            return None

        return datetime.utcfromtimestamp(exp - buffer_seconds)
    except Exception:
        return None


def _is_jwt_expired(token: str, buffer_seconds: int = 300) -> bool:
    """
    Check whether a JWT token is expired (or will expire within buffer_seconds).

    Uses the same logic as the CLI's JWTToken but avoids importing config.settings
    (which requires full CLI environment).  Falls back to ``False`` (assume valid)
    if the token cannot be parsed so that a cached token is still attempted rather
    than forcing an unnecessary browser automation round-trip.
    """
    try:
        import base64
        import json as _json

        parts = token.split(".")
        if len(parts) < 2:
            return True  # Not a valid JWT

        # Base64-decode the payload (part 1), adding padding as needed
        payload_b64 = parts[1]
        payload_b64 += "=" * (-len(payload_b64) % 4)
        payload = _json.loads(base64.urlsafe_b64decode(payload_b64))

        exp = payload.get("exp")
        if exp is None:
            return True  # No expiry claim → treat as expired (fail-safe)

        return (time.time() + buffer_seconds) >= exp
    except Exception:
        # If we can't parse the token at all, assume it's still valid and let
        # the API call decide (a 401 will trigger the refresh callback).
        return False


class TokenManager:
    """
    Manages authentication tokens with caching.

    Tokens are cached in memory for the configured duration to avoid
    repeated browser automation for quick re-runs.
    """

    def __init__(self):
        # In-memory cache: cache_key -> (token, expires_at)
        self._cache: Dict[str, tuple[str, datetime]] = {}
        self._lock = asyncio.Lock()

    def _make_cache_key(
        self,
        base_url: str,
        email: str,
        environment: str,
    ) -> str:
        """Generate a cache key from credentials."""
        key_data = f"{base_url}:{email}:{environment}"
        return hashlib.sha256(key_data.encode()).hexdigest()[:32]

    async def get_token(
        self,
        base_url: str,
        email: str,
        password: str,
        environment: str,
    ) -> Optional[str]:
        """
        Get an authentication token, using cache if available.

        The cache is checked first; a cached token is only returned when both
        the cache TTL has not elapsed *and* the JWT itself has not expired
        (with a 5-minute buffer).  This prevents serving stale tokens that
        the API would immediately reject with a 401.
        """
        cache_key = self._make_cache_key(base_url, email, environment)

        # Check cache
        async with self._lock:
            if cache_key in self._cache:
                token, expires_at = self._cache[cache_key]
                if datetime.utcnow() < expires_at and not _is_jwt_expired(token):
                    logger.info(f"Using cached token for {environment}")
                    return token
                else:
                    reason = "JWT expired" if _is_jwt_expired(token) else "cache TTL expired"
                    logger.info(f"Cached token for {environment} evicted ({reason})")
                    del self._cache[cache_key]

        # Fetch new token
        logger.info(f"Fetching new token for {environment}...")
        token = await self._fetch_token(base_url, email, password)

        if token:
            # Derive cache expiry from actual JWT exp claim (with 5-min buffer).
            # Falls back to static TOKEN_CACHE_DURATION_MINUTES if JWT can't be parsed.
            jwt_expiry = _get_jwt_expiry(token, buffer_seconds=300)
            if jwt_expiry and jwt_expiry > datetime.utcnow():
                expires_at = jwt_expiry
                logger.info(f"Token JWT expires at {jwt_expiry.isoformat()} (with 5-min buffer)")
            else:
                expires_at = datetime.utcnow() + timedelta(
                    minutes=settings.TOKEN_CACHE_DURATION_MINUTES
                )
                logger.info(f"Could not extract JWT expiry, using fallback TTL of {settings.TOKEN_CACHE_DURATION_MINUTES} min")
            async with self._lock:
                self._cache[cache_key] = (token, expires_at)
            logger.info(f"Token cached until {expires_at.isoformat()}")

        return token

    async def _fetch_token(
        self,
        base_url: str,
        email: str,
        password: str,
    ) -> Optional[str]:
        """
        Fetch a new token using browser automation with retry.

        Retries up to ``_MAX_FETCH_RETRIES`` times on transient failures
        (page timeouts, network blips, etc.) before giving up.
        """
        last_error: Optional[Exception] = None

        for attempt in range(1, _MAX_FETCH_RETRIES + 1):
            try:
                loop = asyncio.get_event_loop()
                token = await loop.run_in_executor(
                    None,
                    self._sync_fetch_token,
                    base_url,
                    email,
                    password,
                )

                if token:
                    if attempt > 1:
                        logger.info(f"Token fetch succeeded on attempt {attempt}")
                    return token

                # token is None — Playwright ran but didn't find a token
                logger.warning(f"Token fetch attempt {attempt}/{_MAX_FETCH_RETRIES} returned None")

            except Exception as e:
                last_error = e
                logger.warning(
                    f"Token fetch attempt {attempt}/{_MAX_FETCH_RETRIES} failed: {e}"
                )

            if attempt < _MAX_FETCH_RETRIES:
                logger.info(f"Retrying token fetch in {_RETRY_DELAY_SECONDS}s...")
                await asyncio.sleep(_RETRY_DELAY_SECONDS)

        logger.error(
            f"Token fetch failed after {_MAX_FETCH_RETRIES} attempts"
            + (f": {last_error}" if last_error else "")
        )
        return None

    def _sync_fetch_token(
        self,
        base_url: str,
        email: str,
        password: str,
    ) -> Optional[str]:
        """Synchronous token fetch for thread pool execution."""
        try:
            import sys
            if sys.platform == "win32":
                asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

            from playwright.sync_api import sync_playwright, expect

            logger.info(f"Starting browser automation to fetch token from {base_url}...")

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context()
                page = context.new_page()

                try:
                    # Navigate to Q4 Platform
                    logger.info(f"Navigating to {base_url}...")
                    page.goto(base_url, wait_until="networkidle", timeout=60000)

                    # Fill email and proceed
                    logger.info("Filling email...")
                    email_input = page.get_by_placeholder("Email address")
                    email_input.fill(email)
                    page.get_by_role("button", name="Next").click()

                    # Fill password and login
                    logger.info("Filling password and logging in...")
                    page.get_by_placeholder("Password").fill(password)
                    page.get_by_role("button", name="Log in").click()

                    # Wait for navigation/redirect after login
                    logger.info("Waiting for login redirect...")
                    page.wait_for_load_state("networkidle", timeout=60000)

                    # Wait for Peer news button to verify login success
                    logger.info("Waiting for Peer news button to verify login...")
                    peer_news_button = page.get_by_role('button', name='Peer news')
                    expect(peer_news_button).to_be_visible(timeout=60000)
                    logger.info("Login verified - Peer news button visible")

                    # Wait a bit more for localStorage to be fully populated
                    page.wait_for_timeout(2000)

                    # Extract token from localStorage
                    logger.info("Extracting access token from localStorage...")
                    result = page.evaluate("""
                        () => {
                            for (let i = 0; i < localStorage.length; i++) {
                                const key = localStorage.key(i);
                                if (key && key.startsWith('oidc.user:')) {
                                    try {
                                        const oidcData = JSON.parse(localStorage.getItem(key));
                                        if (oidcData && oidcData.access_token) {
                                            return {
                                                token: oidcData.access_token,
                                                key: key,
                                                found: true
                                            };
                                        }
                                    } catch (e) {
                                        console.log('Error parsing oidc data:', e);
                                    }
                                }
                            }
                            return { token: null, found: false };
                        }
                    """)

                    if result and result.get('found') and result.get('token'):
                        token = result['token']
                        logger.info(f"Successfully extracted access token")
                        return token
                    else:
                        logger.error("Access token not found in localStorage")
                        return None

                finally:
                    context.close()
                    browser.close()

        except Exception as e:
            logger.error(f"Sync token fetch failed: {e}", exc_info=True)
            return None

    async def force_refresh(
        self,
        base_url: str,
        email: str,
        password: str,
        environment: str,
    ) -> Optional[str]:
        """
        Force a fresh token fetch, bypassing cache.

        Used by the 401 retry callback to ensure the adapter gets a genuinely
        new token after the previous one was rejected.
        """
        cache_key = self._make_cache_key(base_url, email, environment)

        # Evict cached entry
        async with self._lock:
            self._cache.pop(cache_key, None)

        # Fetch fresh
        return await self.get_token(base_url, email, password, environment)

    async def invalidate(
        self,
        base_url: str,
        email: str,
        environment: str,
    ):
        """Invalidate a cached token."""
        cache_key = self._make_cache_key(base_url, email, environment)

        async with self._lock:
            if cache_key in self._cache:
                del self._cache[cache_key]
                logger.info(f"Token cache invalidated for {environment}")

    async def clear_all(self):
        """Clear all cached tokens."""
        async with self._lock:
            self._cache.clear()
            logger.info("All token caches cleared")


# Singleton instance
token_manager = TokenManager()
