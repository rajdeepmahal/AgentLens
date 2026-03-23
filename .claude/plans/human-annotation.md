# Human Annotation — Implementation Plan

## Scope

This plan covers **P0** (US-01 through US-10, US-20) and **P1** (US-05, US-06, US-11, US-14, US-15, US-16, US-22, US-26, US-28) stories from `human-annotation-stories.md`. P2/P3 stories (bulk operations, audit trail, keyboard/a11y) are deferred.

## Prerequisite: Structured Criteria in ScenarioResult

The current `ScenarioResult` dataclass stores `judge_reasoning` as a freeform string. Per-criterion annotation requires structured criterion data. The HTML viewer already receives `judge_criteria`, `passed_criteria`, and `failed_criteria` arrays from the test executor — but these are not persisted in `state.py`.

**Before any annotation work begins**, `ScenarioResult` must be extended with:

```python
# In state.py — ScenarioResult dataclass
judge_criteria: List[str] = field(default_factory=list)       # Original criteria text
criteria_verdicts: List[str] = field(default_factory=list)     # Per-criterion: "pass" | "fail" | "needs_review"
```

And `test_executor.py` must populate these fields when building `ScenarioResult` objects (the data already exists in the `result` dict — it just needs to be threaded through).

This is a prerequisite for **all work streams** and should be completed first by Work Stream 1.

---

## Work Stream 1: Backend Foundation

**Owner focus:** Data models, state management, API endpoints, tests.

**Dependencies:** None (this is the foundation).

### 1.1 Extend `ScenarioResult` with Structured Criteria

**File:** `webapp/backend/app/core/state.py`

Add fields to `ScenarioResult`:

```python
@dataclass
class ScenarioResult:
    # ... existing fields ...
    judge_criteria: List[str] = field(default_factory=list)
    criteria_verdicts: List[str] = field(default_factory=list)
```

**File:** `webapp/backend/app/services/test_executor.py`

In both `execute_test_run` and `execute_inline_run`, where `ScenarioResult` is constructed (around lines 748-755 and 1018-1025), pass through:

```python
judge_criteria=result.get("judge_criteria", []),
criteria_verdicts=_extract_criteria_verdicts(result),
```

Add helper:

```python
def _extract_criteria_verdicts(result: dict) -> List[str]:
    """Derive per-criterion verdicts from passed/failed criteria lists."""
    criteria = result.get("judge_criteria", [])
    passed = set(result.get("passed_criteria", []))
    failed = set(result.get("failed_criteria", []))
    verdicts = []
    for c in criteria:
        if c in passed:
            verdicts.append("pass")
        elif c in failed:
            verdicts.append("fail")
        else:
            verdicts.append("needs_review")
    return verdicts
```

### 1.2 Add Annotation Dataclass

**File:** `webapp/backend/app/core/state.py`

```python
@dataclass
class Annotation:
    """Human annotation on a single criterion verdict."""
    id: str                          # UUID
    run_id: str
    testrail_id: int
    iteration: int
    criterion_index: int
    ai_verdict: str                  # "pass" | "fail" | "needs_review"
    human_verdict: str               # "agree" | "override_pass" | "override_fail"
    notes: Optional[str] = None      # max 2000 chars
    annotator_name: str = ""         # max 100 chars
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
```

### 1.3 Extend `AppState` with Annotation Storage

**File:** `webapp/backend/app/core/state.py`

Add to `AppState.__init__`:

```python
self._annotations: Dict[str, Annotation] = {}  # keyed by "{run_id}_{testrail_id}_{iteration}_{criterion_index}"
```

Add methods:

```python
async def add_annotation(self, annotation: Annotation) -> None:
    """Add or update an annotation (upsert)."""
    async with self._lock:
        key = f"{annotation.run_id}_{annotation.testrail_id}_{annotation.iteration}_{annotation.criterion_index}"
        self._annotations[key] = annotation

async def get_annotation(self, run_id: str, testrail_id: int, iteration: int, criterion_index: int) -> Optional[Annotation]:
    """Get a specific annotation."""
    key = f"{run_id}_{testrail_id}_{iteration}_{criterion_index}"
    return self._annotations.get(key)

async def get_annotation_by_id(self, annotation_id: str) -> Optional[Annotation]:
    """Get an annotation by its UUID."""
    for ann in self._annotations.values():
        if ann.id == annotation_id:
            return ann
    return None

async def get_annotations_for_result(self, run_id: str, testrail_id: int, iteration: int) -> List[Annotation]:
    """Get all annotations for a specific scenario result."""
    prefix = f"{run_id}_{testrail_id}_{iteration}_"
    return sorted(
        [a for k, a in self._annotations.items() if k.startswith(prefix)],
        key=lambda a: a.criterion_index,
    )

async def get_annotations_for_run(self, run_id: str) -> List[Annotation]:
    """Get all annotations for a run, sorted by testrail_id, iteration, criterion_index."""
    prefix = f"{run_id}_"
    return sorted(
        [a for k, a in self._annotations.items() if k.startswith(prefix)],
        key=lambda a: (a.testrail_id, a.iteration, a.criterion_index),
    )

async def delete_annotation(self, annotation_id: str) -> Optional[Annotation]:
    """Delete an annotation by ID. Returns the deleted annotation or None."""
    async with self._lock:
        for key, ann in self._annotations.items():
            if ann.id == annotation_id:
                del self._annotations[key]
                return ann
        return None

async def delete_annotations_for_run(self, run_id: str) -> int:
    """Delete all annotations for a run. Returns count deleted."""
    async with self._lock:
        prefix = f"{run_id}_"
        keys = [k for k in self._annotations if k.startswith(prefix)]
        for k in keys:
            del self._annotations[k]
        return len(keys)
```

