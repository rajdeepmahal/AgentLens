"""
Configuration settings for QAgent Scenario Tests
"""
import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Application settings"""
    
    # QAgent API Configuration
    Q_AGENT_URL = os.getenv("Q_AGENT_URL", os.getenv("Q_CHATBOT_URL", "https://connect.dev.q4inc.com"))
    Q_AGENT_ORG_ID = os.getenv("Q_AGENT_ORG_ID", os.getenv("Q_CHATBOT_ORG_ID", "test-org-id"))
    Q_AGENT_USER_ID = os.getenv("Q_AGENT_USER_ID", os.getenv("Q_CHATBOT_USER_ID", "test-user-id"))
    Q_AGENT_USER_EMAIL = os.getenv("Q_AGENT_USER_EMAIL", os.getenv("Q_CHATBOT_USER_EMAIL", "test@example.com"))
    Q_AGENT_AUTH_TOKEN = os.getenv("Q_AGENT_AUTH_TOKEN", os.getenv("Q_CHATBOT_AUTH_TOKEN", "test-token"))
    
    # Backward compatibility aliases (deprecated - use Q_AGENT_* instead)
    Q_CHATBOT_URL = Q_AGENT_URL
    Q_CHATBOT_ORG_ID = Q_AGENT_ORG_ID
    Q_CHATBOT_USER_ID = Q_AGENT_USER_ID
    Q_CHATBOT_USER_EMAIL = Q_AGENT_USER_EMAIL
    Q_CHATBOT_AUTH_TOKEN = Q_AGENT_AUTH_TOKEN
    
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
    
    # Test Organization Metadata
    TEST_ORG_NAME = os.getenv("TEST_ORG_NAME", "Test Organization")
    TEST_SYMBOL = os.getenv("TEST_SYMBOL", "TEST")
    TEST_EXCHANGE = os.getenv("TEST_EXCHANGE", "XNAS")
    TEST_Q4_SECURITY_ID = os.getenv("TEST_Q4_SECURITY_ID", "test-security-id")
    
    # QAgent Version (optional)
    # Set to "sidecar-v1" or "sidecar-v1-memory" to use agent-sidecar backend
    # Set to empty string or None to use legacy platform-ai-ecs backend
    # Valid values: "sidecar-v1" (no memory), "sidecar-v1-memory" (with memory), or None/empty (legacy)
    _version = os.getenv("Q_AGENT_VERSION", os.getenv("Q_CHATBOT_VERSION", "sidecar-v1-memory"))
    Q_AGENT_VERSION = None if not _version or (isinstance(_version, str) and _version.strip() == "") else _version.strip()
    Q_CHATBOT_VERSION = Q_AGENT_VERSION  # Backward compatibility

    # QAgent Streaming (optional)
    # Set to "true" or "false" to enable/disable streaming responses
    # Default: False (non-streaming responses)
    _stream = os.getenv("Q_AGENT_STREAM", os.getenv("Q_CHATBOT_STREAM", "false"))
    Q_AGENT_STREAM = _stream.lower() in ['true', '1', 'yes'] if isinstance(_stream, str) else bool(_stream)
    Q_CHATBOT_STREAM = Q_AGENT_STREAM  # Backward compatibility


settings = Settings()