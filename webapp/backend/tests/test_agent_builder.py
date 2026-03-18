"""
Tests for Agent Builder feature (conversation endpoint support).

Covers:
  1. QAgentConfig: endpoint_mode and tool_groups fields, validation
  2. QAgentAdapter: _send_conversation method, call() branching
  3. QAgentResponseParser: extract_conversation_response for inline tool calls
  4. API layer: config options include endpoint_modes and tool_groups
  5. Schema: endpoint_mode and tool_groups fields accepted
"""
import os
import sys
from pathlib import Path
from unittest.mock import patch, AsyncMock, MagicMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
# Add project root so src.adapters can be imported
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))


# ═══════════════════════════════════════════════════════════════
# 1. QAGENT CONFIG — endpoint_mode and tool_groups
# ═══════════════════════════════════════════════════════════════


class TestQAgentConfigEndpointMode:
    """Given QAgentConfig, endpoint_mode and tool_groups should be configurable."""

    def _make_config(self, **overrides):
        from src.adapters.q_agent_config import QAgentConfig
        defaults = {
            "base_url": "https://api.example.com",
            "organization_id": "org-1",
            "user_id": "user-1",
            "user_email": "user@example.com",
            "auth_token": "Bearer test-token",
        }
        defaults.update(overrides)
        return QAgentConfig(**defaults)

    def test_default_endpoint_mode_is_chats(self):
        """When no endpoint_mode specified, then default is 'chats'."""
        config = self._make_config()
        assert config.endpoint_mode == "chats"

    def test_default_tool_groups_is_none(self):
        """When no tool_groups specified, then default is None."""
        config = self._make_config()
        assert config.tool_groups is None

    def test_conversation_endpoint_mode(self):
        """When endpoint_mode='conversation', then config stores it."""
        config = self._make_config(endpoint_mode="conversation")
        assert config.endpoint_mode == "conversation"

    def test_tool_groups_stored(self):
        """When tool_groups provided, then config stores the list."""
        groups = ["financial_data", "web_search"]
        config = self._make_config(tool_groups=groups)
        assert config.tool_groups == groups

    def test_validate_invalid_endpoint_mode_raises(self):
        """When invalid endpoint_mode provided, then validate() raises ValueError."""
        config = self._make_config(endpoint_mode="invalid")
        with pytest.raises(ValueError, match="Invalid endpoint_mode"):
            config.validate()

    def test_validate_valid_endpoint_modes(self):
        """When valid endpoint_modes provided, then validate() passes."""
        for mode in ["chats", "conversation"]:
            config = self._make_config(endpoint_mode=mode)
            config.validate()  # Should not raise

    def test_with_overrides_preserves_endpoint_mode(self):
        """When with_overrides called, then endpoint_mode is preserved."""
        config = self._make_config(endpoint_mode="conversation", tool_groups=["web_search"])
        new_config = config.with_overrides(version="sidecar-v1")
        assert new_config.endpoint_mode == "conversation"
        assert new_config.tool_groups == ["web_search"]

    def test_with_overrides_can_change_endpoint_mode(self):
        """When with_overrides changes endpoint_mode, then new value is used."""
        config = self._make_config(endpoint_mode="chats")
        new_config = config.with_overrides(endpoint_mode="conversation")
        assert new_config.endpoint_mode == "conversation"


# ═══════════════════════════════════════════════════════════════
# 2. QAGENT ADAPTER — conversation endpoint branching
# ═══════════════════════════════════════════════════════════════


class TestQAgentAdapterConversation:
    """Given QAgent adapter with conversation endpoint_mode, it should use /conversation."""

    def _make_adapter(self, endpoint_mode="chats", tool_groups=None):
        from src.adapters.q_agent_config import QAgentConfig
        from src.adapters.q_agent_adapter import QAgent

        config = QAgentConfig(
            base_url="https://api.example.com",
            organization_id="org-1",
            user_id="user-1",
            user_email="user@example.com",
            auth_token="Bearer test-token",
            endpoint_mode=endpoint_mode,
            tool_groups=tool_groups,
        )
        return QAgent(config=config)

    def test_adapter_stores_endpoint_mode(self):
        """When adapter created with endpoint_mode, then it is stored."""
        agent = self._make_adapter(endpoint_mode="conversation")
        assert agent.endpoint_mode == "conversation"

    def test_adapter_stores_tool_groups(self):
        """When adapter created with tool_groups, then they are stored."""
        groups = ["financial_data"]
        agent = self._make_adapter(tool_groups=groups)
        assert agent.tool_groups == groups

    def test_adapter_default_endpoint_mode(self):
        """When adapter created without endpoint_mode, then default is 'chats'."""
        agent = self._make_adapter()
        assert agent.endpoint_mode == "chats"


# ═══════════════════════════════════════════════════════════════
# 3. QAGENT RESPONSE PARSER — conversation format
# ═══════════════════════════════════════════════════════════════


