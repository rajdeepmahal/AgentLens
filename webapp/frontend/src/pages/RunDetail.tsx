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
  Calendar,
  Server,
  Brain,
  Timer,
  TrendingUp,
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
      navigate('/new-run');
    } catch (err) {
      console.error('Failed to delete:', err);
      setIsDeleting(false);
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'passed':
        return <CheckCircle className="w-5 h-5 text-success-500" />;
      case 'failed':
        return <XCircle className="w-5 h-5 text-danger-500" />;
      case 'needs_review':
        return <AlertTriangle className="w-5 h-5 text-warning-500" />;
      case 'skipped':
      case 'error':
        return <Clock className="w-5 h-5 text-surface-400" />;
      default:
        return <Loader2 className="w-5 h-5 text-primary-500 animate-spin" />;
    }
  };

  const getStatusBadgeClass = (status: string) => {
    switch (status) {
      case 'passed':
      case 'completed':
        return 'badge-success';
      case 'failed':
      case 'error':
        return 'badge-danger';
      case 'needs_review':
      case 'cancelled':
        return 'badge-warning';
      case 'running':
        return 'badge-info';
      default:
        return 'badge-neutral';
    }
  };

  const getRowStyles = (status: string) => {
    switch (status) {
      case 'passed':
        return 'hover:bg-success-50/50';
      case 'failed':
        return 'hover:bg-danger-50/50';
      case 'needs_review':
        return 'hover:bg-warning-50/50';
      default:
        return 'hover:bg-surface-50';
    }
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
      <div className="flex flex-col items-center justify-center min-h-96 animate-fade-in">
        <div className="w-16 h-16 bg-primary-100 rounded-2xl flex items-center justify-center mb-4">
          <Loader2 className="w-8 h-8 text-primary-500 animate-spin" />
        </div>
        <p className="text-surface-500 font-medium">Loading test run...</p>
      </div>
    );
  }

  if (error || !runDetail) {
    return (
      <div className="text-center py-16 animate-fade-in">
        <div className="w-16 h-16 bg-danger-100 rounded-2xl flex items-center justify-center mx-auto mb-4">
          <XCircle className="w-8 h-8 text-danger-500" />
        </div>
        <h2 className="text-xl font-semibold text-surface-900 mb-2">Error Loading Run</h2>
        <p className="text-surface-500 mb-6">{error || 'Test run not found'}</p>
        <Link to="/new-run" className="btn-primary">
          <ArrowLeft className="w-4 h-4" />
          Back to Dashboard
        </Link>
      </div>
    );
  }

  const { run, results } = runDetail;
  const isRunning = run.status === 'running' || run.status === 'pending';
  const passRate = run.passed + run.failed + run.needs_review > 0 
    ? Math.round((run.passed / (run.passed + run.failed + run.needs_review)) * 100)
    : 0;

  // If running, show progress tracker
  if (isRunning && runId) {
    return (
      <div className="space-y-6 animate-fade-in">
        <div className="flex items-center gap-4">
          <Link
            to="/new-run"
            className="p-2.5 hover:bg-surface-100 rounded-xl transition-colors"
          >
            <ArrowLeft className="w-5 h-5 text-surface-500" />
          </Link>
          <div className="flex-1">
            <h1 className="text-2xl font-bold text-surface-900">Test Run</h1>
            <div className="flex items-center gap-2 mt-1">
              <span className="badge badge-info">{run.environment.toUpperCase()}</span>
              <span className="text-surface-400">•</span>
              <span className="text-surface-500 text-sm">{run.llm_model}</span>
            </div>
          </div>
          <button
            onClick={handleCancel}
            disabled={isCancelling}
            className="btn-danger"
          >
            <StopCircle className="w-4 h-4" />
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
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="flex items-start gap-4">
        <Link
          to="/new-run"
          className="p-2.5 hover:bg-surface-100 rounded-xl transition-colors mt-1"
        >
          <ArrowLeft className="w-5 h-5 text-surface-500" />
        </Link>
        <div className="flex-1">
          <div className="flex items-center gap-3 mb-1">
            <h1 className="text-2xl font-bold text-surface-900">Test Results</h1>
            <span className={`badge ${getStatusBadgeClass(run.status)}`}>
              {run.status}
            </span>
          </div>
          <div className="flex items-center gap-4 text-sm text-surface-500">
            <span className="flex items-center gap-1.5">
              <Server className="w-4 h-4" />
              {run.environment.toUpperCase()}
            </span>
            <span className="flex items-center gap-1.5">
              <Brain className="w-4 h-4" />
              {run.llm_model}
            </span>
            <span className="flex items-center gap-1.5">
              <Calendar className="w-4 h-4" />
              {formatDate(run.created_at)}
            </span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {run.status === 'completed' && (
            <button
              onClick={() => runsAPI.exportHtml(run.id)}
              className="btn-secondary"
            >
              <Download className="w-4 h-4" />
              Export
            </button>
          )}
          <button
            onClick={handleDelete}
            disabled={isDeleting}
            className="btn-danger"
          >
            <Trash2 className="w-4 h-4" />
            {isDeleting ? 'Deleting...' : 'Delete'}
          </button>
        </div>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-5 gap-4">
        <div className="card p-5 text-center">
          <div className="text-3xl font-bold text-surface-900 mb-1">{run.total_scenarios}</div>
          <div className="text-sm text-surface-500">Total</div>
        </div>
        <div className="card p-5 text-center bg-success-50/50 border-success-200">
          <div className="flex items-center justify-center gap-2 mb-1">
            <CheckCircle className="w-5 h-5 text-success-500" />
            <span className="text-3xl font-bold text-success-600">{run.passed}</span>
          </div>
          <div className="text-sm text-success-700">Passed</div>
        </div>
        <div className="card p-5 text-center bg-danger-50/50 border-danger-200">
          <div className="flex items-center justify-center gap-2 mb-1">
            <XCircle className="w-5 h-5 text-danger-500" />
            <span className="text-3xl font-bold text-danger-600">{run.failed}</span>
          </div>
          <div className="text-sm text-danger-700">Failed</div>
        </div>
        <div className="card p-5 text-center bg-warning-50/50 border-warning-200">
          <div className="flex items-center justify-center gap-2 mb-1">
            <AlertTriangle className="w-5 h-5 text-warning-500" />
            <span className="text-3xl font-bold text-warning-600">{run.needs_review}</span>
          </div>
          <div className="text-sm text-warning-700">Review</div>
        </div>
        <div className="card p-5 text-center">
          <div className="flex items-center justify-center gap-2 mb-1">
            <TrendingUp className="w-5 h-5 text-primary-500" />
            <span className="text-3xl font-bold text-gradient">{passRate}%</span>
          </div>
          <div className="text-sm text-surface-500">Pass Rate</div>
        </div>
      </div>

      {/* Duration Card */}
      {run.duration_seconds && (
        <div className="card p-4 flex items-center gap-4">
          <div className="w-10 h-10 bg-surface-100 rounded-xl flex items-center justify-center">
            <Timer className="w-5 h-5 text-surface-500" />
          </div>
          <div>
            <div className="text-sm text-surface-500">Total Duration</div>
            <div className="text-lg font-semibold text-surface-900">
              {Math.round(run.duration_seconds)} seconds
            </div>
          </div>
        </div>
      )}

      {/* Results Table */}
      <div className="card overflow-hidden">
        <div className="px-6 py-4 bg-surface-50 border-b border-surface-200">
          <h2 className="font-semibold text-surface-800">Scenario Results</h2>
        </div>

        <div className="divide-y divide-surface-100">
          {results.map((result) => (
            <div key={result.id}>
              {/* Result Row */}
              <button
                onClick={() => setExpandedScenario(
                  expandedScenario === result.id ? null : result.id
                )}
                className={`w-full px-6 py-4 flex items-center gap-4 transition-colors text-left ${getRowStyles(result.status)}`}
              >
                {getStatusIcon(result.status)}
                
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="font-mono text-xs text-surface-400">
                      {result.testrail_id}
                    </span>
                    <span className="font-medium text-surface-900 truncate">
                      {result.scenario_name}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className={`badge ${getStatusBadgeClass(result.status)}`}>
                      {result.status}
                    </span>
                    {result.failure_type && (
                      <span className={`badge ${
                        result.failure_type === 'objective' ? 'badge-danger' : 'badge-warning'
                      }`}>
                        {result.failure_type}
                      </span>
                    )}
                  </div>
                </div>

                <span className="text-sm font-mono text-surface-500">
                  {formatDuration(result.duration_ms)}
                </span>

                {expandedScenario === result.id ? (
                  <ChevronUp className="w-5 h-5 text-surface-400" />
                ) : (
                  <ChevronDown className="w-5 h-5 text-surface-400" />
                )}
              </button>

              {/* Expanded Details */}
              {expandedScenario === result.id && (
                <div className="px-6 py-5 bg-surface-50/50 border-t border-surface-200 animate-fade-in-down">
                  {result.judge_reasoning && (
                    <div className="mb-5">
                      <h4 className="text-sm font-semibold text-surface-700 mb-2 flex items-center gap-2">
                        <Brain className="w-4 h-4" />
                        Judge Reasoning
                      </h4>
                      <div className="bg-white rounded-xl border border-surface-200 p-4 text-sm text-surface-600 whitespace-pre-wrap leading-relaxed">
                        {result.judge_reasoning}
                      </div>
                    </div>
                  )}

                  {result.error_message && (
                    <div className="mb-5">
                      <h4 className="text-sm font-semibold text-danger-700 mb-2 flex items-center gap-2">
                        <XCircle className="w-4 h-4" />
                        Error
                      </h4>
                      <div className="bg-danger-50 rounded-xl border border-danger-200 p-4 text-sm text-danger-600 font-mono">
                        {result.error_message}
                      </div>
                    </div>
                  )}

                  {result.tool_calls && result.tool_calls.length > 0 && (
                    <div>
                      <h4 className="text-sm font-semibold text-surface-700 mb-2">Tool Calls</h4>
                      <div className="flex flex-wrap gap-2">
                        {result.tool_calls.map((tool, i) => (
                          <span
                            key={i}
                            className="badge badge-neutral font-mono"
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
