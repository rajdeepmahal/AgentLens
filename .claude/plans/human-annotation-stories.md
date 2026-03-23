# Human Annotation Feature — User Stories

## Overview

The Human Annotation feature allows domain experts to review AI judge verdicts on individual criteria and override them with human decisions. Annotations are stored server-side, displayed inline with results, tracked for completion status, and included in exports. The entire feature is gated behind the `HUMAN_ANNOTATION_ENABLED` feature flag.

**Terminology:**
- **AI verdict**: The original Pass/Fail/Needs Review verdict produced by the LLM judge for a criterion
- **Human verdict**: The domain expert's override decision (Agree, Override to Pass, Override to Fail)
- **Annotation**: A human verdict plus optional notes, annotator name, and timestamp
- **Scenario result**: One row in a test run (a single prompt evaluated against all its criteria)
- **Criterion verdict**: The Pass/Fail/Needs Review status for one specific judge criterion within a scenario result

---

## Epic 1: Feature Flag & Infrastructure

### US-01: Feature Flag Gating

**As a** product owner
**I want to** gate the entire Human Annotation feature behind a `HUMAN_ANNOTATION_ENABLED` feature flag
**So that** we can develop and test the feature without exposing it to users until it is ready

**Acceptance Criteria:**
- Given the feature flag file `featureFlags.ts`, When the flag `HUMAN_ANNOTATION_ENABLED` is added, Then it defaults to `false`
- Given `HUMAN_ANNOTATION_ENABLED` is `false`, When a user views the Run Detail page, Then no annotation controls are visible and no "Coming Soon" placeholder is shown for annotation (annotations are a per-criterion enhancement, not a standalone section)
- Given `HUMAN_ANNOTATION_ENABLED` is `true`, When a user views a completed run's results, Then annotation controls appear inline next to each criterion verdict
- Given `HUMAN_ANNOTATION_ENABLED` is `false`, When the annotation API endpoints are called directly, Then they return 404 (endpoints are not registered when flag is off) OR 403 with a message "Human Annotation feature is not enabled"

---

## Epic 2: Backend — Annotation Data Model & API

### US-02: Annotation Data Model

**As a** backend developer
**I want to** define an in-memory data model for human annotations
**So that** annotations can be stored, retrieved, and associated with specific criterion verdicts within scenario results

**Acceptance Criteria:**
- Given the `state.py` module, When the `Annotation` dataclass is defined, Then it contains: `id` (UUID), `run_id`, `scenario_result_id` (testrail_id + iteration), `criterion_index` (which criterion in the list), `ai_verdict` (original Pass/Fail/Needs Review), `human_verdict` (agree/override_pass/override_fail), `notes` (optional string, max 2000 chars), `annotator_name` (string, max 100 chars), `created_at` (datetime), `updated_at` (datetime)
- Given a `ScenarioResult`, When annotations are stored, Then they are keyed by `{run_id}_{testrail_id}_{iteration}_{criterion_index}` for O(1) lookup
- Given the `AppState` class, When annotation methods are added, Then the following async methods exist: `add_annotation`, `get_annotation`, `get_annotations_for_result`, `get_annotations_for_run`, `update_annotation`, `delete_annotation`
- Given the `TestRun` dataclass, When annotation summary fields are added, Then it includes: `total_annotations` (int), `agreements` (int), `overrides` (int)

### US-03: Create/Update Annotation API

**As a** domain expert
**I want to** submit a human verdict for a specific criterion in a scenario result via API
**So that** my annotation is persisted and retrievable

