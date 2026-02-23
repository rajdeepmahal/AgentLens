# Claude Code Instructions

## Testing Requirements

Before committing any changes, ALWAYS run the full test suite and ensure all tests pass:

```bash
python3 -m pytest webapp/backend/tests/test_grounded_evaluator.py webapp/backend/tests/test_grounded_evaluator_integration.py -v
```

Do NOT commit if any tests fail. Fix the failures first, re-run, and only commit once all tests pass.

## Code Quality

- Keep the framework domain-agnostic. Do not hardcode column names, metric names, or dataset-specific logic.
- Verify mock ordering in integration tests matches the actual LLM call sequence in production code.
- Use `python3` (not `python`) for all commands on this machine.
