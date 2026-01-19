"""
Pytest hooks for configuration and session management
"""
import os
import logging
import pytest
from pathlib import Path
from dotenv import load_dotenv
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
    else:
        logger.info("No environment flag specified, defaulting to DEV environment")
    
    # Set TEST_ENV for Settings class
    os.environ["TEST_ENV"] = env
    
    # Load environment-specific .env file from environment/ directory
    project_root = Path(__file__).parent.parent.parent.parent
    env_file = project_root / "environment" / f".env.{env}"
    
    if env_file.exists():
        load_dotenv(env_file, override=True)
        logger.info(f"Loaded environment config from environment/.env.{env}")
    else:
        logger.warning(f"Environment file not found: {env_file}. Using environment variables only.")
    
    # Safety net: Set URLs as fallback if not in .env file (prevents regression if .env is missing/incomplete)
    # This ensures correct environment URLs even if .env file doesn't exist or is missing these values
    if not os.getenv("Q_AGENT_API"):
        if env == "prod":
            os.environ["Q_AGENT_API"] = "https://connect.q4inc.com/api/ai-partner-api"
        elif env == "stage":
            os.environ["Q_AGENT_API"] = "https://connect.stage.q4inc.com/api/ai-partner-api"
        else:  # dev (default)
            os.environ["Q_AGENT_API"] = "https://connect.dev.q4inc.com/api/ai-partner-api"
        logger.debug(f"Set Q_AGENT_API fallback for {env} environment")
    
    if not os.getenv("BASE_URL"):
        if env == "prod":
            os.environ["BASE_URL"] = "https://connect.q4inc.com"
        elif env == "stage":
            os.environ["BASE_URL"] = "https://connect.stage.q4inc.com"
        else:  # dev (default)
            os.environ["BASE_URL"] = "https://connect.dev.q4inc.com"
        logger.debug(f"Set BASE_URL fallback for {env} environment")
    
    # Update settings after loading .env and setting environment variables
    settings.Q_AGENT_API = os.getenv("Q_AGENT_API", settings.Q_AGENT_API)
    settings.BASE_URL = os.getenv("BASE_URL", settings.BASE_URL)
    
    # Always show a startup banner in the CLI with resolved environment values
    reporter = config.pluginmanager.getplugin("terminalreporter")
    banner_lines = [
        "=" * 70,
        f"Q-Agent Test Framework: ENV={env}",
        "=" * 70,
    ]
    if reporter:
        reporter.write_line("")
        for line in banner_lines:
            reporter.write_line(line)
        reporter.write_line("")
    else:
        print("\n" + "\n".join(banner_lines) + "\n")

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