**Acceptance Criteria:**
- Given a completed test run with results, When I POST to `/api/runs/{run_id}/annotations` with body `{ "testrail_id": 123, "iteration": 1, "criterion_index": 0, "human_verdict": "override_pass", "notes": "Agent was correct despite judge uncertainty", "annotator_name": "Jane" }`, Then a new annotation is created and returned with HTTP 201
- Given the same criterion already has an annotation, When I POST again with different values, Then the existing annotation is updated (upsert behavior) and returned with HTTP 200
- Given the run_id does not exist, When I POST an annotation, Then HTTP 404 is returned with message "Test run not found"
- Given the testrail_id/iteration combination does not exist in the run, When I POST, Then HTTP 404 is returned with message "Scenario result not found"
- Given the criterion_index is out of bounds (no such criterion in the judge reasoning), When I POST, Then HTTP 422 is returned with message "Invalid criterion index"
- Given `human_verdict` is not one of `agree`, `override_pass`, `override_fail`, When I POST, Then HTTP 422 is returned
- Given the run is still in `running` or `pending` status, When I POST an annotation, Then HTTP 400 is returned with message "Cannot annotate a run that is still in progress"
- Given `notes` exceeds 2000 characters, When I POST, Then HTTP 422 is returned with a validation error
- Given `annotator_name` is empty or missing, When I POST, Then HTTP 422 is returned with message "Annotator name is required"

### US-04: Retrieve Annotations API

**As a** frontend client
**I want to** fetch all annotations for a test run or a specific scenario result
**So that** I can display annotation status inline with results

**Acceptance Criteria:**
- Given a run with annotations, When I GET `/api/runs/{run_id}/annotations`, Then all annotations for that run are returned as a list, sorted by testrail_id, iteration, criterion_index
- Given a run with annotations, When I GET `/api/runs/{run_id}/annotations?testrail_id=123&iteration=1`, Then only annotations for that specific scenario result are returned
- Given a run with no annotations, When I GET `/api/runs/{run_id}/annotations`, Then an empty list is returned with HTTP 200
- Given the run does not exist, When I GET annotations, Then HTTP 404 is returned

### US-05: Delete Annotation API

**As a** domain expert
**I want to** remove a previously submitted annotation
**So that** I can undo an accidental or incorrect annotation and revert to the AI-only verdict

**Acceptance Criteria:**
- Given an existing annotation, When I DELETE `/api/runs/{run_id}/annotations/{annotation_id}`, Then the annotation is removed and HTTP 200 is returned
- Given the annotation does not exist, When I DELETE, Then HTTP 404 is returned
- Given the annotation is deleted, When the run summary is recalculated, Then `total_annotations`, `agreements`, and `overrides` counts are decremented accordingly

### US-06: Annotation Summary in Run Response

**As a** frontend client
**I want to** see annotation summary statistics in the test run response
**So that** I can display progress and agreement metrics without fetching all annotations individually

**Acceptance Criteria:**
- Given a run with annotations, When I GET `/api/runs/{run_id}`, Then the `TestRunResponse` includes: `total_annotations`, `total_criteria` (sum of criteria across all scenarios), `agreements` (count where human_verdict is "agree"), `overrides` (count where human_verdict is "override_pass" or "override_fail"), `annotation_progress_percent` (total_annotations / total_criteria * 100, rounded to 1 decimal)
- Given a run with no annotations, When I GET the run, Then `total_annotations` is 0, `agreements` is 0, `overrides` is 0, `annotation_progress_percent` is 0.0
- Given `HUMAN_ANNOTATION_ENABLED` is `false`, When I GET the run, Then annotation summary fields are omitted from the response (or always zero)

---

## Epic 3: Frontend — Inline Annotation UI

### US-07: Annotation Controls on Criterion Verdicts

**As a** domain expert viewing a completed test run
**I want to** see an annotation control next to each criterion verdict (Pass/Fail/Needs Review) in the HTML results viewer
**So that** I can quickly annotate individual criteria without leaving the results page