### 1.4 Add Annotation Pydantic Schemas

**File:** `webapp/backend/app/schemas/annotations.py` (NEW)

```python
"""Annotation Schemas — Pydantic models for human annotation API."""
from typing import Optional, List, Literal
from pydantic import BaseModel, Field


class CreateAnnotationRequest(BaseModel):
    """Request body for creating/updating an annotation."""
    testrail_id: int
    iteration: int = 1
    criterion_index: int = Field(..., ge=0)
    human_verdict: Literal["agree", "override_pass", "override_fail"]
    notes: Optional[str] = Field(None, max_length=2000)
    annotator_name: str = Field(..., min_length=1, max_length=100)


class AnnotationResponse(BaseModel):
    """Single annotation response."""
    id: str
    run_id: str
    testrail_id: int
    iteration: int
    criterion_index: int
    ai_verdict: str
    human_verdict: str
    notes: Optional[str]
    annotator_name: str
    created_at: str
    updated_at: str


class AnnotationSummaryResponse(BaseModel):
    """Annotation summary statistics for a run."""
    total_annotations: int = 0
    total_criteria: int = 0
    agreements: int = 0
    overrides: int = 0
    override_to_pass: int = 0
    override_to_fail: int = 0
    annotation_progress_percent: float = 0.0


class DeleteAnnotationResponse(BaseModel):
    """Response for annotation deletion."""
    message: str
    annotation_id: str
```

### 1.5 Add `ScenarioResultResponse` Structured Criteria Fields

**File:** `webapp/backend/app/schemas/runs.py`

Add to `ScenarioResultResponse`:

```python
judge_criteria: List[str] = []
criteria_verdicts: List[str] = []
```

**File:** `webapp/backend/app/api/runs.py`

Update `_result_to_response()` to include:

```python
judge_criteria=result.judge_criteria,
criteria_verdicts=result.criteria_verdicts,
```

### 1.6 Add `TestRunResponse` Annotation Summary Fields

**File:** `webapp/backend/app/schemas/runs.py`

Add to `TestRunResponse`:

```python
# Annotation summary (present when HUMAN_ANNOTATION_ENABLED)
total_annotations: int = 0
total_criteria: int = 0
agreements: int = 0
overrides: int = 0
annotation_progress_percent: float = 0.0
```

**File:** `webapp/backend/app/api/runs.py`

Update `_run_to_response()` to compute annotation summary from `app_state` annotations. Import `HUMAN_ANNOTATION_ENABLED` from a config constant (or check at response time). When the flag is off, these fields remain at their default 0 values.

### 1.7 Create Annotations API Router

**File:** `webapp/backend/app/api/annotations.py` (NEW)

```python
"""Annotations API Router — CRUD for human annotations on criterion verdicts."""
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException

from app.core.state import app_state, RunStatus, Annotation
from app.schemas.annotations import (
    CreateAnnotationRequest,
    AnnotationResponse,
    AnnotationSummaryResponse,
    DeleteAnnotationResponse,
)

router = APIRouter()


@router.post("/{run_id}/annotations", response_model=AnnotationResponse, status_code=201)
async def create_annotation(run_id: str, request: CreateAnnotationRequest):
    """Create or update an annotation for a specific criterion (upsert)."""
    ...


@router.get("/{run_id}/annotations", response_model=list[AnnotationResponse])
async def get_annotations(
    run_id: str,
    testrail_id: Optional[int] = None,
    iteration: Optional[int] = None,
):
    """Get annotations for a run, optionally filtered by scenario result."""
    ...


@router.delete("/{run_id}/annotations/{annotation_id}", response_model=DeleteAnnotationResponse)
async def delete_annotation(run_id: str, annotation_id: str):
    """Delete a specific annotation."""
    ...


@router.get("/{run_id}/annotations/summary", response_model=AnnotationSummaryResponse)
async def get_annotation_summary(run_id: str):
    """Get annotation summary statistics for a run."""
    ...
```

**Endpoint details:**

- `POST /{run_id}/annotations` — Validates run exists and is completed/failed, validates scenario result exists, validates criterion_index is within bounds of `judge_criteria`, performs upsert. Returns 201 on create, 200 on update.
- `GET /{run_id}/annotations` — Returns all annotations for run. Supports optional `testrail_id` and `iteration` query params.
- `DELETE /{run_id}/annotations/{annotation_id}` — Deletes annotation, returns 404 if not found.
- `GET /{run_id}/annotations/summary` — Computes and returns annotation summary stats.

