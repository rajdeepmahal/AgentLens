import { useState, useCallback, useRef } from 'react';
import { Send, X, FileText, Upload, PenLine } from 'lucide-react';

interface ChatInputProps {
  onSendFile: (file: File) => void;
  onSwitchToInline: () => void;
  disabled?: boolean;
}

export default function ChatInput({ onSendFile, onSwitchToInline, disabled }: ChatInputProps): JSX.Element {
  const [stagedFile, setStagedFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const isValidFile = (file: File): boolean =>
    file.name.endsWith('.yaml') || file.name.endsWith('.yml') || file.name.endsWith('.csv');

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

  return (
    <div
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      className="py-3"
    >
      <div className="max-w-5xl mx-auto px-4 flex items-center gap-2">
        {/* Drop zone — drag-only */}
        <div
          onKeyDown={handleKeyDown}
          tabIndex={0}
          className={`
            flex-1 min-w-0 flex items-center gap-3 px-5 py-3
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
              <FileText className="w-4.5 h-4.5 text-primary-500 flex-shrink-0" />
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
            <div className="flex-1 min-w-0 select-none">
              <span className={`text-base transition-colors ${isDragging ? 'text-primary-600 dark:text-primary-400 font-medium' : 'text-surface-700 dark:text-surface-200'}`}>
                {isDragging ? 'Drop your file here...' : 'Drag and drop your scenario file here'}
              </span>
              <span className={`text-sm transition-colors block sm:inline sm:ml-2 ${isDragging ? 'text-primary-500' : 'text-surface-400 dark:text-surface-500'}`}>
                Supports YAML and CSV formats
              </span>
            </div>
          )}
        </div>

        {/* Hidden file input */}
        <input
          ref={fileInputRef}
          type="file"
          accept=".yaml,.yml,.csv"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) handleFileSelect(f);
            e.target.value = '';
          }}
        />

        {/* Upload File button — opens file browser */}
        <button
          onClick={() => fileInputRef.current?.click()}
          disabled={disabled}
          className="flex items-center gap-1.5 px-3 py-2.5 rounded-xl text-sm font-medium transition-all flex-shrink-0
            border border-surface-200 dark:border-surface-600 bg-white dark:bg-surface-800
            text-surface-700 dark:text-surface-200
            hover:border-primary-300 dark:hover:border-primary-600 hover:text-primary-600 dark:hover:text-primary-400 hover:shadow-sm
            disabled:opacity-50 disabled:cursor-not-allowed"
        >
          <Upload className="w-4 h-4" />
          Upload File
        </button>

        {/* Write Prompts button — switches to inline mode */}
        <button
          onClick={onSwitchToInline}
          disabled={disabled}
          className="flex items-center gap-1.5 px-3 py-2.5 rounded-xl text-sm font-medium transition-all flex-shrink-0
            border border-surface-200 dark:border-surface-600 bg-white dark:bg-surface-800
            text-surface-700 dark:text-surface-200
            hover:border-primary-300 dark:hover:border-primary-600 hover:text-primary-600 dark:hover:text-primary-400 hover:shadow-sm
            disabled:opacity-50 disabled:cursor-not-allowed"
        >
          <PenLine className="w-4 h-4" />
          Write Prompts
        </button>

        {/* Send button */}
        <button
          onClick={handleSend}
          disabled={!stagedFile || disabled}
          className={`
            p-2.5 rounded-xl transition-all flex-shrink-0
            ${stagedFile && !disabled
              ? 'bg-gradient-to-br from-primary-600 to-indigo-600 text-white shadow-md shadow-primary-300/30 hover:shadow-lg hover:shadow-primary-300/40 hover:scale-105 active:scale-95'
              : 'bg-surface-100 dark:bg-surface-700 text-surface-300 dark:text-surface-500 cursor-not-allowed'
            }
          `}
          title="Send"
        >
          <Send className="w-4 h-4" />
        </button>
      </div>
    </div>
  );
}