**Acceptance Criteria:**
- Given `HUMAN_ANNOTATION_ENABLED` is `true` and a completed run is displayed, When I view the expanded scenario results, Then each criterion row shows a small annotation button (e.g., a pencil icon) to the right of the verdict badge
- Given I click the annotation button on a criterion, When the annotation popover opens, Then I see: the AI verdict (read-only), three radio buttons (Agree / Override to Pass / Override to Fail), a text area for notes (optional, placeholder: "Why are you overriding this verdict?"), an annotator name input (pre-filled from localStorage if previously entered), and Save/Cancel buttons
- Given the criterion already has an annotation, When I view it, Then the annotation button shows a filled state (e.g., solid icon or colored dot) indicating it has been annotated
- Given the criterion has an annotation with `human_verdict: agree`, When I view it, Then a small checkmark icon appears next to the verdict badge in a muted style
- Given the criterion has an annotation with `human_verdict: override_pass` or `override_fail`, When I view it, Then the verdict badge changes to show the human override (e.g., strikethrough on original + new verdict badge) with a distinct visual treatment (e.g., blue border or "Human" label)
- Given I am viewing a run that is still running, When I look at criterion rows, Then annotation buttons are not visible

### US-08: Annotation Popover Interaction

**As a** domain expert
**I want to** submit, edit, and delete annotations from an inline popover
**So that** the annotation workflow is fast and does not require page navigation

**Acceptance Criteria:**
- Given the annotation popover is open, When I select a verdict and click Save, Then the annotation is submitted to the API, the popover closes, and the criterion row updates to reflect the annotation
- Given the annotation popover is open, When I click Cancel or press Escape, Then the popover closes without saving
- Given an existing annotation, When I click the annotation button, Then the popover opens pre-filled with the existing verdict, notes, and annotator name
- Given an existing annotation in the popover, When I click a "Remove Annotation" link, Then a confirmation appears ("Remove this annotation? The criterion will revert to the AI verdict only."), and on confirm the annotation is deleted via API
- Given the API call fails (network error, 500), When saving an annotation, Then a toast/inline error appears: "Failed to save annotation. Please try again." and the popover remains open with the user's input preserved
- Given the annotator name input, When I type a name and save, Then the name is persisted to `localStorage` under key `agentlens_annotator_name` so future annotations auto-fill it
- Given the notes field, When I type more than 2000 characters, Then the field shows a character counter and the Save button is disabled with a validation message

### US-09: Annotation Visual Indicators

**As a** domain expert scanning results
**I want to** quickly distinguish annotated criteria from unannotated ones at a glance
**So that** I can see my progress and focus on remaining items

**Acceptance Criteria:**
- Given a criterion with no annotation, When I view the results, Then only the AI verdict badge is shown (Pass = green, Fail = red, Needs Review = amber) with no additional indicators
- Given a criterion with `human_verdict: agree`, When I view the results, Then a small "Human Agreed" indicator appears (e.g., a subtle checkmark or "Verified" micro-badge in muted colors) without changing the verdict badge itself
- Given a criterion with `human_verdict: override_pass`, When I view the results, Then the original verdict badge gets a strikethrough style and a new green "Pass (Human)" badge appears next to it
- Given a criterion with `human_verdict: override_fail`, When I view the results, Then the original verdict badge gets a strikethrough style and a new red "Fail (Human)" badge appears next to it
- Given all criteria in a scenario have been annotated, When I view the scenario row in the summary table, Then a "Fully Annotated" indicator appears on that row
- Given dark mode is active, When annotations are displayed, Then all annotation visual elements have proper `dark:` variants following the design system

### US-10: Annotator Name Persistence

**As a** domain expert who annotates frequently
**I want to** have my name auto-filled in the annotator field
**So that** I do not have to type it every time

**Acceptance Criteria:**
- Given I have never annotated before, When I open the annotation popover, Then the annotator name field is empty with placeholder "Your name"
- Given I save an annotation with name "Jane", When I open another annotation popover (same or different session), Then the name field is pre-filled with "Jane" from `localStorage`
- Given the annotator name is pre-filled, When I change it to "John" and save, Then future popovers show "John"
- Given `localStorage` is cleared or unavailable, When I open the popover, Then the field is empty and the feature degrades gracefully (no errors)

