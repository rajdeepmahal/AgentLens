import { useState, useCallback, useRef } from 'react';
import { Send, X, FileText, Upload, PenLine, Blocks, ClipboardList, Shield, Brain } from 'lucide-react';
import Tooltip from './Tooltip';
import { FEATURE_FLAGS } from '../featureFlags';

interface ChatInputProps {
  onSendFile: (file: File) => void;
  onSwitchToInline: () => void;
  onSwitchToAgentBuilder: () => void;
  onOpenTestPlans: () => void;
  onOpenSecurityPlans: () => void;
  onOpenMemoryPlans: () => void;
  disabled?: boolean;
}

export default function ChatInput({ onSendFile, onSwitchToInline, onSwitchToAgentBuilder, onOpenTestPlans, onOpenSecurityPlans, onOpenMemoryPlans, disabled }: ChatInputProps): JSX.Element {
  const [stagedFile, setStagedFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const isValidFile = (file: File): boolean =>
    file.name.endsWith('.csv');

  const handleFileSelect = useCallback((file: File): void => {
    if (isValidFile(file)) {
      setStagedFile(file);
    }
  }, []);

  const handleDragOver = useCallback((e: React.DragEvent): void => {
    e.preventDefault();
    if (!disabled) setIsDragging(true);
  }, [disabled]);

  const handleDragLeave = useCallback((e: React.DragEvent): void => {
    e.preventDefault();
    setIsDragging(false);
  }, []);

  const handleDrop = useCallback((e: React.DragEvent): void => {
    e.preventDefault();
    setIsDragging(false);
    if (disabled) return;
    const file = e.dataTransfer.files[0];
    if (file) handleFileSelect(file);
  }, [disabled, handleFileSelect]);

  const handleSend = (): void => {
    if (!stagedFile || disabled) return;
    onSendFile(stagedFile);
    setStagedFile(null);
  };

  const handleKeyDown = (e: React.KeyboardEvent): void => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const iconBtnBase = 'p-2.5 rounded-xl transition-colors flex-shrink-0 border disabled:opacity-50 disabled:cursor-not-allowed';
  const iconStyles = {
    upload: `${iconBtnBase} border-success-200 dark:border-success-800 text-success-600 dark:text-success-400 bg-success-50/80 dark:bg-success-950/50 hover:bg-success-100 dark:hover:bg-success-900/50 hover:border-success-400 dark:hover:border-success-600`,
    write: `${iconBtnBase} border-warning-200 dark:border-warning-800 text-warning-600 dark:text-warning-400 bg-warning-50/80 dark:bg-warning-950/50 hover:bg-warning-100 dark:hover:bg-warning-900/50 hover:border-warning-400 dark:hover:border-warning-600`,
    agents: `${iconBtnBase} border-primary-200 dark:border-primary-800 text-primary-600 dark:text-primary-400 bg-primary-50/80 dark:bg-primary-950/50 hover:bg-primary-100 dark:hover:bg-primary-900/50 hover:border-primary-400 dark:hover:border-primary-600`,
    plans: `${iconBtnBase} border-teal-200 dark:border-teal-800 text-teal-600 dark:text-teal-400 bg-teal-50/80 dark:bg-teal-950/50 hover:bg-teal-100 dark:hover:bg-teal-900/50 hover:border-teal-400 dark:hover:border-teal-600`,
    security: `${iconBtnBase} border-danger-200 dark:border-danger-800 text-danger-600 dark:text-danger-400 bg-danger-50/80 dark:bg-danger-950/50 hover:bg-danger-100 dark:hover:bg-danger-900/50 hover:border-danger-400 dark:hover:border-danger-600`,
    memory: `${iconBtnBase} border-primary-200 dark:border-primary-800 text-primary-600 dark:text-primary-400 bg-primary-50/80 dark:bg-primary-950/50 hover:bg-primary-100 dark:hover:bg-primary-900/50 hover:border-primary-400 dark:hover:border-primary-600`,
  };

  return (
    <div
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      className="py-3"
    >
      <div className="max-w-7xl mx-auto px-4 flex items-stretch justify-center gap-2">
        {/* Drop zone — drag-only */}
        <div
          onKeyDown={handleKeyDown}
          tabIndex={0}
          className={`
            flex-1 min-w-0 max-w-3xl flex items-center gap-3 px-5 py-3
            border rounded-2xl transition-all duration-200
            ${isDragging
              ? 'border-primary-400 bg-primary-50/80 dark:bg-primary-950/80 shadow-md shadow-primary-200/30 dark:shadow-primary-900/30'
              : stagedFile
                ? 'border-primary-200 bg-primary-50/40 dark:border-primary-800 dark:bg-primary-950/40'
                : 'border-surface-200 dark:border-surface-600 bg-white dark:bg-surface-800 hover:border-primary-300 dark:hover:border-primary-600 hover:shadow-sm'
            }
            ${disabled ? 'opacity-50 cursor-not-allowed' : ''}
          `}
        >
          {stagedFile ? (
            <>
              <FileText className="w-4 h-4 text-primary-500 flex-shrink-0" />
              <div className="flex-1 min-w-0 flex items-center gap-2">
                <span className="text-base font-medium text-surface-800 dark:text-surface-100 truncate">{stagedFile.name}</span>
                <span className="text-sm text-surface-400 dark:text-surface-500 flex-shrink-0">
                  {(stagedFile.size / 1024).toFixed(1)} KB
                </span>
              </div>
              <button
                onClick={() => setStagedFile(null)}
                className="p-1 hover:bg-primary-100 dark:hover:bg-primary-900 rounded-lg transition-colors flex-shrink-0"
              >
                <X className="w-3.5 h-3.5 text-surface-400" />
              </button>
            </>
          ) : (
            <div className="flex-1 min-w-0 flex items-center justify-between select-none">
              <div>
                <span className={`text-base transition-colors ${isDragging ? 'text-primary-600 dark:text-primary-400 font-medium' : 'text-surface-700 dark:text-surface-200'}`}>
                  {isDragging ? 'Drop your file here...' : 'Drag and drop your scenario file here'}
                </span>
                <span className={`text-sm transition-colors block sm:inline sm:ml-2 ${isDragging ? 'text-primary-500' : 'text-surface-400 dark:text-surface-500'}`}>
                  Supports CSV format
                </span>
              </div>
              {!isDragging && (
                <a
                  href="/api/test-plans/template.csv"
                  download="agentlens-template.csv"
                  onClick={(e) => e.stopPropagation()}
                  className="flex-shrink-0 text-xs font-medium text-primary-600 dark:text-primary-400 hover:text-primary-700 dark:hover:text-primary-300 hover:underline transition-colors"
                >
                  Download Template
                </a>
              )}
            </div>
          )}
        </div>

        {/* Hidden file input */}
        <input
          ref={fileInputRef}
          type="file"
          accept=".csv"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) handleFileSelect(f);
            e.target.value = '';
          }}
        />

        {/* Icon action buttons */}
        <Tooltip text="Upload Prompts" position="top">
          <button
            onClick={() => fileInputRef.current?.click()}
            disabled={disabled}
            className={iconStyles.upload}
            aria-label="Upload Prompts"
          >
            <Upload className="w-5 h-5" />
          </button>
        </Tooltip>

        <Tooltip text="Write Prompts" position="top">
          <button
            onClick={onSwitchToInline}
            disabled={disabled}
            className={iconStyles.write}
            aria-label="Write Prompts"
          >
            <PenLine className="w-5 h-5" />
          </button>
        </Tooltip>

        <Tooltip text="Test Agents" position="top">
          <button
            onClick={onSwitchToAgentBuilder}
            disabled={disabled}
            className={iconStyles.agents}
            aria-label="Test Agents"
          >
            <Blocks className="w-5 h-5" />
          </button>
        </Tooltip>

        <Tooltip text="Test Plans" position="top">
          <button
            onClick={onOpenTestPlans}
            disabled={disabled}
            className={iconStyles.plans}
            aria-label="Test Plans"
          >
            <ClipboardList className="w-5 h-5" />
          </button>
        </Tooltip>

        {FEATURE_FLAGS.SECURITY_TEST_PLANS_ENABLED && (
          <Tooltip text="Security Plans" position="top">
            <button
              onClick={onOpenSecurityPlans}
              disabled={disabled}
              className={iconStyles.security}
              aria-label="Security Plans"
            >
              <Shield className="w-5 h-5" />
            </button>
          </Tooltip>
        )}

        <Tooltip text="Memory Plans" position="top">
          <button
            onClick={onOpenMemoryPlans}
            disabled={disabled}
            className={iconStyles.memory}
            aria-label="Memory Plans"
          >
            <Brain className="w-5 h-5" />
          </button>
        </Tooltip>

        {/* Send button */}
        <button
          onClick={handleSend}
          disabled={!stagedFile || disabled}
          className={`
            px-3.5 rounded-xl transition-all flex-shrink-0
            ${stagedFile && !disabled
              ? 'bg-gradient-to-br from-primary-600 to-indigo-600 dark:from-success-600 dark:to-success-500 text-white shadow-md shadow-primary-300/30 dark:shadow-success-900/30 hover:shadow-lg hover:shadow-primary-300/40 hover:scale-105 active:scale-95'
              : 'bg-surface-100 dark:bg-surface-700 text-surface-300 dark:text-surface-500 cursor-not-allowed'
            }
          `}
          aria-label="Send"
        >
          <Send className="w-6 h-6" />
        </button>
      </div>
    </div>
  );
}
