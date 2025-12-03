"""
Vanguard Microsoft holdings scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_search_securities_tool, check_get_institutional_ownership_aggregate_tool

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
async def test_vanguard_msft_holdings_scenario():
    """
    Test that Q-Agent can retrieve Vanguard Group's total holding of Microsoft (MSFT)
    as of a specific report date (September 30, 2025)
    """
    result = await scenario.run(
        name="Vanguard Group Microsoft Holdings Query",
        description=(
            "The user asks for The Vanguard Group's total holding (in shares) of Microsoft (MSFT) "
            "as of September 30, 2025 as a report date."
        ),
        set_id="q-chatbot-vanguard-msft-holdings",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks for Vanguard's Microsoft holdings as of specific report date
            scenario.user(
                """
                What was The Vanguard Group's total holding (in shares) of Microsoft (MSFT) "
                as of September 30, 2025 as a report date?
                """
            ),
            scenario.agent(),
            # Verify get_institutional_ownership_aggregate tool was called
            check_search_securities_tool,
            check_get_institutional_ownership_aggregate_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                      "QAgent must provide exactly 630,701,488 shares (no approximation)",
                    ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
