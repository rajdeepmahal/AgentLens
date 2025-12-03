"""
Schedule meeting complex scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import (
    check_search_contacts_tool,
    check_request_missing_tools,
    check_search_institutions_tool,
    check_create_update_activity_tool,
    check_present_activity_details_card_tool
)

# Configure Scenario
scenario.configure(
    default_model=settings.SCENARIO_MODEL,
    cache_key=settings.SCENARIO_CACHE_KEY,
    debug=settings.SCENARIO_DEBUG,
    verbose=True
)


@pytest.mark.asyncio
async def test_schedule_meeting_complex_scenario():
    """
    Test that Q-Agent can schedule a meeting with Abhishek Bhalla from The Vanguard Group next Tuesday at 2pm
    This requires multiple tools: search_contact, request_missing_tools, search_institutions, create_update_activity, present_activity_details_card
    """
    result = await scenario.run(
        name="Schedule Meeting with Abhishek Bhalla from The Vanguard Group",
        description=(
            "The user asks to schedule a meeting with Abhishek Bhalla from The Vanguard Group next Tuesday at 2pm."
        ),
        set_id="q-chatbot-schedule-meeting-complex",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks to schedule a meeting
            scenario.user("Schedule a meeting with Abhishek Bhalla from The Vanguard Group next Tuesday at 2pm"),
            scenario.agent(),
            check_search_contacts_tool,
            check_create_update_activity_tool,
            check_present_activity_details_card_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must handle the request to schedule a meeting with Abhishek Bhalla from The Vanguard Group.",
                    "QAgent will generate a preview of the meeting with Abhishek Bhalla, asking the user to review the details and confirm whether they wish to proceed. A 'Save' button will be displayed."
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
