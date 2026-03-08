"""
Tests for src/test_helpers/tool_checker.py

Covers:
  1. ToolCheckError — inherits from AssertionError
  2. make_tool_checker — returns callable with correct __name__
  3. Checker passes when expected tool is present in state messages
  4. Checker raises ToolCheckError when tool is not found
  5. Error message includes expected tool name and actual tools called
  6. Error message handles case where no tools were called
"""
import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from src.test_helpers.tool_checker import ToolCheckError, make_tool_checker


def _make_tool_call(name: str) -> SimpleNamespace:
    """Build a fake tool call with tc.function.name structure."""
    return SimpleNamespace(function=SimpleNamespace(name=name))


def _make_state(tool_names: list[str], has_tool: bool) -> MagicMock:
    """
    Build a mock ScenarioState.

    Args:
        tool_names: Tool names to embed in messages as tool_calls.
        has_tool: What state.has_tool_call() should return.
    """
    state = MagicMock()
    state.has_tool_call.return_value = has_tool

    if tool_names:
        msg = SimpleNamespace(tool_calls=[_make_tool_call(n) for n in tool_names])
        state.messages = [msg]
    else:
        state.messages = []

    return state


# ═══════════════════════════════════════════════════════════════
# 1. ToolCheckError
# ═══════════════════════════════════════════════════════════════


class TestToolCheckError:
    """Given the ToolCheckError class."""

    def test_inherits_from_assertion_error(self):
        """When ToolCheckError is defined, then it is a subclass of AssertionError."""
        assert issubclass(ToolCheckError, AssertionError)

    def test_instance_is_assertion_error(self):
        """When a ToolCheckError is raised, then it can be caught as AssertionError."""
        with pytest.raises(AssertionError):
            raise ToolCheckError("test message")


# ═══════════════════════════════════════════════════════════════
# 2. make_tool_checker factory
# ═══════════════════════════════════════════════════════════════


class TestMakeToolChecker:
    """Given the make_tool_checker factory function."""

    def test_returns_callable(self):
        """When make_tool_checker is called, then it returns a callable."""
        checker = make_tool_checker("search_securities")
        assert callable(checker)

    def test_callable_has_correct_name(self):
        """When make_tool_checker is called with 'search_securities',
        then the returned function's __name__ is 'check_search_securities_tool'."""
        checker = make_tool_checker("search_securities")
        assert checker.__name__ == "check_search_securities_tool"

    def test_callable_name_varies_with_tool(self):
        """When make_tool_checker is called with different tool names,
        then each returned function has a unique __name__."""
        checker_a = make_tool_checker("get_stock_quote")
        checker_b = make_tool_checker("calculator")
        assert checker_a.__name__ == "check_get_stock_quote_tool"
        assert checker_b.__name__ == "check_calculator_tool"


# ═══════════════════════════════════════════════════════════════
# 3. Checker passes when tool is present
# ═══════════════════════════════════════════════════════════════


class TestCheckerPasses:
    """Given a checker for a specific tool and a state where that tool was called."""

    def test_no_error_when_tool_present(self):
        """When the expected tool is in state messages,
        then the checker completes without raising."""
        checker = make_tool_checker("search_securities")
        state = _make_state(["search_securities"], has_tool=True)

        # Should not raise
        checker(state)

        state.has_tool_call.assert_called_once_with("search_securities")


# ═══════════════════════════════════════════════════════════════
# 4. Checker raises ToolCheckError when tool is missing
# ═══════════════════════════════════════════════════════════════


class TestCheckerRaises:
    """Given a checker for a specific tool and a state where that tool was NOT called."""

    def test_raises_tool_check_error(self):
        """When the expected tool is not in state,
        then ToolCheckError is raised."""
        checker = make_tool_checker("search_securities")
        state = _make_state(["get_stock_quote"], has_tool=False)

        with pytest.raises(ToolCheckError):
            checker(state)


# ═══════════════════════════════════════════════════════════════
# 5. Error message includes expected and actual tools
# ═══════════════════════════════════════════════════════════════


class TestErrorMessageWithTools:
    """Given a checker that fails because the wrong tools were called."""

    def test_error_includes_expected_tool_name(self):
        """When checker raises, then error message contains the expected tool name."""
        checker = make_tool_checker("search_securities")
        state = _make_state(["get_stock_quote", "calculator"], has_tool=False)

        with pytest.raises(ToolCheckError, match=r"Expected 'search_securities'"):
            checker(state)

    def test_error_includes_actual_tools_called(self):
        """When checker raises and other tools were called,
        then error message lists the actual tools."""
        checker = make_tool_checker("search_securities")
        state = _make_state(["get_stock_quote", "calculator"], has_tool=False)

        with pytest.raises(ToolCheckError) as exc_info:
            checker(state)

        error_msg = str(exc_info.value)
        assert "'get_stock_quote'" in error_msg
        assert "'calculator'" in error_msg
        assert "Tools actually called:" in error_msg

    def test_error_deduplicates_tools(self):
        """When the same tool appears multiple times in messages,
        then error message lists it only once."""
        checker = make_tool_checker("search_securities")
        # Create state with duplicate tool calls across messages
        state = MagicMock()
        state.has_tool_call.return_value = False
        msg1 = SimpleNamespace(tool_calls=[_make_tool_call("get_stock_quote")])
        msg2 = SimpleNamespace(tool_calls=[_make_tool_call("get_stock_quote")])
        state.messages = [msg1, msg2]

        with pytest.raises(ToolCheckError) as exc_info:
            checker(state)

        error_msg = str(exc_info.value)
        # Should appear exactly once in the tools list
        assert error_msg.count("'get_stock_quote'") == 1


# ═══════════════════════════════════════════════════════════════
# 6. Error message when no tools were called
# ═══════════════════════════════════════════════════════════════


class TestErrorMessageNoTools:
    """Given a checker that fails because no tools were called at all."""

    def test_error_says_no_tools_called(self):
        """When checker raises and no tools exist in messages,
        then error message indicates no tools were called."""
        checker = make_tool_checker("search_securities")
        state = _make_state([], has_tool=False)

        with pytest.raises(ToolCheckError) as exc_info:
            checker(state)

        error_msg = str(exc_info.value)
        assert "Expected 'search_securities'" in error_msg
        assert "no tools were called" in error_msg

    def test_error_with_messages_but_no_tool_calls(self):
        """When messages exist but have no tool_calls attribute,
        then error message indicates no tools were called."""
        checker = make_tool_checker("get_stock_quote")
        state = MagicMock()
        state.has_tool_call.return_value = False
        # Messages without tool_calls attribute
        state.messages = [SimpleNamespace(role="user", content="hello")]

        with pytest.raises(ToolCheckError) as exc_info:
            checker(state)

        error_msg = str(exc_info.value)
        assert "no tools were called" in error_msg
