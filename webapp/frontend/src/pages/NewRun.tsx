import { useState, useCallback, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  RotateCcw,
  Play,
} from 'lucide-react';
import FileUpload from '../components/FileUpload';
import ConfigForm, { ConfigFormData } from '../components/ConfigForm';
import ProgressTracker from '../components/ProgressTracker';
import { runsAPI, APIError } from '../api/client';
import type { ScenarioSummary, RunCompletedEvent } from '../types';

interface UploadedFile {
  id: string;
  filename: string;
  scenarios: ScenarioSummary[];
  selectedScenarioIds: number[] | null;
}

function restoreUploadedFile(): UploadedFile | null {
  try {
    const raw = sessionStorage.getItem('qagent_uploaded_file');
    return raw ? JSON.parse(raw) : null;
  } catch { return null; }
}

export default function NewRun() {
  const navigate = useNavigate();
  const [restoredFile] = useState<UploadedFile | null>(restoreUploadedFile);
  const [uploadedFile, setUploadedFile] = useState<UploadedFile | null>(restoredFile);
  const [currentSelection, setCurrentSelection] = useState<number[] | null>(
    restoredFile?.selectedScenarioIds ?? null
  );
  const [config, setConfig] = useState<ConfigFormData | null>(null);
  const [runId, setRunId] = useState<string | null>(() =>
    sessionStorage.getItem('qagent_active_run')
  );
  // Restore the scenario count so ProgressTracker works correctly after a page refresh
  const [storedScenarioCount] = useState<number>(() => {
    const n = sessionStorage.getItem('qagent_active_run_total');
    return n ? parseInt(n, 10) : 0;
  });
  const [isRunActive, setIsRunActive] = useState(() => !!sessionStorage.getItem('qagent_active_run'));
  const [isStarting, setIsStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [rememberSettings, setRememberSettings] = useState(() => {
    return localStorage.getItem('qagent_remember_settings') !== 'false';
  });
  const [uploadKey, setUploadKey] = useState(0);

  // On mount, verify any stored runId is still alive on the backend.
  // If the run finished or the backend was restarted, clear it so we don't
  // show a stale tracker on refresh.
  useEffect(() => {
    const storedId = sessionStorage.getItem('qagent_active_run');
    if (!storedId) return;
    runsAPI.getStatus(storedId)
      .then(status => {
        if (['completed', 'failed', 'cancelled'].includes(status.status)) {
          clearRunSession();
        }
      })
      .catch(() => {
        // 404 or network error — run is gone
        clearRunSession();
      });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const clearRunSession = () => {
    sessionStorage.removeItem('qagent_active_run');
    sessionStorage.removeItem('qagent_active_run_total');
    setRunId(null);
    setIsRunActive(false);
  };

  const handleUploadSuccess = (file: UploadedFile) => {
    setUploadedFile(file);
    setCurrentSelection(file.selectedScenarioIds);
    sessionStorage.setItem('qagent_uploaded_file', JSON.stringify(file));
  };

  const handleSelectionChange = useCallback((ids: number[] | null) => {
    setCurrentSelection(ids);
    // Update the stored file with new selection
    try {
      const raw = sessionStorage.getItem('qagent_uploaded_file');
      if (raw) {
        const stored = JSON.parse(raw);
        stored.selectedScenarioIds = ids;
        sessionStorage.setItem('qagent_uploaded_file', JSON.stringify(stored));
      }
    } catch { /* ignore */ }
  }, []);

  const handleConfigChange = useCallback((newConfig: ConfigFormData) => {
    setConfig(newConfig);
  }, []);

  const validateConfig = (): string | null => {
    if (!config) return 'Configuration is required';
    if (!config.user_email) return 'Email is required';
    if (!config.password) return 'Password is required';
    if (!config.organization_id) return 'Organization ID is required';
    if (!config.user_id_q4) return 'User ID is required';
    if (!config.llm_api_key) return 'LLM API key is required';
    return null;
  };

  const handleStartRun = async () => {
    if (!uploadedFile || !config) return;

    const err = validateConfig();
    if (err) {
      setError(err);
      return;
    }

    setIsStarting(true);
    setError(null);

    try {
      const result = await runsAPI.start({
        scenario_file_id: uploadedFile.id,
        password: config.password,
        llm_api_key: config.llm_api_key,
        environment: config.environment,
        base_url: config.base_url,
        api_url: config.api_url,
        user_email: config.user_email,
        organization_id: config.organization_id,
        user_id_q4: config.user_id_q4,
        organization_name: config.organization_name,
        symbol: config.symbol,
        exchange: config.exchange,
        q4_security_id: config.q4_security_id,
        llm_model: config.llm_model,
        q_agent_version: config.q_agent_version,
        stream_enabled: config.stream_enabled,
        parallel_workers: config.parallel_workers,
        max_retries: config.max_retries,
        timeout_seconds: config.timeout_seconds,
        scenario_ids: currentSelection,
      });

      setRunId(result.id);
      setIsRunActive(true);
      sessionStorage.setItem('qagent_active_run', result.id);
      sessionStorage.setItem('qagent_active_run_total', String(scenarioCount));
    } catch (err) {
      if (err instanceof APIError) {
        setError(err.message);
      } else {
        setError('Failed to start test run');
      }
    } finally {
      setIsStarting(false);
    }
  };

  const handleRunComplete = (results: RunCompletedEvent) => {
    console.log('Run completed:', results);
    setIsRunActive(false);
  };

  const handleReset = () => {
    setUploadedFile(null);
    setCurrentSelection(null);
    setConfig(null);
    clearRunSession();
    sessionStorage.removeItem('qagent_uploaded_file');
    sessionStorage.removeItem('qagent_config_secrets');
    setError(null);
    setIsStarting(false);
    setUploadKey(k => k + 1);
  };

  const handleRememberChange = (checked: boolean) => {
    setRememberSettings(checked);
    localStorage.setItem('qagent_remember_settings', String(checked));
    if (!checked) {
      localStorage.removeItem('qagent_config');
    }
  };

  const scenarioCount = currentSelection?.length ?? uploadedFile?.scenarios.length ?? storedScenarioCount;
  const validationError = validateConfig();
  const canRun = !!uploadedFile && scenarioCount > 0 && validationError === null;

  // Total page height = 100vh minus Layout's padding (uses largest padding to prevent overflow)
  const PAGE_HEIGHT = 'calc(100vh - 64px)';

  return (
    <div className="animate-fade-in flex flex-col gap-4" style={{ height: PAGE_HEIGHT }}>

      {/* ── Top bar: title + actions ── */}
      <div className="flex items-center justify-between gap-2 xl:gap-4 flex-shrink-0">
        <h1 className="text-xl font-bold text-surface-900">New Test Run</h1>

        <div className="flex items-center gap-2 flex-shrink-0">
          {/* Error pill */}
          {error && (
            <div className="flex items-center gap-1.5 px-3 py-1.5 bg-danger-50 border border-danger-200 rounded-lg text-xs text-danger-600">
              <AlertCircle className="w-3.5 h-3.5 flex-shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Remember settings */}
          <label className="flex items-center gap-2 px-3 py-2 rounded-lg text-sm text-surface-500 hover:bg-white hover:border hover:border-surface-200 cursor-pointer select-none transition-all">
            <input
              type="checkbox"
              checked={rememberSettings}
              onChange={(e) => handleRememberChange(e.target.checked)}
              className="w-3.5 h-3.5 text-primary-600 border-surface-300 rounded focus:ring-primary-500 transition-colors"
            />
            Remember settings
          </label>

          {/* Reset */}
          <button onClick={handleReset} disabled={isRunActive} className="btn-ghost text-sm">
            <RotateCcw className="w-4 h-4" />
            Reset
          </button>

          {/* Run */}
          <button
            onClick={handleStartRun}
            disabled={isStarting || isRunActive || !canRun}
            className="btn-primary text-sm"
          >
            {isStarting ? (
              <>
                <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin flex-shrink-0" />
                Starting…
              </>
            ) : (
              <>
                <Play className="w-4 h-4 flex-shrink-0" />
                {uploadedFile
                  ? `Run ${scenarioCount} Scenario${scenarioCount !== 1 ? 's' : ''}`
                  : 'Run Tests'
                }
              </>
            )}
          </button>
        </div>
      </div>

      {/* ── Progress tracker — appears here, above panels, immediately after run starts ── */}
      {runId && (
        <div className="flex-shrink-0 animate-fade-in-up">
          <ProgressTracker
            key={runId}
            runId={runId}
            totalScenarios={scenarioCount}
            onComplete={handleRunComplete}
            onViewDetails={() => navigate(`/runs/${runId}`)}
          />
        </div>
      )}

      {/* ── Split panel — fills all remaining height ── */}
      <div className={`flex gap-5 flex-1 min-h-0 transition-opacity ${isRunActive ? 'opacity-50 pointer-events-none select-none' : ''}`}>

        {/* Left — file upload + scenario list, scrolls independently */}
        <div className="w-[40%] xl:w-[45%] flex-shrink-0 overflow-y-auto scrollbar-thin">
          <FileUpload
            key={uploadKey}
            onUploadSuccess={handleUploadSuccess}
            onSelectionChange={handleSelectionChange}
            restoredFile={restoredFile}
          />
        </div>

        {/* Right — config, scrolls independently */}
        <div className="flex-1 bg-white rounded-2xl border border-surface-200 shadow-soft flex flex-col min-h-0">
          <div className="px-5 py-3.5 border-b border-surface-100 flex-shrink-0">
            <p className="text-sm font-semibold text-surface-900">Configuration</p>
          </div>
          <div className="flex-1 overflow-y-auto scrollbar-thin px-5 py-5">
            <ConfigForm
              onConfigChange={handleConfigChange}
              rememberSettings={rememberSettings}
            />
          </div>
        </div>

      </div>

    </div>
  );
}
