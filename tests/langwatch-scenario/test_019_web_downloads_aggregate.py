import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from src.utils.tool_checker import check_get_web_downloads_aggregate_tool

scenario.configure(
    default_model=settings.SCENARIO_MODEL,
    cache_key=settings.SCENARIO_CACHE_KEY,
    debug=settings.SCENARIO_DEBUG,
    verbose=True
)


@pytest.mark.asyncio
@pytest.mark.full
async def test_web_downloads_aggregate_scenario():
    result = await scenario.run(
        name="Q-Agent can retrieve the download engagement data for the past 7 days",
        description=(
            "The user asks to retrieve the download engagement data for the past 7 days."
        ),
        set_id="q-chatbot-e2e-scenarios",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            scenario.user("Retrieve the download engagement data for the past 7 days"),
            scenario.agent(),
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

    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
