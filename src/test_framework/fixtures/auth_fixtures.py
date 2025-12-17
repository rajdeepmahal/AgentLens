"""
Authentication and API availability fixtures
"""
import asyncio
import logging
import os
from pathlib import Path
import pytest
import httpx
from filelock import FileLock
from config.settings import settings
from src.browser_automation.token_fetcher import Q4TokenFetcher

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
def q4_auth_token(request, tmp_path_factory):
    """
    Fetch Q4 Platform access token ONCE per test session.
    
    Uses a file lock to ensure that even with multiple parallel workers (xdist),
    only one worker performs the browser-based login while others wait and
    reuse the result.
    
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

    # Shared directory for xdist workers
    root_tmp_dir = tmp_path_factory.getbasetemp().parent
    token_file = root_tmp_dir / "q4_token.txt"
    lock_file = root_tmp_dir / "q4_token.lock"

    with FileLock(str(lock_file)):
        if token_file.exists():
            token = token_file.read_text().strip()
            settings.ACCESS_TOKEN = token
            logger.info(f"Reusing Q4 token from shared cache (worker: {os.environ.get('PYTEST_XDIST_WORKER', 'master')})")
            return token

        logger.info(f"Worker {os.environ.get('PYTEST_XDIST_WORKER', 'master')} fetching new Q4 Platform access token...")
        
        fetcher = Q4TokenFetcher()
        try:
            token = fetcher.fetch_and_update_token(page=None)

            if not token:
                raise RuntimeError("Failed to fetch Q4 Platform access token")

            # Save to shared file for other workers
            token_file.write_text(token)
            
            settings.ACCESS_TOKEN = token
            logger.info(f"Successfully fetched token ({len(token)} chars)")
            return token

        except Exception as e:
            logger.error(f"Error fetching token: {str(e)}", exc_info=True)
            raise RuntimeError(f"Failed to fetch Q4 Platform access token: {str(e)}") from e

