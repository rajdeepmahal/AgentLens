# ============================================================================
# Tool Call Checking Utilities
# ============================================================================

class ToolCheckError(AssertionError):
    """
    Raised when a required tool call is missing in a scenario run.
    """


def make_tool_checker(tool_name: str):
    """
    Factory function to create tool check assertion functions.

    This creates reusable assertion functions that verify a specific tool
    was called during a scenario. Use this to avoid duplicating tool check
    logic across multiple test files.

    Args:
        tool_name: Name of the tool to check for (e.g., "search_securities")

    Returns:
        A function that can be used in scenario scripts to assert tool usage

    Usage:
        # Create a checker
        check_search_securities = make_tool_checker("search_securities")

        # Use in scenario script
        script=[
            scenario.user("What is NVIDIA stock price?"),
            scenario.agent(),
            check_search_securities,  # Asserts search_securities was called
            scenario.succeed(),
        ]
    """
    import scenario

    def check_tool(state: scenario.ScenarioState):
        has_tool = state.has_tool_call(tool_name)

        if not has_tool:
            # Extract all tool calls for debugging
            # Following the Scenario framework's recommended approach:
            # https://scenario.langwatch.ai/testing-guides/tool-calling
            all_tools = []
            
            # Iterate through ALL messages to capture all tool calls (supports multi-turn scenarios)
            for msg in state.messages:
                tool_calls = None
                
                # Try to get tool_calls from message
                if hasattr(msg, 'tool_calls'):
                    tool_calls = msg.tool_calls
                elif isinstance(msg, dict):
                    tool_calls = msg.get('tool_calls') or msg.get('toolCalls')
                
                if tool_calls:
                    for tc in tool_calls:
                        tool_name_extracted = None
                        
                        # Extract tool name using Scenario's structure: tc.function.name
                        if hasattr(tc, 'function'):
                            func = tc.function
                            if hasattr(func, 'name'):
                                tool_name_extracted = func.name
                            elif isinstance(func, dict):
                                tool_name_extracted = func.get('name')
                        # Fallback to dict structure
                        elif isinstance(tc, dict):
                            func = tc.get('function', {})
                            if isinstance(func, dict):
                                tool_name_extracted = func.get('name')
                            elif hasattr(func, 'name'):
                                tool_name_extracted = func.name
                        
                        if tool_name_extracted:
                            all_tools.append(tool_name_extracted)

            # Format the error message
            if all_tools:
                # Remove duplicates while preserving order
                unique_tools = list(dict.fromkeys(all_tools))
                tools_str = ', '.join([f"'{tool}'" for tool in unique_tools])
                error_msg = (
                    f"Expected '{tool_name}' tool to be called.\n"
                    f"Tools actually called: [{tools_str}]"
                )
            else:
                error_msg = (
                    f"Expected '{tool_name}' tool to be called.\n"
                    f"Tools actually called: None (no tools were called in this scenario)"
                )

            raise ToolCheckError(error_msg)

    # Set a readable name for better error messages
    check_tool.__name__ = f"check_{tool_name}_tool"
    return check_tool


# All supported tool names for dynamic checker generation
# Organized by category matching QAgent tool structure
_TOOL_NAMES = [
    # ========================================================================
    # Chat Presentation Tools (5 tools)
    # ========================================================================
    "present_activity_details_card",
    "present_canvas",
    "present_choices_to_user",
    "present_contact_details_card",
    "present_widget_builder",
    
    # ========================================================================
    # Dashboard Presentation Tools (6 tools)
    # ========================================================================
    "present_calendar",
    "present_chart",
    "present_commentary",
    "present_data_table",
    "present_kpis",
    "present_picture",
    
    # ========================================================================
    # Standard Tools - Activities & Interactions
    # ========================================================================
    "get_activities",
    "get_activities_aggregate",  # desktop activities
    "get_platform_activities_aggregate",  # platform activities/interactions
    "create_update_activity",  # desktop activity
    "create_update_platform_activity",  # platform activity/interactions
    "delete_activity",
    
    # ========================================================================
    # Standard Tools - Contacts
    # ========================================================================
    "get_contacts_desktop",
    "get_contacts_platform",
    "create_update_contact_desktop",
    "create_update_contact_platform",
    "search_contacts_desktop",
    "search_contacts_platform",
    
    # ========================================================================
    # Standard Tools - Engagements
    # ========================================================================
    "get_engagements",
    "get_engagement_similarity",
    "get_contact_email_engagement",
    "get_contact_download_engagement_aggregate",
    "get_contact_event_engagement_aggregate",
    "get_contact_page_views_engagement_aggregate",
    "get_email_activity_aggregate",
    "get_event_engagement_aggregate",
    "get_web_downloads_aggregate",
    "get_web_page_views_aggregate",
    
    # ========================================================================
    # Standard Tools - Events
    # ========================================================================
    "get_events",
    
    # ========================================================================
    # Standard Tools - Earnings
    # ========================================================================
    "get_earnings_workflow",
    "get_earnings_workflow_step_states",
    
    # ========================================================================
    # Standard Tools - Ownership
    # ========================================================================
    "get_fund_ownership_aggregate",
    "get_institutional_ownership_aggregate",
    "get_institution_or_fund_purchasing_power",
    
    # ========================================================================
    # Standard Tools - Institutions & Funds
    # ========================================================================
    "get_institutions",
    "get_institutional_contacts",
    "create_update_institution",
    "search_institutions",
    "search_funds",
    
    # ========================================================================
    # Standard Tools - Market Data
    # ========================================================================
    "get_stock_quote",
    "get_securities",
    "get_transcript",
    "get_peers",
    "search_securities",
    
    # ========================================================================
    # Standard Tools - News
    # ========================================================================
    "get_news_details",
    "get_news_headlines",
    
    # ========================================================================
    # System Tools
    # ========================================================================
    "calculator",  # Performs math operations with variable substitution and array functions
    "request_missing_tools",  # Requests additional tools when needed
    
    # ========================================================================
    # Widget Refresh Extract Tools
    # ========================================================================
    "tool_call_refresh",  # Used for widget refresh extraction
]

# Dynamically generate all tool checker functions and add to module globals
# This creates check_<tool_name>_tool for each tool in _TOOL_NAMES
for _tool_name in _TOOL_NAMES:
    _checker_name = f"check_{_tool_name}_tool"
    globals()[_checker_name] = make_tool_checker(_tool_name)
