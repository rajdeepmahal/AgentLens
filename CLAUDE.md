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

### ARCHITECTURE.md — Diagram Sync Rules

ARCHITECTURE.md contains Mermaid diagrams that mirror the actual codebase. When making changes that affect architecture, update the relevant diagrams:

- **Adding/removing/renaming an API route** → Update the "System Architecture" diagram (API subgraph) and "Backend Service Architecture" table
- **Adding/removing a service or module** → Update the "System Architecture" diagram (Services/Core subgraphs) and the "Directory Structure" tree
- **Changing the test execution flow** (new steps, reordering, removing steps) → Update the "Test Run Lifecycle" sequence diagram
- **Adding/removing an LLM provider or model** → Update the "LLM Judge Evaluation Pipeline" diagram and "Technology Stack" diagram
- **Changing file upload or EDS flow** → Update the "File Attachment & EDS Upload Flow" sequence diagram
- **Changing QAgent adapter behavior** (new versions, retry logic, response parsing) → Update the "QAgent Interaction Flow" diagram
- **Adding/removing a frontend component or page** → Update the "Directory Structure" tree and frontend component table
- **Adding/removing a dependency** → Update the "Technology Stack" diagram

When in doubt, read the current ARCHITECTURE.md diagrams and check if your change invalidates any node, edge, or label.

## Code Quality

- Keep the framework domain-agnostic. Do not hardcode column names, metric names, or dataset-specific logic.
- Verify mock ordering in integration tests matches the actual LLM call sequence in production code.
- Use `python3` (not `python`) for all commands on this machine.
