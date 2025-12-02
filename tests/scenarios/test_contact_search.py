"""
Employee information query scenario tests for Q Chatbot
"""
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_search_contacts_tool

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
async def test_employee_info_abhishek_bhalla_vanguard():
    """
    User asks about Abhishek Bhalla's employment status and position at The Vanguard Group, Inc.
    """
    result = await scenario.run(
        name="Contact Information - Abhishek Bhalla at Vanguard",
        description=
        """
        User is an institutional investor relations analyst at a large asset management firm, performing due diligence on executive and employee rosters
        at The Vanguard Group, Inc. They are preparing internal records and need to verify employment information for Abhishek Bhalla.
        """,
        cache_key=settings.SCENARIO_CACHE_KEY,  # Use global cache setting from .env
        set_id="ir-contact-information-vanguard",
        script=[
            # User asks about employee information
            scenario.user("Does Abhishek Bhalla work at The Vanguard Group, Inc., and if so, what is his position or title?"),
            scenario.agent(),
            scenario.judge(),
            check_search_contacts_tool,  # Custom assertion to verify search_contacts tool was called
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "Q-Agent must provide Abhishek Bhalla's position at The Vanguard Group, Inc.",
                ]
            ),
        ],
        max_turns=2,
    )

    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"

