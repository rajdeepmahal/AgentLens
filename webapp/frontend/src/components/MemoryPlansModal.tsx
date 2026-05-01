import { useState, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { X, Brain, Loader2, AlertTriangle } from 'lucide-react';
import type { MemoryPlanSummary } from '../types';
import { memoryPlansAPI } from '../api/client';

interface MemoryPlansModalProps {
  onClose: () => void;
  onRun?: (planId: string) => void;
}

/**
 * Memory Evaluation modal.
 *
 * Reads the memory_plans catalog. With one plan in the catalog, the modal
 * functions as a confirmation dialog ("Run Memory Evaluation"); when more
 * plans are added the same component degrades gracefully into a picker —
 * the title pluralizes and each plan card becomes individually selectable.
 */
export default function MemoryPlansModal({ onClose, onRun }: MemoryPlansModalProps): JSX.Element {
  const [plans, setPlans] = useState<MemoryPlanSummary[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedPlanId, setSelectedPlanId] = useState<string | null>(null);

  // Load plan summaries on mount.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await memoryPlansAPI.list();
        if (cancelled) return;
        setPlans(data.plans);
        if (data.plans.length === 1) {
          setSelectedPlanId(data.plans[0].id);
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load memory plans');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  // Close on Escape — bubble phase, no propagation hijacking.
  // If another modal opens on top of this one (e.g., ConfigSlideOver), THAT
  // modal's bubble-phase listener fires first and closes itself; only when
  // no inner modal is consuming the Escape does it bubble up here. The
  // previous capture-phase + stopImmediatePropagation pattern was inverted —
  // it made this outer modal consume Escape ahead of any stacked modal.
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent): void => {
      if (e.key === 'Escape' && !e.defaultPrevented) {
        onClose();
      }
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [onClose]);

  const handleRun = (): void => {
    if (!selectedPlanId) return;
    onRun?.(selectedPlanId);
  };

  // Single-plan: render as a confirmation dialog. Multi-plan: render as a picker.
  // The shape of the body component changes; the chrome stays identical.
  const isSinglePlan = !!plans && plans.length === 1;
  const titleText = isSinglePlan ? 'Run Memory Evaluation' : 'Memory Evaluations';

  return createPortal(
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label={titleText}
    >
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={onClose}
      />

      {/* Modal panel */}
      <div className="relative z-10 w-full max-w-2xl rounded-2xl border border-primary-200 dark:border-primary-800 bg-white dark:bg-surface-900 shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-3 border-b border-primary-200 dark:border-primary-800 rounded-t-2xl">
          <div className="flex items-center gap-2">
            <Brain className="w-4 h-4 text-primary-600 dark:text-primary-400" />
            <h2 className="text-sm font-semibold text-surface-900 dark:text-surface-100">
              {titleText}
            </h2>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-surface-400 dark:text-surface-500 hover:text-surface-700 dark:hover:text-surface-300 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors"
            aria-label="Close"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Error */}
        {error && (
          <div className="mx-5 mt-3 px-3 py-2 text-xs text-danger-600 dark:text-danger-400 bg-danger-50 dark:bg-danger-950/50 rounded-lg border border-danger-200 dark:border-danger-800">
            {error}
          </div>
        )}

        {/* Body */}
        <div className="p-5">
          {loading ? (
            <div className="flex items-center justify-center py-10 gap-2 text-surface-400 dark:text-surface-500">
              <Loader2 className="w-5 h-5 animate-spin" />
              <span className="text-sm">Loading...</span>
            </div>
          ) : !plans || plans.length === 0 ? (
            <p className="text-sm text-center text-surface-400 dark:text-surface-500 py-6">
              No memory evaluations available.
            </p>
          ) : isSinglePlan ? (
            // Confirmation layout — one plan, no selection needed.
            <ConfirmationBody plan={plans[0]} onRun={handleRun} />
          ) : (
            // Picker layout — multiple plans, click to select then Run.
            <PickerBody
              plans={plans}
              selectedPlanId={selectedPlanId}
              onSelect={setSelectedPlanId}
              onRun={handleRun}
            />
          )}
        </div>
      </div>
    </div>,
    document.body
  );
}

/**
 * Single-plan layout. Shows the plan description, a heads-up about the
 * pre-run cleanup behavior, and a single Run button. No selection — there's
 * nothing to choose between.
 */
