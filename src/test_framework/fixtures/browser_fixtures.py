"""
Browser and page fixtures for Playwright tests
"""
import os
import logging
import pytest
from config.settings import settings
from src.browser_automation.login import q4_platform_login

logger = logging.getLogger(__name__)

# Check Playwright availability
try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False


# ==============================================================================
# Sync Playwright Fixtures (for UI tests and token fetching)
# ==============================================================================

@pytest.fixture(scope="function")
def sync_browser(request):
    """
    Function-scoped sync browser for UI tests.
    Respects --show-browser flag.
    """
    if not PLAYWRIGHT_AVAILABLE:
        yield None
        return
    
    show_browser = request.config.getoption("--show-browser")
    headless_mode = not show_browser
    
    with sync_playwright() as p:
        browser_instance = p.chromium.launch(headless=headless_mode)
        try:
            yield browser_instance
        finally:
            browser_instance.close()


@pytest.fixture(scope="function")
def sync_page(sync_browser):
    """
    Function-scoped sync page for UI tests.
    Always performs Q4 Platform login (this fixture is for authenticated UI tests only).
    Login verification is handled by q4_platform_login() function.
    """
    if not sync_browser:
        yield None
        return
    
    context = sync_browser.new_context()
    page_instance = context.new_page()
    
    # Always login - this fixture is for UI tests only
    base_url = settings.Q_AGENT_API.replace("/api/ai-partner-api", "")
    password = os.getenv("Q4_DEV_PASSWORD") or os.getenv("PASSWORD") or settings.PASSWORD
    if not password:
        raise ValueError("Password not found. Set Q4_DEV_PASSWORD or PASSWORD in .env")
    
    logger.info("Performing Q4 Platform login for UI test...")
    
    # Use shared login function (includes verification via Peer news button)
    q4_platform_login(page_instance, settings.USER_EMAIL, password, base_url)
    
    try:
        yield page_instance
    finally:
        context.close()