---

## Epic 4: Filtering & Navigation

### US-11: Filter Results by Annotation Status

**As a** domain expert
**I want to** filter scenario results by annotation status (All / Unannotated / Annotated / Overridden)
**So that** I can focus on items that still need review

**Acceptance Criteria:**
- Given `HUMAN_ANNOTATION_ENABLED` is `true` and a completed run is displayed, When I view the results page, Then a filter dropdown or segmented control appears with options: All, Unannotated, Annotated, Overridden
- Given "Unannotated" is selected, When the filter is applied, Then only scenarios with at least one unannotated criterion are shown
- Given "Annotated" is selected, When the filter is applied, Then only scenarios where all criteria have been annotated are shown
- Given "Overridden" is selected, When the filter is applied, Then only scenarios with at least one override (override_pass or override_fail) are shown
- Given no results match the current filter, When the filter is applied, Then an empty state message appears: "No results match this filter"
- Given `HUMAN_ANNOTATION_ENABLED` is `false`, When I view the results page, Then the annotation filter is not visible

### US-12: Filter by AI Verdict for Annotation

**As a** domain expert
**I want to** filter results to show only "Needs Review" verdicts
**So that** I can prioritize annotating the most uncertain AI judgments first

**Acceptance Criteria:**
- Given a completed run with mixed verdicts, When I select a "Needs Review Only" filter, Then only scenarios containing at least one criterion with AI verdict "Needs Review" are shown
- Given the "Needs Review Only" filter is active and all "Needs Review" criteria have been annotated, When the user clears the filter, Then all results are shown again
- Given the "Needs Review Only" filter is combined with the annotation status filter, When both are applied, Then only scenarios matching BOTH filters are shown (e.g., Needs Review AND Unannotated)

### US-13: Navigate Between Unannotated Criteria

**As a** domain expert working through a large set of results
**I want to** navigate to the next unannotated criterion with keyboard shortcuts or a "Next" button
**So that** I can annotate efficiently without scrolling and searching

**Acceptance Criteria:**
- Given there are unannotated criteria remaining, When I click "Next Unannotated" (or press a keyboard shortcut like `N`), Then the view scrolls to and highlights the next unannotated criterion
- Given I am on the last unannotated criterion, When I click "Next Unannotated", Then a message appears: "All criteria have been annotated" or the button becomes disabled
- Given I save an annotation, When the popover closes, Then the view auto-advances to the next unannotated criterion if one exists
- Given no criteria are unannotated (all annotated), When the page loads, Then the "Next Unannotated" button is disabled with tooltip "All criteria annotated"

---

## Epic 5: Annotation Progress & Summary Dashboard

### US-14: Annotation Progress Bar

**As a** domain expert
**I want to** see a progress bar showing how many criteria have been annotated out of the total
**So that** I can track my annotation progress for the current run

**Acceptance Criteria:**
- Given `HUMAN_ANNOTATION_ENABLED` is `true` and a completed run is displayed, When I view the run detail page, Then an annotation progress section appears showing: a progress bar (e.g., "24 / 48 criteria annotated — 50%"), counts for Agreed vs Overridden
- Given zero annotations exist, When I view the progress section, Then the progress bar shows 0% with text "No annotations yet — click any criterion verdict to start"
- Given all criteria are annotated, When I view the progress section, Then the progress bar shows 100% with a completion indicator (e.g., checkmark)
- Given `HUMAN_ANNOTATION_ENABLED` is `false`, When I view the run detail page, Then no annotation progress section is visible

### US-15: Annotation Agreement Summary

**As a** team lead
**I want to** see a summary of how often human annotators agreed with the AI judge
**So that** I can assess the AI judge's accuracy and calibrate criteria

