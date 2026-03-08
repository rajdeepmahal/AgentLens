---
name: preflight
description: Run all pre-commit quality checks for AgentLens (tests, types, dark mode, design system, regression)
depends_on:
  - CLAUDE.md#Pre-Commit Checklist
  - CLAUDE.md#Design System
  - CLAUDE.md#Dark Mode (Mandatory)
  - webapp/backend/tests/
  - webapp/frontend/tsconfig.json
  - webapp/frontend/tailwind.config.js
---

# /preflight - Pre-Commit Quality Gate

Run every check from the AgentLens Pre-Commit Checklist in one command. Reports pass/fail for each gate and blocks if any fail.

## When to Use

- Before every commit
- After finishing a feature or bug fix
- Before running `/push`

## Workflow

### Step 1: Detect Change Scope

Determine what changed to know which checks to run:

```bash
git diff --name-only HEAD
git diff --name-only --cached
git status --porcelain
```

Categorize changes:
- **backend**: any file under `webapp/backend/`
- **frontend**: any file under `webapp/frontend/`
- **docs**: `README.md`, `ARCHITECTURE.md`
- **both**: files in both backend and frontend

### Step 2: Run Checks in Parallel

Launch all applicable checks simultaneously. Use the Agent tool with `run_in_background: true` for parallel execution.

**IMPORTANT**: Send ALL check agents in a SINGLE message for true parallelism.

#### Check 1: Backend Tests (if backend changes)

```bash
cd <project-root>/webapp/backend && python3 -m pytest tests/ -v --tb=short 2>&1
```

Report: number of tests passed/failed/skipped, any failures with file:line references.

#### Check 2: Frontend TypeScript (if frontend changes)

```bash
cd <project-root>/webapp/frontend && npx tsc --noEmit 2>&1
```

Report: number of type errors, each error with file:line and message.

#### Check 3: Dark Mode Audit (if frontend changes)

Scan all **changed** `.tsx` files for Tailwind classes missing `dark:` variants.

**Rules to check:**
- Every `bg-white` must have a `dark:bg-surface-*` pair
- Every `bg-surface-50` or `bg-surface-100` must have a `dark:bg-surface-800` pair
- Every `text-surface-900` must have a `dark:text-surface-100` pair
- Every `text-surface-600` must have a `dark:text-surface-400` pair
- Every `text-surface-500` must have a `dark:text-surface-400` or `dark:text-surface-500` pair
- Every `border-surface-200` must have a `dark:border-surface-600` or `dark:border-surface-700` pair
- Every `hover:bg-*-50` must have a `dark:hover:bg-*-950` pair
- Every `placeholder:text-surface-400` must have a `dark:placeholder:text-surface-500` pair
- Sticky/fixed elements must use opaque backgrounds (no `/95`, no `backdrop-blur-sm` without opaque fallback)

Report each violation with file:line and the unpaired class.

#### Check 4: Design System Compliance (if frontend changes)

Scan changed `.tsx` files for violations:

- **Arbitrary Tailwind values**: Flag `bg-[#...]`, `text-[#...]`, `border-[#...]` — should use design system tokens
- **Raw color usage**: Flag `text-gray-*`, `bg-blue-*`, `border-red-*` — should use `primary-*`, `surface-*`, `danger-*`, `success-*`, `warning-*`
- **Missing disabled states**: Buttons without `disabled:opacity-*` or `disabled:cursor-not-allowed`
- **Non-lucide icons**: Flag imports from icon libraries other than `lucide-react`
- **Hardcoded z-index**: Flag `z-[999]` or similar — should use Tailwind's z-scale (z-10, z-20, z-30, z-40, z-50)

#### Check 5: Regression Impact Scan (if any code changes)

For every file that was **modified** (not just added):
1. Identify exported functions, components, types, and constants that were **renamed or removed**
2. Search the entire codebase for imports/usage of those symbols
3. Flag any broken references

```bash
# For each removed/renamed export, search for imports
grep -r "import.*<symbol>" webapp/frontend/src/ webapp/backend/
```

#### Check 6: Test Coverage Check (if backend changes)

For new files in `webapp/backend/app/`:
- Check if a corresponding `test_*.py` exists in `webapp/backend/tests/`
- For new API routes: check tests cover success, 400, 404 responses
- For new services: check tests cover happy path + error path

#### Check 7: Judge Criteria Format (if backend changes)

Scan changed backend files for LLM judge criteria strings. All criteria MUST use the format **"Q must ..."** (not "QAgent must", not "Response must", not "The agent must").

```bash
# Search changed backend files for criteria patterns
grep -n -E "(QAgent must|Response must|The agent must|The response must)" <changed-backend-files>
```

Also check prompt templates and system prompts in:
- `webapp/backend/app/services/` — evaluator and criteria generation logic
- `webapp/backend/app/api/suggest_criteria.py` — criteria suggestion endpoint

Flag any criteria string that doesn't start with "Q must" as a **FAIL**.

### Step 3: Aggregate Results

Present a single summary table:

```
## Preflight Results

| Check                    | Status | Details                        |
|--------------------------|--------|--------------------------------|
| Backend Tests            | PASS   | 42 passed, 0 failed            |
| Frontend TypeScript      | PASS   | No type errors                 |
| Dark Mode Coverage       | WARN   | 2 unpaired classes (see below) |
| Design System Compliance | PASS   | No violations                  |
| Regression Impact        | PASS   | No broken references           |
| Test Coverage            | FAIL   | Missing tests for new_route.py |
| Judge Criteria Format    | PASS   | All criteria use "Q must ..."  |

### Overall: FAIL - 1 blocking issue

[Details for each non-PASS check...]
```

**Status levels:**
- **PASS**: No issues
- **WARN**: Non-blocking suggestions (dark mode, design system)
- **FAIL**: Blocking issues (tests fail, types error, broken references, missing test coverage)

### Step 4: Recommendation

- If all PASS: "Ready to commit. Run `/push` when ready."
- If WARN only: "Minor issues found. Consider fixing before commit, but not blocking."
- If any FAIL: "Blocking issues found. Fix these before committing." List specific fixes needed.

## Important Notes

- **Always run from the project root** (`/Users/rajdeepmahal/Desktop/AgentLens` or subdirectory)
- **Parallel execution is critical** — run all checks simultaneously
- **Only scan changed files** for dark mode / design system (not entire codebase)
- **Do NOT auto-fix** — report only, let the user decide
- If no changes are detected, report: "No changes to check. Working tree is clean."

## Example Usage

```bash
# After making changes
/preflight

# Output:
## Preflight Results
| Check               | Status | Details             |
|---------------------|--------|---------------------|
| Backend Tests       | PASS   | 38 passed, 0 failed |
| Frontend TypeScript | PASS   | No type errors      |
| Dark Mode Coverage  | PASS   | All classes paired  |
| Design System       | PASS   | No violations       |
| Regression Impact   | PASS   | No broken refs      |
| Test Coverage       | PASS   | All new code tested |
| Judge Criteria      | PASS   | All use "Q must ..." |

### Overall: PASS
Ready to commit. Run `/push` when ready.
```
