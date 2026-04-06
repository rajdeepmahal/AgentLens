"""
HTML viewer generator for scenario test results.

Generates an interactive HTML dashboard from JSONL logs using Material Design 3.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


class HTMLViewer:
    """Generates interactive HTML viewer from JSONL scenario logs."""

    def __init__(self, jsonl_file_path: str | Path):
        """
        Initialize HTML viewer.

        Args:
            jsonl_file_path: Path to JSONL log file
        """
        self.jsonl_file_path = Path(jsonl_file_path)
        self.html_file_path = self.jsonl_file_path.with_suffix(".html")

    def generate(self) -> Optional[str]:
        """
        Generate HTML viewer from JSONL logs.

        Returns:
            Path to generated HTML file, or None if no records found
        """
        records = self._read_jsonl()

        if not records:
            print(f"No records found in {self.jsonl_file_path}")
            return None

        html_content = self._generate_html(records)

        with open(self.html_file_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        print(f"HTML viewer generated: {self.html_file_path}")
        return str(self.html_file_path)

    def _read_jsonl(self) -> List[Dict[str, Any]]:
        """
        Read and parse JSONL file with deduplication.

        When --reruns is used, the same scenario may appear multiple times.
        This method keeps only the LAST result for each (testrail_id, iteration)
        pair, which represents the final outcome after all retries.
        Multiple iterations of the same scenario are preserved as separate rows.
        """
        # Use dict to deduplicate by (testrail_id, iteration) — last result wins
        records_by_id: Dict[str, Dict[str, Any]] = {}
        # Track insertion order for scenarios without testrail_id
        records_without_id: List[Dict[str, Any]] = []

        try:
            with open(self.jsonl_file_path, "r", encoding="utf-8") as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        record = json.loads(line)
                        record["_line_number"] = line_num

                        testrail_id = record.get("testrail_id")
                        if testrail_id:
                            iteration = record.get("iteration", 1)
                            dedup_key = f"{testrail_id}_{iteration}"
                            records_by_id[dedup_key] = record
                        else:
                            # Keep all records without testrail_id
                            records_without_id.append(record)
                    except json.JSONDecodeError as e:
                        print(f"Skipping invalid JSON at line {line_num}: {e}")
        except FileNotFoundError:
            print(f"JSONL file not found: {self.jsonl_file_path}")
        except Exception as e:
            print(f"Error reading JSONL file: {e}")

        # Combine deduplicated records with records without ID
        # Sort by line number to maintain original order
        all_records = list(records_by_id.values()) + records_without_id
        all_records.sort(key=lambda r: r.get("_line_number", 0))

        return all_records

    def _parse_transcript(self, text: str) -> List[tuple]:
        """
        Parse a <transcript>...</transcript> block into (role, content) tuples.

        The langwatch scenario framework wraps the full Q-Agent interaction as a
        single formatted string passed to the judge.  The format is:

            user: "content with \\n newlines and \\" escaped quotes"
            assistant: "content..."
            tool: "content..."

        Returns a list of (role, content) tuples with escape sequences decoded,
        or an empty list if no <transcript> block is found.
        """
        import re
        transcript_match = re.search(r'<transcript>(.*?)</transcript>', text, re.DOTALL)
        if not transcript_match:
            return []

        transcript_body = transcript_match.group(1)
        messages = []
        # Match role: "content" where content may contain \" and \n escapes
        pattern = re.compile(r'(user|assistant|tool): "((?:[^"\\]|\\.)*)"')
        for m in pattern.finditer(transcript_body):
            role = m.group(1)
            raw = m.group(2)
            # Decode escape sequences used by the transcript formatter
            content = raw.replace('\\n', '\n').replace('\\"', '"').replace('\\\\', '\\')
            messages.append((role, content))
        return messages

    def _extract_final_response(self, record: Dict[str, Any]) -> str:
        """Extract the final assistant response from the conversation."""
        assistant_responses = record.get("assistant_responses", [])
        if assistant_responses:
            return assistant_responses[-1]

        # Try parsing transcript from user_prompts (scripted scenarios)
        for user_prompt in record.get("user_prompts", []):
            transcript_msgs = self._parse_transcript(user_prompt)
            if transcript_msgs:
                for role, content in reversed(transcript_msgs):
                    if role == "assistant":
                        return content

        # Fall back to full_conversation direct messages
        full_conversation = record.get("full_conversation", [])
        for msg in reversed(full_conversation):
            if msg.get("role") == "assistant" and msg.get("content"):
                return msg["content"]

        # Try extracting the agent's actual response from raw_qagent_response
        # (e.g. when ToolCheckError fires, the agent DID respond but
        # assistant_responses wasn't populated by the judge path)
        raw_resp = record.get("raw_qagent_response")
        if raw_resp:
            try:
                from src.adapters.q_agent_parser import QAgentResponseParser
                responses = raw_resp if isinstance(raw_resp, list) else [raw_resp]
                for resp in reversed(responses):
                    messages = QAgentResponseParser._extract_messages_from_response(resp)
                    ai_msg = QAgentResponseParser._find_last_ai_message(messages)
                    if ai_msg:
                        content = ai_msg.get("content", "")
                        if isinstance(content, str) and content.strip():
                            return content
            except Exception:
                pass

        if record.get("error"):
            return f"[Error] {record['error']}"

        return "[No response]"

    def _escape_html(self, text: str) -> str:
        """Escape HTML special characters."""
        if not text:
            return ""
        return (
            str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&#39;")
        )

    def _escape_js_string(self, text: str) -> str:
        """Escape string for use in JavaScript."""
        if not text:
            return ""
        return (
            str(text)
            .replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("'", "\\'")
            .replace("\n", "\\n")
            .replace("\r", "\\r")
            .replace("\t", "\\t")
        )

    def _extract_prompt_text(self, record: Dict[str, Any]) -> str:
        """
        Extract the prompt text to display in the PROMPT column.

        Priority:
        1. user_query (scripted single-turn scenarios)
        2. description (multi-turn scenarios — more meaningful than "Turn 1 of N")
        3. First user_prompt (single-turn unscripted fallback)
        4. description (final fallback)
        """
        # Try user_query first (scripted single-turn scenarios)
        user_query = record.get("user_query")
        if user_query:
            return user_query

        # For multi-turn scenarios use description — it summarises the full scenario
        # intent far better than showing just the opening message
        user_prompts = record.get("user_prompts", [])
        total_turns = len(user_prompts)

        if total_turns > 1:
            description = record.get("description", "")
            if description:
                return description

        # Single-turn unscripted: show the one user message
        if user_prompts:
            first_prompt = user_prompts[0]
            if not isinstance(first_prompt, str):
                first_prompt = str(first_prompt) if first_prompt is not None else ""
            return self._first_user_line_from_prompt(first_prompt)

        # Final fallback
        return record.get("description", "")

    def _first_user_line_from_prompt(self, text: str) -> str:
        """
        If text looks like a transcript (e.g. <transcript>\\nuser: "..."\\nassistant: ...),
        return only the first user message so the PROMPT column stays readable.
        """
        if not text or "<transcript>" not in text and 'user:' not in text.lower():
            return text
        import re
        # Match user: "..." or user: '...' (first quoted user message)
        m = re.search(r'user\s*:\s*["\']([^"\']*)["\']', text, re.IGNORECASE | re.DOTALL)
        if m:
            return m.group(1).strip()
        # Fallback: first line after "user:"
        for line in text.splitlines():
            line = line.strip()
            if line.lower().startswith("user:"):
                rest = line[5:].strip().strip("'\"").strip()
                if rest:
                    return rest
        return text

    def _build_conversation_data(self, record: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Build the user-agent conversation including tool call entries.

        For scripted scenarios the full_conversation contains the judge's messages
        where the entire Q-Agent interaction is wrapped inside a <transcript> block
        in a single user message.  We parse that block so the Conversation dialog
        shows the actual back-and-forth between user and Q-Agent.

        Presentation tool calls (present_data_table, PresentChart, PresentKPIs)
        are included as ``type: "tool_call"`` entries with ``tool_name`` and
        ``arguments`` so the viewer can render inline widgets.
        """
        from src.test_helpers.widget_renderer import detect_widget_tool

        conversation = []
        full_conversation = record.get("full_conversation", [])

        # Build a list of tool calls from the record for injection after
        # the last assistant message (tool calls are made by the assistant).
        tool_calls = record.get("tool_calls", [])

        # Track which tool calls have been injected
        tool_calls_injected = False

        for msg in full_conversation:
            role = msg.get("role", "unknown")
            content = msg.get("content", "") or ""

            if role == "user" and content:
                # Check if this message contains a transcript block
                transcript_msgs = self._parse_transcript(content)
                if transcript_msgs:
                    # Expand the transcript into individual turns
                    for t_role, t_content in transcript_msgs:
                        if t_role in ("user", "assistant") and t_content:
                            conversation.append({"type": t_role, "content": t_content})
                else:
                    # Plain user message
                    conversation.append({"type": "user", "content": content})

            elif role == "assistant" and content:
                conversation.append({"type": "assistant", "content": content})

        # Append tool call entries for presentation tools so the conversation
        # viewer can render them as inline widgets.
        if not tool_calls_injected and tool_calls:
            for tc in tool_calls:
                if not isinstance(tc, dict):
                    continue
                func = tc.get("function", {})
                tool_name = func.get("name", "")
                arguments = func.get("arguments", "{}")
                if detect_widget_tool(tool_name):
                    conversation.append({
                        "type": "tool_call",
                        "tool_name": tool_name,
                        "arguments": arguments,
                        "content": f"[Tool Call] {tool_name}",
                    })

        return conversation

    def _extract_failure_type(self, record: Dict[str, Any]) -> str:
        """
        Extract failure type from judge reasoning.
        
        Looks for "FAILURE_TYPE: OBJECTIVE" or "FAILURE_TYPE: SUBJECTIVE" in reasoning.
        Falls back to pattern detection on agent response if not found.
        
        Returns:
            "OBJECTIVE", "SUBJECTIVE", or "UNKNOWN"
        """
        import re
        
        reasoning = record.get("reasoning", "") or ""
        
        # Primary: Look for explicit FAILURE_TYPE in judge reasoning
        # Handle various formats: "FAILURE_TYPE: OBJECTIVE", "FAILURE_TYPE:OBJECTIVE", etc.
        objective_match = re.search(r'FAILURE_TYPE\s*:\s*OBJECTIVE', reasoning, re.IGNORECASE)
        if objective_match:
            return "OBJECTIVE"
        
        subjective_match = re.search(r'FAILURE_TYPE\s*:\s*SUBJECTIVE', reasoning, re.IGNORECASE)
        if subjective_match:
            return "SUBJECTIVE"
        
        # Fallback: Detect obvious objective failures from agent response
        # NOTE: We are CONSERVATIVE here - only detect clear-cut cases
        # Ambiguous cases should go to NEEDS REVIEW (UNKNOWN -> treated as SUBJECTIVE)
        final_response = self._extract_final_response(record)
        if final_response:
            # Empty/minimal response is clearly objective
            if len(final_response.strip()) < 20:
                return "OBJECTIVE"
            
            # NOTE: We do NOT auto-detect refusals here because:
            # - "I don't have access" could be true (tool limitation) or false (agent error)
            # - "I can't help" could be appropriate (out of scope) or inappropriate
            # These require human judgment, so we leave them as UNKNOWN -> NEEDS REVIEW
        
        # Could not determine - default to UNKNOWN (will be treated as SUBJECTIVE)
        return "UNKNOWN"

    def _extract_tooling_result(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract tool call information and detect actual tool execution failures.
        
        Only flags errors when tools fail to execute properly (not judge evaluation failures).
        
        Returns:
            Dict with:
                - tools_called: list of tool names
                - tools_with_errors: set of tool names that had errors
                - has_error: bool indicating if any tool failed
                - error_message: error message if any
        """
        import json
        import re
        
        tool_calls = record.get("tool_calls", [])
        tool_results = record.get("tool_results", [])
        full_conversation = record.get("full_conversation", [])
        
        tools_called = []
        tools_with_errors = set()
        has_error = False
        error_messages = []
        
        # Build mapping of tool_call_id to tool name
        tool_id_to_name = {}
        for tc in tool_calls:
            if isinstance(tc, dict):
                func = tc.get("function", {})
                tool_name = func.get("name", "unknown")
                tool_call_id = tc.get("id", "")
                if tool_call_id:
                    tool_id_to_name[tool_call_id] = tool_name
                if tool_name not in tools_called:
                    tools_called.append(tool_name)
        
        # Track processed tool_call_ids to avoid duplicates
        processed_tool_call_ids = set()
        
        # Check tool results for actual execution errors
        for tr in tool_results:
            if isinstance(tr, dict):
                content = tr.get("content", "")
                tool_call_id = tr.get("tool_call_id", "")
                tool_name = tool_id_to_name.get(tool_call_id, "unknown")
                
                # Mark this tool_call_id as processed to avoid duplicates from full_conversation
                if tool_call_id:
                    processed_tool_call_ids.add(tool_call_id)
                
                # Try to parse content as JSON to check for status field
                try:
                    parsed = json.loads(content)
                    
                    # Handle dict responses
                    if isinstance(parsed, dict):
                        # Check for explicit status field (e.g., {"status": "error", ...})
                        status = parsed.get("status")
                        if status and status.lower() not in ["ok", "success", "completed"]:
                            has_error = True
                            tools_with_errors.add(tool_name)
                            error_msg = parsed.get("error") or parsed.get("message") or f"Tool returned status: {status}"
                            error_messages.append(f"Tool execution error: {error_msg}")
                        
                        # Check for explicit error field
                        elif "error" in parsed:
                            has_error = True
                            tools_with_errors.add(tool_name)
                            error_messages.append(f"Tool error: {parsed['error']}")
                    
                    # List responses are typically valid data, not errors
                    # (e.g., fundamentals-semantic-view returns a list)
                    
                except (json.JSONDecodeError, TypeError):
                    # Content is not JSON - check for error keywords
                    # Only flag if it's clearly an exception/error message, not just the word "error" in data
                    content_lower = content.lower()
                    if any(keyword in content_lower for keyword in [
                        "exception:", "traceback", "error:", "failed to", "missing required",
                        "execution failed", "gateway timeout",
                        "502:", "503:", "504:",
                        "502 bad gateway", "503 service unavailable", "504 gateway",
                        "timed out", "request timeout", "connection timeout",
                    ]):
                        has_error = True
                        tools_with_errors.add(tool_name)
                        error_messages.append(f"Tool execution error: {content[:500]}")

        # Check full conversation for tool role messages with errors
        # Skip if already processed from tool_results to avoid duplicates
        for msg in full_conversation:
            if msg.get("role") == "tool":
                content = msg.get("content", "")
                tool_call_id = msg.get("tool_call_id", "")
                
                # Skip if already processed from tool_results
                if tool_call_id and tool_call_id in processed_tool_call_ids:
                    continue
                
                tool_name = tool_id_to_name.get(tool_call_id, "unknown")
                
                # Try to extract tool name from error message if not found in mapping
                if tool_name == "unknown" and content:
                    # Pattern: "Error from MCP tool 'tool-name':"
                    match = re.search(r"Error from MCP tool '([^']+)':", content)
                    if match:
                        tool_name = match.group(1)
                
                # Try to parse as JSON first
                try:
                    parsed = json.loads(content)
                    
                    if isinstance(parsed, dict):
                        status = parsed.get("status")
                        if status and status.lower() not in ["ok", "success", "completed"]:
                            has_error = True
                            tools_with_errors.add(tool_name)
                            error_msg = parsed.get("error") or parsed.get("message") or f"Status: {status}"
                            error_messages.append(f"Tool error: {error_msg}")
                        elif "error" in parsed:
                            has_error = True
                            tools_with_errors.add(tool_name)
                            error_messages.append(f"Tool error: {parsed['error']}")
                    
                except (json.JSONDecodeError, TypeError):
                    # Check for actual error indicators (not just data containing "error")
                    content_lower = content.lower()
                    if any(keyword in content_lower for keyword in [
                        "exception:", "traceback", "error:", "failed to", "missing required",
                        "execution failed", "gateway timeout",
                        "502:", "503:", "504:",
                        "502 bad gateway", "503 service unavailable", "504 gateway",
                        "timed out", "request timeout", "connection timeout",
                    ]):
                        has_error = True
                        tools_with_errors.add(tool_name)
                        error_messages.append(f"Tool error: {content[:500]}")
        
        # Check for q_agent_error (actual agent execution errors)
        if record.get("q_agent_error"):
            has_error = True
            error_messages.append(f"Q-Agent error: {str(record.get('q_agent_error'))[:500]}")
        
        # Check for general error field (framework-level errors)
        # BUT: Don't flag if it's judge reasoning (contains criteria evaluation language)
        error_field = record.get("error")
        if error_field:
            error_str = str(error_field).lower()
            # Check if this is judge reasoning vs actual tool/framework error
            judge_keywords = [
                'criterion', 'criteria', 'qagent', 'judge', 'evaluation',
                'satisfying criterion', 'failed to provide', 'the agent',
                'while the agent', 'but the query returned',
                'relevance', 'completeness', 'faithfulness', 'verdict',
                'objective failure', 'subjective failure', 'failure_type',
                'pass or fail', 'pass —', 'fail —',
            ]
            is_judge_reasoning = any(keyword in error_str for keyword in judge_keywords)
            
            if not is_judge_reasoning:
                # This is a real framework/tool error
                has_error = True
                error_messages.append(f"Error: {str(error_field)[:500]}")
        
        # Combine all error messages
        combined_error = "\n\n".join(error_messages) if error_messages else None
        
        return {
            "tools_called": tools_called,
            "tools_with_errors": tools_with_errors,
            "has_error": has_error,
            "error_message": combined_error,
        }

    def _generate_html(self, records: List[Dict[str, Any]]) -> str:
        """Generate the complete HTML content."""
        total = len(records)
        
        # First pass: extract tooling results to determine actual status
        rows_data = []
        for idx, record in enumerate(records):
            testrail_id = record.get("testrail_id", "")
            name = record.get("name", "")
            description = record.get("description", "")
            status = record.get("status", "FAILED")
            final_response = self._extract_final_response(record)
            reasoning = record.get("reasoning", "")
            judge_criteria = record.get("judge_criteria", [])
            passed_criteria = record.get("passed_criteria", [])
            failed_criteria = record.get("failed_criteria", [])

            # Extract prompt text (user_query or first user_prompt)
            prompt_text = self._extract_prompt_text(record)
            
            conversation = self._build_conversation_data(record)
            tooling_result = self._extract_tooling_result(record)

            # Extract E2E latency data
            e2e_latencies = record.get("e2e_latencies_ms", [])
            e2e_latency_total = record.get("e2e_latency_total_ms")
            
            # Convert tools_with_errors set to list for JSON serialization
            tooling_result["tools_with_errors"] = list(tooling_result.get("tools_with_errors", set()))
            
            # Determine final status based on tool errors and failure type
            if tooling_result["has_error"]:
                # Tool errors detected — but if the judge explicitly marked this
                # as an OBJECTIVE failure, respect that verdict instead of
                # blanket-downgrading to NEEDS REVIEW.
                failure_type = self._extract_failure_type(record)
                if failure_type == "OBJECTIVE":
                    status = "FAILED"
                else:
                    status = "NEEDS REVIEW"
            elif status == "FAILED":
                failure_type = self._extract_failure_type(record)
                if failure_type == "OBJECTIVE":
                    status = "FAILED"
                else:
                    status = "NEEDS REVIEW"
            
            # Store the full raw record for View Log (remove internal _line_number)
            full_record = {k: v for k, v in record.items() if not k.startswith("_")}

            # Extract E2E latency data
            e2e_latencies = record.get("e2e_latencies_ms", [])
            e2e_latency_total = record.get("e2e_latency_total_ms")
            
            # Extract grounding result if present
            grounding = record.get("grounding_result")

            # Extract evaluation mode
            evaluation_mode = record.get("evaluation_mode", "judge")

            # Extract presentation tool calls for rendering widgets in Q-Agent Output.
            # Deduplicate by title — QAgent sometimes retries/refines a presentation
            # call, so keep only the LAST call per title (the final version).
            presentation_tool_calls_raw = []
            for tc in record.get("tool_calls", []):
                if isinstance(tc, dict):
                    func = tc.get("function", {})
                    tool_name = func.get("name", "")
                    if tool_name in (
                        "present_data_table", "PresentDataTable",
                        "present_chart", "PresentChart",
                        "present_kpis", "PresentKPIs", "present_kpi", "PresentKPI",
                        "present_commentary", "PresentCommentary",
                        "present_calendar", "PresentCalendar",
                    ):
                        presentation_tool_calls_raw.append({
                            "tool_name": tool_name,
                            "arguments": func.get("arguments", "{}"),
                        })
            # Deduplicate: keep last occurrence per (tool_name, title) pair
            seen = {}
            for ptc in presentation_tool_calls_raw:
                try:
                    args = __import__("json").loads(ptc["arguments"])
                    title = args.get("title", "")
                except Exception:
                    title = ""
                key = (ptc["tool_name"], title)
                seen[key] = ptc  # last one wins
            presentation_tool_calls = list(seen.values())

            rows_data.append({
                "idx": idx,
                "testrail_id": testrail_id,
                "iteration": record.get("iteration", 1),
                "name": name,
                "description": description,
                "prompt_text": prompt_text,
                "status": status,
                "final_response": final_response,
                "reasoning": reasoning,
                "judge_criteria": judge_criteria,
                "passed_criteria": passed_criteria,
                "failed_criteria": failed_criteria,
                "full_record": full_record,
                "conversation": conversation,
                "tooling_result": tooling_result,
                "e2e_latencies_ms": e2e_latencies,
                "e2e_latency_total_ms": e2e_latency_total,
                "grounding": grounding,
                "evaluation_mode": evaluation_mode,
                "presentation_tool_calls": presentation_tool_calls,
            })

        # Calculate stats based on final status (after tooling review override)
        passed = sum(1 for r in rows_data if r["status"] == "PASSED")
        failed = sum(1 for r in rows_data if r["status"] == "FAILED")
        needs_review = sum(1 for r in rows_data if r["status"] == "NEEDS REVIEW")

        # Iteration stats — show iteration badges when any scenario ran more than once
        has_iterations = any(r.get("iteration", 1) > 1 for r in rows_data)

        # Grounding stats
        has_grounding = any(r.get("grounding") for r in rows_data)
        gt_verified = sum(
            1 for r in rows_data
            if r.get("grounding") and r["grounding"].get("verdict") == "pass"
        )
        gt_failed = sum(
            1 for r in rows_data
            if r.get("grounding") and r["grounding"].get("verdict") in ("fail", "partial")
        )

        # Detect if any scenario used present_widget_builder
        has_widget_builder = any(
            "present_widget_builder" in r.get("tooling_result", {}).get("tools_called", [])
            or "PresentWidgetBuilder" in r.get("tooling_result", {}).get("tools_called", [])
            for r in rows_data
        )

        rows_json = json.dumps(rows_data, ensure_ascii=False)
        # Escape characters that are valid in JSON but break inline <script> tags:
        # - backticks would start JS template literals
        # - </script> would prematurely close the script tag
        rows_json = rows_json.replace("`", "\\`").replace("</", "<\\/")

        # Determine run-level evaluation mode
        eval_modes = set(r.get("evaluation_mode", "judge") for r in rows_data)
        run_evaluation_mode = eval_modes.pop() if len(eval_modes) == 1 else "judge"

        # Extract run environment metadata from first record (consistent across all records)
        first = records[0] if records else {}
        run_env = first.get("run_env", "unknown")
        q_agent_version = first.get("q_agent_version", "")
        env_badge_class = run_env if run_env in ("dev", "stage", "prod", "feature") else "unknown"

        # Pre-compute conditional HTML blocks outside the main f-string
        # so that nested f-strings are not required (Python 3.11 compat).
        show_grounding_stats = has_grounding
        grounding_stats_html = (
            f'<div class="stat-card grounding-pass">'
            f'<div class="stat-label">GT Verified</div>'
            f'<div class="stat-value">{gt_verified}</div>'
            f'</div>'
            f'<div class="stat-card grounding-fail">'
            f'<div class="stat-label">GT Failed</div>'
            f'<div class="stat-value">{gt_failed}</div>'
            f'</div>'
        ) if show_grounding_stats else ""

        agent_version_html = (
            f'<div class="env-item">'
            f'<span class="material-icons">sell</span>'
            f'<span class="env-item-label">Agent Version</span>'
            f'<span class="env-item-value">{q_agent_version}</span>'
            f'</div>'
        ) if q_agent_version else ""

        is_deep_eval = first.get("deep_eval", False)
        deep_eval_html = (
            f'<div class="env-item">'
            f'<span class="material-icons">auto_awesome</span>'
            f'<span class="env-item-label">Deep Eval</span>'
            f'<span class="env-badge feature">enabled</span>'
            f'</div>'
        ) if is_deep_eval else ""

        html = f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Results</title>
    <script>
    // Detect dark mode from parent webapp (localStorage) or standalone (prefers-color-scheme)
    (function() {{
        try {{
            var theme = localStorage.getItem('theme');
            if (theme === 'dark' || (!theme && window.matchMedia('(prefers-color-scheme: dark)').matches)) {{
                document.documentElement.classList.add('dark');
            }}
        }} catch(e) {{}}
    }})();
    </script>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
    <link href="https://fonts.googleapis.com/icon?family=Material+Icons" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/marked@9/marked.min.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4/dist/chart.umd.min.js"></script>
    <style>
        /* F1 Font Declarations */
        @font-face {{
            font-family: 'Formula1 Display';
            src: url('https://db.onlinewebfonts.com/t/7a45cffcf1eee0797d566deb425ebaa9.woff2') format('woff2');
            font-weight: 400;
            font-style: normal;
            font-display: swap;
        }}
        @font-face {{
            font-family: 'Formula1 Display';
            src: url('https://db.onlinewebfonts.com/t/06d0fb8eb5251a7dba7660fab5d2f0f9.woff2') format('woff2');
            font-weight: 700;
            font-style: normal;
            font-display: swap;
        }}
    </style>
    <style>
        /* Material Design 3 CSS Variables */
        :root {{
            /* Primary colors */
            --md-sys-color-primary: #6750A4;
            --md-sys-color-on-primary: #FFFFFF;
            --md-sys-color-primary-container: #EADDFF;
            --md-sys-color-on-primary-container: #21005D;
            
            /* Secondary colors */
            --md-sys-color-secondary: #625B71;
            --md-sys-color-on-secondary: #FFFFFF;
            --md-sys-color-secondary-container: #E8DEF8;
            --md-sys-color-on-secondary-container: #1D192B;
            
            /* Tertiary colors */
            --md-sys-color-tertiary: #7D5260;
            --md-sys-color-on-tertiary: #FFFFFF;
            --md-sys-color-tertiary-container: #FFD8E4;
            --md-sys-color-on-tertiary-container: #31111D;
            
            /* Error colors */
            --md-sys-color-error: #B3261E;
            --md-sys-color-on-error: #FFFFFF;
            --md-sys-color-error-container: #F9DEDC;
            --md-sys-color-on-error-container: #410E0B;
            
            /* Success colors (custom) */
            --md-sys-color-success: #386A20;
            --md-sys-color-on-success: #FFFFFF;
            --md-sys-color-success-container: #B7F397;
            --md-sys-color-on-success-container: #042100;
            
            /* Surface colors */
            --md-sys-color-surface: #FEF7FF;
            --md-sys-color-on-surface: #1D1B20;
            --md-sys-color-surface-variant: #E7E0EC;
            --md-sys-color-on-surface-variant: #49454F;
            --md-sys-color-surface-container: #F3EDF7;
            --md-sys-color-surface-container-low: #F7F2FA;
            --md-sys-color-surface-container-high: #ECE6F0;
            --md-sys-color-surface-container-highest: #E6E0E9;
            
            /* Outline */
            --md-sys-color-outline: #79747E;
            --md-sys-color-outline-variant: #CAC4D0;
            
            /* Elevation */
            --md-sys-elevation-1: 0 1px 2px rgba(0,0,0,0.3), 0 1px 3px 1px rgba(0,0,0,0.15);
            --md-sys-elevation-2: 0 1px 2px rgba(0,0,0,0.3), 0 2px 6px 2px rgba(0,0,0,0.15);
            --md-sys-elevation-3: 0 4px 8px 3px rgba(0,0,0,0.15), 0 1px 3px rgba(0,0,0,0.3);
            
            /* Typography */
            --md-sys-typescale-headline-large: 600 32px/40px 'Formula1 Display', 'Inter', sans-serif;
            --md-sys-typescale-headline-medium: 600 28px/36px 'Formula1 Display', 'Inter', sans-serif;
            --md-sys-typescale-title-large: 600 22px/28px 'Formula1 Display', 'Inter', sans-serif;
            --md-sys-typescale-title-medium: 500 16px/24px 'Formula1 Display', 'Inter', sans-serif;
            --md-sys-typescale-body-large: 400 18px/28px 'Formula1 Display', 'Inter', sans-serif;
            --md-sys-typescale-body-medium: 400 16px/24px 'Formula1 Display', 'Inter', sans-serif;
            --md-sys-typescale-body-small: 400 14px/20px 'Formula1 Display', 'Inter', sans-serif;
            --md-sys-typescale-label-large: 500 15px/22px 'Formula1 Display', 'Inter', sans-serif;
            --md-sys-typescale-label-medium: 500 13px/18px 'Formula1 Display', 'Inter', sans-serif;
            --md-sys-typescale-mono: 400 14px/20px 'JetBrains Mono', monospace;
            
            /* Shape */
            --md-sys-shape-corner-small: 8px;
            --md-sys-shape-corner-medium: 12px;
            --md-sys-shape-corner-large: 16px;
            --md-sys-shape-corner-extra-large: 28px;
        }}

        /* ── Dark theme variable overrides ── */
        html.dark {{
            --md-sys-color-primary: #D0BCFF;
            --md-sys-color-on-primary: #381E72;
            --md-sys-color-primary-container: #4F378B;
            --md-sys-color-on-primary-container: #EADDFF;

            --md-sys-color-secondary: #CCC2DC;
            --md-sys-color-on-secondary: #332D41;
            --md-sys-color-secondary-container: #4A4458;
            --md-sys-color-on-secondary-container: #E8DEF8;

            --md-sys-color-tertiary: #EFB8C8;
            --md-sys-color-on-tertiary: #492532;
            --md-sys-color-tertiary-container: #633B48;
            --md-sys-color-on-tertiary-container: #FFD8E4;

            --md-sys-color-error: #F2B8B5;
            --md-sys-color-on-error: #601410;
            --md-sys-color-error-container: #8C1D18;
            --md-sys-color-on-error-container: #F9DEDC;

            --md-sys-color-success: #A8D990;
            --md-sys-color-on-success: #0F3900;
            --md-sys-color-success-container: #1D5209;
            --md-sys-color-on-success-container: #B7F397;

            --md-sys-color-surface: #141218;
            --md-sys-color-on-surface: #C8C2CF;
            --md-sys-color-surface-variant: #49454F;
            --md-sys-color-on-surface-variant: #B0ABB8;
            --md-sys-color-surface-container: #211F26;
            --md-sys-color-surface-container-low: #1D1B20;
            --md-sys-color-surface-container-high: #2B2930;
            --md-sys-color-surface-container-highest: #36343B;

            --md-sys-color-outline: #938F99;
            --md-sys-color-outline-variant: #49454F;

            --md-sys-elevation-1: 0 1px 3px 1px rgba(0,0,0,0.4), 0 1px 2px rgba(0,0,0,0.6);
            --md-sys-elevation-2: 0 2px 6px 2px rgba(0,0,0,0.4), 0 1px 2px rgba(0,0,0,0.6);
            --md-sys-elevation-3: 0 4px 8px 3px rgba(0,0,0,0.4), 0 1px 3px rgba(0,0,0,0.6);
        }}

        /* ── Dark overrides for hardcoded colors ── */

        /* Stat cards */
        html.dark .stat-card {{ border-color: var(--md-sys-color-outline-variant); }}
        html.dark .stat-card.needs-review {{ border-left-color: #FFB74D; }}
        html.dark .stat-card.needs-review .stat-value {{ color: #FFB74D; }}
        html.dark .stat-card.grounding {{ border-left-color: #4DB6AC; }}
        html.dark .stat-card.grounding-pass {{ border-left-color: #4DB6AC; }}
        html.dark .stat-card.grounding-pass .stat-value {{ color: #4DB6AC; }}

        /* Grounding badges */
        html.dark .grounding-badge.pass {{ background: #1B5E20; color: #A5D6A7; }}
        html.dark .grounding-badge.fail {{ background: #B71C1C; color: #EF9A9A; }}
        html.dark .grounding-badge.partial {{ background: #E65100; color: #FFCC80; }}
        html.dark .grounding-badge.unmatched {{ background: #37474F; color: #B0BEC5; }}

        /* Grounding claims */
        html.dark .grounding-claim-row.pass {{ background: #1B5E2033; }}
        html.dark .grounding-claim-row.fail {{ background: #B71C1C33; }}
        html.dark .claim-row.pass {{ background: #1B5E2033; }}
        html.dark .claim-row.fail {{ background: #B71C1C33; }}
        html.dark .claim-verdict.pass {{ background: #2E7D34; color: #C8E6C9; }}
        html.dark .claim-verdict.fail {{ background: #C62828; color: #FFCDD2; }}

        /* Status badges */
        html.dark .status-badge.passed {{ background: linear-gradient(135deg, #1B5E20 0%, #2E7D34 100%); color: #C8E6C9; }}
        html.dark .status-badge.failed {{ background: linear-gradient(135deg, #B71C1C 0%, #C62828 100%); color: #FFCDD2; }}
        html.dark .status-badge.needs-review {{ background: linear-gradient(135deg, #E65100 0%, #EF6C00 100%); color: #FFECB3; }}

        /* Tool badges */
        html.dark .tool-badge {{ background: #1A237E; color: #9FA8DA; }}
        html.dark .tool-badge.error {{ background: #B71C1C33; color: #EF9A9A; }}

        /* Environment badges */
        html.dark .env-badge.dev {{ background: #0D47A1; color: #90CAF9; }}
        html.dark .env-badge.stage {{ background: #E65100; color: #FFCC80; }}
        html.dark .env-badge.prod {{ background: #1B5E20; color: #A5D6A7; }}
        html.dark .env-badge.feature {{ background: #4527A0; color: #CE93D8; }}

        /* Info card (status guide) */
        html.dark .info-card {{ background: var(--md-sys-color-surface-container); border-color: var(--md-sys-color-outline-variant); }}

        /* Table rows */
        html.dark .scenario-row:hover {{ background: var(--md-sys-color-surface-container-high); }}
        html.dark .scenario-row {{ border-bottom-color: var(--md-sys-color-outline-variant); }}

        /* Dialog / modal */
        html.dark .dialog-surface {{ background: var(--md-sys-color-surface-container); color: var(--md-sys-color-on-surface); }}

        /* Code / pre blocks */
        html.dark pre, html.dark code {{ background: var(--md-sys-color-surface-container-low); color: var(--md-sys-color-on-surface); }}

        /* Scroll shadows */
        html.dark .table-container {{ background: var(--md-sys-color-surface); }}

        /* Filter area */
        html.dark .filter-bar {{ background: var(--md-sys-color-surface-container-low); }}

        /* Warning / caution highlights */
        html.dark .highlight {{ background: #F9A82533; }}

        /* Legend badges */
        html.dark .legend-badge.passed {{ background: linear-gradient(135deg, #1B5E20 0%, #2E7D34 100%); color: #C8E6C9; }}
        html.dark .legend-badge.failed {{ background: linear-gradient(135deg, #B71C1C 0%, #C62828 100%); color: #FFCDD2; }}
        html.dark .legend-badge.needs-review {{ background: linear-gradient(135deg, #E65100 0%, #EF6C00 100%); color: #FFECB3; }}

        /* Legend tags */
        html.dark .legend-tag.success {{ background: #1B5E2033; color: #A5D6A7; }}
        html.dark .legend-tag.error {{ background: #B71C1C33; color: #EF9A9A; }}
        html.dark .legend-tag.warning {{ background: #E6510033; color: #FFCC80; }}

        /* Failed rows — no background tint in dark mode either */

        /* Latency display */
        html.dark .latency-good,
        html.dark .latency-moderate,
        html.dark .latency-slow {{ background: linear-gradient(135deg, #0D47A1 0%, #1565C0 100%); }}
        html.dark .latency-good .latency-total,
        html.dark .latency-moderate .latency-total,
        html.dark .latency-slow .latency-total {{ color: #90CAF9; }}

        /* JSON viewer */
        html.dark .json-content {{ background: #1D1B20; color: #E6E0E9; }}

        /* Conversation code blocks */
        html.dark .message-item.assistant .message-content code {{ background: rgba(255,255,255,0.1); }}
        html.dark .message-item.assistant .message-content pre {{ background: rgba(255,255,255,0.06); }}
        html.dark .message-item.tool_call .message-content,
        html.dark .message-item.tool_result .message-content {{ background: rgba(255,255,255,0.05); }}

        /* Scrollbar */
        html.dark ::-webkit-scrollbar-thumb {{ background: rgba(208,188,255,0.3); }}
        html.dark ::-webkit-scrollbar-thumb:hover {{ background: rgba(208,188,255,0.5); }}

        /* Inline formatted reasoning */
        html.dark .reason-title {{ color: #66BB6A !important; }}
        html.dark .reason-link {{ color: #D0BCFF !important; }}
        html.dark .checkmark-pass {{ color: #A5D6A7 !important; }}
        html.dark .checkmark-fail {{ color: #EF9A9A !important; }}
        html.dark .failure-type-badge.objective {{ background: #B71C1C33 !important; color: #EF9A9A !important; border-color: #EF9A9A33 !important; }}
        html.dark .failure-type-badge.subjective {{ background: #E6510033 !important; color: #FFCC80 !important; border-color: #FFCC8033 !important; }}

        /* Bold text: boost brightness + weight in dark mode for readability */
        html.dark strong,
        html.dark b {{
            color: #FFFFFF;
            font-weight: 700;
        }}

        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            font: var(--md-sys-typescale-body-large);
            background: var(--md-sys-color-surface);
            color: var(--md-sys-color-on-surface);
            min-height: 100vh;
        }}

        /* App Bar */
        .app-bar {{
            background: var(--md-sys-color-surface);
            padding: 16px 24px;
            border-bottom: 1px solid var(--md-sys-color-outline-variant);
            position: sticky;
            top: 0;
            z-index: 100;
        }}

        .app-bar-content {{
            display: flex;
            align-items: center;
            gap: 16px;
        }}

        .app-bar h1 {{
            font: var(--md-sys-typescale-headline-medium);
            color: var(--md-sys-color-on-surface);
            display: flex;
            align-items: center;
            gap: 12px;
        }}

        .app-bar h1 .material-icons {{
            font-size: 32px;
            color: var(--md-sys-color-primary);
        }}

        .app-bar-meta {{
            margin-left: auto;
            font: var(--md-sys-typescale-body-medium);
            color: var(--md-sys-color-on-surface-variant);
        }}

        /* Stats Cards */
        .stats-container {{
            margin: 24px 0;
            padding: 0 24px;
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 16px;
        }}

        .stat-card {{
            background: var(--md-sys-color-surface-container-low);
            border-radius: var(--md-sys-shape-corner-large);
            padding: 20px 24px;
            box-shadow: var(--md-sys-elevation-1);
            transition: box-shadow 0.2s, transform 0.2s;
        }}

        .stat-card:hover {{
            box-shadow: var(--md-sys-elevation-2);
            transform: translateY(-2px);
        }}

        .stat-card.total {{
            border-left: 4px solid var(--md-sys-color-primary);
        }}

        .stat-card.passed {{
            border-left: 4px solid var(--md-sys-color-success);
        }}

        .stat-card.failed {{
            border-left: 4px solid var(--md-sys-color-error);
        }}

        .stat-card.needs-review {{
            border-left: 4px solid #FF9800;
        }}


        .stat-label {{
            font: var(--md-sys-typescale-label-medium);
            color: var(--md-sys-color-on-surface-variant);
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-bottom: 8px;
        }}

        .stat-value {{
            font: var(--md-sys-typescale-headline-large);
        }}

        .stat-card.total .stat-value {{ color: var(--md-sys-color-primary); }}
        .stat-card.passed .stat-value {{ color: var(--md-sys-color-success); }}
        .stat-card.failed .stat-value {{ color: var(--md-sys-color-error); }}
        .stat-card.needs-review .stat-value {{ color: #FF9800; }}

        /* Grounding stat cards */
        .stat-card.grounding-pass {{
            border-left: 4px solid #00897B;
        }}
        .stat-card.grounding-pass .stat-value {{ color: #00897B; }}
        .stat-card.grounding-fail {{
            border-left: 4px solid var(--md-sys-color-error);
        }}
        .stat-card.grounding-fail .stat-value {{ color: var(--md-sys-color-error); }}

        /* Grounding badges */
        .grounding-badge {{
            display: inline-flex;
            align-items: center;
            gap: 4px;
            padding: 2px 10px;
            border-radius: 12px;
            font: var(--md-sys-typescale-label-medium);
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}
        .grounding-badge.pass {{
            background: #E0F2F1;
            color: #00695C;
        }}
        .grounding-badge.fail {{
            background: var(--md-sys-color-error-container);
            color: var(--md-sys-color-on-error-container);
        }}
        .grounding-badge.partial {{
            background: #FFF3E0;
            color: #E65100;
        }}
        .grounding-badge.no_claims, .grounding-badge.unmatched {{
            background: var(--md-sys-color-surface-container-high);
            color: var(--md-sys-color-on-surface-variant);
        }}

        .grounding-cell {{
            display: flex;
            flex-direction: column;
            gap: 6px;
        }}
        .grounding-cell-header {{
            display: flex;
            align-items: center;
            gap: 8px;
        }}
        .grounding-claim-count {{
            font: var(--md-sys-typescale-body-small);
            color: var(--md-sys-color-on-surface-variant);
        }}

        /* Inline claims list */
        .grounding-claims-inline {{
            display: flex;
            flex-direction: column;
            gap: 4px;
            margin-top: 6px;
            max-height: 320px;
            overflow-y: auto;
        }}
        .grounding-claim-row {{
            display: grid;
            grid-template-columns: auto 1fr;
            gap: 4px 8px;
            padding: 5px 8px;
            border-radius: 6px;
            font: var(--md-sys-typescale-body-small);
            align-items: baseline;
        }}
        .grounding-claim-row.pass {{ background: #E8F5E9; }}
        .grounding-claim-row.fail {{ background: #FFEBEE; }}
        .grounding-claim-row.unmatched {{ background: var(--md-sys-color-surface-container-low); }}
        .claim-verdict-attr {{
            display: flex;
            align-items: center;
            gap: 6px;
            grid-column: 1 / -1;
        }}
        .claim-attr {{
            font-weight: 600;
            color: var(--md-sys-color-on-surface);
            word-break: break-word;
        }}
        .claim-details {{
            grid-column: 1 / -1;
            display: flex;
            align-items: baseline;
            gap: 6px;
            flex-wrap: wrap;
            padding-left: 4px;
            color: var(--md-sys-color-on-surface-variant);
            font: var(--md-sys-typescale-body-small);
        }}
        .claim-extracted {{ font-weight: 500; }}
        .claim-gt {{ font-weight: 500; color: var(--md-sys-color-primary); }}
        .claim-delta {{
            font: var(--md-sys-typescale-body-small);
            color: var(--md-sys-color-outline);
        }}
        .claim-method {{
            font: var(--md-sys-typescale-body-small);
            color: var(--md-sys-color-outline);
            font-style: italic;
        }}
        .cell-grounding {{
            min-width: 550px;
        }}

        /* Grounding claims modal table */
        .grounding-claims-table {{
            width: 100%;
            border-collapse: collapse;
            font: var(--md-sys-typescale-body-small);
            margin-top: 12px;
            table-layout: auto;
        }}
        .grounding-claims-table th {{
            background: var(--md-sys-color-surface-container-high);
            font-weight: 600;
            text-align: left;
            padding: 8px 12px;
            border-bottom: 2px solid var(--md-sys-color-outline-variant);
            white-space: nowrap;
        }}
        .grounding-claims-table td {{
            padding: 6px 12px;
            border-bottom: 1px solid var(--md-sys-color-outline-variant);
            vertical-align: top;
        }}
        .grounding-claims-table td:nth-child(1) {{ white-space: nowrap; width: 30px; }}
        .grounding-claims-table td:nth-child(2) {{ min-width: 180px; }}
        .grounding-claims-table td:nth-child(3) {{ white-space: nowrap; }}
        .grounding-claims-table td:nth-child(4) {{ min-width: 140px; }}
        .grounding-claims-table td:nth-child(5) {{ min-width: 140px; }}
        .grounding-claims-table td:nth-child(6) {{ white-space: nowrap; }}
        .grounding-claims-table td:nth-child(7) {{ white-space: nowrap; }}
        .grounding-claims-table td:nth-child(8) {{ max-width: 120px; overflow: hidden; text-overflow: ellipsis; }}
        .grounding-claims-table td:nth-child(9) {{ white-space: nowrap; }}
        .claim-row.pass {{ background: #E8F5E9; }}
        .claim-row.fail {{ background: #FFEBEE; }}
        .claim-row.unmatched {{ background: var(--md-sys-color-surface-container-low); }}
        .claim-verdict {{
            display: inline-block;
            padding: 1px 8px;
            border-radius: 8px;
            font-weight: 600;
            text-transform: uppercase;
            font-size: 11px;
        }}
        .claim-verdict.pass {{ background: #C8E6C9; color: #1B5E20; }}
        .claim-verdict.fail {{ background: #FFCDD2; color: #B71C1C; }}
        .claim-verdict.unmatched {{ background: var(--md-sys-color-surface-container-high); color: var(--md-sys-color-on-surface-variant); }}

        .grounding-summary {{
            display: flex;
            align-items: center;
            gap: 12px;
            margin-bottom: 8px;
        }}

        /* ── Grounding claims card UI ────────────────────────── */
        .gc-header {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 16px;
            flex-wrap: wrap;
            gap: 8px;
        }}
        .gc-stats {{
            display: flex;
            gap: 8px;
            flex-wrap: wrap;
        }}
        .gc-stat {{
            display: inline-flex;
            align-items: center;
            gap: 4px;
            font: var(--md-sys-typescale-label-medium);
            padding: 4px 10px;
            border-radius: 20px;
        }}
        .gc-stat.pass {{ background: #E8F5E9; color: #2E7D32; }}
        .gc-stat.fail {{ background: #FFEBEE; color: #C62828; }}
        .gc-stat.unmatched {{ background: var(--md-sys-color-surface-container-high); color: var(--md-sys-color-on-surface-variant); }}
        html.dark .gc-stat.pass {{ background: #1B5E2033; color: #A5D6A7; }}
        html.dark .gc-stat.fail {{ background: #B71C1C33; color: #EF9A9A; }}
        html.dark .gc-stat.unmatched {{ background: rgba(255,255,255,0.06); color: var(--md-sys-color-on-surface-variant); }}

        .gc-group-label {{
            font: var(--md-sys-typescale-label-medium);
            text-transform: uppercase;
            letter-spacing: 0.8px;
            color: var(--md-sys-color-on-surface-variant);
            margin: 16px 0 8px;
            padding-bottom: 4px;
            border-bottom: 1px solid var(--md-sys-color-outline-variant);
        }}

        .gc-card {{
            border-radius: 10px;
            border: 1px solid var(--md-sys-color-outline-variant);
            border-left-width: 4px;
            margin-bottom: 10px;
            overflow: hidden;
            background: var(--md-sys-color-surface);
        }}
        .gc-card.pass {{ border-left-color: #43A047; }}
        .gc-card.fail {{ border-left-color: var(--md-sys-color-error); }}
        .gc-card.partial {{ border-left-color: #FB8C00; }}
        .gc-card.unmatched {{ border-left-color: var(--md-sys-color-outline); }}
        html.dark .gc-card {{ background: var(--md-sys-color-surface-container); }}

        .gc-card-top {{
            display: flex;
            align-items: flex-start;
            justify-content: space-between;
            gap: 8px;
            padding: 12px 14px 8px;
        }}
        .gc-claim-text {{
            font: var(--md-sys-typescale-body-medium);
            color: var(--md-sys-color-on-surface);
            flex: 1;
            line-height: 1.5;
        }}
        .gc-verdict-pill {{
            flex-shrink: 0;
            font: var(--md-sys-typescale-label-medium);
            font-weight: 600;
            padding: 3px 10px;
            border-radius: 12px;
            text-transform: uppercase;
            letter-spacing: 0.4px;
        }}
        .gc-verdict-pill.pass {{ background: #E8F5E9; color: #2E7D32; }}
        .gc-verdict-pill.fail {{ background: #FFEBEE; color: #C62828; }}
        .gc-verdict-pill.partial {{ background: #FFF3E0; color: #E65100; }}
        .gc-verdict-pill.unmatched {{ background: var(--md-sys-color-surface-container-high); color: var(--md-sys-color-on-surface-variant); }}
        html.dark .gc-verdict-pill.pass {{ background: #1B5E2033; color: #A5D6A7; }}
        html.dark .gc-verdict-pill.fail {{ background: #B71C1C33; color: #EF9A9A; }}
        html.dark .gc-verdict-pill.partial {{ background: #E6510033; color: #FFCC80; }}
        html.dark .gc-verdict-pill.unmatched {{ background: rgba(255,255,255,0.06); color: var(--md-sys-color-on-surface-variant); }}

        .gc-card-body {{
            padding: 4px 14px 12px;
            display: flex;
            flex-direction: column;
            gap: 6px;
        }}
        .gc-row {{
            display: grid;
            grid-template-columns: 100px 1fr;
            gap: 4px 8px;
            font: var(--md-sys-typescale-body-small);
            align-items: baseline;
        }}
        .gc-label {{
            font-weight: 500;
            color: var(--md-sys-color-on-surface-variant);
            white-space: nowrap;
        }}
        .gc-value {{
            color: var(--md-sys-color-on-surface);
            word-break: break-word;
        }}
        .gc-value.gt-value {{
            font-weight: 500;
        }}
        .gc-method-chip {{
            display: inline-block;
            font: var(--md-sys-typescale-label-medium);
            font-family: monospace;
            background: var(--md-sys-color-surface-container-high);
            color: var(--md-sys-color-on-surface-variant);
            padding: 1px 6px;
            border-radius: 4px;
            font-size: 11px;
        }}
        .gc-sql {{
            margin-top: 4px;
            background: var(--md-sys-color-surface-container-highest);
            border-radius: 6px;
            padding: 8px 10px;
            font-family: 'JetBrains Mono', monospace;
            font-size: 11px;
            color: var(--md-sys-color-on-surface-variant);
            white-space: pre-wrap;
            word-break: break-all;
            border: 1px solid var(--md-sys-color-outline-variant);
        }}
        html.dark .gc-sql {{
            background: rgba(0,0,0,0.3);
            color: #A8B5C8;
        }}
        .gc-explanation {{
            font: var(--md-sys-typescale-body-small);
            color: var(--md-sys-color-on-surface-variant);
            font-style: italic;
            margin-top: 2px;
        }}

        /* Legend */
        .legend-container {{
            margin: 0 0 24px;
            padding: 0 24px;
        }}

        .legend-card {{
            background: var(--md-sys-color-surface);
            border-radius: var(--md-sys-shape-corner-extra-large);
            border: 1px solid var(--md-sys-color-outline-variant);
            overflow: hidden;
            box-shadow: 0 1px 3px rgba(0,0,0,0.08);
        }}

        .legend-header {{
            background: linear-gradient(135deg, var(--md-sys-color-primary-container) 0%, var(--md-sys-color-surface-container) 100%);
            padding: 16px 24px;
            border-bottom: 1px solid var(--md-sys-color-outline-variant);
            display: flex;
            align-items: center;
            gap: 12px;
        }}

        .legend-header .material-icons {{
            color: var(--md-sys-color-primary);
            font-size: 24px;
        }}

        .legend-header-text {{
            font: var(--md-sys-typescale-title-medium);
            color: var(--md-sys-color-on-surface);
            font-weight: 600;
        }}

        .legend-items {{
            display: flex;
            flex-direction: column;
        }}

        .legend-item {{
            display: grid;
            grid-template-columns: 160px 1fr;
            gap: 24px;
            align-items: start;
            padding: 20px 24px;
            border-bottom: 1px solid var(--md-sys-color-surface-container-high);
            transition: background 0.15s ease;
        }}

        .legend-item:last-child {{
            border-bottom: none;
        }}

        .legend-item:hover {{
            background: var(--md-sys-color-surface-container-lowest);
        }}

        .legend-badge {{
            display: inline-flex;
            align-items: center;
            gap: 8px;
            padding: 10px 16px;
            border-radius: var(--md-sys-shape-corner-full);
            font: var(--md-sys-typescale-label-large);
            font-weight: 600;
            justify-content: center;
            box-shadow: 0 1px 2px rgba(0,0,0,0.1);
            white-space: nowrap;
        }}

        .legend-badge.passed {{
            background: linear-gradient(135deg, #E8F5E9 0%, #C8E6C9 100%);
            color: #1B5E20;
        }}

        .legend-badge.failed {{
            background: linear-gradient(135deg, #FFEBEE 0%, #FFCDD2 100%);
            color: #B71C1C;
        }}

        .legend-badge.needs-review {{
            background: linear-gradient(135deg, #FFF8E1 0%, #FFECB3 100%);
            color: #E65100;
        }}

        .legend-badge .material-icons {{
            font-size: 18px;
        }}

        .legend-content {{
            display: flex;
            flex-direction: column;
            gap: 12px;
        }}

        .legend-conditions {{
            display: flex;
            align-items: center;
            gap: 8px;
            flex-wrap: wrap;
        }}

        .legend-tag {{
            display: inline-flex;
            align-items: center;
            gap: 4px;
            padding: 4px 10px;
            border-radius: var(--md-sys-shape-corner-small);
            font: var(--md-sys-typescale-label-medium);
            font-weight: 500;
        }}

        .legend-tag.success {{
            background: #E8F5E9;
            color: #2E7D32;
        }}

        .legend-tag.error {{
            background: #FFEBEE;
            color: #C62828;
        }}

        .legend-tag.warning {{
            background: #FFF3E0;
            color: #E65100;
        }}

        .legend-tag.any {{
            background: var(--md-sys-color-surface-container-high);
            color: var(--md-sys-color-on-surface-variant);
        }}

        .legend-tag .material-icons {{
            font-size: 14px;
        }}

        .legend-plus {{
            color: var(--md-sys-color-outline);
            font-weight: 500;
            font-size: 14px;
        }}

        .legend-description {{
            font: var(--md-sys-typescale-body-small);
            color: var(--md-sys-color-on-surface-variant);
            line-height: 1.6;
        }}

        .legend-action {{
            display: inline-flex;
            align-items: center;
            gap: 4px;
            font: var(--md-sys-typescale-label-medium);
            color: var(--md-sys-color-primary);
            font-weight: 500;
        }}

        .legend-action .material-icons {{
            font-size: 16px;
        }}

        /* Run Environment */
        .env-container {{
            margin: 0 0 24px;
            padding: 0 24px;
        }}

        .env-card {{
            background: var(--md-sys-color-surface);
            border-radius: var(--md-sys-shape-corner-extra-large);
            border: 1px solid var(--md-sys-color-outline-variant);
            overflow: hidden;
            box-shadow: 0 1px 3px rgba(0,0,0,0.08);
        }}

        .env-header {{
            background: linear-gradient(135deg, var(--md-sys-color-secondary-container) 0%, var(--md-sys-color-surface-container) 100%);
            padding: 16px 24px;
            border-bottom: 1px solid var(--md-sys-color-outline-variant);
            display: flex;
            align-items: center;
            gap: 12px;
        }}

        .env-header .material-icons {{
            color: var(--md-sys-color-secondary);
            font-size: 24px;
        }}

        .env-header-text {{
            font: var(--md-sys-typescale-title-medium);
            color: var(--md-sys-color-on-surface);
            font-weight: 600;
        }}

        .env-items {{
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 0;
            padding: 16px 24px;
        }}

        .env-item {{
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 8px 20px 8px 0;
            margin-right: 20px;
            border-right: 1px solid var(--md-sys-color-outline-variant);
        }}

        .env-item:last-child {{
            border-right: none;
            margin-right: 0;
        }}

        .env-item .material-icons {{
            font-size: 18px;
            color: var(--md-sys-color-on-surface-variant);
        }}

        .env-item-label {{
            font: var(--md-sys-typescale-label-medium);
            color: var(--md-sys-color-on-surface-variant);
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-right: 6px;
        }}

        .env-item-value {{
            font: var(--md-sys-typescale-label-large);
            color: var(--md-sys-color-on-surface);
            font-weight: 500;
        }}

        .env-badge {{
            display: inline-flex;
            align-items: center;
            padding: 4px 12px;
            border-radius: var(--md-sys-shape-corner-full);
            font: var(--md-sys-typescale-label-large);
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}

        .env-badge.dev    {{ background: #E3F2FD; color: #1565C0; }}
        .env-badge.stage  {{ background: #FFF3E0; color: #E65100; }}
        .env-badge.prod   {{ background: #E8F5E9; color: #1B5E20; }}
        .env-badge.feature {{ background: #EDE7F6; color: #4527A0; }}
        .env-badge.unknown {{ background: var(--md-sys-color-surface-container-high); color: var(--md-sys-color-on-surface-variant); }}

        /* Filter */
        .filter-container {{
            margin: 0 0 24px;
            padding: 0 24px;
        }}

        .filter-card {{
            display: inline-flex;
            align-items: center;
            gap: 16px;
            background: var(--md-sys-color-surface);
            border: 1px solid var(--md-sys-color-outline-variant);
            border-radius: var(--md-sys-shape-corner-extra-large);
            padding: 12px 20px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.08);
        }}

        .filter-icon {{
            display: flex;
            align-items: center;
            justify-content: center;
            width: 40px;
            height: 40px;
            background: var(--md-sys-color-primary-container);
            border-radius: var(--md-sys-shape-corner-full);
            color: var(--md-sys-color-on-primary-container);
        }}

        .filter-icon .material-icons {{
            font-size: 20px;
        }}

        .filter-field {{
            display: flex;
            align-items: center;
            gap: 12px;
        }}

        .filter-field label {{
            font: var(--md-sys-typescale-label-large);
            color: var(--md-sys-color-on-surface-variant);
            font-weight: 500;
        }}

        .filter-select-wrapper {{
            position: relative;
            display: inline-flex;
            align-items: center;
        }}

        .filter-field select {{
            appearance: none;
            -webkit-appearance: none;
            padding: 10px 40px 10px 16px;
            background: linear-gradient(135deg, var(--md-sys-color-surface-container-low) 0%, var(--md-sys-color-surface-container) 100%);
            border: 1px solid var(--md-sys-color-outline-variant);
            border-radius: var(--md-sys-shape-corner-full);
            font: var(--md-sys-typescale-label-large);
            font-weight: 500;
            color: var(--md-sys-color-on-surface);
            cursor: pointer;
            transition: all 0.2s ease;
            min-width: 160px;
        }}

        .filter-select-wrapper::after {{
            content: 'expand_more';
            font-family: 'Material Icons';
            position: absolute;
            right: 12px;
            pointer-events: none;
            color: var(--md-sys-color-on-surface-variant);
            font-size: 20px;
        }}

        .filter-field select:hover {{
            background: linear-gradient(135deg, var(--md-sys-color-surface-container) 0%, var(--md-sys-color-surface-container-high) 100%);
            border-color: var(--md-sys-color-outline);
        }}

        .filter-field select:focus {{
            outline: none;
            border-color: var(--md-sys-color-primary);
            box-shadow: 0 0 0 3px rgba(103, 80, 164, 0.15);
        }}

        .filter-field select option {{
            padding: 12px;
            background: var(--md-sys-color-surface);
        }}

        /* Table Container */
        .table-container {{
            max-width: none;
            margin: 0;
            padding: 0 24px 48px;
        }}

        .table-scroll {{
            overflow-x: auto;
            -webkit-overflow-scrolling: touch;
            border-radius: var(--md-sys-shape-corner-large);
            box-shadow: var(--md-sys-elevation-1);
        }}

        .results-table {{
            min-width: 4600px;
            border-collapse: collapse;
            background: var(--md-sys-color-surface);
        }}

        .results-table thead {{
            background: var(--md-sys-color-surface-container);
        }}

        .results-table th {{
            font: var(--md-sys-typescale-label-large);
            color: var(--md-sys-color-on-surface-variant);
            text-align: left;
            padding: 14px 16px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            white-space: nowrap;
            border-bottom: 1px solid var(--md-sys-color-outline-variant);
        }}

        .results-table th:nth-child(7),
        .results-table th:nth-child(8) {{
            text-align: center;
        }}

        .results-table td {{
            padding: 14px 16px;
            border-bottom: 1px solid var(--md-sys-color-outline-variant);
            vertical-align: top;
        }}

        .results-table tbody tr {{
            transition: background 0.15s;
        }}

        .results-table tbody tr:hover {{
            background: var(--md-sys-color-surface-container-low);
        }}

        /* Failed rows — no background tint, just the status badge indicates failure */

        /* Status Badge */
        .status-badge {{
            display: inline-flex;
            align-items: center;
            gap: 8px;
            padding: 8px 14px;
            border-radius: var(--md-sys-shape-corner-full);
            font: var(--md-sys-typescale-label-medium);
            font-weight: 600;
            box-shadow: 0 1px 2px rgba(0,0,0,0.1);
            white-space: nowrap;
        }}

        .status-badge.passed {{
            background: linear-gradient(135deg, #E8F5E9 0%, #C8E6C9 100%);
            color: #1B5E20;
        }}

        .status-badge.failed {{
            background: linear-gradient(135deg, #FFEBEE 0%, #FFCDD2 100%);
            color: #B71C1C;
        }}

        .status-badge.needs-review {{
            background: linear-gradient(135deg, #FFF8E1 0%, #FFECB3 100%);
            color: #E65100;
        }}

        .status-badge .material-icons {{
            font-size: 18px;
        }}

        /* E2E Latency Cell */
        .cell-latency {{
            min-width: 100px;
            max-width: 140px;
            text-align: center;
            vertical-align: middle;
        }}

        .latency-display {{
            display: flex;
            flex-direction: column;
            align-items: center;
            gap: 2px;
            padding: 6px 8px;
            border-radius: 6px;
            background: var(--md-sys-color-surface-container);
        }}

        .latency-total {{
            font: var(--md-sys-typescale-body-small);
            font-weight: 600;
            font-variant-numeric: tabular-nums;
        }}

        .latency-avg {{
            font-size: 10px;
            color: var(--md-sys-color-on-surface-variant);
            font-style: italic;
        }}

        .latency-turns {{
            font-size: 10px;
            color: var(--md-sys-color-on-surface-variant);
        }}

        .latency-breakdown {{
            display: flex;
            flex-wrap: wrap;
            gap: 2px;
            justify-content: center;
            margin-top: 2px;
        }}

        .latency-turn {{
            font-size: 9px;
            color: var(--md-sys-color-on-surface-variant);
            background: var(--md-sys-color-surface);
            padding: 1px 4px;
            border-radius: 3px;
            font-variant-numeric: tabular-nums;
        }}

        /* Latency color - neutral blue */
        .latency-good,
        .latency-moderate,
        .latency-slow {{
            background: linear-gradient(135deg, #E3F2FD 0%, #BBDEFB 100%);
        }}

        .latency-good .latency-total,
        .latency-moderate .latency-total,
        .latency-slow .latency-total {{
            color: #1565C0;
        }}

        .latency-na {{
            font: var(--md-sys-typescale-body-small);
            color: var(--md-sys-color-on-surface-variant);
            font-style: italic;
        }}

        /* Cell Content */
        .cell-prompt {{
            min-width: 420px;
            max-width: 600px;
            word-wrap: break-word;
            overflow-wrap: break-word;
        }}

        .prompt-id {{
            font: var(--md-sys-typescale-label-medium);
            color: var(--md-sys-color-primary);
            margin-bottom: 4px;
        }}

        .prompt-text {{
            font: var(--md-sys-typescale-body-small);
            color: var(--md-sys-color-on-surface);
            white-space: pre-wrap;
            word-break: break-word;
            line-height: 1.5;
            max-height: 400px;
            overflow-y: auto;
            padding-right: 4px;
        }}
        
        /* Scrollbar for prompt text */
        .prompt-text::-webkit-scrollbar {{
            width: 8px;
        }}

        .prompt-text::-webkit-scrollbar-track {{
            background: var(--md-sys-color-surface-container);
            border-radius: 4px;
        }}

        .prompt-text::-webkit-scrollbar-thumb {{
            background: var(--md-sys-color-primary);
            border-radius: 4px;
        }}

        .prompt-text::-webkit-scrollbar-thumb:hover {{
            background: var(--md-sys-color-primary-container);
        }}

        .cell-response {{
            min-width: 650px;
            max-width: 950px;
            position: relative;
            word-wrap: break-word;
            overflow-wrap: break-word;
        }}

        .response-text {{
            font: var(--md-sys-typescale-body-small);
            color: var(--md-sys-color-on-surface);
            max-height: 400px;
            overflow-y: auto;
            padding-right: 4px;
        }}

        /* Markdown rendered content inside response cells */
        .response-text h1,
        .response-text h2,
        .response-text h3,
        .response-text h4 {{
            font-weight: 600;
            margin: 8px 0 4px;
            line-height: 1.4;
            color: var(--md-sys-color-on-surface);
        }}
        .response-text h1 {{ font-size: 16px; }}
        .response-text h2 {{ font-size: 15px; }}
        .response-text h3,
        .response-text h4 {{ font-size: 14px; }}
        .response-text p {{
            margin-bottom: 6px;
            line-height: 1.5;
        }}
        .response-text p:last-child {{ margin-bottom: 0; }}
        .response-text ul,
        .response-text ol {{
            padding-left: 18px;
            margin-bottom: 6px;
        }}
        .response-text li {{ margin-bottom: 2px; line-height: 1.5; }}
        .response-text strong {{ font-weight: 600; }}
        .response-text em {{ font-style: italic; }}
        .response-text code {{
            font-family: 'JetBrains Mono', monospace;
            font-size: 13px;
            background: var(--md-sys-color-surface-container-high);
            padding: 1px 4px;
            border-radius: 4px;
        }}
        .response-text pre {{
            background: var(--md-sys-color-surface-container-high);
            border-radius: var(--md-sys-shape-corner-small);
            padding: 10px 12px;
            overflow-x: auto;
            margin-bottom: 6px;
        }}
        .response-text pre code {{
            background: none;
            padding: 0;
        }}
        .response-text a {{
            color: var(--md-sys-color-primary);
            text-decoration: underline;
        }}
        .response-text hr {{
            border: none;
            border-top: 1px solid var(--md-sys-color-outline-variant);
            margin: 8px 0;
        }}

        /* Scrollbar styling for response column */
        .response-text::-webkit-scrollbar {{
            width: 8px;
        }}

        .response-text::-webkit-scrollbar-track {{
            background: var(--md-sys-color-surface-container);
            border-radius: 4px;
        }}

        .response-text::-webkit-scrollbar-thumb {{
            background: var(--md-sys-color-primary);
            border-radius: 4px;
        }}

        .response-text::-webkit-scrollbar-thumb:hover {{
            background: var(--md-sys-color-primary-container);
        }}

        .copyable-cell {{
            position: relative;
        }}

        .copy-icon {{
            position: absolute;
            top: 8px;
            right: 8px;
            width: 20px;
            height: 20px;
            display: flex;
            align-items: center;
            justify-content: center;
            background: var(--md-sys-color-surface-container-highest);
            border-radius: var(--md-sys-shape-corner-small);
            cursor: pointer;
            opacity: 0;
            transition: opacity 0.2s, background 0.2s;
            box-shadow: var(--md-sys-elevation-1);
            z-index: 10;
        }}

        .copy-icon .material-icons {{
            font-size: 13px;
            color: var(--md-sys-color-on-surface-variant);
        }}

        .copyable-cell:hover .copy-icon {{
            opacity: 1;
        }}

        .copy-icon:hover {{
            background: var(--md-sys-color-primary-container);
        }}

        .copy-icon:hover .material-icons {{
            color: var(--md-sys-color-on-primary-container);
        }}

        .copy-icon:active {{
            transform: scale(0.95);
        }}

        .cell-tooling {{
            min-width: 380px;
            max-width: 500px;
            word-wrap: break-word;
            overflow-wrap: break-word;
        }}

        .tooling-content {{
            font: var(--md-sys-typescale-body-small);
            color: var(--md-sys-color-on-surface);
        }}

        .cell-tool-errors {{
            min-width: 280px;
            max-width: 500px;
            word-wrap: break-word;
            overflow-wrap: break-word;
        }}

        .tool-errors-text {{
            font: var(--md-sys-typescale-body-small);
            color: var(--md-sys-color-error);
            white-space: pre-wrap;
            max-height: 400px;
            overflow-y: auto;
            padding-right: 4px;
        }}

        .tool-errors-text::-webkit-scrollbar {{
            width: 8px;
        }}

        .tool-errors-text::-webkit-scrollbar-track {{
            background: var(--md-sys-color-surface-container);
            border-radius: 4px;
        }}

        .tool-errors-text::-webkit-scrollbar-thumb {{
            background: var(--md-sys-color-primary);
            border-radius: 4px;
        }}

        .tool-errors-empty {{
            color: var(--md-sys-color-on-surface-variant);
            font-style: italic;
            text-align: center;
        }}

        .cell-reasoning {{
            min-width: 700px;
            max-width: 1100px;
            position: relative;
            word-wrap: break-word;
            overflow-wrap: break-word;
        }}

        .reasoning-text {{
            font: var(--md-sys-typescale-body-small);
            color: var(--md-sys-color-on-surface);
            white-space: pre-wrap;
            max-height: 400px;
            overflow-y: auto;
            padding-right: 4px;
        }}

        /* Scrollbar styling for reasoning column */
        .reasoning-text::-webkit-scrollbar {{
            width: 8px;
        }}

        .reasoning-text::-webkit-scrollbar-track {{
            background: var(--md-sys-color-surface-container);
            border-radius: 4px;
        }}

        .reasoning-text::-webkit-scrollbar-thumb {{
            background: var(--md-sys-color-primary);
            border-radius: 4px;
        }}

        .reasoning-text::-webkit-scrollbar-thumb:hover {{
            background: var(--md-sys-color-primary-container);
        }}

        .tooling-tools {{
            display: flex;
            flex-wrap: wrap;
            gap: 4px;
            margin-bottom: 4px;
        }}

        .tool-chip {{
            display: inline-flex;
            align-items: center;
            padding: 2px 10px;
            border-radius: var(--md-sys-shape-corner-small);
            font: var(--md-sys-typescale-body-small);
            white-space: nowrap;
        }}

        .tool-chip.success {{
            background: var(--md-sys-color-success-container);
            color: var(--md-sys-color-on-success-container);
        }}

        .tool-chip.error {{
            background: var(--md-sys-color-error-container);
            color: var(--md-sys-color-on-error-container);
        }}

        .tooling-error {{
            display: flex;
            align-items: flex-start;
            gap: 6px;
            padding: 8px;
            background: var(--md-sys-color-error-container);
            border-radius: var(--md-sys-shape-corner-small);
            color: var(--md-sys-color-on-error-container);
            font: var(--md-sys-typescale-body-small);
            margin-top: 4px;
        }}

        .tooling-error .material-icons {{
            font-size: 18px;
            color: var(--md-sys-color-error);
            flex-shrink: 0;
        }}

        .tooling-error-text {{
            flex: 1;
            max-height: 100px;
            overflow-y: auto;
            white-space: pre-wrap;
            word-break: break-word;
        }}

        .tooling-error-text::-webkit-scrollbar {{
            width: 4px;
        }}

        .tooling-error-text::-webkit-scrollbar-track {{
            background: rgba(179, 38, 30, 0.1);
            border-radius: 2px;
        }}

        .tooling-error-text::-webkit-scrollbar-thumb {{
            background: rgba(179, 38, 30, 0.3);
            border-radius: 2px;
        }}

        .cell-actions {{
            white-space: nowrap;
        }}

        .action-buttons {{
            display: flex;
            gap: 8px;
        }}

        /* Material Buttons */
        .md-button {{
            display: inline-flex;
            align-items: center;
            gap: 8px;
            padding: 10px 16px;
            border: none;
            border-radius: var(--md-sys-shape-corner-medium);
            font: var(--md-sys-typescale-label-large);
            cursor: pointer;
            transition: all 0.2s;
        }}

        .md-button .material-icons {{
            font-size: 18px;
        }}

        .md-button-filled {{
            background: var(--md-sys-color-primary);
            color: var(--md-sys-color-on-primary);
        }}

        .md-button-filled:hover {{
            box-shadow: var(--md-sys-elevation-1);
            filter: brightness(1.1);
        }}

        .md-button-tonal {{
            background: var(--md-sys-color-secondary-container);
            color: var(--md-sys-color-on-secondary-container);
        }}

        .md-button-tonal:hover {{
            box-shadow: var(--md-sys-elevation-1);
            filter: brightness(0.95);
        }}

        .md-button-outlined {{
            background: transparent;
            color: var(--md-sys-color-primary);
            border: 1px solid var(--md-sys-color-outline);
        }}

        .md-button-outlined:hover {{
            background: var(--md-sys-color-primary-container);
        }}

        /* Modal Dialog */
        .modal-overlay {{
            display: none;
            position: fixed;
            top: 0;
            left: 0;
            right: 0;
            bottom: 0;
            background: rgba(0, 0, 0, 0.4);
            z-index: 1000;
            animation: fadeIn 0.2s ease-out;
        }}

        .modal-overlay.active {{
            display: flex;
            align-items: center;
            justify-content: center;
        }}

        @keyframes fadeIn {{
            from {{ opacity: 0; }}
            to {{ opacity: 1; }}
        }}

        .modal-dialog {{
            background: var(--md-sys-color-surface);
            border-radius: var(--md-sys-shape-corner-extra-large);
            width: 90%;
            max-width: 900px;
            max-height: 85vh;
            display: flex;
            flex-direction: column;
            box-shadow: var(--md-sys-elevation-3);
            animation: slideUp 0.3s ease-out;
        }}
        .modal-dialog.modal-wide {{
            max-width: 1200px;
        }}

        @keyframes slideUp {{
            from {{ transform: translateY(20px); opacity: 0; }}
            to {{ transform: translateY(0); opacity: 1; }}
        }}

        .modal-header {{
            display: flex;
            align-items: center;
            padding: 24px;
            border-bottom: 1px solid var(--md-sys-color-outline-variant);
        }}

        .modal-header h2 {{
            font: var(--md-sys-typescale-title-large);
            color: var(--md-sys-color-on-surface);
            flex: 1;
        }}

        .modal-close {{
            width: 40px;
            height: 40px;
            border: none;
            background: transparent;
            border-radius: 50%;
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            color: var(--md-sys-color-on-surface-variant);
            transition: background 0.2s;
        }}

        .modal-close:hover {{
            background: var(--md-sys-color-surface-container-highest);
        }}

        .modal-body {{
            flex: 1;
            overflow-y: auto;
            padding: 24px;
        }}

        /* Trajectory/Conversation Items */
        .message-list {{
            display: flex;
            flex-direction: column;
            gap: 16px;
        }}

        .message-item {{
            border-radius: var(--md-sys-shape-corner-medium);
            padding: 16px;
            position: relative;
        }}

        .message-item.system {{
            background: var(--md-sys-color-surface-container);
            border-left: 4px solid var(--md-sys-color-outline);
        }}

        .message-item.user {{
            background: var(--md-sys-color-primary-container);
            border-left: 4px solid var(--md-sys-color-primary);
        }}

        .message-item.assistant {{
            background: var(--md-sys-color-secondary-container);
            border-left: 4px solid var(--md-sys-color-secondary);
        }}

        .message-item.tool_call {{
            background: var(--md-sys-color-tertiary-container);
            border-left: 4px solid var(--md-sys-color-tertiary);
        }}

        .message-item.tool_result {{
            background: var(--md-sys-color-surface-container-high);
            border-left: 4px solid var(--md-sys-color-outline);
        }}

        .message-label {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            font: var(--md-sys-typescale-label-medium);
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-bottom: 8px;
        }}

        .message-item.system .message-label {{ color: var(--md-sys-color-on-surface-variant); }}
        .message-item.user .message-label {{ color: var(--md-sys-color-on-primary-container); }}
        .message-item.assistant .message-label {{ color: var(--md-sys-color-on-secondary-container); }}
        .message-item.tool_call .message-label {{ color: var(--md-sys-color-on-tertiary-container); }}
        .message-item.tool_result .message-label {{ color: var(--md-sys-color-on-surface-variant); }}

        .message-content {{
            font: var(--md-sys-typescale-body-medium);
            word-break: break-word;
        }}

        /* Markdown rendered content in assistant conversation messages */
        .message-item.assistant .message-content h1,
        .message-item.assistant .message-content h2,
        .message-item.assistant .message-content h3,
        .message-item.assistant .message-content h4 {{
            font-weight: 600;
            margin: 8px 0 4px;
            line-height: 1.4;
        }}
        .message-item.assistant .message-content h1 {{ font-size: 17px; }}
        .message-item.assistant .message-content h2 {{ font-size: 16px; }}
        .message-item.assistant .message-content h3,
        .message-item.assistant .message-content h4 {{ font-size: 15px; }}
        .message-item.assistant .message-content p {{
            margin-bottom: 8px;
            line-height: 1.5;
        }}
        .message-item.assistant .message-content p:last-child {{ margin-bottom: 0; }}
        .message-item.assistant .message-content ul,
        .message-item.assistant .message-content ol {{
            padding-left: 20px;
            margin-bottom: 8px;
        }}
        .message-item.assistant .message-content li {{ margin-bottom: 3px; line-height: 1.5; }}
        .message-item.assistant .message-content strong {{ font-weight: 600; }}
        .message-item.assistant .message-content em {{ font-style: italic; }}
        .message-item.assistant .message-content code {{
            font-family: 'JetBrains Mono', monospace;
            font-size: 14px;
            background: rgba(0,0,0,0.08);
            padding: 2px 5px;
            border-radius: 4px;
        }}
        .message-item.assistant .message-content pre {{
            background: rgba(0,0,0,0.06);
            border-radius: var(--md-sys-shape-corner-small);
            padding: 12px;
            overflow-x: auto;
            margin-bottom: 8px;
        }}
        .message-item.assistant .message-content pre code {{
            background: none;
            padding: 0;
        }}
        /* User messages stay as plain text — they are not markdown */
        .message-item.user .message-content {{
            white-space: pre-wrap;
        }}

        .message-item.tool_call .message-content,
        .message-item.tool_result .message-content {{
            font-family: 'JetBrains Mono', monospace;
            font-size: 13px;
            background: rgba(0, 0, 0, 0.05);
            padding: 12px;
            border-radius: var(--md-sys-shape-corner-small);
            overflow-x: auto;
        }}

        /* JSON Viewer */
        .json-viewer {{
            display: flex;
            flex-direction: column;
            gap: 16px;
        }}

        .json-toolbar {{
            display: flex;
            justify-content: flex-end;
        }}

        .json-content {{
            background: #FFFDE7;
            color: #1a1a1a;
            padding: 20px;
            border-radius: var(--md-sys-shape-corner-medium);
            font-family: 'JetBrains Mono', monospace;
            font-size: 13px;
            line-height: 1.6;
            overflow: auto;
            max-height: 60vh;
            white-space: pre-wrap;
            word-break: break-word;
        }}

        /* Multi-turn Response Log */
        .turn-response {{
            margin-bottom: 24px;
            border: 1px solid var(--md-sys-color-outline-variant);
            border-radius: var(--md-sys-shape-corner-medium);
            overflow: hidden;
        }}

        .turn-response:last-child {{
            margin-bottom: 0;
        }}

        .turn-header {{
            background: var(--md-sys-color-surface-container-high);
            padding: 12px 16px;
            border-bottom: 1px solid var(--md-sys-color-outline-variant);
        }}

        .turn-badge {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            background: var(--md-sys-color-primary);
            color: var(--md-sys-color-on-primary);
            padding: 4px 12px;
            border-radius: 16px;
            font: var(--md-sys-typescale-label-medium);
            font-weight: 600;
        }}

        .turn-response .json-viewer {{
            gap: 0;
        }}

        .turn-response .json-content {{
            border-radius: 0;
            max-height: 400px;
        }}

        /* Empty State */
        .empty-state {{
            text-align: center;
            padding: 48px;
            color: var(--md-sys-color-on-surface-variant);
        }}

        .empty-state .material-icons {{
            font-size: 64px;
            margin-bottom: 16px;
            opacity: 0.5;
        }}

        /* Footer */
        .footer {{
            max-width: 1900px;
            margin: 0 auto;
            padding: 24px;
            text-align: center;
            font: var(--md-sys-typescale-body-small);
            color: var(--md-sys-color-on-surface-variant);
            border-top: 1px solid var(--md-sys-color-outline-variant);
        }}

        /* Inline reasoning helpers */
        .reason-title {{ color: #2E7D32; }}
        .reason-link {{ color: #4f46e5; }}
        .checkmark-pass {{ color: #2E7D32; }}
        .checkmark-fail {{ color: #B71C1C; }}
        .failure-type-badge.objective {{ color: #B71C1C; background: #FFEBEE; border: 1px solid #B71C1C33; }}
        .failure-type-badge.subjective {{ color: #E65100; background: #FFF3E0; border: 1px solid #E6510033; }}

        /* Scrollbar - Material Design 3 style */
        ::-webkit-scrollbar {{
            width: 6px;
            height: 6px;
        }}

        ::-webkit-scrollbar-track {{
            background: transparent;
            border-radius: 3px;
        }}

        ::-webkit-scrollbar-thumb {{
            background: rgba(103, 80, 164, 0.3);
            border-radius: 3px;
            transition: background 0.2s;
        }}

        ::-webkit-scrollbar-thumb:hover {{
            background: rgba(103, 80, 164, 0.5);
        }}

        /* Scrollbar for response text cells */
    </style>
</head>
<body>
    <!-- App Bar -->
    <header class="app-bar">
        <div class="app-bar-content">
            <h1>
                <span class="material-icons">smart_toy</span>
                Results
            </h1>
            <span class="app-bar-meta">Generated {datetime.now().strftime('%b %d, %Y at %H:%M:%S')}</span>
        </div>
    </header>

    <!-- Stats -->
    <section class="stats-container">
        <div class="stat-card total">
            <div class="stat-label">Total Scenarios</div>
            <div class="stat-value">{total}</div>
        </div>
        <div class="stat-card passed">
            <div class="stat-label">Passed</div>
            <div class="stat-value">{passed}</div>
        </div>
        <div class="stat-card failed">
            <div class="stat-label">Failed</div>
            <div class="stat-value">{failed}</div>
        </div>
        <div class="stat-card needs-review">
            <div class="stat-label">Needs Review</div>
            <div class="stat-value">{needs_review}</div>
        </div>
        {grounding_stats_html}
    </section>

    <!-- Legend -->
    <section class="legend-container">
        <div class="legend-card">
            <div class="legend-header">
                <span class="material-icons">info</span>
                <span class="legend-header-text">Status Guide</span>
            </div>
            <div class="legend-items">
                <div class="legend-item">
                    <div class="legend-badge passed">
                        <span class="material-icons">check_circle</span>
                        Passed
                    </div>
                    <div class="legend-content">
                        <div class="legend-conditions">
                            <span class="legend-tag success"><span class="material-icons">build</span> Tools OK</span>
                            <span class="legend-plus">+</span>
                            <span class="legend-tag success"><span class="material-icons">gavel</span> Judge Passed</span>
                        </div>
                        <div class="legend-description">
                            All tools executed successfully with no errors and the LLM judge approved the response. No action needed.
                        </div>
                    </div>
                </div>
                <div class="legend-item">
                    <div class="legend-badge failed">
                        <span class="material-icons">cancel</span>
                        Failed
                    </div>
                    <div class="legend-content">
                        <div class="legend-conditions">
                            <span class="legend-tag success"><span class="material-icons">build</span> Tools OK</span>
                            <span class="legend-plus">+</span>
                            <span class="legend-tag error"><span class="material-icons">gavel</span> Objective Failure</span>
                        </div>
                        <div class="legend-description">
                            Agent gave wrong data, hallucinated facts, refused to help, or went off-topic. Human review required.
                            <br><span class="legend-action"><span class="material-icons">arrow_forward</span> Check Judge Reasoning for details</span>
                        </div>
                    </div>
                </div>
                <div class="legend-item">
                    <div class="legend-badge needs-review">
                        <span class="material-icons">rate_review</span>
                        Needs Review
                    </div>
                    <div class="legend-content">
                        <div class="legend-conditions">
                            <span class="legend-tag error"><span class="material-icons">build</span> Tool Error</span>
                            <span style="margin: 0 8px; color: var(--md-sys-color-outline);">or</span>
                            <span class="legend-tag warning"><span class="material-icons">gavel</span> Subjective Failure</span>
                        </div>
                        <div class="legend-description">
                            Tool errors occurred or response has quality issues (incomplete reasoning, unverified assumptions, partial answers). Human review required.
                            <br><span class="legend-action"><span class="material-icons">arrow_forward</span> Check Tool Errors and Judge Reasoning columns</span>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </section>

    <!-- Run Environment -->
    <section class="env-container">
        <div class="env-card">
            <div class="env-header">
                <span class="material-icons">cloud</span>
                <span class="env-header-text">Environment</span>
            </div>
            <div class="env-items">
                <div class="env-item">
                    <span class="material-icons">dns</span>
                    <span class="env-item-label">Environment</span>
                    <span class="env-badge {env_badge_class}">{run_env}</span>
                </div>
                {agent_version_html}
                {deep_eval_html}
            </div>
        </div>
    </section>

    <!-- Filter -->
    <section class="filter-container">
        <div class="filter-card">
            <div class="filter-icon">
                <span class="material-icons">filter_list</span>
            </div>
            <div class="filter-field">
                <label for="statusFilter">Filter by Status</label>
                <div class="filter-select-wrapper">
                    <select id="statusFilter" onchange="filterTable()">
                        <option value="all">All Scenarios</option>
                        <option value="PASSED">Passed</option>
                        <option value="FAILED">Failed</option>
                        <option value="NEEDS REVIEW">Needs Review</option>
                        {'<option value="GROUNDING_FAILED">Grounding Failed</option>' if has_grounding else ''}
                    </select>
                </div>
            </div>
        </div>
    </section>

    {'<!-- Widget Builder Note -->' if has_widget_builder else ''}
    {'<section class="env-container"><div class="env-card" style="border-left: 4px solid #F59E0B; padding: 16px 20px;"><div style="display: flex; align-items: flex-start; gap: 12px;"><span class="material-icons" style="color: #F59E0B; font-size: 22px; margin-top: 1px;">info</span><div><div style="font: var(--md-sys-typescale-title-medium); margin-bottom: 4px;">Widget Builder Scenarios</div><div style="font: var(--md-sys-typescale-body-small); color: var(--md-sys-color-on-surface-variant);">Some scenarios in this run used <strong>present_widget_builder</strong>, which generates a reusable prompt template rather than rendering data directly. These scenarios will show a short confirmation message in the Q-Agent Output column instead of tables or charts. The actual visualization is rendered separately by the Q4 Platform frontend and cannot be captured here.</div></div></div></div></section>' if has_widget_builder else ''}

    <!-- Results Table -->
    <section class="table-container">
        <div class="table-scroll">
        <table class="results-table" id="resultsTable">
            <thead>
                <tr>
                    <th>Status</th>
                    <th>Prompt</th>
                    <th>Q-Agent Output</th>
                    <th>Tools Called</th>
                    <th>Tool Errors</th>
                    <th>Judge Reasoning</th>
                    <th>Factual Grounding Status</th>
                    <th>Response Log</th>
                    <th>Conversation</th>
                    <th>Judge Criteria</th>
                    <th style="text-align: center;">E2E Latency</th>
                </tr>
            </thead>
            <tbody id="tableBody">
            </tbody>
        </table>
        </div>
    </section>


    <!-- Modal for View Log -->
    <div class="modal-overlay" id="logModal">
        <div class="modal-dialog">
            <div class="modal-header">
                <h2 id="logModalTitle">Agent Trajectory</h2>
                <button class="modal-close" onclick="closeModal('logModal')">
                    <span class="material-icons">close</span>
                </button>
            </div>
            <div class="modal-body" id="logModalBody">
            </div>
        </div>
    </div>

    <!-- Modal for Conversation -->
    <div class="modal-overlay" id="conversationModal">
        <div class="modal-dialog">
            <div class="modal-header">
                <h2 id="conversationModalTitle">Conversation</h2>
                <button class="modal-close" onclick="closeModal('conversationModal')">
                    <span class="material-icons">close</span>
                </button>
            </div>
            <div class="modal-body" id="conversationModalBody">
            </div>
        </div>
    </div>

    <!-- Modal for Grounding Claims -->
    <div class="modal-overlay" id="groundingModal">
        <div class="modal-dialog modal-wide">
            <div class="modal-header">
                <h2 id="groundingModalTitle">Factual Grounding</h2>
                <button class="modal-close" onclick="closeModal('groundingModal')">
                    <span class="material-icons">close</span>
                </button>
            </div>
            <div class="modal-body" id="groundingModalBody">
            </div>
        </div>
    </div>

    <!-- Modal for Judge Criteria -->
    <div class="modal-overlay" id="criteriaModal">
        <div class="modal-dialog">
            <div class="modal-header">
                <h2 id="criteriaModalTitle">Judge Criteria</h2>
                <button class="modal-close" onclick="closeModal('criteriaModal')">
                    <span class="material-icons">close</span>
                </button>
            </div>
            <div class="modal-body" id="criteriaModalBody">
            </div>
        </div>
    </div>

    <script>
        // Scenario data
        const scenarioData = {rows_json};
        const evaluationMode = "{run_evaluation_mode}";

        // Escape HTML for safe rendering
        function escapeHtml(text) {{
            if (!text) return '';
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        }}

        // Render markdown to HTML using marked.js.
        // Falls back to escapeHtml if marked is not available (e.g. offline with no CDN).
        function renderMarkdown(text) {{
            if (!text) return '';
            if (typeof marked !== 'undefined') {{
                try {{
                    return marked.parse(text);
                }} catch (e) {{
                    console.warn('marked.parse failed, falling back to plain text:', e);
                }}
            }}
            // Fallback: escape and preserve newlines as plain text
            return '<pre style="white-space:pre-wrap;margin:0">' + escapeHtml(text) + '</pre>';
        }}

        // Setup copy icon click handlers
        function setupCopyHandlers() {{
            document.querySelectorAll('.copyable-cell').forEach(cell => {{
                const copyIcon = cell.querySelector('.copy-icon');
                if (copyIcon) {{
                    copyIcon.addEventListener('click', (e) => {{
                        e.stopPropagation();
                        const idx = parseInt(cell.getAttribute('data-copy-idx'));
                        const field = cell.getAttribute('data-copy-field');
                        const row = scenarioData[idx];
                        
                        if (row) {{
                            let text = '';
                            if (field === 'response') {{
                                text = row.final_response || '';
                            }} else if (field === 'reasoning') {{
                                text = row.reasoning || 'No reasoning provided';
                            }} else if (field === 'tool_errors') {{
                                text = row.tooling_result?.error_message || '';
                            }}
                            
                            navigator.clipboard.writeText(text).then(() => {{
                                // Visual feedback
                                const icon = copyIcon.querySelector('.material-icons');
                                const originalText = icon.textContent;
                                icon.textContent = 'check';
                                setTimeout(() => {{
                                    icon.textContent = originalText;
                                }}, 1000);
                            }}).catch(err => {{
                                console.error('Failed to copy:', err);
                            }});
                        }}
                    }});
                }}
            }});
        }}

        // Format markdown text (used for Q-Agent Output)
        function formatMarkdown(text) {{
            if (!text) return '';
            let formatted = escapeHtml(text);
            // Bold: **text**
            formatted = formatted.replace(/\*\*([^*\\n]+)\*\*/g, '<strong>$1</strong>');
            // Headers: ### heading
            formatted = formatted.replace(/^(#{1,4})\s+(.+)$/gm, function(m, hashes, content) {{
                const level = hashes.length;
                return '<strong style="font-size:' + (1.1 - level * 0.05) + 'em">' + content + '</strong>';
            }});
            // Markdown links: [text](url)
            formatted = formatted.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" class="reason-link" style="text-decoration:underline">$1</a>');
            // Bullet lists: - item or * item
            formatted = formatted.replace(/^[\-\*]\s+(.+)$/gm, '&bull; $1');
            // Numbered lists: 1. item
            formatted = formatted.replace(/^(\d+)\.\s+(.+)$/gm, '$1. $2');
            // Newlines to <br>
            formatted = formatted.replace(/\\n/g, '<br>');
            return formatted;
        }}

        // Format reasoning text into structured HTML
        function formatReasoning(text) {{
            if (!text) return '';
            const lines = text.split('\\n');
            let html = '';
            let inSection = false;

            for (const line of lines) {{
                const trimmed = line.trim();
                if (!trimmed) {{ html += '<br/>'; continue; }}

                // Detect numbered section headers: "1. TITLE", "1) TITLE"
                const secMatch = trimmed.match(/^(\\d+)[.):\\s]+\\s*(.+)/);
                if (secMatch) {{
                    const title = secMatch[2].replace(/\\*\\*/g, '').trim();
                    const isHeading = title.length < 80 && (
                        title === title.toUpperCase() ||
                        /^[A-Z][A-Z &]+/.test(title) ||
                        /^(Relevant|Faithful|Criteria|Failure|Summary|Conclusion)/i.test(title)
                    );
                    if (isHeading) {{
                        if (inSection) html += '</div>';
                        html += `<div style="margin-top:10px;"><strong class="reason-title" style="font-size:13px;font-weight:700;text-transform:uppercase;letter-spacing:0.5px;">${{escapeHtml(title)}}</strong><br/>`;
                        inSection = true;
                        continue;
                    }}
                }}

                // FAILURE_TYPE badge — render any text before the tag, then the badge
                const ftMatch = trimmed.match(/FAILURE_TYPE:\\s*(OBJECTIVE|SUBJECTIVE)/i);
                if (ftMatch) {{
                    const type = ftMatch[1].toUpperCase();
                    const color = type === 'OBJECTIVE' ? '#B71C1C' : '#E65100';
                    const label = type === 'OBJECTIVE' ? 'Objective Failure' : 'Subjective Failure';
                    const before = trimmed.substring(0, ftMatch.index).trim();
                    if (before) {{
                        html += formatInline(escapeHtml(before)) + '<br/>';
                    }}
                    html += `<span class="failure-type-badge ${{type.toLowerCase()}}" style="display:inline-block;margin-top:4px;padding:2px 8px;border-radius:4px;font-size:11px;font-weight:600;">${{label}}</span><br/>`;
                    continue;
                }}

                // Bullet points
                const bulletMatch = trimmed.match(/^[-*•]\\s+(.*)/);
                if (bulletMatch) {{
                    html += `<div style="padding-left:12px;">• ${{formatInline(escapeHtml(bulletMatch[1]))}}</div>`;
                    continue;
                }}

                html += formatInline(escapeHtml(trimmed)) + '<br/>';
            }}
            if (inSection) html += '</div>';
            return html;
        }}

        // Format inline markdown: **bold**, checkmarks, crosses
        function formatInline(text) {{
            let out = text.replace(/\\*\\*([^*]+)\\*\\*/g, '<strong>$1</strong>');
            out = out.replace(/✓/g, '<span class="checkmark-pass" style="font-weight:600;">✓</span>');
            out = out.replace(/✗/g, '<span class="checkmark-fail" style="font-weight:600;">✗</span>');
            return out;
        }}

        // Render table rows
        function renderTable(data) {{
            const tbody = document.getElementById('tableBody');
            tbody.innerHTML = '';

            if (data.length === 0) {{
                tbody.innerHTML = `
                    <tr>
                        <td colspan="9">
                            <div class="empty-state">
                                <span class="material-icons">search_off</span>
                                <p>No scenarios found</p>
                            </div>
                        </td>
                    </tr>
                `;
                return;
            }}

            data.forEach((row, index) => {{
                const tr = document.createElement('tr');
                tr.className = row.status === 'FAILED' ? 'failed' : '';
                
                // Determine status icon and class
                let statusIcon, statusClass;
                if (row.status === 'PASSED') {{
                    statusIcon = 'check_circle';
                    statusClass = 'passed';
                }} else if (row.status === 'NEEDS REVIEW') {{
                    statusIcon = 'rate_review';
                    statusClass = 'needs-review';
                }} else {{
                    statusIcon = 'cancel';
                    statusClass = 'failed';
                }}

                // Build tooling result HTML
                let toolingHtml = '<div class="tooling-content">';
                if (row.tooling_result.tools_called.length > 0) {{
                    toolingHtml += '<div class="tooling-tools">';
                    const toolsWithErrors = new Set(row.tooling_result.tools_with_errors || []);
                    row.tooling_result.tools_called.forEach(tool => {{
                        // Red for tools that failed, green for tools that succeeded
                        const chipClass = toolsWithErrors.has(tool) ? 'error' : 'success';
                        toolingHtml += `<span class="tool-chip ${{chipClass}}">${{escapeHtml(tool)}}</span>`;
                    }});
                    toolingHtml += '</div>';
                }} else {{
                    toolingHtml += '<span style="color: var(--md-sys-color-on-surface-variant); font-style: italic;">No tools called</span>';
                }}
                toolingHtml += '</div>';

                const toolErrorsHtml = row.tooling_result.error_message
                    ? `<div class="tool-errors-text">${{escapeHtml(row.tooling_result.error_message)}}</div>
                       <div class="copy-icon" title="Copy to clipboard">
                           <span class="material-icons">content_copy</span>
                       </div>`
                    : '<span class="tool-errors-empty">—</span>';
                
                const toolErrorsCellClass = row.tooling_result.error_message
                    ? 'cell-tool-errors copyable-cell'
                    : 'cell-tool-errors';

                // Format E2E latency display
                // Shows per-scenario latency: total time for this scenario's turns only.
                // For single-turn scenarios: just the one latency value.
                // For multi-turn scenarios within this scenario: total + turn count.
                let latencyHtml = '';
                if (row.e2e_latency_total_ms !== null && row.e2e_latency_total_ms !== undefined) {{
                    const totalMs = row.e2e_latency_total_ms;
                    const latencies = row.e2e_latencies_ms || [];
                    const turnCount = latencies.length;

                    // Format total latency (use seconds if >= 1000ms)
                    let totalDisplay;
                    if (totalMs >= 1000) {{
                        totalDisplay = (totalMs / 1000).toFixed(1) + 's';
                    }} else {{
                        totalDisplay = Math.round(totalMs) + 'ms';
                    }}

                    // Determine latency color based on thresholds
                    // Green: < 5s, Yellow: 5-15s, Red: > 15s
                    let latencyClass = 'latency-good';
                    if (totalMs >= 15000) {{
                        latencyClass = 'latency-slow';
                    }} else if (totalMs >= 5000) {{
                        latencyClass = 'latency-moderate';
                    }}

                    latencyHtml = `<div class="latency-display ${{latencyClass}}">`;
                    latencyHtml += `<span class="latency-total">${{totalDisplay}}</span>`;

                    // For multi-turn scenarios, show turn count as subtitle (no full breakdown)
                    if (turnCount > 1) {{
                        latencyHtml += `<span class="latency-turns">${{turnCount}} turns</span>`;
                    }}
                    latencyHtml += `</div>`;
                }} else {{
                    latencyHtml = '<span class="latency-na">—</span>';
                }}

                // Build grounding HTML
                let groundingHtml = '';
                if (row.grounding) {{
                    const g = row.grounding;
                    const verdictClass = g.verdict || 'unmatched';
                    const verdictLabel = g.verdict ? g.verdict.charAt(0).toUpperCase() + g.verdict.slice(1) : 'N/A';
                    groundingHtml = `
                        <div class="grounding-cell">
                            <div class="grounding-cell-header">
                                <span class="grounding-badge ${{verdictClass}}">${{verdictLabel}}</span>
                                <span class="grounding-claim-count">${{g.passed_claims || 0}}/${{g.total_claims || 0}} claims</span>
                            </div>
                            <button class="md-button md-button-tonal" onclick="showGrounding(${{row.idx}})" style="margin-top:4px;font-size:12px;">
                                <span class="material-icons" style="font-size:16px;">fact_check</span>
                                Details
                            </button>
                        </div>`;
                }} else {{
                    groundingHtml = '<span style="color: var(--md-sys-color-on-surface-variant); font-style: italic; display: block; text-align: center;">—</span>';
                }}

                tr.innerHTML = `
                    <td>
                        <span class="status-badge ${{statusClass}}">
                            <span class="material-icons">${{statusIcon}}</span>
                            ${{row.status}}
                        </span>
                    </td>
                    <td class="cell-prompt">
                        <div class="prompt-id">${{escapeHtml(row.testrail_id)}}${{row.iteration > 1 ? ' <span style="color:var(--md-sys-color-primary);font-weight:600;font-size:0.75rem;">#' + row.iteration + '</span>' : ''}}</div>
                        <div class="prompt-text">${{escapeHtml(row.prompt_text || row.description || row.name)}}</div>
                    </td>
                    <td class="cell-response copyable-cell" data-copy-idx="${{row.idx}}" data-copy-field="response">
                        <div class="response-text" id="response_cell_${{row.idx}}">${{renderMarkdown(row.final_response)}}</div>
                        <div class="copy-icon" title="Copy to clipboard">
                            <span class="material-icons">content_copy</span>
                        </div>
                    </td>
                    <td class="cell-tooling">
                        ${{toolingHtml}}
                    </td>
                    <td class="${{toolErrorsCellClass}}" data-copy-idx="${{row.idx}}" data-copy-field="tool_errors">
                        ${{toolErrorsHtml}}
                    </td>
                    <td class="cell-reasoning copyable-cell" data-copy-idx="${{row.idx}}" data-copy-field="reasoning">
                        ${{evaluationMode === 'ground_truth'
                            ? '<div class="reasoning-text" style="color:var(--md-sys-color-on-surface-variant);font-style:italic;">Ground Truth mode</div>'
                            : `<div class="reasoning-text">${{formatReasoning(row.reasoning || 'No reasoning provided')}}</div>
                               <div class="copy-icon" title="Copy to clipboard">
                                   <span class="material-icons">content_copy</span>
                               </div>`
                        }}
                    </td>
                    <td class="cell-grounding">
                        ${{groundingHtml}}
                    </td>
                    <td class="cell-actions">
                        <div class="action-buttons">
                            <button class="md-button md-button-tonal" onclick="showLog(${{row.idx}})" title="View Log">
                                <span class="material-icons">timeline</span>
                            </button>
                        </div>
                    </td>
                    <td class="cell-actions">
                        <div class="action-buttons">
                            <button class="md-button md-button-outlined" onclick="showConversation(${{row.idx}})">
                                <span class="material-icons">chat</span>
                                Conversation
                            </button>
                        </div>
                    </td>
                    <td class="cell-actions">
                        <div class="action-buttons">
                            ${{(row.judge_criteria && row.judge_criteria.length > 0)
                                ? `<button class="md-button md-button-outlined" onclick="showCriteria(${{row.idx}})">
                                    <span class="material-icons">checklist</span>
                                    Criteria (${{row.judge_criteria.length}})
                                   </button>`
                                : '<span style="color: var(--md-sys-color-on-surface-variant); font-size: 0.8rem;">—</span>'
                            }}
                        </div>
                    </td>
                    <td class="cell-latency">
                        ${{latencyHtml}}
                    </td>
                `;

                tbody.appendChild(tr);
            }});

            // Setup copy handlers after rendering
            setupCopyHandlers();

            // Render presentation widgets (charts, tables, KPIs) in Q-Agent Output cells
            // This runs AFTER rows are in the DOM so Highcharts can find container elements
            data.forEach(row => {{
                const widgets = row.presentation_tool_calls || [];
                if (widgets.length === 0) return;
                const cell = document.getElementById('response_cell_' + row.idx);
                if (!cell) return;
                let widgetHtml = '';
                for (const w of widgets) {{
                    const rendered = renderWidgetHtml(w.tool_name, w.arguments || '{{}}');
                    if (rendered) widgetHtml += rendered;
                }}
                if (widgetHtml) {{
                    cell.innerHTML = widgetHtml;
                }}
            }});
        }}

        // Show log modal with raw QAgent API response(s)
        function showLog(idx) {{
            const row = scenarioData[idx];
            const modal = document.getElementById('logModal');
            const title = document.getElementById('logModalTitle');
            const body = document.getElementById('logModalBody');

            // For multi-turn scenarios, show all responses; for single-turn, show the one response
            const rawResponses = row.full_record.raw_qagent_responses || [];
            const turnCount = rawResponses.length;
            
            if (turnCount > 1) {{
                title.textContent = `Raw QAgent Responses - ${{row.testrail_id}} (${{turnCount}} turns)`;
            }} else {{
                title.textContent = `Raw QAgent Response - ${{row.testrail_id}}`;
            }}

            let contentHtml = '';
            
            if (turnCount === 0) {{
                // Fallback to single response for backward compatibility
                const rawResponse = row.full_record.raw_qagent_response || {{}};
                const jsonStr = JSON.stringify(rawResponse, null, 2);
                contentHtml = `
                    <div class="json-viewer">
                        <div class="json-toolbar">
                            <button class="md-button md-button-tonal" onclick="copyTrajectory(${{idx}}, event)" title="Copy to clipboard">
                                <span class="material-icons">content_copy</span>
                            </button>
                        </div>
                        <pre class="json-content">${{escapeHtml(jsonStr)}}</pre>
                    </div>
                `;
            }} else if (turnCount === 1) {{
                // Single turn - show without turn header
                const jsonStr = JSON.stringify(rawResponses[0], null, 2);
                contentHtml = `
                    <div class="json-viewer">
                        <div class="json-toolbar">
                            <button class="md-button md-button-tonal" onclick="copyTrajectory(${{idx}}, event)" title="Copy to clipboard">
                                <span class="material-icons">content_copy</span>
                            </button>
                        </div>
                        <pre class="json-content">${{escapeHtml(jsonStr)}}</pre>
                    </div>
                `;
            }} else {{
                // Multi-turn - show each response with turn header
                contentHtml = `
                    <div class="json-toolbar" style="margin-bottom: 16px;">
                        <button class="md-button md-button-tonal" onclick="copyTrajectory(${{idx}}, event)" title="Copy all responses">
                            <span class="material-icons">content_copy</span>
                            Copy All
                        </button>
                    </div>
                `;
                rawResponses.forEach((resp, i) => {{
                    const jsonStr = JSON.stringify(resp, null, 2);
                    contentHtml += `
                        <div class="turn-response">
                            <div class="turn-header">
                                <span class="turn-badge">Turn ${{i + 1}}</span>
                            </div>
                            <div class="json-viewer">
                                <pre class="json-content">${{escapeHtml(jsonStr)}}</pre>
                            </div>
                        </div>
                    `;
                }});
            }}
            
            body.innerHTML = contentHtml;
            modal.classList.add('active');
        }}

        // Copy trajectory to clipboard
        function copyTrajectory(idx, event) {{
            const row = scenarioData[idx];
            
            // Copy all raw QAgent API responses (for multi-turn, this is an array)
            const rawResponses = row.full_record.raw_qagent_responses || [];
            let jsonStr;
            
            if (rawResponses.length > 0) {{
                jsonStr = JSON.stringify(rawResponses, null, 2);
            }} else {{
                // Fallback for backward compatibility
                const rawResponse = row.full_record.raw_qagent_response || {{}};
                jsonStr = JSON.stringify(rawResponse, null, 2);
            }}
            
            navigator.clipboard.writeText(jsonStr).then(() => {{
                // Show brief feedback with checkmark
                const btn = event.target.closest('button');
                const icon = btn.querySelector('.material-icons');
                const originalText = icon.textContent;
                icon.textContent = 'check';
                icon.style.color = 'var(--md-sys-color-primary)';
                setTimeout(() => {{
                    icon.textContent = originalText;
                    icon.style.color = '';
                }}, 2000);
            }});
        }}

        // Convert Highcharts-format config (QAgent output) to Chart.js format
        function convertHighchartsToChartJS(hcConfig) {{
            const hcType = hcConfig.chart?.type || 'line';
            const series = hcConfig.series || [];
            const categories = hcConfig.xAxis?.categories || [];
            const yAxes = Array.isArray(hcConfig.yAxis) ? hcConfig.yAxis : hcConfig.yAxis ? [hcConfig.yAxis] : [];
            const colors = [
                'rgba(99,102,241,0.8)','rgba(234,88,12,0.8)','rgba(16,185,129,0.8)',
                'rgba(239,68,68,0.8)','rgba(168,85,247,0.8)','rgba(14,165,233,0.8)',
                'rgba(245,158,11,0.8)','rgba(20,184,166,0.8)'
            ];
            const borderColors = colors.map(c => c.replace('0.8)','1)'));

            // Pie chart
            if (hcType === 'pie') {{
                const s = series[0] || {{ data: [] }};
                const labels = s.data.map(d => d.name);
                const values = s.data.map(d => d.y);
                return {{
                    type: 'pie',
                    data: {{ labels, datasets: [{{ label: s.name || '', data: values, backgroundColor: labels.map((_,i) => colors[i % colors.length]), borderColor: labels.map((_,i) => borderColors[i % borderColors.length]), borderWidth: 1 }}] }},
                    options: {{ responsive: true, plugins: {{ title: {{ display: !!hcConfig.title, text: typeof hcConfig.title === 'string' ? hcConfig.title : hcConfig.title?.text || '' }}, legend: {{ position: 'bottom' }} }} }}
                }};
            }}

            const isHorizontal = hcType === 'bar';
            const isDualAxis = yAxes.length > 1;
            const seriesTypes = series.map(s => {{ const t = s.type || hcType; return (t === 'column' || t === 'bar') ? 'bar' : t; }});
            const uniqueTypes = [...new Set(seriesTypes)];
            let baseType = uniqueTypes.length === 1 ? uniqueTypes[0] : (uniqueTypes.includes('bar') ? 'bar' : uniqueTypes[0]);
            if (hcType === 'column') baseType = 'bar';

            const datasets = series.map((s, i) => {{
                let dsType = s.type || hcType;
                if (dsType === 'column') dsType = 'bar';
                if (isHorizontal) dsType = 'bar';
                const ds = {{
                    label: s.name || ('Series ' + (i+1)),
                    data: (s.data || []).map(d => typeof d === 'object' && d !== null ? (d.y ?? d.value ?? d) : d),
                    backgroundColor: colors[i % colors.length],
                    borderColor: borderColors[i % borderColors.length],
                    borderWidth: dsType === 'line' ? 2 : 1,
                }};
                if (uniqueTypes.length > 1) ds.type = dsType;
                if (dsType === 'line') {{ ds.fill = false; ds.tension = 0.3; ds.pointRadius = 3; }}
                if (isDualAxis && s.yAxis !== undefined) ds.yAxisID = s.yAxis === 0 ? 'y' : 'y1';
                return ds;
            }});

            const scales = {{}};
            if (isDualAxis) {{
                scales.y = {{ type: 'linear', position: 'left', title: {{ display: !!yAxes[0]?.title?.text, text: yAxes[0]?.title?.text || '' }}, grid: {{ drawOnChartArea: true }} }};
                scales.y1 = {{ type: 'linear', position: 'right', title: {{ display: !!yAxes[1]?.title?.text, text: yAxes[1]?.title?.text || '' }}, grid: {{ drawOnChartArea: false }} }};
            }} else if (yAxes.length === 1 && yAxes[0]?.title?.text) {{
                scales.y = {{ title: {{ display: true, text: yAxes[0].title.text }} }};
            }}

            const options = {{
                responsive: true,
                plugins: {{ title: {{ display: !!hcConfig.title, text: typeof hcConfig.title === 'string' ? hcConfig.title : hcConfig.title?.text || '' }}, legend: {{ position: 'bottom' }} }}
            }};
            if (isHorizontal) options.indexAxis = 'y';
            if (Object.keys(scales).length > 0) options.scales = scales;

            return {{ type: baseType, data: {{ labels: categories, datasets }}, options }};
        }}

        // Render a presentation-tool widget from its JSON arguments
        function renderWidgetHtml(toolName, argsJson) {{
            try {{
                const data = typeof argsJson === 'string' ? JSON.parse(argsJson) : argsJson;
                const wrapStyle = 'margin:8px 0;border-radius:12px;overflow:hidden;'
                    + 'border:1px solid var(--md-sys-color-outline-variant, #CAC4D0);'
                    + 'font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica Neue,Arial,sans-serif;'
                    + 'background:var(--md-sys-color-surface, #FFFBFE);'
                    + 'color:var(--md-sys-color-on-surface, #1C1B1F);';
                const titleStyle = 'margin:0;padding:12px 16px;font-size:0.95rem;font-weight:600;'
                    + 'background:var(--md-sys-color-primary, #6750A4);color:#fff;';

                // Data table
                if (toolName === 'present_data_table' || toolName === 'PresentDataTable') {{
                    const title = escapeHtml(data.title || 'Data Table');
                    const cols = data.columns || [];
                    const rows = data.rows || [];
                    let t = '<div style="' + wrapStyle + '">';
                    t += '<h3 style="' + titleStyle + '">' + title + '</h3>';
                    if (cols.length === 0) {{
                        t += '<p style="padding:16px;margin:0;opacity:0.7;">No columns defined.</p>';
                    }} else {{
                        t += '<div style="overflow-x:auto;"><table style="width:100%;border-collapse:collapse;font-size:0.85rem;">';
                        t += '<thead><tr>';
                        cols.forEach(c => {{
                            const align = c.align || 'left';
                            t += '<th style="text-align:' + align + ';padding:10px 14px;font-weight:600;border-bottom:2px solid var(--md-sys-color-outline-variant,#CAC4D0);white-space:nowrap;">' + escapeHtml(c.label || c.id || '') + '</th>';
                        }});
                        t += '</tr></thead><tbody>';
                        rows.forEach(r => {{
                            t += '<tr>';
                            cols.forEach(c => {{
                                const align = c.align || 'left';
                                t += '<td style="text-align:' + align + ';padding:8px 14px;border-bottom:1px solid var(--md-sys-color-outline-variant,#CAC4D0);">' + escapeHtml(String(r[c.id] || '')) + '</td>';
                            }});
                            t += '</tr>';
                        }});
                        t += '</tbody></table></div>';
                    }}
                    t += '</div>';
                    return t;
                }}

                // KPIs
                if (toolName === 'PresentKPIs' || toolName === 'present_kpis' || toolName === 'PresentKPI' || toolName === 'present_kpi') {{
                    const kpis = Array.isArray(data) ? data : (data.kpis || data.tiles || data.metrics || data.items || []);
                    const title = escapeHtml(data.title || 'KPIs');
                    let t = '<div style="' + wrapStyle + '">';
                    t += '<h3 style="' + titleStyle + '">' + title + '</h3>';
                    t += '<div style="display:flex;flex-wrap:wrap;gap:12px;padding:16px;">';
                    kpis.forEach(k => {{
                        const label = escapeHtml(k.label || k.name || k.metric || '—');
                        const value = escapeHtml(String(k.value || '—'));
                        const change = k.change || k.delta || '';
                        let changeColor = 'inherit';
                        if (String(change).startsWith('+') || String(change).startsWith('▲')) changeColor = '#386A20';
                        if (String(change).startsWith('-') || String(change).startsWith('▼')) changeColor = '#B3261E';
                        t += '<div style="flex:1;min-width:140px;max-width:240px;padding:14px 16px;border-radius:12px;border:1px solid var(--md-sys-color-outline-variant,#CAC4D0);background:var(--md-sys-color-surface-variant,#E7E0EC);">';
                        t += '<div style="font-size:0.75rem;font-weight:600;text-transform:uppercase;letter-spacing:0.05em;opacity:0.7;margin-bottom:6px;">' + label + '</div>';
                        t += '<div style="font-size:1.5rem;font-weight:700;line-height:1.2;">' + value + '</div>';
                        if (change) t += '<div style="font-size:0.8rem;margin-top:4px;color:' + changeColor + ';font-weight:500;">' + escapeHtml(String(change)) + '</div>';
                        t += '</div>';
                    }});
                    t += '</div></div>';
                    return t;
                }}

                // Chart — converts Highcharts-format QAgent config to Chart.js format
                if (toolName === 'PresentChart' || toolName === 'present_chart') {{
                    const title = escapeHtml(data.title || 'Chart');
                    const canvasId = 'cjs_' + Math.random().toString(36).substr(2, 10);
                    let t = '<div style="' + wrapStyle + '">';
                    t += '<h3 style="' + titleStyle + '">' + title + '</h3>';
                    t += '<div style="padding:16px;"><canvas id="' + canvasId + '" style="max-height:400px;width:100%;"></canvas></div></div>';
                    // Defer chart init until canvas is in the DOM
                    setTimeout(() => {{
                        const ctx = document.getElementById(canvasId);
                        if (!ctx || typeof Chart === 'undefined') return;
                        try {{
                            const cjsConfig = convertHighchartsToChartJS(data);
                            new Chart(ctx, cjsConfig);
                        }} catch(e) {{ console.error('Chart render error:', e); }}
                    }}, 150);
                    return t;
                }}

                // Commentary
                if (toolName === 'present_commentary' || toolName === 'PresentCommentary') {{
                    const title = escapeHtml(data.title || data.question || 'Commentary');
                    const text = escapeHtml(data.commentary || data.text || data.content || '');
                    let t = '<div style="' + wrapStyle + '">';
                    t += '<h3 style="' + titleStyle + '">' + title + '</h3>';
                    t += '<div style="padding:16px;font-size:0.9rem;line-height:1.6;white-space:pre-wrap;">' + text + '</div></div>';
                    return t;
                }}

                // Calendar
                if (toolName === 'present_calendar' || toolName === 'PresentCalendar') {{
                    const title = escapeHtml(data.title || 'Calendar');
                    const events = data.events || [];
                    let t = '<div style="' + wrapStyle + '">';
                    t += '<h3 style="' + titleStyle + '">' + title + '</h3>';
                    t += '<div style="padding:16px;">';
                    if (events.length === 0) {{
                        t += '<div style="font-size:0.85rem;opacity:0.7;">No events</div>';
                    }} else {{
                        events.forEach(ev => {{
                            const evTitle = escapeHtml(ev.title || ev.name || '');
                            const evDate = escapeHtml(ev.date || ev.start || '');
                            const evDesc = escapeHtml(ev.description || '');
                            t += '<div style="padding:8px 0;border-bottom:1px solid var(--md-sys-color-outline-variant,#CAC4D0);">';
                            t += '<div style="font-weight:600;font-size:0.9rem;">' + evTitle + '</div>';
                            t += '<div style="font-size:0.8rem;opacity:0.7;">' + evDate + '</div>';
                            if (evDesc) t += '<div style="font-size:0.85rem;margin-top:4px;">' + evDesc + '</div>';
                            t += '</div>';
                        }});
                    }}
                    t += '</div></div>';
                    return t;
                }}
            }} catch(e) {{
                return '<div style="padding:8px;color:#B3261E;font-size:0.85rem;">[Widget render error: ' + escapeHtml(e.message) + ']</div>';
            }}
            return null;
        }}

        // Show conversation modal
        function showConversation(idx) {{
            const row = scenarioData[idx];
            const modal = document.getElementById('conversationModal');
            const title = document.getElementById('conversationModalTitle');
            const body = document.getElementById('conversationModalBody');

            title.textContent = `Conversation - ${{row.testrail_id}}`;

            let html = '<div class="message-list">';

            if (row.conversation.length === 0) {{
                html += `
                    <div class="empty-state">
                        <span class="material-icons">chat_bubble_outline</span>
                        <p>No conversation data available</p>
                    </div>
                `;
            }} else {{
                row.conversation.forEach((item, itemIdx) => {{
                    // Handle presentation tool call widgets
                    if (item.type === 'tool_call' && item.tool_name) {{
                        const widgetHtml = renderWidgetHtml(item.tool_name, item.arguments || '{{}}');
                        if (widgetHtml) {{
                            const rawId = `raw_json_${{idx}}_${{itemIdx}}`;
                            html += `
                                <div class="message-item tool_call">
                                    <div class="message-label">
                                        <span class="material-icons">widgets</span>
                                        Widget: ${{escapeHtml(item.tool_name)}}
                                        <button onclick="document.getElementById('${{rawId}}').style.display = document.getElementById('${{rawId}}').style.display === 'none' ? 'block' : 'none'" style="margin-left:8px;padding:2px 8px;font-size:0.7rem;border:1px solid var(--md-sys-color-outline-variant,#CAC4D0);border-radius:6px;background:transparent;color:var(--md-sys-color-on-surface-variant,#49454F);cursor:pointer;">Toggle Raw JSON</button>
                                    </div>
                                    <div class="message-content">${{widgetHtml}}<pre id="${{rawId}}" style="display:none;margin-top:8px;padding:12px;border-radius:8px;background:var(--md-sys-color-surface-variant,#E7E0EC);font-size:0.8rem;overflow-x:auto;white-space:pre-wrap;">${{escapeHtml(typeof item.arguments === 'string' ? item.arguments : JSON.stringify(item.arguments, null, 2))}}</pre></div>
                                </div>
                            `;
                            return;
                        }}
                    }}

                    const icon = item.type === 'user' ? 'person' : 'smart_toy';
                    const label = item.type === 'user' ? 'User' : 'Assistant';

                    // Render assistant messages as markdown; user messages as plain text
                    const messageContent = item.type === 'assistant'
                        ? renderMarkdown(item.content)
                        : escapeHtml(item.content);

                    html += `
                        <div class="message-item ${{item.type}}">
                            <div class="message-label">
                                <span class="material-icons">${{icon}}</span>
                                ${{label}}
                            </div>
                            <div class="message-content">${{messageContent}}</div>
                        </div>
                    `;
                }});
            }}

            html += '</div>';
            body.innerHTML = html;

            modal.classList.add('active');
        }}

        // Show judge criteria modal
        function showCriteria(idx) {{
            const row = scenarioData[idx];
            const modal = document.getElementById('criteriaModal');
            const title = document.getElementById('criteriaModalTitle');
            const body = document.getElementById('criteriaModalBody');

            title.textContent = `Judge Criteria - ${{row.testrail_id}}`;

            const criteria = row.judge_criteria || [];
            let html = '';
            if (criteria.length === 0) {{
                html = `
                    <div class="empty-state">
                        <span class="material-icons">checklist</span>
                        <p>No judge criteria available</p>
                    </div>
                `;
            }} else {{
                html = '<ol style="margin: 0; padding: 0 0 0 1.5rem; list-style: decimal;">';
                criteria.forEach((c, i) => {{
                    const isLast = i === criteria.length - 1;
                    const border = isLast ? '' : 'border-bottom: 1px solid var(--md-sys-color-outline-variant);';
                    html += `<li style="padding: 8px 0; ${{border}} color: var(--md-sys-color-on-surface); font-size: 0.9rem; line-height: 1.5;">${{escapeHtml(c)}}</li>`;
                }});
                html += '</ol>';
            }}
            body.innerHTML = html;
            modal.classList.add('active');
        }}

        // Show grounding claims modal
        function showGrounding(idx) {{
            const row = scenarioData[idx];
            const g = row.grounding;
            if (!g) return;

            const modal = document.getElementById('groundingModal');
            const title = document.getElementById('groundingModalTitle');
            const body = document.getElementById('groundingModalBody');

            title.textContent = `Factual Grounding — ${{row.testrail_id}}`;

            const claims = g.claims || [];
            const passed  = claims.filter(c => c.verdict === 'pass');
            const failed  = claims.filter(c => c.verdict === 'fail' || c.verdict === 'partial');
            const unmatched = claims.filter(c => c.verdict === 'unmatched');

            const overallClass = g.verdict === 'pass' ? 'pass'
                : g.verdict === 'fail' ? 'fail'
                : g.verdict === 'partial' ? 'partial'
                : 'unmatched';

            // ── Header ──
            let html = `<div class="gc-header">`;
            html += `<span class="grounding-badge ${{overallClass}}">${{g.verdict === 'no_claims' ? 'NO CLAIMS' : g.verdict.toUpperCase()}}</span>`;
            html += `<div class="gc-stats">`;
            if (passed.length)    html += `<span class="gc-stat pass">✓ ${{passed.length}} Verified</span>`;
            if (failed.length)    html += `<span class="gc-stat fail">✗ ${{failed.length}} Failed</span>`;
            if (unmatched.length) html += `<span class="gc-stat unmatched">? ${{unmatched.length}} Unmatched</span>`;
            html += `</div></div>`;

            if (claims.length === 0) {{
                html += `<p style="color:var(--md-sys-color-on-surface-variant);font-style:italic;">No claims were extracted from the agent response.</p>`;
                body.innerHTML = html;
                modal.classList.add('active');
                return;
            }}

            // ── Helper: format large numbers for human display ──
            function formatClaimValue(value, unit) {{
                if (value == null) return '';
                if (Array.isArray(value)) return value.join(', ');

                const num = Number(value);
                if (isNaN(num) || !isFinite(num)) return String(value);

                const absNum = Math.abs(num);
                const sign = num < 0 ? '-' : '';
                const isCurrency = unit && /^(USD|EUR|GBP|CAD|AUD|JPY|INR|CHF)$/i.test(unit);
                const currencySymbol = isCurrency ? '$' : '';

                let formatted;
                if (absNum >= 1e12) {{
                    formatted = (absNum / 1e12).toFixed(absNum % 1e12 === 0 ? 0 : 1) + 'T';
                }} else if (absNum >= 1e9) {{
                    formatted = (absNum / 1e9).toFixed(absNum % 1e9 === 0 ? 0 : 1) + 'B';
                }} else if (absNum >= 1e6) {{
                    formatted = (absNum / 1e6).toFixed(absNum % 1e6 === 0 ? 0 : 1) + 'M';
                }} else if (absNum >= 1e3 && isCurrency) {{
                    formatted = absNum.toLocaleString();
                }} else {{
                    // Small numbers or percentages — show as-is
                    const unitSuffix = unit && !isCurrency ? (unit === '%' || unit === 'bps' ? unit : ' ' + unit) : '';
                    return String(value) + unitSuffix;
                }}

                if (isCurrency) {{
                    return sign + currencySymbol + formatted;
                }}
                const unitSuffix = unit ? (unit === '%' || unit === 'bps' ? unit : ' ' + unit) : '';
                return sign + formatted + unitSuffix;
            }}

            // ── Helper: render one claim card ──
            function renderCard(claim) {{
                const cv = claim.verdict || 'unmatched';
                const isSql = claim.match_method && claim.match_method.startsWith('sql_');

                // Extracted value display — human-readable
                let extractedDisplay = '';
                if (claim.extracted_value != null) {{
                    extractedDisplay = formatClaimValue(claim.extracted_value, claim.unit);
                }}

                // GT value display (truncate long values)
                let gtDisplay = '—';
                if (claim.matched_gt_value != null) {{
                    const s = String(claim.matched_gt_value);
                    gtDisplay = s.length > 120 ? s.slice(0, 120) + '…' : s;
                }}

                // Delta
                let deltaHtml = '';
                if (claim.delta != null) {{
                    const pct = claim.delta_percent != null ? ` (${{claim.delta_percent}}%)` : '';
                    deltaHtml = `<div class="gc-row">
                        <span class="gc-label">Delta</span>
                        <span class="gc-value">${{escapeHtml(String(claim.delta))}}${{escapeHtml(pct)}}</span>
                    </div>`;
                }}

                // Method chip + source
                let methodHtml = claim.match_method
                    ? `<span class="gc-method-chip">${{escapeHtml(claim.match_method)}}</span>`
                    : '';
                if (claim.source_document) {{
                    methodHtml += ` <span style="font-size:11px;color:var(--md-sys-color-on-surface-variant);">· ${{escapeHtml(claim.source_document)}}</span>`;
                }}
                if (isSql) {{
                    methodHtml = `<span class="gc-method-chip" style="background:#E8F5FF;color:#1565C0;">SQL</span> ` + methodHtml;
                }}

                // SQL query block
                const sqlHtml = (isSql && claim.sql_query)
                    ? `<div class="gc-sql">${{escapeHtml(claim.sql_query)}}</div>`
                    : '';

                // Explanation (strip the SQL part from explanation if present)
                let explanationText = claim.explanation || '';
                const sqlSepIdx = explanationText.indexOf('\\n\\nSQL:');
                if (sqlSepIdx !== -1) explanationText = explanationText.slice(0, sqlSepIdx);
                const explanationHtml = explanationText
                    ? `<div class="gc-explanation">${{escapeHtml(explanationText)}}</div>`
                    : '';

                return `
                <div class="gc-card ${{cv}}">
                    <div class="gc-card-top">
                        <div class="gc-claim-text">${{escapeHtml(claim.claim_text || '')}}</div>
                        <span class="gc-verdict-pill ${{cv}}">${{cv === 'unmatched' ? '?' : cv === 'pass' ? '✓' : '✗'}} ${{cv.toUpperCase()}}</span>
                    </div>
                    <div class="gc-card-body">
                        ${{extractedDisplay ? `<div class="gc-row">
                            <span class="gc-label">Agent said</span>
                            <span class="gc-value">${{escapeHtml(extractedDisplay)}}</span>
                        </div>` : ''}}
                        ${{gtDisplay !== '—' ? `<div class="gc-row">
                            <span class="gc-label">Ground truth</span>
                            <span class="gc-value gt-value">${{escapeHtml(gtDisplay)}}</span>
                        </div>` : ''}}
                        ${{deltaHtml}}
                        ${{methodHtml ? `<div class="gc-row">
                            <span class="gc-label">Verified by</span>
                            <span class="gc-value">${{methodHtml}}</span>
                        </div>` : ''}}
                        ${{sqlHtml}}
                        ${{explanationHtml}}
                    </div>
                </div>`;
            }}

            // ── Render groups ──
            if (passed.length > 0) {{
                html += `<div class="gc-group-label">✓ Verified (${{passed.length}})</div>`;
                passed.forEach(c => {{ html += renderCard(c); }});
            }}
            if (failed.length > 0) {{
                html += `<div class="gc-group-label">✗ Failed (${{failed.length}})</div>`;
                failed.forEach(c => {{ html += renderCard(c); }});
            }}
            if (unmatched.length > 0) {{
                html += `<div class="gc-group-label">? Unmatched — GT has no data for these (${{unmatched.length}})</div>`;
                unmatched.forEach(c => {{ html += renderCard(c); }});
            }}

            body.innerHTML = html;
            modal.classList.add('active');
        }}

        // Close modal
        function closeModal(modalId) {{
            document.getElementById(modalId).classList.remove('active');
        }}

        // Filter table by status
        function filterTable() {{
            const statusFilter = document.getElementById('statusFilter').value;

            if (statusFilter === 'all') {{
                renderTable(scenarioData);
                return;
            }}

            if (statusFilter === 'GROUNDING_FAILED') {{
                const filtered = scenarioData.filter(row =>
                    row.grounding && (row.grounding.verdict === 'fail' || row.grounding.verdict === 'partial')
                );
                renderTable(filtered);
                return;
            }}

            const filtered = scenarioData.filter(row => row.status === statusFilter);
            renderTable(filtered);
        }}

        // Close modal on overlay click
        document.querySelectorAll('.modal-overlay').forEach(modal => {{
            modal.addEventListener('click', (e) => {{
                if (e.target === modal) {{
                    modal.classList.remove('active');
                }}
            }});
        }});

        // Close modal on Escape key
        document.addEventListener('keydown', (e) => {{
            if (e.key === 'Escape') {{
                document.querySelectorAll('.modal-overlay.active').forEach(modal => {{
                    modal.classList.remove('active');
                }});
            }}
        }});

        // Initial render
        renderTable(scenarioData);
    </script>
</body>
</html>'''
        return html


def generate_html_viewer(jsonl_path: str | Path) -> Optional[str]:
    """
    Generate HTML viewer from JSONL log file.

    Args:
        jsonl_path: Path to JSONL log file

    Returns:
        Path to generated HTML file, or None if no records found
    """
    viewer = HTMLViewer(jsonl_path)
    return viewer.generate()