**Acceptance Criteria:**
- Given a run with at least one annotation, When I view the annotation summary section, Then I see: Agreement Rate (agreements / total_annotations * 100, e.g., "87% agreement"), Override breakdown (X overridden to Pass, Y overridden to Fail), a mini bar chart or visual showing the distribution
- Given a run with no annotations, When I view the summary section, Then it shows "No annotations yet" with a call-to-action to start annotating
- Given a run where all overrides changed Fail to Pass, When I view the summary, Then the override breakdown shows "5 overridden to Pass, 0 overridden to Fail" suggesting the judge may be too strict
- Given a run where all overrides changed Pass to Fail, When the summary is viewed, Then the override breakdown suggests the judge may be too lenient

### US-16: Per-Scenario Annotation Status in Results Table

**As a** domain expert
**I want to** see annotation status at the scenario level in the results summary table
**So that** I can identify which scenarios still need attention

**Acceptance Criteria:**
- Given the results summary table, When `HUMAN_ANNOTATION_ENABLED` is `true`, Then a new "Annotation" column appears showing: a fraction (e.g., "2/3" meaning 2 of 3 criteria annotated), colored green when fully annotated, amber when partially annotated, gray when unannotated
- Given a scenario where the human verdict differs from the AI verdict, When viewing the results table, Then the status column shows the human-overridden status instead of (or alongside) the AI status, with a visual indicator that it was overridden
- Given `HUMAN_ANNOTATION_ENABLED` is `false`, When viewing the results table, Then no "Annotation" column is visible

---

## Epic 6: Bulk Annotation

### US-17: Bulk Agree with AI Verdicts

**As a** domain expert who has reviewed results and largely agrees with the AI
**I want to** bulk-agree with all AI verdicts for selected scenarios (or all visible scenarios)
**So that** I can quickly mark "Agree" on criteria I am confident about and focus on edge cases

**Acceptance Criteria:**
- Given selected scenario results (via checkboxes), When I click "Bulk Agree", Then a confirmation dialog appears: "Mark all {N} criteria across {M} scenarios as 'Agree with AI'? This will not overwrite existing annotations."
- Given confirmation is accepted, When bulk agree executes, Then annotations with `human_verdict: agree` are created for all unannotated criteria in the selected scenarios, the annotator name is taken from localStorage, and progress updates in real time
- Given some criteria in the selection already have annotations, When bulk agree executes, Then existing annotations are NOT overwritten (only unannotated criteria are affected)
- Given the bulk operation completes, When the UI updates, Then a success toast shows: "Annotated {N} criteria across {M} scenarios"
- Given the bulk operation partially fails (e.g., network error mid-batch), When the error occurs, Then a warning toast shows: "Annotated {X} of {N} criteria. {Y} failed — please retry."

### US-18: Bulk Override Specific Verdict

**As a** domain expert
**I want to** bulk-override all "Needs Review" verdicts to "Pass" or "Fail" for selected scenarios
**So that** I can resolve uncertain verdicts in batches when the pattern is clear

**Acceptance Criteria:**
- Given selected scenario results, When I click "Bulk Override" and choose "Override all Needs Review to Pass", Then a confirmation dialog appears: "Override {N} 'Needs Review' criteria to 'Pass' across {M} scenarios?"
- Given confirmation is accepted, When bulk override executes, Then annotations with `human_verdict: override_pass` are created only for criteria with AI verdict "Needs Review" in the selected scenarios
- Given a notes field in the bulk override dialog, When I enter notes (optional), Then the same notes are applied to all annotations created in this batch
- Given the bulk operation includes criteria that already have annotations, When executing, Then existing annotations ARE overwritten (unlike bulk agree, bulk override is intentionally forceful) with the user's confirmation

### US-19: Bulk Annotation API

**As a** frontend client
**I want to** submit multiple annotations in a single API call
**So that** bulk operations are efficient and atomic

