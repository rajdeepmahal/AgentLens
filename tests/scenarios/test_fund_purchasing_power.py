"""
Fund purchasing power scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_search_funds_tool, check_get_institution_or_fund_purchasing_power_tool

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
async def test_fund_purchasing_power_scenario():
    """
    Test that Q-Agent can get the purchasing power of Vanguard Institutional Index Fund
    This requires both search_funds and get_institution_or_fund_purchasing_power tools
    """
    result = await scenario.run(
        name="Vanguard Institutional Index Fund Purchasing Power",
        description=(
            "The user asks about the purchasing power of Vanguard Institutional Index Fund."
        ),
        set_id="q-chatbot-fund-purchasing-power",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks about purchasing power of a specific fund
            scenario.user("What's the purchasing power of Vanguard Institutional Index Fund?"),
            scenario.agent(),
            # Verify search_funds tool was called first (to identify the fund)
            check_search_funds_tool,
            # Verify get_institution_or_fund_purchasing_power tool was called
            check_get_institution_or_fund_purchasing_power_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide the purchasing power of Vanguard Institutional Index Fund.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
