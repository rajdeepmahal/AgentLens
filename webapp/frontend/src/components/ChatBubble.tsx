import { useState } from 'react';
import {
  FileText,
  Loader2,
  AlertCircle,
  Sparkles,
  Play,
  AlertTriangle,
  CheckCircle,
  XCircle,
  ArrowRight,
  RotateCcw,
  X,
  Paperclip,
  Repeat,
  ChevronUp,
  ChevronDown,
  Cpu,
} from 'lucide-react';
import Tooltip from './Tooltip';
import { useNavigate } from 'react-router-dom';
import ProgressTracker from './ProgressTracker';
import GroundTruthUpload from './GroundTruthUpload';
import FileAttachmentUpload from './FileAttachmentUpload';
import { useChat } from '../contexts/ChatContext';
import { FEATURE_FLAGS } from '../featureFlags';
import { Scale } from 'lucide-react';
import type {
  ChatMessage,
  SystemScenariosMessage,
  SystemCompletedMessage,
  RunCompletedEvent,
} from '../types';

interface ChatBubbleProps {
  message: ChatMessage;
  onToggleScenario?: (messageId: string, scenarioId: number) => void;
  onToggleAll?: (messageId: string) => void;
  onRun?: (messageId: string) => void;
  onRunComplete?: (results: RunCompletedEvent) => void;
  onRemoveMessage?: (messageId: string) => void;
  isRunActive?: boolean;
}

function UserFileBubble({ filename, fileSize }: { filename: string; fileSize: number }) {
  return (
    <div className="flex justify-end">
      <div className="bg-gradient-to-br from-primary-600 to-indigo-600 dark:from-surface-700 dark:to-surface-600 text-white rounded-2xl rounded-tr-md px-5 py-3 max-w-xs shadow-md shadow-primary-300/20 dark:shadow-none">
        <div className="flex items-center gap-2.5">
          <FileText className="w-5 h-5 flex-shrink-0 opacity-80" />
          <div className="min-w-0">
            <p className="font-medium text-sm truncate">{filename}</p>
            <p className="text-xs text-white/60">{(fileSize / 1024).toFixed(1)} KB</p>
          </div>
        </div>
      </div>
    </div>
  );
}

function SystemWrapper({ children }: { children: React.ReactNode }) {
  return (
    <div className="bg-white/85 dark:bg-surface-900/85 backdrop-blur-sm border border-surface-200/60 dark:border-surface-700/60 rounded-xl shadow-soft w-full">
      {children}
    </div>
  );
}

function ValidatingBubble({ filename }: { filename: string }) {
  return (
    <SystemWrapper>
      <div className="px-5 py-4 flex items-center gap-3">
        <Loader2 className="w-4 h-4 text-primary-500 animate-spin flex-shrink-0" />
        <span className="text-sm text-surface-600 dark:text-surface-400">Validating <span className="font-medium text-surface-800 dark:text-surface-200">{filename}</span>...</span>
      </div>
    </SystemWrapper>
  );
}

