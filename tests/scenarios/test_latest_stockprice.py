import pytest
import scenario
import logging
from config.settings import settings
from src.adapters.q_chatbot_adapter import QAgent
from conftest import check_search_securities_tool, check_get_stock_quote_tool

logger = logging.getLogger(__name__)

# Configure Scenario
scenario.configure(
    default_model=settings.SCENARIO_MODEL,
    cache_key=settings.SCENARIO_CACHE_KEY,
    debug=settings.SCENARIO_DEBUG,
    verbose=True
)


@pytest.mark.asyncio
async def test_latest_stock_price_check():
    """
    Test that Q-Agent correctly calls the get_stock_quote tool when checking the latest closed stock price of NVIDIA.
    """
    result = await scenario.run(
        name="Latest Closed NVIDIA Stock Price Check",
        description=(
            "The user asks about the latest closed stock price of NVIDIA."
        ),
        set_id="q-chatbot-latest-closed-stock-price-check",
        cache_key=settings.SCENARIO_CACHE_KEY,
        script=[
            scenario.user("What is the latest closed stock price of NVIDIA?"),
            scenario.agent(),
            check_search_securities_tool,
            check_get_stock_quote_tool,
            scenario.succeed(),
        ],
        agents=[
            QAgent(),
            scenario.UserSimulatorAgent(),
            scenario.JudgeAgent(
                criteria=[
                    "QAgent must provide the latest closed stock price of NVIDIA.",
                ]
            ),
        ],
        max_turns=2,
    )

    # Assert the scenario passed
    assert result.success, f"Scenario failed. Reasoning: {result.reasoning or 'Unknown error'}"


