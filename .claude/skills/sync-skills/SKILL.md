---
name: sync-skills
description: Audit all AgentLens skills against the current codebase and flag stale references, missing coverage, and drift
---

# /sync-skills - Skill Health & Sync Checker

Audits every skill in `.claude/skills/` against the current state of the codebase. Detects stale references, missing coverage, and drift between what skills expect and what actually exists.

## When to Use

- After major refactors (renamed files, moved directories, changed conventions)
- After updating `CLAUDE.md` (design system, checklists, patterns)
- After adding new components, pages, routes, or services
- Periodically (monthly) as a health check
- When a skill produces wrong results or references non-existent files

## Workflow

### Step 1: Load All Skills

Read every `SKILL.md` in the project:

```bash
find .claude/skills -name "SKILL.md" -type f
```

For each skill, extract:
- **File path references** — any path like `webapp/frontend/src/...` or `webapp/backend/app/...`
- **CLI commands** — any `bash` commands (pytest paths, tsc commands, etc.)
- **Design system references** — Tailwind classes, color tokens, component patterns
- **Convention references** — patterns described as rules (e.g., "every button must have disabled state")
- **Architecture assumptions** — directory structure, file naming conventions

### Step 2: Validate File References

For every file path mentioned in any skill:

```bash
# Check if the file/directory still exists
test -e "<path>" && echo "EXISTS" || echo "MISSING"
```

Flag:
- **STALE**: File path referenced in skill no longer exists
- **MOVED**: File exists at a different location (search by filename)
- **RENAMED**: File was renamed (search for similar names)

### Step 3: Validate Design System References

Compare design system rules in skills against actual source of truth:

1. **Read `tailwind.config.js`** — extract current color palette (primary, surface, danger, success, warning)
2. **Read `webapp/frontend/src/index.css`** — extract custom classes (btn-primary, scrollbar-thin, etc.)
3. **Compare against skills** — check if color mappings in `/audit-ui` and `/scaffold` match

Flag:
- **DRIFT**: Skill references a color/class that no longer exists in tailwind config
- **MISSING**: New design tokens added to tailwind but not covered by any skill
- **OUTDATED**: Color mapping in skill doesn't match current CLAUDE.md

### Step 4: Validate Convention Coverage

Check if skills cover all conventions defined in `CLAUDE.md`:

1. **Read `CLAUDE.md`** — extract all checklists, rules, and patterns
2. **Cross-reference with skills** — ensure each convention is enforced by at least one skill

Flag:
- **UNCOVERED**: CLAUDE.md has a convention that no skill checks for
- **REDUNDANT**: Multiple skills check the same thing (not necessarily bad, but note it)
- **CONTRADICTS**: Skill rule contradicts what CLAUDE.md says

### Step 5: Validate Architecture Assumptions

Check if the codebase structure matches what skills assume:

```bash
# Frontend structure
ls webapp/frontend/src/components/
ls webapp/frontend/src/pages/
ls webapp/frontend/src/contexts/
ls webapp/frontend/src/types/

# Backend structure
ls webapp/backend/app/api/
ls webapp/backend/app/services/
ls webapp/backend/app/core/
ls webapp/backend/tests/
```

Flag:
- **NEW_COMPONENT**: Component exists but isn't mapped in `/verify-ui` step 1
- **NEW_ROUTE**: API route exists but `/scaffold` doesn't know about its patterns
- **NEW_CONTEXT**: Context provider exists but isn't referenced in skills
- **STRUCTURE_CHANGE**: Directory structure changed from what skills expect

### Step 6: Validate CLI Commands

Test that all CLI commands referenced in skills actually work:

```bash
# Don't run them — just check the executables and paths exist
which python3
which npx
test -d webapp/backend/tests/
test -f webapp/frontend/tsconfig.json
```

Flag:
- **BROKEN_CMD**: Command references a path or tool that doesn't exist

### Step 7: Generate Report

```
## Skill Sync Report

### Overall Health

| Skill        | Status    | Issues | Last Valid |
|--------------|-----------|--------|------------|
| preflight    | CURRENT   | 0      | -          |
| verify-ui    | STALE     | 2      | See below  |
| audit-ui     | CURRENT   | 0      | -          |
| debug-ui     | CURRENT   | 0      | -          |
| scaffold     | OUTDATED  | 1      | See below  |
| sync-skills  | CURRENT   | 0      | -          |

### Issues Found

#### /verify-ui — STALE (2 issues)

1. **[STALE]** References `ConfigSlideOver.tsx` → File renamed to `ConfigPanel.tsx`
   - **Fix**: Update Step 1 file mapping

2. **[NEW_COMPONENT]** `RunComparisonView.tsx` exists but isn't mapped in Step 1
   - **Fix**: Add mapping for comparison page verification

#### /scaffold — OUTDATED (1 issue)

1. **[DRIFT]** Component template uses `shadow-soft` but `tailwind.config.js`
   now uses `shadow-card`
   - **Fix**: Update template shadow class

### Coverage Analysis

| CLAUDE.md Convention               | Covered By        | Status    |
|------------------------------------|-------------------|-----------|
| Pre-commit checklist               | /preflight        | COVERED   |
| Visual verification                | /verify-ui        | COVERED   |
| Design system colors               | /audit-ui         | COVERED   |
| Dark mode pairing                  | /audit-ui, /preflight | COVERED |
| Testing requirements               | /preflight        | COVERED   |
| Backend LLM integration pattern    | /scaffold         | COVERED   |
| Judge criteria format              | -                 | UNCOVERED |
| Documentation sync                 | -                 | UNCOVERED |

### Recommendations

1. **Update /verify-ui**: Refresh file mappings (2 stale references)
2. **Update /scaffold**: Sync shadow class with current tailwind config
3. **Add coverage**: Judge criteria format ("Q must ...") not checked by any skill
4. **Add coverage**: Documentation sync (README/ARCHITECTURE) not automated
```

### Step 8: Auto-Fix Option

After presenting the report, ask:

```
---
⚠️⚠️⚠️⚠️⚠️⚠️⚠️🔀💡 Options 🔀💡⚠️⚠️⚠️⚠️⚠️⚠️⚠️

1. Auto-fix all issues — Update skill files to match current codebase
2. Fix specific skills — Choose which to update
3. Report only — Take no action
```

If user chooses auto-fix:
- Update file path references to current locations
- Update design system references to match tailwind.config.js
- Add new component/route mappings
- Update CLI command paths
- Do NOT change the logic or workflow of skills — only sync references

## Important Notes

- **Read-only by default** — only modifies skill files if user explicitly asks for auto-fix
- **Never modify CLAUDE.md** — skills sync TO the codebase, not the other way around
- **CLAUDE.md is source of truth** — if a skill contradicts CLAUDE.md, the skill is wrong
- **Run this after major refactors** — it's the quickest way to catch drift
- **Commit skill updates** — updated skills should be committed with the code changes that caused the drift

## Example Usage

```bash
# Full sync check
/sync-skills

# After a big refactor
/sync-skills

# Output:
## Skill Sync Report
| Skill     | Status  | Issues |
|-----------|---------|--------|
| preflight | CURRENT | 0      |
| verify-ui | STALE   | 2      |
| ...

Would you like to auto-fix the 2 issues found?
```
