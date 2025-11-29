"""
Earnings workflow scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_get_earnings_workflow_tool, check_get_earnings_workflow_step_states_tool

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
async def test_earnings_workflow_scenario():
    """
    Test that Q-Agent can retrieve details of the most recent earnings call script
    that the user has been working on in Co-Pilot
    """
    result = await scenario.run(
        name="Most Recent Earnings Call Script Details",
        description=(
            "The user asks to see the details of their most recent earnings call script "
            "that they've been working on in Co-Pilot."
        ),
        set_id="q-chatbot-earnings-workflow",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks for details of their most recent earnings call script
            scenario.user("Show me the details of my most recent earnings call script that I've been working on in Co-Pilot"),
            scenario.agent(),
            # Verify get_earnings_workflow tool was called
            check_get_earnings_workflow_tool,
            # Verify get_earnings_workflow_step_states tool was called
            check_get_earnings_workflow_step_states_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide the details of the user's most recent earnings call script from Co-Pilot.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
