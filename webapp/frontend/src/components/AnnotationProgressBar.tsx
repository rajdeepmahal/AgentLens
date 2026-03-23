import { CheckCircle } from 'lucide-react';
import type { AnnotationSummary } from '../types';

interface AnnotationProgressBarProps {
  summary: AnnotationSummary;
}

export default function AnnotationProgressBar({
  summary,
}: AnnotationProgressBarProps): JSX.Element {
  const {
    total_annotations,
    total_criteria,
    agreements,
    overrides,
    annotation_progress_percent,
  } = summary;

  const percent = Math.round(annotation_progress_percent);
  const isComplete = percent >= 100;
  const isEmpty = total_annotations === 0;

  // Calculate segment widths as percentages of total_criteria
  const agreeWidth = total_criteria > 0 ? (agreements / total_criteria) * 100 : 0;
  const overrideWidth = total_criteria > 0 ? (overrides / total_criteria) * 100 : 0;

  return (
    <div className="space-y-2">
      {/* Label row */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          {isComplete ? (
            <>
              <CheckCircle className="w-4 h-4 text-success-500 dark:text-success-400" />
              <span className="text-sm font-semibold text-success-600 dark:text-success-400">
                All criteria annotated
              </span>
            </>
          ) : (
            <span className="text-sm font-medium text-surface-700 dark:text-surface-300">
              {total_annotations} / {total_criteria} criteria annotated
            </span>
          )}
        </div>
        <span
          className={`text-sm font-bold tabular-nums ${
            isComplete
              ? 'text-success-600 dark:text-success-400'
              : 'text-surface-600 dark:text-surface-300'
          }`}
        >
          {percent}%
        </span>
      </div>

      {/* Progress bar track */}
      <div className="w-full h-2.5 rounded-full bg-surface-200 dark:bg-surface-700 overflow-hidden">
        <div className="flex h-full">
          {/* Agreement segment (green) */}
          <div
            className="bg-success-500 dark:bg-success-400 transition-all duration-500 ease-out"
            style={{ width: `${agreeWidth}%` }}
          />
          {/* Override segment (primary/blue) */}
          <div
            className="bg-primary-500 dark:bg-primary-400 transition-all duration-500 ease-out"
            style={{ width: `${overrideWidth}%` }}
          />
        </div>
      </div>

      {/* Breakdown stats */}
      {isEmpty ? (
        <p className="text-xs text-surface-400 dark:text-surface-500">
          No annotations yet — click any criterion verdict to start
        </p>
      ) : (
        <div className="flex items-center gap-4 text-xs">
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-success-500 dark:bg-success-400" />
            <span className="text-success-600 dark:text-success-400 font-medium">
              Agreed: {agreements}
            </span>
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-primary-500 dark:bg-primary-400" />
            <span className="text-primary-600 dark:text-primary-400 font-medium">
              Overridden: {overrides}
            </span>
          </span>
        </div>
      )}
    </div>
  );
}
