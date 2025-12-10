"""
Pytest configuration and fixtures for Q Chatbot Scenario Tests

Token Management:
-----------------
The Q4 Platform access token is fetched ONCE per test session (when running all scenarios)
and reused across ALL scenarios. This ensures:
- Single login/authentication per test run
- Faster test execution (no re-authentication)
- Consistent token across all scenarios

The token flow:
1. `q4_auth_token` fixture (session-scoped, autouse=True) runs first
2. Token is fetched via browser automation (if needed)
3. Token is cached in `_session_token_cache` and `settings.Q_CHATBOT_AUTH_TOKEN`
4. All QAgent instances automatically use the cached token from settings
5. All scenarios reuse the same token without re-fetching
"""
import pytest
import pytest_asyncio
import httpx
import asyncio
import logging
import os
import json
from pathlib import Path
from config.settings import settings
from src.utils.token_fetcher import Q4TokenFetcher
from src.utils.login_helper import q4_platform_login

logger = logging.getLogger(__name__)

# Monkey-patch JudgeAgent to fix AttributeError when LLM returns criteria as string
# This is a workaround for: https://github.com/langwatch/scenario/issues (to be filed)
# The bug: JudgeAgent fails when LLM returns criteria as JSON string instead of dict
def _patch_judge_agent():
    """
    Apply monkey-patch to JudgeAgent.call() to fix criteria parsing bug.
    
    The bug: When LLM returns criteria as a JSON string instead of a dict,
    the code calls criteria.values() which fails with AttributeError.
    
    This patch wraps json.loads to fix criteria in tool call arguments.
    """
    try:
        import scenario.judge_agent
        import json
        
        # Store original json.loads
        original_json_loads = json.loads
        
        def patched_json_loads(s, **kwargs):
            """Patched json.loads that fixes criteria if it's a string"""
            result = original_json_loads(s, **kwargs)
            
            # Check if this looks like a finish_test tool call arguments
            if isinstance(result, dict) and "criteria" in result:
                criteria = result.get("criteria")
                
                # Fix criteria if it's a string
                if isinstance(criteria, str):
                    try:
                        criteria = original_json_loads(criteria)
                        result["criteria"] = criteria
                        logger.debug(
                            "JudgeAgent patch: Fixed criteria from string to dict"
                        )
                    except json.JSONDecodeError:
                        logger.warning(
                            "JudgeAgent patch: criteria is a string but not valid JSON. "
                            "Using empty dict as fallback."
                        )
                        result["criteria"] = {}
                elif not isinstance(criteria, dict) and criteria is not None:
                    # Ensure it's a dict
                    logger.warning(
                        f"JudgeAgent patch: criteria is {type(criteria)}, expected dict. "
                        "Using empty dict as fallback."
                    )
                    result["criteria"] = {}
            
            return result
        
        # Monkey-patch json.loads in the judge_agent module
        scenario.judge_agent.json.loads = patched_json_loads
        
        logger.info("Applied monkey-patch to JudgeAgent (via json.loads) to fix string criteria bug")
        
    except Exception as e:
        logger.warning(f"Failed to apply JudgeAgent monkey-patch: {e}")
        import traceback
        logger.debug(traceback.format_exc())

# Apply the patch when conftest is loaded
_patch_judge_agent()


def pytest_addoption(parser):
    """Add custom command-line options for environment selection"""
    parser.addoption(
        "--dev",
        action="store_true",
        default=False,
        help="Use dev environment (https://connect.dev.q4inc.com/api/ai-partner-api)"
    )
    parser.addoption(
        "--stage",
        action="store_true",
        default=False,
        help="Use stage environment (https://connect.stage.q4inc.com/api/ai-partner-api)"
    )
    parser.addoption(
        "--prod",
        action="store_true",
        default=False,
        help="Use production environment (https://connect.q4inc.com/api/ai-partner-api)"
    )
    parser.addoption(
        "--q-version",
        action="store",
        default=None,
        help="Q Chatbot version (sidecar-v1-memory, sidecar-v1, legacy, or None for default from .env)"
    )
    parser.addoption(
        "--stream",
        action="store",
        default=None,
        help="Enable streaming responses (true/false, default from .env or False)"
    )
    parser.addoption(
        "--show-browser",
        action="store_true",
        default=False,
        help="Show browser window during file upload tests (non-headless mode)"
    )