### 1.8 Register Router

**File:** `webapp/backend/app/main.py`

```python
from app.api import annotations
# ...
app.include_router(annotations.router, prefix="/api/runs", tags=["Annotations"])
```

Note: The router is registered under `/api/runs` prefix since all annotation endpoints are scoped to `/{run_id}/annotations`.

### 1.9 Backend Tests

**File:** `webapp/backend/tests/test_annotations.py` (NEW)

Test classes with BDD docstrings:

```python
class TestCreateAnnotation:
    """Given a completed run with results, annotations can be created."""

    def test_create_annotation_success(self, client):
        """Given a completed run, When POST annotation with valid data, Then 201 returned."""

    def test_upsert_existing_annotation(self, client):
        """Given an existing annotation, When POST again, Then annotation is updated with 200."""

    def test_create_annotation_run_not_found(self, client):
        """Given nonexistent run_id, When POST annotation, Then 404 returned."""

    def test_create_annotation_scenario_not_found(self, client):
        """Given invalid testrail_id, When POST annotation, Then 404 returned."""

    def test_create_annotation_invalid_criterion_index(self, client):
        """Given criterion_index out of bounds, When POST annotation, Then 422 returned."""

    def test_create_annotation_run_in_progress(self, client):
        """Given run with status running, When POST annotation, Then 400 returned."""

    def test_create_annotation_invalid_verdict(self, client):
        """Given invalid human_verdict value, When POST annotation, Then 422 returned."""

    def test_create_annotation_notes_too_long(self, client):
        """Given notes > 2000 chars, When POST annotation, Then 422 returned."""

    def test_create_annotation_missing_annotator(self, client):
        """Given empty annotator_name, When POST annotation, Then 422 returned."""

    def test_create_annotation_cancelled_run(self, client):
        """Given run with status cancelled, When POST annotation, Then 400 returned."""


class TestGetAnnotations:
    """Given a run with annotations, they can be retrieved."""

    def test_get_all_annotations_for_run(self, client):
        """Given a run with annotations, When GET annotations, Then all returned sorted."""

    def test_get_annotations_filtered_by_scenario(self, client):
        """Given annotations, When GET with testrail_id and iteration, Then filtered."""

    def test_get_annotations_empty(self, client):
        """Given no annotations, When GET, Then empty list returned."""

    def test_get_annotations_run_not_found(self, client):
        """Given nonexistent run_id, When GET annotations, Then 404 returned."""


class TestDeleteAnnotation:
    """Given an existing annotation, it can be deleted."""

    def test_delete_annotation_success(self, client):
        """Given an annotation, When DELETE, Then 200 and annotation is removed."""

    def test_delete_annotation_not_found(self, client):
        """Given nonexistent annotation_id, When DELETE, Then 404 returned."""


class TestAnnotationSummary:
    """Given a run, annotation summary statistics can be computed."""

    def test_summary_with_annotations(self, client):
        """Given a run with mixed annotations, When GET summary, Then correct stats."""

    def test_summary_empty(self, client):
        """Given a run with no annotations, When GET summary, Then zeros returned."""
```

**File:** `webapp/backend/tests/test_state.py` (MODIFY)

Add tests for new `AppState` annotation methods:

```python
class TestAnnotationState:
    """Given the AppState, annotations can be managed."""

    async def test_add_and_get_annotation(self):
    async def test_get_annotations_for_result(self):
    async def test_get_annotations_for_run(self):
    async def test_delete_annotation(self):
    async def test_delete_annotations_for_run(self):
```

---

## Work Stream 2: Frontend Annotation UI

**Owner focus:** Inline annotation controls, popover, visual indicators.

**Dependencies:** Work Stream 1 must complete the API endpoints. However, the UI components can be built in parallel using mocked data, then wired to the real API.

### 2.1 Add TypeScript Types

**File:** `webapp/frontend/src/types/index.ts`

```typescript
// ── Human Annotation Types ──────────────────────────────────

export type HumanVerdict = 'agree' | 'override_pass' | 'override_fail';

export interface Annotation {
  id: string;
  run_id: string;
  testrail_id: number;
  iteration: number;
  criterion_index: number;
  ai_verdict: string;
  human_verdict: HumanVerdict;
  notes: string | null;
  annotator_name: string;
  created_at: string;
  updated_at: string;
}

export interface AnnotationSummary {
  total_annotations: number;
  total_criteria: number;
  agreements: number;
  overrides: number;
  override_to_pass: number;
  override_to_fail: number;
  annotation_progress_percent: number;
}

export interface CreateAnnotationRequest {
  testrail_id: number;
  iteration: number;
  criterion_index: number;
  human_verdict: HumanVerdict;
  notes?: string;
  annotator_name: string;
}
```

Update `ScenarioResult` interface:

```typescript
export interface ScenarioResult {
  // ... existing fields ...
  judge_criteria?: string[];
  criteria_verdicts?: string[];
}
```

Update `TestRun` interface:

```typescript
export interface TestRun {
  // ... existing fields ...
  total_annotations?: number;
  total_criteria?: number;
  agreements?: number;
  overrides?: number;
  annotation_progress_percent?: number;
}
```

### 2.2 Add Annotation API Client

**File:** `webapp/frontend/src/api/client.ts`

Add to existing file:

```typescript
// Annotations API
export const annotationsAPI = {
  create: (runId: string, data: CreateAnnotationRequest) =>
    request<Annotation>(`/runs/${runId}/annotations`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  list: (runId: string, testrailId?: number, iteration?: number) => {
    const params = new URLSearchParams();
    if (testrailId !== undefined) params.set('testrail_id', String(testrailId));
    if (iteration !== undefined) params.set('iteration', String(iteration));
    const qs = params.toString();
    return request<Annotation[]>(`/runs/${runId}/annotations${qs ? `?${qs}` : ''}`);
  },

  delete: (runId: string, annotationId: string) =>
    request<{ message: string }>(`/runs/${runId}/annotations/${annotationId}`, {
      method: 'DELETE',
    }),

  summary: (runId: string) =>
    request<AnnotationSummary>(`/runs/${runId}/annotations/summary`),
};
```

### 2.3 Annotation Popover Component

**File:** `webapp/frontend/src/components/AnnotationPopover.tsx` (NEW)

A popover component that renders when the user clicks the annotation button next to a criterion.

**Props:**

```typescript
interface AnnotationPopoverProps {
  runId: string;
  testrailId: number;
  iteration: number;
  criterionIndex: number;
  criterionText: string;
  aiVerdict: string;                        // "pass" | "fail" | "needs_review"
  existingAnnotation: Annotation | null;
  onSave: (annotation: Annotation) => void;
  onDelete: (annotationId: string) => void;
  onClose: () => void;
}
```

**Behavior:**

- Renders a floating popover positioned relative to the annotation button (use CSS `absolute` positioning or a portal).
- Shows AI verdict as a read-only badge.
- Three radio buttons: Agree, Override to Pass, Override to Fail.
- Textarea for notes (optional, max 2000 chars with character counter).
- Input for annotator name, pre-filled from `localStorage` key `agentlens_annotator_name`.
- Save button (uses `btn-primary`), Cancel button (uses `btn-ghost`).
- If existing annotation: pre-fills all fields, shows "Remove Annotation" link (uses `btn-danger` style text link).
- Remove triggers confirmation dialog before calling DELETE API.
- On save, persists annotator name to `localStorage`.
- Shows inline error on API failure: "Failed to save annotation. Please try again."
- Close on Escape key press.

**Dark mode classes (from CLAUDE.md design system):**

- Popover container: `bg-white/85 dark:bg-surface-800/85 backdrop-blur-sm rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft`
- Section label: `text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400`
- Text input: `px-2.5 py-1.5 text-sm rounded-lg border border-surface-200 dark:border-surface-600 bg-surface-50/50 dark:bg-surface-900/50 text-surface-900 dark:text-surface-100 placeholder:text-surface-400 dark:placeholder:text-surface-500 focus:ring-2 focus:ring-primary-500/30 focus:border-primary-400 transition-colors`
- Radio buttons: custom-styled with primary palette active state, surface palette inactive.

### 2.4 Criterion Verdict Row Component

**File:** `webapp/frontend/src/components/CriterionVerdictRow.tsx` (NEW)

Renders a single criterion with its verdict badge and annotation indicator.

**Props:**

```typescript
interface CriterionVerdictRowProps {
  runId: string;
  testrailId: number;
  iteration: number;
  criterionIndex: number;
  criterionText: string;
  aiVerdict: string;
  annotation: Annotation | null;
  isRunCompleted: boolean;
  annotationEnabled: boolean;
  onAnnotationChange: (annotation: Annotation | null) => void;
}
```

**Rendering logic:**

1. **AI verdict badge:** Green `badge-success` for pass, red `badge-danger` for fail, amber `badge-warning` for needs_review.
2. **No annotation:** Only AI badge shown. Pencil icon button (from `lucide-react: Pencil`) on the right. Muted gray (`text-surface-400 dark:text-surface-500`).
3. **`agree` annotation:** AI badge unchanged. Small checkmark icon with "Verified" micro-badge (`text-xs text-surface-500 dark:text-surface-400 bg-surface-100 dark:bg-surface-800 rounded px-1.5 py-0.5`). Pencil icon shows as filled/solid (using `PencilLine` from lucide).
4. **`override_pass` annotation:** Original AI badge gets `line-through` styling. New green "Pass (Human)" badge appears. Blue left-border accent (`border-l-2 border-primary-400 dark:border-primary-500`).
5. **`override_fail` annotation:** Original AI badge gets `line-through` styling. New red "Fail (Human)" badge appears. Blue left-border accent.
6. **Run not completed or error/skipped scenario:** No annotation button visible.
7. **Error/skipped scenario:** Tooltip: "Annotation not available -- scenario did not complete evaluation" (US-26).
8. **Empty judge_criteria:** Message: "Per-criterion annotation not available -- judge reasoning could not be parsed into individual criteria" (US-28).

