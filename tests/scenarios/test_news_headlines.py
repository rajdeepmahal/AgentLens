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


@pytest.mark.asyncio
@pytest.mark.critical
@pytest.mark.full
async def test_news_headlines_scenario():
    """
    Q-Agent can retrieve the latest news headlines about NVIDIA
    """
    result = await scenario.run(
        name="Latest News Headlines about NVIDIA",
        description=(
            "The user asks to see the latest news headlines about NVIDIA."
        ),
        set_id="q-chatbot-e2e-scenarios",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks for latest news headlines about NVIDIA
            scenario.user("Show me the latest news headlines about NVIDIA"),
            scenario.agent(),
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