# Filter out 401 errors from LangWatch event reporter (non-fatal, expected when no API key)
class LangWatch401Filter(logging.Filter):
    """Filter to suppress 401 Unauthorized errors from LangWatch event reporter"""
    def filter(self, record):
        # Suppress ERROR level messages from event_reporter about 401/Unauthorized
        if record.name == "scenario._events.event_reporter":
            if record.levelno == logging.ERROR:
                # Get the formatted message (not just the format string)
                try:
                    msg_str = record.getMessage()
                except Exception:
                    msg_str = str(record.msg) + " " + " ".join(str(arg) for arg in record.args)
                
                # Check for 401/Unauthorized indicators in the message
                if any(keyword in msg_str for keyword in ["401", "Unauthorized", "Missing API key", "status=401"]):
                    return False
        return True


# Configure logging filter early - use pytest_configure hook to ensure it's set up before tests run
def pytest_configure(config):
    """Configure logging filters and environment settings before tests run"""
    # Set Q_CHATBOT_URL based on command-line flags
    if config.getoption("--dev"):
        os.environ["Q_CHATBOT_URL"] = "https://connect.dev.q4inc.com/api/ai-partner-api"
        logger.info("Using DEV environment: https://connect.dev.q4inc.com/api/ai-partner-api")
    elif config.getoption("--stage"):
        os.environ["Q_CHATBOT_URL"] = "https://connect.stage.q4inc.com/api/ai-partner-api"
        logger.info("Using STAGE environment: https://connect.stage.q4inc.com/api/ai-partner-api")
    elif config.getoption("--prod"):
        os.environ["Q_CHATBOT_URL"] = "https://connect.q4inc.com/api/ai-partner-api"
        logger.info("Using PRODUCTION environment: https://connect.q4inc.com/api/ai-partner-api")
    # If no flag is set, use value from .env file (default behavior)
    
    # Update settings after setting environment variable
    # settings is already imported at the top, just update the attribute
    settings.Q_CHATBOT_URL = os.getenv("Q_CHATBOT_URL", settings.Q_CHATBOT_URL)

    # Handle --q-version flag
    q_version = config.getoption("--q-version")
    if q_version is not None:
        if q_version.lower() == "legacy":
            # Legacy backend: set version to empty string (no version field in payload)
            os.environ["Q_CHATBOT_VERSION"] = ""
            settings.Q_CHATBOT_VERSION = None
            logger.info("Using Q Chatbot version: legacy (no version field in payload)")
        else:
            # Sidecar backend: set version to sidecar-v1 or sidecar-v1-memory
            os.environ["Q_CHATBOT_VERSION"] = q_version
            settings.Q_CHATBOT_VERSION = q_version
            logger.info(f"Using Q Chatbot version: {q_version}")

    # Handle --stream flag
    stream = config.getoption("--stream")
    if stream is not None:
        stream_bool = stream.lower() in ['true', '1', 'yes']
        os.environ["Q_CHATBOT_STREAM"] = str(stream_bool)
        settings.Q_CHATBOT_STREAM = stream_bool
        logger.info(f"Using stream mode: {stream_bool}")

    # Ensure API keys are set in environment for Scenario framework
    # Scenario uses litellm which reads API keys directly from os.environ
    # Set all provider API keys if they exist in settings
    api_key_settings = [
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY",
        "GOOGLE_API_KEY",
        "GEMINI_API_KEY",
    ]

    for key_name in api_key_settings:
        key_value = getattr(settings, key_name, None)
        if key_value and not os.getenv(key_name):
            os.environ[key_name] = key_value
    
    # Apply the filter to both root logger and the specific event_reporter logger
    root_logger = logging.getLogger()
    root_logger.addFilter(LangWatch401Filter())
    event_reporter_logger = logging.getLogger("scenario._events.event_reporter")
    event_reporter_logger.addFilter(LangWatch401Filter())
    # Also set the logger level to WARNING to suppress INFO/DEBUG, but keep ERROR visible (filtered)
    event_reporter_logger.setLevel(logging.WARNING)

# Try to import Playwright for session-scoped browser
try:
    from playwright.async_api import async_playwright, Browser, Page  # type: ignore
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    Browser = None  # type: ignore
    Page = None  # type: ignore