function ConfirmationBody({
  plan,
  onRun,
}: {
  plan: MemoryPlanSummary;
  onRun: () => void;
}): JSX.Element {
  return (
    <div className="space-y-4">
      <p className="text-sm text-surface-700 dark:text-surface-300 leading-relaxed">
        {plan.description}
      </p>

      <div className="flex items-start gap-2 px-3 py-2 rounded-lg bg-warning-50 dark:bg-warning-950/40 border border-warning-200/60 dark:border-warning-800/40">
        <AlertTriangle className="w-4 h-4 text-warning-600 dark:text-warning-400 flex-shrink-0 mt-0.5" />
        <p className="text-xs text-warning-700 dark:text-warning-300 leading-relaxed">
          This will clear all memories for the logged-in account before the run starts.
        </p>
      </div>

      <div className="flex justify-end pt-1">
        <button
          onClick={onRun}
          className="inline-flex items-center gap-1.5 px-4 py-2 text-sm font-semibold rounded-xl bg-primary-600 hover:bg-primary-700 dark:bg-primary-600 dark:hover:bg-primary-500 text-white shadow-md shadow-primary-300/30 dark:shadow-primary-900/30 transition-all"
        >
          <Brain className="w-4 h-4" />
          Run Evaluation
        </button>
      </div>
    </div>
  );
}

/**
 * Multi-plan layout. Click a card to select; Run becomes active. This is
 * the path that activates automatically when the catalog has more than
 * one plan — no UX rewrite needed when a second plan ships.
 */
function PickerBody({
  plans,
  selectedPlanId,
  onSelect,
  onRun,
}: {
  plans: MemoryPlanSummary[];
  selectedPlanId: string | null;
  onSelect: (id: string) => void;
  onRun: () => void;
}): JSX.Element {
  return (
    <div className="space-y-3">
      <div className="space-y-2">
        {plans.map((plan) => {
          const isSelected = selectedPlanId === plan.id;
          return (
            <button
              key={plan.id}
              onClick={() => onSelect(plan.id)}
              className={`w-full text-left rounded-xl border transition-all ${
                isSelected
                  ? 'border-primary-400 dark:border-primary-600 ring-2 ring-primary-500/20 bg-primary-50/30 dark:bg-primary-950/20'
                  : 'border-surface-200/60 dark:border-surface-700/60 bg-white/85 dark:bg-surface-800/85 hover:border-surface-300 dark:hover:border-surface-600'
              } backdrop-blur-sm shadow-soft`}
            >
              <div className="flex items-center gap-3 px-4 py-3">
                <Brain className="w-4 h-4 text-primary-500 dark:text-primary-400 flex-shrink-0" />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-semibold text-surface-900 dark:text-surface-100">
                    {plan.name}
                  </p>
                  {plan.description && (
                    <p className="text-xs text-surface-500 dark:text-surface-400 mt-0.5 leading-snug">
                      {plan.description}
                    </p>
                  )}
                </div>
              </div>
            </button>
          );
        })}
      </div>

      <div className="flex items-start gap-2 px-3 py-2 rounded-lg bg-warning-50 dark:bg-warning-950/40 border border-warning-200/60 dark:border-warning-800/40">
        <AlertTriangle className="w-4 h-4 text-warning-600 dark:text-warning-400 flex-shrink-0 mt-0.5" />
        <p className="text-xs text-warning-700 dark:text-warning-300 leading-relaxed">
          This will clear all memories for the logged-in account before the run starts.
        </p>
      </div>

      <div className="flex justify-end">
        <button
          onClick={onRun}
          disabled={!selectedPlanId}
          className={`inline-flex items-center gap-1.5 px-4 py-2 text-sm font-semibold rounded-xl transition-all ${
            selectedPlanId
              ? 'bg-primary-600 hover:bg-primary-700 dark:bg-primary-600 dark:hover:bg-primary-500 text-white shadow-md shadow-primary-300/30 dark:shadow-primary-900/30'
              : 'bg-surface-200 dark:bg-surface-700 text-surface-400 dark:text-surface-500 cursor-not-allowed'
          }`}
        >
          <Brain className="w-4 h-4" />
          Run Evaluation
        </button>
      </div>
    </div>
  );
}
