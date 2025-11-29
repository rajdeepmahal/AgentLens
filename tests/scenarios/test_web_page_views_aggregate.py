"""
Web page views aggregate scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_get_web_page_views_aggregate_tool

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
async def test_web_page_views_aggregate_scenario():
    """
    Test that Q-Agent can retrieve total page views on investor relations website for the last 30 days
    """
    result = await scenario.run(
        name="Total Page Views for Last 30 Days",
        description=(
            "The user asks to see the total page views on their investor relations website for the last 30 days."
        ),
        set_id="q-chatbot-web-page-views-aggregate",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks for total page views for last 30 days
            scenario.user("Show me the total page views on our investor relations website for the last 30 days"),
            scenario.agent(),
            # Verify get_web_page_views_aggregate tool was called
            check_get_web_page_views_aggregate_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide the total page views on the investor relations website for the last 30 days.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
