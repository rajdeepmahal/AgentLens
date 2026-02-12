"""
Application Configuration

Centralized settings management using Pydantic Settings.
"""
from typing import List, Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Application
    APP_NAME: str = "Q-Agent Evaluation Framework"
    DEBUG: bool = False
    
    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    
    # CORS
    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    
    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./webapp_data/qagent_eval.db"
    
    # File Storage
    UPLOAD_DIR: str = "./webapp_data/uploads"
    MAX_UPLOAD_SIZE_MB: int = 10
    
    # Token Management
    TOKEN_CACHE_DURATION_MINUTES: int = 55  # Refresh before typical 1-hour expiry
    
    # Test Execution
    DEFAULT_PARALLEL_WORKERS: int = 3
    DEFAULT_MAX_RETRIES: int = 0
    DEFAULT_TIMEOUT_SECONDS: int = 300
    
    # Redis (for WebSocket pub/sub and Celery)
    REDIS_URL: str = "redis://localhost:6379/0"
    
    # Environment URLs (pre-configured)
    ENV_URLS: dict = {
        "local": {
            "base_url": "http://localhost:3000",
            "api_url": "http://localhost:3000/api/ai-partner-api",
        },
        "dev": {
            "base_url": "https://connect.dev.q4inc.com",
            "api_url": "https://connect.dev.q4inc.com/api/ai-partner-api",
        },
        "stage": {
            "base_url": "https://connect.stage.q4inc.com",
            "api_url": "https://connect.stage.q4inc.com/api/ai-partner-api",
        },
        "prod": {
            "base_url": "https://connect.q4inc.com",
            "api_url": "https://connect.q4inc.com/api/ai-partner-api",
        },
    }
    
    # LLM Models available for judge
    LLM_MODELS: dict = {
        "claude-3-5-haiku-20241022": {
            "provider": "anthropic",
            "display_name": "Claude 3.5 Haiku",
            "description": "Fast and cost-effective",
        },
        "claude-sonnet-4-20250514": {
            "provider": "anthropic",
            "display_name": "Claude Sonnet 4",
            "description": "Balanced quality and speed",
        },
        "gpt-4o-mini": {
            "provider": "openai",
            "display_name": "GPT-4o Mini",
            "description": "Fast and cost-effective",
        },
        "gpt-4o": {
            "provider": "openai",
            "display_name": "GPT-4o",
            "description": "Highest quality judgments",
        },
    }
    
    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
