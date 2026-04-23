import { useState, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { X, ClipboardList, Loader2, FileText } from 'lucide-react';
import type { InlinePromptData } from '../types';

interface TestPlan {
  id: string;
  name: string;
  filename: string;
  category: string;
  promptCount: number;
}

interface TestPlansModalProps {
  onSelect: (prompts: InlinePromptData[], filename: string) => void;
  onClose: () => void;
}

export default function TestPlansModal({ onSelect, onClose }: TestPlansModalProps): JSX.Element {
  const [plans, setPlans] = useState<TestPlan[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [activeCategory, setActiveCategory] = useState<string>('All');
  const [loadingList, setLoadingList] = useState(true);
  const [loadingPlan, setLoadingPlan] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Fetch available plans from API on mount
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const resp = await fetch('/api/test-plans');
        if (!resp.ok) throw new Error(`Failed to load plans: ${resp.statusText}`);
        const data = await resp.json();
        if (cancelled) return;
        const planList: TestPlan[] = data.plans || [];
        setPlans(planList);
        // Derive unique categories
        const cats = [...new Set(planList.map((p: TestPlan) => p.category))].sort();
        setCategories(cats);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load test plans');
      } finally {
        if (!cancelled) setLoadingList(false);
      }
    })();
    return () => { cancelled = true; };
  }, []);

  // Close on Escape key — use capture phase + stopImmediatePropagation so that
  // when this modal is stacked on top of another (e.g. PromptComposerModal),
  // only this one closes and the underlying modal's listener never fires.
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent): void => {
      if (e.key === 'Escape') {
        e.stopImmediatePropagation();
        onClose();
      }
    };
    document.addEventListener('keydown', handleKeyDown, true);
    return () => document.removeEventListener('keydown', handleKeyDown, true);
  }, [onClose]);

  const filtered =
    activeCategory === 'All'
      ? plans
      : plans.filter((t) => t.category === activeCategory);

  const tabs = ['All', ...categories];

  const handleSelectPlan = async (plan: TestPlan): Promise<void> => {
    setLoadingPlan(plan.id);
    setError(null);
    try {
      const resp = await fetch(`/api/test-plans/${encodeURIComponent(plan.filename)}`);
      if (!resp.ok) throw new Error(`Failed to load plan: ${resp.statusText}`);
      const data = await resp.json();
      const prompts: InlinePromptData[] = data.prompts.map((p: { prompt: string; criteria: string[]; expectedTool: string; maxTurns?: number; isUnscripted?: boolean; requiresAttachment?: boolean; hasOverride?: boolean }) => ({
        id: crypto.randomUUID(),
        prompt: p.prompt,
        criteria: p.criteria.length > 0 ? p.criteria : [''],
        expectedTool: p.expectedTool || '',
        attachmentId: null,
        attachmentName: null,
        attachmentIds: [],
        attachmentNames: [],
        promptLocked: true,
        ...(p.maxTurns ? { maxTurns: p.maxTurns } : {}),
        ...(p.isUnscripted ? { isUnscripted: true } : {}),
        ...(p.requiresAttachment ? { requiresAttachment: true } : {}),
        ...(p.hasOverride ? { hasOverride: true } : {}),
      }));
      onSelect(prompts, data.filename);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load test plan');
    } finally {
      setLoadingPlan(null);
    }
  };

  return createPortal(
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Test Plans picker"
    >
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={onClose}
      />

      {/* Modal panel */}
      <div className="relative z-10 w-full max-w-4xl max-h-[80vh] flex flex-col rounded-2xl border border-teal-200 dark:border-teal-800 bg-white dark:bg-surface-900 shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-teal-200 dark:border-teal-800 rounded-t-2xl">
          <div className="flex items-center gap-2">
            <ClipboardList className="w-4 h-4 text-teal-600 dark:text-teal-400" />
            <h2 className="text-sm font-semibold text-surface-900 dark:text-surface-100">
              Test Plans
            </h2>
            <span className="text-xs text-surface-400 dark:text-surface-500">
              Test preloaded plans
            </span>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-surface-400 dark:text-surface-500 hover:text-surface-700 dark:hover:text-surface-300 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors"
            aria-label="Close test plans picker"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Category tabs — only show after plans are loaded */}
        {!loadingList && categories.length > 0 && (
          <div className="flex flex-wrap gap-2 px-5 py-3 border-b border-teal-200 dark:border-teal-800">
            {tabs.map((tab) => (
              <button
                key={tab}
                onClick={() => setActiveCategory(tab)}
                className={`px-4 py-1.5 text-xs font-bold rounded-full transition-colors whitespace-nowrap
                  ${activeCategory === tab
                    ? 'bg-teal-600 dark:bg-teal-500 text-white'
                    : 'bg-surface-100 dark:bg-surface-700 text-surface-700 dark:text-surface-200 hover:bg-surface-200 dark:hover:bg-surface-600 hover:text-surface-900 dark:hover:text-white'
                  }`}
              >
                {tab}
              </button>
            ))}
          </div>
        )}

        {/* Error */}
        {error && (
          <div className="mx-5 mt-3 px-3 py-2 text-xs text-danger-600 dark:text-danger-400 bg-danger-50 dark:bg-danger-950/50 rounded-lg border border-danger-200 dark:border-danger-800">
            {error}
          </div>
        )}

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-5 rounded-b-2xl">
          {loadingList ? (
            <div className="flex items-center justify-center py-16 gap-2 text-surface-400 dark:text-surface-500">
              <Loader2 className="w-5 h-5 animate-spin" />
              <span className="text-sm">Loading test plans...</span>
            </div>
          ) : filtered.length === 0 ? (
            <p className="text-sm text-center text-surface-400 dark:text-surface-500 py-10">
              {plans.length === 0 ? 'No test plans available. Add CSV files to the test_plans directory.' : 'No test plans in this category.'}
            </p>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {filtered.map((plan) => (
                <button
                  key={plan.id}
                  data-testid={`plan-card-${plan.id}`}
                  onClick={() => handleSelectPlan(plan)}
                  disabled={loadingPlan !== null}
                  className="text-left p-4 rounded-xl border border-surface-200 dark:border-surface-700
                    bg-surface-50/60 dark:bg-surface-800/60
                    hover:border-teal-400 dark:hover:border-teal-500
                    hover:bg-teal-50/60 dark:hover:bg-teal-950/40
                    transition-colors group disabled:opacity-60 disabled:cursor-wait"
                >
                  <div className="flex items-start justify-between gap-2 mb-1.5">
                    <div className="flex items-center gap-2">
                      {loadingPlan === plan.id ? (
                        <Loader2 className="w-4 h-4 text-teal-500 animate-spin flex-shrink-0" />
                      ) : (
                        <FileText className="w-4 h-4 text-surface-400 dark:text-surface-500 group-hover:text-teal-500 flex-shrink-0" />
                      )}
                      <span className="text-sm font-semibold text-surface-900 dark:text-surface-100 group-hover:text-teal-700 dark:group-hover:text-teal-300 leading-normal">
                        {plan.name}
                      </span>
                    </div>
                    <span className="flex-shrink-0 mt-0.5 text-[10px] font-medium px-1.5 py-0.5 rounded-full bg-surface-100 dark:bg-surface-700 text-surface-500 dark:text-surface-400">
                      {plan.category}
                    </span>
                  </div>
                  <p className="text-xs text-surface-500 dark:text-surface-400 ml-6">
                    {plan.promptCount} prompts
                  </p>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
}
