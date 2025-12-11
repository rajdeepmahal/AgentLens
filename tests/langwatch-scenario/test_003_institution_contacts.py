import logging
import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from src.utils.tool_checker import check_search_institutions_tool, check_get_institutional_contacts_tool, check_search_contacts_tool

logger = logging.getLogger(__name__)

scenario.configure(
    default_model=settings.SCENARIO_MODEL,
    cache_key=settings.SCENARIO_CACHE_KEY,
    debug=settings.SCENARIO_DEBUG,
    verbose=True
)


@pytest.mark.asyncio
@pytest.mark.critical
async def test_institutional_contacts_check():
    result = await scenario.run(
        name="Institutional Contacts Check",
        description=(
            "The user asks about Wellington Management Co. LLP and list at least two of their contacts."
        ),
        set_id="q-chatbot-e2e-scenarios",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            scenario.user("Provide information on Wellington Management Co. LLP and list two of their contacts?"),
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
                    "QAgent must provide the Institution Details (Include any of the following fields): Type, Location, Investment Style, Manager Style, Turnover",
                    "QAgent must provide the Contact Details (Include any of the following fields for two individuals): Email, Phone, Role / Title, Bio / Biography"
                ]
            ),
        ],
        max_turns=2,
    )

    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"


