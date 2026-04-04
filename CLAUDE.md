# Claude Code Instructions

## Pre-Commit Checklist

Before committing ANY changes, complete ALL applicable steps in order:

1. **Backend tests pass**: `python3 -m pytest webapp/backend/tests/ -v`
2. **Frontend compiles**: `cd webapp/frontend && npx tsc --noEmit`
3. **New feature has tests**: Backend tests for every new endpoint/service (see Testing Requirements)
4. **Regression impact assessed**: Before modifying or removing any code, search for all references (imports, aria-labels, test selectors, CSS classes, prop usage, API consumers) and update or remove them. Check: frontend components, backend endpoints, test files, type definitions, and context providers. Never assume a change is isolated — trace the data flow end-to-end.
5. **Visual verification done**: For UI changes, verify light mode, dark mode, empty state, populated state, disabled state, and overflow (see Visual Verification)
6. **Documentation updated**: README.md and ARCHITECTURE.md reflect the change (see Documentation Sync)

Do NOT commit if any step fails. Fix first, re-verify, then commit.

---

## Feature Flags

Major new features MUST be built behind a feature flag in `webapp/frontend/src/featureFlags.ts`. This applies to **big, multi-session features** (new evaluation modes, authentication, database-backed pages) — NOT bug fixes, styling tweaks, or small enhancements.

### Rules

- **Add a flag** for significant new features (e.g., `GROUND_TRUTH_ENABLED`, `SECURITY_TEST_PLANS_ENABLED`, `GOOGLE_AUTH_ENABLED`)
- **Default to `false`** during development — features ship hidden
- **Gate all user-visible UI** (buttons, sections, pages, toggle controls) behind the flag
- **Non-UI code** (types, API clients, state management, backend endpoints) does NOT need gating
- **"Coming Soon" pattern**: When a flag is off, render a muted placeholder with a "Coming Soon" badge instead of hiding the section entirely — this lets users know the feature exists without being able to use it
- **Flip to `true`** only when the feature is complete and tested

### Example

```tsx
import { FEATURE_FLAGS } from '../featureFlags';

// In component render:
{FEATURE_FLAGS.MY_FEATURE_ENABLED ? (
  <FullFeatureUI />
) : (
  <ComingSoonPlaceholder label="My Feature" />
)}
```

---

## Testing Requirements

### Backend Tests

Run the full suite before every commit:

```bash
python3 -m pytest webapp/backend/tests/ -v
```

### New Feature Test Coverage

When implementing a new feature, ALWAYS create tests before considering the work complete:

- **API routes**: Test success responses, validation errors (400/422), not-found (404), and size/permission limits using `FastAPI TestClient`.
- **Backend state/models**: Test CRUD operations, edge cases (missing IDs, duplicates, empty inputs).
- **Service logic**: Test the core logic paths — happy path, error path, and no-op/skip conditions.
- **Integration points**: If the feature modifies how existing code behaves, test both the new behavior AND that the original behavior still works for unaffected cases.
- **LLM-dependent features**: Mock external LLM API calls (OpenAI, Anthropic) using `unittest.mock.patch`. Test valid responses, malformed responses, API errors (429, 500), and timeout scenarios.

Place test files in `webapp/backend/tests/` following the naming convention `test_<feature>.py`. Use BDD-style docstrings (Given/When/Then) on test methods.

### Frontend Type Safety

Run the TypeScript compiler check before every commit involving frontend changes:

```bash
cd webapp/frontend && npx tsc --noEmit
```

This catches type errors, missing imports, and interface mismatches that don't surface at runtime.

---

## Design System

The frontend uses Tailwind CSS with a custom design system. Every UI element MUST follow these conventions to maintain visual consistency.

### Dark Mode (Mandatory)

Dark mode uses the `class` strategy (`darkMode: 'class'` in tailwind.config.js). Every new UI element MUST include `dark:` variants. There are no exceptions.

**Color mapping — always pair light and dark:**

| Element | Light | Dark |
|---|---|---|
| Page/panel background | `bg-white` or `bg-white/85` | `dark:bg-surface-900` or `dark:bg-surface-800/85` |
| Card background | `bg-white/85` | `dark:bg-surface-800/85` |
| Subtle background | `bg-surface-50` or `bg-surface-100/60` | `dark:bg-surface-800` or `dark:bg-surface-800/60` |
| Input background | `bg-surface-50/50` | `dark:bg-surface-900/50` |
| Primary text | `text-surface-900` | `dark:text-surface-100` |
| Secondary text | `text-surface-600` | `dark:text-surface-400` |
| Muted text | `text-surface-400` or `text-surface-500` | `dark:text-surface-500` or `dark:text-surface-400` |
| Borders | `border-surface-200` | `dark:border-surface-600` or `dark:border-surface-700` |
| Primary action text | `text-primary-600` | `dark:text-primary-400` |
| Primary hover | `hover:bg-primary-50` | `dark:hover:bg-primary-950` |
| Danger action | `hover:text-danger-500 hover:bg-danger-50` | `dark:hover:bg-danger-950` |
| Placeholder text | `placeholder:text-surface-400` | `dark:placeholder:text-surface-500` |

