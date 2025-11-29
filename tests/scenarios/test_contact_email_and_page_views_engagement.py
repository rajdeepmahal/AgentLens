"""
Contact email and page views engagement scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import (
    check_get_contact_email_engagement_tool,
    check_get_contact_page_views_engagement_aggregate_tool
)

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
async def test_contact_email_and_page_views_engagement_scenario():
    """
    Test that Q-Agent can show which contacts opened emails and what pages they viewed afterward in the last 6 months
    This requires both get_contact_email_engagement and get_contact_page_views_engagement_aggregate tools
    """
    result = await scenario.run(
        name="Contact Email and Page Views Engagement",
        description=(
            "The user asks to see which contacts opened their emails and what pages they viewed afterward in the last 6 months."
        ),
        set_id="q-chatbot-contact-email-page-views-engagement",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks about contacts who opened emails and viewed pages
            scenario.user("Show me which contacts opened our emails and what pages they viewed afterward in the last 6 month"),
            scenario.agent(),
            # Verify get_contact_email_engagement tool was called
            check_get_contact_email_engagement_tool,
            # Verify get_contact_page_views_engagement_aggregate tool was called
            check_get_contact_page_views_engagement_aggregate_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide information about which contacts opened emails and what pages they viewed afterward in the last 6 months.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
