"""
Q Agent Adapter for E2E Scenario Testing
Wraps the Q Agent API to work with the Scenario framework
"""
import httpx
import scenario
import anyio
import time
from typing import Optional, Dict, Any, List, Union
import logging
from config.settings import settings
from config.constants import HTTPTimeout
from src.adapters.q_agent_parser import QAgentResponseParser
from src.adapters.q_agent_config import QAgentConfig

logger = logging.getLogger(__name__)


class QAgent(scenario.AgentAdapter):
    """
    QAgent adapter that wraps the QAgent API endpoint.

    This adapter makes HTTP calls to the QAgent running in a separate workspace.

    Usage:
        config = QAgentConfig.from_settings()
        agent = QAgent(config=config)

        # With shared client for connection pooling:
        agent = QAgent(config=config, client=shared_client)
    """

    def __init__(
        self,
        config: QAgentConfig,
        client: Optional[Union[httpx.AsyncClient, httpx.Client]] = None,
    ):
        """
        Initialize QAgent adapter.

        Args:
            config: QAgentConfig instance with all configuration values
            client: Optional shared httpx client for connection pooling
        """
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
        self.endpoint_mode = config.endpoint_mode
        self.tool_groups = config.tool_groups

        # Validate version if provided
        if self.version and self.version not in ["sidecar-v1", "sidecar-v1-memory", "sidecar-v2"]:
            logger.warning(
                f"Invalid version '{self.version}'. Valid values are: 'sidecar-v1', 'sidecar-v1-memory', 'sidecar-v2', or None. "
                f"Using as-is, but API may reject it."
            )
        
        # Store shared client if provided; otherwise we create a fresh
        # per-request client in _get_client() to avoid cross-event-loop
        # TCP transport issues (scenario.run() spawns a new loop per call).
        self._shared_client = client
        self._own_client = client is None
        self._client_timeout = HTTPTimeout.DEFAULT_API
            
        # Optional token refresh callback (webapp injects this for 401 retry)
        self._token_refresh_fn = config.token_refresh_fn

        self.message_history: List[Dict[str, Any]] = []
        self.raw_api_responses: List[Dict[str, Any]] = []
        self.raw_api_response: Optional[Dict[str, Any]] = None  # last turn (backward compat)
        self.e2e_latencies: List[float] = []  # per-turn E2E latencies in ms
        self.auth_retry_count: int = 0  # total turns with auth retry

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._own_client:
            await self.close()

    def _get_is_async(self) -> bool:
        if self._shared_client is not None:
            return isinstance(self._shared_client, httpx.AsyncClient)
        return True  # per-request clients are always async

    async def _post(self, url: str, retry_on_401: bool = True, **kwargs) -> tuple[httpx.Response, float, bool]:
        """
        Execute a POST request with automatic retry on 401.

        When no shared client was provided, creates a fresh httpx.AsyncClient
        for each request to avoid TCP transport errors across event loops
        (the scenario framework runs each scenario in a new thread/loop).

        Returns:
            Tuple of (response, e2e_latency_ms, auth_retry_occurred) where:
            - e2e_latency_ms is the latency of the successful request only (milliseconds).
              It does NOT include the time spent on a failed 401 request or token refresh.
            - auth_retry_occurred is True if a 401 was received and a token refresh + retry
              was performed, False otherwise.
        """
        # Ensure latest headers (token might have refreshed)
        kwargs["headers"] = self._build_headers()

        # Capture start time using monotonic clock (immune to system clock changes)
        start_time = time.monotonic()

        if self._shared_client is not None:
            # Shared client provided — use it directly
            if self._get_is_async():
                resp = await self._shared_client.post(url, **kwargs)
            else:
                resp = await anyio.to_thread.run_sync(
                    lambda: self._shared_client.post(url, **kwargs)
                )
        else:
            # No shared client — create a fresh async client per request
            # to avoid stale TCP transports across event loops.
            async with httpx.AsyncClient(timeout=self._client_timeout) as client:
                resp = await client.post(url, **kwargs)

        # Capture end time and calculate latency for this request only
        end_time = time.monotonic()
        e2e_latency_ms = (end_time - start_time) * 1000  # Convert to milliseconds

        # Reactive Recovery: If we get a 401 and a token refresh callback is available, retry once
        if resp.status_code == 401 and retry_on_401 and self._token_refresh_fn:
            logger.warning(f"QAgent API returned 401 at {url}. Refreshing token via callback...")
            new_token = self._token_refresh_fn()
            if new_token:
                self.auth_token = new_token
            retry_resp, retry_latency_ms, _ = await self._post(url, retry_on_401=False, **kwargs)
            return retry_resp, retry_latency_ms, True

        return resp, e2e_latency_ms, False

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
                elif hasattr(last_msg, "__dict__"):
                    files = getattr(last_msg, "files", None)
            
            if files:
                logger.info(f"📎 Attaching {len(files)} file(s) to QAgent request")
            logger.info(f"Sending message to QAgent: {last_user_message[:100]}...")

            # Branch on endpoint_mode: "conversation" uses the /conversation endpoint,
            # "chats" (default) uses the existing /chats create/add flow.
            if self.endpoint_mode == "conversation":
                response, e2e_latency_ms, auth_retry_occurred = await self._send_conversation(last_user_message, files=files)
            else:
                # Determine if this is a new chat or continuation
                is_new_chat = len(self.message_history) == 0

                logger.info(
                    f"[SharedSession] is_new_chat={is_new_chat}, "
                    f"message_history_len={len(self.message_history)}, "
                    f"chat_id={self.chat_id}, adapter_id={id(self)}"
                )

                if is_new_chat:
                    response, e2e_latency_ms, auth_retry_occurred = await self._create_chat(last_user_message, files=files)
                    # Update chat_id from the API response in case the server
                    # assigned a different ID than the one we sent.
                    response_chat_id = response.get("id") or response.get("chatId") or response.get("chat_id")
                    if response_chat_id and response_chat_id != self.chat_id:
                        logger.info(
                            f"[SharedSession] Server returned different chat_id: "
                            f"sent={self.chat_id}, received={response_chat_id}. Updating."
                        )
                        self.chat_id = response_chat_id
                    elif response_chat_id:
                        logger.info(f"[SharedSession] Chat created with id={response_chat_id}")
                    else:
                        logger.warning(f"[SharedSession] No chat_id found in create response keys: {list(response.keys())}")
                else:
                    response, e2e_latency_ms, auth_retry_occurred = await self._add_message(last_user_message, files=files)

            # Store raw response for debugging/analysis
            self.raw_api_responses.append(response)
            self.raw_api_response = response  # last turn shortcut

            # Store E2E latency and auth retry count on the adapter so they
            # can be retrieved even when ScenarioResult.messages comes from
            # the JudgeAgent (which doesn't carry _e2e_latency_ms).
            self.e2e_latencies.append(e2e_latency_ms)
            if auth_retry_occurred:
                self.auth_retry_count += 1

            # Extract AI response using centralized parser
            # Use conversation parser for /conversation endpoint responses
            if self.endpoint_mode == "conversation":
                ai_response = QAgentResponseParser.extract_conversation_response(response)
            else:
                ai_response = QAgentResponseParser.extract_ai_response(response)

            # Extract content for logging (handle both dict and list returns)
            if isinstance(ai_response, list):
                # If list, first element is the assistant message
                ai_content = ai_response[0].get("content", "") if ai_response else ""
            else:
                # If dict, extract content directly
                ai_content = ai_response.get("content", "")

            # Store message history
            self.message_history.append({
                "role": "user",
                "content": last_user_message
            })
            self.message_history.append({
                "role": "ai",
                "content": ai_content
            })

            if auth_retry_occurred:
                logger.warning(f"Received response from QAgent after auth retry: {ai_content[:100]}... (E2E latency: {e2e_latency_ms:.0f}ms, note: latency excludes 401 + token refresh time)")
            else:
                logger.info(f"Received response from QAgent: {ai_content[:100]}... (E2E latency: {e2e_latency_ms:.0f}ms)")

            # Attach raw API response, E2E latency, and auth retry flag to the parsed response
            # for logging. This preserves the complete QAgent response including metadata and timing.
            if isinstance(ai_response, dict):
                ai_response["_raw_qagent_response"] = response
                ai_response["_e2e_latency_ms"] = e2e_latency_ms
                ai_response["_auth_retry_occurred"] = auth_retry_occurred
            elif isinstance(ai_response, list) and ai_response:
                ai_response[0]["_raw_qagent_response"] = response
                ai_response[0]["_e2e_latency_ms"] = e2e_latency_ms
                ai_response[0]["_auth_retry_occurred"] = auth_retry_occurred

            # Return message dict or list (with tool_calls and tool responses if present)
            # This ensures JudgeAgent sees a valid conversation format
            # and allows state.has_tool_call() to work properly
            return ai_response
            
        except httpx.HTTPStatusError as e:
            error_msg = f"HTTP error {e.response.status_code}: {e.response.text}"
            logger.error(error_msg)
            return {
                "role": "assistant",
                "content": f"Error communicating with QAgent: {error_msg}",
                "error": {
                    "type": "http_error",
                    "status": e.response.status_code,
                    "message": error_msg,
                },
            }
        except httpx.ReadTimeout:
            timeout_val = self._client_timeout
            error_msg = f"QAgent request timed out after {timeout_val}s. The prompt may require too many tool calls for the current timeout."
            logger.error(error_msg)
            return {
                "role": "assistant",
                "content": f"Error: {error_msg}",
                "error": {
                    "type": "timeout",
                    "message": error_msg,
                },
            }
        except Exception as e:
            error_msg = f"Unexpected error ({type(e).__name__}): {str(e) or 'no details'}"
            logger.error(error_msg, exc_info=True)
            return {
                "role": "assistant",
                "content": f"Error: {error_msg}",
                "error": {
                    "type": "unexpected_error",
                    "message": error_msg,
                },
            }
    
    async def _create_chat(self, message: str, files: Optional[List[Dict[str, Any]]] = None) -> tuple[Dict[str, Any], float, bool]:
        """
        Create a new chat conversation.

        Returns:
            Tuple of (response_json, e2e_latency_ms, auth_retry_occurred)
        """
        url = f"{self.base_url}/chats"
        payload = self._build_base_payload(message, include_chat_id=True, files=files)

        logger.debug(f"Creating chat with payload: {payload}")
        response, e2e_latency_ms, auth_retry_occurred = await self._post(url, json=payload)
        response.raise_for_status()
        return response.json(), e2e_latency_ms, auth_retry_occurred

    async def _add_message(self, message: str, files: Optional[List[Dict[str, Any]]] = None) -> tuple[Dict[str, Any], float, bool]:
        """
        Add a message to an existing chat.

        Returns:
            Tuple of (response_json, e2e_latency_ms, auth_retry_occurred)
        """
        url = f"{self.base_url}/chats/{self.chat_id}/messages"
        payload = self._build_base_payload(message, include_chat_id=False, files=files)

        logger.debug(f"Adding message to chat {self.chat_id}")
        response, e2e_latency_ms, auth_retry_occurred = await self._post(url, json=payload)
        response.raise_for_status()
        return response.json(), e2e_latency_ms, auth_retry_occurred

    async def _send_conversation(self, message: str, files: Optional[List[Dict[str, Any]]] = None) -> tuple[Dict[str, Any], float, bool]:
        """
        Send a message via the /conversation endpoint (Agent Builder mode).

        Unlike /chats, the /conversation endpoint:
        - Does NOT use chat_id, thinkingSteps, stream, or userMetadata
        - Supports toolGroups for specifying which tool groups the agent can use
        - Returns messages inline (role: "ai" with toolCalls, role: "tool" with toolCallId)

        Returns:
            Tuple of (response_json, e2e_latency_ms, auth_retry_occurred)
        """
        url = f"{self.base_url}/conversation"
        payload = {
            "messages": [{"role": "user", "content": message}],
            "organizationMetadata": self.organization_metadata,
        }

        # Add version if specified
        if self.version:
            payload["version"] = self.version

        # Add tool groups if specified
        if self.tool_groups:
            payload["toolGroups"] = self.tool_groups

        # Add files if present
        if files:
            payload["messages"][0]["files"] = files

        logger.debug(f"Sending conversation request with payload: {payload}")
        response, e2e_latency_ms, auth_retry_occurred = await self._post(url, json=payload)
        response.raise_for_status()
        return response.json(), e2e_latency_ms, auth_retry_occurred

    def get_chat_id(self) -> str:
        """Get the current chat ID"""
        return self.chat_id
    
    async def close(self):
        """Clean up resources"""
        if self._shared_client is not None:
            if self._get_is_async():
                await self._shared_client.aclose()
            elif hasattr(self._shared_client, "close"):
                self._shared_client.close()
