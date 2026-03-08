---
name: doc-sync
description: Validate that README.md and ARCHITECTURE.md are in sync with the current codebase (features, routes, diagrams, directory structure)
depends_on:
  - CLAUDE.md#Documentation Sync
  - CLAUDE.md#ARCHITECTURE.md — Diagram Sync Rules
  - README.md
  - ARCHITECTURE.md
  - webapp/backend/app/api/
  - webapp/backend/app/services/
  - webapp/frontend/src/components/
  - webapp/frontend/src/pages/
---

# /doc-sync - Documentation Sync Checker

Validates that `README.md` and `ARCHITECTURE.md` accurately reflect the current codebase. Detects stale feature lists, outdated directory trees, broken Mermaid diagrams, and missing documentation for new capabilities.

## When to Use

- Before committing changes that add/remove features, routes, components, or services
- After major refactors
- As part of a release checklist
- When `/preflight` passes but you want to verify docs are current

## Arguments

Optional scope filter:
- `/doc-sync readme` — Only check README.md
- `/doc-sync architecture` — Only check ARCHITECTURE.md
- `/doc-sync diagrams` — Only check Mermaid diagrams in ARCHITECTURE.md
- `/doc-sync` (no args) — Check everything

## Workflow

### Step 1: Detect What Changed

```bash
git diff --name-only HEAD
git diff --name-only --cached
```

Categorize changes:
- **New API route** → check ARCHITECTURE.md API subgraph + backend service table
- **New/removed component** → check ARCHITECTURE.md directory structure tree
- **New/removed service** → check ARCHITECTURE.md directory structure + service table
- **New/removed page** → check ARCHITECTURE.md directory structure + frontend component table
- **New LLM provider/model** → check ARCHITECTURE.md LLM pipeline diagram + README.md provider table
- **New feature** → check README.md features list
- **Config change** → check README.md configuration tables

### Step 2: Validate README.md

Read `README.md` and cross-reference against the codebase:

#### 2a. Features List

Extract the features list from README.md. For each feature mentioned:
- Verify the corresponding code still exists
- Flag features listed that have been removed

For each new capability in the codebase:
- Check if it's documented in the features list
- Flag undocumented features

#### 2b. Configuration Tables

Extract any configuration tables (environment variables, settings, options). Check:
- All config keys referenced in code are documented
- No documented config keys have been removed from code
- Default values match what the code actually uses

#### 2c. LLM Provider Table

If a provider table exists, verify:
- All providers in `webapp/backend/app/core/config.py` (`LLM_MODELS`) are listed
- No removed providers are still listed
- Model IDs match current config

#### 2d. Usage/Setup Instructions

Check that setup commands still work:
- Referenced file paths exist
- CLI commands reference correct paths
- Port numbers match actual config

### Step 3: Validate ARCHITECTURE.md

Read `ARCHITECTURE.md` and cross-reference against the codebase:

#### 3a. Directory Structure Tree

Extract the directory tree from ARCHITECTURE.md. Compare against actual structure:

```bash
# Frontend
ls webapp/frontend/src/components/
ls webapp/frontend/src/pages/
ls webapp/frontend/src/contexts/
ls webapp/frontend/src/types/

# Backend
ls webapp/backend/app/api/
ls webapp/backend/app/services/
ls webapp/backend/app/core/
ls webapp/backend/tests/
```

Flag:
- **MISSING_IN_DOCS**: File/directory exists but not in the tree
- **STALE_IN_DOCS**: File/directory in the tree but doesn't exist

#### 3b. Mermaid Diagrams

Parse each Mermaid diagram (look for ` ```mermaid ` blocks). For each diagram:

**System Architecture diagram:**
- Check that all API route files have corresponding nodes in the API subgraph
- Check that all service files have corresponding nodes in the Services subgraph
- Check that all core modules have corresponding nodes

**Test Run Lifecycle sequence diagram:**
- Verify the sequence of steps matches the actual flow in `webapp/backend/app/services/test_executor.py`
- Flag added/removed steps

**LLM Judge Evaluation Pipeline diagram:**
- Verify provider nodes match `LLM_MODELS` in config
- Verify evaluation flow matches `webapp/backend/app/services/grounded_evaluator.py`

**File Attachment & EDS Upload Flow diagram (if present):**
- Verify against `webapp/backend/app/api/attachments.py`

#### 3c. Module/Component Tables

If ARCHITECTURE.md has tables listing modules, components, or services:
- Verify every entry still exists
- Flag new files not listed in tables

### Step 4: Generate Report

```
## Documentation Sync Report

### README.md

| Section            | Status  | Issues |
|--------------------|---------|--------|
| Features List      | CURRENT | 0      |
| Configuration      | STALE   | 1      |
| LLM Providers      | CURRENT | 0      |
| Setup Instructions | CURRENT | 0      |

### ARCHITECTURE.md

| Section            | Status  | Issues |
|--------------------|---------|--------|
| Directory Tree     | STALE   | 2      |
| System Architecture| CURRENT | 0      |
| Test Run Lifecycle | CURRENT | 0      |
| LLM Pipeline       | CURRENT | 0      |
| Module Tables      | STALE   | 1      |

### Issues Found

1. **[STALE]** README.md Configuration — `ANTHROPIC_TIMEOUT` documented but removed from config.py
   - **Fix**: Remove from configuration table

2. **[MISSING_IN_DOCS]** ARCHITECTURE.md Directory Tree — `webapp/backend/app/services/token_manager.py` not listed
   - **Fix**: Add to directory structure

3. **[MISSING_IN_DOCS]** ARCHITECTURE.md Directory Tree — `webapp/frontend/src/components/JudgeReasoning.tsx` not listed
   - **Fix**: Add to directory structure

4. **[STALE_IN_DOCS]** ARCHITECTURE.md Module Table — Lists `scenario_runner.py` but file doesn't exist
   - **Fix**: Remove from table

### Overall: 3 issues found
```

### Step 5: Auto-Fix Option

After presenting the report, ask:

```
---
⚠️⚠️⚠️⚠️⚠️⚠️⚠️🔀💡 Options 🔀💡⚠️⚠️⚠️⚠️⚠️⚠️⚠️

1. Auto-fix all issues — Update README.md and ARCHITECTURE.md
2. Fix specific sections — Choose which to update
3. Report only — Take no action
```

If user chooses auto-fix:
- Update directory trees to match actual structure
- Update module tables to add/remove entries
- Update configuration tables
- Do NOT rewrite prose descriptions — only sync structured data (trees, tables, lists)
- For Mermaid diagrams, add missing nodes and remove stale ones — preserve layout and styling

## Important Notes

- **Read-only by default** — only modifies docs if user explicitly asks for auto-fix
- **CLAUDE.md is NOT checked** — this skill syncs README.md and ARCHITECTURE.md only
- **Diagram changes are delicate** — when auto-fixing Mermaid diagrams, only add/remove nodes, don't restructure
- **Prose is not auto-fixed** — feature descriptions, explanations, and design decisions require human judgment
- **Run after /preflight passes** — documentation should be the last thing checked before commit

## Example Usage

```bash
# Full documentation check
/doc-sync

# After adding a new API route
/doc-sync architecture

# Before a release
/doc-sync

# Just check diagrams
/doc-sync diagrams
```
