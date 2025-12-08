"""
Q Agent Adapter for E2E Scenario Testing
Wraps the Q Agent API to work with the Scenario framework
"""
import httpx
import scenario
from typing import Optional, Dict, Any, List, Tuple, Union
import uuid
import logging
from config.settings import settings

logger = logging.getLogger(__name__)


class QAgent(scenario.AgentAdapter):
    """
    Q Agent adapter that wraps the Q Chatbot API endpoint
    This adapter makes HTTP calls to the Q Chatbot running in a separate workspace
    """
    
    def __init__(
        self,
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
    ):
        self.base_url = base_url or settings.Q_CHATBOT_URL
        self.organization_id = organization_id or settings.Q_CHATBOT_ORG_ID
        self.user_id = user_id or settings.Q_CHATBOT_USER_ID
        self.user_email = user_email or settings.Q_CHATBOT_USER_EMAIL
        self.auth_token = auth_token or settings.Q_CHATBOT_AUTH_TOKEN
        # Version can be None (legacy backend), "sidecar-v1", or "sidecar-v1-memory"
        # Use explicit check to allow None values
        self.version = version if version is not None else settings.Q_CHATBOT_VERSION

        # Validate version if provided
        if self.version and self.version not in ["sidecar-v1", "sidecar-v1-memory"]:
            logger.warning(
                f"Invalid version '{self.version}'. Valid values are: 'sidecar-v1', 'sidecar-v1-memory', or None. "
                f"Using as-is, but API may reject it."
            )
        self.chat_id = chat_id or str(uuid.uuid4())
        self.thinking_steps = thinking_steps
        # Stream can be True or False (default from settings)
        self.stream = stream if stream is not None else settings.Q_CHATBOT_STREAM
        self.organization_metadata = organization_metadata or {
            "organizationName": settings.TEST_ORG_NAME,
            "q4SecurityId": settings.TEST_Q4_SECURITY_ID,
            "symbol": settings.TEST_SYMBOL,
            "exchange": settings.TEST_EXCHANGE
        }
        # Default user metadata with timezone (required by API)
        self.user_metadata = user_metadata or {"timezone": "America/Winnipeg"}
        self.client = httpx.AsyncClient(timeout=120.0)  # Longer timeout for API calls
        self.message_history: List[Dict[str, Any]] = []
    
    async def call(self, input: scenario.AgentInput) -> scenario.AgentReturnTypes:
        """
        Call the Q Chatbot API with the user's message
        """
        try:
            # Get the last user message from the conversation
            last_user_message = input.last_new_user_message_str()
            
            logger.info(f"Sending message to Q Chatbot: {last_user_message[:100]}...")
            
            # Determine if this is a new chat or continuation
            is_new_chat = len(self.message_history) == 0
            
            if is_new_chat:
                response = await self._create_chat(last_user_message)
            else:
                response = await self._add_message(last_user_message)
            
            # Extract AI response message (can return dict or list with tool responses)
            ai_response = self._extract_ai_response(response)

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

            logger.info(f"Received response from Q Chatbot: {ai_content[:100]}...")

            # Return message dict or list (with tool_calls and tool responses if present)
            # This ensures JudgeAgent sees a valid conversation format
            # and allows state.has_tool_call() to work properly
            return ai_response
            
        except httpx.HTTPStatusError as e:
            error_msg = f"HTTP error {e.response.status_code}: {e.response.text}"
            logger.error(error_msg)
            return f"Error communicating with Q Chatbot: {error_msg}"
        except Exception as e:
            error_msg = f"Unexpected error: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return f"Error: {error_msg}"
    
    async def _create_chat(self, message: str) -> Dict[str, Any]:
        """
        Create a new chat conversation
        """
        url = f"{self.base_url}/chats"
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/plain, */*",
        }
        
        # Use Bearer token if auth_token is provided, otherwise use header-based auth
        if self.auth_token and self.auth_token.startswith("Bearer "):
            headers["Authorization"] = self.auth_token
        elif self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"
        
        # Add Q4 headers (these may be required even with Bearer token)
        if self.organization_id:
            headers["x-q4-organization"] = self.organization_id
        if self.user_id:
            headers["x-q4-user"] = self.user_id
        if self.user_email:
            headers["x-q4-email"] = self.user_email
        
        # Generate message ID in the format: THREAD#<chat_id>#MESSAGE#$<content>
        message_id = f"THREAD#{self.chat_id}#MESSAGE#${message}"
        
        payload = {
            "id": self.chat_id,
            "messages": [
                {
                    "id": message_id,
                    "content": message,
                    "files": [],
                    "role": "user",
                    "toolCalls": [],
                    "type": "text",
                    "metadata": {
                        "origin": "chat"
                    }
                }
            ],
            "thinkingSteps": self.thinking_steps,
            "organizationMetadata": self.organization_metadata,
            "userMetadata": self.user_metadata,
            "stream": self.stream
        }
        
        # Add version field if specified (optional - enables agent-sidecar backend)
        # If version is None or empty, payload won't include version (uses legacy platform-ai-ecs backend)
        if self.version:
            payload["version"] = self.version
        
        logger.debug(f"Creating chat with payload: {payload}")
        response = await self.client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        return response.json()
    
    async def _add_message(self, message: str) -> Dict[str, Any]:
        """
        Add a message to an existing chat
        """
        url = f"{self.base_url}/chats/{self.chat_id}/messages"
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/plain, */*",
        }
        
        # Use Bearer token if auth_token is provided, otherwise use header-based auth
        if self.auth_token and self.auth_token.startswith("Bearer "):
            headers["Authorization"] = self.auth_token
        elif self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"
        
        # Add Q4 headers (these may be required even with Bearer token)
        if self.organization_id:
            headers["x-q4-organization"] = self.organization_id
        if self.user_id:
            headers["x-q4-user"] = self.user_id
        if self.user_email:
            headers["x-q4-email"] = self.user_email
        
        # Generate message ID in the format: THREAD#<chat_id>#MESSAGE#$<content>
        message_id = f"THREAD#{self.chat_id}#MESSAGE#${message}"
        
        payload = {
            "messages": [
                {
                    "id": message_id,
                    "content": message,
                    "files": [],
                    "role": "user",
                    "toolCalls": [],
                    "type": "text",
                    "metadata": {
                        "origin": "chat"
                    }
                }
            ],
            "thinkingSteps": self.thinking_steps,
            "organizationMetadata": self.organization_metadata,
            "userMetadata": self.user_metadata,
            "stream": self.stream
        }
        
        # Add version field if specified (optional - enables agent-sidecar backend)
        # If version is None or empty, payload won't include version (uses legacy platform-ai-ecs backend)
        if self.version:
            payload["version"] = self.version
        
        logger.debug(f"Adding message to chat {self.chat_id}")
        response = await self.client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        return response.json()

    def _extract_tool_calls_from_history(self, tool_call_history: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Extract and convert tool calls AND tool responses from Q Chatbot's toolCallHistory to standard message format.

        Q Chatbot format (in toolCallHistory[]):
        - AI entries with tool calls:
        {
            "role": "ai",
            "toolCalls": [{
                "id": "toolu_bdrk_01MEE...",
                "type": "function",
                "function": {
                    "name": "search_securities",
                    "arguments": "{...}"
                }
            }]
        }
        - Tool response entries:
        {
            "role": "tool",
            "content": "...",
            "toolCallId": "toolu_bdrk_01MEE..."
        }

        Returns:
            tuple: (tool_calls list, tool_response_messages list)
        """
        tool_calls = []
        tool_responses = []

        for entry in tool_call_history:
            role = entry.get("role", "")

            if role == "ai":
                # Extract toolCalls from this entry (handle both camelCase and snake_case)
                entry_tool_calls = entry.get("toolCalls") or entry.get("tool_calls", [])

                for tc in entry_tool_calls:
                    # Validate structure
                    if not isinstance(tc, dict):
                        logger.warning(f"Skipping non-dict tool call: {tc}")
                        continue

                    # Extract function info (handle both formats)
                    func = tc.get("function") or tc.get("function_name", {})
                    if not isinstance(func, dict):
                        logger.warning(f"Skipping tool call with invalid function: {tc}")
                        continue

                    # Get tool name and arguments
                    tool_name = func.get("name", "")
                    if not tool_name:
                        logger.warning(f"Skipping tool call without name: {tc}")
                        continue

                    # Get or generate tool call ID
                    tool_call_id = tc.get("id") or tc.get("toolCallId")
                    if not tool_call_id:
                        logger.warning(f"Skipping tool call without ID: {tool_name}")
                        continue

                    # Get arguments (ensure string format)
                    tool_args = func.get("arguments", "")
                    if not isinstance(tool_args, str):
                        tool_args = str(tool_args)

                    # Convert to standard format
                    tool_call = {
                        "id": tool_call_id,
                        "type": tc.get("type", "function"),
                        "function": {
                            "name": tool_name,
                            "arguments": tool_args
                        }
                    }

                    tool_calls.append(tool_call)
                    logger.debug(f"Extracted tool call: {tool_name} (ID: {tool_call_id})")

            elif role == "tool":
                # Extract tool response
                tool_call_id = entry.get("toolCallId") or entry.get("tool_call_id", "")
                tool_content = entry.get("content", "")

                if tool_call_id and tool_content is not None:
                    tool_response = {
                        "role": "tool",
                        "tool_call_id": tool_call_id,
                        "content": str(tool_content)
                    }
                    tool_responses.append(tool_response)
                    logger.debug(f"Extracted tool response for ID: {tool_call_id}")

        return tool_calls, tool_responses

    def _extract_ai_response(self, api_response: Dict[str, Any]) -> Union[Dict[str, Any], List[Dict[str, Any]]]:
        """
        Extract the AI response content, tool calls, and tool responses from the API response.
        Returns a message dict or list of messages in standard format.

        If tool calls are present, returns a list: [assistant_message_with_tool_calls, ...tool_response_messages]
        This ensures JudgeAgent sees a valid conversation format (tool calls must have corresponding responses).

        This format is compatible with Scenario framework's state.has_tool_call() API.
        """
        try:
            # API response might be nested in "data" or at root level
            data = api_response.get("data", api_response)
            messages = data.get("messages", [])

            # If messages is empty, try checking if response is directly a message array
            if not messages and isinstance(data, list):
                messages = data

            # Find the last AI message
            for message in reversed(messages):
                if message.get("role") == "ai":
                    content = message.get("content", "")

                    # Extract tool calls and tool responses from metadata.toolCallHistory
                    tool_calls = []
                    tool_responses = []
                    metadata = message.get("metadata", {})
                    tool_call_history = metadata.get("toolCallHistory") or metadata.get("tool_call_history", [])

                    if tool_call_history:
                        try:
                            tool_calls, tool_responses = self._extract_tool_calls_from_history(tool_call_history)

                            # Log tool names for debugging
                            if tool_calls:
                                tool_names = [tc["function"]["name"] for tc in tool_calls]
                                logger.info(f"Tools used: {', '.join(tool_names)}")
                        except Exception as e:
                            logger.error(f"Error extracting tool calls: {str(e)}", exc_info=True)
                            # Continue without tool calls (graceful degradation)
                            tool_calls = []
                            tool_responses = []

                    # Build assistant message in standard format
                    assistant_message = {
                        "role": "assistant",
                        "content": content if content else "No content in AI response"
                    }

                    # Add tool_calls if present
                    if tool_calls:
                        assistant_message["tool_calls"] = tool_calls

                    # If we have both tool calls and tool responses, return a list of messages
                    # This ensures JudgeAgent sees a valid conversation format
                    if tool_calls and tool_responses:
                        # Return list: [assistant message with tool_calls, ...tool response messages]
                        return [assistant_message] + tool_responses
                    elif tool_calls:
                        # If we have tool calls but no responses, log warning but return assistant message
                        # (This shouldn't happen with valid API responses, but handle gracefully)
                        logger.warning(
                            f"Tool calls found but no tool responses in toolCallHistory. "
                            f"Tool call IDs: {[tc.get('id', 'unknown') for tc in tool_calls]}"
                        )
                        return assistant_message
                    else:
                        # No tool calls, return just the assistant message
                        return assistant_message

            # Fallback: return error message
            return {
                "role": "assistant",
                "content": "No AI response found in API response"
            }
        except Exception as e:
            logger.error(f"Error extracting response: {str(e)}", exc_info=True)
            return {
                "role": "assistant",
                "content": f"Error extracting response: {str(e)}"
            }
    
    async def close(self):
        """Clean up resources"""
        await self.client.aclose()
    
    def get_chat_id(self) -> str:
        """Get the current chat ID"""
        return self.chat_id