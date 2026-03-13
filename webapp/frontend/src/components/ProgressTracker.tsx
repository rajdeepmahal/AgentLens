import { useState, useEffect, useRef, useCallback } from 'react';
import {
  CheckCircle,
  XCircle,
  AlertTriangle,
  Clock,
  Loader2,
  RefreshCw,
  TrendingUp,
  KeyRound,
  Play,
  ArrowRight,
  Settings,
  StopCircle,
} from 'lucide-react';
import { connectWebSocket, runsAPI } from '../api/client';
import type { WSEvent, ScenarioCompletedEvent, RunCompletedEvent, ScenarioResult } from '../types';
import runnerImg from '../assets/runner.apng';

// ── Rotating status phrases ─────────────────────────────────
const AUTH_PHRASES = [
  "🔐 Exchanging secret handshakes...",
  "🚪 Knocking on the server's door...",
  "🤝 Convincing the API we're legit...",
  "🎟️ Negotiating access tokens...",
  "🪄 Whispering the magic words...",
  "🎭 Almost through the velvet rope...",
];

const INIT_PHRASES = [
  "🔧 Warming up the test engines...",
  "📋 Briefing the scenarios...",
  "🧮 Calibrating the judgment matrix...",
  "🏗️ Loading the obstacle course...",
  "🤸 Stretching before the sprint...",
  "🃏 Shuffling the deck...",
];

const RUNNING_PHRASES = [
  "🧠 Watching the AI think really hard...",
  "🔬 Stress-testing the digital brain...",
  "👀 Poking the agent with tricky questions...",
  "🔍 Separating facts from hallucinations...",
  "🏎️ Running scenarios at ludicrous speed...",
  "🍳 Grilling Q-Agent on its answers...",
];

// ── Hooks & helpers ─────────────────────────────────────────
function useRotatingText(phrases: string[], intervalMs = 4000): string {
  const [index, setIndex] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setIndex(i => (i + 1) % phrases.length), intervalMs);
    return () => clearInterval(timer);
  }, [phrases.length, intervalMs]);
  return phrases[index];
}

function TypewriterText({ text, className }: { text: string; className?: string }): JSX.Element {
  return (
    <span className={className} key={text}>
      {text.split('').map((char, i) => (
        <span
          key={`${text}-${i}`}
          className="animate-typewriter"
          style={{ animationDelay: `${i * 35}ms`, animationFillMode: 'both' }}
        >
          {char}
        </span>
      ))}
    </span>
  );
}

interface ProgressTrackerProps {
  runId: string;
  totalScenarios: number;
  onComplete?: (results: RunCompletedEvent) => void;
  onViewDetails?: () => void;
  onCancel?: () => void;
}

interface ScenarioProgress {
  testrail_id: number;
  scenario_name: string;
  status: 'pending' | 'running' | 'passed' | 'failed' | 'needs_review' | 'skipped';
  duration_ms?: number;
  judge_verdict?: string;
  failure_type?: string;
  grounding_verdict?: string;
}

// ── Init phase step row ──────────────────────────────────────
function InitStep({
  icon: Icon,
  label,
  sublabel,
  state,
  errorText,
}: {
  icon: React.ElementType;
  label: string;
  sublabel?: string;
  state: 'done' | 'active' | 'pending' | 'failed';
  errorText?: string;
}) {
  return (
    <div className={`flex items-center gap-2.5 transition-opacity duration-300 ${state === 'pending' ? 'opacity-35' : 'opacity-100'}`}>
      <div className={`w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0 border ${
        state === 'failed' ? 'bg-danger-50 dark:bg-danger-950 border-danger-200 dark:border-danger-800' : 'bg-surface-50 dark:bg-surface-800 border-surface-200 dark:border-surface-600'
      }`}>
        {state === 'done' ? (
          <CheckCircle className="w-4 h-4 text-success-500" />
        ) : state === 'active' ? (
          <Loader2 className="w-4 h-4 text-primary-500 animate-spin" />
        ) : state === 'failed' ? (
          <XCircle className="w-4 h-4 text-danger-500" />
        ) : (
          <Icon className="w-4 h-4 text-surface-300" />
        )}
      </div>
      <div className="flex-1 min-w-0">
        <p className={`text-sm font-medium leading-tight ${
          state === 'done' ? 'text-surface-500' :
          state === 'active' ? 'text-surface-900 dark:text-surface-100' :
          state === 'failed' ? 'text-danger-700 dark:text-danger-400' :
          'text-surface-400'
        }`}>
          {state === 'failed' ? (errorText || 'Failed') : label}
        </p>
        {sublabel && state === 'active' && (
          <p className="text-xs text-warning-500 dark:text-warning-400 mt-0.5">
            <TypewriterText text={sublabel} />
          </p>
        )}
      </div>
      {state === 'done' && (
        <span className="text-sm text-success-500 font-medium flex-shrink-0">Done</span>
      )}
      {state === 'failed' && (
        <span className="text-sm text-danger-500 font-medium flex-shrink-0">Failed</span>
      )}
    </div>
  );
}

