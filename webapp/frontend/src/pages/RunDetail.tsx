import { useState, useEffect } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { 
  ArrowLeft, 
  CheckCircle, 
  XCircle, 
  AlertTriangle, 
  Clock,
  Loader2,
  ChevronDown,
  ChevronUp,
  Download,
  Trash2,
  StopCircle,
} from 'lucide-react';
import { runsAPI, APIError } from '../api/client';
import ProgressTracker from '../components/ProgressTracker';
import type { TestRunDetail } from '../types';

export default function RunDetail() {
  const { runId } = useParams<{ runId: string }>();
  const navigate = useNavigate();
  const [runDetail, setRunDetail] = useState<TestRunDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedScenario, setExpandedScenario] = useState<string | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [isCancelling, setIsCancelling] = useState(false);

  useEffect(() => {
    if (runId) {
      loadRunDetail();
    }
  }, [runId]);

  const loadRunDetail = async () => {
    if (!runId) return;
    
    try {
      const data = await runsAPI.get(runId);
      setRunDetail(data);
    } catch (err) {
      if (err instanceof APIError) {
        setError(err.message);
      } else {
        setError('Failed to load test run');
      }
    } finally {
      setLoading(false);
    }
  };

  const handleCancel = async () => {
    if (!runId || !confirm('Are you sure you want to cancel this test run?')) return;
    
    setIsCancelling(true);
    try {
      await runsAPI.cancel(runId);
      loadRunDetail();
    } catch (err) {
      console.error('Failed to cancel:', err);
    } finally {
      setIsCancelling(false);
    }
  };

  const handleDelete = async () => {
    if (!runId || !confirm('Are you sure you want to delete this test run?')) return;
    
    setIsDeleting(true);
    try {
      await runsAPI.delete(runId);
      navigate('/dashboard');
    } catch (err) {
      console.error('Failed to delete:', err);
      setIsDeleting(false);
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'passed':
        return <CheckCircle className="w-5 h-5 text-green-500" />;
      case 'failed':
        return <XCircle className="w-5 h-5 text-red-500" />;
      case 'needs_review':
        return <AlertTriangle className="w-5 h-5 text-amber-500" />;
      case 'skipped':
      case 'error':
        return <Clock className="w-5 h-5 text-slate-400" />;
      default:
        return <Loader2 className="w-5 h-5 text-primary-500 animate-spin" />;
    }
  };

  const getStatusBadge = (status: string) => {
    const styles: Record<string, string> = {
      passed: 'bg-green-100 text-green-700',
      failed: 'bg-red-100 text-red-700',
      needs_review: 'bg-amber-100 text-amber-700',
      skipped: 'bg-slate-100 text-slate-700',
      error: 'bg-red-100 text-red-700',
      completed: 'bg-green-100 text-green-700',
      running: 'bg-primary-100 text-primary-700',
      cancelled: 'bg-amber-100 text-amber-700',
      pending: 'bg-slate-100 text-slate-700',
    };
    return styles[status] || styles.pending;
  };

  const formatDuration = (ms?: number) => {
    if (!ms) return '-';
    if (ms < 1000) return `${ms}ms`;
    return `${(ms / 1000).toFixed(1)}s`;
  };

  const formatDate = (dateStr?: string) => {
    if (!dateStr) return '-';
    const date = new Date(dateStr);
    return date.toLocaleString('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-96">
        <Loader2 className="w-8 h-8 text-primary-500 animate-spin" />
      </div>
    );
  }

  if (error || !runDetail) {
    return (
      <div className="text-center py-12">
        <XCircle className="w-12 h-12 text-red-500 mx-auto mb-4" />
        <h2 className="text-xl font-semibold text-slate-900 mb-2">Error Loading Run</h2>
        <p className="text-slate-500 mb-4">{error || 'Test run not found'}</p>
        <Link
          to="/dashboard"
          className="inline-flex items-center gap-2 text-primary-600 hover:text-primary-700"
        >
          <ArrowLeft className="w-5 h-5" />
          Back to Dashboard
        </Link>
      </div>
    );
  }

  const { run, results } = runDetail;
  const isRunning = run.status === 'running' || run.status === 'pending';

  // If running, show progress tracker
  if (isRunning && runId) {
    return (
      <div className="space-y-6">
        <div className="flex items-center gap-4">
          <Link
            to="/dashboard"
            className="p-2 hover:bg-slate-100 rounded-lg transition-colors"
          >
            <ArrowLeft className="w-5 h-5 text-slate-500" />
          </Link>
          <div className="flex-1">
            <h1 className="text-2xl font-bold text-slate-900">Test Run</h1>
            <p className="text-slate-500">{run.environment.toUpperCase()} - {run.llm_model}</p>
          </div>
          <button
            onClick={handleCancel}
            disabled={isCancelling}
            className="flex items-center gap-2 px-4 py-2 text-red-600 hover:bg-red-50 rounded-lg transition-colors"
          >
            <StopCircle className="w-5 h-5" />
            {isCancelling ? 'Cancelling...' : 'Cancel Run'}
          </button>
        </div>

        <ProgressTracker
          runId={runId}
          totalScenarios={run.total_scenarios}
          onComplete={() => loadRunDetail()}
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center gap-4">
        <Link
          to="/dashboard"
          className="p-2 hover:bg-slate-100 rounded-lg transition-colors"
        >
          <ArrowLeft className="w-5 h-5 text-slate-500" />
        </Link>
        <div className="flex-1">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold text-slate-900">Test Run Results</h1>
            <span className={`text-sm font-medium px-2 py-0.5 rounded ${getStatusBadge(run.status)}`}>
              {run.status}
            </span>
          </div>
          <p className="text-slate-500">
            {run.environment.toUpperCase()} - {run.llm_model} - {formatDate(run.created_at)}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {run.status === 'completed' && (
            <button
              onClick={() => runsAPI.exportHtml(run.id)}
              className="flex items-center gap-2 px-4 py-2 text-primary-600 hover:bg-primary-50 rounded-lg transition-colors"
            >
              <Download className="w-5 h-5" />
              Export HTML
            </button>
          )}
          <button
            onClick={handleDelete}
            disabled={isDeleting}
            className="flex items-center gap-2 px-4 py-2 text-red-600 hover:bg-red-50 rounded-lg transition-colors"
          >
            <Trash2 className="w-5 h-5" />
            {isDeleting ? 'Deleting...' : 'Delete'}
          </button>
        </div>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-5 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4 text-center">
          <div className="text-3xl font-bold text-slate-900">{run.total_scenarios}</div>
          <div className="text-sm text-slate-500">Total</div>
        </div>
        <div className="bg-green-50 rounded-xl border border-green-200 p-4 text-center">
          <div className="text-3xl font-bold text-green-600">{run.passed}</div>
          <div className="text-sm text-green-700">Passed</div>
        </div>
        <div className="bg-red-50 rounded-xl border border-red-200 p-4 text-center">
          <div className="text-3xl font-bold text-red-600">{run.failed}</div>
          <div className="text-sm text-red-700">Failed</div>
        </div>
        <div className="bg-amber-50 rounded-xl border border-amber-200 p-4 text-center">
          <div className="text-3xl font-bold text-amber-600">{run.needs_review}</div>
          <div className="text-sm text-amber-700">Needs Review</div>
        </div>
        <div className="bg-slate-50 rounded-xl border border-slate-200 p-4 text-center">
          <div className="text-3xl font-bold text-slate-600">
            {run.duration_seconds ? `${Math.round(run.duration_seconds)}s` : '-'}
          </div>
          <div className="text-sm text-slate-500">Duration</div>
        </div>
      </div>

      {/* Results Table */}
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 bg-slate-50">
          <h2 className="font-semibold text-slate-800">Scenario Results</h2>
        </div>

        <div className="divide-y divide-slate-100">
          {results.map((result) => (
            <div key={result.id}>
              {/* Result Row */}
              <button
                onClick={() => setExpandedScenario(
                  expandedScenario === result.id ? null : result.id
                )}
                className="w-full px-6 py-4 flex items-center gap-4 hover:bg-slate-50 transition-colors text-left"
              >
                {getStatusIcon(result.status)}
                
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="font-mono text-sm text-slate-500">
                      {result.testrail_id}
                    </span>
                    <span className="font-medium text-slate-900 truncate">
                      {result.scenario_name}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className={`text-xs font-medium px-2 py-0.5 rounded ${getStatusBadge(result.status)}`}>
                      {result.status}
                    </span>
                    {result.failure_type && (
                      <span className={`text-xs px-2 py-0.5 rounded ${
                        result.failure_type === 'objective' 
                          ? 'bg-red-100 text-red-700'
                          : 'bg-amber-100 text-amber-700'
                      }`}>
                        {result.failure_type}
                      </span>
                    )}
                  </div>
                </div>

                <span className="text-sm text-slate-500">
                  {formatDuration(result.duration_ms)}
                </span>

                {expandedScenario === result.id ? (
                  <ChevronUp className="w-5 h-5 text-slate-400" />
                ) : (
                  <ChevronDown className="w-5 h-5 text-slate-400" />
                )}
              </button>

              {/* Expanded Details */}
              {expandedScenario === result.id && (
                <div className="px-6 py-4 bg-slate-50 border-t border-slate-200">
                  {result.judge_reasoning && (
                    <div className="mb-4">
                      <h4 className="text-sm font-medium text-slate-700 mb-2">Judge Reasoning</h4>
                      <div className="bg-white rounded-lg border border-slate-200 p-4 text-sm text-slate-600 whitespace-pre-wrap">
                        {result.judge_reasoning}
                      </div>
                    </div>
                  )}

                  {result.error_message && (
                    <div className="mb-4">
                      <h4 className="text-sm font-medium text-red-700 mb-2">Error</h4>
                      <div className="bg-red-50 rounded-lg border border-red-200 p-4 text-sm text-red-600">
                        {result.error_message}
                      </div>
                    </div>
                  )}

                  {result.tool_calls && result.tool_calls.length > 0 && (
                    <div>
                      <h4 className="text-sm font-medium text-slate-700 mb-2">Tool Calls</h4>
                      <div className="flex flex-wrap gap-2">
                        {result.tool_calls.map((tool, i) => (
                          <span
                            key={i}
                            className="text-xs bg-slate-200 text-slate-700 px-2 py-1 rounded font-mono"
                          >
                            {tool}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
