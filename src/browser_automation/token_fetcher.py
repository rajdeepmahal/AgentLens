"""
Token fetcher utility for Q4 Platform authentication
Automatically fetches and updates access tokens from Q4 Platform before running scenarios
"""
import os
import re
import logging
from typing import Optional
from pathlib import Path
from dotenv import load_dotenv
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
            env_file: Path to .env file (defaults to .env in project root)
        """
        if env_file is None:
            # Find .env file in project root
            project_root = Path(__file__).parent.parent.parent
            env_file = project_root / ".env"
        
        self.env_file = Path(env_file)
        if not self.env_file.exists():
            raise FileNotFoundError(f".env file not found at {self.env_file}")
        
        load_dotenv(self.env_file)
    
    def _get_credentials(self) -> tuple[str, str, str]:
        """
        Get credentials from .env file
        
        Returns:
            Tuple of (base_url, email, password)
            
        Raises:
            ValueError: If required credentials are missing
        """
        # Detect environment from Q_AGENT_URL (or Q_CHATBOT_URL for backward compatibility)
        q_agent_url = os.getenv("Q_AGENT_URL", os.getenv("Q_CHATBOT_URL", ""))
        
        if "localhost" in q_agent_url or "127.0.0.1" in q_agent_url:
            env = "localhost"
        elif "dev" in q_agent_url:
            env = "dev"
        elif "stage" in q_agent_url or "staging" in q_agent_url:
            env = "stage"
        else:
            env = "production"
        
        logger.info(f"Detected environment: {env}")
        
        # Get environment-specific credentials
        env_prefix = env.upper()
        base_url = os.getenv(f"Q4_{env_prefix}_BASE_URL") or os.getenv(f"Q4_{env_prefix}_URL")
        password = os.getenv(f"Q4_{env_prefix}_PASSWORD")
        
        # Fallback for localhost/dev
        if env in ("localhost", "dev"):
            base_url = base_url or os.getenv("Q4_BASE_URL", "https://connect.dev.q4inc.com")
            password = password or os.getenv("Q4_PASSWORD")
        
        # Email: use Q_AGENT_USER_EMAIL as single source of truth (or Q_CHATBOT_USER_EMAIL for backward compatibility)
        email = os.getenv("Q_AGENT_USER_EMAIL", os.getenv("Q_CHATBOT_USER_EMAIL"))
        
        if not base_url or not email or not password:
            raise ValueError(
                f"Missing credentials for {env} environment. "
                f"Required: Q4_{env_prefix}_BASE_URL, Q_AGENT_USER_EMAIL (or Q_CHATBOT_USER_EMAIL), Q4_{env_prefix}_PASSWORD"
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
    
    
    def update_env_file(self, token: str) -> bool:
        """
        Update the Q_AGENT_AUTH_TOKEN in .env file (and Q_CHATBOT_AUTH_TOKEN for backward compatibility)
        
        Args:
            token: Access token to write
            
        Returns:
            True if successful, False otherwise
        """
        try:
            env_content = self.env_file.read_text()
            
            # Update or add Q_AGENT_AUTH_TOKEN (preferred)
            pattern_agent = r'^Q_AGENT_AUTH_TOKEN=.*$'
            replacement_agent = f'Q_AGENT_AUTH_TOKEN={token}'
            
            # Also update Q_CHATBOT_AUTH_TOKEN for backward compatibility
            pattern_chatbot = r'^Q_CHATBOT_AUTH_TOKEN=.*$'
            replacement_chatbot = f'Q_CHATBOT_AUTH_TOKEN={token}'
            
            updated = False
            if re.search(pattern_agent, env_content, re.MULTILINE):
                env_content = re.sub(pattern_agent, replacement_agent, env_content, flags=re.MULTILINE)
                updated = True
            if re.search(pattern_chatbot, env_content, re.MULTILINE):
                env_content = re.sub(pattern_chatbot, replacement_chatbot, env_content, flags=re.MULTILINE)
                updated = True
            
            if not updated:
                # Add both if neither exists
                updated_content = env_content.rstrip() + f'\nQ_AGENT_AUTH_TOKEN={token}\nQ_CHATBOT_AUTH_TOKEN={token}\n'
            else:
                updated_content = env_content
            
            self.env_file.write_text(updated_content)
            logger.info(f"Updated {self.env_file} with new access token")
            
            # Reload environment variables
            load_dotenv(self.env_file, override=True)
            return True
            
        except Exception as e:
            logger.error(f"Error updating .env file: {str(e)}", exc_info=True)
            return False
    
    def fetch_and_update_token(self, page=None) -> Optional[str]:
        """
        Fetch token and update .env file
        
        Args:
            page: Optional Playwright Page object (from pytest fixture)
        
        Returns:
            Access token string or None if failed
        """
        token = self.fetch_token(page=page)
        
        if token:
            if self.update_env_file(token):
                logger.info("Token successfully fetched and .env file updated")
            else:
                logger.error("Failed to update .env file, but token was fetched successfully")
            return token
        else:
            logger.error("Failed to fetch token. Tests will fail.")
            return None