Clicking the pencil icon opens `AnnotationPopover`.

### 2.5 Integrate into RunDetail Page

**File:** `webapp/frontend/src/pages/RunDetail.tsx`

The current RunDetail page renders an iframe with the HTML viewer. For the annotation feature, we need to either:

**Option A (Recommended):** Add an annotation overlay/panel alongside the iframe. When `HUMAN_ANNOTATION_ENABLED` is true and the run is completed, render a split view or sidebar with scenario results and criterion verdicts using native React components (not iframe content). The iframe HTML viewer remains for the read-only dashboard, but annotations are handled in the React layer.

**Implementation:**

- Fetch annotations on page load: `annotationsAPI.list(runId)` and store in component state as a `Map<string, Annotation>` keyed by `{testrailId}_{iteration}_{criterionIndex}`.
- Add a tab or toggle: "Dashboard" (iframe) vs "Annotate" (React criterion list).
- The "Annotate" view lists all scenario results with expandable sections showing `CriterionVerdictRow` for each criterion.
- Optimistic updates: when saving an annotation, update local state immediately, then confirm with API response.
- Error handling: revert optimistic update on failure, show toast.

**State management:**

```typescript
const [annotations, setAnnotations] = useState<Map<string, Annotation>>(new Map());
const [annotationSummary, setAnnotationSummary] = useState<AnnotationSummary | null>(null);

// On mount (when run is completed and flag enabled):
useEffect(() => {
  if (FEATURE_FLAGS.HUMAN_ANNOTATION_ENABLED && runDetail?.run.status === 'completed') {
    annotationsAPI.list(runId).then(list => {
      const map = new Map<string, Annotation>();
      list.forEach(a => map.set(`${a.testrail_id}_${a.iteration}_${a.criterion_index}`, a));
      setAnnotations(map);
    });
    annotationsAPI.summary(runId).then(setAnnotationSummary);
  }
}, [runId, runDetail?.run.status]);
```

### 2.6 Annotator Name Persistence (US-10)

Handled inside `AnnotationPopover.tsx`:

```typescript
const ANNOTATOR_NAME_KEY = 'agentlens_annotator_name';

// On mount:
const [annotatorName, setAnnotatorName] = useState(() => {
  try { return localStorage.getItem(ANNOTATOR_NAME_KEY) || ''; }
  catch { return ''; }
});

// On save:
try { localStorage.setItem(ANNOTATOR_NAME_KEY, annotatorName); }
catch { /* graceful degradation */ }
```

---

## Work Stream 3: Filtering, Navigation & Summary

**Owner focus:** Filter controls, progress bar, agreement stats.

**Dependencies:** Work Stream 1 (API summary endpoint), Work Stream 2 (annotations state in RunDetail). Can be built with mocked data initially.

### 3.1 Annotation Filter Controls

**File:** `webapp/frontend/src/components/AnnotationFilters.tsx` (NEW)

A segmented control/dropdown for filtering scenario results.

**Props:**

```typescript
interface AnnotationFiltersProps {
  annotationFilter: 'all' | 'unannotated' | 'annotated' | 'overridden';
  onAnnotationFilterChange: (value: 'all' | 'unannotated' | 'annotated' | 'overridden') => void;
  verdictFilter: 'all' | 'needs_review';
  onVerdictFilterChange: (value: 'all' | 'needs_review') => void;
}
```

**Design:**

- Segmented button group with 4 options: All | Unannotated | Annotated | Overridden.
- Separate toggle/checkbox: "Needs Review Only" filter.
- Both filters combine (AND logic).
- Uses design system: active segment uses `bg-primary-50 dark:bg-primary-950/50 text-primary-600 dark:text-primary-300 border-primary-300 dark:border-primary-700`, inactive uses `text-surface-500 dark:text-surface-400`.
- Only visible when `HUMAN_ANNOTATION_ENABLED` is true.

### 3.2 Filter Logic in RunDetail

**File:** `webapp/frontend/src/pages/RunDetail.tsx`

Add filter state:

```typescript
const [annotationFilter, setAnnotationFilter] = useState<'all' | 'unannotated' | 'annotated' | 'overridden'>('all');
const [verdictFilter, setVerdictFilter] = useState<'all' | 'needs_review'>('all');
```

Add filtering function:

