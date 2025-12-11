import pytest
import scenario
import logging
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from src.utils.tool_checker import check_search_securities_tool, check_get_stock_quote_tool

logger = logging.getLogger(__name__)

scenario.configure(
    default_model=settings.SCENARIO_MODEL,
    cache_key=settings.SCENARIO_CACHE_KEY,
    debug=settings.SCENARIO_DEBUG,
    verbose=True
)


@pytest.mark.asyncio
@pytest.mark.full
async def test_latest_closed_stock_price_check():
    result = await scenario.run(
        name="Latest Closed NVIDIA Stock Price Check",
        description=(
            "The user asks about the latest closed stock price of NVIDIA."
        ),
        set_id="q-chatbot-e2e-scenarios",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            scenario.user("What is the latest closed stock price of NVIDIA?"),
            scenario.agent(),
            check_search_securities_tool,
            check_get_stock_quote_tool,
            scenario.judge(),
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide the latest closed stock price of NVIDIA",
                    "QAgent must not say that the stock price is not available"
                ]
            ),
        ],
        max_turns=2,
    )

    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"


