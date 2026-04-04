---
name: scaffold
description: Generate new AgentLens components, pages, API routes, or services following all project conventions
depends_on:
  - CLAUDE.md#Design System
  - CLAUDE.md#Backend Conventions
  - CLAUDE.md#Testing Requirements
  - webapp/frontend/tailwind.config.js
  - webapp/frontend/src/App.tsx
  - webapp/frontend/src/types/index.ts
  - webapp/backend/app/main.py
  - webapp/backend/app/core/config.py
---

# /scaffold - Code Scaffolding for AgentLens

Generate new code structures that follow all AgentLens conventions out of the box — design system, dark mode, TypeScript strict mode, testing patterns, and project architecture.

## When to Use

- Adding a new frontend component
- Adding a new page/route
- Adding a new backend API endpoint
- Adding a new backend service
- Adding a new context provider

## Arguments

Required: `<type> <name> [description]`

Types:
- `component` — React component in `webapp/frontend/src/components/`
- `page` — React page in `webapp/frontend/src/pages/`
- `route` — FastAPI router in `webapp/backend/app/api/`
- `service` — Backend service in `webapp/backend/app/services/`
- `context` — React context provider in `webapp/frontend/src/contexts/`
- `type` — TypeScript type definitions in `webapp/frontend/src/types/`

Examples:
```bash
/scaffold component SecurityPlansModal - Modal for selecting Red Team attack targets
/scaffold page ComparisonPage - Compare two runs side by side
/scaffold route export - API endpoints for exporting run data
/scaffold service report_generator - Generate PDF reports from run results
/scaffold context ThemeContext - Theme management with system preference detection
```

## Workflow

### Step 1: Parse Arguments

Extract:
- **Type**: component, page, route, service, context, type
- **Name**: PascalCase for frontend, snake_case for backend
- **Description**: optional context about purpose

### Step 2: Load Project Context

Read these files to understand current patterns:

```bash
# For frontend scaffolding
ls webapp/frontend/src/components/
ls webapp/frontend/src/pages/
cat webapp/frontend/src/types/index.ts    # Existing types
cat webapp/frontend/tailwind.config.js     # Design tokens

# For backend scaffolding
ls webapp/backend/app/api/
ls webapp/backend/app/services/
cat webapp/backend/app/main.py             # Router registration
cat webapp/backend/app/core/config.py      # Configuration patterns
```

### Step 3: Generate Code

Follow these templates based on type:

---

#### `component` — React Component

**File**: `webapp/frontend/src/components/<Name>.tsx`

Template conventions:
- Explicit TypeScript interface for props
- Explicit return type `JSX.Element`
- All Tailwind classes include `dark:` variants per design system
- Use `lucide-react` for icons
- Include disabled state handling if interactive
- Use design system color tokens (primary, surface, danger, success, warning)

```tsx
import { <Icon> } from 'lucide-react';

interface <Name>Props {
  // Props with explicit types
  disabled?: boolean;
}

export default function <Name>({
  disabled = false,
}: <Name>Props): JSX.Element {
  return (
    <div className="bg-white/85 dark:bg-surface-800/85 backdrop-blur-sm rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft p-4">
      {/* Component content with dark mode pairs */}
      <h3 className="text-sm font-semibold text-surface-800 dark:text-surface-200">
        <Name>
      </h3>
      <p className="text-sm text-surface-600 dark:text-surface-400">
        Content
      </p>
    </div>
  );
}
```

---

#### `page` — React Page

**File**: `webapp/frontend/src/pages/<Name>.tsx`

Template conventions:
- Follows existing page layout (`flex flex-col h-[calc(100vh-3rem)]`)
- Imports from contexts as needed
- Registered in router (`App.tsx`)

```tsx
export default function <Name>(): JSX.Element {
  return (
    <div className="flex flex-col h-[calc(100vh-3rem)] animate-fade-in">
      {/* Page content */}
      <div className="flex-1 overflow-y-auto p-6">
        <div className="max-w-5xl mx-auto space-y-6">
          <h1 className="text-2xl font-bold text-surface-900 dark:text-surface-100">
            Page Title
          </h1>
        </div>
      </div>
    </div>
  );
}
```

**Also updates**: `webapp/frontend/src/App.tsx` to add the route.

---

#### `route` — FastAPI Router

**File**: `webapp/backend/app/api/<name>.py`

Template conventions:
- Pydantic models for request/response with `Field` validation
- Proper HTTP status codes (200, 400, 404, 422, 502)
- Error handling with `HTTPException`
- Type hints on all parameters and return values