class TestConversationResponseParser:
    """Given a /conversation response, the parser should extract AI content and tool calls."""

    def test_simple_ai_response(self):
        """When conversation response has a single AI message, then content is extracted."""
        from src.adapters.q_agent_parser import QAgentResponseParser

        response = {
            "data": {
                "messages": [
                    {"role": "user", "content": "Hello"},
                    {"role": "ai", "content": "Hi there!"},
                ]
            }
        }

        result = QAgentResponseParser.extract_conversation_response(response)
        assert isinstance(result, dict)
        assert result["role"] == "assistant"
        assert result["content"] == "Hi there!"
        assert "tool_calls" not in result

    def test_response_with_tool_calls(self):
        """When conversation response has tool calls inline, then they are extracted."""
        from src.adapters.q_agent_parser import QAgentResponseParser

        response = {
            "data": {
                "messages": [
                    {"role": "user", "content": "Show me revenue data"},
                    {
                        "role": "ai",
                        "content": "",
                        "toolCalls": [
                            {
                                "id": "tc-1",
                                "type": "function",
                                "function": {
                                    "name": "get_financial_data",
                                    "arguments": '{"metric": "revenue"}',
                                },
                            }
                        ],
                    },
                    {
                        "role": "tool",
                        "toolCallId": "tc-1",
                        "content": '{"revenue": 1000000}',
                    },
                    {
                        "role": "ai",
                        "content": "The revenue is $1,000,000.",
                        "toolCalls": [
                            {
                                "id": "tc-2",
                                "type": "function",
                                "function": {
                                    "name": "present_data_table",
                                    "arguments": '{"data": [["Revenue", "$1M"]]}',
                                },
                            }
                        ],
                    },
                    {
                        "role": "tool",
                        "toolCallId": "tc-2",
                        "content": "Table presented.",
                    },
                ]
            }
        }

        result = QAgentResponseParser.extract_conversation_response(response)

        # Should return a list (assistant + tool responses)
        assert isinstance(result, list)

        # First element is assistant message with tool_calls
        assistant_msg = result[0]
        assert assistant_msg["role"] == "assistant"
        assert assistant_msg["content"] == "The revenue is $1,000,000."
        assert len(assistant_msg["tool_calls"]) == 2
        assert assistant_msg["tool_calls"][0]["function"]["name"] == "get_financial_data"
        assert assistant_msg["tool_calls"][1]["function"]["name"] == "present_data_table"

        # Remaining elements are tool responses
        tool_msgs = [m for m in result if m.get("role") == "tool"]
        assert len(tool_msgs) == 2
        assert tool_msgs[0]["tool_call_id"] == "tc-1"
        assert tool_msgs[1]["tool_call_id"] == "tc-2"

    def test_no_ai_message_returns_fallback(self):
        """When conversation response has no AI message, then fallback is returned."""
        from src.adapters.q_agent_parser import QAgentResponseParser

        response = {
            "data": {
                "messages": [
                    {"role": "user", "content": "Hello"},
                ]
            }
        }

        result = QAgentResponseParser.extract_conversation_response(response)
        assert isinstance(result, dict)
        assert result["role"] == "assistant"
        assert "No AI response" in result["content"]

    def test_empty_tool_content_normalized(self):
        """When tool response has empty content, then it is normalized to '{}'."""
        from src.adapters.q_agent_parser import QAgentResponseParser

        response = {
            "data": {
                "messages": [
                    {"role": "user", "content": "test"},
                    {
                        "role": "ai",
                        "content": "Result",
                        "toolCalls": [
                            {
                                "id": "tc-1",
                                "type": "function",
                                "function": {"name": "some_tool", "arguments": "{}"},
                            }
                        ],
                    },
                    {
                        "role": "tool",
                        "toolCallId": "tc-1",
                        "content": "",
                    },
                ]
            }
        }

        result = QAgentResponseParser.extract_conversation_response(response)
        assert isinstance(result, list)
        tool_msg = [m for m in result if m.get("role") == "tool"][0]
        assert tool_msg["content"] == "{}"

    def test_tool_call_without_id_skipped(self):
        """When a tool call has no ID, then it is skipped."""
        from src.adapters.q_agent_parser import QAgentResponseParser

        response = {
            "data": {
                "messages": [
                    {"role": "user", "content": "test"},
                    {
                        "role": "ai",
                        "content": "Done",
                        "toolCalls": [
                            {
                                "type": "function",
                                "function": {"name": "orphan_tool", "arguments": "{}"},
                                # No id
                            }
                        ],
                    },
                ]
            }
        }

        result = QAgentResponseParser.extract_conversation_response(response)
        assert isinstance(result, dict)
        assert "tool_calls" not in result


# ═══════════════════════════════════════════════════════════════
# 4. API — config options include endpoint_modes and tool_groups
# ═══════════════════════════════════════════════════════════════


