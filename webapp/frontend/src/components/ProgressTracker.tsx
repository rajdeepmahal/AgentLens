import { useState, useEffect, useRef, useCallback } from 'react';
import { 
  CheckCircle, 
  XCircle, 
  AlertTriangle, 
  Clock, 
  Loader2, 
  RefreshCw,
  Zap,
  TrendingUp,
} from 'lucide-react';
import { connectWebSocket, runsAPI } from '../api/client';
import type { WSEvent, ScenarioCompletedEvent, RunCompletedEvent } from '../types';

interface ProgressTrackerProps {
  runId: string;
  totalScenarios: number;
  onComplete?: (results: RunCompletedEvent) => void;
}

interface ScenarioProgress {
  testrail_id: number;
  scenario_name: string;
  status: 'pending' | 'running' | 'passed' | 'failed' | 'needs_review' | 'skipped';
  duration_ms?: number;
  judge_verdict?: string;
  failure_type?: string;
}

export default function ProgressTracker({ runId, totalScenarios, onComplete }: ProgressTrackerProps) {
  const [scenarios, setScenarios] = useState<Map<number, ScenarioProgress>>(new Map());
  const [completedCount, setCompletedCount] = useState(0);
  const [runStatus, setRunStatus] = useState<'connecting' | 'running' | 'completed' | 'failed' | 'error'>('connecting');
  const [summary, setSummary] = useState<RunCompletedEvent | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const pollIntervalRef = useRef<NodeJS.Timeout | null>(null);

  const pollRunStatus = useCallback(async () => {
    try {
      const status = await runsAPI.getStatus(runId);
      if (status.status === 'failed' || status.status === 'completed' || status.status === 'cancelled') {
        setRunStatus(status.status === 'completed' ? 'completed' : 'failed');
        setCompletedCount(status.passed + status.failed + status.needs_review + status.skipped);
        if (status.status !== 'completed') {
          setErrorMessage('Test run failed. Check backend logs for details.');
        }
        if (pollIntervalRef.current) {
          clearInterval(pollIntervalRef.current);
          pollIntervalRef.current = null;
        }
      }
    } catch (err) {
      console.error('Failed to poll run status:', err);
    }
  }, [runId]);

  useEffect(() => {
    const ws = connectWebSocket(runId, handleMessage);
    wsRef.current = ws;

    ws.onopen = () => {
      setRunStatus('running');
      pollIntervalRef.current = setInterval(pollRunStatus, 3000);
    };

    ws.onclose = () => {
      pollRunStatus();
    };

    ws.onerror = () => {
      pollRunStatus();
    };

    return () => {
      ws.close();
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
      }
    };
  }, [runId, pollRunStatus]);

  const handleMessage = (data: WSEvent) => {
    switch (data.type) {
      case 'run_started':
        setRunStatus('running');
        break;

      case 'scenario_started':
        setScenarios(prev => {
          const next = new Map(prev);
          next.set(data.testrail_id, {
            testrail_id: data.testrail_id,
            scenario_name: data.scenario_name,
            status: 'running',
          });
          return next;
        });
        break;

      case 'scenario_completed':
        const completed = data as ScenarioCompletedEvent;
        setScenarios(prev => {
          const next = new Map(prev);
          next.set(completed.testrail_id, {
            testrail_id: completed.testrail_id,
            scenario_name: completed.scenario_name,
            status: completed.status as ScenarioProgress['status'],
            duration_ms: completed.duration_ms,
            judge_verdict: completed.judge_verdict,
            failure_type: completed.failure_type,
          });
          return next;
        });
        setCompletedCount(completed.completed_count);
        break;

      case 'run_completed':
        const runCompleted = data as RunCompletedEvent;
        setRunStatus(runCompleted.status === 'completed' ? 'completed' : 'failed');
        setSummary(runCompleted);
        if (runCompleted.status !== 'completed' && (data as { error?: string }).error) {
          setErrorMessage((data as { error?: string }).error || null);
        }
        if (pollIntervalRef.current) {
          clearInterval(pollIntervalRef.current);
          pollIntervalRef.current = null;
        }
        onComplete?.(runCompleted);
        break;
    }
  };

  const getStatusIcon = (status: ScenarioProgress['status']) => {
    switch (status) {
      case 'passed':
        return <CheckCircle className="w-5 h-5 text-emerald-500" />;
      case 'failed':
        return <XCircle className="w-5 h-5 text-red-500" />;
      case 'needs_review':
        return <AlertTriangle className="w-5 h-5 text-amber-500" />;
      case 'skipped':
        return <Clock className="w-5 h-5 text-surface-400" />;
      case 'running':
        return <Loader2 className="w-5 h-5 text-blue-500 animate-spin" />;
      default:
        return <div className="w-5 h-5 rounded-full border-2 border-surface-300" />;
    }
  };

  const getStatusStyles = (status: ScenarioProgress['status']) => {
    switch (status) {
      case 'passed':
        return 'bg-emerald-50/70 border-l-4 border-l-emerald-400';
      case 'failed':
        return 'bg-red-50/70 border-l-4 border-l-red-400';
      case 'needs_review':
        return 'bg-amber-50/70 border-l-4 border-l-amber-400';
      case 'running':
        return 'bg-blue-50/70 border-l-4 border-l-blue-400';
      default:
        return 'bg-white border-l-4 border-l-surface-200';
    }
  };

  const progressPercent = totalScenarios > 0 
    ? Math.round((completedCount / totalScenarios) * 100) 
    : 0;

  const sortedScenarios = Array.from(scenarios.values()).sort((a, b) => {
    if (a.status === 'running' && b.status !== 'running') return -1;
    if (b.status === 'running' && a.status !== 'running') return 1;
    return a.testrail_id - b.testrail_id;
  });

  return (
    <div className="space-y-6">
      {/* Error Message */}
      {errorMessage && (
        <div className="flex items-start gap-4 p-5 bg-danger-50 border border-danger-200 rounded-2xl animate-fade-in">
          <div className="w-10 h-10 bg-danger-100 rounded-xl flex items-center justify-center flex-shrink-0">
            <XCircle className="w-5 h-5 text-danger-600" />
          </div>
          <div className="flex-1">
            <p className="font-semibold text-danger-800">Test Run Failed</p>
            <p className="text-sm text-danger-600 mt-1">{errorMessage}</p>
          </div>
          <button
            onClick={pollRunStatus}
            className="btn-ghost text-danger-600 hover:bg-danger-100"
            title="Refresh status"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Progress Header */}
      <div className="card-elevated p-6">
        <div className="flex items-start justify-between mb-6">
          <div className="flex items-center gap-4">
            <div className={`
              w-14 h-14 rounded-2xl flex items-center justify-center
              ${runStatus === 'completed' 
                ? 'bg-success-100' 
                : runStatus === 'failed' || runStatus === 'error'
                  ? 'bg-danger-100'
                  : 'bg-primary-100'
              }
            `}>
              {runStatus === 'completed' ? (
                <CheckCircle className="w-7 h-7 text-success-600" />
              ) : runStatus === 'failed' || runStatus === 'error' ? (
                <XCircle className="w-7 h-7 text-danger-600" />
              ) : (
                <Zap className="w-7 h-7 text-primary-600 animate-pulse" />
              )}
            </div>
            <div>
              <h3 className="text-xl font-semibold text-surface-900">
                {runStatus === 'connecting' && 'Connecting...'}
                {runStatus === 'running' && 'Running Tests'}
                {runStatus === 'completed' && 'Tests Completed'}
                {(runStatus === 'failed' || runStatus === 'error') && 'Run Failed'}
              </h3>
              <p className="text-surface-500 mt-0.5">
                {completedCount} of {totalScenarios} scenarios processed
              </p>
            </div>
          </div>
          <div className="text-right">
            <span className="text-4xl font-bold text-gradient">{progressPercent}%</span>
          </div>
        </div>

        {/* Progress Bar */}
        <div className="relative h-3 bg-surface-100 rounded-full overflow-hidden">
          <div 
            className={`
              absolute inset-y-0 left-0 rounded-full transition-all duration-500 ease-out
              ${runStatus === 'failed' || runStatus === 'error' 
                ? 'bg-gradient-to-r from-danger-400 to-danger-500' 
                : runStatus === 'completed'
                  ? 'bg-gradient-to-r from-success-400 to-success-500'
                  : 'bg-gradient-to-r from-primary-400 to-primary-500'
              }
            `}
            style={{ width: `${progressPercent}%` }}
          />
          {runStatus === 'running' && (
            <div 
              className="absolute inset-y-0 left-0 bg-white/30 animate-shimmer"
              style={{ width: `${progressPercent}%` }}
            />
          )}
        </div>

        {/* Summary Stats */}
        {summary && (
          <div className="grid grid-cols-4 gap-3 mt-6 animate-fade-in-up">
            <div className="text-center p-4 bg-gradient-to-br from-emerald-50 to-emerald-100 rounded-xl border-2 border-emerald-200 shadow-sm">
              <div className="flex items-center justify-center gap-2 mb-1">
                <CheckCircle className="w-5 h-5 text-emerald-600" />
                <span className="text-2xl font-bold text-emerald-700">{summary.passed}</span>
              </div>
              <div className="text-sm font-semibold text-emerald-600">Passed</div>
            </div>
            <div className="text-center p-4 bg-gradient-to-br from-red-50 to-red-100 rounded-xl border-2 border-red-200 shadow-sm">
              <div className="flex items-center justify-center gap-2 mb-1">
                <XCircle className="w-5 h-5 text-red-600" />
                <span className="text-2xl font-bold text-red-700">{summary.failed}</span>
              </div>
              <div className="text-sm font-semibold text-red-600">Failed</div>
            </div>
            <div className="text-center p-4 bg-gradient-to-br from-amber-50 to-amber-100 rounded-xl border-2 border-amber-200 shadow-sm">
              <div className="flex items-center justify-center gap-2 mb-1">
                <AlertTriangle className="w-5 h-5 text-amber-600" />
                <span className="text-2xl font-bold text-amber-700">{summary.needs_review}</span>
              </div>
              <div className="text-sm font-semibold text-amber-600">Review</div>
            </div>
            <div className="text-center p-4 bg-gradient-to-br from-violet-50 to-violet-100 rounded-xl border-2 border-violet-200 shadow-sm">
              <div className="flex items-center justify-center gap-2 mb-1">
                <TrendingUp className="w-5 h-5 text-violet-600" />
                <span className="text-2xl font-bold text-violet-700">
                  {summary.passed + summary.failed + summary.needs_review > 0 
                    ? Math.round((summary.passed / (summary.passed + summary.failed + summary.needs_review)) * 100)
                    : 0
                  }%
                </span>
              </div>
              <div className="text-sm font-semibold text-violet-600">Pass Rate</div>
            </div>
          </div>
        )}
      </div>

      {/* Scenario List */}
      <div className="card overflow-hidden">
        <div className="px-5 py-4 bg-surface-50 border-b border-surface-200 flex items-center justify-between">
          <h4 className="font-semibold text-surface-800">Scenario Progress</h4>
          <span className="badge badge-neutral">
            {sortedScenarios.filter(s => s.status === 'running').length} running
          </span>
        </div>
        <div className="max-h-80 overflow-y-auto scrollbar-thin">
          {sortedScenarios.length === 0 ? (
            <div className="p-10 text-center">
              <div className="w-12 h-12 bg-surface-100 rounded-xl flex items-center justify-center mx-auto mb-3">
                <Loader2 className="w-6 h-6 text-surface-400 animate-spin" />
              </div>
              <p className="text-surface-500 font-medium">Waiting for scenarios to start...</p>
            </div>
          ) : (
            <div className="divide-y divide-surface-100">
              {sortedScenarios.map((scenario) => (
                <div 
                  key={scenario.testrail_id}
                  className={`
                    px-5 py-4 flex items-center gap-4 transition-all duration-200
                    ${getStatusStyles(scenario.status)}
                  `}
                >
                  {getStatusIcon(scenario.status)}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-0.5">
                      <span className="text-xs text-surface-500">
                        {scenario.testrail_id}
                      </span>
                      <span className="font-medium text-surface-900 truncate">
                        {scenario.scenario_name}
                      </span>
                    </div>
                    {scenario.failure_type && (
                      <span className={`
                        badge text-2xs
                        ${scenario.failure_type === 'objective' ? 'badge-danger' : 'badge-warning'}
                      `}>
                        {scenario.failure_type}
                      </span>
                    )}
                  </div>
                  {scenario.duration_ms && (
                    <div className="flex items-center gap-2">
                      <span className={`
                        text-sm font-medium
                        ${scenario.status === 'passed' ? 'text-emerald-600' : 
                          scenario.status === 'failed' ? 'text-red-600' : 
                          scenario.status === 'needs_review' ? 'text-amber-600' : 'text-surface-500'}
                      `}>
                        {(scenario.duration_ms / 1000).toFixed(1)}s
                      </span>
                      {scenario.status === 'passed' && (
                        <CheckCircle className="w-4 h-4 text-emerald-500" />
                      )}
                      {scenario.status === 'failed' && (
                        <XCircle className="w-4 h-4 text-red-500" />
                      )}
                      {scenario.status === 'needs_review' && (
                        <AlertTriangle className="w-4 h-4 text-amber-500" />
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
