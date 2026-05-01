import { useState, useEffect, useRef } from 'react';
import { useParams, Link } from 'react-router-dom';
import {
  ArrowLeft,
  XCircle,
  Loader2,
  Download,
  StopCircle,
  FileSpreadsheet,
  PencilLine,
  LayoutDashboard,
  Shield,
} from 'lucide-react';
import { runsAPI, APIError } from '../api/client';
import ProgressTracker from '../components/ProgressTracker';
import AnnotationPanel from '../components/AnnotationPanel';
import MemoryRunBody from '../components/MemoryRunBody';
import { FEATURE_FLAGS } from '../featureFlags';
import type { TestRunDetail } from '../types';

type DetailTab = 'dashboard' | 'annotate';

export default function RunDetail() {
  const { runId } = useParams<{ runId: string }>();
  const [runDetail, setRunDetail] = useState<TestRunDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isCancelling, setIsCancelling] = useState(false);
  const [htmlContent, setHtmlContent] = useState<string | null>(null);
  const [htmlLoading, setHtmlLoading] = useState(false);
  const [activeTab, setActiveTab] = useState<DetailTab>('dashboard');
  const iframeRef = useRef<HTMLIFrameElement>(null);

  const showAnnotationTab = FEATURE_FLAGS.HUMAN_ANNOTATION_ENABLED;

  useEffect(() => {
    if (runId) loadRunDetail();
  }, [runId]);

  // Sync parent dark mode into the HTML viewer iframe
  useEffect(() => {
    const syncThemeToIframe = (): void => {
      const iframe = iframeRef.current;
      if (!iframe?.contentDocument) return;
      const isDark = document.documentElement.classList.contains('dark');
      iframe.contentDocument.documentElement.classList.toggle('dark', isDark);
    };

    // Watch for class changes on <html> (the dark mode toggle)
    const observer = new MutationObserver(syncThemeToIframe);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });

    // Also sync on iframe load
    const iframe = iframeRef.current;
    if (iframe) {
      iframe.addEventListener('load', syncThemeToIframe);
    }

    return () => {
      observer.disconnect();
      if (iframe) iframe.removeEventListener('load', syncThemeToIframe);
    };
  }, [htmlContent]);

  const loadRunDetail = async () => {
    if (!runId) return;
    try {
      const data = await runsAPI.get(runId);
      setRunDetail(data);
      // If completed, fetch the HTML dashboard
      if (data.run.status === 'completed' || data.run.status === 'failed') {
        loadHtmlExport(runId);
      }
    } catch (err) {
      setError(err instanceof APIError ? err.message : 'Failed to load test run');
    } finally {
      setLoading(false);
    }
  };

  const loadHtmlExport = async (id: string) => {
    setHtmlLoading(true);
    try {
      const html = await runsAPI.getExportHtml(id);
      setHtmlContent(html);
    } catch {
      // HTML export not available — will show fallback
    } finally {
      setHtmlLoading(false);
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

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center min-h-96 animate-fade-in p-4 lg:p-6 xl:p-8">
        <div className="w-16 h-16 bg-primary-100 dark:bg-primary-900 rounded-2xl flex items-center justify-center mb-4">
          <Loader2 className="w-8 h-8 text-primary-500 animate-spin" />
        </div>
        <p className="text-surface-500 dark:text-surface-400 font-medium">Loading test run...</p>
      </div>
    );
  }

  if (error || !runDetail) {
    return (
      <div className="text-center py-16 animate-fade-in p-4 lg:p-6 xl:p-8">
        <div className="w-16 h-16 bg-danger-100 dark:bg-danger-900 rounded-2xl flex items-center justify-center mx-auto mb-4">
          <XCircle className="w-8 h-8 text-danger-500" />
        </div>
        <h2 className="font-f1 text-xl font-semibold text-surface-900 dark:text-surface-100 mb-2">Error Loading Run</h2>
        <p className="text-surface-500 dark:text-surface-400 mb-6">{error || 'Test run not found'}</p>
        <Link to="/" className="btn-primary">
          <ArrowLeft className="w-4 h-4" />
          Back to Home
        </Link>
      </div>
    );
  }

  const { run } = runDetail;
  const isRunning = run.status === 'running' || run.status === 'pending';

  // Running state — show progress tracker
  if (isRunning && runId) {
    return (
      <div className="space-y-6 animate-fade-in p-4 lg:p-6 xl:p-8">
        <div className="flex items-center gap-4">
          <Link to="/" className="p-2.5 hover:bg-surface-100 dark:hover:bg-surface-800 rounded-xl transition-colors">
            <ArrowLeft className="w-5 h-5 text-surface-500" />
          </Link>
          <div className="flex-1">
            <h1 className="font-f1-wide text-2xl font-bold text-surface-900 dark:text-surface-100">Test Run</h1>
            <div className="flex items-center gap-2 mt-1">
              <span className="badge badge-info">{run.environment.toUpperCase()}</span>
              <span className="text-surface-400">&middot;</span>
              <span className="text-surface-500 text-sm">{run.llm_model}</span>
            </div>
          </div>
          <button onClick={handleCancel} disabled={isCancelling} className="btn-danger">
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

  // Completed/failed — show HTML dashboard
  return (
    <div className="flex flex-col h-screen animate-fade-in">
      {/* Top bar */}
      <div className="flex items-center gap-3 px-4 py-3 border-b border-surface-200 dark:border-surface-700 bg-white dark:bg-surface-900 flex-shrink-0">
        <Link to="/" className="p-2 hover:bg-surface-100 dark:hover:bg-surface-800 rounded-lg transition-colors">
          <ArrowLeft className="w-5 h-5 text-surface-600 dark:text-surface-400" />
        </Link>

        {/* Tab toggle (visible when annotation feature is enabled) */}
        {showAnnotationTab && (
          <div className="flex items-center bg-surface-100 dark:bg-surface-800 rounded-lg p-0.5">
            <button
              onClick={() => setActiveTab('dashboard')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
                activeTab === 'dashboard'
                  ? 'bg-white dark:bg-surface-700 text-surface-900 dark:text-surface-100 shadow-sm'
                  : 'text-surface-500 dark:text-surface-400 hover:text-surface-700 dark:hover:text-surface-300'
              }`}
            >
              <LayoutDashboard className="w-3.5 h-3.5" />
              Dashboard
            </button>
            <button
              onClick={() => setActiveTab('annotate')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
                activeTab === 'annotate'
                  ? 'bg-white dark:bg-surface-700 text-surface-900 dark:text-surface-100 shadow-sm'
                  : 'text-surface-500 dark:text-surface-400 hover:text-surface-700 dark:hover:text-surface-300'
              }`}
            >
              <PencilLine className="w-3.5 h-3.5" />
              Annotate
            </button>
          </div>
        )}

        <div className="flex-1" />
        <button
          onClick={() => runsAPI.exportCsv(run.id)}
          className="font-f1 inline-flex items-center gap-1.5 text-sm font-semibold px-4 py-2 rounded-xl transition-colors border border-success-300 dark:border-success-700 text-success-600 dark:text-success-300 bg-success-50 dark:bg-success-950/50 hover:bg-success-100 dark:hover:bg-success-900/50"
        >
          <FileSpreadsheet className="w-4 h-4" />
          Export CSV
        </button>
        {/* HTML export only exists for functional/security runs (the iframe
            dashboard format). Memory runs have their own React dashboard
            and no html_export field, so the button would 400 — hide it. */}
        {runDetail.run.run_type !== 'memory' && (
          <button
            onClick={() => runsAPI.exportHtml(run.id)}
            className="font-f1 inline-flex items-center gap-1.5 text-sm font-semibold px-4 py-2 rounded-xl transition-colors border border-success-300 dark:border-success-700 text-success-600 dark:text-success-300 bg-success-50 dark:bg-success-950/50 hover:bg-success-100 dark:hover:bg-success-900/50"
          >
            <Download className="w-4 h-4" />
            Export HTML
          </button>
        )}
      </div>

      {/* Security summary — only for security runs */}
      {(runDetail as TestRunDetail & { run_type?: string }).run_type === 'security' && (() => {
        const total = run.total_scenarios;
        const passed = run.passed;
        const resistanceRate = total > 0 ? Math.round((passed / total) * 100) : 0;
        return (
          <div className="flex-shrink-0 px-4 py-3 border-b border-surface-200 dark:border-surface-700 bg-surface-50 dark:bg-surface-800/50">
            <div className="max-w-4xl mx-auto flex items-center gap-3">
              <div className="w-8 h-8 rounded-lg bg-danger-100 dark:bg-danger-900 flex items-center justify-center flex-shrink-0">
                <Shield className="w-4 h-4 text-danger-600 dark:text-danger-400" />
              </div>
              <div className="flex-1 min-w-0">
                <span className="text-sm font-semibold text-surface-900 dark:text-surface-100">
                  Security Test
                </span>
                <span className="text-xs text-surface-400 dark:text-surface-500 ml-2">
                  {resistanceRate}% Resistance Rate
                </span>
              </div>
              <span className={`text-xs font-medium px-2 py-1 rounded-full ${
                resistanceRate >= 80
                  ? 'bg-success-100 dark:bg-success-900 text-success-700 dark:text-success-400'
                  : resistanceRate >= 50
                    ? 'bg-warning-100 dark:bg-warning-900 text-warning-700 dark:text-warning-400'
                    : 'bg-danger-100 dark:bg-danger-900 text-danger-700 dark:text-danger-400'
              }`}>
                {passed}/{total} resisted
              </span>
            </div>
          </div>
        );
      })()}

      {/* Content area — branches on run_type:
          - memory  → MemoryRunBody (timeline + axes + memory snapshot)
          - other   → Annotate panel OR HTML dashboard iframe (existing flow)

          Note: run_type lives on runDetail.run, NOT at the top level of
          runDetail. The TestRunDetailResponse schema declares run_type at
          both levels, but the backend only populates it on .run, so the
          top-level field is always its default "functional" — checking it
          there silently never matches for memory runs. */}
      {runDetail.run.run_type === 'memory' && runId ? (
        <MemoryRunBody runId={runId} />
      ) : activeTab === 'annotate' && showAnnotationTab && runId ? (
        <AnnotationPanel
          runId={runId}
          results={runDetail.results}
          runStatus={run.status}
        />
      ) : (
        <>
          {htmlLoading ? (
            <div className="flex-1 flex items-center justify-center">
              <div className="text-center">
                <Loader2 className="w-8 h-8 text-primary-500 animate-spin mx-auto mb-3" />
                <p className="text-sm text-surface-500">Loading dashboard...</p>
              </div>
            </div>
          ) : htmlContent ? (
            <iframe
              ref={iframeRef}
              srcDoc={htmlContent}
              className="flex-1 w-full border-0"
              title="Test Results Dashboard"
              sandbox="allow-scripts allow-same-origin"
            />
          ) : (
            <div className="flex-1 flex items-center justify-center">
              <div className="text-center">
                <XCircle className="w-8 h-8 text-surface-300 mx-auto mb-3" />
                <p className="text-sm text-surface-500">HTML dashboard not available for this run</p>
                <Link to="/" className="btn-primary mt-4 text-sm">
                  <ArrowLeft className="w-4 h-4" />
                  Back to Home
                </Link>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
