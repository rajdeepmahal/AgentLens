"""
Configuration settings for Q Chatbot Scenario Tests
"""
import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Application settings"""
    
    # Q Chatbot API Configuration
    Q_CHATBOT_URL = os.getenv("Q_CHATBOT_URL", "https://connect.dev.q4inc.com")
    Q_CHATBOT_ORG_ID = os.getenv("Q_CHATBOT_ORG_ID", "test-org-id")
    Q_CHATBOT_USER_ID = os.getenv("Q_CHATBOT_USER_ID", "test-user-id")
    Q_CHATBOT_USER_EMAIL = os.getenv("Q_CHATBOT_USER_EMAIL", "test@example.com")
    Q_CHATBOT_AUTH_TOKEN = os.getenv("Q_CHATBOT_AUTH_TOKEN", "test-token")
    
    # Scenario Framework Configuration
    # Uses Anthropic Claude models or OpenAI models via litellm
    # Model format: claude-{version}-{model}-{date} (e.g., "claude-3-7-sonnet-20250219")
    # Or OpenAI format: gpt-{version} (e.g., "gpt-4o-mini", "gpt-4")
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
    
    # Set to None to disable caching, or provide a cache key for deterministic runs
    # Empty string or None = disabled
    _cache_key = os.getenv("SCENARIO_CACHE_KEY", None)
    SCENARIO_CACHE_KEY = None if not _cache_key or (isinstance(_cache_key, str) and _cache_key.strip() == "") else _cache_key
    SCENARIO_DEBUG = os.getenv("SCENARIO_DEBUG", "false").lower() == "true"
    SCENARIO_MODEL = os.getenv("SCENARIO_MODEL", "claude-3-7-sonnet-20250219")
    
    # Test Organization Metadata
    TEST_ORG_NAME = os.getenv("TEST_ORG_NAME", "Test Organization")
    TEST_SYMBOL = os.getenv("TEST_SYMBOL", "TEST")
    TEST_EXCHANGE = os.getenv("TEST_EXCHANGE", "XNAS")
    TEST_Q4_SECURITY_ID = os.getenv("TEST_Q4_SECURITY_ID", "test-security-id")
    
    # Q Chatbot Version (optional)
    # Set to "sidecar-v1" or "sidecar-v1-memory" to use agent-sidecar backend
    # Set to empty string or None to use legacy platform-ai-ecs backend
    # Valid values: "sidecar-v1" (no memory), "sidecar-v1-memory" (with memory), or None/empty (legacy)
    _version = os.getenv("Q_CHATBOT_VERSION", "sidecar-v1-memory")
    Q_CHATBOT_VERSION = None if not _version or (isinstance(_version, str) and _version.strip() == "") else _version.strip()

    # Q Chatbot Streaming (optional)
    # Set to "true" or "false" to enable/disable streaming responses
    # Default: False (non-streaming responses)
    _stream = os.getenv("Q_CHATBOT_STREAM", "false")
    Q_CHATBOT_STREAM = _stream.lower() in ['true', '1', 'yes'] if isinstance(_stream, str) else bool(_stream)
    
    @classmethod
    def validate(cls) -> None:
        """Validate required settings"""
        if not cls.ANTHROPIC_API_KEY and not cls.OPENAI_API_KEY:
            raise ValueError("Either ANTHROPIC_API_KEY or OPENAI_API_KEY is required")
        if not cls.Q_CHATBOT_URL:
            raise ValueError("Q_CHATBOT_URL is required")


settings = Settings()