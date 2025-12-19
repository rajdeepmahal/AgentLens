import asyncio
import logging
import pytest
import httpx
from config.settings import settings
from src.test_framework.auth_manager import AuthManager

logger = logging.getLogger(__name__)


@pytest.fixture(scope="session", autouse=True)
def verify_api_availability():
    """
    Verify QAgent API is available before running tests.
    Skips tests if API is not reachable.
    """
    async def _check_availability():
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                chats_url = f"{settings.Q_AGENT_API}/chats"
                try:
                    response = await client.head(chats_url, follow_redirects=True)
                    if response.status_code >= 500:
                        pytest.skip(f"QAgent API returned error (status: {response.status_code})")
                except httpx.HTTPStatusError as e:
                    if e.response.status_code >= 500:
                        pytest.skip(f"QAgent API returned error (status: {e.response.status_code})")
            except httpx.ConnectError:
                pytest.skip(f"QAgent API not reachable at {settings.Q_AGENT_API}")
            except httpx.TimeoutException:
                pytest.skip(f"QAgent API connection timeout at {settings.Q_AGENT_API}")
            except Exception as e:
                pytest.skip(f"QAgent API not reachable: {str(e)}")
    
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    loop.run_until_complete(_check_availability())


@pytest.fixture(scope="session", autouse=True)
def q4_auth_token(request):
    """
    Fetch Q4 Platform access token ONCE per test session.
    Delegates to AuthManager for thread-safe caching and expiry checks.
    """
    # Check if we're running only UI tests
    session = request.session
    all_items = session.items
    
    ui_test_count = sum(1 for item in all_items if any(mark.name == 'ui' for mark in item.iter_markers()))
    total_test_count = len(all_items)
    
    if ui_test_count == total_test_count and total_test_count > 0:
        logger.info("Running UI tests only - skipping token fetch")
        return None

    return AuthManager.get_token()
