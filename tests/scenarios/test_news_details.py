"""
News details scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_get_news_details_tool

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
async def test_news_details_scenario():
    """
    Test that Q-Agent can provide details on the most significant news story
    """
    result = await scenario.run(
        name="Details on Most Significant News Story",
        description=(
            "The user asks for details on the most significant news story."
        ),
        set_id="q-chatbot-news-details",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks for details on the most significant news story
            scenario.user("Can you give me details on the most significant news story?"),
            scenario.agent(),
            # Verify get_news_details tool was called
            check_get_news_details_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide details on the most significant news story.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
