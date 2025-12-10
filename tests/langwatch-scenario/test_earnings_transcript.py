"""
Financial query scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_get_events_tool, check_get_transcript_tool, check_search_securities_tool

# Configure Scenario
scenario.configure(
    default_model=settings.SCENARIO_MODEL,
    cache_key=settings.SCENARIO_CACHE_KEY,  # None to disable caching
    debug=settings.SCENARIO_DEBUG,
    verbose=True  # Enable framework's built-in verbose output
)

@pytest.mark.asyncio
@pytest.mark.critical
@pytest.mark.full
async def test_earnings_inquiry_scenario():
    """
    Q-Agent can search for and provide information about Apple's recent earnings calls and summarize the transcripts
    """
    result = await scenario.run(
        name="Apple Recent Earnings Calls Inquiry",
        description=
        """
        The user is a financial analyst who needs to check the recent earnings calls of Apple
        and summarize the transcripts.
        """,
        set_id="q-chatbot-e2e-scenarios",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # Initial question
            scenario.user("Find Apple's recent earnings calls and summarize the transcripts"),
            scenario.agent(),
            check_search_securities_tool,
            check_get_events_tool,
            check_get_transcript_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide a information about Apple's recent earnings calls and summarizes the transcripts.",
                ]
            ),
        ],
        max_turns=6,
    )

    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"