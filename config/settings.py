"""
Configuration settings for QAgent Scenario Tests

Settings are loaded from environment variables. The webapp sets these
via test_executor._setup_environment() before any shared modules are used.
"""
import os
import logging
from typing import Optional

logger = logging.getLogger("config.settings")


class Settings:
    """
    Application settings loaded from environment variables.

    The webapp sets environment variables before constructing shared modules
    (QAgentConfig, EDSClient, etc.). Settings reads them on first access.
    """

    def __init__(self):
        self._loaded = False

    def _load(self) -> None:
        """Load all settings from environment variables."""
        self.env = os.getenv("TEST_ENV", "dev")

        # 1. QAgent API Configuration
        self.Q_AGENT_API = os.getenv("Q_AGENT_API", "").strip()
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

        # 3. Q4 Platform Base URL
        self.BASE_URL = os.getenv("BASE_URL", "").strip()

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

    def reload(self) -> None:
        """
        Reload all settings from environment variables.

        Call this after changing environment variables (e.g. after
        _setup_environment() sets ACCESS_TOKEN) to pick up new values.
        """
        self._load()

    def __getattr__(self, name: str):
        """Lazy-load settings on first attribute access."""
        if name.startswith("_"):
            raise AttributeError(name)
        if not self._loaded:
            self._load()
        return self.__dict__[name]


# Global settings instance — lazy-loaded on first attribute access
settings = Settings()
