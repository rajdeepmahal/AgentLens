import { useState, useEffect, useCallback, useMemo } from 'react';
import {
  ChevronDown,
  ChevronRight,
  CheckCircle,
  XCircle,
  AlertTriangle,
  AlertCircle,
  Ban,
  Loader2,
  MessageSquare,
  Brain,
} from 'lucide-react';
import { annotationsAPI } from '../api/client';
import CriterionVerdictRow from './CriterionVerdictRow';
import AnnotationFilters from './AnnotationFilters';
import AnnotationProgressBar from './AnnotationProgressBar';
import AnnotationAgreementSummary from './AnnotationAgreementSummary';
import type { AnnotationFilterValue, VerdictFilterValue } from './AnnotationFilters';
import type { ScenarioResult, Annotation, AnnotationSummary } from '../types';

interface AnnotationPanelProps {
  runId: string;
  results: ScenarioResult[];
  runStatus: string;
}

function annotationKey(testrailId: number, iteration: number, criterionIndex: number): string {
  return `${testrailId}_${iteration}_${criterionIndex}`;
}

function StatusIcon({ status }: { status: string }): JSX.Element {
  if (status === 'passed') return <CheckCircle className="w-4 h-4 text-success-500 dark:text-success-400" />;
  if (status === 'failed') return <XCircle className="w-4 h-4 text-danger-500 dark:text-danger-400" />;
  if (status === 'needs_review') return <AlertTriangle className="w-4 h-4 text-warning-500 dark:text-warning-400" />;
  if (status === 'error' || status === 'skipped') return <Ban className="w-4 h-4 text-surface-400 dark:text-surface-500" />;
  return <AlertCircle className="w-4 h-4 text-surface-400 dark:text-surface-500" />;
}

/** Check if a result is evaluatable (has completed judge evaluation). */
function isEvaluatable(result: ScenarioResult): boolean {
  return result.status === 'passed' || result.status === 'failed' || result.status === 'needs_review';
}

