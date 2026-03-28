import { useRef } from 'react';
import {
  CheckCircle,
  XCircle,
  AlertTriangle,
  Ban,
  AlertCircle,
  Circle,
  CheckCircle2,
  User,
} from 'lucide-react';
import AnnotationFilters from './AnnotationFilters';
import AnnotationProgressBar from './AnnotationProgressBar';
import AnnotationAgreementSummary from './AnnotationAgreementSummary';
import { annotationKey } from '../hooks/useAnnotations';
import type { AnnotationFilterValue, VerdictFilterValue } from './AnnotationFilters';
import type { ScenarioResult, Annotation, AnnotationSummary } from '../types';

interface ScenarioListPanelProps {
  filteredResults: ScenarioResult[];
  annotations: Map<string, Annotation>;
  summary: AnnotationSummary | null;
  annotatorName: string;
  onAnnotatorNameChange: (name: string) => void;
  selectedScenarioId: string | null;
  onSelectScenario: (id: string) => void;
  annotationFilter: AnnotationFilterValue;
  onAnnotationFilterChange: (v: AnnotationFilterValue) => void;
  verdictFilter: VerdictFilterValue;
  onVerdictFilterChange: (v: VerdictFilterValue) => void;
  filterCounts: {
    all: number;
    unannotated: number;
    annotated: number;
    overridden: number;
    needsReview: number;
  };
}

function StatusIcon({ status }: { status: string }): JSX.Element {
  if (status === 'passed') return <CheckCircle className="w-3.5 h-3.5 text-success-500 dark:text-success-400" />;
  if (status === 'failed') return <XCircle className="w-3.5 h-3.5 text-danger-500 dark:text-danger-400" />;
  if (status === 'needs_review') return <AlertTriangle className="w-3.5 h-3.5 text-warning-500 dark:text-warning-400" />;
  if (status === 'error' || status === 'skipped') return <Ban className="w-3.5 h-3.5 text-surface-400 dark:text-surface-500" />;
  return <AlertCircle className="w-3.5 h-3.5 text-surface-400 dark:text-surface-500" />;
}

function isEvaluatable(result: ScenarioResult): boolean {
  return result.status === 'passed' || result.status === 'failed' || result.status === 'needs_review';
}

/** Compute the annotation status indicator for a scenario row. */
function AnnotationIndicator({
  result,
  annotations,
}: {
  result: ScenarioResult;
  annotations: Map<string, Annotation>;
}): JSX.Element | null {
  if (!isEvaluatable(result)) return null;
  const criteria = result.judge_criteria;
  if (!criteria || criteria.length === 0) return null;

  const total = criteria.length;
  let annotated = 0;
  let hasOverride = false;

  criteria.forEach((_, idx) => {
    const ann = annotations.get(annotationKey(result.testrail_id, result.iteration, idx));
    if (ann) {
      annotated++;
      if (ann.human_verdict === 'override_pass' || ann.human_verdict === 'override_fail') {
        hasOverride = true;
      }
    }
  });

  if (annotated === 0) {
    return <Circle className="w-3 h-3 text-surface-300 dark:text-surface-600" />;
  }
  if (hasOverride) {
    return <AlertTriangle className="w-3 h-3 text-primary-500 dark:text-primary-400" />;
  }
  if (annotated === total) {
    return <CheckCircle2 className="w-3 h-3 text-success-500 dark:text-success-400" />;
  }
  // Partially annotated
  return (
    <span className="text-2xs font-semibold text-primary-500 dark:text-primary-400">
      {annotated}/{total}
    </span>
  );
}

