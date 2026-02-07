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
        """Read and parse JSONL file."""
        records = []
        try:
            with open(self.jsonl_file_path, "r", encoding="utf-8") as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        record = json.loads(line)
                        record["_line_number"] = line_num
                        records.append(record)
                    except json.JSONDecodeError as e:
                        print(f"Skipping invalid JSON at line {line_num}: {e}")
        except FileNotFoundError:
            print(f"JSONL file not found: {self.jsonl_file_path}")
        except Exception as e:
            print(f"Error reading JSONL file: {e}")

        return records

    def _extract_final_response(self, record: Dict[str, Any]) -> str:
        """Extract the final assistant response from the conversation."""
        assistant_responses = record.get("assistant_responses", [])
        if assistant_responses:
            return assistant_responses[-1]

        full_conversation = record.get("full_conversation", [])
        for msg in reversed(full_conversation):
            if msg.get("role") == "assistant" and msg.get("content"):
                return msg["content"]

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
        1. user_query (scripted scenarios)
        2. First user_prompt with turn indicator (unscripted/multi-turn)
        3. description (fallback)
        """
        # Try user_query first (scripted scenarios)
        user_query = record.get("user_query")
        if user_query:
            return user_query
        
        # Try user_prompts array (unscripted or multi-turn)
        user_prompts = record.get("user_prompts", [])
        if user_prompts:
            first_prompt = user_prompts[0]
            total_turns = len(user_prompts)
            
            if total_turns > 1:
                # Multi-turn: show indicator
                return f"{first_prompt}\n\n(Turn 1 of {total_turns})"
            else:
                # Single turn
                return first_prompt
        
        # Fallback to description
        return record.get("description", "")

    def _build_conversation_data(self, record: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Build the user-agent conversation (no tool calls/results).
        
        Shows only the back-and-forth between user and assistant.
        """
        conversation = []
        full_conversation = record.get("full_conversation", [])

        for msg in full_conversation:
            role = msg.get("role", "unknown")
            content = msg.get("content", "")

            if role == "user":
                conversation.append({
                    "type": "user",
                    "content": content,
                })
            elif role == "assistant" and content:
                conversation.append({
                    "type": "assistant",
                    "content": content,
                })

        return conversation

    def _extract_tooling_result(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract tool call information and detect actual tool execution failures.
        
        Only flags errors when tools fail to execute properly (not judge evaluation failures).
        
        Returns:
            Dict with:
                - tools_called: list of tool names
                - has_error: bool indicating if any tool failed
                - error_message: error message if any
        """
        import json
        
        tool_calls = record.get("tool_calls", [])
        tool_results = record.get("tool_results", [])
        full_conversation = record.get("full_conversation", [])
        
        tools_called = []
        has_error = False
        error_messages = []
        
        # Extract tool names from tool_calls
        for tc in tool_calls:
            if isinstance(tc, dict):
                func = tc.get("function", {})
                tool_name = func.get("name", "unknown")
                if tool_name not in tools_called:
                    tools_called.append(tool_name)
        
        # Check tool results for actual execution errors
        for tr in tool_results:
            if isinstance(tr, dict):
                content = tr.get("content", "")
                tool_call_id = tr.get("tool_call_id", "")
                
                # Try to parse content as JSON to check for status field
                try:
                    parsed = json.loads(content)
                    
                    # Handle dict responses
                    if isinstance(parsed, dict):
                        # Check for explicit status field (e.g., {"status": "error", ...})
                        status = parsed.get("status")
                        if status and status.lower() not in ["ok", "success", "completed"]:
                            has_error = True
                            error_msg = parsed.get("error") or parsed.get("message") or f"Tool returned status: {status}"
                            error_messages.append(f"Tool execution error: {error_msg}")
                        
                        # Check for explicit error field
                        elif "error" in parsed:
                            has_error = True
                            error_messages.append(f"Tool error: {parsed['error']}")
                    
                    # List responses are typically valid data, not errors
                    # (e.g., fundamentals-semantic-view returns a list)
                    
                except (json.JSONDecodeError, TypeError):
                    # Content is not JSON - check for error keywords
                    # Only flag if it's clearly an exception/error message, not just the word "error" in data
                    content_lower = content.lower()
                    if any(keyword in content_lower for keyword in ["exception:", "traceback", "error:", "failed to"]):
                        has_error = True
                        error_messages.append(f"Tool execution error: {content[:500]}")
        
        # Check full conversation for tool role messages with errors
        for msg in full_conversation:
            if msg.get("role") == "tool":
                content = msg.get("content", "")
                
                # Try to parse as JSON first
                try:
                    parsed = json.loads(content)
                    
                    if isinstance(parsed, dict):
                        status = parsed.get("status")
                        if status and status.lower() not in ["ok", "success", "completed"]:
                            has_error = True
                            error_msg = parsed.get("error") or parsed.get("message") or f"Status: {status}"
                            error_messages.append(f"Tool error: {error_msg}")
                        elif "error" in parsed:
                            has_error = True
                            error_messages.append(f"Tool error: {parsed['error']}")
                    
                except (json.JSONDecodeError, TypeError):
                    # Check for actual error indicators (not just data containing "error")
                    content_lower = content.lower()
                    if any(keyword in content_lower for keyword in ["exception:", "traceback", "error:", "failed to"]):
                        has_error = True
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
                'while the agent', 'but the query returned'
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
            passed_criteria = record.get("passed_criteria", [])
            failed_criteria = record.get("failed_criteria", [])

            # Extract prompt text (user_query or first user_prompt)
            prompt_text = self._extract_prompt_text(record)
            
            conversation = self._build_conversation_data(record)
            tooling_result = self._extract_tooling_result(record)
            
            # Override status to NEEDS REVIEW if tool errors detected
            if tooling_result["has_error"]:
                status = "NEEDS REVIEW"
            
            # Store the full raw record for View Log (remove internal _line_number)
            full_record = {k: v for k, v in record.items() if not k.startswith("_")}

            rows_data.append({
                "idx": idx,
                "testrail_id": testrail_id,
                "name": name,
                "description": description,
                "prompt_text": prompt_text,
                "status": status,
                "final_response": final_response,
                "reasoning": reasoning,
                "passed_criteria": passed_criteria,
                "failed_criteria": failed_criteria,
                "full_record": full_record,
                "conversation": conversation,
                "tooling_result": tooling_result,
            })

        # Calculate stats based on final status (after tooling review override)
        passed = sum(1 for r in rows_data if r["status"] == "PASSED")
        failed = sum(1 for r in rows_data if r["status"] == "FAILED")
        needs_review = sum(1 for r in rows_data if r["status"] == "NEEDS REVIEW")
        success_rate = (passed / total * 100) if total > 0 else 0

        rows_json = json.dumps(rows_data, ensure_ascii=False)

        html = f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Q-Agent Scenario Results</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
    <link href="https://fonts.googleapis.com/icon?family=Material+Icons" rel="stylesheet">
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
            --md-sys-typescale-headline-large: 600 32px/40px 'Inter', sans-serif;
            --md-sys-typescale-headline-medium: 600 28px/36px 'Inter', sans-serif;
            --md-sys-typescale-title-large: 600 22px/28px 'Inter', sans-serif;
            --md-sys-typescale-title-medium: 500 16px/24px 'Inter', sans-serif;
            --md-sys-typescale-body-large: 400 16px/24px 'Inter', sans-serif;
            --md-sys-typescale-body-medium: 400 14px/20px 'Inter', sans-serif;
            --md-sys-typescale-body-small: 400 12px/16px 'Inter', sans-serif;
            --md-sys-typescale-label-large: 500 14px/20px 'Inter', sans-serif;
            --md-sys-typescale-label-medium: 500 12px/16px 'Inter', sans-serif;
            --md-sys-typescale-mono: 400 13px/20px 'JetBrains Mono', monospace;
            
            /* Shape */
            --md-sys-shape-corner-small: 8px;
            --md-sys-shape-corner-medium: 12px;
            --md-sys-shape-corner-large: 16px;
            --md-sys-shape-corner-extra-large: 28px;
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
            max-width: 1600px;
            margin: 0 auto;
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
            max-width: 1600px;
            margin: 24px auto;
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

        .stat-card.rate {{
            border-left: 4px solid var(--md-sys-color-tertiary);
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
        .stat-card.rate .stat-value {{ color: var(--md-sys-color-tertiary); }}

        /* Search */
        .search-container {{
            max-width: 1600px;
            margin: 0 auto 24px;
            padding: 0 24px;
        }}

        .search-field {{
            display: flex;
            align-items: center;
            background: var(--md-sys-color-surface-container-highest);
            border-radius: var(--md-sys-shape-corner-extra-large);
            padding: 8px 16px;
            gap: 12px;
            transition: background 0.2s;
        }}

        .search-field:focus-within {{
            background: var(--md-sys-color-surface-container);
            box-shadow: var(--md-sys-elevation-1);
        }}

        .search-field .material-icons {{
            color: var(--md-sys-color-on-surface-variant);
        }}

        .search-field input {{
            flex: 1;
            border: none;
            background: transparent;
            font: var(--md-sys-typescale-body-large);
            color: var(--md-sys-color-on-surface);
            outline: none;
        }}

        .search-field input::placeholder {{
            color: var(--md-sys-color-on-surface-variant);
        }}

        /* Table Container */
        .table-container {{
            max-width: 1600px;
            margin: 0 auto;
            padding: 0 24px 48px;
        }}

        .results-table {{
            width: 100%;
            border-collapse: collapse;
            background: var(--md-sys-color-surface);
            border-radius: var(--md-sys-shape-corner-large);
            overflow: hidden;
            box-shadow: var(--md-sys-elevation-1);
        }}

        .results-table thead {{
            background: var(--md-sys-color-surface-container);
        }}

        .results-table th {{
            font: var(--md-sys-typescale-label-large);
            color: var(--md-sys-color-on-surface-variant);
            text-align: left;
            padding: 16px 20px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            border-bottom: 1px solid var(--md-sys-color-outline-variant);
        }}

        .results-table td {{
            padding: 16px 20px;
            border-bottom: 1px solid var(--md-sys-color-outline-variant);
            vertical-align: top;
        }}

        .results-table tbody tr {{
            transition: background 0.15s;
        }}

        .results-table tbody tr:hover {{
            background: var(--md-sys-color-surface-container-low);
        }}

        .results-table tbody tr.failed {{
            background: var(--md-sys-color-error-container);
        }}

        .results-table tbody tr.failed:hover {{
            background: #F5D5D3;
        }}

        /* Status Badge */
        .status-badge {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 6px 12px;
            border-radius: var(--md-sys-shape-corner-small);
            font: var(--md-sys-typescale-label-medium);
            font-weight: 500;
        }}

        .status-badge.passed {{
            background: var(--md-sys-color-success-container);
            color: var(--md-sys-color-on-success-container);
        }}

        .status-badge.failed {{
            background: var(--md-sys-color-error-container);
            color: var(--md-sys-color-on-error-container);
        }}

        .status-badge.needs-review {{
            background: #FFF4E5;
            color: #E65100;
            border: 1px solid #FFB74D;
        }}

        .status-badge .material-icons {{
            font-size: 16px;
        }}

        /* Cell Content */
        .cell-prompt {{
            max-width: 350px;
            min-width: 250px;
        }}

        .prompt-id {{
            font: var(--md-sys-typescale-label-medium);
            color: var(--md-sys-color-primary);
            margin-bottom: 4px;
        }}

        .prompt-text {{
            font: var(--md-sys-typescale-body-medium);
            color: var(--md-sys-color-on-surface);
            white-space: pre-wrap;
            word-break: break-word;
            max-height: 120px;
            overflow-y: auto;
            line-height: 1.5;
        }}
        
        /* Scrollbar for prompt text */
        .prompt-text::-webkit-scrollbar {{
            width: 6px;
        }}

        .prompt-text::-webkit-scrollbar-track {{
            background: var(--md-sys-color-surface-container);
            border-radius: 3px;
        }}

        .prompt-text::-webkit-scrollbar-thumb {{
            background: var(--md-sys-color-primary);
            border-radius: 3px;
        }}

        .prompt-text::-webkit-scrollbar-thumb:hover {{
            background: var(--md-sys-color-primary-container);
        }}

        .cell-response {{
            max-width: 500px;
            min-width: 350px;
        }}

        .response-text {{
            font: var(--md-sys-typescale-body-medium);
            color: var(--md-sys-color-on-surface);
            max-height: 200px;
            overflow-y: auto;
            white-space: pre-wrap;
            padding-right: 8px;
        }}

        .cell-tooling {{
            max-width: 400px;
            min-width: 300px;
        }}

        .tooling-content {{
            font: var(--md-sys-typescale-body-small);
            color: var(--md-sys-color-on-surface);
        }}

        .cell-reasoning {{
            max-width: 600px;
            min-width: 400px;
        }}

        .reasoning-text {{
            font: var(--md-sys-typescale-body-small);
            color: var(--md-sys-color-on-surface);
            max-height: 200px;
            overflow-y: auto;
            white-space: pre-wrap;
            padding-right: 8px;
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
            padding: 2px 8px;
            border-radius: var(--md-sys-shape-corner-small);
            font: var(--md-sys-typescale-body-small);
        }}

        .tool-chip.success {{
            background: var(--md-sys-color-success-container);
            color: var(--md-sys-color-on-success-container);
        }}

        .tool-chip.neutral {{
            background: var(--md-sys-color-surface-container);
            color: var(--md-sys-color-on-surface-variant);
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
            white-space: pre-wrap;
            word-break: break-word;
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
            background: #1e293b;
            color: #e2e8f0;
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
            max-width: 1600px;
            margin: 0 auto;
            padding: 24px;
            text-align: center;
            font: var(--md-sys-typescale-body-small);
            color: var(--md-sys-color-on-surface-variant);
            border-top: 1px solid var(--md-sys-color-outline-variant);
        }}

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
        .response-text::-webkit-scrollbar {{
            width: 5px;
        }}

        .response-text::-webkit-scrollbar-track {{
            background: rgba(103, 80, 164, 0.08);
            border-radius: 3px;
        }}

        .response-text::-webkit-scrollbar-thumb {{
            background: rgba(103, 80, 164, 0.25);
            border-radius: 3px;
        }}

        .response-text::-webkit-scrollbar-thumb:hover {{
            background: rgba(103, 80, 164, 0.4);
        }}
    </style>
</head>
<body>
    <!-- App Bar -->
    <header class="app-bar">
        <div class="app-bar-content">
            <h1>
                <span class="material-icons">smart_toy</span>
                Q-Agent Scenario Results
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
        <div class="stat-card rate">
            <div class="stat-label">Success Rate</div>
            <div class="stat-value">{success_rate:.1f}%</div>
        </div>
    </section>

    <!-- Search -->
    <section class="search-container">
        <div class="search-field">
            <span class="material-icons">search</span>
            <input type="text" id="searchInput" placeholder="Search scenarios..." onkeyup="filterTable()">
        </div>
    </section>

    <!-- Results Table -->
    <section class="table-container">
        <table class="results-table" id="resultsTable">
            <thead>
                <tr>
                    <th>Status</th>
                    <th>Prompt</th>
                    <th>Q-Response</th>
                    <th>Tooling Result</th>
                    <th>Judge Reasoning</th>
                    <th>Full Log</th>
                    <th>Conversation</th>
                </tr>
            </thead>
            <tbody id="tableBody">
            </tbody>
        </table>
    </section>

    <!-- Footer -->
    <footer class="footer">
        Q-Agent Evaluation Framework | {self.jsonl_file_path.name}
    </footer>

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

    <script>
        // Scenario data
        const scenarioData = {rows_json};

        // Escape HTML for safe rendering
        function escapeHtml(text) {{
            if (!text) return '';
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        }}

        // Render table rows
        function renderTable(data) {{
            const tbody = document.getElementById('tableBody');
            tbody.innerHTML = '';

            if (data.length === 0) {{
                tbody.innerHTML = `
                    <tr>
                        <td colspan="6">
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
                    statusIcon = 'warning';
                    statusClass = 'needs-review';
                }} else {{
                    statusIcon = 'cancel';
                    statusClass = 'failed';
                }}

                // Build tooling result HTML
                let toolingHtml = '<div class="tooling-content">';
                if (row.tooling_result.tools_called.length > 0) {{
                    toolingHtml += '<div class="tooling-tools">';
                    row.tooling_result.tools_called.forEach(tool => {{
                        // Green for success (no errors), neutral otherwise
                        const chipClass = row.tooling_result.has_error ? 'neutral' : 'success';
                        toolingHtml += `<span class="tool-chip ${{chipClass}}">${{escapeHtml(tool)}}</span>`;
                    }});
                    toolingHtml += '</div>';
                }} else {{
                    toolingHtml += '<span style="color: var(--md-sys-color-on-surface-variant); font-style: italic;">No tools called</span>';
                }}
                
                if (row.tooling_result.has_error) {{
                    const errorMsg = row.tooling_result.error_message || 'Tool error detected';
                    toolingHtml += `
                        <div class="tooling-error">
                            <span class="material-icons">warning</span>
                            <span class="tooling-error-text">${{escapeHtml(errorMsg)}}</span>
                        </div>
                    `;
                }}
                toolingHtml += '</div>';

                tr.innerHTML = `
                    <td>
                        <span class="status-badge ${{statusClass}}">
                            <span class="material-icons">${{statusIcon}}</span>
                            ${{row.status}}
                        </span>
                    </td>
                    <td class="cell-prompt">
                        <div class="prompt-id">${{escapeHtml(row.testrail_id)}}</div>
                        <div class="prompt-text">${{escapeHtml(row.prompt_text || row.description || row.name)}}</div>
                    </td>
                    <td class="cell-response">
                        <div class="response-text">${{escapeHtml(row.final_response)}}</div>
                    </td>
                    <td class="cell-tooling">
                        ${{toolingHtml}}
                    </td>
                    <td class="cell-reasoning">
                        <div class="reasoning-text">${{escapeHtml(row.reasoning || 'No reasoning provided')}}</div>
                    </td>
                    <td class="cell-actions">
                        <div class="action-buttons">
                            <button class="md-button md-button-tonal" onclick="showLog(${{row.idx}})">
                                <span class="material-icons">timeline</span>
                                View Log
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
                `;

                tbody.appendChild(tr);
            }});
        }}

        // Show log modal with agent's reasoning trajectory
        function showLog(idx) {{
            const row = scenarioData[idx];
            const modal = document.getElementById('logModal');
            const title = document.getElementById('logModalTitle');
            const body = document.getElementById('logModalBody');

            title.textContent = `Agent Trajectory - ${{row.testrail_id}}`;

            // Filter full_conversation to exclude Judge Agent's system prompt and evaluation
            // Keep only: user messages, assistant messages (QAgent), and tool messages
            const fullConversation = row.full_record.full_conversation || [];
            const qagentConversation = fullConversation.filter(msg => {{
                // Exclude system messages (Judge Agent's prompt)
                if (msg.role === 'system') return false;
                
                // Exclude messages with judge-specific content
                const content = (msg.content || '').toLowerCase();
                if (content.includes('you are an expert ir professional evaluating') ||
                    content.includes('continue_test') ||
                    content.includes('finish_test')) {{
                    return false;
                }}
                
                // Keep user, assistant (QAgent), and tool messages
                return ['user', 'assistant', 'tool'].includes(msg.role);
            }});

            // Build agent trajectory object with only QAgent's reasoning
            const trajectory = {{
                user_prompts: row.full_record.user_prompts || [],
                assistant_responses: row.full_record.assistant_responses || [],
                tool_calls: row.full_record.tool_calls || [],
                tool_results: row.full_record.tool_results || [],
                qagent_conversation: qagentConversation,
                message_count: qagentConversation.length,
                raw_qagent_response: row.full_record.raw_qagent_response || null
            }};

            const jsonStr = JSON.stringify(trajectory, null, 2);
            
            body.innerHTML = `
                <div class="json-viewer">
                    <div class="json-toolbar">
                        <button class="md-button md-button-tonal" onclick="copyTrajectory(${{idx}})">
                            <span class="material-icons">content_copy</span>
                            Copy Trajectory
                        </button>
                    </div>
                    <pre class="json-content">${{escapeHtml(jsonStr)}}</pre>
                </div>
            `;

            modal.classList.add('active');
        }}

        // Copy trajectory to clipboard
        function copyTrajectory(idx) {{
            const row = scenarioData[idx];
            
            // Filter full_conversation to exclude Judge Agent's system prompt and evaluation
            const fullConversation = row.full_record.full_conversation || [];
            const qagentConversation = fullConversation.filter(msg => {{
                if (msg.role === 'system') return false;
                const content = (msg.content || '').toLowerCase();
                if (content.includes('you are an expert ir professional evaluating') ||
                    content.includes('continue_test') ||
                    content.includes('finish_test')) {{
                    return false;
                }}
                return ['user', 'assistant', 'tool'].includes(msg.role);
            }});

            const trajectory = {{
                user_prompts: row.full_record.user_prompts || [],
                assistant_responses: row.full_record.assistant_responses || [],
                tool_calls: row.full_record.tool_calls || [],
                tool_results: row.full_record.tool_results || [],
                qagent_conversation: qagentConversation,
                message_count: qagentConversation.length,
                raw_qagent_response: row.full_record.raw_qagent_response || null
            }};
            const jsonStr = JSON.stringify(trajectory, null, 2);
            navigator.clipboard.writeText(jsonStr).then(() => {{
                // Show brief feedback
                const btn = event.target.closest('button');
                const originalText = btn.innerHTML;
                btn.innerHTML = '<span class="material-icons">check</span> Copied!';
                setTimeout(() => {{
                    btn.innerHTML = originalText;
                }}, 2000);
            }});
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
                row.conversation.forEach(item => {{
                    const icon = item.type === 'user' ? 'person' : 'smart_toy';
                    const label = item.type === 'user' ? 'User' : 'Assistant';

                    html += `
                        <div class="message-item ${{item.type}}">
                            <div class="message-label">
                                <span class="material-icons">${{icon}}</span>
                                ${{label}}
                            </div>
                            <div class="message-content">${{escapeHtml(item.content)}}</div>
                        </div>
                    `;
                }});
            }}

            html += '</div>';
            body.innerHTML = html;

            modal.classList.add('active');
        }}

        // Close modal
        function closeModal(modalId) {{
            document.getElementById(modalId).classList.remove('active');
        }}

        // Filter table
        function filterTable() {{
            const query = document.getElementById('searchInput').value.toLowerCase();
            
            if (!query) {{
                renderTable(scenarioData);
                return;
            }}

            const filtered = scenarioData.filter(row => {{
                const searchText = [
                    row.testrail_id,
                    row.name,
                    row.description,
                    row.final_response,
                    row.status
                ].join(' ').toLowerCase();
                
                return searchText.includes(query);
            }});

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