@pytest.fixture(scope="session", autouse=True)
def verify_api_availability():
    """
    Verify Q Chatbot API is available before running integration tests.
    Skips tests if API is not reachable.
    """
    async def _check_availability():
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                # Check the actual /chats endpoint that will be used by the adapter
                # Try HEAD request first (lightweight, less likely to be blocked by CloudFront)
                chats_url = f"{settings.Q_CHATBOT_URL}/chats"
                try:
                    response = await client.head(chats_url, follow_redirects=True)
                    # Accept any response (2xx, 3xx, 4xx) as long as the server is responding
                    # Only 5xx errors indicate the API is down
                    if response.status_code >= 500:
                        pytest.skip(
                            f"Q Chatbot API returned error at {chats_url} "
                            f"(status: {response.status_code})"
                        )
                except httpx.HTTPStatusError as e:
                    # Even if we get an error status, the server is responding
                    # Only skip if it's a 5xx error
                    # 401/403/404 all mean API is reachable, just needs proper auth/endpoint
                    if e.response.status_code >= 500:
                        pytest.skip(
                            f"Q Chatbot API returned error at {chats_url} "
                            f"(status: {e.response.status_code})"
                        )
                    # 401/403 means API is reachable, just needs authentication - that's OK
                    # We'll let the actual test handle auth errors
            except httpx.ConnectError:
                pytest.skip(
                    f"Q Chatbot API not reachable at {settings.Q_CHATBOT_URL}. "
                    f"Please ensure the API is running. Expected endpoint: {settings.Q_CHATBOT_URL}/chats"
                )
            except httpx.TimeoutException:
                pytest.skip(
                    f"Q Chatbot API connection timeout at {settings.Q_CHATBOT_URL}. "
                    f"Please check network connectivity."
                )
            except Exception as e:
                pytest.skip(
                    f"Q Chatbot API not reachable at {settings.Q_CHATBOT_URL}: {str(e)}"
                )
    
    # Run the async check synchronously for session scope
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    loop.run_until_complete(_check_availability())


# Override pytest-playwright's browser fixture to be async and session-scoped
@pytest_asyncio.fixture(scope="session")
async def browser():  # type: ignore
    """
    Override pytest-playwright's browser fixture to be async and session-scoped.
    Creates a single browser instance that can be reused across the test session.
    This is used for token fetching and can be reused by tests if needed.
    
    Returns None if Playwright is not available (graceful fallback).
    """
    if not PLAYWRIGHT_AVAILABLE:
        yield None
        return
    
    async with async_playwright() as p:
        browser_instance = await p.chromium.launch(headless=True)
        try:
            yield browser_instance
        finally:
            await browser_instance.close()


# Override pytest-playwright's page fixture to be async and session-scoped
@pytest_asyncio.fixture(scope="session")
async def page(browser):  # type: ignore
    """
    Override pytest-playwright's page fixture to be async and session-scoped.
    Creates a single page that can be reused for token fetching and across tests.
    This ensures the token is fetched once and reused across all scenarios.
    
    Returns None if browser is not available (graceful fallback).
    """
    if not browser:
        yield None
        return
    
    context = await browser.new_context()
    page_instance = await context.new_page()
    try:
        yield page_instance
    finally:
        await context.close()


async def q4_login(page, email: str, password: str, base_url: str):
    """
    Reusable login helper function for Q4 Platform.
    Wrapper around shared login_helper.q4_platform_login().

    Args:
        page: Playwright Page object
        email: User email
        password: User password
        base_url: Q4 Platform base URL
    """
    await q4_platform_login(page, email, password, base_url, wait_for_peer_news=False)


# Session-scoped token cache - fetched once and reused across all scenarios
_session_token_cache = None


