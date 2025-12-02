"""
Fund ownership aggregate scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_get_fund_ownership_aggregate_tool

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
async def test_fund_ownership_aggregate_scenario():
    """
    Test that Q-Agent can get the top 20 funds by position size and their recent changes
    """
    result = await scenario.run(
        name="Top 20 Funds by Position Size and Recent Changes",
        description=(
            "The user asks for the top 20 funds by position size and their recent changes."
        ),
        set_id="q-chatbot-fund-ownership-aggregate",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks for top 20 funds by position size and recent changes
            scenario.user("Show me the top 20 funds by position size and their recent changes"),
            scenario.agent(),
            # Verify get_fund_ownership_aggregate tool was called
            check_get_fund_ownership_aggregate_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide the top 20 funds by position size and their recent changes.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
