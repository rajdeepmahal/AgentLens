---
name: verify-ui
description: Visual verification of AgentLens UI using Playwright (dark/light mode, states, overflow, layout)
depends_on:
  - CLAUDE.md#Visual Verification
  - webapp/frontend/src/pages/
  - webapp/frontend/src/components/
---

# /verify-ui - Automated Visual Verification

Use Playwright MCP tools to visually verify UI changes across all required states. Follows the AgentLens Visual Verification checklist automatically.

## When to Use

- After any UI change (component, layout, styling)
- Before committing frontend changes
- When debugging visual issues reported by the user

## Arguments

Optional: a description of what to verify (e.g., `/verify-ui inline prompt composer`, `/verify-ui dark mode colors`).

If no argument, verify the most recently changed components based on `git diff`.

## Prerequisites

- Frontend dev server running at `http://localhost:3000`
- Playwright MCP tools available (`mcp__playwright__browser_*`)

## Workflow

### Step 1: Identify What to Verify

If argument provided, use it. Otherwise:

```bash
git diff --name-only HEAD -- webapp/frontend/src/
```

Map changed files to pages/components:
- `ChatPage.tsx`, `ChatInput.tsx`, `ChatBubble.tsx`, `ChatFeed.tsx` → Main chat page (`/`) — landing, CSV upload, scenario cards with evaluation controls (Judge, Deep Eval, Ground Truth)
- `InlinePromptComposer.tsx`, `InlinePromptEditor.tsx` → Write Prompts mode — prompt cards with criteria, expected tool, file attachments, Unscripted toggle, Max Turns
- `PromptComposerModal.tsx` → Write Prompts / Test Agents modal overlay (portal-based, wide layout with eval toggle + run count + Deep Eval)
- `AgentTemplateModal.tsx` → Agent Template picker modal (portal-based, category tabs, template cards)
- `TestPlansModal.tsx` → Test Plans picker modal (portal-based, API-driven plan list from /api/test-plans, loads maxTurns/isUnscripted from CSV)
- `SecurityPlansModal.tsx` → Security Test Plans modal (portal-based, API-driven attack catalog from /api/security-plans/catalog, danger color scheme, runs-per-target config). Feature-flagged behind `SECURITY_TEST_PLANS_ENABLED`
- `ConfigSlideOver.tsx`, `ConfigForm.tsx` → Settings panel (z-50, opens on top of modals)
- `ProgressTracker.tsx` → Run progress view
- `RunDetail.tsx` → Results page (`/runs/:id`) — HTML export in iframe
- `HelpPage.tsx` → Help page (`/help`) — screenshots, LLM-as-a-Judge education, best practices
- `HowItWorksPage.tsx` → How It Works page (`/how-it-works`) — animated React Flow architecture diagram (behind HOW_IT_WORKS_ENABLED flag)
- `flow/*.tsx` → React Flow custom nodes/edges (PipelineNode, PlatformNode, HeadlineNode, UserNode, AnimatedEdge) — used by HowItWorksPage
- `Layout.tsx` → Header/navigation (all pages) — How It Works, Help, theme toggle, Settings buttons
- `GroundTruthUpload.tsx`, `FileAttachmentUpload.tsx`, `FileUpload.tsx` → Upload sections
- `PromptFileAttachment.tsx` → Per-prompt file attachment (inside InlinePromptEditor)
- `Tooltip.tsx` → Hover tooltips (used by icon buttons and modal headers)
- `NewRun.tsx` → Legacy new run page (not routed in App.tsx, kept for reference)

### Step 2: Navigate and Verify

Use Playwright MCP tools for each verification. Always use `browser_snapshot` for DOM state and `browser_take_screenshot` for visual capture.

#### 2a. Light Mode Verification

