import { Filter, AlertTriangle } from 'lucide-react';

export type AnnotationFilterValue = 'all' | 'unannotated' | 'annotated' | 'overridden';
export type VerdictFilterValue = 'all' | 'needs_review';

interface AnnotationFiltersProps {
  annotationFilter: AnnotationFilterValue;
  onAnnotationFilterChange: (value: AnnotationFilterValue) => void;
  verdictFilter: VerdictFilterValue;
  onVerdictFilterChange: (value: VerdictFilterValue) => void;
  counts?: {
    all: number;
    unannotated: number;
    annotated: number;
    overridden: number;
    needsReview: number;
  };
}

const FILTER_OPTIONS: { value: AnnotationFilterValue; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'unannotated', label: 'Unannotated' },
  { value: 'annotated', label: 'Annotated' },
  { value: 'overridden', label: 'Overridden' },
];

export default function AnnotationFilters({
  annotationFilter,
  onAnnotationFilterChange,
  verdictFilter,
  onVerdictFilterChange,
  counts,
}: AnnotationFiltersProps): JSX.Element {
  return (
    <div className="flex items-center gap-2 flex-wrap">
      {/* Segmented pill group */}
      <div className="flex items-center gap-1">
        <Filter className="w-3.5 h-3.5 text-surface-400 dark:text-surface-500 mr-1" />
        <div className="inline-flex rounded-lg border border-surface-200 dark:border-surface-600 bg-surface-50 dark:bg-surface-800 p-0.5">
          {FILTER_OPTIONS.map((option) => {
            const isActive = annotationFilter === option.value;
            const count = counts ? counts[option.value] : undefined;
            return (
              <button
                key={option.value}
                onClick={() => onAnnotationFilterChange(option.value)}
                className={`
                  px-2 py-1 text-2xs font-semibold rounded-md transition-colors whitespace-nowrap
                  ${isActive
                    ? 'bg-primary-50 dark:bg-primary-950/50 text-primary-600 dark:text-primary-300 border border-primary-300 dark:border-primary-700 shadow-sm'
                    : 'text-surface-500 dark:text-surface-400 hover:text-surface-700 dark:hover:text-surface-300 hover:bg-surface-100 dark:hover:bg-surface-700 border border-transparent'
                  }
                `}
              >
                {option.label}
                {count !== undefined && (
                  <span
                    className={`ml-1.5 text-2xs tabular-nums ${
                      isActive
                        ? 'text-primary-500 dark:text-primary-400'
                        : 'text-surface-400 dark:text-surface-500'
                    }`}
                  >
                    {count}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* Divider */}
      <div className="w-px h-5 bg-surface-200 dark:bg-surface-700" />

      {/* Needs Review toggle */}
      <button
        onClick={() =>
          onVerdictFilterChange(verdictFilter === 'needs_review' ? 'all' : 'needs_review')
        }
        className={`
          inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors border
          ${verdictFilter === 'needs_review'
            ? 'bg-warning-50 dark:bg-warning-950/50 text-warning-600 dark:text-warning-300 border-warning-300 dark:border-warning-700'
            : 'text-surface-500 dark:text-surface-400 hover:text-surface-700 dark:hover:text-surface-300 border-surface-200 dark:border-surface-600 hover:bg-surface-50 dark:hover:bg-surface-800'
          }
        `}
      >
        <AlertTriangle className="w-3 h-3" />
        Needs Review
        {counts?.needsReview !== undefined && (
          <span
            className={`text-2xs tabular-nums ${
              verdictFilter === 'needs_review'
                ? 'text-warning-500 dark:text-warning-400'
                : 'text-surface-400 dark:text-surface-500'
            }`}
          >
            {counts.needsReview}
          </span>
        )}
      </button>
    </div>
  );
}
