"""
Configuration settings for QAgent Scenario Tests
"""
import os
import logging
from dotenv import load_dotenv

# Use a specific logger for settings to ensure early visibility
logger = logging.getLogger("config.settings")

load_dotenv()


class Settings:
    """
    Application settings with strict validation.
    Follows the 'Fail Fast' principle: crashes immediately if required
    environment variables are missing or invalid.
    """
    
    def __init__(self):
        # 1. QAgent API Configuration
        self.Q_AGENT_API = os.getenv("Q_AGENT_API", "https://connect.dev.q4inc.com/api/ai-partner-api")
        self.ORGANIZATION_ID = os.getenv("ORGANIZATION_ID", "").strip()
        self.USER_ID = os.getenv("USER_ID", "").strip()
        self.USER_EMAIL = os.getenv("USER_EMAIL", "").strip()
        self.PASSWORD = os.getenv("PASSWORD", "").strip()
        self.ACCESS_TOKEN = os.getenv("ACCESS_TOKEN", "").strip()
        
        # 2. Scenario Framework Configuration (LLM API Keys)
        self.ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
        self.OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
        self.GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "").strip()
        self.GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
        self.XAI_API_KEY = os.getenv("XAI_API_KEY", "").strip()  # Grok
        self.AZURE_API_KEY = os.getenv("AZURE_API_KEY", "").strip()  # Azure OpenAI
        self.AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID", "").strip()  # AWS Bedrock
        self.OLLAMA_API_BASE = os.getenv("OLLAMA_API_BASE", "").strip()  # Ollama (local)
        
        _cache_key = os.getenv("SCENARIO_CACHE_KEY", None)
        self.SCENARIO_CACHE_KEY = None if not _cache_key or (isinstance(_cache_key, str) and _cache_key.strip() == "") else _cache_key
        self.SCENARIO_DEBUG = os.getenv("SCENARIO_DEBUG", "false").lower() == "true"
        self.SCENARIO_MODEL = os.getenv("SCENARIO_MODEL", "gpt-4o-mini")
        
        # 3. Q4 Platform Base URL (for token fetching)
        self.BASE_URL = os.getenv("BASE_URL", "https://connect.dev.q4inc.com")
        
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

        # 6. Validate Required Fields (Brutal Fail-Fast)
        self._validate()

    def _validate(self):
        """Perform strict validation of critical settings."""
        errors = []
        
        # Critical for Q-Agent interactions
        if not self.ORGANIZATION_ID: errors.append("ORGANIZATION_ID")
        if not self.USER_ID: errors.append("USER_ID")
        if not self.USER_EMAIL: errors.append("USER_EMAIL")
        if not self.PASSWORD: errors.append("PASSWORD")
        
        # Critical for Scenario Framework (unless using Ollama which is local)
        is_using_ollama = self.SCENARIO_MODEL.startswith("ollama/")
        has_any_llm_key = any([
            self.ANTHROPIC_API_KEY,
            self.OPENAI_API_KEY,
            self.GOOGLE_API_KEY,
            self.GEMINI_API_KEY,
            self.XAI_API_KEY,
            self.AZURE_API_KEY,
            self.AWS_ACCESS_KEY_ID,
        ])

        if not is_using_ollama and not has_any_llm_key:
            errors.append("LLM_API_KEY (Anthropic, OpenAI, Google, Grok, Azure, or AWS) - or use SCENARIO_MODEL=ollama/...")

        if errors:
            msg = f"\n\n❌ CRITICAL CONFIGURATION ERROR: Missing required environment variables in .env:\n   - " + "\n   - ".join(errors) + "\n\nPlease fix your .env file and restart the tests.\n"
            # We raise SystemExit to crash the process immediately without a messy traceback
            raise SystemExit(msg)


# Initialize global settings instance
settings = Settings()
