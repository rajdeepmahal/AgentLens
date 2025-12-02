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


@pytest.mark.scenario_test
@pytest.mark.integration
@pytest.mark.financial
@pytest.mark.tool_check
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
            # User asks a question that requires searching for a security
            scenario.user("What is the latest closed stock price of NVIDIA?"),
            # Agent should respond (and call search_securities tool internally)
            scenario.agent(),
            # Custom assertion: verify search_securities was called
            check_search_securities_tool,
            # Custom assertion: verify get_stock_quote was also called (chained tool calls)
            check_get_stock_quote_tool,
            # Mark test as successful if we reach here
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