1. Navigate to `http://localhost:3000`
2. Ensure light mode is active (check for `dark` class on `<html>`, click toggle if needed)
3. Navigate to the relevant page/state
4. Take screenshot
5. Check:
   - Text is readable (sufficient contrast against light backgrounds)
   - Borders are visible but subtle
   - Active/selected states use primary colors
   - No "flash" of wrong colors

#### 2b. Dark Mode Verification

1. Toggle to dark mode (click the sun/moon button)
2. Take screenshot
3. Check:
   - Every text element is readable against dark backgrounds
   - No pure white text on dark backgrounds (should use `surface-100` or `surface-200`)
   - Borders are visible (`surface-600` or `surface-700`)
   - Input fields have proper dark backgrounds
   - Badges and status indicators remain visible
   - No elements "disappear" against the dark background

#### 2c. Empty State

1. Clear/reset to show the empty state of the component
   - For InlinePromptComposer: switch to Write Prompts, verify empty state (just Add Prompt bar)
   - For ChatFeed: refresh page, verify welcome screen
   - For ConfigSlideOver: open settings, verify all sections render
2. Take screenshot
3. Check: placeholder text visible, layout doesn't collapse, no broken UI

#### 2d. Populated State

1. Add realistic data
   - For InlinePromptComposer: add 2-3 prompts with text, criteria, expected tools
   - For ChatFeed: upload a scenario file
   - For Config: fill in credentials
2. Take screenshot
3. Check: data displays correctly, no overflow/truncation issues, scroll works

#### 2e. Disabled State

1. Trigger disabled state (e.g., start a run to disable inputs)
   - Or use `browser_evaluate` to set disabled attributes
2. Take screenshot
3. Check: buttons show `opacity-40`/`opacity-50`, cursor shows `not-allowed`, inputs are non-interactive

#### 2f. Overflow / Scroll Test

1. Add many items (e.g., 5+ prompts, long text content)
2. Take screenshot
3. Check:
   - Scroll container is bounded (doesn't push layout)
   - Scrollbar is visible
   - Sticky elements stay in place
   - Content doesn't bleed behind fixed/sticky elements
   - Text truncates with ellipsis where expected

#### 2g. Mode Transitions (if applicable)

1. Switch between modes (Upload File ↔ Write Prompts)
2. Take screenshot after each switch
3. Check: no stale state, no orphaned elements, layout consistent

### Step 3: Report Findings

Present findings with screenshots for each state:

```
## Visual Verification Report

### Component: InlinePromptComposer

| State      | Status | Notes                                   |
|------------|--------|-----------------------------------------|
| Light Mode | PASS   | All colors correct, good contrast       |
| Dark Mode  | WARN   | Judge Criteria label slightly dim       |
| Empty      | PASS   | Clean empty state with Add Prompt       |
| Populated  | PASS   | 3 prompts display correctly             |
| Disabled   | PASS   | All inputs properly grayed out          |
| Overflow   | PASS   | Scroll works, height stays fixed        |
| Transitions| PASS   | Clean switch between Upload/Write modes |

### Issues Found:
1. **[WARN]** Dark mode: Judge Criteria label uses `text-surface-500` — consider `text-surface-400` for better readability

### Overall: PASS with 1 suggestion
```

### Step 4: Cleanup

Delete any screenshots taken during verification:

```bash
rm -f *.png .playwright-mcp/page-*.png
```

## Important Notes

- **Do NOT modify code** — this skill is read-only verification
- **Take screenshots sparingly** — only when needed to show issues
- **Use `browser_snapshot`** for DOM inspection (faster than screenshots)
- **Use `browser_evaluate`** to check computed styles when needed
- **Clean up screenshots** at the end
- If the dev server is not running, tell the user: "Frontend dev server not detected at localhost:3000. Start it with `npm run dev` first."

## Example Usage

```bash
# Verify everything that changed
/verify-ui

# Verify a specific component
/verify-ui inline prompt composer

# Verify dark mode specifically
/verify-ui dark mode bottom panel

# Verify after a layout fix
/verify-ui scroll behavior with 5 prompts
```
