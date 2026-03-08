---
name: debug-ui
description: Debug CSS layout, scroll, and visual issues in AgentLens using Playwright DOM inspection
depends_on:
  - CLAUDE.md#Common Pitfalls to Check
  - webapp/frontend/src/components/
  - webapp/frontend/src/pages/
---

# /debug-ui - Interactive UI Debugger

Use Playwright MCP tools to systematically diagnose CSS layout, scroll, overflow, z-index, and visual issues in the AgentLens frontend.

## When to Use

- When a UI element doesn't look right and you can't figure out why from code alone
- Layout shifts, scroll bleed-through, elements disappearing, z-index conflicts
- When the user says "it's still not working" after a CSS fix
- Anytime you need to see computed styles, actual dimensions, or DOM hierarchy

## Arguments

Required: description of the issue (e.g., `/debug-ui prompt cards scrolling behind sticky bar`, `/debug-ui config panel overlapping header`).

## Prerequisites

- Frontend dev server running at `http://localhost:3000`
- Playwright MCP tools available

## Workflow

### Step 1: Understand the Issue

Parse the user's description to identify:
- **What element** is misbehaving
- **What behavior** is wrong (overlapping, hidden, wrong size, not scrolling, etc.)
- **When** it happens (on scroll, on click, on resize, in dark mode, etc.)

### Step 2: Reproduce in Playwright

1. Navigate to `http://localhost:3000`
2. Set up the state needed to reproduce (add prompts, switch modes, etc.)
3. Take a screenshot to confirm the issue is visible

### Step 3: Deep DOM Inspection

Use `browser_evaluate` to inspect the entire element hierarchy from the problem element up to `<body>`.

**Template for hierarchy inspection:**

```javascript
() => {
  // Find the problem element — adjust selector as needed
  const el = document.querySelector('<selector>');
  if (!el) return 'Element not found';

  const chain = [];
  let current = el;
  while (current && current !== document.body) {
    const cs = getComputedStyle(current);
    chain.push({
      tag: current.tagName,
      classes: current.className.substring(0, 150),
      width: cs.width,
      height: cs.height,
      minHeight: cs.minHeight,
      maxHeight: cs.maxHeight,
      overflow: cs.overflow,
      overflowX: cs.overflowX,
      overflowY: cs.overflowY,
      position: cs.position,
      top: cs.top,
      zIndex: cs.zIndex,
      display: cs.display,
      flexDirection: cs.flexDirection,
      flexGrow: cs.flexGrow,
      flexShrink: cs.flexShrink,
      scrollHeight: current.scrollHeight,
      clientHeight: current.clientHeight,
      offsetHeight: current.offsetHeight,
      isScrollable: current.scrollHeight > current.clientHeight,
    });
    current = current.parentElement;
  }
  return JSON.stringify(chain, null, 2);
}
```

### Step 4: Diagnose Common Issues

Based on the hierarchy data, check for these known CSS problems:

#### Scroll Issues
- **No scroll**: `overflow-y` is not `auto` or `scroll` on the container
- **Unbounded growth**: Container has no `max-height` or `height` constraint
- **flex-1 without min-h-0**: Flex child grows beyond parent bounds
- **h-full with max-h parent**: `height: 100%` doesn't resolve against `max-height`

#### Sticky/Fixed Issues
- **Sticky not sticking**: Parent has `overflow: hidden` (breaks sticky)
- **Content behind sticky**: Sticky element has transparent/semi-transparent background
- **Wrong stacking**: `z-index` is lower than sibling elements

#### Layout Shift Issues
- **Uncontrolled growth**: No `max-height` on expandable containers
- **Missing flex constraints**: `flex-grow: 1` without `min-height: 0`
- **Parent chain broken**: An ancestor has `height: auto` breaking `h-full` children

#### Z-Index Issues
- **Stacking context**: `position: relative/absolute/fixed/sticky` with `z-index` creates new context
- **Competing z-indexes**: Multiple elements at same level with conflicting z-index

### Step 5: Test Fix Hypothesis

Before modifying code, test the fix directly in the browser:

```javascript
// Use browser_evaluate to apply a test fix
(element) => {
  element.style.maxHeight = '320px';
  element.style.overflowY = 'auto';
  return 'Applied test fix';
}
```

Take a screenshot to verify the fix works before making code changes.

### Step 6: Report Diagnosis

```
## Debug Report

### Issue: [description]

### Root Cause
[Explain the CSS/layout issue with specific computed values]

Example:
"The scroll container has `height: 802px` (computed from `h-full`) but the parent
only has `max-height: 65vh` (802px). The `h-full` resolves to content height, not
the max-height-constrained height. The inner content (989px) exceeds the container,
causing overflow to be clipped by the grandparent's `overflow: hidden`."

### Element Hierarchy
[Show the relevant chain with computed values]

```
body
  └─ div.flex.flex-col.h-[calc(100vh-3rem)]     height: 1187px
    └─ div.border-t.bg-white                      height: 850px
      └─ div.max-h-[65vh].flex.flex-col            max-height: 802px ← constraint
        └─ div.max-w-5xl.h-full.flex.flex-col      height: 802px ← h-full resolves to content
          └─ div.flex-1.overflow-y-auto             height: 731px, scrollHeight: 989px
```

### Fix
[Specific code change with explanation of WHY it works]

### Verified
[Screenshot showing the fix applied via browser_evaluate]
```

### Step 7: Cleanup

```bash
rm -f *.png .playwright-mcp/page-*.png
```

## Advanced Techniques

### Finding Elements by Text Content

```javascript
() => {
  const el = [...document.querySelectorAll('button')].find(b => b.textContent.includes('Add Prompt'));
  return el ? el.className : 'not found';
}
```

### Checking Scroll State

```javascript
() => {
  const scrollables = document.querySelectorAll('*');
  const results = [];
  scrollables.forEach(el => {
    if (el.scrollHeight > el.clientHeight + 1) {
      results.push({
        classes: el.className.substring(0, 80),
        scrollHeight: el.scrollHeight,
        clientHeight: el.clientHeight,
        scrollTop: el.scrollTop,
        overflow: getComputedStyle(el).overflowY,
      });
    }
  });
  return JSON.stringify(results, null, 2);
}
```

### Testing Stacking Order

```javascript
() => {
  const el = document.querySelector('<selector>');
  const rect = el.getBoundingClientRect();
  // Get the topmost element at the center of our target
  const topEl = document.elementFromPoint(rect.x + rect.width/2, rect.y + rect.height/2);
  return {
    expected: el.className.substring(0, 80),
    actual: topEl.className.substring(0, 80),
    isCovered: topEl !== el && !el.contains(topEl),
  };
}
```

## Important Notes

- **Always inspect before fixing** — understand the root cause first
- **Test fixes in-browser** before modifying source code
- **Check the full ancestor chain** — CSS layout issues are almost never in the problem element itself
- **Common macOS quirk**: scrollbars are hidden by default — `scrollbar-width: thin` makes them visible
- **Clean up screenshots** when done

## Example Usage

```bash
# Diagnose a scroll issue
/debug-ui prompt cards scrolling behind Add Prompt bar

# Diagnose a layout shift
/debug-ui bottom panel grows when adding prompts

# Diagnose a z-index conflict
/debug-ui config panel shows behind the header

# Diagnose dark mode visual issue
/debug-ui text disappearing in dark mode on results page
```
