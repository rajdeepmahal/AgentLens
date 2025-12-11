import pytest
import scenario
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from src.utils.tool_checker import check_search_contacts_tool

scenario.configure(
    default_model=settings.SCENARIO_MODEL,
    cache_key=settings.SCENARIO_CACHE_KEY,
    debug=settings.SCENARIO_DEBUG,
    verbose=True
)

@pytest.mark.asyncio
@pytest.mark.critical
@pytest.mark.full
async def test_employee_info_abhishek_bhalla_vanguard():
    result = await scenario.run(
        name="Contact Information - Abhishek Bhalla at Vanguard",
        description=
        """
        User is an institutional investor relations analyst at a large asset management firm, performing due diligence on executive and employee rosters
        at The Vanguard Group, Inc. They are preparing internal records and need to verify employment information for Abhishek Bhalla.
        """,
        cache_key=settings.SCENARIO_CACHE_KEY,
        set_id="q-chatbot-e2e-scenarios",
        script=[
            scenario.user("Does Abhishek Bhalla work at The Vanguard Group, Inc., and if so, what is his position or title?"),
            scenario.agent(),
            check_search_contacts_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "Q-Agent must provide Abhishek Bhalla's position at The Vanguard Group, Inc",
                ]
            ),
        ],
        max_turns=2,
    )

    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"