export default function ProgressTracker({ runId, totalScenarios: initialTotal, onComplete, onViewDetails, onCancel }: ProgressTrackerProps) {
  const authPhrase = useRotatingText(AUTH_PHRASES, 4000);
  const initPhrase = useRotatingText(INIT_PHRASES, 4000);
  const runningPhrase = useRotatingText(RUNNING_PHRASES, 5000);

  const [scenarios, setScenarios] = useState<Map<string, ScenarioProgress>>(new Map());
  const [completedCount, setCompletedCount] = useState(0);
  const [isCancelling, setIsCancelling] = useState(false);
  // Backend broadcasts the definitive total (after run_count expansion) in run_started.
  // Use the prop as a starting estimate, then override with the backend value.
  const [totalScenarios, setTotalScenarios] = useState(initialTotal);
  const [runStatus, setRunStatus] = useState<'connecting' | 'running' | 'completed' | 'failed' | 'error'>('connecting');
  const [authDone, setAuthDone] = useState(false);
  const [summary, setSummary] = useState<RunCompletedEvent | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const pollIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  // Track whether any scenario ever started — if not, failure happened during init
  const hadScenariosRef = useRef(false);
  // Stable ref for onComplete to avoid recreating pollRunStatus on every render
  const onCompleteRef = useRef(onComplete);
  onCompleteRef.current = onComplete;
  // Guard: ensure onComplete is only fired once (WS + polling can both detect terminal state)
  const didCompleteRef = useRef(false);
  // Prevent concurrent poll calls from overlapping
  const isPollingRef = useRef(false);
  // Guard: only do one catch-up detail fetch per mount (for rerun / late WS connect)
  const catchUpDoneRef = useRef(false);

  const pollRunStatus = useCallback(async () => {
    if (didCompleteRef.current) return; // already handled
    if (isPollingRef.current) return; // another poll is in-flight
    isPollingRef.current = true;
    try {
      const status = await runsAPI.getStatus(runId);
      // Always sync total from backend (handles run_count expansion)
      if (status.total_scenarios > 0) {
        setTotalScenarios(status.total_scenarios);
      }
      // If any scenarios have completed, auth is definitely done.
      // Use setCompletedCount with Math.max to never regress below WS-driven values.
      const scenarioProgress = status.passed + status.failed + status.needs_review + status.skipped;
      if (scenarioProgress > 0) {
        setAuthDone(true);
        setCompletedCount(prev => Math.max(prev, scenarioProgress));
      }
      // One-time catch-up: if WS missed early events (e.g. rerun), backfill
      // scenario results from the full detail endpoint ONCE, then let WS take over.
      if (status.status === 'running' && scenarioProgress > 0 && !catchUpDoneRef.current) {
        catchUpDoneRef.current = true;
        try {
          const detail = await runsAPI.get(runId);
          const results: ScenarioResult[] = detail.results ?? [];
          if (results.length > 0) {
            hadScenariosRef.current = true;
            setScenarios(prev => {
              if (prev.size >= results.length) return prev;
              const next = new Map(prev);
              for (const r of results) {
                const iteration = r.iteration || 1;
                const key = `${r.testrail_id}_${iteration}`;
                if (!next.has(key)) {
                  next.set(key, {
                    testrail_id: r.testrail_id,
                    scenario_name: iteration > 1 ? `${r.scenario_name} #${iteration}` : r.scenario_name,
                    status: (r.status === 'error' ? 'failed' : r.status) as ScenarioProgress['status'],
                    duration_ms: r.duration_ms,
                    judge_verdict: r.judge_verdict,
                    failure_type: r.failure_type,
                    grounding_verdict: r.grounding_result?.verdict,
                  });
                }
              }
              return next;
            });
          }
        } catch {
          // Detail fetch failed — WS will deliver future events
        }
      }
      if (status.status === 'failed' || status.status === 'completed' || status.status === 'cancelled') {
        setRunStatus(status.status === 'completed' ? 'completed' : 'failed');
        // Only mark auth done if scenarios actually ran (avoids masking auth failures)
        const totalProgress = status.passed + status.failed + status.needs_review + status.skipped;
        if (totalProgress > 0) {
          setAuthDone(true);
        }
        setCompletedCount(totalProgress);
        if (status.status !== 'completed') {
          setErrorMessage(prev => prev || 'Test run failed');
        }

        // Fetch full run details to backfill scenario results that may have
        // been missed by the WebSocket (race: run finished before WS connected).
        try {
          const detail = await runsAPI.get(runId);
          const results: ScenarioResult[] = detail.results ?? [];
          if (results.length > 0) {
            setScenarios(prev => {
              if (prev.size >= results.length) return prev;
              const next = new Map(prev);
              for (const r of results) {
                const iteration = r.iteration || 1;
                const key = `${r.testrail_id}_${iteration}`;
                if (!next.has(key)) {
                  next.set(key, {
                    testrail_id: r.testrail_id,
                    scenario_name: iteration > 1 ? `${r.scenario_name} #${iteration}` : r.scenario_name,
                    status: (r.status === 'error' ? 'failed' : r.status) as ScenarioProgress['status'],
                    duration_ms: r.duration_ms,
                    judge_verdict: r.judge_verdict,
                    failure_type: r.failure_type,
                    grounding_verdict: r.grounding_result?.verdict,
                  });
                }
              }
              return next;
            });
          }
        } catch {
          // Detail fetch failed — summary from status poll is still shown
        }

        // Build summary from polled data if WS never delivered run_completed
        setSummary(prev => prev ?? {
          type: 'run_completed' as const,
          run_id: runId,
          status: status.status,
          total_scenarios: status.total_scenarios,
          passed: status.passed,
          failed: status.failed,
          needs_review: status.needs_review,
          skipped: status.skipped,
          duration_seconds: status.duration_seconds ?? 0,
        });

        if (pollIntervalRef.current) {
          clearInterval(pollIntervalRef.current);
          pollIntervalRef.current = null;
        }

        // Notify parent (once only — WS, polling, and onclose can all detect terminal state)
        if (!didCompleteRef.current) {
          didCompleteRef.current = true;
          onCompleteRef.current?.({
            type: 'run_completed',
            run_id: runId,
            status: status.status,
            total_scenarios: status.total_scenarios,
            passed: status.passed,
            failed: status.failed,
            needs_review: status.needs_review,
            skipped: status.skipped,
            duration_seconds: status.duration_seconds ?? 0,
          });
        }
      }
    } catch (err) {
      console.error('Failed to poll run status:', err);
    } finally {
      isPollingRef.current = false;
    }
  }, [runId]);

  // Reset all transient state when runId changes so the component starts clean
  useEffect(() => {
    didCompleteRef.current = false;
    hadScenariosRef.current = false;
    isPollingRef.current = false;
    catchUpDoneRef.current = false;
    setScenarios(new Map());
    setCompletedCount(0);
    setIsCancelling(false);
    setRunStatus('connecting');
    setAuthDone(false);
    setSummary(null);
    setErrorMessage(null);
    setTotalScenarios(initialTotal);
  }, [runId, initialTotal]);

  useEffect(() => {
    let reconnectTimeout: ReturnType<typeof setTimeout> | null = null;
    let pollRampTimeout: ReturnType<typeof setTimeout> | null = null;
    let reconnectAttempts = 0;
    let disposed = false;

    const createWs = (): void => {
      if (disposed || didCompleteRef.current) return;

      const ws = connectWebSocket(runId, handleMessage);
      wsRef.current = ws;

      ws.onopen = () => {
        reconnectAttempts = 0;
        setRunStatus('running');
        // Immediate poll to catch up on events missed before WS connected
        pollRunStatus();
        // Fast polling for the first 6 seconds (every 1s) to catch rapid runs,
        // then switch to normal 3s interval
        if (!pollIntervalRef.current) {
          pollIntervalRef.current = setInterval(pollRunStatus, 1000);
          pollRampTimeout = setTimeout(() => {
            if (disposed || didCompleteRef.current) return;
            if (pollIntervalRef.current) {
              clearInterval(pollIntervalRef.current);
              pollIntervalRef.current = setInterval(pollRunStatus, 3000);
            }
          }, 6000);
        }
      };

      ws.onclose = () => {
        if (disposed || didCompleteRef.current) return;
        pollRunStatus();
        // Reconnect with exponential backoff (1s, 2s, 4s, max 8s)
        const delay = Math.min(1000 * Math.pow(2, reconnectAttempts), 8000);
        reconnectAttempts++;
        reconnectTimeout = setTimeout(createWs, delay);
      };

      ws.onerror = () => {
        // onclose fires after onerror, reconnection handled there
      };
    };

    createWs();

    return () => {
      disposed = true;
      if (reconnectTimeout) clearTimeout(reconnectTimeout);
      if (pollRampTimeout) clearTimeout(pollRampTimeout);
      wsRef.current?.close();
      if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
    };
  }, [runId, pollRunStatus]);

  const handleMessage = (data: WSEvent) => {
    switch (data.type) {
      case 'run_started':
        setRunStatus('running');
        // Backend sends the definitive total after run_count expansion
        if (data.total_scenarios) {
          setTotalScenarios(data.total_scenarios);
        }
        break;

      case 'auth_completed':
        setAuthDone(true);
        break;

      case 'scenario_started':
        hadScenariosRef.current = true;
        setScenarios(prev => {
          const next = new Map(prev);
          const iteration = data.iteration || 1;
          const key = `${data.testrail_id}_${iteration}`;
          next.set(key, {
            testrail_id: data.testrail_id,
            scenario_name: iteration > 1 ? `${data.scenario_name} #${iteration}` : data.scenario_name,
            status: 'running',
          });
          return next;
        });
        break;

      case 'scenario_completed': {
        const completed = data as ScenarioCompletedEvent;
        const iteration = completed.iteration || 1;
        const key = `${completed.testrail_id}_${iteration}`;
        setScenarios(prev => {
          const next = new Map(prev);
          next.set(key, {
            testrail_id: completed.testrail_id,
            scenario_name: iteration > 1 ? `${completed.scenario_name} #${iteration}` : completed.scenario_name,
            status: completed.status as ScenarioProgress['status'],
            duration_ms: completed.duration_ms,
            judge_verdict: completed.judge_verdict,
            failure_type: completed.failure_type,
            grounding_verdict: completed.grounding_verdict,
          });
          return next;
        });
        setCompletedCount(completed.completed_count);
        break;
      }

      case 'run_completed': {
        const runCompleted = data as RunCompletedEvent;
        setRunStatus(runCompleted.status === 'completed' ? 'completed' : 'failed');
        setSummary(runCompleted);
        const wsError = (data as { error?: string }).error;
        if (runCompleted.status !== 'completed' && wsError) {
          setErrorMessage(wsError);
        }
        if (pollIntervalRef.current) {
          clearInterval(pollIntervalRef.current);
          pollIntervalRef.current = null;
        }
        if (!didCompleteRef.current) {
          didCompleteRef.current = true;
          onCompleteRef.current?.(runCompleted);
        }
        break;
      }
    }
  };

  const getStatusIcon = (status: ScenarioProgress['status']) => {
    switch (status) {
      case 'passed':      return <CheckCircle className="w-4 h-4 text-success-500" />;
      case 'failed':      return <XCircle className="w-4 h-4 text-danger-500" />;
      case 'needs_review':return <AlertTriangle className="w-4 h-4 text-warning-500" />;
      case 'skipped':     return <Clock className="w-4 h-4 text-surface-400" />;
      case 'running':     return <Settings className="w-4 h-4 text-primary-500 animate-spin" />;
      default:            return <div className="w-4 h-4 rounded-full border-2 border-surface-200" />;
    }
  };

  const getRowStyles = (status: ScenarioProgress['status']) => {
    switch (status) {
      case 'passed':       return 'border-l-2 border-l-success-400 bg-success-50/40 dark:bg-success-950/40';
      case 'failed':       return 'border-l-2 border-l-danger-400 bg-danger-50/40 dark:bg-danger-950/40';
      case 'needs_review': return 'border-l-2 border-l-warning-400 bg-warning-50/40 dark:bg-warning-950/40';
      case 'running':      return 'border-l-2 border-l-primary-400 bg-primary-50/40 dark:bg-primary-950/40';
      default:             return 'border-l-2 border-l-surface-100 dark:border-l-surface-700';
    }
  };

  const progressPercent = totalScenarios > 0
    ? Math.round((completedCount / totalScenarios) * 100)
    : 0;

  const handleCancel = async (): Promise<void> => {
    setIsCancelling(true);
    try {
      await runsAPI.cancel(runId);
      // Immediately transition to terminal state so the UI updates
      // without waiting for WebSocket or polling to detect it.
      setRunStatus('failed');
      setSummary(prev => prev ?? {
        type: 'run_completed' as const,
        run_id: runId,
        status: 'cancelled',
        total_scenarios: totalScenarios,
        passed: 0,
        failed: 0,
        needs_review: 0,
        skipped: 0,
        duration_seconds: 0,
      });
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
        pollIntervalRef.current = null;
      }
      didCompleteRef.current = true;
      wsRef.current?.close();
      // Notify parent so it can unlock the UI (e.g., isRunActive = false)
      const cancelledEvent: RunCompletedEvent = {
        type: 'run_completed',
        run_id: runId,
        status: 'cancelled',
        total_scenarios: totalScenarios,
        passed: 0,
        failed: 0,
        needs_review: 0,
        skipped: 0,
        duration_seconds: 0,
      };
      onCompleteRef.current?.(cancelledEvent);
      onCancel?.();
    } catch (err) {
      console.error('Failed to cancel:', err);
      setIsCancelling(false);
    }
  };

  const isFailed = runStatus === 'failed' || runStatus === 'error';
  const isInit = runStatus === 'connecting' || (runStatus === 'running' && scenarios.size === 0);
  // Show init steps also when failed during init (no scenarios ever started)
  const showInitSteps = isInit || (isFailed && !hadScenariosRef.current && scenarios.size === 0);
  const isIndeterminate = isInit || (runStatus === 'running' && completedCount === 0);

  const sortedScenarios = Array.from(scenarios.entries())
    .map(([key, val]) => ({ ...val, _key: key }))
    .sort((a, b) => {
      if (a.status === 'running' && b.status !== 'running') return -1;
      if (b.status === 'running' && a.status !== 'running') return 1;
      return a._key.localeCompare(b._key, undefined, { numeric: true });
    });

  // Determine init step states — show failure on the right step
  const authState: 'done' | 'active' | 'pending' | 'failed' =
    isFailed && scenarios.size === 0 && !authDone ? 'failed' :
    authDone || scenarios.size > 0 ? 'done' :
    runStatus === 'connecting' || runStatus === 'running' ? 'active' :
    'done';

  const executionState: 'done' | 'active' | 'pending' | 'failed' =
    scenarios.size > 0 ? 'done' :
    isFailed && authDone ? 'failed' :
    authDone ? 'active' :
    'pending';

  return (
    <div className="space-y-4">
      {/* Error — only show when NOT in init phase (init steps show the error inline) */}
      {errorMessage && !showInitSteps && (
        <div className="flex items-center gap-3 p-4 bg-danger-50 dark:bg-danger-950 border border-danger-200 dark:border-danger-800 rounded-xl animate-fade-in">
          <XCircle className="w-5 h-5 text-danger-500 flex-shrink-0" />
          <p className="text-sm text-danger-700 dark:text-danger-300 flex-1">{errorMessage}</p>
          <button onClick={pollRunStatus} className="btn-ghost text-danger-600 text-sm">
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Progress card */}
      <div className="bg-white/85 dark:bg-surface-900/85 backdrop-blur-sm rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft p-4">

        {/* Header row */}
        <div className="flex items-center justify-between mb-4">
          <div>
            <p className={`text-sm font-semibold ${
              summary
                ? 'text-surface-900 dark:text-surface-100'
                : isFailed
                  ? 'text-surface-900 dark:text-surface-100'
                  : 'text-surface-900 dark:text-warning-300'
            }`}>
              {summary
                ? (summary.status === 'completed' ? 'Completed' : 'Failed')
                : isFailed
                  ? 'Failed'
                  : isInit
                    ? 'Preparing run…'
                    : 'Running tests'
              }
            </p>
            <p className={`text-xs mt-0.5 ${
              summary || isFailed
                ? 'text-surface-400 dark:text-surface-500'
                : 'text-warning-500 dark:text-warning-400'
            }`}>
              {summary
                ? (summary.duration_seconds > 0
                  ? `Finished in ${summary.duration_seconds >= 60
                      ? `${Math.floor(summary.duration_seconds / 60)}m ${Math.round(summary.duration_seconds % 60)}s`
                      : `${Math.round(summary.duration_seconds)}s`}`
                  : `${summary.total_scenarios} scenario${summary.total_scenarios !== 1 ? 's' : ''}`)
                : isFailed && showInitSteps
                  ? (errorMessage || 'Run failed during initialization')
                  : isInit
                    ? <TypewriterText text={initPhrase} />
                    : completedCount === 0 && scenarios.size > 0
                      ? <TypewriterText text={runningPhrase} />
                      : `${completedCount} of ${totalScenarios} completed`
              }
            </p>
          </div>
          <div className="flex items-center gap-3">
            {/* Cancel button — visible while run is active */}
            {!summary && !isFailed && (
              <button
                onClick={handleCancel}
                disabled={isCancelling}
                className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors border border-danger-300 dark:border-danger-700 text-danger-600 dark:text-danger-300 bg-danger-50 dark:bg-danger-950/50 hover:bg-danger-100 dark:hover:bg-danger-900/50 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <StopCircle className="w-3.5 h-3.5" />
                {isCancelling ? 'Cancelling…' : 'Cancel'}
              </button>
            )}
            {summary && onViewDetails ? (
              <button
                onClick={onViewDetails}
                className="flex items-center gap-1 text-sm font-medium text-primary-600 dark:text-primary-400 hover:text-primary-700 dark:hover:text-primary-300 transition-colors"
              >
                View Results
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            ) : (
              <span className={`text-xl font-bold tabular-nums ${
                runStatus === 'completed' ? 'text-success-600' :
                isFailed               ? 'text-danger-600'  :
                'text-primary-600 dark:text-warning-400'
              }`}>
                {isFailed ? '' : isIndeterminate ? '' : `${progressPercent}%`}
              </span>
            )}
          </div>
        </div>

        {/* Progress bar */}
        <div className="relative">
          {/* Runner + finish line (only during active running with real progress) */}
          {runStatus === 'running' && !isIndeterminate && !isFailed && (
            <div className="relative h-10 mb-0.5">
              <div
                className="absolute -top-2"
                style={{ left: `${progressPercent}%`, transition: 'left 0.5s ease-out', transform: 'translateX(-50%)' }}
              >
                <img src={runnerImg} alt="Running" className="w-10 h-10 -scale-x-100" />
              </div>
              <span className="absolute right-0 top-2 text-xl">🏁</span>
            </div>
          )}
          <div className="h-2.5 bg-surface-100 dark:bg-surface-700 rounded-full overflow-hidden">
            {isFailed ? (
              <div className="h-full w-full bg-gradient-to-r from-danger-400 to-danger-500 rounded-full" />
            ) : isIndeterminate ? (
              <div className="relative h-full w-full">
                <div className="absolute inset-y-0 w-1/4 bg-gradient-to-r from-transparent via-primary-400 dark:via-surface-400 to-transparent animate-scan rounded-full" />
              </div>
            ) : (
              <div
                className="h-full rounded-full transition-all duration-500 ease-out bg-gradient-to-r from-success-400 to-success-500"
                style={{ width: `${progressPercent}%` }}
              />
            )}
          </div>
        </div>

        {/* Completion summary */}
        {summary && (
          <div className="mt-4 animate-fade-in-up space-y-3">
            <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
              {[
                { label: 'Passed',  value: summary.passed,       color: 'text-success-700 dark:text-success-400', bg: 'bg-success-50 dark:bg-success-950', border: 'border-success-200 dark:border-success-800' },
                { label: 'Failed',  value: summary.failed,       color: 'text-danger-700 dark:text-danger-400',  bg: 'bg-danger-50 dark:bg-danger-950',  border: 'border-danger-200 dark:border-danger-800' },
                { label: 'Review',  value: summary.needs_review, color: 'text-warning-700 dark:text-warning-400', bg: 'bg-warning-50 dark:bg-warning-950', border: 'border-warning-200 dark:border-warning-800' },
                {
                  label: 'Pass rate',
                  value: `${summary.passed + summary.failed + summary.needs_review > 0
                    ? Math.round((summary.passed / (summary.passed + summary.failed + summary.needs_review)) * 100)
                    : 0}%`,
                  color: 'text-primary-700 dark:text-primary-400',
                  bg: 'bg-primary-50 dark:bg-primary-950',
                  border: 'border-primary-200 dark:border-primary-800',
                },
              ].map(({ label, value, color, bg, border }) => (
                <div key={label} className={`text-center p-3 rounded-lg border ${bg} ${border}`}>
                  <p className={`text-xl font-bold ${color}`}>{value}</p>
                  <p className={`text-xs font-medium mt-0.5 ${color} opacity-80`}>{label}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Scenario list / init steps — hide once run is complete (View Full Results replaces it) */}
      {!summary && <div className="bg-white/85 dark:bg-surface-900/85 backdrop-blur-sm rounded-xl border border-surface-200/60 dark:border-surface-700/60 shadow-soft overflow-hidden">
        <div className="px-4 py-2.5 border-b border-surface-100 dark:border-surface-700 flex items-center justify-between">
          <p className="text-sm font-semibold text-surface-800 dark:text-surface-200">Scenario Progress</p>
        </div>

        <div className="max-h-[640px] overflow-y-auto scrollbar-thin">
          {showInitSteps ? (
            <div className="px-4 py-3 space-y-3">
              <InitStep
                icon={KeyRound}
                label={authDone ? 'Authenticated' : 'Authenticating'}
                sublabel={authState === 'active' ? authPhrase : undefined}
                state={authState}
                errorText={errorMessage || 'Authentication failed'}
              />
              <InitStep
                icon={Play}
                label="Preparing scenarios"
                sublabel={executionState === 'active' ? initPhrase : undefined}
                state={executionState}
                errorText={errorMessage || 'Initialization failed'}
              />
            </div>
          ) : sortedScenarios.length === 0 ? (
            <div className="p-8 text-center text-sm text-surface-400 dark:text-surface-500">No scenarios yet</div>
          ) : (
            <div className="divide-y divide-surface-100 dark:divide-surface-700">
              {sortedScenarios.map((scenario) => (
                <div
                  key={scenario._key}
                  className={`px-4 py-2.5 flex items-center gap-2.5 transition-all duration-200 ${getRowStyles(scenario.status)}`}
                >
                  {getStatusIcon(scenario.status)}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-surface-400 dark:text-surface-500 flex-shrink-0">{scenario.testrail_id}</span>
                      <span className="text-sm font-medium text-surface-900 dark:text-surface-100 truncate">{scenario.scenario_name}</span>
                    </div>
                    <div className="flex items-center gap-1.5 mt-0.5">
                      {scenario.failure_type && (
                        <span className={`badge text-2xs ${scenario.failure_type === 'objective' ? 'badge-danger' : 'badge-warning'}`}>
                          {scenario.failure_type}
                        </span>
                      )}
                      {scenario.grounding_verdict && (
                        <span className={`inline-flex items-center gap-0.5 text-2xs font-medium px-1.5 py-0.5 rounded-full ${
                          scenario.grounding_verdict === 'pass' ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900 dark:text-emerald-300' :
                          scenario.grounding_verdict === 'fail' ? 'bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300' :
                          scenario.grounding_verdict === 'partial' ? 'bg-amber-100 text-amber-700 dark:bg-amber-900 dark:text-amber-300' :
                          'bg-surface-100 text-surface-500 dark:bg-surface-700 dark:text-surface-400'
                        }`}>
                          {scenario.grounding_verdict === 'pass' ? '\u2713' :
                           scenario.grounding_verdict === 'fail' ? '\u2717' :
                           scenario.grounding_verdict === 'partial' ? '~' : ''}
                          {' GT'}
                        </span>
                      )}
                    </div>
                  </div>
                  {scenario.duration_ms && (
                    <span className={`text-xs font-medium flex-shrink-0 ${
                      scenario.status === 'passed'       ? 'text-success-600' :
                      scenario.status === 'failed'       ? 'text-danger-600'  :
                      scenario.status === 'needs_review' ? 'text-warning-600' :
                      'text-surface-400'
                    }`}>
                      {(scenario.duration_ms / 1000).toFixed(1)}s
                    </span>
                  )}
                  {(runStatus === 'completed' || isFailed) && summary && scenario.status !== 'running' && (
                    <TrendingUp className="w-3.5 h-3.5 text-surface-300 flex-shrink-0" />
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>}
    </div>
  );
}
