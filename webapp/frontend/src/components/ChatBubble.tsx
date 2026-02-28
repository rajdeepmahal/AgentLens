import {
  FileText,
  Loader2,
  AlertCircle,
  Sparkles,
  Play,
  ArrowRight,
  CheckCircle,
  AlertTriangle,
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import ProgressTracker from './ProgressTracker';
import GroundTruthUpload from './GroundTruthUpload';
import FileAttachmentUpload from './FileAttachmentUpload';
import { useChat } from '../contexts/ChatContext';
import type {
  ChatMessage,
  SystemScenariosMessage,
  RunCompletedEvent,
} from '../types';

interface ChatBubbleProps {
  message: ChatMessage;
  onToggleScenario?: (messageId: string, scenarioId: number) => void;
  onToggleAll?: (messageId: string) => void;
  onRun?: (messageId: string) => void;
  onRunComplete?: (results: RunCompletedEvent) => void;
  isRunActive?: boolean;
}

function UserFileBubble({ filename, fileSize }: { filename: string; fileSize: number }) {
  return (
    <div className="flex justify-end">
      <div className="bg-gradient-to-br from-primary-600 to-indigo-600 text-white rounded-2xl rounded-tr-md px-5 py-3 max-w-xs shadow-md shadow-primary-300/20">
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
    <div className="flex justify-start">
      <div className="bg-white/85 dark:bg-surface-900/85 backdrop-blur-sm border border-primary-100/50 dark:border-surface-700/50 rounded-2xl rounded-tl-md shadow-soft max-w-[90%] w-full">
        {children}
      </div>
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
  isRunActive,
}: {
  message: SystemScenariosMessage;
  onToggleScenario?: (messageId: string, scenarioId: number) => void;
  onToggleAll?: (messageId: string) => void;
  onRun?: (messageId: string) => void;
  isRunActive?: boolean;
}) {
  const { id, scenarios, selectedIds, frozen } = message;
  const { groundTruthConfig, handleGroundTruthChange, attachmentConfig, handleAttachmentChange } = useChat();

  const selectedScenarios = scenarios.filter(s => selectedIds.has(s.testrail_id));
  const hasAttachmentScenarios = selectedScenarios.some(s => s.has_file_attachment);
  const attachmentMissing = hasAttachmentScenarios && !attachmentConfig;

  return (
    <SystemWrapper>
      <div className="overflow-hidden">
        {/* Header */}
        <div className="px-5 py-3 bg-gradient-to-r from-primary-50 to-indigo-50 dark:from-primary-950 dark:to-indigo-950 border-b border-primary-100/50 dark:border-primary-800/50 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Sparkles className="w-4 h-4 text-primary-500" />
            <span className="font-semibold text-surface-800 dark:text-surface-200 text-sm">Scenarios</span>
            <span className="badge badge-info">
              {selectedIds.size} / {scenarios.length}
            </span>
          </div>
          {!frozen && (
            <button
              type="button"
              onClick={() => onToggleAll?.(id)}
              className="text-xs font-medium text-primary-600 hover:text-primary-700 transition-colors"
            >
              {selectedIds.size === scenarios.length ? 'Clear all' : 'Select all'}
            </button>
          )}
        </div>

        {/* Table */}
        <div className="overflow-y-auto max-h-64 scrollbar-thin">
          <table className="w-full text-sm">
            <thead className="bg-surface-50 dark:bg-surface-800 sticky top-0 z-10">
              <tr>
                <th className="px-4 py-2.5 w-8"></th>
                <th className="px-4 py-2.5 text-left font-semibold text-surface-500 dark:text-surface-400 text-xs uppercase tracking-wider">ID</th>
                <th className="px-4 py-2.5 text-left font-semibold text-surface-500 dark:text-surface-400 text-xs uppercase tracking-wider">Name</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-100 dark:divide-surface-700">
              {scenarios.map((s) => (
                <tr
                  key={s.testrail_id}
                  onClick={() => !frozen && onToggleScenario?.(id, s.testrail_id)}
                  className={`transition-colors duration-150 ${frozen ? '' : 'cursor-pointer'} ${
                    selectedIds.has(s.testrail_id)
                      ? 'bg-primary-50/70 hover:bg-primary-100/70 dark:bg-primary-950/50 dark:hover:bg-primary-900/50'
                      : 'hover:bg-surface-50 dark:hover:bg-surface-800'
                  }`}
                >
                  <td className="px-4 py-2.5">
                    <input
                      type="checkbox"
                      checked={selectedIds.has(s.testrail_id)}
                      disabled={frozen}
                      onChange={() => !frozen && onToggleScenario?.(id, s.testrail_id)}
                      onClick={(e) => e.stopPropagation()}
                      className="w-4 h-4 text-primary-600 border-surface-300 rounded focus:ring-primary-500 transition-colors disabled:opacity-50"
                    />
                  </td>
                  <td className="px-4 py-2.5 text-surface-400 dark:text-surface-500 text-xs">{s.testrail_id}</td>
                  <td className="px-4 py-2.5 text-surface-900 dark:text-surface-100 font-medium">{s.name}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Ground Truth Upload — between table and Run button */}
        {!frozen && (
          <GroundTruthUpload
            visible
            defaultExpanded={false}
            onGroundTruthChange={handleGroundTruthChange}
          />
        )}

        {/* File Attachment Upload — between Ground Truth and Run button */}
        {!frozen && (
          <FileAttachmentUpload
            visible
            defaultExpanded={hasAttachmentScenarios}
            hasAttachmentScenarios={hasAttachmentScenarios}
            onAttachmentChange={handleAttachmentChange}
          />
        )}

        {/* Run button */}
        {!frozen && (
          <div className="px-5 py-3 border-t border-surface-100 dark:border-surface-700">
            <button
              onClick={() => onRun?.(id)}
              disabled={selectedIds.size === 0 || isRunActive || attachmentMissing}
              className="btn-primary w-full text-sm"
            >
              <Play className="w-4 h-4" />
              Run {selectedIds.size} Scenario{selectedIds.size !== 1 ? 's' : ''}
              {groundTruthConfig?.datasetFileId ? ' + Grounding' : ''}
            </button>
            {attachmentMissing && (
              <p className="text-xs text-amber-600 mt-1.5 text-center">
                File attachment required — some selected scenarios need a file (e.g., PDF)
              </p>
            )}
          </div>
        )}
      </div>
    </SystemWrapper>
  );
}

function RunningBubble({ runId, totalScenarios, onRunComplete }: {
  runId: string;
  totalScenarios: number;
  onRunComplete?: (results: RunCompletedEvent) => void;
}) {
  return (
    <div className="flex justify-start">
      <div className="max-w-[90%] w-full">
        <ProgressTracker
          key={runId}
          runId={runId}
          totalScenarios={totalScenarios}
          onComplete={onRunComplete}
        />
      </div>
    </div>
  );
}

function CompletedBubble({ runId, passed, failed, needsReview, durationSeconds }: {
  runId: string;
  passed: number;
  failed: number;
  needsReview: number;
  durationSeconds: number;
}) {
  const navigate = useNavigate();
  const total = passed + failed + needsReview;
  const passRate = total > 0 ? Math.round((passed / total) * 100) : 0;

  return (
    <SystemWrapper>
      <div className="p-5 space-y-4">
        <div className="flex items-center gap-2.5">
          <CheckCircle className="w-5 h-5 text-success-500" />
          <p className="font-semibold text-surface-900 dark:text-surface-100 text-sm">Run Complete</p>
          <span className="text-xs text-surface-400 dark:text-surface-500">{durationSeconds}s</span>
        </div>

        <div className="grid grid-cols-4 gap-2">
          {[
            { label: 'Passed', value: passed, color: 'text-success-700 dark:text-success-400', bg: 'bg-success-50 dark:bg-success-950', border: 'border-success-200 dark:border-success-800' },
            { label: 'Failed', value: failed, color: 'text-danger-700 dark:text-danger-400', bg: 'bg-danger-50 dark:bg-danger-950', border: 'border-danger-200 dark:border-danger-800' },
            { label: 'Review', value: needsReview, color: 'text-warning-700 dark:text-warning-400', bg: 'bg-warning-50 dark:bg-warning-950', border: 'border-warning-200 dark:border-warning-800' },
            { label: 'Pass rate', value: `${passRate}%`, color: 'text-primary-700 dark:text-primary-400', bg: 'bg-primary-50 dark:bg-primary-950', border: 'border-primary-200 dark:border-primary-800' },
          ].map(({ label, value, color, bg, border }) => (
            <div key={label} className={`text-center p-2.5 rounded-xl border ${bg} ${border}`}>
              <p className={`text-lg font-bold ${color}`}>{value}</p>
              <p className={`text-xs font-medium mt-0.5 ${color} opacity-80`}>{label}</p>
            </div>
          ))}
        </div>

        <button
          onClick={() => navigate(`/runs/${runId}`)}
          className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl bg-primary-600 hover:bg-primary-700 text-white text-sm font-medium transition-colors"
        >
          View Details
          <ArrowRight className="w-4 h-4" />
        </button>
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
      return (
        <CompletedBubble
          runId={message.runId}
          passed={message.passed}
          failed={message.failed}
          needsReview={message.needsReview}
          durationSeconds={message.durationSeconds}
        />
      );

    default:
      return null;
  }
}
