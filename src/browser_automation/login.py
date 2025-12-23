"""
Single source of truth for Q4 Platform login.

This module provides the core login function used by:
- Token fetcher (for API token extraction via localStorage)
- UI test fixtures (for browser-based testing)
"""
import logging
from playwright.sync_api import Page, expect
from config.constants import HTTPTimeout

logger = logging.getLogger(__name__)


def q4_platform_login(page: Page, email: str, password: str, base_url: str) -> None:
    """
    Perform login to Q4 Platform using Playwright (sync).
    
    This is the ONLY place where login logic should exist.
    All other modules (token_fetcher, fixtures) must use this function.
    
    The function verifies successful login by waiting for the 'Peer news' button,
    which is the universal indicator that the user has successfully logged in.
    
    Args:
        page: Playwright Page object (sync)
        email: User email address
        password: User password
        base_url: Q4 Platform base URL (e.g., https://connect.dev.q4inc.com)
    
    Raises:
        Exception: If login fails or 'Peer news' button is not visible
    """
    logger.info(f"Logging into Q4 Platform at {base_url}...")
    
    # Navigate to Q4 Platform
    page.goto(base_url, wait_until="networkidle", timeout=HTTPTimeout.BROWSER_ACTION * 1000)
    
    # Fill email and proceed
    email_input = page.get_by_placeholder("Email address")
    email_input.fill(email)
    page.get_by_role("button", name="Next").click()
    
    # Fill password and login
    page.get_by_placeholder("Password").fill(password)
    page.get_by_role("button", name="Log in").click()
    
    # Wait for navigation/redirect after login
    page.wait_for_load_state("networkidle", timeout=HTTPTimeout.BROWSER_ACTION * 1000)
    
    # Verify successful login by checking for 'Peer news' button
    peer_news_button = page.get_by_role('button', name='Peer news')
    expect(peer_news_button).to_be_visible(timeout=HTTPTimeout.BROWSER_ACTION * 1000)
    logger.info("Login completed and verified - Peer news button visible")
