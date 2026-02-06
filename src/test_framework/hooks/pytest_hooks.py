"""
Pytest hooks for configuration and session management
"""
import os
import logging
import pytest
from config.settings import settings
from src.test_helpers.scenario_logger import _default_output_dir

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
        "--feature",
        action="store_true",
        default=False,
        help="Use feature environment (loads environment/.env.feature)"
    )
    parser.addoption(
        "--feature-url",
        action="store",
        default=None,
        help="Feature environment URL (e.g., https://sbr-2664.connect.dev.q4inc.com). Sets both BASE_URL and Q_AGENT_API automatically."
    )
    parser.addoption(
        "--url",
        action="store",
        default=None,
        help="Alias for --feature-url. Feature environment URL (e.g., https://sbr-2664.connect.dev.q4inc.com)."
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


def pytest_configure(config):
    """Configure environment settings and logging before tests run"""
    # Determine environment (default to 'dev' if no flag is passed)
    env = "dev"  # default
    if config.getoption("--dev"):
        env = "dev"
        logger.info("Using DEV environment")
    elif config.getoption("--stage"):
        env = "stage"
        logger.info("Using STAGE environment")
    elif config.getoption("--prod"):
        env = "prod"
        logger.info("Using PRODUCTION environment")
    elif config.getoption("--feature"):
        env = "feature"
        logger.info("Using FEATURE environment")
    else:
        logger.info("No environment flag specified, defaulting to DEV environment")
    
    # Set TEST_ENV BEFORE reloading settings
    # This is critical - settings.reload() reads TEST_ENV to determine which .env file to load
    os.environ["TEST_ENV"] = env
    
    # NOW reload settings - this reads TEST_ENV and loads the correct .env file
    # Settings class applies environment-specific URL fallbacks internally
    # This is the key fix: settings are loaded AFTER environment is configured
    settings.reload()
    
    # Handle --feature-url or --url flag (set env vars AFTER reload to override .env file)
    feature_url = config.getoption("--feature-url") or config.getoption("--url")
    if feature_url is not None:
        # Clean up the URL (remove trailing slashes and common suffixes)
        base_url = feature_url.rstrip('/')
        
        # Remove common suffixes to get the base domain
        # Order matters: check longer suffixes first
        suffixes_to_strip = [
            '/api/ai-partner-api/chats',  # Full API path with endpoint
            '/api/ai-partner-api',         # API base path
            '/chats',                       # Just the endpoint
            '/home',                        # Frontend home page
        ]
        
        for suffix in suffixes_to_strip:
            if base_url.endswith(suffix):
                base_url = base_url[:-len(suffix)]
                break  # Only strip one suffix
        
        # Override settings directly (after .env file is loaded)
        settings.BASE_URL = base_url
        settings.Q_AGENT_API = f"{base_url}/api/ai-partner-api"
    
    # Handle --q-version flag (override settings after reload)
    q_version = config.getoption("--q-version")
    if q_version is not None:
        if q_version.lower() == "legacy":
            settings.Q_AGENT_VERSION = None
            logger.info("Using QAgent version: legacy")
        else:
            settings.Q_AGENT_VERSION = q_version
            logger.info(f"Using QAgent version: {q_version}")

    # Handle --stream flag (override settings after reload)
    stream = config.getoption("--stream")
    if stream is not None:
        stream_bool = stream.lower() in ['true', '1', 'yes']
        settings.IS_STREAM_ENABLED = stream_bool
        logger.info(f"Using stream mode: {stream_bool}")
    
    # Always show a startup banner in the CLI with resolved environment values
    reporter = config.pluginmanager.getplugin("terminalreporter")
    banner_lines = [
        "=" * 70,
        f"Q-Agent Evaluation Framework: ENV={env}",
        "=" * 70,
    ]
    
    # Add feature URL info if present
    if feature_url is not None:
        banner_lines.extend([
            f"🔧 Feature Environment:",
            f"   BASE_URL: {settings.BASE_URL}",
            f"   Q_AGENT_API: {settings.Q_AGENT_API}",
            "=" * 70,
        ])
    
    if reporter:
        reporter.write_line("")
        for line in banner_lines:
            reporter.write_line(line)
        reporter.write_line("")
    else:
        print("\n" + "\n".join(banner_lines) + "\n")

    # Set API keys in environment for Scenario framework (after reload)
    if settings.ANTHROPIC_API_KEY:
        os.environ["ANTHROPIC_API_KEY"] = settings.ANTHROPIC_API_KEY
    if settings.OPENAI_API_KEY:
        os.environ["OPENAI_API_KEY"] = settings.OPENAI_API_KEY

    # Apply logging filter
    from .logging_filters import LangWatch401Filter
    logging.getLogger("scenario._events.event_reporter").addFilter(LangWatch401Filter())


def pytest_sessionstart(session):
    """Clear prior worker JSONL logs at session start (master only)."""
    if os.getenv("PYTEST_XDIST_WORKER"):
        return
    output_dir = _default_output_dir()
    if not output_dir.exists():
        return
    for path in output_dir.glob("scenario-results*.jsonl"):
        try:
            path.unlink()
        except Exception as exc:
            logger.warning(f"Failed to remove old scenario log {path}: {exc}")


def pytest_sessionfinish(session, exitstatus):
    """No-op: merge is handled by the TestRail reporter hook."""
    return
