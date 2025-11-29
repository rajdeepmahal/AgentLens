"""
Engagement quarter comparison scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_get_engagement_tool, check_calculator_tool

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
async def test_engagement_quarter_comparison_scenario():
    """
    Test that Q-Agent can compare this quarter's engagement to last quarter
    This requires both get_engagement and calculator tools
    """
    result = await scenario.run(
        name="Engagement Quarter Comparison",
        description=(
            "The user asks how this quarter's engagement compares to last quarter."
        ),
        set_id="q-chatbot-engagement-quarter-comparison",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks for quarter comparison
            scenario.user("How does this quarter's engagement compare to last quarter?"),
            scenario.agent(),
            # Verify get_engagement tool was called
            check_get_engagement_tool,
            # Verify calculator tool was called
            check_calculator_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must compare this quarter's engagement to last quarter.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
