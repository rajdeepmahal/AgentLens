import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from src.utils.tool_checker import check_search_funds_tool, check_get_institution_or_fund_purchasing_power_tool

scenario.configure(
    default_model=settings.SCENARIO_MODEL,
    cache_key=settings.SCENARIO_CACHE_KEY,
    debug=settings.SCENARIO_DEBUG,
    verbose=True
)


@pytest.mark.asyncio
@pytest.mark.full
async def test_fund_purchasing_power_scenario():
    result = await scenario.run(
        name="Vanguard Institutional Index Fund Purchasing Power",
        description=(
            "The user asks about the purchasing power of Vanguard Institutional Index Fund."
        ),
        set_id="q-chatbot-e2e-scenarios",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks about purchasing power of a specific fund
            scenario.user("What's the purchasing power of Vanguard Institutional Index Fund?"),
            scenario.agent(),
            check_search_funds_tool,
            check_get_institution_or_fund_purchasing_power_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide the purchasing power of Vanguard Institutional Index Fund",
                ]
            ),
        ],
        max_turns=2,
    )

    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
