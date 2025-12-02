"""
Fund search scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_search_funds_tool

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
async def test_fund_search_scenario():
    """
    Test that Q-Agent can find information about the American Balanced Fund
    """
    result = await scenario.run(
        name="American Balanced Fund Information Search",
        description=(
            "The user asks for information about the American Balanced Fund."
        ),
        set_id="q-chatbot-fund-search",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks for information about a specific fund
            scenario.user("Can you find information about the American Balanced Fund?"),
            scenario.agent(),
            # Verify search_funds tool was called
            check_search_funds_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide information about the American Balanced Fund.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