export default function ScenarioListPanel({
  filteredResults,
  annotations,
  summary,
  annotatorName,
  onAnnotatorNameChange,
  selectedScenarioId,
  onSelectScenario,
  annotationFilter,
  onAnnotationFilterChange,
  verdictFilter,
  onVerdictFilterChange,
  filterCounts,
}: ScenarioListPanelProps): JSX.Element {
  const nameInputRef = useRef<HTMLInputElement>(null);

  return (
    <div className="flex flex-col h-full">
      {/* Annotator name */}
      <div className="px-3 pt-3 pb-2 flex-shrink-0">
        <div className="flex items-center gap-2 mb-1.5">
          <User className="w-3.5 h-3.5 text-surface-400 dark:text-surface-500" />
          <label className="text-xs font-semibold uppercase tracking-wide text-surface-500 dark:text-surface-400">
            Annotator
          </label>
        </div>
        <input
          ref={nameInputRef}
          type="text"
          value={annotatorName}
          onChange={(e) => onAnnotatorNameChange(e.target.value)}
          placeholder="Enter your name"
          className="w-full px-2.5 py-1.5 text-sm rounded-lg border
            border-surface-200 dark:border-surface-600
            bg-surface-50/50 dark:bg-surface-900/50 text-surface-900 dark:text-surface-100
            placeholder:text-surface-400 dark:placeholder:text-surface-500
            focus:ring-2 focus:ring-primary-500/30 focus:border-primary-400
            transition-colors"
        />
      </div>

      {/* Progress bar */}
      {summary && summary.total_criteria > 0 && (
        <div className="px-3 py-2 flex-shrink-0 border-b border-surface-200 dark:border-surface-700">
          <AnnotationProgressBar summary={summary} />
        </div>
      )}

      {/* Filters */}
      <div className="px-3 py-2 border-b border-surface-200 dark:border-surface-700 flex-shrink-0 overflow-x-auto">
        <AnnotationFilters
          annotationFilter={annotationFilter}
          onAnnotationFilterChange={onAnnotationFilterChange}
          verdictFilter={verdictFilter}
          onVerdictFilterChange={onVerdictFilterChange}
          counts={filterCounts}
        />
      </div>

      {/* Scenario list */}
      <div className="flex-1 overflow-y-auto">
        {filteredResults.length === 0 ? (
          <div className="flex items-center justify-center py-12">
            <p className="text-xs text-surface-500 dark:text-surface-400 text-center px-4">
              {annotationFilter !== 'all' || verdictFilter !== 'all'
                ? 'No scenarios match the current filters.'
                : 'No evaluatable scenarios.'}
            </p>
          </div>
        ) : (
          <div className="py-1">
            {filteredResults.map((result) => {
              const id = `${result.testrail_id}_${result.iteration}`;
              const isSelected = selectedScenarioId === id;
              const evaluatable = isEvaluatable(result);

              return (
                <button
                  key={result.id}
                  onClick={() => evaluatable && onSelectScenario(id)}
                  disabled={!evaluatable}
                  className={`w-full flex items-center gap-2.5 px-3 py-2.5 text-left transition-all
                    ${isSelected
                      ? 'bg-primary-50 dark:bg-primary-950/40 border-l-2 border-primary-500'
                      : 'border-l-2 border-transparent'
                    }
                    ${evaluatable && !isSelected
                      ? 'hover:bg-surface-50 dark:hover:bg-surface-800/50 cursor-pointer'
                      : ''
                    }
                    ${!evaluatable ? 'opacity-50 cursor-not-allowed' : ''}`}
                  title={!evaluatable ? 'Scenario did not complete evaluation' : undefined}
                >
                  <StatusIcon status={result.status} />
                  <div className="flex-1 min-w-0">
                    <p className={`text-sm font-medium truncate
                      ${isSelected
                        ? 'text-primary-700 dark:text-primary-300'
                        : 'text-surface-800 dark:text-surface-200'
                      }`}
                    >
                      {result.scenario_name}
                    </p>
                    <p className="text-2xs text-surface-500 dark:text-surface-400 truncate">
                      C{result.testrail_id}
                      {result.iteration > 1 && ` #${result.iteration}`}
                      {result.judge_criteria && ` \u00B7 ${result.judge_criteria.length} criteria`}
                    </p>
                  </div>
                  <div className="flex-shrink-0">
                    <AnnotationIndicator result={result} annotations={annotations} />
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* Agreement summary */}
      {summary && summary.total_annotations > 0 && (
        <div className="px-3 py-2.5 border-t border-surface-200 dark:border-surface-700 flex-shrink-0">
          <AnnotationAgreementSummary summary={summary} />
        </div>
      )}
    </div>
  );
}