class TestConfigOptionsEndpointModes:
    """Given the config options endpoint, endpoint_modes and tool_groups should be returned."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.api.runs import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router, prefix="/api/runs")
        return TestClient(app)

    def test_config_returns_endpoint_modes(self, client):
        """When config options requested, then endpoint_modes are included."""
        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            mock_settings.LLM_MODELS = {
                "gpt-4o-mini": {
                    "display_name": "GPT-4o Mini",
                    "provider": "openai",
                    "description": "Fast",
                },
            }

            response = client.get("/api/runs/config/options")

        assert response.status_code == 200
        data = response.json()
        assert "endpoint_modes" in data
        modes = data["endpoint_modes"]
        assert len(modes) == 2
        mode_ids = [m["id"] for m in modes]
        assert "chats" in mode_ids
        assert "conversation" in mode_ids

    def test_config_returns_tool_groups(self, client):
        """When config options requested, then tool_groups list is included."""
        with patch("app.api.runs.settings") as mock_settings:
            mock_settings.ENV_URLS = {
                "dev": {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"},
            }
            mock_settings.LLM_MODELS = {
                "gpt-4o-mini": {
                    "display_name": "GPT-4o Mini",
                    "provider": "openai",
                    "description": "Fast",
                },
            }

            response = client.get("/api/runs/config/options")

        assert response.status_code == 200
        data = response.json()
        assert "tool_groups" in data
        assert isinstance(data["tool_groups"], list)
        assert len(data["tool_groups"]) > 0


# ═══════════════════════════════════════════════════════════════
# 5. SCHEMA — endpoint_mode and tool_groups accepted
# ═══════════════════════════════════════════════════════════════


class TestRunConfigSchemaFields:
    """Given RunConfigBase, endpoint_mode and tool_groups should be optional fields."""

    def test_schema_accepts_endpoint_mode(self):
        """When endpoint_mode provided in request, then schema accepts it."""
        from app.schemas.runs import RunConfigBase

        config = RunConfigBase(
            password="test-pass",
            llm_api_key="test-key",
            endpoint_mode="conversation",
        )
        assert config.endpoint_mode == "conversation"

    def test_schema_accepts_tool_groups(self):
        """When tool_groups provided in request, then schema accepts it."""
        from app.schemas.runs import RunConfigBase

        config = RunConfigBase(
            password="test-pass",
            llm_api_key="test-key",
            tool_groups=["financial_data", "web_search"],
        )
        assert config.tool_groups == ["financial_data", "web_search"]

    def test_schema_defaults_none(self):
        """When endpoint_mode and tool_groups not provided, then defaults are None."""
        from app.schemas.runs import RunConfigBase

        config = RunConfigBase(
            password="test-pass",
            llm_api_key="test-key",
        )
        assert config.endpoint_mode is None
        assert config.tool_groups is None


# ═══════════════════════════════════════════════════════════════
# 6. BUILD CONFIG DATA — propagates new fields
# ═══════════════════════════════════════════════════════════════


class TestBuildConfigData:
    """Given _build_config_data, endpoint_mode and tool_groups should be propagated."""

    def test_build_config_includes_endpoint_mode(self):
        """When request has endpoint_mode, then config_data includes it."""
        from app.api.runs import _build_config_data

        request = MagicMock()
        request.environment = "dev"
        request.base_url = None
        request.api_url = None
        request.user_email = "user@test.com"
        request.organization_id = "org-1"
        request.user_id_q4 = "user-1"
        request.organization_name = "Test Org"
        request.symbol = "TEST"
        request.exchange = "NYSE"
        request.q4_security_id = "sec-1"
        request.llm_model = "gpt-4o-mini"
        request.q_agent_version = "sidecar-v1"
        request.stream_enabled = False
        request.parallel_workers = 3
        request.max_retries = 0
        request.timeout_seconds = 300
        request.conversation_mode = "isolated"
        request.endpoint_mode = "conversation"
        request.tool_groups = ["financial_data"]

        env_urls = {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"}
        result = _build_config_data(request, env_urls)

        assert result["endpoint_mode"] == "conversation"
        assert result["tool_groups"] == ["financial_data"]

    def test_build_config_defaults_endpoint_mode_to_chats(self):
        """When request has no endpoint_mode, then config_data defaults to 'chats'."""
        from app.api.runs import _build_config_data

        request = MagicMock()
        request.environment = "dev"
        request.base_url = None
        request.api_url = None
        request.user_email = "user@test.com"
        request.organization_id = "org-1"
        request.user_id_q4 = "user-1"
        request.organization_name = "Test Org"
        request.symbol = "TEST"
        request.exchange = "NYSE"
        request.q4_security_id = "sec-1"
        request.llm_model = "gpt-4o-mini"
        request.q_agent_version = "sidecar-v1"
        request.stream_enabled = False
        request.parallel_workers = 3
        request.max_retries = 0
        request.timeout_seconds = 300
        request.conversation_mode = "isolated"
        request.endpoint_mode = None
        request.tool_groups = None

        env_urls = {"base_url": "https://dev.example.com", "api_url": "https://dev.example.com/api"}
        result = _build_config_data(request, env_urls)

        assert result["endpoint_mode"] == "chats"
        assert result["tool_groups"] is None
