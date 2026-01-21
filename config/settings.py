"""
Configuration settings for QAgent Scenario Tests

Settings are loaded lazily to support pytest's --dev/--stage/--prod flags.
The environment is determined by TEST_ENV, which pytest_configure sets
before settings are first accessed.
"""
import os
import logging
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

# Use a specific logger for settings to ensure early visibility
logger = logging.getLogger("config.settings")


def _get_project_root() -> Path:
    """Get the project root directory."""
    return Path(__file__).parent.parent


def _load_env_file(env: str) -> bool:
    """
    Load environment-specific .env file.
    
    Args:
        env: Environment name (dev, stage, prod)
        
    Returns:
        True if file was loaded, False otherwise
    """
    env_file = _get_project_root() / "environment" / f".env.{env}"
    
    if env_file.exists():
        load_dotenv(env_file, override=True)
        logger.info(f"Loaded environment config from environment/.env.{env}")
        return True
    else:
        logger.warning(f"Environment file not found: {env_file}. Using environment variables only.")
        return False


class Settings:
    """
    Application settings with strict validation.
    
    Settings are loaded lazily - the first access triggers loading from
    environment variables. This allows pytest_configure to set TEST_ENV
    before settings are read.
    
    Use reload() to refresh settings after changing environment variables.
    """
    
    def __init__(self, skip_validation: bool = False):
        """
        Initialize settings from environment variables.
        
        Args:
            skip_validation: If True, skip validation (used for initial lazy load)
        """
        self._loaded = False
        self._skip_validation = skip_validation
        # Load immediately if not skipping validation (backward compatibility)
        if not skip_validation:
            self._load()
    
    def _load(self) -> None:
        """Load all settings from environment variables."""
        # Store environment for error messages
        self.env = os.getenv("TEST_ENV", "dev")
        
        # Load .env file for this environment
        _load_env_file(self.env)
        
        # 1. QAgent API Configuration
        # Read from env, then apply environment-specific fallbacks if empty
        self.Q_AGENT_API = os.getenv("Q_AGENT_API", "").strip()
        if not self.Q_AGENT_API:
            self.Q_AGENT_API = self._get_api_url_fallback()
        
        self.ORGANIZATION_ID = os.getenv("ORGANIZATION_ID", "").strip()
        self.USER_ID = os.getenv("USER_ID", "").strip()
        self.USER_EMAIL = os.getenv("USER_EMAIL", "").strip()
        self.PASSWORD = os.getenv("PASSWORD", "").strip()
        self.ACCESS_TOKEN = os.getenv("ACCESS_TOKEN", "").strip()
        
        # 2. Scenario Framework Configuration (LLM API Keys)
        self.ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
        self.OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
        
        _cache_key = os.getenv("SCENARIO_CACHE_KEY", None)
        self.SCENARIO_CACHE_KEY = None if not _cache_key or (isinstance(_cache_key, str) and _cache_key.strip() == "") else _cache_key
        self.SCENARIO_DEBUG = os.getenv("SCENARIO_DEBUG", "false").lower() == "true"
        self.SCENARIO_MODEL = os.getenv("SCENARIO_MODEL", "gpt-4o-mini")
        
        # 3. Q4 Platform Base URL (for token fetching)
        # Read from env, then apply environment-specific fallbacks if empty
        self.BASE_URL = os.getenv("BASE_URL", "").strip()
        if not self.BASE_URL:
            self.BASE_URL = self._get_base_url_fallback()
        
        # 4. Test Organization Metadata
        self.ORGANIZATION_NAME = os.getenv("ORGANIZATION_NAME", "").strip()
        self.SYMBOL = os.getenv("SYMBOL", "").strip()
        self.EXCHANGE = os.getenv("EXCHANGE", "").strip()
        self.Q4_SECURITY_ID = os.getenv("Q4_SECURITY_ID", "").strip()
        
        # 5. QAgent Version & Streaming
        _version = os.getenv("Q_AGENT_VERSION", "")
        self.Q_AGENT_VERSION = None if not _version or (isinstance(_version, str) and _version.strip() == "") else _version.strip()

        _stream = os.getenv("IS_STREAM_ENABLED", "false")
        self.IS_STREAM_ENABLED = _stream.lower() in ['true', '1', 'yes'] if isinstance(_stream, str) else bool(_stream)

        self._loaded = True
        
        # Validate unless explicitly skipped
        if not self._skip_validation:
            self._validate()
    
    def _get_api_url_fallback(self) -> str:
        """Get environment-specific API URL fallback."""
        if self.env == "prod":
            return "https://connect.q4inc.com/api/ai-partner-api"
        elif self.env == "stage":
            return "https://connect.stage.q4inc.com/api/ai-partner-api"
        else:  # dev (default)
            return "https://connect.dev.q4inc.com/api/ai-partner-api"
    
    def _get_base_url_fallback(self) -> str:
        """Get environment-specific base URL fallback."""
        if self.env == "prod":
            return "https://connect.q4inc.com"
        elif self.env == "stage":
            return "https://connect.stage.q4inc.com"
        else:  # dev (default)
            return "https://connect.dev.q4inc.com"

    def reload(self) -> None:
        """
        Reload all settings from environment variables.
        
        Call this after changing TEST_ENV or other environment variables
        to refresh settings with the new values.
        
        Example:
            os.environ["TEST_ENV"] = "stage"
            settings.reload()  # Now uses stage environment
        """
        logger.info(f"Reloading settings for environment: {os.getenv('TEST_ENV', 'dev')}")
        self._skip_validation = False  # Enable validation on reload
        self._load()

    def _validate(self) -> None:
        """Perform strict validation of critical settings."""
        errors = []
        
        # Critical for Q-Agent interactions
        if not self.ORGANIZATION_ID: errors.append("ORGANIZATION_ID")
        if not self.USER_ID: errors.append("USER_ID")
        if not self.USER_EMAIL: errors.append("USER_EMAIL")
        if not self.PASSWORD: errors.append("PASSWORD")
        
        # Critical for Scenario Framework
        has_any_llm_key = any([
            self.ANTHROPIC_API_KEY,
            self.OPENAI_API_KEY,
        ])

        if not has_any_llm_key:
            errors.append("LLM_API_KEY (either ANTHROPIC_API_KEY or OPENAI_API_KEY required)")

        if errors:
            msg = f"\n\n❌ CRITICAL CONFIGURATION ERROR: Missing required environment variables in environment/.env.{self.env}:\n   - " + "\n   - ".join(errors) + f"\n\nPlease fix your environment/.env.{self.env} file and restart the tests.\n"
            # We raise SystemExit to crash the process immediately without a messy traceback
            raise SystemExit(msg)


# Initialize global settings instance with deferred validation
# Validation happens on first reload() call from pytest_configure
# This allows pytest to set TEST_ENV before settings are validated
settings = Settings(skip_validation=True)