export default function AnnotationPanel({
  runId,
  results,
  runStatus,
}: AnnotationPanelProps): JSX.Element {
  const [annotations, setAnnotations] = useState<Map<string, Annotation>>(new Map());
  const [summary, setSummary] = useState<AnnotationSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedIds, setExpandedIds] = useState<Set<string>>(new Set());
  const [annotationFilter, setAnnotationFilter] = useState<AnnotationFilterValue>('all');
  const [verdictFilter, setVerdictFilter] = useState<VerdictFilterValue>('all');

  const isCompleted = runStatus === 'completed' || runStatus === 'failed';

  // Fetch annotations on mount
  useEffect(() => {
    if (!isCompleted) {
      setLoading(false);
      return;
    }

    const fetchData = async (): Promise<void> => {
      setLoading(true);
      setError(null);
      try {
        const [annotationList, summaryData] = await Promise.all([
          annotationsAPI.list(runId),
          annotationsAPI.summary(runId),
        ]);
        const map = new Map<string, Annotation>();
        annotationList.forEach((a) =>
          map.set(annotationKey(a.testrail_id, a.iteration, a.criterion_index), a)
        );
        setAnnotations(map);
        setSummary(summaryData);
      } catch {
        setError('Failed to load annotations.');
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, [runId, isCompleted]);

  const toggleExpanded = useCallback((id: string) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }, []);

  const handleAnnotationChange = useCallback(
    (testrailId: number, iteration: number, criterionIndex: number, annotation: Annotation | null) => {
      setAnnotations((prev) => {
        const next = new Map(prev);
        const key = annotationKey(testrailId, iteration, criterionIndex);
        if (annotation) {
          next.set(key, annotation);
        } else {
          next.delete(key);
        }
        return next;
      });
      // Refresh summary after change
      annotationsAPI.summary(runId).then(setSummary).catch(() => {
        /* non-critical */
      });
    },
    [runId]
  );

  // Filter results based on annotation and verdict filters
  const filteredResults = useMemo(() => {
    return results.filter((result) => {
      // Always show error/skipped in "all" filter (with disabled state)
      const evaluatable = isEvaluatable(result);

      // Verdict filter — only applies to evaluatable results
      if (verdictFilter === 'needs_review') {
        if (!evaluatable) return false;
        if (result.status !== 'needs_review') {
          // Also include results with at least one needs_review criterion verdict
          const hasNeedsReview = result.criteria_verdicts?.some((v) => v === 'needs_review');
          if (!hasNeedsReview) return false;
        }
      }

      // Annotation filter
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

  // Compute filter counts for the filter UI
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
    <div className="flex flex-col h-full">
      {/* Progress bar */}
      {summary && summary.total_criteria > 0 && (
        <div className="px-4 pt-4 pb-2 border-b border-surface-200 dark:border-surface-700 bg-white dark:bg-surface-900 flex-shrink-0">
          <AnnotationProgressBar summary={summary} />
        </div>
      )}

      {/* Filters */}
      <div className="px-4 py-3 border-b border-surface-200 dark:border-surface-700 bg-white dark:bg-surface-900 flex-shrink-0">
        <AnnotationFilters
          annotationFilter={annotationFilter}
          onAnnotationFilterChange={setAnnotationFilter}
          verdictFilter={verdictFilter}
          onVerdictFilterChange={setVerdictFilter}
          counts={filterCounts}
        />
      </div>

      {/* Scenario list */}
      <div className="flex-1 overflow-y-auto">
        {filteredResults.length === 0 ? (
          <div className="flex items-center justify-center py-16">
            <p className="text-sm text-surface-500 dark:text-surface-400">
              {annotationFilter !== 'all' || verdictFilter !== 'all'
                ? 'No scenarios match the current filters.'
                : 'No evaluatable scenarios in this run.'}
            </p>
          </div>
        ) : (
          <div className="divide-y divide-surface-100 dark:divide-surface-800">
            {filteredResults.map((result) => {
              const sectionId = `${result.testrail_id}_${result.iteration}`;
              const isExpanded = expandedIds.has(sectionId);
              const evaluatable = isEvaluatable(result);
              const hasCriteria =
                result.judge_criteria && result.judge_criteria.length > 0;
              // When criteria_verdicts is empty, infer from the scenario's overall status
              const fallbackVerdict = result.status === 'passed' ? 'pass' : result.status === 'failed' ? 'fail' : 'needs_review';
              const criteriaVerdicts = result.criteria_verdicts ?? [];

              // Count annotations for this scenario
              const annotationCount = hasCriteria
                ? result.judge_criteria!.filter((_, idx) =>
                    annotations.has(annotationKey(result.testrail_id, result.iteration, idx))
                  ).length
                : 0;

              return (
                <div key={result.id}>
                  {/* Scenario header */}
                  <button
                    onClick={() => evaluatable && toggleExpanded(sectionId)}
                    disabled={!evaluatable}
                    className={`w-full flex items-center gap-3 px-4 py-3 transition-colors text-left
                      ${evaluatable
                        ? 'hover:bg-surface-50 dark:hover:bg-surface-800/50 cursor-pointer'
                        : 'opacity-60 cursor-not-allowed'
                      }`}
                    title={!evaluatable ? 'Annotation not available — scenario did not complete evaluation' : undefined}
                  >
                    <div className="flex-shrink-0">
                      {evaluatable ? (
                        isExpanded ? (
                          <ChevronDown className="w-4 h-4 text-surface-400 dark:text-surface-500" />
                        ) : (
                          <ChevronRight className="w-4 h-4 text-surface-400 dark:text-surface-500" />
                        )
                      ) : (
                        <Ban className="w-4 h-4 text-surface-300 dark:text-surface-600" />
                      )}
                    </div>
                    <StatusIcon status={result.status} />
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-semibold text-primary-500 dark:text-primary-400 truncate">
                        {result.scenario_name}
                      </p>
                      <p className="text-xs text-surface-500 dark:text-surface-400">
                        C{result.testrail_id}
                        {result.iteration > 1 && ` (run ${result.iteration})`}
                        {hasCriteria && ` \u2014 ${result.judge_criteria!.length} criteria`}
                        {!evaluatable && (
                          <span className="ml-1.5 italic">
                            ({result.status})
                          </span>
                        )}
                      </p>
                    </div>
                    {hasCriteria && annotationCount > 0 && (
                      <span className="badge badge-info text-2xs flex-shrink-0">
                        {annotationCount}/{result.judge_criteria!.length}
                      </span>
                    )}
                  </button>

                  {/* Expanded detail: agent response + judge reasoning + criteria */}
                  {isExpanded && evaluatable && (
                    <div className="pb-3 px-4 pl-11 space-y-3 animate-fade-in">

                      {/* Agent Response */}
                      {result.agent_response && (
                        <div className="rounded-lg border border-surface-200 dark:border-surface-700 overflow-hidden">
                          <div className="flex items-center gap-1.5 px-3 py-2 bg-surface-100 dark:bg-surface-800 border-b border-surface-200 dark:border-surface-700">
                            <MessageSquare className="w-3.5 h-3.5 text-surface-500 dark:text-surface-400" />
                            <span className="text-xs font-semibold uppercase tracking-wide text-surface-500 dark:text-surface-400">
                              Agent Response
                            </span>
                          </div>
                          <div className="px-3 py-2.5 bg-white dark:bg-surface-900/60 max-h-48 overflow-y-auto">
                            <p className="text-sm text-surface-800 dark:text-surface-200 whitespace-pre-wrap leading-relaxed">
                              {result.agent_response}
                            </p>
                          </div>
                        </div>
                      )}

                      {/* Judge Reasoning */}
                      {result.judge_reasoning && (
                        <div className="rounded-lg border border-warning-200 dark:border-warning-800/60 overflow-hidden">
                          <div className="flex items-center gap-1.5 px-3 py-2 bg-warning-50 dark:bg-warning-950/40 border-b border-warning-200 dark:border-warning-800/60">
                            <Brain className="w-3.5 h-3.5 text-warning-600 dark:text-warning-400" />
                            <span className="text-xs font-semibold uppercase tracking-wide text-warning-600 dark:text-warning-400">
                              Judge Reasoning
                            </span>
                          </div>
                          <div className="px-3 py-2.5 bg-warning-50/40 dark:bg-warning-950/20 max-h-32 overflow-y-auto">
                            <p className="text-sm text-warning-800 dark:text-warning-300 whitespace-pre-wrap leading-relaxed">
                              {result.judge_reasoning}
                            </p>
                          </div>
                        </div>
                      )}

                      {/* Criteria annotation rows */}
                      <div className="space-y-1">
                        {!hasCriteria ? (
                          <p className="text-xs text-surface-500 dark:text-surface-400 italic py-2 px-3">
                            Per-criterion annotation not available &mdash; judge reasoning could not
                            be parsed into individual criteria.
                          </p>
                        ) : (
                          result.judge_criteria!.map((criterion, idx) => {
                            const key = annotationKey(
                              result.testrail_id,
                              result.iteration,
                              idx
                            );
                            return (
                              <CriterionVerdictRow
                                key={key}
                                runId={runId}
                                testrailId={result.testrail_id}
                                iteration={result.iteration}
                                criterionIndex={idx}
                                criterionText={criterion}
                                aiVerdict={criteriaVerdicts[idx] ?? fallbackVerdict}
                                annotation={annotations.get(key) ?? null}
                                isRunCompleted={isCompleted}
                                annotationEnabled={true}
                                onAnnotationChange={(ann) =>
                                  handleAnnotationChange(
                                    result.testrail_id,
                                    result.iteration,
                                    idx,
                                    ann
                                  )
                                }
                              />
                            );
                          })
                        )}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Agreement summary at the bottom */}
      {summary && summary.total_annotations > 0 && (
        <div className="px-4 py-3 border-t border-surface-200 dark:border-surface-700 bg-white dark:bg-surface-900 flex-shrink-0">
          <AnnotationAgreementSummary summary={summary} />
        </div>
      )}
    </div>
  );
}
