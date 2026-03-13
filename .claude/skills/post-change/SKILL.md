---
name: post-change
description: Smart quality gate — analyzes what files changed and runs only the relevant checks (type safety, tests, dark mode, design system). Lighter than /preflight, designed to run after every implementation task.
user_invocable: true
---

# /post-change — Smart Post-Change Quality Gate

Run targeted quality checks based on which files were actually modified. This is lighter and faster than `/preflight` — it only runs checks relevant to the changes.

## When to Use

- After completing any implementation task (before the user asks to commit)
- After fixing a bug
- After refactoring code
- Can be triggered automatically by Claude after code changes (see CLAUDE.md automation rules)

## Step 1: Detect What Changed

Run `git diff --name-only` (include staged and unstaged) to categorize changes:

```
FRONTEND_CHANGED = any file in webapp/frontend/src/**
BACKEND_CHANGED  = any file in webapp/backend/**
UI_COMPONENT     = any .tsx file in webapp/frontend/src/components/ or pages/
STYLE_CHANGED    = any file touching Tailwind classes (.tsx files with className)
BACKEND_SERVICE  = any file in webapp/backend/app/services/ or app/api/
HTML_VIEWER      = any file in src/test_helpers/html_viewer.py
PYTHON_CHANGED   = any .py file
```

## Step 2: Run Relevant Checks (parallel where possible)

### Always run (if any code changed):
- **Git status**: Show what's modified so the user has context

### If FRONTEND_CHANGED:
- **TypeScript compilation**: `cd webapp/frontend && npx tsc --noEmit`
- Report: "TypeScript: PASS" or list errors

### If PYTHON_CHANGED:
- **Python syntax check**: `python3 -m py_compile <changed_file>` for each changed .py file
- Report: "Python syntax: PASS" or list errors

### If BACKEND_SERVICE or BACKEND_CHANGED:
- **Backend tests**: `python3 -m pytest webapp/backend/tests/ -q` (quiet mode for speed)
- Report: "Backend tests: X passed" or list failures

### If UI_COMPONENT and STYLE_CHANGED:
- **Dark mode spot-check**: For each changed .tsx file, scan for Tailwind classes missing `dark:` pairs. Check:
  - `bg-white` without `dark:bg-surface-*`
  - `text-surface-900` without `dark:text-surface-*`
  - `border-surface-200` without `dark:border-surface-*`
  - `bg-surface-50` without `dark:bg-surface-*`
- Report: "Dark mode: PASS" or list files with missing pairs

### If HTML_VIEWER:
- **Python compile check**: `python3 -c "import py_compile; py_compile.compile('src/test_helpers/html_viewer.py', doraise=True)"`
- Report: "HTML viewer: PASS" or list errors

## Step 3: Report Summary

Output a compact summary:

```
## Post-Change Check Results

| Check | Status | Details |
|-------|--------|---------|
| TypeScript | PASS | No errors |
| Backend tests | PASS | 42 passed |
| Dark mode | WARN | 1 file missing dark: pairs |

Ready to commit: YES / NO (fix issues first)
```

## Rules

- **Be fast**: Only run checks relevant to what changed. Don't scan the entire codebase.
- **Be quiet on success**: If everything passes, keep the summary brief.
- **Be loud on failure**: If something fails, show exactly what and where.
- **Don't auto-fix**: Report issues, let the user decide.
- **Run from project root**: All paths are relative to /Users/rajdeepmahal/Desktop/AgentLens