**Acceptance Criteria:**
- Given a batch of annotations, When I POST to `/api/runs/{run_id}/annotations/bulk` with body `{ "annotations": [{ "testrail_id": 1, "iteration": 1, "criterion_index": 0, "human_verdict": "agree" }, ...], "annotator_name": "Jane", "notes": "Bulk reviewed" }`, Then all annotations are created/updated and the response includes the count of created, updated, and failed items
- Given the batch contains more than 500 annotations, When I POST, Then HTTP 422 is returned with message "Batch size exceeds maximum of 500"
- Given one annotation in the batch has invalid data, When I POST, Then the valid annotations are still processed and the response includes error details for the failed items (partial success model)
- Given the run is still in progress, When I POST a bulk annotation, Then HTTP 400 is returned

---

## Epic 7: Persistence & Data Integrity

### US-20: Annotations Survive Page Refresh

**As a** domain expert
**I want to** see my annotations persist after refreshing the page
**So that** I do not lose my work

**Acceptance Criteria:**
- Given I have annotated 10 criteria, When I refresh the browser page, Then all 10 annotations are still displayed correctly with their verdicts, notes, and annotator names
- Given I navigate away from the run detail page and return, When the page loads, Then annotations are fetched from the backend and displayed
- Given the backend restarts (in-memory state is lost), When I view the run, Then annotations are also lost (documented limitation of in-memory storage — future work: SQLite persistence)

### US-21: Annotation Timestamps

**As a** team lead
**I want to** see when each annotation was created and last updated
**So that** I can track annotation activity and recency

**Acceptance Criteria:**
- Given an annotation exists, When I view the annotation details (e.g., hover or expand), Then I see "Annotated by {name} on {date} at {time}" in a human-readable format
- Given an annotation is updated, When I view the details, Then I see both "Created: {datetime}" and "Updated: {datetime}" if they differ
- Given annotations are listed, When sorted by recency, Then the most recently updated annotations appear first

---

## Epic 8: Export with Annotations

### US-22: CSV Export Includes Annotations

**As a** team lead
**I want to** export test run results as CSV with annotation data included
**So that** I can analyze human-AI agreement in spreadsheets or share with stakeholders

**Acceptance Criteria:**
- Given a run with annotations and `HUMAN_ANNOTATION_ENABLED` is `true`, When I export to CSV via `/api/runs/{run_id}/export/csv`, Then the CSV includes additional columns: "Human Verdict", "Annotation Notes", "Annotator", "Annotated At"
- Given a criterion with no annotation, When exported to CSV, Then the "Human Verdict", "Annotation Notes", "Annotator", and "Annotated At" columns are empty for that row
- Given a criterion with an annotation, When exported to CSV, Then the columns are populated with the annotation data
- Given `HUMAN_ANNOTATION_ENABLED` is `false`, When exporting CSV, Then no annotation columns are included (backward-compatible format)
- Given the CSV currently has one row per scenario, When annotations are per-criterion, Then the CSV format expands to include one row per criterion (with scenario fields repeated) OR annotation data is semicolon-delimited within the existing row format. Decision: use one row per criterion for maximum clarity, with a header change note.

### US-23: HTML Export Includes Annotations

**As a** team lead
**I want to** see annotations reflected in the HTML export viewer
**So that** the exported report shows both AI and human verdicts

**Acceptance Criteria:**
- Given a run with annotations, When the HTML export is generated, Then each criterion in the HTML shows the annotation inline (same visual treatment as the live UI: strikethrough on overridden AI verdicts, "Human Agreed" indicators)
- Given a run with annotations, When the HTML export is generated, Then the summary section includes the agreement rate and override breakdown
- Given the HTML export is opened in a browser without network access, When viewing annotations, Then all annotation data is embedded statically in the HTML (no API calls needed)

---

## Epic 9: Annotation History & Audit Trail

### US-24: Annotation Change History

**As a** team lead
**I want to** see the history of changes to an annotation (who changed it and when)
**So that** I have an audit trail for annotation decisions

