"""
Shared login helper for Q4 Platform authentication.
Used by both conftest.py (file upload tests) and token_fetcher.py (token fetching).
"""
import logging
from typing import Optional

logger = logging.getLogger(__name__)


async def q4_platform_login(
    page,
    email: str,
    password: str,
    base_url: str,
    wait_for_peer_news: bool = False
) -> None:
    """
    Perform login to Q4 Platform using Playwright.

    This is the single source of truth for Q4 Platform login logic.
    Both conftest.py and token_fetcher.py should use this function.

    Args:
        page: Playwright Page object
        email: User email address
        password: User password
        base_url: Q4 Platform base URL (e.g., https://connect.dev.q4inc.com)
        wait_for_peer_news: If True, wait for 'Peer news' button to confirm login success

    Raises:
        Exception: If login fails
    """
    logger.info(f"Logging into Q4 Platform at {base_url}...")

    # Navigate to Q4 Platform
    await page.goto(base_url, wait_until="networkidle", timeout=30000)

    # Wait for and fill login form
    logger.info("Looking for login form...")

    try:
        # Try the more specific selector first
        email_input = page.get_by_placeholder("Email address")
        if await email_input.count() > 0:
            await email_input.fill(email)
            logger.info("Filled email field")
            await page.get_by_role("button", name="Next").click()
            await page.get_by_placeholder("Password").fill(password)
            logger.info("Filled password field")
            await page.get_by_role("button", name="Log in").click()
        else:
            # Fallback to generic selectors for different login form variants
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
    logger.info("Login completed")

    # Optionally wait for 'Peer news' button to confirm successful login
    if wait_for_peer_news:
        # Wait a bit for page to fully render after redirect
        await page.wait_for_timeout(2000)
        try:
            from playwright.async_api import expect
            logger.info("Waiting for 'Peer news' button to confirm successful login...")
            peer_news_button = page.get_by_role('button', name='Peer news')
            await expect(peer_news_button).to_be_visible(timeout=30000)
            logger.info("Login confirmed: 'Peer news' button is visible")
        except Exception as e:
            logger.error(f"Failed to find 'Peer news' button after login: {str(e)}")
            raise RuntimeError(
                f"Login verification failed: 'Peer news' button not found. "
                f"This indicates the login may not have completed successfully. Error: {str(e)}"
            ) from e
