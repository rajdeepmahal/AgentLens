"""
Get activities list scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_get_activities_aggregate_tool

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
async def test_get_activities_list_scenario():
    """
    Test that Q-Agent can provide a text list of the user's 5 most current activities
    """
    result = await scenario.run(
        name="Get 5 Most Current Activities",
        description=(
            "The user asks for a text list of their 5 most current activities."
        ),
        set_id="q-chatbot-get-activities-list",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks for their 5 most current activities
            scenario.user("Provide a text list of my 5 most current activities"),
            scenario.agent(),
            # Verify get_activities_aggregate tool was called
            check_get_activities_aggregate_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide a text list of the user's 5 most current activities.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