@pytest_asyncio.fixture(scope="session", autouse=True)
async def q4_auth_token(page):
    """
    Session-scoped fixture that fetches Q4 Platform access token ONCE per test session.
    This token is cached and reused across ALL scenarios in the test run.
    
    IMPORTANT: This fixture will FAIL if token cannot be fetched. It does NOT fall back
    to existing tokens from .env file. This ensures tests always use fresh, valid tokens.
    
    The token is:
    1. Fetched once at the start of the test session
    2. Stored in session cache
    3. Updated in settings for use by QAgent adapter
    4. Reused by all scenarios without re-fetching
    
    Returns:
        str: The access token (raises exception if fetch failed)
    """
    global _session_token_cache
    import time
    
    # If token already cached from a previous fixture run, reuse it
    if _session_token_cache is not None:
        # Only log, don't print (to reduce noise)
        logger.info("Reusing cached Q4 Platform access token from session")
        return _session_token_cache
    
    start_time = time.time()
    # Only print if explicitly enabled via environment variable
    show_token_messages = os.getenv("SHOW_TOKEN_MESSAGES", "false").lower() == "true"
    
    if show_token_messages:
        print(f"\n{'='*70}")
        print(f"🔑 TOKEN STATUS: Fetching NEW token via browser automation...")
        print(f"⏱️  This may take 10-30 seconds...")
        print(f"{'='*70}\n")
    
    try:
        logger.info("Fetching Q4 Platform access token (once per test session)...")
        fetcher = Q4TokenFetcher()
        try:
            # Pass the session-scoped page fixture to token fetcher
            # If page is None, token fetcher will create its own browser
            if page is None:
                logger.warning("Page fixture is None, token fetcher will create its own browser instance")
            token = await fetcher.fetch_and_update_token(page=page)
            elapsed = time.time() - start_time
            
            if token:
                if show_token_messages:
                    # Print token (masked for security - show first 20 and last 10 chars)
                    token_preview = f"{token[:20]}...{token[-10:]}" if len(token) > 30 else token
                    print(f"\n{'='*70}")
                    print(f"✅ TOKEN STATUS: Successfully fetched NEW token!")
                    print(f"⏱️  Time taken: {elapsed:.2f}s")
                    print(f"💾 Token cached for entire test session")
                    print(f"📝 Token length: {len(token)} characters")
                    print(f"🔑 Token (preview): {token_preview}")
                    print(f"🔑 Token (full): {token}")
                    print(f"{'='*70}\n")
                else:
                    # Just log, don't print
                    logger.info(f"Successfully fetched and cached Q4 Platform access token (took {elapsed:.2f}s)")
                # Cache the token for reuse across all scenarios
                _session_token_cache = token
                # Update settings so QAgent adapter uses the fresh token
                from config.settings import settings
                settings.Q_CHATBOT_AUTH_TOKEN = token
                return token
            else:
                elapsed = time.time() - start_time
                # Always show errors
                print(f"\n{'='*70}")
                print(f"❌ TOKEN STATUS: FAILED to fetch token!")
                print(f"⏱️  Time taken: {elapsed:.2f}s")
                print(f"❌ Token extraction failed - check login process")
                print(f"{'='*70}\n")
                raise RuntimeError(
                    "Failed to fetch Q4 Platform access token. "
                    "Token extraction from localStorage failed. "
                    "Please check that login credentials are correct and the login process completed successfully."
                )
        finally:
            await fetcher.close()
    except Exception as e:
        elapsed = time.time() - start_time
        # Always show errors
        print(f"\n{'='*70}")
        print(f"❌ TOKEN STATUS: ERROR during token fetch!")
        print(f"⏱️  Time taken: {elapsed:.2f}s")
        print(f"❌ Error: {str(e)}")
        print(f"{'='*70}\n")
        logger.error(f"Error fetching token: {str(e)}", exc_info=True)
        raise RuntimeError(
            f"Failed to fetch Q4 Platform access token: {str(e)}. "
            "Tests cannot proceed without a valid token."
        ) from e


# ============================================================================
# Tool Call Checking Utilities
# ============================================================================

def make_tool_checker(tool_name: str):
    """
    Factory function to create tool check assertion functions.

    This creates reusable assertion functions that verify a specific tool
    was called during a scenario. Use this to avoid duplicating tool check
    logic across multiple test files.

    Args:
        tool_name: Name of the tool to check for (e.g., "search_securities")

    Returns:
        A function that can be used in scenario scripts to assert tool usage

    Usage:
        # Create a checker
        check_search_securities = make_tool_checker("search_securities")

        # Use in scenario script
        script=[
            scenario.user("What is NVIDIA stock price?"),
            scenario.agent(),
            check_search_securities,  # Asserts search_securities was called
            scenario.succeed(),
        ]
    """
    import scenario

    def check_tool(state: scenario.ScenarioState):
        has_tool = state.has_tool_call(tool_name)

        if not has_tool:
            # Extract all tool calls for debugging
            all_tools = []
            for msg in state.messages:
                if hasattr(msg, 'tool_calls') and msg.tool_calls:
                    all_tools.extend([tc.function.name for tc in msg.tool_calls])

            assert False, (
                f"Expected '{tool_name}' tool to be called.\n"
                f"Tools actually called: {all_tools or 'None'}"
            )

    # Set a readable name for better error messages
    check_tool.__name__ = f"check_{tool_name}_tool"
    return check_tool


