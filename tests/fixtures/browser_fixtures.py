"""
Browser and page fixtures for Playwright tests
"""
import os
import logging
import pytest
import pytest_asyncio
from config.settings import settings
from src.utils.login_helper import q4_platform_login

logger = logging.getLogger(__name__)

# Check Playwright availability
try:
    from playwright.async_api import async_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False

try:
    from playwright.sync_api import sync_playwright, expect
    SYNC_PLAYWRIGHT_AVAILABLE = True
except ImportError:
    SYNC_PLAYWRIGHT_AVAILABLE = False


# ==============================================================================
# Async Playwright Fixtures (for token fetching)
# ==============================================================================

@pytest_asyncio.fixture(scope="session")
async def browser(request):
    """
    Session-scoped async browser for token fetching.
    Respects --show-browser flag.
    """
    if not PLAYWRIGHT_AVAILABLE:
        yield None
        return
    
    show_browser = request.config.getoption("--show-browser")
    headless_mode = not show_browser
    
    async with async_playwright() as p:
        browser_instance = await p.chromium.launch(headless=headless_mode)
        try:
            yield browser_instance
        finally:
            await browser_instance.close()


@pytest_asyncio.fixture(scope="function")
async def page(browser, request):
    """
    Function-scoped async page fixture.
    Performs login for UI tests (marked with @pytest.mark.ui).
    """
    if not browser:
        yield None
        return
    
    context = await browser.new_context()
    page_instance = await context.new_page()
    
    # Check if this test needs UI login
    ui_markers = [mark for mark in request.node.iter_markers() if mark.name == 'ui']
    if ui_markers:
        base_url = settings.Q_CHATBOT_URL.replace("/api/ai-partner-api", "")
        password = os.getenv("Q4_DEV_PASSWORD") or os.getenv("Q4_PASSWORD")
        if not password:
            raise ValueError("Password not found. Set Q4_DEV_PASSWORD or Q4_PASSWORD in .env")
        logger.info("UI test detected - performing Q4 Platform login...")
        await q4_platform_login(page_instance, settings.Q_CHATBOT_USER_EMAIL, password, base_url, wait_for_peer_news=True)
    
    try:
        yield page_instance
    finally:
        await context.close()


# ==============================================================================
# Sync Playwright Fixtures (for UI tests - more reliable)
# ==============================================================================

@pytest.fixture(scope="function")
def sync_browser(request):
    """
    Function-scoped sync browser for UI tests.
    Respects --show-browser flag.
    """
    if not SYNC_PLAYWRIGHT_AVAILABLE:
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
def sync_page(sync_browser, request):
    """
    Function-scoped sync page for UI tests.
    Performs login for tests marked with @pytest.mark.ui.
    """
    if not sync_browser:
        yield None
        return
    
    context = sync_browser.new_context()
    page_instance = context.new_page()
    
    # Check if this test needs UI login
    ui_markers = [mark for mark in request.node.iter_markers() if mark.name == 'ui']
    if ui_markers:
        base_url = settings.Q_CHATBOT_URL.replace("/api/ai-partner-api", "")
        password = os.getenv("Q4_DEV_PASSWORD") or os.getenv("Q4_PASSWORD")
        if not password:
            raise ValueError("Password not found. Set Q4_DEV_PASSWORD or Q4_PASSWORD in .env")
        logger.info("UI test detected - performing Q4 Platform login (sync)...")
        _q4_login_sync(page_instance, settings.Q_CHATBOT_USER_EMAIL, password, base_url)
    
    try:
        yield page_instance
    finally:
        context.close()


def _q4_login_sync(page, email: str, password: str, base_url: str):
    """
    Sync login helper for UI tests.
    """
    logger.info(f"Logging into Q4 Platform at {base_url}...")
    
    page.goto(base_url, wait_until="networkidle", timeout=30000)
    
    email_input = page.get_by_placeholder("Email address")
    email_input.fill(email)
    page.get_by_role("button", name="Next").click()
    
    page.get_by_placeholder("Password").fill(password)
    page.get_by_role("button", name="Log in").click()
    
    page.wait_for_load_state("networkidle", timeout=30000)
    logger.info("Login completed")
    
    # Wait for 'Peer news' button to confirm successful login
    peer_news_button = page.get_by_role('button', name='Peer news')
    expect(peer_news_button).to_be_visible(timeout=30000)
    logger.info("Login verified - Peer news button visible")

