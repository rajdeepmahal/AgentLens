"""
Token fetcher utility for Q4 Platform authentication
Automatically fetches and updates access tokens from Q4 Platform before running scenarios
"""
import os
import logging
from typing import Optional
# Note: Environment variables are already loaded by pytest_configure hook
# No need to import load_dotenv or Path for .env file loading
from config.constants import HTTPTimeout
from .login import q4_platform_login

logger = logging.getLogger(__name__)

# Try to import Playwright, fall back gracefully if not available
try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    logger.warning("Playwright not available. Browser-based token fetching will be disabled.")


class Q4TokenFetcher:
    """Fetches access tokens from Q4 Platform for different environments"""
    
    def __init__(self, env_file: Optional[str] = None):
        """
        Initialize token fetcher
        
        Args:
            env_file: Optional path to environment file (deprecated - uses TEST_ENV from pytest hooks)
        
        Note: Environment variables are already loaded by pytest_configure hook.
        This class no longer loads .env files directly.
        """
        # Environment variables are already set by pytest_configure hook
        # No need to load .env file - it's been deprecated in favor of environment/.env.{dev|stage|prod}
        if env_file is not None:
            logger.warning(f"env_file parameter is deprecated. Environment variables are loaded by pytest hooks.")
    
    def _get_base_url_default(self, env: str) -> str:
        """Get default base URL for the given environment."""
        defaults = {
            "prod": "https://connect.q4inc.com",
            "stage": "https://connect.stage.q4inc.com",
            "dev": "https://connect.dev.q4inc.com",
        }
        return defaults.get(env, defaults["dev"])
    
    def _get_credentials(self) -> tuple[str, str, str]:
        """
        Get credentials from environment variables (loaded by pytest_configure hook or webapp)
        
        Returns:
            Tuple of (base_url, email, password)
            
        Raises:
            ValueError: If required credentials are missing
        """
        # Use TEST_ENV as the source of truth (set by pytest_configure or webapp)
        env = os.getenv("TEST_ENV", "dev")
        env_prefix = env.upper()
        
        logger.info(f"Using environment: {env}")
        
        # Get base_url with fallback chain:
        # 1. Environment-specific vars (Q4_DEV_BASE_URL, Q4_STAGE_BASE_URL, etc.)
        # 2. Generic BASE_URL env var
        # 3. Hardcoded defaults based on environment
        base_url = (
            os.getenv(f"Q4_{env_prefix}_BASE_URL") or 
            os.getenv(f"Q4_{env_prefix}_URL") or 
            os.getenv("BASE_URL") or
            self._get_base_url_default(env)
        )
        password = os.getenv(f"Q4_{env_prefix}_PASSWORD") or os.getenv("PASSWORD")
        
        # Email: use USER_EMAIL as single source of truth
        email = os.getenv("USER_EMAIL")
        
        if not base_url or not email or not password:
            missing = []
            if not base_url:
                missing.append(f"Q4_{env_prefix}_BASE_URL or BASE_URL")
            if not email:
                missing.append("USER_EMAIL")
            if not password:
                missing.append(f"Q4_{env_prefix}_PASSWORD or PASSWORD")
            raise ValueError(
                f"Missing credentials for {env} environment: {', '.join(missing)}"
            )
        
        return base_url, email, password
    
    def fetch_token(self, page=None) -> Optional[str]:
        """
        Fetch access token by automating browser login and extracting from localStorage
        
        Args:
            page: Optional Playwright Page object (from pytest fixture). If None, creates own browser.
            
        Returns:
            Access token string or None if failed
        """
        if not PLAYWRIGHT_AVAILABLE:
            logger.error("Playwright not available. Install with: pip install playwright && playwright install")
            return None
        
        try:
            base_url, email, password = self._get_credentials()
        except ValueError as e:
            logger.error(str(e))
            return None
        
        # Use provided page fixture or create our own
        use_provided_page = page is not None
        playwright_context = None
        browser = None
        context = None
        
        try:
            if not use_provided_page:
                logger.info(f"Starting browser automation to fetch token from {base_url}...")
                playwright_context = sync_playwright().start()
                browser = playwright_context.chromium.launch(headless=True)
                context = browser.new_context()
                page = context.new_page()
            else:
                logger.info(f"Using provided Playwright page to fetch token from {base_url}...")
            
            # Perform login using shared login function
            q4_platform_login(page, email, password, base_url)
            logger.info("Login completed, waiting for localStorage...")
            
            # Wait for localStorage to be populated
            page.wait_for_timeout(int(HTTPTimeout.TOKEN_EXTRACTION_WAIT * 1000))
            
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
                logger.info(f"Successfully extracted access token from localStorage (key: {result.get('key')})")
                return token
            else:
                logger.error("Access token not found in localStorage")
                return None
                
        except Exception as e:
            logger.error(f"Error fetching token: {str(e)}", exc_info=True)
            return None
        finally:
            # Only close browser if we created it
            if not use_provided_page:
                if context:
                    context.close()
                if browser:
                    browser.close()
                if playwright_context:
                    playwright_context.stop()
