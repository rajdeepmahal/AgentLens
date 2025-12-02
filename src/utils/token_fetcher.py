"""
Token fetcher utility for Q4 Platform authentication
Automatically fetches and updates access tokens from Q4 Platform before running scenarios
"""
import os
import re
import json
import httpx
import logging
from typing import Optional, Dict, Any
from pathlib import Path
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Try to import Playwright, fall back gracefully if not available
try:
    from playwright.async_api import async_playwright, Browser, Page, expect  # type: ignore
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
        self.client = httpx.AsyncClient(timeout=30.0, follow_redirects=True)
    
    def _get_environment_config(self, environment: str) -> Optional[Dict[str, str]]:
        """
        Get environment configuration from .env file
        
        Args:
            environment: Environment name ('localhost', 'dev', 'stage', 'production')
            
        Returns:
            Dictionary with base_url, email, and password, or None if not configured
        """
        # Environment variable prefixes
        env_prefix = environment.upper()
        
        base_url = os.getenv(f"Q4_{env_prefix}_BASE_URL") or os.getenv(f"Q4_{env_prefix}_URL")
        email = os.getenv(f"Q4_{env_prefix}_EMAIL")
        password = os.getenv(f"Q4_{env_prefix}_PASSWORD")
        
        # For localhost and dev, also check without prefix (backward compatibility)
        if environment in ("localhost", "dev"):
            base_url = base_url or os.getenv("Q4_BASE_URL", "https://connect.dev.q4inc.com")
            password = password or os.getenv("Q4_PASSWORD")
        
        # Use Q_CHATBOT_USER_EMAIL as single source of truth for email (consistency with QAgent adapter)
        # If environment-specific email is not set, fall back to Q_CHATBOT_USER_EMAIL
        if not email:
            email = os.getenv("Q_CHATBOT_USER_EMAIL")
        
        if not base_url or not email or not password:
            return None
        
        return {
            "base_url": base_url,
            "email": email,
            "password": password
        }
    
    def _detect_environment(self) -> str:
        """
        Detect which environment we're running against based on Q_CHATBOT_URL
        
        Returns:
            Environment name: 'localhost', 'dev', 'stage', or 'production'
        """
        q_chatbot_url = os.getenv("Q_CHATBOT_URL", "")
        
        if "localhost" in q_chatbot_url or "127.0.0.1" in q_chatbot_url:
            return "localhost"
        elif "dev" in q_chatbot_url:
            return "dev"
        elif "stage" in q_chatbot_url or "staging" in q_chatbot_url:
            return "stage"
        else:
            return "production"
    
    async def fetch_token_via_browser(self, environment: str, page=None) -> Optional[str]:
        """
        Fetch access token by automating browser login and extracting from localStorage
        
        This method uses Playwright to:
        1. Open a headless browser (or use provided page fixture)
        2. Navigate to Q4 Platform login
        3. Fill in credentials and login
        4. Extract access token from localStorage (oidc.user:* keys)
        
        Args:
            environment: Environment name ('localhost', 'stage', 'production')
            page: Optional Playwright Page object (from pytest fixture). If None, creates own browser.
            
        Returns:
            Access token string or None if failed
        """
        if not PLAYWRIGHT_AVAILABLE:
            logger.error("Playwright not available. Install with: pip install playwright && playwright install")
            return None
        
        env_config = self._get_environment_config(environment)
        if not env_config:
            logger.error(f"Environment configuration not found for {environment}. Please set Q4_{environment.upper()}_BASE_URL, Q4_{environment.upper()}_EMAIL, and Q4_{environment.upper()}_PASSWORD in .env file")
            return None
        
        base_url = env_config["base_url"]
        email = env_config["email"]
        password = env_config["password"]
        
        # Use provided page fixture or create our own
        use_provided_page = page is not None
        browser = None
        context = None
        
        try:
            if not use_provided_page:
                logger.info(f"Starting browser automation to fetch auth  from {base_url}...")
                async with async_playwright() as p:
                    browser = await p.chromium.launch(headless=True)
                    context = await browser.new_context()
                    page = await context.new_page()
            else:
                logger.info(f"Using provided Playwright page to fetch token from {base_url}...")
            
            # Navigate to Q4 Platform
            logger.info(f"Navigating to {base_url}...")
            await page.goto(base_url, wait_until="networkidle", timeout=30000)
            
            # Wait for and fill login form using the same approach as the login fixture
            logger.info("Looking for login form...")
            
            # Use get_by_placeholder for more reliable element selection (same as login fixture)
            try:
                # Try the more specific selector first (matching login fixture)
                email_input = page.get_by_placeholder("Email address")
                if await email_input.count() > 0:
                    await email_input.fill(email)
                    logger.info("Filled email field")
                    await page.get_by_role("button", name="Next").click()
                    await page.get_by_placeholder("Password").fill(password)
                    logger.info("Filled password field")
                    await page.get_by_role("button", name="Log in").click()
                else:
                    # Fallback to generic selectors
                    email_selector = 'input[type="email"], input[name="email"], input[id*="email"], input[placeholder*="email" i]'
                    password_selector = 'input[type="password"], input[name="password"], input[id*="password"]'
                    submit_selector = 'button[type="submit"], button:has-text("Sign in"), button:has-text("Log in"), input[type="submit"]'
                    
                    await page.wait_for_selector(email_selector, timeout=10000)
                    await page.fill(email_selector, email)
                    logger.info("Filled email field")
                    await page.fill(password_selector, password)
                    logger.info("Filled password field")
                    await page.click(submit_selector)
            except Exception as e:
                logger.error(f"Error during login: {str(e)}")
                raise
            
            # Wait for navigation/redirect after login
            await page.wait_for_load_state("networkidle", timeout=30000)
            logger.info("Login completed, waiting for page to load...")
            
            # Assert that login was successful by waiting for "Peer news" button to be visible
            # This ensures the page has fully loaded and we're logged in
            expect_timeout = 30000  # 30 seconds timeout
            logger.info("Waiting for 'Peer news' button to confirm successful login...")
            try:
                peer_news_button = page.get_by_role('button', name='Peer news')
                await expect(peer_news_button).to_be_visible(timeout=expect_timeout)
                logger.info("✅ Login confirmed: 'Peer news' button is visible")
            except Exception as e:
                logger.error(f"Failed to find 'Peer news' button after login: {str(e)}")
                logger.error("Login may not have completed successfully. Check credentials and network.")
                raise RuntimeError(
                    f"Login verification failed: 'Peer news' button not found. "
                    f"This indicates the login may not have completed successfully. Error: {str(e)}"
                ) from e
            
            # Wait a bit more for localStorage to be populated
            await page.wait_for_timeout(2000)
            
            # Extract token from localStorage
            # The token is stored in localStorage with key pattern: oidc.user:*
            logger.info("Extracting access token from localStorage...")
            result = await page.evaluate("""
                () => {
                    const keys = Object.keys(localStorage);
                    console.log('All localStorage keys:', keys);
                    
                    for (let i = 0; i < localStorage.length; i++) {
                        const key = localStorage.key(i);
                        console.log('Checking key:', key);
                        if (key && key.startsWith('oidc.user:')) {
                            try {
                                const oidcData = JSON.parse(localStorage.getItem(key));
                                console.log('Found oidc data for key:', key);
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
                    return {
                        token: null,
                        keys: keys,
                        found: false
                    };
                }
            """)
            
            if result and result.get('found') and result.get('token'):
                token = result['token']
                logger.info(f"Successfully extracted access token from localStorage (key: {result.get('key')})")
                return token
            else:
                logger.error("Access token not found in localStorage")
                # Debug: log all localStorage keys
                all_keys = result.get('keys', []) if result else []
                logger.error(f"Available localStorage keys: {all_keys}")
                logger.error("Token extraction failed. Make sure login completed successfully.")
                return None
                
        except Exception as e:
            logger.error(f"Error fetching token via browser: {str(e)}", exc_info=True)
            return None
        finally:
            # Only close browser if we created it
            if not use_provided_page and browser:
                await browser.close()
    
    async def fetch_token_via_oidc(self, environment: str, page=None) -> Optional[str]:
        """
        Fetch access token using browser automation (wrapper method)
        
        This method uses browser automation to authenticate with Q4 Platform.
        The method name is kept for backward compatibility.
        
        Args:
            environment: Environment name ('localhost', 'dev', 'stage', 'production')
            page: Optional Playwright Page object (from pytest fixture)
            
        Returns:
            Access token string or None if failed
        """
        # Use browser-based method (the primary and only method)
        return await self.fetch_token_via_browser(environment, page=page)
    
    
    def update_env_file(self, token: str) -> bool:
        """
        Update the Q_CHATBOT_AUTH_TOKEN in .env file
        
        Args:
            token: Access token to write
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Read current .env file
            env_content = self.env_file.read_text()
            
            # Update or add Q_CHATBOT_AUTH_TOKEN
            pattern = r'^Q_CHATBOT_AUTH_TOKEN=.*$'
            replacement = f'Q_CHATBOT_AUTH_TOKEN={token}'
            
            if re.search(pattern, env_content, re.MULTILINE):
                # Update existing token
                updated_content = re.sub(pattern, replacement, env_content, flags=re.MULTILINE)
            else:
                # Add new token line
                updated_content = env_content.rstrip() + f'\nQ_CHATBOT_AUTH_TOKEN={token}\n'
            
            # Write back to file
            self.env_file.write_text(updated_content)
            logger.info(f"Updated {self.env_file} with new access token")
            
            # Reload environment variables
            load_dotenv(self.env_file, override=True)
            
            return True
            
        except Exception as e:
            logger.error(f"Error updating .env file: {str(e)}", exc_info=True)
            return False
    
    async def fetch_and_update_token(self, page=None) -> Optional[str]:
        """
        Main method: Fetch token and update .env file
        
        Args:
            page: Optional Playwright Page object (from pytest fixture)
        
        Returns:
            Access token string or None if failed
        """
        environment = self._detect_environment()
        logger.info(f"Detected environment: {environment}")
        
        token = await self.fetch_token_via_oidc(environment, page=page)
        
        if token:
            # Update .env file with new token
            if self.update_env_file(token):
                logger.info("Token successfully fetched and .env file updated")
                return token
            else:
                logger.error("Failed to update .env file, but token was fetched successfully")
                # Still return token even if .env update failed
                return token
        else:
            logger.error("Failed to fetch token. No fallback - tests will fail.")
            return None
    
    async def close(self):
        """Clean up resources"""
        await self.client.aclose()


async def fetch_q4_token() -> Optional[str]:
    """
    Convenience function to fetch and update Q4 Platform token
    
    Returns:
        Access token string or None if failed
    """
    fetcher = Q4TokenFetcher()
    try:
        return await fetcher.fetch_and_update_token()
    finally:
        await fetcher.close()

