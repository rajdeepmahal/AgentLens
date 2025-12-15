"""
Authentication and API availability fixtures
"""
import asyncio
import logging
import pytest
import pytest_asyncio
import httpx
from config.settings import settings
from src.utils.token_fetcher import Q4TokenFetcher

logger = logging.getLogger(__name__)


@pytest.fixture(scope="session", autouse=True)
def verify_api_availability():
    """
    Verify Q Chatbot API is available before running tests.
    Skips tests if API is not reachable.
    """
    async def _check_availability():
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                chats_url = f"{settings.Q_CHATBOT_URL}/chats"
                try:
                    response = await client.head(chats_url, follow_redirects=True)
                    if response.status_code >= 500:
                        pytest.skip(f"Q Chatbot API returned error (status: {response.status_code})")
                except httpx.HTTPStatusError as e:
                    if e.response.status_code >= 500:
                        pytest.skip(f"Q Chatbot API returned error (status: {e.response.status_code})")
            except httpx.ConnectError:
                pytest.skip(f"Q Chatbot API not reachable at {settings.Q_CHATBOT_URL}")
            except httpx.TimeoutException:
                pytest.skip(f"Q Chatbot API connection timeout at {settings.Q_CHATBOT_URL}")
            except Exception as e:
                pytest.skip(f"Q Chatbot API not reachable: {str(e)}")
    
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    loop.run_until_complete(_check_availability())


@pytest_asyncio.fixture(scope="session", autouse=True)
async def q4_auth_token(browser, request):
    """
    Fetch Q4 Platform access token ONCE per test session.
    
    Token is cached by pytest and reused across all tests.
    Skipped if ONLY UI tests are being run (they use browser login).
    
    Returns:
        str: Access token (or None if skipped for UI-only tests)
    """
    # Check if we're running only UI tests
    session = request.session
    all_items = session.items
    
    ui_test_count = sum(1 for item in all_items if any(mark.name == 'ui' for mark in item.iter_markers()))
    total_test_count = len(all_items)
    
    if ui_test_count == total_test_count and total_test_count > 0:
        logger.info("Running UI tests only - skipping token fetch")
        return None
    
    logger.info("Fetching Q4 Platform access token...")

    fetcher = Q4TokenFetcher()
    try:
        if browser is None:
            logger.warning("Browser fixture is None, token fetcher will create its own browser instance")
            token = await fetcher.fetch_and_update_token(page=None)
        else:
            context = await browser.new_context()
            temp_page = await context.new_page()
            try:
                token = await fetcher.fetch_and_update_token(page=temp_page)
            finally:
                await context.close()

        if not token:
            raise RuntimeError("Failed to fetch Q4 Platform access token")

        settings.Q_CHATBOT_AUTH_TOKEN = token
        logger.info(f"Successfully fetched token ({len(token)} chars)")
        return token

    except Exception as e:
        logger.error(f"Error fetching token: {str(e)}", exc_info=True)
        raise RuntimeError(f"Failed to fetch Q4 Platform access token: {str(e)}") from e
    finally:
        await fetcher.close()

