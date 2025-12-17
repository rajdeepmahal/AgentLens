import pytest
import httpx
import logging

logger = logging.getLogger(__name__)

@pytest.fixture(scope="session")
def shared_sync_client():
    """
    Session-scoped httpx.Client for persistent connection pooling.
    Since scenario.run executes in isolated threads/loops, a sync client
    is used because its connection pool is thread-safe and can be shared
    across different threads and event loops.
    """
    logger.info("Initializing shared httpx.Client for connection pooling")
    with httpx.Client(timeout=120.0) as client:
        yield client
    logger.info("Shared httpx.Client closed")
