"""
Pytest hooks for configuration and session management
"""
import os
import logging
import pytest
from config.settings import settings

logger = logging.getLogger(__name__)


def pytest_addoption(parser):
    """Add custom command-line options"""
    parser.addoption(
        "--dev",
        action="store_true",
        default=False,
        help="Use dev environment"
    )
    parser.addoption(
        "--stage",
        action="store_true",
        default=False,
        help="Use stage environment"
    )
    parser.addoption(
        "--prod",
        action="store_true",
        default=False,
        help="Use production environment"
    )
    parser.addoption(
        "--q-version",
        action="store",
        default=None,
        help="QAgent version (sidecar-v1-memory, sidecar-v1, legacy, or None)"
    )
    parser.addoption(
        "--stream",
        action="store",
        default=None,
        help="Enable streaming responses (true/false)"
    )
    parser.addoption(
        "--show-browser",
        action="store_true",
        default=False,
        help="Show browser window during tests (non-headless mode)"
    )


def pytest_configure(config):
    """Configure environment settings and logging before tests run"""
    # Set environment based on flags
    if config.getoption("--dev"):
        os.environ["Q_AGENT_API"] = "https://connect.dev.q4inc.com/api/ai-partner-api"
        os.environ["BASE_URL"] = "https://connect.dev.q4inc.com"
        logger.info("Using DEV environment")
    elif config.getoption("--stage"):
        os.environ["Q_AGENT_API"] = "https://connect.stage.q4inc.com/api/ai-partner-api"
        os.environ["BASE_URL"] = "https://connect.stage.q4inc.com"
        logger.info("Using STAGE environment")
    elif config.getoption("--prod"):
        os.environ["Q_AGENT_API"] = "https://connect.q4inc.com/api/ai-partner-api"
        os.environ["BASE_URL"] = "https://connect.q4inc.com"
        logger.info("Using PRODUCTION environment")
    
    # Update settings after setting environment variable
    settings.Q_AGENT_API = os.getenv("Q_AGENT_API", settings.Q_AGENT_API)
    settings.BASE_URL = os.getenv("BASE_URL", settings.BASE_URL)

    # Handle --q-version flag
    q_version = config.getoption("--q-version")
    if q_version is not None:
        if q_version.lower() == "legacy":
            os.environ["Q_AGENT_VERSION"] = ""
            settings.Q_AGENT_VERSION = None
            logger.info("Using QAgent version: legacy")
        else:
            os.environ["Q_AGENT_VERSION"] = q_version
            settings.Q_AGENT_VERSION = q_version
            logger.info(f"Using QAgent version: {q_version}")

    # Handle --stream flag
    stream = config.getoption("--stream")
    if stream is not None:
        stream_bool = stream.lower() in ['true', '1', 'yes']
        os.environ["IS_STREAM_ENABLED"] = str(stream_bool)
        settings.IS_STREAM_ENABLED = stream_bool
        logger.info(f"Using stream mode: {stream_bool}")

    # Set API keys in environment for Scenario framework
    if settings.ANTHROPIC_API_KEY:
        os.environ["ANTHROPIC_API_KEY"] = settings.ANTHROPIC_API_KEY
    if settings.OPENAI_API_KEY:
        os.environ["OPENAI_API_KEY"] = settings.OPENAI_API_KEY
    if settings.GOOGLE_API_KEY:
        os.environ["GOOGLE_API_KEY"] = settings.GOOGLE_API_KEY
    if settings.GEMINI_API_KEY:
        os.environ["GEMINI_API_KEY"] = settings.GEMINI_API_KEY

    # Apply logging filter
    from .logging_filters import LangWatch401Filter
    logging.getLogger("scenario._events.event_reporter").addFilter(LangWatch401Filter())


def pytest_sessionstart(session):
    """Validate critical configuration before tests run"""
    errors = []
    warnings = []

    # Check API keys
    if not any([settings.ANTHROPIC_API_KEY, settings.OPENAI_API_KEY, 
                settings.GOOGLE_API_KEY, settings.GEMINI_API_KEY]):
        errors.append("❌ No LLM API key found")

    # Check QAgent config
    if not settings.ORGANIZATION_ID or not settings.ORGANIZATION_ID.strip():
        errors.append("❌ ORGANIZATION_ID is empty")
    elif "test-" in settings.ORGANIZATION_ID:
        warnings.append(f"⚠️  Using test ORGANIZATION_ID: {settings.ORGANIZATION_ID}")

    if not settings.USER_ID or not settings.USER_ID.strip():
        errors.append("❌ USER_ID is empty")
    elif "test-" in settings.USER_ID:
        warnings.append(f"⚠️  Using test USER_ID: {settings.USER_ID}")

    if not settings.USER_EMAIL or not settings.USER_EMAIL.strip():
        errors.append("❌ USER_EMAIL is empty")
    elif "test" in settings.USER_EMAIL.lower():
        warnings.append(f"⚠️  Using test USER_EMAIL: {settings.USER_EMAIL}")

    # Print errors
    if errors:
        print("\n" + "="*70)
        print("❌ CONFIGURATION ERRORS")
        print("="*70)
        for err in errors:
            print(err)
        print("="*70)
        print("\n💡 Fix these errors in your .env file before running tests.\n")
        pytest.exit("Configuration validation failed", returncode=1)

    # Print warnings
    if warnings:
        print("\n" + "="*70)
        print("⚠️  CONFIGURATION WARNINGS")
        print("="*70)
        for warn in warnings:
            print(warn)
        print("="*70 + "\n")

