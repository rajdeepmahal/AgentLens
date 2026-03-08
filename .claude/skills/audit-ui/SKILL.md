---
name: audit-ui
description: Deep audit of AgentLens frontend for dark mode gaps, design system violations, accessibility, CSS anti-patterns, and state management
depends_on:
  - CLAUDE.md#Design System
  - CLAUDE.md#Dark Mode (Mandatory)
  - webapp/frontend/tailwind.config.js
  - webapp/frontend/src/index.css
  - webapp/frontend/src/components/
  - webapp/frontend/src/pages/
---

# /audit-ui - Frontend UI Audit

Comprehensive static analysis of the entire AgentLens frontend codebase for design system compliance, dark mode coverage, accessibility gaps, and CSS anti-patterns.

Unlike `/preflight` (which checks only changed files), this audits the **entire frontend**.

## When to Use

- After major refactors or design system changes
- Periodic health checks (weekly/monthly)
- Before a release or demo
- When onboarding — to understand the current state of UI quality

## Arguments

Optional scope filter:
- `/audit-ui darkmode` — Only dark mode coverage
- `/audit-ui design` — Only design system compliance
- `/audit-ui accessibility` — Only accessibility checks
- `/audit-ui css` — Only CSS anti-patterns
- `/audit-ui state` — Only state management patterns
- `/audit-ui` (no args) — Run all audits

## Workflow

### Step 1: Gather All Frontend Files

```bash
find webapp/frontend/src -name "*.tsx" -o -name "*.ts" | sort
```

Exclude: `*.test.tsx`, `*.test.ts`, `vite-env.d.ts`

### Step 2: Dark Mode Coverage Audit

Scan every `.tsx` file for Tailwind classes. For each file, check:

**Required pairings (light → dark):**

| Light Class | Required Dark Pair |
|---|---|
| `bg-white` | `dark:bg-surface-900` or `dark:bg-surface-800` |
| `bg-white/85` | `dark:bg-surface-900/85` or `dark:bg-surface-800/85` |
| `bg-surface-50` | `dark:bg-surface-800` |
| `bg-surface-100` | `dark:bg-surface-800` |
| `text-surface-900` | `dark:text-surface-100` |
| `text-surface-800` | `dark:text-surface-200` |
| `text-surface-700` | `dark:text-surface-300` |
| `text-surface-600` | `dark:text-surface-400` |
| `text-surface-500` | `dark:text-surface-400` or `dark:text-surface-500` |
| `text-surface-400` | `dark:text-surface-500` |
| `border-surface-200` | `dark:border-surface-600` or `dark:border-surface-700` |
| `border-surface-300` | `dark:border-surface-600` |
| `hover:bg-primary-50` | `dark:hover:bg-primary-950` |
| `hover:bg-surface-50` | `dark:hover:bg-surface-800` |
| `hover:bg-surface-100` | `dark:hover:bg-surface-800` |
| `placeholder:text-surface-400` | `dark:placeholder:text-surface-500` |
| `bg-primary-50` | `dark:bg-primary-950` |
| `bg-danger-50` | `dark:bg-danger-950` |
| `bg-warning-50` | `dark:bg-warning-950` |
| `bg-success-50` | `dark:bg-success-950` |
| `border-primary-200` | `dark:border-primary-700` or `dark:border-primary-800` |
| `border-danger-200` | `dark:border-danger-800` |
| `border-warning-200` | `dark:border-warning-800` |

**Sticky/Fixed element rules:**
- Any element with `sticky` or `fixed` positioning must use **opaque** backgrounds
- Flag: `bg-white/95`, `bg-white/80`, any transparency on sticky/fixed elements
- These cause content bleed-through when scrolling

Report format:
```
### Dark Mode Coverage

| File | Line | Issue | Light Class | Missing Dark Pair |
|------|------|-------|-------------|-------------------|
| ChatBubble.tsx | 42 | Unpaired | bg-white | dark:bg-surface-900 |
| ... | ... | ... | ... | ... |

Coverage: 94% (312/332 classes paired)
```

### Step 3: Design System Compliance Audit

Scan for violations of the AgentLens design system:

**Color token violations:**
- Flag any raw Tailwind colors: `gray-*`, `blue-*`, `red-*`, `green-*`, `yellow-*`, `indigo-*`, `violet-*`, `purple-*`, `zinc-*`, `slate-*`, `neutral-*`
- Should use: `primary-*`, `surface-*`, `danger-*`, `success-*`, `warning-*`
- Exception: gradient classes in the logo (`from-violet-600 via-primary-400 to-indigo-600`)

**Arbitrary value violations:**
- Flag `bg-[#...]`, `text-[#...]`, `border-[#...]` — should use design tokens
- Flag `w-[arbitrary]`, `h-[arbitrary]` — check if a Tailwind utility exists
- Exception: `max-h-[65vh]`, `h-[calc(...)]`, `max-h-[320px]` and similar layout constraints

**Component pattern violations:**
- Buttons without disabled states (`disabled:opacity-*` and `disabled:cursor-not-allowed`)
- Inputs without focus rings (`focus:ring-*`)
- Cards without proper border radius (`rounded-xl`) and shadow (`shadow-soft`)
- Section labels not using uppercase tracking (`uppercase tracking-wide` or `tracking-wider`)

