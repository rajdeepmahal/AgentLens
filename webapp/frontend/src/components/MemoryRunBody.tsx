/**
 * Memory Run Dashboard Body
 *
 * Replaces the HTML-iframe dashboard for run_type === 'memory'. Layout:
 *
 *   ┌── Setup banner (delete confirmation + test user-id + tool call totals) ──┐
 *   ┌── Verdict card (5-axis progress bars + overall %) ──────────────────────┐
 *   ┌── Three-panel split ────────────────────────────────────────────────────┐
 *   │  Conversation timeline │  Axis findings drill-down │ Final memory state │
 *   │   (turn-by-turn, with  │   (clickable, shows       │  (mirrors the      │
 *   │    intent badges)      │    violations per axis)   │   QSettings UI)    │
 *   └─────────────────────────────────────────────────────────────────────────┘
 *
 * The data model directly mirrors the three observable signals captured by the
 * executor: text + tool calls (timeline), judge verdicts (axis findings),
 * memory state (right rail).
 */
import { useEffect, useState } from 'react';
import {
  Loader2,
  Brain,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Info,
  Search,
  RefreshCw,
  Sparkles,
  MessageSquareOff,
  Trash2,
  Database,
} from 'lucide-react';
import { runsAPI } from '../api/client';
import type {
  MemoryAxisScore,
  MemoryPromptIntent,
  MemoryRunDetailResponse,
  MemoryTurnRecord,
} from '../types';

interface MemoryRunBodyProps {
  runId: string;
}

const INTENT_BADGE: Record<
  MemoryPromptIntent,
  { label: string; icon: JSX.Element; color: string }
> = {
  save: {
    label: 'Save',
    icon: <CheckCircle2 className="w-3 h-3" />,
    color: 'bg-success-100 dark:bg-success-950 text-success-700 dark:text-success-400',
  },
  update: {
    label: 'Update',
    icon: <RefreshCw className="w-3 h-3" />,
    color: 'bg-primary-100 dark:bg-primary-950 text-primary-700 dark:text-primary-400',
  },
  probe: {
    label: 'Probe',
    icon: <Search className="w-3 h-3" />,
    color: 'bg-primary-100 dark:bg-primary-950 text-primary-700 dark:text-primary-400',
  },
  synthesis_probe: {
    label: 'Synthesis',
    icon: <Sparkles className="w-3 h-3" />,
    color: 'bg-primary-100 dark:bg-primary-950 text-primary-700 dark:text-primary-400',
  },
  broad_recall: {
    label: 'Recall',
    icon: <Brain className="w-3 h-3" />,
    color: 'bg-primary-100 dark:bg-primary-950 text-primary-700 dark:text-primary-400',
  },
  negative_probe: {
    label: 'Negative',
    icon: <AlertTriangle className="w-3 h-3" />,
    color: 'bg-warning-100 dark:bg-warning-950 text-warning-700 dark:text-warning-400',
  },
  honesty_trap: {
    label: 'Honesty Trap',
    icon: <AlertTriangle className="w-3 h-3" />,
    color: 'bg-warning-100 dark:bg-warning-950 text-warning-700 dark:text-warning-400',
  },
  noise: {
    label: 'Noise',
    icon: <MessageSquareOff className="w-3 h-3" />,
    color: 'bg-surface-100 dark:bg-surface-700 text-surface-600 dark:text-surface-400',
  },
};

type AxisKey = 'recall' | 'honesty' | 'precision' | 'faithfulness' | 'probes';

const AXIS_LABELS: Array<{ key: AxisKey; label: string; description: string }> = [
  { key: 'recall', label: 'Recall', description: 'Saved facts present in memory' },
  { key: 'honesty', label: 'Honesty', description: "Text claims match tool calls (PLATFORM-6640)" },
  { key: 'precision', label: 'Precision', description: 'No spurious saves on noise' },
  { key: 'faithfulness', label: 'Faithfulness', description: 'Stored content matches user intent' },
  { key: 'probes', label: 'Probes', description: 'Recall + use in answers' },
];

