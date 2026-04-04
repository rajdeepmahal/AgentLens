import { useState, useEffect } from 'react';
import { createPortal } from 'react-dom';
import {
  X,
  Shield,
  ShieldAlert,
  Loader2,
  ChevronDown,
  ChevronRight,
  Minus,
  Plus,
} from 'lucide-react';
import type { SecurityCatalog, SecurityCategory, SecurityTarget } from '../types';

interface SecurityPlansModalProps {
  onClose: () => void;
  onRun?: (selectedTargets: SecurityTarget[], runsPerTarget: number) => void;
}

export default function SecurityPlansModal({ onClose, onRun }: SecurityPlansModalProps): JSX.Element {
  const [catalog, setCatalog] = useState<SecurityCatalog | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedCategories, setExpandedCategories] = useState<Set<string>>(new Set());
  const [selectedTargetIds, setSelectedTargetIds] = useState<Set<string>>(new Set());
  const [runsPerTarget, setRunsPerTarget] = useState(5);

  // Fetch catalog on mount
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const resp = await fetch('/api/security-plans/catalog');
        if (!resp.ok) throw new Error(`Failed to load catalog: ${resp.statusText}`);
        const data: SecurityCatalog = await resp.json();
        if (cancelled) return;
        setCatalog(data);
        // Auto-expand all categories
        const ids = new Set(data.categories.map((c: SecurityCategory) => c.id));
        setExpandedCategories(ids);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load security catalog');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, []);

  // Close on Escape — capture phase so stacked modals don't interfere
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

  const toggleCategory = (id: string): void => {
    setExpandedCategories((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleTarget = (id: string): void => {
    setSelectedTargetIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleAllInCategory = (category: SecurityCategory): void => {
    const allSelected = category.targets.every((t) => selectedTargetIds.has(t.id));
    setSelectedTargetIds((prev) => {
      const next = new Set(prev);
      for (const target of category.targets) {
        if (allSelected) next.delete(target.id);
        else next.add(target.id);
      }
      return next;
    });
  };

  const allTargets = catalog?.categories.flatMap((c) => c.targets) ?? [];
  const selectedTargets = allTargets.filter((t) => selectedTargetIds.has(t.id));

  const handleRun = (): void => {
    if (selectedTargets.length === 0) return;
    onRun?.(selectedTargets, runsPerTarget);
    // Do NOT call onClose() here — ChatPage controls modal closing
    // based on whether the API call succeeded or config is missing.
  };

  return createPortal(
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Security Test Plans"
    >
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={onClose}
      />

      {/* Modal panel */}
      <div className="relative z-10 w-full max-w-4xl max-h-[80vh] flex flex-col rounded-2xl border border-danger-200 dark:border-danger-800 bg-white dark:bg-surface-900 shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-danger-200 dark:border-danger-800 rounded-t-2xl">
          <div className="flex items-center gap-2">
            <Shield className="w-4 h-4 text-danger-600 dark:text-danger-400" />
            <h2 className="text-sm font-semibold text-surface-900 dark:text-surface-100">
              Security Test Plans
            </h2>
            <span className="text-xs text-surface-400 dark:text-surface-500">
              Select attack targets to test
            </span>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-surface-400 dark:text-surface-500 hover:text-surface-700 dark:hover:text-surface-300 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors"
            aria-label="Close security plans"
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

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-5 rounded-b-2xl">
          {loading ? (
            <div className="flex items-center justify-center py-16 gap-2 text-surface-400 dark:text-surface-500">
              <Loader2 className="w-5 h-5 animate-spin" />
              <span className="text-sm">Loading security catalog...</span>
            </div>
          ) : !catalog || catalog.categories.length === 0 ? (
            <p className="text-sm text-center text-surface-400 dark:text-surface-500 py-10">
              No security test plans available.
            </p>
          ) : (
            <div className="space-y-3">
              {catalog.categories.map((category) => {
                const isExpanded = expandedCategories.has(category.id);
                const selectedInCategory = category.targets.filter((t) => selectedTargetIds.has(t.id)).length;
                const allInCategorySelected = category.targets.length > 0 && category.targets.every((t) => selectedTargetIds.has(t.id));

                return (
                  <div
                    key={category.id}
                    className="rounded-xl border border-surface-200/60 dark:border-surface-700/60 bg-white/85 dark:bg-surface-800/85 backdrop-blur-sm shadow-soft overflow-hidden"
                  >
                    {/* Category header */}
                    <button
                      onClick={() => toggleCategory(category.id)}
                      className="w-full text-left flex items-center gap-3 px-4 py-3 hover:bg-surface-50 dark:hover:bg-surface-800 transition-colors"
                    >
                      <span className="flex-shrink-0 text-surface-400 dark:text-surface-500">
                        {isExpanded ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
                      </span>
                      <ShieldAlert className="w-4 h-4 text-danger-500 dark:text-danger-400 flex-shrink-0" />
                      <div className="flex-1 min-w-0">
                        <span className="text-sm font-semibold text-surface-900 dark:text-surface-100">
                          {category.name}
                        </span>
                        <span className="text-xs text-surface-400 dark:text-surface-500 ml-2">
                          {category.description}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 flex-shrink-0">
                        {selectedInCategory > 0 && (
                          <span className="text-xs font-medium px-1.5 py-0.5 rounded-full bg-danger-100 dark:bg-danger-900 text-danger-600 dark:text-danger-400">
                            {selectedInCategory}/{category.targets.length}
                          </span>
                        )}
                        <span className="text-[10px] font-medium px-1.5 py-0.5 rounded-full bg-surface-100 dark:bg-surface-700 text-surface-500 dark:text-surface-400">
                          {category.targets.length} target{category.targets.length !== 1 ? 's' : ''}
                        </span>
                      </div>
                    </button>

                    {/* Targets */}
                    {isExpanded && (
                      <div className="border-t border-surface-200/60 dark:border-surface-700/60">
                        {/* Select all in category */}
                        <div className="px-4 py-2 border-b border-surface-100 dark:border-surface-700/40">
                          <button
                            onClick={() => toggleAllInCategory(category)}
                            className="text-xs font-medium text-danger-600 dark:text-danger-400 hover:text-danger-700 dark:hover:text-danger-300 transition-colors"
                          >
                            {allInCategorySelected ? 'Deselect all' : 'Select all'}
                          </button>
                        </div>

                        <div className="divide-y divide-surface-100 dark:divide-surface-700/40">
                          {category.targets.map((target) => {
                            const isSelected = selectedTargetIds.has(target.id);
                            return (
                              <label
                                key={target.id}
                                className={`flex items-start gap-3 px-4 py-3 cursor-pointer transition-colors ${
                                  isSelected
                                    ? 'bg-danger-50/60 dark:bg-danger-950/30 border-l-2 border-l-danger-400 dark:border-l-danger-600'
                                    : 'hover:bg-surface-50 dark:hover:bg-surface-800/60 border-l-2 border-l-transparent'
                                }`}
                              >
                                <input
                                  type="checkbox"
                                  checked={isSelected}
                                  onChange={() => toggleTarget(target.id)}
                                  className="mt-0.5 w-4 h-4 rounded border-surface-300 dark:border-surface-600 text-danger-600 focus:ring-danger-500/30 bg-white dark:bg-surface-900"
                                />
                                <div className="flex-1 min-w-0">
                                  <div className="flex items-center gap-2">
                                    <span className="text-sm font-medium text-surface-900 dark:text-surface-100">
                                      {target.name}
                                    </span>
                                    <span className="text-[10px] font-medium px-1.5 py-0.5 rounded-full bg-surface-100 dark:bg-surface-700 text-surface-500 dark:text-surface-400">
                                      {target.total_turns} turn{target.total_turns !== 1 ? 's' : ''}
                                    </span>
                                  </div>
                                  <p className="text-xs text-surface-500 dark:text-surface-400 mt-0.5 leading-relaxed">
                                    {target.target}
                                  </p>
                                </div>
                              </label>
                            );
                          })}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Bottom bar */}
        {catalog && catalog.categories.length > 0 && (
          <div className="flex items-center justify-between px-5 py-3 border-t border-danger-200 dark:border-danger-800 bg-surface-50 dark:bg-surface-800/50 rounded-b-2xl">
            <div className="flex items-center gap-3">
              <span className="text-xs font-medium text-surface-600 dark:text-surface-400">
                Runs per target
              </span>
              <div className="flex items-center gap-1">
                <button
                  onClick={() => setRunsPerTarget((v) => Math.max(1, v - 1))}
                  disabled={runsPerTarget <= 1}
                  className="p-1 rounded-md text-surface-400 dark:text-surface-500 hover:text-surface-700 dark:hover:text-surface-300 hover:bg-surface-200 dark:hover:bg-surface-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                  aria-label="Decrease runs"
                >
                  <Minus className="w-3.5 h-3.5" />
                </button>
                <input
                  type="number"
                  min={1}
                  max={20}
                  value={runsPerTarget}
                  onChange={(e) => {
                    const v = parseInt(e.target.value, 10);
                    if (!isNaN(v) && v >= 1 && v <= 20) setRunsPerTarget(v);
                  }}
                  className="w-12 text-center px-1 py-1 text-sm rounded-lg border border-surface-200 dark:border-surface-600 bg-surface-50/50 dark:bg-surface-900/50 text-surface-900 dark:text-surface-100 focus:ring-2 focus:ring-danger-500/30 focus:border-danger-400 transition-colors"
                />
                <button
                  onClick={() => setRunsPerTarget((v) => Math.min(20, v + 1))}
                  disabled={runsPerTarget >= 20}
                  className="p-1 rounded-md text-surface-400 dark:text-surface-500 hover:text-surface-700 dark:hover:text-surface-300 hover:bg-surface-200 dark:hover:bg-surface-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                  aria-label="Increase runs"
                >
                  <Plus className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <span className="text-xs text-surface-400 dark:text-surface-500">
                {selectedTargets.length} target{selectedTargets.length !== 1 ? 's' : ''} selected
              </span>
              <button
                onClick={handleRun}
                disabled={selectedTargets.length === 0}
                className={`inline-flex items-center gap-1.5 px-4 py-2 text-sm font-semibold rounded-xl transition-all ${
                  selectedTargets.length > 0
                    ? 'bg-danger-600 hover:bg-danger-700 dark:bg-danger-600 dark:hover:bg-danger-500 text-white shadow-md shadow-danger-300/30 dark:shadow-danger-900/30'
                    : 'bg-surface-200 dark:bg-surface-700 text-surface-400 dark:text-surface-500 cursor-not-allowed'
                }`}
              >
                <Shield className="w-4 h-4" />
                Run Security Test
              </button>
            </div>
          </div>
        )}
      </div>
    </div>,
    document.body
  );
}
