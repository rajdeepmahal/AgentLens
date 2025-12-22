import os
import logging
import time
import base64
import json
from pathlib import Path
from filelock import FileLock
from config.settings import settings
from src.browser_automation.token_fetcher import Q4TokenFetcher

logger = logging.getLogger(__name__)

class AuthManager:
    """
    Centralized manager for Q4 Platform authentication.
    Handles token lifecycle, caching (Memory & Disk), and thread-safe refreshing.
    """
    
    @staticmethod
    def is_token_expired(token: str, buffer_seconds: int = 300) -> bool:
        """Check if a JWT token is expired or will expire within buffer_seconds."""
        if not token or not isinstance(token, str) or "." not in token:
            return True
            
        try:
            parts = token.split(".")
            if len(parts) < 2:
                return True
                
            payload_b64 = parts[1]
            missing_padding = len(payload_b64) % 4
            if missing_padding:
                payload_b64 += "=" * (4 - missing_padding)
                
            payload_json = base64.b64decode(payload_b64).decode("utf-8")
            payload = json.loads(payload_json)
            
            exp = payload.get("exp")
            if not exp:
                # Fail-safe: Treat tokens without expiry as expired to force refresh
                logger.warning("JWT missing 'exp' field - treating as expired for safety")
                return True
                
            return (time.time() + buffer_seconds) >= exp
            
        except Exception as e:
            logger.warning(f"Failed to decode token for expiry check: {e}")
            return True

    @classmethod
    def get_token(cls, force_refresh: bool = False) -> str:
        """
        Get a valid access token. 
        If force_refresh is True or token is expired, fetches a new one using browser automation.
        
        This method is thread-safe and safe for use with multiple xdist workers using FileLock.
        """
        # Use a stable location in the project root for local consistency across workers
        root_dir = Path(__file__).parent.parent.parent
        token_file = root_dir / ".q4_token"
        lock_file = root_dir / ".q4_token.lock"

        with FileLock(str(lock_file)):
            # 1. Try to reuse existing token if not forcing refresh
            if not force_refresh:
                # Check memory first
                if settings.ACCESS_TOKEN and not cls.is_token_expired(settings.ACCESS_TOKEN):
                    return settings.ACCESS_TOKEN
                
                # Check file cache
                if token_file.exists():
                    token = token_file.read_text().strip()
                    if not cls.is_token_expired(token):
                        settings.ACCESS_TOKEN = token
                        return token
            
            # 2. Fetch new token if needed or forced
            logger.info(f"Fetching fresh Q4 Platform access token (Reason: {'Forced' if force_refresh else 'Expired/Missing'})...")
            
            # We use Q4TokenFetcher which handles the browser login
            fetcher = Q4TokenFetcher()
            token = fetcher.fetch_token(page=None)

            if not token:
                raise RuntimeError("Failed to fetch Q4 Platform access token via browser automation")

            # Update shared file and memory
            token_file.write_text(token)
            settings.ACCESS_TOKEN = token
            
            return token

    @classmethod
    def refresh_token(cls) -> str:
        """Force a fresh token fetch. Useful after receiving a 401 Unauthorized."""
        return cls.get_token(force_refresh=True)