```typescript
function filterResults(
  results: ScenarioResult[],
  annotations: Map<string, Annotation>,
  annotationFilter: string,
  verdictFilter: string,
): ScenarioResult[] {
  return results.filter(r => {
    const criteria = r.judge_criteria || [];
    const criteriaCount = criteria.length;

    // Count annotations for this scenario
    let annotatedCount = 0;
    let hasOverride = false;
    let hasNeedsReview = false;
    for (let i = 0; i < criteriaCount; i++) {
      const key = `${r.testrail_id}_${r.iteration}_${i}`;
      const ann = annotations.get(key);
      if (ann) {
        annotatedCount++;
        if (ann.human_verdict === 'override_pass' || ann.human_verdict === 'override_fail') {
          hasOverride = true;
        }
      }
      if ((r.criteria_verdicts || [])[i] === 'needs_review') {
        hasNeedsReview = true;
      }
    }

    // Annotation filter
    if (annotationFilter === 'unannotated' && annotatedCount >= criteriaCount) return false;
    if (annotationFilter === 'annotated' && annotatedCount < criteriaCount) return false;
    if (annotationFilter === 'overridden' && !hasOverride) return false;

    // Verdict filter
    if (verdictFilter === 'needs_review' && !hasNeedsReview) return false;

    return true;
  });
}
```

### 3.3 Annotation Progress Bar Component

**File:** `webapp/frontend/src/components/AnnotationProgressBar.tsx` (NEW)

**Props:**

```typescript
interface AnnotationProgressBarProps {
  summary: AnnotationSummary;
}
```

**Design:**

- Full-width bar with animated fill.
- Text: "{annotated} / {total} criteria annotated -- {percent}%"
- Below bar: "Agreed: {N}" (green text) and "Overridden: {N}" (primary text).
- 0%: "No annotations yet -- click any criterion verdict to start" (muted text).
- 100%: Green checkmark with "All criteria annotated".
- Progress bar colors: `bg-primary-500 dark:bg-primary-400` for fill, `bg-surface-200 dark:bg-surface-700` for track.
- Only rendered when `HUMAN_ANNOTATION_ENABLED` is true.

### 3.4 Annotation Agreement Summary Component

**File:** `webapp/frontend/src/components/AnnotationAgreementSummary.tsx` (NEW)

**Props:**

```typescript
interface AnnotationAgreementSummaryProps {
  summary: AnnotationSummary;
}
```

**Design:**

- Card with: Agreement Rate percentage (large text), Override breakdown (X to Pass, Y to Fail).
- Visual: mini horizontal bar showing agree vs override proportions.
- No annotations: "No annotations yet" with call-to-action text.
- Strictness hint: If all overrides are to Pass, show "Judge may be too strict". If all to Fail, show "Judge may be too lenient". Uses `text-xs text-surface-500 dark:text-surface-400`.
- Card style: `bg-white/85 dark:bg-surface-800/85 backdrop-blur-sm rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft p-4`.

### 3.5 Per-Scenario Annotation Status Column (US-16)

**File:** `webapp/frontend/src/pages/RunDetail.tsx` (in the Annotate view)

In the scenario results table:

- Add "Annotation" column showing fraction (e.g., "2/3").
- Color coding: green (`text-success-600 dark:text-success-400`) when fully annotated, amber (`text-warning-600 dark:text-warning-400`) when partial, gray (`text-surface-400 dark:text-surface-500`) when unannotated.

### 3.6 Empty State for Filters

When no results match the active filter:

```html
<div class="text-center py-12">
  <p class="text-surface-500 dark:text-surface-400">No results match this filter</p>
</div>
```

---

## Work Stream 4: Export & Persistence

**Owner focus:** CSV export with annotation columns, HTML export annotations, page refresh persistence.

**Dependencies:** Work Stream 1 (annotation data model and state methods).

### 4.1 CSV Export with Annotations (US-22)

**File:** `webapp/backend/app/api/runs.py`

Modify `export_test_run_csv()`:

- When `HUMAN_ANNOTATION_ENABLED` is true (check a config constant), expand CSV to **one row per criterion** (not per scenario).
- Add columns: "Criterion", "AI Verdict", "Human Verdict", "Annotation Notes", "Annotator", "Annotated At".
- When annotation feature is off, export the original per-scenario format (backward compatible).

```python
@router.get("/{run_id}/export/csv")
async def export_test_run_csv(run_id: str):
    test_run = await app_state.get_run(run_id)
    # ... existing validation ...

    annotations_map = {}
    if HUMAN_ANNOTATION_ENABLED:
        annotations = await app_state.get_annotations_for_run(run_id)
        for a in annotations:
            key = f"{a.testrail_id}_{a.iteration}_{a.criterion_index}"
            annotations_map[key] = a

    output = io.StringIO()
    writer = csv.writer(output)

    if HUMAN_ANNOTATION_ENABLED:
        headers = [
            "Scenario ID", "Iteration", "Scenario Name", "Status", "Prompt",
            "Criterion Index", "Criterion", "AI Verdict", "Human Verdict",
            "Annotation Notes", "Annotator", "Annotated At",
            "Tools Called", "Tool Errors", "Judge Reasoning",
            "Factual Grounding Status", "E2E Latency (ms)",
        ]
        writer.writerow(headers)

        for result in sorted(test_run.results.values(), key=lambda r: (r.testrail_id, r.iteration)):
            criteria = result.judge_criteria or []
            verdicts = result.criteria_verdicts or []
            if not criteria:
                # No criteria — write one row with empty criterion columns
                _write_csv_row(writer, result, test_run, None, None, None)
            else:
                for idx, criterion in enumerate(criteria):
                    ai_verdict = verdicts[idx] if idx < len(verdicts) else ""
                    ann_key = f"{result.testrail_id}_{result.iteration}_{idx}"
                    ann = annotations_map.get(ann_key)
                    _write_csv_row(writer, result, test_run, idx, criterion, ai_verdict, ann)
    else:
        # Original format (backward compatible)
        # ... existing code ...
```

