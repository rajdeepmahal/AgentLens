import { useState, useEffect, useRef, useCallback } from 'react';
import { CheckCircle, XCircle, AlertTriangle, Clock, Loader2, RefreshCw } from 'lucide-react';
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

  // Poll for run status as a fallback
  const pollRunStatus = useCallback(async () => {
    try {
      const status = await runsAPI.getStatus(runId);
      if (status.status === 'failed' || status.status === 'completed' || status.status === 'cancelled') {
        setRunStatus(status.status === 'completed' ? 'completed' : 'failed');
        setCompletedCount(status.passed + status.failed + status.needs_review + status.skipped);
        if (status.status !== 'completed') {
          setErrorMessage('Test run failed. Check backend logs for details.');
        }
        // Stop polling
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
    // Connect to WebSocket
    const ws = connectWebSocket(runId, handleMessage);
    wsRef.current = ws;

    ws.onopen = () => {
      setRunStatus('running');
      // Start polling as a fallback in case WebSocket misses events
      pollIntervalRef.current = setInterval(pollRunStatus, 3000);
    };

    ws.onclose = () => {
      // Don't immediately set to failed - poll to check actual status
      pollRunStatus();
    };

    ws.onerror = () => {
      // Poll to check actual status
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
            status: completed.status as any,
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
        if (runCompleted.status !== 'completed' && (data as any).error) {
          setErrorMessage((data as any).error);
        }
        // Stop polling since we got the final status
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
        return <CheckCircle className="w-5 h-5 text-green-500" />;
      case 'failed':
        return <XCircle className="w-5 h-5 text-red-500" />;
      case 'needs_review':
        return <AlertTriangle className="w-5 h-5 text-amber-500" />;
      case 'skipped':
        return <Clock className="w-5 h-5 text-slate-400" />;
      case 'running':
        return <Loader2 className="w-5 h-5 text-primary-500 animate-spin" />;
      default:
        return <div className="w-5 h-5 rounded-full border-2 border-slate-300" />;
    }
  };

  const getStatusColor = (status: ScenarioProgress['status']) => {
    switch (status) {
      case 'passed':
        return 'bg-green-50 border-green-200';
      case 'failed':
        return 'bg-red-50 border-red-200';
      case 'needs_review':
        return 'bg-amber-50 border-amber-200';
      case 'running':
        return 'bg-primary-50 border-primary-200';
      default:
        return 'bg-white border-slate-200';
    }
  };

  const progressPercent = totalScenarios > 0 
    ? Math.round((completedCount / totalScenarios) * 100) 
    : 0;

  const sortedScenarios = Array.from(scenarios.values()).sort((a, b) => {
    // Running first, then by status, then by ID
    if (a.status === 'running' && b.status !== 'running') return -1;
    if (b.status === 'running' && a.status !== 'running') return 1;
    return a.testrail_id - b.testrail_id;
  });

  return (
    <div className="space-y-6">
      {/* Error Message */}
      {errorMessage && (
        <div className="flex items-start gap-3 p-4 bg-red-50 border border-red-200 rounded-xl">
          <XCircle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" />
          <div className="flex-1">
            <p className="font-medium text-red-800">Test Run Failed</p>
            <p className="text-sm text-red-600 mt-1">{errorMessage}</p>
          </div>
          <button
            onClick={pollRunStatus}
            className="p-2 hover:bg-red-100 rounded-lg transition-colors"
            title="Refresh status"
          >
            <RefreshCw className="w-4 h-4 text-red-500" />
          </button>
        </div>
      )}

      {/* Progress Header */}
      <div className="bg-white rounded-xl border border-slate-200 p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-lg font-semibold text-slate-900">Test Progress</h3>
            <p className="text-sm text-slate-500">
              {runStatus === 'connecting' && 'Connecting...'}
              {runStatus === 'running' && `Running ${completedCount} of ${totalScenarios} scenarios`}
              {runStatus === 'completed' && 'Test run completed'}
              {(runStatus === 'failed' || runStatus === 'error') && 'Test run failed'}
            </p>
          </div>
          <div className="text-right">
            <span className="text-3xl font-bold text-slate-900">{progressPercent}%</span>
          </div>
        </div>

        {/* Progress Bar */}
        <div className="h-3 bg-slate-100 rounded-full overflow-hidden">
          <div 
            className={`h-full transition-all duration-500 ease-out ${runStatus === 'failed' || runStatus === 'error' ? 'bg-red-500' : 'bg-primary-500'}`}
            style={{ width: `${progressPercent}%` }}
          />
        </div>

        {/* Summary Stats */}
        {summary && (
          <div className="grid grid-cols-4 gap-4 mt-6">
            <div className="text-center p-3 bg-green-50 rounded-lg">
              <div className="text-2xl font-bold text-green-600">{summary.passed}</div>
              <div className="text-sm text-green-700">Passed</div>
            </div>
            <div className="text-center p-3 bg-red-50 rounded-lg">
              <div className="text-2xl font-bold text-red-600">{summary.failed}</div>
              <div className="text-sm text-red-700">Failed</div>
            </div>
            <div className="text-center p-3 bg-amber-50 rounded-lg">
              <div className="text-2xl font-bold text-amber-600">{summary.needs_review}</div>
              <div className="text-sm text-amber-700">Needs Review</div>
            </div>
            <div className="text-center p-3 bg-slate-50 rounded-lg">
              <div className="text-2xl font-bold text-slate-600">{summary.skipped}</div>
              <div className="text-sm text-slate-700">Skipped</div>
            </div>
          </div>
        )}
      </div>

      {/* Scenario List */}
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 bg-slate-50">
          <h4 className="font-medium text-slate-800">Scenarios</h4>
        </div>
        <div className="max-h-96 overflow-y-auto">
          {sortedScenarios.length === 0 ? (
            <div className="p-8 text-center text-slate-500">
              Waiting for scenarios to start...
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {sortedScenarios.map((scenario) => (
                <div 
                  key={scenario.testrail_id}
                  className={`px-6 py-4 flex items-center gap-4 transition-colors ${getStatusColor(scenario.status)}`}
                >
                  {getStatusIcon(scenario.status)}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-sm text-slate-500">
                        {scenario.testrail_id}
                      </span>
                      <span className="font-medium text-slate-900 truncate">
                        {scenario.scenario_name}
                      </span>
                    </div>
                    {scenario.failure_type && (
                      <span className={`text-xs px-2 py-0.5 rounded ${
                        scenario.failure_type === 'objective' 
                          ? 'bg-red-100 text-red-700'
                          : 'bg-amber-100 text-amber-700'
                      }`}>
                        {scenario.failure_type}
                      </span>
                    )}
                  </div>
                  {scenario.duration_ms && (
                    <span className="text-sm text-slate-500">
                      {(scenario.duration_ms / 1000).toFixed(1)}s
                    </span>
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