**Icon violations:**
- Non-lucide icon imports (should only use `lucide-react`)
- Icons not using standard sizes (`w-3 h-3`, `w-3.5 h-3.5`, `w-4 h-4`, `w-5 h-5`)

Report format:
```
### Design System Compliance

| File | Line | Category | Issue |
|------|------|----------|-------|
| NewRun.tsx | 15 | Color | Uses `text-gray-500` instead of `text-surface-500` |
| ... | ... | ... | ... |

Compliance: 97% (3 violations found)
```

### Step 4: Accessibility Audit

Scan for common accessibility issues:

- **Missing aria-labels**: Interactive elements (buttons, inputs) without text content or `aria-label`
- **Missing alt text**: `<img>` tags without `alt` attribute
- **Color-only indicators**: Status shown only with color (needs icon or text too)
- **Keyboard navigation**: `onClick` without corresponding `onKeyDown` or `role="button"`
- **Focus management**: Modals/slide-overs without focus trap indicators
- **Contrast ratios**: Text on colored backgrounds (primary, danger, success) — white text should be on 600+ shades

Report format:
```
### Accessibility

| File | Line | Issue | Severity |
|------|------|-------|----------|
| ChatBubble.tsx | 92 | Button without aria-label | MEDIUM |
| ... | ... | ... | ... |
```

### Step 5: CSS Anti-Pattern Detection

Scan for known CSS anti-patterns that cause bugs:

- **Sticky inside overflow**: `sticky` positioning inside `overflow-y-auto` containers (causes scroll bleed-through)
- **Negative margin bleed**: `-mx-*` on children of `overflow-hidden` parents
- **Z-index wars**: `z-[999]` or z-index > 50 (should use stacking context properly)
- **Flex without min-h-0**: `flex-1` children without `min-h-0` (prevents proper overflow)
- **h-full with max-h parent**: `h-full` on children where parent only has `max-h` (doesn't resolve properly)
- **Missing overflow**: Containers with dynamic content but no `overflow-*` class
- **Semi-transparent sticky**: Sticky elements with transparency (`/80`, `/90`, `/95`)

Report format:
```
### CSS Anti-Patterns

| File | Line | Pattern | Risk |
|------|------|---------|------|
| InlinePromptComposer.tsx | 88 | flex-1 without min-h-0 | Layout overflow |
| ... | ... | ... | ... |
```

### Step 6: State Management Patterns Audit

Scan for violations of the AgentLens state management conventions (CLAUDE.md#State Management Conventions):

**Session/Local Storage usage:**
- `sessionStorage` should be used for: prompt data (with debounced saves), input mode (`upload` | `inline`)
- `localStorage` should be used for: config profiles
- Flag any `sessionStorage`/`localStorage` usage that doesn't follow these conventions
- Flag missing validation when restoring state from storage (look for `JSON.parse` without try/catch or schema checks)
- Flag restoration of empty/blank data (e.g., restoring an array of empty prompts)

**Props flow violations:**
- LLM config (`llm_model`, `llm_api_key`) should flow from ConfigForm/ChatContext → page → InlinePromptComposer → InlinePromptEditor
- Flag components that read LLM config directly from storage instead of receiving via props
- Flag components that bypass the `onPromptsChange` callback pattern

**Cleanup rules:**
- When Bulk Add runs, empty prompt cards should be removed before appending
- When all suggestions are consumed, suggestion state should reset
- When prompt text changes, suggestion-related state should reset
- Flag missing cleanup logic in components that manage prompt/suggestion state

Report format:
```
### State Management Patterns

| File | Line | Category | Issue |
|------|------|----------|-------|
| InlinePromptComposer.tsx | 45 | Storage | JSON.parse without validation |
| ... | ... | ... | ... |
```

### Step 7: Summary Report

```
## UI Audit Report - AgentLens

| Category              | Score  | Issues | Warnings |
|-----------------------|--------|--------|----------|
| Dark Mode Coverage    | 94%    | 8      | 4        |
| Design System         | 97%    | 3      | 1        |
| Accessibility         | 88%    | 6      | 2        |
| CSS Anti-Patterns     | 100%   | 0      | 0        |
| State Management      | 95%    | 1      | 1        |

### Priority Fixes (by impact):
1. [HIGH] ChatBubble.tsx:42 — Missing dark mode pair for bg-white
2. [HIGH] ConfigForm.tsx:156 — Button without disabled state
3. [MEDIUM] ...

### Overall Health: GOOD (92%)
```

## Important Notes

- **Read-only** — this skill does NOT modify any files
- **Full codebase scan** — unlike `/preflight`, this checks everything, not just changes
- Use the Agent tool with `subagent_type: Explore` for efficient codebase-wide searches
- Present results sorted by severity (HIGH → MEDIUM → LOW)
- The exceptions listed (logo gradients, layout calc values) are intentional — do not flag them

## Example Usage

```bash
# Full audit
/audit-ui

# Dark mode only
/audit-ui darkmode

# After updating the design system
/audit-ui design

# Before a demo
/audit-ui accessibility
```
