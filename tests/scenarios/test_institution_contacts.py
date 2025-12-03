import pytest
import scenario
import logging
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_search_institutions_tool, check_get_institutional_contacts_tool, check_search_contacts_tool

logger = logging.getLogger(__name__)

# Configure Scenario
scenario.configure(
    default_model=settings.SCENARIO_MODEL,
    cache_key=settings.SCENARIO_CACHE_KEY,
    debug=settings.SCENARIO_DEBUG,
    verbose=True
)


@pytest.mark.asyncio
async def test_institutional_contacts_check():
    """
    Test that Q-Agent can provide information about Wellington Management Co. LLP and list at least two of their contacts.
    """
    result = await scenario.run(
        name="Institutional Contacts Check",
        description=(
            "The user asks about Wellington Management Co. LLP and list at least two of their contacts."
        ),
        set_id="q-chatbot-institutional-contacts-check",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            # User asks a question that requires searching for a security
            scenario.user("Provide information on Wellington Management Co. LLP and list two of their contacts?"),
            # Agent should respond (and call search_securities tool internally)
            scenario.agent(),
            check_search_institutions_tool,
            check_get_institutional_contacts_tool,
            check_search_contacts_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide the information on Wellington Management Co. LLP and list two of their contacts.",
                    "QAgent must compile information on Wellington Management Co. LLP and identify two key contacts.",
                    "Institution Details (Include any of the following fields): Type, Location, Investment Style, Manager Style, Turnover"
                    "Contact Details (Include any of the following fields for two individuals): Email, Phone, Role / Title, Bio / Biography"
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"


