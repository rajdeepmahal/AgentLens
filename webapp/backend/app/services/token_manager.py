"""
Token Manager Service

Handles authentication token fetching and caching.
"""
import asyncio
import hashlib
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict

from app.core.config import settings

logger = logging.getLogger(__name__)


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
        
        Args:
            base_url: Q4 Platform base URL
            email: User email
            password: User password
            environment: Environment name (dev, stage, prod)
            
        Returns:
            Access token string or None if failed
        """
        cache_key = self._make_cache_key(base_url, email, environment)
        
        # Check cache
        async with self._lock:
            if cache_key in self._cache:
                token, expires_at = self._cache[cache_key]
                if datetime.utcnow() < expires_at:
                    logger.info(f"Using cached token for {environment}")
                    return token
                else:
                    # Token expired, remove from cache
                    del self._cache[cache_key]
        
        # Fetch new token
        logger.info(f"Fetching new token for {environment}...")
        token = await self._fetch_token(base_url, email, password)
        
        if token:
            # Cache the token
            expires_at = datetime.utcnow() + timedelta(
                minutes=settings.TOKEN_CACHE_DURATION_MINUTES
            )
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
        Fetch a new token using browser automation.
        
        This runs the Playwright browser automation in a thread pool
        to avoid blocking the async event loop.
        """
        try:
            # Run in thread pool since Playwright sync API blocks
            loop = asyncio.get_event_loop()
            token = await loop.run_in_executor(
                None,
                self._sync_fetch_token,
                base_url,
                email,
                password,
            )
            
            return token
            
        except Exception as e:
            logger.error(f"Token fetch failed: {e}", exc_info=True)
            return None
    
    def _sync_fetch_token(
        self,
        base_url: str,
        email: str,
        password: str,
    ) -> Optional[str]:
        """Synchronous token fetch for thread pool execution."""
        try:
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
