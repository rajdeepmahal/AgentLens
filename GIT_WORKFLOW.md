# Git Workflow for JavaScript Migration

## Current State
- **Branch**: `main`
- **Language**: Python
- **Status**: Production-ready

## Migration Strategy: Git Branch Approach

### Phase 1: Setup (Now)

```bash
# 1. Commit migration plans to main
git add JAVASCRIPT_MIGRATION_PLAN.md TYPESCRIPT_MIGRATION_PLAN.md GIT_WORKFLOW.md
git commit -m "Add migration plans and Git workflow documentation"
git push origin main

# 2. Create JavaScript branch
git checkout -b feature/javascript-migration
git push -u origin feature/javascript-migration
```

### Phase 2: JavaScript Implementation (1.5-2.5 weeks)

```bash
# On feature/javascript-migration branch

# Create JavaScript files alongside Python
# Directory structure will look like:
# - src/adapters/q_chatbot_adapter.py (Python - keep)
# - src/adapters/QChatbotAdapter.js (JavaScript - new)
# - tests/langwatch-scenario/test_*.py (Python - keep)
# - tests/scenarios/*.test.js (JavaScript - new)

# Initialize JavaScript
npm init -y
npm install @langwatch/scenario @playwright/test axios dotenv uuid
npm install -D vitest @vitest/coverage-v8 @vitest/ui

# Add vitest.config.js, update package.json
git add package.json vitest.config.js
git commit -m "Initialize JavaScript test framework"

# Implement JavaScript files
git add src/config/Settings.js
git commit -m "Add Settings.js configuration"

git add src/adapters/QChatbotAdapter.js
git commit -m "Add QChatbotAdapter.js"

# ... continue for each file
```

### Phase 3: Testing & Validation

```bash
# Run JavaScript tests
npm test

# Switch to Python to compare
git checkout main
pytest -m critical

# Back to JavaScript
git checkout feature/javascript-migration

# Commit test results
git add tests/scenarios/
git commit -m "Add all scenario tests in JavaScript"
```

### Phase 4: Decision Time

#### Option A: Keep Both (Recommended during transition)

```bash
# Python (stable, production)
git checkout main
pytest

# JavaScript (experimental, new)
git checkout feature/javascript-migration
npm test

# Both branches exist independently
# Switch between them as needed
```

#### Option B: Make JavaScript Primary

```bash
# Rename main to legacy
git checkout main
git branch -m main legacy/python-pytest

# Promote JavaScript to main
git checkout feature/javascript-migration
git branch -m feature/javascript-migration main

# Push changes
git push origin main --force-with-lease
git push origin legacy/python-pytest
```

#### Option C: Separate Repositories (if you want long-term parallel)

```bash
# Keep Python repo as-is
# Create new repo for JavaScript
cd ..
mkdir Q-Agent-Test-Framework-JS
cd Q-Agent-Test-Framework-JS
git init
# Copy only JavaScript files from branch
# Push to new remote
```

## Daily Workflow

### Working on JavaScript:

```bash
git checkout feature/javascript-migration
npm test
# Make changes
git add .
git commit -m "Fix contact search test"
git push origin feature/javascript-migration
```

### Switching to Python (for comparison):

```bash
git checkout main
pytest -m critical
# No changes needed, just running tests
```

### Comparing Implementations:

```bash
# See what's different
git diff main feature/javascript-migration -- src/

# Or use GitHub/GitLab web UI to compare branches
```

## Branch Protection (Optional)

If pushing to GitHub/GitLab, protect `main` branch:

```bash
# On GitHub:
# Settings > Branches > Add rule
# Branch name pattern: main
# ✅ Require pull request reviews before merging
# ✅ Require status checks to pass before merging
```

## Rollback Strategy

If JavaScript doesn't work out:

```bash
# Simply delete the branch
git checkout main
git branch -D feature/javascript-migration

# Python code is untouched
pytest  # Everything still works
```

## Advantages of This Approach

✅ **Safe**: Python code never touched
✅ **Flexible**: Easy to switch between versions
✅ **Trackable**: Full Git history for both
✅ **Reversible**: Can abandon JavaScript anytime
✅ **Comparable**: Can run diff to see changes
✅ **Professional**: Standard Git workflow
✅ **No duplication**: One repository, multiple branches

## Disadvantages of Manual Backup

❌ Manual backups waste disk space
❌ No version history
❌ Hard to compare versions
❌ Easy to lose track of which is which
❌ Can't easily switch between versions
❌ Duplication of large files (screenshots, etc.)

## Recommendation

**Use Git branches** - it's what Git was designed for!