function ValidationErrorBubble({ errorText, errors, warnings }: {
  errorText: string;
  errors: { scenario_name?: string; field?: string; message: string; line_number?: number }[];
  warnings: { scenario_name?: string; message: string }[];
}) {
  return (
    <SystemWrapper>
      <div className="p-5 space-y-3">
        <div className="flex items-start gap-2.5">
          <AlertCircle className="w-5 h-5 text-danger-500 flex-shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold text-danger-800 dark:text-danger-300 text-sm">Validation Failed</p>
            <p className="text-sm text-danger-600 dark:text-danger-400 mt-0.5">{errorText}</p>
          </div>
        </div>

        {errors.length > 0 && (
          <div className="rounded-xl overflow-hidden border border-danger-200 dark:border-danger-800">
            <div className="px-4 py-2 bg-danger-50 dark:bg-danger-950 border-b border-danger-100 dark:border-danger-800">
              <h4 className="font-semibold text-danger-800 dark:text-danger-300 text-xs uppercase tracking-wider">Errors</h4>
            </div>
            <ul className="divide-y divide-surface-100 dark:divide-surface-700">
              {errors.map((err, i) => (
                <li key={i} className="px-4 py-2.5 text-sm">
                  <div className="flex items-start gap-2">
                    <AlertCircle className="w-3.5 h-3.5 text-danger-500 flex-shrink-0 mt-0.5" />
                    <div>
                      {err.scenario_name && <span className="badge badge-danger mr-1.5">{err.scenario_name}</span>}
                      {err.field && <span className="font-mono text-xs text-surface-500 mr-1.5">{err.field}</span>}
                      <span className="text-surface-700 dark:text-surface-300">{err.message}</span>
                      {err.line_number && <span className="text-xs text-surface-400 dark:text-surface-500 ml-1">(line {err.line_number})</span>}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}

        {warnings.length > 0 && (
          <div className="rounded-xl overflow-hidden border border-warning-200 dark:border-warning-800">
            <div className="px-4 py-2 bg-warning-50 dark:bg-warning-950 border-b border-warning-100 dark:border-warning-800">
              <h4 className="font-semibold text-warning-800 dark:text-warning-300 text-xs uppercase tracking-wider">Warnings</h4>
            </div>
            <ul className="divide-y divide-surface-100 dark:divide-surface-700">
              {warnings.map((warn, i) => (
                <li key={i} className="px-4 py-2.5 text-sm">
                  <div className="flex items-start gap-2">
                    <AlertTriangle className="w-3.5 h-3.5 text-warning-500 flex-shrink-0 mt-0.5" />
                    <div>
                      {warn.scenario_name && <span className="badge badge-warning mr-1.5">{warn.scenario_name}</span>}
                      <span className="text-surface-700 dark:text-surface-300">{warn.message}</span>
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </SystemWrapper>
  );
}

function ScenariosBubble({
  message,
  onToggleScenario,
  onToggleAll,
  onRun,
  onRemoveMessage,
  isRunActive,
}: {
  message: SystemScenariosMessage;
  onToggleScenario?: (messageId: string, scenarioId: number) => void;
  onToggleAll?: (messageId: string) => void;
  onRun?: (messageId: string) => void;
  onRemoveMessage?: (messageId: string) => void;
  isRunActive?: boolean;
}) {
  const { id, scenarios, selectedIds, frozen } = message;
  const { handleGroundTruthChange, attachmentConfig, handleAttachmentChange, config, handleConfigChange, evaluationMode, setEvaluationMode, deepEval, setDeepEval, hasGroundTruth } = useChat();
  const isIsolated = config?.conversation_mode !== 'shared';
  const [runCount, setRunCount] = useState(1);
  const gtAvailable = hasGroundTruth;

  const selectedScenarios = scenarios.filter(s => selectedIds.has(s.testrail_id));
  const hasAttachmentScenarios = selectedScenarios.some(s => s.has_file_attachment);
  const attachmentMissing = hasAttachmentScenarios && !attachmentConfig;

  // Collapsed one-liner when frozen (run started/completed)
  if (frozen) {
    const selectedNames = scenarios
      .filter(s => selectedIds.has(s.testrail_id))
      .map(s => s.name);

    return (
      <SystemWrapper>
        <div className="px-4 py-2.5 flex items-center gap-2 min-w-0">
          <Sparkles className="w-4 h-4 text-primary-500 flex-shrink-0" />
          <span className="font-semibold text-surface-800 dark:text-surface-200 text-sm flex-shrink-0">Scenarios</span>
          <span className="badge badge-info flex-shrink-0">{selectedIds.size}</span>
          <span className="text-sm text-surface-500 dark:text-surface-400 truncate min-w-0">
            {selectedNames.join(', ')}
          </span>
        </div>
      </SystemWrapper>
    );
  }

  return (
    <SystemWrapper>
      <div>
        {/* Header */}
        <div className="px-4 py-2.5 bg-gradient-to-r from-primary-50 to-indigo-50 dark:from-surface-800 dark:to-surface-800 border-b border-primary-100/50 dark:border-surface-700 rounded-t-xl flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-primary-500 dark:text-surface-400" />
            <span className="font-semibold text-surface-800 dark:text-surface-200 text-sm">Scenarios</span>
            <span className="badge badge-info">
              {selectedIds.size} / {scenarios.length}{isIsolated && runCount > 1 ? ` × ${runCount}` : ''}
            </span>
          </div>
          <div className="flex items-center gap-3">
            {/* Evaluation mode controls */}
            <div className="flex items-center gap-1.5 mr-1">
              <Tooltip text="AI reviews the agent's response against your judge criteria for relevance, completeness, and faithfulness">
                <button
                  onClick={() => setEvaluationMode('judge')}
                  disabled={isRunActive}
                  className={`font-f1 px-2.5 py-1 text-xs font-semibold rounded-lg transition-colors border
                    ${evaluationMode === 'judge'
                      ? 'border-primary-300 dark:border-primary-700 text-primary-600 dark:text-primary-300 bg-primary-50 dark:bg-primary-950/50'
                      : 'border-surface-200 dark:border-surface-600 text-surface-400 dark:text-surface-500 hover:text-surface-600 dark:hover:text-surface-300'
                    } disabled:opacity-50 disabled:cursor-not-allowed`}
                >
                  <Scale className="w-3 h-3 inline mr-1" />Judge
                </button>
              </Tooltip>
              {FEATURE_FLAGS.GROUND_TRUTH_ENABLED && (
                <Tooltip text={gtAvailable
                  ? 'Extracts factual claims from the agent\'s response and verifies each one against your uploaded data files.'
                  : 'Upload ground truth files in the Factual Grounding section to enable this mode.'}>
                  <button
                    onClick={() => gtAvailable && setEvaluationMode('ground_truth')}
                    disabled={isRunActive || !gtAvailable}
                    className={`font-f1 px-2.5 py-1 text-xs font-semibold rounded-lg transition-colors border
                      ${evaluationMode === 'ground_truth'
                        ? 'border-teal-300 dark:border-teal-700 text-teal-600 dark:text-teal-300 bg-teal-50 dark:bg-teal-950/50'
                        : gtAvailable
                          ? 'border-surface-200 dark:border-surface-600 text-surface-400 dark:text-surface-500 hover:text-surface-600 dark:hover:text-surface-300'
                          : 'border-surface-200/50 dark:border-surface-700/50 text-surface-300 dark:text-surface-600'
                      } disabled:opacity-50 disabled:cursor-not-allowed`}
                  >
                    &#128202; Ground Truth
                  </button>
                </Tooltip>
              )}
              <Tooltip text={FEATURE_FLAGS.DEEP_EVAL_ENABLED
                ? 'Auto-CoT Deep Evaluation: generates detailed sub-steps for each criterion before judging, improving accuracy for complex criteria (~5-10s extra)'
                : 'Deep Eval — coming soon'}>
                <button
                  onClick={() => FEATURE_FLAGS.DEEP_EVAL_ENABLED && setDeepEval(!deepEval)}
                  disabled={isRunActive || !FEATURE_FLAGS.DEEP_EVAL_ENABLED || evaluationMode !== 'judge'}
                  className={`font-f1 px-2.5 py-1 text-xs font-semibold rounded-lg transition-colors border flex items-center gap-1
                    ${!FEATURE_FLAGS.DEEP_EVAL_ENABLED || evaluationMode !== 'judge'
                      ? 'border-surface-200/50 dark:border-surface-700/50 text-surface-300 dark:text-surface-600 cursor-not-allowed'
                      : deepEval
                        ? 'border-amber-300 dark:border-amber-700 text-amber-600 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/50'
                        : 'border-surface-200 dark:border-surface-600 text-surface-400 dark:text-surface-500 hover:text-surface-600 dark:hover:text-surface-300'
                    } disabled:opacity-50 disabled:cursor-not-allowed`}
                >
                  <Sparkles className="w-3 h-3" />
                  Deep Eval
                </button>
              </Tooltip>
            </div>

            {/* Parallel workers — only in isolated mode */}
            {isIsolated && (
              <Tooltip text="Parallel workers: 1–4 concurrent requests">
                <div className="flex items-center gap-0.5 px-1.5 py-0.5 rounded-md border border-primary-300 dark:border-primary-700 bg-primary-50 dark:bg-primary-950/50">
                  <Cpu className="w-3 h-3 text-primary-600 dark:text-primary-400" />
                  <span className="text-xs font-bold text-primary-700 dark:text-primary-300 w-4 text-center select-none">
                    {config?.parallel_workers ?? 1}
                  </span>
                  <div className="flex flex-col">
                    <button
                      onClick={() => config && handleConfigChange({ ...config, parallel_workers: Math.min(4, (config.parallel_workers ?? 1) + 1) })}
                      disabled={isRunActive || (config?.parallel_workers ?? 1) >= 4}
                      className="p-0 leading-none text-primary-600 dark:text-primary-400 hover:text-primary-800 dark:hover:text-primary-200 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
                      aria-label="Increase parallel workers"
                    >
                      <ChevronUp className="w-3 h-3" />
                    </button>
                    <button
                      onClick={() => config && handleConfigChange({ ...config, parallel_workers: Math.max(1, (config.parallel_workers ?? 1) - 1) })}
                      disabled={isRunActive || (config?.parallel_workers ?? 1) <= 1}
                      className="p-0 leading-none text-primary-600 dark:text-primary-400 hover:text-primary-800 dark:hover:text-primary-200 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
                      aria-label="Decrease parallel workers"
                    >
                      <ChevronDown className="w-3 h-3" />
                    </button>
                  </div>
                </div>
              </Tooltip>
            )}
            {/* Run count — only in isolated mode */}
            {isIsolated && (
              <Tooltip text="Run count: 1–10 times per scenario">
                <div className="flex items-center gap-0.5 px-1.5 py-0.5 rounded-md border border-success-300 dark:border-success-700 bg-success-50 dark:bg-success-950/50">
                  <Repeat className="w-3 h-3 text-success-600 dark:text-success-400" />
                  <span className="text-xs font-bold text-success-700 dark:text-success-300 w-4 text-center select-none">
                    {runCount}
                  </span>
                  <div className="flex flex-col">
                    <button
                      onClick={() => setRunCount(prev => Math.min(10, prev + 1))}
                      disabled={isRunActive || runCount >= 10}
                      className="p-0 leading-none text-success-600 dark:text-success-400 hover:text-success-800 dark:hover:text-success-200 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
                      aria-label="Increase run count"
                    >
                      <ChevronUp className="w-3 h-3" />
                    </button>
                    <button
                      onClick={() => setRunCount(prev => Math.max(1, prev - 1))}
                      disabled={isRunActive || runCount <= 1}
                      className="p-0 leading-none text-success-600 dark:text-success-400 hover:text-success-800 dark:hover:text-success-200 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
                      aria-label="Decrease run count"
                    >
                      <ChevronDown className="w-3 h-3" />
                    </button>
                  </div>
                </div>
              </Tooltip>
            )}
            <button
              onClick={() => {
                if (config && handleConfigChange) {
                  handleConfigChange({ ...config, run_count: isIsolated ? runCount : 1 });
                }
                onRun?.(id);
              }}
              disabled={selectedIds.size === 0 || isRunActive || attachmentMissing}
              title={`Run ${selectedIds.size} scenario${selectedIds.size !== 1 ? 's' : ''}${runCount > 1 ? ` x ${runCount}` : ''}`}
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors border border-success-300 dark:border-success-700 text-success-600 dark:text-success-300 bg-success-50 dark:bg-success-950/50 hover:bg-success-100 dark:hover:bg-success-900/50 disabled:opacity-40 disabled:cursor-not-allowed"
            >
              <Play className="w-3.5 h-3.5" />
              Run
            </button>
            <button
              type="button"
              onClick={() => onToggleAll?.(id)}
              className="px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors border border-primary-300 dark:border-primary-700 text-primary-600 dark:text-primary-300 bg-primary-50 dark:bg-primary-950/50 hover:bg-primary-100 dark:hover:bg-primary-900/50"
            >
              {selectedIds.size === scenarios.length ? 'Clear all' : 'Select all'}
            </button>
            <button
              onClick={() => onRemoveMessage?.(id)}
              title="Dismiss"
              className="p-1.5 rounded-lg transition-all
                text-surface-400 dark:text-surface-500
                hover:text-danger-600 dark:hover:text-danger-400
                hover:bg-danger-50 dark:hover:bg-danger-950"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Table */}
        <div className="overflow-y-auto overflow-x-hidden max-h-[572px]" style={{ scrollbarWidth: 'none', WebkitOverflowScrolling: 'touch' }}>
          <table className="w-full text-sm border-collapse border-0">
            <thead className="bg-surface-50 dark:bg-surface-800 sticky top-0 z-10">
              <tr>
                <th className="px-3 py-2 w-10"></th>
                <th className="px-3 py-2 text-left font-semibold text-surface-500 dark:text-surface-400 text-xs uppercase tracking-wider w-8">#</th>
                <th className="px-3 py-2 text-left font-semibold text-surface-500 dark:text-surface-400 text-xs uppercase tracking-wider">Name</th>
              </tr>
            </thead>
            <tbody className="[&>tr+tr]:border-t [&>tr+tr]:border-surface-100 dark:[&>tr+tr]:border-surface-700">
              {scenarios.map((s) => (
                <tr
                  key={s.testrail_id}
                  onClick={() => onToggleScenario?.(id, s.testrail_id)}
                  className={`transition-colors duration-150 cursor-pointer ${
                    selectedIds.has(s.testrail_id)
                      ? 'bg-primary-50/70 hover:bg-primary-100/70 dark:bg-primary-950/50 dark:hover:bg-primary-900/50'
                      : 'hover:bg-surface-50 dark:hover:bg-surface-800'
                  }`}
                >
                  <td className="px-3 py-2">
                    <input
                      type="checkbox"
                      checked={selectedIds.has(s.testrail_id)}
                      onChange={() => onToggleScenario?.(id, s.testrail_id)}
                      onClick={(e) => e.stopPropagation()}
                      className="w-4 h-4 text-primary-600 border-surface-300 rounded focus:ring-primary-500 transition-colors"
                    />
                  </td>
                  <td className="px-3 py-2 text-surface-400 dark:text-surface-500 text-xs">{scenarios.indexOf(s) + 1}</td>
                  <td className="px-3 py-2 text-surface-900 dark:text-surface-100 font-medium text-sm">
                    {s.name}
                    {s.has_file_attachment && (
                      <span className="ml-1.5 inline-flex items-center text-amber-500 dark:text-amber-400" title="Requires file attachment">
                        <Paperclip className="w-3 h-3" />
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Attachment required banner — lists which scenarios need a file */}
        {hasAttachmentScenarios && !attachmentConfig && (() => {
          const needsFile = selectedScenarios.filter(s => s.has_file_attachment);
          return (
            <div className="mx-4 mt-3 mb-1 px-3 py-2.5 rounded-lg bg-amber-50 dark:bg-amber-950 border border-amber-200 dark:border-amber-800 animate-fade-in">
              <div className="flex items-center gap-2 mb-1.5">
                <AlertTriangle className="w-4 h-4 text-amber-500 flex-shrink-0" />
                <p className="text-xs font-semibold text-amber-700 dark:text-amber-300">
                  {needsFile.length} scenario{needsFile.length !== 1 ? 's' : ''} require{needsFile.length === 1 ? 's' : ''} a file attachment:
                </p>
              </div>
              <div className="ml-6 space-y-0.5">
                {needsFile.slice(0, 5).map((s) => (
                  <p key={s.testrail_id} className="text-xs text-amber-600 dark:text-amber-400 truncate">
                    #{scenarios.indexOf(s) + 1} {s.name}
                  </p>
                ))}
                {needsFile.length > 5 && (
                  <p className="text-xs text-amber-500 dark:text-amber-500">
                    +{needsFile.length - 5} more
                  </p>
                )}
              </div>
              <p className="ml-6 mt-1.5 text-xs text-amber-500 dark:text-amber-500">
                Upload a file below or uncheck these scenarios to continue.
              </p>
            </div>
          );
        })()}

        {/* Ground Truth Upload — between table and Run button */}
        <GroundTruthUpload
          visible
          defaultExpanded={false}
          onGroundTruthChange={handleGroundTruthChange}
        />

        {/* File Attachment Upload — between Ground Truth and Run button */}
        <FileAttachmentUpload
          visible
          defaultExpanded={hasAttachmentScenarios}
          hasAttachmentScenarios={hasAttachmentScenarios}
          onAttachmentChange={handleAttachmentChange}
        />

      </div>
    </SystemWrapper>
  );
}

function RunningBubble({ runId, totalScenarios, onRunComplete }: {
  runId: string;
  totalScenarios: number;
  onRunComplete?: (results: RunCompletedEvent) => void;
}) {
  const navigate = useNavigate();
  return (
    <ProgressTracker
      key={runId}
      runId={runId}
      totalScenarios={totalScenarios}
      onComplete={onRunComplete}
      onViewDetails={() => navigate(`/runs/${runId}`)}
    />
  );
}

function CompletedBubble({ message, isRunActive }: { message: SystemCompletedMessage; isRunActive?: boolean }) {
  const navigate = useNavigate();
  const { handleRerun, messages } = useChat();
  // Only show Rerun on the most recent completed bubble AND only if no newer scenarios have been loaded
  const isLatestCompleted = messages.filter(m => m.type === 'system_completed').pop()?.id === message.id;
  const completedIdx = messages.findIndex(m => m.id === message.id);
  const hasNewerScenarios = messages.slice(completedIdx + 1).some(m => m.type === 'system_scenarios' || m.type === 'system_running');
  const canRerun = isLatestCompleted && !hasNewerScenarios;
  const hasFailures = message.failed > 0;
  const hasNeedsReview = message.needsReview > 0;
  const isSuccess = message.status === 'completed' && message.passed > 0 && !hasFailures && !hasNeedsReview;
  const isNeedsReview = !hasFailures && hasNeedsReview;
  const passRate = message.totalScenarios > 0
    ? Math.round((message.passed / message.totalScenarios) * 100)
    : 0;
  const mins = Math.floor(message.durationSeconds / 60);
  const secs = Math.round(message.durationSeconds % 60);
  const duration = mins > 0 ? `${mins}m ${secs}s` : `${secs}s`;

  const label = isSuccess ? 'Run Completed' : isNeedsReview ? 'Run Needs Review' : 'Run Failed';
  const Icon = isSuccess ? CheckCircle : isNeedsReview ? AlertTriangle : XCircle;
  const iconColor = isSuccess ? 'text-success-500' : isNeedsReview ? 'text-warning-500' : 'text-danger-500';

  return (
    <SystemWrapper>
      <div className="px-4 py-3 space-y-3">
        {/* Top row: label + buttons */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3 min-w-0">
            <Icon className={`w-5 h-5 ${iconColor} flex-shrink-0`} />
            <p className="text-sm font-semibold text-surface-900 dark:text-surface-100">
              {label}
            </p>
          </div>
          <div className="flex items-center gap-2 flex-shrink-0">
            {canRerun && (
              <button
                onClick={() => handleRerun(message.id)}
                disabled={isRunActive}
                className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors border border-primary-300 dark:border-primary-700 text-primary-600 dark:text-primary-300 bg-primary-50 dark:bg-primary-950/50 hover:bg-primary-100 dark:hover:bg-primary-900/50 disabled:opacity-40 disabled:cursor-not-allowed"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Rerun
              </button>
            )}
            <button
              onClick={() => navigate(`/runs/${message.runId}`)}
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors border border-success-300 dark:border-success-700 text-success-600 dark:text-success-300 bg-success-50 dark:bg-success-950/50 hover:bg-success-100 dark:hover:bg-success-900/50"
            >
              View Results
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
        {/* Stats row */}
        <div className="flex items-center gap-2 flex-wrap">
          <span className="inline-flex items-center gap-1 px-2 py-1 text-xs font-semibold rounded-md bg-success-50 dark:bg-success-950/50 text-success-600 dark:text-success-300 border border-success-200 dark:border-success-800">
            {message.passed} passed
          </span>
          <span className={`inline-flex items-center gap-1 px-2 py-1 text-xs font-semibold rounded-md border ${
            message.failed > 0
              ? 'bg-danger-50 dark:bg-danger-950/50 text-danger-600 dark:text-danger-300 border-danger-200 dark:border-danger-800'
              : 'bg-surface-50 dark:bg-surface-800/50 text-surface-400 dark:text-surface-500 border-surface-200 dark:border-surface-700'
          }`}>
            {message.failed} failed
          </span>
          <span className={`inline-flex items-center gap-1 px-2 py-1 text-xs font-semibold rounded-md border ${
            message.needsReview > 0
              ? 'bg-warning-50 dark:bg-warning-950/50 text-warning-600 dark:text-warning-300 border-warning-200 dark:border-warning-800'
              : 'bg-surface-50 dark:bg-surface-800/50 text-surface-400 dark:text-surface-500 border-surface-200 dark:border-surface-700'
          }`}>
            {message.needsReview} review
          </span>
          {passRate < 100 && (
            <>
              <span className="text-xs text-surface-400 dark:text-surface-500">·</span>
              <span className="text-xs font-medium text-surface-600 dark:text-surface-300">{passRate}% pass rate</span>
            </>
          )}
          <span className="text-xs text-surface-400 dark:text-surface-500">·</span>
          <span className="text-xs text-surface-500 dark:text-surface-400">{duration}</span>
        </div>
      </div>
    </SystemWrapper>
  );
}

export default function ChatBubble({
  message,
  onToggleScenario,
  onToggleAll,
  onRun,
  onRunComplete,
  onRemoveMessage,
  isRunActive,
}: ChatBubbleProps) {
  switch (message.type) {
    case 'user_file':
      return <UserFileBubble filename={message.filename} fileSize={message.fileSize} />;

    case 'system_validating':
      return <ValidatingBubble filename={message.filename} />;

    case 'system_validation_error':
      return (
        <ValidationErrorBubble
          errorText={message.errorText}
          errors={message.errors}
          warnings={message.warnings}
        />
      );

    case 'system_scenarios':
      return (
        <ScenariosBubble
          message={message}
          onToggleScenario={onToggleScenario}
          onToggleAll={onToggleAll}
          onRun={onRun}
          onRemoveMessage={onRemoveMessage}
          isRunActive={isRunActive}
        />
      );

    case 'system_running':
      return (
        <RunningBubble
          runId={message.runId}
          totalScenarios={message.totalScenarios}
          onRunComplete={onRunComplete}
        />
      );

    case 'system_completed':
      return <CompletedBubble message={message} isRunActive={isRunActive} />;

    default:
      return null;
  }
}
