"""
Shared login helper for Q4 Platform authentication.
Used by both conftest.py (file upload tests) and token_fetcher.py (token fetching).
"""
import logging
from typing import Optional
from playwright.async_api import expect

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
    
    # Fill email and proceed
    email_input = page.get_by_placeholder("Email address")
    await email_input.fill(email)
    await page.get_by_role("button", name="Next").click()
    
    # Fill password and login
    await page.get_by_placeholder("Password").fill(password)
    await page.get_by_role("button", name="Log in").click()

    # Wait for navigation/redirect after login
    await page.wait_for_load_state("networkidle", timeout=30000)
    logger.info("Login completed")

    # Optionally wait for 'Peer news' button to confirm successful login
    if wait_for_peer_news:
        peer_news_button = page.get_by_role('button', name='Peer news')
        await expect(peer_news_button).to_be_visible(timeout=30000)
