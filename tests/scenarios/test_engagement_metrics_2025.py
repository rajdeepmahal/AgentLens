"""
Engagement metrics for 2025 scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_get_engagements_tool, check_get_email_activity_aggregate_tool

# Configure Scenario
scenario.configure(
    default_model=settings.SCENARIO_MODEL,
    cache_key=settings.SCENARIO_CACHE_KEY,
    debug=settings.SCENARIO_DEBUG,
    verbose=True
)


@pytest.mark.asyncio
@pytest.mark.full
async def test_engagement_metrics_2025_scenario():
    """
    Q-Agent can provide overall engagement metrics for 2025 and tell how many emails were opened
    """
    result = await scenario.run(
        name="Overall Engagement Metrics for 2025",
        description=(
            "The user asks for overall engagement metrics for 2025 and wants to know how many emails were opened."
        ),
        set_id="q-chatbot-e2e-scenarios",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks for overall engagement metrics for 2025
            scenario.user("Give me overall engagement metrics for 2025 and tell me how many emails were opened"),
            scenario.agent(),
            check_get_engagements_tool,
            check_get_email_activity_aggregate_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide overall engagement metrics for 2025 and tell how many emails were opened.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
