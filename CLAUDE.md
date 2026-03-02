# Claude Code Instructions

## Testing Requirements

Before committing any changes, ALWAYS run the full test suite and ensure all tests pass:

```bash
python3 -m pytest webapp/backend/tests/ -v
```

Do NOT commit if any tests fail. Fix the failures first, re-run, and only commit once all tests pass.

### New Feature Test Coverage

When implementing a new feature, ALWAYS create tests for it before considering the work complete:

- **Backend state/models**: Test CRUD operations, edge cases (missing IDs, duplicates, empty inputs).
- **API routes**: Test success responses, validation errors (400), not-found (404), and size/permission limits using `FastAPI TestClient`.
- **Service logic**: Test the core logic paths — happy path, error path, and no-op/skip conditions.
- **Integration points**: If the feature modifies how existing code behaves (e.g., path resolution bypass), test both the new behavior AND that the original behavior still works for unaffected cases.

Place test files in `webapp/backend/tests/` following the naming convention `test_<feature>.py`. Use BDD-style docstrings (Given/When/Then) on test methods.

## Documentation Sync

When adding or changing user-facing capabilities (new features, new config options, new export formats, UI changes, etc.), update the corresponding documentation before committing:

- **README.md** — Features list, Usage section, configuration tables, LLM provider table
- **ARCHITECTURE.md** — Directory structure, module tables, data flow diagrams, design decisions

Do NOT let documentation drift from the actual codebase.

## Code Quality

- Keep the framework domain-agnostic. Do not hardcode column names, metric names, or dataset-specific logic.
- Verify mock ordering in integration tests matches the actual LLM call sequence in production code.
- Use `python3` (not `python`) for all commands on this machine.
