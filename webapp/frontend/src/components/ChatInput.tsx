import { useState, useCallback, useRef } from 'react';
import { Upload, Send, X, FileText, Trash2 } from 'lucide-react';

interface ChatInputProps {
  onSendFile: (file: File) => void;
  onClear?: () => void;
  disabled?: boolean;
  hasMessages?: boolean;
}

export default function ChatInput({ onSendFile, onClear, disabled, hasMessages }: ChatInputProps) {
  const [stagedFile, setStagedFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const isValidFile = (file: File) =>
    file.name.endsWith('.yaml') || file.name.endsWith('.yml') || file.name.endsWith('.csv');

  const handleFileSelect = useCallback((file: File) => {
    if (isValidFile(file)) {
      setStagedFile(file);
    }
  }, []);

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    if (!disabled) setIsDragging(true);
  }, [disabled]);

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  }, []);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (disabled) return;
    const file = e.dataTransfer.files[0];
    if (file) handleFileSelect(file);
  }, [disabled, handleFileSelect]);

  const handleSend = () => {
    if (!stagedFile || disabled) return;
    onSendFile(stagedFile);
    setStagedFile(null);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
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
      className="border-t border-primary-100/50 bg-white/85 backdrop-blur-sm px-4 py-3"
    >
      <div className="max-w-3xl mx-auto flex items-center gap-2">
        {/* Clear chat button — only when there are messages and no run active */}
        {hasMessages && !disabled && (
          <button
            type="button"
            onClick={onClear}
            className="p-2 text-surface-300 hover:text-danger-500 hover:bg-danger-50 rounded-xl transition-colors flex-shrink-0"
            title="Clear chat"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        )}

        {/* Main input area */}
        <div
          onClick={() => !stagedFile && !disabled && fileInputRef.current?.click()}
          onKeyDown={handleKeyDown}
          tabIndex={0}
          className={`
            flex-1 min-w-0 flex items-center gap-3 px-4 py-2.5
            border rounded-2xl transition-all duration-200 cursor-pointer
            ${isDragging
              ? 'border-primary-400 bg-primary-50/80 shadow-md shadow-primary-200/30'
              : stagedFile
                ? 'border-primary-200 bg-primary-50/40'
                : 'border-surface-200 bg-white hover:border-primary-300 hover:shadow-sm'
            }
            ${disabled ? 'opacity-50 cursor-not-allowed' : ''}
          `}
        >
          {stagedFile ? (
            <>
              <FileText className="w-4.5 h-4.5 text-primary-500 flex-shrink-0" />
              <div className="flex-1 min-w-0 flex items-center gap-2">
                <span className="text-sm font-medium text-surface-800 truncate">{stagedFile.name}</span>
                <span className="text-xs text-surface-400 flex-shrink-0">
                  {(stagedFile.size / 1024).toFixed(1)} KB
                </span>
              </div>
              <button
                onClick={(e) => { e.stopPropagation(); setStagedFile(null); }}
                className="p-1 hover:bg-primary-100 rounded-lg transition-colors flex-shrink-0"
              >
                <X className="w-3.5 h-3.5 text-surface-400" />
              </button>
            </>
          ) : (
            <>
              <Upload className={`w-4.5 h-4.5 flex-shrink-0 transition-colors ${isDragging ? 'text-primary-500' : 'text-primary-400'}`} />
              <span className={`text-sm select-none transition-colors ${isDragging ? 'text-primary-600 font-medium' : 'text-surface-400'}`}>
                {isDragging ? 'Drop your file here...' : 'Drop a scenario file here or click to browse'}
              </span>
              <span className="hidden sm:inline-flex items-center gap-1 text-2xs text-surface-300 bg-surface-100 px-2 py-0.5 rounded-md flex-shrink-0 ml-auto">
                .yaml .csv
              </span>
            </>
          )}
        </div>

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

        {/* Send button */}
        <button
          onClick={handleSend}
          disabled={!stagedFile || disabled}
          className={`
            p-2.5 rounded-xl transition-all flex-shrink-0
            ${stagedFile && !disabled
              ? 'bg-gradient-to-br from-primary-600 to-indigo-600 text-white shadow-md shadow-primary-300/30 hover:shadow-lg hover:shadow-primary-300/40 hover:scale-105 active:scale-95'
              : 'bg-surface-100 text-surface-300 cursor-not-allowed'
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