### 4.2 HTML Export with Annotations (US-23) — P1 Stub

The HTML export is generated by `src/test_helpers/html_viewer.py` and stored in `test_run.html_export`. Full annotation integration in the HTML viewer is complex (P2). For P1:

**File:** `webapp/backend/app/services/test_executor.py`

When generating the HTML export (in `_generate_html_export`), if `HUMAN_ANNOTATION_ENABLED`, include annotation data as a JSON blob embedded in the HTML. The HTML viewer can render it statically.

This is a stretch goal for P1 — the primary export path is CSV.

### 4.3 Annotations Survive Page Refresh (US-20)

This is inherently handled by the architecture:

- Annotations are stored server-side in `AppState` (in-memory).
- On page load, the frontend fetches annotations via `GET /api/runs/{run_id}/annotations`.
- Page refresh triggers a re-fetch, restoring all annotations.

**No additional work needed** beyond the fetch-on-mount logic in Work Stream 2 (section 2.5).

**Documented limitation:** Server restart loses all in-memory state (annotations and runs). This is a known limitation of the in-memory architecture, tracked for future SQLite migration.

### 4.4 Tests for Export

**File:** `webapp/backend/tests/test_annotations.py` (append)

```python
class TestCSVExportWithAnnotations:
    """Given a run with annotations, CSV export includes annotation columns."""

    def test_csv_export_with_annotations_enabled(self, client):
        """Given annotations exist and flag on, When export CSV, Then annotation columns present."""

    def test_csv_export_one_row_per_criterion(self, client):
        """Given a scenario with 3 criteria, When export CSV, Then 3 rows for that scenario."""

    def test_csv_export_unannotated_criteria(self, client):
        """Given unannotated criteria, When export CSV, Then human verdict columns empty."""

    def test_csv_export_flag_off(self, client):
        """Given flag off, When export CSV, Then original format with no annotation columns."""
```

---

## Work Stream 5: Feature Flag & Integration

**Owner focus:** Feature flag wiring, integration testing, edge cases.

**Dependencies:** All other work streams must be substantially complete.

### 5.1 Feature Flag

**File:** `webapp/frontend/src/featureFlags.ts`

```typescript
export const FEATURE_FLAGS = {
  // ... existing flags ...
  /** Human Annotation: domain expert review of AI judge verdicts */
  HUMAN_ANNOTATION_ENABLED: false,
} as const;
```

### 5.2 Backend Feature Flag Constant

**File:** `webapp/backend/app/core/config.py` (or a new `webapp/backend/app/core/feature_flags.py`)

```python
# Feature flags — mirrors frontend featureFlags.ts
HUMAN_ANNOTATION_ENABLED = False
```

The annotation router checks this flag and returns 403 when disabled. Alternatively, the router is always registered but individual endpoints check the flag.

**Recommended approach:** Always register the router. Each endpoint checks `HUMAN_ANNOTATION_ENABLED` and raises `HTTPException(status_code=403, detail="Human Annotation feature is not enabled")` when off. This is simpler than conditional router registration and makes testing easier.

### 5.3 Frontend Feature Flag Gating

Gate all annotation UI behind the flag:

**Files to gate:**

- `RunDetail.tsx` — Annotation tab/view, progress bar, summary, filters
- `CriterionVerdictRow.tsx` — Annotation button visibility
- `AnnotationFilters.tsx` — Filter controls visibility
- `AnnotationProgressBar.tsx` — Progress bar visibility
- `AnnotationAgreementSummary.tsx` — Summary visibility

Pattern:

```tsx
import { FEATURE_FLAGS } from '../featureFlags';

// In render:
{FEATURE_FLAGS.HUMAN_ANNOTATION_ENABLED && (
  <AnnotationProgressBar summary={annotationSummary} />
)}
```

Per US-01: When the flag is off, no annotation controls are visible and **no "Coming Soon" placeholder** is shown (annotations are a per-criterion enhancement, not a standalone section).

### 5.4 Edge Cases (US-26, US-28)

**US-26: Error/Skipped Scenarios** — Handled in `CriterionVerdictRow.tsx`:

- Check `result.status`: if `'error'` or `'skipped'`, do not render annotation buttons.
- Show tooltip: "Annotation not available -- scenario did not complete evaluation."

**US-28: No Criteria in Judge Reasoning** — Handled in the scenario expand view:

