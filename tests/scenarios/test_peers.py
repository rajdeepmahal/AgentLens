"""
Peers scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_get_peers_tool, check_get_securities_tool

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
async def test_peers_scenario():
    """
    Test that Q-Agent can retrieve peer companies information
    This requires both get_peers and get_securities tools
    """
    result = await scenario.run(
        name="Get Peer Companies",
        description=(
            "The user asks who their peers are."
        ),
        set_id="q-chatbot-peers",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks about their peers
            scenario.user("Who are my peers?"),
            scenario.agent(),
            # Verify get_peers tool was called
            check_get_peers_tool,
            # Verify get_securities tool was called
            check_get_securities_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide information about the user's peer companies.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
