"""
QAgent Configuration

Encapsulates QAgent adapter configuration to eliminate the
14-parameter constructor anti-pattern in QAgentAdapter.
"""
from dataclasses import dataclass, field
from typing import Callable, Dict, Any, Optional
import uuid
from config.settings import settings


@dataclass
class QAgentConfig:
    """
    Configuration for QAgent adapter.
    
    Encapsulates all configuration parameters needed by QAgentAdapter,
    reducing the constructor from 14 parameters to 1.
    
    All parameters have sensible defaults from settings, but can be
    overridden for testing or multi-environment scenarios.
    
    Example:
        # Use defaults from settings
        config = QAgentConfig.from_settings()
        
        # Override specific values
        config = QAgentConfig.from_settings(
            version="sidecar-v1-memory",
            stream=False
        )
        
        # Create custom config
        config = QAgentConfig(
            base_url="http://localhost:4000/api/ai-partner-api",
            organization_id="test-org",
            user_id="test-user"
        )
    """
    
    # API Configuration
    base_url: str
    organization_id: str
    user_id: str
    user_email: str
    auth_token: str
    
    # Agent Configuration
    version: Optional[str] = None  # None, "sidecar-v1", "sidecar-v1-memory", or "sidecar-v2"
    chat_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    thinking_steps: bool = True
    stream: bool = False
    
    # Metadata
    organization_metadata: Dict[str, Any] = field(default_factory=dict)
    user_metadata: Dict[str, Any] = field(default_factory=lambda: {"timezone": "America/Winnipeg"})

    # Optional token refresh callback for environments where the CLI AuthManager
    # is unavailable (e.g. webapp).  Signature: () -> str  (returns new token).
    # When None, the adapter falls back to AuthManager.refresh_token().
    token_refresh_fn: Optional[Callable[[], str]] = field(default=None, repr=False)
    
    @classmethod
    def from_settings(cls, **overrides) -> "QAgentConfig":
        """
        Create config from application settings with optional overrides.
        
        This is the recommended way to create a QAgentConfig in production code.
        Settings are loaded from environment variables via config.settings.
        
        Args:
            **overrides: Any config values to override from settings
        
        Returns:
            QAgentConfig instance with values from settings + overrides
        
        Example:
            # Use all defaults from settings
            config = QAgentConfig.from_settings()
            
            # Override specific values
            config = QAgentConfig.from_settings(
                version="sidecar-v1-memory",
                stream=False,
                thinking_steps=False
            )
        """
        # Base configuration from settings
        base_config = {
            "base_url": settings.Q_AGENT_API,
            "organization_id": settings.ORGANIZATION_ID,
            "user_id": settings.USER_ID,
            "user_email": settings.USER_EMAIL,
            "auth_token": settings.ACCESS_TOKEN,
            "version": settings.Q_AGENT_VERSION,
            "stream": settings.IS_STREAM_ENABLED,
            "organization_metadata": {
                "organizationName": settings.ORGANIZATION_NAME,
                "q4SecurityId": settings.Q4_SECURITY_ID,
                "symbol": settings.SYMBOL,
                "exchange": settings.EXCHANGE
            }
        }
        
        # Apply overrides
        base_config.update(overrides)
        
        return cls(**base_config)
    
    def validate(self) -> None:
        """
        Validate configuration values.
        
        Raises:
            ValueError: If configuration is invalid
        
        Example:
            config = QAgentConfig.from_settings()
            config.validate()  # Raises if invalid
        """
        if not self.base_url:
            raise ValueError("base_url is required")
        
        if not self.organization_id:
            raise ValueError("organization_id is required")
        
        if not self.user_id:
            raise ValueError("user_id is required")
        
        if not self.user_email:
            raise ValueError("user_email is required")
        
        # Validate version if provided
        valid_versions = [None, "sidecar-v1", "sidecar-v1-memory", "sidecar-v2"]
        if self.version not in valid_versions:
            raise ValueError(
                f"Invalid version '{self.version}'. "
                f"Valid values: {', '.join(str(v) for v in valid_versions)}"
            )
    
    def with_overrides(self, **overrides) -> "QAgentConfig":
        """
        Create a new config with specific values overridden.
        
        This is useful for creating test variations without mutating
        the original config.
        
        Args:
            **overrides: Values to override
        
        Returns:
            New QAgentConfig instance with overrides applied
        
        Example:
            base_config = QAgentConfig.from_settings()
            test_config = base_config.with_overrides(
                organization_id="test-org",
                user_id="test-user"
            )
        """
        # Create dict from current config
        current = {
            "base_url": self.base_url,
            "organization_id": self.organization_id,
            "user_id": self.user_id,
            "user_email": self.user_email,
            "auth_token": self.auth_token,
            "version": self.version,
            "chat_id": self.chat_id,
            "thinking_steps": self.thinking_steps,
            "stream": self.stream,
            "organization_metadata": self.organization_metadata.copy(),
            "user_metadata": self.user_metadata.copy(),
            "token_refresh_fn": self.token_refresh_fn,
        }
        
        # Apply overrides
        current.update(overrides)
        
        return QAgentConfig(**current)

