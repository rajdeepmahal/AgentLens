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
}: FileAttachmentUploadProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);

  // Auto-expand when hasAttachmentScenarios becomes true (e.g., after scenario file upload)
  useEffect(() => {
    if (hasAttachmentScenarios && !expanded) {
      setExpanded(true);
    }
  }, [hasAttachmentScenarios]); // eslint-disable-line react-hooks/exhaustive-deps

  const [attachment, setAttachment] = useState<UploadedAttachment | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  const handleUpload = useCallback(async (file: File) => {
    setError(null);
    setIsUploading(true);
    try {
      const result = await attachmentsAPI.upload(file);
      setAttachment(result);
      onAttachmentChange({ fileId: result.id });
    } catch (err) {
      setError(err instanceof APIError ? err.message : 'Failed to upload file');
    } finally {
      setIsUploading(false);
    }
  }, [onAttachmentChange]);

  const clearAttachment = useCallback(async () => {
    if (attachment) {
      try { await attachmentsAPI.delete(attachment.id); } catch { /* ignore */ }
    }
    setAttachment(null);
    onAttachmentChange(null);
  }, [attachment, onAttachmentChange]);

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
          ? <ChevronDown className="w-4 h-4 text-amber-600" />
          : <ChevronRight className="w-4 h-4 text-amber-600" />
        }
        <Paperclip className="w-4 h-4 text-amber-600" />
        <span className="text-sm font-semibold text-amber-800 dark:text-amber-300">
          {attachment ? `File Attachment: ${attachment.filename}` : 'File Attachments'}
        </span>
        {attachment && (
          <span className="ml-auto text-xs text-amber-700 dark:text-amber-300 bg-amber-100 dark:bg-amber-900 px-2 py-0.5 rounded-full font-medium">Attached</span>
        )}
        {!attachment && hasAttachmentScenarios && (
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

          {hasAttachmentScenarios && !attachment && (
            <p className="text-xs text-amber-700 dark:text-amber-300 bg-amber-100/60 dark:bg-amber-900/60 px-3 py-2 rounded-lg">
              Some scenarios require a file attachment (e.g., PDF for analysis). Upload the file below.
            </p>
          )}

          {!attachment ? (
            <div
              onDragOver={(e) => { e.preventDefault(); setIsDragging(true); }}
              onDragLeave={(e) => { e.preventDefault(); setIsDragging(false); }}
              onDrop={(e) => {
                e.preventDefault();
                setIsDragging(false);
                const f = e.dataTransfer.files[0];
                if (f) handleUpload(f);
              }}
              className={`
                relative rounded-lg border-2 border-dashed py-4 px-4 text-center transition-all duration-200 cursor-pointer
                ${isDragging
                  ? 'border-amber-400 bg-amber-50/80 dark:bg-amber-950/80'
                  : 'border-surface-200 dark:border-surface-600 hover:border-amber-300 dark:hover:border-amber-600 hover:bg-amber-50/30'
                }
              `}
            >
              {isUploading ? (
                <div className="flex items-center justify-center gap-2">
                  <Loader2 className="w-4 h-4 animate-spin text-amber-500" />
                  <span className="text-sm text-surface-500">Uploading...</span>
                </div>
              ) : (
                <>
                  <Upload className="w-5 h-5 mx-auto mb-1 text-surface-300" />
                  <p className="text-sm text-surface-600 font-medium">File Attachment</p>
                  <p className="text-xs text-surface-400">PDF, DOCX, XLSX, CSV, TXT, or any file</p>
                  <input
                    type="file"
                    onChange={(e) => e.target.files?.[0] && handleUpload(e.target.files[0])}
                    className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
                  />
                </>
              )}
            </div>
          ) : (
            <div className="rounded-lg border border-amber-200 dark:border-amber-800 bg-amber-50/50 dark:bg-amber-950/50">
              <div className="flex items-center justify-between px-3 py-2">
                <div className="flex items-center gap-2 min-w-0">
                  <FileCheck className="w-4 h-4 text-amber-600 flex-shrink-0" />
                  <span className="text-sm font-medium text-surface-900 dark:text-surface-100 truncate">{attachment.filename}</span>
                  <span className="text-xs text-surface-400 dark:text-surface-500 flex-shrink-0">
                    {formatSize(attachment.file_size)}
                  </span>
                </div>
                <button onClick={clearAttachment} className="p-1 hover:bg-surface-200 dark:hover:bg-surface-700 rounded transition-colors">
                  <X className="w-3.5 h-3.5 text-surface-500" />
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
