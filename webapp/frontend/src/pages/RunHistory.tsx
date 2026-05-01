import { useState, useEffect, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  Loader2,
  AlertCircle,
  CheckCircle,
  XCircle,
  AlertTriangle,
  Clock,
  Trash2,
  ExternalLink,
  History,
} from 'lucide-react';
import { runsAPI } from '../api/client';
import type { TestRun } from '../types';

// ── Helpers ──────────────────────────────────────────────────

/** Format seconds into human-readable duration. */
function formatDuration(seconds?: number): string {
  if (!seconds) return '--';
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const mins = Math.floor(seconds / 60);
  const secs = Math.round(seconds % 60);
  return secs > 0 ? `${mins}m ${secs}s` : `${mins}m`;
}

/** Format ISO date string into a short time (e.g., "6:04 PM"). */
function formatTime(iso?: string): string {
  if (!iso) return '--';
  return new Date(iso).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
}

/** Get a YYYY-MM-DD date key from an ISO string (local timezone). */
function dateKey(iso: string): string {
  const d = new Date(iso);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

/** Format a YYYY-MM-DD key into a human-readable day label. */
function formatDayLabel(key: string): string {
  const [y, m, d] = key.split('-').map(Number);
  const date = new Date(y, m - 1, d);
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const yesterday = new Date(today.getTime() - 86400000);

  if (date.getTime() === today.getTime()) return 'Today';
  if (date.getTime() === yesterday.getTime()) return 'Yesterday';
  return date.toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' });
}

/** Group runs by day, preserving order (most recent day first). */
function groupByDay(runs: TestRun[]): { day: string; label: string; runs: TestRun[] }[] {
  const groups: Map<string, TestRun[]> = new Map();
  for (const run of runs) {
    const key = dateKey(run.created_at);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(run);
  }
  return Array.from(groups.entries()).map(([day, dayRuns]) => ({
    day,
    label: formatDayLabel(day),
    runs: dayRuns,
  }));
}

// ── Components ───────────────────────────────────────────────

function StatusBadge({ status }: { status: string }): JSX.Element {
  const config: Record<string, { icon: JSX.Element; label: string; classes: string }> = {
    completed: {
      icon: <CheckCircle className="w-3.5 h-3.5" />,
      label: 'Completed',
      classes: 'text-success-700 dark:text-success-400 bg-success-50 dark:bg-success-950/40 border-success-200 dark:border-success-800/60',
    },
    failed: {
      icon: <XCircle className="w-3.5 h-3.5" />,
      label: 'Failed',
      classes: 'text-danger-700 dark:text-danger-400 bg-danger-50 dark:bg-danger-950/40 border-danger-200 dark:border-danger-800/60',
    },
    running: {
      icon: <Loader2 className="w-3.5 h-3.5 animate-spin" />,
      label: 'Running',
      classes: 'text-primary-700 dark:text-primary-400 bg-primary-50 dark:bg-primary-950/40 border-primary-200 dark:border-primary-800/60',
    },
    pending: {
      icon: <Clock className="w-3.5 h-3.5" />,
      label: 'Pending',
      classes: 'text-surface-600 dark:text-surface-400 bg-surface-100 dark:bg-surface-800 border-surface-200 dark:border-surface-700',
    },
    cancelled: {
      icon: <AlertTriangle className="w-3.5 h-3.5" />,
      label: 'Cancelled',
      classes: 'text-warning-700 dark:text-warning-400 bg-warning-50 dark:bg-warning-950/40 border-warning-200 dark:border-warning-800/60',
    },
  };
  const c = config[status] ?? config.pending;

  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 text-xs font-medium rounded-full border ${c.classes}`}>
      {c.icon}
      {c.label}
    </span>
  );
}

// ── Page ─────────────────────────────────────────────────────

export default function RunHistory(): JSX.Element {
  const navigate = useNavigate();
  const [runs, setRuns] = useState<TestRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const dayGroups = useMemo(() => groupByDay(runs), [runs]);

  useEffect(() => {
    loadRuns();
  }, []);

  const loadRuns = async (): Promise<void> => {
    setLoading(true);
    setError(null);
    try {
      const data = await runsAPI.list(50);
      setRuns(data);
    } catch {
      setError('Failed to load run history.');
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (runId: string, e: React.MouseEvent): Promise<void> => {
    e.stopPropagation();
    if (deletingId) return;
    setDeletingId(runId);
    try {
      await runsAPI.delete(runId);
      setRuns((prev) => prev.filter((r) => r.id !== runId));
    } catch {
      // Silently fail — run might be active
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="flex flex-col h-[calc(100vh-3rem)] animate-fade-in">
      {/* Sub-header */}
      <div className="flex-shrink-0 h-10 px-4 flex items-center gap-3 border-b border-surface-200/60 dark:border-surface-700/50 bg-white/80 dark:bg-surface-900/80 backdrop-blur-sm">
        <button
          onClick={() => navigate('/')}
          aria-label="Back to home"
          className="p-1 rounded-lg text-surface-400 hover:text-surface-700 dark:hover:text-surface-200 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
        </button>
        <h1 className="font-f1-wide text-sm font-bold text-surface-800 dark:text-surface-100">
          Run History
        </h1>
        <span className="text-xs text-surface-400 dark:text-surface-500">
          {!loading && `${runs.length} run${runs.length !== 1 ? 's' : ''}`}
        </span>
      </div>

      {/* Content */}
      <div className="flex-1 overflow-y-auto">
        {loading ? (
          <div className="flex items-center justify-center py-24">
            <Loader2 className="w-6 h-6 text-primary-500 animate-spin" />
          </div>
        ) : error ? (
          <div className="flex flex-col items-center justify-center py-24 gap-3">
            <AlertCircle className="w-8 h-8 text-danger-400" />
            <p className="text-sm text-danger-600 dark:text-danger-400">{error}</p>
            <button onClick={loadRuns} className="text-xs font-medium text-primary-600 dark:text-primary-400 hover:underline">
              Retry
            </button>
          </div>
        ) : runs.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-24 gap-3">
            <History className="w-10 h-10 text-surface-300 dark:text-surface-600" />
            <p className="text-sm text-surface-500 dark:text-surface-400">No runs yet.</p>
            <p className="text-xs text-surface-400 dark:text-surface-500">Completed runs will appear here.</p>
          </div>
        ) : (
          <div className="max-w-4xl mx-auto px-4 py-4 space-y-6">
            {dayGroups.map((group) => (
              <section key={group.day}>
                {/* Day header */}
                <div className="flex items-center gap-3 mb-2 px-1">
                  <h2 className="text-xs font-semibold uppercase tracking-wide text-surface-500 dark:text-surface-400">
                    {group.label}
                  </h2>
                  <div className="flex-1 h-px bg-surface-200 dark:bg-surface-700" />
                  <span className="text-xs text-surface-400 dark:text-surface-500">
                    {group.runs.length} run{group.runs.length !== 1 ? 's' : ''}
                  </span>
                </div>

                {/* Runs for this day */}
                <div className="space-y-2">
                  {group.runs.map((run) => (
                    <button
                      key={run.id}
                      onClick={() => navigate(`/runs/${run.id}`)}
                      className="w-full text-left group rounded-xl border border-surface-200/60 dark:border-surface-700/60 bg-white/85 dark:bg-surface-800/85 backdrop-blur-sm shadow-soft hover:shadow-md hover:border-primary-300 dark:hover:border-primary-700 transition-all px-4 py-3"
                    >
                      <div className="flex items-center gap-3">
                        {/* Status */}
                        <div className="flex-shrink-0">
                          <StatusBadge status={run.status} />
                        </div>

                        {/* Run info */}
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="text-sm font-semibold text-surface-900 dark:text-surface-100 truncate">
                              {run.environment.toUpperCase()}
                            </span>
                            {run.run_type === 'security' && (
                              <span className="text-xs font-medium px-1.5 py-0.5 rounded bg-danger-100 dark:bg-danger-900 text-danger-600 dark:text-danger-400">
                                Security
                              </span>
                            )}
                            {run.run_type === 'memory' && (
                              <span className="text-xs font-medium px-1.5 py-0.5 rounded bg-primary-100 dark:bg-primary-900 text-primary-600 dark:text-primary-400">
                                Memory
                              </span>
                            )}
                            <span className="text-xs text-surface-400 dark:text-surface-500">
                              {run.llm_model}
                            </span>
                          </div>
                          <p className="text-xs text-surface-500 dark:text-surface-400 mt-0.5">
                            {run.total_scenarios} scenario{run.total_scenarios !== 1 ? 's' : ''}
                            {run.passed > 0 && <span className="text-success-600 dark:text-success-400 ml-1.5">{run.passed} passed</span>}
                            {run.failed > 0 && <span className="text-danger-600 dark:text-danger-400 ml-1.5">{run.failed} failed</span>}
                            {run.needs_review > 0 && <span className="text-warning-600 dark:text-warning-400 ml-1.5">{run.needs_review} review</span>}
                          </p>
                        </div>

                        {/* Time + duration */}
                        <div className="flex-shrink-0 text-right">
                          <p className="text-xs text-surface-500 dark:text-surface-400">
                            {formatTime(run.created_at)}
                          </p>
                          <p className="text-xs text-surface-400 dark:text-surface-500 mt-0.5">
                            {formatDuration(run.duration_seconds)}
                          </p>
                        </div>

                        {/* Hover actions */}
                        <div className="flex-shrink-0 flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                          <span
                            title="View details"
                            className="p-1.5 rounded-lg text-surface-400 hover:text-primary-600 dark:hover:text-primary-400 hover:bg-primary-50 dark:hover:bg-primary-950 transition-colors"
                          >
                            <ExternalLink className="w-3.5 h-3.5" />
                          </span>
                          {run.status !== 'running' && run.status !== 'pending' && (
                            <span
                              role="button"
                              tabIndex={0}
                              title="Delete run"
                              onClick={(e) => handleDelete(run.id, e)}
                              onKeyDown={(e) => { if (e.key === 'Enter') handleDelete(run.id, e as unknown as React.MouseEvent); }}
                              className={`p-1.5 rounded-lg text-surface-400 hover:text-danger-500 hover:bg-danger-50 dark:hover:bg-danger-950 transition-colors
                                ${deletingId === run.id ? 'opacity-50 pointer-events-none' : ''}`}
                            >
                              {deletingId === run.id ? (
                                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                              ) : (
                                <Trash2 className="w-3.5 h-3.5" />
                              )}
                            </span>
                          )}
                        </div>
                      </div>
                    </button>
                  ))}
                </div>
              </section>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
