import { BarChart3, TrendingDown, TrendingUp } from 'lucide-react';
import type { AnnotationSummary } from '../types';

interface AnnotationAgreementSummaryProps {
  summary: AnnotationSummary;
}

export default function AnnotationAgreementSummary({
  summary,
}: AnnotationAgreementSummaryProps): JSX.Element {
  const {
    total_annotations,
    agreements,
    overrides,
    override_to_pass,
    override_to_fail,
  } = summary;

  const isEmpty = total_annotations === 0;
  const agreementRate = total_annotations > 0
    ? Math.round((agreements / total_annotations) * 100)
    : 0;

  // Strictness hint
  let strictnessHint: { text: string; Icon: React.ElementType } | null = null;
  if (overrides > 0) {
    if (override_to_pass > 0 && override_to_fail === 0) {
      strictnessHint = { text: 'Judge may be too strict', Icon: TrendingDown };
    } else if (override_to_fail > 0 && override_to_pass === 0) {
      strictnessHint = { text: 'Judge may be too lenient', Icon: TrendingUp };
    }
  }

  return (
    <div className="bg-white/85 dark:bg-surface-800/85 backdrop-blur-sm rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft p-4 space-y-3">
      {/* Header */}
      <div className="flex items-center gap-2">
        <BarChart3 className="w-4 h-4 text-primary-500 dark:text-primary-400" />
        <h3 className="text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400">
          Agreement Summary
        </h3>
      </div>

      {isEmpty ? (
        <div className="py-2">
          <p className="text-sm text-surface-400 dark:text-surface-500">
            No annotations yet. Annotate criterion verdicts to see agreement statistics.
          </p>
        </div>
      ) : (
        <>
          {/* Agreement rate */}
          <div className="flex items-baseline gap-2">
            <span className="text-3xl font-bold tabular-nums text-surface-900 dark:text-surface-100">
              {agreementRate}%
            </span>
            <span className="text-sm text-surface-500 dark:text-surface-400">
              agreement with AI judge
            </span>
          </div>

          {/* Mini proportional bar */}
          <div className="w-full h-2 rounded-full bg-surface-200 dark:bg-surface-700 overflow-hidden flex">
            {total_annotations > 0 && (
              <>
                <div
                  className="bg-success-500 dark:bg-success-400 transition-all duration-500 ease-out"
                  style={{ width: `${(agreements / total_annotations) * 100}%` }}
                />
                <div
                  className="bg-primary-500 dark:bg-primary-400 transition-all duration-500 ease-out"
                  style={{ width: `${(overrides / total_annotations) * 100}%` }}
                />
              </>
            )}
          </div>

          {/* Breakdown badges */}
          <div className="flex items-center gap-3 flex-wrap">
            <span className="inline-flex items-center gap-1.5 px-2 py-1 text-xs font-semibold rounded-md bg-success-50 dark:bg-success-950/50 text-success-600 dark:text-success-400 border border-success-200 dark:border-success-800">
              {agreements} agreement{agreements !== 1 ? 's' : ''}
            </span>
            <span className="inline-flex items-center gap-1.5 px-2 py-1 text-xs font-semibold rounded-md bg-primary-50 dark:bg-primary-950/50 text-primary-600 dark:text-primary-400 border border-primary-200 dark:border-primary-800">
              {overrides} override{overrides !== 1 ? 's' : ''}
            </span>
          </div>

          {/* Override breakdown */}
          {overrides > 0 && (
            <div className="flex items-center gap-4 text-xs text-surface-500 dark:text-surface-400">
              {override_to_pass > 0 && (
                <span className="flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-success-400 dark:bg-success-500" />
                  {override_to_pass} to pass
                </span>
              )}
              {override_to_fail > 0 && (
                <span className="flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-danger-400 dark:bg-danger-500" />
                  {override_to_fail} to fail
                </span>
              )}
            </div>
          )}

          {/* Strictness hint */}
          {strictnessHint && (
            <div className="flex items-center gap-1.5 pt-1">
              <strictnessHint.Icon className="w-3.5 h-3.5 text-surface-400 dark:text-surface-500" />
              <span className="text-xs text-surface-500 dark:text-surface-400">
                {strictnessHint.text}
              </span>
            </div>
          )}
        </>
      )}
    </div>
  );
}
