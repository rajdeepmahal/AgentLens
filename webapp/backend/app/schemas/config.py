"""
Configuration Schemas

Pydantic models for test configuration.
"""
from typing import Optional, List
from pydantic import BaseModel, Field


class EnvironmentInfo(BaseModel):
    """Environment configuration info."""
    id: str
    name: str
    base_url: str
    api_url: str
    is_production: bool = False


class LLMModelInfo(BaseModel):
    """LLM model info for judge selection."""
    id: str
    display_name: str
    provider: str
    description: str


class TestConfigCreate(BaseModel):
    """Create/update test configuration."""
    name: str = Field(..., min_length=1, max_length=255)
    
    # Environment
    environment: str = Field(..., pattern="^(local|dev|stage|prod)$")
    base_url: Optional[str] = None  # Only for custom URLs
    api_url: Optional[str] = None
    
    # Q4 Platform credentials
    user_email: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)  # Not stored, used for token fetch
    organization_id: str = Field(..., min_length=1)
    user_id_q4: str = Field(..., min_length=1)
    
    # Organization metadata
    organization_name: Optional[str] = None
    symbol: Optional[str] = None
    exchange: Optional[str] = None
    q4_security_id: Optional[str] = None
    
    # LLM Judge
    llm_model: str = "gpt-4o-mini"
    llm_api_key: str = Field(..., min_length=1)  # Not stored long-term
    
    # QAgent version
    q_agent_version: Optional[str] = "sidecar-v1"
    stream_enabled: bool = False
    
    # Execution settings
    parallel_workers: int = Field(default=3, ge=1, le=10)
    max_retries: int = Field(default=0, ge=0, le=5)
    timeout_seconds: int = Field(default=300, ge=60, le=1800)


class TestConfigResponse(BaseModel):
    """Test configuration response (without sensitive data)."""
    id: str
    name: str
    environment: str
    base_url: Optional[str]
    api_url: Optional[str]
    user_email: Optional[str]
    organization_id: Optional[str]
    organization_name: Optional[str]
    symbol: Optional[str]
    exchange: Optional[str]
    llm_model: str
    q_agent_version: Optional[str]
    stream_enabled: bool
    parallel_workers: int
    max_retries: int
    timeout_seconds: int
    is_default: bool
    created_at: str
    updated_at: str


class AvailableOptionsResponse(BaseModel):
    """Available configuration options."""
    environments: List[EnvironmentInfo]
    llm_models: List[LLMModelInfo]
    q_agent_versions: List[str]
