"""
Configuration settings for QAgent Scenario Tests
"""
import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Application settings"""
    
    # QAgent API Configuration
    Q_AGENT_API = os.getenv("Q_AGENT_API", "https://connect.dev.q4inc.com/api/ai-partner-api")
    ORGANIZATION_ID = os.getenv("ORGANIZATION_ID", "test-org-id")
    USER_ID = os.getenv("USER_ID", "test-user-id")
    USER_EMAIL = os.getenv("USER_EMAIL", "test@example.com")
    ACCESS_TOKEN = os.getenv("ACCESS_TOKEN", "test-token")
    
    # Scenario Framework Configuration
    # Supports multiple LLM providers via litellm
    # litellm automatically detects which API key to use based on model name

    # Anthropic Claude
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

    # OpenAI GPT
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

    # Google Gemini
    GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")  # Alternative name
    
    # Set to None to disable caching, or provide a cache key for deterministic runs
    # Empty string or None = disabled
    _cache_key = os.getenv("SCENARIO_CACHE_KEY", None)
    SCENARIO_CACHE_KEY = None if not _cache_key or (isinstance(_cache_key, str) and _cache_key.strip() == "") else _cache_key
    SCENARIO_DEBUG = os.getenv("SCENARIO_DEBUG", "false").lower() == "true"
    SCENARIO_MODEL = os.getenv("SCENARIO_MODEL", "claude-3-7-sonnet-20250219")
    
    # Q4 Platform Base URL (for token fetching)
    BASE_URL = os.getenv("BASE_URL", "https://connect.dev.q4inc.com")
    
    # Password for Q4 Platform authentication
    PASSWORD = os.getenv("PASSWORD", "")
    
    # Test Organization Metadata
    ORGANIZATION_NAME = os.getenv("ORGANIZATION_NAME", "Test Organization")
    SYMBOL = os.getenv("SYMBOL", "TEST")
    EXCHANGE = os.getenv("EXCHANGE", "XNAS")
    Q4_SECURITY_ID = os.getenv("Q4_SECURITY_ID", "test-security-id")
    
    # QAgent Version (optional)
    # Defaults to legacy (no version field in payload) unless explicitly set
    # Set to "sidecar-v1" or "sidecar-v1-memory" to use agent-sidecar backend
    # Set to empty string or None (or omit from .env) to use legacy platform-ai-ecs backend
    # Valid values: "sidecar-v1" (no memory), "sidecar-v1-memory" (with memory), or None/empty (legacy)
    _version = os.getenv("Q_AGENT_VERSION", "")  # Default to empty string = legacy
    Q_AGENT_VERSION = None if not _version or (isinstance(_version, str) and _version.strip() == "") else _version.strip()

    # QAgent Streaming (optional)
    # Set to "true" or "false" to enable/disable streaming responses
    # Default: False (non-streaming responses)
    _stream = os.getenv("IS_STREAM_ENABLED", "false")
    IS_STREAM_ENABLED = _stream.lower() in ['true', '1', 'yes'] if isinstance(_stream, str) else bool(_stream)


settings = Settings()