**Acceptance Criteria:**
- Given an annotation is created, When the history is viewed, Then one entry exists: "Created by {name} on {datetime} — Verdict: {verdict}"
- Given an annotation is updated (e.g., verdict changed from agree to override_fail), When the history is viewed, Then a new entry is appended: "Updated by {name} on {datetime} — Changed from {old_verdict} to {new_verdict}"
- Given an annotation is deleted, When the history for that criterion is viewed, Then the history shows: "Removed by {name} on {datetime}" (the annotation itself is gone but the history entry remains)
- Given the history API endpoint, When I GET `/api/runs/{run_id}/annotations/{annotation_id}/history`, Then the full change log is returned as a list of events sorted chronologically

### US-25: Annotation Activity Feed

**As a** team lead
**I want to** see a feed of recent annotation activity across a run
**So that** I can monitor progress and see what my team is annotating

**Acceptance Criteria:**
- Given a run with multiple annotations from multiple annotators, When I view the annotation activity section, Then I see a chronological feed showing the most recent 20 annotation events (created/updated/deleted) with annotator name, action, and criterion details
- Given the feed is empty (no annotations), When I view it, Then a message appears: "No annotation activity yet"
- Given the activity feed, When new annotations are submitted, Then the feed updates to include the new activity (on next page load or via polling)

---

## Epic 10: Edge Cases & Error Handling

### US-26: Annotation on Error/Skipped Scenarios

**As a** domain expert
**I want to** understand that annotation is not available for errored or skipped scenarios
**So that** I do not waste time trying to annotate non-evaluated results

**Acceptance Criteria:**
- Given a scenario with status "error" (e.g., network failure, timeout), When I view the criteria, Then no annotation buttons are visible and a tooltip explains: "Annotation not available — scenario did not complete evaluation"
- Given a scenario with status "skipped", When I view it, Then no annotation buttons are visible
- Given a scenario with status "passed", "failed", or "needs_review", When I view the criteria, Then annotation buttons are available

### US-27: Concurrent Annotation Conflict

**As a** domain expert working alongside another annotator
**I want to** be warned if someone else has annotated the same criterion
**So that** we do not accidentally overwrite each other's work

**Acceptance Criteria:**
- Given annotator A submits an annotation for criterion X, When annotator B opens the popover for criterion X, Then the popover shows the existing annotation by annotator A with a warning: "Previously annotated by {A} on {datetime}. Your changes will overwrite theirs."
- Given annotator B proceeds to save, When the annotation is submitted, Then annotator A's annotation is replaced and the history log records both the original and the override
- Given annotator B clicks Cancel after seeing the warning, When the popover closes, Then annotator A's annotation remains unchanged

### US-28: Empty State — No Criteria in Judge Reasoning

**As a** domain expert
**I want to** see a clear message when a scenario has no parseable criteria in its judge reasoning
**So that** I understand why annotation is not available for that scenario

**Acceptance Criteria:**
- Given a scenario where the judge returned a verdict but no per-criterion breakdown (e.g., legacy format or parsing failure), When I view the scenario, Then a message appears: "Per-criterion annotation not available — judge reasoning could not be parsed into individual criteria"
- Given a scenario with an empty judge_reasoning field, When I view it, Then annotation controls are not rendered

### US-29: Annotation During Active Run (Race Condition)

**As a** domain expert
**I want to** be prevented from annotating results from a run that has been re-run or is being rerun
**So that** annotations remain consistent with the results they reference

**Acceptance Criteria:**
- Given a completed run that is being rerun (user clicked "Rerun"), When I try to annotate a criterion from the original run, Then the annotation is rejected with: "This run has been superseded by a rerun. Please annotate the latest results."
- Given a run with status "cancelled", When I try to annotate, Then HTTP 400 is returned: "Cannot annotate a cancelled run"

### US-30: Large Run Performance

**As a** domain expert annotating a run with 100+ scenarios
**I want to** the annotation UI to remain responsive
**So that** I can annotate without lag or excessive loading times

