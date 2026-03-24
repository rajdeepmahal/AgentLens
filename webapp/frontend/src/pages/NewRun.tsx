import { useState, useCallback, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  RotateCcw,
  Play,
  PanelRightClose,
  PanelRightOpen,
  Settings2,
  Upload,
  PenLine,
  Blocks,
} from 'lucide-react';
import FileUpload from '../components/FileUpload';
import InlinePromptComposer from '../components/InlinePromptComposer';
import ConfigForm, { ConfigFormData } from '../components/ConfigForm';
import { GroundTruthConfig } from '../components/GroundTruthUpload';
import GroundTruthUpload from '../components/GroundTruthUpload';
import FileAttachmentUpload, { AttachmentConfig } from '../components/FileAttachmentUpload';
import Tooltip from '../components/Tooltip';
import { FEATURE_FLAGS } from '../featureFlags';
import ProgressTracker from '../components/ProgressTracker';
import { runsAPI, APIError } from '../api/client';
import type { EvaluationMode, ScenarioSummary, RunCompletedEvent, InlinePromptData } from '../types';

type InputMode = 'upload' | 'inline' | 'build_agents';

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
  const [inputMode, setInputMode] = useState<InputMode>(() => {
    return (sessionStorage.getItem('qagent_input_mode') as InputMode) || 'upload';
  });
  const [inlinePrompts, setInlinePrompts] = useState<InlinePromptData[]>([]);
  const [inlineGroundTruth, setInlineGroundTruth] = useState<GroundTruthConfig | null>(null);
  const [evaluationMode, setEvaluationMode] = useState<EvaluationMode>('judge');

  // Derived: whether any ground truth files are uploaded (either mode)
  const hasGroundTruth = !!(groundTruthConfig?.datasetFileIds?.length || inlineGroundTruth?.datasetFileIds?.length);

  // Auto-switch evaluation mode when GT files are added/removed
  useEffect(() => {
    if (hasGroundTruth && evaluationMode === 'judge') {
      setEvaluationMode('ground_truth');
    } else if (!hasGroundTruth && evaluationMode === 'ground_truth') {
      setEvaluationMode('judge');
    }
  }, [hasGroundTruth]); // eslint-disable-line react-hooks/exhaustive-deps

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
  }, []);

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

  /** Block runs when file attachments conflict with shared session mode. */
  const validateFileAttachmentSessionMode = (): string | null => {
    if (!config || config.conversation_mode !== 'shared') return null;

    // CSV Upload mode: file attachments are global (shared across all scenarios),
    // so shared session mode works correctly — the file persists in chat context.
    if (inputMode === 'upload') return null;

    // Inline / Build Agents mode: block if different files across prompts
    const promptsWithFiles = inlinePrompts.filter(
      p => (p.attachmentIds?.length ?? 0) > 0 || p.attachmentId
    );
    if (promptsWithFiles.length < 2) return null;

    const normalizeIds = (p: InlinePromptData): string => {
      const ids = p.attachmentIds?.length
        ? [...p.attachmentIds].sort()
        : (p.attachmentId ? [p.attachmentId] : []);
      return ids.join(',');
    };
    const uniqueSets = new Set(promptsWithFiles.map(normalizeIds));
    if (uniqueSets.size > 1) {
      return '"Single chat session" can only process one file attachment across all prompts. Switch to "Separate chats" in the config panel, or use the same file on all prompts.';
    }

    return null;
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

    const sessionErr = validateFileAttachmentSessionMode();
    if (sessionErr) {
      setError(sessionErr);
      setConfigCollapsed(false);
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
        conversation_mode: config.conversation_mode,
        stream_enabled: config.stream_enabled,
        parallel_workers: config.parallel_workers,
        run_count: config.run_count,
        scenario_ids: currentSelection,
        ...(groundTruthConfig?.datasetFileId ? {
          ground_truth_file_id: groundTruthConfig.datasetFileId,
          ground_truth_file_ids: groundTruthConfig.datasetFileIds,
          data_dictionary_file_id: groundTruthConfig.dictionaryFileId,
          tolerance_value: groundTruthConfig.toleranceValue,
          tolerance_mode: groundTruthConfig.toleranceMode,
          evaluation_mode: evaluationMode,
        } : {}),
        ...(attachmentConfig?.fileIds?.length ? {
          file_attachment_ids: attachmentConfig.fileIds,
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

  const handleStartInlineRun = async () => {
    if (!config || inlinePrompts.length === 0) return;

    const err = validateConfig();
    if (err) {
      setError(err);
      setConfigCollapsed(false);
      focusFirstEmptyField();
      return;
    }

    // Validate all prompts have text and at least one criterion
    for (let i = 0; i < inlinePrompts.length; i++) {
      if (!inlinePrompts[i].prompt.trim()) {
        setError(`Prompt ${i + 1} is empty`);
        return;
      }
      if (!inlinePrompts[i].criteria.some(c => c.trim().length > 0)) {
        setError(`Prompt ${i + 1} needs at least one judge criterion`);
        return;
      }
    }

    const sessionErr = validateFileAttachmentSessionMode();
    if (sessionErr) {
      setError(sessionErr);
      setConfigCollapsed(false);
      return;
    }

    setIsStarting(true);
    setError(null);

    try {
      const result = await runsAPI.startInline({
        inline_scenarios: inlinePrompts.map(p => ({
          prompt: p.prompt,
          judge_criteria: p.criteria.filter(c => c.trim().length > 0),
          ...(p.attachmentIds?.length ? { file_attachment_ids: p.attachmentIds } : p.attachmentId ? { file_attachment_id: p.attachmentId } : {}),
          ...(p.expectedTool?.trim() ? { expected_tool: p.expectedTool.trim() } : {}),
          ...(p.maxTurns ? { max_turns: p.maxTurns } : {}),
          ...(p.isUnscripted ? { is_unscripted: true } : {}),
        })),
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
        conversation_mode: config.conversation_mode,
        stream_enabled: config.stream_enabled,
        parallel_workers: config.parallel_workers,
        run_count: config.run_count,
        ...(inlineGroundTruth?.datasetFileId ? {
          ground_truth_file_id: inlineGroundTruth.datasetFileId,
          ground_truth_file_ids: inlineGroundTruth.datasetFileIds,
          data_dictionary_file_id: inlineGroundTruth.dictionaryFileId,
          tolerance_value: inlineGroundTruth.toleranceValue,
          tolerance_mode: inlineGroundTruth.toleranceMode,
          evaluation_mode: evaluationMode,
        } : {}),
      });

      const totalWithRunCount = inlinePrompts.length * (config.run_count || 1);
      setRunId(result.id);
      setIsRunActive(true);
      sessionStorage.setItem('qagent_active_run', result.id);
      sessionStorage.setItem('qagent_active_run_total', String(totalWithRunCount));
    } catch (err) {
      if (err instanceof APIError) {
        setError(err.message);
      } else {
        setError('Failed to start inline run');
      }
    } finally {
      setIsStarting(false);
    }
  };

  const handleStartAgentRun = async () => {
    if (!config || inlinePrompts.length === 0) return;

    const err = validateConfig();
    if (err) {
      setError(err);
      setConfigCollapsed(false);
      focusFirstEmptyField();
      return;
    }

    // Validate all prompts have text and at least one criterion
    for (let i = 0; i < inlinePrompts.length; i++) {
      if (!inlinePrompts[i].prompt.trim()) {
        setError(`Prompt ${i + 1} is empty`);
        return;
      }
      if (!inlinePrompts[i].criteria.some(c => c.trim().length > 0)) {
        setError(`Prompt ${i + 1} needs at least one judge criterion`);
        return;
      }
    }

    const sessionErr = validateFileAttachmentSessionMode();
    if (sessionErr) {
      setError(sessionErr);
      setConfigCollapsed(false);
      return;
    }

    setIsStarting(true);
    setError(null);

    try {
      const result = await runsAPI.startInline({
        inline_scenarios: inlinePrompts.map(p => ({
          prompt: p.prompt,
          judge_criteria: p.criteria.filter(c => c.trim().length > 0),
          ...(p.attachmentIds?.length ? { file_attachment_ids: p.attachmentIds } : p.attachmentId ? { file_attachment_id: p.attachmentId } : {}),
          ...(p.expectedTool?.trim() ? { expected_tool: p.expectedTool.trim() } : {}),
          ...(p.maxTurns ? { max_turns: p.maxTurns } : {}),
          ...(p.isUnscripted ? { is_unscripted: true } : {}),
        })),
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
        conversation_mode: config.conversation_mode,
        stream_enabled: config.stream_enabled,
        parallel_workers: config.parallel_workers,
        run_count: config.run_count,
        endpoint_mode: 'conversation',
        tool_groups: ['standard', 'dashboardPresentation'],
        ...(inlineGroundTruth?.datasetFileId ? {
          ground_truth_file_id: inlineGroundTruth.datasetFileId,
          ground_truth_file_ids: inlineGroundTruth.datasetFileIds,
          data_dictionary_file_id: inlineGroundTruth.dictionaryFileId,
          tolerance_value: inlineGroundTruth.toleranceValue,
          tolerance_mode: inlineGroundTruth.toleranceMode,
          evaluation_mode: evaluationMode,
        } : {}),
      });

      const totalWithRunCount = inlinePrompts.length * (config.run_count || 1);
      setRunId(result.id);
      setIsRunActive(true);
      sessionStorage.setItem('qagent_active_run', result.id);
      sessionStorage.setItem('qagent_active_run_total', String(totalWithRunCount));
    } catch (err) {
      if (err instanceof APIError) {
        setError(err.message);
      } else {
        setError('Failed to start agent run');
      }
    } finally {
      setIsStarting(false);
    }
  };

  const handleModeSwitch = (mode: InputMode) => {
    setInputMode(mode);
    sessionStorage.setItem('qagent_input_mode', mode);
    setError(null);
  };

  const handleRunComplete = (results: RunCompletedEvent) => {
    console.log('Run completed:', results);
    setIsRunActive(false);
    // Clear session so a page refresh doesn't re-lock the UI
    sessionStorage.removeItem('qagent_active_run');
    sessionStorage.removeItem('qagent_active_run_total');
  };

  const handleReset = () => {
    setUploadedFile(null);
    setCurrentSelection(null);
    setGroundTruthConfig(null);
    setAttachmentConfig(null);
    setInlinePrompts([]);
    setInlineGroundTruth(null);
    sessionStorage.removeItem('qagent_inline_prompts');
    sessionStorage.removeItem('qagent_agent_prompts');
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

  const uploadScenarioCount = currentSelection?.length ?? uploadedFile?.scenarios.length ?? storedScenarioCount;
  const validInlineCount = inlinePrompts.filter(
    p => p.prompt.trim().length > 0 && p.criteria.some(c => c.trim().length > 0)
  ).length;
  const scenarioCount = inputMode === 'upload' ? uploadScenarioCount : validInlineCount; // build_agents uses same count as inline
  const validationError = validateConfig();

  // Check if any selected scenarios require a file attachment (upload mode only)
  const selectedScenarios = uploadedFile?.scenarios.filter(s =>
    currentSelection === null || currentSelection.includes(s.testrail_id)
  ) ?? [];
  const hasAttachmentScenarios = selectedScenarios.some(s => s.has_file_attachment);
  const attachmentMissing = hasAttachmentScenarios && !attachmentConfig;

  const inlineReady = validInlineCount > 0;

  const canRun = inputMode === 'upload'
    ? (!!uploadedFile && uploadScenarioCount > 0 && validationError === null && !attachmentMissing)
    : (inlineReady && validationError === null); // build_agents follows same logic as inline

  // Total page height = 100vh minus top bar (3rem = 48px)
  const PAGE_HEIGHT = 'calc(100vh - 3rem)';

  return (
    <div className="animate-fade-in flex flex-col gap-4" style={{ height: PAGE_HEIGHT }}>

      {/* ── Top bar: title + actions ── */}
      <div className="flex items-center justify-between gap-2 xl:gap-4 flex-shrink-0">
        <h1 className="font-f1-wide text-xl font-bold bg-gradient-to-r from-primary-700 via-primary-600 to-indigo-600 bg-clip-text text-transparent">New Test Run</h1>

        <div className="flex items-center gap-2 flex-shrink-0">
          {/* Error pill */}
          {error && (
            <div className="flex items-center gap-1.5 px-3 py-1.5 bg-danger-50 dark:bg-danger-950 border border-danger-200 dark:border-danger-800 rounded-lg text-xs text-danger-600 dark:text-danger-400">
              <AlertCircle className="w-3.5 h-3.5 flex-shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Remember settings */}
          <label className="font-f1 flex items-center gap-2 px-3 py-2 rounded-lg text-sm text-warning-700 dark:text-warning-500/80 hover:bg-white dark:hover:bg-surface-800 hover:border hover:border-surface-200 dark:hover:border-surface-600 cursor-pointer select-none transition-all">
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
            onClick={inputMode === 'upload' ? handleStartRun : inputMode === 'build_agents' ? handleStartAgentRun : handleStartInlineRun}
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
                {inputMode === 'upload'
                  ? (uploadedFile
                      ? `Run ${scenarioCount} Scenario${scenarioCount !== 1 ? 's' : ''}${config && config.run_count > 1 ? ` x ${config.run_count}` : ''}${groundTruthConfig?.datasetFileIds?.length ? ' + Grounding' : ''}`
                      : 'Run Tests')
                  : inputMode === 'build_agents'
                    ? `Build & Test ${validInlineCount} Agent${validInlineCount !== 1 ? 's' : ''}${inlineGroundTruth?.datasetFileIds?.length ? ' + Grounding' : ''}`
                    : `Run${inlineGroundTruth?.datasetFileIds?.length ? ' + Grounding' : ''}`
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

        {/* Left — mode toggle + content */}
        <div className="flex-1 min-w-0 flex flex-col">
          {/* Mode toggle */}
          <div className="flex-shrink-0 flex items-center gap-2 mb-3">
            <button
              onClick={() => handleModeSwitch('upload')}
              disabled={isRunActive}
              className={`font-f1 flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors border
                ${inputMode === 'upload'
                  ? 'border-success-300 dark:border-success-700 text-success-600 dark:text-success-300 bg-success-50 dark:bg-success-950/50'
                  : 'border-surface-200 dark:border-surface-600 text-surface-500 dark:text-surface-400 bg-surface-50 dark:bg-surface-800/50 hover:border-surface-300 dark:hover:border-surface-500 hover:text-surface-700 dark:hover:text-surface-300'
                } disabled:opacity-50 disabled:cursor-not-allowed`}
            >
              <Upload className="w-3.5 h-3.5" />
              Upload File
            </button>
            <button
              onClick={() => handleModeSwitch('inline')}
              disabled={isRunActive}
              className={`font-f1 flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors border
                ${inputMode === 'inline'
                  ? 'border-success-300 dark:border-success-700 text-success-600 dark:text-success-300 bg-success-50 dark:bg-success-950/50'
                  : 'border-surface-200 dark:border-surface-600 text-surface-500 dark:text-surface-400 bg-surface-50 dark:bg-surface-800/50 hover:border-surface-300 dark:hover:border-surface-500 hover:text-surface-700 dark:hover:text-surface-300'
                } disabled:opacity-50 disabled:cursor-not-allowed`}
            >
              <PenLine className="w-3.5 h-3.5" />
              Write Prompts
            </button>
            <button
              onClick={() => handleModeSwitch('build_agents')}
              disabled={isRunActive}
              className={`font-f1 flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors border
                ${inputMode === 'build_agents'
                  ? 'border-success-300 dark:border-success-700 text-success-600 dark:text-success-300 bg-success-50 dark:bg-success-950/50'
                  : 'border-surface-200 dark:border-surface-600 text-surface-500 dark:text-surface-400 bg-surface-50 dark:bg-surface-800/50 hover:border-surface-300 dark:hover:border-surface-500 hover:text-surface-700 dark:hover:text-surface-300'
                } disabled:opacity-50 disabled:cursor-not-allowed`}
            >
              <Blocks className="w-3.5 h-3.5" />
              Build Agents
            </button>

            {/* Spacer */}
            <div className="flex-1" />

            {/* Evaluation mode toggle */}
            <div className="flex items-center gap-1.5">
              <span className="text-xs font-medium text-surface-400 dark:text-surface-500">Evaluate:</span>
              <Tooltip text="AI reviews the agent's response against your judge criteria for relevance, completeness, and faithfulness">
                <button
                  onClick={() => setEvaluationMode('judge')}
                  disabled={isRunActive}
                  className={`font-f1 flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors border
                    ${evaluationMode === 'judge'
                      ? 'border-primary-300 dark:border-primary-700 text-primary-600 dark:text-primary-300 bg-primary-50 dark:bg-primary-950/50'
                      : 'border-surface-200 dark:border-surface-600 text-surface-500 dark:text-surface-400 bg-surface-50 dark:bg-surface-800/50 hover:border-surface-300 dark:hover:border-surface-500 hover:text-surface-700 dark:hover:text-surface-300'
                    } disabled:opacity-50 disabled:cursor-not-allowed`}
                >
                  &#9878;&#65039; Judge
                </button>
              </Tooltip>
              {FEATURE_FLAGS.GROUND_TRUTH_ENABLED && (
                <Tooltip text={!hasGroundTruth
                  ? 'Upload ground truth files to enable. Verifies agent claims against your uploaded data files.'
                  : 'Extracts factual claims from the agent\'s response and verifies each one against your uploaded data files.'}>
                  <button
                    onClick={() => setEvaluationMode('ground_truth')}
                    disabled={isRunActive || !hasGroundTruth}
                    className={`font-f1 flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors border
                      ${evaluationMode === 'ground_truth'
                        ? 'border-teal-300 dark:border-teal-700 text-teal-600 dark:text-teal-300 bg-teal-50 dark:bg-teal-950/50'
                        : 'border-surface-200 dark:border-surface-600 text-surface-500 dark:text-surface-400 bg-surface-50 dark:bg-surface-800/50 hover:border-surface-300 dark:hover:border-surface-500 hover:text-surface-700 dark:hover:text-surface-300'
                      } disabled:opacity-50 disabled:cursor-not-allowed`}
                  >
                    &#128202; Ground Truth
                  </button>
                </Tooltip>
              )}
            </div>
          </div>

          {/* Content area */}
          <div className="flex-1 min-h-0 overflow-y-auto scrollbar-thin">
            {inputMode === 'upload' ? (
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
            ) : (
              <InlinePromptComposer
                key={uploadKey}
                onPromptsChange={setInlinePrompts}
                onGroundTruthChange={setInlineGroundTruth}
                disabled={isRunActive}
                llmModel={config?.llm_model}
                llmApiKey={config?.llm_api_key}
                showAgentTemplate={inputMode === 'build_agents'}
                orgContext={{
                  organization_name: config?.organization_name,
                  symbol: config?.symbol,
                  exchange: config?.exchange,
                }}
                {...(inputMode === 'build_agents' ? { endpointMode: 'conversation' as const, storageKey: 'qagent_agent_prompts' } : {})}
              />
            )}
          </div>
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
          <div className={`px-3 py-3.5 flex-shrink-0 flex items-center gap-2 ${configCollapsed ? 'border-b border-primary-100/30 dark:border-surface-700' : 'bg-gradient-to-r from-primary-600 to-indigo-600 dark:from-surface-800 dark:to-surface-800 dark:border-b dark:border-surface-700'}`}>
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
                <p className="font-f1 text-sm font-semibold text-white flex-1">Configuration</p>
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
