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

    def _generate_html(self, records: List[Dict[str, Any]]) -> str:
        """Generate the complete HTML content."""
        total = len(records)
        passed = sum(1 for r in records if r.get("status") == "PASSED")
        failed = total - passed
        success_rate = (passed / total * 100) if total > 0 else 0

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

            conversation = self._build_conversation_data(record)
            
            # Store the full raw record for View Log (remove internal _line_number)
            full_record = {k: v for k, v in record.items() if not k.startswith("_")}

            rows_data.append({
                "idx": idx,
                "testrail_id": testrail_id,
                "name": name,
                "description": description,
                "status": status,
                "final_response": final_response,
                "reasoning": reasoning,
                "passed_criteria": passed_criteria,
                "failed_criteria": failed_criteria,
                "full_record": full_record,
                "conversation": conversation,
            })

        rows_json = json.dumps(rows_data, ensure_ascii=False)

        html = f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Q-Agent Scenario Results</title>
    <link href="https://fonts.googleapis.com/css2?family=Roboto:wght@300;400;500;700&family=Roboto+Mono:wght@400;500&display=swap" rel="stylesheet">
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
            --md-sys-typescale-headline-large: 500 32px/40px 'Roboto', sans-serif;
            --md-sys-typescale-headline-medium: 500 28px/36px 'Roboto', sans-serif;
            --md-sys-typescale-title-large: 500 22px/28px 'Roboto', sans-serif;
            --md-sys-typescale-title-medium: 500 16px/24px 'Roboto', sans-serif;
            --md-sys-typescale-body-large: 400 16px/24px 'Roboto', sans-serif;
            --md-sys-typescale-body-medium: 400 14px/20px 'Roboto', sans-serif;
            --md-sys-typescale-body-small: 400 12px/16px 'Roboto', sans-serif;
            --md-sys-typescale-label-large: 500 14px/20px 'Roboto', sans-serif;
            --md-sys-typescale-label-medium: 500 12px/16px 'Roboto', sans-serif;
            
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

        .status-badge .material-icons {{
            font-size: 16px;
        }}

        /* Cell Content */
        .cell-prompt {{
            max-width: 300px;
        }}

        .prompt-id {{
            font: var(--md-sys-typescale-label-medium);
            color: var(--md-sys-color-primary);
            margin-bottom: 4px;
        }}

        .prompt-text {{
            font: var(--md-sys-typescale-body-medium);
            color: var(--md-sys-color-on-surface);
            display: -webkit-box;
            -webkit-line-clamp: 3;
            -webkit-box-orient: vertical;
            overflow: hidden;
        }}

        .cell-response {{
            max-width: 400px;
        }}

        .response-text {{
            font: var(--md-sys-typescale-body-medium);
            color: var(--md-sys-color-on-surface);
            max-height: 150px;
            overflow-y: auto;
            white-space: pre-wrap;
            padding-right: 8px;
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
            font-family: 'Roboto Mono', monospace;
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
            font-family: 'Roboto Mono', monospace;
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
                        <td colspan="5">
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
                
                const statusIcon = row.status === 'PASSED' ? 'check_circle' : 'cancel';
                const statusClass = row.status === 'PASSED' ? 'passed' : 'failed';

                tr.innerHTML = `
                    <td>
                        <span class="status-badge ${{statusClass}}">
                            <span class="material-icons">${{statusIcon}}</span>
                            ${{row.status}}
                        </span>
                    </td>
                    <td class="cell-prompt">
                        <div class="prompt-id">${{escapeHtml(row.testrail_id)}}</div>
                        <div class="prompt-text">${{escapeHtml(row.description || row.name)}}</div>
                    </td>
                    <td class="cell-response">
                        <div class="response-text">${{escapeHtml(row.final_response)}}</div>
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

        // Show log modal with full JSON record
        function showLog(idx) {{
            const row = scenarioData[idx];
            const modal = document.getElementById('logModal');
            const title = document.getElementById('logModalTitle');
            const body = document.getElementById('logModalBody');

            title.textContent = `Full Log - ${{row.testrail_id}}`;

            // Pretty print the full JSON record
            const jsonStr = JSON.stringify(row.full_record, null, 2);
            
            body.innerHTML = `
                <div class="json-viewer">
                    <div class="json-toolbar">
                        <button class="md-button md-button-tonal" onclick="copyJson(${{idx}})">
                            <span class="material-icons">content_copy</span>
                            Copy JSON
                        </button>
                    </div>
                    <pre class="json-content">${{escapeHtml(jsonStr)}}</pre>
                </div>
            `;

            modal.classList.add('active');
        }}

        // Copy JSON to clipboard
        function copyJson(idx) {{
            const row = scenarioData[idx];
            const jsonStr = JSON.stringify(row.full_record, null, 2);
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
