"""
Q Agent Adapter for E2E Scenario Testing
Wraps the Q Agent API to work with the Scenario framework
"""
import httpx
import scenario
import anyio
from typing import Optional, Dict, Any, List, Tuple, Union
import uuid
import logging
from config.settings import settings
from config.constants import HTTPTimeout
from src.services.auth_manager import AuthManager
from src.adapters.q_agent_parser import QAgentResponseParser
from src.adapters.q_agent_config import QAgentConfig

logger = logging.getLogger(__name__)


class QAgent(scenario.AgentAdapter):
    """
    Q Agent adapter that wraps the QAgent API endpoint.
    
    This adapter makes HTTP calls to the QAgent running in a separate workspace.
    
    Usage:
        # New way (recommended) - using QAgentConfig:
        config = QAgentConfig.from_settings()
        agent = QAgent(config=config)
        
        # Old way (still supported) - using individual parameters:
        agent = QAgent(
            base_url="...",
            organization_id="...",
            user_id="..."
        )
    """
    
    def __init__(
        self,
        config: Optional[QAgentConfig] = None,
        base_url: Optional[str] = None,
        organization_id: Optional[str] = None,
        user_id: Optional[str] = None,
        user_email: Optional[str] = None,
        auth_token: Optional[str] = None,
        organization_metadata: Optional[Dict[str, Any]] = None,
        version: Optional[str] = None,
        chat_id: Optional[str] = None,
        user_metadata: Optional[Dict[str, Any]] = None,
        thinking_steps: bool = True,
        stream: Optional[bool] = None,
        client: Optional[Union[httpx.AsyncClient, httpx.Client]] = None,
    ):
        """
        Initialize QAgent adapter.
        
        Args:
            config: QAgentConfig instance (recommended). If provided, individual
                   parameters are ignored.
            base_url: QAgent API endpoint URL (deprecated, use config)
            organization_id: Organization ID (deprecated, use config)
            user_id: User ID (deprecated, use config)
            user_email: User email (deprecated, use config)
            auth_token: Authentication token (deprecated, use config)
            organization_metadata: Organization metadata dict (deprecated, use config)
            version: Agent version (deprecated, use config)
            chat_id: Chat ID (deprecated, use config)
            user_metadata: User metadata dict (deprecated, use config)
            thinking_steps: Enable thinking steps (deprecated, use config)
            stream: Enable streaming (deprecated, use config)
            client: Shared httpx client (still supported)
        """
        # If config is provided, use it; otherwise fall back to individual parameters
        if config is not None:
            self.base_url = config.base_url
            self.organization_id = config.organization_id
            self.user_id = config.user_id
            self.user_email = config.user_email
            self.auth_token = config.auth_token
            self.version = config.version
            self.chat_id = config.chat_id
            self.thinking_steps = config.thinking_steps
            self.stream = config.stream
            self.organization_metadata = config.organization_metadata
            self.user_metadata = config.user_metadata
        else:
            # Backward compatibility: use individual parameters
            self.base_url = base_url or settings.Q_AGENT_API
            self.organization_id = organization_id or settings.ORGANIZATION_ID
            self.user_id = user_id or settings.USER_ID
            self.user_email = user_email or settings.USER_EMAIL
            self.auth_token = auth_token or settings.ACCESS_TOKEN
            # Version can be None (legacy backend), "sidecar-v1", or "sidecar-v1-memory"
            # Use explicit check to allow None values
            self.version = version if version is not None else settings.Q_AGENT_VERSION
            self.chat_id = chat_id or str(uuid.uuid4())
            self.thinking_steps = thinking_steps
            # Stream can be True or False (default from settings)
            self.stream = stream if stream is not None else settings.IS_STREAM_ENABLED
            self.organization_metadata = organization_metadata or {
                "organizationName": settings.ORGANIZATION_NAME,
                "q4SecurityId": settings.Q4_SECURITY_ID,
                "symbol": settings.SYMBOL,
                "exchange": settings.EXCHANGE
            }
            # Default user metadata with timezone (required by API)
            self.user_metadata = user_metadata or {"timezone": "America/Winnipeg"}

        # Validate version if provided
        if self.version and self.version not in ["sidecar-v1", "sidecar-v1-memory"]:
            logger.warning(
                f"Invalid version '{self.version}'. Valid values are: 'sidecar-v1', 'sidecar-v1-memory', or None. "
                f"Using as-is, but API may reject it."
            )
        
        # Use shared client if provided, otherwise create a new one (backward compatibility)
        self.client = client
        self._own_client = False
        
        if self.client is None:
            self.client = httpx.AsyncClient(timeout=HTTPTimeout.DEFAULT_API)
            self._own_client = True
            
        self.message_history: List[Dict[str, Any]] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._own_client:
            await self.close()

    def _get_is_async(self) -> bool:
        return isinstance(self.client, httpx.AsyncClient)

    async def _post(self, url: str, retry_on_401: bool = True, **kwargs) -> httpx.Response:
        """Execute a POST request with automatic retry on 401."""
        # Ensure latest headers (token might have refreshed)
        kwargs["headers"] = self._build_headers()
        
        if self._get_is_async():
            resp = await self.client.post(url, **kwargs)
        else:
            resp = await anyio.to_thread.run_sync(
                lambda: self.client.post(url, **kwargs)
            )
            
        # Reactive Recovery: If we get a 401, refresh token and retry once
        if resp.status_code == 401 and retry_on_401:
            logger.warning(f"QAgent API returned 401 at {url}. Refreshing token and retrying...")
            AuthManager.refresh_token()
            # Update the local auth_token so the next _build_headers() uses the new one
            self.auth_token = settings.ACCESS_TOKEN
            return await self._post(url, retry_on_401=False, **kwargs)
            
        return resp

    async def _get(self, url: str, retry_on_401: bool = True, **kwargs) -> httpx.Response:
        """Execute a GET request with automatic retry on 401."""
        # Ensure latest headers
        kwargs["headers"] = self._build_headers()

        if self._get_is_async():
            resp = await self.client.get(url, **kwargs)
        else:
            resp = await anyio.to_thread.run_sync(
                lambda: self.client.get(url, **kwargs)
            )

        # Reactive Recovery: If we get a 401, refresh token and retry once
        if resp.status_code == 401 and retry_on_401:
            logger.warning(f"QAgent API returned 401 at {url}. Refreshing token and retrying...")
            AuthManager.refresh_token()
            self.auth_token = settings.ACCESS_TOKEN
            return await self._get(url, retry_on_401=False, **kwargs)

        return resp

    def _build_headers(self) -> Dict[str, str]:
        """
        Build HTTP headers for API requests.
        Centralizes header construction to avoid duplication.
        """
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/plain, */*",
        }

        # Priority: manually provided token > settings.ACCESS_TOKEN
        token = self.auth_token or settings.ACCESS_TOKEN

        # Use Bearer token
        if token and token.startswith("Bearer "):
            headers["Authorization"] = token
        elif token:
            headers["Authorization"] = f"Bearer {token}"

        # Add Q4 headers (may be required even with Bearer token)
        if self.organization_id:
            headers["x-q4-organization"] = self.organization_id
        if self.user_id:
            headers["x-q4-user"] = self.user_id
        if self.user_email:
            headers["x-q4-email"] = self.user_email

        return headers

    def _generate_message_id(self, message: str) -> str:
        """
        Generate message ID in the format: THREAD#<chat_id>#MESSAGE#$<content>
        """
        return f"THREAD#{self.chat_id}#MESSAGE#${message}"

    def _build_user_message(self, message: str, files: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """
        Build a user message object for API requests.
        """
        return {
            "id": self._generate_message_id(message),
            "content": message,
            "files": files or [],
            "role": "user",
            "toolCalls": [],
            "type": "text",
            "metadata": {
                "origin": "chat"
            }
        }

    def _build_base_payload(self, message: str, include_chat_id: bool = False, files: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """
        Build base payload for API requests.

        Args:
            message: User message content
            include_chat_id: Whether to include 'id' field (True for create, False for add)
            files: Optional list of file metadata objects
        """
        payload = {
            "messages": [self._build_user_message(message, files=files)],
            "thinkingSteps": self.thinking_steps,
            "organizationMetadata": self.organization_metadata,
            "userMetadata": self.user_metadata,
            "stream": self.stream
        }

        if include_chat_id:
            payload["id"] = self.chat_id

        # Add version field if specified (enables agent-sidecar backend)
        if self.version:
            payload["version"] = self.version

        return payload

    async def call(self, input: scenario.AgentInput) -> scenario.AgentReturnTypes:
        """
        Call the QAgent API with the user's message
        """
        try:
            # Get the last user message from the conversation
            last_user_message = input.last_new_user_message_str()
            
            # Extract files if present in the last user message
            # This requires the scenario script to pass files in the message content dict
            # FUTURE IMPACT: When langwatch-scenario releases native file support, 
            # align this extraction logic with their official field names (e.g., 'attachments').
            files = None
            if input.messages:
                last_msg = input.messages[-1]
                # Handle different message formats (dict or object)
                if isinstance(last_msg, dict):
                    files = last_msg.get("files")
                elif hasattr(last_msg, "get"):
                    files = last_msg.get("files")
                elif hasattr(last_msg, "__dict__") and "files" in last_msg.__dict__:
                    files = getattr(last_msg, "files")
            
            logger.info(f"Sending message to QAgent: {last_user_message[:100]}...")
            
            # Determine if this is a new chat or continuation
            is_new_chat = len(self.message_history) == 0
            
            if is_new_chat:
                response = await self._create_chat(last_user_message, files=files)
            else:
                response = await self._add_message(last_user_message, files=files)
            
            # Extract AI response using centralized parser
            ai_response = QAgentResponseParser.extract_ai_response(response)

            # Extract content for logging (handle both dict and list returns)
            if isinstance(ai_response, list):
                # If list, first element is the assistant message
                ai_content = ai_response[0].get("content", "") if ai_response else ""
            else:
                # If dict, extract content directly
                ai_content = ai_response.get("content", "")

            # Store message history (backward compatibility - keep as strings)
            self.message_history.append({
                "role": "user",
                "content": last_user_message
            })
            self.message_history.append({
                "role": "ai",
                "content": ai_content
            })

            logger.info(f"Received response from QAgent: {ai_content[:100]}...")

            # Return message dict or list (with tool_calls and tool responses if present)
            # This ensures JudgeAgent sees a valid conversation format
            # and allows state.has_tool_call() to work properly
            return ai_response
            
        except httpx.HTTPStatusError as e:
            error_msg = f"HTTP error {e.response.status_code}: {e.response.text}"
            logger.error(error_msg)
            return f"Error communicating with QAgent: {error_msg}"
        except Exception as e:
            error_msg = f"Unexpected error: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return f"Error: {error_msg}"
    
    async def _create_chat(self, message: str, files: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """
        Create a new chat conversation
        """
        url = f"{self.base_url}/chats"
        headers = self._build_headers()
        payload = self._build_base_payload(message, include_chat_id=True, files=files)

        logger.debug(f"Creating chat with payload: {payload}")
        response = await self._post(url, headers=headers, json=payload)
        response.raise_for_status()
        return response.json()
    
    async def _add_message(self, message: str, files: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """
        Add a message to an existing chat
        """
        url = f"{self.base_url}/chats/{self.chat_id}/messages"
        headers = self._build_headers()
        payload = self._build_base_payload(message, include_chat_id=False, files=files)

        logger.debug(f"Adding message to chat {self.chat_id}")
        response = await self._post(url, headers=headers, json=payload)
        response.raise_for_status()
        return response.json()

    def get_chat_id(self) -> str:
        """Get the current chat ID"""
        return self.chat_id
    
    async def close(self):
        """Clean up resources"""
        if self._get_is_async():
            await self.client.aclose()
        elif hasattr(self.client, "close"):
            self.client.close()
