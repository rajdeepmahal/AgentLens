import { useRef, useState } from 'react';
import { Paperclip, FileCheck, X, Loader2 } from 'lucide-react';
import { attachmentsAPI } from '../api/client';

type AccentColor = 'primary' | 'warning' | 'teal';

const ATTACH_COLORS: Record<AccentColor, { border: string; text: string; bg: string; hoverBg: string; hoverBorder: string }> = {
  primary: { border: 'border-primary-300 dark:border-primary-700', text: 'text-primary-600 dark:text-primary-400', bg: 'bg-primary-50/50 dark:bg-primary-950/30', hoverBg: 'hover:bg-primary-100 dark:hover:bg-primary-900/50', hoverBorder: 'hover:border-primary-400 dark:hover:border-primary-600' },
  warning: { border: 'border-warning-300 dark:border-warning-700', text: 'text-warning-600 dark:text-warning-400', bg: 'bg-warning-50/50 dark:bg-warning-950/30', hoverBg: 'hover:bg-warning-100 dark:hover:bg-warning-900/50', hoverBorder: 'hover:border-warning-400 dark:hover:border-warning-600' },
  teal: { border: 'border-teal-300 dark:border-teal-700', text: 'text-teal-600 dark:text-teal-400', bg: 'bg-teal-50/50 dark:bg-teal-950/30', hoverBg: 'hover:bg-teal-100 dark:hover:bg-teal-900/50', hoverBorder: 'hover:border-teal-400 dark:hover:border-teal-600' },
};

interface PromptFileAttachmentProps {
  attachmentIds: string[];
  attachmentNames: string[];
  onChange: (ids: string[], names: string[]) => void;
  disabled?: boolean;
  accentColor?: AccentColor;
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)}KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)}MB`;
}

export default function PromptFileAttachment({
  attachmentIds,
  attachmentNames,
  onChange,
  disabled = false,
  accentColor = 'primary',
}: PromptFileAttachmentProps): JSX.Element {
  const colors = ATTACH_COLORS[accentColor];
  const inputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>): Promise<void> => {
    const files = e.target.files;
    if (!files || files.length === 0) return;

    setUploading(true);
    setError(null);

    const newIds = [...attachmentIds];
    const newNames = [...attachmentNames];

    for (let i = 0; i < files.length; i++) {
      try {
        const result = await attachmentsAPI.upload(files[i]);
        newIds.push(result.id);
        const sizeStr = result.file_size ? ` (${formatSize(result.file_size)})` : '';
        newNames.push(`${result.filename}${sizeStr}`);
      } catch (err: unknown) {
        const message = err instanceof Error ? err.message : 'Upload failed';
        setError(message);
      }
    }

    if (newIds.length > attachmentIds.length) {
      onChange(newIds, newNames);
    }

    setUploading(false);
    // Reset input so the same file can be re-selected
    if (inputRef.current) inputRef.current.value = '';
  };

  const handleRemove = async (index: number): Promise<void> => {
    const idToRemove = attachmentIds[index];
    const newIds = attachmentIds.filter((_, i) => i !== index);
    const newNames = attachmentNames.filter((_, i) => i !== index);
    onChange(newIds, newNames);

    // Fire-and-forget delete from server
    attachmentsAPI.delete(idToRemove).catch(() => {});
  };

  return (
    <div className="space-y-1">
      <input
        ref={inputRef}
        type="file"
        multiple
        onChange={handleFileSelect}
        className="hidden"
        aria-hidden="true"
      />

      {/* File chips */}
      {attachmentNames.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {attachmentNames.map((name, i) => (
            <span
              key={attachmentIds[i]}
              className="inline-flex items-center gap-1 px-2 py-0.5 text-xs rounded-md
                bg-surface-100 dark:bg-surface-700
                text-surface-700 dark:text-surface-300
                border border-surface-200 dark:border-surface-600"
            >
              <FileCheck className="w-3 h-3 text-success-500 dark:text-success-400 flex-shrink-0" />
              <span className="truncate max-w-[180px]">{name}</span>
              {!disabled && (
                <button
                  onClick={() => handleRemove(i)}
                  className="p-0.5 rounded text-surface-400 dark:text-surface-500
                    hover:text-danger-500 hover:bg-danger-50 dark:hover:bg-danger-950
                    transition-colors"
                  aria-label={`Remove ${name}`}
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </span>
          ))}
        </div>
      )}

      {/* Attach button */}
      <button
        onClick={() => inputRef.current?.click()}
        disabled={disabled || uploading}
        className={`flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1.5 rounded-lg
          border border-dashed ${colors.border}
          ${colors.text}
          ${colors.bg}
          ${colors.hoverBg}
          ${colors.hoverBorder}
          transition-colors disabled:opacity-50 disabled:cursor-not-allowed`}
      >
        {uploading ? (
          <>
            <Loader2 className="w-3.5 h-3.5 animate-spin" />
            Uploading...
          </>
        ) : (
          <>
            <Paperclip className="w-3.5 h-3.5" />
            Attach file
          </>
        )}
      </button>

      {/* Error message */}
      {error && (
        <p className="text-xs text-danger-500 dark:text-danger-400">{error}</p>
      )}
    </div>
  );
}