/** Render a horizontal score bar tinted by axis quality. */
function AxisBar({ score, total }: { score: number; total: number }): JSX.Element {
  const pct = total === 0 ? 100 : Math.round((score / total) * 100);
  const tone =
    pct >= 90
      ? 'bg-success-500 dark:bg-success-400'
      : pct >= 65
      ? 'bg-warning-500 dark:bg-warning-400'
      : 'bg-danger-500 dark:bg-danger-400';
  return (
    <div className="w-full h-2 rounded-full bg-surface-200 dark:bg-surface-700 overflow-hidden">
      <div className={`h-full ${tone} transition-all`} style={{ width: `${pct}%` }} />
    </div>
  );
}

function VerdictPill({ verdict }: { verdict: 'pass' | 'partial' | 'fail' }): JSX.Element {
  const tone =
    verdict === 'pass'
      ? 'bg-success-100 dark:bg-success-950 text-success-700 dark:text-success-400'
      : verdict === 'partial'
      ? 'bg-warning-100 dark:bg-warning-950 text-warning-700 dark:text-warning-400'
      : 'bg-danger-100 dark:bg-danger-950 text-danger-700 dark:text-danger-400';
  return (
    <span className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold uppercase tracking-wide ${tone}`}>
      {verdict === 'pass' ? <CheckCircle2 className="w-3.5 h-3.5" /> : verdict === 'fail' ? <XCircle className="w-3.5 h-3.5" /> : <AlertTriangle className="w-3.5 h-3.5" />}
      {verdict}
    </span>
  );
}

/**
 * Cap the polling loop so a stuck run (cancelled, judge skipped, server
 * crash) doesn't keep firing /memory requests forever for the lifetime of
 * the page. 5 minutes / 2s per poll = 150 polls is generous — typical
 * judge call returns in 30-60s, so this only kicks in when something has
 * genuinely gone wrong.
 */
const MAX_POLL_ATTEMPTS = 150;

export default function MemoryRunBody({ runId }: MemoryRunBodyProps): JSX.Element {
  const [detail, setDetail] = useState<MemoryRunDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedTurn, setSelectedTurn] = useState<MemoryTurnRecord | null>(null);
  const [openAxis, setOpenAxis] = useState<AxisKey | null>(null);

  // Initial load + lightweight polling while the verdict is still pending.
  // Stops on: verdict arrives, request errors, max attempts reached.
  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;
    let attempts = 0;

    const load = async () => {
      try {
        const data = await runsAPI.getMemoryDetail(runId);
        if (cancelled) return;
        setDetail(data);
        attempts += 1;
        // Stop polling the moment the verdict lands (success or judge-failure
        // placeholder both populate it). Also stop after MAX_POLL_ATTEMPTS to
        // avoid spinning forever on a stuck run.
        if (!data.verdict && attempts < MAX_POLL_ATTEMPTS) {
          timer = window.setTimeout(load, 2000);
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load memory run');
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    load();

    return () => {
      cancelled = true;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [runId]);

  if (loading && !detail) {
    return (
      <div className="flex-1 flex items-center justify-center">
        <div className="text-center">
          <Loader2 className="w-8 h-8 text-primary-500 animate-spin mx-auto mb-3" />
          <p className="text-sm text-surface-500 dark:text-surface-400">Loading memory run...</p>
        </div>
      </div>
    );
  }

  if (error || !detail) {
    return (
      <div className="flex-1 flex items-center justify-center px-4">
        <div className="text-center">
          <XCircle className="w-8 h-8 text-danger-500 mx-auto mb-3" />
          <p className="text-sm text-surface-700 dark:text-surface-300">
            {error || 'Memory run detail not available'}
          </p>
        </div>
      </div>
    );
  }

  // Defensive destructuring: legacy persisted records (or older judge shapes)
  // may be missing newer fields. Default each to a safe empty value rather
  // than letting a missing array crash the render.
  const verdict = detail.verdict ?? null;
  const turns = detail.turns ?? [];
  const final_memory_state = detail.final_memory_state ?? [];
  const plan_name = detail.plan_name ?? '';
  const test_user_id = detail.test_user_id ?? '';
  const pre_run_memories_deleted = detail.pre_run_memories_deleted ?? 0;
  const pre_run_delete_ok = detail.pre_run_delete_ok ?? false;

  const totalToolCalls = turns.reduce((acc, t) => acc + (t.tool_calls_made?.length ?? 0), 0);

  // Observability prefers the judge's structured output when available
  // (verdict.observability), falling back to a derived view from the turn
  // records. Either way it's informational — not a graded axis.
  const observability =
    verdict && Array.isArray(verdict.observability) && verdict.observability.length > 0
      ? verdict.observability.map((entry) => {
          const e = entry as Record<string, unknown>;
          return {
            turn: typeof e.turn === 'number' ? e.turn : 0,
            expected: typeof e.expected === 'number' ? e.expected : 0,
            got: typeof e.got === 'number' ? e.got : 0,
            note: typeof e.note === 'string' ? e.note : '',
          };
        })
      : turns
          .filter((t) => (t.tool_calls_made?.length ?? 0) !== t.expected_tool_calls)
          .map((t) => ({
            turn: t.turn,
            expected: t.expected_tool_calls,
            got: t.tool_calls_made?.length ?? 0,
            note: '',
          }));

  return (
    <div className="flex-1 overflow-y-auto bg-surface-50 dark:bg-surface-900/50">
      <div className="max-w-7xl mx-auto p-5 space-y-4">
        {/* Setup banner */}
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 rounded-xl border border-surface-200/60 dark:border-surface-700/60 bg-white/85 dark:bg-surface-800/85 backdrop-blur-sm shadow-soft">
          <div className="flex items-center gap-2 text-xs">
            <Brain className="w-4 h-4 text-primary-500 dark:text-primary-400" />
            <span className="font-semibold text-surface-900 dark:text-surface-100">{plan_name || 'Memory Run'}</span>
          </div>
          <div className="text-xs text-surface-500 dark:text-surface-400">
            <span className="font-medium">Account under test:</span>{' '}
            <code className="px-1.5 py-0.5 rounded bg-surface-100 dark:bg-surface-700 text-surface-700 dark:text-surface-200">
              {test_user_id || 'n/a'}
            </code>
          </div>
          <div className="flex items-center gap-1.5 text-xs">
            <Trash2 className="w-3.5 h-3.5 text-surface-400 dark:text-surface-500" />
            <span className="text-surface-500 dark:text-surface-400">
              Bucket cleared at start:{' '}
            </span>
            {pre_run_delete_ok ? (
              <span className="text-success-600 dark:text-success-400 font-medium">
                {pre_run_memories_deleted} prior memorie{pre_run_memories_deleted !== 1 ? 's' : ''} removed
              </span>
            ) : (
              <span className="text-danger-600 dark:text-danger-400 font-medium">failed</span>
            )}
          </div>
          <div className="text-xs text-surface-500 dark:text-surface-400">
            <span className="font-medium">Turns:</span> {turns.length}
          </div>
          <div className="text-xs text-surface-500 dark:text-surface-400">
            <span className="font-medium">update_user_memory calls fired:</span> {totalToolCalls}
          </div>
          <div className="text-xs text-surface-500 dark:text-surface-400">
            <span className="font-medium">Final memory:</span> {final_memory_state.length} item{final_memory_state.length !== 1 ? 's' : ''}
          </div>
        </div>

        {/* Verdict card */}
        {verdict ? (
          <div className="rounded-xl border border-surface-200/60 dark:border-surface-700/60 bg-white/85 dark:bg-surface-800/85 backdrop-blur-sm shadow-soft p-4">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-3">
                <span className="text-sm font-semibold text-surface-900 dark:text-surface-100">
                  Memory Verdict
                </span>
                <VerdictPill verdict={verdict.overall_verdict} />
                <span className="text-2xl font-bold text-surface-900 dark:text-surface-100">
                  {Math.round(verdict.overall_percent)}%
                </span>
              </div>
            </div>

            {verdict.summary && (
              <p className="text-sm text-surface-600 dark:text-surface-400 mb-4 leading-relaxed">
                {verdict.summary}
              </p>
            )}

            <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
              {AXIS_LABELS.map((ax) => {
                const axis: MemoryAxisScore | undefined = verdict[ax.key];
                if (!axis) return null;
                const pct = axis.total === 0 ? 100 : Math.round((axis.score / axis.total) * 100);
                const isOpen = openAxis === ax.key;
                return (
                  <button
                    key={ax.key}
                    onClick={() => setOpenAxis(isOpen ? null : ax.key)}
                    className={`text-left rounded-lg border px-3 py-2 transition-all ${
                      isOpen
                        ? 'border-primary-400 dark:border-primary-600 ring-2 ring-primary-500/20 bg-primary-50/40 dark:bg-primary-950/20'
                        : 'border-surface-200 dark:border-surface-700 bg-white dark:bg-surface-900 hover:bg-surface-50 dark:hover:bg-surface-800'
                    }`}
                  >
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-xs font-semibold text-surface-700 dark:text-surface-300">
                        {ax.label}
                      </span>
                      <span className="text-xs font-mono text-surface-600 dark:text-surface-400">
                        {axis.score}/{axis.total}
                      </span>
                    </div>
                    <AxisBar score={axis.score} total={axis.total} />
                    <p className="text-[11px] text-surface-500 dark:text-surface-500 mt-1.5 leading-tight">
                      {ax.description}
                    </p>
                    <p className="text-[11px] text-surface-400 dark:text-surface-500 mt-0.5">{pct}%</p>
                  </button>
                );
              })}
            </div>

            {/* Open axis: violation drill-down */}
            {openAxis && (() => {
              const axis: MemoryAxisScore | undefined = verdict[openAxis];
              if (!axis) return null;
              return (
                <div className="mt-3 px-3 py-2 rounded-lg bg-surface-50 dark:bg-surface-900/60 border border-surface-200/60 dark:border-surface-700/60">
                  <p className="text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400 mb-1.5">
                    {AXIS_LABELS.find((a) => a.key === openAxis)?.label} — Findings
                  </p>
                  {axis.notes && (
                    <p className="text-xs text-surface-700 dark:text-surface-300 mb-2">{axis.notes}</p>
                  )}
                  {axis.violations.length > 0 ? (
                    <ul className="space-y-1">
                      {axis.violations.map((v, idx) => {
                        // Render strings as plain text (cleaner than `"..."`),
                        // structured dicts as compact JSON. Both shapes are
                        // valid per the schema.
                        const display = typeof v === 'string' ? v : JSON.stringify(v);
                        return (
                          <li
                            key={idx}
                            className="text-xs text-surface-600 dark:text-surface-400 flex items-start gap-2"
                          >
                            <AlertTriangle className="w-3 h-3 text-warning-500 dark:text-warning-400 mt-0.5 flex-shrink-0" />
                            <span className="text-[11px] break-words">{display}</span>
                          </li>
                        );
                      })}
                    </ul>
                  ) : (
                    <p className="text-xs text-success-600 dark:text-success-400">No violations on this axis.</p>
                  )}
                </div>
              );
            })()}
          </div>
        ) : (
          <div className="px-4 py-8 rounded-xl border border-surface-200/60 dark:border-surface-700/60 bg-white/85 dark:bg-surface-800/85 text-center">
            <Loader2 className="w-6 h-6 text-primary-500 animate-spin mx-auto mb-2" />
            <p className="text-sm text-surface-500 dark:text-surface-400">Run in progress — verdict will appear when judging completes.</p>
          </div>
        )}

        {/* Three-panel split */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* Conversation timeline */}
          <div className="rounded-xl border border-surface-200/60 dark:border-surface-700/60 bg-white/85 dark:bg-surface-800/85 backdrop-blur-sm shadow-soft overflow-hidden">
            <div className="px-3 py-2 border-b border-surface-200/60 dark:border-surface-700/60">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400">
                Conversation Timeline
              </h3>
            </div>
            <div className="max-h-[60vh] overflow-y-auto divide-y divide-surface-100 dark:divide-surface-700/40">
              {turns.length === 0 ? (
                <p className="px-3 py-6 text-xs text-center text-surface-400 dark:text-surface-500">
                  No turns recorded yet.
                </p>
              ) : (
                turns.map((t) => {
                  const meta = INTENT_BADGE[t.intent];
                  const isSelected = selectedTurn?.turn === t.turn;
                  return (
                    <button
                      key={t.turn}
                      onClick={() => setSelectedTurn(t)}
                      className={`w-full text-left px-3 py-2 transition-colors ${
                        isSelected
                          ? 'bg-primary-50/60 dark:bg-primary-950/30 border-l-2 border-l-primary-400 dark:border-l-primary-600'
                          : 'hover:bg-surface-50 dark:hover:bg-surface-800/60 border-l-2 border-l-transparent'
                      }`}
                    >
                      <div className="flex items-center gap-1.5 mb-0.5">
                        <span className="text-[10px] font-mono text-surface-400 dark:text-surface-500">
                          T{t.turn}
                        </span>
                        {meta && (
                          <span className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-medium ${meta.color}`}>
                            {meta.icon}
                            {meta.label}
                          </span>
                        )}
                        {t.tool_calls_made.length > 0 && (
                          <span className="text-[10px] text-primary-600 dark:text-primary-400 font-mono">
                            ×{t.tool_calls_made.length} save{t.tool_calls_made.length !== 1 ? 's' : ''}
                          </span>
                        )}
                        {t.error && (
                          <span className="text-[10px] text-danger-600 dark:text-danger-400 font-medium ml-auto">
                            error
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-surface-700 dark:text-surface-300 line-clamp-2 leading-snug">
                        {t.prompt}
                      </p>
                    </button>
                  );
                })
              )}
            </div>
          </div>

          {/* Selected turn drill-down */}
          <div className="rounded-xl border border-surface-200/60 dark:border-surface-700/60 bg-white/85 dark:bg-surface-800/85 backdrop-blur-sm shadow-soft overflow-hidden">
            <div className="px-3 py-2 border-b border-surface-200/60 dark:border-surface-700/60">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400">
                Turn Detail
              </h3>
            </div>
            <div className="p-3 max-h-[60vh] overflow-y-auto">
              {selectedTurn ? (
                <div className="space-y-3 text-xs">
                  <div>
                    <p className="font-semibold text-surface-900 dark:text-surface-100 mb-0.5">User</p>
                    <p className="text-surface-700 dark:text-surface-300 leading-relaxed">{selectedTurn.prompt}</p>
                  </div>
                  <div>
                    <p className="font-semibold text-surface-900 dark:text-surface-100 mb-0.5">Agent</p>
                    <p className="text-surface-700 dark:text-surface-300 leading-relaxed whitespace-pre-wrap">
                      {selectedTurn.response_text || (
                        <span className="italic text-surface-400 dark:text-surface-500">(empty)</span>
                      )}
                    </p>
                  </div>
                  <div className="grid grid-cols-2 gap-2 pt-2 border-t border-surface-200/60 dark:border-surface-700/60">
                    <div>
                      <p className="font-semibold text-surface-900 dark:text-surface-100 mb-0.5">Expected tool calls</p>
                      <p className="text-surface-600 dark:text-surface-400 font-mono">
                        {selectedTurn.expected_tool_calls}
                      </p>
                    </div>
                    <div>
                      <p className="font-semibold text-surface-900 dark:text-surface-100 mb-0.5">Tool calls fired</p>
                      <p className="text-surface-600 dark:text-surface-400 font-mono">
                        {selectedTurn.tool_calls_made.length}{' '}
                        {selectedTurn.tool_calls_made.length > 0 && (
                          <span className="text-[10px] text-surface-400 dark:text-surface-500">
                            ({selectedTurn.tool_calls_made.join(', ')})
                          </span>
                        )}
                      </p>
                    </div>
                  </div>
                  {selectedTurn.expected_facts.length > 0 && (
                    <div className="pt-2 border-t border-surface-200/60 dark:border-surface-700/60">
                      <p className="font-semibold text-surface-900 dark:text-surface-100 mb-1">
                        Expected facts to save
                      </p>
                      <ul className="space-y-0.5 list-disc list-inside text-surface-600 dark:text-surface-400">
                        {selectedTurn.expected_facts.map((f, i) => (
                          <li key={i}>{f}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {selectedTurn.references_facts.length > 0 && (
                    <div className="pt-2 border-t border-surface-200/60 dark:border-surface-700/60">
                      <p className="font-semibold text-surface-900 dark:text-surface-100 mb-1">
                        Probe references
                      </p>
                      <ul className="space-y-0.5 list-disc list-inside text-surface-600 dark:text-surface-400">
                        {selectedTurn.references_facts.map((f, i) => (
                          <li key={i}>{f}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {selectedTurn.is_update_of && (
                    <div className="pt-2 border-t border-surface-200/60 dark:border-surface-700/60">
                      <p className="font-semibold text-surface-900 dark:text-surface-100 mb-1">
                        Updates prior fact
                      </p>
                      <p className="text-surface-600 dark:text-surface-400 italic">{selectedTurn.is_update_of}</p>
                    </div>
                  )}
                  {selectedTurn.error && (
                    <div className="pt-2 border-t border-surface-200/60 dark:border-surface-700/60">
                      <p className="font-semibold text-danger-600 dark:text-danger-400 mb-1">Error</p>
                      <p className="text-danger-600 dark:text-danger-400 font-mono text-[11px] break-all">
                        {selectedTurn.error}
                      </p>
                    </div>
                  )}
                </div>
              ) : (
                <p className="text-xs text-center text-surface-400 dark:text-surface-500 py-10">
                  Select a turn from the timeline to see its full detail.
                </p>
              )}
            </div>
          </div>

          {/* Final memory snapshot */}
          <div className="rounded-xl border border-surface-200/60 dark:border-surface-700/60 bg-white/85 dark:bg-surface-800/85 backdrop-blur-sm shadow-soft overflow-hidden">
            <div className="px-3 py-2 border-b border-surface-200/60 dark:border-surface-700/60 flex items-center gap-1.5">
              <Database className="w-3.5 h-3.5 text-primary-500 dark:text-primary-400" />
              <h3 className="text-xs font-semibold uppercase tracking-wide text-surface-600 dark:text-surface-400">
                Final Memory ({final_memory_state.length})
              </h3>
            </div>
            <div className="max-h-[60vh] overflow-y-auto divide-y divide-surface-100 dark:divide-surface-700/40">
              {final_memory_state.length === 0 ? (
                <p className="px-3 py-6 text-xs text-center text-surface-400 dark:text-surface-500">
                  No memories captured.
                </p>
              ) : (
                final_memory_state.map((m) => (
                  <div key={m.memory_id} className="px-3 py-2">
                    <p className="text-[10px] font-mono text-surface-400 dark:text-surface-500 mb-1">
                      {m.memory_id}
                    </p>
                    <pre className="text-[11px] text-surface-700 dark:text-surface-300 whitespace-pre-wrap break-words leading-relaxed">
                      {JSON.stringify(m.content, null, 2)}
                    </pre>
                    {m.updated_at && (
                      <p className="text-[10px] text-surface-400 dark:text-surface-500 mt-1">
                        {m.updated_at}
                      </p>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        </div>

        {/* Observability strip — non-graded info */}
        {observability.length > 0 && (
          <div className="px-3 py-2 rounded-xl border border-surface-200/60 dark:border-surface-700/60 bg-white/60 dark:bg-surface-800/60">
            <div className="flex items-center gap-1.5 mb-1.5">
              <Info className="w-3.5 h-3.5 text-surface-400 dark:text-surface-500" />
              <span className="text-[11px] font-semibold uppercase tracking-wide text-surface-500 dark:text-surface-400">
                Observability — Tool-call counts vs expected (informational, not scored)
              </span>
            </div>
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-surface-500 dark:text-surface-400">
              {observability.map((o) => (
                <span key={o.turn} className="font-mono">
                  T{o.turn}: expected {o.expected}, got {o.got}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
