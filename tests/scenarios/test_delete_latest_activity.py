"""
Delete latest activity scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import (
    check_get_activities_aggregate_tool,
    check_delete_activity_tool,
    check_present_activity_details_card_tool
)

# Configure Scenario
scenario.configure(
    default_model=settings.SCENARIO_MODEL,
    cache_key=settings.SCENARIO_CACHE_KEY,
    debug=settings.SCENARIO_DEBUG,
    verbose=True
)


@pytest.mark.scenario_test
@pytest.mark.integration
@pytest.mark.financial
@pytest.mark.tool_check
@pytest.mark.asyncio
async def test_delete_latest_activity_scenario():
    """
    Test that Q-Agent can delete the user's latest activity
    This requires get_activities_aggregate, delete_activity, and present_activity_details_card tools
    """
    result = await scenario.run(
        name="Delete Latest Activity",
        description=(
            "The user asks to delete their latest activity."
        ),
        set_id="q-chatbot-delete-latest-activity",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks to delete their latest activity
            scenario.user("Delete my latest activity"),
            scenario.agent(),
            # Verify get_activities_aggregate tool was called (to find the latest activity)
            check_get_activities_aggregate_tool,
            # Verify delete_activity tool was called
            check_delete_activity_tool,
            # Verify present_activity_details_card tool was called
            check_present_activity_details_card_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must delete the user's latest activity.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
