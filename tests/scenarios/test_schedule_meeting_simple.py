"""
Schedule meeting simple scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_search_contacts_tool, check_present_choices_to_user_tool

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
async def test_schedule_meeting_simple_scenario():
    """
    Test that Q-Agent can schedule a meeting with John Smith from Fidelity next Tuesday at 2pm
    """
    result = await scenario.run(
        name="Schedule Meeting with John Smith from Fidelity",
        description=(
            "The user asks to schedule a meeting with John Smith from Fidelity next Tuesday at 2pm."
        ),
        set_id="q-chatbot-schedule-meeting-simple",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks to schedule a meeting
            scenario.user("Schedule a meeting with John Smith from Fidelity next Tuesday at 2pm"),
            scenario.agent(),
            # Verify search_contacts tool was called
            check_search_contacts_tool,
            # Verify present_choices_to_user tool was called
            check_present_choices_to_user_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must handle the request to schedule a meeting with John Smith from Fidelity.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