**Acceptance Criteria:**
- Given a run with 200 scenarios and 5 criteria each (1000 total criteria), When I load the run detail page, Then annotations load within 2 seconds and the UI does not freeze
- Given I save an annotation, When the API responds, Then only the affected criterion row updates (no full page re-render)
- Given bulk agree on 500 criteria, When the operation completes, Then the UI updates progressively (batch by batch) rather than waiting for all to complete before showing any feedback

---

## Epic 11: Accessibility & Keyboard Support

### US-31: Keyboard Navigation for Annotations

**As a** domain expert who prefers keyboard navigation
**I want to** annotate criteria using keyboard shortcuts
**So that** I can work faster without relying on mouse clicks

**Acceptance Criteria:**
- Given a criterion row is focused, When I press Enter or Space, Then the annotation popover opens
- Given the annotation popover is open, When I press `1`, `2`, or `3`, Then the corresponding verdict radio button is selected (1=Agree, 2=Override to Pass, 3=Override to Fail)
- Given the annotation popover is open with a verdict selected, When I press `Ctrl+Enter` (or `Cmd+Enter` on Mac), Then the annotation is saved and the popover closes
- Given the annotation popover is open, When I press `Escape`, Then the popover closes without saving
- Given a criterion is focused after saving, When I press `N`, Then the focus moves to the next unannotated criterion

### US-32: Screen Reader Accessibility

**As a** domain expert using a screen reader
**I want to** have annotation controls properly labeled with ARIA attributes
**So that** I can annotate using assistive technology

**Acceptance Criteria:**
- Given the annotation button, When a screen reader reads it, Then it announces: "Annotate criterion {index}: {criterion text} — Current AI verdict: {Pass/Fail/Needs Review}"
- Given an annotated criterion, When a screen reader reads it, Then it announces: "Criterion {index}: {criterion text} — AI verdict: {verdict}, Human verdict: {human_verdict} by {annotator}"
- Given the annotation popover, When it opens, Then focus is trapped within the popover and the first interactive element (verdict radio group) receives focus
- Given the popover is closed, When it dismisses, Then focus returns to the annotation button that opened it

---

## Implementation Priority

| Priority | Stories | Rationale |
|----------|---------|-----------|
| P0 — Must Have | US-01, US-02, US-03, US-04, US-07, US-08, US-09, US-10, US-20 | Core loop: feature flag, data model, CRUD API, inline UI, persistence |
| P1 — Should Have | US-05, US-06, US-11, US-14, US-15, US-16, US-22, US-26, US-28 | Filtering, progress tracking, export, edge cases |
| P2 — Nice to Have | US-12, US-13, US-17, US-18, US-19, US-23, US-27, US-29, US-30 | Bulk operations, navigation, HTML export, conflict handling, performance |
| P3 — Future | US-21, US-24, US-25, US-31, US-32 | Audit trail, activity feed, full keyboard/a11y support |

---

## Technical Notes

- **State management**: Annotations are stored in `AppState` (in-memory) alongside runs. The known limitation is data loss on server restart. SQLite migration (tracked in `project_sqlite_deployment.md`) will eventually persist annotations.
- **Judge reasoning parsing**: The current `judge_reasoning` field is a freeform string. To support per-criterion annotation, the backend needs to parse this into a structured list of criteria verdicts. This may require changes to the judge evaluation pipeline to output structured criteria results (e.g., `[{ criterion: "Q must...", verdict: "pass", reasoning: "..." }]`). This parsing is a prerequisite for US-07 and US-02.
- **API prefix**: All annotation endpoints live under `/api/runs/{run_id}/annotations` to keep them scoped to a run.
- **Frontend state**: Annotations should be fetched once on run detail page load and stored in component state (or a lightweight context). Individual annotation saves should optimistically update local state and then confirm with the API response.
- **CSS**: All annotation UI must follow the design system in CLAUDE.md. Use `primary` palette for annotation actions, `success` for agreed/pass overrides, `danger` for fail overrides, `surface` for neutral/unannotated states.
