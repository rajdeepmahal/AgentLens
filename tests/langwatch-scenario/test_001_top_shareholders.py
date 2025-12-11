import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from src.utils.tool_checker import check_get_institutional_ownership_aggregate_tool


scenario.configure(
    default_model=settings.SCENARIO_MODEL,
    cache_key=settings.SCENARIO_CACHE_KEY,
    debug=settings.SCENARIO_DEBUG,
    verbose=True
)

@pytest.mark.asyncio
@pytest.mark.critical
@pytest.mark.full
async def test_get_institutional_ownership_aggregate_scenario_21398569():
    result = await scenario.run(
        name="Q-Agent can get the top 5 shareholders and rank them by their current position and provide me as of date",
        description=
        """
        The user is an Investor Relations (IR) analyst who needs a comprehensive, up-to-date overview of their company's institutional shareholder landscape.
        They want to know the top 5 shareholders ranked by current position size with as-of dates.
        """,
        set_id="q-chatbot-e2e-scenarios",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            scenario.user("Who are my top 5 shareholders? Rank them by their current position and provide me as of date?"),
            scenario.agent(),
            check_get_institutional_ownership_aggregate_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must get the institutional ownership aggregate for a company and rank the data by current position size",
                ])

        ],
        max_turns=2,
    )
    
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
