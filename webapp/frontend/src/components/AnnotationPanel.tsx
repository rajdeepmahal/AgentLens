import { useState, useEffect, useMemo } from 'react';
import {
  Loader2,
  AlertCircle,
  ClipboardList,
} from 'lucide-react';
import ScenarioListPanel from './ScenarioListPanel';
import ScenarioDetailPanel from './ScenarioDetailPanel';
import { useAnnotations, annotationKey } from '../hooks/useAnnotations';
import type { AnnotationFilterValue, VerdictFilterValue } from './AnnotationFilters';
import type { ScenarioResult } from '../types';

interface AnnotationPanelProps {
  runId: string;
  results: ScenarioResult[];
  runStatus: string;
}

function isEvaluatable(result: ScenarioResult): boolean {
  return result.status === 'passed' || result.status === 'failed' || result.status === 'needs_review';
}

export default function AnnotationPanel({
  runId,
  results,
  runStatus,
}: AnnotationPanelProps): JSX.Element {
  const isCompleted = runStatus === 'completed' || runStatus === 'failed';

  const {
    annotations,
    summary,
    loading,
    error,
    annotatorName,
    setAnnotatorName,
    saveAnnotation,
    deleteAnnotation,
    savingKeys,
    errorKeys,
  } = useAnnotations({ runId, isCompleted });

  const [selectedScenarioId, setSelectedScenarioId] = useState<string | null>(null);
  const [annotationFilter, setAnnotationFilter] = useState<AnnotationFilterValue>('all');
  const [verdictFilter, setVerdictFilter] = useState<VerdictFilterValue>('all');

  // Filter results
  const filteredResults = useMemo(() => {
    return results.filter((result) => {
      const evaluatable = isEvaluatable(result);

      if (verdictFilter === 'needs_review') {
        if (!evaluatable) return false;
        if (result.status !== 'needs_review') {
          const hasNeedsReview = result.criteria_verdicts?.some((v) => v === 'needs_review');
          if (!hasNeedsReview) return false;
        }
      }

      if (annotationFilter === 'all') return true;
      if (!evaluatable) return false;

      const hasCriteria = result.judge_criteria && result.judge_criteria.length > 0;
      if (!hasCriteria) return annotationFilter === 'unannotated';

      const criteria = result.judge_criteria!;
      const annotatedCount = criteria.filter((_, idx) =>
        annotations.has(annotationKey(result.testrail_id, result.iteration, idx))
      ).length;
      const hasOverride = criteria.some((_, idx) => {
        const ann = annotations.get(annotationKey(result.testrail_id, result.iteration, idx));
        return ann?.human_verdict === 'override_pass' || ann?.human_verdict === 'override_fail';
      });

      switch (annotationFilter) {
        case 'unannotated':
          return annotatedCount < criteria.length;
        case 'annotated':
          return annotatedCount > 0;
        case 'overridden':
          return hasOverride;
        default:
          return true;
      }
    });
  }, [results, annotations, annotationFilter, verdictFilter]);

  // Compute filter counts
  const filterCounts = useMemo(() => {
    const evaluatable = results.filter(isEvaluatable);
    let needsReviewCount = 0;
    let unannotatedCount = 0;
    let annotatedCount = 0;
    let overriddenCount = 0;

    evaluatable.forEach((r) => {
      if (r.status === 'needs_review' || r.criteria_verdicts?.some((v) => v === 'needs_review')) {
        needsReviewCount++;
      }
      const hasCriteria = r.judge_criteria && r.judge_criteria.length > 0;
      if (!hasCriteria) {
        unannotatedCount++;
        return;
      }
      const annCount = r.judge_criteria!.filter((_, idx) =>
        annotations.has(annotationKey(r.testrail_id, r.iteration, idx))
      ).length;
      const hasOverride = r.judge_criteria!.some((_, idx) => {
        const ann = annotations.get(annotationKey(r.testrail_id, r.iteration, idx));
        return ann?.human_verdict === 'override_pass' || ann?.human_verdict === 'override_fail';
      });
      if (annCount > 0) annotatedCount++;
      if (annCount < r.judge_criteria!.length) unannotatedCount++;
      if (hasOverride) overriddenCount++;
    });

    return {
      all: results.length,
      unannotated: unannotatedCount,
      annotated: annotatedCount,
      overridden: overriddenCount,
      needsReview: needsReviewCount,
    };
  }, [results, annotations]);

  // Auto-select first evaluatable scenario when none is selected or current is filtered out
  useEffect(() => {
    if (filteredResults.length === 0) {
      setSelectedScenarioId(null);
      return;
    }
    const currentStillVisible = selectedScenarioId && filteredResults.some(
      (r) => `${r.testrail_id}_${r.iteration}` === selectedScenarioId && isEvaluatable(r)
    );
    if (!currentStillVisible) {
      const first = filteredResults.find(isEvaluatable);
      if (first) {
        setSelectedScenarioId(`${first.testrail_id}_${first.iteration}`);
      }
    }
  }, [filteredResults, selectedScenarioId]);

  const selectedScenario = useMemo(() => {
    if (!selectedScenarioId) return null;
    return results.find(
      (r) => `${r.testrail_id}_${r.iteration}` === selectedScenarioId
    ) ?? null;
  }, [results, selectedScenarioId]);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-16">
        <div className="text-center">
          <Loader2 className="w-6 h-6 text-primary-500 animate-spin mx-auto mb-2" />
          <p className="text-sm text-surface-500 dark:text-surface-400">Loading annotations...</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex items-center justify-center py-16">
        <div className="text-center">
          <AlertCircle className="w-6 h-6 text-danger-500 dark:text-danger-400 mx-auto mb-2" />
          <p className="text-sm text-danger-600 dark:text-danger-400">{error}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full">
      {/* Left panel — Scenario list */}
      <div className="w-[30%] min-w-[280px] max-w-[400px] flex flex-col
        border-r border-surface-200 dark:border-surface-700
        bg-white dark:bg-surface-900">
        <ScenarioListPanel
          filteredResults={filteredResults}
          annotations={annotations}
          summary={summary}
          annotatorName={annotatorName}
          onAnnotatorNameChange={setAnnotatorName}
          selectedScenarioId={selectedScenarioId}
          onSelectScenario={setSelectedScenarioId}
          annotationFilter={annotationFilter}
          onAnnotationFilterChange={setAnnotationFilter}
          verdictFilter={verdictFilter}
          onVerdictFilterChange={setVerdictFilter}
          filterCounts={filterCounts}
        />
      </div>

      {/* Right panel — Scenario detail */}
      <div className="flex-1 flex flex-col overflow-hidden bg-surface-50/50 dark:bg-surface-950/50">
        {selectedScenario ? (
          <ScenarioDetailPanel
            key={selectedScenarioId}
            runId={runId}
            scenario={selectedScenario}
            annotations={annotations}
            isRunCompleted={isCompleted}
            onSaveAnnotation={saveAnnotation}
            onDeleteAnnotation={deleteAnnotation}
            savingKeys={savingKeys}
            errorKeys={errorKeys}
          />
        ) : (
          <div className="flex items-center justify-center h-full">
            <div className="text-center">
              <ClipboardList className="w-8 h-8 text-surface-300 dark:text-surface-600 mx-auto mb-3" />
              <p className="text-sm text-surface-500 dark:text-surface-400">
                Select a scenario to start annotating
              </p>
              <p className="text-xs text-surface-400 dark:text-surface-500 mt-1">
                Click any scenario in the list to view details and annotate criteria
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
