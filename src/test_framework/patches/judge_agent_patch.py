"""
Monkey-patch for LangWatch Scenario JudgeAgent

Workaround for: https://github.com/langwatch/scenario/pull/196 (PR to fix this bug)
Bug: JudgeAgent fails when LLM returns criteria as JSON string instead of dict
"""
import logging
import json

logger = logging.getLogger(__name__)


def apply_judge_agent_patch():
    """
    Apply monkey-patch to JudgeAgent to fix criteria parsing bug.
    
    The bug: When LLM returns criteria as a JSON string instead of a dict,
    the code calls criteria.values() which fails with AttributeError.
    
    This patch wraps json.loads to fix criteria in tool call arguments.
    """
    try:
        import scenario.judge_agent
        
        # Store original json.loads
        original_json_loads = json.loads
        
        def patched_json_loads(s, **kwargs):
            """Patched json.loads that fixes criteria if it's a string"""
            result = original_json_loads(s, **kwargs)

            # Only intercept finish_test tool call arguments.
            # finish_test has exactly three top-level fields: criteria, reasoning, verdict.
            # Requiring both "criteria" AND "verdict" uniquely identifies this call site
            # and avoids corrupting unrelated JSON (e.g. tool responses, conversation
            # messages) that happen to contain a "criteria" key.
            if isinstance(result, dict) and "criteria" in result and "verdict" in result:
                criteria = result.get("criteria")
                
                # Fix criteria if it's a string
                if isinstance(criteria, str):
                    try:
                        criteria = original_json_loads(criteria)
                        result["criteria"] = criteria
                        logger.debug("JudgeAgent patch: Fixed criteria from string to dict")
                    except json.JSONDecodeError:
                        logger.warning(
                            "JudgeAgent patch: criteria is a string but not valid JSON. "
                            "Using empty dict as fallback."
                        )
                        result["criteria"] = {}
                elif not isinstance(criteria, dict) and criteria is not None:
                    logger.warning(
                        f"JudgeAgent patch: criteria is {type(criteria)}, expected dict. "
                        "Using empty dict as fallback."
                    )
                    result["criteria"] = {}
            
            return result
        
        # Monkey-patch json.loads in the judge_agent module
        scenario.judge_agent.json.loads = patched_json_loads
        
        logger.info("Applied monkey-patch to JudgeAgent to fix string criteria bug")
        
    except Exception as e:
        logger.warning(f"Failed to apply JudgeAgent monkey-patch: {e}")
        import traceback
        logger.debug(traceback.format_exc())

