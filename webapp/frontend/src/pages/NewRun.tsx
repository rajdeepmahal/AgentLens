import { useState, useCallback, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  RotateCcw,
  Play,
  PanelRightClose,
  PanelRightOpen,
  Settings2,
} from 'lucide-react';
import FileUpload from '../components/FileUpload';
import ConfigForm, { ConfigFormData } from '../components/ConfigForm';
import GroundTruthUpload, { GroundTruthConfig } from '../components/GroundTruthUpload';
import FileAttachmentUpload, { AttachmentConfig } from '../components/FileAttachmentUpload';
import ProgressTracker from '../components/ProgressTracker';
import { runsAPI, APIError } from '../api/client';
import type { ScenarioSummary, RunCompletedEvent } from '../types';

interface UploadedFile {
  id: string;
  filename: string;
  scenarios: ScenarioSummary[];
  selectedScenarioIds: number[] | null;
}

export default function NewRun() {
  const navigate = useNavigate();
  const [uploadedFile, setUploadedFile] = useState<UploadedFile | null>(null);
  const [currentSelection, setCurrentSelection] = useState<number[] | null>(null);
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
  const [configCollapsed, setConfigCollapsed] = useState(false);
  const [groundTruthConfig, setGroundTruthConfig] = useState<GroundTruthConfig | null>(null);
  const [attachmentConfig, setAttachmentConfig] = useState<AttachmentConfig | null>(null);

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

  // Auto-expand config panel after file upload if required fields are missing
  useEffect(() => {
    if (uploadedFile && configCollapsed && validateConfig() !== null) {
      setConfigCollapsed(false);
      focusFirstEmptyField();
    }
  }, [uploadedFile]); // eslint-disable-line react-hooks/exhaustive-deps

  const clearRunSession = () => {
    sessionStorage.removeItem('qagent_active_run');
    sessionStorage.removeItem('qagent_active_run_total');
    setRunId(null);
    setIsRunActive(false);
  };

  const handleUploadSuccess = (file: UploadedFile) => {
    setUploadedFile(file);
    setCurrentSelection(file.selectedScenarioIds);
  };

  const handleSelectionChange = useCallback((ids: number[] | null) => {
    setCurrentSelection(ids);
  }, []);

  const handleFileClear = useCallback(() => {
    setUploadedFile(null);
    setCurrentSelection(null);
  }, []);

  const handleConfigChange = useCallback((newConfig: ConfigFormData) => {
    setConfig(newConfig);
    setError(null);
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

  // Required fields in form order — matches validateConfig checks
  const REQUIRED_FIELD_IDS = [
    'config-user_email',
    'config-password',
    'config-organization_id',
    'config-user_id_q4',
    'config-llm_api_key',
  ] as const;

  const focusFirstEmptyField = () => {
    // Small delay to let the panel expand and the form render
    setTimeout(() => {
      for (const id of REQUIRED_FIELD_IDS) {
        const el = document.getElementById(id) as HTMLInputElement | null;
        if (el && !el.value.trim()) {
          el.focus();
          el.scrollIntoView({ behavior: 'smooth', block: 'center' });
          return;
        }
      }
    }, 350);
  };

  const handleStartRun = async () => {
    if (!uploadedFile || !config) return;

    const err = validateConfig();
    if (err) {
      setError(err);
      setConfigCollapsed(false);
      focusFirstEmptyField();
      return;
    }

    if (attachmentMissing) {
      setError('File attachment required — some selected scenarios need a file (e.g., PDF)');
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
        run_count: config.run_count,
        scenario_ids: currentSelection,
        ...(groundTruthConfig?.datasetFileId ? {
          ground_truth_file_id: groundTruthConfig.datasetFileId,
          data_dictionary_file_id: groundTruthConfig.dictionaryFileId,
          tolerance_value: groundTruthConfig.toleranceValue,
          tolerance_mode: groundTruthConfig.toleranceMode,
        } : {}),
        ...(attachmentConfig?.fileId ? {
          file_attachment_id: attachmentConfig.fileId,
        } : {}),
      });

      const totalWithRunCount = scenarioCount * (config.run_count || 1);
      setRunId(result.id);
      setIsRunActive(true);
      sessionStorage.setItem('qagent_active_run', result.id);
      sessionStorage.setItem('qagent_active_run_total', String(totalWithRunCount));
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
    setGroundTruthConfig(null);
    setAttachmentConfig(null);
    clearRunSession();
    setError(null);
    setIsStarting(false);
    setUploadKey(k => k + 1);
  };

  const handleRememberChange = (checked: boolean) => {
    setRememberSettings(checked);
    localStorage.setItem('qagent_remember_settings', String(checked));
    if (!checked) {
      localStorage.removeItem('qagent_config_profiles');
      localStorage.removeItem('qagent_last_environment');
    }
  };

  const scenarioCount = currentSelection?.length ?? uploadedFile?.scenarios.length ?? storedScenarioCount;
  const validationError = validateConfig();

  // Check if any selected scenarios require a file attachment
  const selectedScenarios = uploadedFile?.scenarios.filter(s =>
    currentSelection === null || currentSelection.includes(s.testrail_id)
  ) ?? [];
  const hasAttachmentScenarios = selectedScenarios.some(s => s.has_file_attachment);
  const attachmentMissing = hasAttachmentScenarios && !attachmentConfig;

  const canRun = !!uploadedFile && scenarioCount > 0 && validationError === null && !attachmentMissing;

  // Total page height = 100vh minus Layout's padding (uses largest padding to prevent overflow)
  const PAGE_HEIGHT = 'calc(100vh - 64px)';

  return (
    <div className="animate-fade-in flex flex-col gap-4" style={{ height: PAGE_HEIGHT }}>

      {/* ── Top bar: title + actions ── */}
      <div className="flex items-center justify-between gap-2 xl:gap-4 flex-shrink-0">
        <h1 className="text-xl font-bold bg-gradient-to-r from-primary-700 via-primary-600 to-indigo-600 bg-clip-text text-transparent">New Test Run</h1>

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
          <button onClick={handleReset} className="btn-ghost text-sm">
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
                  ? `Run ${scenarioCount} Scenario${scenarioCount !== 1 ? 's' : ''}${config && config.run_count > 1 ? ` x ${config.run_count}` : ''}${groundTruthConfig?.datasetFileId ? ' + Grounding' : ''}`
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
            totalScenarios={scenarioCount * (config?.run_count || 1)}
            onComplete={handleRunComplete}
            onViewDetails={() => navigate(`/runs/${runId}`)}
          />
        </div>
      )}

      {/* ── Split panel — fills all remaining height ── */}
      <div className={`flex gap-5 flex-1 min-h-0 transition-opacity ${isRunActive ? 'opacity-50 pointer-events-none select-none' : ''}`}>

        {/* Left — file upload + scenario list, grows when config is collapsed */}
        <div className="flex-1 min-w-0 overflow-y-auto scrollbar-thin">
          <FileUpload
            key={uploadKey}
            onUploadSuccess={handleUploadSuccess}
            onSelectionChange={handleSelectionChange}
            onClear={handleFileClear}
            afterUploadSlot={
              <>
                <GroundTruthUpload
                  key={`gt-${uploadKey}`}
                  visible
                  defaultExpanded
                  onGroundTruthChange={setGroundTruthConfig}
                />
                <FileAttachmentUpload
                  key={`att-${uploadKey}`}
                  visible
                  defaultExpanded={hasAttachmentScenarios}
                  hasAttachmentScenarios={hasAttachmentScenarios}
                  onAttachmentChange={setAttachmentConfig}
                />
              </>
            }
          />
        </div>

        {/* Right — collapsible config panel */}
        <div
          className={`
            flex-shrink-0 bg-white/85 backdrop-blur-sm rounded-2xl border border-primary-100/50 shadow-soft
            flex flex-col min-h-0 transition-all duration-300 ease-in-out overflow-hidden
            ${configCollapsed ? 'w-12' : 'w-[55%] xl:w-[50%]'}
          `}
        >
          {/* Header with collapse toggle */}
          <div className={`px-3 py-3.5 flex-shrink-0 flex items-center gap-2 ${configCollapsed ? 'border-b border-primary-100/30' : 'bg-gradient-to-r from-primary-600 to-indigo-600'}`}>
            {configCollapsed ? (
              <button
                onClick={() => setConfigCollapsed(false)}
                className="w-full flex flex-col items-center gap-2 py-1 text-surface-400 hover:text-primary-600 transition-colors"
                title="Expand configuration"
              >
                <PanelRightOpen className="w-4 h-4" />
                <Settings2 className="w-4 h-4" />
              </button>
            ) : (
              <>
                <Settings2 className="w-4 h-4 text-white/80" />
                <p className="text-sm font-semibold text-white flex-1">Configuration</p>
                <button
                  onClick={() => setConfigCollapsed(true)}
                  className="p-1 rounded-lg text-white/60 hover:text-white hover:bg-white/15 transition-colors"
                  title="Collapse configuration"
                >
                  <PanelRightClose className="w-4 h-4" />
                </button>
              </>
            )}
          </div>

          {/* Config form — hidden when collapsed */}
          {!configCollapsed && (
            <div className="flex-1 overflow-y-auto scrollbar-thin px-5 py-5">
              <ConfigForm
                onConfigChange={handleConfigChange}
                rememberSettings={rememberSettings}
              />
            </div>
          )}
        </div>

      </div>

    </div>
  );
}
