"""
Q Agent Response Parser
Handles the extraction and conversion of QAgent API responses into standard message formats.
Separates parsing logic from API orchestration logic.
"""
import logging
from typing import Dict, Any, List, Tuple, Union

logger = logging.getLogger(__name__)

class QAgentResponseParser:
    """
    Parser for QAgent API responses.
    Converts Q4-specific message and tool call structures into Scenario-compatible formats.
    """

    @staticmethod
    def extract_ai_response(api_response: Dict[str, Any]) -> Union[Dict[str, Any], List[Dict[str, Any]]]:
        """
        Extract the AI response content, tool calls, and tool responses from the API response.
        Returns a message dict or list of messages in standard format.

        If tool calls are present, returns a list: [assistant_message_with_tool_calls, ...tool_response_messages]
        This ensures JudgeAgent sees a valid conversation format (tool calls must have corresponding responses).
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
                            tool_calls, tool_responses = QAgentResponseParser.extract_tool_calls_from_history(tool_call_history)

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

    @staticmethod
    def extract_tool_calls_from_history(tool_call_history: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Extract and convert tool calls AND tool responses from QAgent's toolCallHistory to standard message format.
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