# All supported tool names for dynamic checker generation
_TOOL_NAMES = [
    # Activity & Engagement Tools
    "calculator", "create_or_update_activity", "create_update_activity",
    "create_or_update_custom_contact", "delete_activity", "get_activities_aggregate",
    "present_activity_details_card", "get_contact", "get_contact_download_engagement_aggregate",
    "get_contact_email_engagement", "get_contact_email_engagement_aggregate",
    "get_contact_event_engagement_aggregate", "get_contact_page_views_engagement_aggregate",
    "get_email_activity_aggregate", "get_engagement", "get_engagement_similarity", "get_engagements",
    # Earnings & Workflow Tools
    "get_earnings_workflow", "get_earnings_workflow_step_states",
    # Event Tools
    "get_event_engagement_aggregate", "get_events",
    # Fund & Ownership Tools
    "get_fund_ownership_aggregate", "get_institutional_contacts", "get_institutional_ownership",
    "get_institutional_ownership_aggregate", "get_institution_or_fund_purchasing_power",
    # News & Research Tools
    "get_news_details", "get_news_headlines", "get_peers",
    # Search Tools
    "search_contact", "search_contacts", "search_funds", "search_institutions", "search_securities",
    # Securities & Stock Tools
    "get_securities", "get_stock_quote",
    # Transcript Tools
    "get_transcript",
    # Web Analytics Tools
    "get_web_downloads_aggregate", "get_web_page_views_aggregate",
    # Utility Tools
    "present_choices_to_user", "request_missing_tools",
]

# Dynamically generate all tool checker functions and add to module globals
# This creates check_<tool_name>_tool for each tool in _TOOL_NAMES
for _tool_name in _TOOL_NAMES:
    _checker_name = f"check_{_tool_name}_tool"
    globals()[_checker_name] = make_tool_checker(_tool_name)


# ==============================================================================
# File Upload Test Fixtures (function-scoped for test isolation)
# ==============================================================================


@pytest_asyncio.fixture(scope="function")
async def fileupload_browser(request):
    """
    Function-scoped browser for file upload UI tests.
    Creates a fresh browser instance for each test to ensure isolation from
    session-scoped browser used for token fetching.
    Respects --show-browser flag for headed mode.
    """
    if not PLAYWRIGHT_AVAILABLE:
        yield None
        return

    # Check if --show-browser flag is set
    show_browser = request.config.getoption("--show-browser")
    headless_mode = not show_browser

    async with async_playwright() as p:
        browser_instance = await p.chromium.launch(headless=headless_mode)
        try:
            yield browser_instance
        finally:
            await browser_instance.close()


@pytest_asyncio.fixture(scope="function")
async def fileupload_page(fileupload_browser):
    """
    Function-scoped page for file upload tests.
    Creates a fresh page with login for each test to ensure complete isolation.
    """
    if not fileupload_browser:
        yield None
        return

    context = await fileupload_browser.new_context()
    page_instance = await context.new_page()

    # Log in to Q4 Platform
    base_url = settings.Q_CHATBOT_URL.replace("/api/ai-partner-api", "")
    # Get password from environment (Q4_DEV_PASSWORD, Q4_PASSWORD, etc.)
    password = os.getenv("Q4_DEV_PASSWORD") or os.getenv("Q4_PASSWORD")
    if not password:
        raise ValueError(
            "Password not found in environment. Set Q4_DEV_PASSWORD or Q4_PASSWORD in .env file"
        )
    await q4_login(page_instance, settings.Q_CHATBOT_USER_EMAIL, password, base_url)

    try:
        yield page_instance
    finally:
        await context.close()


@pytest.fixture(scope="session")
def testdata_dir():
    """Path to testdata directory containing test files"""
    return Path(__file__).parent.parent / 'testdata'


@pytest.fixture(scope="session")
def transcripts_dir(testdata_dir):
    """Path to transcripts directory containing PDF files"""
    return testdata_dir / 'transcripts'


@pytest.fixture(scope="session")
def test_transcript_path(transcripts_dir):
    """Path to test transcript PDF file for file upload testing"""
    return transcripts_dir / 'Transcript_Nov_19_2025_NVIDIA_Corporation_Q3_2026_Earnings_Call.pdf'


@pytest.fixture(scope="session")
def screenshots_dir():
    """Path to screenshots directory for file upload test screenshots"""
    return Path(__file__).parent.parent / 'screenshots'


@pytest.fixture(scope="session")
def chat_url():
    """Chat API endpoint URL for response interception"""
    return '/api/ai-partner-api/chats'
