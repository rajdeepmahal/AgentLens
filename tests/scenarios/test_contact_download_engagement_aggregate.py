"""
Contact download engagement aggregate scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_get_contact_download_engagement_aggregate_tool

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
async def test_contact_download_engagement_aggregate_scenario():
    """
    Test that Q-Agent can identify which contacts have the most unique downloads this year
    """
    result = await scenario.run(
        name="Contacts with Most Unique Downloads This Year",
        description=(
            "The user asks which contacts have the most unique downloads this year."
        ),
        set_id="q-chatbot-contact-download-engagement-aggregate",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks about contacts with most unique downloads this year
            scenario.user("Which contacts have the most unique downloads this year?"),
            scenario.agent(),
            # Verify get_contact_download_engagement_aggregate tool was called
            check_get_contact_download_engagement_aggregate_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must identify which contacts have the most unique downloads this year.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
