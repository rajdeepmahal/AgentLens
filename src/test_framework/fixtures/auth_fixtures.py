import asyncio
import logging
import pytest
import httpx
from config.settings import settings
from config.constants import HTTPTimeout, ACCEPTABLE_AUTH_STATUSES
from src.services.auth_manager import AuthManager

logger = logging.getLogger(__name__)


@pytest.fixture(scope="session", autouse=True)
def verify_api_availability():
    """
    Verify QAgent API is available before running tests.
    Skips tests if API is not reachable.
    """
    async def _check_availability():
        async with httpx.AsyncClient(timeout=HTTPTimeout.API_AVAILABILITY_CHECK) as client:
            try:
                chats_url = f"{settings.Q_AGENT_API}/chats"
                response = await client.get(chats_url, follow_redirects=True)
                
                # Accept: 200-201 (healthy), 401/403 (auth handled by next fixture)
                # Reject: 404 (misconfigured), 500+ (broken), other 4xx (issues)
                if response.status_code not in ACCEPTABLE_AUTH_STATUSES:
                    acceptable_codes = ", ".join(str(code) for code in sorted(ACCEPTABLE_AUTH_STATUSES))
                    pytest.skip(
                        f"QAgent API returned unexpected status {response.status_code}. "
                        f"Expected {acceptable_codes}. Check Q_AGENT_API configuration."
                    )
            except httpx.ConnectError:
                pytest.skip(f"QAgent API not reachable at {settings.Q_AGENT_API}")
            except httpx.TimeoutException:
                pytest.skip(f"QAgent API connection timeout at {settings.Q_AGENT_API}")
            except Exception as e:
                pytest.skip(f"QAgent API not reachable: {str(e)}")
    
    # Use asyncio.run() for proper loop lifecycle management
    asyncio.run(_check_availability())


@pytest.fixture(scope="session", autouse=True)
def q4_auth_token(request):
    """
    Fetch Q4 Platform access token ONCE per test session.
    Delegates to AuthManager for thread-safe caching and expiry checks.
    """
    return AuthManager.get_token()
