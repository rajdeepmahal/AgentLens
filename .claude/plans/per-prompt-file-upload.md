# Per-Prompt File Upload — Implementation Plan

## Problem

The inline prompt UI has no file upload. Users who need different files for different prompts have no way to do it — CSV shares files globally across all flagged prompts, and inline prompts have no file attachment at all.

## Solution

Add a compact file attach button to each inline prompt card. The backend already supports per-scenario `attachmentIds` end-to-end — this is a frontend-only change.

---

## What Changes (3 files)

### 1. NEW: `PromptFileAttachment.tsx`

A compact, lightweight component embedded in each prompt card. NOT a reuse of the global `FileAttachmentUpload` — that component is too heavy (collapsible panel, drag-drop zone, amber theme).

**Design:**
- Empty state: small `[Paperclip] Attach file` button (one line, no drop zone)
- With files: inline chips showing `[FileCheck] filename.pdf (202KB) [X]` per file
- Click button → native file picker (no drag-and-drop to avoid ambiguity with stacked cards)
- Calls `attachmentsAPI.upload()` and `attachmentsAPI.delete()` from `api/client.ts`

**Props:**
```typescript
interface PromptFileAttachmentProps {
  attachmentIds: string[];
  attachmentNames: string[];
  onChange: (ids: string[], names: string[]) => void;
  disabled?: boolean;
}
```

**Placement in card:** After Expected Tool, before Judge Criteria.

### 2. MODIFY: `InlinePromptEditor.tsx`

- Import `PromptFileAttachment`
- Add handler: `updateAttachments(ids, names)` → calls `onChange` with updated prompt data
- Render `<PromptFileAttachment>` in the card JSX
- Pass `disabled` prop through

### 3. MODIFY: `InlinePromptComposer.tsx`

- Import `attachmentsAPI` from `../api/client`
- Update `removePrompt`: delete uploaded files when a card is removed
  ```typescript
  const removed = prompts[index];
  if (removed?.attachmentIds?.length) {
    for (const id of removed.attachmentIds) {
      attachmentsAPI.delete(id).catch(() => {});
    }
  }
  ```

---

## What Does NOT Change

| File | Why |
|---|---|
| `NewRun.tsx` | Already serializes `p.attachmentIds` → `file_attachment_ids` per scenario (line 245) |
| `ChatContext.tsx` | Already serializes `p.attachmentIds` → `file_attachment_ids` (line 364) |
| `types/index.ts` | `InlinePromptData` already has `attachmentIds`, `attachmentNames` fields |
| `runs.py` (backend) | `_inline_to_scenario_dicts` already populates `_file_attachment_ids` per scenario |
| `test_executor.py` (backend) | `execute_inline_run` already resolves per-scenario attachment IDs to paths |
| `FileAttachmentUpload.tsx` | Global CSV upload — untouched, separate code path |

---

## Risk Assessment

### HIGH Risks (must address)

| Risk | Impact | Mitigation |
|---|---|---|
| **Stale attachment IDs after session restore** — sessionStorage has IDs but backend restarted, files gone. User sees file attached, run fails with 404. | Run failure | On session restore, clear `attachmentIds` if prompts are restored (or validate against backend). Show warning if files no longer available. |
| **Orphaned files on prompt removal** — user removes a prompt card, uploaded files stay on server forever. | Disk accumulation | Call `attachmentsAPI.delete()` in `removePrompt` for each attachment. Fire-and-forget. |
| **Orphaned files on reset/navigation** — user clicks Reset or navigates away, files not cleaned up. | Disk accumulation | Same pattern as existing global upload — acceptable for now. Backend TTL cleanup is the long-term fix. |
| **Card height explosion** — adding upload UI to every card makes 10+ prompts hard to scroll. | Poor UX | Use minimal inline button, NOT a drop zone. Only show file chips when files exist. Keeps card compact. |

### MEDIUM Risks (should address)

| Risk | Impact | Mitigation |
|---|---|---|
| **Drag-and-drop ambiguity** with stacked cards | Files drop into wrong prompt | Don't use drag-and-drop. Click-to-upload only. |
| **Bulk Add clears cards with attachments** | Orphaned files | Check if card has attachments before considering it "empty." |
| **Rerun replays stale attachment IDs** | 404 on rerun | Validate before replaying. |
| **Dark mode** missing on new elements | Visual bug | Follow CLAUDE.md color mapping for every new class. |
| **N upload components rendered** | Memory/performance | Lightweight component, no persistent drop zones. Minimal state per instance. |

### LOW Risks (acceptable)

| Risk | Notes |
|---|---|
| SessionStorage quota | ~34KB for 50 prompts with 5 attachments each. Well within 5MB limit. |
| Same file to two prompts | Creates two copies. Correct behavior, not a bug. |
| Large files (>10MB) | Backend already rejects with 400. |
| Special chars in filename | UUID prefix prevents filesystem issues. Use `truncate` CSS. |
| Global FileAttachmentUpload regression | Separate code path, inline mode never renders it. |
| Suggest Criteria button | No dependency on file state. |

---

## Implementation Order

```
Step 1: Create PromptFileAttachment.tsx
         (new component, no dependencies on other changes)

Step 2: Modify InlinePromptEditor.tsx
         (import and render the new component)

Step 3: Modify InlinePromptComposer.tsx
         (add cleanup on prompt removal)

Step 4: Visual verification
         - Light mode + dark mode
         - Empty state (no files)
         - Populated state (2-3 files attached)
         - Disabled state (during active run)
         - 10+ prompt cards (scroll behavior)

Step 5: Run tests
         - Backend: python3 -m pytest (no backend changes, should pass)
         - Frontend: npx tsc --noEmit
         - Manual: attach file to prompt, run, verify HTML viewer shows per-prompt results
```

---

## Testing Checklist

- [ ] Upload file to prompt 1, different file to prompt 2 → each prompt gets its own file
- [ ] Run inline prompts with files → HTML viewer shows separate results per prompt
- [ ] Remove a prompt card with files → files deleted from server
- [ ] Prompt with no file → runs without file attachment (no regression)
- [ ] CSV flow with global upload → still works (no regression)
- [ ] Dark mode → all new elements have proper dark variants
- [ ] Disabled state during run → file buttons disabled
- [ ] Session restore → attachment state handled gracefully
- [ ] 10+ prompts with files → scrolling works, cards stay compact

---

## What the Demo Story Looks Like

**CSV flow:** "Upload your spreadsheet with prompts. If any need a file, flag them with FilePath=Y and upload the file — all flagged prompts share it."

**Inline flow:** "Write prompts directly. Need a file for a specific prompt? Attach it right there on the card. Different prompts can have different files. Each gets its own result."

Both flows are clean and purposeful. CSV for batch, inline for per-prompt control.