- If `result.judge_criteria` is empty or undefined, show message: "Per-criterion annotation not available -- judge reasoning could not be parsed into individual criteria."
- No annotation controls rendered.

### 5.5 Delete Run Cleanup

**File:** `webapp/backend/app/api/runs.py`

When a run is deleted (`delete_test_run`), also delete its annotations:

```python
@router.delete("/{run_id}")
async def delete_test_run(run_id: str):
    # ... existing validation ...
    await app_state.delete_annotations_for_run(run_id)
    await app_state.delete_run(run_id)
    return {"message": "Test run deleted"}
```

### 5.6 Integration Tests

**File:** `webapp/backend/tests/test_annotations.py` (append)

```python
class TestAnnotationIntegration:
    """End-to-end annotation workflow tests."""

    def test_full_annotation_lifecycle(self, client):
        """Given a completed run, When create, read, update, delete annotation, Then lifecycle works."""

    def test_annotation_summary_updates_after_crud(self, client):
        """Given CRUD operations on annotations, When summary fetched, Then counts are correct."""

    def test_delete_run_cascades_annotations(self, client):
        """Given a run with annotations, When run deleted, Then annotations also deleted."""

    def test_annotation_flag_off_returns_403(self, client):
        """Given HUMAN_ANNOTATION_ENABLED=False, When POST annotation, Then 403 returned."""
```

---

## File Inventory

### New Files

| File | Work Stream |
|------|------------|
| `webapp/backend/app/schemas/annotations.py` | WS1 |
| `webapp/backend/app/api/annotations.py` | WS1 |
| `webapp/backend/tests/test_annotations.py` | WS1, WS4, WS5 |
| `webapp/frontend/src/components/AnnotationPopover.tsx` | WS2 |
| `webapp/frontend/src/components/CriterionVerdictRow.tsx` | WS2 |
| `webapp/frontend/src/components/AnnotationFilters.tsx` | WS3 |
| `webapp/frontend/src/components/AnnotationProgressBar.tsx` | WS3 |
| `webapp/frontend/src/components/AnnotationAgreementSummary.tsx` | WS3 |

### Modified Files

| File | Work Stream | Changes |
|------|------------|---------|
| `webapp/backend/app/core/state.py` | WS1 | Add `Annotation` dataclass, extend `ScenarioResult`, extend `AppState` |
| `webapp/backend/app/schemas/runs.py` | WS1 | Add criteria fields to `ScenarioResultResponse`, annotation summary to `TestRunResponse` |
| `webapp/backend/app/api/runs.py` | WS1, WS4 | Update `_result_to_response`, update `_run_to_response`, modify CSV export |
| `webapp/backend/app/main.py` | WS1 | Register annotations router |
| `webapp/backend/app/services/test_executor.py` | WS1 | Pass structured criteria to `ScenarioResult` |
| `webapp/backend/tests/test_state.py` | WS1 | Add annotation state tests |
| `webapp/frontend/src/types/index.ts` | WS2 | Add annotation types, extend `ScenarioResult` and `TestRun` |
| `webapp/frontend/src/api/client.ts` | WS2 | Add `annotationsAPI` |
| `webapp/frontend/src/pages/RunDetail.tsx` | WS2, WS3 | Add Annotate view, filters, progress, summary |
| `webapp/frontend/src/featureFlags.ts` | WS5 | Add `HUMAN_ANNOTATION_ENABLED` |

---

## Dependency Graph

```
WS1 (Backend Foundation)
 ├── WS2 (Frontend UI)        — needs API endpoints
 ├── WS3 (Filters & Summary)  — needs API summary endpoint + WS2 annotation state
 └── WS4 (Export)              — needs annotation state methods

WS5 (Feature Flag & Integration) — needs WS1-4 substantially complete
```

**Parallelism:** WS2, WS3, and WS4 can start in parallel with WS1 using mocked data. WS5 integrates everything at the end.

**Suggested execution order:**
1. WS1 starts immediately (prerequisite + foundation)
2. WS2 + WS3 + WS4 start in parallel after WS1 delivers the data model (1.1-1.4)
3. WS5 starts after WS1-4 are code-complete

---

## Design Decisions

1. **One row per criterion in CSV export** (not semicolon-delimited) — for maximum clarity and spreadsheet usability.
2. **Upsert semantics** for create annotation — simplifies the API; POST the same criterion twice updates it.
3. **Always register the annotation router** — endpoints return 403 when flag is off, rather than conditionally omitting the router. Easier to test.
4. **Annotation view as a React tab** in RunDetail, not embedded in the iframe — the iframe HTML viewer is static HTML; annotations require interactive React components with API calls.
5. **Optimistic updates** for annotation saves — update local state immediately, revert on API failure. This keeps the UI responsive (US-30).
6. **`localStorage` for annotator name** — simple, works across sessions, graceful degradation if unavailable.
7. **No "Coming Soon" placeholder** when flag is off — per US-01, annotations are a per-criterion enhancement, not a standalone section.
