"""
Web downloads aggregate scenario tests for Q Agent
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_get_web_downloads_aggregate_tool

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
async def test_web_downloads_aggregate_scenario():
    """
    Test that Q-Agent can retrieve the download engagement data for the past 7 days
    """
    result = await scenario.run(
        name="Q-Agent can retrieve the download engagement data for the past 7 days",
        description=(
            "The user asks to retrieve the download engagement data for the past 7 days."
        ),
        set_id="q-agent-web-downloads-aggregate",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks for download engagement data for the past 7 days
            scenario.user("Retrieve the download engagement data for the past 7 days"),
            scenario.agent(),
            # Verify get_web_downloads_aggregate tool was called
            check_get_web_downloads_aggregate_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide the download engagement data for the past 7 days.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
