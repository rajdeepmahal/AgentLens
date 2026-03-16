import { useState, useCallback, useEffect } from 'react';
import {
  ChevronRight,
  ChevronDown,
  Upload,
  X,
  Paperclip,
  FileCheck,
  Loader2,
  AlertTriangle,
} from 'lucide-react';
import { attachmentsAPI, APIError } from '../api/client';

export interface AttachmentConfig {
  fileId: string;
  fileIds: string[];
}

interface FileAttachmentUploadProps {
  visible: boolean;
  defaultExpanded?: boolean;
  hasAttachmentScenarios: boolean;
  onAttachmentChange: (config: AttachmentConfig | null) => void;
}

interface UploadedAttachment {
  id: string;
  filename: string;
  file_size: number;
  content_type: string;
}

export default function FileAttachmentUpload({
  visible,
  defaultExpanded = false,
  hasAttachmentScenarios,
  onAttachmentChange,
}: FileAttachmentUploadProps): React.ReactElement | null {
  const [expanded, setExpanded] = useState(defaultExpanded);

  // Auto-expand when hasAttachmentScenarios becomes true
  useEffect(() => {
    if (hasAttachmentScenarios && !expanded) {
      setExpanded(true);
    }
  }, [hasAttachmentScenarios]); // eslint-disable-line react-hooks/exhaustive-deps

  const [attachments, setAttachments] = useState<UploadedAttachment[]>([]);
  const [uploadProgress, setUploadProgress] = useState<{ completed: number; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  const notifyChange = useCallback((items: UploadedAttachment[]): void => {
    if (items.length === 0) {
      onAttachmentChange(null);
    } else {
      onAttachmentChange({
        fileId: items[0].id,
        fileIds: items.map(a => a.id),
      });
    }
  }, [onAttachmentChange]);

  const handleUpload = useCallback(async (files: File[]) => {
    setError(null);
    setUploadProgress({ completed: 0, total: files.length });

    const errors: string[] = [];
    for (let i = 0; i < files.length; i++) {
      try {
        const result = await attachmentsAPI.upload(files[i]);
        setAttachments(prev => {
          const updated = [...prev, result];
          notifyChange(updated);
          return updated;
        });
      } catch (err) {
        errors.push(err instanceof APIError ? err.message : `Failed to upload ${files[i].name}`);
      }
      setUploadProgress({ completed: i + 1, total: files.length });
    }

    setUploadProgress(null);
    if (errors.length > 0) {
      setError(errors.join('; '));
    }
  }, [notifyChange]);

  const removeAttachment = useCallback(async (id: string) => {
    try { await attachmentsAPI.delete(id); } catch { /* ignore */ }
    const updated = attachments.filter(a => a.id !== id);
    setAttachments(updated);
    notifyChange(updated);
  }, [attachments, notifyChange]);

  const clearAll = useCallback(async () => {
    for (const a of attachments) {
      try { await attachmentsAPI.delete(a.id); } catch { /* ignore */ }
    }
    setAttachments([]);
    onAttachmentChange(null);
  }, [attachments, onAttachmentChange]);

  if (!visible) return null;

  const formatSize = (bytes: number): string => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  return (
    <div className="animate-fade-in border-t border-surface-200 dark:border-surface-700">
      {/* Collapse toggle */}
      <button
        type="button"
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-2 px-5 py-3 w-full text-left bg-gradient-to-r from-amber-50 to-orange-50 dark:from-amber-950 dark:to-orange-950 hover:from-amber-100 hover:to-orange-100 dark:hover:from-amber-900 dark:hover:to-orange-900 transition-colors"
      >
        {expanded
          ? <ChevronDown className="w-4 h-4 text-amber-600 dark:text-amber-400" />
          : <ChevronRight className="w-4 h-4 text-amber-600 dark:text-amber-400" />
        }
        <Paperclip className="w-4 h-4 text-amber-600 dark:text-amber-400" />
        <span className="text-sm font-semibold text-amber-800 dark:text-amber-300">
          File Attachments
        </span>
        {attachments.length > 0 && (
          <span className="ml-auto text-xs text-amber-700 dark:text-amber-300 bg-amber-100 dark:bg-amber-900 px-2 py-0.5 rounded-full font-medium">
            {attachments.length} Attached
          </span>
        )}
        {attachments.length === 0 && hasAttachmentScenarios && (
          <span className="ml-auto text-xs text-amber-600 dark:text-amber-300 bg-amber-100 dark:bg-amber-900 px-2 py-0.5 rounded-full font-medium flex items-center gap-1">
            <AlertTriangle className="w-3 h-3" />
            Required
          </span>
        )}
      </button>

      {/* Expanded content */}
      {expanded && (
        <div className="px-5 py-4 space-y-3 animate-fade-in bg-amber-50/30 dark:bg-amber-950/30">
          {error && (
            <p className="text-xs text-danger-600 dark:text-danger-400 bg-danger-50 dark:bg-danger-950 px-3 py-2 rounded-lg">{error}</p>
          )}

          {/* Attached files list */}
          {attachments.length > 0 && (
            <div className="space-y-1.5">
              {attachments.map(att => (
                <div
                  key={att.id}
                  className="rounded-lg border border-amber-200 dark:border-amber-800 bg-amber-50/50 dark:bg-amber-950/50"
                >
                  <div className="flex items-center justify-between px-3 py-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <FileCheck className="w-4 h-4 text-amber-600 dark:text-amber-400 flex-shrink-0" />
                      <span className="text-sm font-medium text-surface-900 dark:text-surface-100 truncate">{att.filename}</span>
                      <span className="text-xs text-surface-400 dark:text-surface-500 flex-shrink-0">
                        {formatSize(att.file_size)}
                      </span>
                    </div>
                    <button onClick={() => removeAttachment(att.id)} className="p-1 hover:bg-surface-200 dark:hover:bg-surface-700 rounded transition-colors">
                      <X className="w-3.5 h-3.5 text-surface-500 dark:text-surface-400" />
                    </button>
                  </div>
                </div>
              ))}
              {attachments.length > 1 && (
                <button
                  onClick={clearAll}
                  className="text-xs text-surface-500 dark:text-surface-400 hover:text-danger-500 dark:hover:text-danger-400 transition-colors"
                >
                  Clear all
                </button>
              )}
            </div>
          )}

          {/* Upload drop zone — always visible */}
          <div
            onDragOver={(e) => { e.preventDefault(); if (!uploadProgress) setIsDragging(true); }}
            onDragLeave={(e) => { e.preventDefault(); setIsDragging(false); }}
            onDrop={(e) => {
              e.preventDefault();
              setIsDragging(false);
              if (uploadProgress) return;
              const files = Array.from(e.dataTransfer.files);
              if (files.length > 0) handleUpload(files);
            }}
            className={`
              relative rounded-lg border-2 border-dashed py-4 px-4 text-center transition-all duration-200 cursor-pointer
              ${uploadProgress
                ? 'border-amber-400 bg-amber-50/50 dark:bg-amber-950/50'
                : isDragging
                  ? 'border-amber-400 bg-amber-50/80 dark:bg-amber-950/80'
                  : 'border-surface-200 dark:border-surface-600 hover:border-amber-300 dark:hover:border-amber-600 hover:bg-amber-50/30 dark:hover:bg-amber-950/30'
              }
            `}
          >
            {uploadProgress ? (
              <div className="flex flex-col items-center gap-2">
                <div className="flex items-center gap-2">
                  <Loader2 className="w-4 h-4 animate-spin text-amber-500" />
                  <span className="text-sm text-surface-600 dark:text-surface-300 font-medium">
                    Uploading {uploadProgress.completed + (uploadProgress.completed < uploadProgress.total ? 1 : 0)} of {uploadProgress.total}...
                  </span>
                </div>
                {uploadProgress.total > 1 && (
                  <div className="w-full max-w-48 h-1.5 bg-surface-200 dark:bg-surface-700 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-amber-500 rounded-full transition-all duration-300"
                      style={{ width: `${Math.round((uploadProgress.completed / uploadProgress.total) * 100)}%` }}
                    />
                  </div>
                )}
              </div>
            ) : (
              <>
                <Upload className="w-5 h-5 mx-auto mb-1 text-surface-300 dark:text-surface-600" />
                <p className="text-sm text-surface-600 dark:text-surface-400 font-medium">
                  {attachments.length === 0 ? 'Add File Attachment' : 'Add Another File'}
                </p>
                <p className="text-xs text-surface-400 dark:text-surface-500">PDF, DOCX, XLSX, CSV, TXT, or any file</p>
                <input
                  type="file"
                  multiple
                  onChange={(e) => {
                    const files = Array.from(e.target.files || []);
                    if (files.length > 0) handleUpload(files);
                    e.target.value = '';
                  }}
                  className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
                />
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
