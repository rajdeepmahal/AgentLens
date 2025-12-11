# ============================================================================
# Tool Call Checking Utilities
# ============================================================================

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
            all_tools = []
            for msg in state.messages:
                if hasattr(msg, 'tool_calls') and msg.tool_calls:
                    all_tools.extend([tc.function.name for tc in msg.tool_calls])

            assert False, (
                f"Expected '{tool_name}' tool to be called.\n"
                f"Tools actually called: {all_tools or 'None'}"
            )

    # Set a readable name for better error messages
    check_tool.__name__ = f"check_{tool_name}_tool"
    return check_tool


# All supported tool names for dynamic checker generation
_TOOL_NAMES = [
    # Activity & Engagement Tools
    "calculator", 
    "create_or_update_activity", 
    "create_update_activity",
    "create_or_update_custom_contact", 
    "delete_activity", 
    "get_activities_aggregate",
    "present_activity_details_card", 
    "get_contact", 
    "get_contact_download_engagement_aggregate",
    "get_contact_email_engagement", 
    "get_contact_email_engagement_aggregate",
    "get_contact_event_engagement_aggregate", 
    "get_contact_page_views_engagement_aggregate",
    "get_email_activity_aggregate", 
    "get_engagement", 
    "get_engagement_similarity", 
    "get_engagements",
    # Earnings & Workflow Tools
    "get_earnings_workflow", 
    "get_earnings_workflow_step_states",
    # Event Tools
    "get_event_engagement_aggregate", 
    "get_events",
    # Fund & Ownership Tools
    "get_fund_ownership_aggregate", 
    "get_institutional_contacts", 
    "get_institutional_ownership",
    "get_institutional_ownership_aggregate", 
    "get_institution_or_fund_purchasing_power",
    # News & Research Tools
    "get_news_details", 
    "get_news_headlines", 
    "get_peers",
    # Search Tools
    "search_contact", 
    "search_contacts", 
    "search_funds", 
    "search_institutions", 
    "search_securities",
    # Securities & Stock Tools
    "get_securities", 
    "get_stock_quote",
    # Transcript Tools
    "get_transcript",
    # Web Analytics Tools
    "get_web_downloads_aggregate", 
    "get_web_page_views_aggregate",
    # Utility Tools
    "present_choices_to_user", 
    "request_missing_tools",
]

# Dynamically generate all tool checker functions and add to module globals
# This creates check_<tool_name>_tool for each tool in _TOOL_NAMES
for _tool_name in _TOOL_NAMES:
    _checker_name = f"check_{_tool_name}_tool"
    globals()[_checker_name] = make_tool_checker(_tool_name)