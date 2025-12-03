import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_get_institutional_ownership_aggregate_tool


# Configure Scenario
scenario.configure(
    default_model=settings.SCENARIO_MODEL,
    cache_key=settings.SCENARIO_CACHE_KEY,  # None to disable caching
    debug=settings.SCENARIO_DEBUG,
    verbose=True  # Enable framework's built-in verbose output
)

@pytest.mark.scenario_test
@pytest.mark.integration
@pytest.mark.financial
@pytest.mark.asyncio
async def test_get_institutional_ownership_aggregate_scenario():
    """
    Q-Agent can get the top 5 shareholders and rank them by their current position and provide me as of date
    """
    result = await scenario.run(
        name="Q-Agent can get the top 5 shareholders and rank them by their current position and provide me as of date",
        description=
        """
        The user is an Investor Relations (IR) analyst who needs a comprehensive, up-to-date overview of their company's institutional shareholder landscape.
        They want to know the top 5 shareholders ranked by current position size with as-of dates.
        """,
        set_id="q-agent-top-shareholders",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks about top shareholders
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
                    "QAgent returns the top 5 institutional shareholders, ranked strictly by current position size." 
                    "Each entry must include the report date, shown for all five institutions.",
                ])

        ],
        max_turns=2,
    )
    
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
    