```python
"""<Description> API routes."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter()


class <Name>Request(BaseModel):
    """Request model."""
    # Fields with validation


class <Name>Response(BaseModel):
    """Response model."""
    # Fields


@router.get("/<name>")
async def get_<name>() -> <Name>Response:
    """<Description>."""
    pass


@router.post("/<name>")
async def create_<name>(request: <Name>Request) -> <Name>Response:
    """<Description>."""
    pass
```

**Also updates**: `webapp/backend/app/main.py` to register the router.

**Also creates**: `webapp/backend/tests/test_<name>.py` with BDD-style test skeleton:

```python
"""Tests for <name> API."""

import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


class TestGet<Name>:
    """GET /<name> endpoint tests."""

    def test_returns_200_on_success(self):
        """Given valid request, When GET /<name>, Then returns 200."""
        pass

    def test_returns_404_when_not_found(self):
        """Given invalid ID, When GET /<name>/:id, Then returns 404."""
        pass


class TestCreate<Name>:
    """POST /<name> endpoint tests."""

    def test_returns_200_on_valid_input(self):
        """Given valid input, When POST /<name>, Then returns 200."""
        pass

    def test_returns_422_on_invalid_input(self):
        """Given missing fields, When POST /<name>, Then returns 422."""
        pass
```

---

#### `service` — Backend Service

**File**: `webapp/backend/app/services/<name>.py`

Template conventions:
- Class-based service with async methods
- `httpx.AsyncClient` for external calls with explicit timeouts
- Proper error handling (HTTPStatusError → 502, JSONDecodeError → 502)
- Type hints everywhere

```python
"""<Description> service."""

import logging
from typing import Any

logger = logging.getLogger(__name__)


class <Name>Service:
    """<Description>."""

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        """Execute the service logic."""
        pass
```

**Also creates**: `webapp/backend/tests/test_<name>.py` with test skeleton.

---

#### `context` — React Context Provider

**File**: `webapp/frontend/src/contexts/<Name>Context.tsx`

Template conventions:
- Separate context and provider
- Custom hook with error boundary
- Explicit TypeScript types

```tsx
import { createContext, useContext, useState, useCallback } from 'react';

interface <Name>ContextType {
  // Context values
}

const <Name>Context = createContext<<Name>ContextType | null>(null);

export function use<Name>(): <Name>ContextType {
  const ctx = useContext(<Name>Context);
  if (!ctx) throw new Error('use<Name> must be used within <Name>Provider');
  return ctx;
}

export function <Name>Provider({ children }: { children: React.ReactNode }): JSX.Element {
  return (
    <<Name>Context.Provider value={{}}>
      {children}
    </<Name>Context.Provider>
  );
}
```

---

#### `type` — TypeScript Type Definitions

Appends to `webapp/frontend/src/types/index.ts` following existing patterns (interfaces with explicit fields, discriminated unions where applicable).

---

### Step 4: Post-Generation Checks

After generating:

1. **TypeScript check** (if frontend): `npx tsc --noEmit`
2. **Import verification**: Ensure all imports resolve
3. **Router registration**: Verify new routes/pages are registered
4. **List generated files**: Show the user what was created

### Step 5: Report

```
## Scaffolded: <type> <name>

### Files Created:
- `webapp/frontend/src/components/SecurityPlansModal.tsx` — Component with dark mode, design system
- `webapp/backend/tests/test_security_plans.py` — Test skeleton with BDD structure

### Files Updated:
- `webapp/frontend/src/App.tsx` — Added route for /filter

### Next Steps:
1. Implement the component logic
2. Fill in the test cases
3. Run `/preflight` before committing
```

## Important Notes

- **Always follow existing patterns** — read similar files before generating
- **Never skip dark mode** — every className must have `dark:` variants
- **Always generate tests** for backend code
- **Use the design system** — no raw colors, no arbitrary values
- **Explicit TypeScript** — no implicit any, explicit return types
- **Don't over-generate** — create the minimal skeleton, let the user fill in logic

## Example Usage

```bash
/scaffold component RunComparison - Side-by-side comparison of two test runs
/scaffold page AnalyticsPage - Dashboard showing pass rate trends over time
/scaffold route webhooks - API for registering and triggering webhook notifications
/scaffold service analytics - Aggregate run statistics and generate trend data
/scaffold context NotificationContext - Toast notification system
```