### Component Patterns

**Cards/Panels:**
```
bg-white/85 dark:bg-surface-800/85 backdrop-blur-sm rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft p-4
```

**Section labels:**
```
text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400
```

**Text inputs:**
```
px-2.5 py-1.5 text-sm rounded-lg border border-surface-200 dark:border-surface-600
bg-surface-50/50 dark:bg-surface-900/50 text-surface-900 dark:text-surface-100
placeholder:text-surface-400 dark:placeholder:text-surface-500
focus:ring-2 focus:ring-primary-500/30 focus:border-primary-400
transition-colors disabled:opacity-50 disabled:cursor-not-allowed
```

**Action buttons (text style):**
```
text-xs font-medium text-primary-600 dark:text-primary-400
hover:text-primary-700 dark:hover:text-primary-300
hover:bg-primary-50 dark:hover:bg-primary-950
transition-colors disabled:opacity-50 disabled:cursor-not-allowed
```

**Primary buttons:** Use the `.btn-primary` class from `index.css`. Disabled state renders as a gray gradient (not just opacity).

**Sticky toolbars:** Use opaque backgrounds (`bg-white dark:bg-surface-900`) — never semi-transparent — to prevent content bleed-through when scrolling beneath.

### Button Classes

Defined in `webapp/frontend/src/index.css`:
- `.btn-primary` — Purple gradient, white text, gray gradient when disabled
- `.btn-secondary` — Light gray background, dark text
- `.btn-ghost` — Transparent background, subtle hover
- `.btn-danger` — Red background, dark red text (dark: dark red bg, light red text)
- `.btn-success` — Green background, dark green text (dark: dark green bg, light green text)

### Icons

Use `lucide-react` for all icons. Standard sizes:
- Inline/small: `w-3 h-3` or `w-3.5 h-3.5`
- Button icon: `w-4 h-4`

### Color Palette Reference

Defined in `tailwind.config.js`:
- **primary**: Indigo-violet (50–950) — brand color for actions, links, active states
- **surface**: Neutral gray (50–950) — backgrounds, borders, text
- **success**: Green (50–950) — pass states, positive feedback
- **warning**: Amber (50–950) — caution states, hints
- **danger**: Red (50–950) — errors, destructive actions, fail states

---

## Visual Verification

For ANY UI change, verify ALL of the following before considering the work complete. Use Playwright MCP tools (browser_snapshot, browser_take_screenshot) when available.

### Required Checks

1. **Light mode** — Component renders correctly with proper colors, spacing, and contrast
2. **Dark mode** — Toggle dark mode and verify every text, background, border, icon, and interactive element
3. **Empty state** — What does it look like with no data? (e.g., no prompts added, no file uploaded)
4. **Populated state** — What does it look like with realistic data? (e.g., 3 prompts with criteria filled)
5. **Disabled state** — Verify during active runs or when prerequisites are missing (grayed out, not clickable)
6. **Overflow/scroll** — Test with many items (e.g., 10+ prompts, long text content) to ensure scroll and layout integrity
7. **Mode transitions** — If feature has modes (e.g., Add Prompt vs Bulk Add), verify switching between them cleans up stale state (empty cards, orphaned data)
8. **Conditional UI** — Elements that appear/disappear based on state (e.g., Suggest button requiring API key + prompt) must be tested with all prerequisite combinations

### Common Pitfalls to Check

- Semi-transparent backgrounds on sticky elements causing content bleed-through
- Missing `dark:` variants on any new Tailwind class
- `overflow-y-auto` on nested containers breaking `sticky` positioning
- Empty prompt cards persisting after Bulk Add
- Buttons remaining enabled/disabled after state changes
- Session-restored state not triggering derived UI (e.g., Suggest button visibility)

---

## State Management Conventions

### Session Persistence

- Prompt data persists in `sessionStorage` with debounced saves (500ms)
- Input mode (`upload` | `inline`) persists in `sessionStorage`
- Config profiles persist in `localStorage`
- When restoring state from storage, validate before using (check for empty arrays, missing fields)
- Skip restoring empty/blank data — do not restore an array of empty prompts from a previous session

