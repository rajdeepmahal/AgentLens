import logging
from filelock import FileLock
from config.settings import settings
from config.paths import TOKEN_FILE, TOKEN_LOCK_FILE
from config.constants import JWTSettings
from src.auth.jwt_token import JWTToken
from src.browser_automation.token_fetcher import Q4TokenFetcher

logger = logging.getLogger(__name__)

class AuthManager:
    """
    Centralized manager for Q4 Platform authentication.
    Handles token lifecycle, caching (Memory & Disk), and thread-safe refreshing.
    
    Uses JWTToken class for token parsing and expiry checking.
    """
    
    @staticmethod
    def is_token_expired(token: str, buffer_seconds: int = JWTSettings.EXPIRY_BUFFER_SECONDS) -> bool:
        """
        Check if a JWT token is expired or will expire within buffer_seconds.

        Uses JWTToken class for parsing and expiry checking.
        
        Args:
            token: Raw JWT token string
            buffer_seconds: Buffer time before expiry (default: 5 minutes)
        
        Returns:
            True if token is expired or invalid, False otherwise
        """
        if not token or not isinstance(token, str):
            return True
        
        try:
            jwt_token = JWTToken.parse(token)
            return jwt_token.is_expired(buffer_seconds)
        except (ValueError, Exception) as e:
            logger.warning(f"Failed to parse token for expiry check: {e}")
            return True

    @classmethod
    def get_token(cls, force_refresh: bool = False) -> str:
        """
        Get a valid access token. 
        If force_refresh is True or token is expired, fetches a new one using browser automation.
        
        This method is thread-safe and safe for use with multiple xdist workers using FileLock.
        """
        # Use centralized paths from config.paths
        with FileLock(str(TOKEN_LOCK_FILE)):
            # 1. Try to reuse existing token if not forcing refresh
            if not force_refresh:
                # Check memory first
                if settings.ACCESS_TOKEN and not cls.is_token_expired(settings.ACCESS_TOKEN):
                    logger.debug("Using cached token from memory")
                    return settings.ACCESS_TOKEN
                
                # Check file cache
                if TOKEN_FILE.exists():
                    token_str = TOKEN_FILE.read_text().strip()
                    if not cls.is_token_expired(token_str):
                        logger.debug("Using cached token from file")
                        settings.ACCESS_TOKEN = token_str
                        return token_str
            
            # 2. Fetch new token if needed or forced
            reason = "forced refresh" if force_refresh else "expired/missing"
            logger.info(f"Fetching fresh Q4 Platform access token (reason: {reason})...")
            
            # We use Q4TokenFetcher which handles the browser login
            fetcher = Q4TokenFetcher()
            token = fetcher.fetch_token(page=None)

            if not token:
                raise RuntimeError("Failed to fetch Q4 Platform access token via browser automation")

            # Update shared file and memory
            TOKEN_FILE.write_text(token)
            settings.ACCESS_TOKEN = token
            
            logger.info("Token fetched and cached successfully")
            return token

    @classmethod
    def refresh_token(cls) -> str:
        """Force a fresh token fetch. Useful after receiving a 401 Unauthorized."""
        return cls.get_token(force_refresh=True)
