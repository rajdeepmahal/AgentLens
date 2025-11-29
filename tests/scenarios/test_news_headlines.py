"""
News headlines scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_get_news_headlines_tool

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
async def test_news_headlines_scenario():
    """
    Test that Q-Agent can retrieve the latest news headlines about NVIDIA
    """
    result = await scenario.run(
        name="Latest News Headlines about NVIDIA",
        description=(
            "The user asks to see the latest news headlines about NVIDIA."
        ),
        set_id="q-chatbot-news-headlines",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks for latest news headlines about NVIDIA
            scenario.user("Show me the latest news headlines about NVIDIA"),
            scenario.agent(),
            # Verify get_news_headlines tool was called
            check_get_news_headlines_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide the latest news headlines about NVIDIA.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