### Props Flow

- LLM config (`llm_model`, `llm_api_key`) flows from ConfigForm/ChatContext → page → InlinePromptComposer → InlinePromptEditor
- Prompt data flows from InlinePromptComposer (owns state) → InlinePromptEditor (receives via props)
- Parent pages receive prompt changes via `onPromptsChange` callback

### Cleanup Rules

- When Bulk Add runs, remove any completely empty prompt cards before appending new ones
- When all suggestions are consumed, reset the suggestion state so the Suggest button can be clicked again
- When prompt text changes, reset suggestion-related state (suggestions list, request flag)

---

## Backend Conventions

### API Endpoint Structure

- All API routes live in `webapp/backend/app/api/` as separate router modules
- Register routers in `webapp/backend/app/main.py` with appropriate prefix and tags
- Use Pydantic models for request/response schemas with explicit `Field` validation
- Return proper HTTP status codes: 200 (success), 400 (bad request), 404 (not found), 422 (validation), 502 (upstream error)

### LLM Integration Pattern

When calling external LLM APIs:
- Use `httpx.AsyncClient` with explicit timeout (30s for lightweight calls, 120s for evaluation)
- Support both OpenAI and Anthropic providers via the `LLM_MODELS` config in `app/core/config.py`
- For Anthropic: append `"\n\nYou MUST respond with valid JSON only."` to system prompts and strip markdown code fences from responses
- For OpenAI: use `"response_format": {"type": "json_object"}` for structured output
- Handle `httpx.HTTPStatusError` → 502, `json.JSONDecodeError` → 502, generic exceptions → 500
- Never expose API keys or internal error details in responses

### Judge Criteria Format

All LLM-generated judge criteria MUST use the format: **"Q must ..."** (not "QAgent must", not "Response must").

---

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

---

## Code Quality

- Keep the framework domain-agnostic. Do not hardcode column names, metric names, or dataset-specific logic.
- Verify mock ordering in integration tests matches the actual LLM call sequence in production code.
- Use `python3` (not `python`) for all commands on this machine.
- Prefer editing existing files over creating new ones. Only create new files when the feature is clearly a separate concern (new API router, new component).
- When adding new Tailwind classes, always check `tailwind.config.js` for available custom values before using arbitrary values.

---

## Automation Rules

### After Every Implementation Task

When you finish writing or modifying code (before the user asks to commit), **proactively run `/post-change`** to catch issues early. This is a lightweight check that only runs what's relevant to the files you changed.

### Before Every Commit

Never commit without quality checks. The workflow is:

1. Run `/post-change` (if not already done)
2. If `/post-change` reports failures, fix them first
3. Stage and commit

The git pre-commit hook (`.githooks/pre-commit`) enforces TypeScript compilation and Python syntax as a safety net. To activate it:
```bash
git config core.hooksPath .githooks
```

### After UI Changes

When frontend component or page files are modified, Claude should proactively:
1. Run `/post-change` (catches TypeScript errors and dark mode gaps)
2. Suggest running `/verify-ui` if the changes are visual (layout, colors, states)

Do NOT automatically run `/verify-ui` or `/audit-ui` — these are heavier and should be explicitly requested or suggested.

### Before Pushing

Always use `git push` only after `/post-change` passes. For major features, suggest `/preflight` for a comprehensive check.

The git pre-push hook (`.githooks/pre-push`) runs **E2E tests** automatically before every push. If E2E tests fail, the push is blocked. This prevents broken tests from reaching the remote. To run E2E tests manually:
```bash
cd webapp/frontend && npx playwright test --config=e2e/playwright.config.ts
```

### Skill Quick Reference

| Skill | When to Use | Weight |
|-------|-------------|--------|
| `/post-change` | After every code change (auto-triggered) | Light — seconds |
| `/preflight` | Before major commits, before pushing | Medium — ~30s |
| `/verify-ui` | After visual/layout changes (suggest to user) | Heavy — minutes |
| `/audit-ui` | Periodic health checks, onboarding | Heavy — minutes |
| `/scaffold` | Creating new components, pages, routes, services | Light — seconds |
| `/debug-ui` | When CSS/layout issues arise | Medium — interactive |
| `/doc-sync` | Before releases, after major refactors | Medium — ~30s |
| `/sync-skills` | After repo refactors that rename files/paths | Light — seconds |

### Agent Quick Reference

| Agent | When to Use |
|-------|-------------|
| `exploratory-tester` | QA sweeps, pre-release, bug hunting, verifying a feature end-to-end |
| `code-quality-checker` | After making code changes, before committing |

# currentDate
Today's date is 2026-03-13.
