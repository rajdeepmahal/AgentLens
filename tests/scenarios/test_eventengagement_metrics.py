import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_get_event_engagement_aggregate_tool, check_calculator_tool

# Configure Scenario
scenario.configure(
    default_model=settings.SCENARIO_MODEL,
    cache_key=settings.SCENARIO_CACHE_KEY,  # None to disable caching
    debug=settings.SCENARIO_DEBUG,
    verbose=True  # Enable framework's built-in verbose output
)


@pytest.mark.scenario_test
@pytest.mark.integration
@pytest.mark.financial
@pytest.mark.asyncio
async def test_event_engagement_data_scenario():
    """
    Q-Agent can access the event engagement data
    """
    result = await scenario.run(
        name="Event Engagement Data Check",
        description=
        """
        The user is a financial analyst who needs to access the event engagement data for the company.

        Specifically, the user is looking for answers to the following questions:
        - How many people attended my most recent event? Break this down by total and unique views.
        - How does this compare to my previous event?
        - Which of my last 4 events had the most attendees?
        - Can you give me a breakdown of the live and replay views at my last 4 events?

        The scenario is designed to test whether Q-Agent can access the event engagement data without any errors.
        """,
        set_id="q-chatbot-event-engagement",
        cache_key=settings.SCENARIO_CACHE_KEY,
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "Q-Agent can access the number of people attended my most recent event. Break this down by total and unique views.",
                    "Q-Agent can access how this compares to my previous event.",
                    "Q-Agent can access which of my last 4 events had the most attendees.",
                    "Q-Agent can access the breakdown of the live and replay views at my last 4 events.",
                ])
        ],
            script=[
                scenario.user("How many people attended my most recent event? Break this down by total and unique views."),
                scenario.agent(),
                scenario.user("How does this compare to my previous event?"),
                scenario.agent(),
                scenario.user("Which of my last 4 events had the most attendees?"),
                scenario.agent(),
                scenario.user("Can you give me a breakdown of the live and replay views at my last 4 events?"),
                scenario.agent(),
                check_get_event_engagement_aggregate_tool,
                check_calculator_tool,
                scenario.judge(),
                scenario.succeed()
        ],
        max_turns=11,
    )
    
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"
    